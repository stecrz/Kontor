"""Letters Kontor writes for a company (an area) -- as PDFs (pdf_write.py) on one template (Letter): a business letter after
DIN 5008 form B (the address in the window of a DL envelope, fold and punch marks), the company's logo centred between two thin
rules, below it the return line, on the right place and date; a bold subject, a block of references, the text, a table of
amounts (right-aligned, a rule over the subtotal, the total ruled twice beneath), greeting and signature; at the foot of each page
three columns over a rule in the company's colour: bank | company, register, tax number | "Seite x von y". The details are the
company's as they stand on the day a letter is made (Konten & Regeln -> Bereiche -> Briefkopf); a letter made stays as it was.
Pure: no file, no clock (the day is given), no network -- the service reads the logo and the font, numbers, stores and links
(service.py, letter_*).

The Dauermietrechnung of a lease (leases.py) holds what § 14 (4) UStG asks of an invoice: the landlord's and the tenant's full
name and address, the landlord's tax number or VAT ID, the day it is made, a number given once, what is let (the units, the
property) and for when (each calendar month from the month named, until a new one replaces it -- with the payment of the month
it is that month's invoice, UStAE 14.5 (17)), the amounts without tax by rate, the rate and the tax -- or, without the option,
that the letting is free of tax (§ 4 Nr. 12 a UStG). With tax it is an "E-Rechnung" as well: the same figures as XML in the PDF
(einvoice.py), once a number is given (a preview is no invoice). A letter of made-up content shows how the company's letters look (sample)."""
from __future__ import annotations

import calendar
import re
from datetime import date
from typing import Dict, List, Optional, Tuple

import einvoice
import leases
import pdf_write as P
import vat
from service_charges import NAMES as NAMES_SC
from model import cents

MONTHS_DE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
FIELDS = ("name", "short", "street", "zip", "city", "register", "management", "tax_number", "vat_id", "bank", "iban", "bic", "email",
          "phone", "prefix", "signature", "account", "logo", "place", "closing", "color")
DEFAULT_COLOR = "#1f4e79"                                    # the rule over the footer where the company names no colour
GREETING = "Mit freundlichen Grüßen"
PREVIEW = "VORSCHAU – keine Rechnung"                   # the number a preview shows (none given)
PREVIEW_SC = "VORSCHAU – keine Abrechnung"
NEEDED = ("name", "street", "zip", "city")                   # ... and a tax number or a VAT ID (§ 14 (4) Nr. 2 UStG)


def company(raw) -> Dict[str, str]:
    """The details of a company as kept (Bereiche -> Briefkopf): every field a line of text, nothing else."""
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for f in FIELDS:
        v = raw.get(f)
        out[f] = " ".join(str(v).split())[:200] if isinstance(v, (str, int, float)) and not isinstance(v, bool) else ""
    out["prefix"] = re.sub(r"[^A-Z0-9-]+", "", out["prefix"].upper())[:12]          # (only what the PDF's font prints: A-Z, 0-9, "-")
    out["color"] = out["color"].lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", out["color"]) else ""
    logo = raw.get("logo")                                       # (a path on this Mac, as chosen there: kept as it is, within reason)
    out["logo"] = logo.strip() if isinstance(logo, str) and len(logo.strip()) <= 1024 and not re.search(r"[\x00-\x1f\x7f]", logo) else ""
    return out


def company_now(raw, ledger=None) -> Dict[str, str]:
    """The details as a letter made now takes them: the bank from the account chosen in MoneyMoney (IBAN, and BIC where
    MoneyMoney holds one) as read now -- as typed where none is chosen or its UUID is not found (never another account by its
    name: a tenant would pay into it). The bank's name stays as typed (MoneyMoney names none)."""
    comp = company(raw)
    if comp["account"] and ledger is not None:
        uid = comp["account"].split("|", 1)[0].strip()          # (by its UUID only -- never another account of the same name)
        a = ledger.accounts.get(uid.lower()) or ledger.accounts.get(uid) or ledger.accounts.get(uid.upper())
        if a is not None and not a.group and a.iban:
            comp["iban"] = "".join(a.iban.split()).upper()
            bic = (a.bank_code or "").strip().upper()
            if re.fullmatch(r"[A-Z]{6}[A-Z0-9]{2}(?:[A-Z0-9]{3})?", bic):
                comp["bic"] = bic
    return comp


def ibans(config: dict, ledger=None) -> Dict[str, str]:
    """The account each area's letters name, by the area's id ("" where none)."""
    return {str(b.get("id")): company_now(b.get("letterhead"), ledger)["iban"] for b in (config or {}).get("areas") or [] if isinstance(b, dict)}


def missing(c: Dict[str, str], invoice: bool = True) -> List[str]:
    """What an invoice (else a letter: name and address) needs and the company's details lack (the fields' names); empty: it
    can be made."""
    out = [f for f in NEEDED if not c.get(f)]
    if invoice and not c.get("tax_number") and not c.get("vat_id"):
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


def recipient(lease: dict, font=None) -> List[str]:
    """The lines of the recipient (§ 14 (4) Nr. 1 UStG: the tenant's full name and address), each within the window --
    ValueError("recipient") without a tenant or an address, or when they need more lines than the window holds."""
    rows = [str(lease.get("tenant") or "").strip()] + [x.strip() for x in str(lease.get("address") or "").replace(",", "\n").split("\n") if x.strip()]
    if not rows[0] or len(rows) < 2:
        raise ValueError("recipient")
    return window(rows, font)


def window(rows: List[str], font=None) -> List[str]:
    """Lines of an address as the window holds them (each wrapped within its width) -- ValueError("recipient") past six."""
    out = [ln for r in rows for ln in P.wrap(r, WINDOW, 10, font=font)]
    if len(out) > MOST_LINES:
        raise ValueError("recipient")
    return out


LABELS = {"net": "Miete", "utilities": "Betriebskostenvorauszahlung", "heating": "Heizkostenvorauszahlung", "other": "Sonstiges"}

# -- the template ------------------------------------------------------------------------------------------------------------
LEFT, RIGHT = 25 * P.MM, 20 * P.MM                           # the margins (DIN 5008: text from 25 mm, at least 20 mm on the right)
FOOT = 7.5                                                   # the footer's size
FOOT_SIZES = (FOOT, 7, 6.5, 6, 5.5)                          # (smaller where it would take more lines than)
FOOT_LINES = 9


