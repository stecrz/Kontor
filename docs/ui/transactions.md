# transactions — Umsätze & Belege
The transactions Kontor read from MoneyMoney (all accounts that belong to an area, booked and pending), newest first, with the
receipts linked to them in Kontor. The filters at the top apply to the list (and so to what the heading's checkbox chooses); the area switch of the top
bar does not – the filter "Bereich" does. Receipts are files in Kontor's receipt folder or links to files elsewhere on the Mac;
MoneyMoney holds no reference to them.

## transactions.accounts — Konten
Beside the list where the window is wide enough (not on the iPhone): MoneyMoney's accounts in its order and outline – the accounts
of the chosen area that belong to an area (only theirs are in the list), all of them – also those the balance sheet hides. Each account with its
balance as MoneyMoney reports it (a depot: its value; an account in another currency: in it, with its code); a group (bold) with
the total of its accounts below it, in euros, other currencies each with their own total (never converted); "Alle Konten" = the
total of all accounts shown. A click shows only that account's transactions – with the column Saldo, when chosen – or, on a group, those of all
accounts below it (beside the list there is no account menu above; where the list is hidden, the menu shows the choice). Its right edge can be dragged wider or narrower (170 px up to half the
page; 290 px until dragged) or, dragged far to the left, a double click or Enter on it, hides the list. Hidden, it leaves no edge
(the filters and the list start below the page's title) and a small button left of the area menu shows it again. The eye right of
"Konten" hides every balance and total of the list (the names alone) or shows them again – the list only, not the table's amounts,
the column Saldo or the chart. Width, whether it is hidden and whether its balances are shown are kept on this device.

## transactions.filters — Filter
All filters work together; what is set stands out (tinted). One row: Bereich (one area or all; the choice in the menu is kept on this device – an area set by a figure clicked elsewhere is not), Konto (accounts of the chosen
area; accounts combined under Konten & Regeln → Konten as one entry, named as in the balance sheet, in the place of their first
account – chosen: the bookings of all of them; a group or one of the combined accounts chosen in the account list stands in it
too – only while the account list beside is hidden), Zeitraum, Kategorien
and Betrag (pop-up buttons, below), "Ohne Beleg" (a click: only those with no receipt linked; a second: "Mit Beleg", only those with one; a third: all again), then the search in the room left – where less is left, in a
line of its own as wide as the filters (iPhone: the search on top). Search (every word must fit: name, the whole
purpose, Umsatzart (booking text), MoneyMoney's comment, category, account name, the other side's IBAN and BIC, mandate reference, creditor
ID, end-to-end reference, amount, booking day; umlauts and accents as written without them – "Mueller" = "Müller"; "text in quotes" = one word; an amount as written – "12,50" or "1.234,50" = exactly this amount in or
out, "-75" outflows only, "+75" inflows only, ">100"/"<50" compare without the sign, a plain number like "75" = that amount or the
number in the text; a day "12.03.2026" or a month "03.2026" = the bookings of that day or month, or the text; a field before a
word – see transactions.searchoptions; beyond MoneyMoney "-word" = without it, "a | b" = either or both, "a ^ b" = exactly one
(not both; "a ^ b ^ c" exactly one of the three), words side by side bind closest, then ^, then | ("a b | c" = "(a b) | c", with
or without spaces); brackets group – "(a | b) c", "-(a b)", "name:(a | b)" (the field for each word in them without its own); a
bracket not closed closes at the end, one never opened counts for nothing, brackets deeper than twelve group nothing); "Filter aufheben" (right beside the count below, shown while a filter is set or an account is chosen) clears every filter and the account
chosen, not the Bereich. Below, only when there is any: a chip
"Unklar: …" or with the name of a row = exactly the transactions behind a figure clicked elsewhere (a cash flow figure, unclear
transactions, the payments to a recipient). "ohne geschätzte Umsätze ohne Kategorie": the figure clicked also counted
transactions without a category that Kontor estimated into it; this list leaves those out, so its sum can differ from that
figure.

## transactions.searchoptions — Suchoptionen
The button at the right edge inside the search field (tinted while an option differs from the start; clears with "Filter aufheben"
or "Standard wiederherstellen"). "Suchen in": the fields the words without a field of their own are searched in – "Alle Felder" (nothing
ticked) or those ticked: Name, Verwendungszweck (whole), Umsatzart, Kommentar, Kategorie, Konto, IBAN & Referenzen (IBAN, BIC,
mandate reference, creditor ID, end-to-end reference; without spaces), Betrag, Datum (booking day). Each field reads a word its
own way: the amount as an amount ("12,50", "-75", ">100"; with a sign, decimals or a comparison only as an amount where Betrag
is searched), the date as a day ("12.03.2026", "2026-03-12"), a month ("03.2026", "2026-03"), a year ("2026") or a day in any
year ("12.03.") – also before or after with < > <= >= ("datum:>=01.03.2026") – a year and a day without its year only where
Datum is ticked or the word's own field, not among all fields (else "2026" would be every booking of the year); the texts as
text. "Ein Wort genügt": a transaction fits if any word fits (else all must); "Nur ganze Wörter": a word only where no letter or
digit stands right before or after it (not in IBAN & Referenzen: always a part); "Alles außer Treffern": every transaction the
search does not fit. Without words to search the options change nothing. A word's own field – "name:rewe", "-zweck:pfand",
'name:"rewe markt"', "betrag:>50", "datum:03.2026", German or English names (name, zweck/verwendungszweck/purpose,
art/umsatzart/buchungstext/type, kommentar/comment, kategorie/category, konto/account, iban/ref/referenz, betrag/amount,
datum/date) – searches only there, whatever is ticked; an alternative without one takes the field before it ("name:rewe|edeka").
"Bedingung hinzufügen": "und"/"oder"/"entweder oder", field, "enthält"/"enthält nicht" and a text put into the search as such a word
(in quotes where it holds a space, a bar, ^ or a bracket; an amount or a day never) – so several conditions combine, and the field
shows all that is searched. The join (only with words in the search): "und" side by side (must fit as well), "oder" behind " | "
(the search before or the condition), "entweder oder" behind " ^ " (exactly one); the condition always joins the whole search
before it – put in brackets where it binds looser than the join ("name:rewe | name:edeka", then "und betrag:>50":
"(name:rewe | name:edeka) betrag:>50"); ^ after ^ adds one more of which exactly one must fit; a bracket or quote not closed in
the search is made whole first, as the search reads it.

## transactions.period — Zeitraum
The booking dates shown, both days included; the button names them ("2025", "Letzte 12 Monate", "01.03.2025 – 30.06.2025", "Ab …",
"Bis …", "Alle Jahre"). The choices at once, two rows at most: Alle; 12M – the last 12 months, from the day after today a year ago,
open to the end (what is dated later shows too); and the last six years with transactions (none after this one), each 1 January to
31 December. Older years and any other range: von/bis. Applies to the list, its sum and the chart.

## transactions.amount — Betrag
The amount with its sign von … bis (expenses below 0; both included; empty: no limit; the wrong way round: swapped). Ausgaben sets
bis to 0, Einnahmen von to 0 (a range all on the other side of 0 is mirrored), Alle clears both; the one marked is the side of 0
the limits keep to. The button names it: "Alle Beträge", "Ausgaben", "Ausgaben ab 500 €" (bis −500), "Einnahmen 50 – 200 €",
"Ab -100 €", "-100 – 200 €" … Applies to the list, not to the chart.

## transactions.categories — Kategorien
The categories chosen (each with its subcategories), from MoneyMoney's categories in the list below the field – every path whole,
the words typed narrow it (case and accents aside), ✓ marks the chosen ones, a click (or ↓/↑ and Enter) ticks one or takes it off.
The button names one with where it lies ("Nebenkosten › Grundsteuer": kontor.md), or how many. Below the list each chosen one as a
chip, taken off by its ✕; opened from a chart they are set already, a chip "<label> –
alle N Kategorien" stands for all categories of a cash flow total ("· ohne Kategorie" = transactions without a category in that
direction count too). "nur gebuchte Umsätze mit dieser Kategorie in MoneyMoney": opened from a category's count under Konten &
Regeln → Cashflow-Positionen – as counted there, without pending transactions; it goes with the category chip or "Filter
aufheben". "Nur ohne Kategorie": only transactions that need a category and have none – transfers between own accounts and accounts
that need no category are left out; together with categories: those or none.

## transactions.chart — Diagramm
The balance at the end of every day of the period, of the accounts the list shows by area and account (the chosen account, a group's
accounts, or all of the area) – the search, the categories, in/out and "Ohne Beleg"/"Mit Beleg" do not change it. Counted as the column Saldo:
today's balance less every booked transaction after the day, to the cent; pending ones do not count. The line stays level until
the next day with bookings and steps there to that day's closing balance; below 0 it is red. From the start of the period, or the
first day Kontor has the accounts' history (the earliest needed for the balance sheet, or the first booking when the whole history
is read), to its end, or today (later booked days included). A depot (and an account whose history comes from balances, Konten &
Regeln): every month's end is the balance sheet's figure for it, to the cent – a depot steps on each day with a known value
(MoneyMoney's database over Kontor's own record at each fetch), at the end of each month with a known value (yours, MoneyMoney's
history, Kontor's monthly record) and today; in between the last one stands. Another such account follows its bookings, moved by
what its entered balances add. Hover or touch: the date and the balance that evening. "ohne …":
accounts left out, never estimated – an account in another currency than the rest (several currencies are never added; alone, an
account in another currency is shown in it), and beside other accounts a depot whose value is unknown for part of the days
("Stand erst ab …": its first known month; alone, the chart starts after it). A dashed line, "ab hier mit <account>": the line jumps
there because this account begins – its first booking, nothing on it before (e.g. a loan entered at its payout: the sum falls by the
whole debt); it did not count before that day, and Kontor does not estimate what it may have held. Marked where the jump is at least a
twelfth of the chart's height and most of it is the account's (not where a transfer from another account evens it out); several on a
day: the largest named, "und N weiteren". Touching it lists each with its balance that evening. "Kein taggenauer Kontostand für diese Auswahl" or "Keine Tage in diesem Zeitraum": nothing to draw. The heading ("Diagramm") hides
or shows the chart; kept on this device.

## transactions.meaning — Nach Bedeutung
Beside the number of search results, only with a search of plain words and the assistant's model for finding by meaning: up to five
counterparties whose bookings (within the other filters) fit the search by meaning though the word is not in them – at least half of
a counterparty's bookings, compared by name and purpose; in brackets how many bookings the click shows (a search for the name,
within the other filters – also of longer names that contain it, and transfers). Not in the list and its number. "Alle" shows them
together with the results of the words (not offered with search options set). Transfers and Kontor's own bookings do not count for the fit.

