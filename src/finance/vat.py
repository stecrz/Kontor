"""Umsatzsteuer-Voranmeldung (USt 1 A) je Bereich, der zur Umsatzsteuer angemeldet ist (tax.vat[<Bereich>]) -- die Werte je
ELSTER-Kennzahl zum Übertragen, aus den Zahlungen des Bereichs (tax.entity_rows), dem Steuersatz je Kategorie (tax.vat_rates, sonst
Kontors Vorschlag) und dem Rechnungsdatum der Belege. Kontor rechnet nur; abgegeben wird in ELSTER, von Hand.

* Je Kategorie, was sie ist (tax.vat_rates, sonst Kontors Vorschlag): Einnahme (Umsatz) oder Ausgabe (Vorsteuer) -- vorgeschlagen
  nach dem Vorzeichen ihrer Summe -- und der Satz; eine Zahlung gegen die Richtung ist eine Erstattung bzw. Gutschrift (mindert).
* Umsätze: 19 % -> Kz 81, 7 % -> Kz 86 (je die Bemessungsgrundlage ohne Umsatzsteuer, aus dem Bruttobetrag herausgerechnet),
  steuerfrei ohne Vorsteuerabzug (§ 4 Nr. 8-29 UStG, etwa Wohnraummiete) -> Kz 48; im Monat der Zahlung (Ist-Versteuerung) bzw.
  dem früheren Monat, für den der Verwendungszweck sie nennt ("Miete Januar", am 03.02. gezahlt: Januar), sonst dem der Zahlung
  (Soll-Versteuerung: Kontor kennt nur Zahlungen; im Voraus gezahlt zählt sie im Monat der Zahlung, § 13 Abs. 1 Nr. 1 a S. 4 UStG).
* Vorsteuer mit 19 % oder 7 % -> Kz 66, im Monat des Rechnungsdatums ihres Belegs (mehrere: das späteste), ohne eines im Monat der
  Zahlung -- gezählt und gemeldet.
* Kz 81 und 86: volle Euro (die Cent abgerundet, wie ELSTER sie nimmt); die Steuer darauf rechnet ELSTER (19 % bzw. 7 %); Kz 83 =
  Umsatzsteuer - Vorsteuer.
* "ohne": weder Umsatz noch Vorsteuer (Zinsen, Darlehen, Grundsteuer, Versicherung, Hausgeld, Geld der Gesellschafter, Kaution,
  Kaufpreis); ohne Kategorie: nicht enthalten, gezählt.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

from model import Tx
from report import deposit_category, fold_text, purchase_kind

RATES = ("19", "7", "free", "none")           # a category's VAT: 19 %, 7 %, tax-free (no input tax), none (not in the return)
# what you choose for a category: its side (out: sales; in: input tax) and its rate -- or none
CHOICES = ("out:19", "out:7", "out:free", "in:19", "in:7", "none")
PERCENT = {"19": 19, "7": 7}
MODES = ("monthly", "quarterly")
BASES = ("soll", "ist")
KZ = ("81", "86", "48", "66", "83")
# Kontor's proposal for a category: what bears no VAT, by its words (folded: ä -> ae ...) -- everything else 19 %; 7 % only water
NO_VAT = ("zins", "darlehen", "tilgung", "kredit", "steuer", "finanzamt", "versicher", "hausgeld", "wohngeld", "ruecklage", "gebuehr",
          "bank", "kontofuehrung", "lohn", "gehalt", "sozialversicherung", "spende", "rundfunk", "grunderwerb", "abwasser", "kanal",
          "muell", "abfall", "strassenreinigung", "grundbesitzabgabe", "entnahme", "einlage", "ausschuett", "gesellschafter", "kaution",
          "gericht")
WITH_VAT = ("steuerberat", "notar", "makler", "verwalt")      # (a word above inside them: they bear VAT all the same)
SEVEN = ("wasser",)


def settings(config: dict, area_id: str) -> Optional[dict]:
    """The area's VAT return as you set it (tax.vat[area]) -- None: it files none."""
    v = ((config.get("tax") or {}).get("vat") or {}).get(area_id)
    if not isinstance(v, dict) or v.get("mode") not in MODES:
        return None
    return {"mode": v["mode"], "basis": v.get("basis") if v.get("basis") in BASES else "soll", "extension": v.get("extension") is True}


def proposed_rate(path: str) -> str:
    """Kontor's proposal for a category's VAT, by its words: none for what bears none, 7 % for water, else 19 %."""
    low = fold_text(path)
    if deposit_category(path) or purchase_kind(path) == "price":
        return "none"
    if any(w in low for w in WITH_VAT):
        return "19"
    if any(w in low for w in NO_VAT):
        return "none"
    return "7" if any(w in low for w in SEVEN) else "19"


