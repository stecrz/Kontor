# tax — Steuer
The left part of the page Steuer (tabs Steuerübersicht, Anlage V, Umsatzsteuer, Ausschüttung, Steuerberater; right of the thin line: accounting).
A yearly summary for the tax return, per entity (each area: the private one and each company) and year – compiled from what is
categorised in MoneyMoney, not tax advice. Toolbar: Jahr (every year with booked transactions, plus the current one; the current
year is incomplete; the page opens with last year until 31 July, as its return is being made – the tab Umsatzsteuer only in January (with the permanent extension in February too) –, then
with the current one) and Bereich (name; its kind – privat, Gesellschaft, GbR, GmbH – unless the name says it; for a company the user's share). All figures
are sums of booked transactions of that entity's accounts in that calendar year by booking date (a payment at the turn of
the year in the year chosen under tax.turn), in € (inflows positive, outflows negative). Left
out everywhere: transfers (counter IBAN of an own account of the entity, the user's transfer categories, Kontor's repayment, value
and mirror bookings – known by Kontor's mark in a booking Kontor made, never by one in the text of a bank payment, which its
sender wrote), portfolios, accounts set to "nicht bilanzieren" and guarantees, bookings on asset accounts (value
bookings are no income) and on loan accounts (only their interest counts, as Schuldzinsen; and what somebody else paid for the
entity, booked in a capital account or another account of what is owed under what it was for: it counts on that day as if the bank
had paid it, giving the money back does not), and accounts kept in another currency
(Kontor does not convert: a note below the cards names them).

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

## tax.penalty — Vorfälligkeitsentschädigung
Only for the private area and partnerships that only manage assets, only in a year with one: each early repayment charge booked in the
year ("Vorfälligkeit…" in the text of a booking in a loan's account, or below a property's category). Rows: Datum = booking date,
Zahlung = the name (purpose as tooltip), below it the loan's account or the category, Betrag, Steuerlich = the user's choice for
this booking: "Umschuldung, weiter vermietet: Schuldzinsen" – it counts as interest of that loan (its object as in
tax.rental; Anlage V: Schuldzinsen); "Verkauf oder privat: zählt nicht" – no expense of letting (a cost of the sale); "Offen" (orange) – not
counted until chosen. "N offen" = charges not decided. A company with a profit (GmbH, KG) always deducts it, without this
table.

## tax.invoicedate — Rechnungsdatum fehlt
Only where there is something to do (an electronic invoice whose sums are right has its date and is not here). The receipts linked to the payments that count in the tax of the year shown (privately: those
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

## tax.vat — Umsatzsteuer
The page's second tab (Steuer → Umsatzsteuer): the advance VAT return (Umsatzsteuer-Voranmeldung, form USt 1 A) of an area that
files one – set per area under Konten & Regeln → Steuer (accounts.vat). Kontor only works the figures out; the return is filed by
hand in ELSTER. Toolbar: Jahr, Bereich (only the areas that file one), "Einstellungen" (to Konten & Regeln → Steuer). With no such
area: a note with a link there.
Overview: one row per month (quarterly: per quarter) of the year. Zeitraum (the link opens it below), Frist = the day the return
is due (the 10th after the period, with Dauerfristverlängerung a month later; on a Saturday, Sunday or a public holiday all over
Germany the next working day – a state's own holidays are not known), Zahllast = Kz 83, Status: "läuft" (the period is not over),
"vor Beginn" (it ended before the area's first payment and nothing counts in it: nothing to file), "offen" (over, not yet due), "überfällig" (past the day
due, not marked filed), "abgegeben" (marked filed, the figures unchanged since), "geändert" (marked filed, a figure moved since –
an invoice date entered, a rate or a category changed: a corrected return is due).
Below it the period opened (the first to do – geändert, überfällig, offen –, else the last one over): its state, the day due, the
day marked filed; after a change a note names the numbers that moved. "Als abgegeben markieren" keeps the figures of now with the
day (in the settings; never in a settings package, nor replaced by one); after a change "Berichtigung als abgegeben markieren";
"Nicht abgegeben" takes the mark back. Where the return was filed by the payments and only the leases move it now, the note says so
("Abgegeben war die Miete nach der Zahlung, jetzt zählt sie nach dem Mietvertrag …").

## tax.vatform — Formular und ELSTER
Above the numbers: "Formular <year>" = the official form (Vordruckmuster USt 1 A, published by the BMF for each year) whose lines
and field names the table uses – the year's own (vat.FORMS: 2023 to 2025 checked against ELSTER's "Anleitung", 2026 and 2027 on
the form itself), or one you read in from the ministry's PDF; a year without either uses the newest known, marked "ungeprüft"
(tooltip: which). A line taken from another year carries "ungeprüft" by its name – to be compared in ELSTER. "In ELSTER öffnen ↗" opens ELSTER's form for the return in the
user's browser (outside Kontor; Kontor itself never connects to ELSTER – no sending, no ERiC, no remote control of the portal).

## tax.vatformnew — Formular fehlt noch
Only in a year Kontor holds no form for: lines and names are the last known form's, the amounts and numbers still hold. "Beim BMF
suchen ↗" opens the ministry's site in the user's browser (it publishes the form around the end of December; Kontor never fetches
it). "PDF einlesen" reads on the Mac which line each number stands on and keeps only that; refused, with the number named, where a
number is missing, stands twice or its row says something else. A later version of Kontor with the form replaces what was read.

