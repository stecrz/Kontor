# properties — Investitionen
The page Investitionen: every investment (each property, each participation) with its account -- what was paid for it, what it
cost and brought, its worth and debt, the result -- and, per property, calculations. The accounts hold booked figures (taken
from the cash flow's rows and the balance sheet), the calculations the user's assumptions.
Calculations of real-estate objects: per object any number of scenarios (one active) built only from the user's inputs – a
projection, not figures from MoneyMoney – and, against MoneyMoney, a plan-vs-actual comparison. Rows are calendar years from the
month of transfer (the first may be partial: "(n Mon.)"). Simplified: tax per partner = share × result × tax rate (no
progression, no loss offset), depreciation linear. Amounts are signed from the object's view: income positive, costs and payments
negative; remaining debt and value positive. Alpha: still being finished.

## properties.investments — Alle Investitionen
One row per investment, whole €: every property set up below and every account with the position Beteiligungen that holds a
value or was ever paid for (Art: Immobilie or Beteiligung; Bereich: the area whose cash flow its payments are from). The name
opens its account (a property's tab Ergebnis). Eingezahlt = the user's own money that went in: all of the investment's payments
netted per month, the months below zero (shown negative; "unbekannt" when the purchase is not in the data). Zurück = the months above zero (income, withdrawals, a sale -- after
costs, interest and repayment). Wert = the balance of its account now; Restschuld = the debt of its loans now (negative);
Eigenkapital = Wert − Restschuld. Ergebnis = Eigenkapital + Zurück − Eingezahlt (green above zero). Vervielfachung = (Zurück +
Eigenkapital) ÷ Eingezahlt, e.g. "1,06×". Rendite p. a. = the money-weighted yearly return (internal rate of return) of the
monthly payments with the Eigenkapital as the last one; "–" under a full year or without money both in and back. "unbekannt" =
the data do not say it (see properties.result); "–" = nothing. Summe: the columns' sums, "unbekannt" where a part is unknown.

## properties.result — Ergebnis einer Investition
The account of one investment by calendar year (first column Gesamt = all years; years from its first payment on), whole €, money
out negative. Every payment row is taken from the rows of the area's cash flow, so it agrees with it to the cent:
- Kaufpreis und Einlagen: paid for it -- transfers into its account, a purchase category whose target it is, contributions to a
  company of the user's own; plus what a loan paid to the seller directly ("direkt, nicht über dein Konto": booked on the loan
  and the asset account, no money of the user moved -- it also stands under Darlehen ausgezahlt, so both cancel out).
- Kaufnebenkosten: categories named as purchase costs (notary, land transfer tax …) below its branch or into its account.
- Darlehen ausgezahlt: drawdowns of its loans (only shown if any). Verkauf und Entnahmen: money back out of its account.
- Erträge: rent of the property / distributions and other income in categories below its branch. Laufende Kosten: expenses
  there. Zinsen, Tilgung: of its loans (the loan accounts linked at the property, or categories below its branch).
- A row with several sources lists them indented (the cash flow row or the category).
- Eigenes Geld: the sum of all payment rows -- the user's own money in (−) or back (+).
- Wert, Restschuld (negative), Eigenkapital = Wert − Restschuld: from the balance sheet, per year at the year's end (the current
  year: now). A loan without an account (only categories): what was taken up less what was repaid, if the drawdown is booked.
- Ergebnis: Gesamt = Eigenkapital + Eigenes Geld (= change in value − purchase costs + income − costs − interest); per year =
  change of the Eigenkapital in the year + that year's Eigenes Geld (the years add up to Gesamt).
- Vervielfachung and Rendite p. a.: as in properties.investments.
Notes below when something is "unbekannt" (never estimated): the purchase is not in the data -- no payment for it, or its
account already held a value before the month of the first payment (bought earlier, topped up later): no Ergebnis,
Vervielfachung, Rendite --, no account that shows its value, or repayments by category with the loan in no
account. "Noch nichts zu zeigen": no payment and no value yet.