class Letter:
    """A letter of the company c, made on the day made: its parts in the order called -- address, date_line, title, refs, para,
    table, closing -- then finish() for the PDF. fonts: (regular, bold) as pdf_write takes them (Helvetica where none); logo: a
    pdf_write.Image (none: the short name in its place)."""

    def __init__(self, c: Dict[str, str], made: date, title: str, subject: str = "", fonts=None, logo=None) -> None:
        self.c, self.made, self.logo = c, made, logo
        self.w = P.Writer(title=title, author=c["name"], subject=subject, created=made.strftime("%Y%m%d") + "000000", fonts=fonts)
        self.fonts = self.w.fonts
        self.color = c.get("color") or DEFAULT_COLOR
        L, R = LEFT, P.PAGE_W - RIGHT
        self.L, self.R = L, R
        reg = self.fonts[0]
        bank = [x for x in ("Bankverbindung:", c["bank"], "IBAN: " + _iban(c["iban"]), ("BIC: " + c["bic"]) if c["bic"] else "") if x] if c["iban"] else []
        reach = [x for x in (c["phone"], c["email"]) if x]
        mid = (c["name"], "%s · %s %s" % (c["street"], c["zip"], c["city"]), c["register"], c["management"],     # (§ 14 (4) Nr. 1, 2 UStG;
               ("Steuernummer: " + c["tax_number"]) if c["tax_number"] else "", ("USt-IdNr.: " + c["vat_id"]) if c["vat_id"] else "")  # § 35a GmbHG)
        for size in FOOT_SIZES:                                      # the footer in its size where it fits in its lines, else smaller
            side = min(max([reg.width(x, size) for x in bank + reach + ["Seite 99 von 99"]]), (R - L) / 3 - 6)   # the outer columns as
            col = R - L - 2 * side - 24                              # wide as their lines (at most a third), the middle one the rest --
            cols = lambda items, w: [ln for x in items if x for ln in P.wrap(x, w, size, font=reg)]   # each line within its own, wrapped
            left, middle, contact = cols(bank, side), cols(mid, col), cols(reach, side)
            if max(len(left), len(middle), len(contact) + 1) <= FOOT_LINES:
                break
        self.left, self.mid, self.contact = left, middle, contact     # (never cut: what § 14 asks stands whole)
        self.foot, self.side, self.lead = size, side, size * 4 / 3
        rows = max(len(self.left), len(self.mid), len(self.contact) + 1)
        self.y0 = 11.5 * P.MM + self.lead * (rows - 1)               # the footer's first line: as high as its longest column needs
        self.f = P.Flow(self.w, left=L, right=RIGHT, top=25 * P.MM, bottom=self.y0 + 11 + 12 * P.MM, first_top=110 * P.MM,
                        header=self._head, footer=self._foot)

    def width(self, s: str, size: float, bold: bool = False) -> float:
        return self.fonts[1 if bold else 0].width(s, size)

    def _at(self, mm: float) -> float:
        """A height given from the top of the page (mm) in points from its foot."""
        return P.PAGE_H - mm * P.MM

    def _head(self, p: P.Page, n: int) -> None:
        if n != 1:
            return
        for mm, long in ((105, False), (148.5, True), (210, False)):          # fold marks and the punch mark (DIN 5008 B)
            p.line(4 * P.MM, self._at(mm), (10 if long else 8) * P.MM, self._at(mm), 0.3, 0.55)
        p.line(self.L, self._at(12), self.R, self._at(12), 0.4, color=self.color)     # the logo between two thin rules
        p.line(self.L, self._at(38), self.R, self._at(38), 0.4, color=self.color)
        if self.logo is not None:
            most_w, most_h = 80 * P.MM, 22 * P.MM
            k = min(most_w / self.logo.w, most_h / self.logo.h)
            w, h = self.logo.w * k, self.logo.h * k
            p.image(self.logo, (self.L + self.R - w) / 2, self._at(25) - h / 2, w, h)
        else:
            p.text((self.L + self.R) / 2, self._at(25) - 7, P.fit(self.c["short"] or self.c["name"], self.R - self.L, 20, font=self.fonts[0]), 20,
                   align="center")                                  # (one line: the full name stands below)

    def _foot(self, p: P.Page, n: int, total: int) -> None:
        L, R, y0, size, lead = self.L, self.R, self.y0, self.foot, self.lead
        p.line(L, y0 + 11, R, y0 + 11, 0.8, color=self.color)
        for i, t in enumerate(self.left):
            p.text(L, y0 - lead * i, t, size)
        for i, t in enumerate(self.mid):
            p.text((L + R) / 2, y0 - lead * i, t, size, align="center")
        page = "Seite %d von %d" % (n, total)
        p.text(R, y0, page, min(size, size * self.side / max(self.fonts[0].width(page, size), 0.01)), align="right")   # (within its column)
        for i, t in enumerate(self.contact):
            p.text(R, y0 - lead * (i + 1), t, size, align="right")

    def address(self, lines: List[str]) -> None:
        """The return line and the recipient in the window (DIN 5008 B: the zone for notes 45-62.7 mm, the address up to 90 mm).
        ValueError("recipient") past six lines."""
        c, p = self.c, self.f.pages[0]
        rows = window(lines, self.fonts[0])
        p.text(self.L, self._at(61), P.fit("%s · %s · %s %s" % (c["name"], c["street"], c["zip"], c["city"]), WINDOW, 7, font=self.fonts[0]), 7)
        for i, ln in enumerate(rows):
            p.text(self.L, self._at(66.2) - 12 * i, ln, 10)

    def date_line(self) -> None:
        """Place and day on the right, on the line of the references (DIN 5008 B: 98.5 mm) -- the text follows below it."""
        self.f.y = self._at(98.5) + 10
        self.f.para("%s, %s" % (self.c.get("place") or self.c["city"], day_de(self.made)), 10, align="right", after=14)

    def title(self, s: str) -> None:
        self.f.para(s, 12, True, after=8)

    def refs(self, items: List[Tuple[str, str]]) -> None:
        """The references, one a line: "label: what it names" (those naming nothing left out)."""
        items = [(k, v) for k, v in items if v]
        for k, v in items:
            self.f.para("%s: %s" % (k, v), 10)
        if items:
            self.f.space(12)

    def para(self, s: str, after: float = 6) -> None:
        self.f.para(s, 10, after=after)

    def table(self, cols: List[Tuple[str, float, str]], rows: List[Tuple[List[str], str]]) -> None:
        """A table across the measure: cols (heading, share of the width, "left"|"right"); rows (cells, kind) -- "row", "subtotal"
        (a rule above), "total" (bold, a rule above, two beneath). Headings bold over a rule, where any is given."""
        widths = [self.f.measure * share for _, share, _ in cols]
        if any(h for h, _, _ in cols):
            self.f.row([(h, w, al, True) for (h, _, al), w in zip(cols, widths)])
            self.f.page.line(self.L, self.f.y + 1, self.L + sum(widths), self.f.y + 1, 0.4)
            self.f.space(2)
        for cells, kind in rows:
            bold = kind == "total"
            cells_ = [(t, w, al, bold) for t, (_, _, al), w in zip(cells, cols, widths)]
            if kind == "total":
                self.f.room(13 * max(len(P.wrap(t, max(w - 4, 1), 10, True, self.fonts[1])) for t, w, _, _ in cells_) + 10)
            self.f.row(cells_, rule={"subtotal": 0.4, "total": 0.6}.get(kind, 0.0))
            if kind == "total":
                y = self.f.y - 0.5
                for dy in (0.0, 1.8):
                    self.f.page.line(self.L, y - dy, self.L + sum(widths), y - dy, 0.4)
                self.f.y -= 3
        self.f.space(10)

    def amounts(self, rows: List[Tuple[str, float, str]]) -> None:
        """A table of amounts: (what, amount, kind) -- the amounts right-aligned in euros."""
        self.table([("", 0.62, "left"), ("", 0.38, "right")], [([k, euro(v)], kind) for k, v, kind in rows])

    def closing(self) -> None:
        """Greeting and signature -- never on a page apart."""
        sign = P.wrap(self.c["signature"] or self.c["name"], self.f.measure, 10, font=self.fonts[0])
        self.f.space(10)
        self.f.room(13 + 22 + 13 * len(sign))
        self.f.para(self.c.get("closing") or GREETING, 10, after=22)
        self.f.para(self.c["signature"] or self.c["name"], 10)

    def finish(self) -> bytes:
        return self.f.finish()


