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
that the letting is free of tax (§ 4 Nr. 12 a UStG). A letter of made-up content shows how the company's letters look (sample)."""
from __future__ import annotations

import re
from datetime import date
from typing import Dict, List, Optional, Tuple

import leases
import pdf_write as P

MONTHS_DE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
FIELDS = ("name", "short", "street", "zip", "city", "register", "management", "tax_number", "vat_id", "bank", "iban", "bic", "email",
          "phone", "prefix", "signature", "account", "logo", "place", "closing", "color")
DEFAULT_COLOR = "#1f4e79"                                    # the rule over the footer where the company names no colour
GREETING = "Mit freundlichen Grüßen"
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
    out["color"] = out["color"].lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", out["color"]) else ""
    logo = raw.get("logo")                                       # (a path on this Mac, as chosen there: kept as it is, within reason)
    out["logo"] = logo.strip() if isinstance(logo, str) and len(logo.strip()) <= 1024 and not re.search(r"[\x00-\x1f\x7f]", logo) else ""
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


def rent_invoice(c: Dict[str, str], lease: dict, prop: dict, month: str, no: str, made: date, replaces: Optional[dict] = None,
                 fonts=None, logo=None) -> bytes:
    """The Dauermietrechnung of the lease from month on, number no, made on the day made -- replacing an earlier one where
    given ({number, date: YYYY-MM-DD, reason}). ValueError when the company's details lack what an invoice needs or the
    lease has no rent in that month."""
    if missing(c):
        raise ValueError("company")
    amounts = invoice_lines(lease, month)
    to = recipient(lease, P.HELVETICA[0] if fonts is None else fonts[0])
    let = Letter(c, made, "Dauerrechnung %s" % no, lease.get("tenant") or "", fonts, logo)
    let.address(to)
    let.date_line()
    let.title("Dauerrechnung Nr. %s" % no)
    units = ", ".join(u["name"] for u in lease.get("units") or [] if u.get("name"))
    let.refs([("Bezug", "Mietvertrag" + (" " + lease["contract"] if lease.get("contract") else "") + " (Beginn %s)" % month_de(lease["start"])),
              ("Objekt", prop.get("address") or prop.get("name") or ""), ("Mieteinheiten", units)])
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
    let.para("Der Vermieter hat nach § 9 UStG auf die Steuerbefreiung der Vermietung verzichtet." if amounts["taxable"] else
             "Die Vermietung ist nach § 4 Nr. 12 Buchstabe a UStG von der Umsatzsteuer befreit.")
    let.para("Diese Dauerrechnung gilt ab dem %s für die monatlichen Leistungszeiträume, bis eine geänderte Dauerrechnung sie ersetzt. "
             "Zusammen mit dem Zahlungsbeleg des Monats ist sie die Rechnung für diesen Monat." % leases.first_day(month).strftime("%d.%m.%Y"))
    due = "bis zum %d. %s eines Monats" % (lease.get("due_day") or 3, "Werktag" if lease.get("due_workday", True) else "Tag")
    pay = "Die Miete ist %s %s auf das unten genannte Konto zu zahlen." % (due, "im Voraus" if lease.get("in_advance", True) else "für den Vormonat")
    let.para(pay if c["iban"] else pay.replace(" auf das unten genannte Konto", ""))
    if replaces:
        let.para("Sie ersetzt die Dauerrechnung Nr. %s vom %s%s." % (replaces.get("number") or "", _dmy(replaces.get("date") or ""),
                                                                    (" (%s)" % replaces["reason"]) if replaces.get("reason") else ""))
    let.closing()
    return let.finish()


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
