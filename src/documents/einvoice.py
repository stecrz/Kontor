"""The structured part of an invoice Kontor writes (an "E-Rechnung", § 14 (1) UStG): the invoice as XML after the European standard
EN 16931, in the syntax UN/CEFACT Cross Industry Invoice (D16B) -- embedded in the PDF (pdf_write.py, PDF/A-3) as factur-x.xml it is
ZUGFeRD / Factur-X, profile EN 16931: one file a person reads and the tenant's bookkeeping takes in.

The Dauermietrechnung as such an invoice: one for the first month it holds for is enough where its content says that it holds on
(the notes; UStAE 14.5 (17) for the invoice itself) -- so the month is its billing period, the amounts are the month's, and a
rent that changes gets a new one. Only a taxable letting: one free of tax needs none (§ 14 (2) UStG).

The service charge statement as one: the costs of the period in full, the advances paid deducted (statement).

Everything in it stands in the letter beside it too, from the same figures (letters.invoice_lines) -- the two never differ. What
the standard needs and the details do not hold is named beforehand (missing), nothing is guessed. Pure: no file, no clock, no
network. Checked against the published schema and rules of the format (tests/test_letters.py says what is held here)."""
from __future__ import annotations

import re
from calendar import monthrange
from datetime import date
from typing import Dict, List, Optional

NAME = "factur-x.xml"                           # the file in the PDF, as the format names it
GUIDELINE = "urn:cen.eu:en16931:2017"           # the profile: the European standard, nothing beyond it
LEVEL = "EN 16931"                              # ... as the PDF's metadata names it
FORMAT = "ZUGFeRD"
COUNTRIES = {"deutschland": "DE", "germany": "DE", "österreich": "AT", "austria": "AT", "schweiz": "CH", "switzerland": "CH",
             "liechtenstein": "LI", "luxemburg": "LU", "luxembourg": "LU", "frankreich": "FR", "france": "FR", "niederlande": "NL",
             "belgien": "BE", "italien": "IT", "dänemark": "DK", "polen": "PL", "tschechien": "CZ"}
PREFIXES = {"D": "DE", "DE": "DE", "A": "AT", "AT": "AT", "CH": "CH", "FL": "LI", "L": "LU", "LU": "LU", "F": "FR", "FR": "FR", "B": "BE",
            "BE": "BE", "I": "IT", "IT": "IT", "DK": "DK", "PL": "PL", "CZ": "CZ"}
DIGITS = {"DE": (5,), "AT": (4,), "CH": (4,), "LI": (4,), "LU": (4,), "FR": (5,), "BE": (4,), "IT": (5,), "DK": (4,)}


def address(text) -> Optional[Dict[str, str]]:
    """An address as written (one line each, or separated by commas) in its parts: {zip, city, country, street, more: [further
    lines]} -- None where the postcode and place cannot be told for sure (a German one: five digits; another country by its name
    in the last line or its letter before the postcode)."""
    rows = [" ".join(x.split()) for x in str(text or "").replace(",", "\n").split("\n")]
    rows = [x for x in rows if x]
    country = COUNTRIES.get(rows[-1].lower()) if rows else None
    if country:
        rows = rows[:-1]
    m = re.fullmatch(r"(?:([A-Z]{1,2})[- ])?(\d{4,5})\s+(\D.*)", rows[-1]) if rows else None
    if m is None or len(rows) < 2:
        return None
    if m.group(1):
        named = PREFIXES.get(m.group(1))
        if named is None or country not in (None, named):
            return None
        country = named
    country = country or ("DE" if len(m.group(2)) == 5 else None)
    if country is None or len(m.group(2)) not in DIGITS.get(country, (4, 5)):
        return None
    return {"zip": m.group(2), "city": m.group(3), "country": country, "street": rows[-2], "more": rows[:-2]}


def vat_id(text) -> str:
    """A VAT ID as the standard writes it: the country's letters and what follows, without spaces -- "" where it is none."""
    s = re.sub(r"[\s.-]+", "", str(text or "")).upper()
    return s if re.fullmatch(r"DE\d{9}|(?!DE)[A-Z]{2}[A-Z0-9]{2,12}", s) else ""


