# settings — Einstellungen
How Kontor works – nothing here changes a figure (what decides the figures is under Konten & Regeln). Tabs: Allgemein,
MoneyMoney-Sync, Zugang, Belege, Data-Warehouse, KI-Assistent, Updates, Sichern & Zurücksetzen. What waits here carries the same mark on its tab as
beside "Einstellungen" in the sidebar: "!" on Updates (an update waits for approval), a dot on Updates (an update is there) or on
KI-Assistent (something newer for the assistant); a click on the mark in the sidebar opens that tab. The settings save themselves,
there is no save button for them. MoneyMoney-Sync, Zugang, Belege and Updates: a setting is saved as soon as it changes (a field left
or confirmed, a box ticked, a choice made), an error or a hint stands below the fields, and leaving the page saves what was just
typed. Allgemein and KI-Assistent: each choice takes effect at once, a text field there when it is left or confirmed. Saved with a
button of their own: the password (Zugang) and the keys for Tavily and Claude (KI-Assistent). Many
settings can be changed only directly at the Mac (elsewhere they are greyed out with "nur am Mac"). The assistant never reads or
changes this page.

## settings.general — Allgemein
- **Sprache · Language**: Deutsch or English for the interface, messages and the assistant's answers.
- **Erscheinungsbild**: Dunkel, Hell or Wie das System – for this device only.
- **Farbschema**: the colours of the interface, for this device only – Neutral (black and white, the default) or a scheme of two base
  colours and an accent: Flanell (charcoal, chalk white, platinum), Onyx (black, ivory, champagne), Kobalt (midnight blue, ice white,
  cobalt), Signal (matte black, graphite, signal yellow), Messing (navy, cream, brass), Wald (racing green, ivory, cognac), Bordeaux
  (bordeaux, ivory, gold); Onyx, Flanell, Messing, Wald and Bordeaux in old-money style (hairlines in the scheme's metal, solid
  surfaces, the chosen page marked by an edge on the left – in Onyx curved with its corners, its sidebar's section titles in
  champagne, in the dark a rule beside the sidebar that fades out at both ends), Onyx and Flanell the plain, nearly colourless ones; Onyx, Flanell and
  Bordeaux entirely matte: no light, no glass, no gradient, one hairline around cards, tables and charts. Each in light and dark,
  with a look of its own (light behind the page, glass, gradients on buttons, its own corners; the system's typeface everywhere;
  the bar on top has no ground of its own until the page scrolls under it). Each scheme has its own colours for the positions of the balance,
  the activities of the cash flow and the net worth's line (the colours named elsewhere in these notes are Neutral's); plus/minus
  (green/red) and warnings mean the same in every scheme. Printing is always light and neutral.
- **Als App**: Kontor in its own window with an icon in the Dock: at the Mac Kontor's own app ("Mac-App öffnen"; it is built on
  the Mac), in Chrome/Edge an install button, in Safari and on the iPhone the way to add it ("Zum Home-Bildschirm").
- **Zahl im Dock** (only inside the Mac app): the red number on Kontor's Dock icon – how many auto bookings wait for approval ("Wartende Auto-Buchungen", default) or none ("Aus"); for this Mac only.
- **Dienst** (only at the Mac, not in the demo): "Kontor beenden …" – after a question, the service ends once nothing is half done (a sync, categories being written to MoneyMoney, the report being built); the Mac app quits, the page shows "Kontor ist beendet". Until Kontor is opened again on this Mac (also after a restart of the Mac) only a small page waits at 127.0.0.1 and starts it (`standby.py`); no sync, no rule, no assistant, the data key not in memory, no access from other devices.

### settings.reminders — Hinweise unter „Offen“
What Kontor points out by itself under "Offen" in the overview and in an empty conversation with the assistant, each kind with its
switch (all on by default, saved at once, for every device). Fixed rules on Kontor's own figures, no model:
- **Umsatzsteuer**: VAT returns of every area that files them – "<Zeitraum> fällig am …" (the period has ended), "überfällig seit …"
  (past its day; only from the first return the user marked filed on – none ever marked: only the running one is named), "Zahlen
  für … seit der Abgabe geändert" (its figures moved since it was marked filed); several of a kind in one line with their number.
  "Zu N Ausgaben fehlt die Rechnung (X € Vorsteuer)" – input tax in those returns with no invoice in Kontor (tax.vatnotes), only for an
  area whose invoices are kept there. The line opens Steuer → Umsatzsteuer, that area and period.
