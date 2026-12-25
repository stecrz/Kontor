"""Made-up electronic invoices (EN 16931) for the tests: an invoice as plain values (truth), written as UN/CEFACT CII and as UBL 2.1
(Invoice, CreditNote), and a PDF with the XML inside (ZUGFeRD, Factur-X) -- plus the tests' stand-in for the receipt reader, which
takes the XML out of such a PDF as the Mac's helper does. Written independently of what reads them (src/documents/einvoice_read.py): the sums are worked out
here in whole cents. Every name, number, address and account is made up. Files written here were checked against the standards'
own schemas and rules (XSD, Schematron) when this was made."""
import base64
import json
import random
import re
import zlib
from decimal import ROUND_HALF_UP, Decimal
from xml.sax.saxutils import escape, quoteattr

IBANS = ("DE02120300000000202051", "DE02100500000054540402", "DE02300209000106531065", "DE02500105170137075030")          # (samples from banks' documentation: test_privacy.SAMPLE_IBANS)
FREE = ("Z", "E", "AE", "K", "G", "O")
REASONS = {"E": "Steuerfrei nach § 4 UStG", "AE": "Steuerschuldnerschaft des Leistungsempfängers", "K": "Innergemeinschaftliche Lieferung", "G": "Ausfuhrlieferung", "O": "Nicht steuerbar"}
CODES = {"E": "", "AE": "VATEX-EU-AE", "K": "VATEX-EU-IC", "G": "VATEX-EU-G", "O": "VATEX-EU-O"}
GUIDE = {"en16931": "urn:cen.eu:en16931:2017", "xrechnung": "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0",
         "extended": "urn:cen.eu:en16931:2017#conformant#urn:factur-x.eu:1p0:extended", "basic": "urn:cen.eu:en16931:2017#compliant#urn:factur-x.eu:1p0:basic",
         "minimum": "urn:factur-x.eu:1p0:minimum", "basicwl": "urn:factur-x.eu:1p0:basicwl"}
SELLER = {"name": "Musterbau & Söhne GmbH", "street": "Beispielweg 5", "zip": "10115", "city": "Berlin", "country": "DE", "vat_id": "DE123456788", "tax_no": "37/123/45678",
          "contact": "Erika Beispiel", "phone": "+49 30 0000000", "email": "rechnung@example.com"}
BUYER = {"name": "Testverwaltung GbR", "street": "Probeallee 12", "zip": "20095", "city": "Hamburg", "country": "DE", "vat_id": "", "tax_no": "", "contact": "", "phone": "", "email": "post@example.org"}


def line(net, rate=19, cat="S", name="Leistung", qty="1", unit="C62", price=None, text="", start="", end="", charges=()):
    """A line: net in cents (with its own allowances and charges: {"charge", "amount" in cents, "reason"})."""
    return {"name": name, "text": text, "qty": qty, "unit": unit, "price": price if price is not None else "%.2f" % (net / 100.0), "net": net, "cat": cat, "rate": Decimal(str(rate)), "from": start, "to": end, "charges": list(charges)}


def invoice(lines, **more):
    """An invoice of these lines, its sums worked out (in cents) -- more: other fields, "sums"/"vat" replaced at will (a wrong one)."""
    inv = {"number": "RE-2026-0001", "date": "2026-03-10", "type": "380", "currency": "EUR", "seller": dict(SELLER), "buyer": dict(BUYER), "lines": lines, "charges": [], "prepaid": 0,
           "rounding": 0, "iban": [IBANS[0]], "due_date": "2026-03-24", "terms": "", "notes": [], "from": "", "to": "", "delivered": "2026-03-05", "preceding": [], "profile": "en16931",
           "third": [], "test": False}
    inv.update(more)
    rates = {}
    for x in inv["lines"]:
        k = (x["cat"], x["rate"]); rates[k] = rates.get(k, 0) + x["net"]
    for c in inv["charges"]:
        k = (c["cat"], c["rate"]); rates[k] = rates.get(k, 0) + (c["amount"] if c["charge"] else -c["amount"])
    inv.setdefault("vat", [{"cat": cat, "rate": rate, "base": base, "tax": int((Decimal(base) * rate / 100).quantize(Decimal(1), ROUND_HALF_UP)) if cat not in FREE else 0}
                           for (cat, rate), base in rates.items()])
    off, on = sum(c["amount"] for c in inv["charges"] if not c["charge"]), sum(c["amount"] for c in inv["charges"] if c["charge"])
    ln = sum(x["net"] for x in inv["lines"]); net = ln - off + on; tax = sum(v["tax"] for v in inv["vat"])
    sums = {"lines": ln, "allowances": off, "charges": on, "net": net, "tax": tax, "gross": net + tax, "prepaid": inv["prepaid"], "rounding": inv["rounding"],
            "due": net + tax - inv["prepaid"] + inv["rounding"] + sum(inv["third"])}
    inv["sums"] = dict(sums, **more.get("sums", {}))
    return inv


