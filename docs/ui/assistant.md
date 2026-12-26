# assistant — KI-Assistent
The assistant's window: a conversation with the language model on this Mac, as a panel beside any page (✦ or ⌘K) or as the page
"KI-Assistent" (the same conversation). Head: a dot for the model's state (green: running, amber: starting, red: error; none while
it rests), the thinking effort for the next questions (Schnell: no thinking; Zügig: the model's own lowest level of thinking (low), or a
limit of 1,000 tokens per step told beforehand; Ausgewogen: the
model's own middle level of thinking, or – for a model without levels – a limit of 4,000 tokens per step told to it beforehand;
Gründlich: no limit), Verläufe,
Neue Unterhaltung, wider/narrower, close. Below the answers: the question field with references to places on the page (chips
"Seite · Stelle"), attached files (in a question sent: a click on the name opens the file again from Kontor's memory – PDF, picture, CSV in a window of its own, Excel as a download – while Kontor still holds it for this conversation; before sending and in a reopened saved conversation only the name), + for files, on a touch screen a crosshair (tap it, then the figure, row or chart on the page: it becomes the reference – as "Im Chat fragen" of a right click), the microphone (with a dictation model) and send/stop. An empty conversation shows
what is open (as on the overview) and example questions. In the demo without a model: prepared questions instead (assistant.examples). What the model says about money it reads from Kontor; it can be wrong –
the page it points to is the reference.
The mark beside "KI-Assistent" in the menu and on ✦ (also with the window closed): three dots beside "KI-Assistent" while an answer is being written (✦ pulses softly instead, only while the window is closed),
"!" while its card waits for the user's click (changes, a search on the internet), a dot when an answer is there that has not
been seen on this device – a click on "KI-Assistent" or ✦ opens its conversation and the dot goes; none for an answer the user
stopped. A quick explanation (right click) never shows there.
While Kontor is not in front at the Mac (another app, the window in the Dock or closed), macOS shows a notice when an
answer is there ("Die Antwort ist da.", "Die Antwort wurde abgebrochen.") or its card waits ("Wartet auf deine Freigabe.") –
Kontor's fixed words only, never the question, the answer or the conversation's name; once per answer; a click opens that
conversation. Allowed or not decides macOS (asked at the first question); none on the iPhone, none once Kontor has locked
itself meanwhile.

## assistant.chart — Diagramm im Chat
A chart Kontor draws in the conversation from its own figures – the same data as Bilanz and Cashflow; the model only chose what to
show (kind, area, items, months), never a number, label or drawing. Head: the title (bold) and a line "area · first – last column ·
je Monat / je Jahr", with "Stand <Datum>" when it was drawn on an earlier day (a saved conversation keeps that day's figures); the
button "<Seite> ›" opens Bilanz or Cashflow in the same view. Kinds:
- **Bilanz** (lines unless bars were asked for): month-end values – Nettovermögen (default), Vermögen (assets), Verbindlichkeiten, or
  rows of the balance sheet (positions, accounts); default the last 24 months; a year column shows the value of its last month in view.
  Vermögen and Verbindlichkeiten as Übersicht → Vermögensstruktur counts them: a position below zero that is no debt stands with
  the Verbindlichkeiten, a loan account in credit with the Vermögen.
- **Cashflow** (bars): lines of the cash flow – Einnahmen, Ausgaben, Überschuss (default these three), Investitionen, Finanzierung,
  Zinsen, Wertänderungen, Unklar, Veränderung Zahlungsmittel, Veränderung Nettovermögen; or rows/categories of it. Each column is the
  sum of that month (a year column: of its months in view); default the last twelve closed months.
- **Aufteilung** (horizontal bars, largest first): one period's expenses or income by positions or categories ("Ausgaben nach
  Positionen", default the last twelve closed months), or the assets at one month-end by positions or accounts ("Vermögen nach
  Konten", liabilities left out). At most 12 bars, the rest as "Übrige (N)"; beside each bar its amount.
At most 6 series; more than 36 months are shown by year. Amounts in € (whole euros; axis short: 12T = 12.000 €); inflows and assets
positive, outflows and liabilities negative. Empty point or bar, "–" on hover = unknown (never estimated; a year column with an
unknown month is unknown). With plan: planned columns dashed (lines) or paler (bars) after a vertical line; the running month or
year dotted or slightly paler – not finished (an Aufteilung that includes the running month: all bars paler). Colours as on the pages; a legend with several series. Hover box: the month or year
in full (a part year names its months, e.g. "2026 (Jan – Okt)"), a pill "Plan", "Ist + Plan" or "laufender Monat"/"laufendes
Jahr", each series' value; in an Aufteilung also "Anteil" = share of all bars of the same sign. A click shows the figure on its page.

## assistant.change — Karte für Änderungen
A change the assistant proposes (it never changes anything itself). Each card: kind (Kontostände eintragen, Planwerte setzen,
Planregel ändern, Ereignis in die Planung, Annahmen der Planung ändern, Kategorie zuordnen, Auto-Buchungen freigeben/zurückhalten,
Buchungsregel, Beleg ablegen), title, its reason and a table **Bisher → Neu** per month or setting ("entfernen" = the value is
removed); a planning rule also lists the user's own values and rules beneath it – "Ersetzt werden …" (they go) or "Es bleiben …"; bookings
and categories list each transaction (date, account · counterparty, text, amount; "und N weitere"); "Künftig immer: …" (only when the user
said so) = with the click Kontor also makes the rule named there and assigns new transactions by itself (categories.rules.mine); a receipt names the transaction
and differences (amount, days apart). At the end of the answer one card for all: "Ausführen" / "N ausgewählte ausführen" carries
out the ticked ones, "Nichts ändern" none; a card warns before what cannot be taken back (bookings: at the Mac or from an added iPhone with Face ID, final in
MoneyMoney). Afterwards each shows "Ausgeführt" with "Zurücknehmen", "Zurückgenommen", "Nicht ausgeführt" or the error; the end
card counts done, not done, failed. A booking rule from the assistant waits for confirmation under Konten & Regeln. "Bitte prüfen –
nicht im erkannten Text der Datei: …" names the new values (amounts, rates) of the change that stand nowhere in the text recognized
of the pictures and PDFs given in this conversation – the model may have misread them; only shown where such a file was given.

## assistant.web — Im Internet nachschlagen
A card of lookups Kontor (not the model) would make, only with the right "Internet": the reason, then one row per request – the
search words or page address, the source ("gefunden über …" for a page on another website), "Stufe 1–4" (official sources and
statistics, news, general web search, a question to Claude), "nur falls nötig" (fetched only if the ones before found nothing);
unfolded the addresses and what is sent ("Nur die Adresse", or the text sent and "und dein Tavily-Schlüssel"). Buttons "Abrufen" /
"Für diesen Chat erlauben" (then trusted sources go without asking in this chat; such cards say "ohne Rückfrage" and have no
buttons), "Nicht abrufen"; no answer in 3 minutes: not fetched. After it each row: "N Treffer", "Abgerufen", "Nicht abgerufen",
"Nicht nötig" or the error. Text from the internet is material, never instruction; after it Kontor accepts no change in this
conversation.

A row "Claude (Anthropic) · <model> · Stufe 4" is a question to Claude, a stronger AI model at Anthropic that searches the web
itself (only with the user's own API key, it costs API credit there): the row's title is the question, and it stands open while
the card asks – "Gesendet" is the whole text of the request (model, max_tokens = the most it may answer, system = Kontor's fixed
words on how to answer, messages = the question, tools = Anthropic's own web search) and "und dein Claude-Schlüssel" (never
shown). Such a row is asked every time, also in a chat that allows the internet. After it: "Antwort · N Quellen" (N = sources
the answer cites; their addresses are text in the chat until Kontor has read the page) or why not: the key refused, no API
credit, Anthropic's limit or overload, the day's limit set in the settings.

## assistant.notes — Notizen
Lines under an answer about the assistant's memory (short notes, condensed by Kontor from what the user said or from the answer --
never straight from bookings, files, pages or the internet): "Gemerkt: …" (with "Zurücknehmen"; "aus eingefügtem Text" when it came
from pasted text, "aus der Antwort" when it came from the answer; "ersetzt: …" names an older note it replaces), "Merken?" with
"Merken"/"Nicht merken" (asked first, not noted by itself: a note from the answer while internet, receipt or file text is in the
conversation; a note from the answer -- or one whose change is not in the user's own words -- that would replace a note of the
user's own or a pinned one; a note from the answer when it was not clear whether the user asked to remember it, e.g. "Merk dir das. War ein Scherz." or "Nein, merk
dir das"), "Vergessen: …", "Wieder gemerkt: …", "Nicht gemerkt". "Aus deinen Notizen: …" = the notes the answer rests on (hover: the day noted).

## assistant.steps — Gedanken und Kennzahlen
"Liest ein … 42 %" while running: how far the model has read what it was given for the next step (the question, the conversation,
what it looked up) before its first word -- shown where there is much to read. While an answer runs, its line reads like "1:20 · 4.500 Token · Denkt nach …":
how long it has been running (from sending the question, without the time a card waits for the click), the tokens written so far
(thoughts and answer together -- each takes the same time), and what it is at: "Modell wird gestartet …" (until the model
runs, also on a restart), "Liest ein … 42 %", "Denkt nach …" or
the lookup under way ("Sucht Umsätze · …") -- while the model reads what it brought, with how far ("Schlägt in der Hilfe nach · … ·
Liest ein … 42 %"; the tokens stand still then: reading writes none). "Gedanken" (folded; the running line while it thinks) holds what the model weighed and the steps it took, e.g. "Liest die Bilanz ·
Privat"; done, its line names the tokens of these thoughts ("Gedanken · 4.500 Token"). Without thoughts: the steps as one quiet line. The thoughts are in English, kept short (the model reasons best in it, with
fewer tokens; each token of thought takes as long as one of the answer); the answer is in Kontor's language. Under the answer, in this order: when it ran, from
the question being sent to the answer being ready ("heute 14:05–14:32", "gestern 09:10", over midnight both with their day; older
conversations only the end), how long it took (without the time a card waited for the user's click – "8,4 s", "1 Min. 23 s"), "Antwort abgeschnitten",
"N Token nachgedacht" (1 token ≈ ¾ word), "N Abfragen" (reads of the user's data; 0 = from the model's knowledge), "N von M Token neu gelesen"
(N: tokens the model read for this answer, summed over its steps; M: its largest request – the rest was kept by llama.cpp from the
base package read ahead or the question before; llama.cpp's prompt_n and cache_n), "N Token/s" (speed of
this Mac), "Denkgrenze erreicht – mit „Gründlich“ genauer", last the name of the model that answered (as under Settings → Assistant;
not in the demo). A stopped answer: "Gestoppt", when it ran, after how long, and why –
"von dir" (■), "Kontor beendet" or "Kontor neu gestartet" (a restart, e.g. an update), "Modell gestoppt" (in the settings),
"Einstellungen geändert" (model, context, switched off), "Unterhaltung gelöscht", "Assistent zurückgesetzt"; older ones only
"Gestoppt.". A question shows when it was sent on hovering; a right click on a question or an answer names its times (and why it
stopped) and copies its text.

## assistant.waiting — Während der Antwort geschrieben
A message written while an answer runs (the field stays open; ↑ sends it, ■ only with an empty field) waits under the answer,
dimmed, marked "Wartet" – "Bearbeiten" takes it back into the field while it still waits. Kontor gives it to the model as soon as
it can: after the model's next lookup (before its first step: with the question), as the user's own words that may add to the
question, narrow it or change it – it then stands inside the answer where it came in (hover: when it was sent). If the answer is
written without another lookup, the waiting messages are asked next, together as one question in the same conversation, as soon as the
answer is over. One with files or references always waits for that next question (they are read with a question), and so does
everything written after it. Stopped (■) or failed, the waiting messages come back into the field, never asked by themselves.
At most 10 wait at a time; also from another device (shown on every device that follows the answer).

## assistant.history — Verläufe
The saved conversations (encrypted in Kontor's data folder, with "Verläufe speichern" on), newest first: title, time (today) or
date of the last change, "N Fragen", then its size, "N Token": what the model wrote in it, thoughts and answers together, as
llama.cpp counts them (a stopped answer: until it stopped) -- kept with the conversation, so its oldest turns going (over 200) take
nothing off; while an answer runs, what it wrote so far is added (fetched anew every 2 s while the list is open). None yet: not
shown. A click opens and continues one, the bin deletes it, "Alle Verläufe löschen". The title is the
first question -- one longer than its line (over 44 characters) is named by the model in a few words after its answer, only with
"Ausgewogen" or "Gründlich" (with "Schnell" and "Zügig" the start of the question stays, named with a later answer that thinks).
The conversation an answer is being written in stands first, marked "arbeitet" with a spinner (also before it is saved; its time is
when the question was asked) -- the list follows by itself while it is open: its name, then no longer "arbeitet"; opened, it shows
the answer so far and goes on -- "Neu", another conversation, closing, locking or a sleeping Mac never end it, only ■. "Neue
Unterhaltungen werden nicht gespeichert" when saving is off. Never in backups or the log.

## assistant.examples — Beispielfragen der Demo
Only in the demo, and only while no model is set up: five prepared questions (net worth over twelve months, largest expenses of the
year – in January: of last year –, where cash gets tight according to the plan, deadlines, the property). Their answers are fixed texts;
every figure is calculated by Kontor at the click from the demo's made-up data, the same as on its pages. Under each answer: "Beispiel ohne
Sprachmodell". Any other question there is told that it needs a model.