- **Zinsbindung**: "Zinsbindung endet Mär 27: <Darlehen> · <Immobilie>" – a loan of a property's active calculation whose fixed rate
  ends in this month or the next twelve; not when it is paid off or the property sold by the end of that year.
- **Zahlungsmittel**: "Zahlungsmittel laut Planung unter null: Feb 27 (… €)" – the first of the next twelve plan months whose bank
  balance (of the area shown) is below zero at its end, with that balance; not when it is below zero already.
- **Zahlungen**: "3 Zahlungen fallen auf" (a single one: the payee and what about it) – payments that rose, were made twice, did not
  come in or are far higher than ever (all ticked areas; categories.doubts.payment). The line opens Kategorisieren → Auffällig;
  switched off, they are gone there too.
- **Dauerrechnung**: "Neue Dauerrechnung ab Jan 27: <Mieter>" – a lease whose last permanent invoice no longer holds (another rent,
  VAT or start), only in areas Kontor made one for before; the line opens the leases of that property.
- **Sicherheit** (settings.reminders.safety): wrong sign-ins, FileVault off, no backup, an unused iPhone that may make changes.

### settings.reminders.safety — Sicherheit unter „Offen“
Fixed rules (safety.py); what macOS did not answer is not said. All but the first only at the Mac:
- "N Fehlversuche bei der Anmeldung …, zuletzt …": five or more wrong passwords or refused iPhones in a row (less than a day
  between two), a line each for the Mac and for other devices, until "Das war ich" is clicked on Einstellungen → Zugang (settings.access.tries).
- "FileVault ist aus": macOS says the Mac's disk is not protected with the user's password; Kontor's own files are encrypted all the same.
- "Keine aktuelle Sicherung bekannt": Time Machine has no destination or leaves Kontor's data folder out, and Kontor knows of no
  own backup of the last six months (Sichern & Zurücksetzen; one made before Kontor kept its day is not known).
- "„<iPhone>“ darf noch ändern …": an added iPhone with "Ändern" ticked that signed in or confirmed nothing for 90 days.

## settings.moneymoney — MoneyMoney-Sync
The connection to MoneyMoney, how current the data is and when Kontor reads. Kontor reads through MoneyMoney's script
interface only while MoneyMoney runs and is unlocked; it never starts MoneyMoney.

### settings.moneymoney.connection — Verbindung
Two steps: "MoneyMoney läuft" (dot green: "Läuft und ist entsperrt."; amber: locked; grey: not running) and "Zugriff erlauben und
Konten lesen" – macOS asks once whether Kontor (python3) may control MoneyMoney (Automation); "Verbindung prüfen" reads accounts
and categories (progress bar). Once connected the section is folded ("MoneyMoney verbunden, Konten gelesen").

### settings.moneymoney.sync — Datenstand
Cards (whether MoneyMoney runs: under Verbindung and in the sidebar; while it does not, Kontor works with the last data read): **Banken →
MoneyMoney** (the newest fetch from the banks in MoneyMoney – started in MoneyMoney, by hand or its schedule), **MoneyMoney →
Kontor** (when Kontor last read; automatic after new data in MoneyMoney and every N minutes, or off), **Regeln zuletzt angewendet** (with booking rules). Buttons:
"Jetzt synchronisieren" (as "Sync" in the sidebar: reads all transactions again – older ones changed in MoneyMoney too –, applies
the rules, updates every page). Below: when everything was last read.
Banners: accounts more than a day behind the newest bank fetch (e.g. a TAN needed); MoneyMoney ran but Kontor could not read.

### settings.moneymoney.schedule — Abgleich
- **Automatischer Abgleich**: on/off – only while MoneyMoney runs and is unlocked. On: Kontor looks at MoneyMoney's account list
  every 30 s and reads soon after a balance or fetch time changed (at once when all accounts are fetched or Kontor comes to the
  front, else 30 s after the last new state); Kontor coming to the front at the Mac more than a minute after the last read: a
  sync regardless (what changes no balance – a category changed in MoneyMoney – is there when the user looks); every N minutes
  (default 30; at least 5) a sync regardless – it brings what changes no balance and the new day for the booking rules. Off:
  only "Sync" reads; the bottom left says "Automatischer Abgleich ist aus".
- **Alles neu lesen**: every N days (default 30) a complete reading; an automatic sync reads the last 30 days and takes older
  transactions from the last complete reading (it reads everything at once when a balance does not fit); "Sync" always reads
  everything. MoneyMoney answering nothing for too many transactions at once: read in pieces (halves, down to a month).
