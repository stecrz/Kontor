# Oberfläche im Einzelnen

Teil von `CLAUDE.md` (Oberfläche, Was wo gepflegt wird) – lesen, wenn man `docs/ui`, die Modellauswahl, die Farben (`web/app.css`), Bedienelemente oder Browser-Tests ändert.

## docs/ui – was jede Stelle zeigt
`docs/ui` (Englisch, nur für den Assistenten; Kontor als Ganzes in `kontor.md`, er steht im Systemtext): je Seite eine Datei, Überschrift
`# <seite> — <Name>`, darunter je Stelle `## <seite>.<stelle> — <Name auf dem Bildschirm>` (Teile `###`, Schlüssel mit Punkten); der
Schlüssel steht wörtlich als `data-ex="…"` am umgebenden Element (nie zusammengesetzt). Je Karte, Grafik, Tabelle, Spalte, Zeilenart,
Kennzahl: was die Zahl ist – Wert des Zeitraums, Anteil oder Veränderung (wogegen), Zeitraum, Einheit, Vorzeichen, wie gerechnet,
wovon sie abhängt; keine Bedienung, keine Anleitung. Kurz und genau, je Stelle höchstens etwa 300 Wörter: jede sichtbare Zahl einzeln
(„Betrag: Ausgaben der Position im gewählten Zeitraum; Prozent daneben: Veränderung gegenüber denselben Monaten ein Jahr davor“),
Zeilen- und Spaltenarten einer Tabelle, was Farben und Schraffur bedeuten. Der Rechtsklick gibt dem Assistenten die Stelle und alle
Stellen um sie herum (von der Seite abwärts). `docs/ui` ist die eine Stelle, an der der Assistent nachschlägt, was Kontors Zahlen, Texte und Marken bedeuten und wie gerechnet wird (`search_help`, nach Wörtern und Bedeutung) – `kontor.md` im Systemtext nur der Überblick, nie ein Einzelfall (kostet bei jeder Frage Platz). Was Kontor nach MoneyMoney schreibt (Buchungstexte aus `rules.DEFAULT_TEXTS`, jede Art Marke `#kontor-…`), steht in `bookings.md` – `test_ui_docs` prüft es. Mitgegeben wird, was die Frage braucht, ohne dass das Modell sucht: beim Rechtsklick (auch „Kurz erklären“) die Stelle ganz und die Stellen um sie herum knapp (`_screen_text`); bei einer getippten Frage, die eine Stelle der offenen Seite oder ihres Seitenfensters beim Namen nennt, deren Beschreibung hinter der Frage (`_bearing`: höchstens zwei, kurz, nur ein Name, der etwas sagt – nie für Stellen anderer Seiten, dort wäre ein Alltagswort wie „Notizen“ Rauschen); bei Zahlen aus einem Werkzeug deren Bedeutung im `note` des Ergebnisses. Alles andere holt `search_help`, erst danach der Code (`read_kontor_files`). `tests/test_ui_docs.py` prüft Schlüssel und Dateien, `test_tour`, dass jede sichtbare
Tabelle, Grafik und Karte einer Seite, die der Assistent lesen darf, in einer beschriebenen Stelle liegt.

## Modelle des Assistenten
`llm_local.CATALOG`, Einstellungen → KI-Assistent: nach Zweck gruppiert (für Zahlen und Dokumente, für kurze Fragen, nur für einfache
Fragen – Überschriften ohne die Wörter des Denkaufwands im Chat, damit es nicht wie eine Wahl je Modus wirkt; gewählt wird ein Modell
für alles; dazu „Für einen stärkeren Rechner“ – nie empfohlen), je Modell ein ehrlicher Satz, wofür es taugt – ohne Kennzahlen aus Tests –, stets mit
Genauigkeit und Tempo (eine kleinere Fassung desselben Modells: wie viel schneller bzw. ungenauer als die große),
dazu Hersteller, Lizenz, Dateigröße, Speicherbedarf und ob es auf diesem Mac gut, knapp oder nicht läuft. „Empfohlen“ nur, was dem
Nutzer wirklich etwas bringt: das gründlichste Modell, das gut läuft – richtige Antworten vor Tempo, sonst keines. Was für Zahlen und
Dokumente nicht taugt, steht so da; was nicht in den Arbeitsspeicher passt, nennt, was es braucht, und lässt sich nicht laden. Kontor
wechselt das gewählte Modell nie von selbst.

