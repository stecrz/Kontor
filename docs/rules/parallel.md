# Parallele Chats im Einzelnen

Teil von `CLAUDE.md` (Parallele Chats) – lesen bei einem Konflikt, einer Sperre vor dem Push oder wenn `release.py` nicht geht.

## Wie eine Version auf `main` kommt
`.claude/tools/release.py` (Skill `release`) macht es in einem Aufruf: eigene Arbeit zu einem Commit auf dem `main`, auf dem sie
entstand, holen, daraufsetzen (`rebase`), prüfen, Nummer aus dem frisch geholten `main` + 1, Changelog-Abschnitt oben, Sperre
(`guard.push_check`), Push. Abgelehnt, weil ein anderer Chat schneller war: `VERSION` und `CHANGELOG.md` verworfen, neu
daraufgesetzt, wieder geprüft, nächste Nummer. `VERSION` und `CHANGELOG.md` werden nie zusammengeführt – sie entstehen neu.

Nach dem Daraufsetzen wird nicht alles neu geprüft: War dieselbe eigene Änderung auf einem älteren `main` grün
(`.git/kontor-checks/green.json`: jener `main`, je eigene Datei ihr Stand dort und hier und ihre eigenen Zeilen, `--tests`),
unterscheidet sich der neue Stand vom geprüften nur in den Dateien der neuen Versionen (umbenannte mit altem und neuem Namen) –
auch eine Datei, die beide geändert haben und die Git ohne Konflikt zusammengeführt hat: ihre eigenen Zeilen sind dieselben
(`own_lines`: was die eigene Änderung herausnimmt und hineinsetzt, ohne Lage und Umgebung), neu sind darin nur die Zeilen von
`main`; sie zählt zu den Dateien der neuen Versionen. Dann laufen die Code-Checks,
`test_privacy` und von den übrigen die, die auch diese Dateien berühren (`tests/affected.py` für beide; ebenso 400 Zufallsfälle,
Starter, Hilfesuche, `--tests`), dazu alle Tests jeder eigenen Datei, die einen Teil des Programms nennt, den die neuen Versionen
geändert, umbenannt oder entfernt haben (`named_parts`: was die eigene Änderung davon nutzt, kann weg sein) – der Rest bleibt grün
nach derselben Regel, nach der die Tests überhaupt gewählt werden; GitHub prüft nach dem Push ohnehin alles. Eigene Dateien, die
seither anders sind (ein Konflikt anders gelöst als mit beiden Seiten wörtlich, etwas berichtigt, eine Datei mehr oder
zurückgenommen), prüft es genauso: alle Tests, die diese Dateien berühren, und die der eigenen Dateien, die sie nennen – immer ganz, auch
in der kurzen Nachprüfung; der Rest ist unverändert der geprüfte Stand. (Früher hieß das „alles neu“: Kommt alle zehn Minuten eine
Version, begann eine große Änderung bei fast jeder Prüfung mit einem Konflikt von vorn.) Alles neu nur,
wenn sich geändert hat, was die Prüfungen wählt (`FULL_AGAIN`: `tests/affected.py`, `tests/conftest.py`;
`PICKS` in `release.py`: nur erhöhen, wenn das Skript mehr auswählt als bisher – sonst prüft jeder Chat umsonst alles neu). Anlass der gemeinsamen Dateien: drei von vier Überholungen teilen eine Datei (meist `ROADMAP.md`, `web/app.js`,
`tests/test_e2e.py`) – „alles neu“ für jede davon begann fast jede Überholung von vorn, während die nächste Version kam (im Mittel
alle 23 min eine). Rückt `main` weiter, während die
Prüfung noch läuft (Ausgang 5, derselbe Befehl erneut), läuft sie zu Ende, statt neu zu beginnen; erst dann setzt das Skript auf und
prüft nach. Was zusammengeführt wird und wie gesperrt wird, ändert das nicht. Anlass: fünf fremde Versionen in einer Stunde
starteten eine 45-minütige Prüfung fünfmal von vorn.

