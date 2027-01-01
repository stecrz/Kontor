"""Datenmodell: Konten, Kontenbaum, Umsaetze, Salden zum Stichtag.

Reine Logik ohne MoneyMoney-Zugriff -- vollstaendig ohne macOS testbar.
"""
from __future__ import annotations

import dataclasses

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Context, Decimal
from functools import lru_cache
from operator import attrgetter
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from mm_bridge import local_date, local_datetime
from i18n import tr

UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")

# Namen der Wurzel, die MoneyMoney im Export als erste Zeile liefert
ROOT_NAMES = {"alle konten", "all accounts"}



_CAT_SPLIT = re.compile(r"\s*\\\s*|\s+/\s+|\s*\u203a\s*")


@lru_cache(maxsize=4096)
def norm_cat(path: str) -> str:
    """Kategoriepfad vereinheitlichen: 'A\\B' (MoneyMoney), 'A / B' (Kontors Schluessel) und 'A › B' (wie Kontor ihn zeigt)
    werden zu 'A / B' (Teile getrimmt). Ein Schraegstrich ohne Leerzeichen gehoert zum Namen ('Strom/Gas'); mit Leerzeichen oder
    ein '›' im Namen einer Kategorie in MoneyMoney kommt nie hier an -- mm_bridge.as_read liest sie als Zeichen, die nicht trennen."""
    parts = [p.strip() for p in _CAT_SPLIT.split(str(path or ""))]
    return " / ".join(p for p in parts if p)


def legacy_cat(path: str) -> str:
    """A category path read with every slash as a level (also one within a name, read as its look-alike: mm_bridge.as_read): for
    matching names written by hand."""
    parts = [p.strip() for p in re.split(r"[\\/\u203a\u2215\u02c3]", str(path or ""))]
    return " / ".join(p for p in parts if p)


@dataclass
class Account:
    uuid: str
    name: str
    type: str
    group: bool
    indentation: int
    balance: float
    currency: str
    iban: Optional[str] = None
    account_number: Optional[str] = None
    bank_code: Optional[str] = None
    owner: Optional[str] = None
    portfolio: bool = False
    refresh: Optional[datetime] = None
    parent: Optional[str] = None
    children: List[str] = field(default_factory=list)
    path: str = ""

    @property
    def offline(self) -> bool:
        """Manuell gepflegtes Konto: keine Gruppe, kein Depot, nie von einer Bank/Extension
        aktualisiert (Extension-Konten wie PayPal haben keine Bankleitzahl, aber einen
        Aktualisierungszeitpunkt). MoneyMoney selbst verweigert Buchungen in Online-Konten
        zusaetzlich -- diese Erkennung dient der Anzeige und als erste Schranke."""
        if self.group or self.portfolio:
            return False
        refreshed = self.refresh is not None and self.refresh.year >= 2005
        return not refreshed and not (self.bank_code or "").strip()


@dataclass
class Tx:
    id: int
    account_uuid: str
    booking_date: date
    value_date: Optional[date]
    amount: float
    currency: str
    name: str = ""
    purpose: str = ""
    booking_text: str = ""
    category: str = ""
    category_path: str = ""
    counter_iban: str = ""
    booked: bool = True
    checkmark: bool = False
    comment: str = ""
    mm_category_path: Optional[str] = None      # Original aus MoneyMoney, wenn category_path von Kontor ueberlagert wurde
    # shown in a transaction's details only (as MoneyMoney exports them, where it does): the other side's bank code or BIC,
    # the SEPA references
    counter_bic: str = ""
    e2e: str = ""
    mandate: str = ""
    creditor_id: str = ""

    @property
    def text(self) -> str:
        return " ".join(x for x in (self.name, self.purpose, self.booking_text, self.comment) if x)


# ---------------------------------------------------------------------------
# Konvertierung aus dem MoneyMoney-Export
# ---------------------------------------------------------------------------

def _balance(raw: Any) -> float:
    """MoneyMoney gives a balance as a list of [amount, currency] pairs: the first one is the account's own."""
    if isinstance(raw, list):
        pair = raw[0] if raw else None
        return float(pair[0]) if isinstance(pair, (list, tuple)) and len(pair) >= 2 else 0.0
    return float(raw) if isinstance(raw, (int, float)) else 0.0


