"""An electronic invoice received (EN 16931), read into plain values -- XRechnung as XML (UN/CEFACT CII, UBL 2.1 Invoice and
CreditNote) and the XML inside a ZUGFeRD or Factur-X PDF (taken out of it by the receipt reader in its sandbox, receipt_text).

The file is foreign. It is only ever read, by Python's own XML parser, and:
* no document type, no entities: a file that declares one is refused before the parser sees it -- in whatever encoding it is
  written (it is decoded first, only from a few known encodings, strictly);
* nothing is loaded from anywhere, no link in it is followed, a style sheet it names is ignored;
* limits: its size, its elements, how deep they lie, the time it takes;
* an element that may be there once and is there twice (two totals, two numbers) makes the invoice unreadable -- no other reader
  may see another amount in the same file.

parse() gives the invoice as values and texts (Decimal for money, never a float; no markup -- control and direction marks taken
out). Its sums are worked out again to the cent as EN 16931 asks (BR-CO-10 to BR-CO-17); what does not add up, is missing or not
readable stands in "problems", and an invoice with one is shown but used for nothing (usable). facts() is the little Kontor keeps
of it (receipts.py), shown() the whole invoice for the page, compare() what a PDF's visible text does not say as its XML does."""
from __future__ import annotations

import re
import time
import unicodedata
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Callable, Dict, List, Optional
from xml.etree import ElementTree as ET

from i18n import lang, tr

MAX_XML = 20 * 1024 * 1024              # bytes of the XML (an XRechnung may carry its attachments inside: up to 15 MB of them)
MAX_ELEMENTS = 300000
MAX_DEPTH = 40                          # (a real one: about 12)
MAX_SECONDS = 10
MAX_LINES = 5000                        # lines of the invoice read at most (more: not read, never read in part)
MAX_CHARGES = 500                       # ... allowances and charges of the whole invoice
MAX_RATES = 50                          # ... tax rates
MAX_TEXT = 100000                       # characters of one text at most (more: not read, never read in part)
SHOWN_LINES = 1000                      # ... shown at most
CENT = Decimal("0.01")
ENCODINGS = {"utf-8": "utf-8", "utf8": "utf-8", "us-ascii": "ascii", "ascii": "ascii", "iso-8859-1": "iso-8859-1", "latin1": "iso-8859-1",
             "iso-8859-15": "iso-8859-15", "windows-1252": "cp1252", "cp1252": "cp1252"}
# the names of the XML inside a PDF (ZUGFeRD 2, Factur-X, XRechnung in a PDF), as the standards set them
EMBEDDED = ("factur-x.xml", "xrechnung.xml", "zugferd-invoice.xml")

_CII = "urn:un:unece:uncefact:data:standard:"
_UBL = "urn:oasis:names:specification:ubl:schema:xsd:"
ROOTS = {"{%sCrossIndustryInvoice:100}CrossIndustryInvoice" % _CII: "cii", "{%sInvoice-2}Invoice" % _UBL: "ubl",
         "{%sCreditNote-2}CreditNote" % _UBL: "ubl"}
OLD_ROOT = "{urn:ferd:CrossIndustryDocument:invoice:1p0}CrossIndustryDocument"           # ZUGFeRD 1.0 (2014): before EN 16931
KNOWN = {"%sCrossIndustryInvoice:100" % _CII, "%sReusableAggregateBusinessInformationEntity:100" % _CII, "%sUnqualifiedDataType:100" % _CII,
         "%sQualifiedDataType:100" % _CII, _UBL + "Invoice-2", _UBL + "CreditNote-2", _UBL + "CommonAggregateComponents-2",
         _UBL + "CommonBasicComponents-2"}
_FILES = frozenset(("AttachmentBinaryObject", "EmbeddedDocumentBinaryObject"))     # a file inside the invoice: only named, its bytes not kept
# UNTDID 1001: a credit note (its amounts are positive and lower what is owed); 389, 261: written by the customer ("Gutschrift" of
# § 14 Abs. 2 Satz 2 UStG) -- 389 is an invoice all the same: it is owed to the supplier
CREDIT = frozenset(("81", "83", "261", "262", "296", "308", "381", "396", "420", "458", "532"))
SELF_BILLED = frozenset(("389", "261", "527"))
PARTIAL = ("minimum", "basicwl")        # profiles that are no invoice, only a help for booking one (BMF 15.10.2024): the PDF counts
NO_INVOICE = frozenset(("325", "751"))   # a pro forma invoice; figures only for booking
TAX_FREE = frozenset(("Z", "E", "AE", "K", "G", "O"))


class Unreadable(ValueError):
    """Not an electronic invoice Kontor reads -- why, in the user's words; code: which reason."""

    def __init__(self, code: str):
        super().__init__(tr("er_x_%s" % code))
        self.code = code


# -- the XML, as a small tree ---------------------------------------------------------------------------------------------------

class Node:
    """An element: its name without the namespace (one of a foreign namespace keeps it and is found by nothing)."""
    __slots__ = ("name", "attrs", "kids", "parts", "size")

    def __init__(self, name: str, attrs: Dict[str, str]):
        self.name, self.attrs, self.kids, self.parts, self.size = name, attrs, [], [], 0

    def all(self, path: str) -> List["Node"]:
        """Every element at the path (names with / between them), in the order of the file."""
        found = [self]
        for name in path.split("/"):
            found = [k for n in found for k in n.kids if k.name == name]
        return found

    def one(self, path: str) -> Optional["Node"]:
        """The element at the path, None without one -- the invoice is refused where there are two: which counts?"""
        found = self.all(path)
        if len(found) > 1:
            raise Unreadable("twice")
        return found[0] if found else None

    def text(self) -> str:
        return _clean("".join(self.parts))

    def said(self, path: str) -> str:
        """The text at the path, "" without one (two: refused)."""
        n = self.one(path)
        return n.text() if n is not None else ""

    def first(self, path: str) -> str:
        """The first text at the path that is not empty -- for what only informs."""
        return next((x for x in (n.text() for n in self.all(path)) if x), "")


def _clean(s: str) -> str:
    """A text of the file for people: without control and direction marks (one could make a number read as another), blanks at
    its ends and more than one in a row; its lines kept."""
    lines = s.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    for i, ln in enumerate(lines):
        if not ln.isprintable():                           # (nothing but signs one sees and plain blanks: as it is)
            ln = "".join(" " if c == "\t" or unicodedata.category(c) in ("Zs", "Zl", "Zp") else "" if unicodedata.category(c) in ("Cc", "Cf", "Co", "Cs", "Cn") else c for c in ln)
        lines[i] = re.sub(" {2,}", " ", ln).strip()
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


