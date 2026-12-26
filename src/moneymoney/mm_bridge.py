"""MoneyMoney-Anbindung ueber die offizielle Skript-Schnittstelle (osascript/JXA).

Einzige Stelle, die mit MoneyMoney spricht. Alles andere arbeitet auf den
hier gelieferten Python-Objekten (siehe model.py).

Eigenschaften:
  * startet MoneyMoney nie selbst (pgrep-Pruefung vor jedem Aufruf)
  * erkennt gesperrte Datenbank und fehlende Automations-Berechtigung
  * jeder Aufruf mit Zeitlimit (ein offener Dialog in MoneyMoney blockiert sonst)
  * Probelauf: Schreibbefehle werden nur protokolliert
  * Datumsfelder: MoneyMoney exportiert lokale Mitternacht als UTC-Zeitpunkt;
    hier wird in lokale Zeit zurueckgerechnet, sonst rutscht das Datum um
    einen Tag (CET/CEST).
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import time
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional
import mm_plist
from i18n import tr

log = logging.getLogger("kontor.bridge")

HERE = os.path.dirname(os.path.abspath(__file__))
JXA_FILE = os.path.join(HERE, "mm_bridge.jxa")
TIMEOUT_SECONDS = 120

# Einzige Befehle, die an MoneyMoney gehen. Ueberweisungen/Lastschriften
# (createBankTransfer, createDirectDebit) sind hier UND in mm_bridge.jxa gesperrt.
ALLOWED_METHODS = frozenset(["exportAccounts", "exportCategories", "exportTransactions",
                             "exportPortfolio", "addTransaction", "setTransaction"])


class MoneyMoneyError(Exception):
    """Allgemeiner Fehler der Skript-Schnittstelle."""


class MoneyMoneyNotRunning(MoneyMoneyError):
    pass


class MoneyMoneyLocked(MoneyMoneyError):
    pass


class MoneyMoneyNotPermitted(MoneyMoneyError):
    pass


class MoneyMoneyEmpty(MoneyMoneyError):
    """MoneyMoney answered nothing (seen when it exports too much at once): core.read_transactions reads in smaller pieces."""


class MoneyMoneyTimeout(MoneyMoneyError):
    """No answer in time: for a write it is unknown whether MoneyMoney carried it out -- never tried again blindly."""


def is_running() -> bool:
    try:
        r = subprocess.run(["pgrep", "-x", "MoneyMoney"], capture_output=True, timeout=10)
        return r.returncode == 0
    except Exception:  # pragma: no cover - pgrep fehlt nur auf Nicht-macOS
        return False


def local_date(value: Any) -> Optional[date]:
    """plist-Datum (naiv, UTC) -> lokales Datum."""
    if value is None:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone().date()
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def local_datetime(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone()
    return None



# -- Namen ------------------------------------------------------------------
# Kontor separates the levels of a category path with " / " and shows them with "\u203a" (model.norm_cat); MoneyMoney allows both
# within a name ("Steuern / Abgaben", any name). Read from MoneyMoney, such a character in a name becomes a look-alike that is no
# separator -- a slash with a space or a name's edge on both sides U+2215, U+203A as U+02C3 --, so the category stays one, as
# there. A category's name and path as MoneyMoney writes them stay with it ("mm_name", "mm_path"): what Kontor sends to MoneyMoney
# is always that text (mm_categories.booking_category, index), never one turned back. Only here: everything else in Kontor sees
# the names as read.
_IN_NAME = re.compile(r"(?<![^\s\\])/(?![^\s\\])|\u203a")
_READ = {"/": "\u2215", "\u203a": "\u02c3"}


def as_read(text: Any) -> Any:
    """A name or path ("A\\B") from MoneyMoney as Kontor holds it: a separator of Kontor's within a name as its look-alike."""
    return _IN_NAME.sub(lambda m: _READ[m.group()], text) if isinstance(text, str) else text


