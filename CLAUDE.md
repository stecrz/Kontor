# Kontor – Regeln für Claude

Kontor ist ein lokaler Dienst (Python, nur Standardbibliothek) mit Web-Oberfläche (`web/`), der auf den Daten von
MoneyMoney (macOS) arbeitet. Er läuft als launchd-Dienst beim Nutzer und startet sich selbst neu, sobald sich `VERSION` ändert.
Er läuft in seinem eigenen, aktuellen Python in seinem Ordner (bei der Installation geladen, siehe Sicherheit); Apples Python 3.9
startet nur den Starter – keine Rücksicht mehr auf 3.9 im übrigen Code, außer dass er dort lesbar bleibt: Installation und
Kommandozeile laden ihn im Python des Macs, bevor es Kontors eigenes gibt (`test_python`, „what the other commands load“).
Der Nutzer will Ergebnisse, keine Zwischenstände: selbstständig arbeiten, fragen nur bei echten Produktentscheidungen.

## Ziel
Kontor wird der digitale Finanzchef (CFO) des Nutzers: Überblick über sein Privatvermögen und die Gesellschaften dahinter
(Beteiligungen, Immobilien, Darlehen – von der GbR bis zur GmbH mit etwa 100 Mio. € Umsatz), Firmenwerte, die anteilig ins
Privatvermögen fließen, die Gesellschaften selbst führen (Steuer, Umsatzsteuer, Nebenkosten, Ausschüttungen; Zahlen aus DATEV
über das Data-Warehouse) – und im Kern ein lernender KI-Assistent, der sich erinnert, von selbst auf Wichtiges hinweist und
Routine abnimmt. Kein Haushaltsbuch. Rangfolge: Sicherheit, Privatsphäre, Kontrolle, Nachvollziehbarkeit, dann Komfort – alles
lokal, nichts nach außen; die KI schlägt nur vor, ausgeführt wird erst nach dem Klick des Nutzers (einzeln oder als einmal
bestätigte Regel). Ausführlich mit Leitlinien, Entscheidungen, Reihenfolge und Offenem: oben in `ROADMAP.md`. Vom Nutzer
entschiedene Änderungen an den Regeln unten stehen dort unter „Entschieden“; sie gelten, sobald umgesetzt, und kommen dann hierher.
Ziel, Leitlinien, „Entschieden“ und „Offen“ ändert nur der Nutzer (oder ein Chat auf seinen Wunsch); bei Konflikten immer erhalten.
Entschiedenes nie löschen – auch Abgelehntes, immer mit dem Grund –, nach der Umsetzung „(umgesetzt in dieser Version)“ anhängen (die Nummer setzt `release.py` beim Veröffentlichen – keine eigene Version dafür). `GoalTests` in `tests/test_rules.py` hält nur das Gerüst fest – die vier Überschriften und die Kernsätze von Ziel und Leitlinien –, nicht jeden Eintrag: erhalten bleibt er nur, wenn niemand ihn löscht.

## Arbeitsweise
- **GitHub ist das einzige Gedächtnis**: Jeder künftige Chat kennt nur, was im Repo steht. Deshalb kommt mit derselben Version
  ins Repo, von selbst: jede Entscheidung des Nutzers samt Grund – auch jede Ablehnung (`ROADMAP.md`, „Entschieden“/„Offen“; er
  will nichts zweimal sagen müssen) –, jede neue Regel und jeder geänderte Ablauf (`CLAUDE.md`, Skills, Hooks, Tests), jedes
  geänderte Verhalten (siehe „Was wo gepflegt wird“). Vor jeder Version fragen: Würde ein neuer Chat mit nur diesem Repo richtig
  weiterarbeiten? Das Repo ist öffentlich: nie etwas Persönliches (siehe Sicherheit).
- **Fachlich nach Standard**: Rechnungslegung, Steuer, Bewertung und Kennzahlen so, wie man es professionell macht – herleiten, bei
  Bedarf recherchieren. Eine beiläufige Bemerkung des Nutzers ist kein Auftrag, davon abzuweichen: den Standard umsetzen und den
  Unterschied in einem Satz nennen. Antworten an ihn kurz.
