---
name: release
description: Jede Änderung an Kontor abschließen – mitpflegen, mit .claude/tools/release.py prüfen und als eine Version direkt auf main veröffentlichen (nicht auf GitHub warten). Am Ende jeder Änderung verwenden, auch bei kleinen.
---

# Release (kleine Version)

1. **Mitpflegen** – GitHub ist das einzige Gedächtnis (`CLAUDE.md`, Arbeitsweise): jede Entscheidung des Nutzers aus diesem Chat
   samt Grund, auch jede Ablehnung (`ROADMAP.md`, „Entschieden“/„Offen“), jede geänderte Regel oder jeder geänderte Ablauf
   (`CLAUDE.md`, `docs/rules/`, Skills, Hooks). Nach „Was wo gepflegt wird“ und der Spalte „Kleine Version“ in „Prüfen“
   (`CLAUDE.md`): Texte und Tooltips de + en, `docs/ui` + `data-ex`, deutsche Hilfe nur im betroffenen Abschnitt und nur, wenn sich
   Bedienung oder Verhalten ändert (neuer Abschnitt: im Englischen gleich Überschrift, Anker und ein Satz). **Nicht** in kleinen
   Versionen: englische Hilfe, README, Bilder, `HIGHLIGHTS.md` – das macht der große Sprung (Skill `major`). Erledigtes aus
   `ROADMAP.md` streichen; an Entschiedenes „(umgesetzt in dieser Version)“ – die Nummer setzt `release.py` beim Veröffentlichen
   (auch nach einem Überholen die richtige), nie eine eigene Version nur für die Nummer. Oberfläche geändert: Skill `ui-check`. Neue Tests für die Änderung gehören dazu, auch Fälle im
   Nachtlauf; kein Test wird gelöscht (`CLAUDE.md`, Prüfen – `release.py` prüft beides).
2. **Unabhängig prüfen** nur bei neuen Wegen nach außen, Schreiben nach MoneyMoney, Zugang oder Daten: Agent `reviewer` mit dem
   Diff und den geänderten Funktionen im Auftrag; Befunde beheben oder begründet verwerfen.
3. **Prüfen und veröffentlichen** – ein Aufruf (Zeitgrenze 600000 ms; die Werkzeuge richtet `.claude/tools/setup.sh` beim Start
   der Sitzung ein):
   ```
   python3 .claude/tools/release.py "<was sich ändert, englisch, kurz>" "<Bezug>: <Punkt>" ["<Bezug>: <Punkt>" …] \
     [--tests "tests/test_e2e.py -k <neuer Browser-Test>"] [--by "Claude Opus 5.5: https://claude.ai/code/session_…"]
   ```
   - Changelog-Punkte: Deutsch, aus Sicht des Nutzers (was er merkt), je Punkt eine Zeile mit wenigen Stichworten, keine
     Erklärungen; vorn der Bezug mit Doppelpunkt („KI-Assistent: …“, „Bilanz: …“; nur Regeln, Tests, CI: „Entwicklung: …“ – in der
     Update-Anzeige ausgeblendet). `VERSION` und `CHANGELOG.md` schreibt nur das Skript. Nichts Persönliches in Betreff und
     Punkten: das Skript liest sie mit den Mustern von `tests/test_privacy.py` und lehnt ab (4), bevor es etwas committet.
   - `--by` einmal je Klon: Modell und Link dieser Sitzung aus den Hinweisen der Sitzung (keine E-Mail, kein `Co-Authored-By`).
   - Während der Arbeit beliebig oft nur prüfen: `python3 .claude/tools/release.py --check [--tests …]`. Der Wert von `--tests`
     wird geteilt wie in einer Shell – mehrere Tests in einfachen Anführungszeichen:
     `--tests "tests/test_e2e.py -k 'drawer or sheet'"`. Nie `test_click_paths` ganz (geht jeden je gefundenen Fall durch, gut 40 min, nach jeder fremden
     Version von vorn; GitHub läuft es bei jedem Push): einzelne Fälle vorher mit `KONTOR_FUZZ_SEED=21,22`.
   - „Prüfung läuft noch“ (Ausgang 5): denselben Befehl erneut – die Prüfung läuft im Hintergrund weiter. Haben andere Chats
     inzwischen veröffentlicht: ebenso – sie läuft zu Ende, danach prüft das Skript nur nach, was die neuen Versionen mitberühren (dauert das zu lange: kurz, in Minuten);
     keine eigene Schleife oder Wiederholung von Hand. Wurde der Aufruf
     abgeschnitten oder hart beendet (Zeitgrenze): ebenso – was liegen blieb (der Versions-Commit, oder `VERSION` und Changelog
     schon geschrieben), nimmt das Skript von selbst zurück. Einen Commit `X.Y.Z: …` von Hand ersetzt es nicht: es hält an (4)
     und nennt den Weg.
   - Rot (1): beheben, denselben Befehl erneut. Konflikt (3): beide Seiten erhalten, `git add`, `git rebase --continue`, erneut.
     Gesperrt (4): die Meldung sagt, was zu tun ist – nie umgehen. Meist fehlt beim Lösen eines Konflikts ein fremder Teil: ihn
     wieder aufnehmen, eigene Änderung darauf, erneut. Soll die eigene Änderung fremde Zeilen wirklich ersetzen: wörtlich erhalten,
     was geht; bleibt logisch erhalten, was die fremde Version wollte (nur von der eigenen Änderung überholt), `KONTOR_PUSH_OK=1` ohne
     Rückfrage und die Zeilen samt Grund in der Antwort nennen; ginge etwas verloren, was sie wollte, die Zeilen dem Nutzer mit
     Empfehlung vorlegen und auf sein Ja warten (`docs/rules/parallel.md`).
4. **Nicht auf GitHub warten.** Ein roter Lauf erscheint im Lagebild des nächsten Chats, der ihn behebt („fix ci“). Nach dem Push
   nichts nachschieben – eine Korrektur ist eine neue Version. Nur Regeln, Tests oder CI geändert: mit der nächsten Version
   mitnehmen, außer es muss sofort für die anderen Chats gelten.
5. **Antwort an den Nutzer:** auf Deutsch, kurz – was sich für ihn ändert und die Version. Keine Aufzählung der Arbeitsschritte.
   Den Mac aktualisiert der Nutzer selbst: nicht darauf zugreifen, nicht erwähnen. Ebenso nicht erwähnen, was auf dem Zweig `claude/…`
   der Sitzung liegt – er weiß es.
