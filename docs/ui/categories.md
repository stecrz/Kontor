# categories — Kategorisieren
Fills the gaps in the user's MoneyMoney categories: the categories are MoneyMoney's (Kontor has none of its own); what the user
assigns here Kontor writes into MoneyMoney's category field, after his click only (or by a rule he confirmed, categories.rules) – in the background, as soon as MoneyMoney can
be asked (it counts in Kontor at once; MoneyMoney closed: it waits and is written once it runs, see categories.written). Tabs:
"Offen (N)" =
booked bank-account transactions still needing a category (as of the last report: no category in MoneyMoney – its default
"Unkategorisiert" counts as none – and no assignment waiting; transfers between accounts of the same area and areas left out of
categorising not counted); "Auffällig (N)" = groups of transactions whose category makes no sense to Kontor (see categories.doubts) and payments that stand out (categories.doubts.payment);
"Regeln (N)" = number of rule proposals; "Konflikte (N)" only while there are; "Eingetragen" without a count
(what Kontor wrote and what still waits – no task). The link "Cashflow-Positionen" leads to where each category counts in the cash flow – nothing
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
Not shown when the filters leave no transaction. After an assignment the page counts on by itself; once the report has followed it
and pairs other bookings as transfers (one side given a category: the other side counts again – M and N change), the list is drawn
as the service has it (report and list name the transfers alike, categories.transfers); otherwise a new report brings only its figures.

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
The tag beside a suggestion; its tooltip: percentage and reasons. From 80 % "wahrscheinlich", from 60 % "möglich", else "unsicher";
only categories that exist in MoneyMoney. From the user's categories (MoneyMoney's and waiting ones), in the area where it has any:
- Counterparty (IBAN, else name), same direction: (k + 1) / (n + 2) for k of its n earlier transactions. Its categories differ: of
  those like this one (this amount; the same side of the amount that best splits them, "unter/ab X €", latest 2,000, sides
  1.5× apart; a word of this purpose) (k + p) / (n + 1), p = its share of its whole past; another category from 50 % stands
  against it. Only the other way: × 0.85.
- Counter-booking (transfer category): the opposite amount on another own account within 5 days, same currency, no category (70 % if
  the only one within 2 days, else 60 %) or a transfer one (85 %); the counter IBAN the user's: 60 %. Never: someone else's IBAN,
  two names, amount 0. PayPal (IBAN LU..751, PPLX…, name): on the user's PayPal account under any name; a tie 60 %, the closer wins.
- Words of others: naive Bayes over counterparties, all words of name and purpose (never the bank's words – SEPA, card –
  or months). Per category: how many other counterparties with the word have it (each once) against its share of all; those with
  the word and no category count half as the usual mix; each word weighs by how rare it is outside the category among all
  counterparties (a town, the bank: nothing). × 0.9. A reason ("„X“: k von n …") only where at least half of its counterparties
  have the category (a word in over 12 % of all: 80 %) and it doubles the odds; one such word: at most 55 %, none: 40 %.
- Known words (also with nothing assigned): REWE, Apotheke, Tankstelle, Gehalt … stand for a kind ("„REWE“ steht für
  Lebensmittel"); the category whose name says it: 50 % (40 % if several fit or only a parent); not one used only the other way;
  salary and refunds only for money coming in.
- Meaning (assistant on, "Zahlen und Umsätze lesen", its embeddings): the 5 most alike counterparties (≥ 0.5) vote, × 0.8.
- A word in a category's name: 45 % (40 % if another matches as well).
- Nothing else: the most common category of this direction in the area (never a transfer, saving or repayment) – its share, at
  most 50 %.
Combined: the best plus half of what is left times the second; another kind for another category from 50 % takes half of what
it has above 40 % ("Spricht auch für …"). Words only, and one word (however many kinds name it): at most 55 %, "unsicher".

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
one IBAN). The surest doubt first, at most 300. A group dealt with ("Behalten", "Übernehmen", "Eintragen") fades out at once and
the rows below move up; the counts in tab and note follow without the page being drawn anew (the figures are rebuilt in the
background; the list stays, only the tabs follow – a conflict that came of it shows "Konflikte").

### categories.doubts.payment — Zahlung, die auffällt
Above the categories, only while there are any (heading "Zahlungen"; the categories then under "Kategorien", left out when none is in
doubt): booked payments on the bank accounts of the areas ticked under "Offen" (all years, no period; no transfers between own
accounts) that stand out by fixed rules, the latest first, at most 50. The tab count adds them. The head line: the payee or
payer, grey its area (only with several) and account, at the right the kind, the amount (signed; grey for one that did not come)
and "Umsätze ▾" (date, account, purpose, amount of the payments it rests on; a click opens one). Kinds:
- "teurer": a payment every month (26–35 days apart, at least 4 in a row), quarter (3), half year (3) or year (2), always the same
  amount before (3 months, 2 quarters or half years, 1 year), is higher by at least 2 % and 12 € a year since at most 62 days:
  "X statt Y im Monat seit … – Z mehr im Jahr" (difference × payments a year).
