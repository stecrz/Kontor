"""VAT on what was agreed (Soll-Versteuerung, § 13 Abs. 1 Nr. 1 a, § 16 Abs. 1 UStG) from the leases of an area: the sales of a
landlord who opted for VAT are the rent its leases say, month by month -- the payments are only matched to them. Pure data in
(tax.area_rows, the leases, the statements made), plain results out (vat.build_vat adds them to the return); nothing is entered
anywhere by itself.

What the law says, and how it is reckoned here -- each claim (a month's rent of a lease, the balance of a service charge statement)
has a figure "taxed by the end of month t"; what a month's return holds is how much it grew in that month. So a quarter, a year is
the sum of its months, and nothing is taxed twice or left out, whatever the order of rent, payment and correction:

* A month's rent is a part performance (Teilleistung): taxed with the month it is for, whenever due or paid (§ 13 Abs. 1 Nr. 1 a
  S. 1-3, UStAE 13.4). Paid in part or late: that changes nothing.
* Paid before that month: taxed in the month received, as far as received (S. 4, UStAE 13.5); the month itself then holds the rest.
* Interest and costs of a reminder paid with the rent (beside: leases.beside): damages, no consideration (UStAE 1.3) -- no part of it.
* Paid too much (more than is owed): consideration until it is paid back (UStAE 10.1 Abs. 3) -- taxed when received (it pays the
  next months in advance; no month left: "credit"), less again in the month it is paid back (§ 17 Abs. 2, UStAE 17.1).
* A debit returned: the money never came -- the month is owed again; its tax stays.
* A rent changed for months gone by (agreed later than it holds from: "agreed" of its stage): the difference in the month it was
  agreed (§ 17 Abs. 1 S. 1, 8) -- more: owed from then on; less than was paid: when it is paid back or kept.
* A service charge statement: the balance owed on top raises what was agreed, in the month of the statement (§ 17 Abs. 1 S. 1, 8);
  the advances not paid that it settles are owed no longer (they are in the balance). A credit lowers it when it is paid back or
  kept from a month's rent.
* Uncollectible (§ 17 Abs. 2 Nr. 1; only as you say so, tax.vat_lost): from that month on only what was received is taxed -- the
  rest is taken back there (Kz 81/86 and Kz 50); money received later is taxed when it comes (S. 2).
* A change from Ist to Soll (tax.vat[area].since): what was performed before stays taxed when it is received, what is performed
  after by the month (BFH 30.1.2003, V R 58/01) -- and the other way round.

A payment belongs to the lease one of whose payers it names (leases.payers_of, by_iban) and pays, in this order: the months its text
names, the oldest rent due by then, a statement's balance (first, where it says so), what was given up as uncollectible, then the
months to come -- of several leases of one payer first the one its text names, those its category speaks for, the one it pays to the cent
(as on the tab Mieter: leases.lease_named, _meant). What no lease explains
counts by its payment, as without leases -- unless it looks like the rent of a lease whose payers do not name it: then it is named
("fits") and not counted on top.

Amounts here are whole cents (int). Months are numbers (leases.month_key)."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Set, Tuple

import leases
import vat
from report import fold_text

AHEAD = 36                    # so many months from today a payment in advance can reach
FIRST_DAYS = 62               # a tenant's very first payment at most so many days before the lease begins: its rent
RETURN_DAYS = 60              # a payment of the same amount going back within so many days: the one that came in (a debit: eight weeks)
RETURN_FEE = 2000             # a returned debit may take the bank's fee with it (cents)
PROPOSE_DAYS = 90             # rent so long overdue (or of a lease that ended): proposed as uncollectible
RETURNED = ("ruecklast", "rueckbelast", "rueckgabe", "retour", "rueckbuch", "ruecklaeufer", "nicht eingeloest", "mangels deckung")
DEPOSIT = ("kaution", "mietsicherheit")
CHARGES = ("nebenkost", "betriebskost", "heizkost")                                      # (the words of a statement ...)
COSTS = CHARGES + ("umlage", "vorauszahl")                                               # (... of a category of costs a tenant pays into too)
MORE = ("nachzahl", "nachforder", "abrechn")                                             # (more to pay for a time before)
LESS = ("minder", "schaden", "kulanz", "nachlass")                                       # (less rent: money given back, not a payment)
RENT = re.compile(r"miete(?!r)|pacht")
GRACE_DAYS = 7                # rent due so many days after a payment: due with it (a standing order runs a little early)
KEPT_DAYS = 14                # rent not paid so long after it was due, while the tenant has a statement's credit: kept from it
SMALL = 100                   # less than that (cents) is not offered as uncollectible
_NO_NAME = {"herr", "frau", "und", "gmbh", "gbr", "ohg", "firma", "inh", "von", "der", "die", "das", "fuer"}


def cent(x: float) -> int:
    return int(round(float(x) * 100))


def net_of(x: int, percent: int) -> int:
    """The net amount in a gross one, to the cent (a half never occurs: 119 and 107 are odd)."""
    n = (200 * abs(x) + 100 + percent) // (2 * (100 + percent))
    return n if x >= 0 else -n


def rate_of(lease: dict) -> Optional[Tuple[str, str, int]]:
    """(rate, Kennzahl, percent) of a lease in the return -- None: a rate the return has no number for."""
    if lease["vat"] != "taxable":
        return "free", "48", 0
    return {19.0: ("19", "81", 19), 7.0: ("7", "86", 7)}.get(float(lease["vat_rate"]))


def month(d: date) -> int:
    return d.year * 12 + d.month - 1


def _month(v: Any) -> Optional[int]:
    try:
        return leases.month_key(str(v or "")[:7])
    except ValueError:
        return None


def leases_of(config: dict, area_id: str) -> List[dict]:
    """The leases of an area's properties: {"property", "lease" (their ids), "object", "tenant", "branch" (the category branch of its
    property), "terms" (leases.normalized -- None: it cannot be read), "transfer" (the first month its property's rent is the area's,
    as its register ("entered": by you) or its active calculation says -- None: not known), "sold"}."""
    from core import immo_active
    out = []
    ims = config.get("real_estate") if isinstance(config, dict) else None
    for im in ims if isinstance(ims, list) else []:
        if not isinstance(im, dict) or str(im.get("area") or "") != str(area_id) or not isinstance(im.get("leases"), list):
            continue
        dep = im.get("depreciation") if isinstance(im.get("depreciation"), dict) else {}
        calc = immo_active(im) if im.get("calcs") else None
        inputs = (calc or {}).get("inputs") if isinstance((calc or {}).get("inputs"), dict) else {}
        planned, entered = _month(inputs.get("transfer_date")), _month(dep.get("from"))
        if planned is not None and str(inputs["transfer_date"])[8:10] > "01":      # (in the middle of a month: that month's rent was the seller's)
            planned, entered = planned + 1, planned + 1 if entered == planned else entered
        for raw in im["leases"]:
            if not isinstance(raw, dict):
                continue
            try:
                terms: Optional[dict] = leases.normalized(raw)
            except (ValueError, TypeError):
                terms = None
            out.append({"property": str(im.get("id")), "lease": str(raw.get("id") or ""), "object": str(im.get("name") or ""),
                        "tenant": str(raw.get("tenant") or ""), "terms": terms, "branches": _branches(im),
                        "transfer": entered if entered is not None else planned, "entered": entered is not None, "sold": _month(dep.get("sold"))})
    return out


def key_of(item: dict) -> str:
    """How tax.vat_lost names a lease."""
    return "%s|%s" % (item["property"], item["lease"])


class Claim:
    """What a tenant owes: a month's rent, or the balance of a statement."""
    __slots__ = ("lease", "key", "kind", "m", "due", "gross", "net", "stages", "parts", "paid", "lost", "unknown", "soll", "percent", "nets", "rent", "agreed")

    def __init__(self, lease: int, key: str, kind: str, m: int, due: date, gross: int, net: int, percent: int, soll: bool, unknown: bool = False) -> None:
        self.lease, self.key, self.kind, self.m, self.due = lease, key, kind, m, due
        self.gross, self.net = gross, net                          # as agreed first (the net as agreed, not reckoned back from the gross)
        self.stages: List[Tuple[int, int]] = [(m, gross)]          # (month, what is owed from it on)
        self.parts: List[Tuple[int, int, Any, bool, bool]] = []    # (month, amount, the payment, counted by itself?, with a category?)
        self.paid = 0
        self.lost: Optional[int] = None                            # the month it was given up as uncollectible
        self.unknown, self.soll, self.percent = unknown, soll, percent
        self.nets, self.rent, self.agreed = {gross: net}, gross, set()      # (the net of each rent agreed; the rent that holds; the months it changed in)

    @property
    def owed(self) -> int:
        return self.stages[-1][1]

    @property
    def open(self) -> int:
        return self.owed - self.paid

    def value(self, x: int) -> Tuple[int, int]:
        """(gross, net) of the amount x of it."""
        return x, self.nets[x] if x in self.nets else net_of(x, self.percent)


