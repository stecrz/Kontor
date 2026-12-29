"""Booking rules: loans (repayment and interest), and per company the value of your participation, account mirrors and
counter bookings.

Stateless: every run derives everything from MoneyMoney and the settings. What is booked already is recognised by the mark in
its purpose (#kontor-tx-<id>, #kontor-zins-YYYY-MM, #kontor-wert-..., #kontor-gk-<id>, #kontor-gb-<id>) or by an equal
booking you made yourself. The rules use no list of Kontor's own bookings, so nothing can get out of step with MoneyMoney: one
changed there (with its mark) counts as it is now, one missing there is missing. Kept are only your decisions "Don't book"
(settings: not_book -- a booking you deleted in MoneyMoney is one too: made.py notices it) and up to where Kontor had looked
when it last booked on its own (Seen).

Each rule returns proposals and notes; it never changes MoneyMoney itself (that is core.apply_proposals).
"""
from __future__ import annotations

import re
from bisect import bisect_right
from itertools import accumulate
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, Hashable, Iterable, List, Optional, Tuple

import mirror_worlds
from model import MARK, TAG_RE, Account, Ledger, Tx, cents, fmt_eur, has_mark, marks_in, month_end, months_between, norm_cat, own_marks, shown_eur, part
from i18n import tr, trn


def bkey(account_uuid: str, tag: str) -> str:
    """A booking of Kontor: account and mark (the same mark, e.g. interest of a month, exists once per account)."""
    return "%s|%s" % (account_uuid, tag)


@dataclass
class Proposal:
    rule: str
    kind: str                 # repayment | interest | value | mirror | counter
    account_uuid: str
    account_path: str
    booking_date: date
    amount: float
    payee: str
    purpose: str
    category: str = ""
    tag: str = ""
    group: str = ""           # company (area id) of a participation or account mirror
    retro: bool = False       # older than the last check (backdated, or missing again): never booked without your approval
    note: str = ""            # something to look at before booking (a possible counterpart booked by hand): never booked on its own
    pair: str = ""            # the other half of such a hand-made pair: the key of its own proposal (turned down together)
    days: List[str] = field(default_factory=list)    # a mirrored booking whose payment the bank data leave open: its possible days
    made: str = ""            # when Kontor wrote it into MoneyMoney, in this run (made.py)
    category_id: str = ""     # what its rule keeps beside the category (mm_categories.keep: the category's id, for that text) -- which one it is

    @property
    def key(self) -> str:
        return bkey(self.account_uuid, self.tag)


@dataclass
class RuleResult:
    proposals: List[Proposal] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    info: List[str] = field(default_factory=list)
    waits: List[str] = field(default_factory=list)       # what Kontor waits for (a mirrored booking's transfer): nothing to do -- no dot
    preview: List[dict] = field(default_factory=list)     # per rule: target, actual, what is open (interface)
    values: Dict[str, dict] = field(default_factory=dict)     # company (area id) -> its value of today, step by step (valuation.Valued.derive)
    waiting: List[str] = field(default_factory=list)     # keys left out with a booking you left out (a loan's interest after it)
    waited: List[str] = field(default_factory=list)      # mirrored bookings (keys) whose original waits for a transfer; month ends whose value is not known yet: Seen
    booked: List[Tx] = field(default_factory=list)       # what the rule counts as booked (its count on the page, listed on a click)


class Seen:
    """Up to where Kontor had looked when it last booked on its own: the highest transaction number in MoneyMoney (a new
    transaction gets a higher one) and the day. What arose after that is new; everything else -- backdated, or proposed
    again after you deleted it in MoneyMoney -- is never booked without your approval, also when booking fully automatically.
    Without a mark (lost, first run) it starts now: nothing older is booked on its own. Seen() (tests): everything is new.
    waited: the mirrored bookings (keys) whose original waited at that check -- booked on their own once their waiting is over, as booking fully
    automatically would have booked them at once (also where what came since makes their wait shorter); and the month ends a
    company's value was not known for yet (_keep_value), booked on their own once it is."""

    def __init__(self, max_id: Optional[int] = None, day: Optional[date] = None, waited=()):
        self.max_id, self.day, self.waited = max_id, day, frozenset(waited)

    def new_tx(self, t: Tx) -> bool:
        """A transaction that came after the last check (or a new booking planned in this run)."""
        return self.max_id is None or t.id > self.max_id or bool(getattr(t, "planned", False) and getattr(t, "fresh", False))

    def after(self, d: date) -> bool:
        return self.day is None or d > self.day

    def since(self, d: date) -> bool:
        return self.day is None or d >= self.day

    @staticmethod
    def top_id(ledger: Ledger) -> int:
        return max((t.id for t in ledger.txs if t.id > 0), default=0)

    @classmethod
    def from_state(cls, raw, ledger: Ledger, today: date) -> "Seen":
        try:
            mark = cls(int(raw["id"]), date.fromisoformat(str(raw["tag"])))
        except (TypeError, KeyError, ValueError):
            return cls(cls.top_id(ledger), today)
        w = raw.get("waited") if isinstance(raw, dict) else None
        if isinstance(w, list) and all(isinstance(x, str) for x in w):
            mark.waited = frozenset(w)                      # (else unreadable: none waited -- older, left to you)
        return mark

    def dump(self) -> dict:
        return {"id": self.max_id, "tag": self.day.isoformat() if self.day else None, "waited": sorted(self.waited)}


VALUE_TAGS = (MARK + "wert-",)
MIRROR_TAG = MARK + "gk-"
COUNTER_TAG = MARK + "gb-"
EDIT_AMOUNT = ("repayment", "interest")       # kinds whose amount and date you may change before approving (the others follow MoneyMoney)


TODAY_KEY = "book_today"      # a company's "Heute buchen" (monthly): today's date, set only for the run it starts (never saved)
HELD_KEY = "held_this_run"   # a company's value adjustments left out of a run as a whole ("Heute buchen" of another: they wait as
                             # they are -- held one by one, each would bring the next month end; set only for that run, never saved)
RUN_ONLY = (TODAY_KEY, HELD_KEY)


def value_tag_of(day: date) -> str:
    """The start of the marks of a participation's value adjustments of that day (…wert-YYYYMMDD-n)."""
    return "%swert-%s-" % (MARK, day.strftime("%Y%m%d"))


def is_value_tag(tag) -> bool:
    """A value adjustment (participation): always the difference to the balance, never a fixed amount."""
    return str(tag or "").startswith(VALUE_TAGS)


def present_marks(ledger: Ledger) -> set:
    """(account, mark) of Kontor's bookings that are in MoneyMoney (not the ones planned in this run)."""
    return {(t.account_uuid, m) for t in ledger.txs if not getattr(t, "planned", False) for m in marks_in(t.purpose)}


DELETED = "deleted"      # not_book: "how" of a booking of Kontor's you deleted in MoneyMoney (made.py) -- the others you turned down with ✕


def not_booked_keys(config: Optional[dict], how: Optional[str] = None) -> set:
    """Your "Don't book" decisions (settings: not_book), as account|mark. how: only those of that kind (DELETED)."""
    out = set()
    for x in (config or {}).get("not_book") or []:
        acc, _, tag = str((x or {}).get("key") if isinstance(x, dict) else "").partition("|")
        if acc and TAG_RE.fullmatch(tag) and (how is None or x.get("how") == how):
            out.add(bkey(acc, tag))
    return out


def _held(rule: object, key: str) -> str:
    """What a rule keeps beside its category (<key>: mm_categories.keep), as its bookings carry it -- "" for anything else."""
    v = rule.get(key) if isinstance(rule, dict) else None
    return v if isinstance(v, str) else ""


def apply_edit(p: "Proposal", ch: Optional[dict]) -> None:
    """Your changes to a booking before approving it: the purpose always (its mark stays, so it is never made twice); amount
    and date only for a loan's repayment or interest -- a value adjustment or a mirrored booking follows MoneyMoney exactly;
    a mirrored booking whose payment the bank data leave open one of its possible days (Proposal.days)."""
    if not ch:
        return
    if p.kind in EDIT_AMOUNT:
        if ch.get("amount") is not None:
            p.amount = round(float(ch["amount"]), 2)
        if ch.get("date"):
            p.booking_date = date.fromisoformat(str(ch["date"]))
    elif p.kind == "mirror" and ch.get("date") and str(ch["date"]) in p.days:
        p.booking_date = date.fromisoformat(str(ch["date"]))
    if ch.get("purpose") is not None:
        text = TAG_RE.sub("", str(ch["purpose"])).strip(" ·")
        p.purpose = ("%s · %s" % (text, p.tag)) if text else p.tag


def _emit(res: "RuleResult", ledger: Ledger, p: "Proposal", edits: Optional[Dict[str, dict]] = None) -> Tx:
    """Add a proposal and post it into the planned ledger -- with your changes from the approval, so everything planned
    after it (the next value adjustment, later interest) builds on what is really booked."""
    apply_edit(p, (edits or {}).get(p.key))
    res.proposals.append(p)
    # (in the planned ledger its category as MoneyMoney's path: a rule holds one at the top of the tree with the sign before
    # it -- mm_categories.rule_text --, and what reads a path must find none there)
    t = ledger.post(p.account_uuid, p.booking_date, p.amount, p.payee, p.purpose, (p.category or "").lstrip("\\"))
    t.fresh = not p.retro           # a new booking: what follows from it (a participation's value) is new too
    return t


def _skipped(skip: Optional[set], account_uuid: str, tag: str) -> bool:
    """You chose "Don't book" (or left it out of this approval)."""
    return bool(skip) and bkey(account_uuid, tag) in skip


def _fill(template: str, **kw) -> str:
    out = template
    for k, v in kw.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def mark_stands_alone(template: str) -> bool:
    """A booking text of your own (a loan's repayment_text, interest_text): is Kontor's mark read back from it exactly as it was
    put in? Not without {tag}, and not with a letter, digit or hyphen right behind it ("{tag}-VD" reads as another mark: the
    booking would not be recognised and be made again)."""
    tag = MARK + "x-2026-01"
    return tag in marks_in(_fill(template, kind="Zahlung", date="01.01.2026", source="A", amount="1", month="2026-01",
                                 percent="1", base="1", tag=tag))


def _rate_at(rates: List[dict], day: date) -> Optional[float]:
    best = None
    for r in sorted(rates, key=lambda x: x.get("from_date", "0000-00-00")):
        ab = date.fromisoformat(r["from_date"]) if r.get("from_date") else date(1900, 1, 1)
        if ab <= day:
            best = float(r["percent"])
    return best


STALE_MIN = 1.0             # booked interest off by less than this is not noted (e.g. after you set the bank's amount before it)


def _pct(rate: float) -> str:
    """A rate as Kontor writes it into its booking text: as entered (up to six places), with a comma."""
    return ("%.6f" % rate).rstrip("0").rstrip(".").replace(".", ",")


def _interest_of(modell: str, base: float, rate: float, m: int) -> float:
    """A month's interest as Kontor books it: on the base of the year (1/12, December with the cent left over) or on the debt
    at the end of the month before -- computed exactly, then rounded to the cent (model.part)."""
    if modell == "yearly_base":
        yearly = part(base, rate, 100)
        per = part(yearly, 1, 12)
        return cents(yearly - 11 * per) if m == 12 else per
    return part(base, rate, 1200)


def _interest_floats(modell: str, base: float, rate: float, m: int) -> float:
    """A month's interest as Kontor booked it up to 3.16.99: multiplied as floats and then rounded -- at half a cent now and then
    a cent less than _interest_of. Only to know such a booking as Kontor's own (never booked anew, never noted for that cent)."""
    if modell == "yearly_base":
        yearly = cents(base * rate / 100.0)
        per = cents(yearly / 12.0)
        return cents(yearly - 11 * per) if m == 12 else per
    return cents(base * rate / 1200.0)


def _written_interest(template: str, purpose: str, month: str, tag: str) -> Optional[Tuple[float, float]]:
    """(base, rate) as Kontor wrote them into its interest booking ("… % p.a. auf … €"); None: not to be read (a text of yours,
    or one without them) -- then nothing is compared."""
    parts, seen = re.split(r"\{(\w+)\}", template), set()
    pat = ""
    for i, p in enumerate(parts):
        if i % 2 == 0:
            pat += re.escape(p)
        elif p in ("base", "percent") and p not in seen:
            seen.add(p)
            pat += r"(?P<base>\d{1,3}(?:\.\d{3})*,\d{2} €)" if p == "base" else r"(?P<percent>\d+(?:,\d+)?)"
        else:
            pat += re.escape({"month": month, "tag": tag}.get(p, "")) if p in ("month", "tag") else ".*?"
    if seen != {"base", "percent"}:
        return None
    hit = re.search(pat, purpose or "")
    if not hit:
        return None
    return (float(hit.group("base")[:-2].replace(".", "").replace(",", ".")), float(hit.group("percent").replace(",", ".")))


def _matches(t: Tx, erk: dict) -> bool:
    ibans = erk.get("counter_iban") or []
    if isinstance(ibans, str):
        ibans = [ibans]
    ibans = [i.replace(" ", "").upper() for i in ibans if i]
    texts = erk.get("text_contains") or []
    if isinstance(texts, str):
        texts = [texts]
    if not ibans and not texts:
        return False
    hit_iban = bool(ibans) and t.counter_iban in ibans
    hit_text = bool(texts) and any(s.lower() in t.text.lower() for s in texts)
    if not (hit_iban or hit_text):
        return False
    excl = erk.get("exclude_text") or []
    if isinstance(excl, str):
        excl = [excl]
    if excl and any(x.lower() in t.text.lower() for x in excl):
        return False
    richtung = erk.get("direction", "outflow")
    if richtung == "outflow" and t.amount >= 0:
        return False
    if richtung == "inflow" and t.amount <= 0:
        return False
    return True


def _first_mark(ledger: Ledger, accounts: Iterable[str], prefixes: Tuple[str, ...]) -> Optional[date]:
    """The day of Kontor's earliest booking of a kind in some accounts (in MoneyMoney), if any."""
    days = [t.booking_date for u in accounts for t in ledger.transactions(u) if not getattr(t, "planned", False)
            and any(m.startswith(prefixes) for m in marks_in(t.purpose))]
    return min(days) if days else None


def _all_ids(ledger: Ledger) -> set:
    """The numbers of all transactions read (once per state)."""
    c = ledger.__dict__.get("_id_set")
    if c is None or c[0] != len(ledger.txs):
        c = ledger._id_set = (len(ledger.txs), {t.id for t in ledger.txs if t.id > 0})
    return c[1]


# ---------------------------------------------------------------------------
# Loans
# ---------------------------------------------------------------------------