- **Die Zuordnung zählt, nicht der Name:** Wie eine Kategorie heißt und wo sie steht, macht nur Kontors ersten Vorschlag; was der
  Nutzer zuordnet, gilt überall, und Umbenennen ändert keine Zahl. Im Code den Namen einer Kategorie nie selbst deuten, nur über
  `report.reader` (`test_notations.AnyTree`).
- Regeln (hier, `docs/rules/`, Skills) ohne Herkunft und Datum – nur der Grund, wo er etwas erklärt; wer was wann entschieden hat,
  steht in `ROADMAP.md` („Entschieden“).
- `ROADMAP.md`: was offen ist und wann es fertig ist. Erledigte Punkte dort streichen (das Erledigte steht im `CHANGELOG.md`),
  Entscheidungen bleiben.
- Ein Chat je Aufgabe (der Nutzer startet Paralleles selbst). Mehrere Aufgaben in einer Nachricht: nacheinander, je Teil eine
  kleine Version. Unteragenten nur für die unabhängige Prüfung (`reviewer`) oder eine lange, abgetrennte Suche – jeder liest neu.
- Skills (`.claude/skills/`): `feature` (Punkt umsetzen), `ui-check` (Oberfläche ansehen), `release` (jede Version abschließen),
  `major` (großer Versionssprung). Agent `reviewer` (unabhängige Prüfung).
- Werkzeuge (Python wie auf GitHub, Python 3.9 für den Starter, Chrome, ESLint, sqlcipher): `.claude/tools/setup.sh` läuft beim
  Start jeder Sitzung von selbst im Hintergrund (Ergebnis in `/tmp/kontor-setup.out`); meldet `release.py`, dass etwas fehlt: von Hand.
- Leitplanken (`.claude/settings.json`, `.claude/hooks/`): Sperren für Kontors Datenordner, MoneyMoneys Datenbank, Überweisungen,
  Force-Push und das Ganzlesen großer Dateien; keine MCP-Dienste gesperrt (die Ersparnis war gering, nichts soll später fehlen);
  Versionskette vor jedem Push; Lagebild zu Beginn jeder Aufgabe; Erinnerung, wenn eine Änderung nicht abgeschlossen ist.

## Sparsam arbeiten
Credits nur, wo sie etwas bringen – ohne Abstriche bei Sicherheit und Korrektheit. Jeder Schritt eines Chats liest den ganzen
bisherigen Verlauf neu – Kosten wachsen mit Länge des Verlaufs × Zahl der Schritte.
- Diese Datei liest jeder Schritt mit: hier nur Regeln, die jeder Chat braucht; Nachschlagewerk in `docs/rules/`.
- Große Dateien (`web/app.js`, `src/assistant/assistant.py`, `src/server/service.py`, große Tests, Hilfe) nie ganz lesen:
  `grep -n`, dann Read mit `offset`/`limit` um die Stelle (der Guard sperrt sonst ab 100 KB). `ROADMAP.md`, `docs/rules/*.md`:
  nur den Abschnitt.
- Prüfen und Veröffentlichen mit `.claude/tools/release.py` – ein Aufruf statt vieler Schritte. Nicht auf GitHub warten: ein
  roter Lauf erscheint im Lagebild des nächsten Chats (siehe Parallele Chats). Nie `sleep`, nie wiederholtes Nachsehen.
- Ausgaben klein halten: lange Befehle in eine Datei, dann nur `tail`/`grep`.
- Was erst der große Versionssprung braucht (englische Hilfe, README, Bilder, `HIGHLIGHTS.md`, Gesamtprüfung), nicht in kleinen
  Versionen – aber alles, was Fehler verhindert, in jeder.

## Prüfen – zwei Stufen
Auf GitHub zwei Arten, je ein Workflow: jede Version gleich, ob klein oder groß, in wenigen Minuten
(`.github/workflows/tests.yml`: alle Tests in Teilen nebeneinander, Kontors Python und 3.9 für den Starter, Chrome und
Safari-Engine, macOS mit Mac-App und Abschirmung); jede Nacht stundenlang 1000 feste und neue Zufallsfälle, Klickpfade
durch die Oberfläche und Angriffe auf den Dienst (`.github/workflows/nightly.yml`: GitHubs Zeitplan 3:05 deutscher Zeit, oft verspätet – hingenommen);
Einzelheiten: `docs/rules/tests.md`. Was Claude selbst prüft und mitpflegt, hängt von der Stufe ab:

| | Kleine Version (dritte Stelle) | Großer Versionssprung (zweite Stelle) – Skill `major` |
|---|---|---|
| Tests | neue Tests für jede Änderung (Normal-, Sonder-, Fehlerfall; Rechenlogik mit Abstimmung auf den Cent), immer auch Fälle im Nachtlauf; `release.py`: Code-Checks, betroffene Tests ohne Browser – bei geänderter Seite (`web/`) die Seiten-Tests in Chromium –, Rechenlogik mit 400 Zufallsfällen, Starter mit Python 3.9, nichts Persönliches (auch in Betreff und Changelog), neue Browser-Tests der Änderung über `--tests` | GitHub und der letzte Nachtlauf grün; zusätzlich eigene Sonder- und Fehlerfälle, alte Funktionen gezielt nachgeprüft |
| Ansehen | geänderte Seite mit `ui-check` (Mac hell, iPhone dunkel) | jede Seite hell/dunkel, Mac/iPhone; Verlinkungen, Hilfe-Icons, Tooltips |
| Unabhängig | `reviewer` bei neuen Wegen nach außen, Schreiben nach MoneyMoney, Zugang und Daten | `reviewer` auf alles seit dem letzten Sprung, auch Rechenlogik |
| Mitpflegen | Texte und Tooltips de + en, `docs/ui`, deutsche Hilfe (nur der betroffene Abschnitt, nur wenn sich Bedienung oder Verhalten ändert), Fahrplan | englische Hilfe (alle seit dem letzten Sprung geänderten Abschnitte), README, Bilder für Hilfe und README, `HIGHLIGHTS.md`, Einheitlichkeit |

**Ein Fehler steht für seine Art:** Zuerst der Test, und nie nur für den gemeldeten Fall, sondern für alle Szenarien derselben Art – ein
Vorgang als Wahrheit, auf jede Art gebucht oder eingegeben, die ein Mensch wählen kann, und jede Stelle, die ihn liest, muss sie zeigen
(oder fragen, nie still falsch sein). Für Buchungen: `tests/test_notations.py` (`docs/rules/tests.md`, „Was Buchungen bedeuten“).

**Nachtlauf für jede Funktion:** Jede neue oder geänderte Funktion bekommt Fälle in den Tests des Nachtlaufs (Zufallswelten,
Klickpfade, Bearbeitungsfolgen, Einstellungen, Rechenfälle – wo was hingehört: `docs/rules/tests.md`, „Nachtlauf für jede
Funktion“), nicht nur einen festen Test. **Tests werden nie gelöscht oder abgeschwächt** – nur, wenn sicher ist, dass der Test
selbst falsch war, und dann mit Grund. `release.py` hält beides fest (ohne neuen Fall im Nachtlauf bzw. mit verschwundenem Test
rot; die Auswege `--ohne-nachtlauf`/`--test-entfernt` nur mit Grund, der im Commit steht).

## Jede Änderung abschließen
Skill `release`: `release.py` prüft, setzt auf den neuesten `main`, schreibt `VERSION` (dritte Stelle +1) und den Changelog,
fasst alles zu einem Commit zusammen und pusht – nie etwas halb. Zweite Stelle nur bei erheblichen Änderungen und nur nach
Rückfrage (Skill `major`), erste nie. Den Mac aktualisiert der Nutzer selbst – kein Zugriff darauf, im Abschluss nicht erwähnen.

## Parallele Chats
Mehrere Chats arbeiten gleichzeitig, jeder in seinem Klon, abgestimmt nur über GitHub, ein Commit je Version direkt auf `main`
(keine Zweige). Auf den Zweig `claude/…`, den die Cloud-Sitzung zum Pushen vorgibt, kommt nur der eigene, ungeprüfte Zwischenstand,
nur mit `release.py --sichern` (prüft auf Persönliches; der Guard sperrt jeden Push von Hand dorthin) – im Abschluss nicht erwähnen
(der Nutzer weiß es); ist alles daraus veröffentlicht, löscht GitHub ihn von selbst (`branches.yml`). Einzelheiten: `docs/rules/parallel.md`.
- **Zwischenstände sichern**: vor jeder längeren Prüfung und wenn ein Teil steht, `release.py --sichern` – das Nutzungslimit kann
  jederzeit erreicht sein, der Container verschwindet. Bei Arbeit über mehrere Versionen dazu eine stündliche geplante Aufgabe in den
  eigenen Chat, die dort weitermacht, wo er stand (löschen, sobald nichts mehr offen ist).