## transactions.hits — Umsätze, Suchergebnisse
"N Umsätze" – with a filter set (transactions.filters; an area alone is none) "N Suchergebnisse": N = transactions matching all
filters. Right beside it "Filter aufheben" while a filter is set or an account is chosen. The list
(transactions.table) holds all N in the order chosen: it is as tall as all of them (its scroll bar reaches each), its rows are
loaded from Kontor as they come into view (a grey bar: a row still loading – the Mac out of reach: asked for again after a
pause), all equally tall; on a wide screen it fills the window below the filters and the chart and scrolls in its own frame, on
a narrow one with the page; printed: the rows loaded around the view. The heading's checkbox and a selection's exports cover
all N. No sum of the matches here (a selection's sum stands in the bar above the list).

## transactions.book — Buchung von Hand
A form in the side window (button "＋ Buchung" above the list; only when MoneyMoney has an offline account – one without a bank
connection and not a depot –, at the Mac or an added iPhone, not in the demo). Konto = the offline account the booking goes into
(only such accounts are offered; grouped by area; two of the same name carry their area or group); Datum = booking date (today by default); Name = counterparty; Verwendungszweck =
purpose (a name or a purpose is needed); Betrag = in the chosen account's currency, named in its label ("Betrag EUR"), to the cent (more decimals are refused), signed as in MoneyMoney (negative = outflow); Kategorie = optional,
only one MoneyMoney has (not a folder, not its "Unkategorisiert"); Betrag shows, once the field is left, the amount as Kontor reads it
(more than cents: left as typed) – holding the button leaves the field first, so it shows before anything is booked. Once "In MoneyMoney buchen" is held (no question in a window), Kontor reads the account
again from MoneyMoney, checks it is still an offline account and adds exactly this one new booking – nothing existing is changed;
the form books once (sent again: the first answer; with other figures: refused, a new form is needed). A row's right-click menu
opens it filled in (transactions.rowmenu). Afterwards it counts like a booking typed in MoneyMoney: no Kontor mark, in the
list, balances and reports after the next rebuild; changed or deleted only in MoneyMoney. MoneyMoney closed or locked: checked
against what Kontor read last, kept and booked later (transactions.waiting).

## transactions.waiting — Buchungen von Hand, noch nicht in MoneyMoney
Above the list (those of the area or account shown) and above Eingetragen (all): bookings by hand not in MoneyMoney yet, newest
first; nothing there when there is none. Datum, Konto, Name with purpose, Kategorie, Betrag (in the account's currency, signed) as
typed in the form; none of them counts in the list, a balance or a report before it is in MoneyMoney. Tag "ausstehend" = MoneyMoney was closed or
locked when the user confirmed it; Kontor books it exactly once as soon as MoneyMoney runs unlocked (looked for every few seconds
and at every sync), after reading the account again. "wird gebucht" = right now. "nicht gebucht" = Kontor will not book it, the reason
below it: MoneyMoney has a booking of the same day and amount in this account that Kontor did not know when the user confirmed (whoever made it), or the account or category is gone. "zu prüfen" = MoneyMoney gave no clear answer and the booking was not found there: never tried again, the user looks
there (also when Kontor's data folder was brought back from elsewhere: it may be booked long since); found there word for word later, the row
goes by itself, and the same booking typed in again after it is not made a second time without a word. "Verwerfen" (held; at the Mac or an added iPhone) drops the row – nothing changes in MoneyMoney; one being booked just then
can no longer be dropped. "nicht gebucht" and "zu prüfen" also stand on the overview under Offen until dropped.

## transactions.table — Umsätze
One row per transaction, newest first (booking date, a day's pending ones first, then MoneyMoney's id), every match (loading: transactions.hits). A click on the heading Datum, Konto, Name, Betrag or Kategorie orders by it (▲ ascending, ▼ descending; a second click reverses). Grey, italic row = pending (vorgemerkt).
Checkbox: selection; the heading's one chooses every match, even unloaded ("–" = some chosen) – what then:
transactions.selbar. The columns shown are chosen under "Spalten" (transactions.columns); one line each, a longer text ends in "…" (the details
show it whole). Datum = booking date (dd.mm.yyyy; "dd.mm.yy" where its column is too narrow). Wertstellung = value date (when MoneyMoney has one). Bereich = the account's area. Konto = MoneyMoney account (left out
while one account is chosen; on the iPhone two lines a row: transactions.columns). Name = counterparty.
Verwendungszweck = purpose (its beginning). Umsatzart = the bank's booking text (e.g. "Lastschrift"). Referenz = the
end-to-end reference ("NOTPROVIDED" left out). IBAN Gegenpartei = the other side's IBAN in groups of four. Kommentar = MoneyMoney's comment (read-only). Betrag =
€ with cents, signed as in MoneyMoney (negative = outflow, red; positive = inflow, green); an account kept in another currency: in
that currency, its code before the amount ("USD" – never converted); never cut (its column is at least as wide as the widest
amount shown). Saldo (only when chosen under "Spalten", while one account is chosen and the list is in the order of time) = the account's balance after this booking: today's balance less every booked transaction after it
(newer, or the same day with a higher id), to the cent – as the balance sheet counts an account's history from its bookings; empty
beside a pending transaction and one Kontor only plans; none for a depot or an account whose history comes from balances (Konten &
Regeln), never estimated. Kategorie = MoneyMoney's category with where it lies, small before its name (kontor.md; iPhone: on a line below it); with ⏳ = assigned in Kontor, waits to
be written into MoneyMoney at the next sync at the Mac (already counts); "–" = needs no category (not a bank account, pending, or
one of Kontor's own bookings); orange "ohne" = no category yet. Hover box: its whole path, "aus MoneyMoney" or "zugeordnet, wird in
MoneyMoney eingetragen". Beleg = number of receipts linked (green); "＋" = none yet. A transfer between two accounts of one
area may show "ohne" though it needs none (the filter "ohne Kategorie" leaves it out). Widths: transactions.columns.

## transactions.selbar — Auswahl
The bar above the list while transactions are chosen (checkboxes; the heading's checkbox: every match of the filter, also those not
loaded yet; a search typed afterwards keeps the selection, another filter clears it): "N ausgewählt", "Summe" = their sum (in €,
other currencies each on their own, never converted); one category for all (not for one Kontor only plans); "Beleg hinzufügen …"
(transactions.selection); "Belege exportieren" = the receipts of the chosen transactions as a ZIP archive with a list (CSV) in the
receipt folder under "Export" (none among them: said, no archive); "Excel" = the chosen transactions as an Excel file (one sheet:
the columns the list shows, in its order – dates as Excel dates, amounts and balances in their currency (€ or its code), the number
of receipts as a whole number; while it is made the button turns, then shows a tick); "Auswahl aufheben".

## transactions.columns — Spalten
Which columns the list shows, kept on this device: Datum, Name and Betrag always (ticked, fixed); the others as ticked – Wertstellung,
Bereich, Konto, Verwendungszweck, Umsatzart, Referenz, IBAN Gegenpartei, Kommentar, Saldo (shown only for one account, or accounts combined chosen in the menu – then their balance together: the sum of today's
balances less every booked transaction of any of them after it, a move between them changes nothing; none when one of them has
none or they are in different currencies; on a narrow screen below the amount), Kategorie, Beleg. On a narrow screen (iPhone) a row has two lines: Beleg below the date, Konto below the name, Kategorie below the amount
(below the name while the balance stands there); the heading names both, each orders by its own. Not chosen yet: all but Wertstellung, Bereich, Umsatzart, Referenz, IBAN Gegenpartei,
Kommentar and Saldo; on a narrow screen also without Verwendungszweck. Every column in one size; the name bold. "Standard wiederherstellen" = those columns and the standard widths again. Widths: with none dragged they follow what the
columns hold (the longest usual texts of all bookings of the area and account – a search moves no column): accounts and names whole, a category
with the parents that tell it from others (too narrow even for them: they end in "…", then its name), the purpose what is left; with more room the long date and every parent. Once one is dragged, each takes
its share of the room (as dragged at the right edge of its heading – wider: the columns after it give way down to their least
width, beyond that the table grows wider than its room; narrower: first the table down to its room, then the next column takes
the rest –), kept on this device; with less room (a narrower window, the side panel open) each gives way in
proportion to what it has beyond its least width, with more each grows in proportion; a table dragged wider than its room stays as
much wider in proportion (it scrolls sideways; "Standard wiederherstellen" ends it); otherwise the table scrolls sideways only
when the least widths of the columns shown do not fit (e.g. more columns chosen on the iPhone). Least widths: a date its short form, an amount the widest shown, Beleg its heading,
else a few characters (a heading may end in "…"). Beleg stays at its least width whatever the room (the others share the rest)
until dragged wider; then it takes its share like the others.

## transactions.detail — Umsatz (Seitenfenster)
One transaction. Heading: counterparty. Datum = booking date; Betrag = € signed (red outflow, green inflow; an account in another
currency: in it, with its code); Konto = account · its
area; Zweck = the whole purpose; then only what MoneyMoney has of it: Wertstellung = value date (when it differs from the booking
date); IBAN Gegenpartei = the other side's IBAN · its BIC or bank code; Umsatzart = the bank's kind of booking (e.g.
"Lastschrift"); Mandatsreferenz, Gläubiger-ID = of a SEPA direct debit; Referenz = the end-to-end reference, the sender's reference ("NOTPROVIDED"
is left out); Kommentar = the comment in MoneyMoney (read only, Kontor never writes it). Kategorie = the category with its parent categories (or "ohne"; "–" for a transfer between own accounts, which needs none) · where it comes
from ("aus MoneyMoney", or assigned in Kontor and waiting to be written); Status = "gebucht" (booked by the bank) or "vorgemerkt" (pending), "· abgehakt" =
ticked in MoneyMoney; ID = MoneyMoney's id of the transaction. "Belege (N)": N receipts linked; each with its file name, tag "Mac"
= a link to a file outside the receipt folder (the file stays where it is), its size in KB (files in the folder) or "iCloud, nicht
geladen" / "fehlt" (linked file not on the Mac / not found), and the user's note below it. Below: ways to add a file (upload up to
60 MB – dropped, chosen, at the iPhone a photo, at the Mac pasted with ⌘V, e.g. a screenshot named "Bildschirmfoto" and the time –,
a file already in the receipt folder, or a link to a file on the Mac). The field with "In MoneyMoney eintragen" sets or changes the category in MoneyMoney –
for every transaction in MoneyMoney, with a category or without, as for a selection (not for one Kontor only plans); a category
MoneyMoney shows that Kontor did not set is replaced only after a question. The category counts in Kontor at once: the line
"Kategorie" above and the row in the list show it before MoneyMoney has it.

## transactions.catsay — Was aus der Kategorie wurde
The line under the field with "In MoneyMoney eintragen", only after a click there (or ↩ in the field). "Wird in MoneyMoney
eingetragen …" from the click on; then what came of it: "In MoneyMoney eingetragen" (MoneyMoney shows it now, also when it was
set there already) · "MoneyMoney läuft nicht" or "ist gesperrt" (entered by itself within seconds of opening or unlocking it) ·
"antwortet gerade nicht" (usually a window is open there; tried again after two minutes) · "Nicht eingetragen: In MoneyMoney steht
inzwischen eine andere Kategorie" (chosen there since; the user decides under Kategorisieren → Konflikte) · "inzwischen geändert
oder gelöscht" (the transaction is another one by now: nothing written) · "Die Kategorie gibt es in MoneyMoney nicht mehr" · or
why Kontor refused it (no such category) · "trägt es im Hintergrund ein" (what came of it did not reach the page, e.g. Kontor
started anew: Kategorisieren → Eingetragen shows it). The panel closed meanwhile: a note at the foot of the window says the same. For
several transactions at once and under Kategorisieren only such a note: how many were entered (or set back), then what stayed as it was.

