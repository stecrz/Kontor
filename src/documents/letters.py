"""Letters Kontor writes for a company (an area): the Dauermietrechnung of a lease -- as a PDF (pdf_write.py) in the layout of
a business letter (DIN 5008 form B: the address in the window of a DL envelope), from the company's details as they stand on
the day it is made (Konten & Regeln -> Bereiche -> Briefkopf) and the lease (leases.py). Pure: no file, no clock (the day is
given), no network -- the service numbers, stores and links it (service.py, letter_*).

The Dauermietrechnung holds what § 14 (4) UStG asks of an invoice: the landlord's and the tenant's full name and address, the
landlord's tax number or VAT ID, the day it is made, a number given once, what is let (the units, the property) and for when
(each calendar month from the month named, until a new one replaces it -- with the payment of the month it is that month's
invoice, UStAE 14.5 (17)), the amounts without tax by rate, the rate and the tax -- or, without the option, that the letting is
free of tax (§ 4 Nr. 12 a UStG)."""
from __future__ import annotations

import re
from datetime import date
from typing import Dict, List, Optional

import leases
import pdf_write as P

MONTHS_DE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
FIELDS = ("name", "short", "street", "zip", "city", "register", "management", "tax_number", "vat_id", "bank", "iban", "bic", "email",
          "phone", "prefix", "signature")
PREVIEW = "VORSCHAU – keine Rechnung"                   # the number a preview shows (none given)
NEEDED = ("name", "street", "zip", "city")                   # ... and a tax number or a VAT ID (§ 14 (4) Nr. 2 UStG)


def company(raw) -> Dict[str, str]:
    """The details of a company as kept (Bereiche -> Briefkopf): every field a line of text, nothing else."""
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for f in FIELDS:
        v = raw.get(f)
        out[f] = " ".join(str(v).split())[:200] if isinstance(v, (str, int, float)) and not isinstance(v, bool) else ""
    out["prefix"] = re.sub(r"[^A-Z0-9-]+", "", out["prefix"].upper())[:12]          # (only what the PDF's font prints: A-Z, 0-9, "-")
    return out


def missing(c: Dict[str, str]) -> List[str]:
    """What an invoice needs and the company's details lack (the fields' names); empty: it can be made."""
    out = [f for f in NEEDED if not c.get(f)]
    if not c.get("tax_number") and not c.get("vat_id"):
        out.append("tax_number")
    return out


def number(prefix: str, year: int, n: int) -> str:
    """The invoice's number: <prefix>-<year>-<n> (n at least two digits), e.g. MV-2027-03; without a prefix <year>-<n>."""
    core = "%d-%02d" % (year, n)
    return "%s-%s" % (prefix, core) if prefix else core


def next_number(prefix: str, year: int, issued: List[str]) -> str:
    """The next number of the year: one more than the highest given in that year with this prefix -- never one given before."""
    head = number(prefix, year, 0).rsplit("-", 1)[0] + "-"
    taken = [int(x[len(head):]) for x in issued if isinstance(x, str) and x.startswith(head) and x[len(head):].isdigit()]
    return number(prefix, year, max(taken, default=0) + 1)


def euro(v: float) -> str:
    """1234.5 -> 1.234,50 EUR"""
    s = "%.2f" % abs(v)
    whole, frac = s.split(".")
    groups = []
    while whole:
        groups.insert(0, whole[-3:]); whole = whole[:-3]
    return ("-" if v < 0 else "") + ".".join(groups) + "," + frac + " EUR"


def day_de(d: date) -> str:
    return "%d. %s %d" % (d.day, MONTHS_DE[d.month - 1], d.year)