def e_invoice(c: Dict[str, str], lease: dict) -> Optional[List[str]]:
    """Does the lease's Dauermietrechnung carry its figures as XML too (einvoice.py)? None: a letting free of tax needs none; else
    what is missing for it, named -- empty: it does."""
    return einvoice.missing(c, lease) if lease["vat"] == "taxable" else None


def statement_e_invoice(c: Dict[str, str], lease: dict, row: dict) -> Optional[List[str]]:
    """The same for its service charge statement (row: its part of it) -- one without a single cost has no line, and an invoice
    needs one: none then."""
    return e_invoice(c, lease) if row["taxable"] and row["lines"] else None


def rent_invoice(c: Dict[str, str], lease: dict, prop: dict, month: str, no: str, made: date, replaces: Optional[dict] = None,
                 fonts=None, logo=None) -> bytes:
    """The Dauermietrechnung of the lease from month on, number no, made on the day made -- replacing an earlier one where
    given ({number, date: YYYY-MM-DD, reason}); with tax and everything it needs (e_invoice), the same as XML goes along in it.
    ValueError when the company's details lack what an invoice needs or the lease has no rent in that month."""
    if missing(c):
        raise ValueError("company")
    amounts = invoice_lines(lease, month)
    structured = e_invoice(c, lease) == []
    to = recipient(lease, P.HELVETICA[0] if fonts is None else fonts[0])
    let = Letter(c, made, "Dauerrechnung %s" % no, lease.get("tenant") or "", fonts, logo)
    let.address(to)
    let.date_line()
    let.title("Dauerrechnung Nr. %s" % no)
    units = ", ".join(u["name"] for u in lease.get("units") or [] if u.get("name"))
    let.refs([("Bezug", "Mietvertrag" + (" " + lease["contract"] if lease.get("contract") else "") + " (Beginn %s)" % month_de(lease["start"])),
              ("Objekt", prop.get("address") or prop.get("name") or ""), ("Mieteinheiten", units),
              ("E-Rechnung", "%s nach %s, in dieser Datei als %s" % (einvoice.FORMAT, einvoice.LEVEL, einvoice.NAME) if structured else "")])
    let.para("Sehr geehrte Damen und Herren,", after=8)
    let.para("gemäß dem oben genannten Mietvertrag stellen wir Ihnen ab %s monatlich wiederkehrend, jeweils für den Kalendermonat "
             "(Leistungszeitraum), folgende Beträge in Rechnung:" % month_de(month), after=10)
    rows = [(LABELS[k] + (" (netto)" if amounts["taxable"] else ""), v, "row") for k, v in amounts["rows"]]
    if amounts["taxable"]:
        rows += [("Zwischensumme (netto)", amounts["net"], "subtotal"), ("zuzüglich Umsatzsteuer %s" % _percent(amounts["rate"]), amounts["vat"], "row"),
                 ("Gesamtbetrag (brutto) monatlich", amounts["gross"], "total")]
    else:
        rows.append(("Gesamtbetrag monatlich", amounts["gross"], "total"))
    let.amounts(rows)
    notes = ["Der Vermieter hat nach § 9 UStG auf die Steuerbefreiung der Vermietung verzichtet." if amounts["taxable"] else
             "Die Vermietung ist nach § 4 Nr. 12 Buchstabe a UStG von der Umsatzsteuer befreit.",
             "Diese Dauerrechnung gilt ab dem %s für die monatlichen Leistungszeiträume, bis eine geänderte Dauerrechnung sie ersetzt. "
             "Zusammen mit dem Zahlungsbeleg des Monats ist sie die Rechnung für diesen Monat." % leases.first_day(month).strftime("%d.%m.%Y")]
    for x in notes:
        let.para(x)
    due = "bis zum %d. %s eines Monats" % (lease.get("due_day") or 3, "Werktag" if lease.get("due_workday", True) else "Tag")
    pay = "Die Miete ist %s %s auf das unten genannte Konto zu zahlen." % (due, "im Voraus" if lease.get("in_advance", True) else "für den Vormonat")
    pay = pay if c["iban"] else pay.replace(" auf das unten genannte Konto", "")
    let.para(pay)
    if replaces:
        old = "die Dauerrechnung Nr. %s vom %s%s." % (replaces.get("number") or "", _dmy(replaces.get("date") or ""),
                                                      (" (%s)" % replaces["reason"]) if replaces.get("reason") else "")
        let.para("Sie ersetzt " + old)
        notes.append("Diese Dauerrechnung ersetzt " + old)
    if structured and no != PREVIEW:                                  # (a preview shows the line, it carries nothing)
        about = " · ".join(x for x in (units, prop.get("address") or prop.get("name") or "") if x)
        let.w.attach(einvoice.NAME, einvoice.rent_invoice(c, lease, amounts, month, no, made, leases.due_date(lease, month, vat.holidays),
                                                          ["Dauerrechnung über die monatliche Miete ab %s" % month_de(month)] + notes, LABELS, about, pay),
                     "text/xml", "E-Rechnung (%s, %s)" % (einvoice.FORMAT, einvoice.LEVEL), einvoice.metadata())
    let.closing()
    return let.finish()


# -- the service charge statement of a lease (service_charges.py) ------------------------------------------------------------
def _de(v: Optional[float], dec: int = 2) -> str:
    """1234.5 -> 1.234,50 (dec 2); a quantity with as many places as it has (80 -> 80, 12.5 -> 12,5)."""
    if v is None:
        return "–"
    s = ("%.*f" % (dec, abs(v))) if dec else ("%.4f" % abs(v)).rstrip("0").rstrip(".")
    whole, _, frac = s.partition(".")
    groups = []
    while whole:
        groups.insert(0, whole[-3:]); whole = whole[:-3]
    return ("-" if v < 0 else "") + ".".join(groups) + ("," + frac if frac else "")