## transactions.vat — Umsatzsteuer der Zahlung
In the side panel of a payment of an area that files a VAT return (set under Konten & Regeln → Steuer), below the category: how
this one payment counts in the return (tax page, tax.vatkz), kept in Kontor only (nothing in MoneyMoney). "Wie die Kategorie: <its
choice>" (default; "vorgeschlagen" where it is Kontor's proposal, "ohne Kategorie – nicht enthalten" for one without) or one of its
own: Einnahme/Ausgabe 19 %, 7 %, steuerfrei, "Grundstückskauf mit Option (§ 13b)" (the amount paid is the base of Kz 73, 19 % of it
Kz 74 and the same as input tax Kz 67, in the month of the invoice date – the notarial contract – else the day paid),
"Sondervorauszahlung" (Kz 39 in the year's last return – the year its purpose names, the one paid, the next or the one before
(paid late), else the year paid), "ohne Umsatzsteuer" (in no number), "Berichtigung (§ 17)" (the category's rate or its electronic invoice's tax, but in the month paid – never the month its
purpose names or that of an invoice) or "Berichtigung, uneinbringlich (§ 17)" (the same; where it lowers a taxable sale its base
also in Kz 50, where it lowers input tax that also in Kz 37 – both already contained in the numbers above them; money in later on
such a sale, or a tax-free one, in neither). A payment without a category counts with a rate of its own; the two corrections are
offered only with a category (they go by its rate). Not shown for transfers, repayments and interest on a loan account (no return reads them). Saved as chosen.

