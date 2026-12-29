# Tests – was welche Datei prüft

Teil von `CLAUDE.md` (Aufbau). Neue Testdatei oder neuer Prüfbereich: hier eintragen.

## Wo was läuft
Zwei Arten auf GitHub, je ein Workflow (schlank, nichts verloren): `tests.yml` je Version in wenigen Minuten,
`nightly.yml` jede Nacht (GitHubs Zeitplan, 3:05 deutscher Zeit) stundenlang mit vielen Zufallsfällen. `test_workflows` hält beide fest (`PushJobs`, `NightJobs`, `Night`). Ein dritter Workflow (`branches.yml`) prüft nichts: er löscht fertige Zweige der Chats (`docs/rules/parallel.md`; `test_workflows.Branches`).
- **GitHub, jeder Push** (`.github/workflows/tests.yml`, rund 10 min, für kleine und große Versionen gleich): Linux mit Kontors
  eigenem Python, Chrome und Safari-Engine, in sechs Teilen nebeneinander – Seiten (`test_e2e`); Rundgang (`test_tour`);
  Datenwelten und Rechnen mit je Push 12 festen Zufallsfällen; Assistent und Gedächtnis; Updates, eigenes Python, PDF-Tabellen;
  Übrige mit Code-Checks (eine neue Testdatei landet dort von selbst; `PushJobs`: jede Datei genau einmal, die Klickpfade nur
  nachts) –, dazu Python 3.9 nur für den Starter (`tests/test_python.py`); `--durations` nennt die langsamsten Tests. In jedem Teil
  vier Tests zugleich (`.github/side_by_side.py`, pytest-xdist; nacheinander auf einem von vier Kernen waren die Teile auf bis zu
  28 min gewachsen); rot unter der Last: noch einmal allein, erst rot auch dann ist rot, genannt als Warnung am Lauf; steht ein Test
  über 15 min, schreibt der Lauf auf, wo (`STUCK`). Welche rot
  waren, schreibt `tests/conftest.py` auf (`KONTOR_RED`): pytests eigenes `--last-failed` vergisst einen Test, bei dem nur ein
  `subTest` rot war – der zweite Lauf wäre grün, ohne ihn gesehen zu haben (`SideBySide` probiert es mit echten Läufen). Jeder Kern
  beginnt mit einem der längsten Tests (`conftest.LONG`): Dauert ein neuer mehr als ein, zwei Minuten, dort eintragen – fehlt er, kostet
  das nur Zeit. macOS:
  Apples Python, Swift-Helfer, Mac-App (bauen, Kontor darin laden, Mikrofon ohne Nachfrage; jede Seite in macOS' WebKit mit echtem
  Rechtsklick; die App selbst mit Menü, Tasten, Zwischenablage und Mausrad bedient), Abschirmung der Modelle (`tests/test_mac_model.py`: kein Netz außer der eigenen Socket-Datei; echtes llama.cpp),
  MoneyMoney-Brücke, Installation, Kontors eigenes Python (`tests/mac_python.py`: echt laden, falsche Prüfsumme, Quarantäne und
  Signatur, Selbsttest, Helfer in der Sandbox, Dienst als Kind des Starters, Neustart durch launchd, gehärteter Zwilling
  beschädigt → ungehärtetes Programm, beschädigt → Apples Python, Deinstallieren, Update von der Version davor), Hardened Runtime
  (`tests/mac_harden.py`: läuft laut Kern gehärtet; kein Anhängen, wo der Mac es durchsetzt – auf GitHubs Mac ohne
  Systemschutz nicht, ein Vergleichsprogramm zeigt es; die Helfer gehärtet); Linux prüft denselben Ablauf mit dem echten Build für Linux.
  Ein fehlender Browser ist auf GitHub ein Fehler, kein Überspringen: beide Workflows nennen die Browser, die ihr Lauf
  installiert (`KONTOR_BROWSERS=chromium,webkit`; Python 3.9 nur `chromium`), `tests/conftest.py` macht daraus aus jedem
  Überspringen wegen „playwright fehlt“ bzw. „WebKit nicht installiert“ einen roten Test, die Klickpfade brechen ab, statt
  allein in Chromium zu laufen (`test_workflows.Browsers`; lokal, ohne die Variable, wird wie bisher übersprungen – ein neuer
  Grund fürs Überspringen eines Browser-Tests gehört in `conftest.NO_BROWSER`). `continue-on-error` hat nur der Schritt mit
  dem echten llama.cpp (hängt am Netz); scheitert er, steht eine Warnung in der Zusammenfassung des Laufs.
- **GitHub, nachts** (`.github/workflows/nightly.yml` „Nachtlauf“, GitHubs eigener Zeitplan: 3:05 Europe/Berlin, Sommer wie
  Winter; Uhrzeit dort einstellen, kein eigener Wecker). GitHub stellt den Lauf um 3:05 in die Warteschlange,
  startet ihn unter Last aber später oder lässt ihn aus (hier bis zu 9 h, Nov. 2026) – daran ändert keine Einstellung etwas; das
  ist hingenommen. Fehlt eine Nacht (über 36 h kein Lauf), meldet es das Lagebild („Nachtlauf fehlt“). `test_workflows.Night`
  hält Zeitplan, Zeitzone und den Start von Hand fest.
  Der Nachtlauf: auf dem neuesten `main` die 1000 festen und so viele neue Zufallsfälle, wie in ~3 h Rechenzeit je Job passen. Er dauert
  rund 5 h: höchstens 18 Jobs nebeneinander (`max-parallel`: GitHub gibt dem Repo 20 Rechner zugleich – 2 bleiben für die Tests
  einer Version, die übrigen davon warten, bis der nächste Job endet), die längsten zuerst, und jeder Job auf allen vier Kernen
  (`.github/all_cores.py`: derselbe Zufallstest viermal zugleich, jeder mit seinem Teil der festen und gefundenen und mit eigenen
  neuen Fällen – `KONTOR_FUZZ_PART`, `fixtures.fuzz_seeds`; `minutes` gilt für einen Kern, auf vier gut ein Drittel davon). Feste Listen in einem
  Zufallstest teilt `fixtures.share`. Allein auf seinem Rechner (`cores: "1"`) läuft nur, was mit Wartezeiten prüft: Browser und
  Angriffe. `test_workflows.NightJobs` und `AllCores` halten es fest. Dazu Klickpfade durch die Oberfläche (`tests/test_clickpaths.py`, 40 feste und neue, in Chromium und der
  Safari-Engine – nur nachts, je Push kosteten drei 4 min) und Bearbeitungsfolgen (`tests/test_sequences.py`, 20 feste mit je 60
  Schritten und neue; je Push 3 kurze) und jeder Wert jeder Einstellung (`tests/test_settings_values.py`, drei Jobs zu je einem
  Drittel, danach neue Welten; je Push 30 Werte) und jeder Wert, den die Seiten selbst speichern (dort `EveryForm`, zwei Jobs, danach
  mehrere Werte zugleich; je Push 30).
  Jeder Zufallstest zieht neue Fälle, bis `KONTOR_FUZZ_MINUTES` seit **seinem** Beginn um sind – zwei in einem Job brauchen die
  doppelte Zeit und GitHub bricht den Job an seiner Grenze ab (bis 3.17.80 der Cashflow-Job, Nacht für Nacht: Cashflow und
  Planung in einer Datei; die neuen Planungsfälle liefen nie). Deshalb je Zufallstest ein eigener Job, bei zwei in einer Datei
  mit `-k` getrennt (`test_workflows.NightJobs` prüft es bei jedem Push, `release.py` schon vorher, sobald ein Zufallstest
  neu ist).
  Dazu die Datenwelten (`test_data_worlds`): Zahlen, Anfragen, Assistent und – mit Chrome – jede Seite, die festen Welten in jeder
  Ansicht, dann neue Zufallswelten; daneben (`Releases`) zufällige Listen der Fassungen von llama.cpp – welche der Assistent lädt.
  Dazu Angriffe und Zerstörungsversuche (`test_attacks`, eigener Job: 100 feste Fälle mit je 40 Angriffen, dann neue; je Push 3
  kurze) – siehe unten.
  Von Hand (fiel eine Nacht aus, oder nach einer Korrektur): GitHub → Actions → Nachtlauf → „Run workflow“ startet ihn sofort
  (oder `gh workflow run nightly.yml -R stecrz/Kontor`).
- **Lokal** (`.claude/tools/release.py`, Skill `release`): Code-Checks, betroffene Tests (`tests/affected.py`) ohne Browser und
  bei jeder Version `test_privacy` (das Repo ist öffentlich; Betreff und Changelog-Punkte liest das Skript mit denselben
  Mustern, bevor es etwas committet), bei
  Rechenlogik 400 Zufallsfälle, Starter mit Python 3.9, bei geänderter Hilfe oder Suchwörtern die Hilfesuche im Browser
  (`test_findable`, `PageFinds`), dazu die mit `--tests` genannten (mit Browser); bei geänderter Seite (`web/` oder `test_e2e`) die
  Seiten-Tests im Browser (Chromium; die Safari-Engine nur auf GitHub): je Klasse ein Lauf, eine große in Teilen zu 6 Tests, sind
  ihre Zeiten bekannt, in Läufen von etwa 30 s (`page_runs`), mit den übrigen in derselben Schlange – so wartet kein Kern auf einen
  langen Lauf; rot unter der Last von vier Läufen: noch einmal allein, erst rot auch dann ist rot (genannt; GitHub prüft alle
  ohnehin). Anlass: 18 von 25 roten Läufen auf GitHub waren diese Tests. Startet Chromium hier nicht, wie vorher nur auf GitHub
  (gesagt); sind `VERSION` und der Changelog-Abschnitt
  geschrieben, noch einmal die Tests, die sie lesen (`ChangelogTests`, `HighlightsTests`). Je Testdatei ein eigener Lauf, bis zu
  vier nebeneinander (`KONTOR_CHECK_JOBS`), die längsten zuerst; eine Datei über 150 s (`LONG_FILE`) in bis zu vier Läufen etwa
  gleicher Zeit (`split`): eine Klasse ganz (ihr `setUpClass` einmal), ihre Tests getrennt nur, wo sie mehr als einen Anteil braucht
  und gemessen sind – die Klasse `Program` von `test_update_guard` (fünf Tests von 46 bis 196 s, 10 der 11 min der Datei) war ein
  Lauf, und jede Prüfung wartete so lange. Die Zeiten: je Lauf und je Test (pytests Bericht, `--junitxml`) aus diesem Klon, sonst
  aus `.claude/tools/test_times.json` – jeder Chat beginnt in einem frischen Klon, ohne sie lief seine erste Prüfung unaufgeteilt;
  `release.py --zeiten` schreibt die dieses Klons dorthin (mit der nächsten Version; veraltet kostet es Wartezeit, nie einen Test).
  Was läuft, sammelt pytest selbst; dieselbe Datei nie zugleich in einem anderen Lauf (Starter mit 3.9,
  400 Zufallsfälle); die mit Browser danach allein. Hintereinander brauchte eine Änderung am Dienst, die die Hälfte der Dateien
  berührt, 30–45 min. Deshalb muss **jeder Test neben anderen laufen können**, auch neben Klassen derselben Datei und Tests derselben Klasse: eigene
  temporäre Ordner, nie im gemeinsamen Temp-Ordner nach Dateien sehen, die auch ein anderer Test anlegen könnte (`test_e2e`,
  Update, und `test_python`, Selbsttest: in einem eigenen `tempfile.tempdir`). Überholt beim Veröffentlichen: nur nachprüfen, was die neuen Versionen mitberühren,
  kurz, wenn das zu lange dauert (`docs/rules/parallel.md`). Alles lokal (`python3 -m pytest -q tests`, ~30 min) nur, wenn es wirklich nötig ist – GitHub macht es ohnehin.
- Zufallsfälle von Hand: `KONTOR_FUZZ_SEEDS=400 python3 -m pytest -q tests/test_fuzz.py` (feste Fälle 0–399), dazu neue:
  `KONTOR_FUZZ_RANDOM=<Anzahl>` oder `KONTOR_FUZZ_MINUTES=<Minuten>`; einen Fall aus einer Fehlermeldung („seed …“) wiederholen:
  `KONTOR_FUZZ_SEED=<Nummer>`. `pytest -rs` nennt Übersprungenes.