def iban(text) -> str:
    """An IBAN without spaces, its check digits right -- else ""."""
    s = re.sub(r"\s+", "", str(text or "")).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", s):
        return ""
    return s if int("".join(str(int(ch, 36)) for ch in s[4:] + s[:4])) % 97 == 1 else ""


def missing(c: Dict[str, str], lease: dict) -> List[str]:
    """What keeps the letter from carrying the structured invoice, named: "address" (the tenant's: postcode and place not to be
    told), "zip" (the company's own), "vat_id" / "iban" (written, but not one), "rate" (no tax asked) -- empty: it can be made."""
    out = []
    if not address(lease.get("address")):
        out.append("address")
    if not re.fullmatch(r"\d{5}", str(c.get("zip") or "")):
        out.append("zip")
    if c.get("vat_id") and not vat_id(c["vat_id"]):
        out.append("vat_id")
    if c.get("iban") and not iban(c["iban"]):
        out.append("iban")
    if not float(lease.get("vat_rate") or 0) > 0:
        out.append("rate")
    return out


# -- XML: elements by name in the order of the schema, nothing empty ----------------------------------------------------------
def _esc(s) -> str:
    s = re.sub(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", str(s))       # (what XML 1.0 cannot hold)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _el(name: str, *inside, **attrs) -> str:
    """An element: its text, or the elements in it; "" where nothing is in it (an empty one says nothing)."""
    body = "".join(x if isinstance(x, _Xml) else _esc(x) for x in inside if x not in (None, ""))
    if not body.strip():
        return _Xml("")
    at = "".join(' %s="%s"' % (k, _esc(v)) for k, v in attrs.items())
    return _Xml("<%s%s>%s</%s>" % (name, at, body, name))


class _Xml(str):
    """A text that is already XML (never escaped a second time)."""


def _amount(v: float) -> str:
    return "%.2f" % v


def _day(d: date) -> str:
    return _el("udt:DateTimeString", d.strftime("%Y%m%d"), format="102")


def _place(a: Dict[str, object]) -> str:
    more = list(a.get("more") or [])
    return _el("ram:PostalTradeAddress", _el("ram:PostcodeCode", a["zip"]), _el("ram:LineOne", a["street"]), _el("ram:LineTwo", more[0] if more else ""),
               _el("ram:LineThree", ", ".join(more[1:])), _el("ram:CityName", a["city"]), _el("ram:CountryID", a["country"]))


def _span(first: date, last: date) -> str:
    return _el("ram:BillingSpecifiedPeriod", _el("ram:StartDateTime", _day(first)), _el("ram:EndDateTime", _day(last)))


def month_end(month: str) -> date:
    y, m = int(month[:4]), int(month[5:7])
    return date(y, m, monthrange(y, m)[1])


def _invoice(c: Dict[str, str], lease: dict, no: str, made: date, first: date, last: date, lines: List[tuple], unit: str, sums: dict,
             notes: List[str], terms: str, due: Optional[date], paid: float = 0.0) -> bytes:
    """An invoice of company c to the lease's tenant for first to last. lines: (name, what it is, net amount) -- one of each, in
    unit; sums: net, vat, gross, rate; paid: what is deducted from the gross (None due: nothing is left to pay)."""
    span, rate = _span(first, last), "%.2f" % sums["rate"]
    rows = [_el("ram:IncludedSupplyChainTradeLineItem", _el("ram:AssociatedDocumentLineDocument", _el("ram:LineID", str(n))),
                _el("ram:SpecifiedTradeProduct", _el("ram:Name", name), _el("ram:Description", about)),
                _el("ram:SpecifiedLineTradeAgreement", _el("ram:NetPriceProductTradePrice", _el("ram:ChargeAmount", _amount(abs(value))))),
                _el("ram:SpecifiedLineTradeDelivery", _el("ram:BilledQuantity", "-1" if value < 0 else "1", unitCode=unit)),      # (a price is never negative)
                _el("ram:SpecifiedLineTradeSettlement", _el("ram:ApplicableTradeTax", _el("ram:TypeCode", "VAT"), _el("ram:CategoryCode", "S"),
                                                            _el("ram:RateApplicablePercent", rate)),
                    span, _el("ram:SpecifiedTradeSettlementLineMonetarySummation", _el("ram:LineTotalAmount", _amount(value)))))
            for n, (name, about, value) in enumerate(lines, 1)]
    vid, tax = vat_id(c.get("vat_id")), c.get("tax_number") or ""
    own = {"zip": c["zip"], "city": c["city"], "country": "DE", "street": c["street"]}
    contact = _el("ram:DefinedTradeContact", _el("ram:PersonName", c["name"]),
                  _el("ram:TelephoneUniversalCommunication", _el("ram:CompleteNumber", c.get("phone"))),
                  _el("ram:EmailURIUniversalCommunication", _el("ram:URIID", c.get("email")))) if c.get("phone") or c.get("email") else _Xml("")
    seller = _el("ram:SellerTradeParty", _el("ram:ID", "" if vid else tax), _el("ram:Name", c["name"]),       # (who it is: by one of the two)
                 _el("ram:Description", " · ".join(x for x in (c.get("register"), c.get("management")) if x)), contact, _place(own),
                 _el("ram:URIUniversalCommunication", _el("ram:URIID", c.get("email"), schemeID="EM")),
                 _el("ram:SpecifiedTaxRegistration", _el("ram:ID", tax, schemeID="FC")), _el("ram:SpecifiedTaxRegistration", _el("ram:ID", vid, schemeID="VA")))
    buyer = _el("ram:BuyerTradeParty", _el("ram:Name", lease["tenant"]), _place(address(lease["address"])))
    contract = _el("ram:ContractReferencedDocument", _el("ram:IssuerAssignedID", " ".join(("Mietvertrag " + (lease.get("contract") or "")).split())))
    ib = iban(c.get("iban")) if due else ""
    bic = re.sub(r"\s+", "", c.get("bic") or "").upper()
    pay = _el("ram:SpecifiedTradeSettlementPaymentMeans", _el("ram:TypeCode", "58"),                          # (58: a SEPA transfer)
              _el("ram:PayeePartyCreditorFinancialAccount", _el("ram:IBANID", ib), _el("ram:AccountName", c["name"])),
              _el("ram:PayeeSpecifiedCreditorFinancialInstitution", _el("ram:BICID", bic if re.fullmatch(r"[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?", bic) else ""))) if ib else _Xml("")
    net, vat, gross = (_amount(sums[k]) for k in ("net", "vat", "gross"))
    root = _el(
        "rsm:CrossIndustryInvoice",
        _el("rsm:ExchangedDocumentContext", _el("ram:GuidelineSpecifiedDocumentContextParameter", _el("ram:ID", GUIDELINE))),
        _el("rsm:ExchangedDocument", _el("ram:ID", no), _el("ram:TypeCode", "380"), _el("ram:IssueDateTime", _day(made)),
            *[_el("ram:IncludedNote", _el("ram:Content", x)) for x in notes]),
        _el("rsm:SupplyChainTradeTransaction", *rows,
            _el("ram:ApplicableHeaderTradeAgreement", seller, buyer, contract),
            _el("ram:ApplicableHeaderTradeDelivery", _el("ram:ActualDeliverySupplyChainEvent", _el("ram:OccurrenceDateTime", _day(last)))),    # (a time let: done at its end)
            _el("ram:ApplicableHeaderTradeSettlement", _el("ram:PaymentReference", no), _el("ram:InvoiceCurrencyCode", "EUR"), pay,
                _el("ram:ApplicableTradeTax", _el("ram:CalculatedAmount", vat), _el("ram:TypeCode", "VAT"), _el("ram:BasisAmount", net),
                    _el("ram:CategoryCode", "S"), _el("ram:RateApplicablePercent", rate)),
                span, _el("ram:SpecifiedTradePaymentTerms", _el("ram:Description", terms), _el("ram:DueDateDateTime", _day(due) if due else "")),
                _el("ram:SpecifiedTradeSettlementHeaderMonetarySummation", _el("ram:LineTotalAmount", net), _el("ram:TaxBasisTotalAmount", net),
                    _el("ram:TaxTotalAmount", vat, currencyID="EUR"), _el("ram:GrandTotalAmount", gross), _el("ram:TotalPrepaidAmount", _amount(paid) if paid else ""),
                    _el("ram:DuePayableAmount", _amount(round(sums["gross"] - paid, 2) + 0.0))))),
        **{"xmlns:rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
           "xmlns:ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
           "xmlns:udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100"})
    return ('<?xml version="1.0" encoding="UTF-8"?>\n' + root + "\n").encode("utf-8")


def rent_invoice(c: Dict[str, str], lease: dict, amounts: dict, month: str, no: str, made: date, due: date, notes: List[str],
                 labels: Dict[str, str], about: str, terms: str) -> bytes:
    """The Dauermietrechnung as XML: company c to the lease's tenant, amounts as letters.invoice_lines gives them for month,
    number no, made on the day made, the month's rent due on the day due; notes: what the letter says besides the figures (that it
    holds until replaced ...), labels: the parts of the rent by name, about: what is let, terms: how it is paid. ValueError
    ("e_invoice") where something is missing (missing) or the letting is free of tax."""
    if not amounts["taxable"] or missing(c, lease):
        raise ValueError("e_invoice")
    last = month_end(month)                                            # (a part of the rent is never negative: leases.normalized)
    return _invoice(c, lease, no, made, last.replace(day=1), last, [(labels[key], about, value) for key, value in amounts["rows"]], "MON", amounts, notes, terms, due)


def statement(c: Dict[str, str], lease: dict, row: dict, lines: List[tuple], no: str, made: date, due: Optional[date], notes: List[str], terms: str) -> bytes:
    """The service charge statement as XML: the tenant's costs of the period (lines: name, how shared, amount -- as the letter's),
    their VAT, the advances paid deducted from the whole (its field for what was paid) -- and the net and the VAT in them, which the
    standard has no field for, in notes, as the letter says them (§ 14 (5) s. 2 UStG; both ways are accepted: BMF of 15 October
    2026, UStAE 14.8 (7), (8)). due: None -- nothing is left to pay. ValueError ("e_invoice") as with the rent."""
    if not row["taxable"] or missing(c, lease) or round(sum(x[2] for x in lines), 2) != row["costs"]:
        raise ValueError("e_invoice")
    return _invoice(c, lease, no, made, month_end(row["from"]).replace(day=1), month_end(row["to"]), lines, "C62",
                    {"net": row["costs"], "vat": row["vat"], "gross": row["total"], "rate": row["rate"]}, notes, terms, due, row["prepaid"])


def metadata() -> str:
    """What the PDF's metadata says of the invoice in it (the format's own words, and what they mean -- PDF/A asks for both)."""
    ns = "urn:factur-x:pdfa:CrossIndustryDocument:invoice:1p0#"
    words = (("DocumentFileName", "The name of the embedded XML document"), ("DocumentType", "The type of the hybrid document in capital letters, e.g. INVOICE or ORDER"),
             ("Version", "The actual version of the standard applying to the embedded XML document"), ("ConformanceLevel", "The conformance level of the embedded XML document"))
    said = {"DocumentFileName": NAME, "DocumentType": "INVOICE", "Version": "1.0", "ConformanceLevel": LEVEL}
    prop = "".join('<rdf:li rdf:parseType="Resource"><pdfaProperty:name>%s</pdfaProperty:name><pdfaProperty:valueType>Text</pdfaProperty:valueType>'
                   '<pdfaProperty:category>external</pdfaProperty:category><pdfaProperty:description>%s</pdfaProperty:description></rdf:li>' % w for w in words)
    return ('<rdf:Description rdf:about="" xmlns:pdfaExtension="http://www.aiim.org/pdfa/ns/extension/" xmlns:pdfaSchema="http://www.aiim.org/pdfa/ns/schema#" '
            'xmlns:pdfaProperty="http://www.aiim.org/pdfa/ns/property#"><pdfaExtension:schemas><rdf:Bag><rdf:li rdf:parseType="Resource">'
            '<pdfaSchema:schema>Factur-X PDFA Extension Schema</pdfaSchema:schema><pdfaSchema:namespaceURI>%s</pdfaSchema:namespaceURI>'
            '<pdfaSchema:prefix>fx</pdfaSchema:prefix><pdfaSchema:property><rdf:Seq>%s</rdf:Seq></pdfaSchema:property></rdf:li></rdf:Bag>'
            '</pdfaExtension:schemas></rdf:Description>\n<rdf:Description rdf:about="" xmlns:fx="%s">%s</rdf:Description>'
            % (ns, prop, ns, "".join("<fx:%s>%s</fx:%s>" % (k, said[k], k) for k, _ in words)))