def accounts_from_export(raw: List[Dict[str, Any]]) -> Dict[str, Account]:
    """Kontenliste des Exports -> Baum (Eltern/Kinder ueber Einrueckung)."""
    accounts: Dict[str, Account] = {}
    order: List[Account] = []
    for r in raw:
        uuid = str(r.get("uuid") or "")
        if not uuid:
            continue
        bal = _balance(r.get("balance"))
        acc = Account(
            uuid=uuid,
            name=str(r.get("name") or ""),
            type=str(r.get("type") or ""),
            group=bool(r.get("group", False)),
            indentation=int(r.get("indentation") or 0),
            balance=bal,
            currency=str(r.get("currency") or "EUR"),
            iban=(str(r.get("iban")) if r.get("iban") else None),
            account_number=(str(r.get("accountNumber")) if r.get("accountNumber") else None),
            bank_code=(str(r.get("bankCode")) if r.get("bankCode") else None),
            owner=(str(r.get("owner")) if r.get("owner") else None),
            portfolio=bool(r.get("portfolio", False)),
            refresh=local_datetime(r.get("refreshTimestamp")),
        )
        if acc.iban is None and acc.account_number and re.match(r"^[A-Z]{2}\d{2}[A-Z0-9]{10,30}$", acc.account_number):
            acc.iban = acc.account_number
        accounts[uuid] = acc
        order.append(acc)

    # Baum: Stack nach Einrueckung; die Wurzel "Alle Konten" wird uebersprungen
    stack: List[Account] = []
    for acc in order:
        if acc.indentation == 0 and acc.name.strip().lower() in ROOT_NAMES and acc.group:
            stack = [acc]
            acc.path = ""
            continue
        while stack and stack[-1].indentation >= acc.indentation:
            stack.pop()
        parent = stack[-1] if stack else None
        if parent is not None and parent.name.strip().lower() in ROOT_NAMES and parent.indentation == 0:
            acc.parent = None
            acc.path = acc.name
        elif parent is not None:
            acc.parent = parent.uuid
            parent.children.append(acc.uuid)
            acc.path = (parent.path + " / " + acc.name) if parent.path else acc.name
        else:
            acc.parent = None
            acc.path = acc.name
        if acc.group:
            stack.append(acc)
    return accounts


def _ref(v: Any) -> str:
    """A SEPA reference as MoneyMoney exports it -- "NOTPROVIDED" (the sender gave none) is none."""
    s = str(v or "").strip()
    return "" if s.upper() == "NOTPROVIDED" else s[:140]


_TX_VALUES = attrgetter(*(f.name for f in dataclasses.fields(Tx)))
_DAYS_AT = [i for i, f in enumerate(dataclasses.fields(Tx)) if f.name in ("booking_date", "value_date")]


def tx_from_export(raw: List[Dict[str, Any]], known: Optional[Dict[bytes, tuple]] = None) -> List[Tx]:
    """The transactions of MoneyMoney's export. known: what each text of a transaction came to, noted here -- those the export
    already took from there (mm_plist) are a tuple: the values only, never a Tx (Kontor changes the category of those it holds),
    and for its days the points in time MoneyMoney gave: which day that is depends on the time zone the Mac is in now."""
    out: List[Tx] = []
    days: Dict[Any, Optional[date]] = {}          # (within this read)
    first, second = _DAYS_AT
    for r in raw:
        if type(r) is tuple:
            t = Tx(*r)
            for at in (r[first], r[second]):
                if at not in days:
                    days[at] = local_date(at)
            t.booking_date, t.value_date = days[r[first]], days[r[second]]
            out.append(t)
            continue
        bd = local_date(r.get("bookingDate"))
        if bd is None:
            continue
        t = Tx(
            id=int(r.get("id") or 0),
            account_uuid=str(r.get("accountUuid") or ""),
            booking_date=bd,
            value_date=local_date(r.get("valueDate")),
            amount=float(r.get("amount") or 0.0),
            currency=str(r.get("currency") or "EUR"),
            name=str(r.get("name") or ""),
            purpose=str(r.get("purpose") or ""),
            booking_text=str(r.get("bookingText") or ""),
            category=str(r.get("category") or ""),
            category_path=str(r.get("categoryPath") or r.get("category") or ""),
            counter_iban=str(r.get("accountNumber") or "").replace(" ", "").upper(),
            booked=bool(r.get("booked", True)),
            checkmark=bool(r.get("checkmark", False)),
            comment=str(r.get("comment") or ""),
            counter_bic=str(r.get("bankCode") or "").strip(),
            e2e=_ref(r.get("endToEndReference")),
            mandate=_ref(r.get("mandateReference")),
            creditor_id=_ref(r.get("creditorId")),
        )
        out.append(t)
        mark = getattr(r, "mark", None) if known is not None else None
        if mark is not None:
            values = list(_TX_VALUES(t))
            values[first], values[second] = r.get("bookingDate"), r.get("valueDate")
            known[mark] = tuple(values)
    out.sort(key=lambda t: (t.booking_date, t.id))
    return out


