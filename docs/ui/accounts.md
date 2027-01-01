# accounts — Konten & Regeln
Everything that decides the user's figures: which areas there are and which accounts belong to which area and balance-sheet
position (Bereiche, Konten – in this order in the tabs, the page opens on Konten),
where month-end balances come from (Kontostände), in which cash-flow line each MoneyMoney category counts (Cashflow-Positionen),
what Kontor books by itself (Buchungsregeln) and the basis of the tax overview (Steuer). Six tabs; the page has no area switch and
no period – it shows settings for all areas at once. Changes count after "Speichern" (Buchungsregeln: "Speichern und prüfen");
then Kontor recalculates every page. Nothing here changes MoneyMoney, except that saved booking rules let Kontor book into
offline accounts (see accounts.rules).

## accounts.areas — Bereiche
One card per area (Bereich): a set of accounts with its own balance sheet, cash flow, planning and tax overview. Without saved
areas each top-level group in MoneyMoney is proposed as one. Fields of each area:
- **Name**.
- **Rechtsform** (a list): "Privatperson", "Vermögensverwaltende Personengesellschaft (GbR, KG)" (also co-ownership and heirs),
  "Gewerbliche Personengesellschaft, Einzelunternehmen" (OHG, KG, GmbH & Co. KG, e. K.), "Kapitalgesellschaft (GmbH, UG, AG)",
  "Stiftung, Verein, gemeinnützig". Proposed from the name only until saved (a name that says a company but not which: "Rechtsform wählen", to be
  chosen); after that only the saved choice counts, never the name. An area saved before the list came in: "privat" stays
  "Privatperson"; a company shows the name's proposal with the tag "Vorschlag" until saved, and counts as "Rechtsform nicht
  gewählt" meanwhile. Saving needs a form for every area. Every form but "Privatperson" is a company: only those appear under
  Buchungsregeln → Beteiligungen. What it changes: the tax overview names the area by it (no longer read from the name); in a
  partnership (the two "Personengesellschaft" forms) a category for income tax, church tax, solidarity surcharge or tax on
  capital income (not for staff: "Lohn", "Gehalt", "Personal") is proposed as "Einlagen & Entnahmen" – a partnership owes no
  income tax, what it pays is its partners'. Income, investing and financing are the same in every form (DRS 21).
- **Hauptbereich** (ja/nein): exactly one area; preselected on Übersicht, Bilanz, Cashflow and Planung, and the private person in
  the tax overview.
- **Anteil** (companies only, %): the user's share of the company. Kontor values the participation with it (share × the
  company's net worth) and the tax overview takes this part of the result. Empty: tax 100 %, the participation is not valued.
- **Gesellschafter** (partnerships only): below.
- **Konten / Gruppen**: the tree of MoneyMoney; a ticked group includes every account below it, also ones created later (shown
  ticked and locked). An account in no area counts nowhere.
▲ ▼ set the order of the areas in the area switch at the top of the pages. "Entfernen" deletes an area (not its accounts).

### accounts.areas.partners — Gesellschafter
Shown for the two "Personengesellschaft" forms: one row per partner – name, share %, tax rate % (empty: 42 %) and "ich" (the
user's row, at most one). The calculations of the area's properties take this list (kept only here, the same for every
scenario). The row "ich" sets **Anteil** (the field then shows it, locked). Saving names a list whose shares do not add up to
100 %, a row without a name, a share not above 0 and at most 100 %, a tax rate outside 0–100 %, or "ich" twice. Kept while
another form is chosen, but it counts only for a partnership.
"Anteile geändert" puts a copy of the list below, with "Letzter Tag" = the last day it held (in the past); the list on
top is the one since then. Several former lists are possible. The tax goes by them: a year with a change is split at that day
(tax.rental "davon Anteil", tax.formpartners, the package) – payments by the day they were booked, AfA by its months, the rest
evenly over the year. Everything else (net worth, participation, calculations) goes by today's shares.

### accounts.areas.letterhead — Briefkopf
The area's details on every document Kontor writes for it (so far the Dauermietrechnung: properties.leases.invoice): Firma,
Kurzname (the large line at the top where no logo is set, one line; empty: the company), Straße, PLZ, Ort, Register,
Geschäftsführung (GmbH, KG: § 35a GmbHG, § 125a HGB), Steuernummer, USt-IdNr.; **Konto für die Bankverbindung** (an account of
MoneyMoney with an IBAN, the area's own first; chosen: IBAN and BIC are that account's as MoneyMoney holds them when a document
is made – the fields IBAN and BIC then locked, showing them; a BIC only where MoneyMoney holds one, else the one typed; an
account gone from MoneyMoney: named "(nicht in MoneyMoney gefunden)", the typed ones count), Bank, IBAN, BIC, Telefon, E-Mail,
Nummernkreis (the prefix of the numbers, e.g. MV → MV-2027-01; capitals, figures and "-" only), Ort für die Datumszeile (empty:
the town), Grußformel (empty: "Mit freundlichen Grüßen"), Unterschrift (under the greeting; empty: the company), **Logo** (a PNG
or JPEG on this Mac, chosen at the Mac only; its file name shown; not found or not a picture: the document is made without it),
**Farbe** (of the two rules round the logo and the one over the footer; default dark blue #1f4e79). "Muster ansehen" (once the
area is saved) opens a sample PDF of made-up content in the letterhead as saved – nothing kept, no number given. Needed for an
invoice: company, street, postcode, town and tax number or VAT ID. A document takes them as they are on the day it is made –
one made before keeps its own. Folded while empty.

## accounts.accounts — Konten
One row per account of MoneyMoney (no groups): its area, balance-sheet position, source of its history, online/offline,
display. Above the table: a field "„Nach Aktivität“: ausblenden ohne Bestand und Umsatz seit N Monaten" (default 12; 0 = never
hide by itself) and a switch "Ausgeblendete hier zeigen" (hides grey rows on this page only). A banner names accounts not yet
confirmed ("noch nicht bestätigt"). Saving fixes area, position and history source for every listed account: renaming or moving an
account in MoneyMoney later changes nothing.

### accounts.accounts.table — Kontentabelle
Rows grouped by area: a shaded heading row with the area's name (order as under Bereiche; accounts without an area last, "ohne
Bereich"); within an area the accounts in MoneyMoney's order.
- **Konto**: the account's name; small below it its groups in MoneyMoney and its kind (Depot, else MoneyMoney's account
  type; none for an offline account – the column Art says "Offline"). Tags: "neu" = not confirmed yet (the values shown are Kontor's proposals); "ausgeblendet" = hidden on
  the other pages (row grey, still counted in every sum); "veraltet?" = a balance other than 0 but no booking and no refresh for
  N months (hover: balance and since when) – maybe a closed account.
- **Bereich**: the area the account counts in; a choice here wins over the groups ticked under Bereiche. "– wie unter Bereiche –" =
  no choice of its own: it counts in the area whose group contains it, else nowhere (then under "ohne Bereich").
- **Position**: balance-sheet position (Zahlungsmittel … Verbindlichkeiten, "Avale & Bürgschaften" and "nicht bilanzieren" outside
  net worth). It also decides how the account's transactions count in the cash flow (cash: income/expenses; loans:
  interest/repayment; securities, real estate, participations, tangibles: investing/value changes).