- **Lagebild** (`.claude/hooks/briefing.py`) zu Beginn jeder Aufgabe: was andere veröffentlicht haben, Überschneidungen, Tests auf
  GitHub. Früh daraufsetzen (`git pull --rebase origin main`), genannte Dateien vor dem Ändern neu lesen; klein veröffentlichen.
- **Rot auf GitHub** – eine Version oder der Nachtlauf: der nächste Chat, der es im Lagebild sieht, behebt es zuerst, als eigene
  Version mit „fix ci“ bzw. „fix nightly“ im Betreff – daran lassen die anderen es liegen. War ein anderer schneller: die eigene
  Korrektur verwerfen. Fällt nur die Umgebung aus (Download, Spiegel): `gh run rerun <id> --failed`.
- **Sperren vor jedem Push** (`.claude/hooks/guard.py`, `.githooks/pre-push`, auf GitHub Job „Versionskette“): neuester `main` in der
  eigenen Arbeit, jede Version höher, nichts verloren, was eine Version nach dem eigenen Ausgangsstand in eine Zeile schrieb (bewusst
  Geändertes aus ihm darf); kein `git reset` auf einen fremden Stand. Nie umgehen, nie Force-Push, `main` nie löschen. Fremde Zeilen
  ersetzen (`KONTOR_PUSH_OK=1`) ohne Rückfrage nur, wenn es logisch ist und erhalten bleibt, was die fremde Version damit wollte (nur
  durch die eigene, entschiedene Änderung überholt) – im Ergebnis die Zeilen und warum nennen; ginge etwas verloren, was sie wollte
  (nicht nur die Zeilen, die Absicht): vorher mit Empfehlung vorlegen, erst nach dem Ja.
- Konflikte: beide Seiten erhalten, Fremdes nie verwerfen; Unvereinbares dem Nutzer mit Empfehlung vorlegen.

## Was wo gepflegt wird
Jede Sache steht an genau einer Stelle, die anderen verweisen darauf:

| Was | Wo | Für wen, wie | Wann |
|---|---|---|---|
| Texte der Oberfläche, Tooltips | `web/i18n.js` (`t()`/`tr()`; Tooltips `h_*` über `hq()`, Sprung in die Hilfe über `HELP_AT`) | Nutzer am Element: ein, zwei Sätze; jedes Bedienelement hat Tooltip oder „?“ (`test_tour`) | jede Version, de + en |
| Was jede Stelle zeigt | `docs/ui/<seite>.md`, am Element `data-ex="<seite>.<stelle>"` (Aufbau: `docs/rules/ui.md`) | der Assistent (Rechtsklick, Fragen zur Seite, `search_help`): was jede Zahl ist, wie gerechnet – keine Bedienung | jede neue oder geänderte Stelle, Zahl oder Berechnung |
| Hilfe | `docs/help.de.md` + `docs/help.en.md` (gleiche Anker) | Nutzer: wie es geht, warum, was es bewirkt, Sicherheit; der Assistent sucht darin | deutsch: wenn sich Bedienung oder Verhalten ändert, nur der Abschnitt; englisch: beim großen Sprung (neuer Abschnitt: im Englischen gleich Überschrift, Anker und ein Satz – `ReferenceTests`; dazu ein „?“ oder Link dorthin und Suchwörter in `tests/search_words.json` – `test_findable`) |
| README | `README.md` | Überblick, nur große Themen | großer Sprung |
| Änderungen | `CHANGELOG.md` (schreibt `release.py`), `HIGHLIGHTS.md` (Überblick je Hauptversion) | Nutzer in der Update-Anzeige | Changelog jede Version; Highlights beim großen Sprung |
| Fahrplan | `ROADMAP.md` | Nutzer und Chats: Entscheidungen, Offenes | jede Version, die einen Punkt berührt |
| Regeln, Sicherheit, Aufbau | `CLAUDE.md`, `docs/rules/` | Chats | neue Teile, neue Wege nach außen, neue Regeln |
| Fremdes, das Kontor nutzt | `components.py` (ein Eintrag; die Liste unter Einstellungen → Updates entsteht daraus), `NOTICE` | Nutzer: Name, Version, Lizenz, Herkunft, abgeschirmt ja/nein | jedes neue Modell in `llm_local` (`licence` wie seine Modellkarte sie nennt – nie geraten), jede Bibliothek, jedes fremde Programm |
| Bilder | `tests/screenshots.py` → `docs/img/` | Hilfe und README | großer Sprung |