def read_names(rows: Any, keys, keep: bool = False) -> Any:
    """The names in MoneyMoney's export (keys of each row: a category's name and path, a transaction's category) as Kontor
    holds them (as_read); keep: MoneyMoney's own text stays beside it ("mm_" + key) where it differs. Every way that reads
    from MoneyMoney, the stand-ins of the tests too, goes through here."""
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, dict):
            for k in keys:
                if isinstance(r.get(k), str):
                    read = as_read(r[k])
                    if keep and read != r[k]:
                        r["mm_" + k] = r[k]
                    r[k] = read
    return rows


class Bridge:
    by_text = True          # export_transactions takes known (a stand-in without it is asked without)

    def __init__(self, dry_run: bool = True, timeout: int = TIMEOUT_SECONDS):
        self.dry_run = dry_run
        self.timeout = timeout
        self.written: List[Dict[str, Any]] = []   # im Probelauf: was geschrieben worden waere
        self.quiet = False                        # quick checks every 30 s: log only what is slow or goes wrong (locked: not even that)

    # -- Low level ---------------------------------------------------------

    def _call(self, method: str, args: Optional[Dict[str, Any]]) -> str:
        if method not in ALLOWED_METHODS:
            raise MoneyMoneyError(tr("s_befehl_nicht_erlaubt_s") % method)
        if not is_running():
            raise MoneyMoneyNotRunning(tr("s_moneymoney_laeuft_nicht"))
        payload = json.dumps({"method": method, "args": args}, ensure_ascii=False)
        t0 = time.time()
        if not self.quiet:
            log.debug("MoneyMoney %s (%s)", method, ", ".join(sorted(args or {})))      # only the names of the arguments: no amounts, payees or texts
        try:
            r = subprocess.run(
                ["osascript", "-l", "JavaScript", JXA_FILE],          # what is asked never as an argument: every program of the Mac reads those
                input=payload, capture_output=True, text=True, encoding="utf-8", timeout=self.timeout,
            )
        except subprocess.TimeoutExpired:
            log.error("MoneyMoney %s: timeout of %ds exceeded", method, self.timeout)
            raise MoneyMoneyTimeout(
                tr("s_moneymoney_antwortet_nicht_zeitlimit_d") % self.timeout)
        took = time.time() - t0
        if not self.quiet or took > 5:
            log.debug("MoneyMoney %s: status %d, %d chars, %.1f s", method, r.returncode, len(r.stdout or ""), took)
        if r.returncode != 0:
            err = (r.stderr or r.stdout or "").strip().replace(JXA_FILE + ": ", "")      # without the path of the script
            low = err.lower()
            locked = "locked" in low or "gesperrt" in low or "verschl" in low or "password" in low or "passwort" in low
            if not (self.quiet and locked):
                (log.info if locked else log.warning)("MoneyMoney %s: %s", method, err[:500])
            if "-1743" in err or "not permitted" in low or "nicht erlaubt" in low or "nicht berechtigt" in low:
                raise MoneyMoneyNotPermitted(
                    tr("s_keine_berechtigung_moneymoney_zu_steue_2") + err)
            if locked:
                raise MoneyMoneyLocked(tr("s_moneymoney_datenbank_ist_gesperrt_orig") + err)
            if "-600" in err or "-10810" in err:
                raise MoneyMoneyNotRunning(tr("s_moneymoney_nicht_erreichbar_original") + err)
            raise MoneyMoneyError(tr("s_moneymoney_fehler_bei_s_s") % (method, err))
        return r.stdout

    @staticmethod
    def _plist(text: str, known: Optional[Dict[bytes, Any]] = None) -> Any:
        text = text.strip()
        if not text:
            raise MoneyMoneyEmpty(tr("s_leere_antwort_von_moneymoney"))
        try:
            return mm_plist.loads(text, known)
        except Exception as e:
            raise MoneyMoneyError(tr("s_antwort_ist_keine_property_list") % e)

    # -- Lesen -------------------------------------------------------------

    def export_accounts(self) -> List[Dict[str, Any]]:
        try:
            raw = self._plist(self._call("exportAccounts", None))
        except (MoneyMoneyNotRunning, MoneyMoneyLocked, MoneyMoneyNotPermitted):
            raise                       # not reachable: asking again in another form changes nothing
        except MoneyMoneyError:
            raw = self._plist(self._call("exportAccounts", {"as": "plist"}))
        if not isinstance(raw, list):
            raise MoneyMoneyError(tr("s_kontenexport_hat_unerwartetes_format"))
        return raw

    def export_categories(self) -> List[Dict[str, Any]]:
        try:
            raw = self._plist(self._call("exportCategories", None))
        except (MoneyMoneyNotRunning, MoneyMoneyLocked, MoneyMoneyNotPermitted):
            raise
        except MoneyMoneyError:
            raw = self._plist(self._call("exportCategories", {"as": "plist"}))
        return read_names(raw, ("name", "path"), keep=True) if isinstance(raw, list) else []

    def export_transactions(self, from_date: date, to_date: Optional[date] = None,
                            account: Optional[str] = None, known: Optional[Dict[bytes, Any]] = None) -> List[Dict[str, Any]]:
        """known: what the reads before made of each transaction (mm_plist) -- one whose text is the same comes as that."""
        args: Dict[str, Any] = {"fromDate": from_date.isoformat(), "as": "plist"}
        if to_date is not None:
            args["toDate"] = to_date.isoformat()
        if account:
            args["fromAccount"] = account
        raw = self._plist(self._call("exportTransactions", args), known)
        if isinstance(raw, dict):
            raw = raw.get("transactions", [])
        if not isinstance(raw, list):
            raise MoneyMoneyError(tr("s_umsatzexport_hat_unerwartetes_format"))
        return read_names(raw, ("category", "categoryPath"))

    def export_portfolio(self, account: str) -> List[Dict[str, Any]]:
        raw = self._plist(self._call("exportPortfolio", {"fromAccount": account, "as": "plist"}))
        if isinstance(raw, dict):
            raw = raw.get("portfolio", raw.get("securities", []))
        return raw if isinstance(raw, list) else []

    # -- Schreiben (nur manuelle Konten) ---------------------------------

    def add_transaction(self, account_ref: str, booking_date: date, payee: str,
                        amount: float, purpose: str = "", category: Optional[str] = None) -> None:
        """A new booking in an offline account, addressed by its UUID only -- never by a name (two accounts may carry the same
        one), and one attempt only: after an error or a timeout it is not tried again in another form (it may have been
        carried out). MoneyMoney itself accepts this only for offline accounts."""
        args: Dict[str, Any] = {
            "toAccount": account_ref,
            "onDate": booking_date.isoformat(),
            "to": payee,
            "amount": round(float(amount), 2),
        }
        if purpose:
            args["purpose"] = purpose
        if category:
            args["category"] = category
        if self.dry_run:
            log.info("DRY RUN addTransaction (%s)", ", ".join(sorted(args)))      # no amount, payee or purpose in the log
            self.written.append({"method": "addTransaction", "args": args})
            return
        try:
            self._call("addTransaction", args)
        except (MoneyMoneyNotRunning, MoneyMoneyLocked, MoneyMoneyNotPermitted, MoneyMoneyTimeout):
            raise
        except MoneyMoneyError as e:
            raise MoneyMoneyError(tr("s_buchung_konnte_nicht_angelegt_werden") % e)
        self.written.append({"method": "addTransaction", "args": dict(args)})

    def set_transaction(self, tx_id: int, category: Optional[str] = None) -> None:
        """The category of a transaction -- the only thing Kontor changes in a transaction (never its comment, mm_bridge.jxa)."""
        args: Dict[str, Any] = {"id": int(tx_id)}
        if category is not None:
            args["categoryTo"] = category
        if len(args) == 1:
            return
        if self.dry_run:
            log.info("DRY RUN setTransaction (%s)", ", ".join(sorted(args)))      # no category in the log
            self.written.append({"method": "setTransaction", "args": args})
            return
        self._call("setTransaction", args)
        self.written.append({"method": "setTransaction", "args": args})

