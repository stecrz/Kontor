# categories — Kategorisieren
Fills the gaps in the user's MoneyMoney categories: the categories are MoneyMoney's (Kontor has none of its own); what the user
assigns here Kontor writes into MoneyMoney's category field, after his click only. Four tabs, each with a count: "Offen (N)" =
booked bank-account transactions still needing a category (as of the last report: no category in MoneyMoney – its default
"Unkategorisiert" counts as none – and no assignment waiting; transfers between accounts of the same area and areas left out of
categorising not counted); "Auffällig (N)" = groups of transactions whose category makes no sense to Kontor (see categories.doubts);
"Regeln für MoneyMoney (N)" = number of rule proposals; "Eingetragen (N)" = number of categories Kontor
has written into MoneyMoney (its log). The link "Cashflow-Positionen" leads to where each category counts in the cash flow – nothing
on this page changes a figure except through the category written into MoneyMoney.

## categories.open — Offen
The transactions without a category, grouped by counterparty (by its IBAN, else its name, else the first words of the purpose), sorted by
the size of the group's sum (largest absolute sum first), at most 300 groups. Only transactions that need a category: booked (not
pending), on accounts with the position Zahlungsmittel, not Kontor's own bookings (a #kontor mark in a booking as Kontor makes
them: no counterparty account, no booking text – a mark in the text of a bank payment, which its sender wrote, does not count), not a transfer between two accounts
of the same area (counter IBAN of an own account in the same area, or paired with a counter-booking by the cash flow). Payments
between two of the user's areas do appear (a contribution, withdrawal, salary or rent needs a category).
Filters above the list, in one bar: three pop-up buttons, each showing what it holds – the areas (categories.areas; saved), the
period (categories.period; saved), the amount (categories.amount; this view only) –, then the level filter
(categories.levels). Below them one line: the progress (categories.progress) and, at its right, the button that takes the likely
suggestions at once. How many transactions are open under these filters: M − N of the progress line. A blue banner counts assignments made
from another device that wait to be written at the next sync at the Mac (they already count in Kontor; entered only while the
transaction still is the one assigned – same account, day, amount and name – and the category still exists in MoneyMoney
(renamed or moved there: followed by its id), else dropped and named). An orange banner per such note names what a sync dropped
that way (transaction as the user saw it, or the category gone) – the same text as under Auto-Buchungen → Hinweise; shown until
the first sync after this page was opened at the Mac or on an added iPhone that may change things (a device that only looks
leaves it standing). "Wahrscheinliche
übernehmen (N)": N = transactions of the groups the level filter shows, not deselected, whose own suggestion is "wahrscheinlich";
in the filter "Möglich" the button reads "Mögliche übernehmen (N)" and N also counts "möglich" ones; never "unsicher"
ones (no button in that filter). The card "Nichts offen" means no transaction matches; before Kontor has read MoneyMoney at
all the card says that instead ("Noch kein Lauf …").

### categories.levels — Wie wahrscheinlich die Vorschläge stimmen (Filter)
A segmented filter: "Alle (N)" = all groups (counterparties, not transactions), "Wahrscheinlich (N)", "Möglich (N)", "Unsicher (N)" =
groups whose level is that (a level without groups: its name alone, no "(0)") (a group's level is that of its least sure transaction; a group without any suggestion counts as
"Unsicher"). Too little room for all names (iPhone, many groups): the levels not chosen show only their coloured dot (green
"Wahrscheinlich", orange "Möglich", red "Unsicher") and their count, the chosen one its name too. Counted over all groups under the other filters, also beyond the 300 shown. Choosing one lists only those groups
(the 300 with the largest sums; then the note "Die N größten von M Gegenparteien"); "Keine … Vorschläge." when there are none.
"Wahrscheinlich" lists only groups whose every suggestion is "wahrscheinlich" – such suggestions in a mixed group count for "Wahrscheinliche übernehmen"
under "Alle".

### categories.areas — Bereiche zum Kategorisieren
A pop-up button (only with more than one area). On it: "Alle Bereiche" when every area is ticked, the area's name when one is, both
names when two are, else "N von M Bereichen". Its panel lists every area with a box: only ticked areas are listed and counted (the
tab, the sidebar's number, the overview's open points); the cash flow estimates the others' positions. Saved in the settings
(assign_without: the areas not ticked) at each change; at first the private ones. At least one stays ticked. "Alle auswählen"
(while not all are ticked) ticks every area.