- **Umsätze lesen**: the last N months (0 = all, recommended) – applies to every page (history, cash flow, planning, tax).

## settings.access — Zugang
Who can open Kontor and how. Kontor listens only on this Mac (127.0.0.1) and, if switched on, in the user's private Tailscale
network – never the open network. Data opens only after signing in.

### settings.access.tries — Fehlversuche bei der Anmeldung
Only when there were some: how many wrong passwords or refused iPhones in a row (five or more; that many lock the address for five
minutes) and when the last one was – a line each for the Mac and for other devices: signing in at the Mac says nothing about tries from
elsewhere. "Das war ich" takes away those shown; later ones are told anew. Tries before the first sign-in since Kontor started are
only in memory: ended before anyone signs in, they are not known any more.

### settings.access.mac — Am Mac
- **Automatische Sperre**: after N minutes without activity (default 15) Kontor locks; signing in again opens it. Activity is
  only what you do in Kontor -- a running answer of the assistant is none: it goes on locked and is back after signing in.
- **Touch ID**: sign in at the Mac with Touch ID (or Apple Watch) instead of the password; on an added iPhone Face ID instead.
- **Erweitert: Adresse, Port, Zertifikat**: address (127.0.0.1 or a Tailscale address 100.x.y.z), port (default 8765), TLS
  certificate and key for https. Saving restarts Kontor under the new address.
- **Passwort**: change Kontor's password (old and new; with Touch ID the old field may stay empty).

### settings.access.iphone — Zugriff vom iPhone
Off: reachable only at this Mac. On: reachable on the user's devices in the Tailscale network at the address shown, with "Wer"
(who may sign in: added iPhones with Face ID, or also Kontor's password; Tailscale account and devices), "Wo" (from anywhere,
no open port), "Was" (only view while no device has "Ändern" ticked; else: ticked devices may change things, each change with Face ID), "Verschlüsselung" (certificate valid until …). Setting up: five
steps (Tailscale on Mac and iPhone, MagicDNS and HTTPS certificates, "Zugriff einschalten", open and add to the Home screen).
"Absichern (empfohlen)": a Tailscale access rule so that only Kontor's port is reachable on this Mac, with a check of the
current state; below it, read from Tailscale (Kontor changes nothing there): whether Tailnet Lock is on (new devices only
with the user's signature). In red at the top of this part while "tailscale serve" or Funnel passes Kontor's port on (requests
would seem to come from the Mac itself, or from the internet): sign-in and what stays at the Mac are locked on the Mac until
it is switched off – the command is named; every session signed in at the Mac ended when it was found. Only forwarding to
this Mac counts; Tailscale not running passes nothing on. Who may change things is set per device only (the tick "Ändern" under Geräte) – there is no switch for all:
a ticked device may do what the Mac can, each change confirmed with Face ID; access and devices, updates, setting up the
assistant, loading a backup, reset, password and data key stay Mac-only. The order: state, Geräte, then **Anmeldung unterwegs**: "Nur mit
Face ID hinzugefügter iPhones" (default once one is added; it stays on when the last iPhone is removed, and set by hand it holds as set, also with no iPhone added any more --
shown ticked then with "Kein iPhone hinzugefügt: Unterwegs meldet sich so niemand an."; the password then opens the data from the iPhone only once after
the Mac restarted -- also while the access runs without a certificate: no password signs in from elsewhere then; the Mac can always
switch it off, and switch it on only while an iPhone is added). **Offline-Ansicht**: the iPhone app may keep the data last loaded and show it read-only when the Mac is
not reachable. "Absichern" comes last. Could the state of Tailscale and of the access not be read, this part shows why in red with "Erneut prüfen"
instead of a state (never "off" by guess).

### settings.access.devices — Geräte
Only at the Mac. The iPhones added, each with its own passkey (Face ID): name typed when it was added, "Hinzugefügt" (date and
time), "Zuletzt" (last sign-in or confirmed change; "–" never), "Ändern" (ticked: this iPhone may change things, each change with
Face ID; not ticked -- as every newly added iPhone --: it only views), a mark "andere Adresse" when it was added for an earlier address of the Mac (its Face
ID no longer works there), "Entfernen" (signed out at once, also a demo it opened; its passkey no longer works). A red note
when the list was damaged and set aside (file name; until iPhones are added again nobody signs in remotely).
"Gerät hinzufügen" (only with https) shows a QR code of a one-time link (valid 10 minutes, the minutes left shown; a new link
or locking Kontor at the Mac ends it); the iPhone added with it only views until "Ändern" is ticked in the list.