def payment_kind(t: Tx) -> str:
    low = t.text.lower()
    if "sondertilgung" in low:
        return "Sondertilgung"
    if "annuit" in low or "rate" in low:
        return "Annuität"
    return "Zahlung"


DEFAULT_TEXTS = {
    "repayment_text": "{kind} {date} von {source} · {tag}",
    "interest_text": "Zinsen {month} · {percent} % p.a. auf {base} · {tag}",
    "value_text": "Anteilswertanpassung: {share} % × {value} (Wert {source}) = {target} · {tag}",
    "mirror_text": "{text} · gespiegelt von {source} · {tag}",
    "counter_text": "{text} · Gegenbuchung zu {source} · {tag}",
}

SAME_PAYMENT_DAYS = 7       # a repayment you booked yourself (or one whose payment MoneyMoney replaced) counts within these days


def _payment_id(mark: str) -> Optional[int]:
    m = re.fullmatch(r"#kontor-tx-(\d+)", mark)
    return int(m.group(1)) if m else None


def plan_loan(ledger: Ledger, cfg: dict, today: date, config: Optional[dict] = None, skip: Optional[set] = None,
              edits: Optional[Dict[str, dict]] = None, seen: Optional[Seen] = None, hold: Optional[set] = None,
              auto: bool = False) -> RuleResult:
    """Every recognised payment from "Buchen ab" on as a repayment in the loan account, and the interest of every month.
    Booked is what is there: a repayment by its mark or as a booking with the same amount within a few days (yours, or
    Kontor's whose payment MoneyMoney replaced); interest by its mark, and a month with interest you booked yourself (its text
    or category says interest) is left to you. skip: your "Don't book". hold: left out of this run (waiting for you) -- the
    interest after it waits as well, as after an older booking (seen: what is new since the last check), because it is
    computed from the balance and never adjusted later. edits: your changes from the approval. auto: planning what booking
    fully automatically books -- what waits is planned as not booked."""
    skip, hold = skip or set(), hold or set()
    seen = seen or Seen()
    waits: List[date] = []                               # days of this loan's bookings that wait for you
    held: List[date] = []                                # ... of those you left out of this approval
    res = RuleResult()
    name = cfg.get("name") or cfg.get("loan_account")
    rule = tr("s_regel_darlehen") % name             # your name quoted: "Darlehen „Darlehen Immo A“"
    try:
        loan = ledger.resolve(cfg["loan_account"])
        sources = [ledger.resolve(s) for s in cfg.get("source_accounts", [])]
    except KeyError as e:
        res.warnings.append("%s: %s" % (rule, e))
        return res
    if loan.group:
        res.warnings.append(tr("s_s_darlehenskonto_ist_eine_gruppe") % rule)
        return res
    if not ledger.writable(loan.uuid, config):
        res.warnings.append(tr("s_s_konto_hat_eine_bankanbindung") % rule)
        return res
    other = [s.name for s in sources if not s.group and (s.currency or "EUR").upper() != (loan.currency or "EUR").upper()]
    if other:                    # Kontor does not convert: a payment in another currency is no repayment of the same amount --
        res.warnings.append(trn("s_s_darlehen_waehrung", len(other)) % (rule, ", ".join(other)))      # nothing is booked (the interest rests on them)
        return res

    ab = date.fromisoformat(cfg["from_date"])
    richtung = cfg.get("kind", "liability")       # "liability" (you pay) | anything else (you are paid; the page writes "forderung")
    sign = -1.0 if richtung == "liability" else 1.0
    texts = dict(DEFAULT_TEXTS)
    texts.update(cfg.get("booking", {}) or {})
    cat_tilgung = texts.get("category_repayment", "Umbuchung")
    cat_zins = texts.get("category_interest", "Zinsen")
    id_tilgung, id_zins = _held(texts, "category_repayment_id"), _held(texts, "category_interest_id")
    payee = texts.get("counterparty", name)
    loan_txs = ledger.transactions(loan.uuid)
    marks: Dict[str, Tx] = {}
    again: List[Tx] = []                                 # Kontor's repayment a second time (its mark twice in MoneyMoney)
    for t in loan_txs:
        for m in marks_in(t.purpose + " " + t.comment):
            if marks.setdefault(m, t) is not t and _payment_id(m) is not None and t not in again:
                again.append(t)
    for t in again:                                      # one is too many: named, and counted once (the debt, see fixes)
        res.warnings.append(tr("s_buchung_doppelt") % (rule, t.booking_date.strftime("%d.%m.%Y"), shown_eur(t.amount), loan.name))

    # 1. Repayments ---------------------------------------------------------
    erk = cfg.get("detection") or {}
    matched = sorted((t for src in sources for t in ledger.transactions(src.uuid) if t.booking_date >= ab and _matches(t, erk)),
                     key=lambda t: (t.booking_date, t.id))
    src_name = {s.uuid: s.name for s in sources}
    ids = {t.id for t in matched}
    claimed: set = set()                                 # bookings of the loan account standing for a payment
    open_pay: List[Tx] = []
    for t in matched:
        hit = marks.get(MARK + "tx-%d" % t.id)
        if hit is not None:
            claimed.add(id(hit)); res.booked.append(hit)
        else:
            open_pay.append(t)
    # Kontor's repayments whose payment is gone (deleted, or replaced by MoneyMoney) or no longer recognised
    orphans = [t for t in loan_txs if id(t) not in claimed and any(
        _payment_id(m) is not None and _payment_id(m) not in ids for m in marks_in(t.purpose + " " + t.comment))]
    plain = [t for t in loan_txs if not has_mark(t.purpose + " " + t.comment)]
    # booked already: by you, or by Kontor for the payment it replaced -- each booking and each payment once, as many as there can be;
    # a payment you turned down ("Don't book") takes only what no other one needs: it must not swallow another's booking (that one
    # would be booked a second time)
    stands: Dict[int, Tx] = {}
    down = lambda t: _skipped(skip, loan.uuid, MARK + "tx-%d" % t.id)
    for turned in (False, True):
        for t, x in _stand_ins([t for t in open_pay if down(t) == turned], [x for x in orphans + plain if id(x) not in claimed]):
            claimed.add(id(x)); stands[id(t)] = x
    for t in open_pay:
        amount = round(-t.amount, 2)
        if abs(amount) < 0.005:
            continue
        if id(t) in stands:
            res.booked.append(stands[id(t)])
            continue
        tag = MARK + "tx-%d" % t.id
        if _skipped(skip, loan.uuid, tag):
            continue
        if _skipped(hold, loan.uuid, tag) or not seen.new_tx(t):
            waits.append(t.booking_date)
            if _skipped(hold, loan.uuid, tag):
                held.append(t.booking_date)
            if auto or _skipped(hold, loan.uuid, tag):
                continue
        purpose = _fill(texts["repayment_text"], kind=payment_kind(t), date=t.booking_date.strftime("%d.%m.%Y"),
                        source=src_name.get(t.account_uuid, ""), amount=fmt_eur(abs(t.amount)), tag=tag)
        # the payment itself (your bank transaction) is never touched: no comment, no category
        _emit(res, ledger, Proposal(rule, "repayment", loan.uuid, loan.path, t.booking_date, amount, payee, purpose, cat_tilgung, tag,
                                    retro=not seen.new_tx(t), category_id=id_tilgung), edits)
    known_from = getattr(ledger, "since", None)
    for t in orphans:
        if id(t) not in claimed and t.booking_date >= ab and not (known_from and t.booking_date < known_from):
            res.warnings.append(tr("s_tilgung_ohne_zahlung") % (rule, t.booking_date.strftime("%d.%m.%Y"), shown_eur(t.amount)))

    if cfg.get("expected_monthly", True) and sources:
        recent = [t for t in matched if t.booking_date >= today - timedelta(days=35)]
        if not matched:
            msg = tr("s_s_seit_s_keine_passende") % (
                rule, ab.isoformat(), tr("s_erkennung_pruefen") if today - ab >= timedelta(days=35) else
                tr("s_noch_keine_35_tage_normal"))
            (res.warnings if today - ab >= timedelta(days=35) else res.info).append(msg)
        elif not recent and today - timedelta(days=35) >= ab:
            res.warnings.append(tr("s_s_letzte_erkannte_zahlung_am") %
                                (rule, max(t.booking_date for t in matched).isoformat()))

    # 2. Interest ----------------------------------------------------------
    zins = cfg.get("interest") or {}
    rates = zins.get("rate_list") or []
    if not rates:
        res.info.append(tr("s_s_kein_zinssatz_hinterlegt_keine") % rule)
        return res
    modell = zins.get("model", "yearly_base")
    if modell not in ("yearly_base", "remaining_debt_monthly"):
        res.warnings.append(tr("s_zinsmodell_unbekannt") % (rule, modell))
        return res
    buchungstag = zins.get("booking_day", "ultimo")
    overrides = {str(k): float(v) for k, v in (zins.get("base_override") or {}).items()}
    year_cache: Dict[int, Tuple[float, float, float]] = {}   # year -> (basis, rate, yearly interest)
    # only the last months read (as ValueSeries): a balance before the first booking read comes from bookings before them --
    # with everything read, the account did not exist before its first booking (a start balance alone is no base)
    limited = int(((config or {}).get("balance") or {}).get("months_back", 0) or 0) > 0

    def year_basis(y: int) -> Tuple[float, float, float]:
        if y not in year_cache:
            rate = _rate_at(rates, date(y, 1, 1))
            prev = date(y - 1, 12, 31)
            if str(y) in overrides:
                base = abs(overrides[str(y)])
            elif ledger.has_history_before(loan.uuid, prev) or ledger.earliest_tx(loan.uuid) is None \
                    or (limited and abs(ledger.balance_at(loan.uuid, prev)) >= 0.005):   # a balance then: bookings before what was read
                base = debt_fixed(prev)
            else:
                base = None
            if base is None or rate is None:
                res.warnings.append(tr("s_s_keine_jahresanfangsbasis_kein_zinssa") % (rule, y, y))
                year_cache[y] = (0.0, 0.0, 0.0)
            else:
                year_cache[y] = (base, rate, part(base, rate, 100))
                res.info.append(tr("s_zinsbasis_info") %
                                (rule, y, shown_eur(base), _pct(rate), shown_eur(year_cache[y][2])))
        return year_cache[y]

    zins_cat = norm_cat(str(cat_zins or "")).split(" / ")[-1].lower()           # its name ('Zinsen/Gebühren' stays whole)

    def own_interest(t: Tx) -> bool:
        """Interest you booked yourself: no mark of Kontor, "Zins" in its text or the interest category."""
        if has_mark(t.purpose + " " + t.comment):
            return False
        path = t.mm_category_path if t.mm_category_path is not None else t.category_path
        return "zins" in t.text.lower() or bool(zins_cat and norm_cat(str(path or "")).split(" / ")[-1].lower() == zins_cat)
    own: Dict[Tuple[int, int], List[Tx]] = {}
    for t in loan_txs:
        if own_interest(t):
            own.setdefault((t.booking_date.year, t.booking_date.month), []).append(t)
    own_months: List[str] = []
    # Kontor's interest booked on a debt that has changed since (a payment entered later, a repayment proposed again, a rate
    # changed): it is never changed -- a note with the right amounts. Only what is still as Kontor booked it (an amount you
    # set, e.g. the bank's, is yours). Each right amount, and every new interest, counts the ones before it as corrected:
    # one round of changes as noted fits. Not noted after something unclear: a booking of this loan that waits (not in this
    # plan), or interest twice in a month
    fixes: List[Tuple[date, float]] = [(t.booking_date, round(-t.amount, 2)) for t in again]      # a repayment twice: the debt as if once
    stale: List[str] = []
    unclear: List[date] = [t.booking_date for t in again]

    def owed_at(day: date) -> float:
        """What is owed that day (a loan given: what is owed to you); below 0: overpaid."""
        return (ledger.balance_at(loan.uuid, day) + sum(d for t, d in fixes if t <= day)) * sign

    def debt_fixed(day: date) -> float:
        """What is owed that day -- never below 0: past zero the loan is overpaid, and an overpayment bears no interest
        (decided 2026-11-23)."""
        return max(0.0, owed_at(day))

    def paid_off(y: int, m: int) -> bool:
        """Nothing owed before this month (repaid or overpaid): no interest for it, in either model -- in the yearly one the
        year's base no longer applies once the loan is gone; a base you set for the year applies as set."""
        if modell == "yearly_base" and str(y) in overrides:
            return False
        return owed_at(date(y, m, 1) - timedelta(days=1)) <= 0.005

    per_cache: Dict[int, float] = {}

    def monthly(y: int) -> float:
        """A month's interest on the base of year y: a twelfth of the year's, to the cent. Where Kontor booked months of this
        year a cent off (computed with floats up to 3.16.99), the year goes on with that amount -- so its twelve months still
        add up to the year's interest, December taking what is left."""
        if y not in per_cache:
            base, rate, yearly = year_basis(y)
            per = part(yearly, 1, 12)
            old = _interest_floats(modell, base, rate, 1)
            if old != per and any(abs(abs(marks[k].amount) - old) < 0.005 for k in (MARK + "zins-%04d-%02d" % (y, i) for i in range(1, 12)) if k in marks):
                per = old
            per_cache[y] = per
        return per_cache[y]

    for (y, m) in months_between(ab, today):
        if modell == "yearly_base":
            year_basis(y)
        pay = min((t for t in matched if (t.booking_date.year, t.booking_date.month) == (y, m)), key=lambda t: (t.booking_date, t.id), default=None)
        bday = pay.booking_date if buchungstag == "with_payment" and pay is not None else month_end(y, m)
        if bday > today or bday < ab:
            continue
        tag = MARK + "zins-%04d-%02d" % (y, m)
        mine = own.get((y, m))
        res.booked += [marks[tag]] if tag in marks else mine or []          # its interest: Kontor's, else yours (left to you)
        if tag in marks:
            twice = [t for t in loan_txs if tag in marks_in(t.purpose + " " + t.comment)][1:]
            if mine or twice:           # Kontor's and yours in the same month, or Kontor's twice: one of them is too much
                res.warnings.append(tr("s_zins_doppelt") % (rule, "%02d/%04d" % (m, y), shown_eur((mine or twice)[0].amount)))
                unclear.append(min(t.booking_date for t in [marks[tag]] + (mine or twice)))
                fixes.extend((t.booking_date, round(-t.amount, 2)) for t in twice)      # Kontor's twice: the debt as if once
                continue
            start = date(y, 1, 1) if modell == "yearly_base" else date(y, m, 1)       # the day its base is taken before
            if not (modell == "yearly_base" and str(y) in overrides) and any(d < start for d in unclear + held + (waits if auto else [])):
                continue
            was = _written_interest(texts["interest_text"], marks[tag].purpose, "%02d/%04d" % (m, y), tag)
            if modell == "yearly_base":
                known = year_basis(y)[0] > 0 or year_basis(y)[1] > 0
                rate_now, base_now = year_basis(y)[1], year_basis(y)[0]
            else:
                rate_now = _rate_at(rates, date(y, m, 1))
                base_now = debt_fixed(date(y, m, 1) - timedelta(days=1))
                known = rate_now is not None
            if was is not None and known and rate_now is not None:
                then = _interest_of(modell, was[0], was[1], m)
                now = 0.0 if paid_off(y, m) else _interest_of(modell, base_now, rate_now, m)
                if abs(marks[tag].amount - sign * then) >= 0.005:          # as Kontor computed it up to 3.16.99: its own as well
                    then = _interest_floats(modell, was[0], was[1], m)
                if abs(marks[tag].amount - sign * then) < 0.005 and abs(now - then) >= STALE_MIN:
                    stale.append(tr("s_zins_statt") % ("%02d/%04d" % (m, y), shown_eur(sign * now), shown_eur(sign * then)))
                    fixes.append((marks[tag].booking_date, round(sign * (now - then), 2)))
            continue
        if mine:
            own_months.append("%02d/%04d" % (m, y))
            continue
        if _skipped(skip, loan.uuid, tag):
            continue
        # computed from the balance before it (the month before, or the year before): a booking before that which you left out
        # of this approval holds it back too -- else it would be booked from a balance without it, and never adjusted later.
        # Not with a base you set for the year (it does not come from the balance)
        if not (modell == "yearly_base" and str(y) in overrides) and any(h < (date(y, 1, 1) if modell == "yearly_base" else date(y, m, 1)) for h in held):
            held.append(bday)
            res.waiting.append(bkey(loan.uuid, tag))
            continue
        new = (seen.after(bday) or (buchungstag == "with_payment" and pay is not None and seen.new_tx(pay))) and not any(w <= bday for w in waits)
        if not new or _skipped(hold, loan.uuid, tag):
            waits.append(bday)
            if _skipped(hold, loan.uuid, tag):
                held.append(bday)
            if auto or _skipped(hold, loan.uuid, tag):
                continue
        if paid_off(y, m):
            continue                                     # nothing owed (repaid or overpaid): no interest
        if modell == "yearly_base":
            base, rate, yearly = year_basis(y)
            if yearly <= 0:
                continue
            per = monthly(y)
            whole = not any(paid_off(y, k) for k in range(1, 12))
            interest = cents(yearly - 11 * per) if m == 12 and whole else per
        else:
            rate = _rate_at(rates, date(y, m, 1))
            base = debt_fixed(date(y, m, 1) - timedelta(days=1))           # as if the interest noted above were corrected
            if rate is None or base <= 0:
                continue
            interest = part(base, rate, 1200)
        if interest <= 0:
            continue
        purpose = _fill(texts["interest_text"], month="%02d/%04d" % (m, y),
                        percent=_pct(rate), base=fmt_eur(base), tag=tag)
        _emit(res, ledger, Proposal(rule, "interest", loan.uuid, loan.path, bday, round(sign * interest, 2), payee, purpose, cat_zins, tag,
                                    retro=not new, category_id=id_zins), edits)
    if own_months:
        res.info.append(tr("s_zins_selbst_gebucht") % (rule, ", ".join(own_months[:12]) + (" …" if len(own_months) > 12 else "")))
    if stale:
        res.warnings.append(tr("s_zins_veraltet") % (rule, ", ".join(stale)))
    if owed_at(today) < -0.005 and not (modell == "yearly_base" and str(today.year) in overrides):
        # overpaid now (only then the note; not with a base you set for the year, which applies as set): the month it became
        # so -- back over the month ends it already was, as far as the loan's bookings go
        first = ledger.earliest_tx(loan.uuid) or ab
        y, m = today.year, today.month
        for _ in range(600):
            end = date(y, m, 1) - timedelta(days=1)
            if end < first or owed_at(end) >= -0.005:
                break
            y, m = end.year, end.month
        res.warnings.append(tr("s_darlehen_ueberzahlt") % (rule, "%02d/%04d" % (m, y)))
    return res


