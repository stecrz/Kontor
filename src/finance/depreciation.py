"""Anlagenverzeichnis je Immobilie: was abgeschrieben wird, wie und wie viel je Jahr -- aus den Buchungen ihres Asts (Kaufpreis,
Kaufnebenkosten, Herstellungskosten, Inventar, Erhaltung), je Buchung in Kontor änderbar und aufteilbar (real_estate[i].depreciation,
"tx" nach Buchungs-ID -- nichts in MoneyMoney), dazu von Hand Eingetragenes ("items") und, wo der Kaufpreis nicht gebucht ist, die
aktive Kalkulation. Die Steuerübersicht (tax.build_tax) nimmt AfA und verteilten Erhaltungsaufwand von hier; die Kalkulation bleibt
der Plan.

* Gebäude: sein Anteil (Gebäudeanteil) an Kaufpreis und Anschaffungsnebenkosten (Grunderwerbsteuer, Notar und Grundbuch für den
  Kauf, Makler) plus nachträgliche Herstellungskosten; Grund und Boden nie. Linear nach § 7 Abs. 4 EStG: 2,5 % (fertig vor 1925),
  2 % (1925-2022), 3 % (ab 2023); kürzere Restnutzungsdauer mit Gutachten (§ 7 Abs. 4 S. 2): 100 % / Jahre; degressiv 5 % vom
  Restwert (§ 7 Abs. 5a: Wohngebäude, Baubeginn 10/2023-9/2029), der Wechsel zur linearen erlaubt (dann der Restwert mit dem
  Satz nach Abs. 4). Monatsgenau: ab dem Monat des Übergangs von Nutzen und Lasten bis zum Monat des Verkaufs; spätere Zugänge
  (nachträgliche Anschaffungs- und Herstellungskosten) ab ihrem Monat, mit demselben Satz auf die erhöhte Basis.
* Anschaffungsnahe Herstellungskosten (§ 6 Abs. 1 Nr. 1a): Instandsetzung in den drei Jahren nach dem Erwerb über 15 % der
  Anschaffungskosten des Gebäudes, ohne Umsatzsteuer -- ein Hinweis mit den Buchungen; umgegliedert erst nach dem Klick.
* Einbauküche, Inventar: eigene Anlage, linear (Standard 10 Jahre); geringwertig bis 800 € netto (§ 6 Abs. 2 i. V. m. § 9 Abs. 1
  S. 3 Nr. 7 EStG): im Jahr der Anschaffung ganz.
* Größerer Erhaltungsaufwand (§ 82b EStDV, Gebäude überwiegend zu Wohnzwecken): auf 2-5 Jahre gleich verteilt, der Rest im Jahr
  des Verkaufs.
* Netto: der Betrag ohne Umsatzsteuer -- je Buchung von Hand, sonst mit dem Satz ihrer Kategorie herausgerechnet (wie die
  Voranmeldung, vat.py); Anschaffungskosten sind netto, wo die Vorsteuer zurückkommt (der Bereich meldet sie an), sonst brutto.

Reine Rechnung ohne Datei, Netz oder Uhr; exakt in Brüchen, je Jahr auf den Cent (halber Cent aufgerundet), die Jahre einer
linearen Anlage zusammen genau ihre Basis.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from datetime import date
from fractions import Fraction
from itertools import combinations
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

KINDS = ("price", "acq", "land", "building", "inventory", "repair", "expense", "sale", "twice")      # (twice: counted already, here nothing)
CAPITAL = ("price", "acq", "land", "building", "inventory")      # what is written off (land: never) -- no expense of the year
SHARED = ("price", "acq")                                         # split between building and land by the building's share
OPEN = ("mixed", "into")                                              # (a row's "purchase": put into it, its category does not say as what)
ASIDE = CAPITAL + ("sale", "twice")                                       # no income or expense of letting it (sale: § 23 EStG)
HAND = CAPITAL                                                    # what can be entered by hand (bought before the bookings begin)
GWG = Fraction(800)                                               # § 6 Abs. 2 EStG, net
INVENTORY_YEARS = 10                                              # a fitted kitchen (BFH IX R 14/15), furniture
NEAR = Fraction(15, 100)                                          # § 6 Abs. 1 Nr. 1a EStG
NEAR_MONTHS = 36
DEGRESSIVE = Fraction(5, 100)                                     # § 7 Abs. 5a EStG
MAX_PARTS = 6
MAX_ITEMS = 200
MONTH = re.compile(r"(19|20|21)\d{2}-(0[1-9]|1[0-2])")
# words of a category below the property's that say what a payment was for (folded: ä -> ae)
INVENTORY_WORDS = ("einbaukueche", "kueche", "inventar", "moebel", "mobiliar", "ausstattung", "einrichtung")
INVENTORY_FROM = re.compile(r"(schreiner|tischler|elektro)[a-z]*")             # ... and who delivers it
REPAIR_WORDS = ("instandhalt", "instandsetz", "reparatur", "renovier", "sanier", "erhaltung", "handwerk", "maler", "schoenheitsrep")
# what may be either: a notary or the land register for the purchase (its costs) or for the land charge (deductible at once); a
# refurbishment that may be upkeep or raise the building's standard
UNCLEAR_WORDS = ("notar", "grundbuch")
UNCLEAR_REPAIR = ("sanier",)
SOLD_WORDS = ("verkauf", "veraeusser", " kaeufer")                    # money that came back out of its account: the property sold ...
REFUND_WORDS = ("erstatt", "gutschrift", "rueckzahl", "rueckueberweis", "minderung", "nachlass", "storno", "ueberzahl", "zurueck")      # ... or paid back
GRANT_WORDS = ("zuschuss", "zuschuesse", "foerder", "kfw", "bafa")      # ... or given for building work
INSURED_WORDS = ("versicherung", "entschaedig", "schaden")
STAGE_WORDS = re.compile(r"bautraeger|baufortschritt|(?<![a-z])(kaufpreis)?raten?(?![a-z])|(?<![a-z])rest(betrag|zahlung|kaufpreis)?(?![a-z])")      # (a builder's instalment names the trade)
BOUGHT_WORDS = ("kauf", "erwerb", "anschaff")


def month(s: Any) -> Optional[int]:
    """"2024-04" -> a month's number (year * 12 + month - 1); None for anything else."""
    if not isinstance(s, str) or not MONTH.fullmatch(s):
        return None
    return int(s[:4]) * 12 + int(s[5:7]) - 1