def proposed_choice(path: str, brings_in: bool) -> str:
    """Kontor's proposal for a category: its side by the sign of its payments' sum, its rate by its words."""
    rate = proposed_rate(path)
    return "none" if rate == "none" else "%s:%s" % ("out" if brings_in else "in", rate)


def choice_of(path: str, chosen: dict, brings_in: bool) -> Tuple[str, str, bool]:
    """(side, rate, whether it is only Kontor's proposal) of a category -- yours (tax.vat_rates) where set. side: "out" (sales)
    or "in" (input tax); with no VAT the side its sum gives."""
    v = chosen.get(path) if isinstance(chosen, dict) else None
    proposed = v not in CHOICES
    v = proposed_choice(path, brings_in) if proposed else v
    side, rate = v.split(":") if ":" in v else ("out" if brings_in else "in", "none")
    return side, rate, proposed


def _easter(y: int) -> date:
    """Easter Sunday (the Gregorian computus, as Gauß and the "anonymous" one give it)."""
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    return date(y, month, (h + l - 7 * m + 114) % 31 + 1)


def holidays(y: int) -> set:
    """The public holidays all over Germany (a state's own ones not: the day a return is due may lie a day later there)."""
    e = _easter(y)
    return {date(y, 1, 1), e - timedelta(days=2), e + timedelta(days=1), date(y, 5, 1), e + timedelta(days=39), e + timedelta(days=50),
            date(y, 10, 3), date(y, 12, 25), date(y, 12, 26)}