def _dm(m: str, end: bool = False) -> str:
    """The first (end: the last) day of a month, DD.MM.YYYY."""
    k = leases.month_key(m)
    y, mo = k // 12, k % 12 + 1
    if end:
        return "%02d.%02d.%d" % (calendar.monthrange(y, mo)[1], mo, y)
    return "01.%02d.%d" % (mo, y)


UNIT = {"area": "m²", "units": "", "persons": ""}


def statement_advance(lease: dict, st: dict, made: date) -> Optional[dict]:
    """The new advance the lease holds after the period (a stage "utilities" from a month after it, not before the month the
    statement is made) and the one before it -- what the statement announces; None where there is none."""
    end = leases.month_key(st["to"])
    now = made.year * 12 + made.month - 1
    new = [r for r in lease.get("rents") or [] if r.get("reason") == "utilities" and leases.month_key(r["from"]) > end
           and leases.month_key(r["from"]) >= now]
    if not new:
        return None
    r = new[-1]
    before = leases.rent_in(lease, leases.month_of(leases.month_key(r["from"]) - 1)) or {}
    return {"from": r["from"], "utilities": r["utilities"], "heating": r["heating"], "was_utilities": before.get("utilities") or 0.0,
            "was_heating": before.get("heating") or 0.0}


def charges_statement(c: Dict[str, str], lease: dict, prop: dict, st: dict, row: dict, no: str, made: date, fonts=None, logo=None,
                      replaces: Optional[dict] = None) -> bytes:
    """The service charge statement of one lease (row: its part of st, service_charges.statement), number no, made on the day
    made: the period and the tenant's time in it, every cost with its total, its key with the building's total and the tenant's
    part, the tenant's share; the VAT where the landlord opted for it; the advances paid deducted, what is owed or refunded and
    by when; the shares of § 35a EStG for a home; a new advance where one was entered; with tax and everything it needs
    (e_invoice), the same as XML goes along in it. replaces ({number, date}): the statement of the same period it corrects, named in
    both. ValueError where the company's details lack what it needs."""
    if missing(c):
        raise ValueError("company")
    to = recipient(lease, P.HELVETICA[0] if fonts is None else fonts[0])
    let = Letter(c, made, "Betriebskostenabrechnung %s" % no, lease.get("tenant") or "", fonts, logo)
    let.address(to)
    let.date_line()
    let.title("Betriebskostenabrechnung Nr. %s" % no)
    units = ", ".join(u["name"] for u in lease.get("units") or [] if u.get("name"))
    span = "%s – %s" % (_dm(st["from"]), _dm(st["to"], True))
    structured = statement_e_invoice(c, lease, row) == []
    own = "%s – %s (%d von %d Tagen)" % (_dm(row["from"]), _dm(row["to"], True), row["days"], row["period_days"]) if row["days"] < row["period_days"] else ""
    let.refs([("Bezug", "Mietvertrag" + (" " + lease["contract"] if lease.get("contract") else "") + " (Beginn %s)" % month_de(lease["start"])),
              ("Objekt", prop.get("address") or prop.get("name") or ""), ("Mieteinheiten", units), ("Abrechnungszeitraum", span),
              ("Ihr Nutzungszeitraum", own),
              ("E-Rechnung", "%s nach %s, in dieser Datei als %s" % (einvoice.FORMAT, einvoice.LEVEL, einvoice.NAME) if structured else "")])
    let.para("Sehr geehrte Damen und Herren,", after=8)
    let.para("für den Abrechnungszeitraum rechnen wir die Betriebskosten wie folgt ab: je Kostenart die Gesamtkosten des Hauses, "
             "der Verteilerschlüssel mit seiner Gesamtmenge und Ihrem Anteil daran, und Ihr Betrag." +
             (" Nach Fläche, Einheiten und Personen verteilte Kosten tragen Sie für Ihren Nutzungszeitraum." if any(ln["timed"] for ln in row["lines"]) else ""),
             after=10)
    if replaces:                                 # (which one it corrects: § 31 Abs. 5 UStDV)
        let.para("Sie ersetzt die Betriebskostenabrechnung Nr. %s vom %s." % (replaces.get("number") or "", _dmy(replaces.get("date") or "")), after=10)
    tax = row["taxable"]
    rows, lines, shares, notes = [], [], [], ["Betriebskostenabrechnung für den Abrechnungszeitraum %s" % span + (", Ihr Nutzungszeitraum %s" % own if own else "")]
    if replaces:
        notes.append("Diese Betriebskostenabrechnung ersetzt die Nr. %s vom %s." % (replaces.get("number") or "", _dmy(replaces.get("date") or "")))
    for ln in row["lines"]:                     # (one line per kind of cost: two categories of one kind together)
        # (a category by its kind of § 2 BetrKV -- "other operating costs" by its own name: only what was agreed one by one counts)
        name = ln["name"] if (not str(ln["item"]).startswith("c:") or ln["kind"] == "17") and ln["name"] else NAMES_SC.get(ln["kind"], ln["name"])
        same = next((x for x in lines if (x["label"], x["key"], x["part"], x["percent"], x["base_total"], x["measure"], x["unit"]) ==
                     (name, ln["key"], ln["part"], ln["percent"], ln["base_total"], ln["measure"], ln["unit"])), None)
        if same and ln["key"] != "direct":
            same["total"] = round(same["total"] + ln["total"], 2)
            same["amount"] = round(same["amount"] + ln["amount"], 2)
        else:
            lines.append(dict(ln, label=name))
    for ln in lines:
        name = ln["label"]
        if ln["part"] == "fixed":
            name += " – Grundkosten %s %%" % _de(ln["percent"], 0)
        elif ln["part"] == "used":
            name += " – Verbrauchskosten %s %%" % _de(ln["percent"], 0)
        unit = UNIT.get(ln["key"], ln.get("unit") or "")
        q = lambda v: "–" if v is None else (_de(round(v, 2), 0) + (" " + unit if unit else ""))   # (persons on average: 3,51)
        key = {"area": "Fläche", "units": "Einheiten", "persons": "Personen", "consumption": "Verbrauch", "direct": "direkt"}[ln["key"]]
        rows.append(([name, _de(ln["total"]), "", key, q(None if ln["key"] == "direct" else ln["base_total"]), q(ln["measure"]), _de(ln["amount"])], "row"))
        shares.append((name, "Gesamtkosten %s, %s" % (euro(ln["total"]), key) + ("" if ln["key"] == "direct" else ": Ihr Anteil %s von %s" % (q(ln["measure"]), q(ln["base_total"]))), ln["amount"]))
    rows.append((["Summe Ihrer Kosten" + (" (netto)" if tax else ""), "", "", "", "", "", _de(row["costs"])], "subtotal"))
    let.table([("Kostenart", 0.25, "left"), ("Gesamtkosten" + (" netto" if tax else ""), 0.16, "right"), ("", 0.03, "left"),   # (room between
               ("Schlüssel", 0.15, "left"), ("Gesamt", 0.13, "right"), ("Ihr Anteil", 0.13, "right"), ("Ihr Betrag", 0.15, "right")], rows)  # a figure and a word)
    amounts = []
    if tax:                                      # (the advances were invoiced with their VAT: deducted with it, § 14 Abs. 5 S. 2 UStG)
        pv = row["prepaid_vat"] or 0.0
        amounts += [("Ihre Kosten (netto)", row["costs"], "row"), ("zuzüglich Umsatzsteuer %s" % _percent(row["rate"]), row["vat"], "row"),
                    ("Ihre Kosten (brutto)", row["total"], "subtotal"),
                    ("abzüglich Ihrer Vorauszahlungen (netto)", -round(row["prepaid"] - pv, 2), "row"),
                    ("abzüglich der darauf entfallenden Umsatzsteuer", -pv, "row")]
    else:
        amounts.append(("Ihre Kosten", row["total"], "row"))
        amounts.append(("abzüglich Ihrer Vorauszahlungen", -row["prepaid"], "row"))
    bal = row["balance"]
    amounts.append(("Nachzahlung" if bal > 0 else "Guthaben" if bal < 0 else "Ergebnis", abs(bal), "total"))
    let.amounts(amounts)
    if tax and bal:
        bv = row["balance_vat"] or 0.0
        nv, what = round(bal - bv, 2), "Die Nachzahlung" if bal > 0 else "Das Guthaben"
        if nv * bal >= 0 and bv * bal >= 0:
            notes.append("%s enthält %s Umsatzsteuer (%s) auf %s netto." % (what, euro(abs(bv)), _percent(row["rate"]), euro(abs(nv))))
        else:                                    # (net and VAT of opposite signs: each as it goes into the balance)
            d = 1 if bal > 0 else -1
            notes.append("%s setzt sich zusammen aus %s netto und %s Umsatzsteuer (%s)." % (what, euro(d * nv), euro(d * bv), _percent(row["rate"])))
        let.para(notes[-1])
    due = date.fromordinal(made.toordinal() + 30) if bal > 0 else None
    if due:
        pay = "Bitte überweisen Sie die Nachzahlung von %s bis zum %s%s." % (euro(bal), due.strftime("%d.%m.%Y"), " auf das unten genannte Konto" if c["iban"] else "")
    elif bal < 0:
        pay = "Das Guthaben von %s überweisen wir Ihnen in den nächsten Tagen." % euro(-bal)
    else:
        pay = "Ihre Vorauszahlungen decken Ihre Kosten genau."
    let.para(pay)
    notes.append("Der Vermieter hat nach § 9 UStG auf die Steuerbefreiung der Vermietung verzichtet." if tax else
                 "Die Vermietung ist nach § 4 Nr. 12 Buchstabe a UStG von der Umsatzsteuer befreit.")
    let.para(notes[-1])
    if structured and no != PREVIEW_SC:                               # (a preview shows the line, it carries nothing)
        # (what the letter's table deducts: the net and the VAT in the advances -- their sum in BT-113, this in a note, BT-22: tolerated
        # until 30 June 2030, BMF of 15 October 2026, no. 3)
        if row["prepaid"]:
            notes.insert(1, "Abzüglich Ihrer Vorauszahlungen: %s netto zuzüglich %s darauf entfallender Umsatzsteuer (%s), zusammen %s."
                         % (euro(round(row["prepaid"] - pv, 2)), euro(pv), _percent(row["rate"]), euro(row["prepaid"])))
        let.w.attach(einvoice.NAME, einvoice.statement(c, lease, row, shares, no, made, due, notes, pay),
                     "text/xml", "E-Rechnung (%s, %s)" % (einvoice.FORMAT, einvoice.LEVEL), einvoice.metadata())
    s35 = row.get("s35a") or {}
    if s35:
        let.para("Darin enthalten sind Aufwendungen nach § 35a EStG (Ihr Anteil an den Arbeitskosten), die Sie in Ihrer "
                 "Einkommensteuererklärung geltend machen können:", after=6)
        let.amounts([(w, s35[k], "row") for k, w in (("service", "Haushaltsnahe Dienstleistungen (§ 35a Abs. 2 EStG)"),
                                                     ("craft", "Handwerkerleistungen (§ 35a Abs. 3 EStG)")) if s35.get(k)])
    adv = statement_advance(lease, st, made)
    if adv:
        parts = ["%s für Betriebskosten" % euro(adv["utilities"])] + (["%s für Heizkosten" % euro(adv["heating"])] if adv["heating"] or adv["was_heating"] else [])
        was = ["%s" % euro(adv["was_utilities"])] + (["%s" % euro(adv["was_heating"])] if adv["heating"] or adv["was_heating"] else [])
        let.para("Nach dieser Abrechnung %spassen wir Ihre monatliche Vorauszahlung an: ab %s %s (bisher %s)%s." % (
            "(§ 560 Abs. 4 BGB) " if row["housing"] else "", month_de(adv["from"]), " und ".join(parts), " und ".join(was),
            ", jeweils zuzüglich Umsatzsteuer" if tax else ""))
    let.para("Die Rechnungen und Belege zu dieser Abrechnung können Sie nach Absprache bei uns einsehen.")
    let.closing()
    return let.finish()