<a id="farbschemata"></a>
## Farbschemata
Einstellungen → Allgemein, je Gerät (`kontor.palette`, `data-palette` am `<html>`; neben `kontor.theme`/`data-theme`): Neutral
(Standard, setzt nichts) und Schemata aus zwei Grundfarben und einer Akzentfarbe, je hell und dunkel – hell ist die helle Grundfarbe
der Grund und die dunkle die Schrift, dunkel umgekehrt (`ROADMAP.md`, „Farbschemata neben Hell und Dunkel“). Regeln:
- Ein Schema setzt Flächen, Grautöne, Akzent und seinen Auftritt (`test_tour.SCHEME_TOKENS`) und seine eigenen Positionsfarben
  (`SCHEME_POSITIONS`: Positionen der Bilanz `--c-liq` … `--c-verb`, Aktivitäten des Cashflows `--cf-op/inv/fin`, Ring eines
  Kategorieanteils `--cat1-3`; dazu, wo es passt, die Linie des Nettovermögens `--c-nw`) – Neutral behält seine bisherigen. Nie Plus/Minus (`--pos`, `--neg`, `--c-ein`, `--c-aus`) oder Warnungen: grün/rot heißt in jedem Schema dasselbe.
  Positionsfarben untereinander und zum Grund nicht schlechter unterscheidbar als in Neutral (normales Sehen; Rot-Grün-Schwäche ist
  kein Kriterium): `test_positions_apart`.
- Tabelle von Cashflow und Planung: zwei Abstufungen, die sich addieren – der Rang der Zeile (`--row`: Teile, Hauptzeilen, Ergebnisse)
  und darüber die Spalte (Jahr, in der Planung auch Plan), je ein fester Anteil der Schriftfarbe. Nie einer Zeile einen eigenen `background` geben:
  er überdeckt den der Spalte, und die Jahressumme sieht aus wie ein Monat (`YEAR_GROUND` in `tests/test_clickpaths.py`).
- Auftritt (Regeln am Ende von `web/app.css`, nur mit Schema): Licht aus zwei Ecken (`--glow-1/2`, fest hinter allem, `body::before`),
  Seitenleiste und Kopfzeile als Glas, Karten der Übersicht und Grafiken als Glas (`--glass`; nie Tabellen – ihre stehenbleibenden
  Zellen müssen deckend sein), beleuchtete Oberkante (`--edge`, `--edge-line`), Schatten im Ton (`--shadow`), Verlauf der
  Schaltflächen (`--accent` → `--accent-2`, nur bei Schaltflächen ohne eigenen Hintergrund: `:where()`), Ecken (`--radius`). Keine
  eigene Schrift: überall die Systemschrift (eine eigene Schrift nur, wenn sie überall gilt – Tabellen,
  Diagramme, jede Zahl – sonst gar nicht; Serifen in Titeln neben Tabellen in der Systemschrift wirkten halbherzig). Ein Schema darf seine Seitenleiste eigens färben (`… .side { … }`;
  Messing hell: in seinen dunklen Farben). Schrift steht nie allein auf einem Verlauf oder Licht: gemessen wird an den einfachen
  Farben, auch an der Stelle, wo das Licht am stärksten ist (`ColourSchemes.test_readable`).
- Verläufe ohne Stufen: 8 Bit je Farbe machen aus einem weichen Licht auf dunklem Grund sichtbare Ringe (Safari dithert nicht,
  Chrome schon – der Nutzer sah sie in der Mac-App). Über dem Licht und auf Glas liegt deshalb ein feines Rauschen (`--grain`, ein
  eigenes SVG als `data:`, etwa zwei Farbstufen) – `test_flat_old_money_and_grain`; ein neues Licht oder Glas bekommt es mit.
- Die Kopfzeile hat in Ruhe nichts Eigenes – durchsichtig, kein Filter (ein `saturate()` färbte das Licht dahinter und zeigte eine
  Kante neben dem Titel); Glas erst, wenn die Seite darunter scrollt (`under-bar` aus app.js), dann von der
  Seitenleiste bis zum Fensterrand, ebenso die Suche der Hilfe – `test_bar_on_top_in_a_scheme`. Zählt nur, was scrollen kann: Safari
  federt auch eine Seite nach, die nicht scrollt, ihr `scrollTop` kurz über 0 (das Glas blitzte kurz auf).
