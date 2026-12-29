# accounting — Abschlüsse
The right part of the page Steuer (its tabs right of the thin line; the left ones: tax). The bookkeeping files of the companies (every active area that is not private): trial balance (SuSa, Summen- und Saldenliste),
short-term income statement (BWA), statement of values (Wertenachweis) and list of open items (OPOS) as the accountant hands them out – CSV, Excel or PDF, one
company and one period per file. Kontor reads them at the Mac, keeps them encrypted, and checks them against themselves; nothing here
changes MoneyMoney or, so far, any other figure in Kontor. Tabs: "Bilanz und GuV" (both out of a company's trial balance), "Kennzahlen"
and "Dateien" (the list per company; one opened shows that file, "‹ Alle Dateien" leads back). The company chosen is the one of the tax tabs, too. Amounts in €; a balance is marked S (Soll, debit) or H (Haben, credit) as the accountant writes it. No figure is ever
guessed: a line that is not certain is counted nowhere until the user confirms or enters it.

## accounting.files — Dateien
The files of the company chosen above, newest period first. Zeitraum = the months the file covers (from the file, else its name, else what the
user said; opens the file); Art = SuSa, BWA, Wertenachweis or offene Posten; Datei = its name and the day it was loaded; Prüfung = the most pressing
thing about it: "nichts erkannt" (no figures found), "Art wählen", "nennt <Gesellschaft>" (its heading names another company than the
one it is filed under), "Beträge in TEUR" (or another money: nothing counts), "Zeitraum fehlt", "Blatt wählen", "Spalte wählen", "Soll/Haben
wählen" (one question about the whole list, answered in the file), "N Stellen prüfen" (lines not read for sure), "nur Kunden/Lieferanten" (no trial
balance), "<Betrag> Abweichung" (SuSa: debit minus credit), "N Summen weichen ab" (sums the file prints that its lines do not give), "nicht
prüfbar" (it prints no sums to check against), "geht auf" (it adds up). Grey with "ersetzt": a file loaded later covers the same company, kind and period, and counts – the older one no longer does.
"abgerufen am …" instead of the day it was loaded: the list came from the data warehouse (Einstellungen → Data-Warehouse), one per month; it cannot be
changed here, and one deleted comes back with the next fetch. Where a file and the data warehouse cover the same month, the user's file counts, unless
he chose the data warehouse for the company (Bilanz und GuV).
Below: files dropped or chosen are loaded for that company, several at once; the same file twice is refused. "Ohne Gesellschaft": files
whose company no longer exists as an area.

## accounting.file — Eine Datei
What the file is: Gesellschaft (orange "nennt …" when its heading names another company), Art, Zeitraum from – to with where it comes from: "aus der
Datei", "aus dem Dateinamen", "von dir" or, red, "bitte angeben"; "Beginn angenommen": the file names only the end, a SuSa or BWA
then runs from January. "Blatt": an Excel file with the same accounts in several sheets – the latest period's counts, or the one chosen.
"Saldo steht in": only where the headings leave open which column is the closing balance (several balances, or only what was booked): each choice with what
it gives for one account; nothing counts until one is chosen. "Minus bedeutet" only where the file has one balance column with signs and nothing tells whether a minus is
debit or credit: chosen once, all lines count. "Original laden" saves the file as it was loaded; "Löschen" removes it and all that was read.

## accounting.checks — Abstimmung
Only a SuSa. Soll = sum of all debit balances, Haben = sum of all credit balances, "Soll − Haben" = debit minus credit: 0 when the list
is whole – a deviation is the exact amount missing or read wrongly (lines still to be checked are not in it). Summen = how many of
the sums the file prints (per class, per page, in all) equal the lines above them; those that do not are listed with the difference.

## accounting.open — Zu prüfen
The lines Kontor did not read for certain and therefore counts nowhere: account and name, below it the sheet or page, the line and why –
no readable figure (what stands there in quotes), the line does not add up (opening + debit − credit ≠ balance), no side (S or H), the account
several times (every line accepted counts), a number that looks like a sum but does not fit its accounts, no account number, the same line of a BWA with another
figure, or recognised from a picture (scan). Each with an amount to enter (and Soll or
Haben) and "Übernehmen", or "Weglassen" – then it counts as not there; ↺ takes either back. "N Beträge übernehmen" (held) confirms all
lines at once whose amount was read and only needs a look (not those that stand there several times). The number on orange = lines still open.