**Kurze Nachprüfung:** Würde das Nachprüfen länger als fünf Minuten dauern (`SHORT`, geschätzt aus den gemessenen Zeiten; bei einer
Änderung an Seite oder Dienst sind es sonst wieder alle Tests, 25 min), läuft nur, was zeigt, ob sich beide Seiten vertragen
(`short_runs`): alle betroffenen Testdateien bis eine Minute (`SHORT_FILE`) ganz – darunter die Regel-Tests über das ganze Repo (Texte, Hilfe,
`docs/ui`, Wege nach außen) –, aus den längeren und den Seiten-Tests die Tests, die die eigene Änderung oder die neuen Versionen
geschrieben oder geändert haben (`differing`; ändert sich eine Hilfsfunktion der Tests, alle, die sie nennen), und `--tests`. Dazu prüft
`gone`, ob die eigene Änderung noch einen Namen aus einem Programmteil benutzt, den eine neue Version entfernt oder umbenannt hat –
den Fall, den Git ohne Konflikt zusammenführt. Jede Seite für sich war schon ganz grün; den Rest prüft GitHub nach dem Push in
Minuten, Rotes behebt der nächste Chat. Eigene Dateien, die seit der grünen Prüfung anders sind, waren es noch nirgends: ihre Tests
laufen ganz. War die letzte Prüfung rot, zählt sie genauso, sobald alle Tests gelaufen sind: Noch einmal läuft, was rot war (ganz), was
danach nicht mehr drankam (`--tests`) und was die Änderungen seither berühren (`left_red`) – nicht wieder alles. Anlass: Bei über zehn Chats kam alle 15 min eine Version, eine Änderung an der Seite wurde
nie fertig geprüft. Die erste Prüfung der eigenen Änderung bleibt immer vollständig.
Lehnt GitHub aus einem anderen Grund ab (geschützter Zweig, kein Schreibrecht, kein Netz), steht der Grund im Wortlaut da und
das Skript hört auf; antwortet GitHub nicht, bricht es nach fünf Minuten ab. Wie auch immer es endet – Sperre, Ablehnung, kein
Netz, ein Fehler der Sperre selbst, der Aufruf an der Zeitgrenze abgeschnitten –, liegt die Arbeit danach wieder als ein Commit
ohne `VERSION` und Changelog im Klon (`send`, `finally`). Konnte es das nicht mehr selbst (hart beendet), nimmt der nächste
Aufruf zurück, was liegen blieb – den Versions-Commit oder `VERSION` und Changelog, schon geschrieben und noch ohne Commit
(`leftover`) – und macht weiter, auch wenn `main` inzwischen weiter ist: derselbe Befehl genügt. Sein Eigenes erkennt das Skript
an der Notiz, die es während des Schreibens hält (`.git/kontor-sending`); einen von Hand gemachten, nie veröffentlichten Commit
`X.Y.Z: …` ersetzt es nicht ungefragt – es hält an und nennt den Weg. Es läuft auch in einem Git-Worktree (`.git` ist dort eine
Datei: es fragt Git nach seinem Ordner).

Von Hand nur, wenn das Skript selbst kaputt ist – dieselben Schritte: `git pull --rebase origin main`; betroffene Tests; `VERSION`
= `origin/main` + 1; Changelog-Abschnitt oben, Überschrift mit der Uhrzeit von der Uhr (`## X.Y.Z (JJJJ-MM-TT HH:MM)`, deutsche
Zeit – ohne sie sperrt die Versionskette); direkt vor dem Versions-Commit, nach dem letzten `git fetch`:
`git merge-base --is-ancestor origin/main HEAD` (sonst zurück zum Holen); eigene Zwischencommits zusammenfassen
(`git reset --soft origin/main` nur dann!), ein Commit `X.Y.Z: …` mit Modell und Sitzungslink, `git push origin HEAD:main`.