- Grundflächen nur getönt (OKLCH-Buntheit um 0,01–0,05): kräftige Flächen machen die Grafiken schlechter lesbar. Die Grautöne sind
  die neutralen mit gleicher Abstufung, eingefärbt.
- Ausstrahlung: ein Finanztool für Vermögensaufbau – mächtig, erfolgreich, nie verspielt. Verläufe nur innerhalb
  eines Farbtons (Metall), kein Farbwechsel; Licht gedämpft; Old-Money-Stil (Messing, Wald, Bordeaux, Onyx, Flanell: deckende Flächen,
  Haarlinie im Metall des Schemas, Titel halbfett, die gewählte Seite im Menü mit einer geraden Kante links statt eines Rahmens). Matt, ganz ohne Licht und Verlauf (ein echtes Old-Money-Schema, das hochwertig wirkt, ohne weichen
  Farbübergang): Bordeaux, Onyx, Flanell – kein Glas, Schaltflächen in einer Farbe (`--accent-2` = `--accent`), eine einzige Haarlinie
  um Karten, Tabellen und Grafiken (eine zweite wirkte doppelt umrandet), fast eckig; hell mit Seitenleiste in der
  dunklen Grundfarbe. Onyx und Flanell sind die schlichten, fast farblosen davon (Auswahl bei den schlichten,
  ein Old-Money-Dunkelmodus mit Family-Office-Ausstrahlung – etwas majestätisch, nicht drüber): Onyx warm (Schwarz, Elfenbein,
  Champagner), Flanell kühl (Anthrazit, Kreideweiß, Platin). Flanell steht in der Auswahl gleich nach Neutral (ähnelt ihm am
  ehesten); Onyx hebt sich ab: Kante der gewählten Seite folgt den runden Ecken (wie Bordeaux in 3.17.148),
  Abschnittstitel der Seitenleiste in Champagner, dunkel eine Linie neben der Seitenleiste, die an beiden Enden ausläuft (die
  durchgehende stand zu hell vor dem Schwarz). Die Kopfzeile hat keine eigene Grundfarbe (sie stand als Band vor dem
  Licht; Glas erst beim Scrollen, siehe oben).
- Akzent nie in kräftigem Rot, Koralle, Orange (Minus, Warnung) oder Grün/Limette (Plus) – `test_accent_never_money_colours`; eine
  tiefe Grundfarbe als Akzent (Marineblau, Racing Green, Ochsenblut mit OKLCH-Buntheit unter 0,07) ist kein solches Signal;
  `--accent-soft` dort nie rosa oder weinrot (sähe aus wie ein Fehler, `--err-bg`), sondern steingrau. Ein heller Akzent
  (Gelb, Messing) trägt hell keine Schrift: dort ist `--accent` die dunkle Grundfarbe und der Akzent ihre Schrift (`--accent-ink`).
  `--accent-soft` (Auswahl, Hinweise, eigene Nachrichten) nie in Gelb- oder Orangetönen – sonst sähe ein Hinweis aus wie eine Warnung;
  nur in der Seitenleiste (dort stehen keine Hinweise) darf die gewählte Seite gelb markiert sein (Signal hell).
- Lesbar: jede Schrift auf ihrem Grund mindestens 4,5 : 1 (`ColourSchemes.test_readable`); auf den Seiten nichts unter der Richtlinie,
  was es in Neutral nicht ist (`test_colour_schemes`).
- Gedruckt wird immer hell und neutral. Ein neues Schema: zwei Blöcke in `web/app.css` (hell, dunkel – Farben als Hex, Licht als rgba), seine
  Scheibe (`.pal-sw[data-pal=…]`), `PALETTES` in `web/app.js`, Name und Tooltip (`farbe_<name>`, `farbe_<name>_tip`) in `web/i18n.js`.
  Ansehen: `python3 tests/preview.py <ordner> '#overview' --palette <name>`.