## properties.belongs — Was zur Beteiligung zählt
On a participation's page: the MoneyMoney categories that count for it -- those whose target account (Konten & Regeln →
Cashflow-Positionen, Zielkonto) is its account, with all their subcategories -- or the hint that none is assigned yet; link to
that table. A company of the user's own needs none (its contributions and withdrawals are transfers between the areas).

## properties.list — Objekte
One card per object. Top line: its area, tag "in Planung" = its active scenario feeds the area's planning. Bold: the name. From
the active scenario: "Kaufpreis X € · Faktor F · Bruttorendite Y %" (Faktor = purchase price ÷ yearly net cold rent at the start;
Bruttorendite = yearly net cold rent ÷ purchase price) – or "keine Kalkulation"; "Cashflow <year>: X € · EK-Rendite Y % · IRR Z %"
= the first full calendar year (else the first year): its cash flow (green/red), its equity return, and the IRR up to the sale.
"N Hinweise" = warnings of the scenario (see Kennzahlen). The card "Noch kein Objekt angelegt": no object yet.

## properties.object — Objektangaben
The object's settings, no figures: Name; Bereich (whose balance sheet and planning it belongs to); Vermietungskategorie (its
MoneyMoney category, e.g. Vermietung \ Objekt – used for Soll/Ist, the planning and the AfA under Steuer; empty: "… (automatisch)" names the category under a rental context Kontor linked by a word of the name; without any, rent and property costs without a category count as estimates for the property their purpose names, else the area's only one); Objektkonto (Wert) (the
offline account that carries its value in the balance sheet); "In Planung übernehmen" (on: rent, costs, interest, repayment,
remaining debt, value and distributions of the active scenario are planned for the area); Notizen. Tabs below: Kalkulation,
Jahrestabelle, Soll/Ist, Ergebnis (the property's account from booked figures: properties.result), Dokumente (N = documents linked).

## properties.calc — Kalkulation
Scenario menu ("(aktiv)" = the active one: it counts for planning, the AfA under Steuer and the list). Left the inputs, right the
result – computed from the inputs as they stand on screen, again after each change and before saving; Jahrestabelle and Soll/Ist
show the active scenario as saved.

### properties.calc.inputs — Eingaben
The user's assumptions: Objekt (kind, m², units, purchase price, Übergang = first month with rent, costs, AfA and interest,
horizon in years); Nebenkosten (transfer tax %, notary, land register, broker and "sonstige" raise the AfA base; "sofort abziehbar"
is an expense in the first year); Abschreibung (building share %, AfA % p.a. – or remaining useful life, then rate = 1 ÷ years);
Miete (net cold rent per month, Umlage = service charge advance per month – passes through, in neither result nor cash flow,
vacancy %, adjustment: index rent by CPI with factor and threshold at the start of each year, fixed % p.a., or none); Kosten
(non-recoverable costs p.a., reserve p.a., their yearly increase); Gesellschafter (share %, tax rate %); Ausschüttung % of a
positive result; tax refund in cash flow yes/no; Wert & Verkauf (appreciation % p.a., sale year, sale costs %); Finanzierung per
loan (amount, rate, annuity / repayment loan / bullet, instalment or initial repayment, special repayments, fixed rate until and
follow-up rate, maturity, start, settlement monthly or yearly on the 1 January balance, interest deductible, linked loan account).

### properties.calc.kpis — Kennzahlen
Without a purchase price and without rent there is nothing to calculate: "Noch nichts zu rechnen: Kaufpreis und Miete eintragen."
stands instead of figures, chart and table. Whole €. Gesamtinvestition = purchase price + all closing costs. Eigenkapital inkl. NK = purchase price − loans + closing costs.
Fremdkapital (LTV) = sum of loans (LTV = loans ÷ purchase price). Kaufpreisfaktor = purchase price ÷ (net cold rent × 12 at the
start, no vacancy). Bruttomietrendite = yearly net cold rent ÷ purchase price. Nettomietrendite = (yearly net cold rent −
non-recoverable costs − reserve) ÷ Gesamtinvestition. Cashflow Jahr 1 = cash flow of the first full calendar year. Cash-on-Cash =
Cashflow Jahr 1 ÷ Eigenkapital inkl. NK. DSCR Jahr 1 = (rent + costs + reserve) ÷ (interest + regular repayment) of that year.
AfA p.a. "X € (r % auf B)" = rate × base, base = building share × (purchase price + closing costs that raise it).
Kapitaldienst/Monat = monthly instalments of all loans at the start (annuity; else interest plus monthly repayment). "IRR bis
<year>" = yearly return on equity incl. closing costs from the yearly cash flows up to the sale year (else the horizon's end) plus
the net proceeds then (value × (1 − sale costs) − remaining debt). Preis/m², Miete/m² (net cold rent per month) only with an area.
Banners: warnings – a loan due with debt left, fixed rate ending without follow-up rate, cumulative cash flow below zero (its
lowest point). "Mietanpassungen": index increases (year: +% → new net cold rent per month), the first six.