### categories.amount — Betrag
A pop-up button, as under Umsätze & Belege: the amount with its sign von … bis (expenses below 0; both included; empty: no limit;
the wrong way round: swapped); Ausgaben sets bis to 0, Einnahmen von to 0, Alle clears both. On it: "Alle Beträge", "Ausgaben",
"Ausgaben ab N €", "Einnahmen N – M €", "Ab -N €" … Only transactions that fit are listed and counted in the progress line and the levels; this view
only – not saved, not in the sidebar's number or the tab's count.

### categories.period — Zeitraum
A pop-up button. On it: the year when the period is 1 January – 31 December of one year, "Alle Jahre" when both days are empty,
else the days ("01.03.2025 – 31.12.2025", "Ab 01.03.2025", "Bis 31.12.2025"). Its panel: the year buttons and the fields Von and Bis.
Which booking days Kategorisieren covers: from – to, both days included; an empty field is open (from: since the first
transaction; to: up to today and later). Saved in the settings (assign_from, assign_to) at each change and kept until the next.
Not chosen yet: the running year, 1 January – 31 December – it moves on to the new year by itself on 1 January. Buttons: the
running year and the year before (each fills 1 January – 31 December; a year chosen this way stays, also after the year turns),
"Alle" (both empty); a button is highlighted when the fields hold what it fills. Transactions outside the period are
neither listed nor counted: not here (the tab "Offen (N)", the progress bar), not in the number beside "Kategorisieren"
in the sidebar, not in the overview's open points (the sidebar number and the overview's "N Umsätze ohne Kategorie" are the
same count: ticked areas and this period, as of the last report). The cash flow keeps estimating their positions; nothing in
MoneyMoney changes. Replaces the former "Ignorieren vor" day (now the start of the period) and the year selection.

### categories.progress — Fortschritt (sicher zugeordnet / geschätzt)
Below the filters, the list's own line: a bar and "N von M Umsätzen sicher zugeordnet · P % des Betrags". M = the transactions under the same filters as the
list (ticked areas, the period, "ab … €"; only those that need a category: booked, on bank accounts, not Kontor's own
bookings, not a transfer between accounts of the same area). N = of them, those with a category – MoneyMoney's or assigned in Kontor and
waiting to be written; the cash flow counts these where their category says (surely placed). M − N = the open ones the list shows; the
cash flow estimates their position (by the user's earlier categories or by name and purpose). P = the share of the absolute amounts
(signs ignored) of the N in those of all M, in euros only (accounts in another currency count in N and M but add no amount); rounded
down and at most 99 % while anything is open. The bar's length is that share. Everything placed: "Alle M Umsätze sicher zugeordnet".
Not shown when the filters leave no transaction.

### categories.open.group — Gegenpartei (eine Gruppe)
One counterparty. Its head line: on the left the name, in bold (or the start of the purpose), and in grey the accounts its
transactions are in and its IBAN; at the right, each in a column down the page (one right edge for all groups): the dates, the tag,
the sum and "Umsätze ▾" (in a narrower window the accounts under the name; on the iPhone the name, tag and sum in the first line, the
accounts, IBAN and dates below with "Umsätze ▾" beside them). Tag "N×":
number of its open transactions; "n / N×" when only n of them are selected for assigning. Amount in € (green positive, red
negative): the sum of all its open transactions (all years matching the filters, inflows minus outflows) – not a monthly or yearly
value. Dates: first and last booking date of these transactions. A group of one transaction shows its purpose and MoneyMoney's
booking text as a tag.
The text field holds Kontor's suggestion when every transaction of the group has the same one. The coloured tag beside it is how
likely it is right: "wahrscheinlich" (green, at least 80 %), "möglich" (yellow, 60–80 %), "unsicher" (red, below – down
to a guess) – an estimate from the user's past, not a promise; for the group the level and percentage of its least likely transaction.
Its tooltip: "Wahrscheinlich – stimmt nach Kontors Erfahrung zu etwa P %" and the
reasons, strongest first. Tag "Vorschläge je Umsatz" (coloured like its least sure transaction): the transactions have different
suggestions (shown per transaction in the expanded list).
How sure: see categories.open.group.level. Kontor never applies a suggestion by itself. The button with the user's transfer category (only when the other side is an account
of another of the user's areas) assigns that category – for a contribution or withdrawal.

### categories.open.group.level — Wie wahrscheinlich ein Vorschlag stimmt
The tag beside a suggestion; its tooltip: percentage and reasons. How likely: Laplace's rule of succession (k + 1) / (n + 2) for k of n comparable earlier transactions with that category. Comparable,
from the user's own categories (MoneyMoney's and waiting assignments), in the transaction's area where it has any there: the same
counterparty (IBAN, else name) in the same direction – all of them, or those with exactly this amount, or those on the same side of
the amount that best splits its categories ("unter/ab X €"; only amounts in the transaction's currency, its latest 2,000, not for an
amount between the two sides), or those with a word of this purpose. Where all of its past has one category: (k + 1) / (n + 2) of
all of it. Where its categories differ: of the transactions like this one, (k + p) / (n + 1) with p = the category's share of its
whole past (that past counts as one more transaction); the likeliest of these, and one for another category from 50 % as a reason
against it ("Spricht auch für …"); none like this one: (k + 1) / (n + 2) of all of it. Only earlier payments the other way: × 0.85.
Counter-booking (-> transfer category): the opposite amount on another bank or hand-kept account within 5 days, same
currency, no category (70 % if the only one within 2 days, else 60 %) or a transfer one (85 %); or the counter IBAN is the
user's (60 %). Never: someone else's IBAN on either side, two different names, amount 0, paired by the cash flow. PayPal
(no IBAN there): a booking naming PayPal (IBAN LU..751, code PPLX…, name) finds it on the user's PayPal account under any name; a
tie there: 60 %, the closer one wins. A word of name or purpose that other counterparties had: k of n
counterparties (counted once each, at least 2, not this one) × 0.9. By meaning (assistant on, with "Zahlen und Umsätze lesen"
and its model for meaning; its embeddings, first 128 numbers): the 5 most alike other
counterparties with likeness ≥ 0.5 vote, × 0.8. A word in the name of one of the user's categories: 45 % (40 % if another category
matches as well). Nothing else: the most common category of income or spending (by cash flow position; never a transfer, saving or repayment) for this direction in the area – its share, at most 50 % (a guess). Two kinds of reasons for the
same category: the best plus half of what is left times the second; a reason of another kind for another category at 50 % or more
takes half of what it has above 40 % ("Spricht auch für …"). Levels: from 80 % "wahrscheinlich", from 60 % "möglich". Only categories
that exist in MoneyMoney are suggested.

