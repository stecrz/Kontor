# planning — Planung
Planning carries the past of the chosen area forward: on top the outlook (actual and plan in one course), the parameters, then the
same cash flow table as on the page Cashflow, with the plan months always appended and editable, and below it the settings that
drive the plan (loans, value per account, planned events). Plan months are the
months after the running one – as many as the horizon says, always up to a December –, before them the running month itself as
planned (planning.table.running). Planned figures are amounts in euros per month
of this area, computed by Kontor from the actual months and the rules; nothing is booked anywhere. Rules stand on three levels: the
area's default (one for income, one for expenses), a position (a row of the cash flow) and a category of MoneyMoney inside it – the
deepest level that sets a field counts, method and increase each on its own. A position with categories is the sum of its
categories. The plan of each area is saved apart (the area switch chooses it) and follows an
account, category, area or property that is renamed (rules, own values, loan terms, value per account); its projected balances also appear in the plan columns
of the balance sheet and the Cashflow page. "Monate / Jahre" changes the table's columns; "Inflationsbereinigt" shows plan values in
today's money. Should an area's plan settings ever not be calculable (an amount beyond every range, kept from an older version),
only its planning falls back: the figures show Kontor's standard (no rules, no events, the default rates), said in a red line at
the top of this page -- it names an entry that cannot be read -- and as the first note of the area on the overview; balance sheet
and cash flow stay as they are. The settings on the page stay the saved ones (rates, rules, loans, events with "Löschen"), to be
put right there; the user's own values per month, which the table then does not show, are listed under the red line, the largest
first, each with "Löschen". Deleting always saves; another change is refused while an entry cannot be read, and the refusal names
it; "Plan zurücksetzen" clears everything. If the area cannot be shown at all, every page shows its message instead (no advice:
no change of the planning helps there).

## planning.outlook — Vorschau
How net worth and cash (Zahlungsmittel: the accounts of the position cash) of the area develop: two panels over one time axis, each
in euros with a scale of its own. Solid line: the actual state at the end of each month; dotted: the running month, up to the dot
on the day the figures stand at (there the vertical dashed line); dashed on the lighter ground: the plan from that day on – first the expected
end of the running month, then month end by month end, up to the plan's last month. The plan's net worth and cash are the rows "Nettovermögen am Ende" and "Zahlungsmittel am Ende"
of the table below (balance sheet with "Plan": the same). "Monate": from the year the table begins with; "Jahre": the last 36 months, or as many as
the plan is long. Cash below zero is tinted red. The ring with an amount marks the lowest planned cash. Diamonds below the panels:
planned events, in every month they fall in (a monthly one: a bar from its first to its last month); an event that is not ticked
"aktiv" or lies outside the plan is not marked. Hovering a month (iPhone: a tap) shows its figures, whether they are Ist, the
running month (its expected end, below it "Ist <day>": today's actual figure) or Plan, and its events with their amounts (+ income, − expense, no sign: a reallocation); a click takes the table
to that month. A month whose state is unknown has no point ("unbekannt"). "Inflationsbereinigt": plan figures in today's money.

### planning.outlook.figures — Nettovermögen, Zahlungsmittel, tiefster Geldstand
Nettovermögen and Zahlungsmittel at the end of the plan's last month, below it that month and the change against today's actual
state. The tooltip says what the figure is made of: the actual state on its day, then what the plan adds up to its end (what is still to come of the running month, and the plan months) – Überschuss
(income and expenses by the planning rules), changes in value (from the rates the user entered under Wertentwicklung and Rendite),
investing, financing, the rest – and the result. Tiefster Geldstand: the smallest cash at the end of the running or any plan month and which month
that is (the first of several alike), red below zero; within a month cash can be lower than at its end.

## planning.params — Parameter
The plan's settings for the whole area. Under "Regel für Einnahmen und Ausgaben" (folded; the rules in effect stand beside its name)
the area's default rule for rows without a rule of their own, one for income, one for expenses –
the method (Ø 12 Monate, Ø 6 Monate = average of the last 12 or 6 closed months, of fewer when fewer are known; Vorjahresmonat =
the same month a year before; MoneyMoney-Budget = the budgets in MoneyMoney, a category without one: Ø 12 Monate; Keine = 0) and
"mit Steigerung" (the rates above) or "ohne Steigerung" (0 %). The Ausgaben rule also plans the rows of Investitionen and
Finanzierung that follow a method (their increase is 0 % unless a row sets one) -- except Kapitalerträge (interest and dividends
received, under Investitionen): the Einnahmen rule and its increase plan them, as income. "Horizont … Monate" (1–240, default 24),
"Inflation" (% p.a., default 2: the increase of expenses unless "Steigerung Ausgaben" is filled; also the rate of
"Inflationsbereinigt"), "Steigerung Einnahmen" (% p.a., default 0), "Steigerung Ausgaben" (% p.a.; empty = the inflation), "Rendite
Anlagen" (% p.a., default 0: the yearly change in value of portfolios, securities and term investments without an entry
under Wertentwicklung je Konto). An increase applies month by month: the n-th plan month gets the base × (1 + rate)^(n/12);
Vorjahresmonat: the month a year before × (1 + rate) -- a closed actual month, else that month's plan. Never the running month
(it is not complete): then the closed month a year further back × (1 + rate)², and where there is none (a month before the
first one of the data) the average of the last 12 closed months, planned as Ø 12 Monate plans it. Every rate in % p.a. lies
between −100 and 1000; a month is YYYY-MM; anything else is refused when saved.
A field left empty shows in grey what applies then. Every change is saved at once – a field left or confirmed, a choice; what
cannot be saved stays in its field, framed in red, the reason below. "Rückgängig" takes back the last change made to this area's
planning since Kontor was opened (then the one before it, …) – refused when the planning was changed elsewhere meanwhile; "Plan
zurücksetzen" deletes every plan setting of this area after a question.