### properties.calc.chart — Grafik
Per calendar year of the horizon: bar = that year's cash flow (left axis; green positive, red negative); solid line = remaining
debt at year end (right axis); dashed line = object value at year end (right axis: purchase price grown by the appreciation).
Axis labels shortened (T = thousand). The first year may be partial.

### properties.calc.years — Erste Jahre
The first 12 calendar years, whole €. Miete = net cold rent after vacancy. Kosten = non-recoverable costs + reserve. Zinsen = all
loans. Tilgung = regular + special. AfA = depreciation. Ergebnis = taxable result: rent + non-recoverable costs (not the reserve)
+ deductible interest + AfA (+ immediately deductible costs in the first year). Ausschüttung = distribution paid out
(Ergebnis > 0: −Ergebnis × distribution %), or in a loss year the partners' tax refund (if chosen). Cashflow = Miete + Kosten +
Zinsen + Tilgung + Ausschüttung (AfA and Ergebnis are no payments: they only decide the Ausschüttung). Vermögensaufbau = cash flow
minus repayments (repaid debt counts as wealth, so it adds). EK-Rendite = Vermögensaufbau ÷ (equity incl. closing costs +
Vermögensaufbau of earlier years). Restschuld = debt left at year end.

## properties.years — Jahrestabelle
All years of the active scenario as saved, € with cents, coloured by sign only (so Restschuld shows green). Columns as in Erste
Jahre, plus: Umlage (service charge advances, pass through); Kosten = non-recoverable costs only, Rücklage on its own; Tilgung and
Sondertilgung apart; Steuer = Σ partners −share × Ergebnis × tax rate (negative = to pay, positive = refund); Ergebnis n. St. =
Ergebnis + Steuer; Cashflow kum. = summed from the first year; Objektwert; EK im Objekt = Objektwert − Restschuld; DSCR (as in
Kennzahlen, "–" without debt service); NKM/Monat = net cold rent per month that year after index increases, before vacancy. Then
per loan "<name> Zins", "<name> Tilgung" (incl. special), "<name> Saldo" = its balance at year end (negative, as a debt).

## properties.target — Soll/Ist
Each calendar year with a scenario year and transactions: Soll = active scenario, Ist = MoneyMoney (booked), Δ = Ist − Soll,
whole €; green = better than planned (more rent, less cost or interest, less remaining debt), red = worse, plain = equal. Miete Ist = positive transactions of the rental category and below (service charge advances
included; Soll excludes them). Kosten Soll = costs + reserve; Ist = negative transactions of that category (without the purchase: categories named as its
price or purchase costs, e.g. "… › Kaufpreis", "… › Kaufnebenkosten", are an investment). Zinsen Ist = interest
and fee bookings on the linked loan accounts. Restschuld Ist = what is owed on the linked loan accounts at 31 Dec (this year: today),
above zero like Soll; empty without linked loan accounts. This year is incomplete. Accounts kept in another currency than
the euro are in none of the Ist figures (Kontor does not convert): their bookings are left out, and with a linked loan account
of that kind Restschuld Ist is "–" (unknown); the note below the table names them.

## properties.documents — Dokumente
Links to files on the Mac (contract, appraisal …): title, kind as a tag, path, date linked. The files stay where they are; no
figures.
