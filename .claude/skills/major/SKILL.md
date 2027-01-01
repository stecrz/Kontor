---
name: major
description: Großen Versionssprung von Kontor vorbereiten und veröffentlichen (zweite Stelle, z. B. 3.17.x → 3.18.0) – nur auf Wunsch des Nutzers oder nach seiner Zustimmung. Gesamtprüfung mit voller Kraft, Nachpflege von allem, was kleine Versionen bewusst auslassen, dann in perfekter Form veröffentlichen.
---

# Großer Versionssprung

Kleine Versionen lassen bewusst aus, was nur hier geschieht (`CLAUDE.md`, „Prüfen – zwei Stufen“). Ziel: alles seit dem letzten
Sprung final abgenommen, alle Referenzen aktuell, fehlerfrei. Gefundenes direkt verbessern; Fragen des Geschmacks oder des
Produkts vor dem Veröffentlichen mit dem Nutzer klären.

Ausgangspunkt: der Commit des letzten Sprungs, `L=$(git log --format=%H --grep='^[0-9]*\.[0-9]*\.0:' -1 origin/main)` (Betreff
`X.Y.0: …`; im flachen Klon vorher `git fetch --depth=1000 origin main`). Was sich seitdem geändert hat: `git diff --stat $L origin/main`,
`CHANGELOG.md` bis dorthin.

1. **Tests.** Zuerst ein grüner Nachtlauf auf dem neuesten `main`: `gh api "repos/stecrz/Kontor/actions/workflows/nightly.yml/runs?per_page=3"`
   – `head_sha` des letzten Laufs gleich `git rev-parse origin/main` und `conclusion` „success“: gut. Gab es seither neuere
   Versionen (oder ist er rot), und läuft gerade keiner: anstoßen (`gh api -X POST repos/stecrz/Kontor/actions/workflows/nightly.yml/dispatches -f ref=main`);
   läuft einer: nie abbrechen, auch wenn er einen älteren Stand prüft (seine Fehler erst beheben, dann ein neuer), und in der Zeit in einem eigenen Arbeitsordner weiterbauen (danach mit seinen Korrekturen zusammen veröffentlichen; die letzte Runde vor dem Sprung ohne Neues) – ohne `sleep` und wiederholtes Nachsehen, mit Monitor bzw. einer Wiedervorlage nach seiner Laufzeit.
   Rot: erst beheben („fix nightly“), dann von vorn. Dazu der Lauf der neuesten Version auf GitHub grün (Lagebild) – beide prüfen
   alles; lokal nicht noch einmal alles. Zusätzlich: eigene Testdaten mit Sonder- und Fehlerfällen für die großen
   Themen seit dem letzten Sprung, alte Funktionen gezielt nachprüfen, ob ein Update sie beschädigt hat; was fehlt, als Test
   ergänzen. Viele Zufallsläufe, wo Rechenlogik geändert wurde (`KONTOR_FUZZ_SEEDS=1000`, auch `test_scenarios`).
2. **Unabhängig prüfen – mit voller Kraft** (beim großen Sprung Claude maximal ausreizen, nichts übersehen):
   alles seit `$L` in Bereiche schneiden (etwa Rechenlogik `rules/model/report/core`, Assistent und Gedächtnis, Oberfläche
   `web/`, Sicherheit und Zugang, Updates und eigenes Python, Tests) und je Bereich einen Agent `reviewer` mit eigenem, frischem
   Kontext starten – nebeneinander. Jeder liest jede seit `$L` geänderte Datei seines Bereichs **vollständig** (große Dateien in
   aufeinanderfolgenden Abschnitten von 400 Zeilen, bis zum Ende – die Lese-Sperre verlangt nur Abschnitte, nicht Auslassungen),
   dazu Aufrufer und Tests der geänderten Funktionen, und prüft Sicherheit, Rechenlogik (Sonderfälle, Cent, Summen), Schreibzugriffe,
   Texte. Ein großer Kontext je Prüfer statt eines riesigen für alles: so liest jeder genau und nichts geht in der Masse unter.
   Befunde aller Prüfer sammeln, beheben, dann je betroffenem Bereich ein zweiter Prüfer auf die Korrekturen.
3. **Ansehen:** jede Seite hell/dunkel, Mac/iPhone (Skill `ui-check`); alle Verlinkungen und Sprünge, Hilfe-Icons und Tooltips gegen
   den heutigen Stand; Einheitlichkeit (gleiche Dinge überall gleich gelöst: Bedienung, Farben, Begriffe, Cursor), Überflüssiges
   entfernen.
4. **Nachpflegen:**
   - Englische Hilfe: jeder seit `$L` geänderte Abschnitt (`git diff $L origin/main -- docs/help.de.md` nennt sie) vollständig
     übertragen, auch die Kurzfassungen neuer Abschnitte; Hilfe de/en als Ganzes gegenlesen (gleiche Anker).
   - `README.md` als Ganzes gegen den Stand.
   - Verbraucherpreisindex, den Kontor mitliefert (`price_index.py`), auffrischen: `python3 .claude/tools/vpi.py` – Kontor holt neuere
     Monate selbst, die mitgelieferte Reihe ist die Grundlage (und nach einem neuen Basisjahr die neue Basis).
   - Basiszinssatz (`arrears.BASE_RATES`, § 247 BGB, neu zum 1. Januar und 1. Juli) bis zum laufenden Halbjahr: Bundesbank, nie geraten.
   - Claude-Modelle für die Recherche (`web_search.CLAUDE_MODELS`, Texte `ki_claude_m_*`): die aktuellen von Anthropic, das für die
     meisten Fragen zuerst; früher Gewähltes gilt weiter (`claude_model`).
   - Bilder für Hilfe und README neu: `tests/screenshots.py` (de/en, erfundene Daten).
   - `HIGHLIGHTS.md`: Überblick der neuen Hauptversion aus dem Changelog seit `$L` (höchstens sechs Punkte, je eine Zeile bis 150
     Zeichen, keine „Entwicklung“; `HighlightsTests`).
   - Texte de/en vollständig und einheitlich; `ROADMAP.md`: Erledigtes gestrichen, Offenes aktuell (auch „Offen nach der
     Gesamtprüfung“ und „Am echten Gerät prüfen“: Behobenes streichen, neu Gefundenes eintragen).
   - Aufräumen: toter Code (Funktionen ohne Aufrufer, Texte in `web/i18n.js` und CSS-Klassen, die nichts mehr nennt), veraltete
     Verweise in `CLAUDE.md`, `docs/rules/`, Skills. Übergangscode für Gespeichertes älterer Versionen (Kommentare „before 3.x“,
     „up to 3.x“) bleibt, solange Kontor Sicherungen dieser Versionen annimmt (`core.FILE_FORMAT_SINCE`), ihre Buchungen in
     MoneyMoney stehen (`rules.py`, bis 3.16.99) oder er schützt, was nie hinaus darf (vergessene Notizen, Zugangsdaten,
     Notiztexte in Gesprächen) – die Grenze in `FILE_FORMAT_SINCE` nur nach Rückfrage verschieben: sie macht ältere Sicherungen
     unlesbar.
5. **Veröffentlichen:** `python3 .claude/tools/release.py "<…>" "<Punkte>" --version X.Y.0 --wait` – hier auf GitHub warten; rot:
   sofort beheben (nächste Version).