## Nachtlauf für jede Funktion
Jede neue oder geänderte Funktion bekommt Fälle im Nachtlauf – zusätzlich zu den festen Tests, die jeder Push ausführt. Feste
Tests prüfen den gedachten Fall, der Nachtlauf die Fälle, an die niemand gedacht hat (Zufallswelten, Zufallsklicks). Wohin:
- **Was Buchungen bedeuten** (eine Kategorie, ein Name, eine Gegenbuchung, ein Zahltag wird gelesen): `tests/test_notations.py`. Dort
  steht der Vorgang einmal als Wahrheit und wird auf jede Art gebucht, die ein Mensch wählen kann (`WAYS`, `S_WAYS`); jede Stelle, die
  Buchungen liest, muss dieselbe Wahrheit zeigen – oder fragen („unklar“), nie still falsch sein. Ein gemeldeter Fehler dieser Art
  bekommt nicht seinen einen Fall, sondern die fehlende Schreibweise in der Liste oder das fehlende Ereignis in `life`; eine neue
  Stelle, die Buchungen liest, eine Zeile in `Notations.check` und eine in `AnyTree.read` (nach dem Umbenennen dieselben Zahlen).
  Was sich für eine Kategorie einer Investition wählen lässt, steht in einer Tabelle (`core.INVESTMENT_BASE`, `INVESTMENT_FINER`,
  `INVESTMENT_LOAN`): eine neue Wahl dort eintragen – `CoarseIsEnough` prüft, dass Auswahl und Empfehlung dieselben drei nennen und
  jede grobe Wahl genügt. Eine neue Art, einen Ordner zu deuten (die Wahl am Ordner gilt für alles darin, nur nicht für die Ebene,
  die Tilgung, Zinsen, Kauf oder Umsatzsteuer nennt – `report.ruling`, `says_itself`, `position_of`, `levels_below`): dort einen Weg
  in `written()`, einen Fall in `test_a_folder_is_the_default_in_it` und eine Kategorie in der Welt von
  `GroupPositionBrowserTest` (`FOLDER`: die Seite sperrt und zeigt je Zufallswahl, was der Rechenkern zählt).
- **Anfragen, Zahlen, Listen, Suche** (was eine Seite vom Dienst liest): `tests/test_data_worlds.py` (`check_requests` und die
  Prüfungen daneben, z. B. `check_transaction_list`) – Eigenschaften, die in jeder Welt gelten müssen (Summen gehen auf, jede
  Sortierung hält dieselben Zeilen, eine Suche findet, was sie finden soll, und nur das); neue Felder in den Welten selbst
  (`tests/data_worlds.py`) aus der Kennung ableiten, nicht aus dem Zufall der Welt – sonst ändern sich alle festen Fälle.
- **Bedienung** (Knöpfe, Umschalter, Seitenfenster, Dialoge): `tests/test_clickpaths.py` – neue Bedienelemente in `TOGGLES` bzw.
  die Schritte (`do_*`), damit die Zufallsklicks sie treffen; die Prüfung nach jedem Schritt (Überlappung, Abschneiden, Zustand
  beim erneuten Öffnen) gilt dann von selbst. Ein neues Feld der Planung: ein Weg in `do_plan` (tippen, wählen, zurücknehmen; der
  gespeicherte Wert steht danach im Feld).
- **Was etwas ändert** (Zuordnen, Zurücknehmen, Regeln, Buchen, Planung, Belege, Immobilien, Einstellungen):
  `tests/test_sequences.py` (Bearbeitungsfolgen; `by_iphone` schickt einen Schritt vom iPhone) bzw. `tests/test_settings_values.py`
  (jeder Wert jeder Einstellung; was eine Seite selbst speichert – Kalkulation, Mietvertrag, Beleg, Zugang, Sicherung –, dort in
  `Forms` mit einem gültigen Beispiel).
- **Rechenlogik**: `tests/test_fuzz.py`, `tests/test_cashflow.py` (`random_*`), `tests/test_scenarios.py`, `tests/test_worlds.py`,
  `tests/test_rule_worlds.py`, `tests/test_valuation.py` (Firmenwerte: eine neue Größe der Rechnung auch in seine zweite Rechnung).
- **Vorschläge beim Kategorisieren**: `tests/test_categories.py` (`check_world`, was in jeder Welt gilt) mit den Welten aus
  `tests/suggestion_worlds.py` (Buchungstexte wie Banken sie schreiben, je mit ihrer wahren Kategorie; eine neue Art Umsatz in
  `KINDS`, ein neues Wort ohne Aussage – Ort, Bankwort – in `TOWNS`/`BANK_WORDS`).
- **Werkzeuge des Assistenten**: `tests/test_planted.py` ruft jedes aus `TOOLS` von selbst mit zufälligen Angaben auf; neue Wörter, die
  seine Parameter brauchen, in `words`.
- **Eingaben von außen** (neue Anfrage, neues Feld, Datei zum Hochladen, neue Datei im Datenordner, Zugang): `tests/test_attacks.py`
  – neue Anfragen trifft er von selbst (aus `DEMO_GET`/`DEMO_POST`/`DEMO_NEVER`, Felder wie die Seiten sie senden); was am Mac
  wirkt (ein Programm, ein Fenster, das Internet), gehört in `ACTS`, ein neues Dateiformat in `uploads`/`parsers`.
`release.py` prüft es: ist Programm geändert (`src/`, `web/app.js`, `kontor.py`), muss eine Datei aus der Matrix von `nightly.yml`
(oder `tests/data_worlds.py`) neue Zeilen haben. Ausweg nur für Code, den der Nachtlauf nicht ausführen kann (Swift, Starter,
Installation): `--ohne-nachtlauf "<Grund>"` – steht im Commit. Ein Fall, den eine Nacht gefunden hat, kommt nach der Korrektur in
die Liste der festen Fälle (`FOUND`, `FOUND_CLICKS` …).

## Große Datenmengen (Tempo)
Ziele bei 100.000 Umsätzen: jede Seite unter 1 s, Bereichswechsel und Suche unter 200 ms, Abgleich ohne neue Umsätze unter 2 s,
Wachstum höchstens linear. Zwei Werkzeuge, dieselbe erfundene Welt (`tests/large_world.py`: zehn Jahre, 100 Konten, 10 Bereiche,
300 Kategorien, 20 Immobilien mit Mietverträgen, so viele Umsätze wie verlangt):
- **Messen, in Sekunden** (von Hand): `~/kontor-venv/bin/python .claude/tools/tempo.py 100000` – Abgleich, Bericht, Kategorisieren,
  jede Anfrage der Seiten (Zeit, Größe), jede Seite in Chromium, Bereichswechsel, Suche, Tippen, Scrollen, Speicher. Vor und nach
  einer Änderung auf derselben Maschine (`--json`, `--compare`), `--no-pages` nur der Dienst, `--profile "<Schritt>"` oder
  `--profile /api/…` zeigt, wo die Zeit bleibt. Erst das Verfahren verbessern (nur Geändertes neu, einmal lesen statt je Zeile,
  Ausschnitt statt ganzer Liste), dann einzelne Zeilen.
- **Halten, in Rechenschritten** (`tests/test_growth.py`, je Push und nachts): keine Uhr, die unter Last wackelt. Drei Welten mit je
  doppelt so vielen Umsätzen; was die zweite Verdopplung dazubringt, gegen das, was die erste brachte – so verdeckt der feste
  Aufwand (Konten, Immobilien, Seite) nichts. Rot erst, wenn eine vierte, noch größere Welt den Verdacht bestätigt. Ebenso mit doppelt
  so vielen Immobilien bei gleich vielen Umsätzen (`by_homes`): was alle teilen, wird einmal gerechnet, nicht je Immobilie. Neue Anfrage einer Seite: in `large_world.requests` eintragen, dann misst und zählt
  sie von selbst mit.

- **Gleiches Ergebnis** (von Hand, vor jeder Änderung, die nur schneller machen soll): `~/kontor-venv/bin/python
  .claude/tools/same.py` – der Stand davor (`--base`, sonst `origin/main`) und der hier beantworten dieselben Fragen über Zufallswelten
  (`--seeds 100-160`) und die große Welt (`--large 20000`): Bericht, Umsätze hinter jeder Zahl, jede Anfrage, jede Excel-Datei – erst
  so, dann nach einer neuen Buchung, einer Zuordnung und einer geänderten Einstellung. Jeder Unterschied wird genannt.

**Tests werden nie gelöscht oder abgeschwächt.** Ein roter Test zeigt einen Fehler im Programm, bis sicher bewiesen ist, dass der
Test selbst falsch war (dann mit Grund: `release.py --test-entfernt "<Name>: <warum falsch>"`, steht im Commit). `release.py`
vergleicht die Namen aller `test_…` mit dem Stand, auf dem die Arbeit beruht; umbenannt oder verschoben mit gleichem Namen zählt
nicht als entfernt. Ändert sich gewolltes Verhalten, wird der Test an das neue Verhalten angepasst, nicht entfernt.

## Dateien

- `fixtures.py` (erfundene Daten)
- `suggestion_worlds.py` (Zufallswelten fürs Kategorisieren: Gegenparteien vieler Arten, Orte, Bankwörter, Kategorienamen in
  Varianten, nichts/wenig/halb/fast alles zugeordnet, etwas falsch Zugeordnetes; die wahre Kategorie jedes Umsatzes)
- `large_world.py` (die große Welt für Tempo und Wachstum, siehe „Große Datenmengen“; ein `data_worlds.World`, also auch für jeden
  anderen Test zu gebrauchen; `requests`: jede Anfrage der Seiten)
- `test_mm_plist` (MoneyMoneys Antwort schnell gelesen: immer dasselbe wie `plistlib`, auch bei Sonderzeichen, Verschachteltem und
  Beschädigtem – `random_answers` im Nachtlauf; nur Geändertes wird zerlegt, nichts in Kontor Geändertes kommt von dort zurück). Die
  große Welt und jede zweite Zufallswelt (`World.by_text`) antworten als XML-Text, den Kontors eigene Schnittstelle liest
- `test_growth` (Rechenschritte statt Uhrzeit: Abgleich, Bericht, Kategorisieren und jede Anfrage wachsen höchstens wie die Daten,
  jede Anfrage auch höchstens wie die Zahl der Immobilien;
  ein Umsatz einer großen Gegenpartei kostet unter Auffällig nicht mehr als einer einer kleinen; `random_growth` im Nachtlauf;
  `check_quick`: die abgekürzten Wege der Neuberechnung – Texte falten, Kategoriezweige, Buchungen je Kategorie, Zellen der Excel-Dateien, Kopien – gegen den
  ausgeschriebenen Weg, mit Zufallswerten; `Large`: die große Welt benutzt – 100.000 Umsätze im Nachtlauf (`random_large_world`), 4.000 je Push: Salden und
  Umsätze je Konto aus MoneyMoneys Zeilen nachgerechnet, zufällige Suchen und Filter gegen die Zeile für Zeile, jede Anfrage mit einer
  Antwort, die nicht mit den Umsätzen wächst, nach neuer Buchung, Zuordnung und Einstellung nichts Veraltetes, jede Seite gezeichnet,
  die Liste bis zum letzten Umsatz gescrollt)
- `test_kept` (was der Dienst Ausgerechnetes behält, `kept.py`: jede Änderung an Daten, Zuordnungen, Einstellungen, Sprache wirkt
  sofort – auch während der Bericht noch gerechnet wird oder etwas hin- und zurückgestellt wird –, wer liest, ändert nichts daran,
  nichts davon auf der Platte, mit dem Zurücksetzen weg). Neue Anfrage über `App.keep`: in `kept_requests` eintragen, dann vergleicht
  auch jede zufällige Bearbeitungsfolge (`test_sequences.check_kept`) nach jedem Schritt behalten gegen neu gerechnet