# ---------------------------------------------------------------------------
# Kontenbaum
# ---------------------------------------------------------------------------

# Kontor's mark in the purpose of its bookings: "#kontor-<kind>-<...>" -- so everyone sees who made the booking.
MARK = "#kontor-"
TAG_RE = re.compile(r"#kontor-[a-z]+-[A-Za-z0-9\-]+")


def marks_in(text) -> List[str]:
    """Kontor's marks in a text."""
    text = text or ""
    return TAG_RE.findall(text) if MARK in text else []


def has_mark(text) -> bool:
    text = text or ""
    return MARK in text and bool(TAG_RE.search(text))


def kontor_made(t) -> bool:
    """A booking as Kontor makes them: a name and a purpose, nothing a bank adds (no account of the other side, no booking
    text). The purpose of a payment is written by whoever sends it: Kontor's mark in it must never make the payment one of
    Kontor's bookings (a tenant's "Miete April #kontor-gk-1" stays rent, needs a category, and is no transfer) nor its account
    one Kontor books into. The one test for it, wherever a mark is read: cash flow, tax, Kategorisieren, the accounts."""
    return not (t.counter_iban or t.booking_text)


def own_marks(t) -> List[str]:
    """Kontor's marks in a booking's purpose -- none in a payment's (kontor_made)."""
    return marks_in(t.purpose) if MARK in (t.purpose or "") and kontor_made(t) else []


def own_booking(t) -> bool:
    """One of Kontor's own bookings (mirror, interest, value, repayment): its mark in the purpose of a booking as Kontor makes them."""
    return has_mark(t.purpose) and kontor_made(t)