class _Tree:
    """What the parser tells, as nodes -- within the limits."""

    def __init__(self) -> None:
        self.root: Optional[Node] = None
        self.stack: List[Node] = []
        self.count = 0

    def start(self, tag: str, attrs: Dict[str, str]) -> None:
        self.count += 1
        if self.count > MAX_ELEMENTS:
            raise Unreadable("big")
        if len(self.stack) >= MAX_DEPTH:
            raise Unreadable("deep")
        ns, _, local = tag[1:].partition("}") if tag[:1] == "{" else ("", "", tag)
        n = Node(local if ns in KNOWN and self.stack else tag, attrs)
        if self.stack:
            self.stack[-1].kids.append(n)
        else:
            if tag not in ROOTS:                          # (said at once: nothing of another file is read on)
                raise Unreadable("old" if tag == OLD_ROOT else "other")
            self.root = n
        self.stack.append(n)

    def end(self, tag: str) -> None:
        self.stack.pop()

    def data(self, s: str) -> None:
        n = self.stack[-1] if self.stack else None
        if n is not None:
            n.size += len(s)
            if n.name not in _FILES:
                if n.size > MAX_TEXT:                    # (never a text read in part)
                    raise Unreadable("big")
                n.parts.append(s)

    def doctype(self, name: str, pubid: Any, system: Any) -> None:
        raise Unreadable("doctype")

    def close(self) -> Optional[Node]:
        return self.root


def _decoded(data: bytes) -> str:
    """The file as text: by its byte order mark, else the encoding it names, else UTF-8 -- one of a few, and strictly: a byte that
    does not fit is an error, never a sign in its place."""
    if not data.strip():
        raise Unreadable("empty")
    if len(data) > MAX_XML:
        raise Unreadable("big")
    if data[:3] == b"\xef\xbb\xbf":
        codec = "utf-8-sig"
    elif data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        codec = "utf-16"
    else:
        m = re.match(rb"\s*<\?xml[^>]{0,200}?\sencoding\s*=\s*[\"']([A-Za-z0-9._-]{1,40})[\"']", data[:400])
        codec = ENCODINGS.get(m.group(1).decode("ascii").lower() if m else "utf-8", "")
    if not codec:
        raise Unreadable("encoding")
    try:
        text = data.decode(codec)
    except (UnicodeDecodeError, LookupError):
        raise Unreadable("encoding")
    if "\0" in text:                                       # (UTF-16 without its mark, or no text at all)
        raise Unreadable("encoding")
    return text


def tree(data: bytes) -> Node:
    """The XML of an electronic invoice as nodes -- Unreadable for anything else, whatever it holds."""
    text = _decoded(data)
    if "<!DOCTYPE" in text or "<!ENTITY" in text:          # (before the parser sees it: entities could blow up inside one piece)
        raise Unreadable("doctype")
    until = time.monotonic() + MAX_SECONDS
    target = _Tree()
    p = ET.XMLParser(target=target)
    try:
        for at in range(0, len(text), 1 << 16):
            p.feed(text[at:at + (1 << 16)])                # (text, not bytes: the encoding is settled, a declaration of it ignored)
            if time.monotonic() > until:
                raise Unreadable("slow")
        root = p.close()
    except (ET.ParseError, UnicodeError):
        raise Unreadable("broken")
    if root is None:
        raise Unreadable("broken")
    return root


# -- its values -----------------------------------------------------------------------------------------------------------------

_DECIMAL = re.compile(r"[+-]?(?:[0-9]{1,12}(?:\.[0-9]{0,12})?|\.[0-9]{1,12})")          # xs:decimal: no exponent, no comma, no blank
_DAY = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})(?:Z|[+-][0-9]{2}:[0-9]{2})?")       # xs:date
_DAY_102 = re.compile(r"([0-9]{4})([0-9]{2})([0-9]{2})")                                 # CII, format 102


def _number(s: str) -> Optional[Decimal]:
    return Decimal(s) if _DECIMAL.fullmatch(s) else None


class _Notes:
    """What is wrong with the invoice, as it is read: [code, what, …] -- texts only when shown (problem_text), in the language set."""

    def __init__(self) -> None:
        self.problems: List[List[str]] = []
        self.currency = ""                               # the invoice's: an amount in another one is none of it

    def add(self, *what: str) -> None:
        if list(what) not in self.problems:
            self.problems.append(list(what))

    def money(self, n: Optional[Node], field: str) -> Optional[Decimal]:
        """An amount in whole cents -- None: not there; one that cannot be read, or not in cents: a problem."""
        if n is None:
            return None
        other = n.attrs.get("currencyID") or self.currency
        if self.currency and other != self.currency:
            self.add("currencies", field)
        v = _number(n.text())
        if v is None or v != v.quantize(CENT):
            self.add("amount", field)
            return None
        return v.quantize(CENT)

    def rate(self, n: Optional[Node]) -> Optional[Decimal]:
        """A tax rate in percent -- one that is none (not a number, below 0, above 100): a problem."""
        if n is None or not n.text():
            return None
        v = _number(n.text())
        if v is None or not 0 <= v <= 100:
            self.add("amount", "rate")
            return None
        return v.normalize() if v else Decimal(0)

    def day(self, s: str, field: str, pattern: "re.Pattern" = _DAY) -> str:
        """A day as YYYY-MM-DD -- "": not there; one that is none, or outside 1990 to a year from today: a problem."""
        if not s:
            return ""
        m = pattern.fullmatch(s)
        try:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None
        except ValueError:
            d = None
        if d is None or not date(1990, 1, 1) <= d <= date.today() + timedelta(days=366 if field == "date" else 3660):
            self.add("day", field)
            return ""
        return d.isoformat()


def _iban(s: str) -> str:
    """An IBAN without blanks, "" where it is none (its country's length, its check digits)."""
    from receipt_text import IBAN_LENGTH, _iban_ok
    s = re.sub(r"\s", "", s).upper()
    return s if IBAN_LENGTH.get(s[:2]) == len(s) and _iban_ok(s) else ""


def _profile(guideline: str) -> str:
    g = guideline.lower()
    for word, name in (("minimum", "minimum"), ("basicwl", "basicwl"), ("xrechnung", "xrechnung"), ("extended", "extended"), (":basic", "basic"),
                       ("peppol", "peppol"), ("en16931", "en16931")):
        if word in g:
            return name
    return "other"