# ---------------------------------------------------------------------------
# Companies: participation (share x value of the company) and account mirrors
# ---------------------------------------------------------------------------

VALUE_OFF = {"contingent", "ignore"}      # not part of a company's value: contingent, ignored


def parse_start(s):
    """"Buchen ab" of a company or mirror: a day ('2025-03-14') or "all" (since it exists); anything else (empty: none set) -> None."""
    s = str(s or "").strip()
    if s == "all":
        return "all"
    try:
        d = date.fromisoformat(s)
    except ValueError:
        return None
    return d if 1990 <= d.year <= 2100 else None


def _seq(t: Tx) -> int:
    """The order transactions came in: MoneyMoney's number; one planned in this run (or just written) after all read ones."""
    return t.id if t.id > 0 else 10 ** 15 - t.id


class ValueSeries:
    """Sum of the balances of some accounts at the end of past days, as the balance sheet shows them -- so the bookings match
    it: from the transactions; with the whole history read, an account did not exist before its first transaction; accounts
    whose history comes from their balance (portfolios by default) are unknown. Prefix sums, so many days stay quick.
    Nothing is estimated. factor x value: computed exactly, then rounded to the cent (model.part)."""
    by_method = False         # valued by a method chosen for the company (valuation.Valued), which says how and what is missing

    def __init__(self, ledger: Ledger, accs, config: Optional[dict] = None, factor: float = 1.0):
        bil = (config or {}).get("balance") or {}
        full = int(bil.get("months_back", 0) or 0) <= 0
        src: Dict[str, str] = {}
        for ref, v in (bil.get("history_source") or {}).items():
            try:
                src[ledger.resolve(ref).uuid] = v
            except KeyError:
                pass
        self.factor, self.unknown, self.foreign, self.parts, self.now = factor, [], [], [], 0.0
        self.of: Dict[str, tuple] = {}                # account -> its part (none: unknown, or in another currency)
        days: set = set()
        came: List[Tuple[date, int]] = []
        for a in accs:
            txs = sorted(ledger.transactions(a.uuid), key=lambda t: t.booking_date)
            if (a.currency or "EUR").upper() != "EUR":          # kept in another currency: Kontor does not convert (no rates, no
                if abs(a.balance) >= 0.005 or txs:              # estimate) -- the value is unknown, also the one of today
                    self.foreign.append(a.name)
                continue
            self.now += a.balance
            if src.get(a.uuid) == "balances" or (a.portfolio and src.get(a.uuid) != "transactions"):
                if abs(a.balance) >= 0.005 or txs:
                    self.unknown.append(a.name)
                continue
            dates, sums, run = [], [], 0.0
            for t in txs:
                run += t.amount
                if dates and dates[-1] == t.booking_date:
                    sums[-1] = run
                else:
                    dates.append(t.booking_date); sums.append(run)
            days.update(dates)
            came.extend((t.booking_date, _seq(t)) for t in txs)
            opening = a.balance - run
            self.of[a.uuid] = (dates, sums, opening, full and bool(dates))
            self.parts.append(self.of[a.uuid])
        self.change_days = sorted(days)
        came.sort()
        self._came_days, self._came_top = [d for d, _ in came], list(accumulate((n for _, n in came), max))

    def newest(self, day: Optional[date]) -> int:
        """The latest of these accounts' transactions up to `day` (None: of all), by the order they came in (_seq); 0: none."""
        i = len(self._came_days) if day is None else bisect_right(self._came_days, day)
        return self._came_top[i - 1] if i else 0

    def moved(self, after: date, day: Optional[date]) -> bool:
        """One of these accounts has a transaction dated after `after`, up to `day` (None: up to now)."""
        return bisect_right(self._came_days, after) < (len(self._came_days) if day is None else bisect_right(self._came_days, day))

    def at(self, day: Optional[date]) -> Tuple[float, float, List[str]]:
        """(factor x value, value, unknown accounts) at the end of `day`; None: now."""
        if day is None:
            if self.foreign:
                return 0.0, 0.0, self.foreign
            v = round(self.now, 2)
            return part(v, self.factor), v, []
        if self.unknown or self.foreign:
            return 0.0, 0.0, self.unknown + self.foreign
        v = round(sum(self.balance_at(p, day) for p in self.parts), 2)
        return part(v, self.factor), v, []

    @staticmethod
    def balance_at(p: tuple, day: date) -> float:
        """The balance of one account (its part) at the end of a past day; 0 while it did not exist yet."""
        dates, sums, opening, born = p
        i = bisect_right(dates, day)
        return 0.0 if born and i == 0 else opening + (sums[i - 1] if i else 0.0)


def _keep_value(ledger: Ledger, res: RuleResult, rule: str, target, series: ValueSeries, cfg: dict, today: date, payee: str,
                purpose, preview: dict, skip: Optional[set], group: str, edits: Optional[Dict[str, dict]], seen: Seen,
                start, fresh_from: Optional[date], auto: bool = False) -> None:
    """Keep the offline account `target` at the value of `series`, from `start` on, every run again from there: on every day
    the value changed (daily, and today) or at every month end (monthly), the difference to its balance in MoneyMoney. A
    balance is the sum of all bookings up to that day, so a booking missing or changed on one day (deleted or edited in
    MoneyMoney, or left out) is made up by one booking on that day -- the ones after it stay as they are; one of Kontor's own you deleted or turned down
    is not proposed on its day (skip): the next one makes it up. start None: only
    now (daily) or the month just ended (monthly). Days with an unknown value are skipped, nothing is estimated. auto: what
    booking fully automatically books -- an older day waits, the next new one makes it up. Monthly with "Heute buchen" (cfg
    book_today: today, only in the run that button starts -- TODAY_KEY): today as well, once -- not if a value adjustment of
    today is there already; the month's end then books what changed after it."""
    schwelle = max(float(cfg.get("threshold") or 0.01), 0.01)
    monthly = cfg.get("cycle") == "monthly"
    last_end = date(today.year, today.month, 1) - timedelta(days=1)
    days: List[Optional[date]]
    if monthly:
        days = [e for e in (month_end(y, m) for (y, m) in months_between(start, last_end)) if e >= start] if start else [last_end]
    else:
        days = [d for d in sorted({start} | {d for d in series.change_days if d >= start}) if d < today] if start else []
        days.append(None)
    txs = sorted(ledger.transactions(target.uuid), key=lambda t: (t.booking_date, t.id))
    opening = target.balance - sum(t.amount for t in txs)
    used: set = set()
    again: List[Tx] = []                                 # a value adjustment of Kontor's a second time (its mark twice in MoneyMoney)
    for t in txs:
        ms = [m for m in marks_in(t.purpose) if is_value_tag(m)]
        if ms and all(m in used for m in ms):
            again.append(t)
        used.update(marks_in(t.purpose))
    for t in again:                                      # one is too many: named, and the balance taken as if it were there once
        res.warnings.append(tr("s_buchung_doppelt") % (rule, t.booking_date.strftime("%d.%m.%Y"), shown_eur(t.amount), target.name))
    if again:
        txs = [t for t in txs if not any(t is x for x in again)]
    twice = round(sum(t.amount for t in again), 2)
    booked_today = any(m.startswith(value_tag_of(today)) for m in used)          # (Kontor's value adjustment of today: once a day)
    if monthly and cfg.get(TODAY_KEY) == today.isoformat() and not booked_today:
        days.append(None)
    res.booked += [t for t in txs if any(is_value_tag(m) for m in marks_in(t.purpose))]          # its value adjustments (once each)
    mine = sorted((t.booking_date, _seq(t)) for t in txs if any(is_value_tag(m) for m in marks_in(t.purpose)))
    said = {(t.booking_date, _seq(t)): t.purpose or "" for t in txs if any(is_value_tag(m) for m in marks_in(t.purpose))}
    mine_days, mine_top = [x for x, _ in mine], list(accumulate((n for _, n in mine), max))

    def stays(d: Optional[date], have: float, value: float) -> bool:
        """A balance at share x value as Kontor computed it up to 3.16.99 (as floats: half a cent went up or down), with nothing
        new in the company since Kontor's last value adjustment: it stays -- nothing booked moves for that cent. The next
        change is booked to the exact value."""
        if series.by_method or abs(round(series.factor * value, 2) - have) >= 0.005:
            return False
        i = len(mine_days) if d is None else bisect_right(mine_days, d)
        # Kontor's latest adjustment up to that day is also the one it made last (none made later for an earlier day moved
        # the balance since) -- and it came after everything in the company, none of which is dated after it: a booking
        # entered before the adjustment but dated later changes the value of this day, not of the adjustment's (a night's
        # case, 3.17.89 -- the balance then is the exact value of the earlier day, a cent from this day's by chance)
        # Nor where that adjustment's text names another value than today's: a booking of the company moved to another day since
        # (or its amount changed) is no newer one, and the value is another all the same (a night of 3.18.475)
        named = _EUROS.findall(said.get(mine[i - 1], "")) if i > 0 else []
        return i > 0 and mine[i - 1][1] == mine_top[i - 1] > series.newest(d) and not series.moved(mine[i - 1][0], d) \
            and (not named or fmt_eur(round(value, 2)) in named)
    exact_now, src_now, unknown_now = series.at(None)
    want_now, had = exact_now, round(target.balance - twice, 2)
    kept = abs(exact_now - target.balance) >= 0.005 and not unknown_now and stays(None, had, src_now)
    if kept:
        want_now = had
    preview.update(target=target.uuid, ist=round(target.balance, 2), soll=want_now, source=src_now, diff=round(want_now - target.balance, 2),
                   retro_count=0, back_sum=0.0, open=0, unknown=[], cycle="monthly" if monthly else "daily",
                   begin=start.isoformat() if isinstance(start, date) else None, booked_today=booked_today)
    # a month's end new at this check whose value is not known yet (its month not fetched in full, a booking without a category):
    # it stays new until it is -- or until a later day is booked (that one made it up: booked now, it would count twice from there on)
    held = lambda d: "wert-%s-%s" % (group, d.isoformat()) if monthly and series.by_method and d is not None else ""
    waits = lambda d: bool(held(d)) and not (mine_days and mine_days[-1] > d) and \
        (seen.since(d) or (fresh_from is not None and fresh_from <= d) or held(d) in seen.waited)
    if unknown_now:          # an account in another currency: no value is known, on no day -- nothing is booked, and it says why
        res.waited += [held(d) for d in days if waits(d)]
        preview.update(soll=None, source=None, diff=None)
        if series.by_method:          # (what is missing for the method -- the account stays at the last value booked)
            from valuation import text
            res.warnings.append(tr("s_wert_verfahren_unbekannt") % (rule, "; ".join(text(u) for u in unknown_now)))
            return
        res.warnings.append(tr("s_wert_fremdwaehrung") % (rule, ", ".join(unknown_now[:3])))
        return
    unknown_months: List[str] = []
    later: List[str] = []                                # month ends booked once their value is known, and why the last is not yet
    later_why = ""
    whys: Dict[str, list] = {}                           # by a method: each kind of reason, as it was last
    i, cum, posted = 0, 0.0, 0.0
    for d in days:
        if d is None:
            have = round(target.balance - twice, 2)
        else:
            while i < len(txs) and txs[i].booking_date <= d:
                cum += txs[i].amount
                i += 1
            have = opening + cum + posted
        want, src_value, unknown = series.at(d)
        if held(d) and not unknown and series.behind(d):
            unknown = [["fw_n_abruf"] + series.earn.last_why]
        day = d or today
        if unknown:
            if waits(d):
                from valuation import text          # (imported late: it imports rules)
                res.waited.append(held(d))
                later.append(day.strftime("%m/%Y"))
                later_why = "; ".join(text(u).rstrip(".") for u in unknown)
                continue
            m = day.strftime("%m/%Y")
            if series.by_method:
                whys.update((u[0], u) for u in unknown)
            if m not in unknown_months:
                unknown_months.append(m)
            continue
        diff = round(want - have, 2)
        if abs(diff) < schwelle or stays(d, have, src_value):
            continue
        prefix = value_tag_of(day)
        n = 1
        while prefix + str(n) in used:       # the first free number (one deleted in MoneyMoney is free again)
            n += 1
        tag = prefix + str(n)
        if _skipped(skip, target.uuid, tag):          # "Don't book": nothing on this day, the next one makes it up
            continue
        new = d is None or seen.since(d) or (fresh_from is not None and fresh_from <= d) or waits(d)
        if auto and not new:
            continue
        p = Proposal(rule, "value", target.uuid, target.path, day, diff, payee, purpose(src_value, tag, want, d), cfg.get("category") or "", tag,
                     group=group, retro=not new, category_id=_held(cfg, "category_id"))
        k = bisect_right(mine_days, day)
        before = said.get(mine[k - 1], "") if k else ""          # (the value adjustment before this one: what the account stands by)
        if series.by_method:
            p.note = series.switched(d, before)
        t = _emit(res, ledger, p, edits)
        used.add(tag)
        # made last of all, also for an earlier day: a later day's cent of old no longer stays by itself -- its own booking
        # planned in this run, not in the next one (a night of 3.18.299: a cent waited again right after "Heute buchen")
        said[(day, _seq(t))] = before if auto and p.note else p.purpose          # (left out of a run on its own: what follows waits as well)
        mine.insert(k, (day, _seq(t))); mine_days.insert(k, day); mine_top[k:] = [_seq(t)] * (len(mine) - k)
        if d is not None:
            posted += t.amount
        preview["open"] += 1
        if p.retro:
            preview["retro_count"] += 1
            preview["back_sum"] = round(preview["back_sum"] + p.amount, 2)
    if kept and preview["open"] and not stays(None, round(target.balance - twice, 2), src_now):          # (... nor today's: the Soll is the exact value)
        preview.update(soll=exact_now, diff=round(exact_now - had, 2))
    if unknown_months:
        preview["unknown"] = unknown_months
        what = ", ".join(series.unknown[:3])
        if series.by_method:
            from valuation import text
            what = "; ".join(text(u) for u in whys.values())
        res.info.append(tr("s_wert_unbekannt") % (rule, ", ".join(unknown_months[:6]) + (" …" if len(unknown_months) > 6 else ""), what))
    if later:
        res.info.append(tr("s_wert_wartet") % (rule, ", ".join(later[-6:]), later_why))
    if monthly:          # what is open now is booked at the end of the month
        preview["diff"] = round(sum(p.amount for p in res.proposals if p.account_uuid == target.uuid), 2)


