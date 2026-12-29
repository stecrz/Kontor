# bookings — Auto-Buchungen
What the booking rules (loans, participations, account mirrors, counter bookings) want to book into the user's offline accounts in MoneyMoney and
what they have booked. The chip at the top right says which mode applies: "Mit Freigabe" (every booking waits here for the user's
approval) or "Vollautomatisch" (each sync books what is new since the last check; older ones still wait). "Freigeben (N)": N =
bookings ticked for booking. Every amount on this page is a booking into an offline account, signed as in that account: positive
raises its balance, negative lowers it (a debt is a negative balance, so a repayment is positive and interest negative). The
user's bank transactions are never changed here. Open, the page follows by itself: a sync that booked or found
something shows within seconds, before the figures of the other pages are calculated anew.

## bookings.list — Wartet auf Freigabe / Zuletzt geprüft
Heading "Wartet auf Freigabe N": N bookings from the last check wait for approval – not in MoneyMoney yet. Otherwise "Zuletzt
geprüft <date, time>": when the rules were last checked, with "· N gebucht" when that check wrote N bookings (none: no count –
what earlier checks or an approval booked stands under "Von Kontor angelegt"); the table then lists what it booked ("Keine
Buchungen nötig." when nothing). A red pill beside the heading: writing stopped with this error.
Columns: checkbox (only while waiting, at the Mac or on an added iPhone: ticked = booked on approval, unticked = left out this time and keeps
waiting); Datum = the booking date it gets (for loans editable; for a mirrored booking whose credit the bank data leave open, one of its possible days to choose via ✎ – see the note; a day
chosen holds the others, whose days are shown as recalculated for it; approved, it is booked only on the day shown); Konto = the offline account booked into, its area small below;
Art: "Rate (Tilgung)" = a loan payment found on the source account, booked onto the loan account as repayment (the payment with
reversed sign); "Zinsen" = one month's interest on the loan account (negative for a debt: it grows; positive for a receivable);
"Wertanpassung" = participation account: the difference between its target (share × the company's value) and its balance on
that day; "Kontenspiegel" = a booking of the source account copied with reversed sign (a payment between two areas: dated on
the day its money came into the other side's bank account); "Gegenbuchung" = a payment with one of a counter rule's IBANs booked
with reversed sign into the rule's offline account on the payment's day (e.g. a contribution into a capital account) – never
booked by Kontor on its own, also in "Vollautomatisch": it always waits here. Betrag = € with cents, green positive, red
negative; struck through when "entfällt". Last column: pencil (change) and ✕ (do not book – moves it to "Nicht gebucht").
Many of one loan or participation stand in one row that unfolds: bookings.list.group.
On the iPhone two lines instead of columns: text and amount; below day, account (its area only when another area has an account of
that name), kind and – while waiting – the category and where it lies. In an unfolded row the day and kind lead, the text stands below.
Leaving out or changing a booking moves every later balance of that account, so Kontor recalculates the list at once (nothing is
booked by that) and books exactly the amounts shown; if MoneyMoney changed meanwhile, it books nothing and shows the new ones.

### bookings.list.group — Zeile für mehrere Buchungen
Five or more bookings of one loan (repayment and interest) or value adjustments of one participation, from the same rule, stand in
one row that unfolds (triangle; a click anywhere on the row): Datum = the first and the last day, Konto = the account, which is not
repeated below, Betrag = the sum of what is ticked (nothing ticked: of all), Text = "N Buchungen" ("n von N Buchungen" when some are
unticked), beside it the sum per kind, below the rule · the categories they get. Its checkbox chooses or leaves out all of them (a
dash: some). It starts folded – unfolded when one of them is to be checked ("prüfen"). Mirrored and counter bookings always stand
alone: each is another payment.

### bookings.list.text — Text
The purpose the booking gets in MoneyMoney, shown without Kontor's mark (#kontor-…, added when booked). By default: repayment
"Annuität 01.10.2026 von <source account>" (kind of payment, its date); interest "Zinsen 10/2026 · 3 % p.a. auf 1.200.000,00 €"
(month, rate, base = the debt the interest is computed on: yearly model the debt on 31 Dec of the year before, monthly model the
debt at the end of the month before); value "Anteilswertanpassung: 40 % × 133.000,00 € (Wert <company>) = 53.200,00 €" (share ×
company value, "(Wert <company>, Substanzwert)" or "…, EBITDA-Multiplikator)" by a method chosen for it = the target balance – the amount booked is only the difference to the current balance); mirror "<original text> ·
gespiegelt von <account>"; counter booking "<payment's text> · Gegenbuchung zu <account the payment is on>". Grey line below: the rule's name · the category the booking
gets (in a row that unfolds: named in that row).
Tags: "geändert" = changed here, not booked yet; "angepasst" = amount recalculated because another booking was left out or changed
(the next value adjustment, for loans the later interest, makes up for it); "neu" = added by that recalculation (the difference that
would otherwise stay open); "älter" (fully automatic mode only) = dated before the last check – backdated, or proposed again
after it was deleted in MoneyMoney – or interest building on it: booked only with approval; "prüfen" = Kontor wants a look first, the line below says why
(a rule from the assistant or a backup not yet confirmed, a hand-entered booking that may be the counterpart of a mirror, or a
booking of the amount in a counter booking's target that belongs to no payment, up to 31 days away) –
starts unticked; "entfällt" = not needed any more with the selection (the balance is right already); "wartet" = interest waiting
for an unticked booking before it (it is computed from the balance before), comes back with it. A pale row: unticked or "entfällt".

## bookings.notes — Hinweise
Warnings of the last check, one per banner, in words with their own figures: e.g. no matching loan payment for 35 days or since a
date, a repayment of Kontor's whose payment is gone, interest booked twice or not matching the debt or rate any more (with the right
amounts per month), a company's value unknown (foreign currency), a balance after booking other than expected, MoneyMoney changed
meanwhile so nothing was booked, a category missing in MoneyMoney (booked without it), a rule that failed. Also, beginning with
"Kategorisieren:", category assignments that waited for this sync and were not entered: the transaction under that number is
another one in MoneyMoney by now or gone (named as the user saw it: name, day, amount), or the category no longer exists there
(named) – dropped, to be assigned again. These stay through every further sync until the user has opened Kategorisieren (which
shows them above its list as well) at the Mac or on an added iPhone that may change things; the first sync after that lets them go.
Below them, in blue, what needs nothing done, so no dot beside "Autobuchungen" in the sidebar: how many bookings of Kontor's the last
check found deleted in MoneyMoney (not proposed again: bookings.rejected), and what only waits – a mirrored booking that
waits until it is clear which transfer it belongs to ("wartet, bis klar ist, zu welcher Überweisung sie gehört … längstens bis
<day> …": a payment between two areas, mirrored on the day its money comes into the other bank account; a booking of a transfer it
may belong to may still be missing on one of the bank accounts – at most five days after the latest of them (a later booking of the
amount near it moves that day on); then the day the bank data give – a payment whose money never showed: on the receiving side the
original's day, on the paying side the payment's – or a question with the possible days – a booking by hand that may be its
counterpart waits with it).

## bookings.created — Von Kontor angelegt N
The bookings in MoneyMoney that carry Kontor's mark (bookings as Kontor makes them: no counterparty account, no booking text – not a
bank payment whose sender wrote such a mark into its text) – read from MoneyMoney at every sync; N = how many (the table shows the
first 300 in the order chosen). Many of one loan or participation stand in one row that unfolds, with their sum, as in the list
above. Sorted by booking day, newest first; the headings "Datum" and "Angelegt" sort by the other or turn the order round (kept on
this device). Sorted by "Angelegt", one row holds only bookings made in the same minute. Columns (on the iPhone two lines, without the
mark): Datum = the booking day; Angelegt = day and time Kontor wrote it into MoneyMoney ("–" = not known: made before Kontor kept it,
never guessed; the day alone where only that is known; in a row that unfolds the latest of them, "zuletzt" below when they differ; on the iPhone its bookings then name theirs after day and kind);
those of unknown time count as the oldest. Konto (area below), Art (from the mark), Betrag (as it stands in MoneyMoney now – a change made there counts), Text (purpose without the mark, else the counterparty), Markierung: #kontor-tx-<id>
= repayment for the payment with that MoneyMoney id; #kontor-zins-2026-10 = interest for that month; #kontor-wert-20261104-1 = value
adjustment of that day; #kontor-gk-<id> = mirror of the booking with that id; #kontor-gb-<id> = counter booking of the payment with that id.

## bookings.rejected — Nicht gebucht (N)
Bookings the user does not want: turned down (✕), or booked by Kontor and deleted by the user in MoneyMoney since (pill "in MoneyMoney
gelöscht": noticed at a sync, amount and day as last read there); newest first; N = how many (the table shows all turned down with ✕ and at least the newest 300 deleted). Kept in the
settings (so also in backups), never booked while listed; one that is in MoneyMoney again leaves the list by itself. Kontor itself can
delete nothing in MoneyMoney (its interface has no way to). A value adjustment deleted or turned down is not made up on its day: the
next one is that much larger, so the participation's value is right again. Columns: Datum, Konto (area below), Art, Betrag (€ as shown when rejected), text without mark with the rule's name
below, and "Wieder vorschlagen" (takes it off the list; if still needed it waits for approval again); with two or more deleted in
MoneyMoney, "Gelöschte wieder vorschlagen" above the table does so for all of these at once. A row the list showed only
after other bookings were left out ("neu") is kept as that recalculation showed it. An entry kept with its mark alone (rejected so
in earlier versions) is named by what the mark says: account, kind and – for a value adjustment – its day; its amount and text
stay empty (unknown, not estimated).