### categories.open.group.tx — Umsätze einer Gegenpartei
The group's transactions (newest first, at most 300): checkbox (ticked = included when assigning), Datum (booking date), Konto,
Zweck (the transaction's own name in bold where it differs from the group's, the purpose, MoneyMoney's booking text as a tag),
Betrag (€, signed: negative = outflow), and – only when the group has no common suggestion – "Vorschlag": this transaction's
suggestion with a coloured dot for its level (green wahrscheinlich, yellow möglich, red unsicher; tooltip: percentage and reasons;
"–": none).

## categories.doubts — Auffällig
Booked bank-account transactions that have a category (MoneyMoney's or waiting) which makes no sense to Kontor – coarse outliers,
for the user to look at; nothing changes by itself. Same scope as "Offen" (areas ticked there, the period chosen there; a
transfer category on a booking the cash flow paired is never doubted). Tab count and note: N = groups (tab) / transactions (note).
Doubted when, as if the transaction had no category, (1) Kontor's suggestion for it – the same as under "Offen", without meaning –
is another category at least 60 % likely (at least 80 % where the counterparty has no past of its own and only a word other
counterparties had speaks), and (2) what is comparable gives the category it has under 10 %: (k + 0.5) / (n + 1) for k of n with it –
the base is all of the counterparty's past (none of 5 or more, one of 15, two of 25), else the word Kontor's suggestion rests on; a
smaller set (exactly this amount, a word of the purpose, a side of the split by amount, any word others had) counts only where it
has the category. Not doubted: a category Kontor gives some chance (30 % for B while it suggests A at 60 %), one whose name matches
a word of the transaction, a transfer category with a counter-booking, too little to compare. A group holds only what is alike:
the same counterparty IBAN and the same name (as Kontor compares names: case, digits and signs aside; without a name the start of
the purpose), category, Kontor's suggestion and currency – never by the IBAN alone (a payment service books for many shops under
one IBAN). The surest doubt first, at most 300. A group dealt with ("Behalten") fades out and the rows below move up; the
counts in tab and note follow without the page being drawn anew.

### categories.doubts.group — Auffällige Gegenpartei
The head line as in categories.open.group, without dates: bold the counterparty, grey accounts and IBAN; at the right, in columns
down the page, "N×" its doubted transactions with this category, their sum (signed) and "Umsätze ▾". Below, two lines, each
category named once, its choice (for all N) and how likely it is before it; one grid for all groups, so labels, buttons,
percentages and categories stand in one column each down the page (on the iPhone the label above).
"Deine Kategorie" – the category they have, in bold, its percentage in a red tag: what everything comparable gives it, under 10 %
(tooltip says so; "unter 1 %" below half a percent) – "Behalten" changes nothing in MoneyMoney and keeps them out of this list
while they keep this category (stored in categories.json: doubt_ok). "Kontors Vorschlag" – in bold, its percentage in the tag of
its level (green from 80 %, yellow from 60 %; tooltip: level, percentage and reasons, counted without these transactions; "über
99 %" above 99.5) – "Übernehmen" writes it into MoneyMoney, replacing the user's category only after the question every
replacement asks; "Andere …" after Kontor's suggestion opens a third line, "Andere Kategorie", with a field for a category from MoneyMoney and
"Eintragen" (same question). "Umsätze ▾": date, account, purpose, amount.

## categories.rules — Regeln für MoneyMoney
Proposed rules for MoneyMoney (Kontor cannot create rules there), sorted by how many still-open transactions they would catch, at
most 60. Each: bold the category; "aus N Zuordnungen" = how many transactions of this counterparty the user assigned this category
in Kontor (written by Kontor or waiting) – at least 2; "trifft N Umsätze" = how many booked transactions the rule would match;
"N davon noch ohne Kategorie" = of those, how many have no category yet. The code is the rule in MoneyMoney's search syntax:
remote_account:"IBAN" (counterparty), name:"…" (start of the name with *), purpose:"…" (words only this category's transactions
have, when the counterparty also has other categories), amount<0 / amount>0 (direction). Proposed only if it matches no
transaction of another category, the category exists in MoneyMoney, and MoneyMoney did not categorise the newest match itself
(then a rule evidently exists). "Erledigt" removes a proposal for good. The card "Keine Vorschläge": nothing qualifies yet.

## categories.conflicts — Konflikte
Transactions you assigned in Kontor while MoneyMoney could not be reached (locked, not running) and that you then categorised differently in MoneyMoney itself, before Kontor's next sync could enter yours. Newest first (at most
2,000 rows; "N Konflikte" = all). Columns: checkbox, Datum (booking date), Konto, Name (counterparty, purpose below), Betrag (€,
signed), In MoneyMoney (the category MoneyMoney shows, as last read; "ohne Kategorie" if none now), Deine Zuordnung (the category you
assigned in Kontor). "MoneyMoney behalten" drops your assignment; "Meine eintragen" writes yours into MoneyMoney – read fresh right
before, only over exactly the category shown; changed there once more, the row stays with the new one. A conflict ends by itself
when MoneyMoney shows your category, when the transaction is no longer read, or when you assign it anew (the assistant's card
does not: a transaction in conflict is not open for it). The tab shows only while
there are conflicts; the overview names them under Offen. Assignments from the assistant's card never become a conflict: MoneyMoney's
category counts.

## categories.written — Eingetragen
Every category Kontor wrote into MoneyMoney, newest first (at most 2,000 rows; "N Einträge" = all). Columns: checkbox (only for
rows that can be taken back, at the Mac or on an added iPhone), "Eingetragen am" (date and time Kontor wrote it), Datum (booking date of the
transaction; "–" if it is outside what Kontor reads), Konto, Name (counterparty), Betrag (€, signed), Vorher (the category before
Kontor's – "ohne Kategorie" if none), Eingetragen (the category Kontor wrote). A pale row with a tag cannot be taken back: "in
MoneyMoney geändert" = MoneyMoney now shows another category (it stays), or another transaction stands under that number by
now (Kontor entered the category for a transaction with this account, day, amount and name only); "nicht im Abgleich" = the
transaction is outside what Kontor reads. Taking back gives MoneyMoney the category from before (none: "Unkategorisiert").