- `program.py` (wo die Dateien des Programms liegen: `src/<bereich>/` im Suchpfad, `path()`, `files()`; `conftest.py` lädt es für pytest
  und macht auf GitHub einen fehlenden Browser zum Fehler – `KONTOR_BROWSERS`, siehe oben)
- `test_rules`, `test_cashflow` (Abstimmung je Monat, Zufallsläufe; dazu die Steuer: `TurnOfYear` – Jahreswechsel –, `Leases` – Mietverträge: Miete je Stufe mit Umsatzsteuer, Fälligkeit mit Feiertagen, Soll/Ist auf den Cent, Zahler mehrerer Verträge einmal, wer pünktlich zahlt, ist nie im Rückstand (Texte, Zahltage, Beginn der Buchungen, Rückgaben, Kaution), Index/Staffel/fester Satz bis zum Eintragen, Zufallsläufe mit eigenen Nachtjobs –, `VatReturn` – Umsatzsteuer-Voranmeldung: Kennzahlen auf den Cent, Fristen mit Feiertagen, Vorsteuer nach Rechnungsdatum, Soll/Ist, Quartal = Summe der Monate, abgegeben/geändert; Zufallsläufe mit eigenem Nachtjob; `RentalForm` – Anlage V: die Rechenbeispiele aus ELSTERs Anleitung auf den Euro, Miete nach Mietvertrag geteilt, Hausgeld und Rücklage, § 82b, Umsatzsteuer, Zeilen je Jahr, Summe der Zeilen = Ergebnis der Steuerseite, Zufallsläufe; in jeder Datenwelt `check_forms`; das Paket für den Steuerberater in `test_e2e` – Dienst und Seite – und in jeder Datenwelt `check_tax_package`); in `test_rules` auch der Textkatalog (`CatalogTests`: jeder genutzte Schlüssel mit Deutsch und Englisch, kein Schlüssel, den nichts nutzt, Einzahl/Mehrzahl nur über `tn`/`trn`, was die Seite über Kontor selbst sagt – Netz, Anmeldung, Freigabe –, gleiche Wörter für dasselbe) und `web/app.css` (jedes `var(--x)` hat seine Definition, keine unsichtbar vergrößerte Tippfläche)
- `test_notations` (ein Vorgang, jede Schreibweise: Immobilie und Beteiligung kaufen – in Raten, vom Darlehen direkt, zugekauft –,
  Nebenkosten, Modernisierung, Miete, Ausschüttung, Zinsen, Wertanpassung, Verkauf; Depot und Rentenversicherung sparen; auf einen
  Schlag für andere Monate gezahlt; daneben eine zweite Immobilie und Allgemeines des Bereichs; rundherum Rückzahlungen, Rücklage, Anzahlungskonto, geteiltes Konto, mehrere Darlehen, von Hand
  Eingetragenes; Namen, die nur nach Kauf klingen; ein eigener Baum je Bereich; Barkasse. Cashflow, Bilanz, Investition, Anlagenverzeichnis, Steuer je Jahr, Soll/Ist, Cashflow-Positionen,
  Mietkonto, Nebenkostenabrechnung zeigen dasselbe; jede Schreibweise einzeln und zufällig gemischt, eigene Nachtjobs. `AnyName`: die
  Zuordnung zählt, nicht der Name – beliebig benannt, verschoben, flach; `AnyTree`: jede Kategorie von Privat und Gesellschaft in MoneyMoney
  umbenannt, zweimal gelesen (auch durch den Dienst selbst: Abgleich, Prüfen, Neustart), jede Zahl jeder Stelle gleich; `PaidForYou`: Auslagen – von jemand anderem bezahlt, ganz, in Teilen, später oder
  nie erstattet; `RefundsInEveryWay`: dieselben Auslagen verspätet, zu früh, gesammelt erstattet, neben eigenen, gleich hohen Zahlungen, Spiegelbuchungen und Zinsen der Bank, privat mit Kreditkarte (Abrechnung unter eigener Kategorie) und Tagesgeld; `Deposits`: Mietkaution, mit jeder Kategorie auf jeder Seite, erstattet oder teils einbehalten; `TwoHouses`: GbR mit zwei Objekten, eine Umsatzsteuer für beide, Nebenkostenabrechnung, Formular und Voranmeldung;
  `CoarseIsEnough.test_random_stakes_in_the_tax`: Kauf, Verkauf, Tilgung einer Beteiligung bleiben es auch in der Steuer und zwischen zwei
  Bereichen, was immer für ihre Ordner gewählt ist; `test_random_price_whatever_account_is_chosen`: Kaufpreis mit und ohne gewähltes Konto gleich.
  `CoarseIsEnough`: drei Ordner reichen – dasselbe Leben einer Immobilie und einer Beteiligung grob und fein, mit sprechenden und
  beliebigen Namen, als Ordner oder einzeln zugeordnet: fein auf die Zeile dieselben Zahlen; grob (drei Ordner, Zinsen bei den
  Ausgaben) dieselben Summen auf der Seite der Investition und in der Steuer, im Cashflow nur die Zinsen im Überschuss statt in der
  Finanzierung; ein Ordner „Ausgaben“ mit „Tilgung“ und „Zinsen“ darin zählt beide als das, was sie sind; ohne Kategorie, alles in
  einer oder falsch zugeordnet geht kein Cent verloren; die Auswahl und die empfohlenen Kategorien nennen dieselben drei;
  `CompanyBought`: ein Unternehmen privat gekauft – Darlehen vom Bekannten mit monatlicher Rückzahlung und Zinsen, Verkäuferdarlehen mit
  gutgeschriebener Anzahlung, zweite Stufe direkt bezahlt, Notar und Anwalt in Stufen, Ausschüttung, Gehalt: wie auch immer die
  Anzahlung gebucht ist, steht der Kaufpreis einmal auf der Seite der Beteiligung, das Gehalt nicht bei ihr, und der Cashflow bewegt
  genau das Geld der Bank; `WorthOfAnySize`: der Wert einer Immobilie, ohne Kategorie oder als Umbuchung in ihr Konto gebucht, in
  beliebiger Höhe und zu beliebiger Zeit – der Kaufpreis ist, was die Bank zahlte: auf ihrer Seite (ihr Konto für sie gewählt oder
  nicht, die Kategorie an der Bank oder am Konto), im Cashflow, in der Steuer; der Rest ist Wertänderung)
- `test_partners` (Gesellschafter durch das Jahr: Anteile auf den Cent, Jahr mit Wechsel von Hand nachgerechnet – Zahlungen nach Tag,
  AfA nach Monaten, der Rest gleichmäßig –, Jahre davor und danach, Steuerseite und Anlage V, Einstellungen und ihre Fehler; Zufallsläufe
  mit eigenem Nachtjob, jede Zahlung ein zweites Mal Tag für Tag gezählt)
- `test_distributions` (Ausschüttung an die Gesellschafter für ihre Steuer, von Hand nachgerechnet: zwei und drei Gesellschafter, Verlust,
  zu wenig Geld nach Tilgung, Wechsel im Jahr, schon entnommen, fehlender Satz; verfügbares Geld: Raten nach Höhe und Rhythmus der
  letzten Zahlungen – neu, vierteljährlich, Sondertilgung, spät gebucht, geplant, letzte Rate –, Umsatzsteuer gegen ihre Zahlungen,
  Ereignisse, Rücklage; wessen Zahlung und für welches Jahr, Kapitalkonto, Zurückgekommenes, zu kurzer Zeitraum; die Gewinnausschüttung
  einer GmbH: Bilanzgewinn, Geld, Kapitalertragsteuer und Soli je Zeile; die gewerbliche Personengesellschaft: Gewinn aus der Buchhaltung, Gewerbesteuer, Anrechnung; Zufallsläufe mit eigenem Nachtjob: nie mehr als verfügbar, jeder fehlende Cent genannt, Raten und Umsatzsteuer ein zweites Mal gezählt)
- `test_letters` (Kontors eigene PDFs und die Dauermietrechnung: das PDF zurückgelesen – Querverweistabelle, Längen, Text in WinAnsi,
  Zeilen in den Rändern, nichts übereinander, Seite n von m, gleiche Bytes, ein langes Wort in linearer Zeit; § 14 UStG, Pflichtangaben
  ganz (umbrochen, nie gekürzt), Empfänger nötig, Beträge auf den Cent, Nummernkreis, neue fällig bei Stufe oder geändertem Betrag;
  der Dienst: erst nach dem Klick, Vorschau ohne Nummer, nie über eine Datei, nie eine Nummer zweimal – auch nach verlorenem
  Verzeichnis (Dateien, Dokumente, iCloud-Platzhalter, der frühere Ordner `Rechnungen`) –, kein Halbes bei Fehlern, kein Erbe eines
  gelöschten Vertrags, Sicherung, nie in der Demo; die Briefvorlage: eingebettete TrueType-Schrift – nur die benutzten Glyphen samt
  ihren Teilen, zurückgelesen über ToUnicode, Breiten aus hmtx, cmap 4 und 12, fsType-Matrix, Futura vor Helvetica vor keiner, eine
  beschädigte Schrift nie mehr als übergangen (300 Fälle), eine Zeichentabelle, die nichts benennt, nie endlos, eine echte Schrift der
  Maschine mit pdftotext –; Bilder (PNG jeder Farbart und jedes Filters, Transparenz auf das Byte – gefiltert, wie ein Leser es
  entfiltert –, 6000 Pixel je Seite in Sekunden, Palette über Weiß, JPEG ohne EXIF/XMP/IPTC/Kommentar und was nach seinem Ende steht,
  was nicht geht, benannt); die Vorlage nach DIN 5008 B auf den Punkt (Logo zwischen den Linien, Absenderzeile, Anschriftfeld, Datum,
  Linien der Tabelle, Falz- und Lochmarken, Farbe); Muster ohne Nummer und Datei, Bankverbindung aus dem gewählten Konto (nur über
  seine UUID, nie ein gleichnamiges), das Konto im Paket wie jeder Kontoverweis, Logo nur am Mac gesetzt (vom iPhone, aus Paketen und
  Sicherungen nie); die Mieterhöhung nach Index: Miete auf den Cent wie von Hand nachgerechnet (Weitergabe unter 100 %, Teil geltend
  gemacht), Zugang bis wann (§ 557b Abs. 3 BGB, nächster Monat, automatisch), nie mehr als der Index erlaubt, Schwelle, ein Jahr
  unverändert (eine geänderte Vorauszahlung zählt nicht), zu spät mit dem Monat, ab dem es gilt; Wohnung immer nach § 557b, was der
  Vertrag auch sagt; zwei Stufen nacheinander, neu vereinbarte Miete nach der Basis (Basis verschieben); Hinweis unter Offen bis
  mitgeteilt oder vermerkt; der Dienst wie bei der Rechnung, ohne Nummer; Sicherung mit Schreiben, beschädigtes Verzeichnis;
  `random_invoices`, `random_letters` und `random_index_letters` im Nachtlauf)
- `test_arrears` (Mietrückstand: `arrears.py`, `letters.reminder_letter` – spätester Zahlungstag mit Feiertagen aller Länder, fehlt erst,
  wenn eine pünktliche Überweisung zu sehen wäre, Teilzahlung auf den Cent, mehrere Verträge eines Zahlers, passende Zahlungen vorher
  gezeigt, Stufen und ihre Fristen, Zinsen je Halbjahr, was Gesetz und Nutzer erlauben, § 543 BGB nie im Brief; Dienst: Vorschau
  schreibt nichts, nach Zahlung kein Brief, zurückgenommen, vermerkt, nie in der Demo; Basiszinssatz von Hand,
  solange er im Programm fehlt; der dieses Halbjahrs bekannt – nur nachts; `random_reminders` im Nachtlauf, rechnet Tage und Zinsen auf eigenem Weg nach; `random_paid_rents`: aus den Zahlungen statt aus
  dem Konto des Vertrags hergeleitet, dass Bezahltes nie angemahnt wird und eine verirrte Zahlung vorher gezeigt wird – auch bei einem Zahler für zwei Mieter, dem
  Zahler des Nachbarvertrags und falschem Monat im Text)