# -- the declaration of a rent changed by the index (§ 557b BGB; a commercial lease: its clause) ------------------------------
INDEX_NAME = "Verbraucherpreisindex für Deutschland (VPI, %s, Statistisches Bundesamt)"
INDEX_PREVIEW = "VORSCHAU – nicht versandt"


def _points(v: float) -> str:
    """An index value as reckoned with: one decimal at least (124.5 -> 124,5), more where it has them (a value chained onto the
    base of 2020 from a newer base year) -- so the calculation shown can be worked out again."""
    t = ("%.4f" % v).rstrip("0")
    return (t + "0" if t.endswith(".") else t).replace(".", ",")


def _signed(v: float, unit: str) -> str:
    return ("+" if v > 0 else "–" if v < 0 else "±") + ("%.2f" % abs(v)).replace(".", ",") + unit


housing = leases.housing


def index_figures(lease: dict, month: str, series: Dict[str, float], made: date) -> Dict[str, object]:
    """What a declaration of the rent set by the index from month states -- checked as the clause and the law ask it:
    ValueError "index_letter.clause" (the lease has no index clause), ".none" (no rent set by the index from month), ".base"
    (the index it was measured against is unknown), ".threshold" (the change does not reach the threshold), ".more" (the
    rent asked is more than the index allows), ".wait" (the rent before it holds shorter than the lease asks -- § 557b Abs. 2
    BGB: a year), ".late <month>" (made today, it can change the rent from that month only -- § 557b Abs. 3 BGB), ".rebase
    <month>" (the net rent was agreed anew from that month, after the base: the base is to be moved). For a home § 557b BGB
    holds whatever the lease says (leases.clause)."""
    a = lease.get("adjust") or {}
    if a.get("kind") != "index":
        raise ValueError("index_letter.clause")
    st = leases.index_stage(lease, month)
    if st is None:
        raise ValueError("index_letter.none")
    r, prev = st
    ix = leases.clause(lease)
    base_month, base_value, moved = leases.index_base(lease, r, series)
    if not base_value:
        raise ValueError("index_letter.base")
    if moved:
        raise ValueError("index_letter.rebase %s" % moved)
    now_month, now_value = r["index_month"], float(r["index_value"])
    if base_month and leases.month_key(now_month) <= leases.month_key(base_month):
        raise ValueError("index_letter.none")
    pct, pts = (now_value / base_value - 1) * 100, now_value - base_value
    if ix.get("threshold_points") is not None:
        reached = abs(pts) >= ix["threshold_points"] - 1e-9
    else:
        reached = abs(pct) >= (ix.get("threshold_percent") or 0) - 1e-9 and abs(pct) > 1e-9
    if not reached:
        raise ValueError("index_letter.threshold")
    allowed = leases.index_net(prev["net"], base_value, now_value, ix["factor_percent"])
    if cents(r["net"]) > allowed:
        raise ValueError("index_letter.more")
    rows = lease["rents"]                            # (the net rent before it held since its first stage: a changed advance
    i = rows.index(prev)                             # alone changes nothing -- § 557b Abs. 2 BGB, apart from §§ 559-560)
    while i > 0 and cents(rows[i - 1]["net"]) == cents(prev["net"]):
        i -= 1
    if ix["min_months"] and leases.month_key(r["from"]) - leases.month_key(rows[i]["from"]) < ix["min_months"]:
        raise ValueError("index_letter.wait")
    first = leases.told_from(lease, made)
    if leases.month_key(r["from"]) < leases.month_key(first) and leases.NOTICE[ix["effective"]]:
        raise ValueError("index_letter.late %s" % first)
    since = prev["from"] if leases.month_key(prev["from"]) >= leases.month_key(lease["start"]) else lease["start"]   # (a first rent
    before, after = leases.rent_in(lease, since), leases.rent_in(lease, r["from"])                                     # before the start)
    if before is None or after is None:
        raise ValueError("index_letter.none")
    return {"month": r["from"], "base_month": base_month, "base_value": float(base_value), "index_month": now_month, "index_value": now_value,
            "change_percent": pct, "change_points": pts, "factor": ix["factor_percent"], "threshold_percent": ix.get("threshold_percent"),
            "threshold_points": ix.get("threshold_points"), "effective": ix["effective"], "net_before": prev["net"], "net": r["net"],
            "allowed": allowed, "change": cents(r["net"] - prev["net"]), "before": before, "after": after,
            "difference": cents(after["gross"] - before["gross"]), "taxable": lease["vat"] == "taxable",
            "rate": lease["vat_rate"] if lease["vat"] == "taxable" else 0, "newest": now_month == max(series, key=leases.month_key) if series else False}


