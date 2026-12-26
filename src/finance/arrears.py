"""Rent in arrears: which months of a lease are missing for sure, what a reminder of them may say and ask -- the figures behind
the letter (letters.reminder_letter) and the hint under Offen. The account of the lease is leases.account_many's; here:

- the day a month had to be paid by (pay_by): the lease's due day; where it falls on a Saturday, a Sunday or a holiday, the next
  working day (§ 193 BGB; a Saturday is no working day for rent, BGH VIII ZR 129/09). Which state's holidays hold is not known:
  any day that is one in some state counts as none to pay on -- the day named may be one too late, never one too early.
- since when it is missing for sure: a transfer ordered on that day is in time (BGH VIII ZR 222/15), so a month counts only once
  the bank was asked at least TRANSIT working days later. What the bank was asked last (Account.refresh of the accounts the rent
  goes to) is the day everything here holds for; an account kept by hand, or one named in the letterhead that is none of the
  area's, leaves it unknown -- no letter then. A month before the bookings known begin is unknown (the account of the lease says
  so) and never asked for.
- payments that did not count and might be this rent (candidates): shown before a letter is made.
- the stage: a reminder (level 0), then the first, second ... Mahnung (level 1, 2 ...) -- from the letters made for the months
  still open; a month whose last letter's day to pay by has not passed waits.
- interest (§ 288 BGB) only when asked for: by the day, on what is still open, from the day after pay_by -- without a Mahnung,
  the rent being due by the calendar (§ 286 (2) No. 1 BGB) --, at the base rate of each half-year (§ 247 BGB, BASE_RATES: as the
  Bundesbank published them, never guessed; one the table does not hold yet the user may enter, own_rates; past the last one known
  interest ends there) plus 5 points, 9 only where no consumer
  takes part. No interest on interest (§ 289 BGB).
- when a termination without notice may come into question (§ 543 (2) No. 3, § 569 (3) No. 1 BGB): a hint to the user, never in
  the letter.

Pure data in, plain results out: no file, no network, no clock (today is given)."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Dict, Iterable, List, Optional, Tuple

import leases
from model import cents, part
from vat import _easter, holidays

TRANSIT = 3                      # working days a transfer ordered on the last day may take until the bank shows it
CHANGED = 62                     # the tenant pays into another account since: the old one counts no more for how fresh the bookings are
DAYS = (14, 10)                  # to pay from the letter: a reminder, a Mahnung (moved to a working day)
UNTIL_MIN, UNTIL_MAX = 3, 90     # ... as the user may set it
COSTS_MAX = 25.0                 # postage and paper of the letters: what is really spent -- never a flat sum in disguise
FLAT = 40.0                      # § 288 (5) BGB, only where the tenant is no consumer -- never for a home, never beside costs
INTEREST = {"none": None, "consumer": "5", "business": "9"}     # points over the base rate (§ 288 (1), (2) BGB)
# The base rate (§ 247 BGB) from each 1 January and 1 July on, as the Bundesbank announced it -- the newest one is announced a few
# days ahead. tests/test_arrears.py asks for the next one at night as soon as it holds; until it is here, the user may enter it
# (own_rates): this table goes first.
BASE_RATES = (("2024-07-01", "3.37"), ("2025-01-01", "2.27"), ("2025-07-01", "1.27"), ("2026-01-01", "1.27"), ("2026-07-01", "1.52"),
              ("2027-01-01", "2.02"))
RATE_MIN, RATE_MAX = -5.0, 20.0  # a base rate as the user may enter it (so far between -0.88 and 3.62)
ONCE = {date(2025, 5, 8)}        # a holiday once, in one state (Berlin)


def _day(s: Any) -> Optional[date]:
    try:
        return date.fromisoformat(s) if isinstance(s, str) and len(s) == 10 else None
    except ValueError:
        return None


# -- days --------------------------------------------------------------------------------------------------------------------
def any_holidays(y: int) -> set:
    """Every day that is a public holiday in at least one state (Easter and Whit Sunday are Sundays anyway) -- and 24 and 31
    December, none by law, but hardly a bank books on them."""
    e = _easter(y)
    repent = date(y, 11, 22)                                      # Buß- und Bettag: the Wednesday before 23 November
    while repent.weekday() != 2:
        repent -= timedelta(days=1)
    return holidays(y) | {date(y, 1, 6), date(y, 3, 8), e + timedelta(days=60), date(y, 8, 8), date(y, 8, 15), date(y, 9, 20), date(y, 10, 31),
                          date(y, 11, 1), repent, date(y, 12, 24), date(y, 12, 31)} | {d for d in ONCE if d.year == y}


def working(d: date, hol=any_holidays) -> bool:
    return d.weekday() < 5 and d not in hol(d.year)


def next_working(d: date) -> date:
    """d itself where it is a working day in every state, else the next one that is (§ 193 BGB)."""
    while not working(d):
        d += timedelta(days=1)
    return d


def working_after(d: date, n: int) -> date:
    """The n-th working day after d."""
    while n > 0:
        d += timedelta(days=1)
        n -= 1 if working(d) else 0
    return d


def last_working_before(d: date) -> date:
    """The working day before d (nationwide holidays only: how fresh the bank's bookings must be -- rather too strict)."""
    d -= timedelta(days=1)
    while not working(d, holidays):
        d -= timedelta(days=1)
    return d


def pay_by(lease: dict, m: str) -> date:
    """The last day the rent of month m could be paid in time, whatever the state."""
    return next_working(leases.due_date(lease, m, any_holidays))


def until_default(level: int, made: date) -> date:
    """The day a letter of this level asks to pay by where none is chosen."""
    return next_working(made + timedelta(days=DAYS[1 if level else 0]))


# -- the letters made ----------------------------------------------------------------------------------------------------------
def told(issued: Any, pid: str, lid: str) -> List[dict]:
    """The reminders of a lease in the register (letters.json: "issued"), oldest first -- without those taken back (never
    sent). What cannot be read, or asks to pay by a day no letter does, is left out."""
    def days(x: dict) -> int:
        made, until = leases.letter_day(x), _day(x.get("until"))
        return (until - made).days if made and until else -1
    out = []
    for x in issued if isinstance(issued, list) else []:
        if isinstance(x, dict) and x.get("kind") == "rent_reminder" and str(x.get("property")) == pid and str(x.get("lease")) == lid \
                and not x.get("void") and 0 <= days(x) <= 366 and isinstance(x.get("level"), int) \
                and isinstance(x.get("months"), list):
            out.append(x)
    return sorted(out, key=lambda x: x["date"])


def covered(entry: dict) -> List[str]:
    """The months a reminder was about."""
    return [str(m.get("month")) for m in entry.get("months") or [] if isinstance(m, dict)]


def next_level(letters_made: List[dict], months: Iterable[str]) -> int:
    """The level of the next letter about these months: one more than the highest so far that named one of them, else 0."""
    ms = set(months)
    return max((x["level"] + 1 for x in letters_made if ms & set(covered(x))), default=0)


# -- what the leases of an area share ------------------------------------------------------------------------------------------
class Incoming:
    """The payments that came into any account since the first month the accounts of the leases show may have been paid for -- and
    the earlier ones one of these set aside: looked through once for the leases of all areas."""

    def __init__(self, ledger, rows: List[dict]) -> None:
        first = min((m["due"] for r in rows for m in r.get("months") or []), default="")
        since = _day(first) - timedelta(days=PAID_BEFORE) if first else date.max
        aside = {x["id"] for r in rows for x in r.get("aside") or []}
        self.rows = [(a, t) for a in ledger.accounts.values() if not (a.group or a.portfolio) for t in ledger.transactions(a.uuid, booked_only=False)
                     if t.amount > 0 and t.id > 0 and (t.booking_date >= since or t.id in aside)]
        self._texts: Dict[Any, str] = {}

    def text(self, t: Any) -> str:
        """Who sent a booking and what for, in small letters without marks."""
        if t.id not in self._texts:
            self._texts[t.id] = " ".join(re.findall(r"[a-z0-9]+", leases._fold("%s %s" % (t.name, t.purpose))))
        return self._texts[t.id]


class Area:
    """The bank accounts of an area and the payments into them, looked at once for all its leases: whose each is (leases.whose),
    what rent each tenant paid into which account lately, what the account of each lease did with it (rows: leases.status, "spare"
    and "shared"), and -- only when asked for -- who else paid there, when and how much, and which payments of all that came in
    may be about which lease (near)."""

    def __init__(self, ledger, group: List[dict], leaves: List[Any], today: date, rows: List[dict], came: Incoming) -> None:
        self.who, self.group = leases.whose(group), group
        self.here = {a.uuid: a for a in leaves if not getattr(a, "group", False) and not a.portfolio}
        self.names = [_names(lz) for lz in group]
        self.shared = [r.get("shared") or {} for r in rows]
        self.credit = [r.get("credit") or 0.0 for r in rows]
        self.spare = {t: x for r in rows for t, x in (r.get("spare") or {}).items()}
        self.last: List[Dict[str, date]] = [{} for _ in group]    # per lease: the account -> the newest rent paid into it
        self._rents: List[List[Tuple[date, str, float]]] = [[] for _ in group]
        self._months: List[set] = [set() for _ in group]
        self._ledger, self._others = ledger, None
        self.came, self.text, self._by = came, came.text, None
        since = today - timedelta(days=400)
        for u in self.here:
            for t in ledger.transactions(u):
                its = self.who(t) if t.booking_date >= since else ()
                for i in its if its and not leases.not_rent(t) else ():
                    self.last[i][u] = max(self.last[i].get(u) or since, t.booking_date)
                    self._rents[i].append((t.booking_date, u, t.amount))

    def used(self, i: int) -> List[str]:
        """The accounts a lease's rent comes into: every one its tenant paid rent into lately -- but one left for another: nothing
        for CHANGED days, and since then a month's rent into the others."""
        last = self.last[i]
        if not last:
            return []
        newest = max(last.values())
        rent = (leases.rent_in(self.group[i], "%04d-%02d" % (newest.year, newest.month)) or {}).get("gross") or 0.0
        since = lambda u: cents(sum(x for d, v, x in self._rents[i] if v != u and d > last[u]))
        return [u for u, d in last.items() if d >= newest - timedelta(days=CHANGED) or not rent or since(u) < rent]

    def near(self, i: int, fit: set) -> List[Tuple[Any, Any]]:
        """Of all that came in what candidates has to look at for a lease with these amounts open (fitting) -- every payment it may
        take, and few others: its tenant's own; those that say a word of its names, or a name as a whole (names_it); those of a
        fitting amount, or of one beside another lease's rent (astray); what is left over of another's, and strangers' rent."""
        if self._by is None:
            self._by = self._sort()
        words, whole = self.names[i]
        keys = [("own", i), ("any",)] + [("amount", x) for x in fit] + [("word", x) for x in words] + [("name", x) for x in whole]
        return list({id(e): e for k in keys for e in self._by.get(k, ())}.values())

    def _sort(self) -> Dict[tuple, List[Tuple[Any, Any]]]:
        """Each payment that came in under what near finds it by."""
        out: Dict[tuple, List[Tuple[Any, Any]]] = {}
        words, whole = set().union(*(w for w, _ in self.names)), {x for _, xs in self.names for x in xs}
        lengths = {x.count(" ") + 1 for x in whole}
        for e in self.came.rows:
            a, t = e
            who, said, text = self.who(t), self.text(t).split(), self.text(t)
            inside, keys = a.uuid in self.here, {("own", i) for i in who}
            theirs = who if inside else ()
            found = words.intersection(said)
            if found:
                keys |= {("word", x) for x in found.difference(*(self.names[k][0] for k in theirs))}
            for n in lengths:
                keys |= {("name", x) for x in (" ".join(said[j:j + n]) for j in range(len(said) - n + 1)) if x in whole}
            if inside:                                            # (from outside only what names the tenant)
                sums = [t.amount] + [cents(t.amount - x) for x in self._rents_then(t, theirs)]
                keys |= {("amount", int(round(x * 100))) for x in sums}
                if self.spare.get(t.id) if theirs else "miet" in text:
                    keys.add(("any",))
            for k in keys:
                out.setdefault(k, []).append(e)
        return out

    def _rents_then(self, t: Any, who: Iterable[int]) -> set:
        """The rents of these leases for the month of a payment and the next one."""
        m = "%04d-%02d" % (t.booking_date.year, t.booking_date.month)
        return {(leases.rent_in(self.group[k], x) or {}).get("gross") or 0.0 for k in who for x in (m, leases.add_months(m, 1))}

    def names_it(self, t: Any, i: int, who: Tuple[int, ...]) -> bool:
        """Does a payment name this lease's tenant or payer -- with what none of the leases it is from (who) is called, too?"""
        text = self.text(t)
        (words, whole), others = self.names[i], [self.names[k] for k in who]
        return bool((words - set().union(*(w for w, _ in others))) & set(text.split())) or \
            any(" %s " % x in " %s " % text for x in whole if not any(x in y for _, ys in others for y in ys))

    def astray(self, t: Any, i: int, who: Tuple[int, ...], fit: set) -> str:
        """Why a payment from other leases' payer might be this one's rent: it names its tenant ("name"); or ("lease") its amount fits
        and is not that lease's rent, or is both rents at once; or it lies there as credit -- not the next month's rent paid ahead --
        and its amount, or what is left of it, fits, or all of it is and it speaks of rent; or it fits, that lease being over or
        the same tenant's. "": it is that lease's rent."""
        if self.names_it(t, i, who):
            return "name"
        m = "%04d-%02d" % (t.booking_date.year, t.booking_date.month)
        then, spare = leases.add_months(m, 1), self.spare.get(t.id) or 0.0
        fits = lambda x: int(round(x * 100)) in fit
        theirs = self._rents_then(t, who)
        if fits(t.amount) and cents(t.amount) not in theirs or any(fits(cents(t.amount - x)) for x in theirs if x):
            return "lease"

        def ahead(k: int) -> bool:
            r = leases.rent_in(self.group[k], then)
            return bool(r) and cents(t.amount) == r["gross"] and t.booking_date >= leases.first_day(then) - timedelta(days=12) and self.credit[k] <= r["gross"]
        alike = any((self.group[k]["end"] and self.group[k]["end"] < m) or (self.names[i][1][:1] and self.names[k][1][:1] == self.names[i][1][:1]) for k in who)
        if alike and (fits(t.amount) or spare) or spare and (fits(t.amount) or fits(spare) or spare >= cents(t.amount) and "miet" in self.text(t)) and not any(ahead(k) for k in who):
            return "lease"
        return ""

    def others_rent(self, t: Any, i: int, before: date, same: bool) -> bool:
        """Is a payment someone else's rent by what its sender paid into the area before that day (same: the same amount only)?
        At least twice in months this lease's own payer paid the whole rent in as well, or before the lease began -- or, no payer
        of the lease ever having paid, at least twice at all (same: not enough then)."""
        if self._others is None:
            self._others = {}
            sums: Dict[Tuple[int, str], float] = {}
            for u in self.here:
                for x in self._ledger.transactions(u):
                    if x.amount > 0:
                        m = "%04d-%02d" % (x.booking_date.year, x.booking_date.month)
                        self._others.setdefault(_who(x), []).append((x.booking_date, m, cents(x.amount)))
                        for k in self.who(x):
                            sums[k, m] = sums.get((k, m), 0.0) + x.amount
            self._paid = {k for k, _ in sums}
            for (k, m), x in sums.items():
                r = leases.rent_in(self.group[k], m)
                if r and cents(x) >= r["gross"]:
                    self._months[k].add(m)
        ms = {m for d, m, amount in self._others.get(_who(t)) or () if d < before and (not same or amount == cents(t.amount))}
        return len(ms & self._months[i]) >= 2 or sum(m < self.group[i]["start"] for m in ms) >= 2 or (not same and i not in self._paid and len(ms) >= 2)


# -- payments that might be this rent ------------------------------------------------------------------------------------------
LATELY = 130                     # a payment of the tenant that counted as something else (a deposit, an older month) is shown at least so long


def _names(lease: dict) -> Tuple[set, List[str]]:
    """What names a lease's tenant in a booking: the words of the names (leases.name_words; the tenant's and the payers'), and each
    name as a whole, the tenant's first."""
    said = [lease.get("tenant") or ""] + [p.get("name") or "" for p in lease.get("payers") or []]
    whole = [" ".join(re.findall(r"[a-z0-9]+", leases._fold(x))) for x in said]
    return set().union(*(leases.name_words(x) for x in said)), [x for x in whole if len(x) >= 4]


def _who(tx) -> str:
    return leases._norm_iban(getattr(tx, "counter_iban", "")) or leases._fold(getattr(tx, "name", "")).strip()


def fitting(months: List[dict]) -> set:
    """The amounts (in cents) that would pay these months: what is open or due of one, or of several in a row."""
    out = set()
    for key in ("open", "gross"):
        c = [int(round(m[key] * 100)) for m in months]
        out |= {sum(c[i:j]) for i in range(len(c)) for j in range(i + 1, len(c) + 1)}
    return out - {0}


PAID_BEFORE = 40                 # days before its due day a month's rent is paid at the earliest


def short_since(rows: List[dict], first: str) -> Tuple[str, date]:
    """The month, and the day before it, from which on a payment may be missing where the month first is open: a payment that never counted leaves the
    months after it to be paid by the next ones -- so back from there over every month paid only long after its day."""
    ms = [m for m in rows if m["month"] <= first]
    k = len(ms) - 1
    while k > 0 and ms[k - 1]["by"] and _day(ms[k - 1]["by"]) > _day(ms[k - 1]["due"]) + timedelta(days=leases.LATE_DAYS):
        k -= 1
    return ms[k]["month"], _day(ms[k]["due"]) - timedelta(days=PAID_BEFORE)


def candidates(ledger, area: Area, i: int, months: List[dict], since: Tuple[str, date], aside: List[dict], today: date) -> List[dict]:
    """Payments since a day (short_since: the month it is about, the day) that did not count and might be the rent of these months, newest first, each with why it is shown. The
    tenant's own: for a month to come ("ahead"), taken lately for something else ("older", "deposit", "charges": aside, from the
    account), not booked yet ("pending"), into an account outside the area ("elsewhere"), or -- the payer having several leases -- counted
    for another of them -- a month from that one on, or an older one though it came when that one was to be paid --, where its text
    names this one or none and the amount fits ("shared").
    From the payer of another lease of the area: Area.astray ("name", "lease"). From others: one that names the tenant
    ("name"; outside the area only with a fitting amount or the word rent: "other"), one whose amount fits a month or several
    ("amount"), one that speaks of rent ("rent") -- not where the sender paid beside the tenant before: someone else's rent. A
    transfer between the user's own accounts only where it names the tenant or speaks of rent."""
    if ledger is None or not months:
        return []
    fit, own, (first, since) = fitting(months), ledger.own_ibans(), since
    taken = {x["id"]: x["why"] for x in aside if x["why"] in ("ahead", "older", "deposit", "charges")}
    out = []
    for a, t in area.near(i, fit):
        if t.booking_date < since and t.id not in taken:
            continue
        inside, who = a.uuid in area.here, tuple(area.who(t))
        if i in who:
            why = "elsewhere" if not inside else "pending" if not t.booked else taken.get(t.id) or ""
            there = area.shared[i].get(t.id) if inside and not why else None
            if there and (there[0] >= first or t.booking_date >= since + timedelta(days=PAID_BEFORE // 2)):
                named, fits = leases.lease_named(area.group, who, t), {int(round(x * 100)) for x in (t.amount, there[1])} & fit
                why = "shared" if named == i or named is None and fits else ""
            if not why or (why in ("older", "deposit", "charges") and t.booking_date < min(since, today - timedelta(days=LATELY))):
                continue
        elif who and inside:
            why = area.astray(t, i, who, fit)
            if not why:
                continue                                          # (another lease's rent)
        else:
            named = area.names_it(t, i, ())
            fits, rent = int(round(t.amount * 100)) in fit, "miet" in area.text(t)
            if not (named and (fits or rent) if not inside else named or fits or rent) or \
                    (t.counter_iban and leases._norm_iban(t.counter_iban) in own and not (named or rent)):
                continue
            if named:
                why = "name" if inside else "other"
            else:
                why = "amount" if fits else "rent"
                if area.others_rent(t, i, since, fits):
                    continue
        out.append({"id": t.id, "date": t.booking_date.isoformat(), "amount": cents(t.amount), "name": t.name, "purpose": t.purpose,
                    "account": a.name, "booked": bool(t.booked), "why": why})
    return sorted(out, key=lambda x: (x["date"], x["id"]), reverse=True)


# -- what the bank said, and when ------------------------------------------------------------------------------------------------
def asked(ledger, config: dict, area: Area, i: int, iban: str) -> Dict[str, Any]:
    """The accounts this lease's rent goes to -- those its tenant pays into (Area.used) and the one the letterhead names; neither: every account of the area with an IBAN -- and when the bank was last asked
    about them: {"why": "" or what keeps it from being known ("letter_account": the letterhead's is none of the area's,
    "offline", "area": no account to look at), "account": which, "as_of": the oldest (datetime), "accounts": [(name, datetime)],
    "beside": [(name, date, "asked" or "first")] -- where a payment may not have been seen: the area's other bank accounts, last
    asked on a day before, and those the tenant is not known to have paid into, their bookings known from that day on only}."""
    want = leases._norm_iban(iban)
    named = [a for a in area.here.values() if want and leases._norm_iban(a.iban) == want]
    out: Dict[str, Any] = {"why": "", "account": "", "as_of": None, "accounts": [], "beside": []}
    if want and not named:
        out["why"] = "letter_account"
        return out
    use = {u: area.here[u] for u in area.used(i)}
    use.update({a.uuid: a for a in named})
    online = {a.uuid: a for a in area.here.values() if a.refresh is not None and ledger.fetch_kind(a.uuid, config)[0] != "offline"}
    bank = {u: a for u, a in online.items() if a.iban}
    if not use:
        use = {a.uuid: a for a in area.here.values() if a.iban}
    if not use:
        out["why"] = "area"
        return out
    for a in use.values():
        if a.uuid not in online:
            out.update(why="offline", account=a.name)
            return out
    out["accounts"] = sorted(((a.name, a.refresh) for a in use.values()), key=lambda x: x[1])
    out["as_of"] = out["accounts"][0][1]
    out["beside"] = [(a.name, a.refresh.date(), "asked") for u, a in bank.items() if u not in use and a.refresh.date() < out["as_of"].date()]
    out["beside"] += [(a.name, ledger.earliest_tx(u), "first") for u, a in bank.items() if u not in area.last[i] and ledger.earliest_tx(u)]
    return out


# -- the state of a lease ----------------------------------------------------------------------------------------------------------
def termination(lease: dict, months: List[dict]) -> Optional[dict]:
    """Do these months (missing for sure, by due day) reach what § 543 (2) No. 3 BGB names? "a": two due days in a row with
    more than one month's rent open together (§ 569 (3) No. 1 BGB; the measure for business leases as well); "b": over more
    than two due days, two months' rent or more. Counted rather too late: only what is missing for sure, the higher rent of
    the months concerned. A hint to the user -- whether the tenant is in default (a reduced rent, a payment held back
    rightly) no account tells."""
    ms = sorted((m for m in months if m["open"] > 0), key=lambda m: m["month"])
    if not ms:
        return None
    home = leases.housing(lease)
    total = cents(sum(m["open"] for m in ms))
    span = leases.month_key(ms[-1]["month"]) - leases.month_key(ms[0]["month"]) + 1
    rent = max(m["gross"] for m in ms)
    if span > 2 and total >= cents(2 * rent):
        return {"clause": "b", "months": [m["month"] for m in ms], "open": total, "home": home}
    for a, b in zip(ms, ms[1:]):
        if leases.month_key(b["month"]) - leases.month_key(a["month"]) == 1 and cents(a["open"] + b["open"]) > max(a["gross"], b["gross"]):
            return {"clause": "a", "months": [a["month"], b["month"]], "open": cents(a["open"] + b["open"]), "home": home}
    return None


def state(ledger, config: dict, lease: dict, row: dict, area: Optional[Area], i: int, today: date, letters_made: List[dict],
          iban: str = "") -> Optional[dict]:
    """What there is to remind a tenant of (None: nothing open past its day): row is the lease's of leases.status, area what the
    leases of its area share (None: it has none), i its place among them. {"state": "due" (a letter can be made), "waiting" (the
    last one's day to pay by is still to come), "early" (a transfer may still be on its way) or "blocked"; "why": what keeps a
    letter from being made ("payers", "area", "letter_account", "offline", "stale": the bank asked too long ago to tell, ""),
    "account"; "as_of", "accounts": when the bank was asked, "beside": accounts a payment may be unseen on; "months": every month
    open past its day {month, due (pay_by), gross, paid, open, state, until}; "open": of those due now; "level", "until": of the
    next letter; "last": the last one about a month still open; "candidates"; "termination"; "never_paid"; "credit"}."""
    late = [m for m in row.get("months") or [] if m["late"]]
    if not late:
        return None
    out: Dict[str, Any] = {"state": "blocked", "why": "", "account": "", "as_of": None, "accounts": [], "beside": [], "months": [], "open": 0.0, "level": 0,
                           "until": "", "last": None, "candidates": [], "termination": None, "never_paid": False, "credit": row.get("credit") or 0.0}
    known = {"why": "payers"} if not lease.get("payers") else {"why": "area"} if area is None or not area.here else asked(ledger, config, area, i, iban)
    out["why"], out["account"] = known["why"], known.get("account") or ""
    if out["why"]:
        out["months"] = [{"month": m["month"], "due": pay_by(lease, m["month"]).isoformat(), "gross": m["gross"], "paid": m["paid"],
                          "open": m["open"], "state": "blocked", "until": ""} for m in late]
        return out
    seen = min(known["as_of"].date(), today)                      # (what the bank had by then is known)
    out["as_of"] = known["as_of"].isoformat(timespec="minutes")
    out["accounts"] = [{"name": n, "as_of": d.isoformat(timespec="minutes")} for n, d in known["accounts"]]
    out["never_paid"] = not any(m["paid"] for m in row["months"])
    old = False                                                   # (asked today, the state might be another)
    for m in late:
        by = pay_by(lease, m["month"])
        last = next((x for x in reversed(letters_made) if m["month"] in covered(x)), None)
        until = _day(last["until"]) if last else None
        sure = working_after(by, TRANSIT)
        wait = working_after(next_working(until), TRANSIT) if until else None
        st = "early" if seen < sure else "waiting" if wait and seen < wait else "due"
        old = old or st == "due" or today >= max(sure, wait or sure)
        out["months"].append({"month": m["month"], "due": by.isoformat(), "gross": m["gross"], "paid": m["paid"], "open": m["open"], "state": st,
                              "until": until.isoformat() if until else "", "sure": sure.isoformat() if st == "early" else ""})
    due = [m for m in out["months"] if m["state"] == "due"]
    out["state"] = next(s for s in ("due", "waiting", "early") if any(m["state"] == s for m in out["months"]))
    out["why"] = "stale" if old and seen < last_working_before(today) else ""
    out["beside"] = [{"name": n, "day": d.isoformat(), "what": what} for n, d, what in known["beside"] if what == "asked" or d > _day(late[0]["due"]) - timedelta(days=PAID_BEFORE)]
    of_open = [x for x in letters_made if set(covered(x)) & {m["month"] for m in out["months"]}]
    if of_open:
        x = of_open[-1]
        out["last"] = {k: x.get(k) for k in ("id", "level", "date", "until", "by_hand", "file")}
    out["termination"] = termination(lease, [m for m in out["months"] if m["state"] in ("due", "waiting")])
    if due:
        out["open"] = cents(sum(m["open"] for m in due))
        out["level"] = next_level(letters_made, [m["month"] for m in due])
        out["until"] = until_default(out["level"], today).isoformat()
        out["candidates"] = candidates(ledger, area, i, due, short_since(row["months"], due[0]["month"]), row.get("aside") or [], today)
    return out


def states(ledger, config: dict, bereiche: List[dict], today: date, rows: Dict[str, List[dict]], issued: Any,
           ibans: Optional[Dict[str, str]] = None) -> None:
    """Each lease's state set as its row's "reminder" (rows: leases.status of the same day; issued: the register of the letters
    made; ibans: the account each area's letterhead names, letters.ibans)."""
    late = lambda rs: any(m["late"] for r in rs for m in r.get("months") or [])
    groups = [(aid, items, [rows[pid][k] for pid, k, _ in items]) for aid, items in leases.by_area(config)[1].items()]
    came = Incoming(ledger, [r for _, _, its in groups if late(its) for r in its]) if ledger is not None and any(late(its) for _, _, its in groups) else None
    for aid, items, its in groups:
        b = next((x for x in bereiche if str(x.get("id")) == aid), None)
        area = Area(ledger, [lz for _, _, lz in items], b["leaves"], today, its, came) if b and came is not None and late(its) else None
        for i, (pid, k, lz) in enumerate(items):
            row = rows[pid][k]
            row.pop("spare", None), row.pop("shared", None)       # (for here only)
            row["reminder"] = state(ledger, config, lz, row, area, i, today, told(issued, pid, lz["id"]), (ibans or {}).get(aid) or "")


# -- interest, costs, the letter's figures --------------------------------------------------------------------------------------------
def rates_until() -> date:
    """The last day a base rate is known for: the end of the half-year of the newest."""
    y, m, _ = (int(x) for x in BASE_RATES[-1][0].split("-"))
    return date(y, 6, 30) if m == 1 else date(y, 12, 31)


def half_year(d: date) -> date:
    """The first day of the half-year d is in."""
    return date(d.year, 1 if d.month <= 6 else 7, 1)


def missing_rates(since: Optional[date], to: date) -> List[str]:
    """The first day of each half-year from since to `to` whose base rate the table does not hold yet (since None: all of them)."""
    d = rates_until() + timedelta(days=1)
    if since and since > d:
        d = half_year(since)
    out = []
    while d <= to:
        out.append(d.isoformat())
        d = date(d.year, 7, 1) if d.month == 1 else date(d.year + 1, 1, 1)
    return out


def own_rates(raw: Any, to: date) -> Dict[str, str]:
    """The base rates the user entered (first day of the half-year: per cent), for half-years the table does not hold yet and
    that have begun -- one the table holds meanwhile is left out: it goes first. ValueError("reminder.rate") where one is none."""
    if raw in (None, ""):
        return {}
    if not isinstance(raw, dict):
        raise ValueError("reminder.rate")
    may, out = missing_rates(None, to), {}
    for k, v in raw.items():
        if v in (None, "") or k in [s for s, _ in BASE_RATES]:
            continue
        if k not in may or isinstance(v, bool) or not isinstance(v, (int, float)) or not RATE_MIN <= v <= RATE_MAX or abs(v * 100 - round(v * 100)) > 1e-6:
            raise ValueError("reminder.rate")                     # (nan fails the range)
        out[k] = "%.2f" % (round(v * 100) / 100 or 0.0)           # (never "-0.00")
    return out


def interest_since(months: List[dict]) -> Optional[date]:
    """The first day interest runs on any of the months."""
    return min((_day(m["due"]) + timedelta(days=1) for m in months), default=None)


def interest_end(months: List[dict], made: date, own: Optional[Dict[str, str]] = None) -> date:
    """The last day interest is reckoned for: the letter's, or the one before the first half-year without a base rate."""
    gap = [s for s in missing_rates(interest_since(months), made) if s not in (own or {})]
    return date.fromisoformat(gap[0]) - timedelta(days=1) if gap else made


def interest_rows(months: List[dict], made: date, points: str, own: Optional[Dict[str, str]] = None) -> List[dict]:
    """Interest on each month's open rent from the day after it had to be paid to the day of the letter (both counted), by the
    half-years the base rate holds for: open x (base + points) % x days / days of the year, each row to the cent. Past the last
    rate known (the table's, then own: own_rates): up to there. Exact until each row is rounded (model.part)."""
    from decimal import Decimal
    out = []
    end, rates = interest_end(months, made, own), list(BASE_RATES) + sorted((own or {}).items())
    for m in months:
        d = _day(m["due"]) + timedelta(days=1)
        while d <= end:
            rate = [r for s, r in rates if s <= d.isoformat()]
            if not rate:                                          # (before the first one known: not claimed)
                d = date.fromisoformat(BASE_RATES[0][0])
                continue
            stop = min(end, date(d.year, 6, 30) if d.month <= 6 else date(d.year, 12, 31))
            days = (stop - d).days + 1
            pct = Decimal(rate[-1]) + Decimal(points)
            year = 366 if d.year % 4 == 0 and (d.year % 100 or d.year % 400 == 0) else 365
            out.append({"month": m["month"], "open": m["open"], "from": d.isoformat(), "to": stop.isoformat(), "days": days, "rate": float(pct),
                        "amount": part(m["open"], pct * days, 100 * year)})
            d = stop + timedelta(days=1)
    return out


def purpose(months: List[str]) -> str:
    """The text the tenant is asked to give the transfer: it names the months, so the payment goes to them (tax.period_refs)."""
    said = ["%s/%s" % (m[5:7], m[:4]) for m in months]
    return "Miete " + ", ".join(said) if len(said) <= 12 else "Mietrückstand %s bis %s" % (said[0], said[-1])


def figures(lease: dict, st: Optional[dict], letters_made: List[dict], made: date, ask: Dict[str, Any]) -> Dict[str, Any]:
    """What a letter made now states -- from the lease's state and what the user chose (ask: "months": which, none: all due;
    "until": to pay by; "interest": "none", "consumer", "business"; "rates": base rates of half-years the table does not hold yet
    (own_rates); "costs": postage and paper; "flat": the 40 euros of § 288 (5) BGB; "seen": the ids of the payments looked at). ValueError("reminder.<what>") where it cannot be made: nothing due
    ("none"), what the state says ("payers", "area", "offline", "letter_account", "stale"), or a choice that is not allowed ("months",
    "seen", "until", "interest", "business": a home, "rate", "costs", "flat")."""
    if st is None or (st["state"] != "due" and not st["why"]):
        raise ValueError("reminder.none")
    if st["why"]:
        raise ValueError("reminder." + st["why"])
    due = [m for m in st["months"] if m["state"] == "due"]
    want = ask.get("months")
    if want is not None:
        if not isinstance(want, list) or not want or any(w not in [m["month"] for m in due] for w in want):
            raise ValueError("reminder.months")
        due = [m for m in due if m["month"] in want]
    seen = ask.get("seen") if isinstance(ask.get("seen"), list) else []
    if any(c["id"] not in seen for c in st["candidates"]):
        raise ValueError("reminder.seen")
    level = next_level(letters_made, [m["month"] for m in due])
    until = _day(ask["until"]) if ask.get("until") else until_default(level, made)
    if until is None or not UNTIL_MIN <= (until - made).days <= UNTIL_MAX:
        raise ValueError("reminder.until")
    kind = ask.get("interest") or "none"
    if not isinstance(kind, str) or kind not in INTEREST:
        raise ValueError("reminder.interest")
    home = leases.housing(lease)
    if kind == "business" and home:
        raise ValueError("reminder.business")
    raw = ask.get("costs") if ask.get("costs") not in (None, "") else 0
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not 0 <= raw <= COSTS_MAX:       # (nan fails both)
        raise ValueError("reminder.costs")
    costs, flat = cents(raw), FLAT if ask.get("flat") is True else 0.0
    if flat and (home or costs):                                  # (credited against costs: never both)
        raise ValueError("reminder.flat")
    own = own_rates(ask.get("rates"), made) if INTEREST[kind] else {}
    rows = interest_rows(due, made, INTEREST[kind], own) if INTEREST[kind] else []
    own = {s: r for s, r in own.items() if any(half_year(_day(x["from"])).isoformat() == s for x in rows)}         # (those the letter rests on)
    interest = cents(sum(r["amount"] for r in rows))
    open_ = cents(sum(m["open"] for m in due))
    ms = {m["month"] for m in due}
    before = [x for x in letters_made if ms & set(covered(x))]
    named = {m for x in before for m in covered(x)}
    due = [dict(m, reminded=m["month"] in named) for m in due]
    return {"level": level, "months": due, "open": open_, "until": until.isoformat(), "interest_kind": kind, "interest_rows": rows, "interest": interest,
            "interest_until": interest_end(due, made, own).isoformat() if rows else "", "base_rates": own, "costs": costs, "flat": flat,
            "total": cents(open_ + interest + costs + flat), "as_of": st["as_of"], "seen_to": (_day(st["as_of"][:10]) - timedelta(days=1)).isoformat(), "purpose": purpose([m["month"] for m in due]),
            "earlier": [{"level": x["level"], "date": x["date"], "by_hand": bool(x.get("by_hand"))} for x in before], "home": home}