- **E-Rechnung** (`test_letters.EInvoice`, nachts `random_e_invoices`, dort auch zurückgelesen mit `einvoice_read`): das XML in der PDF – Reihenfolge wie im amtlichen Schema
  (`CII`), nichts leer, Summen nach den Regeln der EN 16931 und auf den Cent wie der Mietvertrag, PDF/A-3 nur behauptet, wo es stimmt,
  keine in Vorschau und steuerfreier Miete, Fehlendes benannt. Nach einer Änderung an `einvoice.py` oder den PDF-Teilen in `pdf_write.py`
  dazu von Hand gegen Schema, Regelwerk und veraPDF selbst: `~/kontor-venv/bin/python .claude/tools/einvoice_check.py` (lädt beides mit
  fester Prüfsumme von Maven, braucht Java; eine Viertelminute).
- `test_area_report` (Monats- und Jahresbericht je Bereich: das PDF zurückgelesen – jede Zeile gegen Bilanz, Cashflow, Mietverträge und
  Restschuld, jede Tabelle geht in jeder Spalte auf, jeder Betrag der Sätze ist einer der Zahlen, Unbekanntes „unbekannt“, höchstens
  zwei Seiten, nichts übereinander, Abgewähltes nirgends; ein Monat von Hand gerechnet; Zufallsläufe aus `test_worlds` und erfundenen
  Bereichen jeder Größe mit eigenem Nachtjob; in den Datenwelten (`check_data_world`: was der Dienst
  ausgibt, samt jeder Frist aus „Fristen & Termine“; eigener Nachtjob); der Dienst: Vorschau ohne Spur, alle Bereiche oder keiner, Mieten früherer Zeiträume)
- `test_scenarios` (Lebensfälle über Bereiche: Einlagen, Kauf, Darlehen, Auslagen; Monats-/Jahreswechsel, gemischt)
- `test_worlds` (Zufallswelten: 1–3 Privatpersonen, bis 4 Firmen, Beteiligungen untereinander, Darlehen, PayPal, Miete, Überweisungen zwischen allen – alles geht auf, nichts bleibt unklar; Zeitraum zehn Tage bis vier Jahre mit Ende 2023–2027, je Bereich ruhig, ein Jahr ohne Buchung, konstant, stark schwankend, ein Schub von Hunderten Buchungen, saisonal, Konten, die mitten im Zeitraum beginnen oder enden – ähnlich in `test_rule_worlds` und `test_cashflow`; Konten, die über und unter null laufen, auf dem Cent genau null oder daneben stehen, ein Verrechnungskonto mal Forderung, mal Schuld, in jeder zwanzigsten Welt 8–30 Firmen mehr; je Monat jeder Kontostand, Vermögen, Geld und Schulden nachgerechnet (`check_balances`); dazu feste Sonderfälle an jeder Art Tag zwischen jeder Art Bereich; jede Investition jeder Welt: ihre Rechnung geht auf und stimmt mit den Zeilen des Cashflows und dem Wert der Bilanz überein – `check_account`)
- `test_sequences` (Bearbeitungsfolgen durch den Dienst auf einer Datenwelt: zuordnen, zurücknehmen, Konflikte, Regeln, Bereiche, Einstellungen, Änderungen in MoneyMoney – eigene Kategorien, neue und gelöschte Buchungen, umbenannte Konten, nicht erreichbar –, Abgleiche dazwischen, eine kleine Änderung der Einstellungen (Sprache, Bereiche, Zeitraum), während ein Abgleich speichert – sie bleibt; dazu Planung (Zeilen, Ereignisse, Einstellungen), Belege (hochladen, verknüpfen, Angaben ändern, entfernen, Export), Immobilien (Mietverträge, Anlagenverzeichnis, Nebenkosten, Kalkulationen), wartende Buchungen bestätigen und ablehnen; ein Teil der Änderungen kommt vom iPhone (`Phone`): ohne Bestätigung, mit einer für eine andere Anfrage oder zum zweiten Mal benutzten abgelehnt, ohne dass sich etwas ändert, und was nur am Mac geht, von dort nie; auch Unsinn: unbekannte oder falsche Umsatz-Nummern, Ordner als Kategorie, dasselbe zweimal, Bereich ohne Konten oder ein Konto in zwei Bereichen, Namen aus Leerzeichen oder Markup, absurde Zahlen und Daten. Nach jedem Schritt: kein Fehler des Dienstes, jeder Monat bis auf den Cent erklärt (jede Abweichung benannt), Vermögen gleich den Kontoständen, die Kontor gelesen hat, nach einem Abgleich gleich MoneyMoney; die Anfragen der Seiten antworten; in MoneyMoney nur Kategorien auf Umsätzen, die zugeordnet oder zurückgenommen wurden – gewählt oder zuvor dort –, Buchungen nur in Offline-Konten und nur im Abgleich)
- `test_settings_values` (jeder Wert jeder Einstellung: jeder Schlüssel der Einstellungen – auch in Regeln, Bereichen, Immobilien, Listen, fehlend oder unbekannt – und jedes Feld der Seiten, die Einstellungen ändern (aus dem Code des Dienstes gelesen), mit gültigen und ungültigen Werten: andere Typen, leer, absurde Zahlen und Daten, Markup, sehr lang. Gespeichert oder mit Meldung abgelehnt, nie ein Fehler des Dienstes; danach: was Kontor zeigt, nimmt es unverändert zurück, Bericht, Abgleich und Anfragen laufen, Kontor startet auf dem Gespeicherten neu, keine Verbindung nach außen. `EveryForm`: ebenso jeder Wert jeder Anfrage, mit der eine Seite selbst etwas speichert (`Forms`); abgelehnt ist danach nichts verändert, Gespeichertes hat die Art, die das Feld verlangt, und eine Sicherung davon lässt sich zurücklesen. Werte der falschen Art verwirft `core.shape` beim Speichern wie beim Lesen – der Standard gilt)
- `test_valuation` (Firmenwert je Verfahren: von Hand gerechnet auf den Cent – EBITDA, Bereinigungen, Vielfaches ab Tag, Geschäftsjahr, Substanzwert mit Marktwerten, mehrere Stufen, Kreis, Verlust, EBITDA und Nettofinanzschulden aus der Buchhaltung (`BooksTests`), fehlende Monate, ohne Kategorie, welche Steuer, Marktwert nach Verkauf, Monatsende wartet auf den Abruf, Haftung; ohne Wahl ändert sich nichts; `ValueWorlds`: Zufallsgesellschaften, jeder Tag ihres Verlaufs gegen eine zweite Rechnung ohne Kontors Code; dazu Monatstakt vollautomatisch über Monate mit verzögertem Abruf und späteren Kategorien; je ein Nachtjob)
- `test_rule_worlds` (Zufallswelten für die Buchungsregeln: Beteiligung täglich/monatlich, auch nach Substanzwert oder EBITDA × Vielfaches, Darlehen mit beiden Zinsmodellen, Zinswechsel, Buchungstag, Kontenspiegel – am Ende jeder Cent nachgerechnet, nichts zu viel; dazu Änderungen in MoneyMoney zwischen den Läufen; `TransferCredits`: welche Gutschrift zu welcher Überweisung – gegen die Vollsuche aller Möglichkeiten, eigener Nachtjob; `MirrorWorlds`: `mirror_worlds` gegen Durchprobieren aller Erklärungen kleiner Zufallsfälle – Tage, Rückfrage, gebuchte Welt, Widerspruch –, eigener Nachtjob; `TransferTruth`: Welten mit bekannter Wahrheit, bewusst schwer (Gutschriften ohne IBAN, fremde gleichen Betrags, Geld, das nicht ankam, eine Gutschrift vor ihrer Zahlung, Monatsenden) – Kontor bucht Unstrittiges selbst, dann wählst du den wahren Tag jeder Rückfrage: am Ende jeder Monat wie in der Wahrheit, nichts doppelt, keine Warnung, gleich in jeder Reihenfolge; dazu Tag für Tag, wie die Bankdaten eintreffen – was unterwegs sein kann, wartet (höchstens 18 Tage nach dem Original), nie eine Rückfrage ohne den wahren Tag, nie selbst im falschen Monat; und vollautomatisch mit Kontors Marke (`Seen`, samt dem, was wartete): bucht alles ohne Rückfrage selbst, nie „älter“; Welten, wie das Modell sie annimmt: Geld, das nicht ankam, ohne Gutschrift gleichen Betrags in seinen Tagen, Überweisungen vom selben Konto in ihrer Reihenfolge, eine Gutschrift, die ein anderes eigenes Konto nennt, nur, wenn von jenem in ihren Tagen nichts gleichen Betrags kam; auch im Vorsichtsmodus für zu viele Erklärungen (erzwungen), eigener Nachtjob; `WideTransferTruth` ebenso mit der IBAN der Zahlung unabhängig von der Gutschrift – Zahlung ohne IBAN, Gutschrift vom Zahler, ohne IBAN, von fremder Bank oder einem anderen eigenen Konto –, eigener Nachtjob)
- `test_category_rules` (Regeln, die Kontor selbst ausführt: was ein Vorschlag wird, was sie nie anfassen, ruhen, aus, gelöscht, beschädigte Datei; der ganze Weg bis in ein nachgebautes MoneyMoney samt Zurücknehmen; Zufallswelten gegen eine eigene Rechnung – eigener Nachtjob; dazu in jeder Bearbeitungsfolge von `test_sequences`, auch als Karte des Assistenten – fest: `test_assistant.Categories`, `test_always_*`)
- `test_receipt_rules` (E-Rechnungen, die Kontor selbst verknüpft: was sicher ist und was nie – je Bedingung ein Fall –, Ordner lesen, in Ruhe lassen, zweimal dieselbe Rechnung, zwei Änderungen am Index zugleich, der Weg durch den Dienst, die Seite; Zufallsordner gegen die bekannte Wahrheit – eigener Nachtjob; dazu in `test_sequences`)
- `test_journal` (Protokoll → Aktionen: je Kategorie und Anstoß ein Eintrag, Zusammenfassen, Grenzen, beschädigte Datei, volle Platte, echter Dienst, Seite im Browser; Zufallsfolgen – eigener Nachtjob; dazu `test_sequences.check_journal` nach jedem Schritt)
- `test_made` (wann Kontor eine Buchung angelegt hat, und in MoneyMoney Gelöschtes: was als gelöscht zählt und was nie – Konto nicht
  gelesen, verschoben, Markierung entfernt, ältere Datenbank mit und ohne neue Zahlungen (Zufallsfälle, auch nachts) –, von Hand ersetzt
  je Buchungsart, einzeln und alle wieder vorschlagen, Zeiten aus dem Aktionsprotokoll, Sicherung, beschädigte Datei, Sortieren auf der
  Seite; dazu in jeder Folge von `test_sequences` und jeder Datenwelt)
- `test_history_import` (Kontostände aus CSV und Excel: Tausender oder Cent, Tage, die es nicht gibt, Notizspalten, ein einzelner Stichtag; Zufallstabellen in jeder Form und Schreibweise – genau gelesen oder abgelehnt, nie ein falscher Betrag; eigener Nachtjob)
- `test_planted` (eingeschleuste Befehle: ein Stand-in, das jedem Befehl gehorcht, den es liest – „obey“ in `fake_llama.py` –, mit Befehlen in Seite, markierter Stelle, Beleg, Tabelle, Gegenpartei; ohne Klick bleibt jede Datei, jede Einstellung und MoneyMoney wie zuvor, nichts geht nach außen; dazu jedes Werkzeug mit zufälligen passenden und falschen Angaben – eigener Nachtjob; ein neues Werkzeug kommt von selbst dazu, was ein Klick ändert, in `held`)
- `test_categories` (dazu die Vorschläge mit Stufe: Chance nach Laplace, Gegenpartei mit Betrag und Wort, Gegenbuchung, Wörter anderer je Gegenpartei (Heimatort und Bankwörter nie ein Grund, ein Wort allein nie sicher, Unzugeordnetes schwächt, bekannte Namen vor jeder Zuordnung; Trefferquote je Stufe in Zufallswelten), Bedeutung mit erfundenen Einbettungen, Geratenes nur als unsicher, nie selbst eingetragen; `WhereItLies`: wo eine Kategorie liegt (dazu `check_rule`: die Auswahl einer Buchungsregel – `catFind`/`catOptions` –: ein ganzer Pfad ist genau diese Kategorie, ein Name allein nur die eine, die so heißt, nie eine von mehreren, nie ein Ordner; was sich nicht sagen lässt, bleibt wie gespeichert) – `katLevels`/`katShort`/`katHTML` aus web/app.js in node, für beliebige Bäume mit gleichen Namen: das Gezeigte liest sich wie keine andere Kategorie, unter einer anderen nie der Name allein, kein Elternteil zu viel, der ganze Pfad bleibt im Dokument; Zufallsbäume mit eigenem Nachtjob), `test_e2e` (`WhereACategoryLiesBrowserTest`: zwei Objekte mit denselben Ordnern und Namen – auf keiner Seite, Mac wie iPhone, steht eine ihrer Kategorien ohne ihr Objekt; gesucht in allem, was die Seite zeigt; simuliertes MoneyMoney, HTTP, Browser; Browser-Tests warten auf einen Zustand – `until`, nach dem
  Speichern `stored` (steht es in der Ablage), vor Eingaben in eine Seite, die gleich neu lädt, `quiet` –, nie eine feste Zeit)