## settings.receipts — Belege
- **Belegordner**: where receipt files are stored as ordinary files (default ~/Documents/Kontor-Belege; may be in iCloud Drive);
  created with the first receipt.
- **Unterordner-Muster**: subfolders by placeholders {year}, {month}, {entity} (area name), {account}, e.g. "{year}/{entity}".
Receipts are linked to transactions only in Kontor; MoneyMoney gets no reference.

### settings.receipts.auto — E-Rechnungen automatisch zuordnen
A rule the user switches on once (held button "Einschalten", off by default). Off: the table lists the electronic invoices (XRechnung .xml,
ZUGFeRD/Factur-X PDF) in the receipt folder that certainly fit exactly one transaction right now and would be linked. On: "N E-Rechnungen
selbst verknüpft" and the table of those, each with "Lösen" (link removed, file stays, never linked by itself again). Certain means: the invoice adds
up, a PDF's page agrees with its data, its number is in the purpose, the amount fits to the cent (or less its discount), the issuer fits by IBAN or
name, the transaction is booked, not before the invoice date, and has no receipt yet – and no second transaction of that issuer or over that amount has this number (nor did the money go to another IBAN than the invoice names; a number that is also a date or a month, 2026-12, is never certain). "Kontor liest noch
N Dateien": files in the folder not read yet. "Erst nach dem nächsten Abgleich möglich": no finished report of the current state yet.

## settings.warehouse — Data-Warehouse
Fetching the companies' trial balances from the user's own data warehouse (Google BigQuery) instead of loading a file each month. Off until
set up; only at the Mac (elsewhere one sentence says so), not in the demo. "Schlüssel des Dienstkontos" = the JSON key of a Google service account
that may only read; once taken, its address stands there with "Entfernen" (deletes key and settings; lists already fetched stay). Projekt, Datensatz,
Region = where the view kontor_salden lies. "Abruf eingeschaltet" can be ticked once these are filled in; then: Abrufen (täglich, wöchentlich, nur von
Hand), "Monat übernehmen" (how many days after its end a month is taken, 40 as it comes: before that costs are missing), "Ab Jahr" (empty: January
two years back), "Kostengrenze je Abfrage" (the most data one query may read; Google does not run a larger one).

### settings.warehouse.last — Letzter Abruf
When Kontor last fetched and how many months were new or changed and unchanged (counted per company), or "fehlgeschlagen" with the reason and when it
last succeeded: those figures still apply. Below, per company, what was not taken and why (month, account, what does not add up), or which months the
warehouse no longer has. "Jetzt abrufen" fetches at once.

### settings.warehouse.companies — Gesellschaften
Each company in Kontor (areas that are not private) with the one it is in the data warehouse, chosen from the marks the last fetch found there. Only
assigned companies are fetched; each mark belongs to one company at most. Assigning another one removes the lists fetched of the one before.

## settings.assistant — KI-Assistent
The language model on this Mac: program, models, operation, memory and rights. Only at the Mac; settings take effect at once.
"KI-Assistent verwenden" switches it on (then the ✦ button and the menu entry appear).

### settings.assistant.program — Programm
llama.cpp, the free program that runs the models on this Mac: installed version and date, "Installieren", "Aktualisieren" (a
newer version is shown), "Entfernen". Loaded from GitHub only on a click; a progress bar with size, speed and time left.

### settings.assistant.models — Modell für Antworten
The models that answer, from Hugging Face, one chosen for all answers (the thinking effort is picked per question in the chat), in groups by what each is for: "Für Zahlen, Dokumente und Recherche"
(reads long documents and figures most reliably, answers more slowly), "Für kurze Fragen – flotter, weniger genau" (about four times as fast,
less reliable with long documents), "Nur für einfache Fragen" (small models often guess instead of saying that they do
not know), "Für einen stärkeren Rechner" (a larger model for a machine with far more memory, never suggested), "Andere Modelle"
(what the user loaded himself: any GGUF file by "provider/name", "Dateien zeigen" – a model in several files is one entry, "… Dateien").
Per model: its
name (hover: repository and file), one line on what it is good at, then maker, licence (hover: what it allows), file size ("ca."
before it is loaded), the memory from which it runs well ("ab … GB Arbeitsspeicher") and how it sits in this Mac's memory:
"läuft gut auf diesem Mac", "läuft knapp auf diesem Mac" (runs, needs most of the memory), "zu groß für diesen Mac" – or, not
loaded yet, "braucht einen Mac mit mindestens … GB Arbeitsspeicher": such a model cannot be loaded. "empfohlen": the most thorough
model that runs well on this Mac (right answers before speed); none on a Mac where only the small ones run. Kontor never changes
the model in use by itself. Marks "geladen", "neuere Datei", "angefangen · … GB" (a download that did not arrive whole: what is on
this Mac of it; "Weiter laden" goes on, "Verwerfen" removes it); the dot chooses the model in use; "Laden", "Aktualisieren", "Löschen".