Below it, where the payment has an electronic invoice: "Vorsteuer <amount> – aus der E-Rechnung <number>" = the input tax that counts instead of the
category's rate (gone once the user chooses another rate for the payment), never more than the invoice states; orange = why the payment does not fit it.

## transactions.vatlease — Miete nach dem Mietvertrag
Below the payment's Umsatzsteuer, with Soll and a lease in Kontor: "Miete von <tenant> – in der Voranmeldung zählt der Mietvertrag,
nicht diese Zahlung" – the payment is matched to that lease (the link), whose rent is in the return month by month (tax.vatrent). Or
"Sieht nach der Miete von <tenant> aus – nicht zusätzlich gezählt": the name or amount fits, but the lease does not name this payer.
A rate of its own chosen above makes the payment count by itself.

## transactions.receiptkind — Belegart und Rechnungsdatum
Under each receipt in a transaction's side panel. Belegart: "Rechnung" = it proves a payment (invoice, till receipt, notice,
statement of charges), "Unterlage" = it goes with it but proves nothing (contract, policy, information) – the user's choice, else
what Kontor read from the receipt's text (or its electronic invoice), else (linked to a transaction) Rechnung. Rechnungsdatum (only for a Rechnung): the day the
invoice was written, optional and only ever entered by the user – orange while empty; "aus der E-Rechnung" = the date its electronic
invoice states, which counts until the user enters another; "Vorschlag <Datum>" = the date Kontor read from the receipt's text, entered with a click. The income tax counts the day paid; the invoice date is for the advance VAT and the
tax adviser (missing ones: tax.invoicedate).