## Bedienung: Namen, Tastatur, Tippflächen
- Rand der Seite: unten so viel Raum wie zur Seitenleiste (`main`: 24 px, am iPhone 12 px, dazu der Rand des Geräts) – gleich,
  was die Seite beendet (Karte, Tabelle, Textzeile, zugeklappter Abschnitt); kein Außenabstand des letzten Elements kommt dazu
  (die Regel unter `main` in app.css), keine Zeile Text als Fußnote am Ende. Eine Liste, die das Fenster füllt, endet ebenso
  (`fillWin`); Raum, den `routeKeeping` unten lässt, geht, sobald er nicht mehr zu sehen ist. Eine Scrollleiste nur, wo es
  wirklich etwas zu scrollen gibt. `test_tour` (`END_ROOM`) prüft jede Seite, der Nachtlauf jeden Zustand beim Scrollen.
- Eine Kategorie steht nie nur mit ihrem Namen da (viele heißen gleich: „Miete“ jeder Immobilie): auf der Seite `katHTML(pfad)` –
  klein und grau davor die Eltern, die sie von den anderen unterscheiden („Parkweg › … › Miete“; „…“ = ausgelassene Ebenen; der
  ganze Pfad bleibt im Dokument und steht im Tooltip) –, als reiner Text `katShort(pfad)`, in einer eigenen Zeile unter dem Namen
  `katPlace(pfad)` (in einem Baum, der es selbst zeigt, nur bei mehrfach vorkommenden Namen: `katTwice`), die gespeicherte Kategorie einer Regel `catSet(...)`; in einer Auswahl der ganze Pfad (`CP`) oder der Baum. Nie
  `split(' / ').pop()` oder die letzten zwei Ebenen. Welche Eltern bleiben, sagt allein der Baum (`katLevels`), kein Name ist im Code
  bekannt. Tests: `test_categories.WhereItLies`, `test_e2e.WhereACategoryLiesBrowserTest`, im Nachtlauf `CAT_AT`.
- Namen für VoiceOver und Sprachsteuerung: Text, `<label>`, `aria-label` oder `title`. Felder und Menüs in Tabellen und Formularen
  benennt `nameControls` (app.js) von selbst nach Spalte und Zeile bzw. dem Label daneben; ein Knopf nur aus einem Icon oder ein
  fokussierbares Diagrammteil braucht `aria-label`. `test_tour` (`NAMED`) prüft jede Seite.
- Tastatur: klickbare Tabellenzellen macht `keyCells` (app.js) von selbst erreichbar – je Tabelle ein Halt für Tab, Pfeiltasten
  zwischen den Zellen, Enter/Leertaste wie der Klick; alles andere Klickbare ist ein Knopf oder Link oder bekommt `tabindex="0"` und
  Enter. `test_tour` (`KEYS`) prüft jede Seite. Nie „öffnet die Tastatur“ schreiben: der Nutzer las es als Bildschirmtastatur.
  Steht ein Umsatz der Liste unter Umsätze & Belege im Seitenfenster, gehen ↑/↓ durch die Liste wie in Mail (`umsStep`: Zeile
  markiert und im Bild, der Fokus wandert mit; nicht beim Tippen, mit Fokus im Seitenfenster oder mit ⇧).
- Eine Seite aus zwei Teilen (Steuer): Jeder Teil behält Adresse, Code und `docs/ui`-Datei, der zweite steht in `PART_OF`
  (app.js) – kein eigener Menüeintrag, eine gemeinsame Reiterleiste aus `SUB_LABEL` (`buTabs`), gleicher Titel, gleiches Symbol;
  eine gewählte Gesellschaft gilt für beide (`entPick`). Ein neuer Reiter: nur ein Eintrag in `SUB_LABEL` und `PAGE_HELP`. In Texten immer mit dem
  ganzen Namen („Steuer → Umsatzsteuer“, `test_rules`). „Buchhaltung“ heißt nur die Quelle („laut Buchhaltung“, „EBITDA aus der
  Buchhaltung“), nie die Seite.