## Sicherheit (ohne Ausnahme)
Kurzfassung; die vollständigen Regeln stehen in `docs/rules/security.md` (je Abschnitt die Dateien) – **vor jeder Änderung an
einer dort genannten Datei den Abschnitt lesen** (nur ihn, nicht die ganze Datei). Tests halten die Regeln maschinell
(`test_security`, `test_update_guard`, `test_passkeys`, `test_web`, `test_memory`, `test_privacy`).
- Öffentliches Repo: keine persönlichen Daten (Namen, Konten, IBANs, Beträge, Pfade). Testdaten frei erfunden
  (`tests/test_privacy.py` prüft, was sich prüfen lässt).
- MoneyMoney nur über die AppleScript-Schnittstelle. Schreiben nur neue Buchungen in Offline-Konten (Regeln; Buchung von Hand nach Klick, `core.write_by_hand` – bei geschlossenem MoneyMoney wartet sie und wird genau einmal gebucht, siehe [docs/rules/security.md#buchung-von-hand](docs/rules/security.md#buchung-von-hand)) und das Kategoriefeld von Umsätzen, die er in Kontor
  zuordnet (unter Kategorisieren oder auf der Karte des Assistenten) – sein Klick ist die Freigabe, kein Schalter (`mm_categories.py`: direkt
  vorher neu lesen und prüfen, fremde Kategorien nur nach Rückfrage – unter Auffällig ist „Übernehmen“ die Antwort für die gezeigte; die Änderung wartet in Kontor und wird im Hintergrund geschrieben, sobald MoneyMoney läuft, nur solange es zeigt, was beim Zuordnen dort stand, sonst Konflikt; von einem hinzugefügten iPhone mit Face ID genau wie am Mac, siehe Zugang vom iPhone; Eingetragenes lässt sich unter Kategorisieren → Eingetragen rückgängig machen, am Mac oder vom hinzugefügten iPhone).
  Nie den Kommentar oder sonst etwas eines Umsatzes (`mm_bridge.jxa` lässt bei setTransaction nur die Kategorie durch); Belege nur in Kontor verknüpft – von selbst nur E-Rechnungen nach der einen Regel, die der Nutzer einschaltet (`receipt_rules.py` → [docs/rules/security.md#e-rechnungen-selbst-verknuepfen](docs/rules/security.md#e-rechnungen-selbst-verknuepfen)).
  Kontor hat keine eigenen Kategorien und ordnet nie selbst zu (gelernte Muster sind nur Vorschläge) – außer nach einer Regel, die der Nutzer einmal bestätigt hat (`category_rules.py`: nur Leeres, jeden Umsatz höchstens einmal, sichtbar, abschaltbar, rückgängig → [docs/rules/security.md#kategorieregeln](docs/rules/security.md#kategorieregeln)); nur im Cashflow schätzt es die Position von Umsätzen ohne Kategorie – sichtbar als „geschätzt“, ohne etwas in MoneyMoney einzutragen. Nie Buchungen, den Kategorienbaum oder
  Regeln des Nutzers in MoneyMoney ändern oder löschen, keine Überweisungen.
- **Netzverbindungen** (`service.py, standby.py, updates.py, llm_local.py, web_search.py, web_reader.py, security_names.py, pyruntime.py, price_index.py, warehouse.py`): Oberfläche nur 127.0.0.1/Tailscale; Netz nur auf festen, benannten Wegen (Update-Prüfung, Suche/Laden für den Assistenten, OpenFIGI, Preisindex der Bundesbank bei eingeschalteter Kaufkraft oder Indexmiete, Data-Warehouse des Nutzers bei Google, Internetsuche nach Klick) – jeder neue Weg: dort eintragen und in `test_security.NothingGoesOut`; jede Verbindung ausnahmslos als Zeile im Protokoll (`netlog.py`, `kontor.net`). → [docs/rules/security.md#netzverbindungen](docs/rules/security.md#netzverbindungen)
- **Assistent** (`assistant.py, llm_local.py, receipt_text.py, table_text.py, pdf_tables.py`): Modell nur lokal, abgeschirmt, ohne eigene Werkzeuge; jede Änderung erst nach Klick auf der Karte, zurücknehmbar, protokolliert; Belege/Dateien nur im Arbeitsspeicher; Internet nur mit Recht und Karte. → [docs/rules/security.md#assistent](docs/rules/security.md#assistent)
- **Claude als Recherche-Stufe** (`web_search.py (claude_*), web_reader.ask_claude`): Nur mit eigenem API-Schlüssel, immer mit Karte und Klick, Filter gegen eigene Daten, Tagesgrenze. → [docs/rules/security.md#claude-als-recherche-stufe](docs/rules/security.md#claude-als-recherche-stufe)
- **Data-Warehouse** (`warehouse.py, web_reader.ask_google`): Ab Werk aus, nur am Mac eingerichtet; feste Abfragen auf die Sichten `kontor_salden` und (nur auf Klick, nie gespeichert) `kontor_buchungen`, nur lesend, mit Kostengrenze; der Schlüssel verlässt den Dienst nie (Kontor unterschreibt selbst), steht in keinem Protokoll, keiner Sicherung, nie beim Assistenten; ein Monat zählt ganz oder gar nicht. → [docs/rules/security.md#data-warehouse](docs/rules/security.md#data-warehouse)
- **Gedächtnis** (`memory.py, assistant.py (_notice, _rests_on)`): Notizen schreibt nur Kontor, nur aus den Worten des Nutzers (bzw. gekennzeichnet aus der Antwort), nie Zugangsdaten; Export/Import nur am Mac. → [docs/rules/security.md#gedaechtnis](docs/rules/security.md#gedaechtnis)
- **Mac-App** (`mac_app.swift, mac_app.py`): Nur ein Fenster um 127.0.0.1, Mikrofon nur für Kontors Seite, keine eigenen Verbindungen. → [docs/rules/security.md#mac-app](docs/rules/security.md#mac-app)
- **Eigenes Python** (`pyboot.py, pyruntime.py, pyselftest.py`): Fester, geprüfter Build, nur nach Klick; nur der Starter läuft mit 3.9 und fällt nie aus, der übrige Code nur im eigenen Python (im Python des Macs bleibt er lesbar – für Installation und Kommandozeile). → [docs/rules/security.md#eigenes-python](docs/rules/security.md#eigenes-python)
- **Hardened Runtime** (`harden.py`): Kontors Programme am Mac so signiert, dass sich kein anderes Programm anhängt; nur ausprobierte Ausnahmen, nie `NEVER`; startet eine gehärtete Fassung nicht, die bisherige – Kontor startet immer. → [docs/rules/security.md#hardened-runtime](docs/rules/security.md#hardened-runtime)
- **Fremdes wird benannt** (`components.py, NOTICE`): Alles Fremde mit Version, Lizenz (nachgeschlagen, nie geraten), Herkunft. → [docs/rules/security.md#fremdes-wird-benannt](docs/rules/security.md#fremdes-wird-benannt)
- **Updates** (`updates.py, update_guard.py`): Kontor nie von selbst installiert; die Prüfung vor dem Update meldet jeden neuen Weg nach außen – Aufrufe nach außen in kleinen, in `CHECKED` eingetragenen Funktionen (höchstens 70 Zeilen). → [docs/rules/security.md#updates](docs/rules/security.md#updates)
- Keine Passwörter oder Zugangsdaten speichern, protokollieren oder zwischenspeichern; Datenordner verschlüsselt. Einzige Ausnahmen: der
  Tavily-Schlüssel und der API-Schlüssel für Claude (Anthropic) des Nutzers für die Internetsuche (siehe Assistent und „Claude als Recherche-Stufe“) sowie der Schlüssel seines Dienstkontos für das Data-Warehouse.
- **Daten erst nach Anmeldung** (`access.py, storage.py`): Datenschlüssel nur verpackt; vor der Anmeldung liest nichts die Daten (`store.is_open`). → [docs/rules/security.md#daten-erst-nach-anmeldung](docs/rules/security.md#daten-erst-nach-anmeldung)
- **Demo** (`demo.py, service.py (DemoApp)`): Eigene erfundene Welt, liest nie Kontors Daten; jede neue Anfrage in `DEMO_GET`/`DEMO_POST`/`DEMO_NEVER`. → [docs/rules/security.md#demo](docs/rules/security.md#demo)
- **Zugang vom iPhone** (`devices.py, webauthn.py, qr.py, service.py (_remote_check, MAC_ONLY), doc_links.py`): Passkey mit Face ID je Gerät; jede Änderung von dort nur bestätigt; `MAC_ONLY` nie von dort; keine Proxys; Tailscale-Prüfung; Dokumente einer Investition per Pfad nur am Mac verknüpft (einzelne Dateien, keine Ordner); von dort nur eine Datei, die das iPhone selbst hat (Name, Größe, SHA-256 – Kontor verknüpft nur dieselbe Datei des Macs, `find_same`), und nur angesehen, was `doc_links` ausgibt. → [docs/rules/security.md#zugang-vom-iphone](docs/rules/security.md#zugang-vom-iphone)
- Kommandozeile (`kontor.py`) ohne Zugriff auf Daten: nur start, open (Mac-App, sonst Browser), install, uninstall, password, version; Passwort neu setzen und Deinstallieren nur mit
  Kontor-Passwort oder Touch ID. Alles andere nur angemeldet in der Oberfläche.
- Kontostände aus MoneyMoney (`mm_history.py`): Datenbankdatei nur per Upload, nur im Arbeitsspeicher; Passwort nur im Swift-Helfer,
  der nur für den Vorgang erzeugt und danach gelöscht wird; Puffer danach überschreiben; keine dauerhaften Freigaben.
- Keine Kontostände schätzen. Unbekanntes als „unbekannt“ kennzeichnen.
- Kontors Datenordner und MoneyMoneys Daten am Mac nie ohne ausdrückliche Erlaubnis des Nutzers öffnen.

## Sprache
- Oberfläche zweisprachig: Deutsch ist Hauptsprache (Layout auf Deutsch abstimmen), Englisch immer mit pflegen.
- Alle Texte für den Nutzer stehen in `web/i18n.js` (Schlüssel → [Deutsch, Englisch]); im Code nur `t('schluessel', …)`
  (app.js) bzw. `tr("schluessel", …)` (Python). Keine Texte fest im Code. Platzhalter `{0}` (JS) bzw. `%s` (Python).
- Texte, die nach MoneyMoney geschrieben werden (Verwendungszwecke), Kategorienamen und Datenschlüssel bleiben unübersetzt.
  Ebenso die Texte der Dokumente, die Kontor für Dritte erzeugt (Rechnungen, Abrechnungen: `letters.py`) – deutsch im Code.
- Englisch: Datei- und Modulnamen, Datendateien, API-Endpunkte, URL-Pfade und -Parameter (auch die #-Adressen der Oberfläche und die Anker der Hilfe), Kommandozeilenbefehle, Protokollmeldungen, Code-Kommentare. Deutsch ist nur der Text, den der Nutzer liest.
- Präfix `mm_` nur für Teile, die direkt mit MoneyMoney sprechen.

## Oberfläche
Einzelheiten (Bedienelemente, Farbschemata, Aufbau von `docs/ui`, Auswahl der Modelle in `llm_local.CATALOG`, Browser-Tests): `docs/rules/ui.md`.
- Gestaltung und Bedienung nach Apples Human Interface Guidelines (macOS und iOS): klare Hierarchie, bekannte Bedienmuster und Tastaturkürzel, ruhige Typografie, Hell- und Dunkelmodus.
- Apples Richtlinien und übliche Standards gelten, wo sie nichts an Dichte und Funktion kosten; Kontor bleibt technisch und funktional (nicht zu stark an Apple orientieren) – kein Umbau, der Tabellen oder Formulare lockerer macht. Am iPhone keine vergrößerten Tippflächen: Felder, Menüs, Knöpfe und Haken so groß wie am Mac, damit möglichst viel zu sehen ist (die 44 pt aus 3.17.143 zurückgenommen).
- Zielgeräte: 14-Zoll-MacBook (Kontors Mac-App bzw. Safari, Fenster fast im Vollbild) und iPhone; im Dunkelmodus gut lesbar (keine Pastelltöne).
- Texte auf Deutsch, kurz, ohne Fachbegriffe, Einzahl/Mehrzahl korrekt. Keine überflüssigen Erklärtexte: was Tooltip oder Hilfe sagt, steht nicht noch einmal auf der Seite.
- Konten in der Reihenfolge von MoneyMoney.
- Was in MoneyMoney bucht oder viele Umsätze auf einmal ändert: Knopf gedrückt halten (`class="hold"`), keine Rückfrage im Fenster; Übergänge nur wie bei Apples eigenen Bedienelementen (`docs/rules/ui.md`, „Bedienung“).
- Einstellungen speichern sich bei jeder Änderung selbst (Feld verlassen, Haken, Auswahl, Zeile entfernt) – kein Speichern-Knopf; Fehler und Hinweise erscheinen darunter (`saveBar`, `data-autosave`).
- Optionale Felder: was bei Leerlassen gilt, steht grau im Feld (Platzhalter) oder im Tooltip.
- Jedes Bedienelement hat einen Namen für VoiceOver und Sprachsteuerung (`test_tour`, `NAMED`); was ein Klick öffnet, lässt sich am Mac auch mit der Tastatur öffnen (`KEYS`). Wie: `docs/rules/ui.md`, „Bedienung“.
- Zweistufige Kontoauswahl (erst Bereich, dann Konto): in der Kontoliste kein Bereichsname mehr; Gleichnamiges nur innerhalb des Bereichs unterschieden.
- Wo was liegt: Was die Zahlen bestimmt, unter „Konten & Regeln“ (Bereiche, Konten, Kontostände, Cashflow-Positionen, Buchungsregeln, Steuer); wie Kontor arbeitet (Verbindung, Abgleich, Zugang, Belege, Assistent, Updates, Sicherung), unter „Einstellungen“. Die Einrichtung ist nur ein geführter Weg durch diese Seiten, keine eigene Ablage – nur, was man einmal einrichtet (keine laufende Arbeit wie Kategorisieren, keine Einstellung, die mit ihrem Standard schon gilt), in der Reihenfolge der Reiter; „optional“ nur, was man wirklich weglassen kann – Vorausgefülltes, das man prüfen soll, ist nötig.
- Hinweise für den Nutzer im Chat, nicht als Dateien im Repo.

## Aufbau
Die Teile liegen nach Bereichen in `src/<bereich>/` und werden unter ihrem Namen importiert (`import core`): `kontor.sources()` setzt
jeden Bereich in den Suchpfad (vor den Programmordner; `src/` hält nur Bereiche – sonst `src.<bereich>.<teil>` als zweiter Name),
Tests über `tests/program.py` (Pfad einer Datei: `program.path("service.py")`), die Update-Prüfung nach derselben Regel
(`update_guard._inner`). Oben nur `kontor.py`, `install.sh`, `Uninstall.command`, `VERSION` und Texte; jeder Name nur einmal
(`test_rules.LayoutTests`). Bereiche: `server`, `finance`, `moneymoney` (mm_*), `assistant`, `documents`, `access`, `update`, `macapp`.
Welcher Teil was tut, samt den Regeln und Tests, die für ihn gelten: `docs/rules/aufbau.md` – vor der Änderung an einem Teil seine
Zeile lesen. Tests: nach Themen, nicht je Teil (eine Datei prüft oft mehrere Teile, ein Teil steht in mehreren), erfundene Daten in
`fixtures.py`, Stand-in für llama.cpp `fake_llama.py`; was welche Datei prüft: `docs/rules/tests.md`.