## transactions.einvoice — E-Rechnung
Under a receipt that is or holds an electronic invoice (EN 16931: XRechnung as an .xml, ZUGFeRD or Factur-X in a PDF): its number, date,
gross amount and the VAT in it, exactly as its data say – not read from a picture or a text. The button shows the invoice (transactions.invoiceview).
Orange "Geht nicht auf" = Kontor worked the sums out again to the cent and they do not match, or something is missing; each problem with
both amounts – Kontor uses nothing of such an invoice (no date, no input tax). "Steht im Text der PDF nicht oder anders" = the PDF's visible page
does not say what the data say (number, date, gross, to pay, IBAN); the data are the invoice. "nicht mit den Daten verglichen" = the page's
text could not be read; "Nur Nummer und Datum ... verglichen" = a long PDF, read in part. "Als E-Rechnung nicht lesbar" = why the file is not read
(damaged, another kind of .xml, an old format); it stays stored as it is.

## transactions.invoiceview — Ansicht der E-Rechnung
An electronic invoice laid out to read: issuer and customer, number, dates, time of the service, each line (quantity, unit price, VAT
rate, net and its own allowances and charges), allowances and charges, net, VAT per rate, gross, what was paid before, what the issuer
collects for others (not part of its own amounts and tax), what is to pay, IBAN, payment terms, notes, names of files inside it (not
opened). All from the file, read anew; the warning on top names sums that do not add up. "Menge mal Preis ergibt …" at a line = its net
is not its quantity at its unit price; allowed (gross prices, insurance), so the invoice counts all the same. "Original herunterladen" =
the file itself.