### settings.assistant.quick — Kurz erklären
Which model answers "Kurz erklären" (right click on a place: two sentences in a small box). Model: "Wie
im Chat" (the model for answers; the default) or a second model loaded on this Mac – offered only where it fits into memory
together with the model for answers (with 32 GB not two large ones). A second model runs beside the model for answers (started and
ended with it, without its picture part, with the smallest context): a quick explanation then comes at once, also while the chat
answers, and the chat keeps what it has read. No thinking effort to choose: it always answers at the fastest (Schnell, no
thinking) – more effort only in the chat ("Im Chat weiterfragen"). Shown once a model for answers is loaded; a second model that does
not start says so below.

### settings.assistant.dictation — Modell zum Diktieren
A second, small model that only turns speech into text (accurate – "empfohlen" – or smaller); per model, as for the answering
models, maker, licence and file size ("ca." before it is loaded; hover on the name: repository and file); the dot chooses it. "Diktiermodell starten": with the
assistant (ready at once, uses 1–3 GB memory) or on the click on the microphone. "Mikrofonfilter": the Mac's echo and noise filter
on (about two seconds until it hears after a pause) or off (hears at once). Below: whether the microphone is allowed.

### settings.assistant.meaning — Suche nach Bedeutung
A third, small model (shown with maker, licence and file size) that writes nothing but compares texts: notes, help and transactions are then found by meaning too
("Ferien" finds "Urlaub"). It starts and ends with the answering model. While texts get their embeddings in the background (after the
first question, for thousands of transactions a while), a grey line under it says how many were made and, for help and transactions,
about how many are left. While more than 500 are left (the first time, a new model) it runs at half speed -- batches for about 8
seconds, then a pause as long; the graphics chip works half the time, the fans may be heard --, and the sidebar shows a line too
("Suche nach Bedeutung · 25 %", on hover why the Mac is busy); else, and while an answer runs, throttled (after each batch a pause
twice as long). "Stoppen" under Betrieb ends it until the next question or "Starten". "Pausieren" beside the line ends it after the
batch under way until "Fortsetzen" -- also across a restart of Kontor; the line then says "Pausiert" with how far it came (after a
restart only "Pausiert."), and "Fortsetzen" counts on from there. Meanwhile questions still use what is searchable by meaning; the
rest (and anything new) is found by words only.

### settings.assistant.updates — Aktualisierung und Ablage
**Automatisch prüfen**: how often Kontor asks GitHub and Hugging Face for a newer llama.cpp or newer files of the models loaded –
täglich (default), wöchentlich, monatlich, nie; nothing of the user is sent. **Automatisch laden** (default on): what was found is
loaded by itself once the assistant was not used for 10 minutes, only in the strict sandbox; of llama.cpp only a build out for two
days, never an older one; a new build that does not start the model gives way to the one before. "Zuletzt geprüft", "Jetzt prüfen",
"Alles aktualisieren" (loads what was found, one after another). **Ablage**: the folder of program and models and "Frei auf dem
Mac … · Arbeitsspeicher …".

### settings.assistant.operation — Betrieb
- **Zustand**: gestoppt, startet …, läuft or Fehler; "abgeschirmt" when it runs in macOS's strict sandbox (no network at all – no internet and none inside this Mac either: Kontor
  talks to the model over one file in the model's own temporary folder –, no other
  programs, cannot read Kontor's or MoneyMoney's data); speed of the last answer (tokens per second); "Starten"/"Stoppen".