def due_day(last: date, extension: bool) -> date:
    """The day a return is due: the 10th after the period ends (with the permanent extension a month later), on a Saturday, Sunday
    or public holiday the next working day (§ 18 UStG, § 108 Abs. 3 AO)."""
    n = last.year * 12 + last.month + (2 if extension else 1)          # (the month after, as months since year 0, 1-based)
    d = date((n - 1) // 12, (n - 1) % 12 + 1, 10)
    while d.weekday() >= 5 or d in holidays(d.year):
        d += timedelta(days=1)
    return d


def periods(year: int, mode: str) -> List[Tuple[str, date, date]]:
    """(key, first day, last day) of each period of the year: "2026-01" … or "2026-Q1" …"""
    out = []
    step = 3 if mode == "quarterly" else 1
    for i in range(0, 12, step):
        first = date(year, i + 1, 1)
        nxt = date(year + 1, 1, 1) if i + step == 12 else date(year, i + step + 1, 1)
        out.append(("%d-Q%d" % (year, i // 3 + 1) if step == 3 else "%d-%02d" % (year, i + 1), first, nxt - timedelta(days=1)))
    return out


def _text_month(t: Tx) -> Optional[date]:
    """The month a sale's purpose names it for, where it names one alone, before the month paid and at most two months before
    ("Miete Januar" paid on 03.02.) -- the month of the service (Soll). Paid in advance it counts in the month paid (§ 13 Abs. 1
    Nr. 1 a S. 4 UStG); the payer's name is no month ("Jan Meier", "August Schmidt")."""
    from tax import period_refs
    refs = set(period_refs("%s %s" % (t.purpose, t.booking_text), t.booking_date))
    if len(refs) != 1:
        return None
    y, m = refs.pop()
    back = (t.booking_date.year * 12 + t.booking_date.month) - (y * 12 + m)
    return date(y, m, 1) if 1 <= back <= 2 else None


def build_vat(rows: List[Tuple[Tx, str, str]], year: int, sett: dict, chosen: dict, invoices: Dict[int, List[str]], filed: dict,
              today: date) -> dict:
    """The VAT return of one area for each period of the year. rows: tax.entity_rows; chosen: tax.vat_rates (category -> rate);
    invoices: transaction id -> the invoice dates of its invoices ("": one without); filed: tax.vat_filed[area] (period -> {"at",
    "kz"}) -- the figures as they were when you marked it filed."""
    side: Dict[str, float] = {}
    for t, what, path in rows:
        if what == "cat":
            side[path] = side.get(path, 0.0) + t.amount
    plan = periods(year, sett["mode"])
    first_paid = min((t.booking_date for t, _, _ in rows), default=None)      # (before it: no return to file -- "before")
    key_of = lambda d: next((k for k, a, b in plan if a <= d <= b), None)
    per: Dict[str, dict] = {k: {"rows": [], "exact": {"81": 0.0, "86": 0.0, "48": 0.0, "66": 0.0}, "no_date": 0, "uncategorized": 0} for k, _, _ in plan}
    cats: Dict[str, dict] = {}
    for t, what, path in rows:
        if what == "interest":
            continue
        if what == "none":
            k = key_of(t.booking_date)
            if k:
                per[k]["uncategorized"] += 1
            continue
        sd, rate, proposed = choice_of(path, chosen, side[path] > 0)
        out = sd == "out"                                      # sales (else input tax)
        day, by = t.booking_date, "booking"
        if out and sett["basis"] == "soll":
            m = _text_month(t)
            if m:
                day, by = m, "text"
        elif not out:
            got = sorted(d for d in invoices.get(t.id) or [] if d)
            if got:
                day, by = date.fromisoformat(got[-1]), "invoice"
        k = key_of(day)
        if k is None:
            continue
        c = cats.setdefault(path, {"path": path, "side": "out" if out else "in", "rate": rate, "proposed": proposed, "count": 0, "amount": 0.0})
        c["count"] += 1; c["amount"] += t.amount
        if rate == "none" or (rate == "free" and not out):
            continue
        row = {"id": t.id, "date": t.booking_date.isoformat(), "day": day.isoformat(), "by": by, "name": t.name, "path": path,
               "amount": round(t.amount, 2), "rate": rate}
        if out:
            p = PERCENT.get(rate, 0)
            net = round(t.amount * 100 / (100 + p), 2)
            row.update(kz="48" if rate == "free" else "81" if rate == "19" else "86", net=net, vat=round(t.amount - net, 2))
        else:
            p = PERCENT[rate]
            vst = round(-t.amount * p / (100 + p), 2)
            row.update(kz="66", net=round(-t.amount - vst, 2), vat=vst)
            if by == "booking":
                per[k]["no_date"] += 1
        per[k]["exact"][row["kz"]] += row["net"] if row["kz"] != "66" else row["vat"]
        per[k]["rows"].append(row)
    out_periods = []
    for k, first, last in plan:
        p = per[k]
        ex = {kz: round(v, 2) for kz, v in p["exact"].items()}
        kz = {"81": int(ex["81"]), "86": int(ex["86"]), "48": int(ex["48"]), "66": ex["66"]}      # (whole euros: the cents dropped)
        tax = {"81": round(kz["81"] * 0.19, 2), "86": round(kz["86"] * 0.07, 2)}
        kz["83"] = round(tax["81"] + tax["86"] - kz["66"], 2)
        due = due_day(last, sett["extension"])
        mine = (filed or {}).get(k) if isinstance(filed, dict) else None
        was = mine.get("kz") if isinstance(mine, dict) and isinstance(mine.get("kz"), dict) else None
        changed = [n for n in KZ if was is not None and abs(float(was.get(n) or 0) - kz[n]) > 0.004]
        state = ("changed" if changed else "filed") if was is not None else "running" if today <= last else \
            "before" if first_paid is None or last < first_paid else "overdue" if today > due else "open"
        p["rows"].sort(key=lambda r: (r["day"], r["id"]))
        out_periods.append({"key": k, "from": first.isoformat(), "to": last.isoformat(), "due": due.isoformat(), "state": state,
                            "filed_at": mine.get("at", "") if was is not None else "", "filed": was, "changed": changed, "kz": kz, "tax": tax, "exact": ex,
                            "rows": p["rows"], "no_date": p["no_date"], "uncategorized": p["uncategorized"],
                            "special": sett["extension"] and sett["mode"] == "monthly" and last.month == 12})      # (Kz 39: not deducted)
    rates = sorted(({**c, "amount": round(c["amount"], 2)} for c in cats.values()), key=lambda c: (c["side"] != "out", -abs(c["amount"])))
    return {"year": year, "settings": sett, "periods": out_periods, "rates": rates}


def category_rates(rows: List[Tuple[Tx, str, str]], chosen: dict) -> List[dict]:
    """Every category of an area's payments (all years) with its side (sales or input tax) and VAT -- yours or Kontor's proposal
    (suggested) -- for the list under Konten & Regeln → Steuer."""
    got: Dict[str, dict] = {}
    for t, what, path in rows:
        if what == "cat":
            c = got.setdefault(path, {"path": path, "sum": 0.0, "count": 0})
            c["sum"] += t.amount; c["count"] += 1
    out = []
    for path, c in got.items():
        side, rate, proposed = choice_of(path, chosen, c["sum"] > 0)
        out.append({"path": path, "side": side, "rate": rate, "proposed": proposed, "suggested": proposed_choice(path, c["sum"] > 0),
                    "count": c["count"]})
    return sorted(out, key=lambda c: (c["side"] != "out", c["path"].lower()))