## Veröffentlicht nur auf `main`, Zwischenstände auf dem Zweig der Sitzung
Die Cloud-Sitzung legt je Chat einen Zweig `claude/<name>` an und nennt ihn als Push-Ziel. Für Kontor ist er nur die Sicherung des
Unfertigen: veröffentlicht wird über `release.py` auf `main`, `guard.py` sperrt `git push … claude/…` von Hand.
- **Sichern:** `python3 .claude/tools/release.py --sichern` (in einem Arbeitsbaum daneben ebenso; sonst `--sichern claude/<name>`):
  Arbeitsstand samt neuen Dateien und den eigenen Zwischencommits als ein Commit obendrauf, ohne Index und Zweig hier zu ändern. Das
  Skript durchsucht alles, was dabei hinausgeht (jede Fassung jeder Datei in jedem Zwischencommit, jeden Namen, den sie hatte,
  Commit-Texte, Autor), nach Persönlichem – das Repo ist öffentlich – und sichert dann nichts; ebenso bei neuen Dateien über 2 MB,
  solchen, die kein lesbarer Text sind, und Dokumenten (PDF, Excel, ZIP: nie ins Repo). Bilder kann es nicht durchsuchen: es nennt sie.
  Nie Force-Push: der vorige Zwischenstand bleibt in der Geschichte. Keine Prüfung, keine Version, keine Tests auf GitHub.
- **Je Arbeitsbaum ein Zweig:** Liegt dort ein Stand, den dieser Arbeitsbaum weder gesichert noch übernommen hat, hält das Skript an –
  er ginge sonst verloren. Ein zweiter Arbeitsbaum sichert unter eigenem Namen (`--sichern claude/<name>-2`).
- **Weiter in einem neuen Klon:** das Lagebild nennt den Zwischenstand der eigenen Sitzung und den Befehl (`git fetch origin
  claude/<name> && git merge --no-edit FETCH_HEAD`); veröffentlicht wird danach wie immer – `release.py` macht einen Commit daraus.
- **Fertig:** veröffentlicht `release.py` in dem Arbeitsbaum, der gesichert oder übernommen hat, leert es den Zweig danach selbst (er
  entspricht dann `main`) – außer, etwas Gesichertes ist nicht in der Version (beiseitegelegt, verworfen): das nennt es und lässt es
  liegen; ist davon nichts mehr offen, leert `--sichern` den Zweig. Aus einem anderen Arbeitsbaum: dort noch einmal `--sichern`.
- Ein fremder Zweig `claude/…` gehört einem anderen Chat: nicht anfassen, nichts daraus übernehmen.

Kein Zweig bleibt liegen (Nutzer): GitHub löscht nach den Tests jeder Version und einmal am Tag jeden `claude/…`, dessen Dateien genau
denen einer Version auf `main` entsprechen (`.github/workflows/branches.yml`, `.github/finished_branches.py`; der einzige Ablauf mit
Schreibrecht, läuft nur mit dem Stand von `main`). Zweige mit anderem Namen gehören dem Nutzer und bleiben immer. Was noch nicht veröffentlicht ist, bleibt; wer danach wieder sichert, legt ihn neu an. Aus
der Cloud-Sitzung geht es nicht: der Proxy lehnt das Löschen ab (403). Bleibt ein Zweig länger liegen, steckt etwas
Unveröffentlichtes darin – sein Chat veröffentlicht es oder leert ihn mit `--sichern`.