## tax.vatkz — Kennzahlen der Voranmeldung
The figures of the period opened, by ELSTER's numbers (Kennzahl), in the order of the form from its top (Zeile = its line on the
year's form, Feld im Formular = the field's name as the form prints it; Kontor's own short words in the tooltip; at the iPhone the
line below the name): always 81 = sales at 19 % net (without the VAT), 86 = sales at 7 % net, 48 = tax-free sales without input
tax deduction (§ 4 Nr. 8–29 UStG, e.g. a flat let for living), 66 = input tax from invoices, 83 = the payment due (negative: a
refund); only where not 0: 73 = base of a plot bought with the option where the buyer owes the tax (§ 13b Abs. 2 Nr. 3 UStG),
74 = the tax on it (19 % of Kz 73 in whole euros), 67 = the same deducted as input tax (§ 15 Abs. 1 S. 1 Nr. 4 UStG – assumed fully
deductible, as with the option), 50 = of the taxable sales above, the base lowered as uncollectible (§ 17 Abs. 2 Nr. 1; only a reduction,
entered as a positive amount, while the line above holds it with its minus: ELSTER takes nothing negative here), 37 = of the input tax above, the part
lowered as uncollectible, positive too, 39 = the special prepayment of the permanent extension, deducted (the year's
last return). 81, 86, 48, 73, 50 in whole euros (the cents cut off, as ELSTER takes them), the rest to the cent. Eintragen = the
value as typed in ELSTER (a click copies it and selects the next number, so the form is filled from the top: return copies it; a
copied one shows ✓ until another period or area is opened); Steuer = the tax ELSTER works out on 81 (19 %) and 86 (7 %) – at the
iPhone below the name; Kz 83 = that tax + Kz 74 − Kz 66 − Kz 67 − Kz 39 (50 and 37 are contained in the numbers above them); after
a change "abgegeben: <value>" under each number that moved.
Not covered: splitting input tax of mixed use (§ 15 Abs. 4), the correction of input tax under § 15a, reverse charge other than a
plot bought with the option, EU trade.