def month_de(m: str) -> str:
    k = leases.month_key(m)
    return "%s %d" % (MONTHS_DE[k % 12], k // 12)


def _percent(v: float) -> str:
    return ("%.2f" % v).rstrip("0").rstrip(".").replace(".", ",") + " %"


def invoice_lines(lease: dict, month: str) -> Dict[str, object]:
    """The amounts of the Dauermietrechnung from month on: each part of the rent without tax, the sum, the tax and the total --
    the same as the lease asks each month (leases.rent_in, to the cent)."""
    if not isinstance(month, str) or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise ValueError("month")
    r = leases.rent_in(lease, month)
    if r is None:
        raise ValueError("month")
    rows = [(k, r[k]) for k in leases.PARTS if r[k] or k == "net"]
    return {"rows": rows, "net": r["total_net"], "vat": r["vat"], "gross": r["gross"], "rate": lease["vat_rate"] if lease["vat"] == "taxable" else 0,
            "taxable": lease["vat"] == "taxable", "from": r["from"]}


REASONS = {"index": "Anpassung an den Verbraucherpreisindex", "step": "Staffelmiete", "agreement": "geänderte Vereinbarung",
           "utilities": "geänderte Vorauszahlung", "change": "geänderte Beträge", "start": ""}
SAID = (("net", "total_net"), ("vat", "vat"), ("gross", "gross"))     # what the last one states (as kept) -- what the lease asks now


def proposal(lease: dict, today: date, last=None) -> Optional[str]:
    """The month a new Dauermietrechnung of the lease is due from: without one so far, this month (or the lease's start, if
    later); after the last one (its first month, or its record {month, net, vat, gross}), the first change of the rent after
    it that starts within three months -- or, where its amounts are no longer what the lease asks (an amount or the tax
    changed in the stage it names), its own month or this one, whichever is later. None when the last one still holds."""
    now = leases.month_key("%04d-%02d" % (today.year, today.month))
    if lease.get("end") and leases.month_key(lease["end"]) < now:
        return None
    if not last:
        return leases.month_of(max(now, leases.month_key(lease["start"])))
    said = last if isinstance(last, dict) else {"month": last}
    lm = leases.month_key(str(said.get("month") or ""))
    later = [leases.month_key(r["from"]) for r in lease["rents"] if leases.month_key(r["from"]) > lm]
    soon = [k for k in later if k <= now + 3]
    if soon:
        return leases.month_of(min(soon))
    if all(isinstance(said.get(k), (int, float)) and not isinstance(said.get(k), bool) for k, _ in SAID):
        at = leases.month_of(max(lm, now))
        r = leases.rent_in(lease, at)
        if r is not None and any(abs(round(float(said[k]), 2) - round(r[w], 2)) >= 0.005 for k, w in SAID):
            return at
    return None


def reason_key(lease: dict, month: str) -> str:
    """Why a new one replaces the last (a key of REASONS): the reason of the rent stage that begins in month -- none begins
    then, or it names none: "change" (the amounts changed)."""
    r = next((x for x in lease["rents"] if x["from"] == month), None)
    k = (r or {}).get("reason") or ""
    return k if k in REASONS and k != "start" else "change"


def reason(lease: dict, month: str) -> str:
    """... in words, as the invoice names it."""
    return REASONS[reason_key(lease, month)]


WINDOW = 85 * P.MM                                           # the address window (DIN 5008)
MOST_LINES = 6                                               # ... its lines for the recipient


def recipient(lease: dict) -> List[str]:
    """The lines of the recipient (§ 14 (4) Nr. 1 UStG: the tenant's full name and address), each within the window --
    ValueError("recipient") without a tenant or an address, or when they need more lines than the window holds."""
    rows = [str(lease.get("tenant") or "").strip()] + [x.strip() for x in str(lease.get("address") or "").replace(",", "\n").split("\n") if x.strip()]
    if not rows[0] or len(rows) < 2:
        raise ValueError("recipient")
    out = [ln for r in rows for ln in P.wrap(r, WINDOW, 10)]
    if len(out) > MOST_LINES:
        raise ValueError("recipient")
    return out


LABELS = {"net": "Miete", "utilities": "Betriebskostenvorauszahlung", "heating": "Heizkostenvorauszahlung", "other": "Sonstiges"}


def rent_invoice(c: Dict[str, str], lease: dict, prop: dict, month: str, no: str, made: date, replaces: Optional[dict] = None) -> bytes:
    """The Dauermietrechnung of the lease from month on, number no, made on the day made -- replacing an earlier one where
    given ({number, date: YYYY-MM-DD, reason}). ValueError when the company's details lack what an invoice needs or the
    lease has no rent in that month."""
    if missing(c):
        raise ValueError("company")
    amounts = invoice_lines(lease, month)
    to = recipient(lease)
    w = P.Writer(title="Dauerrechnung %s" % no, author=c["name"], subject=lease.get("tenant") or "",
                 created=made.strftime("%Y%m%d") + "000000")
    L, R = 25 * P.MM, P.PAGE_W - 20 * P.MM

    bank = [x for x in ("Bankverbindung:", c["bank"], "IBAN: " + _iban(c["iban"]), ("BIC: " + c["bic"]) if c["bic"] else "") if x] if c["iban"] else []
    reach = [x for x in (c["phone"], c["email"]) if x]
    side = min(max([P.width(x, 7.5) for x in bank + reach + ["Seite 99 von 99"]]), (R - L) / 3 - 6)   # the outer columns as wide as
    col = R - L - 2 * side - 24                                  # their lines (at most a third), the middle one the rest -- each line
    cols = lambda items, w: [ln for x in items if x for ln in P.wrap(x, w, 7.5)]          # within its own, wrapped: never cut
    left, contact = cols(bank, side), cols(reach, side)
    mid = cols((c["name"], "%s · %s %s" % (c["street"], c["zip"], c["city"]), c["register"], c["management"],     # (§ 14 (4) Nr. 1, 2 UStG;
                ("Steuernummer: " + c["tax_number"]) if c["tax_number"] else "", ("USt-IdNr.: " + c["vat_id"]) if c["vat_id"] else ""), col)  # § 35a GmbHG)
    rows = max(len(left), len(mid), len(contact) + 1)
    y0 = 11.5 * P.MM + 10 * (rows - 1)                           # the footer's first line: as high as its longest column needs

    def footer(p: P.Page, n: int, total: int) -> None:
        p.line(L, y0 + 11, R, y0 + 11, 0.3, 0.6)
        for i, t in enumerate(left):
            p.text(L, y0 - 10 * i, t, 7.5)
        for i, t in enumerate(mid):
            p.text((L + R) / 2, y0 - 10 * i, t, 7.5, align="center")
        p.text(R, y0, "Seite %d von %d" % (n, total), 7.5, align="right")
        for i, t in enumerate(contact):
            p.text(R, y0 - 10 * (i + 1), t, 7.5, align="right")

    f = P.Flow(w, left=L, right=20 * P.MM, top=25 * P.MM, bottom=y0 + 11 + 12 * P.MM, first_top=15 * P.MM, footer=footer)
    f.para(P.fit(c["short"] or c["name"], R - L, 20), 20, False, "center", after=6)   # (one line: the full name stands below)
    f.y = P.PAGE_H - 45 * P.MM                                   # DIN 5008 B: the return line, then the address, in the window
    f.para(P.fit("%s · %s · %s %s" % (c["name"], c["street"], c["zip"], c["city"]), WINDOW, 7), 7, after=4)   # (one line, the window's width)
    for ln in to:
        f.para(ln, 10)
    f.y = P.PAGE_H - 98 * P.MM
    f.para("%s, %s" % (c["city"], day_de(made)), 10, align="right", after=14)
    f.para("Dauerrechnung Nr. %s" % no, 13, True, after=8)
    units = ", ".join(u["name"] for u in lease.get("units") or [] if u.get("name"))
    ref = ["Bezug: Mietvertrag" + (" " + lease["contract"] if lease.get("contract") else "") + (" (Beginn %s)" % month_de(lease["start"]))]
    if prop.get("address") or prop.get("name"):
        ref.append("Objekt: " + (prop.get("address") or prop.get("name")))
    if units:
        ref.append("Mieteinheiten: " + units)
    for t in ref:
        f.para(t, 10)
    f.space(12)
    f.para("Sehr geehrte Damen und Herren,", 10, after=8)
    f.para("gemäß dem oben genannten Mietvertrag stellen wir Ihnen ab %s monatlich wiederkehrend, jeweils für den Kalendermonat "
           "(Leistungszeitraum), folgende Beträge in Rechnung:" % month_de(month), 10, after=10)
    col = (R - L) * 0.62, (R - L) * 0.38
    for k, v in amounts["rows"]:
        f.row([(LABELS[k] + (" (netto)" if amounts["taxable"] else ""), col[0], "left", False), (euro(v), col[1], "right", False)])
    if amounts["taxable"]:
        f.row([("Zwischensumme (netto)", col[0], "left", False), (euro(amounts["net"]), col[1], "right", False)], rule=0.4)
        f.row([("zuzüglich Umsatzsteuer %s" % _percent(amounts["rate"]), col[0], "left", False), (euro(amounts["vat"]), col[1], "right", False)])
        f.row([("Gesamtbetrag (brutto) monatlich", col[0], "left", True), (euro(amounts["gross"]), col[1], "right", True)], rule=0.8, after=10)
        f.para("Der Vermieter hat nach § 9 UStG auf die Steuerbefreiung der Vermietung verzichtet.", 10, after=6)
    else:
        f.row([("Gesamtbetrag monatlich", col[0], "left", True), (euro(amounts["gross"]), col[1], "right", True)], rule=0.8, after=10)
        f.para("Die Vermietung ist nach § 4 Nr. 12 Buchstabe a UStG von der Umsatzsteuer befreit.", 10, after=6)
    f.para("Diese Dauerrechnung gilt ab dem %s für die monatlichen Leistungszeiträume, bis eine geänderte Dauerrechnung sie ersetzt. "
           "Zusammen mit dem Zahlungsbeleg des Monats ist sie die Rechnung für diesen Monat." % leases.first_day(month).strftime("%d.%m.%Y"), 10, after=6)
    due = "bis zum %d. %s eines Monats" % (lease.get("due_day") or 3, "Werktag" if lease.get("due_workday", True) else "Tag")
    pay = "Die Miete ist %s %s auf das unten genannte Konto zu zahlen." % (due, "im Voraus" if lease.get("in_advance", True) else "für den Vormonat")
    f.para(pay if c["iban"] else pay.replace(" auf das unten genannte Konto", ""), 10, after=6)
    if replaces:
        f.para("Sie ersetzt die Dauerrechnung Nr. %s vom %s%s." % (replaces.get("number") or "", _dmy(replaces.get("date") or ""),
                                                                   (" (%s)" % replaces["reason"]) if replaces.get("reason") else ""), 10, after=6)
    f.space(10)
    sign = P.wrap(c["signature"] or c["name"], f.measure, 10)
    f.room(13 + 22 + 13 * len(sign))                            # (the greeting never apart from who signs)
    f.para("Mit freundlichen Grüßen", 10, after=22)
    f.para(c["signature"] or c["name"], 10)
    return f.finish()


def _iban(s: str) -> str:
    s = "".join(s.split()).upper()
    return " ".join(s[i:i + 4] for i in range(0, len(s), 4))


def _dmy(d: str) -> str:
    try:
        return date.fromisoformat(d).strftime("%d.%m.%Y")
    except ValueError:
        return d