- "doppelt?": the same amount (from 10 €) twice to the same payee with the same purpose or the same end-to-end reference, within
  7 days (21 with a number of at least five digits in the purpose, 1 without a purpose), from any of the accounts, the second at most
  62 days ago; not when two mandates, when it came back (a regular income of that amount is none coming back), when that was so with this payee before or it comes three times and more, two weeks apart at most.
- "ausgeblieben": a regular income (4 months, 3 of the others; usually from 50 €) whose next payment is late by more than 10 days
  (month), 21 (quarter), 30 (half year) or 45 (year) – counted to the day the account was last fetched, not to today – and for at most
  45 days after that; not when the same payer or the same amount came meanwhile, not the rent of a lease (properties: leases).
- "ungewöhnlich hoch": a payment of the last 31 days more than 3 times the highest to this payee in the two years before (at least 6)
  and at least 300 € more.
"In Ordnung" takes it away for good (categories.json: payment_ok) – a further rise or the next income that stays out is a new one.
Nothing is changed in MoneyMoney. Switched off: settings.reminders.

### categories.doubts.group — Auffällige Gegenpartei
The head line as in categories.open.group, without dates: bold the counterparty, grey accounts and IBAN; at the right, in columns
down the page, "N×" its doubted transactions with this category, their sum (signed) and "Umsätze ▾". Below, two lines, each
category named once, its choice (for all N) and how likely it is before it; one grid for all groups, so labels, buttons,
percentages and categories stand in one column each down the page (on the iPhone the label above).
"Deine Kategorie" – the category they have, in bold, its percentage in a red tag: what everything comparable gives it, under 10 %
(tooltip says so; "unter 1 %" below half a percent) – "Behalten" changes nothing in MoneyMoney and keeps them out of this list
while they keep this category (stored in categories.json: doubt_ok). "Kontors Vorschlag" – in bold, its percentage in the tag of
its level (green from 80 %, yellow from 60 %; tooltip: level, percentage and reasons, counted without these transactions; "über
99 %" above 99.5) – "Übernehmen" replaces the user's category in MoneyMoney with it, without a question (this tab is there for
it), in the background and only over exactly the category shown (MoneyMoney shows another one by then: a conflict, nothing
written); asked only where a change of the user's still waits for one of them (categories.written); "Andere …" after Kontor's
suggestion opens a third line, "Andere Kategorie", with a field for a category from MoneyMoney and "Eintragen" (the same). A
message only where something is not as usual (MoneyMoney not running: "… sobald MoneyMoney läuft"). "Umsätze ▾": date, account,
purpose, amount.

## categories.rules — Regeln
Proposals for rules, sorted by how many still-open transactions they would catch, at most 60; above them the user's own rules
(categories.rules.mine). The tab's number counts the proposals. The card "Keine Vorschläge": nothing qualifies yet.