- **Verlauf**: where month-end balances come from – "Umsätze" (today's balance minus all later booked transactions; default for
  bank accounts) or "Kontostände" (entered or imported balances are anchors, months between are computed with the bookings;
  default for portfolios). The button "Verlauf" opens the account's month-end balances.
- **Art**: "Online" = MoneyMoney fetches it from a bank or service; "Offline" = kept by hand – only these accounts Kontor ever books
  into. Detected by Kontor (hover: why, last fetch); a change here is saved at once. "–": not known.
- **Anzeige**: "nach Aktivität" (hidden while it had neither balance nor transaction for N months), "immer anzeigen", "ausblenden".
- **Saldo**: the account's current balance in MoneyMoney as last read (not a month-end value), with cents, in the account's own
  currency without a currency sign (Kontor never converts) – another currency than the euro with its code before it (e.g. "USD");
  red below 0, green otherwise.
In the Bereich, Position and Verlauf menus "(Vorschlag)" marks Kontor's proposal (from name, type, group, portfolio); a dashed
border means the proposal is chosen, a solid border the user's own choice – a small line at the end of the page says so.

### accounts.accounts.merged — Zusammengefasste Konten
Below the table: accounts shown as one row in the balance sheet (balance.table.merged), one line per combination – its name
in the balance sheet (empty: the grey text is the name it gets, that of its newest account), its accounts as chips (✕ takes
one out), a menu to add an account (only accounts in no other combination, of the same area and position as those in it, as
chosen in the table above), ✕ at the end separates them again. "getrennt" (yellow) = its accounts are in different areas or
positions now: the balance sheet shows each part apart. Display only – figures, cash flow, rules and MoneyMoney stay per
account; saved with the page. A combination has no balances of its own: month-end balances (read from MoneyMoney, entered,
imported from a table) belong to its accounts only, also when it carries the name of one of them; its row is their sum.

## accounts.history — Kontostände
Where the history of balances comes from beyond what MoneyMoney's interface gives: once from MoneyMoney's database file, for
portfolios from Kontor's own monthly records, and from a file with month-end balances. Each month-end balance taken over counts
for its month; Kontor never estimates – a month without a known value is "unbekannt".

### accounts.history.moneymoney — Aus MoneyMoney übernehmen
Three steps, only directly at the Mac (elsewhere a note says so): quit MoneyMoney (green dot when it is quit), show the file
MoneyMoney.sqlite in Finder, drop it here and type MoneyMoney's password in a macOS window. Kontor decrypts only in memory, checks
the values against today's balances and keeps only month-end balances per account, for portfolios also the value at the end of
each day with a point (for the chart above the transactions; encrypted). A banner "Übernommen am …" names
when, how many accounts and the months covered (and how many accounts still hold values of an earlier read); reading again
replaces the values of each account it recognises -- one it does not recognise this time keeps those of the earlier read, and
the result names it. Nothing in MoneyMoney changes.

### accounts.history.securities — Namen der Wertpapiere
Shown after the database was read. "N von M Wertpapieren haben ihren Namen aus MoneyMoney" (also sold ones). Securities MoneyMoney
knows only by ISIN can be looked up once at OpenFIGI on a click ("Namen nachschlagen"; only the ISINs are sent, listed when
unfolded); "Nachgeschlagen: X gefunden, Y ohne Treffer (zuletzt …)". "Alle Namen ansehen und ändern": every ISIN with the name
Kontor uses (the user's own, else MoneyMoney's, else the looked-up one; hover the ISIN: the name in MoneyMoney). Names are kept in Kontor only.

### accounts.history.depots — Depots: Wertverlauf
MoneyMoney gives only a portfolio's current value, not its history; Kontor records the value at every read, for the month-end
and for the day of the fetch ("seit …" in the note: the first month Kontor recorded). Table, one row per portfolio:
- **Depot** (its groups below), **Bereich**.
- **Bekannt ab**: the first month with a known value (month and year, e.g. "Okt 24"), from any source; "(aus MoneyMoney)" = there
  are values from MoneyMoney's database, "(N eingetragen)" = N months entered or imported by the user; "–": none known – before
  that month the balance sheet shows the portfolio as unknown.
- **Stände eintragen**: opens the month-end values to enter missing ones.
A banner "Möglicherweise fehlen Depotstände" names portfolios and months where MoneyMoney fetched while Kontor was not running, so
a month-end value may be missing.