- `test_data_worlds` mit `data_worlds.py` (Datenwelten für Seiten und Assistent, nicht nur die Rechenlogik: lange Namen – auch ein
  Wort von 64 Buchstaben –, Beträge bis knapp 100 Mio. und einzelne Cent, ein leerer Bereich, einer ohne Konto, ein sehr voller mit
  vierzig Konten und Tausenden Umsätzen, Konten und Depot in USD/CHF/GBP, Heute am 31.12., 1.1., 29.2., Monatsersten und -letzten,
  ein heute eröffnetes Konto, eine Umbuchung über den Jahreswechsel, ein neuer Nutzer ohne Umsätze. Seit 3.17.134 dazu die
  Lebensläufe von Konten und ganzen Installationen (`MORE`, getrennt vom Seed gezogen – ein Seed baut seine alte Welt, mit mehr
  darin): Konten beiderseits der Null (Dispo, jeden Monat darüber und darunter; Kreditkarte, monatlich auf genau 0,00
  ausgeglichen), eine Firma mit dauerhaft negativem Nettovermögen, eine mit genau 0,00; ein Konto, das bis vor wenigen Tagen auf
  0,00 stand, ein vor langem geleertes (geschlossen), eines, das zehn Tage lebte; 27 Bereiche mit lauter gleichnamigen Konten;
  MoneyMoney ganz ohne Kategorien (alles zuzuordnen) bzw. alles zugeordnet (nichts zuzuordnen); ganz ohne Konten; fünfzehn
  Jahre; Namen mit HTML, Anführungszeichen, „ / “ im Kategorienamen, Emoji, Zeilenumbruch, „{0}“ und „%s“, Namen, die jedes
  Objekt in JavaScript hat (`__proto__`, `constructor`: Konto, Kategorien, Empfänger), Rechts-nach-links- und unsichtbare Zeichen,
  ein Name mit und ohne kombinierenden Akzent (3.18.14); zwei gleichnamige
  Konten in einem Bereich; eine Buchung über 0,00 und eine vorgemerkte (in keinem Saldo). Dazu prüft der Rundgang jeder Welt:
  kein Name wird als HTML gelesen, der Buchungstext steht da, wie er ist; keine Achse sagt zweimal dasselbe (`AXES`: 4000
  Zufallsbereiche durch `niceTicks`/`Fk`); in der Bereichsleiste behält ein gekürzter Name seine ersten Buchstaben, der gewählte
  ist ganz und im Blick, sie scrollt nie – passt sie nicht, ein Menü mit allen Bereichen in ihrer Reihenfolge, der gewählte darin
  (`AREA_BAR`; die Zufallsklicks wählen darin: `choose_area`); der Assistent nennt zwei gleichnamige Konten eines Bereichs mit ihrer ID und findet jedes
  darüber. Gefunden damit (3.17.134): doppelte Achsenwerte, die Bereichsleiste (27 Bereiche: 26-mal „O…“; ein sehr langer gewählter Name verdrängte am iPhone die anderen), zwei gleichnamige Konten für den Assistenten. Je Welt durch den ganzen Dienst:
  jeder Bereich und Monat geht auf, Nettovermögen = Euro-Konten, Fremdwährung in keiner Euro-Summe (Bilanz, Steuer, Kategorien,
  Umsatzsuche) und überall mit ihrem Kennzeichen, jede Anfrage der Seiten und jeder Download, jedes lesende Werkzeug des Assistenten
  zu jedem Bereich, Konto und Monat – nie mitten im JSON abgeschnitten –, eine ganze Frage, zwei zufällige Folgen von Nachrichten, die
  während einer Antwort kommen (`check_meanwhile`: jede genau einmal eingeflossen, als nächste Frage oder zurück ins Feld), jede Seite im Browser am Tag der Welt.
  Je Push die fünfzehn festen Welten (`FIXED`, Seiten in je einer Ansicht – die von `NIGHT_PAGES` nur nachts) und vier zufällige; nachts mehr, siehe oben.
  Neue Sonderfälle gehören als Art in `data_worlds.py` (`MORE`), nicht als einzelner Test: dann laufen sie nachts in jeder Kombination)
  Dazu `check_group_choices`: eine Position für eine Kategoriengruppe gibt auf den Cent dieselben Zahlen wie dieselbe für jede Kategorie darin;
  dass die Seite sperrt und zählt wie der Dienst, prüft `test_e2e.GroupPositionBrowserTest` mit beliebigen Folgen (eigener Job im Nachtlauf).
- `test_attacks` (Angriffe und Zerstörungsversuche, Zufallsfälle über den ganzen Dienst auf einer Datenwelt: kaputtes HTTP am Socket
  – Methode, Ziel, Version, Kopfzeilen, die Python nicht liest, doppelte Host/Länge/Token, Längen, die lügen, Chunks, eine zweite
  Anfrage im Körper, Bytes –; ganze Anfragen mit je einem Fehler – keine, gefälschte oder abgelaufene Sitzung, kein oder falsches
  CSRF-Token, fremdes Origin, fremder Host (DNS-Rebinding), Kopfzeilen eines Proxys –; feindliche Werte in jedem Feld jeder Anfrage
  (aus dem Code des Dienstes, `test_settings_values.page_fields`) und in Abfragen – Pfade aus jedem Ordner, Befehle für Shell,
  AppleScript und JavaScript, Markup, Formatzeichen, Unicode an seinen Rändern (einzelne Surrogate, Richtungszeichen), sehr lang,
  tief verschachtelt –; fremdes Gerät ohne Passkey (`MAC_ONLY`, jede Änderung); die Demo (nie die echten Daten); Hochladen mit
  feindlichen Namen und Inhalten (Belege, Kontostände in CSV/Excel samt Zip-Bombe und XML-Entitäten, Pakete, Gedächtnis), eine
  Sicherung, um ein Byte verändert; langsame und viele Verbindungen; Anfragen nebeneinander; beschädigte Dateien – gekürzt, ein
  Bit, leer, Müll, Klartext, ältere Kopie, weg – mit Neustart; die Leser allein mit veränderten Eingaben (CBOR, DER, Passkey-
  Signaturen, Excel, CSV, Sicherungen). Nach jedem Angriff: immer eine Antwort (kein abgestürzter Handler – `handle_error` –,
  nichts hängt), nie 500, nie Pythons eigene Worte in einer Fehlermeldung (`PY_TEXT`), jede Antwort mit den Sicherheits-Kopfzeilen;
  Abgelehntes ändert nichts (Kontors Dateien, MoneyMoney) und verrät nichts; nichts geht nach außen, kein Programm startet außer
  `OWN_PROGRAMS`, kein Pfad verlässt Kontors Ordner (ein Kanarienordner, auf den jeder Pfad der Angriffe zeigt); MoneyMoney bekommt
  nur Erlaubtes; am Ende des Falls Bericht, jede Anfrage der Seiten und ein Neustart. Gefunden damit (3.18.14): einzelne Surrogate
  und tief verschachteltes JSON ließen die Verbindung ohne Antwort enden, der Excel-Leser für Kontostände ohne jede Grenze
  (Zip-Bombe, Zelle in Zeile 999.999.999) und mit internem Fehler bei kaputter Datei, CSV mit losem CR, eine beschädigte Datei
  außer Einstellungen/Zustand/Anmeldung legte bis zum Beiseitelegen jede Anfrage lahm, die sie brauchte, zwei Host-Zeilen
  (die erste galt), Antworten von http.server selbst ohne Sicherheits-Kopfzeilen, Anfragen ohne Status-Zeile (HTTP/0.9) und mit
  Schema und Host im Ziel beantwortet, Host „127.0.0.1:Port@fremd“ als Kontors Name gelesen, Pythons Texte in Meldungen, beliebiger
  Text als Jahr im Namen des Beleg-Exports, Abrufart einer Gruppe, Immobilien-Rechnung ohne Eingaben und ein Objekt als Umsatz-ID
  eines Belegs als interner Fehler. Nach einem Neustart auf beschädigten Dateien prüft er auch: nur Beschädigtes beiseitegelegt,
  nichts Heiles fort, die Geräteliste geschlossen (die unabhängige Prüfung fand, dass die allgemeine Prüfung sie sonst wie jede
  Datei beiseitelegte – dann ging von außen das Passwort allein). Gefundenes nach der Korrektur in `FOUND`; ein Fall: `KONTOR_FUZZ_SEED=<Nummer>`, Zahl der Angriffe
  `KONTOR_ATTACK_STEPS`)