## accounting.lines — Gelesen
What Kontor read and counts. SuSa: account, name, balance with S or H; the heading says how many accounts, and how many personal accounts
(customers, suppliers – longer numbers), which are details of the collective accounts and not listed or added again. BWA: each line of
the statement in every period the file has as a column, costs positive; "Rechnung" = whether each column's own sums follow from its lines (Umsatz to Rohertrag to
Betriebsergebnis), else by how much not. Wertenachweis: each account with its figures, under the item of the balance sheet or income
statement it belongs to; two columns of one date (Soll and Haben, Aktiva and Passiva) are one balance with its side. "ohne Zeitraum": headings of columns whose period nobody can tell from the file (or that repeat a day already read), or whose
side (debit or credit) nobody can, their headings run into one in a PDF – their figures are not read.

Offene Posten: each invoice that is open – account, name, number, invoice date, due date, amount (S = owed to the company, H = owed by it). "nicht lesbar": the file
has something else than a possible day there; "–": it names no due date. A balance beside the amount is read as what is left of it, or – where it adds up from line to line, oldest or newest first – as the sum so far (then the amount counts); where it could be either and the two differ, or is more than the amount and no such sum: to be checked. The day of the list is its own, or the last day of the month the user said.

## accounting.items — Offene Posten
The newest list of open items (OPOS) up to the month shown, for customers and suppliers each, with its day ("Stand") and file ("Quelle"). All of it is as of
that day: what was paid since is still in it. Per row (Forderungen = what customers owe, Verbindlichkeiten = what is owed to suppliers; both positive, a credit note negative): "Summe", then the parts by due date, which add up to it:
"fällig später" (in more than 30 days), "fällig in 30 Tagen" (from that day on), "überfällig 1–30 Tage", "31–60 Tage", "61–90 Tage", "über 90 Tage", "ohne Fälligkeit" (the list names no due date, or none that
can be read – never estimated). Below: whether the sum agrees with a trial balance that ends on the same day ("wie in der SuSa"), else both sums and the
difference, with the accounts that differ; lines of the list still to be checked, which count nowhere. "Je Kunde", "Je Lieferant": each with what it owes, how much of it is overdue, and its invoices.

## accounting.statement — Bilanz und GuV
The company's balance sheet and income statement for the month chosen ("Stand", the newest first), out of the trial balance that counts for
it. Every account belongs to one item, by the standard chart of accounts (Kontenrahmen SKR03 or SKR04, recognised by the names of the
accounts, or as the user chose) or as the user assigned it. Without a trial balance there is nothing to show: a BWA has no balance sheet.
"Geschäftsjahr ab" = the month the company's business year begins with: from there the income statement runs. January, or what the file
says, unless the user chose a month.

## accounting.warehouse — Datei und Data-Warehouse
Only where this month has both a loaded file and a list from the data warehouse: which of the two counts, and the accounts whose balance differs, with
the balance in each and the difference (data warehouse minus file; the balance itself where only one has the account). "Es zählt" chooses for all months of the
company. Each month's list comes from one of them; a single month among the key figures is the difference of two lists, which may come one from each. Customers and
suppliers are compared only where both list them.

## accounting.source — Quelle
The file these figures come from, and when it was loaded; the link opens it.

## accounting.balance-check — Abstimmung
Aktiva = everything the company owns, Passiva = equity (with the result of the current year) plus debts, Abweichung = Aktiva minus Passiva:
0 when it adds up. Ergebnis = profit or loss since the beginning of the business year. Below, only what applies, each with its amount: lines of the file
that do not count yet (not read for sure), debit and credit of the file differing, accounts without an item, accounts carried forward
(class 9) that do not cancel out – together exactly the difference; besides: customers' or suppliers' accounts that do not add up to the collective
account, a deficit (debts larger than what there is), and a heading that names a shorter period than the income accounts run (they run
since the business year began, or debit and credit would not agree).