def parse(data: bytes) -> Dict[str, Any]:
    """The invoice in an XML file, as values (see _cii and _ubl for the fields), with "problems" -- Unreadable: it is none."""
    root = tree(data)
    notes = _Notes()
    inv = (_cii if ROOTS[root.name] == "cii" else _ubl)(root, notes)
    inv["iban"] = [x for x in dict.fromkeys(_iban(a) for a in inv["accounts"]) if x]
    inv["bad_iban"] = [a for a in inv["accounts"] if a and not _iban(a)]
    inv["profile"] = _profile(inv["guideline"])
    inv["credit"] = root.name.endswith("}CreditNote") or inv["type"] in CREDIT
    inv["self_billed"] = inv["type"] in SELF_BILLED
    inv["skonto"] = _skonto(inv["terms"])
    if not inv["from"] and not inv["to"]:                  # the time of the service: the period, else the day delivered, else those of its lines
        days = [d for ln in inv["lines"] for d in (ln["from"], ln["to"]) if d]
        inv["from"], inv["to"] = (inv["delivered"], inv["delivered"]) if inv["delivered"] else (min(days), max(days)) if days else ("", "")
    _check(inv, notes)
    inv["problems"] = notes.problems
    return inv


def inside(files: List[Dict[str, Any]]) -> Dict[str, Any]:
    """The invoice among the files taken out of a PDF (receipt_text.invoices_of: only those with one of the names EMBEDDED) --
    exactly one: with two, nobody can tell which counts."""
    if len(files) != 1:
        raise Unreadable("twice" if files else "empty")
    return parse(files[0]["data"])


def _some(nodes: List[Node], most: int) -> List[Node]:
    """These elements -- an invoice with more than any has is refused, never read in part."""
    if len(nodes) > most:
        raise Unreadable("big")
    return nodes