- `test_assistant` (mit `fake_llama.py` statt llama.cpp, Downloads ohne Netz)
- `test_assistant_eval` (Prüfsatz `assistant_eval/`: 74 Aufgaben durch den Assistenten auf der Demo-Welt – jede Musterlösung besteht, keine falsche Antwort; mit echtem Modell nur am Mac, README dort; ändert sich ein Werkzeug oder die Demo-Welt, Aufgaben in `tasks.json` mitziehen)
- `test_tables` (Excel lesen: Werte wie in Excel, Ausschnitte, Summen; abgelehnt: alte/geschützte Dateien, Entitäten, Grenzen, Teile außerhalb; CSV: Trennzeichen, Kodierung, Schreibweise je Spalte, Grenzen; Prüfproben: Summen, Überträge, Soll/Haben, SUMME-Formeln, eine verlesene Zahl, eine verlorene Zeile; Zeilen suchen)
- `test_accounting` (Buchhaltungsdateien lesen und behalten: Zeiträume, SuSa, BWA, Wertenachweis aus erfundenen Firmen (`accounting_worlds.py`) als CSV, Excel und PDF-Seiten, mit verlesenen Zahlen, fehlenden Seiten, Personenkonten, eigenen Summen; `Random`: jeder Saldo wie gebucht oder unter „Zu prüfen“, nie falsch und still – auch in den Formen anderer Programme (`other_shape`: mehrere Salden, nur Bewegungen, Summen mit Nummer) und unter beliebigen Überschriften in beliebiger Folge (`any_columns`, `any_statement`, `any_proof`, `sided_proof` – Wertenachweise mit einer Spalte je Seite: eine Spalte gilt nur, wenn Überschrift oder Zeilen sie belegen, sonst wird gefragt), neue Formen dort ergänzen; `Filed`: laden, ändern, löschen, Sicherung in beliebiger Folge)
- `test_statement` (Bilanz und GuV aus einer SuSa: bekannte Konten beider Kontenrahmen, von Hand gerechnet, jede Abweichung mit Grund auf den Cent; `Random`: jeder Posten wie die Buchungen der erfundenen Firma, dann mit fehlenden Zeilen, umgeordneten Konten, falschem Rahmen)
- `test_examples` (Beispielfragen der Demo ohne Modell, `examples.py`: jede Zahl der Antworten gegen den Bericht der Demo, deutsch und englisch, an zufälligen Tagen – eigener Lauf im Nachtlauf, `KONTOR_DEMO_SEEDS` –, nur in der Demo, die Seite)
- `test_compare` (Nebeneinander, `compare.py`: Zeiträume lesen, gleiche Monate bei einem laufenden Jahr, Monatsdurchschnitt, Prozent bei Kosten, Verlust und fast nichts, Kaufjahr/laufendes Jahr/Plan einer Immobilie, Unbekanntes bleibt unbekannt; ob die Zahlen die der Seiten sind, prüft `test_data_worlds.check_compare` in jeder Welt, auch nachts)
- `test_figures` (Kennzahlen: von Hand gerechnet, was eine BWA nicht druckt, kürzeste Kette, Offenes; `Random`: beliebige SuSa und BWA aus ein bis drei Jahren – jeder Zeitraum, jede Zahl und ihre Teile wie die Buchungen, unbekannt genau dort, wo keine Dateien die Monate verbinden)
- `test_warehouse` (Data-Warehouse: Unterschrift gegen `openssl` geprüft, Einstellungen nur in ihrer Form, feste Abfragen und Kostengrenze, was der abgeschirmte Leser durchlässt, Abruf mit Stand-in für Google in erfundenen Firmen – Seiten, Abbrüche, fehlende Rechte, andere Spalten, neu geladen während des Lesens, eine schlechte Gesellschaft neben guten –, Vorrang und Abweichungen gegenüber einer Datei; Nachtlauf: `Random` mit beliebiger Folge aus Änderungen, Fehlern und Dateien – nie ein halber Monat, jede Zahl wie im Data-Warehouse)
- `test_open_items` (offene Posten: lesen in jeder Form – `accounting_worlds.open_list` –, Fälligkeitsstufen, Abgleich mit der SuSa desselben Tages, welche Liste gilt; jede Zeile wie gebucht oder genannt, nie ein anderer Betrag oder Tag; laufender Saldo je Kunde auf- und absteigend, `so_far`)
- `test_accounting_page` (dasselbe über den Dienst, in der Demo, in Sicherung und Zurücksetzen, und von Hand unter Steuer → Dateien, Bilanz und GuV, Kennzahlen, Mac und iPhone; die gemeinsame Reiterleiste)
- `test_pdf_tables` (Tabellen aus PDFs/Bildern: erfundene Auswertungen über mehrere Seiten, Spalten, Zahlen, Köpfe, schiefe Scans, jeder Fall stiller Falschzahlen aus der Prüfung und aus dem Messen Zelle für Zelle; `LongLists`: Listen mit 16.000 Zeilen ohne Schritt, der mit dem Quadrat der Zeilen wächst, und die Zeitgrenze je Dokument; ein Wertenachweis über 30 Seiten – jede Zeile einmal, jede Spalte, jedes Vorzeichen, keine Zahl, die das Dokument nicht nennt; Zufallstabellen Zelle für Zelle gegen das Gedruckte; `OnMac` läuft im macOS-Job mit dem echten Helfer)
- `test_web` (Internetsuche ohne Netz: Freigabe, Filter, Hosts, Grenzen, eingeschleuste Befehle; Claude: Karte mit dem ganzen Wortlaut, nie ohne Klick, Filter auf die ganze Frage, Tagesgrenze, Fehlerantworten, Schlüssel nirgends; der Leser selbst (`Reader`): Tags, die nichts schließen, abgebrochene Antworten, ein Ende ohne Antwort; `Privacy`: jedes Datum mit Jahr in jeder Form, ohne Jahr nur als Tag einer Person – mit den Suchtexten und Schreibweisen der Prüfungen, die gesperrt sind, und denen, die gehen)
- `test_tour` (Rundgang: jede Seite samt Unterseiten und Reitern hell/dunkel, Mac/iPhone, de/en – Skriptfehler, Überlaufen, Textschlüssel, Kontrast; Raum unter der Seite wie neben ihr (`END_ROOM`; im Nachtlauf bei jedem Scrollen); mit der Tastatur erreichbar (`KEYS`, seit 3.17.140, auch in Seitenfenstern und in jeder Datenwelt): alles, was auf einen Klick etwas öffnet, ist Knopf, Link oder Feld, steht in der Tab-Reihenfolge oder ist Zelle einer Tabelle mit genau einem Halt für Tab und den Pfeiltasten dazwischen (WCAG 2.1.1; `test_clickpaths.KeyboardTest`: Pfeile, Pos1/Ende, Enter und Leertaste öffnen, Esc schließt, der Fokus steht wieder auf der Zelle, sichtbarer Ring – Chromium und WebKit); Bedienstandards (`standards`): Fokus zu sehen auf jedem Bedienelement (`FOCUS`: 3 : 1, nicht abgeschnitten; `test_focus_in_every_scheme`: in allen Farbschemata), Esc und Enter in jeder Frage und jedem Seitenfenster (`dialogs`, `layers`), ohne Bewegung bei „Bewegung reduzieren“ (`MOTION`, `GLIDES`); benannt (`NAMED`, seit 3.17.135, auch in Seitenfenstern, Leisten, Dialogen und in jeder Datenwelt): jedes Bedienelement hat einen Namen für VoiceOver und Sprachsteuerung – Text, Label, `aria-label`, `aria-labelledby`, `title` oder Platzhalter; ein Feld oder Menü nie durch seinen Wert oder seine Auswahl (WCAG 4.1.2); Farbschemata (`ColourSchemes`: vollständig, lesbar nachgerechnet – auch im stärksten Licht, auf Glas, in der eigenen Seitenleiste –, Positionsfarben auseinander wie in Neutral, Akzent nie Rot/Grün, wählbar; `test_colour_schemes`: wählen, merken, neutral drucken, auf den Seiten nichts unter der Richtlinie, was es in Neutral nicht ist); erklärt (`EXPLAINED`, auch in den Seitenfenstern): jedes Bedienelement mit Tooltip oder „?“ – eigenem, dem seines Feldes, seiner Spalte oder seiner Gruppe (Zeile, Leiste, Überschrift, Karte, beschriebene Stelle) –, jede sichtbare Zahl in einer in `docs/ui` beschriebenen Stelle)
- `test_seek` (Schnellsuche: jede Seite, jeder Reiter und jede Beschriftung unter Einstellungen und Konten & Regeln – aus dem Code und
  von der gezeichneten Seite – wird unter ihrem Namen gefunden, jede Stelle geöffnet, markiert und im Bild, ohne etwas zu ändern;
  jede Art von Daten, Tippfehler, Umlaute; nach Bedeutung, auch neben den Suchfeldern (in den Datenwelten `check_meant`); Tasten, VoiceOver, iPhone; zuletzt Geöffnetes; gesperrt nichts; Tempo je Buchstabe. In den
  Datenwelten `SEEK_ALL`, in den Klickpfaden `do_seek`)
- `test_quick_find` (Umsätze und Belege der Schnellsuche: jede zufällige Suche – Wörter, Teile, Beträge, Tage, die Zeichen der Seite – findet genau,
  was die Umsatzseite Zeile für Zeile findet; Beträge und Tage, wie man sie schreibt; Tippfehler; Belege; Unsinn; 100.000 Umsätze unter
  50 ms. In den Datenwelten `check_quick_find`)
- `test_clickpaths` (Klickpfade: Seiten, Dialoge, Seitenfenster und Bezüge – Rechtsklick, „Im Chat fragen“, zurück per Klick – in
  wechselnder Reihenfolge, hell/dunkel, Mac/iPhone, Chromium/WebKit, auf wechselnden Welten: Testwelt, Demo, Zufallswelt aus
  `test_worlds`, leeres Kontor; nachts auf dem Mac etwa jeder dritte Fall in einem Stand-in der Mac-App (`SHELL`: Streifen zum
  Verschieben, Menü mit ⌘), etwa jeder vierte in einem niedrigeren Fenster (`LOW_HEIGHTS`; beides nur aus der Nummer, gefundene
  Fälle laufen wie gefunden); auf dem Mac geht etwa jeder zweite bis dritte Fall zwischendurch mit Tab durch die Seite (`do_tab`: der
  Fokus steht im Fenster, nicht verdeckt, und ist zu sehen – `FOCUS_AT`, `test_tour.FOCUS`), jeder fünfte läuft mit „Bewegung
  reduzieren“ (nichts bewegt sich); nach jedem Schritt kein Skriptfehler, keine waagrechte Scrollleiste, nichts überlappt, nichts
  abgeschnitten, Aufgehendes im Fenster, über den Reitern einer Immobilie die Kennzahlen ihrer Rechnung (`IM_SUM`), jede Kategorie mit ihrem Ort (`CAT_AT`), jeder Knopf und Link mit Hand, in der Mac-App jedes Bedienelement im Streifen ein Klick und
  dort sonst der Pfeil (`BAND`); Esc, Enter und ⌘S wirken; Zustände bleiben beim erneuten Öffnen von Seite und
  Seitenfenster; etwa jeder zweite Fall geht zwischendurch zurück und vor (`do_back`: Pfeil, ⌘[ ⌘], im Browser dessen Verlauf) –
  die Seite steht, wie sie verlassen wurde (Scroll-Position, wie der Test sie beim Wechsel der Adresse sah – `PLACES`, nicht Kontors
  eigene Notiz –, offene Abschnitte), die Mac-App legt nichts im Verlauf an, und in knapp jedem dritten Schritt meldet der Browser
  ihn verspätet (`__lag`, wie auf einem beschäftigten Mac); auf der Hilfe wird oft gesucht (`do_help_search`: kein Buchstabe hält die
  Seite an, Treffer sichtbar, danach alles wie zuvor); ist Auto-Buchungen offen, läuft oft ein Abgleich von selbst, und die Seite muss ihn zeigen
  (`do_booked`); ist Auffällig offen, kommt oft eine doppelt bezahlte Rechnung herein und wird für in Ordnung erklärt (`do_paid`); ab und zu wird eine neue Version gefunden, während eine Seite offen ist – sie bleibt, wo sie ist (`do_new_version`). Ein Fehler nennt Fall, Ansicht und jeden Schritt: `KONTOR_FUZZ_SEED=<Nummer>`; von Hand 3 feste
  (`KONTOR_CLICK_SEEDS`), auf GitHub nur nachts, so viele, wie passen; Gefundenes nach der Korrektur in `FOUND_CLICKS`. Den Weg eines
  bestandenen Falls zeigt `KONTOR_CLICK_LOG=1` mit `-s`; was sie fanden, hält `FoundTest` fest: Menü am iPhone mit esc und
  Tipp auf die offene Seite, über der Assistenten-Seite, Demo ohne Wertpapiersuche; Skala auch für einen gleichbleibenden,
  nicht runden Wert (sonst `NaN`), Zahlen der Übersicht neben dem Assistenten in ihren Karten, Kopf der ersten Bilanzspalte am iPhone,
  Weg in die Demo mit noch laufenden Anfragen der eben gesperrten Sitzung (ihre 401 sind kein Fehler, alles danach zählt);
  `FoundAtNightTest` (erste ganze Nacht, 3.17.71): eine wieder geöffnete Seite steht, wo sie verlassen wurde – auch wenn Diagramme
  ihre Höhe erst danach bekommen oder Teile nachkommen (Vorschauen der Buchungsregeln); Karte der Übersicht und Suchwort der Hilfe
  führen weiter an ihre Stelle; Bereichsknöpfe eines Diagramms auch ohne Werte im Zeitraum; Seitenfenster nach Klick daneben
  sofort wieder zu öffnen; langer Titel neben dem ✕. Was die Nacht fälschlich meldete, prüft der Lauf seitdem richtig: nur
  Sichtbares wird angeklickt (Inhalt zugeklappter Karten hat in Chromium Maße), Formen eines Diagramms dort, wo sie gezeichnet
  sind, ein mit „…“ gekürzter Text in einem Knopf gilt nicht als abgeschnitten, die Stelle einer Seite wird nur mit ihrer zuletzt
  verlassenen Ansicht verglichen, gespeicherte Regeln machen jeden gemerkten Zustand ungültig, die Demo führt Links zu
  Einstellungen/Einrichtung/Protokoll zur Übersicht; seit 3.17.89: was in einem zugeklappten Abschnitt (`<details>`) der Seite steht,
  gehört nicht zu ihrem verglichenen Zustand – Kontor klappt Abschnitte zu, sobald eine andere Seite offen war –, und eine Seite,
  die dadurch kürzer ist als ihre gemerkte Stelle, darf an ihrem Ende stehen; seit 3.17.96: eine Form wird auf einem ganzen Pixel
  angetippt, dessen Nachbarn sie auch treffen – WebKit tippt auf ganze Pixel, eine haarfeine Form lässt der Lauf aus; jeder
  ResizeObserver der Seite wirkt erst im nächsten Frame – `CheckerTest`; seit 3.17.107: was nach dem Lesen einer Antwort oder
  Datei weiterläuft, läuft in einer eigenen Aufgabe (`bodyOf`, `api`) – WebKit führte es sonst oft mitten in der Auslieferung
  der ResizeObserver aus, und die dort gezeichnete Seite meldete „ResizeObserver loop …“ – `test_e2e.SafariAfterTheBodyTest`; seit 3.17.156: die Tippfläche eines Hakens über dem Text seines eigenen Labels überdeckt nichts (aus der Zeit der 44 pt am iPhone, bleibt als Regel), ein Klick, den Playwrights Wiederholungen unter eine stehenbleibende Spalte scrollen, wird übersprungen – `CheckerTest`). Gezielt eine Ansicht prüfen, wo die Nacht meist findet
  (iPhone, WebKit): Nummern vorab mit `Case(<nummer>, True)` auswählen und als `KONTOR_FUZZ_SEED=<a>,<b>,…` laufen lassen
  `LeaseOrderTest`: ein Mietvertrag in beliebiger Reihenfolge bearbeitet, die Anfragen verschieden lange unterwegs (Felder, zu- und
  aufklappen, „Eintragen“) – am Ende steht, was zuletzt getippt wurde, und die eingetragene Mietstufe genau einmal.
  `SettingsOrderTest`: die Einstellungen, die sich selbst speichern, in beliebiger Reihenfolge – tippen, Feld verlassen oder nicht, die
  Seite im Hintergrund neu geladen, weg und wieder zurück –, am Ende steht überall, was zuletzt getippt wurde.
  `PropertyOrderTest`: dasselbe mit Name, Anschrift und Notiz einer Immobilie (jedes Speichern zeichnet die Seite neu).