## tax.vatnotes — Hinweise zur Voranmeldung
Below the numbers, each only where it applies: "Zu N Ausgaben liegt keine Rechnung in Kontor – X € Vorsteuer" = the payments of Kz 66 with no receipt that is an
invoice (nor a contract, "Unterlage", linked to this payment or an earlier one of the same amount to the same payee, where there
are several), and the input tax in them -- contained in Kz 66 all the same ("Anzeigen": those payments; also said under Offen while
the return is due, where the area's invoices are kept in Kontor); "N Ausgaben ohne Rechnungsdatum" = with an invoice that has no
date (link to Steuer →
Rechnungsdatum fehlt), payments that do not fit their e-invoice and invoices whose tax the user owes (tax.vateinvoice), "N Zahlungen ohne Kategorie – nicht enthalten" (link to them), "Steuersatz von N Kategorien nur vorgeschlagen" (link to Konten & Regeln → Steuer), accounts in another
currency (in no figure, never converted), and in December of a monthly return with Dauerfristverlängerung: the special prepayment
(Kz 39) is not deducted while no payment is marked as it (link: the area's payments of the year).
Notes about the leases (tax.vatrent), each with a link: a payment that looks like a tenant's rent but comes from a payer the lease
does not name (not counted on top – enter the payer in the lease), a lease without a payer, with a rate no number fits or not
readable (its rent counts by the payment), a lease whose rate differs from its category's (the lease counts), rent counted only from
the property's first booking (the lease began long before: enter the transfer in the register, tab AfA), the rent of the month the
property was sold (not paid here by a tenant who paid the month before: the buyer's, not counted), the part of a payment that is a
deposit by its purpose ("Miete … und Kaution": not taxed; "Zahlung ansehen" opens it), rent received without a lease in Kontor (counted by the payment).
"X € der Zahlung sind Verzugszinsen und Mahnkosten" (link: "Zahlung ansehen") = the part of a tenant's payment that pays the interest and costs of a reminder made in
Kontor (damages, not a sale: UStAE 1.3): in no figure of the return, by agreed and by received amounts alike; the property's net
account and the form for letting count it without VAT.

### tax.vatnotes.back — Erstattung in einem anderen Zeitraum
"<Name>, <Betrag>: zählt im <Zeitraum>, das Geld floss aber im <Zeitraum>" = money back (a refund of a cost, a sale paid back; not a
returned debit) that counts by the date the user entered for its invoice or the month its purpose names, in another period than the
one it was paid in – where the law puts it (§ 17 Abs. 1 S. 8 UStG, BFH V R 56/06). Named in both periods, the figures unchanged
until "Im <Zeitraum> zählen" marks it as a correction (§ 17, tax.vat_of; undone in the payment's side panel, "Umsatzsteuer"). Where
the payment has a VAT of its own that differs from its category's: a link to the payment instead.

## tax.vatrent — Miete nach Mietvertrag
Only for an area taxed by what was agreed (Soll) with leases (properties, tab Mieter): per lease of the period opened Soll = the
rent its lease states for these months, gross (net rent, utilities, heating and VAT; the balance a service charge statement made in
these months claims on top), Gezahlt = what was paid for these months so far, whenever it came, Differenz = Soll − Gezahlt. The name
leads to the lease. Below it the property; "… vor der ersten Buchung – unbekannt" = due before the area's first booking in Kontor
(paid or not is not known); "davon … uneinbringlich" = given up (tax.vatlost). The return (Kz 81, 86, 48) counts the Soll, not the
payments (vat_rent.py): a month's rent with the month it is for, whenever due or paid (§ 13 Abs. 1 Nr. 1a UStG); paid before that
month: in the month received, as far as received; paid too much: when received, less again when paid back; a debit returned changes
nothing – the rent is owed again (also when the bank's name stands on it: found by its amount). A payment belongs to the lease whose
payer it is from and pays the month its text names, else the oldest rent due, then a statement, then the months ahead; of several
leases of one payer first the one whose rooms the text names or whose open rent it pays to the cent (as on the tab Mieter); "Nachzahlung"
pays the rent still open, a balance of a statement not made in Kontor counts when paid. What a tenant pays into a category that is
no letting (a bill of yours) is no rent: by itself. A service charge statement: a balance owed counts in the month of the statement,
a credit lowers the month it is paid out in or kept from the rent of. A rent stage with "Vereinbart" (properties.leases.editor):
the difference for the months before counts in the month it was agreed in ("Miete rückwirkend geändert"). After a change from Ist to Soll ("ab" under accounts.vat) the
months before stay taxed as they are paid.

## tax.vatlost — Offene Miete
What is overdue at the end of the period opened (until today, if it still runs): tenant, month, day due, the amount open (gross).
"Vorschlag" = overdue for 90 days or more, or of a lease that has ended; the others folded ("N weitere offene Posten"). "Uneinbringlich"
(only you decide; possible while the period is not marked filed) takes the open part back in this period: Kz 81 or 86 lower by its
net amount, the same as a reduction in Kz 50 (§ 17 Abs. 2 Nr. 1 UStG; tax-free rent only lowers Kz 48). Being late is not enough –
the money must no longer be expected. What the tenant pays after all counts again in the month paid ("doch noch gezahlt").
"In diesem Zeitraum als uneinbringlich berichtigt": those given up in it, "Zurücknehmen" drops the correction. Kept in Kontor's
settings (tax.vat_lost), nothing in MoneyMoney.

## tax.vateinvoice — Vorsteuer aus der E-Rechnung
At a payment that has an electronic invoice whose sums are right: "aus der E-Rechnung <number>" = its input tax is the one the invoice states instead of the category's
rate, for the part paid (instalment, discount, final invoice after advances: tax × paid ÷ gross, all payments together the tax to the
cent), never more than that (§ 15 Abs. 1 UStG) – paid twice or too much adds nothing, all of it paid back takes all of that tax back; of a final invoice only what it leaves to pay (its advances count with their own payments; one the invoice calls paid already
counts whole, also booked some days later); an invoice for many months, linked to each, counts once. "Steuer schuldest du" = reverse charge or a
purchase from the EU: no input tax here, Kontor does not fill those numbers. "ausländische Umsatzsteuer" = another country's, no input
tax. "Rest mit 19 %" = what is paid beyond it, where another invoice is linked too (or paid back though it says no rate): at the category's rate. Orange = why the payment does
not fit it: "passt nicht zum Betrag" (more paid than it asks, a part of an amount that holds money collected for others, or a part of
several invoices – then those with the least tax count first), "in anderer Währung" (the share of its tax in what was paid), a rate Germany does not have.
The month: by the invoice's own date ("aus der E-Rechnung" below the day) unless the user entered another; "Anzahlung: bei Zahlung"
= an advance or partial invoice (types 386, 326, 875), once paid; "Erstattung: bei Zahlung" = money back on an invoice or a credit note, in the month
it comes (§ 17 Abs. 1 UStG) – so a later payment never changes an earlier month.

## tax.vatrows — Zahlungen der Voranmeldung
"N Zahlungen" – "N Posten" where rent counts by its lease – (folded): every payment counted in the period opened, and each rent by
its lease: the tenant (link to the lease), the month it is for and why it counts here – "nach Mietvertrag" (the month's rent, less
what was paid before), "im Voraus gezahlt", "uneinbringlich" (also Kz 50), "doch noch gezahlt", "zu viel gezahlt",
"zurückgezahlt", "nach der Zahlung (Ist)" (a month before the change to Soll), "Saldo der Abrechnung", "Vorauszahlung mit der
Abrechnung erledigt", "Guthaben ausgezahlt/verrechnet", "Miete rückwirkend geändert", "Erstattung". The rent's payments
are not listed. For the others: Datum = the day it counts on (below it "Rechnungsdatum", or
"gezahlt <day>" for a sale in the month its purpose names or a special prepayment counted on the year's last day, "Berichtigung"
for a correction under § 17, or orange "ohne Rechnung" / "ohne Rechnungsdatum" for input tax by the day paid; e-invoice: tax.vateinvoice); Zahlung = name, below it the category
and rate – or the payment's own choice (tooltip: chosen for it), "· Kz 50"/"· Kz 37" where it is also counted there (at the iPhone
also the number and the tax); Kz = the ELSTER number it goes into; Betrag = as booked; Steuer = its VAT or input tax to the cent (Kz 81 and 86 above are cut to whole euros before the
tax: this column's sum may differ by cents).
What counts: every booked payment of the area's euro accounts with a category, as on the page Steuer (no transfers, repayments,
portfolios, value bookings; interest on loan accounts never). Each category is income (sales) or expense (input tax) with a rate –
the user's choice, else Kontor's proposal (accounts.vatrates; a proposal never finds input tax in what an authority took). Sales: VAT = gross × rate ÷ (100 + rate), net = gross − VAT; input
tax = paid × rate ÷ (100 + rate); a payment against its category's side is a refund and lowers it. "ohne Umsatzsteuer" counts nowhere, "steuerfrei" as Kz 48. A payment can have its own VAT (transactions.vat):
another rate, § 13b, the special prepayment, none, or a correction under § 17 – then it counts in the month paid.
The month a payment counts in (rent of a lease: tax.vatrent): a sale with Soll in the earlier month its purpose names alone, one or
two months before the day paid ("Miete Januar" paid 03.02.: January); paid in advance or with no such month, the month paid (§ 13 Abs. 1 Nr. 1 a S. 4
UStG); with Ist always the month paid. Input tax: the month of the invoice date of its receipts that are invoices (several: the
latest), without one the month paid.

## tax.form — Anlage V
Steuer → Anlage V, for the year and area chosen: the official form for income from letting, one per property. Offered for private areas
and partnerships that only manage their assets (a business has a profit, no income from letting). Which form: "Anlage V"; a
partnership from 2025 on its own "Anlage FE-V-Objekt". With several properties a table first: each with its "Überschuss" as typed
(whole €), one clicked is shown below. "Keinem Objekt zugeordnet" ("aufteilen") = costs of the whole area (bank fees, tax advice,
VAT), which belong proportionally in the properties' forms; with one property they are in its form already. A loan without any property is no
letting: nothing shown. Nothing is sent: "In ELSTER öffnen ↗" opens ELSTER in the user's browser.

## tax.formlines — Zeilen des Formulars
The lines of the property's form in its order, only those with an amount, and the sums. "Zeile" and "Kz" = line and code on the form
of that year (rental_form.FORMS: Anlage V 2023 to 2026, checked against ELSTER's guide; another year: the nearest known, "ungeprüft").
Anlage FE-V-Objekt: 2025 as on the official form; 2026: the guide names no codes and only the section of some lines – those are taken
over from 2025 and carry "ungeprüft". "Eintragen" = the
amount as typed: whole €, each line rounded in the user's favour (income down, costs up), the sums from the rounded lines (so the
result can differ from the exact one by a few €); a click copies it and moves on to the next line, ✓ = copied. The grey text below a
line = what it is made of, to the cent. All of it is exactly the result of tax.rental ("Ergebnis"), only split differently.
How a payment finds its line: (1) the line the user chose for its category (tax.formcats), (2) for a cost what the property's
service charges say of the category, (3) the kind in the asset register, (4) the words in the category's name, its last level first. Rent paid in one sum is split by the
payer's lease: the rent (homes, commercial, parking apart), the advances for service charges ("Umlagen"), the VAT; it matches the
whole sum, the rent alone or the advances alone, else in proportion. Without a lease all of it is rent – a note says that the
advances are not separated. A returned debit comes off the lines the rent went to; a category for parking spaces holds their rent
alone. A payment whose text names a service charge statement goes to back payments/refunds, one naming only
months of earlier years to rent for earlier years. VAT received, paid to and refunded by the tax office each stand on their own
line; "Vorsteuer" = the input VAT within the costs. AfA of the building, AfA of other assets, upkeep deducted at once, upkeep
spread over 2 to 5 years (§ 82b: this year's total, this year's share, the shares of earlier years by their year) come from the asset
register; low-value assets stand under other costs. Refunds of costs passed on lower that line; refunds of other costs beyond what was
paid in the year are other income.

## tax.formhoa — Hausgeld laut Jahresabrechnung
Only where the property pays an owners' association (with a single property also what is booked for the whole area). Three amounts
per area, property and year from the association's annual statement, saved when the field is left; they follow a property renamed in
MoneyMoney: "Davon nicht umlagefähig" moves to the line of costs not passed on; "Davon in die Erhaltungsrücklage" is no
expense yet (deductible only once the association spends it on upkeep) and lowers the costs, at most by what was paid; "Aus der
Rücklage für Erhaltung ausgegeben" is upkeep of the year. Reserve and spending change the result here, on the tab Steuerübersicht
(kinds "Hausgeld" and "Aus der Erhaltungsrücklage bezahlt") and in the package. Empty: all of the Hausgeld counts as costs passed on.

## tax.formcats — Zeile je Kategorie
Each category of the property with its sum in the year (€, to the cent) and the line it stands on. The first entry is Kontor's
proposal; another one chosen saves at once and holds for every year. Amounts split by lease or taken
from the asset register follow their own lines. MoneyMoney's categories stay as they are.

## tax.formpartners — Anteil je Gesellschafter
Only for a partnership with partners entered under Bereiche: each one's share (%) of the total surplus of all its properties, to the
cent – the parts add up to the total when the shares make 100 %. Total = "Überschuss gesamt" (Anlage FE-V: line 3). In a year in
which the shares changed ("50 % bis 30.06.2026, 33,33 % ab 01.07.2026") each gets the share held on the day of each payment; AfA
counts by its months (one entered by hand evenly, from the purchase on), what has no day (spread upkeep, the association's reserve) evenly over the year.

## tax.packagedocs — Verträge und Abrechnungen
The files linked to the area's properties, each with its property and kind; "Datei fehlt" = its file
is not where Kontor may read it. Ticked at first: leases with their addenda (by kind or title) and the service charge statements that
cover a month of the tax year or were made in it. Ticked ones go into the package's folder "Dokumente".

## tax.package — Paket für den Steuerberater
Steuer → Steuerberater, for the area and year chosen above. Buchungen = the payments of that tax year (the year each counts in as on
the tab Steuerübersicht, with the turn of the year), in groups: each tax position (a company: its top categories; rental: "Anlage V"),
"Schuldzinsen" (interest booked in the loan accounts), "Ohne Kategorie"; Anzahl = payments in the group, Betrag = their sum to the
cent. Ticked at first: the groups that count for the tax (privately "nicht abziehbar", "Umschichtung", "Ohne Kategorie" are not).
Belege = the receipts of the payments of the ticked groups: "N Rechnungen" / "N Unterlagen" tick all of that kind (half ticked:
some), "Einzeln auswählen" lists each with day, file name (as it came), kind (Rechnung, E-Rechnung, Unterlage), payer, invoice date ("fehlt": an invoice without one;
"Datei fehlt": not on this Mac, it cannot go in). The line below: payments and receipts that go in; "N ohne Beleg" = payments with
no receipt at all (one left out is not missing); "N Dateien fehlen" = receipts whose file is not on this Mac; "N ohne
Rechnungsdatum" = payments whose invoices have no date. "Paket erstellen"
writes "Steuerpaket_<Jahr>_<Bereich>.zip" into the receipts folder's "Export": "Übersicht_….xlsx" (sheets Übersicht: sums per group
and category, rental per property as on the tax page with each kind and loan (only with a property: a loan without one is no
letting), a partnership's result per partner by the shares under Bereiche, privately the share of each asset-managing
partnership's rental result (part of the sum, to the cent), open points;
Buchungen: one row per payment, numbered by day; Belege; Umsatzsteuer where the area files VAT returns: each period's codes and
state, and their total; Anlagenverzeichnis with a property's register: per property land, each addition to the building, the building
(cost, method, AfA of the year, book value at 31 Dec), inventory and low-value assets, maintenance spread (§ 82b) and the year's AfA
-- as on its tab Abschreibung, properties.afa; with letting also "Anlage V" (or "Anlage FE-V-Objekt"): the lines of tax.formlines per
property, as typed and exact, and the partners' shares; "Mietverträge": the leases that ran in the year, a row per rent agreed for it;
"Nebenkostenabrechnungen": the statements covering or made in the year), "Belege/<Nr>_<Name>" (several for one payment: <Nr>-1,
<Nr>-2) and "Dokumente/<Objekt>_<Titel>" (tax.packagedocs; one whose file could not be read is named in the Übersicht).

## tax.distribution — Ausschüttung
Tab "Ausschüttung" of the tax page. A corporation's: tax.corpcards; a trading partnership's or sole trader's profit: tax.distbusiness. For an area whose legal form is an asset-managing partnership ("vermögensverwaltend"): what it
can pay its partners for the income tax each owes on the own share of the letting result. The partnership pays none itself, and a
loan's repayment does not lower the result, so tax can fall due on money that is no longer there. Kontor only proposes: it pays and
books nothing. Notes above the table say what is missing: a partner without a tax rate (no proposal then), transactions without a
category, withdrawals nobody is assigned to or that Kontor cannot know (fewer months read), an unknown balance, too little money, tax
of the year before not yet covered, that the running year counts rent up to today but depreciation for the whole year.

## tax.distcards — Ausschüttung: Kennzahlen
"Steuerliches Ergebnis" = the year's result of all rental objects as on the tab Steuerübersicht (tax.rental; the running year: so far);
"Steuer der Gesellschafter" = the sum of each partner's tax at the rates entered at the area (an assumption, not a tax
assessment); "Verfügbar" = tax.distfunds; "Vorschlag" = the sum proposed to be paid out now ("schon durch Entnahmen gedeckt":
nothing more needed, "kein Geld verfügbar", "keine Steuer zu decken": a loss or rates of 0). "unbekannt": a rate or a balance
is missing, or Kontor does not know what was withdrawn (no report yet, or it reads too few months). Of a trading partnership or
sole trader the first card is "Gewinn vor Gewerbesteuer" (tax.distbusiness), below it the trade tax.

## tax.distbusiness — Gewinn und Gewerbesteuer
Only for a trading partnership (GmbH & Co. KG, KG, OHG) or sole trader. "Gewinn <year> vor Gewerbesteuer" = the result of the business
year ending in that year from the bookkeeping files (grey: the stretch they cover, below), taxes on income added back because trade tax
is not deductible; an amount typed in goes before. "Hebesatz" = the municipality's multiplier in percent, typed in, kept for later years
("wie <year>"); 0 = no trade tax. "Messbetrag" = profit rounded down to full 100 €, less 24,500 € allowance, × 3.5 %, rounded down to
full euros, unless the assessed one is typed in. "Gewerbesteuer" = Messbetrag × Hebesatz; not deducted from the available money (a note
says so), as Kontor does not know what is prepaid. Additions, reductions and losses of earlier years are not known.

## tax.distpartners — Ausschüttung je Gesellschafter
A row per partner with the share of the year (one that changed in it: each part with its days), "Steuer" = share of the result ×
tax rate, never below 0; "Entnommen" = what was withdrawn for the year (tax.distpaid); "Vorschlag" = what to pay out now;
"Fehlt" = tax − withdrawn − proposal, never below 0. The proposals never add up to more than what is available.

## tax.diststeps — Rechenweg der Ausschüttung
The steps per partner, in euros: share; share of the result (a year with a change of the shares split at its day, payments by
their day); tax rate (assumption); tax. Of a trading partnership or sole trader before it "Einkommensteuer vor Anrechnung" = share × rate and
"Gewerbesteuer angerechnet" = 4 × the own part of the Messbetrag, at most the own part of the trade tax and the own tax (§ 35 EStG); by the
shares at the end of the year, none for a corporation; "Steuer" = the difference. A profit of a year with a change of the shares is split by days. "Verteilt nach Anteilen": the same amount per percent of share for everybody, set by the
partner with the highest tax per percent of share, so that each can cover the own tax (shares that changed in the year weighted by
days, in the running year up to today). Less "Schon entnommen" = "Noch nötig" (never below 0). "Vorschlag" = that, if the available money covers it; otherwise the
money brings all to the same level per percent of share, counting what each already took. Above the table the objects' results.

## tax.distfunds — Verfügbares Geld
Today's balances of the area's bank accounts (another currency is named, not counted), less: "Rate: <loan>" = interest and repayment
for the next months: as debited lately and in that rhythm, monthly or quarterly, interest and repayment apart where they differ
("3 × 200,00 + 1 × 3.000,00, wie zuletzt gezahlt": the last payment, or the middle one of the last three if higher), or as entered in the planning or a
property calculation ("laut Planung"); this month's too while it is not debited ("davon … diesen Monat noch nicht abgebucht");
never more than the debt left. "nicht mitgezählt: … (einmalig)" = payments outside a rhythm, e.g. an extra repayment or the
first of a rate raised a lot (up to a year back; loans by category: 100 days). "(seither ausgeblieben)" = a rate missing for over 20 days. "Umsatzsteuer <period>" = each VAT return
since the start of last year whose payment is not booked (a payment covers one period; refunds not counted; a payment of just that
amount in a category of anything else than taxes is none), the running one so
far; one past its day by over a month that is not asked for under "Offen" is only named ("Keine Zahlung der Umsatzsteuer
gefunden"). Planned events that cost money, those of this month only named. "Rücklage" = the reserve entered here for this area.
"Vorausschau" = how many months count (1 to 12, standard 3). Rent still to come, running costs (Hausgeld, insurance) and payouts
planned in a property calculation are not counted. "Keine regelmäßige Rate bekannt" names loans paid never or only once, or whose rate has ended.

## tax.corpcards — Gewinnausschüttung: Kennzahlen
Of a corporation (GmbH, UG, AG), instead of the partnership's. "Ausschüttbarer Gewinn" = net retained profit of the year as typed in
(tax.corpprofit) less what was distributed of it, never below 0; "Verfügbar" = tax.distfunds; "Höchstens möglich" = the smaller of
both. "unbekannt": the profit is not typed in or a balance is missing. "–": a later year's profit is typed in, what is left of this one is part of it. Nothing is paid or booked.

## tax.corpprofit — Bilanzgewinn
Typed in per year from the adopted annual accounts, Kontor does not know them: "Bilanzgewinn" (profit of the year with what was
carried forward, after reserves; a loss with a minus) and "Schon ausgeschüttet" (of this profit, gross). Below, for comparison: what the
area's accounts paid to shareholders in the year after (net, from the bookings).

## tax.corprows — Gewinnausschüttung je Gesellschafter
"Höchstens möglich" split by the share entered at the area: "Du" and "Übrige" (all others together) (no share entered: one row).
"Einbehalten" = the withholding tax, 25 % of the gross amount, and the surcharge, 5.5 % of that tax (fractions of a cent dropped; small below: "Soli"); "Netto" = what reaches the shareholder. Church tax is not included.

## tax.distpaid — Entnahmen
Payments from the area's bank accounts to its partners (the cash flow's row "Einlagen/Entnahmen Gesellschafter") that count for the
year, also through a capital account of a partner: the year the purpose names alone, else the year booked. One whose amount came
back within a month is left out. "Gesellschafter": recognised by the user's own choice, the IBAN of a payment already assigned (in
any year; a different name on it counts first), the partner's full name in the recipient, category or capital account, or an account of the user's main area; the menu
changes it, "keine Entnahme" leaves the payment out. A click on the name opens the transaction. Contributions are only named below.

## tax.rental — Vermietung je Objekt
One column per rental object: each property's category as linked on its page (its last level, e.g. "Parkweg" for
"Muster GbR \ Parkweg") with its further categories named there, the kind the category's last level (two of one name: with the level above); without a linked category, by the names "<rental category> \ <object> \ <kind>" (the rental category is set under Konten &
Regeln → Steuer), a category with only two levels counting for "(allgemein)". In a partnership that only manages its assets,
what it books for the whole area (not below a property) counts there too -- VAT (with the option to tax: received with the rent
income, paid an expense), tax advice, bank fees, its founding -- except interest earned, money of its partners, investments,
loans and transfers. Loan interest that fits no object: "(Darlehen ohne Objekt)" – a column
only beside real objects, no AfA field (without any object: no table). Rows, each the year's sum per object: indented the kinds that brought money in, then "Einnahmen" = their sum; the
kinds that cost (red), then "Werbungskosten (ohne Zinsen/AfA)" = their sum. Left out: the property's price, purchase costs, sale and selling costs, building work that raises its
value (written off by AfA), a deposit, a loan's repayment and money of the partners – all in the position "Vermietung: Kauf,
Verkauf, Modernisierung, Kaution, Tilgung" (there also what went into the property's account without its category: "→ <account>") – and interest of the owners' association's reserve ("Zinsen Instandhaltungsrücklage"):
position "Anlage KAP" (a partnership: "Anlage FE-KAP"). "Schuldzinsen <loan>" = interest and fees on that loan account (assigned to an object under
Konten & Regeln → Steuer, else to the property whose loan it is on its page, else to the only object; an early repayment charge
only where the user chose "Umschuldung" for it, tax.penalty). "AfA (manuell)" = the year's depreciation as a positive amount: the
value entered here (in the field), else the AfA of the property's asset register (properties.afa -- whose kinds also decide
what of a booking is left out), else the depreciation of the object's active calculation (matched by the last part of its
category, else its name; only in the property's own area; both grey in the empty field), else 0. "Ergebnis (Überschuss /
Verlust)" = Einnahmen + Werbungskosten + Schuldzinsen − AfA (green or red). "davon Anteil N %" (companies only) = Ergebnis × the user's share – the
one of that year (Bereiche → former shares; a year with a change is split at its day; 0 % while the user was no partner).

## tax.positions — Steuerpositionen / Oberkategorien
Every category with booked transactions in the year, grouped. For the private entity "Steuerpositionen": the position the user
assigned to the category (Konten & Regeln → Steuer), else one guessed from the name (e.g. Gehalt → Anlage N, Dividenden → Anlage
KAP, Spenden → Sonderausgaben, Handwerker → § 35a, Wohnen → nicht abziehbar); rental categories always "Anlage V (Vermietung)" –
except a property's price, purchase costs, sale, selling costs, building work that raises its value, a deposit, a repayment and
money of the partners, which stand in a group of their own, "Vermietung: Kauf, Verkauf, Modernisierung, Kaution, Tilgung (weder
Einnahme noch Ausgabe)", also for a company (they are in no object's figures and in neither card) –,
the rest "ohne Zuordnung". For a company "Oberkategorien": grouped by the first level that says what a payment was for (not the company's own name, "Einnahmen"
or "Ausgaben" above it; the rental categories under the rental
category's own name). Group rows: position name and its sum.
Indented rows below: category (A › B; for a company without the category its group row names), Betrag = its sum in the year, Umsätze = number of transactions. Groups alphabetical, categories by
size of the amount.