class Ledger:
    """Konten + Umsaetze einer Sitzung, mit In-Memory-Buchungen fuer den Probelauf."""

    def __init__(self, accounts: Dict[str, Account], txs: Iterable[Tx]):
        self.accounts = accounts
        self.txs: List[Tx] = list(txs)
        self.hints: List[str] = []      # Hinweise zu Kontoreferenzen (umbenannt, nur ueber Namen gefunden)
        self.books: Optional[Callable[[str], dict]] = None      # what the companies' files say (accounting.for_values), by area
        self._by_account: Dict[str, List[Tx]] = {}
        for t in self.txs:
            self._by_account.setdefault(t.account_uuid, []).append(t)
        self._next_virtual_id = min([t.id for t in self.txs if t.id <= 0], default=0) - 1     # Kontor's written ones may be in

    # -- Auflösung von Kontoreferenzen -----------------------------------

    def resolve(self, ref: str) -> Account:
        """Kontoreferenz aufloesen. Empfohlen: "UUID | Name" -- die UUID ist massgeblich
        (ueberlebt Umbenennen und Verschieben), der Name dient als Lesehilfe und Rueckfall.
        Auch moeglich: UUID allein, vollstaendiger Pfad 'A / B / C', Pfad-Suffix, eindeutiger Name."""
        ref = (ref or "").strip()
        if not ref:
            raise KeyError("Leere Kontoreferenz.")
        label = None
        if "|" in ref:
            ref, label = (x.strip() for x in ref.split("|", 1))
        if UUID_RE.match(ref):
            acc = self.accounts.get(ref.lower()) or self.accounts.get(ref) or self.accounts.get(ref.upper())
            if acc is not None:
                if label and label != acc.name and not acc.path.endswith(label):
                    self._hint(tr("s_konto_s_heisst_jetzt_s") % (label, acc.path))
                return acc
            if label:
                try:
                    acc = self.resolve(label)
                except KeyError:
                    raise KeyError(tr("s_konto_s_uuid_s_nicht") % (label, ref))
                self._hint(tr("s_konto_s_uuid_s_existiert") % (label, ref, acc.path, acc.uuid))
                return acc
            raise KeyError(tr("s_konto_mit_uuid_s_nicht") % ref)
        norm = " / ".join(p.strip() for p in ref.split("/"))
        exact = [a for a in self.accounts.values() if a.path == norm]
        if len(exact) == 1:
            return exact[0]
        suffix = [a for a in self.accounts.values() if a.path.endswith(norm) and
                  (a.path == norm or a.path.endswith(" / " + norm))]
        if len(suffix) == 1:
            return suffix[0]
        byname = [a for a in self.accounts.values() if a.name == ref]
        if len(byname) == 1:
            return byname[0]
        cands = suffix or byname
        if not cands:
            raise KeyError(tr("s_konto_s_nicht_gefunden") % ref)
        raise KeyError(tr("s_konto_s_ist_mehrdeutig_s") %
                       (ref, "; ".join(a.path for a in cands)))

    def name_of(self, ref: Any) -> str:
        """An account a setting names ("id | name"), for a message: as MoneyMoney calls it now -- the name kept beside its id
        only where the account is gone."""
        try:
            return self.resolve(str(ref or "")).name
        except KeyError:
            return str(ref or "").split("|")[-1].strip()

    def _hint(self, text: str) -> None:
        if text not in self.hints:
            self.hints.append(text)

    def descendants(self, uuid: str, leaves_only: bool = True) -> List[Account]:
        out: List[Account] = []
        acc = self.accounts[uuid]
        for c in acc.children:
            child = self.accounts[c]
            if child.group:
                if not leaves_only:
                    out.append(child)
                out.extend(self.descendants(c, leaves_only))
            else:
                out.append(child)
        return out

    def order(self) -> Dict[str, int]:
        """uuid -> Position in der Seitenleiste von MoneyMoney (Reihenfolge des Exports)."""
        o = self.__dict__.get("_order")
        if o is None or len(o) != len(self.accounts):
            o = {u: i for i, u in enumerate(self.accounts)}
            self._order = o
        return o

    def roots(self) -> List[Account]:
        return [a for a in self.accounts.values() if a.parent is None and a.path]

    # -- Umsaetze und Salden ---------------------------------------------

    def transactions(self, uuid: str, booked_only: bool = True) -> List[Tx]:
        txs = self._by_account.get(uuid, [])
        return [t for t in txs if t.booked] if booked_only else list(txs)

    def month_end_balances(self, uuid: str, months: List[Tuple[int, int]]) -> Dict[str, float]:
        """Saldo am Monatsende fuer viele Monate in einem Durchlauf (rueckwaerts vom aktuellen Saldo)."""
        acc = self.accounts[uuid]
        out: Dict[str, float] = {}
        if acc.group:
            for a in self.descendants(uuid):
                for k, v in self.month_end_balances(a.uuid, months).items():
                    out[k] = round(out.get(k, 0.0) + v, 2)
            return out
        txs = sorted(self.transactions(uuid), key=lambda t: t.booking_date, reverse=True)
        later = 0.0
        i = 0
        for (y, m) in sorted(months, reverse=True):
            end = date(y + (m == 12), 1 if m == 12 else m + 1, 1) - timedelta(days=1)
            while i < len(txs) and txs[i].booking_date > end:
                later += txs[i].amount
                i += 1
            out["%04d-%02d" % (y, m)] = round(acc.balance - later, 2)
        return out

    def balance_at(self, uuid: str, day: date) -> float:
        """Saldo am Ende des Tages `day` (aus aktuellem Saldo rueckgerechnet)."""
        acc = self.accounts[uuid]
        if acc.group:
            return round(sum(self.balance_at(a.uuid, day) for a in self.descendants(uuid)), 2)
        later = sum(t.amount for t in self.transactions(uuid) if t.booking_date > day)
        return round(acc.balance - later, 2)

    def has_history_before(self, uuid: str, day: date) -> bool:
        return any(t.booking_date <= day for t in self.transactions(uuid))

    def earliest_tx(self, uuid: str) -> Optional[date]:
        txs = self.transactions(uuid)
        return txs[0].booking_date if txs else None

    def fetch_kind(self, uuid: str, config: Optional[dict] = None) -> Tuple[str, str]:
        """("online" | "offline", reason key): does MoneyMoney fetch this account from a bank or service, or is it kept by hand?
        MoneyMoney also sets a fetch time on a manual account after a booking, and a bank code can be typed into a manual
        account, so several signs count; your own choice (Sync: "retrieved") comes first. Bookings planned in this run do
        not count."""
        a = self.accounts[uuid]
        ab = (config or {}).get("fetch") or {}

        def marked(key: str) -> bool:
            for r in ab.get(key) or []:
                try:
                    if self.resolve(r).uuid == uuid:
                        return True
                except KeyError:
                    pass
            return False
        refreshed = a.refresh is not None and a.refresh.year >= 2005
        if marked("offline"):
            return "offline", "s_von_dir_festgelegt"
        if marked("online"):
            return "online", "s_von_dir_festgelegt"
        if a.portfolio:
            return ("online", "s_grund_depot") if refreshed else ("offline", "s_depot_ohne_abruf")
        if not refreshed:
            return "offline", "s_grund_offline_konto"
        if uuid in self.kontor_marked():
            return "offline", "s_grund_offline_konto"
        if "offline" in (a.type or "").lower():
            return "offline", "s_grund_offline_konto"
        if not ((a.bank_code or "").strip() or (a.account_number or "").strip() or (a.iban or "").strip()):
            return "offline", "s_grund_offline_konto"
        return "online", ("s_grund_bank" if (a.bank_code or "").strip() else "s_grund_dienst")

    def kontor_marked(self) -> set:
        """Accounts holding a booking of Kontor (its mark) that is in MoneyMoney -- one pass, kept for this ledger. Only a booking
        as Kontor makes them counts: a name, a purpose, nothing a bank adds (no account of the other side, no booking text). The
        purpose of a payment is written by whoever sends it -- a mark in it must never make a bank account one Kontor books into."""
        m = getattr(self, "_marked", None)
        if m is None:
            m = self._marked = {t.account_uuid for t in self.txs if t.id > 0 and own_booking(t)}
        return m

    def writable(self, uuid: str, config: Optional[dict] = None) -> bool:
        """May Kontor book into this account? Only into manually kept ones (fetch_kind "offline"), never into groups or
        portfolios. MoneyMoney refuses bookings in fetched accounts on top."""
        a = self.accounts.get(uuid)
        return a is not None and not a.group and not a.portfolio and self.fetch_kind(uuid, config)[0] == "offline"

    def without_planned(self, keep: Iterable[str] = ()) -> "Ledger":
        """The state in MoneyMoney: without the bookings planned in a run (ledger.post) and their effect on the balances --
        except those written to MoneyMoney in that run (keep: their marks)."""
        keep = set(keep)

        def kept(t: Tx) -> bool:
            return bool(keep) and any("%s|%s" % (t.account_uuid, m) in keep for m in marks_in(t.purpose))
        planned = [t for t in self.txs if getattr(t, "planned", False) and not kept(t)]
        for t in self.txs:
            if getattr(t, "planned", False) and kept(t):
                t.planned = False                   # written to MoneyMoney: kept until the full read brings the real one
        if not planned:
            return self
        accs = {u: dataclasses.replace(a) for u, a in self.accounts.items()}
        for t in planned:
            if t.account_uuid in accs:
                accs[t.account_uuid].balance = round(accs[t.account_uuid].balance - t.amount, 2)
        drop = {id(t) for t in planned}
        out = Ledger(accs, [t for t in self.txs if id(t) not in drop])
        out._next_virtual_id = min([t.id for t in out.txs if t.id <= 0], default=0) - 1
        for k, v in self.__dict__.items():          # read times, period, portfolios, hints ... (no caches: "_...")
            if k not in ("accounts", "txs") and not k.startswith("_"):
                setattr(out, k, v)
        return out

    def fork(self) -> "Ledger":
        """A copy for planning: own account balances and booking lists, the same (unchanged) transactions."""
        out = Ledger({u: dataclasses.replace(a) for u, a in self.accounts.items()}, self.txs)
        out._next_virtual_id = self._next_virtual_id
        out._earnings = self.__dict__.setdefault("_earnings", {})          # (valuation.earnings: kept by content, the same for every copy)
        out.books = self.books
        return out

    # -- In-Memory-Buchung (fuer Probelauf und Reihenfolge innerhalb eines Laufs)

    def post(self, uuid: str, booking_date: date, amount: float, name: str, purpose: str,
             category: str = "") -> Tx:
        acc = self.accounts[uuid]
        t = Tx(id=self._next_virtual_id, account_uuid=uuid, booking_date=booking_date,
               value_date=booking_date, amount=round(amount, 2), currency=acc.currency,
               name=name, purpose=purpose, category=category, category_path=category, booked=True)
        self._next_virtual_id -= 1
        t.planned = True                            # planned in this run (Ledger.without_planned removes it again)
        self.txs.append(t)
        self._by_account.setdefault(uuid, []).append(t)
        self._by_account[uuid].sort(key=lambda x: (x.booking_date, x.id))
        acc.balance = round(acc.balance + t.amount, 2)
        return t

    def own_ibans(self) -> Dict[str, str]:
        out = {}
        for a in self.accounts.values():
            if a.iban:
                out[a.iban.replace(" ", "").upper()] = a.uuid
        return out


