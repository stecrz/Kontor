# tax — Steuer
A yearly summary for the tax return, per entity (each area: the private one and each company) and year – compiled from what is
categorised in MoneyMoney, not tax advice. Toolbar: Jahr (every year with booked transactions, plus the current one; the current
year is incomplete) and Bereich (name; its kind – privat, Gesellschaft, GbR, GmbH – unless the name says it; for a company the user's share). All figures
are sums of booked transactions of that entity's accounts in that calendar year by booking date (a payment at the turn of
the year in the year chosen under tax.turn), in € (inflows positive, outflows negative). Left
out everywhere: transfers (counter IBAN of an own account of the entity, the user's transfer categories, Kontor's repayment, value
and mirror bookings – known by Kontor's mark in a booking Kontor made, never by one in the text of a bank payment, which its
sender wrote), portfolios, accounts set to "nicht bilanzieren" and guarantees, bookings on asset accounts (value
bookings are no income) and on loan accounts (only their interest counts, as Schuldzinsen), and accounts kept in another currency
(Kontor does not convert: a note below the cards names them). Alpha: still being finished.

## tax.cards — Kennzahlen des Jahres
"Einnahmen (kategorisiert)": the sum of all categories whose total for the year is positive (each category netted first).
"Ausgaben (kategorisiert)": the sum of all categories whose total is negative. Both in whole €, both including the rental
categories – but not a property's price, purchase costs or deposit below the rental category (no income, no expense: the
purchase is written off as AfA, a deposit is owed back). "Schuldzinsen": interest and fees booked on the entity's loan and receivable accounts in the year (bookings whose
text contains Zins, Gebühr, Entgelt, Provision, Bereitstellung or Kontor's interest mark) – negative = paid. "Ohne Kategorie":
orange "N Umsätze" = booked transactions of the year without a category (that would count here), green "keine" = none; below
the orange pill their sum in € with cents and a link to them under Umsätze & Belege. Below the cards, only if the entity has accounts in another
currency: "Nicht enthalten, da in anderer Währung geführt" with those accounts and their currencies – none of their amounts is in
any figure of this page (never converted into euros).

## tax.turn — Jahreswechsel (10-Tage-Regel)
Only for the private area and partnerships (asset_partnership, trading_partnership), only where there is a case. Payments booked from
22.12. to 10.01. that recur (the same category and payer – IBAN, else name – or the same loan account's interest: another payment a
month or a quarter away with at least two others, or half a year or a year away) and that may belong to the year next to the one
they were paid in (§ 11 EStG: paid and due within ten days of the turn of the year). Rows: the payments touching the year shown –
paid in it at its start or end, or paid at its edge in the year before or after. Datum = booking date; Zahlung = the name (purpose as
tooltip), below it the category (or "Schuldzinsen <loan>") and why Kontor proposes the other year; Betrag; at the iPhone the date
stands in the line below the name and Zählt in below the payment. Why: "Im Text: <month year>" (the purpose
names January of the next year for a payment in December, or December of the year before for interest paid in January),
"Zweite Zahlung im Dezember, keine im Januar", "Regelmäßig, im Voraus gezahlt" (December, paid in advance: rent, Hausgeld,
premiums), "Regelmäßig, nachträglich gezahlt" (January, interest and fees for the time before); "Von dir gewählt" where there is no
proposal but your choice. Zählt in = the year the payment counts in on this whole page: "Vorschlag <year>" (orange, open:
counts in the year paid until chosen; "Offen" where there is no proposal), a year (your choice for this payment), "<year>, auch künftig" (your rule for every payment
of this series at the same turn of the year, later years too). Not proposed: payments of wages, capital income, donations,
church tax, taxes, what counts for no tax, a property's price or deposit, a partnership's money to or from its partners.
Heading: "N offen" = payments not decided yet; "Vorschläge übernehmen" sets each open one to Kontor's proposal.