def index_letter(c: Dict[str, str], lease: dict, prop: dict, month: str, made: date, series: Dict[str, float], unit: str = "2020 = 100",
                 invoice: bool = False, preview: bool = False, fonts=None, logo=None) -> bytes:
    """The declaration to the tenant of the rent set by the index from month (index_figures: what it states, checked), made on
    the day made: the index then and now, the change, the rent before and after -- the calculation as the tenant checks it --,
    from when it is owed and why; invoice: a changed Dauerrechnung follows. ValueError as index_figures, or "index_letter.company"
    where the company's details lack its name or address, "index_letter.recipient" where the lease lacks the tenant or their
    address (or they take more than the window holds)."""
    if missing(c, invoice=False):
        raise ValueError("index_letter.company")
    fig = index_figures(lease, month, series, made)
    up = fig["net"] >= fig["net_before"]
    home = housing(lease)
    what = ("Mieterhöhung" if up else "Mietsenkung") + (" nach § 557b BGB (Indexmiete)" if home else " nach der Wertsicherungsklausel")
    let = Letter(c, made, what, lease.get("tenant") or "", fonts, logo)
    try:
        to = recipient(lease, let.fonts[0])
    except ValueError:
        raise ValueError("index_letter.recipient") from None
    let.address(to)
    let.date_line()
    let.title((INDEX_PREVIEW + ": " if preview else "") + what)
    units = ", ".join(u["name"] for u in lease.get("units") or [] if u.get("name"))
    let.refs([("Bezug", "Mietvertrag" + (" " + lease["contract"] if lease.get("contract") else "") + " (Beginn %s)" % month_de(lease["start"])),
              ("Objekt", prop.get("address") or prop.get("name") or ""), ("Mieteinheiten", units)])
    let.para("Sehr geehrte Damen und Herren,", after=8)
    base = month_de(fig["base_month"]) if fig["base_month"] else "bei der letzten Festsetzung"
    said = ["die Miete aus dem oben genannten Mietvertrag ist an den %s gebunden%s. Seit der letzten Festsetzung der Miete ist er von "
            "%s Punkten (%s) auf %s Punkte (%s%s) %s, um %s Punkte oder %s." % (
                INDEX_NAME % unit, " (Indexmiete nach § 557b BGB)" if home else "", _points(fig["base_value"]), base, _points(fig["index_value"]),
                month_de(fig["index_month"]), ", zuletzt veröffentlicht" if fig["newest"] else "", "gestiegen" if fig["change_points"] >= 0 else "gesunken", _points(abs(round(fig["change_points"], 3))),
                ("%.2f %%" % abs(fig["change_percent"])).replace(".", ","))]           # (two decimals, as the index's change is told)
    if fig["threshold_points"] is not None:
        said.append("Die vereinbarte Schwelle von %s Punkten ist erreicht." % _percent(fig["threshold_points"])[:-2])
    elif fig["threshold_percent"]:
        said.append("Die vereinbarte Schwelle von %s ist erreicht." % _percent(fig["threshold_percent"]))
    let.para(" ".join(said), after=6)
    f = fig["factor"]
    old, b, n = euro(fig["net_before"]), _points(fig["base_value"]), _points(fig["index_value"])
    if abs(f - 100) < 1e-9:
        said = ["Die Nettomiete ändert sich im selben Verhältnis: %s × %s ÷ %s = %s." % (old, n, b, euro(fig["allowed"]))]
    else:
        said = ["Nach dem Mietvertrag wird die Veränderung zu %s weitergegeben: %s × (%s + (%s – %s) × %s) ÷ %s = %s."
                % (_percent(f), old, b, n, b, _percent(f), b, euro(fig["allowed"]))]
    if cents(fig["net"]) < fig["allowed"]:
        said.append(("Davon machen wir nur einen Teil geltend: Die Nettomiete beträgt künftig %s." if up else
                     "Darüber hinaus senken wir die Nettomiete auf %s.") % euro(fig["net"]))
    let.para(" ".join(said), after=10)
    after, before = fig["after"], fig["before"]
    rows = [("Nettomiete bisher", fig["net_before"], "row"), ("Erhöhung" if up else "Senkung", abs(fig["change"]), "row"),
            ("Nettomiete ab %s" % month_de(fig["month"]), fig["net"], "subtotal")]
    rows += [(LABELS[k] + " (unverändert)" if after[k] == before[k] else LABELS[k], after[k], "row") for k in leases.PARTS[1:] if after[k]]
    if fig["taxable"]:
        rows += [("Zwischensumme (netto)", after["total_net"], "subtotal"), ("zuzüglich Umsatzsteuer %s" % _percent(fig["rate"]), after["vat"], "row"),
                 ("Gesamtbetrag (brutto) monatlich", after["gross"], "total")]
    else:
        rows.append(("Gesamtbetrag monatlich", after["gross"], "total"))
    let.amounts(rows)
    start = leases.first_day(fig["month"]).strftime("%d.%m.%Y")
    if fig["effective"] == "auto":
        said = ["Nach der Wertsicherungsklausel des Mietvertrags gilt die geänderte Miete ab dem %s." % start]
        if leases.month_key(fig["month"]) <= leases.month_key("%04d-%02d" % (made.year, made.month)) and fig["difference"]:
            said.append(("Soweit Sie für die Monate seit dem %s noch die bisherige Miete gezahlt haben, bitten wir, den Unterschied von %s "
                         "je Monat mit der nächsten Miete nachzuzahlen." if up else
                         "Soweit Sie für die Monate seit dem %s noch die bisherige Miete gezahlt haben, verrechnen wir den Unterschied von %s "
                         "je Monat mit der nächsten Miete.") % (start, euro(abs(fig["difference"]))))
    elif home:
        said = ["Die geänderte Miete ist ab dem %s zu zahlen (§ 557b Abs. 3 BGB: mit Beginn des übernächsten Monats nach Zugang "
                "dieser Erklärung)." % start]
    else:
        said = ["Die geänderte Miete ist nach dem Mietvertrag ab dem %s zu zahlen." % start]
    said.append("Bitte passen Sie einen Dauerauftrag entsprechend an.")
    if invoice:
        said.append("Eine geänderte Dauerrechnung erhalten Sie gesondert.")
    let.para(" ".join(said))
    let.closing()
    return let.finish()