_EUROS = re.compile(r"-?\d[\d.]*,\d\d €")              # the amounts a value adjustment's text names (fmt_eur)


def _target_ok(ledger: Ledger, config: Optional[dict], res: RuleResult, rule: str, target, inside: set) -> bool:
    if target.group:
        res.warnings.append(tr("s_s_zielkonto_ist_eine_gruppe") % rule)
    elif not ledger.writable(target.uuid, config):
        res.warnings.append(tr("s_s_zielkonto_hat_eine_bankanbindung") % rule)
    elif target.uuid in inside:
        res.warnings.append(tr("s_s_zielkonto_liegt_innerhalb_der") % rule)
    else:
        return True
    return False


def _mirror_of(t: Tx) -> Optional[int]:
    m = re.search(r"#kontor-gk-(\d+)", (t.purpose or "") + " " + (t.comment or ""))
    return int(m.group(1)) if m else None


def _area_of(x, areas: Optional[Dict[str, dict]]) -> Optional[dict]:
    """The area that holds account x (None: no area)."""
    for area in (areas or {}).values():
        if any(y.uuid == x.uuid for y in area.get("leaves") or []):
            return area
    return None


def _stand_ins(pays: List[Tx], booked: List[Tx]) -> List[Tuple[Tx, Tx]]:
    """Which booking on the loan's account stands for which payment: the same amount, at most SAME_PAYMENT_DAYS apart -- as many
    pairs as there can be, of those the ones fewest days apart. The nearest first would not do: of two instalments a week apart, each
    booked six days later, the second would take the first one's booking and leave it to be booked again. In the order of their days
    (crossing two pairs never brings them closer), run by run of days within reach of each other."""
    out: List[Tuple[Tx, Tx]] = []
    same: Dict[int, Tuple[List[Tx], List[Tx]]] = {}
    for t in pays:
        if abs(t.amount) >= 0.005:
            same.setdefault(round(-t.amount * 100), ([], []))[0].append(t)
    for x in booked:
        if round(x.amount * 100) in same:
            same[round(x.amount * 100)][1].append(x)
    for ps, xs in same.values():
        runs: List[Tuple[List[Tx], List[Tx]]] = []
        last = None
        for side, t in sorted([(0, t) for t in ps] + [(1, x) for x in xs], key=lambda e: (e[1].booking_date, e[0], e[1].id)):
            if last is None or (t.booking_date - last).days > SAME_PAYMENT_DAYS:
                runs.append(([], []))
            runs[-1][side].append(t); last = t.booking_date
        for a, b in runs:
            if not a or not b:
                continue
            # best[i][j]: (pairs, less their days) of the first i payments and the first j bookings
            best = [[(0, 0)] * (len(b) + 1) for _ in range(len(a) + 1)]
            gap = lambda i, j: abs((b[j - 1].booking_date - a[i - 1].booking_date).days)
            for i in range(1, len(a) + 1):
                for j in range(1, len(b) + 1):
                    best[i][j] = max(best[i - 1][j], best[i][j - 1])
                    if gap(i, j) <= SAME_PAYMENT_DAYS:
                        n, days = best[i - 1][j - 1]
                        best[i][j] = max(best[i][j], (n + 1, days - gap(i, j)))
            i, j = len(a), len(b)
            while i and j:
                if best[i][j] == best[i - 1][j]:
                    i -= 1
                elif best[i][j] == best[i][j - 1]:
                    j -= 1
                else:
                    out.append((a[i - 1], b[j - 1])); i -= 1; j -= 1
    return out