- Fokus: Jedes Bedienelement zeigt ihn, wenn die Tastatur dort steht – die Regel oben in app.css (`:focus-visible`: 2 px in
  `--accent`) gilt für alles; `outline:none` nur, wo etwas anderes ihn zeigt (Rahmen des Felds, Strich im Diagramm), und auch dann
  mit 3 : 1 zur Umgebung und zum Zustand ohne Fokus (ausgewählt, offen und fokussiert sehen verschieden aus). In einem Rahmen, der
  abschneidet: `outline-offset` negativ. Ein Schalter oder Haken, den Kontor selbst zeichnet, wird unsichtbar gemacht
  (`opacity:0`), nie `display:none` – sonst erreicht ihn keine Taste. Was geschlossen neben dem Fenster liegt (Seitenfenster, Menü
  am iPhone), ist `visibility:hidden`. Was stehen bleibt, während der Rest scrollt (Titelleiste, Tabellenkopf, Namensspalte), verdeckt
  den Fokus nicht (`focusClear`). Zeichnet ein Schalter die Seite neu, steht der Fokus danach wieder auf ihm (`keyHeld`, `keyPut` in
  `route()`; dafür hat er eine `id` oder `data-…`). Das Suchfeld, in dem man tippt, bleibt dabei dasselbe Element (`ufqStay`) – in einem
  neuen nimmt ⌘Z nichts mehr zurück. `test_tour` (`FOCUS`) prüft jede Seite, jede Art Bedienelement einmal in allen Farbschemata, der
  Nachtlauf geht mit Tab durch die Seiten (`do_tab`).
- Fragen: jede eigene Frage geht durch `dialog()` (`choose`, `askPassword`, app.js) – Enter ist die erste Antwort, Esc bricht ab, Tab
  bleibt im Fenster, danach steht der Fokus, wo er war; solange sie offen ist, wirkt kein Kürzel der Seite (`cmdFree`). Kein
  zweites Fenster daneben bauen (`test_tour.StandardsTest`); eines mit eigenen Feldern richtet sich über `wire` ein (`reportDlg`), der
  erste Knopf darin ändert nichts (Enter).
- Schnellsuche (⌥Leertaste, `SEEK` in app.js): sucht und springt nur, nie eine Aktion. Eine neue Seite, ein neuer Reiter (`TITLES`,
  `SUB_LABEL`), Konto, Bereich, Vertrag … ist von selbst darin; eine neue **Einstellung oder ein neues Regelfeld** kommt mit seinem
  i18n-Schlüssel in `SEEK_SET` (Adresse → Beschriftungen; was zu einem Abschnitt gehört, in dessen Liste – fehlt es gerade auf der
  Seite, wird der Abschnitt markiert), gibt es sie nur an manchen Orten, mit Bedingung in `SEEK_IF`. Wörter, nach denen man sucht,
  ohne dass sie dastehen („Dunkelmodus“): `seek_w_<schlüssel>` in i18n.js. `tests/test_seek.py` liest die Beschriftungen aus dem Code
  und von den gezeichneten Seiten und nennt, was fehlt. Eine neue Art von Daten: `seekItems` (Name, wo, Ziel, `mark` = die Stelle);
  was die Seite nicht ganz hat (Umsätze, Belege), sucht der Dienst (`/api/find`, `service.quick_find`): kommt seine Antwort gleich, steht
  sie eingereiht da, sonst darunter – nichts rückt weg.
- Nach Bedeutung (`MEANT`, `/api/find/meaning`, `assistant.meant`): kommt nach den Worttreffern, steht getrennt von ihnen und zählt nie
  mit; die Wahl bleibt, wo sie stand, und die Zahl neben einem Namen ist genau, was der Klick zeigt. Die Anfrage wartet nie auf den
  Start des Modells (`wait`: später noch einmal gefragt) und startet keins, das der Nutzer gestoppt hat. Ein weiteres Suchfeld nimmt
  `meantAsk` (mit `here`: noch gewollt?) und `meantLine`, nichts Eigenes.
- Große Listen: übliche Namen stehen ganz da, keine Spalte außerhalb des Bildes – bei 1360 und 1512 px und am iPhone
  (`test_tour`, `BIG_LISTS`: eine neue große Liste dort eintragen; frei sind nur Freitexte wie der Verwendungszweck). Breiten aus dem
  Inhalt aller Zeilen, nicht nur der gezeigten (`umsLevels`, `tx_usual` – beim Scrollen und Suchen springt nichts); ein
  Kategoriepfad verliert seine oberen Glieder, nie das letzte (`umsPath`: im Dokument bleibt der ganze Pfad, für Kopieren und
  VoiceOver); am iPhone eine zweite, graue Zeile statt weiterer Spalten. Viele fast gleiche Zeilen (Raten eines Darlehens): eine Zeile
  mit Zeitraum und Summe, die sich aufklappt (`bkGroups`, `BK_GROUP`) – nie, was der Nutzer einzeln ansehen soll; ist darin etwas zu
  prüfen, beginnt sie aufgeklappt.
