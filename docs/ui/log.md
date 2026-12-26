# log — Protokoll
First what Kontor did ("Aktionen", log.actions), then Kontor's log file kontor.log as plain text: what the service did – syncs and readings from MoneyMoney with their duration,
changes of settings, bookings, update steps, the assistant's lookups (only that one happened), every connection to the internet,
warnings and errors. It never holds passwords, IBANs, balances, amounts or search words. Reached from Einstellungen and the help; the assistant does not read it.

## log.tools — Anzeige und Diagnose
"Aktionen" (default) shows what Kontor did (log.actions); the others are the file: "Alles" (also details, level DEBUG), "Hinweise" (INFO and above), "Warnungen & Fehler" or "Internet" (only the
connections to the internet, the newest 2,000 of the whole file) choose which lines are shown;
"Aktualisieren" reads the file again. "Diagnosedatei (ohne Namen)" downloads status, configuration, the last run and the last 400 log
lines, account and area names replaced by Konto01, Bereich0 …; of the settings only the structure: names, addresses, notes as "…", amounts as "#", of a run only how many; "Diagnosedatei (mit Namen)" keeps
the names. Neither holds balances or passwords. "Im Finder zeigen" (only at the Mac) shows the file.

## log.actions — Aktionen
Everything Kontor did, the newest first: **Zeitpunkt**, **Aktion**, **Betrag** (bookings: the sum), **Anstoß** (what set it off). Actions:
"Kategorie eingetragen" (in MoneyMoney; the category, how many transactions – unfolded: date, name, account, amount of the first 25),
"Kategorie zurückgenommen" (the category taken away → what stands there again, or "ohne Kategorie"), "In MoneyMoney gebucht" (bookings the
booking rules made in offline accounts, one entry per currency), "Buchung von Hand" (each its own), "Kategorieregel bestätigt / eingeschaltet /
ausgeschaltet / läuft weiter / entfernt / zurückgenommen", and what else the assistant carried out after a click or remembered (its own log:
settings.assistant.changes; lookups in the internet only there; taken back: when). A category or booking confirmed on the assistant's card
stands here as what came of it in MoneyMoney, not a second time as a card. Anstoß: "Du" (a click in Kontor or on a card; for bookings:
approved), "Deine Regel „…“" (a category rule you confirmed), "Von selbst (Buchungsregeln)" (booking fully automatically, as set), "Kontor:
die Bereiche enthalten …" (a rule Kontor switched off because a backup or package put other accounts into its areas), "Du (Karte des
Assistenten)"; for notes of the memory where it came from ("In einer Unterhaltung", "Du, in den Einstellungen", "Du, beim Wiederherstellen").
Categories going on within ten minutes are one entry (its time: the last). Another currency than euro stands before the amount. A booking or
category MoneyMoney carried out only after Kontor had stopped waiting is noted at the sync that finds it there. Kept: the newest 500,
encrypted in the data folder, never in a backup; it begins with the version that brought it ("Protokoll neu begonnen": the file before it was
damaged and is set aside). Bookings and changes made in MoneyMoney itself are not listed.

## log.file — Datei
Where the file lies (Kontor's data folder, kontor.log). Not on the page, but true of the file: one file of at most 2 MB – when it
grows past that, the oldest entries are dropped; beside it service.err.log for crashes of the service.

## log.lines — Protokollzeilen
The newest 2,000 lines of the file, oldest first. Each line: date and time (Mac's local time, "2026-11-22 14:03:12"), level
(DEBUG, INFO, WARNING, ERROR), the part of Kontor that wrote it, the message (English). Warnings amber, errors red and bold,
details muted; lines of an error's traceback keep its level. Every connection to the internet is one line of its own (part
"kontor.net"), on a tinted background with a bar at its left in every view: method, host (a path only for fixed public
addresses such as GitHub and Hugging Face; "Let's Encrypt" for the certificate Tailscale fetches for the access from the
iPhone), what it was for (update check, update download, assistant: program and models, Kontor's own Python, names of securities
with how many ISINs, assistant lookup, question to Claude, price index, certificate), how it ended (HTTP status or "failed: …", a
failure is a warning; a download: how much came of how much, a break or a stop as a failure), size where known and seconds –
never what was searched, asked or sent. Kontor writes one for each connection, also one that failed or was not even started. "Noch keine Einträge." / "Nichts zu zeigen – keine Warnungen oder
Fehler." / "Keine Verbindung ins Internet im Protokoll." when nothing matches.