- **Auslastung** (only while the model runs; key `settings.assistant.load`): see below.
- **Kontext**: how much the model keeps in view at once (Automatisch by the Mac's memory, or 16–128 K tokens).
- **Beenden bei Leerlauf**: the model ends after 5, 10, 30 (default) or 60 minutes without a question, or never ("nie – läuft immer": started by Kontor right after the sign-in and after every restart, running as long as Kontor's service runs, whether the Mac app is open or not; after "Stoppen" off until the next question).
- **Verläufe speichern** (default on): conversations kept encrypted to open again under "Verläufe"; number and size; "Ältere als ein
  Jahr löschen", "Alle Verläufe löschen".
- **Abschirmung von macOS**: Streng (recommended: no internet and no network inside this Mac, no other programs, reads only its
  own folder – so neither Kontor's nor MoneyMoney's data), Einfach (still without any network, Kontor's folders closed) or Aus –
  only the user can weaken it, Kontor never does.

### settings.assistant.load — Auslastung
What the assistant's running models take of this Mac right now – the model for answers and, while they run, the ones for dictating
and for finding by meaning –, three small line charts over the last two minutes (newest on the right, one point every two seconds; a gap
where nothing was measured – the chart out of view, the page away or the window hidden). Measured only while this is in view, with
macOS's own tools (ps, ioreg), never in the background.
- **Prozessor**: the models' CPU time between two measurements over the time between, as a share of the whole processor – all cores
  together, 0–100 % (the Mac's Activity Monitor counts per core, up to cores × 100 %). "–": the first measurement, nothing to compare
  with yet. On a Mac the model computes mostly on the graphics chip, so this stays low even while it answers.
- **Grafikchip**: how busy the whole graphics chip is, in percent, as macOS counts it – all programs together, not the model alone;
  while the model answers it is almost all the model. "unbekannt": macOS names no such figure.
- **Arbeitsspeicher**: memory the model processes hold (resident, with the model file loaded into memory), in GB; the chart's height is
  the Mac's whole memory.

### settings.assistant.memory — Gedächtnis
"Gedächtnis verwenden" (default on) and the notes the assistant keeps -- short, condensed from what the user said or from its
answers: number, pinned ones, progress of the search by meaning. Add a note by hand, search the notes (the search field only once there is a note), and per note its date and how
it came about ("in einer Unterhaltung gesagt", "aus einer Antwort des Assistenten", "in den Einstellungen notiert", "aus einer Sicherung", "importiert" -- a note from an answer that came back from a backup or a file says both; "immer dabei" = goes with every question), pin, change, forget; "Alles vergessen". Never passwords, PINs, TANs or keys.
On an added iPhone (while the assistant may answer from there) the same list without the switch, "Exportieren" and "Importieren"; every change
asks for Face ID, and an iPhone that may only look sees the notes without buttons.
"Exportieren": all notes that count as one file in an open format, not encrypted – on top a Markdown list to read (per note its
day, where it came from, whether it is pinned, what it replaced), under it the same as JSON for programs (format `kontor-memory`:
the format's version, the time of the export, Kontor's version; per note `text`, `created`, `origin` -- chat, answer, pasted, manual, backup, import --, `pinned`, `replaces`).
"Importieren …": such a file, or a plain text or Markdown list with one note per line (from another system). Kontor checks the
whole file first, shows the notes it would bring and takes all of it or nothing: a note that is empty, longer than a note may be
or holds a credential refuses the file, named by its line or number. What comes in is marked "importiert", is never pinned and
replaces nothing that was there; notes remembered already are left out. The log of changes says how many notes, never what.
"Import zurücknehmen" (shown while there is an import with notes as they came): removes the notes of the latest import that were
not changed, pinned or replaced since – with the earlier wordings it brought for them; the rest stays and is counted.

### settings.assistant.rights — Was der KI-Assistent darf
Each right on its own: **Lesen** (the user's figures, transactions and the page in view; the help always), **Zeigen** (open
pages, filter transactions, highlight places, show charts), **Ändern** – each change only after the user's click on its card: enter
balances and plan values, assign categories in MoneyMoney (only transactions without one), approve or hold back waiting
auto-bookings, create and change booking rules, file receipts given in the chat; **Von wo**: also from the iPhone (default off);
**Internet** (default off): look things up, read only, per chat after a click – with the optional Tavily key, the sources trusted
without asking ("Ohne Rückfrage") and further websites. **Claude-Schlüssel (optional)**: the user's own API key of Anthropic for
questions to Claude (tier 4), typed once and never shown again – "Gespeichert · heute N von M Anfragen" counts today's questions
against the day's limit; with a key **Claude-Modell** (Opus 5.6, Sonnet 5.6 or Fable 5.2: which model answers; "Anderes…": another one by its id, such as
a newer one once Anthropic switched these off) and
**Claude-Anfragen je Tag** (the most questions that go out in a day, default 20). Claude is never among "Ohne Rückfrage": every
question is asked on a card. Below the rights, "Nie": settings, access, updates, transfers, itself – no right opens these.

### settings.assistant.changes — Protokoll der Änderungen und Abrufe
Folded table of everything the assistant changed after a click, every internet lookup and every change of the memory, newest
first: **Zeitpunkt**, **Änderung** (kind, title, each row before and after as on the card), **Begründung**, **Stand** (done, taken
back, final, failed; lookups: fetched or the number of results). A question to Claude: the question, the model, and of its answer
only figures – "N Token ein · M aus" (tokens Anthropic counted for the request and for the answer: what it cost) and how many web
searches it made; never the answer. At most 500 entries per kind; never in backups.

## settings.updates — Updates
Cards **Installiert** (version and date of the running code; an update writes VERSION only after every other file, so it is
always complete) and **Verfügbar** (the newest version on GitHub: VERSION in the commit main is at right now, so also right
after a push; never lower than installed; "neuer als installiert", "Kontor ist aktuell" or "wartet auf Freigabe") with when
it was checked. "Jetzt prüfen"; "Update installieren und Dienst neu starten"
(only at the Mac, only after a click). If the new files reach beyond the program (network, other programs, loaded code,
addresses, shields, Kontor's own Python, the check itself), each finding is judged: "can be a risk" (a new way out, a loosened shield, a file that
arrives unread, the check changed, any change to the three files of Kontor's own Python; amber triangle), "existing way changed" (what goes out over a way Kontor already uses is
put together differently; one entry per way, grey triangle), or no approval needed (rules only stricter). The internet search's filter against
the user's own data counts as "existing way changed" (one entry). The box above the list counts the entries of the first two kinds; each entry (title in
plain words) opens to an explanation, then file and function or setting, "neu/geändert/entfernt" and the lines concerned
("−" removed, "+" new, a line around them; "… und N weitere Zeilen": not shown). "Freigeben und installieren" installs exactly
these files. Below, quiet and folded: "N Änderungen an Regeln – nur strenger" with file and name;
with only these the update installs with the ordinary button. Fields under "Prüfung": **Automatisch prüfen** (täglich, wöchentlich, nie), **Quelle** – a tag warns when it is not the
official repository.

### settings.updates.python — Python
The first row of "Verwendete Programme" (no box of its own): the Python Kontor runs in, its version and whose it is — "Teil von
macOS (Apple)" (the Mac's own, from macOS's command line tools; "ohne Sicherheitsupdates seit <date>" in amber when python.org
no longer fixes that line) or "von Kontor geladen <date>" (Kontor's own: one fixed build of CPython, downloaded from GitHub on a
click, checked by its size and SHA-256, compared with its archive, tried with every part of Kontor, only then switched to).
Buttons on the right of the row, only at the Mac: "Python <version> laden" (download, check, try, switch, restart), "Erneut
versuchen" and "Entfernen" after one that did not start, and "Aktualisieren" beside "neuer: <version>" when a version of Kontor
names a newer build. Right under the row while it works: a bar with "Laden … x von y MB", then "Prüfen und entpacken", "Testen",
"Umstellen", "Härten" (its hardened twin made and tested: settings.updates.hardened). A red line: "… ist nicht gestartet" (Kontor's own Python did not get Kontor running; Kontor went on with the Mac's
Python by itself) or why a download or test failed (nothing was switched then). "gilt ab dem nächsten Start von Kontor": chosen,
not yet what runs. A green line right after a switch names the version Kontor runs with now.

### settings.updates.components — Verwendete Programme
Everything foreign Kontor uses on this Mac, one row each: name and version in bold; below it what it is for, for a model its
file, "Lizenz <name>" (the licence as under KI-Assistent, e.g. "Apache 2.0", "MIT"; "PSF 2.0" is the Python Software
Foundation's; "Lizenz: siehe Herkunft" when Kontor does not know it – a model the user added by
its repository), and where it comes from (a link to GitHub or Hugging Face that opens in the browser; "Teil von macOS (Apple)"
for the Mac's own Python and tools). The pill on the right: "abgeschirmt" (runs in the macOS sandbox at the level set under
KI-Assistent: no network, no access to Kontor's data), "abgeschirmt (einfach)" (the weaker level) or "nicht abgeschirmt"
(Python and macOS's tools: Kontor itself runs in them; llama.cpp and models only when the user switched the sandbox off).
Rows, in this order: Python (the one Kontor runs in; Kontor's own build also says what it includes), llama.cpp, each model on
this Mac (assistant, dictation, finding by meaning), libraries (none yet), macOS (its built-in tools, among them the Mac's
own Python, which starts Kontor even when Kontor runs in its own). Python's row holds its own buttons (see settings.updates.python);
llama.cpp and models are loaded and removed under KI-Assistent.

### settings.updates.hardened — Schutz des Arbeitsspeichers
Kontor's programs on the Mac, one row each, and whether each is signed with Apple's Hardened Runtime (harden.py: no other
program of the same user can attach to it, read its memory or inject code). Rows, in this order: Python (the one Kontor runs
in), llama.cpp (the program behind every model of the assistant: answers, dictation, search by meaning), Mac-App,
Touch-ID-Helfer, Fenster für das MoneyMoney-Passwort (built for each reading of balances), Texterkennung für Belege und Bilder
im Chat (Kontor's own reader on Apple's text recognition, built the first time the assistant reads a file -- until then "noch
nicht gebraucht"; not the search by meaning). The pill: "gehärtet" (what the program's signature says now, read with Apple's
codesign), "nicht gehärtet" or "nicht installiert". Below a hardened one: "ohne Ausnahme" or "erlaubt: …" – the exceptions it
needed to pass its own test (libraries without Apple's signature, code made at run time, executable memory; the app's
microphone). Below one that is not: why – it did not start hardened in its test and runs as before (with what it said), it
could not be signed, a hardened twin did not start Kontor or a model and the program as loaded runs until the next update,
"gehärtet ab dem nächsten Start von Kontor" (made, not yet what runs), "wird gehärtet", "wird beim nächsten Einlesen
gehärtet" (the password window), or "Python des Macs, von Apple signiert" (Kontor does not sign Apple's own). Shown only on a Mac.

### settings.updates.changes — Änderungen
"Neu in …": all changes since the installed version, when one is available. "Änderungen je Hauptversion": per major version (e.g.
3.17 = 3.16.1 … 3.17.0; one not out yet "in Arbeit") a short overview of its big topics, its single versions folded, older major
versions folded. Lines "Entwicklung: …" are quieter.

## settings.backup — Sichern & Zurücksetzen
Backup, passing on, loading, data, reset and uninstall. Loading a backup, reset and uninstall only at the Mac, with password;
a backup can also be made from an added iPhone (Face ID) -- then without the assistant's memory, and the page says so.

### settings.backup.backup — Sicherung
For the user: everything to restore Kontor on a new Mac or after a reset – settings, areas, rules, properties, planning,
categories and assignments, month-end balances, the receipt index, when Kontor made its bookings, the assistant's memory (only in a backup made at the Mac); not the transactions (they come from
MoneyMoney), receipt files, conversations, the keys for Tavily and Claude or Kontor's password. Encrypted with a password of its own (typed twice,
never stored).

### settings.backup.package — Einstellungspaket und Datei laden
**Einstellungspaket**: rules and assignments as a template for someone else (accounts only by name; no balances, transactions,
planning, passwords, nor the files linked to a property -- paths on this Mac; loan rules hold the lender's IBAN). Below: how many loans, participations and position assignments it would
hold. **Sicherung oder Paket laden**: drop a backup or a package. A backup is checked whole and loaded whole or not at all (the message
afterwards names its parts and how many notes of the memory stayed out: forgotten since, or taken for credentials); a package shows what
it holds, "Ergänzen" (adds rules, overwrites assignments) or "Ersetzen" (discards the present setup), and lets accounts not found
by name be assigned. A backup that is not encrypted (Kontor wrote such only long ago) is not loaded: said as too old.

### settings.backup.data — Daten
Data folder, program folder, encryption (AES-256, opened by password or Touch ID), receipt folder, Time Machine (backed up or
excluded – the mark is set on the data folder itself), link to the log. **Datenschlüssel erneuern** (with password): encrypts every
file with a new key; the old one is deleted only when everything opens with the new.

### settings.backup.reset — Zurücksetzen und Deinstallieren
**Zurücksetzen**: deletes settings, planning, categories, history, receipt index, reports and the assistant's conversations, memory,
change log, settings and the keys for Tavily and Claude – optionally also the password (then the setup starts anew). Receipt files, linked documents,
the log and loaded models stay. **Deinstallieren**: removes the background service, Kontor's files in the data folder (also the
assistant's program and models), the data key, the Mac app's data and – if ticked – the program folder. Receipts and MoneyMoney
stay untouched.