# ---------------------------------------------------------------------------
# Datums-Hilfen
# ---------------------------------------------------------------------------

def month_end(y: int, m: int) -> date:
    if m == 12:
        return date(y, 12, 31)
    return date(y, m + 1, 1).fromordinal(date(y, m + 1, 1).toordinal() - 1)


def add_months(d: date, n: int) -> Tuple[int, int]:
    y, m = divmod(d.year * 12 + d.month - 1 + int(n), 12)     # (in one step: a huge n never loops)
    return y, m + 1


def month_key(d: date) -> str:
    return "%04d-%02d" % (d.year, d.month)


def months_between(start: date, end: date) -> List[Tuple[int, int]]:
    out = []
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        out.append((y, m))
        y, m = add_months(date(y, m, 1), 1)
    return out


def _dec(x) -> Decimal:
    """A number as it is written: 4.1 is 4.1, not the binary fraction nearest to it."""
    return x if isinstance(x, Decimal) else Decimal(repr(float(x)))


_EXACT = Context(prec=60)              # products and quotients of amounts: nothing is lost before the cent


def cents(x) -> float:
    """An amount rounded to the cent, half a cent away from zero (as in commerce). round() alone goes by the binary form of the
    number and to the even cent: 0.625 becomes 0.62."""
    return float(_dec(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def part(amount: float, factor: float, per: float = 1) -> float:
    """amount x factor / per to the cent (interest: debt x percent / 100, a share: value x share): computed exactly -- the
    amount in cents, factor and divisor as they are written -- and only then rounded, half a cent away from zero. With floats
    half a cent is lost before rounding: 50,025.00 x 4.1 / 100 is 2,051.025 (2,051.03), as floats 2,051.0249999… (2,051.02)."""
    return cents(_EXACT.divide(_EXACT.multiply(_dec(cents(amount)), _dec(factor)), _dec(per)))


# The largest amount, balance or figure Kontor takes -- from a page, a table of balances, a property calculation (ten
# trillion): beyond every wealth, and far below where sums and a plan grown over twenty years leave what a number holds
# (1e308 as a fixed amount or a balance made the dataset carry Infinity and NaN, which no page reads -- every page stayed empty).
AMOUNT_MAX = 1e13


def shown_eur(x: float) -> str:
    """An amount in a text for the page: with the minus sign, as every figure there (app.js, NF). What goes to MoneyMoney (a
    purpose) and into a letter keeps the hyphen: fmt_eur."""
    return fmt_eur(x).replace("-", "\u2212", 1)


def fmt_eur(x: float) -> str:
    s = "%.2f" % abs(x)
    whole, frac = s.split(".")
    whole = "{:,}".format(int(whole)).replace(",", ".")
    return ("-" if x < 0 else "") + whole + "," + frac + " €"


# ---------------------------------------------------------------------------
# Zwischenspeicher des MoneyMoney-Stands (damit nach einem Neustart nicht erst MoneyMoney gelesen werden muss)
# ---------------------------------------------------------------------------

LEDGER_CACHE_FORMAT = 1


def ledger_to_bytes(ledger: "Ledger", saved_at: Optional[datetime] = None) -> bytes:
    """Konten + Umsaetze als gzip-JSON (Kategorie im Original aus MoneyMoney, nicht die Kontor-Ueberlagerung)."""
    import gzip
    import json
    from dataclasses import fields as dc_fields
    afields = [f.name for f in dc_fields(Account)]
    tfields = [f.name for f in dc_fields(Tx) if f.name != "mm_category_path"]

    def enc(v):
        return v.isoformat() if isinstance(v, (date, datetime)) else v
    accounts = []
    for a in ledger.accounts.values():
        accounts.append([enc(getattr(a, n)) for n in afields])
    # all fields of a booking at once, only its dates written out (a hundred thousand bookings and more: field by field cost seconds)
    from operator import attrgetter
    get = attrgetter(*tfields)
    i_cat = tfields.index("category_path")
    i_dates = [i for i, n in enumerate(tfields) if n in ("booking_date", "value_date")]
    txs = []
    for t in ledger.txs:
        row = list(get(t))
        if t.mm_category_path is not None:
            row[i_cat] = t.mm_category_path
        for i in i_dates:
            row[i] = enc(row[i])
        txs.append(row)
    data = {"format": LEDGER_CACHE_FORMAT, "saved": (saved_at or datetime.now()).isoformat(), "account_fields": afields, "accounts": accounts,
            "tx_fields": tfields, "txs": txs, "portfolios": getattr(ledger, "portfolios", {}) or {}, "fp": getattr(ledger, "fp", None),
            "since": enc(getattr(ledger, "since", None)), "full_at": enc(getattr(ledger, "full_at", None))}
    return gzip.compress(json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8"), compresslevel=3)


def ledger_from_bytes(raw: bytes) -> Tuple["Ledger", Optional[datetime]]:
    import gzip
    import json
    from dataclasses import fields as dc_fields
    data = json.loads(gzip.decompress(raw).decode("utf-8"))
    if data.get("format") != LEDGER_CACHE_FORMAT:
        raise ValueError("anderes Format")
    known_a = {f.name for f in dc_fields(Account)}
    known_t = {f.name for f in dc_fields(Tx)}
    accounts: Dict[str, Account] = {}
    af = data["account_fields"]
    for row in data["accounts"]:
        d = {k: v for k, v in zip(af, row) if k in known_a}
        if d.get("refresh"):
            d["refresh"] = datetime.fromisoformat(d["refresh"])
        a = Account(**d)
        accounts[a.uuid] = a
    tf = data["tx_fields"]
    i_book = tf.index("booking_date")
    i_val = tf.index("value_date") if "value_date" in tf else None
    txs: List[Tx] = []
    fd = date.fromisoformat
    for row in data["txs"]:
        row = list(row)
        row[i_book] = fd(row[i_book])
        if i_val is not None and row[i_val]:
            row[i_val] = fd(row[i_val])
        d = {k: v for k, v in zip(tf, row) if k in known_t}
        txs.append(Tx(**d))
    ledger = Ledger(accounts, txs)
    ledger.portfolios = data.get("portfolios") or {}
    if data.get("fp"):
        ledger.fp = data["fp"]          # Fingerabdruck des Stands, wie er aus MoneyMoney kam
    # Zeitraum und Zeitpunkt des letzten vollstaendigen Lesens (Grundlage fuers schnelle Lesen; fehlt -> naechstes Lesen vollstaendig)
    ledger.since = date.fromisoformat(data["since"]) if data.get("since") else None
    ledger.full_at = datetime.fromisoformat(data["full_at"]) if data.get("full_at") else None
    if "counter_bic" not in tf:
        ledger.full_at = None           # kept before a transaction had its references: the next read reads them all (until then shown as read)
    saved = data.get("saved")
    return ledger, (datetime.fromisoformat(saved) if saved else None)