## Sperren und warum
- Geprüft wird jeder Push nach `main` an drei Stellen mit derselben Prüfung (`guard.state_check`): neuester `main` in der eigenen
  Arbeit, jeder Commit darüber hebt `VERSION` als Zahl, behält alle `## X.Y.Z`-Abschnitte und trägt oben seine eigene Version
  mit der Uhrzeit des Commits; keine Zeile, die eine Version auf `main` gebracht hat, geht verloren (außer in `HIGHLIGHTS.md`,
  das bewusst gestrafft wird – Fremdes dort beim Zusammenführen erhalten), kein alter Changelog-Eintrag wird geändert.
  - `.githooks/pre-push` – Git selbst ruft ihn bei jedem Push auf, wie auch immer der Befehl geschrieben ist (`git -c … push`,
    `env git push`, `/usr/bin/git`, `bash -c`, ein Skript): die Prüfung hängt nicht an der Schreibweise. Verglichen wird mit
    dem Stand, den GitHub in diesem Augenblick hat. Eingeschaltet in jedem Klon (`git config core.hooksPath .githooks`: Lagebild,
    `setup.sh`, `release.py`); fehlt `guard.py` oder bricht die Prüfung, wird abgelehnt.
  - `.claude/hooks/guard.py` vor jedem Befehl des Chats – er liest die Wörter der Befehlszeile (`git_calls`), gibt die Meldung,
    bevor etwas läuft, und sperrt, was am Hook vorbeiginge: `--no-verify`, ein anderes `core.hooksPath` (jede Form von
    `git config`, die es nicht nur liest oder auf `.githooks` setzt), `git send-pack`, GitHubs Schnittstelle auf `git/refs`
    (`gh api`, `curl`) und – in einem Kontor-Klon – alles andere, womit sie Commits oder Dateien auf einen Zweig bringt
    (schreibende Methode oder Felder auf `contents/`, `merges`, `git/…`, `pulls/…/merge`, eine `mutation` über `graphql`,
    `gh pr merge`, `gh repo sync --force`; Lesen und die Läufe bleiben frei: `gh run rerun`, `…/dispatches` für den Nachtlauf);
    dazu Force-Push in jeder Form (`-f` auch in `-qf`, `--force-with-lease`, `--mirror`, `+ref`), `main` löschen, ein Zweig
    `claude/…` (auch wenn der Push ihn nicht nennt oder als `"$(git branch --show-current)"` schreibt). In einem Kontor-Klon
    nennt ein Push sein Ziel: mit Variable, anderem `$( )` oder `*` ist es hier nicht zu prüfen und gesperrt. `-h`/`--help`
    ist nur als einziges Wort nach `push` die Hilfe. Lange Optionen auch gekürzt, wie Git sie annimmt
    (`--no-verif`, `--forc`). Ein Aufruf ist `git` als das Programm eines Befehls – nach `VAR=…` und nach Wörtern, die einen
    Befehl starten oder einleiten (`sudo -u x`, `sudo --user x`, `timeout 60`, `coproc`, `then`, `do`; `STARTS`) –, nicht als
    Wort, das ein anderes Programm bekommt (`then echo git push`). Eine Zeile für sich ist auch, was eine Shell mit `-c` oder
    als `<<<` bekommt, was `eval` bekommt und was `env -S` teilt. Zeilen eines Here-Dokuments sind keine Befehle
    (Commit-Nachricht, geschriebene Datei), außer eine Shell liest sie – und, wenn seine Endmarke keine Anführungszeichen hat,
    die `$( )` und Backticks darin (die Shell führt sie aus: Texte mit Backticks immer mit `<<'EOF'` schreiben). Nach `<<<`,
    nach `<<` in `(( … ))`, nach einem Here-Dokument ohne Endmarke und nach `$'…'` (darin schützt `\` das nächste Zeichen:
    `\'` ist kein Ende) wird weitergelesen. Die Zeit dafür wächst mit der Länge der Zeile, nicht mit ihrem Quadrat; über
    200 000 Zeichen (`LONG`) liest er nicht mehr: eine solche Zeile mit `git`, `gh` oder `curl` – oder ein so langer Aufruf an
    den Mac – ist gesperrt statt ungelesen durchgelassen, ebenso eine Prüfung, die nach 25 Sekunden nicht fertig ist (der Hook
    selbst hat 30). Die Einstellungen fragen ihn für jedes Werkzeug (`.*`): er entscheidet nach dem Aufruf, nicht nach dem
    Namen – eine Befehlszeile, eine gelesene Datei, alles, was mit `_host` zum Mac geht; alles andere endet sofort.
    Offen bleibt, was nur ein Skript oder die Shell selbst weiß: eine Datei, die ausgeführt wird (`bash x.sh`, `osascript
    x.scpt`), Text, der einer Shell über eine Pipe zugeht (`echo … | sh`), `git` hinter einer Variablen (`$G push`) oder einem
    Alias – für den Push nach `main` hält dann Gits Hook.
  - in `release.py` vor dem Push (`guard_says`), mit dem gemerkten Ausgangsstand; auf GitHub danach der Job „Versionskette“.
- Maßgeblich für verlorene Zeilen ist die Herkunft: `release.py` merkt sich den `main`, auf dem die eigene Arbeit
  entstand (`.git/kontor-seen`, auch über einen Konflikt-Halt hinweg; dem Hook nennt es ihn als `KONTOR_SEEN`). Zeilen von
  Versionen, die schon darin lagen, darf die Arbeit
  ändern – Git trägt die Änderung per Dreiwege-Merge auf den neuen `main` und meldet einen Konflikt, wo eine andere Version dieselbe
  Stelle geändert hat; sie werden nur genannt („Bewusst geändert“). Fehlen Zeilen einer Version, die erst danach kam – gleich,
  wie viele Versionen seither erschienen sind –, sperrt es: beim Lösen des Konflikts verloren oder ein alter Baum. Ein Push
  von Hand kennt den Ausgangsstand nicht: dann zählt jede Zeile der neuesten acht Versionen.
- `git reset` (soft oder gemischt) auf einen Stand außerhalb der eigenen Geschichte ist gesperrt (`guard.reset_check`): er setzt
  die eigenen Dateien unter einen fremden Stand, und der gemerkte Ausgangsstand stimmte nicht mehr. Eigene Commits zusammenfassen
  (Ziel unterhalb von `HEAD`), Austragen aus dem Index und `--hard`/`--keep`/`--merge` dürfen. Ein Ziel, das sich hier nicht
  auflösen lässt (`$B`, `$(git rev-parse …)`, ein unbekannter Name), sperrt – den Namen oder Hash ausschreiben; `git update-ref`
  auf `HEAD` oder einen Zweig zählt wie ein Reset. Das übliche Zusammenfassen `git reset --soft $(git merge-base HEAD origin/main)`
  darf: was die Arbeit mit `main` teilt, liegt immer in ihrer eigenen Geschichte.
- Am Mac des Nutzers (`guard.mac_problem`, für jedes Werkzeug, das ihn erreicht): Kontors Datenordner nur mit seinem Wort,
  MoneyMoneys Daten und Überweisungen nie. Gelesen wird der Aufruf, wie der Mac ihn liest – ohne Rücksicht auf Groß und Klein
  (sein Dateisystem kennt den Unterschied nicht), ohne Anführungszeichen und Rückstriche, `%20` als Leerzeichen, Ordner und
  Gesuchtes zusammengesetzt (`path` + `glob`, Pfadteile als Liste). `Kontor` ist der Datenordner nur im selben Pfad direkt
  hinter „Application Support“ (oder einem Platzhalter dafür) und allein nach `cd` dorthin – nicht der Programmordner
  (`~/Applications/Kontor`), die Dienst-Datei in `~/Library/LaunchAgents`, ein Absturzbericht. Was ein gewöhnliches Werkzeug
  nur schreibt oder sucht, nennt keinen Ordner (`SAID`: der Text eines `Edit`/`Write`, das Muster von `Grep`) – Überweisungen
  und MoneyMoneys Daten sind auch dort gesperrt; die Beschreibung eines `Bash`-Aufrufs liest keine Regel. Die Ordner, in denen
  alles liegt (`~/Library`, „Application Support“, `Containers`), nie als Ganzes oder mit Platzhaltern – auch mit Erlaubnis nur
  der eine, ausgeschriebene Ordner; als Ganzes zählt auch der Name vor `` ` ``, `<`, `>`, als `x/.` und über `..` wieder hinauf.
  Der Heimordner (`~`, `$HOME`, `/Users/<name>`, auch `/` und ein bloßes `cd`) ist kein Ziel für Suchen, Auflisten in der Tiefe
  oder Packen (`grep -r`, `find`, `ls -R`, `tar`, `zip`, `rsync`, `cp -r`, die Werkzeuge `Grep`/`Glob`); `ls ~` und ein Ordner
  darin gehen.
- Flacher Klon (Cloud-Sitzungen): das Lagebild holt `main` ohne `--depth`, damit die eigene Arbeit einen gemeinsamen Stand mit
  `main` behält; fehlt er doch, sagt `release.py` es (`git fetch --deepen=200 origin main`) – nie „Nichts zu veröffentlichen“.
- Anlass: 3.16.9 und 66ad67f (3.16.21) – `git reset --soft origin/main` auf altem Stand setzte einen alten Baum auf den neuen
  `main` und löschte fremde Versionen; 3.16.35 setzte bei richtiger Kette den Code von 3.16.32 zurück.
- Anlass der Herkunft: 3.17.46 änderte bewusst die Karte, die 3.17.38–3.17.41 gebaut hatten – die alte Sperre
  hielt das für einen alten Baum, weil sie jede Zeile der letzten acht Versionen zählte.
- Fein statt zeilenweise (nach 3.17.65): Eine Zeile gilt nur als verloren, wenn fehlt, was die fremde Version in
  sie geschrieben hat – ihre hinzugefügten oder geänderten Wörter samt Wörtern drumherum (mindestens 12 Zeichen, `_added_parts`), eine
  neue Zeile ganz. Wer einen langen Absatz zusammenführt, den beide geändert haben, behält den fremden Teil und wird nicht gesperrt;
  ein zurückgedrehter Wert (`= 45` → `= 30`) oder ein weggelassener Satz sperrt weiter.
- Abgelehnt: nie umgehen, sondern holen, daraufsetzen, neu nummerieren. `KONTOR_PUSH_OK=1` schaltet nur die Sperre verlorener
  Zeilen ab – nie „neuester `main`“ und nie die Versionskette, weder im Guard noch im Hook – und nur für diese Ausnahmen: ein
  Tippfehler in einem alten Changelog-Eintrag (Push von Hand); fremde Zeilen, die nur die eigene, entschiedene Änderung überholt, während
  erhalten bleibt, was die fremde Version damit wollte (eine Funktion umbenannt und ihr Aufruf mit ihr, ein Filter ersetzt und mit ihm
  sein Parameter – ihr Neues daneben bleibt) – ohne Rückfrage, im Ergebnis an den Nutzer die Zeilen und warum ihre Absicht erhalten
  bleibt; oder der Nutzer hat im Chat zugestimmt – nötig, sobald etwas verloren ginge, was die fremde Version wollte (nicht nur die
  Zeilen: die Absicht): dann die gemeldeten Zeilen mit Empfehlung vorlegen. Zuerst immer versuchen, die fremden Zeilen wörtlich zu
  erhalten. (Es soll nicht zu Überschreibungen kommen – 3.17.65 ging so durch, obwohl nichts verloren war, die
  Sperre war zu grob; der Nutzer nach einer solchen Rückfrage: „Wenn es logisch ist und die alten Änderungen konzeptionell
  erhalten bleiben, dann musst du nicht fragen.“)

## Konflikte
`release.py` nennt je Datei die neuere Version, die dieselbe Stelle geändert hat, und den eigenen Ausgangsstand. Zwischen
`<<<<<<< HEAD` und `=======` steht der fremde Teil – der neuere, schon veröffentlichte Stand –, bis `>>>>>>> … (wip)` der eigene,
der ihn nicht kannte. Beide Seiten lesen und so zusammenführen, dass beide Absichten erhalten bleiben; Fremdes nie verwerfen. Lässt sich ein Konflikt
nicht eindeutig auflösen (Unvereinbares, eine Entscheidung steht an): den Nutzer fragen, mit Empfehlung. Nach jedem Daraufsetzen
prüft `release.py` erneut – auch ohne Konflikt, denn Logikfehler meldet Git nicht.

## Rot auf GitHub
Der Chat, der veröffentlicht, wartet nicht auf GitHub (er sieht selbst nach; Warten kostet Zeit und Credits).
Das Lagebild meldet einen roten Lauf jedem Chat einmal: der nächste behebt ihn zuerst, als eigene Version mit „fix ci“ (eine
Version) bzw. „fix nightly“ (Nachtlauf) im Betreff – daran erkennt das Lagebild der anderen, dass es erledigt ist (beim Nachtlauf
nur eine Version nach seinem Ende: wer ihn beheben will, wartet, bis er fertig ist – sonst fehlen die Jobs, die noch laufen). Ein anderer war
schneller: die eigene Korrektur verwerfen, soweit sie dasselbe behebt. Nachtlauf: ein neuer Fall (Nummer ab 1.000.000) kommt nach
der Korrektur in `FOUND` (`tests/fixtures.py`); nachprüfen mit `KONTOR_FUZZ_SEEDS=1000` und dem Fall.