## accounting.proof — Wertenachweis
Each statement of values of the same month held against the trial balance: the accounts whose amounts differ, both figures and the
difference (its sign left out: a statement of values prints debts and income without one).

## accounting.unplaced — Konten ohne Posten
Accounts the chart of accounts leaves free (or every account, while no chart is known), with their balance: they stand in no item until the
user chooses one; it then holds for every period of the company.

## accounting.balance — Bilanz
Aktiva and Passiva in the order of the law (HGB § 266): each item with the sum of its accounts, ▸ shows them, ✎ assigns one to another item ("von
dir" marks those). A deduction is negative. A bank account overdrawn is a debt to the bank, each account by itself; input and output tax
together are one claim on or debt to the tax office, clearing accounts likewise. Personal accounts of customers and suppliers are the detail of the collective
accounts and are not counted twice. "Ergebnis des laufenden Jahres" is the result of the income statement below.

## accounting.bookings — Buchungen eines Kontos
Opened with ≡ beside an account (only at the Mac, where the data warehouse is set up and the company assigned): its bookings from the beginning of the
business year to the end of the month shown, newest first, asked of the data warehouse (view kontor_buchungen) at that moment and not kept – Datum, Gegenkonto,
Beleg, Buchungstext, Soll, Haben. Above: how many, the sums of all of them, and whether they make exactly the change of the account's balance; if not, by how much
(booked since the list was fetched, or missing in one of the two views). Without a list from the data warehouse for the month: not compared, and said so.
At most the newest 1,000 are listed; the sums are of all.

## accounting.income — Gewinn- und Verlustrechnung
Since the beginning of the business year, total cost method (HGB § 275), costs negative. Rohertrag = Umsatzerlöse + Bestandsveränderung +
aktivierte Eigenleistungen − Materialaufwand; Betriebsergebnis = Rohertrag + sonstige Erträge − Personal − Abschreibungen − sonstige
Aufwendungen; Ergebnis nach Steuern = that plus income from investments and interest minus interest and taxes on income; Jahresergebnis =
minus other taxes (such as car tax).

## accounting.figures — Kennzahlen
The company's key figures up to the month chosen, for the business year so far, the month alone or the last twelve months, beside the same stretch a year
before; "–" = the loaded files do not say it (nothing is extrapolated). A trial balance (SuSa) only says sums since the business year began: a month is
the difference of two lists, twelve months = this year so far + all of last year − last year so far. From trial balances alone where they reach, else from
income statements (BWA), else from both – an EBITDA then only from whole stretches of either, never one less the other (a BWA leaves neutral income out).
"Geschäftsjahr ab": the month it begins with, as assumed or as the user said. Umsatz = revenue; Rohertrag = revenue + change in stock of products + own work − materials; EBITDA =
Rohertrag + other operating income − staff − other operating expenses − write-downs of current assets − other taxes (before interest, taxes on income
and depreciation of assets; in a BWA: Betriebsergebnis + Abschreibungen); Ergebnis = result of the stretch. "Am Stichtag" (only out of a trial balance;
compared with the same day last year, else the last year's end): Liquidität = cash and bank balances − overdrawn accounts; Working Capital = stock +
trade receivables − advances received − trade payables; Nettofinanzschulden = bank loans, bonds, other loans − cash − securities (negative: more money than
debt); Eigenkapital with the current result. Veränderung = this minus last year's, below in percent.

## accounting.derivation — Herleitung
What the figure above is made of (▸ opens it): its parts, a cost or deduction negative, together exactly the figure; then the files it comes from, "−" where
one is taken off, and those of last year's figure.

## accounting.shares — Verhältnisse
Rohertrag and EBITDA in percent of revenue; equity in percent of the balance sheet's sum; net debt as a multiple of the EBITDA of the last twelve months ("–"
without debt or without a positive EBITDA); below net debt what is not in it: loans of the partners and of affiliated companies, which may be capital in all but name.

## accounting.figures-check — Zu beachten
Only what applies to the files these figures come from: lines not counted yet, accounts without an item, debit and credit differing, a start of the business
year that was assumed – and figures the BWA of the same stretch gives differently, with the difference.