- Einrichtung: Den Weg von Schritt zu Schritt zeigt auf jeder Zielseite nur die Leiste unter dem Titel (`setupBar`, app.js) – keine
  eigenen Knöpfe „weiter“ auf der Seite. Ein neuer Schritt ist ein Eintrag in `MODULES` (`href`, `d`: wozu, `waits`: was offen ist)
  und in `App.setup_steps` (service.py: die eine Stelle, die sagt, was erledigt ist; auch für „Einrichtung prüfen“); muss „Weiter“
  dort erst etwas tun (speichern, lesen), setzt die Seite beim Zeichnen `WALK.take`. `test_setup` prüft jeden Schritt (`PAGES`).
- Filter, deren Wahl man selten ändert (unter Kategorisieren: Bereiche, Zeitraum, Betrag; unter Umsätze & Belege: Zeitraum,
  Kategorien, Betrag): Auswahlknopf `details.fpop` (`fpop`/`kzPop` in app.js; der Betrag auf beiden Seiten gleich: `amtPop`,
  `amtBind` – Ausgaben/Einnahmen und von–bis ohne Vorzeichen) – zeigt, was gilt, die Wahl in einem Feld darunter mit Name und „?“; eins zugleich offen, ein Klick daneben
  oder Esc schließt (Esc zurück auf den Knopf), beim Neuzeichnen bleibt es offen (`data-keep`); das Feld liegt über der Seite, unter
  der Leiste oben (darunter Liegendes mit eigenen stehenbleibenden Teilen: `isolation:isolate`); in `test_clickpaths` eine Ebene
  (`LAYER`, `FREE`) mit eigenem Schritt (`do_filter`).
- Selbstspeichern mit „Rückgängig“ (Planung: `PLU`, `PLAN_FIELDS`, `planUndo` in app.js): Jedes Feld nennt mit `data-pk` seinen Platz
  und mit `data-pf`, was gesendet wird; der Dienst merkt sich je Änderung den Stand davor (`plan_update`, `_plan_undo`, nur im
  Arbeitsspeicher). Was sich zurücknehmen lässt, fragt nicht vorher (Löschen); was alles abräumt („Plan zurücksetzen“), fragt
  trotzdem. Was zusammen erst einen Sinn ergibt (neues Ereignis), trägt `data-wait` und hat einen Knopf.
- Seltenes je Zeile steht hinter einem Schild neben dem Namen (`.tag[data-rule]` mit „▾“, `role="button"`, `aria-expanded`; Klick, ↩,
  Leertaste): Es sagt, was gilt; umrandet (`own`) heißt, es weicht ab. Die Felder werden erst beim Öffnen gezeichnet (`planEdit`).
- Aufklapper (`<details>`): Kontor zeichnet Seiten von selbst neu (neue Zahlen im Hintergrund, etwas gespeichert) – was offen ist,
  bleibt offen: `data-keep="<name>"` und `${keepOpen('<name>')}`, je Eintrag einer Liste mit seiner Kennung im Namen
  (`test_tour.FoldsKeepTheirState`, in `test_clickpaths` `do_redraw`).
- Eine offene Seite folgt von selbst, was im Hintergrund geschieht (`pollStatus`, `DATA_TABS`; Auto-Buchungen: gleich mit dem Abgleich,
  `runSig`) – nie erst nach einem Klick; geht es gerade nicht (Seitenleiste offen, Feld in Arbeit), aufgeschoben, nicht verloren
  (`BER.redraw`). Auch, wer erst tippt, während die Seite schon geladen wird, behält es: `route()` sieht direkt vor dem Zeichnen noch
  einmal nach, dieselbe Seite bleibt stehen, bis es gespeichert ist, eine andere kommt erst danach (`SettingsOrderTest`). Speichert ein
  Feld sich selbst, zeichnet danach `redrawQuiet()` (nicht `route()`), ein Teil der Seite hebt das Feld auf, in dem man steht
  (`nkFill`, `afFill`): Wer im nächsten Feld weitertippt, verliert nichts (`PropertyOrderTest`).