- `test_findable` (auffindbar: je Abschnitt der Hilfe Suchwörter, wie der Nutzer sie sagt, in `tests/search_words.json` – die Suche der Hilfe-Seite (unter den ersten drei, springt zum besten) und `search_help` (unter den vier Treffern) finden ihn; jeder Abschnitt und Anker der Hilfe ist Ziel eines „?“ oder Links aus Kontor; beide Suchen falten gleich (Füllwörter aus `memory.STOP`, Endungen). Fehlt ein Treffer: das Wort des Nutzers in den Abschnitt schreiben, nicht die Suche verbiegen; neuer Abschnitt der Hilfe: dort zwei, drei Suchwörter eintragen; am iPhone ist keine Spalte einer Tabelle der Hilfe schmaler als ein Wort darin – `PageReads`)
- `test_fuzz`, `test_privacy` (nichts Persönliches im Repo: IBANs, E-Mail-Adressen, Benutzerordner – `found_in`; läuft in `release.py` bei jeder Version, dieselben Muster für Betreff und Changelog-Punkte; eine IBAN auch klein geschrieben oder mit anderen Trennzeichen; was nur so aussieht, geht durch – `icon@2x.png`, `git@github.com:…`, `/Users/runner` (nur als ganzer Name), ein Hash, zwei Buchstaben vor Jahreszahlen: eine IBAN ist es mit einem Land, das IBANs hat, auch mit geänderter Ziffer, sonst nur mit passender Prüfziffer – `test_what_only_looks_like_it_passes`), `test_security` (Sperre, Datenschlüssel, Belegordner; `NothingGoesOut`: welche Teile ins Netz können, zu welchen Hosts, welche Programme sie starten – ein neuer Weg nach außen wird dort eingetragen; jeder Aufruf nach außen – `urlopen`, `urlretrieve`, `open` eines `build_opener`, `HTTPSConnection`/`HTTPConnection`/`create_connection` und das `connect` eines Sockets außer `LOCAL`, Git mit Netz, der abgeschirmte Leser – nur in einer Funktion, die ihn ins Protokoll schreibt – `LOGGED`; unter jedem Namen: `import subprocess as sp`, `from subprocess import run`, `from urllib.request import urlopen as …` zählen wie ausgeschrieben – `test_a_way_out_under_another_name_trips_too`)
- `test_netlog` (jede Verbindung ins Internet eine Zeile im Protokoll: Format, nur Host bzw. fester Pfad, nie Abfrage, Suchbegriffe, ISINs, Frage oder Schlüssel; Scheitern als Warnung; je Weg – Update, Downloads des Assistenten und des eigenen Pythons (Zeile beim Schließen; Netz bricht ab, Nutzer stoppt, zu früh geschlossen: Warnung mit „wie viel von wie viel“), OpenFIGI (neutrale Kennung, keine Weiterleitung), abgeschirmter Leser mit Suche, Claude, Preisindex, nicht gestartet, ohne Antwort geendet, abgebrochen – über Stand-ins, ohne Netz; die Zeilen für „Internet“ aus der ganzen Datei samt Traceback; die Seite in node: hervorgehoben in jeder Ansicht, „Internet“ allein)
- `test_update_guard` (Prüfung vor dem Update: untergeschobene Änderungen werden gefunden, gewöhnliche nicht; Einstufung – Untergeschobenes bleibt kritisch, Geändertes an bestehenden Wegen und der Filter der Internetsuche zu prüfen, nachweislich Strengeres ohne Freigabe; nur was einen Aufruf nach außen erreicht, fragt (nicht die anderen Einträge einer Tabelle von Funktionen; eine sofort aufgerufene Tabelle, ein Verteiler, Methoden und verschachtelte Prüfungen fragen weiter); Erklärung und Zeilen je Eintrag; Warten und Freigabe, Archiv und Git-Klon)
- `test_hooks` (auf Wegwerf-Repositories – Lagebild (`Briefing`, `TestsOnGitHub`: auch abgebrochene Läufe sind rot, die neueste Korrektur zählt, ein flacher Klon behält einen gemeinsamen Stand mit `main`); die Push-Prüfung, die Git selbst aufruft (`.githooks/pre-push`: bei jeder Schreibweise des Befehls, neuester `main`, Versionskette, verlorene Zeilen, `KONTOR_PUSH_OK=1` nur für verlorene Zeilen, eine kaputte Prüfung lässt nichts durch); der Guard des Chats (`PushGuard`: jede Schreibweise von Push und Reset, Force-Varianten, `--no-verify`, `core.hooksPath`, `git send-pack`, `gh api … git/refs`, auch mit gekürzten Optionen, Rückstrich im Wort und jeder Form von `git config`, jede gesperrte Zeile auch hinter einem Here-String und hinter `$'…\'…'`; ein Push-Ziel mit Variable oder `*`; GitHubs Schnittstelle schreibt nichts am Hook vorbei; eine sehr lange Zeile wird in ihrer Zeit gelesen oder gesperrt; Zeilen aller Versionen seit dem Ausgangsstand; das übliche Zusammenfassen mit `git merge-base` darf; `ShellLines`: wie er eine Befehlszeile liest – Here-Dokument (auch mit Endmarke in Stücken), `<<<`, `(( ))`, `$'…'`, welches Wort das Programm ist; `MacGuard`: die drei Regeln für den Mac bei jedem Werkzeug, das ihn erreicht, auch bei geteiltem Pfad, anderer Quotierung, Platzhaltern, Kleinschreibung und nach `cd`, die Ordner darüber und der Heimordner nie als Ganzes, gewöhnliche Arbeit am Mac bleibt frei (Programmordner, LaunchAgents, was ein `Edit` schreibt); er wird für jedes Werkzeug gefragt; `ReadGuard`: große Dateien); `release.py` (`ReleaseScript`: ein Commit je Version, schnellerer Chat, Konflikt mit der fremden Version benannt, bewusst geänderte Zeilen dürfen, beim Konflikt verlorene fremde Zeilen sperren (fein: was die fremde Version in die Zeile schrieb – ein Absatz, den beide geändert und zusammengeführt haben, geht ohne Ausnahme; `AddedParts`), rote Prüfung, Persönliches in Dateien, Betreff oder Changelog-Punkten, flacher Klon ohne gemeinsamen Stand, eine Ablehnung von GitHub im Wortlaut, Push ohne Antwort, kaputtes `affected.py`, Tests mit der neuen `VERSION`, ein Versions-Commit bleibt nie liegen – Sperre bricht, Aufruf abgeschnitten, hart beendet (auch bevor es ihn gibt) –, einer von Hand wird nicht ungefragt ersetzt, die genannte Anweisung führt immer heraus, `--tests` wie in einer Shell geteilt, ein Git-Worktree; überholt: nur nachgeprüft, was die neuen Versionen mitberühren, auch was die
eigene Änderung von ihnen nutzt (eine umbenannte Funktion, ein umbenanntes Modul), eine Datei, die beide geändert haben und Git
ohne Konflikt zusammenführte, wie eine der neuen Versionen, alles neu bei einem anders gelösten Konflikt oder neuem `affected.py`; eine laufende Prüfung läuft zu Ende, statt neu zu beginnen; eine lange
Datei nach Klassen in Teilen nebeneinander, geerbte Tests mit, ein roter Teil mit Namen); `Affected`: was eine Datei liest, läuft mit ihr)
- `test_workflows` (Workflow-Dateien: kein Schlüssel doppelt, kein „: “ in einem Wert ohne Anführungszeichen – sonst startet GitHub gar keinen Lauf, wie nach 3.17.21 und 3.17.64; `continue-on-error` nur am Schritt mit dem echten llama.cpp, mit Warnung in der Zusammenfassung; `NightJobs`: jeder Job der Nacht fährt genau einen Zufallstest, jeder Zufallstest hat einen Job, seine Zeit passt in die Grenze des Jobs; `PushJobs`: jede Testdatei in genau einem Teil; `Night`: GitHubs eigener Zeitplan, 3:05 Europe/Berlin, und der Start von Hand; `Browsers`: ein fehlender Browser ist auf GitHub ein Fehler)
- `test_passkeys` (Zugang vom iPhone: CBOR/COSE/DER streng, ECDSA mit RFC-6979-Vektoren, Registrierung und Anmeldung mit einem Software-Passkey samt allen Fehlfällen, Link und Herausforderungen, QR-Code – von einem eigenen Leser der Tests zurückgelesen wie von einem Scanner (`qr_read`, ohne Fremdbibliothek und ohne die Tabellen von `qr.py`: jede Länge bis 213 Bytes, jede Maske, Muster, Format- und Versionsbits, Reed-Solomon je Block; ein falscher Code wird abgelehnt); über HTTP Hinzufügen, Face-ID-Anmeldung, jede Änderung nur bestätigt und nur für genau diese Anfrage, jede POST-Anfrage, `MAC_ONLY`, Entfernen beendet Sitzungen, nach Neustart, Demo, Zurücksetzen; die Anmeldung am iPhone in Zufallsfolgen – `SignInPaths`: Face ID von selbst beim Öffnen und bei der Rückkehr, nie direkt nach dem Sperren, nie doppelt oder in einer Schleife, abgelehnt still; nachts ein eigener Job; Gefundenes nach der Korrektur in `FOUND_SIGN_IN`, bei jedem Push gelaufen)
- Sperren während der Anmeldung (`test_passkeys`, `LockWhileSigningIn`): eine ihrer Anfragen gehalten – unterwegs oder mit ihrer Antwort –, die auf der Anmeldeseite gewählte Sprache unterwegs (vom iPhone auch mit offener Face-ID-Frage), am Mac oder vom iPhone, gesperrt mit ⌘L oder am Mac (bemerkt von der nächsten oder der gehaltenen Anfrage), die Ausgangssprache je Fall fest; danach steht die Anmeldung ohne Neuladen, ohne Fehlerzeile, nichts dahinter gezeichnet, und nach der nächsten Anmeldung sprechen Seite und Dienst die gewählte Sprache (`KONTOR_CLICK_SEEDS`, nachts mehr und neue)
- `test_python` (Kontors eigenes Python – `pyboot.py`, `pyruntime.py`, `pyselftest.py`: laden, prüfen, auspacken, ausprobieren, umstellen, und bei jedem Fehler weiter im Python des Starts; mit Stand-ins, nichts wird geholt; mit dem echten Build, wo er bereitliegt (`KONTOR_PYTHON_ARCHIVE`); der Starter läuft mit Python 3.9 – eigener Teil auf GitHub, in `release.py` bei geändertem Starter; dort laden auch die Befehle der Kommandozeile, die im Python des Macs laufen: `kontor.py version` und was `install`, `open`, `uninstall` laden (`service`, `pyruntime`, `mac_app`); `Guard`: was die Update-Prüfung dazu meldet)
- `test_harden` (Apples Hardened Runtime – `harden.py` und wo es wirkt: nur Ausnahmen aus `ENTITLEMENTS`, nie `NEVER`, Stufen mit den wenigsten zuerst, die erste, die ihre Prüfung besteht, sonst die bisherige Signatur; der Starter mit gehärtetem Zwilling, Rückfall auf das ungehärtete Programm und das Python des Macs (`starter_case`, nachts mit Zufallsfällen); Python-Zwilling mit Selbsttest, llama-server-Zwilling mit dem Stand-in (`hardened-refuses`, `hardened-broken`); die Zeilen unter Einstellungen → Updates, auch im Browser; nur Kontors eigene Programme signiert (`_program`); der Dienst startet einmal neu im Zwilling, nie in einer Schleife; Mac-App und Touch-ID-Helfer nur einmal signiert, ein älterer Belegleser gehärtet statt neu übersetzt, seine Prüfung (leere Eingabe: kein Text, sonst der Grund in seinen eigenen Worten – `reader_case`, nachts mit Zufallsfällen); zwei Prozesse schreiben `.hardened.json` zugleich; codesign selbst nur am Mac: `tests/mac_harden.py` – kein Anhängen per `lldb -p`/`task_for_pid`, auch nicht als root bei eingeschaltetem SIP, jeweils mit Gegenprobe (`control`), die Helfer gehärtet und arbeitsfähig)
- `test_mac_model` (nur im macOS-Lauf, von Hand `python3 tests/test_mac_model.py -v Rules`: das Modell in seiner Abschirmung – kein Netz außer der eigenen Socket-Datei (`Rules`), das echte llama.cpp mit einem winzigen Modell über diese Datei (`RealLlama`, braucht GitHub und Hugging Face))
- `affected.py` (kein Test): nennt die Testdateien, die eine Änderung betrifft – für den lokalen Lauf vor dem Push (`test_hooks.Affected`; eine neue Testdatei, die Dateien von `web/` liest, gehört in `TEXTS`)
- `test_components` (Fremdes benannt: jedes Modell der Listen mit Lizenz, jede Bibliothek mit Eintrag – Name, Version, Lizenz, Herkunft, abgeschirmt)
- `test_property_years` (Rechnung je Immobilie, von Hand gerechnet auf den Cent: GbR mit zwei Gesellschaftern und zwei Darlehen ab dem Kauf mitten im Jahr samt Plan und laufendem Jahr, Verkauf mitten im Jahr, nur geplant, ohne Kalkulation, Umsatzsteuer zugeordnet oder nicht, Jahreswechsel, Rücklage der Gemeinschaft und § 82b, zwei Immobilien, fremde Währung, Unbekanntes benannt, Excel; was immer gilt – gleich Steuer, Cashflow, Bilanz und Kalkulation –, prüfen `test_worlds.check_years` und `check_years_excel`: auch an den zufälligen Verläufen (`test_cashflow.PropertyLikeADepot.test_random_property_lives`) und an jeder Zufallswelt (`test_data_worlds.check_property_years`), beides auch nachts)
- `test_reminders` (Hinweise von selbst: fällige Voranmeldungen – ohne je eine Abgabe, ab der ersten Abgabe, Monate nach Quartalen, über den Jahreswechsel –, endende Zinsbindung, getilgt oder verkauft, Unlesbares, die Schalter; `StandsOut`: Zahlungen, die auffallen – je Art was gemeldet wird und was still bleibt, Zufallsjahre ohne Fehlalarm, ein eingebauter Fehler wird gefunden, nur er: `random_payments`)
- `test_deadlines` (Fristen & Termine: je Quelle der Tag – Wochenende, Feiertag, Jahreswechsel, 29. Februar –, Überfälliges, Haken, eigene Termine, was
  gespeichert wird; die Kalenderdatei nach RFC 5545 mit eigenem, strengem Leser (`read_calendar`) – Zeilenlänge, Zeichen, stabile UID, ohne Namen;
  Zufallswelten: `test_data_worlds.check_deadlines`)