### accounts.history.import — Kontostände importieren
Month-end (or daily) balances from a CSV or Excel file: a list (date, account, balance) or a table with dates in the header row or
the first column; per month the last value counts. Beside a column of account names (one whose cells are text) a figure is the
balance whatever its header – of several columns of figures the one whose header names it, also as a word's end (Kontosaldo,
Endsaldo, Kurswert), else none. Without such a column a header names the balance only as a whole word (Saldo, Kontostand, Stand,
Betrag, Wert, balance, amount, value; of several the one that says balance) – any other header over figures is an account's name
(Depotwert, Wertpapierdepot), except notes, a currency or a purpose beside the balance: these are passed over. 1,234 and 1.234 are a
thousand unless the file's other amounts show that the sign stands before the cents; where they contradict each other, or a day does
not exist (31.02.), the file is refused with that cell named. A file separated by commas is refused,
with the reason, where an amount with a comma in it (1,234.56 or 1234,56, not in quotes) could have been cut in two: a row wider
than its header, one to three digits right before three digits with cents, a figure before the rest of one with words (56 EUR
Haben), or a row with its date and several figures unless the header names each of their columns as an account (Datum,Giro,Depot)
– never a wrong figure; with semicolons or as Excel that doubt does not arise. After a file is dropped a card shows, per
column/account found in the file:
**In der Datei** (its name), **Monate** (number of months with a value), **Zeitraum** (first – last month), **Konto in Kontor**
(the account it goes to; "Vorschlag" = matched by name similarity, to check; "nicht übernehmen" = left out). "nur Monate übernehmen,
für die noch kein eigener Wert eingetragen ist" keeps existing own values. Imported values are own month-end balances: for
portfolios and accounts set to "Kontostände" they are the anchors; for an account computed from transactions they replace only
that month, not the back-calculation.

## accounts.positions — Cashflow-Positionen
Where each category of MoneyMoney counts in the cash flow (the same outline for every area). Every category of MoneyMoney is
listed, in its order – also one without transactions yet (no figures; its position can be chosen before the first); after them
only categories with transactions that MoneyMoney no longer lists. Kontor's proposal for one without transactions goes by its
name, in or out as the nearest category above it with transactions (else in when it or one above it is named like "Einnahmen",
else out); a folder without any has none (each subcategory on its own). Choices count after "Speichern"; the cash flow is then recalculated. MoneyMoney's
categories are never changed; Kontor creates none. On the way through the setup, "Weiter" in its bar (and
"Speichern" turns secondary) saves any choices and takes the positions over as they stand – Kontor's proposals included –,
which is what the setup's needed step "Cashflow-Positionen" waits for; it recalculates only if a choice changed.

### accounts.positions.new — Neue Kategorien
A banner above the table, only while categories are new in MoneyMoney since the positions were last saved: how many and which
(each a link to its row, tagged "neu"). Until then they count as Kontor proposes. "Speichern" takes them over as they stand –
possible without a change, too; the banner, the tag, the line under "Offen" and the setup's step then go. New is only what was
made in MoneyMoney (known by its id): a category renamed or moved, or a new group, is not. Categories that were there before
Kontor kept this are not named.

### accounts.positions.needs — Empfohlene Kategorien
A folded card (also during setup), for information only – no count or score, since not every row applies to everyone. The
shortest tree for MoneyMoney that works: the folders a tree needs, one row each -- not a row per position of the cash flow.
A first line gives the rule: this is enough, below it as fine as wanted; the account decides the area (private, sole trader,
GbR, GmbH …), the category only the purpose; what has an account of its own in MoneyMoney (a loan, a depot) needs no category.
A switch **Privat | Geschäftlich** shows one side at a time (remembered; at first Geschäftlich only for someone with companies
alone): the same rows, on the business side also Umsatzsteuer and Gesellschafter, each side with its own examples and names
("Sparen & Anlegen" / "Investitionen"); "Bei dir" names the user's categories of that side (a category counts as business when
most of its bookings are in a company's accounts).
The rows and columns: accounts.positions.needs.rows.

### accounts.positions.needs.rows — Zeilen und Spalten der Empfehlungen
The rows, in this order:
- "Einnahmen", "Ausgaben": whatever comes in and goes out. Below them free -- each category gets its row of the cash flow from
  its name (Gehalt, Wohnen, Steuern, Zinsen …) or the choice in the table below; no name says it: Sonstige Einnahmen / Ausgaben.
  Interest is an expense. Auslagen (paid for others, refunded): payment and refund in one category.