def of(gross, rate=19, **more):
    """An invoice of exactly this gross amount (cents) at one rate -- the cent no net amount gives as a line without tax."""
    net = next(n for n in range(int(gross * 100 / (100 + rate)) + 2, 0, -1) if n + int((Decimal(n) * rate / 100).quantize(Decimal(1), ROUND_HALF_UP)) <= gross)
    rest = gross - net - int((Decimal(net) * rate / 100).quantize(Decimal(1), ROUND_HALF_UP))
    return invoice([line(net, rate)] + ([line(rest, 0, cat="Z")] if rest else []), **more)


def cents(v):
    return "%s%d.%02d" % ("-" if v < 0 else "", abs(v) // 100, abs(v) % 100)


def _t(name, text, attrs=""):
    return "<%s%s>%s</%s>" % (name, attrs, escape(str(text)), name) if text not in ("", None) else ""


def cii(inv, encoding="UTF-8"):
    """The invoice as UN/CEFACT Cross Industry Invoice (XRechnung in CII, ZUGFeRD, Factur-X), as bytes."""
    day = lambda name, d, inner="udt:DateTimeString": "<%s><%s format=\"102\">%s</%s></%s>" % (name, inner, d.replace("-", ""), inner, name) if d else ""
    period = lambda a, b: "<ram:BillingSpecifiedPeriod>%s%s</ram:BillingSpecifiedPeriod>" % (day("ram:StartDateTime", a), day("ram:EndDateTime", b)) if a or b else ""
    rate = lambda x: _t("ram:RateApplicablePercent", x["rate"]) if x["cat"] != "O" else ""

    def party(name, p):
        contact = "<ram:DefinedTradeContact>%s%s%s</ram:DefinedTradeContact>" % (
            _t("ram:PersonName", p["contact"]), "<ram:TelephoneUniversalCommunication>%s</ram:TelephoneUniversalCommunication>" % _t("ram:CompleteNumber", p["phone"]) if p["phone"] else "",
            "<ram:EmailURIUniversalCommunication>%s</ram:EmailURIUniversalCommunication>" % _t("ram:URIID", p["email"]) if p["email"] and p["contact"] else "") if p["contact"] else ""
        return "<ram:%s>%s%s<ram:PostalTradeAddress>%s%s%s%s</ram:PostalTradeAddress>%s%s%s</ram:%s>" % (
            name, _t("ram:Name", p["name"]), contact, _t("ram:PostcodeCode", p["zip"]), _t("ram:LineOne", p["street"]), _t("ram:CityName", p["city"]), _t("ram:CountryID", p["country"]),
            "<ram:URIUniversalCommunication>%s</ram:URIUniversalCommunication>" % _t("ram:URIID", p["email"], ' schemeID="EM"') if p["email"] else "",
            "<ram:SpecifiedTaxRegistration>%s</ram:SpecifiedTaxRegistration>" % _t("ram:ID", p["tax_no"], ' schemeID="FC"') if p["tax_no"] else "",
            "<ram:SpecifiedTaxRegistration>%s</ram:SpecifiedTaxRegistration>" % _t("ram:ID", p["vat_id"], ' schemeID="VA"') if p["vat_id"] else "", name)
    lines = "".join(
        "<ram:IncludedSupplyChainTradeLineItem><ram:AssociatedDocumentLineDocument>%s</ram:AssociatedDocumentLineDocument><ram:SpecifiedTradeProduct>%s%s</ram:SpecifiedTradeProduct>"
        "<ram:SpecifiedLineTradeAgreement><ram:NetPriceProductTradePrice>%s</ram:NetPriceProductTradePrice></ram:SpecifiedLineTradeAgreement>"
        "<ram:SpecifiedLineTradeDelivery>%s</ram:SpecifiedLineTradeDelivery><ram:SpecifiedLineTradeSettlement><ram:ApplicableTradeTax><ram:TypeCode>VAT</ram:TypeCode>%s%s</ram:ApplicableTradeTax>%s%s"
        "<ram:SpecifiedTradeSettlementLineMonetarySummation>%s</ram:SpecifiedTradeSettlementLineMonetarySummation></ram:SpecifiedLineTradeSettlement></ram:IncludedSupplyChainTradeLineItem>"
        % (_t("ram:LineID", i), _t("ram:Name", x["name"]), _t("ram:Description", x["text"]), _t("ram:ChargeAmount", x["price"]), _t("ram:BilledQuantity", x["qty"], " unitCode=%s" % quoteattr(x["unit"])),
           _t("ram:CategoryCode", x["cat"]), rate(x), period(x["from"], x["to"]), "".join(
               "<ram:SpecifiedTradeAllowanceCharge><ram:ChargeIndicator><udt:Indicator>%s</udt:Indicator></ram:ChargeIndicator>%s%s</ram:SpecifiedTradeAllowanceCharge>"
               % ("true" if k["charge"] else "false", _t("ram:ActualAmount", cents(k["amount"])), _t("ram:Reason", k["reason"])) for k in x["charges"]), _t("ram:LineTotalAmount", cents(x["net"])))
        for i, x in enumerate(inv["lines"], 1))
    s, cur = inv["sums"], inv["currency"]
    opt = lambda name, v: _t(name, cents(v)) if v else ""
    out = ("<rsm:CrossIndustryInvoice xmlns:rsm=\"urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100\" xmlns:ram=\"urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100\" "
           "xmlns:udt=\"urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100\"><rsm:ExchangedDocumentContext>%s<ram:GuidelineSpecifiedDocumentContextParameter>%s</ram:GuidelineSpecifiedDocumentContextParameter></rsm:ExchangedDocumentContext>"
           % ("<ram:TestIndicator><udt:Indicator>true</udt:Indicator></ram:TestIndicator>" if inv["test"] else "", _t("ram:ID", GUIDE[inv["profile"]]))
           + "<rsm:ExchangedDocument>%s%s%s%s</rsm:ExchangedDocument><rsm:SupplyChainTradeTransaction>%s" % (
               _t("ram:ID", inv["number"]), _t("ram:TypeCode", inv["type"]), day("ram:IssueDateTime", inv["date"]),
               "".join("<ram:IncludedNote>%s</ram:IncludedNote>" % _t("ram:Content", n) for n in inv["notes"]), lines)
           + "<ram:ApplicableHeaderTradeAgreement>%s%s%s</ram:ApplicableHeaderTradeAgreement>" % (_t("ram:BuyerReference", "04011000-12345-03"), party("SellerTradeParty", inv["seller"]), party("BuyerTradeParty", inv["buyer"]))
           + "<ram:ApplicableHeaderTradeDelivery>%s%s</ram:ApplicableHeaderTradeDelivery><ram:ApplicableHeaderTradeSettlement>%s" % (
               "<ram:ShipToTradeParty><ram:PostalTradeAddress><ram:CountryID>FR</ram:CountryID></ram:PostalTradeAddress></ram:ShipToTradeParty>" if any(v["cat"] == "K" for v in inv["vat"]) else "",
               "<ram:ActualDeliverySupplyChainEvent>%s</ram:ActualDeliverySupplyChainEvent>" % day("ram:OccurrenceDateTime", inv["delivered"]) if inv["delivered"] else "", _t("ram:InvoiceCurrencyCode", cur))
           + "".join("<ram:SpecifiedTradeSettlementPaymentMeans><ram:TypeCode>58</ram:TypeCode><ram:PayeePartyCreditorFinancialAccount>%s</ram:PayeePartyCreditorFinancialAccount></ram:SpecifiedTradeSettlementPaymentMeans>"
                     % _t("ram:IBANID", a) for a in inv["iban"])
           + "".join("<ram:ApplicableTradeTax>%s<ram:TypeCode>VAT</ram:TypeCode>%s%s%s%s%s</ram:ApplicableTradeTax>" % (
               _t("ram:CalculatedAmount", cents(v["tax"])), _t("ram:ExemptionReason", REASONS.get(v["cat"], "")), _t("ram:BasisAmount", cents(v["base"])), _t("ram:CategoryCode", v["cat"]),
               _t("ram:ExemptionReasonCode", CODES.get(v["cat"], "")), rate(v)) for v in inv["vat"])
           + period(inv["from"], inv["to"])
           + "".join("<ram:SpecifiedTradeAllowanceCharge><ram:ChargeIndicator><udt:Indicator>%s</udt:Indicator></ram:ChargeIndicator>%s%s<ram:CategoryTradeTax><ram:TypeCode>VAT</ram:TypeCode>%s%s</ram:CategoryTradeTax></ram:SpecifiedTradeAllowanceCharge>"
                     % ("true" if c["charge"] else "false", _t("ram:ActualAmount", cents(c["amount"])), _t("ram:Reason", c["reason"]), _t("ram:CategoryCode", c["cat"]), rate(c)) for c in inv["charges"])
           + ("<ram:SpecifiedTradePaymentTerms>%s%s</ram:SpecifiedTradePaymentTerms>" % (_t("ram:Description", inv["terms"]), day("ram:DueDateDateTime", inv["due_date"])) if inv["terms"] or inv["due_date"] else "")
           + "<ram:SpecifiedTradeSettlementHeaderMonetarySummation>%s%s%s%s%s%s%s%s%s</ram:SpecifiedTradeSettlementHeaderMonetarySummation>" % (
               _t("ram:LineTotalAmount", cents(s["lines"])), opt("ram:ChargeTotalAmount", s["charges"]), opt("ram:AllowanceTotalAmount", s["allowances"]), _t("ram:TaxBasisTotalAmount", cents(s["net"])),
               _t("ram:TaxTotalAmount", cents(s["tax"]), ' currencyID="%s"' % cur), opt("ram:RoundingAmount", s["rounding"]), _t("ram:GrandTotalAmount", cents(s["gross"])),
               opt("ram:TotalPrepaidAmount", s["prepaid"]), _t("ram:DuePayableAmount", cents(s["due"])))
           + "".join("<ram:InvoiceReferencedDocument>%s</ram:InvoiceReferencedDocument>" % _t("ram:IssuerAssignedID", p) for p in inv["preceding"])
           + "".join("<ram:SpecifiedFinancialAdjustment><ram:Reason>Für Dritte</ram:Reason>%s</ram:SpecifiedFinancialAdjustment>" % _t("ram:ActualAmount", cents(v)) for v in inv["third"])
           + "</ram:ApplicableHeaderTradeSettlement></rsm:SupplyChainTradeTransaction></rsm:CrossIndustryInvoice>")
    return ("<?xml version=\"1.0\" encoding=\"%s\"?>\n" % encoding + out).encode(encoding)


def ubl(inv, encoding="UTF-8"):
    """The invoice as UBL 2.1 -- Invoice, or CreditNote for type 381 -- as bytes."""
    credit, s = inv["type"] == "381", inv["sums"]
    root, kind, item, qty = ("CreditNote", "CreditNoteTypeCode", "CreditNoteLine", "CreditedQuantity") if credit else ("Invoice", "InvoiceTypeCode", "InvoiceLine", "InvoicedQuantity")
    money = lambda name, v: _t("cbc:" + name, cents(v), ' currencyID="%s"' % inv["currency"])
    opt = lambda name, v: money(name, v) if v else ""
    period = lambda a, b: "<cac:InvoicePeriod>%s%s</cac:InvoicePeriod>" % (_t("cbc:StartDate", a), _t("cbc:EndDate", b)) if a or b else ""
    percent = lambda x: _t("cbc:Percent", x["rate"]) if x["cat"] != "O" else ""
    scheme = "<cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>"

    def party(name, p):
        return "<cac:%s><cac:Party>%s<cac:PostalAddress>%s%s%s<cac:Country>%s</cac:Country></cac:PostalAddress>%s%s<cac:PartyLegalEntity>%s</cac:PartyLegalEntity>%s</cac:Party></cac:%s>" % (
            name, _t("cbc:EndpointID", p["email"], ' schemeID="EM"'), _t("cbc:StreetName", p["street"]), _t("cbc:CityName", p["city"]), _t("cbc:PostalZone", p["zip"]), _t("cbc:IdentificationCode", p["country"]),
            "<cac:PartyTaxScheme>%s%s</cac:PartyTaxScheme>" % (_t("cbc:CompanyID", p["vat_id"]), scheme) if p["vat_id"] else "",
            "<cac:PartyTaxScheme>%s<cac:TaxScheme><cbc:ID>FC</cbc:ID></cac:TaxScheme></cac:PartyTaxScheme>" % _t("cbc:CompanyID", p["tax_no"]) if p["tax_no"] else "", _t("cbc:RegistrationName", p["name"]),
            "<cac:Contact>%s%s%s</cac:Contact>" % (_t("cbc:Name", p["contact"]), _t("cbc:Telephone", p["phone"]), _t("cbc:ElectronicMail", p["email"])) if p["contact"] else "", name)
    out = ("<%s xmlns=\"urn:oasis:names:specification:ubl:schema:xsd:%s-2\" xmlns:cac=\"urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2\" "
           "xmlns:cbc=\"urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2\">" % (root, root)
           + _t("cbc:CustomizationID", GUIDE[inv["profile"]]) + "<cbc:ProfileID>urn:fdc:peppol.eu:2017:poacc:billing:01:1.0</cbc:ProfileID>" + _t("cbc:ID", inv["number"]) + _t("cbc:IssueDate", inv["date"])
           + ("" if credit else _t("cbc:DueDate", inv["due_date"])) + _t("cbc:" + kind, inv["type"]) + "".join(_t("cbc:Note", n) for n in inv["notes"]) + _t("cbc:DocumentCurrencyCode", inv["currency"])
           + _t("cbc:BuyerReference", "04011000-12345-03") + period(inv["from"], inv["to"])
           + "".join("<cac:BillingReference><cac:InvoiceDocumentReference>%s</cac:InvoiceDocumentReference></cac:BillingReference>" % _t("cbc:ID", p) for p in inv["preceding"])
           + party("AccountingSupplierParty", inv["seller"]) + party("AccountingCustomerParty", inv["buyer"])
           + ("<cac:Delivery>%s%s</cac:Delivery>" % (_t("cbc:ActualDeliveryDate", inv["delivered"]), "<cac:DeliveryLocation><cac:Address><cac:Country><cbc:IdentificationCode>FR</cbc:IdentificationCode></cac:Country></cac:Address></cac:DeliveryLocation>"
                                                     if any(v["cat"] == "K" for v in inv["vat"]) else "") if inv["delivered"] else "")
           + "".join("<cac:PaymentMeans><cbc:PaymentMeansCode>58</cbc:PaymentMeansCode>%s<cac:PayeeFinancialAccount>%s</cac:PayeeFinancialAccount></cac:PaymentMeans>"
                     % (_t("cbc:PaymentDueDate", inv["due_date"]) if credit and not i else "", _t("cbc:ID", a)) for i, a in enumerate(inv["iban"]))
           + ("<cac:PaymentTerms>%s</cac:PaymentTerms>" % _t("cbc:Note", inv["terms"]) if inv["terms"] else "")
           + "".join("<cac:PrepaidPayment><cbc:ID>Für Dritte</cbc:ID>%s</cac:PrepaidPayment>" % money("PaidAmount", v) for v in inv["third"])
           + "".join("<cac:AllowanceCharge>%s%s%s<cac:TaxCategory>%s%s%s</cac:TaxCategory></cac:AllowanceCharge>" % (
               _t("cbc:ChargeIndicator", "true" if c["charge"] else "false"), _t("cbc:AllowanceChargeReason", c["reason"]), money("Amount", c["amount"]), _t("cbc:ID", c["cat"]), percent(c), scheme) for c in inv["charges"])
           + "<cac:TaxTotal>%s%s</cac:TaxTotal>" % (money("TaxAmount", s["tax"]), "".join(
               "<cac:TaxSubtotal>%s%s<cac:TaxCategory>%s%s%s%s%s</cac:TaxCategory></cac:TaxSubtotal>" % (
                   money("TaxableAmount", v["base"]), money("TaxAmount", v["tax"]), _t("cbc:ID", v["cat"]), percent(v), _t("cbc:TaxExemptionReasonCode", CODES.get(v["cat"], "")), _t("cbc:TaxExemptionReason", REASONS.get(v["cat"], "")), scheme)
               for v in inv["vat"]))
           + "<cac:LegalMonetaryTotal>%s%s%s%s%s%s%s%s</cac:LegalMonetaryTotal>" % (
               money("LineExtensionAmount", s["lines"]), money("TaxExclusiveAmount", s["net"]), money("TaxInclusiveAmount", s["gross"]), opt("AllowanceTotalAmount", s["allowances"]),
               opt("ChargeTotalAmount", s["charges"]), opt("PrepaidAmount", s["prepaid"]), opt("PayableRoundingAmount", s["rounding"]), money("PayableAmount", s["due"]))
           + "".join("<cac:%s>%s%s%s%s%s<cac:Item>%s%s<cac:ClassifiedTaxCategory>%s%s%s</cac:ClassifiedTaxCategory></cac:Item><cac:Price>%s</cac:Price></cac:%s>" % (
               item, _t("cbc:ID", i), _t("cbc:" + qty, x["qty"], " unitCode=%s" % quoteattr(x["unit"])), money("LineExtensionAmount", x["net"]), period(x["from"], x["to"]),
               "".join("<cac:AllowanceCharge>%s%s%s</cac:AllowanceCharge>" % (_t("cbc:ChargeIndicator", "true" if k["charge"] else "false"), _t("cbc:AllowanceChargeReason", k["reason"]), money("Amount", k["amount"]))
                       for k in x["charges"]), _t("cbc:Description", x["text"]),
               _t("cbc:Name", x["name"]), _t("cbc:ID", x["cat"]), percent(x), scheme, _t("cbc:PriceAmount", x["price"], ' currencyID="%s"' % inv["currency"]), item) for i, x in enumerate(inv["lines"], 1))
           + "</%s>" % root)
    return ("<?xml version=\"1.0\" encoding=\"%s\"?>\n" % encoding + out).encode(encoding)


# -- as a PDF -------------------------------------------------------------------------------------------------------------------

def written(v):
    """Cents as a German invoice prints them: 1.190,00."""
    return ("-" if v < 0 else "") + "{:,}".format(abs(v) // 100).replace(",", ".") + ",%02d" % (abs(v) % 100)


def visible(inv):
    """What the invoice's page says, line by line."""
    s, d = inv["sums"], lambda x: ".".join(reversed(x.split("-")))
    return [inv["seller"]["name"], "Rechnung Nr. " + inv["number"], "Rechnungsdatum: " + d(inv["date"])] + ["%s %s" % (x["name"], written(x["net"])) for x in inv["lines"][:20]] + [
        "Netto %s EUR" % written(s["net"]), "Umsatzsteuer %s EUR" % written(s["tax"]), "Gesamtbetrag %s EUR" % written(s["gross"])] + (
        ["Bereits gezahlt %s EUR" % written(s["prepaid"]), "Zu zahlen %s EUR" % written(s["due"])] if s["due"] != s["gross"] else []) + ["IBAN " + re.sub("(.{4})(?=.)", r"\1 ", a) for a in inv["iban"]]


def pdf(files, text=(), tree="Names", pack=True):
    """A PDF of one page with these lines of text and these files inside ([(name, bytes)]) -- in its name tree ("Names": flat;
    "Kids": one level down) or only linked from its catalog ("AF")."""
    out, at = [b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n"], [0]

    def add(body):
        at.append(sum(map(len, out))); out.append(b"%d 0 obj\n%s\nendobj\n" % (len(at) - 1, body)); return len(at) - 1

    def stream(head, data, packed=pack):
        z = zlib.compress(data) if packed else data
        return add(b"<< %s%s/Length %d >>\nstream\n%s\nendstream" % (head, b"/Filter /FlateDecode " if packed else b"", len(z), z))
    lit = lambda s: b"(" + s.encode("cp1252", "replace").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"
    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    page_text = stream(b"", b"BT /F1 11 Tf 14 TL 60 780 Td " + b" ".join(lit(ln) + b" Tj T*" for ln in text) + b" ET", False)
    specs = []
    for name, data in files:
        ef = stream(b"/Type /EmbeddedFile /Subtype /text#2Fxml ", data)
        specs.append((name, add(b"<< /Type /Filespec /F %s /UF %s /AFRelationship /Alternative /EF << /F %d 0 R /UF %d 0 R >> >>" % (lit(name), lit(name), ef, ef))))
    names = b"[" + b" ".join(b"%s %d 0 R" % (lit(n), i) for n, i in specs) + b"]"
    node = b"<< /Names %s >>" % names
    if tree == "Kids":
        node = b"<< /Kids [%d 0 R] >>" % add(b"<< /Limits [%s %s] /Names %s >>" % (lit(specs[0][0]), lit(specs[-1][0]), names))
    page = len(at); add(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 595 842] /Contents %d 0 R /Resources << /Font << /F1 %d 0 R >> >> >>" % (page + 1, page_text, font))
    add(b"<< /Type /Pages /Kids [%d 0 R] /Count 1 >>" % page)
    root = add(b"<< /Type /Catalog /Pages %d 0 R %s%s>>" % (page + 1, b"/Names << /EmbeddedFiles %s >> " % node if specs and tree != "AF" else b"",
                                                           b"/AF [%s] " % b" ".join(b"%d 0 R" % i for _, i in specs) if specs else b""))
    start = sum(map(len, out))
    out.append(b"xref\n0 %d\n0000000000 65535 f \n" % len(at) + b"".join(b"%010d 00000 n \n" % x for x in at[1:]) + b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(at), root, start))
    return b"".join(out)


def zugferd(inv, name="factur-x.xml", text=None, xml=None):
    return pdf([(name, xml if xml is not None else cii(inv))], visible(inv) if text is None else text)


NAMES = ("factur-x.xml", "xrechnung.xml", "zugferd-invoice.xml")


def helper(data, data_dir="", layout=False, word=""):
    """The receipt reader's answer (receipt_text._ask) to a PDF made here: the lines of its page, or with the word "invoices" the
    XML files inside it -- as the Mac's helper (receipt_ocr.swift) gives them."""
    if word == "invoices":
        files = []
        for m in re.finditer(rb"/Type /Filespec /F \((.*?)\) .*?/EF << /F (\d+) 0 R", data):
            body = re.search(rb"\n%s 0 obj\n<<(.*?)>>\nstream\n(.*?)\nendstream" % m.group(2), data, re.S)
            name = m.group(1).decode("cp1252").lower()
            if name in NAMES and body:
                files.append({"name": name, "data": base64.b64encode(zlib.decompress(body.group(2)) if b"FlateDecode" in body.group(1) else body.group(2)).decode("ascii")})
        return json.dumps({"files": files[:4], "pages": 1}).encode()
    page = re.search(rb"BT /F1 11 Tf 14 TL 60 780 Td (.*?) ET\nendstream", data, re.S)
    said = [re.sub(rb"\\(.)", rb"\1", x).decode("cp1252") for x in re.findall(rb"\(((?:\\.|[^\\)])*)\) Tj", page.group(1))] if page else []
    return json.dumps({"text": "\n".join(said), "how": "pdf" if said else "none"}).encode()


# -- by chance ------------------------------------------------------------------------------------------------------------------

def some(seed):
    """An invoice by chance (the same seed: the same one): one to many lines, several rates, allowances, charges, prepaid,
    rounding, credit notes, reverse charge, other currencies, texts with every sign XML and HTML trip over."""
    r = random.Random(seed)
    odd = ["Beratung", "Material <b>fett</b> & Kleinteile", "Größe \"XL\" – 3 ‰", "Wartung 'Heizung' > 5 J.", "Miete Lager\u00a0Nord", "日本語 Übersetzung", "=SUMME(A1)", "<script>alert(1)</script>", "Zeile eins\nZeile zwei"]
    whole = r.random() < 0.15 and r.choice(("AE", "K", "G", "E", "O"))          # (one category for the whole invoice)
    rates = [("S", Decimal("19")), ("S", Decimal("7")), ("S", Decimal("5.5")), ("Z", Decimal(0)), ("E", Decimal(0))]
    lines = []
    for _ in range(r.choice((1, 1, 2, 3, 5, 12, 40))):
        cat, rate = (whole, Decimal(0)) if whole else r.choice(rates[:r.choice((1, 2, 2, 3, 5))])
        qty, price = Decimal(r.randint(1, 5000)).scaleb(-r.choice((0, 0, 1, 2, 3))), Decimal(r.randint(1, 2000000)).scaleb(-r.choice((2, 2, 3, 4)))
        net = int((qty * price * 100).quantize(Decimal(1), ROUND_HALF_UP))
        if r.random() < 0.08:
            qty, net = -qty, -net
        own = [{"charge": r.random() < 0.4, "amount": r.randint(1, 3000), "reason": r.choice(("Mengenrabatt", "Zuschlag <Eile>", ""))} for _ in range(r.choice((0, 0, 0, 0, 1, 2)))]
        net += sum(k["amount"] if k["charge"] else -k["amount"] for k in own)
        a = "2026-%02d-01" % r.randint(1, 5) if r.random() < 0.3 else ""
        lines.append(line(net, rate, cat, r.choice(odd), format(qty, "f"), r.choice(("C62", "HUR", "KGM", "MTK", "LS", "XPP")), format(price, "f"), r.choice(("", "", "Nähere Angaben: §§ 1–3")), a, a and a[:8] + "28", own))
    charges = [{"charge": r.random() < 0.5, "amount": r.randint(1, 50000), "reason": r.choice(("Rabatt", "Fracht & Verpackung")), "cat": x["cat"], "rate": x["rate"]} for x in r.sample(lines, min(len(lines), r.choice((0, 0, 1, 2))))]
    date = "2026-%02d-%02d" % (r.randint(1, 5), r.randint(1, 28))
    inv = invoice(lines, number=r.choice(("RE-%d", "2026/%05d", "R%d", "%d")) % r.randint(1, 99999), date=date, type=r.choice(("380",) * 8 + ("381", "381", "384", "389")), currency=r.choice(("EUR",) * 9 + ("CHF",)),
                  charges=charges, iban=r.sample(IBANS, r.choice((0, 1, 1, 1, 2))), notes=r.sample(odd, r.choice((0, 1, 2))), terms=r.choice(("", "Zahlbar ohne Abzug", "#SKONTO#TAGE=14#PROZENT=2.00#\n")),
                  delivered=r.choice(("", date)), profile=r.choice(("en16931", "xrechnung", "extended")), preceding=r.choice(([], [], ["RE-7"])), rounding=0, prepaid=0)
    if whole:
        inv["seller"]["vat_id"], inv["buyer"]["vat_id"] = ("", "") if whole == "O" else ("DE123456788", "FR40303265045" if whole == "K" else "DE987654321")
        inv["delivered"] = inv["delivered"] or date
    more = {"prepaid": r.choice((0, 0, 0, abs(inv["sums"]["gross"]) // 3)), "rounding": r.choice((0,) * 8 + (1, -2))}
    if inv["type"] == "381" and min(inv["sums"]["net"], inv["sums"]["gross"]) < 0:
        inv["type"] = "384"                                 # (a credit note states what is credited: never less than nothing)
    if r.random() < 0.05:
        inv["third"] = [r.randint(1, 9999) for _ in range(r.choice((1, 2)))]; inv["sums"]["due"] += sum(inv["third"])
    if any(more.values()):
        s = inv["sums"]; s.update(more, due=s["gross"] - more["prepaid"] + more["rounding"] + sum(inv["third"])); inv.update(more)
    return inv