### categories.rules.proposal — Vorschlag
Bold the category; "aus N Zuordnungen" = how many transactions of this counterparty the user assigned this category
in Kontor himself (written by Kontor or waiting; what a rule entered does not count) – at least 2; "trifft N Umsätze" = how many booked
transactions the expression for MoneyMoney would match; "N davon noch ohne Kategorie" = of those, how many have no category yet.
Proposed only if it matches no transaction of another category, the category exists in MoneyMoney, MoneyMoney did not categorise the
newest match itself (then a rule evidently exists) and no rule of the user's says it already.
"Automatisch eintragen" (held) makes it a rule Kontor runs itself – its line says what it matches: the start of the counterparty's
name, its account's last digits, words of the purpose, the direction, the areas the user had assigned it in; "N Umsätze" = what it
would enter right away (at most 50 shown). It is narrower than the expression for MoneyMoney. "Nur als Regel in MoneyMoney" = Kontor
offers no rule of its own: the names under one IBAN share nothing, it is a payment service (PayPal, Klarna …) and no word of the
purpose tells the shop apart, or only words that say nothing do ("Einkauf", "Rechnung"). What the page showed counts: grew the proposal
meanwhile, a message says so and it is shown anew.
The code is the rule in MoneyMoney's search syntax, to paste there instead: remote_account:"IBAN" (counterparty), name:"…" (start of
the name with *), purpose:"…" (words only this category's transactions have, when the counterparty also has other categories),
amount<0 / amount>0 (direction). "Erledigt" removes a proposal for good.

### categories.rules.mine — Deine Regeln
The rules the user confirmed. After every sync Kontor enters the rule's category in each booked transaction of a bank account that
matches it, lies in its areas and has no category – never over a category, never a transfer within an area (a payment between two
areas it does enter), each transaction at most once (taken back or emptied in MoneyMoney, it stays so – also one the user had given
its category himself). "N eingetragen" = how many of its entries stand under Eingetragen (opens them there), "N ausstehend" = waiting
for MoneyMoney. "Ausschalten" stops it at once, what still waits is dropped; tag "aus" = off. "Einschalten" (held) lets it run again;
"Dann eingetragen: N Umsätze" beside it = what it would enter right away (at most 50 shown).
"ruht" = the rule enters nothing: its category no longer exists in MoneyMoney (or twice), or a transaction it matches has another
category (shown under "N Umsätze") – "Weiterlaufen lassen" (held) makes those transactions exceptions, "Dann eingetragen" as above.
"Bei N Umsätzen will eine andere Regel eine andere Kategorie" = neither enters it there. ✕ deletes the rule, what it entered stays.
A category renamed or moved in MoneyMoney is followed. What another device asks for without Face ID (a sync, a check) runs no rule: the next sync at the Mac does, also when it finds nothing new.

## categories.conflicts — Konflikte
Transactions you assigned in Kontor while MoneyMoney could not be reached (locked, not running) and that you then categorised differently in MoneyMoney itself, before Kontor could enter yours: before each write Kontor reads MoneyMoney fresh and writes only over what it showed when you assigned (or what Kontor itself entered since). Newest first (at most
2,000 rows; "N Konflikte" = all). Columns: checkbox, Datum (booking date), Konto, Name (counterparty, purpose below), Betrag (€,
signed), In MoneyMoney (the category MoneyMoney shows, as last read; "ohne Kategorie" if none now), Deine Zuordnung (the category you
assigned in Kontor). "MoneyMoney behalten" drops your assignment; "Meine eintragen" writes yours into MoneyMoney in the background
(until then under Eingetragen, "ausstehend") – read fresh right before, only over exactly the category shown; changed there once
more, the row comes back with the new one. A conflict ends by itself
when MoneyMoney shows your category, when the transaction is no longer read, or when you assign it anew (the assistant's card
does not: a transaction in conflict is not open for it). The tab shows only while
there are conflicts; the overview names them under Offen. Assignments from the assistant's card never become a conflict: MoneyMoney's
category counts.

## categories.written — Eingetragen
(Bookings by hand not in MoneyMoney yet stand in a table of their own above: transactions.waiting.)
Every category Kontor wrote into MoneyMoney, newest first, and above them what still waits to be written (at most 2,000 rows;
"N Einträge" = Kontor's log; "· M ausstehend" = what waits, "– MoneyMoney läuft nicht" while it is closed). Columns: checkbox (only for
rows that can be taken back or withdrawn, at the Mac or on an added iPhone), "Eingetragen am" (date and time Kontor wrote it; for a
waiting one when the user decided), Datum (booking date of the
transaction; "–" if it is outside what Kontor reads), Konto, Name (counterparty), Betrag (€, signed), Vorher (the category before
Kontor's – "ohne Kategorie" if none), Eingetragen (the category Kontor wrote). A pale row with a tag cannot be taken back: "in
MoneyMoney geändert" = MoneyMoney now shows another category (it stays), or another transaction stands under that number by
now (Kontor entered the category for a transaction with this account, day, amount and name only); "nicht im Abgleich" = the
transaction is outside what Kontor reads; "Änderung ausstehend" = a newer change of the user's waits for it (the row above) –
only that one can be undone. Taking back gives MoneyMoney the category from before (none: "Unkategorisiert") – it waits like any
change and is written in the background, only while MoneyMoney still shows Kontor's category.

### categories.written.rule — Regel
Entered by a rule the user confirmed (categories.rules.mine), not by a click of his; the tooltip names the rule. Opened from a
rule, the list shows only its entries – the button with its name shows all again. Taken back like any other; no rule enters it again.
"Ausstehend" on one of a rule: written once MoneyMoney runs, only where it still shows no category there (never a conflict).

### categories.written.pending — ausstehend
A change of the user's that is not in MoneyMoney yet: MoneyMoney was closed or locked, or it is being written right now (the list
follows by itself while the page is open). Vorher = what MoneyMoney showed when the user decided – written only while it still
shows that (or what Kontor itself entered since), else a conflict; Eingetragen = what goes in ("ohne Kategorie" for a taking back
to none). It already counts in Kontor's figures. Several changes for one transaction before it is written: the newest counts, after
the question that names what MoneyMoney shows and what is planned. "Rückgängig" on such a row withdraws it – nothing changes in
MoneyMoney. Kept in categories.json (assignment, with "o"/"ou" = the category MoneyMoney showed and its id, "time", "undo").