- Mauszeiger zeigt, was ein Klick tut: Hand auf allem Klickbaren (Knöpfe, Links, Aufklapper, klickbare Zeilen und Zellen, auch
  sortierbare Spaltenköpfe); Pfeil auf Deaktiviertem, in Menüs (Rechtsklick, wie macOS), auf Beschriftungen von Haken und
  Auswahlfeldern (wie macOS) und auf Diagrammteilen, die nur einen Tooltip zeigen; Hilfe-Zeiger auf „?“ und Erklärtem, das sonst nichts tut (`.tipped`; ein erklärter Link oder Knopf zeigt die Hand);
  Kreuz auf bearbeitbaren Planzellen (wie eine Tabellenkalkulation); Pfeile zum Ziehen an Achsen und Spaltenrändern; Textzeiger nur,
  wo sich Text markieren oder eingeben lässt. Mac-App: im Streifen oben, der das Fenster verschiebt, der Pfeil wie über einer
  Titelleiste – überall außer auf den Stellen, die ein Klick bleiben (`chromeIn`, Klasse `in-band` am `<html>`; dieselbe Prüfung wie
  `mac_app.swift`). `test_clickpaths` hält es nach jedem Schritt fest (`LAYOUT` 6., `BAND`), `test_e2e` (`test_mac_app_in_the_interface`)
  den Streifen.
- Oberer Rand am iPhone (iOS ab 26, App vom Home-Bildschirm und Safari): iOS macht den oberen Seitenrand unscharf, solange dort keine
  feste Leiste liegt – die Titelleiste (sticky) erkannte es erst nach dem ersten Scrollen. Deshalb liegt `#edge-top` (index.html,
  app.css) von Anfang an über allem: fest, ganze Breite, über 10 px hoch (WebKit sucht 4 px unter der Mitte des oberen Rands und
  liest die Farbe ab 10 px aus dem Stil), in `--bg`, malt nichts (`background-clip:text` ohne Text), nimmt keinen Tap; neue Farben
  (hell/dunkel, Farbschema): ein neues Element (`edgeTop`), sonst liest WebKit sie nicht. Nichts darf dort höher liegen. `test_e2e`
  (`test_top_edge_for_ios`), der Nachtlauf nach jedem Schritt (`EDGE_TOP`). Ein Zeichen für die Statusleiste
  (`apple-mobile-web-app-status-bar-style`) gibt es bewusst nicht: mit `black-translucent` bleibt die Unschärfe (so andere Web-Apps).
- Gedrückt halten statt Rückfrage: was in MoneyMoney bucht oder viele Umsätze auf einmal ändert, ist ein Knopf mit `class="hold"`
  und `title="${esc(holdTip(…))}"` (`HELD`/`HOLD_MS` in app.js: der Klick erreicht seine Handler erst nach dem Halten; Leertaste/Enter
  gehalten wie die Maus; ein Klick ohne Drücken – VoiceOver, Sprachsteuerung, `el.click()` – gilt als gehalten; ein Textfeld mit
  Fokus wird beim Drücken verlassen, damit es vor dem Auslösen zeigt, was gilt; nach dem Auslösen erreicht kein Klick und keine
  Taste desselben Drucks das, was inzwischen darunter liegt oder den Fokus hat; wer einen Titel später neu setzt, auch mit
  `holdTip`). Kein `confirm()` davor. Einzelnes Zuordnen bleibt ein Klick; Rückfragen, die etwas erklären oder eine Wahl lassen, bleiben Fenster. Browser-Tests
  halten mit `pg.click(sel, delay=HELD)` (`test_e2e`); `test_rules` hält die Liste der Knöpfe, der Nachtlauf hält und klickt sie
  (`do_hold`, `HALF_DONE`).
- Wird die Seite beim Halten neu gezeichnet, passiert nichts – was der neue Knopf täte, hat noch niemand gesehen –, und Kontor sagt es
  (`halten_neu`). Eine erledigte Zeile verschwindet mit `rowDone`: der zweite Klick eines Doppelklicks trifft danach nie die Zeile, die
  nachgerückt ist, auch bei „Bewegung reduzieren“ (`ROW_GONE`); ↩ in einem Feld solcher Zeilen löst gehalten nur einmal aus (`e.repeat`).
- Im Hintergrund neu gezeichnet (`quietRoute`), bleibt die gelesene Stelle, wo sie beim Zeichnen steht – auch wenn währenddessen gescrollt wurde
  oder Teile darüber erst danach wiederkommen (`stayPlace`, `holdPlace`). Ein anderer Teil derselben Seite (`?tab=`) ist kein eigener Schritt
  im Verlauf (`goWithin`).
