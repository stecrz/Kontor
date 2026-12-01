# Aufbau – welcher Teil was tut

Teil von `CLAUDE.md` (Aufbau) – vor der Änderung an einem Teil seine Zeile lesen: sie nennt auch die Regeln und Tests, die für ihn
gelten. Neuer Teil oder neuer Bereich: hier eintragen.

Bereiche (`src/<bereich>/`): `server` (service, demo, i18n, changelog, netlog), `finance` (core, model, rules, report, categorize,
realestate, tax, price_index, security_names, history_import, excel), `moneymoney` (mm_*), `assistant` (assistant, llm_local,
memory, web_search, web_reader), `documents` (receipts, receipt_text, table_text, pdf_tables), `access` (access, auth, storage,
devices, webauthn, qr, tls_cert), `update` (updates, update_guard, pyboot, pyruntime, pyselftest, components), `macapp`.

| Teil | Aufgabe |
|---|---|
| `kontor.py` | Kommandozeile (start, open, install, uninstall, password, version – ohne Daten) |
| `service.py` | Dienst: HTTP-API, statische Dateien, Zeitplan, Bericht im Hintergrund |
| `core.py` | Lesen aus MoneyMoney (schnell/voll), Einstellungen (`merged_config`, `check_config`), Lauf (`run_once`), Bericht, Pakete |
| `rules.py` | Buchungsregeln – Darlehen, Beteiligung, Kontenspiegel; zustandslos, erkennt Gebuchtes an `#kontor-…` |
| `model.py` | Konten, Umsätze, `Ledger`, Salden zum Stichtag, Markierungen |
| `report.py` | Bilanz, Cashflow (feste Positionen für alle Bereiche; Kategorien zählen darin), Planung je Bereich |
| `categorize.py` / `mm_categories.py` | Kategorien: MoneyMoney ist maßgeblich – Kategorisieren, Vorschläge, Regelvorschläge / Kategorie in MoneyMoney eintragen |
| `mm_bridge.py` + `.jxa` | einzige Schnittstelle zu MoneyMoney (Liste erlaubter Methoden) |
| `mm_history.py` + `.swift` | Kontostände aus MoneyMoneys Datenbank (Upload, nur Speicher) |
| `price_index.py` | Bilanz in heutiger Kaufkraft: Verbraucherpreisindex (mitgeliefert ab 1991, neuere Monate von der Bundesbank über den abgeschirmten Leser, geprüft und angekettet), Faktor je Monat (nach dem letzten Monat die Inflation der Planung), Umrechnen der Bilanz – Tests: `test_price_index`; Tabelle beim großen Sprung auffrischen (Skill `major`) |
| `realestate.py`, `tax.py`, `receipts.py`, `receipt_text.py`, `table_text.py`, `pdf_tables.py` | Immobilienkalkulation, Steuer, Belege, Text eines Belegs und Wörter mit Lage je Seite (macOS-Texterkennung, abgeschirmt), Excel- und CSV-Tabellen für den Assistenten (abgesichert gelesen, Raster mit Adressen, exakte Summen, Prüfproben, Zeilen suchen), Tabellen aus PDFs und Bildern (Seiten zusammengesetzt, Spalten aus der Lage der Wörter) |
| `assistant.py` / `llm_local.py` | Assistent: feste Werkzeuge, Rechte, Fragen und Einträge nach Klick / llama.cpp und Modelle laden, prüfen, abgeschirmt starten und stoppen; wie jede Modellfamilie gefragt wird (`FAMILIES`: Werte der Modellkarte, Denkstufen – ein neues Modell der Liste braucht dort seine Familie, `test_sampling_as_the_makers_recommend`). Für die Antwortqualität gilt (Tests `Asking`, `Causes`): Werte nur aus der Modellkarte, nie geraten; Gedanken bleiben zwischen den Abfragen einer Antwort; der Systemtext nennt Arbeitsweisen, nie Einzelfälle; Start ohne fremdes Chat-Template und mit dem Zwischenspeicher (KV-Cache) in voller Genauigkeit (`test_start_chat_stop`). Bilder: als Ganzes nur an ein Modell, das sie liest, nur in der Anfrage ihrer Frage (`_pictures`); sein Bildteil kommt mit ihm (`vision_part`) |
| `memory.py` | Gedächtnis des Assistenten: Notizen (Dateien, Prüfung, nie Zugangsdaten), Steckbrief, Wortsuche (Formen, Wortteile, Tippfehler; nur Standardbibliothek) und Suche nach Bedeutung (Einbettungen daneben), Sicherung, Export und Import im offenen Format `kontor-memory` (`export_file`, `import_file`, `read_file`), Namen für den Suchfilter – Tests: `test_memory` (was sie prüfen: `docs/rules/tests.md`) |
| `mac_app.py` + `.swift` | Kontors eigene Mac-App: Fenster mit WebKit um die Oberfläche, Menü, Downloads, Mikrofon nur für Kontors Seite; am Mac gebaut (nur bei geänderten Bauteilen) |
| `web_search.py` / `web_reader.py` | Internetsuche des Assistenten: Quellen und Stufen, Filter gegen eigene Daten, Tavily-Schlüssel und Kontingent, Frage an Claude (Schlüssel, Modell, Tagesgrenze, Text der Anfrage) / ein Abruf im eigenen, abgeschirmten Prozess (auch der eine an Claude: `ask_claude`) |
| `demo.py` | Demo zum Vorzeigen: erfundene Welt (Privatperson vier Jahre, UG zwei Jahre, GbR mit Immobilie; Konten, Umsätze, Depot, Regeln) und ihr MoneyMoney im Speicher; `DemoApp`/`DemoBox` in `service.py` |
| `storage.py`, `access.py`, `auth.py`, `updates.py` + `update_guard.py`, `tls_cert.py` | verschlüsselte Ablage, Datenschlüssel nur nach Anmeldung (Schlüsseldatei, Erneuern), Anmeldung/Touch ID, Sitzungen (je Gerät), Updates (mit der Prüfung der neuen Dateien vor dem Installieren), Zertifikat und Tailscale-Prüfung (Tailnet Lock, serve/Funnel; nur lesend) |
| `devices.py`, `webauthn.py`, `qr.py` | Zugang vom iPhone: hinzugefügte Geräte (Passkeys, verschlüsselt), Link zum Hinzufügen und Herausforderungen (einmal, kurz, im Arbeitsspeicher) / Prüfen von Passkeys mit Bordmitteln (CBOR, COSE, ECDSA P-256, Registrierung und Anmeldung) / QR-Code des Links |
| `pyboot.py` / `pyruntime.py` / `pyselftest.py` | Kontors eigenes Python: Starter (wählt beim Start, fällt zurück, startet neu; nur Standardbibliothek, läuft mit 3.9) / laden, prüfen, umstellen, entfernen / Selbsttest, den das neue Python vor der Umstellung besteht – Tests: `test_python`, am Mac `tests/mac_python.py` |
| `components.py` | alles Fremde, das Kontor nutzt, für die Liste „Verwendete Programme“: Python, llama.cpp, Modelle (Lizenz je Repository), Bibliotheken (`LIBRARIES`, noch keine), macOS – Tests: `test_components` |
| `netlog.py` | jede Verbindung ins Internet eine Zeile im Protokoll (`kontor.net`: Methode, Host, wofür, Ergebnis, Größe wo bekannt, Dauer – nie Inhalte), geschrieben dort, wo sie entsteht; die Seite Protokoll hebt sie hervor, „Internet“ zeigt sie allein (`lines`) – Regeln: `security.md#netzverbindungen`; Tests: `test_netlog`, `test_security.NothingGoesOut` (`LOGGED`, `LOCAL`) |
| `changelog.py` | Änderungen je Hauptversion für Einstellungen → Updates (`CHANGELOG.md` + `HIGHLIGHTS.md`; getrennt vom Updater) |
| `web/app.js`, `web/i18n.js` | Oberfläche (eine Datei, Seiten über `#…`), Texte |
| `docs/ui/*.md` | was jede Stelle der Seiten zeigt, für den Assistenten (Rechtsklick, `search_help`, `kontor.md` im Systemtext) |
| `tests/` | je Teil eine Testdatei (`test_<teil>.py`), erfundene Daten in `fixtures.py`, Stand-in für llama.cpp `fake_llama.py`; was welche Datei prüft: `docs/rules/tests.md` |
