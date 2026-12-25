# accounting — Buchhaltung
The bookkeeping files of the companies (every active area that is not private): trial balance (SuSa, Summen- und Saldenliste),
short-term income statement (BWA) and statement of values (Wertenachweis) as the accountant hands them out – CSV, Excel or PDF, one
company and one period per file. Kontor reads them at the Mac, keeps them encrypted, and checks them against themselves; nothing here
changes MoneyMoney or, so far, any other figure in Kontor. Two views: the list per company, and one file ("‹ Alle Dateien" leads
back). Amounts in €; a balance is marked S (Soll, debit) or H (Haben, credit) as the accountant writes it. No figure is ever
guessed: a line that is not certain is counted nowhere until the user confirms or enters it.

## accounting.files — Dateien
The files of the company chosen above, newest period first. Zeitraum = the months the file covers (from the file, else its name, else what the
user said; opens the file); Art = SuSa, BWA or Wertenachweis; Datei = its name and the day it was loaded; Prüfung = the most pressing
thing about it: "nichts erkannt" (no figures found), "Art wählen", "nennt <Gesellschaft>" (its heading names another company than the
one it is filed under), "Beträge in TEUR" (or another money: nothing counts), "Zeitraum fehlt", "Blatt wählen", "Spalte wählen", "Soll/Haben
wählen" (one question about the whole list, answered in the file), "N Stellen prüfen" (lines not read for sure), "nur Kunden/Lieferanten" (no trial
balance), "<Betrag> Abweichung" (SuSa: debit minus credit), "N Summen weichen ab" (sums the file prints that its lines do not give), "nicht
prüfbar" (it prints no sums to check against), "geht auf" (it adds up). Grey with "ersetzt": a file loaded later covers the same company, kind and period, and counts – the older one no longer does.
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
statement it belongs to. "ohne Zeitraum": headings of columns whose period nobody can tell from the file (or that repeat a day already read) – their
figures are not read.
