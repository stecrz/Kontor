"""Kontor-Dienst: Web-Oberflaeche (API + statische Dateien) und Zeitplaner in einem Prozess.

Sicherheit:
  * bindet an 127.0.0.1 (oder eine Tailscale-Adresse 100.64.0.0/10, wenn eingestellt); nie 0.0.0.0
  * Anmeldung mit Passwort (oder Touch ID von diesem Mac aus, Face ID von einem hinzugefuegten iPhone), Sitzungscookie
    HttpOnly/SameSite=Strict, CSRF-Token fuer jede aendernde Anfrage, Origin-Pruefung, Ratenbegrenzung, Leerlaufsperre
  * von einem anderen Geraet: jede Aenderung nur von einem hinzugefuegten iPhone mit Face ID fuer genau diese Anfrage
    (_remote_check); MAC_ONLY nie
  * CSP ohne Fremdquellen; Netzverbindungen nur auf den festen, benannten Wegen (docs/rules/security.md, "Netzverbindungen"):
    Update-Pruefung bei GitHub, llama.cpp und Modelle des Assistenten (GitHub, Hugging Face), Kontors eigenes Python (GitHub),
    auf Klick OpenFIGI (Wertpapiernamen), bei eingeschalteter Kaufkraft oder einem Mietvertrag mit Index der Preisindex der
    Bundesbank, mit dem Recht
    "Internet" und nach Klick die Internetsuche des Assistenten samt der Frage an Claude -- jede als Zeile im Protokoll (netlog.py)
  * Schreibzugriffe auf MoneyMoney nur ueber die Bruecke (Liste erlaubter Methoden): Buchungen der Regeln in
    Offline-Konten und die Kategorie eines Umsatzes nach deinem Klick -- nie sein Kommentar (Belege sind nur in Kontor verknuepft)
  * Updates, Zugang, Dateizugriffe (Belegordner oeffnen) nur von diesem Mac aus; Buchen auch vom hinzugefuegten iPhone, nur wie gezeigt
"""
from __future__ import annotations

import atexit
import base64
import bisect
import binascii
import calendar
import collections
import copy
import functools
import hashlib
import hmac
import ipaddress
import json
import re
import unicodedata
import secrets
import shutil
import signal
import logging
import mimetypes
import os
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import weakref
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Iterable, List, NamedTuple, Optional, Set, Tuple
from urllib.parse import parse_qs, quote, urlparse

import access
import accounting
import arrears
import auth
import harden
import i18n
import journal
import kept
import mac_app
import mm_categories
import mm_history
import property_worth
import property_years
import realestate
import reminders
import deadlines
import safety
import depreciation
import distributions
import service_charges
import leases
import letters
import made as made_file
from made import bookings as kontor_bookings
import area_report
import area_report_pdf
import pdf_fonts
import pdf_write
import security_names
import history_import
import categorize
import category_rules
import hand_queue
import investments
import updates
import valuation
import changelog
import pyboot
import pyruntime
import components
import price_index
import warehouse
import web_search
import netlog
import plan_names
from quick_find import Rows
import partners
import standby
import assistant as assistant_mod
import demo
import devices as devices_mod
import qr
import webauthn
import receipt_rules
from receipts import MAX_FILE as MAX_RECEIPT_FILE, Belege, EINVOICE as RECEIPT_EINVOICE, HINTS as RECEIPT_HINTS, INDEX as RECEIPT_INDEX, KINDS as RECEIPT_KINDS, file_status, invoice_day, own_ids, pattern_problem, reads_here
import einvoice_read
import receipt_text
import doc_links
from mm_bridge import Bridge, MoneyMoneyError, MoneyMoneyLocked, MoneyMoneyNotPermitted, MoneyMoneyNotRunning, MoneyMoneyTimeout, is_running
from core import calculated_loans, forget_calculations
from core import shape as shape_config
from core import lease_status          # noqa: E402 (area_report_figures)
from core import beside_rent, lease_rows  # noqa: E402 (vat_beside, reminders_now)
from core import (DEFAULT_CONFIG, booked_sides, compact_transactions, categories_new, categories_seen, ENTRY_LOCK, REPORT_LOCK, day_order, konten_neu, with_property_categories, assign_period, assign_skipped, check_file_version, positions_overview, save_positions, category_tree, category_moves, follow_categories, prune_account_settings, account_sig, all_fetched, fetched_at, account_tree, bank_accounts, bereiche_for, build_report, abruf_arten, check_config, diagnose, earliest_needed, export_package, fetch, freeze_assignments, immo_for_plan, days_of, merge_days, merge_snapshots, record_days, record_snapshot,
                     follow_plan, immo_active, immo_afa_map, immo_results, import_package, property_inputs, keep_documents, keep_logos, ledger_fp, merge_holdings, merge_mm_history, merged_config, merged_groups, not_booked_entry, not_booked_known, plan_pending, plan_today, read_transactions, refresh_accounts, rule_accounts, run_once, unavailable_text, version, version_on_disk, by_hand_booking, write_by_hand, MM_HISTORY_FILE)
from rules import present_marks
from model import AMOUNT_MAX, Account, Ledger, Tx, accounts_from_export, ledger_from_bytes, ledger_to_bytes, tx_from_export
from report import ROLES, account_balance_series, account_months, account_roles, depot_before, apply_plan, merged_accounts, merged_cashflow, role_label
from report import fold_text, PLAN_AREA_METHODS, PLAN_METHODS, PLAN_MODELS, PLAN_SIDES, plan_defaults, plan_one_off, plan_rule, plan_sec
from report import _event_months, FIN_GROUPS, MONTH_KEY, PARTNERSHIPS, PLAN_RATE_MAX, PLAN_RATE_MIN, RUN, area_form, foreign_currency, may_pay_tax, no_nan, pays_vat, plan_settings, reader, shareholder_ids
from model import month_end, month_key, part as share_of
from rules import Seen, TAG_RE, bkey as rules_bkey, plan_all as plan_rules
from storage import DAMAGED as storage_damaged, Store, StoreDamaged, StoreError, StoreLocked, plain_copy, _names as storage_names, _remove as _remove_quietly
from excel import DATE, INT, Fmt, Sheet, money, workbook
from i18n import tr

log = logging.getLogger("kontor.app")
HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # the program folder (this file: src/<area>/)
WEB_DIR = os.path.join(HERE, "web")
MAX_BODY = 2 * 1024 * 1024
MAX_UPLOAD = 90 * 1024 * 1024      # Base64 eines 60-MB-Belegs
MAX_RESTORE = 64 * 1024 * 1024     # a backup to restore (with everything the assistant was told to remember)
MAX_SPEECH = 28 * 1024 * 1024      # a dictated recording (base64 of at most 20 MB of WAV: ten minutes), a receipt given to the assistant (20 MB), a bookkeeping file
MAX_DEPTH = 64                     # levels of a request's JSON at most (no page sends a tenth of that)
_HALF_PAIR = re.compile("[\ud800-\udfff]")
# Python's own words in an error (a value no check of Kontor's expected): the page says it in Kontor's words (said)
_PY_WORDS = re.compile(r"invalid literal for|could not convert|object has no attribute|is not subscriptable|object is not iterable|NoneType|"
                       r"unhashable type|unsupported operand|codec can't|not supported between|argument must be|positional argument|"
                       r"required argument|index out of range|is out of range|must be in \d|Invalid isoformat|math domain|division by zero")


def clean_name(text: Any, n: int) -> str:
    """A name as part of a file's name: letters, digits and what is safe beside them, at most n characters -- never a path."""
    return re.sub(r"[^\w .,()-]+", "_", str(text or "")).strip(" ._")[:n] or "_"


def new_document(folder: str, area: str, made: date, stem: str) -> Tuple[int, str]:
    """A new PDF for a document Kontor writes, in the receipts folder under Export/Dokumente/<area>/<year>: (its open file, its
    path) -- never over a file (a number after the name instead), yours alone from the start."""
    folder = os.path.join(folder, *LETTERS_DIR, clean_name(area, 60), str(made.year))
    os.makedirs(folder, exist_ok=True)
    full, n = os.path.join(folder, stem + ".pdf"), 1
    while True:
        try:
            return os.open(full, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), full
        except FileExistsError:
            n += 1
            if n > 99:
                raise
            full = os.path.join(folder, "%s (%d).pdf" % (stem, n))


def why_not(e: OSError) -> str:
    """Why a document could not be written -- the system's words without the path (the page may stand on an iPhone); without any:
    the receipt folder could not be made (Belege.ensure_folder)."""
    return e.strerror or tr("s_belegordner_nicht_anlegbar")


def area_report_error(e: Exception) -> str:
    """Why no report of an area was made, in words (App.area_report_figures, area_report_pdf.chosen)."""
    k = str(e.args[0]) if e.args else ""
    if k == "period" and len(e.args) > 1 and e.args[1]:
        return tr("br_err_period_s") % e.args[1]
    return tr({"areas": "br_err_areas", "sections": "br_err_sections"}.get(k, "br_err_period"))


def lease_error(e: Exception) -> str:
    """What a lease that cannot be saved lacks, in words (leases.normalized names the field)."""
    k = str(e).split(" ")[0]
    words = {"lease": tr("mv_err_lease"), "units": tr("mv_err_units"), "units.kind": tr("mv_err_units"), "end": tr("mv_err_end"),
             "rents": tr("mv_err_rents"), "rents.reason": tr("mv_err_rents"), "rents.from": tr("mv_err_rents_from"),
             "rents.first": tr("mv_err_rents_first"), "vat": tr("mv_err_vat"), "vat.housing": tr("mv_err_vat_housing"),
             "adjust": tr("mv_err_adjust"), "adjust.kind": tr("mv_err_adjust"), "adjust.index.base": tr("mv_err_index_base"),
             "adjust.index.effective": tr("mv_err_adjust"), "adjust.steps": tr("mv_err_steps"), "adjust.index.none": tr("mv_err_nothing"),
             "adjust.steps.none": tr("mv_err_nothing"), "adjust.percent.none": tr("mv_err_nothing"),
             "company": tr("mv_err_company"), "month": tr("mv_err_month"), "recipient": tr("mv_err_recipient"),
             "index_letter.clause": tr("ix_err_clause"), "index_letter.none": tr("ix_err_none"), "index_letter.base": tr("ix_err_base"),
             "index_letter.threshold": tr("ix_err_threshold"), "index_letter.more": tr("ix_err_more"), "index_letter.wait": tr("ix_err_wait"),
             "index_letter.company": tr("ix_err_company"), "index_letter.recipient": tr("ix_err_recipient"),
             **{"reminder." + x: tr("rr_err_%s" % x) for x in ("none", "payers", "area", "offline", "stale", "letter_account", "company", "iban", "recipient",
                                                             "months", "seen", "until", "interest", "business", "rate", "costs", "flat", "changed", "undo")}}
    if k in ("index_letter.late", "index_letter.rebase"):        # (with the month: from when it can hold / the rent was agreed anew)
        m = (str(e).split(" ") + [""])[1]
        return tr("ix_err_late" if k == "index_letter.late" else "ix_err_rebase") % ("%s/%s" % (m[5:7], m[:4]) if re.fullmatch(r"\d{4}-\d{2}", m) else m)
    if k == "reminder.offline" and " " in str(e).strip():        # (with the account it is about)
        return tr("rr_err_offline_s") % str(e).split(" ", 1)[1].strip()
    return words.get(k) or tr("mv_err_value")


def reminder_ask(q: Dict[str, str]) -> dict:
    """What a preview's address asks of a reminder (arrears.figures): months and interest as they stand, the costs as a number, base
    rates entered by hand as "2027-07-01:1.77,..." -- what is none stays as it came (refused by name there)."""
    out: Dict[str, Any] = {"until": q.get("until") or "", "interest": q.get("interest") or "none", "flat": q.get("flat") == "1"}
    if q.get("months"):
        out["months"] = q["months"].split(",")
    if q.get("costs"):
        try:
            out["costs"] = float(q["costs"])
        except ValueError:
            out["costs"] = q["costs"]
    if q.get("rates"):
        try:
            out["rates"] = {k: float(v) for k, v in (x.split(":") for x in q["rates"].split(","))}
        except ValueError:
            out["rates"] = q["rates"]
    return out


def plain_json(obj: Any) -> None:
    """A request as a page sends it: no deeper than MAX_DEPTH, every text Unicode. A lone half of a surrogate pair ("\\ud800",
    which JSON lets through) can be neither saved nor sent back -- the answer itself was lost, the connection ended without one;
    a request nested a hundred thousand deep overflowed the reader (both found by tests/test_attacks.py). ValueError otherwise."""
    stack = [(obj, 0)]
    while stack:
        x, depth = stack.pop()
        if depth > MAX_DEPTH:
            raise ValueError(tr("s_json_zu_tief"))
        if isinstance(x, str):
            if _HALF_PAIR.search(x):
                raise ValueError(tr("s_text_kein_unicode"))
        elif isinstance(x, dict):
            for k, v in x.items():
                if _HALF_PAIR.search(k):
                    raise ValueError(tr("s_text_kein_unicode"))
                stack.append((v, depth + 1))
        elif isinstance(x, list):
            stack.extend((v, depth + 1) for v in x)


def said(e: Exception) -> str:
    """The text of a refusal for the page: Kontor's own -- not Python's ("invalid literal for int() with base 10"), which a
    value no check expected would otherwise show (a limit of "abc" in a query, a date that is none)."""
    text = str(e)
    return tr("s_ungueltige_anfrage") if not text or _PY_WORDS.search(text) else text


# Sync after a fetch in MoneyMoney (App.capture): at once when every account it fetches has been fetched anew; else this many
# seconds after the last new state seen (more after that: a sync again), at the latest SETTLE_MAX after the first one
SETTLE_SECONDS = 30
SETTLE_MAX = 180
ROUND_LOOK = 10                    # while MoneyMoney fetches (new data seen, the sync not run yet): a look this often
ROUND_STALE_DAYS = 7               # an account fetched that much before the latest one is not waited for (connection dead, account closed)
ROUND_MAX = 600                    # a fetch in MoneyMoney not through after this long (a code not entered): not waited for any more;
                                   # ... and how far apart the fetch times of one fetch of all accounts may lie (core.all_fetched)
WATCHED = 45                       # Kontor open and in front at the Mac (its page asked for the status this recently): a look every ROUND_LOOK
                                   # as well -- a booking typed in MoneyMoney is there while you look
LOOK_AGAIN = 5                     # back to Kontor (/api/sync/look): no new look when the last one is younger than this
SCHEDULE_AFTER_ERROR = 30          # a pass of the schedule failed: the next this much later
RETURN_SYNC = 60                   # back to Kontor: a sync when MoneyMoney was last read longer ago than this -- what the look cannot
                                   # see (a category or a text changed there, no balance moved) is there when you look
WRITER_FIRST = 3.0                 # what you assign goes into MoneyMoney first: a new report and what is worked out ahead wait for that, at most
                                   # this long (all at once, they took the processor from it: written after six seconds instead of one)
OUTCOME_WAIT = 10.0                # /api/categories/outcome waits at most this long for what becomes of categories on their way
OUTCOMES_MAX = 5000                # ... which are kept for this many transactions (in memory only)
WRITE_RETRY = 120                  # what waits to be written in MoneyMoney and could not be: tried again this much later, once it runs
WRITE_LOOK = 2.0                   # ... found MoneyMoney closed or locked: looked at this often (only whether its process runs) --
WRITE_UNLOCK_LOOK = 5.0            # written within seconds of opening it; while it runs locked, asked this often whether it is unlocked --
WRITE_UNLOCK_SLOW = (600.0, 30.0)  # locked longer than this (left locked, a night): only this often (each question is an Apple event)
PLAN_PARAMS = ("horizon_months", "inflation_percent_pa", "income_increase_percent_pa",
               "expense_increase_percent_pa", "return_percent_pa", "fi_real_return_percent")



def approval(raw) -> Tuple[Optional[Dict[str, dict]], Optional[str]]:
    """"Book selected": {mark: {amount, date, purpose, shown}} checked -- marks of Kontor, amount not zero, a real date, a short text."""
    if not isinstance(raw, dict) or len(raw) > 2000:
        return None, tr("s_freigabe_ungueltig")
    out: Dict[str, dict] = {}
    for key, ch in raw.items():
        acc, _, tag = str(key).partition("|")
        if not re.fullmatch(r"[0-9A-Za-z-]{8,64}", acc) or not TAG_RE.fullmatch(tag):
            return None, tr("s_markierung_ungueltig")
        ch = ch if isinstance(ch, dict) else {}
        c: dict = {}
        try:
            if ch.get("amount") not in (None, ""):
                c["amount"] = round(float(str(ch["amount"]).replace(",", ".")), 2)
                if not 0.01 <= abs(c["amount"]) <= 1e9:          # (also: no NaN, no infinity)
                    raise ValueError
            if ch.get("date"):
                d = date.fromisoformat(str(ch["date"]))
                if not date(1990, 1, 1) <= d <= date.today() + timedelta(days=366):
                    raise ValueError
                c["date"] = d.isoformat()
        except ValueError:
            return None, tr("s_aenderung_ungueltig")
        if ch.get("purpose") is not None:
            c["purpose"] = str(ch["purpose"])[:300]
        try:                    # the amount you saw (a mirrored booking: its day too): booked only if it is still the same
            if ch.get("shown") not in (None, ""):
                c["shown"] = round(float(ch["shown"]), 2)
                if not abs(c["shown"]) <= 1e12:                  # NaN or infinity would compare with nothing: refused
                    raise ValueError
            if ch.get("shown_day"):
                c["shown_day"] = date.fromisoformat(str(ch["shown_day"])).isoformat()
        except (TypeError, ValueError, OverflowError):
            return None, tr("s_aenderung_ungueltig")
        out[rules_bkey(acc, tag)] = c
    return out, None


def transfer_category(app: "App") -> Tuple[Optional[str], Callable[[str], bool]]:
    """Your category for transfers in MoneyMoney (the first the cash flow takes as one; None: there is none) and the check
    whether a category is one."""
    from report import transfer_check
    is_transfer = transfer_check(app.config)
    return next((p for p in (categorize.norm_cat(str(c.get("path") or c.get("name") or "")) for c in app.categories_raw
                             if not c.get("group") and not c.get("default")) if p and is_transfer(p)), None), is_transfer


def open_category_items(app: "App", year: Optional[int], area: Optional[str], minimum: Optional[float] = None, limit: int = 300, level: Optional[str] = None,
                        maximum: Optional[float] = None, direction: str = "") -> dict:
    """The bank bookings without a category, grouped by counterparty, each with Kontor's suggestion and how sure it is (the
    page Kategorisieren; by meaning too where the assistant's embeddings of transactions may be used)."""
    # in the areas and the period you chose there -- a year asked for (the assistant) instead of that period; `period` in the
    # answer: the one that applied (ISO days, "": open)
    kat = categorize.load(app.store)
    areas = bereiche_for(app.ledger, app.config)
    bereich_of = {a.uuid: b["id"] for b in areas for a in b["leaves"]}
    roles = account_roles(app.ledger, app.config)
    period = (date(year, 1, 1), date(year, 12, 31)) if year and 1 <= year <= 9999 else assign_period(app.config)
    hints, meaning = app.category_hints(kat, bereich_of, roles), app.tx_meaning()
    banks, skipped = bank_accounts(roles), assign_skipped(app.config, areas)
    tset = categorize.transfers(app.ledger, bereich_of)
    # kept while nothing it rests on changed -- the hints (the transactions, your assignments, MoneyMoney's categories, the
    # areas ...), the filters, the transfers the report paired, the embeddings: switching to the page answers at once. The
    # answer is shared: its callers only read it (a copy of the top, for what they add)
    key = (year, area, minimum, limit, level, maximum, direction, period, tuple(sorted(banks)), tuple(sorted(skipped)),
           json.dumps(bereich_of, sort_keys=True), meaning.sig if meaning is not None else None,
           hash(frozenset(tset)), id(app.ledger),
           hash(tuple((u, a.name, a.iban, a.currency) for u, a in app.ledger.accounts.items())))     # (the accounts' names it shows)
    with app._open_lock:
        cached = getattr(app, "_open_items", None)
        if cached and cached[0] is hints and cached[1] == key and not cached[3]:   # (the hints themselves: a new object may get
            res = cached[2]                                                      # an old one's id; by meaning only part per call:
        else:                                                                    # worked out anew until all are compared)
            res = categorize.open_items(kat, app.ledger, bereich_of, None, area, minimum, limit, banks, skipped, period, hints, meaning,
                                        level, maximum, direction)
            app._open_items = (hints, key, res, getattr(hints, "_meaning_rest", 0) if meaning is not None else 0)
    res = dict(res, period={"from": period[0].isoformat() if period[0] else "", "to": period[1].isoformat() if period[1] else ""},
               transfers=categorize.transfers_sig(tset))          # (as the report names it: the page asks anew once they differ)
    return res


AUTO_EVERY = 300                                              # seconds between two looks of the rule for electronic invoices (receipts_auto_tick)
AUTO_ROWS = 200                                               # ... and how many it shows (the page: what it would link, what it linked)
RECEIPT_FILES = ("receipts.json", "receipt-hints.json")       # the receipts and what their text proposes (receipts.Belege: entries, hints)
RULE_ROWS = 50                                                # transactions shown at a rule (Kategorisieren -> Regeln)
BOOKING_TRIED = "booking_tried"                               # state.json: bookings of the rules MoneyMoney did not answer in time (_note_bookings)
RULE_STEP = 500                                               # ... written in one go, each kept beforehand as sent (_flush_pending)
LETTER_FILES = ("letters.json",)                              # the letters made (App.letters_issued)


def _vat_invoices(app: "App") -> Tuple[Dict[int, List[str]], Dict[int, List[Optional[dict]]], List[Tuple[int, str]]]:
    """Of the receipts that are invoices, per transaction: their dates ("": none) -- and what the electronic ones among them say
    (vat.build_vat: invoices, einvoices). The kind of every receipt at a transaction, too (vat.with_receipt)."""
    from receipts import invoice_date_of, kind_of
    bl = Belege(app.store, app.config)
    hints = bl.hints()
    dates: Dict[int, List[str]] = {}
    facts: Dict[int, List[Optional[dict]]] = {}
    papers: List[Tuple[int, str]] = []
    for e in bl.entries():
        h = hints.get(e.get("id"))
        if isinstance(e.get("tx_id"), int):
            papers.append((e["tx_id"], kind_of(e, h)))
        if isinstance(e.get("tx_id"), int) and kind_of(e, h) == "invoice":
            f = (h or {}).get("einvoice")
            dates.setdefault(e["tx_id"], []).append(invoice_date_of(e, h))
            facts.setdefault(e["tx_id"], []).append(dict(f, dated=not e.get("invoice_date")) if einvoice_read.usable(f) else None)
    return dates, facts, papers


def area_of(app: "App", area_id: str) -> Optional[dict]:
    """The area (bereiche_for) of this id; None: no such area, nothing read yet."""
    return next((b for b in bereiche_for(app.ledger, app.config) if str(b["id"]) == str(area_id)), None) if app.ledger is not None else None


def tax_rows(app: "App", area_id: str) -> Tuple[list, list]:
    """What each payment of an area is for the tax (tax.area_rows), kept (App.keep): the VAT return, its rates and the lists
    of the tax page read the same ones."""
    import tax as tax_mod

    def make() -> Tuple[list, list]:                     # (all it reads, it reads here -- once what it rests on is noted)
        area = area_of(app, area_id)
        return tax_mod.area_rows(app.ledger, app.config, area, account_roles(app.ledger, app.config)) if area is not None else ([], [])
    return app.keep(("tax-rows", str(area_id)), make)


def tax_parts(app: "App", what: str, area_id: str) -> dict:
    """What the tax makes of an area's payments beside its overview (tax.build_tax of that area; "", an unknown one: of all of
    them), kept (App.keep) -- what: "registers", "charges", "forms" or "collect", as build_tax names them."""
    import tax as tax_mod

    def make() -> dict:
        today, got, area = date.today(), {}, area_of(app, area_id)
        # (only the form for letting takes the AfA of a calculation where a property has no register)
        afa = immo_afa_map(app.config, immo_results(app.config, today)) if what == "forms" else None
        tax_mod.build_tax(app.ledger, app.config, today, [area] if area is not None else bereiche_for(app.ledger, app.config),
                          account_roles(app.ledger, app.config), afa, **{what: got})
        return got
    return app.keep(("tax", what, str(area_id) if area_of(app, area_id) is not None else ""), make)


def vat_beside(app: "App") -> Dict[str, float]:
    """The interest and costs of a reminder in what the tenants paid (core.beside_rent), kept (App.keep)."""
    return app.keep(("vat-beside",), lambda: beside_rent(app.ledger, app.config, bereiche_for(app.ledger, app.config), app.letters_issued(), date.today()), LETTER_FILES)


def vat_rents(app: "App", area_id: str) -> Any:
    """The leases of an area against its payments, where it is taxed by what was agreed (vat_rent.book), kept (App.keep): every
    year of its VAT return and each of its payments read the same ones. None: none is needed, it files none."""
    import vat as vat_mod
    import vat_rent

    def make() -> Any:
        sett = vat_mod.settings(app.config, area_id)
        return vat_rent.book(tax_rows(app, area_id)[0], app.config, area_id, sett, app.letters_issued(), date.today(), vat_beside(app)) if sett is not None else None
    return app.keep(("vat-rent", str(area_id)), make, LETTER_FILES)


def actions(app: "App", more: List[dict]) -> List[dict]:
    """What Kontor did (Protokoll -> Aktionen, journal.view) -- more: the assistant's changes, for whom it may show them; its lookups on the
    internet are left out."""
    accs = app.ledger.accounts if app.ledger is not None else {}
    return journal.view(app.store, {u: (a.name, a.currency) for u, a in accs.items()}, [c for c in more if c.get("kind") != "web"])


def vat_areas(app: "App") -> Dict[str, str]:
    """{id: name} of the areas that file VAT returns (Konten & Regeln -> Steuer)."""
    import vat as vat_mod
    return {} if app.ledger is None else {str(b["id"]): b["name"] for b in bereiche_for(app.ledger, app.config) if vat_mod.settings(app.config, str(b["id"])) is not None}


def partnerships(app: "App") -> Dict[str, str]:
    """{id: name} of the areas a distribution can be worked out for: partnerships, sole traders, corporations."""
    return {} if app.ledger is None else {str(b["id"]): b["name"] for b in bereiche_for(app.ledger, app.config) if area_form(b) in PARTNERSHIPS + ("corporation",)}


def vat_return(app: "App", area_id: str, year: int) -> Optional[dict]:
    """The VAT return of one area for each period of a year -- from its payments (tax.area_rows), your rates, its leases (by what they
    say, where the area is taxed by what was agreed: vat_rents), the invoice dates of its receipts that are invoices (the kind yours,
    else as its text proposes it; a date as you entered it, else the one its electronic invoice states -- without either the payment
    counts by the day booked and the page says so) and what its electronic invoices say of the tax (those whose sums are right:
    einvoice_read.usable). Kept (App.keep). None: no such area; {"settings": None}: it files none."""
    if area_of(app, area_id) is None:
        return None
    return app.keep(("vat", str(area_id), year), lambda: _vat_return(app, area_id, year), RECEIPT_FILES + LETTER_FILES)


def _vat_return(app: "App", area_id: str, year: int) -> dict:
    import vat as vat_mod
    sett = vat_mod.settings(app.config, area_id)
    if sett is None:
        return {"year": year, "settings": None, "periods": [], "rates": [], "not_converted": [], "form": vat_mod.form(year, (app.config.get("tax") or {}).get("vat_forms"))}
    st = app.config.get("tax") or {}
    rows, fx = tax_rows(app, area_id)
    invoices, einvoices, papers = _vat_invoices(app)
    backed = vat_mod.with_receipt((t for t, _, _ in rows), papers)
    rent = vat_rents(app, area_id)
    args = (sett, vat_mod.rates(app.config), invoices, (st.get("vat_filed") or {}).get(area_id) or {}, date.today(), st.get("vat_of") or {})
    beside = vat_beside(app)
    got = vat_mod.build_vat(rows, year, *args, rent, einvoices, backed, beside)
    got["form"] = vat_mod.form(year, st.get("vat_forms"))
    moved = [p for p in got["periods"] if p["state"] == "changed"]
    if rent is not None and rent.items and moved:          # filed by the payments, the leases read since: said why it moved
        by_paid = {p["key"]: p["changed"] for p in vat_mod.build_vat(rows, year, *args, None, einvoices, beside=beside)["periods"]}
        for p in moved:
            p["by_rent"] = not by_paid[p["key"]]
    got["receipts"] = any(t.id in invoices for t, _, _ in rows)          # (its invoices are kept in Kontor: a missing one is said on the overview)
    got["not_converted"] = [{"account": a.name, "currency": (a.currency or "").upper()} for a in fx]       # (in no figure: named)
    return got


def read_vat_form(app: "App", data: Any) -> dict:
    """The ministry's form of the VAT return, read from its PDF (base64) on this Mac: {"year", "lines", "known": Kontor holds that
    year's itself}. Nothing is kept here -- the page saves the lines with the settings (tax.vat_forms), the file is let go."""
    import vat as vat_mod
    import vat_form
    try:
        raw = base64.b64decode(str(data or ""), validate=True)
    except (binascii.Error, ValueError):
        raise ValueError(tr("s_dateiinhalt_unlesbar"))
    if not raw.startswith(b"%PDF"):
        raise ValueError(tr("s_ustf_form"))
    try:
        got = vat_form.read(app.page_layout(raw))
    except receipt_text.TextUnavailable as e:
        raise ValueError(str(e))
    except vat_form.Unfit as e:
        raise ValueError(tr("s_ustf_kz") % e.kz if e.kz else tr("s_ustf_form" if e.code == "form" else "s_ustf_zeilen"))
    log.info("VAT form of %d read from the ministry's PDF", got["year"])
    return {"ok": True, **got, "known": got["year"] in vat_mod.FORMS}


def reminders_of(app: "App", at_mac: bool = True) -> dict:
    """What Kontor points out by itself (reminders.py), each kind only while it is switched on: "vat" -- per area that files VAT
    returns those due, past their day or changed since, and the input tax in them without an invoice ("missing", where Kontor keeps the area's); "fixed_rate" -- property loans whose fixed rate ends within a year;
    "payments" -- those that stand out (payments_unusual, without their bookings); "rent_invoice" -- leases that need a new one; "safety" -- the state of safety (safety_of)."""
    import vat as vat_mod
    out: Dict[str, list] = {"vat": [], "fixed_rate": [], "rent_invoice": [],
                            "payments": [{k: v for k, v in f.items() if k not in ("transactions", "ids")} for f in payments_unusual(app)]}
    today = date.today()
    if reminders.on(app.config, "vat") and app.ledger is not None:
        filed = (app.config.get("tax") or {}).get("vat_filed") or {}
        for area in bereiche_for(app.ledger, app.config):
            if vat_mod.settings(app.config, area["id"]) is None:
                continue
            years = [vat_return(app, area["id"], y) or {"periods": []} for y in (today.year - 1, today.year)]
            periods = [p for got in years for p in got["periods"]]
            due = reminders.vat_due(periods, filed.get(area["id"]))
            if any(due.values()):
                missing = reminders.vat_missing(periods, due) if any(got.get("receipts") for got in years) else None
                out["vat"].append(dict(due, area=area["id"], name=area["name"], **({"missing": missing} if missing else {})))
    if reminders.on(app.config, "fixed_rate"):
        ticks = (app.config.get("deadlines") or {}).get("done") or {}          # (ticked off under Fristen: said no more)
        out["fixed_rate"] = [{k: v for k, v in x.items() if k != "debt"} for x in rates_ending(app, today)
                             if "rate:%s:%s:%s" % (x["property"], x["loan"], x["until"]) not in ticks]
    if reminders.on(app.config, "rent_invoice"):
        out["rent_invoice"] = invoices_due(app)
    out["safety"] = safety_of(app, at_mac)
    return out


def rates_ending(app: "App", today: date) -> List[dict]:
    """The property loans whose fixed rate ends within twelve months (reminders.fixed_rates), over their active calculation."""
    return reminders.fixed_rates(app.config.get("real_estate"), immo_active,
                                 lambda im, inputs: calculated_loans(property_inputs(app.config, im, inputs), today), today)


def deadlines_of(app: "App") -> dict:
    """Fristen & Termine: the dates of the next twelve months (deadlines.py), each source asked for its own reckoning. {"today",
    "until", "items", "own" (your dates as kept), "owners" (what one can belong to), "gaps": what the list cannot say -- a
    source that failed is named, never left out in silence}."""
    import vat as vat_mod
    from report import _event_months
    today, cfg = date.today(), app.config
    kept = deadlines.clean(cfg.get("deadlines"))
    st = cfg.get("tax") or {}
    areas = bereiche_for(app.ledger, cfg) if app.ledger is not None else []
    props = [im for im in cfg.get("real_estate") or [] if isinstance(im, dict)]
    items: List[dict] = []
    gaps: List[dict] = []

    def take(what: str, href: str, make: Callable[[], List[dict]]) -> None:
        try:
            items.extend(make())
        except Exception as e:          # (one source in trouble takes only its own dates with it -- and the page says which)
            log.warning("Deadlines: a source failed (%s)", type(e).__name__)
            gaps.append({"text": tr("dl_luecke", what), "href": href, "failed": True})

    filed, chosen = st.get("vat_filed") or {}, st.get("returns") or {}
    for b in areas:
        files_vat = vat_mod.settings(cfg, b["id"]) is not None
        if files_vat:
            def of_vat() -> List[dict]:          # (asked at once, below)
                years = {y: got for y in (today.year - 1, today.year, today.year + 1) for got in [vat_return(app, b["id"], y)] if got}
                mine = filed.get(b["id"])
                return deadlines.vat(b, years, mine, today, reminders.on(cfg, "vat")) + deadlines.special_prepayment(b, years, mine, today)
            take("%s · %s" % (tr("dl_q_ust"), b["name"]), "#tax/vat", of_vat)
        take("%s · %s" % (tr("dl_q_steuer"), b["name"]), "#accounts/tax", lambda: deadlines.tax_returns(b, chosen.get(b["id"]), files_vat, today))
    open_ = [b for b in areas if b["id"] not in chosen]
    if open_:
        gaps.append({"text": tr("dl_steuer_offen", ", ".join(b["name"] for b in open_)), "href": "#accounts/tax"})
    if app.ledger is None:
        gaps.append({"text": tr("dl_keine_umsaetze"), "href": "#settings/moneymoney"})
    owner = {str(im.get("id")): str(im.get("area") or "") for im in props}
    ending: List[dict] = []

    def of_rates() -> List[dict]:
        ending.extend(rates_ending(app, today))
        return deadlines.fixed_rates(ending, owner, reminders.on(cfg, "fixed_rate"))
    take(tr("dl_rate"), "#properties", of_rates)
    series, told, due = price_index.known(app.price_state()), leases.told_of(app.letters_issued()), app.charges_due()
    for im in props:
        pid, name = str(im.get("id")), str(im.get("name") or "")
        at = "#properties/%s" % quote(pid, safe="")
        inputs = (immo_active(im) or {}).get("inputs")
        if isinstance(inputs, dict) and inputs.get("loans"):
            take("%s · %s" % (tr("dl_q_darlehen"), name), at + "?tab=calc",
                 lambda: deadlines.loans(im, inputs, calculated_loans(property_inputs(cfg, im, inputs), today), today, ending))
        if im.get("leases"):
            def of_leases() -> List[dict]:
                state = app.letter_state(pid)
                got, bad = deadlines.tenancies(im, series, told, {k: v["due"] for k, v in state.items() if v["needed"] and v["issued"]}, today,
                                               reminders.on(cfg, "rent_invoice"))
                if bad:
                    gaps.append({"text": tr("dl_vertrag_offen", name), "href": at + "?tab=leases"})
                return got
            take("%s · %s" % (tr("dl_q_miete"), name), at + "?tab=leases", of_leases)
        take("%s · %s" % (tr("dl_q_nk"), name), at + "?tab=charges", lambda: deadlines.charges(im, due.get(pid) or []))
    planned, shown = app.plan_all()["areas"], app.dataset(shared=True).get("areas") or {}
    for b in areas:
        take("%s · %s" % (tr("dl_q_plan"), b["name"]), "#planning",
             lambda: deadlines.events(b, (planned.get(b["id"]) or {}).get("events"), today, _event_months)
             + deadlines.cash(b, ((shown.get(b["id"]) or {}).get("plan_figures") or {}).get("below_zero"), today, reminders.on(cfg, "cash")))
    names = {"area:%s" % b["id"]: b["name"] for b in areas}
    whose = {k: k.partition(":")[2] for k in names}
    for kind, xs in (("property", props), ("investment", [x for x in cfg.get("investments") or [] if isinstance(x, dict)])):
        names.update({"%s:%s" % (kind, x.get("id")): str(x.get("name") or "") for x in xs})
        whose.update({"%s:%s" % (kind, x.get("id")): str(x.get("area") or "") for x in xs})
    items += deadlines.own(kept["own"], names, today, whose)
    return {"today": today.isoformat(), "until": deadlines.until(today).isoformat(), "items": deadlines.gather(items, kept["done"], today),
            "own": kept["own"], "owners": [{"id": k, "name": v, "area": whose[k]} for k, v in names.items()], "gaps": gaps}


def deadlines_file(app: "App", area: str, names: bool) -> Optional[bytes]:
    """The dates still to come as a calendar file (calendar_file.py), of one area or of all -- None: there is none. Made on a click
    on the page only; nothing of it is sent, and only the mark in its events is kept."""
    import calendar_file
    from model import shown_eur
    got = deadlines_of(app)
    items = calendar_file.wanted((x for x in got["items"] if not area or x["area"] == area), date.fromisoformat(got["today"]))
    if not items:
        return None
    with RULES_LOCK:                          # (this Kontor's mark in its events: made once, then kept -- the next file names them alike)
        kept = deadlines.clean(app.config.get("deadlines"))
        if not kept.get("calendar"):
            kept["calendar"] = secrets.token_hex(16)
            app.save_config(dict(copy.deepcopy(app.config), deadlines=kept))
    return calendar_file.calendar(items, names, datetime.now(timezone.utc).replace(tzinfo=None), shown_eur, kept["calendar"])


def deadlines_change(app: "App", body: dict) -> Tuple[int, dict]:
    """Fristen & Termine: a date of your own saved (own_save: "entry") or deleted (own_delete: "id"), a date ticked off or
    taken back (done: "key", "on") -- the answer: the list as it stands then."""
    act, today = str(body.get("action") or ""), date.today()
    with RULES_LOCK:                          # (read, changed and saved in one go: nothing saved meanwhile is lost)
        kept = deadlines.clean(app.config.get("deadlines"))
        if act == "own_save":
            e = deadlines.entry(body["entry"]) if isinstance(body.get("entry"), dict) else None
            if e is None:
                return 400, {"error": tr("dl_eintrag_ungueltig")}
            old = next((x for x in kept["own"] if x["id"] == e["id"]), None)
            if old is None and len(kept["own"]) >= deadlines.MOST_OWN:
                return 400, {"error": tr("dl_zu_viele", deadlines.MOST_OWN)}
            if old is None and e["id"]:          # (deleted meanwhile in another window)
                return 404, {"error": tr("dl_eintrag_weg")}
            same = old is not None and (old["date"], old["yearly"]) == (e["date"], e["yearly"])
            e.update(id=old["id"] if old else secrets.token_hex(6), added=old["added"] if same else today.isoformat())
            kept["own"] = [e if x is old else x for x in kept["own"]] + ([] if old else [e])
        elif act == "own_delete":
            left = [x for x in kept["own"] if x["id"] != str(body.get("id"))]
            if len(left) == len(kept["own"]):
                return 404, {"error": tr("dl_eintrag_weg")}
            kept["own"] = left
            kept["done"] = {k: d for k, d in kept["done"].items() if not k.startswith("own:%s:" % body.get("id"))}
        elif act == "done":
            key = body.get("key")
            if not isinstance(key, str) or len(key) > 400 or key.partition(":")[0] not in deadlines.TICKS:          # (only what Kontor does not see)
                return 400, {"error": tr("dl_haken_ungueltig")}
            kept["done"].pop(key, None)
            if body.get("on") is not False:
                kept["done"][key] = today.isoformat()
        else:
            return 400, {"error": tr("s_unbekannte_aktion")}
        kept["done"] = deadlines.pruned(kept["done"], kept["own"], today)
        app.save_config(dict(copy.deepcopy(app.config), deadlines=kept))
    log.info("Deadlines: %s", act)
    return 200, dict(deadlines_of(app), ok=True)




def safety_of(app: "App", at_mac: bool) -> List[dict]:
    """The state of safety as "Offen" and Einstellungen → Zugang tell it (safety.py) -- on an iPhone only the wrong sign-ins:
    what this Mac is asked, and what is put right only there, is told there."""
    if app.DEMO or not reminders.on(app.config, "safety"):
        return []
    if not at_mac:
        return app.tries.told()
    return app.tries.told() + safety.of_mac(app.mac_safety(), (app.store.load(safety.FILE, {}) or {}).get("backup"),
                                            app.devices.all() if app.devices is not None else [], date.today())


def vat_rates(app: "App", area_ids: List[str]) -> List[dict]:
    """The categories of the payments of these areas (all years), each with its VAT -- yours or Kontor's proposal (vat.category_rates):
    the areas as chosen on the page, before they are saved."""
    import vat as vat_mod
    if app.ledger is None:
        return []
    chosen, seen, out = vat_mod.rates(app.config), set(), []
    for area in bereiche_for(app.ledger, app.config):
        if area["id"] in area_ids:
            for c in vat_mod.category_rates(tax_rows(app, area["id"])[0], chosen):
                if c["path"] not in seen:
                    seen.add(c["path"]); out.append(c)
    return sorted(out, key=lambda c: (c["side"] != "out", c["path"].lower()))


def area_registers(app: "App", area_id: str) -> Dict[str, dict]:
    """The registers (depreciation.build) of the properties of an area (all areas: "") as the tax counts them -- its payments
    read anew (tax.build_tax of that area only): property id -> register."""
    if app.ledger is None:
        return {}
    return tax_parts(app, "registers", area_id)


def property_register(app: "App", pid: str) -> Optional[dict]:
    """A property's register as the tax counts it (area_registers), with which of its bookings have a receipt. None: no such
    property, or nothing to write off."""
    im = next((x for x in app.config.get("real_estate") or [] if isinstance(x, dict) and str(x.get("id")) == pid), None)
    if im is None or app.ledger is None:
        return None
    reg = area_registers(app, str(im.get("area") or "")).get(pid)
    if reg is None:
        return None
    ids = {b["id"] for b in reg["bookings"]}
    with_receipt: Dict[int, int] = {}
    for e in Belege(app.store, app.config).entries():
        if e.get("tx_id") in ids:
            with_receipt[e["tx_id"]] = with_receipt.get(e["tx_id"], 0) + 1
    return dict({k: v for k, v in reg.items() if k not in ("tax_parts", "deductible")},
                bookings=[dict(b, receipts=with_receipt.get(b["id"], 0)) for b in reg["bookings"]])


def register_rows(app: "App", area_id: str, year: int) -> Optional[Tuple[list, set]]:
    """The register of each property of an area for the package (Anlagenverzeichnis): land, the building with each addition,
    inventory, upkeep spread (§ 82b) -- cost, method, AfA of the year and what is left at its end; (rows, bold rows) or None."""
    regs = area_registers(app, area_id)
    names = {str(x.get("id")): str(x.get("name") or "") for x in app.config.get("real_estate") or [] if isinstance(x, dict)}
    eur = money("EUR")
    rows, bold = [], set()
    y = str(year)
    for pid, reg in regs.items():
        if not reg.get("counted") or str(reg.get("owner")) != str(area_id):
            continue                                     # (only planned, or counted in another area)
        nm = names.get(pid, pid)
        ry = reg["years"].get(y) or {}
        b = dict(reg["building"], additions=[a for a in reg["building"]["additions"] if a["start"][:4] <= y])
        b["cost"] = round(max(sum(a["cost"] for a in b["additions"]), 0.0), 2)
        if not b["additions"] and not ry:
            continue                                     # (nothing of it by the end of that year)
        rows.append([nm, tr("dep_grund"), reg["settings"].get("from") or "", Fmt(reg["land"], eur), tr("dep_keine_afa"), None, Fmt(reg["land"], eur)])
        for a in b["additions"]:
            rows.append([nm, tr("dep_zugang_%s" % a["what"]) + ("" if a["source"] == "booked" else " (%s)" % tr("dep_quelle_%s" % a["source"])),
                         a["start"], Fmt(a["cost"], eur), "", None, None])
        how = tr("dep_m_degressiv") if b["method"] == "degressive" else tr("dep_m_linear", _pct_text(b["rate"]))
        rows.append([nm, tr("dep_gebaeude"), "", Fmt(b["cost"], eur), how, Fmt(ry.get("building") or 0.0, eur),
                     Fmt(ry.get("building_book") or 0.0, eur)]); bold.add(len(rows) - 1)
        for a in [a for a in reg["assets"] if a["start"][:4] <= y]:
            how = tr("dep_m_gwg") if a["kind"] == "gwg" else i18n.trn("dep_m_jahre", a.get("life") or 0, _pct_text(a.get("life") or 0))
            rows.append([nm, a["name"], a["start"], Fmt(a["cost"], eur), how, Fmt(a["afa"].get(y) or 0.0, eur),
                         Fmt(a["book"][y], eur) if y in a.get("book", {}) else None])
        for sp in [sp for sp in reg["spread"] if min(sp["parts"]) <= y]:
            rows.append([nm, tr("dep_verteilt", sp["name"]), "", Fmt(sp["cost"], eur), tr("dep_m_82b", sp["years"]),
                         Fmt(sp["parts"].get(y) or 0.0, eur), None])
        rows.append([nm, tr("dep_afa_summe"), "", None, "", Fmt(ry.get("afa") or 0.0, eur), None]); bold.add(len(rows) - 1)
    return (rows, bold) if rows else None


def _pct_text(v: float) -> str:
    """2.5 -> "2,5" (German) / "2.5"."""
    return ("%g" % round(float(v), 4)).replace(".", "," if i18n.lang() == "de" else ".")


def _rents_a_home(im: dict, lzs: List[dict]) -> bool:
    """What a property lets where a rent's category does not say it: a home -- by its register or calculation, else its leases."""
    s = depreciation.settings(im.get("depreciation"))
    if "housing" in s:
        return bool(s["housing"])
    kinds = {u["kind"] for lz in lzs for u in lz.get("units") or []}
    if kinds:
        return "housing" in kinds
    calc = next((k for k in im.get("calcs") or [] if isinstance(k, dict) and k.get("active")), None)
    facts = depreciation.calc_facts((calc or {}).get("inputs"))
    return bool(facts["housing"]) if facts and "housing" in facts else True


def rental_forms(app: "App", area_id: str, year: int) -> Optional[dict]:
    """The form for letting of an area and tax year (_rental_forms), kept (App.keep). None: no such area."""
    if area_of(app, area_id) is None:
        return None
    return app.keep(("rental-forms", str(area_id), year), lambda: _rental_forms(app, area_id, year), LETTER_FILES)


def _rental_forms(app: "App", area_id: str, year: int) -> Optional[dict]:
    """The form for letting of an area and tax year (rental_form.area_forms: Anlage V, a partnership's Anlage FE-V-Objekt): each
    object's lines from its payments as the tax counts them (tax.build_tax), its leases, register and service charges. "form"
    None: an area whose form declares no income from letting (a business), None: no such area."""
    import rental_form
    import tax as tax_mod
    import vat as vat_mod
    from report import area_form
    if app.ledger is None:
        return None
    area = next((b for b in bereiche_for(app.ledger, app.config) if str(b["id"]) == str(area_id)), None)
    if area is None:
        return None
    entity = area_form(area) or ("private" if area.get("kind") == "private" else "company")
    if entity not in rental_form.ENTITIES:
        return {"year": year, "entity": area_id, "form": None, "objects": [], "partners": [], "choices": {}}
    got = tax_parts(app, "forms", str(area["id"]))
    st = app.config.get("tax") or {}
    own = {"tax": dict(st, vat_beside=vat_beside(app))}
    ims = {str(x.get("id")): x for x in app.config.get("real_estate") or [] if isinstance(x, dict)}

    def ctx_of(ids: List[str]) -> dict:
        mine = [ims[i] for i in ids if i in ims]
        lzs = [lz for im in mine for lz in property_leases(im)]
        cats: Dict[str, dict] = {}
        for im in mine:
            cats.update(service_charges.settings(im.get("charges"))["cats"])
        chosen = vat_mod.rates(app.config)
        return {"mine": st.get("rental_rows") or {}, "cats": cats, "leases": lzs, "home": _rents_a_home(mine[0], lzs) if mine else True,
                "vat": lambda t, path, brings: vat_mod.rate_in(app.config, area_id, t, path, brings, chosen), "beside": lambda t: vat_mod.beside_in(own, t),
                "refs": lambda t: tax_mod.period_refs("%s %s" % (t.purpose, t.booking_text), t.booking_date)}
    out = rental_form.area_forms(got.get((area["id"], year)) or {}, entity, year, i18n._load().get("tax_darlehen_ohne_objekt") or [], ctx_of,
                                 _partner_spans(app.config, area_id, year))
    out.update(year=year, entity=area_id, choices={k: [{"row": r, "name": out["form"]["lines"][r]["name"], "line": out["form"]["lines"][r]["line"]} for r in v]
                                                   for k, v in rental_form.CHOICES.items()})
    return out


def _area_of(config: dict, area_id: str) -> dict:
    return next((a for a in config.get("areas") or [] if isinstance(a, dict) and str(a.get("id")) == str(area_id)), {})


def _partner_spans(config: dict, area_id: str, year: int, span: Optional[Tuple[date, date]] = None) -> List[dict]:
    """The partners of an area through a year (areas[].partners, partners_before): partners.spans -- of an area that is no
    partnership (any more) today's list alone: its result is not split (tax.build_tax)."""
    area = _area_of(config, area_id)
    return partners.spans(area if area_form(area) in PARTNERSHIPS else {"partners": area.get("partners")}, year, span)


def _partner_label(name: str, p: dict) -> str:
    """A partner with the share of a year: "Anna (50 %)", in a year with a change "Anna (50 % bis 30.06.2026, 33,33 % ab 01.07.2026)"."""
    return tr("s_stp_prozent_von", name, _pct_text(p["percent"])) if p.get("percent") is not None else "%s (%s)" % (name, _share_steps(p))


def _share_steps(p: dict) -> str:
    """The shares of a year in which they changed: "50 % bis 30.06.2026, 33,33 % ab 01.07.2026" (as the page writes them: shareText)."""
    day = lambda s: "%s.%s.%s" % (s[8:10], s[5:7], s[:4])
    out, before = [], None
    for x in p["steps"]:
        # (its first day said too where it does not follow the one before: no partner in between)
        since = x["from"][5:] != "01-01" and (before is None or date.fromisoformat(before["until"]) + timedelta(days=1) != date.fromisoformat(x["from"]))
        ends = x["until"][5:] != "12-31"
        out.append(tr("anteil_von_bis", _pct_text(x["percent"]), day(x["from"]), day(x["until"])) if since and ends else
                   tr("anteil_bis", _pct_text(x["percent"]), day(x["until"])) if ends else tr("anteil_ab", _pct_text(x["percent"]), day(x["from"])))
        before = x
    return ", ".join(out)


def _business_year(app: "App", area_id: str, year: int, today: date) -> dict:
    """What a trading partnership or sole trader earned in the business year that ends in a year, and the trade tax on it
    (distributions.trade_tax): the profit before trade tax you typed in, else as its bookkeeping has it (accounting.Books.profit);
    the municipality's multiplier of the year, else the last one entered before; the assessed base, if entered. "span": the business
    year, where it is not the calendar year; "asof": the day up to which the profit goes."""
    typed = (((app.config.get("tax") or {}).get("trade") or {}).get(str(area_id))) or {}
    mine, books = typed.get(str(year)) or {}, app.books.profit(str(area_id), year)
    own = books["v"] / 100 if books and books["v"] is not None else None
    profit = mine.get("profit") if mine.get("profit") is not None else own
    since = max((y for y, v in typed.items() if y <= str(year) and v.get("multiplier") is not None), default=None)
    multiplier = typed[since]["multiplier"] if since else None
    base, tax = distributions.trade_tax(profit, multiplier, mine.get("base"))
    month_end = lambda m: date(int(m[:4]), int(m[5:7]), calendar.monthrange(int(m[:4]), int(m[5:7]))[1])
    first, last = (date.fromisoformat(books["from"] + "-01"), month_end(books["end"])) if books else (date(year, 1, 1), date(year, 12, 31))
    asof = min(last, today) if mine.get("profit") is not None or not books else month_end(books["to"])
    return {"profit": profit, "typed": mine.get("profit"), "books": books and {"profit": own, "result": books["result"] / 100, "tax": None if books["tax"] is None else -books["tax"] / 100,
                                                                              **{k: books[k] for k in ("from", "to", "end", "ready", "assumed", "mixed")}},
            "multiplier": multiplier, "multiplier_since": since, "base": base, "base_typed": mine.get("base"), "base_worked_out": distributions.trade_tax(profit, multiplier)[0], "trade_tax": tax,
            "span": None if (first.month, first.day) == (1, 1) else (first, last), "asof": asof, "running": last >= today}


def distribution(app: "App", area_id: str, year: int, today: Optional[date] = None) -> Optional[dict]:
    """What a partnership can pay its partners for their tax of a year (Steuer → Ausschüttung, distributions.py). One that lets property:
    its result as the tax page has it, the partners from the area, what they took out from its bookings (the cash flow's rows of
    the partners), its money and what is due from the report with its planning. Only read: nothing is paid or booked.
    A trading one or a sole trader ("business"): its profit before trade tax (_business_year), each one's tax less what of the trade tax is
    set off against it. A corporation (distributions.payout): its profit instead. Neither ("partners" and "corporation" None): "form" says what it is; None: no such area."""
    import tax as tax_mod
    if app.ledger is None:
        return None
    areas = bereiche_for(app.ledger, app.config)
    area = next((b for b in areas if str(b["id"]) == str(area_id)), None)
    if area is None:
        return None
    form = area_form(area)
    out: dict = {"year": year, "entity": area_id, "form": form, "partners": None, "corporation": None, "business": None}
    if form not in PARTNERSHIPS + ("corporation",):
        return out
    today, st, sett = today or date.today(), app.config.get("tax") or {}, distributions.settings(app.config, area_id)
    roles = account_roles(app.ledger, app.config)
    b, money = _funds_plan(app, area_id), None
    if b is not None:
        owed, unpaid = _vat_owed(app, area_id, today)
        money = distributions.funds(b, owed, sett["months"], sett["reserve"], _loan_payments(app, area, b, roles), _capital_accounts(app.ledger, roles))
        money.update(vat_unpaid=unpaid, vat_special=_vat_special(app, area_id, today, sett["months"]), events_now=_events_now(b, app.plan_for(area_id)),
                     skipped=[a.name for a in area["leaves"] if roles.get(a.uuid) == "cash" and foreign_currency(a)])
    payments, put_in, since = _withdrawals(app, area, areas, b, roles)
    if form == "corporation":
        typed = (st.get("profit") or {}).get(str(area_id)) or {}
        mine = typed.get(str(year)) or {}
        # (what is left of a year's profit is carried forward into the next one's: with a later one known, only that is still to pay out)
        later = min((int(y) for y, v in typed.items() if int(y) > year and v.get("profit") is not None), default=None)
        got = distributions.payout(None if later else mine.get("profit"), mine.get("paid") or 0.0, area.get("share") or None, money["available"] if money else None)
        # (what the profit was paid out in: the year after, for a payment before it the user types it in all the same)
        since = [x for x in payments or () if x["date"][:4] == str(year + 1)]
        return dict(out, corporation=dict(got, profit=mine.get("profit"), paid=mine.get("paid"), share=area.get("share") or None, later=later), money=money, settings=sett,
                    since=round(-sum(x["amount"] for x in since), 2))
    business = {y: _business_year(app, area_id, y, today) for y in (year, year - 1)} if form == "trading_partnership" else {}
    got = [] if business else tax_mod.build_tax(app.ledger, app.config, today, [area], roles, immo_afa_map(app.config, immo_results(app.config, today)))["entities"]
    years = got[0]["years"] if got else {}
    choices = st.get("partner_of") or {}
    learned = distributions.learn(payments or [], choices)
    spans = {y: _partner_spans(app.config, area_id, y, business[y]["span"] if business else None) for y in (year, year - 1)}

    def of(y: int) -> Tuple[dict, List[dict]]:
        w = business.get(y)
        if w is None:
            people = partners.of_objects(spans[y], ((years.get(str(y)) or {}).get("properties_list") or {}).values())
        else:
            people = [] if w["profit"] is None or not any(s["partners"] for s in spans[y]) else partners.of_year(spans[y], partners.by_days(w["profit"], spans[y], w["asof"]))
            distributions.set_off(people, spans[y][-1]["partners"], w["base"], w["trade_tax"])
        mine = [dict(x) for x in payments or () if x["year"] == y]
        # (someone who took money out without a part in the year: named all the same)
        distributions.assign(mine, people or partners.of_year(spans[y], [0.0] * len(spans[y])), choices, learned)
        whole = payments is not None and (since is None or since <= "%d-01" % y)
        return distributions.result(y, people, mine if whole else None, money["available"] if money else None, w["asof"] if w else today, w["span"] if w else None), mine
    J = years.get(str(year)) or {}
    res, mine = of(year)
    before, _ = of(year - 1)
    late = 0.0 if before["tax"] is None or before["taken"] is None else round(sum(max(p["tax"] - p["taken"], 0.0) for p in before["partners"]) - before["unassigned"], 2)
    if business:
        w = business[year]
        out.update(res, running=w["running"], result=w["profit"], objects=[], open=None, afa=0.0, business={k: v for k, v in w.items() if k not in ("span", "asof")} | {
            "span": w["span"] and [d.isoformat() for d in w["span"]], "asof": w["asof"].isoformat()})
    else:
        out.update(res, running=year == today.year, objects=[{"name": k, "result": v["result"]} for k, v in (J.get("properties_list") or {}).items()],
                   result=round(sum(v["result"] for v in (J.get("properties_list") or {}).values()), 2), open=J.get("uncategorized_flag"),
                   afa=round(sum(v.get("depreciation") or 0.0 for v in (J.get("properties_list") or {}).values()), 2))
    out.update(money=money, settings=sett, payments=sorted(mine, key=lambda x: (x["date"], x["id"])), put_in=round(put_in.get(year, 0.0), 2), since=since,
               names=[p["name"] for p in partners.of_year(spans[year], [0.0] * len(spans[year]))], before=late if late > 0.005 else None)
    return out


def _funds_plan(app: "App", area_id: str) -> Optional[dict]:
    """The area's figures with its planning, over at least the months a distribution looks ahead -- settings the planning cannot be
    calculated with: by the standard (as App.dataset shows it). A loan's row says where you entered its payment ("payment")."""
    plan = dict(app.plan_for(area_id) or {})
    try:
        plan["horizon_months"] = max(int(float(plan.get("horizon_months") or 24)), distributions.MONTHS_MAX)
    except (TypeError, ValueError, OverflowError):
        plan["horizon_months"] = 24
    b = _plan_run(app, area_id, plan) or _plan_run(app, area_id, {})
    if b is None:
        return None
    loans = plan.get("loans") if isinstance(plan.get("loans"), dict) else {}
    named = {r["id"]: next((n for n in (r.get("row_name"), r["name"]) if n in loans), r["name"]) for r in b["balance"]["rows"] if not r["group"]}
    for sec in b["cashflow"]["sections"]:
        for z in sec["rows"]:
            mine = loans.get(named.get(z.get("account")))
            entered = mine.get("payment") if isinstance(mine, dict) else None
            if sec["name"] == "financing" and isinstance(entered, (int, float)) and entered > 0 and z.get("plan"):
                z["plan"]["payment"] = float(entered)
    return b


def _capital_accounts(ledger, roles: Dict[str, str]) -> Set[str]:
    """The partners' capital accounts: what is paid from them is a withdrawal. A partner's loan is none -- it is owed, and paid back
    by its own rate like any other."""
    return {u for u in shareholder_ids(ledger, roles) if not re.search(r"darlehen|kredit", ledger.accounts[u].name.lower())}


def _loan_payments(app: "App", area: dict, b: dict, roles: Dict[str, str]) -> Dict[str, List[Tuple[date, float]]]:
    """What left an area's cash accounts for its loans, each booking with its day: those behind the cash flow's rows of interest and
    repayment (distributions.loan_rates: by the loan's account, else "row " and the row). A payment that came back (the same amount
    within a month) is none."""
    ids = (app.store.load_shared("cf-ids.json", {}) or {}).get(str(area["id"])) or {}
    of: Dict[int, str] = {}
    for z in next((s["rows"] for s in b["cashflow"]["sections"] if s["name"] == "financing"), []):
        if z.get("kind") in ("interest", "repayment", "drawdown"):         # (a rate that came back stands as money taken up)
            for lst in (ids.get("financing\u001f" + z["row"]) or {}).values():
                of.update({i: z.get("account") or "row " + z["row"] for i in lst})
    cash = {a.uuid for a in area["leaves"] if roles.get(a.uuid) == "cash" and not foreign_currency(a)}
    out: Dict[str, List[Tuple[date, float]]] = collections.defaultdict(list)
    for t in sorted((t for t in app.ledger.txs if t.id in of and t.account_uuid in cash and t.booked), key=lambda t: (t.booking_date, t.amount > 0)):
        paid = out[of[t.id]]
        if t.amount < 0:
            paid.append((t.booking_date, round(-t.amount, 2)))
        else:
            back = [x for x in paid if abs(x[1] - t.amount) < 0.005 and (t.booking_date - x[0]).days <= 31]
            if back:
                paid.remove(back[-1])
    return out


def _events_now(b: dict, plan: dict) -> List[dict]:
    """Your planned events of the running month that take money from the accounts (an expense, a transfer to somewhere else than another
    of them): whether they are paid already nobody can tell -- named, not deducted."""
    leaves, month, out = [r for r in b["balance"]["rows"] if not r["group"]], b["actual_until"], []

    def cash(ref) -> bool:                       # (none named, or one that is gone: the accounts -- as the planning takes it)
        r = next((r for r in leaves if isinstance(ref, str) and ref and (ref.split("|")[0].strip() == r["id"] or ref.split("|")[-1].strip() == r["name"])), None)
        return r is None or r["role"] == "cash"
    for ev in plan.get("events") if isinstance(plan.get("events"), list) else []:
        if not (isinstance(ev, dict) and ev.get("active", True) and isinstance(ev.get("amount"), (int, float)) and _event_months(ev, [month])):
            continue
        kind = ev.get("kind") or "reallocation"
        if kind == "expense" or (kind != "income" and cash(ev.get("date_from")) and not cash(ev.get("after"))):
            out.append({"text": str(ev.get("text") or ""), "amount": round(float(ev["amount"]), 2)})
    return out


VAT_EARLY = 25         # days before its day a payment of another amount than the return's can be this return's
VAT_LATE = 31          # days after its day a return without a payment still counts as owed; later it is only named


def _vat_owed(app: "App", area_id: str, today: date) -> Tuple[List[dict], List[dict]]:
    """The VAT an area still has to pay, by period: the running one as far as it goes, each one ended whose payment is not booked
    (_vat_paid). One changed since you filed it: what it is more than was paid. Not deducted but named, as the
    second: one past its day by more than VAT_LATE days that "Offen" does not ask for (reminders.vat_due) -- it may have been paid
    from elsewhere, or set off. A refund is not counted."""
    import vat as vat_mod
    if vat_mod.settings(app.config, area_id) is None:
        return [], []
    periods = [p for y in (today.year - 1, today.year) for p in (vat_return(app, area_id, y) or {"periods": []})["periods"]
               if p["state"] != "before" and p["from"] <= today.isoformat()]
    due = reminders.vat_due(periods, ((app.config.get("tax") or {}).get("vat_filed") or {}).get(area_id))
    look = {x["key"] for k in ("overdue", "open") for x in due[k]}
    paid = _vat_paid(app, area_id, periods)
    owed: List[dict] = []
    unpaid: List[dict] = []
    for p in periods:
        now, was = round(p["kz"]["83"], 2), round(float((p["filed"] or {}).get("83") or 0.0), 2)
        if p["key"] in paid:
            amount = round(now - (now if paid[p["key"]] is None else paid[p["key"]]), 2) if p["state"] == "changed" else 0.0
        else:
            amount = now if p["state"] != "filed" else was
        if amount > 0.005:
            late = p["due"] < (today - timedelta(days=VAT_LATE)).isoformat() and p["key"] not in look
            (unpaid if late else owed).append({"key": p["key"], "due": p["due"], "amount": amount, "running": p["state"] == "running"})
    return owed, unpaid


def _vat_paid(app: "App", area_id: str, periods: List[dict]) -> Dict[str, Optional[float]]:
    """The periods (vat.build_vat) whose payment is booked, with its amount -- each payment covers one, after its end: first those of exactly the
    amount (as filed, or as it is) that can be a tax at all (report.may_pay_tax), the nearest to its day first -- the same rent has the same VAT every month --, then a payment
    of another amount that names the VAT (and no other year), from VAT_EARLY days before the day -- the special prepayment of 10
    February is none for January, due in March -- up to VAT_LATE days after it (None: you filed
    something else than Kontor has)."""
    said = reader(app.config)
    out = [(t.booking_date, round(-t.amount, 2), t.purpose if pays_vat(said(path), t.name, t.purpose) else None, t.id)
           for t, what, path in tax_rows(app, area_id)[0] if t.amount < 0 and what != "interest" and may_pay_tax(said(path), t.name)]     # (interest: charged on a loan)
    ended = [p for p in periods if p["state"] != "running"]
    day = date.fromisoformat
    amounts = lambda p: {round(p["kz"]["83"], 2)} | ({round(float(p["filed"].get("83") or 0.0), 2)} if p["filed"] else set())
    pairs = [(abs((d - day(p["due"])).days), 0, p["key"], i) for p in ended for d, v, _, i in out if v > 0.005 and d > day(p["to"]) and v in amounts(p)]
    pairs += [(abs((d - day(p["due"])).days), 1, p["key"], i) for p in ended for d, v, text, i in out
              if max(day(p["to"]), day(p["due"]) - timedelta(days=VAT_EARLY)) < d <= day(p["due"]) + timedelta(days=VAT_LATE)
              and v not in amounts(p) and text is not None and distributions.year_named(text, d.year) in (d.year, int(p["to"][:4]))]
    done: Dict[str, Optional[float]] = {}
    used: Set[int] = set()
    paid = {i: v for _, v, _, i in out}
    for _, other, key, i in sorted(pairs, key=lambda x: (x[1], x[0], x[2], x[3])):
        if key not in done and i not in used:
            done[key] = None if other else paid[i]
            used.add(i)
    return done


def _vat_special(app: "App", area_id: str, today: date, months: int) -> bool:
    """Whether the special prepayment of the permanent extension (1/11 of the year before, due 10 February) falls into the next
    months: Kontor does not work it out, so it is named."""
    import vat as vat_mod
    sett = vat_mod.settings(app.config, area_id)
    return bool(sett and sett["extension"] and sett["mode"] == "monthly" and any((today.month - 1 + k) % 12 == 1 for k in range(0 if today.day <= 10 else 1, months + 1)))


def _withdrawals(app: "App", area: dict, areas: List[dict], b: Optional[dict], roles: Dict[str, str]) -> Tuple[Optional[List[dict]], Dict[int, float], Optional[str]]:
    """What left an area's cash accounts to its partners -- the bookings behind the cash flow's rows of the partners and of their
    capital accounts --, each with the year it is for (distributions.year_named); per year what the partners put in, which is
    only named; and the first month the report reads, where you limited it (what was before is not known). None: no report."""
    if b is None:
        return None, {}, None
    rows = (app.store.load_shared("cf-ids.json", {}) or {}).get(str(area["id"])) or {}
    equity = _capital_accounts(app.ledger, roles)
    ids: Dict[int, str] = {}                      # booking -> the capital account it was paid from ("" none)
    for z in next((s["rows"] for s in b["cashflow"]["sections"] if s["name"] == "financing"), []):
        capital = z.get("account") in equity and z.get("kind") in ("repayment", "drawdown")
        if capital or z.get("group") == FIN_GROUPS["partners"][0]:
            for lst in (rows.get("financing\u001f" + z["row"]) or {}).values():
                ids.update({i: app.ledger.accounts[z["account"]].name if capital else "" for i in lst})
    cash = {a.uuid for a in area["leaves"] if roles.get(a.uuid) == "cash" and not foreign_currency(a)}
    # (an account of your own area, the main one: the money went to you -- another private area is someone else's)
    iban = lambda v: (v or "").replace(" ", "").upper()
    own = {iban(a.iban) for x in areas if x.get("main_area") and x.get("kind") == "private" for a in x["leaves"] if a.iban}
    out, back = [], []
    for t in app.ledger.txs:
        if t.id not in ids or t.account_uuid not in cash or not t.booked:
            continue
        x = {"id": t.id, "date": t.booking_date.isoformat(), "name": t.name, "purpose": t.purpose, "category": t.category_path, "amount": t.amount, "capital": ids[t.id],
             "iban": iban(t.counter_iban), "mine": iban(t.counter_iban) in own if t.counter_iban else False,
             "year": distributions.year_named("%s %s" % (t.purpose, t.booking_text), t.booking_date.year)}
        (out if t.amount < 0 else back).append(x)
    out, back = distributions.sent_back(out, back)
    put_in: Dict[int, float] = collections.defaultdict(float)
    for x in back:
        put_in[int(x["date"][:4])] += x["amount"]
    limited = int((app.config.get("balance") or {}).get("months_back") or 0) > 0
    return out, put_in, b["months"][0] if limited and b["months"] else None


AFA_ACTIONS = ("afa_settings", "afa_tx", "afa_near", "afa_item", "afa_item_remove")


def afa_change(app: "App", im: dict, action: str, body: dict, reg: Optional[dict] = None) -> dict:
    """A property's register settings after a change from its page (afa_*): its settings, the kind or split of one booking,
    acquisition-related production costs moved after the click, an asset entered by hand -- checked (depreciation.settings,
    override, item); a wrong value is a ValueError with the key of its text. reg: its register (property_register), read
    already. MoneyMoney is not touched."""
    cur = depreciation.settings(im.get("depreciation"))
    if action == "afa_settings":
        new = body.get("settings")
        if not isinstance(new, dict):
            raise ValueError("dep_err_settings")
        keep = {k: v for k, v in cur.items() if k in ("items", "tx")}
        merged = dict(new, **keep)
        return depreciation.settings(merged, strict=True)
    if action in ("afa_item", "afa_item_remove"):
        if action == "afa_item":
            it = depreciation.item(dict(body["item"], id="") if isinstance(body.get("item"), dict) else None)
            had = [int(m.group(1)) for m in (re.fullmatch(r"h(\d+)", str(x.get("id") or "")) for x in cur["items"]) if m]
            it["id"] = "h%d" % (max(had or [0]) + 1)
            if len(cur["items"]) >= depreciation.MAX_ITEMS:
                raise ValueError("dep_err_item")
            cur["items"].append(it)
        else:
            cur["items"] = [x for x in cur["items"] if str(x.get("id")) != str(body.get("item_id"))]
        return depreciation.settings(cur, strict=True)
    if reg is None:
        reg = property_register(app, str(im.get("id")))
    books = {b["id"]: b for b in (reg or {}).get("bookings") or []}
    if action == "afa_tx":
        try:
            tid = int(body.get("tx_id"))
        except (TypeError, ValueError):
            raise ValueError("dep_err_tx")
        raw = body.get("override")
        if raw is None:
            cur["tx"].pop(str(tid), None)
            return depreciation.settings(cur, strict=True)
        if tid not in books:
            raise ValueError("dep_err_tx")
        ov = depreciation.override(raw, books[tid]["amount"])
        kinds = {p["kind"] for p in ov.get("parts") or books[tid]["parts"]}
        if ov.get("years") and ("repair" not in kinds or not reg["settings"]["housing"] or reg["settings"].get("business")):
            raise ValueError("dep_err_years")
        cur["tx"][str(tid)] = ov
        return depreciation.settings(cur, strict=True)
    if action == "afa_near":
        ids = body.get("ids")
        want = {int(x) for x in (ids if isinstance(ids, list) else []) if isinstance(x, int) or (isinstance(x, str) and x.lstrip("-").isdigit())}
        near = ((reg or {}).get("near") or {}).get("ids") or []
        moved = [i for i in near if i in want and i in books]
        if not moved:
            raise ValueError("dep_err_near")
        for i in moved:
            ov = dict(cur["tx"].get(str(i)) or {})
            ov["parts"] = [dict(p, kind="building" if p["kind"] == "repair" else p["kind"]) for p in books[i]["parts"]]
            ov["near"] = True
            ov.pop("years", None)
            cur["tx"][str(i)] = depreciation.override(ov, books[i]["amount"])
        return depreciation.settings(cur, strict=True)
    raise ValueError("s_unbekannte_aktion")


CHARGES_ACTIONS = ("charges_settings", "charges_cat", "charges_period", "charges_item", "charges_item_remove", "charges_skip",
                   "charges_done", "charges_advance")


def property_leases(im: dict) -> List[dict]:
    """A property's leases as read (leases.normalized) -- one that cannot be read left out (its tab Mieter names it)."""
    out = []
    for raw in im.get("leases") or [] if isinstance(im.get("leases"), list) else []:
        try:
            out.append(leases.normalized(raw))
        except (ValueError, TypeError):
            continue
    return out


def charges_paid(app: "App", im: dict, lzs: List[dict], period: str) -> Dict[str, Optional[Dict[str, float]]]:
    """What each lease's tenant paid of its rent, month by month from the period on (leases.account_many: the leases of the
    property's area reckoned together, as the tab Mieter counts them) -- None for a lease that names no payer (nothing can be
    told apart) or where the property has no area."""
    from tax import period_refs
    from vat import holidays
    area_id = str(im.get("area") or "")
    area = next((b for b in bereiche_for(app.ledger, app.config) if str(b["id"]) == area_id), None) if app.ledger is not None and area_id else None
    if area is None:
        return {lz["id"]: None for lz in lzs}
    group, mine, asked = [], [], []
    extras = leases.extras_of(app.letters_issued())
    for x in app.config.get("real_estate") or []:
        if isinstance(x, dict) and str(x.get("area") or "") == area_id:
            for lz in property_leases(x):
                group.append(lz)
                asked.append(extras.get((str(x.get("id")), lz["id"])) or [])
                mine.append(x is im or str(x.get("id")) == str(im.get("id")))
    if not group:
        return {}
    txs = [t for a in area["leaves"] if not getattr(a, "group", False) for t in app.ledger.transactions(a.uuid)]
    today = date.today()
    known = leases.known_days(app.ledger, app.config, group, area["leaves"], [leases.first_day(period) - timedelta(days=62)] * len(group))
    accs = leases.account_many(group, txs, period, "%04d-%02d" % (today.year, today.month), today, holidays,
                               lambda t: period_refs("%s %s" % (t.purpose, t.booking_text), t.booking_date), known, asked)
    out: Dict[str, Optional[Dict[str, float]]] = {}
    for lz, acc, own in zip(group, accs, mine):
        if own:
            # (a month with an advance before the transactions Kontor knows: what was paid is unknown -- never taken as nothing)
            blind = any(m["unknown"] and any((leases.rent_in(lz, m["month"]) or {}).get(p) for p in ("utilities", "heating")) for m in acc["months"])
            out[lz["id"]] = {m["month"]: m["paid"] for m in acc["months"]} if lz["payers"] and not blind else None
    return out


def property_charges(app: "App", pid: str, period: Optional[str] = None) -> Optional[dict]:
    """A property's service charge statement of a period (service_charges.statement; none named: the last one ended): its costs
    from its bookings as the tax reads them (tax.build_tax of its area), what its tenants paid, the statements made so far --
    with the periods there are and which of its bookings have a receipt. None: no such property."""
    import vat as vat_mod
    im = next((x for x in app.config.get("real_estate") or [] if isinstance(x, dict) and str(x.get("id")) == pid), None)
    if im is None:
        return None
    cfg = service_charges.settings(im.get("charges"))
    lzs = property_leases(im)
    today = date.today()
    pers = service_charges.periods(cfg, lzs, today) or [service_charges.key_of(service_charges.period_containing(cfg["start"], today.year * 12 + today.month - 1)[0])]
    if period not in pers:
        period = pers[1] if len(pers) > 1 else pers[0]          # (none named: the last one ended; only leases to come: the one running)
    rows: List[dict] = []
    area_id = str(im.get("area") or "")
    vat_on = bool(area_id) and vat_mod.settings(app.config, area_id) is not None
    paid: Dict[str, Optional[Dict[str, float]]] = {lz["id"]: None for lz in lzs}
    if app.ledger is not None:
        rows = tax_parts(app, "charges", area_id).get(pid) or []
        paid = charges_paid(app, im, lzs, period)
    made: Dict[str, List[dict]] = {}
    for x in app.letters_issued():
        if x.get("kind") == "statement" and x.get("property") == pid and x.get("period") == period:
            made.setdefault(str(x.get("lease")), []).append({k: x.get(k) for k in ("number", "date", "balance", "total", "file", "e_invoice")})
    st = service_charges.statement(cfg, period, lzs, rows, paid, made, today, vat_on)
    comp = app.letter_company(next((a for a in app.config.get("areas") or [] if isinstance(a, dict) and str(a.get("id")) == area_id), {}))
    for x in st["leases"]:                                      # does its letter carry its figures as an e-invoice too? (None: free of tax)
        x["e_invoice"] = letters.statement_e_invoice(comp, next(lz for lz in lzs if lz["id"] == x["id"]), x)
    ids = {b["id"] for b in st["bookings"]}
    with_receipt: Dict[int, int] = {}
    for e in Belege(app.store, app.config).entries() if ids else []:
        if e.get("tx_id") in ids:
            with_receipt[e["tx_id"]] = with_receipt.get(e["tx_id"], 0) + 1
    st["bookings"] = [dict(b, receipts=with_receipt.get(b["id"], 0)) for b in st["bookings"]]
    st["periods"] = pers
    return st


def _charges_num(v: Any, lo: float, hi: float) -> Optional[float]:
    """A number typed on the page (None: emptied) -- ValueError where it is none or out of range."""
    if v is None or v == "":
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or not lo <= v <= hi:
        raise ValueError("sc_err_number")
    return float(v)


def charges_change(im: dict, action: str, body: dict, today: date) -> dict:
    """A property's statement settings after a change from its page (charges_*): the period's start and the building's totals,
    how a category is passed on (none: back to Kontor's proposal), the values of a period (persons, consumption, direct amounts,
    advances paid), a cost entered by hand, a booking left out, a statement marked as done elsewhere -- checked; a wrong value is
    a ValueError with the key of its text. MoneyMoney is not touched."""
    cur = service_charges.settings(im.get("charges"))
    if action == "charges_settings":
        start = body.get("start", cur["start"])
        if isinstance(start, bool) or not isinstance(start, int) or not 1 <= start <= 12:
            raise ValueError("sc_err_start")
        cur["start"] = start
        if "area" in body:
            cur["area"] = _charges_num(body.get("area"), 0.01, 1e7)
        if "units" in body:
            u = _charges_num(body.get("units"), 1, 1e5)
            if u is not None and u != int(u):
                raise ValueError("sc_err_number")
            cur["units"] = None if u is None else int(u)
        return cur
    if action == "charges_cat":
        path = body.get("path")
        if not isinstance(path, str) or not 0 < len(path) <= 600:
            raise ValueError("sc_err_setting")
        if body.get("setting") is None:
            cur["cats"].pop(path, None)
        else:
            if path not in cur["cats"] and len(cur["cats"]) >= 500:
                raise ValueError("sc_err_setting")
            cur["cats"][path] = service_charges.cat_setting(body.get("setting"), strict=True)
        return cur
    period = body.get("period")
    if not isinstance(period, str) or not service_charges.MONTH.fullmatch(period):
        raise ValueError("sc_err_period")
    per = cur["periods"].setdefault(period, service_charges.period_settings({}))
    ids = {str(x.get("id")) for x in im.get("leases") or [] if isinstance(x, dict)} if isinstance(im.get("leases"), list) else set()
    if action == "charges_period":
        for field in ("persons", "prepaid"):
            for lid, v in (body.get(field) or {}).items() if isinstance(body.get(field), dict) else ():
                if lid not in ids:
                    raise ValueError("sc_err_lease")
                x = _charges_num(v, 0, 1e6 if field == "persons" else 1e9)
                if x is None:
                    per[field].pop(lid, None)
                else:
                    per[field][lid] = x
        if "persons_total" in body:
            per["persons_total"] = _charges_num(body.get("persons_total"), 0.01, 1e6)
        for item, vals in (body.get("values") or {}).items() if isinstance(body.get("values"), dict) else ():
            if not isinstance(item, str) or not re.fullmatch(r"c:.{1,600}|h\d{1,9}", item, re.S) or not isinstance(vals, dict):
                raise ValueError("sc_err_setting")
            if item not in per["values"] and len(per["values"]) >= 600:          # (a cost per category and by hand: no more)
                raise ValueError("sc_err_setting")
            got = per["values"].setdefault(item, {})
            for lid, v in vals.items():
                if lid != "total" and lid not in ids:
                    raise ValueError("sc_err_lease")
                x = _charges_num(v, 0, 1e9)
                if x is None:
                    got.pop(lid, None)
                else:
                    got[lid] = x
            if not got:
                per["values"].pop(item, None)
        return cur
    if action == "charges_item":
        if not isinstance(body.get("item"), dict):
            raise ValueError("sc_err_item")
        it = service_charges.hand_item(dict(body["item"]), strict=True)
        if it["id"]:
            if not any(x["id"] == it["id"] for x in per["items"]):
                raise ValueError("sc_err_item")
            per["items"] = [it if x["id"] == it["id"] else x for x in per["items"]]
        else:
            if len(per["items"]) >= service_charges.MAX_ITEMS:
                raise ValueError("sc_err_item")
            had = [int(m.group(1)) for m in (re.fullmatch(r"h(\d+)", x["id"]) for x in per["items"]) if m]
            it["id"] = "h%d" % (max(had or [0]) + 1)
            per["items"].append(it)
        return cur
    if action == "charges_item_remove":
        per["items"] = [x for x in per["items"] if x["id"] != str(body.get("item_id"))]
        per["values"].pop(str(body.get("item_id")), None)
        return cur
    if action == "charges_skip":
        tid = body.get("tx_id")
        if isinstance(tid, bool) or not isinstance(tid, int):
            raise ValueError("sc_err_setting")
        skip = set(per["skip"])
        (skip.add if body.get("skip") else skip.discard)(tid)
        per["skip"] = sorted(skip)
        return cur
    if action == "charges_done":
        lid = str(body.get("lease_id") or "")
        if lid not in ids:
            raise ValueError("sc_err_lease")
        if body.get("done"):
            per["done"][lid] = today.isoformat()
        else:
            per["done"].pop(lid, None)
        return cur
    raise ValueError("s_unbekannte_aktion")


PACKAGE_STATES = {"running": "ust_st_running", "before": "ust_st_before", "open": "ust_st_open", "overdue": "ust_st_overdue",
                  "filed": "ust_st_filed", "changed": "ust_st_changed"}


LEASE_DOC = re.compile(r"mietvertr|pachtvertr|\bnachtrag|\bnachtr(ae|a)ge\b|\bleases?\b|\baddend")          # (a document's kind or title, folded: a lease or what was agreed on later)


def _let_properties(app: "App", area_id: str) -> List[dict]:
    """The properties of an area, as set on their page."""
    return [im for im in app.config.get("real_estate") or [] if isinstance(im, dict) and str(im.get("area") or "") == str(area_id)]


def _statements_of(app: "App", area_id: str, year: int) -> List[dict]:
    """The service charge statements the tax advisor of a year needs: of a period with a month of that year, or made in it (its
    balance is paid then: income or expense of that year)."""
    def of_year(x: dict) -> bool:
        try:
            a = leases.month_key(x.get("period"))
        except (ValueError, TypeError):
            return str(x.get("date") or "")[:4] == str(year)
        return str(x.get("date") or "")[:4] == str(year) or a <= leases.month_key("%d-12" % year) and a + 11 >= leases.month_key("%d-01" % year)
    return [x for x in app.letters_issued() if x.get("kind") == "statement" and str(x.get("area") or "") == str(area_id) and of_year(x)]


def package_documents(app: "App", area_id: str, year: int) -> List[dict]:
    """The documents linked to the area's properties that a package can hold, each by its property and its own id (never a path):
    title, kind, whether its file is where Kontor may hand it out (doc_links.locate, asked anew each time), and "on" -- chosen at
    first: the leases with their addenda and the year's service charge statements."""
    numbers = {str(x.get("number")) for x in _statements_of(app, area_id, year)}
    out = []
    for im in _let_properties(app, area_id):
        for d in im.get("documents") or [] if isinstance(im.get("documents"), list) else []:
            if not isinstance(d, dict) or not isinstance(d.get("path"), str) or d.get("id") is None:
                continue
            words = fold_text("%s %s" % (d.get("kind") or "", d.get("title") or ""))
            there = doc_links.locate(d, app.store.data_dir, search=False)[0] is not None
            out.append({"id": "%s:%s" % (im.get("id"), d["id"]), "title": str(d.get("title") or os.path.basename(d["path"])), "kind": str(d.get("kind") or ""),
                        "property": str(im.get("name") or ""), "there": there,
                        "on": str(d["number"]) in numbers if d.get("number") else bool(LEASE_DOC.search(words))})
    return out


def _package_files(app: "App", chosen: List[dict], names: Dict[str, str], gone: Dict[str, str]):
    """The chosen documents (package_documents) one after the other as (name in the package, content), read as handed out anywhere
    else (doc_links.locate, read) -- one that cannot be read is named in gone (id -> its property and title). names: id -> its name in the package."""
    docs = {"%s:%s" % (im.get("id"), d.get("id")): d for im in app.config.get("real_estate") or [] if isinstance(im, dict)
            for d in (im.get("documents") if isinstance(im.get("documents"), list) else []) if isinstance(d, dict)}
    for x in chosen:
        full = doc_links.locate(docs[x["id"]], app.store.data_dir, search=False)[0] if x["id"] in docs else None
        data = doc_links.read(full) if full else None
        if data is None:
            gone[x["id"]] = "%s, %s" % (x["property"], x["title"])
        else:
            yield names[x["id"]], data


def _document_names(app: "App", chosen: List[dict]) -> Dict[str, str]:
    """Each chosen document's name in the package: its property and title, with its file's ending -- told apart where two are alike."""
    from receipts import _safe
    ends = {"%s:%s" % (im.get("id"), d.get("id")): os.path.splitext(str(d.get("path") or ""))[1].lower() for im in app.config.get("real_estate") or [] if isinstance(im, dict)
            for d in (im.get("documents") if isinstance(im.get("documents"), list) else []) if isinstance(d, dict)}
    out: Dict[str, str] = {}
    taken: set = set()
    for x in chosen:
        end = ends.get(x["id"], "")
        end = end if end in doc_links.FILE_EXT else ""
        stem = "%s_%s" % (_safe(x["property"], 40), _safe(os.path.splitext(x["title"])[0] if x["title"].lower().endswith(end or "\0") else x["title"], 80))
        name, n = stem + end, 2
        while name.casefold() in taken:
            name, n = "%s-%d%s" % (stem, n, end), n + 1
        taken.add(name.casefold()); out[x["id"]] = name
    return out


def _rental_sheets(app: "App", area_id: str, year: int, names: Dict[str, str]) -> List[Sheet]:
    """The package's sheets on letting: the form's lines per object (rental_forms), the leases that ran in the year with each
    rent agreed for it, the service charge statements of the year (names: a document's id -> its file in the package)."""
    eur, out = money("EUR"), []
    r = rental_forms(app, area_id, year)
    if r and r["form"] and r["objects"]:
        import rental_form
        lines, rows, bold = r["form"]["lines"], [], []
        for o in r["objects"]:
            nm = tr("anv_allgemein") if o["name"] == rental_form.GENERAL else o["name"]
            for x in o["rows"]:
                ln = lines[x["row"]]
                if x["row"] in rental_form.SUMS:
                    bold.append(len(rows))
                rows.append([nm, ln["line"], ln["kz"], ln["name"], x["typed"], Fmt(x["amount"], eur),
                             "" if ln["checked"] else tr("ust_ungeprueft")])
        if len(r["objects"]) > 1:
            bold.append(len(rows)); rows.append([tr("anv_summe"), "", "", "", r["surplus"], Fmt(r["result"], eur), ""])
        rows += [[_partner_label(p["name"] or "?", p), "", "", tr("anv_gesellschafter"), None, Fmt(p["amount"], eur), ""] for p in r["partners"]]
        out.append(Sheet(r["form"]["name"], [tr("x_objekt"), tr("ust_zeile"), tr("ust_kz"), tr("ust_feld"), tr("ust_eintragen"), tr("s_stp_genau"), tr("x_hinweis")], rows,
                         widths=[26, 9, 6, 62, 14, 14, 14], freeze="A2", bold_rows=bold, formats=[None, None, None, None, INT, eur, None]))
    a, b = leases.month_key("%d-01" % year), leases.month_key("%d-12" % year)
    rows = []
    for im in _let_properties(app, area_id):
        for lz in property_leases(im):
            first, last = max(a, leases.month_key(lz["start"])), min(b, leases.month_key(lz["end"]) if lz["end"] else b)
            units = ", ".join(" ".join(x for x in (u["name"] or tr("ls_kind_%s" % u["kind"]), "%s m²" % _pct_text(u["area_sqm"]) if u["area_sqm"] else "") if x) for u in lz["units"])
            seen = None
            for m in range(first, last + 1):                 # (each rent agreed for a month of the year, once)
                rent = leases.rent_in(lz, leases.month_of(m))
                if rent is None or rent["from"] == seen:
                    continue
                seen = rent["from"]
                rows.append([im.get("name") or "", lz["tenant"], units, lz["start"], lz["end"], rent["from"]] + [Fmt(rent[p], eur) for p in leases.PARTS]
                            + [Fmt(rent["vat"], eur), Fmt(rent["gross"], eur), Fmt(lz["deposit"], eur), lz["contract"]])
    if rows:
        out.append(Sheet(tr("s_stp_mietvertraege"), [tr("x_objekt"), tr("ls_mieter"), tr("sc_einheiten"), tr("ls_beginn"), tr("s_stp_ende"), tr("s_stp_miete_ab"), tr("ls_nettomiete"),
                                                     tr("ls_reason_utilities"), tr("ls_heizung"), tr("ls_sonstiges"), tr("sc_ust_satz"), tr("s_stp_monat"), tr("ls_kaution"), tr("s_stp_vertrag")],
                         rows, widths=[22, 26, 30, 10, 10, 10, 13, 13, 13, 13, 12, 13, 13, 40], freeze="A2", formats=[None] * 6 + [eur] * 7 + [None]))
    docs = {str(d.get("number")): "%s:%s" % (im.get("id"), d.get("id")) for im in _let_properties(app, area_id)
            for d in (im.get("documents") if isinstance(im.get("documents"), list) else []) if isinstance(d, dict) and d.get("number")}
    at = {str(im.get("id")): str(im.get("name") or "") for im in _let_properties(app, area_id)}
    rows = []
    for x in _statements_of(app, area_id, year):
        try:
            k = leases.month_key(x.get("period"))
            span = "%s – %s" % (leases.month_of(k), leases.month_of(k + 11))
        except (ValueError, TypeError):
            span = str(x.get("period") or "")
        rows.append([str(x.get("number") or ""), str(x.get("date") or ""), at.get(str(x.get("property")), ""), str(x.get("tenant") or ""), span]
                    + [Fmt(x[k], eur) if isinstance(x.get(k), (int, float)) else None for k in ("total", "prepaid", "balance")]
                    + [names.get(docs.get(str(x.get("number")), ""), "")])
    if rows:
        out.append(Sheet(tr("s_stp_abrechnungen"), [tr("s_stp_nr"), tr("x_datum"), tr("x_objekt"), tr("ls_mieter"), tr("s_stp_zeitraum"), tr("s_stp_abr_kosten"), tr("s_stp_abr_voraus"),
                                                    tr("s_stp_abr_saldo"), tr("x_datei")],
                         rows, widths=[14, 11, 22, 26, 18, 14, 16, 22, 48], freeze="A2", formats=[None, DATE, None, None, None, eur, eur, eur, None]))
    return out


def _tax_package(app: "App", area_id: str, year: int) -> Optional[Tuple[dict, list]]:
    """(what a package for the tax advisor of one area and tax year can hold, the payments) -- the year's payments as the tax page
    counts them (tax.build_tax: the year each counts in), in groups: each position, debt interest, without category -- on at first
    where they count for the tax --, and the receipts linked to them, with their kind and invoice date. None: no such area or year."""
    from receipts import invoice_date_of, kind_of
    if app.ledger is None:
        return None
    area = next((b for b in bereiche_for(app.ledger, app.config) if b["id"] == area_id), None)
    if area is None:
        return None
    rows = tax_parts(app, "collect", area_id).get((area_id, year))
    if rows is None:
        return None
    groups: Dict[str, dict] = {}
    for t, what, path, pos, counts in rows:
        key = "p:" + pos if what == "cat" else what
        g = groups.setdefault(key, {"key": key, "label": pos if what == "cat" else tr("schuldzinsen" if what == "interest" else "ohne_kategorie"),
                                    "ids": [], "amount": 0.0, "on": True})
        g["ids"].append(t.id); g["amount"] += t.amount; g["on"] = g["on"] and counts
    order = sorted((g for g in groups.values() if g["key"].startswith("p:")), key=lambda g: g["label"].lower()) \
        + [groups[k] for k in ("interest", "none") if k in groups]
    ids = {t.id for t, _, _, _, _ in rows}
    bl = Belege(app.store, app.config)
    hints = bl.hints()
    rec = [{"id": e.get("id"), "file": os.path.basename(str(e.get("original") or e.get("path") or "")), "ext": os.path.splitext(str(e.get("path") or ""))[1].lower(),
            "kind": kind_of(e, hints.get(e.get("id"))),
            "invoice_date": invoice_date_of(e, hints.get(e.get("id"))), "einvoice": einvoice_read.usable((hints.get(e.get("id")) or {}).get("einvoice")),
            "date": e.get("date") or "", "amount": e.get("amount"), "name": e.get("name") or "",
            "note": e.get("note") or "", "tx_id": e["tx_id"], "there": bool(bl.servable(e))} for e in bl.entries() if e.get("tx_id") in ids]
    return ({"year": year, "entity": area_id, "name": area["name"], "receipts": rec, "documents": package_documents(app, area_id, year),
             "groups": [dict(g, amount=round(g["amount"], 2), count=len(g["ids"])) for g in order]}, rows)


def tax_package(app: "App", area_id: str, year: int) -> Optional[dict]:
    """What a package for the tax advisor can hold (_tax_package) -- for the page (Steuer → Steuerberater)."""
    got = _tax_package(app, area_id, year)
    return got[0] if got else None


def tax_package_file(app: "App", body: dict) -> str:
    """The package for the tax advisor (Steuer → Steuerberater) as an archive in the receipts folder's "Export": the groups of
    payments chosen (groups: their keys; none sent: those that count for the tax) and of their receipts those chosen (receipts:
    their ids; none sent: all of them), the documents of its properties chosen (documents: their ids; none sent: the leases and the
    year's statements) -- its overview a workbook (summary, payments numbered with their receipts' names, receipts, the form for
    letting, leases, statements), the files named by their payment's number. Returns the archive's path."""
    from receipts import _safe
    pct = lambda v: ("%g" % round(float(v) * 100, 2)).replace(".", "," if i18n.lang() == "de" else ".")      # (a share: 0.4 -> "40")
    y = str(body.get("year") or "")
    got = _tax_package(app, str(body.get("entity") or ""), int(y)) if re.fullmatch(r"(19|20|21)[0-9]{2}", y) else None
    if got is None:
        raise ValueError(tr("s_steuerpaket_kein_bereich"))
    plan, rows = got
    year = int(y)
    keys = body.get("groups")
    want = {str(k) for k in keys} if isinstance(keys, list) else {g["key"] for g in plan["groups"] if g["on"]}
    chosen = [g for g in plan["groups"] if g["key"] in want]
    if not chosen:
        raise ValueError(tr("s_steuerpaket_nichts"))
    group_of = {i: g for g in chosen for i in g["ids"]}
    picked = body.get("receipts")
    pick = {str(x) for x in picked} if isinstance(picked, list) else None
    bl = Belege(app.store, app.config)
    entries = {e.get("id"): e for e in bl.entries()}
    rec_of: Dict[int, List[dict]] = {}
    for r in plan["receipts"]:
        rec_of.setdefault(r["tx_id"], []).append(r)
    mine = sorted((r for r in rows if r[0].id in group_of), key=lambda r: (r[0].booking_date, r[0].id))
    width = max(3, len(str(len(mine))))
    names = {a.uuid: a.name for a in app.ledger.accounts.values()}
    eur = money("EUR")
    files: List[Tuple[dict, str]] = []
    packed: Dict[str, str] = {}                        # a file (its real path) -> its name in the package (one file of two payments: once)
    book, recs, no_receipt, no_date, other_year, not_there = [], [], 0, 0, 0, 0
    for n, (t, what, path, pos, _) in enumerate(mine, 1):
        nr = str(n).zfill(width)
        mine_r = [r for r in rec_of.get(t.id, []) if r["there"] and (pick is None or r["id"] in pick)]
        shown = []
        for k, r in enumerate(mine_r, 1):
            full = os.path.realpath(bl.servable(entries[r["id"]]) or "")
            name = packed.get(full) or "%s%s_%s%s" % (nr, "-%d" % k if len(mine_r) > 1 else "", _safe(os.path.splitext(r["file"])[0], 60), r["ext"])
            if full not in packed:
                packed[full] = name
                files.append((entries[r["id"]], name))
            shown.append(name)
            recs.append([name, nr, tr("s_stp_unterlage" if r["kind"] != "invoice" else "s_stp_erechnung" if r["einvoice"] else "s_stp_rechnung"), r["invoice_date"], r["date"],
                         Fmt(r["amount"], eur) if isinstance(r["amount"], (int, float)) else None, r["name"], r["note"]])
        inv = [r for r in rec_of.get(t.id, []) if r["kind"] == "invoice"]
        dated = sorted(r["invoice_date"] for r in inv if r["invoice_date"])
        hint = []
        if not rec_of.get(t.id):
            hint.append(tr("s_stp_beleg_fehlt")); no_receipt += 1
        elif inv and not dated:
            hint.append(tr("s_stp_rdatum_fehlt")); no_date += 1
        if any(not r["there"] for r in rec_of.get(t.id, [])):          # linked, but its file is not on this Mac (moved, only in iCloud)
            hint.append(tr("s_stp_datei_fehlt")); not_there += 1
        if t.booking_date.year != year:
            hint.append(tr("s_stp_gezahlt", t.booking_date.year)); other_year += 1
        cat = path if what == "cat" else (tr("x_schuldzinsen") % path).strip() if what == "interest" else ""
        book.append([nr, t.booking_date.isoformat(), year, names.get(t.account_uuid, ""), t.name, t.purpose, cat, group_of[t.id]["label"],
                     Fmt(round(t.amount, 2), eur), dated[-1] if dated else "", ", ".join(shown), "; ".join(hint)])
    # the summary: the area, the payments in it by group (and category), what the tax page adds, what is still to do
    ds = app.dataset(shared=True)
    ents = (ds.get("tax") or {}).get("entities") or []
    ent = next((e for e in ents if e.get("uuid") == plan["entity"]), {})
    J = (ent.get("years") or {}).get(str(year)) or {}
    sm, bold = [[tr("x_bereich"), plan["name"], None], [tr("x_jahr"), str(year), None]], []
    sp = _partner_spans(app.config, plan["entity"], year) if ent.get("kind") in PARTNERSHIPS and partners.marked(_area_of(app.config, plan["entity"])) else []
    if sp:                                           # (your share as it was in the year -- none marked as you: the area's)
        me = partners.yours(sp)
        sm.append([tr("anteil"), tr("s_stp_prozent", _pct_text(me["percent"])) if me["percent"] is not None else _share_steps(me), None])
    elif ent.get("share"):
        sm.append([tr("anteil"), tr("s_stp_prozent", pct(ent["share"])), None])
    sm.append([tr("s_stp_erstellt"), date.today().isoformat(), None])
    sm.append(["", None, None]); sm.append([tr("s_stp_im_paket"), None, None]); bold.append(len(sm) - 1)
    total = 0.0
    for g in chosen:
        in_g = [r for r in mine if group_of[r[0].id] is g]
        amount = round(sum(r[0].amount for r in in_g), 2); total += amount
        sm.append([g["label"], Fmt(amount, eur), len(in_g)]); bold.append(len(sm) - 1)
        cats: Dict[str, List[float]] = {}
        for t, what, path, _, _ in in_g:
            c = cats.setdefault(path if what == "cat" else (tr("x_schuldzinsen") % path).strip() if what == "interest" else "", [0.0, 0])
            c[0] += t.amount; c[1] += 1
        if len(cats) > 1 or any(cats):
            for c, (a, k) in sorted(cats.items(), key=lambda x: -abs(x[1][0])):
                sm.append(["        " + (c or tr("ohne_kategorie")), Fmt(round(a, 2), eur), k])
    sm.append([tr("s_stp_summe"), Fmt(round(total, 2), eur), len(mine)]); bold.append(len(sm) - 1)
    loose = set(i18n._load().get("tax_darlehen_ohne_objekt") or [])       # (its name in either language: the overview may be older)
    lets = lambda js: (js.get("properties_list") or {}) if any(o not in loose for o in js.get("properties_list") or {}) else {}
    props = lets(J)
    ind, ind2 = "        ", "                "
    if props:
        sm.append(["", None, None]); sm.append([tr("s_stp_vermietung"), None, None]); bold.append(len(sm) - 1)
        for o, d in props.items():
            sm.append([tr("x_vermietung") % o, Fmt(d["result"], eur), None]); bold.append(len(sm) - 1)
            kinds = d.get("kinds") or {}
            for key, v, sign in (("s_stp_einnahmen", d["income_sum"], 1), ("s_stp_werbungskosten", d["deductible_costs"], -1)):
                if abs(v or 0) >= 0.005:
                    sm.append([ind + tr(key), Fmt(v, eur), None])
                    sm += [[ind2 + k, Fmt(a, eur), None] for k, a in sorted(kinds.items(), key=lambda x: -abs(x[1])) if a * sign > 0]
            if abs(d["loan_interest"] or 0) >= 0.005:
                sm.append([ind + tr("schuldzinsen"), Fmt(d["loan_interest"], eur), None])
                sm += [[ind2 + str(k), Fmt(round(a, 2), eur), None] for k, a in (d.get("debt_interest") or {}).items() if abs(a or 0) >= 0.005]
            if abs(d["depreciation"] or 0) >= 0.005:
                sm.append([ind + tr("x_afa"), Fmt(-abs(d["depreciation"]), eur), None])
            if d.get("share_result") is not None:
                sm.append([ind + tr("s_stp_davon_anteil"), Fmt(d["share_result"], eur), None])
        among = partners.of_objects(_partner_spans(app.config, plan["entity"], year), props.values()) if ent.get("kind") == "asset_partnership" else []
        if among:                                   # the result split among the partners (their declaration of it)
            result = round(sum(d["result"] for d in props.values()), 2)
            sm.append(["", None, None]); sm.append([tr("s_stp_gesellschafter"), Fmt(result, eur), None]); bold.append(len(sm) - 1)
            sm += [[ind + _partner_label(x["name"] or "?", x), Fmt(x["amount"], eur), None] for x in among]
    if ent.get("kind") == "private":                 # the shares in partnerships that let (their result) -- their own packages first; of a
        shares = []                                  # corporation only what it pays out comes to you, of a trading one no letting
        for e2 in ents:
            j2 = (e2.get("years") or {}).get(str(year)) or {}
            js = lets(j2)
            if e2.get("kind") != "asset_partnership" or not js:
                continue
            me = next((x for x in partners.of_objects(_partner_spans(app.config, e2.get("uuid"), year), js.values()) if x["me"]), None)
            if me:                                       # (the row that is you, as it was in the year; marked, but not then: none)
                shares.append((_partner_label(e2["name"], me), me["amount"]))
            elif e2.get("share") and not partners.marked(_area_of(app.config, e2.get("uuid"))):
                shares.append((tr("s_stp_anteil_an", e2["name"], pct(e2["share"])), share_of(round(sum(d["result"] for d in js.values()), 2), e2["share"])))
        if shares:
            sm.append(["", None, None]); sm.append([tr("s_stp_beteiligungen"), None, None]); bold.append(len(sm) - 1)
            sm += [[label, Fmt(v, eur), None] for label, v in shares]
    todo = [(tr("s_stp_n_ohne_beleg"), no_receipt), (tr("s_stp_n_ohne_rdatum"), no_date), (tr("s_stp_n_datei_fehlt"), not_there), (tr("s_stp_n_anderes_jahr"), other_year),
            (tr("s_stp_n_ohne_kategorie"), ((J.get("uncategorized_flag") or {}).get("count") or 0) if "none" not in want else 0)]
    notes = [[label, None, k] for label, k in todo if k]
    if ent.get("not_converted"):                     # as on the page: which accounts are not in it (another currency)
        notes.append([tr("steuer_nicht_umgerechnet", ", ".join("%s (%s)" % (x["account"], x["currency"]) for x in ent["not_converted"])), None, None])
    if notes:
        sm.append(["", None, None]); sm.append([tr("x_hinweis"), None, None]); bold.append(len(sm) - 1)
        sm += notes
    sheets = [Sheet(tr("s_stp_uebersicht"), [tr("x_position"), tr("x_betrag"), tr("x_buchungen")], sm, widths=[60, 18, 12], freeze="A2", bold_rows=bold,
                    formats=[None, eur, INT]),
              Sheet(tr("x_buchungen"), [tr("s_stp_nr"), tr("x_datum"), tr("s_stp_steuerjahr"), tr("x_konto"), tr("x_name"), tr("s_stp_zweck"), tr("s_stp_kategorie"),
                                        tr("x_position"), tr("x_betrag"), tr("s_stp_rdatum"), tr("s_stp_belege"), tr("x_hinweis")], book,
                    widths=[7, 11, 9, 24, 28, 44, 36, 24, 14, 12, 40, 30], freeze="B2", formats=[None, DATE, INT, None, None, None, None, None, eur, DATE, None, None]),
              Sheet(tr("s_stp_belege"), [tr("x_datei"), tr("s_stp_nr"), tr("s_stp_art"), tr("s_stp_rdatum"), tr("x_datum"), tr("x_betrag"), tr("x_name"), tr("x_notiz")], recs,
                    widths=[48, 7, 12, 12, 11, 14, 28, 30], freeze="A2", formats=[None, None, None, DATE, DATE, eur, None, None])]
    vr = vat_return(app, plan["entity"], year)
    if vr and vr.get("settings"):                    # an area that files VAT returns: each period's figures as computed, and its state
        import vat as vat_mod                        # (the numbers in the order of the form: those always shown, the others where not 0)
        ps = vr["periods"]
        nums = [n for n in vr["form"]["order"] if n in vat_mod.KZ_SHOWN or any(p["kz"][n] for p in ps)]
        fmt = lambda n, v: v if n in vat_mod.WHOLE else Fmt(v, eur)
        sheets.append(Sheet(tr("s_stp_ust"), [tr("s_stp_zeitraum")] + ["Kz " + n for n in nums] + [tr("s_stp_stand"), tr("s_stp_abgegeben")],
                            [[p["from"] + " – " + p["to"]] + [fmt(n, p["kz"][n]) for n in nums] + [tr(PACKAGE_STATES[p["state"]]), p.get("filed_at") or ""]
                             for p in ps],
                            widths=[24] + [12 if n in vat_mod.WHOLE else 14 for n in nums] + [14, 12], freeze="A2",
                            formats=[None] + [INT if n in vat_mod.WHOLE else eur for n in nums] + [None, DATE]))
        # the periods added up (beside the annual return, which reckons the year anew)
        sheets[-1].rows.append([tr("s_stp_summe")] + [sum(p["kz"][n] for p in ps) if n in vat_mod.WHOLE else Fmt(round(sum(p["kz"][n] for p in ps), 2), eur)
                                                      for n in nums] + ["", ""])
        sheets[-1].bold_rows.add(len(sheets[-1].rows) - 1)
    dep = register_rows(app, plan["entity"], year)
    if dep:                                          # the register of each property of the area (Anlagenverzeichnis)
        sheets.append(Sheet(tr("dep_pkg_blatt"), [tr("dep_pkg_objekt"), tr("dep_pkg_anlage"), tr("dep_pkg_zugang"), tr("dep_pkg_kosten"),
                                                  tr("dep_pkg_methode"), tr("dep_pkg_afa", year), tr("dep_pkg_rest", year)], dep[0],
                            widths=[22, 44, 10, 16, 26, 14, 16], freeze="A2", bold_rows=dep[1], formats=[None, None, None, eur, None, eur, eur]))
    picked = body.get("documents")
    pick = {str(x) for x in picked} if isinstance(picked, list) else {x["id"] for x in plan["documents"] if x["on"]}
    docs = [x for x in plan["documents"] if x["id"] in pick]
    doc_names = _document_names(app, docs)
    gone: Dict[str, str] = {}

    def overview() -> bytes:                         # (written last: it names the documents whose file could not be read, and no file that is not in it)
        sheets.extend(_rental_sheets(app, plan["entity"], year, {k: v for k, v in doc_names.items() if k not in gone}))
        if gone:
            s0 = sheets[0]
            s0.rows += [["", None, None], [tr("s_stp_dokumente_fehlen"), None, len(gone)]] + [["        " + x, None, None] for x in gone.values()]
            s0.bold_rows.add(len(s0.rows) - 1 - len(gone))
        return workbook(sheets)
    label = "%d_%s" % (year, plan["name"])
    if any(isinstance(a, dict) and a.get("id") != plan["entity"] and _safe(str(a.get("name") or ""), 80) == _safe(plan["name"], 80)
           for a in app.config.get("areas") or []):           # two areas whose names make one file name ("A & B", "A + B"): told apart
        label += "_" + str(plan["entity"])
    return bl.export_package(label, overview, files, _package_files(app, docs, doc_names, gone))


def category_doubts(app: "App", limit: int = 300) -> dict:
    """Categories that make no sense to Kontor (categorize.doubts): bank bookings of the areas you categorise in the period you
    chose, the surest doubts first -- kept while nothing they rest on changed (the hints, the ones you said are fine)."""
    kat = categorize.load(app.store)
    areas = bereiche_for(app.ledger, app.config)
    bereich_of = {a.uuid: b["id"] for b in areas for a in b["leaves"]}
    roles = account_roles(app.ledger, app.config)
    hints = app.category_hints(kat, bereich_of, roles)
    skipped, cut, banks = assign_skipped(app.config, areas), assign_period(app.config), bank_accounts(roles)
    paired = hash(frozenset(categorize.transfers(app.ledger, bereich_of)))
    key = (json.dumps(kat.get("doubt_ok") or {}, sort_keys=True), tuple(sorted(skipped)), cut, limit, tuple(sorted(banks)), paired)
    with app._open_lock:                                     # (worked out once: a page asking while the background does, waits for it)
        cached = getattr(app, "_doubts", None)
        if cached and cached[0] is hints and cached[1] == key:   # (the hints themselves: a new object may get an old one's id)
            return cached[2]
        res = categorize.doubts(kat, app.ledger, bereich_of, hints, None, None, banks, skipped, cut, limit)
        app._doubts = (hints, key, res)
    return res


def payments_unusual(app: "App") -> List[dict]:
    """The payments that stand out (payments.find) of the bank accounts of the areas you categorise, the latest first, each with its
    bookings -- empty while the hint is switched off (Einstellungen → Allgemein). Kept while nothing they rest on changed."""
    import payments
    if app.ledger is None or not reminders.on(app.config, "payments"):
        return []
    led, kat, areas, today = app.ledger, categorize.load(app.store), bereiche_for(app.ledger, app.config), date.today()
    area_of = {a.uuid: b["id"] for b in areas for a in b["leaves"]}
    roles = account_roles(led, app.config)
    hints = app.category_hints(kat, area_of, roles)
    skipped, banks = assign_skipped(app.config, areas), bank_accounts(roles)
    key = (json.dumps([kat.get("payment_ok") or {}, app.config.get("real_estate") or [], sorted(skipped), sorted(banks)], sort_keys=True, default=str), today)
    with app._open_lock:
        cached = getattr(app, "_unusual", None)
        if cached and cached[0] is hints and cached[1] == key:
            return cached[2]
        apart = categorize.transfers(led, area_of)
        txs = [t for t in led.txs if categorize.needs_category(t, banks) and str(area_of.get(t.account_uuid)) not in skipped and t.id not in apart]
        cats = {t.id: categorize.effective(kat, t)[0] for t in txs}
        txs = [t for t in txs if not (cats[t.id] and hints.is_transfer(cats[t.id]))]
        rent = set()                                         # (the rent of a lease: it tells of its own what is late, leases.status)
        for im in app.config.get("real_estate") or []:
            for raw in (im.get("leases") if isinstance(im, dict) and isinstance(im.get("leases"), list) else None) or []:
                try:
                    lz = leases.normalized(raw)
                except (ValueError, TypeError):
                    continue
                rent |= {t.id for t in txs if t.amount > 0 and leases.pays(lz, t)}
        known = {u: a.refresh.date() for u, a in led.accounts.items() if a.refresh is not None and a.refresh.year >= 2005}
        found = payments.find(txs, area_of, known, today, rent, kat.get("payment_ok") or {})
        by_id = {t.id: t for t in txs}
        names = {b["id"]: b["name"] for b in areas}
        for f in found:
            its = [by_id[i] for i in f["ids"]]
            f["area_name"] = names.get(f["area"], "")
            f["accounts"] = list(dict.fromkeys(led.accounts[t.account_uuid].name for t in reversed(its) if t.account_uuid in led.accounts))
            f["transactions"] = [{"id": t.id, "date": t.booking_date.isoformat(), "amount": t.amount, "purpose": t.purpose[:400],
                                  "account": led.accounts[t.account_uuid].name if t.account_uuid in led.accounts else ""} for t in reversed(its)]
        app._unusual = (hints, key, found)
    return found


def invoices_due(app: "App") -> List[dict]:
    """The leases whose Dauermietrechnung no longer holds: [{property, name, tenant, month}] -- of an area Kontor made one for before
    (whoever writes them elsewhere is not told of each)."""
    made = {str(x.get("area") or "") for x in app.letters_issued() if x.get("kind") == "rent_invoice"}
    out = []
    for im in (app.config.get("real_estate") or []) if made else []:
        if isinstance(im, dict) and im.get("leases") and str(im.get("area") or "") in made:
            tenants = {str(l.get("id")): str(l.get("tenant") or "") for l in im["leases"] if isinstance(l, dict)}
            out += [{"property": str(im.get("id")), "name": str(im.get("name") or ""), "tenant": tenants.get(lid, ""), "month": x["due"]}
                    for lid, x in app.letter_state(str(im.get("id"))).items() if x["needed"]]
    return sorted(out, key=lambda x: (x["month"], x["name"], x["tenant"]))


def id_list(v: Any) -> List[int]:
    """Transaction ids as a page sends them: whole numbers (or their digits) in a list -- anything else is rejected with a
    message (not a service error). Each id once, in the order sent (one named twice was worked on twice: counted as two)."""
    if v is None:
        return []
    # (as a text: a sign and up to 18 of the digits 0-9 -- "--5", "²" or 5000 digits passed a looser check and failed in int())
    if not isinstance(v, list) or not all(isinstance(x, int) and not isinstance(x, bool)
                                          or isinstance(x, str) and re.fullmatch(r"-?[0-9]{1,18}", x.strip()) for x in v):
        raise ValueError(tr("s_umsaetze_ungueltig"))
    return list(dict.fromkeys(int(x) for x in v))


def assign_categories(app: "App", ids: List[int], pfad: str, modus: str = "auto", local: bool = True, confirmed: Optional[dict] = None,
                      wait: bool = False, grund: str = "assignment", replace: bool = False, background: bool = False) -> dict:
    """Your assignment of a category to transactions (from Kategorisieren, Umsätze & Belege or the assistant's card): it waits in
    Kontor and counts at once, with what MoneyMoney showed when you assigned (categorize.expected) -- written into MoneyMoney
    only while it still shows that (or what Kontor entered there itself since). background (the pages): the answer comes at
    once, App.write_waiting writes it as soon as MoneyMoney can be asked, else the next sync; without it (the assistant's card)
    it is written before the answer. Asked first, nothing set: another category in MoneyMoney than Kontor's own ("foreign",
    modus "auto"; "overwrite": replaced without asking -- what the page showed, confirmed, is what it must still show), and a
    change of yours that still waits for the same transaction ("pending": replace=True replaces it -- the newest counts).
    From a device that may not change things in MoneyMoney (mm_write_allowed): only where MoneyMoney shows no category."""
    if not ids:
        raise ValueError(tr("s_keine_umsaetze_angegeben"))
    if len(ids) > 2000:                                  # the page sends larger selections in parts
        raise ValueError(tr("s_hoechstens_2000"))
    idx = mm_categories.index(app.categories_raw)
    if pfad:                                             # (as typed or written in MoneyMoney's way: the category Kontor holds)
        pfad = categorize.norm_cat(mm_categories.resolve(idx, pfad))
        why = mm_categories.assignable(idx, pfad)
        if why:
            raise ValueError(tr({"lacking": "s_kategorie_in_mm_anlegen", "folder": "s_kategorie_ist_ordner"}.get(why, "s_kategorie_standard"), pfad))
    mm: Dict[str, Any] = {"written": 0, "waiting": 0, "foreign": [], "error": 0, "later": 0, "mac_only": 0, "unreachable": 0,
                          "written_ids": [], "later_ids": [], "errors": [], "stopped": False, "pending": [], "equal": 0, "queued": False}
    empty = modus == "empty"
    if not pfad:                                         # '' takes back what still waits -- not what is being written right now
        with categorize.LOCK:                            # (that is in MoneyMoney in a moment: to be taken back under Eingetragen)
            kat = categorize.load(app.store)
            busy = [i for i in ids if i in app.writing_now()]
            n = categorize.set_waiting(kat, [i for i in ids if i not in busy], "")
            gone = {i for i in ids if i not in busy}
            category_rules.touch(kat, [t for t in app.ledger.txs if t.id in gone] if app.ledger is not None else [])     # (no rule of yours sets it again)
            categorize.save(app.store, kat)
            app.conflicts_count(kat)
        mm["busy"] = len(busy)
        ok, err = app.rebuild_report(wait=wait, grund=grund) if app.ledger is not None else (False, None)     # (outside the lock: the report takes it)
        return {"ok": True, "count": n, "mm": mm, "report": ok, "text": err}
    with categorize.LOCK:
        kat = categorize.load(app.store)
        by_id = {t.id: t for t in app.ledger.txs if t.id > 0} if app.ledger is not None else {}
        known = [i for i in ids if i in by_id]
        own = (app.store.load_shared("state.json", {}) or {}).get(mm_categories.LOG_KEY) or {}
        conf = confirmed or {}
        go: List[int] = []
        expect: Dict[int, str] = {}
        for i in known:
            t, z = by_id[i], kat["assignment"].get(str(i))
            now, waits = categorize.mm_of(t), categorize.pending(z, t)
            if not empty:
                kat["conflicts"].pop(str(i), None)       # a new decision of yours ends a conflict about it (the question decides then)
            if waits and categorize.target(z) == pfad and not z.get("undo") and bool(z.get("e")) == empty:
                mm["later_ids"].append(i)                # exactly this waits already
                continue
            if waits and not replace and not empty:
                mm["pending"].append({"id": i, "mm": now, "k": categorize.target(z)})
                continue
            if empty:
                if now or z or str(i) in kat["conflicts"]:   # (the card: only what has none, nothing of yours waiting, no conflict)
                    continue
                expect[i] = ""
            elif waits:
                expect[i] = categorize.expected(z)       # replacing yours that waits: MoneyMoney as it was when you assigned
            else:
                if modus != "overwrite" and now and now != pfad and now != mm_categories.own_category(own, t):
                    mm["foreign"].append({"id": i, "mm": now})
                    continue
                expect[i] = categorize.norm_cat(str(conf[str(i)])) if str(i) in conf else now
            if expect[i] and not app.mm_write_allowed(local):
                kat["assignment"].pop(str(i), None)       # changing a category needs your answer at the Mac (or an added iPhone)
                mm["mac_only"] += 1
                continue
            go.append(i)
        cat_id = (idx.get(pfad) or {}).get("uuid") or ""
        ids_of = {p: c["uuid"] for p, c in idx.items() if c["uuid"]}
        app.sent_off(go)
        categorize.set_waiting(kat, go, pfad, only_empty=empty, by_id=by_id, cat_id=cat_id, expect=expect, expect_ids=ids_of)
        categorize.save(app.store, kat)
        app.conflicts_count(kat)
    mm["later_ids"] += go
    if (go or background and mm["later_ids"]) and app.mm_write_allowed(local) and app.ledger is not None:          # (what waited already: tried anew)
        if background:
            app.write_waiting()                          # in the background: the answer at once
            mm["queued"] = True                          # (written as soon as MoneyMoney can be asked -- not only at the next sync)
        else:
            res = app.flush_pending_categories(only=set(go), ask=True)
            done = set(res["written"])
            mm.update(written=len(done), written_ids=[i for i in go if i in done], foreign=mm["foreign"] + res["foreign"], equal=len(res["equal"]),
                      error=len(res["error"]), errors=res["error"], waiting=len(res["lacking"]), stopped=bool(res["open"]))
            left = set(res["open"])
            mm["later_ids"] = [i for i in mm["later_ids"] if i not in done and (i in left or i not in go)]
            if done:
                app.relearn()                            # suggestions for the rest at once
    mm["later"] = len(mm["later_ids"])
    mm["error"] += len(ids) - len(known)                 # no such transaction: nothing waits for it
    mm["mm_running"] = app.mm_ready()
    ok, err = app.rebuild_report(wait=wait, grund=grund) if app.ledger is not None and go else (False, None)
    log.info("%d transaction(s) assigned (%d written to MoneyMoney, %d waiting)", len(go), mm["written"], mm["later"])
    return {"ok": True, "count": len(known), "mm": mm, "report": ok, "text": err}


def resolve_conflicts(app: "App", ids: List[int], take: str, local: bool, confirmed: Dict[str, str], background: bool = False) -> dict:
    """Kategorisieren -> Konflikte, your choice: "mm" -- MoneyMoney's category stays, the conflict ends; "mine" -- your category
    waits again to be written, only over exactly the category the list showed (confirmed: transaction -> that category; else
    MoneyMoney's as last read) -- background (the page): written as soon as MoneyMoney can be asked; else before the answer. Shows
    MoneyMoney another one by now, the conflict comes back with it (changed); MoneyMoney not reachable: yours waits (open)."""
    out: Dict[str, Any] = {"ok": True, "kept": 0, "written": 0, "changed": 0, "open": 0, "error": 0, "queued": 0, "queued_ids": []}
    queued: List[int] = []
    with categorize.LOCK:
        kat = categorize.load(app.store)
        categorize.follow_renamed(kat, app.categories_now())       # your category renamed in MoneyMoney meanwhile: still that one
        conf = categorize.open_conflicts(kat, app.ledger)
        mine = [i for i in ids if str(i) in conf]
        out["error"] = len(ids) - len(mine)
        if take == "mm":
            for i in mine:
                kat["conflicts"].pop(str(i), None)
            category_rules.touch(kat, [t for t in app.ledger.txs if t.id in set(mine)] if app.ledger is not None else [])      # (none there: no rule of yours fills it)
            out["kept"] = len(mine)
            categorize.save(app.store, kat)
            app.conflicts_count(kat)
            return out
        by_id = {t.id: t for t in app.ledger.txs if t.id > 0} if app.ledger is not None else {}
        idx = mm_categories.index(app.categories_raw)
        ids_of = {p: c["uuid"] for p, c in idx.items() if c["uuid"]}
        groups: Dict[str, List[int]] = {}
        for i in mine:
            groups.setdefault(categorize.norm_cat(conf[str(i)]["k"]), []).append(i)
        for path, gids in groups.items():
            if mm_categories.assignable(idx, path):      # the category is no longer in MoneyMoney (or is a folder): it stays
                out["error"] += len(gids)
                continue
            if not app.mm_write_allowed(local) or app.ledger is None:
                out["open"] += len(gids)
                continue
            app.sent_off(gids)
            shown = {i: categorize.norm_cat(str(confirmed[str(i)])) if str(i) in confirmed else categorize.mm_of(by_id[i]) for i in gids}
            categorize.set_waiting(kat, gids, path, by_id=by_id, cat_id=(idx.get(path) or {}).get("uuid") or "", expect=shown, expect_ids=ids_of)
            for i in gids:                               # yours waits instead (under Eingetragen, "ausstehend"); shows MoneyMoney
                kat["conflicts"].pop(str(i), None)       # another one by then, the conflict comes back with it
            queued += gids
        categorize.save(app.store, kat)
        app.conflicts_count(kat)
    out["queued"], out["queued_ids"] = len(queued), queued          # (which: the page asks only for these -- category_outcome)
    if queued and background:
        app.write_waiting()
    elif queued:
        res = app.flush_pending_categories(only=set(queued))
        out["written"] = len(res["written"]) + len(res["equal"])
        out["changed"] = len(res["conflict"])
        out["open"] += len(res["open"])
        out["error"] += len(res["error"]) + len(res["lacking"])
        if res["written"]:
            app.relearn()
    if queued:
        app.rebuild_report(wait=False, grund="conflicts solved")
    log.info("Category conflicts: %d kept, %d chosen yours (%d written, %d changed meanwhile, %d waiting), %d not possible",
             out["kept"], len(queued), out["written"], out["changed"], out["open"], out["error"])
    return out


def undo_written(app: "App", ids: List[int], withdraw: List[int], background: bool = False) -> dict:
    """Kategorisieren -> Eingetragen, "Rückgängig" (at the Mac or from an added iPhone): what Kontor entered (ids) gets the category
    it had before (none: MoneyMoney's default category) -- it waits like any change of yours and is written only while MoneyMoney
    still shows Kontor's category; background (the page): as soon as MoneyMoney can be asked, else before the answer. A change of
    yours that still waits (withdraw) is dropped: nothing was written for it. Not for an entry with a newer change waiting (that
    one first)."""
    out: Dict[str, Any] = {"undone": 0, "changed": 0, "error": 0, "open": 0, "undone_ids": [], "queued": 0, "queued_ids": [], "withdrawn": 0, "busy": 0}
    led = app.ledger
    if led is None:
        raise ValueError(tr("s_noch_kein_lauf_moneymoney_lesen"))
    by_id = {t.id: t for t in led.txs if t.id > 0}
    queued: List[int] = []
    with categorize.LOCK:
        kat = categorize.load(app.store)
        for i in withdraw:
            if i in app.writing_now():                   # being written right now: in MoneyMoney in a moment -- taken back from there, not withdrawn
                out["busy"] += 1
            elif categorize.waiting(kat["assignment"].get(str(i))):
                kat["assignment"].pop(str(i), None)
                category_rules.touch(kat, [by_id[i]] if i in by_id else [])          # (no rule of yours sets it waiting again)
                out["withdrawn"] += 1
            else:
                out["error"] += 1
        own = (app.store.load_shared("state.json", {}) or {}).get(mm_categories.LOG_KEY) or {}
        idx = mm_categories.index(app.categories_raw)
        std = next((p for p, c in idx.items() if c["default"]), None)
        ids_of = {p: c["uuid"] for p, c in idx.items() if c["uuid"]}
        backs: Dict[str, List[int]] = {}
        expect: Dict[int, str] = {}
        for i in ids:
            e, t = own.get(str(i)), by_id.get(i)
            back = categorize.norm_cat((e or {}).get("old") or "") or std
            if e is None or t is None or not back or categorize.pending(kat["assignment"].get(str(i)), t):
                out["error"] += 1
                continue
            mine = mm_categories.own_category(own, t)
            if not mine:                                 # Kontor's entry was for another transaction under the number: not Kontor's here
                out["changed"] += 1
                continue
            expect[i] = mine
            backs.setdefault(back, []).append(i)
        for back, bids in backs.items():
            app.sent_off(bids)
            categorize.set_waiting(kat, bids, back, by_id=by_id, cat_id=(idx.get(back) or {}).get("uuid") or "", expect=expect,
                                   expect_ids=ids_of, undo=True)
            category_rules.touch(kat, [by_id[i] for i in bids])          # (nor enters it again)
            queued += bids
        categorize.save(app.store, kat)
        app.conflicts_count(kat)
    out["queued"], out["queued_ids"] = len(queued), queued          # (which: the page asks only for these -- category_outcome)
    if queued and background:
        app.write_waiting()
    elif queued:
        res = app.flush_pending_categories(only=set(queued), ask=True)
        out["undone_ids"] = list(res["written"]) + list(res["equal"])
        out["undone"] = len(out["undone_ids"])
        out["changed"] += len(res["foreign"])
        out["error"] += len(res["error"]) + len(res["lacking"])
        out["open"] = len(res["open"])
    out["mm_running"] = app.mm_ready()
    return out


def assistant_assign_categories(app: "App", ids: List[int], pfad: str, local: bool) -> dict:
    """The assistant's card, after your click: the category for those of `ids` that are still open at that moment -- no category in
    MoneyMoney and no assignment of yours waiting in Kontor; MoneyMoney read fresh before each write, written only where it shows no
    category at all (modus "empty"). A category set meanwhile -- by you, on the page, from the iPhone, in MoneyMoney, also by Kontor
    earlier -- is never changed. Returns how many were written, wait for the Mac, were left as they are -- and which (`done`: the
    only ones the card takes back)."""
    pfad = categorize.norm_cat(pfad)
    with categorize.LOCK:
        kat = categorize.load(app.store)
        by_id = {t.id: t for t in app.ledger.txs} if app.ledger is not None else {}
        still = [i for i in ids if i in by_id and not categorize.mm_of(by_id[i]) and str(i) not in kat["assignment"]
                 and str(i) not in kat["conflicts"]]          # (in conflict: yours waits for your choice there)
    if not still:
        return {"written": 0, "later": 0, "skipped": len(ids), "done": []}
    # (not under the lock: writing takes App._writing first, then the lock -- assign_categories checks again under it what is still
    # open, and MoneyMoney is read fresh before each write, only where it shows none)
    res = assign_categories(app, still, pfad, "empty", local, grund="assistant")
    mm = res["mm"]
    done = list(mm.get("written_ids") or []) + list(mm.get("later_ids") or [])
    return {"written": mm["written"], "later": mm["later"], "skipped": len(ids) - len(done), "done": done}


class NothingToTakeBack(ValueError):
    """Everything the card wrote was changed since: it stays (a rule of the card can still be taken back)."""
    nothing_left = True


def unassign_categories(app: "App", ids: List[int], pfad: str, local: bool) -> dict:
    """The assistant's card taken back (`ids`: only what it wrote or set waiting and has not taken back yet): only what is still the
    card's category. What was written into MoneyMoney gets the category from before -- at the Mac or from an added iPhone (Face ID), only where MoneyMoney still
    shows it, and first: if MoneyMoney does not get to all of them (`open`), the waiting ones stay as well, to be taken back later.
    Then the card's waiting ones are dropped in Kontor. Returns which were taken back (`undone`, `dropped`), how many MoneyMoney did
    not get to (`open`) and how many were changed since and stay (`kept`). Nothing to take back at all: ValueError."""
    pfad = categorize.norm_cat(pfad)
    with app._writing, categorize.LOCK:                  # (in this order, as the writing of what waits: never one waiting for the other)
        kat = categorize.load(app.store)
        own = (app.store.load_shared("state.json", {}) or {}).get(mm_categories.LOG_KEY) or {}
        mine_waiting = lambda z: categorize.waiting(z) and z.get("e") and categorize.norm_cat(z.get("k") or "") == pfad
        waits = [i for i in ids if mine_waiting(kat["assignment"].get(str(i)))]
        mine = [i for i in ids if i not in waits and categorize.norm_cat((own.get(str(i)) or {}).get("new") or "") == pfad
                and not categorize.waiting(kat["assignment"].get(str(i)))]          # (a newer change of yours waits: it stays, the card's is kept)
        if mine and not local:                           # before anything changes: in MoneyMoney only at the Mac or from an added iPhone (Face ID)
            raise ValueError(tr("s_nur_von_diesem_mac_aus"))
        res = app.undo_categories(mine) if mine else {"undone": 0, "undone_ids": [], "open": 0}
        if res["open"]:
            waits = []                                   # MoneyMoney did not get to all: the card stays, for the rest later
        for i in waits:
            kat["assignment"].pop(str(i), None)
        if waits:
            category_rules.touch(kat, [t for t in app.ledger.txs if t.id in set(waits)] if app.ledger is not None else [])     # (no rule of yours sets it again)
            categorize.save(app.store, kat)
    if not (waits or res["undone"] or res["open"]):
        raise NothingToTakeBack(tr("s_ki_inzwischen_geaendert"))
    if waits or res["undone"]:
        app.rebuild_report(wait=False, grund="assignment taken back")
    return {"undone": list(res["undone_ids"]), "dropped": waits, "open": res["open"],
            "kept": 0 if res["open"] else len(ids) - len(waits) - res["undone"]}


def receipt_tx(app: "App", tid: Any, ums: Optional[dict] = None) -> Optional[dict]:
    """The transaction a receipt is filed to (with its area's name for the subfolder) -- None: filed without one."""
    if tid in (None, ""):
        return None
    if isinstance(tid, bool) or not isinstance(tid, (int, str)) or not re.fullmatch(r"-?[0-9]{1,18}", str(tid).strip()):
        raise ValueError(tr("s_umsatz_s_nicht_gefunden_liste") % str(tid)[:40])       # (a number, nothing else, is a transaction's id)
    ums = ums if ums is not None else {t["id"]: t for t in app.umsatzliste()}
    t = ums.get(int(tid))
    if t is None:
        raise ValueError(tr("s_umsatz_s_nicht_gefunden_liste") % tid)
    ds = app.store.load_shared("dataset.json", {}) or {}
    names = {k["uuid"]: k["name"] for k in ds.get("accounts", [])}
    names.update(ds.get("area_names") or {})
    return dict(t, entity_name=names.get(t["entity"], ""))


def receipt_mine(app: "App", fields: dict) -> dict:
    """What a receipt says, an electronic invoice the user wrote taken as theirs (receipt_text.of_mine)."""
    return receipt_text.of_mine(fields, app.ledger.own_ibans() if app.ledger is not None else ())


def receipt_matches(app: "App", fields: dict, amount: Optional[float], day: Optional[str], name: str) -> List[dict]:
    """The transactions a receipt the assistant was given may belong to (receipt_text.candidates) -- with the other side's IBAN,
    the whole purpose and the end-to-end reference from the ledger (the list the pages get has a short purpose, neither of the others)."""
    return receipt_text.candidates(receipt_mine(app, fields), [t for t in receipt_rows(app) if not t.get("transfer")], amount, day, name)


def _under(lock: Any, fn: Callable[[], Any]) -> Callable[[], Any]:
    """fn, done while lock is held."""
    def go() -> Any:
        with lock:
            return fn()
    return go


def receipt_rows(app: "App") -> List[dict]:
    """The transactions of the report as a receipt is looked up among them: with the other side's IBAN, the whole purpose, the end-to-end reference."""
    whole = {t.id: {"counter_iban": t.counter_iban or "", "purpose": t.purpose, "e2e": t.e2e or ""} for t in app.ledger.txs} if app.ledger is not None else {}
    return [dict(t, **whole.get(t["id"], {})) for t in app.umsatzliste()]


def receipt_place(app: "App", tid: Optional[int], data: bytes = b"", name: str = "") -> dict:
    """Where a receipt would be filed (for the card): the transaction, the other side's IBAN, the folder shown with ~, whether it is
    there yet -- a receipt of Kontor's with the same bytes: its file, which the click links (same), or that this transaction has it (had)."""
    tx = receipt_tx(app, tid)
    bl = Belege(app.store, app.config)
    had, same = bl.same_file(data, os.path.splitext(name)[1].lower(), tx) if data else (None, None)
    full = same or os.path.join(bl.folder, bl.subfolder(tx))
    home = os.path.expanduser("~")
    other = next((t.counter_iban or "" for t in app.ledger.txs if t.id == tx["id"]), "") if tx and app.ledger is not None else ""
    return {"tx": tx, "counter_iban": other, "folder": "~" + full[len(home):] if full.startswith(home + os.sep) else full, "exists": os.path.isdir(bl.folder),
            **({"had": had.get("path")} if had else {"same": True} if same else {})}


def assistant_file_receipt(app: "App", data: bytes, name: str, tid: Optional[int], note: str) -> dict:
    """A receipt the user gave the assistant, filed after his click on its card: as an upload under Transactions & receipts
    (the receipts folder -- created with that click when missing --, linked to the transaction). Nothing of it goes into
    MoneyMoney: a receipt is linked in Kontor only."""
    try:
        e = Belege(app.store, app.config).add_bytes(receipt_tx(app, tid), name, data, note)
    except OSError as ex:                                # the folder cannot be made or written: its reason on the card
        raise ValueError(str(ex))
    log.info("Receipt %s after the user's click on the assistant's card (%d KB)", "linked to the same file in the folder" if e.get("same") else "stored",
             len(data) // 1024)
    app.read_receipts_later()
    return dict(e)


def assistant_unfile_receipt(app: "App", did: dict) -> None:
    """Takes a receipt filed by the assistant back: its entry and its file -- unless it was changed since (linked to another
    transaction, another note, moved) or is gone."""
    bl = Belege(app.store, app.config)
    if did.get("same") == "had":                     # it was linked to this transaction before: the click added nothing to take back
        return
    e = next((x for x in bl.entries() if x.get("id") == did.get("id")), None)
    if e is None or any(e.get(k) != did.get(k) for k in ("tx_id", "note", "path", "name", "date", "amount")):
        raise ValueError(tr("s_ki_inzwischen_geaendert"))
    bl.remove(e["id"], delete_file=not did.get("same"),             # a file that was there before (the same bytes): it stays
              like={k: did.get(k) for k in ("tx_id", "note", "path", "name", "date", "amount")})      # exactly this one
    log.info("Receipt filed by the assistant taken back")


def approve_bookings(app: "App", shown: Dict[str, dict]) -> dict:
    """Waiting bookings approved (the assistant's card, after the click at the Mac): a live run -- MoneyMoney read and the rules
    planned afresh, as they are now -- that books only these, each only if it waits exactly as the card showed it (amount, day,
    counterparty, text; core.not_as_shown) and Kontor does not want it checked first (the rule it comes from is the assistant's
    and not confirmed by you yet): the others are left, with the reason. Returns which were booked and which still wait, and why."""
    if app.running:
        return {"booked": [], "left": list(shown), "error": tr("s_ein_abgleich_laeuft_bereits")}
    marks = lambda: {rules_bkey(b["account_id"], b["mark"]) for b in kontor_bookings(app.ledger)}
    before = marks()                                     # in MoneyMoney already (e.g. approved on the page meanwhile): not this click's
    res = app.do_run(False, True, approve={k: {"shown": dict(v)} for k, v in shown.items()})
    refused = res.pop("_refused", None) or {}            # not (or no longer) as shown, or to be checked first: why
    if res.get("status") == "error" and app.ledger is not None:
        try:                                             # something failed after writing (the run's state not kept): MoneyMoney read again
            if app.refresh_ledger()[0] is None:
                raise RuntimeError("not read")
        except Exception as e:                           # not even that: whether it was booked is not known -- said so, never "not booked"
            log.warning("Approval: MoneyMoney not read again after a failed run (%s)", type(e).__name__)
            return {"booked": [], "left": list(shown), "error": tr("s_ki_buchung_unklar")}
    # booked by this click: what carries its mark in MoneyMoney now and did not before -- whatever the run says (it may stop midway)
    after = marks()
    booked = [k for k in shown if k in after and k not in before]
    left = [k for k in shown if k not in booked]
    warn = [w for w in res.get("warnings") or [] if w]
    reasons = list(dict.fromkeys(str(refused[k]) for k in left if k in refused))
    if not left:
        why = None
    elif reasons and all(k in refused for k in left):    # left on purpose: each reason once
        why = " · ".join(reasons)[:300]
    elif tr("s_betraege_geaendert") in warn:            # an amount changed meanwhile: nothing booked
        why = tr("s_betraege_geaendert")
    else:                                                # MoneyMoney stopped, the rules failed, ...: said as the run says it
        why = " · ".join(reasons + [res.get("text") or res.get("error") or (warn[0] if warn else None) or tr("s_ki_nicht_gebucht")])[:300]
    return {"booked": booked, "left": left, "error": why}


def replan_waiting(app: "App", later: bool = True, now: bool = True) -> None:
    """The approval list planned again from the rules as they are now and the state last read (nothing is written to
    MoneyMoney): after a rule was saved -- by you or by the assistant's card -- the list is never the old one. A booking of a
    rule not confirmed carries its note, one that changed its new text, one no longer needed is gone. During a sync (planned
    from the rules as they were): once more when it has ended. now=False: the sync itself saved the rules (a category's id
    kept beside a rule, a category followed) -- while it runs, what it listed stands: it planned from these very rules, and
    the state held is the one before it (what it just booked would wait again); only once it has ended."""
    if app.ledger is None or not app.store.is_open:
        return
    if app.running and later:
        def after() -> None:
            for _ in range(3000):
                if not app.running:
                    break
                time.sleep(0.2)
            try:
                replan_waiting(app, later=False)
            except Exception as e:                       # (signed out or ended meanwhile: the next sync plans it)
                log.info("Approval list not planned again after the sync (%s)", type(e).__name__)
        threading.Thread(target=after, name="kontor-replan", daemon=True).start()
        if not now:
            return
    config, ledger = app.config, app.ledger

    def upd(cur: dict) -> None:
        lr = cur.get("last_run")
        if not isinstance(lr, dict):
            return                                       # no check yet: the first one plans it
        try:
            rows = plan_pending(ledger, config, cur, date.today())
        except Exception as e:                           # the list stays as it was; the next check plans it again
            log.warning("Approval list not recalculated after the rules changed (%s)", type(e).__name__)
            return
        if rows or lr.get("dry_run"):                    # (nothing waits and nothing did: the last run's bookings stay listed)
            lr["proposals"], lr["dry_run"] = rows, bool(rows)
    app.store.update("state.json", upd, {})


RULE_SECTIONS = ("loans", "companies", "account_mirrors")
def _plain_numbers(d: Any) -> Any:
    """3.0 and 3 alike (what the page sends back as JSON has no "3.0")."""
    if isinstance(d, float) and d.is_integer():
        return int(d)
    if isinstance(d, dict):
        return {k: _plain_numbers(v) for k, v in d.items()}
    if isinstance(d, list):
        return [_plain_numbers(v) for v in d]
    return d


_canon = lambda d: json.dumps(_plain_numbers(d), sort_keys=True, ensure_ascii=False, default=str)


# Settings read, changed and saved in one go -- one at a time: a rule checked and saved (the assistant's card, the rules page),
# the settings a page saves (checked meanwhile), what a sync follows or freezes in them, bookings held back or proposed again.
# Nothing waits for a sync or a report while it holds it.
RULES_LOCK = threading.RLock()


class _Stale(Exception):
    """The same setting changed on the page and meanwhile elsewhere (another window, another device, the assistant)."""


_GONE = object()


def _merge3(seen: Any, mine: Any, now: Any) -> Any:
    """What a page saves, against what it was drawn from (seen) and what stands now: what the page left as it was takes what
    stands now (another window's change stays); what only the page changed is taken; both changed the same thing -- dicts key by
    key, anything else whole -- refused (_Stale), unless both made it the same. _GONE: not there."""
    if mine == now or mine == seen:
        return now
    if now == seen:
        return mine
    if isinstance(seen, dict) and isinstance(mine, dict) and isinstance(now, dict):
        out = {}
        for k in list(now) + [k for k in mine if k not in now]:
            v = _merge3(seen.get(k, _GONE), mine.get(k, _GONE), now.get(k, _GONE))
            if v is not _GONE:
                out[k] = v
        return out
    raise _Stale()


def _rules_now(cfg: dict) -> str:
    """The booking rules as they stand (what the rules page was drawn from, compared when it saves)."""
    return _canon([cfg.get(k) or [] for k in RULE_SECTIONS])


def _rules_as_seen(seen: Any, cfg: dict, categories: Any) -> bool:
    """Are the rules still the ones a page was drawn from? Also where the only change since is what a sync does by itself
    (mm_categories.follow_rules): each rule got the id of its category beside it, or followed its category renamed or moved
    in MoneyMoney -- the page's rules, held the same way against the categories as they are, are the ones that stand.
    Anything else changed meanwhile: no."""
    if _canon(seen) == _rules_now(cfg):
        return True
    if not (isinstance(seen, list) and len(seen) == len(RULE_SECTIONS) and all(isinstance(x, list) for x in seen)):
        return False
    was = dict(zip(RULE_SECTIONS, copy.deepcopy(seen)))
    return _rules_now(mm_categories.follow_rules(was, categories) or was) == _rules_now(cfg)


def _counters_followed(d: dict, categories: Any) -> dict:
    """Settings a page sends or was drawn from, their counter bookings held as a sync holds them (mm_categories.follow_rules:
    each category's id beside it, its path as it is now). They are compared as a whole list (_merge3): what only a sync did to
    them since the page was drawn is no change by another window."""
    if not (categories and isinstance(d.get("counter_bookings"), list)):
        return d
    out = mm_categories.follow_rules({"counter_bookings": d["counter_bookings"]}, categories)
    return dict(d, counter_bookings=out["counter_bookings"]) if out else d


def _followed(section: str, rule: Any, categories: Any) -> Any:
    """One rule as it stands once it holds the id of its category beside it (mm_categories.follow_rules: what every sync and
    every save of the rules page does by itself) -- a copy; as given where there is nothing to follow."""
    if not (categories and isinstance(rule, dict)):
        return rule
    out = mm_categories.follow_rules({section: [rule]}, categories)
    return out[section][0] if out else rule


def _rule_form(section: str, d: Any, categories: Any = None) -> str:
    """A rule as it means the same whichever page wrote it: without empty fields, the review mark and what the rules page fills in
    by itself (a company's threshold 0.01, a loan's counterparty = its name, active, a liability). With the categories as read:
    also whatever text it holds for its category, and with or without its id beside it (_followed) -- a rule Kontor only
    followed since (a sync, a category renamed in MoneyMoney) is still the same rule."""
    d = _followed(section, d, categories)

    def bare(v: Any) -> Any:
        if isinstance(v, dict):
            v = {k: bare(x) for k, x in v.items() if k != "review"}
            return {k: x for k, x in v.items() if x not in (None, "", [], {})}
        if isinstance(v, list):
            return [bare(x) for x in v]
        return v
    d = bare(_plain_numbers(copy.deepcopy(d))) if isinstance(d, dict) else d
    if isinstance(d, dict):
        if section == "companies" and d.get("threshold") == 0.01:
            d.pop("threshold")
        if section == "loans":
            b = d.get("booking")
            if isinstance(b, dict) and "counterparty" in b and b["counterparty"] == d.get("name"):
                b.pop("counterparty")
                if not b:
                    d.pop("booking")
            if d.get("active") is True:
                d.pop("active")
            if d.get("kind") == "liability":
                d.pop("kind")
    return _canon(d)


def _with_rule(cfg: dict, section: str, old: Optional[dict], new: Optional[dict], categories: Any = None) -> dict:
    """The configuration with one rule changed (old -> new), added (old None) or removed (new None) -- old must be there as it was
    (_rule_form: with the categories as read, also where Kontor only followed its category since)."""
    if section not in RULE_SECTIONS:
        raise ValueError(tr("s_ki_regel_inzwischen"))
    cfg = copy.deepcopy(cfg)
    lst = list(cfg.get(section) or [])
    if old is not None:
        at = next((i for i, x in enumerate(lst) if _rule_form(section, x, categories) == _rule_form(section, old, categories)), None)
        if at is None:                                   # changed or removed meanwhile (on the page, by another card)
            raise ValueError(tr("s_ki_regel_inzwischen"))
        if new is None:
            lst.pop(at)
        else:
            lst[at] = new
    elif new is not None:
        lst.append(new)
    cfg[section] = lst
    return cfg


def rule_preview(app: "App", section: str, old: Optional[dict], new: dict) -> dict:
    """A rule proposed by the assistant, checked before the card: errors in it (check_config) and what it would propose to book --
    bookings that are new or of another amount than with the rules as they are, and those no longer proposed (nothing is saved
    or written)."""
    cfg = _with_rule(app.config, section, old, new, app.categories_raw)
    merged = merged_config(dict(cfg, not_book=app.config.get("not_book") or []))
    found = check_config(app.ledger, app.categories_raw, merged) if app.ledger is not None else []
    errors = [f["text"] for f in found if f.get("severity") == "error"]
    if errors or app.ledger is None:
        return {"errors": errors, "bookings": 0, "dropped": 0}
    st = app.store.load("state.json", {}) or {}

    def plan(c: dict):
        led = app.ledger.fork()
        return plan_rules(led, c, date.today(), seen=Seen.from_state(st.get("seen"), led, date.today())).proposals
    try:
        before = {p.key: round(p.amount, 2) for p in plan(merged_config(dict(app.config, not_book=app.config.get("not_book") or [])))}
        after = {p.key: round(p.amount, 2) for p in plan(merged)}
    except Exception as e:                               # the rules met something unexpected: said, nothing proposed
        log.warning("Rule preview failed (%s)", type(e).__name__)
        return {"errors": [tr("s_regeln_fehler") % type(e).__name__], "bookings": 0, "dropped": 0}
    return {"errors": [], "bookings": sum(1 for k, v in after.items() if before.get(k) != v), "dropped": sum(1 for k in before if k not in after)}


def save_assistant_rule(app: "App", section: str, old: Optional[dict], new: dict) -> dict:
    """The assistant's rule after your click: saved marked for review -- each booking from it waits for your approval until you
    confirm the rule under Konten & Regeln. Only if the rule it changes is still as it was; never with errors."""
    # (held by its category's id from the start, as a save of the rules page: what taking it back compares with)
    new = _followed(section, dict(new, review=True), app.categories_raw)
    with RULES_LOCK:
        cfg = _with_rule(app.config, section, old, new, app.categories_raw)
        if app.ledger is not None:
            errors = [f["text"] for f in check_config(app.ledger, app.categories_raw, merged_config(cfg)) if f.get("severity") == "error"]
            if errors:
                raise ValueError(errors[0])
        before = [_canon(x) for x in app.config.get(section) or []]
        app.save_config(cfg)
        # as it is stored now (saving fills in fields): what taking it back compares with
        saved = next((x for x in app.config.get(section) or [] if _canon(x) not in before), None) or new
    app.request_rebuild("booking rule from the assistant")
    log.info("Booking rule %s by the assistant after the user's click (%s)", "changed" if old is not None else "added", section)
    return saved


def undo_assistant_rule(app: "App", section: str, old: Optional[dict], saved: dict) -> None:
    """The assistant's rule taken back: as before (or gone, when it was new) -- only while it is still as the card saved it
    (a sync in between that only followed its category -- its id kept, a rename in MoneyMoney -- changed nothing of it)."""
    with RULES_LOCK:
        app.save_config(_with_rule(app.config, section, saved, old, app.categories_raw))
    app.request_rebuild("booking rule taken back")


def hold_back_bookings(app: "App", keys: List[str], hold: Optional[List[str]] = None, edits: Optional[Dict[str, dict]] = None) -> int:
    """Bookings you do not want: never proposed again (settings: not_book) until "Propose again"; what still waits is planned again
    without them (from the last state read, nothing is written). Each listed as the list showed it: from the last check's list,
    else -- a row the list showed only after your selection (hold, edits: as /api/bookings/plan has them), "new" -- as that
    recalculation has it; what neither holds, by what its key says (account, kind, a value adjustment's day)."""
    st = app.store.load("state.json", {}) or {}
    lr = st.get("last_run") or {}
    shown = {x["key"]: x for x in lr.get("proposals") or [] if x.get("key") in keys}
    if hold is not None and app.ledger is not None and any(k not in shown for k in keys):
        try:
            for x in plan_pending(app.ledger, app.config, st, date.today(), set(hold) - set(keys), edits):
                if x.get("key") in keys:
                    shown.setdefault(x["key"], x)
        except Exception as e:          # named by its key alone
            log.warning("Rows turned down not recalculated (%s)", type(e).__name__)
    rows = []
    for key in keys:
        row = not_booked_entry(shown.get(key) or {}, key)
        rows.append(dict(row, **{k: v for k, v in not_booked_known(key, app.ledger).items() if not row.get(k)}))
    with RULES_LOCK:
        cfg = copy.deepcopy(app.config)
        cfg["not_book"] = [x for x in cfg.get("not_book") or [] if x.get("key") not in keys] + rows
        app.save_config(cfg)

    def upd(cur: dict) -> None:
        lr = cur.get("last_run") or {}
        if lr.get("proposals"):
            lr["proposals"] = [x for x in lr["proposals"] if x.get("key") not in keys]
            if lr.get("dry_run") and app.ledger is not None:
                try:
                    lr["proposals"] = plan_pending(app.ledger, app.config, cur, date.today())
                except Exception as e:          # the list stays as it was; the next check plans it again
                    log.warning("Approval list not recalculated: %s", e)
            lr["dry_run"] = bool(lr["proposals"]) and lr.get("dry_run", False)
    app.store.update("state.json", upd, {})
    log.info("%d booking(s) set to not be booked", len(keys))
    return len(keys)


def held_keys(raw: Any) -> Optional[List[str]]:
    """The bookings left out of the approval list, as the page sends them (None: not such a list)."""
    if not isinstance(raw, list) or len(raw) > 2000 or not all(
            isinstance(k, str) and re.fullmatch(r"[0-9A-Za-z-]{8,64}", k.partition("|")[0]) and TAG_RE.fullmatch(k.partition("|")[2]) for k in raw):
        return None
    return [rules_bkey(k.partition("|")[0], k.partition("|")[2]) for k in raw]


def restore_bookings(app: "App", keys: Iterable[str]) -> int:
    """"Propose again": off the list of bookings not to book -- the next check proposes them if they are still needed."""
    keys = set(keys)
    with RULES_LOCK:
        cfg = copy.deepcopy(app.config)
        before = len(cfg.get("not_book") or [])
        cfg["not_book"] = [x for x in cfg.get("not_book") or [] if x.get("key") not in keys]
        app.save_config(cfg)
    log.info("%d booking(s) to be proposed again", before - len(cfg["not_book"]))
    return before - len(cfg["not_book"])


def restore_deleted(app: "App") -> int:
    """"Gelöschte wieder vorschlagen": every booking you deleted in MoneyMoney off the list at once -- what you turned down with ✕ stays."""
    return restore_bookings(app, [str(x.get("key")) for x in app.config.get("not_book") or [] if x.get("how") == made_file.HOW])


def accounting_areas(app: "App") -> Dict[str, str]:
    """{id: name} of the companies whose bookkeeping can be loaded: every active area that is not private."""
    if app.ledger is not None:
        return {b["id"]: b["name"] for b in bereiche_for(app.ledger, app.config) if b["kind"] != "private"}
    names = (app.store.load_shared("dataset.json", {}) or {}).get("area_names") or {}         # (before the first sync of this run)
    return {str(b.get("id")): b.get("name") or names.get(str(b.get("id"))) or "" for b in app.config.get("areas") or []
            if isinstance(b, dict) and b.get("active", True) and area_form(b) != "private" and (b.get("name") or names.get(str(b.get("id"))))}


def accounting_state(app: "App") -> dict:
    """What the page Steuer shows (Dateien): the companies, their files (accounting.Books.listing) -- one whose heading names another of your
    companies says so."""
    areas = accounting_areas(app)
    rows = app.books.listing()
    for e in rows:
        other = accounting.named_in(e.pop("title", ""), areas)
        if other and other != e["area"]:
            e["other"] = other
    return {"areas": [{"id": k, "name": v} for k, v in areas.items()], "files": rows, "max_mb": accounting.MAX_FILE >> 20, "pdf": reads_here() and not app.DEMO}


def warehouse_text(code: str, about: Iterable[str] = ()) -> str:
    """How a fetch ended, or what is wrong with one company, in the user's words. about: the names and months that belong to it."""
    a = [str(x) for x in about]
    if code == "line":
        why = a.pop() if len(a) > 2 else ""
        return tr("s_dwh_line") % tuple((a + ["", ""])[:2]) + " " + tr({"number": "s_dwh_line_number", "twice": "s_dwh_line_twice", "sum": "s_dwh_line_sum"}.get(why, "s_dwh_line_amount"))
    key = "s_dwh_" + code
    if code == "said":                                   # (why Kontor's own books refused it, in words already)
        return a[0] if a else ""
    text = tr(key) if code in WAREHOUSE_SAID else tr("s_dwh_inside")
    return text % tuple((a + [""] * text.count("%s"))[:text.count("%s")])


WAREHOUSE_SAID = frozenset(("setting", "incomplete", "key", "grant", "denied", "missing", "columns", "cost", "busy", "refused", "large", "network", "broken", "slow", "empty", "gone", "fewer", "many", "changed", "begin", "total", "paused", "bookings", "rounded", "inside"))


def warehouse_state(app: "App") -> dict:
    """What Einstellungen -> Data-Warehouse shows: the settings, whose key it is (never the key), how the last fetch ended, the companies here
    and there."""
    conf, key, last = warehouse.settings(app.store), warehouse.access(app.store), (app.store.load_shared(warehouse.FILE, {}) or {}).get("last")
    last = last if isinstance(last, dict) else {}
    out: Dict[str, Any] = {"settings": conf, "key": key["email"] if key else "", "busy": app._warehouse_busy, "companies": [g for g in last.get("companies") or [] if warehouse.company_ok(g)],
                           "areas": [{"id": k, "name": v} for k, v in accounting_areas(app).items()], "since": warehouse.span(conf, date.today())[0][:4]}
    if last.get("done") or last.get("code"):
        out["last"] = {"tried": last.get("tried"), "done": last.get("done"), "new": last.get("new"), "same": last.get("same"), "error": warehouse_text(last["code"], last.get("about") or ()) if last.get("code") else "",
                       "problems": [{"company": p[1], "text": warehouse_text(p[0], p[2:])} for p in last.get("problems") or [] if isinstance(p, list) and len(p) >= 2]}
    return out


def accounting_statement(app: "App", area: str, to: str = "") -> Optional[dict]:
    """The statement of a company for the page: of the month asked for (else the newest there is a trial balance of), with the months
    there are. None: no such company."""
    if area not in accounting_areas(app):
        return None
    files, e = app.books.shown(area, to)
    out: Dict[str, Any] = {"area": area, "layout": {k: v for k, v in zip(("assets", "claims", "income"), (accounting.statement.ASSETS, accounting.statement.CLAIMS, accounting.statement.INCOME))}, "months": [{"to": e["sum"]["to"], "from": e["sum"]["from"], "id": e["id"]} for e in files], "chart_set": (app.books.areas().get(area) or {}).get("chart", ""), "begins": (app.books.areas().get(area) or {}).get("begins", 0)}
    if e:
        out["now"] = accounting.statement_view(e, app.books.statement(e), [(p, app.books.read(p["id"])) for p in app.books.counting(area, "proof")])
        apart = app.books.apart(area, e["sum"]["to"])
        conf = warehouse.settings(app.store)
        out["now"].update(src=e.get("src") or "", bookings=conf["on"] and area in conf["areas"] and not app.DEMO, **({"apart": accounting.apart_view(apart, e["id"])} if apart else {}))
    items = app.books.items(area, e["sum"]["to"] if e else "")
    if items:
        out["items"] = accounting.items_view(items)
    return out


def accounting_figures(app: "App", area: str, to: str = "", span: str = "") -> Optional[dict]:
    """The key figures of a company for the page (accounting.Books.figures): up to the month asked for, else the newest. None: no such company."""
    if area not in accounting_areas(app):
        return None
    f = app.books.figures(area, to, span if span in accounting.SPANS else accounting.SPANS[0])
    return {"area": area, "begins": (app.books.areas().get(area) or {}).get("begins") or 0, **({"now": accounting.figures_view(f)} if f else {})}


def accounting_beside(app: "App", area: str, to: str = "") -> Optional[dict]:
    """What a company's books say beside its accounts in MoneyMoney (accounting.statement.beside), for Bilanz and Übersicht: the trial balance of
    the month asked for, else the newest that says something, against the balances at the end of the same month. A month still running, before the
    first known balance, one of a depot nobody knows a balance of, or not in the figures: the accounts are unknown -- never another day's balance
    beside these books. None: no such company."""
    if area not in accounting_areas(app):
        return None
    files, e = app.books.shown(area, to)
    out: Dict[str, Any] = {"area": area, "months": [x["sum"]["to"] for x in files]}
    items = app.books.items(area, to)
    if items:
        out["items"] = accounting.items_view(items)
    st = app.books.statement(e) if e else None
    if not st or not st["accounts"] or not (st["chart"] or not st["loose"]):
        return out
    ds = ((app.store.load_shared("dataset.json", {}) or {}).get("areas") or {}).get(area) or {}
    balance, month, last = ds.get("balance") or {}, e["sum"]["to"], (ds.get("months") or ["~"])[-1]          # (the last: running when these figures were made)

    def at(row: dict) -> Optional[int]:
        v = (row.get("amounts") or {}).get(month)
        return None if v is None or month >= last or month < (row.get("projected_before") or "") or month in (row.get("kept_months") or ()) else round(v * 100)
    rows = [("transit" if r.get("transit") else r.get("owed_as") or str(r.get("role")), at(r)) for r in balance.get("rows") or [] if not r.get("group")] if month in (ds.get("months") or ()) else None
    out["now"] = dict(accounting.beside_view(e, st, accounting.statement.beside(st, rows)), running=month >= last, foreign=sum(1 for r in balance.get("outside") or [] if r.get("role") == "foreign_currency"))
    return out


def bind_allowed(addr: str) -> bool:
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return False
    return ip.is_loopback or ip in ipaddress.ip_network("100.64.0.0/10")


def balance_lookup(ledger: Ledger) -> Callable[[str, date, bool], Optional[float]]:
    """Saldo eines Kontos am Ende eines Tages aus den Umsaetzen (heutiger Saldo minus alle spaeteren gebuchten Umsaetze),
    nach Buchungs- oder Wertstellungsdatum; None fuer Depots und unbekannte Konten."""
    idx: Dict[Tuple[str, bool], Tuple[List[date], List[float]]] = {}
    per: Dict[str, List[Tx]] = {}
    for t in ledger.txs:
        if t.booked:
            per.setdefault(t.account_uuid, []).append(t)
    for u, txs in per.items():
        for by_value in (False, True):
            pts = sorted(((t.value_date or t.booking_date) if by_value else t.booking_date, t.amount) for t in txs)
            cum = [0.0]
            for _d, a in pts:
                cum.append(cum[-1] + a)
            idx[(u, by_value)] = ([d for d, _a in pts], cum)

    def balance_at(uuid: str, day: date, by_value: bool = False) -> Optional[float]:
        acc = ledger.accounts.get(uuid)
        if acc is None or acc.portfolio or acc.group:
            return None
        dates, cum = idx.get((uuid, by_value), ([], [0.0]))
        return round(acc.balance - (cum[-1] - cum[bisect.bisect_right(dates, day)]), 2)
    return balance_at


DAMAGED_KEY = "set_aside"                     # in state.json: files that did not read at a sign-in and were set aside (App.unlock)
CORE_DOCS = ("config.json", "state.json", "auth.json")      # read at every sign-in: set aside only then (App.unlock)
# files that look after their own damage, never set aside by the rest: the devices (devices.py -- set aside there and written
# anew closed: no devices, "Nur mit Face ID" on; gone, the password alone would do from elsewhere) and the keys and counts of
# the internet search (web_search.py: while it does not read, nothing goes out -- gone, the counts would start at 0)
OWN_DAMAGE = frozenset((devices_mod.DEVICES_FILE, web_search.WEB_FILE))
# what Kontor builds anew by itself (from MoneyMoney, the notes, the receipts' text), and the journal, which says so in its first
# entry: set aside without a note on the page -- nothing to restore
REBUILT = re.compile(r"(?:actions|dataset|transactions|cf-ids|receipt-hints)\.json|accounting/[0-9a-f]{16}\.read\.json|moneymoney-ledger\.bin|memory-(?:vectors|help|tx)-\d+\.json")
TID_RE = re.compile(r"[0-9a-f]{32}")          # the id of the sign-in page's Touch ID request (random, made by the page)
TID_LOCK = threading.Lock()
LETTERS_LOCK = threading.Lock()                     # numbers of the letters Kontor writes: given one at a time (letter_make)
LOGO_CACHE: Dict[str, tuple] = {}                    # the last logo read (letter_logo): (its file as it was, the picture)
AREA_REPORTS_SHOWN = 24                              # reports of areas listed as made (the files stay, all of them)
LETTERS_DIR = ("Export", "Dokumente")                # where letters go in the receipts folder: <area>/<year> below (letter_make)
LETTERS_DIRS_BEFORE = (("Rechnungen",),)             # ... and went at first (their numbers still count)
SETUP_LOCK = threading.Lock()                        # the first password is set once: a second click meanwhile waits for nothing


class App:
    DEMO = False                                     # the demo (DemoApp): made-up data, its own sign-in, only some requests
    quitting = False                                 # Kontor beenden: asked for, the service ends at the next safe moment (quit_soon)
    hard_restart = False                             # Kontor's own Python hardened by this start, which does not run in it (harden_python)
    _demo_box: Optional["DemoBox"] = None
    _tid: Optional[dict] = None                      # the sign-in page's Touch ID request running (touchid_begin; under TID_LOCK)
    # prices for the balance sheet in today's money (price_index.py): newer months of the index, one try at a time
    price_reader: Optional[Callable[[dict], dict]] = None      # (tests: a stand-in for the sealed reader)
    _price_lock = threading.Lock()
    warehouse_reader: Optional[Callable[[dict], dict]] = None  # (tests: a stand-in for the sealed reader)
    _warehouse_lock = threading.Lock()
    _warehouse_busy = False
    _warehouse_rest = 0.0                                # (monotonic) before that the schedule asks for nothing: the last try could not be written down
    _price_busy = False
    _lease_series: Optional[Dict[str, float]] = None
    _price_tried: Optional[float] = None              # the last try of this run (price_refresh_soon), kept or not
    _mac_safety: Tuple[float, dict] = (0.0, {})       # what this Mac said about its safety, and when (mac_safety)
    _mac_asked = 0.0                                  # ... when it was asked last
    _lease_look_said = 0.0                            # when a failed look of lease_prices was last logged           # the index the last report was built with (lease_prices)

    @property
    def demo_box(self) -> Optional["DemoBox"]:
        """The demo shown from the sign-in page (at most one; DemoBox) -- none in the demo itself."""
        if self.DEMO:
            return None
        with DEMO_LOCK:
            if self._demo_box is None:
                self._demo_box = DemoBox(self)
            return self._demo_box

    @property
    def devices(self) -> Optional[devices_mod.Devices]:
        """The iPhones added at the Mac (their passkeys, devices.py) -- none in the demo: it never changes them (a session of it
        opened with an iPhone's passkey is confirmed against the real Kontor's, see the handler's _device_session)."""
        if self.DEMO:
            return None
        with DEMO_LOCK:
            if self.__dict__.get("_devices") is None:
                self.__dict__["_devices"] = devices_mod.Devices(self.store)
            return self.__dict__["_devices"]

    plan_steps: tuple = ()          # changes of the planning that can be taken back: (step, area, before, after) -- plan_update (replaced, never changed in place)

    def __init__(self, store: Store, data_dir: str, bridge_factory=Bridge):
        self.store = store
        self.data_dir = data_dir
        self.program_dir = HERE                      # what an uninstall may remove besides the data (tests: a copy)
        self.bridge_factory = bridge_factory
        # before anyone signs in the store is locked: only the start settings (no data) -- unlock() reads the rest
        self.config = merged_config(store.load("config.json", {}) or {}) if store.is_open else merged_config({"ui": access.start_settings(data_dir)})
        self._open_lock = threading.Lock()
        self.apply_language()
        self.sessions, self.tries = self._watched_sessions()
        self.ledger: Optional[Ledger] = None            # letzter Stand aus MoneyMoney
        self.ledger_time: Optional[datetime] = None
        self.umsaetze, self.tx_lists = None, TxLists()  # the last report's transactions (else transactions.json); the page's lists of them, sent in parts
        st =(store.load("state.json", {}) or {}) if store.is_open else {}
        self.categories_raw: list = mm_categories.with_paths(st.get("categories_raw") or [])
        self.started = datetime.now()
        self.instance = secrets.token_hex(6)              # changes with every (re)start; the page waits for a new one after a restart
        self.last_run_at: Optional[float] = None
        self.last_result: Optional[dict] = None
        self.running, self.by_hand = False, {}          # by_hand: the bookings by hand asked for, by the key of their form: (hash of its figures, the answer) -- each books once (book_by_hand)
        self.run_step: Optional[dict] = None      # what the run is doing now (shown in the interface)
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.update_info: Optional[dict] = None
        self.update_checked: Optional[float] = None
        self.tls_ctx: Optional[ssl.SSLContext] = None
        self.tls_checked: Optional[float] = None
        self._bankabruf_cache: Tuple[Any, Optional[dict]] = (None, None)
        # Berichtsneubau laeuft im Hintergrund: mehrere Anstoesse werden zu einem Lauf zusammengefasst
        self.rebuild_cv = threading.Condition()
        self.rebuild_pending = self.rebuild_running = False
        self.rebuild_reasons: List[str] = []
        self.bericht: dict = {"as_of": None, "duration": None, "error": None, "reason": None}
        self._mm_locked_logged = False          # "locked" logged once, "unlocked" once again (not every 30 s)
        self.bericht_fortschritt: dict = {"share": 0.0, "step": ""}
        self.check_lock = threading.Lock()
        self.ledger_cache_fp: Optional[str] = None
        self.ledger_from_cache = False
        self.mmh: dict = {"running": False, "step": None, "result": None}   # Kontostaende aus MoneyMoney einlesen
        if sys.platform == "darwin" and not self.DEMO:          # Touch-ID-Helfer bei Bedarf (neu) uebersetzen
            threading.Thread(target=lambda: log.info("Touch ID helper: %s", auth.build_touchid()), name="kontor-touchid", daemon=True).start()
            port = int((self.config.get("ui") or {}).get("port") or 8765)          # Kontor's own app: its address, built if needed
            threading.Thread(target=lambda: log.info("Mac app: %s", mac_app.prepare(port)), name="kontor-mac-app", daemon=True).start()
        self.restart_allowed = False        # nur der echte Dienst (serve) startet sich bei neuem Code selbst neu
        self.remote_listening: Optional[Tuple[str, str]] = None     # (Schema, Adresse) des Zugangs fuer andere Geraete
        self.remote_error: Optional[str] = None                     # ... not open for a reason of its own (a line for Einstellungen -> Zugang)
        self.remote_said: Optional[str] = None                      # what the log was told about it last (each reason once)
        self.remote_tried: float = 0.0
        self._handler = None
        self._ts_cache: Tuple[float, dict] = (0.0, {})
        self.mm_probe: Tuple[float, Optional[bool]] = (0.0, None)     # (Zeitpunkt, gesperrt?)
        self.mm_retry_at: Optional[float] = None
        self._capture_sig: Optional[tuple] = None      # zuletzt gesehener Kontenstand (Konto, Saldo, Abrufzeit)
        self._captured_once = False                     # erster Schnellabgleich seit dem Start erledigt (Lueckenpruefung)
        self._change_since: Optional[float] = None      # seit wann MoneyMoney neue Daten zeigt (Abruf laeuft evtl. noch)
        self._capture_refresh: Dict[str, datetime] = {}  # ... when MoneyMoney had fetched each account at the state last seen
        self._round_since: Optional[float] = None        # since when a fetch runs in MoneyMoney (None: none seen; all fetched: sync at once)
        self._prev_refresh: Dict[str, datetime] = {}     # ... when each account had been fetched before its latest fetch (core.all_fetched)
        self._capture_lock = threading.Lock()            # one quick look at a time (the scheduler's, the one on coming back to Kontor)
        self._init_writer()
        self._captured_at = 0.0
        self.retry_reason = ""
        self._assistant = None                          # created with its first use (assistant.py)
        self._assistant_lock = threading.Lock()
        self._mm_seen = False                           # lief MoneyMoney beim letzten Blick? (bestimmt den Takt)
        self._hb_written = 0.0
        self.prev_seen: Optional[datetime] = None       # wann der Dienst vor diesem Start zuletzt lief
        self._read_prev_seen()
        if store.is_open:                               # last: the thread uses what is set above (mm_probe: it fell over without)
            threading.Thread(target=self._load_ledger_cache, name="kontor-cache", daemon=True).start()

    def _init_writer(self) -> None:
        """What writing to MoneyMoney needs (an own function: __init__ stays below the size the update check allows)."""
        self._writing = threading.Lock()                 # one writing of what waits at a time (flush_pending_categories)
        self.hand = hand_queue.HandQueue(self.store, lambda e: journal.note(self.store, lambda: journal.by_hand(e, self.currency_of(e["account"]))))     # the bookings by hand that wait for MoneyMoney (flush_by_hand)
        self._writer_guard = threading.Lock()            # the writer in the background (write_waiting): whether it runs, whether due
        self._writer_on, self._write_due = False, False
        self._inflight: set = set()                      # the transactions being written right now (writing_now)
        self._came: Dict[int, str] = {}                  # what became of the last ones sent (category_outcome): transaction -> word
        self._list_lock = threading.RLock()              # the list of transactions brought up to date, one at a time (umsatzliste)
        self._list_from, self._list_cat, self._list_rev = None, None, 0          # the state read it was made of (weak); the categories it has; counted up as it changes
        self._read_rev = 0                               # counted up with each new state from MoneyMoney (the page draws its lists anew)
        self._watched = 0.0                              # when the page at the Mac last asked for the status (_next_look)
        self._rules_ready: Optional[tuple] = None        # the state and the accounts' areas the last whole report was built from (apply_rules)
        self.rules_due = True                            # something came since your category rules last looked (_apply_rules)
        self.rebuild_rules = False                       # the report asked for lets your category rules run after it (request_rebuild)
        self._write_retry: Optional[float] = None        # what waits could not be written: tried again from then on (_write_watch)
        self._write_waits_for: Optional[str] = None      # ... and why: MoneyMoney not running or locked ("start") -- else None
        self._watch_on = False                           # the look whether MoneyMoney runs again (_write_watch) is on its way
        self._write_boot = False                         # (_write_watch_alive: what waited before the start, looked after once)
        # Kategorisieren worked out in the background after a change (warm_categories), each once at a time
        self._hints_lock, self._proposals_lock, self._open_lock = threading.Lock(), threading.Lock(), threading.Lock()
        self._warm_guard = threading.Lock()
        self._warm_on, self._warm_due = False, False
        self._kz_query: Dict[str, Any] = {}              # the list as the page last asked for it (its filters)

    def _read_prev_seen(self) -> None:
        try:
            ps = (self.store.load("state.json", {}) or {}).get("service_last") if self.store.is_open else None
            self.prev_seen = datetime.fromisoformat(ps) if ps else None
        except Exception:
            self.prev_seen = None

    # -- the data key: only with a sign-in (access.py) ----------------------------------------------------------------------
    def unlock(self, key: bytes, how: str) -> None:
        """The data key after a sign-in: the store opens, the settings and the last state are read, the schedule goes on --
        also once the interface locks again (the key stays in memory until the service ends)."""
        with self._open_lock:
            if self.store.is_open:
                return
            self.store.unlock(key)
            try:
                # the settings, the state, the password record (the sign-in reads it right after): all read before any is set
                # aside -- what may pass (the disk, openssl) raises here, with nothing changed
                docs = {n: self.store.read_record(n) for n in CORE_DOCS}
                aside = [self._set_aside(n) for n, (_, why) in docs.items() if why]
                # every other file of the store this key will never open (cut short, changed, not Kontor's): set aside the same
                # way -- read only later, it stopped every request that needed it (a damaged plan.json: each look at the figures
                # an internal error; found by tests/test_attacks.py). What it held is built anew or starts empty.
                aside += self._aside_damaged()
                raw, st = docs["config.json"][0], docs["state.json"][0]
                if docs["config.json"][1]:               # the settings are gone: the factory's -- with the access as this service was started
                    raw = {"ui": access.start_settings(self.data_dir)}       # (port, address, certificate, Touch ID, lock)
                cfg = merged_config(raw)
                if aside:
                    if docs["config.json"][1]:
                        self.store.save("config.json", cfg)
                    self.store.update("state.json", lambda cur: cur.__setitem__(DAMAGED_KEY, (cur.get(DAMAGED_KEY) or []) + aside), {})
            except Exception:                            # the settings cannot be read right now (the disk, openssl): locked again, nothing runs on defaults
                self.store.close()
                raise
            self.config = cfg
            self.apply_language()
            self.sessions.set_idle(int(self.config["ui"].get("lock_minutes", 15)))
            self.categories_raw = mm_categories.with_paths(st.get("categories_raw") or [])
            self._read_prev_seen()
            threading.Thread(target=self._load_ledger_cache, name="kontor-cache", daemon=True).start()
            access.write_start(self.data_dir, self.config)
            log.info("Data opened after sign-in (%s) -- schedule and auto bookings go on", how)
        self.adopt_device_rights()                       # (outside the lock: it may save the settings)

    def _aside_damaged(self) -> List[dict]:
        """At a sign-in: the other files of the store that will never open with this key, set aside -- not those that look after
        their own damage (OWN_DAMAGE); one that cannot be looked at or moved (the disk) is left, the sign-in goes on. Noted for
        the page: what is not built anew by itself."""
        noted = []
        for n in self.store.files():
            if n in CORE_DOCS or n in OWN_DAMAGE:
                continue
            try:
                if self.store.damaged(n):
                    entry = self._set_aside(n)
                    if not REBUILT.fullmatch(n):
                        noted.append(entry)
            except OSError as e:
                log.warning("%s not looked at after the sign-in (%s) -- left as it is", n, type(e).__name__)
        return noted

    def _set_aside(self, name: str) -> dict:
        """The settings, the state or the password record after a sign-in, damaged for good -- the key is right (access checked
        it), yet the file does not open with it or holds no such record: it must not lock you out for ever. Set aside under
        another name (never deleted, never changed) and noted (the page says so until you restore a backup or close the
        notice); Kontor goes on without it -- the factory settings (nothing books by itself with them), an empty state. Never a
        new key, never a new setup."""
        kept = self.store.set_aside(name)
        if name == journal.FILE:                         # (never in a backup: nothing to restore -- the new one says so itself)
            journal.anew(self.store)
        log.error("%s does not read after the sign-in -- set aside as %s, going on without it", name, kept)
        return {"file": name, "kept": kept or "", "time": datetime.now().strftime("%Y-%m-%d %H:%M")}

    def settings_lost(self) -> bool:
        """The settings did not read and were set aside, and no backup was restored since: where your receipts and linked
        documents lie is not known for sure."""
        try:
            return any(x.get("file") == "config.json" for x in self.set_aside()) or bool(self.store.read_record("config.json")[1])
        except Exception:                                # neither the state nor the settings read right now: not known
            return True

    def damaged_now(self, e: StoreDamaged) -> str:
        """A file of the store that stopped reading while Kontor runs: set aside like one found at the sign-in, and noted -- the
        next request goes on without it (built anew or empty). Not the settings, the state, the password record: read at every
        sign-in, written again and again -- those are left for the next start ("start"; a request needing them says why
        meanwhile); not those that look after their own damage (OWN_DAMAGE). "aside": set aside, "": left as it is."""
        if e.name in CORE_DOCS:
            return "start"
        if e.name in OWN_DAMAGE or not self.store.is_open:
            return ""
        with self._open_lock:                            # (two requests at once on the one file: set aside once -- and never
            try:                                         # one written anew meanwhile)
                if not self._still_damaged(e.name):        # set aside by the other, or written anew: the next request reads
                    return "aside"
                entry = self._set_aside(e.name)
                if not REBUILT.fullmatch(e.name):
                    self.store.update("state.json", lambda cur: cur.__setitem__(DAMAGED_KEY, (cur.get(DAMAGED_KEY) or []) + [entry]), {})
                return "aside"
            except Exception as x:                       # (the disk itself fails: said by the answer, nothing more here)
                log.warning("Damaged %s not set aside (%s)", e.name, type(x).__name__)
                return ""

    def _still_damaged(self, name: str) -> bool:
        try:
            self.store.load_shared(name) if name.endswith(".json") else self.store.read_bytes(name)
        except StoreDamaged:
            return True
        return False

    def set_aside(self) -> List[dict]:
        """The files that did not read at a sign-in and were set aside (unlock), until the note is closed or a backup restored."""
        st = self.store.load_shared("state.json", {}) or {}
        return [x for x in (st.get(DAMAGED_KEY) or [] if isinstance(st, dict) else []) if isinstance(x, dict)]

    def password_set(self) -> bool:
        if not self.store.encrypted:                     # without encryption (tests only): Kontor's password in its record
            return bool(self.auth_record())
        return access.password_set(self.data_dir)

    def sign_in(self, password: str) -> bool:
        """Kontor's password: opens the data key (the store is locked) or checks it against the key in use."""
        if self.store.is_open:
            ok = self.check_password(password)
            if ok:
                self.adopt_device_rights()               # (at each sign-in until done: a list that did not read before may now)
            return ok
        got = access.unlock_password(self.data_dir, password)
        if got is None:
            return False
        self.unlock(*got)
        self.sync_touchid()
        return True

    def sign_in_touchid(self, demo: bool = False, tid: str = "") -> bool:
        """Touch ID (at the Mac): with the key in memory the macOS window confirms you; otherwise the Secure Enclave's key opens
        the data key -- after Touch ID or the Mac's password. The window says what the sign-in opens (demo: the demo, else your
        data); tid: the sign-in page's request (its window closes when the page switches, touchid_switch)."""
        reason = tr(auth.TOUCHID_REASON_DEMO if demo else auth.TOUCHID_REASON)
        if self.store.is_open:
            ok = auth.touchid_verify(reason, tid=tid)
            if ok:
                self.adopt_device_rights()
            return ok
        got = access.unlock_touchid(self.data_dir, reason, tid=tid)
        if got is None:
            return False
        self.unlock(*got)
        self.sync_touchid()
        return True

    # The sign-in page's Touch ID request: one at a time. What it opens (the demo or your data) is decided once its window is
    # confirmed -- as the page then wants it, not as it was when the window opened (the page may switch meanwhile).
    def touchid_begin(self, tid: str, demo: bool) -> dict:
        """A new request (tid: its random id; demo: what it opens) -- the one running from now on. One before it is replaced:
        it opens nothing, whatever its window gets, and its window closes."""
        req = {"id": tid, "demo": demo, "switched": False, "over": False}
        with TID_LOCK:
            old, self._tid = self._tid, req
            if old is not None:
                old["over"] = True
        if old is not None:
            auth.touchid_close(old["id"])
        return req

    def touchid_switch(self, tid: str, demo: bool) -> bool:
        """The page switched between the demo and your data while its request runs: confirmed, the request opens that now -- its
        window (which says the other) closes, the page asks anew. Only with the id of the request running."""
        with TID_LOCK:
            req = self._tid
            if req is None or not TID_RE.fullmatch(tid or "") or not secrets.compare_digest(req["id"], tid):
                return False
            if req["demo"] == demo:
                return True
            req["demo"], req["switched"] = demo, True
        auth.touchid_close(tid)
        return True

    def touchid_cancel(self) -> None:
        """Signed in another way (the password): the request running opens nothing, its window closes."""
        with TID_LOCK:
            old, self._tid = self._tid, None
            if old is not None:
                old["over"] = True
        if old is not None:
            auth.touchid_close(old["id"])

    def touchid_end(self, req: dict) -> Tuple[bool, bool, bool]:
        """The request answered: (what it opens now -- the demo?, switched meanwhile, replaced) -- no longer the one running."""
        with TID_LOCK:
            if self._tid is req:
                self._tid = None
            return req["demo"], req["switched"], req["over"]

    def check_password(self, password: str) -> bool:
        """Kontor's password while signed in (something weighty): does it open the key in use?"""
        if not self.store.encrypted:
            rec = self.auth_record()
            return bool(rec) and auth.verify_password(password, rec)
        return access.verify_password(self.data_dir, self.store.master, password)

    def sync_touchid(self) -> None:
        if not self.store.encrypted or not self.store.is_open:
            return
        try:
            access.set_touchid(self.data_dir, self.store.master, self.touchid_on())
        except Exception:
            log.exception("Touch ID's key not set up")

    def first_password(self, password: str) -> None:
        """The first password (setup): the key in use -- or a new one where no data are -- wrapped with it."""
        if self.store.encrypted or not self.store.is_open:
            key = access.setup_key(self.data_dir, self.store)
            opened = not self.store.is_open
            if opened:
                self.unlock(key, "password")
            try:
                if not access.complete(self.data_dir, key, password):
                    raise StoreError(tr("s_schluessel_passt_nicht"))
            except Exception:
                if opened:                               # a key kept nowhere: not used (nothing was written with it)
                    self.store.close()
                raise
        self.store.save("auth.json", auth.with_offline(auth.hash_password(password), password))
        self.sync_touchid()

    def set_password(self, password: str) -> None:
        if self.store.encrypted:
            access.change_password(self.data_dir, self.store.master, password)
        self.store.save("auth.json", auth.with_offline(auth.hash_password(password), password))

    # -- the companies' bookkeeping files (accounting.py) ------------------------------------------------------------------------
    def page_layout(self, data: bytes) -> dict:
        """A PDF's words and where they stand -- by the Mac's own helper, in its sandbox."""
        return receipt_text.layout_of(data, self.store.data_dir)

    @property
    def books(self) -> "accounting.Books":
        return accounting.Books(self.store, self.page_layout)

    # -- assistant (a language model on this Mac; assistant.py) --------------------------------------------------------------
    @property
    def assistant(self) -> "assistant_mod.Assistant":
        with self._assistant_lock:
            if self._assistant is None:
                self._assistant = assistant_mod.Assistant(self, {
                    "history": lambda uuid: account_history(self, uuid),
                    "history_set": lambda body: account_history_set(self, body),
                    "plan_update": lambda body: plan_update(self, body),
                    "plan_restore": lambda area, parts: plan_restore(self, area, parts),
                    "lock": ENTRY_LOCK, "settings_lock": RULES_LOCK,
                    "transactions": lambda q: filter_transactions(self, q)[0],
                    "status": lambda: self.status(True),
                    "receipt_counts": lambda: Belege(self.store, self.config).counts(),
                    "companies": lambda: accounting_areas(self), "has_books": lambda: bool(self.books.entries()),
                    "books": lambda area, to="", span="": {"figures": (accounting_figures(self, area, to, span) or {}).get("now"), "beside": (accounting_beside(self, area, to) or {}).get("now"),
                                                           "statement": (accounting_statement(self, area, to) or {}).get("now"), "items": accounting.items_view(self.books.items(area, to))},
                    "has_values": lambda: bool((self.store.load_shared("dataset.json", {}) or {}).get("valuations")),
                    "vat_areas": lambda: vat_areas(self), "vat": lambda area, year: vat_return(self, area, year),
                    "partnerships": lambda: partnerships(self), "distribution": lambda area, year: distribution(self, area, year),
                    "actions": lambda: actions(self, self._assistant.changes(False)),
                    "receipt_text": lambda data: receipt_text.text_of(data, self.store.data_dir),
                    "receipt_invoices": lambda data: receipt_text.invoices_of(data, self.store.data_dir),
                    "receipt_layout": lambda data: receipt_text.layout_of(data, self.store.data_dir),
                    "receipt_pictures": lambda data: receipt_text.pictures_of(data, self.store.data_dir),
                    "receipt_mine": lambda fields: receipt_mine(self, fields),
                    "receipt_matches": lambda fields, amount, day, name: receipt_matches(self, fields, amount, day, name),
                    "receipt_place": lambda tid, data=b"", name="": receipt_place(self, tid, data, name),
                    "file_receipt": lambda data, name, tid, note: assistant_file_receipt(self, data, name, tid, note),
                    "unfile_receipt": lambda did: assistant_unfile_receipt(self, did),
                    "categories": lambda: positions_overview(self.ledger, self.config, self.categories_raw, date.today()) if self.ledger is not None else {},
                    "uncategorized": lambda year, area: open_category_items(self, year, area) if self.ledger is not None else {},
                    "category_resolve": lambda path: mm_categories.resolve(mm_categories.index(self.categories_raw), path),
                    "category_problem": lambda path: mm_categories.assignable(mm_categories.index(self.categories_raw), path),
                    "rule_category": lambda text: mm_categories.rule_setting(self.categories_raw, text),
                    "categories_new": lambda: [c["path"] for c in self.categories_new()],
                    "category_paths": lambda: sorted(p for p, c in mm_categories.index(self.categories_raw).items()
                                                     if mm_categories.assignable(mm_categories.index(self.categories_raw), p) is None),
                    "approve_bookings": lambda shown: approve_bookings(self, shown),
                    "rule_preview": lambda section, old, new: rule_preview(self, section, old, new),
                    "save_rule": lambda section, old, new: save_assistant_rule(self, section, old, new),
                    "undo_rule": lambda section, old, new: undo_assistant_rule(self, section, old, new),
                    "hold_bookings": lambda keys: hold_back_bookings(self, keys),
                    "restore_bookings": lambda keys: restore_bookings(self, keys),
                    "assign": lambda ids, path, local: assistant_assign_categories(self, ids, path, local),
                    "unassign": lambda ids, path, local: unassign_categories(self, ids, path, local),
                    "rule_for": self.rule_for, "rule_keep": self.rule_keep, "rule_back": self.rule_back,
                    "own_data": lambda: (self.ledger, self.config, self.dataset(), self.umsatzliste(), self.categories_raw,          # what never goes out in an internet search
                                         dict({k: (self.store.load("state.json", {}) or {}).get(k) for k in ("last_run", "history")},         # (bookings waiting, balances typed in
                                              **self._books_known())),                                                                         # and what the companies' books say)
                    "bookings": lambda: {"made": kontor_bookings(self.ledger, self.store.load_shared(made_file.FILE, None))[:500],
                                         "held_back": len(self.config.get("not_book") or []),
                                         "deleted": sum(1 for x in self.config.get("not_book") or [] if x.get("how") == made_file.HOW),
                                         "runs": list(reversed((self.store.load("state.json", {}) or {}).get("history_source", [])))[:6]}})
            return self._assistant

    def _books_known(self) -> dict:
        """What the companies' bookkeeping says that the assistant can read, for the filter of the internet search (web_search.own_index):
        who owes and is owed with every item, and the figures."""
        out: Dict[str, list] = {"books_items": [], "books_figures": []}
        for area in accounting_areas(self) if self.books.entries() else ():
            for who in self.books.items(area).values():
                out["books_items"] += [{"name": p["name"], "sum": p["sum"] / 100, "items": [{"ref": i["ref"], "v": i["v"] / 100} for i in p["items"]]} for p in who["people"]]
            out["books_figures"] += [accounting_figures(self, area), accounting_statement(self, area)]
        return out

    def assistant_stop(self) -> None:
        """Ends the assistant's model (before a restart, an uninstall, at the end)."""
        a = getattr(self, "_assistant", None)            # the command line builds an App without its service parts
        if a is not None:
            try:
                a.stop_all(why="end")
            except Exception:  # pragma: no cover
                log.exception("Assistant: stop")

    # -- Konfiguration -----------------------------------------------------
    def save_config(self, cfg: dict) -> None:
        new = merged_config(cfg)
        changed = [k for k in sorted(set(new) | set(self.config or {})) if (self.config or {}).get(k) != new.get(k)]
        old_lang = i18n.lang()
        self.store.save("config.json", new)             # stored first, in use only then: settings that could not be saved never hold
        self.config = new
        log.info("Configuration saved (changed: %s)", ", ".join(changed) or "nothing")
        if any(k in changed for k in RULE_SECTIONS + ("counter_bookings",)):          # a rule saved: what waits for approval is planned again from it
            if getattr(self, "_by_sync", False) and not self.running:
                self._replan = True                         # (a read outside a sync: planned once its state is taken over, never against the old names -- refresh_ledger)
            else:
                replan_waiting(self, now=not getattr(self, "_by_sync", False))
        access.write_start(self.data_dir, self.config)          # what the service needs before the next sign-in
        if "ui" in changed:
            self.sync_touchid()
        self.sessions.set_idle(int(self.config["ui"].get("lock_minutes", 15)))
        self.apply_language()
        if i18n.lang() != old_lang and self.ledger is not None:
            self.request_rebuild("language")          # Hinweise der Auswertung in der neuen Sprache

    def apply_language(self) -> None:
        i18n.set_lang((self.config.get("ui") or {}).get("language") or "de")

    def auth_record(self) -> dict:
        return self.store.load("auth.json", {}) or {}

    def categories(self) -> List[dict]:
        out = []
        held = mm_categories.rule_texts(self.categories_raw)        # (what a booking rule stores for the one chosen: its text, and beside it ...)
        own = mm_categories.own_ids(self.categories_raw)            # (... its id, where it has one of its own)
        for c in self.categories_raw:
            b = c.get("budget") if isinstance(c.get("budget"), dict) else None
            out.append({"name": c.get("name"), "path": str(c.get("path") or c.get("name") or "").replace("\\", " / "),
                        "raw": str(c.get("path") or c.get("name") or ""), "id": str(c.get("uuid") or ""), "rule": held[len(out)], "keep": mm_categories.keep(own[len(out)], held[len(out)]),
                        "group": bool(c.get("group", False)), "depth": int(c.get("indentation") or 0),
                        "default": bool(c.get("default", False)), "budget": b if b and b.get("amount") else None})
        return out

    def touchid_on(self) -> bool:
        return bool((self.config.get("ui") or {}).get("touchid", True))

    def config_has_rules(self) -> bool:
        c = self.config
        return bool(c.get("loans") or c.get("companies") or c.get("areas") or c.get("real_estate"))

    def setup_steps(self) -> Dict[str, dict]:
        """How far the setup is, step by step -- the one place that says it: the page Einrichtung, the bar on the pages it leads
        through and "Einrichtung prüfen" all show this, so they never say different things. Per step: done; open: how many of its
        parts wait (accounts and categories to confirm, areas proposed); findings: what check_config found for its page (an error: not done).
        From the state read last -- MoneyMoney is not asked. The page adds what only it knows (Kontor opened as an app, the
        assistant's model)."""
        cfg, led = self.config, self.ledger
        ui, rc, tax_cfg = (cfg.get(k) or {} for k in ("ui", "receipts", "tax"))
        std = DEFAULT_CONFIG["receipts"]
        st, fresh = self.store.load_shared("state.json", {}) or {}, len(self.categories_new())
        found: Dict[str, List[dict]] = {}
        accounts = new = proposed = 0
        if led is not None:
            accounts = sum(1 for a in led.accounts.values() if not a.group)
            check_config(led, self.categories_raw, cfg, found)
            areas = bereiche_for(led, cfg)
            new = len(konten_neu(led, cfg, areas, account_roles(led, cfg)))
            proposed = 0 if cfg.get("areas") else len(areas)
        done = {
            "webapp": ui.get("webapp") is True,
            "connect": accounts > 0,
            "areas": bool(cfg.get("areas")),
            "accounts": accounts > 0 and not new,
            "history": bool(st.get("mm_history_src")),
            "categories": self.positions_taken() and not fresh,
            "rules": any(cfg.get(k) for k in ("loans", "companies", "account_mirrors", "counter_bookings")),
            "properties": bool(cfg.get("real_estate") or cfg.get("investments")),
            "tax": any(tax_cfg.get(k) for k in ("property_loans", "depreciation", "positions", "entities")),
            "receipts": rc.get("folder_confirmed") is True or any((rc.get(k) or std[k]) != std[k] for k in ("folder", "subfolder")),
            "iphone": (ui.get("bind") or "127.0.0.1") != "127.0.0.1",
            "assistant": False}
        waits = {"accounts": new, "areas": proposed, "categories": fresh}
        out = {}
        for k, ok in done.items():
            bad = [f for f in found.get(k, []) if f["severity"] in ("error", "warning")]
            out[k] = {"done": ok and not any(f["severity"] == "error" for f in bad), "open": waits.get(k, 0), "findings": bad}
        return out

    def positions_taken(self) -> bool:
        """The cash flow positions were taken over once (Cashflow-Positionen), or one of your own was chosen."""
        kf = self.config.get("cashflow") or {}
        return kf.get("positions_confirmed") is True or bool(kf.get("positions"))

    def categories_new(self) -> List[dict]:
        """Categories new in MoneyMoney since you last took the positions over (core.categories_new) -- none before the first
        time: the whole step waits then."""
        return categories_new(self.categories_raw, (self.store.load_shared("state.json", {}) or {}).get("categories_seen")) if self.positions_taken() else []

    def see_categories(self, shown: Optional[List[str]]) -> None:
        """The positions taken over: the categories the page showed (their ids) are looked at -- one that came to MoneyMoney since
        it was drawn is not. None (nothing said): all there are."""
        there = set(shown or ())
        ids = [str(c["uuid"]) for c in self.categories_raw if c.get("uuid") and (shown is None or str(c["uuid"]) in there)]

        def keep(st: dict) -> None:
            known = st.get("categories_seen") if isinstance(st.get("categories_seen"), list) else []
            st["categories_seen"] = list(dict.fromkeys(known + ids))
        self.store.update("state.json", keep, {})

    # -- MoneyMoney-Stand zwischenspeichern ---------------------------------
    def _load_ledger_cache(self) -> None:
        """Nach einem Neustart den letzten MoneyMoney-Stand aus dem (verschluesselten) Zwischenspeicher laden, damit
        Auswertungen und Verlauf sofort gehen -- auch wenn MoneyMoney gerade gesperrt oder geschlossen ist."""
        t0 = time.time()
        try:
            raw = self.store.read_bytes("moneymoney-ledger.bin")
            if not raw:
                return
            ledger, saved = ledger_from_bytes(raw)
        except Exception as e:
            log.info("MoneyMoney cache unusable (%s) -- recreated on next read", e)
            return
        with self.lock:
            if self.ledger is None:
                fp = ledger_fp(ledger)
                saved = self._seen_since(ledger, fp, saved)
                self.ledger, self.ledger_time, self.ledger_from_cache = ledger, saved or datetime.now(), True
                self.ledger_cache_fp = fp
        log.info("MoneyMoney data from %s loaded from cache: %d accounts, %d transactions (%.1f s)",
                 (saved.strftime("%Y-%m-%d %H:%M") if saved else "?"), len(ledger.accounts), len(ledger.txs), time.time() - t0)
        # Ohne erreichbares MoneyMoney liest der Zeitplaner nichts: Auswertung einmal im Hintergrund bauen, damit Zwischen-
        # ergebnisse (Kategorien, Zahlungsstroeme) bereitliegen und die erste Aenderung nach einem Neustart schnell geht
        if self.store.exists("dataset.json") and (not is_running() or self.moneymoney_gesperrt(max_age=0) is not False):
            self.request_rebuild("start", rules=True)

    def _note_seen(self, ledger: Ledger) -> None:
        """A read that found the cached state unchanged: its time and the banks' fetch times kept (state.json: ledger_seen) --
        the cache itself is written only when the data change. After a restart "MM → Kontor" and "Banken → MM" then name the
        last read, not the last one that brought something new (_seen_since)."""
        seen = {"fp": self.ledger_cache_fp, "at": self.ledger_time.isoformat(),
                "refresh": {u: a.refresh.isoformat() for u, a in ledger.accounts.items() if a.refresh is not None}}
        try:
            self.store.update("state.json", lambda st: st.__setitem__("ledger_seen", seen), {})
        except Exception as e:  # pragma: no cover - only the times shown after a restart
            log.debug("Read time not kept: %s", e)

    def _seen_since(self, ledger: Ledger, fp: str, saved: Optional[datetime]) -> Optional[datetime]:
        """The cached state as a later read found it unchanged (_note_seen; only for this very state): that read's time and
        the banks' fetch times then. Anything unreadable: the cache's own time."""
        try:
            seen = (self.store.load_shared("state.json", {}) or {}).get("ledger_seen")
            if not isinstance(seen, dict) or seen.get("fp") != fp:
                return saved
            at = datetime.fromisoformat(seen["at"])
            times = {u: datetime.fromisoformat(r) for u, r in (seen.get("refresh") or {}).items()}
            for u, t in times.items():                       # (only ever later: a fetch time never goes back)
                a = ledger.accounts.get(u)
                if a is not None and (a.refresh is None or a.refresh < t):
                    a.refresh = t
            return at if saved is None or at > saved else saved
        except Exception:  # noqa: BLE001 - a damaged entry: the cache's own time
            return saved

    def _save_ledger_cache(self, ledger: Ledger, force: bool = False) -> bool:
        """False: the same data are cached already -- nothing written."""
        fp = ledger_fp(ledger)
        if fp == self.ledger_cache_fp and not force:
            return False
        self.ledger_cache_fp = fp

        def work():
            t0 = time.time()
            try:
                self.store.write_bytes("moneymoney-ledger.bin", ledger_to_bytes(ledger, self.ledger_time))
                log.debug("MoneyMoney data cached (%.1f s)", time.time() - t0)
            except Exception as e:  # pragma: no cover
                log.warning("MoneyMoney data not cached: %s", e)
        threading.Thread(target=work, name="kontor-cache-save", daemon=True).start()
        return True

    def _save_followed(self, cfg: dict) -> None:
        """Settings that followed MoneyMoney's categories (take_categories): saved as any other -- only that what waits for
        approval is not planned again in the middle of the sync that reads them (replan_waiting, now=False)."""
        self._by_sync = True
        try:
            self.save_config(cfg)
        finally:
            self._by_sync = False

    def take_categories(self, cats: list, read: Optional[Ledger] = None) -> bool:
        """MoneyMoney's categories as just read. True when the tree changed (one added, deleted, renamed, moved): the list the
        next read compares with is stored -- also when nothing else changed -- and what you set for a category follows it.
        The new tree counts only once the settings that follow it are saved: a save that fails leaves the tree as it was, so
        the next read sees the change again and follows it then.
        read: the transactions read with it, not taken over yet (self.ledger still has the old names: what each category was for is
        seen there -- one it does not have, as after a restart or a list of categories that came late, by its new name)."""
        old = self.categories_raw
        if category_tree(old) == category_tree(cats):
            with RULES_LOCK:                             # (a rule set before it kept its category's id gets it now)
                ruled = mm_categories.follow_rules(self.config, cats)
                if ruled is not None:
                    self._save_followed(ruled)
            self.categories_raw = cats
            return False
        with RULES_LOCK:                                 # (settings a page saves meanwhile keep what is followed here)
            now, was = booked_sides(read, self.config), booked_sides(self.ledger, self.config)
            sides = {**{p: now[q] for p, q in category_moves(old, cats).items() if q in now}, **was}
            # what your booking rules book into: each by the id it keeps -- one without any yet (settings of an older version, a
            # package) first by the tree its text was written for, never by what that name means by now --, then as it lies in the
            # new one: as often as it is seen (a save that fails further down, Kontor ending in between)
            held = mm_categories.follow_rules(self.config, old) or self.config
            cfg = follow_categories(held, old, cats, sides)
            ruled = mm_categories.follow_rules(cfg if cfg is not None else held, cats) or (held if cfg is None and held is not self.config else None)
            if cfg is not None or ruled is not None:
                self._save_followed(ruled if ruled is not None else cfg)
                log.info("Categories changed in MoneyMoney: settings followed")
            self.categories_raw = cats
        moves, taken = category_moves(old, cats), self.positions_taken()

        def keep(st: dict) -> None:
            st["categories_raw"] = cats
            if taken:                                        # (what is new among them waits under Cashflow-Positionen)
                st["categories_seen"] = categories_seen(st.get("categories_seen"), old, cats)
            if mm_categories.follow_log(st, moves):          # what Kontor entered: still its own under the new name
                log.info("Categories changed in MoneyMoney: Kontor's entries followed")
        try:
            if moves:
                with ENTRY_LOCK:                         # (as the pages save planning: read, changed and saved in one go)
                    plan = self.plan_all()
                    if follow_plan(plan, moves):
                        self.store.save("plan.json", plan)
                        log.info("Categories changed in MoneyMoney: planning followed")
            self.store.update("state.json", keep, {})
        except Exception:
            self.categories_raw = old                    # not all saved: the next read sees the change again and follows the rest
            raise                                        # (what did follow is not moved twice: its old name is gone)
        return bool(old)

    def set_ledger(self, ledger: Ledger, reuse: bool = False) -> None:
        """Neuen MoneyMoney-Stand uebernehmen. reuse=True: sind die Daten unveraendert, bleibt der bisherige Stand mit seinen
        Zwischenergebnissen (Kategorien, Zahlungsstroeme) in Gebrauch -- nur der Lesezeitpunkt wird aktualisiert."""
        old = self.ledger
        ledger.books = ledger.books or accounting.for_values(self.store)
        if old is not None and old is not ledger and getattr(old, "_paired", None) and not getattr(ledger, "_paired", None):
            ledger._paired = dict(old._paired)             # Kategorien -> Zuordnen: transfers stay out until the report is rebuilt
        if reuse and old is not None and old is not ledger:
            try:
                same = self.ledger_cache_fp is not None and ledger_fp(ledger) == self.ledger_cache_fp
            except Exception:  # pragma: no cover
                same = False
            if same:
                log.debug("MoneyMoney data unchanged -- intermediate results kept")
                for u, a in ledger.accounts.items():          # Abrufzeiten der Banken (zaehlen nicht zum Fingerabdruck) aktuell halten
                    if u in old.accounts:
                        old.accounts[u].refresh = a.refresh
                # (only now: the key of the fetch times' answer -- abruf -- is the read time; set before, a status asked in
                #  between kept the old times under the new key)
                self.ledger_time, self.ledger_from_cache = datetime.now(), False
                old.known = getattr(ledger, "known", None) or getattr(old, "known", None)          # (what that read made of each transaction, for the next ones)
                newer = getattr(ledger, "full_at", None)
                if newer and (getattr(old, "full_at", None) is None or old.full_at < newer):
                    old.full_at, old.since = newer, getattr(ledger, "since", None)
                    self._save_ledger_cache(old, force=True)     # Zeitpunkt des vollstaendigen Lesens auch nach Neustart
                else:
                    self._note_seen(old)
                return
        self.ledger, self.ledger_time, self.ledger_from_cache = ledger, datetime.now(), False
        self.rules_due = True                            # (the list of transactions follows at the next look at it: umsatzliste)
        self._read_rev += 1
        self.kept.clear()                               # what was worked out from the state before holds its bookings in memory
        if not self._save_ledger_cache(ledger):         # the same data as cached (a new day, changed rules, an approval): the
            self._note_seen(ledger)                     # cache stays -- this read's time kept beside it

    def _freeze_assignments(self) -> None:
        if self.ledger is None:
            return
        with RULES_LOCK:
            try:
                new = freeze_assignments(self.ledger, self.config)
            except Exception:  # pragma: no cover
                log.exception("Freezing assignments")
                return
            if new is not None:
                self.save_config(new)
                log.info("Position and history source of confirmed accounts frozen (previously automatic)")

    def historie_einlesen(self, buf: bytearray) -> None:
        """Hintergrund: Kontostand-Verlauf aller Konten aus der hochgeladenen MoneyMoney-Datenbank uebernehmen.
        Der Puffer wird in jedem Fall ueberschrieben; gespeichert werden nur Monatsend-Staende, bei Depots dazu der Stand je Tag
        (verschluesselt)."""
        def step(t: str) -> None:
            self.mmh["step"] = t
        res: dict
        aufbau = os.path.join(HERE, "mm-history-schema.txt")
        try:
            ledger = self.ledger
            if ledger is None:
                raise mm_history.HistorieError(tr("s_erst_die_konten_aus_moneymoney"))
            accounts = {a.uuid: {"balance_amount": a.balance, "depot": a.portfolio, "iban": a.iban, "number": a.account_number, "sort_code": a.bank_code,
                                 "name": a.name, "currency": a.currency} for a in ledger.accounts.values() if not a.group}
            found, tables, fmt = mm_history.run(buf, accounts, date.today(), step=step, balance_at=balance_lookup(ledger),
                                                since=earliest_needed(self.config, date.today()))
            if not found or not found["accounts"]:
                with open(aufbau, "w", encoding="utf-8") as f:       # nur Tabellen-/Spaltennamen, keine Inhalte
                    f.write(mm_history.schema_text(tables, fmt))
                log.info("MoneyMoney database read (%s, %d tables), balances not recognized", fmt, len(tables))
                res = {"ok": False, "text": tr("s_die_kontostaende_wurden_in_der")}
            else:
                konten = found["accounts"]
                now = datetime.now().strftime("%Y-%m-%d %H:%M")
                try:
                    prev = self.store.load_shared(MM_HISTORY_FILE, {}) or {}
                except StoreDamaged as e:                # the earlier read does not open: set aside and noted (the page says so),
                    self.damaged_now(e)                  # never overwritten unseen -- this read stands alone
                    prev = {}
                # each account recognised now with what was read now, one not recognised this time keeps the earlier read's
                # (an account gone from MoneyMoney: not kept)
                datei, kept = merge_mm_history(prev, found, now, set(ledger.accounts))
                self.store.save(MM_HISTORY_FILE, datei)
                monate = sorted({mk for v in konten.values() for mk in v})          # (what this read brought)
                meta = {"time": now, "accounts": len(konten), "amounts": sum(len(v) for v in konten.values()),
                        "depots": sum(1 for u in konten if u in ledger.accounts and ledger.accounts[u].portfolio), "kept": len(kept),
                        "date_from": monate[0] if monate else None, "date_to": monate[-1] if monate else None}
                self.store.update("state.json", lambda cur: cur.__setitem__("mm_history_src", meta), {})
                if os.path.exists(aufbau):
                    os.remove(aufbau)
                log.info("Balances imported from MoneyMoney (%s): %d accounts, %d monthly values, %d daily values of portfolios (check %d/%d); "
                         "%d not recognised this time kept from the earlier read (%d of them portfolios)", fmt, meta["accounts"], meta["amounts"],
                         sum(len(v) for v in (found.get("days") or {}).values()), found["hits"], found["verified"], len(kept),
                         sum(1 for u in kept if ledger.accounts[u].portfolio))
                self.request_rebuild("balances from MoneyMoney")
                res = dict(meta, ok=True, kept_names=[ledger.accounts[u].name for u in kept])          # (the page names them)
        except mm_history.HistorieError as e:
            if str(e) != "aborted":
                log.info("MoneyMoney database not read: %s", str(e)[:120])
            res = {"ok": False, "text": tr("s_abgebrochen") if str(e) == "aborted" else str(e)}
        except Exception:  # pragma: no cover
            log.exception("Balances from MoneyMoney")
            res = {"ok": False, "text": tr("s_unerwarteter_fehler_details_im_protoko")}
        finally:
            mm_history._wipe(buf)
        self.mmh = {"running": False, "step": None, "result": res}

    def _rebuild_now(self) -> Tuple[bool, Optional[str]]:
        """Bericht aus dem letzten bekannten Stand neu bauen (synchron; nur aus dem Hintergrund-Thread aufrufen)."""
        def progress(f: float, text: str) -> None:
            self.bericht_fortschritt = {"share": round(f, 2), "step": text}
        if self.ledger is None:
            progress(0.02, tr("s_moneymoney_wird_gelesen"))
            ledger, err = self.refresh_ledger()
            if ledger is None:
                return False, err
        self._freeze_assignments()
        t0 = time.time()
        progress(0.03, tr("s_wartet_auf_laufenden_abgleich"))
        with REPORT_LOCK:       # one report at a time (dataset.json); a run (reading, rules, booking) goes on beside it
            st = self.store.load("state.json", {}) or {}
            self._lease_series = price_index.known(st.get(price_index.STATE))       # (its leases' hints reckon with this index)
            led, cfg, cat = self.ledger, self.config, self.store.stamp(categorize.FILE)
            try:
                warn = list((st.get("last_run") or {}).get("warnings") or [])       # the notes of the last run stay in the report
                # ... and what a sync dropped of your waiting assignments, until you have seen it (a sync's new last run comes
                # without them and gets them a moment later, _name_dropped: this report may be built in between)
                warn += [n for n in self._kept_notes(st, unseen=True) if n not in warn]
                ds = build_report(self.store, led, cfg, st, date.today(), warn, self.categories_raw, progress)
                self._rules_ready = (led, self.area_of(led, cfg))          # (which of its bookings are transfers is known now, in every area)
                with self._list_lock:                    # (a state read or a category assigned while this was built: put on top at the next look)
                    self._list_put(ds.pop("_transactions", None))
                    self._list_from, self._list_cat = weakref.ref(led) if led is not None else None, cat
            except Exception as e:  # pragma: no cover
                log.exception("Report from last data failed")
                return False, tr("s_bericht_fehlgeschlagen_s") % e
            # nur die Monats-Schnappschuesse zurueckschreiben -- Verlauf-Eingaben, die waehrend des Baus kamen, bleiben erhalten
            self.store.update("state.json", lambda cur: (merge_snapshots(cur, st.get("snapshots") or {}), merge_days(cur, st.get("depot_days") or {}),
                                                         merge_holdings(cur, st)), {})
        log.info("Report rebuilt from last data (%.1f s)", time.time() - t0)
        return True, None

    def _rebuild_worker(self) -> None:
        while True:
            with self.rebuild_cv:
                if not self.rebuild_pending:
                    self.rebuild_running = False
                    self.rebuild_cv.notify_all()
                    return
                self.rebuild_pending = False
                reasons, self.rebuild_reasons = self.rebuild_reasons, []
                rules, self.rebuild_rules = self.rebuild_rules, False
            t0 = time.time()
            log.debug("Rebuilding report (%s)", ", ".join(reasons) or "requested")
            self.writing_done(WRITER_FIRST)
            try:
                ok, err = self._rebuild_now()
            except Exception as e:      # anything unexpected (disk full, a file that does not open): said in the report; the worker goes on
                log.error("Report rebuild failed: %s", e, exc_info=True)
                ok, err = False, str(e)[:300]
            with self.rebuild_cv:
                # (to the microsecond: the page draws anew when as_of differs from the report it holds -- two builds within one
                # second, e.g. a field saved right after the report before it, read as the same and the second was never shown)
                self.bericht = {"as_of": datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f"), "duration": round(time.time() - t0, 1),
                                "error": None if ok else err, "reason": ", ".join(reasons)}
                self.rebuild_cv.notify_all()
            if ok:
                try:
                    if not rules:
                        self._rules_look()               # (they enter nothing now, but whether one rests is said at once)
                    elif self._apply_rules(after_report=True) is None:          # (the report knows which bookings are transfers: your rules' turn)
                        with self.rebuild_cv:
                            self.rebuild_rules = self.rebuild_rules or self.rebuild_pending          # (another one follows already: after that one)
                except Exception:  # pragma: no cover - the service keeps running
                    log.exception("Category rules")
            if ok:
                try:
                    self.receipts_auto_tick(now=True)
                except Exception:  # pragma: no cover - the service keeps running
                    log.exception("Rule for electronic invoices")
            if ok and rules:
                self.warm_categories()                   # (the transfers it paired: the list under Kategorisieren follows)

    def request_rebuild(self, grund: str = "", rules: bool = False) -> None:
        """Berichtsneubau anstossen (kehrt sofort zurueck). Mehrere Anstoesse waehrend eines Laufs ergeben genau einen weiteren Lauf.
        Kategorisieren is worked out anew beside it (a change of yours, a sync: warm_categories). rules=True: your category rules,
        which write into MoneyMoney, run after it -- only where the Mac or a confirmed click asks for it, said each time. Else they
        are due (rules_due) and look at the next sync at the Mac: a device that only looks never sets them going."""
        self.warm_categories()
        with self.rebuild_cv:
            self.rebuild_pending = self.rules_due = True
            self.rebuild_rules = self.rebuild_rules or rules
            if grund and grund not in self.rebuild_reasons:
                self.rebuild_reasons.append(grund)
            if not self.rebuild_running:
                self.rebuild_running = True
                threading.Thread(target=self._rebuild_worker, name="kontor-report", daemon=True).start()

    def rebuild_report(self, wait: bool = False, grund: str = "", timeout: float = 600.0, rules: bool = False):
        """Neubau anstossen. wait=True wartet auf das Ergebnis und liefert (ok, fehler); sonst ('angefordert', None)."""
        self.request_rebuild(grund, rules=rules)
        if not wait:
            return "requested", None
        with self.rebuild_cv:
            self.rebuild_cv.wait_for(lambda: not self.rebuild_running and not self.rebuild_pending, timeout=timeout)
            b = self.bericht
        return (b.get("error") is None and b.get("as_of") is not None), b.get("error")

    def securities_known(self) -> Tuple[dict, dict, dict]:
        st = self.store.load_shared("state.json", {}) or {}
        mmh = self.store.load_shared(MM_HISTORY_FILE, {}) or {}
        return st, mmh, security_names.catalog(mmh.get("securities") or {}, st.get("sec_names") or {})

    def securities_unnamed(self) -> dict:
        """Securities that have only an ISIN (no name in MoneyMoney) and the list of all securities with their names: MoneyMoney's,
        looked up, your own."""
        st, mmh, known = self.securities_known()
        done = st.get("sec_search") or {}
        found, own = done.get("names") or {}, done.get("own") or {}
        offen = security_names.unnamed(mmh.get("securities") or {}, st.get("snapshots_sec") or {}, st.get("sec_names") or {},
                                       list(found) + list(done.get("without") or []) + list(own))
        liste = [{"isin": i, "mm": known.get(i, ""), "looked_up": found.get(i, ""), "own_name": own.get(i, "")} for i in set(known) | set(found)]
        liste.sort(key=lambda x: ((x["own_name"] or x["mm"] or x["looked_up"] or "~").lower(), x["isin"]))
        return {"open": offen, "found": len(found), "without": len(done.get("without") or []), "time": done.get("time"), "list": liste,
                "from_mm": sum(1 for x in liste if x["mm"])}

    def securities_lookup(self) -> dict:
        """Look up the names of the securities without one (only on request): sends only their ISINs to OpenFIGI."""
        offen = self.securities_unnamed()["open"]
        names = security_names.lookup(offen) if offen else {}
        now = datetime.now().strftime("%Y-%m-%d %H:%M")

        def upd(cur: dict) -> None:
            w = cur.setdefault("sec_search", {})
            w["time"] = now
            w.setdefault("names", {}).update(names)
            w["without"] = sorted((set(w.get("without") or []) | set(offen)) - set(w["names"]))
        self.store.update("state.json", upd, {})
        log.info("Security names: %d ISINs looked up, %d names found", len(offen), len(names))
        return {"sent": len(offen), "new": len(names)}

    # -- prices: the balance sheet in today's purchasing power (price_index.py) ----------------------------------------------
    def price_state(self) -> dict:
        st = (self.store.load_shared("state.json", {}) or {}).get(price_index.STATE)
        return st if isinstance(st, dict) else {}

    def price_factors(self, area: str, months: List[str], base: str) -> dict:
        """Per month the factor into the money of month base -- the index as Kontor knows it, after its last month the area's
        inflation of Planung -- and what the page says about it (until when the index is known, when it was fetched)."""
        st = self.price_state()
        res = price_index.factors(price_index.known(st), months, base, price_index.rate_of(self.plan_for(area)))
        res.update(fetched=str(st.get("fetched") or "") if price_index.counts(st) else "", bundled=price_index.BUNDLED_AS_OF)
        return res

    def price_refresh_soon(self) -> None:
        """Newer months of the index when it is time (price_index.due): one try in the background -- asked while the page shows
        the balance sheet in today's money, and by the schedule while a lease follows the index (lease_prices). Never in the
        demo, never signed out, never while MoneyMoney's database is read (mm_history: no connection meanwhile); and in this run
        not again within RETRY of the last try even when that try could not be kept (state.json not written: a full disk)."""
        if self.DEMO or not self.store.is_open or mm_history.AKTIV.is_set():
            return
        last = self._price_tried
        if last is not None and 0 <= time.time() - last < price_index.RETRY:
            return
        if not price_index.due(self.price_state(), date.today(), time.time()):
            return
        with self._price_lock:
            if self._price_busy:
                return
            self._price_busy = True
            self._price_tried = time.time()
        threading.Thread(target=self._price_refresh, name="kontor-prices", daemon=True).start()

    def _price_refresh(self) -> None:
        try:
            # through the sealed reader of the internet search, always in the Mac's sandbox
            reader = self.price_reader or web_search.Reader(self.data_dir, lambda: "strict")
            st = price_index.refresh(reader, self.price_state(), date.today(), time.time())
            self.store.update("state.json", lambda cur: cur.__setitem__(price_index.STATE, st), {})
        except Exception:                                # (signed out meanwhile, the disk): the next look tries again
            log.exception("Prices: refresh failed")
        finally:
            with self._price_lock:
                self._price_busy = False

    def lease_prices(self) -> None:
        """A lease that runs and follows the index (leases.wants_index) needs the index's newest month: asked for as for the
        balance sheet in today's money (price_refresh_soon -- when it is time, through the same gate), and the report built
        anew once the index differs from the one it was built with (the hints on the tab Mieter follow). By the schedule;
        never in the demo, never signed out."""
        if self.DEMO or not self.store.is_open or not leases.wants_index(self.config, date.today()):
            return
        self.price_refresh_soon()
        built = self._lease_series
        if built is not None and price_index.known(self.price_state()) != built:
            self._lease_series = None                    # (asked once: the build sets it again)
            self.request_rebuild("price index")

    # -- the companies' trial balances out of the user's data warehouse (warehouse.py) ------------------------------------------
    def warehouse_soon(self, by_hand: bool = False) -> bool:
        """A fetch in the background, one at a time: on the user's click, else by the schedule when it is time (warehouse.due). Only switched
        on and with a key; never in the demo, never signed out, never while MoneyMoney's database is read."""
        if self.DEMO or not self.store.is_open or mm_history.AKTIV.is_set():
            return False
        conf, last = warehouse.settings(self.store), (self.store.load_shared(warehouse.FILE, {}) or {}).get("last")
        if not by_hand and time.monotonic() < self._warehouse_rest:
            return False
        if not conf["on"] or warehouse.access(self.store) is None or not (by_hand or warehouse.due(conf, last if isinstance(last, dict) else None, time.time())):
            return False
        with self._warehouse_lock:
            if self._warehouse_busy:
                return False
            self._warehouse_busy = True
        threading.Thread(target=self._warehouse_run, name="kontor-warehouse", daemon=True).start()
        return True

    def _warehouse_run(self) -> None:
        """The fetch: what came whole is taken over together (Books.fetched), unless the user changed the settings or took the key away
        meanwhile. In the log only how it ended and how many months -- no name, no amount."""
        said: Dict[str, Any] = {"tried": time.time(), "code": "", "about": [], "new": 0, "same": 0, "problems": []}
        try:
            # when it was tried is written before anything goes out: what cannot be written would be asked (and paid) again and again
            self._warehouse_rest = time.monotonic() + warehouse.RETRY
            self.store.update(warehouse.FILE, lambda d: d.__setitem__("last", dict(d.get("last") if isinstance(d.get("last"), dict) else {}, tried=said["tried"])), {})
            self._warehouse_rest = 0.0
            conf, key = warehouse.settings(self.store), warehouse.access(self.store)
            # through the sealed reader of the internet search, always in the Mac's sandbox
            reader = self.warehouse_reader or web_search.Reader(self.data_dir, lambda: "strict", "data warehouse")

            def ask(req: dict) -> dict:                  # (nothing goes out once MoneyMoney's database is read, or signed out)
                if mm_history.AKTIV.is_set() or not self.store.is_open:
                    raise warehouse.Failed("paused")
                return reader(req)
            skip: Set[str] = set()                       # areas of which nothing could be taken: not read again in this fetch
            try:
                for turn in range(50):                   # (a first fetch of many years: in parts, the newest first)
                    if key is None or not self.store.is_open:
                        return
                    here = accounting_areas(self)
                    now = dict(conf, areas={a: g for a, g in conf["areas"].items() if a in here and a not in skip})
                    of, taken = warehouse.origins(now), 0
                    got = warehouse.run(ask, key, now, self.books.marks(of), date.today())
                    if not turn:
                        said.update(same=got["same"], companies=got["companies"])
                    said["problems"] += [p for p in got["problems"] if p not in said["problems"]]
                    skip |= set(got["bad"])
                    with accounting.LOCK:
                        if not self.store.is_open or warehouse.settings(self.store) != conf or warehouse.access(self.store) != key:
                            return
                        for a in got["sound"]:           # each company for itself: one that is refused stops no other
                            try:
                                taken += self.books.fetched([f for f in got["files"] if f["area"] == a], {a: of[a]})
                            except accounting.Refused as e:
                                skip.add(a)
                                said["problems"].append(["said", conf["areas"][a], str(e)])
                    said["new"] += taken
                    if not got["left"] or not (taken or skip - (set(conf["areas"]) - set(now["areas"]))):
                        break
            except warehouse.Failed as e:
                said.update(code=e.code, about=e.about)
            except Exception as e:                       # (a full disk, a file of the store: said, nothing taken)
                log.warning("Data warehouse: ended with %s", type(e).__name__)
                said.update(code="inside")
            with accounting.LOCK:
                if self.store.is_open and warehouse.access(self.store) == key:          # (taken away meanwhile: nothing is written any more)
                    was = (self.store.load_shared(warehouse.FILE, {}) or {}).get("last")
                    was = was if isinstance(was, dict) else {}
                    said.setdefault("companies", was.get("companies") or [])
                    said["done"] = was.get("done") if said["code"] else time.time()
                    self.store.update(warehouse.FILE, lambda d: d.__setitem__("last", said), {})
            if said["new"] and self.ledger is not None and any(valuation.method(c) == "ebitda" for c in valuation.chosen(self.config)):
                self.request_rebuild("data warehouse")          # (the companies valued by their EBITDA follow, as after a file loaded)
            (log.warning if said["code"] or said["problems"] else log.info)("Data warehouse: %s, %d month(s) taken, %d unchanged, %d problem(s)", said["code"] or "read", said["new"], said["same"], len(said["problems"]))
        except Exception as e:                           # (signed out meanwhile)
            log.warning("Data warehouse: fetch ended (%s)", type(e).__name__)
        finally:
            with self._warehouse_lock:
                self._warehouse_busy = False

    def warehouse_bookings(self, area: str, no: str, to: str) -> dict:
        """The bookings behind one account of the trial balance that counts for a month, asked for by the user's click and held against the
        warehouse's own list of that month: "off", what they make other than its balance moved (None: there is no such list; "at": when it was
        fetched). Asked for since that list's year began, else since the one shown. Shown, never kept; in the log no name."""
        e = self.books.shown(area, to)[1] if area in accounting_areas(self) else None
        if e is None or e["sum"]["to"] != to:
            raise warehouse.Failed("incomplete")
        own = next((x for x in self.books.entries() if x["area"] == area and x.get("src") and not x["sum"].get("broken") and x["sum"]["to"] == to), None)
        since, last = (own or e)["sum"]["from"], calendar.monthrange(int(to[:4]), int(to[5:]))[1]
        got = self._warehouse_bookings(area, no, since + "-01", "%s-%02d" % (to, last))
        read = self.books.read(own["id"]) if own else {}
        # (an account the list does not know did not move, as in Books.apart)
        off = got["s"] - got["h"] - sum(x["b"] - x["a"] for x in read["lines"] + read["personal"] if x["no"].lstrip("0") == no.lstrip("0")) if own else None
        log.info("Data warehouse: the bookings of an account read (%d)", got["n"])
        eur = lambda c: None if c is None else c / 100
        return {"area": area, "no": no, "from": since, "to": to, "at": own["at"][:10] if own else "", "n": got["n"], "s": eur(got["s"]), "h": eur(got["h"]), "off": eur(off),
                "rows": [dict(r, s=eur(r["s"]), h=eur(r["h"])) for r in got["rows"]]}

    def _warehouse_bookings(self, area: str, no: str, lo: str, hi: str) -> dict:
        """... asked of the warehouse: only where it is set up and the company assigned, never in the demo."""
        conf, key = warehouse.settings(self.store), warehouse.access(self.store)
        if self.DEMO or not conf["on"] or key is None or area not in conf["areas"]:
            raise warehouse.Failed("incomplete")
        reader = self.warehouse_reader or web_search.Reader(self.data_dir, lambda: "strict", "data warehouse")

        def ask(req: dict) -> dict:
            if mm_history.AKTIV.is_set() or not self.store.is_open:
                raise warehouse.Failed("paused")
            return reader(req)
        return warehouse.bookings(ask, key, conf, conf["areas"][area], no, lo, hi)

    # -- letters Kontor writes for a company (letters.py): the Dauermietrechnung of a lease ----------------------------------
    def letters_issued(self) -> List[dict]:
        """Every letter made so far, in the order made (letters.json): its number, what for, the file -- never one taken out."""
        d = self.store.load("letters.json", {}) or {}
        return [x for x in (d.get("issued") if isinstance(d, dict) else None) or [] if isinstance(x, dict)]

    def letter_numbers(self, folder: str) -> List[str]:
        """Every number given so far: in the register, on the properties' documents -- and in the names of the files under
        Export/Dokumente (and Rechnungen, where they went before) in the receipt folder (one lost from the register, which a damaged or missing letters.json or a backup
        loaded on another Mac would otherwise give again; an iCloud file not on this Mac counts by its stand-in)."""
        out = [str(x.get("number") or "") for x in self.letters_issued()]
        for im in self.config.get("real_estate") or []:
            for d in (im.get("documents") if isinstance(im, dict) and isinstance(im.get("documents"), list) else None) or []:
                if isinstance(d, dict) and isinstance(d.get("number"), str):
                    out.append(d["number"])
        for parts in (LETTERS_DIR,) + LETTERS_DIRS_BEFORE:
            for _d, _sub, names in os.walk(os.path.join(folder, *parts)):
                for n in names:
                    n = n[1:-7] if n.startswith(".") and n.endswith(".icloud") else n
                    out.append(n.split(" ", 1)[0])
        return out

    def letter_parts(self, pid: str, lid: str) -> Tuple[dict, dict, dict, Dict[str, str]]:
        """The property, its lease (as read: leases.normalized), its area and the area's details (letters.company) --
        LookupError (which: "property", "lease") or ValueError (the lease cannot be read)."""
        im = next((x for x in self.config.get("real_estate") or [] if isinstance(x, dict) and str(x.get("id")) == pid), None)
        if im is None:
            raise LookupError("property")
        raw = next((x for x in im.get("leases") or [] if isinstance(x, dict) and str(x.get("id")) == lid), None) if isinstance(im.get("leases"), list) else None
        if raw is None:
            raise LookupError("lease")
        area = next((b for b in self.config.get("areas") or [] if isinstance(b, dict) and str(b.get("id")) == str(im.get("area") or "")), None) or {}
        return im, leases.normalized(raw), area, self.letter_company(area)

    def letter_company(self, area: dict) -> Dict[str, str]:
        """The area's details (letters.company) as a letter made now takes them (letters.company_now: its bank as MoneyMoney holds it)."""
        return letters.company_now(area.get("letterhead"), self.ledger)

    def letter_look(self, comp: Dict[str, str]) -> Tuple[Any, Any]:
        """(fonts, logo) of a letter: the Mac's own font, embedded where it allows it (pdf_fonts; none: Helvetica), and the
        company's logo (none where it is not set, not found or not a picture this can hold -- never in the demo)."""
        pair = pdf_fonts.system_pair()
        return (pdf_write.embedded(pair) if pair else None), (self.letter_logo(comp["logo"]) if comp["logo"] and not self.DEMO else None)

    def letter_logo(self, path: str):
        """The logo at path as the PDF holds it (pdf_write.Image) -- read again only when the file changed; None (logged without
        its path) when it cannot be read."""
        try:
            full = os.path.expanduser(path)
            if not os.path.isabs(full):
                raise ValueError("path")
            st = os.stat(full)
            if not os.path.isfile(full) or st.st_size > pdf_write.MAX_IMAGE_BYTES:
                raise ValueError("size")
            key = (full, st.st_mtime_ns, st.st_size)
            hit = LOGO_CACHE.get("logo")
            if hit and hit[0] == key:
                return hit[1]
            with open(full, "rb") as f:
                img = pdf_write.Image.read(f.read(pdf_write.MAX_IMAGE_BYTES + 1))
            LOGO_CACHE["logo"] = (key, img)
            return img
        except (OSError, ValueError) as e:
            log.warning("Letter without its logo (%s)", type(e).__name__)
            return None

    def letter_state(self, pid: str) -> Dict[str, dict]:
        """For each lease of the property: its Dauermietrechnungen (newest first), from which month a new one is due (None:
        the last still holds) and why; whether one made now carries its figures as an e-invoice (letters.e_invoice)."""
        im = next((x for x in self.config.get("real_estate") or [] if isinstance(x, dict) and str(x.get("id")) == pid), None)
        area = next((b for b in self.config.get("areas") or [] if isinstance(b, dict) and str(b.get("id")) == str((im or {}).get("area") or "")), None) or {}
        comp = self.letter_company(area)
        issued = [x for x in self.letters_issued() if x.get("property") == pid and x.get("kind") == "rent_invoice"]
        out: Dict[str, dict] = {}
        behind = self.reminders_now(pid)
        for raw in ((im or {}).get("leases") if isinstance((im or {}).get("leases"), list) else None) or []:
            try:
                lz = leases.normalized(raw)
            except (ValueError, TypeError):
                continue
            mine = [x for x in issued if x.get("lease") == lz["id"]]
            last = mine[-1] if mine else None
            try:
                due = letters.proposal(lz, date.today(), last)
            except (ValueError, TypeError):                  # (a record changed by hand: as if none)
                due = letters.proposal(lz, date.today(), None)
            key = letters.reason_key(lz, due) if due and last else ""
            out[lz["id"]] = {"issued": list(reversed(mine)), "due": due, "reason": letters.REASONS.get(key, ""), "reason_key": key,
                             "needed": bool(due) and (lz["vat"] == "taxable" or last is not None), "e_invoice": letters.e_invoice(comp, lz),
                             "index": self.letter_index_state(pid, lz, bool(mine)),
                             "reminder": self.letter_reminder_state(behind.get(lz["id"]), lz, comp)}
        return out

    def letter_index_state(self, pid: str, lz: dict, invoiced: bool) -> Optional[dict]:
        """The declaration of the rent the lease's index clause set last: its month and amounts, the last day it may reach the
        tenant, whether it is still to be made (leases.notice) and those made for it (newest first) -- None without an index
        clause or a rent set by it."""
        st = leases.index_stage(lz) if (lz.get("adjust") or {}).get("kind") == "index" else None
        if st is None:
            return None
        r, prev = st
        made = [x for x in self.letters_issued() if x.get("kind") == "index_letter" and x.get("property") == pid and x.get("lease") == lz["id"]]
        today = date.today()
        by = leases.told_by(lz, r["from"])
        needed = leases.notice(lz, today, leases.told_of(made).get((pid, lz["id"])) or ()) is not None
        error = ""
        if needed and not (by and today > by):           # (what keeps the letter from being made, said before the click)
            try:
                letters.index_figures(lz, r["from"], price_index.known(self.price_state()), today)
            except ValueError as e:
                error = lease_error(e)
        return {"month": r["from"], "net": r["net"], "before": prev["net"], "by": by.isoformat() if by else "", "late": bool(by and today > by),
                "earliest": leases.told_from(lz, today), "made": [x for x in reversed(made) if x.get("month") == r["from"]],
                "needed": needed, "error": error, "invoice": invoiced or lz["vat"] == "taxable"}

    def letter_index_told(self, pid: str, lid: str, month: str, made: date) -> dict:
        """The rent set by the index from month noted as told without a letter from Kontor (told on paper, before Kontor knew):
        kept in the register beside the letters -- no file, no number; the hint goes. LookupError (no such property, lease) /
        ValueError ("index_letter.none": no such rent)."""
        with LETTERS_LOCK:
            im, lz, area, comp = self.letter_parts(pid, lid)
            st = leases.index_stage(lz, month) if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month or "") else None
            if st is None:
                raise ValueError("index_letter.none")
            r, prev = st
            entry = {"number": "", "kind": "index_letter", "by_hand": True, "area": str(im.get("area") or ""), "property": pid, "lease": lid,
                     "tenant": lz["tenant"], "month": month, "date": made.isoformat(), "file": "", "sha": "", "net_before": prev["net"],
                     "net": r["net"], "index_month": r.get("index_month") or "", "index_value": r.get("index_value"), "company": comp["name"]}
            self.store.update("letters.json", lambda cur: cur.setdefault("issued", []).append(entry), {})
        if self.ledger is not None:
            self.request_rebuild("index letter")             # (the hint under Offen goes)
        log.info("Rent by index noted as told: property %s, lease %s", pid, lid)
        return entry

    def letter_index_pdf(self, pid: str, lid: str, month: str, made: date, preview: bool) -> Tuple[bytes, dict, dict, dict, Dict[str, str]]:
        """The declaration of the rent set by the index from month (letters.index_letter) as the PDF and what it rests on:
        (pdf, property, lease, area, company). LookupError / ValueError as letter_parts and letters.index_letter."""
        im, lz, area, comp = self.letter_parts(pid, lid)
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month or ""):
            raise ValueError("month")
        invoiced = any(x.get("kind") == "rent_invoice" and x.get("property") == pid and x.get("lease") == lid for x in self.letters_issued())
        unit = price_index.BUNDLED_UNIT.replace("=", " = ")
        pdf = letters.index_letter(comp, lz, im, month, made, price_index.known(self.price_state()), unit, invoiced or lz["vat"] == "taxable",
                                   preview, *self.letter_look(comp))
        return pdf, im, lz, area, comp

    def letter_index_make(self, pid: str, lid: str, month: str, made: date) -> dict:
        """Make the declaration of the rent set by the index from month: the PDF written into the receipts folder
        (Export/Dokumente/<area>/<year>, never over a file), kept in the register (no number: it is no invoice) and linked to
        the property as a document; the report is built anew (the hint under Offen goes). LookupError / ValueError: nothing
        made."""
        with LETTERS_LOCK:
            pdf, im, lz, area, comp = self.letter_index_pdf(pid, lid, month, made, False)
            fig = letters.index_figures(lz, month, price_index.known(self.price_state()), made)
            bl = Belege(self.store, self.config)
            err = bl.ensure_folder()
            if err:
                raise OSError(err)
            entry = {"number": "", "kind": "index_letter", "area": str(im.get("area") or ""), "property": pid, "lease": lid,
                     "tenant": lz["tenant"], "month": month, "date": made.isoformat(), "net_before": fig["net_before"], "net": fig["net"],
                     "index_month": fig["index_month"], "index_value": fig["index_value"], "company": comp["name"]}
            entry = self.letter_keep(bl.folder, area, comp, made, ("Mieterhöhung" if fig["net"] >= fig["net_before"] else "Mietsenkung") + " " + month, pdf, entry)
        entry = self.letter_link(pid, entry["file"], entry, tr("ix_doc_titel_s") % ("%s/%s" % (month[5:7], month[:4])), tr("ix_doc_art"))
        if self.ledger is not None:
            self.request_rebuild("index letter")             # (the hint under Offen goes)
        log.info("Letter made: index declaration of property %s, lease %s", pid, lid)
        return entry

    def letter_keep(self, folder: str, area: dict, comp: Dict[str, str], made: date, stem: str, pdf: bytes, entry: dict) -> dict:
        """A letter without a number written into the receipts folder (Export/Dokumente/<area>/<year>/<stem> <tenant>.pdf -- a
        word first: never read as a number, letter_numbers --, never over a file, yours alone from the start) and kept in the
        register: both or neither. The entry, its file and digest filled in. Only under LETTERS_LOCK."""
        fd, full = new_document(folder, area.get("name") or comp["name"], made, "%s %s" % (stem, clean_name(entry["tenant"], 60)))
        entry = dict(entry, file=full, sha=doc_links.digest(pdf))
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(pdf)
            self.store.update("letters.json", lambda cur: cur.setdefault("issued", []).append(entry), {})
        except BaseException:
            _remove_quietly(full)                                # (kept in the register or not made at all)
            raise
        return entry

    # -- a reminder of rent in arrears (arrears.py, letters.reminder_letter) ------------------------------------------------------
    def reminders_now(self, pid: str) -> Dict[str, Optional[dict]]:
        """What there is to remind each tenant of the property of right now (arrears.state, by the lease's id) -- as the report
        has it (core.lease_rows), from the bookings and the register as they are. Worked out for all properties at once and kept
        (keep): one after the other they ask for the same."""
        if self.ledger is None:
            return {}

        def make() -> Dict[str, Dict[str, Optional[dict]]]:
            rows = lease_rows(self.ledger, self.config, bereiche_for(self.ledger, self.config), date.today(), self.price_state(), self.letters_issued())
            return {k: {r["id"]: r.get("reminder") for r in rs} for k, rs in rows.items()}
        return copy.deepcopy(self.keep("reminders-now", make, ("state.json",) + LETTER_FILES).get(pid) or {})

    def letter_reminder_state(self, st: Optional[dict], lz: dict, comp: Dict[str, str]) -> Optional[dict]:
        """The state of a lease's arrears as its page shows it: with what keeps a letter from being made, in words ("error": said
        before the click). "rates": the half-years interest on what is due would need a base rate for that Kontor does not hold yet
        (arrears.missing_rates), each with the one entered for a letter before."""
        if st is None:
            return None
        gaps = arrears.missing_rates(arrears.interest_since([m for m in st["months"] if m["state"] == "due"]), date.today()) if st["state"] == "due" else []
        if gaps:
            told = self.base_rates_told()
            st = dict(st, rates=[{"from": s, "rate": told.get(s)} for s in gaps])
        why = st["why"]
        if not why and st["state"] == "due":
            why = "company" if letters.missing(comp, invoice=False) else "iban" if not comp["iban"] else ""
            if not why:
                try:
                    letters.recipient(lz)
                except ValueError:
                    why = "recipient"
        return dict(st, error=lease_error(ValueError("reminder.%s %s" % (why, st["account"]))) if why else "")

    def base_rates_told(self) -> Dict[str, float]:
        """The base rates entered by hand for a reminder made before (letters.json, the last one holds): asked for only once."""
        out: Dict[str, float] = {}
        for x in self.letters_issued():
            for k, v in (x["base_rates"] if isinstance(x.get("base_rates"), dict) else {}).items():
                try:
                    out.update({s: float(r) for s, r in arrears.own_rates({k: v}, date.today()).items()})
                except ValueError:                               # (none a letter of Kontor's could rest on)
                    pass
        return out

    def letter_reminder_pdf(self, pid: str, lid: str, made: date, ask: dict, preview: bool) -> Tuple[bytes, dict, dict, dict, dict, Dict[str, str]]:
        """The reminder of the lease's rent in arrears as the PDF and what it rests on: (pdf, figures, property, lease, area,
        company). LookupError / ValueError as letter_parts, arrears.figures and letters.reminder_letter. A preview asks for no
        look at the payments that might be the rent first: nothing is made."""
        im, lz, area, comp = self.letter_parts(pid, lid)
        st = self.reminders_now(pid).get(lid)
        if preview and st:
            ask = dict(ask, seen=[c["id"] for c in st["candidates"]])
        fig = arrears.figures(lz, st, arrears.told(self.letters_issued(), pid, lid), made, ask)
        return letters.reminder_letter(comp, lz, im, fig, made, preview, *self.letter_look(comp)), fig, im, lz, area, comp

    def letter_reminder_make(self, pid: str, lid: str, made: date, ask: dict) -> dict:
        """Make the reminder: written, kept, linked as the declaration by the index (letter_keep, letter_link) -- never sent. The
        open rent must still be what the page showed (ask["open"]): a payment read meanwhile makes no letter ("reminder.changed").
        LookupError / ValueError: nothing made."""
        with LETTERS_LOCK:
            pdf, fig, im, lz, area, comp = self.letter_reminder_pdf(pid, lid, made, ask, False)
            shown = ask.get("open")
            if isinstance(shown, bool) or not isinstance(shown, (int, float)) or not 0 <= shown < 1e12 or \
                    not abs(shown - fig["open"]) < 0.005:
                raise ValueError("reminder.changed")
            bl = Belege(self.store, self.config)
            err = bl.ensure_folder()
            if err:
                raise OSError(err)
            what = letters.stage(fig["level"])
            entry = dict(self._reminder_entry(pid, lid, im, lz, made, fig), interest=fig["interest"], costs=fig["costs"], flat=fig["flat"],
                         total=fig["total"], as_of=fig["as_of"], company=comp["name"],
                         **({"base_rates": {s: float(r) for s, r in fig["base_rates"].items()}} if fig["base_rates"] else {}))
            entry = self.letter_keep(bl.folder, area, comp, made, "%s %s" % (what if fig["level"] < 2 else "Mahnung %d" % fig["level"], made.isoformat()), pdf, entry)
        entry = self.letter_link(pid, entry["file"], entry, tr("rr_doc_titel_s") % (what, made.strftime("%d.%m.%Y")), tr("rr_doc_art"))
        if self.ledger is not None:
            self.request_rebuild("rent reminder")            # (the line under Offen says so)
        log.info("Letter made: rent reminder (level %d) of property %s, lease %s", fig["level"], pid, lid)
        return entry

    @staticmethod
    def _reminder_entry(pid: str, lid: str, im: dict, lz: dict, made: date, fig: dict) -> dict:
        return {"number": "", "kind": "rent_reminder", "id": "r" + secrets.token_hex(6), "area": str(im.get("area") or ""), "property": pid, "lease": lid,
                "tenant": lz["tenant"], "date": made.isoformat(), "file": "", "sha": "", "level": fig["level"], "until": fig["until"], "open": fig["open"],
                "months": [{"month": m["month"], "open": m["open"]} for m in fig["months"]]}

    def letter_reminder_told(self, pid: str, lid: str, made: date) -> dict:
        """The months due now noted as reminded without a letter from Kontor (by phone, on paper): kept in the register, no file --
        the stage goes on and waits as after a letter. LookupError / ValueError ("reminder.none": nothing due)."""
        with LETTERS_LOCK:
            im, lz, _area, comp = self.letter_parts(pid, lid)
            st = self.reminders_now(pid).get(lid)
            if st is None or st["state"] != "due":
                raise ValueError("reminder.none")
            fig = {"level": st["level"], "until": st["until"], "open": st["open"], "months": [m for m in st["months"] if m["state"] == "due"]}
            entry = dict(self._reminder_entry(pid, lid, im, lz, made, fig), by_hand=True, company=comp["name"])
            self.store.update("letters.json", lambda cur: cur.setdefault("issued", []).append(entry), {})
        if self.ledger is not None:
            self.request_rebuild("rent reminder")
        log.info("Rent reminder noted as told: property %s, lease %s", pid, lid)
        return entry

    def letter_reminder_undo(self, pid: str, lid: str, which: str, made: date) -> dict:
        """A reminder of the lease taken back (never sent): it stays in the register, marked, and counts no more -- its file and
        its link stay. ValueError("reminder.undo") where it is none, or a later one names one of its months (that one says so)."""
        with LETTERS_LOCK:
            mine = arrears.told(self.letters_issued(), pid, lid)
            at = next((k for k, x in enumerate(mine) if which and x.get("id") == which), None)
            if at is None or any(set(arrears.covered(x)) & set(arrears.covered(mine[at])) for x in mine[at + 1:]):
                raise ValueError("reminder.undo")

            def mark(cur: dict) -> None:
                for x in cur.get("issued") or []:
                    if isinstance(x, dict) and x.get("kind") == "rent_reminder" and x.get("id") == which:
                        x["void"] = made.isoformat()
            self.store.update("letters.json", mark, {})
        if self.ledger is not None:
            self.request_rebuild("rent reminder")
        log.info("Rent reminder taken back: property %s, lease %s", pid, lid)
        return dict(mine[at], void=made.isoformat())

    # -- the monthly and yearly report of an area as a PDF (area_report.py: its figures, area_report_pdf.py: the paper) ------
    def area_report_periods(self) -> Dict[str, dict]:
        """The periods each area can be reported on, newest first: area id -> {"month": [...], "year": [...]} -- closed ones only."""
        raw = self.store.load_shared("dataset.json", None)
        areas = raw.get("areas") if isinstance(raw, dict) else None
        return {str(bid): area_report.periods([ds]) for bid, ds in (areas or {}).items()}

    def area_report_figures(self, ids: Any, period: Any, sections: List[str]) -> List[Tuple[dict, str, Any, dict]]:
        """What the report of each of these areas says about the period: [(figures, color, logo, area)], in the order asked for
        -- from the dataset as the pages show it. LookupError: no such area; ValueError: "areas" (none), or "period" with the
        area's name (no closed month of it in its data)."""
        if not isinstance(ids, list) or not ids or not all(isinstance(x, str) for x in ids):
            raise ValueError("areas")
        if not isinstance(period, str):
            raise ValueError("period")
        area_report.kind_of(period)                              # (ValueError "period")
        ds, today = self.dataset(), date.today()
        data = {str(k): v for k, v in (ds.get("areas") or {}).items()}
        ids = list(dict.fromkeys(ids))
        if any(x not in data for x in ids):
            raise LookupError("area")
        conf = {str(b.get("id")): b for b in self.config.get("areas") or [] if isinstance(b, dict)}
        invs = [x for x in ds.get("investments") or [] if isinstance(x, dict)]
        rent, since, fetched = ds.get("leases") or {}, "%04d-01" % (today.year - 1), self.abruf()
        rem, dates = (reminders_of(self), deadlines_of(self)) if "due" in sections else ({}, {})
        out = []
        for bid in ids:
            a = data[bid]
            props = {str(x.get("property")): str(x.get("name") or "") for x in invs if x.get("kind") == "property" and str(x.get("area")) == bid}
            todo = area_report.due(bid, a, today, rem, ds.get("charges_due"), rent, props, reminders.on(self.config, "cash"),
                                   dates.get("items"), any(g.get("failed") for g in dates.get("gaps") or [])) if "due" in sections else []
            ls, frm = rent, since
            if props and "properties" in sections and period < since[:len(period)] and self.ledger is not None:      # (before the months the pages reckon: reckoned here)
                frm = max("%04d-01" % (int(period[:4]) - 1), (a.get("months") or [since])[0])
                ls = lease_status(self.ledger, self.config, bereiche_for(self.ledger, self.config), today,
                                       price_index.known(self.price_state()), self.letters_issued(), frm)
            try:
                fig = area_report.figures(a, period, invs, ls, frm, todo, fetched)
            except ValueError as e:
                raise ValueError(str(e), str((a.get("area") or {}).get("name") or (conf.get(bid) or {}).get("name") or ""))
            comp = letters.company((conf.get(bid) or {}).get("letterhead"))
            logo = self.letter_logo(comp["logo"]) if comp["logo"] and not self.DEMO else None
            out.append((fig, comp["color"], logo, dict(conf.get(bid) or {}, id=bid, name=fig["area"]["name"])))
        return out

    def area_report_pdf(self, ids: Any, period: Any, sections: Any, made: date) -> bytes:
        """The reports of these areas one after the other in one PDF, to look at: nothing written or kept."""
        sections = area_report_pdf.chosen(sections)
        reps = self.area_report_figures(ids, period, sections)
        return area_report_pdf.build([r[:3] for r in reps], sections, made, self.letter_look({"logo": ""})[0])

    def area_report_make(self, ids: Any, period: Any, sections: Any, made: date) -> List[dict]:
        """Make the report of each of these areas: a PDF of its own written into the receipts folder
        (Export/Dokumente/<area>/<year>, never over a file) and kept in the register (letters.json, no number) -- all of them or
        none. LookupError / ValueError (area_report_figures, area_report_pdf.chosen), OSError: nothing made."""
        sections = area_report_pdf.chosen(sections)
        reps = self.area_report_figures(ids, period, sections)
        fonts = self.letter_look({"logo": ""})[0]
        pdfs = [area_report_pdf.build([r[:3]], sections, made, fonts) for r in reps]
        with LETTERS_LOCK:
            bl = Belege(self.store, self.config)
            err = bl.ensure_folder()
            if err:
                raise OSError(err)
            entries, files = [], []
            try:
                for (fig, _, _, area), pdf in zip(reps, pdfs):
                    word = "Monatsbericht" if fig["kind"] == "month" else "Jahresbericht"
                    fd, full = new_document(bl.folder, area["name"], made, "%s %s %s" % (word, period, clean_name(area["name"], 60)))
                    files.append(full)
                    with os.fdopen(fd, "wb") as f:
                        f.write(pdf)
                    entries.append({"number": "", "kind": "area_report", "area": area["id"], "period": period, "sections": sections,
                                    "date": made.isoformat(), "file": full, "sha": doc_links.digest(pdf)})
                self.store.update("letters.json", lambda cur: cur.setdefault("issued", []).extend(entries), {})
            except BaseException:
                for full in files:
                    _remove_quietly(full)                        # (kept in the register or not made at all)
                raise
        log.info("Report made: %d area(s), %s", len(entries), period)
        return entries

    def area_report_file(self, e: dict) -> Optional[Tuple[str, bytes]]:
        """A report made (its entry in the register), to hand out: (its file's name, the file) -- only from where doc_links
        allows, and only while the file is still the one written then (another one of its name, one changed: None)."""
        full = doc_links.file_ok(e.get("file"), self.store.data_dir) if e.get("kind") == "area_report" and e.get("sha") else None
        data = doc_links.read(full) if full else None
        return (os.path.basename(str(e["file"])), data) if data is not None and doc_links.digest(data) == e["sha"] else None

    def area_reports_made(self) -> List[dict]:
        """The reports made so far, the newest first (the last AREA_REPORTS_SHOWN): area, period, day, whether its file is still
        there as written (one of iCloud Drive not on this Mac: there -- not loaded only to be listed, compared when it is looked
        at) -- never a path."""
        def there(x: dict) -> bool:
            full = doc_links.file_ok(x.get("file"), self.store.data_dir)
            return bool(full) and (doc_links.dataless(full) or self.area_report_file(x) is not None)
        made = [x for x in self.letters_issued() if x.get("kind") == "area_report"]
        return [{"area": x.get("area"), "period": x.get("period"), "date": x.get("date"), "sections": x.get("sections"), "sha": x.get("sha"),
                 "name": os.path.basename(str(x.get("file") or "")), "there": there(x)}
                for x in made[:-AREA_REPORTS_SHOWN - 1:-1]]

    def letter_make(self, pid: str, lid: str, month: str, why: str, made: date) -> dict:
        """Make the Dauermietrechnung of the lease from month on: the next number of its company's series (never one given
        before), the PDF written into the receipts folder (Export/Dokumente/<area>/<year>, never over a file), kept in the register
        and linked to the property as a document. Replaces the lease's last one. LookupError / ValueError: nothing made."""
        im, lz, area, comp = self.letter_parts(pid, lid)
        if letters.missing(comp):
            raise ValueError("company")
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month or ""):
            raise ValueError("month")
        with LETTERS_LOCK:
            issued = self.letters_issued()
            mine = [x for x in issued if x.get("lease") == lid and x.get("property") == pid and x.get("kind") == "rent_invoice"]
            last = mine[-1] if mine else None
            why = (why or letters.reason(lz, month)) if last else ""          # (none typed: the reason Kontor sees)
            bl = Belege(self.store, self.config)
            err = bl.ensure_folder()
            if err:
                raise OSError(err)
            no = letters.next_number(comp["prefix"], made.year, self.letter_numbers(bl.folder))
            replaces = {"number": last.get("number"), "date": last.get("date"), "reason": why} if last else None
            fonts, logo = self.letter_look(comp)
            pdf = letters.rent_invoice(comp, lz, im, month, no, made, replaces, fonts, logo)
            amounts = letters.invoice_lines(lz, month)
            safe = clean_name
            folder = os.path.join(bl.folder, *LETTERS_DIR, safe(area.get("name") or comp["name"], 60), str(made.year))
            os.makedirs(folder, exist_ok=True)
            full = os.path.join(folder, "%s Dauerrechnung %s.pdf" % (safe(no, 40), safe(lz["tenant"], 60)))
            fd = os.open(full, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)      # (never over a file; yours alone from the start)
            entry = {"number": no, "kind": "rent_invoice", "area": str(im.get("area") or ""), "property": pid, "lease": lid,
                     "tenant": lz["tenant"], "month": month, "date": made.isoformat(), "file": full, "sha": doc_links.digest(pdf),
                     "net": amounts["net"], "vat": amounts["vat"], "gross": amounts["gross"], "rate": amounts["rate"],
                     "replaces": (last or {}).get("number") or "", "reason": why, "company": comp["name"], "e_invoice": letters.e_invoice(comp, lz) == []}
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(pdf)
                self.store.update("letters.json", lambda cur: cur.setdefault("issued", []).append(entry), {})
            except BaseException:
                _remove_quietly(full)                            # (no number given without its record: the file made just now goes)
                raise
        entry = self.letter_link(pid, full, entry, tr("ls_doc_titel_s") % no, tr("ls_doc_art"))
        log.info("Letter made: Dauerrechnung of property %s, lease %s", pid, lid)
        return entry

    def letter_link(self, pid: str, full: str, entry: dict, title: str, kind: str) -> dict:
        """A letter just made linked to its property as a document (its number, where it has one) -- made and kept: a link that
        fails says so (linked: False), the letter stands."""
        doc = {"title": title, "path": full, "kind": kind, "added": datetime.now().strftime("%Y-%m-%d %H:%M"), "sha": entry["sha"]}
        if entry["number"]:
            doc["number"] = entry["number"]
        try:
            doc.update(doc_links.identity(full))
        except OSError:
            pass
        try:
            with RULES_LOCK:
                cfg = copy.deepcopy(self.config)
                owner = next((x for x in cfg.get("real_estate") or [] if isinstance(x, dict) and str(x.get("id")) == pid), None)
                if owner is not None:
                    taken = {str(x.get("id")) for x in owner.get("documents") or [] if isinstance(x, dict)}
                    n = int(datetime.now().timestamp() * 1000 % 10 ** 9)
                    while "d%d" % n in taken:
                        n += 1
                    owner.setdefault("documents", []).append(dict({"id": "d%d" % n}, **doc))
                    self.save_config(cfg)
        except Exception as e:
            log.warning("Letter made, but not linked to property %s (%s)", pid, type(e).__name__)
            entry = dict(entry, linked=False)
        return entry

    def deadlines(self) -> dict:
        """Fristen & Termine as its page reads them (deadlines_of) -- for the assistant."""
        return deadlines_of(self)

    def charges_due(self) -> Dict[str, List[dict]]:
        """Each property's service charge statements due now (service_charges.due_list): for Offen and its tab."""
        made = [x for x in self.letters_issued() if x.get("kind") == "statement"]
        out: Dict[str, List[dict]] = {}
        for im in self.config.get("real_estate") or []:
            if isinstance(im, dict) and im.get("leases"):
                pid = str(im.get("id"))
                got = service_charges.due_list(im, [x for x in made if x.get("property") == pid], date.today())
                if got:
                    out[pid] = got
        return out

    def statement_parts(self, pid: str, lid: str, period: str) -> Tuple[dict, dict, dict, Dict[str, str], dict, dict]:
        """(property, lease, area, company, statement, the lease's part of it) of a statement to make or preview -- LookupError /
        ValueError (its text's key) where it cannot be made: not yet ended, a category not yet confirmed, a value missing,
        the advances paid not known, the company's details incomplete."""
        im, lz, area, comp = self.letter_parts(pid, lid)
        if letters.missing(comp):
            raise ValueError("company")
        st = property_charges(self, pid, period)
        row = next((x for x in (st or {}).get("leases") or [] if x["id"] == lid), None)
        if st is None or row is None or st["period"] != period:
            raise LookupError("lease")
        if not st["ended"]:
            raise ValueError("sc_err_running")
        if st["blocked"]:
            raise ValueError("sc_err_blocked")
        if st["over"]:
            raise ValueError("sc_err_over")
        if row["missing"]:
            raise ValueError("sc_err_missing")
        if row["prepaid"] is None:
            raise ValueError("sc_err_prepaid")
        return im, lz, area, comp, st, row

    def statement_before(self, pid: str, lid: str, period: str) -> Optional[dict]:
        """The last statement made of a lease for the same period, {"number", "date"} -- a new one replaces it and says so."""
        last = next((x for x in reversed(self.letters_issued()) if x.get("kind") == "statement" and x.get("property") == pid and x.get("lease") == lid
                     and x.get("period") == period and x.get("number")), None)
        return {"number": str(last["number"]), "date": last.get("date")} if last else None

    def statement_make(self, pid: str, lid: str, period: str, made: date) -> dict:
        """Make the service charge statement of a lease for a period: the next number of its company's series, the PDF written
        into the receipts folder (Export/Dokumente/<area>/<year>, never over a file), kept in the register and linked to the
        property. LookupError / ValueError: nothing made."""
        im, lz, area, comp, st, row = self.statement_parts(pid, lid, period)
        with LETTERS_LOCK:
            bl = Belege(self.store, self.config)
            err = bl.ensure_folder()
            if err:
                raise OSError(err)
            no = letters.next_number(comp["prefix"], made.year, self.letter_numbers(bl.folder))
            fonts, logo = self.letter_look(comp)
            old = self.statement_before(pid, lid, period)
            pdf = letters.charges_statement(comp, lz, im, st, row, no, made, fonts, logo, old)
            safe = clean_name
            folder = os.path.join(bl.folder, *LETTERS_DIR, safe(area.get("name") or comp["name"], 60), str(made.year))
            os.makedirs(folder, exist_ok=True)
            full = os.path.join(folder, "%s Nebenkostenabrechnung %s %s.pdf" % (safe(no, 40), safe(st["from"][:4] if st["start"] == 1 else st["from"], 10),
                                                                               safe(lz["tenant"], 60)))
            fd = os.open(full, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)      # (never over a file; yours alone from the start)
            entry = {"number": no, "kind": "statement", "area": str(im.get("area") or ""), "property": pid, "lease": lid,
                     "tenant": lz["tenant"], "period": period, "date": made.isoformat(), "file": full, "sha": doc_links.digest(pdf),
                     "costs": row["costs"], "vat": row["vat"], "total": row["total"], "prepaid": row["prepaid"], "balance": row["balance"],
                     "rate": row["rate"], "company": comp["name"], "e_invoice": letters.statement_e_invoice(comp, lz, row) == [],
                     **({"replaces": old["number"]} if old else {})}
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(pdf)
                self.store.update("letters.json", lambda cur: cur.setdefault("issued", []).append(entry), {})
            except BaseException:
                _remove_quietly(full)
                raise
        entry = self.letter_link(pid, full, entry, tr("sc_doc_titel_s") % no, tr("sc_doc_art"))
        log.info("Letter made: service charge statement of property %s, lease %s", pid, lid)
        return entry

    def bericht_status(self) -> dict:
        with self.rebuild_cv:
            laeuft = self.rebuild_running or self.rebuild_pending
            return {"running": laeuft, **self.bericht, "progress": self.bericht_fortschritt if laeuft else None}

    def moneymoney_gesperrt(self, max_age: float = 45.0) -> Optional[bool]:
        """Ist MoneyMoney gesperrt? Kurzer Lesezugriff auf die Kontenliste, hoechstens alle max_age Sekunden; None = laeuft nicht."""
        if not is_running():
            return None
        ts, val = self.mm_probe
        if time.time() - ts < max_age:
            return val
        try:
            b = self.bridge_factory(True); b.quiet = True          # a quick check: no lines in the log
            b.export_accounts()
            val = False
        except MoneyMoneyError as e:
            val = "gesperrt" in str(e).lower() or "locked" in str(e).lower() or None
        except Exception:  # pragma: no cover
            val = None
        self.mm_probe = (time.time(), val)
        return val

    # -- Zugriff von anderen Geraeten (iPhone ueber Tailscale) --------------
    def remote_readonly(self) -> bool:
        """The old switch for all devices ("Änderungen vom iPhone", default: only look) -- it holds only until it was carried
        over into each device's tick (adopt_device_rights); then it is gone from the settings."""
        return bool((self.config.get("ui") or {}).get("remote_read_only", True))

    def adopt_device_rights(self) -> None:
        """Once after the update to rights per device (devices.adopt, at each sign-in until done): with the old switch at "Nur
        ansehen" every device's tick goes off -- nothing widens --, then the switch is dropped from the settings. Not now (the
        list does not read or cannot be saved): the old switch keeps holding (remote_changes)."""
        if self.DEMO or not self.store.is_open or self.devices is None:
            return
        try:
            done = self.devices.adopt(self.remote_readonly())
            with RULES_LOCK:                             # (settings a page saves meanwhile: read, changed and saved in one go)
                if done and "remote_read_only" in (self.config.get("ui") or {}):
                    cfg = copy.deepcopy(self.config)
                    cfg["ui"].pop("remote_read_only", None)
                    self.save_config(cfg)
        except (devices_mod.NotWritable, StoreError, OSError) as e:
            log.warning("Rights of the devices not carried over yet (%s) -- the old switch holds", type(e).__name__)

    def passkey_site(self) -> Optional[Tuple[str, str]]:
        """(rpId, origin) for passkeys: the Mac's name in the Tailscale network and Kontor's https address there -- only while
        the access from other devices runs with its certificate (a passkey needs https and a name). None otherwise."""
        ui = self.config.get("ui") or {}
        if not (ui.get("tls_cert") and ui.get("tls_key")) or (ui.get("bind") or "127.0.0.1") == "127.0.0.1":
            return None
        host = os.path.basename(str(ui["tls_cert"]))[:-4].lower()
        if not webauthn.RP_ID.fullmatch(host):
            return None
        return host, webauthn.origin_of(host, int(ui.get("port") or 8765))

    def exposure(self) -> dict:
        """The last look at Tailscale (tls_cert.exposure) -- never waits: {"serve": "pending" (not looked yet since the start),
        "off" (no Tailscale running on this Mac), "none", "serve", "funnel" or "unknown" (never got an answer), "lock", "at",
        "failed" (looks in a row without an answer)}."""
        return self.__dict__.get("_exposure") or {"serve": "pending", "lock": None, "at": 0.0, "failed": 0}

    def exposure_tick(self, fresh: bool = False) -> None:
        """Looks at Tailscale anew in the background: at the start (serve), then when the last look is older than
        EXPOSURE_SECONDS -- after a look without an answer sooner (EXPOSURE_RETRY, a few times). fresh: now."""
        if self.DEMO:
            return
        with EXPOSURE_CV:
            cur = self.exposure()
            since = time.time() - self.__dict__.setdefault("_exposure_start", time.time())
            if cur.get("serve") == "pending" and since >= EXPOSURE_FIRST:
                # no answer in time since the start: "unknown" (locks nothing; the looks go on, an answer replaces it -- found
                # passed on, every session at this Mac ends). Signing in never waits for Tailscale's timeouts.
                log.error("Tailscale gave no answer within %d s of the start -- whether it passes Kontor's port on is not known", EXPOSURE_FIRST)
                cur = self.__dict__["_exposure"] = dict(cur, serve="unknown", at=cur.get("at", 0.0))
                EXPOSURE_CV.notify_all()
            failed = int(cur.get("failed") or 0)
            young = since < EXPOSURE_YOUNG     # (Tailscale may start after Kontor)
            wait = EXPOSURE_RETRY if 0 < failed < EXPOSURE_TRIES or cur.get("serve") == "pending" or young else EXPOSURE_SECONDS
            if self.__dict__.get("_exposure_running") or (not fresh and time.time() - cur.get("at", 0.0) < wait):
                return
            self.__dict__["_exposure_running"] = True
        threading.Thread(target=self._exposure_run, name="kontor-exposure", daemon=True).start()

    def _exposure_run(self) -> None:
        import tls_cert
        got = None
        try:
            got = tls_cert.exposure(int((self.config.get("ui") or {}).get("port") or 8765), self.own_names())
        except Exception as e:  # pragma: no cover - a look without an answer
            log.warning("Tailscale not checked (%s)", type(e).__name__)
        finally:
            self._exposure_set(got, running=False)

    def own_names(self) -> List[str]:
        """This Mac's names and addresses beyond 127.0.0.1 (for tls_cert.exposure): its address and name in the Tailscale
        network (the address Kontor listens on, its certificate, Tailscale's last state) and its host name."""
        ui = self.config.get("ui") or {}
        ts = self._ts_cache[1] if isinstance(getattr(self, "_ts_cache", None), tuple) and isinstance(self._ts_cache[1], dict) else {}
        node = os.uname().nodename.lower()
        names = [str(ui.get("bind") or ""), os.path.basename(str(ui.get("tls_cert") or ""))[:-4], str(ts.get("name") or ""), str(ts.get("ip") or ""),
                 node, node.split(".")[0] + ".local"]
        return [n for n in names if n]

    def _exposure_set(self, got: Optional[dict], running: Optional[bool] = None) -> dict:
        """A look at Tailscale taken in: an answer replaces what was known; a look without one (Tailscale runs, but did not
        answer) never does -- the last known state holds (passed on stays passed on); never known since the start: "unknown"
        once EXPOSURE_TRIES looks in a row went without an answer (it locks nothing -- nobody is locked out). Found
        passed on (it was not before): every session signed in at this Mac's own address ends -- it may have come from elsewhere."""
        serve = (got or {}).get("serve")
        with EXPOSURE_CV:
            prev = self.exposure()
            if serve in ("off", "none", "serve", "funnel"):
                new = {"serve": serve, "lock": got.get("lock"), "at": time.time(), "failed": 0}
            else:
                failed = int(prev.get("failed") or 0) + 1
                keep = prev.get("serve")
                if keep == "pending" and failed >= EXPOSURE_TRIES:
                    keep = "unknown"
                lock = (got or {}).get("lock")
                new = dict(prev, serve=keep, failed=failed, at=time.time(), lock=lock if lock is not None else prev.get("lock"))
            self.__dict__["_exposure"] = new
            if running is not None:
                self.__dict__["_exposure_running"] = running
            EXPOSURE_CV.notify_all()
        was, now = prev.get("serve") in ("serve", "funnel"), new["serve"] in ("serve", "funnel")
        if now and not was:
            log.error("Tailscale passes Kontor's port on (%s) -- sign-in and what stays at the Mac are refused from this Mac until it is off", new["serve"])
            self.end_mac_sessions()
        elif new["serve"] == "unknown" and prev.get("serve") == "pending":
            log.error("Tailscale gave no answer to %d looks -- whether it passes Kontor's port on is not known", new["failed"])
        return new

    def end_mac_sessions(self) -> int:
        """Every session signed in at this Mac's own address (127.0.0.1) ends -- also the demo's -- and a Touch ID window still
        open opens nothing: with "tailscale serve"/Funnel any of them may have come from elsewhere."""
        n = self.sessions.drop_loopback()
        d = self._demo_box.current()[0] if self._demo_box is not None else None        # (none started: none made for it)
        if d is not None:
            n += d.sessions.drop_loopback()
        self.touchid_cancel()
        if n:
            log.warning("%d session(s) signed in at this Mac ended -- sign in again once Tailscale passes nothing on", n)
        return n

    def exposure_block(self, wait: float = 0.0) -> Optional[str]:
        """Why sign-in and what stays at the Mac are refused from this Mac's address right now: "exposed" (serve/Funnel passes
        Kontor's port on), else None. Right after a start (not looked yet) it waits for the first look up to wait seconds, at most
        until EXPOSURE_WAIT seconds after the start, then lets it go (Kontor must work without Tailscale; a sign-in needs the
        password or Touch ID anyway, and a look that finds the port passed on ends every session at this Mac at once)."""
        self.exposure_tick()
        # counted from the start, not from each request: the first look began with the service -- a page that comes back after
        # an update finds its sign-in, Touch ID and the look at the session at once, not each 2 s later
        wait = min(wait, self.__dict__.get("_exposure_start", time.time()) + EXPOSURE_WAIT - time.time())
        if wait > 0 and self.exposure().get("serve") == "pending":
            until = time.time() + wait
            with EXPOSURE_CV:
                while self.exposure().get("serve") == "pending" and time.time() < until:
                    EXPOSURE_CV.wait(max(0.01, until - time.time()))
        serve = self.exposure().get("serve")
        return "exposed" if serve in ("serve", "funnel") else None

    def exposed(self) -> bool:
        """"tailscale serve" or Funnel passes Kontor's port on (the red note under Zugang)."""
        self.exposure_tick()
        return self.exposure().get("serve") in ("serve", "funnel")

    def remote_acl(self, fresh: bool = False) -> dict:
        """What Tailscale lets in on this Mac, Tailnet Lock and serve/Funnel -- one look at a time, kept 30 s (fresh: anew)."""
        import tls_cert
        with ACL_LOCK:
            hit = self.__dict__.get("_acl")
            if hit and not fresh and time.time() - hit[0] < 30:
                return dict(hit[1], exposure=self.exposure())
            port = int((self.config.get("ui") or {}).get("port") or 8765)
            got = dict(tls_cert.access_check(port))
            seen = self._exposure_set(tls_cert.exposure(port, self.own_names()))
            self.__dict__["_acl"] = (time.time(), got)
            return dict(got, exposure=seen)

    def passkey_only(self) -> bool:
        """Sign-in from other devices only with an added iPhone's passkey (while the data are open) -- devices.py."""
        return bool(self.devices is not None and self.store.is_open and self.devices.passkey_only())

    def remote_changes(self) -> bool:
        """Whether an added iPhone's own tick decides about its changes (each with Face ID): so once the old switch for all
        devices was carried over (adopt_device_rights) or while no device is added -- before, the old switch still holds."""
        devs = self.devices
        return not self.remote_readonly() or (devs is not None and self.store.is_open and devs.per_device())

    def devices_changing(self) -> int:
        """How many added iPhones may change things now (each change with Face ID) -- for Einstellungen -> Zugang."""
        if self.devices is None or not self.remote_changes():
            return 0
        return sum(1 for d in self.devices.all() if d.get("changes") is True)

    def offline_copy(self) -> bool:
        """Darf das iPhone die zuletzt geladenen Daten fuer die Offline-Ansicht behalten?"""
        return bool((self.config.get("ui") or {}).get("offline_copy", True))

    def tailscale(self, fresh: bool = False) -> dict:
        """Tailscale state (tls_cert.status). Older than 30 s: answer with the last state and refresh in the background, so a
        page never waits for Tailscale; fresh=True (or nothing known yet) asks right away."""
        import tls_cert
        t0, st = self._ts_cache
        if fresh or not t0:
            st = tls_cert.status()
            self._ts_cache = (time.time(), st)
        elif time.time() - t0 > 30 and not getattr(self, "_ts_refreshing", False):
            self._ts_refreshing = True

            def refresh():
                try:
                    self._ts_cache = (time.time(), tls_cert.status())
                finally:
                    self._ts_refreshing = False
            threading.Thread(target=refresh, daemon=True).start()
        return st

    def remote_info(self) -> dict:
        ui = self.config.get("ui") or {}
        bind = (ui.get("bind") or "127.0.0.1").strip()
        port = int(ui.get("port") or 8765)
        ts = self.tailscale()
        tls = bool(ui.get("tls_cert") and ui.get("tls_key"))
        exp = None
        if tls:
            import tls_cert
            e = tls_cert.cert_expiry(ui["tls_cert"])
            exp = e.date().isoformat() if e else None
        host = (os.path.basename(ui.get("tls_cert") or "")[:-4] if tls else "") or bind
        return {"active": bind != "127.0.0.1", "address": bind, "port": port, "tls": tls, "valid_until": exp,
                "url": ("https://%s:%d/" % (host, port)) if tls else ("http://%s:%d/" % (bind, port)) if bind != "127.0.0.1" else None,
                "listening": bool(self.remote_listening), "error": self.remote_error,
                "read_only": not self.devices_changing(), "changing": self.devices_changing(), "offline_copy": self.offline_copy(), "tailscale": ts,
                "passkeys": self.passkey_site() is not None, "passkey_only": self.passkey_only(),
                "devices": len(self.devices.all()) if self.devices is not None else 0}

    def request_restart(self, why: str = "new access settings") -> None:
        """Dienst neu starten (neue Adresse/Zertifikat, ein anderes Python), kurz nachdem die Antwort raus ist. Nur im echten Dienst."""
        if self.restart_allowed:
            log.info("Restarting service for %s", why)
            threading.Timer(1.5, restart_process, (self,)).start()      # (with the app: the assistant's model ends with it)

    def quit_soon(self) -> Optional[str]:
        """Kontor beenden (Einstellungen -> Allgemein, only at the Mac): the mark first (standby.MARK -- the next start of the
        service, also after a restart of the Mac, waits as standby.py until Kontor is opened), the schedule starts nothing
        more, and the service ends as soon as nothing is half done (_quit_when_idle). None, or why it does not quit: not the
        service itself (tests, the command line), the mark not written (then nothing changes)."""
        if not self.restart_allowed:
            return tr("s_beenden_kein_dienst")
        if self.quitting:
            return None
        try:
            standby.mark(self.data_dir)
        except OSError as e:
            log.error("Quit: the mark %s not written (%s) -- Kontor runs on", standby.MARK, e)
            return tr("s_beenden_fehler") % e
        self.quitting = True
        self.stop.set()                                  # the schedule: no sync, no rule, no look for updates any more
        log.info("Quit asked for -- the service ends once nothing is half done")
        threading.Thread(target=self._quit_when_idle, name="kontor-quit", daemon=True).start()
        return None

    def quit_busy(self) -> bool:
        """Something that must not be cut off: a sync, the report being built, Kontor's account balances read from
        MoneyMoney's database (its helper is removed at the end)."""
        return bool(self.running or self.bericht_status().get("running") or mm_history.AKTIV.is_set())

    def _quit_when_idle(self) -> None:
        """As a restart for a new version (restart_if_code_changed): nothing half done, categories not being entered in
        MoneyMoney, nothing being written in the background -- then Kontor's own app quits (it would only show the page that
        starts Kontor again) and the service starts anew, as the page that waits (kontor.py start: the mark). From the moment
        it is free to the end, the service is taken as busy itself (_quit_claim): no sync, rule run or booking by hand begins
        while the app quits; what began beside it (the report, balances read from MoneyMoney's database) is waited for."""
        time.sleep(QUIT_PAUSE)                           # the answer first
        app_quit = False
        while True:
            if self._quit_claim():
                try:
                    if not app_quit and sys.platform == "darwin" and not self.DEMO:
                        mac_app.quit_app()
                    app_quit = True
                    if not (self.bericht_status().get("running") or mm_history.AKTIV.is_set()):
                        log.info("Quit: the service ends -- Kontor waits at 127.0.0.1 until it is opened")
                        restart_process(self)
                        return                           # (reached only where the process is not replaced: tests)
                finally:
                    self._quit_release()
            time.sleep(1)

    def _quit_claim(self) -> bool:
        """The service free (quit_busy, categorize.LOCK, _writing) and taken as running from now on (under self.lock, where
        a sync, a rule run or a booking by hand looks before it begins): True; else nothing held."""
        if self.bericht_status().get("running") or mm_history.AKTIV.is_set():
            return False
        with self.lock:
            if self.running:
                return False
            self.running = True
        if categorize.LOCK.acquire(blocking=False):
            if self._writing.acquire(blocking=False):
                return True
            categorize.LOCK.release()
        with self.lock:
            self.running = False
        return False

    def _quit_release(self) -> None:
        self._writing.release()
        categorize.LOCK.release()
        with self.lock:
            self.running = False

    # -- Kontor's own Python (pyruntime.py; which one serves is decided at the start: pyboot.py) ------------------------------------
    @property
    def python(self) -> "pyruntime.Runtime":
        rt = getattr(self, "_python", None)
        if rt is None:
            rt = self._python = pyruntime.Runtime(self.program_dir)
            rt.on_switch = lambda: self.request_restart("another Python")
        return rt

    def python_hint(self) -> str:
        """What there is to do about Python, for the overview: "failed" (the own one did not start), "newer" (Kontor names a
        newer build than the one loaded), "old" (the Mac's own gets no security fixes and you have not said to keep it) -- or ""."""
        try:
            st = self.python.status()
        except Exception:  # pragma: no cover - a note only
            return ""
        if st["failed"]:
            return "failed"
        if st["newer"]:
            return "newer"
        return "old" if st["supported"] and st["running"]["ended"] and not st["use"] else ""

    def harden_python(self) -> None:
        """After the start, in the background: Kontor's own Python hardened (anew) when that is due -- a new version of Kontor
        tries it with its own self test (pyruntime.Runtime.harden_now). The service runs in the build's own program meanwhile
        (or in an earlier twin): once the twin is there and this process is not it, Kontor starts anew in it as soon as nothing
        is half done (restart_if_code_changed) -- once: should the twin not start, the starter goes back by itself."""
        if not harden.mac() or self.DEMO:
            return
        try:
            out = self.python.harden_now()
            if out and out.get("ok") and self.python.restart_hardened():
                self.hard_restart = True
        except Exception as e:                           # (whatever it is: Kontor runs on as it is)
            log.warning("Python: not hardened (%s)", str(e)[:300])

    def hardened(self) -> list:
        """Einstellungen -> Updates: Kontor's programs on the Mac and whether each runs with Apple's Hardened Runtime
        (harden.py) -- what its signature says, and if not, why. Empty where there is no Mac."""
        if not harden.mac():
            return []
        rows = [self.python.hard_row()]
        try:
            rows.append(self.assistant.ai.hard_row())
        except Exception:                                # (the assistant not there: nothing of it)
            rows.append(harden.row("llama", "", None, False))
        notes = harden.notes(self.program_dir)
        rows.append(harden.row("app", mac_app.APP, notes.get("app"), mac_app.ready()))
        rows.append(harden.row("touchid", auth.TOUCHID_APP, notes.get("touchid"), auth.touchid_available()))
        rows.append(harden.row("history", "", notes.get("history"), True))
        rows.append(harden.row("receipts", receipt_text.HELPER_BIN, notes.get("receipts"), os.path.isfile(receipt_text.HELPER_BIN)))
        return rows

    def components(self) -> list:
        """Everything foreign Kontor uses, for Einstellungen -> Updates (components.py): the Python it runs in, llama.cpp and
        the models on this Mac, what macOS brings along. Without the assistant (not there, the data locked): the rest."""
        try:
            a = self.assistant
            ai, sandbox = a.ai, a.settings()["sandbox"]
        except Exception:
            ai, sandbox = None, "strict"
        return components.listing(self.python.status(), ai, sandbox, self.program_dir)

    def remote_retry(self) -> None:
        bind = ((self.config.get("ui") or {}).get("bind") or "127.0.0.1").strip()
        if bind != "127.0.0.1" and not self.remote_listening and self._handler is not None and time.time() - self.remote_tried >= 60:
            self.start_remote()

    def start_remote(self) -> None:
        """Zweiten Zugang auf der eingestellten Tailscale-Adresse oeffnen (mit TLS, wenn ein Zertifikat eingetragen ist).
        Klappt das nicht (Tailscale noch nicht verbunden), versucht es der Zeitplaner jede Minute erneut. A certificate that is
        set but does not load: Kontor does not listen there (never plain http in its place) and says so under Zugang."""
        ui = self.config.get("ui", {}) or {}
        extra = (ui.get("bind") or "127.0.0.1").strip()
        self.remote_tried = time.time()
        if self._handler is None or extra == "127.0.0.1" or self.remote_listening:
            return
        if not bind_allowed(extra) or ipaddress.ip_address(extra).is_loopback:
            self.remote_error = tr("s_adresse_s_nicht_erlaubt_nur") % extra
            return
        port = int(ui.get("port") or 8765)
        try:
            srv2 = _Server((extra, port), self._handler)
        except OSError as e:                             # (the page says it in its own words: not reachable, tried again every minute)
            if self.remote_said != str(e):
                log.error("Address %s:%d not usable (%s) -- is Tailscale connected? Retrying every minute", extra, port, e)
            self.remote_said, self.remote_error = str(e), None
            return
        scheme = "http"
        if ui.get("tls_cert") and ui.get("tls_key"):
            try:
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                ctx.load_cert_chain(ui["tls_cert"], ui["tls_key"])
                # the handshake in the request's own thread (with its time limit): a connection that says nothing must not hold
                # up everyone else in accept()
                srv2.socket = ctx.wrap_socket(srv2.socket, server_side=True, do_handshake_on_connect=False)
                self.tls_ctx = ctx
                scheme = "https"
            except (OSError, ssl.SSLError) as e:
                srv2.server_close()
                if self.remote_said != "certificate: %s" % e:
                    log.error("Certificate not loaded (%s) -- not listening at %s:%d without it. Retrying every minute", e, extra, port)
                self.remote_said, self.remote_error = "certificate: %s" % e, tr("s_zertifikat_laedt_nicht")
                return
        self.remote_listening, self.remote_error, self.remote_said = (scheme, extra), None, None
        log.info("Access for other devices at %s://%s:%d/", scheme, extra, port)
        threading.Thread(target=srv2.serve_forever, daemon=True).start()

    # -- MoneyMoney --------------------------------------------------------
    def full_read_days(self) -> int:
        return max(1, int((self.config.get("schedule") or {}).get("full_read_days", 30) or 30))

    def interval_minutes(self) -> int:
        """The automatic sync's interval as it applies: at least 5 minutes (as the settings page takes it)."""
        return max(5, int((self.config.get("schedule") or {}).get("interval_minutes", 30)))

    def _sync_due(self, now: float) -> Tuple[bool, bool]:
        """What the schedule asks for now (automatic sync on): due -- the interval since the last sync is up (any sync counts;
        it brings what the look every 30 s cannot see: a change that moves no balance, the new day for the rules); retry --
        new data in MoneyMoney waiting, or MoneyMoney available again."""
        if not (self.config.get("schedule") or {}).get("automatic", True):
            return False, False
        due = self.last_run_at is None or now - self.last_run_at >= self.interval_minutes() * 60
        return due, self.mm_retry_at is not None and now >= self.mm_retry_at

    def full_read_due(self, now: Optional[datetime] = None) -> bool:
        """Read all transactions when the last full read is at least N days old (setting, default 30). In between the quick
        read checks every balance and reads everything at once if older transactions changed (core.unexplained_balances)."""
        b = self.ledger
        fa = getattr(b, "full_at", None) if b is not None else None
        if fa is None:
            return True
        return ((now or datetime.now()) - fa).total_seconds() >= self.full_read_days() * 86400

    def full_read_info(self) -> dict:
        fa = getattr(self.ledger, "full_at", None) if self.ledger is not None else None
        return {"last": fa.strftime("%Y-%m-%d %H:%M") if fa else None, "days": self.full_read_days()}

    def refresh_ledger(self, full: Optional[bool] = None) -> Tuple[Optional[Ledger], Optional[str]]:
        """MoneyMoney lesen. Der Fortschritt (Schritt, Beginn, Dauer der Schritte beim letzten Mal) steht in self.read_state."""
        t0 = time.time()
        st = self.store.load_shared("state.json", {}) or {}
        self.read_state = {"running": True, "step": None, "since": t0, "start": t0, "duration": dict(st.get("read_duration") or {})}
        took: Dict[str, float] = {}

        def step(name: str) -> None:
            now = time.time()
            if self.read_state.get("step"):
                took[self.read_state["step"]] = round(now - self.read_state["since"], 2)
            self.read_state.update(step=name, since=now)
        try:
            b = self.bridge_factory(True)
            step("categories")
            cats = None
            try:                                      # first: a changed category tree means older transactions are read again
                cats = mm_categories.with_paths(b.export_categories())
            except MoneyMoneyError:
                pass
            moved = cats is not None and bool(self.categories_raw) and category_tree(self.categories_raw) != category_tree(cats)
            ledger = fetch(b, self.config, date.today(), with_portfolio=True, progress=step, base=self.ledger,
                           full=True if moved else (self.full_read_due() if full is None else full))
            log.info("MoneyMoney read (%.1f s)", time.time() - t0)
            if cats is not None:                      # taken over only now: had the read failed, the next one sees the change again
                self.take_categories(cats, ledger)
            step("save")
            self.set_ledger(ledger, reuse=True)
            self.categories_since(t0)
            if getattr(self, "_replan", False):          # (rules that followed the new names, planned from what was read with them)
                self._replan = False
                replan_waiting(self)
            self._baseline(ledger)
            step("done")
            self.store.update("state.json", lambda st: st.__setitem__("read_duration", took), {})
            return self.ledger, None
        except MoneyMoneyError as e:
            log.warning("MoneyMoney not readable: %s", e)
            return None, unavailable_text(e) or (tr("s_moneymoney_fehler_s") % e)
        finally:
            self.read_state["running"] = False

    def do_run(self, dry: Optional[bool], force: bool, with_report: bool = True, full: Optional[bool] = None,
               approve: Optional[Dict[str, dict]] = None, write: bool = True, config: Optional[dict] = None,
               reserved: bool = False) -> dict:
        """A sync (dry: test run; None: as set). write=False (a test run asked for from another device): nothing goes into
        MoneyMoney -- not even the waiting category assignments, nor what your category rules would enter (they go with the next
        sync at the Mac). config: the settings
        for this run only (book_today), never saved. reserved: the caller holds the slot already (running: book_today, from
        its planning on -- no other sync in between)."""
        with self.lock:
            if self.running and not reserved:
                return {"status": "already_running", "text": tr("s_ein_abgleich_laeuft_bereits")}
            self.running = True
        try:
            d = self.config.get("dry_run", True) if dry is None else dry
            self._freeze_assignments()
            t0 = time.time()
            log.info("Run started (%s%s%s)", "dry run" if d else "live", ", forced" if force else "", ", without report" if not with_report else "")
            full = self.full_read_due() if full is None else full

            def step(name: str, n: int, of: int) -> None:
                self.run_step = {"step": name, "n": n, "date_from": of}
            # the report follows in the background: the bookings and the approval list are there at once
            res = run_once(self.store, config or self.config, date.today(), d, force, self.bridge_factory, with_report, base=self.ledger, full=full,
                           approve=approve, report=False, progress=step, deleted=self.notice_deleted)
            log.info("Run finished: %s (%.1f s)", res.get("status") or "?", time.time() - t0)
            self.last_run_at = time.time()
            ledger = res.pop("_ledger", None)
            if ledger is not None:                        # the state in MoneyMoney (the report shows the planned bookings)
                ledger = ledger.without_planned(res.pop("_booked", None) or ())
            made = res.pop("_made", None)
            self._note_bookings(made, ledger)
            if ledger is not None and made and made[0]:
                ledger = self._read_back(ledger, made[0])
            cats = res.pop("_categories", None)
            ums = res.pop("_transactions", None)
            if ums is not None:
                self._list_put(ums)
            failed = None
            if cats:                                      # (before the new state: what a renamed category was for stands in the old one)
                try:
                    self.take_categories(cats, ledger)
                except Exception as e:                    # not saved: the new state counts all the same (a quick read later would
                    failed = e                            # keep the old names of older bookings), the names are followed next time
            if ledger is not None:
                held = self.ledger
                self.set_ledger(ledger, reuse=res.get("status") == "unchanged")
                self.categories_since(t0)                 # a category you assigned while this sync was reading: on the new state too
                if res.get("status") == "unchanged" and held is not None and self.ledger is not held and with_report:
                    # as at the last sync, but not what Kontor held (a category it entered, taken back by hand there): the figures follow
                    self.request_rebuild("MoneyMoney differs from what Kontor held", rules=write)
                self._baseline(ledger)
            if failed is not None:
                raise failed
            if res.get("status") in ("ok", "error") and with_report:
                self.request_rebuild("after approval" if approve is not None else "after sync", rules=write)   # the figures follow
            elif res.get("status") == "unchanged" and with_report and write:
                if self.rules_due:
                    self._rules_catch_up()
                self._auto_catch_up()
            self.last_result = res
            try:
                if write or not d:
                    self.flush_pending_categories()
                self._name_dropped(res, with_report)
                self._by_hand_synced()
            except Exception:  # pragma: no cover
                log.exception("Pending categories")
            return res
        except Exception as e:  # pragma: no cover - letzte Sicherung, damit der Dienst weiterlaeuft
            log.exception("Run failed")
            self.last_result = {"status": "error", "text": tr("s_unerwarteter_fehler_s") % e}
            return self.last_result
        finally:
            self.running, self.run_step = False, None

    def _read_back(self, ledger: Ledger, rows: List[dict]) -> Ledger:
        """What the rules just booked, as MoneyMoney holds it: its accounts read once more, so that each booking stands in Kontor at
        once under MoneyMoney's own number -- to be given a category, proposed one, found like any other. (Until the next sync it
        was a stand-in without a number.) Not readable now, or not all of them there yet: as it was, the next sync reads them."""
        self.run_step = {"step": "read", "n": 0, "date_from": 0}
        try:
            got = refresh_accounts(self.bridge_factory(True), ledger, self.config, date.today(), {r["account_id"] for r in rows})
        except MoneyMoneyError as e:
            log.info("What was booked is read with the next sync (%s)", type(e).__name__)
            return ledger
        there = present_marks(got)
        return got if all((r["account_id"], r["tag"]) in there for r in rows) else ledger

    def currency_of(self, account: str) -> str:
        a = self.ledger.accounts.get(account) if self.ledger is not None else None
        return (a.currency if a is not None else "") or "EUR"

    def notice_deleted(self, ledger: Ledger, config: dict) -> Tuple[dict, int]:
        """MoneyMoney just read, before the rules plan on it: Kontor's own bookings as they stand there now are kept (made.py), and
        one you deleted there since is not proposed again -- it goes to "Nicht gebucht" as if turned down (settings: not_book), one
        that is there again leaves that list. Returns the settings to plan with and how many were deleted. Anything going wrong
        here: the sync goes on as if nothing had been deleted."""
        try:
            doc = self.store.load(made_file.FILE, None)
            known = None if doc else made_file.from_journal((self.store.load_shared(journal.FILE, {}) or {}).get("entries") or [], ledger)
            new, gone = made_file.look(doc, ledger, known)
            there = made_file.in_moneymoney(ledger)
            rows = [dict(not_booked_entry(made_file.row_of(e, ledger), e["key"]), how=made_file.HOW) for e in gone]

            def follow(cfg: dict) -> dict:
                held = [x for x in cfg.get("not_book") or [] if x.get("key") not in there]
                mine = {x.get("key") for x in held}
                return dict(cfg, not_book=held + [r for r in rows if r["key"] not in mine])
            with RULES_LOCK:                              # (saved first: stopped in between, the next sync notices them once more)
                if rows or any(x.get("key") in there for x in self.config.get("not_book") or []):
                    self.save_config(follow(copy.deepcopy(self.config)))
            if new != doc:
                self.store.save(made_file.FILE, new)
            if rows:
                log.info("%d booking(s) deleted in MoneyMoney -- not proposed again", len(rows))
            return follow(config), len(rows)
        except Exception as e:                            # noqa: BLE001 - what is booked is read from MoneyMoney itself
            log.warning("Kontor's bookings not compared with the last look (%s)", type(e).__name__)
            return config, 0

    def _note_bookings(self, made: Optional[tuple], ledger: Optional[Ledger]) -> None:
        """What the booking rules booked in this run, into the journal -- approved by you, or by themselves as you set it. One that
        MoneyMoney refused or did not answer in time is kept (state.json: BOOKING_TRIED) until a read shows its mark: booked after
        all, it is noted then; booked anew by another run, it is that run's. When each was made is kept as well (made.py)."""
        done, tried, auto = made or ([], [], False)
        key = lambda r: "%s|%s" % (r["account_id"], r["tag"])
        try:
            kept = (self.store.load_shared("state.json", {}) or {}).get(BOOKING_TRIED) or {}
            late: List[dict] = []
            if kept or tried:
                there = {"%s|%s" % m for m in present_marks(ledger)} if kept and ledger is not None else set()
                mine = {key(r) for r in done}
                late = [e for k, e in kept.items() if k in there and k not in mine]
                box = {k: e for k, e in kept.items() if k not in there and k not in mine}
                box.update({key(r): {"row": {f: r[f] for f in ("date", "counterparty", "amount", "account_id", "text", "tag", "time")}, "auto": auto} for r in tried})

                def keep(st: dict) -> None:
                    st.pop(BOOKING_TRIED, None)
                    if box:
                        st[BOOKING_TRIED] = dict(list(box.items())[-50:])
                self.store.update("state.json", keep, {})
            for a in (True, False):
                rows = [e["row"] for e in late if bool(e.get("auto")) is a] + (done if auto is a else [])
                journal.note(self.store, lambda: journal.bookings(rows, a, self.currency_of))
            written = done + [e["row"] for e in late if e["row"].get("tag")]          # (one kept by a version before: without its mark)
            if written:                                   # (last: this file damaged, the journal still has them)
                self.store.update(made_file.FILE, lambda doc: made_file.book(doc, written), {})
        except Exception as e:                            # noqa: BLE001 - what was booked stands, only its entry is missing
            log.warning("Bookings not noted (%s)", type(e).__name__)

    def _name_dropped(self, res: dict, report: bool = True) -> None:
        """Waiting assignments a sync dropped instead of writing them (flush_pending_categories: the transaction is another
        one by now, the category is gone): named among the sync's notes -- in its answer and in the stored last run, where
        Auto-Buchungen -> Hinweise shows them -- and kept (state.json: category_notes) until you have opened Kategorisieren,
        which shows them too (dropped_notes): every sync until then carries them on, the first one after it lets them go.
        (They lived in the last run alone: gone with the next sync that found a change -- at night, before anyone saw them.)
        A new report only when the notes changed -- a new one, or seen ones let go -- not with every sync while one waits to
        be seen: the report takes them from where they are kept (_rebuild_now), whatever the last run says at that moment."""
        new, self.category_notes = list(getattr(self, "category_notes", None) or []), []
        if not new and not (self.store.load_shared("state.json", {}) or {}).get("category_notes"):
            return
        got: Dict[str, Any] = {}

        def keep(st: dict) -> None:
            box = st.get("category_notes") if isinstance(st.get("category_notes"), dict) else {}
            old = self._kept_notes(st)
            gone = old if box.get("seen") else []            # shown under Kategorisieren since: let go
            notes = [] if box.get("seen") else old
            notes = (notes + [n for n in new if n not in notes])[-20:]
            if notes:
                st["category_notes"] = {"notes": notes, "seen": False}
            else:
                st.pop("category_notes", None)
            last = st.get("last_run")
            if isinstance(last, dict):
                last["warnings"] = [w for w in last.get("warnings") or [] if w not in gone and w not in notes] + notes
            got.update(notes=notes, changed=notes != old)
        self.store.update("state.json", keep, {})
        if got["notes"]:
            res["warnings"] = [w for w in res.get("warnings") or [] if w not in got["notes"]] + got["notes"]
        if report and got["changed"]:                    # the report carries these notes (the overview shows them)
            self.request_rebuild("waiting categories dropped")

    @staticmethod
    def _kept_notes(st: Optional[dict], unseen: bool = False) -> List[str]:
        """The notes about waiting assignments a sync dropped, as state.json keeps them (_name_dropped). unseen: only while
        Kategorisieren has not shown them (seen ones go with the next sync)."""
        box = (st or {}).get("category_notes")
        return [str(n) for n in box.get("notes") or []] if isinstance(box, dict) and not (unseen and box.get("seen")) else []

    def dropped_notes(self, seen: bool = False) -> List[str]:
        """The notes about waiting assignments a sync dropped, while they are kept (_name_dropped). seen: Kategorisieren shows
        them now, at the Mac or on an added iPhone that may change things -- the next sync lets them go. (A device that only
        looks is shown them too, and leaves them: nothing changes from there, least of all by a page it merely opens.)"""
        st = self.store.load_shared("state.json", {}) or {}
        box, notes = st.get("category_notes"), self._kept_notes(st)
        if seen and notes and not box.get("seen"):
            def mark(st: dict) -> None:
                if isinstance(st.get("category_notes"), dict):
                    st["category_notes"]["seen"] = True
            self.store.update("state.json", mark, {})
        return notes

    def book_today(self, area: str, shown: Any) -> Tuple[int, dict]:
        """"Heute buchen" beside a company's booking frequency (monthly): planned on the state read last (core.plan_today), then
        a sync that writes exactly these bookings as planned (do_run with them approved: changed in MoneyMoney meanwhile,
        nothing is written -- as with approving under Auto-Buchungen)."""
        try:
            soll = round(float(shown), 2)
            if not abs(soll) <= 1e12:                    # (NaN, infinity: compared with nothing)
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            return 400, {"error": tr("s_aenderung_ungueltig")}
        if self.ledger is None:
            return 409, {"error": tr("s_noch_kein_stand_aus_moneymoney")}
        with self.lock:                                  # the slot held from planning to the run: no other sync in between
            if self.running:
                return 409, {"error": tr("s_ein_abgleich_laeuft_bereits"), "running": True}
            self.running = True
        started = False
        try:
            code, res = plan_today(self.ledger, self.config, self.store.load("state.json", {}) or {}, area, date.today(), soll)
            if code != 200 or "approve" not in res:
                return code, ({"started": False, "text": res["text"]} if code == 200 else res)
            log.info("Booking today for a participation: %d booking(s)", len(res["approve"]))
            threading.Thread(target=self.do_run, args=(False, True), kwargs={"approve": res["approve"], "config": res["config"], "reserved": True},
                             daemon=True).start()
            started = True
            return 202, {"started": True, "bookings": len(res["approve"])}
        finally:
            if not started:
                with self.lock:
                    self.running = False

    def refresh_bookings(self) -> dict:
        """Only what the approval list depends on, quicker than a whole sync: the accounts the rules read or book are read again
        and the rules planned (a dry run: nothing is written, no report)."""
        with self.lock:
            if self.running:
                return {"status": "already_running", "text": tr("s_ein_abgleich_laeuft_bereits")}
            self.running = True
        try:
            base = self.ledger
            if base is None:
                return {"status": "error", "text": tr("s_noch_kein_stand_aus_moneymoney")}
            t0 = time.time()
            uuids = rule_accounts(base, self.config)
            try:
                led = refresh_accounts(self.bridge_factory(True), base, self.config, date.today(), uuids)
            except MoneyMoneyError as e:
                log.info("Approval list not refreshed: %s", str(e)[:120])
                return {"status": "unavailable", "text": unavailable_text(e) or (tr("s_moneymoney_fehler_s") % e)}
            res = run_once(self.store, self.config, date.today(), True, True, self.bridge_factory, with_report=False,
                           report=False, ledger=led, deleted=self.notice_deleted)
            ledger = res.pop("_ledger", None)
            if ledger is not None:
                self.set_ledger(ledger.without_planned())
                self.categories_since(t0)
            for k in ("_categories", "_transactions", "_booked", "_made"):
                res.pop(k, None)
            log.info("Approval list %s from %d account(s) (%.1f s)", "refreshed" if ledger is not None else "not refreshed (%s)" % res.get("status"),
                     len(uuids), time.time() - t0)
            return res
        except Exception as e:  # pragma: no cover - the service keeps running
            log.exception("Refreshing the approval list failed")
            return {"status": "error", "text": tr("s_unerwarteter_fehler_s") % e}
        finally:
            self.running = False

    def _by_hand_reread(self, bridge, *uuids: str) -> None:
        """After a booking by hand (or an answer MoneyMoney did not give): its account read again, so the list shows what MoneyMoney
        holds, and the report built anew. A failure here: at the next sync."""
        t0 = time.time()
        try:
            self.set_ledger(refresh_accounts(bridge, self.ledger, self.config, date.today(), set(uuids)))
            self.categories_since(t0)                          # a category you assigned meanwhile: on the new state too
        except MoneyMoneyError as e:
            log.info("Booking by hand: account not read again (%s)", type(e).__name__)
        self.rebuild_report(wait=False, grund="booking by hand")

    def book_by_hand(self, entry: dict, key: str) -> Tuple[int, dict]:
        """A booking you typed in under Umsätze & Belege, after your click (from an added iPhone with Face ID): the account read
        fresh from MoneyMoney right before and checked again (write_by_hand: an offline account), one attempt, then read again
        so the list shows it. The form's key books once: the same form sent again gets the first answer back, also while it
        is being written -- after an answer MoneyMoney did not give (it may have booked), too. MoneyMoney closed or locked: it
        waits (hand_queue) and is booked once it runs (flush_by_hand). Nothing else is written, nothing existing changed or
        deleted; no amount, name or text in the log. Returns (status, answer)."""
        sig = hashlib.sha256(json.dumps(entry, sort_keys=True, default=str).encode()).hexdigest()
        with self.lock:
            done = self.by_hand.get(key)
            self.hand.check()
            if (done is None or done[1].get("unknown")) and (kept := self.hand.find(key)) is not None:      # (unclear then: how it stands by now)
                if kept[1] == "dropped":
                    return 409, {"error": tr("s_hand_ungueltig")}      # withdrawn: a new form for a new booking
                done = (kept[0], self._by_hand_answer(kept[1], kept[2]))
            if done is not None:                                 # (sig, answer): the same form again -- with other figures it is no longer that form
                return (200, dict(done[1], again=True)) if done[0] == sig else (409, {"error": tr("s_hand_anders")})
            if self.running:
                return 409, {"error": tr("s_ein_abgleich_laeuft_bereits"), "running": True}
            if self.ledger is None:
                return 409, {"error": tr("s_noch_kein_stand_aus_moneymoney")}
            if like := self.hand.found(entry["account"], entry["date"], entry["amount"]):
                return self._by_hand_found(like)               # (a sync found it meanwhile: it stands in the list by now)
            self.running = True
            self.by_hand[key] = (sig, {"ok": False, "pending": True, "text": tr("s_hand_laeuft")})
            base = self.ledger
            while len(self.by_hand) > 200:
                self.by_hand.pop(next(iter(self.by_hand)))
        written = False
        try:
            uuid = entry["account"]
            try:
                bridge = self.bridge_factory(False)
                # read right before: MoneyMoney's accounts as they are now (an account gone or with a bank by now is refused) -- with
                # the bookings read last, for Kontor's marks in an account (Ledger.fetch_kind) -- and its categories
                led = Ledger(accounts_from_export(bridge.export_accounts()), list(base.txs))
                cats = mm_categories.with_paths(bridge.export_categories())
            except MoneyMoneyError as e:
                return self._by_hand_wait(key, sig, entry, e)          # nothing was written: it waits, or the same form may be sent again
            try:
                path = by_hand_booking(led, entry, cats, self.config)[5]      # refused: nothing is sent
            except MoneyMoneyError as e:
                self.by_hand.pop(key, None)
                return 403, {"error": str(e)}
            try:
                before = self._by_hand_day(bridge, entry)      # (what is there already is never taken for this one, whatever comes)
            except MoneyMoneyError as e:
                return self._by_hand_wait(key, sig, entry, e)
            self.hand.settle(before)
            if like := self.hand.found(uuid, entry["date"], entry["amount"]):
                self.by_hand.pop(key, None)
                self._by_hand_reread(bridge, uuid)
                return self._by_hand_found(like)
            self.hand.add(key, sig, entry, self._category_id(cats, path), list(base.txs) + before, now=True)      # on the disk before it is sent: Kontor ending now leaves it unclear, never sent twice
            try:
                written = True                                 # from here on MoneyMoney may have booked it, whatever it answers
                write_by_hand(bridge, led, entry, cats, self.config)
                if self.hand.others(key, uuid, entry["date"], entry["amount"]):
                    self._by_hand_made(bridge, entry, before)
                self.hand.booked(key)
            except (MoneyMoneyNotRunning, MoneyMoneyLocked, MoneyMoneyNotPermitted) as e:      # (it said so: not booked)
                written = False
                return self._by_hand_wait(key, sig, entry, e, sent=True)
            except MoneyMoneyError as e:                       # a timeout, an error of its own: perhaps booked -- this form books no more
                res = {"ok": False, "unknown": True, "text": tr("s_hand_unklar"), "report": "requested"}
                self.by_hand[key] = (sig, res)
                self.hand.mark(key, hand_queue.UNCLEAR)
                log.warning("Booking by hand: no clear answer from MoneyMoney (%s)", type(e).__name__)
                self._by_hand_reread(bridge, uuid)            # what MoneyMoney holds: in the list, if it booked it after all
                self._by_hand_settle(bridge)
                return 200, res
            res = {"ok": True, "text": tr("s_hand_gebucht"), "report": "requested"}
            self.by_hand[key] = (sig, res)
            self._by_hand_reread(bridge, uuid)
            return 200, res
        except Exception as e:  # pragma: no cover - the service keeps running
            log.exception("Booking by hand failed")
            if not written:
                self.by_hand.pop(key, None)
                self.hand.forget(key)
                return 500, {"error": tr("s_unerwarteter_fehler_s") % e}
            res = {"ok": False, "unknown": True, "text": tr("s_hand_unklar")}
            self.by_hand[key] = (sig, res)
            return 200, res
        finally:
            self.running = False

    # -- a booking by hand that waits for MoneyMoney (hand_queue) ------------------------------------------------------------
    @staticmethod
    def _by_hand_answer(state: str, why: str = "") -> dict:
        """What the page is told of a form that was queued, sent again."""
        if state in (hand_queue.WAITS, hand_queue.TRIED):
            return {"ok": True, "waits": True, "text": tr("s_hand_wartet")}
        if state == "booked":
            return {"ok": True, "text": tr("s_hand_gebucht")}
        return {"ok": False, "unknown": True, "text": why or tr("s_hand_unklar")}

    @staticmethod
    def _by_hand_found(name: str) -> Tuple[int, dict]:
        """One like it had no clear answer and is there after all: said once, nothing booked -- the same form sent again is a second one."""
        return 409, {"error": tr("s_hand_doch_gebucht") % name[:80]}

    @staticmethod
    def _category_id(cats: list, path: str) -> str:
        """MoneyMoney's own id of a category (its path as MoneyMoney writes it): kept with one that waits, it may be renamed meanwhile."""
        return next((c["uuid"] for c in mm_categories.index(cats).values() if path and c["mm_path"] == path), "") or ""

    def _by_hand_wait(self, key: str, sig: str, entry: dict, e: Exception, sent: bool = False) -> Tuple[int, dict]:
        """MoneyMoney could not be asked, nothing was booked. Closed or locked: the booking waits -- checked against what was read
        last (an account with a bank, a category MoneyMoney lacks: refused now, not later). Else (no right to ask it, an error
        of its own): said, the same form may be sent again. sent: MoneyMoney said so only when it was to book it (checked and kept
        already)."""
        self.by_hand.pop(key, None)
        if not isinstance(e, (MoneyMoneyNotRunning, MoneyMoneyLocked)):
            if sent:
                self.hand.forget(key)
            return 503, {"error": unavailable_text(e) or (tr("s_moneymoney_fehler_s") % e)}
        if sent:
            self.hand.mark(key, hand_queue.WAITS, sent=True)
        else:
            try:
                path = by_hand_booking(self.ledger, entry, self.categories_raw, self.config)[5]
            except MoneyMoneyError as why:
                return 403, {"error": str(why)}
            if not self.hand.add(key, sig, entry, self._category_id(self.categories_raw, path), self.ledger.txs):
                return 409, {"error": tr("s_hand_zu_viele") % hand_queue.MOST}
        log.info("Booking by hand: MoneyMoney closed or locked -- it waits (%d)", len(self.hand.items(hand_queue.WAITS)))
        self._write_later(None if sent else "start", anew=True)
        return 200, self._by_hand_answer(hand_queue.WAITS)

    def _by_hand_day(self, bridge, e: dict) -> List[Tx]:
        """The account's transactions of that day as MoneyMoney shows them right now (e: the entry, its day as a date) -- read as
        a sync reads one account (core.read_transactions); one MoneyMoney does not export on its own: out of all of them (not when it
        gives no answer at all: asked once, not again for longer)."""
        since = min(e["date"], getattr(self.ledger, "since", None) or e["date"])
        try:
            rows = read_transactions(bridge, since, date.today(), account=e["account"])
        except (MoneyMoneyNotRunning, MoneyMoneyLocked, MoneyMoneyNotPermitted, MoneyMoneyTimeout):
            raise
        except MoneyMoneyError:
            rows = read_transactions(bridge, since, date.today())
        return [t for t in tx_from_export(rows) if t.account_uuid == e["account"] and t.booking_date == e["date"]]

    def _by_hand_made(self, bridge, e: dict, before: List[Tx]) -> None:
        """Another one like the one just booked waits: this one is Kontor's, not the same booking typed there meanwhile. One only: a
        second new one is not this one (an unclear one that came late: settle). (Not read again now: the one that waits is held
        back then, and says so -- never booked in doubt.)"""
        had = {t.id for t in before}
        try:
            new = [t for t in self._by_hand_day(bridge, e) if t.id not in had and hand_queue.cents(t.amount) == hand_queue.cents(e["amount"])]
            self.hand.know(e["account"], e["date"], e["amount"], [max(new, key=lambda t: (hand_queue.typed(e, t), t.id)).id] if new else [])
        except (MoneyMoneyError, StoreError) as x:
            log.info("Booking by hand: the account not read again (%s)", type(x).__name__)

    def _by_hand_synced(self) -> None:
        """At the end of a sync: the unclear ones MoneyMoney shows after all; what waits is booked right after it (_write_watch)."""
        if self.ledger is None:
            return
        self.hand.settle(self.ledger.txs)
        if self._by_hand_todo():
            self._write_later("start")

    def _by_hand_early(self) -> List[dict]:
        """The unclear ones on a day before what a sync reads: no sync shows them, their day is asked for (_by_hand_settle)."""
        since = getattr(self.ledger, "since", None)
        return [e for e in self.hand.items(hand_queue.UNCLEAR) if since is not None and e["date"] < since.isoformat()]

    def _by_hand_todo(self) -> bool:
        return self.ledger is not None and bool(self.hand.items(hand_queue.WAITS, hand_queue.TRIED) or self._by_hand_early())

    def _by_hand_settle(self, bridge) -> None:
        """The unclear ones MoneyMoney shows by now are booked after all: among what was read last, or on their day asked for now."""
        self.hand.settle(self.ledger.txs)
        try:
            for e in self._by_hand_early():
                self.hand.settle(self._by_hand_day(bridge, self._by_hand_entry(e)))
        except MoneyMoneyError as x:
            log.info("Booking by hand: the account not read again (%s)", type(x).__name__)

    @staticmethod
    def _by_hand_entry(e: dict) -> dict:
        """One that is kept, as the form was read (its day as a date)."""
        return dict({k: e[k] for k in hand_queue.FIELDS}, date=date.fromisoformat(e["date"]))

    def flush_by_hand(self) -> None:
        """Book what waits (hand_queue), oldest first, each once: MoneyMoney's accounts, categories and the account's day read
        right before, the account and category checked again as at your click (by_hand_booking). Nothing where MoneyMoney has the
        same booking by now, where it refuses, or once an answer was unclear: said under Eingetragen and at the account, yours
        to drop. MoneyMoney closed, locked or busy, or a sync running: later (_write_watch). As a sync itself: one at a time.
        Kontor being quit: the rest after the next start."""
        if self.ledger is None or not self.store.is_open or self.ending() or not self._by_hand_todo():
            return
        with self.lock:
            busy, self.running = self.running, True
        if busy:
            return self._write_later("start")
        try:
            self._flush_by_hand()
        finally:
            self.running = False

    def _flush_by_hand(self) -> None:
        self.hand.check()
        read: set = self.hand.stopped()                        # the accounts read again at the end
        bridge = None
        try:
            bridge = self.bridge_factory(False)
            led = Ledger(accounts_from_export(bridge.export_accounts()), list(self.ledger.txs))
            cats = mm_categories.with_paths(bridge.export_categories())
            for e in self.hand.items(hand_queue.WAITS):
                if self.ending():
                    break
                try:
                    if self._book_waiting(bridge, led, cats, e):
                        read.add(e["account"])
                except (MoneyMoneyNotRunning, MoneyMoneyLocked, MoneyMoneyNotPermitted, MoneyMoneyTimeout):
                    raise                                      # (no answer: each further question would take as long, Kontor busy meanwhile)
                except MoneyMoneyError as x:                   # its account not read: the others are still booked
                    log.info("Booking by hand waits: its account was not read (%s)", type(x).__name__)
                    self._write_later(None)
                if self.hand.find(e["key"])[1] == hand_queue.UNCLEAR:
                    self._write_later(None)                    # no clear answer: perhaps a dialog is open there -- the rest later
                    break
        except MoneyMoneyError as e:
            log.info("Bookings by hand wait for MoneyMoney (%s)", type(e).__name__)
            # (closed or locked: as soon as it runs unlocked -- said only when asked to book: in a while, never in a tight circle)
            asked = any(x.get("sent") for x in self.hand.items(hand_queue.WAITS))
            self._write_later("start" if isinstance(e, (MoneyMoneyNotRunning, MoneyMoneyLocked)) and not asked else None)
            if isinstance(e, MoneyMoneyTimeout):
                return                                         # (its accounts at the next sync: not one more question now)
        read &= set(self.ledger.accounts)
        if bridge is not None and not self.ending():
            if read:
                self._by_hand_reread(bridge, *read)
            self._by_hand_settle(bridge)

    def _book_waiting(self, bridge, led: Ledger, cats: list, e: dict) -> bool:
        """One that waits: booked, or marked why not. True: its account is to be read again (sent, or one like it is there)."""
        key, entry = e["key"], self._by_hand_entry(e)
        now = next((p for p, c in mm_categories.index(cats).items() if e.get("category_id") and c["uuid"] == e["category_id"]), None)
        if now:
            entry["category"] = now                            # renamed or moved in MoneyMoney while it waited: still that one
        try:
            by_hand_booking(led, entry, cats, self.config)
        except MoneyMoneyError as why:
            self.hand.mark(key, hand_queue.REFUSED, str(why))
            return False
        before = self._by_hand_day(bridge, entry)
        self.hand.settle(before)                               # an unclear one alike that is there after all: that one's, not in this one's way
        e = next((x for x in self.hand.items(hand_queue.WAITS) if x["key"] == key), None)       # (as it is now: what Kontor made meanwhile is known)
        same = hand_queue.alike(e, before) if e else []
        if same:
            t = next((t for t in same if hand_queue.typed(e, t)), same[0])
            if e.get("sent") and hand_queue.typed(e, t):       # MoneyMoney closed just as it was asked to book it -- and had
                self.hand.know(entry["account"], entry["date"], entry["amount"], [t.id])
                self.hand.booked(key)
                return True
            self.hand.mark(key, hand_queue.THERE, tr("s_hand_steht_schon") % (t.name or t.purpose or "–")[:80])
            self.hand.know(entry["account"], entry["date"], entry["amount"], [t.id])      # (another one alike that waits: that one is still to be booked)
            log.info("Booking by hand: not booked, MoneyMoney has one like it by now")
            return True
        if not self.hand.start(key):
            return False                                       # withdrawn meanwhile
        try:
            write_by_hand(bridge, led, entry, cats, self.config)
        except (MoneyMoneyNotRunning, MoneyMoneyLocked, MoneyMoneyNotPermitted):              # (it said so: not booked)
            self.hand.mark(key, hand_queue.WAITS, sent=True)
            raise
        except Exception as x:                                 # perhaps booked: never sent again by itself
            self.hand.mark(key, hand_queue.UNCLEAR)
            log.warning("Booking by hand: no clear answer from MoneyMoney (%s)", type(x).__name__)
            return True
        if self.hand.others(key, entry["account"], entry["date"], entry["amount"]):
            self._by_hand_made(bridge, entry, before)
        self.hand.booked(key)
        return True

    def by_hand_waiting(self) -> dict:
        """The bookings by hand that wait or could not be made, newest first, for the page (at the account and under Eingetragen)."""
        accs = self.ledger.accounts if self.ledger is not None else {}
        out = []
        self.hand.check()
        for e in reversed(self.hand.items()):
            a = accs.get(e["account"])
            out.append(dict({k: e[k] for k in ("key", "time") + hand_queue.FIELDS}, state=self.hand.state(e), why=e.get("why") or "",
                            account_name=a.name if a is not None else "", currency=(a.currency or "EUR").upper() if a is not None else "EUR"))
        return {"items": out, "mm_running": self.mm_ready()}

    def by_hand_look(self) -> int:
        """How many of them are yours to look at (Offen on the overview)."""
        try:
            return sum(1 for e in self.hand.items() if self.hand.state(e) in hand_queue.LOOK)
        except Exception:                                      # not signed in (no data): none known
            return 0

    def _baseline(self, ledger: Ledger) -> None:
        """Kontenstand eines vollstaendigen Lesens merken: nur spaetere Aenderungen in MoneyMoney loesen den naechsten Lauf aus."""
        sig = getattr(ledger, "acc_sig", None)
        if sig is not None:
            self._capture_sig = sig
            self._note_fetched(fetched_at(ledger.accounts))
            self._change_since = None
            if self.retry_reason == "new data":
                self.mm_retry_at = None

    def capture(self) -> None:
        """Schnellabgleich: sobald MoneyMoney offen und entsperrt ist, nur die Kontenliste lesen (unter einer Sekunde) und die
        Staende merken. So reicht auch ein kurzer Blick in MoneyMoney; geaenderte Daten loesen danach den vollen Abgleich aus."""
        if not self._capture_lock.acquire(blocking=False):      # a look is on its way (the scheduler's or on coming back)
            return
        try:
            self._capture()
        finally:
            self._captured_at = time.time()
            self._capture_lock.release()

    def _capture(self) -> None:
        if self._round_since is not None and time.time() - self._round_since > ROUND_MAX:
            self._round_since = None
        self._mm_seen = is_running()
        if self.running or not self._mm_seen:
            return
        try:
            b = self.bridge_factory(True); b.quiet = True          # every 30 s: no lines in the log unless something changes
            raw = b.export_accounts()
        except MoneyMoneyError as e:
            if isinstance(e, MoneyMoneyLocked):
                self.mm_probe = (time.time(), True)
                if not self._mm_locked_logged:
                    self._mm_locked_logged = True
                    log.info("MoneyMoney is locked -- checking quietly until it is unlocked")
            elif not isinstance(e, MoneyMoneyNotRunning):
                # MoneyMoney lief, Kontor konnte aber nicht lesen (z. B. Berechtigung) -> sichtbar machen, sonst fehlen Staende
                msg = str(e)[:200]
                log.warning("Quick capture not possible although MoneyMoney is running: %s", msg)
                stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
                self.store.update("state.json", lambda cur: cur.__setitem__("sync_problem", {"time": stamp, "text": msg}), {})
            return
        self.mm_probe = (time.time(), False)
        if self._mm_locked_logged:
            self._mm_locked_logged = False
            log.info("MoneyMoney unlocked")
        if (self.store.load_shared("state.json", {}) or {}).get("sync_problem"):
            self.store.update("state.json", lambda cur: cur.pop("sync_problem", None), {})
        accs = accounts_from_export(raw)
        sig = account_sig(accs)
        if sig == self._capture_sig:
            return
        first = not self._captured_once
        self._captured_once = True
        known, was = self._capture_sig is not None, self._capture_sig
        before, now_at = self._capture_refresh, fetched_at(accs)
        self._capture_sig = sig
        self._note_fetched(now_at)
        today = date.today()
        self.store.update("state.json", lambda cur: (record_snapshot(cur.setdefault("snapshots", {}), accs.values(), today),
                                                     record_days(days_of(cur), accs.values(), today)), {})
        if first:
            self._check_gaps(accs)
        if known and (self.config.get("schedule") or {}).get("automatic", True):
            # neue Daten in MoneyMoney: vollstaendig abgleichen, sobald der Abruf dort fertig ist -- sofort, wenn jedes Konto, das
            # MoneyMoney abruft, neu abgerufen ist; sonst SETTLE_SECONDS nach dem letzten neuen Stand (kommt danach noch etwas:
            # ein weiterer Abgleich), spaetestens SETTLE_MAX nach der ersten Aenderung. Was waehrend des Lesens noch kommt,
            # verwirft das Lesen selbst (core.fetch: Kontenliste davor und danach gleich)
            now = time.time()
            # only accounts without a bank changed, nothing else waits: no fetch, a booking typed there by hand -- at once (booking fully
            # automatically as always: no rule books on one still being typed)
            # -- not for what Kontor booked itself and read back: it holds that already, the sync after it comes as always
            held = set(account_sig(self.ledger.accounts)) if self.ledger is not None else set()
            by_hand = self._change_since is None and self._round_since is None and bool(self.config.get("dry_run", True)) \
                and {x[0] for x in set(was or ()) ^ set(sig)} <= self._offline() and bool(set(sig) - set(was or ()) - held)
            if self._change_since is None or now - self._change_since > SETTLE_MAX:      # (one left from a sync that could not run)
                self._change_since = now
            online = self._online()
            if self._round_since is None and any(u in now_at and now_at[u] > t for u, t in before.items() if u in online):
                self._round_since = now                                  # an account fetched anew: a fetch runs there
            done = self._round_since is not None and all_fetched(now_at, online, self._prev_refresh, ROUND_MAX, ROUND_STALE_DAYS)
            if done:
                self._round_since = None
            self.mm_retry_at = now if done or by_hand else min(now + SETTLE_SECONDS, self._change_since + SETTLE_MAX)
            self.retry_reason = "new data"

    def _note_fetched(self, now_at: Dict[str, datetime]) -> None:
        """The fetch times as read now (a look or a sync): an account fetched anew keeps the time before in _prev_refresh."""
        for u, t in now_at.items():
            old = self._capture_refresh.get(u)
            if old is not None and old != t:
                self._prev_refresh[u] = old
        self._capture_refresh = now_at

    def _online(self, kind: str = "online") -> set:
        """The accounts MoneyMoney fetches, as the last full read shows them (Datenstand: "online"; your own choice first)."""
        led = self.ledger
        if led is None:
            return set()
        try:
            return {u for u, a in led.accounts.items() if not a.group and led.fetch_kind(u, self.config)[0] == kind}
        except Exception:  # pragma: no cover - a reference that does not resolve: then nothing is waited for
            return set()

    def _offline(self) -> set:
        """The accounts kept by hand in MoneyMoney (Datenstand: "offline")."""
        return self._online("offline")

    def _next_look(self) -> float:
        """Seconds until the scheduler looks again: 30 while MoneyMoney runs, else 60; while a fetch runs there, new data
        wait for their sync or Kontor is open in front at the Mac (_watched) every ROUND_LOOK s -- and never past the moment that sync is due. At least a second."""
        wait = 30.0 if self._mm_seen else 60.0
        if not (self.config.get("schedule") or {}).get("automatic", True):
            return wait
        if self._mm_seen and self.mm_probe[1] is not True and (self._change_since is not None or self._round_since is not None
                                                               or abs(time.time() - self._watched) < WATCHED):
            wait = ROUND_LOOK                            # (not while MoneyMoney is locked: then as usual)
        if self.mm_retry_at is not None:
            wait = min(wait, self.mm_retry_at - time.time())
        return max(1.0, wait)

    def _sync_new_data(self, again: bool = True) -> dict:
        """The sync the schedule or new data in MoneyMoney asks for (as set: test run or booking). MoneyMoney not available (or
        changing while read), a sync running: again in a minute (again=False: not -- the sync running reads it); coming back to
        Kontor does not ask again meanwhile (look_now: only for new data)."""
        self.mm_retry_at = None
        self._change_since = None
        res = self.do_run(None, force=False)
        if res.get("status") == "unavailable" or (again and res.get("status") == "already_running"):
            self.mm_retry_at = time.time() + 60
            self.retry_reason = "available again"
        return res

    def ending(self) -> bool:
        """Kontor being quit (quit_soon): nothing new starts -- no sync on coming back."""
        return bool(getattr(self, "quitting", False)) or self.stop.is_set()

    def read_stale(self, now: float) -> bool:
        """MoneyMoney last read longer ago than RETURN_SYNC (or not yet since the start: the state from the cache)."""
        at = self.ledger_time
        return at is None or self.ledger_from_cache or now - at.timestamp() >= RETURN_SYNC

    def look_now(self) -> bool:
        """Kontor in front again at the Mac (/api/sync/look): look in MoneyMoney now and, with new data there, sync now --
        whoever comes back wants to see it; the wait for the fetch to be through is for when nobody looks. Read longer ago than
        RETURN_SYNC: a sync as well, for what the look cannot see (a category changed in MoneyMoney) -- only when the look just
        found MoneyMoney open and unlocked, and nothing waits for it to be available again. In the background (an open dialog
        in MoneyMoney may keep the look waiting). False: nothing to do (automatic sync off, a sync running)."""
        if not (self.config.get("schedule") or {}).get("automatic", True) or self.running or not self.store.is_open or self.ending():
            return False

        def go() -> None:
            try:
                if time.time() - self._captured_at >= LOOK_AGAIN:
                    self.capture()
                now = time.time()
                if self.running or self.ending():
                    return
                if self.mm_retry_at is not None and self.retry_reason == "new data":
                    log.debug("Back to Kontor: sync after new data in MoneyMoney")
                    self._sync_new_data(again=False)
                elif (self.mm_retry_at is None or self.retry_reason == "back to Kontor") and self._mm_seen and self.mm_probe[1] is False \
                        and now - self.mm_probe[0] <= 40:
                    if self.read_stale(now):
                        log.debug("Back to Kontor: sync (MoneyMoney last read %s)", self.ledger_time)
                        self._sync_new_data(again=False)
                    elif self.mm_retry_at is None and self.ledger_time is not None:
                        # read just before (the last return, a moment ago): back and forth between MoneyMoney and Kontor -- a change
                        # made there meanwhile is read once RETURN_SYNC is up (the scheduler; MoneyMoney running and unlocked then)
                        self.mm_retry_at, self.retry_reason = self.ledger_time.timestamp() + RETURN_SYNC, "back to Kontor"
            except Exception:  # pragma: no cover - the scheduler's look follows as usual
                log.exception("Look on coming back")
        threading.Thread(target=go, name="kontor-look", daemon=True).start()
        return True

    def _check_gaps(self, accs: Dict) -> None:
        """Hat MoneyMoney ein Depot abgerufen, waehrend Kontor nicht lief, koennen Monatsend-Staende dazwischen fehlen
        (Kontor sieht nur den neuesten). Schlief der Mac, hat auch MoneyMoney nichts abgerufen -- dann keine Meldung."""
        prev = self.prev_seen
        if prev is None:
            return
        found = []
        for a in accs.values():
            if a.group or not a.portfolio or a.refresh is None or a.refresh.year < 2005:
                continue
            ref = a.refresh.replace(tzinfo=None)            # Ortszeit wie prev_seen/started
            if not (prev + timedelta(minutes=5) < ref < self.started):
                continue
            months, y, m = [], prev.year, prev.month
            while (y, m) < (ref.year, ref.month):
                months.append("%04d-%02d" % (y, m))
                y, m = (y + 1, 1) if m == 12 else (y, m + 1)
            if months:
                found.append({"account": a.uuid, "name": a.name, "months": months, "detected": datetime.now().strftime("%Y-%m-%d %H:%M")})
        if found:
            log.info("Portfolio values possibly incomplete (MoneyMoney refreshed while Kontor was not running): %d portfolio(s)", len(found))

            def upd(cur):
                old = [x for x in cur.get("gaps") or [] if x.get("account") not in {f["account"] for f in found}]
                cur["gaps"] = old + found
            self.store.update("state.json", upd, {})

    def heartbeat(self) -> None:
        if self.store.is_open and time.time() - self._hb_written >= 300:
            self._hb_written = time.time()
            now = datetime.now().isoformat(timespec="seconds")
            self.store.update("state.json", lambda cur: cur.__setitem__("service_last", now), {})

    def code_changed(self) -> Optional[str]:
        """Neue Version im Programmordner (git pull, Update, Dateien ersetzt)? Liefert die neue Versionsnummer."""
        disk = version_on_disk()
        return disk if disk and disk != version() else None

    def restart_if_code_changed(self) -> bool:
        new = self.code_changed()
        if not new and self.hard_restart:            # Kontor's own Python hardened just now: started anew in it, as for a new version
            new = version()
        if not new or self.running or self.bericht_status().get("running") or not self.restart_allowed or not code_settled(self.program_dir):
            return False
        if not categorize.LOCK.acquire(blocking=False):  # categories are being entered in MoneyMoney (or taken back): after that --
            return False                                 # its log is kept part by part, a restart in between would lose the last ones
        if not self._writing.acquire(blocking=False):    # (what waits is being written, in the background too)
            categorize.LOCK.release()
            return False
        try:                                             # (held until this process is replaced: no new entry starts meanwhile)
            if self.hard_restart and new == version():
                log.info("Kontor's own Python is hardened now -- restarting service in it")
            else:
                log.info("New version %s in program folder (running %s) -- restarting service", new, version())
            self.stop.set()
            restart_process(self)
        finally:
            self._writing.release()
            categorize.LOCK.release()
        return True

    def assistant_look(self) -> bool:
        """Asks for a newer llama.cpp and newer files of the loaded models when it is time (Assistant.look_due) -- in a thread
        of its own, as the look for Kontor's updates. What it found is loaded later by auto_tick (when set, once idle)."""
        if mm_history.AKTIV.is_set():
            return False
        self.assistant.auto_tick()                       # what the last look found newer: loaded by itself once the assistant is idle
        if not self.assistant.look_due():
            return False
        self.assistant.looked = time.time()
        threading.Thread(target=lambda: self.assistant.look(auto=True), name="kontor-ai-look", daemon=True).start()
        return True

    def scheduler(self) -> None:
        """The schedule, a pass at a time (_schedule_pass) until the service ends or starts anew. A mistake in a pass never ends
        it: logged, the next pass follows a moment later -- else the automatic sync stood still unseen while the page went on."""
        while not self.stop.is_set():
            try:
                if self._schedule_pass():
                    return
            except Exception:
                log.exception("Scheduler: a pass failed -- the next follows")
                self.stop.wait(SCHEDULE_AFTER_ERROR)

    def _schedule_pass(self) -> bool:
        """One pass of the schedule, waiting at its end until the next is due. True: the service starts anew (the schedule ends)."""
        self.exposure_tick()                         # "tailscale serve"/Funnel: looked at again in the background (EXPOSURE_SECONDS)
        self.mac_safety()                            # FileVault, Time Machine: the same, every few hours
        if not self.store.is_open:                   # nobody signed in since the start: nothing reads the data -- the schedule waits
            try:
                if self.restart_if_code_changed():
                    return True
                self.remote_retry()
            except Exception:  # pragma: no cover
                log.exception("Scheduler (locked)")
            self.stop.wait(2)
            return False
        try:
            if self.restart_if_code_changed():
                return True
            due, retry = self._sync_due(time.time())
            if due or retry:
                if not is_running():
                    if due:
                        log.debug("Scheduler: run due, but MoneyMoney is not running -- checking every minute")
                    self.last_run_at = time.time()
                    self.mm_retry_at = time.time() + 60
                    self.retry_reason = "available again"
                    self._change_since = None
                elif self.moneymoney_gesperrt(max_age=0) is not None and self.moneymoney_gesperrt() is not False:
                    if due:
                        log.debug("Scheduler: run due, but MoneyMoney is locked -- checking every minute")
                    self.last_run_at = time.time()
                    self.mm_retry_at = time.time() + 60
                    self.retry_reason = "available again"
                    self._change_since = None
                else:
                    log.debug("Scheduler: run %s", "due" if due else ("after new data in MoneyMoney" if self.retry_reason == "new data"
                                                                     else "after coming back to Kontor" if self.retry_reason == "back to Kontor"
                                                                     else "catching up (MoneyMoney available again)"))
                    self._sync_new_data()                    # (unavailable, a sync running: again in a minute)
            up = self.config.get("updates", {}) or {}
            every = {"daily": 86400, "weekly": 7 * 86400}.get(up.get("check_mode") or "daily")      # "aus": nie
            wait = every if every and not (self.update_info or {}).get("error") else 7200                   # offline/Fehler: in 2 h erneut
            if every and not mm_history.AKTIV.is_set() and (self.update_checked is None or time.time() - self.update_checked > wait):
                self.update_checked = time.time()
                # eigener Thread: eine haengende Verbindung (offline) blockiert weder Zeitplaner noch Oberflaeche
                threading.Thread(target=lambda: setattr(self, "update_info", updates.check(up.get("repo") or "stecrz/Kontor")),
                                 name="kontor-update", daemon=True).start()
            self.assistant_look()
            self.receipts_auto_tick()                # an electronic invoice put into the receipts folder meanwhile (receipt_rules)
            try:
                self.lease_prices()                  # a lease with an index clause: the index kept up to date (price_index.py)
            except Exception as e:                   # (state.json damaged until the next start): the rest of the schedule goes on
                if time.time() - self._lease_look_said > 3600:
                    self._lease_look_said = time.time()
                    log.warning("Prices: the look for leases failed (%s)", type(e).__name__)
            self.warehouse_soon()                    # the companies' trial balances out of the data warehouse, when set up and due
            self.assistant.keep()                    # end when idle "never": the model runs all the time (after the sign-in, a restart)
            if self.tls_ctx is not None and (self.tls_checked is None or time.time() - self.tls_checked > 86400):
                self.tls_checked = time.time()
                import tls_cert
                if tls_cert.renew_if_due(self.config, self.data_dir):
                    ui = self.config.get("ui") or {}
                    self.tls_ctx.load_cert_chain(ui["tls_cert"], ui["tls_key"])
                    log.info("TLS certificate renewed and reloaded")
        except Exception:  # pragma: no cover
            log.exception("Scheduler")
        try:
            self.remote_retry()
        except Exception:  # pragma: no cover
            log.exception("Remote access")
        try:
            self.heartbeat()
            if (self.config.get("schedule") or {}).get("automatic", True):
                self.capture()
        except Exception:  # pragma: no cover
            log.exception("Quick capture")
        self._write_watch_alive()                    # what waits could not be written before: its look runs (written once MoneyMoney does)
        self.stop.wait(self._next_look())
        return False

    # -- Daten fuer die Oberflaeche ---------------------------------------
    def plan_all(self) -> dict:
        plan = self.store.load("plan.json", {}) or {}
        if not isinstance(plan, dict) or not isinstance(plan.get("areas"), dict):
            return {"areas": {}}
        return plan

    def plan_for(self, bereich: str) -> dict:
        plan = (self.plan_all().get("areas") or {}).get(bereich)
        return plan if isinstance(plan, dict) else {}

    # -- Kategorien: MoneyMoney ist massgeblich, Kontor traegt dort ein -------------------
    @property
    def categories_raw(self) -> list:
        """MoneyMoney's categories (export_categories, with paths)."""
        return self._categories_raw

    @categories_raw.setter
    def categories_raw(self, cats: list) -> None:
        self._categories_raw = cats
        self._categories_rev = getattr(self, "_categories_rev", 0) + 1          # (what rests on them is worked out anew: keep)
        categorize.set_standard(cats)              # its default category ("Unkategorisiert") counts as none

    @staticmethod
    def mm_write_allowed(local: bool) -> bool:
        """Your assignment goes into MoneyMoney when asked from the Mac itself (from elsewhere: remembered, written at the next
        sync at the Mac). Assigning is the release: nothing is written that you did not assign in Kontor."""
        return local

    def mm_ready(self) -> bool:
        """Is MoneyMoney running right now (what waits is written at once; else as soon as it runs)? Only a look at its process."""
        return is_running()

    def log_categories(self, written: List[Dict[str, Any]]) -> None:
        """Kontor's log of what it entered in MoneyMoney (mm_categories.remember) -- kept while writing, part by part -- and the
        journal. From here on they count as answered: stopped in the middle, the next sync finds only the others (settle_tried)."""
        def keep(cur: dict) -> None:
            mm_categories.remember(cur, written)
            mm_categories.answered(cur, [w["id"] for w in written])
        self.store.update("state.json", keep, {})
        self._note_categories(written)

    def unlog_categories(self, written: List[Dict[str, Any]]) -> None:
        """Taken back in MoneyMoney: out of that log, and into the journal."""
        def keep(cur: dict) -> None:
            mm_categories.forget(cur, {str(w["id"]) for w in written})
            mm_categories.answered(cur, [w["id"] for w in written])
        self.store.update("state.json", keep, {})
        self._note_categories(written, back=True)

    def _note_categories(self, written: List[Dict[str, Any]], back: bool = False) -> None:
        """The journal's entries for these (a rule by what it is called now)."""
        def named(rid: str) -> str:
            r = next((r for r in category_rules.listed(self.store.load_shared(categorize.FILE, {}) or {}) if r["id"] == rid), None)
            return (r["p"].get("name") or r["name"]) if r is not None else ""

        def entries() -> List[dict]:
            idx = mm_categories.index(self.categories_raw)
            return journal.categories(written, back, named, next((p for p, c in idx.items() if c["default"]), ""))
        journal.note(self.store, entries)

    def tried_categories(self, tried: List[Dict[str, Any]], undo: bool = False, done: Iterable[int] = ()) -> None:
        """A category sent to MoneyMoney without an answer in time (mm_categories.write: tried): kept, with the category from
        before and the transaction -- MoneyMoney may carry it out all the same (a dialog was open there). The next sync reads
        the transaction again (settle_tried): entered after all, it is logged like any other, to be seen under Eingetragen and
        taken back, instead of being cleared away unseen. done: kept before they were sent (a rule's), answered by now."""
        gone = {str(i) for i in done}

        def keep(cur: dict) -> None:
            mm_categories.answered(cur, gone)
            if tried:
                mm_categories.note_tried(cur, tried, undo)
        if tried or gone:
            self.store.update("state.json", keep, {})

    def settle_tried(self) -> int:
        """At the sync, before what waits is written: what became of the categories MoneyMoney did not answer in time. Entered
        after all (it shows exactly that category for that very transaction): into Kontor's log -- a taking back: out of it --
        and into what Kontor holds. Nothing is written into MoneyMoney here. Returns how many were entered after all."""
        tried = (self.store.load_shared("state.json", {}) or {}).get(mm_categories.TRIED_KEY) or {}
        if not tried or self.ledger is None:
            return 0
        try:
            bridge = self.bridge_factory(False)
        except MoneyMoneyError:
            return 0                                     # MoneyMoney not there: next time
        done, settled = mm_categories.settle_tried(bridge, self.ledger, dict(tried))

        def keep(st: dict) -> None:
            mm_categories.answered(st, settled)
            mm_categories.remember(st, [w for w in done if not w["undo"]])
            mm_categories.forget(st, [w["id"] for w in done if w["undo"]])
        if done or settled:
            self.store.update("state.json", keep, {})
            self._note_categories([w for w in done if not w["undo"]])
            self._note_categories([w for w in done if w["undo"]], back=True)
        self.hold_categories(done)
        if done:
            log.info("%d categor(y/ies) entered by MoneyMoney after no answer in time: in the log now", len(done))
        return len(done)

    def categories_now(self) -> Dict[str, str]:
        """MoneyMoney's categories by their id: where each is now (its canonical path) -- to follow one renamed or moved there."""
        return {c["uuid"]: p for p, c in mm_categories.index(self.categories_raw).items() if c["uuid"]}

    def hold_categories(self, got: List[Dict[str, Any]], led: Optional[Ledger] = None) -> None:
        """Categories as MoneyMoney shows them right now -- written by Kontor, or read fresh just before writing -- into what
        Kontor holds (got: [{id, new: canonical path}]; led: the state they were checked against, when it is no longer the one in
        use). An older transaction a quick sync does not read again would show the old one for days. Remembered for a while as
        well: a sync that read MoneyMoney before and takes its state over after would bring the old one back (categories_since)."""
        idx = mm_categories.index(self.categories_raw)
        got = [{"id": g["id"], "new": g["new"]} for g in got if g.get("new") in idx]
        if not got:
            return
        now = time.time()
        self._cat_held = [e for e in getattr(self, "_cat_held", []) if e[0] > now - 3600] + [(now, g) for g in got]
        for x in ([led] if led is not None else []) + ([self.ledger] if self.ledger is not None and self.ledger is not led else []):
            mm_categories.apply_to_ledger(x, idx, got)
        self._held_changed()

    def _held_changed(self) -> None:
        """What Kontor holds got a category Kontor entered (or saw fresh): its fingerprint follows, here and in the cache --
        it said "as read", so a sync that found MoneyMoney without that category again (taken back there by hand, nothing else
        changed) took what it read for what Kontor held, and Kontor went on showing the category."""
        from core import fingerprint
        self._list_cat = None                            # (the list of transactions looks at the categories again)
        if self.ledger is not None:
            self.ledger.fp = fingerprint(self.ledger)
            self._save_ledger_cache(self.ledger, force=True)

    def categories_since(self, t0: float) -> None:
        """After a state read from `t0` on was taken over (set_ledger): the categories Kontor entered or saw in MoneyMoney since
        then are put on it as well -- that state may have been read before they were there (you assigned beside a running sync)."""
        got = [g for at, g in getattr(self, "_cat_held", []) if at >= t0]
        idx = mm_categories.index(self.categories_raw)
        got = [g for g in got if g["new"] in idx]
        if got and self.ledger is not None:
            mm_categories.apply_to_ledger(self.ledger, idx, got)
            self._held_changed()
            self.request_rebuild("categories entered meanwhile")

    def categories_written(self, rule: str = "") -> dict:
        """What Kontor entered in MoneyMoney (its log), newest first, with the transaction and whether it can be taken back:
        MoneyMoney still shows Kontor's category (as last read), the transaction is in what Kontor reads and no newer change of
        yours waits for it ("waits"). Before them what still waits to be written ("pending": an assignment, a conflict solved
        your way, a taking back -- "back") with what MoneyMoney showed when you decided ("old") and what goes in ("new"; ''
        none): to be withdrawn as long as it waits. Each with the rule of yours that entered it (category_rules; rules: their
        names) -- rule: only what this one did, however much there is."""
        own = (self.store.load_shared("state.json", {}) or {}).get(mm_categories.LOG_KEY) or {}
        kat = categorize.load(self.store)
        by_id = {t.id: t for t in self.ledger.txs if t.id > 0} if self.ledger is not None else {}
        accs = self.ledger.accounts if self.ledger is not None else {}

        def tx(t) -> dict:
            return {"date": t.booking_date.isoformat() if t is not None else None, "name": t.name if t is not None else "",
                    "amount": t.amount if t is not None else None, "account": accs[t.account_uuid].name if t is not None and t.account_uuid in accs else "",
                    "currency": self.currency_of(t.account_uuid) if t is not None else ""}
        waits, pend = set(), []
        for tid, z in kat["assignment"].items():
            if not categorize.waiting(z):
                continue
            t = by_id.get(int(tid)) if str(tid).lstrip("-").isdigit() else None
            waits.add(str(tid))
            pend.append(dict({"id": int(tid) if str(tid).lstrip("-").isdigit() else 0, "time": z.get("time"), "old": categorize.expected(z),
                              "new": categorize.target(z), "pending": True, "back": bool(z.get("undo")), "undo": False, "waits": False, "rule": z.get("r") or None,
                              "now": categorize.mm_of(t) if t is not None else None}, **tx(t)))
        pend.sort(key=lambda x: x["time"] or "", reverse=True)
        out = []
        for tid, e in sorted(own.items(), key=lambda kv: kv[1].get("time") or "", reverse=True):
            t = by_id.get(int(tid)) if str(tid).lstrip("-").isdigit() else None
            now = categorize.mm_of(t) if t is not None else None
            out.append(dict({"id": int(tid), "time": e.get("time"), "old": e.get("old") or "", "new": e.get("new") or "", "now": now,
                             "waits": str(tid) in waits, "pending": False, "back": False, "rule": e.get("r") or None,
                             "undo": t is not None and bool(now) and now == mm_categories.own_category(own, t) and str(tid) not in waits}, **tx(t)))
        if rule:
            pend, out = [x for x in pend if x["rule"] == rule], [x for x in out if x["rule"] == rule]
        return {"items": (pend + out)[:2000], "total": len(out), "pending": len(pend), "mm_running": self.mm_ready(),
                "rules": {r["id"]: r["name"] for r in category_rules.listed(kat)}}

    def categories_conflicts(self) -> dict:
        """Kategorisieren -> Konflikte: your assignment waited, MoneyMoney has another category now (set by hand there meanwhile)
        -- newest first, with the transaction, MoneyMoney's category as last read and yours."""
        kat = categorize.load(self.store)
        categorize.follow_renamed(kat, self.categories_now())          # (your category renamed in MoneyMoney since: shown as it is called now)
        by_id = {t.id: t for t in self.ledger.txs if t.id > 0} if self.ledger is not None else {}
        accs = self.ledger.accounts if self.ledger is not None else {}
        out = []
        for tid, c in sorted(categorize.open_conflicts(kat, self.ledger).items(), key=lambda kv: kv[1].get("time") or "", reverse=True):
            t = by_id[int(tid)]
            out.append({"id": int(tid), "time": c.get("time"), "mine": c.get("k") or "", "mm": categorize.mm_of(t),
                        "date": t.booking_date.isoformat(), "name": t.name, "purpose": t.purpose, "amount": t.amount,
                        "currency": self.currency_of(t.account_uuid), "account": accs[t.account_uuid].name if t.account_uuid in accs else ""})
        return {"items": out[:2000], "total": len(out)}

    def undo_categories(self, ids: List[int]) -> dict:
        """Take back what Kontor entered (under categorize.LOCK): each transaction gets the category it had before (none: MoneyMoney's
        default category) -- read fresh just before, and only where MoneyMoney still shows Kontor's category (anything else is
        reported, nothing changed there). Done ones leave the log."""
        out: Dict[str, Any] = {"undone": 0, "changed": 0, "error": 0, "open": 0, "undone_ids": []}
        led = self.ledger
        if led is None:
            raise ValueError(tr("s_noch_kein_lauf_moneymoney_lesen"))
        own = (self.store.load_shared("state.json", {}) or {}).get(mm_categories.LOG_KEY) or {}
        idx = mm_categories.index(self.categories_raw)
        std = next((p for p, c in idx.items() if c["default"]), None)
        by_id = {t.id: t for t in led.txs if t.id > 0}
        items = []
        for i in ids:
            e = own.get(str(i))
            if e is None or i not in by_id:
                out["error"] += 1
                continue
            back = categorize.norm_cat(e.get("old") or "") or std
            if not back:
                out["error"] += 1
                continue
            items.append({"id": i, "new": back, "old": categorize.norm_cat(e.get("new") or ""), "overwrite": False})
        if items:
            back_of = {it["id"]: it["new"] for it in items}
            try:                                          # no bridge at all (MoneyMoney not there): nothing is taken back, and said
                bridge = self.bridge_factory(False)
            except MoneyMoneyError as e:
                raise ValueError(tr("s_mm_nicht_erreichbar_nichts") + " (%s)" % e)
            res = mm_categories.write(bridge, led, items, idx, own, allow_default=True, only_own=True,
                                      log_written=self.unlog_categories)
            self.tried_categories(res["tried"], undo=True)
            done = res["written"]
            self.hold_categories(done + [{"id": i, "new": back_of[i]} for i in res["equal"]] + [{"id": f["id"], "new": f["mm"]} for f in res["foreign"]], led)
            out["undone"] = len(done) + len(res["equal"])
            out["undone_ids"] = [w["id"] for w in done] + list(res["equal"])
            if res["equal"]:
                self.store.update("state.json", lambda cur: mm_categories.forget(cur, {str(i) for i in res["equal"]}), {})
            out["changed"] = len(res["foreign"])
            out["error"] += len(res["error"]) + len(res["waiting"]) + len(res.get("open") or [])
            out["open"] = len(res.get("open") or [])             # not tried: MoneyMoney not reachable or stopped
            if res.get("abort"):
                log.info("Taking back categories: MoneyMoney stopped after %d", len(done))
        log.info("Categories taken back in MoneyMoney: %d (changed there meanwhile: %d, not possible: %d)", out["undone"], out["changed"], out["error"])
        return out

    def category_hints(self, kat: dict, area_of: Dict[str, str], roles: Dict[str, str]) -> "categorize.Hints":
        """What the suggestions under Kategorisieren are made of (categorize.Hints) -- kept, made anew when the transactions, your
        assignments, MoneyMoney's categories, the cash flow positions, the areas, the accounts' positions or the transfers the
        report paired changed (a booking it paired is no other's counter-booking). Only categories that exist in MoneyMoney are
        suggested (all while none are known); a counter-booking can be on a bank account or an account kept by hand."""
        transfer, is_transfer = transfer_category(self)
        idx = mm_categories.index(self.categories_raw)
        ok = {p for p in idx if mm_categories.assignable(idx, p) is None} if idx else None
        accs = self.ledger.accounts
        counter = {u for u, r in roles.items() if r == "cash" or (r != "ignore" and u in accs and accs[u].offline)}
        key = (id(self.ledger), hash(tuple((t.id, t.mm_category_path, t.amount, t.booked) for t in self.ledger.txs)),
               hash(categorize.paired(self.ledger)), json.dumps(
            [kat.get("assignment"), None if ok is None else sorted(ok), transfer, area_of, sorted(counter), sorted(categorize.STANDARD),
             self.config.get("cashflow") or {}], sort_keys=True, default=str))
        from report import POS, position_of
        sections: Dict[str, bool] = {}

        def everyday(path: str) -> bool:                 # income or spending in the cash flow (not saving, repayment, transfer ...)
            if path not in sections:
                sections[path] = (POS.get(position_of(path, self.config, {})[0]) or ("",))[0] in ("income", "expenses")
            return sections[path]
        with self._hints_lock:                           # (made once: a page asking while the background makes them, waits for them)
            cached = getattr(self, "_hints", None)
            if cached and cached[0] == key:
                return cached[1]
            hints = categorize.Hints(kat, self.ledger, area_of, counter, ok, transfer, is_transfer, everyday)
            self._hints = (key, hints)
        return hints

    def tx_meaning(self) -> Optional["categorize.Meaning"]:
        """For suggestions by meaning: the embeddings of transactions' texts the assistant made (only read, never made here) --
        None while the assistant is off or may not read transactions (then they do not exist either)."""
        try:
            if not assistant_mod.settings(self.config)["enabled"]:
                return None
            got = self.assistant.tx_meaning()
        except Exception as e:
            log.warning("Categories: no suggestions by meaning (%s)", type(e).__name__)
            return None
        if not got:
            return None
        if getattr(self, "_mean_cache", None) is None:
            self._mean_cache: dict = {}                  # the counterparties' embeddings, kept across your assignments (categorize.Hints._means)
        return categorize.Meaning(got[0], got[1], self._mean_cache)

    def rule_proposals(self, kat: dict) -> List[dict]:
        """Rules worth having (categorize.rule_proposals), only for categories that exist in MoneyMoney -- not where a rule of yours
        says it already (category_rules)."""
        if self.ledger is None:
            return []
        own = (self.store.load_shared("state.json", {}) or {}).get(mm_categories.LOG_KEY) or {}
        idx = mm_categories.index(self.categories_raw)
        ok = {p for p in idx if mm_categories.assignable(idx, p) is None}
        area_of = {a.uuid: str(b["id"]) for b in bereiche_for(self.ledger, self.config) for a in b["leaves"]}
        key = (id(self.ledger), hash(tuple((t.id, t.category_path) for t in self.ledger.txs)), json.dumps(
            [own, kat.get("assignment"), kat.get("rule_done"), sorted(ok), kat.get("auto"), area_of], sort_keys=True, default=str))
        with self._proposals_lock:                       # (as the hints)
            cached = getattr(self, "_proposals", None)
            if cached and cached[0] == key:
                return cached[1]
            res = categorize.rule_proposals(kat, self.ledger, own, ok)
            rules = category_rules.listed(kat)
            if rules:
                by_id = {t.id: t for t in self.ledger.txs if t.id > 0}
                res = [p for p in res if not category_rules.covered(rules, p, by_id, area_of)]
            self._proposals = (key, res)
        return res

    # -- rules of yours that assign by themselves (category_rules) ---------------------------------------------------------
    @staticmethod
    def area_of(led: Ledger, cfg: dict) -> Dict[str, str]:
        """Each account's area."""
        return {a.uuid: str(b["id"]) for b in bereiche_for(led, cfg) for a in b["leaves"]}

    def _rules_ask(self, led: Optional[Ledger] = None) -> dict:
        """What the rules are looked at with: the bank accounts, each account's area, MoneyMoney's categories and their ids."""
        idx, led, cfg = mm_categories.index(self.categories_raw), led or self.ledger, self.config
        return dict(banks=bank_accounts(account_roles(led, cfg)), area_of=self.area_of(led, cfg),
                    usable={p for p in idx if mm_categories.assignable(idx, p) is None}, ids_of={p: c["uuid"] for p, c in idx.items() if c["uuid"]})

    def apply_rules(self) -> int:
        """Let your category rules enter what is due (_apply_rules). Returns how many."""
        return self._apply_rules() or 0

    def _apply_rules(self, after_report: bool = False) -> Optional[int]:
        """The rules you confirmed (Kategorisieren -> Regeln), after every report -- it says which bookings are transfers: what
        matches one and has no category gets its category, waiting like an assignment of yours (written in the background, only
        where MoneyMoney shows none; seen under Eingetragen with the rule, taken back there). Each transaction at most once. Only
        with a whole report of exactly what Kontor holds now, no other one under way: before, a transfer that just came looks like
        any payment (rule_change and rule_keep ask for a report then; the rules run after it). after_report: called at its end.
        Returns how many -- None: they could not look yet, it stays due."""
        led, ready = self.ledger, self._rules_ready
        if led is None or not self.store.is_open:
            return None
        if not any(r["on"] for r in category_rules.listed(categorize.load(self.store))):
            self._rules_rest, self.rules_due = 0, False
            return 0
        if not self.categories_raw:
            return None
        with self.rebuild_cv:
            if self.rebuild_pending or (self.rebuild_running and not after_report) or ready is None or ready[0] is not led:
                return None
            self.rules_due = False                       # (what comes from here on sets it again)
        try:
            return self._enter_by_rules(led, ready[1])
        except Exception:                                # (a file that does not open, a full disk: the next sync tries again)
            self.rules_due = True
            raise

    def _rules_look(self) -> None:
        """How many of your rules rest (said under Offenes) -- only looked at: nothing is entered, nothing kept."""
        if self.ledger is None or not self.categories_raw or not self.store.is_open:
            return
        kat = categorize.load(self.store)
        on = [r["id"] for r in category_rules.listed(kat) if r["on"]]
        if on:
            categorize.follow_renamed(kat, self.categories_now())
            now = category_rules.look(kat, self.ledger, **self._rules_ask())
        self._rules_rest = sum(1 for i in on if now[i]["rest"])

    def _rules_catch_up(self) -> None:
        """What came with a look from another device, or could not be entered then: your rules' turn at a sync of the Mac that found
        nothing new -- after a report of its own if they need one. Whatever fails here never fails the sync."""
        try:
            if self._apply_rules() is None and self.store.is_open and self.categories_raw:
                self.request_rebuild("rules for categories", rules=True)
        except Exception:
            log.exception("Category rules")

    def _enter_by_rules(self, led: Ledger, areas: Dict[str, str]) -> Optional[int]:
        """_apply_rules, once they may look: on this ledger, with the accounts' areas its report was built with."""
        n = 0
        with categorize.LOCK:
            kat = categorize.load(self.store)
            moved = categorize.follow_renamed(kat, self.categories_now())
            ask = self._rules_ask(led)
            if ask["area_of"] != areas:                  # (an account changed its area since: another report is on its way)
                self.rules_due = True
                return None
            now = category_rules.look(kat, led, **ask)
            self._rules_rest = sum(1 for r in category_rules.listed(kat) if r["on"] and now[r["id"]]["rest"])
            by_id = {t.id: t for t in led.txs if t.id > 0}
            ran, seen = category_rules.due(kat, now), copy.copy(kat.get("rules_seen"))
            category_rules.touch(kat, [by_id[i] for i in {i for x in now.values() for i in x["had"]}], room=True)      # (emptied later, it stays empty)
            moved = moved or kat["rules_seen"] != seen
            for r, ids in ran:
                n += categorize.set_waiting(kat, ids, r["k"], only_empty=True, by_id=by_id, cat_id=r["u"] or ask["ids_of"].get(r["k"]) or "", rule=r["id"])
                category_rules.touch(kat, [by_id[i] for i in ids])
            if n or moved:
                categorize.save(self.store, kat)
        if n:
            log.info("Rules for categories: %d transaction(s) assigned by %d rule(s)", n, len(ran))
            self.write_waiting()
            self.request_rebuild("rules for categories", rules=True)
        return n

    def rules_view(self) -> dict:
        """Kategorisieren -> Regeln: your rules (what they match, how they stand, what they entered) and the proposals -- each with the
        rule Kontor would run itself ("auto": what it matches, where, what it would enter now; None: only the expression for
        MoneyMoney)."""
        if self.ledger is None:
            return {"proposals": [], "rules": []}
        kat = categorize.load(self.store)
        categorize.follow_renamed(kat, self.categories_now())
        ask, props = self._rules_ask(), self.rule_proposals(kat)
        drafts: Dict[str, dict] = {}
        for i, p in enumerate(props):
            r = category_rules.draft(p, self.ledger, ask["area_of"], ask["ids_of"].get(p["category"]) or "")
            if r is not None:
                drafts[p["key"]] = dict(r, id="%012x" % i)          # (an id of its own while it is looked at)
        rules = category_rules.listed(kat)
        now = category_rules.look(kat, self.ledger, drafts=drafts.values(), **ask)
        drafts = {k: r for k, r in drafts.items() if not now[r["id"]]["rest"]}          # (one that would rest at once is no rule to offer)
        by_id = {t.id: t for t in self.ledger.txs if t.id > 0}
        names = {str(b["id"]): b["name"] for b in bereiche_for(self.ledger, self.config)}
        own = (self.store.load_shared("state.json", {}) or {}).get(mm_categories.LOG_KEY) or {}
        entered: Dict[str, List[str]] = {}
        for e in own.values():
            if e.get("r"):
                entered.setdefault(e["r"], []).append(e.get("time") or "")
        waits = Counter(z.get("r") for z in kat["assignment"].values() if categorize.waiting(z) and z.get("r"))

        def rows(ids: List[int]) -> List[dict]:
            got = sorted((by_id[i] for i in ids if i in by_id), key=lambda t: (t.booking_date, t.id), reverse=True)[:RULE_ROWS]
            return [{"id": t.id, "date": t.booking_date.isoformat(), "name": t.name, "purpose": t.purpose, "amount": t.amount,
                     "currency": (self.ledger.accounts[t.account_uuid].currency or "EUR") if t.account_uuid in self.ledger.accounts else "EUR",
                     "category": categorize.effective(kat, t)[0]} for t in got]

        def shown(r: dict) -> dict:
            s = now[r["id"]]
            return dict(self._rule_said(r, names), hits=s["hits"], open=len(s["open"]), rest=s["rest"], clash=len(s["clash"]), split=len(s["split"]),
                        rows=rows(s["open"]), other=rows(s["clash"]), sig=category_rules.sig(r, s))
        return {"rules": [dict(shown(r), id=r["id"], category=r["k"], made=r["made"], on=r["on"], entered=len(entered.get(r["id"], [])),
                               waiting=waits.get(r["id"], 0), last=max(entered.get(r["id"], []), default="")) for r in rules],
                "proposals": [dict({k: v for k, v in p.items() if k not in ("p", "mine")}, auto=shown(drafts[p["key"]]) if p["key"] in drafts else None)
                              for p in props]}

    @staticmethod
    def _rule_said(r: dict, names: Dict[str, str]) -> dict:
        """What a rule matches, as the pages say it (krText in app.js)."""
        p = r["p"]
        return {"name": p.get("name") or r["name"], "more": bool(p.get("more") or p.get("iban")), "iban": p.get("iban") or "", "words": p.get("purpose") or [],
                "sign": p.get("sign") or 0, "areas": [names[a] for a in r["areas"] if a in names]}

    def rule_for(self, ids: List[int], path: str) -> dict:
        """The rule that does from now on what the assistant's card does for these transactions ("always", said by the user): found as
        the proposals under Kategorisieren -> Regeln are -- as if they were assigned already, one is enough --, so it catches nothing
        of another category and is as narrow. {"rule": ..., "said": what it matches, for the card, "more": what it would enter now
        beside them} or {"why": "there" / "unsafe"}. Nothing is changed."""
        if self.ledger is None:
            return {"why": "unsafe"}
        path, by_id = categorize.norm_cat(path), {t.id: t for t in self.ledger.txs if t.id > 0}
        kat = categorize.load(self.store)
        categorize.follow_renamed(kat, self.categories_now())
        ask, as_if = self._rules_ask(), dict(copy.deepcopy(kat), rule_done=[])
        categorize.set_waiting(as_if, ids, path, only_empty=True, by_id=by_id)
        own = (self.store.load_shared("state.json", {}) or {}).get(mm_categories.LOG_KEY) or {}
        p = next((x for x in categorize.rule_proposals(as_if, self.ledger, own, {path} & ask["usable"], limit=len(by_id) + 1, least=1) if set(ids) <= set(x["mine"])), None)
        if p is not None and category_rules.covered([r for r in category_rules.listed(kat) if r["on"]], p, by_id, ask["area_of"]):
            return {"why": "there"}
        r = category_rules.draft(p, self.ledger, ask["area_of"], ask["ids_of"].get(path) or "") if p is not None else None
        now = category_rules.look(kat, self.ledger, drafts=[r], **ask)[r["id"]] if r is not None else {"rest": "gone"}
        if r is None or now["rest"]:
            return {"why": "unsafe"}
        if now["against"]:                               # (another rule of yours wants the same elsewhere: together they enter nothing)
            return {"why": "against"}
        return {"rule": dict(r, p=category_rules.pattern(r["p"])), "said": self._rule_said(r, {str(b["id"]): b["name"] for b in bereiche_for(self.ledger, self.config)}),
                "more": [{"id": i, "account": self.ledger.accounts[by_id[i].account_uuid].name if by_id[i].account_uuid in self.ledger.accounts else "", "date": by_id[i].booking_date.isoformat(), "purpose": by_id[i].purpose, "amount": by_id[i].amount, "currency":
                          (self.ledger.accounts[by_id[i].account_uuid].currency or "EUR") if by_id[i].account_uuid in self.ledger.accounts else "EUR"}
                         for i in now["open"] if i not in set(ids)]}

    def rule_keep(self, rule: dict) -> dict:
        """The rule of the assistant's card, after your click on it and what it assigned: nothing may be left that the rule would enter or
        rest over -- what came since the card was not on it, then there is no rule (ValueError: said on the card). Returns its id, the
        rules of that kind as they stood before, and itself as it is now -- for rule_back."""
        with categorize.LOCK:
            kat = categorize.load(self.store)
            categorize.follow_renamed(kat, self.categories_now())
            now = category_rules.look(kat, self.ledger, drafts=[copy.deepcopy(rule)], **self._rules_ask())[rule["id"]] if self.ledger is not None else {"rest": "gone"}
            if now["rest"] or now["open"] or now["against"]:
                raise ValueError(tr("s_kr_karte_geaendert"))
            before = [r for r in category_rules.listed(kat) if r["p"] == rule["p"] and r["k"] == rule["k"]]
            try:
                rid = category_rules.add(kat, rule)
            except ValueError as e:
                raise ValueError(tr(str(e))) from None
            categorize.save(self.store, kat)
        self._note_rule("new", rule)
        log.info("Rules for categories: %s", "added")
        if not self.apply_rules():
            self.request_rebuild("rules for categories", rules=True)
        return {"id": rid, "before": before, "after": next(r for r in category_rules.listed(kat) if r["id"] == rid)}

    def _note_rule(self, what: str, r: Optional[dict], by: str = "you") -> None:
        if r:
            journal.note(self.store, lambda: journal.rule(what, r["p"].get("name") or r["name"], r["k"], by))

    def rule_back(self, was: dict) -> None:
        """The card taken back: its rule is gone again, with what of it still waits -- or as it stood before."""
        with categorize.LOCK:
            kat = categorize.load(self.store)
            mine = lambda: next((r for r in category_rules.listed(kat) if r["id"] == str(was.get("id") or "")), None)
            stood = copy.deepcopy(mine())
            category_rules.back(kat, str(was.get("id") or ""), was.get("before") or [], was.get("after"))
            taken = mine() != stood                       # (one confirmed for more areas since is yours: it stays)
            categorize.save(self.store, kat)
        if taken:
            self._note_rule("back", was.get("after"))
        log.info("Rules for categories: %s", "removed")
        self.request_rebuild("rules for categories", rules=True)

    def rule_change(self, body: dict) -> dict:
        """A click under Kategorisieren -> Regeln: a proposal confirmed (add: its key -- looked up among Kontor's own proposals, the
        page never says what a rule matches), a rule switched, let go on over its exceptions, or removed. Whatever lets a rule enter
        something (add, on, go_on) comes with the sign of what the page showed (sig): other transactions, areas or words by now, and it
        is refused -- to be looked at again. What is due is entered at once."""
        if self.ledger is None:
            raise ValueError(tr("s_noch_kein_lauf_moneymoney_lesen"))
        rid = str(body.get("id") or "")
        with categorize.LOCK:
            kat = categorize.load(self.store)
            categorize.follow_renamed(kat, self.categories_now())
            ask = self._rules_ask()

            def as_shown(r: Optional[dict], drafts: Tuple[dict, ...] = ()) -> dict:
                now = category_rules.look(kat, self.ledger, drafts=drafts, **ask)[r["id"]] if r is not None else None
                if now is None:
                    raise ValueError(tr("s_kr_unbekannt"))
                if body.get("sig") != category_rules.sig(r, now):
                    raise ValueError(tr("s_kr_geaendert"))
                return now
            mine = copy.deepcopy(next((r for r in category_rules.listed(kat) if r["id"] == rid), None))
            new = True                                    # (switched on once more, nothing new to let pass: nothing happened, nothing noted)
            if body.get("add"):
                p = next((x for x in self.rule_proposals(kat) if x["key"] == str(body["add"])), None)
                r = category_rules.draft(p, self.ledger, ask["area_of"], ask["ids_of"].get(p["category"]) or "") if p is not None else None
                as_shown(r, (r,) if r is not None else ())
                try:
                    rid = category_rules.add(kat, r)
                except ValueError as e:
                    raise ValueError(tr(str(e))) from None
                mine = r
            elif body.get("remove") is True:
                ok = category_rules.remove(kat, rid)
            elif body.get("go_on") is True:
                clash = as_shown(mine)["clash"]
                ok = category_rules.go_on(kat, rid, clash)
                new = mine is not None and not set(clash) <= set(mine["fine"])
            elif isinstance(body.get("on"), bool):
                if body["on"] and mine is not None and not mine["on"]:
                    as_shown(mine)
                ok = category_rules.switch(kat, rid, body["on"])
                new = mine is not None and mine["on"] != body["on"]
            else:
                raise ValueError(tr("s_kr_unbekannt"))
            if not body.get("add") and not ok:
                raise ValueError(tr("s_kr_unbekannt"))
            categorize.save(self.store, kat)
        if new:
            self._note_rule("new" if body.get("add") else "removed" if body.get("remove") is True else "goes_on" if body.get("go_on") is True else "on" if body["on"] else "off", mine)
        log.info("Rules for categories: %s", "added" if body.get("add") else "removed" if body.get("remove") is True else "goes on" if body.get("go_on") is True
                 else "on" if body["on"] else "off")
        n = self.apply_rules()
        if not n:
            self.request_rebuild("rules for categories", rules=True)          # (withdrawn: the figures follow; not known yet what is a transfer: looked at after the report)
        return {"ok": True, "id": rid, "entered": n}

    def write_waiting(self) -> None:
        """Write what waits, in the background (a thread of its own, one at a time): you go on working meanwhile. Asked again
        while it writes, it goes once more after that. MoneyMoney not reachable: written within seconds of it running unlocked
        (_write_watch), at the latest with the next sync."""
        self._write_due = True
        with self._writer_guard:
            if self._writer_on:
                return
            self._writer_on = True
        threading.Thread(target=self._writer, name="kontor-mm-write", daemon=True).start()

    def _writer(self) -> None:
        try:
            while True:
                with self._writer_guard:
                    if not self._write_due:
                        self._writer_on = False
                        return
                    self._write_due = False
                try:
                    res = self.flush_pending_categories()
                    self._name_dropped({}, True)
                    if res["written"]:
                        self.relearn()
                        if self.config.get("dry_run", True):
                            replan_waiting(self, now=False)          # (what rests on a category -- a value, interest -- is proposed at once)
                except Exception:  # pragma: no cover - the service keeps running
                    log.exception("Writing categories")
                try:
                    self.flush_by_hand()
                except Exception:  # pragma: no cover - the service keeps running
                    log.exception("Bookings by hand that wait")
        except BaseException:  # pragma: no cover
            with self._writer_guard:
                self._writer_on = False
            raise

    def _write_later(self, waits_for: Optional[str], anew: bool = False) -> None:
        """What waits could not be written. MoneyMoney not running or locked (waits_for "start"): written as soon as it runs
        unlocked -- within seconds of opening it, not only at the scheduler's next look; it ran and did not answer (a dialog open
        there): again after WRITE_RETRY -- also a booking by hand after categories in the same round (else asked every WRITE_LOOK
        seconds beside that dialog); anew: the round's first. A light look of its own (_write_watch) while anything waits so."""
        with self._writer_guard:
            due, first = time.time() + (0 if waits_for == "start" else WRITE_RETRY), anew or self._write_retry is None
            self._write_waits_for = waits_for if first or waits_for != "start" else self._write_waits_for
            self._write_retry = due if first else max(self._write_retry, due)
            if self._watch_on:
                return
            self._watch_on = True
        threading.Thread(target=self._write_watch, name="kontor-mm-watch", daemon=True).start()

    def _write_watch(self) -> None:
        """Every WRITE_LOOK seconds: is it time, does MoneyMoney run (its process only), is it unlocked (asked at most every
        WRITE_UNLOCK_LOOK seconds, only while it runs; locked for long, less often: WRITE_UNLOCK_SLOW)? Then what waits is
        written (write_waiting). Never during a sync (it writes what waits at its end), never while Kontor is locked. Ends once
        nothing waits to be tried again."""
        locked_since = None
        try:
            while not self.stop.wait(WRITE_LOOK):
                with self._writer_guard:
                    if self._write_retry is None:
                        self._watch_on = False
                        return
                due = self._write_retry
                if due is None or time.time() < due or self.running or not self.store.is_open or not self.mm_ready():
                    locked_since = None
                    continue
                slow, every = WRITE_UNLOCK_SLOW
                if self.moneymoney_gesperrt(max_age=every if locked_since is not None and time.time() - locked_since > slow
                                            else WRITE_UNLOCK_LOOK) is True:
                    locked_since = locked_since or time.time()
                    continue
                locked_since = None
                self._write_retry = None
                self.write_waiting()
        except Exception:  # pragma: no cover - the scheduler starts it again (_write_watch_alive)
            log.exception("Waiting categories: look whether MoneyMoney runs")
        with self._writer_guard:
            self._watch_on = False

    def _write_watch_alive(self) -> None:
        """The scheduler: something waits to be tried again, but nothing looks (_write_watch fell over) -- it looks again. Once
        after the start (an update, the Mac started anew), as soon as Kontor's data are read: what waited before is looked after
        the same way -- written within seconds of MoneyMoney running unlocked, not only at the next sync."""
        if not self._write_boot and self._write_retry is None and self.store.is_open and self.ledger is not None:
            self._write_boot = True
            try:
                waits = self._by_hand_todo() \
                    or any(categorize.waiting(z) for z in categorize.load(self.store)["assignment"].values())
            except Exception as e:  # pragma: no cover - the next sync writes it
                log.debug("Waiting categories not looked at (%s)", type(e).__name__)
                waits = False
            if waits:
                self._write_later("start")
                return
        if self._write_retry is not None and not self._watch_on:
            with self._writer_guard:
                if self._watch_on:
                    return
                self._watch_on = True
            threading.Thread(target=self._write_watch, name="kontor-mm-watch", daemon=True).start()

    def warm_categories(self) -> None:
        """After a change (an assignment, a sync, a new report): what Kategorisieren shows is worked out in the background --
        the suggestions, the list as the page last asked for it, the rule proposals, the doubts -- so the page opens at once
        (each kept while nothing it rests on changes) -- and the first page's reminders and dates. One at a time; asked again meanwhile, once more after it."""
        with self._warm_guard:
            self._warm_due = True
            if self._warm_on:
                return
            self._warm_on = True
        threading.Thread(target=self._warm, name="kontor-categorize", daemon=True).start()

    def _warm(self) -> None:
        while True:
            with self._warm_guard:
                if not self._warm_due:
                    self._warm_on = False
                    return
                self._warm_due = False
            try:
                self.writing_done(WRITER_FIRST)
                if self.ledger is None or not self.store.is_open or self.stop.is_set():
                    continue
                reminders_of(self)                       # (the first page: the VAT returns and leases behind its cards are kept, keep)
                deadlines_of(self)
                q = dict(self._kz_query)
                open_category_items(self, None, None, q.get("minimum"), q.get("limit", 300), q.get("level"), q.get("maximum"), q.get("direction", ""))
                self.rule_proposals(categorize.load(self.store))
                category_doubts(self)
                filter_transactions(self, {"q": "a"})          # (what a search of Umsätze & Belege reads: its first letter waits for nothing)
                payments_unusual(self)
            except Exception as e:                       # (locked meanwhile, a file that does not open): the page works it out itself
                log.debug("Categories not worked out ahead: %s", type(e).__name__)

    def writing_now(self) -> set:
        """The transactions whose waiting change is being written into MoneyMoney right now (asked under categorize.LOCK: set and
        cleared under it) -- not to be withdrawn: it is in MoneyMoney in a moment, to be taken back from there."""
        return self._inflight

    def sent_off(self, ids: Iterable[int]) -> None:
        """These go to MoneyMoney (anew): what became of them before no longer counts (category_outcome; under categorize.LOCK)."""
        for i in ids:
            self._came.pop(i, None)

    def category_outcome(self, ids: List[int], wait: float = 0.0) -> dict:
        """What became of categories on their way into MoneyMoney -- asked by the page right after you assigned, so that it says so
        the moment it is known: waits up to `wait` seconds until none of them is on its way any more. items: transaction ->
        "waiting", "written", "equal" (MoneyMoney showed it already), "conflict" (another one there by now: Kategorisieren ->
        Konflikte), "foreign" (another one there, it stays), "gone" (another transaction by now, or none), "lacking" (the category is
        no longer there), "error", "" (not known: nothing waits). settled: nobody is writing now -- what still waits, waits for
        MoneyMoney (mm: "off", "locked", "busy": it did not answer). Only looks: nothing is written or changed here."""
        end = time.time() + max(0.0, min(OUTCOME_WAIT, wait))
        while True:
            with self._writer_guard:
                settled = not (self._writer_on or self._write_due)
            if not self.store.is_open:                   # (signed out meanwhile)
                return {"items": {}, "settled": True, "mm": ""}
            doc = self.store.load_shared(categorize.FILE, {}) or {}
            mine, conf = doc.get("assignment") or {}, doc.get("conflicts") or {}
            items = {i: "waiting" if categorize.waiting(mine.get(str(i))) else "conflict" if str(i) in conf else self._came.get(i, "") for i in ids}
            if settled or all(w not in ("waiting", "") for w in items.values()) or time.time() >= end or self.stop.wait(0.05):
                break
        mm = "" if "waiting" not in items.values() or not settled else "off" if not self.mm_ready() \
            else "locked" if self._write_waits_for == "start" else "busy"
        return {"items": {str(i): w for i, w in items.items()}, "settled": settled, "mm": mm}

    def writing_done(self, timeout: float = 30.0) -> bool:
        """Has the background writing finished (tests, the demo)? Waits at most `timeout` seconds."""
        end = time.time() + timeout
        while time.time() < end:
            with self._writer_guard:
                if not self._writer_on and not self._write_due:
                    return True
            time.sleep(0.02)
        return False

    def relearn(self) -> None:
        """Kontor's learned patterns anew (categorize.learn) -- worked out without holding the categories' lock, only the patterns
        put into the state as it is then (an assignment you made meanwhile stays)."""
        led = self.ledger
        if led is None:
            return
        got = categorize.load(self.store)
        categorize.learn(got, led)
        with categorize.LOCK:
            kat = categorize.load(self.store)
            kat["rules"], kat["learned_at"] = got["rules"], got["learned_at"]
            categorize.save(self.store, kat)

    def flush_pending_categories(self, only: Optional[set] = None, ask: bool = False) -> Dict[str, list]:
        """Write what waits (assigned in the background, from elsewhere, or MoneyMoney was not reachable) -- each only while the
        transaction still is the one you assigned (account, day, amount, name as you saw them), its category still is in
        MoneyMoney (renamed or moved there: followed by its id) and MoneyMoney still shows what it showed when you assigned
        (categorize.expected; a decision of yours that came while the one before was written: what that one put there). Shows it another one (set by hand there meanwhile), neither wins
        by itself: a conflict under Kategorisieren -> Konflikte -- from the assistant's card MoneyMoney's counts, a taking back
        stays undone; ask (the answer goes back to the page now): returned as foreign instead, for the question. Dropped (named
        among the sync's notes, category_notes): another transaction under the number, the category gone. only: these
        transactions. One writing at a time; while MoneyMoney is asked, you go on assigning (a newer decision of yours for the
        same transaction stays and is written next). Returns the transactions by outcome: written, equal (MoneyMoney showed it
        already), foreign ({id, mm}), conflict, error ({id, reason}), lacking, open (still waiting: MoneyMoney not reachable)."""
        out: Dict[str, list] = {k: [] for k in ("written", "equal", "foreign", "conflict", "error", "lacking", "open")}
        if self.ledger is None or not self.categories_raw:
            return out                                   # no categories known yet: nothing is written (nor dropped)
        with self._writing:
            self._write_waits_for = None
            self._flush_pending(out, only, ask)
        if out["open"]:
            self._write_later(self._write_waits_for, anew=True)
        return out

    def _flush_pending(self, out: Dict[str, list], only: Optional[set], ask: bool) -> None:
        from i18n import trn
        from model import shown_eur
        self.settle_tried()                               # no answer in time last time: entered after all? Then it is in the log
        led = self.ledger
        by_id = {t.id: t for t in led.txs if t.id > 0}
        own = (self.store.load_shared("state.json", {}) or {}).get(mm_categories.LOG_KEY) or {}
        idx = mm_categories.index(self.categories_raw)
        other: List[Any] = []                             # dropped: another transaction under the number by now, or gone
        lacking: List[str] = []                           # dropped: their category is no longer in MoneyMoney
        forget: List[int] = []                            # taken back: out of Kontor's log
        todo: Dict[Tuple[str, str], Dict[int, dict]] = {}
        changed = False                                   # (what counts changed: the figures follow)
        came: Dict[int, str] = {}                         # what the page that asks is told (category_outcome)

        def told() -> None:                               # (under the lock, with what waits saved: never neither waiting nor told)
            self._came.update(came)
            for i in list(self._came)[:max(0, len(self._came) - OUTCOMES_MAX)]:
                self._came.pop(i, None)

        def meanwhile(kat: dict, t, z: dict, mm: str) -> None:
            """MoneyMoney shows another category than when you decided."""
            came[t.id] = "foreign" if z.get("e") or ask or z.get("undo") else "conflict"
            if z.get("e"):
                return                                    # the card: MoneyMoney's counts
            if ask:
                out["foreign"].append({"id": t.id, "mm": mm})
            elif z.get("undo"):
                out["foreign"].append({"id": t.id, "mm": mm})          # changed there since: it stays as it is
            else:
                categorize.note_conflict(kat, t.id, z["k"], mm, t, z.get("u") or "")
                out["conflict"].append(t.id)
        # 1) what waits, checked against what Kontor holds -- under the lock only for this, not while MoneyMoney is asked
        with categorize.LOCK:
            kat = categorize.load(self.store)
            dirty = categorize.follow_renamed(kat, self.categories_now())   # renamed or moved in MoneyMoney while it waited: still that one
            dirty = bool(category_rules.withdraw(kat, category_rules.stray(kat))) or dirty          # (of a rule that is off or gone)
            changed = dirty
            for tid, z in list(kat["assignment"].items()):
                if not categorize.waiting(z):
                    continue
                num = int(tid) if str(tid).lstrip("-").isdigit() else None
                if only is not None and num not in only:
                    continue
                t = by_id.get(num) if num is not None else None
                if t is None or z.get("t") != categorize.tx_sig(t):
                    kat["assignment"].pop(tid, None)          # never written to another transaction than the one you assigned
                    other.append(z.get("t"))
                    if num is not None:
                        came[num] = "gone"
                    dirty = changed = True
                    continue
                now, goal = categorize.mm_of(t), categorize.target(z)
                if now == categorize.expected(z):
                    pass                                   # as when you decided (or as Kontor entered it since): the fresh read decides
                elif goal and now == goal:                 # set so in MoneyMoney meanwhile (by hand there)
                    kat["assignment"].pop(tid, None)
                    out["equal"].append(t.id)
                    came[t.id] = "equal"
                    forget += [t.id] if z.get("undo") else []
                    dirty = True
                    continue
                else:
                    kat["assignment"].pop(tid, None)          # changed in MoneyMoney since you decided
                    meanwhile(kat, t, z, now)
                    dirty = changed = True
                    continue
                mode = "undo" if z.get("undo") else "empty" if z.get("e") else "auto"
                todo.setdefault((categorize.norm_cat(z["k"]), mode), {})[t.id] = dict(z)
            self._inflight = {i for zs in todo.values() for i in zs}     # being written: not withdrawn meanwhile (writing_now)
            still = categorize.open_conflicts(kat, self.ledger)          # solved meanwhile (in MoneyMoney) or gone
            if still != (kat.get("conflicts") or {}):
                kat["conflicts"] = still
                dirty = True
            told()
            if dirty:
                categorize.save(self.store, kat)
            self.conflicts_count(kat)
        # 2) into MoneyMoney, read fresh just before each (mm_categories.write)
        results = []
        if todo:
            try:                                          # no bridge at all (MoneyMoney not there): everything waits
                bridge = self.bridge_factory(False)
            except MoneyMoneyError as e:
                log.info("Categories wait for MoneyMoney: %s", e)
                bridge = None
                out["open"] += [i for zs in todo.values() for i in zs]
                self._write_waits_for = "start"

            def stands(i: int) -> bool:                   # a rule switched off or removed while this writes, or your own choice there: nothing more of it
                return i not in ruled or ((self.store.load_shared(categorize.FILE, {}) or {}).get("assignment") or {}).get(str(i)) == ruled[i]
            ruled = {i: z for zs in todo.values() for i, z in zs.items() if z.get("r")}
            # (of a rule: each kept beforehand as sent -- if Kontor stops in the middle, it is found in MoneyMoney next time and logged)
            groups = [(k, dict(part)) for k, zs in todo.items() for its in [list(zs.items())]
                      for part in ([its[m:m + RULE_STEP] for m in range(0, len(its), RULE_STEP)] if set(ruled) & set(zs) else [its])]
            for n, ((path, mode), zs) in enumerate(groups if bridge is not None else []):
                items = [{"id": i, "new": path, "old": categorize.expected(z), "expect": None if mode == "empty" else categorize.expected(z), "r": z.get("r")}
                         for i, z in zs.items()]
                undo, ahead = mode == "undo", [i for i in zs if i in ruled]
                self.tried_categories([{"id": i, "old": categorize.expected(zs[i]), "new": path, "t": zs[i]["t"], "r": zs[i]["r"]} for i in ahead])
                res = mm_categories.write(bridge, led, items, idx, own, allow_default=undo, only_empty=mode == "empty", stands=stands,
                                          log_written=self.unlog_categories if undo else self.log_categories)
                self.tried_categories(res["tried"], undo=undo, done=ahead)
                self.hold_categories(res["written"] + [{"id": i, "new": path} for i in res["equal"]] + [{"id": f["id"], "new": f["mm"]} for f in res["foreign"]], led)
                results.append((path, mode, zs, res))
                if res.get("abort"):
                    log.info("Categories: MoneyMoney stopped, the rest waits")
                    if res.get("waits_for") == "start":   # closed or locked: written as soon as it runs unlocked (_write_later)
                        self._write_waits_for = "start"
                    out["open"] += [i for _, more in groups[n + 1:] for i in more]
                    break
        # 3) what came of it -- only where what waits is still what was written (a newer decision of yours stays, for next time)
        if results:
            with categorize.LOCK:
                kat = categorize.load(self.store)

                def done(i: int, zs: dict, shows: Optional[str] = None) -> bool:
                    cur = kat["assignment"].get(str(i))
                    if cur == zs[i]:
                        kat["assignment"].pop(str(i), None)
                        return True
                    if shows is not None and categorize.waiting(cur):
                        # a newer decision of yours came while this was written (asked first): it goes over what MoneyMoney shows now
                        o = categorize.target({"k": shows})
                        cur.pop("o", None); cur.pop("ou", None)
                        if o:
                            cur["o"] = o
                            if (idx.get(o) or {}).get("uuid"):
                                cur["ou"] = idx[o]["uuid"]
                    return False
                for path, mode, zs, res in results:
                    for w in res["written"]:
                        if done(w["id"], zs, w["new"]):
                            came[w["id"]] = "written"
                        out["written"].append(w["id"])
                    for i in res["equal"]:
                        if done(i, zs, path):
                            came[i] = "equal"
                        out["equal"].append(i)
                        forget += [i] if mode == "undo" else []
                    for f in res["foreign"]:              # set in MoneyMoney between Kontor's read and now
                        if done(f["id"], zs):
                            meanwhile(kat, by_id[f["id"]], zs[f["id"]], f["mm"])
                            changed = True
                    for e in res["error"]:
                        if done(e["id"], zs):
                            out["error"].append(e)
                            came[e["id"]] = {"folder": "lacking", "default": "lacking", "not_found": "gone", "differs": "gone", "unknown": "gone"}.get(e["reason"], "error")
                            changed = True
                            if e["reason"] in ("not_found", "differs"):      # changed there since Kontor read it
                                other.append(zs[e["id"]].get("t"))
                            elif e["reason"] in ("folder", "default"):
                                lacking.append(path)
                    for i in res["waiting"]:              # the category is not (any more) in MoneyMoney
                        if done(i, zs):
                            out["lacking"].append(i)
                            came[i] = "lacking"
                            lacking.append(path)
                            changed = True
                    out["open"] += list(res["open"])
                kat["conflicts"] = categorize.open_conflicts(kat, self.ledger)
                told()
                categorize.save(self.store, kat)
                self.conflicts_count(kat)
                self._inflight = set()
        with categorize.LOCK:
            self._inflight = set()                        # (nothing written: MoneyMoney not there)
        if forget:                                        # taken back, or back already: no longer Kontor's entry
            self.store.update("state.json", lambda cur: mm_categories.forget(cur, {str(i) for i in forget}), {})
        notes: List[str] = []

        def as_seen(sig: Any) -> str:
            try:
                acc = self.ledger.accounts.get(sig[0])
                cur = (acc.currency or "EUR").upper() if acc is not None else "EUR"       # (an account in another currency: in its own)
                return "%s, %s, %s" % (sig[3], date.fromisoformat(sig[1]).strftime("%d.%m.%Y"), shown_eur(sig[2] / 100).replace("€", cur if cur != "EUR" else "€"))
            except (TypeError, ValueError, IndexError, KeyError):
                return "?"
        if other:
            notes.append(trn("s_zuordnung_umsatz_anders", len(other)) % ("; ".join(as_seen(x) for x in other[:3]) + (" …" if len(other) > 3 else "")))
        if lacking:
            notes.append(tr("s_zuordnung_kategorie_fehlt") % ", ".join(sorted(set(lacking))))
        self.category_notes = list(getattr(self, "category_notes", None) or []) + notes
        if notes:
            log.warning("Waiting categories dropped: %d transaction(s) changed or gone, %d categor(y/ies) no longer in MoneyMoney", len(other), len(set(lacking)))
        if out["written"]:
            log.info("%d waiting categor(y/ies) written to MoneyMoney", len(out["written"]))
        if changed or forget:                             # (what was only written changes no figure: it counted already)
            self.request_rebuild("categories filled in")

    def receipt_invoice(self, full: str) -> dict:
        """The electronic invoice in a receipt's file, read anew, as the page shows it: {"invoice": einvoice_read.shown, "problems":
        [what does not add up, in words], "pdf": it sits in a PDF} -- Unreadable or TextUnavailable where there is none to read."""
        ext = os.path.splitext(full)[1].lower()
        if ext not in RECEIPT_EINVOICE:
            raise einvoice_read.Unreadable("other")
        if ext == ".xml" and os.path.getsize(full) > einvoice_read.MAX_XML:
            raise einvoice_read.Unreadable("big")
        if ext == ".pdf" and self.DEMO:                        # (the demo starts no helper)
            raise receipt_text.TextUnavailable(tr("s_demo_beleg_nicht"))
        with open(full, "rb") as f:
            data = f.read()
        if ext == ".xml":
            inv = einvoice_read.parse(data)
        else:
            files = receipt_text.invoices_of(data, self.store.data_dir)["files"]
            if not files:
                raise receipt_text.TextFailed(tr("er_keine"))
            inv = einvoice_read.inside(files)
        return einvoice_read.view(inv, ext == ".pdf")

    def reads_text(self) -> bool:
        """Does this Kontor read PDFs and pictures (the receipt reader: on a Mac, never in the demo)?"""
        return reads_here() and not self.DEMO

    def read_receipts_later(self) -> None:
        """Reads in the background what the text of each receipt not read yet proposes -- its kind and invoice date
        (Belege.read_hints) -- with the receipt reader on this Mac (receipt_text: in its sandbox, nothing goes out); only the
        proposal is kept, never the text, and of an electronic invoice what it says of itself (einvoice_read.facts). An .xml needs
        no receipt reader: it is read everywhere, in the demo too (which starts none). Only with the data open."""
        if not self.store.is_open:
            return
        bl, text = Belege(self.store, self.config), self.reads_text()
        if bl.reading_now() or not bl.to_read(text=text):         # (one reading at a time; none while nothing is here to read)
            return
        read = {"text": lambda data: receipt_text.text_of(data, self.store.data_dir)["text"],
                "invoices": lambda data: receipt_text.invoices_of(data, self.store.data_dir)}

        def run() -> None:
            try:
                n = bl.read_hints(read["text"], invoices=read["invoices"], text=text)
                if n:
                    log.info("Receipts read for their kind and invoice date: %d", n)
            except Exception as e:                   # (locked meanwhile, the folder gone): the rest the next time
                log.info("Receipts not read for their kind and invoice date: %s", type(e).__name__)
        threading.Thread(target=run, name="receipt-hints", daemon=True).start()

    # -- electronic invoices linked by themselves (receipt_rules) ----------------------------------------------------------------
    _auto_lock = threading.Lock()
    _auto_unable = False                                  # ... and whether it left files unread: the receipt reader could not be asked
    _auto_at = 0.0                                        # when the rule looked last (receipts_auto_tick)

    def _auto_ready(self) -> bool:
        """Is there a whole report of exactly what Kontor holds, no other one asked for? (Before, a transfer that just came looks like a payment.)"""
        led, ready = self.ledger, self._rules_ready
        return led is not None and ready is not None and ready[0] is led and not self.rebuild_pending

    def _auto_catch_up(self) -> None:
        """After a start with nothing new in MoneyMoney the report shown is the saved one, and none is built: with the rule on, one is asked for --
        else it would link nothing until the next booking. Whatever fails here never fails the sync."""
        try:
            with self.rebuild_cv:
                busy = self.rebuild_pending or self.rebuild_running
            if not busy and self.ledger is not None and not self._auto_ready() and receipt_rules.load(self.store)["on"]:
                self.request_rebuild("rule for electronic invoices")
        except Exception:
            log.exception("Rule for electronic invoices")

    def _auto_plan(self, bl: Belege) -> List[dict]:
        """What the rule would link now, of what was read (receipt_rules.plan). Nothing without a report of what Kontor holds: only it says
        which bookings are transfers."""
        if not self._auto_ready():
            return []
        rows = receipt_rows(self)
        known = {t["id"] for t in rows}
        beside = [{"id": t.id, "amount": t.amount, "name": t.name, "purpose": t.purpose, "e2e": t.e2e or "", "counter_iban": t.counter_iban or ""}
                  for t in self.ledger.txs if t.id not in known]                  # (of accounts outside every area: the report leaves them out)
        return receipt_rules.plan(bl, self.store, rows, self.ledger.own_ibans(), self.reads_text(), beside)

    def receipts_auto_run(self) -> int:
        """Reads the files of the receipts folder not read yet and, with the rule on, links what certainly belongs to one transaction --
        in Kontor only. One at a time; returns how many were linked."""
        if not self.store.is_open or not self._auto_lock.acquire(blocking=False):
            return 0
        try:
            bl, pdf = Belege(self.store, self.config), self.reads_text()
            receipt_rules.look(bl, self.store, lambda data: receipt_text.text_of(data, self.store.data_dir)["text"],
                               (lambda data: receipt_text.invoices_of(data, self.store.data_dir)) if pdf else None, pdf, MAX_RECEIPT_FILE)
            self._auto_unable = bool(receipt_rules.unread(bl, self.store, pdf))
            if not receipt_rules.load(self.store)["on"]:
                return 0
            done = receipt_rules.carry_out(bl, self.store, self._auto_plan(bl))
            if done:
                journal.note(self.store, lambda: journal.receipts([dict(x["tx"], number=x["f"]["number"]) for x in done]))
                log.info("Electronic invoices linked to their transaction by the rule: %d", len(done))
                self.read_receipts_later()
            return len(done)
        finally:
            self._auto_lock.release()

    def receipts_auto_later(self) -> None:
        """receipts_auto_run in the background; what goes wrong in it (locked meanwhile, the folder gone) costs only this time."""
        def run() -> None:
            try:
                self.receipts_auto_run()
            except Exception as e:
                log.info("Electronic invoices not looked at for the rule: %s", type(e).__name__)
        threading.Thread(target=run, name="receipt-rule", daemon=True).start()

    def receipts_auto_tick(self, now: bool = False) -> None:
        """The rule's turn: after a report (now) and every few minutes -- a file may have been put into the folder. Only while it is on."""
        if not now and time.time() - self._auto_at < AUTO_EVERY:
            return
        self._auto_at = time.time()
        if self.store.is_open and self.ledger is not None and receipt_rules.load(self.store)["on"]:
            self.receipts_auto_later()

    def receipts_auto(self) -> dict:
        """The rule for the page (Einstellungen -> Belege): is it on, what it would link now (the sign of it: sig), what it linked, how many files
        it still reads ("reading": they are read in the background, whether it is on or not -- what is shown before the click rests on them)."""
        bl, d = Belege(self.store, self.config), receipt_rules.load(self.store)
        left = len(receipt_rules.unread(bl, self.store, self.reads_text()))
        if left:
            self.receipts_auto_later()
        able = self.reads_text() and not self._auto_unable          # (the receipt reader cannot be asked right now: its PDFs wait, the page does not)
        left = 0 if self._auto_unable else left
        items, linked = [] if left else self._auto_plan(bl), [e for e in reversed(bl.entries()) if e.get("auto") is True and e.get("tx_id") is not None]
        cur = {t["id"]: t.get("currency") or "" for t in self.umsatzliste()}
        return {"on": d["on"], "sig": receipt_rules.sig(items), "open": len(items), "linked": len(linked), "reading": left, "pdf": able,
                "waits": 0 if able else len([p for p in receipt_rules.unread(bl, self.store, True) if not p.lower().endswith(".xml")]),
                "report": self._auto_ready(),
                "items": [{"file": x["path"], "tx": x["tx"]["id"], "date": x["tx"]["date"], "name": x["tx"].get("name") or "", "amount": x["tx"]["amount"],
                           "currency": x["tx"].get("currency") or "", "number": x["f"]["number"]} for x in items[:AUTO_ROWS]],
                "done": [{"id": e["id"], "file": e["path"], "tx": e["tx_id"], "date": e.get("date") or "", "name": e.get("name") or "", "amount": e.get("amount"),
                          "currency": cur.get(e["tx_id"], ""), "at": e.get("added") or ""} for e in linked[:AUTO_ROWS]]}

    def receipts_auto_change(self, body: dict) -> dict:
        """A click there: the rule switched on (with the sign of what the page showed -- other files or transactions by now: refused, to be looked
        at again) or off, or one of its links taken away (undo: the entry; the file stays, and is never linked by it again)."""
        if body.get("undo"):
            bl = Belege(self.store, self.config)
            e = next((x for x in bl.entries() if x.get("id") == body["undo"] and x.get("auto") is True), None)
            if e is None or not bl.remove(e["id"], like={"auto": True}):
                raise ValueError(tr("s_beleg_nicht_im_index"))
            self.note_receipt_back(e)
        elif body.get("on") is True:
            if not receipt_rules.load(self.store)["on"]:
                if not self._auto_ready() or body.get("sig") != receipt_rules.sig(self._auto_plan(Belege(self.store, self.config))):
                    raise ValueError(tr("s_kr_geaendert"))
                receipt_rules.switch(self.store, True)
                journal.note(self.store, journal.receipt_rule(True))
                log.info("Rule for electronic invoices: on")
            self.receipts_auto_run()
        elif body.get("on") is False:
            if receipt_rules.load(self.store)["on"]:
                receipt_rules.switch(self.store, False)
                journal.note(self.store, journal.receipt_rule(False))
                log.info("Rule for electronic invoices: off")
        else:
            raise ValueError(tr("s_kr_unbekannt"))
        return dict(self.receipts_auto(), ok=True)

    def note_receipt_back(self, e: Optional[dict]) -> None:
        """A link the rule had made was taken away or changed by you: into the journal."""
        if e is not None and e.get("auto") is True:
            journal.note(self.store, lambda: journal.receipts([e], back=True))

    @functools.cached_property
    def kept(self) -> kept.Kept:
        """What was worked out from the data, while nothing it rests on changed (keep)."""
        return kept.Kept()

    def keep(self, name: Any, make: Callable[[], Any], files: Tuple[str, ...] = ()) -> Any:
        """What make works out from the service's data -- the same as the last time while nothing it rests on changed (kept.py):
        the state read from MoneyMoney with the categories on it and the transfers the report found (changed when a report built
        meanwhile is done: categorize.paired), MoneyMoney's categories, the settings, the day, the language,
        the version, and the store's files it reads (files). To be read, never changed; what rests on anything else (a file of
        the receipts folder, the clock) is no case for it."""
        led = self.ledger
        # (the categories on it: _kat_cache is set once all of them are -- asked in between, the result goes with the next question)
        state = (kept.number_of(led), len(led.txs), led._next_virtual_id, getattr(led, "_cat_rev", 0), (getattr(led, "_kat_cache", None) or (None,))[0],
                 dict(getattr(led, "_paired", None) or {})) if led is not None else None
        cfg = self.config
        base = (state, self.ledger_time, getattr(self, "_categories_rev", 0), kept.Same(cfg), json.dumps(cfg, default=str), date.today(), i18n.lang(), version())
        return self.kept.get(name, base, tuple(self.store.stamp(f) for f in files), make)

    def umsatzliste(self) -> list:
        """Kompakte Umsatzliste des aktuellen Berichts (schreibgeschuetzt): aus dem Speicher, sonst aus transactions.json."""
        if self.umsaetze is None:
            with self._list_lock:
                if self.umsaetze is None:                # (not the first report's, come just now)
                    # (in the list's order -- a file written before pending ones stood above the booked ones of their day)
                    rows, led = sorted(self.store.load_shared("transactions.json", []) or [], key=day_order, reverse=True), self.ledger
                    # the state kept over a restart is the one the file was made of -- a category may have come after it
                    self._list_from, self._list_cat = weakref.ref(led) if led is not None and self.ledger_from_cache else None, None
                    self.umsaetze = rows
        if self.ledger is not None and (not self._list_is_of(self.ledger) or self._list_cat != self.store.stamp(categorize.FILE)):
            self._list_follow()
        return self.umsaetze

    def _list_is_of(self, led: Ledger) -> bool:
        return self._list_from is not None and self._list_from() is led

    def _list_put(self, rows: Optional[list]) -> None:
        """Another list of transactions: what was made of the one before goes (the page's lists cut from it, what the searches
        read) -- it would only keep those bookings in memory."""
        with self._list_lock:
            self._list_rev += rows != self.umsaetze
            self.umsaetze = rows
            self.tx_lists.clear()
            self._quick_tx = self._quick_rec = None

    def _list_follow(self) -> None:
        """The list of transactions as MoneyMoney was last read and as you assigned since -- at once, not only with the next
        report (seconds later, longer with many bookings): a new state read makes it anew, a category only changes its rows.
        Which bookings are transfers between your accounts is known as of the last report; the next one puts it right."""
        with self._list_lock:
            led, rows, cat = self.ledger, self.umsaetze, self.store.stamp(categorize.FILE)
            new = led is not None and not self._list_is_of(led)
            if led is None or rows is None or not (new or cat != self._list_cat):
                return                                   # (another request just did it)
            self._list_from, self._list_cat = weakref.ref(led), cat          # (first: what comes while this works is seen at the next look)
            try:
                if new:
                    cfg = with_property_categories(self.config, led)
                    now = compact_transactions(led, bereiche_for(led, cfg), self.store, bank_accounts(account_roles(led, cfg)))
                else:
                    kat, by_id, now = categorize.load(self.store), {t.id: t for t in led.txs}, []
                    for r in rows:
                        t = by_id.get(r["id"])
                        path, src = categorize.effective(kat, t) if t is not None else (r["category"], r["source"])
                        now.append(r if (path, src) == (r["category"], r["source"]) else dict(r, category=path, source=src))
            except StoreLocked:                          # (signed out meanwhile)
                raise
            except Exception as e:                       # (an area that names an account no longer there): the report brings it
                log.info("List of transactions waits for the report (%s)", type(e).__name__)
                return
            if now != rows:
                self._list_put(now)

    def list_rev(self) -> int:
        """Counted up whenever the list of transactions changed (/api/status: the page draws it anew then, without waiting for the
        report). Nobody looked at the list yet: nothing is read for this."""
        try:
            if self.umsaetze is not None:
                self.umsatzliste()
        except StoreError:                               # (signed out meanwhile, a file that does not open)
            pass
        return self._list_rev

    def dataset(self, shared: bool = False) -> dict:
        """The report with your planning (_planned) and what is due now. shared: the one kept, for who only reads it (an answer,
        a file made of it) -- else a copy of its own."""
        ds = self.keep("dataset", self._planned, ("dataset.json", "plan.json"))
        ds = dict(ds) if shared else plain_copy(ds)
        if ds.get("empty"):
            return ds
        try:                                             # the service charge statements due (its leases, the letters made: read now)
            ds["charges_due"] = self.charges_due()
        except Exception:  # pragma: no cover
            log.exception("Service charges due")
            ds["charges_due"] = {}
        return ds

    def _planned(self) -> dict:
        """The report as saved with each area's planning worked out on it."""
        raw = self.store.load_shared("dataset.json", None)
        if raw is None or "areas" not in raw:
            return {"empty": True, "setup": not self.config_has_rules(), "version": version()}
        ds = plain_copy(raw)
        cfg = with_property_categories(self.config, self.ledger)
        immo_res = immo_results(cfg, date.today())
        resolve = self.ledger.resolve if self.ledger is not None else None
        bereiche = ds.get("areas") or {}

        def run(bid: str, fremd: dict) -> None:
            b = bereiche[bid]
            if "error" in b:
                return
            more = {"fremd_nw": fremd, "immo": immo_for_plan(cfg, bid, immo_res), "ledger_resolve": resolve}
            mine = self.plan_for(bid)
            try:
                apply_plan(b, mine, cfg, **more)
            except Exception:
                # Planning settings that cannot be calculated take only the area's planning with them, never its balance sheet
                # and cash flow (the whole area read "no data yet", the planning page with it -- nothing left to put it right
                # on): the area is planned without them, by Kontor's standard, and says so ("plan_error"; first of its notes).
                # The settings shown stay yours (plan_settings reads them without calculating): the page lists your rules,
                # events and rates as saved, so that what is wrong can be changed there -- not only everything reset.
                log.exception("Planning for area %s", bid)
                b = bereiche[bid] = plain_copy(raw["areas"][bid])
                try:
                    apply_plan(b, {}, cfg, **more)
                    b["plan"] = plan_settings(mine)
                except Exception as e:                   # not the settings: nothing of the area can be shown
                    log.exception("Planning for area %s without its settings", bid)
                    b = bereiche[bid] = plain_copy(raw["areas"][bid])
                    b["error"] = tr("s_planung_fehlgeschlagen") % e
                    return
                b["plan_error"] = tr("s_planung_nur_standard")
                faults = _plan_faults(mine)              # (an entry that is not in form is most likely what stopped it: named)
                if faults:
                    b["plan_error"] += " " + tr("s_plan_nicht_lesbar") % "; ".join(faults[:3])
                b["warnings"] = [b["plan_error"]] + list(b.get("warnings") or [])

        # 1. Durchgang: alle Bereiche; 2. Durchgang: Bereiche mit Beteiligungs-Verknuepfung auf andere Bereiche
        for bid in bereiche:
            run(bid, {})
        fremd = {bid: (b.get("balance", {}).get("projection", {}).get("net_worth") or {}) for bid, b in bereiche.items() if "error" not in b}
        for bid in list(bereiche):
            wcfg = self.plan_for(bid).get("appreciation")          # (in another form than names with their settings: none, as apply_plan reads it)
            if isinstance(wcfg, dict) and any(isinstance(v, dict) and v.get("area") for v in wcfg.values()):
                bereiche[bid] = plain_copy(raw["areas"][bid])
                run(bid, fremd)
        # accounts you combined: one row each in the balance sheet, the cash flow and planning -- only shown so (every figure
        # stays per account), after the planning, so the plan of the accounts adds up in it too
        groups = merged_groups(self.config, self.ledger)
        for b in bereiche.values():
            if "error" not in b and isinstance(b.get("balance"), dict):
                b["balance"]["merged"] = merged_accounts(b, groups)
                if isinstance(b.get("cashflow"), dict):
                    b["cashflow"]["merged"] = merged_cashflow(b)
        # Never a figure that is no number (Infinity, NaN -- from a balance beyond every range kept from before the limit of
        # number_in): JSON has neither, no page reads such an answer, every page stayed empty. The area whose figures they are
        # says so instead of its figures; anything else of the kind is unknown (null).
        if not only_numbers(ds):
            for bid, b in list(bereiche.items()):
                if not only_numbers(b):
                    log.warning("Area %s: figures beyond every range", bid)
                    bereiche[bid] = {"area": no_nan(b.get("area")), "error": tr("s_bereich_zahlen")}
            ds = no_nan(ds)
        ds["setup"] = not self.config_has_rules()
        ds["version"] = version()
        ds["positions"] = [{"id": r, "name": role_label(r)} for r in ROLES]
        return ds

    def abruf(self) -> Optional[dict]:
        """Eigener Datenstand von MoneyMoney je Konto (laut dem zuletzt gelesenen Stand): neuester Bankabruf, Konten, die dahinter
        zurueckliegen (mehr als einen Tag, mit Saldo, nicht laenger als balance.inactive_months), und Konten ohne Abruf (offline)."""
        led = self.ledger
        if led is None:
            return None
        n_inakt = int((self.config.get("balance") or {}).get("inactive_months", 12) or 12)
        # (ledger_time: a read without new data keeps the ledger and takes over only the banks' fetch times, in place)
        key = (id(led), self.ledger_time, n_inakt, json.dumps([self.config.get(k) for k in ("fetch", "loans", "companies", "account_mirrors", "counter_bookings")], sort_keys=True, default=str))
        if self._bankabruf_cache[0] == key:
            return self._bankabruf_cache[1]
        kinds = abruf_arten(led, self.config)
        leaves = [a for a in led.accounts.values() if not a.group and a.path]
        online = [a for a in leaves if kinds[a.uuid]["kind"] == "online" and a.refresh is not None and a.refresh.year >= 2005]
        newest = max((a.refresh for a in online), default=None)
        cutoff = newest - timedelta(days=30.5 * n_inakt) if newest else None
        konten, lag = [], []
        for a in leaves:
            k = kinds[a.uuid]
            refreshed = a.refresh is not None and a.refresh.year >= 2005
            zurueck = bool(newest and k["kind"] == "online" and refreshed and cutoff <= a.refresh < newest - timedelta(days=1)
                           and (a.portfolio or abs(a.balance) > 0.005))
            alt = bool(newest and k["kind"] == "online" and refreshed and a.refresh < cutoff)
            konten.append({"uuid": a.uuid, "name": a.name, "path": a.path, "kind": k["kind"], "reason": k["reason"], "balance_amount": a.balance,
                           "time": a.refresh.strftime("%Y-%m-%d %H:%M") if refreshed else None, "back": zurueck, "old": alt})
            if zurueck:
                lag.append(a)
        lag.sort(key=lambda a: a.refresh)
        res = {"newest": newest.strftime("%Y-%m-%d %H:%M") if newest else None, "accounts": konten,
               "back": [{"name": a.name, "time": a.refresh.strftime("%Y-%m-%d %H:%M")} for a in lag[:12]], "back_count": len(lag)}
        self._bankabruf_cache = (key, res)
        return res

    def bankabruf(self) -> Optional[dict]:
        r = self.abruf()
        if not r or not r["newest"]:
            return None
        return {"newest": r["newest"], "back": r["back"], "back_count": r["back_count"],
                "accounts": sum(1 for k in r["accounts"] if k["kind"] == "online")}

    # -- uninstall: service, data (with log), data key, optionally the program -- never the receipts or MoneyMoney --------------------
    def uninstall_problem(self, program: bool = True) -> Optional[str]:
        """Why Kontor is not removed -- a folder that does not look like Kontor's, settings lost with the program folder asked
        for: looked at before anything is touched or stopped. None: nothing stands in the way."""
        from receipts import _canon
        home = _canon(os.path.expanduser("~"))
        data, prog = os.path.realpath(self.data_dir), os.path.realpath(self.program_dir)
        cdata, cprog = _canon(data), _canon(prog)
        under = lambda a, b: a == b or a.startswith(b.rstrip(os.sep) + os.sep)
        if cdata in (home, "/") or under(home, cdata) or not os.path.isdir(data) or not _KONTOR_FILE.search(" ".join(os.listdir(data))):
            return tr("s_deinstall_ordner_unklar") % data
        if program and (cprog in (home, "/") or under(home, cprog) or under(cdata, cprog)
                        or not all(os.path.exists(os.path.join(prog, f)) for f in ("kontor.py", os.path.join("src", "server", "service.py"), "VERSION"))):
            return tr("s_deinstall_ordner_unklar") % prog
        if under(cprog, cdata):                       # the program inside the data folder: only together with the program
            if not program:
                return tr("s_deinstall_ordner_unklar") % prog
        if program and self.settings_lost():          # receipts or linked documents may lie in the program folder -- which, is not known
            return tr("s_deinstall_einstellungen_fehlen")
        return None

    def uninstall(self, program: bool = True) -> dict:
        """Removes Kontor from this Mac: the background service (its launchd file), Kontor's own files in the data folder
        (settings, data, log, certificate -- nothing else that may lie there; the folder itself only when empty then), the data
        key (only when no encrypted file is left: a key is never deleted while data it opens remain) and, if
        wanted, the program folder. The receipts folder and linked documents stay, also inside the program folder; MoneyMoney is
        not touched. Refuses folders that do not look like Kontor's (uninstall_problem)."""
        from receipts import _canon
        no = self.uninstall_problem(program)
        if no:
            return {"error": no}
        bel = (self.config.get("receipts") or {}).get("folder") or "~/Documents/Kontor-Belege"
        keep = [_canon(os.path.expanduser(bel))] + [_canon(p) for p in self.linked_files()]
        data, prog = os.path.realpath(self.data_dir), os.path.realpath(self.program_dir)
        done, left = [], []
        plist = updates.plist_path()
        if os.path.exists(plist):
            try:
                os.remove(plist); done.append(plist)
            except OSError:
                left.append(plist)
        try:                                          # Kontor's own Python, whether or not the program folder stays
            own = pyruntime.remove_all(prog, program)
            if own == "later":                        # this process runs in it: the starter removes it once the service has ended
                keep = keep + [_canon(pyboot.folder(prog))]
            if own:
                done.append(pyboot.folder(prog))
        except OSError:
            left.append(pyboot.folder(prog))
        if program:
            (done if _remove_tree(prog, keep) else left).append(prog)
        # the data folder: only Kontor's own files (whatever else lies there stays), then the folder when it is empty
        a = getattr(self, "_assistant", None)
        if a is not None:                             # the conversation being answered: not saved again once the folder is gone
            a.delete_chats(everything=True)
        self.assistant_stop()
        done += mac_app.remove_data()                 # Kontor's own app: its settings, website data and permissions (it quits after the answer)
        foreign, failed = _remove_own_files(data, keep)
        (left if failed else done).append(data)
        key = False
        if not any(n.endswith((".enc", ".enc.tmp", ".enc.renew")) for n in (storage_names(data) if os.path.isdir(data) else [])):     # also in its folders (chats)
            key = self.uninstall_key()
        log.warning("Uninstalled: %d removed, %d left, key %s", len(done), len(left), "removed" if key else "kept")
        return {"ok": True, "removed": done, "kept": left, "key_removed": key, "foreign": foreign,
                "receipts": bel if os.path.isdir(os.path.expanduser(bel)) else ""}

    DOCS_SEARCH_EVERY = 300.0           # seconds: a linked file found nowhere is looked for in Spotlight's index again only after these

    def docs_search_due(self, key: str, owner: dict, doc: dict, found: Optional[bool] = None) -> bool:
        """A linked file found neither by its ID nor at its path: to be looked for in Spotlight's index now? Not again soon
        after a search found nothing (DOCS_SEARCH_EVERY) -- not each time its documents are shown. found: what the search
        came to (kept for that)."""
        seen = self.__dict__.setdefault("_docs_searched", {})
        at, now = (key, str(owner.get("id")), str(doc.get("id"))), time.monotonic()
        if found:
            seen.pop(at, None)
        elif found is not None:
            seen[at] = now
        if found is not None:
            return False
        return at not in seen or now - seen[at] >= self.DOCS_SEARCH_EVERY

    def linked_files(self) -> List[str]:
        """Documents you linked (receipts outside the receipts folder, an investment's documents): they stay where they are."""
        out = []
        for im in (self.config.get("real_estate") or []) + (self.config.get("investments") or []):
            out += [d.get("path") for d in (im.get("documents") or []) if isinstance(d, dict) and d.get("path")]
        try:
            idx = self.store.load("receipts.json", {}) or {}
            for v in (idx.values() if isinstance(idx, dict) else []):
                for e in (v if isinstance(v, list) else [v]):
                    if isinstance(e, dict) and isinstance(e.get("path"), str) and os.path.isabs(e["path"]):
                        out.append(e["path"])
        except Exception:
            pass
        return [os.path.expanduser(p) for p in out if isinstance(p, str)]

    def uninstall_key(self) -> bool:
        """Deletes Kontor's data key (the key file) -- only when no encrypted file is left. True when no key is left."""
        return access.remove_keys(self.data_dir)

    def uninstall_finish(self) -> None:
        """After the answer: launchd drops the service (it stops this process) -- else the process ends by itself; launchd
        must not start it again (KeepAlive), so a failed bootout is followed by a removal of the job."""
        try:
            time.sleep(1.5)
            if sys.platform == "darwin":
                mac_app.remove_data(quit_first=True)         # the app (it may have asked for this) goes now, and what it wrote since
                job = "gui/%d/%s" % (os.getuid(), updates.LABEL)
                r = subprocess.run(["launchctl", "bootout", job], capture_output=True, timeout=20)
                if r.returncode != 0:
                    subprocess.run(["launchctl", "remove", updates.LABEL], capture_output=True, timeout=20)
            time.sleep(1.5)
        except Exception:
            log.exception("Uninstall: service not stopped by launchd")
        finally:
            os._exit(0)

    def status(self, loopback: bool, frisch: bool = False) -> dict:
        st = self.store.load_shared("state.json", {}) or {}
        bcfg = self.config.get("receipts") or {}
        return {
            "version": version(),
            "webapp": bool((self.config.get("ui") or {}).get("webapp")),          # Kontor opened as an app at the Mac (the setup's step 1)
            "mac_app": mac_app.state() if loopback and mac_app.supported() else None,       # Kontor's own app on this Mac
            "service": {"started": self.started.strftime("%Y-%m-%d %H:%M"), "running": self.running, "step": self.run_step,
                       "automatic": (self.config.get("schedule") or {}).get("automatic", True),
                       "interval_minutes": self.interval_minutes()},
            "moneymoney": {"running": is_running(), "locked": self.moneymoney_gesperrt(max_age=3.0 if frisch else 45.0), "from_cache": self.ledger_from_cache,
                           "as_of": self.ledger_time.strftime("%Y-%m-%d %H:%M") if self.ledger_time else None,
                           "bank_fetch": self.bankabruf(), "gaps": len(st.get("gaps") or []), "problem_text": st.get("sync_problem"), "history": st.get("mm_history_src")},
            "storage": {"encrypted": self.store.encrypted, "folder": self.data_dir,
                        "program_folder": self.program_dir, "touchid_unlock": access.touchid_ready(self.data_dir)},
            "receipts": {"folder": os.path.expanduser(bcfg.get("folder") or "~/Documents/Kontor-Belege")},
            "dry_run": self.config.get("dry_run", True),
            "last_run": st.get("last_run"),
            "last_result": self.last_result,
            "report": self.bericht_status(),
            "lists": {"transactions": self.list_rev(), "read": self._read_rev},          # (changed: the page's lists are drawn anew, before the report)
            "restart_pending": self.code_changed(),
            "update": self.update_info,
            "touchid": auth.touchid_available() and loopback, "touchid_active": self.touchid_on(),
            "by_hand_look": self.by_hand_look(),                   # bookings by hand that waited and were not made, or unclear (Kategorisieren -> Eingetragen)
            "category_rules_rest": getattr(self, "_rules_rest", 0),      # rules of yours that rest (their category gone, a transaction assigned otherwise)
            "categories_new": len(self.categories_new()),          # new in MoneyMoney, their position not looked at yet (Konten & Regeln -> Cashflow-Positionen)
            "category_conflicts": self.conflicts_count(),          # yours waited, MoneyMoney got another meanwhile (Kategorisieren -> Konflikte)
            "meaning_work": self.meaning_work() if loopback else None,          # texts made searchable by meaning: the sidebar says why the Mac is busy
            "local": loopback,
        }

    def meaning_work(self) -> Optional[dict]:
        """How far the assistant makes texts searchable by meaning in the background (Assistant.meaning_work) -- None while it
        does not, or was never used since the start (it is not created for this)."""
        a = getattr(self, "_assistant", None)
        return a.meaning_work() if a is not None else None

    def _watched_sessions(self) -> Tuple["auth.Sessions", "safety.Tries"]:
        """The sessions and the count of the wrong sign-ins (before anyone signed in too); the Mac is asked about its safety."""
        sessions, tries = auth.Sessions(idle_minutes=int(self.config["ui"].get("lock_minutes", 15))), safety.Tries(self.store)
        sessions.on_fail = lambda remote: tries.wrong(remote, not auth.is_loopback(remote))
        self.mac_safety()
        return sessions, tries

    def mac_safety(self, anew: bool = False) -> dict:
        """What this Mac says about its safety (FileVault, Time Machine) -- asked beside the page, which never waits for it: every
        three hours (the schedule) and, while something is wrong, at every look (half a minute apart at least), so that what was
        put right soon goes. An answer older than six hours says nothing any more. anew: Time Machine was just told something else."""
        (at, got), now = self._mac_safety, time.time()
        wrong = got.get("filevault") == "off" or got.get("destination") is False or got.get("time_machine") == "excluded"
        if sys.platform == "darwin" and not self.DEMO and (anew or abs(now - self._mac_asked) > (30 if wrong else 3 * 3600)):
            self._mac_asked = now

            def ask() -> None:
                said = {"filevault": safety.filevault(), "destination": safety.destination(), "time_machine": timemachine_status(self.data_dir)}
                if self._mac_asked == now:                   # (asked anew meanwhile: that answer counts)
                    self._mac_safety = (now, said)
            threading.Thread(target=ask, name="kontor-safety", daemon=True).start()
        return got if abs(now - at) <= 6 * 3600 else {}

    def backup_made(self, day: Any) -> None:
        """The day of the last backup is kept (how long ago it is: safety.py) -- a backup made or restored never fails for it."""
        try:
            self.store.update(safety.FILE, lambda d: d.update(backup=safety.later(d.get("backup"), day, date.today())), {})
        except (OSError, StoreError) as e:
            log.warning("The day of the backup not kept: %s", type(e).__name__)

    def conflicts_count(self, kat: Optional[dict] = None) -> int:
        """How many conflicts are open -- kept per state read from MoneyMoney; counted anew with another one, and where the
        categories' state is saved (kat given). Nothing read yet (signed in a moment ago): none known, nothing kept."""
        led, kept = self.ledger, getattr(self, "_conflicts_n", None)
        if led is None:
            return 0
        if kat is not None or kept is None or kept[0] != id(led):
            try:
                self._conflicts_n = (id(led), len(categorize.open_conflicts(kat if kat is not None else categorize.load(self.store), led)))
            except Exception:                            # not signed in (no data): none known
                return 0
        return self._conflicts_n[1]


# ---------------------------------------------------------------------------
# Demo: Kontor with made-up data, to show it to someone without showing your data
# ---------------------------------------------------------------------------
def _demo_no_helper(data: bytes) -> dict:
    """The demo starts (and builds) no helper at the Mac: a PDF or a picture is not read there (text recognition)."""
    raise receipt_text.TextUnavailable(tr("s_demo_beleg_nicht"))


DEMO_LOCK = threading.Lock()
DEMO_PREFIX = "kontor-demo-"           # its data folder: a temporary folder of its own, gone at its end (or at the next start)
# What the demo answers -- everything else is refused (a new request is refused there until it is put into one of these lists;
# tests/test_security.py makes sure every request of the service is in one of them). Reading its own data, the pages, the
# assistant's questions; never anything about this Mac, its files, programs, network, updates, access or the real Kontor.
DEMO_GET = frozenset(("/api/status", "/api/dataset", "/api/config", "/api/accounts", "/api/categories", "/api/sync", "/api/runs",
                      "/api/transactions", "/api/transactions/balance", "/api/transaction", "/api/receipts", "/api/receipts/auto", "/api/receipts/file", "/api/receipts/invoice", "/api/export/property.xlsx", "/api/package/export",
                      "/api/assistant/status", "/api/assistant/example", "/api/assistant/chats", "/api/assistant/chat", "/api/assistant/changes", "/api/assistant/poll", "/api/assistant/file",
                      "/api/assistant/invoice", "/api/find", "/api/find/meaning",
                      "/api/help", "/api/check/status", "/api/history", "/api/categories/positions", "/api/categories/written", "/api/categories/outcome",
                      "/api/categories/conflicts", "/api/categories/unassigned", "/api/categories/proposals", "/api/categories/doubts", "/api/properties/template",
                      "/api/price_index", "/api/reminders", "/api/deadlines", "/api/vat", "/api/vat/rates", "/api/tax/forms", "/api/tax/distribution", "/api/tax/package",
                      "/api/properties/invoices", "/api/properties/invoice.pdf", "/api/properties/index_letter.pdf", "/api/letterhead/sample.pdf", "/api/properties/depreciation",
                      "/api/accounting", "/api/accounting/file", "/api/accounting/original", "/api/accounting/statement", "/api/accounting/figures", "/api/accounting/beside",
                      "/api/properties/reminder.pdf",
                      "/api/area_reports", "/api/area_report.pdf",
                      "/api/properties/charges", "/api/properties/charges.pdf"))      # (the demo: the index this version holds, never fetched)
DEMO_GET_PREFIX = ("/api/export/",)    # the Excel files of the pages
DEMO_POST = frozenset(("/api/lock", "/api/config", "/api/rules/preview", "/api/rules/today", "/api/check", "/api/sync", "/api/sync/gaps", "/api/bookings/reject",
                       "/api/bookings/plan", "/api/bookings/restore", "/api/bookings/refresh", "/api/run", "/api/report", "/api/report/rebuild",
                       "/api/accounting/upload", "/api/accounting/update", "/api/accounting/delete", "/api/accounting/arrange", "/api/vat/form",      # (its own files; a PDF is not read there)
                       "/api/plan", "/api/history", "/api/history/import", "/api/receipts/upload", "/api/receipts/remove", "/api/receipts/update", "/api/receipts/auto",
                       "/api/categories/assign", "/api/categories/proposals", "/api/categories/doubts", "/api/categories/positions", "/api/categories/areas",
                       "/api/categories/undo", "/api/categories/conflicts", "/api/categories/rules", "/api/properties", "/api/properties/calculate", "/api/investments", "/api/deadlines",
                       "/api/assistant/ask", "/api/assistant/add", "/api/assistant/stop", "/api/assistant/reset", "/api/assistant/page", "/api/assistant/confirm",
                       "/api/assistant/listen", "/api/assistant/transcribe", "/api/assistant/attach", "/api/assistant/chats/delete", "/api/assistant/undo",
                       "/api/assistant/memory/undo", "/api/assistant/memory/offer",          # (notes of the demo's own memory, under its answers)
                       "/api/confirm"))         # Face ID for a change from the iPhone whose passkey opened it (the real Kontor's devices)
# ... and what it never answers (named, so that a request is never in no list at all)
DEMO_NEVER = frozenset(("/api/sync/look", "/api/transactions/manual", "/api/transactions/manual/withdraw", "/api/setup", "/api/setup/steps", "/api/login", "/api/touchid", "/api/touchid/switch", "/api/password", "/api/offline/verifier", "/api/actions", "/api/log",
                        "/api/remote", "/api/remote/acl", "/api/timemachine", "/api/timemachine-exclusion", "/api/diagnostics", "/api/update/status",
                        "/api/update/check", "/api/update/install", "/api/language", "/api/securities/lookup", "/api/history/mm-status",
                        "/api/history/mm-import", "/api/history/mm-reveal", "/api/file/choose", "/api/file/open", "/api/file/reveal",
                        "/api/properties/file", "/api/investments/file", "/api/properties/documents", "/api/investments/documents",          # (files of this Mac linked to an investment)
                        "/api/properties/invoice", "/api/properties/charges/letter", "/api/properties/index_letter",       # (a letter made: a file written into the receipts folder)
                        "/api/properties/reminder",                                                  # (likewise)
                        "/api/area_report", "/api/area_report/file",                                 # (a report made: likewise)
                        "/api/backup", "/api/backup/restore", "/api/reset", "/api/uninstall", "/api/key/renew", "/api/storage/notice", "/api/mac-app/open", "/api/safety", "/api/safety/mine",
                        "/api/quit", "/api/package/import", "/api/receipts/link", "/api/receipts/open", "/api/receipts/export", "/api/receipts/tax-package",
                        "/api/assistant/settings", "/api/assistant/check", "/api/assistant/runtime/install", "/api/assistant/runtime/remove",
                        "/api/assistant/model/files", "/api/assistant/model/download", "/api/assistant/model/cancel", "/api/assistant/model/delete",
                        "/api/assistant/web", "/api/assistant/server", "/api/assistant/update-all", "/api/assistant/load",
                        "/api/assistant/memory", "/api/assistant/memory/export", "/api/assistant/memory/import", "/api/assistant/memory/import/undo",
                        # the iPhones added at the Mac and their passkeys: the demo knows none (a sign-in with one opens the demo in the real Kontor)
                        "/api/passkey/options", "/api/passkey/login", "/api/pair/begin", "/api/pair/finish", "/api/devices",
                        "/api/devices/pair", "/api/devices/set", "/api/devices/remove",
                        "/api/python", "/api/warehouse"))
DEMO_FIXED = ("ui", "receipts", "updates", "assistant")    # settings of the demo no page changes (how it looks and works)
DEMO_SESSIONS = 20                     # at the same time at most
DEMO_IDLE = 2 * 3600                   # seconds without any session (locked, closed): then it ends, its folder goes


def demo_allowed(method: str, path: str, body: Optional[dict] = None) -> bool:
    """Does the demo answer this request? (Within an allowed one: no file of this Mac linked to an investment.)"""
    if method == "GET":
        return path in DEMO_GET or path.startswith(DEMO_GET_PREFIX)
    if path in ("/api/properties", "/api/investments") and str((body or {}).get("action") or "") == "doc_add":
        return False
    return path in DEMO_POST


class DemoApp(App):
    """Kontor with made-up data (demo.py), to show it: a world of its own in place of MoneyMoney (nothing is read from or written
    to MoneyMoney), its own data folder (temporary, encrypted with a key only in memory, removed at its end) and sessions --
    opened only with the real Kontor's sign-in. It never reads the real data folder, sessions, conversations, memory or receipts,
    of the real settings only how Kontor looks and works (language, lock, the assistant); it answers only DEMO_GET / DEMO_POST.
    The assistant answers with the same model as the real Kontor (a model knows nothing of anyone) and the same rights (the
    internet too, with the real Kontor's keys for Tavily and Claude and their counts) -- with a conversation, saved conversations,
    memory and changes of its own."""
    DEMO = True

    def __init__(self, real: "App", box: "DemoBox"):
        d = tempfile.mkdtemp(prefix=DEMO_PREFIX)
        try:
            store = Store(d, secrets.token_bytes(32))
            std = sorted(categorize.STANDARD)                   # MoneyMoney's default category: named as in the real one
            self.world = demo.World(date.today(), std[0] if len(std) == 1 else "Unkategorisiert")
            store.save("config.json", demo.config(self.world, real.config, os.path.join(d, "Belege")))
            store.save("state.json", self.world.state())
            super().__init__(store, d, bridge_factory=self.world.bridge)
        except Exception:
            shutil.rmtree(d, ignore_errors=True)
            raise
        self.box = box
        DEMO_LIVE.add(d)
        self._peer = lambda: real.assistant                     # the model it shares (nothing else of the real Kontor)
        self._real_open = lambda: real.store.is_open
        self._real_config = lambda: real.config

    def mm_ready(self) -> bool:
        """The demo's MoneyMoney is its own, in memory: always there."""
        return True

    def follow_real(self) -> None:
        """The real Kontor's settings of the assistant, "from elsewhere only look" and the lock (changed there meanwhile): taken over
        at each sign-in to the demo and every half minute."""
        if not self._real_open():
            return
        rc = self._real_config()
        ui = dict(self.config.get("ui") or {})
        for k in ("remote_read_only", "lock_minutes"):
            if k in (rc.get("ui") or {}):
                ui[k] = rc["ui"][k]
            else:
                ui.pop(k, None)
        self.config = dict(self.config, assistant=copy.deepcopy(rc.get("assistant") or {}), ui=ui)
        self.sessions.set_idle(int(ui.get("lock_minutes", 15)))

    @property
    def assistant(self) -> "assistant_mod.Assistant":
        """Its own assistant -- it starts (and builds) no helper at the Mac: a PDF or a picture is not read in the demo."""
        a = App.assistant.fget(self)
        if a.hooks.get("receipt_text") is not _demo_no_helper:
            a.hooks.update(receipt_text=_demo_no_helper, receipt_invoices=_demo_no_helper, receipt_layout=_demo_no_helper, receipt_pictures=_demo_no_helper)
        return a

    def page_layout(self, data: bytes) -> dict:
        return _demo_no_helper(data)

    def assistant_peer(self) -> Optional["assistant_mod.Assistant"]:
        """The real Kontor's assistant: its model is the one the demo's assistant asks (assistant.Assistant) -- none while nobody
        signed in to the real Kontor since its start (its settings are data): the demo's assistant is then switched off."""
        return self._peer() if self._real_open() else None

    def apply_language(self) -> None:
        """The language is the real Kontor's (it holds for the whole service)."""

    @property
    def categories_raw(self) -> list:
        return self._categories_raw

    @categories_raw.setter
    def categories_raw(self, cats: list) -> None:
        self._categories_raw = cats                              # (the default category counts for the whole service: the real one's)

    def save_config(self, cfg: dict) -> None:
        cfg = dict(cfg)
        for k in DEMO_FIXED:                                     # whatever a page sends: as at the start of the demo
            if k in self.config:
                cfg[k] = copy.deepcopy(self.config[k])
            else:
                cfg.pop(k, None)
        super().save_config(cfg)

    def shown(self, obj: Any) -> Any:
        """An answer of the demo: its settings go out without the assistant's (they are the real Kontor's -- the model set up
        on this Mac, the websites trusted there; the demo's pages need none of it) and without the path of its folder on
        this Mac (where its receipts lie: as in its status)."""
        def bare(c: dict) -> dict:
            c = {k: v for k, v in c.items() if k != "assistant"}
            if isinstance(c.get("receipts"), dict) and c["receipts"].get("folder"):
                c["receipts"] = dict(c["receipts"], folder="")
            return c
        if isinstance(obj, dict) and isinstance(obj.get("config"), dict):
            return dict(obj, config=bare(obj["config"]))
        if obj is self.config or (isinstance(obj, dict) and "assistant" in obj and "ui" in obj):     # (also settings saved meanwhile)
            return bare(obj)
        return obj

    def tailscale(self, fresh: bool = False) -> dict:
        return {"found": False}

    def exposed(self) -> bool:
        return self.box.real.exposed()

    def exposure_block(self, wait: float = 0.0) -> Optional[str]:
        return self.box.real.exposure_block(wait)

    def start_remote(self) -> None:
        return None

    def request_restart(self, why: str = "") -> None:
        return None

    def offline_copy(self) -> bool:
        return False

    def _refuse(self, *a, **k):
        raise ValueError(tr("s_demo_nicht_moeglich"))

    uninstall = uninstall_key = uninstall_finish = historie_einlesen = securities_lookup = _refuse

    def status(self, loopback: bool, frisch: bool = False) -> dict:
        st = super().status(loopback, frisch)
        st["moneymoney"].update(running=True, locked=False)
        st.update(demo=True, mac_app=None, update=None, touchid=False, touchid_active=False,
                  storage=dict(st["storage"], folder="", program_folder=""), receipts={"folder": ""})
        return st

    def dispose(self) -> None:
        """The end of the demo: its answers stop, its folder goes (with everything shown, uploaded or asked in it)."""
        self.stop.set()
        self.sessions.drop_all()
        a = self._assistant
        try:
            self.assistant_stop()                                # its own answer only; the shared model runs on
        except Exception:  # pragma: no cover
            log.exception("Demo: assistant")
        until = time.time() + 20                                 # its answer, a sync or report still running: finished first
        while (self.running or self.rebuild_running or (a is not None and a.job is not None and not a.job.done)) and time.time() < until:
            time.sleep(0.05)
        shutil.rmtree(self.data_dir, ignore_errors=True)
        DEMO_LIVE.discard(self.data_dir)
        t = threading.Timer(120, shutil.rmtree, (self.data_dir,), {"ignore_errors": True})      # what a request still on its way wrote after
        t.daemon = True
        t.start()


class DemoBox:
    """The demo of a Kontor: at most one at a time, opened from the sign-in page with the same sign-in (password or Touch ID,
    "demo": true). Locked like the real Kontor, it stays and opens again as it was -- until DEMO_IDLE without any session, or
    until the service ends: then its folder goes, and the next sign-in to the demo starts a new world."""
    REAP_SECONDS = 30

    def __init__(self, real: "App"):
        self.real = real
        self.lock = threading.Lock()
        self.app: Optional["DemoApp"] = None
        self.handler = None                  # its request handler (make_handler), set with it
        self.idle_since: Optional[float] = None       # since when it has no session (it ends after DEMO_IDLE)
        # folders a service before this one left behind -- with the first request after its start: all of them (a running service
        # has none of its own yet); else (tests, several Kontors in one process) only old ones of no demo alive here
        remove_stale_demos(0 if real.restart_allowed else 600)

    def current(self) -> Tuple[Optional["DemoApp"], Any]:
        return self.app, self.handler

    def open_session(self, remote: str, handler_for: Callable[["DemoApp"], Any], via: str = "password", opened_by: Optional[str] = None) -> dict:
        """A session in the demo (started if there is none) -- only after a sign-in: the session. handler_for: make_handler;
        opened_by: the iPhone whose passkey opened it (its removal ends the session)."""
        with self.lock:
            if self.app is None:
                remove_stale_demos(0 if self.real.restart_allowed else 600)
                d = DemoApp(self.real, self)
                try:
                    until = time.time() + 120                    # the world read, the rules booked (after a sync of the real Kontor that runs) ...
                    while d.do_run(False, True).get("status") == "already_running" and time.time() < until:
                        time.sleep(0.5)
                    d.rebuild_report(wait=True, grund="demo", timeout=120)     # ... and the figures there when its first page opens
                    self.app, self.handler = d, handler_for(d)
                except Exception:
                    d.dispose()
                    raise
                threading.Thread(target=self._reap, args=(d,), name="kontor-demo", daemon=True).start()
                log.info("Demo started")
            elif self.app.sessions.active() >= DEMO_SESSIONS:
                raise ValueError(tr("s_demo_zu_viele"))
            self.idle_since = None
            self.app.follow_real()
            return self.app.sessions.create(remote, via, opened_by=opened_by)

    def end(self, only: Optional["DemoApp"] = None, idle: bool = False) -> None:
        """Ends the demo (idle: only once it has had no session for DEMO_IDLE)."""
        with self.lock:
            d = self.app
            if d is None or (only is not None and d is not only):
                return
            if idle:
                if d.sessions.active():
                    self.idle_since = None
                    return
                self.idle_since = self.idle_since or time.time()
                if time.time() - self.idle_since < DEMO_IDLE:
                    return
            self.app, self.handler = None, None
        d.dispose()
        log.info("Demo ended")

    def _reap(self, d: "DemoApp") -> None:
        while self.app is d:
            time.sleep(self.REAP_SECONDS)
            if not self.real.store.is_open:                      # the real Kontor locked its data again (reset, a key that failed)
                self.end(d)
                return
            d.follow_real()
            self.end(d, idle=True)


DEMO_LIVE: set = set()                 # folders of the demos alive in this process (never removed as left behind)


def remove_stale_demos(age: float = 600.0) -> int:
    """Folders of demos a stopped service left behind (encrypted with a key that went with it; receipts uploaded in it are not):
    those not touched for age seconds and of no demo alive in this process."""
    n = 0
    base = tempfile.gettempdir()
    for name in os.listdir(base):
        p = os.path.join(base, name)
        if name.startswith(DEMO_PREFIX) and p not in DEMO_LIVE and os.path.isdir(p) and not os.path.islink(p) and time.time() - os.path.getmtime(p) > age:
            shutil.rmtree(p, ignore_errors=True)
            n += 1
    return n


# ---------------------------------------------------------------------------
# Excel-Exporte
# ---------------------------------------------------------------------------

def _last(d: dict, months: List[str]):
    for m in reversed(months):
        if d.get(m) is not None:
            return d[m]
    return None


def merged_name(m: dict, members: List[dict], values: Callable[[dict], dict], cols: list) -> str:
    """The name of accounts combined in a table with these columns, as the page names them (app.js mrgName): yours, else that
    of the newest of them with a balance in the last column where any has one (2024 alone: the account of then), else the
    newest. Newest: its first balance latest; the same month: the later one in MoneyMoney's order."""
    if m.get("name"):
        return m["name"]
    start = lambda r: next((k for k in sorted(r.get("amounts") or {}) if abs((r["amounts"][k] or 0.0)) >= 0.005), "")
    newest = lambda rs: max(enumerate(rs), key=lambda x: (start(x[1]), x[0]))[1]["name"]
    for c in reversed(cols):
        has = [r for r in members if abs(_last(values(r), c[1]) or 0.0) >= 0.005]
        if has:
            return newest(has)
    return newest(members) if members else ""


EXPORT_FILE_KEYS = {"balance": "xf_balance", "cashflow": "xf_cashflow", "planning": "xf_planning", "tax": "xf_tax", "transactions": "xf_transactions",
                    "holdings": "xf_holdings", "receipts": "xf_receipts", "accounts": "xf_accounts"}       # Dateiname je Export (Sprachkatalog)


def is_combination(uuid: str) -> bool:
    """The id of accounts you combined, as the balance sheet names their row (report.merged_accounts: "m:<id>[:<position>]") --
    no account of MoneyMoney has one like it."""
    return str(uuid).startswith("m:")


def single_account(app: "App", uuid: str) -> bool:
    """Is this one account of MoneyMoney (not a group, not accounts you combined -- those have no balances of their own)?
    Without MoneyMoney read: as the last report knew it."""
    if app.ledger is not None:
        acc = app.ledger.accounts.get(uuid)
        return acc is not None and not acc.group
    return any(x.get("uuid") == uuid and not x.get("group") for x in (app.store.load_shared("dataset.json", {}) or {}).get("accounts", []))


def account_history(app: "App", uuid: str, quelle: Optional[str] = None) -> dict:
    """Verlauf eines Kontos fuer das Verlauf-Fenster. Mit MoneyMoney-Stand im Speicher direkt fuer dieses eine Konto
    gerechnet (Millisekunden, unabhaengig vom Neubau der gesamten Auswertung), sonst aus dem letzten Bericht."""
    st = app.store.load_shared("state.json", {}) or {}
    hist = dict((st.get("history") or {}).get(uuid) or {})
    snaps = {mk: v[uuid] for mk, v in (st.get("snapshots") or {}).items() if uuid in v}
    mmh = app.store.load_shared(MM_HISTORY_FILE, {}) or {}
    mmv, mm_start = dict((mmh.get("accounts") or {}).get(uuid) or {}), (mmh.get("opening") or {}).get(uuid)
    vcfg = (app.config.get("balance") or {}).get("history_source") or {}
    explizit = next((v for ref, v in vcfg.items() if ref.split("|")[0].strip() == uuid and v in ("transactions", "balances")), None)
    ledger = app.ledger
    acc = ledger.accounts.get(uuid) if ledger is not None else None
    if acc is not None and acc.group:                    # a group of accounts has no balances of its own
        raise ValueError(tr("s_verlauf_nur_konto"))
    ds = app.store.load_shared("dataset.json", {}) or {}
    kinfo = next((x for x in ds.get("accounts", []) if x.get("uuid") == uuid), {})
    if is_combination(uuid):                             # accounts you combined are only their sum, never a history of their own
        raise ValueError(tr("s_verlauf_nicht_zusammengefasst"))
    depot = bool(acc.portfolio) if acc else bool(kinfo.get("depot"))
    q = quelle or explizit or ("balances" if depot else "transactions")
    out = {"account": uuid, "name": acc.name if acc else kinfo.get("name", ""), "source": q, "source_explicit": bool(explizit or quelle),
           "source_saved": explizit or ("balances" if depot else "transactions"),
           "depot": depot, "manual": hist, "recorded": snaps, "moneymoney": mmv, "amounts": {}, "hint": None, "anchor": [],
           "live": acc is not None, "report_running": app.bericht_status().get("running", False)}
    if acc is not None:
        today = date.today()
        months = account_months(ledger, acc, today, list(hist) + list(mmv) + (list(snaps) if depot else []))
        werte, hinweis, anker = account_balance_series(ledger, acc, months, q, st.get("snapshots") or {}, hist, today, app.config, mmv, mm_start)
        out.update({"amounts": werte, "hint": hinweis, "anchor": anker})
        # Pruefung der Rueckrechnung: vorgemerkte Umsaetze, Anfangssaldo vor der ersten Buchung
        alle = ledger.transactions(uuid, booked_only=False)
        vorgemerkt = [t for t in alle if not t.booked]
        gebucht = [t for t in alle if t.booked]
        info = {"pending_count": len(vorgemerkt), "pending_sum": round(sum(t.amount for t in vorgemerkt), 2),
                "bookings": len(gebucht), "first_booking": min((t.booking_date for t in gebucht), default=None),
                "opening_balance": round(acc.balance - sum(t.amount for t in gebucht), 2)}
        if info["first_booking"]:
            info["first_booking"] = info["first_booking"].isoformat()
        out["check"] = info
    else:
        for b in ds.get("areas", {}).values():
            for r in (b.get("balance") or {}).get("rows") or []:
                if r.get("id") == uuid:
                    out["amounts"] = r.get("amounts") or {}
    return out


_PLAIN_NUMBER = re.compile(r"[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+-]?\d+)?")


def only_numbers(o: Any) -> bool:
    """Does o hold real numbers wherever a number stands -- no NaN, no Infinity (what JSON cannot say)?"""
    try:
        json.dumps(o, allow_nan=False, default=str)
        return True
    except ValueError:
        return False


def number_in(v) -> float:
    """An amount as the pages send it: a number, or its plain text (digits and at most one decimal sign). A text with group
    signs ("1.234,56", "250,000.00") is refused rather than read one way or the other -- the page turns what you type into a
    number, in the notation of your language."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        x = float(v)
    elif isinstance(v, str) and _PLAIN_NUMBER.fullmatch(v.strip().replace("\u2212", "-")):          # (the minus as the pages show it)
        x = float(v.strip().replace("\u2212", "-").replace(",", "."))
    else:
        raise ValueError(tr("s_zahl_unlesbar") % str(v)[:40])
    if x != x or x in (float("inf"), float("-inf")):
        raise ValueError(tr("s_zahl_unlesbar") % str(v)[:40])
    if abs(x) > AMOUNT_MAX:
        raise ValueError(tr("s_zahl_zu_gross") % str(v)[:40])
    return x


LOAN_MODELS = ("remaining_debt_monthly", "yearly_base")      # how a loan's interest is planned (as the booking rules have it)


def plan_percent(v) -> float:
    """A rate of the planning in % a year (an increase, the inflation, a return, a loan's interest): a number within
    report.PLAN_RATE_MIN ... PLAN_RATE_MAX. Anything else is refused -- below -100 % the plan could not be calculated at all
    (the area stopped), and nothing is cut to fit without saying so."""
    x = number_in(v)
    if not PLAN_RATE_MIN <= x <= PLAN_RATE_MAX:
        raise ValueError(tr("s_plan_prozent") % ("%g" % PLAN_RATE_MIN, "%g" % PLAN_RATE_MAX, str(v)[:20]))
    return x


def plan_horizon(v) -> int:
    """How many months the planning looks ahead: a whole number from 1 to 240 (as the page offers it)."""
    x = number_in(v)
    if x != int(x) or not 1 <= x <= 240:
        raise ValueError(tr("s_plan_horizont") % str(v)[:20])
    return int(x)


def plan_share(v) -> float:
    """The share of another area's net worth an account follows: from 0 to 1."""
    x = number_in(v)
    if not 0 <= x <= 1:
        raise ValueError(tr("s_plan_anteil") % str(v)[:20])
    return x


def _named(v, what: str) -> dict:
    """A part of a request that holds entries by name (not sent, or null: none). Anything else is refused."""
    if v is None:
        return {}
    if not isinstance(v, dict):
        raise ValueError(tr("s_ungueltige_anfrage_s") % what)
    return v


def month_in(v, gone: bool = False) -> str:
    """A month as the pages send it: YYYY-MM with a month from 01 to 12 (a day after it is cut off). Anything else is refused
    ("2019-13", "2019-00", "03/2027", "2027-Q1": the history counted on from a month 13 without end, an event in "Q1" stopped
    the planning, and a backup holding either could not be read back). gone: the entry is being taken out -- then as it is."""
    mk = str(v or "").strip()[:7]                        # (blanks around it are none of it: the pages check it trimmed)
    if MONTH_KEY.fullmatch(mk) is None:
        if gone:
            return str(v)
        raise ValueError(tr("s_monat_unlesbar") % str(v)[:20])
    return mk


def account_history_set(app: "App", body: dict) -> dict:
    uuid = str(body.get("account") or "")
    if not uuid:
        raise ValueError(tr("s_konto_fehlt"))
    if not single_account(app, uuid):                    # month-end balances only of a single account -- never of accounts you
        raise ValueError(tr("s_verlauf_nur_konto" if not is_combination(uuid) and app.ledger is not None and uuid in app.ledger.accounts
                            else "s_verlauf_nicht_zusammengefasst"))          # combined (only their sum), nor of a group
    n = 0
    sent: Dict[str, Optional[float]] = {}          # read before anything is changed: one value that is no number, and nothing is saved
    for key, v in _named(body.get("amounts"), "amounts").items():
        mk = month_in(key, gone=v in (None, ""))         # (a month that is none can still be taken out)
        sent[mk] = None if v in (None, "") else number_in(v)

    def _apply(st):
        nonlocal n
        hist = st.setdefault("history", {}).setdefault(uuid, {})
        for mk, v in sent.items():
            if v is None:
                hist.pop(mk, None)
            else:
                hist[mk] = v
            n += 1
        if body.get("delete"):
            st["history"].pop(uuid, None)
        if not hist:
            st["history"].pop(uuid, None)
    with ENTRY_LOCK:
        app.store.update("state.json", _apply, {})
    if body.get("source") in ("transactions", "balances"):
        with RULES_LOCK:
            cfg = copy.deepcopy(app.config)
            cfg.setdefault("balance", {}).setdefault("history_source", {})
            ref = next((("%s | %s" % (k["uuid"], k["name"])) for k in (app.store.load_shared("dataset.json", {}) or {}).get("accounts", []) if k["uuid"] == uuid), uuid)
            for k in list(cfg["balance"]["history_source"]):
                if k.split("|", 1)[0].strip() == uuid:
                    cfg["balance"]["history_source"].pop(k)
            cfg["balance"]["history_source"][ref] = body["source"]
            app.save_config(cfg)
    ok, err = app.rebuild_report(wait=bool(body.get("wait")), grund="history")
    log.info("History of account %s: %d month(s) changed%s", uuid[:8], n, (", source " + body["source"]) if body.get("source") in ("transactions", "balances") else "")
    return {"ok": True, "report": ok, "text": err, "history": account_history(app, uuid)}


PLAN_STEPS = 50          # how many changes of the planning can be taken back, the last first (kept in memory, never on the disk)


def plan_update(app: "App", body: dict) -> dict:
    """A change of an area's planning. Saved, the answer names its step ("undo"): sent back as {"undo": step}, it puts the
    area's settings back exactly as they were before -- only while nothing else changed them since."""
    with ENTRY_LOCK:
        if body.get("undo"):
            return _plan_undo(app, str(body["undo"]))
        area = str(body.get("area") or (app.store.load_shared("dataset.json", {}) or {}).get("main_area") or "")          # (as _plan_update reads it)
        was = copy.deepcopy(app.plan_all()["areas"].get(area))
        r = _plan_update(app, body)
        now = app.plan_all()["areas"].get(area)
        if now != was:
            step = secrets.token_hex(6)
            app.plan_steps = app.plan_steps[-(PLAN_STEPS - 1):] + ((step, area, was, copy.deepcopy(now)),)
            r = dict(r, undo=step)
        return r


def _plan_undo(app: "App", step: str) -> dict:
    """Takes a change of the planning back: the area's settings as they were before it -- refused when they are no longer what
    the change left (changed again meanwhile: here, on another device, by the assistant, an account renamed)."""
    plan_all = app.plan_all()
    x = next((s for s in app.plan_steps if s[0] == step), None)
    if x is None or plan_all["areas"].get(x[1]) != x[3]:
        raise ValueError(tr("s_plan_zurueck_anders"))
    if x[2] is None:
        plan_all["areas"].pop(x[1], None)
    else:
        plan_all["areas"][x[1]] = copy.deepcopy(x[2])
    app.store.save("plan.json", plan_all)
    app.plan_steps = tuple(s for s in app.plan_steps if s[0] != step)
    return {"ok": True, "undone": step, "plan": plan_all["areas"].get(x[1], {})}


def _plan_rule_set(rule: dict, body: dict, area: bool = False) -> Set[str]:
    """Writes the fields of a planning rule the request names (method, amount, increase) into rule; empty: the level above
    counts again. The fields that changed: "method" (with its amount), "increase"."""
    was = plan_rule(rule, area)
    if "method" in body:
        m = body.get("method") or ""
        if m and m not in (PLAN_AREA_METHODS if area else PLAN_METHODS):
            raise ValueError(tr("s_plan_methode"))
        if m:
            rule["method"] = str(m)
        else:
            rule.pop("method", None)
    for fld, dst in ((() if area else (("amount", "amount"),)) + (("increase", "increase_percent_pa"),)):
        if fld in body:
            v = body.get(fld)
            if v is None or str(v).strip() == "":
                rule.pop(dst, None)
            else:
                rule[dst] = plan_percent(v) if fld == "increase" else number_in(v)
    if rule.get("method") in ("fix", "yearly_amount"):     # the amount is the method's: kept only where the method uses it
        rule.setdefault("amount", 0.0)
    else:
        rule.pop("amount", None)
    now = plan_rule(rule, area)
    return {f for f, ks in (("method", ("method", "amount")), ("increase", ("increase_percent_pa",))) if any(was.get(k) != now.get(k) for k in ks)}


def _plan_tidy(plan: dict) -> None:
    """Empty rules, categories and rows go (nothing of yours is in them)."""
    rows = plan.get("rows") if isinstance(plan.get("rows"), dict) else {}
    for key in list(rows):
        cfg = rows[key]
        if isinstance(cfg, dict):
            cats = cfg.get("categories") if isinstance(cfg.get("categories"), dict) else None
            for c in list(cats or {}):
                if isinstance(cats[c], dict) and not cats[c].get("amounts"):
                    cats[c].pop("amounts", None)
                if not cats[c]:
                    cats.pop(c)
            if cats is not None and not cats:
                cfg.pop("categories", None)
            if not cfg.get("amounts"):
                cfg.pop("amounts", None)
        if not cfg:
            rows.pop(key)
    if "rows" in plan and not rows:
        plan.pop("rows", None)
    d = plan.get("defaults")
    if isinstance(d, dict):
        for side in list(d):
            if not d[side]:
                d.pop(side)
        if not d:
            plan.pop("defaults", None)


def _plan_run(app: "App", bereich: str, plan: dict) -> Optional[dict]:
    """The planning of an area with these settings (as the pages would show it), to see what a change does."""
    raw = (app.store.load_shared("dataset.json", None) or {}).get("areas") or {}
    if bereich not in raw or "error" in raw[bereich]:
        return None
    b = copy.deepcopy(raw[bereich])
    cfg = with_property_categories(app.config, app.ledger)
    try:
        apply_plan(b, plan, cfg, immo=immo_for_plan(cfg, bereich, immo_results(cfg, date.today())),
                   ledger_resolve=app.ledger.resolve if app.ledger is not None else None)
    except Exception:
        # Settings the plan cannot be calculated with (the area shows Kontor's standard meanwhile, see App.dataset): what a
        # change does to the figures cannot be told -- and the change is not held up for that: it may be the very one that
        # puts them right (a rule or a rate changed on the page asks first, and stopped here with the calculation's error)
        return None
    return b


def _plan_conflicts(app: "App", bereich: str, before: dict, after: dict, change: dict) -> Tuple[dict, dict]:
    """What a changed rule sits above: your own rules further down that set what it changes, and your own values whose
    suggestion it changes -- each with what would come instead. And the settings with all of them replaced by the change."""
    repl = copy.deepcopy(after)
    rows = repl.get("rows") if isinstance(repl.get("rows"), dict) else {}
    ds_old = _plan_run(app, bereich, before)
    zs = {s["name"] + "/" + z["row"]: (s["name"], z) for s in (ds_old or {}).get("cashflow", {}).get("sections", []) for z in s["rows"]}
    found_rules: List[dict] = []
    taken: List[Tuple[dict, dict, dict]] = []           # (a rule found, where it stood, what was taken out of it)

    def lower(cfg: Any, fields: Set[str], key: str, cat: Optional[str]) -> None:
        own = plan_rule(cfg)
        hit = {f for f in fields if ("method" if f == "method" else "increase_percent_pa") in own}
        if hit:
            out = {k: cfg.pop(k) for k in ((("method", "amount") if "method" in hit else ()) + (("increase_percent_pa",) if "increase" in hit else ())) if k in cfg}
            found_rules.append({"row": key, "category": cat, "own": own})
            taken.append((found_rules[-1], cfg, out))

    def reaches(key: str) -> bool:                       # a position the area's default plans (not a fixed row, not a one-off)
        sec, z = zs.get(key, (key.split("/", 1)[0], {}))
        return ((z.get("plan") or {}).get("rule") or {}).get("from") != "fixed" and not plan_one_off(sec, z)

    def side_of(key: str) -> str:                        # the side that plans a row: investment income income's (report.plan_sec)
        sec, z = zs.get(key, (key.split("/", 1)[0], {}))
        return plan_sec(sec, z)
    if change["level"] == "area":
        for side, fields in change["sides"].items():
            for key, cfg in rows.items():
                sec = side_of(key)
                here = {f for f in fields if sec in (PLAN_SIDES[side] if f == "method" else (side,))}
                if not here or not isinstance(cfg, dict) or not reaches(key):
                    continue
                lower(cfg, here, key, None)
                for cat, cc in (cfg.get("categories") or {}).items():
                    lower(cc, here, key, cat)
    elif change["level"] == "position" and isinstance(rows.get(change["key"]), dict):
        for cat, cc in (rows[change["key"]].get("categories") or {}).items():
            lower(cc, change["fields"], change["key"], cat)
    ds_new = _plan_run(app, bereich, repl)
    if ds_old is None or ds_new is None:
        return {"values": [], "rules": found_rules}, repl
    new_rows = {s["name"] + "/" + z["row"]: z for s in ds_new["cashflow"]["sections"] for z in s["rows"]}
    old_rows = {s["name"] + "/" + z["row"]: z for s in ds_old["cashflow"]["sections"] for z in s["rows"]}

    def plan_of(z: Optional[dict], cat: Optional[str]) -> dict:
        if z is None:
            return {}
        if cat is None:
            return z.get("plan") or {}
        return next(((d.get("plan") or {}) for d in z.get("details") or [] if (d.get("category") or "") == cat), {})
    for r in found_rules:                                # what comes instead: the rule in effect after the change
        r["new"] = {k: v for k, v in (plan_of(new_rows.get(r["row"]), r["category"]).get("rule") or {}).items() if k in ("method", "amount", "increase", "from", "inc_from")}
    for r, cfg, out in taken:                            # what the change would set anyway is no conflict: it stays (the figures are the same)
        same = (out.get("method") is None or (out["method"] == r["new"].get("method") and out["method"] not in ("fix", "yearly_amount"))) \
            and (out.get("increase_percent_pa") is None or abs(float(out["increase_percent_pa"]) - float(r["new"].get("increase") or 0.0)) < 1e-9)
        if same:
            cfg.update(out)
            found_rules.remove(r)
    found_values: List[dict] = []
    for key, cfg in rows.items():
        if not isinstance(cfg, dict) or (change["level"] != "area" and key != change["key"]):
            continue
        places = [(None, cfg)] if change["level"] != "category" else []
        places += [(c, cc) for c, cc in (cfg.get("categories") or {}).items() if isinstance(cc, dict) and (change["level"] != "category" or c == change["cat"])]
        for cat, where in places:
            old_p, new_p = plan_of(old_rows.get(key), cat).get("proposal") or {}, plan_of(new_rows.get(key), cat).get("proposal") or {}
            for mk, v in sorted((where.get("amounts") or {}).items()):
                at = mk if mk in new_p else mk + RUN          # (the running month is planned under a key of its own)
                if at in new_p and abs((old_p.get(at) or 0.0) - new_p[at]) >= 0.005:
                    found_values.append({"row": key, "category": cat, "month": mk, "own": v, "new": new_p[at]})
                    where["amounts"].pop(mk)
    _plan_tidy(repl)
    return {"values": found_values, "rules": found_rules}, repl


def _conflict_key(found: Any) -> list:
    """What a change would keep or replace, comparable however it travelled (JSON from the page: 2 for 2.0)."""
    num = lambda v: round(float(v), 2) if isinstance(v, (int, float)) and not isinstance(v, bool) else v
    rule = lambda r: sorted((k, num(v)) for k, v in (r or {}).items()) if isinstance(r, dict) else []
    f = found if isinstance(found, dict) else {}
    return [sorted((str(v.get("row")), str(v.get("category")), str(v.get("month")), num(v.get("own")), num(v.get("new"))) for v in f.get("values") or [] if isinstance(v, dict)),
            sorted((str(r.get("row")), str(r.get("category")), rule(r.get("own")), rule(r.get("new"))) for r in f.get("rules") or [] if isinstance(r, dict))]


def plan_restore(app: "App", bereich: str, parts: dict) -> None:
    """Puts back what the planning's rules and values were (the assistant taking back a change of its own) -- checked as a backup is."""
    with ENTRY_LOCK:
        _plan_restore(app, bereich, parts)


def _plan_restore(app: "App", bereich: str, parts: dict) -> None:
    plan_all = app.plan_all()
    cand = copy.deepcopy(plan_all["areas"].get(bereich) or {})
    for k in ("rows", "defaults"):
        if parts.get(k) is None:
            cand.pop(k, None)
        else:
            cand[k] = copy.deepcopy(parts[k])
    if not _plan_form({"areas": {bereich: cand}}):
        raise ValueError(tr("s_ki_inzwischen_geaendert"))
    plan_all["areas"][bereich] = cand
    app.store.save("plan.json", plan_all)


def _plan_shape(plan: dict) -> None:
    """Take out of an area's planning settings what is in no form at all: a part, a row, a category, a loan, a change in
    value, an event that is not the kind of thing it stands for, or a row's categories or values of your own that are no
    list by name (a text where a rule belongs -- only ever from a file changed by hand). No page shows such an entry, so it
    cannot be put right, only begun anew; left in, changing or deleting anything beside it ended in an error of the
    program. What has its form but a value out of range stays, and is named (_plan_faults)."""
    for k, kind in (("rows", dict), ("loans", dict), ("appreciation", dict), ("events", list), ("defaults", dict)):
        if k in plan and not isinstance(plan[k], kind):
            plan.pop(k)
    for k in ("rows", "loans", "appreciation", "defaults"):
        gone = [n for n, v in (plan.get(k) or {}).items() if not isinstance(v, dict) or (k == "defaults" and n not in PLAN_SIDES)]
        for name in gone:
            plan[k].pop(name)
        if gone and not plan[k]:
            plan.pop(k)
    if "events" in plan:
        plan["events"][:] = [e for e in plan["events"] if isinstance(e, dict)]
    for r in (plan.get("rows") or {}).values():
        for k in ("categories", "amounts"):
            if k in r and not isinstance(r[k], dict):
                r.pop(k)
        for cat in [c for c, v in (r.get("categories") or {}).items() if not isinstance(v, dict)]:
            r["categories"].pop(cat)
        for c in (r.get("categories") or {}).values():
            if "amounts" in c and not isinstance(c["amounts"], dict):
                c.pop("amounts")


def _plan_update(app: "App", body: dict) -> dict:
    plan_all = app.plan_all()
    bereich = str(body.get("area") or (app.store.load_shared("dataset.json", {}) or {}).get("main_area") or "")
    if not bereich:
        raise ValueError(tr("s_kein_bereich"))
    saved = copy.deepcopy(plan_all["areas"].get(bereich))      # (as saved: what the change takes out or puts right is told from it)
    if not isinstance(saved, dict):
        plan_all["areas"][bereich] = {}                 # (settings that are none at all: as none)
    plan = plan_all["areas"][bereich]
    if body.get("reset_flag"):
        plan_all["areas"][bereich] = {}
        app.store.save("plan.json", plan_all)
        return {"ok": True, "plan": {}}
    _plan_shape(plan)
    change: Optional[dict] = None
    # Nothing is taken that the planning cannot calculate or a backup would not read back (_plan_form): figures are numbers
    # within their range, months are months, an account is named as the pages name it -- refused with what is wrong, nothing saved.
    if "parameter" in body:
        for k, v in _named(body["parameter"], "parameter").items():
            if k in PLAN_PARAMS:
                if v in (None, ""):
                    plan.pop(k, None)
                else:
                    plan[k] = plan_horizon(v) if k == "horizon_months" else plan_percent(v)
    if "loans" in body:
        d = plan.setdefault("loans", {})
        for name, params in _named(body["loans"], "loans").items():
            d.pop(name, None)
            entry = {k: (plan_percent if k == "interest_percent_pa" else number_in)(v) for k, v in _named(params, "loans").items()
                     if k in ("interest_percent_pa", "payment") and v not in (None, "")}
            if (params or {}).get("model") in LOAN_MODELS:
                entry["model"] = params["model"]
            if entry:
                d[name] = entry
        if not d:
            plan.pop("loans", None)
    if "appreciation" in body:
        w = plan.setdefault("appreciation", {})
        for name, params in _named(body["appreciation"], "appreciation").items():
            w.pop(name, None)
            entry = {k: (plan_percent if k == "percent_pa" else plan_share if k == "share" else number_in)(v)
                     for k, v in _named(params, "appreciation").items() if k in ("percent_pa", "base", "share") and v not in (None, "")}
            if (params or {}).get("area"):
                entry["area"] = str(params["area"])
                entry.setdefault("share", 1.0)
            if entry:
                w[name] = entry
        if not w:
            plan.pop("appreciation", None)
    if "event" in body:
        ev = _named(body["event"], "event")
        lst = plan.setdefault("events", [])
        if ev.get("delete"):                             # (an entry in the list that is no event at all goes with it)
            plan["events"] = [e for e in lst if isinstance(e, dict) and str(e.get("id")) != str(ev.get("id"))]
        else:
            if not str(ev.get("month") or "").strip():
                raise ValueError(tr("s_monat_fehlt"))
            ref = lambda v: (v if isinstance(v, str) else str(v)) if v else None      # an account as the pages name it: "<id> | <name>"
            clean = {"id": str(ev.get("id") or ("e%d" % int(time.time() * 1000 % 10 ** 9))), "text": str(ev.get("text") or "").strip()[:80],
                     "month": month_in(ev["month"]), "amount": number_in(ev.get("amount") or 0),
                     "kind": ev.get("kind") if ev.get("kind") in ("reallocation", "income", "expense") else "reallocation",
                     "date_from": ref(ev.get("date_from")), "after": ref(ev.get("after")),
                     "recurrence": ev.get("recurrence") if ev.get("recurrence") in ("once", "monthly", "quarterly", "yearly") else "once",
                     "date_to": month_in(ev["date_to"]) if str(ev.get("date_to") or "").strip() else None, "active": bool(ev.get("active", True))}
            idx = next((i for i, e in enumerate(lst) if isinstance(e, dict) and str(e.get("id")) == clean["id"]), None)
            if idx is None:
                lst.append(clean)
            else:
                lst[idx] = clean
        if not plan.get("events"):
            plan.pop("events", None)
    before = copy.deepcopy(plan)                         # (after the rates: what a rule beneath it sits under is its own change only)
    key = str(body.get("row") or "")
    if key:
        zeilen = plan.setdefault("rows", {})
        row = zeilen.setdefault(key, {})
        cat = body.get("category")                       # a category inside the position ("": without a category, estimated)
        if cat is not None:
            row.setdefault("categories", {})
            target = row["categories"].setdefault(str(cat), {})
        else:
            target = row
        if "month" in body or isinstance(body.get("months"), dict):          # one month -- or several at once ("months": month -> value), saved together
            werte = target.setdefault("amounts", {})
            for mk, val in ([(body["month"], body.get("value", ""))] if "month" in body else list(body["months"].items())):
                if val is None or str(val).strip() == "":
                    werte.pop(month_in(mk, gone=True), None)
                else:
                    werte[month_in(mk)] = number_in(val)
        if body.get("clear_all_overrides"):
            target.pop("amounts", None)
        fields = _plan_rule_set(target, body)
        if fields:
            change = {"level": "position" if cat is None else "category", "key": key, "cat": None if cat is None else str(cat), "fields": fields}
    was = plan_defaults(plan)
    if isinstance(body.get("defaults"), dict):           # the area's default rule, per side
        d = plan.setdefault("defaults", {})
        for side in ("income", "expenses"):
            if isinstance(body["defaults"].get(side), dict):
                _plan_rule_set(d.setdefault(side, {}), body["defaults"][side], area=True)
    if body.get("model"):                                # a planning model: the area's default for both sides at once
        m = PLAN_MODELS.get(str(body["model"]))
        if m is None:
            raise ValueError(tr("s_plan_modell"))
        plan["defaults"] = copy.deepcopy(m)
    now = plan_defaults(plan)                            # what the area's default does now against before (not how it is written)
    sides = {side: {f for f, k in (("method", "method"), ("increase", "increase_percent_pa")) if was[side].get(k) != now[side].get(k)} for side in now}
    if any(sides.values()):
        change = {"level": "area", "sides": {k: v for k, v in sides.items() if v}}
    _plan_tidy(plan)
    mode = body.get("conflicts") or "keep"               # never anything of yours replaced unless you say so
    confirmed = body.get("confirmed") if isinstance(body.get("confirmed"), dict) else None      # the list you were shown (page, assistant's card)
    if mode == "replace" and confirmed is None:
        raise ValueError(tr("s_plan_anders"))            # replacing only ever what you were shown: without that list, nothing
    found, replaced = {"values": [], "rules": []}, plan
    if change and (mode in ("ask", "replace", "check") or confirmed is not None):
        found, replaced = _plan_conflicts(app, bereich, before, plan, change)
    if confirmed is not None and _conflict_key(found) != _conflict_key(confirmed):
        raise ValueError(tr("s_plan_anders"))            # what it would keep or replace is no longer what you were shown: nothing done
    if change and mode in ("ask", "replace", "check"):
        if mode == "check":                              # only what it would do (the assistant's card): nothing saved
            return {"ok": True, "changed": True, "conflicts": found, "defaults": plan_defaults(plan)}
        if mode == "ask" and (found["values"] or found["rules"]):
            return {"ok": False, "conflicts": found}     # nothing saved: the page asks you first
        if mode == "replace":
            plan_all["areas"][bereich] = replaced
    if mode == "check":
        return {"ok": True, "changed": bool(change), "conflicts": {"values": [], "rules": []}, "defaults": plan_defaults(plan)}
    # What is saved, a backup reads back. An entry kept from before that is not in form (none comes in through the requests
    # above) stands in the way of other changes until it is put right -- the refusal names it, that is where to do so. Never
    # in the way of taking something out (an event, a rule, a value of your own: deleting always goes, another unreadable
    # entry or not) nor of a change that leaves fewer such values (the entry itself put right, while another still waits).
    after = plan_all["areas"].get(bereich)
    faults = _plan_faults(after)
    if faults and not _only_less(after, saved) and len(faults) >= len(_plan_faults(saved)):
        raise ValueError(tr("s_plan_eintrag") % faults[0])
    shown = app.store.load_shared("dataset.json", None)
    plan_names.follow(plan_all, shown, shown)            # (which names it is written in goes with it at once: a backup made now follows a renaming, too)
    app.store.save("plan.json", plan_all)
    return {"ok": True, "plan": plan_all["areas"].get(bereich, {})}


_AMOUNT_RE = re.compile(r"^(<=|>=|<|>)?([+\-\u2212])?(\d[\d.,]*)(?:€|eur)?$")


def _number(text: str) -> Optional[float]:
    """An amount as written: "12,50", "1.000,00", "12.50", "1,000.00", "1000" -- the last of a dot and a comma is the decimal
    point; one alone is a thousands separator only if groups of three follow (and the language writes it so: "1.000" in German,
    "1,000" in English), otherwise the decimal point."""
    if "." in text and "," in text:
        dec = "." if text.rfind(".") > text.rfind(",") else ","
        whole, _, frac = text.rpartition(dec)
        whole = whole.replace("." if dec == "," else ",", "")
    elif "," in text or "." in text:
        sep = "," if "," in text else "."
        grouped = re.fullmatch(r"\d{1,3}(\%s\d{3})+" % sep, text) and sep == ("." if i18n.lang() == "de" else ",")
        whole, frac = (text.replace(sep, ""), "") if grouped else text.rpartition(sep)[::2]
    else:
        whole, frac = text, ""
    if not whole.isdigit() or (frac and not frac.isdigit()):
        return None
    return float(whole + ("." + frac if frac else ""))


def _search_word(w: str, quoted: bool) -> Tuple[str, Any]:
    """One word of a search: text, or an amount as written (see search_terms)."""
    m = None if quoted else _AMOUNT_RE.match(w)
    x = _number(m.group(3).rstrip(".,")) if m else None
    if m is None or x is None:
        return ("text", w)
    if m.group(1):
        return ("cmp", (m.group(1), x))
    if m.group(2) or re.search(r"[.,]\d{1,2}$", m.group(3)) or w.endswith(("€", "eur")):
        return ("amount", ((m.group(2) or "").replace("\u2212", "-"), x))
    return ("number", (w, x))


# the fields a search can be limited to (the options beside the search field, a word's prefix "name:"): their keys
SEARCH_FIELDS = ("name", "purpose", "type", "comment", "category", "account", "refs", "amount", "date")
SEARCH_ALL = frozenset(SEARCH_FIELDS)
_SEARCH_TEXT = ("name", "purpose", "type", "comment", "category", "account")          # read as text (refs apart: without spaces)
# a word's field written before it ("name:rewe", "-zweck:pfand", "betrag:>50") -- German and English alike, whatever the language
SEARCH_PREFIX = {"name": "name", "zweck": "purpose", "verwendungszweck": "purpose", "purpose": "purpose", "art": "type", "umsatzart": "type",
                 "buchungstext": "type", "type": "type", "kommentar": "comment", "comment": "comment", "kategorie": "category", "category": "category", "konto": "account",
                 "account": "account", "iban": "refs", "ref": "refs", "referenz": "refs", "betrag": "amount", "amount": "amount", "datum": "date", "date": "date"}
_PREFIXES = "|".join(sorted(SEARCH_PREFIX, key=len, reverse=True))
_PREFIX_RE = re.compile(r"(%s):" % _PREFIXES)
_FOLD = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "ẞ": "ss", "\xa0": " "})


def search_fold(s: str) -> str:
    """A text as the search reads it: lower case, umlauts as two letters (ä = ae, ß = ss -- banks write "MUELLER" for Müller),
    accents off (é = e). The same for the words searched and for what they are searched in."""
    s = (s or "").lower().translate(_FOLD)
    return s if s.isascii() else "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


_DATE_RE = re.compile(r"^(<=|>=|<|>)?(?:(\d{4})-(\d{1,2})(?:-(\d{1,2}))?|(\d{1,2})[./](\d{1,2})[./](\d{4}|\d{2})|(\d{1,2})[./](\d{4})|(\d{1,2})\.(\d{1,2})\.|(\d{4}))$")


def _search_date(w: str) -> Optional[Tuple[str, str, str, bool]]:
    """A word as a booking day: "2026-03-12", "12.03.2026", "12.3.26", "12/03/2026" (a day), "2026-03", "03.2026", "3/2026" (a
    month), "2026" (a year), "12.03." (a day of any year) -- with < > <= >= before it: before or after. -> (op, first, last,
    plain): the days from first to last (op "dm": the day "MM-DD" in any year); plain: unmistakably a day or a month -- searched
    as one in every field too, a year or a day without its year only where the date is chosen (else "2026" would find every
    booking of the year). None: no day (31.02., month 13)."""
    m = _DATE_RE.match(w)
    if not m:
        return None
    op = m.group(1) or ""
    y, mo, d, plain = None, None, None, True
    try:
        if m.group(2):
            y, mo, d = int(m.group(2)), int(m.group(3)), int(m.group(4)) if m.group(4) else None
        elif m.group(5):
            yy = m.group(7)
            y = int(yy) if len(yy) == 4 else 2000 + int(yy)
            y, mo, d = (y if y <= date.today().year + 1 else y - 100), int(m.group(6)), int(m.group(5))
        elif m.group(8):
            y, mo = int(m.group(9)), int(m.group(8))
        elif m.group(10):
            if op:
                return None
            date(2000, int(m.group(11)), int(m.group(10)))          # (a leap year: 29.02. is a day)
            return ("dm", "%02d-%02d" % (int(m.group(11)), int(m.group(10))), "", False)
        else:
            y, plain = int(m.group(12)), False
            if not 1900 <= y <= 2199:
                return None
        if y < 1900 or y > 2199:
            return None
        if mo is None:
            first, last = date(y, 1, 1), date(y, 12, 31)
        elif d is None:
            first = date(y, mo, 1)
            last = date(y + (mo == 12), mo % 12 + 1, 1) - timedelta(days=1)
        else:
            first = last = date(y, mo, d)
    except ValueError:
        return None
    return (op, first.isoformat(), last.isoformat(), plain)


def _date_fits(r: Tuple[str, str, str, bool], day: str) -> bool:
    op, first, last, _ = r
    if not day:
        return False
    if op == "dm":
        return day[5:10] == first
    return {"": first <= day <= last, "<": day < first, "<=": day <= last, ">": day > last, ">=": day >= first}[op]


_GROUP_DEPTH = 12                                      # brackets in brackets deeper than this: no group of their own (countless "(" stop nothing)


def search_parse(q: str) -> List[Tuple[str, Any]]:
    """The words of a search on the transactions page, each of which must fit (as in MoneyMoney) -- as typed:
    ("word", (w, quoted)), ("not", term), ("in", (fields, term)), and what is joined: ("all", [term, ...]) -- every one,
    ("any", [term, ...]) -- either, ("one", [term, ...]) -- exactly one. "text" in quotes is one word; "-word" (a minus before a
    letter or a quote): it must not fit. Words side by side: all of them; "a ^ b": one of them, not both ("a ^ b ^ c": exactly
    one); "a | b": either -- side by side binds closest, then ^, then | ("a b | c" = "(a b) | c", with or without spaces);
    brackets group: "(a | b) c", "-(a b)", "name:(rewe | edeka)" (the field for each word in them without one of its own).
    "name:rewe", "-zweck:pfand", "betrag:>50", 'name:"rewe markt"': the word in that field only (SEARCH_PREFIX) -- a word right
    after | or ^ without one takes the field of the word right before it ("name:rewe|edeka"). A bracket not closed closes at the
    end, one never opened is left out. No patterns of characters (a regular expression typed could take the service for ages);
    each step linear in the length."""
    q = (q or "").lower()
    if q.count('"') % 2:                               # a quote not closed (yet): left out
        i = q.rfind('"')
        q = q[:i] + " " + q[i + 1:]

    def bare(x: str) -> str:                           # outside quotes (a long run of spaces stops nothing)
        x = re.sub(r"\s+", " ", x)
        x = re.sub(r"\b(%s): (?=[^ |^)])" % _PREFIXES, r"\1:", x)          # "name: rewe", "name: (": one word
        return re.sub(r"\b[a-z]{2}\d{2}(?: ?[0-9a-z]{4})+(?: ?[0-9a-z]{1,3})?\b", lambda m: m.group(0).replace(" ", ""), x)     # an IBAN in groups of four: one word
    q = '"'.join(bare(x) if i % 2 == 0 else x for i, x in enumerate(q.split('"')))          # (in quotes: as typed -- a name with "AB12 Shop" in it)
    # the pieces: a word (maybe in quotes, with its minus and field), a bracket that opens (with its minus and field), |, ^, ")"
    toks = re.findall(r'-?(?:(?:%s):)?(?:"[^"]*"|\()|[|^)]|[^\s"|^()]+' % _PREFIXES, q)
    n = len(toks)
    st: Dict[str, Any] = {"at": 0, "last": None, "op": False, "skip": 0}          # where, the field of the word before, right after | or ^, brackets left out

    def word(tok: str, inherit: Optional[Tuple[str, ...]]) -> Optional[Tuple[str, Any]]:
        neg = tok.startswith("-") and len(tok) > 1 and (tok[1] == '"' or not (tok[1].isdigit() or tok[1] in ".,"))
        body = tok[1:] if neg else tok
        m = _PREFIX_RE.match(body)
        fields = (SEARCH_PREFIX[m.group(1)],) if m else inherit
        if m:
            body = body[m.end():]
        quoted = body.startswith('"')
        w = (body[1:-1] if quoted else body).strip()
        if not w:
            return None
        st["last"] = fields
        term: Tuple[str, Any] = ("word", (w, quoted))
        if fields:
            term = ("in", (fields, term))
        return ("not", term) if neg else term

    def one(depth: int) -> Optional[Tuple[str, Any]]:          # a word or a group -- None: the end, | or ^, or a bracket that closes
        while st["at"] < n:
            tok = toks[st["at"]]
            if tok in ("|", "^"):
                return None
            if tok == ")":
                if not st["skip"] and depth:
                    return None
                st["skip"] = max(0, st["skip"] - 1)    # (the close of a bracket left out -- or of none opened: left out too)
                st["at"] += 1
                continue
            st["at"] += 1
            after, st["op"] = st["op"], False
            if tok.endswith("("):
                if depth >= _GROUP_DEPTH:
                    st["skip"] += 1
                    continue
                neg = tok.startswith("-")
                m = _PREFIX_RE.match(tok[1:] if neg else tok)
                st["last"] = None
                inner = either(depth + 1)
                if st["at"] < n and toks[st["at"]] == ")":
                    st["at"] += 1
                st["last"] = None
                if inner is None:
                    continue
                if m:
                    inner = ("in", ((SEARCH_PREFIX[m.group(1)],), inner))
                return ("not", inner) if neg else inner
            got = word(tok, st["last"] if after else None)
            if got is not None:
                return got
        return None

    def every(depth: int) -> Optional[Tuple[str, Any]]:          # side by side: all of them
        items: List[Tuple[str, Any]] = []
        while True:
            x = one(depth)
            if x is None:
                break
            items.append(x)                            # (a group kept as one: "one word enough" takes it whole)
        return None if not items else items[0] if len(items) == 1 else ("all", items)

    def joined(depth: int, op: str, part: Any, kind: str) -> Optional[Tuple[str, Any]]:
        items: List[Tuple[str, Any]] = []
        x = part(depth)
        while True:
            if x is not None:
                items.extend(x[1] if kind == "any" and x[0] == "any" else [x])          # (either of either: one list; not exactly one)
            if not (st["at"] < n and toks[st["at"]] == op):
                break
            st["at"] += 1
            st["op"] = True
            x = part(depth)
        return None if not items else items[0] if len(items) == 1 else (kind, items)

    def either(depth: int) -> Optional[Tuple[str, Any]]:          # a | b: either -- of a ^ b: exactly one -- of words side by side
        return joined(depth, "|", lambda d: joined(d, "^", every, "one"), "any")

    out: List[Tuple[str, Any]] = []
    while st["at"] < n:
        x = either(0)
        if x is not None:
            out.extend(x[1] if x[0] == "all" else [x])
        if st["at"] < n:                               # (nothing stops it at the top: only on, whatever comes)
            st["at"] += 1
    return out


def _legacy(term: Tuple[str, Any]) -> Tuple[str, Any]:
    k, v = term
    if k == "word":
        return _search_word(v[0], v[1])
    if k == "not":
        return ("not", _legacy(v))
    if k in ("any", "all", "one"):
        return (k, [_legacy(x) for x in v])
    return ("in", (v[0], _legacy(v[1])))


def search_terms(q: str) -> List[Tuple[str, Any]]:
    """search_parse, each word as it is read: ("text", s), ("amount", (sign, x)), ("number", (s, x)), ("cmp", (op, x)) -- an
    amount ("75", "-75", "12,50", ">100", "<=50"): with a sign or decimals the amount alone, a plain number the amount (either
    sign) or the text, with < or > the amount without its sign -- in ("not", term), ("any"/"all"/"one", [term, ...]), ("in", (fields, term))."""
    return [_legacy(t) for t in search_parse(q)]


class SearchRec(NamedTuple):
    """A transaction as the search reads it: its texts folded (search_fold), its numbers (IBAN, BIC, references) without spaces,
    its amount and booking day."""
    name: str = ""
    purpose: str = ""
    type: str = ""
    comment: str = ""
    category: str = ""
    account: str = ""
    refs: str = ""
    amount: float = 0.0
    date: str = ""


class _Word(NamedTuple):
    text: Optional[str]          # folded, as text (None: no text -- an amount or a comparison only, as the old kinds were)
    refs: str                    # ... in the numbers: without spaces
    amt: Optional[Tuple[str, Any]]          # read as an amount (_search_word's kind amount, number or cmp) -- None: no amount
    date: Optional[Tuple[str, str, str, bool]]
    short: bool                  # a plain number under five digits: not in the numbers where the amount is searched too ("75" -- not every IBAN with 75)


def _compile(term: Tuple[str, Any]) -> Tuple[str, Any]:
    k, v = term
    if k == "not":
        return ("not", _compile(v))
    if k in ("any", "all", "one"):
        return (k, [_compile(x) for x in v])
    if k == "in":
        return ("in", (frozenset(v[0]), _compile(v[1])))
    if k == "word":
        w, quoted = v
        amt = None if quoted else _search_word(w, False)
        amt = amt if amt and amt[0] != "text" else None
        f = search_fold(w)
        return ("w", _Word(f or None, f.replace(" ", ""), amt, None if quoted else _search_date(w), bool(amt and amt[0] == "number" and len(w) < 5)))
    if k == "text":                                    # (the old kinds, as search_terms gives them: search_fits)
        f = search_fold(v)
        return ("w", _Word(f or None, f.replace(" ", ""), None, None, False))
    if k == "number":
        return ("w", _Word(search_fold(v[0]), v[0].replace(" ", ""), term, None, len(v[0]) < 5))
    return ("w", _Word(None, "", term, None, False))           # amount, cmp


def search_compile(terms: List[Tuple[str, Any]]) -> List[Tuple[str, Any]]:
    """The terms of search_parse (or search_terms) ready to be matched against many transactions (search_match)."""
    return [_compile(t) for t in terms]


def _amount_fits(amt: Tuple[str, Any], amount: float) -> bool:
    kind, v = amt
    a = abs(round(amount, 2))
    if a != a:                                         # (a receipt without an amount: none fits)
        return False
    if kind == "amount":
        sign, x = v
        return not (abs(a - x) >= 0.005 or (sign == "-" and amount >= 0) or (sign == "+" and amount < 0))
    if kind == "cmp":
        op, x = v
        return {"<": a < x - 0.004, "<=": a <= x + 0.004, ">": a > x + 0.004, ">=": a >= x - 0.004}[op]
    return abs(a - v[1]) < 0.005


def _has(text: str, w: str, whole: bool) -> bool:
    """w in text -- whole: only where no letter or digit stands right before and after it (a word or words of their own)."""
    if not whole:
        return w in text
    i = text.find(w)
    while i >= 0:
        j = i + len(w)
        if (i == 0 or not text[i - 1].isalnum()) and (j == len(text) or not text[j].isalnum()):
            return True
        i = text.find(w, i + 1)
    return False


def _word_fits(w: _Word, r: SearchRec, scope: frozenset, whole: bool) -> bool:
    """A word in the fields chosen, each reading it its way: the amount as an amount (with a sign, decimals or < > it is
    then one only -- not text too), the day as a day (a year or a day without its year only where the date is chosen alone or
    with other fields, not among all), the texts as text, the numbers without spaces."""
    as_text = w.text is not None
    if w.amt is not None and "amount" in scope:
        if _amount_fits(w.amt, r.amount):
            return True
        as_text = as_text and w.amt[0] == "number"
    if w.date is not None and "date" in scope and (w.date[3] or scope != SEARCH_ALL) and _date_fits(w.date, r.date):
        return True
    if not as_text:
        return False
    for f, text in zip(_SEARCH_TEXT, r):          # (the texts: SearchRec's first fields, in this order -- no getattr: the update check)
        if f in scope and _has(text, w.text, whole):
            return True
    return "refs" in scope and bool(w.refs) and not (w.short and "amount" in scope) and w.refs in r.refs


def _fits(c: Tuple[str, Any], r: SearchRec, scope: frozenset, whole: bool) -> bool:
    k, v = c
    if k == "w":
        return _word_fits(v, r, scope, whole)
    if k == "not":
        return not _fits(v, r, scope, whole)
    if k == "any":
        return any(_fits(x, r, scope, whole) for x in v)
    if k == "all":
        return all(_fits(x, r, scope, whole) for x in v)
    if k == "one":                                     # exactly one (a second one: no more looked at)
        hit = False
        for x in v:
            if _fits(x, r, scope, whole):
                if hit:
                    return False
                hit = True
        return hit
    return _fits(v[1], r, v[0], whole)                 # ("in"): the word's own field (or a group's)


def search_match(compiled: List[Tuple[str, Any]], r: SearchRec, scope: frozenset = SEARCH_ALL, either: bool = False,
                 whole: bool = False, invert: bool = False) -> bool:
    """Does a transaction fit the search: every word (either: one of them) in the fields of scope (a word with a field of its
    own: there); whole: words only whole; invert: all that does not fit. No words: everything fits (also inverted)."""
    if not compiled:
        return True
    got = any(_fits(c, r, scope, whole) for c in compiled) if either else all(_fits(c, r, scope, whole) for c in compiled)
    return got != invert


def search_fits(terms: List[Tuple[str, Any]], text: str, refs: str, amount: float) -> bool:
    """Every word fits: text = what one reads of a transaction (name, purpose, booking text, comment, category, account),
    refs = its numbers (IBAN, BIC, references) -- searched with words and long numbers only, so that "75" finds amounts, not
    every IBAN with a 75 in it."""
    return search_match(search_compile(terms), SearchRec(name=search_fold(text), refs=(refs or "").replace(" ", "").lower(), amount=amount))


def search_scope(v: Any) -> frozenset:
    """The fields chosen for the words without a field of their own (the page's option, "name,purpose"): none or none known -- all."""
    got = frozenset(x for x in str(v or "").split(",") if x in SEARCH_ALL)
    return got or SEARCH_ALL


_search_lock = threading.Lock()
FEW_ROWS = 200                                         # so many bookings are searched one by one; more word by word over all of them (_searched)


def _search_texts(app: "App") -> Tuple[Dict[int, Tuple[str, str, str, str, str]], Dict[str, str], Dict[int, str]]:
    """Per transaction the whole of what a search reads in it (the list on the page keeps only the start of a purpose):
    (name, purpose, booking text, comment, numbers), folded (search_fold; the numbers without spaces, lower case) -- built once
    per state read from MoneyMoney, by the first who asks (App._warm, before a page does); from the state before it what a
    transaction says the same is taken over. With it the other texts folded so far (a category's, an account's name, the texts
    of a booking only planned): text -> folded, for as long as that state holds -- and the five of each as one line, what a word
    is looked for in first (_searched)."""
    led = app.ledger
    of = kept.number_of(led)                           # (its number: the state itself is not held by its index)
    got = getattr(app, "_search_idx", None)
    if got is None or got[0] != of:
        with _search_lock:
            led = app.ledger                           # (read anew: a reset may have been faster -- nothing of it is made once more)
            of = kept.number_of(led)
            got = getattr(app, "_search_idx", None)
            if got is None or got[0] != of:
                was, said_was, line_was = (got[1], got[3], got[4]) if got is not None else ({}, {}, {})
                idx: Dict[int, Tuple[str, str, str, str, str]] = {}
                said: Dict[int, tuple] = {}
                lines: Dict[int, str] = {}
                for t in (led.txs if led is not None else []):
                    if t.id > 0:
                        says = said[t.id] = (t.name, t.purpose, t.booking_text, t.comment, t.counter_iban, t.counter_bic, t.e2e, t.mandate, t.creditor_id)
                        if said_was.get(t.id) == says:
                            idx[t.id], lines[t.id] = was[t.id], line_was[t.id]
                            continue
                        idx[t.id] = (search_fold(t.name), search_fold(t.purpose), search_fold(t.booking_text), search_fold(t.comment),
                                     " ".join(x for x in says[4:] if x).replace(" ", "").lower())
                        lines[t.id] = "\0".join(idx[t.id])
                got = app._search_idx = (of, idx, {}, said, lines)
    return got[1], got[2], got[4]


def _search_index(app: "App") -> Dict[int, Tuple[str, str, str, str, str]]:
    """The five texts of each transaction alone (_search_texts)."""
    return _search_texts(app)[0]


def _searched(app: "App", rows: List[dict], words: List[Tuple[str, Any]], scope: frozenset, either: bool, whole: bool, invert: bool) -> List[dict]:
    """The rows of the transactions page that fit the search -- the same as search_match of each of them, but word by word over all
    rows instead of row by row over all words: what a word asks is settled once (which fields, which amounts, which days), and
    each next word is looked for only where it still matters."""
    idx, folded, lines = _search_texts(app)

    def fold(x: str) -> str:
        got = folded.get(x)
        if got is None:
            got = folded[x] = search_fold(x)
        return got

    def line_of(t: dict) -> str:                       # (a booking Kontor only plans: what the list has)
        return lines.get(t["id"]) or "\0".join((fold(t["name"] or ""), fold(t["purpose"] or ""), "", "", ""))

    every = app.tx_lists.lines(rows, lines, line_of) if rows is app.umsaetze else None

    def named(key: str, w: str, some: List[dict], full: bool) -> set:          # (a category, an account: whether its name holds the word, once for each)
        return {x for x in {t[key] or "" for t in some} if _has(fold(x), w, full)}

    def word(c: _Word, some: List[dict], within: frozenset) -> List[dict]:     # _word_fits of each
        text, amounts, days = c.text is not None, c.amt if "amount" in within else None, set()
        near: set = set()
        if amounts is not None:
            if amounts[0] == "cmp":
                near = {a for a in {t["amount"] for t in some} if _amount_fits(amounts, a)}
            else:
                lo, hi = abs(amounts[1][1]) - 0.02, abs(amounts[1][1]) + 0.02          # (nothing outside can fit: _amount_fits asks to half a cent)
                near = {a for a in {t["amount"] for t in some if lo < t["amount"] < hi or -hi < t["amount"] < -lo} if _amount_fits(amounts, a)}
            text = text and amounts[0] == "number"
        if c.date is not None and "date" in within and (c.date[3] or within != SEARCH_ALL):
            days = {d for d in {t["date"] for t in some} if _date_fits(c.date, d)}
        if not text:
            return [t for t in some if t["amount"] in near or t["date"] in days]
        w = c.text
        cats = named("category", w, some, whole) if "category" in within else set()
        accs = named("account_name", w, some, whole) if "account" in within else set()
        ref = c.refs if "refs" in within and not (c.short and "amount" in within) else ""
        at = [i for i, f in enumerate(("name", "purpose", "type", "comment")) if f in within]

        def fits_in(t: dict) -> bool:
            five = idx.get(t["id"]) or (fold(t["name"] or ""), fold(t["purpose"] or ""), "", "", "")
            for i in at:
                if _has(five[i], w, whole):
                    return True
            return bool(ref) and ref in five[4] or (t["category"] or "") in cats or (t["account_name"] or "") in accs or t["amount"] in near or t["date"] in days
        # first the word in the whole line of a booking: what does not stand there stands in none of its texts. Only what is left is
        # asked text by text -- and mostly not even that (all texts asked, as typed: the line says it already)
        said = every if some is rows and every is not None else [line_of(t) for t in some]
        if cats or accs or near or days or (ref and ref != w):
            some = [t for t, x in zip(some, said) if w in x or (ref and ref in x) or (t["category"] or "") in cats
                    or (t["account_name"] or "") in accs or t["amount"] in near or t["date"] in days]
        else:
            some = [t for t, x in zip(some, said) if w in x]
        return some if within == SEARCH_ALL and not whole and ref == w and "\0" not in w else [t for t in some if fits_in(t)]

    def rest(some: List[dict], got: List[dict]) -> List[dict]:                 # those of some that are not in got
        if not got:
            return some
        ids = set(map(id, got))
        return [t for t in some if id(t) not in ids]

    def union(terms: List[Tuple[str, Any]], some: List[dict], within: frozenset) -> List[dict]:
        left = some
        for x in terms:
            left = rest(left, fits(x, left, within))
        return rest(some, left)

    def fits(c: Tuple[str, Any], some: List[dict], within: frozenset) -> List[dict]:          # _fits of each, in their order
        k, v = c
        if not some:
            return []
        if k == "w":
            return word(v, some, within)
        if k == "not":
            return rest(some, fits(v, some, within))
        if k == "any":
            return union(v, some, within)
        if k == "all":
            for x in v:
                some = fits(x, some, within)
            return some
        if k == "one":                                 # exactly one of them
            once: List[dict] = []
            none = some
            for x in v:
                now = fits(x, none, within)
                once = rest(once, fits(x, once, within)) + now
                none = rest(none, now)
            ids = set(map(id, once))
            return [t for t in some if id(t) in ids]
        return fits(v[1], some, v[0])                  # ("in"): the word's own field (or a group's)

    if not words:
        return rows
    got = fits(("any" if either else "all", words), rows, scope)
    return rest(rows, got) if invert else got


def _folder() -> Callable[[str], str]:
    """search_fold for names that come again and again (a category's, an account's): each folded once."""
    folded: Dict[str, str] = {}

    def fold(x: str) -> str:
        if x not in folded:
            folded[x] = search_fold(x)
        return folded[x]
    return fold


def _search_rec(t: dict, idx: Dict[int, Tuple[str, str, str, str, str]], fold: Callable[[str], str]) -> SearchRec:
    n, p, bt, c, refs = idx.get(t["id"]) or (fold(t["name"] or ""), fold(t["purpose"] or ""), "", "", "")          # (one Kontor only plans: what the list has)
    return SearchRec(n, p, bt, c, fold(t["category"] or ""), fold(t["account_name"] or ""), refs, t["amount"], t["date"])


# -- the quick search (the page's Schnellsuche): the likeliest transactions and receipts for what is typed ---------------------
QUICK_N, QUICK_LOOK = 7, 60                            # rows sent of each; looked through for the likeliest (the newest that fit)
QUICK_TIME = 0.5                                       # seconds one search may take (a line of signs that fits nearly everything; the page's own search takes what it needs)
_QUICK_FIRST = frozenset(("name", "amount"))           # a hit in these comes before one in the purpose, the category ...
_QUICK_LOCK = threading.Lock()


_MONTHS = ("jan(?:uar|uary)?", "feb(?:ruar|ruary)?", "m(?:ä|ae)r(?:z)?|mar(?:ch)?", "apr(?:il)?", "mai|may", "jun[ie]?", "jul[iy]?", "aug(?:ust)?", "sept?(?:ember)?", "okt(?:ober)?|oct(?:ober)?",
           "nov(?:ember)?", "dez(?:ember)?|dec(?:ember)?")
_MONTH_RE = re.compile(r"(?<!\S)(?:(\d{1,2})\.? )?(?:%s)\.? ((?:19|20|21)\d{2}|[0-4]\d)(?!\S)" % "|".join("(%s)" % m for m in _MONTHS), re.I)


def _month_said(m: "re.Match[str]") -> str:
    """"März 2026", "12. März 26" as the booking day -- and as text: "Miete März 2026" names its month; without a day also as
    the words they are: "Jan 20" may be someone's name and an amount."""
    month, year = next(i for i, x in enumerate(m.groups()[1:13], 1) if x), m.group(14)
    return '("%s"|datum:%s%02d.%s%s)' % (m.group(0), "%s." % m.group(1) if m.group(1) else "", month, "20" + year if len(year) == 2 else year, "" if m.group(1) else "|(%s)" % m.group(0))


def quick_query(q: str, meant: Optional[Callable[[str], str]] = None) -> str:
    """What is typed there as the transactions page searches it, so that the page opened from it shows the same: a "−" and a "€"
    apart as one writes them, a day without its year ("12.03.") as the booking day, a year beside other words also as it (the
    page reads the one as an amount, the other in the texts only), "März 2026" as that month. meant: the word meant by one that
    stands nowhere ("": as typed). With signs of the page's search in it ("a|b", name:, quotes): as typed."""
    q = re.sub(r"\s+", " ", (q or "").replace("\u2212", "-")).strip()[:200]
    q = re.sub(r"(?<=\d) ?(?:€|eur|euro)(?= |$)", "€", q, flags=re.I)
    terms = search_parse(q)
    if any(k != "word" or v[1] for k, v in terms):
        return q
    out = []
    for _, (w, _q) in search_parse(_MONTH_RE.sub(lambda m: '"\x02%s"' % m.group(0), q)):
        if w.startswith("\x02"):                       # (a month by its name: its words together)
            out.append(_MONTH_RE.sub(_month_said, w[1:]))
            continue
        w = (meant(search_fold(w)) if meant else "") or w
        d = _search_date(w)
        year = d is not None and not d[3] and d[0] == "" and len(terms) > 1
        out.append("datum:" + w if d is not None and d[0] == "dm" else "(%s|datum:%s)" % (w, w) if year else w)
    return " ".join(out) if out != [v[0] for _, v in terms] else q


def quick_rows(app: "App") -> Tuple[Rows, list, Rows, list]:
    """(the transactions as the quick search looks through them, their rows, the same for the receipts, theirs), both newest
    first -- made once for each state of them. A receipt whose transaction is no longer there has none (tx_id None)."""
    with _QUICK_LOCK:
        led, ums, idx = app.ledger, app.umsatzliste(), _search_index(app)
        got = getattr(app, "_quick_tx", None)
        if got is None or got[0] is not led or got[1] is not ums:
            fold = _folder()
            got = app._quick_tx = (led, ums, Rows([_search_rec(t, idx, fold) for t in ums]))
        doc = app.store.load_shared("receipts.json", None) or {}
        rec = getattr(app, "_quick_rec", None)
        if rec is None or rec[0] is not doc or rec[3] is not ums:
            there = {t["id"] for t in ums}
            entries = sorted((e if e.get("tx_id") in there else dict(e, tx_id=None) for e in doc.get("entry_list") or [] if e.get("id")), key=lambda e: str(e.get("date") or ""), reverse=True)
            rec = app._quick_rec = (doc, entries, Rows([SearchRec(search_fold(receipt_title(e)), search_fold(e.get("note") or ""), search_fold(e.get("name") or ""), "", "", "", "",
                                                                  float("nan" if e.get("amount") is None else e["amount"]), str(e.get("date") or "")) for e in entries]), ums)
        return got[2], ums, rec[2], rec[1]


def receipt_title(e: dict) -> str:
    """A receipt's name as you know it: its file's when it was given to Kontor, else the one it has."""
    return os.path.basename(str(e.get("original") or e.get("path") or ""))


def _quick_look(rows: Rows, terms: list, until: float) -> Tuple[List[int], bool, bool]:
    """(the likeliest rows, whether the first fits by the start of a word in its name or by its amount, whether there are more): all of them fit as on the
    transactions page; those by name or amount first (a word's start in the name before a part of one), else the newest first."""
    first = rows.find(terms, lambda r: search_match(terms, r, _QUICK_FIRST) and search_match(terms, r), _QUICK_FIRST, SEARCH_ALL, QUICK_LOOK, until)
    said = [v for k, v in terms if k == "w" and v.text]
    begins = lambda r: all((" " + r.name).find(" " + w.text) >= 0 or (w.amt is not None and _amount_fits(w.amt, r.amount)) for w in said)
    got = sorted(first, key=lambda i: (not begins(rows.recs[i]), i))
    if len(got) <= QUICK_N:
        have = set(got)
        got += [i for i in rows.find(terms, lambda r: search_match(terms, r), SEARCH_ALL, SEARCH_ALL, 2 * QUICK_N + 1, until) if i not in have]
    return got[:QUICK_N], bool(first) and begins(rows.recs[got[0]]), len(got) > QUICK_N or time.monotonic() > until


def quick_find(app: "App", typed: str) -> dict:
    """The quick search's transactions and receipts for what is typed: only looked up, nothing kept but what makes it fast.
    q: the search that shows the same on the transactions page. A word that stands nowhere is taken as the one meant (Rows.near)."""
    q = quick_query(typed)
    out: Dict[str, Any] = {"q": q, "transactions": [], "receipts": [], "more": False, "named": False, "named_receipts": False}
    if len(q) < 2:                                     # (a single letter fits nearly everything)
        return out
    terms = search_compile(search_parse(q))
    if not terms:
        return out
    txs, ums, recs, entries = quick_rows(app)
    until = time.monotonic() + QUICK_TIME
    got, out["named"], out["more"] = _quick_look(txs, terms, until)
    files, out["named_receipts"], _ = _quick_look(recs, terms, until)
    if not got and not files and not out["more"]:
        again = quick_query(typed, lambda w: "" if txs.has(w) or recs.has(w) else txs.near(w) or recs.near(w))
        if again != q:
            out["q"], terms = again, search_compile(search_parse(again))
            (got, _, out["more"]), files = _quick_look(txs, terms, until), _quick_look(recs, terms, until)[0]
    out["transactions"] = [quick_tx(ums[i]) for i in got]
    out["receipts"] = [quick_receipt(entries[i]) for i in files]
    return out


def quick_tx(t: dict) -> dict:
    return dict({k: t.get(k) or "" for k in ("id", "date", "name", "currency", "account_name", "entity")}, amount=t["amount"], purpose=(t.get("purpose") or "")[:120])


def quick_receipt(e: dict) -> dict:
    return {"id": e["id"], "title": receipt_title(e), "tx_id": e.get("tx_id"), "date": e.get("date") or "", "name": e.get("name") or "", "amount": e.get("amount")}


def quick_again(app: "App", txs: str, receipts: str) -> dict:
    """The transactions and receipts opened last on a device (their ids are all it keeps) as they are now; asked as the window
    opens, so that what makes the search fast is there before the first letter."""
    rows, ums, _, entries = quick_rows(app)
    rows.words()
    want = {int(x) for x in txs.split(",")[:20] if re.fullmatch(r"-?[0-9]{1,18}", x)}
    files = set(receipts.split(",")[:20]) - {""}
    return {"transactions": [quick_tx(t) for t in ums if t["id"] in want] if want else [], "receipts": [quick_receipt(e) for e in entries if e["id"] in files]}


def _name_counts(app: "App", txs: List[dict], names: List[str]) -> List[int]:
    """How many of these transactions the search name:"…" finds, for each of the names -- each name in them looked at once."""
    want = [search_compile(search_parse('name:"%s"' % n)) for n in names]
    idx, fold, out = _search_index(app), _folder(), [0] * len(names)
    fits: Dict[str, List[int]] = {}
    for t in txs:
        name = (idx.get(t["id"]) or (fold(t["name"] or ""),))[0]
        if name not in fits:
            fits[name] = [i for i, w in enumerate(want) if search_match(w, SearchRec(name=name))]
        for i in fits[name]:
            out[i] += 1
    return out


def quick_meant(app: "App", q: dict) -> Optional[dict]:
    """What fits a search by its meaning, though its words do not stand there (assistant.meant): for the quick search, the
    help's field (in: "help") and the transactions' (in: "names" -- of the bookings its other filters leave). found: the search
    whose hits are shown already (the quick search corrects what was typed). None: no model for it, or the assistant is off."""
    typed, what = str(q.get("q") or ""), str(q.get("in") or "help,names").split(",")
    rest = {k: v for k, v in q.items() if k not in ("q", "in", "found", "q_in", "q_any", "q_whole", "q_not", "sort", "dir")}

    def rows() -> Tuple[List[dict], Set[int], Callable[[List[str]], List[int]]]:
        words = {k: q[k] for k in ("q_in", "q_any", "q_whole") if q.get(k)}
        have = {t["id"] for t in filter_transactions(app, dict(rest, q=str(q.get("found") or typed), **words))[0]}
        txs = filter_transactions(app, rest)[0]
        return txs, have, lambda names: _name_counts(app, txs, names)
    return app.assistant.meant(typed, "help" in what, rows if "names" in what else None)


SORTS = {"date": day_order, "amount": lambda t: (t["amount"], t["date"], t["id"]),
         "name": lambda t: ((t.get("name") or "").lower(), t["date"], t["id"]),
         "account": lambda t: ((t.get("account_name") or "").lower(), t["date"], t["id"]),
         "category": lambda t: ((t.get("category") or "~").lower(), t["date"], t["id"])}


def filter_transactions(app: "App", q: dict):
    """The transactions page's filter (entity, year, account, search with its options, amount -- min, max with their sign, direction --, receipts, categories from a chart, ids,
    counted: only what the categories' counts count -- booked, MoneyMoney's own category):
    the matching transactions in their order, the receipt counts and all transactions -- for the list and its Excel export."""
    ums = app.umsatzliste()
    counts = Belege(app.store, app.config).counts()
    words = search_compile(search_parse(q.get("q") or ""))
    # the search's options (beside its field): the fields its words are searched in, one word enough, whole words, all but its matches
    scope, either, whole, invert = search_scope(q.get("q_in")), q.get("q_any") == "1", q.get("q_whole") == "1", q.get("q_not") == "1"
    # opened from a chart: these categories (and the ones below them) only
    want = None
    if q.get("categories"):
        try:
            got = json.loads(q["categories"])
            want = [categorize.norm_cat(c) for c in (got if isinstance(got, list) else []) if isinstance(c, str) and c.strip()]
        except ValueError:
            want = []
    only = None
    if q.get("ids"):                                   # bookings by their ids
        only = {int(x) for x in q["ids"].split(",") if re.fullmatch(r"-?[0-9]{1,18}", x.strip())}          # (written, not read back yet: below 1)
    # a selection of the matches (the page's chosen rows, for its exports): only these, or all but these
    # (each an id: a sign and up to 18 digits -- "--5" or "²" are none; sent but empty: none chosen, nothing matches)
    ids_of = lambda v: {int(x) for x in str(v).split(",") if re.fullmatch(r"-?[0-9]{1,18}", x.strip())}
    sel = ids_of(q["sel"]) if q.get("sel") is not None else None
    unsel = ids_of(q["unsel"]) if q.get("unsel") else set()
    if q.get("cf_rows"):                               # the bookings behind cash flow rows in these months (a figure clicked)
        try:
            keys = json.loads(q["cf_rows"])
        except ValueError:
            keys = []
        months = [m for m in (q.get("cf_months") or "").split(",") if m]
        rows = ((app.store.load_shared("cf-ids.json", {}) or {}).get(str(q.get("cf_area") or "")) or {})
        only = {i for k in (keys if isinstance(keys, list) else []) if isinstance(k, str) for m in months for i in ((rows.get(k) or {}).get(m) or [])}
    lo, hi = categorize.amount_bound(q.get("min")), categorize.amount_bound(q.get("max"))
    way = q.get("direction") if q.get("direction") in ("in", "out") else ""
    accs = filter_accounts(app, str(q["account"])) if q.get("account") else None
    # each filter that is set goes once over what the ones before it left -- one that is not set costs nothing, whatever the
    # number of bookings; the words last (they read the most)
    out = ums
    if only is not None:
        out = [t for t in out if t["id"] in only]
    if sel is not None:
        out = [t for t in out if t["id"] in sel]
    if unsel:
        out = [t for t in out if t["id"] not in unsel]
    if want is not None:
        fits: Dict[str, Tuple[str, bool]] = {}         # (a category's: its path, whether it is wanted -- worked out once)
        for c in {t.get("category") or "" for t in out}:
            k = categorize.norm_cat(c)
            fits[c] = (k, bool(k) and any(k == w or k.startswith(w + " / ") for w in want))
        none_too = q.get("with_uncategorized") == "1"
        out = [t for t in out if fits[t.get("category") or ""][1] or (
            none_too and not fits[t.get("category") or ""][0] and t.get("needs", True) and not t.get("transfer")
            and not t.get("other_area"))]              # between two of your areas: not an expense or income
    if q.get("counted") == "1":                        # as the categories' counts: booked, with MoneyMoney's own category
        out = [t for t in out if t.get("booked_count") and t.get("source") == "moneymoney"]
    if q.get("year"):
        year = q["year"]
        out = [t for t in out if t["date"].startswith(year)]
    if accs is not None:
        out = [t for t in out if t["account"] in accs]
    if q.get("entity"):
        entity = q["entity"]
        out = [t for t in out if t["entity"] == entity]
    if q.get("uncategorized") == "1":
        out = [t for t in out if not t["category"] and t.get("needs", True) and not t.get("transfer")]
    if q.get("without_receipt") == "1":
        out = [t for t in out if not counts.get(t["id"])]
    if q.get("with_receipt") == "1":
        out = [t for t in out if counts.get(t["id"])]
    if lo is not None or hi is not None or way:
        out = [t for t in out if categorize.amount_fits(t["amount"], lo, hi, way)]
    if q.get("from"):
        first = q["from"]
        out = [t for t in out if t["date"] >= first]
    if q.get("to"):
        last = q["to"]
        out = [t for t in out if t["date"] <= last]
    if words and len(out) <= FEW_ROWS:                 # a short list: each booking asked on its own, as the quick search asks them
        fold, idx, some = _folder(), _search_index(app), []
        for t in out:
            if not search_match(words, _search_rec(t, idx, fold), scope, either, whole, invert):
                continue
            some.append(t)
        out = some
    elif words:
        out = _searched(app, out, words, scope, either, whole, invert)
    out = list(out) if out is ums else out             # (never the service's own list)
    key = SORTS.get(str(q.get("sort") or "date"), SORTS["date"])
    if key is not SORTS["date"] or q.get("dir") == "asc":           # (the list comes newest first)
        out.sort(key=key, reverse=q.get("dir") != "asc")
    return out, counts, ums


TX_LISTS = 8              # lists of the transactions page kept (one for each page open: the Mac, an iPhone ...)
TX_PAGE_KEYS = ("offset", "limit", "extra", "list")      # what chooses only the rows sent of a list -- not its matches or their order


class TxLists:
    """The matches of the transactions page in their order, as last asked for -- each list under a token of its own. A long list
    comes in parts as it is scrolled: each part cut from the same list, so no row is left out or comes twice when the bookings
    change meanwhile, and without filtering and sorting all bookings again for each part. A list holds only what the service
    holds anyway (the same bookings, no copy); the bookings read anew or reset: all lists go (clear), so none keeps the old ones in
    memory -- and one of bookings no longer the service's is never used."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._lists: Dict[str, dict] = {}                # token -> the list (in the order made: the oldest goes first)
        self._lines: tuple = (None, None, [])            # what a search reads of each of all bookings, in the list's order (_searched)
        self._once: tuple = (None, {})                   # what all bookings say whatever is searched (once)

    def get(self, token: str, key: str, ums: list) -> Optional[dict]:
        with self._lock:
            got = self._lists.get(token) if re.fullmatch(r"[0-9a-f]{16}", token or "") else None
            return got if got is not None and got["key"] == key and got["ums"] is ums else None

    def lines(self, ums: list, of: dict, line_of: Callable[[dict], str]) -> List[str]:
        got = self._lines
        if got[0] is not ums or got[1] is not of:
            got = (ums, of, [line_of(t) for t in ums])
            with self._lock:
                self._lines = got
        return got[2]

    def once(self, ums: list, name: Any, make: Callable[[], Any]) -> Any:
        """What all bookings say whatever is searched in them (their years, how long their texts are): worked out once for this
        very list of them -- to be read, never changed."""
        with self._lock:
            if self._once[0] is not ums:
                self._once = (ums, {})
            had = self._once[1]
        if name not in had:
            had[name] = make()
        return had[name]

    def put(self, got: dict) -> str:
        token = secrets.token_hex(8)
        with self._lock:
            for k in [k for k, v in self._lists.items() if v["ums"] is not got["ums"]]:
                del self._lists[k]                       # (bookings read anew since: that list is of no use -- the service clears them then anyway)
            self._lists[token] = got
            while len(self._lists) > TX_LISTS:
                del self._lists[next(iter(self._lists))]
        return token

    def clear(self) -> None:
        with self._lock:
            self._lists.clear()
            self._lines, self._once = (None, None, []), (None, {})


def tx_list_key(q: dict) -> str:
    """Which bookings match and in which order -- the query without what only chooses the rows sent."""
    return json.dumps(sorted((k, str(v)) for k, v in q.items() if k not in TX_PAGE_KEYS))


def tx_widest(rows: List[dict], key: str) -> List[list]:
    """The values of a column whose text can be widest -- for each currency its least and greatest -- so the page makes the
    column wide enough for every row of the list, also those it has not loaded yet: [[value, currency], ...]."""
    lo: Dict[str, float] = {}
    hi: Dict[str, float] = {}
    for t in rows:
        v = t.get(key)
        if v is None:
            continue
        c = t.get("currency") or ""
        if c not in lo or v < lo[c]:
            lo[c] = v
        if c not in hi or v > hi[c]:
            hi[c] = v
    return [[v, c] for c in sorted(lo) for v in sorted({lo[c], hi[c]})]


def tx_usual(rows: List[dict]) -> Dict[str, List[str]]:
    """What the text columns usually hold, so the page makes each wide enough for that: of each its longest texts -- up to six
    different ones, a wide letter may make a shorter one wider; of accounts and areas, few and never to be cut, up to forty --, of names and categories without the longest of all as far as
    they are at most a twentieth of the rows with a text (one endless name does not widen the column); "category_end": of the
    categories' last names alone ("Miete" of "Wohnen / Miete"), what stays in sight when the path does not fit."""
    out: Dict[str, List[str]] = {}
    for col, key, over in (("account_name", "account_name", 0.0), ("entity", "entity", 0.0), ("name", "name", 0.05), ("category", "category", 0.05),
                           ("category_end", "category", 0.05)):
        n = Counter(str(t.get(key) or "") for t in rows)
        n.pop("", None)
        if col == "category_end":
            ends: Counter = Counter()
            for path, count in n.items():
                ends[path.split(" / ")[-1]] += count
            n = ends
        spare, got = int(sum(n.values()) * over), out.setdefault(col, [])
        for text, count in sorted(n.items(), key=lambda x: (-len(x[0]), x[0])):
            if not got and count <= spare:
                spare -= count
                continue
            got.append(text)
            if len(got) == (40 if col in ("account_name", "entity") else 6):
                break
    return out


def from_balances(app: "App", uuid: str) -> bool:
    """Is this account's history taken from balances (Konten & Regeln) -- its bookings do not make up its balance?"""
    led = app.ledger
    for ref, src in (((app.config.get("balance") or {}).get("history_source") or {}).items()):
        try:
            if src == "balances" and led.resolve(ref).uuid == uuid:
                return True
        except KeyError:
            continue
    return False


CURVE_ACCOUNTS = 2000          # accounts one chart may name (more: refused, the page never asks for so many)


def history_source(app: "App", acc: Account) -> str:
    """Where an account's history comes from, as the balance sheet takes it (report.verlauf_quelle): "balances" (Konten & Regeln;
    a depot unless set otherwise) or "transactions"."""
    led = app.ledger
    for ref, src in (((app.config.get("balance") or {}).get("history_source") or {}).items()):
        try:
            if src in ("transactions", "balances") and led.resolve(ref).uuid == acc.uuid:
                return src
        except KeyError:
            continue
    return "balances" if acc.portfolio else "transactions"


def _curve_from_balances(app: "App", a: Account, today: date, st: dict, mmh: dict):
    """One account whose history comes from balances, for balance_curve: (its balance at the end of each day it changes, the one
    before the first of them, the day from which on it is known -- None: all along). Every month's end is the balance sheet's
    (account_balance_series), to the cent. A depot: its value at the end of each day known (MoneyMoney's database, else Kontor's
    daily record) and its known month-end values (yours, MoneyMoney's, Kontor's record), each until the next, today's at the end
    -- before the first the one before MoneyMoney's record, else unknown. Another account: the balance from its bookings, moved
    within each month by what the month's end in the balance sheet adds."""
    led, u, cur = app.ledger, a.uuid, month_key(today)
    hist = dict((st.get("history") or {}).get(u) or {})
    snaps = st.get("snapshots") or {}
    mmv, mm_start = dict((mmh.get("accounts") or {}).get(u) or {}), (mmh.get("opening") or {}).get(u)
    keys = list(hist) + list(mmv) + ([k for k, v in snaps.items() if u in v] if a.portfolio else [])
    months = account_months(led, a, today, keys)
    h, _, anchors = account_balance_series(led, a, months, "balances", snaps, hist, today, app.config, mmv, mm_start)
    if a.portfolio:
        ends = {}
        for got in (st.get("depot_days"), mmh.get("days")):          # (MoneyMoney's after Kontor's)
            row = got.get(u) if isinstance(got, dict) else None
            for k, v in (row if isinstance(row, dict) else {}).items():
                d = day_in(k)
                if d is not None and d < today and isinstance(v, (int, float)) and not isinstance(v, bool) and v == v:
                    ends[d] = round(float(v), 2)
        ends.update({month_end(int(k[:4]), int(k[5:7])): round(h[k], 2) for k in anchors if k < cur and h.get(k) is not None})
        ends[today] = round(a.balance, 2)
        first = anchors[0]
        pre = depot_before(first, mmv, mm_start)
        if pre is not None:
            return ends, round(pre, 2), None
        return ends, ends[min(ends)], min(ends)
    day_sum: Dict[date, float] = {}
    for t in led.transactions(u):
        day_sum[t.booking_date] = day_sum.get(t.booking_date, 0.0) + t.amount
    bal, own = round(a.balance, 2), {}
    for d in sorted(day_sum, reverse=True):
        own[d] = bal
        bal = round(bal - day_sum[d], 2)
    days = sorted(own)

    def by_bookings(d: date) -> float:
        i = bisect.bisect_right(days, d)
        return own[days[i - 1]] if i else bal

    def shift(mk: str) -> float:          # what the balance sheet's month end adds to the bookings' (0 from this month on)
        mk = max(mk, "%04d-%02d" % months[0])
        if mk >= cur or h.get(mk) is None:
            return 0.0
        return round(h[mk] - by_bookings(month_end(int(mk[:4]), int(mk[5:7]))), 2)
    ends = {d: round(own[d] + shift(month_key(d)), 2) for d in days}
    prev = shift("%04d-%02d" % months[0])
    for (y, m) in months[1:]:
        now = shift("%04d-%02d" % (y, m))
        if abs(now - prev) >= 0.005:
            d = date(y, m, 1)
            ends[d] = round(by_bookings(d) + now, 2)
        prev = now
    return ends, round(bal + shift("%04d-%02d" % months[0]), 2), None


def balance_curve(app: "App", uuids: List[str], frm: str = "", to: str = "", today: Optional[date] = None) -> dict:
    """The balance of these accounts at the end of each day, as MoneyMoney's chart above the transactions: from today's balance
    backwards over the booked transactions, as the column Saldo and the balance sheet count it (running_balances,
    Ledger.month_end_balances), to the cent. Several accounts: their sum. With every transaction read (balance.months_back 0)
    an account counts from its first booking on -- before it there was no such account, as in the balance sheet; with only the
    last months read, the chart starts with them. Depots and accounts whose history comes from balances: every month's end as
    in the balance sheet (_curve_from_balances) -- a depot changes on each day with a known value (MoneyMoney's database,
    Kontor's daily record), at each known month's end and today. Left out, never estimated: groups
    (their accounts count), accounts in another currency than the chart's (never converted: euros, or the one currency all of
    them share), and with other accounts a depot whose value is unknown for part of the days (alone: the chart starts with its
    first known value). An account that begins after the chart's first day (its first booking; nothing on it before) moves the sum by
    its whole balance -- a loan entered later: a jump from a million to almost nothing. Named (begins), so that the chart can tell it. frm/to: the days shown (ISO, '' open); never past today unless a booking is. Answer: {start, end,
    opening (the balance at the end of the day before start), points [[day, balance at its end], ...] for each day it changes,
    currency ('' = euros), counted (accounts in the sum), begins [{uuid, name, day (its first booking), amount (its balance at
    the end of that day)}], left_out [{uuid, name, why, from (why "from": the month from which on
    it is known)}]}."""
    led = app.ledger
    today = today or date.today()
    out: Dict[str, Any] = {"start": None, "end": None, "opening": 0.0, "points": [], "currency": "", "counted": 0, "begins": [], "left_out": []}
    if led is None:
        return out
    accs: List[Account] = []
    seen = set()
    for u in uuids[:CURVE_ACCOUNTS]:
        a = led.accounts.get(u)
        if a is None or a.group or u in seen:
            continue
        seen.add(u)
        accs.append(a)
    unit_of = lambda a: (a.currency or "EUR").upper()
    units = {unit_of(a) for a in accs}
    unit = units.pop() if len(units) == 1 else "EUR"
    out["left_out"] += [{"uuid": a.uuid, "name": a.name, "why": "currency"} for a in accs if unit_of(a) != unit]
    accs = [a for a in accs if unit_of(a) == unit]
    out["currency"] = "" if unit == "EUR" else unit
    if not accs:
        return out
    try:
        lo = date.fromisoformat(frm) if frm else None
        hi = date.fromisoformat(to) if to else None
    except ValueError:
        lo = hi = None
    full = int(((app.config.get("balance") or {}).get("months_back", 0) or 0)) <= 0
    # each account: its balance at the end of each day it changes, before the first of them, from when it counts (0 before),
    # and from when it is known (a depot without a balance before that day)
    ends: Dict[str, Dict[date, float]] = {}
    before: Dict[str, float] = {}
    begins: Dict[str, Optional[date]] = {}
    new: Dict[str, date] = {}          # accounts that begin with their first booking: nothing on them before, or nothing known
    known: Dict[str, date] = {}
    st = mmh = None
    for a in accs:
        if history_source(app, a) == "balances":
            if st is None:
                st, mmh = app.store.load_shared("state.json", {}) or {}, app.store.load_shared(MM_HISTORY_FILE, {}) or {}
            ends[a.uuid], before[a.uuid], k = _curve_from_balances(app, a, today, st, mmh)
            begins[a.uuid] = None
            if k is not None:
                known[a.uuid] = k
            continue
        day_sum: Dict[date, float] = {}
        for t in led.transactions(a.uuid):
            day_sum[t.booking_date] = day_sum.get(t.booking_date, 0.0) + t.amount
        bal, e = round(a.balance, 2), {}
        for d in sorted(day_sum, reverse=True):
            e[d] = bal
            bal = round(bal - day_sum[d], 2)
        ends[a.uuid], before[a.uuid] = e, bal
        begins[a.uuid] = min(e) if e and full else None          # (an account without bookings: its balance, all along)
        if e and (full or abs(bal) < 0.005):
            new[a.uuid] = min(e)
    all_days = sorted({d for e in ends.values() for d in e})
    first = min((b for b in begins.values() if b), default=None)
    start = max([d for d in (lo, first, None if full else earliest_needed(app.config, today)) if d], default=None) \
        or (all_days[0] if all_days else today)
    alone = bool(known) and len(known) == len(ends)
    if alone:          # only depots known from some day on: from the day after the last of those days (its end known, as each day's)
        start = max([start] + [k + timedelta(days=1) for k in known.values()])
    leave = lambda u: out["left_out"].append({"uuid": u, "name": led.accounts[u].name, "why": "from", "from": month_key(known[u])})
    for u, k in known.items():
        if k >= start:          # with other accounts: left out, named with the month from which on it is known
            leave(u)
            for x in (ends, before, begins):
                x.pop(u)
    out["counted"] = len(ends)
    by_day: Dict[date, List[str]] = {}
    for u, e in ends.items():
        for d in e:
            by_day.setdefault(d, []).append(u)
    days = sorted(by_day)
    end = max(today, days[-1]) if days else today
    if hi is not None:
        end = min(end, hi)
    if start > end:
        if alone:          # no day of the period after the first known value: named, as with other accounts
            for u in known:
                leave(u)
            out["counted"] = 0
        return out

    def at_end_of(u: str, d: date) -> float:          # one account's balance at the end of day d (0 before it counts)
        if begins[u] is not None and d < begins[u]:
            return 0.0
        e = ends[u]
        past = [x for x in e if x <= d]
        return e[max(past)] if past else before[u]
    now = {u: at_end_of(u, start - timedelta(days=1)) for u in ends}
    total = round(sum(now.values()), 2)
    out.update(start=start.isoformat(), end=end.isoformat(), opening=total)
    out["begins"] = [{"uuid": u, "name": led.accounts[u].name, "day": b.isoformat(), "amount": ends[u][b]}
                     for u, b in sorted(((u, b) for u, b in new.items() if start < b <= end), key=lambda x: (x[1], -abs(ends[x[0]][x[1]])))]
    for d in days:
        if d < start or d > end:
            continue
        for u in by_day[d]:
            total = round(total - now[u] + ends[u][d], 2)
            now[u] = ends[u][d]
        out["points"].append([d.isoformat(), total])
    return out


MERGED_MAX = 50          # accounts one filter of combined accounts may name (Konten & Regeln never combines so many)


def filter_accounts(app: "App", ref: str) -> Set[str]:
    """The accounts a filter of Umsätze & Belege names: an account; a group of them (the account list): all accounts below it;
    accounts combined ("m:<id>,<id>,...": the filter's account menu, a combination as the balance sheet shows it -- Konten &
    Regeln -> Konten). Ids that are no account match nothing; more than MERGED_MAX: none."""
    if ref.startswith("m:"):
        us = {u.strip() for u in ref[2:].split(",") if u.strip()}
        return us if len(us) <= MERGED_MAX else set()
    a = app.ledger.accounts.get(ref) if app.ledger is not None else None
    return {x.uuid for x in app.ledger.descendants(a.uuid)} if a is not None and a.group else {ref}


def running_balances(app: "App", ref: str) -> Optional[Dict[int, float]]:
    """An account's balance after each of its booked transactions (id -> balance), as MoneyMoney shows it beside them: from
    today's balance backwards over the bookings, newest first and within a day by id -- as the balance sheet's history from
    bookings (Ledger.month_end_balances), to the cent. Accounts combined ("m:<id>,<id>", filter_accounts): their balance
    together, from the sum of today's balances backwards over all their bookings (a move between them changes nothing).
    None: no such account, a group, a depot, an account whose history comes from balances (its bookings do not make up its
    balance), accounts in more than one currency -- then no balance is shown, never one estimated."""
    led = app.ledger
    us = sorted(filter_accounts(app, ref)) if ref.startswith("m:") else [ref]
    accs = [led.accounts.get(u) for u in us] if led is not None else []
    if not accs or any(a is None or a.group or a.portfolio for a in accs) or len({(a.currency or "EUR").upper() for a in accs}) > 1:
        return None
    if any(from_balances(app, u) for u in us):
        return None
    now = tuple(a.balance for a in accs)
    hit = getattr(app, "_running", None)
    if hit and hit[0] is led and hit[1] == us and hit[2] == now:
        return hit[3]
    out: Dict[int, float] = {}
    bal = round(sum(round(a.balance, 2) for a in accs), 2)
    for t in sorted((t for u in us for t in led.transactions(u)), key=lambda t: (t.booking_date, t.id), reverse=True):
        out[t.id] = bal
        bal = round(bal - t.amount, 2)
    app._running = (led, us, now, out)
    return out


BY_HAND_KEY = re.compile(r"[A-Za-z0-9_-]{16,64}")
BY_HAND_TEXT = {"name": 120, "purpose": 500, "category": 2000}          # (a category: MoneyMoney's whole path, deep trees too -- it must be one there)


def by_hand_entry(body: dict) -> Tuple[Optional[dict], str]:
    """The form of a booking by hand as sent: (entry, "") or (None, why not) -- an account's id, a day (from 1990 to five years
    ahead), a name or a purpose (control and format characters dropped, a line break kept in the purpose), an amount in whole cents
    other than 0 (1,005 is refused: shown 1,01 but booked 1,00 -- what is booked is what was asked about),
    a category's path or none; the form's key (book_by_hand: each books once). Whether the account takes it is asked later."""
    acc, key = body.get("account"), body.get("key")
    if not isinstance(acc, str) or not re.fullmatch(r"[0-9A-Za-z-]{8,64}", acc):
        return None, tr("s_hand_konto")
    if not isinstance(key, str) or not BY_HAND_KEY.fullmatch(key):
        return None, tr("s_hand_ungueltig")
    try:
        day = date.fromisoformat(str(body.get("date") or ""))
    except ValueError:
        return None, tr("s_hand_datum")
    if not date(1990, 1, 1) <= day <= date.today() + timedelta(days=5 * 366):
        return None, tr("s_hand_datum")
    texts = {}
    for k, most in BY_HAND_TEXT.items():
        v = body.get(k)
        if v is not None and not isinstance(v, str):
            return None, tr("s_hand_ungueltig")
        v = re.sub(r"\r\n?", "\n", v or "")
        v = "".join(c for c in v if (c == "\n" and k == "purpose") or unicodedata.category(c) not in ("Cc", "Cf", "Zl", "Zp")).strip()
        if len(v) > most:
            return None, tr("s_hand_zu_lang")
        texts[k] = v
    if not texts["name"] and not texts["purpose"]:
        return None, tr("s_hand_name_oder_zweck")
    amount = body.get("amount")
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount != amount or abs(amount) > 1e10 or abs(round(amount, 2)) < 0.005:
        return None, tr("s_hand_betrag")
    if round(amount, 2) != amount:                       # (exact: also 1.234.567.890,12 -- amount * 100 is not, from 10^8 on)
        return None, tr("s_hand_cent")
    return dict(texts, account=acc, date=day, amount=round(float(amount), 2)), ""


# the list's columns beyond its own (chosen on the page): read from the transaction as MoneyMoney exported it, read only
EXTRA_COLUMNS = ("value_date", "booking_text", "e2e", "counter_iban", "comment")


def extra_columns(tx: Optional[Tx], cols: List[str]) -> dict:
    """The extra columns of one row of the list -- empty for one Kontor only plans (not in MoneyMoney yet). (A fixed table, no
    attribute by a name from the request.)"""
    has = tx is not None
    vals = {"value_date": tx.value_date.isoformat() if has and tx.value_date else None, "booking_text": (tx.booking_text if has else "") or "",
            "counter_iban": (tx.counter_iban if has else "") or "", "comment": (tx.comment if has else "") or "", "e2e": (tx.e2e if has else "") or ""}
    return {c: vals[c] for c in cols if c in vals}


def transaction_details(app: "App", tx_id: str) -> Optional[dict]:
    """One transaction of the list (an account in an area) with all MoneyMoney exported of it: the whole purpose, value date,
    booking text, the other side's IBAN and BIC, the SEPA references, MoneyMoney's comment and tick -- read only."""
    if not tx_id.isdigit() or app.ledger is None:
        return None
    row = next((t for t in app.umsatzliste() if t["id"] == int(tx_id)), None)
    tx = next((t for t in app.ledger.txs if t.id == int(tx_id)), None)
    if row is None or tx is None:
        return None
    return dict(row, purpose=tx.purpose, name=tx.name, value_date=tx.value_date.isoformat() if tx.value_date else None,
                booking_text=tx.booking_text, counter_iban=tx.counter_iban, counter_bic=tx.counter_bic, e2e=tx.e2e,
                mandate=tx.mandate, creditor_id=tx.creditor_id, comment=tx.comment, checkmark=tx.checkmark, booked=tx.booked,
                vat=vat_payment(app, tx))


def vat_payment(app: "App", tx: Tx) -> Optional[dict]:
    """A payment of an area that files VAT returns, as its return counts it (vat.build_vat): its category's VAT -- yours or Kontor's
    proposal --, what its electronic invoices say of it ("einvoice": vat.einvoice_vat; None: none) and yours for this payment
    (tax.vat_of), chosen in its side panel; "lease": the rent it was matched to, taxed by its lease and not by the payment ("fits":
    it looks like it, from a payer the lease does not name). None: no such area, or a payment no return reads (a transfer, a
    repayment, interest on a loan account)."""
    import vat as vat_mod
    st = app.config.get("tax") or {}
    for area in bereiche_for(app.ledger, app.config):
        sett = vat_mod.settings(app.config, area["id"])
        if sett is None or not any(a.uuid == tx.account_uuid for a in area["leaves"]):
            continue
        rows = tax_rows(app, area["id"])[0]
        what, path = next(((w, p) for t, w, p in rows if t.id == tx.id), ("", ""))
        if what not in ("cat", "none"):
            return None
        c = next((c for c in vat_mod.category_rates(rows, vat_mod.rates(app.config)) if c["path"] == path), None) if what == "cat" else None
        rent = vat_rents(app, area["id"])
        er = vat_mod.einvoice_payments(rows, vat_mod.rates(app.config), {k: v for k, v in (st.get("vat_of") or {}).items() if k != str(tx.id)}, _vat_invoices(app)[1]).get(tx.id)
        return {"area": area["id"], "path": path if c else "", "category": ("none" if c["rate"] == "none" else c["side"] + ":" + c["rate"]) if c else "",
                "einvoice": er, "proposed": bool(c and c["proposed"]), "mark": vat_mod.mark_of(st.get("vat_of") or {}, tx), "lease": rent.lease_of(tx.id) if rent else None}
    return None


# The transactions' export, column by column, as the page's table names them (web/app.js, UMS_COLS: their keys): the heading's
# text, the width, the format -- a date as Excel's date, a count or an id as a whole number, an amount in its currency (Fmt, per row)
TX_EXPORT_COLS = {"date": ("datum", 11, DATE), "value_date": ("wertstellung", 11, DATE), "entity": ("bereich", 18, None),
                  "account": ("konto_2", 24, None), "name": ("name", 30, None), "purpose": ("verwendungszweck", 50, None),
                  "booking_text": ("buchungstext", 18, None), "e2e": ("referenz", 28, None), "counter_iban": ("iban_gegenseite", 28, None),
                  "comment": ("kommentar_mm", 30, None), "amount": ("betrag", 15, None), "balance": ("saldo", 15, None),
                  "category": ("kategorie", 26, None), "receipts": ("beleg", 8, INT), "id": ("", 10, INT)}
TX_EXPORT_DEFAULT = ("date", "account", "name", "purpose", "amount", "category", "receipts", "id")


def export_sheets(app: App, was: str, bereich: Optional[str], modus: str, view: Optional[dict] = None, query: Optional[dict] = None) -> List[Sheet]:
    """view (balance sheet): the state of the table on screen -- open positions, open portfolios, hidden rows shown --
    so that the workbook opens like the page; everything else is in it too, collapsed (Excel's outline)."""
    ds = app.dataset(shared=True)
    if ds.get("empty"):
        raise ValueError(tr("s_noch_keine_daten_zuerst_einen"))
    key = bereich or ds.get("main_area") or ""
    b = (ds.get("areas") or {}).get(key, {})
    name = (ds.get("area_names") or {}).get(key, "")
    if was in ("balance", "cashflow", "planning") and (not b or "error" in b):
        raise ValueError(tr("s_bereich_nicht_vorhanden_oder_fehlerhaf"))

    def columns(include_plan: bool):
        # with the plan, the running month twice: what is booked so far, and beside it the month as planned (report.RUN); a year
        # takes the second -- booked and still to come, each once
        ist = b.get("months", [])
        plan = ([b["plan_running"]] if b.get("plan_running") else []) + b.get("plan_months", []) if include_plan else []
        allm = ist + plan
        if modus == "years":
            allm = [m for m in allm if m + RUN not in plan]
            years = sorted({m[:4] for m in allm})
            return [(y, [m for m in allm if m.startswith(y)], any(m in plan for m in allm if m.startswith(y))) for y in years]
        return [(m[:7], [m], m in plan) for m in allm]

    if was == "balance":
        v = view or {}
        cols = columns(True)
        bil = b.get("balance", {})
        real = None
        if v.get("real"):                                   # in today's money, as the page shows it (price_index.py)
            real = app.price_factors(key, list(b.get("months") or []) + ([b["plan_running"]] if b.get("plan_running") else []) + list(b.get("plan_months") or []),
                                     price_index.base_month(str(b.get("actual_until") or ""), date.today()))
            bil = price_index.deflate(bil, real["factors"])
        proj = {r["id"]: r.get("amounts") or {} for r in ((bil.get("projection") or {}).get("rows") or [])}
        allw = lambda r: dict(r.get("amounts") or {}, **proj.get(r.get("id"), {}))
        inakt = int(((app.config.get("balance") or {}).get("inactive_months") or 12))
        recent = (b.get("months") or [])[-inakt:]
        empty = lambda w: all(_last(w, ms) is None or abs(_last(w, ms)) < 0.005 for _, ms, _p in cols)
        rows, bold, levels, hidden = [], [], [], []

        def add(label, w, level, hide, strong=False):
            rows.append([label] + [_last(w, ms) for _, ms, _p in cols])
            levels.append(level)
            if strong:
                bold.append(len(rows) - 1)
            if hide:
                hidden.append(len(rows) - 1)
        def account(r: dict, level: int, shown: bool) -> None:
            """An account (one level below what holds it; shown: that is open) and the securities of a portfolio below it."""
            skip = not v.get("all") and (r.get("inactive") or empty(allw(r)))
            add("    " * level + r["name"], allw(r), level, not shown or skip)
            dep_open = shown and not skip and r["id"] in v.get("dep", ())
            for w in r.get("securities") or []:
                gone = not v.get("all") and (empty(w["amounts"]) or not any(w["amounts"].get(m) not in (None, 0) for m in recent))
                add("    " * (level + 1) + w["name"] + (" (%s)" % w["isin"] if w.get("isin") and w["isin"] != w["name"] else ""), w["amounts"],
                    level + 1, not dep_open or gone)
        # accounts you combined: one row in the place of the first, its accounts below it (open as on the page)
        merged = {u: m for m in bil.get("merged") or [] for u in m.get("members") or []}
        by_id = {r["id"]: r for r in bil.get("rows", []) if not r["group"]}
        done: Set[str] = set()
        role_open = False
        for r in bil.get("rows", []):
            if r["group"]:
                role_open = r["role"] in v.get("open", ())
                add(r["name"], allw(r), 0, False, True)
                continue
            m = merged.get(r["id"])
            if m is None:
                account(r, 1, role_open)
                continue
            if m["id"] in done:
                continue
            done.add(m["id"])
            mem = [by_id[u] for u in m["members"] if u in by_id]
            w = dict(m.get("amounts") or {}, **(m.get("plan") or {}))
            skip = not v.get("all") and (all(x.get("inactive") for x in mem) or empty(w))
            add("    " + merged_name(m, mem, allw, cols), w, 1, not role_open or skip)
            for x in mem:
                account(x, 2, role_open and not skip and m["id"] in v.get("mrg", ()))
        nw = dict(bil.get("net_worth", {}), **((bil.get("projection") or {}).get("net_worth") or {}))
        add(tr("x_nettovermoegen"), nw, 0, False, True)
        add(tr("x_davon_liquide"), bil.get("liquid_net_worth", {}), 0, False)
        for role in dict.fromkeys(r["role"] for r in bil.get("outside") or []):       # outside net worth, collapsed per kind
            accs = [r for r in bil["outside"] if r["role"] == role]
            fx = role == "foreign_currency"                     # other currencies: each in its own, no sum
            tot = {} if fx else {m: round(sum((r["amounts"].get(m) or 0.0) for r in accs), 2) for m in {m for r in accs for m in r["amounts"]}}
            add((tr("fremdwaehrung_nicht_umgerechnet") if fx else role_label(role) + " (" + tr("x_nicht_im_nw") + ")"), tot, 0, False, True)
            for r in accs:
                add("    " + r["name"] + (" (%s)" % r.get("currency") if fx else ""), r["amounts"], 1, role not in v.get("open", ()))
        if real:                                            # what the figures are: the money of which month, the index until when
            rows += [[""], [tr("x_kaufkraft") % (real["base"], real["known_until"], ("%.1f" % real["rate"]) if i18n.lang() == "en" else ("%.1f" % real["rate"]).replace(".", ","))]]
            levels += [0, 0]
        head = [tr("x_konto")] + [c[0] + (tr("x_plan_suffix") if c[2] else "") for c in cols]
        return [Sheet(tr("x_bilanz") + " " + name, head, rows, bold_rows=bold, levels=levels, hidden_rows=hidden)]

    if was in ("cashflow", "planning"):
        cols = columns(True)
        rows, bold, levels, hidden = [], [], [], []

        def line(r, level=0, hide=False):
            rows.append(r); levels.append(level)
            if hide:
                hidden.append(len(rows) - 1)
        # as on the page: operating (income, expenses), investing and financing by kind, the change in cash between the cash at
        # the start and at the end, changes in value, the change in net worth -- each with its sum; the rows beneath grouped
        secs = {sek["name"]: sek for sek in b.get("cashflow", {}).get("sections", [])}
        sums = b.get("cashflow", {}).get("sums", {})
        ue = b.get("cashflow", {}).get("reconciliation", {}) or {}
        all_m = sorted(sums)
        total = lambda k: [round(sum((sums.get(m) or {}).get(k, 0.0) for m in ms), 2) for _, ms, _p in cols]
        allv = lambda z: dict(z["amounts"], **((z.get("plan") or {}).get("amounts", {})))
        val = lambda z: [round(sum(allv(z).get(m, 0.0) for m in ms), 2) for _, ms, _p in cols]

        # accounts you combined (report.merged_cashflow): their own rows as one, named as in the balance sheet for these columns,
        # each row inside it (collapsed); in the changes in value one group of the combination
        bal = b.get("balance") or {}
        mrg = {(m["section"], r): m for m in b.get("cashflow", {}).get("merged") or [] for r in m["members"]}
        combos = {m["id"]: m for m in bal.get("merged") or []}
        by_acc = {r["id"]: r for r in bal.get("rows", []) if not r.get("group")}
        bproj = {r["id"]: r.get("amounts") or {} for r in (bal.get("projection") or {}).get("rows") or [] if not r.get("group")}
        cname = {c: merged_name(m, [by_acc[u] for u in m.get("members") or [] if u in by_acc], lambda r: dict(r.get("amounts") or {}, **bproj.get(r["id"], {})), cols)
                 for c, m in combos.items()}

        def items(name, sek):
            """The section's rows by their group, the rows of accounts combined as one (each with its "members")"""
            groups, made = {}, {}
            for z in sek["rows"]:
                m = mrg.get((name, z["row"]))
                if m is None:
                    groups.setdefault(z["group"], (None, []))[1].append(z)
                    continue
                if m["id"] not in made:
                    nm_ = cname.get(m["combo"]) or ""
                    made[m["id"]] = x = {"row": m["id"], "members": [], "label": tr(m["lbl"], nm_, *(z.get("lbl") or [])[2:]) if m["lbl"] else nm_}
                    g = m["group"] if m["group"] is not None else "\u0000" + m["combo"]
                    groups.setdefault(g, (None if m["group"] is not None else nm_, []))[1].append(x)
                made[m["id"]]["members"].append(z)
            return groups

        def zline(z, depth, hide):
            line(["    " * depth + (tr(*z["lbl"]) if z.get("lbl") else z["row"])] + val(z), depth, hide)
            for d in z.get("details") or []:             # the categories inside a position (collapsed; plan columns: their plan, where they have one)
                dv = dict(d["amounts"], **((d.get("plan") or {}).get("amounts") or {}))
                line(["    " * (depth + 1) + (d["category"] or tr("cf_geschaetzt"))] + [None if p_ and not d.get("plan") else round(sum(dv.get(m, 0.0) for m in ms), 2) for _, ms, p_ in cols], depth + 1, True)

        def section(name, label, level):
            sek = secs.get(name)
            if not sek or not sek["rows"]:
                return
            line(["    " * level + label] + total(name), level); bold.append(len(rows) - 1)
            for g, (gname, zs) in items(name, sek).items():
                vals = lambda z: [round(sum(v), 2) for v in zip(*[val(y) for y in z["members"]])] if "members" in z else val(z)
                single = len(zs) == 1 and (zs[0]["row"] == g or (gname is not None and zs[0].get("label") == gname))
                depth = level + 1
                if not single:
                    first = zs[0]["members"][0] if "members" in zs[0] else zs[0]
                    glabel = gname if gname is not None else tr(*first["glbl"]) if first.get("glbl") else g
                    line(["    " * depth + glabel] + [round(sum(v), 2) for v in zip(*[vals(z) for z in zs])], depth)
                    depth += 1
                for z in zs:
                    if "members" not in z:
                        zline(z, depth, not single and depth > level + 2)
                        continue
                    line(["    " * depth + z["label"]] + vals(z), depth, not single and depth > level + 2)
                    for y in z["members"]:
                        zline(y, depth + 1, True)
        line([tr("cf_operativ")] + total("operating")); bold.append(len(rows) - 1)
        section("income", tr("einnahmen"), 1)
        section("expenses", tr("ausgaben"), 1)
        for name, key in (("investing", "cf_investitionen"), ("financing", "cf_finanzierung"), ("unclear", "cf_unklar")):
            section(name, tr(key), 0)

        def balance(m):                                  # bank balance at the end of a month (None: not known or not there)
            return (sums.get(m) or {}).get("bank") if m else None

        def before(m):                                   # the month before (of the running one, also as planned: the last closed one)
            i = all_m.index(m[:7]) if m[:7] in all_m else all_m.index(m) if m in all_m else 0
            return all_m[i - 1] if i > 0 else None

        def check(key):
            def cell(ms, plan):
                done = [m[:7] for m in ms if m[:7] <= b.get("actual_until", "")]          # (the running month as planned: its bookings so far)
                if plan and ms != [b.get("plan_running")] or not done or any(m not in ue for m in done):
                    return None                              # not every month checked: no claim
                offs = [ue[m][key] for m in done if abs(ue[m][key]) >= 0.005]
                if offs and abs(sum(offs)) < 0.005:
                    return tr("ue_ausgeglichen")             # months differ, but cancel out over the column
                return round(sum(offs), 2) if offs else 0.0
            line([tr("cf_abgleich")] + [cell(ms, p_) for _, ms, p_ in cols])
        line([tr("bankguthaben_anfang")] + [balance(before(ms[0]) if ms else None) for _, ms, _p in cols])
        line([tr("zahlungsfluss_gesamt_veraenderung_liqu")] + total("cash_change")); bold.append(len(rows) - 1)
        check("diff_cash")
        line([tr("bankguthaben_ende")] + [balance(ms[-1]) if ms else None for _, ms, _p in cols])
        # investing, repaying, loans: only moved between your accounts -- added back, the rows add up to the change in net worth
        moves = {}
        for name, sek in secs.items():
            if name != "valuation":
                for z in sek["rows"]:
                    if not z.get("nw"):
                        moves.setdefault(tr(*z["glbl"]) if z.get("glbl") else z["group"], []).append(z)
        mv = {g: [round(-sum(v), 2) for v in zip(*[val(z) for z in zs])] for g, zs in moves.items()}
        mv = {g: v for g, v in mv.items() if any(abs(x) >= 0.005 for x in v)}
        if mv:
            line([tr("cf_umschichtungen")] + [round(sum(v), 2) for v in zip(*mv.values())]); bold.append(len(rows) - 1)
            for g, v in mv.items():
                line(["    " + g] + v, 1)
        section("valuation", tr("cf_wertaenderungen"), 0)
        line([tr("cf_veraenderung_nv")] + total("net_worth_delta")); bold.append(len(rows) - 1)
        check("unexplained")
        head = [tr("x_position")] + [c[0] + (tr("x_plan_suffix") if c[2] else "") for c in cols]
        levels += [0] * (len(rows) - len(levels))
        sheets = [Sheet(tr("x_planung" if was == "planning" else "x_kapitalfluss") + " " + name, head, rows, bold_rows=bold, levels=levels, hidden_rows=hidden)]
        if was == "planning":
            pr = b.get("balance", {}).get("projection", {})
            pcols = [c for c in cols if c[2]]
            prow, pbold = [], []
            of = {u: m for m in bal.get("merged") or [] for u in m.get("members") or []}          # accounts combined: one row, theirs below it
            done, prs = set(), {r.get("id"): r for r in pr.get("rows", []) if not r.get("group")}
            for r in pr.get("rows", []):
                m = None if r.get("group") else of.get(r.get("id"))
                if m is not None:
                    if m["id"] in done:
                        continue
                    done.add(m["id"])
                    mem = [by_acc[u] for u in m["members"] if u in by_acc]
                    prow.append(["    " * r["depth"] + merged_name(m, mem, lambda x: dict(x.get("amounts") or {}, **bproj.get(x["id"], {})), pcols)]
                                + [_last(m.get("plan") or {}, ms) for _, ms, _p in pcols])
                    for u in m["members"]:
                        if u in prs:
                            prow.append(["    " * (r["depth"] + 1) + prs[u]["name"]] + [_last(prs[u]["amounts"], ms) for _, ms, _p in pcols])
                    continue
                prow.append(["    " * r["depth"] + r["name"]] + [_last(r["amounts"], ms) for _, ms, _p in pcols])
                if r.get("group"):
                    pbold.append(len(prow) - 1)
            prow.append([tr("x_nw_plan")] + [_last(pr.get("net_worth", {}), ms) for _, ms, _p in pcols]); pbold.append(len(prow) - 1)
            prow.append([tr("x_liq_plan")] + [_last(pr.get("cash", {}), ms) for _, ms, _p in pcols])
            sheets.append(Sheet(tr("x_fortschreibung"), [tr("x_position")] + [c[0] for c in pcols], prow, bold_rows=pbold))
            P = b.get("plan", {})
            prm = [[k, P.get(k)] for k in PLAN_PARAMS] + [["defaults", json.dumps(P.get("defaults") or {}, ensure_ascii=False)]]
            for zn, zc in (P.get("rows") or {}).items():
                prm.append([tr("x_zeile") % zn, json.dumps(zc, ensure_ascii=False)])
            sheets.append(Sheet(tr("x_parameter"), [tr("x_parameter"), tr("x_wert")], prm, widths=[40, 60], freeze="A2"))
        return sheets

    if was == "tax":
        T = ds.get("tax", {})
        sheets = []
        for ent in T.get("entities", []):
            rows, bold = [], []
            for y, J in sorted(ent["years"].items()):
                rows.append([y, "", None, None]); bold.append(len(rows) - 1)
                for pos, p in J["positions"].items():
                    rows.append(["", pos, p["amount"], None]); bold.append(len(rows) - 1)
                    for k in p["categories"]:
                        rows.append(["", "        " + k["path"], k["amount"], k["count"]])
                for o, d in J["properties_list"].items():
                    rows.append(["", tr("x_vermietung") % o, d["result"], None]); bold.append(len(rows) - 1)
                    for a, v in d["kinds"].items():
                        rows.append(["", "        " + a, v, None])
                    for l, v in d["debt_interest"].items():
                        rows.append(["", "        " + tr("x_schuldzinsen") % l, v, None])
                    rows.append(["", "        " + tr("x_afa"), -abs(d["depreciation"]) if d["depreciation"] else 0, None])
                if J["uncategorized_flag"]["count"]:
                    rows.append(["", tr("x_ohne_kategorie"), J["uncategorized_flag"]["amount"], J["uncategorized_flag"]["count"]])
            if ent.get("not_converted"):                 # as on the page: which accounts are not in it (another currency)
                rows.append(["", tr("steuer_nicht_umgerechnet", ", ".join("%s (%s)" % (x["account"], x["currency"]) for x in ent["not_converted"])), None, None])
            sheets.append(Sheet(ent["name"], [tr("x_jahr"), tr("x_position"), tr("x_betrag"), tr("x_buchungen")], rows, widths=[8, 56, 16, 12], freeze="A2", bold_rows=bold))
        return sheets or [Sheet(tr("x_steuer"), [tr("x_hinweis")], [[tr("x_keine_daten")]])]

    if was == "transactions":
        # as on the page: the filtered transactions, all of them (not only the first shown)
        if query is not None:
            ums, counts, _ = filter_transactions(app, query)
            bereich = query.get("entity") or None
            name = (ds.get("area_names") or {}).get(bereich or "", "")
        else:
            ums = app.umsatzliste()
            if bereich:
                ums = [u for u in ums if u["entity"] == bereich]
            counts = Belege(app.store, app.config).counts()
        # the columns the page shows, in its order (cols: its keys) -- none sent (an older page): those this export always had
        cols = list(dict.fromkeys(c for c in str((query or {}).get("cols") or "").split(",") if c in TX_EXPORT_COLS)) or list(TX_EXPORT_DEFAULT)
        run = None
        if "balance" in cols:          # one account, in the order of time: its balance after each booking, as beside them on the page
            acc = str((query or {}).get("balance_of") or (query or {}).get("account") or "")
            run = running_balances(app, acc) if acc and SORTS.get(str((query or {}).get("sort") or "date"), SORTS["date"]) is SORTS["date"] else None
            if run is None:
                cols.remove("balance")          # (none known: no column, never one estimated)
        more = [c for c in cols if c in EXTRA_COLUMNS]
        txs = {x.id: x for x in app.ledger.txs} if more and app.ledger is not None else {}
        areas = ds.get("area_names") or {}

        def in_currency(v: Optional[float], u: dict) -> Optional[Fmt]:
            return None if v is None else Fmt(v, money(u.get("currency") or "EUR"))          # (no currency named: euros -- another one never shown as euros)
        # each column's own way to its cell (u: the booking as the list has it, extra: its extra_columns)
        ways: Dict[str, Callable[[dict, dict], Any]] = {
            "amount": lambda u, extra: in_currency(u.get("amount"), u), "balance": lambda u, extra: in_currency(run.get(u["id"]), u),          # (none beside a pending one)
            "date": lambda u, extra: u["date"], "entity": lambda u, extra: areas.get(u.get("entity") or "", ""), "account": lambda u, extra: u["account_name"],
            "name": lambda u, extra: u["name"], "purpose": lambda u, extra: u["purpose"], "category": lambda u, extra: u["category"],
            "receipts": lambda u, extra: counts.get(u["id"], 0), "id": lambda u, extra: u["id"]}
        ways.update({c: lambda u, extra, c=c: extra.get(c, "") for c in more})
        take = [ways[c] for c in cols]
        rows = []
        for u in ums:
            extra = extra_columns(txs.get(u["id"]), more) if more else {}
            rows.append([f(u, extra) for f in take])
        return [Sheet(tr("s_umsaetze") + (name if bereich else ""), [tr(TX_EXPORT_COLS[c][0]) if TX_EXPORT_COLS[c][0] else "ID" for c in cols], rows,
                      widths=[TX_EXPORT_COLS[c][1] for c in cols], freeze="A2", formats=[TX_EXPORT_COLS[c][2] for c in cols])]

    if was == "holdings":
        rows, bold = [], []
        for d in ds.get("depots", []):
            cur = d.get("currency") or "EUR"
            rows.append([d["name"] + ("" if cur == "EUR" else " (%s)" % cur), "", "", "", None, None, d["cost_basis"], d["sum"]]); bold.append(len(rows) - 1)
            for p in d["positions"]:
                rows.append(["", p["name"], p["isin"], p["asset_class"], p["quantity"], p["price"], p["cost_basis"], p["value"]])
        return [Sheet(tr("x_depots"), [tr("x_depot"), tr("x_position"), "ISIN", tr("x_klasse"), tr("x_menge"), tr("x_kurs"), tr("x_einstand"), tr("x_wert")], rows,
                      widths=[26, 36, 16, 14, 12, 12, 14, 14], freeze="A2", bold_rows=bold)]

    if was == "receipts":
        bl = Belege(app.store, app.config)
        names = {k["uuid"]: k["name"] for k in ds.get("accounts", [])}
        names.update(ds.get("area_names") or {})
        rows = [[e.get("date"), e.get("amount"), e.get("name"), names.get(e.get("account") or "", ""), names.get(e.get("entity") or "", ""),
                 e["path"], e.get("note", ""), e.get("tx_id")] for e in bl.entries()]
        return [Sheet(tr("x_belege"), [tr("x_datum"), tr("x_betrag"), tr("x_name"), tr("x_konto"), tr("x_bereich"), tr("x_datei"), tr("x_notiz"), tr("x_umsatz_id")], rows,
                      widths=[12, 14, 30, 26, 20, 50, 30, 10], freeze="A2")]

    if was == "accounts":
        rows = [["    " * k["depth"] + k["name"], k["uuid"],
                 tr("x_gruppe" if k["group"] else ("x_depot" if k["depot"] else ("x_manuell" if k["manual"] else "x_bank"))),
                 role_label(k["role"]) if k["role"] else "", k["balance_amount"], k.get("updated") or ""] for k in ds.get("accounts", [])]
        return [Sheet(tr("x_konten"), [tr("x_konto"), "UUID", tr("x_typ"), tr("x_rolle"), tr("x_saldo"), tr("x_aktualisiert")], rows, widths=[46, 38, 10, 16, 16, 18])]
    raise ValueError(tr("s_unbekannter_export") % was)


def _parse_balance_csv(text: str) -> Dict[str, Dict[str, float]]:
    """Kontoname -> {JJJJ-MM: Saldo am Monatsende} aus CSV-Text (Langformat oder Matrix), siehe history_import."""
    return history_import.balances_from_rows(history_import.read_csv_rows(text))


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

def make_handler(app: App):
    """The request handler of a Kontor (or of its demo, DemoApp). Each request goes to the demo only with a valid session of
    the demo; everything else -- also every sign-in -- to the real Kontor."""
    class H(BaseHTTPRequestHandler):
        server_version = "Kontor"
        sys_version = ""
        timeout = 60                    # a connection that sends nothing (or stops reading) ends, its thread with it

        def _handed_over(self) -> bool:
            """The real Kontor or its demo -- decided anew for each request on the connection: True when the other one answered
            (or nobody: a request of HTTP/0.9 gets no answer -- one without a status line and the security headers, read by
            whatever reads it; no browser asks that way)."""
            if not str(self.request_version).startswith("HTTP/1."):
                self.close_connection = True
                return True
            if "_home" not in self.__dict__:
                self._home = type(self)                   # the handler the connection came in with: the real Kontor's
            cls = _pick(self)
            if cls is type(self):
                return False
            self.__class__ = cls
            getattr(self, "do_" + self.command)()
            return True

        def log_message(self, fmt, *args):
            line, code = (str(args[0]) if args else ""), (str(args[1]) if len(args) > 1 else "")
            if line.startswith(("GET ", "HEAD ")) and code[:1] in ("2", "3"):
                return                          # reads that worked: no line each (polling every few seconds would fill the log)
            log.debug("%s %s %s", self.client_address[0], line.split("?", 1)[0], code)      # never the query: it can hold names

        # -- Hilfen --------------------------------------------------------
        def _remote(self) -> str:
            return self.client_address[0]

        def _loopback(self) -> bool:
            return auth.is_loopback(self._remote())

        def _cookie(self) -> Optional[str]:
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == "kontor_session":
                    return v
            return None

        def _session(self) -> Optional[dict]:
            # a request the page sends without you having touched it for a minute (status poll, progress) is no activity
            if not app.store.is_open:                    # no data key in memory: nobody is signed in
                return None
            s = app.sessions.get(self._cookie(), touch=self.headers.get("X-Kontor-Background") != "1")
            for did in (s.get("device"), s.get("opened_by")) if s is not None else ():
                # its iPhone was removed at the Mac: the session is over (also one of the demo) -- the list not readable right
                # now (a passing error): it stays, but nothing changes from it meanwhile (_device_session finds no device)
                if did and (home_app.devices is None or home_app.devices.present(did) is False):
                    app.sessions.drop_device(did)
                    return None
            return s

        def _sec_headers(self) -> None:
            self._sec_sent = True
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "img-src 'self' data: blob:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")

        def end_headers(self) -> None:
            # every answer with the security headers -- also those http.server writes itself (a method it does not know, a
            # request line too long, too many header lines; found by tests/test_attacks.py)
            if not getattr(self, "_sec_sent", False):
                self._sec_headers()
            self._sec_sent = False
            BaseHTTPRequestHandler.end_headers(self)

        def _json(self, code: int, obj: Any, extra: Optional[Dict[str, str]] = None) -> None:
            if app.DEMO:
                obj = app.shown(obj)                     # its settings without the assistant's setup (model, trusted websites)
            try:
                body = json.dumps(obj, ensure_ascii=False, default=str, allow_nan=False).encode("utf-8")
            except UnicodeEncodeError:
                # A text that is no Unicode (a lone half of a surrogate pair): written as JSON escapes it -- the answer is
                # never lost for it (it was: the connection ended without one)
                log.warning("Answer to %s: a text that is no Unicode", self.path.split("?")[0])
                body = json.dumps(no_nan(obj), ensure_ascii=True, default=str).encode("ascii")
            except ValueError:
                # A figure that is no number (NaN, Infinity -- kept from before Kontor refused them): JSON has none, and no
                # page reads an answer holding one (the window to put the value right stayed empty). Unknown instead (null).
                log.warning("Answer to %s: a figure that is no number", self.path.split("?")[0])
                body = json.dumps(no_nan(obj), ensure_ascii=True, default=str).encode("ascii")
            self._raw(code, body, "application/json; charset=utf-8", extra)

        def _raw(self, code: int, body: bytes, ctype: str, extra: Optional[Dict[str, str]] = None, cache: str = "no-store") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self._sec_headers()
            if app.DEMO:
                self.send_header("X-Kontor-Demo", "1")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            view = memoryview(body)          # in parts: the connection's time limit counts per part, not for a large file as a whole
            for i in range(0, len(view), 262144):
                self.wfile.write(view[i:i + 262144])

        def _body(self, limit: int = MAX_BODY) -> dict:
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                raise ValueError("Content-Length")
            if n < 0:
                raise ValueError("Content-Length")
            if n > limit:
                raise ValueError(tr("s_anfrage_zu_gross_d_mb") % (n // 1048576, max(1, limit // 1048576)))
            raw = self.rfile.read(n) if n else b""
            self._raw_body = raw                         # as sent: what a confirmation with Face ID is bound to (_confirmed)

            def no_number(text: str) -> float:
                """NaN, Infinity, 1e999: no JSON and nothing Kontor calculates with -- taken as sent, they were saved (a setting,
                a calculation's price) and came back in answers no page could read."""
                x = float(text)
                if x != x or x in (float("inf"), float("-inf")):
                    raise ValueError(tr("s_zahl_unlesbar") % text[:40])
                return x

            def whole(text: str) -> int:                 # (hundreds of digits: more than a number holds once it is calculated with)
                if len(text) > 300:
                    raise ValueError(tr("s_zahl_zu_gross") % text[:40])
                return int(text)
            try:
                obj = json.loads(raw.decode("utf-8") or "{}", parse_constant=no_number, parse_float=no_number, parse_int=whole)
            except RecursionError:
                raise ValueError(tr("s_json_zu_tief"))
            if not isinstance(obj, dict):
                raise ValueError(tr("s_json_erwartet"))
            plain_json(obj)
            return obj

        def _signed_in(self, remote: str, via: str, body: dict, device: Optional[str] = None) -> None:
            """After a sign-in (password, Touch ID or an iPhone's passkey, checked as always): a session of the real Kontor --
            or, asked for ("demo"), one of its demo (DemoApp): the same sign-in, but made-up data in place of yours. device: the
            iPhone of a passkey -- the session is bound to it (in the demo: ends with it). At this Mac's own address the lock
            for "tailscale serve"/Funnel is looked at again right before (a Touch ID window may have been open for minutes)."""
            if self._loopback() and app.exposure_block():
                return self._refuse_exposed(app.exposure_block() or "exposed", "sign-in", read=False)
            if body.get("demo") is not True:
                app.tries.right(remote, not auth.is_loopback(remote))
                s = app.sessions.create(remote, via, device=device)
                return self._json(200, {"ok": True, "csrf": s["csrf"]}, self._set_cookie(s["token"]))
            app.tries.opened()
            try:
                s = app.demo_box.open_session(remote, make_handler, via, opened_by=device)
            except ValueError as e:
                return self._json(429, {"error": str(e)})
            except Exception as e:
                log.exception("Demo not started")
                return self._json(500, {"error": tr("s_interner_fehler_s") % e})
            log.info("Demo opened from %s", remote)
            return self._json(200, {"ok": True, "csrf": s["csrf"], "demo": True}, self._set_cookie(s["token"]))

        def _damaged(self, e: StoreDamaged):
            """A file of Kontor's that no longer reads (found by tests/test_attacks.py: each request needing it was an internal
            error, until the next sign-in): set aside, said -- the page loaded again goes on without it."""
            log.error("%s %s: %s", self.command, urlparse(self.path).path, e)
            done = app.damaged_now(e)
            text = {"aside": "s_datei_beiseitegelegt", "start": "s_datei_beschaedigt_neustart"}.get(done, "s_datei_beschaedigt")
            return self._json(409, {"error": tr(text) % e, "damaged": True})

        def _ambiguous(self) -> bool:
            """Header lines a reader could take two ways -- two Hosts, two lengths, two tokens, a body in chunks Kontor does not
            read: never answered (a proxy in front might read the other one: request smuggling; RFC 9112 asks for 400). Kontor
            took the first of two Hosts (found by tests/test_attacks.py)."""
            h = self.headers
            return h.get("Transfer-Encoding") is not None or \
                any(len(h.get_all(k) or []) > 1 for k in ("Host", "Content-Length", "Origin", "X-CSRF-Token", "Cookie", "X-Kontor-Confirm"))

        def _proxied(self) -> bool:
            """Passed on by a proxy ("tailscale serve", Funnel, any other: they add such headers) -- such a request would arrive
            from this Mac itself and is never answered: Kontor never sits behind a proxy. Also a request whose header lines do not
            read cleanly (a line Python stops at, e.g. a space before the colon: what follows it would go unseen)."""
            h = self.headers
            if not hasattr(h, "get_payload"):            # no header lines at all (a request of HTTP/0.9): nothing of Kontor's
                return True
            if getattr(h, "defects", None) or (h.get_payload() or "").strip():
                return True
            return any(PROXIED.fullmatch(k.strip()) for k in h.keys())

        def _refuse_proxied(self) -> None:
            log.warning("Request passed on by a proxy refused (%s %s)", self.command, urlparse(self.path).path[:60])
            return self._refuse_unread(403, tr("s_weitergereicht"), {"proxied": True})

        def _refuse_exposed(self, why: str, what: str, read: bool = True) -> None:
            """Refused from this Mac's own address: "tailscale serve"/Funnel passes Kontor's port on (why: "exposed")."""
            log.warning("%s refused from this Mac: Tailscale passes Kontor's port on", what)
            text, code, extra = tr("s_ts_weitergereicht"), 403, {"exposed": True}
            return self._refuse_unread(code, text, extra) if read else self._json(code, dict({"error": text}, **extra))

        def _refuse_unread(self, code: int, text: str, extra: Optional[dict] = None) -> None:
            """An answer without reading the request (a small body is read, so that the answer arrives; a larger one ends the connection)."""
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if 0 < n <= 65536:
                self.rfile.read(n)
            elif n:
                self.close_connection = True
            return self._json(code, dict({"error": text}, **(extra or {})))

        def _wrong_password(self, pw, key: str = "s_passwort_falsch") -> bool:
            """Kontor's password, asked again for something weighty: False when it is right. Otherwise the answer is sent
            (wrong -- counted like a failed sign-in --, or: too many wrong ones, wait) and True comes back."""
            ok = app.sessions.check_password(self._remote(), str(pw or ""), app.check_password)
            if ok:
                return False
            if ok is None:
                self._json(429, {"error": tr("s_zu_viele_fehlversuche") % app.sessions.locked(self._remote())})
            else:
                self._json(401, {"error": tr(key)})
            return True

        def _set_cookie(self, token: str, clear: bool = False) -> Dict[str, str]:
            secure = "; Secure" if isinstance(self.connection, ssl.SSLSocket) else ""
            if clear:
                return {"Set-Cookie": "kontor_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0" + secure}
            return {"Set-Cookie": "kontor_session=%s; Path=/; HttpOnly; SameSite=Strict" % token + secure}

        def _host_ok(self) -> bool:
            """On the address of this Mac (127.0.0.1) only loopback names are answered: a foreign web page whose name points
            to 127.0.0.1 (DNS rebinding) gets nothing. *.localhost always means this Mac in browsers."""
            try:
                bound = self.server.server_address[0]
            except Exception:
                return True
            if not auth.is_loopback(bound):
                return True
            m = re.fullmatch(r"\[([0-9a-f:.]+)\]|([a-z0-9.-]+)", re.sub(r":[0-9]{1,5}$", "", (self.headers.get("Host") or "").strip().lower()))
            name = (m.group(1) or m.group(2)) if m else ""        # a name and a port, nothing else ("127.0.0.1:80@evil.example" is none)
            return name in ("127.0.0.1", "localhost", "::1") or name.endswith(".localhost")

        def _origin_ok(self) -> bool:
            origin = self.headers.get("Origin")
            if not origin:
                return True
            return urlparse(origin).netloc == (self.headers.get("Host") or "")

        def _static(self, path: str) -> None:
            m = re.match(r"^/docs/img/((?:de|en)/[a-z0-9_]+\.png)$", path)      # help images (made-up sample data)
            if m:
                fp = os.path.join(HERE, "docs", "img", *m.group(1).split("/"))
                if not os.path.isfile(fp):
                    return self._raw(404, b"nicht gefunden", "text/plain; charset=utf-8")
                with open(fp, "rb") as f:
                    return self._raw(200, f.read(), "image/png", cache="max-age=86400")
            name = {"/": "index.html", "/index.html": "index.html", "/app.js": "app.js", "/i18n.js": "i18n.js", "/app.css": "app.css",
                    "/icon.svg": "icon.svg", "/icon-180.png": "icon-180.png", "/icon-512.png": "icon-512.png",
                    "/manifest.webmanifest": "manifest.webmanifest", "/sw.js": "sw.js"}.get(path)
            fp = os.path.join(WEB_DIR, name) if name else None
            if not fp or not os.path.exists(fp):
                return self._raw(404, b"nicht gefunden", "text/plain; charset=utf-8")
            with open(fp, "rb") as f:
                body = f.read()
            if name in ("sw.js", "index.html"):
                body = body.replace(b"__VERSION__", version().encode("utf-8"))
            ctype = {"html": "text/html; charset=utf-8", "js": "application/javascript; charset=utf-8", "png": "image/png",
                     "css": "text/css; charset=utf-8", "svg": "image/svg+xml", "webmanifest": "application/manifest+json"}[name.rsplit(".", 1)[1]]
            self._raw(200, body, ctype, cache="no-cache")

        # -- GET -----------------------------------------------------------
        def do_GET(self):
            if self._handed_over():
                return
            u = urlparse(self.path)
            if self._proxied():
                return self._refuse_proxied()
            if self._ambiguous():
                return self._refuse_unread(400, tr("s_ungueltige_anfrage"))
            if not self._host_ok() or not self.path.startswith("/"):
                # (a target with scheme and host -- a proxy's way of asking, never a browser's: its host would go unchecked)
                return self._raw(421, b"falsche Adresse", "text/plain; charset=utf-8")
            if not u.path.startswith("/api/"):
                return self._static(u.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if "sel" not in q and re.search(r"(?:^|&)sel=(?:&|$)", u.query):          # a selection sent empty: none, not "no selection"
                q["sel"] = ""
            if app.DEMO:
                s = self._session()
                if u.path == "/api/session":
                    return self._json(200, {"signed_in": s is not None, "csrf": s["csrf"] if s else None, "demo": True, "setup_needed": False,
                                            "setup_local_only": False, "touchid": False, "touchid_available": False, "locked_seconds": 0, "passkey": False, "passkey_only": False,
                                            "local": self._loopback(), "instance": app.instance, "offline_copy": False, "version": version()})
                if not demo_allowed("GET", u.path):
                    return self._json(403, {"error": tr("s_demo_nicht_moeglich")})
            if u.path == "/api/session":
                s = self._session()
                setup = not app.password_set()           # nothing of the data is read here: the key file, the start settings
                locked = not app.store.is_open
                # an added iPhone signs in with Face ID (its passkey) while the data are open -- over https at Kontor's address
                pk = not setup and not locked and not self._loopback() and tls_connection(self.connection) and app.passkey_site() is not None \
                    and bool(app.devices is not None and app.devices.all())
                lock = app.exposure_block(EXPOSURE_WAIT) if self._loopback() else None       # (right after the start: a moment for the first look)
                return self._json(200, {"signed_in": s is not None, "csrf": s["csrf"] if s else None,
                                        "setup_needed": setup and self._loopback(),
                                        "setup_local_only": setup and not self._loopback(),
                                        # after a restart Touch ID opens the data only with its key in the key file
                                        "touchid": auth.touchid_available() and self._loopback() and app.touchid_on() and not setup
                                                   and (not locked or access.touchid_ready(app.data_dir)),
                                        "waiting": locked and not setup,           # the schedule and auto bookings wait for a sign-in
                                        "touchid_available": auth.touchid_available() and self._loopback(),
                                        "locked_seconds": app.sessions.locked(self._remote()), "local": self._loopback(), "instance": app.instance,
                                        "passkey": pk, "passkey_only": pk and app.passkey_only(),
                                        "exposed": lock == "exposed",
                                        "offline_copy": app.offline_copy(), "version": version()})
            s = self._session()
            if s is None:
                return self._json(401, {"error": tr("s_nicht_angemeldet")})
            try:
                return self._get(u.path, q, s)
            except ValueError as e:
                return self._json(400, {"error": said(e)})
            except StoreDamaged as e:
                return self._damaged(e)
            except (BrokenPipeError, ConnectionResetError):
                log.debug("GET %s: connection closed by client", u.path)
                return None
            except Exception as e:
                log.exception("GET %s", u.path)
                return self._json(500, {"error": tr("s_interner_fehler_s") % e})

        def _get(self, path: str, q: dict, s: dict):
            if path == "/api/status":
                st = app.status(self._loopback(), frisch=q.get("fresh") == "1")
                st["storage"]["damaged"] = app.set_aside()       # files that did not read at a sign-in and were set aside (App.unlock)
                a = getattr(app, "_assistant", None)            # the mark beside "KI-Assistent": its last answer (never started: none)
                st["assistant"] = a.activity() if a is not None and self._assistant_ok(s) and assistant_mod.settings(app.config)["enabled"] else None
                if self._is_local(s):
                    app._watched = time.time()           # (open in front at the Mac -- its page asks only then: App._next_look)
                    st["read_only"], st["confirm"] = False, False
                else:                                    # from another device: changes only from an added iPhone, each with Face ID (also in the demo)
                    dsess = self._device_session(s)
                    dev = dsess is not None and dsess.get("changes") is True
                    st["read_only"] = not home_app.remote_changes() or not dev
                    st["read_only_why"] = "setting" if not home_app.remote_changes() else "" if dev else "device" if dsess is not None \
                        else "password" if home_app.passkey_site() else "http"
                    st["confirm"] = not st["read_only"]
                st["trusted"] = self._may_change(s)              # the page offers what is Mac-like (booking, taking back ...): at the Mac or an added iPhone
                st["exposed"] = app.exposed()                     # "tailscale serve"/Funnel passes Kontor on (Einstellungen -> Zugang says how to stop it)
                st["python"] = "" if app.DEMO else app.python_hint()       # what there is to do about Python (Einstellungen -> Updates)
                for k in ("last_run", "last_result"):           # the page asks this every second while a sync runs: of the bookings
                    lr = st.get(k)                               # waiting only their number (Auto-Buchungen reads them: /api/runs) -- not megabytes
                    if isinstance(lr, dict) and "proposals" in lr:
                        st[k] = dict({x: v for x, v in lr.items() if x != "proposals"}, proposals_n=len(lr.get("proposals") or []))
                return self._json(200, st)
            if path == "/api/dataset":
                return self._json(200, app.dataset(shared=True))
            if path == "/api/config":
                return self._json(200, app.config)
            if path == "/api/price_index":                # the balance sheet in today's money: the factor of each month (price_index.py)
                months = price_index.span(q.get("from") or "", q.get("to") or "")
                app.price_refresh_soon()
                return self._json(200, app.price_factors(q.get("area") or "", months, price_index.base_month(q.get("base") or "", date.today())))
            if path == "/api/accounts":
                ds = app.store.load_shared("dataset.json", {}) or {}
                if app.ledger is not None:
                    return self._json(200, {"accounts": account_tree(app.ledger, app.config, None, ds.get("areas") or None), "as_of": app.ledger_time.isoformat()})
                return self._json(200, {"accounts": ds.get("accounts", []), "as_of": ds.get("created")})
            if path == "/api/categories":
                return self._json(200, {"categories": app.categories()})
            if path == "/api/offline/verifier":
                rec = app.auth_record()
                return self._json(200, {"offline": rec.get("offline") if app.offline_copy() else None, "lock_minutes": int(app.config["ui"].get("lock_minutes", 15)),
                                        "as_of": datetime.now().strftime("%Y-%m-%d %H:%M")})
            if path == "/api/sync":
                r = app.abruf() or {"newest": None, "accounts": [], "back": [], "back_count": 0}
                ds = app.store.load_shared("dataset.json", {}) or {}
                bereich = {k["uuid"]: k.get("area") or "" for k in ds.get("accounts") or []}
                # Depots: MoneyMoney gibt ihren Wertverlauf nicht heraus -- Kontor zeichnet ihn selbst auf (Monatsende-Staende)
                st = app.store.load_shared("state.json", {}) or {}
                snaps, hist = st.get("snapshots") or {}, st.get("history") or {}
                mmk = (app.store.load_shared(MM_HISTORY_FILE, {}) or {}).get("accounts") or {}
                depots = []
                for a in (app.ledger.accounts.values() if app.ledger is not None else []):
                    if a.group or not a.portfolio or not a.path:
                        continue
                    rec = sorted(mk for mk, v in snaps.items() if a.uuid in v)
                    own = sorted(mk for mk, v in (hist.get(a.uuid) or {}).items() if v is not None)
                    aus_mm = sorted(mmk.get(a.uuid) or {})
                    known = sorted(set(rec) | set(own) | set(aus_mm))
                    depots.append({"uuid": a.uuid, "name": a.name, "path": a.path, "area": bereich.get(a.uuid, ""),
                                   "recorded_since": rec[0] if rec else None, "own": len(own), "from_moneymoney": len(aus_mm), "first_balance": known[0] if known else None,
                                   "first_booking": None})
                return self._json(200, dict(r, accounts=[dict(k, area=bereich.get(k["uuid"], "")) for k in r["accounts"]], depots=depots, gaps=st.get("gaps") or [], mm_history_src=st.get("mm_history_src"),
                                            recorded_since=min(snaps) if snaps else None,
                                            read_at=app.ledger_time.strftime("%Y-%m-%d %H:%M") if app.ledger_time else None,
                                            full_read=app.full_read_info()))
            if path == "/api/runs":
                st = app.store.load("state.json", {}) or {}
                # (what Kontor made: sorted here -- the page gets only the first of them)
                created = kontor_bookings(app.ledger, app.store.load_shared(made_file.FILE, None), "created" if q.get("sort") == "created" else "date", q.get("dir") == "asc")
                return self._json(200, {"last_run": st.get("last_run"), "history_source": list(reversed(st.get("history_source", []))),
                                        "created_at": created[:500], "created_n": len(created),
                                        # (one kept with its key alone: named by what the key says -- account, kind, a value adjustment's day)
                                        "not_book": [dict(x, **{k: v for k, v in not_booked_known(x.get("key"), app.ledger).items() if not x.get(k)})
                                                     for x in reversed(app.config.get("not_book") or [])],
                                        "local": self._may_change(s)})
            if path == "/api/log":
                n = max(1, min(2000, int(q.get("n", "300"))))
                try:
                    with open(os.path.join(app.data_dir, "kontor.log"), encoding="utf-8", errors="replace") as f:
                        lines = f.readlines()
                except FileNotFoundError:
                    lines = []
                if q.get("net") == "1":                  # only the connections to the internet -- from the whole file (at most 2 MB)
                    lines = netlog.lines(lines)
                return self._json(200, {"rows": [l.rstrip("\n") for l in lines[-n:]]})
            if path == "/api/actions":                       # what Kontor did (journal) -- with the assistant's changes for whom it may show them, without its lookups
                return self._json(200, {"entries": actions(app, app.assistant.changes(self._trusted(s)) if self._assistant_ok(s) else [])})
            if path == "/api/transactions":
                return self._json(200, self._umsaetze(q))
            if path == "/api/find":                          # the quick search: transactions and receipts for what is typed (or those opened last)
                return self._json(200, quick_find(app, str(q["q"])) if q.get("q") else quick_again(app, str(q.get("tx") or ""), str(q.get("receipts") or "")))
            if path == "/api/find/meaning":                  # ... and what fits by meaning, a moment later (the model for it on this Mac)
                return self._json(200, (quick_meant(app, q) if self._assistant_ok(s) else None) or {"off": True})
            if path == "/api/transactions/manual":           # the bookings by hand that wait for MoneyMoney
                return self._json(200, dict(app.by_hand_waiting(), local=self._may_change(s)))
            if path == "/api/transactions/balance":          # the chart above the transactions: these accounts' balance each day
                ids = [u for u in str(q.get("accounts") or "").split(",") if re.fullmatch(r"[0-9A-Za-z-]{1,64}", u)]
                return self._json(200, balance_curve(app, ids, str(q.get("from") or ""), str(q.get("to") or "")))
            if path == "/api/transaction":                   # one transaction with everything MoneyMoney gave of it (its side panel)
                got = transaction_details(app, str(q.get("id") or ""))
                return self._json(200, got) if got else self._json(404, {"error": tr("s_umsatz_weg")})
            if path == "/api/vat":                          # the VAT return of an area for each period of a year (the tax page's)
                y = str(q.get("year") or "")
                got = vat_return(app, str(q.get("entity") or ""), int(y)) if re.fullmatch(r"(19|20|21)[0-9]{2}", y) else None
                return self._json(200, got) if got else self._json(404, {"error": tr("s_ust_kein_bereich")})
            if path == "/api/tax/forms":                    # the lines of the form for letting, per object of an area and year (Steuer → Anlage V)
                y = str(q.get("year") or "")
                got = rental_forms(app, str(q.get("entity") or ""), int(y)) if re.fullmatch(r"(19|20|21)[0-9]{2}", y) else None
                return self._json(200, got) if got else self._json(404, {"error": tr("s_ust_kein_bereich")})
            if path == "/api/accounting":                   # the companies' bookkeeping files (the page Steuer)
                return self._json(200, dict(accounting_state(app), local=self._may_change(s)))
            if path == "/api/warehouse":                    # the data warehouse: settings and last fetch (at the Mac only)
                return self._json(200, warehouse_state(app)) if self._at_mac(s) else self._json(403, {"error": tr("s_nur_von_diesem_mac_aus"), "mac_only": True})
            if path == "/api/accounting/file":              # one of them: what it says, what of it is still open
                try:
                    got = accounting.view(app.books.of(str(q.get("id") or "")), app.books.read(str(q.get("id") or "")))
                except accounting.Refused as e:
                    return self._json(404, {"error": str(e)})
                return self._json(200, got)
            if path == "/api/accounting/statement":         # a company's balance sheet and income statement of a month, out of its trial balance
                got = accounting_statement(app, str(q.get("area") or ""), str(q.get("to") or ""))
                return self._json(200, got) if got else self._json(404, {"error": tr("s_bu_gesellschaft")})
            if path == "/api/accounting/figures":           # a company's key figures: for the business year so far, a month or twelve months
                got = accounting_figures(app, str(q.get("area") or ""), str(q.get("to") or ""), str(q.get("span") or ""))
                return self._json(200, got) if got else self._json(404, {"error": tr("s_bu_gesellschaft")})
            if path == "/api/accounting/beside":            # what a company's books say beside its accounts, for Bilanz and Übersicht
                got = accounting_beside(app, str(q.get("area") or ""), str(q.get("to") or ""))
                return self._json(200, got) if got else self._json(404, {"error": tr("s_bu_gesellschaft")})
            if path == "/api/accounting/original":          # ... and the file as it came
                try:
                    e, data = app.books.of(str(q.get("id") or "")), app.books.original(str(q.get("id") or ""))
                except accounting.Refused as err:
                    return self._json(404, {"error": str(err)})
                if data is None:
                    return self._json(404, {"error": tr("s_bu_original_fehlt")})
                return self._raw(200, data, "application/octet-stream", {"Content-Disposition": _disposition("attachment", e["name"])})
            if path == "/api/tax/distribution":             # what a partnership can pay its partners for their tax of a year (Steuer → Ausschüttung)
                y = str(q.get("year") or "")
                got = distribution(app, str(q.get("entity") or ""), int(y)) if re.fullmatch(r"(19|20|21)[0-9]{2}", y) else None
                return self._json(200, got) if got else self._json(404, {"error": tr("s_ust_kein_bereich")})
            if path == "/api/tax/package":                  # what a package for the tax advisor of an area and year can hold (Steuer → Steuerberater)
                y = str(q.get("year") or "")
                got = tax_package(app, str(q.get("entity") or ""), int(y)) if re.fullmatch(r"(19|20|21)[0-9]{2}", y) else None
                return self._json(200, got) if got else self._json(404, {"error": tr("s_steuerpaket_kein_bereich")})
            if path == "/api/reminders":                    # what Kontor points out by itself under "Offen": deadlines (reminders.py)
                return self._json(200, reminders_of(app, self._loopback()))
            if path == "/api/safety":                       # the state of safety alone (Einstellungen → Zugang: wrong sign-ins)
                return self._json(200, {"safety": safety_of(app, self._loopback())})
            if path == "/api/deadlines":                    # Fristen & Termine: the dates of the next twelve months (deadlines.py)
                return self._json(200, deadlines_of(app))
            if path == "/api/vat/rates":                    # the categories of these areas with their VAT (Konten & Regeln → Steuer)
                return self._json(200, {"rates": vat_rates(app, [a for a in str(q.get("areas") or "").split(",") if a][:50])})
            if path == "/api/receipts":
                bl = Belege(app.store, app.config)
                hints, waiting = bl.hints(), len(bl.to_read(text=app.reads_text()))
                app.read_receipts_later()                    # (what their text proposes: read in the background, there the next time)
                for h in hints.values():
                    if h.get("einvoice"):
                        h["einvoice"] = einvoice_read.told(h["einvoice"])
                return self._json(200, {"entry_list": [dict(e, **({"status": file_status(bl.full_path(e))} if e.get("external") else {}),
                                                            **({"hint": hints[e["id"]]} if e.get("id") in hints else {})) for e in reversed(bl.entries())],
                                        "missing": bl.check(), "folder": "" if app.DEMO else bl.folder, "files": bl.listing() if q.get("files") == "1" else [],
                                        "reading": waiting})
            if path == "/api/receipts/auto":                 # the rule that links electronic invoices by itself (Einstellungen → Belege)
                return self._json(200, dict(app.receipts_auto(), local=self._may_change(s)))
            if path == "/api/receipts/invoice":              # the electronic invoice in a receipt, read anew from its file, to look at
                bl = Belege(app.store, app.config)
                e = next((x for x in bl.entries() if x["id"] == q.get("id")), None)
                full = bl.servable(e) if e else None
                if not full:
                    return self._json(404, {"error": tr("s_datei_fehlt_oder_nicht_geladen") % e["path"] if e else tr("s_beleg_nicht_im_index")})
                try:
                    return self._json(200, dict(app.receipt_invoice(full), id=e["id"], file=os.path.basename(full)))
                except (einvoice_read.Unreadable, receipt_text.TextUnavailable) as x:
                    return self._json(400, {"error": str(x)})
            if path == "/api/receipts/file":
                bl = Belege(app.store, app.config)
                e = next((x for x in bl.entries() if x["id"] == q.get("id")), None)
                if e is None:
                    return self._json(404, {"error": tr("s_beleg_nicht_im_index")})
                full = bl.servable(e)
                if not full:
                    return self._json(404, {"error": tr("s_datei_fehlt_oder_nicht_geladen") % e["path"]})
                with open(full, "rb") as f:
                    data = f.read()
                ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
                disp = "inline" if ctype == "application/pdf" or (ctype.startswith("image/") and "svg" not in ctype) else "attachment"
                return self._raw(200, data, ctype, {"Content-Disposition": _disposition(disp, os.path.basename(full))})
            if path in ("/api/properties/file", "/api/investments/file"):
                # a file linked at the Mac to an investment (a property, another one), to look at -- also from an added iPhone;
                # only what doc_links allows, checked anew each time (never in the demo: DEMO_NEVER)
                key = "real_estate" if path.startswith("/api/properties/") else "investments"
                im = next((x for x in app.config.get(key) or [] if isinstance(x, dict) and str(x.get("id")) == q.get("id")), None)
                d = next((x for x in (im or {}).get("documents") or [] if isinstance(x, dict) and str(x.get("id")) == q.get("doc")), None)
                if d is None or not isinstance(d.get("path"), str):
                    return self._json(404, {"error": tr("s_dokument_nicht_gefunden")})
                full, change = doc_links.locate(d, app.store.data_dir, search=False)       # (moved or renamed: found again, see doc_links)
                if full is None and app.docs_search_due(key, im, d):        # (Spotlight: not again soon after it found nothing)
                    full, change = doc_links.locate(d, app.store.data_dir)
                    app.docs_search_due(key, im, d, found=full is not None)
                data = doc_links.read(full) if full else None     # (gone, grown, a link meanwhile, no right to it: None, nothing logged)
                if data is None:
                    return self._json(404, {"error": tr("s_dokument_nicht_freigegeben")})
                if d.get("sha") != doc_links.digest(data):
                    change["sha"] = doc_links.digest(data)
                self._docs_found(key, im, {str(d["id"]): change})
                ctype, disp = doc_links.content_type(full)
                return self._raw(200, data, ctype, {"Content-Disposition": _disposition(disp, os.path.basename(full))})
            if path == "/api/properties/depreciation":
                # a property's register: its assets, AfA per year, its bookings with their kind and split, hints (depreciation.py)
                if not any(isinstance(x, dict) and str(x.get("id")) == q.get("id") for x in app.config.get("real_estate") or []):
                    return self._json(404, {"error": tr("s_immobilie_nicht_gefunden")})
                return self._json(200, {"register": property_register(app, q.get("id") or "")})
            if path == "/api/properties/charges":
                # a property's service charge statement of a period: costs, keys, each lease's share, advances, balance (service_charges.py)
                st = property_charges(app, q.get("id") or "", q.get("period") or None)
                if st is None:
                    return self._json(404, {"error": tr("s_immobilie_nicht_gefunden")})
                return self._json(200, {"charges": st})
            if path == "/api/properties/charges.pdf":
                # how a lease's statement would look -- marked as a preview, no number given, nothing written
                try:
                    im, lz, area, comp, st, row = app.statement_parts(q.get("id") or "", q.get("lease") or "", q.get("period") or "")
                    pdf = letters.charges_statement(comp, lz, im, st, row, letters.PREVIEW_SC, date.today(), *app.letter_look(comp),
                                                    app.statement_before(q.get("id") or "", q.get("lease") or "", q.get("period") or ""))
                except LookupError:
                    return self._json(404, {"error": tr("mv_nicht_gefunden")})
                except (ValueError, TypeError) as e:
                    return self._json(400, {"error": tr(str(e)) if str(e).startswith("sc_err") else lease_error(e)})
                return self._raw(200, pdf, "application/pdf", {"Content-Disposition": _disposition("inline", "Vorschau Nebenkostenabrechnung.pdf")})
            if path == "/api/properties/invoices":
                # the Dauermietrechnungen of a property's leases, and from when a new one is due (letters.py)
                if not any(isinstance(x, dict) and str(x.get("id")) == q.get("id") for x in app.config.get("real_estate") or []):
                    return self._json(404, {"error": tr("s_immobilie_nicht_gefunden")})
                return self._json(200, {"leases": app.letter_state(q.get("id") or "")})
            if path == "/api/properties/invoice.pdf":
                # how it would look -- marked as a preview, no number given, nothing written
                try:
                    im, lz, area, comp = app.letter_parts(q.get("id") or "", q.get("lease") or "")
                    issued = [x for x in app.letters_issued() if x.get("lease") == lz["id"] and x.get("property") == q.get("id") and x.get("kind") == "rent_invoice"]
                    last = issued[-1] if issued else None
                    if letters.missing(comp):
                        raise ValueError("company")
                    month = q.get("month") or ""
                    why = (q.get("reason") or (letters.reason(lz, month) if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month) else "")) if last else ""
                    pdf = letters.rent_invoice(comp, lz, im, month, letters.PREVIEW, date.today(),
                                               {"number": last.get("number"), "date": last.get("date"), "reason": why} if last else None,
                                               *app.letter_look(comp))
                except LookupError:
                    return self._json(404, {"error": tr("mv_nicht_gefunden")})
                except (ValueError, TypeError) as e:
                    return self._json(400, {"error": lease_error(e)})
                return self._raw(200, pdf, "application/pdf", {"Content-Disposition": _disposition("inline", "Vorschau.pdf")})
            if path == "/api/properties/index_letter.pdf":
                # the declaration of a rent set by the index as it would look -- marked as a preview, nothing written
                try:
                    pdf = app.letter_index_pdf(q.get("id") or "", q.get("lease") or "", q.get("month") or "", date.today(), True)[0]
                except LookupError:
                    return self._json(404, {"error": tr("mv_nicht_gefunden")})
                except (ValueError, TypeError) as e:
                    return self._json(400, {"error": lease_error(e)})
                return self._raw(200, pdf, "application/pdf", {"Content-Disposition": _disposition("inline", "Vorschau.pdf")})
            if path == "/api/properties/reminder.pdf":
                # the reminder of rent in arrears as it would look -- marked as a preview, nothing written
                try:
                    pdf = app.letter_reminder_pdf(q.get("id") or "", q.get("lease") or "", date.today(), reminder_ask(q), True)[0]
                except LookupError:
                    return self._json(404, {"error": tr("mv_nicht_gefunden")})
                except (ValueError, TypeError) as e:
                    return self._json(400, {"error": lease_error(e)})
                return self._raw(200, pdf, "application/pdf", {"Content-Disposition": _disposition("inline", "Vorschau.pdf")})
            if path == "/api/area_reports":
                # which periods each area can be reported on, and the reports made (area_report.py)
                return self._json(200, {"periods": app.area_report_periods(), "made": app.area_reports_made()})
            if path == "/api/area_report.pdf":
                # the reports of the areas chosen, to look at -- nothing written or kept
                try:
                    pdf = app.area_report_pdf([x for x in (q.get("areas") or "").split(",") if x], q.get("period") or "",
                                              [x for x in (q.get("sections") or "").split(",") if x], date.today())
                except LookupError:
                    return self._json(404, {"error": tr("s_bereich_nicht_gefunden")})
                except ValueError as e:
                    return self._json(400, {"error": area_report_error(e)})
                return self._raw(200, pdf, "application/pdf", {"Content-Disposition": _disposition("inline", "Vorschau.pdf")})
            if path == "/api/area_report/file":
                # a report made, to look at: named by its content, only one of the register, only what doc_links allows (never in the demo)
                got = next((r for x in app.letters_issued() if q.get("sha") and x.get("sha") == q["sha"] for r in [app.area_report_file(x)] if r), None)
                if got is None:
                    return self._json(404, {"error": tr("br_err_file")})
                return self._raw(200, got[1], "application/pdf", {"Content-Disposition": _disposition("inline", got[0])})
            if path == "/api/letterhead/sample.pdf":
                # how the area's letters look: a letter of made-up content in its letterhead (as it holds so far) -- nothing kept
                area = next((b for b in app.config.get("areas") or [] if isinstance(b, dict) and str(b.get("id")) == q.get("area")), None)
                if area is None:
                    return self._json(404, {"error": tr("s_bereich_nicht_gefunden")})
                comp = app.letter_company(area)
                comp["name"] = comp["name"] or str(area.get("name") or "")
                pdf = letters.sample(comp, date.today(), *app.letter_look(comp))
                return self._raw(200, pdf, "application/pdf", {"Content-Disposition": _disposition("inline", "Muster.pdf")})
            if path in ("/api/properties/documents", "/api/investments/documents"):
                # an investment's linked documents as they are now: each file looked for (found again where it was moved or
                # renamed -- its new path kept), "found" false where it is nowhere Kontor hands it out of
                key = "real_estate" if path.startswith("/api/properties/") else "investments"
                im = next((x for x in app.config.get(key) or [] if isinstance(x, dict) and str(x.get("id")) == q.get("id")), None)
                if im is None:
                    return self._json(404, {"error": tr("s_investition_nicht_gefunden")})
                docs = [x for x in im.get("documents") or [] if isinstance(x, dict) and isinstance(x.get("path"), str)]
                def look(x: dict):
                    found = doc_links.locate(x, app.store.data_dir, search=False)
                    if found[0] is None and app.docs_search_due(key, im, x):
                        found = doc_links.locate(x, app.store.data_dir)
                        app.docs_search_due(key, im, x, found=found[0] is not None)
                    return found
                looked = {str(x.get("id")): look(x) for x in docs}
                self._docs_found(key, im, {k: v[1] for k, v in looked.items()})
                im = next((x for x in app.config.get(key) or [] if isinstance(x, dict) and str(x.get("id")) == q.get("id")), None) or im
                return self._json(200, {"documents": [dict(x, found=looked.get(str(x.get("id")), (None,))[0] is not None)
                                                      for x in im.get("documents") or [] if isinstance(x, dict)]})
            if path == "/api/export/property.xlsx":
                im = next((x for x in app.config.get("real_estate") or [] if str(x.get("id")) == q.get("id")), None)
                if not im:
                    return self._json(404, {"error": tr("s_immobilie_nicht_gefunden")})
                file = {"Content-Disposition": _disposition("attachment", "Kontor-%s-%s-%s.xlsx" % (tr("xf_property"), str(im.get("name") or tr("x_objekt")).replace('"', "").replace("/", "-"), date.today().isoformat()))}
                if q.get("table") == "account":                  # its account by year (tab Rechnung) -- also without a calculation
                    acc = next((x.get("account") for x in app.dataset().get("real_estate") or [] if str(x.get("id")) == str(im.get("id"))), None)
                    if not acc:
                        return self._json(404, {"error": tr("iy_fehlt")})
                    return self._raw(200, workbook(property_years.sheets(acc)), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", file)
                kalks = im.get("calcs") or []
                k = next((x for x in kalks if str(x.get("id")) == q.get("calculation")), None) or next((x for x in kalks if x.get("active")), kalks[0] if kalks else None)
                if not k:
                    return self._json(404, {"error": tr("s_keine_kalkulation")})
                res = realestate.berechne(property_inputs(app.config, im, k.get("inputs") or {}), date.today())
                return self._raw(200, workbook(realestate.sheets(res)), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", file)
            if path == "/api/export/deadlines.ics":
                data = deadlines_file(app, q.get("area") or "", q.get("names") == "1")
                if data is None:
                    return self._json(404, {"error": tr("ics_leer")})
                return self._raw(200, data, "text/calendar; charset=utf-8", {"Content-Disposition": _disposition("attachment", "Kontor-%s-%s.ics" % (tr("ics_datei"), date.today().isoformat()))})
            if path.startswith("/api/export/"):
                was = path[len("/api/export/"):].replace(".xlsx", "")
                view = {"open": set((q.get("open") or "").split(",")) - {""}, "dep": set((q.get("dep") or "").split(",")) - {""}, "all": q.get("all") == "1",
                        "mrg": set((q.get("mrg") or "").split(",")) - {""}, "real": q.get("real") == "1"}
                data = workbook(export_sheets(app, was, q.get("area"), "years" if q.get("mode") == "years" else "months", view, q if was == "transactions" else None))
                return self._raw(200, data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                 {"Content-Disposition": _disposition("attachment", "Kontor-%s-%s.xlsx" % (tr(EXPORT_FILE_KEYS[was]) if was in EXPORT_FILE_KEYS else was, date.today().isoformat()))})
            if path == "/api/package/export":
                name = (q.get("name") or "Kontor-Einstellungen").replace('"', "")
                # zum Weitergeben an eine andere MoneyMoney-Installation: Konten ueber Namen/Pfade, ohne Planung und Daten
                pkg = export_package(app.config, name, strip_uuids=True, ledger=app.ledger)
                return self._raw(200, json.dumps(no_nan(pkg), ensure_ascii=False, indent=2).encode("utf-8"), "application/json; charset=utf-8",
                                 {"Content-Disposition": _disposition("attachment", "%s.kontor.json" % name)})
            if path == "/api/assistant/status":
                if not self._assistant_ok(s):
                    return self._json(200, {"settings": {"enabled": False}, "local": False, "remote_off": True})
                return self._json(200, app.assistant.status(self._is_local(s)))
            if path == "/api/assistant/example":                  # the demo without a model: a prepared question, answered from its made-up data (only there)
                if not app.DEMO or not self._assistant_ok(s):
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                r = app.assistant.example(q.get("id"))
                return self._json(200, r) if r else self._json(404, {"error": tr("s_ki_frage_fehlt")})
            if path == "/api/assistant/load":                     # what the models take of this Mac right now (the chart under Settings -> Assistant, while it is on screen): only at the Mac
                if not self._is_local(s) or not self._assistant_ok(s):
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                return self._json(200, app.assistant.load())
            if path in ("/api/assistant/chats", "/api/assistant/chat"):        # saved conversations: where one may ask, one may read them again
                if not self._assistant_ok(s):
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                if path == "/api/assistant/chats":
                    return self._json(200, {"chats": app.assistant.chats(), "save": assistant_mod.settings(app.config)["save_chats"]})
                got = app.assistant.chat(str(q.get("id") or ""))
                return self._json(200, got) if got else self._json(404, {"error": tr("s_ki_verlauf_weg")})
            if path == "/api/assistant/changes":                  # the log of what the assistant changed (after the user's click)
                if not self._assistant_ok(s):
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                return self._json(200, {"changes": app.assistant.changes(self._trusted(s))})
            if path == "/api/assistant/memory":                   # what the assistant was told to remember: the list, at the Mac or on an added iPhone (with its right "remote")
                if not self._trusted(s) or not self._assistant_ok(s):
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                return self._json(200, app.assistant.memory_list(q))
            if path == "/api/assistant/memory/export":            # ... and all of it as one file in an open format, to read and to carry elsewhere: only at the Mac
                if not self._at_mac(s):
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                out = app.assistant.memory_export(version())
                return self._raw(200, out["text"].encode("utf-8"), "text/markdown; charset=utf-8", {"Content-Disposition": 'attachment; filename="%s"' % out["name"]})
            if path == "/api/assistant/invoice":                  # an electronic invoice (.xml) given in the chat, laid out to read (assistant.invoice_shown)
                if not self._assistant_ok(s):
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                try:
                    r = app.assistant.invoice_shown(q.get("id"), q.get("conversation"))
                except einvoice_read.Unreadable as x:
                    return self._json(400, {"error": str(x)})
                return self._json(200, r) if r else self._json(404, {"error": tr("s_ki_datei_weg")})
            if path == "/api/assistant/file":                     # a file given in the chat, opened again from its name: from memory, only in its conversation (assistant.file_shown)
                if not self._assistant_ok(s):
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                if not assistant_mod.settings(app.config)["enabled"]:         # (opened in a window of its own: a line to read there, not JSON)
                    return self._raw(403, tr("s_ki_aus").encode("utf-8"), "text/plain; charset=utf-8")
                f = app.assistant.file_shown(q.get("id"), q.get("conversation"))
                if f is None:
                    return self._raw(404, tr("s_ki_datei_weg").encode("utf-8"), "text/plain; charset=utf-8")
                return self._raw(200, f["data"], f["type"], {"Content-Disposition": _disposition("inline" if f["inline"] else "attachment", f["name"])})
            if path == "/api/assistant/poll":
                if not self._assistant_ok(s):
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                return self._json(200, app.assistant.poll(str(q.get("job") or ""), int(q.get("after") or 0) if str(q.get("after") or "0").isdigit() else 0))
            if path == "/api/help":
                # help = docs/help.de.md or docs/help.en.md (the same file as on GitHub)
                fn = "help.en.md" if (q.get("lang") or (app.config.get("ui") or {}).get("language")) == "en" else "help.de.md"
                try:
                    with open(os.path.join(HERE, "docs", fn), encoding="utf-8") as f:
                        text = f.read()
                except OSError:
                    return self._json(200, {"text": "", "images": {}})
                return self._json(200, {"text": text, "images": help_image_sizes(text)})
            if path == "/api/remote/acl":                         # what Tailscale lets in, Tailnet Lock, Funnel/serve -- read only, one look at a time
                if not self._trusted(s):
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                return self._json(200, app.remote_acl(fresh=q.get("fresh") == "1"))
            if path == "/api/devices":                            # the iPhones added (their passkeys), the link to add one -- only at the Mac
                if not self._at_mac(s) or app.devices is None:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                app.adopt_device_rights()                        # (not done at the sign-in: before any tick is shown)
                site = app.passkey_site()
                return self._json(200, {"devices": [{"id": d["id"], "name": d["name"], "added": d.get("added"), "used": d.get("used"),
                                                     "changes": d.get("changes") is True, "current": bool(site) and d.get("rp") == site[0]}
                                                    for d in app.devices.all()],
                                        "pairing": self._pairing(), "passkeys": site is not None, "passkey_only": app.devices.passkey_only(),
                                        "per_device": app.remote_changes(), "damaged": app.devices.damaged()})
            if path == "/api/remote":
                if q.get("fresh"):
                    app.tailscale(fresh=True)
                return self._json(200, dict(app.remote_info(), local=self._is_local(s)))
            if path == "/api/timemachine":
                return self._json(200, {"status": timemachine_status(app.data_dir)})
            if path == "/api/diagnostics":
                txt = diagnose(app.store, app.data_dir, app.config, app.status(self._loopback()), mask_names=q.get("names") != "1")
                return self._raw(200, txt.encode("utf-8"), "text/plain; charset=utf-8",
                                 {"Content-Disposition": 'attachment; filename="Kontor-Diagnose-%s.txt"' % date.today().isoformat()})
            if path == "/api/setup/steps":
                return self._json(200, {"steps": app.setup_steps()})
            if path == "/api/check/status":
                return self._json(200, dict(getattr(app, "read_state", {"running": False}), now=time.time()))
            if path == "/api/update/status":
                return self._json(200, {"info": app.update_info, "verified": app.update_checked, "version": version(), "date": updates.installed_date(),
                                        "history": changelog.history(), "python": app.python.status(), "components": app.components(),
                                        "hardened": app.hardened()})
            if path == "/api/python":                    # while it is loaded and tried: how far it is
                return self._json(200, {"python": app.python.status(), "instance": app.instance})
            if path == "/api/history":
                return self._json(200, self._historie(q.get("account") or "", q.get("source") if q.get("source") in ("transactions", "balances") else None))
            if path == "/api/securities/lookup":
                return self._json(200, dict(app.securities_unnamed(), local=self._may_change(s)))
            if path == "/api/history/mm-status":
                return self._json(200, dict(app.mmh, local=self._is_local(s)))
            if path == "/api/categories/positions":
                if app.ledger is None:
                    return self._json(200, {"categories": [], "positions": [], "hint": tr("s_noch_kein_lauf_moneymoney_lesen")})
                got = app.keep("positions", lambda: positions_overview(app.ledger, app.config, app.categories_raw, date.today()))
                return self._json(200, dict(got, new=[c["id"] for c in app.categories_new()]))
            if path == "/api/categories/written":
                return self._json(200, dict(app.categories_written(q.get("rule") or ""), local=self._may_change(s)))
            if path == "/api/categories/outcome":
                ids = id_list([x for x in str(q.get("ids") or "").split(",") if x])
                if not ids or len(ids) > 2000:
                    return self._json(400, {"error": tr("s_keine_umsaetze_angegeben" if not ids else "s_hoechstens_2000")})
                return self._json(200, app.category_outcome(ids, int(q["wait"]) if re.fullmatch(r"[0-9]{1,2}", str(q.get("wait") or "")) else 0))
            if path == "/api/categories/conflicts":
                return self._json(200, dict(app.categories_conflicts(), local=self._may_change(s)))
            if path == "/api/categories/unassigned":
                if app.ledger is None:
                    return self._json(200, {"open": 0, "groups": [], "groups_total": 0, "hint": tr("s_noch_kein_lauf_moneymoney_lesen")})
                kat = categorize.load(app.store)
                areas = bereiche_for(app.ledger, app.config)
                ask = dict(minimum=categorize.amount_bound(q.get("min")), limit=max(1, min(5000, int(q.get("limit") or 300))), level=q.get("level") or None,
                           maximum=categorize.amount_bound(q.get("max")), direction=q.get("direction") if q.get("direction") in ("in", "out") else "")
                if not q.get("year") and not q.get("area"):
                    app._kz_query = ask                   # the page's filters: worked out ahead with them after the next change
                res = open_category_items(app, int(q["year"]) if q.get("year") else None, q.get("area") or None, **ask)
                res["skipped"] = sorted(assign_skipped(app.config, areas))
                res["period_chosen"] = app.config.get("assign_from") is not None         # else the running year (not chosen yet)
                if getattr(app.ledger, "_paired", None) is None:
                    app.request_rebuild("assigning")              # which bookings are transfers comes with the report (page reloads then)
                res["transfer"] = transfer_category(app)[0]       # your category for transfers in MoneyMoney (a contribution or withdrawal between two areas)
                res["waiting"] = sum(1 for z in kat["assignment"].values() if categorize.waiting(z))      # written at the next sync
                # waiting ones a sync dropped instead (named; shown here, then let go -- not by a device that only looks)
                res["dropped"] = app.dropped_notes(seen=self._may_change(s))
                res["written"] = len((app.store.load_shared("state.json", {}) or {}).get(mm_categories.LOG_KEY) or {})      # entered by Kontor (to take back)
                res["conflicts"] = len(categorize.open_conflicts(kat, app.ledger))      # yours waited, MoneyMoney got another meanwhile (the tab Konflikte)
                res["rule_proposals"] = len(app.rule_proposals(kat))
                res["doubts"] = category_doubts(app)["groups_total"] + len(payments_unusual(app))       # the tab Auffällig: categories that make no sense to Kontor, payments that stand out
                res["local"] = self._may_change(s)
                return self._json(200, res)
            if path == "/api/categories/doubts":
                if app.ledger is None:
                    return self._json(200, {"groups": [], "groups_total": 0, "count": 0, "payments": []})
                return self._json(200, dict(category_doubts(app), payments=payments_unusual(app), local=self._may_change(s)))
            if path == "/api/categories/proposals":
                return self._json(200, dict(app.rules_view(), local=self._may_change(s)))
            if path == "/api/properties/template":
                return self._json(200, {"inputs": realestate.normalize({"name": tr("neues_objekt"), "transfer_date": date.today().replace(day=1).isoformat()})})
            return self._json(404, {"error": "unknown"})

        def _historie_einlesen(self, s: dict):
            """Kontostaende aus MoneyMoney: hochgeladene (verschluesselte) Datenbank nur in den Arbeitsspeicher lesen und im
            Hintergrund verarbeiten (Passwortfenster des Helfers); der Fortschritt kommt ueber /api/history/mm-status."""
            n = int(self.headers.get("Content-Length") or 0)

            def ablehnen(code: int, text: str, feld: str = "text"):
                # Rest der Datei verwerfen, damit der Browser die Antwort sicher erhaelt
                self.close_connection = True
                left, tmp = max(0, n), bytearray(1 << 20)
                while left > 0:
                    k = self.rfile.readinto(memoryview(tmp)[:min(left, len(tmp))])
                    if not k:
                        break
                    left -= k
                mm_history._wipe(tmp)
                return self._json(code, {"ok": False, feld: text})
            if not self._is_local(s):
                return ablehnen(403, tr("s_nur_direkt_am_mac_moeglich"), "error")
            if mm_history.AKTIV.is_set() or app.mmh.get("running"):
                return ablehnen(409, tr("s_laeuft_bereits_bitte_das_passwortfenst"), "error")
            if is_running():
                return ablehnen(200, tr("s_bitte_moneymoney_zuerst_beenden_q"))
            if app.ledger is None:
                return ablehnen(200, tr("s_erst_die_konten_aus_moneymoney"))
            try:
                buf = mm_history.receive(self.rfile, n)
            except mm_history.HistorieError as e:
                self.close_connection = True
                return self._json(200, {"ok": False, "text": str(e)})
            app.mmh = {"running": True, "step": "received", "result": None}
            threading.Thread(target=app.historie_einlesen, args=(buf,), name="kontor-mm-history", daemon=True).start()
            del buf
            return self._json(200, {"ok": True, "running": True})

        def _historie(self, uuid: str, quelle: Optional[str] = None) -> dict:
            return account_history(app, uuid, quelle)

        def _umsaetze(self, q: dict) -> dict:
            if q.get("select") == "1":                   # every match chosen (the heading's checkbox): ids, amounts and dates only
                hits = filter_transactions(app, q)[0]
                return {"selection": [[t["id"], t["amount"], t.get("currency") or "", t["date"]] for t in hits], "hits": len(hits)}
            # the rows offset .. offset + limit of the matches. The transactions page asks for a list (list: "new", or the token
            # of one): a long one comes in parts as it is scrolled -- of the list named (TxLists) while it is still that of these
            # bookings and this filter, else of the matches as they are now, kept as a list of its own (its token in the answer:
            # the page sees another one -- the bookings changed, it asks anew). Without: the matches now, nothing kept.
            num = lambda k, d, top: max(0, min(top, int(q[k]) if re.fullmatch(r"[0-9]{1,15}", str(q.get(k) or "")) else d))
            key = tx_list_key(q)
            lst = app.tx_lists.get(str(q.get("list") or ""), key, app.umsatzliste()) if q.get("list") else None
            if lst is None:
                hits, counts, ums = filter_transactions(app, q)
                # one account, in the order of time: its balance after each booking (none beside a pending one)
                run = running_balances(app, str(q.get("account") or "")) \
                    if q.get("account") and SORTS.get(str(q.get("sort") or "date"), SORTS["date"]) is SORTS["date"] else None
                other: Dict[str, float] = {}             # amounts in another currency: never in the sum in euros (Kontor does not convert)
                euros = [t["amount"] for t in hits if not t.get("currency")]
                foreign = [t for t in hits if t.get("currency")] if len(euros) < len(hits) else []
                for t in foreign:
                    other[t["currency"]] = round(other.get(t["currency"], 0.0) + t["amount"], 2)
                bal = [dict(currency=t.get("currency"), balance_after=run.get(t["id"])) for t in hits] if run is not None else []
                accs, area = (filter_accounts(app, str(q["account"])) if q.get("account") else None), q.get("entity")
                lst = {"key": key, "ums": ums, "hits": hits, "run": run, "meta": {
                    "hits": len(hits), "sum": round(sum(euros), 2), "sum_other": other, "hits_other": len(foreign), "total": len(ums),
                    "years": app.tx_lists.once(ums, "years", lambda: sorted({d[:4] for d in {t["date"] for t in ums}}, reverse=True)),
                    "balance_column": run is not None, "widest": {"balance_after": tx_widest(bal, "balance_after"),
                                                                  "amount": tx_widest([{"amount": end(euros)} for end in (min, max) if euros] + foreign, "amount")},
                    # ... and of all bookings of the area and account, not only the matches: the columns stand still while a search is typed
                    "usual": app.tx_lists.once(ums, ("usual", frozenset(accs) if accs is not None else None, area), lambda: tx_usual(
                        [t for t in ums if (accs is None or t["account"] in accs) and (not area or t["entity"] == area)]))}}
                if q.get("list"):
                    lst["meta"]["list"] = app.tx_lists.put(lst)
            else:
                counts = Belege(app.store, app.config).counts()
            hits, run = lst["hits"], lst["run"]
            offset, limit = num("offset", 0, len(hits)), max(1, num("limit", 500, 100000))
            out = [dict(t, receipts=counts.get(t["id"], 0), **({"balance_after": run.get(t["id"])} if run is not None else {}))
                   for t in hits[offset:offset + limit]]
            more = [c for c in str(q.get("extra") or "").split(",") if c in EXTRA_COLUMNS]
            if more and out and app.ledger is not None:       # columns chosen beyond the list's own: what MoneyMoney has of the rows sent
                need = {r["id"] for r in out if r["id"] > 0}       # (a booking Kontor plans: not MoneyMoney's -- as its details)
                txs = {x.id: x for x in app.ledger.txs if x.id in need}
                for r in out:
                    r.update(extra_columns(txs.get(r["id"]), more))
            return dict(lst["meta"], transactions=out, offset=offset)

        # -- POST/PUT ------------------------------------------------------
        def do_POST(self):
            self._mutating()

        def do_PUT(self):
            self._mutating()

        def _mutating(self):
            if self._handed_over():
                return
            u = urlparse(self.path)
            self._raw_body = b""
            if self._proxied():
                return self._refuse_proxied()
            if self._ambiguous():
                return self._refuse_unread(400, tr("s_ungueltige_anfrage"))
            if not u.path.startswith("/api/") or not self.path.startswith("/") or not self._origin_ok() or not self._host_ok():
                return self._refuse_unread(403, "rejected")
            if self._loopback() and (u.path in SIGN_IN or u.path in MAC_ONLY):
                # "tailscale serve"/Funnel passes Kontor's port on: from this Mac's address may come anyone -- no sign-in (nor
                # Touch ID), nothing that stays at the Mac, until it is switched off; not looked yet since the start: a sign-in
                # waits a moment for the first look, then goes (App.exposure_block)
                why = app.exposure_block(EXPOSURE_WAIT if u.path in SIGN_IN else 0.0)
                if why:
                    return self._refuse_exposed(why, u.path)
            before = u.path in SIGN_IN                   # the ways in: a password, a passkey, nothing large
            if app.DEMO and not demo_allowed("POST", u.path):     # (the ways in too: the demo knows no password)
                return self._refuse_unread(403, tr("s_demo_nicht_moeglich"))
            if not before and self._session() is None:          # not signed in: nothing is read (a small body only, so the answer arrives)
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    n = -1
                if 0 < n <= 65536:
                    self.rfile.read(n)
                return self._json(401, {"error": tr("s_nicht_angemeldet")})
            try:
                body = {} if u.path == "/api/history/mm-import" else self._body(
                    65536 if before else MAX_UPLOAD if u.path == "/api/receipts/upload" else MAX_SPEECH if u.path in ("/api/assistant/transcribe", "/api/assistant/attach", "/api/accounting/upload", "/api/vat/form")
                    else MAX_RESTORE if u.path in ("/api/backup/restore", "/api/assistant/memory/import") else MAX_BODY)
            except (ValueError, json.JSONDecodeError) as e:
                return self._json(400, {"error": tr("s_ungueltige_anfrage_s") % e})
            remote = self._remote()
            if app.DEMO and not demo_allowed("POST", u.path, body):
                return self._json(403, {"error": tr("s_demo_nicht_moeglich")})

            if u.path == "/api/setup":
                err = auth.password_ok(str(body.get("password", "")))
                if self._loopback() and not err and not SETUP_LOCK.acquire(blocking=False):
                    return self._json(409, {"error": tr("s_einrichtung_laeuft")})        # a second click while the first sets it up: that one answers
                try:
                    if app.password_set() or not self._loopback():
                        return self._json(403, {"error": tr("s_einrichtung_nur_einmal_und_nur")})
                    if err:
                        return self._json(400, {"error": err})
                    try:
                        app.first_password(str(body["password"]))
                    except StoreError as e:
                        return self._json(409, {"error": str(e)})
                finally:
                    if self._loopback() and not err:
                        SETUP_LOCK.release()
                if isinstance(body.get("touchid"), bool) or body.get("language") in i18n.LANGS:
                    with RULES_LOCK:
                        cfg = copy.deepcopy(app.config)
                        if isinstance(body.get("touchid"), bool):
                            cfg.setdefault("ui", {})["touchid"] = body["touchid"]
                        if body.get("language") in i18n.LANGS:
                            cfg.setdefault("ui", {})["language"] = body["language"]
                        app.save_config(cfg)
                if app.exposure_block():                 # (looked at again right before the session at this Mac's address)
                    return self._refuse_exposed(app.exposure_block() or "exposed", "setup", read=False)
                s = app.sessions.create(remote, "password")
                log.info("Password set, setup started")
                return self._json(200, {"ok": True, "csrf": s["csrf"]}, self._set_cookie(s["token"]))
            if body.get("demo") is True and u.path in ("/api/login", "/api/touchid", "/api/passkey/login") and app.sessions.get(self._cookie(), touch=False) is not None:
                return self._json(409, {"error": tr("s_demo_angemeldet"), "signed_in": True})      # the demo not over a session of yours here (another window signed in meanwhile)
            if u.path == "/api/login":
                wait = app.sessions.locked(remote)
                if wait:
                    return self._json(429, {"error": tr("s_zu_viele_fehlversuche") % wait})
                if not app.password_set():
                    return self._json(403, {"error": tr("s_noch_kein_passwort_festgelegt_einricht")})
                # from another device "only with Face ID of added devices": the password no longer signs in there while the data
                # are open -- after a restart it opens them once, and Face ID follows (never a session from the password alone);
                # the same while the access runs without a certificate (no Face ID there: nothing signs in from elsewhere then)
                passkey_only = lambda: not self._loopback() and app.passkey_only()
                if app.store.is_open and passkey_only():
                    return self._json(403, {"error": tr("s_pk_nur_faceid"), "passkey_only": True})
                try:
                    ok = app.sessions.check_password(remote, str(body.get("password", "")), app.sign_in)
                except StoreError as e:                  # the key file does not read, or its key does not open the data
                    log.error("Sign-in: %s", e)
                    return self._json(409, {"error": str(e)})
                except Exception as e:
                    log.exception("Sign-in")
                    return self._json(500, {"error": tr("s_interner_fehler_s") % e})
                if ok is None:
                    return self._json(429, {"error": tr("s_zu_viele_fehlversuche") % app.sessions.locked(remote)})
                if ok:
                    app.touchid_cancel()                 # a Touch ID window still open: it opens nothing any more
                    rec = app.auth_record()
                    if not rec.get("offline"):                # (none: it was damaged and set aside at this sign-in)
                        pw = str(body.get("password", ""))
                        app.store.save("auth.json", auth.with_offline(rec if rec.get("alg") else auth.hash_password(pw), pw))
                        log.info("Offline verifier for the iPhone view created")
                    if passkey_only():
                        if app.passkey_site() is None or not tls_connection(self.connection):     # (no Face ID on this way in)
                            log.info("Password from %s opened the data -- no session: only with Face ID of an added iPhone", remote)
                            return self._json(403, {"error": tr("s_pk_nur_faceid"), "passkey_only": True})
                        log.info("Password from %s opened the data -- the sign-in goes on with Face ID", remote)
                        return self._json(200, {"ok": False, "passkey_needed": True})
                    log.info("Login with password from %s", remote)
                    return self._signed_in(remote, "password", body)
                log.warning("Failed login from %s", remote)
                return self._json(401, {"error": tr("s_passwort_falsch")})
            if u.path == "/api/touchid":
                if not self._loopback() or not auth.touchid_available():
                    return self._json(403, {"error": tr("s_touch_id_nur_an_diesem")})
                if not app.touchid_on():
                    return self._json(403, {"error": tr("s_touch_id_ist_in_den")})
                if not app.password_set():
                    return self._json(403, {"error": tr("s_zuerst_ein_passwort_festlegen")})
                tid = str(body.get("tid") or "")
                # the one request running (a newer one replaces it); the demo or your data: decided once it is confirmed, as
                # the page wants it then (/api/touchid/switch) -- its window says what it opens
                req = app.touchid_begin(tid if TID_RE.fullmatch(tid) else secrets.token_hex(16), body.get("demo") is True)
                try:
                    ok = app.sign_in_touchid(req["demo"], req["id"])
                except StoreError as e:
                    log.error("Sign-in with Touch ID: %s", e)
                    return self._json(409, {"error": str(e)})
                except Exception as e:
                    log.exception("Sign-in with Touch ID")
                    return self._json(500, {"error": tr("s_interner_fehler_s") % e})
                finally:
                    demo, switched, over = app.touchid_end(req)
                if app.exposure_block():                  # found passed on meanwhile (its window ended with it): says so
                    return self._refuse_exposed(app.exposure_block() or "exposed", "Touch ID", read=False)
                if over:                                  # replaced (a newer request, a sign-in with the password): opens nothing
                    return self._json(409, {"error": tr("s_touch_id_nicht_bestaetigt"), "superseded": True})
                if switched:                              # switched meanwhile -- before or after its window was confirmed: nothing signs in,
                    return self._json(409, {"switched": True})      # the page asks anew, for what it wants now (its window says so)
                if not ok:
                    return self._json(401, {"error": tr("s_touch_id_nicht_bestaetigt")})
                if demo and app.sessions.get(self._cookie(), touch=False) is not None:
                    return self._json(409, {"error": tr("s_demo_angemeldet"), "signed_in": True})      # (switched to the demo meanwhile)
                log.info("Login with Touch ID")
                return self._signed_in(remote, "touchid", {"demo": demo})
            if u.path == "/api/touchid/switch":
                # the sign-in page switched between the demo and your data while its Touch ID window is open: only at this Mac,
                # only with the id of the request running; nothing signs in here
                if not self._loopback():
                    return self._json(403, {"error": tr("s_touch_id_nur_an_diesem")})
                if not isinstance(body.get("demo"), bool) or not app.touchid_switch(str(body.get("tid") or ""), body["demo"]):
                    return self._json(409, {"error": tr("s_touchid_keine_abfrage")})
                log.info("Touch ID: the sign-in switched to %s", "the demo" if body["demo"] else "the real Kontor")
                return self._json(200, {"ok": True})
            if u.path in SIGN_IN:                        # the passkey of an added iPhone, adding one
                return self._passkey(u.path, body, remote)

            s = self._session()
            if s is None:
                return self._json(401, {"error": tr("s_nicht_angemeldet")})
            if self.headers.get("X-CSRF-Token") != s["csrf"]:
                return self._json(403, {"error": tr("s_csrf_pruefung_fehlgeschlagen_seite_neu"), "csrf": "invalid"})
            if not self._is_local(s) and self._remote_check(u.path, body, s):     # from another device: at the Mac only, or a change without Face ID
                return None
            if u.path == "/api/history/mm-import":
                return self._historie_einlesen(s)
            t0 = time.time()
            log.debug("%s %s from %s (%d bytes%s)", self.command, u.path, remote, len(self._raw_body), ", Mac" if self._is_local(s) else "")
            try:
                res = self._route(u.path, body, s)
                log.debug("%s %s: done in %.2f s", self.command, u.path, time.time() - t0)
                return res
            except ValueError as e:
                log.warning("%s %s rejected (invalid input)", self.command, u.path)          # its text may name a category: not in the log
                return self._json(400, {"error": said(e)})
            except StoreDamaged as e:
                return self._damaged(e)
            except MoneyMoneyError as e:
                log.warning("%s %s: MoneyMoney not available: %s", self.command, u.path, e)
                return self._json(502, {"error": unavailable_text(e) or (tr("s_moneymoney_fehler_s") % e)})
            except (BrokenPipeError, ConnectionResetError):
                log.debug("%s %s: connection closed by client", self.command, u.path)
                return None
            except OSError as e:
                log.exception("%s %s: file error", self.command, u.path)
                return self._json(500, {"error": tr("s_dateifehler") % e})
            except Exception as e:
                log.exception("%s %s", self.command, u.path)
                return self._json(500, {"error": tr("s_interner_fehler_s") % e})

        def _is_local(self, s: dict) -> bool:
            return auth.is_loopback(s.get("remote", "")) and self._loopback()

        def _update_install(self, body: dict, s: dict):
            """Installs an update: only at the Mac; with findings in the new version's files it waits -- installed only with your
            approval for exactly those files, as the page sent it (update_guard keeps this function as a whole)."""
            if not self._is_local(s):
                return self._json(403, {"error": tr("s_updates_nur_von_diesem_mac")})
            res = updates.install((app.config.get("updates") or {}).get("repo") or "stecrz/Kontor", restart=True, approved=str(body.get("approved") or ""))
            if res.get("ok"):
                log.info("Update installed: %s", res.get("version"))
            elif res.get("needs_approval"):                    # shown under Updates (and marked in the menu) until you decide
                app.update_info = dict(app.update_info or {"current": version(), "newer": True, "error": None, "notes": "", "date": "", "source": "main"},
                                       available=res.get("version"), newer=True, review=res.get("review"))
            return self._json(200, res)

        # -- from another device: an added iPhone, Face ID for each change ------------------------------------------------
        def _device_session(self, s: Optional[dict]) -> Optional[dict]:
            """The iPhone this session was signed in from with its passkey (in the demo: the one whose passkey opened it) --
            while it is added, over https at Kontor's address in the Tailscale network. None otherwise (also for a session
            signed in with the password, and while the list does not read)."""
            did = (s.get("opened_by") if app.DEMO else s.get("device")) if s else None
            if not did or home_app.devices is None or not tls_connection(self.connection) or home_app.passkey_site() is None:
                return None
            return home_app.devices.get(did)

        def _device_may_change(self, s: Optional[dict]) -> bool:
            """An added iPhone that may change things: its own tick (each device, set at the Mac; remote_changes: until the old
            switch for all devices was carried over, that one too) -- every change then still with Face ID (_confirmed)."""
            dev = self._device_session(s)
            return dev is not None and home_app.remote_changes() and dev.get("changes") is True

        def _may_change(self, s: dict) -> bool:
            """For the page: at the Mac, or an added iPhone that may change things (each with Face ID)."""
            return self._is_local(s) or self._device_may_change(s)

        def _at_mac(self, s: dict) -> bool:
            """At this Mac itself -- what stays at the Mac (MAC_ONLY, parts of requests); not while "tailscale serve"/Funnel
            passes Kontor's port on (a request from this Mac's address may then come from anywhere)."""
            return self._is_local(s) and not app.exposure_block()

        def _trusted(self, s: dict) -> bool:
            """At the Mac, or from an added iPhone (whose changes each came with Face ID, _remote_check): rights as at the Mac
            but for MAC_ONLY and what acts on this Mac itself."""
            return self._is_local(s) or self._device_session(s) is not None

        def _remote_check(self, path: str, body: dict, s: dict) -> bool:
            """A request from another device, before anything is done: what stays at the Mac is refused; a change only from an
            added iPhone ticked "Ändern" at the Mac (remote_changes: the old switch, until carried over), confirmed with Face ID for exactly this
            request (_confirmed). The demo the same (its assistant uses the real model and internet): a session of it opened
            with an iPhone's passkey follows that iPhone, one opened with the password only looks. True when refused (answered)."""
            if path in MAC_ONLY:
                if path == "/api/history/mm-import":        # (an upload not read yet: refused without it, the iPhone gets the answer)
                    self._refuse_unread(403, tr("s_nur_von_diesem_mac_aus"), {"mac_only": True})
                else:
                    self._json(403, {"error": tr("s_nur_von_diesem_mac_aus"), "mac_only": True})
                return True
            if not remote_change(path, body):
                return False
            if not home_app.remote_changes():
                self._json(403, {"error": tr("s_von_unterwegs_nur_ansehen"), "read_only": True})
                return True
            dev = self._device_session(s)
            if dev is None:
                self._json(403, {"error": tr("s_pk_aendern_anmelden"), "read_only": True})
                return True
            if dev.get("changes") is not True:
                self._json(403, {"error": tr("s_pk_geraet_nur_ansehen"), "read_only": True})
                return True
            if not self._confirmed(path, s):
                self._json(403, {"error": tr("s_pk_nicht_bestaetigt"), "confirm": "needed"})
                return True
            return False

        def _confirmed(self, path: str, s: dict) -> bool:
            """A change from an iPhone confirmed with Face ID: X-Kontor-Confirm holds the passkey's signature (credential id,
            clientDataJSON, authenticatorData, signature -- base64url, joined by dots) over a challenge Kontor made for exactly
            this request: this session, its device, method, path and the SHA-256 of the body as sent; once, within two minutes."""
            dev, site, devs = self._device_session(s), home_app.passkey_site(), home_app.devices
            hdr = self.headers.get("X-Kontor-Confirm") or ""
            if dev is None or site is None or not 16 < len(hdr) <= CONFIRM_HEADER_MAX or hdr.count(".") != 3:
                return False
            try:
                cred, cdj, ad, sig = [webauthn.b64u_decode(x, CONFIRM_HEADER_MAX) for x in hdr.split(".")]
                if not hmac.compare_digest(webauthn.b64u(cred), str(dev.get("cred") or "")):
                    raise webauthn.Invalid("another passkey")
                chal = webauthn.challenge_of(cdj)
                bind = devs.challenge_take(chal, "confirm", str(s.get("sid") or ""))
                want = {"sid": s.get("sid"), "demo": app.DEMO, "device": dev["id"], "method": self.command, "path": path,
                        "body": hashlib.sha256(self._raw_body).hexdigest()}
                if bind != want:
                    raise webauthn.Invalid("challenge not for this request")
                info = webauthn.verify_assertion(cdj, ad, sig, chal, site[1], site[0], int(dev["x"], 16), int(dev["y"], 16), int(dev.get("count") or 0),
                                                 backup_eligible=dev.get("be") if isinstance(dev.get("be"), bool) else None)
            except (webauthn.Invalid, ValueError, TypeError, KeyError) as e:
                log.warning("Change from device %s refused: its confirmation does not check out (%s)", dev["id"], e)
                return False
            devs.used(dev["id"], info["count"])
            return True

        def _confirm_challenge(self, body: dict, s: dict):
            """The challenge for one change from an added iPhone, bound to it (_confirmed) -- the page then asks for Face ID."""
            dev, site = self._device_session(s), home_app.passkey_site()
            if self._is_local(s) or dev is None or site is None:
                return self._json(403, {"error": tr("s_pk_aendern_anmelden"), "read_only": True})
            if not home_app.remote_changes():
                return self._json(403, {"error": tr("s_von_unterwegs_nur_ansehen"), "read_only": True})
            if dev.get("changes") is not True:
                return self._json(403, {"error": tr("s_pk_geraet_nur_ansehen"), "read_only": True})
            method, path, digest = body.get("method"), body.get("path"), body.get("body")
            if method not in ("POST", "PUT") or not isinstance(path, str) or not re.fullmatch(r"/api/[a-z0-9/_-]{1,80}", path) or path in MAC_ONLY \
                    or path in CONFIRM_FREE or path in SIGN_IN or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError(tr("s_ungueltige_anfrage_s") % "confirm")
            raw = home_app.devices.challenge_new("confirm", str(s.get("sid") or ""), {"sid": s.get("sid"), "demo": app.DEMO, "device": dev["id"], "method": method,
                                                                                      "path": path, "body": digest})
            return self._json(200, {"challenge": webauthn.b64u(raw), "credential": dev["cred"], "rp_id": site[0], "timeout": 120000})

        def _passkey(self, path: str, body: dict, remote: str):
            """Signing in with the passkey of an added iPhone (Face ID), and adding an iPhone with the link the Mac shows (its
            password once, then a new passkey): only from another device, only over https at Kontor's address in the Tailscale
            network, only while the data are open. Every failure counts like a wrong password."""
            site = app.passkey_site()
            if self._loopback():
                return self._json(403, {"error": tr("s_pk_nur_iphone")})
            if site is None or app.devices is None or not tls_connection(self.connection):
                return self._json(403, {"error": tr("s_pk_https_noetig")})
            wait = app.sessions.locked(remote)
            if wait:
                return self._json(429, {"error": tr("s_zu_viele_fehlversuche") % wait})
            if not app.store.is_open:                    # after a restart: the password opens the data once
                return self._json(409, {"error": tr("s_pk_erst_passwort"), "need_password": True})
            if not app.devices.readable():               # a passing error: nothing let in, nothing counted
                return self._json(503, {"error": tr("s_pk_liste_nicht_lesbar")})
            rp_id, origin = site
            if path == "/api/passkey/options":
                if not app.devices.allow(remote):          # its own budget per address: nobody fills the store
                    log.warning("Sign-in challenges asked for too often from %s", remote)
                    return self._json(429, {"error": tr("s_pk_zu_oft")})
                if not app.devices.all():
                    return self._json(409, {"error": tr("s_pk_keine_geraete")})
                raw = app.devices.challenge_new("login", remote, {"remote": remote})
                return self._json(200, {"challenge": webauthn.b64u(raw), "rp_id": rp_id, "timeout": 120000})
            if path == "/api/passkey/login":
                try:
                    cred = webauthn.b64u_decode(body.get("id"), 1400)
                    cdj = webauthn.b64u_decode(body.get("client_data"), 2800)
                    chal = webauthn.challenge_of(cdj)
                    bind = app.devices.challenge_take(chal, "login", remote)
                    dev = app.devices.by_credential(cred)
                    if bind is None or bind.get("remote") != remote or dev is None or dev.get("rp") != rp_id:
                        raise webauthn.Invalid("unknown passkey or challenge")
                    uh = body.get("user_handle")
                    if uh and not hmac.compare_digest(str(uh).encode("utf-8"), str(dev.get("user") or "").encode("ascii")):
                        raise webauthn.Invalid("user handle")
                    info = webauthn.verify_assertion(cdj, webauthn.b64u_decode(body.get("auth_data"), 5500), webauthn.b64u_decode(body.get("signature"), 120),
                                                     chal, origin, rp_id, int(dev["x"], 16), int(dev["y"], 16), int(dev.get("count") or 0),
                                                     backup_eligible=dev.get("be") if isinstance(dev.get("be"), bool) else None)
                except (webauthn.Invalid, ValueError, TypeError, KeyError) as e:
                    app.sessions.fail(remote)
                    log.warning("Failed sign-in with a passkey from %s (%s)", remote, e)
                    time.sleep(0.5)
                    return self._json(401, {"error": tr("s_pk_nicht_angemeldet")})
                app.sessions.clear_fails(remote)
                app.devices.used(dev["id"], info["count"])
                log.info("Login with Face ID from %s (device %s)", remote, dev["id"])
                return self._signed_in(remote, "passkey", body, dev["id"])      # (the demo: a session of its own that ends with the device)
            if path == "/api/pair/begin":
                if self._link(body.get("token")) is None:
                    app.sessions.fail(remote)
                    log.warning("Adding a device from %s: link not valid", remote)
                    return self._json(403, {"error": tr("s_pk_link_ungueltig")})
                if self._wrong_password(body.get("password")):
                    return None
                if len(app.devices.all()) >= devices_mod.MAX_DEVICES:
                    return self._json(409, {"error": tr("s_pk_zu_viele")})
                name, user = devices_mod.clean_name(body.get("name")), secrets.token_bytes(16)
                raw = app.devices.challenge_new("pair", remote, {"token": body["token"], "remote": remote, "name": name, "user": webauthn.b64u(user)})
                return self._json(200, {"challenge": webauthn.b64u(raw), "rp": {"id": rp_id, "name": "Kontor"},
                                        "user": {"id": webauthn.b64u(user), "name": name, "displayName": name},
                                        "exclude": [d["cred"] for d in app.devices.all()], "timeout": 120000})
            if path == "/api/pair/finish":
                return self._pair_finish(body, remote, rp_id, origin)
            return self._json(404, {"error": "unknown"})

        def _pair_finish(self, body: dict, remote: str, rp_id: str, origin: str):
            """The new passkey of an iPhone being added: checked against the challenge of this very link and address (made after
            the password, /api/pair/begin); the link is used up, the device added, its session begins."""
            try:
                cdj = webauthn.b64u_decode(body.get("client_data"), 2800)
                chal = webauthn.challenge_of(cdj)
                bind = app.devices.challenge_take(chal, "pair", remote)
                token = body.get("token")
                if bind is None or bind.get("remote") != remote or not isinstance(token, str) or not hmac.compare_digest(str(bind["token"]).encode("utf-8"), token.encode("utf-8")) \
                        or self._link(token) is None:
                    raise webauthn.Invalid("challenge or link")
                reg = webauthn.verify_registration(cdj, webauthn.b64u_decode(body.get("attestation"), 5500), chal, origin, rp_id)
                if not hmac.compare_digest(reg["cred_id"], webauthn.b64u_decode(body.get("id"), 1400)):
                    raise webauthn.Invalid("credential id")
                if app.devices.by_credential(reg["cred_id"]) is not None:
                    raise webauthn.Invalid("added already")
            except (webauthn.Invalid, ValueError, TypeError, KeyError) as e:
                app.sessions.fail(remote)
                log.warning("Adding a device from %s refused (%s)", remote, e)
                return self._json(400, {"error": tr("s_pk_nicht_hinzugefuegt")})
            link = app.devices.pairing_take(token)
            if link is None:
                return self._json(403, {"error": tr("s_pk_link_ungueltig")})
            try:                                             # may it change things: as ticked on the card at the Mac (for this device only)
                dev = app.devices.add(bind["name"], reg["cred_id"], reg["x"], reg["y"], webauthn.b64u_decode(bind["user"]), rp_id, reg["count"],
                                      changes=link["changes"], be=bool(reg["flags"] & webauthn.BE))
            except devices_mod.NotWritable as e:
                return self._json(409, {"error": str(e)})
            except ValueError:
                return self._json(409, {"error": tr("s_pk_zu_viele")})
            app.sessions.clear_fails(remote)
            app.tries.right(remote, not auth.is_loopback(remote))
            log.info("Device %s added from %s", dev["id"], remote)
            s = app.sessions.create(remote, "passkey", device=dev["id"])
            return self._json(200, {"ok": True, "csrf": s["csrf"]}, self._set_cookie(s["token"]))

        def _link(self, token: Any) -> Optional[dict]:
            """The pairing link token names -- while valid and while the Mac's session that made it lasts (locked: gone)."""
            link = app.devices.pairing_check(token)
            if link is not None and not app.sessions.alive(link.get("by") or ""):
                app.devices.pairing_cancel()
                log.info("Link to add a device ended with the Mac's session")
                return None
            return link

        def _pairing(self, token: Optional[str] = None) -> dict:
            """The link to add an iPhone (only at the Mac): its address, the QR code of it, how long it holds."""
            st = app.devices.pairing_state(with_token=True)
            info = app.remote_info()
            if st is None or not info.get("url"):
                return {"active": False}
            url = info["url"] + "#pair=" + st["token"]
            size, path = qr.svg_path(url)
            return {"active": True, "url": url, "qr": {"size": size, "path": path}, "seconds": st["seconds"], "changes": st["changes"]}

        def _devices(self, path: str, body: dict, s: dict):
            """Einstellungen -> Zugang: add an iPhone (a link, shown as a QR code), whether one may change things, remove one --
            only at the Mac (MAC_ONLY)."""
            if path == "/api/devices/remove":
                did = str(body.get("id") or "")
                gone = app.devices.remove(did)
                n = app.sessions.drop_device(did)            # its sessions end at once; its passkey works no more
                d = app.demo_box.current()[0] if app.demo_box is not None else None
                if d is not None:
                    n += d.sessions.drop_device(did)         # ... and the demo's it opened (it uses the real model and internet)
                if gone:
                    log.info("Device %s removed, %d session(s) ended", did, n)
                return self._json(200, {"ok": gone is not None, "ended": n})
            if path == "/api/devices/set":                   # whether this iPhone may change things (each change still with Face ID)
                ok = app.devices.set_changes(str(body.get("id") or ""), body.get("changes") is True)
                if ok:
                    log.info("Device %s: changes %s", body.get("id"), "allowed" if body.get("changes") is True else "not allowed")
                return self._json(200, {"ok": ok})
            act = body.get("action")
            if act == "cancel":
                app.devices.pairing_cancel()
                return self._json(200, {"ok": True})
            if act == "changes":
                return self._json(200, {"ok": app.devices.pairing_set(body.get("changes") is True)})
            if act != "new":
                raise ValueError(tr("s_unbekannte_aktion"))
            if app.passkey_site() is None or not app.remote_info().get("url"):
                return self._json(409, {"error": tr("s_pk_https_noetig")})
            app.adopt_device_rights()                        # (the old switch carried over before a device is added under the new rule)
            app.devices.pairing_new(body.get("changes") is True, by=str(s.get("sid") or ""))      # not ticked: only look
            log.info("Link to add a device made (valid 10 minutes, while this session lasts)")
            return self._json(200, self._pairing())

        def _python_do(self, body: dict, s: dict):
            """Kontor's own Python -- loaded and switched to, a failed one removed: only at the Mac, only what the page
            asks for by one of these words (update_guard keeps this function as a whole)."""
            if not self._is_local(s):
                return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
            what, py = str(body.get("action") or ""), app.python
            if what == "install":
                py.install()
            elif what == "cancel":
                py.cancel()
            elif what == "remove":
                py.remove()
            else:
                raise ValueError("action: install|cancel|remove")
            return self._json(200, {"python": py.status(), "instance": app.instance})

        def _assistant_ok(self, s: dict) -> bool:
            """The assistant answers at the Mac -- and from other devices only with its right "remote"."""
            return self._is_local(s) or bool(assistant_mod.settings(app.config)["rights"]["remote"])

        def _assistant(self, path: str, body: dict, local: bool, mac: bool, may_change: bool = False):
            """Everything about the assistant. Setting it up (install, models, rights, start) only at the Mac -- and never by the
            assistant itself: it has no tool for it and no way to this service. From other devices only with its right
            "remote"; local: at the Mac or an added iPhone (its changes confirmed with Face ID, see _remote_check -- a change
            from another device gets here only so, nothing here asks for it again)."""
            a = app.assistant
            remote_ok = mac or bool(assistant_mod.settings(app.config)["rights"]["remote"])
            if path in ASSISTANT_ASK:
                if not remote_ok:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                # what to remember: at the Mac at once; from an added iPhone (changes allowed) each note waits for a click
                # on it, which Face ID confirms; from a device that may only look nothing is noted or forgotten
                note = True if mac else "offer" if may_change else False
                if path == "/api/assistant/ask":
                    return self._json(200, a.ask(body, may_note=note))
                if path == "/api/assistant/add":                 # written while the answer runs: it waits with it (remembered from as a question)
                    return self._json(200, a.add(body, may_note=note))
                if path == "/api/assistant/stop":                # the answer the page shows (job: its number -- none: the one running now)
                    a.stop(str(body.get("job") or "")[:40])
                    return self._json(200, {"ok": True})
                if path == "/api/assistant/reset":
                    a.reset()
                    return self._json(200, {"ok": True})
                if path == "/api/assistant/listen":              # a dictation starts (or the assistant opens: warm): the speech model ready
                    return self._json(200, a.listen(warm=body.get("warm") is True, start=mac and body.get("start") is True))      # (start: the model that answers -- at the Mac only)
                if path == "/api/assistant/transcribe":           # a recording (WAV, base64) -> its text; nothing of it is kept
                    try:
                        wav = base64.b64decode(str(body.get("audio") or ""), validate=True)
                    except (ValueError, binascii.Error):
                        raise ValueError(tr("s_ki_aufnahme_leer"))
                    return self._json(200, a.transcribe(wav, live=bool(body.get("live")), start=body.get("start"), direct=body.get("direct") is True))          # live: while still speaking
                if path == "/api/assistant/attach":               # a receipt for the next question: in memory only (assistant.attach)
                    try:
                        data = base64.b64decode(str(body.get("content") or ""), validate=True)
                    except (ValueError, binascii.Error):
                        raise ValueError(tr("s_dateiinhalt_unlesbar"))
                    return self._json(200, a.attach(body.get("name"), data))
                if path == "/api/assistant/page":
                    a.page_answer(str(body.get("job") or ""), str(body.get("id") or ""), body.get("page"), body.get("result"))
                    return self._json(200, {"ok": True})
                if path == "/api/assistant/confirm":     # (a yes from another device -- values, internet, also in the demo: the real key -- got
                    ok = body.get("ok") is True          # here only from an added iPhone, with Face ID: _remote_check, CONFIRM_MAYBE)
                    a.confirm(str(body.get("job") or ""), str(body.get("id") or ""), ok, body.get("ids"), local)
                    return self._json(200, {"ok": True})
            if path == "/api/assistant/chats/delete":            # one or all (from other devices: only where they may change things -- _remote_check)
                if not remote_ok:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                days = body.get("older_days")
                days = days if isinstance(days, int) and not isinstance(days, bool) and 30 <= days <= 3650 else 0
                return self._json(200, {"deleted": a.delete_chats(str(body.get("id") or ""), body.get("all") is True, older_days=days)})
            if path == "/api/assistant/undo":
                if not remote_ok:
                    return self._json(403, {"error": tr("s_as_recht_iphone")})
                return self._json(200, {"ok": True, "note": a.take_back(str(body.get("id") or ""), local)})
            if path in ("/api/assistant/memory/undo", "/api/assistant/memory/offer"):      # a note under an answer: taken back or brought back / kept after the click
                if not remote_ok:
                    return self._json(403, {"error": tr("s_as_recht_iphone")})
                return self._json(200, a.memory_undo(body.get("id")) if path.endswith("/undo") else a.memory_offer(body.get("id"), body.get("ok") is True))
            if path == "/api/assistant/memory":                  # notes added, changed, pinned, deleted -- by the user, in the settings
                if not remote_ok:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                return self._json(200, a.memory_do(body))
            if not mac:                                          # setting it up: at the Mac only (MAC_ONLY)
                return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
            if path == "/api/assistant/memory/import":           # an exported memory (or a plain list) read in: checked as a whole first, all of it or nothing
                return self._json(200, a.memory_import(body))
            if path == "/api/assistant/memory/import/undo":      # the latest import taken back: its notes that were not changed since
                return self._json(200, a.memory_import_undo(body))
            if path == "/api/assistant/settings":
                a.set(body)
            elif path == "/api/assistant/check":
                a.look()
            elif path == "/api/assistant/update-all":           # everything a newer version was found for, one after the other
                a.update_all()
            elif path == "/api/assistant/runtime/install":
                a.ai.install_runtime(a.settings()["sandbox"])
            elif path == "/api/assistant/runtime/remove":
                a.stop_all(why="model")
                a.ai.remove_runtime()
            elif path == "/api/assistant/model/files":
                return self._json(200, {"files": a.ai.repo_files(str(body.get("repo") or "").strip())})
            elif path == "/api/assistant/model/download":
                a.load_model(str(body.get("id") or ""), str(body.get("repo") or "").strip(), str(body.get("file") or "").strip())
            elif path == "/api/assistant/model/cancel":
                a.cancel_load()
            elif path == "/api/assistant/model/delete":
                mid = str(body.get("id") or "")
                a.ai.delete_model(mid)
                if assistant_mod.settings(app.config)["model"] == mid:
                    a.set({"model": ""})
            elif path == "/api/assistant/web":                  # your keys for the internet search (Tavily; Claude, tier 4): saved or removed, never shown
                a.set_web(body)
            elif path == "/api/assistant/server":
                if body.get("action") == "start":
                    a.start_model()
                else:
                    a.stop_all(hold=True)                       # set to run all the time: not again by itself until it runs once more
            else:
                return self._json(404, {"error": "unbekannt"})
            return self._json(200, a.status(True))

        def _route(self, path: str, body: dict, s: dict):
            # local: at the Mac or from an added iPhone (each change confirmed with Face ID, _remote_check) -- rights as at the
            # Mac; mac: at this Mac itself (who gets in, whose code runs, what acts on this Mac: MAC_ONLY and parts of requests)
            local, mac = self._trusted(s), self._at_mac(s)
            if path.startswith("/api/assistant/"):
                return self._assistant(path, body, local, mac, self._may_change(s))
            if path == "/api/confirm":
                return self._confirm_challenge(body, s)
            if path in ("/api/devices/pair", "/api/devices/set", "/api/devices/remove"):
                if not mac:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                return self._devices(path, body, s)
            if path == "/api/lock":
                app.sessions.drop_all()                 # (the demo: locked like the real one -- it stays, see DemoBox)
                if app.devices is not None:
                    app.devices.pairing_cancel()         # a link to add an iPhone ends with it
                return self._json(200, {"ok": True}, self._set_cookie("", clear=True))
            if path == "/api/password":
                if not mac:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                if not body.get("old") and mac and app.touchid_on() and auth.touchid_available():
                    if not auth.touchid_verify():                # forgotten: Touch ID (or the Mac's password) instead, at the Mac
                        return self._json(401, {"error": tr("s_touch_id_nicht_bestaetigt")})
                elif self._wrong_password(body.get("old"), "s_altes_passwort_falsch"):
                    return
                err = auth.password_ok(str(body.get("new", "")))
                if err:
                    return self._json(400, {"error": err})
                try:
                    app.set_password(str(body["new"]))
                except StoreError as e:
                    return self._json(409, {"error": str(e)})
                n = app.sessions.drop_others(s["token"])                # other devices have to sign in with the new password
                app.demo_box.end()                                       # ... the demo too (it was opened with the old one)
                new = app.sessions.rotate(s["token"])                    # and this one goes on under a new token
                log.info("Password changed, %d other session(s) ended, this one renewed", n)
                return self._json(200, {"ok": True}, self._set_cookie(new) if new else None)
            if path == "/api/config":
                cfg = body.get("config")
                if not isinstance(cfg, dict):
                    return self._json(400, {"error": tr("s_config_fehlt")})
                with RULES_LOCK:                          # read, checked and saved in one go: what a sync follows meanwhile, a booking held back stay
                    seen = body.get("seen")
                    if isinstance(seen, dict):                       # what the page was drawn from: another window's change stays
                        own = set(RULE_SECTIONS) | {"not_book", "deadlines", "assistant"}       # taken care of on their own (below)
                        if app.DEMO:                                 # ... and what the demo keeps as it is, whatever a page shows or sends
                            own |= set(DEMO_FIXED)                   # (its pages are drawn without its folder: never "changed meanwhile")
                        try:
                            was, mine = _counters_followed(seen, app.categories_raw), _counters_followed(cfg, app.categories_raw)
                            merged = _merge3({k: v for k, v in was.items() if k not in own}, {k: v for k, v in mine.items() if k not in own},
                                             {k: v for k, v in app.config.items() if k not in own})
                        except _Stale:
                            return self._json(409, {"error": tr("s_einst_inzwischen_geaendert"), "stale": True})
                        cfg = dict(merged, **{k: cfg[k] for k in own if k in cfg})
                    sent_port = (cfg.get("ui") or {}).get("port") if isinstance(cfg.get("ui"), dict) else None
                    if sent_port not in (None, "") and not (isinstance(sent_port, int) and not isinstance(sent_port, bool) and 1024 <= sent_port <= 65535):
                        return self._json(400, {"error": tr("s_port_ungueltig")})       # (said so -- not dropped like other values of the wrong kind)
                    cfg = shape_config(cfg)                   # a value of the wrong kind: dropped, its default applies (as Kontor reads them anyway)
                    if app.DEMO:                              # nothing beyond the demo is taken or even tried (no port asked for, no address checked):
                        cfg = {k: v for k, v in cfg.items() if k not in DEMO_FIXED}         # port, address, certificate, access ... as they are
                        cfg.update({k: copy.deepcopy(app.config[k]) for k in DEMO_FIXED if k in app.config})
                    cfg = dict(cfg, not_book=copy.deepcopy(app.config.get("not_book") or []),     # changed only under Auto bookings
                               deadlines=copy.deepcopy(app.config.get("deadlines") or {}),       # ... under Fristen & Termine
                               assistant=copy.deepcopy(app.config.get("assistant") or {}))       # and only under Einstellungen -> Assistent
                    b = (cfg.get("ui") or {}).get("bind", "127.0.0.1") or "127.0.0.1"
                    if not bind_allowed(b):
                        return self._json(400, {"error": tr("s_adresse_s_nicht_erlaubt_nur") % b})
                    # address, port and certificate: only on the Mac; a new port must be free; afterwards restart on it
                    old_ui, new_ui = app.config.get("ui") or {}, cfg.get("ui") or {}
                    net_keys = ("bind", "port", "tls_cert", "tls_key")
                    net_changed = any((old_ui.get(k) or "") != (new_ui.get(k) or "") for k in net_keys if k != "port") or \
                        int(old_ui.get("port") or 8765) != int(new_ui.get("port") or 8765)
                    if net_changed and not mac:
                        return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                    # booking without asking ("Vollautomatisch buchen") is switched at the Mac or from an added iPhone with
                    # Face ID like any other setting (from the iPhone everything goes as at the Mac but for MAC_ONLY)
                    # links to files on this Mac (an investment's documents): from another device only by "doc_add" (a file it
                    # has, never a path), never in the demo
                    if not mac or app.DEMO:
                        cfg = keep_documents(cfg, app.config)
                    # an area's logo (a picture on this Mac, set only there -- above): one that cannot be used is said at once
                    was_logo = {str(b.get("id")): ((b.get("letterhead") or {}).get("logo") or "") for b in app.config.get("areas") or [] if isinstance(b, dict)}
                    for b in cfg.get("areas") or []:
                        lg = ((b.get("letterhead") if isinstance(b, dict) and isinstance(b.get("letterhead"), dict) else None) or {}).get("logo")
                        if isinstance(lg, str) and lg.strip() and lg.strip() != was_logo.get(str(b.get("id"))):
                            why = logo_problem(lg.strip())
                            if why:
                                return self._json(400, {"error": why})
                    old_b, new_b = app.config.get("receipts") or {}, cfg.get("receipts") or {}
                    # who gets in and how (as under /api/remote): only at the Mac
                    if not mac:
                        cfg["ui"] = dict(cfg.get("ui") or {}, **{k: copy.deepcopy(old_ui[k]) for k in ("remote_read_only", "offline_copy", "touchid", "lock_minutes") if k in old_ui})
                        for k in ("remote_read_only", "offline_copy", "touchid", "lock_minutes"):
                            if k not in old_ui:
                                cfg["ui"].pop(k, None)
                        new_ui = cfg["ui"]
                    # where files are read and written (receipts folder and its sub-folders): only at the Mac
                    if any((old_b.get(k) or "") != (new_b.get(k) or "") for k in ("folder", "subfolder")) and not mac:
                        return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                    if (new_b.get("subfolder") or "") != (old_b.get("subfolder") or ""):
                        why = pattern_problem(str(new_b.get("subfolder") or ""))
                        if why:
                            return self._json(400, {"error": why})
                    # where updates come from: only at the Mac (an update is installed with one click there)
                    if ((cfg.get("updates") or {}).get("repo") or "stecrz/Kontor") != ((app.config.get("updates") or {}).get("repo") or "stecrz/Kontor") and not mac:
                        return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                    new_port = int(new_ui.get("port") or 8765)
                    if not 1024 <= new_port <= 65535:
                        return self._json(400, {"error": tr("s_port_ungueltig")})
                    if new_port != int(old_ui.get("port") or 8765) and not port_free(new_port):
                        return self._json(409, {"error": tr("s_port_belegt", new_port)})
                    if body.get("rules_seen") is None:
                        # only the rules page changes rules, with the rules it was drawn from; any other page (settings, accounts,
                        # setup -- perhaps loaded before the assistant's card changed a rule) leaves them as they are now
                        for k in RULE_SECTIONS:
                            if k in app.config:
                                cfg[k] = copy.deepcopy(app.config[k])
                            else:
                                cfg.pop(k, None)
                    elif not _rules_as_seen(body["rules_seen"], app.config, app.categories_raw):
                        return self._json(409, {"error": tr("s_regeln_inzwischen_geaendert")})     # changed meanwhile (the assistant's card): drawn anew first
                    cfg = prune_account_settings(cfg, app.ledger)        # entries of accounts deleted in MoneyMoney go
                    # each rule's category by its id from the start -- as the next sync would hold it, so the page that saved
                    # holds the rules as they stay (else its next save were refused as changed meanwhile)
                    cfg = mm_categories.follow_rules(cfg, app.categories_raw) or cfg
                    findings = check_config(app.ledger, app.categories_raw, merged_config(cfg)) if app.ledger is not None else []
                    if any(f["severity"] == "error" for f in findings) and not body.get("anyway"):
                        return self._json(409, {"error": tr("s_konfiguration_hat_fehler"), "findings": findings})
                    app.save_config(cfg)
                log.info("Configuration saved (%d loans, %d companies with rules)",
                         len(app.config.get("loans") or []), len(app.config.get("companies") or []))
                if net_changed:
                    log.info("Address or port changed -- restarting on port %d", new_port)
                    app.request_restart()
                return self._json(200, {"ok": True, "findings": findings, "config": app.config, "restart": net_changed and app.restart_allowed,
                                        "port": new_port, "instance": app.instance})
            if path == "/api/rules/preview":
                # what the rules would book now, for a configuration being edited (nothing is saved or written)
                cfg = body.get("config")
                if not isinstance(cfg, dict) or app.ledger is None:
                    return self._json(200, {"preview": [], "warnings": [], "bookings": 0})
                st = app.store.load("state.json", {}) or {}
                led = app.ledger.fork()
                cfg = merged_config(dict(cfg, not_book=app.config.get("not_book") or []))
                cfg = mm_categories.follow_rules(cfg, app.categories_raw) or cfg          # (a page drawn before a category was renamed)
                try:
                    res = plan_rules(led, cfg, date.today(),
                                     seen=Seen.from_state(st.get("seen"), led, date.today()))
                except Exception as e:          # something unexpected in MoneyMoney or the rules: named, the page stays usable
                    log.warning("Rules preview failed (%s)", type(e).__name__)
                    return self._json(200, {"preview": [], "warnings": [tr("s_regeln_fehler") % type(e).__name__], "bookings": 0})
                return self._json(200, {"preview": res.preview, "values": res.values, "warnings": res.warnings, "waits": res.waits, "bookings": len(res.proposals)})
            if path == "/api/check":
                if not app.check_lock.acquire(blocking=False):
                    return self._json(409, {"error": tr("s_die_pruefung_laeuft_bereits_bitte")})
                try:
                    ledger, err = app.refresh_ledger()
                    if ledger is None:
                        return self._json(200, {"available": False, "text": err, "findings": []})
                    app.request_rebuild("connection checked")      # Auswertung auf den frischen Stand bringen (im Hintergrund)
                    findings = check_config(ledger, app.categories_raw, app.config)
                    return self._json(200, {"available": True, "findings": findings, "accounts": account_tree(ledger, app.config),
                                            "categories": app.categories(), "steps": app.setup_steps()})
                finally:
                    app.check_lock.release()
            if path == "/api/sync/look":
                # Kontor in front again at the Mac: new data in MoneyMoney synced now, not after the wait for the fetch there
                return self._json(200, {"started": app.look_now()})
            if path == "/api/sync/gaps":
                app.store.update("state.json", lambda cur: cur.pop("gaps", None), {})
                return self._json(200, {"ok": True})
            if path == "/api/sync":
                if app.ledger is None:
                    return self._json(409, {"error": tr("s_noch_kein_stand_aus_moneymoney")})
                try:
                    acc = app.ledger.resolve(str(body.get("account") or ""))
                except KeyError as e:
                    return self._json(400, {"error": str(e)})
                want = body.get("fetched")
                with RULES_LOCK:
                    cfg = copy.deepcopy(app.config)
                    ab = cfg.setdefault("fetch", {})
                    for k in ("online", "offline"):
                        ab[k] = [r for r in ab.get(k) or [] if r.split("|")[0].strip() != acc.uuid]
                    kinds = abruf_arten(app.ledger, cfg)
                    if acc.uuid not in kinds:                # (a group, a portfolio: nothing is fetched for it on its own)
                        raise ValueError(tr("s_keine_abrufart"))
                    detected = kinds[acc.uuid]["kind"]
                    if isinstance(want, bool) and (want != (detected == "online")):
                        ab["online" if want else "offline"].append("%s | %s" % (acc.uuid, acc.name))
                    app.save_config(cfg)
                return self._json(200, {"ok": True, "fetch": app.abruf()})
            if path == "/api/bookings/reject":
                # a proposed booking you do not want: never proposed again (settings: not_book), until "Propose again";
                # keys: several at once (both halves of a pair entered by hand)
                raw = body.get("keys") if isinstance(body.get("keys"), list) else [body.get("key")]
                if len(raw) > 20:
                    return self._json(400, {"error": tr("s_markierung_ungueltig")})
                keys = []
                for k in raw:
                    acc, _, tag = str(k or "").partition("|")
                    if not re.fullmatch(r"[0-9A-Za-z-]{8,64}", acc) or not TAG_RE.fullmatch(tag):
                        return self._json(400, {"error": tr("s_markierung_ungueltig")})
                    keys.append(rules_bkey(acc, tag))
                if not keys:
                    return self._json(400, {"error": tr("s_markierung_ungueltig")})
                # the selection the list was shown with (as for /api/bookings/plan): a row it brought only with it ("new") is
                # kept as shown -- the last check's list does not hold it
                hold, edits = None, None
                if "hold" in body:
                    hold = held_keys(body.get("hold") or [])
                    if hold is None:
                        return self._json(400, {"error": tr("s_markierung_ungueltig")})
                    edits, err = approval(body.get("changes") or {})
                    if err:
                        return self._json(400, {"error": err})
                hold_back_bookings(app, keys, hold, edits)
                return self._json(200, {"ok": True})
            if path == "/api/bookings/plan":
                # the approval list for your selection: what you leave out (halten) or change (aenderungen) and everything
                # planned after it, recalculated from the last state read -- nothing is saved or written
                hold = held_keys(body.get("hold") or [])
                if hold is None:
                    return self._json(400, {"error": tr("s_markierung_ungueltig")})
                edits, err = approval(body.get("changes") or {})
                if err:
                    return self._json(400, {"error": err})
                if app.ledger is None:
                    return self._json(200, {"proposals": None})
                st = app.store.load("state.json", {}) or {}
                try:
                    waits: List[str] = []           # left out with what you left out: shown as waiting, not as not needed
                    rows = plan_pending(app.ledger, app.config, st, date.today(), set(hold), edits, waits)
                    return self._json(200, {"proposals": rows, "waiting": waits})
                except Exception as e:          # the list stays as it was
                    log.warning("Approval list not recalculated (%s)", type(e).__name__)
                    return self._json(409, {"error": tr("s_regeln_fehler") % type(e).__name__})
            if path == "/api/bookings/restore":
                # "Propose again" under "Not booked": out of the list -- the next check proposes it if it is still needed (it
                # waits for your approval when it is older than the last check, also booking fully automatically)
                if body.get("deleted") is True:          # ... all you deleted in MoneyMoney at once
                    return self._json(200, {"ok": True, "n": restore_deleted(app)})
                key = str(body.get("key") or "")
                acc, _, tag = key.partition("|")
                if not re.fullmatch(r"[0-9A-Za-z-]{8,64}", acc) or not TAG_RE.fullmatch(tag):
                    return self._json(400, {"error": tr("s_markierung_ungueltig")})
                restore_bookings(app, [rules_bkey(acc, tag)])
                return self._json(200, {"ok": True})
            if path == "/api/transactions/manual":
                # "Buchung von Hand" under Umsätze & Belege, after your click: at the Mac or from an added iPhone (Face ID)
                if not local:
                    return self._json(403, {"error": tr("s_buchen_nur_von_diesem_mac")})
                entry, err = by_hand_entry(body)
                if err:
                    return self._json(400, {"error": err})
                code, res = app.book_by_hand(entry, body["key"])
                return self._json(code, res)
            if path == "/api/transactions/manual/withdraw":
                # one that waits (or was not made), dropped: nothing in MoneyMoney changes
                if not local:
                    return self._json(403, {"error": tr("s_buchen_nur_von_diesem_mac")})
                keys = body.get("keys")
                if not isinstance(keys, list) or not 0 < len(keys) <= hand_queue.MOST or not all(isinstance(k, str) and BY_HAND_KEY.fullmatch(k) for k in keys):
                    return self._json(400, {"error": tr("s_hand_ungueltig")})
                n, busy, gone = app.hand.drop(keys)
                return self._json(200, {"ok": True, "withdrawn": n, "busy": busy, "gone": gone})
            if path == "/api/bookings/refresh":
                # "Aktualisieren" under Auto bookings: only the accounts of the rules read again, the approval list planned again
                res = app.refresh_bookings()
                code = 409 if res.get("status") == "already_running" else 200
                return self._json(code, dict({k: res.get(k) for k in ("status", "text", "dry_run")},
                                             wartend=len(res.get("proposals") or []) if res.get("dry_run") else 0))
            if path == "/api/rules/today":
                # "Heute buchen" beside a company's booking frequency (monthly): its participation once at today's value -- at
                # the Mac or from an added iPhone (Face ID), only as the page showed it (App.book_today)
                if not local:
                    return self._json(403, {"error": tr("s_buchen_nur_von_diesem_mac")})
                code, res = app.book_today(str(body.get("area") or ""), body.get("soll"))
                return self._json(code, res)
            if path == "/api/run":
                dry = body.get("dry_run")
                if dry is False and not (local and (mac or body.get("approval") is not None)):
                    return self._json(403, {"error": tr("s_buchen_nur_von_diesem_mac")})      # from an iPhone only what you approved, as shown
                if not mac and dry is not False:
                    dry = True          # from elsewhere a sync is a test run, whatever the test mode says (the Mac's schedule books)
                if app.running:                 # ("running": the page waits for its end and asks again -- api, SYNC_WAIT)
                    return self._json(409, {"error": tr("s_ein_abgleich_laeuft_bereits"), "running": True})
                full = True if body.get("full_read") else None          # „Alles neu lesen“; sonst schnell, solange kein vollstaendiges Lesen faellig ist
                approve = None
                if dry is False and body.get("approval") is not None:      # "Book selected": only these, with your changes
                    approve, err = approval(body.get("approval"))
                    if err:
                        return self._json(400, {"error": err})
                threading.Thread(target=app.do_run, args=(dry, bool(body.get("force", True))), kwargs={"full": full, "approve": approve, "write": mac or dry is False},
                                 daemon=True).start()
                return self._json(202, {"started": True})
            if path == "/api/report":
                ledger, err = app.refresh_ledger()
                if ledger is None:
                    return self._json(200, {"ok": False, "text": err})
                ok, err = app.rebuild_report(wait=True, grund="report from MoneyMoney", rules=mac)
                return self._json(200, {"ok": ok, "text": err})
            if path == "/api/plan":
                return self._json(200, self._update_plan(body))
            if path == "/api/receipts/auto":                 # ... switched, or one of its links taken away
                if not local:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                return self._json(200, dict(app.receipts_auto_change(body), local=True))
            if path.startswith("/api/receipts/"):
                return self._belege(path, body, mac)
            if path == "/api/package/import":
                pkg = body.get("package")
                if isinstance(pkg, str):
                    try:
                        pkg = json.loads(pkg)
                    except (ValueError, RecursionError):
                        raise ValueError(tr("s_paket_unlesbar"))
                    plain_json(pkg)                  # (texts in it as in any request: Unicode, not too deep)

                def taken(now: dict) -> Tuple[dict, List[dict], List[str]]:
                    """The settings as they stand with the package taken in. It never switches booking without asking nor
                    brings links to files (import_package); from another device address, port, certificate and where the
                    receipts lie stay as they are too (as when saving settings)."""
                    cfg, unresolved, report = import_package(now, pkg, app.ledger, body.get("mode") or "merge", body.get("assignment") or {})
                    cfg["dry_run"] = now.get("dry_run", True)
                    if not mac:
                        for sec, keys in (("ui", ("bind", "port", "tls_cert", "tls_key")), ("receipts", ("folder", "subfolder"))):
                            old_s, new_s = now.get(sec) or {}, cfg.setdefault(sec, {})
                            for k in keys:
                                if k in old_s:
                                    new_s[k] = old_s[k]
                                else:
                                    new_s.pop(k, None)
                    return cfg, unresolved, report
                cfg, unresolved, report = taken(app.config)
                if unresolved and not body.get("anyway"):
                    return self._json(200, {"ok": False, "unresolved": unresolved, "report": report,
                                            "hint": tr("s_konten_zuordnen_oder_trotzdem_ueberneh")})
                findings = check_config(app.ledger, app.categories_raw, cfg) if app.ledger is not None else []     # checked first (it takes its time) ...
                with RULES_LOCK:                           # ... then read, changed and saved in one go: nothing saved meanwhile is lost
                    cfg, unresolved, report = taken(app.config)
                    _rules_off_where_moved(app, app.config, cfg)
                    cfg = mm_categories.follow_rules(cfg, app.categories_raw) or cfg          # (a package names its categories: each kept by its id from here on)
                    app.save_config(cfg)                   # (a package never brings a planning: a "plan" in the file is not read)
                log.info("Settings package '%s' imported (%s)", pkg.get("name"), body.get("mode") or "merge")
                return self._json(200, {"ok": True, "report": report, "findings": findings, "config": app.config})
            if path == "/api/update/check":
                app.update_info = updates.check((app.config.get("updates") or {}).get("repo") or "stecrz/Kontor")
                app.update_checked = time.time()
                return self._json(200, {"info": app.update_info, "version": version()})
            if path == "/api/update/install":
                return self._update_install(body, s)
            if path == "/api/python":
                return self._python_do(body, s)
            if path == "/api/history":
                return self._json(200, self._historie_set(body))
            if path == "/api/history/import":
                return self._json(200, self._historie_import(body))
            if path == "/api/language":
                if body.get("language") not in i18n.LANGS:
                    raise ValueError(tr("s_ungueltige_anfrage_s") % "language")
                with RULES_LOCK:                           # read, changed and saved in one go: what a sync saves meanwhile does not take it back
                    cfg = copy.deepcopy(app.config)
                    cfg.setdefault("ui", {})["language"] = body["language"]
                    app.save_config(cfg)
                return self._json(200, {"ok": True, "language": i18n.lang()})
            if path == "/api/securities/lookup":
                # names of securities by their ISIN (OpenFIGI): only on request -- at the Mac or from an added iPhone with Face ID
                # (_remote_check); "entfernen" drops them again
                if body.get("action") == "remove":
                    app.store.update("state.json", lambda cur: cur.pop("sec_search", None), {})
                    res = {"removed": True}
                elif body.get("action") == "names":
                    # the list of looked-up names, changed by hand (only ISINs already looked up; empty = no name)
                    namen = body.get("names") if isinstance(body.get("names"), dict) else {}
                    known = app.securities_known()[2]
                    app.store.update("state.json", lambda cur: security_names.set_names(cur.setdefault("sec_search", {}), namen, known), {})
                    res = {"saved": True}
                else:
                    try:
                        res = app.securities_lookup()
                    except (OSError, ValueError) as e:
                        log.warning("Security names: lookup failed: %s", e)
                        return self._json(502, {"error": tr("s_wp_suche_fehler") % e})
                ok, err = app.rebuild_report(wait=True, grund="rebuild requested")
                return self._json(200, dict(app.securities_unnamed(), **res, ok=ok, text=err))
            if path == "/api/history/mm-reveal":
                if not self._is_local(s):
                    return self._json(403, {"error": tr("s_nur_direkt_am_mac_moeglich")})
                mm_history.reveal()
                return self._json(200, {"ok": True})
            if path.startswith("/api/categories/"):
                return self._kategorien(path, body, local)
            if path in ("/api/properties", "/api/properties/calculate"):
                return self._immobilien(path, body, mac)
            if path == "/api/properties/charges/letter":
                # a service charge statement made (statement_make): numbered, written, linked -- after the click
                try:
                    entry = app.statement_make(str(body.get("id") or ""), str(body.get("lease_id") or ""), str(body.get("period") or ""), date.today())
                except LookupError:
                    return self._json(404, {"error": tr("mv_nicht_gefunden")})
                except (ValueError, TypeError) as e:
                    return self._json(400, {"error": tr(str(e)) if str(e).startswith("sc_err") else lease_error(e)})
                except OSError as e:
                    return self._json(500, {"error": tr("sc_nicht_geschrieben_s") % why_not(e)})
                im = next((x for x in app.config.get("real_estate") or [] if str(x.get("id")) == str(body.get("id"))), None)
                return self._json(200, {"ok": True, "letter": entry, "property": im,
                                        "charges": property_charges(app, str(body.get("id") or ""), str(body.get("period") or ""))})
            if path == "/api/properties/invoice":
                # a Dauermietrechnung made (letter_make): numbered, written, linked -- after the click
                try:
                    entry = app.letter_make(str(body.get("id") or ""), str(body.get("lease_id") or ""), str(body.get("month") or ""),
                                            " ".join(str(body.get("reason") or "").split())[:200], date.today())
                except LookupError:
                    return self._json(404, {"error": tr("mv_nicht_gefunden")})
                except (ValueError, TypeError) as e:
                    return self._json(400, {"error": lease_error(e)})
                except OSError as e:
                    return self._json(500, {"error": tr("ls_rechnung_nicht_geschrieben_s") % why_not(e)})
                im = next((x for x in app.config.get("real_estate") or [] if str(x.get("id")) == str(body.get("id"))), None)
                return self._json(200, {"ok": True, "letter": entry, "property": im, "leases": app.letter_state(str(body.get("id") or ""))})
            if path == "/api/area_report":
                # the reports of the areas chosen made (area_report_make): written and kept -- after the click
                try:
                    app.area_report_make(body.get("areas"), body.get("period"), body.get("sections"), date.today())
                except LookupError:
                    return self._json(404, {"error": tr("s_bereich_nicht_gefunden")})
                except (ValueError, TypeError) as e:
                    return self._json(400, {"error": area_report_error(e)})
                except OSError as e:
                    return self._json(500, {"error": tr("br_nicht_geschrieben_s") % why_not(e)})
                return self._json(200, {"ok": True, "made": app.area_reports_made()})
            if path == "/api/properties/index_letter":
                # the declaration of a rent set by the index made (letter_index_make): written, kept, linked -- after the click
                try:
                    told = app.letter_index_told if body.get("by_hand") is True else app.letter_index_make     # (told on paper: noted only)
                    entry = told(str(body.get("id") or ""), str(body.get("lease_id") or ""), str(body.get("month") or ""), date.today())
                except LookupError:
                    return self._json(404, {"error": tr("mv_nicht_gefunden")})
                except (ValueError, TypeError) as e:
                    return self._json(400, {"error": lease_error(e)})
                except OSError as e:
                    return self._json(500, {"error": tr("ix_nicht_geschrieben_s") % why_not(e)})
                im = next((x for x in app.config.get("real_estate") or [] if str(x.get("id")) == str(body.get("id"))), None)
                return self._json(200, {"ok": True, "letter": entry, "property": im, "leases": app.letter_state(str(body.get("id") or ""))})
            if path == "/api/properties/reminder":
                # the reminder of rent in arrears: made (letter_reminder_make: written, kept, linked -- never sent), noted as told
                # without a letter, or the last one taken back -- each after a click
                pid, lid = str(body.get("id") or ""), str(body.get("lease_id") or "")
                try:
                    if body.get("undo"):
                        entry = app.letter_reminder_undo(pid, lid, str(body["undo"]), date.today())
                    elif body.get("by_hand") is True:
                        entry = app.letter_reminder_told(pid, lid, date.today())
                    else:
                        entry = app.letter_reminder_make(pid, lid, date.today(), body)
                except LookupError:
                    return self._json(404, {"error": tr("mv_nicht_gefunden")})
                except (ValueError, TypeError) as e:
                    return self._json(400, {"error": lease_error(e)})
                except OSError as e:
                    return self._json(500, {"error": tr("ix_nicht_geschrieben_s") % why_not(e)})
                im = next((x for x in app.config.get("real_estate") or [] if str(x.get("id")) == pid), None)
                return self._json(200, {"ok": True, "letter": entry, "property": im, "leases": app.letter_state(pid)})
            if path == "/api/investments":
                return self._investments(body, mac)
            if path == "/api/deadlines":
                return self._json(*deadlines_change(app, body))
            if path == "/api/vat/form":
                return self._json(200, read_vat_form(app, body.get("file")))
            if path.startswith("/api/accounting/"):
                return self._buchhaltung(path, body)
            if path == "/api/warehouse":
                return self._warehouse(body)
            if path.startswith("/api/file/"):
                return self._datei(path, body, mac)
            if path == "/api/report/rebuild":
                ok, err = app.rebuild_report(wait=bool(body.get("wait")), grund="rebuild requested", rules=mac)
                return self._json(200, {"ok": ok, "text": err, "report": app.bericht_status()})
            if path == "/api/safety/mine":                   # the wrong sign-ins the page showed were yours: not told any more
                n = app.tries.mine(body.get("away"), body.get("at"))
                log.info("Wrong sign-ins confirmed as one's own: %d (%s), by %s", n, "other devices" if body.get("away") else "this Mac", self._remote())
                return self._json(200, {"ok": True})
            if path == "/api/backup":
                # a complete backup, encrypted with a password of its own (kept nowhere): at the Mac or from an added iPhone (Face ID)
                st = app.store.load("state.json", {}) or {}
                sich = {"kontor_backup": 1, "version": version(), "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
                        "config": app.config, "plan": app.plan_all(), "categories": categorize.load(app.store),
                        "history": st.get("history") or {}, "snapshots": st.get("snapshots") or {}, "depot_days": st.get("depot_days") or {},
                        "receipts": app.store.load("receipts.json", {}) or {}, "mm_history_src": app.store.load(MM_HISTORY_FILE, {}) or {},
                        "letters": app.store.load("letters.json", {}) or {}, "accounting": app.books.export(),
                        "made": {"items": made_file.items(app.store.load_shared(made_file.FILE, None))}}
                if mac:                                  # what the assistant was told to remember (saved conversations stay out): carried
                    sich["memory"] = app.assistant.memory.export()      # elsewhere only at the Mac itself -- a backup made on an iPhone goes without
                out = backup_encrypt(sich, str(body.get("password") or ""))
                app.backup_made(date.today())
                without = sich["accounting"].get("left_out") or 0
                log.info("Encrypted backup of all settings created%s", " (%d bookkeeping files only as read, not the file itself: too large together)" % without if without else "")
                if without:                              # (beside the encrypted part, for the page to say)
                    out["files_left_out"] = without
                return self._json(200, out)
            if path == "/api/backup/restore":
                if not mac:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                sich = body.get("backup") or {}
                if isinstance(sich, dict) and sich.get("kontor_backup_encrypted"):
                    sich = backup_decrypt(sich, str(body.get("password") or ""))
                plain_json(sich)                         # (what the file holds as any request: Unicode, not too deep)
                if not isinstance(sich, dict) or not sich.get("kontor_backup") or not isinstance(sich.get("config"), dict):
                    raise ValueError(tr("s_keine_kontor_sicherung"))
                check_file_version(sich)
                listened = (app.config.get("ui") or {}).get("bind") or "127.0.0.1"
                teile = restore_backup(app, sich, bool(body.get("with_receipts", True)))      # checked first, then written: whole or not at all
                left: dict = {}                          # notes that stayed out: forgotten since, or taken for credentials (how many -- told to the page)
                try:                                     # notes not there yet are added (marked as from a backup, told to the log of changes); nothing there is changed
                    if app.assistant.memory.merge(sich.get("memory"), left=left):
                        teile.append(tr("s_teil_gedaechtnis"))
                except Exception as e:                   # a file that cannot be written: the rest of the backup is restored all the same
                    log.warning("Backup: the assistant's memory not restored in full (%s)", type(e).__name__)
                app.backup_made(sich.get("created"))
                log.info("Backup restored: %s", ", ".join(teile))
                ok, err = app.rebuild_report(wait=bool(body.get("wait")), grund="backup restored") if app.ledger is not None else (False, None)
                narrower = ((app.config.get("ui") or {}).get("bind") or "127.0.0.1") != listened      # the backup says: only this Mac
                if narrower:
                    log.info("Backup: access only at this Mac from now on -- restarting")
                    app.request_restart()
                return self._json(200, {"ok": True, "parts": teile, "report": ok, "config": app.config, "restart": narrower and app.restart_allowed,
                                        "port": int((app.config.get("ui") or {}).get("port") or 8765), "instance": app.instance,
                                        "memory_left": {k: int(left.get(k) or 0) for k in ("forgotten", "secret")}})
            if path == "/api/reset":
                if not mac:
                    return self._json(403, {"error": tr("s_zuruecksetzen_nur_von_diesem_mac")})
                if self._wrong_password(body.get("password")):
                    return
                dateien = ["config.json", "plan.json", "state.json", "dataset.json", "cf-ids.json", "transactions.json", "categories.json", "receipts.json", RECEIPT_HINTS, "moneymoney-ledger.bin", "mm-history.json", "letters.json", hand_queue.FILE, hand_queue.FILE_ID, safety.FILE, made_file.FILE]
                if body.get("with_password"):
                    dateien.append("auth.json")
                with RECEIPT_INDEX:                                  # (no link of a receipt made in between brings the old index back)
                    receipt_rules.forget(app.store)
                    for name in dateien:
                        app.store.delete(name)
                for name in storage_names(app.data_dir):             # ... and a file once set aside as damaged (App.unlock)
                    if storage_damaged in name:
                        _remove_quietly(os.path.join(app.data_dir, name))
                with accounting.LOCK:
                    warehouse.forget(app.store)                      # the data warehouse: its key and settings
                app.books.forget_all()                               # the companies' bookkeeping files go with the data
                app.assistant.delete_chats(everything=True)          # ... and the saved conversations
                app.store.delete(assistant_mod.CHANGES_FILE)         # ... and the log of what the assistant changed
                app.store.delete(journal.FILE)                       # ... and what Kontor did
                app.assistant.memory.forget_all(quiet=True, reset=True)      # ... and what it was told to remember (nothing listed as forgotten: the list goes too)
                app.store.delete(assistant_mod.web_search.WEB_FILE)  # ... and your keys for the internet search (Tavily, Claude)
                if app.devices is not None:
                    app.devices.forget()                 # ... and the iPhones added (their passkeys work no more)
                app.assistant.forget()                   # the assistant is switched off with its settings: model, conversation and entries to take back end
                app.config = merged_config({})
                app.ledger, app.ledger_time, app.categories_raw, app.last_result, app.last_run_at, app.umsaetze = None, None, [], None, None, None
                app.tx_lists.clear()                     # (the transactions page's lists of them too, and what the searches made of them)
                with _QUICK_LOCK:                        # (one being made now: gone as well)
                    app._search_idx = app._quick_tx = app._quick_rec = None
                with _search_lock:                       # (what a search of the page makes now: too)
                    app._search_idx = None
                app.kept.clear()                         # ... and what was worked out from them
                forget_calculations()
                app.tries.forget()
                app.sessions.drop_all()
                app.demo_box.end()
                access.write_start(app.data_dir, app.config)      # the access as after a fresh setup (only this Mac) from the next start
                if body.get("with_password") and app.store.encrypted:
                    access.forget(app.store)             # the data key goes with the password (and every file it opened)
                log.warning("Program reset (%s); receipt files and log kept", ", ".join(dateien))
                return self._json(200, {"ok": True, "setup_again": bool(body.get("with_password"))}, self._set_cookie("", clear=True))
            if path == "/api/uninstall":
                if not mac:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                if self._wrong_password(body.get("password")):
                    return
                rep = app.uninstall(bool(body.get("program_folder", True)))
                if rep.get("error"):
                    return self._json(409, rep)
                app.sessions.drop_all()
                app.demo_box.end()                                       # its folder too (receipts uploaded in it are not encrypted)
                threading.Thread(target=app.uninstall_finish, daemon=True).start()        # the answer first, then the service goes
                return self._json(200, rep, self._set_cookie("", clear=True))
            if path == "/api/key/renew":
                # a new data key: everything re-encrypted, the old key gone only once all opens with the new one (only at the Mac)
                if not mac:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                if self._wrong_password(body.get("password")):
                    return
                try:
                    n = app.hand.anew(lambda: access.renew(app.store, str(body.get("password") or "")))
                except StoreError as e:
                    return self._json(409, {"error": str(e)})
                return self._json(200, {"ok": True, "files": n, "left": list(app.store.renew_left)})      # left: no key opens them (damaged) -- they stay as they are
            if path == "/api/storage/notice":
                # "a file was damaged and set aside" (App.unlock): read and closed -- the file itself stays where it is
                if not mac:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                app.store.update("state.json", lambda cur: cur.pop(DAMAGED_KEY, None), {})
                return self._json(200, {"ok": True})
            if path == "/api/remote":
                return self._remote_setup(body, mac)
            if path == "/api/quit":                         # Kontor beenden: everything ends, a small page waits until it is opened
                if not mac:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                why = app.quit_soon()
                if why:
                    return self._json(409, {"error": why})
                return self._json(200, {"ok": True, "busy": app.quit_busy()})
            if path == "/api/mac-app/open":                 # Kontor's own app on this Mac: built if needed, then opened
                if not mac:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                if mac_app.ready():
                    return self._json(200, {"ok": mac_app.open_app(), "mac_app": mac_app.state()})
                threading.Thread(target=lambda: mac_app.build() == "ok" and mac_app.open_app(), name="kontor-mac-app", daemon=True).start()
                return self._json(200, {"ok": True, "mac_app": dict(mac_app.state(), building=True)})
            if path == "/api/timemachine-exclusion":
                if not mac:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                ok, text = timemachine_set(bool(body.get("exclude")), app.data_dir)
                app.mac_safety(anew=True)
                return self._json(200, {"ok": ok, "text": text, "status": timemachine_status(app.data_dir)})
            return self._json(404, {"error": "unknown"})

        def _remote_setup(self, body: dict, local: bool):
            """Zugriff vom iPhone ein-/ausschalten und fein einstellen -- nur am Mac."""
            import tls_cert
            if not local:
                return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
            aktion = body.get("action")
            # what the action sets under "ui": found out first -- Tailscale may take minutes over a certificate --, then the
            # settings are read, changed and saved in one go (RULES_LOCK): nothing saved meanwhile is lost
            change: Dict[str, Any] = {}
            neustart = False
            if aktion == "settings":
                change = {k: bool(body[k]) for k in ("offline_copy",) if k in body}          # (who may change: each device, /api/devices/set)
                if isinstance(body.get("passkey_only"), bool) and app.devices is not None:
                    # switched on only while an iPhone is added (what is on stays on without one); switched off: always
                    if body["passkey_only"] and not app.devices.passkey_only() and not app.devices.all():
                        raise ValueError(tr("s_pk_nur_ohne_geraet"))
                    app.devices.set_passkey_only(body["passkey_only"])      # (beside the devices: never in a backup)
            elif aktion == "enable":                 # Zertifikat ueber Tailscale, Adresse = Tailscale-Adresse des Macs
                try:
                    r = tls_cert.setup(app.config, app.data_dir)
                except Exception as e:
                    log.warning("Remote access: certificate not available: %s", e)
                    return self._json(200, {"ok": False, "text": str(e), "tailscale": app.tailscale(fresh=True)})
                change = {"tls_cert": r["ui"]["tls_cert"], "tls_key": r["ui"]["tls_key"], "bind": r["ip"]}
                neustart = True
            elif aktion == "enable_http":            # ohne Zertifikat (nur ueber Tailscale verschluesselt, keine Offline-Ansicht)
                st = app.tailscale(fresh=True)
                if not st.get("connected") or not st.get("ip"):
                    return self._json(200, {"ok": False, "text": tr("s_tailscale_ist_nicht_verbunden_kein"), "tailscale": st})
                change = {"bind": st["ip"], "tls_cert": "", "tls_key": ""}
                neustart = True
            elif aktion == "disable":
                change = {"bind": "127.0.0.1"}
                neustart = True
            else:
                raise ValueError(tr("s_unbekannte_aktion"))
            with RULES_LOCK:
                cfg = copy.deepcopy(app.config)
                cfg.setdefault("ui", {}).update(change)
                app.save_config(cfg)
            log.info("Remote access settings changed: %s", aktion)
            if neustart:
                app.request_restart()
            return self._json(200, {"ok": True, "restart": neustart and app.restart_allowed, "instance": app.instance, "info": app.remote_info()})

        def _buchhaltung(self, path: str, body: dict):
            """The bookkeeping files of the companies (accounting.Books): one added, what you say about one, one deleted."""
            text = lambda k: str(body.get(k) or "") if body.get(k) is None or isinstance(body.get(k), str) else "?"
            fid = text("id")
            if path in ("/api/accounting/upload", "/api/accounting/update", "/api/accounting/arrange") and (not path.endswith("update") or body.get("area") is not None) and text("area") not in accounting_areas(app):
                raise ValueError(tr("s_bu_gesellschaft"))
            if path == "/api/accounting/upload":
                try:
                    data = base64.b64decode(str(body.get("file") or ""), validate=True)
                except (binascii.Error, ValueError):
                    raise ValueError(tr("s_dateiinhalt_unlesbar"))
                try:
                    e = app.books.add(text("area"), text("name"), data, text("kind"), text("from"), text("to"))
                except receipt_text.TextUnavailable as err:
                    raise ValueError(str(err))
                log.info("Bookkeeping file stored (%s, %s, %d KB)", e["sum"]["kind"] or "kind unknown", os.path.splitext(e["name"])[1].lower(), len(data) // 1024)
                fid = e["id"]
            elif path == "/api/accounting/update":
                if not isinstance(body.get("fixes", {}), (dict, type(None))):
                    raise ValueError(tr("s_bu_angabe"))
                app.books.change(fid, *(None if body.get(k) is None else text(k) for k in ("kind", "from", "to", "area")), fixes=accounting.fixes_in(body.get("fixes")))
                log.info("Bookkeeping file changed: %s", ", ".join(k for k in ("kind", "from", "to", "area", "fixes") if body.get(k) is not None) or "nothing")
            elif path == "/api/accounting/arrange":         # which chart of accounts, which item an account belongs to, when the business year begins
                own, begins, first = body.get("own"), body.get("begins"), body.get("first")
                if first not in (None, "", accounting.WAREHOUSE):
                    raise ValueError(tr("s_bu_angabe"))
                if (body.get("chart") is not None and body["chart"] not in ("",) + accounting.skr.CHARTS) or not isinstance(own if own is not None else {}, dict) or not (begins is None or type(begins) is int and 0 <= begins <= 12):
                    raise ValueError(tr("s_bu_angabe"))
                app.books.arrange(text("area"), body.get("chart"), own, begins, first)
                log.info("Bookkeeping: %s set for a company", "whether its files or the data warehouse count" if first is not None else "its chart of accounts" if body.get("chart") is not None else "the start of its business year" if begins is not None else "the items of %d account(s)" % len(own or {}))
                self._values_follow()
                return self._json(200, dict(accounting_statement(app, text("area"), text("to")) or {}, ok=True))
            elif path == "/api/accounting/delete":
                app.books.remove(fid)
                log.info("Bookkeeping file deleted, with everything read from it")
                self._values_follow()
                return self._json(200, dict(accounting_state(app), ok=True, local=True))
            else:
                return self._json(404, {"error": "unknown"})
            self._values_follow()
            return self._json(200, dict(accounting_state(app), ok=True, local=True, id=fid, file=accounting.view(app.books.of(fid), app.books.read(fid))))

        def _values_follow(self) -> None:
            """The files say something else: where a company is valued by its EBITDA, the figures are worked out anew (what its rule books, at the
            next sync)."""
            if app.ledger is not None and any(valuation.method(c) == "ebitda" for c in valuation.chosen(app.config)):
                app.request_rebuild("bookkeeping files")

        def _warehouse(self, body: dict):
            """The data warehouse set up at the Mac (MAC_ONLY): settings, the key file taken or everything forgotten, a fetch asked for."""
            action = body.get("action")
            try:
                if action == "key" and isinstance(body.get("file"), str):
                    warehouse.take_key(app.store, body["file"])
                    log.info("Data warehouse: key saved")
                elif action == "set" and isinstance(body.get("settings"), dict):
                    given, was, here = body["settings"], warehouse.settings(app.store)["areas"], accounting_areas(app)
                    if isinstance(given.get("areas"), dict):
                        if not set(given["areas"]) <= set(here) | set(was):
                            raise warehouse.Failed("setting", "areas")
                        given = dict(given, areas={a: g for a, g in given["areas"].items() if a in here})          # (one that is no company any more goes)
                    with accounting.LOCK:
                        warehouse.change(app.store, given)
                        # another company assigned: the lists of the one before count no longer
                        of = warehouse.origins(warehouse.settings(app.store))
                        app.books.fetched([], {a: of[a] for a, g in warehouse.settings(app.store)["areas"].items() if "areas" in given and was.get(a) != g})
                    if "areas" in given:
                        self._values_follow()
                    log.info("Data warehouse: settings changed (%s)", ", ".join(sorted(given)))
                elif action == "forget":
                    with accounting.LOCK:
                        warehouse.forget(app.store)
                    log.info("Data warehouse: key and settings deleted")
                elif action == "bookings":
                    area, no, to = (body.get(k) for k in ("area", "no", "to"))
                    if not (isinstance(area, str) and isinstance(no, str) and re.fullmatch(r"[0-9]{1,9}", no) and no.strip("0") and isinstance(to, str) and warehouse.MONTH_RE.fullmatch(to)):
                        raise warehouse.Failed("incomplete")
                    return self._json(200, {"bookings": app.warehouse_bookings(area, no, to), "ok": True})
                elif action == "fetch":
                    if not app.warehouse_soon(by_hand=True) and not app._warehouse_busy:
                        raise warehouse.Failed("incomplete")
                else:
                    return self._json(400, {"error": tr("s_dwh_inside")})
            except warehouse.Failed as e:
                raise ValueError(warehouse_text(e.code, e.about))
            return self._json(200, dict(warehouse_state(app), ok=True))

        def _belege(self, path: str, body: dict, local: bool):
            bl = Belege(app.store, app.config)
            # Der Belegordner wird erst nach Rueckfrage angelegt (einmalig; ein in den Einstellungen gewaehlter Ordner gilt als bestaetigt)
            if path in ("/api/receipts/upload", "/api/receipts/open", "/api/receipts/export", "/api/receipts/tax-package") and not os.path.isdir(bl.folder):
                bcfg = app.config.get("receipts") or {}
                if body.get("create_folder"):
                    with RULES_LOCK:
                        cfg = copy.deepcopy(app.config)
                        cfg.setdefault("receipts", {})["folder_confirmed"] = True
                        app.save_config(cfg)
                elif not bcfg.get("folder_confirmed"):
                    return self._json(409, {"error": tr("s_der_belegordner_s_existiert_noch") % bl.folder, "confirm_folder": True, "folder": bl.folder})
            ums = {t["id"]: t for t in (app.umsatzliste())}
            ds = app.store.load_shared("dataset.json", {}) or {}
            names = {k["uuid"]: k["name"] for k in ds.get("accounts", [])}
            names.update(ds.get("area_names") or {})

            def tx_of(body):
                return receipt_tx(app, body.get("tx_id"), ums)

            def txs_of(body):
                """tx_ids: one file for several transactions (a selection on the page) -- each must be one Kontor holds, else
                nothing is linked; None: one transaction (tx_id) as before."""
                if body.get("tx_ids") is None:
                    return None
                ids = id_list(body.get("tx_ids"))
                if not ids:
                    raise ValueError(tr("s_keine_umsaetze_angegeben"))
                if len(ids) > 2000:
                    raise ValueError(tr("s_hoechstens_2000"))
                return [receipt_tx(app, i, ums) for i in ids]

            if path == "/api/receipts/upload":
                try:
                    data = base64.b64decode(str(body.get("content") or ""), validate=True)
                except Exception:
                    raise ValueError(tr("s_dateiinhalt_unlesbar"))
                txs = txs_of(body)
                if txs is None:
                    e = bl.add_bytes(tx_of(body), str(body.get("file_name") or "Beleg"), data, str(body.get("note") or ""))
                    got = [e]
                else:
                    got = bl.add_bytes_to(txs, str(body.get("file_name") or "Beleg"), data, str(body.get("note") or ""))
                # linked in Kontor only -- a receipt's path is never written into MoneyMoney (decided 22.11.2026)
                log.info("Receipt %s (%d KB)%s", "linked to the same file in the folder" if got[0].get("same") else "stored", len(data) // 1024,
                         ", linked to %d transactions" % len(got) if len(got) > 1 else "")
                app.read_receipts_later()
                return self._json(200, {"ok": True, "entry": got[0], **({"entries": got} if txs is not None else {})})
            if path == "/api/receipts/link":
                if body.get("external") and not local:            # a file outside the receipts folder: only chosen at the Mac
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                txs, where, note = txs_of(body), str(body.get("path") or ""), str(body.get("note") or "")
                if txs is not None:
                    got = [dict(e, status=file_status(e["path"])) if e.get("external") else e for e in bl.link_many(txs, where, bool(body.get("external")), note)]
                    return self._json(200, {"ok": True, "entry": got[0], "entries": got})
                if body.get("external"):
                    e = dict(bl.link_external(tx_of(body), where, note))
                    e["status"] = file_status(e["path"])
                else:
                    e = bl.link_existing(tx_of(body), where, note)
                return self._json(200, {"ok": True, "entry": e})
            if path == "/api/receipts/remove":
                was = next((dict(x) for x in bl.entries() if x.get("id") == body.get("id")), None)
                ok = bl.remove(str(body.get("id") or ""), bool(body.get("delete_file")))
                if ok:
                    app.note_receipt_back(was)
                return self._json(200, {"ok": ok})
            if path == "/api/receipts/update":
                if "items" in body:                      # several at once: their kind and invoice date (the tax page's proposals taken)
                    return self._json(200, {"ok": True, "changed": bl.update_many(body.get("items"))})
                fields = {k: v for k, v in body.items() if k in ("note", "name", "date", "amount", "kind", "invoice_date")}
                if "tx_id" in body:
                    t = tx_of(body)
                    fields.update({"tx_id": t["id"], "account": t["account"], "entity": t["entity"]} if t else {"tx_id": None})
                was = next((dict(x) for x in bl.entries() if x.get("id") == body.get("id")), None)
                e = bl.update(str(body.get("id") or ""), **fields)
                if e is not None and "tx_id" in fields and was is not None and was.get("tx_id") != e.get("tx_id"):
                    app.note_receipt_back(was)
                return self._json(200, {"ok": e is not None, "entry": e})
            if path == "/api/receipts/open":
                if not local:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                err = bl.ensure_folder()
                if err:
                    return self._json(500, {"error": err})
                target = bl.folder
                if body.get("path"):
                    cand = os.path.normpath(os.path.join(bl.folder, str(body["path"])))
                    if cand.startswith(os.path.normpath(bl.folder) + os.sep) and os.path.exists(cand):
                        target = cand
                    elif os.path.isabs(str(body["path"])) and os.path.exists(str(body["path"])):
                        target = os.path.normpath(str(body["path"]))
                if sys.platform != "darwin":
                    return self._json(400, {"error": tr("s_oeffnen_im_finder_nur_unter")})
                show_in_finder(target)
                return self._json(200, {"ok": True})
            if path == "/api/receipts/export":          # a year (and an area), or the receipts of the transactions chosen
                pick = id_list(body.get("tx_ids")) if body.get("tx_ids") is not None else None
                target = bl.export_zip(str(body.get("year") or "").strip() or None, str(body.get("entity") or "") or None, names, pick)
                if local and sys.platform == "darwin":
                    show_in_finder(target, select=True)
                log.info("Receipt export created")
                return self._json(200, {"ok": True, "file": target})
            if path == "/api/receipts/tax-package":     # the package for the tax advisor: overview and receipts chosen (Steuer → Steuerberater)
                target = tax_package_file(app, body)
                if local and sys.platform == "darwin":
                    show_in_finder(target, select=True)
                log.info("Tax package created")
                return self._json(200, {"ok": True, "file": target})
            return self._json(404, {"error": "unknown"})

        def _historie_set(self, body: dict) -> dict:
            acc = app.ledger.accounts.get(str(body.get("account") or "")) if app.ledger is not None else None
            if acc is not None and acc.group:            # a group of accounts has no balances of its own
                raise ValueError(tr("s_verlauf_nur_konto"))
            return account_history_set(app, body)

        def _historie_import(self, body: dict) -> dict:
            """Saldenverlauf aus CSV-Text oder Datei (CSV/XLSX): Langformat (Datum, Konto, Saldo), Matrix oder transponiert.
            Vorschau mit Kontovorschlaegen; 'zuordnung' (Tabellenname -> Kontoreferenz) und 'uebernehmen' schreiben die Werte."""
            konto = str(body.get("account") or "")
            mapping = body.get("assignment") or {}
            hints: List[str] = []
            if body.get("file"):
                try:
                    raw = base64.b64decode(str(body["file"]))
                except (binascii.Error, ValueError):
                    raise ValueError(tr("s_dateiinhalt_unlesbar"))
                if len(raw) > 30 * 1024 * 1024:
                    raise ValueError(tr("s_datei_zu_gross_max_30"))
                parsed, hints = history_import.balances_from_file(str(body.get("name") or ""), raw)
            else:
                parsed = _parse_balance_csv(str(body.get("csv") or ""))
            if not parsed:
                raise ValueError(tr("s_keine_werte_erkannt_erwartet_datum"))
            konten = {k["name"]: k["uuid"] for k in (app.store.load_shared("dataset.json", {}) or {}).get("accounts", []) if not k["group"]}
            if app.ledger is not None:
                konten.update({a.name: a.uuid for a in app.ledger.accounts.values() if not a.group})
            uuid_name = {v: k for k, v in konten.items()}
            preview = []
            assign: Dict[str, Dict[str, float]] = {}
            if konto and konto not in uuid_name:           # balances go to single accounts only (never accounts you combined)
                raise ValueError(tr("s_verlauf_nicht_zusammengefasst" if is_combination(konto) else "s_verlauf_nur_konto"))
            for name, months in sorted(parsed.items()):
                if konto and (name == "" or len(parsed) == 1):
                    target = konto
                elif name in mapping:
                    target = (mapping.get(name) or "").split("|", 1)[0].strip() or None
                else:
                    target = konten.get(name) or history_import.match_account(name, konten)
                if target not in uuid_name:
                    target = None
                preview.append({"name": name or tr("s_ohne_konto"), "uuid": target, "account": uuid_name.get(target or "", ""), "count": len(months), "date_from": min(months), "date_to": max(months),
                                "certain": bool(name in konten or name in mapping or (konto and (name == "" or len(parsed) == 1)))})
                if target:
                    assign.setdefault(target, {}).update(months)
            if not body.get("take_over"):
                return {"ok": True, "preview": preview, "hints": hints}
            total = 0

            def _apply(st):
                nonlocal total
                h = st.setdefault("history", {})
                for uuid, months in assign.items():
                    if body.get("gaps_only"):
                        months = {mk: v for mk, v in months.items() if mk not in (h.get(uuid) or {})}
                    h.setdefault(uuid, {}).update(months)
                    total += len(months)
            app.store.update("state.json", _apply, {})
            # importierte Werte sollen gelten -> diese Konten auf "Kontostaende" stellen
            with RULES_LOCK:
                cfg = copy.deepcopy(app.config)
                vc = cfg.setdefault("balance", {}).setdefault("history_source", {})
                umgestellt = 0
                for uuid in assign:
                    if not any(k.split("|", 1)[0].strip() == uuid and v == "balances" for k, v in vc.items()):
                        for k in [k for k in vc if k.split("|", 1)[0].strip() == uuid]:
                            vc.pop(k)
                        vc["%s | %s" % (uuid, uuid_name.get(uuid, ""))] = "balances"
                        umgestellt += 1
                if umgestellt:
                    app.save_config(cfg)
            ok, err = app.rebuild_report(wait=bool(body.get("wait")), grund="history import")
            log.info("History import: %d values for %d accounts", total, len(assign))
            return {"ok": True, "taken_over": total, "accounts": len(assign), "switched": umgestellt, "report": ok, "text": err, "preview": preview, "hints": hints}

        def _kategorien(self, path: str, body: dict, local: bool):
            if path == "/api/categories/assign":
                # your assignment goes into MoneyMoney (only categories that exist there); at the Mac right away, from
                # elsewhere at the next sync at the Mac -- until then it waits in Kontor and counts already
                ids = id_list(body.get("ids"))
                return self._json(200, assign_categories(app, ids, categorize.norm_cat(str(body.get("category") or "")),
                                                         "overwrite" if body.get("mode") == "overwrite" else "auto", local,
                                                         body.get("confirmed") if isinstance(body.get("confirmed"), dict) else None, bool(body.get("wait")),
                                                         replace=body.get("replace") is True, background=body.get("background") is True))
            if path == "/api/categories/doubts":
                # categories you looked at and that are right as they are ("Passt so"): not doubted again while they keep them
                got = body.get("ok") if isinstance(body.get("ok"), list) else []
                ids = {int(x) for x in got[:2000] if isinstance(x, (int, str)) and str(x).lstrip("-").isdigit()}
                if ids and app.ledger is not None:
                    with categorize.LOCK:
                        kat = categorize.load(app.store)
                        mine = dict(kat.get("doubt_ok") or {})
                        for t in app.ledger.txs:
                            if t.id in ids:
                                cat = categorize.effective(kat, t)[0]
                                if cat:
                                    mine.pop(str(t.id), None)          # (said again: the newest, the last to go)
                                    mine[str(t.id)] = cat
                        kat["doubt_ok"] = dict(list(mine.items())[-categorize.DOUBT_OK_MAX:])
                        categorize.save(app.store, kat)
                # payments that stand out you looked at ("In Ordnung"): only ones shown -- not told of again (what they rest on is in the key)
                keys = {x for x in (body.get("payments_ok") if isinstance(body.get("payments_ok"), list) else [])[:2000] if isinstance(x, str)}
                keys &= {f["key"] for f in payments_unusual(app)} if keys else set()
                if keys:
                    with categorize.LOCK:
                        kat = categorize.load(app.store)
                        mine = dict(kat.get("payment_ok") or {})
                        mine.update({k: date.today().isoformat() for k in sorted(keys)})
                        kat["payment_ok"] = dict(list(mine.items())[-categorize.DOUBT_OK_MAX:])
                        categorize.save(app.store, kat)
                return self._json(200, {"ok": True})
            if path == "/api/categories/rules":
                # a rule Kontor runs itself, confirmed, switched, let go on or removed (App.rule_change)
                if not local:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                return self._json(200, app.rule_change(body))
            if path == "/api/categories/proposals":
                # a rule proposal you took over into MoneyMoney (or do not want): not shown again
                key = str(body.get("done_items") or "")
                if key:
                    with categorize.LOCK:
                        kat = categorize.load(app.store)
                        kat["rule_done"] = sorted(set(kat.get("rule_done") or []) | {key})[-500:]
                        categorize.save(app.store, kat)
                return self._json(200, {"ok": True})
            if path == "/api/categories/positions":
                # your cash flow positions for MoneyMoney's categories (settings: kapitalfluss), then the report anew
                shown = body.get("shown")                      # the categories the page showed, by their ids: these are looked at now
                if shown is not None and (not isinstance(shown, list) or not all(isinstance(x, str) for x in shown)):
                    raise ValueError(tr("s_ungueltige_anfrage_s") % "shown")
                with RULES_LOCK:                               # read, changed and saved in one go: nothing saved meanwhile is lost
                    try:
                        cfg = save_positions(app.config, body, app.ledger)
                    except KeyError as e:
                        return self._json(400, {"error": str(e).strip("'\"")})
                    # only taken over as they stand (the setup's "Weiter"): no figure changes, no new report
                    same = ({k: v for k, v in (cfg.get("cashflow") or {}).items() if k != "positions_confirmed"}
                            == {k: v for k, v in (app.config.get("cashflow") or {}).items() if k != "positions_confirmed"})
                    app.save_config(cfg)
                if body.get("confirmed") is True:
                    app.see_categories(shown)
                ok, err = app.rebuild_report(wait=bool(body.get("wait")), grund="cash flow positions") if app.ledger is not None and not same else (False, None)
                log.info("Cash flow positions saved: %d chosen", len(app.config["cashflow"].get("positions") or {}))
                return self._json(200, {"ok": True, "report": ok, "config": app.config, "categories_new": len(app.categories_new())})
            if path == "/api/categories/areas":
                # the areas you categorise and the period (from, to: days, "" open; the rest is left out under Kategorisieren and
                # its counts -- the cash flow estimates it as before) -- areas or period, or both; the period always as a pair
                ohne, per = body.get("without"), body.get("period")
                if ohne is None and per is None:
                    raise ValueError(tr("s_ungueltige_anfrage_s") % "without")
                if ohne is not None and (not isinstance(ohne, list) or not all(isinstance(x, str) for x in ohne)):
                    raise ValueError(tr("s_ungueltige_anfrage_s") % "without")
                if per is not None:
                    if not isinstance(per, dict) or not all(isinstance(per.get(k), str) for k in ("from", "to")):
                        raise ValueError(tr("s_ungueltige_anfrage_s") % "period")
                    try:
                        per = {k: date.fromisoformat(per[k]).isoformat() if per[k] else "" for k in ("from", "to")}
                    except ValueError:
                        raise ValueError(tr("s_datum_ungueltig"))
                    if per["from"] and per["to"] and per["from"] > per["to"]:
                        raise ValueError(tr("s_zeitraum_verkehrt"))
                with RULES_LOCK:
                    cfg = copy.deepcopy(app.config)
                    if ohne is not None:
                        cfg["assign_without"] = sorted(set(ohne))
                    if per is not None:
                        cfg["assign_from"], cfg["assign_to"] = per["from"], per["to"]
                    app.save_config(cfg)
                ok, _err = app.rebuild_report(wait=bool(body.get("wait")), grund="assigning") if app.ledger is not None else (False, None)
                return self._json(200, {"ok": True, "report": ok, "config": app.config})
            if path == "/api/categories/conflicts":
                # a conflict solved -- MoneyMoney's category stays ("mm"), or yours goes in instead ("mine": only over exactly the
                # category the list showed, read fresh just before; at the Mac or from an added iPhone with Face ID)
                if not local:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                ids = id_list(body.get("ids"))
                if not ids:
                    raise ValueError(tr("s_keine_umsaetze_angegeben"))
                if len(ids) > 2000:
                    raise ValueError(tr("s_hoechstens_2000"))
                take = body.get("take")
                if take not in ("mm", "mine"):
                    raise ValueError(tr("s_konflikt_wahl"))
                res = resolve_conflicts(app, ids, take, local, body.get("confirmed") if isinstance(body.get("confirmed"), dict) else {},
                                        background=body.get("background") is True)
                return self._json(200, res)
            if path == "/api/categories/undo":
                # what Kontor entered in MoneyMoney, taken back (at the Mac or from an added iPhone with Face ID): the category that was there before -- only where
                # MoneyMoney still shows the one Kontor entered and the transaction is unchanged; it waits like any change of yours. withdraw: a change of
                # yours that still waits, dropped (nothing was written for it)
                if not local:
                    return self._json(403, {"error": tr("s_nur_von_diesem_mac_aus")})
                ids, back = id_list(body.get("ids")), id_list(body.get("withdraw"))
                if not ids and not back:
                    raise ValueError(tr("s_keine_umsaetze_angegeben"))
                if len(ids) + len(back) > 2000:
                    raise ValueError(tr("s_hoechstens_2000"))
                res = undo_written(app, ids, back, background=body.get("background") is True)
                ok, err = app.rebuild_report(wait=bool(body.get("wait")), grund="categories taken back") if res["queued"] or res["withdrawn"] else (False, None)
                return self._json(200, dict(res, ok=True, report=ok, text=err))
            return self._json(404, {"error": "unknown"})

        @staticmethod
        def _holds(item: dict) -> Tuple[List[str], List[str]]:
            """The accounts an investment or property names: what holds its worth, what it owes (refs)."""
            ok = lambda r: isinstance(r, str) and r.strip()
            worth = [r for r in [item.get("property_account")] + list(item.get("accounts") or []) if ok(r)]
            owes = [r for r in list((item.get("loan_accounts") or {}).values()) + list(item.get("loans") or []) if ok(r)]
            return worth, owes

        def _parts(self, cfg: dict, body: dict, item: dict, me: str, was: Optional[List[str]] = None) -> None:
            """What an investment is made of, as sent (only the fields sent): the accounts that hold its worth, its loans -- each
            an account MoneyMoney knows, not a group, in no other investment or property -- and its categories (texts). A
            property's account and loan accounts (already set on `item`; `was`: the refs it named before) are held to the same.
            Only what is new is held to it: a clash from before (a hand-edited configuration) does not stop another change.
            ValueError names what does not pass; nothing is set then."""
            got = {}
            for f in ("accounts", "loans", "categories"):
                if f not in body:
                    continue
                v = body[f]
                if not isinstance(v, list) or not all(isinstance(x, str) for x in v) or len(v) > 200:
                    raise ValueError(tr("s_investition_liste_ungueltig"))
                got[f] = list(dict.fromkeys(x.strip() for x in v if x.strip() and len(x) <= 500))
            uid = lambda ref: str(ref).split("|")[0].strip()
            before = {uid(r) for r in (was if was is not None else sum(self._holds(item), []))}
            worth, owes = self._holds(dict(item, **got))
            new = [r for r in worth + owes if uid(r) not in before]
            led = app.ledger
            for ref in new:
                if led is not None:
                    try:
                        a = led.resolve(ref)
                    except KeyError:
                        raise ValueError(tr("s_konto_s_nicht_gefunden") % ref.split("|")[-1].strip())
                    if a.group:
                        raise ValueError(tr("s_investition_keine_gruppe") % a.name)
            # each account in one investment only: its worth or debt counted twice would be counted twice in the sums
            held = {}
            for im in cfg.get("real_estate") or []:
                if isinstance(im, dict) and "property:%s" % im.get("id") != me:
                    held.update({uid(r): str(im.get("name") or "") for r in sum(self._holds(im), [])})
            for iv in cfg.get("investments") or []:
                if isinstance(iv, dict) and "investment:%s" % iv.get("id") != me:
                    held.update({uid(r): str(iv.get("name") or "") for r in sum(self._holds(iv), [])})
            for ref in new:
                if uid(ref) in held:
                    raise ValueError(tr("s_konto_gehoert_zu") % (ref.split("|")[-1].strip(), held[uid(ref)]))
            if {uid(r) for r in new} & set(map(uid, worth)) & set(map(uid, owes)):
                raise ValueError(tr("s_investition_wert_und_darlehen"))
            item.update(got)

        def _docs_found(self, key: str, owner: dict, changes: Dict[str, dict]) -> None:
            """Linked documents found again (doc_links.locate: moved, renamed, saved anew -- a new path, what the file is now):
            kept in the settings as they are now -- only these values of these documents, whoever asked (nobody chooses the
            file: it is the one linked). Paths never in the log."""
            changes = {k: v for k, v in changes.items() if v}
            if not changes:
                return
            with RULES_LOCK:                                  # (as every saving that must lose nothing changed meanwhile)
                cfg = copy.deepcopy(app.config)
                own = next((x for x in cfg.get(key) or [] if isinstance(x, dict) and str(x.get("id")) == str(owner.get("id"))), None)
                n = 0
                for d in (own or {}).get("documents") or []:
                    if isinstance(d, dict) and str(d.get("id")) in changes:
                        d.update({k: v for k, v in changes[str(d.get("id"))].items() if k in doc_links.SAME + ("path", "sha")})
                        n += 1
                if n:
                    app.save_config(cfg)
            if n:
                log.info("Linked documents: %d brought up to date (moved, renamed or saved anew)", n)

        def _doc_file(self, body: dict, local: bool):
            """The file a document is to link ("doc_add"), looked at before the settings are read (_docs_change: the search
            from an iPhone and the content's SHA-256 take their time) -- only a file that exists (single files, never a
            folder: the folders on the Mac may change, Kontor does not depend on them). At the Mac by its path; from an added
            iPhone (with Face ID, _remote_check) never by a path: only a file it has itself -- its name, size and SHA-256 --,
            the same one found on this Mac (doc_links.find_same: in iCloud Drive both hold it). (None, the document without
            its id) or (the refusal: status, text; None)."""
            if not local:
                if "path" in body or not doc_links.name_ok(body.get("name")):          # a path on the Mac: only set there
                    return (403, tr("s_dateizugriff_nur_von_diesem_mac")), None
                pfad = doc_links.find_same(body.get("name"), body.get("size"), str(body.get("sha") or "").lower(), app.store.data_dir)
                if pfad is None:
                    return (404, tr("s_dokument_am_mac_nicht_gefunden")), None
            else:
                pfad = os.path.expanduser(str(body.get("path") or ""))
            if pfad and os.path.isdir(pfad) and os.path.splitext(pfad.rstrip("/"))[1].lower() not in (".pages", ".numbers", ".key"):
                return (400, tr("s_nur_einzelne_dateien")), None
            if not pfad or file_status(pfad) == "lacking":
                return (400, tr("s_datei_nicht_gefunden_s") % ("" if not local else pfad)), None
            doc = {"title": str(body.get("title") or os.path.basename(pfad))[:200], "path": pfad, "kind": str(body.get("kind") or "")[:80],
                   "added": datetime.now().strftime("%Y-%m-%d %H:%M")}
            full = doc_links.file_ok(pfad, app.store.data_dir)
            if full:                                          # what finds it again when it is moved (doc_links.locate)
                try:
                    doc.update(doc_links.identity(full))
                except OSError:
                    pass
                data = None if doc_links.dataless(full) else doc_links.read(full)        # (one still in iCloud: not loaded for this)
                if data is not None:
                    doc["sha"] = doc_links.digest(data)
            return None, doc

        def _docs_change(self, key: str, body: dict, local: bool, answer: str, missing: str):
            """A document of an investment (config key: "real_estate", "investments") linked ("doc_add", the file looked at
            first: _doc_file) or no longer ("doc_remove"): the settings then read, changed and saved in one go (RULES_LOCK) --
            nothing saved meanwhile is lost (the search from an iPhone takes its time: a copy read before it was saved whole
            after it); a refusal saves nothing. No figure depends on documents: no report made anew."""
            act = str(body.get("action") or "")
            mine = lambda cfg: next((x for x in cfg.get(key) or [] if isinstance(x, dict) and str(x.get("id")) == str(body.get("id"))), None)
            if mine(app.config) is None:
                return self._json(404, {"error": missing})
            doc = None
            if act == "doc_add":
                fail, doc = self._doc_file(body, local)
                if fail:
                    return self._json(fail[0], {"error": fail[1]})
            with RULES_LOCK:
                cfg = copy.deepcopy(app.config)
                owner = mine(cfg)
                if owner is None:                             # (deleted meanwhile)
                    return self._json(404, {"error": missing})
                if doc is not None:
                    taken = {str(x.get("id")) for x in owner.get("documents") or [] if isinstance(x, dict)}
                    n = int(datetime.now().timestamp() * 1000 % 10 ** 9)
                    while "d%d" % n in taken:                 # (two links within the same millisecond: each its own id)
                        n += 1
                    owner.setdefault("documents", []).append(dict({"id": "d%d" % n}, **doc))
                else:
                    owner["documents"] = [d for d in owner.get("documents") or [] if not isinstance(d, dict) or str(d.get("id")) != str(body.get("document_id"))]
                app.save_config(cfg)
            log.info("%s %s: %s", "Property" if key == "real_estate" else "Investment", owner.get("id"), act)
            return self._json(200, {"ok": True, answer: owner})

        def _investments(self, body: dict, local: bool = True):
            """Your investments other than properties (config "investments", investments.py): create, change, delete, its
            documents linked (_docs_change: at the Mac by its path, from an iPhone a file it has) or no longer; and a
            participation not listed on its own (hide) or again (show)."""
            if str(body.get("action") or "") in ("doc_add", "doc_remove"):
                return self._docs_change("investments", body, local, "investment", tr("s_investition_nicht_gefunden"))
            return self._changed(lambda: self._investment_change(body), body, "investments")

        def _changed(self, change: Callable[[], Tuple[int, dict, bool]], body: dict, why: str):
            """A change of the settings from a page: read, changed and saved in one go (RULES_LOCK: nothing another window, a sync or
            the assistant saves meanwhile is lost), the report and the answer after it. change: (status, answer, whether it saved)."""
            with RULES_LOCK:
                code, out, saved = change()
            if saved:
                out["report"] = app.rebuild_report(wait=bool(body.get("wait")), grund=why)[0] if app.ledger is not None else False
            return self._json(code, out)

        def _investment_change(self, body: dict) -> Tuple[int, dict, bool]:
            """_investments, within the lock."""
            cfg = copy.deepcopy(app.config)
            lst = cfg.setdefault("investments", [])
            act = str(body.get("action") or "")
            iv = next((x for x in lst if isinstance(x, dict) and str(x.get("id")) == str(body.get("id"))), None)
            areas = {str(b["id"]) for b in bereiche_for(app.ledger, cfg)} if app.ledger is not None else None
            if act in ("hide", "show"):
                ref = body.get("account")
                if not isinstance(ref, str) or not ref.split("|")[0].strip() or len(ref) > 500:
                    return 400, {"error": tr("s_investition_liste_ungueltig")}, False
                u = ref.split("|")[0].strip()
                if act == "hide" and app.ledger is not None:          # (hidden: an account MoneyMoney knows -- shown again: any)
                    try:
                        if app.ledger.resolve(ref).group:
                            return 400, {"error": tr("s_investition_keine_gruppe") % ref.split("|")[-1].strip()}, False
                    except KeyError:
                        return 400, {"error": tr("s_konto_s_nicht_gefunden") % ref.split("|")[-1].strip()}, False
                cfg["investments_hidden"] = [x for x in cfg.get("investments_hidden") or [] if x.split("|")[0].strip() != u] + ([ref] if act == "hide" else [])
                app.save_config(cfg)
                log.info("Investment list: an account %s", "hidden" if act == "hide" else "shown again")
                return 200, {"ok": True}, True
            if act == "create":
                nums = [int(m.group(1)) for m in (re.fullmatch(r"iv(\d+)", str(x.get("id") or "")) for x in lst if isinstance(x, dict)) if m]
                iv = {"id": "iv%d" % (max(nums + [0]) + 1), "name": tr("s_neue_investition"), "kind": "participation", "area": "",
                      "accounts": [], "loans": [], "categories": [], "documents": [], "notes": ""}
                lst.append(iv)
            elif iv is None:
                return 404, {"error": tr("s_investition_nicht_gefunden")}, False
            elif act == "delete":
                lst.remove(iv)
                app.save_config(cfg)
                log.info("Investment deleted")
                return 200, {"ok": True}, True
            elif act != "update":
                return 400, {"error": tr("s_unbekannte_aktion")}, False
            for f, most in (("name", 200), ("notes", 4000)):
                if f in body:
                    if not isinstance(body[f], str) or len(body[f]) > most:
                        return 400, {"error": tr("s_investition_text_ungueltig")}, False
                    iv[f] = body[f].strip() if f == "name" else body[f]
            if not iv.get("name"):
                iv["name"] = tr("s_neue_investition")
            if "kind" in body:
                if body["kind"] not in investments.KINDS:
                    return 400, {"error": tr("s_investition_art_unbekannt")}, False
                iv["kind"] = body["kind"]
            if "area" in body:
                if not isinstance(body["area"], str) or (areas is not None and body["area"] not in areas):
                    return 400, {"error": tr("s_investition_bereich_unbekannt")}, False
                iv["area"] = body["area"]
            try:
                self._parts(cfg, body, iv, "investment:%s" % iv["id"])
            except ValueError as e:
                return 400, {"error": str(e)}, False
            app.save_config(cfg)
            log.info("Investment %s: %s", iv["id"], act)
            return 200, {"ok": True, "investment": iv}, True

        def _afa_change(self, body: dict):
            """A property's register (depreciation.py) changed from its page: settings, the kind or split of a booking, moved after
            the click, an asset entered -- in Kontor only (afa_change). Its register read first (the tax read anew: it takes its
            time), then the settings read, changed and saved in one go (RULES_LOCK): a change saved meanwhile is not lost."""
            aktion, pid = str(body.get("action") or ""), str(body.get("id") or "")
            reg = property_register(app, pid) if aktion in ("afa_tx", "afa_near") else None
            with RULES_LOCK:
                cfg = copy.deepcopy(app.config)
                im = next((x for x in cfg.get("real_estate") or [] if isinstance(x, dict) and str(x.get("id")) == pid), None)
                if im is None:
                    return self._json(404, {"error": tr("s_immobilie_nicht_gefunden")})
                try:
                    im["depreciation"] = afa_change(app, im, aktion, body, reg)
                except ValueError as e:
                    return self._json(400, {"error": tr(str(e)) if str(e).startswith(("dep_err", "s_")) else tr("dep_err_settings")})
                app.save_config(cfg)
            log.info("Property %s: %s", pid, aktion)
            ok, err = app.rebuild_report(wait=bool(body.get("wait")), grund="property") if app.ledger is not None else (False, None)
            return self._json(200, {"ok": True, "property": im, "report": ok})

        def _charges_change(self, body: dict):
            """A property's service charge settings changed from its page (charges_change), or the new advance it proposes entered
            into a lease (a rent stage, service_charges.apply_advance) -- read, changed and saved in one go (RULES_LOCK). Kontor
            only: MoneyMoney is not touched. Answers with the statement as it now stands."""
            aktion, pid = str(body.get("action") or ""), str(body.get("id") or "")
            with RULES_LOCK:
                cfg = copy.deepcopy(app.config)
                im = next((x for x in cfg.get("real_estate") or [] if isinstance(x, dict) and str(x.get("id")) == pid), None)
                if im is None:
                    return self._json(404, {"error": tr("s_immobilie_nicht_gefunden")})
                try:
                    if aktion == "charges_advance":
                        lid = str(body.get("lease_id") or "")
                        k = next((j for j, x in enumerate(im.get("leases") or []) if isinstance(x, dict) and str(x.get("id")) == lid), None)
                        if k is None:
                            return self._json(404, {"error": tr("mv_nicht_gefunden")})
                        month = body.get("month")
                        u, h = _charges_num(body.get("utilities"), 0, 1e7), _charges_num(body.get("heating"), 0, 1e7)
                        if u is None or h is None or not isinstance(month, str) or not service_charges.MONTH.fullmatch(month):
                            raise ValueError("sc_err_advance")
                        im["leases"][k] = service_charges.apply_advance(im["leases"][k], month, u, h)
                    else:
                        im["charges"] = charges_change(im, aktion, body, date.today())
                except ValueError as e:
                    msg = str(e)
                    return self._json(400, {"error": tr(msg) if msg.startswith(("sc_err", "s_")) else lease_error(e)})
                app.save_config(cfg)
            log.info("Property %s: %s", pid, aktion)
            if aktion == "charges_advance" and app.ledger is not None:          # (a rent changed: the tab Mieter and the report anew)
                app.rebuild_report(wait=bool(body.get("wait")), grund="property")
            return self._json(200, {"ok": True, "property": im, "charges": property_charges(app, pid, body.get("period") if isinstance(body.get("period"), str) else None)})

        def _immobilien(self, path: str, body: dict, local: bool = True):
            if path == "/api/properties/calculate":
                if not isinstance(body.get("inputs") or {}, dict):
                    raise ValueError(tr("s_objekt_eingaben_ungueltig"))
                # (its property named: the partners of its area, as the report counts them)
                im = next((x for x in app.config.get("real_estate") or [] if body.get("id") and str(x.get("id")) == str(body.get("id"))), None)
                eing = property_inputs(app.config, im, body.get("inputs") or {})
                res = realestate.berechne(eing, date.today())
                res.pop("months", None) if body.get("without_months") else None
                if body.get("sensitivity") is True:                # (asked for by the tab Vergleich only: some twenty calculations)
                    res["sensitivity"] = realestate.sensitivitaet(eing, date.today())
                return self._json(200, res)
            if str(body.get("action") or "") in ("doc_add", "doc_remove"):          # its documents (see there)
                return self._docs_change("real_estate", body, local, "property", tr("s_immobilie_nicht_gefunden"))
            if str(body.get("action") or "") in AFA_ACTIONS:                    # its register (see there)
                return self._afa_change(body)
            if str(body.get("action") or "") in CHARGES_ACTIONS:                # its service charge statements (see there)
                return self._charges_change(body)
            return self._changed(lambda: self._property_change(body), body, "property")

        def _property_change(self, body: dict) -> Tuple[int, dict, bool]:
            """_immobilien: create, change or delete a property, its calculations and leases -- within the lock."""
            cfg = copy.deepcopy(app.config)
            lst = cfg.setdefault("real_estate", [])
            aktion = str(body.get("action") or "")
            now = datetime.now().strftime("%Y-%m-%d %H:%M")
            im = next((x for x in lst if str(x.get("id")) == str(body.get("id"))), None)
            if aktion == "create":
                iid = "im%d" % (max([int(str(x.get("id"))[2:]) for x in lst if str(x.get("id", "")).startswith("im") and str(x.get("id"))[2:].isdigit()] + [0]) + 1)
                # (its account set below, with every other field: held to what any account of an investment is held to)
                im = {"id": iid, "name": str(body.get("name") or tr("neues_objekt")), "area": body.get("area") or "", "category": body.get("category") or "",
                      "property_account": "", "loan_accounts": {}, "in_planning": False, "calcs": [], "documents": [], "notes": ""}
                lst.append(im)
            elif im is None:
                return 404, {"error": tr("s_immobilie_nicht_gefunden")}, False
            elif aktion == "delete":
                lst.remove(im)
                app.save_config(cfg)
                log.info("Property deleted")
                return 200, {"ok": True}, True          # (the report anew: else the list of investments shows it until the next run)
            if aktion in ("create", "update"):
                was = sum(self._holds(im), [])                 # (what it named before: only what is new must be free)
                for k in ("name", "area", "category", "property_account", "notes", "address"):
                    if k in body:
                        im[k] = body[k]
                if "in_planning" in body:
                    im["in_planning"] = bool(body["in_planning"])
                if "worth_factor" in body:              # its worth by its rent (property_worth.py): the multiple, empty: none
                    if body["worth_factor"] in (None, ""):
                        im.pop("worth_factor", None)
                    elif (factor := property_worth.factor_of(body["worth_factor"])) is None:
                        return 400, {"error": tr("s_immo_faktor") % int(property_worth.FACTOR_MAX)}, False
                    else:
                        im["worth_factor"] = factor
                if "worth_skipped" in body:             # the year its account is left as it is, empty: proposed again
                    year = body["worth_skipped"]
                    if year in (None, "", 0):
                        im.pop("worth_skipped", None)
                    elif isinstance(year, int) and not isinstance(year, bool) and 2000 <= year <= 2200:
                        im["worth_skipped"] = year
                    else:
                        return 400, {"error": tr("s_objekt_eingaben_ungueltig")}, False
                if isinstance(body.get("loan_accounts"), dict):
                    im["loan_accounts"] = {str(k): v for k, v in body["loan_accounts"].items()}
                try:                                    # more that belongs to it: accounts, loans, categories
                    self._parts(cfg, body, im, "property:%s" % im.get("id"), was)
                except ValueError as e:
                    return 400, {"error": str(e)}, False
            elif aktion == "calc_save":
                k = body.get("calc") or {}
                if not isinstance(k, dict) or not isinstance(k.get("inputs") or {}, dict) or not isinstance(k.get("name") or "", str):
                    return 400, {"error": tr("s_objekt_eingaben_ungueltig")}, False
                eing = k.get("inputs") or {}
                realestate.normalize(eing)                                                 # (its own partners too, where the area's count)
                realestate.berechne(property_inputs(cfg, im, eing), date.today())          # validiert
                kid = str(k.get("id") or "")
                existing = next((x for x in im["calcs"] if str(x.get("id")) == kid), None) if kid else None
                if existing and "base" in body and body["base"] != existing.get("inputs"):          # (saves itself: never over what another window saved meanwhile)
                    return 409, {"error": tr("s_kalkulation_inzwischen_geaendert"), "stale": True}, False
                if kid and not existing and "base" in body:                                          # (deleted meanwhile elsewhere: not back by itself)
                    return 404, {"error": tr("s_kalkulation_weg")}, False
                if isinstance(body.get("loan_accounts"), dict):                                      # its loans' accounts with it: both or neither
                    was = sum(self._holds(im), [])
                    im["loan_accounts"] = {str(k_): v for k_, v in body["loan_accounts"].items()}
                    try:
                        self._parts(cfg, {}, im, "property:%s" % im.get("id"), was)
                    except ValueError as e:
                        return 400, {"error": str(e)}, False
                if existing:
                    existing["inputs"] = eing; existing["name"] = k.get("name") or existing.get("name"); existing["changed"] = now
                else:
                    # the highest number this property's scenarios carry, plus one (count plus clock gave two the same id now and
                    # then -- deleting one took both)
                    kid = "k%d" % (max([int(m.group(1)) for m in (re.fullmatch(r"k(\d+)", str(x.get("id") or "")) for x in im["calcs"]) if m] or [0]) + 1)
                    im["calcs"].append({"id": kid, "name": k.get("name") or (tr("s_kalkulation_n") % (len(im["calcs"]) + 1)),
                                                "created": now, "active": not im["calcs"], "inputs": eing})
                if k.get("active"):
                    for x in im["calcs"]:
                        x["active"] = str(x.get("id")) == kid
            elif aktion == "calc_delete":
                im["calcs"] = [x for x in im["calcs"] if str(x.get("id")) != str(body.get("calc_id"))]
                if im["calcs"] and not any(x.get("active") for x in im["calcs"]):
                    im["calcs"][0]["active"] = True
            elif aktion == "calc_activate":
                if not any(str(x.get("id")) == str(body.get("calc_id")) for x in im["calcs"]):      # (deleted meanwhile elsewhere: none would count)
                    return 404, {"error": tr("s_kalkulation_weg")}, False
                for x in im["calcs"]:
                    x["active"] = str(x.get("id")) == str(body.get("calc_id"))
            elif aktion in ("lease_save", "lease_delete", "lease_apply"):
                # its leases (leases.py): saved as read -- checked, every field present --, a rent change Kontor proposes entered
                # only by this click
                lst_l = im.setdefault("leases", [])
                lid = str(body.get("lease_id") or (body["lease"].get("id") if isinstance(body.get("lease"), dict) else "") or "")
                cur = next((x for x in lst_l if str(x.get("id")) == lid), None) if lid else None
                try:
                    if aktion == "lease_save":
                        raw = body.get("lease")
                        if not isinstance(raw, dict):
                            raise ValueError("lease")
                        lz = leases.normalized(raw)
                        if cur is None:
                            had = [str(x.get("id") or "") for x in lst_l] + [str(x.get("lease") or "") for x in app.letters_issued() if x.get("property") == str(im.get("id"))]
                            lz["id"] = "l%d" % (max([int(m.group(1)) for m in (re.fullmatch(r"l(\d+)", x) for x in had) if m] or [0]) + 1)   # (never one a deleted lease had: its invoices stay its own)
                            lst_l.append(lz)
                        else:
                            lz["id"] = cur["id"]
                            lst_l[lst_l.index(cur)] = lz
                        lid = lz["id"]
                    elif cur is None:
                        return 404, {"error": tr("mv_nicht_gefunden")}, False
                    elif aktion == "lease_delete":
                        lst_l.remove(cur)
                    else:
                        lz = leases.apply(cur, str(body.get("what") or ""), date.today(), price_index.known(app.price_state()))
                        lz["id"] = cur["id"]
                        lst_l[lst_l.index(cur)] = lz
                except (ValueError, TypeError) as e:
                    return 400, {"error": lease_error(e)}, False
            else:
                return 400, {"error": tr("s_unbekannte_aktion")}, False
            app.save_config(cfg)
            log.info("Property %s: %s", im.get("id"), aktion)
            return 200, {"ok": True, "property": im}, True

        def _datei(self, path: str, body: dict, local: bool):
            if not local:
                return self._json(403, {"error": tr("s_dateizugriff_nur_von_diesem_mac")})
            if sys.platform != "darwin":
                return self._json(400, {"error": tr("s_nur_macos")})
            if path == "/api/file/choose":
                art = body.get("kind") or "file"
                chosen = choose_on_mac(art == "folder", str(body.get("prompt") or tr("s_datei_waehlen")))
                if chosen is None:
                    return self._json(200, {"ok": False, "text": tr("s_zeitueberschreitung")})
                if not chosen:
                    return self._json(200, {"ok": False, "text": tr("s_abgebrochen")})
                p = chosen.rstrip("/") if art == "folder" else chosen
                return self._json(200, {"ok": True, "path": p, "name": os.path.basename(p), "status": file_status(p) if art != "folder" else "ok",
                                        "size_bytes": os.path.getsize(p) if os.path.isfile(p) else None})
            pfad = os.path.expanduser(str(body.get("path") or ""))
            if not pfad or not os.path.isabs(pfad):
                return self._json(400, {"error": tr("s_pfad_fehlt")})
            if path == "/api/file/open":
                st = file_status(pfad)
                if st == "lacking":
                    return self._json(404, {"error": tr("s_datei_nicht_gefunden")})
                open_document(pfad)
                return self._json(200, {"ok": True, "status": st})
            if path == "/api/file/reveal":
                if not os.path.exists(pfad) and file_status(pfad) == "lacking":
                    return self._json(404, {"error": tr("s_datei_nicht_gefunden")})
                show_in_finder(pfad, select=True)
                return self._json(200, {"ok": True})
            return self._json(404, {"error": "unknown"})

        def _update_plan(self, body: dict) -> dict:
            return plan_update(app, body)

    home_app = app.box.real if app.DEMO else app

    def _pick(req) -> Any:
        box = home_app.demo_box
        d, cls = box.current() if box is not None else (None, None)
        if d is not None and d.sessions.get(req._cookie(), touch=False) is not None:
            return cls
        return req._home

    return H


BACKUP_ITER = 600_000
BACKUP_ITER_MIN, BACKUP_ITER_MAX = 100_000, 5_000_000      # what a backup to restore may name (backup_decrypt)


def port_free(port: int) -> bool:
    """Can Kontor listen on 127.0.0.1:port? (checked before switching, so the service never restarts onto a busy port)"""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def help_image_sizes(text: str) -> Dict[str, List[int]]:
    """Width and height (pixels) of a help file's images from the PNG header, so the page reserves the space up front
    and jumps to anchors land in the right place."""
    out: Dict[str, List[int]] = {}
    for rel in set(re.findall(r"!\[[^\]]*\]\((img/(?:de|en)/[a-z0-9_]+\.png)\)", text)):
        try:
            with open(os.path.join(HERE, "docs", rel), "rb") as f:
                head = f.read(24)
            if head[:8] == b"\x89PNG\r\n\x1a\n":
                out[rel] = [int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")]
        except OSError:
            pass
    return out


def backup_encrypt(data: dict, password: str) -> dict:
    """Sicherung mit eigenem Passwort verschluesseln (PBKDF2-SHA256 -> AES-256 + HMAC wie der Datenordner).
    Das Passwort wird weder gespeichert noch protokolliert."""
    import hashlib
    import secrets
    from storage import encrypt
    if len(password) < 8:
        raise ValueError(tr("s_sicherungspasswort_zu_kurz"))
    salt = secrets.token_bytes(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, BACKUP_ITER, 32)
    blob = encrypt(key, json.dumps(data, ensure_ascii=False).encode("utf-8"))
    return {"kontor_backup_encrypted": 1, "version": data.get("version"), "created": data.get("created"),
            "kdf": "pbkdf2-sha256", "iter": BACKUP_ITER, "salt": base64.b64encode(salt).decode(), "data": base64.b64encode(blob).decode()}


def backup_decrypt(wrapper: dict, password: str) -> dict:
    import hashlib
    from storage import StoreError, decrypt
    try:
        salt = base64.b64decode(wrapper["salt"]); blob = base64.b64decode(wrapper["data"])
        rounds = wrapper.get("iter") or BACKUP_ITER
        # a file names its own rounds: only a whole number in a range Kontor ever wrote (or might soon) -- a made-up one must
        # not keep the service computing for minutes
        if isinstance(rounds, bool) or not isinstance(rounds, int) or not BACKUP_ITER_MIN <= rounds <= BACKUP_ITER_MAX:
            raise ValueError("iter")
        key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds, 32)
        return json.loads(decrypt(key, blob).decode("utf-8"))
    except (KeyError, TypeError, ValueError, RecursionError, StoreError, binascii.Error):
        raise ValueError(tr("s_sicherung_passwort_falsch"))


def restored_config(current: dict, incoming: dict, categories: Any = None) -> dict:
    """The settings of a backup as they are taken over. A backup is a file -- it may be old, changed or not Kontor's own (one
    without a password is read too, and a password proves nothing: anyone can encrypt a file). What decides whose code runs
    on this Mac, who gets in and how, and whether Kontor writes into MoneyMoney without asking never comes from the file alone:
    - where updates come from stays as set here (as with a settings package: an update is installed with one click);
    - the access never gets wider: the address Kontor listens on, port and certificate stay as set on this Mac, and so do
      Touch ID, "from elsewhere only look", the minutes until it locks and the offline copy -- unless the backup is stricter
      (Touch ID off, only look on, fewer minutes, no offline copy, only this Mac: 127.0.0.1), then the stricter one holds;
    - a sub-folder pattern that leads out of the receipts folder is not taken over; that the receipts folder may be created
      ("folder_confirmed") is said at this Mac, never by the file -- it holds only for the folder confirmed here;
    - booking without asking can be switched off by a backup, never on (on: as set here -- you switch it on yourself). Where
      it stays on, nothing of the backup books by itself: a booking rule that is not here already as it is in the file waits
      for your confirmation under Konten & Regeln (marked for review, like a rule from the assistant), and what you set
      here not to be booked stays so; the same for rules that assign categories by themselves (category_rules.restored);
    - the assistant's rights stay as they are here;
    - an area's logo (a picture on this Mac, chosen only here) stays as set here: the file never points Kontor at another
      file of this Mac (core.keep_logos)."""
    cfg = keep_logos(dict(copy.deepcopy(incoming), assistant=copy.deepcopy(current.get("assistant") or {})), current)
    upd = dict(cfg["updates"]) if isinstance(cfg.get("updates"), dict) else {}
    upd["repo"] = (current.get("updates") or {}).get("repo") or "stecrz/Kontor"
    cfg["updates"] = upd
    old_ui = current.get("ui") if isinstance(current.get("ui"), dict) else {}
    ui = dict(cfg["ui"]) if isinstance(cfg.get("ui"), dict) else {}
    said = dict(ui)                                      # what the file says about the access
    for k in ("bind", "port", "tls_cert", "tls_key", "touchid", "remote_read_only", "offline_copy", "lock_minutes"):
        ui.pop(k, None)
        if k in old_ui:
            ui[k] = copy.deepcopy(old_ui[k])
    if said.get("bind") == "127.0.0.1" and (old_ui.get("bind") or "127.0.0.1") != "127.0.0.1":
        ui["bind"] = "127.0.0.1"                         # only this Mac
    if said.get("touchid") is False:
        ui["touchid"] = False
    if said.get("remote_read_only", True) is True and old_ui.get("remote_read_only", True) is not True:
        ui["remote_read_only"] = True                    # (not named in the file: only look, as from the factory)
    if said.get("offline_copy") is False:
        ui["offline_copy"] = False
    here, there = old_ui.get("lock_minutes", 15), said.get("lock_minutes")
    if isinstance(there, int) and not isinstance(there, bool) and 1 <= there and (not isinstance(here, int) or isinstance(here, bool) or there < here):
        ui["lock_minutes"] = there
    cfg["ui"] = ui
    old_r = current.get("receipts") if isinstance(current.get("receipts"), dict) else {}
    if isinstance(cfg.get("receipts"), dict):
        sub = cfg["receipts"].get("subfolder")
        if sub and (not isinstance(sub, str) or pattern_problem(sub)):
            cfg["receipts"]["subfolder"] = old_r.get("subfolder") or "{year}"
        confirmed = old_r.get("folder_confirmed") is True and (cfg["receipts"].get("folder") or "") == (old_r.get("folder") or "")
        cfg["receipts"].pop("folder_confirmed", None)
        if confirmed:
            cfg["receipts"]["folder_confirmed"] = True
    if cfg.get("dry_run", True) is not True and current.get("dry_run", True):       # anything but a clear "ask first" (also a missing or odd value)
        cfg["dry_run"] = True
    if cfg.get("dry_run", True) is not True:             # booking without asking stays on: nothing of the file books by itself
        for sec in RULE_SECTIONS:
            # (categories: a rule of the file that holds its category in another form -- a backup from before Kontor kept its id, or
            # the category renamed since -- is the same rule, not a new one)
            have = {_rule_form(sec, r, categories) for r in current.get(sec) or [] if isinstance(r, dict) and r.get("review") is not True}    # (one still to confirm here stays so)
            for r in cfg.get(sec) if isinstance(cfg.get(sec), list) else []:
                if isinstance(r, dict) and _rule_form(sec, r, categories) not in have:
                    r["review"] = True
    # what you turned down here stays so where Kontor books without asking; what you deleted in MoneyMoney always (a backup from
    # before that knows nothing of it, and Kontor would propose it again)
    mine = [x for x in current.get("not_book") or [] if isinstance(x, dict) and (cfg.get("dry_run", True) is not True or x.get("how") == made_file.HOW)]
    if mine:
        keys = {x.get("key") for x in mine}
        cfg["not_book"] = [x for x in (cfg.get("not_book") if isinstance(cfg.get("not_book"), list) else [])
                           if isinstance(x, dict) and x.get("key") not in keys] + copy.deepcopy(mine)
    return cfg


# A backup read back: every part in the form the program reads it in, checked before anything is written (backup_parts) --
# a part in another form would stop the pages that read it (a sync, the transactions, the receipts) until a reset.
_MONTH_KEY = MONTH_KEY                # YYYY-MM, 01 to 12: one pattern for what is saved, calculated and read back


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")


def _rate(v: Any) -> bool:
    """A rate of the planning in % a year: a number (or a text read as one) within the range plan_percent takes."""
    return _reads_as_num(v) and PLAN_RATE_MIN <= float(v) <= PLAN_RATE_MAX


def _reads_as_num(v: Any, comma: bool = False) -> bool:
    """A number -- or a text the program reads as one (float(...))."""
    if isinstance(v, str):
        try:
            return _is_num(float(v.replace(",", ".") if comma else v))
        except ValueError:
            return False
    return _is_num(v)


def _opt(v: Any, kind: type) -> bool:
    return v is None or isinstance(v, kind)


def _per_month(v: Any, empty: bool = True) -> bool:
    """{month: balance} (a month without one: None, where the program expects that)."""
    return isinstance(v, dict) and all(isinstance(k, str) and _MONTH_KEY.fullmatch(k) is not None and (_is_num(x) or (empty and x is None))
                                       for k, x in v.items())


def _amount(v: Any, text: bool = False, comma: bool = False) -> bool:
    """An amount of the planning: a number within what number_in takes (text: or a text the program reads as one)."""
    if isinstance(v, str):
        return text and _reads_as_num(v, comma) and abs(float(v.replace(",", ".") if comma else v)) <= AMOUNT_MAX
    return _is_num(v) and abs(v) <= AMOUNT_MAX


def _plan_faults(a: Any) -> List[str]:
    """What in an area's planning settings is not in the form report.apply_plan and the planning page read them in: each
    such value named with its entry as you find it on the page ("Ereignis: Dach – 12/2027"), every one of them (so that
    putting one right is told from putting none right). A refusal can so say what to put right: with "invalid request"
    alone, one entry that is none stood in the way of every change to the area's planning, and nothing said which."""
    if not isinstance(a, dict):
        return [tr("s_teil_planung")]
    out: List[str] = []
    add = lambda where, v: out.append("%s – %s" % (where, str(v)[:30]))
    for k in PLAN_PARAMS:
        v = a.get(k)
        if k == "horizon_months":                        # (a number, or a text of digits)
            ok = k not in a or (_is_num(v) and abs(v) < 1e9) or (isinstance(v, str) and v.strip().lstrip("+-").isdigit())
        else:
            ok = v is None or _rate(v)
        if not ok:
            name = tr("ki_p_%s" % k)                     # (no label of its own: the parameter's key)
            add(k if name == "ki_p_%s" % k else name, v)
    part: Dict[str, Any] = {}
    for k, kind in (("rows", dict), ("loans", dict), ("appreciation", dict), ("events", list), ("defaults", dict)):
        part[k] = a.get(k) if _opt(a.get(k), kind) else None
        if part[k] is not a.get(k):
            add(k, type(a[k]).__name__)

    def rule(r: Any, where: str, own: bool = True) -> None:
        """A rule with its amount, increase and (own: a position's or a category's) values of your own."""
        if not isinstance(r, dict):
            return add(where, r)
        if not _opt(r.get("method"), str):
            add(where, r["method"])
        if r.get("amount") is not None and not _amount(r["amount"]):
            add(where, r["amount"])
        if "increase_percent_pa" in r and not (_is_num(r["increase_percent_pa"]) and _rate(r["increase_percent_pa"])):
            add(where, r["increase_percent_pa"])
        if "amounts" in r and not own:
            add(where, "amounts")
        elif r.get("amounts") is not None and not isinstance(r["amounts"], dict):
            add(where, type(r["amounts"]).__name__)
        else:
            for x in (r.get("amounts") or {}).values():
                if not _amount(x):
                    add(where, x)
    for key, r in (part["rows"] or {}).items():          # a position, with the rules and values of its categories
        where = tr("x_zeile") % str(key).split("/", 1)[-1]
        rule(r, where)
        cats = r.get("categories") if isinstance(r, dict) else None
        if not _opt(cats, dict):
            add(where, "categories")
        for cat, c in (cats if isinstance(cats, dict) else {}).items():
            rule(c, where + " › " + str(cat))
            if isinstance(c, dict) and "categories" in c:
                add(where + " › " + str(cat), "categories")
    for k, v in (part["defaults"] or {}).items():
        if k not in ("income", "expenses"):
            add(tr("pw_von_bereich"), k)
        else:
            rule(v, tr("pw_von_bereich"), own=False)
    for name, d in (part["loans"] or {}).items():
        where = "%s %s" % (tr("darlehen"), name)
        if not isinstance(d, dict):
            add(where, d)
            continue
        if not _opt(d.get("model"), str) or "rate_list" in d:
            add(where, "rate_list" if "rate_list" in d else d.get("model"))
        if d.get("interest_percent_pa") not in (None, "") and not _rate(d["interest_percent_pa"]):
            add(where, d["interest_percent_pa"])
        if d.get("payment") not in (None, "") and not _amount(d["payment"], text=True):
            add(where, d["payment"])
    for name, w in (part["appreciation"] or {}).items():
        where = tr("s_plan_wert") % name
        if not isinstance(w, dict):
            add(where, w)
            continue
        if not _opt(w.get("area"), str):
            add(where, w["area"])
        if "share" in w and not _is_num(w["share"]):
            add(where, w["share"])
        if w.get("percent_pa") not in (None, "") and not _rate(w["percent_pa"]):
            add(where, w["percent_pa"])
        if w.get("base") not in (None, "") and not _amount(w["base"], text=True):
            add(where, w["base"])
    for e in part["events"] or []:
        if not isinstance(e, dict):
            add(tr("cf_ereignis_ohne"), e)
            continue
        where = tr("cf_ereignis", e["text"]) if isinstance(e.get("text"), str) and e["text"] else tr("cf_ereignis_ohne")
        for k in ("text", "kind", "date_from", "after", "recurrence", "date_to", "month"):
            if not _opt(e.get(k), str):
                add(where, e[k])
            elif k in ("month", "date_to") and e.get(k) and _MONTH_KEY.fullmatch(e[k][:7]) is None:
                add(where, e[k])
        if e.get("amount") not in (None, "") and not _amount(e["amount"], text=True, comma=True):
            add(where, e["amount"])
        if not _opt(e.get("id"), (str, int, float)):
            add(where, "id")
    return out


def _plan_fault(a: Any) -> Optional[str]:
    """The first of them (None: the settings are in form)."""
    return next(iter(_plan_faults(a)), None)


def _only_less(now: Any, was: Any) -> bool:
    """Is now what was with something taken out -- nothing added, nothing changed (an event, a rule or a value of your own
    deleted)?"""
    if isinstance(now, dict):
        return isinstance(was, dict) and all(k in was and _only_less(v, was[k]) for k, v in now.items())
    if isinstance(now, list):
        return isinstance(was, list) and all(any(type(x) is type(y) and x == y for y in was) for x in now)
    return type(now) is type(was) and (now == was or (now != now and was != was))


def _plan_form(plan: Any) -> bool:
    """plan.json as report.apply_plan and the planning page read it."""
    if not isinstance(plan, dict) or not _opt(plan.get("areas"), dict):
        return False
    return all(_plan_fault(a) is None for a in (plan.get("areas") or {}).values())


def _categories_form(d: Any) -> bool:
    """categories.json (categorize): the learned patterns and the proposals for rules you ticked off."""
    if not isinstance(d, dict) or not _opt(d.get("assignment"), dict) or not _opt(d.get("rules"), list) or not _opt(d.get("learned_at"), str):
        return False
    for r in d.get("rules") or []:
        if not isinstance(r, dict) or not all(_opt(r.get(k), str) for k in ("id", "category", "iban", "name_is", "purpose_contains", "source")) \
                or not (r.get("hits") is None or _is_num(r["hits"])):
            return False
    for said in ("doubt_ok", "payment_ok"):
        if not (d.get(said) is None or (isinstance(d[said], dict) and len(d[said]) <= categorize.DOUBT_OK_MAX
                                        and all(isinstance(k, str) and isinstance(v, str) for k, v in d[said].items()))):
            return False
    seen = d.get("rules_seen")
    if not _opt(d.get("auto"), list) or not (seen is None or (isinstance(seen, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in seen.items()))):
        return False                                     # (a rule in it that is not whole is left out: category_rules.listed)
    return d.get("rule_done") is None or (isinstance(d["rule_done"], list) and all(isinstance(x, str) for x in d["rule_done"]))


def _receipts_form(d: Any) -> bool:
    """receipts.json (receipts.Belege): the list of receipts, each with its id and its file."""
    if not isinstance(d, dict) or not _opt(d.get("entry_list"), list):
        return False
    for e in d.get("entry_list") or []:
        if not isinstance(e, dict) or not (isinstance(e.get("id"), str) and e["id"]) or not (isinstance(e.get("path"), str) and e["path"]) \
                or not (e.get("tx_id") is None or (isinstance(e["tx_id"], int) and not isinstance(e["tx_id"], bool))) \
                or not all(_opt(e.get(k), str) for k in ("account", "entity", "date", "name", "note", "original", "added")) \
                or not all(e.get(k) is None or _is_num(e[k]) for k in ("amount", "size_bytes")) or not _opt(e.get("external"), bool) \
                or e.get("kind") not in (None,) + RECEIPT_KINDS or not (e.get("invoice_date") is None or _invoice_day_ok(e["invoice_date"])):
            return False
    return True


def _invoice_day_ok(v: Any) -> bool:
    """A receipt's invoice date as Kontor enters it (receipts.invoice_day) -- not one put past it into a backup."""
    try:
        return bool(invoice_day(v))
    except ValueError:
        return False


def _per_day_of(v: Any) -> bool:
    """{account: {day (YYYY-MM-DD): balance}} -- a portfolio's value per day (Kontor's record, MoneyMoney's database)."""
    return isinstance(v, dict) and all(isinstance(u, str) and isinstance(row, dict) and all(
        isinstance(k, str) and day_in(k) is not None and _is_num(x) for k, x in row.items()) for u, row in v.items())


def day_in(k: Any) -> Optional[date]:
    """A day as saved (YYYY-MM-DD, a real day), else None."""
    if not isinstance(k, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", k):          # (not a week such as 2026-W01-1)
        return None
    try:
        return date.fromisoformat(k)
    except ValueError:
        return None


def logo_problem(path: str) -> str:
    """Why the file at path cannot be an area's logo ("" when it can): not found, or not a PNG or JPEG this can hold."""
    full = os.path.expanduser(path)
    if not os.path.isabs(full) or not os.path.isfile(full):
        return tr("s_datei_nicht_gefunden")
    try:
        if os.path.getsize(full) > pdf_write.MAX_IMAGE_BYTES:
            raise ValueError("size")
        with open(full, "rb") as f:
            pdf_write.Image.read(f.read(pdf_write.MAX_IMAGE_BYTES + 1))
    except OSError:
        return tr("s_datei_nicht_gefunden")
    except ValueError:
        return tr("s_logo_falsch")
    return ""


def _letters_form(d: Any) -> bool:
    """letters.json: the letters Kontor made (letter_make, statement_make: each with its number; letter_index_make, letter_index_told: the
    declarations of a rent set by the index, area_report_make: the reports of an area,
    letter_reminder_*: the reminders of rent in arrears -- no number)."""
    if not isinstance(d, dict) or not _opt(d.get("issued"), list):
        return False
    return all(isinstance(e, dict) and isinstance(e.get("number"), str) and (e["number"] or e.get("kind") in ("index_letter", "area_report", "rent_reminder"))
               and all(_opt(e.get(k), str) for k in ("kind", "area", "property", "lease", "tenant", "month", "date", "file", "sha", "replaces", "reason", "period",
                                                     "index_month", "company", "id", "until", "as_of", "void"))
               and all(e.get(k) is None or _is_num(e[k]) for k in ("net", "vat", "gross", "rate", "net_before", "index_value", "level", "open", "interest",
                                                                   "costs", "flat", "total"))
               and _opt(e.get("months"), list) and all(isinstance(m, dict) and isinstance(m.get("month"), str) and _is_num(m.get("open"))
                                                       for m in e.get("months") or [])
               and _opt(e.get("by_hand"), bool) and _opt(e.get("sections"), list) and all(isinstance(s, str) for s in e.get("sections") or [])
               for e in d.get("issued") or [])


def _mm_history_form(d: Any) -> bool:
    """mm-history.json: the balances and securities read from MoneyMoney's database."""
    if not isinstance(d, dict) or not _opt(d.get("as_of"), str) or not all(_opt(d.get(k), dict) for k in ("accounts", "opening", "securities", "days")):
        return False
    if d.get("days") is not None and not _per_day_of(d["days"]):
        return False
    if not all(isinstance(k, str) and _per_month(v) for k, v in (d.get("accounts") or {}).items()):
        return False
    if not all(isinstance(k, str) and (v is None or _is_num(v)) for k, v in (d.get("opening") or {}).items()):
        return False
    for rows in (d.get("securities") or {}).values():
        if not isinstance(rows, list) or not all(isinstance(w, dict) and _opt(w.get("name"), str) and _opt(w.get("isin"), str)
                                                 and (w.get("amounts") is None or _per_month(w["amounts"])) for w in rows):
            return False
    return True


def backup_parts(backup: dict) -> Dict[str, Any]:
    """The parts of a backup besides the settings, each as it is taken over -- checked before anything is written: one part
    in a form the program does not read (ValueError naming it), and nothing of the file is restored. A part that is missing
    or empty is simply not there. Never comes back: an assignment of a category that still waited to be written into
    MoneyMoney when the backup was made -- a file never makes Kontor write there."""
    out: Dict[str, Any] = {}

    def part(name: str, label: str, ok: Callable[[Any], bool]) -> Any:
        v = backup.get(name)
        if v is None:
            return None
        if not ok(v):
            why = next((w for w in map(_plan_fault, (v.get("areas") or {}).values()) if w), None) if name == "plan" and isinstance(v, dict) and _opt(v.get("areas"), dict) else None
            raise ValueError(tr("s_sicherung_teil_form") % (tr(label) + (" (%s)" % why if why else "")))          # (the planning: which entry)
        return v
    plan = part("plan", "s_teil_planung", _plan_form)
    if plan is not None:
        out["plan"] = plan
    cats = part("categories", "s_teil_kategorien", _categories_form)
    if cats is not None and cats.get("version") == 3:   # (another version: categorize.load would take it for empty anyway)
        out["categories"] = {k: v for k, v in cats.items() if k != "assignment" and not k.startswith("_")}
    hist = part("history", "s_teil_verlauf", lambda v: isinstance(v, dict) and all(isinstance(k, str) and _per_month(x) for k, x in v.items()))
    if hist is not None:
        out["history"] = hist
    snaps = part("snapshots", "s_teil_verlauf", lambda v: isinstance(v, dict) and all(
        isinstance(k, str) and _MONTH_KEY.fullmatch(k) is not None and isinstance(x, dict) and all(isinstance(u, str) and _is_num(b) for u, b in x.items())
        for k, x in v.items()))
    if snaps:
        out["snapshots"] = snaps
    days = part("depot_days", "s_teil_verlauf", _per_day_of)
    if days:
        out["depot_days"] = days
    rec = part("receipts", "s_teil_belegindex", _receipts_form)
    if rec:                                              # (an id twice -- a file changed by hand: each entry gets its own, see receipts.own_ids)
        out["receipts"] = {"entry_list": own_ids(list(rec.get("entry_list") or []))}
    mmh = part("mm_history_src", "s_teil_mm_verlauf", _mm_history_form)
    if mmh:
        out["mm_history_src"] = mmh
    let = part("letters", "s_teil_rechnungen", _letters_form)
    if let and let.get("issued"):
        out["letters"] = let
    made = part("made", "s_teil_angelegt", made_file.backup_form)
    if made and made["items"]:
        out["made"] = made
    books = part("accounting", "s_teil_buchhaltung", accounting.backup_form)
    if books and (books["files"] or books.get("areas")):
        out["accounting"] = books
    mem = backup.get("memory")                           # each note is checked by the memory itself (memory.merge)
    if mem is not None and not (isinstance(mem, dict) and isinstance(mem.get("notes"), list)):
        raise ValueError(tr("s_sicherung_teil_form") % tr("s_teil_gedaechtnis"))
    return out


def _same_areas(app: "App", old: dict, new: dict) -> Set[str]:
    """The areas that hold the same accounts, counted the same way, under both settings (none, where Kontor holds no accounts yet)."""
    if app.ledger is None:
        return set()

    def held(cfg: dict) -> Dict[str, list]:
        cfg = merged_config(cfg)
        banks = bank_accounts(account_roles(app.ledger, cfg))
        return {str(b["id"]): sorted((a.uuid, a.uuid in banks) for a in b["leaves"]) for b in bereiche_for(app.ledger, cfg)}
    was, now = held(copy.deepcopy(old)), held(copy.deepcopy(new))
    return {k for k in was if now.get(k) == was[k]}


def _rules_off_where_moved(app: "App", old: dict, new: dict) -> None:
    """Settings from a file (a backup, a package) are about to be taken over: your category rules whose areas hold other accounts with
    them are switched off first -- for you to look at and switch on again. (Damaged categories: no rule runs from them.)"""
    with categorize.LOCK:
        try:
            kat = categorize.load(app.store)
        except StoreDamaged:
            return
        on = [r for r in category_rules.listed(kat) if r["on"]]
        if on and category_rules.settle(kat, _same_areas(app, old, new)):
            categorize.save(app.store, kat)
            still = {r["id"] for r in category_rules.listed(kat) if r["on"]}
            for r in on:
                if r["id"] not in still:
                    app._note_rule("off", r, "moved")
            log.info("Rules for categories: %s", "off (their areas hold other accounts)")


def restore_backup(app: "App", backup: dict, with_receipts: bool = True) -> List[str]:
    """A backup read back, whole or not at all: first every part is checked (backup_parts) and the settings are made as they
    are taken over (restored_config) -- a part in the wrong form refuses the file before anything changes; then all is
    written, and a write that fails puts back what was there. Returns the names of the parts taken over. The memory follows
    (the caller: notes are only added, each checked by the memory)."""
    parts = backup_parts(backup)
    import core as _core
    for k, v in _core.DEFAULT_CONFIG.items():            # the settings' parts as lists or tables as they should be: one that is not refuses the file
        if k in ("ui", "receipts", "updates"):           # (shaped on their own, see restored_config: an odd one is dropped)
            continue
        got = backup["config"].get(k) if isinstance(backup.get("config"), dict) else None
        if got is not None and isinstance(v, (list, dict)) and not isinstance(got, type(v)):
            raise ValueError(tr("s_sicherung_teil_form") % ("%s (%s)" % (tr("s_teil_einstellungen"), k)))
    old_cfg = copy.deepcopy(app.config)
    cfg = restored_config(app.config, backup["config"], app.categories_raw)
    merged_config(cfg)                                   # (as it is saved below: whatever it cannot shape stops here)
    names = [tr("s_teil_einstellungen")]
    back: List[Callable[[], Any]] = []

    def put(name: str, save: Callable[[], Any]) -> None:
        before = app.store.read_raw(name)                # as it lies on the disk -- also a damaged one (the backup replaces it)
        back.append(lambda: app.store.put_raw(name, before))
        save()
    try:
        if "plan" in parts:
            put("plan.json", lambda: app.store.save("plan.json", parts["plan"])); names.append(tr("s_teil_planung"))
        if "categories" in parts:
            with categorize.LOCK:                        # what waits here to be written into MoneyMoney is yours: it stays (its conflicts too)
                try:
                    here = categorize.load(app.store)
                    waits, clash = here.get("assignment") or {}, here.get("conflicts") or {}
                except StoreDamaged:                     # (damaged: nothing of it can be written any more anyway)
                    here, waits, clash = {}, {}, {}
                # (rules that assign by themselves: only one that runs here already goes on, where its areas keep their accounts -- any
                # other comes switched off, and what one that is off or gone now had set waiting goes)
                got = dict(parts["categories"], version=3, assignment=waits, conflicts=clash, **category_rules.restored(here, parts["categories"], _same_areas(app, old_cfg, cfg)))
                category_rules.withdraw(got, category_rules.stray(got))
                put(categorize.FILE, lambda: categorize.save(app.store, got))
                app._conflicts_n = None
            names.append(tr("s_teil_kategorien"))
        else:                                            # (the settings alone may move accounts, too)
            with categorize.LOCK:
                back.append((lambda before: lambda: app.store.put_raw(categorize.FILE, before))(app.store.read_raw(categorize.FILE)))
                _rules_off_where_moved(app, old_cfg, cfg)
        was = app.store.load("state.json", {}) or {}
        kept = {k: copy.deepcopy(was[k]) for k in ("history", "snapshots", "depot_days", DAMAGED_KEY) if k in was}

        def state_back(st: dict) -> None:
            for k in ("history", "snapshots", "depot_days", DAMAGED_KEY):
                st.pop(k, None)
            st.update(copy.deepcopy(kept))

        def merge(st: dict) -> None:
            if "history" in parts:
                st["history"] = parts["history"]
            if "snapshots" in parts:
                st["snapshots"] = {**parts["snapshots"], **(st.get("snapshots") or {})}
            if "depot_days" in parts:          # day by day, what is recorded here wins (as with the months)
                here = {u: row for u, row in days_of(st).items() if isinstance(row, dict)}
                st["depot_days"] = {u: {**row, **here.get(u, {})} for u, row in parts["depot_days"].items()}
                st["depot_days"].update({u: row for u, row in here.items() if u not in parts["depot_days"]})
            st.pop(DAMAGED_KEY, None)                    # a file set aside as damaged: the backup is what was advised
        back.append(lambda: app.store.update("state.json", state_back, {}))
        app.store.update("state.json", merge, {})
        if "history" in parts:
            names.append(tr("s_teil_verlauf"))
        if "receipts" in parts and with_receipts:
            with RECEIPT_INDEX:                              # (a link made at this moment by the rule for electronic invoices is made on this one)
                put("receipts.json", lambda: app.store.save("receipts.json", parts["receipts"]))
                back.append(_under(RECEIPT_INDEX, back.pop()))
            names.append(tr("s_teil_belegindex"))
        if "mm_history_src" in parts:
            put(MM_HISTORY_FILE, lambda: app.store.save(MM_HISTORY_FILE, parts["mm_history_src"])); names.append(tr("s_teil_mm_verlauf"))
        if "letters" in parts:                   # the letters made: those of the backup added to those made here (a number never twice)
            def add_letters(cur: dict) -> None:
                here = [x for x in cur.get("issued") or [] if isinstance(x, dict)]
                key = lambda x: str(x.get("number")) if x.get("number") else \
                    "|".join(str(x.get(k)) for k in ("kind", "property", "lease", "month", "date", "file", "sha", "id"))   # (no number: what it was)
                had = {key(x) for x in here}
                cur["issued"] = [x for x in parts["letters"]["issued"] if key(x) not in had] + here
            with LETTERS_LOCK:
                put("letters.json", lambda: app.store.update("letters.json", add_letters, {}))
            names.append(tr("s_teil_rechnungen"))
        if "made" in parts:                      # when Kontor made its bookings: only the times not known here
            put(made_file.FILE, lambda: app.store.save(made_file.FILE, made_file.restored(app.store.load(made_file.FILE, None), parts["made"])))
            names.append(tr("s_teil_angelegt"))
        if "accounting" in parts:                # the companies' bookkeeping files: those of the backup added to those here
            app.books.take(parts["accounting"], put)
            names.append(tr("s_teil_buchhaltung"))
        as_saved = app.store.read_raw("config.json")

        def settings_back() -> None:
            with RULES_LOCK:
                app.save_config(old_cfg)                 # (what follows the settings: the lock, Touch ID, the language)
                if as_saved is not None:
                    app.store.put_raw("config.json", as_saved)
        back.append(settings_back)
        with RULES_LOCK:                                 # (made anew from the settings as they are now: what was saved meanwhile and stays as set here is not lost)
            old_cfg, as_saved = copy.deepcopy(app.config), app.store.read_raw("config.json")
            app.save_config(restored_config(app.config, backup["config"], app.categories_raw))
    except Exception:
        for undo in reversed(back):
            try:
                undo()
            except Exception as e:
                log.error("Backup: a file could not be put back as it was (%s)", type(e).__name__)
        raise
    return names


# Kontor's own files in its data folder (the store, its log and service files, a key file, the certificate): only these go
ASSISTANT_ASK = ("/api/assistant/ask", "/api/assistant/add", "/api/assistant/stop", "/api/assistant/reset", "/api/assistant/page", "/api/assistant/confirm", "/api/assistant/listen",
                 "/api/assistant/transcribe", "/api/assistant/attach")

# -- From another device (an iPhone over Tailscale) -------------------------------------------------------------------------
# The ways in before a session: password, Touch ID (only at the Mac), the passkey of an added iPhone, adding an iPhone with
# the link the Mac shows -- small bodies only.
SIGN_IN = ("/api/setup", "/api/login", "/api/touchid", "/api/touchid/switch", "/api/passkey/options", "/api/passkey/login",
           "/api/pair/begin", "/api/pair/finish")
# What stays at the Mac, whoever asks from elsewhere, also with Face ID: who gets in and how (access, devices, pairing,
# password, data key), whose code runs (installing updates; where they come from: a setting, see /api/config), setting up
# the assistant, loading a backup, resetting, deleting Kontor's data -- and what acts on this Mac itself (its windows, its
# files, Time Machine, the MoneyMoney database).
MAC_ONLY = frozenset(("/api/sync/look", "/api/password", "/api/remote", "/api/devices/pair", "/api/devices/set", "/api/devices/remove", "/api/update/install", "/api/backup/restore",
                      "/api/reset", "/api/key/renew", "/api/uninstall", "/api/storage/notice", "/api/mac-app/open", "/api/timemachine-exclusion", "/api/quit",
                      "/api/history/mm-import", "/api/history/mm-reveal", "/api/file/choose", "/api/file/open", "/api/file/reveal", "/api/receipts/open",
                      "/api/assistant/settings", "/api/assistant/check", "/api/assistant/update-all", "/api/assistant/runtime/install",
                      "/api/assistant/runtime/remove", "/api/assistant/model/files", "/api/assistant/model/download", "/api/assistant/model/cancel",
                      "/api/assistant/model/delete", "/api/assistant/web", "/api/assistant/server", "/api/assistant/memory/import", "/api/assistant/memory/import/undo", "/api/python", "/api/warehouse"))
# Requests that change nothing: from another device without Face ID (reading, computing what something would do, asking
# the assistant, locking, the challenge for a confirmation). Every other request from another device changes something and
# waits for Face ID on the iPhone it was signed in from (service: _remote_check) -- one not named here is a change.
CONFIRM_FREE = frozenset(("/api/lock", "/api/confirm", "/api/rules/preview", "/api/bookings/plan", "/api/check", "/api/report", "/api/report/rebuild",
                          "/api/bookings/refresh", "/api/properties/calculate", "/api/assistant/ask", "/api/assistant/add", "/api/assistant/stop", "/api/assistant/reset", "/api/assistant/page",
                          "/api/assistant/listen", "/api/assistant/transcribe", "/api/assistant/attach"))
# ... and requests that change something only as they are asked: a sync books only when it is not a test run (a test run from
# another device writes nothing into MoneyMoney, not even waiting categories); a click on the assistant's card counts when it
# says yes -- to changes, and to fetches from the internet (they send search words out)
CONFIRM_MAYBE = frozenset(("/api/run", "/api/assistant/confirm"))
CONFIRM_HEADER_MAX = 6000
# Kontor never sits behind a proxy: a request passed on ("tailscale serve", Funnel, any other) would arrive from this Mac
# itself -- one that carries a proxy's headers is never answered (_proxied)
PROXIED = re.compile(r"(?i)forwarded|x-forwarded-.*|x-real-ip|x-original-forwarded-for|true-client-ip|x-client-ip|x-cluster-client-ip|cf-connecting-ip|tailscale-.*")
QUIT_PAUSE = 0.5                        # Kontor beenden: the answer goes out first
EXPOSURE_SECONDS = 60                   # how old the check of "tailscale serve"/Funnel may be (App.exposed: looked at anew in the background)
EXPOSURE_RETRY = 5                      # ... after a look without an answer: the next one after these seconds,
EXPOSURE_YOUNG = 180                    # ... in the first minutes after the start (Tailscale may come up later): every EXPOSURE_RETRY
EXPOSURE_TRIES = 3                      # ... never known since the start: "unknown" once so many looks in a row went without an answer
EXPOSURE_WAIT = 2.0                     # a sign-in at the Mac right after the start waits for the first look until so long after the start (then it goes)
EXPOSURE_FIRST = 20                     # ... and no longer than this after the start in all: a Tailscale that does not answer
                                        # (each look waits for its timeouts, up to ~2 min for three) counts as "unknown" then
EXPOSURE_LOCK = threading.Lock()
EXPOSURE_CV = threading.Condition(EXPOSURE_LOCK)
ACL_LOCK = threading.Lock()             # one look at Tailscale's rules at a time (App.remote_acl)


def tls_connection(conn: Any) -> bool:
    """The request came over https (Kontor's address in the Tailscale network with its certificate)."""
    return isinstance(conn, ssl.SSLSocket)


def remote_change(path: str, body: dict) -> bool:
    """Does this request from another device change something (and wait for Face ID)?"""
    if path in CONFIRM_FREE:
        return False
    if path == "/api/run":
        return body.get("dry_run") is False
    if path == "/api/assistant/confirm":
        return body.get("ok") is True
    return True

_KONTOR_FILE = re.compile(r"(?:^|\s)(?:(?:accounting|auth|cf-ids|config|dataset|plan|receipts|receipt-auto|receipt-hints|letters|made|safety|state|transactions|categories|mm-history|assistant-changes|assistant-web|warehouse(?:-key)?|actions|by-hand(?:-id)?|devices|memory-[a-z]+(?:-\d{4,6})?)"
                          r"\.json(?:\.enc)?(?:\.tmp|\.renew|\.left|\.damaged-[\d-]+)?"
                          r"|moneymoney-ledger\.bin(?:\.enc)?(?:\.tmp|\.renew|\.left|\.damaged-[\d-]+)?|kontor\.log[\w.]*|service\.(?:out\.log|err\.log|lock|quit(?:\.tmp)?)|key\.json(?:\.tmp)?|key\.lock"
                          r"|start\.json(?:\.tmp)?|tls|accounting|assistant|chats)(?=\s|$)")


def _disposition(kind: str, name: str) -> str:
    """Content-Disposition for a file of the user's, any name: an ASCII stand-in and the name itself (RFC 6266/5987) -- a header
    holds only Latin-1, so a name with € or an emoji would otherwise break the answer."""
    plain = "".join(c if " " <= c <= "~" and c not in '"\\;' else "_" for c in name) or "file"
    return "%s; filename=\"%s\"; filename*=UTF-8''%s" % (kind, plain, quote(name, safe=""))


def _remove_own_files(data: str, keep: List[str]) -> Tuple[List[str], List[str]]:
    """Deletes Kontor's own files in the data folder; the folder itself when nothing else is left. Returns (names of files that
    are not Kontor's -- they stay, names of Kontor's files that could not be removed); kept ones (receipts) stay silently."""
    from receipts import _canon
    foreign, failed, kept = [], [], False
    # the key file goes last, and only when no encrypted file is left (a key is never deleted while data it opens remain)
    keys = ("key.json",)
    for name in sorted(os.listdir(data), key=lambda n: (n in keys, n)):
        full = os.path.join(data, name)
        if name in keys and any(n.endswith((".enc", ".enc.tmp", ".enc.renew")) for n in storage_names(data)):
            failed.append(name); continue
        if any(_canon(full) == k or k.startswith(_canon(full).rstrip(os.sep) + os.sep) for k in keep):
            kept = True; continue
        if not _KONTOR_FILE.fullmatch(name):
            foreign.append(name); continue
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full)
            else:
                os.remove(full)
        except OSError:
            log.exception("Not removed: %s", name)
            failed.append(name)
    if not (foreign or failed or kept):
        try:
            os.rmdir(data)
        except OSError:
            pass
    return foreign, failed


def _remove_tree(path: str, keep: List[str]) -> bool:
    """Deletes path, except what is in keep (canonical paths: files or folders, with what lies in them; their parents stay as
    far as needed). True when done -- also when only kept things are left."""
    from receipts import _canon
    cp = _canon(path)
    inside = [k for k in keep if k == cp or k.startswith(cp.rstrip(os.sep) + os.sep)]
    try:
        if not inside:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path)
            else:
                os.remove(path)
            return True
        if cp in inside:
            return True
        for name in os.listdir(path):
            if not _remove_tree(os.path.join(path, name), keep):
                return False
        return True
    except OSError:
        log.exception("Not removed: %s", os.path.basename(path))
        return False


# Everything the pages can have this Mac do outside Kontor goes through the four small functions below -- each takes a path (or
# a text for a window) and nothing else, and none can start a program, open a page or an address:
DOCUMENTS = frozenset((".pdf", ".png", ".jpg", ".jpeg", ".heic", ".gif", ".tif", ".tiff", ".bmp", ".webp", ".txt", ".csv", ".rtf", ".md", ".xlsx", ".xls",
                       ".docx", ".doc", ".pptx", ".ppt", ".numbers", ".pages", ".key", ".eml", ".msg"))      # (an archive unpacks itself: shown)


def show_in_finder(path: str, select: bool = False) -> None:
    """Finder shows a folder's content; a file -- and anything that only looks like a folder (a program, a package) -- is
    selected in its folder, never opened."""
    path = os.path.abspath(path)
    plain_folder = os.path.isdir(path) and not os.path.splitext(os.path.basename(path.rstrip(os.sep)))[1]
    subprocess.Popen(["open", "-a", "Finder", path] if plain_folder and not select else ["open", "-R", path])


def open_document(path: str) -> None:
    """A document opens in its own app (types of documents only: a page, a link, a script or a program is shown in Finder)."""
    path = os.path.abspath(path)
    if os.path.isfile(path) and os.path.splitext(path)[1].lower() in DOCUMENTS:
        subprocess.Popen(["open", path])
    else:
        show_in_finder(path, select=True)


def choose_on_mac(folder: bool, prompt: str) -> Optional[str]:
    """macOS' own window to choose a file or folder: its path, "" when closed without one, None when nobody answered."""
    prompt = re.sub(r"[^\w .,:;!?()\-–äöüÄÖÜß]", "", prompt)[:120]                 # a plain line of text: nothing that could end or leave it
    script = 'POSIX path of (choose %s with prompt "%s")' % ("folder" if folder else "file", prompt)
    try:
        r = subprocess.run(["osascript", "-e", 'tell application "System Events" to activate', "-e", script], capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        return None
    return r.stdout.strip() if r.returncode == 0 else ""


def timemachine_set(exclude: bool, path: str) -> Tuple[bool, str]:
    """Leaves Kontor's data folder out of Time Machine backups, or takes it in again."""
    try:
        r = subprocess.run(["tmutil", "addexclusion" if exclude else "removeexclusion", path], capture_output=True, text=True, timeout=30)
        return r.returncode == 0, (r.stdout + r.stderr).strip()
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        return False, str(e)


def timemachine_status(path: str) -> str:
    """'ausgeschlossen' / 'gesichert' / 'unbekannt' (tmutil isexcluded, nur macOS)."""
    try:
        r = subprocess.run(["tmutil", "isexcluded", path], capture_output=True, text=True, timeout=10)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return "unknown"
    out = r.stdout or ""
    return "excluded" if "[Excluded]" in out else "backed_up" if "[Included]" in out else "unknown"


VERSION_SETTLED = 5.0                   # seconds VERSION must lie unchanged before the service restarts on it (code_settled)
GIT_LOCK_LEFT = 600.0                   # ... and a .git/index.lock older than this was left behind by a git that ended (it holds it for seconds)
_LOCKS_SAID: Set[str] = set()           # program folders whose left-behind lock was written to the log (once)


def code_settled(folder: str, now: Optional[float] = None) -> bool:
    """A new version in the program folder is all there: git writes VERSION before kontor.py, src/ and web/ (git pull, the
    reset in install.sh), so the service restarts on it only once VERSION has lain unchanged for a few seconds and git is not
    at work there (no .git/index.lock) -- never on a mix of old and new files. (Kontor's own update writes VERSION last.)
    A lock that has lain there for minutes is no git at work: one that ended left it behind -- it holds nothing back (said
    in the log once), else the service would never restart by itself again."""
    now = time.time() if now is None else now
    try:
        age = now - os.path.getmtime(os.path.join(folder, "VERSION"))
    except OSError:
        return False
    lock = os.path.join(folder, ".git", "index.lock")
    try:
        held = abs(now - os.path.getmtime(lock))
    except OSError:
        held = None                                      # no lock: git is not at work
    if held is not None and held < GIT_LOCK_LEFT:
        return False
    if held is not None and lock not in _LOCKS_SAID:
        _LOCKS_SAID.add(lock)
        log.warning("A lock of git lies in the program folder for %d min (.git/index.lock, left behind) -- not waited for", held // 60)
    return abs(age) >= VERSION_SETTLED


def restart_process(app: Optional["App"] = None) -> None:
    """Prozess durch sich selbst ersetzen (neuer Code). Gleiche Prozessnummer, launchd bemerkt nichts;
    offene Sockets und die Sperrdatei werden dabei geschlossen (nicht vererbbar). The assistant's model ends before."""
    if app is not None:
        app.assistant_stop()
    logging.shutdown()
    if pyboot.starter():                    # run by a starter (Kontor's own Python): it starts anew and decides which Python serves
        os._exit(pyboot.EX_RESTART)
    try:                                    # Kontor's own kontor.py, never the file sys.argv names (the words after it: Kontor's commands only)
        os.execv(sys.executable, [sys.executable, os.path.join(HERE, "kontor.py")] + sys.argv[1:])
    except OSError:  # pragma: no cover - dann eben beenden; launchd (KeepAlive) startet neu
        os._exit(0)


class _Server(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def handle_error(self, request, client_address):
        et, ev = sys.exc_info()[:2]
        if et in (BrokenPipeError, ConnectionResetError, ssl.SSLError, TimeoutError):
            log.debug("Connection %s: %s", client_address[0], ev)
            return
        log.exception("Error handling request from %s", client_address[0])


def serve(app: App) -> None:
    """Oberflaeche auf 127.0.0.1 (immer, http -- fuer den Mac mit Touch ID) und zusaetzlich auf der
    eingestellten Tailscale-Adresse (fuer das iPhone; mit TLS, wenn ein Zertifikat eingetragen ist)."""
    sys.setswitchinterval(0.0005)           # a click is answered at once while a report is worked out beside it (Python lets a busy thread go on ten times as long)
    ui = app.config.get("ui", {}) or {}
    extra = (ui.get("bind") or "127.0.0.1").strip()
    if not bind_allowed(extra):
        log.error("Bind address %s not allowed -- 127.0.0.1 only", extra)
        extra = "127.0.0.1"
    port = int(ui.get("port") or 8765)
    app.exposure_tick(fresh=True)           # "tailscale serve"/Funnel: looked at at once (a sign-in at this Mac's address waits a moment for it)
    handler = make_handler(app)
    servers = []
    try:
        servers.append(("http", "127.0.0.1", _Server(("127.0.0.1", port), handler)))
    except OSError as e:
        log.error("Port %d on 127.0.0.1 not usable (%s) -- is Kontor already running? Change the port in the settings.", port, e)
        raise SystemExit(2)
    app._handler = handler
    try:
        app.assistant                       # a model left over from before this start is ended
    except StoreLocked:                     # it reads the data: made with its first use after the sign-in
        app._assistant = None
    atexit.register(app.assistant_stop)

    def _term(signum, frame):               # the service is ended (launchd, logout): the model ends first, then as before
        app.assistant_stop()
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        os.kill(os.getpid(), signal.SIGTERM)
    try:
        signal.signal(signal.SIGTERM, _term)
    except ValueError:  # pragma: no cover - not the main thread (tests)
        pass
    app.start_remote()                      # zweiter Zugang (Tailscale); sonst spaeter erneut vom Zeitplaner
    app.restart_allowed = True
    for line in pyboot.serves():            # Kontor serves: said to the starter when one runs this service (pyboot.py) -- and what
        log.error(line)                     # there is to say about an own Python that ended before it got this far
    threading.Thread(target=app.harden_python, name="kontor-harden", daemon=True).start()
    threading.Thread(target=app.scheduler, daemon=True).start()
    log.info("Kontor %s: UI at %s (data %s)", version(),
             ", ".join("%s://%s:%d/" % (sc, h, port) for sc, h, _ in servers + ([(app.remote_listening[0], app.remote_listening[1], None)] if app.remote_listening else [])),
             "encrypted" if app.store.encrypted else "KLARTEXT")
    try:
        servers[0][2].serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.stop.set()
        for _, _, srv in servers:
            srv.shutdown() if srv is not servers[0][2] else None
            srv.server_close()
