# properties — Investitionen
The page Investitionen: every investment (each property, each participation) with its account -- what was paid for it, what it
cost and brought, its worth and debt, the result -- and, per property, calculations. The accounts hold booked figures (taken
from the cash flow's rows and the balance sheet), the calculations the user's assumptions.
Calculations of real-estate objects: per object any number of scenarios (one active) built only from the user's inputs – a
projection, not figures from MoneyMoney – and, against MoneyMoney, a plan-vs-actual comparison. Rows are calendar years from the
month of transfer (the first may be partial: "(n Mon.)"). Simplified: tax per partner = share × result × tax rate (no
progression, no loss offset), depreciation linear. Amounts are signed from the object's view: income positive, costs and payments
negative; remaining debt and value positive.

## properties.investments — Alle Investitionen
One row per investment, whole €, grouped by area (a heading per area when there are several; its cash flow holds the
investment's payments): every property, every investment the user set up himself ("Neue Investition": any kind -- Beteiligung,
Immobiliengesellschaft, gewährtes Darlehen, Fonds … --, made of the accounts and categories he chose: properties.parts), and every
account with the position Beteiligungen that belongs to none of them, is not hidden, and holds a value or was ever paid for. Under
the name: its kind ("in Planung" for a property whose scenario feeds the planning; "N Teile nicht gezählt": accounts or categories it names
but cannot count, see properties.parts; "N offen": steps of its setup missing or gone, see properties.setup). The name opens its page (a property's tab Ergebnis). Eingezahlt = the user's own money
that went in: all of the investment's payments netted per month, the months below zero (shown negative; "unbekannt" when the
purchase is not in the data). Zurück = the months above zero (income, withdrawals, a sale -- after costs, interest and
repayment). Wert = the balances of its accounts now, together; Restschuld = the debt of its loans now (negative); Eigenkapital
= Wert − Restschuld. Ergebnis = Eigenkapital + Zurück − Eingezahlt (green above zero). Vervielfachung = (Zurück + Eigenkapital)
÷ Eingezahlt, e.g. "1,06×". Rendite p.a. = the money-weighted yearly return (internal rate of return) of the monthly payments
with the Eigenkapital as the last one; "–" under a full year or without money both in and back. "unbekannt" = the data do not say
it (see properties.result); "–" = nothing. Summe below each area with several rows: the columns' sums, "unbekannt" where a part is
unknown. No sum over all areas: a company's area counts all of it, the stake in it only the user's share -- and the stake is that
company again. iPhone: Wert, Ergebnis and Rendite only.

## properties.hidden — Ausgeblendet
Accounts the user hid: participations ("Ausblenden" on its page: not listed on their own) and accounts that belong to no
investment ("Ausblenden" under the list: no longer named there); ↺ shows one again. Its account and bookings stay as they are;
added to an investment it counts there.

## properties.setup — Einrichtung
At the top of an investment's page while something is missing, gone or proposed (set up fully: not shown). Lines: "Konto für den
Wert fehlt" -- no account holds its worth, so Wert, Eigenkapital and Ergebnis are "unbekannt"; "Keine Kategorie verknüpft" (a
property: none of its payments counts as its own; Kontor's proposal stands at its category field); "Fehlt in MoneyMoney: …" --
accounts or categories it names that MoneyMoney no longer has (deleted or renamed: they count for nothing until chosen anew);
"Vorschlag: <Konto>" with Übernehmen -- an account of its area that no investment names and that fits this one (see
properties.unlinked; for its worth: a property's first becomes its Objektkonto, else one more account; a loan: one more loan).
"Optional:" what it may have and lacks -- Darlehen, Kalkulation (a property: result after tax, Soll/Ist), Gesellschaft (a
participation: its worth from the company's area, rule under Konten & Regeln → Beteiligungen), Kategorien für Einlagen und
Rückflüsse. Nothing counts before Übernehmen.

## properties.worth — Wert nach der Miete
On a property's page above its settings, only while its multiple is set ("Jahresnettomiete ×" in the settings) and there is a change
in value to book or something is missing. Wert Ende <last year> = net rent of that calendar year as agreed in its leases (tab Mieter:
each month its rent stage, net rent alone -- no service charges, heating, other, no VAT; agreed, not paid) × the multiple the user
set (Kontor never proposes one); "im Konto standen" = what its property account and further accounts held on 31 December of that
year; the button's amount = worth − that. Payers of rent no lease claims in that year are named as not included. The button opens
the form for a booking by hand, filled in (property account, 31 December, "Wertanpassung", the derivation as purpose): booked only
when the user confirms it there; what was booked since stays on top. "Für <year> so lassen" = no proposal for that year, nothing
booked. "unbekannt": no property account, one in another currency or nothing in it yet on that day; no rent in the leases, a lease
that cannot be read, or a month of that year without any lease (named: empty or not entered, Kontor cannot tell). Below the field
instead: the account shows that worth (less than 1 € off), or left as it is. Sold: nothing. No influence on tax or depreciation.
Also on the overview under "Offen" while there is one to book.

## properties.parts — Woraus eine Investition besteht
On an investment's page (and, as "Weitere …", on a property's): Name, Art (only its name and sorting -- every kind has the same
account), Bereich (whose cash flow and balance sheet it is taken from), Notizen, and three lists, each changed at once:
- Konten: the accounts whose balances together make up its Wert -- e.g. the share in a partnership and the capital or loan
  account there (left out, it counts for nothing). Money paid into them counts as paid in, out of them as back.
- Darlehen: loan accounts that finance it -- their debt is its Restschuld, their interest and repayment its payments.
- Kategorien: MoneyMoney categories (with all their subcategories) whose transactions belong to it -- price, purchase costs,
  income, costs, interest, repayment by their names; greyed without ✕: categories whose target account (Konten & Regeln →
  Cashflow-Positionen) is one of its accounts.
An account and a category count in one investment only, the first that names them (properties first, then the user's in their
order, then participations alone); a payment in a subcategory counts where its category is named most closely. One of another
area, gone from MoneyMoney or already counted elsewhere is named below the card ("nicht gezählt"). A participation alone (from its
account) shows the same card, its own account without ✕: the first change makes it the user's own investment; "Ausblenden"
takes it off the list.

## properties.result — Ergebnis einer Investition
The account of one investment by calendar year (first column Gesamt = all years; years from its first payment on), whole €, money
out negative. The payment rows on top (properties.result.lines) are taken from the rows of the area's cash flow, so they agree
with it to the cent; below them:
- Eigenes Geld: the sum of all payment rows -- the user's own money in (−) or back (+).
- Wert, Restschuld (negative), Eigenkapital = Wert − Restschuld: from the balance sheet, per year at the year's end (the current
  year: now). A loan without an account (only categories): what was taken up less what was repaid, if the drawdown is booked.
  "Herleitung" beside Wert (a participation): how the company is valued and every step to the user's share (drawer.value).
- Ergebnis: Gesamt = Eigenkapital + Eigenes Geld (= change in value − purchase and sale costs + income − costs − interest), before
  income tax (that is the investor's, not the investment's; after tax: properties.result.tax); per year = change of the
  Eigenkapital in the year + that year's Eigenes Geld (the years add up to Gesamt). Sold: its account at 0, the result is all
  that came back.
- Vervielfachung and Rendite p.a.: as in properties.investments.
Notes below when something is "unbekannt" (never estimated): the purchase is not in the data -- no payment for it, or its
account already held a value before the month of the first payment (bought earlier, topped up later): no Ergebnis,
Vervielfachung, Rendite --, no account that shows its value, or repayments by category with the loan in no
account. "Noch nichts zu zeigen": no payment and no value yet.

### properties.result.lines — Zahlungen
Each payment row of the account, like a depot's: what a category below the investment's branch is for follows from the levels
below the branch only, never from those above it (the group it is kept in: the GbR's name, "Immobilien & Beteiligungen").
- Kauf, Modernisierung, Einlagen: paid for it -- transfers into its account (into an account no investment has: by the category
  beside the transfer, at the bank or at the account), a purchase category whose target it is (building
  work that raises a property's value -- a modernisation, an extension, a conversion -- included), contributions to a
  company of the user's own; plus what a loan paid to the seller directly ("direkt, nicht über dein Konto": booked on the loan
  and the asset account, no money of the user moved -- it also stands under Darlehen ausgezahlt, so both cancel out). What a
  partner paid straight (booked on his capital account) is paid for it, too, but no loan of it.
- Kaufnebenkosten: categories named as purchase costs (notary, land transfer tax …, or anything below "… › Kauf" naming a
  cost: "Kauf › Notar") below its branch or into its account -- a refund there too.
- Darlehen ausgezahlt: drawdowns of its loans (only shown if any). Verkauf und Entnahmen: money back out of its account -- the
  price it was sold for ("… › Kaufpreis" money coming in, "… › Verkauf", "… › Verkaufserlös"), withdrawals.
- Verkaufskosten (only shown if any): what selling it cost -- "… › Verkaufskosten", or money going out below "… › Verkauf"
  ("Verkauf › Makler"). Like the purchase costs an investment, not a running cost.
- Erträge: rent of the property / distributions and other income in categories below its branch (a name Kontor does not know:
  by its sign). Laufende Kosten: expenses there. Umsatzsteuer (only shown if any): VAT paid to or refunded by the tax office in
  categories below its branch or added to it on its page (properties.result.vat).
- Zinsen, Tilgung: of its loans (the loan accounts linked at the property, or categories below its branch; an early repayment
  charge booked in the loan account counts as interest).
- A row with several sources lists them indented (the cash flow row or the category).

### properties.result.tax — Nach Steuern
Only for a property with an active calculation and a linked branch (its object under Steuer: the branch's last level). Steuer (gerechnet): per year its taxable
result under Steuer (rent, costs, debt interest, AfA -- the result of its object there) × the calculation's tax rate (all partners:
share × rate, summed; a year in which the area had other partners or shares: theirs of that time, as in the tab Rechnung); a loss
above zero (tax saved), a gain below. Not the refund from the tax office (that mixes all income and
years). Ergebnis nach Steuern = Ergebnis + Steuer, per year too; Rendite p.a. nach Steuern: the same IRR with each year's tax at
the year's last month (as the calculation does).

### properties.result.moved — Umgebucht, nicht gezählt
Below the account of a property: "X kamen aus „‹account›“ in ihr Konto, zählen aber nicht als gezahlt" = the same amount left an
account beside the bank (one for down payments, a partner's) and came into the property's, at most 5 days apart, while no payment
carries the category of its purchase: its result is too high by that. "X gingen aus ihrem Konto nach …, zählen aber nicht als Erlös":
the same for a sale paid straight to somebody (result too low). Kontor does not count it by itself. Right once the payment from
the bank (at a sale: the booking in the other account) has the category of the purchase (sale) -- chosen under Kategorisieren.

### properties.result.vat — Umsatzsteuer ohne Anlage
Shown below the account of an investment with income when its area paid VAT to (or got it back from) the tax office in a
category that no investment holds (one VAT return for the whole company): the amount, money out negative. The income above
then still contains the VAT received with the rent, the VAT paid on is not deducted -- its result is too high by it. Kontor
does not share it out (which property it was for, the bookings do not tell); adding the VAT category to the one investment it
belongs to (above, Weitere Kategorien) counts it there as the line Umsatzsteuer.

## properties.afa — Abschreibung
The property's asset register (tab Abschreibung, the number = its open hints): built from the bookings of its branch (its
category and below, in its own area -- none set: in any, its AfA counted where its price was paid), from what went into the property's
account without that category ("Umbuchung", no category, or paid by the loan directly to the seller: listed under "→ <account>"; the
same payments as in the cash flow) plus the assets entered on the tab (Anlage eintragen); the tax overview takes the property's AfA from here once it has bookings or a transfer entered (a value
typed under Steuer → AfA (manuell) still comes first; without a register: the active calculation's). The calculation stays the
plan and is never changed by it. Nothing here is written to MoneyMoney: kinds and splits are Kontor's own, saved with the property
by the booking's id. Hints on top (warn = counted as open, also as a line under Offen on the overview): costs of no clear kind
(a notary or land register under the closing costs -- purchase contract or land charge? --, "Sanierung", costs booked on the
property's own category, one category for price, costs and building work alike, money into or out of the property's account whose
text says neither or leaves a doubt – a first payment that sounds like building work, a builder's instalment, a sale of less than half the cost, an insurance –: "Zeigen" filters the bookings), a split that no longer adds up to its booking (the category's kind
applies until it is set anew), building share missing (no AfA on price and closing costs), year of completion missing (2 %
assumed), declining balance asked for without housing (or bought after the year it was finished), bookings from several
areas with none set, the base from the bookings off the active calculation's by 1 € or more
(both named); info: an asset entered by hand that is also a payment (or several together: any of up to ten,
of more up to three or any number one after the other) into the property's account, the same to the cent within a year: counts
once (one of the same kind that does not match, or a text that names something else: both count, unclear); price not booked -- price and closing costs taken from the active calculation (its transfer month); only planned (no
booking, no transfer entered): shown here, not counted in the tax.
Without anything to write off: a note and "Anlage eintragen".

### properties.afa.near — Anschaffungsnahe Herstellungskosten
Repairs (kind Erhaltungsaufwand) paid within 36 months from the transfer, net of VAT (the net given on the booking, else from its
category's VAT rate -- then "netto aus dem Steuersatz der Kategorie"), against 15 % of the building's first cost (its share of price
and closing costs; § 6 Abs. 1 Nr. 1a EStG): above it, each repair is listed (date, payee · purpose, gross amount, "ohne Beleg" when
no receipt is linked) and "In die AfA übernehmen" (held, not clicked) moves them into the building as production costs
(tag "anschaffungsnah"; taken back with ↺ on the booking). Below the line a grey line "15-%-Grenze: sum of limit until month".

### properties.afa.settings — Einstellungen
Each saved when left; grey in an empty field what applies and where it comes from. Fertiggestellt (year): the rate by § 7 Abs. 4
EStG -- before 1925 2.5 %, 1925–2022 2 %, from 2023 3 %; held by a business and not let as homes: 3 % from 1986 on (Nr. 1). Gebäudeanteil (%): splits price and closing costs into building and land.
AfA-Satz (%): own rate (comes before the year). Restnutzungsdauer (years, appraisal): rate = 1 / years, comes first of all.
Order without them: the calculation's remaining life, then its rate, else 2 % ("angenommen"). Übergang Nutzen und Lasten
(YYYY-MM): AfA from this month (it counts); empty: the calculation's transfer, else the month the price was paid. Verkauf
(YYYY-MM): AfA up to and including this month; empty: the first incoming sale booking (a price received too; a small sum that comes back, or one paid back by its text, is a refund -- unclear, for you to say). Überwiegend Wohnzwecke: needed for the
declining balance and for spreading maintenance (§ 82b EStDV, only outside a business); empty: the calculation's kind (residential). Degressiv 5 % (§ 7
Abs. 5a EStG, new residential buildings, construction start or purchase contract 10/2023–9/2029; shown with housing): 5 % of the remaining value each
year (pro rata by month in the first), Baubeginn oder Kaufvertrag (YYYY-MM, required), Linear ab (year): from then the remaining value times the
§ 7 Abs. 4 rate.

### properties.afa.years — AfA je Jahr
Per year from the first asset to this year (or the sale): Gebäude (building AfA: straight-line by month -- the purchase from the transfer (also what of its price
and closing costs is paid within a year after it), later additions from the start of their year (R 7.4 Abs. 9 EStR) --, cumulative rounded so the cents add up to the cost; or declining;
a refund lowers what is still to write off, never the AfA below 0 -- one beyond what is left is taken off what is paid later), Inventar (straight-line over its life, 10 years unless
set), GWG (low-value assets, net up to 800 €, at once in the year paid -- with a life set on
it: over that), AfA = their sum (this is what the tax takes), Verteilt (§ 82b)
(maintenance spread over 2–5 years: the year's share, deducted as an expense, not AfA), Restbuchwert (building and inventory at
the year's end, land not included). The selected year is bold.

### properties.afa.assets — Anlagenverzeichnis
For the year chosen (Jahr), what was there by its end: Grund und Boden (land: the rest of price and closing costs after the building share, never written
off), each addition to the building (its share of price and closing costs from the transfer; closing costs paid in a later year
from its start; production costs; acquisition-related production costs -- tag "aus der Kalkulation"/"eingetragen" where not
booked), Gebäude (total cost, method: linear x % or degressiv 5 %, AfA of the year, value left at its end), inventory and
low-value assets each with its month, cost, method, AfA, value left; maintenance spread (§ 82b) with its share of the year; AfA des
Jahres = the sum. Price and closing costs count at the building share; with input tax deducted (area with VAT, the category's
rate chosen) assets count net and the VAT is deductible at once. "Anlage eintragen": kind (Kaufpreis, Anschaffungsnebenkosten,
Grund und Boden, Herstellungskosten Gebäude, Einbauküche/Inventar), name, month, amount, life -- for what MoneyMoney has no booking
of (a purchase before its records).

### properties.afa.items — Eingetragene Anlagen
The assets entered on the tab, each with kind, month and amount; × removes it.

### properties.afa.bookings — Buchungen der Immobilie
The bookings of the property's branch (Wichtige = all but plain running costs, or set/unclear; Offene = unclear, doppelt?, outdated split
or past the 15 % line; Alle): date, payee · purpose (opens the transaction), its category, amount, its kind -- the category's
by default (Kaufpreis/Kaufnebenkosten/Modernisierung … as the cash flow reads them; kitchen/inventory words: inventory; repair
words: maintenance; else deductible at once), changed here per booking; tags for a kind the category leaves open ("Passt" confirms it), "Aufteilung veraltet", "anschaffungsnah",
"auf n Jahre (§ 82b)", 📎 = receipts linked. "doppelt?" = a booking beside the bank whose amount stands once more under the purchase
at most a month apart (the tag's tooltip: which day): money only moved on from an account for down payments counts twice, two
instalments rightly both -- "Einmal zählen" makes it "Schon gezählt" (neither asset nor expense here), "Beide zählen" confirms it;
until then both count. "Passt" confirms the category's kind; "Aufteilen" opens the editor: parts with kind and
amount (euros, or "40 %" of the booking; one part left empty takes the rest; together exactly the booking's amount), Netto
(without VAT; empty: from the category's rate), Verteilen 2–5 years (maintenance, housing only), life for inventory; ↺ goes
back to the category's kind. In the tax overview each part goes where its kind belongs: price, closing costs, land, production
costs, inventory and sale aside (investment), maintenance and deductible as expenses of the property (a split part under
"Kategorie (sofort abziehbar)"), the input tax on assets as "Vorsteuer auf Anschaffungen", spread maintenance only with the
year's share ("Erhaltungsaufwand verteilt (§ 82b EStDV)").

## properties.list — Noch keine Investition
The card shown when there is no investment yet: "Neue Investition" (top right) sets one up -- a property with its calculation,
or any other kind; participation accounts appear by themselves.

## properties.unlinked — Nicht verknüpft
Under the list of investments, headed "Noch nicht zugeordnet": a row each with its name, below it what it is and (with several areas)
its area. First every property without a category of the user's (neither its own nor a further one):
"Keine Kategorie verknüpft" -- none of its payments counts as its own until one is linked. With Kontor's suggestion (the
one category under a rental context that a word of the property's name names): "Vorschlag: <Kategorie>" and **Übernehmen** (sets
it as the property's category); without one, a link to the property's page.
Then one row per account that no investment names but one should -- new in MoneyMoney or not: an account with the position
Immobilien (any area), a loan (position Verbindlichkeiten, a loan by its type or name; not a partner's capital account, a deposit
or a current account's credit line) of an area with a property or an investment the user set up. "Vorschlag: zu <Investition>" with Übernehmen: the one of
its area whose categories its bookings (or the categories whose target account it is) lie below; else the one whose name or
category's last level a word of the account's name names; else the area's only one (a loan only in a company's area; an account
of worth only while that one has none). Without: "Zuordnen …" -- the area's investments, for an account of worth also "Als neue
Immobilie" (a property made with it as its Objektkonto; the area has no investment: that button alone). "Ausblenden": no longer named (properties.hidden). A suggestion never
counts by itself.

## properties.summary — Was sie bringt
Tiles above a property's tabs, on every tab, from its account (properties.account: the same figures, not reckoned again), whole €.
Each tile: what it is, its figure, small below it for when. The first four are one column of that account, named below the
figure: the running year "mit Plan" (booked to date + the active
calculation's months left) where it has a calculation, else "bis heute" (as booked); nothing booked: the first planned year
("Plan"); nothing planned either: the last year booked ("Ist"). Vermögensaufbau = Cashflow + Tilgung (no change in value): by this
much the property grows the owner's wealth in that year. Cashflow = rent less costs, reserve, interest, repayment and
distributions. Tilgung = what the remaining debt falls by (shown above zero). Rendite aufs Eigenkapital = Vermögensaufbau ÷ one's
own money in it at the start of the year (properties.account.wealth). "Vermögensaufbau" with "seit JJJJ" = the Vermögensaufbau of every
booked year added up, from the first booked year to today (left out where the running year is the only one booked and the first
tile shows it). "Eigenkapital" with "heute" = value − remaining debt today ("Ende JJJJ": at the end of the last year booked,
where nothing is booked in the running year). Green above zero, red below (Tilgung and Eigenkapital plain). "unbekannt" = not
known, as in the account (a sum with an unknown year is unknown, never a part of it); "–" = nothing. No tiles where the account has
no column (no category, no booking, no calculation).

## properties.object — Objektangaben
Folded into one line once it is set up (the line names area, category and value account; a click or Enter opens it), open by itself
where category or value account is missing and on the page of a property just made; what is missing or proposed
(properties.setup) stands above it either way. The object's settings, no figures: Name; Bereich (whose balance sheet and planning it belongs to); Kategorie (its
branch in MoneyMoney, e.g. Vermietung \ Objekt -- everything below it counts as the property's: its account, Soll/Ist, the
planning and its asset register (properties.afa) with the AfA under Steuer; empty: nothing linked -- a row "Vorschlag" names the category under a rental context that a
word of the name names, with **Übernehmen**; it never counts before. Without any, rent and property costs without a category
count as estimates for the property their purpose names, else the area's only one); Objektkonto (Wert) (the
offline account that carries its value in the balance sheet); Jahresnettomiete × (the user's multiple for its worth, above 0 up to
100; empty: no proposal -- properties.worth); Weitere Konten, Weitere Darlehen, Weitere Kategorien (more of what
belongs to it, as properties.parts); Anschrift (the property's address, on the letters for its tenants; empty: its name); "In Planung übernehmen" (on: rent, costs, interest, repayment,
remaining debt, value and distributions of the active scenario are planned for the area); Notizen -- each saved at once. Tabs below: Kalkulation,
Jahrestabelle, Soll/Ist, Ergebnis (the property's account from booked figures: properties.result), Abschreibung (N = open hints: properties.afa), Mieter (N = leases: properties.leases), Dokumente (N = documents linked).

## properties.calc — Kalkulation
Scenario menu ("(aktiv)" = the active one: it counts for planning, the AfA under Steuer and the list). Left the inputs, right the
result – computed from the inputs as they stand on screen, again after each change. Every change is saved by itself when its field
is left, so the active scenario's plan, AfA, Jahrestabelle and Soll/Ist follow; a copy ("Als neues Szenario kopieren") is changed
without touching the scenario it came from; "Änderungen zurücknehmen" (shown once something differs) puts the scenario back as it
was when the property was opened. What cannot be saved stays typed, its reason below the inputs.

### properties.calc.inputs — Eingaben
The user's assumptions: Objekt (kind, m², units, purchase price, Übergang = first month with rent, costs, AfA and interest,
horizon in years); Nebenkosten (transfer tax %, notary, land register, broker and "sonstige" raise the AfA base; "sofort abziehbar"
is an expense in the first year); Abschreibung (building share %, AfA % p.a. – or remaining useful life, then rate = 1 ÷ years);
Miete (net cold rent per month, Umlage = service charge advance per month – passes through, in neither result nor cash flow,
vacancy % – the service charges of the empty share are the owner's, in Kosten –, adjustment: index rent by CPI with factor and
threshold at the start of each year, fixed % p.a., or none); Kosten (non-recoverable costs p.a. plus any Kostenposten, each a name
and an amount p.a., counted alike; reserve p.a.; their yearly increase); Gesellschafter (share %, tax rate %) – when the property's area is a
partnership naming its partners (Konten & Regeln → Bereiche), "Gesellschafter aus" offers "dem Bereich „…“" (the default: that
list, read-only here with the tag "ich" at the user's row, for every scenario and also in the report, the plan and the workbook)
or "eigener Liste dieses Szenarios" (a copy to change for this scenario only); Ausschüttung % of a
positive result; tax refund in cash flow yes/no; Wert & Verkauf (appreciation % p.a., sale year – the calculation ends with it,
sold at its end –, sale costs %, Verkaufsfaktor = sale price as a multiple of that year's yearly net cold rent, else the value;
Vorfälligkeitsentschädigung €; Steuer beim Verkauf: privat = the gain taxed only within 10 years from the transfer, immer =
business assets); Finanzierung per loan (amount, rate, annuity / repayment loan / bullet, instalment or initial repayment, special
repayments monthly from a month (none given: from the first instalment) and single ones, "Sondertilgung höchstens p.a." = the contract's limit per calendar year – what
is above it is left out and said –, "Tilgungsfrei bis" = interest only up to that month, fixed rate until, follow-up rate and
"Anschlusstilgung" – then the instalment is set anew to (follow-up rate + follow-up repayment) × debt left; 0 %: the interest
alone, the debt stays –, maturity, start,
settlement monthly or yearly on the 1 January balance, interest deductible, linked loan account). The small line under an input
(✎; a loan's last field) = the user's note or source; it counts for nothing.

### properties.calc.kpis — Kennzahlen
Without a purchase price and without rent there is nothing to calculate: "Noch nichts zu rechnen: Kaufpreis und Miete eintragen."
stands instead of figures, chart and table. Whole €. Gesamtinvestition = purchase price + all closing costs. Eigenkapital inkl. NK = purchase price − loans + closing costs.
Fremdkapital (LTV) = sum of loans (LTV = loans ÷ purchase price). Kaufpreisfaktor = purchase price ÷ (net cold rent × 12 at the
start, no vacancy). Bruttomietrendite = yearly net cold rent ÷ purchase price. Nettomietrendite = (yearly net cold rent −
non-recoverable costs and cost items − reserve) ÷ Gesamtinvestition. Cashflow Jahr 1 = cash flow of the first full calendar year.
Cash-on-Cash = cash flow before tax of that year without special repayments (rent + costs + reserve + interest + regular
repayment) ÷ Eigenkapital inkl. NK. DSCR Jahr 1 = (rent + costs + reserve) ÷ (interest + regular repayment) of that year.
Break-even-Vermietung = the share of the rent that has to come in for a cash flow before tax of 0 in that year: (costs + reserve +
interest + regular repayment + service charges) ÷ (net cold rent + service charges) – above 100 % not even full letting carries it.
AfA p.a. "X € (r % auf B)" = rate × base, base = building share × (purchase price + closing costs that raise it); "bis MM/JJJJ"
when it ends within the horizon (the base written off: the years' AfA add up to it to the cent, none after). Kapitaldienst/Monat =
monthly instalments of all loans at the start (annuity; else interest plus monthly repayment). Preis/m², Miete/m² (net cold rent
per month) only with an area. Banners: warnings – a loan due with debt left, fixed rate ending without follow-up rate, special
repayments above a loan's yearly limit (the years and the sum left out), a sale within a fixed rate without an early repayment charge,
the AfA ending, cumulative cash flow below zero (its lowest point). "Mietanpassungen": index increases (year: +% → new net cold
rent per month), the first six.

### properties.calc.returns — Rendite und Verkauf
Month by month from the transfer to the sale (sale year, else the horizon's end, both at the end of December). IRR vor Steuern =
yearly return ((1 + monthly rate)^12 − 1) of: equity incl. closing costs at the start, each month's cash flow before tax (rent +
costs + reserve + interest + repayments, specials included), the proceeds in the last month. IRR nach Steuern = the same plus each
year's partners' tax at its end (a loss: a refund) and less the tax on the sale. IRR ohne Darlehen = the property alone: purchase
price + closing costs in, rent + costs + reserve each month, sale price − sale costs at the end; above it the IRR before tax means
the loans lever the return. Vervielfachung = all that flows back ÷ all your own money that goes in (every month below zero).
"Erlös Verkauf <year>" (or "Erlös Ende <year>" at the horizon) = sale price − sale costs − early repayment charge − remaining debt,
before tax; tooltip: its parts. "Steuer auf den Verkauf" = gain × the partners' weighted tax rate; gain = sale price − sale costs −
early repayment charge − (purchase price + closing costs that raise the AfA base − AfA so far); privately only within 10 years (held
to the end of the sale year up to 120 months) and never below 0 – else "keine (nach 10 Jahren)"; "immer": a loss lowers the tax.
"–" where there is no own money (loans pay all) or no rate makes the payments 0.

### properties.calc.chart — Grafik
Per calendar year of the horizon: bar = that year's cash flow (left axis; green positive, red negative); solid line = remaining
debt at year end (right axis); dashed line = object value at year end (right axis: purchase price grown by the appreciation).
Axis labels shortened (T = thousand). The first year may be partial.

### properties.calc.years — Erste Jahre
The first 12 calendar years (to the sale year at most), whole €. Miete = net cold rent after vacancy. Kosten = non-recoverable
costs (with cost items and the empty share's service charges) + reserve. Zinsen = all
loans. Tilgung = regular + special. AfA = depreciation. Ergebnis = taxable result: rent + non-recoverable costs (not the reserve)
+ deductible interest + AfA (+ immediately deductible costs in the first year). Ausschüttung = distribution paid out
(Ergebnis > 0: −Ergebnis × distribution %), or in a loss year the partners' tax refund (if chosen). Cashflow = Miete + Kosten +
Zinsen + Tilgung + Ausschüttung (AfA and Ergebnis are no payments: they only decide the Ausschüttung). Vermögensaufbau = cash flow
minus repayments (repaid debt counts as wealth, so it adds). EK-Rendite = Vermögensaufbau ÷ (equity incl. closing costs +
Vermögensaufbau of earlier years). Restschuld = debt left at year end. Where the card is too narrow for twelve columns, a year takes
two lines (six figures each; at the iPhone three of four), its headings above in the same places – nothing to scroll sideways.

## properties.compare — Vergleich
Tab Vergleich: every scenario of the property, computed by the same engine as Kalkulation when the tab opens – the one chosen with
its inputs as they stand on screen (tag "ungespeichert" only where they cannot be saved as typed), the others as saved.

### properties.compare.scenarios — Szenarien
One column per scenario, in the menu's order (tinted: the one chosen; "aktiv": the active one). Annahmen: Kaufpreis; Gesamtinvestition
and Eigenkapital inkl. NK as under Kennzahlen; Darlehen = sum of the loans; Zins Ø = the loans' starting interest weighted by amount;
Nettokaltmiete / Monat at the start; Leerstand; Wertentwicklung p.a.; Verkauf bzw. Ende = the sale year, or the horizon's last year
"(bewertet)" when the property is only valued there; dotted: the note or source written beside that input. Ergebnis: Bruttomietrendite to Break-even-Vermietung as under Kennzahlen;
Cashflow kumuliert (Ende) = the yearly Cashflow summed to the last year (the proceeds not in it); Restschuld (Ende) and LTV (Ende) =
debt left and debt ÷ value at the last year's end; the IRRs and Vervielfachung as under Rendite und Verkauf; Erlös nach Steuern =
the proceeds less the tax on the sale. "–": no value, or the scenario cannot be computed (its error below the table).

### properties.compare.sensitivity — Sensitivität
For the scenario chosen: one assumption moves, all others stay; each cell = the figure picked above (IRR nach Steuern, IRR vor
Steuern, Vervielfachung, or Cashflow vor Steuern, Summe = rent + costs + reserve + interest + repayments over the horizon – no
tax, no distribution, no proceeds) with the step above it.
Highlighted: the scenario's own value; green better, red worse than it. Rows: Anschlusszins – every loan whose fixed rate ends within
the horizon, its follow-up rate (else its rate) −1 to +3 points (the rate itself when only one loan; never below 0); Leerstand 0, 5,
10, 20 % and the given value; Mietsteigerung p.a. – the index's yearly rise or the fixed increase −2 to +2 points (not without
indexation); Verkaufsfaktor ±2 and ±4 (at least 0.5) when one is given, else Wertentwicklung p.a. −2 to +2 points; Kaufpreis −10 %
to +10 % – the loans stay, the equity and the closing costs change, with appreciation the value moves with it. "–": that step
gives no figure (no own money, or the inputs do not allow it).

## properties.years — Jahrestabelle
All years of the active scenario as saved, € with cents, coloured by sign only (so Restschuld shows green). Columns as in Erste
Jahre, plus: Umlage (service charge advances, pass through); Kosten = non-recoverable costs only, Rücklage on its own; Tilgung and
Sondertilgung apart; Steuer = Σ partners −share × Ergebnis × tax rate (negative = to pay, positive = refund); Ergebnis n. St. =
Ergebnis + Steuer; Cashflow v. St. = Cashflow − Ausschüttung (the money's way before the partners' tax); Cashflow kum. = summed
from the first year; Objektwert; EK im Objekt = Objektwert − Restschuld; LTV = Restschuld ÷ Objektwert at year end (the two
as shown, to the cent); DSCR (as in Kennzahlen, "–" without debt service);
NKM/Monat = net cold rent per month that year after index increases, before vacancy. Then
per loan "<name> Zins", "<name> Tilgung" (incl. special), "<name> Saldo" = its balance at year end (negative, as a debt).

## properties.account — Rechnung
The property's account by calendar year (tab Rechnung), whole €, money out and debt below zero. Each column says what it is: Ist
= booked; bis heute = the running year as booked (its AfA for the whole year); mit Plan = booked to date + the active
calculation's months after this one (not in December; the AfA not again); Plan (tinted) = the active calculation. After a booked
sale no plan. Wider than the page: opens at the running year. "–" = nothing, "unbekannt" = not known (never estimated; notes below
the table say why and where to set it). Tag "netto": rent and costs without VAT (Ergebnis below). Excel: this table to the cent and Soll/Ist.
Notes below: no active calculation; tax rate unknown; costs not yet decided under Nebenkosten; a planned loan without its
account; withdrawals of the partners booked to no investment while the area has several; amounts of the area assigned to no
property under Steuer (tax advice, VAT); the result booked in another area; two properties of one name under Steuer; accounts in
another currency; the cash flow's first month (what was paid before it counts in the result only); sold since.

### properties.account.result — Ergebnis (Steuer)
The property's object under Steuer, to the cent, by the year a payment counts in for tax.
- Mieteinnahmen: income below its category (service charges included; a deposit is none). Plan: net rent + service charge advances.
- Kosten: expenses deductible in the year (purchase, building work written off, repayment and the association's reserve are not in
  it; spent from that reserve is). Plan: non-recoverable + advances (they pass through) + purchase costs deductible at once.
- davon umlagefähig: the categories decided as passed on to the tenants under Nebenkosten ("unbekannt" while one of that year is
  open), of Hausgeld what its statement passes on; Plan: the advances. davon sofort abziehbare Kaufkosten, davon verteilte
  Erhaltung (§ 82b: the year's part).
- Umsatzsteuer (only if any): paid to or refunded by the tax office for the property (below its category or added to it). With VAT
  set up for the area Miete and Kosten are net, as the calculation; the VAT they contained stands in this row, the result is the
  same. Payments booked for the whole area only are not in it (a note says how much came in); VAT not set up: gross, with a note.
- Zinsen, each loan below (its name in the calculation, else its account; "nach Kategorie gebucht"); Abschreibung: the tab's.
- Ergebnis = sum of these. Steuer = −Ergebnis × share × tax rate, all partners, each below (rates of the active calculation, else
  of the area's partners); a loss saves tax (+). Computed, not the tax office's bill. Ergebnis nach Steuern = both.
- A booked year with other partners, shares or tax rates than today (Bereiche: "Anteile geändert"): each one's part of that year's
  result as under Steuer × that rate; a former partner has a row too. The plan, the months still planned and a calculation with
  its own list of partners go by that list for every year.

### properties.account.cash — Cashflow
By the year it was paid, rows of the area's cash flow (tab Ergebnis has the same payments). Miete weniger Kosten (VAT included),
Rücklage (own reserve category and the part of the Hausgeld that went into the reserve), Zinsen, Tilgung (without what paid a loan
off on the sale); Cashflow vor Ausschüttung = their sum; Ausschüttungen: withdrawals of the partners -- booked below the
property's category, or all of the partnership's if this is its only investment; Cashflow = after them. Plan: the calculation's
(its tax refund option not in it).

### properties.account.money — Kauf, Verkauf, Darlehen
Rows only where there is something: Kauf mit Nebenkosten (improvements included), Verkauf abzüglich Kosten, Darlehen ausgezahlt,
Darlehen abgelöst (from the month of the sale). Eigenes Geld = Cashflow vor Ausschüttung + these: − put in, + got back; the same as
under Ergebnis. Einlagen der Gesellschafter: what the partners paid in (for information, not in the sum).

### properties.account.wealth — Vermögen
Wert (its account) and Restschuld (−) at the year's end, the running year today, as in the balance sheet; Eigenkapital = both.
Vermögensaufbau = Cashflow + Tilgung (no change in value). Rendite auf das Eigenkapital = Vermögensaufbau ÷ your own money in it at
the start of the year (cost so far − debt then + cash flow kept so far, in the year of purchase what it took beyond the loans) -- as
the calculation reckons it; "unbekannt" without the purchase in the data.

### properties.account.compare — Soll/Ist
The same rows for each year with a scenario year and bookings: Soll = active calculation, Ist (the running year: mit Plan, booked
+ the plan of the months left; in December bis heute), Δ = Ist − Soll; green = better than planned, red = worse, plain where more is
neither (repayment, reserve, distributions, purchase, AfA). Rendite: Δ in percentage points. Opens at the latest year.

## properties.leases — Mieter
The property's leases (tab Mieter, N = leases): one card each -- tenant, its units, tags "beendet" (its end has passed) and "mit
USt" (the landlord opted for VAT, § 9 UStG). "Mietvertrag hinzufügen" makes one at once (this month, one rent stage of 0 €) and
opens its editor; "Bearbeiten" opens and closes it; "Löschen" asks first and removes it from Kontor (nothing changes in
MoneyMoney). A lease that cannot be read shows which field is wrong instead of its figures.

### properties.leases.unclaimed — Miete ohne Mietvertrag
Only while there is any and the property has a lease that can be read: incoming payments since January of last year on the accounts
of the property's area, booked in a rent category below the property's own (rent, parking, service charge advances or back
rent, as Steuer → Anlage V reads the category: your line there, else its words; no deposit, VAT, grant or purchase), whose payer
belongs to no lease of the area. One line per payer (IBAN, else name), the latest first: how many payments, the day and the
amount of the last one. "Gehört zu …": a lease of the property -- the payer (IBAN, else name) is added to it and its Soll/Ist
worked out anew -- or "Neuer Mietvertrag": one begun with the payer, from the month of their first payment, without a rent yet.
Nothing changes in MoneyMoney.

### properties.leases.rent — Miete und Jahr
Miete netto = the stage in force this month: net rent + service charge advance + heating + other (each named beside it), VAT on
all of it where the lease carries VAT (rate of the lease, rounded half up to the cent), "seit" = the month that stage began; Miete
brutto = net + VAT (only with VAT). Soll <year> = the gross rent of each month of this calendar year up to this month (the months
of the lease only); bezahlt = what of it came in; offen = Soll − bezahlt. Guthaben (only when there is): paid in more than was due
since January of last year. Payments: incoming transactions on the accounts of the property's area from a payer of the lease (its
IBAN, or its name in the transaction's name, at least 3 letters); each to the month its purpose names ("Miete 03/2026"), else to
the oldest month not paid in full; one naming a month still to come ("Miete Januar" paid on 28 December; without its year only
within three weeks of that month) is kept for it as Guthaben until it begins, never for an older open one; leases of the area sharing a payer are reckoned together (each payment counted once; where the payer has
several, first the one whose rooms the text names or whose open rent it pays to the cent, a month begun before one to come). A text that names the same month every
time ("Miete ab 06/2024") names none. No rent: a payment naming only months before January of last year or paid for the month
before it; one called Kaution, or a balance of service charges (Nachzahlung, Abrechnung); one that went back (a returned debit:
an amount to the payer within 70 days whose text calls it Rücklastschrift, Retoure, Rückgabe or the like, the same or up to 15 € of
fees more). Months before the bookings of the accounts the rent goes to begin are unknown and in no sum.

### properties.leases.months — Monate
Each month since January of last year (newest first): Fällig = the day it was due (the n-th working day -- Monday to Friday
without nationwide holidays -- or the n-th day; of the month itself when paid in advance, else of the next); Soll, Bezahlt, Offen
as above; a red row = late (still open after its day). The month of today counts once it has begun. "unbekannt" = the bookings
known of the accounts this rent goes to do not reach back to it, and nothing seen paid it: neither paid nor late. So too the
first month or months when the first payment known already pays a later month: what paid them came before the bookings begin.

### properties.leases.hints — Hinweise
Rückstand: the months late (three or more in a row as from–to) and what is open in all of them; where a reminder is due or runs (properties.leases.reminder) the
line says instead which rent is missing since when (the day after it had to be paid), how much, and what the next letter is
called. While rent is late, the payments the bank took back ("zurückgebucht"). Index clause: the consumer price index (Statistisches Bundesamt) of
the newest month Kontor knows (while a lease that runs has an index clause, Kontor fetches newer months from the Bundesbank by
itself, at most once a day, and works the hint out anew when one comes; once a stage is entered by index, nothing until a newer
month is known; the net rent agreed anew after the base: "neu festgesetzt" -- the base month to move there, nothing reckoned until
then) against its base -- the month of the last rent stage entered by index, else the lease's base month
(its base value where no index is known for it): change in % (rounded to 0.01) and, when the threshold (in % or in index points)
is reached, the new net rent = net rent × (100 + change × pass-on %) / 100, rounded half up, the change against today's net rent
and the earliest month it can count (not before the minimum months after the last stage; from the second month after notice, the
next, or the month after the index month for "automatisch"); not reached: the change only. A fall past the threshold is shown
too (the tenant may claim it). Staffel: a step not yet entered that begins within two months or has begun. Fester Satz: the next
raise = last net rent × (100 + %) / 100, every n months after the last stage, within two months or begun. "Eintragen" enters it as
a new rent stage (service charges as before) -- nothing changes before the click. A stage by index the tenant is still to be told of:
properties.leases.index-letter.

### properties.leases.reminder — Zahlungserinnerung und Mahnung
Rent in arrears and the letter about it, only while a rent is late. The months, Soll, Gezahlt and Offen are those of
properties.leases.months (part payments and payments ahead reckoned there). States: "due" -- the letter can be made; "waiting" --
the last letter's day to pay by has not passed yet (plus three working days for a transfer under way); "early" -- late by the
calendar, but a transfer ordered in time might not show yet (three working days after the day it had to be paid by; that day: the
n-th working day, counted without Saturdays and without a day that is a holiday in any state, 24 and 31 December); "blocked" -- no payer on
the lease, no account, an account not fetched from the bank, the letterhead's account none of the area's. Months whose bookings are not known
("unbekannt") are never asked for. "Bankabruf": when the bank was last asked about the accounts the rent comes into (one the tenant left
over two months ago, a month's rent paid into another since, counts no more); older than the last working day: no letter until fetched anew; beside it other accounts a
payment might be unseen on. Under "Offen" (Übersicht): "<Mieter>: Miete <Monat> fehlt seit <Tag> – Zahlungserinnerung" (or "– Mahnung", "fehlt zum
Teil", "n Mieten fehlen seit …"); "vor der … Konten abrufen": asked too long ago; "<Mieter>: Mahnung vom …" (grey): waiting; more
than three tenants: one line; "n Mietverträge mit Rückstand": late, not yet surely missing.
Stages: Zahlungserinnerung, then Mahnung, 2. Mahnung ... -- one more than the highest letter that named one of the chosen months; a
month never reminded of begins with the Zahlungserinnerung. "... vom ..., zu zahlen bis ..." = the last one, "ansehen" opens
it; "Schon erinnert" notes the stage without a letter; "Nicht verschickt" / "Vermerk zurücknehmen" takes it back (its file stays).
Looked at: rents since January of last year, older ones once a letter named them (of this lease, or one with the same payer).
The line on § 543 Abs. 2 Nr. 3 BGB: a) two rents in a row open with more than one month's rent, b) over more than two due dates at
least two months' rent -- for the user only, never in the letter. The form of the letter: properties.leases.reminder-form. Paid:
the whole block is gone by itself; paid with the interest and costs asked for: those are no rent.

### properties.leases.reminder-form — Formular für Zahlungserinnerung und Mahnung
Opened by "Zahlungserinnerung …" or "Mahnung …" on the lease: the months in the letter (all chosen), Zahlen bis (14 days after
today, 10 for a Mahnung, moved to a working day; 3 to 90 days allowed), Verzugszinsen (none unless chosen; simple interest on what
is open, from the day after each rent had to be paid to today, days / 365 or 366, base rate of each half-year -- § 247 BGB -- plus
5 or 9 points, each half-year rounded to the cent; 9 only where no consumer is involved, never for a home), Basiszinssatz ab ... (only
with interest chosen and only for a half-year whose rate Kontor does not hold yet: entered by the user as the Bundesbank announced it,
kept with the letter and filled in for the next one; empty: no interest from that day on), Porto, Papier (what it
really cost, at most 25 €), 40 € Pauschale (§ 288 Abs. 5 BGB; not for a home, not beside costs). Payments that might belong to it
are listed first, the letter only after the checkmark: the tenant's own not booked yet, on another account, or counted for a later
or older month, the deposit or a statement; "vom gemeinsamen Zahler, für einen anderen Vertrag gezählt": one payer of several leases;
"vom Zahler eines anderen Vertrags": its amount is this rent and not that one, or that lease had no month open for it; others with the
amount of a month or several, the tenant's name, or a text that speaks of rent -- not a sender who paid beside the tenant before.
The letter names recipient, property and units, a table of the months (due, rent, paid, open), the sum, interest and costs as
chosen, the day to pay by, the bank account and the purpose, "falls Sie bereits gezahlt haben", and that the day to pay by defers
nothing. "Vorschau" keeps nothing; "Erstellen" (held) writes it into the receipt folder and links it to the property. Kontor sends
nothing.

### properties.leases.invoice — Dauerrechnung
The lease's standing invoice (§ 14 UStG): the last one made (number, from which month, made on, "ansehen" opens its PDF) and how
many before it; "Neue … fällig" when the rent of a month from the last one's on differs from what it names (a new rent stage:
index, step, agreement, service charges -- with the stage's reason -- within three months ahead; or an amount or the tax of the
stage it names changed since: "geänderte Beträge", from this month or the last one's own, whichever is later); "Noch keine"
while none was made. The button opens: Gilt ab (month; default the due one), Grund der Änderung (on the letter beside the number and date of
the one it replaces; empty: the stage's reason), "Vorschau" (the PDF marked as a preview, no number, nothing kept), "Erstellen"
(held: the next number of the area's series PREFIX-YEAR-NN, never given twice -- also not one the register lost: the files under
Rechnungen in the receipt folder and the documents count; the PDF written into the receipt folder, in a folder per area and
year, never over a file; kept in Kontor's register and linked under Dokumente -- a link that fails is said, the invoice stands).
Needs the tenant and their address on the lease (at most six lines). A lease with VAT: the PDF is an e-invoice as well (ZUGFeRD,
EN 16931: the same figures as XML inside the file; an invoice to a business must be one for services from 2027 where the company's
turnover of the year before was above €800,000, else from 2028; the file itself has to be sent, not a printout); a yellow note
names what is missing for it -- then only the PDF is made (postcode and town not readable in the tenant's address, a wrong
postcode, VAT ID or IBAN of the letterhead, no VAT rate); the last one made says "E-Rechnung" where it was one. The amounts: the rent stage
of that month -- net rent, service charge and heating advances, other; with VAT: subtotal, VAT at the lease's rate, gross;
exempt: the total and § 4 Nr. 12a UStG. The company's details are the area's letterhead as it is that day
(accounts.areas.letterhead); missing ones are named with a link there.

### properties.leases.index-letter — Mieterhöhung nach Index
The letter to the tenant on the rent stage last entered by index (reason "index", with its index month and value): shown
while the lease has such a stage. "… mitgeteilt am" with "ansehen": the letter made for that stage (then nothing more to make).
"… noch mitteilen – muss bis … zugehen": none made or noted yet and the stage's month begun at most two months ago; the day is
the last one before the month the notice needs (§ 557b Abs. 3 BGB: the month before the one before the stage's month --
"notice_second"; "notice_next": the month before; automatic: none). A home: always "notice_second" and a year unchanged, whatever
the lease says. Past that day: "Zugang … verpasst" with the first month a letter made today can change the rent from -- the stage
is to be moved under Bearbeiten, no letter until then. "Schon mitgeteilt" notes it as told without a letter (no file, the hint
goes; "als mitgeteilt vermerkt am"). What keeps the letter from being made (threshold, more than allowed, a year, the base moved,
the letterhead, the tenant's address) is said before the click, in place of the buttons.
The letter: index of the base (the month of the stage by index before it, else the lease's base month; its value as the index
holds it, else the stored base value) and of the stage's index month, the change in points and % (two decimals), the threshold
reached, the calculation to the cent -- net rent before × new ÷ base (pass-on not 100 %: × (base + (new − base) × pass-on) ÷ base),
rounded half up only at the end --, a lower net rent than allowed is named as a part claimed; then net rent
before, the raise or reduction, the new net rent, the unchanged advances, with VAT the subtotal, VAT and gross, else the monthly
total; from when it is owed (housing: § 557b Abs. 3 BGB; commercial: the lease; automatic: the clause, and the difference per
month for months already begun); "Dauerrechnung folgt" when the rent has VAT or an invoice was made. Made only when the stage
holds: the index reaches the threshold, the net rent is no higher than the index allows, the rent before held at least the
minimum months, the net rent was not agreed anew after the base (else the base month is to be moved to that month), and a letter
made today still reaches the tenant in time. "zuletzt veröffentlicht" only where no newer month of the index is known. "Vorschau" marks the PDF as a preview, nothing kept;
"Erstellen" (held) writes it where the invoice goes (never over a file), keeps it in the register, links it to the property;
the hint under Offen goes.

### properties.leases.editor — Mietvertrag bearbeiten
Every field, saved with each change; what cannot be saved stays as typed with the reason below. Mieter, Anschrift, Vertrag (as
invoices will name them); Beginn, Ende (empty: open-ended); Umsatzsteuer (exempt, § 4 Nr. 12 UStG, or with VAT and its rate --
not for homes only); Fällig am (day 1–28, Werktag, im Voraus); Kaution; Einheiten (name, kind, m²); Miete je Stufe (from a month:
net rent, service charge advance, heating, other, reason, note -- the first no later than the start, no two in one month;
Vereinbart, from the second stage on: only for a change that reaches back, the month it was agreed in -- the VAT on the difference of
the months before counts there, tax.vatrent; empty: each month as the stage says); Zahler (IBAN, name -- a payment whose IBAN a lease
names is that lease's, whatever the name); Mietanpassung: none, Index (base month, base value, threshold % or points, pass-on %, months at least, effective),
Staffel (month and net rent per step) or fester Satz (% every n months).

## properties.charges — Nebenkosten
The service charge statement (Betriebskostenabrechnung) of the property for one period and each of its leases (tab Nebenkosten;
the number = statements due). Abrechnungszeitraum: twelve months from the month set (beginnt im; January = calendar year), the
newest first, as far back as the leases go. Costs come from the bookings of the property's categories in its area within the
period (booking date: what was paid then -- the cash principle) and from costs entered on the tab (owners' statement, meter
reading service). Nothing is written to MoneyMoney; settings, values and costs entered are saved with the property. The
statement follows § 556 BGB and the BetrKV; the calculation is in service_charges.py.

### properties.charges.hints — Hinweise
Warn: categories only proposed (the letter waits until each is confirmed), values a key needs missing for a lease (where the
tenants' sum is the total -- persons without the building's, consumption without a total -- for every lease: "Werte anderer
Mieter"), a unit without its m² on the lease, advances paid unknown (no payer on the lease: type the amount), a lease with VAT
in an area without VAT return, a key whose total is 0 or smaller than the tenants' sum (also direct amounts above the cost: no
statement until put right), heating split by area (HeizkostenV asks for consumption), a fixed share outside 30–50 %,
statements due by the deadline or past it (end of the 12th month after the period, § 556 Abs. 3 BGB: for homes no claim after
it, a refund still owed). Info: area or units taken from the leases (empty units without a lease missing), persons only of the
tenants, management or upkeep (business tenants only), the period still running (provisional), less paid than due.

### properties.charges.basis — Grundlagen
Gesamtfläche (m²) and Einheiten of the whole building, empty ones included -- the share of empty space stays with the owner;
empty: the sum of the leases' units (named units counted once). Persons per lease and Personen im Haus only where a key by
persons is used (average over the period; empty: the tenants' sum).

### properties.charges.costs — Kosten
One row per category with costs in the period (name, bookings, gross amount) and per cost entered (name, amount, VAT 0/7/19 %).
Umlage: the kind of § 2 BetrKV (1–17), Verwaltung or Instandhaltung (only for business leases), or not passed on. Kontor
proposes the kind from the category's name ("Vorschlag"; nothing counts until confirmed). Schlüssel: area (default), units,
persons, consumption (with a fixed share by area -- heating 30–50 % -- and its unit; values per lease and the total below the
row; empty total: the tenants' sum) or direct (an amount per lease, e.g. from the heating cost statement -- for a refund what goes back to the tenant; the rest stays
with the owner). § 35a: household service or tradesmen with the labour share in % -- named to tenants of homes.
Below: what is passed on (gross) and what the owner bears (empty space, business-only kinds for homes, rounding). The bookings
of the categories passed on can each be left out (switch).

### properties.charges.lease — Abrechnung je Mieter
Per lease with time in the period: its months and days (area, units and persons count by days; consumption and direct in
full), each cost with the total (net for a lease with VAT: the input tax is deducted, gross otherwise), the split (key, the
tenant's measure / the total, days) and the share. Status: made (number, date, link), done (made outside Kontor), due by /
deadline passed, no advances.

### properties.charges.result — Ergebnis
Costs (with VAT: net, VAT at the lease's rate, gross), the advances paid -- Soll (the rent stages' service charge and heating
advances in the period) and paid (the tenant's payments from the payers on the lease, a part payment counting first as advance);
a typed amount replaces it; with VAT the VAT in them as the standing invoice named it, deducted apart in the letter --, the
balance: Nachzahlung (owed) or Guthaben (refund); unknown while the advances paid are. Shares to the cent by largest remainder:
the tenants together never bear more than the cost.

### properties.charges.advance — Neue Vorauszahlung
After the period: the costs / 12, rounded up to whole euros (§ 560 Abs. 4 BGB, no margin), split into service charges and heating
as the lease has them, from the month after this one. "Eintragen" adds it as a rent stage (reason: service charges) to the
lease; the statement then names it.

### properties.charges.letter — Abrechnung als Brief
Vorschau (PDF, marked, no number, nothing kept), Abrechnung erstellen (held): the next number of the area's series, the PDF in
the receipt folder under Export/Dokumente, kept in Kontor's register and linked under Dokumente; the lease no longer counts as
due. Only after the period, every category confirmed, every value entered, the advances paid known and the area's letterhead
complete (else the reason below). Erledigt: for a statement made elsewhere. A lease with VAT: the PDF is an e-invoice as well
(ZUGFeRD): the costs in full with their VAT, the advances deducted; what is missing for it stands below, as with the invoice.

## properties.documents — Dokumente
Single files on the Mac linked to this investment (a property's tab Dokumente, the card Dokumente on the page of another
investment you made): contract, appraisal …, all optional; no folders. Each row: title, kind as a tag, path, date linked; the
tag "nicht gefunden" where Kontor finds the file nowhere. The files stay where they are; no figures. Shown, the card looks for
each file: one moved or renamed (also in iCloud Drive from the iPhone) is found again – by its file ID as a Finder alias is,
else at its path (saved anew there by an app), else by Spotlight in the home folder with the same content or the same name and
creation date – and
its new path shown and kept; nothing runs for it in between. "Ansehen" (only for the kinds Kontor hands out): the file in a page
of its own – PDF and pictures shown, Office files, text, mail, ZIP saved; a file found nowhere, hidden, outside the home folder
and drives or in the Library but its cloud folders is not handed out (it says so). At the Mac also "Öffnen" (in its app) and
"Finder". Linked at the Mac by choosing the file; from an added iPhone (one that may change, with Face ID) "Datei wählen …" takes a file it has (iCloud Drive): it sends only its name, size and SHA-256, and Kontor links the same file on the Mac – none found (only on the iPhone, not yet arrived on the Mac): it says so. ✕ removes the link, the file stays.

### properties.documents.missing — Rechnung fehlt
Only for a property whose area files VAT returns and keeps invoices in Kontor: "Zu N Ausgaben liegt keine Rechnung in Kontor –
X € Vorsteuer" = the payments of this year and the last in the property's category or below it that count as input tax (Kz 66) and
have no invoice (tax.vatnotes says which count as having one), and the input tax in them. "Anzeigen": those payments. No figure
changes by it.