# -- a reminder of rent in arrears -----------------------------------------------------------------------------------------------
def stage(level: int) -> str:
    """What a letter of this level is called: a reminder first, then the Mahnungen, counted from the second on."""
    return "Zahlungserinnerung" if level <= 0 else "Mahnung" if level == 1 else "%d. Mahnung" % level


def reminder_letter(c: Dict[str, str], lease: dict, prop: dict, fig: dict, made: date, preview: bool = False, fonts=None, logo=None) -> bytes:
    """The reminder (or Mahnung) of a lease's rent in arrears, made on the day made, from its figures (arrears.figures): the open
    months with the day each had to be paid by, what came in and what is open, the sum, the day to pay by, into which account and
    with which text; up to when payments are counted; that it is void where already paid; that it defers nothing. A Mahnung names
    the reminders before, which months they were about (a new one is said apart), and that the rent, due by the calendar, is in default without one (§ 286 (2) No. 1 BGB). Interest and costs
    only where the user chose them, each with its ground and reckoning. No threat of a termination or a court. ValueError
    "reminder.company" / "reminder.iban" / "reminder.recipient" where the company's details lack name, address or account, or the
    lease the tenant or their address (or they take more than the window holds)."""
    if missing(c, invoice=False):
        raise ValueError("reminder.company")
    if not c["iban"]:
        raise ValueError("reminder.iban")
    what = stage(fig["level"])
    let = Letter(c, made, what, lease.get("tenant") or "", fonts, logo)
    try:
        to = recipient(lease, let.fonts[0])
    except ValueError:
        raise ValueError("reminder.recipient") from None
    let.address(to)
    let.date_line()
    let.title((INDEX_PREVIEW + ": " if preview else "") + what)
    units = ", ".join(u["name"] for u in lease.get("units") or [] if u.get("name"))
    let.refs([("Bezug", "Mietvertrag" + (" " + lease["contract"] if lease.get("contract") else "") + " (Beginn %s)" % month_de(lease["start"])),
              ("Objekt", prop.get("address") or prop.get("name") or ""), ("Mieteinheiten", units)])
    let.para("Sehr geehrte Damen und Herren,", after=8)
    ms = fig["months"]
    known = "Zahlungseingänge bis zum %s sind berücksichtigt." % _dmy(fig["seen_to"])          # (the day before the bank was asked: whole)
    lacks = lambda xs: "nicht" if not any(m["paid"] for m in xs) else "nicht vollständig" if len(xs) == 1 else "nicht oder nicht vollständig"
    these = lambda xs: "die folgende Miete" if len(xs) == 1 else "die folgenden Mieten"
    rents = lambda xs: ("die Miete für %s" if len(xs) == 1 else "die Mieten für %s") % _and([month_de(m["month"]) for m in xs])
    told, new = [m for m in ms if m["reminded"]], [m for m in ms if not m["reminded"]]
    if told and fig["earlier"]:
        # each reminder named as what it was (noted by hand: no letter); a month none of them named is said apart
        before = _and(["unserer %s vom %s" % ("Erinnerung" if x["by_hand"] else stage(x["level"]), _dmy(x["date"])) for x in fig["earlier"]])
        let.para("trotz %s haben wir %s %s erhalten. %s%s" % (
            before, rents(told) if new else these(told), lacks(told),
            "Außerdem %s %s %s eingegangen. " % ("ist" if len(new) == 1 else "sind", rents(new), lacks(new)) if new else "", known), after=10)
    else:
        let.para("bei der Durchsicht unserer Konten haben wir festgestellt, dass wir %s %s erhalten haben. %s" % (these(ms), lacks(ms), known), after=10)
    rows = [([month_de(m["month"]), _dmy(m["due"]), euro(m["gross"]), euro(m["paid"]), euro(m["open"])], "row") for m in ms]
    rows.append((["Offene Miete", "", "", "", euro(fig["open"])], "total"))
    let.table([("Monat", 0.26, "left"), ("Fällig am", 0.17, "right"), ("Miete", 0.19, "right"), ("Gezahlt", 0.19, "right"), ("Offen", 0.19, "right")], rows)
    parts = [LABELS[k] for k in ("utilities", "heating", "other") if any((leases.rent_in(lease, m["month"]) or {}).get(k) for m in ms)]
    incl = (["der vereinbarten " + _and([p + "en" if p.endswith("ung") else "sonstigen Entgelte" for p in parts])] if parts else []) + \
        (["der Umsatzsteuer"] if lease.get("vat") == "taxable" else [])
    if incl:
        let.para("Die Miete versteht sich einschließlich %s." % " und ".join(incl))
    if fig["interest_rows"]:
        points = "5 Prozentpunkte" if fig["interest_kind"] == "consumer" else "9 Prozentpunkte"
        let.para("Außerdem machen wir Verzugszinsen geltend, nach § 288 Abs. %s BGB %s über dem Basiszinssatz (§ 247 BGB), taggenau vom Tag nach der "
                 "Fälligkeit bis zum %s. Die Miete ist nach dem Kalender bestimmt; einer Mahnung bedarf es für den Verzug nicht (§ 286 Abs. 2 "
                 "Nr. 1 BGB)." % ("1" if fig["interest_kind"] == "consumer" else "2", points, _dmy(fig["interest_until"])), after=10)
        rows = [(["%s/%s" % (r["month"][5:7], r["month"][:4]), euro(r["open"]), "%s – %s" % (_dmy(r["from"]), _dmy(r["to"])), "%d" % r["days"],
                  ("%.2f %%" % r["rate"]).replace(".", ","), euro(r["amount"])], "row") for r in fig["interest_rows"]]
        rows.append((["Zinsen", "", "", "", "", euro(fig["interest"])], "subtotal"))
        let.table([("Monat", 0.12, "left"), ("Offen", 0.19, "right"), ("Zeitraum", 0.32, "right"), ("Tage", 0.09, "right"), ("Zinssatz", 0.13, "right"),
                   ("Zinsen", 0.15, "right")], rows)
    if fig["total"] != fig["open"]:
        rows = [("Offene Miete", fig["open"], "row")]
        rows += [("Verzugszinsen bis %s" % _dmy(fig["interest_until"]), fig["interest"], "row")] if fig["interest"] else []
        rows += [("Auslagen für Porto und Papier", fig["costs"], "row")] if fig["costs"] else []
        rows += [("Pauschale nach § 288 Abs. 5 BGB", fig["flat"], "row")] if fig["flat"] else []
        let.f.room(13 * len(rows) + 23)                          # (what the sum is made of beside it, on one page)
        let.amounts(rows + [("Gesamtbetrag", fig["total"], "total")])
    elif fig["level"]:
        let.para("Die Miete ist nach dem Kalender bestimmt; einer Mahnung bedarf es für den Verzug nicht (§ 286 Abs. 2 Nr. 1 BGB).")
    let.para("Bitte überweisen Sie %s bis zum %s auf unser Konto %s%s mit dem Verwendungszweck „%s“." % (
        euro(fig["total"]), _dmy(fig["until"]), _iban(c["iban"]), " (%s)" % c["bank"] if c["bank"] else "", fig["purpose"]))
    let.para("Dieses Zahlungsziel ist keine Stundung: Die Fälligkeit der Miete bleibt unverändert.")
    let.para("Falls Sie bereits gezahlt haben, betrachten Sie dieses Schreiben bitte als gegenstandslos. Sind Sie mit einer Forderung nicht "
             "einverstanden, melden Sie sich bitte bei uns.")
    let.closing()
    return let.finish()


