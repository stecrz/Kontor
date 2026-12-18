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

## tax.rental — Vermietung je Objekt
One column per rental object, found only from category names "<rental category> \ <object> \ <kind>" (e.g. Vermietung \
Musterstraße \ Mieteinnahmen; the rental category is set under Konten & Regeln → Steuer); a category with only two levels counts
for "(allgemein)", loan interest that fits no object for "(Darlehen ohne Objekt)" – a column only beside real objects and without an
AfA field (interest of a loan alone is no rental: without any object the table is not shown, the interest stands in the card
Schuldzinsen; then one line says so). Rows, each the year's sum per object, the parts above their sum: the indented
kinds that brought money in (e.g. Mieteinnahmen), then "Einnahmen" = their sum (the kinds with a positive total); the indented kinds that cost (e.g.
Hausgeld, red), then "Werbungskosten (ohne Zinsen/AfA)" = their sum (the kinds with a negative total). Categories named as the property's price or purchase costs ("… › Kaufpreis", "… › Kaufnebenkosten") or as building work that raises its value ("… › Modernisierung", "… › Anbau", "… › Umbau") are left out: acquisition and production costs are written off (AfA), not deducted. "Schuldzinsen <loan>" = interest and fees on that loan
account (assigned to an object under Konten & Regeln → Steuer, or to the only object automatically). "AfA (manuell)" = the year's
depreciation as a positive amount: the value entered here for this year (in the field), else the depreciation of the object's active
calculation under Immobilien (matched by the last part of its rental category, else its name; grey in the empty field), else 0. "Ergebnis (Überschuss / Verlust)" = Einnahmen + Werbungskosten +
Schuldzinsen − AfA (green surplus, red loss; 0,00 grey – also in the two sum rows above). "davon Anteil N %" (companies only) = Ergebnis × the user's share in the company, coloured as the Ergebnis.
The figures follow an AfA typed in as soon as its field is left.

## tax.positions — Steuerpositionen / Oberkategorien
Every category with booked transactions in the year, grouped. For the private entity "Steuerpositionen": the position the user
assigned to the category (Konten & Regeln → Steuer), else one guessed from the name (e.g. Gehalt → Anlage N, Dividenden → Anlage
KAP, Spenden → Sonderausgaben, Handwerker → § 35a, Wohnen → nicht abziehbar); rental categories always "Anlage V (Vermietung)" –
except a property's price, building work that raises its value, purchase costs and deposit, which stand in a group of their own,
"Vermietung: Kauf, Modernisierung und Kaution (weder Einnahme noch Ausgabe)", also for a company (they are in no object's figures and in neither card) –,
the rest "ohne Zuordnung". For a company "Oberkategorien": grouped by top-level category (the rental categories under the rental
category's own name). Group rows: position name and its sum.
Indented rows below: category (A › B; for a company without the top category its group row names), Betrag = its sum in the year, Umsätze = number of transactions. Groups alphabetical, categories by
size of the amount.