def _cii(root: Node, notes: _Notes) -> Dict[str, Any]:
    """UN/CEFACT Cross Industry Invoice (XRechnung in CII, ZUGFeRD 2, Factur-X)."""
    day = lambda n, path, field: _cii_day(n, path, field, notes)
    doc = root.one("ExchangedDocument") or Node("", {})
    trade = root.one("SupplyChainTradeTransaction") or Node("", {})
    agreed = trade.one("ApplicableHeaderTradeAgreement") or Node("", {})
    delivery = trade.one("ApplicableHeaderTradeDelivery") or Node("", {})
    pay = trade.one("ApplicableHeaderTradeSettlement") or Node("", {})
    sums = pay.one("SpecifiedTradeSettlementHeaderMonetarySummation") or Node("", {})
    currency = notes.currency = pay.said("InvoiceCurrencyCode")
    taxes = sums.all("TaxTotalAmount")
    mine = [n for n in taxes if n.attrs.get("currencyID", currency) == currency]
    if len(mine) > 1:
        raise Unreadable("twice")
    lines = []
    for ln in _some(trade.all("IncludedSupplyChainTradeLineItem"), MAX_LINES):
        info = ln.one("AssociatedDocumentLineDocument") or Node("", {})
        if info.said("LineStatusReasonCode").upper() in ("GROUP", "INFORMATION"):        # (EXTENDED: a heading or a sum of other lines -- not added up)
            continue
        settle, price = ln.one("SpecifiedLineTradeSettlement") or Node("", {}), ln.one("SpecifiedLineTradeAgreement/NetPriceProductTradePrice") or Node("", {})
        qty, tax = ln.one("SpecifiedLineTradeDelivery/BilledQuantity"), settle.one("ApplicableTradeTax") or Node("", {})
        lines.append({"id": info.said("LineID"), "name": ln.first("SpecifiedTradeProduct/Name"), "text": ln.first("SpecifiedTradeProduct/Description"),
                      "qty": _number(qty.text()) if qty is not None else None, "unit": qty.attrs.get("unitCode", "") if qty is not None else "",
                      "price": _number(price.said("ChargeAmount")), "per": _number(price.said("BasisQuantity")),
                      "net": notes.money(settle.one("SpecifiedTradeSettlementLineMonetarySummation/LineTotalAmount"), "line"),
                      "cat": tax.said("CategoryCode"), "rate": notes.rate(tax.one("RateApplicablePercent")),
                      "from": day(settle, "BillingSpecifiedPeriod/StartDateTime", "from"), "to": day(settle, "BillingSpecifiedPeriod/EndDateTime", "to"),
                      "charges": [{"charge": _yes(c.said("ChargeIndicator/Indicator")), "amount": notes.money(c.one("ActualAmount"), "charge"), "reason": c.first("Reason")}
                                  for c in _some(settle.all("SpecifiedTradeAllowanceCharge"), MAX_CHARGES)]})
    charges = [{"charge": _yes(c.said("ChargeIndicator/Indicator")), "amount": notes.money(c.one("ActualAmount"), "charge"), "reason": c.first("Reason"),
                "cat": c.first("CategoryTradeTax/CategoryCode"), "rate": notes.rate(c.one("CategoryTradeTax/RateApplicablePercent"))}
               for c in _some(pay.all("SpecifiedTradeAllowanceCharge"), MAX_CHARGES)]
    charges += [{"charge": True, "amount": notes.money(c.one("AppliedAmount"), "charge"), "reason": c.first("Description"),
                 "cat": c.first("AppliedTradeTax/CategoryCode"), "rate": notes.rate(c.one("AppliedTradeTax/RateApplicablePercent"))}
                for c in _some(pay.all("SpecifiedLogisticsServiceCharge"), MAX_CHARGES)]              # (EXTENDED: carriage)
    amount = lambda name, field: notes.money(sums.one(name), field)
    prepaid = amount("TotalPrepaidAmount", "prepaid")
    means = pay.all("SpecifiedTradeSettlementPaymentMeans")
    return {
        "syntax": "cii", "guideline": root.said("ExchangedDocumentContext/GuidelineSpecifiedDocumentContextParameter/ID"),
        "number": doc.said("ID"), "type": doc.said("TypeCode"), "date": day(doc, "IssueDateTime", "date"),
        "notes": [x for x in (n.first("Content") for n in doc.all("IncludedNote")) if x], "currency": currency,
        "due_date": next((d for d in (day(t, "DueDateDateTime", "due_date") for t in pay.all("SpecifiedTradePaymentTerms")) if d), ""),
        "terms": "\n".join(x for x in (n.first("Description") for n in pay.all("SpecifiedTradePaymentTerms")) if x),
        "from": day(pay, "BillingSpecifiedPeriod/StartDateTime", "from"), "to": day(pay, "BillingSpecifiedPeriod/EndDateTime", "to"),
        "delivered": day(delivery, "ActualDeliverySupplyChainEvent/OccurrenceDateTime", "delivered"),
        "buyer_ref": agreed.first("BuyerReference"), "order": agreed.first("BuyerOrderReferencedDocument/IssuerAssignedID"),
        "contract": agreed.first("ContractReferencedDocument/IssuerAssignedID"),
        "preceding": [x for x in (n.first("IssuerAssignedID") for n in pay.all("InvoiceReferencedDocument")) if x],
        "seller": _cii_party(agreed.one("SellerTradeParty")), "buyer": _cii_party(agreed.one("BuyerTradeParty")),
        "payee": pay.first("PayeeTradeParty/Name"), "ref": pay.first("PaymentReference"),
        "accounts": [x for x in (n.first("PayeePartyCreditorFinancialAccount/IBANID") for n in means) if x],
        "lines": lines, "charges": charges,
        "vat": [{"cat": n.said("CategoryCode"), "rate": notes.rate(n.one("RateApplicablePercent")), "base": notes.money(n.one("BasisAmount"), "vat_base"),
                 "tax": notes.money(n.one("CalculatedAmount"), "vat_tax"), "reason": n.first("ExemptionReason")} for n in _some(pay.all("ApplicableTradeTax"), MAX_RATES)],
        "test": _yes(root.said("ExchangedDocumentContext/TestIndicator/Indicator")),
        "third": [notes.money(n.one("ActualAmount"), "third") for n in _some(pay.all("SpecifiedFinancialAdjustment"), MAX_CHARGES)],          # (EXTENDED, BT-179)
        "sums": {"lines": amount("LineTotalAmount", "lines"), "allowances": amount("AllowanceTotalAmount", "allowances"),
                 "charges": amount("ChargeTotalAmount", "charges"), "net": amount("TaxBasisTotalAmount", "net"),
                 "tax": notes.money(mine[0] if mine else None, "tax"), "gross": amount("GrandTotalAmount", "gross"), "prepaid": prepaid,
                 "rounding": amount("RoundingAmount", "rounding"), "due": amount("DuePayableAmount", "due")},
        "files": [{"name": a.attrs.get("filename", "") or d.first("IssuerAssignedID"), "bytes": a.size * 3 // 4}
                  for d in agreed.all("AdditionalReferencedDocument") for a in d.all("AttachmentBinaryObject")],
    }


def _cii_day(n: Node, path: str, field: str, notes: _Notes) -> str:
    at = n.one(path)
    if at is None:
        return ""
    d = at.one("DateTimeString")
    if d is None or d.attrs.get("format", "102") != "102":
        notes.add("day", field)
        return ""
    return notes.day(d.text(), field, _DAY_102)


def _cii_party(n: Optional[Node]) -> Dict[str, Any]:
    n = n or Node("", {})
    ids = [(x.attrs.get("schemeID", ""), x.text()) for x in n.all("SpecifiedTaxRegistration/ID")]
    a = "PostalTradeAddress/"
    return {"name": n.said("Name"), "trade": n.first("SpecifiedLegalOrganization/TradingBusinessName"),
            "street": [x for x in (n.first(a + "LineOne"), n.first(a + "LineTwo"), n.first(a + "LineThree")) if x], "zip": n.first(a + "PostcodeCode"),
            "city": n.first(a + "CityName"), "country": n.first(a + "CountryID"), "vat_id": next((x for s, x in ids if s == "VA"), ""),
            "tax_no": next((x for s, x in ids if s == "FC"), ""), "contact": n.first("DefinedTradeContact/PersonName") or n.first("DefinedTradeContact/DepartmentName"),
            "phone": n.first("DefinedTradeContact/TelephoneUniversalCommunication/CompleteNumber"), "email": n.first("DefinedTradeContact/EmailURIUniversalCommunication/URIID")}


def _ubl(root: Node, notes: _Notes) -> Dict[str, Any]:
    """UBL 2.1 Invoice and CreditNote (XRechnung in UBL, Peppol BIS Billing)."""
    credit = root.name.endswith("}CreditNote")
    kind, line, qty_name = ("CreditNoteTypeCode", "CreditNoteLine", "CreditedQuantity") if credit else ("InvoiceTypeCode", "InvoiceLine", "InvoicedQuantity")
    currency = notes.currency = root.said("DocumentCurrencyCode")
    in_mine = lambda t: (t.one("TaxAmount") or Node("", {})).attrs.get("currencyID", currency) == currency
    taxes = [t for t in root.all("TaxTotal") if in_mine(t)]
    if len(taxes) > 1:
        raise Unreadable("twice")
    tax = taxes[0] if taxes else Node("", {})
    sums = root.one("LegalMonetaryTotal") or Node("", {})
    lines = []
    for ln in _some(root.all(line), MAX_LINES):
        qty, cat, price = ln.one(qty_name), ln.one("Item/ClassifiedTaxCategory") or Node("", {}), ln.one("Price") or Node("", {})
        lines.append({"id": ln.said("ID"), "name": ln.first("Item/Name"), "text": ln.first("Item/Description"), "qty": _number(qty.text()) if qty is not None else None,
                      "unit": qty.attrs.get("unitCode", "") if qty is not None else "", "price": _number(price.said("PriceAmount")),
                      "per": _number(price.said("BaseQuantity")), "net": notes.money(ln.one("LineExtensionAmount"), "line"), "cat": cat.said("ID"),
                      "rate": notes.rate(cat.one("Percent")), "from": notes.day(ln.first("InvoicePeriod/StartDate"), "from"),
                      "to": notes.day(ln.first("InvoicePeriod/EndDate"), "to"),
                      "charges": [{"charge": _yes(c.said("ChargeIndicator")), "amount": notes.money(c.one("Amount"), "charge"), "reason": c.first("AllowanceChargeReason")}
                                  for c in _some(ln.all("AllowanceCharge"), MAX_CHARGES)]})
    amount = lambda name, field: notes.money(sums.one(name), field)
    party = lambda name: _ubl_party(root.one(name + "/Party"))
    means = root.all("PaymentMeans")
    return {
        "syntax": "ubl", "guideline": root.said("CustomizationID"), "number": root.said("ID"), "type": root.said(kind) or ("381" if credit else ""),
        "date": notes.day(root.said("IssueDate"), "date"), "notes": [x for x in (n.text() for n in root.all("Note")) if x], "currency": currency,
        "due_date": notes.day(root.said("DueDate") or root.first("PaymentMeans/PaymentDueDate"), "due_date"),
        "terms": "\n".join(x for x in (n.text() for n in root.all("PaymentTerms/Note")) if x),
        "from": notes.day(root.first("InvoicePeriod/StartDate"), "from"), "to": notes.day(root.first("InvoicePeriod/EndDate"), "to"),
        "delivered": notes.day(root.first("Delivery/ActualDeliveryDate"), "delivered"), "buyer_ref": root.first("BuyerReference"),
        "order": root.first("OrderReference/ID"), "contract": root.first("ContractDocumentReference/ID"),
        "preceding": [x for x in (n.text() for n in root.all("BillingReference/InvoiceDocumentReference/ID")) if x],
        "seller": party("AccountingSupplierParty"), "buyer": party("AccountingCustomerParty"), "payee": root.first("PayeeParty/PartyName/Name"),
        "ref": root.first("PaymentMeans/PaymentID"), "accounts": [x for x in (n.first("PayeeFinancialAccount/ID") for n in means) if x],
        "lines": lines,
        "charges": [{"charge": _yes(c.said("ChargeIndicator")), "amount": notes.money(c.one("Amount"), "charge"), "reason": c.first("AllowanceChargeReason"),
                     "cat": c.first("TaxCategory/ID"), "rate": notes.rate(c.one("TaxCategory/Percent"))} for c in _some(root.all("AllowanceCharge"), MAX_CHARGES)],
        "vat": [{"cat": n.said("TaxCategory/ID"), "rate": notes.rate(n.one("TaxCategory/Percent")), "base": notes.money(n.one("TaxableAmount"), "vat_base"),
                 "tax": notes.money(n.one("TaxAmount"), "vat_tax"), "reason": n.first("TaxCategory/TaxExemptionReason")} for n in _some(tax.all("TaxSubtotal"), MAX_RATES)],
        "test": False, "third": [notes.money(n.one("PaidAmount"), "third") for n in _some(root.all("PrepaidPayment"), MAX_CHARGES)],          # (XRechnung's extension, BG-DEX-09)
        "sums": {"lines": amount("LineExtensionAmount", "lines"), "allowances": amount("AllowanceTotalAmount", "allowances"),
                 "charges": amount("ChargeTotalAmount", "charges"), "net": amount("TaxExclusiveAmount", "net"), "tax": notes.money(tax.one("TaxAmount"), "tax"),
                 "gross": amount("TaxInclusiveAmount", "gross"), "prepaid": amount("PrepaidAmount", "prepaid"),
                 "rounding": amount("PayableRoundingAmount", "rounding"), "due": amount("PayableAmount", "due")},
        "files": [{"name": a.attrs.get("filename", "") or d.first("ID"), "bytes": a.size * 3 // 4}
                  for d in root.all("AdditionalDocumentReference") for a in d.all("Attachment/EmbeddedDocumentBinaryObject")],
    }


def _ubl_party(n: Optional[Node]) -> Dict[str, Any]:
    n = n or Node("", {})
    ids = [(s.first("TaxScheme/ID").upper(), s.first("CompanyID")) for s in n.all("PartyTaxScheme")]
    a = "PostalAddress/"
    return {"name": n.said("PartyLegalEntity/RegistrationName") or n.first("PartyName/Name"), "trade": n.first("PartyName/Name"),
            "street": [x for x in (n.first(a + "StreetName"), n.first(a + "AdditionalStreetName"), n.first(a + "AddressLine/Line")) if x],
            "zip": n.first(a + "PostalZone"), "city": n.first(a + "CityName"), "country": n.first(a + "Country/IdentificationCode"),
            "vat_id": next((x for s, x in ids if s == "VAT"), ""), "tax_no": next((x for s, x in ids if s != "VAT"), ""), "contact": n.first("Contact/Name"),
            "phone": n.first("Contact/Telephone"), "email": n.first("Contact/ElectronicMail")}


def _yes(s: str) -> bool:
    return s.strip().lower() in ("true", "1")


_SKONTO = re.compile(r"#SKONTO#TAGE=([0-9]{1,3})#PROZENT=([0-9]{1,2}(?:\.[0-9]{1,2})?)#(?:BASISBETRAG=([0-9]{1,12}(?:\.[0-9]{1,2})?)#)?")


def _skonto(terms: str) -> List[Dict[str, Any]]:
    """The cash discounts an XRechnung names in its terms (BT-20: #SKONTO#TAGE=14#PROZENT=2.00#)."""
    return [{"days": int(m.group(1)), "percent": Decimal(m.group(2)), "base": Decimal(m.group(3)) if m.group(3) else None} for m in _SKONTO.finditer(terms)]


# -- does it add up? ------------------------------------------------------------------------------------------------------------

def _check(inv: Dict[str, Any], notes: _Notes) -> None:
    """The invoice worked out again: what must be there, and every sum to the cent. Only the tax of a rate may be off by what
    rounding it per line or per piece instead of once gives (half a cent each, a euro at most: BR-CO-17). A line's amount that is
    not its quantity at its price is no problem -- the norm does not ask for it, its own examples have such lines (gross prices,
    insurance) --, only said at the line (_line_right, shown)."""
    s, no = inv["sums"], Decimal(0)
    if inv["profile"] in PARTIAL:                           # (a help for booking, no invoice: its figures are not all there)
        notes.add("partial")
        return
    if inv["type"] in NO_INVOICE or inv["test"]:
        notes.add("test" if inv["test"] else "proforma")
    if inv["credit"] and any((s[k] or no) < 0 for k in ("net", "gross", "due")):       # (a credit note states what is credited; with a minus nobody can tell who pays whom)
        notes.add("credit_sign")
    for field, there in (("number", inv["number"]), ("date", inv["date"]), ("seller", inv["seller"]["name"]), ("currency", re.fullmatch("[A-Z]{3}", inv["currency"])),
                         ("lines", inv["lines"]), ("vat", inv["vat"])):
        if not there and not (field == "date" and ["day", "date"] in notes.problems):
            notes.add("missing", field)
    for field in ("net", "gross", "due"):
        if s[field] is None and ["amount", field] not in notes.problems:
            notes.add("missing", field)
    if s["tax"] is None and any(v["tax"] for v in inv["vat"]) and ["amount", "tax"] not in notes.problems:
        notes.add("missing", "tax")
    if notes.problems:                                     # (something is not there or not read: no sum can be worked out from it)
        return
    val = lambda field: s[field] if s[field] is not None else no
    if any(x["net"] is None for x in inv["lines"]) or any(c["amount"] is None for c in inv["charges"] + [c for x in inv["lines"] for c in x["charges"]]) or any(v["base"] is None or v["tax"] is None for v in inv["vat"]):
        notes.add("missing", "amounts")
        return
    add = lambda xs: sum(xs, no)

    def same(what: str, worked_out: Decimal, stated: Decimal) -> None:
        if worked_out != stated:
            notes.add("sum", what, _plain(worked_out), _plain(stated))
    lines = add(x["net"] for x in inv["lines"])
    off, on = add(c["amount"] for c in inv["charges"] if not c["charge"]), add(c["amount"] for c in inv["charges"] if c["charge"])
    if s["lines"] is not None:
        same("lines", lines, s["lines"])                                        # BR-CO-10
    same("allowances", off, val("allowances"))                                  # BR-CO-11
    same("charges", on, val("charges"))                                         # BR-CO-12
    same("net", lines - off + on, s["net"])                                     # BR-CO-13
    same("vat_base", add(v["base"] for v in inv["vat"]), s["net"])              # (each base is the sum of its lines: BR-S-08 and its like)
    same("tax", add(v["tax"] for v in inv["vat"]), val("tax"))                  # BR-CO-14
    same("gross", s["net"] + val("tax"), s["gross"])                            # BR-CO-15
    due, third = s["gross"] - val("prepaid") + val("rounding"), add(x for x in inv["third"] if x)
    s["third"] = third if third and due != s["due"] and due + third == s["due"] else None
    same("due", due + (s["third"] or no), s["due"])                             # BR-CO-16 (with what is collected for others: BR-FXEXT-CO-16)
    if abs(val("rounding")) > 1:                                                # (a rounding of more than a euro is none)
        notes.add("rounding", _plain(val("rounding")))
    seen = set()
    for v in inv["vat"]:
        key = (v["cat"], v["rate"] or no)
        if key in seen:
            notes.add("twice")
        seen.add(key)
        if v["cat"] in TAX_FREE and (v["tax"] or v["rate"]):
            notes.add("tax_free")
        elif v["cat"] not in TAX_FREE:
            if v["rate"] is None:
                notes.add("missing", "rate")
                continue
            of_it = lambda xs: [x for x in xs if x["cat"] == v["cat"] and (x["rate"] or no) == v["rate"]]
            rounded = 1 + len(of_it(inv["charges"])) + add(max(Decimal(1), min(abs(x["qty"] or no), Decimal(200))) + len(x["charges"]) for x in of_it(inv["lines"]))
            right = (v["base"] * v["rate"] / 100).quantize(CENT, ROUND_HALF_UP)  # BR-CO-17
            if abs(right - v["tax"]) > min(max(CENT, Decimal("0.005") * rounded), Decimal(1)):
                notes.add("vat_rate", _plain(v["rate"]), _plain(right), _plain(v["tax"]))
    of = lambda cat, rate: add(x["net"] for x in inv["lines"] if (x["cat"], x["rate"] or no) == (cat, rate)) \
        + add(c["amount"] if c["charge"] else -c["amount"] for c in inv["charges"] if (c["cat"], c["rate"] or no) == (cat, rate))
    if all(x["cat"] for x in inv["lines"]) and all(c["cat"] for c in inv["charges"]):       # each rate's base from its own lines (BR-S-08 ...)
        for v in inv["vat"]:
            if of(v["cat"], v["rate"] or no) != v["base"]:
                notes.add("vat_lines", _plain(v["rate"] or no), _plain(of(v["cat"], v["rate"] or no)), _plain(v["base"]))


def _line_net(x: Dict[str, Any]) -> Decimal:
    """What a line comes to: its quantity at its price (for so many pieces), with its own allowances and charges."""
    own = sum((c["amount"] if c["charge"] else -c["amount"] for c in x["charges"] if c["amount"] is not None), Decimal(0))          # (one not readable: said as a problem)
    return x["qty"] * x["price"] / (x["per"] or 1) + own


def _line_right(x: Dict[str, Any]) -> bool:
    """Is a line's amount its quantity at its price? Two cents may be rounded, and what the figures written leave open: half a unit
    of the last place of the price (at least cents) for each piece, and of a quantity with decimals. True where one of them is not
    there: nothing to work out (as Peppol's R120, wider by what the figures leave open)."""
    if x["qty"] is None or x["price"] is None or x["net"] is None or (x["per"] is not None and x["per"] <= 0) \
            or any(c["amount"] is None for c in x["charges"]):
        return True
    place = lambda v: Decimal(1).scaleb(-max(2, -v.as_tuple().exponent)) / 2
    per = x["per"] or 1
    open_ = abs(x["qty"] / per) * place(x["price"]) + (abs(x["price"] / per) * place(x["qty"]) if x["qty"] != x["qty"].to_integral_value() else 0)
    return abs(_line_net(x) - x["net"]) <= 2 * CENT + open_


def _plain(v: Optional[Decimal]) -> str:
    """A decimal as digits with a point, never with an exponent."""
    return "" if v is None else format(v, "f")


def problem_text(p: List[str], amount: Callable[[str], str] = lambda s: s) -> str:
    """One problem in the user's words (amount: how a figure is written)."""
    code, args = p[0], list(p[1:])
    if code in ("missing", "amount", "day", "currencies"):
        return tr("er_p_%s" % code, tr("er_f_%s" % args[0]))
    if code in ("sum", "vat_rate", "vat_lines"):                # (the first: which sum, which rate)
        what = tr("er_f_%s" % args[0]) if code == "sum" else args[0] if lang() == "en" else args[0].replace(".", ",")
        return tr("er_p_%s" % code, what, amount(args[1]), amount(args[2]))
    return tr("er_p_%s" % code, *[amount(a) for a in args])


def usable(f: Optional[dict]) -> bool:
    """May Kontor use what an invoice (or the facts kept of it) says? Only one read whole, with every sum right."""
    return bool(f) and not f.get("error") and not f.get("problems")


# -- what is kept, what is shown --------------------------------------------------------------------------------------------------

def facts(inv: Dict[str, Any]) -> Dict[str, Any]:
    """The little that is kept of an invoice, as JSON: who, which number, when, the amounts (in cents: whole numbers), the tax per
    rate, the IBANs, the problems -- not its lines, notes or addresses (the file is the original; shown() reads it anew)."""
    c = lambda v: None if v is None else int((v * 100).to_integral_value())
    s = inv["sums"]
    return {"profile": inv["profile"], "syntax": inv["syntax"], "number": inv["number"][:100], "date": inv["date"], "from": inv["from"], "to": inv["to"],
            "seller": inv["seller"]["name"][:120], "currency": inv["currency"][:3], "credit": inv["credit"], "type": inv["type"][:4],
            "country": next((x for x in (inv["seller"]["vat_id"][:2].upper(), inv["seller"]["country"].upper()) if re.fullmatch("[A-Z]{2}", x)), ""),          # (its VAT number's, else its address's)
            "net": c(s["net"]), "tax": c(s["tax"] if s["tax"] is not None else Decimal(0)), "gross": c(s["gross"]), "prepaid": c(s["prepaid"]) or 0, "due": c(s["due"]),
            "vat": [{"cat": v["cat"][:2], "rate": _plain(v["rate"] or Decimal(0)), "base": c(v["base"]), "tax": c(v["tax"])} for v in inv["vat"][:50]],
            "iban": inv["iban"][:5], "skonto": [_plain(x["percent"]) for x in inv["skonto"][:5]], "problems": inv["problems"][:20]}


def _figure(s: str) -> str:
    """An amount ("-1190.00") as the user's language writes it."""
    whole, _, cents = s.lstrip("-").partition(".")
    text = "{:,}".format(int(whole or 0)) + "." + (cents + "00")[:max(2, len(cents))]
    return ("\u2212" if s.startswith("-") else "") + (text if lang() == "en" else text.replace(",", "\0").replace(".", ",").replace("\0", "."))


def problem_texts(problems: List[List[str]]) -> List[str]:
    return [problem_text(p, _figure) for p in problems]


def told(f: Dict[str, Any]) -> Dict[str, Any]:
    """The facts kept of an invoice (or {"error": code}) for the page: amounts in cents, what is wrong with it in words, and what
    the PDF's visible text does not say as its data do ("differs", each with the value the data hold)."""
    if f.get("error"):
        return {"error": tr("er_x_%s" % f["error"])}
    value = {"number": f["number"], "date": f["date"] if lang() == "en" else ".".join(reversed(f["date"].split("-"))), "iban": ", ".join(f["iban"])}
    said = lambda k: "%s %s" % (tr("er_f_%s" % k), value[k] if k in value else _figure(_plain(Decimal(f[k]) / 100)))
    part = f.get("compared")                                # (not at all, or only its first pages: said -- never "nothing differs")
    return dict({k: f[k] for k in ("number", "date", "from", "to", "seller", "currency", "credit", "net", "tax", "gross", "due", "iban")},
                problems=problem_texts(f["problems"]), differs=[said(k) for k in f.get("differs") or []], compared=tr("er_verglichen_%s" % part) if part else "")


def shown(inv: Dict[str, Any]) -> Dict[str, Any]:
    """The whole invoice for the page: every value as text or a plain number written with a point -- no markup, nothing of the file
    but these texts, each cut to a length."""
    cut = lambda s, n: s if len(s) <= n else s[:n] + " …"
    charge = lambda c: {"charge": c["charge"], "amount": _plain(c["amount"]), "reason": cut(c["reason"], 200)}
    party = lambda p: dict({k: cut(v, 200) for k, v in p.items() if k != "street"}, street=[cut(x, 200) for x in p["street"][:3]])
    return {"profile": inv["profile"], "syntax": inv["syntax"], "number": cut(inv["number"], 100), "type": cut(inv["type"], 4), "credit": inv["credit"],
            "self_billed": inv["self_billed"], "date": inv["date"], "due_date": inv["due_date"], "from": inv["from"], "to": inv["to"],
            "currency": inv["currency"][:3], "seller": party(inv["seller"]), "buyer": party(inv["buyer"]), "payee": cut(inv["payee"], 200),
            "buyer_ref": cut(inv["buyer_ref"], 100), "order": cut(inv["order"], 100), "contract": cut(inv["contract"], 100),
            "preceding": [cut(x, 100) for x in inv["preceding"][:20]], "notes": [cut(x, 5000) for x in inv["notes"][:20]],
            "terms": cut(re.sub(r"\n{2,}", "\n", _SKONTO.sub("", inv["terms"])).strip(), 2000),
            "skonto": [{"days": x["days"], "percent": _plain(x["percent"]), "base": _plain(x["base"])} for x in inv["skonto"][:5]],
            "iban": inv["iban"][:5], "bad_iban": [cut(x, 60) for x in inv["bad_iban"][:5]], "ref": cut(inv["ref"], 200),
            "lines": [{"id": cut(x["id"], 20), "name": cut(x["name"], 300), "text": cut(x["text"], 2000), "qty": _plain(x["qty"]), "unit": cut(_clean(x["unit"]), 10),
                       "price": _plain(x["price"]), "per": _plain(x["per"]), "net": _plain(x["net"]), "cat": cut(x["cat"], 2), "rate": _plain(x["rate"]),
                       "from": x["from"], "to": x["to"], "charges": [charge(c) for c in x["charges"][:20]],
                       "reckoned": "" if _line_right(x) else _plain(_line_net(x).quantize(CENT, ROUND_HALF_UP))} for x in inv["lines"][:SHOWN_LINES]],
            "more_lines": max(0, len(inv["lines"]) - SHOWN_LINES),
            "charges": [charge(x) for x in inv["charges"][:200]],
            "vat": [{"cat": cut(v["cat"], 2), "rate": _plain(v["rate"]), "base": _plain(v["base"]), "tax": _plain(v["tax"]), "reason": cut(v["reason"], 300)}
                    for v in inv["vat"][:50]],
            "sums": {k: _plain(v) for k, v in inv["sums"].items()}, "files": [{"name": cut(_clean(x["name"]), 200), "bytes": x["bytes"]} for x in inv["files"][:50]]}


def fields(f: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """The facts of an invoice Kontor may use, as what a receipt's text says by fixed rules (receipt_text.read_fields: amounts in
    euros and cents) -- to find its transaction (receipt_text.candidates): what is to pay first, then the whole amount, then either
    less a discount it grants; "waits": it asks for a transfer still to come; {} where nothing of it counts."""
    if not usable(f):
        return {}
    due, gross = abs(f["due"]), abs(f["gross"])
    totals = [x for x in dict.fromkeys((due, gross)) if x]
    off: Dict[str, str] = {}
    for p in f.get("skonto") or []:
        for x in totals:
            less = int((Decimal(x) * (100 - Decimal(p)) / 100).quantize(Decimal(1), ROUND_HALF_UP))
            if less > 0 and less not in totals:
                off.setdefault("%.2f" % (less / 100), p)
    return {"total": (totals or [0])[0] / 100, "totals": [x / 100 for x in totals], "discounts": off, "amounts": [x / 100 for x in totals], "dates": [f["date"]], "ibans": list(f["iban"]),
            "issuer": f["seller"], "number": f["number"], "credit": bool(f["credit"]) != ((f["due"] or f["gross"]) < 0), "currency": f["currency"],
            "waits": f["due"] > 0 and bool(f["iban"])}


def as_text(inv: Dict[str, Any]) -> str:
    """The invoice as plain lines, for whoever reads texts (the assistant's model): the file's values as written there, amounts
    with a comma, every line and sum named -- what is not in it is not there."""
    v = shown(inv)
    money = lambda x: "" if x == "" else "%s %s" % (_figure_de(x), v["currency"])
    part = lambda x: "%s: %s" % (" ".join(y for y in ("Zuschlag" if x["charge"] else "Nachlass", x["reason"]) if y), money(x["amount"]))
    who = lambda p: ", ".join(x for x in (p["name"], *p["street"], " ".join(y for y in (p["zip"], p["city"]) if y), p["country"], "USt-IdNr. " + p["vat_id"] if p["vat_id"] else "") if x)
    out = [("Gutschrift " if v["credit"] else "Rechnung ") + v["number"], "Rechnungsdatum " + v["date"], "Rechnungssteller: " + who(v["seller"]), "Kunde: " + who(v["buyer"])]
    out += [k + " " + x for k, x in (("Leistung von", v["from"]), ("Leistung bis", v["to"]), ("Fällig am", v["due_date"]), ("Bestellung", v["order"]), ("Vertrag", v["contract"])) if x]
    for x in v["lines"]:
        out.append("Position %s: %s, Menge %s %s, Einzelpreis %s, netto %s, USt %s %%" % (x["id"], x["name"], _figure_de(x["qty"], 0) if x["qty"] else "–", x["unit"], money(x["price"]), money(x["net"]), _figure_de(x["rate"], 0) if x["rate"] else "0"))
        out += ["  " + part(c) for c in x["charges"]]
        if x["text"]:
            out.append("  " + re.sub(r"\s+", " ", x["text"])[:500])
    if v["more_lines"]:
        out.append("... %d more lines" % v["more_lines"])
    out += [part(x) for x in v["charges"]]
    out.append("Netto " + money(v["sums"]["net"]))
    out += ["USt %s %% auf %s: %s%s" % (_figure_de(x["rate"], 0) if x["rate"] else "0", money(x["base"]), money(x["tax"]), " (%s)" % x["reason"] if x["reason"] else "") for x in v["vat"]]
    out.append("Brutto " + money(v["sums"]["gross"]))
    if v["sums"]["prepaid"]:
        out.append("Bereits gezahlt " + money(v["sums"]["prepaid"]))
    if v["sums"].get("third"):
        out.append("Für Dritte kassiert " + money(v["sums"]["third"]))
    out.append("Zu zahlen " + money(v["sums"]["due"]))
    out += ["IBAN " + x for x in v["iban"]] + (["Zahlungsbedingungen: " + v["terms"]] if v["terms"] else []) + ["%s %% Skonto bei Zahlung in %s Tagen" % (_figure_de(x["percent"], 0), x["days"]) for x in v["skonto"]] + v["notes"]
    return "\n".join(out)


def _figure_de(s: str, least: int = 2) -> str:
    """An amount ("-1190.00") as German documents write it: -1.190,00 (least: decimals at least)."""
    whole, _, cents = s.lstrip("-").partition(".")
    cents = cents.rstrip("0").ljust(least, "0")
    return ("-" if s.startswith("-") else "") + "{:,}".format(int(whole or 0)).replace(",", ".") + ("," + cents if cents else "")


def view(inv: Dict[str, Any], pdf: bool) -> Dict[str, Any]:
    """The invoice as the page shows it: {"invoice": shown, "problems": [what does not add up, in words], "pdf": it sits in a PDF}."""
    return {"invoice": shown(inv), "problems": problem_texts(inv["problems"]), "pdf": pdf}


# -- a PDF's visible text against its XML -----------------------------------------------------------------------------------------

def _written(cents: int) -> "re.Pattern":
    """An amount as a person writes it, without its sign: 1.190,00, 1 190,00, 1'190.00, 1190,00 -- and 1.190,- or 1190 € where it has no cents."""
    whole, rest = divmod(abs(cents), 100)
    groups = "{:,}".format(whole).split(",")
    figure = r"[.,'’\u00a0\u202f ]?".join(groups)
    tail = r"[.,]%02d(?![0-9])" % rest
    return re.compile(r"(?<![0-9])(?<![0-9][.,'’])" + figure + ("(?:%s%s)" % (tail, r"|[.,][-–—]|(?![.,]?[0-9])") if rest == 0 else tail))


def _number_there(number: str, text: str) -> bool:
    """Does an invoice number stand in a text -- whatever blanks and dashes a PDF makes of it, but whole: RE-1 is not in RE-15."""
    flat = lambda s: re.sub(r"[\s\u00a0\u202f\u00ad\u200b\u2010-\u2015\u2212-]", "", s).casefold()
    want = flat(number)
    if not want:
        return True
    gap = r"[\s\u00a0\u202f\u00ad\u200b\u2010-\u2015\u2212-]*"
    # (a letter or digit straight behind it: another number, a digit straight before it too -- a word before it is its label)
    return re.search((r"(?<![0-9])" if want[0].isdigit() else "") + gap.join(re.escape(c) for c in want) + (r"(?![0-9])" if want[-1].isdigit() else r"(?![^\W\d_])"), text.casefold()) is not None


def _day_written(day: str, text: str) -> bool:
    """A day in another way of writing it than the rules for receipts read: 10-03-2026, 10. 03. 2026 -- or with a month in a
    language Kontor does not know (10 mars 2026): then nobody can say it is another day."""
    y, m, d = day.split("-")
    if re.search(r"(?<![0-9])0?%d\s?[-./]\s?0?%d\s?[-./]\s?%s(?![0-9])" % (int(d), int(m), y), text):
        return True
    return any(not _KNOWN_MONTH.match(w.group(1)) for w in re.finditer(r"(?<![0-9])0?%d\.?\s([^\W\d_]{3,12})\.?,?\s%s(?![0-9])" % (int(d), y), text))


_KNOWN_MONTH = re.compile(r"(?i)jan|feb|mär|mae|mar(?:ch|\b)|apr|ma[iy]\b|jun[ie]?\b|jul[iy]?\b|aug|sep|o[kc]t|nov|de[zc]")


def comparable(text: str) -> bool:
    """Is there enough text to compare an invoice's data with (a page that is only a picture nobody could read: none)?"""
    return len(re.sub(r"\s", "", text or "")) >= 20


def compare(f: Dict[str, Any], text: str, cut: bool = False) -> List[str]:
    """What the facts of a PDF's XML say that its visible text does not: "number", "date", "gross", "due", "iban" -- [] where all of
    them stand there, or there is no text to compare. cut: not the whole text was read (many pages) -- then only number and date,
    which stand on the first page."""
    from receipt_text import _dates_in, _ibans
    if not usable(f) or not comparable(text):
        return []
    out = []
    if not _number_there(f["number"], text):
        out.append("number")
    if f["date"] not in {d.isoformat() for ln in text.splitlines() for _, d in _dates_in(ln)} and not _day_written(f["date"], text):
        out.append("date")
    if cut:
        return out
    if not _written(f["gross"]).search(text):
        out.append("gross")
    if f["due"] and f["due"] != f["gross"] and not _written(f["due"]).search(text):
        out.append("due")
    if set(f["iban"]) - set(_ibans(text.upper())):           # (each of them: one more in the data than on the page is an account nobody sees)
        out.append("iban")
    return out