## tax.invoicedate — Rechnungsdatum fehlt
Only where there is something to do. The receipts linked to the payments that count in the tax of the year shown (privately: those
whose category belongs to a tax position, interest of a loan, rental; partnerships and companies: every booked payment of the area)
that are invoices (Belegart "Rechnung": the user's choice, else Kontor's proposal from the receipt's text, else – linked to a
transaction – an invoice) and have no invoice date yet. The income tax does not need it (it counts the day paid); the advance VAT
and the tax adviser do – the list is the work left. Datum = the booking date of the payment the receipt was linked to; Beleg = the
file name (opens it), below it the payment's name (at the iPhone with its date); Betrag = the payment's amount; Rechnungsdatum =
the kind (Rechnung / Unterlage – an Unterlage, a contract or information, needs no date and leaves the list) and the date field
(orange: empty), beside it "Vorschlag <Datum>" where Kontor read one from the receipt's text (the date right behind Rechnungsdatum,
Invoice date, Belegdatum …, else behind a plain "Datum", else the only date in it where its line tells of no delivery, due day,
order or period; several different ones: none – rather none than a wrong one). The kind read: an invoice where one of its first
lines starts with an invoice's title, even below a reference to a contract or policy. Nothing is entered without a click (a typed
date once the field is left); a date entered leaves the list. Heading: "N Rechnungen" = how many have no invoice date; "Kontor
liest noch N Belege …" = receipts whose file is on the Mac now and whose text is still to be read (in the background, once each;
one the reader failed on again on another day, at most three times; only the proposal is kept); "Vorschläge übernehmen" enters
every proposed date at once (not where one was entered meanwhile).

## tax.rental — Vermietung je Objekt
One column per rental object: each property's category as linked on its page (the object is its last level, e.g. "Parkweg" for
"Muster GbR \ Parkweg"; the levels above it are free) with its further categories named there, the kind the category's last
level; without a linked category, by the names "<rental category> \ <object> \ <kind>" (the rental category is set under Konten &
Regeln → Steuer), a category with only two levels counting for "(allgemein)". In a partnership that only manages its assets,
VAT kept for the whole area (not below a property) counts under "(allgemein)" as kind Umsatzsteuer: with the option to tax, VAT
received with the rent is income, VAT paid an expense. Loan interest that fits no object: "(Darlehen ohne Objekt)" – a column
only beside real objects and without an AfA field (without any object the table is not shown, the interest stands in the card
Schuldzinsen; one line says so). Rows, each the year's sum per object: the indented kinds that brought money in (e.g.
Mieteinnahmen), then "Einnahmen" = their sum; the indented kinds that cost (e.g. Hausgeld, red), then "Werbungskosten (ohne
Zinsen/AfA)" = their sum. Left out, read from the levels below the branch as in the cash flow: the property's price, purchase
costs, sale and selling costs and building work that raises its value (written off by AfA, not deducted; a sale is no income
from letting), a deposit, a loan's repayment and money of the partners – all in the position "Vermietung: Kauf, Verkauf,
Modernisierung, Kaution, Tilgung". "Schuldzinsen <loan>" = interest and fees on that loan account (assigned to an object under
Konten & Regeln → Steuer, else to the property whose loan it is on its page, else to the only object; an early repayment charge
is no interest here: paid on a sale it is a cost of selling). "AfA (manuell)" = the year's depreciation as a positive amount: the
value entered here (in the field), else the depreciation of the object's active calculation (matched by the last part of its
category, else its name; grey in the empty field), else 0. "Ergebnis (Überschuss / Verlust)" = Einnahmen + Werbungskosten +
Schuldzinsen − AfA (green surplus, red loss; 0,00 grey). "davon Anteil N %" (companies only) = Ergebnis × the user's share.
The figures follow an AfA typed in as soon as its field is left.

## tax.positions — Steuerpositionen / Oberkategorien
Every category with booked transactions in the year, grouped. For the private entity "Steuerpositionen": the position the user
assigned to the category (Konten & Regeln → Steuer), else one guessed from the name (e.g. Gehalt → Anlage N, Dividenden → Anlage
KAP, Spenden → Sonderausgaben, Handwerker → § 35a, Wohnen → nicht abziehbar); rental categories always "Anlage V (Vermietung)" –
except a property's price, purchase costs, sale, selling costs, building work that raises its value, a deposit, a repayment and
money of the partners, which stand in a group of their own, "Vermietung: Kauf, Verkauf, Modernisierung, Kaution, Tilgung (weder
Einnahme noch Ausgabe)", also for a company (they are in no object's figures and in neither card) –,
the rest "ohne Zuordnung". For a company "Oberkategorien": grouped by top-level category (the rental categories under the rental
category's own name). Group rows: position name and its sum.
Indented rows below: category (A › B; for a company without the top category its group row names), Betrag = its sum in the year, Umsätze = number of transactions. Groups alphabetical, categories by
size of the amount.