class _Back:
    """A payment that went back as the one that came in (leases.pays)."""

    def __init__(self, t: Any) -> None:
        self.amount, self.counter_iban, self.name = -t.amount, getattr(t, "counter_iban", ""), getattr(t, "name", "")


def _text(t: Any) -> str:
    return "%s %s" % (t.purpose, t.booking_text)


def _returned(t: Any) -> bool:
    low = fold_text(_text(t))
    return any(w in low for w in RETURNED)


def _charges(text: str) -> bool:
    return any(w in text for w in CHARGES) or re.search(r"\bnk\b", text) is not None


def _words(s: str) -> Set[str]:
    return {w for w in re.findall(r"[a-z0-9]{3,}", fold_text(s)) if w not in _NO_NAME}


def _same_name(tenant: str, payer: str) -> bool:
    """Does a payer's name name the tenant (all words of the one in the other -- a single word only where it is the whole name)?"""
    a, b = _words(tenant), _words(payer)
    if not a or not b or not any(len(w) >= 4 for w in a & b):
        return False
    return a == b or (len(a) >= 2 and a <= b) or (len(b) >= 2 and b <= a)


class Book:
    """The leases of an area, their claims and the payments matched to them (reckon)."""

    def __init__(self, rows: list, items: List[dict], sett: dict, chosen: dict, marks: dict, statements: List[dict], lost: dict, today: date,
                 rental: str = "Vermietung", beside: Optional[Dict[str, float]] = None) -> None:
        self.sett, self.today, self.now, self.chosen, self.marks = sett, today, month(today), chosen or {}, marks or {}
        self.rental_top = fold_text(rental or "Vermietung")
        self.beside = beside or {}                     # payment -> the interest and costs of a reminder in it: not the leases'
        self.rows: Dict[int, List[dict]] = {}          # month -> what its return holds of the leases
        self.taken: Set[Any] = set()                   # the payments the leases explain: never counted by themselves
        self.by_day: Set[Any] = set()                  # those that count by themselves, but in the month paid whatever their text names
        self.loose: Set[Any] = set()                   # those without a category of which something is not in the return
        self.fits: List[dict] = []                     # those that look like a lease's rent, from a payer it does not name
        self.aside: List[dict] = []                    # what of a payment for the rent is a deposit, by its text
        self.sold: List[Tuple[int, int]] = []          # (lease, month): the month its property was sold, without a payment -- not counted
        self.of_tx: Dict[Any, int] = {}                # payment -> the lease it was matched to
        self.clash: Dict[int, Set[str]] = {}           # lease -> rates of its payments' categories other than its own
        self.items, self.unused = [], []
        for it in items:
            why = "error" if it["terms"] is None else "rate" if rate_of(it["terms"]) is None else "payer" if not it["terms"]["payers"] else ""
            if why:
                self.unused.append(dict(it, why=why))
            else:
                self.items.append(it)
        from tax import period_refs
        self._refs = leases.nameless([it["terms"] for it in self.items], lambda x: period_refs(_text(x), x.booking_date))
        self.claims: List[List[Claim]] = [[] for _ in self.items]          # the rent of each lease, by month
        self.extra: List[List[Claim]] = [[] for _ in self.items]           # the balances of its statements
        self.credit: List[int] = [0 for _ in self.items]
        self.credit_parts: List[List[Tuple[int, int, Any, bool]]] = [[] for _ in self.items]
        self.owing: List[Dict[str, dict]] = [{} for _ in self.items]       # credits of statements not yet paid back
        self._shown: Optional[List[Tuple[Dict[int, List[Claim]], List[Claim]]]] = None                     # (view: _to_show, per lease)
        self.refunds: List[Tuple[int, int, int, Any, str]] = []            # (month, lease, amount, the payment, kind)
        self.cut: Dict[int, Tuple[int, int]] = {}      # lease -> its months left out (from, up to): before its property's first booking
        self._first = [0 for _ in self.items]          # (the first month not yet paid in full: where to look on)
        self.brings: Dict[str, float] = {}
        for t, what, path in rows:
            if what == "cat":
                self.brings[path] = self.brings.get(path, 0.0) + t.amount
        self._choice: Dict[str, Tuple[str, str]] = {}
        self._said: Dict[Tuple[int, str], date] = {}   # (lease, a payment's text) -> when it said so last
        self._told: Dict[Any, Optional[int]] = {}      # a payment for several leases of one payer -> the one its text names (leases.lease_named)
        self._called: Set[int] = set()                 # ... the leases named that way by any
        self.pays_rent: Set[int] = set()               # the leases whose tenant pays into a category of letting
        if self.items:
            self._reckon(rows, statements, lost if isinstance(lost, dict) else {})

    # -- what a payment is -----------------------------------------------------------------------------------------------------
    def soll(self, m: int) -> bool:
        return vat.basis_in(self.sett, m) == "soll"

    def choice(self, path: str) -> Tuple[str, str]:
        if path not in self._choice:
            self._choice[path] = vat.choice_of(path, self.chosen, self.brings.get(path, 0.0) > 0)[:2]
        return self._choice[path]

    def rental(self, path: str) -> bool:
        """A category of letting (its group, a property's branch, or by its words)."""
        return fold_text(path).split(" / ")[0] == self.rental_top or "miet" in self._read(path) or any(_within(path, it) for it in self.items + self.unused)

    def _read(self, path: str) -> str:
        """What a category's name says (what you chose it is for before it: vat.rates), in small letters."""
        said = getattr(self.chosen, "said", None)
        return fold_text(said(path) if said else path)

    def _kind(self, t: Any, what: str, path: str, who: List[int]) -> str:
        """What a payment of a tenant is: "sale" (with a category or your choice), "bare" (no category), "" (none of the leases')."""
        mark = vat.mark_of(self.marks, t)
        if mark:
            return "sale" if mark == "out:" + rate_of(self.items[who[0]]["terms"])[0] else ""
        if what == "none":
            return "" if any(w in fold_text(_text(t)) for w in DEPOSIT) else "bare"
        side, rate = self.choice(path)
        letting = self.rental(path)
        if what != "cat" or rate not in ("19", "7", "free") and not (rate == "none" and letting and all(rate_of(self.items[i]["terms"])[0] == "free" for i in who)):
            return ""
        if t.amount < 0 and _returned(t):
            return "sale"
        if side == "in":                                               # (costs a tenant pays into, a rent category that brought less than nothing)
            low = self._read(path)
            return "sale" if t.amount > 0 and (any(w in low for w in COSTS) or "miet" in low.split(" / ")[-1]) else ""
        return "sale" if letting or not any(i in self.pays_rent for i in who) else ""      # (something else they pay for: by itself)

    # -- the claims ------------------------------------------------------------------------------------------------------------
    def _reckon(self, rows: list, statements: List[dict], lost: dict) -> None:
        real = [(t, what, path) for t, what, path in rows if what in ("cat", "none")]
        if not real:
            self.items = self.items[:0]
            return
        first = min(t.booking_date for t, _, _ in rows)                    # (before the first booking nothing is known: no return either)
        who_of: Dict[Tuple[str, str, bool], List[int]] = {}
        payer: Dict[Any, List[int]] = {}
        terms = [it["terms"] for it in self.items]
        payer_of = leases.payers_of(terms)
        early: List[Optional[date]] = [None for _ in self.items]           # a tenant's first payment
        for t, what, path in real:
            k = (getattr(t, "counter_iban", "") or "", t.name or "", t.amount > 0)
            if k not in who_of:
                came = t if t.amount > 0 else _Back(t)
                who_of[k] = leases.by_iban(terms, came, payer_of(came))
            if who_of[k]:
                payer[t.id] = who_of[k]
                for i in self._property_of(t, path, who_of[k]) if t.amount > 0 else ():
                    if early[i] is None or t.booking_date < early[i]:
                        early[i] = t.booking_date
                if t.amount > 0 and what == "cat" and self.rental(path):
                    self.pays_rent.update(who_of[k])
        self._told = {t.id: leases.lease_named(terms, tuple(payer[t.id]), t) for t, _, _ in real if t.amount > 0 and len(payer.get(t.id) or ()) > 1}
        self._called = {i for i in self._told.values() if i is not None}
        low = self._begin(real, first, early, lost)
        events: List[Tuple[date, int, str, Any]] = [(t.booking_date, self._turn(t), str(t.id), (t, what, path)) for t, what, path in real
                                                    if t.id in payer or t.amount < 0 and _returned(t) and not vat.mark_of(self.marks, t)]
        events += [(date(k // 12, k % 12 + 1, 1), -1, str(i), i) for i, it in enumerate(self.items) for k in sorted(self._later(it["terms"])) if k <= self.now]
        for s in statements or []:
            d = self._statement_day(s)
            if d is not None:
                events.append((d, 0, str(s.get("number") or ""), s))
        events.sort(key=lambda e: e[:3])
        came: List[dict] = []                                              # the payments matched so far, to find the one that went back
        for d, order, _, x in events:
            if order <= 0:
                (self._agree if order < 0 else self._statement)(x, d)
                continue
            t, what, path = x
            who = payer.get(t.id)
            if who is None:                                                # (a debit returned in the bank's name)
                self._back(t, "", [], came)
                continue
            kind = self._kind(t, what, path, who)
            if not kind:
                continue
            if t.amount > 0:
                self._pay(t, kind, path, who, low, came)
            else:
                self._back(t, kind, who, came)
        for who in sorted({tuple(x) for x in who_of.values() if x}):
            self._keep(list(who), self.today, [])
        self._sold()
        self._others(real, payer)
        self._write()

    def _property_of(self, t: Any, path: str, who: List[int]) -> List[int]:
        """A payer's leases in several properties: those of the property a payment is for -- by its category's branch, by the amount
        of their rent; nothing says so: all of them."""
        if len({self.items[i]["property"] for i in who}) < 2:
            return who
        here = [i for i in who if _within(path, self.items[i])] or who
        if len({self.items[i]["property"] for i in here}) < 2:
            return here
        rents = lambda i: [cent(r["gross"]) for m in (0, 1) for r in (leases.rent_in(self.items[i]["terms"], leases.month_of(month(t.booking_date) + m)),) if r]
        return [i for i in here if cent(t.amount) in rents(i)] or here

    def _begin(self, real: list, first: date, early: List[Optional[date]], lost: dict) -> List[date]:
        """Each lease's months of rent -- from its beginning, but not before the area's first booking, nor before its property came to
        the area (its transfer; not known: its first booking, where that lies long after the lease began: bought with the tenant in
        it). Returns the day from which on a payment without a month in its text can be its rent."""
        import functools
        hol = functools.lru_cache(maxsize=None)(vat.holidays)
        due_of: Dict[tuple, date] = {}
        low = []
        k0 = month(first)
        of_path: Dict[str, date] = {}                                      # category -> the day of its first booking
        for t, what, path in real:
            if what == "cat" and (path not in of_path or t.booking_date < of_path[path]):
                of_path[path] = t.booking_date
        seen: Dict[str, Optional[int]] = {}                                # property -> the month of its first booking
        for it in self.items:
            pid = it["property"]
            if pid not in seen:
                days = [d for d, x in zip(early, self.items) if d is not None and x["property"] == pid] \
                    + [d for path, d in of_path.items() if _within(path, it)]
                seen[pid] = month(min(days)) if days else None
        for i, it in enumerate(self.items):
            lz = it["terms"]
            rate, kz, percent = rate_of(lz)
            begun = leases.month_key(lz["start"])
            start = max(begun, k0)
            tr = it["transfer"]
            if tr is not None and tr > start and (it["entered"] or not (early[i] is not None and month(early[i]) < tr - 1)):
                start = tr
            elif tr is None and seen[it["property"]] is not None and start < seen[it["property"]] - 3:
                start = seen[it["property"]]
                self.cut[i] = (max(begun, k0), start)
            end = min([self.now + AHEAD] + ([leases.month_key(lz["end"])] if lz["end"] else []) + ([it["sold"]] if it["sold"] is not None else []))
            given_up = lost.get(key_of(it)) if isinstance(lost.get(key_of(it)), dict) else {}
            rents: Dict[str, Tuple[int, int]] = {}
            for k in range(start, end + 1):
                m = leases.month_of(k)
                frm = self._stage(lz, k, k)
                if frm not in rents:
                    rents[frm] = self._rent(lz, frm)
                gross, net = rents[frm]
                dk = (lz["due_day"], lz["due_workday"], lz["in_advance"], k)
                if dk not in due_of:
                    due_of[dk] = leases.due_date(lz, m, hol)
                c = Claim(i, m, "rent", k, due_of[dk], gross, net, percent, self.soll(k), due_of[dk] < first)
                w = _month(given_up.get(m))
                c.lost = max(w, k) if w is not None else None
                self.claims[i].append(c)
            begin = date(start // 12, start % 12 + 1, 1)
            if early[i] is not None and start == begun and begin - timedelta(days=FIRST_DAYS) <= early[i] <= begin:
                low.append(early[i])
            else:
                low.append(begin - timedelta(days=7))
        self._lost = lost
        return low

    @staticmethod
    def _later(lz: dict) -> Set[int]:
        """The months in which a change of the rent was agreed that holds from an earlier one."""
        return {leases.month_key(r["agreed"]) for r in lz["rents"] if r.get("agreed") and r["agreed"] > r["from"]}

    @staticmethod
    def _stage(lz: dict, k: int, known: int) -> str:
        """The rent stage of month k as agreed by the end of month known (its "from")."""
        m, t = leases.month_of(k), leases.month_of(known)
        got = [r["from"] for r in lz["rents"] if r["from"] <= m and (r is lz["rents"][0] or not r.get("agreed") or r["agreed"] <= max(t, r["from"]))]
        return got[-1]

    @staticmethod
    def _rent(lz: dict, frm: str) -> Tuple[int, int]:
        r = leases.rent_in(lz, max(frm, lz["start"]))
        return cent(r["gross"]), cent(r["total_net"])

    def _agree(self, i: int, day: date) -> None:
        """A change of the rent agreed now for months gone by: they owe the new rent from this month on (§ 17 Abs. 1 S. 1, 8 UStG: the
        difference is this month's, no month before is corrected). Less than was paid for them: a credit, like a statement's."""
        lz, k, over = self.items[i]["terms"], month(day), 0
        for c in self.claims[i]:
            if c.m >= k:
                break
            gross, net = self._rent(lz, self._stage(lz, c.m, k))
            if gross == c.rent:
                continue
            want = c.owed + gross - c.rent
            c.rent = gross
            c.nets[gross] = net
            c.agreed.add(k)
            c.stages.append((k, max(want, c.paid)))
            over += max(0, c.paid - want)
            self._first[i] = 0
        if over:
            self.owing[i]["a%d" % k] = {"k": k, "day": day, "left": over}

    def _statement_day(self, s: dict) -> Optional[date]:
        try:
            return date.fromisoformat(str(s.get("date") or "")[:10])
        except ValueError:
            return None

    def _statement(self, s: dict, day: date) -> None:
        """A service charge statement made: its balance owed from its month on (a second one for the same period: instead of the
        first), the advances of the period not paid -- it reckoned without them -- owed no longer; a credit: paid back or kept."""
        i = next((n for n, it in enumerate(self.items) if it["property"] == str(s.get("property")) and it["lease"] == str(s.get("lease"))), None)
        a = _month(s.get("period"))
        bal, prepaid = s.get("balance"), s.get("prepaid")
        if i is None or a is None or not all(isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) < 1e12 for x in (bal, prepaid)):
            return
        it, k = self.items[i], month(day)
        percent = rate_of(it["terms"])[2]
        key = "s" + leases.month_of(a)
        mine = [c for c in self.claims[i] if a <= c.m <= a + 11]
        if not mine or k > self.now or k < self.claims[i][0].m:
            return                                                     # (none of its months reckoned here: nothing to settle)
        old = next((c for c in self.extra[i] if c.key == key), None)
        bal = cent(bal)
        if old is None and key not in self.owing[i]:                   # the advances not paid (the first statement settles them)
            adv = {c.m: self._advance(it["terms"], c.m, percent) for c in mine}
            left = max(0, sum(adv.values()) - cent(prepaid))
            for c in reversed(mine):
                x = min(left, max(0, adv[c.m] - c.paid), c.open) if not c.unknown else 0
                if x > 0:
                    c.stages.append((max(k, c.m), c.owed - x))
                    left -= x
        self.owing[i][key] = {"k": k, "day": day, "left": max(0, -bal)}
        if old is not None:
            old.stages.append((k, max(0, bal)))
        elif bal > 0:
            c = Claim(i, key, "statement", k, day + timedelta(days=30), bal, net_of(bal, percent), percent, self.soll(mine[-1].m))
            given_up = self._lost.get(key_of(it)) if isinstance(self._lost.get(key_of(it)), dict) else {}
            w = _month(given_up.get(key))
            c.lost = max(w, k) if w is not None else None
            self.extra[i].append(c)

    @staticmethod
    def _advance(lz: dict, k: int, percent: int) -> int:
        r = leases.rent_in(lz, leases.month_of(k))
        n = cent(r["utilities"]) + cent(r["heating"]) if r else 0
        return n + (2 * n * percent + 100) // 200                      # (the VAT to the cent, half a cent up: service_charges)

    # -- the payments ----------------------------------------------------------------------------------------------------------
    def _named(self, t: Any) -> List[int]:
        return list(dict.fromkeys(leases.month_key(m) for m in leases.months_named(t, self._refs)))

    def _at(self, i: int, k: int) -> Optional[Claim]:
        cs = self.claims[i]
        return cs[k - cs[0].m] if cs and 0 <= k - cs[0].m < len(cs) else None

    def _pay(self, t: Any, kind: str, path: str, whose: List[int], low: List[date], came: List[dict]) -> None:
        """A payment that came in: to the months it names, else to what it can be for (the order at the top of this file)."""
        text, day, k = fold_text(_text(t)), t.booking_date, month(t.booking_date)
        charges, more, rent = _charges(text), any(w in text for w in MORE), bool(RENT.search(text))
        named, was = self._named(t), self._said.get((whose[0], text))
        self._said[whose[0], text] = day
        always = was is not None and 10 <= (day - was).days <= 100      # (a standing order that says "Miete Januar" every month)
        if always and named and min(named) > k:
            named = []
        whose = [i for i in whose if self.claims[i]]
        inside = {c.lease for m in named for i in whose for c in (self._at(i, m),) if c is not None}
        who = [i for i in whose if day >= low[i] or i in inside]
        if not who:
            return
        self._keep(who, day, named)
        whole = left = cent(t.amount) - (0 if vat.mark_of(self.marks, t) else cent(self.beside.get(str(t.id), 0.0)))
        parts: List[Tuple[Claim, int]] = []
        told = self._told.get(t.id) if self._told.get(t.id) in who else None                  # (the lease its text names, before what its category says)
        first = [told] if told is not None else self._likely(whose, path)
        by_itself = lambda: (self.by_day.add(t.id), came.append({"tx": t, "amount": cent(t.amount), "who": who, "parts": [], "credit": 0, "lease": who[0],
                                                                 "alone": True, "kind": kind, "back": False, "n": len(came)}))
        meant: Optional[int] = None
        order = lambda c: (c.lease not in first, meant is not None and c.lease != meant, max(c.m, k), c.due, c.lease)          # (month by month, whichever lease is due first)

        def fill(cs: List[Claim]) -> None:
            nonlocal left
            for c in cs:
                if left <= 0:
                    return
                x = min(left, c.open)
                if x > 0:
                    c.paid += x
                    left -= x
                    parts.append((c, x))
        near = [c for i in who for c in self._due(i, day)]
        gone = lambda c: c.lost is not None and c.lost <= k
        now = [c for c in near if c.due <= day + timedelta(days=GRACE_DAYS) and not gone(c)]
        owed = sorted((c for i in who for c in self.extra[i] if c.open > 0 and c.m <= k), key=lambda c: (c.open != left, c.due))
        exact = bool(owed) and owed[0].open == left
        if named and not inside and all(m < self.claims[i][0].m for m in named for i in who):      # a time before the lease (or before it was reckoned):
            if not always and not (owed and (charges or more)) and not now and k - max(named) <= 3 and not any(c.open == left and (c.due - day).days <= 2 * GRACE_DAYS for c in near):
                return                                                 # by itself -- unless rent is due, or it says so every time ("Vertrag 11/2025")
            named = []
        hit = sorted((c for m in named for i in who for c in (self._at(i, m),) if c is not None and c.open > 0), key=lambda c: (named.index(c.m), c.lease))
        beside = [c for c in hit if c.lease not in first]              # (that month of a lease its category does not speak for: after the rent of its own)
        hit = [c for c in hit if c.lease in first]
        if len(who) > 1:
            this = [c for i in who for c in self.claims[i][self._first[i]:]            # (up to this month's, however late they are due -- the last one's may be due after next month --, and in advance)
                    if c.m <= max(k, self.now) and c.open > 0 and c not in near and not c.unknown]
            can = [c for c in hit or sorted((c for c in near + this if not gone(c)), key=lambda c: (max(c.m, k), c.due, c.lease)) if c.lease in first]
            meant = told if told is not None else self._meant(left, can, bool(hit), k)
            hit.sort(key=lambda c: order(c)[:2])
        deposit = any(w in text for w in DEPOSIT)
        if deposit and not rent and not hit and not beside:
            return                                                     # (no rent: as its category says)
        if charges and more and not rent and not owed and not any(c.owed == left and c.m <= k for i in who for c in self.extra[i]):
            by_itself()                                                # (a statement Kontor does not know: when it is paid)
            return
        rest = 0
        if more and not charges and not rent and not owed:             # "Nachzahlung": the rent still open, what is left counts when it is paid
            behind = [c for c in near if not gone(c) and (c.m < k or c.paid > 0 or c.open == left)]
            if not hit and not beside and not behind:
                by_itself()
                return
            fill(hit)
            fill(sorted((c for c in behind if c.lease in first), key=order) + beside)
            fill(sorted(behind, key=order))
            left, rest = 0, left
        elif more and not rent and not (not exact and any(c.open == left for c in now + hit + beside)) \
                or exact and (charges or not hit and not beside and not any(c.open == left for c in near)):
            fill(owed)
        fill(hit)
        mine, others = [c for c in now if c.lease in first], [c for c in now if c.lease not in first]
        soon = sorted((c for c in near if c not in now and not gone(c)), key=order)
        if meant is not None:
            fill(sorted((c for c in near + this if c.lease == meant and not gone(c)), key=order))         # (all of that lease's, before another one's)
        if len(who) > 1 and any(c.m > k for c in mine + soon):         # (of several leases: what has begun before a month to come, as on the tab Mieter)
            fill(sorted((c for c in near + this if c.m <= k and c.lease in first and not gone(c)), key=order))
        fill(sorted(mine, key=order))
        if deposit:
            left, rest = 0, 0                                          # (the rest is the deposit: no consideration -- named)
            if sum(x for _, x in parts) < whole:
                self.aside.append({"id": t.id, "k": k, "date": day.isoformat(), "name": t.name, "amount": (whole - sum(x for _, x in parts)) / 100})
        if len(who) > 1 and soon:                                      # (month by month over its leases: before one's month after next, the other's next one, however late that is due)
            last = max(c.m for c in soon)
            soon = sorted((c for i in who for c in self.claims[i] if c in soon or k < c.m <= last and c.open > 0 and not c.unknown and not gone(c)), key=order)
        fill([c for c in soon if c.lease in first and c.open == left and (len(who) == 1 or not parts and c.m <= max(k, min((x.m for x in soon if x.open > 0), default=k)))][:1])
        fill(beside)
        fill([c for c in others if c.open == left][:1])
        fill([c for c in owed if not gone(c)])
        fill(sorted(others, key=order))
        fill(soon)
        fill(sorted((c for c in near if gone(c)), key=order) + [c for c in owed if gone(c)])
        for group in (who, [i for i in whose if i not in who]):        # in advance: its own months to come, then those of a lease that follows
            if left > 0:
                fill(sorted((c for i in group for c in self.claims[i][self._first[i]:] if c.open > 0 and not c.unknown), key=lambda c: (max(c.m, k), c.due, c.lease)))
        left += rest
        if kind == "bare":                                             # (no category: it pays what is owed; whatever else it is, is not known)
            if left > 0 or any(c.m > k or not c.soll for c, _ in parts):
                self.loose.add(t.id)
            left = 0
        elif not parts and not self.soll(k):
            return
        if not parts and left <= 0:
            return
        # all of it for months under Ist: it counts by itself, when it was paid
        alone = any(not c.soll for c, _ in parts) and not any(c.soll for c, _ in parts)
        i = parts[0][0].lease if parts else who[0]
        for c, x in parts:
            c.parts.append((k, x, t, alone, kind == "sale"))
        if left > 0:
            self.credit[i] += left
            self.credit_parts[i].append((k, left, t, alone))
        self.of_tx[t.id] = i
        (self.by_day if alone else self.taken).add(t.id)
        if kind == "sale" and path and not alone:
            rate = self.choice(path)[1]
            if rate not in (rate_of(self.items[i]["terms"])[0], "none") and not vat.mark_of(self.marks, t):
                self.clash.setdefault(i, set()).add(rate)
        came.append({"tx": t, "amount": cent(t.amount), "who": who, "parts": parts, "credit": left, "lease": i, "alone": alone, "kind": kind, "back": False, "n": len(came)})

    def _turn(self, t: Any) -> int:
        """The order of one day's payments: those naming a month, the others, what is paid on top ("Rest", "Nachzahlung"), what went back."""
        if t.amount < 0:
            return 4
        text = fold_text(_text(t))
        return 3 if any(w in text for w in MORE + ("rest",)) else 1 if self._named(t) else 2

    def _meant(self, amount: int, open_: List[Claim], named: bool, k: int) -> Optional[int]:
        """Which of its payer's leases a payment whose text names none is for: the one it pays to the cent, as on the tab Mieter (leases._whose): named: the months its text names."""
        who = {c.lease for c in open_}
        if len(who) < 2:
            return None
        owed, full = {(c.lease, c.key): c.open / 100 for c in open_}, {(c.lease, c.key): c.owed / 100 for c in open_}
        return leases._whose(amount / 100, list(owed) if named else [], list(owed), leases.month_of(k), lambda i, m: owed[i, m], lambda i, m: full[i, m], sorted(who - self._called) if self._called & who else (), leases.month_of(self.now))

    def _likely(self, who: List[int], path: str) -> List[int]:
        """Of the leases a payment can be for those its category speaks for: under their property's branch, at their rate."""
        if len(who) < 2 or not path:
            return who
        here = [i for i in who if _within(path, self.items[i])] or who
        rate = self.choice(path)[1]
        return [i for i in here if rate_of(self.items[i]["terms"])[0] == rate] or here

    def _keep(self, who: List[int], day: date, named: List[int]) -> None:
        """A statement's credit kept from the rent (of any lease of that payer): a month since then paid short by no more than what is
        left of it (or, long due, not paid at all) is paid by the credit, which lowers what was agreed there -- settled before the next
        payment is matched, so that no later one changes that month. named: the months the payment at hand is for."""
        for i, o in [(i, o) for i in who for o in self.owing[i].values() if o["left"] > 0]:
            for c in sorted((c for j in who for c in self._due(j, day)), key=lambda c: (c.due, c.lease)):
                if c.due >= day or o["left"] <= 0:
                    break
                if c.m < o["k"] or c.open <= 0 or c.unknown or c.lost is not None or c.m in named:
                    continue
                if c.open == o["left"] or c.open < o["left"] and (c.paid > 0 or (day - c.due).days > KEPT_DAYS):
                    x = c.open
                    o["left"] -= x
                    c.paid += x
                    c.parts.append((c.m, x, None, False, True))
                    self.refunds.append((c.m, i, -x, None, "offset"))

    def _due(self, i: int, day: date) -> List[Claim]:
        """The rent of a lease not yet paid that is due by a month after day, the oldest first."""
        cs, n, k = self.claims[i], self._first[i], month(day)
        while n < len(cs) and (cs[n].open <= 0 or cs[n].unknown and cs[n].m < k):
            n += 1
        self._first[i] = n
        out, last = [], day + timedelta(days=31)
        for c in cs[n:]:
            if c.due > last:
                break
            if c.open > 0 and (not c.unknown or c.m == k and day.day < 22):      # (due before the first booking: that month's rent all the same)
                out.append(c)
        return out

    def _back(self, t: Any, kind: str, who: List[int], came: List[dict]) -> bool:
        """Money that went back to the tenant: a debit returned (the payment undone), else a refund -- a statement's credit, what was
        paid too much or in advance (the last month first), then of the rent itself. who empty: from nobody known -- only a debit
        returned, found by its amount. Whether it was the leases'."""
        k, r, text = month(t.booking_date), -cent(t.amount), fold_text(_text(t))
        words, named = _returned(t), self._named(t)
        statement, less = _charges(text) or "abrechn" in text, any(w in text for w in LESS)
        plain = statement or less or "guthaben" in text or "erstatt" in text      # (it says that it is money given back, not a payment returned)
        days = lambda p: (t.booking_date - p["tx"].booking_date).days
        fee = lambda p: 2 if (r - p["amount"]) % 100 == 0 else 1 if (r - p["amount"]) % 50 == 0 else 0      # (of two it can be: a bank's fee is a round one)
        best = lambda ps: max(ps, key=lambda p: (any(c.m in named for c, _ in p["parts"]), bool(_words(self.items[p["lease"]]["tenant"]) & _words(text)), fee(p), p["n"]), default=None)
        mine = []
        for p in reversed(came):
            if days(p) > 400:
                break
            if not p["back"] and (words if not who else any(i in who for i in p["who"])):
                mine.append(p)
        if plain and not words:                                        # only what was paid beyond that month can have been paid twice
            mine = [] if less or statement else [p for p in mine if p["credit"] > 0 or not p["parts"] or any(c.m > k for c, _ in p["parts"])]
        same = lambda ps: best([p for p in ps if p["amount"] == r and days(p) <= (400 if words and who else RETURN_DAYS)]) \
            or best([p for p in ps if words and 0 < r - p["amount"] <= RETURN_FEE and days(p) <= RETURN_DAYS])
        # (first the payment of the month its text names, of the tenant it names: with the bank's fee it may be just what another month's or lease's was)
        told = [p for p in mine if any(c.m in named for c, _ in p["parts"])]
        p = same([p for p in told if _words(self.items[p["lease"]]["tenant"]) & _words(text)]) or same(told) or same(mine)
        if p is not None:
            p["back"] = True
            for c, x in p["parts"]:
                x = min(x, c.paid)                                     # (some of it may have been paid back already)
                c.paid -= x
                c.parts.append((k, -x, t, p["alone"], p["kind"] == "sale"))
                self._first[c.lease] = 0
            x = min(p["credit"], self.credit[p["lease"]])
            if x > 0:
                self.credit[p["lease"]] -= x
                self.credit_parts[p["lease"]].append((k, -x, t, p["alone"]))
            self.of_tx[t.id] = p["lease"]
            (self.by_day if p["alone"] else self.taken).add(t.id)
            return True
        if kind == "bare" or not who:
            return False
        left, i = r, who[0]
        took = False

        def owing() -> None:                                           # the credit of a statement paid back
            nonlocal left
            for j in who:
                for o in self.owing[j].values():
                    x = min(left, o["left"]) if o["k"] <= k else 0
                    if x > 0:
                        o["left"] -= x
                        self.refunds.append((k, j, -x, t, "credit_paid"))
                        left -= x
        if statement or "guthaben" in text:
            owing()
        for j in who if not statement and not less else ():
            x = min(left, self.credit[j])
            if x > 0:
                self.credit[j] -= x
                self.credit_parts[j].append((k, -x, t, False))
                left -= x; took = True
        for c in sorted((c for j in who for c in self.claims[j] if c.m > k and c.paid > 0 and ("guthaben" not in text or c.open > 0)), key=lambda c: -c.m) \
                if not statement and not less else ():
            x = min(left, c.paid)
            if x > 0:
                c.paid -= x
                c.parts.append((k, -x, t, False, True))
                self._first[c.lease] = 0
                left -= x; took = True
        if not took and left == r and not self.soll(k):
            self.by_day.add(t.id)
            return True
        owing()
        if left > 0:
            self.refunds.append((k, i, -left, t, "refund"))
        self.of_tx[t.id] = i
        self.taken.add(t.id)
        return True

    def _sold(self) -> None:
        """The month its property was sold: the buyer's rent where nothing came for it, from a tenant who had paid the month before."""
        for i, it in enumerate(self.items):
            c, before = ([None, None] + self.claims[i])[:-3:-1]
            if c is not None and before is not None and c.m == it["sold"] and c.m <= self.now and c.lost is None and not c.parts and c.soll and before.open <= 0:
                self.claims[i].pop()
                self.sold.append((i, c.m))

    def _others(self, real: list, payer: Dict[Any, List[int]]) -> None:
        """Payments of nobody the leases name that look like the rent of one all the same: by the tenant's name, or by the amount of a
        month not paid. Counted on top they would be taxed twice -- they are named instead."""
        used: Set[int] = set()
        for t, what, path in sorted(real, key=lambda r: (r[0].booking_date, str(r[0].id))):
            if what != "cat" or t.id in payer or t.amount <= 0 or vat.mark_of(self.marks, t) or not self.soll(month(t.booking_date)):
                continue
            side, rate = self.choice(path)
            if side != "out" or rate not in ("19", "7", "free") or not self.rental(path):
                continue
            k, amount, named = month(t.booking_date), cent(t.amount), set(self._named(t))
            for i, it in enumerate(self.items):
                if any(_within(path, o) for o in self.items + self.unused if o["property"] != it["property"]) and not _within(path, it):
                    continue                                           # (another property's rent)
                near = [c for c in self.claims[i] if c.soll and not c.unknown and (c.m in named if named else k - 1 <= c.m <= k + (t.booking_date.day > 23))]
                same = next((c for c in near if id(c) not in used and c.paid == 0 and c.owed == amount and c.m <= self.now), None)
                if same is None and not (near and _same_name(it["tenant"], t.name)):
                    continue
                if same is not None:
                    used.add(id(same))
                self.taken.add(t.id)
                self.fits.append({"id": t.id, "k": k, "date": t.booking_date.isoformat(), "name": t.name, "amount": round(t.amount, 2),
                                  "property": it["property"], "lease": it["lease"], "tenant": it["tenant"]})
                break

    # -- what each month's return holds ----------------------------------------------------------------------------------------
    def _add(self, k: int, i: int, by: str, gross: int, net: int, tx: Any = None, key: str = "", also: str = "") -> None:
        if not gross and not net or k > self.now:
            return
        it = self.items[i]
        rate, kz, _ = rate_of(it["terms"])
        day = tx.booking_date.isoformat() if tx is not None else leases.month_of(k) + "-01"
        row = {"id": tx.id if tx is not None else None, "date": day, "day": day, "by": by, "name": it["tenant"], "path": "", "object": it["object"],
               "amount": gross / 100, "rate": rate, "mark": "", "kz": kz, "net": net / 100, "vat": (gross - net) / 100,
               "property": it["property"], "lease": it["lease"], "month": key}
        if also and kz != "48":
            row["also"] = also
        self.rows.setdefault(k, []).append(row)

    def _write(self) -> None:
        for i in range(len(self.items)):
            for c in self.claims[i] + self.extra[i]:
                if c.parts or c.m <= self.now:
                    self._claim(i, c)
            percent, had = rate_of(self.items[i]["terms"])[2], 0
            for k, x, t, alone in self.credit_parts[i]:
                was, had = net_of(had, percent), had + x
                if not alone:
                    self._add(k, i, "credit" if x > 0 else "back", x, net_of(had, percent) - was, t)
        for k, i, x, t, by in self.refunds:
            self._add(k, i, by, x, net_of(x, rate_of(self.items[i]["terms"])[2]), t)

    def _claim(self, i: int, c: Claim) -> None:
        """How much of a claim is taxed by the end of each month -- what it grew by goes into that month."""
        had, got, booked = (0, 0), 0, 0                                # (taxed so far; received; received as far as it counts before the month itself)
        steps = {k for k, _ in c.stages} | {p[0] for p in c.parts} | ({c.lost} if c.lost is not None else set())
        for k in sorted(steps):
            now = [p for p in c.parts if p[0] == k]
            begun = c.soll and k >= c.m and c.m <= self.now
            if begun and not (c.lost is not None and k > c.lost):
                got += sum(p[1] for p in now)
                owed = [g for m, g in c.stages if m <= k][-1]
                v = c.value(max(owed, got))
                by = c.kind if k == c.m or c.kind == "statement" else "agreed" if k in c.agreed else "settled"
                self._add(k, i, by, v[0] - had[0], v[1] - had[1], None, c.key)
                had = v
                if c.lost == k:
                    v = c.value(got)
                    self._add(k, i, "lost", v[0] - had[0], v[1] - had[1], None, c.key, "50")
                    had = v
                continue
            for _, x, t, alone, cat in now:                            # in advance, under Ist, or after it was given up: as it is received
                got += x
                if not begun and not cat:
                    continue                                           # (without a category: not before the month itself)
                booked += x
                v = c.value(got if begun else booked)
                if not alone:
                    self._add(k, i, "back" if x < 0 else "late" if begun else "ahead" if c.soll else "paid", v[0] - had[0], v[1] - had[1], t, c.key)
                had = v

    # -- for the page ----------------------------------------------------------------------------------------------------------
    def lease_of(self, tx_id: Any) -> Optional[dict]:
        """The lease a payment was matched to, whose rent counts instead of it -- or that it looks like the rent of ("fits")."""
        if tx_id not in self.taken:
            return None
        f = next((f for f in self.fits if f["id"] == tx_id), None)
        if f is None and tx_id not in self.of_tx:
            return None
        it = f or self.items[self.of_tx[tx_id]]
        return {"property": it["property"], "lease": it["lease"], "tenant": it["tenant"], "fits": f is not None}

    @staticmethod
    def _to_show(claims: List[Claim]) -> Tuple[Dict[int, List[Claim]], List[Claim]]:
        """Of a lease's claims taxed by what was agreed: those of each month -- and those not paid, or given up (view looks at these
        for every period of a year; once reckoned, none changes)."""
        of_month: Dict[int, List[Claim]] = {}
        for c in claims:
            if c.soll:
                of_month.setdefault(c.m, []).append(c)
        return of_month, [c for c in claims if c.soll and (c.lost is not None or c.open >= SMALL and not c.unknown)]

    def view(self, a: int, b: int, last: date, filed: bool) -> dict:
        """A period (its months a to b, its last day) as the page shows it: "tenants" -- per lease what was agreed for its months, what
        was paid for them so far and the difference; "owed" -- the claims up to it still open and overdue, each to be given up as
        uncollectible with a click (none once it is filed); "lost" -- those given up in it; "fits", "aside", "sold", "unused", "clash",
        "cut" -- what to look at."""
        tenants, owed, lost = [], [], []
        end = min(last, self.today)
        if self._shown is None:
            self._shown = [self._to_show(self.claims[i] + self.extra[i]) for i in range(len(self.items))]
        for i, it in enumerate(self.items):
            of_month, left = self._shown[i]
            mine = [c for m in range(a, min(b, self.now) + 1) for c in of_month.get(m, ())]
            base = {"property": it["property"], "lease": it["lease"], "tenant": it["tenant"], "object": it["object"]}
            if mine:
                tenants.append(dict(base, due=sum(c.owed for c in mine) / 100, paid=sum(c.paid for c in mine) / 100,
                                    diff=sum(c.open for c in mine) / 100, lost=sum(c.open for c in mine if c.lost is not None and c.lost <= self.now) / 100,
                                    unknown=sum(c.open for c in mine if c.unknown) / 100))
            for c in left:
                if c.m > b or c.m > self.now:
                    continue
                one = dict(base, key=c.key, kind=c.kind, open=c.open / 100, due=c.due.isoformat())
                if c.lost is not None and a <= c.lost <= b:
                    lost.append(one)
                elif c.lost is None and not filed and c.due < end and month(end) >= a:
                    gone = bool(it["terms"]["end"]) and leases.month_key(it["terms"]["end"]) < month(end)
                    owed.append(dict(one, at=leases.month_of(max(c.m, month(end))), proposed=gone or (end - c.due).days >= PROPOSE_DAYS))
        seen = {(x["property"], x["lease"]) for x in tenants}
        runs = lambda it: it["terms"] is None or leases.month_key(it["terms"]["start"]) <= b and (not it["terms"]["end"] or leases.month_key(it["terms"]["end"]) >= a)
        return {"tenants": tenants, "owed": sorted(owed, key=lambda x: (not x["proposed"], x["due"], x["tenant"])), "lost": lost,
                "fits": [{k: v for k, v in f.items() if k != "k"} for f in self.fits if a <= f["k"] <= b],
                "aside": [{k: v for k, v in f.items() if k != "k"} for f in self.aside if a <= f["k"] <= b],
                "sold": [{"property": self.items[i]["property"], "lease": self.items[i]["lease"], "tenant": self.items[i]["tenant"], "month": leases.month_of(m)}
                         for i, m in self.sold if a <= m <= b],
                "unused": [{"property": it["property"], "lease": it["lease"], "tenant": it["tenant"], "why": it["why"]} for it in self.unused if runs(it)],
                "clash": [{"property": self.items[i]["property"], "lease": self.items[i]["lease"], "tenant": self.items[i]["tenant"],
                           "rate": rate_of(self.items[i]["terms"])[0], "category": sorted(r)[0]} for i, r in sorted(self.clash.items())
                          if (self.items[i]["property"], self.items[i]["lease"]) in seen],
                "cut": [{"property": self.items[i]["property"], "lease": self.items[i]["lease"], "tenant": self.items[i]["tenant"], "from": leases.month_of(y)}
                        for i, (x, y) in sorted(self.cut.items()) if x <= b and a < y and a <= self.now]}


def _within(path: str, item: dict) -> bool:
    """Is it a category of the lease's property: its own, a further one, or one below them?"""
    return any(path == b or path.startswith(b + " / ") for b in item["branches"])


def _branches(im: dict) -> List[str]:
    from core import norm_cat
    return [norm_cat(c) for c in [im.get("category")] + list(im.get("categories") or []) if isinstance(c, str) and norm_cat(c)]


def book(rows: list, config: dict, area_id: str, sett: dict, statements: List[dict], today: date, beside: Optional[Dict[str, float]] = None) -> Optional[Book]:
    """The leases of an area against its payments (rows: tax.area_rows) -- None where nothing was ever taxed by what was agreed. No lease
    known: every sale counts by its payment (and those that are rent are counted: vat.build_vat, "by_payment")."""
    if sett["basis"] == "ist" and not sett.get("since"):
        return None
    items = leases_of(config, area_id)
    st = config.get("tax") or {}
    mine = [s for s in statements or [] if isinstance(s, dict) and s.get("kind") == "statement" and str(s.get("area") or "") == str(area_id)]
    return Book(rows, items, sett, vat.rates(config), st.get("vat_of") or {}, mine, st.get("vat_lost") or {}, today, str(st.get("rental_category") or ""), beside)