def _transfer_pairs(cand: list, named: set, ends: Optional[Dict[Tuple[int, int], int]] = None) -> List[Tuple[Tx, Tx]]:
    """Which payment's money each credit is (cand: the pairs possible -- (gap, smaller id, larger id, booking, booking), each
    within the days; named: those whose credit names the payment's account; ends: per pair how many of its two bookings name
    an account of the other area -- as mirror_worlds weighs them). Of all choices: first the one where most payments
    find a credit; then the one with most credits naming their payment's account (a stranger's credit of the amount in between
    is not taken for it -- a night of 3.18.146); then the most ends naming the other area (a stranger's payment of the amount
    without IBAN is not taken for the one naming the credit's account -- a night of 3.18.261); then the older payments' money arrived (as an open item is settled, the oldest
    first: with one credit for two payments the first one's, the second waits for its own); then the days closest (their
    squares: each in its order rather than one near and one far; a credit before its payment twice that). Whatever order the
    accounts are looked at; per group of bookings that could pair with each other, as the balance sheet chooses (best_pairs) --
    one of more than TRANSFER_EXACT bookings in pieces of that many by date (pairs across two pieces are not looked at)."""
    from report import _best_worth                       # imported late (report imports rules)
    out_of = lambda c: (c[3], c[4]) if c[3].amount < 0 else (c[4], c[3])
    tx: Dict[int, Tx] = {}
    up: Dict[int, int] = {}                              # each booking to the first of its group (union-find)

    def top(n: int) -> int:
        while up[n] != n:
            up[n] = up[up[n]]
            n = up[n]
        return n
    for c in cand:
        tx[c[1]], tx[c[2]] = (c[3], c[4]) if c[3].id == c[1] else (c[4], c[3])
        for n in c[1:3]:
            up.setdefault(n, n)
        ra, rb = top(c[1]), top(c[2])
        if ra != rb:
            up[max(ra, rb)] = min(ra, rb)
    groups: Dict[int, list] = {}
    for c in cand:
        groups.setdefault(top(c[1]), []).append(c)
    out: List[Tuple[Tx, Tx]] = []
    for g in sorted(groups):
        es = groups[g]
        books = sorted({t.id: t for c in es for t in c[3:5]}.values(), key=lambda t: (t.booking_date, t.id))
        if len(books) > TRANSFER_EXACT:              # (a long chain of one amount, a few days apart: in pieces, by date)
            piece = {t.id: i // TRANSFER_EXACT for i, t in enumerate(books)}
            out.extend(_transfer_pairs([c for c in es if piece[c[1]] == piece[c[2]]], named, ends))
            continue
        pays = [t for t in books if t.amount < 0]
        rank = {t.id: i for i, t in enumerate(pays)}
        # each step worth more than all of the next together, as many pairs as there can be: the days (squares, up to twice
        # the days' square each), the ranks, the ends naming the other area (up to two a pair), the named ones, the pairs
        most = min(len(pays), len(books) - len(pays))
        step = 2 * MIRROR_WAIT_DAYS ** 2 * most + 1
        end_w = (len(pays) * most + 1) * step
        name_w = (2 * most + 1) * end_w
        pair_w = (most + 1) * name_w

        def price(c) -> int:
            s_, u_ = out_of(c)
            d = (u_.booking_date - s_.booking_date).days
            return (d * d * (1 if d >= 0 else 2) + step * rank[s_.id] + end_w * (2 - (ends or {}).get((c[1], c[2]), 0))
                    + (0 if (c[1], c[2]) in named else name_w) - pair_w)
        out.extend(_best_worth(sorted(es, key=lambda c: (price(c), c[1], c[2])), tx, price))
    return out


def _payment_legs(ledger: Ledger, a, b, originals: Dict[str, List[Tx]], areas: Optional[Dict[str, dict]],
                  config: Optional[dict], mirrored: Optional[Dict[int, set]] = None, chosen: Optional[Dict[int, date]] = None,
                  today: Optional[date] = None) -> Tuple[Dict[int, Tuple[Tx, Tx]], Dict[int, Tx], "mirror_worlds.Result"]:
    """The bank payment behind a booking of a mirror's offline side (a contribution booked against a capital account): a
    transfer between the bank accounts (fetched by MoneyMoney, no portfolio) of two different areas -- the same amount out of
    one and into the other, the counter IBAN of one naming the other account, at most MIRROR_WAIT_DAYS apart -- whose leg on
    the booking's side has the opposite amount, at most LEG_DAYS away. Which credit is which payment's, and which payment
    which booking's, where the bank data leave it open: every explanation they allow (mirror_worlds) -- what is the same in
    all is certain, the rest a question to you with its possible days; the world booked by is the best transfers
    (_transfer_pairs) and each booking on the leg nearest by either end (booked on the day the money left or came in), held to
    the days of what is mirrored already (mirrored: original -> days) and to the days you chose (chosen). A leg naming a bank
    account of the other area, or none, may, until MIRROR_WAIT_DAYS after its day (today), have its other end still on its way;
    after that, a payment's money counts as arrived where no credit can be its (its booking on its own day).
    Returns (linked: original -> (its own leg, the leg on the other side), pending: original -> its own leg, booked or
    pending in MoneyMoney, naming a bank account of the other area, whose other end may not be there yet, worlds:
    mirror_worlds.Result -- ask: original -> its possible days where Kontor asks)."""
    area_a, area_b = _area_of(a, areas), _area_of(b, areas)
    if area_a is None or area_b is None or area_a is area_b:
        return {}, {}, mirror_worlds.Result()          # a payment between the areas: within one area there is none
    c = lambda t: int(round(t.amount * 100))
    bank = lambda area: {y.uuid for y in area.get("leaves") or [] if not y.group and not y.portfolio and not ledger.writable(y.uuid, config)}
    banks = {a.uuid: bank(area_a), b.uuid: bank(area_b)}
    offline = [x for x in (a, b) if banks[x.uuid] and ledger.writable(x.uuid, config)]
    amounts = {abs(c(t)) for x in offline for t in originals[x.uuid]}
    if not offline or not amounts or not banks[a.uuid] or not banks[b.uuid]:
        return {}, {}, mirror_worlds.Result()
    own = ledger.own_ibans()
    iban = lambda t: (t.counter_iban or "").replace(" ", "").upper()
    other = {a.uuid: b, b.uuid: a}
    side = {u: x for x in (a, b) for u in banks[x.uuid]}             # bank account -> the mirror's side of its area
    booked: Dict[Tuple[str, int], List[Tx]] = {}                      # (account, cents) -> its bookings by day
    legs: Dict[Tuple[str, int], List[Tx]] = {}                        # (side, cents) -> bookings, also pending ones
    for u, x in side.items():
        for t in ledger.transactions(u, booked_only=False):
            if abs(c(t)) in amounts:
                if t.booked and t.id > 0:
                    booked.setdefault((u, c(t)), []).append(t)
                legs.setdefault((x.uuid, c(t)), []).append(t)
    for v in booked.values():
        v.sort(key=lambda t: (t.booking_date, t.id))
    days_of = {k: [t.booking_date for t in v] for k, v in booked.items()}
    mine = {u: (ledger.accounts[u].iban or "").replace(" ", "").upper() for u in side}
    rows: Dict[str, List[Tx]] = {}

    def rival(x: Tx, y: Tx) -> bool:
        """x names another of your accounts than y's -- and that one has a booking of y's amount within the days: x is that
        one's (not if it has none: a sub-account paid, the bank named the main account -- y's then, as without its IBAN)."""
        q = own.get(iban(x))
        if q is None or iban(x) == mine[y.account_uuid]:
            return False
        near_ = lambda z: c(z) == c(y) and abs((z.booking_date - x.booking_date).days) <= MIRROR_WAIT_DAYS
        return any(near_(z) for z in booked.get((q, c(y)), []) if z.id != y.id) if q in side else \
            any(near_(z) for z in rows.setdefault(q, ledger.transactions(q)))
    cand, seen_pair, named = [], set(), set()                        # named: pairs whose credit names the payment's account
    for (u, k), txs in booked.items():
        for t in txs:
            p = own.get(iban(t))
            if p is None or p not in side or side[p] is side[u]:
                continue
            row = booked.get((p, -k), [])
            i = bisect_right(days_of.get((p, -k), []), t.booking_date - timedelta(days=MIRROR_WAIT_DAYS + 1))
            for o in row[i:]:
                gap = (o.booking_date - t.booking_date).days
                if gap > MIRROR_WAIT_DAYS:
                    break
                if rival(o, t) or rival(t, o):
                    continue                                          # (it names another of your accounts: from or to that one)
                key = (min(t.id, o.id), max(t.id, o.id))
                if key not in seen_pair:
                    seen_pair.add(key); cand.append((abs(gap), key[0], key[1], t, o))
                    s_, u_ = (t, o) if t.amount < 0 else (o, t)
                    if iban(u_) == mine[s_.account_uuid]:
                        named.add(key)
    claims = lambda t: own.get(iban(t)) in banks[other[side[t.account_uuid].uuid].uuid]     # it names the other area's account
    ends = {(cd[1], cd[2]): int(claims(cd[3])) + int(claims(cd[4])) for cd in cand}
    transfers = _transfer_pairs(cand, named, ends)                    # (money out, money in): the best choice
    # every explanation the bank data allow (mirror_worlds): bank bookings of the transfers possible, each serving the
    # originals of its side with the opposite amount; an original's legs: on its side, the opposite amount, LEG_DAYS away
    sign = lambda k: 1 if k > 0 else -1
    order = lambda t: (t.booking_date, c(t), t.account_uuid, iban(t), t.purpose or "", t.name or "", t.id)
    tx: Dict[int, Tx] = {}
    w_legs, w_pairs = {}, []
    for cd in cand:
        s_, u_ = (cd[3], cd[4]) if cd[3].amount < 0 else (cd[4], cd[3])
        for t in (s_, u_):
            tx[t.id] = t
            w_legs[t.id] = ((side[t.account_uuid].uuid, -sign(c(t))), t.booking_date, order(t))
        early = (s_.booking_date - u_.booking_date).days > EARLY_DAYS                 # (then no sure end of that payment)
        w_pairs.append((s_.id, u_.id, mirror_worlds.NAMED * ((cd[1], cd[2]) in named) + (0 if early else claims(s_) + claims(u_))))
    # ... and where the payment names no account (without IBAN): by amount alone, a world may pair it with any credit of the
    # amount on the other side within the days that does not say it came from elsewhere -- naming none, a stranger's bank
    # (your account under another IBAN), or another account of the payer's area (unless that one paid it: rival). Never the
    # best choice on that alone: only the credit says where it came from (a credit naming the payer's area: as claims)
    for (u, k), v in booked.items():
        if k > 0:
            continue
        x_, y_ = side[u].uuid, other[side[u].uuid].uuid
        for s_ in v:
            if iban(s_):
                continue
            for w in banks[y_]:
                row = booked.get((w, -k), [])
                i = bisect_right(days_of.get((w, -k), []), s_.booking_date - timedelta(days=MIRROR_WAIT_DAYS + 1))
                for u_ in row[i:]:
                    if (u_.booking_date - s_.booking_date).days > MIRROR_WAIT_DAYS:
                        break
                    q = own.get(iban(u_))
                    key = (min(s_.id, u_.id), max(s_.id, u_.id))
                    if key in seen_pair or (q is not None and (q not in banks[x_] or rival(u_, s_))):
                        continue                                      # (from your own area, a third one, or another payer)
                    seen_pair.add(key)
                    for t in (s_, u_):
                        tx[t.id] = t
                        w_legs[t.id] = ((side[t.account_uuid].uuid, -sign(c(t))), t.booking_date, order(t))
                    early = (s_.booking_date - u_.booking_date).days > EARLY_DAYS
                    w_pairs.append((s_.id, u_.id, 0 if early else int(claims(u_))))
    # ... and a bank booking naming an account of the other area (or none of yours: none, a credit from a stranger's bank) within
    # MIRROR_WAIT_DAYS of its day: its other end may still be on its way (a credit not there yet, a payment fetched later) --
    # in a world, paired with that one (LATER): an original whose own leg it is, or may be that other end, waits for it;
    # naming none of the other area's, only possibly (as by amount alone). Once that time is over, a payment naming the other
    # area's account, or none, counts as arrived (SOMEDAY: lost money would come back as a return) where no credit can be
    # its -- an original on it keeps its own day and takes that transfer, no other one's (a credit's payment did happen:
    # from where the bank data show, else from an account they do not)
    want = {(x.uuid, -c(t)) for x in offline for t in originals[x.uuid]}
    named_in = {i for key in named for i in key}
    ahead: Dict[str, List[Tuple[Tx, Hashable]]] = {}                  # side -> (booking, the other end on its way there)
    for (u, k), v in booked.items():
        x = side[u]
        z = other[x.uuid]
        mine_, theirs_ = (x.uuid, k) in want, (z.uuid, -k) in want
        if today is None or not (mine_ or theirs_):
            continue
        for t in v:
            late = today > t.booking_date + timedelta(days=MIRROR_WAIT_DAYS)
            loose = not iban(t) or (k > 0 and own.get(iban(t)) is None)   # (by amount alone: no IBAN, a credit from an
            if not ((claims(t) or loose) and (k < 0 or not late)):           # account not shown -- a payment to a stranger
                continue                                                      # went to the stranger)
            tx[t.id] = t
            w_legs[t.id] = ((x.uuid, -sign(k)), t.booking_date, order(t))
            vid = ("later", t.id)
            when = mirror_worlds.SOMEDAY if late else mirror_worlds.LATER
            w_legs[vid] = ((z.uuid, sign(k)) if theirs_ else None, when, (when,) + order(t)[1:])
            if w_legs[vid][0] is not None:
                ahead.setdefault(z.uuid, []).append((t, vid))
            # (a credit names its payment's account: its payment still to come, unless one from there is already in)
            kind = (1 + (mirror_worlds.NAMED if k > 0 and t.id not in named_in else 0)) if claims(t) else 0
            w_pairs.append((t.id, vid, kind) if k < 0 else (vid, t.id, kind))
    by_sc: Dict[Tuple[str, int], List[Tx]] = {}
    for t in tx.values():
        by_sc.setdefault((side[t.account_uuid].uuid, c(t)), []).append(t)
    for v in by_sc.values():
        v.sort(key=lambda t: (t.booking_date, t.id))
    sc_days = {k: [t.booking_date for t in v] for k, v in by_sc.items()}
    w_orig, w_links = {}, {}
    for x in offline:
        for t in originals[x.uuid]:
            k = (x.uuid, -c(t))
            ds = sc_days.get(k, [])
            lo = bisect_right(ds, t.booking_date - timedelta(days=LEG_DAYS + 1))
            hi = bisect_right(ds, t.booking_date + timedelta(days=LEG_DAYS))
            w_orig[t.id] = ((x.uuid, sign(c(t))), t.booking_date, order(t))
            w_links[t.id] = [z.id for z in by_sc[k][lo:hi]] if ds else []
            w_links[t.id] += [vid for z, vid in ahead.get(x.uuid, ()) if c(z) == c(t)          # (its own leg may come yet)
                              and abs((z.booking_date - t.booking_date).days) <= LEG_DAYS + MIRROR_WAIT_DAYS]
    held = {o: set(d) for o, d in (mirrored or {}).items() if o in w_orig and d}
    # what is on its way may never come: the worlds as they will be then (after MIRROR_WAIT_DAYS nothing of today's is on its
    # way any more) -- a day certain now but no possible day then, or a question then, is not certain yet (mirror_worlds._decide:
    # it waits)
    future = None
    if today is not None and any(v[1] == mirror_worlds.LATER for v in w_legs.values()):
        future = _payment_legs(ledger, a, b, originals, areas, config, mirrored, chosen,
                               today + timedelta(days=MIRROR_WAIT_DAYS + 1))[2]
    worlds = mirror_worlds.solve(w_legs, w_pairs, w_orig, w_links, held, {o: d for o, d in (chosen or {}).items() if o in w_orig},
                                 {(s_.id, u_.id) for s_, u_ in transfers}, future)
    other_leg = {x: y for d, u in worlds.pairs for x, y in ((d, u), (u, d))}
    used = set(other_leg)
    linked: Dict[int, Tuple[Optional[Tx], Tx]] = {o: (tx[l], tx[other_leg[l]]) for o, l in worlds.leg.items()}
    linked.update((o, (None, tx[x])) for o, x in worlds.ahead.items())   # (its own leg not there yet: the other end's day)
    pending: Dict[int, Tx] = {o: tx[l] for o, l in worlds.wait.items()}     # (its other end may be on its way: it waits)
    pending.update((o, tx[l]) for o, l in worlds.own.items() if o not in worlds.wait)   # (... its time over: on its own day --
                                                                    # not while it waits: what comes may give another)
    for x in offline:
        theirs = banks[other[x.uuid].uuid]
        for t in originals[x.uuid]:
            if t.id in linked or t.id in pending or (mirrored or {}).get(t.id):
                continue
            leg = min((s for s in legs.get((x.uuid, -c(t)), []) if s.id not in used and own.get(iban(s)) in theirs
                       and abs((s.booking_date - t.booking_date).days) <= LEG_DAYS),
                      key=lambda s: (abs((s.booking_date - t.booking_date).days), s.id), default=None)
            if leg is not None:
                pending[t.id] = leg
    return linked, pending, worlds


def plan_mirror(ledger: Ledger, res: RuleResult, rule: str, a, b, cfg: dict, config: Optional[dict], pv: dict,
                skip: Optional[set] = None, edits: Optional[Dict[str, dict]] = None, group: str = "",
                owner: Optional[Dict[str, str]] = None, seen: Optional[Seen] = None, start=None, auto: bool = False,
                today: Optional[date] = None, areas: Optional[Dict[str, dict]] = None) -> None:
    """Account mirror ("Kontenspiegel", config key account_mirrors; owner: account -> who it belongs to, the sender or recipient
    of a mirrored booking -- the company or person, not the account): every booking of one account from `start` on (a day,
    "alles"; None: what is new since the last check) comes into the other with the opposite sign -- same day, its text, a mark
    naming the original (#kontor-gk-<id>) -- into each side that is an offline account. A payment (_payment_legs: the booking
    stands for a transfer between the bank accounts of the two areas) is mirrored on the day its money came into the other
    side's bank account -- what is on its way is in neither company, also over a month end; until the credit is there it waits,
    at most MIRROR_WAIT_DAYS after the payment (a note), then on the day of the original as before (its money counts as
    arrived). Where the bank data leave open which payment is which booking's and the month depends on it: a question with
    every possible day (the note, days of the proposal); what it books without a note holds the rest to it in the same plan,
    as once mirrored (MIRROR_ROUNDS). A mirrored booking is never
    mirrored back, a value adjustment never mirrored. Mirrored is what has its counterpart: by the mark, or booked by hand on
    both sides (same day, same amount, opposite sign; days apart only as the two ends of one such transfer -- else, up to a
    month apart, the proposal names the possible counterpart and waits for you); a mirrored booking whose original got a new number in
    MoneyMoney (same amount, same day -- or up to MIRROR_MOVED_DAYS away if you moved it, then a note) still counts. Kontor never changes or deletes: a mirrored booking whose original is gone
    or changed is a note to correct it there; one deleted itself is not proposed
    again (made.py), until you say so."""
    seen = seen or Seen()
    sides = [x for x in (a, b) if ledger.writable(x.uuid, config)]
    if not sides:
        res.warnings.append(tr("s_s_spiegel_kein_offline") % (rule, a.name, b.name))
        return
    real = {x.uuid: list(ledger.transactions(x.uuid)) for x in (a, b)}

    # originals: real bookings from MoneyMoney (their number is known) that are no mirrored ones and no value adjustments
    originals = {x.uuid: [t for t in real[x.uuid] if t.id > 0 and _mirror_of(t) is None and abs(t.amount) >= 0.005
                          and not any(is_value_tag(m) for m in marks_in(t.purpose))] for x in (a, b)}
    by_id = {t.id: t for x in (a, b) for t in originals[x.uuid]}
    other = {a.uuid: b, b.uuid: a}
    mirror_days: Dict[int, set] = {}                 # original -> the days of its mirrored bookings
    for x in (a, b):
        for m in real[x.uuid]:
            if _mirror_of(m) is not None:
                mirror_days.setdefault(_mirror_of(m), set()).add(m.booking_date)
    chosen: Dict[int, date] = {}                     # original -> the day you chose for its mirrored booking (approval)
    for x in (a, b):
        for t in originals[x.uuid]:
            ch = (edits or {}).get(bkey(other[x.uuid].uuid, MIRROR_TAG + str(t.id))) or {}
            try:
                chosen[t.id] = date.fromisoformat(str(ch["date"]))
            except (KeyError, TypeError, ValueError):
                pass
    def round_(extra: Dict[int, Tuple[date, bool]]):
        """One pass over the mirror -- extra: originals this plan books without a note (their day, retro), held to it as if
        mirrored already; what it plans goes into sub and out (original, proposal, edits), nothing posted yet."""
        sub = RuleResult()
        out: List[Tuple[int, Proposal, Optional[Dict[str, dict]]]] = []
        def counts(t: Tx) -> bool:
            if start == "all":
                return True
            if isinstance(start, date):
                return t.booking_date >= start
            return fresh(t) or waiting(t)

        md = dict(mirror_days)
        md.update((o, {d}) for o, (d, _) in extra.items())      # (booked in this plan: held as mirrored)
        linked, pending, worlds = _payment_legs(ledger, a, b, originals, areas, config, md, chosen, today)
        due = lambda t: (extra[t.id][0] if t.id in extra else linked[t.id][1].booking_date if t.id in linked
                         else t.booking_date)                                  # the day the money came in there
        mate: Dict[int, Tx] = {}                         # a booking by hand -> its counterpart that waits for its transfer (below)
        wait_end = lambda t: pending[(mate[t.id] if t.id in mate else t).id].booking_date + timedelta(days=MIRROR_WAIT_DAYS)
        waiting = lambda t: (t.id in pending or t.id in mate) and today is not None and today <= wait_end(t)
        # new: the original, or its credit came in since the last check, or its waiting ended since then, or it waited then --
        # what booking fully automatically would have booked at once, it books when it is due
        fresh = lambda t: (seen.new_tx(t) or (t.id in linked and seen.new_tx(linked[t.id][1]))
                           or ((t.id in pending or t.id in mate) and seen.since(wait_end(t))) or mkey(t) in seen.waited)
        mkey = lambda t: bkey(other[t.account_uuid].uuid, MIRROR_TAG + str(t.id))          # (its mirrored booking: this mirror's)
        known_from = getattr(ledger, "since", None)
        done_ids: set = set()
        marked = named = 0                           # named: a booking said to be gone, changed or twice (the balances differ by it)
        got_txs: List[Tx] = []                       # what counts as mirrored (marked + pairs): its mirrored booking, or one of a pair
        orphans: List[Tuple] = []
        for x in (a, b):
            src = other[x.uuid]
            for m in real[x.uuid]:
                oid = _mirror_of(m)
                if oid is None:
                    continue
                o = by_id.get(oid)
                if o is None or o.account_uuid != src.uuid:
                    orphans.append((x, src, m, oid))
                    continue
                if oid in done_ids:                          # mirrored a second time (its mark twice in MoneyMoney): one is too many
                    named += 1; sub.warnings.append(tr("s_buchung_doppelt") % (rule, m.booking_date.strftime("%d.%m.%Y"), shown_eur(m.amount), x.name))
                    continue
                done_ids.add(oid); marked += 1; got_txs.append(m)
                # (judged cautiously -- too many worlds to look at each: a day it may have holds, though none of the
                # worlds tried keeps it -- what is mirrored is not worked out anew)
                if abs(m.amount + o.amount) >= 0.005 or (m.booking_date not in (o.booking_date, due(o)) and not (
                        oid in worlds.cautious and m.booking_date in worlds.days.get(oid, ()))):
                    named += 1; sub.warnings.append(tr("s_s_spiegel_geaendert") % (x.name, m.booking_date.strftime("%d.%m.%Y"), shown_eur(m.amount), src.name,
                                                                       o.booking_date.strftime("%d.%m.%Y"), shown_eur(o.amount)))
        cents = lambda t: int(round(t.amount * 100))
        refused = not_booked_keys(config)
        # (a mirrored booking you deleted in MoneyMoney is not mirrored again, but its original still has a counterpart you may have
        # entered by hand instead: it pairs, after all the others -- that one would be mirrored back, the amount twice)
        lost_keys = not_booked_keys(config, DELETED)
        lost = lambda t, x: bkey(other[x.uuid].uuid, MIRROR_TAG + str(t.id)) in lost_keys
        free = lambda t, x: bkey(other[x.uuid].uuid, MIRROR_TAG + str(t.id)) not in refused or lost(t, x)
        live = [(x, src, m) for x, src, m, oid in orphans if not (oid in _all_ids(ledger) or (known_from and m.booking_date < known_from))]
        # its original has a new number in MoneyMoney (deleted and entered again, replaced): first the booking of that amount on the
        # same day (not one whose mirror you turned down); the rest after the pairs booked by hand below
        rest = []
        for x, src, m in live:
            hit = min((o for o in originals[src.uuid] if o.id not in done_ids and free(o, src) and m.booking_date in (o.booking_date, due(o))
                       and abs(o.amount + m.amount) < 0.005), key=lambda o: lost(o, src), default=None)
            if hit is not None:
                done_ids.add(hit.id); marked += 1; got_txs.append(m)
            else:
                rest.append((x, src, m))
        # pairs booked by hand on both sides: the same day, the same amount with the opposite sign, each booking in one pair only;
        # not a booking whose mirror you turned down ("Don't book" -- it must not swallow another). Days apart (the two ends of a
        # transfer between banks, entered on their days -- only in what was there before the mirror): no pair, the proposal names
        # the possible counterpart and waits for your approval
        free_b: Dict[Tuple[date, int], List[Tx]] = {}
        for u in sorted(originals[b.uuid], key=lambda t: (lost(t, b), t.booking_date, t.id)):
            if u.id not in done_ids and free(u, b):
                free_b.setdefault((u.booking_date, cents(u)), []).append(u)
        pairs = 0
        for t in sorted(originals[a.uuid], key=lambda t: (lost(t, a), t.booking_date, t.id)):
            if t.id in done_ids or not free(t, a):
                continue
            hit = free_b.get((t.booking_date, -cents(t)))
            if hit:
                u = hit.pop(0)
                done_ids.update((t.id, u.id)); pairs += 1; got_txs.append(u if b in sides else t)
        # ... and days apart, where the two are booked against the two ends of one transfer (the money left one area's bank
        # account and came into the other's): the same payment, each side on its day
        ends = {}
        for t in originals[b.uuid]:
            if t.id in linked and linked[t.id][0] is not None and t.id not in done_ids and free(t, b):
                ends[(linked[t.id][0].id, linked[t.id][1].id)] = t
        for t in sorted(originals[a.uuid], key=lambda t: (t.booking_date, t.id)):
            if t.id in linked and linked[t.id][0] is not None and t.id not in done_ids and free(t, a):
                u = ends.pop((linked[t.id][1].id, linked[t.id][0].id), None)
                if u is not None:
                    done_ids.update((t.id, u.id)); pairs += 1; got_txs.append(u if b in sides else t)
        # ... then, if you moved the mirrored booking, the nearest original of that amount up to MIRROR_MOVED_DAYS away, the
        # closest of all first (a note: the days differ) -- else Kontor would mirror the new one again and the amount would be
        # there twice; further away it is another booking (a weekly payment): mirrored, and the old one has no original
        cand = sorted((lost(o, src), abs((o.booking_date - m.booking_date).days), i, o.id) for i, (x, src, m) in enumerate(rest) for o in originals[src.uuid]
                      if o.id not in done_ids and free(o, src) and abs(o.amount + m.amount) < 0.005
                      and abs((o.booking_date - m.booking_date).days) <= MIRROR_MOVED_DAYS)
        got = {}
        for _, _, i, oid2 in cand:
            if i in got or oid2 in done_ids:
                continue
            got[i] = by_id[oid2]; done_ids.add(oid2); marked += 1; got_txs.append(rest[i][2])
        for i, (x, src, m) in enumerate(rest):
            hit = got.get(i)
            if hit is not None:
                named += 1; sub.warnings.append(tr("s_s_spiegel_geaendert") % (x.name, m.booking_date.strftime("%d.%m.%Y"), shown_eur(m.amount), src.name,
                                                                   hit.booking_date.strftime("%d.%m.%Y"), shown_eur(hit.amount)))
            else:
                named += 1; sub.warnings.append(tr("s_s_spiegel_original_weg") % (x.name, m.booking_date.strftime("%d.%m.%Y"), shown_eur(m.amount), src.name, x.name))
        # entered by hand where Kontor had mirrored already (the other end's booking came first): one of the two is too many
        kontor_m = {x.uuid: [m for m in real[x.uuid] if _mirror_of(m) is not None] for x in (a, b)}
        twin: Dict[int, Tx] = {}
        for x in (a, b):
            used: set = set()
            for t in sorted(originals[x.uuid], key=lambda t: (t.booking_date, t.id)):
                if t.id in done_ids:
                    continue
                m = min((m for m in kontor_m[x.uuid] if m.id not in used and cents(m) == cents(t) and abs((m.booking_date - t.booking_date).days) <= MIRROR_DAYS),
                        key=lambda m: (abs((m.booking_date - t.booking_date).days), m.id), default=None)
                if m is not None:
                    used.add(m.id); twin[t.id] = m
                    named += 1; sub.warnings.append(tr("s_s_spiegel_doppelt_hand") % (x.name, t.booking_date.strftime("%d.%m.%Y"), shown_eur(t.amount), m.booking_date.strftime("%d.%m.%Y")))
        # the possible counterpart of a booking left without a pair: the nearest one of the same amount on the other side, up to
        # NEAR_DAYS apart, itself without a pair and not turned down; the two halves name each other only where each is the
        # other's nearest and the other half is proposed too (its side an offline account, from "Buchen ab")
        left = {x.uuid: [t for t in originals[x.uuid] if t.id not in done_ids and free(t, x)] for x in (a, b)}
        near_of: Dict[int, Tx] = {}
        for x in (a, b):
            for t in left[x.uuid]:
                u = min((u for u in left[other[x.uuid].uuid] if cents(u) == -cents(t) and abs((u.booking_date - t.booking_date).days) <= NEAR_DAYS),
                        key=lambda u: (abs((u.booking_date - t.booking_date).days), u.id), default=None)
                if u is not None:
                    near_of[t.id] = u
        # what waits for the other end of its transfer -- and a booking by hand whose counterpart (each the other's nearest) waits
        # so: it waits with it (once the credit is there, the two may be the two ends of the transfer: a pair; turned down alone
        # meanwhile, the other would come later, the amount twice) -- with no transfer by then, the two are proposed to check
        for x in (a, b):
            for t in left[x.uuid]:
                n = near_of.get(t.id)
                if n is not None and n.id in pending and (t.id not in pending or pending[t.id] is pending[n.id]) and near_of.get(n.id) is t \
                        and t.id not in twin:                             # (also where it waits for that one's transfer itself)
                    mate[t.id] = n
        side_of = {t.id: x for x in (a, b) for t in originals[x.uuid]}
        eligible = lambda t: (other[side_of[t.id].uuid] in sides and t.id not in done_ids and counts(t)
                              and not _skipped(skip, other[side_of[t.id].uuid].uuid, MIRROR_TAG + str(t.id)))
        # (its counterpart holds a booking by hand back also where that one is not mirrored itself -- before "Buchen ab": once the
        # credit is there, the two are a pair; mirrored meanwhile, the amount would be there twice. Only where its own side is an
        # offline account: the ends of a transfer are paired there only -- a bank account's booking never becomes such a pair)
        held = {t.id for x in (a, b) for t in originals[x.uuid] if eligible(t) and waiting(t) and (t.id not in mate or x in sides)
                and t.id not in extra}
        sub.waited += sorted(mkey(by_id[o]) for o in held)
        booked = waits = owed = 0                    # owed: what is still to mirror, not planned here (cents, into the target)
        for x in (a, b):
            target = other[x.uuid]
            if target not in sides:
                continue
            for t in sorted(originals[x.uuid], key=lambda t: (t.booking_date, t.id)):
                if t.id in done_ids or (t.id not in extra and not counts(t)):
                    continue
                tag = MIRROR_TAG + str(t.id)
                if _skipped(skip, target.uuid, tag):
                    if bkey(target.uuid, tag) not in refused:
                        owed -= cents(t)                 # (left out of this run only: still to mirror)
                    continue
                if t.id in held:
                    day, until = t.booking_date.strftime("%d.%m.%Y"), wait_end(t).strftime("%d.%m.%Y")
                    sub.waits.append(tr("s_spiegel_wartet_mit") % (target.name, shown_eur(-t.amount), day, mate[t.id].booking_date.strftime("%d.%m.%Y"), until)
                                        if t.id in mate else tr("s_spiegel_wartet") % (target.name, shown_eur(-t.amount), day, until))
                    waits += 1
                    owed -= cents(t)
                    continue
                if auto and t.id not in extra and not fresh(t):
                    owed -= cents(t)                     # (older: waits for your approval)
                    continue
                text = TAG_RE.sub("", (t.purpose or t.name or "")).strip(" ·") or "-"          # the original's own mark stays there
                near = near_of.get(t.id)
                mutual = near is not None and t.id not in twin and near_of.get(near.id) is t and x in sides and counts(near) and not lost(near, target)
                pair = bkey(x.uuid, MIRROR_TAG + str(near.id)) if mutual else ""          # the other half: its own proposal, mirrored here
                note = (tr("s_spiegel_doppelt_note") % (x.name, twin[t.id].booking_date.strftime("%d.%m.%Y")) if t.id in twin
                        else tr("s_spiegel_gegenstueck" if mutual else "s_spiegel_gegenstueck_1") % (target.name, near.booking_date.strftime("%d.%m.%Y")) if near else "")
                # which payment is this booking's the bank data leave open: a question, with every day it may have (the true one
                # among them) -- your choice of one of them holds the others to it; a day chosen that is no longer possible, or
                # days chosen that cannot all be, are said
                days = [] if t.id in extra else worlds.ask.get(t.id) or []
                said = []
                if days:
                    said.append(tr("s_spiegel_tag_offen") % ", ".join(d.strftime("%d.%m.%Y") for d in days))
                if t.id in chosen and chosen[t.id] not in days and chosen[t.id] != due(t):
                    said.append(tr("s_spiegel_tag_nicht_mehr") % chosen[t.id].strftime("%d.%m.%Y"))
                if t.id in worlds.clash:
                    said.append(tr("s_spiegel_tage_widerspruch"))
                elif t.id in worlds.unchecked and t.id in chosen:
                    said.append(tr("s_spiegel_tage_ungeprueft"))           # (too many worlds to tell: your days hold)
                note = "" if t.id in extra else " ".join(z for z in [note] + said if z)
                p = Proposal(rule, "mirror", target.uuid, target.path, due(t), round(-t.amount, 2), (owner or {}).get(x.uuid) or x.name,
                             _fill(DEFAULT_TEXTS["mirror_text"], source=x.name, text=text, tag=tag), cfg.get("category") or "", tag,
                             group=group, retro=extra[t.id][1] if t.id in extra else not fresh(t),
                             note=note, pair=pair, days=[d.isoformat() for d in days] if len(days) > 1 else [],
                             category_id=_held(cfg, "category_id"))
                # days you chose that cannot all be: booked by the bank data as if you had chosen none (a note) -- never on them
                ed = edits
                if t.id in worlds.clash and p.key in (edits or {}):
                    ed = {**edits, p.key: {k: v for k, v in edits[p.key].items() if k != "date"}}
                out.append((t.id, p, ed))
                booked += 1
        return sub, out, {"marked": marked, "pairs": pairs, "booked": booked, "waits": waits, "owed": owed, "named": named,
                          "asked": any(p.days for _, p, _ in out), "got": got_txs}

    # what this plan books without a note holds the rest to it, as once mirrored (what it booked by the best of several worlds
    # alike in their month sums fixes the others' days): planned again with it until nothing more follows -- in one plan, not
    # one run later (booking fully automatically: what waited only for that booking is booked with it)
    extra: Dict[int, Tuple[date, bool]] = {}
    for _ in range(MIRROR_ROUNDS):
        sub, out, n = round_(extra)
        new = {o: (p.booking_date, p.retro) for o, p, _ in out if not p.note and o not in extra}
        if not new or not (n["waits"] or n["asked"]):
            break
        extra.update(new)
    res.warnings += sub.warnings
    res.waits += sub.waits
    res.waited += sub.waited
    for _, p, ed in out:
        _emit(res, ledger, p, ed)
    marked, pairs, booked, waits = n["marked"], n["pairs"], n["booked"], n["waits"]
    res.booked += n["got"]
    # mirrored both ways, the two accounts show the same from two sides: their balances in MoneyMoney (without value adjustments)
    # add up to nothing once everything is mirrored -- what is still to mirror counts as booked (planned here, waiting, left for
    # your approval). Not explained: a booking on one side only (before "Buchen ab", or its mirror turned down), a start balance
    # on one side, a mirrored booking changed there -- said, with the difference (only both ways: a bank account's balance holds
    # what came before its first booking read)
    gap = None
    if len(sides) == 2:
        value = sum(int(round(t.amount * 100)) for x in (a, b) for t in ledger.transactions(x.uuid, booked_only=False)
                    if any(is_value_tag(m) for m in marks_in(t.purpose)))
        # booked into a side by a rule planned before (a loan) or written by Kontor and not read back yet (no number in
        # MoneyMoney yet): mirrored once it has one -- still to mirror, as above
        unread = sum(int(round(t.amount * 100)) for x in (a, b) for t in real[x.uuid] if t.id <= 0 and _mirror_of(t) is None
                     and not any(is_value_tag(m) for m in marks_in(t.purpose))
                     and (not isinstance(start, date) or t.booking_date >= start))
        gap = int(round(a.balance * 100)) + int(round(b.balance * 100)) - value + n["owed"] - unread
        if gap and not n["named"]:                   # (a booking named gone, changed or twice: said already, by it)
            res.warnings.append(tr("s_spiegel_saldo") % (a.name, b.name, shown_eur(abs(gap) / 100.0)))
    pv.update(gap=None if gap is None else round(gap / 100.0, 2), direction="both" if len(sides) == 2 else ("to_a" if sides[0] is a else "to_b"), mirrored=marked + pairs, open=booked, waiting=waits,
              paare=pairs, saldo_a=round(a.balance, 2), saldo_b=round(b.balance, 2),
              begin=start.isoformat() if isinstance(start, date) else start if start == "all" else None)


MIRROR_ROUNDS = 4   # a mirror planned again with what it books without a note at most this often (one more is rare)
MIRROR_DAYS = 7     # a mirror: a booking by hand this close to Kontor's own mirrored one of the same amount -- one is too many
MIRROR_WAIT_DAYS = 5    # a transfer's credit at most this many days after its debit (a business day; over Easter 5 days, as
                        # report.PAIR_DAYS_IBAN) -- a mirrored payment waits this long for it
TRANSFER_EXACT = 200    # bookings of one group of transfers up to which the best choice is searched (a second at most)
LEG_DAYS = 7            # a booking in a capital account and the bank payment it stands for (as report.COUNTER_DAYS)
EARLY_DAYS = 2          # a credit booked up to this many days before its payment (an instant payment over a weekend) is a sure
                        # end of it; earlier, only possibly its (mirror_worlds: as by amount alone)
MIRROR_MOVED_DAYS = 3   # a mirrored booking you moved this far still counts for its original entered again (a new number)
NEAR_DAYS = 31      # a booking by hand on the other side up to a month apart: the proposal says so and waits for you


def current_day(cfg: dict, today: date) -> date:
    """The day a participation is booked for now: today (daily), the end of last month (monthly)."""
    return date(today.year, today.month, 1) - timedelta(days=1) if cfg.get("cycle") == "monthly" else today


def default_start(ledger: Ledger, cfg: dict, area: dict, today: date, extra: Iterable[str] = ()) -> Optional[date]:
    """For a company without "Buchen ab" (not written by the interface): since Kontor's first booking for its participation
    (its value adjustments; extra: further accounts), at the latest the day booked for now (a booking of Kontor's you moved to
    a later day must not leave that day out) -- None if there is none."""
    accs: List[str] = []
    for ref in [cfg.get("participation")] + list(extra):
        try:
            accs.append(ledger.resolve(str(ref or "")).uuid)
        except KeyError:
            pass
    first = _first_mark(ledger, accs, VALUE_TAGS + (MIRROR_TAG,)) if accs else None
    return min(first, current_day(cfg, today)) if first else None


def company_start(ledger: Ledger, config: Optional[dict], cfg: dict, area: dict, today: date):
    """"Buchen ab" of a company's participation: the day set (or "all"), without one default_start."""
    start = parse_start(cfg.get("retroactive_from"))
    if start is None:
        start = default_start(ledger, cfg, area, today)
    return start


def mirrors(config: dict) -> List[dict]:
    """The account mirrors (config account_mirrors): {"a", "b", "from_date" (Buchen ab: a day, "all"), "category"} between any
    two accounts. The same pair counts once."""
    out: List[dict] = []
    seen_pairs = set()
    for m in config.get("account_mirrors") or []:
        if not isinstance(m, dict):
            continue
        a, b = m.get("a"), m.get("b")
        pair = frozenset((str(a or "").split("|")[0].strip(), str(b or "").split("|")[0].strip()))
        if not a or not b or pair in seen_pairs:
            continue
        seen_pairs.add(pair)
        out.append(dict({"a": str(a), "b": str(b), "from_date": str(m.get("from_date") or ""), "category": str(m.get("category") or ""),
                         "category_id": _held(m, "category_id")}, **({"review": True} if m.get("review") else {})))
    return out


def plan_account_mirror(ledger: Ledger, m: dict, i: int, today: date, config: Optional[dict] = None, skip: Optional[set] = None,
                        edits: Optional[Dict[str, dict]] = None, owner: Optional[Dict[str, str]] = None, seen: Optional[Seen] = None,
                        auto: bool = False, areas: Optional[Dict[str, dict]] = None) -> RuleResult:
    """One account mirror (plan_mirror) between any two accounts: of your own, of a company, of two companies. Booked from its
    "Buchen ab" on. owner: account -> the name of its area."""
    res = RuleResult()
    pv = {"kind": "mirror", "i": i}
    areas = areas or {}
    try:
        a, b = ledger.resolve(m["a"]), ledger.resolve(m["b"])
    except KeyError as e:
        res.warnings.append("%s: %s" % (tr("s_regel_gegenkonto") % str(i + 1), e))
        return res
    pv.update(a=a.uuid, b=b.uuid)
    rule = tr("s_regel_gegenkonto") % a.name
    if a.group or b.group:
        res.warnings.append(tr("s_s_quelle_ist_eine_gruppe") % rule)
        return res
    if (a.currency or "EUR").upper() != (b.currency or "EUR").upper():      # Kontor does not convert: nothing is mirrored
        res.warnings.append(tr("s_s_spiegel_waehrung") % rule)
        return res
    companies = {str(g.get("area")): g for g in (config or {}).get("companies") or [] if isinstance(g, dict)}
    party = lambda bid, area: (companies.get(bid, {}).get("counterparty") or "").strip() or area["name"]
    who = dict(owner or {})
    start = parse_start(m.get("from_date"))
    if a.uuid == b.uuid:
        res.warnings.append(tr("s_s_spiegel_selbst") % rule)
        return res
    for k, area in areas.items():                      # an account of a company: the counterparty you set for it
        if str(k) in companies:
            who.update({x.uuid: party(str(k), area) for x in (a, b) if x.uuid in {y.uuid for y in area["leaves"]}})
    if start is None:                                  # no day (not written by the interface): Kontor's first booking in the two
        first = _first_mark(ledger, [a.uuid, b.uuid], VALUE_TAGS + (MIRROR_TAG,))
        start = min(first, today) if first else None
    plan_mirror(ledger, res, rule, a, b, {"category": m.get("category") or "", "category_id": _held(m, "category_id")}, config, pv, skip, edits, "", who, seen, start, auto,
                today, areas)
    res.preview.append(pv)
    return res


# ---------------------------------------------------------------------------
# Counter bookings
# ---------------------------------------------------------------------------

COUNTER_DIRECTIONS = ("both", "in", "out")
COUNTER_MOVED_DAYS = 3      # a counter booking whose payment MoneyMoney replaced (a new number) still counts this far away
COUNTER_NOTE_DAYS = 31      # a booking of the amount this far away that no payment took: said at the proposal
COUNTER_DAYS = LEG_DAYS     # a booking in the target this close, of the opposite amount, is the payment's counter booking


def norm_iban(v) -> str:
    return re.sub(r"\s+", "", str(v or "")).upper()


def counter_accounts(c: dict) -> List[str]:
    """A counter booking rule's accounts the payments are on: "accounts" (a list; one area's in the interface), else the one
    "account" of a rule from before several could be chosen -- each once (by its id), in their order."""
    v = c.get("accounts") if c.get("accounts") is not None else c.get("account")
    out: List[str] = []
    for x in [v] if isinstance(v, str) else v if isinstance(v, list) else []:
        if isinstance(x, str) and x.strip() and x.split("|")[0].strip() not in [y.split("|")[0].strip() for y in out]:
            out.append(x.strip())
    return out


def counters(config: dict) -> List[dict]:
    """The counter bookings (config counter_bookings), each with its place in the list (i): {"accounts" (where the payments
    are: one or several), "ibans" (the other side's accounts), "target" (an offline account: the counter booking), "direction"
    (both | in | out), "from_date" (Buchen ab: a day, "all"), "category", "name" (yours; "": named by its accounts)} -- only
    complete ones."""
    out: List[dict] = []
    for i, c in enumerate(config.get("counter_bookings") or []):
        if not isinstance(c, dict) or not counter_accounts(c) or not c.get("target"):
            continue
        ib = c.get("ibans")
        ibans = [norm_iban(x) for x in ([ib] if isinstance(ib, str) else ib if isinstance(ib, list) else []) if norm_iban(x)]
        out.append(dict({"i": i, "accounts": counter_accounts(c), "target": str(c["target"]), "ibans": ibans,
                         "direction": c.get("direction") if c.get("direction") in COUNTER_DIRECTIONS else "both",
                         "from_date": str(c.get("from_date") or ""), "category": str(c.get("category") or ""),
                         "category_id": _held(c, "category_id"), "name": c["name"].strip() if isinstance(c.get("name"), str) else ""},
                        **({"review": True} if c.get("review") else {})))
    return out


def plan_counter(ledger: Ledger, c: dict, today: date, config: Optional[dict] = None, skip: Optional[set] = None,
                 edits: Optional[Dict[str, dict]] = None, owner: Optional[Dict[str, str]] = None, seen: Optional[Seen] = None,
                 auto: bool = False, shared: Optional[dict] = None) -> RuleResult:
    """One counter booking rule ("Gegenbuchung"): every payment of its `accounts` with one of the other side's accounts (ibans; in,
    out or both) from its "Buchen ab" on gets its counter booking in `target` -- the opposite amount on the payment's day, its
    text and a mark naming it (#kontor-gb-<id>). Only ever proposed, never booked on its own (also booking fully
    automatically: an IBAN tells whose account it is, not what the payment was for -- auto: nothing planned, it waits).
    Booked already is a payment with its counter booking: by the mark (or the mark of a payment MoneyMoney replaced, up to
    COUNTER_MOVED_DAYS away), or a booking in the target of the opposite amount up to COUNTER_DAYS away without a counter
    booking's mark -- by hand, or mirrored there by an account mirror (planned before, also in this plan); the nearest pairs
    first, each booking for one payment only (shared["used"], across all counter rules; shared["paid"]: a payment one rule
    took care of into this target, no other rule again). So where both ends of a payment between two of your areas have a
    counter rule and their two targets an account mirror, the one you approve is mirrored to the other side and the other's
    proposal goes; further apart than COUNTER_DAYS, the proposal names the booking (a note). Kontor never changes or deletes:
    a counter booking whose payment is gone or no longer of its amount is a note -- one whose payment moved to another day is
    not (the day may be yours, changed when you approved it)."""
    seen = seen or Seen()
    alone, shared = shared is None, shared if shared is not None else {}
    used, paid = shared.setdefault("used", set()), shared.setdefault("paid", set())
    res = RuleResult()
    i = int(c.get("i") or 0)
    pv = {"kind": "counter", "i": i}
    named = (tr("s_regel_gegenbuchung_name") % c["name"]) if c.get("name") else ""          # your name for it, else its accounts'
    srcs: List[Account] = []
    missing: List[KeyError] = []
    for a in c.get("accounts") or counter_accounts(c):
        try:
            x = ledger.resolve(a)
        except KeyError as e:
            missing.append(e)
            continue
        if all(x.uuid != y.uuid for y in srcs):
            srcs.append(x)
    try:
        target = ledger.resolve(c["target"])
    except KeyError as e:
        missing.append(e)
        target = None
    rule = named or tr("s_regel_gegenbuchung") % (", ".join(x.name for x in srcs) if srcs else str(i + 1))
    for e in missing:                                  # an account gone from MoneyMoney: said; the rule's others still count
        res.warnings.append("%s: %s" % (rule, e))
    if not srcs or target is None:
        return res
    pv.update(account=srcs[0].uuid, accounts=[x.uuid for x in srcs], target=target.uuid)
    for x in [target] + srcs:
        if x.group:
            res.warnings.append(tr("s_s_s_ist_eine_gruppe") % (rule, x.name))
    if target.group:
        return res
    srcs = [x for x in srcs if not x.group]
    if any(x.uuid == target.uuid for x in srcs):
        res.warnings.append(tr("s_gb_selbst") % rule)
        return res
    if not ledger.writable(target.uuid, config):
        res.warnings.append(tr("s_gb_kein_offline") % (rule, target.name))
        return res
    if any((x.currency or "EUR").upper() != (target.currency or "EUR").upper() for x in srcs):       # Kontor does not convert
        res.warnings.append(tr("s_gb_waehrung") % rule)
        srcs = [x for x in srcs if (x.currency or "EUR").upper() == (target.currency or "EUR").upper()]
    if not srcs:
        return res
    src_of = {x.uuid: x for x in srcs}
    ibans = set(c.get("ibans") or [])
    want = c.get("direction") or "both"
    start = parse_start(c.get("from_date"))
    if start is None:                                  # no day (not written by the interface): since Kontor's first, else what is new
        start = _first_mark(ledger, [target.uuid], (COUNTER_TAG,))
    counts = lambda t: start == "all" or (t.booking_date >= start if isinstance(start, date) else seen.new_tx(t))
    cents = lambda t: int(round(t.amount * 100))
    # the payments: booked in MoneyMoney (their number is known), with one of the IBANs, in the direction -- a mark in the
    # sender's text does not make one Kontor's (own_marks: a payment never is)
    originals = sorted((t for x in srcs for t in ledger.transactions(x.uuid) if t.id > 0 and norm_iban(t.counter_iban) in ibans
                        and abs(t.amount) >= 0.005 and not own_marks(t)
                        and (want == "both" or (want == "in") == (t.amount > 0))), key=lambda t: (t.booking_date, t.id))
    by_id = {t.id: t for t in originals}
    in_target = ledger.transactions(target.uuid)
    known_from = getattr(ledger, "since", None)
    done: set = set()
    got: Dict[int, Tx] = {}                            # payment -> the booking that counts as its counter booking (listed)
    gone: List[Tx] = []
    for m in in_target:                                # by the mark
        for mk in marks_in(m.purpose):
            if not mk.startswith(COUNTER_TAG) or not mk[len(COUNTER_TAG):].isdigit():
                continue
            oid = int(mk[len(COUNTER_TAG):])
            o = by_id.get(oid)
            day = m.booking_date.strftime("%d.%m.%Y")
            if o is None:                              # gone from MoneyMoney (within what was read) -- another one is not this rule's
                if oid not in _all_ids(ledger) and not getattr(m, "planned", False) and not (known_from and m.booking_date < known_from):
                    gone.append(m)
                continue
            if oid in done:
                res.warnings.append(tr("s_gb_doppelt") % (target.name, day, shown_eur(m.amount)))
                continue
            done.add(oid); got[oid] = m
            if abs(m.amount + o.amount) >= 0.005:
                res.warnings.append(tr("s_gb_geaendert") % (target.name, day, shown_eur(m.amount), src_of[o.account_uuid].name,
                                                            o.booking_date.strftime("%d.%m.%Y"), shown_eur(o.amount)))
    # by hand or mirrored: the nearest booking of the opposite amount without a counter booking's mark (no value adjustment)
    free: Dict[int, List[Tx]] = {}
    for m in in_target:
        ms = marks_in(m.purpose)
        if m.id not in used and not any(x.startswith(COUNTER_TAG) or is_value_tag(x) for x in ms):
            free.setdefault(cents(m), []).append(m)
    todo = [t for t in originals if t.id not in done and (target.uuid, t.id) not in paid]
    gap = lambda m, t: abs((m.booking_date - t.booking_date).days)

    def pair(pool, days: int) -> set:
        """Which payments the bookings of pool cover: of all pairs of opposite amounts up to days apart the nearest first
        (then the older payment), each booking and each payment once -- every payment takes part, also one before "Buchen ab"
        or turned down, so that none takes the booking that is another's."""
        hit: set = set()
        by_mid = {m.id: m for m in pool}
        for _, _, tid, mid in sorted((gap(m, t), t.booking_date, t.id, m.id) for t in todo if t.id not in done
                                     for m in pool if cents(m) == -cents(t) and m.id not in used and gap(m, t) <= days):
            if tid not in hit and mid not in used:
                hit.add(tid); used.add(mid); got[tid] = by_mid[mid]
        return hit
    # a payment MoneyMoney replaced (a new number: entered again, booked anew): the counter booking of the old one still counts
    # for it, up to COUNTER_MOVED_DAYS away -- else Kontor would propose it again and the amount would be there twice
    again = pair(gone, COUNTER_MOVED_DAYS)
    done |= again
    shared.setdefault("gone", {}).update((m.id, (target.name, m)) for m in gone)
    if alone:
        res.warnings += counter_orphans(shared)
    # by hand or mirrored: a booking of the opposite amount without a counter booking's mark, the nearest pairs first
    hit = pair([m for ms in free.values() for m in ms], COUNTER_DAYS)
    covered = len(hit)
    # taken care of: what counts here, or has its booking -- not a payment before this rule's "Buchen ab", which another rule
    # (from an earlier day) may still ask for
    paid.update((target.uuid, t.id) for t in todo if counts(t) or t.id in done or t.id in hit)
    n_open = 0
    for t in todo:
        if t.id in done or t.id in hit:
            continue
        tag = COUNTER_TAG + str(t.id)
        if not counts(t) or _skipped(skip, target.uuid, tag):
            continue
        n_open += 1
        if auto:                                       # never booked on its own: it waits for you (planned without auto)
            continue
        # a booking of that amount further away, that no payment took: the same money with a long way between its two ends?
        far = min((m for m in free.get(-cents(t), ()) if m.id not in used and gap(m, t) <= COUNTER_NOTE_DAYS),
                  key=lambda m: (gap(m, t), m.id), default=None)
        text = TAG_RE.sub("", t.purpose or "").strip(" ·") or (t.name or "").strip() or "-"
        _emit(res, ledger, Proposal(rule, "counter", target.uuid, target.path, t.booking_date, round(-t.amount, 2),
                                    (t.name or "").strip() or (owner or {}).get(t.account_uuid) or src_of[t.account_uuid].name,
                                    _fill(DEFAULT_TEXTS["counter_text"], text=text, source=src_of[t.account_uuid].name, tag=tag),
                                    c.get("category") or "", tag, retro=not seen.new_tx(t),
                                    note=tr("s_gb_weiter_weg") % (target.name, far.booking_date.strftime("%d.%m.%Y"), shown_eur(far.amount)) if far else "",
                                    category_id=_held(c, "category_id")), edits)
    res.booked += list(got.values())                   # (as many as done + covered: each payment with its booking)
    pv.update(open=n_open, done=len(done) + covered,
              begin=start.isoformat() if isinstance(start, date) else start if start == "all" else None)
    res.preview.append(pv)
    return res


def counter_orphans(shared: dict) -> List[str]:
    """The counter bookings whose payment is gone from MoneyMoney and that no rule paired with another payment -- said once every
    counter rule had its turn: the payment may have come back as one of another rule's."""
    return [tr("s_gb_original_weg") % (name, m.booking_date.strftime("%d.%m.%Y"), shown_eur(m.amount))
            for i, (name, m) in shared.get("gone", {}).items() if i not in shared["used"]]


def plan_company(ledger: Ledger, cfg: dict, area: dict, today: date, roles: Optional[Dict[str, str]] = None,
                 config: Optional[dict] = None, skip: Optional[set] = None, edits: Optional[Dict[str, dict]] = None,
                 owner: Optional[Dict[str, str]] = None, seen: Optional[Seen] = None, auto: bool = False, circle: bool = False,
                 stakes: Optional[Dict[str, str]] = None) -> RuleResult:
    """One company (an area of the kind "Gesellschaft"): the participation account follows share x value of the company (its
    accounts without the partners' equity; or by the method chosen for it: valuation.py), from "Buchen ab" of the company on
    (retroactive_from). The account mirrors are planned before (plan_account_mirror), so what was mirrored into the company
    counts in its value. circle: it holds itself through other companies; stakes: participation account -> its company (both
    only for a chosen method and the steps shown)."""
    seen = seen or Seen()
    res = RuleResult()
    roles = roles or {}
    name = area["name"]
    inside = {a.uuid for a in area["leaves"]}
    payee = (cfg.get("counterparty") or "").strip() or name
    start = company_start(ledger, config, cfg, area, today)
    if cfg.get("participation"):
        rule = tr("s_regel_beteiligung") % name
        pv = {"kind": "participation", "area": area["id"]}
        try:
            target = ledger.resolve(cfg["participation"])
        except KeyError as e:
            res.warnings.append("%s: %s" % (rule, e))
            target = None
        anteil = area.get("share")
        if target is not None and anteil is None:
            res.warnings.append(tr("s_s_anteil_fehlt") % rule)
        elif target is not None and _target_ok(ledger, config, res, rule, target, inside):
            accs = [a for a in area["leaves"] if roles.get(a.uuid) not in VALUE_OFF]
            share = float(anteil)
            pct = ("%.4f" % (share * 100)).rstrip("0").rstrip(".").replace(".", ",")
            from valuation import Valued, method          # imported late (it imports rules)
            valued = Valued(ledger, area, cfg, roles, config, share, today, circle, stakes)
            series = valued if method(cfg) != "area" else ValueSeries(ledger, accs, config, share)
            res.values[str(area["id"])] = valued.derive(None)          # (before its own bookings: they are no part of it)
            begin = (series.change_days[0] if series.change_days else None) if start == "all" else start
            # a value that changed through a new transaction of the company (or a new booking planned now) is new on its day
            fresh_from = None if seen.max_id is None else min(
                (t.booking_date for a in accs for t in ledger.transactions(a.uuid) if seen.new_tx(t)), default=None)
            _keep_value(ledger, res, rule, target, series, cfg, today, payee,
                        lambda v, tag, want, d: _fill(DEFAULT_TEXTS["value_text"], share=pct, source=name + valued.label(d), value=fmt_eur(v), target=fmt_eur(want), tag=tag),
                        pv, skip, str(area["id"]), edits, seen, begin, fresh_from, auto)
            res.preview.append(pv)
    return res


# ---------------------------------------------------------------------------
# All rules of a configuration
# ---------------------------------------------------------------------------

def _unique(txs: Iterable[Tx]) -> List[Tx]:
    seen_ids: set = set()
    return [t for t in txs if not (id(t) in seen_ids or seen_ids.add(id(t)))]


def booked_items(ledger: Ledger, txs: Iterable[Tx], limit: int = 300) -> List[dict]:
    """What a rule counts as booked, for the page (newest first, at most limit): Kontor's bookings by their mark; hand: one
    without a mark of Kontor's (yours, counted for the rule); planned: one planned in this run, not yet in MoneyMoney (a
    mirror's proposal a counter booking counts as there)."""
    out = []
    for t in sorted(_unique(txs), key=lambda t: (t.booking_date, t.id > 0, t.id), reverse=True)[:limit]:
        acc = ledger.accounts.get(t.account_uuid)
        out.append({"date": t.booking_date.isoformat(), "account": acc.path if acc else "", "amount": round(t.amount, 2),
                    "purpose": TAG_RE.sub("", t.purpose or "").strip(" ·") or (t.name or "").strip(),
                    "hand": not has_mark((t.purpose or "") + " " + (t.comment or "")), "planned": bool(getattr(t, "planned", False))})
    return out


BOOKED_IDS = 5000          # the most booking numbers a rule sends for "Umsätze & Belege" (the newest; its filter goes in the address)


def booked_ids(txs: Iterable[Tx], limit: int = BOOKED_IDS) -> List[int]:
    """The numbers of what a rule counts as booked that is in MoneyMoney (newest first, at most limit): its filter under
    "Umsätze & Belege" -- one Kontor wrote and has not read back yet with the number Kontor gave it meanwhile (below 1, as the
    list there has it); not one planned in this run (not in MoneyMoney)."""
    out = [t.id for t in sorted(_unique(txs), key=lambda t: (t.booking_date, t.id), reverse=True) if not getattr(t, "planned", False)]
    return list(dict.fromkeys(out))[:limit]


def _review(r: RuleResult, cfg: dict) -> RuleResult:
    """A rule the assistant made or changed, not yet confirmed by the user (review): each of its bookings waits for approval."""
    if cfg.get("review"):
        for p in r.proposals:
            p.note = p.note or tr("s_regel_pruefen")
    return r


def plan_all(ledger: Ledger, config: dict, today: date, hold: Optional[set] = None, edits: Optional[Dict[str, dict]] = None,
             seen: Optional[Seen] = None, auto: bool = False) -> RuleResult:
    """All rules on the ledger (it receives the planned bookings). Not proposed: your "Don't book" (config not_book) and
    hold (left out of this run: what follows is planned without it). edits: your changes from the approval. seen: what is new
    since the last check. auto: what booking fully automatically books -- only what is new, everything after an older
    booking planned without it (in one pass)."""
    total = RuleResult()
    skip = not_booked_keys(config)
    hold = set(hold or ())

    def add(r: RuleResult) -> None:
        for pv in r.preview:                          # what the rule would book (shown in the interface on a click), at most 300
            pv.setdefault("items", [{"date": p.booking_date.isoformat(), "account": p.account_path, "amount": round(p.amount, 2),
                                     "purpose": p.purpose, "older": bool(p.retro)} for p in r.proposals[:300]])
            pv.setdefault("booked", len(_unique(r.booked)))          # ... and what it counts as booked: the newest 300
            pv.setdefault("booked_items", booked_items(ledger, r.booked))
            pv.setdefault("booked_ids", booked_ids(r.booked))          # ... those in MoneyMoney: for "Umsätze & Belege"
        total.proposals += r.proposals; total.info += r.info; total.preview += r.preview; total.waiting += r.waiting; total.waited += r.waited
        total.waits += r.waits
        total.values.update(r.values)
        total.warnings += [w for w in r.warnings if w not in total.warnings]          # a waiting company: named once
    # order: loans first (they change the values of the companies), then mirrors, counter bookings and participations
    for i, cfg in enumerate(config.get("loans", []) or []):
        if cfg.get("active", True):
            r = _review(plan_loan(ledger, cfg, today, config, skip, edits, seen, hold, auto), cfg)
            r.preview.append({"kind": "loans", "i": i, "bookings": len(r.proposals)})
            add(r)
    ms, cs = mirrors(config), counters(config)
    if config.get("companies") or ms or cs:
        from report import account_roles          # imported late (report/core import rules)
        from core import bereiche_for
        roles = account_roles(ledger, config)
        areas = {b["id"]: b for b in bereiche_for(ledger, config)}
        owner = {a.uuid: b["name"] for b in areas.values() for a in b["leaves"]}          # an account's area: the company or person
        companies = [c for c in config.get("companies") or [] if isinstance(c, dict)]
        for i, m in enumerate(ms):                    # mirrors first: what they bring into a company counts in its value
            add(_review(plan_account_mirror(ledger, m, i, today, config, skip | hold, edits, owner, seen, auto, areas), m))
        shared: dict = {}                             # then counter bookings: what a mirror brings into a target is one there
        for c in cs:
            add(_review(plan_counter(ledger, c, today, config, skip | hold, edits, owner, seen, auto, shared), c))
        total.warnings += [w for w in counter_orphans(shared) if w not in total.warnings]
        from valuation import chosen, order, stale_stakes, stakes_of
        ranks, circle = order(ledger, companies, areas)
        held = stakes_of(ledger, companies)
        if not chosen(config):                        # (with a method chosen: a company before the one that holds it, whose value it is part of)
            ranks = list(range(len(companies)))
        for n in ranks:
            cfg = companies[n]
            if not cfg.get("participation") or cfg.get(HELD_KEY):
                continue
            area = areas.get(str(cfg.get("area")))
            if area is None:
                w = tr("s_gesellschaft_s_bereich_fehlt") % cfg.get("area")
                if w not in total.warnings:
                    total.warnings.append(w)
                continue
            add(_review(plan_company(ledger, cfg, area, today, roles, config, skip | hold, edits, owner, seen, auto,
                                     n in circle, held), cfg))
        stale_stakes(total.values)
    return total