- "Umsatzsteuer" (business only): payments to and refunds from the tax office, apart from other taxes.
- "Je Immobilie und Beteiligung ein Ordner": one branch per investment, linked on its page under Investitionen; only the levels
  below it say what a category is for, those above (a group, the GbR's name) are free. Indented, its three folders: "Einnahmen"
  (rent, service charges, distributions, refunds), "Ausgaben" (what it costs as it runs, its loan's interest too), "Kauf &
  Verkauf" (price, purchase costs, building work, sale, selling costs -- investing, never a cost) -- the three choices the menu
  of every category of an investment leads with, same names and order (accounts.positions.purpose; core.INVESTMENT_BASE).
- "Gesellschafter" (business only): contributions and withdrawals. "Umbuchung": money between the user's own accounts.
- "Sparen & Anlegen" / "Investitionen": best every investment as an account in MoneyMoney; else one subcategory per investment
  (grey: "Depot ‹Bank› · Rentenversicherung ‹Anbieter›"), each with its account under Anlage.
- "Tilgung": only for a loan without an account, its repayment paid apart -- no expense, so a category of its own, wherever
  it lies (also inside an investment's "Ausgaben"). With an account Kontor splits every rate.
Column **Empfohlen in MoneyMoney** (tooltip): every row is a folder or a category to create; grey after "›": examples of
subcategories, never required. Column **Bedarf**: accounts.positions.needs.need.
Column **Bei dir**: ✓ = at least one of the user's categories counts there, each on its own line -- a folder in place of
everything in it, where it holds nothing of another of these folders (never above an investment's branch); ○ "keine" = none,
no warning. An investment's three folders: named once, as they lie below its branch ("… › Einnahmen"; "2 von 3": not every
investment of that side has one). Its category counts by what it is: its branch; Kauf & Verkauf (chosen, or read from the
name); else Einnahmen or Ausgaben (by its position, else the side of its bookings; interest and a repayment under Ausgaben, the
repayment also under Tilgung); VAT under Umsatzsteuer, a deposit and a change in worth nowhere. Live.

### accounts.positions.needs.need — Spalte Bedarf
How urgent each row is (tooltip): "nötig" (bold) = the minimum once it occurs for the user -- without the category money counts in
the wrong place (a purchase as an expense, a transfer as income); the row's "?" says when: the folder of an investment, its
Kauf & Verkauf, Umbuchung, Sparen & Anlegen, Gesellschafter. "nur ohne Konto" (grey) = Tilgung: only for a loan without an
account -- with one (also offline, with the rule Darlehen) Kontor splits every rate itself. "empfohlen" (grey) = less works:
Kontor then estimates the position from name and purpose or puts things together (a property without subfolders: income and
costs by the sign).

### accounts.positions.table — Kategorien und Positionen
One row per category, indented under its parent (parents in bold); below a name other categories have too, small: where this one lies (kontor.md).
- **Kategorie in MoneyMoney**. Tag "zwischen Bereichen": no position chosen, with payments between two of the user's
  areas – contributions or withdrawals until one is chosen (hover: the amount). Tag "neu": new in
  MoneyMoney, its position not confirmed yet (accounts.positions.new).
- **Umsätze**: booked transactions of this category and those below it, all areas, all months read (a click lists them).
- **Letzte 12 Monate**: from the same day a year ago up to today, whole euros: inflows ("+", green) above outflows (red), each
  booking by its sign – one alone where the other is nothing; "0" when none fell into them (none at all: empty). A click lists them.
- **Position im Cashflow**: the position it counts in. The empty choice is automatic and names its result: "… (automatisch)" =
  Kontor's proposal from the name (two names: the areas count it differently); a group's: accounts.positions.groups. A property's or equity stake's category names what its payments
  are for: accounts.positions.purpose. Offered: what its areas' legal forms allow (accounts.positions.forms). "Umbuchung" = between the user's own accounts or areas, neither income nor expense; "Einlagen & Entnahmen" = from and to partners
outside the user's areas (a company: its equity under financing; private: a company Kontor does not keep, under investing); money in
under "Tilgung" counts as a loan taken up; "Nicht
  berücksichtigen" = counts in no line (then shows as a difference in the reconciliation with the balance sheet).
- **Anlage** (only with "Sparen & Anlegen"; at the iPhone under the position, in its cell): the account the money goes into – "nicht nötig" (Kontor sees the counter booking), "automatisch: <Konto>" (found; "automatisch: Kein Konto in MoneyMoney" for the costs of a
  purchase), "fehlt – bitte wählen" (marked: a payment of the category, or of one below it, went nobody knows where), an asset
  account chosen (any asset of the user: a portfolio, a pension plan, a participation, a property – never a bank account or a
  loan), or "Kein Konto in MoneyMoney" (the category's money leaves the wealth Kontor sees). A choice also counts for the
  categories below; with a choice made, the first entry reads just "automatisch". An account chosen is marked where it takes
  nothing (it does not belong to the area the category is paid from, or is a bank account): its payments are open below.

### accounts.positions.groups — Position einer Kategoriengruppe
A group of MoneyMoney (a category with subcategories) has no transactions of its own: its figures are the sum of its subcategories.
Its first choice is always "Je Unterkategorie (automatisch)" = each subcategory counts on its own. A position chosen for the group
holds for every category in it, over their own choices: they are locked and say "… (wie ‹Gruppe›)"; their own choices are kept and
count again once the group is back to "Je Unterkategorie". With groups in groups the topmost chosen rules. Exception: income or a
running cost chosen for a property's or equity stake's branch, or above it, locks none of its categories (its purchase is no rent) –
there it is only what counts where they say nothing themselves. One level down the same, narrower: Einnahmen or Ausgaben chosen for a
folder in such a branch (one of the Grundpositionen, no finer purpose) hold for all in it but the level whose name says its loan
(Tilgung, Zinsen), its purchase or sale, its VAT, a deposit or money of its partners – a repayment is no cost: that one keeps what
its name says ("Tilgung (automatisch)"), is not locked, and a choice made for it counts. Umsatzsteuer chosen for a group is no
running cost in this sense: it holds for all in it. The account under Anlage stays a choice of each subcategory.

### accounts.positions.purpose — Wofür eine Zahlung ist (Immobilie, Beteiligung)
The menu of a category of a property or an equity stake. Kontor proposes from the name; a choice counts everywhere, whatever the
category is called and wherever it lies (below its own category, one of its "Weitere Kategorien", a flat list):
cash flow, the investment's account, its register, the tax.
First group "Grundpositionen": three choices, enough for every payment -- the folders of the recommended categories
(accounts.positions.needs.rows), same names, same order:
- "Einnahmen": whatever it brings (cash flow: the property's row "… · Miete"; an equity stake's: Kapitalerträge).
- "Ausgaben": whatever it costs as it runs, its loan's interest too (the property's row "… · Kosten"; an equity stake's:
  Sonstige Ausgaben).
- "Kauf & Verkauf": price, purchase costs, building work, the sale (by the sign), selling costs (investing, no cost).
Then "Genauer: …" -- never needed, only where a form or a statement has a line of its own:
- Einnahmen: "Miete", "Nebenkosten vom Mieter", "Nebenkostenabrechnung (Nachzahlung, Erstattung)".
- Ausgaben: "Hausgeld", "Instandhaltung (sofort abziehbar)", "Erhaltungsrücklage" (tax: deductible only when the association
  spends it), "Einrichtung" (written off on its own), "Laufende Kosten" (an expense of the year, whatever its name).
- Kauf & Verkauf: "Kaufpreis", "Kaufnebenkosten", "Modernisierung & Ausbau" (all written off), "Verkauf", "Verkaufskosten".
"Darlehen ohne Konto": "Zinsen" (under financing, not the costs -- sums and tax the same), "Tilgung" (no expense).
"Sonstiges": "Umsatzsteuer", "Mietkaution" (owed back), "Einlagen & Entnahmen", "Wertanpassung" (no money moved), "Sparen &
Anlegen", "Umbuchung", "Nicht berücksichtigen". An equity stake: no finer income or costs, but every general position.
A name never overrules a choice at the category itself: one of the three says what it counts as, its name only which more
exactly ("Rücklage" as "Ausgaben": shown "Ausgaben · Erhaltungsrücklage"); a finer choice counts against the name.
Chosen for a folder, Einnahmen or Ausgaben hold for all in it but a level named Tilgung, Zinsen, Kauf or Verkauf, Umsatzsteuer,
Kaution, Gesellschafter ("Tilgung (automatisch)" on its row, still a choice of its own): accounts.positions.groups.
The empty choice names Kontor's reading in the menu's words ("Hausgeld (automatisch)"; nothing named: "Einnahmen" or
"Ausgaben (automatisch)"); "Immobilie …" = the property's category itself: each level below it on its own. Renamed or moved in
MoneyMoney, a category keeps what it was (the name Kontor first read) until a choice is made here.

### accounts.positions.forms — passt nicht zur Rechtsform
Tag beside a category whose chosen position none of the areas it is booked in can have (hover: why). The positions offered for
a category are what the legal forms of those areas (Bereiche → Rechtsform) can have: only a private person Arbeitseinkommen,
Lebenshaltung, Gesundheit, Freizeit & Reisen; only a company Personal and Betriebskosten, and Umsatzerlöse and Wareneinkauf only
one that is not just asset-holding; Unterhalt & Geschenke a private person or a non-profit; every other position every form. A
choice counts in the areas whose form can have it, elsewhere Kontor's proposal for that area ("Gehalt" chosen as Arbeitseinkommen
is Personal in a company's accounts); a choice above that does not fit counts the same way. Kontor only proposes what the area
can have (else "Sonstige …").

### accounts.positions.mixed — gemischt?
Orange tag "gemischt?" after a category's name (with the button "Passt so"): payments of this category that stand out from its other
ones – a sign that the category mixes things of another kind with its usual ones, such as a property's purchase price and the loan's
payout beside its rent. In the cash flow everything in a category counts in its one position, so such a purchase would count as a
cost and the payout as rent. A payment stands out when it is at least 5,000 € and at least ten times the median of the rest of the
category (largest first, as long as at least two others are left to compare with). Checked: categories with at least three booked
transactions on bank accounts (euros only) that count as income or an expense or in a property's rows – not transfer categories, a
purchase's category (price or costs), nor categories counted as saving, financing or left out; transfers between the user's own
accounts, Kontor's own bookings and what lies outside the period chosen under Kategorisieren are left out. In the areas the user does not
categorise (Kategorisieren) only a property's categories are checked. Hover: how many payments and their sum in € (signed); a click
lists them. "Passt so" confirms they belong there – they are not reported again (new large payments are). The overview's "Offen"
names such categories too. A hint only: no figure changes by it.

### accounts.positions.recipients — Umschichtungen ohne Gegenbuchung
Money arriving as a booking on none of the user's accounts, by recipient: payments under "Sparen & Anlegen", bookings
without a category that Kontor recognised as such a move (a securities trade, a savings plan, a fixed deposit: Kategorie "ohne
Kategorie, geschätzt" or the transfer category) and transfers without their counter booking (until chosen: under Unklar in the
cash flow). Per area (its name above when several): the open rows -- where the money went is unknown, or the
account chosen takes none -- and, folded, "Zugeordnet (N)": rows with a target (found by Kontor or chosen). The
pill "N offen" counts open rows of all areas. A recipient paid under several categories is open once one of them has
no target.
- **Empfänger** (with IBAN; the booking's name -- at a broker mostly the security's: a company's name is then a trade, not
  an expense), **Kategorie** (at the iPhone under the name).
- **Umsätze**: their number; **Summe**: their total in whole euros (outflows negative) over all months of the area's cash
  flow; a click lists them.
- **Anlage**: "Bitte wählen" (no target known), "automatisch: <Konto>" (Kontor's choice: the category's
  account, else that of the investment whose branch it lies under (a property's: purchase and building work only), else the area's only portfolio, else the one account without bookings of the kind its words say (a trade: a
  depot; a fixed deposit: its account) at the counter IBAN's bank, without one the paying account's (under a category only
  then); without a category else the one its words name, else the only one of its kind; "automatisch: Kein Konto in MoneyMoney" where the category is set so, or for the costs of a purchase), "je nach Kategorie", an asset account of the area, or "Kein Konto in MoneyMoney" (the
  money leaves the wealth Kontor sees; an estimated row counts as income or an expense again). "Vorschlag: <Konto>" counts only
  once taken and saved.
Without a target the net worth is still right; the payment then shows in the cash flow as value change "Anlage ohne Konto"
instead of being split into payment and gain. A target takes the money when it is an asset: a depot, an asset whose balances are
entered, or one kept by its bookings (a property, a participation -- the payment is an investment in it; its bookings
alone say its worth, so the payment stands against its change in value). A bank account or a loan takes nothing without a booking of
its own (a choice of it counts as none).

## accounts.rules — Buchungsregeln
What Kontor books by itself into the user's offline (manual) accounts in MoneyMoney – never into bank accounts, never transfers.
Each booking carries a mark like "#kontor-zins-2026-10"; the list of bookings waiting or made is the page Auto-Buchungen (link in
the first line, with the number waiting for approval). Three kinds of rules below; one save bar for all ("Speichern und prüfen"
checks them against MoneyMoney; "Alles gespeichert." when nothing is changed). The figures beside each rule are computed live from
the rules as edited, before saving. A rule made or changed by the assistant carries "Noch nicht bestätigt – Buchungen erst nach
Freigabe" and a button "Bestätigen": until confirmed and saved, each of its bookings waits for approval.

### accounts.rules.auto — Vollautomatisch buchen
A switch (changeable at the Mac or from an added iPhone with Face ID). On: at every sync Kontor books by itself what is new since the last check (only offline
accounts) and reports it; older bookings still wait for approval. Off (default): bookings are proposals waiting under
Auto-Buchungen for the user's approval.

### accounts.rules.loans — Darlehen
For loans kept in MoneyMoney as an offline account: Kontor recognises each instalment on the paying account and books it as
repayment on the loan account, plus interest each month. Each loan is one foldable row: its name, "→ <Darlehenskonto>", then its
state – "N gebucht" (its repayments and interest in the loan account, Kontor's and those entered by hand that it counts; a click
lists them: drawer.booked), "✓ aktuell" (nothing to book) or "N Buchungen offen" (bookings the rule would make now; a click lists them in the side
panel); "aus" = rule switched off (kept, books nothing). Unfolded fields:
- Name; Aktiv. **Konten**: Darlehenskonto (offline account), Zahlungen von (paying account), Art – Verbindlichkeit (the user pays)
  or Forderung (the user receives). "Weitere Konten: …" below Zahlungen von: further paying accounts the rule holds (from a
  package or the assistant) – they stay with it while an account is chosen above; set to none, the rule has no paying account.
- **Rate erkennen**: IBAN der Gegenpartei (spaces drop out, capitals, as typed or pasted), oder Text enthält (text in the purpose), Ausschließen, wenn Text enthält.
- **Zinsen**: Zinsmodell – Jahresbasis (rate × balance on 31 Dec of the year before, 1/12 per month), Restschuld monatlich (rate/12 ×
  balance of the month before), or keine Zinsen (instalments only); Zinssätze with start dates ("2026-01-01: 3,3"); Zinsbuchung (on
  the instalment's day or Ultimo); Zinsbasis erzwingen (a base per year).
- **Buchung**: Buchen ab (instalments from this day), Gegenpartei, Kategorie Tilgung, Kategorie Zinsen (each one category of
  MoneyMoney, listed with where it lies. The rule keeps that very category (by MoneyMoney's id for it): renamed or moved
  there, the rule shows and books into it under its new name, whatever else gets the old one; deleted there, the field says
  "<name> (nicht in MoneyMoney)" – never another one of that name. A name alone set long ago counts while exactly one
  category has it; with several the field says "<name> (mehrfach – bitte wählen)". Until one is chosen such a booking
  goes without a category and says so. A folder takes no booking; a loan that names none books into "Umbuchung" and
  "Zinsen", and its fields show that).

### accounts.rules.companies — Beteiligungen
One card per area with a legal form other than "Privatperson". It keeps the user's participation account at share × value of the company; Kontor
books only the difference to the balance in MoneyMoney. Each card folds like a loan's row (folded at first; kept open or folded
when the page is drawn anew). Head: the company's name, a pill "Anteil 49 %" (from Bereiche; "Anteil fehlt": nothing is valued),
"→ <Beteiligungskonto>", then its state – "N gebucht" (its value adjustments in the participation account; a click lists them:
drawer.booked), "✓ aktuell" or "N Buchungen offen" (a click lists them). On the iPhone the state stands on a line of its own below
the name, for loans and counter booking rules alike. Unfolded:
- **Beteiligungskonto**: the user's offline account with position Beteiligungen for this company ("– keine –": no bookings).
- **Firmenwert nach** and its fields: accounts.rules.companies.value, accounts.rules.companies.ebitda.
- **Kategorie** (only where the rule holds one, from an older version or a package): the category of its bookings; "– keine –" removes it.
- **Buchungshäufigkeit**: täglich (the difference at every sync, dated today) or monatlich (one booking at each month-end); a hint
  says which fits "Vollautomatisch buchen". With monatlich, "Heute buchen" beside it (held; App.book_today, core.plan_today, rules
  TODAY_KEY) books today's value once – only the value adjustments of this participation's own rule (its open month-ends and today),
  so its balance is the "Soll" shown – only while that value is the "Soll" shown and no value adjustment of today is there (then
  disabled: "Heute schon gebucht"). If anything else waits in the company's accounts (a loan's interest, mirrored bookings; also in a
  company it holds a participation in – the "Soll" already counts them) or one of its bookings carries a note (rule not confirmed),
  nothing is booked and it points to Auto-Buchungen. The month-end books what changed after it.
- **Buchen ab**: from a day, or "alles" since the company's first booking – the whole period is checked, missing days are booked
  (past ones wait for approval).
- **Mindestdifferenz** (€): smaller differences are not booked. **Gegenpartei**: name on the bookings (empty: the company's name).

### accounts.rules.companies.value — Firmenwert nach
How the company is valued; only the fields of the chosen method are shown (what was entered for another one stays saved):
- **Stand des Bereichs** (standard): the sum of its accounts' balances – assets minus debts.
- **Substanzwert** (net asset value): the same, with **Marktwerte** – for an account a value from a day on (with its source), which
  counts instead of its balance from then on -- until the account stands at 0 (sold). A property of the area without an account of its worth: unknown. Deferred taxes of a
  sale are not deducted.
- **EBITDA × Vielfaches**: adjusted EBITDA × multiple = Unternehmenswert (enterprise value); less debts, plus cash, deposits,
  securities, participations, receivables = Firmenwert (equity value). **Vielfaches**: one, or several with their first day
  ("6; 2026-07-01: 6,5"). Which EBITDA:
  accounts.rules.companies.ebitda. **Zusätzlich zählen**: properties and tangible assets the business does not need – the others are in the multiple already.
A company with a corporation's legal form (GmbH, UG, AG) is never worth less than 0 by a method.
Unknown, never estimated (then nothing is booked and the participation account stays as it is): no proven EBITDA, no multiple for the day, an adjusted EBITDA of 0 or less, an account in another
currency, companies that hold one another in a circle.

### accounts.rules.companies.ebitda — EBITDA aus, Quelle und Bereinigungen
The EBITDA the multiple is applied to: of the last twelve finished months, or of the last finished fiscal year (with the month it ends in).
- **Quelle**: "automatisch" = the books (Steuer → Dateien) from the first twelve months on that their files prove with nothing left to check, before that the
  cash flow; or always "Buchhaltung" or "Cashflow". A value whose source changed since the last booking waits for approval.
- From the books: the newest such twelve months, up to 18 months old; debts and cash are those of the accounts today plus what the newest trial balance showed beyond the
  accounts on its own day.
- From the area's cash flow: income and expenses as paid, VAT included, wage tax and a car's tax among them; without taxes on income (Körperschaft-, Gewerbe-,
  Einkommensteuer) and their refunds, interest, investment income, contributions and withdrawals, changes in value.
- **Bereinigungen**: reason, amount (+ raises, − lowers EBITDA), einmalig (spread evenly over its months) / je Monat / je Jahr, from month to month (empty: goes on;
  einmalig: that month only), for both sources or for one only (what the books have right already must not be corrected again).
Unknown: books chosen without twelve proven months or older than 18 months; from the cash flow: fewer than twelve full months (an account that began with a balance counts
from the month after its first booking), a transaction without a category in the twelve months, a tax payment that does not say which tax ("Steuern" alone, its text silent
too). If a bank account was last fetched before a month was over, the twelve months end before that month (it says so); booked monthly, that month's end waits until it is
fetched and is then booked by itself.

### accounts.rules.companies.preview — Soll und Ist
The line under the participation account, today:
- **Soll**: what the participation account should show now = share × the company's value, "(= 49 % × X € Wert der Gesellschaft)"
  – the value is the sum of all balances of the company's accounts today (assets minus debts; partners' capital accounts count as
  debts; guarantees and "nicht bilanzieren" left out), or by the method chosen (accounts.rules.companies.value).
- "Wert unbekannt: …" instead of Soll: the chosen method gives no value today, and why.
- **Herleitung**: every step to the value, beside the page (drawer.value).
- **Ist**: the participation account's balance in MoneyMoney now.
- "✓ aktuell": nothing to book; else "N Buchungen offen": the bookings the rule would make (over the whole period from "Buchen ab",
  not only today; a click lists them). No separate difference is shown – the amounts are those bookings.
- "unbekannt: 05/2026, …": months whose value is not known (e.g. a portfolio without history) – skipped, nothing estimated.
Soll stays empty when a company account is in a foreign currency (value unknown).

### accounts.rules.mirrors — Kontenspiegel
Pairs of any two accounts showing the same thing from two sides (e.g. a capital account in the company and the user's claim on
it): every booking of one comes into the other with the opposite sign on the same day – a booking that stands for a bank payment
between the two areas (a transfer between their bank accounts, the counter IBAN naming the other) on the day its money came into
the other side's bank account (never a credit naming another of the user's accounts that paid the amount within those days;
of several of the amount: as many payments as can with a credit, then those naming the payment's account, then in their order;
each credit one payment's; a payment without IBAN may be any credit's of the amount that does not name another account of the
user's than the payer's area's); until then it waits (how long: below). Where the bank data leave open which credit
is whose (every explanation they allow looked at; of alike bookings only how many fall in each month counts), a mirrored booking
whose day differs between explanations is never booked by itself: it waits with "prüfen" and all its possible days (the true one
among them; chosen via ✎, at the Mac or an added iPhone; the others then held to it). In each explanation a booking stands on
the transfer whose day, sent or arrived, is nearest it (equally near: both possible); what is mirrored already stays as it is.
Assumed: payments from one account arrive in order – a credit naming the user's account belongs to a payment from there
already in, not a later one.
Where in an explanation a booking of a transfer it may belong to (or of that transfer's possible other end) may still be missing
on a bank account, a booking whose day is not certain waits instead of a question or booking it by itself on one of its days – at
most 5 days after the latest of them; then what the bank data give, or a question. Not certain either: a day no longer possible
should nothing more come (a credit naming another of the payer's accounts may still get its payment). What Kontor books itself
holds the rest to it in the same run. A payment naming the other account, or none,
whose money never showed counts as arrived after those 5 days (lost money would come back as a return): mirrored into the
receiving side on the original's day, the paying side on the payment's – not where a credit of the amount within its days can be its money (one booked more than 2 days before the
payment only possibly: then both are possible). Each pair is one row (accounts.rules.mirrors.row).

### accounts.rules.mirrors.row — Kontenspiegel-Zeile
One pair of the account mirror, a rule folded as a loan's (a new one open; one incomplete or wrong when saved opens). Its head:
"<Konto A> ⇄ <Konto B>" (an account with the name of another with its area; none chosen yet: "Neuer Kontenspiegel"), which way –
"in beide Richtungen" or "nur in <Konto> (das andere ist ein Bankkonto)" –, "N gespiegelt" (pairs already matched; a click lists
them: drawer.booked), then "✓ aktuell" or "N Buchungen offen" (what is still to mirror, waiting or to check; how:
accounts.rules.mirrors). Unfolded: Konto A and Konto B (each chosen by area, then account; which is which makes no difference),
"Buchen ab" (a day, or "alles" = every booking of both), "Kategorie" (of the mirrored bookings in MoneyMoney; none: without);
"Kontostände X € auseinander" (both ways only): the two balances in MoneyMoney, without value adjustments and with everything
still to mirror counted as booked (proposed, waiting, left for approval), do not add up to nothing – e.g. a start balance or a
booking before "Buchen ab" on one side only, or a mirrored booking turned down; a warning below names the two accounts and the
difference (not where a booking is already named twice, gone or changed).

### accounts.rules.counters — Gegenbuchungsregeln
Rules that propose the booking on the other side of a payment: every payment of the rule's accounts (bank or offline; one or several of one area) whose counter IBAN is
one of the rule's – in and out, or one way only – from "Buchen ab" on gets a proposal in an offline account: the opposite amount
on the payment's day, its text with "Gegenbuchung zu <Konto>" and the mark #kontor-gb-<payment>, the payment's counterparty, the
rule's category. Never booked by Kontor itself, also with "Vollautomatisch buchen" – each waits under Auto-Buchungen. A payment
has its counter booking by the mark, or where the target holds a booking of the opposite amount up to 7 days away without such a
mark (by hand, or mirrored there by an account mirror – the mirrors are planned first, also what they propose in the same run);
each such booking counts for one payment only. Each rule is one folded row (accounts.rules.counters.rule).

### accounts.rules.counters.rule — Gegenbuchungsregel
Folded: its name (empty: its accounts', joined by commas) → the target – accounts as MoneyMoney calls them now, also renamed since –, then "N gegengebucht" (payments that have their counter booking; a click lists those bookings:
drawer.booked) and "✓ aktuell" or "N Buchungen
offen" (proposed; a click lists them). Unfolded: Name (its name here and under Auto-Buchungen; empty: the accounts', shown grey), Konten (the area, then a pop-up beside it with a tick per
account of that area -- its value the ticked ones' names; another area unticks all; the rule applies to each ticked account), Gegen-IBANs (one per field;
typing into the last one adds the next, an emptied one goes, several pasted at once become one field each -- one per line, too;
spaces drop out and small letters become capitals as typed or pasted, as Kontor compares them), Zahlungen (Ein- und Ausgänge, nur
Eingänge, nur Ausgänge), Gegenbuchung in (offline accounts only), Buchen ab (a day, or "alles" = every payment read), Kategorie.
Gegen-IBANs: the arrow at a field's right, or ⌥↓ / ↓ in an empty field, lists your accounts with an IBAN under their area's name –
not the rule's own accounts, nor an IBAN another field holds – and puts the chosen one's IBAN into that field; an IBAN of one of your
accounts shows that account's name grey beside it.

## accounts.tax — Steuer
The basis of the tax overview (page Steuer), for all areas:
- **Vermietungs-Oberkategorie** (default "Vermietung"): the MoneyMoney category whose subcategories are the rental properties, each
  with its kinds below ("Vermietung › <Objekt> › <Art>") – the tax overview reads rent and costs per property from them.
- **Darlehen → Objekt**: one row per account with the position Verbindlichkeiten (its groups below); the property it finances, named
  as in the rental category – its interest then counts as that property's interest on debt (empty: the only property's, with several none's). "keine Darlehenskonten erkannt": no
  account with that position.
- **Kategorie → Steuerposition**: pairs of a category (or a parent category, for everything below it) and the tax position it
  counts as (e.g. "Sonderausgaben / Vorsorge") – for the main (private) area; a company's positions are its top-level
  categories.
Saved by itself with every change.

## accounts.vat — Umsatzsteuer-Voranmeldung
One row per company area (the private one files none): Voranmeldung – keine (default), monatlich, vierteljährlich; Versteuerung –
Soll (vereinbart; default: rent with a lease in Kontor by the lease, month by month – tax.vatrent –, any other sale in the month its
text names, else the month paid) or Ist (vereinnahmt: the month paid); "ab" (only for an area with a return, usually empty) = the
first month of this basis after a change: what was performed before it counts by the other one;
Fristverlängerung = Dauerfristverlängerung (due a month later). An area with a return gets the tab Steuer → Umsatzsteuer (tax.vat).
Saved by itself with every change.

## accounts.returns — Steuererklärungen
One row per area: who files its yearly tax returns – "nicht festgelegt" (default: no deadline is shown, the page Fristen & Termine
says so), "ich selbst" (31 July of the next year), "Steuerberater" (last day of February of the year after that) or "keine
nötig". Only the deadlines on Fristen & Termine follow from it (deadlines.list). Saved by itself with every change.

## accounts.vatrates — Umsatzsteuer je Kategorie
Every category of the payments of the areas set to file a return (all years), sales first, each with what it is for the return:
"Einnahme 19 %", "Einnahme 7 %", "Einnahme steuerfrei" (a sale without input tax deduction, Kz 48), "Ausgabe 19 %", "Ausgabe 7 %"
(input tax, Kz 66), "Grundstückskauf mit Option (§ 13b)" (the buyer owes the tax: the amount paid in Kz 73, 19 % of it in Kz 74 and
as input tax in Kz 67), "Sondervorauszahlung" (Kz 39 in the year's last return) or "ohne Umsatzsteuer" (in no figure). One payment
can have its own (its side panel, transactions.vat). Empty = Kontor's proposal, shown as "Vorschlag: <choice>": Einnahme or
Ausgabe by the sign of the sum of the category's payments (all years); no VAT for interest, loans, repayments, taxes, insurance,
Hausgeld, Rücklage, bank and other fees, court fees, wages, donations, public charges (Abwasser, Müll, Grundbesitzabgaben), the
partners' money, investment income (Kapitalerträge, Dividenden), a property's price (bought or sold) or deposit; 19 % for tax advice, notary, broker and management; 7 % for water; 19 % for the
rest. In a category that is only proposed as input tax, a payment to an authority (tax office, a court's or the federal cash office, land
registry) or one whose text names the land transfer tax (not a firm's or notary's bill about it) holds none: nothing to choose for it. A cash flow
position chosen for a category says nothing about VAT. The statement of the service charges
(Nebenkostenabrechnung) of a let property is always a sale, also where more went back to the tenant than came in (not a Heizkostenabrechnung: the metering service's bill, nor the company's own rent). A payment against its category's side is a refund or credit note. The tab Steuer → Umsatzsteuer notes how many are only
proposed. A category named "Sondervorauszahlung" with payments out is proposed as such; a purchase under § 13b is never proposed.
A category renamed in MoneyMoney keeps its choice; the same category counts alike in every area. Saved by itself with
every change.