- `test_vat_rent` (Umsatzsteuer bei Soll-Versteuerung aus den Mietverträgen: von Hand gerechnete Fälle auf den Cent – Vorauszahlung, Teilzahlung, Überzahlung, Rücklastschrift, Nachzahlung, Nebenkostenabrechnung, Mieterwechsel, Uneinbringlichkeit und spätere Zahlung, Wechsel Ist/Soll, ohne Vertrag, nie doppelt –; Zufallswelten mit eigenen Nachtjobs: jede Kennzahl je Monat gegen eine zweite Rechnung allein aus dem Gesetz, Soll = Zahlungen, wenn alle pünktlich zahlen, Quartal und Jahr = Summe der Monate, jede Zahlung genau einmal, abgeglichen wie im Reiter Mieter; neben E-Rechnungen: keine Kennzahl der einen Seite ändert die der anderen; Mieter, die am Ende genau zahlen, was sie schulden, unter beliebigem Verwendungszweck – erwartet allein aus dem, was geschah, ohne den Abgleich zu fragen: Summen auf den Cent, nichts offen, ein abgegebener Monat ändert sich nicht mehr)
- `test_setup` (Einrichtung: der Stand jedes Schritts – `App.setup_steps` – leer, Schritt für Schritt, mit neuem Konto, mit neuer Kategorie – nur nach ihrer Kennung: umbenannt, verschoben, neu angelegt an gleicher Stelle, neue Gruppe; `random_trees` –, mit Fehlern und Warnungen, gleich mit „Einrichtung prüfen“; der ganze Weg im Browser von der leeren Installation bis zum Abschluss, danach nur Neues; auf jeder Zielseite die Leiste gegen den Dienst, an derselben Stelle). Zufällig: `test_setup.test_random_ways` (Zufallswege durch Zufallswelten, Mac und iPhone, eigener Nachtjob), `test_sequences.check_setup` nach jeder Bearbeitung
- `test_plan_names` (Planung folgt umbenannten Konten, Bereichen, Immobilien und Kategorien: Zeilen, Darlehen, Wertentwicklung; getauschte und doppelte Namen – auch nur vorübergehend –, ein Konto, das heißt wie die Zeile eines anderen, gleichnamige Kategorie, fehlgeschlagener Bericht, alte Sicherung, Unlesbares; im Bericht mit beschädigter `plan.json`). Zufällig: `test_cashflow.test_random_plans_add_up` (nach dem Umbenennen dasselbe Ist und derselbe Plan auf den Cent; trägt danach ein anderes Konto den Namen eines Bereichs, ordnet der Bericht dessen Buchungen anders zu – dann zählen die Zeilen mit gleichem Ist), `test_sequences` (`planning`: Wert eingeben, Konto in MoneyMoney umbenennen)
- `test_price_index` (Bilanz in heutiger Kaufkraft: mitgelieferter Index ohne Lücke und gleich den Jahreswerten von Destatis, Faktor je Monat – nach dem Index die Inflation der Planung, vor 1991 unbekannt –, umgerechnete Bilanz mit aufgehenden Summen in Zufallsfällen, Abruf bei der Bundesbank fest und geprüft – Lücke, Sprung, fremde Reihe, neues Basisjahr angekettet, Fehler behalten das Bekannte –, wann Kontor fragt; Dienst: auf Abfrage der Seite und – solange ein Mietvertrag dem Index folgt – vom Zeitplan, nie in der Demo, nie abgemeldet, nie während MoneyMoneys Datenbank gelesen wird, höchstens einmal je 20 h auch ohne gespeicherten Versuch, Excel wie die Seite; Schalter im Browser)
- `test_logging` (Protokoll klein und lesbar: eine Datei, die ihr Neuestes behält, keine Zeile je Abfrage, gesperrtes MoneyMoney einmal, keine Pfade)
- `test_mac_webview` (nur im macOS-Lauf: jede Seite in macOS' WebKit mit `mac_webview.swift` – echter Rechtsklick, Bezug bleibt Zelle bzw. Zahl;
  `InTheApp`: die Mac-App selbst – ihr Code, statt seines Starts `mac_app_drive.swift` dahinter –, bedient mit Menü, Tasten, Zwischenablage
  und Mausrad: jeder Befehl der Seite einmal im Menü, jedes Kürzel wirkt genau einmal, Kopieren und Einsetzen, IBANs je Zeile, ein Bild als
  Beleg. Ein neues Kürzel oder ein neuer Menüpunkt: dort ein Schritt. `TheDriver` prüft überall, dass der Treiber noch zum Code der App passt)
- `test_receipt_text` (Belege: was ihr Text sagt und zu welchem Umsatz sie gehören, erfundene Belege – die Summe als Liste aller Belegtexte aus den Prüfungen (`TOTALS`): was das Summenwort nennt, sonst keine; Sandbox und Grenzen der Texterkennung, soweit Linux sie prüfen kann; Belegart und Rechnungsdatum: was der Text vorschlägt – nie ein falsches Datum –, gesetzt, mehrere auf einmal, im Hintergrund gelesen; Zufallsfälle im Nachtlauf)
- `test_einvoice_read` (E-Rechnungen: jedes Format – CII, UBL Invoice und CreditNote, in einer PDF –, Gutschrift, mehrere Sätze, Reverse Charge, Anzahlung, Kodierungen; jede falsche Summe erkannt, Doppeltes abgelehnt; Entitäten, Tiefe, Größe, Kodierung; als Beleg abgelegt, gelesen, mit dem Text der PDF verglichen; Zufallsfälle im Nachtlauf: erzeugt, zurückgelesen, auf den Cent – ein geänderter Betrag nie still verwendet, der Umsatz unter vielen gefunden. Erzeuger: `einvoices.py`, unabhängig vom Leser geschrieben, seine Dateien an den amtlichen Regeln (XSD, Schematron) geprüft)
- `test_ui_docs` (`docs/ui`: jede Stelle mit `data-ex` beschrieben, jede Beschreibung gehört zu einer Stelle, jede Datei zu einer Seite)
- `test_memory` (beschädigte Datei, Steckbrief in seiner Grenze, Suche und Passendes zur Frage in ihren Grenzen, Suche in gespeicherten Verläufen (`Talks`), kein Werkzeug schreibt, Vergessenes auch aus dem Protokoll und der Unterhaltung, Sicherung, Export und Import (`Carried`: hin und zurück, jede Notiz geprüft, ganz oder gar nicht, Doppelte, Listen von anderswo, fremde und beschädigte Dateien, Grenzen), nur am Mac, nie in der Demo, Liste im Browser; `Major318`/`Major318Chat`: Zugangsdaten in Worten samt gewöhnlichen Sätzen, die bleiben – die Satzlisten in `tests/credential_sentences.py` (zweite und dritte Prüfung vor 3.18.0): jeder Satz der einen abgelehnt, jeder der anderen erlaubt, die schnelle Vorprüfung übersieht keinen, lange Texte bleiben schnell –, Vergessen samt ersetzter Fassungen, eine mittlere Fassung zurückgenommen, „aus der Antwort“ über Sicherung und Import, Vergessenes nicht aus einer älteren Sicherung (und die Seite sagt, wie viele Notizen draußen blieben und warum), Zurücksetzen auch, wenn sich die Liste des Vergessenen nicht schreiben lässt)