def _and(items: List[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " und " + items[-1]


# -- a letter of made-up content: how the company's letters look ------------------------------------------------------------
SAMPLE_TO = ["Muster Mieter GmbH", "z. Hd. Frau Erika Beispiel", "Beispielweg 3", "12345 Musterstadt"]
SAMPLE_ROWS = (("Miete Laden EG", 1, 150000), ("Stellplatz Tiefgarage", 2, 8000), ("Betriebskostenvorauszahlung", 1, 24550))   # (cents)
SAMPLE_RATE = 19


def sample_figures() -> Dict[str, int]:
    """The sample's amounts in cents: each row, the sum, the tax (rounded half up) and the total."""
    rows = [q * cents for _, q, cents in SAMPLE_ROWS]
    net = sum(rows)
    vat = (net * SAMPLE_RATE + 50) // 100
    return {"rows": rows, "net": net, "vat": vat, "gross": net + vat}


def sample(c: Dict[str, str], made: date, fonts=None, logo=None) -> bytes:
    """A letter of made-up content in the company's letterhead (whatever it holds so far) -- marked as a sample, every part of
    the template in it: references, text, a table of several columns with a subtotal and a total."""
    c = dict(c, name=c["name"] or "Firma", city=c["city"] or "Ort")
    let = Letter(c, made, "Muster", "Muster", fonts, logo)
    let.address(SAMPLE_TO)
    let.date_line()
    let.title("Muster – Rechnung Nr. %s" % number(c["prefix"], made.year, 0))
    let.refs([("Bezug", "Muster mit erfundenen Angaben"), ("Leistungszeitraum", month_de("%04d-%02d" % (made.year, made.month)))])
    let.para("Sehr geehrte Damen und Herren,", after=8)
    let.para("so sehen Briefe und Rechnungen dieses Bereichs aus. Briefkopf, Absender und Fußzeile stammen aus dem Briefkopf des "
             "Bereichs; Empfänger, Text und Beträge sind erfunden.", after=10)
    fig = sample_figures()
    e = lambda cents: euro(cents / 100.0)
    rows = [([what, "%d" % q, e(cents), e(total)], "row") for (what, q, cents), total in zip(SAMPLE_ROWS, fig["rows"])]
    rows += [(["Zwischensumme (netto)", "", "", e(fig["net"])], "subtotal"), (["zuzüglich Umsatzsteuer %d %%" % SAMPLE_RATE, "", "", e(fig["vat"])], "row"),
             (["Gesamtbetrag", "", "", e(fig["gross"])], "total")]
    let.table([("Leistung", 0.43, "left"), ("Menge", 0.11, "right"), ("Einzelpreis", 0.22, "right"), ("Betrag", 0.24, "right")], rows)
    let.para("Bitte überweisen Sie den Betrag innerhalb von 14 Tagen auf das unten genannte Konto." if c["iban"] else
             "Bitte zahlen Sie den Betrag innerhalb von 14 Tagen.")
    let.closing()
    return let.finish()


def _iban(s: str) -> str:
    s = "".join(s.split()).upper()
    return " ".join(s[i:i + 4] for i in range(0, len(s), 4))


def _dmy(d: str) -> str:
    try:
        return date.fromisoformat(d).strftime("%d.%m.%Y")
    except ValueError:
        return d