- „Bewegung reduzieren“: der Block am Ende von app.css schaltet jeden Übergang aus und ersetzt, was sich bewegt, durch ein ruhiges
  Bild – nichts davon einzeln daneben. Ein neues `@keyframes`, das etwas verschiebt, bekommt dort seine ruhige Fassung; Scrollen
  und Gleiten im Skript fragen `glides()` bzw. `calm()`. `test_tour` (`MOTION`, `GLIDES`), der Nachtlauf in jedem fünften Fall.
- Übergänge nur, wo Apples Bedienelemente sie selbst haben, kurz (≤ 0,25 s) und bei „Bewegung reduzieren“ ohne: Schalter (`.switch`)
  streckt den Knopf beim Drücken, Segment-Knöpfe (`.seg`) gleiten zur neuen Wahl (`seg-glide`, auch wenn der Klick neu zeichnet),
  das Menü eines Rechtsklicks (`ctxMenu`) öffnet am iPhone aus dem Finger. Was sehr oft geschieht, ohne Übergang: eine Seite kommt
  sofort (kein Einblenden), das Menü mit der Maus sofort wie in macOS. Wartet Kontor, erst nach 400 ms „wird geladen“; was sicher
  gelingt, gleich zeigen. Nichts Verspieltes (kein Magnet-Knopf, keine Neigung, kein Gummiband, keine Masken).
- Tippflächen am iPhone: keine vergrößerten – Felder, Menüs, Knöpfe und Haken so groß wie am Mac (die 44 pt aus 3.17.143 samt
  `TAPS`/`SMALL_TAPS` zurückgenommen). Keine unsichtbare Fläche per `::before` um Knöpfe (versucht: sie lag über dem Inhalt des Knopfs und machte die Seite am
  rechten Rand breiter als den Bildschirm).
- Bereichsleiste oben (`bereichSeg`): Knöpfe, solange sie neben dem Titel passen (die anderen Namen bis auf ihre ersten Buchstaben
  gekürzt, der gewählte ganz); müsste sie scrollen oder würde der gewählte Name gekürzt, ein Auswahlknopf (`.fsel`) so breit wie
  der gewählte Name. Gemessen bei jedem Zeichnen – Seitentitel gesetzt (`route`), Breite der Titelleiste geändert (Fenster,
  Seitenfenster des Assistenten) –, immer erst als Knöpfe. Sie scrollt nie (`test_tour`, `AREA_BAR` im Nachtlauf).
- Hilfe: Das „?“ am Seitentitel führt in den Abschnitt der Seite (`PAGE_HELP`); kein Link auf der Seite führt noch einmal dorthin –
  nur eine Warnung darf auf ihre Erklärung verweisen. Der Nachtlauf prüft es auf jeder Seite (`test_clickpaths`, `SAME_HELP`).

## Tempo in Safaris Engine

Viele Stellen eines langen, schon gezeichneten Textes ändern (Links setzen, Treffer markieren): losgelöst (`offPage`), dann einmal
einsetzen. WebKit braucht je ersetztem Textstück etwa 40 ms, Chrome fast nichts – die Suche in der Hilfe stand dort bis zu 80 s
still, ohne dass es ein Test in Chrome zeigte. Was an viel Text oder vielen Zeilen arbeitet, deshalb in beiden Engines messen
(`test_help_and_headings_in_both_engines`).

## Browser-Tests
Neue Browser-Tests warten auf einen Zustand (`until(…)`, `wait_for_function`), nie eine feste Zeit, und vergleichen Maße miteinander,
nie mit festen Pixeln oder Schriftbreiten. GitHub prüft, was es lokal nicht gibt – Safari-Engine (WebKit), andere Schriften,
langsamere Rechner; lokal läuft nur Chrome: `release.py` nimmt bei geänderter Seite alle Seiten-Tests (`test_e2e`) im Browser mit,
andere Browser-Tests nur, wenn `--tests` sie nennt. Ansehen: `python3 tests/preview.py <ordner> '#route'` (hell/dunkel, Mac/iPhone; `--js` z. B. für ganze Tabellen; `--palette` ein Farbschema) –
Skill `ui-check`.
