# kontor — Kontor
Kontor reads the banking app MoneyMoney on this Mac (accounts, balances, transactions, categories) and shows the user's money as
balance sheet, cash flow and planning – for each **area** (Bereich): the private area and each company (GbR, UG, GmbH …). Every
account belongs to exactly one area and has one **position** (Position) of the balance sheet. The area switch at the top of a page
(e.g. "Privat · Alpha GbR · Beta GbR"; a menu where the names do not fit side by side) chooses whose figures are shown; a company's figures are always the company's own (100 %),
never the user's share – the share shows only in the private area, as the value of the stake account (share × the
company's net worth, kept by a booking rule).

Positions, from most to least liquid: Zahlungsmittel (cash), Wertpapiere (securities, portfolios), Festanlagen (term investments),
Immobilien (real estate), Beteiligungen (equity stakes), Sachwerte (tangible assets), Forderungen (receivables), Sonstiges
(other), Verbindlichkeiten (liabilities, negative). Not in net worth: Eventualverbindlichkeiten (guarantees) and accounts set to
"nicht bilanzieren"; accounts in a foreign currency are never converted (shown outside net worth). **Nettovermögen** (net worth) =
the sum of all balances of the area in net worth: assets minus liabilities.

Time: values are **month-end balances**; the running month shows today's balance. Month labels like "Okt 26" (in English "Oct ’26") mean October 2026;
"Nov 25 – Okt 26" is a range of months, both included. Charts and the overview count the **closed months** (the running month is
not finished); "12 Monate" means the last twelve closed months. The running month or year is shown faded; **plan** values (the
running month as expected, and later ones) are faded and hatched. Year columns: flows summed ("Σ 2026"), balances at year end.

Cash flow (Cashflow), the same outline for every area: **Überschuss** (surplus: Einnahmen income minus Ausgaben expenses of everyday
life or business, by fixed positions with the user's MoneyMoney categories in them; no interest or dividends – as German GAAP's
cash flow statement has it, DRS 21, in every area), **Investitionen** (investing: buying and selling assets – money leaves the bank
account but stays wealth; also **Kapitalerträge**, interest and dividends received, which do raise net worth), **Finanzierung**
(financing: loans taken up, repayment, interest paid, partners' contributions and withdrawals, distributions paid). Their sum, together with
what is unclear, is the **Veränderung Zahlungsmittel** (change in cash). **Veränderung Nettovermögen** (change in net worth) =
Veränderung Zahlungsmittel + **Umschichtungen** (money that left the bank accounts but stays wealth: investments, repayment of
loans, money taken up as a loan with a minus) + **Wertänderungen** (changes in value without a payment: prices, revaluations,
participations). Transfers between the user's own accounts never count as income or expense. Transactions without a category
are estimated by Kontor ("geschätzt") – nothing is written into MoneyMoney for that.

How a category is written: its name, and small before it (in a list: on a line below it) the parents that tell it from other
categories of the same name -- "Parkweg › … › Miete" is the category Miete somewhere below Parkweg ("…" = levels left out; "›"
separates a parent from what lies in it). Only as many parents as it takes; pointing at it shows the whole path as in MoneyMoney.
A top-level category stands with its name alone.

How figures are written: amounts in € with the cents set smaller; "T" = thousand (420T = 420.000 €), "Mio." = million. Inflows,
income and assets positive; outflows, expenses and liabilities negative – in flow tables with a sign (+/−), balances without "+".
A percentage beside an amount is, unless the description of the place says otherwise, that amount's change against the comparison
period named there (usually the same months a year before); the amount itself is the value of the period shown, not a change.
"±0 %" means unchanged; "+2k %" means about +2,000 %. A share ("Anteil", "22 %" inside a ring) is a part of the whole, not a change.
"unbekannt" means Kontor does not know the value – Kontor never estimates a balance. Green: income, inflow, better; red: expenses,
outflow, worse – for investing, financing and value changes without judgement.

Booking rules (Buchungsregeln) let Kontor book into the user's offline (manual) accounts in MoneyMoney – loans (repayment and
interest), participations (share × value), account mirrors; these bookings carry a mark like "#kontor-zins-2026-10" and are listed
under Auto-Buchungen. Kontor never changes bank accounts, never transfers money and writes into MoneyMoney only what the user
approved (and the category of transactions the user assigns under Kategorisieren).

Pages marked "Alpha" (Investitionen, Steuer) are still being finished.

## kontor.search — Schnellsuche
The quick search (⌥Leertaste, option and the space bar, or "Suchen" at the top of the menu; on the iPhone in the menu): one field over the page, like Spotlight. It finds
by name and by everyday words, forgiving typing errors and umlauts written otherwise: pages and their tabs, single settings and booking
rules, areas, accounts (also by IBAN), investments, leases and tenants, linked documents, categories, cash flow positions and
sections of the help – in groups, the likeliest first, at most five of each until the rest is shown ("… weitere Treffer"). An
account's hit shows its balance on the right (as MoneyMoney reported it, in the account's currency). A hit opens its place and marks
it for a moment; accounts and categories open their transactions, a portfolio its row in the balance sheet. The last entry hands
what was typed to the assistant as a question. Transactions ("Umsätze") are found as on Umsätze & Belege – by name, purpose,
category, account, IBAN, amount as written ("1.200", "1200,50") and booking day ("12.03.2026", "12.03.", "März 2026", a year beside
other words): five, those that fit by name or amount first, then the newest; the amount stands on the right; a hit opens the
transaction's side panel, "Alle unter Umsätze & Belege" the list with the same search. "Nach Bedeutung" (only with the model for it, a moment later, below the
words' hits, at most five, nearest first): sections of the help and counterparties whose texts mean the same without the word –
a counterparty when at least half of its bookings fit, with their number; its hit opens them. Receipts ("Belege") by file name and note: opened at their transaction. Empty, it shows the places opened last on this device ("Zuletzt geöffnet", gone when
Kontor is locked). It only looks and jumps: nothing is changed.

## kontor.report — Bericht (window)
Opened with "Bericht" above balance sheet and cash flow: a report of one or two pages (PDF, in German) for each area ticked. "Monat" /
"Jahr" and the menu beside it: closed months or calendar years, the last one preselected; with several areas only the periods all
of them have ("kein gemeinsamer Zeitraum": none; "noch kein abgeschlossener Monat" / "noch kein abgeschlossenes Jahr": nothing to report on yet). "Inhalt": the parts of the report – Das Wichtigste (sentences Kontor forms by
fixed rules from the figures, not a language model), Vermögen und Schulden (balances at the period's end, change against the month
before and the year before, net worth over twelve months), Geldfluss (a month beside the average of up to twelve months before it and
the same month of the year before; a year beside the year before), Größte Abweichungen (by category, against that average or year),
Immobilien (rent due and received including service charges and VAT – received and late "unbekannt" for months before the bookings known –, rent late, interest paid, loan balance), Was ansteht (deadlines
and open points as of today, those of the parts chosen only: VAT returns, tax returns, service charge statements, leases, loans and fixed
rates, late or due soon – from Fristen & Termine within three months, nothing ticked off there, never your own dates or planned events). Every figure is the one of balance sheet, cash flow and the property's leases; an unknown balance stands
as "unbekannt" – also one before the first bookings a bank delivered, where the pages count nothing. "Vorschau" shows the PDF and keeps nothing; "Erstellen" (held down) puts one PDF per area into the receipt folder
under Export/Dokumente/<Bereich>/<Jahr>. "Bisher erstellt": the reports made, newest first, with the day each was made.