### planning.params.model — Planungsmodell
The area's default rule for income and expenses with one click; the active one is highlighted, "eigenes" when the rules above match
none. Gleichmäßig: both Ø 12 Monate with increase (Kontor's default). Vorsichtig: expenses Ø 12 Monate with increase, income
Vorjahresmonat without increase. Wie Vorjahr: both Vorjahresmonat without increase. Budget: expenses by the MoneyMoney budgets (without
a budget: Ø 12 Monate) with increase, income Ø 12 Monate with increase. A model changes only the area's default: rows and categories
with a rule of their own keep it, unless the user chooses "Ersetzen" when asked.

## planning.figures — Sparquote, Reichweite, Zinslast
Three key figures of the plan beside those of the outlook, each over the next 12 plan months (named below the figure). Sparquote: Überschuss ÷
Einnahmen of those months, in % (Überschuss = Einnahmen + Ausgaben, expenses negative; interest and dividends received are not
in either – they stand under Investitionen, DRS 21); "–" without planned income. Reichweite: the
cash at the end of the running month ÷ the planned average fall of cash per month (the row "Veränderung
Zahlungsmittel" of those months) = how many months the money lasts; "–" when cash does not fall in the plan; 0 when it is
already at or below zero; "über 100 Jahre" above 1,200 months. Zinslast: planned interest on loans (the interest rows of Finanzierung, as a positive amount) ÷ Einnahmen of
those months, in %; "–" without planned income. Plan values with overrides count as they stand; "Inflationsbereinigt" does not change
them.

## planning.table — Tabelle (Plan)
The cash flow table of the area (same rows and levels as on the page Cashflow: Überschuss with Einnahmen and Ausgaben and their
positions, Investitionen, Finanzierung, Unklar, Veränderung Zahlungsmittel, Umschichtungen, Wertänderungen, Veränderung Nettovermögen;
opened at the level "Positionen", "Details" shows the categories). Columns: the actual months (the running month faded, headed as in cashflow.table), then the running
month as planned ("Dez 26", planning.table.running) and the plan months with a tinted background (headings hatched), year columns "Σ 2026" (the running year "Ist + Plan",
its running month as planned). No + signs.

Every plan cell has a tooltip saying how it came about – the same text a right click gives the assistant ("So berechnet"): your own
value and Kontor's suggestion; the base (the months averaged and their average, the month a year before, the fixed or annual amount,
the budget, a share of the position's amount); the increase factor with its rate and months; the result; and where method and
increase come from (own rule, the position, the area's default with its planning model, the rates). A year column: how many plan
months it adds up, how many of them are your own, the rule. A cell with a bar at its left edge (in the accent colour: black or white in the neutral scheme) holds a value of your own (legend
"überschrieben"); "Vorschlagswerte zeigen" shows Kontor's suggestion small below every plan value. Rows from elsewhere: a loan's rows
by the loan schedule, a property's rows by its calculation, planned events as "Ereignis: <text>". Not planned (0) unless given a rule:
Wertänderungen, Unklar, contributions and withdrawals, loans taken up, transfers into or out of accounts. The sums follow from the rows:
Veränderung Zahlungsmittel = the planned rows; "Zahlungsmittel am Ende" = the month before + that change; "Nettovermögen am Ende" = planned
cash + projected balance of every account + planned contributions into participations held here (a planned payment to another area
of the user's, or to a company not kept here, lowers the planned net worth as it does in the actual months); Wertänderungen in plan
columns = planned changes in value without a row of their own. "Inflationsbereinigt": each plan value × (1 + inflation)^(−n/12); the rows Anfang/Ende hidden. While it is on,
the tooltip explains the amounts of the month itself and adds "In heutiger Kaufkraft: <the figure shown>"; cells take no value of
your own then (switched off: a double click; ↩ takes it, leaving the field unchanged saves nothing).

### planning.table.running — Laufender Monat als Plan
The running month stands twice: headed by its day what is booked so far (actual figures only), beside it, headed by the month and
hatched, what the month is expected to come to by its end = what is booked + what is still to come. Still to come, per category (a
position without: per row) = its plan for the month − what is booked, never against the plan's direction: once as much or more is
booked, nothing; a payment against it (a refund) does not lower it. So the column follows every read from MoneyMoney by itself: a payment as planned
moves today's figure, not the month's end; more than planned moves it by the difference. The tooltip says "Plan · gebucht · noch
offen" and how the plan came about. Its plan comes from the same rules as the plan months, without an increase; the user's own value is typed into this
column (the field holds the plan, not the expected amount) and may be changed until the month is closed – then the month is
actual, and its plan no longer counts. An amount planned for several categories together (own value, fixed amount, budget of the
position) counts as a whole. A loan's rate is one payment, interest and repayment together. A planned event of this month counts as
paid as far as a category of the same side (income, expense …) holds more than its plan – from a tenth of the event's amount on; its tooltip names
the category. Payments without a category or under another one than planned count beside the plan until they are assigned. Changes in value: what
the month has brought so far, no further growth (rates count from the next month on). Balances at its end are what the plan months go on from.

### planning.table.row — Zeile mit Planregel
A position or account row of the plan. Beside its name a tag with the method in effect (Ø 12 Monate, Ø 6 Monate, Vorjahresmonat,
fester Betrag/Monat, Jahresbetrag/12, MoneyMoney-Budget, Keine; " · Budget <amount>" = the position's budget in MoneyMoney per month;
"· n Kategorien anders" = categories with a rule of their own; "· n eigene Werte" = months with a value of the user's own); a framed
tag = one of these or a rule of its own; the tag's tooltip names where method and increase come from. A click on the tag (▾) opens
the row's own rule below it, another closes it: method ("Standard" = the area's default), "Betrag" (only for
fester Betrag = per month, Jahresbetrag = per year, ÷ 12; for an expense position or a category in it always money out, whatever
sign it is typed with -- as a budget; under Investitionen and Finanzierung the sign typed counts, − = money out), increase ("Steigerung: Standard" = from the area, "ohne Steigerung" = 0 %,
"eigene Steigerung" = % p.a. beside it) – each change saved at once, an amount or percentage once typed; "n eigene Werte löschen"
deletes the row's own values. A position with categories is the sum of its
categories in every plan month: each category planned by its own rule, else the position's. A fixed or annual amount or a budget of
the position is shared by its categories that follow it, by their share of the last 12 closed months in its direction (a category
against it – refunds in an expense position – gets no part: 0); a value of your own for the position goes to its categories without
a value of their own, by their suggestion in the same direction (where every category has a value of its own, theirs count and the
position's value shows without the bar, its tooltip saying it does not count). Rows of a loan show "Darlehensplan (Zins auf Restsaldo)" (an own value: how much is paid, any sign), of events "aus geplantem Ereignis", of a property
calculation "aus der Immobilienkalkulation" (where payments of VAT are planned: its net rent and costs plus the VAT these
held on average in the last 12 closed months, growing as the payments do; the tooltip says how much): no rule of their own. A row "Nach Kategorie" (Zinsen, Tilgung) is planned no further
("Keine – die Rate läuft jetzt über das Darlehenskonto") once its rate moved into the rows of a property calculation's loan: paid
every month (its last three), then no more, and in every closed month since (one at least) that loan's own row of the kind was
booked in its place, at about that size (80–125 %); a rule of its own still counts. Expenses negative, income positive.

### planning.table.merged — Zusammengefasste Konten
Accounts combined under Konten & Regeln → Konten: their own rows as one, as in the cash flow (cashflow.table.merged) – the sum of
their rows, actual and plan, without a rule of its own. ▸ opens their rows; each keeps its rule, its own values and its tag (the
rules and values belong to the real accounts). The workbook's Fortschreibung: one row of the combination with its accounts below.

### planning.table.category — Kategorie in der Planung
A category of MoneyMoney inside a position, small and grey as everywhere (also a row under Investitionen that is a category itself) ("geschätzt" = bookings without a category, placed by Kontor). Actual months: its
bookings; plan months: its plan, editable like a position's cells. Beside the name the tag of its method (framed: a rule or
values of its own), behind it its own rule: method ("wie Position" = the position's rule), "Betrag" (fester Betrag, Jahresbetrag), increase ("Steigerung wie
Position", "ohne Steigerung", "eigene Steigerung"). Its plan: by its own history (Ø of its last 12 or 6 closed months, its month a
year before), by its budget in MoneyMoney (or a budget above it that covers only categories of this position planned by budget,
shared by their share of the last 12 months), by its own amount, or as its share of the position's amount. The position's figure is
the sum of its categories, to the cent.

## planning.loans — Darlehensplan
One row per loan account of the area that has repayment or interest rows in the cash flow (two loans of one name: a row each,
named as there; their settings, kept under the name, are shared). Every field saves itself; left empty it shows in grey what is
planned then. Columns: "Darlehen" (the loan account; "aus der Immobilienkalkulation" = planned by its property's calculation, no
fields),
"Zins % p.a." (for the whole plan; empty, grey "<rate> (Buchungsregel)" = the booking rule's rates, each month the one in force – on the year's base the one of 1 January; without a rule rate at the first plan month either, grey "wie Tabelle": the loan's rows are
planned by their method in the table instead, and a payment entered does not count, which the row says), "Modell" ("Restschuld monatlich": each month's interest on the current remaining debt;
"Jahresbasis (31.12.)": on the debt at the end of the year before (or the base the booking rule sets for that year), a twelfth of the year's interest each month, December the cent left over; rounded to the cent as the booking rule books it; without an own entry a loan uses its booking rule's
model, "… (Buchungsregel)", else "Restschuld monatlich (Standard)"), "Zahlung je Monat" (interest + repayment; empty, grey "Ø <amount>" = the average of the
last up to 12 closed months; 0 = no payment; a minus before it does not matter). A loan with nothing owed (repaid, or overpaid: its balance on the other side of what its booking
rule or its account's role says) gets neither in the plan.

Per plan month: interest = the model's base × rate ÷ 12, repayment = payment − interest (not below 0, never more than the debt
left), the debt falls by the repayment. They fill the loan's rows Zinsen and Tilgung (unless a cell is overridden) and its
balance in the balance sheet's plan columns. Loans of a property
calculation follow that calculation's terms from what the loan account owes at the end of the last actual month: the calculation's
payment each month, interest at its rate on the debt really left (an extra repayment the calculation does not hold lowers it), the
rest repays (a loan settled once a year: the ratio of the two debts at the last year end holds for the whole year); where account
and calculation agree to the euro, exactly the calculation; paid off (it owed, and owes nothing at the end of the last actual
month), nothing from the calculation. A kind (Zinsen, Tilgung) such a loan has no row for gets one from the calculation -- unless
held elsewhere (see planning.loans.notes). "Keine Darlehenszeilen im Cashflow." = no such loan.

### planning.loans.notes — Hinweise zum Darlehensplan
Where a property calculation's loan has no row of its own for a kind (Zinsen, Tilgung), the kind gets a row from the calculation
unless other rows hold it since the loan owes: what another of the user's areas books against the loan (those rows name it), or
the rows "Nach Kategorie" -- they name no loan, so they count only where it is clear whose rate they hold, never guessed. Clear:
the loans whose kinds the same rows could hold (paying at least 80 % of the calculation's regular figure, the median of its first
12 months -- an extra repayment is none) are taken together, also paid out in different months, and exactly one way explains best
what those rows pay a month once the rates of all of them run (each from the month after its payout, or the calculation's first
closed month with one due): each loan's kinds one
by one or its whole rate under one kind (only where that kind pays its own figure and 80 % of the other's beside it), each rate
once, what is held of a kind paid to 80 % -- beyond what the rows paid before the first payout, unless the rates explain it closer with
that ended then (commitment interest, a loan this one paid off). A kind the calculation shows as not due in its closed months (a
grace period) is held by no such row; without those months, rows that began to pay more than a month after the payout are not
clearly the loan's. A row by category whose rate moved into the loan's own rows (see planning.table.row) holds none.

Not clear -- two ways as close (two loans with the same rate, one of them booked), too many loans to try every way: the calculation plans the
kinds and the row by category goes on by its rule, so a rate may stand twice -- only with a line here, one per loan: "<loan> –
<kinds>: … Geplant ist es aus der Kalkulation, vielleicht doppelt – enthält die Zeile es, stelle ihre Regel um (etwa auf
„keine“)". The same line where the readings "paid before goes on" and "ended" differ, come within a fifth of the figures they
differ in, and the closer plans from the calculation; where it plans in the row by category: "… Geplant ist es dort, nicht aus der
Kalkulation". A rate so far paid by the row "Nach Kategorie" and booked in the loan's own row for the first time in the running
month: both are planned until that month is closed, with the line "… Bis der Monat abgeschlossen ist, steht die Rate in beiden –
vielleicht doppelt". No such case: no line.

## planning.appreciation — Wertentwicklung je Konto
One row per account of the area except bank accounts (kept per account, so two accounts of one name each have their own;
liabilities and hidden accounts, tag "ausgeblendet", folded under "Verbindlichkeiten und ausgeblendete Konten" unless something is
entered for them). Every field saves itself. "Konto": its path, without the name of the area chosen above, small beside it its
balance-sheet position. "Wertänderung": % p.a.; empty, in grey what applies: "<rate> (Rendite)" from the parameters, or 0. Beside it a
tag (framed when it is not the balance), a click opens what the percentage is on: "Basis (€)" (a fixed amount, tag "auf <amount> €";
empty, grey "Saldo <amount>" = the projected balance itself), "Kopplung an Bereich" (another area; then no percentage but "Anteil"
in %, empty = 100, tag "<share> % von <area>"). "aus der Immobilienkalkulation" = the account follows a calculation. Per plan month:
balance × (1 + %)^(1/12) -- after twelve months exactly the rate --, with a Basis balance + Basis × % ÷ 12 (the same sum
each month). Coupled: the balance = Anteil × that area's planned net worth (a participation at its share).
Without an entry: portfolios, securities and term investments change by "Rendite Anlagen" (Parameter), other accounts
stay; an account of a property calculation grows as the calculation's object value does, from what the account shows at the end of the
last actual month (a value set by hand stays the starting point). These changes have no payment: they show as Wertänderungen in
the plan columns and in the projected net worth.

## planning.events — Geplante Ereignisse
One line per planned event, by month, read as a sentence ("Dach Ausgabe 60.000 €, einmalig im Juni 2027 ▾"); tag "ruht" = inactive,
does not count; "außerhalb des Plans" = none of its months is the running or a plan month, or its amount is 0. A click on it opens the same sentence
with its fields, each saving itself: kind (Ausgabe, Einnahme, Umschichtung), amount, "für" (its name), for an Umschichtung "von" and
"nach" (accounts – combined ones as one, named as in the balance sheet: chosen, the amount goes into
their newest account, or stays in the one already chosen; "den Bankkonten" = the area's cash; "fehlt: <name>" = the account
stored for the event is not in the area any more – it counts as the area's cash until another is chosen), repetition (einmalig,
monatlich, je Quartal, jährlich), its first month ("im", with a repetition "ab"), with a repetition "bis" (the last month; "Ende des
Plans" = none), "aktiv" and "Löschen" (no question: "Rückgängig" takes it back). The months to choose from are the plan's. The last
line, "Neues Ereignis", is the sentence for a new one: saved as a whole with "Hinzufügen"; what is missing is said beneath it.

Effect: Einnahme/Ausgabe = a row "Ereignis: <text>" under "Geplante Ereignisse" in Einnahmen or Ausgaben with + or − the amount in
each event month – it changes cash and net worth (Von/Nach do not matter). Umschichtung = the amount moves from Von to Nach: between
cash and an account it is a row "Ereignis: <text>" under Investitionen (Finanzierung when the account is a liability), − when cash
pays; between two non-bank accounts only their balances move (no cash flow row); net worth stays; a liability is never repaid beyond
zero (e.g. Von = portfolio, Nach = loan account: the loan repaid from the portfolio).