## transactions.rowmenu — Rechtsklick auf einen Umsatz
The menu of a row (right click or ctrl-click; above the assistant's entries): Details = the row's details (as a click); Auswählen /
Nicht mehr auswählen = the checkbox; Beleg hinzufügen … = a file for it; Nach diesem Namen suchen = the search for its name in the names, whole,
in quotes, as name:"…" (a quote in the name: each part whole), the search options back to their start; Gegenbuchung … = the form of
transactions.book, filled in with the row's date, whole name and purpose and its amount the other way round, in an offline account
other than the row's, in its currency if there is one (else the amount left empty). Only at the Mac or an added iPhone, not in the
demo, not for a booking of Kontor's own rules; no other offline account: not offered. Nothing of the transaction itself changes.

## transactions.selection — Beleg für mehrere Umsätze (Seitenfenster)
The transactions selected on the page (checkboxes, ⌘- or ⇧-click on rows; while it is open it follows each change), earliest first: their number · Summe = their sum (as in the bar above the
table); each with booking date, counterparty, purpose, amount and – green – the number of receipts it has already (the first 100
listed under "Umsätze", the rest named). Above that list, right below the number and sum: the same ways to add a receipt as for one
transaction (upload up to 60 MB, a file already in the receipt folder, a link to a file on the Mac) – for all of them at once: an uploaded file is stored once in the receipt folder
(named after the earliest of them, in its subfolder) and linked to each; a transaction it is linked to already gets no second link.
Removing it from one transaction leaves the file for the others ("delete the file too" only takes it with the last link).