def month_text(i: int) -> str:
    return "%04d-%02d" % (i // 12, i % 12 + 1)


def cents(q: Fraction) -> Fraction:
    """To the cent, half a cent away from zero."""
    s = -1 if q < 0 else 1
    return s * Fraction(math.floor(abs(q) * 100 + Fraction(1, 2)), 100)


def money(x: Any) -> Fraction:
    """An amount as Kontor holds it (euros, two decimals) exactly."""
    return Fraction(int(round(float(x) * 100)), 100)


def exact(x: Any) -> Fraction:
    """A number as it is written (72.5 -> 145/2) -- a percentage, a number of years."""
    return Fraction(repr(float(x)))


def eur(q: Optional[Fraction]) -> Optional[float]:
    return None if q is None else float(cents(q))


def rate_for(completed: Optional[int], trade: bool = False) -> Optional[Fraction]:
    """§ 7 Abs. 4 S. 1 EStG by the year the building was finished: 2.5 % before 1925, 2 % until 2022, 3 % from 2023 (Nr. 2) --
    trade: held by a business and not let as homes, 3 % where its building permit was asked for after 31 March 1985 (Nr. 1):
    taken as finished from 1986 on."""
    if completed is None:
        return None
    if trade and completed >= 1986:
        return Fraction(3, 100)
    return Fraction(25, 1000) if completed < 1925 else Fraction(2, 100) if completed <= 2022 else Fraction(3, 100)


def _num(v: Any, lo: float, hi: float, whole: bool = False) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        if not math.isfinite(v) or not lo <= v <= hi:            # (an integer too large for a float: OverflowError)
            return None
    except OverflowError:
        return None
    if whole and v != int(v):
        return None
    return int(v) if whole else float(v)


def settings(raw: Any, strict: bool = False) -> dict:
    """The register's settings of a property (real_estate[i].depreciation) with only what it holds rightly: completed (year), share
    (building, %), rate (%), life (remaining years, by an appraisal), from / sold (month), housing (mainly let as homes: § 82b,
    § 7 Abs. 5a), degressive with construction_start (month) and linear_from (year), items (by hand), tx (per booking). strict:
    a wrong value is an error (ValueError with the key of its text) -- saving; otherwise it is left out -- reading."""
    raw = raw if isinstance(raw, dict) else {}
    out: dict = {}

    def bad(code: str) -> None:
        if strict:
            raise ValueError(code)

    for key, lo, hi, whole in (("completed", 1600, 2200, True), ("share", 0, 100, False), ("rate", 0.01, 100, False),
                               ("life", 1, 100, False), ("linear_from", 1900, 2200, True)):
        v = raw.get(key)
        if v in (None, ""):
            continue
        n = _num(v, lo, hi, whole)
        if n is None:
            bad("dep_err_" + key)
        else:
            out[key] = n
    for key in ("from", "sold", "construction_start"):
        v = raw.get(key)
        if v in (None, ""):
            continue
        if month(v) is None:
            bad("dep_err_month")
        else:
            out[key] = v
    if isinstance(raw.get("housing"), bool):
        out["housing"] = raw["housing"]
    if raw.get("degressive") is True:
        start = month(out.get("construction_start"))
        if out.get("housing") is not True or start is None or not month("2023-10") <= start <= month("2029-09"):
            bad("dep_err_degressive")
        else:
            out["degressive"] = True
    if "from" in out and "sold" in out and month(out["sold"]) < month(out["from"]):
        bad("dep_err_sold")
        if not strict:
            out.pop("sold")
    items = []
    for it in raw.get("items") if isinstance(raw.get("items"), list) else []:
        try:
            items.append(item(it))
        except ValueError:
            bad("dep_err_item")
    out["items"] = items[:MAX_ITEMS]
    txs = {}
    for k, v in (raw.get("tx") if isinstance(raw.get("tx"), dict) else {}).items():
        if re.fullmatch(r"-?\d{1,18}", str(k)) and isinstance(v, dict):
            try:
                txs[str(k)] = override(v, None)
            except ValueError:
                bad("dep_err_parts")
    out["tx"] = txs
    return out


def item(raw: Any) -> dict:
    """An asset entered by hand: kind (price, acq, land, building, inventory), name, month, amount (what it cost, above zero), life
    (inventory, years), net (without VAT)."""
    if not isinstance(raw, dict) or raw.get("kind") not in HAND or month(raw.get("month")) is None:
        raise ValueError("dep_err_item")
    amount = _num(raw.get("amount"), 0.01, 1e13)
    if amount is None:
        raise ValueError("dep_err_item")
    out = {"id": str(raw.get("id") or "")[:20], "kind": raw["kind"], "name": " ".join(str(raw.get("name") or "").split())[:120],
           "month": raw["month"], "amount": round(amount, 2)}
    if raw.get("life") not in (None, ""):
        life = _num(raw.get("life"), 1, 100)
        if life is None:
            raise ValueError("dep_err_life")
        out["life"] = life
    if raw.get("net") not in (None, ""):
        net = _num(raw.get("net"), 0, amount)
        if net is None:
            raise ValueError("dep_err_net")
        out["net"] = round(net, 2)
    return out


def override(raw: Any, amount: Optional[float]) -> dict:
    """What you set for one booking: parts (kind and amount each -- together the booking's amount to the cent, each of its sign;
    checked against the amount when it is given), net (its amount without VAT, as a cost: above zero), years (§ 82b: 2-5), life
    (inventory, years), near (an acquisition-related production cost: § 6 Abs. 1 Nr. 1a), ok (its kind as Kontor proposed, seen)."""
    if not isinstance(raw, dict):
        raise ValueError("dep_err_parts")
    out: dict = {}
    parts = raw.get("parts")
    if parts is not None:
        if not isinstance(parts, list) or not 1 <= len(parts) <= MAX_PARTS:
            raise ValueError("dep_err_parts")
        got = []
        for p in parts:
            if not isinstance(p, dict) or p.get("kind") not in KINDS:
                raise ValueError("dep_err_parts")
            a = _num(p.get("amount"), -1e13, 1e13)
            if a is None or round(a, 2) == 0:
                raise ValueError("dep_err_parts")
            got.append({"kind": p["kind"], "amount": round(a, 2)})
        if amount is not None:
            total = money(amount)
            if sum(money(p["amount"]) for p in got) != total or any((money(p["amount"]) > 0) != (total > 0) for p in got):
                raise ValueError("dep_err_sum")
        out["parts"] = got
    if raw.get("net") not in (None, ""):
        n = _num(raw.get("net"), 0, 1e13)
        if n is None or (amount is not None and n > abs(amount) + 0.005):
            raise ValueError("dep_err_net")
        out["net"] = round(n, 2)
    if raw.get("years") not in (None, ""):
        y = _num(raw.get("years"), 2, 5, True)
        if y is None:
            raise ValueError("dep_err_years")
        out["years"] = y
    if raw.get("life") not in (None, ""):
        life = _num(raw.get("life"), 1, 100)
        if life is None:
            raise ValueError("dep_err_life")
        out["life"] = life
    for k in ("near", "ok"):
        if raw.get(k) is True:
            out[k] = True
    return out


# what a payment was for by its own text, where its category says only that it was put into the property (one for all of it, a
# transfer into its account): the price, what buying it cost, building work -- "" where it says none of them
_SAID = [(re.compile(p), kind) for p, kind in (
    (r"grunderwerb", "acq"),
    (r"kaufpreis|kaufsumme|anderkonto", "price"),
    (r"(?<![a-z])notar|grundbuch|makler|courtage|justizkasse|amtsgericht|vermessung|kaufnebenkost|gutachte", "acq"),
    (r"kaufvertrag|verkaeufer", "price"),
    (r"modernisier|sanier|renovier|umbau|ausbau|anbau|dachdeck|(?<![a-z])(dach|kueche|heizung|fenster|fassade|tueren)(?![a-z])"
     r"|heizungsbau|fensterbau|elektr|sanitaer|haustechnik|trockenbau|fliesen|maler|schreiner|tischler|zimmerei|estrich|parkett|architekt|baustoff|baumarkt"
     r"|bodenbelag|bodenleger|fussboden|handwerk|waermepumpe|photovoltaik|daemmung", "building"))]
# (no word that a price paid may hold as well: "Bad Musterstadt", "Grund und Boden", "Muster Bau GmbH", a flat in a "Neubau" or a
# "Dachgeschosswohnung" -- asked about instead; nor a street's name: "Malerweg 5")
_STREET = re.compile(r"[a-z]+(strasse|str|weg|platz|allee|gasse|ring|ufer|damm)(?![a-z])")


def said(text: str) -> str:
    """The kind a payment's text (folded) names -- "" for none."""
    text = _STREET.sub(" ", text)
    return next((kind for words, kind in _SAID if words.search(text)), "")


HAND_MONTHS = 12                                                 # an asset by hand and the payment for it: at most so far apart


SAME_DAYS = 31                                                   # a payment and the same amount once more: at most so far apart


def moved_on(rows: List[dict], txs: Dict[str, dict]) -> Dict[int, dict]:
    """A booking beside the bank (row["beside"]: "asset", in an account that holds what something is worth, or "other") whose amount
    stands once more among what buying the property cost, at most a month apart -> that other one. Money paid into an account for down
    payments and moved on from there may stand in the register twice; two instalments of one amount look the same: asked, never
    decided. Each booking in one pair, of two beside the bank the later one is asked about; not where you said of either what it is
    ("twice"), or of this one. Money into such an account under the category of the purchase, beside the payment of that amount: too."""
    by: Dict[Fraction, List[dict]] = defaultdict(list)
    for r in rows:
        if r["amount"] and r.get("purchase") and r["purchase"] not in ("sale", "sale_costs"):
            by[abs(money(r["amount"]))].append(r)
    counted_once = lambda r: any(p["kind"] == "twice" for p in (txs.get(str(r["id"])) or {}).get("parts") or [])
    out: Dict[int, dict] = {}
    for lst in by.values():
        if len(lst) < 2 or not any(r.get("beside") for r in lst):
            continue
        paid = [r for r in lst if r["amount"] < 0]
        used: Set[int] = {r["id"] for r in paid if counted_once(r)}
        far = lambda x, r: abs((date.fromisoformat(x["date"]) - date.fromisoformat(r["date"])).days)
        for r in sorted((r for r in paid if r.get("beside")), key=lambda r: (r["date"], r["id"]), reverse=True):
            near = [x for x in paid if x["id"] != r["id"] and x["id"] not in used and far(x, r) <= SAME_DAYS]
            if r["id"] in used or not near:
                continue
            x = min(near, key=lambda x: (bool(x.get("beside")), far(x, r), x["id"]))
            used |= {r["id"], x["id"]}
            if str(r["id"]) not in txs:
                out[r["id"]] = x
        for r in lst:
            near = [x for x in paid if far(x, r) <= SAME_DAYS]
            if r["amount"] > 0 and r.get("beside") == "asset" and near and str(r["id"]) not in txs:
                out[r["id"]] = min(near, key=lambda x: (far(x, r), x["id"]))
    return out


def _fits(kind: str, text: str) -> bool:
    """An asset of this kind by hand may be what a payment with this text paid for: its words name that kind, or none."""
    says = said(text)
    # (a price to the cent is that price, whoever's name it was sent to; a kitchen comes from a joiner too)
    return says in ("", kind) or kind == "price" or (kind == "inventory" and (any(w in text for w in INVENTORY_WORDS) or not said(INVENTORY_FROM.sub(" ", text)))) or (kind == "land" and says in ("price", "acq"))


def entered(items: List[dict], rows: List[dict]) -> Tuple[Set[int], Set[int]]:
    """The payments into the property's account ("into") that stand in its register by hand already -- entered while Kontor did not
    read them there: together, at most a year from its month, an asset's amount to the cent -- first those that say the same purpose;
    any of up to ten, of more up to three or any number one after the other. Their ids -- and those whose amount fits, but whose words
    name something else (a kitchen by hand, a roof paid): these count, and are asked about."""
    out: Set[int] = set()
    doubt: Set[int] = set()
    cents_ = lambda x: int(round(float(x) * 100))
    open_ = sorted((r for r in rows if r.get("purchase") == "into" and r["amount"] < 0), key=lambda r: (r["date"], r["id"]))
    for it in items if open_ else ():
        at, cost = month(it["month"]), cents_(it["amount"])
        near = [(-cents_(r["amount"]), r) for r in open_ if r["id"] not in out and abs(month(r["date"][:7]) - at) <= HAND_MONTHS]
        same = [x for x in near if said(x[1].get("text") or "") == it["kind"]]
        fits = [x for x in near if _fits(it["kind"], x[1].get("text") or "")]
        got = next((c for lst in (same, fits, near) for n in range(1, len(lst) + 1 if len(lst) <= 10 else 4) for c in combinations(lst[:24], n) if sum(a for a, _ in c) == cost), None) \
            or next((c for lst in (same, fits, near) for c in _run(lst, cost)), ())
        # (several that say different things add up to it by chance as well: a notary, a builder and a rate of the price -- unless they are all
        # there are; a price with what buying it cost is one thing. Nor several of which none says it, beside one that does)
        kinds = {{"acq": "price", "land": "price"}.get(x, x) for _, r in got for x in [said(r.get("text") or "")]}
        mixed = 1 < len(got) < len(near) and (len(kinds - {""}) > 1 or bool(same) and not any(x in same for x in got))
        (out if not mixed and all(_fits(it["kind"], r.get("text") or "") for _, r in got) else doubt).update(r["id"] for _, r in got)
    return out, doubt - out


def _run(lst: List[Tuple[int, dict]], cost: int) -> Iterable[List[Tuple[int, dict]]]:
    """Payments one after the other (by day) that come to a cost."""
    i, total = 0, 0
    for j, (a, _) in enumerate(lst):
        total += a
        while total > cost and i <= j:
            total -= lst[i][0]
            i += 1
        if total == cost and i <= j:
            yield lst[i:j + 1]
            return


def default_kind(rel: str, purchase: str, text: str) -> Tuple[str, bool]:
    """(kind, unclear) of a cost by its category below the property's (rel, folded), what report.purchase_kind made of it and its
    booking's text (folded). unclear: the words leave open what it was for (a notary: the purchase or the land charge?)."""
    if purchase in ("sale", "sale_costs"):
        return "sale", False
    if purchase == "price":
        return "price", False
    if purchase == "costs":
        return ("land" if "erschliess" in rel else "acq"), any(w in rel + " " + text for w in UNCLEAR_WORDS)
    if purchase == "improvement":
        return "building", False
    if any(w in rel for w in INVENTORY_WORDS) and "gebuehr" not in rel:
        return "inventory", False
    if any(w in rel for w in REPAIR_WORDS):
        return "repair", any(w in rel for w in UNCLEAR_REPAIR)
    return "expense", rel == ""                     # (booked on the property's own category: what for is not said)


def calc_facts(inputs: Optional[dict]) -> Optional[dict]:
    """What the active calculation says about the purchase: price, the closing costs counted to the AfA base, building share,
    rate or remaining life, the month of the transfer, the kind, its AfA base -- None without one."""
    if not isinstance(inputs, dict):
        return None
    import realestate
    try:
        o = realestate.normalize(inputs)
        realestate.pruefe(o)
        nk, _ = realestate.nebenkosten_summe(o)
        price = float(o.get("purchase_price") or 0)
        share = float(o.get("building_share_percent") or 0)
        life = o.get("remaining_life_years")
        life = float(life) if life not in (None, "", 0, "0") and float(life) > 0 else None
        start = str(o.get("transfer_date") or "")[:7]
        return {"price": price, "acq": nk, "share": share, "percent": float(o.get("depreciation_percent") or 0), "life": life,
                "from": start if month(start) is not None else None, "housing": o.get("kind") == "housing",
                "basis": round(share / 100.0 * (price + nk), 2)}
    except Exception:                                 # (a calculation that does not pass: no facts from it)
        return None


class _Part:
    """A part of a booking (or an item by hand, the calculation's purchase): cost -- what it adds to an asset (net where the input
    tax comes back) --, gross (as paid), net (without VAT), the month it counts from."""
    __slots__ = ("row", "kind", "cost", "gross", "net", "at", "life", "years", "near", "source", "name")

    def __init__(self, row, kind, cost, net, at, source, name, life=None, years=None, near=False, gross=None):
        self.row, self.kind, self.cost, self.net, self.at, self.source, self.name = row, kind, cost, net, at, source, name
        self.life, self.years, self.near, self.gross = life, years, near, cost if gross is None else gross


def _linear(adds: List[Tuple[int, Fraction]], rate: Fraction, last: int) -> Tuple[Dict[int, Fraction], Dict[int, Fraction]]:
    """AfA per year and the cost written off by each year's end: rate x the base reached in a month / 12, month by month up to
    and including `last`, never more than the base; each year the cumulated amount to the cent less the year before's. The base
    is what was paid so far, refunds off it, never below what is written off: a refund beyond that brings no AfA below 0, and
    is taken off what is paid later (in all, what was paid is written off, no more)."""
    afa: Dict[int, Fraction] = {}
    done: Dict[int, Fraction] = {}
    if not adds or rate <= 0:
        return afa, done
    by_month: Dict[int, Fraction] = defaultdict(Fraction)
    for at, a in adds:
        by_month[at] += a
    first = min(by_month)
    paid, cum, prev = Fraction(0), Fraction(0), Fraction(0)
    end = max(last, first)
    for m in range(first, end + 1):
        paid += by_month.get(m, 0)
        base = max(paid, cum)                                 # (a refund never takes back what is written off: no AfA below 0)
        if m <= last:
            cum = min(cum + rate * base / 12, base)
        if m % 12 == 11 or m == end:
            y = m // 12
            r = cents(cum)
            afa[y] = afa.get(y, Fraction(0)) + r - prev
            done[y] = r
            prev = r
    return afa, done


def _degressive(adds: List[Tuple[int, Fraction]], last: int, switch: Optional[int], lin_rate: Fraction
                ) -> Tuple[Dict[int, Fraction], Dict[int, Fraction]]:
    """§ 7 Abs. 5a: 5 % of what is left at the start of a year (in the year of a sale: its months), each addition in its year
    for its months -- rounded per year; from the year `switch` linear (§ 7 Abs. 4) on what is left then and what comes after.
    What is left: paid so far less written off -- below 0 after a refund beyond it, then taken off what is paid later (_linear)."""
    afa: Dict[int, Fraction] = {}
    done: Dict[int, Fraction] = {}
    if not adds:
        return afa, done
    by_year: Dict[int, List[Tuple[int, Fraction]]] = defaultdict(list)
    for at, a in adds:
        by_year[at // 12].append((at, a))
    y0, y_end = min(by_year), max(max(by_year), last // 12)
    rest, cum = Fraction(0), Fraction(0)
    for y in range(y0, y_end + 1):
        if switch is not None and y >= switch:
            later = [(max(at, y * 12), a) for yy, lst in by_year.items() if yy >= y for at, a in lst]
            lin, lin_done = _linear(([(y * 12, rest)] if rest else []) + later, lin_rate, last)
            carry = Fraction(0)
            for yy in range(y, y_end + 1):
                afa[yy] = lin.get(yy, Fraction(0))
                carry = lin_done.get(yy, carry)
                done[yy] = cum + carry
            return afa, done
        end = min(last, y * 12 + 11)
        held = max(0, end - y * 12 + 1) if y * 12 <= last else 0
        a_y = DEGRESSIVE * rest * held / 12
        for at, a in by_year.get(y, []):
            a_y += DEGRESSIVE * a * max(0, end - at + 1) / 12
        rest += sum(a for _, a in by_year.get(y, []))
        a_y = max(Fraction(0), min(cents(a_y), rest))
        afa[y] = a_y
        rest -= a_y
        cum += a_y
        done[y] = cum
    return afa, done


def build(raw: Any, calc: Optional[dict], rows: List[dict], years: Iterable[int], business: bool = False) -> dict:
    """The register of one property. raw: its settings (real_estate[i].depreciation); calc: calc_facts of its active calculation;
    rows: the payments of its branch that are costs or part of its purchase -- each {id, date, amount, path, rel, text, purchase
    (report.purchase_kind, or OPEN), first (its account began with it), beside (moved_on), rate (VAT % in it: 0, 7, 19), deduct (its input tax comes back)}; years: the years asked for (the tax's); business: held by
    a business (a company, a trading partnership) -- no upkeep spread over years (§ 82b EStDV: only outside one).
    Returns its settings as they count, assets, AfA and spread upkeep per year, its bookings with their parts, what goes into
    the tax per booking (parts) and the hints."""
    s = settings(raw)
    hints: List[dict] = []
    txs = s["tx"]
    parts: List[_Part] = []
    bookings: List[dict] = []
    tax_parts: Dict[int, List[Tuple[str, float, bool]]] = {}
    sale_months = []
    rows = sorted(rows, key=lambda r: (r["date"], r["id"]))
    by_hand = [it for it in s["items"] if it["kind"] in ("price", "acq", "building")]
    # (the price stands on its own: in the calculation, by hand, in a category for it -- then "Investitionen" is what came later)
    priced_apart = bool(calc and calc.get("price")) or any(it["kind"] == "price" for it in by_hand) or any(r["amount"] < 0 and r.get("purchase") == "price" for r in rows)
    paid = any(it["kind"] == "price" for it in by_hand) or any(r["amount"] < 0 and (r.get("purchase") == "price" or (
        r.get("purchase") in OPEN and (said(r.get("text") or "") == "price" or (r.get("first") and not said(r.get("text") or ""))))) for r in rows)
    known = priced_apart or paid
    # what it cost as far as Kontor knows: what was paid by then (put_in) beside what stands by hand, or the calculation's price
    put_in = sum((money(it["amount"]) for it in by_hand), Fraction(0))
    planned = money(calc["price"]) if calc and calc.get("price") else Fraction(0)
    twice, doubt = entered(s["items"], [r for r in rows if str(r["id"]) not in txs])
    if twice:
        hints.append({"kind": "hand_same", "level": "info"})
    again = moved_on([r for r in rows if r["id"] not in twice], txs)
    for r in rows:
        at = month(r["date"][:7])
        amount = money(r["amount"])
        put_in += max(-amount, 0) if r.get("purchase") in ("price", "improvement") + OPEN and r["id"] not in twice else 0
        kind, unclear = default_kind(r.get("rel") or "", r.get("purchase") or "", r.get("text") or "")
        if r.get("purchase") in OPEN:
            # put into it, but as what? By its text; what its account began with is its price; else named as unclear -- building work
            # where the price is known, the first such payment the price where it is not
            text = r.get("text") or ""
            kind = said(text)
            back = any(w in text for w in REFUND_WORDS)
            sold = any(w in " " + text for w in SOLD_WORDS)
            unclear = kind == "acq" and (sold or any(w in text for w in UNCLEAR_WORDS))
            cost = max(put_in, planned) if known else Fraction(0)
            most = 2 * amount >= cost                    # (as much as a sale brings: at least half of what was put in)
            insured = any(w in text for w in INSURED_WORDS)
            if amount > 0 and not back and not sold and kind != "price" and (insured or any(w in text for w in GRANT_WORDS)):
                unclear, kind = insured or not kind, kind or "building"      # (given for building work or a damage: it cost less)
            elif amount > 0 and not back and sold and kind != "price":       # (sold -- the property, or an old heating out of it?)
                # (a price paid counts before a calculation's: one far off makes no sale an old heating -- it is asked about)
                kind, unclear = ("sale", not most) if 10 * amount >= (put_in if paid else cost) else (kind or "acq", True)
            elif amount > 0 and not back and kind in ("acq", "building") and known and most:
                kind, unclear = "sale", True           # (its price, through a notary or from a buyer called like a craft)
            elif amount > 0 and not kind:                # (it brought money back: sold, where it is most of what was put in -- else a refund)
                kind = "sale" if known and not back and most else "acq"
                unclear = kind == "acq"
            elif amount > 0 and back:                    # (part of the price or its costs paid back: it cost less)
                kind, unclear = ("acq" if kind in ("price", "") else kind), True
            elif not kind and r.get("first"):
                kind = "price"
            elif kind == "building" and r.get("first") and not known:      # (its account begins with it, and no price is known: hardly
                unclear = True                           # building work -- unless more was paid later: that is the price then)
                if -amount >= max(money(-x["amount"]) for x in rows if x.get("purchase") in OPEN):
                    kind, known = "price", True
            elif kind == "building" and STAGE_WORDS.search(text):
                unclear = True
            elif not kind and r.get("purchase") == "mixed" and priced_apart and not any(w in (r.get("rel") or "") for w in BOUGHT_WORDS):
                kind = "building"                        # ("Investitionen" beside a price of its own)
            elif not kind:
                kind, unclear = "building" if known else "price", True
                known = known or amount < 0
            # (one of the same kind by hand, not found among the payments: which of them counts?)
            unclear = (unclear or bool(r.get("ask")) or r["id"] in doubt or (r["purchase"] == "into" and any(
                it["kind"] == kind and (kind == "price" or abs(month(it["month"]) - at) <= HAND_MONTHS) for it in by_hand))) and r["id"] not in twice
        if kind == "price" and amount > 0:         # (a price received: the property sold, as the investment reads it -- a small part of it, or one paid back, is none)
            text = r.get("text") or ""
            # (against what was paid by then; a calculation's price counts only for less than that: one far off makes no sale a refund)
            small = not any(w in " " + text for w in SOLD_WORDS) and (any(w in text for w in REFUND_WORDS) or 10 * amount < put_in or (10 * amount < planned and amount < put_in))
            # (into an account that holds what something is worth, one for down payments: hardly what a buyer paid -- asked)
            kind, unclear = ("acq", True) if small else ("sale", unclear or (r.get("beside") == "asset" and r.get("purchase") == "price" and r["id"] not in again))
        ov = txs.get(str(r["id"]))
        eff = [(kind, amount)]
        mismatch = False
        if ov and ov.get("parts"):
            got = [(p["kind"], money(p["amount"])) for p in ov["parts"]]
            if sum(a for _, a in got) == amount and all((a > 0) == (amount > 0) for _, a in got):
                eff = got
            else:
                mismatch = True
        if any(k == "sale" and a > 0 for k, a in eff):
            sale_months.append(at)
        gross = -amount
        if ov and ov.get("net") is not None and not mismatch:      # (set for another amount: what Kontor reads instead)
            net = money(ov["net"]) * (1 if gross >= 0 else -1)
            net_given = True
        else:
            p = int(r.get("rate") or 0)
            net = gross - cents(gross * p / (100 + p)) if p else gross
            net_given = False
        entry = {"id": r["id"], "date": r["date"], "amount": float(amount), "path": r["path"], "text": r.get("text_shown") or "",
                 "default": kind, "unclear": unclear and not ov, "parts": [{"kind": k, "amount": float(a)} for k, a in eff],
                 "set": bool(ov), "net": float(cents(net)), "net_given": net_given, "mismatch": mismatch}
        for k in ("years", "life", "near"):
            if ov and ov.get(k) is not None:
                entry[k] = ov[k]
        if r["id"] in again:
            entry["again"] = again[r["id"]]["date"]    # (the day the same amount stands there once more)
        bookings.append(entry)
        if mismatch:
            hints.append({"kind": "mismatch", "ids": [r["id"]], "level": "warn"})
        tp = []
        for k, a in eff:
            c = -a
            n = c * net / gross if gross else Fraction(0)
            # where the input tax comes back, an asset costs its net amount; the VAT in it is an expense when paid (§ 9b EStG)
            ak = cents(n) if r.get("deduct") and k in CAPITAL else c
            spread_n = ov.get("years") if ov and k == "repair" else None
            if r["id"] not in twice and k != "twice":     # (else the asset by hand counts, or the payment it repeats)
                parts.append(_Part(r["id"], k, ak, n, at, "booked", r.get("name") or r["path"].split(" / ")[-1],
                                   life=(ov or {}).get("life"), years=spread_n, near=bool(ov and ov.get("near")), gross=c))
            tp.append([k, float(-ak), False])
            if ak != c:
                tp.append(["vat", float(ak - c), False])
        tax_parts[r["id"]] = tp
    for it in s["items"]:
        c = money(it["amount"])
        parts.append(_Part(None, it["kind"], c, money(it["net"]) if it.get("net") is not None else c, month(it["month"]), "hand",
                           it.get("name") or "", life=it.get("life")))

    cf = calc
    housing = s["housing"] if "housing" in s else bool(cf and cf.get("housing"))
    priced = any(p.kind == "price" for p in parts)
    from_calc = False
    if not priced and cf and cf.get("price"):
        at = month(s.get("from")) or month(cf.get("from"))
        if at is not None:
            parts.append(_Part(None, "price", money(cf["price"]), money(cf["price"]), at, "calc", ""))
            if not any(p.kind == "acq" for p in parts) and cf.get("acq"):
                parts.append(_Part(None, "acq", money(cf["acq"]), money(cf["acq"]), at, "calc", ""))
            from_calc = True
            hints.append({"kind": "from_calc", "level": "info"})
    # the transfer of benefits and burdens: yours, the calculation's, else the month the price was paid
    start = month(s.get("from")) if s.get("from") else month(cf.get("from")) if cf and cf.get("from") else None
    from_source = "set" if s.get("from") else "calc" if start is not None else ""
    if start is None:
        paid = [p.at for p in parts if p.kind in SHARED] or [p.at for p in parts if p.kind in CAPITAL]
        if paid:
            start, from_source = min(paid), "paid"
    sold = month(s.get("sold")) if s.get("sold") else (min(sale_months) if sale_months else None)
    share = exact(s["share"]) / 100 if "share" in s else exact(cf["share"]) / 100 if cf and cf.get("share") else None
    # the rate: a remaining life (appraisal) first, then yours, by the year it was finished, the calculation's -- else 2 %, named
    if "life" in s:
        rate, rate_by = Fraction(1) / exact(s["life"]), "life"
    elif "rate" in s:
        rate, rate_by = exact(s["rate"]) / 100, "set"
    elif "completed" in s:
        rate, rate_by = rate_for(s["completed"], business and not housing), "completed"
    elif cf and cf.get("life"):
        rate, rate_by = Fraction(1) / exact(cf["life"]), "calc"
    elif cf and cf.get("percent"):
        rate, rate_by = exact(cf["percent"]) / 100, "calc"
    else:
        rate, rate_by = Fraction(2, 100), "assumed"
    # § 7 Abs. 5a: a residential building -- bought, only by the end of the year it was finished
    bought_late = start is not None and "completed" in s and any(p.kind == "price" for p in parts) and start // 12 > s["completed"]
    degressive = bool(s.get("degressive")) and housing and not bought_late
    if s.get("degressive") and not degressive:
        hints.append({"kind": "degressive_off", "level": "warn"})

    last_year = max([int(y) for y in years] + [p.at // 12 for p in parts if p.at is not None] + ([start // 12] if start is not None else []) or [0])
    last = min(sold, last_year * 12 + 11) if sold is not None else last_year * 12 + 11

    # the building's base: its share of price and closing costs (paid by the end of the year of the transfer or within a year after it: from the transfer),
    # what comes later -- price or closing costs over a year after it, production costs -- in its year as if spent at its start (R 7.4 Abs. 9 S. 3 EStR),
    # never before the transfer; the land the rest
    adds: List[Tuple[int, Fraction, str, str]] = []
    land = Fraction(0)
    pool_first = Fraction(0)
    pool_later: List[_Part] = []
    no_share = False
    def later(at: int) -> int:
        return at if start is None else max(start, at // 12 * 12)
    for p in parts:
        if p.at is None:
            continue
        if p.kind in SHARED:
            # (bought is what the transfer brought, whenever it is paid (§ 9a EStDV, § 255 HGB): a rest of the price, the land
            # transfer tax or the land register paid within a year after it count from it -- later: subsequent, in its year)
            if start is not None and (p.at // 12 <= start // 12 or p.at < start + 12):
                pool_first += p.cost
            else:
                pool_later.append(p)
        elif p.kind == "land":
            land += p.cost
        elif p.kind == "building":
            adds.append((later(p.at), p.cost, p.source, "near" if p.near else "production"))
    building_first = None
    if share is None:
        no_share = bool(pool_first or pool_later)
        if no_share:
            hints.append({"kind": "no_share", "level": "warn"})
    else:
        if pool_first > 0:
            building_first = cents(pool_first * share)
            land += pool_first - building_first
            adds.insert(0, (start, building_first, "calc" if from_calc else "booked", "purchase"))
        for p in pool_later:
            b = cents(p.cost * share)
            land += p.cost - b
            adds.append((later(p.at), b, p.source, "later"))
    if rate_by == "assumed" and adds:
        hints.append({"kind": "no_rate", "level": "warn"})
    adds = [a for a in adds if a[0] is not None and a[0] <= last]
    simple = [(a[0], a[1]) for a in adds]
    if degressive:
        lin = exact(s["rate"]) / 100 if "rate" in s else rate_for(s.get("completed") or 2023)
        b_afa, b_done = _degressive(simple, last, s.get("linear_from"), lin)
        method = "degressive"
    else:
        b_afa, b_done = _linear(simple, rate, last)
        method = "linear"
    building_cost = max(sum((a[1] for a in adds), Fraction(0)), Fraction(0))

    # a refund on inventory: off the asset it was for -- the last one bought by then in the same category
    path_of = {b["id"]: b["path"] for b in bookings}
    inv = [p for p in parts if p.kind == "inventory" and p.at is not None]
    for p in sorted((p for p in inv if p.cost < 0), key=lambda p: p.at):
        same = [q for q in inv if q.cost > 0 and q.at <= p.at and q.row is not None and path_of.get(q.row) == path_of.get(p.row)]
        if same:
            q = max(same, key=lambda q: (q.at, q.row))
            q.cost, q.net, q.gross = q.cost + p.cost, q.net + p.net, q.gross + p.gross
            p.cost = Fraction(0)
    # inventory: each its own, linear over its life; small (net up to 800 €) at once
    assets = []
    inv_afa: Dict[int, Fraction] = defaultdict(Fraction)
    gwg_afa: Dict[int, Fraction] = defaultdict(Fraction)
    inv_book: Dict[int, Fraction] = defaultdict(Fraction)
    for p in parts:
        if p.kind != "inventory" or p.at is None:
            continue
        at = max(p.at, start) if start is not None else p.at
        a = {"kind": "inventory", "name": p.name, "start": month_text(at), "cost": float(cents(p.cost)), "source": p.source,
             "id": p.row, "afa": {}, "book": {}}
        if p.cost <= 0 or at > last:
            continue
        if p.net <= GWG and not p.life:
            a["kind"] = "gwg"
            gwg_afa[at // 12] += cents(p.cost)
            a["afa"][str(at // 12)] = float(cents(p.cost))
        else:
            life = exact(p.life) if p.life else Fraction(INVENTORY_YEARS)
            a["life"] = float(life)
            got, done = _linear([(at, p.cost)], 1 / life, last)
            for y, v in got.items():
                inv_afa[y] += v
                a["afa"][str(y)] = float(v)
            for y in range(at // 12, last_year + 1):
                d = done.get(y, max([v for k, v in done.items() if k <= y], default=Fraction(0)))
                a["book"][str(y)] = float(cents(p.cost) - d)
                inv_book[y] += cents(p.cost) - d
        assets.append(a)

    # upkeep spread over 2-5 years (§ 82b): equal parts, to the cent, the last one the rest; what is left in the year of a sale
    spread: Dict[int, Fraction] = defaultdict(Fraction)
    spreads = []
    for p in parts:
        if p.kind != "repair" or not p.years or p.row is None:
            continue
        if not housing or business:
            continue
        for tp in tax_parts.get(p.row, []):
            if tp[0] == "repair":
                tp[2] = True
        total, n, y0 = p.gross, int(p.years), p.at // 12
        each = cents(total / n)
        shares = {y0 + i: (each if i < n - 1 else total - each * (n - 1)) for i in range(n)}
        if sold is not None and sold // 12 < y0 + n - 1:
            end_y = max(sold // 12, y0)                 # (paid after the sale: all in its year)
            keep = {y: v for y, v in shares.items() if y < end_y}
            keep[end_y] = total - sum(keep.values())
            shares = keep
        for y, v in shares.items():
            spread[y] += v
        spreads.append({"id": p.row, "name": p.name, "cost": float(total), "years": n, "parts": {str(y): float(v) for y, v in sorted(shares.items())}})

    # acquisition-related production costs (§ 6 Abs. 1 Nr. 1a): repairs within three years of the purchase over 15 % of the
    # building's cost, without VAT -- named, moved only by your click
    near = None
    if start is not None and building_first:
        end = start + NEAR_MONTHS
        within = [p for p in parts if p.row is not None and p.at is not None and start <= p.at < end and (p.kind == "repair" or (p.kind == "building" and p.near))]
        total = sum((p.net for p in within), Fraction(0))
        limit = cents((building_first + sum((cents(p.cost * share) for p in pool_later), Fraction(0))) * NEAR)          # (of all that buying it cost)
        pending = sorted({p.row for p in within if p.kind == "repair"})
        gross_only = [b["id"] for b in bookings if b["id"] in pending and not b["net_given"]]
        near = {"limit": float(limit), "sum": float(cents(total)), "until": month_text(end - 1), "exceeded": total > limit,
                "ids": pending, "estimated": gross_only}
        if total > limit and pending:
            hints.append({"kind": "near", "ids": pending, "level": "warn", "sum": float(cents(total)), "limit": float(limit)})
    if again:
        hints.append({"kind": "again", "ids": sorted(again), "level": "warn"})
    unclear = [b["id"] for b in bookings if b["unclear"]]
    if unclear:
        hints.append({"kind": "unclear", "ids": unclear, "level": "warn"})
    if cf and not from_calc and building_first is not None and abs(float(building_first) - (cf.get("basis") or 0)) >= 1:
        hints.append({"kind": "calc_diff", "level": "warn", "register": float(building_first), "calc": cf.get("basis")})

    # the years: from the first asset's to the last asked for
    first_year = min([a[0] // 12 for a in adds] + [int(a["start"][:4]) for a in assets] + [int(k) for x in spreads for k in x["parts"]]
                     or [last_year])
    out_years = {}
    b_cost_by: Dict[int, Fraction] = defaultdict(Fraction)
    for at, a in simple:
        b_cost_by[at // 12] += a
    reached, written = Fraction(0), Fraction(0)
    for y in range(first_year, last_year + 1):
        reached += b_cost_by.get(y, 0)
        written = b_done.get(y, written)
        b = b_afa.get(y, Fraction(0))
        i, g, sp = inv_afa.get(y, Fraction(0)), gwg_afa.get(y, Fraction(0)), spread.get(y, Fraction(0))
        out_years[str(y)] = {"building": float(b), "inventory": float(i), "gwg": float(g), "afa": float(b + i + g), "spread": float(sp),
                             "building_book": float(max(reached - written, 0)), "inventory_book": float(inv_book.get(y, Fraction(0)))}
    building = {"kind": "building", "cost": float(building_cost), "method": method, "rate": float(rate * 100) if not degressive else 5.0,
                "rate_by": "degressive" if degressive else rate_by, "life": float(Fraction(1) / rate) if rate_by == "life" else None,
                "additions": [{"start": month_text(at), "cost": float(a), "source": src, "what": what} for at, a, src, what in adds],
                "afa": {str(y): float(v) for y, v in sorted(b_afa.items())}}
    return {
        "settings": {"from": month_text(start) if start is not None else None, "from_by": from_source,
                     "sold": month_text(sold) if sold is not None else None, "sold_by": "set" if s.get("sold") else "booked" if sold is not None else "",
                     "share": float(share * 100) if share is not None else None, "share_by": "set" if "share" in s else "calc" if share is not None else "",
                     "rate": float(rate * 100), "rate_by": rate_by, "housing": housing, "housing_by": "set" if "housing" in s else "calc" if cf else "",
                     "degressive": degressive, "business": business},
        "stored": {k: v for k, v in s.items() if k not in ("tx", "items")},
        "items": s["items"],
        "building": building,
        "land": float(land),
        "assets": assets,
        "spread": spreads,
        "near": near,
        "years": out_years,
        "bookings": bookings,
        "tax_parts": tax_parts,
        "deductible": {b["id"]: b["default"] in ("repair", "expense") for b in bookings},
        "hints": hints,
        "open": sum(1 for h in hints if h["level"] == "warn"),
        "own": bool(rows) or bool(s["items"]) or from_calc,
    }


def windows(reg: dict, year: int) -> List[Tuple[int, int, float]]:
    """The months of a year its AfA is for: [(first month, last month, amount)] -- the building from the transfer on (what came
    later counts from that year's start), each asset from the month it was bought, up to the month of a sale or the one it is
    written off in; a small asset (GWG) without a day of its own in its month. With at_once their sum is the year's AfA."""
    sold = month(reg["settings"].get("sold"))
    end = sold % 12 + 1 if sold is not None and sold // 12 == year else 12
    out, days = [], _days(reg)
    b = reg["building"]
    paid = sum((exact(a["cost"]) for a in b["additions"] if month(a["start"]) // 12 <= year), Fraction(0))
    done = not (reg["years"].get(str(year)) or {}).get("building_book") and b["method"] != "degressive"       # (written off by the end of this year)
    for x, starts, monthly in [(b, [a["start"] for a in b["additions"]], paid * exact(b["rate"]) / 1200 if done else 0)] \
            + [(a, [a["start"]], exact(a["cost"]) / (exact(a["life"]) * 12) if a.get("life") else 0) for a in reg["assets"]]:
        amount = x["afa"].get(str(year)) or 0.0
        if not amount or not starts or (x["kind"] == "gwg" and x["id"] in days):
            continue
        first = max(min(month(s) for s in starts), year * 12) % 12 + 1
        last = first if x["kind"] == "gwg" else end
        if monthly > 0 and x["kind"] != "gwg":           # (as many months as the amount makes, a rounded cent or two aside)
            last = min(last, first - 1 + max(math.ceil((exact(amount) - Fraction(2, 100)) / monthly), 1))
        out.append((first, max(first, last), amount))
    return out


def at_once(reg: dict, year: int) -> Dict[date, float]:
    """The small assets (GWG) of a year by the day they were paid (a payment before the transfer: its first day)."""
    out: Dict[date, float] = {}
    days = _days(reg)
    for a in reg["assets"]:
        amount = a["afa"].get(str(year)) if a["kind"] == "gwg" and a["id"] in days else None
        if amount:
            d = max(days[a["id"]], date(int(a["start"][:4]), int(a["start"][5:7]), 1))
            out[d] = out.get(d, 0.0) + amount
    return out


def _days(reg: dict) -> Dict[Any, date]:
    """The day of each booking of a register."""
    return {b["id"]: date.fromisoformat(str(b["date"])[:10]) for b in reg["bookings"] if b["id"] is not None}


def summary(reg: dict) -> dict:
    """What the dataset carries of a register (the page of the property asks for the rest): hints, AfA and spread upkeep per
    year, the building's and the land's cost, the 15 % check."""
    return {"hints": [{k: v for k, v in h.items()} for h in reg["hints"]], "open": reg["open"], "near": reg["near"], "land": reg["land"],
            "building": {k: reg["building"][k] for k in ("cost", "method", "rate", "rate_by")}, "settings": reg["settings"],
            "years": {y: {"afa": v["afa"], "spread": v["spread"]} for y, v in reg["years"].items()}}
