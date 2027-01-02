# Fahrplan

Reihenfolge = Priorität. Jeder Punkt ist fertig, wenn alle Kriterien erfüllt sind, die Tests grün sind und die Version
veröffentlicht ist (Skill `release`).

Alle Seiten sind geprüft (Gesamtprüfung 3.19.0); keine trägt mehr „Alpha“.

## Ziel: dein digitaler CFO
Kontor ist eine Finanzplattform für eine Person, deren Vermögen zu großen Teilen aus Beteiligungen besteht: ein Überblick über
das Privatvermögen und die Gesellschaften dahinter – und ein KI-Assistent, der wie ein loyaler, kompetenter Finanzchef (CFO)
mitarbeitet. Alles lokal auf dem Mac. Zuerst für den Nutzer selbst.

- **Kein Haushaltsbuch.** Schwerpunkt Beteiligungen, Immobilien und Darlehen – privat, in kleinen Gesellschaften (z. B. GbR mit
  mehreren Immobilien) und in großen (GmbH bis etwa 100 Mio. € Umsatz, auch mit eigenen Beteiligungen).
- **Von der Gesellschaft ins Privatvermögen.** Je Gesellschaft Bilanz und Cashflow, daraus ein Firmenwert nach wählbarem
  Verfahren – heute der Stand des Bereichs (Buchungsregel Beteiligung), künftig z. B. EBITDA × Vielfaches nach Bereinigungen per
  Regel (Geschäftsführergehalt, Sonderkosten). Der Anteil fließt automatisch ins Privatvermögen, auch über mehrere Stufen.
- **Gesellschaften auch führen, nicht nur ansehen.** GbR: Objekte mit Kalkulation, AfA, Steuer, Umsatzsteuer-Voranmeldung,
  Nebenkostenabrechnung und Ausschüttungen an die Gesellschafter für ihre Steuer (steuerlicher Gewinn trotz Tilgung ohne
  Geldzufluss). GmbH: Zahlen aus der Buchhaltung (DATEV über das Data-Warehouse, BWA, SuSa, Wertenachweise), denn Bankdaten
  allein kennen weder Zahlungsziele noch Verbindlichkeiten oder Ware. Kontor ersetzt die Buchhaltung nicht, es liest sie.
- **Der KI-Assistent ist der Kern.** Ein lernender Mitarbeiter: kennt alle Zahlen, merkt sich, was der Nutzer ihm sagt (ohne
  feste Grenze), erklärt die Lage jederzeit, findet Muster, Auffälligkeiten, Risiken und Aufgaben und meldet sie von selbst,
  vergleicht (Benchmarking) und nimmt Routinearbeit ab – über Regeln, die der Nutzer einmal bestätigt.
- **Grundlage MoneyMoney** (Bankdaten, Kategorien); auf lange Sicht auch ohne MoneyMoney nutzbar – dann ist es eine Quelle unter mehreren.

## Leitlinien (in dieser Rangfolge)
1. **Sicherheit.** Niemand außer dem Nutzer kommt an Kontor oder seine Daten, niemand kann über Kontor etwas verändern. Der echte
   Kontozugriff bleibt bei MoneyMoney: nie Überweisungen (auch keine vorausgefüllten), in MoneyMoney nur der enge, geprüfte
   Schreibrahmen aus `CLAUDE.md`. Eingeschleuste Befehle (in Buchungstexten, Dateien, Belegen, Antworten des Modells) lösen
   nichts aus – deshalb führt die KI nie selbst aus, sie schlägt vor.
2. **Privatsphäre.** Alle Daten bleiben auf dem Mac, verschlüsselt, lesbar erst nach Anmeldung bei Kontor. Standard: offline.
   Verbindungen nur, wo der Nutzer sie zugelassen hat (fest eingestellt oder je Zugriff freigegeben), nie mit seinen Daten nach außen.
3. **Kontrolle.** Alles sichtbar, abschaltbar, rückgängig zu machen; der Assistent jederzeit zu stoppen.
4. **Nachvollziehbarkeit.** Jede Aktion (Einträge, ausgeführte Regeln, Gemerktes, Abrufe) steht mit Zeit und Auslöser im
   Protokoll – Inhalte der Unterhaltungen nie.
5. **Richtig statt geschätzt.** Jede Zahl mit Herkunft (Ist, Plan, Annahme; Quelle und Stand); Unbekanntes heißt „unbekannt“;
   Summen gehen auf den Cent auf.

## Entschieden (Nutzer, 2026-11-21)
Gilt, sobald beim jeweiligen Punkt umgesetzt; dann in `CLAUDE.md` (Sicherheit) übernehmen und hier „(umgesetzt in X.Y.Z)“
anhängen – nie löschen.
- **Reihenfolge:** Sicherheit vorab, dann KI, dann GbR-Entlastung, dann Gesellschaften (Bewertung, Data-Warehouse), dann Planung.
- **Automatik:** Die KI schlägt Regeln vor (z. B. „Umsätze von X immer Kategorie Y“); nach einmaligem Klick führt Kontor sie
  selbst aus – sichtbar, protokolliert, abschaltbar, jedes Ergebnis rückgängig zu machen. Die KI selbst ändert nie etwas.
  Ersetzt „Kontor ordnet nie selbst zu“ durch: nur über so bestätigte Regeln. (umgesetzt in 3.18.393: Kategorieregeln)
- **Daten erst nach Anmeldung:** Kontors Daten sind ohne Anmeldung (Passwort oder Touch ID) unlesbar, auch für jemanden am
  entsperrten Mac; der Schlüssel liegt danach nur im Arbeitsspeicher, bis der Dienst endet. Nach Neustart oder Update einmal
  anmelden, danach läuft alles im Hintergrund weiter, auch bei gesperrtem Kontor. (Heute liegt der Schlüssel im Schlüsselbund und
  ist dort für jedes Programm des Nutzers ohne Rückfrage lesbar.) (umgesetzt in 3.16.83)
- **Data-Warehouse (BigQuery):** eigener Zugang nur zum Lesen (Dienstkonto mit Leserecht auf die nötigen Daten und Recht zum
  Abfragen), einmal am Mac eingerichtet; Kontor speichert ihn selbst verschlüsselt, an die Anmeldung gebunden (nicht frei lesbar im
  Schlüsselbund), nur im Arbeitsspeicher entschlüsselt; nie im Protokoll, in Sicherungen, Paketen oder für die KI erreichbar.
  Verbindung nur zu Googles Adressen für BigQuery und Anmeldung, nur feste Abfragen aus Kontors Code (kein freies SQL), nichts
  nach außen außer der Abfrage. Abschaltbar; bei Google jederzeit widerrufbar. Ausnahme von „keine Zugangsdaten speichern“.
  Salden (umgesetzt in 3.18.410), Buchungen (umgesetzt in 3.18.420). Selbst entschieden (zurückzunehmen auf Wunsch):
  - Fester Vertrag statt freier Abfragen: der Nutzer legt eine Sicht `kontor_salden` mit festen Spalten an (Beispiel in der Hilfe). Grund: sein
    Data-Warehouse sieht aus, wie es aussieht – die Anpassung gehört in sein SQL, wo er sie prüfen kann, nicht als Einstellung nach Kontor; und
    nichts, was er eingibt, wird Teil einer Abfrage. Kontonamen stehen in derselben Sicht statt in einer zweiten.
  - Kontor unterschreibt selbst (RS256 mit Python), statt `openssl` zu rufen: der Schlüssel verlässt den Dienst so nie.
  - Zugriffsbereich `cloud-platform.read-only`, nicht `bigquery.readonly`: letzteren nimmt Google für Abfragen nicht an. Die Grenze ziehen die
    zwei Rollen des Dienstkontos (Datenbetrachter auf den Datensatz, Jobnutzer).
  - Ein Monat zählt erst 40 Tage nach seinem Ende (einstellbar 0/10/20/40): vorher fehlen Kosten, Ergebnis und Firmenwert wären zu hoch.
  - Dateien des Nutzers zählen vor dem Data-Warehouse (bewusst geladen gegen automatisch), je Gesellschaft umstellbar; Abweichungen je Konto sichtbar.
  - Was im Data-Warehouse verschwindet, wird genannt, nie gelöscht; ordnet der Nutzer eine andere Gesellschaft zu, gehen die Listen der bisherigen.
    Salden, die zusammen nicht null ergeben, nimmt Kontor nicht (halb geladen). Eine fehlerhafte Zeile weist ihre Gesellschaft ab, die anderen nicht.
  - Buchungen fragt Kontor erst ab, wenn der Nutzer ein Konto öffnet, und speichert sie nicht: gerechnet wird aus den Salden, Hunderttausende
    Buchungen auf dem Mac brächten keine Zahl mehr, aber Texte mit Namen von Kunden und Mitarbeitern. Abstimmung gegen die Veränderung des Saldos.
  - Zugang nur je Mac, in keiner Sicherung: ein verlorener Datenträger soll keinen Zugang zur Buchhaltung aller Gesellschaften enthalten.
- **Name:** Untertitel „Dein digitaler CFO“ (seit 23.11.2026 mit Punkt: „Dein digitaler CFO.“); in der Oberfläche heißt er weiter „KI-Assistent“.
- **Internetsuche (nur lesen):** kostenlos, ohne Kreditkarte, nur über offizielle Schnittstellen, in drei Stufen – der Assistent
  nimmt die erste, die passt: (1) Wissen, Recht, Zahlen ohne Konto: Wikipedia/Wikidata, Gesetze im Internet, Rechtsinformationsportal
  des Bundes, BMF/BFH, GLEIF, Destatis, Bundesbank, EZB, Eurostat, OECD; (2) Nachrichten und Branche ohne Konto: tagesschau-Suche,
  GDELT, Feeds der Portale – nur frei Zugängliches, nie an Bezahlschranken vorbei; (3) allgemeine Websuche nur mit eigenem
  kostenlosem Tavily-Schlüssel des Nutzers (Kontor stoppt vor dem Freikontingent), ohne Schlüssel keine Stufe 3. Kein Abgreifen
  von Suchmaschinen ohne Schnittstelle (DuckDuckGo verbietet es). Jeder Zugriff erst nach Freigabe mit Quelle, Suchbegriffen und
  Adresse; Kontor sucht (nicht das Modell), nur an diese festen Adressen, nie mit eigenen Daten; Seiten liest ein abgeschotteter
  Prozess, danach keine Änderungen im selben Chat. (geändert am 22.11.2026 auf Wunsch des Nutzers: Stufe 3 auch ohne Schlüssel über
  Tavilys Zugang ohne Konto, eigener Schlüssel optional für mehr Abrufe; an alle Quellen, auch Wikimedia, nur eine neutrale Kennung –
  Anonymität vor Wikimedias Kennungsregel; lehnt eine Quelle deshalb ab, sagt es die Karte) (umgesetzt in 3.16.48 und 3.16.95;
  BFH über das Rechtsinformationsportal; Feeds von BMF, Bundesbank und EZB. Nicht drin: Destatis-GENESIS – nur mit Konto und Abfragen
  per POST –, deutsche Zahlen über Eurostat und Bundesbank; IWF – neue Schnittstelle seit 2025, Zugang ohne Anmeldung unklar; Feeds von
  Branchenportalen (Stufe 2) sowie von BFH, BaFin und Destatis – Adressen nicht prüfbar)
- **Internetsuche – Freigabe gebündelt (Nutzer, 2026-11-22):** Der Assistent plant seine Recherche zuerst (was, welche Quellen, bis
  zu welcher Stufe) und fragt dann einmal: eine Karte mit allen Abrufen, jeder abwählbar, ein Klick gibt sie frei – danach arbeitet
  er. Was gesendet wird, steht auf der Karte; lange Adressen und die Einzelheiten eines Abrufs klappen auf. Ersetzt oben „jeder
  Zugriff erst nach Freigabe“ durch: jeder Zugriff steht vor dem Klick auf der Karte. (umgesetzt in 3.16.76)
- **Internetsuche – vertrauenswürdige Quellen ohne Rückfrage (Nutzer, 2026-11-22):** Je Chat einmal erlauben, danach sucht und
  liest der Assistent bei vertrauenswürdigen Quellen ohne Freigabe – im Chat als Info; welche Quellen und Websites vertrauenswürdig
  sind, stellt der Nutzer in den Einstellungen ein. Konkrete Websites außerhalb davon immer einzeln freigeben, auch im erlaubten
  Chat. Ersetzt für vertrauenswürdige Quellen „jeder Zugriff steht vor dem Klick auf der Karte“. (umgesetzt in 3.16.92)
- **Gedächtnis des KI-Assistenten:** Er merkt sich von selbst, was dauerhaft ist – über den Nutzer, seine Pläne, Entscheidungen,
  Menschen, Vorlieben und wie er antworten soll –, auch über Finanzen hinaus („zweites Gehirn“, nur auf diesem Mac). „Merk dir …“
  gilt immer, „Vergiss …“ löscht. Nur aus den eigenen Worten des Nutzers, nie aus Buchungstexten, Belegen, Dateien, Webseiten oder
  Werkzeug-Ergebnissen (geändert am 23.11.2026: auch aus der Antwort, sinngemäß – siehe „Gedächtnis kompakt“). Gespeichert sofort; die Antwort zeigt „Gemerkt: …“ mit „Rückgängig“. Jede Notiz mit Datum und Herkunft
  (Unterhaltung); widerspricht eine neue einer alten, ersetzt sie diese sichtbar („ersetzt: …“, rückgängig). Zwei Stufen, damit es
  ohne Grenze wachsen kann und jede Anfrage gleich viel kostet: ein Steckbrief in jeder Anfrage (angeheftete, dann zuletzt gemerkte
  und benutzte Notizen; höchstens etwa 1.500 Token, ändert sich selten – der Zwischenspeicher greift) und eine Suche für alles
  andere (Notizen und gespeicherte Verläufe; nur das Passende kommt zur Frage). Beruht eine Antwort auf Gemerktem, sagt er es.
  Liste unter Einstellungen → KI-Assistent: ansehen, ändern, anheften, löschen, alles vergessen. Verschlüsselt, nie im Protokoll
  oder in Paketen; in der Sicherung enthalten; Zurücksetzen und Deinstallieren löschen es. Jedes Merken, Ersetzen und Vergessen
  mit Zeit im Änderungsprotokoll.
  Ergänzt am 22.11.2026: Text, den der Nutzer in seine Nachricht einfügt, zählt als seine eigenen Worte (Notizen daraus tragen den
  Hinweis „aus eingefügtem Text“); „Merk dir das“ zu einer Antwort gilt sofort. Die Suche findet von Anfang an auch nach Bedeutung
  (ein kleines drittes Modell auf diesem Mac, abgeschirmt wie die anderen; ohne es nach Wörtern) – derselbe Baustein dient danach
  auch der Hilfe- und der Umsatzsuche. (teilweise umgesetzt in 3.16.71: verschlüsselte Ablage, Liste in den Einstellungen,
  Steckbrief in jeder Anfrage, Sicherung, Protokoll; 3.16.81: Merken aus dem Chat; 3.16.93: Suche nach Wörtern; 3.16.97:
  nach Bedeutung; 3.16.98: Suche in Verläufen; 3.16.99: Hilfe und Umsätze im Assistenten; die Suchfelder der Seiten: „Schnellsuche
  wie Spotlight“)
- **Update-Prüfung:** Bevor ein Update installiert wird, liest die installierte Version die neuen Dateien – ohne etwas davon
  auszuführen – und vergleicht, was über das Programm hinausreicht: Netz, andere Programme, nachgeladener Code, Umwege dorthin,
  Internet-Adressen, Orte, von denen aus der Mac Programme startet, Helfer und Skripte, die Abschirm-Regeln und die Prüfung selbst.
  Nichts Neues darunter: Installation wie bisher mit einem Klick, ohne ein Wort. Sonst wartet das Update – „!“ im Menü bei
  Einstellungen, die Funde unter Updates – und wird nur mit der Freigabe des Nutzers für genau diese Dateien installiert, am Mac.
  Geprüft wird weiter automatisch (täglich), installiert nie von selbst – auch nicht llama.cpp und Modelle des Assistenten.
  Grenze: Die Prüfung engt den Weg für eine untergeschobene Änderung ein, sie schließt ihn nicht (wer sie kennt, kann sie mit
  Aufwand umgehen); der nächste Schritt wäre, den Dienst selbst in macOS' Sandbox ohne ausgehendes Netz laufen zu lassen.
  (umgesetzt in 3.16.61)
  Geändert (Nutzer, 2026-11-23): Freigeben muss er nur, was wirklich ein Risiko sein kann – ein neuer oder weiterer Weg nach
  außen, eine gelockerte Abschirmung, Code, der ungelesen ankommt oder von selbst startet, eine Änderung der Prüfung selbst.
  Jeder solche Fund mit einer Erklärung in klaren Worten (was er bewirken kann, worauf achten) und aufklappbar den betroffenen
  Zeilen (entfernt/neu). Alles andere (strengere Regeln, gewöhnliche Änderungen) braucht keine Freigabe und steht höchstens
  zusammengefasst darunter. (umgesetzt in 3.17.5)
  Geändert (Nutzer, 2026-11-27): Das „!“ (bzw. der Punkt) bei Einstellungen steht auch am Reiter, auf den es sich bezieht – Updates,
  bei Neuem für den Assistenten KI-Assistent –, sonst ist unklar, worauf es sich bezieht; ein Klick auf die Markierung in der
  Seitenleiste führt direkt dorthin, ein Klick auf „Einstellungen“ selbst bleibt beim gewohnten Ziel. (umgesetzt in 3.17.106)
  Geändert (Nutzer, 2026-11-27): Freigabe nur bei Stellen, über die Schadsoftware hineinkommen oder etwas nach außen gehen kann –
  nicht für unkritische Änderungen. Befund über die letzten 50 Versionen: 7 fragten, 3 davon nur, weil sich eine Rechnung (Cashflow,
  Planung, Kategorisieren) änderte, die neben dem Texterkenner der Belege in derselben Tabelle von Funktionen des Assistenten steht.
  Umgesetzt: was in einen Aufruf nach außen fließt, wird genau verfolgt (siehe `docs/rules/security.md`, Updates); alle echten Funde
  (Wege nach außen, Helfer, Abschirmung, die Prüfung selbst, Tailscale) bleiben. (umgesetzt in 3.17.108)
- **Assistent aktuell halten:** Kontor fragt von selbst – täglich, einstellbar unter KI-Assistent (täglich, wöchentlich, nie),
  nur solange der Assistent eingeschaltet ist – GitHub nach einem neueren llama.cpp und Hugging Face nach neueren Dateien der
  geladenen Modelle (auch des Diktiermodells); gesendet wird dabei nichts vom Nutzer, geladen nichts. Gibt es etwas für das Modell
  oder das Diktiermodell in Gebrauch, zeigt das Menü bei Einstellungen einen Punkt; für llama.cpp erst, wenn die installierte
  Version zwei Wochen alt ist (es erscheint fast täglich neu). „Alles aktualisieren“ lädt nach einem Klick alles Gefundene
  nacheinander, jedes geprüft wie einzeln. Installiert wird nie von selbst.
  (umgesetzt in 3.16.70)
  Geändert (Nutzer, 2026-11-22): eine gemeinsame Einstellung für llama.cpp, Modell und Diktiermodell statt der Zwei-Wochen-Regel
  für llama.cpp – täglich, wöchentlich, monatlich oder nie, ab Werk monatlich (llama.cpp erscheint fast täglich neu: so kommt der
  Punkt etwa einmal im Monat); der Punkt gilt für llama.cpp und die Modelle in Gebrauch. Letzte Suche und Fund bleiben über
  Neustarts erhalten. (umgesetzt in 3.16.80)
  Geändert (Nutzer, 2026-11-23): llama.cpp ist nur wenige MB groß – Programm und Modelle werden automatisch aktualisiert, gesucht
  wird ab Werk täglich. Ausgestaltet: „Automatisch laden“ (abschaltbar) nur, wenn der Assistent ruht, nur in der strengen
  Abschirmung; von llama.cpp nur eine Fassung, die seit zwei Tagen draußen ist, nie eine ältere; startet eine neue Fassung das
  Modell nicht, nimmt Kontor von selbst die vorige. Kontor selbst bleibt Installation per Klick, ein anderes Modell wählt Kontor
  nie von selbst. (umgesetzt in 3.17.35)
- **Hilfe laufend:** Texte der Hilfe (de/en) und des README werden mit jeder Änderung gepflegt, die sie betrifft – auch in
  kleinen Versionen. Nur die Hilfe-Bilder entstehen weiter erst beim großen Versionssprung. (umgesetzt in 3.16.80)
  Geändert 2026-11-24 (Credits sparen, ohne Fehler zu riskieren): in kleinen Versionen nur die deutsche Hilfe, nur der betroffene
  Abschnitt und nur, wenn sich Bedienung oder Verhalten wesentlich ändert (der Assistent sucht darin); englische Hilfe, README,
  alle Bilder und `HIGHLIGHTS.md` beim großen Versionssprung – dort jeder seit dem letzten Sprung geänderte Abschnitt (Skill `major`).
  Die englische Hilfe ganz zu streichen, nur wenn sie nachweislich viel kostet (heute: wenig). (umgesetzt in 3.17.42)
- **Planung nachvollziehbar und frei wählbar** (2026-11-23): Jede Planzahl zeigt, wie sie entsteht (Regel, Grundlage, Steigerung,
  eigener Wert); gerechnete Kennzahlen (Sparquote, Reichweite, Zinslast) werden gezeigt. Planregeln auf jeder Ebene: Standard des
  Bereichs, Position (Überkategorie), Kategorie (Unterkategorie) – die tiefste Ebene mit eigener Regel gilt, sonst die darüber.
  Methoden: Vorjahr Monat für Monat; Ø der letzten 12 oder 6 abgeschlossenen Monate; fester Betrag; Jahresbetrag; Budget aus
  MoneyMoney; keine. Steigerung je Regel: Standard (Inflation bzw. Einnahmen-Steigerung des Bereichs), keine oder eigene % p.a.;
  typische Planungsmodelle für den ganzen Bereich mit einem Klick wählbar. Jede Zelle einzeln überschreibbar – die Regel gilt für
  die übrigen weiter. Ändert sich eine Regel, unter der eigene Werte oder Regeln weiter unten stehen, fragt Kontor nach und listet
  sie (Zeile, Monat, eigener Wert, neuer Wert): behalten oder ersetzen. (umgesetzt in 3.17.6)
- **Zugang vom iPhone** (2026-11-23): Vom iPhone soll alles gehen wie am Mac; nur sehr Kritisches lässt sich in den
  Einstellungen untersagen. Einzelne Geräte lassen sich am Mac entfernen – danach haben sie keinen Zugriff mehr. Verändernde
  Aktionen müssen am iPhone besonders sicher sein. Der Weg zum Mac (Tailscale oder anders) wird beim Überarbeiten neu bewertet.
  (umgesetzt in 3.17.10)
- **Belege nur in Kontor** (2026-11-22): Der Pfad eines Belegs wird nie in einen Umsatz in MoneyMoney geschrieben (auch nicht in
  den Kommentar); Belege werden nur in Kontor verknüpft und gepflegt. Die Einstellung „Verweis in MoneyMoney“ entfällt.
  (umgesetzt in 3.16.89)
- **KI-Plattform** (Nutzer, 2026-11-23): Kontor bleibt der Kern (Daten, Regeln, Freigaben); Modell und Rechner sind
  austauschbar. Der Assistent läuft weiter auf dem MacBook; vorbereitet wird, dass ein stärkerer eigener Rechner später nur eine
  andere Auswahl ist. Sicher geht vor lokal: lokal ist der Weg, nicht das Ziel. Ein Kauf (Mac Studio o. Ä.) erst, wenn er einen
  entscheidenden Vorteil bringt.
  (vorbereitet in 3.17.9–3.17.33: Modellauswahl mit größeren Modellen; der Aufruf des Modells liegt an einer Stelle,
  `LocalAI._connect` – heute fest der Kindprozess auf diesem Mac, keine Adresse, keine Einstellung; was ein zweiter eigener
  Rechner vorher braucht, steht unter „Offen“)
- **Claude als Recherche-Stufe** (Nutzer, 2026-11-23): Der Assistent darf Claude über Anthropics Schnittstelle fragen – mit dem
  eigenen API-Schlüssel des Nutzers (API-Guthaben seines Claude-Abos), nie über ein Abo-Login –, als stärkere Internetsuche neben
  Tavily: Kontor sendet, vorher steht der volle Wortlaut auf der Karte (immer mit Klick, auch in einer erlaubten Unterhaltung),
  gefiltert gegen eigene Daten; die Antwort gilt als Text aus dem Internet. (umgesetzt in 3.17.15)
  Selbst entschieden (zurückzunehmen auf Wunsch): Neben den eingebauten Modellen (jetzt Opus 5.6, Sonnet 5.6, Fable 5.2) kann der
  Nutzer die Kennung eines anderen eintragen („Anderes…“) – Anthropic schaltet ältere Modelle ab, und die Stufe soll auch ohne
  Kontor-Update nutzbar bleiben; ein früher gewähltes Modell bleibt gewählt. (umgesetzt in 3.18.405)
- **Modelle verständlich** (Nutzer, 2026-11-23): Die Modellauswahl erklärt jedes Modell in einfachen Worten (schnell oder
  gründlich, wofür gut, Speicherbedarf, ob es auf diesem Mac läuft) und führt auch größere Modelle für stärkere Rechner.
  (umgesetzt in 3.17.9 – die verständliche Auswahl – und 3.17.29 – größere Modelle, auch in mehreren Dateien)
- **Abschirmung** (Nutzer, 2026-11-23): heißt wirklich kein Netz – auch nicht innerhalb des Macs – und möglichst keine
  Verbindung zu anderen Programmen; in der Oberfläche und Hilfe erklärt.
  (umgesetzt in 3.17.33: kein Netz, auch nicht innerhalb des Macs – das Modell lauscht auf einer Datei statt auf 127.0.0.1;
  im Tooltip und in der Hilfe erklärt. Noch offen: Dienste von macOS nur nach Liste – siehe „2. KI-Assistent“)
- **Aktuelles Python** (Nutzer, 2026-11-23): Kontor läuft auf einer aktuellen, festen Python-Version in seinem eigenen Ordner statt
  auf Apples Python 3.9 (seit 31.10.2025 ohne Sicherheitsupdates); geladen nur nach Klick, geprüft, mit Rückweg; Installation und
  Umstellung ohne Handgriffe des Nutzers, wo es irgend geht. (umgesetzt in 3.17.12: Einstellungen → Updates → Python und bei der Installation;
  der Dienst läuft im eigenen Python 3.15, gestartet wird er weiter vom Python des Macs, das nur noch den Starter ausführt –
  startet das eigene nicht, läuft Kontor im selben Start mit dem des Macs weiter. Mindestversion und was am Mac zu prüfen ist: siehe Offen.)
  Nutzer, 23.11.: kein Rückweg nötig – immer das aktuellste Python. (Der Knopf zurück zum Python des Macs entfällt; geladen wird das
  neueste stabile Python, mit dem Kontors Tests grün sind – heute 3.15.3; neuere bietet ein Update von Kontor an, geladen nach Klick.
  Bleibt: vor dem Umschalten geprüft und probegestartet, sonst wird nicht umgeschaltet; Python 3.9 als Startpython und in CI vorerst.)
  Nutzer, 23.11. abends: keine Rücksicht mehr auf Python 3.9 – einfach halten, Kontor läuft im eigenen, aktuellen Python, das
  aktuell bleibt. Apples Python (kommt mit den Kommandozeilen-Werkzeugen, die die Installation für git und Swift ohnehin braucht)
  startet nur noch den Starter; nur `kontor.py` bis `pyboot.ready()` und `pyboot.py` bleiben 3.9-tauglich, getestet wird 3.9 nur
  noch dafür (`tests/test_python.py`), alles andere nur im aktuellen Python. Eine Reserve im Python des Macs gibt es damit nicht mehr
  verlässlich. (umgesetzt in 3.17.37)
- **Ganzes Bild an den Assistenten** (Nutzer, 2026-11-23): Ein Bild im Chat – hochgeladen oder aus der Zwischenablage, kein
  Unterschied – geht als ganzes Bild an das Modell, nicht nur sein erkannter Text (wie bei Claude oder ChatGPT). Einfach halten:
  der Bildteil des Modells wird mit dem Modell geladen, kein eigener Schalter. Zahlen bleiben belegt aus der Texterkennung
  (Entschieden: Zahlen nie aus einem Modell); das Bild hilft für das, was Text nicht hergibt (Aufbau, Grafik, Stempel, Fotos).
  Umsetzung und Prüfungen: siehe Offen „Bilder für das Modell“. (umgesetzt in 3.17.40)
  Geändert (Nutzer, 2026-11-24): der Satz „Zahlen bleiben belegt aus der Texterkennung“ gilt nicht mehr – siehe „Bilder und PDFs wie Text“.
- **Bilder und PDFs wie Text** (Nutzer, 2026-11-24): Ein Bild oder eine PDF ist für das Modell dasselbe wie getippter Text – es
  darf alles daraus lesen, auch Zahlen, Daten und Namen. Grund: auch eine Eingabe kann einen Tippfehler haben; verboten wird nichts,
  geprüft wird dort, wo eine Zahl weiterverarbeitet wird: jede Änderung steht vorher mit ihrer Zahl auf der Karte und wartet auf
  den Klick; eine Zahl auf der Karte, die nicht im erkannten Text der Bilder und PDFs der Unterhaltung steht, ist dort als „bitte
  prüfen“ markiert. PDFs wie bei Claude und ChatGPT möglichst genau: Text und Seitenbilder zusammen; viele Seiten in mehreren
  Schritten (Seite für Seite, Stand im Gedanken-Teil sichtbar). Abgelehnt: „Zahlen nie vom Bild“ als Anweisung an das Modell
  (3.17.40) – ein Chat hatte „Zahlen nie aus einem Modell“ (unten, gemeint: die Form einer Tabelle aus einem Dokumentmodell) zu
  weit auf das Lesen von Bildern übertragen.
- **Fremdes sichtbar benannt** (Nutzer, 2026-11-23): Alles Fremde, das Kontor nutzt – das neue Python, llama.cpp, die Modelle und
  künftige Bibliotheken –, steht für den Nutzer mit Name, Version, Lizenz, Herkunft und „abgeschirmt ja/nein“ in einer Liste unter
  Einstellungen (Updates → „Verwendete Programme“) und kurz in der Hilfe; so angelegt, dass eine künftige Bibliothek nur einen
  Eintrag braucht. (umgesetzt in 3.17.13: `components.py`)
  Nutzer, 30.11.: Python steht nur noch dort, als erste Zeile mit seinen Knöpfen (laden, aktualisieren, erneut versuchen, entfernen) –
  kein eigener Kasten „Python“ mehr darüber, nichts doppelt. (umgesetzt in 3.17.165)
- **Fertige Bibliotheken statt Eigenbau** (Nutzer, 2026-11-23): Wo bewährte offene Bibliotheken oder Modelle eine Aufgabe besser
  lösen – vor allem PDF- und Excel-Lesen, auch KI-Dokumentmodelle für schwierige PDFs –, nutzt Kontor sie: nur in abgeschirmten
  Hilfsprozessen, mit fester Version und Prüfsumme, geladen nach Klick, für den Nutzer mit Name, Version, Lizenz und Herkunft
  benannt. Zahlen kommen dabei nie aus einem Modell, sondern aus der Datei (Textebene oder Texterkennung): ein Modell darf nur
  die Form einer Tabelle liefern. Der Kern (Dienst, Zugang, Schlüssel, Freigaben, Update-Prüfung) bleibt Standardbibliothek.
- **Gedächtnis übertragbar** (Nutzer, 2026-11-23): Notizen lassen sich am Mac in einem offenen Format exportieren und wieder
  einlesen, damit ein anderes System sie übernehmen kann. (umgesetzt in 3.17.11)
  Ergänzt (Nutzer, 2026-11-23): „Import zurücknehmen“ in einem Schritt unter Gedächtnis (nur am Mac) – nimmt genau die Notizen dieses
  Imports zurück, die seitdem nicht geändert wurden, und nennt den Rest; im Änderungsprotokoll mit Anzahl. (umgesetzt in 3.17.19)
- **Tailscale prüfen** (Nutzer, 2026-11-23): Kontor prüft (nur lesend), ob Tailnet Lock aktiv ist und Kontor nicht über Funnel/serve
  aus dem Internet erreichbar ist, und erklärt sonst, wie man es behebt. (umgesetzt in 3.17.10)
- **Antworten vor Tempo** (Nutzer, 2026-11-23): Saubere, richtige Antworten sind wichtiger als Geschwindigkeit. Die Einbindung
  der Modelle (Startparameter, Denken, Systemtext, Werkzeuge, Gedächtnis, Verlauf, Recherche) wird geprüft und so eingestellt,
  dass sie ihr Potenzial ausschöpfen; empfohlen wird nur, was dem Nutzer wirklich etwas bringt.
  (teilweise umgesetzt in 3.17.9: empfohlen wird nur das gründlichste Modell, das gut läuft)
  (geprüft und eingestellt in 3.17.17 – Werte je Modellfamilie, Denken je Schritt, Gedanken bleiben zwischen den Abfragen,
  längere Ergebnisse; Start weiter ohne fremdes Chat-Template und mit dem Zwischenspeicher in voller Genauigkeit; offen: Bildeingabe, siehe Offen)
- **Gedanken des Assistenten: knapp, auf Englisch** (Nutzer, 2026-11-28): Der Gedankenbereich ist kein Muss; Nachdenken nur, soweit
  es nicht erheblich Zeit kostet oder die Ergebnisse verschlechtert – auf Deutsch nur, wenn das nichts kostet; es zählt das Ergebnis.
  Befund: Gedanken sind keine Anzeige, sondern die Rechenarbeit selbst – jedes Token Nachdenken kostet so viel Zeit wie eines der
  Antwort (beim empfohlenen 27B-Modell auf einem MacBook grob 40–80 ms), Verbergen spart nichts. Deutsch kostet: rund ein Viertel
  bis ein Drittel mehr Token für denselben Inhalt und messbar weniger richtige Antworten (Qi u. a., EMNLP 2025: Denken in der
  Sprache des Nutzers senkt die Genauigkeit, die Modelle fallen ohnehin oft ins Englische zurück). Daher: Das Modell denkt auf
  Englisch, die Antwort bleibt in Kontors Sprache; „Denke auf Deutsch“ (3.16.36) abgelöst. Im Systemtext: Gedanken knapp – keine
  gelesenen Tabellen, Texte oder Listen hineinkopieren, nichts doppelt denken. Grenze je Schritt bei „Ausgewogen“ bleibt 4.000
  Token (nicht gesenkt: eine Grenze schneidet mitten im Gedanken ab, trifft gerade die schweren Fragen und widerspräche „Antworten
  vor Tempo“; wer es schneller will, wählt „Schnell“ – je Gerät gemerkt). (umgesetzt am 2026-11-28, im Changelog „KI-Assistent: denkt auf Englisch und knapp“)
  Danach (Nutzer, 2026-11-28): Eine Grenze, die blind mittendrin abschneidet, ist bei „Ausgewogen“ falsch – bei einer zweiteiligen
  Frage wäre die eine Hälfte durchdacht, die andere nicht. Drei Stufen bleiben: „Schnell“ ohne Nachdenken, „Gründlich“ ohne
  Grenze, „Ausgewogen“ ein gleichmäßiger Mittelweg, den das Modell vorher kennt. Umsetzung: Kennt die Vorlage des Modells eigene
  Denkstufen (Qwen3.8; sonst, was llama.cpp meldet), nimmt „Ausgewogen“ die mittlere – ohne Grenze daneben (darauf ist das Modell
  trainiert: es plant den kürzeren Gedanken selbst). Kennt es keine (Qwen3.5/3.6, Gemma 4), bleibt die Grenze von 4.000 Token je
  Schritt, steht aber vorher in der Frage (etwa 2.500 Wörter – knapp darunter), damit es sein Nachdenken darauf einteilt; die
  Grenze fängt nur noch ab, was es trotzdem überzieht. Bleibt bei allen Stufen: die Grenze, wo der Kontext nicht mehr reicht
  (sonst würde die Antwort abgeschnitten). (umgesetzt am 2026-11-28, im Changelog „KI-Assistent: Ausgewogen ohne Abschneiden“)
- **Assistent: „Schnell“ und „Kurz erklären“ wirklich schneller, Fortschritt sichtbar** (Nutzer, 2026-12-14): Auch bei „Schnell“
  stand minutenlang „Denkt nach …“ (Beispiel: 3 Min. 28 s, 0 Token nachgedacht, 1 Abfrage, 7 Token/s), ohne zu zeigen, wie weit er
  ist. Befund: Das Nachdenken war es nicht – vor jedem ersten Wort liest das Modell alles ein, was es bekommt (Systemtext,
  Werkzeuge, Unterhaltung, Nachgelesenes; bei 64k Kontext rund 12.000 Token), beim 27B-Modell auf einem MacBook grob 100 Token/s;
  dazu schreibt es nur 7 Token/s. „Kurz erklären“ bekam denselben Umfang, aber mit anderen Werkzeugen – llama.cpp konnte nichts
  wiederverwenden. Daher: Kontor fragt den Fortschritt beim Einlesen ab und zeigt „Liest ein … 42 %“ (im Chat und im Kasten);
  „Kurz erklären“ bekommt einen eigenen kurzen Systemtext und nur die drei Werkzeuge, die sagen, was eine Stelle ist (rund ein
  Viertel des Umfangs). Der größte Hebel bleibt das Modell: Qwen3.6 35B-A3B liest und schreibt um ein Vielfaches schneller –
  wählt der Nutzer selbst (Kontor wechselt nie von selbst). (umgesetzt in 3.18.114)
- **Assistent: „Denkt nach …“ erst, wenn das Modell läuft** (Nutzer, 2026-12-16): Lief das Modell noch nicht, stand nach dem
  Senden sofort „Denkt nach …“ (bei „Kurz erklären“ ebenso, oder „Liest ein …“). Für ihn heißt das: das Modell läuft und arbeitet.
  Davor steht „Modell wird gestartet …“ – im Chat und im Kasten von „Kurz erklären“, auch wenn das Modell mitten in einer Antwort
  neu startet oder sein Prozess von selbst endete.
  (umgesetzt in 3.18.174)
- **Assistent: sehen, dass er arbeitet, auch bei geschlossenem Fenster** (Nutzer, 2026-12-17): Ob der Assistent arbeitet, auf eine
  Rückmeldung wartet oder eine Antwort geliefert hat, war nur mit offenem Seitenfenster oder auf seiner Seite zu sehen. Gewünscht
  wie bei Claude: pulsierende Punkte, solange er arbeitet, ein fester Punkt, wenn eine Antwort da ist, ein eigenes Zeichen, wenn er
  eine Rückmeldung braucht – in der Seitenleiste neben „KI-Assistent“. Umsetzung: dort und zusätzlich am ✦ oben (am iPhone und bei
  schmalem Fenster ist die Seitenleiste zu); „!“ für eine Karte, die auf die Freigabe wartet (wie „!“ an Einstellungen für ein
  Update, das die Freigabe braucht); der Punkt bleibt, bis die Unterhaltung der Antwort zu sehen war – ein Klick auf „KI-Assistent“
  oder ✦ öffnet sie; keiner für eine selbst gestoppte Antwort oder für „Kurz erklären“ (steht am Mauszeiger). Jedes Gerät merkt
  sich, was es gesehen hat (nur Nummern). Nicht gewählt: eine Zahl am App-Symbol (Dock) – die steht für wartende Auto-Buchungen.
  (umgesetzt in 3.18.203)
- **Assistent: am ✦ Pulsieren statt drei Punkte** (Nutzer, 2026-12-18): Die drei Punkte passen in die Seitenleiste, am ✦ oben
  rechts sehen sie komisch aus. Dort stattdessen ein ganz sanftes Pulsieren des Zeichens, solange er arbeitet – und nur, solange
  sein Seitenfenster zu ist (offen ist die Antwort zu sehen). Neben „KI-Assistent“ bleiben die drei Punkte; „!“ und der Punkt für
  eine neue Antwort bleiben an beiden Stellen. Bei „Bewegung reduzieren“ pulsiert nichts, das ✦ steht dann nur in der Akzentfarbe.
  (umgesetzt in 3.18.248)
- **Assistent: Mitteilung, wenn eine Antwort fertig ist** (Nutzer, 2026-12-17): Auf die Frage, ob Kontor zusätzlich zum Zeichen
  eine Mac-Mitteilung schicken soll, wenn eine Antwort fertig ist und Kontor nicht vorne ist: „Mitteilung einbauen“. Umsetzung:
  nur am Mac (Kontors Mac-App über macOS, im Browser dessen Web-Mitteilungen), nur wenn Kontor nicht vorne ist (anderes Programm,
  Fenster im Dock oder geschlossen); für eine fertige Antwort, eine abgebrochene und eine Karte, die auf die Freigabe wartet – nicht
  für eine selbst gestoppte; je Antwort und Zustand einmal, nur auf dem Gerät, das sie laufen sah. Nur Kontors feste Texte („Die
  Antwort ist da.“), nie Frage, Antwort oder Name der Unterhaltung: Mitteilungen stehen auch auf dem Sperrbildschirm. Ein Klick
  öffnet die Unterhaltung. Die Erlaubnis fragt macOS einmal bei der ersten Frage an den Assistenten; kein eigener Schalter in Kontor
  (ein- und ausschalten unter Systemeinstellungen → Mitteilungen). Kein iPhone (dort bräuchte es Web-Push über einen fremden Dienst).
  Die Mac-App wird dafür neu gebaut: macOS fragt danach einmal neu nach dem Mikrofon. Grenze: hat sich Kontor inzwischen gesperrt
  (eingestellte Zeit ohne Bedienung), kommt keine – gesperrt weiß die Seite nichts von der Antwort; eine Abfrage ohne Anmeldung
  widerspräche „Daten erst nach Anmeldung“. (umgesetzt in 3.18.212)
- **Assistent: wann eine Nachricht gesendet und wann sie gestoppt wurde** (Nutzer, 2026-12-14): Immer zu sehen, wann eine Frage
  gesendet wurde und wann ihre Antwort lief oder gestoppt wurde – mindestens über einen Rechtsklick auf die Nachricht. Umsetzung:
  Unter jeder Antwort ihre Zeit von der Frage bis zum Ende („heute 21:04–21:31“); eine gestoppte nennt dazu, nach wie langer Zeit
  und warum (von dir, Kontor beendet oder neu gestartet, Modell gestoppt, Einstellungen geändert, Unterhaltung gelöscht, Assistent
  zurückgesetzt); die Frage zeigt ihre Sendezeit beim Darüberfahren; Rechtsklick auf Frage oder Antwort nennt die Zeiten und
  kopiert den Text. Grund: Ein „Gestoppt“ ohne Klick war nicht zu erklären, und wie lange eine Antwort lief, war nicht zu sehen.
  (umgesetzt in 3.18.132)
- **Assistent: eine laufende Antwort geht nie verloren** (Nutzer, 2026-12-14): Öffnet er den Assistenten, steht die laufende
  Antwort da, mit ihrem bisherigen Stand; kommt er in einen neuen Chat, steht sie unter Verläufe oben („arbeitet“), auch bevor sie
  gespeichert ist. Ein neuer Chat, ein anderer Verlauf, Schließen, Sperren, Zuklappen des Macs oder Neuladen beenden sie nicht –
  nur ■ in ihr oder das Löschen ihrer Unterhaltung. Grund: Nach dem Sperren war das Fenster leer, die Unterhaltung erst nach ihrem Ende wieder unter Verläufe, und eine
  neue Frage beendete die „verwaiste“ Antwort ohne Klick („Gestoppt“). Folge: Eine neue Frage geht erst, wenn die laufende fertig ist
  (die Meldung nennt sie) – Kontor rechnet ohnehin nur eine Antwort zugleich. (umgesetzt in 3.18.131)
- **KI-Assistent: kein Spinner im Chat, Kurztitel unter Verläufe** (Nutzer, 2026-12-17): (1) Im Chat selbst kein Spinner – die
  laufende Zeit und die Token zeigen, dass er arbeitet; nur unter Verläufe dreht einer bei der Unterhaltung, an der er gerade
  arbeitet. Grund: im Chat hing er sichtbar, die Uhr sagt dasselbe. (2) Eine Unterhaltung heißt nach ihrer ersten Frage; passt die
  nicht in die Zeile, fasst das Modell sie nach der Antwort in wenigen Worten zusammen (wie bei Claude und ChatGPT) – nur bei
  „Ausgewogen“ und „Gründlich“, nie bei „Schnell“ und „Zügig“. Grund: dort soll die Zusammenfassung keine Zeit kosten.
  (umgesetzt in 3.18.200)
- **KI-Assistent: Umfang je Verlauf** (Nutzer, 2026-12-17): Unter Verläufe steht bei jeder Unterhaltung außer Zeit und Anzahl der
  Fragen ihr Umfang – die Token, die das Modell in ihr geschrieben hat (Gedanken und Antworten, auch die einer gestoppten Antwort;
  bei der laufenden mit dem bisher Geschriebenen). Grund: man sieht grob, wie viel gerechnet wurde, also ob eine Unterhaltung eher
  eine gründliche Antwort enthält. Gezählt die geschriebenen, nicht die gelesenen Token – sie messen die Arbeit des Modells; was
  es liest, hängt vor allem an der Länge der Unterhaltung. (umgesetzt in 3.18.202)
- **KI-Assistent: schreiben, während er antwortet** (Nutzer, 2026-12-18): Wie bei Claude kann er weiterschreiben, während eine
  Antwort läuft. Was er schickt, nimmt der Assistent in die laufende Antwort auf, sobald es geht – nach dem nächsten Nachschlagen
  (oder vor dem ersten Schritt, solange das Modell noch nicht begonnen hat); kommt keins mehr, geht es nach dem Ende als nächste
  Frage in derselben Unterhaltung. Umsetzung: Bis dahin steht es blass mit „Wartet“ unter der Antwort und lässt sich mit
  „Bearbeiten“ zurück ins Feld holen; eingeflossene Nachrichten stehen als eigene Blasen mitten in der Antwort. Mit Datei oder
  Bezug (Rechtsklick) wartet es immer auf die nächste Frage – ein Beleg mitten in einem Schritt wäre ohne seinen Zusammenhang;
  Reihenfolge bleibt. Wird die Antwort gestoppt, geht das Wartende zurück ins Feld, nichts wird ohne ihn geschickt. Höchstens
  10 warten; was einfließt, höchstens so lang wie eine Frage. Gemerkt wird davon nur, was das Gerät darf, von dem es kommt (das
  Geringste gilt für die ganze Antwort). Grund: Nachfragen und Korrekturen sollen nicht warten müssen, bis eine lange Antwort fertig ist.
  (umgesetzt in 3.18.254)
- **Assistent: versteht Kontor selbst** (Nutzer, 2026-12-15): Der Assistent weiß über Kontor mindestens so viel wie ein Mensch –
  wie es funktioniert, wo was gebucht wird, was Kontors Buchungstexte bedeuten, wann was eingeführt wurde –, ohne dass der Nutzer
  Claude fragen muss. Dafür liest er außer der Hilfe und den Seitenbeschreibungen auch Kontors Programm und Dokumente (Code,
  Änderungsliste, Fahrplan, Regeln) – nur lesend, ändern kann er daran nichts. Grund: Er rechnete Auto-Buchungen minutenlang nach
  und deutete den Text einer Wertanpassung falsch (Zielwert statt Betrag), obwohl Hilfe und Code es erklären. Umsetzung: Werkzeug
  `read_kontor_files` (Wörter finden, Datei ab einer Zeile lesen, Dateiliste; nur Kontors Programmordner, nie Daten; ab 32k Kontext –
  bei 16k bliebe dem Schritt, der antwortet, kein Raum zum Denken), die feste Regel „nachschlagen statt nachrechnen“ im Systemtext, eine Zeile zu Wertanpassungen in Kontors Selbstbeschreibung. (umgesetzt in 3.18.141)
  Präzisiert (Nutzer, 2026-12-15): Kein Flicken für den Einzelfall – alles, was der Assistent über Kontors Zahlen, Texte und
  Rechenwege wissen muss, an einer zentralen Stelle, sauber gegliedert und immer aktuell, damit er schnell nachschlägt. Das ist
  `docs/ui` (je Seite und Stelle, nach Wörtern und Bedeutung über `search_help` gefunden); die Zeile zu Wertanpassungen in
  Kontors Selbstbeschreibung wieder entfernt (stand dort schon, kostete bei jeder Frage Platz). Neu gehalten: jeder Buchungstext
  und jede Art Marke, die Kontor nach MoneyMoney schreibt, muss dort beschrieben sein (Test). (umgesetzt in 3.18.150)
  Präzisiert (Nutzer, 2026-12-15): Alles dokumentiert, und der Assistent bekommt den relevanten Teil von selbst mit – wenig
  Token, nur was er braucht –, damit er weder im Code nachsehen noch nachrechnen muss (beides bleibt möglich, wenn es nötig
  wird); auch bei „Kurz erklären“. Umsetzung: Rechtsklick und „Kurz erklären“ bringen die Stelle samt Umgebung schon mit, Zahlen
  aus Werkzeugen ihre Bedeutung; neu: nennt eine getippte Frage eine Stelle der offenen Seite beim Namen, geht deren Beschreibung
  mit (höchstens zwei, kurz). Nicht für Stellen anderer Seiten: Viele Namen sind Alltagswörter („Notizen“, „Zeitraum“,
  „Auslastung“) – dort fände ein Wortvergleich Rauschen, das bei jeder Frage Platz kostet; das findet die Suche in einem Schritt.
  (umgesetzt in 3.18.151)
- **Assistent: was die drei Denkstufen heißen** (Nutzer, 2026-12-14): Keine Stufe macht das Modell schlechter, als es sein muss –
  sie unterscheiden sich im Aufwand. „Schnell“ antwortet schnell. „Gründlich“ darf auch sehr lange dauern; dort zählt, möglichst
  fehlerfrei zu sein: maximale Intelligenz, maximaler Kontext, Erinnerung, viel Bezug. „Ausgewogen“ ist das Mittelding: denkt kurz
  nach, nimmt etwas mehr Kontext und Erinnerung als „Schnell“, Zielkorridor etwa 10 Sekunden bis 10 Minuten Nachdenken – nicht
  stundenlang. „Kurz erklären“ (Rechtsklick) ist „Schnell“, nur kürzer. Grund: Mit einem großen lokalen Modell (27B: 7 Token/s)
  kosten Einlesen und Nachdenken Minuten; der Nutzer wählt je Frage, ob Tempo oder Gründlichkeit zählt. Der Denktext ist die
  Arbeit des Modells selbst (jedes Token kostet so viel Zeit wie eines der Antwort): Ausblenden spart nichts, nur weniger Denken –
  das regelt die Stufe. Heute unterscheiden die Stufen nur das Denken (Ausgewogen mit Qwen3.8: dessen mittlere Stufe ohne Grenze,
  über mehrere Schritte auch länger als 10 Minuten); Umsetzung: unter „Offen“.
  Präzisiert (Nutzer, 2026-12-15): „Schnell“ im Chat innerhalb weniger Sekunden, mit Nachschauen höchstens wenige Minuten.
  „Gründlich“ reizt das Modell ganz aus – keine Grenze, weder beim Kontext noch bei der Denkstufe. Nie mitten im Text oder
  Gedanken abschneiden. Eine harte Grenze von 10 Minuten für „Ausgewogen“ abgelehnt: manchmal zu kurz, manchmal zu lang. Eine
  vierte Stufe nur, wenn sie sich deutlich unterscheidet. Ein zweites, schnelles Modell für „Schnell“ und „Kurz erklären“ prüfen
  (dann auch parallel: Chat und Kurzerklärung gleichzeitig) – wählbar in den Einstellungen des Assistenten, ohne sie aufzublähen.
  Weiter präzisiert (Nutzer, 2026-12-15): Alle Optimierungen ohne erheblichen Nachteil umsetzen. Das Grundpaket (Systemtext,
  Regeln, Werkzeuge) ist standardmäßig vorgeladen, sobald Kontor am Mac läuft und der Assistent an ist. (umgesetzt in 3.18.145:
  das Modell startet, sobald Kontor oder der Assistent am Mac geöffnet wird, und liest das Grundpaket gleich ein; es endet weiter
  nach der eingestellten Leerlaufzeit) Im Chat immer ein Modell
  (in allen Stufen dasselbe – so bleibt Gelesenes über die Stufen hinweg geladen); nur für „Kurz erklären“ optional ein zweites,
  wählbar aus den geladenen Modellen, ohne die Einstellungen aufzublähen, damit es parallel zum Chat läuft. Präzisiert (Nutzer,
  2026-12-15): Standard ist das Modell des Chats (oft das einzige geladene); in den Einstellungen nur Modell und Denkaufwand,
  wählbar nur unter geladenen Modellen. (umgesetzt in 3.18.152: Einstellungen → KI-Assistent, Zeile „Kurz erklären“ unter
  den Modellen – „Wie im Chat“ oder ein zweites geladenes, das mit dem des Chats in den Speicher passt, als eigener Prozess daneben
  ohne Bildteil mit kleinstem Kontext, gestartet und beendet mit ihm; Denkaufwand ab Werk „Schnell“) Geändert (Nutzer,
  2026-12-15): Den Denkaufwand für „Kurz erklären“ nicht wählbar machen – immer die schnellste Stufe; in den Einstellungen nur das
  Modell. Im Kasten der Kurzerklärung neben „Im Chat weiterfragen“ (dort wechselt typischerweise das Modell) eine Möglichkeit,
  mit höherem Aufwand neu zu beantworten; „Gründlich“ erst im Chat. Die Stufe dafür schlug der Nutzer mit „Ausgewogen“ vor,
  offen für Claudes Einschätzung – gewählt „Zügig“ (niedrigste Denkstufe des Modells, sonst 1.000 Denk-Token je Schritt). Grund:
  „Ausgewogen“ (4.000 je Schritt, bis zu zwei Schritte) braucht auf einem kleinen Modell eine Minute und mehr – zu lang für einen
  Kasten am Mauszeiger; der größte Gewinn des Nachdenkens kommt früh; reicht „Zügig“ nicht, ist der Chat mit dem größeren Modell
  der bessere nächste Schritt. Die Stufe steht an einer Stelle (`QUICK_AGAIN`). (umgesetzt in 3.18.159: „Gründlicher“ im
  Kasten, einmal je Erklärung, erst nach einer Antwort) Wieder geändert (Nutzer, 2026-12-15): Stufen sollen sich wirklich
  unterscheiden und wirklich besser werden – sonst weglassen; auch die Alternative, Schnell oder Zügig für „Kurz erklären“ in den
  Einstellungen wählbar zu machen, nur unter dieser Bedingung. Bewertung: Für zwei Sätze über eine Stelle, deren Bezug und
  Beschreibung mitkommen, bringt kurzes Nachdenken auf einem kleinen Modell kaum bessere Antworten (Nachdenken hilft vor allem
  bei Rechnen und mehrschrittiger Logik), kostet aber ein Vielfaches an Wartezeit (bis 1.000 Denk-Token je Schritt gegenüber
  rund 120 Antwort-Token). Deshalb „Gründlicher“ entfernt und keine Einstellung dafür: „Kurz erklären“ immer „Schnell“, mehr nur
  im Chat. (umgesetzt in 3.18.164) Speicher ist kein
  Problem, Tempo schon – es muss aber auch mit 32 GB Arbeitsspeicher gut funktionieren. Die Denkstufen des Modells (aus, low,
  medium, xhigh) werden weitergegeben: eine vierte Stufe für „low“ (umgesetzt in 3.18.149: „Zügig“). Sichtbar, welches
  Modell gerade antwortet. (umgesetzt in 3.18.147: unter jeder Antwort, neben dem, was neu gelesen wurde) Während er arbeitet,
  zeigt eine Zeile wie bei Claude Zeit · Token · was er gerade tut (statt einer Zahl von Schritten, die niemand deuten kann).
- **Assistent: keine automatische Sperre, solange er offen arbeitet** (Nutzer, 2026-12-15): Eine Frage in „Gründlich“ stellen, den
  Mac verlassen, nach einer Stunde zurückkommen – die Antwort ist fertig. Standardmäßig sperrt Kontor nicht von selbst, solange der
  Assistent am Mac offen ist (Seitenleiste oder eigene Seite) und an einer Antwort arbeitet – es zählt wie Arbeiten in Kontor;
  abschaltbar unter Einstellungen → Zugang (nicht im Chat: eine Einstellung, keine Schaltfläche je Frage); nicht, solange er auf
  einen Klick wartet (dann arbeitet er nicht); zu oder im Hintergrund sperrt Kontor wie sonst, die Antwort läuft trotzdem weiter
  (siehe „eine laufende Antwort geht nie verloren“). Der Mac selbst sperrt sich wie eingestellt – seine Sperre ist der Schutz,
  während der Nutzer weg ist; Kontor hält den Bildschirm nie an (abgelehnt: den Mac am Sperren hindern, solange der Assistent offen
  ist – ein offener Mac ohne Aufsicht ist kein Gewinn an Sicherheit, und der Assistent rechnet hinter der Sperre genauso). Kontor
  hält nur den Ruhezustand auf, solange eine Antwort läuft (macOS' caffeinate -i): im Ruhezustand stünde das Modell still – auf
  vielen MacBooks schläft das System sonst kurz nach dem Ausgehen des Bildschirms ein; zugeklappt schläft der Mac trotzdem. (umgesetzt in 3.18.143)
  Zurückgenommen (Nutzer, 2026-12-15): die Ausnahme von der automatischen Sperre. Grund: Eine laufende Antwort braucht sie nicht –
  sie läuft gesperrt weiter und steht nach der Anmeldung wieder da –, die Ausnahme brachte nur weniger Sicherheit: Kontor stand
  offen, solange der Assistent arbeitete, und wie lange, hing davon ab, wie früh der Mac selbst sperrt. Kontor sperrt wieder nach
  der eingestellten Zeit, auch während er arbeitet; das Wachhalten des Macs (caffeinate) bleibt. (umgesetzt in 3.18.155)
- **Ursachen statt Aufzählung** (Nutzer, 2026-11-23): Auf „Warum ist … gestiegen oder gefallen?“ zählt der Assistent nicht
  Zeilen auf, sondern verfolgt Zusammenhänge – über Bereiche, Konten, Beteiligungen, Immobilien, Darlehen und Umsätze: Treiber
  finden, eine Ebene tiefer gehen, verknüpfte Bereiche und große Umsätze ansehen, daraus schließen, was vermutlich passiert ist.
  Belegtes und Vermutetes getrennt (Zahlen nur belegt, Vermutung gekennzeichnet und begründet). Als allgemeine Arbeitsweise –
  nie ein fest eingebauter Einzelfall. (umgesetzt in 3.17.17: Arbeitsweise im Systemtext, Lese-Werkzeug `get_net_worth_drivers`,
  Fall in der Demo; am Mac prüfen, ob ein echtes Modell die Ursache schließt)
- **Vorrang** (Nutzer, 2026-11-23): Erst muss das Bestehende verlässlich funktionieren – vor allem PDFs (z. B. ein 30-seitiger
  Wertenachweis aus DATEV) und Excel sauber lesen, nie eine Zahl erfinden. „Hinweise von selbst“ später, abschaltbar. (die ersten – Voranmeldung,
  Zinsbindung, Geldstand laut Planung, je mit Schalter – umgesetzt in 3.18.309) Der Nutzer
  lädt keine personenbezogenen Daten hoch; ein Datenschutz-Ausbau ist kein Thema. Später bekommt der Mitgesellschafter einen
  eigenen Kontor (Privates und Gedächtnis getrennt, gemeinsame Bereiche teilbar) – ersetzt beim Punkt „gemeinsame KI“ unter Offen
  das gemeinsame Gedächtnis. (PDF-Tabellen: gemessen und stille Fehler behoben in 3.17.27, siehe CHANGELOG)
- **Zugang vom iPhone – Umsetzung** (Nutzer, 2026-11-23: der Vorschlag gilt so):
  Weg zum Mac: bei Tailscale bleiben (WireGuard, Ende-zu-Ende verschlüsselt, kein offener Port zu Hause; Relais sehen nur
  Verschlüsseltes), dazu Tailnet Lock (Tailscale selbst kann dann keine Geräte hinzufügen). Geprüft und verworfen: Headscale (eigener
  Server nötig, gleiche App), WireGuard direkt (Portfreigabe am Router, scheitert oft an CGNAT), Cloudflare Tunnel (Cloudflare sähe
  die Daten im Klartext – widerspricht „nichts nach außen“), eigenes Relais (viel Aufwand, kein Gewinn gegenüber WireGuard).
  Hinweis: Tailscales kostenloser Personal-Plan gilt nur für nicht-kommerzielle Nutzung.
  Sicherheit in Kontor selbst: HTTPS über das ts.net-Zertifikat (kann Kontor schon), je Gerät ein Passkey mit Face ID statt des
  Passworts – einmal am Mac per QR-Code hinzugefügt; Liste der Geräte unter Einstellungen → Zugang, „Entfernen“ sperrt sofort;
  verändernde Aktionen vom iPhone bestätigt Face ID. Rechte wie am Mac; nur am Mac bleiben Zugang, Updates, Einrichtung des
  Assistenten, Sicherung laden/Zurücksetzen, Passwort. Mac schläft: die Offline-Kopie am iPhone zum Lesen; Änderungen erst, wenn
  der Mac erreichbar ist (MoneyMoney läuft dort). Eine eigene iPhone-App mit iCloud-Abgleich wäre die Alternative – großer Aufwand.
  (umgesetzt in 3.17.10)
- **Zugang vom iPhone: Ändern nur je Gerät** (Nutzer, 2026-12-13 – „Grundsätzlich ist es immer verboten, Änderungen zu machen,
  und erst wenn ich ein Gerät hinzufüge und die Ändern-Checkbox aktiviere, soll eine Änderung damit möglich sein“; die Einstellungen
  zu Tailscale fand er doppelt und wirr): Der Schalter für alle („Änderungen vom iPhone: Nur ansehen / Mit Face ID ändern“) entfällt,
  ebenso der Haken im Dialog „Gerät hinzufügen“ – es entscheidet allein der Haken „Ändern“ in der Geräteliste am Mac; ein neues iPhone
  darf nur ansehen; jede Änderung weiter mit Face ID; mit dem Passwort angemeldet nie. Selbst entschieden: Beim Update werden die
  Rechte so übernommen, wie sie galten – stand der alte Schalter auf „Nur ansehen“, gehen alle Haken einmal aus (nie mehr Rechte
  durch ein Update; den Haken setzt er einmal neu). Reihenfolge der Seite: Stand, Geräte, Anmeldung unterwegs und Offline-Ansicht,
  „Absichern“ zuletzt. Dazu am iPhone im Browser: Sync und Sperren unten in der Seitenleiste lagen hinter Safaris Leiste – die Leiste
  ist jetzt so hoch wie der sichtbare Bereich, mit Abstand zum Home-Balken und im Querformat zur Kamera (auch als App vom
  Home-Bildschirm). (umgesetzt in 3.18.72)
- **Darlehen überzahlt** (Nutzer, 2026-11-23): Steht ein Darlehen über null hinaus auf der anderen Seite, rechnet Kontor auf die
  Überzahlung keine Zinsen (Buchungsregeln und Planung) und nennt es in einem Hinweis. (umgesetzt in 3.17.8)
- **GitHub ist das einzige Gedächtnis** (Nutzer, 2026-11-23): Was künftige Chats wissen müssen – Entscheidungen, Regeln, Abläufe,
  Verhalten –, steht immer im Repo, gepflegt mit jeder Version von selbst; nie etwas Persönliches (öffentlich). (umgesetzt in 3.17.8)
- **Assistent läuft immer** (Nutzer, 2026-11-23): Eine Einstellung, mit der das Modell immer läuft – Kopplung an Kontors Mac-App
  nur, wenn sehr einfach. „Beenden bei Leerlauf: nie“ heißt jetzt „läuft immer“: Kontor startet das Modell nach der Anmeldung und
  jedem Neustart selbst, wieder nach ein paar Minuten, wenn es von selbst endete; nach „Stoppen“ aus bis zur nächsten Frage. Die
  Mac-App ist nur ein Fenster – der Dienst und damit das Modell laufen unabhängig davon weiter. Ein Ende mit der Mac-App ist nicht
  einfach (der Dienst erkennt ihr Beenden nicht verlässlich: die Seite ruht in verdeckten Fenstern, eine Prozessabfrage wäre ein
  neuer Aufruf nach außen) und deshalb nicht umgesetzt. (umgesetzt in 3.17.20)
- **Gedächtnis kompakt** (Nutzer, 2026-11-23): Notizen sinngemäß und so kurz wie möglich statt im Wortlaut (er diktiert viel;
  jede Notiz kostet bei jeder Anfrage Platz) – Zahlen, Namen und Daten genau. Notizen dürfen auch aus dem stammen, was der
  Assistent geliefert hat (seine Antwort), nicht nur aus den Worten des Nutzers; der Assistent legt sie von selbst an, der Nutzer
  wird nur informiert (unter der Antwort, mit „Zurücknehmen“), was gemerkt ist, steht immer in den Einstellungen. Ersetzt beim
  Gedächtnis „nur aus den eigenen Worten des Nutzers“; Vorhandenes wird nicht umgeschrieben. (umgesetzt in 3.17.26: Notizen aus
  der Antwort ungefragt nur Tatsachen, Gründe, Personen – Wünsche, Regeln, Pläne nur aus seinen Worten –, gekennzeichnet „aus der
  Antwort“; mit Internet-, Beleg- oder Dateitext in der Unterhaltung erst nach Klick)

- **Modellliste ohne Modus-Wörter** (Nutzer, 2026-11-23): Die Gruppen der Modellliste dürfen nicht wie eine Wahl je Denkaufwand
  wirken (Schnell/Ausgewogen/Gründlich im Chat) – gewählt wird ein Modell für alles; Überschriften nur nach Zweck. (umgesetzt in 3.17.21)
- **Hilfe-Suche springt** (Nutzer, 2026-11-23): Die Suche in der Hilfe springt zum ersten Fund und mit ↩/⌘G durch die Funde. (umgesetzt in 3.17.21)
- **Tests je Push kürzer** (Nutzer, 2026-11-23): Der Lauf je Push soll schnell sein und den Nachtlauf nicht doppeln – Zufallsfälle
  vor allem nachts (dessen Fehler behebt der nächste Chat); je Push wenige feste Fälle, die Tests auf mehr Rechner verteilt. (umgesetzt in 3.17.21)

- **Anmeldung nach Start/Update** (Nutzer, 2026-11-23): Kein „Zugang wird geprüft“ vor dem Festlegen des Passworts; ein Passwort,
  das während der ersten Tailscale-Prüfung abgeschickt wurde, geht danach von selbst ab. (umgesetzt in 3.17.24)
- **Nicht bilanzierte Konten im Bereich** (Nutzer, 2026-11-23): Ein Konto mit „nicht bilanzieren“ (z. B. Genossenschaftsanteile in
  einer Gruppe „Off-Balance“) steht unter Konten in seinem Bereich, nicht unter „ohne Bereich“. (umgesetzt in 3.17.24)
- **Kontoauswahl ohne Bereichsnamen** und **optionale Felder erklärt** (Nutzer, 2026-11-23): siehe CLAUDE.md, Oberfläche. (umgesetzt in 3.17.24)

- **Einstellungen speichern sich selbst** (Nutzer, 2026-11-23): Jede Änderung in den Einstellungen wird sofort gespeichert, kein Knopf „Einstellungen speichern“ mehr (MoneyMoney-Sync, Zugang, Belege, Updates, Steuer); nur das Passwort hat seinen eigenen Knopf. (umgesetzt in 3.17.32)
- **Anmeldung wartet nicht auf Tailscale** (Nutzer, 2026-11-23): Kontor muss ohne Tailscale funktionieren. Zweck der Prüfung bleibt
  (reicht „tailscale serve“/Funnel Kontors Port weiter, kämen fremde Anfragen als „am Mac“ an – dann keine Anmeldung am Mac, alle
  Sitzungen dort enden), aber vor der ersten Prüfung nach einem Start wartet eine Anmeldung höchstens 2 s und geht dann. (umgesetzt in 3.17.31)
- **„Freigeben (n)“ zählt das Angehakte** (Nutzer, 2026-11-23): die Zahl im Knopf ist immer genau die Zahl der angehakten Buchungen. (umgesetzt in 3.17.31)
- **Auto-Buchungen auswählen** (Nutzer, 2026-11-23): Nach „alle abwählen“ und einzelnem Anhaken ist nur das Angehakte gewählt –
  auch Buchungen, die die Neuberechnung neu bringt, bleiben abgewählt; ein Klick in die Zelle des Hakens genügt. (umgesetzt in 3.17.28)
- **Zahl im Dock einstellbar** (Nutzer, 2026-11-23): Einstellungen → Allgemein, in der Mac-App: wartende Auto-Buchungen oder aus. (umgesetzt in 3.17.28)
- **Unteragenten** (Nutzer, 2026-11-23): Mehrere Aufgaben nacheinander erledigen; Paralleles macht er mit eigenen Chats. (umgesetzt in 3.17.28)
- **Anmeldung nach Update ohne Warten** (Nutzer, 2026-11-23): Antwortet Tailscale nach einem Start nicht, wartet die Anmeldung am Mac
  höchstens 20 Sekunden (vorher bis ~2 min, bis drei Blicke ins Leere gingen); kein Satz „Abgleich und Auto-Buchungen warten auf
  deine Anmeldung“ auf der Anmeldeseite; Untertitel „Dein digitaler CFO.“ mit Punkt. (umgesetzt in 3.17.28)
  Noch zu klären: Beim Nutzer antwortet Tailscale Kontor nach jedem Start nicht (Protokoll: „gave no answer to 3 looks“) – die
  Prüfung auf serve/Funnel steht dort also auf „unbekannt“; Ursache (App-Store-Variante, Aufruf aus dem Dienst) noch offen.
- **Updates erst bei grünen Tests: abgelehnt** (Nutzer, bestätigt 2026-11-24 – nicht wieder vorschlagen): Kontor bietet jede Version auf
  `main` zur Installation an, ohne auf GitHubs Tests zu warten. Grund: er installiert selbst, wann er will, und sieht nach jeder Änderung
  auf GitHub nach, ob sie grün ist.
- **Arbeitsweise mit Claude** (Nutzer, 2026-11-24): Standard Opus 5.5 „hoch“ statt „extra hoch“ – Fehler sollen ausgebaute Tests finden,
  nicht die Denkstufe; Claude Code statt Chat (mit Diktat); ein Chat je Aufgabe, mehrere nebeneinander; mehrere Aufgaben in einer Nachricht
  gehen weiter nacheinander. Prüfen in zwei Stufen (`CLAUDE.md`): GitHub prüft jede Version gleich; Claude prüft und pflegt in kleinen
  Versionen nur, was Fehler verhindert, alles Nachrangige (englische Hilfe, README, Bilder, Highlights, Gesamtprüfung) beim großen Sprung.
  Abschluss mit `.claude/tools/release.py` in einem Aufruf; kein Warten auf GitHub – rot behebt der nächste Chat („fix ci“). Große Dateien
  nur in Bereichen lesen. Ein Grund für diese Regeln: das Wochenkontingent war mit „extra hoch“ in wenigen Stunden verbraucht.
  (umgesetzt in 3.17.42)
- **Cashflow-Positionen vollständig und eindeutig** (Nutzer, 2026-11-24): Jede private oder unternehmerische Einnahme und Ausgabe
  hat genau eine Position, ohne dass etwas ergänzt werden muss; nicht rückwärtskompatibel nötig (noch nichts eingerichtet). Neu:
  „Rente & Sozialleistungen“ (Firma: „Zuschüsse & Förderungen“), „Unterhalt & Geschenke“ (bekommen), „Bildung & Betreuung“ (Firma:
  „Fortbildung“); „Geschenke & Spenden“ heißt „Unterhalt, Geschenke & Spenden“. Abgrenzungen: Taschengeld ist kein Arbeitseinkommen
  (keine Gegenleistung), sondern „Unterhalt & Geschenke“ – der Nutzer hatte Gehalt vermutet; Minijob ist Arbeitseinkommen; Essen und
  Trinken gehören immer zur Lebenshaltung, auch auswärts (eine Kategorie „Gastro & Lebensmittel“ hat sonst keinen eindeutigen Platz);
  private Renten- und Kapitallebensversicherungen sind „Sparen & Anlegen“ (bauen Vermögen auf), Risikoversicherungen und
  Pflichtbeiträge „Versicherungen“. Erstattungen (Nutzer): zu viel gezahlte Beiträge bucht er in die Kategorie des Beitrags (mindert
  ihn), erstattete Kostenrechnungen unter „Erstattungen“. Die empfohlenen Kategorien zeigen privat und geschäftlich
  getrennt (Umschalter; Nutzer: sonst unübersichtlich). (umgesetzt in 3.17.68)
- **Cashflow-Positionen: auch Kategorien ohne Umsätze** (Nutzer, 2026-12-14): Kategorien, die in MoneyMoney noch keinen Umsatz
  haben, fehlten – ihre Position ließ sich erst nach dem ersten Umsatz wählen, obwohl die empfohlenen Kategorien sagen „anlegen,
  dann unten die Position wählen“. Jede Kategorie aus MoneyMoney steht dort, auch ohne Umsätze; Kontors Vorschlag nach dem Namen,
  Einnahme oder Ausgabe wie die nächste Kategorie darüber mit Umsätzen, sonst nach einem Namen wie „Einnahmen“, sonst Ausgabe.
  (umgesetzt in 3.18.123)
- **Cashflow-Positionen: letzte 12 Monate getrennt** (Nutzer, 2026-12-19): Statt des Saldos je Kategorie die Summe der Einnahmen
  (mit +) und die der Ausgaben, übereinander in kleinerer Schrift, ohne höhere Zeile; nur eine, wo die andere nichts ist; nur 0
  ohne Vorzeichen. Ein Klick auf eine der beiden zeigt nur diese Umsätze; die Zahl der Umsätze bleibt gesamt (ihr Klick zeigt alle).
  Grund: Die Spalten sind nur zur Information – ein Saldo verdeckt, was hinein- und was hinausging. (umgesetzt in 3.18.265)
- **Kategorienbaum ergänzt** (Nutzer, 2026-11-24 – er fragte nach Beispielen, die er nicht einordnen konnte, und wünschte fehlende
  Positionen): Tantieme und Nebeneinkünfte aus eigener Arbeit (Honorare, Buchverkäufe) sind Arbeitseinkommen; eine erhaltene
  Gewinnausschüttung (GmbH) ist Kapitalertrag – wie „Ausschüttung“ und die Schätzung nach dem Verwendungszweck; Kontor schlug bei der
  Kategorie „Gewinnausschüttung“ vorher „Einlagen & Entnahmen“ vor –, Geld aus einer GbR ist eine Entnahme (zwischen seinen Bereichen
  erkennt Kontor sie selbst); Verkäufe gebrauchter Sachen (Kleinanzeigen, eBay) sind privat „Sonstige Einnahmen“, in einer Firma
  Umsatzerlöse (Vorschlag je Bereich); neue Position „Auslagen“ unter den Ausgaben für das, was er für andere zahlt und erstattet
  bekommt (etwa Tanken für seine Firma): Zahlung und Erstattung in dieselbe Kategorie, dann hebt es sich auf, statt Mobilität und
  Einnahmen aufzublähen; die Firma bucht die Erstattung bei ihren Kosten. Seine übrigen Kategorien hatten schon je genau einen Platz.
  Einen eigenen Kategorienbaum in Kontor hatte er nur für den Fall vorgeschlagen, dass kein allgemeingültiger Baum möglich ist – nicht
  nötig: die festen Positionen sind dieser Baum, darunter bleiben die Kategorien in MoneyMoney frei. (umgesetzt in 3.17.73)
  Geändert (Nutzer, 2026-11-24 – „Eine Gewinnausschüttung ist doch eine Entnahme“; „Sind Einrichtung und Ausstattung, auch meine
  Sauna, wirklich Wohnkosten?“): Zwischen seinen Bereichen zählt eine Ausschüttung als Entnahme – nach Kategorie oder Verwendungszweck,
  solange er keine Position wählt –, denn der Gewinn steckt schon im Wert seiner Beteiligung (sein Anteil am Nettovermögen der
  Gesellschaft); als Kapitalertrag zählte er doppelt. Von Gesellschaften außerhalb seiner Bereiche bleibt sie Kapitalertrag (wie eine
  Dividende), für die Steuer auch bei der eigenen GmbH (Anlage KAP). Zinsen auf Darlehen zwischen den Bereichen bleiben Ertrag und
  Kosten. Einrichtung, Ausstattung und Haushaltsgeräte sind Lebenshaltung, nicht Wohnen (Miete, Nebenkosten – so trennt es auch die
  amtliche Statistik), in einer Firma Investitionen (wie die Empfehlung sagt); eine Kategorie „Sauna“ schlägt Kontor weiter als Freizeit vor (meist Saunabesuche) – seine eigene Sauna ordnet
  er unter Cashflow-Positionen selbst der Lebenshaltung zu. (umgesetzt in 3.17.77)
  Geändert (Nutzer, 2026-11-24 – „Eine Gewinnausschüttung sollte so oder so gleich gebucht sein, unabhängig davon, ob von externer
  oder eigener GmbH“): Eine Gewinnausschüttung (auch ein Gewinnanteil) ist immer Kapitalertrag, auch von der eigenen GmbH oder GbR.
  Bei der eigenen sinkt im gleichen Zug ihr Wert (Cash sinkt, das fließt in die Bewertung ein – Multiple-Rechnung steht noch aus,
  siehe 4.), und Kontor bucht diese Wertminderung über die Regel der Beteiligung ins private Beteiligungskonto gegen – wie der Kurs
  einer Aktie nach der Dividende; das Nettovermögen bleibt. Die Sonderregel aus 3.17.77 (zwischen den Bereichen eine Entnahme) ist
  zurückgenommen; ihr Grund – der Gewinn zähle sonst doppelt – trug nicht: Er steht erst als Wertzuwachs der Beteiligung, mit der
  Ausschüttung als Ertrag bei gleich großer Wertminderung, nichts doppelt. Entnahmen und Einlagen von Kapital bleiben Einlagen &
  Entnahmen. (umgesetzt in 3.17.83)
- **Empfohlene Kategorien nur zur Orientierung** (Nutzer, 2026-11-24): keine Zählung „X von Y vorhanden“, kein „fehlt“ – nicht jede
  Zeile gilt für jeden (ohne Geschäft keine Umsatzerlöse). Die Karte zeigt je Zeile neutral, welche seiner Kategorien dort zählt, sonst „keine“.
  (umgesetzt in 3.17.46)
- **Empfohlene Kategorien: alle eigenen Kategorien untereinander** (Nutzer, 2026-12-14): In der Spalte „Bei dir“ steht jede seiner
  Kategorien, die dort zählt, als eigene Zeile – nicht nebeneinander und nicht gekürzt („und 3 weitere“). Grund: er will auf einen Blick
  sehen, welche Kategorien wo zählen. (umgesetzt in 3.18.86)
- **Empfohlene Kategorien: was angelegt sein muss, je eine Zeile** (Nutzer, 2026-11-24): Jede Kategorie, die angelegt sein muss,
  steht als eigene Zeile da, oder es wird anders klar, was angelegt sein muss bzw. sollte; was nur sinnvoll ist, empfiehlt der Tooltip.
  Anlass: „Darlehen › Tilgung · Zinsen“ sah aus wie „Kapitalerträge › Zinsen · Dividenden“ (freiwillige Unterkategorien), Tilgung und
  Zinsen sind aber zwei Positionen, also zwei Kategorien. Umgesetzt: „Darlehen“ ist nur Oberzeile, Tilgung und Zinsen stehen eingerückt
  mit eigenem ✓/○; grau nach „›“ nur Beispiele (Tooltip am Spaltenkopf). Immobilie: Miete und Kosten trennt Kontor am Vorzeichen,
  Unterkategorien bleiben freiwillig – empfohlen bei Erstattungen (eine Unterkategorie zählt nach ihrer Summe); „Kauf“ eingerückt
  darunter. Der Nutzer fragte, ob „Je Immobilie“ unter Finanzierung oder Investitionen gehört: nein, weil Miete und Kosten Einnahmen
  und Ausgaben sind (nur Kauf und Darlehen zählen dort) – eigene Gruppe, jetzt direkt nach den Ausgaben, ihre Zeile nennt, wohin jeder
  Teil zählt. (umgesetzt in 3.17.72)
  Geändert 2026-11-24 (Nutzer fragte nach: Kauf, Darlehen und Notarkosten gibt es auch beim Firmenkauf – warum dann eine eigene Gruppe
  für Immobilien?): Richtig, Kauf und Darlehen sind bei jeder Anlage gleich. Besonders an einer vermieteten Immobilie sind nur Miete und
  Kosten: Sie laufen über die eigenen Konten, gemischt mit allem anderen, und Kontor zeigt sie je Immobilie. Eine Firma hat eigene Konten
  (eigener Bereich), beim Nutzer kommen nur Ausschüttungen oder Entnahmen an. Deshalb heißt die Gruppe „Vermietung“ und enthält nur die
  Kategorie je Immobilie; „Kauf“ steht nicht mehr darunter – der Kauf jeder Anlage (Immobilie, Firmenanteile) samt Nebenkosten (Notar,
  Grunderwerbsteuer, Makler) gehört unter „Sparen & Anlegen“, das Darlehen unter „Darlehen“. (umgesetzt in 3.17.74)
- **Sperre vor dem Push nach Herkunft** (Nutzer, 2026-11-24): bewusst geänderte Zeilen sollen gehen, nichts eines parallelen Chats
  darf überschrieben werden, ein Konflikt in denselben Teilen einer Datei soll erkannt und abgewogen werden (welcher Stand der neuere
  ist). Umgesetzt: `release.py` merkt sich den eigenen Ausgangsstand; nur Zeilen von Versionen danach sperren; Konflikt-Meldung nennt
  die fremde Version; `git reset` auf einen fremden Stand gesperrt (`docs/rules/parallel.md`). (umgesetzt in 3.17.47)
- **Fremdes nie nach eigenem Abwägen ersetzen** (Nutzer, 2026-11-24, nach 3.17.65 – die Sperre war dort mit `KONTOR_PUSH_OK=1`
  übergangen worden, obwohl nichts verloren war): Es soll nicht zu Überschreibungen kommen, die Sperre nicht routinemäßig umgangen
  werden. Umgesetzt: Die Sperre prüft, was eine fremde Version in eine Zeile schrieb (ihre Wörter mit Kontext), nicht die ganze Zeile –
  ein zusammengeführter Absatz geht ohne Ausnahme; `KONTOR_PUSH_OK=1` für fremde Zeilen nur nach dem Ja des Nutzers im Chat. (umgesetzt in 3.17.69;
  gelockert 2026-11-27, siehe „Fremde Zeilen ersetzen, wenn ihre Absicht bleibt“)
- **Fremde Zeilen ersetzen, wenn ihre Absicht bleibt** (Nutzer, 2026-11-27, nach der Rückfrage zu vier Zeilen von 3.17.111, die
  der Zeitraum unter Kategorisieren überholt hatte: „Warum fragst du immer? Es sollten eben die alten Änderungen konzeptionell nicht
  verloren gehen“): „Wenn es logisch ist und die alten Änderungen konzeptionell erhalten bleiben, dann musst du nicht fragen. Fragen
  nur, wenn sonst alte Änderungen verloren gingen (nicht nur die Codezeilen, sondern das, was damit beabsichtigt war).“ Umgesetzt:
  Die Sperre bleibt mechanisch gleich (sie erkennt Absichten nicht); `KONTOR_PUSH_OK=1` setzt ein Chat ohne Rückfrage, wenn die
  fremden Zeilen nur von seiner entschiedenen Änderung überholt sind und ihr Zweck erhalten bleibt – erst wörtlich erhalten, was geht,
  im Ergebnis die Zeilen und den Grund nennen; ginge eine Absicht verloren, vorher mit Empfehlung fragen (`CLAUDE.md`,
  `docs/rules/parallel.md`, Skill `release`, Meldungen von `guard.py` und `release.py`). (umgesetzt in 3.17.116)
- **Überholt: nicht alles neu prüfen** (Nutzer, 2026-12-11, nach Meldungen wie „main fünfmal weitergeschoben, die 45-minütige
  Prüfung fing jedes Mal neu an“; „Warum dauert der Test überhaupt 45 Minuten? Wir haben doch den Nachtlauf“): Bei parallelen
  Veröffentlichungen soll nicht immer von vorn geprüft werden – wichtiger bleibt, dass alles funktioniert und alle Änderungen aller
  Chats erhalten und sauber aufgelöst werden. Umgesetzt: nach fremden Versionen nur nachprüfen, was sie mitberühren (alles neu bei
  einer Datei, die beide geändert haben); eine laufende Prüfung läuft zu Ende; die Testdateien lokal nebeneinander statt hintereinander.
  Zusammenführen und Sperren unverändert (`docs/rules/parallel.md`, `docs/rules/tests.md`). Die 45 Minuten waren nicht die Breite des
  Nachtlaufs, sondern ein großer Teil der Tests je Push, hintereinander auf einem Rechner (GitHub: sechs nebeneinander, ~9 min).
  (umgesetzt in 3.18.18)
- **Nur nötige MCP-Dienste, nur `main` auf GitHub** (Nutzer, 2026-11-24 – Credits für hohe Denkstufen statt für Kontext): Claude in
  Chrome, Claude Docs und `github` gesperrt (Code über Klon, `git` und `gh`); `claude-code-remote` bleibt, weil es die Plattform selbst
  ist (Umgebung, Netz, Schlüssel). Der Zweig `claude/…` jeder Cloud-Sitzung bleibt lokal, der Guard sperrt den Push dorthin;
  übrig gebliebene Zweige werden gelöscht. (umgesetzt in 3.17.49–3.17.52) – seit 2026-12-25 dient er für Zwischenstände (siehe dort).
  Geändert 2026-11-24 (Nutzer): keine MCP-Dienste gesperrt – die Ersparnis war gering, nichts soll später fehlen (`github` schon
  in 3.17.53 wieder frei, weil seine Werkzeuge erst bei Bedarf laden; umgesetzt in 3.17.55). Übrig gebliebene Zweige löscht kein
  Chat: der Proxy der Cloud-Sitzung verbietet das Löschen auf GitHub; Sitzungszweige werden nie hochgeladen (umgesetzt in 3.17.54).
- **Nach dem Update glatt zurück** (Nutzer, 2026-11-24): Sobald das Update installiert ist, deckt sofort ein Ladebildschirm Kontor ab
  (nie ein schwarzes Fenster), bis die Anmeldung wirklich da ist; mit ihr kommt gleich Touch ID; nach der Anmeldung wird man nicht wieder
  abgemeldet. Ursache des doppelten Logins: die Antwort einer Sitzungsprüfung von vor der Anmeldung (Fokus kehrt beim Schließen des
  Touch-ID-Fensters zurück; nach einem Start antwortete der Dienst je Anfrage bis 2 s verzögert) sperrte wieder. Seitdem verwirft die
  Seite solche Antworten, und die Wartezeit auf den ersten Tailscale-Blick zählt ab dem Start, nicht je Anfrage. (umgesetzt in 3.17.61)
- **Eine Kategorie zählt auf jedem Konto** (Nutzer, 2026-11-24, beim Ausbuchen des einbehaltenen Teils einer Mietkaution im
  manuellen Kautionskonto unter „Wohnungsausstattung“): Was kategorisiert ist, zählt in seiner Position, unabhängig vom Konto;
  erkennen muss Kontor nur, wo keine Kategorie ist oder sie nicht genau genug ist. Umgesetzt: Buchungen in Forderungen,
  Verbindlichkeiten und Sachwerten zählen mit einer Kategorie für Einnahmen oder Ausgaben dort (die Gegenseite des Kontos unter
  Investitionen/Finanzierung), mit einer Zins-Kategorie als Zinsen; ohne Kategorie bleiben sie eine Wertänderung. Ausgenommen,
  weil sonst doppelt oder ohne Zahlung gezählt: die Gegenseite einer Umbuchung (auch die Gegenbuchung einer Einlage im
  Kapitalkonto), Kontors eigene Buchungen, Kategorien für Umbuchung, Sparen, Tilgung, Einlagen und „Nicht berücksichtigen“.
  (umgesetzt in 3.17.75)
- **Alte Jahre nicht nachträglich kategorisieren** (Nutzer, 2026-11-24, auf die Frage, ob das problematisch ist): Für Bilanz,
  Nettovermögen und die Summen im Cashflow nicht – Kontor schätzt Umsätze ohne Kategorie; nur die Aufteilung alter Jahre und der
  Vorjahresvergleich im ersten kategorisierten Jahr sind ungenauer, die Planung braucht nur die letzten 13 Monate. Störend war, dass
  alte Umsätze ohne Kategorie dauerhaft unter „Offen“ und in der Übersicht standen. Entschieden: eine optionale Einstellung unter
  Kategorisieren, als „Ignorieren vor dem …“ gedacht (nicht „Kategorisieren ab“) – ältere Umsätze erscheinen dort nicht und zählen
  nicht als offen, der Cashflow schätzt sie weiter; leer heißt alle. (umgesetzt in 3.17.80; abgelöst durch den Zeitraum, siehe
  „Zeitraum statt ‚Ignorieren vor‘ und Jahr“)
- **Zeitraum statt „Ignorieren vor“ und Jahr; Zahl in der Seitenleiste** (Nutzer, 2026-11-27): An „Kategorisieren“ soll in der
  Seitenleiste – wie bei Auto-Buchungen – eine Zahl zeigen, wie viele Umsätze noch zu kategorisieren sind, genau für die dort
  gewählten Bereiche und den gewählten Zeitraum; die Wahl bleibt gespeichert bis zur nächsten Änderung, anfangs nur die privaten
  Bereiche und das laufende Jahr. „Ignorieren vor“ und die Jahr-Auswahl daneben waren doppelt (die Jahr-Auswahl nur flüchtig, nicht
  gespeichert, ohne Wirkung auf die Zähler) – stattdessen ein gespeicherter Zeitraum Von–Bis mit Knöpfen für das laufende Jahr und
  das Vorjahr, die ihn ausfüllen. Umgesetzt: Der Zeitraum gilt für Liste, Reiter „Offen“, Seitenleiste, die offenen Punkte der
  Übersicht (dieselbe Zahl wie die Seitenleiste) und den Hinweis auf gemischte Kategorien; nicht gewählt: das laufende Jahr vom
  1. Januar bis 31. Dezember (geht am 1. Januar ins neue); dazu „Alle“; „ab … €“ bleibt ein Filter nur der Ansicht; ein gesetztes
  „Ignorieren vor“ wird der Beginn des Zeitraums; fragt der Assistent nach einem Jahr, gilt dieses. Abgelehnt (Nutzer, auf
  Nachfrage): Der Knopf des laufenden Jahres sollte Bis leer lassen, damit nach dem Jahreswechsel nichts Neues aus dem Zähler fällt –
  er will Von und Bis immer ausgefüllt (einheitlich, durchschaubar); ein gewähltes Jahr bleibt also auch im neuen, er schaltet dann
  selbst um. (umgesetzt in 3.17.115)
- **Umschichtungen, deren Gegenseite keine Buchung ist** (Nutzer, 2026-11-25, nach der Prüfung der Cashflow-Positionen): Ein
  Wertpapierkauf vom Verrechnungskonto erhöht das Depot, das nur Stände hat – eigentlich eine Umbuchung, aber ohne Gegenbuchung;
  genauso Festanlagen, ein P2P-Konto, das sich auszahlt, und „mit Sicherheit noch andere Fälle“. Er will dafür klare Regeln und dass
  Kontor es möglichst breit erkennt, auch ohne Kategorie, zukunftssicher für viele denkbare Fälle. Entschieden: (1) Kategorie mit der
  Position Sparen & Anlegen bleibt der sichere Weg (Kauf −, Verkauf + in derselben Kategorie). (2) Ohne Kategorie oder mit
  „Umbuchung“ ohne Gegenkonto erkennt Kontor es an dem, was die Buchung sagt – ein Wertpapierhandel (Wertpapierkauf, Sparplan,
  Kauf/Verkauf mit ISIN) geht ins Depot, ein Festgeld ins Konto für Festanlagen –, und zählt es als Investition in das Konto
  ohne Buchungen bei der Bank, die die Buchung nennt (sonst der eigenen), sonst das, das sie beim Namen nennt, sonst das einzige
  seiner Art – als Schätzung, sichtbar und änderbar unter Zielkonto je Empfänger. (3) Jede Umbuchung ohne Gegenkonto steht dort
  zur Wahl (das deckt, was sich am Text nicht sicher erkennen lässt, etwa ein P2P-Konto): einmal das Konto (oder „kein Konto in
  MoneyMoney“) wählen, dann zählt jede solche Umbuchung an diesen Empfänger dort. Nicht: aus früheren Kategorien desselben
  Empfängers auf Sparen schließen (die Rechnung eines Brokers ist kein Sparen); nicht Erträge, Gebühren oder Verträge mit eigenem
  Zweck (Dividende, Zinsen, Depotgebühr, Vorabpauschale, Bausparen, Riester bleiben, was sie sind); die Wahl je Empfänger gilt
  ohne Kategorie nur für das, was selbst eine Umschichtung nennt. Die Wortlisten sind eng gehalten (unabhängige Prüfung: breite
  Wörter wie „Wertpapier“, „Depot“, „P2P“, „Anteile“ trafen Gebühren, Erträge und Fremdes) – lieber nicht erkannt als falsch.
  (umgesetzt in 3.17.88)
- **Zinsen im Cashflow** (Nutzer, 2026-11-25): Erhaltene Zinsen sind Kapitalerträge und zählen unter Einnahmen – auch die auf
  gewährte Darlehen, die im Forderungskonto gebucht sind (sie standen unter Investitionen). Gezahlte Darlehenszinsen bleiben unter
  Finanzierung („es ist ja der Finanzierungs-Cashflow“), nicht unter Ausgaben. Gilt genauso für Firmen. (umgesetzt in 3.17.90)
  Geändert (Nutzer, 2026-11-26 – „Deutsches Handelsrecht (DRS 21): Hier besteht kein Wahlrecht. Erhaltene Zinsen stammen aus
  Kapitalanlagen oder vergebenen Darlehen und gehören zwingend in den CFI. Gezahlte Zinsen sind Kosten der Kapitalbeschaffung und
  gehören in den CFF.“): Erhaltene Zinsen, Dividenden und Gewinnausschüttungen (Position Kapitalerträge, auch Zinsen auf gewährte
  Darlehen) stehen unter Investitionen als eigene Gruppe, nicht mehr unter Einnahmen; gezahlte Zinsen und Ausschüttungen bleiben
  unter Finanzierung. Gilt für alle Bereiche, auch privat – gewählt aus „DRS 21 überall“ (empfohlen), „nur bei Firmen“, „so
  lassen“: eine Logik für Privat und Gesellschaften (sonst zählte das Gesamtbild zwei Definitionen des Überschusses zusammen), und
  der Überschuss zeigt, ob Arbeit bzw. Geschäft allein tragen; der Free Cashflow bleibt gleich. Kapitalerträge mehren weiter das
  Nettovermögen (Vermögensbrücke: eigener Schritt) und werden wie Einnahmen geplant; die Sparquote rechnet ohne sie. DRS 21 bindet
  nur Konzernabschlüsse und kapitalmarktorientierte Gesellschaften, für die übrigen ist es die anerkannte Empfehlung.
  (umgesetzt in 3.17.101)
- **Rechtsform je Bereich** (Nutzer, 2026-12-14): Statt „privat / Gesellschaft“ wählt er je Bereich eine Rechtsform aus einer
  Liste (keine Haken – ein Bereich gehört zu genau einer Gruppe); die Gruppen fassen zusammen, was gleich erfasst wird:
  Privatperson; vermögensverwaltende Personengesellschaft (GbR, KG, Bruchteils- und Erbengemeinschaft); gewerbliche
  Personengesellschaft und Einzelunternehmen (OHG, KG, GmbH & Co. KG, gewerbliche GbR, PartG, e. K., Freiberufler);
  Kapitalgesellschaft (GmbH, UG, AG, SE); Stiftung, Verein, gemeinnützig. Nichts wird am Namen geraten („Raten wollen wir in
  Kontor sowieso nicht“): der Name belegt nur vor, bis gespeichert ist; eine Gesellschaft ohne gespeicherte Rechtsform gilt als
  „Rechtsform nicht gewählt“, Speichern verlangt eine. Anlass war seine Frage, ob CFO/CFI/CFF je Gesellschaftsform anders
  zuzuordnen sind – nein: DRS 21 ordnet in jeder Rechtsform gleich zu (eigene Schemata nur für Banken und Versicherungen); die
  Rechtsform zählt für Steuern, Geld an die Eigentümer, Eigenkapital und Bewertung. Zuerst umgesetzt: die Steuerübersicht nennt
  jeden Bereich nach seiner Rechtsform statt nach dem Namen; Einkommensteuer, Kirchensteuer, Solidaritätszuschlag und
  Kapitalertragsteuer aus einer Personengesellschaft schlägt Kontor als Entnahme ihrer Gesellschafter vor (eine
  Personengesellschaft schuldet keine Einkommensteuer; nicht die Lohnsteuer ihrer Mitarbeiter). Auf derselben Einstellung
  später: Eigenkapital in der Bilanz, Vorschlag für Ausschüttungen (3.), Steuer im Wert einer Beteiligung (4.).
  (umgesetzt in 3.18.100)
- **Positionen je Rechtsform** (Nutzer, 2026-12-14): Welche Cashflow-Positionen zur Wahl stehen, hängt von der Rechtsform der
  Bereiche ab, in denen die Kategorie gebucht ist („Es macht ja keinen Sinn, wenn ich als Privatperson dort Personalkosten
  auswählen kann … es sei denn ich bin Einzelunternehmer“). Nur Privatperson: Arbeitseinkommen, Lebenshaltung, Gesundheit,
  Freizeit; nur Gesellschaft: Personal, Betriebskosten (auch die vermögensverwaltende: Hausmeister), Umsatzerlöse und
  Wareneinkauf nur, wer nicht bloß vermögensverwaltend ist; Unterhalt & Geschenke Privatperson und gemeinnützige (Spenden); alles
  andere jede. Der Einzelunternehmer bekommt keine Ausnahme in „Privatperson“: seine Geschäftskonten gehören in einen eigenen
  Bereich „Gewerbliche Personengesellschaft, Einzelunternehmen“, private Ausgaben von dort sind Entnahmen – so trennt es jede
  Buchführung. Kontor schlägt nur Passendes vor (sonst „Sonstige“); eine Wahl gilt, wo sie passt, sonst Kontors Vorschlag dieses
  Bereichs („Gehalt“: privat Arbeitseinkommen, in der Firma Personal); eine frühere Wahl, die nirgends passt, bleibt sichtbar
  und markiert. (umgesetzt in 3.18.115)
- **Modernisierung ist Investition** (Nutzer, 2026-12-14): „Modernisierungen sind wohl eher eine Investition … so umsetzen wie
  es sinnvoll ist.“ Wertsteigernde Baumaßnahmen (Modernisierung, Anbau, Ausbau, Umbau, Aufstockung, Kern-/Komplettsanierung,
  energetische Sanierung) schlägt Kontor als Investition vor – wie der Kaufpreis ins Konto der Immobilie (nachträgliche
  Herstellungskosten, HGB § 255 Abs. 2; Modernisierung nach BGB § 555b statt Erhaltung nach § 555a); Instandhaltung, Reparatur,
  Renovierung und „Sanierung“ ohne nähere Angabe bleiben Kosten. Der Einwand, sie habe keinen Gegenwert, trifft nicht zu: Sie
  erhöht den Wert des Gebäudes (Buchwert, AfA) – zeigt das Konto der Immobilie das nicht, steht der Betrag als Wertänderung
  gegen. Auch Steuerübersicht und Soll/Ist zählen sie nicht als laufende Kosten. (umgesetzt in 3.18.115)
- **Darlehenskonten** (Nutzer, 2026-11-25): Ihm bekannt ist nur die Kontoführung „volle Annuität als Gutschrift, Zinsen als
  eigene Buchung im Darlehenskonto“ – das bleibt der Regelfall. Andere Kontoführungen (nur der Tilgungsanteil wird gegengebucht;
  Zinsen laufen ohne Zahlung auf) soll Kontor von sich aus richtig behandeln; dazu ist keine Entscheidung von ihm nötig.
  (auflaufende Zinsen umgesetzt in 3.17.90, nur der Tilgungsanteil gegengebucht umgesetzt in 3.17.92)
- **Mietkaution** (Nutzer, 2026-11-25): Eine erhaltene Kaution führt er als Verbindlichkeit – ein manuelles Konto mit Gegenbuchung;
  sie ist keine Miete. Kontor soll dafür ein sauberes Setup beschreiben und eine Kautions-Kategorie nicht als Miete zählen.
  (umgesetzt in 3.17.90: Kategorie „Kaution“ zählt als Aufnahme und Tilgung, als Mieter gezahlt als Sparen & Anlegen)
- **Nachtlauf gegen 4 Uhr** (Nutzer, 2026-11-25): Der Nachtlauf soll nachts laufen, angestoßen gegen 4 Uhr deutscher Zeit; ein
  laufender Lauf wird dafür nicht abgebrochen. Er stand auf 01:17 UTC (2:17 Winter-, 3:17 Sommerzeit), GitHub startete ihn aber
  7–9 h später (9–11 Uhr). Jetzt 3:47 Europe/Berlin, ganzjährig; die Verspätung unter Last bestimmt GitHub. (umgesetzt in 3.17.94)
- **Nachtlauf immer zwischen 3 und 4 Uhr** (Nutzer, 2026-11-26): Die Zufallsläufe sollen immer zwischen 3 und 4 Uhr deutscher
  Zeit starten. Grund: Auch mit 3:47 Europe/Berlin startete GitHub ihn erst 12:29 – GitHubs Zeitplan ist hier 7–9 h verspätet,
  `timezone` legt nur die Stunde fest, nicht den Start; tagsüber belegt er die Rechner neben den Läufen jeder Version. Deshalb
  ohne eigenen Zeitplan: ein Nachtstart alle 2 h wartet auf 3:05 und startet ihn direkt (nicht verzögert); nach 4 Uhr nie, eine
  fehlende Nacht meldet das Lagebild. Verworfen: ein Anstoß von außen (Claude-Zeitplan oder fremder Cron-Dienst) – kostet Credits
  bzw. braucht einen Zugangsschlüssel bei Dritten; der Nachtstart kommt mit GitHub allein aus. (umgesetzt in 3.17.99)
- **Zwei Arten von Tests, schlank** (Nutzer, 2026-11-27): Auf GitHub nur zwei Workflows – je Version kurze Tests in wenigen
  Minuten (`tests.yml`) und jede Nacht der umfangreiche Lauf mit vielen Zufallswelten, der Stunden dauern darf (`nightly.yml`, der
  echte Nachtlauf); nichts darf dabei verloren gehen. Grund: zu viele verschiedene Läufe; der eigene Nachtstart (`night_start.yml`)
  war ein dritter Workflow, und auch er startete die Nacht nicht (GitHub ließ drei von vier Weckern aus, der vierte kam zu früh
  für dessen Wartezeit von 2 h 45). Deshalb der Wecker im Nachtlauf selbst, alle 2 h, mit bis zu 5 h 30 Wartezeit auf 3:05 (eine
  Nacht braucht einen von drei oder mehr Weckern; 3 oder bei der Zeitumstellung 4 Uhr ist ihm recht). Der Lauf je Version in
  sechs kürzeren Teilen nebeneinander statt vier langen (16 → rund 9 min); die Klickpfade (drei je Push: 4 min) nur nachts.
  Der alte Workflow „Mac-App (Testzweig)“ (`ci-mac-app.yml`, Zweig `ci/mac-app`, gelöscht) ist ohne Belang: was er prüfte, steht im
  macOS-Teil von `tests.yml`; er steht nur noch wegen seiner alten Läufe in GitHubs Liste. (umgesetzt in 3.17.103; den Wecker darin ersetzt der
  nächste Punkt)
  Mit den Tests wuchsen die Teile wieder, auf bis zu 28 min: In jedem lief ein Test nach dem anderen auf einem von vier Kernen. Jetzt
  vier zugleich je Teil, ein roter noch einmal allein – geprüft wird dasselbe. (umgesetzt in 3.18.397)
- **Nachtlauf nur über GitHubs Zeitplan, kein Wecker** (Nutzer, 2026-11-27): Die Uhrzeit wird im Zeitplan des Nachtlaufs
  eingestellt (3:05 Europe/Berlin, täglich); einen zusätzlichen Lauf, der als Wecker wartet und den Nachtlauf anstößt, will er
  nicht – „Quatsch“, zu umständlich. Startet GitHub ihn später oder lässt ihn aus (hier bis zu 9 h, Nov. 2026), ist das
  hingenommen: keine Einstellung macht GitHubs Zeitplan pünktlich. Abgelöst: der Nachtstart (3.17.99) und der Wecker im
  Nachtlauf (3.17.103) – in der ersten Nacht des Weckers (27.11.) löste GitHub ihn kein einziges Mal aus. Eine fehlende Nacht
  (über 36 h kein Lauf) meldet das Lagebild; „Run workflow“ startet ihn von Hand sofort. (umgesetzt in 3.17.104)
- **Einrichtung: nur Einzurichtendes, in der Reihenfolge der Reiter** (Nutzer, 2026-11-27): Unter Konten & Regeln erst
  „Bereiche“, dann „Konten“ – Konten gehören zu Bereichen. In der Einrichtung Cashflow-Positionen vor Buchungsregeln, wie die
  Reiter. „Optional“ nur, was wirklich optional ist: Cashflow-Positionen sind nötig – Kontor füllt sie nur mit Vorschlägen vor;
  erledigt, sobald übernommen („Übernehmen und weiter“, jedes Speichern dort) oder eine eigene gewählt –, Buchungsregeln
  optional (mancher hat keine). Raus: „Abgleich“ (eine Einstellung unter vielen, mit ihrem Standard immer schon „eingerichtet“)
  und „Kategorisieren“ (laufende Arbeit, nichts zum Einrichten). Abgelöst: die Reihenfolge aus 3.15.2 („Buchungsregeln vor
  Cashflow-Positionen, Kategorisieren am Ende“). `#accounts` öffnet weiter die Konten (dort warten neue Konten), obwohl
  „Bereiche“ vorne steht. (umgesetzt in 3.17.109)
- **Einrichtung, Schritt 1: „App und Design“, jederzeit anpassbar** (Nutzer, 2026-11-29): Statt „Als App im Dock“ – der Schritt
  führt zu Einstellungen → Allgemein, wo auch Erscheinungsbild und Farbschema liegen; ein allgemeinerer, kurzer Name ohne doppeltes
  „App“. Wie jeder Schritt mit „Einrichten“/„Anpassen“ zu seiner Seite, auch nach dem Einrichten; „Mac-App öffnen“ bzw. „Als App
  installieren“ bleiben, solange es dort noch zu tun ist. (umgesetzt in 3.17.152)
- **Einrichtung vereinfacht** (Nutzer, 2026-12-25): Zwölf gleich aussehende Karten sagten nicht, was als Nächstes zählt, und
  der gesperrte Abschluss nicht, was fehlt. Oben der nächste nötige Schritt groß mit einem Knopf und dem Fortschritt; Erledigtes
  kompakt, Optionales getrennt darunter (beides je in der Reihenfolge der Reiter – „App und Design“ ist damit der erste
  optionale Schritt, nicht mehr Schritt 1). Jeder Schritt sagt in einem Satz, wozu. Sein Stand kommt aus einer Stelle im Dienst
  (`App.setup_steps`), dieselbe wie „Einrichtung prüfen“: ein Fehler dort nimmt dem Schritt den Haken, eine Warnung steht nur
  daran. Der Abschluss nennt, was fehlt, als Links. Wer schon eingerichtet hat, sieht nur, was neu dazugekommen ist: neue
  Schritte nach einem Update, neue Konten, was nicht mehr passt. Keine neuen Einstellungen, nichts doppelt abgelegt.
  (umgesetzt in 3.18.334)
- **Einrichtung: eine Leiste auf allen Seiten** (Nutzer, 2026-12-25): Der Weg von Schritt zu Schritt war je Seite anders gelöst
  (Knöpfe unten, Knopf oben, schmale Zeile). Jetzt auf jeder Zielseite dieselbe schmale Leiste unter dem Titel: „Schritt n von m“,
  was auf dieser Seite offen ist, „Zurück“, „Weiter“. Nötige und optionale Schritte sind je ein eigener Weg. „Weiter“ erledigt,
  was der Schritt braucht (Konten lesen, speichern, übernehmen), und geht dann weiter – ein Knopf statt „Speichern und weiter: …“
  und „Übernehmen und weiter: …“ (abgelöst). Weg ist sie, sobald die Einrichtung abgeschlossen oder eine andere Seite geöffnet
  ist. (umgesetzt in 3.18.350)
- **Planung nicht in der Einrichtung** (Nutzer, 2026-11-27, auf Empfehlung): Grund wie beim Abgleich – ihre Annahmen (Horizont,
  Inflation, Steigerungen) haben Standardwerte, der Schritt galt mit der ersten Auswertung von selbst als „eingerichtet“, ohne
  dass man etwas tat; die Seite ist noch ALPHA, ihre Annahmen prüft man auf ihr selbst. (umgesetzt in 3.17.110)
- **Kategorisieren: immer ein Vorschlag, mit Sicherheitsstufe** (Nutzer, 2026-11-27): Er will beim Kategorisieren durchgehen und
  überall einen Vorschlag haben, aber sofort sehen, wie sicher Kontor ist und wo er zuerst hinsehen sollte – farbig. Grundlage nicht
  nur frühere Umsätze derselben Gegenpartei: immer oder meist dieselbe Kategorie, je nach Betrag eine von zwei, dazu Texterkennung
  (Buchungstext, Gegenpartei), mit dem KI-Assistenten auch Bedeutung, und Gegenbuchungen auf anderen Konten (Umbuchung).
  Umgesetzt: je Hinweis die Trefferchance nach Laplace (k + 1) / (n + 2) aus vergleichbaren früheren Fällen – dieselbe Gegenpartei
  (genau dieser Betrag, Betragsgrenze, Wort im Verwendungszweck), Gegenbuchung bis 5 Tage oder eigenes Gegenkonto, Wörter anderer
  Gegenparteien (je Gegenpartei gezählt), Bedeutung über die Einbettungen, die der Assistent ohnehin macht (nur lesend, nur mit
  seinem Recht „Zahlen und Umsätze lesen“), Wörter im Namen einer Kategorie, sonst die häufigste Kategorie (als geraten); Stufen
  sicher ab 80 %, wahrscheinlich ab 60 %, sonst unsicher (grün, gelb, rot), Gründe am Vorschlag, Filter nach Stufe. Selbst
  entschieden (kein Wunsch des Nutzers, zurückzunehmen auf Wunsch): „Alle sicheren übernehmen“ nimmt nur sichere, im Filter
  „Wahrscheinlich“ auch diese, nie unsichere – sonst trüge ein Klick Geratenes in MoneyMoney ein. Der Cashflow schätzt Umsätze ohne
  Kategorie weiter nach den gelernten Mustern (Rechenlogik unabhängig vom Assistenten). (umgesetzt in 3.17.111)
- **Bilanz-Grafik: Neues außen, Ruhiges innen** (Nutzer, 2026-11-27): Neu hinzukommende Positionen und Konten werden außen
  angelagert (über null oben, darunter unten), statt an der Nulllinie einzuschieben – sonst verschiebt etwa ein zweites Darlehen
  das erste, dessen Verlauf man dann nicht mehr sieht; ein Konto, das mal positiv, mal negativ ist, gehört an den Rand. Umgesetzt
  allgemein: je Stapel liegt innen, was am längsten da ist und sich am wenigsten sichtbar bewegt; außen, was später dazukommt,
  wegfällt (getilgtes Darlehen), das Vorzeichen wechselt oder stark schwankt – gemessen als die Verschiebung, die eine Fläche den
  übrigen zumuten würde (Änderungen unter etwa einem Pixel zählen nicht), über den ganzen Zeitraum, damit Zoomen nicht umordnet.
  Selbst entschieden (zurückzunehmen auf Wunsch): die Konten einer Position bleiben beisammen – ein Konto mit Vorzeichenwechsel
  steht daher am Rand seiner Position, nicht des ganzen Stapels; ohne sichtbaren Unterschied gilt die bisherige Reihenfolge der
  Tabelle; das Werte-Fenster behält die Reihenfolge der Tabelle. Abgelöst: „erste Position der Tabelle oben“. (umgesetzt in 3.17.112)
- **Bilanz in heutiger Kaufkraft** (Nutzer, 2026-11-27): Wo Kontor historische oder künftige Bestände zeigt, wahlweise in
  heutiger Kaufkraft – in der Bilanz mit allen ihren Grafiken ein Schalter. Vergangene Werte nach der tatsächlichen Teuerung
  (amtliche Werte, gern aus dem Internet, Sicherheit beachten), künftige nach einer realistischen Inflation. Nicht im Cashflow:
  dahinter stehen konkrete Umsätze. Die historischen Werte müssen sich auch künftig von selbst fortschreiben, nicht nur einmal
  rückwirkend gelten. Umsetzung: Verbraucherpreisindex des Statistischen Bundesamts (ab 1991) mitgeliefert, neuere Monate holt
  Kontor bei eingeschaltetem Schalter selbst bei der Bundesbank (fester Weg im abgeschirmten Leser, sendet nichts, geprüft, neues
  Basisjahr angekettet); nach dem letzten bekannten Monat und im Plan die Inflation der Planung des Bereichs (Standard 2 %) – mit
  ihr ist der Plan gerechnet, so schließt er ohne Sprung an. Planung hat ihren eigenen Schalter („inflationsbereinigt“, nur
  Planwerte). (umgesetzt in 3.17.113)
- **Kategorisieren: falsche Kategorien erkennen** (Nutzer, 2026-11-27): ein eigener Bereich, der grobe Ausreißer unter den gesetzten
  Kategorien markiert – wenn eine Kategorie nicht zu Kontors Vorschlägen passt. Ausdrücklich nicht, was Kontor eine gewisse Chance
  gibt: schlägt es A zu 60 % vor und weiß, dass es zu 30 % B sein kann, ist B in Ordnung; erscheinen soll C, das für Kontor gar keinen
  Sinn ergibt. Umgesetzt: Reiter „Auffällig“ unter Kategorisieren – Kontors Vorschlag für den Umsatz, als hätte er keine Kategorie
  (wie unter „Offen“), ist eine andere mit mindestens 60 % (ohne eigene Geschichte der Gegenpartei, nur nach Wörtern anderer: 80 %),
  und alles Vergleichbare (Gegenpartei: alles, genau dieser Betrag, ein Wort des Zwecks, dieselbe Seite der
  Betragsgrenze; ein Wort anderer Gegenparteien) gibt der gesetzten unter 10 % ((k + 0,5) / (n + 1): keiner von 5, einer von 15, zwei
  von 25); nicht, wo der Name der Kategorie passt oder eine Umbuchung ihre Gegenbuchung hat. Ändern ersetzt die Kategorie in
  MoneyMoney nach Rückfrage (wie überall), „Passt so“ nimmt den Umsatz heraus, solange er sie behält; nichts von selbst.
  (umgesetzt in 3.17.114)
- **Auffällig: klar, wofür man sich entscheidet** (Nutzer, 2026-11-28): Bei „Passt so“ und „Ändern“ war nicht erkennbar, ob Kontors
  Vorschlag übernommen wird, ob man ihn ändert, ob die eigene Kategorie passt oder ob man sie ändert. Gewünscht: klar erkennbar, was
  jetzt gilt, was Kontor vorschlägt und wofür man sich entscheidet, auch mit eigener Anpassung – möglichst simpel, nicht aufgebläht.
  Umgesetzt: „Deine Kategorie → Kontors Vorschlag“ nebeneinander, und jeder Knopf nennt die Kategorie, die danach gilt:
  „„Vorschlag“ übernehmen“ (deine ersetzt Kontor in MoneyMoney nach Rückfrage), „„Deine“ behalten“ (nichts in MoneyMoney, aus der
  Liste), „Andere …“ (Feld erst auf Klick). Abgelöst: Feld mit Kontors Vorschlag, „Ändern“ und „Passt so“. (umgesetzt in 3.17.120)
- **Auffällig: jede Kategorie einmal, ihr Knopf daneben** (Nutzer, 2026-12-11): Die Kategorie stand doppelt – klein oben und im
  Knopf, dort abgeschnitten. Gewünscht: eine Zeile „Deine Kategorie“ mit „Behalten“ daneben, darunter „Kontors Vorschlag“ mit
  „Übernehmen“ – so ist klar, dass man entweder nichts ändert oder überschreibt; die Wahrscheinlichkeit ist ihm weniger wichtig,
  „Andere …“ möglichst nicht als eigene Zeile. Umgesetzt: zwei Zeilen in einem Raster (Knöpfe untereinander, gleich breit, nichts
  abgeschnitten), „passt kaum“ bzw. die Stufe als Marke neben der Kategorie, „Andere …“ neben „Übernehmen“ (öffnet erst auf Klick
  eine dritte Zeile mit Feld); am iPhone die Bezeichnung darüber. Abgelöst: Knöpfe mit dem Namen der Kategorie. (umgesetzt in 3.18.7)
- **Auffällig: Prozent statt „passt kaum“, ein Raster für die Seite** (Nutzer, 2026-12-11): Die rote Marke „passt kaum“ stand bei
  jedem Eintrag gleich und sagte nichts (jeder Eintrag hier passt kaum). Gewünscht: weglassen, an ihrer Stelle die Prozentzahl aus
  dem Tooltip – auch beim Vorschlag die Passgenauigkeit in Prozent, damit beides in eine Spalte passt. Umgesetzt: je Zeile die
  Prozentzahl in der Farbe ihrer Stufe (deine immer unter 10 %, also rot), die Stufe als Wort nur noch im Tooltip; ein Raster für
  alle Karten, Kategorien, Prozente und Knöpfe seitenweit in einer Linie. (umgesetzt in 3.18.16)
- **Kategorisieren: die Kopfzeile jeder Gruppe im Raster** (Nutzer, 2026-12-12): Anzahl, Betrag und „Umsätze“ standen je nach
  Länge von Name und Konten an anderer Stelle. Gewünscht: rasterausgerichtet, Anzahl, Betrag und „Umsätze“ rechts oben – unter Offen
  und Auffällig. Umgesetzt: links Name, Konten und IBAN, rechts Zeitraum (nur Offen), Anzahl, Summe und „Umsätze“ je in einer
  Spalte für alle Gruppen, „Umsätze“ am rechten Rand; im schmalen Fenster die Konten unter dem Namen, am iPhone Name, Anzahl und
  Summe in der ersten Zeile, „Umsätze“ darunter rechts. (umgesetzt in 3.18.32)
- **Auffällig: Knopf und Prozent vor der Kategorie** (Nutzer, 2026-12-12): Bei langen Kategorien war der Abstand zwischen einer
  kurzen Kategorie und Knopf und Prozentzahl dahinter sehr breit. Gewünscht: den Knopf nach links vor die Kategorie oder die
  Verbindung anders klarer. Umgesetzt: Bezeichnung | Knopf | Prozent | Kategorie – die Prozente bleiben eine Spalte (3.18.16),
  die Kategorie beginnt direkt dahinter; „Andere …“ hinter Kontors Vorschlag statt neben „Übernehmen“ (dort ließe es in der Zeile
  „Deine Kategorie“ eine Lücke), weiter in derselben Zeile; das Feld „Andere Kategorie“ unter den Knöpfen. Löst 3.18.7 („Andere …“
  neben „Übernehmen“) ab. (umgesetzt in 3.18.32)
- **Auffällig: zusammengefasst nur, was gleich ist; „Behalten“ blendet aus** (Nutzer, 2026-12-14): Ein Kino und eine Gastronomie,
  die über denselben Zahlungsdienst abrechnen (gleiche IBAN), standen in einer Gruppe; nach „Behalten“ verschwand die Zeile
  schlagartig. Gewünscht: nur zusammenfassen, wenn wirklich alles gleich ist; die Zeile über etwa eine halbe Sekunde ausblenden, erst
  rund 400 ms später rückt die darunter nach. Umgesetzt: eine Gruppe nur bei gleicher IBAN und gleichem Namen (wie Kontor Namen
  vergleicht; ohne Namen der Anfang des Zwecks), dazu Kategorie, Vorschlag und Währung – nie die IBAN allein; 0,5 s Ausblenden,
  0,4 s Nachrücken (bei „Bewegung reduzieren“ sofort), die übrige Seite wird nicht neu gezeichnet. (umgesetzt in 3.18.85)
- **Auffällig: ein Umsatz im Detail** (Nutzer, 2026-12-18): Die Umsätze einer Gruppe waren zu sehen, aber nicht im Detail.
  Gewünscht: ein Klick auf einen Umsatz öffnet die Detailansicht wie unter Umsätze & Belege. Umgesetzt: dasselbe Seitenfenster
  (Zweck, Kategorie, alles von MoneyMoney, Belege), dieselbe Zeile schließt es, eine andere zeigt sie an seiner Stelle, Enter wie der
  Klick; ebenso unter Offen (gleiche Tabelle; die Zelle des Hakens bleibt der Haken). (umgesetzt in 3.18.241)
- **Übertragung nach MoneyMoney: Warteschlange, im Hintergrund, nie über Geändertes** (Nutzer, 2026-12-14): „Übernehmen“ unter
  Auffällig ging nur bei laufendem MoneyMoney und dauerte dann lange. Gewünscht, allgemein für alles, was nach MoneyMoney übertragen
  wird: auch bei geschlossenem MoneyMoney – dann später übertragen; mehrere Änderungen desselben Datensatzes vor der Übertragung:
  es zählt die neueste, vorher die Rückfrage „in MoneyMoney steht X, vorgesehen ist Y – wirklich überschreiben?“; hat sich in
  MoneyMoney inzwischen etwas geändert, wird nichts überschrieben – vor jeder Änderung prüfen, ob MoneyMoney noch dem Stand
  entspricht, den Kontor sich gemerkt hat, sonst Konfliktlösung; im Hintergrund schreiben, die Zeile sofort mit sanftem Ausblenden
  weg, die Auswertung im Hintergrund, flüssig weiterarbeiten; unter Auffällig keine Rückfrage zum Ersetzen (dafür ist der Reiter
  da), außer es kam zu einem Konflikt; was noch aussteht, unter „Eingetragen“ als „ausstehend“ sehen (kein eigener Reiter); die
  Zahl am Reiter „Eingetragen“ hat keinen Mehrwert – weg. Umgesetzt für Kategorien (Zuordnen, Auffällig, Konflikte, Rückgängig):
  Jede Änderung wartet in Kontor mit dem, was MoneyMoney beim Entscheiden zeigte, zählt sofort, und ein Schreiber im Hintergrund
  trägt sie ein, sobald MoneyMoney gefragt werden kann (danach alle 2 Minuten, solange es läuft, und bei jedem Abgleich) – nur über
  genau diesen Stand oder Kontors eigenen Eintrag, sonst ein Konflikt; Ausstehendes lässt sich unter „Eingetragen“ verwerfen. Die
  Karte des Assistenten schreibt weiter vor ihrer Antwort. (umgesetzt in 3.18.99)
  Die Buchung von Hand ebenso: Bei geschlossenem oder gesperrtem MoneyMoney wartet sie als „ausstehend“ (über den Umsätzen und unter
  Eingetragen), lässt sich verwerfen und wird genau einmal gebucht, sobald es läuft. Selbst entschieden: Steht dort inzwischen eine
  Buchung mit demselben Tag und Betrag in diesem Konto (auch anders benannt), bucht Kontor nicht und sagt es – lieber einmal
  nachfragen als doppelt; bis zur Buchung zählt sie in keinem Saldo (Kontor zeigt Kontostände nur, wie MoneyMoney sie hat); in
  Sicherungen steht sie nie. (umgesetzt in 3.18.307)
- **„sehr wahrscheinlich“ statt „sicher“** (Nutzer, 2026-11-28): Die oberste Stufe der Vorschläge hieß „sicher“ – irreführend, auch ein
  solcher Vorschlag kann falsch sein; es ist Kontors Einschätzung, die man nicht überbewerten soll. Umgesetzt: Stufen „sehr
  wahrscheinlich“ (ab 80 %), „wahrscheinlich“ (ab 60 %), „unsicher“; der Tooltip sagt „stimmt nach Kontors Erfahrung zu etwa P %“, der
  Sammelknopf heißt „Sehr wahrscheinliche übernehmen“ (im Filter „Wahrscheinlich“: „Wahrscheinliche übernehmen“). Der Assistent liest
  „very likely / likely / unsure“. (umgesetzt in 3.17.125)
- **Je Stufe ein Wort** (Nutzer, 2026-11-28): nicht „sehr wahrscheinlich“, sondern jeweils nur ein Wort. Umgesetzt: „wahrscheinlich“ (grün, ab
  80 %), „möglich“ (gelb, ab 60 %), „unsicher“ (rot); Sammelknopf „Wahrscheinliche übernehmen“, im Filter „Möglich“: „Mögliche
  übernehmen“; der Assistent liest „likely / possible / unsure“. Abgelöst: „sehr wahrscheinlich / wahrscheinlich“ (3.17.125).
  (umgesetzt in 3.17.129)
- **Dieselbe Datei im Assistenten nur einmal** (Nutzer, 2026-11-27): Wird eine Datei noch einmal angehängt (Byte für Byte gleich),
  erkennt Kontor sie – als Optimierung. Umsetzung: einmal im Arbeitsspeicher, was schon gelesen ist (Text, Tabellen, Seitenbilder),
  wird nicht neu gelesen; in derselben Unterhaltung ist sie dieselbe Datei wie vorher (gleiche Kennung für das Modell), in einer
  anderen eine eigene (Dateien bleiben je Unterhaltung getrennt). Gespeichert wird weiterhin nichts. (umgesetzt in 3.17.117)
- **Kein „?“ neben „Monate / Jahre“** (Nutzer, 2026-11-28): Das Fragezeichen hinter dem Umschalter (Bilanz, Cashflow, Planung)
  bringt keinen Mehrwert – die Knöpfe haben ihre Tooltips. Nicht wieder anbringen. (umgesetzt in 3.17.119) Danach (Nutzer, 2026-11-28):
  Ein Abschnitt der Hilfe nur für die Schalter lohnt keinen eigenen Einstieg, und die „?“ an den Seitentiteln führen zum Abschnitt
  ihrer Seite, nicht dorthin. Daher „Tabellen, Schalter und Excel“ aufgelöst: Allgemeines (Monate/Jahre, blass und schraffiert,
  ‹ ab 2025 ›, Leere Zeilen, Excel, Rechtsklick) steht unter Übersicht neben „Hilfe auf jeder Seite“ und „Drucken“, der Schalter
  „Plan“ und der Blick beim Öffnen beim Cashflow; ▸, Auge und „inflationsbereinigt“ standen schon bei Bilanz und Planung. (umgesetzt in 3.17.121)
- **Zeit unter jeder Antwort des Assistenten** (Nutzer, 2026-11-28): Weil das Nachdenken teils sehr lange dauert, steht unter jeder
  Antwort zuerst Datum und Uhrzeit, dann die Dauer, dann die übrigen Angaben (nachgedacht, Abfragen, Token/s). Umsetzung: der
  Zeitpunkt, als die Antwort fertig war („heute 14:32“, „gestern …“, älter mit Datum – wie sonst in Kontor); die Dauer vom Absenden
  bis zur fertigen Antwort, ohne die Zeit, in der eine Karte auf den Klick wartet (die gehört dem Nutzer, nicht dem Modell); früher
  gespeicherte Antworten zeigen keinen Zeitpunkt – nichts wird nachträglich erfunden. (umgesetzt in 3.17.123)
- **Auslastung des Assistenten: richtig oder gar nicht** (Nutzer, 2026-11-28): Die Prozessoranzeige unter Einstellungen →
  KI-Assistent stand immer auf 0 % (eine Momentaufnahme von `ps` beim Laden der Seite, wenn das Modell ruht; dazu rechnet es auf dem
  Mac vor allem auf dem Grafikchip, der fehlte). Gewünscht: korrekte Werte, gern als Live-Verlauf von Prozessor, Grafikchip und
  Arbeitsspeicher – aber nur, solange man die Stelle sieht, ohne nennenswerten Verbrauch und ohne das Modell zu bremsen; ginge das
  nicht, lieber weglassen (die Aktivitätsanzeige des Macs zeigt es ohnehin). Umgesetzt: „Auslastung“ unter Betrieb, drei Verläufe
  über zwei Minuten, gemessen nur auf Anfrage der offenen Seite alle zwei Sekunden (nicht im Bild, Fenster im Dock oder verdeckt: nichts), höchstens
  einmal je Sekunde gleich wer fragt; Prozessor aus der CPU-Zeit zwischen zwei Messungen als Anteil aller Kerne, Grafikchip als
  Auslastung des ganzen Chips (einen Anteil je Programm hielte macOS ohne Administratorrechte nur in undokumentierten Werten bereit),
  Arbeitsspeicher der Modellprozesse. Kein Messen im Hintergrund, keine Historie auf dem Mac. Im Assistenten selbst vorerst nicht
  (dort steht unter jeder Antwort ihr Tempo). Die Update-Prüfung fragt beim Update darauf einmal nach der Freigabe: `ioreg` ist ein
  neues Programm (Apples, nur lesend, feste Frage), dazu der geänderte `ps`-Aufruf. (umgesetzt in 3.17.127)
- **Farbschemata neben Hell und Dunkel** (Nutzer, 2026-11-28): Zusätzlich wählbare Farbschemata für einen modernen, cleanen Look –
  zwei Grundfarben und eine Akzentfarbe, passend zu Kontor, nicht ans bisherige Logo gebunden; Hell und Dunkel als Standard bleiben.
  Umgesetzt (Begründung in `docs/rules/ui.md#farbschemata`): Erscheinungsbild (Dunkel/Hell/System) und Farbschema sind zwei
  Einstellungen, je Gerät; jedes Schema gibt es hell und dunkel – die Grundfarben tauschen die Rollen. Neutral (bisher, Standard),
  Kobalt (Nachtblau, Eisweiß, Kobaltblau), Messing (Marineblau, Creme, Messing), Signal (Mattschwarz, Graphit, Signalgelb), Violett
  (Waldgrün, Beige, Violett). Grundflächen nur getönt, die Farben der Grafiken, Plus/Minus und Warnungen bleiben; die Akzentfarbe nur
  an Schaltflächen, Auswahl, Schaltern und Markierungen. Bewusst nicht: Rot, Koralle oder Orange als Akzent (heißt in Kontor Minus,
  Warnung), Limette oder Grün (heißt Plus), kräftig gefärbte Grundflächen (die Grafiken wären schlechter lesbar). Gedruckt wird
  immer hell und neutral. (umgesetzt in 3.17.132)
  Danach (Nutzer, 2026-11-28): „Kreativer bist du nicht? Sexier und moderner geht nicht?“ – nur eingefärbte Flächen reichen nicht.
  Daher jedes Schema mit eigenem Auftritt: Licht aus zwei Ecken hinter der Seite, Seitenleiste und Kopfzeile als Glas, Karten der
  Übersicht und Grafiken als Glas mit beleuchteter Oberkante und Schatten im Ton des Schemas, Schaltflächen im Verlauf des Akzents
  (Kobalt → Cyan, Champagner → Messing, Gelb, Violett → Orchidee), die gewählte Seite im Menü vom Akzent beleuchtet, eigene Ecken
  (Signal kantig, Violett rund), eigene Schrift für Titel und große Zahlen (Messing: Serifenschrift New York; Signal: technische
  Ziffern), die Linie des Nettovermögens in der Farbe des Schemas. Hell bei Messing: Seitenleiste marineblau neben Creme (beide
  Grundfarben auf einen Blick); hell bei Signal: die gewählte Seite gelb markiert. Weiter bewusst nicht: Plus/Minus und die Farben
  der Positionen ändern sich nicht (Bedeutung und Wiedererkennen über alle Grafiken). Neutral bleibt unverändert. (umgesetzt in 3.17.139)
  Danach (Nutzer, 2026-11-28): (1) Positionsfarben je Schema – ja; nur Neutral behält seine bisherigen (Plus/Minus bleiben grün/rot
  in jedem Schema – Empfehlung, angenommen). (2) Rot-Grün-Schwäche ist kein Kriterium („für uns nicht wichtig“) – geprüft wird
  Unterscheidbarkeit bei normalem Sehen und Kontrast zum Grund, je nicht schlechter als Neutral. (3) Die Kopfzeile war vor dem Licht
  als Band abgesetzt – jetzt ohne eigene Grundfarbe, nur Glas. (4) Eine eigene Schrift je Schema gilt auf allen Seiten, nicht nur in
  der Kopfzeile: Titel, Überschriften, Kartentitel und große Zahlen (Fließtext und Tabellen bleiben in der Systemschrift). (5) Es ist
  ein Finanztool – Vermögensaufbau, Geld, Erfolg, Reichtum: die Schemata sollen Mächtiges, Erfolgreiches ausstrahlen, nichts
  Spielerisches. Daher Verläufe nur innerhalb eines Farbtons (Metall statt Farbwechsel wie Kobalt → Cyan oder Violett → Orchidee),
  Licht gedämpft, Ecken fester. (6) Mindestens ein Schema im Old-Money-Stil: Messing ist es jetzt konsequent (Marineblau, Creme,
  Messing; Flächen deckend wie Papier, feine goldene Haarlinie um jede Karte, Serifenschrift, Titel halbfett, gesperrte Kleinschrift),
  und **Violett ist durch „Wald“ ersetzt** (British Racing Green, Elfenbein, Cognac-Leder – Old Money vom Landsitz; hell mit
  grüner Seitenleiste neben Elfenbein). Grund: Violett war das schwächste Schema für einen Finanzauftritt (wirkte verspielt), zwei
  Old-Money-Welten – Stadt/Privatbank und Landsitz/Club – decken den Wunsch besser ab. (umgesetzt in 3.17.144)
  Danach (Nutzer, 2026-11-28): (1) Neben Wald fehlte ihm immer noch ein echtes Old-Money-Schema, das sehr hochwertig und wertvoll
  wirkt – ohne weichen Farbübergang. Neu daher **Bordeaux** (Bordeaux/Ochsenblut, Elfenbein, Gold; das dritte klassische
  Old-Money-Motiv neben Privatbank und Landsitz: der Club): ganz matt wie Papier und Leder – kein Licht hinter der Seite, kein Glas,
  keine Verläufe, Schaltflächen in einer Farbe; goldene Doppellinie um die Karten (wie ein Schmucketui), Baskerville, fast eckige
  Ecken; hell mit Seitenleiste in Ochsenblut. Messing bleibt daneben (nichts weggenommen). Bewusst nicht: kräftiges Weinrot als
  Akzent (heißt Minus) – hell gedecktes Ochsenblut, dunkel Gold; die Auswahl steingrau statt rosa (sähe aus wie ein Fehler).
  (2) Unter dem Seitentitel stand eine Kante: die Kopfzeile färbte das Licht hinter sich (`saturate()`) und begann 24 px neben der
  Seitenleiste – jetzt in Ruhe ganz durchsichtig, Glas erst, wenn die Seite darunter scrollt, dann über die volle Breite. (3) Bei den
  Schemata mit Licht waren Stufen im Verlauf zu sehen (Safari dithert 8-Bit-Verläufe nicht, Chrome schon): ein feines Rauschen
  darüber löst sie auf. (umgesetzt in 3.17.148)
  Danach (Nutzer, 2026-11-29): (1) Schrift: eine eigene Schrift je Schema nur, wenn sie überall gilt – auch in Tabellen, Diagrammen,
  jeder Zahl –, sonst gar nicht; Serifen in Titeln neben Tabellen in der Systemschrift wirkten halbherzig, die Schrift von Messing
  gefiel ihm nicht. Daher alle Schemata in der Systemschrift (Messing, Wald, Bordeaux ohne Serifen, Signal ohne technische Ziffern).
  Bewusst nicht Serifen überall: kleine x-Höhe und oft keine Ziffern gleicher Breite – dichte Zahlentabellen würden schlechter lesbar
  (Kontor bleibt technisch und funktional). (2) Bordeaux: Tabellen und Grafiken wirkten doppelt umrandet – jetzt eine einzige
  Haarlinie; die Kante links an der gewählten Seite im Menü statt eines Rahmens gefiel ihm – gilt jetzt in allen Old-Money-Schemata.
  Die Farben von Bordeaux gefielen ihm nicht; es bleibt vorerst (nichts weggenommen). (3) Ihm fehlte Auswahl bei den schlichten,
  farbloseren Schemata (bisher Neutral, dazu die modernen Kobalt und Signal): neu **Onyx** (warmes Schwarz, Elfenbein, Champagner)
  und **Flanell** (Anthrazit, Kreideweiß, Platin) – Old-Money-Dunkelmodus mit Family-Office-Ausstrahlung, etwas majestätisch, nicht
  drüber: matt wie Bordeaux (kein Licht, kein Glas, keine Verläufe), feine Haarlinie im Metall des Schemas, Schaltflächen im Metall,
  hell mit Seitenleiste in der dunklen Grundfarbe; in der Auswahl gleich nach Neutral. (4) In Safari blitzte das Glas der Kopfzeile
  auf Seiten, die nicht scrollen, kurz auf (Safari federt nach): es zählt nur, was scrollen kann. (umgesetzt in 3.17.149)
  Danach (Nutzer, 2026-11-29): (1) In der Auswahl Flanell vor Onyx, gleich nach Neutral – Flanell ähnelt Neutral am ehesten.
  (2) Onyx soll sich stärker von Flanell abheben, etwa in der Seitenleiste: die geschwungene Kante der gewählten Seite, die Bordeaux
  zuerst hatte (3.17.148), gefiel ihm – in Onyx wieder so (Flanell behält die gerade); Abschnittstitel der Seitenleiste in Champagner.
  (3) Die Linie zwischen Seitenleiste und Hauptbereich war in Onyx dunkel zu hell und biss sich mit dem Hintergrund: jetzt
  schwächer und an beiden Enden auslaufend. Die Farben von Onyx gefallen ihm, bleiben. (umgesetzt in 3.17.154)
  Danach (Nutzer, 2026-12-13): Der Seitentitel ist in jedem Schema gleich groß – Neutral hatte 22 px, die Schemata 24 px (am iPhone
  19 statt 24 px); ihm gefiel Neutrals Größe eher, die der Schemata war noch in Ordnung. Daher dazwischen, näher an Neutral: 22,5 px
  am Mac, 19,5 px am iPhone. (umgesetzt in 3.18.60)
- **Nachtlauf: Rot nicht nach Neufund und Rückschritt trennen: abgelehnt** (Nutzer, 2026-11-28): Der Nachtlauf bleibt rot, sobald
  irgendein Fall fehlschlägt – ob ein früher behobener wieder kaputt ist oder ein neuer Zufallsfall etwas findet. Grund: Die Tests
  sollen Fehler finden, alt oder neu spielt keine Rolle; eine getrennte Farbe hat keinen Mehrwert (nur falls sie ganz einfach
  wäre – ist sie nicht: GitHub kennt je Lauf nur grün oder rot). Nicht wieder vorschlagen.
- **Testwelten ausbauen: Sonderfälle, Reihenfolgen, Einstellungen, Assistent, Bedienstandards** (Nutzer, 2026-11-28): Der
  Schwerpunkt der Tests liegt darauf, Fehler zu finden. Die Rechenlogik soll mit möglichst vielen verschiedenen Fällen laufen –
  der Normalfall in vielen Szenarien und in verschiedenen Reihenfolgen der Bearbeitung, und ausdrücklich die Sonderfälle, die
  relevant werden könnten (seine Beispiele, nicht abschließend: ein Konto mal positiv, mal negativ; länger auf null; neue und
  geschlossene Konten; gar keine Konten oder Kategorien; sehr viele Bereiche; sehr viel oder gar nichts zu kategorisieren).
  Auch Einstellungen und der KI-Assistent sollen getestet werden, soweit möglich. Die Bedienung soll sich an üblichen Standards
  orientieren (Programmier- und UX-Standards: Kontor bedient sich nicht wesentlich anders als andere Apps) – dafür soll es Tests
  geben. Stand und Offenes: „Testwelt ausbauen“ unten. (Sonderfälle der Datenwelten: umgesetzt in 3.17.134)
- **Bedienung nach Apples Richtlinien und üblichen Standards – was abweicht, wird umgebaut, ohne Rückfrage** (Nutzer, 2026-11-28):
  Auf die Frage, ob zu kleine Tippflächen und nicht per Tastatur erreichbare Tabellenzellen umgebaut werden sollen: Das ist keine
  Entscheidung, die er treffen muss – alles soll nach Apples Richtlinien (Human Interface Guidelines) und den sonstigen Standards
  (WCAG) sauber funktionieren; wo das nicht der Fall ist, wird umgebaut. Künftig also nicht fragen, sondern messen, umbauen und
  als Prüfung im Rundgang festhalten. Stand: „Testwelt ausbauen“ unten.
  (Fokus, Esc/Enter und weniger Bewegung: umgesetzt in 3.18.314)
- **Apples Richtlinien nicht zu streng – Kontor bleibt technisch und funktional** (Nutzer, 2026-11-28, schränkt den Punkt darüber
  ein): „Ich würde mich dann doch nicht zu stark an Apple Guidelines orientieren, es sollte schließlich schon noch technisch und
  funktional bleiben.“ Anlass war ein missverständlicher Satz des Chats („was ein Klick in einer Tabelle öffnet, öffnet jetzt auch
  die Tastatur“ – gemeint war die Bedienung mit der Tastatur am Mac, nicht die Bildschirmtastatur; am iPhone ändert sie nichts).
  Was daraus folgt (Lesart des Chats, dem Nutzer so gesagt): Standards gelten, wo sie nichts an Dichte und Funktion kosten – Namen
  für VoiceOver, Bedienung mit der Tastatur, Kontrast. Kein Umbau, der Kontor am iPhone lockerer macht: Tabellenzeilen werden
  nicht höher, Formulare nicht weiter, nur damit jede Tippfläche 44 pt erreicht – die Liste `SMALL_TAPS` muss nicht leer werden
  (die Liste entfiel mit „Keine 44 pt am iPhone“, 3.17.170).
  In Texten für den Nutzer „mit der Tastatur bedienen“ sagen, nie „die Tastatur öffnen“.
- **Update mit Funden ohne zweite Frage** (Nutzer, 2026-11-28): Kein Pop-up „mit den gezeigten Funden installieren?“ mehr nach
  „Freigeben und installieren“ – die Funde stehen auf der Seite, der Klick ist die Freigabe. Grund: die Nachfrage verschreckt und
  lässt einen Fehler vermuten. (umgesetzt in 3.17.138)
- **Konflikte beim Kategorisieren erkennen und in Kontor lösen** (Nutzer, 2026-11-28): Hat er einen Umsatz in MoneyMoney schon
  kategorisiert und ordnet ihn dann in Kontor mit dem alten Stand zu (oder ändert eine auffällige Kategorie), muss Kontor den
  Konflikt erkennen und ihn in Kontor lösen lassen. Ausnahme: Was Kontor von sich aus kategorisiert, verliert immer gegen seinen
  Eingriff von Hand in MoneyMoney. Umgesetzt: Am Mac fragte Kontor schon vorher nach (frisch gelesen, ersetzt nur nach Rückfrage);
  neu sind Zuordnungen, die auf MoneyMoney warteten (nicht erreichbar) und beim Abgleich auf eine inzwischen gesetzte andere Kategorie treffen – statt
  sie still zu verwerfen, stehen sie unter Kategorisieren → Konflikte (MoneyMoney behalten / meine eintragen). Die Karte des
  Assistenten zählt als „von sich aus“: dort gilt MoneyMoneys Kategorie ohne Konflikt. (umgesetzt in 3.17.146)
- **Aufbau des Repositorys** (Nutzer, 2026-11-30): Die Hauptebene kompakt, alles nach Zusammenhang in Unterordnern. Umgesetzt:
  die Teile in `src/<bereich>/` (server, finance, moneymoney, assistant, documents, access, update, macapp), importiert weiter
  unter ihrem Namen (`kontor.sources`); oben nur `kontor.py` (Start und launchd), `install.sh`, `Uninstall.command`, `VERSION` und
  die Texte. Nicht rückwärtskompatibel – er installiert neu (`install.sh`): die Prüfung der alten Version kennt die verschobenen
  Teile nicht und meldete über die Update-Seite rund 2400 Funde (eine Brückenversion, die sie zuordnet, wäre viel Aufwand für
  einen Umzug, den er ohnehin mit Neuinstallation macht). (umgesetzt in 3.17.167)
- **Keine 44 pt am iPhone** (Nutzer, 2026-12-01, auf die Frage, ob die 44 pt aus 3.17.143 bleiben): nein – Felder, Menüs,
  Knöpfe, Reiter- und Bereichsleiste und Haken haben am iPhone dieselbe Größe wie am Mac, damit man möglichst viel erkennt. Das
  iPhone hat er noch nicht angesehen; er sieht es sich später an und sagt dann, was sich ändern soll. Zurückgenommen: der Abschnitt
  „touch“ in `web/app.css` und die Prüfung der Tippflächen im Rundgang (`TAPS`, `SMALL_TAPS` in `tests/test_tour.py`).
  (umgesetzt in 3.17.170)
- **Regeln ohne Herkunft und Datum, `CLAUDE.md` schlank** (Nutzer, 2026-12-01): In `CLAUDE.md`, `docs/rules/` und den Skills steht
  nur die Regel und, wo er etwas erklärt, ihr Grund – „Nutzer, Datum“ ist dort überflüssig, es gilt ohnehin alles. Hier unter
  „Entschieden“ bleiben Herkunft und Datum (Empfehlung des Chats, angenommen mit der Umsetzung): die Zeit sagt, welche von zwei
  Entscheidungen gilt, „Nutzer“, was kein Chat von sich aus ändert. `CLAUDE.md` liest jeder Schritt jedes Chats mit, deshalb dort
  nur, was jeder Chat braucht; Nachschlagewerk (Tabelle der Teile, Einzelheiten der Bedienelemente) in `docs/rules/`. Dazu vor
  3.18.0 aufgeräumt: toter Code, ungenutzte Texte und CSS, Erledigtes und Doppeltes im Fahrplan. Übergangscode für ältere Daten
  bleibt (Sicherungen ab 3.17.0 werden angenommen; Skill `major`, „Aufräumen“). (umgesetzt in 3.17.171)
- **Jeder neue Weg nach außen fällt der Prüfung vor dem Update auf – auch über den abgeschirmten Leser** (Nutzer, 2026-12-01): Er
  geht davon aus, dass jeder Weg nach außen protokolliert und jeder neue bei der Update-Prüfung gemeldet wird. Die Lücke (seit
  3.17.113 bekannt): Der Leser der Internetsuche bekommt Adresse und Hosts in seiner Anfrage, die Prüfung hielt sie für bloß
  Mitgegebenes – ein neuer Aufrufer, etwa ein Abruf im Hintergrund ohne Karte und ohne Eintrag ins Protokoll, war kein Fund.
  Freigaben im Chat und die Abschirmung betreffen nur den Assistenten zur Laufzeit, nicht neuen Code. Jetzt: Der Leser darf nur
  an seinen Toren gefragt werden (Assistent, Preisindex), jedes Tor wird als Ganzes geprüft; überall sonst ist er ein neuer Weg
  nach außen. (umgesetzt in 3.17.172)
- **Zufallsfolgen und jeder Wert jeder Einstellung im Nachtlauf** (Nutzer, 2026-12-01): Zufallsfolgen von Bearbeitungen
  (zuordnen, zurücknehmen, Regeln, Bereiche, Einstellungen, dazwischen Abgleiche mit MoneyMoney) und jeder Wert jeder
  Einstellung, gültig wie ungültig, sehr umfangreich und mit Fällen, die eigentlich keinen Sinn ergeben und die man sich nicht
  ausdenken würde – nach jedem Schritt muss alles stimmig sein, nie ein Absturz oder Fehler des Dienstes. Umfangreich nur im
  Nachtlauf (täglich), im Lauf je Version nur eine kleine Stichprobe.
- **Großer Versionssprung erst nach grünem Nachtlauf des neuesten Stands** (Nutzer, 2026-12-01): Ist der letzte Nachtlauf grün und
  gab es seither keine neuere Version, gilt er. Sonst wird er angestoßen, wenn gerade keiner läuft, und abgewartet; dann der Skill
  `major` wie vorgeschlagen (je Bereich ein unabhängiger Prüfer mit voller Kraft, Befunde beheben, jede Seite ansehen, englische
  Hilfe, README, Bilder, Highlights, Preisindex). (umgesetzt in 3.17.172)
- **Jede Internetverbindung im Protokoll, hervorgehoben** (Nutzer, 2026-12-01, auf die Frage, ob die Frage an Claude im Protokoll
  der Änderungen und Abrufe bleiben soll): „Sämtliche Internetverbindungen sollten im Protokoll/Log gesondert hervorgehoben werden
  und immer geloggt werden.“ Also: die Frage an Claude bleibt im verschlüsselten Protokoll des Assistenten (dort steht, was
  hinausging); dazu steht jede Verbindung ins Internet – Update-Prüfung und -Download, Git-Abruf eines Klons, llama.cpp, Modelle,
  Kontors eigenes Python, OpenFIGI, jede Suche und jeder Abruf des Assistenten, Frage an Claude, Preisindex, das Zertifikat, das
  Tailscale für den iPhone-Zugang bei Let's Encrypt holt – ausnahmslos, auch gescheitert (ein Download mit dem, was ankam, ein
  Abbruch als Fehler), als eigene Zeile in `kontor.log` (`netlog.py`, Name `kontor.net`): Methode, Host, wofür, Ergebnis, Größe
  (wo bekannt), Dauer. Nicht darunter: `xcode-select --install` – das lädt macOS selbst nach dem Klick im Dialog von Apple.
  Unter Protokoll farbig hinterlegt und mit „Internet“ allein zu sehen (aus der ganzen Datei). Nie, was gefragt oder gesendet wurde (Suchbegriffe, ISINs,
  Frage, Schlüssel) – `kontor.log` ist Klartext; einen Pfad nur bei festen, öffentlichen Adressen (GitHub, Hugging Face).
  `test_security.NothingGoesOut` hält fest, dass kein Aufruf nach außen daran vorbeigeht. (umgesetzt in 3.17.173)
- **Lokaler Zweig: nicht mehr erwähnen** (Nutzer, 2026-12-01): Chats sagten im Abschluss jedes Mal, dass der Zweig `claude/…` der
  Sitzung nicht gepusht wird – das weiß er; es steht nicht mehr in der Antwort (`CLAUDE.md`, Parallele Chats; Skill `release`).
  (umgesetzt in 3.17.174)
- **Keine Rückwärtskompatibilität vor 3.18.0** (Nutzer, 2026-12-01 – er setzt Kontor mit 3.18.0 ohnehin neu auf, samt Datenordner):
  Sicherungen, Pakete und Gespeichertes älterer Versionen müssen nicht mehr gelesen werden. Übergangscode für Gespeichertes ist
  entfernt, `core.FILE_FORMAT_SINCE` steht auf 3.18.0 (ältere Dateien lehnt Kontor mit klarer Meldung ab). Es bleibt, was Buchungen
  erkennt, die ältere Versionen in MoneyMoney geschrieben haben (`rules.py`, bis 3.16.99), und was Vergessenes, Zugangsdaten und
  Notiztexte in Gesprächen schützt. (umgesetzt in 3.18.0)
- **3.18.0 vor dem grünen Nachtlauf veröffentlicht** (Nutzer, 2026-12-01 – einmalig): Der Nachtlauf lief auf 3.17.187, demselben
  Code bis auf sieben englische Texte; die vorbereitete Hilfe, Bilder und Texte lagen nur in der Sitzung. Ein folgender Chat prüft
  den Nachtlauf und behebt Rotes als „fix nightly“. Die Regel im Skill `major` (erst Nachtlauf grün) bleibt.
- **Nachtlauf mit Angriffen und Zerstörungsversuchen** (Nutzer, 2026-12-11): Ein fast immer grüner Nachtlauf heißt, dass er zu
  wenig findet – kein Programm ist fehlerfrei. Er soll deutlich mehr Rand- und seltene Fälle, Sicherheitsprüfungen, Angriffe und
  Versuche prüfen, Kontor zu zerstören. Dafür ein eigener Job (`tests/test_attacks.py`): kaputte und doppeldeutige Anfragen,
  gefälschte Sitzungen, fremde Geräte, die Demo, feindliche Dateien (Zip-Bomben, XML mit Entitäten, kaputte Sicherungen),
  langsame und gleichzeitige Anfragen, beschädigte Dateien im Datenordner mit Neustart; danach muss alles beim Alten und stimmig
  sein, nichts darf nach außen gehen oder ein fremdes Programm starten. Dazu Namen wie `__proto__` und unsichtbare
  Unicode-Zeichen in den Datenwelten. Was er findet, wird behoben. (umgesetzt in 3.18.14)
- **„Zahlungsmittel“ statt „Bankguthaben“** (Nutzer, 2026-12-11): Die Position umfasst Bargeld, Giro, Tagesgeld und Kreditkarte –
  „Bankguthaben“ war fachlich zu eng (Bargeld, Kreditkartensaldo). „Zahlungsmittel“ wie in der Kapitalflussrechnung (IAS 7,
  DRS 21: Zahlungsmittel und -äquivalente, jederzeit fällige Bankschulden verrechnet); Englisch bleibt „Cash“. Abgelehnt:
  „Barvermögen“ (wörtlich nur Bargeld, im Alltag mal mit Wertpapieren; „…vermögen“ neben „Nettovermögen“ verwechselbar) und
  „Liquidität“ (kollidiert mit „Liquides Vermögen“ = Zahlungsmittel + Wertpapiere; Lehrbücher zählen marktgängige Wertpapiere
  teils zur Liquidität ersten Grades). (umgesetzt in 3.18.20)
- **Abruf in MoneyMoney nicht aus Kontor auslösen** (Nutzer, 2026-12-11): MoneyMoneys Skript-Schnittstelle kennt weder Abrufen
  noch Entsperren; der einzige Weg wäre Fernbedienung über die Mac-Freigabe „Bedienungshilfen“ – abgelehnt, zu unsicher (damit
  könnte Kontor jede App bedienen, auch Überweisungen absenden). Codes (SMS-TAN, App-Freigabe wie Trade Republic, Login-TAN wie
  ERGO) gibt er weiter in MoneyMoney ein, er ruft immer alle Konten ab. Stattdessen gleicht Kontor danach von selbst ab, ohne
  „Sync“: sofort, sobald jedes abgerufene Konto neu abgerufen ist, sonst 30 s nach dem letzten neuen Stand (statt 45 s – ein
  weiterer Abgleich danach ist in Ordnung), und sofort beim Wechsel zu Kontor am Mac. Bedingung: kein halber Stand – ändern sich
  Kontostände oder Abrufzeiten in MoneyMoney während des Lesens, verwirft Kontor das Gelesene und liest neu. (umgesetzt in 3.18.22)
- **Konten zusammenfassen statt „Vorgänger“** (Nutzer, 2026-12-11): Konten, die eigentlich eines sind (früher von Hand geführt,
  heute als Depot aus MoneyMoney; nach einem Bankwechsel neu angelegt; auch mehr als zwei), sollen als ein Konto erscheinen.
  Abgelehnt: eine Kette „Vorgänger“ – zu eng, es soll auch künftige, andere Gründe abdecken, Konten zusammenzuzählen. Entschieden:
  eine allgemeine Zusammenfassung unten unter Konten & Regeln → Konten (einfach anzulegen, zu ändern und ohne Nachteil wieder
  aufzulösen, die Kontentabelle bleibt unverändert), nur als Anzeige: eine Zeile mit der Summe der Stände in Bilanz, Grafiken und
  Excel-Export; ein Klick auf den Namen (mit Pfeil) klappt die Konten auf, die Werte behalten ihren Klick. Alte Konten werden auf
  0 ausgebucht; hat eines noch Stand, zählt es einfach mit. Umbuchungen zwischen den Konten bleiben stehen (sie heben sich auf) –
  ausgeblendet würden sie nur, wenn sicher immer alles erkannt würde. Name: eigener, sonst automatisch das neueste Konto mit Stand
  im gezeigten Zeitraum (für frühere Jahre also das von damals). Annahme des Chats: nur Konten desselben Bereichs und derselben
  Position werden zusammengezählt; Cashflow, Übersicht, Planung und Assistent bleiben je Konto, ebenso Umsätze & Belege (wie in
  MoneyMoney: jeder Umsatz gehört zu einem echten Konto – auf die Frage des Nutzers, ob das so ist). (umgesetzt in 3.18.23)
  Geändert (Nutzer, 2026-12-18 – „sollte nicht nur für die Bilanz gelten, sondern natürlich auch für Cashflow, Planung und so
  weiter“): Die Zusammenfassung gilt überall, wo Kontor Konten auswertet – insbesondere im Cashflow, ebenso in der Planung. In
  Umsätze & Belege bleibt die Kontenliste links wie in MoneyMoney; die Kontoauswahl im Filter dort zeigt aber die zusammengefassten
  Konten als eines. (Cashflow und Planung umgesetzt in 3.18.228; Kontoauswahl in Umsätze & Belege und Übersicht umgesetzt in 3.18.230)
- **Nachtlauf für jede Funktion, Tests nie löschen** (Nutzer, 2026-12-11): Jede neue oder geänderte Funktion braucht Tests im
  Nachtlauf, nicht nur feste Tests je Push – künftige Chats sollen das als Regel kennen. Tests werden nie einfach gelöscht, nur wenn
  absolut sicher ist, dass ein Test fehlerhaft war (es werden nur funktionierende Tests gebaut). Umgesetzt: Regel in `CLAUDE.md`
  (Prüfen) und `docs/rules/tests.md`, Skills `feature`/`release`; `release.py` lässt eine Änderung am Programm ohne neue Zeilen in
  einer Nachtlauf-Datei und einen verschwundenen Test nicht durch – Auswege nur mit Grund im Commit. (umgesetzt in 3.18.4)
- **MoneyMoney nur noch Datenquelle und für Überweisungen** (Nutzer, 2026-12-11): Was er heute in MoneyMoney ansieht und tut, soll
  Kontor können – Kontenliste mit Salden, Umsatzsuche, saubere Darstellung aller Umsätze mit allen Angaben, Buchungen von Hand –,
  unter denselben Sicherheitsregeln. In MoneyMoney bleiben, was Kontor nie tut: Überweisungen und Lastschriften, der Abruf bei den
  Banken, Kategorienbaum und Regeln, Ändern und Löschen von Buchungen. (Teil 1 umgesetzt in 3.18.4:
  Umsätze mit allen Angaben, Suche wie in MoneyMoney, Sortieren, alle Treffer, Summen; Teil 2 in 3.18.28: Kontenliste neben den
  Umsätzen, Saldo nach jedem Umsatz; Teil 3 in 3.18.29: Buchung von Hand in ein Offline-Konto, nach Klick und Rückfrage, genau einmal)
- **Kategorisieren: Filter übersichtlich** (Nutzer, 2026-12-11): Die Filter standen lose nebeneinander – Bereiche als Haken,
  Zeitraum mit Jahresknöpfen und zwei Datumsfeldern, „ab … €“, die Stufen –, darunter zwei Zeilen Kleingedrucktes: auf den ersten
  Blick unübersichtlich, am Mac wie am iPhone, und mit vielen Bereichen zu breit. Gewünscht: klar strukturiert, für wenige und viele
  Bereiche; Zeitraum, Stufen und Fortschrittsbalken bleiben; Ein- und Ausklappbares erlaubt; die vorhandenen Filter reichen.
  Umgesetzt: eine Leiste – Bereiche, Zeitraum und Mindestbetrag als Auswahlknöpfe, die zeigen, was gilt („Alle Bereiche“, „2 von 12
  Bereichen“, „2026“, „Ab 500 €“), ihre Wahl in einem Feld darunter (Bereiche als Liste, die bei vielen scrollt, mit „Alle
  auswählen“); daneben die Stufen; darunter eine Zeile mit Balken und „Wahrscheinliche übernehmen“. Selbst entschieden
  (zurückzunehmen auf Wunsch): die Zeile „N Umsätze ohne Kategorie in MoneyMoney, nach Gegenpartei“ und ihr „?“ entfallen – die Zahl
  steht im Reiter und im Balken (M − N), was in der Liste fehlt, in der Hilfe; keine neuen Filter. (umgesetzt in 3.18.11)
- **Betragsfilter von–bis, mit Ausgaben/Einnahmen** (Nutzer, 2026-12-13): Unter Kategorisieren gab es nur einen Mindestbetrag,
  unter Umsätze & Belege nur den Umschalter Alle/Ausgaben/Einnahmen. Gewünscht: ein aufklappbarer Betragsfilter auf beiden Seiten,
  mit unterer und oberer Grenze und dem Umschalter darin – wenig Platz, mehr Filter. Sein Vorschlag, Einnahmen als „Minimum 0“ und
  Ausgaben als „Maximum unter 0“ (Grenzen mit Vorzeichen) abzubilden, ist anders gelöst: die Richtung als eigener Umschalter, die
  Grenzen ohne Vorzeichen (beide eingeschlossen, leer: ohne Grenze, verkehrt herum: getauscht) – „Ausgaben ab 100 €“ hieße sonst
  „bis −100“, und Umschalter und Felder überschrieben sich gegenseitig. (umgesetzt in 3.18.68; abgelöst, siehe nächster Punkt)
- **Betragsfilter mit Vorzeichen; Betrag und „Ohne Beleg“ in die obere Zeile** (Nutzer, 2026-12-13): Der Betragsfilter soll auch
  negative Zahlen nehmen; „Ausgaben“ und „Einnahmen“ setzen nur die obere bzw. untere Grenze auf 0 – sein ursprünglicher Vorschlag,
  jetzt ausdrücklich entschieden. Umgesetzt auf beiden Seiten (derselbe Filter): Grenzen mit Vorzeichen, beide eingeschlossen;
  „Alle“ leert beide; liegt der Bereich ganz auf der anderen Seite von 0, spiegeln „Ausgaben“/„Einnahmen“ ihn (Einnahmen 50–200 →
  −200 bis −50), damit Umschalter und Felder sich nicht widersprechen; markiert ist die Seite von 0, auf der die Grenzen liegen; der
  Knopf nennt einen Bereich auf einer Seite ohne Vorzeichen („Ausgaben ab 100 €“ = bis −100). Ausgaben schließen 0,00 jetzt ein.
  „Nur Beträge ab N in beide Richtungen“ (früher der Mindestbetrag unter Kategorisieren) ist damit nicht mehr einstellbar.
  Unter Umsätze & Belege stehen Betrag und „Ohne Beleg“ in der Zeile der übrigen Filter, die Suche darunter; was bei schmalem
  Fenster nicht passt, steht neben der Suche (zwei Zeilen statt drei). (umgesetzt in 3.18.75)
- **Mauszeiger passt zur Aktion** (Nutzer, 2026-12-11): Über dem Seitentitel in der Mac-App stand der Textzeiger, ein Klick dort
  verschiebt aber das Fenster – der Zeiger soll zeigen, was ein Klick tut, nirgends etwas anderes versprechen. Im Streifen, der das
  Fenster verschiebt, daher der Pfeil wie über einer Titelleiste; Regeln für alle Zeiger: `docs/rules/ui.md`, „Bedienung“. (umgesetzt in 3.18.12)
- **Kein zweiter Weg in denselben Hilfe-Abschnitt** (Nutzer, 2026-12-11): Der Hinweis oben unter Konten & Regeln → Konten fällt weg –
  sein Link führte wohin schon das „?“ am Seitentitel führt; „gestrichelt = Vorschlag, durchgezogen = deine Wahl“ steht nur noch
  ganz klein am Ende der Seite (und in der Hilfe). Ebenso auf „Bereiche“ der Link im Hinweis. Regel: `docs/rules/ui.md`, „Hilfe“.
  (umgesetzt in 3.18.26)
- **Beträge nur abkürzen, wo es Platz spart** (Nutzer, 2026-12-12): Im Gesamtcashflow stand ab 100T Gesamtgröße jeder Betrag in
  Tausend, auch kleine – „0,4T“ statt 420 ist länger und sagt weniger. Abgekürzt wird nur, wo es Platz spart: unter 1.000 € immer
  ganz, ab 1.000 in Tausend („1T“ statt 1.020, „1,1T“ statt 1.111). (umgesetzt in 3.18.35)
- **Umsätze & Belege: Kontenliste, Filter, Kontostand-Diagramm** (Nutzer, 2026-12-12): Die Kontenliste links soll sich mit der
  Maus breiter und schmaler ziehen und ausblenden lassen (damit Namen ganz lesbar werden), möglichst weich und ohne viele Knöpfe;
  die Filter überarbeitet, gut aussehend und leicht verständlich, angelehnt an Kategorisieren (besonders Jahr/Zeitraum); dazu ein
  Diagramm der taggenauen Kontostände wie in MoneyMoney, standardmäßig sichtbar, ausblendbar. Umgesetzt: der rechte Rand der Liste
  ist der Griff (ganz nach links gezogen: ausgeblendet; Klick holt sie zurück, Doppelklick oder Enter blendet aus und ein); zwei
  feste Filterzeilen mit Zeitraum und Kategorien als Auswahlknöpfe wie unter Kategorisieren; Diagramm über der Liste. Selbst
  entschieden (zurückzunehmen auf Wunsch): das Diagramm folgt Bereich, Konto und Zeitraum, nicht Suche, Kategorien und Richtung (ein
  Kontostand ist die Summe aller Buchungen); Depots, Konten mit Verlauf aus Kontoständen und Konten in einer anderen Währung als die
  übrigen bleiben draußen und werden genannt – nie geschätzt oder umgerechnet; „Filter aufheben“ lässt Bereich und Konto stehen;
  Breite, Ausblenden und Diagramm an/aus merkt sich jedes Gerät selbst. (umgesetzt in 3.18.36; Depots und Verlauf aus Kontoständen: überholt in 3.18.55)
- **Umsätze & Belege: Spalten anpassbar** (Nutzer, 2026-12-12): Die Tabelle soll nur im Notfall seitlich scrollen (etwa am iPhone);
  am Mac werden stattdessen die Spalten schmaler, wenn die Breite reicht. Jede Spaltenbreite lässt sich ziehen und wird gespeichert
  (am besten als Verhältnis, damit die Spalten beim Öffnen des Seitenfensters schmaler und bei breiterem Fenster breiter werden);
  das Datum wird bei schmaler Spalte kürzer (Jahr zweistellig); welche Spalten zu sehen sind, ist einstellbar – auch neue –, mit
  Pflichtspalten und einer sinnvollen Mindestbreite je Spalte; erst wenn die Mindestbreiten aller gezeigten Spalten nicht passen,
  scrollt die Tabelle. Umgesetzt: „Spalten“ über der Liste; Pflicht: Datum, Name, Betrag; neu wählbar: Wertstellung, Bereich,
  Buchungstext, IBAN Gegenpartei, Kommentar. Selbst entschieden (zurückzunehmen auf Wunsch): gezogen wird am rechten Rand der
  Überschrift, die Spalten rechts davon (bzw. links beim Verkleinern) geben nach, die Tabelle behält ihre Breite; mit weniger Platz
  gibt jede Spalte im Verhältnis zu dem nach, was sie über ihrer Mindestbreite hat (breite Textspalten zuerst), mit mehr Platz wächst
  jede im Verhältnis; Beträge nie abgeschnitten (Mindestbreite = breitester gezeigter Betrag); jede Zelle einzeilig mit „…“;
  am iPhone ohne eigene Wahl ohne Konto, Zweck und Saldo als Spalte (stehen klein darunter), dort scrollt die Tabelle notfalls;
  Spalten und Breiten merkt sich jedes Gerät selbst, „Standard wiederherstellen“ setzt beides zurück. (umgesetzt in 3.18.39)
- **Umsätze & Belege: Spalten beliebig breit** (Nutzer, 2026-12-18): Eine Spalte ließ sich nur so weit ziehen, wie die Spalten
  rechts davon nachgeben konnten (die Tabelle behielt ihre Breite, siehe oben). Er will jede Spalte beliebig breit ziehen; reicht der
  Platz nicht, scrollt die Tabelle eben seitlich. Selbst entschieden (zurückzunehmen auf Wunsch): breiter – erst geben die Spalten
  rechts davon bis zu ihrer Mindestbreite nach (seitlich gescrollt wird weiter nur, wenn nötig), dann wird die Tabelle breiter als ihr
  Platz; ist sie es schon, wächst nur sie; schmaler – erst die Tabelle bis auf ihren Platz, dann nimmt die nächste Spalte den Rest.
  Gemerkt wird auch, um wie viel breiter als ihr Platz die Tabelle ist (als Verhältnis: mit Seitenfenster schmaler, im breiteren
  Fenster breiter); auch die letzte Spalte hat einen Rand zum Ziehen; die seitliche Position bleibt beim Neuzeichnen. (umgesetzt in 3.18.225)
- **Umschichtungen ohne Gegenbuchung statt „Zielkonto je Empfänger“** (Nutzer, 2026-12-13): Der Abschnitt war ihm „völlig
  unverständlich“ – etwa 100 Zeilen, vorwiegend ausgeführte Sparpläne (als Empfänger steht der Name der Aktie), längst automatisch
  seinem Depot zugeordnet; zur Wahl standen nur Depots, auch für eine Abbuchung eines Zahlungsdienstes und für den Kauf eines
  Unternehmensanteils („Quatsch“); und was er oben bei der Kategorie schon als Zielkonto gewählt hatte (Rentenversicherung),
  stand unten trotzdem noch einmal zur Wahl. Er will verstehen können, was zu tun ist, und dass es fehlerfrei ist. Umgesetzt:
  (1) Zu sehen ist nur noch, was offen ist; alles mit Zielkonto – von Kontor gefunden oder gewählt – liegt eingeklappt unter
  „Zugeordnet (n)“. (2) Zielkonto kann jedes Anlagekonto des Bereichs sein (Depot, Rentenversicherung, Beteiligung, Immobilie …),
  auch ein nach Buchungen geführtes – bisher nahm nur ein Konto mit reinen Kontoständen Geld auf, die Wahl bei der Kategorie
  blieb sonst wirkungslos und die Zeile unten offen; nie ein Bankkonto (dort kommt Geld als Buchung an). Bei einem nach Buchungen
  geführten Konto wird die Zahlung gegen dessen Wertänderung gestellt: Was dort dafür gebucht wird, ist nur über die Zahlung
  hinaus ein Gewinn. (3) „Kein Konto in MoneyMoney“ lässt sich für eine ganze Kategorie wählen, nicht mehr nur je Empfänger.
  (4) Ein Empfänger mit Zahlungen unter mehreren Kategorien, von denen eine kein Zielkonto hat, gilt als offen (stand als
  zugeordnet da). Selbst entschieden (zurückzunehmen auf Wunsch): der neue Name; die Empfänger bleiben einzeln (nicht nach
  Zielkonto zusammengefasst), weil die Wahl je Empfänger gilt; ohne gewähltes Zielkonto nimmt weiterhin das einzige Depot des
  Bereichs das Geld einer Spar-Kategorie auf; die Zeile einer Kategorie behält im Cashflow ihren Namen, auch mit „Kein Konto in
  MoneyMoney“ (Planregel und Budget hängen daran); im Plan erhöht eine geplante Zahlung den Wert ihres Zielkontos um das
  Gezahlte (zu Anschaffungskosten, wie bei Konten mit Kontoständen) – im Ist bleibt der Wert, was das Konto zeigt (siehe
  „Investitionen: jede Anlage mit eigener Rechnung“). Zielkonten, die bisher wählbar, aber wirkungslos waren (Beteiligung,
  Immobilie, Festanlage bei der Kategorie), gelten damit jetzt. (umgesetzt in 3.18.69 – im Changelog unter
  „Umschichtungen ohne Gegenbuchung“; dass ein nach Buchungen geführtes Anlagekonto Zielkonto sein kann, kam zeitgleich mit
  3.18.53 – dieselbe Rechnung, hier zusammengeführt)
- **Investitionen: jede Anlage mit eigener Rechnung** (Nutzer, 2026-12-13 – er führte je Immobilie und für einen Firmenkauf alle
  Zahlungen in einer Kategorie und fragte, wie es richtig ist: „Jede Investition muss man sauber sehen: Was hat man reingezahlt, was
  an Nebenkosten, was kriegt man raus?“; Immobilie und Firmenkauf dürfen sich dabei nicht groß unterscheiden): Die Seite
  „Immobilien“ wird „Investitionen“ und zeigt jede Anlage – Immobilien und Beteiligungen – mit derselben Rechnung: Kaufpreis,
  Kaufnebenkosten, davon per Darlehen, eigenes Geld; Erträge (Miete bzw. Ausschüttungen), laufende Kosten, Zinsen, Tilgung; Wert
  heute, Restschuld, Ergebnis, Vervielfachung, Rendite p. a. (interner Zinsfuß aus den datierten Zahlungen – der übliche Maßstab,
  wo der Anleger Zeitpunkt und Höhe der Zahlungen selbst bestimmt). Sie entsteht aus denselben Zeilen wie der Cashflow; jede Zahl
  stimmt damit überein. In MoneyMoney je Anlage ein Ast mit einer Kategorie je Zeile der Rechnung (Miete bzw. Ausschüttung, Kosten,
  Zinsen, Tilgung, Kaufpreis, Kaufnebenkosten – Zinsen und Tilgung nur ohne Darlehenskonto); das überholt die Empfehlung aus
  3.17.74 (Kauf und Darlehen nicht unter der Immobilie) – Kontor erkennt beide Wege. Der Cashflow bleibt, wie er ist: Kauf und
  Nebenkosten unter Investitionen, Darlehen unter Finanzierung, Miete und Kosten einer selbst gehaltenen Immobilie im Überschuss,
  Ausschüttungen unter Investitionen (DRS 21). Der Unterschied ist nicht „Immobilie gegen Firma“, sondern „selbst betrieben gegen
  über eine Gesellschaft gehalten“: Das Geschäft einer Gesellschaft steht in ihrem Bereich im Überschuss, beim Nutzer kommt nur die
  Ausschüttung an (eine Immobilie in einer GbR verhält sich wie die Firma). Abgelehnt: Miete privat unter Investitionen – privat und
  GbR rechneten den Überschuss dann verschieden. Das Zielkonto einer Kauf-Kategorie sagt nur, zu welcher Anlage die Zahlung gehört;
  ihr Wert bleibt, was ihr Konto zeigt, der Unterschied zum Gezahlten ist eine Wertänderung (Kaufnebenkosten zählen zum Einstand,
  nicht zum Wert). (Erkennung einer Ausschüttung unter dem Ast einer Beteiligung umgesetzt in 3.18.48; die Seite: „Investitionen“ unten)
- **Anlagen selbst verknüpfen, Bedarf je empfohlener Kategorie** (Nutzer, 2026-12-14 – er las in der Karte „Je vermietete
  Immobilie eine Kategorie“ und fragte, ob Zinsen, Tilgung, Kauf, Nebenkosten, Miete und Kosten dann nicht getrennt werden; dazu:
  „Die Erkennung allein am Wort ‚Immobilie‘ finde ich nicht optimal, ggf. will man nicht, dass alles, was ‚Immobilie‘ genannt
  ist, auch als solche bearbeitet wird. Oder etwas wird ‚Wohnung‘ genannt. Man sollte das selbst verknüpfen können, etwa unter
  Investitionen“; und: „Aus den empfohlenen Kategorien muss klar werden, was Mindestanforderung ist, und vor allem was
  empfohlenes Minimum ist, auch wenn zum Teil weniger geht“): (1) Was zu einer Anlage zählt, legt nur der Nutzer fest – bei einer
  Immobilie ihre Kategorie (ihr Ast) auf ihrer Seite, bei jeder anderen Investition ihre Kategorien auf ihrer Seite (seit
  3.18.102 „woraus sie besteht“; Kategorien mit ihrem Konto als Zielkonto zählen dazu). Die Kategorie mit einem Wort aus dem Namen ist nur noch ein Vorschlag mit
  „Übernehmen“ – auf der Seite der Immobilie und unter der Liste der Investitionen –, sie zählt vorher nicht (bis dahin zählte sie
  von selbst). Geschätzt bleibt nur, was gar keine Kategorie hat (Miete ohne Kategorie zur Immobilie des Verwendungszwecks, sonst
  zur einzigen des Bereichs, sichtbar als „geschätzt“), und der Vorschlag der Cashflow-Position am Namen (wie für jede Kategorie,
  unter Cashflow-Positionen änderbar). (2) Die Karte „Empfohlene Kategorien“ zeigt je Anlage den Ast aus der Entscheidung vom
  2026-12-13 (Erträge, Kosten, Kaufpreis, Kaufnebenkosten, Zinsen, Tilgung darunter – Gruppe „Immobilien & Beteiligungen“ statt
  „Vermietung“) und je Zeile den **Bedarf**: „nötig“ = Mindestanforderung, sobald es vorkommt (ohne die Kategorie zählt Geld an
  falscher Stelle: Sparen & Anlegen, Tilgung und Zinsen ohne Darlehenskonto, Gesellschafter, Umbuchung, der Ast einer Anlage, ihr
  Kaufpreis und ihre Kaufnebenkosten), „empfohlen“ = empfohlenes Minimum (weniger geht, Kontor schätzt dann oder fasst zusammen);
  grau nach „›“ weiter nur Beispiele. (umgesetzt in 3.18.121)
- **Fachlich nach Standard, wenig Text** (Nutzer, 2026-12-13 – „Ich will nicht einmal googeln und herausfinden, eigentlich macht man
  es anders, und dann machst du irgendwas nur anders, nur weil ich einmal irgendwas dazu gesagt habe. Wir wollen es professionell
  aufziehen.“): Rechnungslegung, Steuer, Bewertung und Kennzahlen löst Kontor so, wie man es professionell macht – selbst herleiten,
  bei Bedarf recherchieren. Eine beiläufige Bemerkung von ihm ist kein Auftrag, davon abzuweichen: den Standard umsetzen und den
  Unterschied in einem Satz nennen. Antworten kurz. (umgesetzt in 3.18.48: `CLAUDE.md`, Arbeitsweise)
- **Umsätze & Belege: keine Summe in der Trefferzeile** (Nutzer, 2026-12-13): Die Summe hinter „N Treffer von M Umsätzen“ hat
  dort keinen Sinn und brach vor dem „€“ um – sie fällt weg. Die Summe ausgewählter Zeilen über der Liste bleibt. (umgesetzt in 3.18.50) Bestätigt (Nutzer, 2026-12-13 – „in der Auswahl
  passt es, dass die Summe angezeigt wird“): in der Trefferzeile galt sie für alle Treffer, nicht für die gezeigten; richtig ist sie
  nur für eine Auswahl, wo sie mit der Anzahl schon steht.
- **Umsätze & Belege: Depots im Kontostand-Diagramm** (Nutzer, 2026-12-13 – „die Depotdaten habe ich doch in MoneyMoney und in
  Kontor, da gibt's halt keine Umsätze dazu, aber im Diagramm kann das doch trotzdem angezeigt werden“): nimmt die Entscheidung aus
  3.18.36 zurück, Depots und Konten mit Verlauf aus Kontoständen wegzulassen. Kontor hat für Depots keine Tageswerte – MoneyMoney gibt
  über seine Schnittstelle nur den heutigen Stand heraus, gespeichert sind Monatsendstände (eigene, aus MoneyMoneys Datenbank, Kontors
  monatliche Aufzeichnung). Umgesetzt: jedes Monatsende wie in der Bilanz, auf den Cent; ein Depot springt nur am Monatsende mit
  bekanntem Stand und heute, dazwischen gilt der letzte (keine Linie dazwischen – das wäre geschätzt); ein anderes Konto mit Verlauf aus
  Kontoständen folgt seinen Buchungen, verschoben um die Abweichung seines Monatsendes. Selbst entschieden (zurückzunehmen auf Wunsch):
  ist ein Depotstand nicht für den ganzen Zeitraum bekannt, bleibt das Depot neben anderen Konten draußen („Stand erst ab …“) statt die
  Summe zu verfälschen; allein beginnt das Diagramm nach dem ersten bekannten Stand. Dazu bricht die Trefferzahl nicht mehr mitten im
  Satz um. (umgesetzt in 3.18.55)
- **Umsätze & Belege: Kontenliste ausgeblendet ohne Rand, „Filter aufheben“ mit Konto** (Nutzer, 2026-12-13): Das Ziehen am Rand
  bleibt. Die Liste standardmäßig 10–20 % breiter, damit etwa „Trade Republic Depot“ mit sechsstelligem Betrag sauber zu lesen ist
  (290 statt 250 px; eine nie gezogene Breite folgt dem Standard). Ausgeblendet blieb links ein Streifen, der Platz nahm und die
  Tabelle aus der Flucht unter dem Seitentitel schob – stattdessen erscheint dann links neben der Bereichsauswahl ein kleiner Knopf
  ohne Text, der die Liste wieder einblendet (er gehört zur Wahl von Bereich und Konto). „Filter aufheben“ erscheint, sobald ein
  Konto gewählt ist, und hebt es mit auf, den Bereich nicht. Ersetzt aus 3.18.36 „Klick holt sie zurück“ und „‚Filter aufheben‘
  lässt Bereich und Konto stehen“. (umgesetzt in 3.18.58)
- **Menü über der Seite sperrt sie** (Nutzer, 2026-12-13 – „Die Hauptseite ist sozusagen gesperrt, bis man die Menüleiste wieder
  ausblendet.“): Ist das Menü links über der Seite offen (☰ am iPhone, auch als App vom Home-Bildschirm, und bei schmalem Fenster), ist
  die Seite daneben abgedunkelt und nimmt nichts an: ein Tipp dorthin schließt nur das Menü, nichts auf der Seite ändert sich; Scrollen
  bewegt nur das Menü, nie die Seite – auch dort, falls es einmal nicht ganz auf den Bildschirm passt. Vorher dunkelte nur ein Schatten
  ab, Tipps gingen auf die Seite durch. (umgesetzt in 3.18.61)
- **Kontenspiegel: Zahlungen mit dem Tag der Gutschrift** (Nutzer, 2026-12-13): Überweist er an eine Gesellschaft und kommt das
  Geld erst Tage später an (über ein Monatsende etwa), soll sein Vermögen dadurch nicht sinken – ohne Sonderregel für Monatsenden
  und ohne Geldtransitkonto; dass eine Spiegelbuchung noch aussteht, will er unter Auto-Buchungen sehen. Umgesetzt: Steht hinter
  der Buchung eine Überweisung zwischen den Bankkonten der beiden Bereiche (gleicher Betrag, Gegen-IBAN nennt das andere Konto,
  höchstens 5 Tage), spiegelt Kontor sie mit dem Tag der Gutschrift auf der anderen Seite; bis dahin wartet sie (Hinweis),
  längstens 5 Tage nach der Überweisung, dann am Tag des Originals. Von Hand auf beiden Seiten gebuchte Enden einer solchen
  Überweisung sind ein Paar. Verworfen: Toleranz von ein paar Tagen ohne Beleg (ein falsches Paar ließe eine Buchung unbemerkt
  weg); Kontor bucht beide Kapitalkonten selbst aus der Überweisung (Kontor würde selbst entscheiden, was eine Zahlung ist);
  Spiegelbuchung sofort und „Geld unterwegs“ nachträglich im Wert der Beteiligung (vor der Gutschrift nicht zu erkennen – der
  Monatswert wäre erst zu niedrig gebucht und müsste korrigiert werden). (umgesetzt in 3.18.64)
- **Umsätze & Belege: Auswahl und einzelner Umsatz gleich** (Nutzer, 2026-12-13): Mit mehreren ausgewählten Umsätzen soll mehr gehen
  als die Kategorie – vor allem ein Beleg für alle (eine Rechnung für mehrere Zahlungen): hochgeladen nur einmal abgelegt und mehrfach
  verknüpft, als Verknüpfung (Datei auf dem Mac) mehrfach verwiesen. Umgekehrt soll das Seitenfenster eines Umsatzes die Kategorie
  ändern können wie die Auswahl – auch bei einem, der schon eine hat (es bot das Feld nur bei Umsätzen auf Liquiditätskonten an, die
  Auswahl bei allen). Umgesetzt: „Beleg hinzufügen …“ über der Auswahl öffnet ihr Seitenfenster mit denselben Wegen wie beim
  einzelnen Umsatz (Datei ziehen, wählen, Foto, Datei aus dem Belegordner, Datei auf dem Mac); das Kategoriefeld im Seitenfenster
  gilt für jeden Umsatz aus MoneyMoney. Selbst entschieden (zurückzunehmen auf Wunsch): die Kategorie bleibt direkt in der Leiste
  über der Auswahl (ein Klick weniger, nichts doppelt), das Seitenfenster der Auswahl ist nur für den Beleg; die Datei liegt im
  Unterordner des frühesten ausgewählten Umsatzes und trägt seinen Namen; ein Umsatz, der die Datei schon hat, bekommt keinen
  zweiten Verweis; geplante Buchungen (noch nicht in MoneyMoney) bekommen keine Kategorie, wohl aber Belege. (umgesetzt in 3.18.66)
- **Depotstände je Tag** (Nutzer, 2026-12-13 – „dass wir alle Daten haben … es hat keinen Nachteil für die Monatsdarstellung, weil du
  weiterhin den Monatswert hast, und du hast trotzdem die taggenauen Werte für das tagesbasierte Umsatzdiagramm“): Aus MoneyMoneys
  Datenbank übernimmt Kontor bei Depots zusätzlich den Stand am Ende jedes Tages mit einem Punkt (dieselbe Regel wie fürs
  Monatsende, das der letzte davon ist), und Kontor zeichnet selbst bei jedem Abruf den Stand des Tages auf – sonst wäre alles nach
  dem Einlesen wieder nur monatlich. Das Diagramm über den Umsätzen zeigt Depots damit taggenau; die Monatsenden bleiben die der
  Bilanz. Wer vorher eingelesen hat, liest einmal neu ein. (umgesetzt in 3.18.67)
- **Umsätze & Belege: Filter und Suche in einer Leiste** (Nutzer, 2026-12-14 – „ein ordentliches Suchpanel“): Am Mac stehen Filter
  und Suche in einer Zeile, die Suche rechts im Platz, der bleibt; reicht er nicht, steht sie in einer eigenen Zeile über die ganze
  Breite (statt immer darunter, 3.18.75). Neben der Kontenliste entfällt das Menü „Konten“ (dieselbe Wahl zweimal; es kommt mit
  der ausgeblendeten Liste wieder). Gewählte Kategorien stehen im Fenster des Kategorienfilters unter dem Eingabefeld, jede mit ✕ –
  wie Zeitraum und Betrag ihren Inhalt im eigenen Fenster zeigen – statt als zusätzliche Zeile unter den Filtern. Das „?“ neben der
  Suche entfällt (die Filter erklären sich selbst); der Hinweis, dass „Excel“ alle Treffer lädt, steht im „?“ neben dem Excel-Knopf.
  Die Seite ist kein „Alpha“ mehr. (umgesetzt in 3.18.77)
- **Umsätze & Belege: Schrift und Spalten** (Nutzer, 2026-12-14): Name und Betrag waren größer als die übrigen Spalten – am iPhone
  zu groß. Alle Spalten gleich groß; der Name fett (das Wichtigste), der Betrag bleibt rot/grün. Saldo standardmäßig aus (relativ
  unwichtig); standardmäßig zu sehen mindestens Datum, Name, Verwendungszweck und Betrag. Wie in MoneyMoney einblendbar: Wertstellung,
  Referenz, Umsatzart. (umgesetzt in 3.18.78: „Buchungstext“ heißt nun Umsatzart, Referenz ist die Ende-zu-Ende-Referenz)
- **Umsätze & Belege: Auswahl aller Treffer und Exporte der Auswahl** (Nutzer, 2026-12-14): „neueste 400 angezeigt“ stimmte nicht
  (sortiert sind es die ersten 400) und die Zahl war willkürlich. Der Haken über der Liste soll alle Treffer wählen, nicht nur die
  angezeigten; Excel- und Beleg-Export gelten für die Auswahl (wie Kategorie und Beleg schon), damit sich auch nur ein Teil
  exportieren lässt. Die Grenze beim Anzeigen hinterfragen. (umgesetzt in 3.18.82: die Liste lädt weiter in Schritten – alles auf
  einmal macht die Seite bei vielen Tausend Umsätzen, vor allem am iPhone, träge –, beim Scrollen ans Ende aber von selbst; Haken,
  Summe und beide Exporte gelten für alle Treffer bzw. die Auswahl; die Exporte stehen nur noch in der Leiste der Auswahl)
- **Umsätze & Belege: Rechtsklick wie in MoneyMoney** (Nutzer, 2026-12-14): Was MoneyMoney im Menü eines Umsatzes anbietet und in
  Kontor Sinn ergibt, gehört auch hierher – etwa eine Gegenbuchung in ein anderes Konto. Nicht: Überweisung aus dem Umsatz (Kontor
  überweist nicht), Umsatz bearbeiten (Kontor ändert keine Umsätze). Dazu nachrangig: mehr Möglichkeiten in der Suche (über den
  genauen Wortlaut hinaus). (umgesetzt in 3.18.83: Details, Auswählen, Beleg hinzufügen, Nach diesem Namen suchen, Gegenbuchung –
  sie füllt die Buchung von Hand vor, nur in ein Offline-Konto, weil Kontor nur dorthin schreibt, gebucht erst nach Rückfrage;
  Suche: „-wort“ schließt aus, „a | b“ findet eins von beiden – keine regulären Ausdrücke, ein eingegebenes Muster könnte den
  Dienst lange aufhalten)
- **Umbuchung zwischen PayPal und Bank** (Nutzer, 2026-12-14): Eine Auszahlung von PayPal aufs Girokonto, nur auf PayPals Seite
  als „Umbuchung“ kategorisiert, stand im Cashflow halb unter „Unklar“, halb als Einnahme ohne Kategorie – die Bank nennt PayPals
  eigene IBAN, sein PayPal-Konto hat keine, über den Betrag paart Kontor nur, wenn beide Seiten die Kategorie haben. Gewünscht:
  (A) Unter Kategorisieren schlägt Kontor für eine Buchung, die PayPal nennt, „Umbuchung“ vor, wenn auf seinem PayPal-Konto der
  Gegenbetrag steht (und umgekehrt). Abgelehnt: (B) im Cashflow eine Seite mit „Umbuchung“ und einen gleich hohen Gegenbetrag ohne
  Kategorie von selbst paaren – das kann zu falschen Ergebnissen führen (ein zufällig gleicher Betrag ließe eine echte Einnahme oder
  Ausgabe unbemerkt verschwinden), „Unklar“ bleibt sichtbar; umsetzen nur, wenn es so sicher wäre wie „Unklar“. (A umgesetzt in 3.18.87)
- **Zurück und vorwärts** (Nutzer, 2026-12-14): Wer etwa aus Konten & Regeln → Cashflow-Positionen → Umschichtungen ohne
  Gegenbuchung die Umsätze öffnet, landet unter Umsätze & Belege und kam nicht schnell dorthin zurück, wo er gearbeitet hatte.
  Gewünscht: Vor/Zurück, auf jeden Fall in der Menüleiste der Mac-App, dazu Pfeile oben links – vorgeschlagen rechts neben den
  Fensterknöpfen; das Symbol unter den Fensterknöpfen sah ohnehin nicht gut aus (es oder die Versionsnummer dürfen weg); wichtig
  ist die richtige Stelle der vorigen Seite. Im Browser genügen dessen Pfeile. Selbst entschieden (zurückzunehmen auf Wunsch): die
  Pfeile ‹ › vor dem Seitentitel – in der Mac-App in der Zeile der Fensterknöpfe, an der Stelle, an der Finder, Safari und die
  Systemeinstellungen sie neben einer Seitenleiste haben –, nur in der App (Mac-App, Web-App), nicht im Browser-Tab; ein Menü
  „Gehe zu“ mit Zurück ⌘[ und Vorwärts ⌘] und den Seiten ⌘1–⌘9 (vorher unter Darstellung), wie im Finder; das Symbol unter den
  Fensterknöpfen entfällt in der Mac-App, die Versionsnummer bleibt. Zurück steht jede Seite, wie sie verlassen wurde: so weit
  gescrollt, dieselben Abschnitte aufgeklappt, Umsätze & Belege mit dem Filter dieses Schritts; die App legt dafür nichts im Verlauf
  des Browsers an (Wischen mit zwei Fingern blättert weiter nicht zurück, 3.13.19). (umgesetzt in 3.18.93)
- **Pfeile nicht vor dem Seitentitel** (Nutzer, 2026-12-14): Die Pfeile ‹ › vor dem Titel (3.18.93) abgelehnt – die Überschrift
  bleibt linksbündig mit dem übrigen Text, wird nicht verschoben; die Pfeile links davon über der Versionsnummer oder anderswo.
  Umgesetzt: in der Seitenleiste rechts über der Versionsnummer – in der Mac-App damit in der Zeile der Fensterknöpfe, rechts von
  ihnen. Selbst entschieden (zurückzunehmen auf Wunsch): im schmalen Fenster und am iPhone, wo die Seitenleiste ein Menü ist, am
  rechten Ende der Titelzeile (dort wären sie sonst erst nach dem Öffnen des Menüs zu erreichen). (umgesetzt in 3.18.104)
- **Pfeile gleich weit von oben und rechts** (Nutzer, 2026-12-14): Die Pfeile über der Versionsnummer (3.18.104) sahen
  unordentlich aus – oben weniger Abstand als rechts; gewünscht: beide ähnlich (mehr nach oben oder weniger nach rechts); „Kontor“
  und die Versionsnummer dürfen weg, wenn es etwas bringt. Umgesetzt: in der oberen rechten Ecke der Seitenleiste, der Pfeil ›
  gleich weit vom oberen wie vom rechten Rand – in der Mac-App weiter mittig auf der Höhe der Fensterknöpfe. Selbst entschieden
  (zurückzunehmen auf Wunsch): „Kontor“ und die Versionsnummer bleiben – für die Pfeile bringt ihr Wegfall nichts (sie bleiben in
  der Zeile der Fensterknöpfe), und die Versionsnummer zeigt nach einem Update den Stand auf einen Blick. (umgesetzt in 3.18.108)
- **Anmelden mit Face ID ohne Umweg** (Nutzer, 2026-12-14 – „sollte automatisch passieren, und auch bei Klick auf das Symbol
  funktionieren, ebenso Touch ID am Mac“; Apples zweite Abfrage beim Login „eher nicht, außer es hat einen Sicherheitsvorteil, dann
  so lassen“; bei Freigaben bleibt die Bestätigung): Face ID fragt beim Öffnen von Kontor, bei der Rückkehr dorthin und nach einer Sperre am Mac von selbst
  (wie Touch ID am Mac schon), nicht direkt nach dem Sperren mit Absicht; das Symbol über dem Knopf fragt wie der Knopf (Face ID
  und Touch ID). Apples Fenster „Passkey verwenden“ bleibt: Es ist iOS' eigenes, keine Seite kann es weglassen, und es hat einen
  Sicherheitsvorteil – Face ID allein bräuchte nur einen Blick aufs iPhone, der Tipp zeigt, dass man sich wirklich anmelden will
  (und welche Adresse fragt). Aus zwei Tipps wird so einer. (umgesetzt in 3.18.94)
- **Kategorisieren: Wörter ohne Aussage, ein Wort allein reicht nie** (Nutzer, 2026-12-14): Die Vorschläge waren oft falsch, weil
  Wörter ohne Aussagekraft zählten – sein Wohnort steht in vielen Buchungstexten und wurde sogar als Grund für „wahrscheinlich“
  genannt, obwohl Umsätze mit ihm in vielen Kategorien liegen. Gewünscht: Ein Wort zählt nur viel, wenn es meist in einer Kategorie
  landet – besonders ein seltenes, das dann immer dieselbe auslöst; ein Wort allein genügt nie, es braucht das Zusammenspiel
  mehrerer; auch ohne jede bisherige Zuordnung sollen Vorschläge kommen (aus Name und Bedeutung, schwächer gewichtet); einen
  optimalen Algorithmus recherchieren, umfangreich testen, auch nachts mit Hunderten Zufallsbuchungstexten mit erwarteter
  Kategorie; ein LLM erwägen. Umgesetzt: naiver Bayes über alle Wörter einer Buchung, je Gegenpartei gezählt; jedes Wort gewichtet
  danach, wie selten es außerhalb der Kategorie unter allen Gegenparteien ist, auch den unzugeordneten (Ort, Bankwörter: nichts);
  Gegenparteien ohne Kategorie schwächen ein Wort; Bankwörter (SEPA, Karte, Lastschrift) und Monatsnamen nie; ein Wort, das
  viele Gegenparteien haben (der Ort, den die meisten Läden einer Art nennen), ist nur mit fast allen in einer Kategorie ein Grund; ein Wort allein, gleich über welchen
  Weg (Wörter anderer, Name einer Kategorie, bekannter Name), höchstens „unsicher“ – damit auch nie allein ein Grund unter
  „Auffällig“; ohne Zuordnung eine eingebaute Liste gängiger Händler und Begriffe, die über den Namen seiner Kategorie passt.
  Gemessen in Zufallswelten (richtiger erster Vorschlag): nichts zugeordnet 17 % → 78 %, wenig 25 % → 82 %, halb 49 % → 83 %, fast
  alles 81 % → 90 %; Wörter ohne Aussage als Grund: nie mehr. Selbst entschieden (zurückzunehmen auf Wunsch): kein Sprachmodell je
  Buchung – auf dem Mac zu langsam für Tausende Umsätze, seine Sicherheit nicht in Stufen zu eichen, nicht nachvollziehbar und nicht
  wiederholbar; der Vergleich nach Bedeutung über die Einbettungen des Assistenten bleibt der Weg dafür. Ein Wort, das allein in
  einer Kategorie vorkommt, bleibt als „unsicher“ vorgeschlagen (besser als nichts, aber nie mit einem Klick übernommen).
  (umgesetzt in 3.18.95)
- **Investitionen selbst anlegen** (Nutzer, 2026-12-14 – „Ich sollte Investitionen selbst anlegen können … Ich habe z. B. eine
  Beteiligung an der GbR und da auch ein Kapitalkonto/Darlehen, welches als ‚Beteiligung‘ gepflegt ist, die müssten zusammen
  betrachtet werden, oder das Kapitalkonto weglassen … hochgradig individualisierbar“; dazu: eine gelöschte Immobilie stand weiter
  in der Tabelle, die Tabelle war nicht gut): Unter „Neue Investition“ legt er jede Art an – Immobilie, Beteiligung,
  Immobiliengesellschaft, Mezzanine, gewährtes Darlehen, Fonds, Wertpapiere, Festgeld, Sachwerte, Krypto, Energieanlage,
  Grundstück, Versicherung, Sonstige – und bestimmt, woraus sie besteht: Konten für ihren Wert (zusammengezählt, etwa Anteil und
  Kapitalkonto), Darlehen, Kategorien; eine Immobilie bekommt dieselben „Weiteren“. Jedes Konto und jede Kategorie zählt in genau
  einer Investition, der ersten, die sie nennt – eine Unterkategorie dort, wo sie am genauesten genannt ist (sonst zählten Wert,
  Zahlungen oder Schuld doppelt); eine Beteiligung, die in keiner steht, erscheint weiter von selbst und lässt sich
  ausblenden. Ob das Kapitalkonto dazugehört, entscheidet die Buchführung der Gesellschaft: Bucht sie es als Eigenkapital, gehört es
  zur Beteiligung; als Darlehen des Gesellschafters ist es eine Forderung und kann eine eigene Investition („gewährtes Darlehen“)
  sein. Die Liste steht nach Bereichen mit einer Summe je Bereich – keine Summe über alle Bereiche: der Bereich einer Gesellschaft
  zählt ihre Anlagen ganz, die Beteiligung daran nur den Anteil, beides zusammen zählte doppelt. Die Felder einer Investition und
  einer Immobilie speichern sich selbst. (umgesetzt in 3.18.102; Kalkulation und Dokumente: „Investitionen“ unten)

- **Dokumente: einzelne Dateien statt Ordnerstruktur** (Nutzer, 2026-12-15 – „Ich will den Dokumentenordner nicht komplett
  verknüpfen, sondern einzelne Dateien … die Ordnerstruktur kann sich ja ändern am Mac. Ich will, dass das möglichst unabhängig
  voneinander läuft … zu den einzelnen Buchungen und Teilen Dokumente verknüpfen … alles rein optional … in Kontor theoretisch
  auch finden, eher ein kleineres Feature“): An jede Investition – Immobilie, Beteiligung, Anteil an einer GbR … – lassen sich
  einzelne Dateien des Macs hängen, an eine Buchung als Beleg (das gab es schon); alles optional, die Dateien bleiben, wo sie
  sind. Abgelehnt: ganze Ordner einer Immobilie mit Baum und Suche verknüpfen (gebaut, nicht veröffentlicht) – seine Ordner
  am Mac ändern sich, Kontor soll nicht von ihnen abhängen; deshalb verknüpft Kontor keine Ordner. Verknüpfte Dateien in Kontor
  suchen: nachrangig (umgesetzt in 3.18.317: „Überall suchen“).

- **Dokumente: verschoben oder umbenannt wiederfinden, auch vom iPhone verknüpfen** (Nutzer, 2026-12-15 – „Wenn eine Datei
  verschoben wird, soll Kontor sie trotzdem noch finden … Geht das, ohne dass ständig ein Programm im Hintergrund mit großem
  Rechenaufwand laufen muss? Die Dateiverknüpfung soll am besten auch über das iPhone funktionieren, da ich sowohl am iPhone als
  auch am Mac mit meinen iCloud-Dateien arbeite“): Kontor merkt sich zu jeder verknüpften Datei, woran es sie wiedererkennt
  (Datei-ID auf ihrem Laufwerk, Erstellungsdatum, Größe, SHA-256 des Inhalts), und sucht sie, wenn es nachsieht – beim Zeigen
  der Dokumente und beim Öffnen einer Datei: erst über die Datei-ID (wie ein Alias im Finder; macOS behält sie beim Verschieben
  und Umbenennen, auch wenn iCloud Drive eine Verschiebung vom iPhone nachzieht), dann am alten Pfad (eine App, die eine neue
  Datei an ihre Stelle speichert), dann über den Index von Spotlight im Benutzerordner (samt iCloud Drive) nach gleichem Inhalt
  oder gleichem Namen und Erstellungsdatum (kopiert, das Original gelöscht); den neuen Pfad speichert es. Kein Programm im Hintergrund, kein
  eigenes Durchsuchen der Platte – Spotlights Index führt macOS ohnehin. Abgelehnt: Ordner beobachten oder regelmäßig
  durchsuchen – liefe ständig und verpasste trotzdem, was geschieht, während Kontor aus ist. Grenze: gelöscht oder auf ein
  anderes Laufwerk gebracht – dann steht sie als „nicht gefunden“ da. (umgesetzt in 3.18.153) Vom iPhone
  verknüpfen: Das iPhone wählt eine Datei, die es selbst hat (iCloud Drive), und schickt nur ihren Namen, ihre Größe und den
  SHA-256 ihres Inhalts – die Datei bleibt dort; Kontor sucht über Spotlight dieselbe Datei auf dem Mac (gleicher Name, gleiche
  Größe, gleicher Inhalt; erlaubter Ort wie jede verknüpfte Datei) und verknüpft sie dort, bestätigt mit Face ID. Ein Pfad auf
  dem Mac wird von dort nie angenommen; das iPhone erfährt so nichts über die Dateien des Macs außer, wo diese eine liegt. Abgelehnt: die Ordner des Macs
  vom iPhone aus durchblättern (zeigte Datei- und Ordnernamen nach außen, ein neuer Weg an alles im Benutzerordner) und die
  Datei hochladen und in Kontor ablegen (eine zweite Ablage neben iCloud Drive, die auseinanderläuft). Grenze: eine Datei, die
  nur auf dem iPhone liegt oder noch nicht auf dem Mac angekommen ist, findet Kontor nicht – dann am Mac verknüpfen.
  (umgesetzt in 3.18.157)

- **Umsätze & Belege: sehr viele Umsätze** (Nutzer, 2026-12-14): Bei sehr vielen Umsätzen (z. B. 100.000) scrollte die Liste nicht
  mehr sauber und zeigte Zeilen nicht an; alle auf einmal zeigen geht nicht, es braucht ein Anzeigelimit, Seiten oder Ähnliches –
  Auswahl aller Umsätze und Sortierung müssen dabei sauber bleiben; die beste Lösung wählt Claude. (umgesetzt in 3.18.96: keine
  Seiten, sondern eine Liste über alle Treffer, die nur die Zeilen im Bild zeichnet – die Scrollleiste reicht zu jedem Treffer, die
  Zeilen kommen in Teilen aus einer im Dienst festgehaltenen Trefferliste, sodass sie lückenlos zusammenpassen und Filtern und
  Sortieren nicht je Teil neu laufen; Sortieren, Haken „alle“ und Exporte arbeiten weiter im Dienst über alle Treffer; am Mac
  füllt die Liste das Fenster und scrollt für sich, statt halb unter dem Fensterrand zu liegen)
- **Umsätze & Belege: nur Vorgemerktes grau, kein schwarzer Ladebildschirm** (Nutzer, 2026-12-14, zu 3.18.92): Mit Tausenden
  Umsätzen stockte die Liste, beim Scrollen erschien der schwarze Ladebildschirm; gewünscht: begrenzte Tabelle, weitere über Seiten
  oder einen Knopf, Auswahl aller per Haken. Der Verwendungszweck nicht grau, sondern wie Konto und Kategorie – grau nur vorgemerkte
  Umsätze. (umgesetzt in 3.18.101: die Begrenzung leistet schon die Liste aus 3.18.96 – keine Seiten darüber, sie hätte die Liste über
  alle Treffer wieder zerteilt; Verwendungszweck, Umsatzart und Kommentar nicht mehr grau; braucht der Dienst länger, bleibt
  dieselbe Seite gedimmt mit dem Hinweis darüber stehen statt schwarz)
- **Umsätze & Belege: mehrere Umsätze mit ⌘ und ⇧ wählen** (Nutzer, 2026-12-14): wie üblich – ⌘-Klick auf eine Zeile beginnt die
  Mehrfachauswahl (die Zeile und jede weitere angeklickte bekommen den Haken, ein zweiter nimmt sie heraus; auch der Umsatz, der
  gerade im Seitenfenster steht), ⇧-Klick wählt alle von der zuletzt gewählten bis zur angeklickten. Ist das Seitenfenster offen,
  zeigt es dann alle gewählten wie „Beleg hinzufügen …“. Ein Klick irgendwo in die Haken-Spalte setzt den Haken, auch knapp
  daneben. (umgesetzt in 3.18.106: wie im Finder – ⇧ auf einer gewählten Zeile nimmt die Spanne heraus, auch noch nicht geladene
  Zeilen zählen mit; ⇧ mit Enter auf einer Zelle wie der ⇧-Klick; die Kopfzeile der Haken-Spalte wie ihr Haken)
- **Parallele Chats schneller** (Nutzer, 2026-12-14: „dauert alles super lange … danach wird ewig gewartet und andere können
  nicht pushen?“; sein Vorschlag: konfliktfrei daraufgesetzt gleich veröffentlichen, Rotes auf GitHub behebt der nächste Chat):
  Nach dem Push wartet kein Chat, und keiner sperrt einen anderen. Die Zeit ging in die Neuprüfung nach dem Überholen – drei von
  vier Überholungen teilen eine Datei (meist `ROADMAP.md`, `web/app.js`, `tests/test_e2e.py`), jede davon hieß „alles neu“, während
  im Mittel alle 23 min die nächste Version kam –, in Versionen nur für die Nummer im Fahrplan (jede zwanzigste) und in GitHubs
  Warteschlange hinter dem Nachtlauf (siehe „Nachtlauf lässt Rechner für die Versionen frei“). Umgesetzt: eine Datei, die beide geändert haben und die Git ohne Konflikt
  zusammenführt, zählt wie eine der neuen Versionen – nur ihre Tests noch einmal, alles neu nur, wenn die eigenen Zeilen anders
  sind; die Nummer im Fahrplan setzt `release.py` (Platzhalter „dieser Version“ nach „umgesetzt in“). Abgewandelt: gar keine
  Nachprüfung nach konfliktfreiem Daraufsetzen – Git erkennt nur Textkonflikte, keine logischen (eine Funktion umbenannt, die
  eigene Änderung ruft den alten Namen); die Nachprüfung der gemeinsamen Dateien kostet Minuten, ein roter `main` Stunden, solange
  GitHubs Läufe hinter dem Nachtlauf warten. (umgesetzt in 3.18.107)
  Ergänzt 2026-12-25, näher an seinem Vorschlag: Bei über zehn Chats kam alle 15 min eine Version, das Nachprüfen einer Änderung an
  Seite oder Dienst dauerte 25 – sie wurde nie fertig. Dauert es länger als fünf Minuten, läuft nur noch, was zeigt, ob sich beide
  Seiten vertragen: die kurzen Testdateien, aus den langen die Tests, die eine der beiden Seiten geändert hat, und die Suche nach
  umbenannten oder entfernten Namen, die die eigene Änderung noch benutzt; den Rest prüft GitHub nach dem Push. Die erste Prüfung
  jeder Änderung bleibt vollständig. (umgesetzt in 3.18.326)
- **Umsätze & Belege: Bereich, Spalte Beleg, Reihenfolge am Tag, alle Konten** (Nutzer, 2026-12-14): Die Wahl im Menü „Bereich“
  soll gespeichert bleiben (umgesetzt in 3.18.109: je Gerät, auch über Neuladen und Updates; ein Bereich, den ein Klick auf eine
  Zahl anderswo setzt, wird nicht gemerkt). Die Spalte „Beleg“ standardmäßig so schmal, dass gerade „Beleg“ lesbar ist (umgesetzt in 3.18.113: so breit wie ihre Überschrift, gleich wie breit das Fenster; erst breiter gezogen wächst sie wie die anderen mit). Am selben
  Tag standen vorgemerkte Umsätze teils unter gebuchten (umgesetzt in 3.18.118: neueste zuerst stehen vorgemerkte über den gebuchten ihres Tages – sie werden später gebucht; eine Uhrzeit liefert MoneyMoney nicht –, sonst wie bisher in der Reihenfolge, in der MoneyMoney sie gelesen hat). Die Kontenliste neben den Umsätzen zeigte nicht alle Konten (ein
  Bargeldkonto in einer Gruppe ehemaliger Konten fehlte) – Kontor zeigte dort nur Konten, die die Bilanz nicht ausblendet (umgesetzt in 3.18.126: alle Konten des Bereichs wie in MoneyMoney, auch die in der Bilanz ausgeblendeten; ihre Umsätze standen ohnehin unter „alle Konten“; die Bilanz blendet weiter aus).
- **Bereichsleiste: Liste statt Scrollen** (Nutzer, 2026-12-14): Wird die Bereichsleiste oben (Übersicht, Bilanz, Cashflow,
  Planung) so breit, dass man scrollen müsste, stattdessen eine Auswahlliste. (umgesetzt in 3.18.111: Knöpfe, solange sie
  nebeneinander passen – die anderen Namen dabei weiter bis auf ihre ersten Buchstaben gekürzt; müsste die Leiste scrollen oder würde
  der gewählte Name gekürzt, ein Auswahlknopf so breit wie der gewählte Name; mehr Platz – Fenster, Seitenfenster des Assistenten –
  bringt die Knöpfe zurück)
- **Nachtlauf lässt Rechner für die Versionen frei** (Nutzer, 2026-12-14, zur Empfehlung aus „Parallele Chats schneller“): GitHub
  startet ihn 13–15 h zu spät, also nachmittags, und er belegte rund 4 h alle 20 Rechner, die GitHub dem Repo gleichzeitig gibt – die
  Tests jeder Version warteten so lange (am 14.12. zehn Versionen über 2 h). Jetzt höchstens 11 Jobs gleichzeitig (`max-parallel`),
  9 bleiben für die Tests einer Version. Vorgeschlagen war dazu 140 statt 170 min je Zufallsjob, damit er unter 5 h bleibt – abgelehnt:
  nichts am Umfang kürzen, kein Minutenlimit; dass er länger dauert (rund 6 h), ist ihm recht. (umgesetzt in 3.18.112) – die 11 gelten
  seit 2026-12-27 nicht mehr (siehe „Nachtlauf schneller“), der Umfang schon.
- **Seiten-Tests auch vor dem Push** (Nutzer, 2026-12-14, zur Empfehlung aus „Parallele Chats schneller“): 18 von 25 roten Läufen
  auf GitHub waren die Browser-Tests der Seiten, die nur dort liefen – jeder kostete einen weiteren Chat eine „fix ci“-Version. Bei
  geänderter Seite laufen sie jetzt auch in `release.py` (Chromium; die Safari-Engine weiter nur auf GitHub) – nur, wenn dadurch nichts
  kaputtgeht: rot unter Last noch einmal allein, erst dann rot; ohne Chromium wie bisher. Seine Frage, ob sie in den Nachtlauf
  können: sie laufen schon bei jedem Push auf GitHub, also früher; in die Nacht verlegt fiele ein Fehler Stunden später auf, nach
  weiteren Versionen darauf. Sein Wunsch: schneller, ohne Testfälle zu verlieren – gemessen, dann: die Klasse `Program` von
  `test_update_guard` (10 der 11 min) lief als ein Lauf und bestimmte jede Prüfung, die sie berührt – jetzt nach gemessener Zeit je
  Test aufgeteilt, mit einer Zeittabelle im Repo für den ersten Lauf eines frischen Klons; zwei Update-Tests lasen nebenbei 1.200
  Dateien von ESLint bzw. holten `main` von GitHub (144 s, jetzt 75 s). Fixe Wartezeiten in den Browser-Tests (285) bleiben: sie
  kosten nebeneinander kaum Wandzeit, ein Umbau brächte Wackler auf GitHub. (umgesetzt in 3.18.128)
- **Suche nach Bedeutung: das erste Mal mit voller Leistung** (Nutzer, 2026-12-15): Rund 70.000 Umsatztexte liefen gedrosselt
  (nach jedem Schub von 16 Texten eine doppelt so lange Pause) – Stunden, und der Grafikchip ging etwa einmal je Sekunde an und aus,
  das MacBook pfiff im selben Takt. Gewünscht: einmal alles ordentlich, danach nur Neues gedrosselt. Jetzt ohne Pause, solange mehr
  als 500 Texte offen sind und keine Antwort und kein Diktat läuft; danach und währenddessen gedrosselt wie bisher (Grund der
  Drosselung: Mac kühl, Grafikchip frei für die Antwort). Keine Einstellung dafür. (umgesetzt in 3.18.134)
- **Suche nach Bedeutung: das erste Mal mit halber statt voller Leistung, sichtbar in der Seitenleiste** (Nutzer, 2026-12-16):
  Mit voller Leistung lag der Grafikchip über 90 %, die Lüfter wurden laut; gewünscht: etwa halbe Leistung, ruhig doppelt so lange,
  und deutlicher sichtbar, warum der Mac gerade laut ist. Jetzt, solange mehr als 500 Texte offen sind: etwa 8 Sekunden am Stück,
  dann ebenso lange Pause (Wechsel alle paar Sekunden statt im Sekundentakt wie die alte Drosselung – das Pfeifen kam vom
  Sekundentakt); dazu eine Zeile unten in der Seitenleiste mit Fortschritt, beim Zeigen der Grund (Grafikchip, Lüfter). Nachträge
  und neben einer Antwort weiter gedrosselt wie bisher. Keine Einstellung dafür. (umgesetzt in 3.18.172)
- **Suche nach Bedeutung pausieren** (Nutzer, 2026-12-17): Das erste Durchsuchbarmachen stört beim Arbeiten (Spulenfiepen);
  gewünscht: ein Knopf zum Pausieren an der Zeile in den Einstellungen, die Zeile mit etwas Abstand zur Liste darüber. Jetzt
  „Pausieren“/„Fortsetzen“ neben der Zeile; die Pause hält bis „Fortsetzen“, auch über einen Neustart oder ein Update (Annahme,
  nicht vom Nutzer entschieden: er hat bewusst angehalten, ein Update soll das nicht aufheben); Fragen nutzen weiter, was schon
  durchsuchbar ist, der Rest nach Wörtern. (umgesetzt in 3.18.188)
- **Beleg für eine Auswahl: Wege oben, Foto nur mit Kamera** (Nutzer, 2026-12-15): Bei vielen gewählten Umsätzen stand im
  Seitenfenster erst die lange Liste, die Wege für den Beleg (Datei, Foto, Belegordner, Pfad am Mac) weit unten. Seine zwei Wege:
  die Wege nach oben (seine Wahl) oder die Liste mit eigener Bildlaufleiste – abgelehnt: eine Bildlaufleiste in der Bildlaufleiste.
  „Foto aufnehmen“ öffnete am Mac dieselbe Dateiauswahl wie „Datei wählen“ (der Browser öffnet die Kamera nur am iPhone/iPad): am Mac
  muss es funktionieren oder verschwinden; ein Bildschirmfoto wäre ihm dort noch lieber. Ein Knopf, der selbst ein Bildschirmfoto
  aufnimmt, bräuchte für Kontors Dienst die Freigabe „Bildschirmaufnahme“ in macOS (je Python-Version neu) – stattdessen Einfügen.
  (umgesetzt in 3.18.135: Wege über der Liste, ein Pfad oder eine gewählte Datei bleiben stehen, wenn sich die Auswahl ändert;
  „Foto aufnehmen“ nur am iPhone/iPad; am Mac ⌘V im Seitenfenster legt ein Bild oder eine Datei aus der Zwischenablage als Beleg ab –
  ein Bildschirmfoto mit ⌃⇧⌘4, benannt wie macOS es tut)
- **Excel-Export der Umsätze wie die Tabelle** (Nutzer, 2026-12-15): Das Datum stand als Text, Beträge ohne Währung, die Zahl der
  Belege und die ID mit zwei Nachkommastellen (die ID auch mit Tausenderpunkt); die Spalten waren fest. Gewünscht: Datum als Datum,
  Betrag mit Währung (sonst Buchhaltungsformat), ganze Zahlen ohne Nachkommastellen; Spalten entweder alle oder die angezeigten –
  gewählt: die angezeigten, in ihrer Reihenfolge (seine Erläuterung: „das, was in der Tabelle gerade angezeigt wird“; die ID zeigt die
  Tabelle nicht, also fehlt sie). Nach dem Klick auf „Excel“ tat sich sichtbar nichts: kein Hinweistext, aber der Knopf soll zeigen,
  dass gearbeitet wird und dass es fertig ist. (umgesetzt in 3.18.142: Datum als Excel-Datum, Beträge und Saldo mit € bzw. dem
  Code der Währung, Belege als ganze Zahl; der Knopf dreht sich, solange die Datei entsteht, dann kurz ein Häkchen – bei jedem
  Excel-Knopf in Kontor; ein Fehler wird gesagt statt einer leeren Datei)
- **Kontor beenden** (Nutzer, 2026-12-15): Kontor lässt sich ganz beenden – nichts läuft mehr im Hintergrund (Abgleich, Buchungsregeln,
  Assistent, Texterkennung) –, und Öffnen (Mac-App, Webseite) startet es ohne weiteren Klick wieder vollständig, mit kurzer Ladeseite;
  Beenden in den Einstellungen nach der Anmeldung (vor der Anmeldung nicht: sonst könnte es jeder, der die Seite erreicht – andere
  Benutzer des Macs, Geräte im Tailnet). Umgesetzt als Knopf unter Einstellungen → Allgemein (nur am Mac); statt des Dienstes wartet
  ein kleiner Wächter nur auf 127.0.0.1 (`standby.py`), beendet bleibt es auch über einen Neustart des Macs. Nicht dabei (auf Wunsch
  nachholbar): Wecken vom iPhone (bräuchte einen Wächter auf der Tailscale-Adresse mit Zertifikat – ein neuer Weg von außen, während „alles aus“ sein
  soll) und Beenden mit ⌘Q der Mac-App (braucht eine Änderung der Mac-App in Swift; die frühere Entscheidung „Assistent läuft immer“
  nennt, warum der Dienst ihr Ende nicht selbst erkennt). (umgesetzt in 3.18.144)
- **Hardened Runtime** (Nutzer, 2026-12-15): Kontors Programme am Mac (eigenes Python, Modell-Server, Touch-ID-Helfer, Mac-App) mit
  Apples Hardened Runtime signieren, damit kein anderes Programm desselben Benutzers sich an Kontor hängen und seinen Arbeitsspeicher
  (Datenschlüssel, Daten) lesen oder Code einschleusen kann. Grund: Die Verschlüsselung schützt die Dateien, die Sperre den Zugang
  über den Dienst – den Speicher des laufenden Kontors (auch gesperrt, etwa während der Assistent eine Antwort fertig schreibt)
  schützt erst das. Der Aufwand ist ihm egal; Bedingung: Kontor startet immer – startet eine so signierte Fassung nicht, nimmt Kontor
  von selbst die bisherige. Er probiert es einmal am Mac aus und meldet im Chat, wenn es nicht startet. Nicht dagegen: Schadsoftware,
  die Kontors Dateien vor dem Start ändert, oder Administratorrechte. (umgesetzt in 3.18.165)
- **Umsätze & Belege: nur Umsätze mit Beleg** (Nutzer, 2026-12-16): Neben „Ohne Beleg“ soll man auch nur die Umsätze mit Beleg
  zeigen können – verständlich und ohne mehr Platz. Umgesetzt als ein Knopf, der durchschaltet: ein Klick „Ohne Beleg“, ein zweiter
  „Mit Beleg“, ein dritter wieder alle; Wort, Zustand und Tooltip sagen, was gilt und was der nächste Klick tut; der Assistent kann
  die Liste ebenso zeigen. (umgesetzt in 3.18.168)
- **Umsätze & Belege: Trefferzeile, „Filter aufheben“, „Diagramm“** (Nutzer, 2026-12-16): „Filter aufheben“ stand mitten über der
  Tabelle (Zahl und Leerraum teilten sich die Breite). Jetzt steht über der Liste nur „N Umsätze“, mit gesetztem Filter
  „N Suchergebnisse“ – ohne „von M Umsätzen“ und ohne „?“ (Zeile, Sortieren und Ziehen erklärt die Hilfe) – und „Filter aufheben“
  direkt daneben. Der Schalter des Diagramms heißt „Diagramm“ statt „Kontostand“. Ersetzt „N Treffer von M Umsätzen“. Verworfen: den
  Knopf rechts in die Zeile des Diagramms zu setzen – der Nutzer fand neben der Zahl besser. (umgesetzt in 3.18.171)
- **Umsätze & Belege: anderer Umsatz bei offenem Seitenfenster** (Nutzer, 2026-12-16): Ein Klick auf einen Umsatz zeigt ihn im
  Seitenfenster, ein zweiter auf denselben schließt es – so gewollt. Ein Klick auf einen anderen Umsatz soll diesen zeigen; er tat
  nichts: Der Druck schloss das Fenster schon beim Drücken, die Seite wurde breiter, die Zeilen rutschten unter dem Zeiger weg, und
  der Klick traf keine Zeile mehr. Jetzt erscheint der andere Umsatz gleich an seiner Stelle, ohne dass das Fenster dazwischen
  schließt; ein Klick daneben schließt jedes Seitenfenster erst beim Loslassen. (umgesetzt in 3.18.173)
- **Sync-Knopf bleibt; Abgleich bei Rückkehr, Zeiten unten links** (Nutzer, 2026-12-16): Erst entschieden, „Sync“ unten in der
  Seitenleiste entfällt (Kontor gleiche ohnehin automatisch ab) und „Beenden“ tritt an seine Stelle – Bedingung: Was er in
  MoneyMoney ändert, ist kurz darauf in Kontor zu sehen, und die Zeiten unten links („Banken → MM“, „MM → Kontor“) stimmen immer.
  Zurückgenommen, bevor es veröffentlicht war: Bei ihm lief der automatische Abgleich in dieser Nacht nicht (neue Umsätze in
  MoneyMoney, Kontor zeigte weiter das alte Lesen); solange das nicht sicher läuft, bleibt der Knopf („dann drücke ich einmal
  drauf“). Damit entfällt auch „Beenden“ in der Seitenleiste (es war an den Wegfall gebunden) – Beenden bleibt unter Einstellungen
  → Allgemein. Umgesetzt: Wechselt er am Mac zu Kontor und das letzte Lesen ist länger als eine Minute her, gleicht Kontor ab – auch
  ohne neuen Kontostand (eine in MoneyMoney geänderte Kategorie sieht der Blick alle 30 s nicht); „Banken → MM“ blieb nach einem
  Abruf ohne neue Daten stehen (behoben); nach einem Neustart (etwa einem Update) nannten beide Zeiten das letzte Lesen, das etwas
  Neues brachte, statt des letzten Lesens (behoben); ein Klick während eines laufenden Abgleichs wartet auf ihn statt „läuft
  bereits“; ist die Automatik aus, steht das unten links; ein Fehler im Zeitplaner legt ihn nicht mehr still, er steht im
  Protokoll. Die Einstellungen zum Abgleich geprüft: Automatik, Abstand (30 Minuten), „Alles neu lesen“ und „Umsätze lesen“
  bleiben, nichts fehlt. (umgesetzt in 3.18.176)
- **Kontenspiegel: Gutschrift nicht eindeutig** (Nutzer, 2026-12-15): Bewusst schwere Fälle nicht abtun, sondern gerade mit
  ihnen oft testen; eine Entscheidung von ihm nur, wo sie wirklich nötig ist („weitermachen, sicher bauen“). Daraus, nach den
  Leitlinien (nichts schätzen, Kontrolle vor Komfort), ohne eigene Rückfrage: Kontor geht jede Erklärung durch, die die Bankdaten
  zulassen (welche Gutschrift zu welcher Überweisung, welche Überweisung zu welcher Buchung – keine IBAN, eine fremde Gutschrift
  gleichen Betrags, Geld, das nicht ankam). Was in jeder Erklärung gleich ist – der Tag, oder unter gleichen Buchungen wenigstens
  wie viele in jeden Monat fallen –, bucht es selbst; sonst bucht es keine der betroffenen Spiegelbuchungen von selbst: jede wartet
  mit „prüfen“ und allen möglichen Tagen (der wahre ist darunter), über ✎ wählbar, die Wahl bindet die übrigen. Auch wenn
  alle Tage einer Buchung im selben Monat liegen, denn selbst gebucht legte ihr Tag den Monat einer anderen fest. Dazu, vom
  Nutzer bestätigt („Gut, passt“): Kann eine Gutschrift noch unterwegs sein, wartet jede Buchung, deren Tag noch nicht feststeht (höchstens 5 Tage),
  statt zu fragen oder selbst zu buchen; eine Überweisung, die das Konto im anderen Bereich nennt, gilt nach dieser Frist als angekommen (verlorenes Geld käme
  als Rückbuchung zurück); eine Buchung gehört zur nächstliegenden Überweisung (gleich nahe bleiben gleichwertig, dann die
  Frage); schon Gespiegeltes liegt fest und wird nicht neu durchgerechnet. Daraus abgeleitet, ohne eigene Entscheidung des
  Nutzers: „höchstens 5 Tage“ zählt ab dem letzten Tag einer Überweisung, zu der die Buchung gehören kann (oder ihrer möglichen
  Gegenbuchung) – in dichten Serien also länger als 5 Tage nach dem eigenen Tag, nie unbegrenzt; „gilt als angekommen“ auch für
  eine Überweisung ohne IBAN (dieselbe Begründung); eine Überweisung ohne IBAN kann zu jeder Gutschrift gleichen Betrags gehören,
  die nicht nachweislich von einem anderen Konto kommt; was bei der letzten Prüfung wartete, bucht Kontor vollautomatisch selbst,
  sobald klar ist, wohin es gehört (Kontor merkt es sich mit seiner Marke); bei zu vielen Erklärungen, um jede anzusehen, gelten
  die gewählten Tage, wenn sich eine passende Zuordnung finden lässt – sonst „passen nicht zusammen“, oder, wo Kontor es nicht
  entscheiden kann, ein Hinweis, dass es nicht prüfen konnte (nie stumm, nie blockiert). Annahme, nicht vom Nutzer entschieden (ihm vorgelegt): Überweisungen
  vom selben Konto überholen einander nicht – eine Gutschrift, die das Konto nennt, gehört zu einer Zahlung, die von dort schon da
  ist; ohne die Annahme mehr Warten und Rückfragen in jeder Serie gleicher Beträge, mit ihr ein falscher Tag möglich, wenn eine
  spätere Zahlung gleichen Betrags vom selben Konto eine frühere überholt (selten: Echtzeit- neben Standardüberweisung).
  Geprüft gegen Durchprobieren aller Erklärungen und gegen Zufallswelten mit
  bekannter Wahrheit (bewusst schwer, auch Zahlungen ohne IBAN), je eigener Nachtjob.
  (umgesetzt in 3.18.177)
- **Auto-Buchungen: ✕ und „Freigeben“ ohne Rückfrage** (Nutzer, 2026-12-17): Ein Klick reicht – ✕ legt die Buchung nicht an, der
  Hinweis unten sagt, dass sie unter „Nicht gebucht“ steht (bei einem Paar: beide Seiten); „Freigeben“ bucht die markierten sofort.
  Grund: ✕ lässt sich unter „Nicht gebucht“ zurücknehmen, und „Freigeben“ ist schon die Freigabe – eigentlich sollte ohnehin
  automatisch gebucht werden. Vom iPhone bleibt Face ID wie bei jeder Änderung. (umgesetzt in 3.18.184)
- **Raum unter der Seite wie neben ihr; Scrollleiste nur mit Inhalt** (Nutzer, 2026-12-17): Unten auf jeder Seite so viel Abstand
  zum Fensterrand wie links zur Seitenleiste – gleich, ob eine Karte, eine Tabelle oder eine Textzeile die Seite beendet (vorher
  20 px plus der Außenabstand des letzten Elements: auf der Bilanz zu viel, im Cashflow eher zu wenig, unter Auto-Buchungen eine
  Scrollleiste, mit der sich kaum scrollen ließ). Eine Scrollleiste nur, wenn das Fenster für die Seite nicht mehr hoch genug
  ist. Die Fußzeile „Keine Steuerberatung.“ unter Steuer entfällt (sie steht in der Hilfe). (umgesetzt in 3.18.208)
- **Von Kontor angelegte Buchungen in Kontor löschen: abgelehnt** (Nutzer, 2026-12-17 – nur gewünscht, wenn sauber umsetzbar): Grund:
  MoneyMoneys AppleScript-Schnittstelle kennt kein Löschen von Umsätzen, und Ändern und Löschen von Buchungen bleibt in MoneyMoney
  (2026-12-11). Der Weg bleibt, ausdrücklich bestätigt: in MoneyMoney löschen → Kontor schlägt sie wieder vor (was wieder fehlt,
  bucht es nie ohne Freigabe) → ✕; danach gleicht die nächste Wertanpassung den Beteiligungswert aus. Richtig so, weil nach dem
  Löschen Folgebuchungen (Wertanpassungen, auch rückwirkend) neu stimmen müssen – lieber zu viel vorschlagen als zu wenig, der Wert
  der Beteiligung muss immer stimmen. Ebenso bestätigt: eine abgelehnte Wertanpassung lässt die Differenz offen, sie kommt im
  nächsten Monat erneut als Vorschlag, bis der Wert stimmt.
- **Umsätze & Belege: Kontostände in der Kontenliste ausblendbar** (Nutzer, 2026-12-17): Die Kontostände neben den Konten sind
  gut und bleiben der Standard, sollen sich aber ausblenden lassen – über einen Knopf rechts neben „Konten“. Umgesetzt als Auge
  (wie das Auge der Bilanz für ausgeblendete Zeilen): ein Klick blendet alle Kontostände und Gruppensummen der Liste aus, ein zweiter
  wieder ein; Tooltip und Name sagen, was der Klick tut; jedes Gerät merkt es sich. Nur die Liste – Tabelle, Saldo und Diagramm
  bleiben. (umgesetzt in 3.18.186)
- **Beteiligungen auf- und zuklappbar wie Darlehen** (Nutzer, 2026-12-17): Damit „Konten & Regeln“ übersichtlich bleibt. Jede
  Gesellschaft ist eine zugeklappte Zeile wie ein Darlehen – Name, Anteil, → Beteiligungskonto, rechts „✓ aktuell“ bzw. „N Buchungen
  offen“; ein Klick klappt die Felder auf, und so bleibt sie, wenn die Seite neu gezeichnet wird. Ersetzt die Karte, in der alles
  offen stand. (umgesetzt in 3.18.189)
- **Kontenspiegel: Kontostände prüfen** (Nutzer, 2026-12-17 – „wenn Konten gespiegelt werden, sollte ja auch der Kontostand gleich
  sein“): Ein Spiegel in beide Richtungen meldet, wenn sich die beiden Kontostände in MoneyMoney nicht zu null ergänzen – mit beiden
  Konten und dem Unterschied auf den Cent, unter „Auto-Buchungen“ und an der Zeile des Spiegels. Daraus abgeleitet, ohne eigene
  Entscheidung des Nutzers: Was noch zu spiegeln ist (vorgeschlagen, wartend, aus dieser Freigabe genommen, älter und ihm überlassen),
  zählt als gebucht; Wertanpassungen einer Beteiligung zählen nicht; eine abgelehnte Spiegelbuchung („Nicht buchen“) erklärt keinen
  Unterschied – sie lässt die Stände auseinander, das wird gesagt; mit einem Bankkonto auf einer Seite (nur in eine Richtung) kein
  Vergleich, denn sein Stand enthält, was vor der ersten gelesenen Buchung lag; ist eine Buchung schon als doppelt, verschwunden
  oder geändert genannt, nicht noch einmal als Unterschied. (umgesetzt in 3.18.197)
- **Gegenbuchungen** (Nutzer, 2026-12-17 – „immer wenn … ein Umsatz auf meinem GbR-Konto landet, und das von einer gewissen IBAN
  kommt, … soll ein Vorschlag erzeugt werden, dass daraus eine Gegenbuchung im Kapitalkonto erstellt wird“; „nie vollautomatisch
  buchen, auch wenn vollautomatisch buchen aktiv ist“; auch für fremde Konten, etwa das Kapitalkonto des Mitgesellschafters mit
  allen seinen IBANs; die zirkuläre Verbindung mit dem Kontenspiegel beachten): eigene Regelart unter Buchungsregeln, losgelöst vom
  Kontenspiegel. Eine Regel: Konto, Gegen-IBANs, Zahlungen (alle, nur Eingänge, nur Ausgänge), „Gegenbuchung in“ (ein Offline-Konto),
  „Buchen ab“, Kategorie. Für jede Zahlung des Kontos mit einer dieser IBANs schlägt Kontor im Zielkonto denselben Betrag mit
  umgekehrtem Vorzeichen vor – am Tag der Zahlung, Gegenpartei wie in der Zahlung, markiert `#kontor-gb-<Nummer der Zahlung>`.
  Nur IBANs, keine Namen (vom Nutzer bevorzugt; eindeutig). Nie vollautomatisch: vollautomatisch plant Kontor für sie nichts, auch
  nicht beim Freigeben anderer Vorschläge. Zirkularität, selbst entschieden: erst die Kontenspiegel, dann die Gegenbuchungen; eine
  Zahlung gilt als gegengebucht, wenn im Zielkonto eine Buchung über den umgekehrten Betrag bis 7 Tage entfernt steht (von Hand, aus
  einem Spiegel, auch ein Spiegelvorschlag desselben Laufs; jede nur für eine Zahlung) – so verschwindet der zweite Vorschlag, sobald
  der Spiegel den freigegebenen ersten auf die andere Seite bringt, und zwei Regeln mit demselben Zielkonto schlagen eine Zahlung nie
  zweimal vor. Zielkonto kein Darlehens- und kein Beteiligungskonto (Seiten eines Kontenspiegels erlaubt); dieselbe IBAN in zwei
  Regeln eines Kontos und derselben Richtung ist ein Fehler, eine IBAN, die auch ein Darlehen dieses Kontos erkennt, ein Hinweis.
  Kontor ändert und löscht nichts: verschwundene, doppelte oder geänderte Zahlungen werden gemeldet. Die Steuer zählt Gegenbuchungen
  wie Umbuchungen. Der Kontostandsvergleich des Spiegels zählt geschriebene, noch nicht zurückgelesene Buchungen als gebucht.
  Nach der unabhängigen Prüfung, selbst entschieden: Buchungen im Zielkonto gehen an die nächstgelegene Zahlung (alle Paare, die
  nächsten zuerst; auch ältere und abgelehnte Zahlungen nehmen teil, damit keine die Buchung einer anderen nimmt); eine Buchung über
  den Betrag, die zu keiner Zahlung gehört, bis 31 Tage entfernt, nennt der Vorschlag (etwa beide Enden einer Überweisung über 7 Tage
  auseinander); eine von MoneyMoney neu eingelesene Zahlung (neue Nummer, bis 3 Tage verschoben) behält ihre Gegenbuchung; eine
  Kontor-Markierung im Text des Absenders schließt eine Zahlung nicht aus; „Ergänzen“ eines Einstellungspakets ersetzt eine Regel nur
  bei gleichem Konto und Zielkonto (die Gegen-IBANs reisen im Paket mit – die Hilfe sagt es). Abgelehnt: ein Hinweis, wenn sich nur der
  Tag der Zahlung verschiebt – den Tag kann man beim Freigeben ändern, der Hinweis wäre dann falsch.
  (umgesetzt in 3.18.206)
- **Gegenbuchungen: Text der Zahlung nicht kürzen** (Nutzer, 2026-12-17 – „Nicht nötig“): Abgelehnt, den Text einer
  Gegenbuchung auf die erste Zeile der Zahlung zu kürzen. Anlass war, dass die Markierung `#kontor-gb-…` am Ende eines langen
  Banktexts in MoneyMoneys Umsatzliste außer Sicht gerät; sie wirkt dort trotzdem. Die Vorschlagsliste unter „Auto-Buchungen“ zeigt
  die Markierung bei keiner Art, gebucht wird nie ohne sie.
- **Bilanz, Cashflow, Planung: der laufende Monat trägt seinen Stand im Kopf** (Nutzer, 2026-12-17): Über dem laufenden Monat stand
  nur „Dez 26“ – missverständlich, ob Planwerte darin sind. Gewünscht: das Datum, mindestens als Tooltip, besser im Kopf, kurz
  (tt.mm.jj). Umgesetzt: der Kopf zeigt statt des Monats den Tag (etwa „17.12.26“), der Tooltip „Ist bis 17.12.26 (Stand der Daten
  aus MoneyMoney), ohne Plan“; der Tooltip des laufenden Jahres nennt den Tag ebenfalls. Selbst entschieden: der Tag ist der letzte
  Abruf der Banken in MoneyMoney, den Kontor gelesen hat (ohne Bankkonten: der Abgleich), nie später als der Tag der Zahlen –
  so viel enthalten sie wirklich, nicht bloß „heute“. Der Monat ergibt sich aus der Stellung der Spalte. (umgesetzt in 3.18.190)
  Liegt der letzte Abruf noch im Vormonat (am 1.1. stand „31.12.26“ hinter „Σ 2026“ über dem Januar – vom Nutzer als Fehler gemeldet),
  steht im Kopf der Monat („Jan 27“), der Tag nur im Tooltip. Selbst entschieden: Ein Jahr aus nur einem Monat (Januar) hat keine
  Summenspalte – „Σ 2027 · 1 Mon.“ wiederholte nur ihn, wie in der Bilanz. (umgesetzt in 3.19.7)
- **Depotkäufe: eine Spar-Kategorie für mehrere Depots** (Nutzer, 2026-12-17 – „muss ich überhaupt kategorisieren? … muss ich
  ein Zielkonto angeben? … Soll ich eine Kategorie pro Konto anlegen?“; Anlass: eine Antwort des Assistenten, die ein Zielkonto für
  die ganze Kategorie empfahl, obwohl darin auch eine Rentenversicherung lief): Kauf und Verkauf zwischen Verrechnungskonto und
  Depot (nur Kontostände) sollen im Cashflow sauber zählen, auch kurzfristig. Es bleibt: Kategorie mit Sparen & Anlegen ist der
  sichere Weg (Kauf −, Verkauf + in derselben); ohne erkennt Kontor nur Umsätze, die ein Wertpapiergeschäft nennen. Selbst
  entschieden (zurückzunehmen auf Wunsch): Nimmt nicht schon das einzige Depot des Bereichs das Geld, geht eine Zahlung unter
  einer Spar-Kategorie ohne Gegen-IBAN (Sparplan oder Order, die die Bank vom Konto bei ihr ausführt) von selbst in das eine
  Konto ohne Umsätze bei der Bank des zahlenden Kontos (Depot bzw. Festgeld, wo der Text es sagt) – dieselbe Regel wie ohne
  Kategorie; damit reicht eine Kategorie für alle Depots, keine je Depot nötig. Mit Gegen-IBAN bleibt es ein Vorschlag (Geld an
  eine andere Bank kann mehr sein als das Depot dort). Die Zeile der Kategorie bleibt eine (Schlüssel von Plan und Budget); gehen
  ihre Zahlungen so in verschiedene Konten, nennt sie keines. Dazu: Der Assistent erwähnt eine fehlgeschlagene Markierung nicht
  mehr in der Antwort, und die Beschreibung der Empfänger sagt ihm, dass ein Firmenname bei einem Broker meist ein Wertpapier ist,
  keine Ausgabe. (umgesetzt in 3.18.192)
- **Assistent: mitscrollen nur, wenn ganz unten** (Nutzer, 2026-12-17): Während der Assistent antwortet, folgt der Chat dem neuen
  Text nur, solange der Balken ganz unten steht; nach oben geschoben – auch nur ein Stück, zum Mitlesen – bleibt er stehen, bis man
  wieder ans Ende scrollt. Beim Absenden einer Frage (Beginn der Antwort) geht es nach unten. Grund: jedes neue Wort zog den Chat
  zurück, solange er weniger als 80 px über dem Ende stand. Ebenso der Kasten der Gedanken (vorher 12 px). (umgesetzt in 3.18.195)
- **Empfehlung: je Anlage eine Spar-Kategorie** (Nutzer, 2026-12-17 – „Dann wäre der optimale Vorschlag doch ‚Depotbewegungen
  TR‘ – also man braucht eine Kategorie pro Depot … ERGO ist ja wie ein Depot“): Die empfohlenen Kategorien und die Hilfe raten
  zu je einer Unterkategorie unter Sparen & Anlegen je Anlage (je Depot, je Rentenversicherung, Bausparvertrag) mit ihrem Konto
  als Zielkonto, statt „eine Kategorie reicht“. Grund: eindeutig ohne Raten (keine Bankleitzahl, IBAN oder Wörter nötig),
  nachvollziehbar, und jede Anlage hat ihre eigene Zeile im Cashflow und in der Planung – eine gemeinsame Zeile nennt kein Konto,
  wenn ihre Zahlungen in verschiedene gehen. Wo „fehlt – bitte wählen“ steht, wählen. Die Erkennung über die Bank des zahlenden
  Kontos (3.18.192) bleibt für alle, die nur eine Kategorie führen. (umgesetzt in 3.18.196)
- **Kontor schnell, auch beim Blattwechsel** (Nutzer, 2026-12-17): Kontor soll schnell reagieren; wer das Blatt wechselt, soll
  nicht erst warten. Erster Schritt, gemessen an einer erfundenen Welt seiner Größe (190 000 Umsätze): Neuberechnung nach einem
  Abgleich ohne die Zuordnung je Zahlung zwischen Bereichen und ohne das Lesen der Kategorienamen je Buchung (einmal je Kategorie);
  der Status, den die Seite während eines Abgleichs jede Sekunde holt, nennt die wartenden Buchungen nur noch als Zahl (2,2 MB →
  1 KB); Kategorisieren behält die Wörter jedes Umsatzes von Lesen zu Lesen, solange sein Text gleich bleibt; das Protokoll nennt
  je Bericht die Zeit je Bereich und Teil und den höchsten Speicher des Dienstes. (umgesetzt in 3.18.209) Weiter, sobald eine
  Diagnosedatei zeigt, wo es auf seinen Daten hängt (dort 12–19 s je Bericht, fast alles im Hauptbereich mit 300 Monaten; die
  erfundene Welt braucht 5 s): dort ansetzen; außerdem baut jede Zuordnung unter Kategorisieren den ganzen Bericht und die
  Vorschläge neu.
- **Tempo bei großen Datenmengen: erst messen, dann von oben beheben** (Nutzer, 2026-12-25): bisher wurde nur an einzelnen Stellen
  optimiert, es fehlte das Gesamtbild. Ziele bei 100.000 Umsätzen (zehn Jahre, 100 Konten, 10 Bereiche, 300 Kategorien, 20
  Immobilien): jede Seite unter 1 s, Bereichswechsel und Suche unter 200 ms, Abgleich ohne neue Umsätze unter 2 s, Wachstum
  höchstens linear. Zuerst das Verfahren (nur Geändertes neu, einmal lesen statt je Zeile, Ausschnitt statt ganzer Liste), nur
  Standardbibliothek; Zahlen auf den Cent gleich, Zwischenspeicher nie veraltet und nie unverschlüsselt auf der Platte, Verhalten
  und Aussehen unverändert; je Bremse eine kleine Version mit Messwerten. Werkzeuge und Regeln: `docs/rules/tests.md`, „Große
  Datenmengen“ (umgesetzt in 3.18.315: Messwelt, Werkzeug, Wachstumstest, die Prüfung unter Auffällig).
  Rangliste bei 100.000 Umsätzen, vor dem Beheben gemessen: Neuberechnung nach einer neuen Buchung oder Zuordnung 13–15 s, ganz ohne
  Änderung 5–6 s · Umsätze als Excel 4,7 s · Vorschläge und Auffälliges neu 4–5 s · Steuerformular 2,0 s, Steuerpaket 1,3 s · Abgleich ohne
  neue Umsätze 1,6–2,2 s · Übersicht 1,0 s und ihr Bereichswechsel 0,64 s (Erinnerungen) · Suche 0,75–0,8 s (davon 0,35 s warten auf
  das Tippende) · Positionen 0,75 s · der Bericht für die Seite 0,5 s, ebenso jeder Excel-Export · Bereichswechsel der Planung
  0,2–0,33 s. Alle übrigen Seiten stehen in unter 0,35 s, Scrollen ruckelt nicht (längste Pause 17 ms), Speicher 0,5–0,9 GB.
  Behoben, Zahlen vorher → nachher auf derselben Maschine: Neuberechnung nach einer neuen Buchung 15,2 → 7,3 s, nach einer Zuordnung
  17,3 → 6,2 s, nach einer Einstellung 5,0 → 1,0 s, ohne Änderung 5,1 → 2,4 s, der erste Bericht 12,3 → 6,2 s (umgesetzt in 3.18.324).
  Bewusst nicht: Pythons Speichersuche (`gc`) seltener laufen lassen – brächte beim Abgleich ein Fünftel, stünde dafür in der
  Prüfung vor dem Update als kritische Änderung.
  Danach die Umsätze als Excel 4,5 → 2,6 s: jede Zeile einmal und ohne Umwege geschrieben (umgesetzt in 3.18.331).
  Danach die Seiten: was der Dienst ausgerechnet hat, behält er im Arbeitsspeicher, solange sich nichts ändert, worauf es beruht –
  erneut geöffnet Steuerformular 850 → 3 ms, Steuerpaket 490 → 4 ms, Positionen 790 → 3 ms, Voranmeldung 200 → 6 ms, Excel-Dateien
  410–510 → 7–80 ms, die Erinnerungen der Übersicht 1,8 s → 14 ms, der Bericht für die Seite 480 → 110 ms (umgesetzt in 3.18.345).
  Danach die Suche unter Umsätze & Belege: vom letzten Buchstaben bis zum Ergebnis 0,75–0,8 s → 0,17–0,2 s (am Dienst 340 → 45 ms:
  jeder Text einmal vorbereitet, Wort für Wort über alle Zeilen; gesucht wird sofort statt nach 0,35 s, immer nur eine Suche zugleich);
  Bereichswechsel der Planung bis 0,33 → 0,2 s (umgesetzt in 3.18.365).
  Danach der Abgleich: MoneyMoneys Antwort ist XML (bei 100.000 Umsätzen rund 100 MB), allein das Zerlegen kostete 6 s – die Messwelt
  lieferte fertige Daten und zeigte das nicht, jetzt antwortet sie wie MoneyMoney. Zerlegt wird nur noch, was sich seit dem letzten Lesen
  geändert hat: ohne neue Umsätze 4,6–5,7 → 1,2–2,0 s, mit einem neuen 5,5 → 2,8–3,7 s, alles neu gelesen 8,3 → 4,8 s (umgesetzt in 3.18.387).
  Eine erneute Messung danach zeigte Fristen und Bereichsbericht bei 30 s: die Mahnungen hatten die Mietkonten aller 20 Immobilien für
  jede einzelne neu gerechnet; jetzt einmal für alle: 31 → 2,1 s, erneut geöffnet unter 0,1 s (umgesetzt in 3.18.389).
  Dazu die Zahlungen, die eine offene Miete sein könnten: einmal nach Zahler, Betrag und Namen geordnet statt je Vertrag alle
  durchgesehen (1,1 → 0,35 s, auch bei jeder Neuberechnung), die Voranmeldung eines Jahres liest nicht mehr alle zehn, der
  Jahreswechsel sieht je Zahlung nur ein Jahr ihrer Reihe an statt der ganzen (wuchs quadratisch mit den Jahren), und Fristen
  und Hinweise rechnet Kontor nach jedem Abgleich im Hintergrund vor – die Übersicht wartet nicht mehr darauf. Der Wachstumstest
  hatte nur die Umsätze verdoppelt, jetzt auch die Immobilien (umgesetzt in 3.18.391).
  Danach noch einmal die Neuberechnung (auf einer langsameren Maschine, 100.000 Umsätze, je einmal gemessen): nach einer Zuordnung 12,8 → 9,2 s,
  nach drei neuen Umsätzen 14,5 → 12,7 s, nach einer Einstellung 5,0 → 3,1 s, ohne Änderung 5,0 → 3,2 s. Wie die Umsatzsteuer der
  Kategorien gelesen wird, baute jeder Umsatz neu, was neben der Bank bezahlt wurde, jede Immobilie neu – jetzt je einmal je Bericht;
  die Mietkonten nur noch, wenn sich etwas ändert, was sie lesen (Umsätze, Verträge, Briefe, Index, Tag, letzter Abruf der Bank), nicht
  bei jeder Zuordnung (umgesetzt in 3.19.8).
  Bewusst nicht: die Konten der Buchungsregeln auf einmal statt einzeln lesen – gleich schnell, MoneyMoney müsste aber doppelt so viel liefern.
  Stand: bei 100.000 Umsätzen jede Seite unter 0,35 s, Bereichswechsel und Suche um 0,2 s, Abgleich ohne neue Umsätze meist unter 2 s
  (gleich nach einer großen Neuberechnung bis 2,6 s) – ohne die Zeit, die MoneyMoney selbst für seine Antwort braucht (nur am Mac messbar:
  steht im Protokoll, „MoneyMoney exportTransactions“). Bei 300.000 gut dreimal so lang, also linear: jede Seite unter 0,8 s, Suche
  0,2–0,4 s, Abgleich 5–10 s,
  Neuberechnung nach einer neuen Buchung 21 s (bei 100.000: 7 s; im Hintergrund, die Seiten stehen derweil). Bewusst nicht: die
  Berichte der Bereiche einzeln behalten und nur den der neuen Buchung neu rechnen – sie lesen quer durch alle Bereiche (Beteiligungen,
  Umbuchungen, Firmenwerte), das Risiko veralteter Zahlen ist größer als der Gewinn, wenn fast alles in einem Bereich liegt.
- **Buchungsregeln: was gebucht ist, auf einen Klick** (Nutzer, 2026-12-17 – „diese kleine hellgraue Zeile überall klickbar
  machen“; die Gegenbuchungen „sollte auch so heißen“: Gegenbuchungsregeln oder Auto-Gegenbuchungen): Jede Regel nennt, wie viele
  Buchungen sie schon gebucht hat – Darlehen und Beteiligungen „N gebucht“, Kontenspiegel „N gespiegelt“, Gegenbuchungsregeln
  „N gegengebucht“ –, und ein Klick darauf zeigt sie in der Seitenansicht, die neuesten zuerst (höchstens 300). Selbst entschieden:
  gezählt und gelistet ist genau, was die Regel als gebucht zählt – Kontors Buchungen und die von Hand eingetragenen, für die sie
  deshalb nichts bucht (gekennzeichnet „von Hand“; ein Vorschlag desselben Laufs, der schon zählt: „vorgeschlagen“); ein von Hand
  gebuchtes Paar eines Spiegels mit der Buchung im zweiten Konto. Name „Gegenbuchungsregeln“ (der erste Vorschlag; „Gegenbuchung“
  bleibt die einzelne Buchung), der Knopf daneben „Regel hinzufügen“ (passt am iPhone in die Zeile). Am iPhone steht der Zustand
  einer zugeklappten Regel in einer eigenen Zeile unter dem Namen, damit der Name lesbar bleibt. (umgesetzt in 3.18.217)
- **Gegenbuchungsregeln: Name und mehrere IBANs sichtbar** (Nutzer, 2026-12-17 – „sollten mehrere mögliche IBANs pro Regel
  erlauben (sonst muss ich für dieselbe Regel mehrere anlegen). Und die Regeln sollten jeweils benannt werden können (wie bei
  Darlehen auch)“): Mehrere IBANs gingen schon (mit Semikolon in einem Feld), das war nur nicht zu sehen. Jetzt je IBAN ein Feld,
  ein leeres steht immer am Ende und ein neues erscheint, sobald man in das letzte tippt; ein geleertes Feld verschwindet beim
  Verlassen, mehrere auf einmal eingefügte werden je ein Feld. Dazu ein frei wählbarer Name wie beim Darlehen (leer: der Name des
  Kontos, grau im Feld) – im Kopf der Regel, unter „Auto-Buchungen“ („Gegenbuchungsregel „…““) und in den Hinweisen der Prüfung.
  Der Name hält, wie der eines Darlehens, die Internetsuche fern (Filter gegen eigene Daten). (umgesetzt in 3.18.218)
- **„Sync“ liest alles neu, dreht sich nur dabei** (Nutzer, 2026-12-17): Eine in MoneyMoney geänderte Kategorie eines Umsatzes,
  der älter als 30 Tage ist, erschien nicht in Kontor (ein Abgleich liest nur die letzten 30 Tage, komplett erst alle 30 Tage),
  und „Alles neu lesen“ scheiterte mit „Leere Antwort von MoneyMoney“. Seine Entscheidung: Neben dem automatischen Abgleich
  braucht man den Sync-Knopf kaum noch, also liest er künftig immer alles neu (ebenso ⇧⌘R und „Jetzt synchronisieren“; „Alles
  neu lesen“ als eigener Knopf entfällt) und dreht sich nur bei diesem eigenen Lesen, nicht mehr mit jedem automatischen Abgleich
  (der steht weiter unten links). Läuft gerade ein Abgleich, folgt das komplette Lesen gleich danach. Die leere Antwort: MoneyMoney
  gibt sehr viele Umsätze auf einmal nicht heraus – Kontor liest dann in Teilen (Zeitraum halbiert, bis auf einen Monat; das
  nächste Lesen gleich in Teilen); sie hätte auch jedes fällige komplette Lesen des automatischen Abgleichs scheitern lassen.
  Nicht gewählt (vorgeschlagen): komplett lesen bei jeder Rückkehr zu Kontor oder täglich – ihm reicht der Knopf. (umgesetzt in
  3.18.219)
- **Gegenbuchungsregeln: IBAN aus einem Konto** (Nutzer, 2026-12-17 – „dass man da so einen kleinen Pfeil … hat, wo sich eine
  Liste öffnet, wo ich dann ein Konto wählen kann“; „wenn die IBAN … zu einem … Konto … gehört, dann soll das immer … neben der
  IBAN ausgegraut angezeigt werden“): Rechts in jedem IBAN-Feld ein Pfeil; er listet die Konten mit IBAN, je Bereich unter dessen
  Namen (Reihenfolge der Bereiche, darin die von MoneyMoney), und setzt die IBAN des gewählten Kontos in dieses Feld. Gehört eine
  eingetragene IBAN zu einem deiner Konten, steht dessen Name grau im Feld neben ihr. Selbst entschieden: das eigene Konto der Regel
  und IBANs, die schon in einem anderen Feld stehen, fehlen in der Liste; ohne Konto mit IBAN kein Pfeil; ↓ im leeren Feld oder
  ⌥↓ öffnet die Liste, ↑/↓ wählen darin, Esc zurück zum Pfeil; eine IBAN wird beim Verlassen des Felds so geschrieben, wie Kontor
  sie vergleicht (ohne Leerzeichen, Großbuchstaben). (umgesetzt in 3.18.223)
- **Cashflow: ✱ nur, wo die Spalte abweicht** (Nutzer, 2026-12-18): Gleichen sich Abweichungen von der Bilanz innerhalb einer
  Spalte aus (Geld in Transit: im einen Monat +100 €, im anderen −100 €; das Jahr zeigt 0 €), steht an Veränderung Zahlungsmittel
  kein ✱ – nur bei einer Abweichung ungleich 0. Selbst entschieden: ebenso an Veränderung Nettovermögen; die Zeile „Abgleich mit
  der Bilanz“ zeigt die Spalte weiter mit 0 und den Buchungen dahinter. (umgesetzt in 3.18.226)
- **Gegenbuchungsregeln: mehrere Konten** (Nutzer, 2026-12-17 – „die gleiche Regel vielleicht in mehreren Konten anwenden …
  Also der Bereich ist nur einer, aber ich kann daneben mehrere Konten auswählen und nicht nur eins“): Neben dem Bereich ein
  Aufklappfeld mit einem Haken je Konto des Bereichs; die Regel gilt für jedes angehakte Konto (Gegen-IBANs, Richtung, Ziel, Buchen
  ab und Kategorie gemeinsam). Selbst entschieden: gespeichert als Liste `accounts` (alte Regeln mit `account` gelten weiter); ein
  anderer Bereich hakt alles ab; leerer Name = die Namen der Konten; fehlt ein Konto, gilt die Regel für die übrigen (mit Hinweis);
  ein Konto in anderer Währung als das Ziel fällt mit Hinweis heraus; Ziel nie eines der Konten. (umgesetzt in 3.18.227)
- **Buchungsregeln: gebuchte Buchungen unter Umsätze & Belege** (Nutzer, 2026-12-17 – „oben eine Option zu Umsätze und Belege zu
  wechseln, wo dann ein Filter gesetzt wird, wo mir nur diese Buchungen angezeigt werden“): Im Seitenfenster „… gebucht“ einer Regel
  oben „In Umsätze & Belege öffnen“ – die Seite mit genau diesen Buchungen (alle anderen Filter aus, der Filter mit Regel und Zahl
  benannt, ✕ nimmt ihn weg). Selbst entschieden: nur, was schon in MoneyMoney steht (nicht „vorgeschlagen“); höchstens die neuesten
  5000 (der Filter steht in der Adresse); das Seitenfenster „… offen“ behält „Zur Freigabe“ – diese Buchungen gibt es in MoneyMoney
  noch nicht. (umgesetzt in 3.18.229)
- **Buchungsregeln: Kontenspiegel zuklappbar** (Nutzer, 2026-12-18 – „Kontenspiegelregeln sollten ebenfalls minimiert werden
  können, genauso wie … bei Darlehen, Beteiligungen und Gegenbuchungen … standardmäßig verkleinert … eventuell noch Einstellungen
  hinzufügen, die du für sinnvoll erachtest“): Jeder Kontenspiegel eine zugeklappte Zeile wie ein Darlehen; der Kopf nennt die
  beiden Konten („A ⇄ B“), die Richtung und den Stand. Selbst entschieden: aufgeklappt Konto A, Konto B, Buchen ab und neu die
  Kategorie der gespiegelten Buchungen (gab es bisher nur über den Assistenten); entfernen wie bei den anderen Regeln unten
  („Regel entfernen“ statt ×); ein neuer Spiegel offen, einer mit Fehler öffnet sich beim Speichern; keine weiteren
  Einstellungen (Name, an/aus, Richtung) – der Kopf benennt ihn eindeutig, die Richtung folgt aus den Konten. (umgesetzt in 3.18.231)
- **Gedrückt halten statt Rückfrage; Übergänge wie bei Apple** (Nutzer, 2026-12-18, zu einem Video „10 High Craft Transitions“ –
  „gerade bei solchen Sachen, wo eigentlich man sicherheitshalber nochmal bestätigen sollte, macht zum Beispiel das Hold to Confirm
  Sinn … Es soll nicht verspielt wirken, nichts Unnötiges“): Was in MoneyMoney bucht oder viele Umsätze auf einmal ändert, löst
  erst ein Knopf aus, den man knapp eine Sekunde gedrückt hält (er füllt sich; früher losgelassen: nichts) – kein Fenster mit
  Rückfrage. Ergänzt „Auto-Buchungen: ✕ und „Freigeben“ ohne Rückfrage“ (2026-12-17): Freigeben bleibt ohne Fenster, wird aber
  gehalten. Selbst entschieden: gehalten werden Freigeben (Auto-Buchungen), In MoneyMoney buchen (Buchung von Hand; der Betrag
  steht nach dem Verlassen des Felds so im Feld, wie Kontor ihn liest – das ersetzt die Angaben der Rückfrage), Kategorie zuweisen
  (Auswahl), Wahrscheinliche übernehmen, Meine eintragen (Konflikte), Rückgängig (Eingetragen) und die Karte des Assistenten, wenn
  sie Buchungen freigibt oder Kategorien einträgt; einzelnes Zuordnen und „Übernehmen“ unter Auffällig bleiben ein Klick
  (Routinearbeit, unter Eingetragen zurücknehmbar, gewollt flüssig); Rückfragen, die etwas erklären oder eine Wahl lassen (eine
  Kategorie in MoneyMoney ersetzen, Löschen, Zurücksetzen, Deinstallieren), bleiben Fenster (Apples Richtlinien: Warnung vor
  Folgenschwerem). Tastatur: Leertaste oder Enter halten; VoiceOver und Sprachsteuerung lösen direkt aus (ohne Drücken kein
  Versehen). Aus dem Video außerdem, was Apples eigene Bedienelemente ohnehin tun: der Knopf eines Schalters streckt sich beim
  Drücken, die Wahl eines Segment-Knopfs gleitet hinüber, das Menü eines Rechtsklicks öffnet aus dem Zeiger heraus – alles kurz,
  bei „Bewegung reduzieren“ ohne. Nicht übernommen: Magnet-Knopf, Neigen beim Ziehen, aufklappende Suche, Platzhalter beim Laden
  (verspielt oder ohne Nutzen – Kontor lädt lokal). (umgesetzt in 3.18.232)
- **Was oft geschieht, ohne Übergang** (Nutzer, 2026-12-18, zu einem zweiten Video „10 Design tips for better UI/UX“ – „vielleicht
  ist etwas davon sinnvoll“): Selbst entschieden nach „je häufiger, desto weniger Animation“ und Apples Verhalten am Mac: eine Seite
  kommt sofort (das Einblenden von 0,2 s bei jedem Seitenwechsel entfällt – macOS wechselt Bereiche ohne), das Menü eines
  Rechtsklicks erscheint mit der Maus sofort wie in macOS, am iPhone öffnet es weiter aus dem Finger wie in iOS. Bleibt, weil vom
  Nutzer so gewollt: das Ausblenden einer erledigten Zeile (0,5 s, „Auffällig … „Behalten“ blendet aus“, 2026-12-14). Schon da:
  Rückfragen dunkeln die Seite ab (Fokus), „wird geladen“ erst nach 400 ms und Zuordnen wirkt sofort (Antwort unter 400 ms), ✓ nach
  einem Download (Bestätigung). Nicht übernommen: Gummiband am Rand (Safari hat es selbst), Masken-Einblendung und
  Symbol-Überblendung (Schmuck), aufziehende Detailkarte (das Seitenfenster ist Apples Muster dafür), größere Tippziele (Fitts –
  entschieden: am iPhone so groß wie am Mac), weniger Einträge in Menüs (Hick – sie sind schon kurz). (umgesetzt in 3.18.233)
- **Steuer: Jahr nach Zahlung, Rechnungsdatum, Belegart, Umsatzsteuer, Paket für den Steuerberater** (Nutzer, 2026-12-18 –
  „ich will am Ende die Steuer möglichst einfach machen können“; „der Steuerbereich muss sehr gut strukturiert sein … für den
  Steuerberater, für mich, für ELSTER“): Seine Annahme, das Rechnungsdatum bestimme das Steuerjahr, gilt nicht: privat und in der
  GbR (Überschussrechnung, § 11 EStG) zählt die Zahlung nach Buchungstag (nicht Wertstellung) – so rechnet die Steuerseite schon.
  Entschieden, in dieser Reihenfolge, je Teil eine kleine Version:
  1. Jahreswechsel (10-Tage-Regel): regelmäßige Zahlungen vom 22.12. bis 10.01. (Miete, Hausgeld, Zinsen, Beiträge) zählen im Jahr,
     zu dem sie gehören. Kontor schlägt das Jahr vor, verschoben wird erst nach seiner Wahl – einzeln, alle Vorschläge auf einmal
     oder „auch künftig“ als Regel für die Zahlungsreihe; nur privat und für Personengesellschaften (wer bilanziert, nicht). Selbst
     entschieden: im Voraus gezahlt (Miete, Beiträge) gehört der Dezember-Zahlung ins neue Jahr, nachträglich gezahlt (Zinsen,
     Gebühren) der Januar-Zahlung ins alte; der Monat im Verwendungszweck geht vor; die Dezembermiete, erst im Januar gezahlt, ist
     kein Fall (Anfang Dezember fällig); kein Fall: Lohn, Kapitalerträge, Spenden, Kirchensteuer, Steuern, Geld an oder von
     Gesellschaftern. (umgesetzt in 3.18.235)
  2. Belegart „Rechnung“ oder „Unterlage“ (Vertrag, Info), von Kontor vorgeschlagen; Rechnungsdatum freiwillig – leer bleibt leer,
     Kontor schlägt eins aus dem Beleg vor, und die Steuerseite meldet deutlich, wo es noch fehlt (Aufarbeitungsbedarf). Selbst
     entschieden (zurückzunehmen auf Wunsch): ohne Wahl ist der Beleg eines Umsatzes eine Rechnung, im Zweifel auch der gelesene
     (eine Unterlage bleibt sichtbar in der Liste, eine verkannte Rechnung fiele still heraus); ein Datum schlägt Kontor nur vor, wo
     der Beleg es direkt hinter „Rechnungsdatum“ (oder „Datum“) nennt oder nur eines hat, ohne Liefer-, Fälligkeits- oder
     Auftragsangabe daneben – lieber keins als ein falsches. (umgesetzt in 3.18.243)
  3. Umsatzsteuer-Voranmeldung monatlich für die GbR, die zur Umsatzsteuer optiert (die andere nicht): Werte je ELSTER-Kennzahl zum
     Übertragen; die Vorsteuer nach Rechnungsdatum, ohne eines nach Buchungstag mit Hinweis. Selbst entschieden (zurückzunehmen auf
     Wunsch): eingestellt je Bereich unter Konten & Regeln → Steuer (monatlich oder vierteljährlich, Soll oder Ist, Dauerfrist-
     verlängerung), die Umsatzsteuer je Kategorie ebenda (Einnahme 19 %, 7 % oder steuerfrei, Ausgabe 19 % oder 7 %, ohne) – sie gilt
     für die Kategorie in allen Bereichen (Kategorien sind in MoneyMoney global; je Objekt eigene Kategorien sind die Regel); leer
     gilt Kontors Vorschlag: Einnahme oder Ausgabe nach dem Vorzeichen der Summe der Kategorie, der Satz nach dem Namen (ohne:
     Zinsen, Darlehen, Steuern, Versicherung, Hausgeld, Bank-, Konto- und Gerichtsgebühren, Geld der Gesellschafter, Kaution,
     Kaufpreis; 19 % trotz dieser Wörter: Steuerberatung, Notar, Makler, Verwaltung; 7 %: Wasser; sonst 19 %), die Seite meldet, wie
     viele nur vorgeschlagen sind; Soll als Standard – Kontor kennt nur Zahlungen: ein Umsatz zählt im Monat, den sein
     Verwendungszweck allein nennt, wenn der ein oder zwei Monate vor der Zahlung liegt („Miete Januar“ am 3.2.), sonst im Monat der
     Zahlung – vorab Gezahltes ist eine Anzahlung (§ 13 Abs. 1 Nr. 1 a S. 4 UStG: „Miete Januar“ am 30.12. zählt im Dezember), der
     Name des Zahlers ist kein Monat („Jan Meier“); Vorsteuer am spätesten Rechnungsdatum der Rechnungen zur Zahlung; Kz 81/86/48
     volle Euro (Cent abgeschnitten, wie ELSTER), die Steuer darauf wie ELSTER; Frist mit bundesweiten Feiertagen (die eines Landes
     nicht); Zeiträume vor der ersten Zahlung des Bereichs „vor Beginn“, nicht überfällig; Konten in fremder Währung zählen nicht
     mit und werden genannt; die Sondervorauszahlung (Kz 39) ist nicht abgezogen – im Dezember ein Hinweis (siehe Offen); „Als
     abgegeben markieren“ merkt sich die Werte (kein Einstellungspaket nimmt oder ersetzt sie), ändern sie sich danach, steht der
     Monat auf „geändert“ mit den Kennzahlen; die Werte werden kopiert, nicht gesendet (siehe Offen). (umgesetzt in 3.18.249)
  4. Steuerpaket für den Steuerberater: je Jahr erst die GbR, dann privat mit dem GbR-Anteil; Excel-Übersicht (Zusammenfassung,
     Buchungen mit Belegnummer, Buchungstag, Steuerjahr, Rechnungsdatum, Position, fehlender Beleg) und die Dateien nummeriert; er
     wählt, was hinein soll – Rechnungen und Unterlagen, einzeln abwählbar; im Belegexport bleiben auch alle Unterlagen wählbar.
     Selbst entschieden (zurückzunehmen auf Wunsch): ein Paket je Bereich und Steuerjahr (die Reihenfolge – erst die
     Gesellschaften – nennt der Tooltip; das private Paket führt den Anteil am Ergebnis aus Vermietung jeder vermögensverwaltenden
     Gesellschaft auf – von einer Kapitalgesellschaft kommt nur die Ausschüttung an, eine gewerbliche hat keine Vermietung –, die
     GbR das Ergebnis je Gesellschafter nach den Anteilen unter Bereiche, je Objekt Einnahmen und Werbungskosten nach Art und die
     Schuldzinsen je Darlehen; ein Darlehen ohne Objekt allein ist keine Vermietung, wie auf der Seite);
     „welche Buchungen“ wählt er nach Gruppen – Steuerposition, Schuldzinsen, ohne Kategorie –, angehakt die, die in die Steuer
     eingehen, das Steuerjahr wie auf der Auswertung (mit Jahreswechsel); Rechnungen und Unterlagen je als Ganzes oder einzeln;
     das ZIP landet wie der Belegexport im Belegordner unter „Export“ (ein neues ersetzt das vorige desselben Jahres und
     Bereichs), darin die Excel-Übersicht (Übersicht, Buchungen, Belege; mit Voranmeldung dazu die Kennzahlen je Zeitraum) und
     „Belege/<Nr>_<ursprünglicher Name>“; „Beleg fehlt“ nur, wenn eine Buchung gar keinen hat (ein abgewählter fehlt nicht), eine
     Belegdatei, die nicht auf dem Mac liegt, wird genannt; privat zählen auch die Zahlungen eines verknüpften Objekt-Asts;
     DATEV-Buchungsstapel nicht (ein Format für Buchhaltungen, die Kontor nicht führt – Excel liest jeder Steuerberater).
     (umgesetzt in 3.18.253)
  Gliederung der Steuerseite: Unterreiter für Auswertung, Umsatzsteuer und Steuerberater. (umgesetzt in 3.18.253)

- **Darlehen: Gegenposten anklickbar; Immobilie nach Steuern** (Nutzer, 2026-12-18 – die Bank schreibt die Rate am 30. dem
  Darlehen gut und belastet dort die Zinsen, das Girokonto erst am 1.: ob Zinsen −747,08 und Tilgung +747,08 im ersten Monat
  richtig sind, „ich kann auch nicht auf diesen Tilgungsbetrag klicken“; ob Kaufnebenkosten Objektkosten sind; ob sich die
  Immobilie samt Steuererstattung gesondert rechnen lässt – auf Kontors Vorschlag: „alles umsetzen so wie es sinnvoll ist“):
  Die Rechnung bleibt – Zinsen im Monat ihrer Belastung (sie mindern das Vermögen dann), der Gegenposten unter Tilgung, weil kein
  Geld floss; bewusst anders als DRS 21 (nur Zahlungen), damit die Vermögensveränderung je Monat aufgeht – die Aufteilung jeder
  Abbuchung in Zinsen und Tilgung weicht je Monat um die Differenz zweier Monatszinsen ab, die Summen stimmen. Neu: Jeder solche
  Gegenposten (Tilgung, Aufnahme, Rückzahlung, Konto einer Anlage) hält die Buchung, gegen die er steht – ein Klick zeigt sie.
  Kaufnebenkosten: unverändert Investition unter „… › Kaufnebenkosten“ (samt Unterkategorien) oder „… › Grunderwerbsteuer“;
  „Notar“, „Grundbuch“, „Makler“ allein bleiben Objektkosten (mehrdeutig: Grundschuld, Vermietungsmakler) – Notar und Grundbuch
  der Grundschuld gehören unter „… › Finanzierungskosten“ (Finanzierung). Investitionen → Immobilie → Ergebnis: „Steuer
  (gerechnet)“ = steuerliches Ergebnis des Objekts unter Steuer (mit AfA) × Steuersatz der aktiven Kalkulation (alle
  Gesellschafter: Anteil × Satz), dazu Ergebnis und Rendite p. a. nach Steuern. Selbst entschieden: Grenzsteuersatz statt der
  Erstattung vom Finanzamt (die mischt alle Einkünfte und Jahre, keinem Objekt zuzuordnen); die Steuer im Jahr ihres Ergebnisses,
  in der Rendite zum Jahresende (wie die Kalkulation); ohne aktive Kalkulation oder ohne Kategorie unter der Vermietungskategorie
  keine Zeile; die Liste aller Investitionen bleibt vor Steuern (dicht). (umgesetzt in 3.18.238)
- **Neue Investition ohne Namensfenster** (Nutzer, 2026-12-18 – nach „OK“ im Namensfenster kam nichts, erst beim nächsten Klick):
  Die Wahl der Art legt die Investition sofort an und öffnet ihre Seite; der Name steht dort markiert im Feld und wird
  überschrieben (Enter oder Feld verlassen speichert). Die Auswertung rechnet im Hintergrund nach; ein Neuzeichnen der Seite nimmt
  nie, was gerade in ein Feld getippt wird – es wartet, bis das Feld gespeichert ist. (umgesetzt in 3.18.242)

- **„Plan“ bleibt, wie zuletzt geschaltet** (Nutzer, 2026-12-18 – „wenn ich es deaktiviere bleibt es solang deaktiviert bis ich
  aktiviere und umgekehrt. standardmäßig ist es deaktiviert“): Der Schalter „Plan“ im Cashflow und der Knopf „Plan“ an der großen
  Grafik der Bilanz sind zu Beginn aus und behalten auf diesem Gerät den zuletzt geschalteten Stand – sofort gespeichert, je
  Schalter für sich, nicht mehr Teil von „Ansicht speichern“. Öffnet der Assistent oder ein Klick in der Bilanz einen Planmonat,
  erscheint der Plan dafür, ohne den gemerkten Stand zu ändern. Die Bilanztabelle zeigt ihre Planspalten weiter immer.
  (umgesetzt in 3.18.244)
- **Umsätze & Belege: Suche mit Optionen; Tippen ohne Verlust** (Nutzer, 2026-12-18): Die Suche sucht in allem; gewünscht:
  einschränken – etwa nur auf Buchungstext, Betrag oder Datum – oder ausdrücklich alles finden, was den Suchtext nicht enthält;
  viele sinnvolle Möglichkeiten, auch mehrere Bedingungen kombiniert, ohne das Suchfeld groß zu ändern (etwa ein kleiner Knopf am
  rechten Rand, der die Optionen öffnet). Außerdem verschwanden beim Tippen Buchstaben, wenn die Liste zum Text davor gerade lud:
  der neue Text wird nie ersetzt – gesucht wird dann etwas später, die laufende Suche verworfen. (Tippen umgesetzt in 3.18.245)
  Umgesetzt: ein Knopf rechts im Suchfeld öffnet „Suchoptionen“ – „Suchen in“ (alle Felder oder angehakte: Name, Verwendungszweck,
  Buchungstext, Kommentar, Kategorie, Konto, IBAN/Referenzen, Betrag, Datum), „Ein Wort genügt“ (oder statt und), „Nur ganze Wörter“,
  „Alles außer Treffern“; „Bedingung hinzufügen“ setzt ein Wort mit seinem Feld in die Suche (`name:rewe`, `-zweck:pfand`,
  `betrag:>100`, `datum:03.2026`) – so lassen sich Bedingungen kombinieren, und was gesucht wird, steht immer im Feld. Selbst
  entschieden: Umlaute gleich (ä = ae, ß = ss, Akzente egal); ein Datum wird auch unter „Alle Felder“ als Tag oder Monat gelesen, ein
  Jahr nur mit Feld Datum; die Optionen gelten nur mit Suchtext, „Filter aufheben“ setzt sie zurück, nach dem Neuladen gilt wieder
  der Standard; „Nach diesem Namen suchen“ sucht nur noch in Namen. (Optionen umgesetzt in 3.18.255)

- **Anlage wie ein Depot: ein Gerüst für jede Anlage** (Nutzer, 2026-12-18 – ein Verkauf mit Gewinn unter „Objekt › Kaufpreis“
  zählte als Miete, Verkaufskosten als laufende Kosten: „Letztlich ist eine Immobilie – ob in GbR oder privat – wie ein Depot …
  am Ende hat dieses Konto den Wert des Verkaufspreises (vor Steuern!)“; die umsatzsteueroptierende GbR bekommt die Miete brutto
  und zahlt monatlich Umsatzsteuer; „in einer GbR können auch mehrere Immobilien hängen … GbR als Kategorie oder Immobilien oder
  beides“; „Es soll nicht nur für meine wenigen Fälle funktionieren … ein konzeptionell passendes Gerüst“): Jede Zahlung hat drei
  Achsen – der **Bereich** kommt aus dem Konto (nie aus der Kategorie), die **Anlage** aus dem auf ihrer Seite verknüpften Ast,
  ihrem Konto, ihren Darlehen und Zielkonten, die **Art** nur aus den Ebenen unter diesem Ast (die Ebenen darüber sind frei: Name
  der GbR, „Immobilien“, „Vermietung“). Arten und wo sie zählen, gleich in Cashflow, Investitionen, Steuer und Soll/Ist: Kauf,
  Kaufnebenkosten, Modernisierung, Verkauf, Verkaufskosten – Investition, unabhängig vom Vorzeichen (am Namen auch eine Ebene
  tiefer: „… › Verkauf › Makler“ sind Verkaufskosten, „… › Kauf › Notar“ Kaufnebenkosten, „Makler“ allein bleibt Objektkosten);
  Erträge und Kosten (unbekannte Namen am Vorzeichen); Umsatzsteuer (eigene Zeile); Zinsen samt Vorfälligkeitsentschädigung,
  Tilgung, Aufnahme; Kaution; Einlagen und Entnahmen; Wertanpassungen im Konto der Anlage sind Wertänderung. Eine für den Ast
  gewählte Position bestimmt Erträge und Kosten, nicht die Arten darunter. Das Ergebnis steht vor Einkommensteuer (die gehört dem
  Anleger, nicht der Anlage; die gerechnete Steuer aus 3.18.238 steht getrennt darunter). GbR: keine eigene Ebene nötig – je
  Immobilie ein Ast, darüber gern der Name der GbR; was die ganze GbR betrifft (Umsatzsteuer, Steuerberater, Entnahmen), eine
  gewöhnliche Kategorie außerhalb der Äste. Umsatzsteuer ist durchlaufend und wird je Unternehmer erklärt: Kontor teilt sie nie
  geschätzt auf, sondern nennt unter jeder Anlage mit Erträgen, was keiner zugeordnet ist; gehört sie zu einer, nimmt der Nutzer
  ihre Kategorie dort dazu. Steuer: jede verknüpfte Immobilie, wo immer ihr Ast steht (bisher nur unter „Vermietung“), benannt
  nach seiner letzten Ebene – das überholt „ohne Kategorie unter der Vermietungskategorie keine Zeile“ aus 3.18.238; Tilgung,
  Kauf, Verkauf, Kaution neben Einnahmen und Ausgaben; Umsatzsteuer einer vermögensverwaltenden GbR außerhalb der Äste als
  Vermietung „(allgemein)“; die bei der Immobilie verknüpften Darlehen zählen von selbst als ihre Schuldzinsen, die
  Vorfälligkeitsentschädigung nicht (bei einem Verkauf Veräußerungskosten; seit „Steuer fertigstellen“ nach Wahl je Buchung). Abgelehnt: eine Kategorie je GbR als Pflichtebene
  (der Bereich steht schon im Konto, gleiche Zwecke hätten je Bereich andere Namen) und Umsatzsteuer nach Mietanteil aufteilen
  (geschätzt, und die Erklärung kennt keine Objekte). (umgesetzt in 3.18.247)
- **Auto-Buchungen: Reihenfolge, ohne Rechenwege und Verlauf** (Nutzer, 2026-12-18): Oben die wartenden bzw. zuletzt gebuchten
  Buchungen mit ihren Hinweisen, darunter „Von Kontor angelegt“, darunter aufklappbar „Nicht gebucht“. Der Verlauf der Prüfungen
  entfällt – viele Zeilen, in denen nichts geschieht, nichts zum Anklicken. Ebenso „Rechenwege“: als eigener Bereich ohne Sinn; der
  Rechenweg einer Zinsbuchung (Satz und Basis) steht schon in ihrem Text, „Zinsen selbst gebucht“ braucht es nicht, unbekannte
  Monate einer Wertanpassung zeigt die Regel selbst. (umgesetzt in 3.18.251)
- **Assistent: die drei Punkte enger** (Nutzer, 2026-12-18 – „nahezu perfekt, aber der Abstand ein bisschen enger“): neben
  „KI-Assistent“ 1,5 statt 2,5 px. (umgesetzt in 3.18.251)

- **Immobilien und GbR: wenig Aufwand, empfohlene Kategorien endgültig** (Nutzer, 2026-12-18 – zwei GbR mit je zwei
  Immobilien auf einem Konto, eine mit Umsatzsteuer, Bank- und Verkäuferdarlehen, dazu eine private Immobilie: „Welche
  Kategorisierungen mache ich oder mache ich das stattdessen unter Investitionen? … dass man möglichst wenig Aufwand hat und es
  trotzdem gut funktioniert“): Investitionen ersetzen die Kategorien nicht – die Seite sagt, welcher Ast, welches Konto und
  welche Darlehen zu welcher Immobilie gehören; welche Zahlung zu welcher Immobilie gehört, sagt bei einem gemeinsamen Konto nur die
  Kategorie (Kontor rät nicht). Minimum je Immobilie: der Ast mit Miete und Kosten; Kauf und Nebenkosten, sobald über die
  Konten gezahlt; Darlehen als Konten (sonst Zinsen/Tilgung darunter); Notar und Grundbuch der Grundschuld unter „… ›
  Finanzierungskosten“ (wie Zinsen, steuerlich sofort Werbungskosten). Je GbR außerhalb der Äste: Umsatzsteuer, Beratung &
  Gebühren (Steuerberater, Gründung, Kontoführung), Gesellschafter. Was eine vermögensverwaltende GbR außerhalb der Äste bucht,
  zählt in der Steuer als Vermietung „(allgemein)“ (bisher nur ihre Umsatzsteuer; Steuerberater, Gründung, Kontoführung standen
  außerhalb der Vermietung) – nicht ihre Zinserträge, nicht das Geld der Gesellschafter. (umgesetzt in 3.18.250)
- **Umsätze & Belege: Kategoriefilter, Zeitraum, Oder in der Suche** (Nutzer, 2026-12-18): Die Liste unter dem Kategoriefeld
  schnitt lange Kategorien rechts ab (Safari), ohne Weg zum Rest – gewünscht: seitlich scrollen oder breiter. Umgesetzt: eine eigene
  Liste unter dem Feld, jeder Pfad ganz (umbrechend), Wörter grenzen ein, Klick oder ↓/Enter hakt an und ab; das Fenster breiter, der
  Knopf nennt eine Kategorie vom Ende ihres Pfads her. Zeitraum: die Vorauswahl ging über alle Jahre zurück – zu viel; höchstens zwei
  Zeilen: „Alle“, „12M“ (letzte 12 Monate) und die letzten sechs Jahre, ältere über von–bis. Oder: die Suche konnte „a | b“ schon,
  „Bedingung hinzufügen“ nur Und – jetzt mit der Wahl „und/oder“ („oder“ als Alternative zum Wort davor). (umgesetzt in 3.18.257,
  3.18.258 und 3.18.260)
- **Große Listen lesbar** (Nutzer, 2026-12-25): In „Umsätze & Belege“ stand am Mac „Hausbank …“, „Vermietung …“ – gerade das
  Unterscheidende fehlte; am iPhone lagen Kategorie und Beleg außerhalb des Bildes. Die Breiten sollen sich nach dem Inhalt
  richten, Pfade von vorn gekürzt werden (das letzte Glied bleibt), ohne weniger Dichte, größere Tippflächen oder andere Bedienung;
  der Rundgang hält fest, dass in diesen Listen bei 1360 und 1512 px und am iPhone nichts Übliches abgeschnitten ist.
  - **Umsätze & Belege**: Breiten nach den längsten üblichen Texten aller Umsätze von Bereich und Konto (nicht der Treffer – beim
    Suchen springt nichts): erst Konten und Namen ganz, dann die Kategorie mit ihrem letzten Glied, dann Verwendungszweck, langes
    Datum, ganzer Pfad. Eine gezogene Breite gilt weiter wie gezogen. Am iPhone zwei Zeilen je Umsatz statt Spalten außerhalb des
    Bildes. Selbst entschieden (zurückzunehmen auf Wunsch): am Mac bleibt es eine Zeile (zwei wären ein Viertel höher); die
    Kontenliste bleibt 290 px breit (2026-12-13 so gewünscht) und lässt sich wie bisher ziehen und ausblenden. (umgesetzt in 3.18.328)
  - **Auto-Buchungen**: am iPhone zwei Zeilen je Buchung (Text und Betrag; darunter Tag, Konto, Art). Fast gleiche Buchungen – Tilgung
    und Zinsen eines Darlehens, Wertanpassungen einer Beteiligung – ab fünf in einer aufklappbaren Zeile mit Zeitraum und Summe, auch
    am Mac und unter „Von Kontor angelegt“; Spiegel- und Gegenbuchungen nie (jede steht für eine andere Zahlung), und was zu prüfen
    ist, steht aufgeklappt. (umgesetzt in 3.18.335)
  - **Erste Jahre** einer Immobilie: zwölf Spalten brauchen etwa 730 px, neben den Eingaben sind es bei 1360 px keine 600. Wo sie
    nicht in eine Zeile passen, nimmt ein Jahr zwei (am iPhone drei), die Köpfe darüber an derselben Stelle – keine Spalte
    weggelassen, keine Schrift verkleinert, die Eingaben bleiben so breit. (umgesetzt in 3.18.337)
  - **Diagramm über den Umsätzen**: Ein Sprung von 1 Mio. auf fast 0 war nicht erklärt – ein Darlehen begann an dem Tag mit seiner
    Auszahlung. Dort steht jetzt „ab hier mit …“ samt Betrag beim Darüberfahren; die Linie selbst bleibt, wie sie war (kein Stand vor
    der ersten Buchung geschätzt, kein Konto herausgerechnet). (umgesetzt in 3.18.348)
- **Suche: Klammern, Und vor Oder, entweder–oder** (Nutzer, 2026-12-19: „Bau auch Klammern für die Oder-Gruppen in der Suche. Und
  bindet stärker als Oder. Es sollte auch ein exklusives Oder geben, also entweder A oder B aber nicht beides“): bisher band „|“
  enger als die Wörter nebeneinander (`a | b c` = (a oder b) und c, wie bei Google). Jetzt wie in Logik und SQL: nebeneinander vor
  `^` vor `|` (`a b | c` = (a und b) oder c, mit oder ohne Leerzeichen) – eine Suche mit `|` und
  weiteren Wörtern liest sich damit anders. Klammern `( )`, auch `-( )` und `name:( )`; `^` = genau eins (`a ^ b ^ c`: genau eins
  der drei, nicht die Parität wie beim XOR der Logik – so meint man „entweder A oder B oder C“). „Bedingung hinzufügen“ hat „und“,
  „oder“, „entweder oder“ und verknüpft immer mit der ganzen Suche davor (klammert sie, wo nötig).
- **Tilgung und Zinsen nicht Pflicht, Annuität von selbst geteilt** (Nutzer, 2026-12-19): „Tilgung und Zins ist Pflicht. Aber
  manchmal fließt nur Annuität und Zins wird gegengebucht, wie soll ich denn Tilgung kategorisieren …? Möglichst viel sollte ohnehin
  automatisch erkannt werden.“ Umgesetzt: Tilgung und Zinsen (auch die einer Anlage) heißen unter Bedarf „nur ohne Konto“ – nötig nur
  für ein Darlehen ohne Konto, dessen Zins und Tilgung getrennt abgehen; eine Annuität nie unter Tilgung, sondern das Darlehen als
  Konto (auch offline mit Buchungsregel Darlehen), dann teilt Kontor jede Rate – jetzt auch, wenn die Bank sie in Teilen (Tilgung und
  Zinsen) gutschreibt. (umgesetzt in 3.18.262)
- **Kaufpreis & Investitionen in einer Kategorie** (Nutzer, 2026-12-19): „Ich kaufe das Ding, dann investiere ich nochmal Geld, zum
  Beispiel für eine Modernisierung … Das ist alles Kaufpreis, also irgendwie Investitionskosten“; ob Kaufpreis und Kaufnebenkosten
  wirklich eigene Kategorien brauchen. Umgesetzt (löst das Minimum „Kauf und Nebenkosten“ vom 2026-12-18 ab): eine Zeile „Kaufpreis &
  Investitionen“ (nötig, sobald Kauf oder Modernisierung über die Konten liefen – sonst zählen sie als Kosten oder Miete; Kontor
  kann den Kaufpreis nicht am Betrag erkennen, nur an Kategorie oder Gegenbuchung im Konto der Anlage); Kontor erkennt darunter auch
  „Investition(en)“ (nicht Zulage, Abzugsbetrag, Kredit). Kauf- und Verkaufsnebenkosten nur noch empfohlen: in derselben Kategorie
  zählen sie genauso zum Einstand bzw. unter Investitionen, nur nicht getrennt (Herstellungskosten nach HGB § 255 Abs. 2 und
  Anschaffungsnebenkosten gehören ohnehin zusammen in den Einstand). Erträge und Kosten bleiben empfohlen, nicht nötig: ohne sie
  trennt Kontor am Vorzeichen, falsch nur bei Erstattungen (zählen dann als Miete). (umgesetzt in 3.18.264)
- **Beteiligung: einmal heute buchen** (Nutzer, 2026-12-21): „Manchmal will ich aber auch den Wert an einem bestimmten Tag sehen,
  wenn es etwa größere Veränderungen gab … einmalig täglich buchen lassen, damit es direkt aktuell ist … (nur falls eben heute noch
  nicht gebucht, bei sonst monatlicher Buchung)“. Umgesetzt: bei monatlicher Buchungshäufigkeit neben dem Feld „Heute buchen“
  (gedrückt halten, am Mac oder vom hinzugefügten iPhone): bucht einmal den heutigen Wert – nur die Wertbuchungen dieser
  Beteiligung (offene Monatsenden und heute), nur solange der Wert der gezeigte ist und heute noch keine Wertbuchung besteht. Wartet
  in der Gesellschaft anderes auf Freigabe (Darlehenszinsen, Spiegelbuchungen) oder trägt eine Buchung einen Hinweis (Regel nicht
  bestätigt), bucht es nichts und verweist auf die Auto-Buchungen – ausgeführt wird nur, was der Nutzer gesehen hat (Leitlinie);
  die Häufigkeit bleibt monatlich, zum Monatsende folgt nur die Änderung danach. (umgesetzt in 3.18.282)
- **Investitionen einrichten: was MoneyMoney hat, erkennt Kontor** (Nutzer, 2026-12-21: „Bei der GbR habe ich einen eigenen
  Bereich in MM mit allen Konten, Darlehen, usw. – muss ich die dann gesondert zuweisen? … immer wenn bei der GbR etwas dazukommt,
  bspw. ein neues Girokonto, muss ich das manuell verknüpfen? … Ich will ja nicht alles in Kontor und MM doppelt machen, sondern
  erwarte, dass Änderungen in MM direkt in Kontor umgesetzt oder vorgeschlagen oder zumindest erkannt und mit Hinweis markiert
  werden“; dazu: „auch für sonstige Investitionen wie GbRs … ein smoother Setup-Prozess, wo auch steht, was man ausfüllen muss.
  Ggf. Vorschläge. Hinweise, wenn etwas neu dazukommt oder gelöscht wird“). Umgesetzt: Was MoneyMoney sagt, übernimmt Kontor
  ohne Klick – Bereich aus der Gruppe, Position aus Name und Typ, Beteiligungskonto als Investition; ein neues Girokonto der GbR
  braucht keine Verknüpfung (nur die Bestätigung unter Konten wie jedes neue Konto). Zu verknüpfen bleibt, was sich nicht sicher
  ableiten lässt – welches Konto und welches Darlehen zu welcher Anlage gehört: Kontor listet jedes Konto mit der Position
  Immobilien und jedes Darlehen eines Bereichs mit Immobilie oder eigener Investition, das keine Investition nennt, mit Vorschlag
  (Kategorie seiner Umsätze unter einem Ast, sonst Name, sonst die einzige Anlage – ein Darlehen nur in einer Gesellschaft, privat
  kann es das Auto finanzieren); Übernehmen, Zuordnen, „Als neue Immobilie“ oder Ausblenden per Klick (Leitlinie: die KI schlägt
  vor, ausgeführt wird nach dem Klick). Je Investition oben „Einrichtung“: was fehlt, was MoneyMoney nicht mehr hat, Vorschläge,
  das Optionale; in der Liste „N offen“, in der Übersicht unter „Offen“. Nicht übernommen: Kapitalkonten der Gesellschafter,
  Kautionen und Kontokorrentkredite gelten nie als Darlehen einer Anlage. (umgesetzt in 3.18.284)
- **Immobilienverwaltung in Kontor** (Nutzer, 2026-12-21: „Setze das bitte vollumfänglich gut auf … alles, was in diesem Kontext
  sinnvoll ist … Es soll am Ende möglich sein, alle Immobilien einzeln zu betrachten, also eine saubere Auswertung pro Immobilie
  … und vor allem alles umsetzen zu können, was steuerlich von Relevanz ist … saubere Kalkulationen, also wie die Excel-Dateien
  … Mieteinnahmen, GbR-Kosten, umlagefähige Nebenkosten, Zinsen, Abschreibungen … Dabei musst du ganz genau beachten, was in
  welcher Höhe abgeschrieben werden kann. Sofern das nicht pro Kategorie stemmbar ist …, müssen Abschreibungsregeln bei
  einzelnen Buchungen in Kontor umsetzbar sein, also änderbar sein oder auch aufteilbar … am besten sollte man in Money gar nichts
  machen müssen … Cashflow-Rechnung …, Rücklagen bilden …, Ausschüttungen … an die Gesellschafter … Renditebetrachtung …
  Nettovermögensaufbau … Das Gleiche gilt … für die Firmenbeteiligungen … pro Firma muss am Ende auch eine
  Einkommensteuererklärung gemacht werden … möglichst viel … über automatisierte Kategorisierungen …, alles, was nicht
  automatisierbar ist, soll in Kontor aufpoppen … automatische VPI-Abfragen, dass wir automatisch darauf hingewiesen werden,
  falls die Miete erhöht werden kann … Indexschwelle, gegebenenfalls Staffelmieten etc. … Sehe dafür alles vor, was in
  verschiedenen Mietverträgen umgesetzt werden kann … auch eine Planung … auf Immobilienbasis … Umsatzsteuervoranmeldungen
  möglichst automatisiert … dass eventuell das Elster-Portal in Zukunft umgebaut werden könnte … keine eigene Elster-Anbindung
  registrieren … Wenn das nicht geht, dann soll es eine möglichst einfache Copy-and-Paste-Lösung geben, wo ich … direkt sehe, in
  welches Feld in Elster ich das eintrage … Aus dem Programm heraus sollen Dauermietrechnungen, Nebenkostenabrechnungen und so
  weiter erstellt werden können … schön … orientiert an meinem Formatierungsstandard … dass eventuell sich Firmierung oder
  Ähnliches ändert … es soll … immer die Daten übernehmen, die für die Gesellschaft hinterlegt sind. Genauso können sich
  Beteiligungswerte … ändern. Die Dokumentenablage findet weiterhin auf iCloud statt“; vorher: „Index soll man ziehen können,
  dann aktualisierte Rechnung. Nebenkostenabrechnungen usw. soll alles mit möglichst wenig Aufwand machbar sein. Das wichtigste
  ist, dass es richtig und vollständig ist (ggf. Prüfung/Kontrolle vorsehen), aber es soll auch einfach sein“). Entschieden:
  - **Nur kleine Versionen** – kein Sprung auf 3.19 dafür (Nutzer auf Rückfrage: „Nur kleine Versionen“).
  - **ELSTER ohne eigene Anbindung**: Daten nimmt ELSTER nur über sein Formular oder über seine Programmbibliothek (ERiC) mit
    Registrierung als Hersteller an – „ein Klick ohne Kontakt zu ELSTER“ gibt es so nicht. Deshalb: jede Kennzahl mit Kopierknopf
    und dem Namen des Felds und der Zeile, wie das Formular des Jahres sie nennt, dazu ein Link auf das Formular; die Zuordnung
    Kennzahl → Feld je Jahr als Daten (ein neues Formular: nur neue Daten), ein Jahr ohne geprüfte Zuordnung als „ungeprüft“
    gekennzeichnet. Abgelehnt: ERiC mit Registrierung (Nutzer: „zu viel Aufwand“); ELSTER im Fenster der Mac-App fernsteuern
    (Mac-App nur um 127.0.0.1, bräche bei jedem Umbau des Portals). Der Link öffnet nur im Browser des Nutzers, Kontor selbst
    verbindet sich nicht mit ELSTER. (umgesetzt in 3.18.295)
  - **Dokumente: Briefkopf, Vorlage, Ablage** (Nutzer, 2026-12-22): Angaben der Gesellschaft je Bereich, einmal gepflegt unter
    Konten & Regeln → Bereiche – Firmierung, Anschrift, Registergericht und -nummer, Steuernummer, USt-IdNr., Bankverbindung aus
    einem gewählten Konto in MoneyMoney (IBAN, BIC, Bank), Logo als verknüpfte Bilddatei, Ort für die Datumszeile, Grußzeile; ein
    Dokument nimmt die Angaben des Tags, an dem es entsteht, erstellte bleiben, wie sie sind. PDF nur mit der Standardbibliothek,
    DIN A4 im Stil seiner Vorlage (Logo mittig zwischen zwei dünnen Linien, Absenderzeile, Anschriftfeld nach DIN 5008, rechts Ort
    und Datum; fetter Titel, Bezug, Text, Betragstabelle mit Zwischensumme und doppelt unterstrichenem Gesamtbetrag; Fußzeile in
    drei Spalten über einer farbigen Linie: Bank | Gesellschaft, Register, Steuernummer | „Seite x von y“); Schrift am Mac
    Futura, sonst Helvetica, eingebettet, wo die Schrift es erlaubt (fsType). Ablage im Belegordner unter „Export“ (wie das
    Steuerberater-Paket), an der Immobilie verknüpft; die Dokumentenablage bleibt in iCloud. Die Dokumente selbst
    (Mieterhöhung, Nebenkostenabrechnung) bauen auf der Vorlage auf, sobald die Mietverträge sie tragen.
    (umgesetzt in 3.18.293: Briefkopf, Vorlage, Muster, Ablage)
    (umgesetzt in 3.18.298: Mieterhöhung nach Index)
  - **Umsatzsteuer-Voranmeldung vervollständigt** (Nutzer, 2026-12-22): Kopieren in der Reihenfolge des Formulars („damit man es
    zügig von oben nach unten ausfüllt“); dazu die Kennzahlen, die eine vermögensverwaltende GbR mit Option braucht – § 13b beim
    Kauf eines Grundstücks mit Option (Bemessungsgrundlage und Steuer, die der Käufer schuldet, als Vorsteuer abziehbar),
    Berichtigungen (§ 17 UStG), Sondervorauszahlung bei Dauerfristverlängerung; die zugehörige Kategorie oder Buchung lässt sich so
    kennzeichnen. Damit statt der früheren Empfehlung (Sondervorauszahlung als Betrag je Jahr in den Einstellungen) die
    Kennzeichnung ihrer Zahlung. Selbst entschieden (zurückzunehmen auf Wunsch): die Vorsteuer aus § 13b voll abziehbar wie bei der
    Option (gemischte Nutzung bleibt offen, unten); § 17 je Zahlung – im Monat der Zahlung, „uneinbringlich“ zusätzlich in Kz 50
    bzw. 37, nur die Minderung eines steuerpflichtigen Umsatzes bzw. der Vorsteuer, negativ wie in den Zeilen darüber (das
    Vorzeichen nennt ELSTERs Anleitung nicht, Fachquellen widersprechen sich – offen, unten); die Sondervorauszahlung im Jahr, das
    ihr Zweck nennt (auch verspätet im Januar danach gezahlt), sonst dem der Zahlung; je Zahlung auch ein anderer Satz oder „ohne“
    (etwa die Rechnung eines Kleinunternehmers), der auch fürs Anlagenverzeichnis gilt; Zeilen, die ELSTERs Anleitung des Jahres
    nicht nennt (2026: Kz 39, 83, 50, 37 – das amtliche Vordruckmuster des BMF lässt sich nicht automatisch abrufen), aus dem
    Vorjahr übernommen und je Zeile als „ungeprüft“ gekennzeichnet. (umgesetzt in 3.18.295)
  - **Anlage V je Objekt, Feststellung, Paket** (Auftrag „die Steuer je Gesellschaft fertig vorbereitet“): Steuer → Anlage V zeigt je
    Objekt jede Zeile des Formulars zum Kopieren (privat Anlage V, vermögensverwaltende Gesellschaft ab 2025 Anlage FE-V-Objekt), den
    Anteil je Gesellschafter; das Paket enthält sie, die Mietverträge und Nebenkostenabrechnungen als Blatt und die Dokumente dazu.
    Selbst entschieden (zurückzunehmen auf Wunsch): dieselben Zahlungen wie die Auswertung, auf den Cent dasselbe Ergebnis, volle Euro
    je Zeile zu seinen Gunsten; Miete nach Mietvertrag geteilt (Miete, Umlagen, Umsatzsteuer), ohne ihn alles Miete mit Hinweis; je
    Kategorie ein Vorschlag, änderbar; Kosten ohne Objekt nicht von selbst verteilt (der Schlüssel – Fläche, Miete – ist seine
    Wahl), bei nur einem Objekt gleich in seinem Formular; die Zeilen der FE-V-Objekt 2025 am
    amtlichen Vordruck geprüft (fragdenstaat.de), 2026 aus ELSTERs Anleitung – was sie nur als Abschnitt nennt, aus 2025, „ungeprüft“. **Hausgeld** (bisher offen): was in die Erhaltungsrücklage geht, ist
    erst abziehbar, wenn die Gemeinschaft es ausgibt (BFH IX R 19/24) – je Bereich, Objekt und Jahr drei Beträge aus der Jahresabrechnung (nicht
    umlagefähig, in die Rücklage, daraus ausgegeben) statt die Zahlung aufzuteilen; ohne Eintrag wie bisher das ganze Hausgeld; eine
    eigene Kategorie „…rücklage“ zählt nicht als Ausgabe. Nicht abgebildet: Zurechnung auf Ehegatten, verbilligte Vermietung (§ 21
    Abs. 2 EStG), Ferienwohnung mit Eigennutzung, § 7b. Dabei behoben: Die AfA aus einer Kalkulation zählte in jedem Bereich mit
    einer Zahlung für das Objekt – jetzt nur in dem der Immobilie. (umgesetzt in 3.18.302)
  - **Umsatzsteuer bei Soll-Versteuerung aus den Mietverträgen** (bisher offen; der Nutzer stimmt der Empfehlung zu): Umsatz ist die
    Miete, die der Mietvertrag nennt, Zahlungen werden nur abgeglichen; ausgefallene Miete schlägt Kontor als Berichtigung (§ 17,
    Kz 50) vor, eingetragen erst nach dem Klick. Grund: Bei Soll-Versteuerung entsteht die Steuer mit dem Monat der Leistung (§ 13
    Abs. 1 Nr. 1a UStG), auch ohne Zahlung – nach Zahlungen gerechnet fehlte genau die Miete, die nicht kam. Hergeleitet aus Gesetz,
    UStAE und BFH: Teilleistung je Monat, nicht nach Fälligkeit (UStAE 13.4); im Voraus Gezahltes im Monat der Zahlung (S. 4); zu viel
    Gezahltes zählt, bis es zurückgezahlt ist (UStAE 10.1 Abs. 3); uneinbringlich erst, wenn mit dem Geld nicht mehr zu rechnen ist,
    spätere Zahlung zählt wieder (§ 17 Abs. 2 Nr. 1); beim Wechsel von Ist zu Soll bleibt, was davor geleistet wurde, bei der
    Zahlung (BFH V R 58/01) – dafür „ab“ Monat an der Versteuerung. Selbst entschieden (zurückzunehmen auf Wunsch): Nachforderung der
    Nebenkostenabrechnung im Monat der Abrechnung, Guthaben, wenn es ausgezahlt oder verrechnet ist (ohne eigene Quelle hergeleitet
    aus § 17 Abs. 1 S. 8); Vorschlag „uneinbringlich“ ab 90 Tagen Rückstand oder nach Vertragsende, berichtigt nur in einem noch nicht
    abgegebenen Zeitraum; Satz und Steuerfreiheit nach dem Vertrag, nicht nach der Kategorie (Abweichung als Hinweis); eine Zahlung,
    die nach der Miete aussieht, aber von einem nicht genannten Zahler kommt, zählt nicht zusätzlich und wird genannt; Miete ohne
    Vertrag oder mit einem Vertrag ohne Zahler zählt wie bisher nach der Zahlung, mit Hinweis. Abgegebene Zeiträume bleiben, wie sie
    sind; weicht der Vertrag davon ab, stehen sie auf „geändert“ mit dem Grund. Rückwirkend geänderte Miete: der Unterschied im
    Monat der Einigung (§ 17 Abs. 1 S. 8) – dafür „Vereinbart“ an der Mietstufe; ohne Eintrag wie der Vertrag Monat für Monat. Nennt
    eine Zahlung keinen Monat, zahlt sie die älteste fällige Miete (§ 366 Abs. 2 BGB, wie im Reiter Mieter): Wer einen Monat im
    Rückstand ist, aber weiter zahlt, wird nicht vorgeschlagen – seine Miete ist nicht uneinbringlich; aufgeben lässt sie sich unter
    „weitere offene Posten“. (umgesetzt in 3.18.327)
  - **Rechnung je Immobilie** (Auftrag des Nutzers, 2026-12-25: „vollständig, getestet und veröffentlicht“; Reiter „Rechnung“, darin
    Soll/Ist statt eines eigenen Reiters): eine Tabelle, Jahre als Spalten, jede mit ihrer Art – Ist, bis heute, mit Plan, Plan.
    Selbst festgelegt: Ergebnis und Steuer stimmen auf den Cent mit der Steuerübersicht, Cashflow, Wert und Restschuld mit Cashflow
    und Bilanz – zwei Blöcke statt einer Restzeile, denn dieselbe Zahlung kann steuerlich in ein anderes Jahr zählen (Jahreswechsel,
    § 82b, Rücklage der Eigentümergemeinschaft). Das laufende Jahr steht zweimal: gebucht bis heute (Abschreibung fürs ganze Jahr, wie
    in der Steuer) und mit dem Plan der Monate nach diesem; mit dieser Spalte vergleicht Soll/Ist, sonst fehlte die halbe Miete. Nach einem
    gebuchten Verkauf kein Plan mehr, das abgelöste Darlehen getrennt von der Tilgung. Rendite auf das Eigenkapital wie in der Kalkulation
    (Cashflow + Tilgung ÷ eigenes Geld im Objekt zu Jahresbeginn), damit Soll und Ist dasselbe messen. Entnahmen und Einlagen der
    Gesellschafter zählen nur, wenn sie unter der Immobilie gebucht sind oder sie die einzige Anlage der Gesellschaft ist – sonst nur
    genannt, nie verteilt. „Umlagefähig“ bleibt „unbekannt“, bis die Kategorien unter Nebenkosten entschieden sind; ohne Steuersatz
    ist die Steuer unbekannt. **Umsatzsteuer** (die Empfehlung unter „Offen“ genommen): Miete und Kosten im Ist netto, wo die
    Zahlungen ans Finanzamt der Immobilie zugeordnet sind (unter ihrer Kategorie oder als weitere Kategorie) und der Bereich eine
    Voranmeldung hat – die Steuer steht in eigener Zeile, das Ergebnis bleibt; sonst brutto mit Hinweis, denn die Kalkulation
    rechnet netto. (umgesetzt in 3.18.356)
    **Netto vergleichen** (Nutzer, 2026-12-26, auf die Frage nach Soll und Ist bei Umsatzsteuer – die Kalkulation rechnet netto,
    brutto läge das Ist 19 % zu hoch): netto, sobald der Bereich eine Voranmeldung hat, auch wenn die Zahlungen ans Finanzamt der ganzen
    Gesellschaft gehören (dann enthält das Ergebnis die vereinnahmte Steuer, mit Hinweis wie viel); ebenso der Vergleich des
    Assistenten. Selbst festgelegt, weil sonst doppelt abgezogen: Die Planung nimmt die Kalkulation netto und gibt Miete und Kosten die
    Umsatzsteuer dazu, die zuletzt darin steckte, solange sie Zahlungen ans Finanzamt plant. (umgesetzt in 3.18.386)
  - **Zahlungserinnerung und Mahnung** (Nutzer, 2026-12-25: „Wichtig ist Richtigkeit vor Komfort: Der Brief wird nur angeboten, wenn
    die Buchungen aktuell sind … Kontor verschickt nichts.“): zum Mietrückstand ein Brief als PDF auf der Briefvorlage – offene Monate (Soll,
    gezahlt, offen, fällig am), Summe, Zahlungsziel, Bankverbindung, „falls bereits gezahlt“ –, unter „Offen“ und am Vertrag „Miete … fehlt seit …“,
    Stufe und Datum am Vertrag, von selbst erledigt, sobald gezahlt ist. Zinsen und Kosten nur, wenn er sie ausdrücklich wählt; keine
    Mahnpauschale bei Wohnraum; das Kündigungsrecht (§ 543 BGB) nur als Hinweis an ihn, nie im Brief, weil es dort als Drohung stünde.
    Selbst entschieden (zurückzunehmen auf Wunsch): „fehlt“ erst, wenn eine am letzten Tag aufgegebene Überweisung zu sehen wäre (drei
    Werktage; pünktlich ist, wer rechtzeitig überweist – BGH VIII ZR 222/15), Feiertage aller Länder zählen als frei, weil Kontor
    das Land nicht kennt – lieber einen Tag zu spät als einen falschen Brief; der Bankabruf höchstens vom letzten Werktag; kein Brief
    bei einem Konto, das keine Bank abruft; Frist 14 Tage, bei Mahnungen 10; Stufe je Monat (ein neuer Monat allein beginnt mit der
    Erinnerung; zusammen mit einem schon erinnerten steht er in dessen Mahnung, als neu benannt); nur Konten des Bereichs, auch das im Briefkopf;
    zahlt ein Zahler für mehrere Verträge, entscheidet der Name oder die Einheit im Text, wessen Miete es ist; was für einen anderen Vertrag gezählt
    wurde und hierher passen könnte, steht vor dem Brief; geprüft ab Januar des Vorjahres, Ältere nur, wenn schon angemahnt;
    zahlt der Mieter genau die Summe mit Zinsen und Kosten, sind diese keine Miete; Auslagen höchstens 25 €; „Schon erinnert“ ohne Brief und „Nicht verschickt“ zum Zurücknehmen; 9 Prozentpunkte nie bei Wohnraum und
    mit dem Hinweis, dass auch der Vermieter kein Verbraucher sein darf (privat verwaltetes Vermögen, auch in einer GbR, zählt meist als Verbraucher). Der
    Basiszinssatz ist eine Tabelle im Programm, nie geschätzt: Für Tage nach ihrem Ende rechnet Kontor keine Zinsen. (umgesetzt in 3.18.372)
    Selbst entschieden (zurückzunehmen auf Wunsch): Fehlt der Satz für ein Halbjahr, trägt ihn der Nutzer einmal im Mahnformular ein; Kontor
    merkt ihn sich mit dem Brief und füllt ihn beim nächsten aus, die Tabelle im Programm geht vor. Von selbst holt Kontor ihn nicht: zwei
    Werte im Jahr rechtfertigen keinen weiteren Weg nach außen – und so rechnet es auch richtig, wenn lange kein Update kommt. (umgesetzt in 3.18.402)
  - **Plan**: Abschnitt „Immobilienverwaltung“ unten – Mietverträge zuerst (alles Weitere baut darauf auf).
- **Monats- und Jahresbericht je Bereich als PDF** (Nutzer, 2026-12-25): ein bis zwei Seiten, wie ihn ein CFO vorlegt – das Wichtigste in
  drei bis fünf Sätzen nach festen Regeln (kein Text eines Sprachmodells, damit jeder Satz stimmt), Vermögen und Schulden, Geldfluss mit
  den größten Abweichungen, Immobilien (Miete Soll/Ist, Rückstände, Zinsen, Restschuld), was ansteht; jede Zahl aus derselben Rechnung wie
  auf der Seite, auf den Cent, Unbekanntes als „unbekannt“; vor dem Weitergeben wählbar, was hinein soll; mehrere Bereiche auf einmal;
  Vorauswahl letzter abgeschlossener Monat; Ablage unter Export/Dokumente. Selbst entschieden (zurückzunehmen auf Wunsch): nur
  abgeschlossene Monate und Kalenderjahre; ein Monat neben dem Durchschnitt der bis zu zwölf Monate davor und dem Vorjahresmonat, ein Jahr
  neben dem Vorjahr; Abweichungen je Kategorie; ist der Stand eines Kontos unbekannt, zusätzlich das Nettovermögen ohne dieses Konto; Mieter
  nie genannt; offene Punkte nur zu den gewählten Teilen, aus „Fristen & Termine“ drei Monate voraus, eigene Termine und geplante Ereignisse nie (freier
  Text, der Namen nennen kann); je Bereich eine Datei, die Vorschau mehrerer in einer; in der Demo nur die
  Vorschau; „Bericht“ über Bilanz und Cashflow neben „Excel“. (umgesetzt in 3.18.358)
- **Schnellsuche wie Spotlight** (Nutzer, 2026-12-25 – „Heute sucht nur jede Seite für sich …, ⌘K öffnet den Assistenten – wer etwas
  sucht, muss wissen, wo es steht“): Ein Feld in der Seitenleiste (am iPhone oben im Menü) und ein freies Tastenkürzel, ⌘K bleibt
  beim Assistenten. Findet Seiten und Reiter, einzelne Einstellungen und Regeln (springt genau dorthin und hebt die Stelle hervor),
  Bereiche, Konten, Investitionen, Mietverträge und Mieter, Kategorien, Cashflow-Positionen, Hilfe, Umsätze (Name, Zweck, Betrag,
  Datum), Belege und Dokumente; zuletzt „Den Assistenten fragen: …“. Verzeiht Tippfehler und Umlaut-Schreibweisen; Treffer unter
  50 ms bei 100.000 Umsätzen. Nur suchen und hinspringen, nichts ändern; gespeichert werden nur die letzten Ziele auf dem Gerät,
  bis zur Sperre; vor der Anmeldung nichts. Wahlweise auch nach Bedeutung, wenn das Modell dafür geladen ist – Worttreffer zuerst.
  Je Teil eine kleine Version:
  1. Fenster, Kürzel, alles außer Umsätzen und Belegen. Selbst entschieden: ⇧⌘K (neben ⌘K; in Apples Listen der Kürzel von Safari
     und Web-Apps nicht vergeben, am Mac des Nutzers nicht geprüft); von den letzten Zielen bleibt nur eine Prüfzahl auf dem Gerät,
     kein Name; Gruppen nach ihrem besten Treffer, je Gruppe fünf, der Rest auf Klick; Gleichwertiges in Kontors Reihenfolge; ein
     Depot führt in die Bilanz (es hat keine eigenen Umsätze), ein Konto und eine Kategorie zu ihren Umsätzen. (umgesetzt in 3.18.317)
  2. Umsätze und Belege über den Dienst. Selbst entschieden: genau die Regeln der Suche unter Umsätze & Belege (Anführungszeichen, `|`,
     `name:` … gehen auch hier), dazu „12.03.“, „März 2026“ und ein Jahr neben anderen Wörtern als Buchungstag; ein Jahr allein nicht (das
     wären alle Umsätze des Jahres); fünf Treffer, zuerst Name und Betrag, dann das Neueste, der Rest auf der Seite mit derselben Suche;
     Tippfehler nur, wenn es das Wort nirgends gibt, nie bei Beträgen; ein Umsatz öffnet sein Seitenfenster über der Seite, auf der man
     ist; zuletzt geöffnete Umsätze merkt sich das Gerät mit ihrer Nummer; am iPhone kommt keine Suche in den Offline-Speicher.
     (umgesetzt in 3.18.349)
  3. Nach Bedeutung, auch in den Suchfeldern der Hilfe und unter Umsätze & Belege. Selbst entschieden: immer getrennt von den
     Worttreffern und nie mitgezählt – in der Schnellsuche als eigene Gruppe darunter, neben den Suchfeldern als Zeile mit Namen;
     Umsätze als Name mit ihrer Zahl statt einzeln, wenn mindestens die Hälfte seiner Umsätze passt; erst nach einer kurzen Pause
     beim Tippen; Beträge, Tage und Suchzeichen fragen das Modell nicht. (umgesetzt in 3.18.360)
  4. **Kürzel ⌥Leertaste statt ⇧⌘K** (Nutzer, 2026-12-26: möglichst zwei Tasten, leicht zu merken und zu erreichen, an Spotlights
     ⌘Leertaste angelehnt, nicht anderweitig benutzt). ⇧⌘K entfällt. Selbst entschieden: macOS belegt ⌥Leertaste nicht (in Textfeldern
     nur das geschützte Leerzeichen, das in Kontor niemand braucht); wirkt auch in Feldern, nicht in Passwortfeldern und nicht, solange
     ⌥ noch von einem Zeichen gehalten ist („Rewe | Edeka“). Abgelehnt: ⌃Leertaste (wechselt in macOS die Eingabequelle),
     ⇧Leertaste (vertippt man beim Schreiben). Grenze: Programme mit eigenem systemweitem ⌥Leertaste gehen vor. (umgesetzt in 3.18.381)
- **Fristen & Termine** (Nutzer, 2026-12-25: „Baue in Kontor eine Übersicht aller Fristen und Termine der nächsten zwölf Monate …
  nichts neu erfinden, dieselbe Rechnung benutzen … ‚Offen‘ bleibt für das, was jetzt zu tun ist – keine doppelten Meldungen“).
  Entschieden:
  - **Eine Liste nach Monat**, Überfälliges oben, je Zeile Datum, Anlass, Bereich oder Immobilie, Betrag wenn bekannt, Klick zur
    Stelle; abhaken nur, wo Kontor es nicht selbst erkennt; in der Übersicht die nächsten drei bis fünf; eigene Termine (Text,
    Datum, optional jährlich, je Bereich oder Investition). (umgesetzt in 3.18.320)
  - **Der Assistent liest dieselbe Liste** (Werkzeug `get_deadlines`, Recht „Zahlen“); Termine trägt er nicht ein – das macht der
    Nutzer auf der Seite. (umgesetzt in 3.18.321)
  - **Kalender nur als `.ics`-Datei** auf Klick, lokal, ohne Verbindung nach außen; keine Beträge und Namen ohne den Hinweis, dass
    ein iCloud-Kalender sie zu Apple überträgt. Abgelehnt: ein Abo-Link (Kontor müsste dafür von außen erreichbar sein). Selbst
    entschieden: Der Hinweis steht bei jedem Sichern, vorausgewählt ist die Datei ohne Namen, Beträge und eigene Texte; der
    Geldstand laut Planung bleibt draußen (ändert sich mit jeder Buchung). Steht nur der Monat fest, sagt der Termin „(Tag offen)“.
    Eine Zufallszahl je Installation geht in die Kennung jedes Termins ein, damit sich Termine zweier Kontors (oder der Demo) in
    einem gemeinsamen Kalender nicht gegenseitig ersetzen. (umgesetzt in 3.18.338)
  - Selbst entschieden (zurückzunehmen auf Wunsch): kein eigener Punkt im Menü, sondern über die Übersicht erreichbar (ein
    überladenes Menü wollte er nicht); wer die Steuererklärungen abgibt, wird je Bereich gefragt statt geraten – davon hängt die
    gesetzliche Frist ab (§ 149 Abs. 2, 3 AO, ab Steuerjahr 2025 wieder ohne Sonderfristen) –, und ohne Antwort sagt die Seite, was
    fehlt; überfällig heißt eine Erklärung erst, wenn ihr Tag nach dieser Antwort liegt; Sondervorauszahlung ohne Betrag, solange das
    Vorjahr nicht vollständig ist; eine abgehakte Zinsbindung verschwindet auch unter „Offen“; eine Quelle, die nicht rechnen
    kann, wird genannt statt still zu fehlen; eigene Termine und Haken kommen nie in ein Einstellungspaket. Eine Erklärung für ein
    Jahr vor der Gründung zeigt Kontor trotzdem: Die erste Buchung in MoneyMoney belegt kein Gründungsjahr, und ein Haken zu viel
    kostet nichts, eine fehlende Frist Geld.
- **Eingehende E-Rechnungen als Beleg** (Nutzer, 2026-12-25 – „Kontor zeigt sie als ordentliche Rechnung“, „geht etwas nicht auf, sagen
  und nicht verwenden“): XRechnung als `.xml` (CII, UBL) und ZUGFeRD/Factur-X in der PDF, gelesen nur mit der Standardbibliothek und
  gesichert (kein DOCTYPE, Grenzen; aus PDFs in der Abschirmung des Beleglesers), das Original bleibt unverändert der Beleg (das XML ist
  das Original), auch im Paket für den Steuerberater. Verwendet für das Rechnungsdatum, den Vorschlag des Umsatzes und die Vorsteuer,
  immer mit Herkunft „aus der E-Rechnung“; weicht der sichtbare Text der PDF ab: Hinweis. In kleinen Versionen.
  1. Lesen, nachrechnen, anzeigen, ablegen. Selbst entschieden (zurückzunehmen auf Wunsch): ZUGFeRD 1.0 und die Profile MINIMUM und
     BASIC WL sind keine E-Rechnung (BMF 15.10.2024: nur Buchungshilfe) – gezeigt, warum, es gilt die PDF; nur die Steuer eines Satzes
     darf um das abweichen, was Runden je Position oder Stück ausmacht (höchstens 1 €, BR-CO-17); Menge × Preis einer Position wird
     nur angemerkt (amtliche Beispiele weichen dort ab); Proforma, Test und Gutschrift mit Minus zählen nicht; jede andere Summe
     stimmt auf den Cent oder die Rechnung zählt nicht; ein nicht lesbares `.xml` bleibt trotzdem abgelegt; Dateien, die in der Rechnung stecken, werden nur genannt, nicht geöffnet.
     (umgesetzt in 3.18.343)
  2. Rechnungsdatum und Vorsteuer. Das Datum einer E-Rechnung, die aufgeht, gilt ohne Klick (anders als ein aus Text gelesenes: das
     bleibt ein Vorschlag), mit „aus der E-Rechnung“; ein eigenes geht vor. Ihre Umsatzsteuer zählt statt des Satzes der Kategorie,
     für den gezahlten Teil (Kontor rechnet aus Zahlungen; streng genommen steht die Vorsteuer schon mit Rechnung und Leistung zu).
     Selbst entschieden: nie mehr als die ausgewiesene Steuer (§ 15 Abs. 1 S. 1 Nr. 1 UStG), auch wenn die Zahlung nicht passt –
     dann mit Hinweis; einer Schlussrechnung nur, was sie offen lässt, das vorher Gezahlte mit den Zahlungen von davor (oder bis
     zwei Wochen danach gebucht, bei einer schon ganz bezahlten jederzeit); eine Dauerrechnung zählt einmal – an die weiteren Monate
     nicht gehängt, zählen sie mit dem Satz der Kategorie (an jede Zahlung gehängt ließe sie sich nicht von doppelt Gezahltem
     trennen); gehören mehrere Rechnungen zu einer Teilzahlung, zählen im Zweifel die mit der geringsten Steuer zuerst; was über sie
     hinaus gezahlt ist, zählt nur mit dem Satz der Kategorie, wenn noch eine gewöhnliche Rechnung daran hängt; Erstattungen und
     Gutschriften im Monat, in dem das Geld kommt (§ 17), Abschlagsrechnungen (326, 386, 875) erst bei Zahlung; eine spätere Zahlung
     ändert keine frühere (der Monat kann abgegeben sein); Kategorien ohne Umsatzsteuer bleiben ohne; Reverse Charge und EU-Einkauf
     werden genannt, ihre Kennzahlen (46/47, 84/85, 89, 61, 67) füllt Kontor nicht. (umgesetzt in 3.18.353)
  3. Vorschlag des Umsatzes. Wie bei jedem Beleg über den Assistenten (kein zweiter Weg auf der Seite): die E-Rechnung in den Chat, er
     findet den Umsatz über ihre Daten – zu zahlen oder brutto, auch abzüglich Skonto, IBAN, Rechnungsnummer im Zweck, wie immer die
     Bank sie umbricht; nennt der Zweck die Nummer, auch bei Teilzahlung oder später Zahlung (nur neben passendem Betrag,
     IBAN oder Name – viele Aussteller haben dieselbe). Eine Zahlung vor dem Rechnungstag zählt weniger, wenn die Rechnung noch auf
     eine Überweisung wartet. Beträge in anderer Währung und Geld in die falsche Richtung werden genannt, nicht verglichen. Geht sie
     nicht auf, wird nichts nach ihren Zahlen vorgeschlagen, der Assistent sagt warum. (umgesetzt in 3.18.370)

- **Ausschüttungsvorschlag je Gesellschaft** (Nutzer, 2026-12-25: „je Gesellschafter Anteil am steuerlichen Ergebnis und Steuer
  darauf … gegen die verfügbare Liquidität nach Tilgung“; Kontor überweist nie und bucht nichts von selbst):
  - **Anteile mit Datum:** Die Anteile stehen weiter nur am Bereich, dazu frühere Listen mit ihrem letzten Tag. Ein Jahr mit
    Wechsel wird dort geteilt: jede Zahlung zählt für die Gesellschafter ihres Tages, AfA nach Monaten, was keinen Tag hat,
    gleichmäßig – so rechnet das Steuerrecht ohne andere Vereinbarung zu (Zu- und Abfluss, § 11 EStG; BFH 19.8.1986 IX S 5/83).
    Selbst entschieden (zurückzunehmen auf Wunsch): eine abweichende Verteilung fürs ganze Jahr (nur mit Vereinbarung aller vor
    Jahresbeginn, BFH 25.9.2018 IX R 35/17) nicht abgebildet; Nettovermögen, Beteiligung und Kalkulationen gehen weiter nach den
    heutigen Anteilen. Eine Rechnung für Steuerseite, Anlage V und Paket (`partners.py`). (umgesetzt in 3.18.357)
  - **Vorschlag der GbR** (Steuer → Ausschüttung, `distributions.py`): Steuer = Anteil am Ergebnis × Satz am Bereich, bei Verlust 0;
    ohne Satz „unbekannt“ und kein Vorschlag. Verteilt nach Anteilen (§ 709 Abs. 3 BGB), so hoch, dass auch der mit dem höchsten
    Satz seine Steuer decken kann; Entnommenes geht ab. Reicht das Geld nicht, alle auf dieselbe Höhe je Prozent, die Lücke je
    Gesellschafter genannt. Verfügbar = Konten heute − Raten und geplante Ereignisse der nächsten Monate − geschuldete
    Umsatzsteuer − Rücklage je Gesellschaft. Raten aus den einzelnen Abbuchungen (Höhe, Tag und Rhythmus je Darlehen, erst ab der
    zweiten; Einmaliges und Ausgebliebenes wird genannt), außer es ist eine eingetragen: Der Durchschnitt der Planung über zwölf Monate zählt ein
    neues Darlehen zu niedrig und eine Sondertilgung als Rate, und am Monatsende rutscht eine Rate übers Wochenende in den
    nächsten Monat. Gesellschafterdarlehen: Die Rückzahlung ist eine Rate, keine Entnahme (sie mindert eine Schuld der
    Gesellschaft); Zahlungen über Kapitalkonten sind Entnahmen. Selbst entschieden (zurückzunehmen auf Wunsch): Vorausschau 3 Monate (1–12 einstellbar); künftige
    Mieten und laufende Kosten zählen nicht mit – nichts geschätzt, für Größeres die Rücklage; was unsicher ist (Darlehen ohne
    Rate, alte Umsatzsteuer ohne gefundene Zahlung), wird genannt, nicht abgezogen; Einlagen werden genannt, nicht verrechnet;
    eine Entnahme zählt für das Jahr, das ihr Zweck nennt, sonst für das der Buchung; ein Verlust gilt als 0 Steuer, nicht als
    Ersparnis. Keine Überweisung, keine Buchung: Verbucht wird über die vorhandenen Regeln. (umgesetzt in 3.18.368)
  - **Gewinnausschüttung der GmbH** (Nutzer: „GmbH getrennt … fehlende Zahlen benennen statt schätzen“): höchstens der Bilanzgewinn
    (§ 29 GmbHG), je Jahr aus dem Jahresabschluss eingetragen, weniger schon Ausgeschüttetes, und höchstens das verfügbare Geld;
    ist ein späterer eingetragen, nur der (er enthält den Vortrag).
    Einbehalten 25 % Kapitalertragsteuer (§ 43a EStG) und 5,5 % Solidaritätszuschlag darauf, fällig am Tag der Auszahlung (§ 44
    Abs. 1 EStG); je Zeile „Du“ (Anteil am Bereich) und „Übrige“. Selbst entschieden (zurückzunehmen auf Wunsch): Kirchensteuer und
    Teileinkünfteverfahren nur benannt; laufende Kosten und Steuern der GmbH nicht geschätzt, sondern als Rücklage einzutragen.
    Gewerbliche Personengesellschaften damals noch nicht (ihr Gewinn stand nicht in Kontor) – seit den Buchhaltungsdaten schon,
    siehe „Steuer fertigstellen“. (umgesetzt in 3.18.371)
  - **Rechnung je Immobilie nach den Anteilen von damals** (Nutzer: „dieselbe Rechnung benutzen – keine zweite“): Gebuchte Jahre mit
    anderen Gesellschaftern, Anteilen oder Sätzen als heute rechnen die Steuer dort und im Konto der Immobilie nach Steuern wie
    unter Steuer; ausgeschiedene Gesellschafter haben eine Zeile. Plan und Szenarien mit eigener Gesellschafterliste bleiben bei
    ihrer Liste. (umgesetzt in 3.18.376)

- **Steuer fertigstellen** (Auftrag des Nutzers, 2026-12-26: „mit dem Projekt zu einem Abschluss kommen und alle Features implementieren,
  die noch sinnvoll sind“):
  - **Vorfälligkeitsentschädigung nach Wahl je Buchung** – selbst entschieden (zurückzunehmen auf Wunsch): „Umschuldung, weiter vermietet“
    macht sie zu Schuldzinsen des Darlehens (Entgelt für das Kapital, § 9 Abs. 1 S. 3 Nr. 1 EStG; Zeile Schuldzinsen), „Verkauf oder
    privat“ zählt nicht zur Vermietung (BFH IX R 42/13); bis zur Wahl zählt sie nicht und steht als offen da, weil die Buchung den Grund
    nicht nennt. Gilt jetzt auch für eine unter einer Kategorie der Immobilie gebuchte – die zählte bisher ungefragt als Kosten. Eine
    Gesellschaft mit Gewinneinkünften zieht sie immer ab. (umgesetzt in 3.18.401)
  - **Zinsen der Erhaltungsrücklage sind Kapitalerträge** – selbst entschieden (zurückzunehmen auf Wunsch), statt der früheren Empfehlung
    „als Miete lassen“: Anlage KAP bzw. FE-KAP (R 21.2 Abs. 2 EStR), nicht im Ergebnis des Objekts. Andere Zinsen unter dem Ast (Verzugszinsen
    des Mieters, Bausparvertrag für das Objekt) bleiben Vermietung (§ 20 Abs. 8 EStG). Auf der Seite der Investition gehören sie weiter zur
    Anlage – dort zählt, was sie bringt, nicht die Einkunftsart. (umgesetzt in 3.18.401)
  - **Vorschlag für gewerbliche Personengesellschaften und Einzelunternehmen** (GmbH & Co. KG, KG, OHG; Steuer → Ausschüttung) – selbst
    entschieden (zurückzunehmen auf Wunsch): Gewinn vor Gewerbesteuer aus der Buchhaltung des Geschäftsjahres, das im Jahr endet (§ 4a
    EStG), die gebuchte Gewerbesteuer hinzugerechnet (§ 4 Abs. 5b EStG); der steuerliche Gewinn lässt sich eintragen, weil Kontor
    Sondervergütungen und Abweichungen der Steuerbilanz nicht kennt. Messbetrag: auf 100 € abgerundet, − 24.500 €, × 3,5 %, auf volle
    Euro ab – oder der aus dem Bescheid; Hebesatz je Gemeinde eingetragen, nie geraten (0: freier Beruf). Anrechnung je Gesellschafter
    (§ 35 EStG): 4 × sein Teil am Messbetrag, höchstens sein Teil der Gewerbesteuer und seine Steuer; Teile nach den Gesellschaftern am
    Jahresende (BFH IV R 5/14), eine Kapitalgesellschaft (an der Rechtsform im Namen erkannt) bekommt nichts. Gesellschafterwechsel:
    der Gewinn nach Tagen. Offene Gewerbesteuer, Löhne und laufende Kosten werden nicht vom Geld abgezogen, sondern sind als Rücklage
    einzutragen (Vorauszahlungen kennt Kontor nicht) – die Seite sagt es. Nicht abgebildet: § 15a, § 34a EStG, Hinzurechnungen,
    Kürzungen und Gewerbeverlust (nur über den eingetragenen Messbetrag). (umgesetzt in 3.18.404)
  - **Formular der Voranmeldung, auch für künftige Jahre** (vom Nutzer: soll immer funktionieren, nicht nur für 2027 – aktualisieren
    oder ein Hinweis, dass er aktualisieren muss; die Voranmeldung gibt er selbst bei ELSTER ab): 2026 und 2027 am Vordruckmuster
    des BMF geprüft (Zeilen 49–52 für Kz 39, 83, 50, 37). Fehlt ein Jahr, sagt es die Seite; der Nutzer lädt das PDF des BMF im
    Browser und liest es ein (`vat_form.py`) – Kontor holt es nicht selbst, weil die Seite des BMF eine Prüfung „kein Roboter“
    verlangt. Übernommen wird nur, was eindeutig ist; eine Kennzahl, die fehlt oder anderes bedeutet, braucht ein Update. Ein in
    Kontor geprüftes Formular geht vor. **Kz 50 und 37 positiv** (bisher negativ): Der Vordruck nennt sie „Minderung“ und kein
    Vorzeichen; mehrere Softwarehersteller nennen den positiven Betrag, und ELSTERs Schema nimmt nach ihren Angaben dort nichts
    Negatives an (das Schema selbst nicht gesehen). (umgesetzt in 3.18.427)
  - **Aufteilung der Vorsteuer bei gemischter Nutzung (§ 15 Abs. 4 UStG): bewusst nicht umgesetzt** – selbst entschieden (zurückzunehmen
    auf Wunsch): Ein Prozentsatz fügt sich nicht ohne Umbau ein. Kontor kennt je Zahlung einen Satz (19, 7, 0) und leitet daraus überall
    Netto und Steuer ab – Voranmeldung samt E-Rechnung und Berichtigung (§ 17), Anlagenverzeichnis, Anlage V, Cashflow und Planung je
    Immobilie, Jahre der Kalkulation. Der nicht abziehbare Teil gehört aber in die Kosten bzw. Anschaffungskosten (§ 9b EStG); an jeder
    dieser Stellen bräuchte es einen dritten Betrag, und eine vergessene rechnete still falsch. Dazu ändert sich der Schlüssel mit der
    Nutzung – das verlangt § 15a, der nicht gebaut wird. Was sich einer Nutzung zuordnen lässt, geht heute schon (und geht auch
    rechtlich vor): je Nutzung eine Kategorie, steuerfrei ohne, sonst mit Vorsteuer. Wieder aufnehmen, wenn es einen echten Fall gibt.
- **Zwischenstände auf GitHub, weiter nach dem Nutzungslimit** (Nutzer, 2026-12-25): Viele Chats nebeneinander erreichen das Limit;
  dann soll jeder weiterarbeiten, sobald es wieder geht, ohne dass der Zwischenstand verloren geht – Unfertiges immer auf GitHub.
  Ändert „nur `main` auf GitHub“ (2026-11-24): Versionen weiter nur auf `main`, dazu je Sitzung ihr Zweig `claude/…` für Unfertiges.
  Umsetzung: `release.py --sichern` als einziger Weg dorthin (sucht nach Persönlichem, weil das Repo öffentlich ist; nie
  Force-Push; der Guard sperrt den Push von Hand wie bisher), das Lagebild nennt den eigenen Zwischenstand in einem neuen Klon; bei
  längerer Arbeit eine stündliche geplante Aufgabe im Chat, die von selbst weitermacht. (umgesetzt in 3.18.326)
- **Bilanz-Grafiken: Mausrad und Ziehen auf der Betragsachse getauscht** (Nutzer, 2026-12-25): Das Mausrad vergrößert oder verkleinert
  den Wertebereich (um den Wert unter dem Zeiger), nach oben/unten ziehen verschiebt ihn; bisher umgekehrt. Umsetzung: gilt für alle
  Grafiken der Bilanz und den Verlauf im Seitenfenster (`chartGestures`); am iPhone, wo es kein Mausrad gibt, verschiebt ein Finger und ein zweiter
  dazu zoomt. Selbst entschieden: Beim monatlichen Cashflow vergrößern weiter beide – dort beginnen die Balken bei null, zu
  verschieben gibt es nichts. (umgesetzt in 3.18.332)
- **Firmenwert je Beteiligung nach wählbarem Verfahren** (Auftrag des Nutzers, 2026-12-25): Stand des Bereichs (bleibt Standard, ohne
  Wahl ändert sich nichts), Substanzwert, EBITDA × Vielfaches minus Nettofinanzschulden; EBITDA vorerst aus dem Cashflow und so
  gekennzeichnet, später aus BWA/SuSa; Bereinigungen als Liste (Betrag, Zeitraum, Grund); jeder Wert mit Herleitung und Stand, über
  mehrere Stufen, Kreise erkannt; nichts schätzen; gebucht wird über die bestehende Regel Beteiligung mit ihrer Freigabe; Cash sinkt →
  der Wert sinkt mit. Fachlich nach Standard (Multiplikatorverfahren mit Brücke vom Unternehmens- zum Eigenkapitalwert). Selbst
  entschieden (zurückzunehmen auf Wunsch): ein Umsatz ohne Kategorie im Zeitraum macht den Wert unbekannt (er könnte alles sein, das
  Vielfache vergrößert den Fehler); es zählen nur volle Monate, begrenzt durch den letzten Abruf der Bank; EBITDA nicht über null →
  unbekannt statt negativ (ein Vielfaches eines Verlusts sagt nichts aus); Kapitalgesellschaft nie unter null (Haftung),
  Personengesellschaft schon; Immobilien und Sachwerte stecken im Vielfachen, nur ausgewählte zählen zusätzlich (sonst doppelt);
  Umsatzsteuer bleibt im EBITDA aus dem Cashflow (Ein- und Auszahlungen sind brutto), Lohn-, Kfz- und sonstige Steuern auch,
  Ertragsteuern und ihre Erstattung nicht (nach Kategorie, sonst nach dem Text der Zahlung; sagt beides nichts, ist der Wert
  unbekannt); ein Marktwert zählt, bis das Konto auf null steht (sonst zählte nach dem Verkauf beides); im Monatstakt wartet ein
  Monatsende auf den vollständigen Abruf und wird dann von selbst nachgeholt; ist der heutige Wert unbekannt, wird nichts gebucht,
  auch kein vergangener Tag; Pakete enthalten keine Bewertung (eigene Zahlen). Nicht abgebildet:
  latente Steuern im Substanzwert (Hinweis in der Herleitung), Pensionen, normalisiertes Working Capital, Abschläge für Minderheit
  oder fehlende Handelbarkeit, die Haftsumme eines Kommanditisten (§ 171 HGB – die Rechtsform sagt nicht, wer er ist; Hinweis in
  der Hilfe). In der Demo rechnet die UG so. (umgesetzt in 3.18.336)
  - **EBITDA aus der Buchhaltung** (die Entscheidung oben, eingelöst; Auftrag des Nutzers, 2026-12-26: „alle Features
    implementieren, die noch sinnvoll sind“). Selbst entschieden (zurückzunehmen auf Wunsch): Die Buchhaltung gilt ab den ersten zwölf Monaten, die ihre
    Dateien belegen und in denen nichts mehr zu prüfen ist (kein Konto ohne Posten, Soll = Haben, Geschäftsjahr nicht nur
    angenommen, nicht SuSa und BWA gemischt); danach kein stiller Rückfall auf den Cashflow, nur weil sie alt wird – ihr Alter steht
    dabei, nach 18 Monaten (ein Jahr und die Zeit, den nächsten Abschluss zu erstellen) ist der Wert unbekannt. Quelle je
    Gesellschaft auch fest wählbar (vom Nutzer am selben Tag bestätigt: automatisch die Buchhaltung, auch aus dem Data-Warehouse,
    und jederzeit fest der Cashflow). Nettofinanzschulden: die Konten am Bewertungstag plus was die letzte vollständige SuSa an ihrem Stichtag
    über die Konten hinaus zeigt – am Stichtag genau die Nettofinanzschulden der Buchhaltung, danach von jeder Zahlung
    fortgeschrieben (so sinkt der Wert weiter mit dem Geld). Schulden bei Gesellschaftern zählen bei Kapitalgesellschaften als Schuld, bei
    Personengesellschaften nicht (oft Kapital); Rückstellungen und Finanzanlagen ohne Konto nur benannt. Bereinigungen gelten für beide
    Quellen oder nur für eine (sonst doppelt, was die Buchhaltung schon abgrenzt). Wechselt die Quelle seit der letzten Buchung, wartet
    die Wertanpassung immer auf Freigabe, auch bei „Vollautomatisch buchen“. (umgesetzt in 3.18.407)
  - **Wertenachweise mit getrennten Spalten für Soll und Haben oder Aktiva und Passiva** (selbst entschieden, zurückzunehmen auf
    Wunsch): Je Zeitraum zwei Spalten werden zu einem Saldo mit Seite. Stehen irgendwo in der Datei bei einem Konto beide Seiten,
    sind es Bewegungen, keine Salden – dann zählt nichts daraus, und die Spalten sind genannt. (umgesetzt in 3.18.408)
  - **Zahlungsziele: offene Posten als Datei** (Auftrag des Nutzers, 2026-12-26). Selbst entschieden (zurückzunehmen auf Wunsch):
    Die Liste (CSV, Excel, PDF) kommt zu den anderen Dateien der Gesellschaft. Überfällig zählt ab dem Tag der Liste, nicht ab heute –
    was danach bezahlt wurde, kennt sie nicht. Stufen: nicht fällig (bis 30 Tage, später), überfällig 1–30, 31–60, 61–90, über 90
    Tage, ohne Fälligkeit. Ein Zahlungsziel in Tagen wird kein Datum, ein unlesbarer oder unmöglicher Fälligkeitstag (vor der
    Rechnung) auch nicht: nichts geschätzt. Für Kunden und Lieferanten gilt je die neueste Liste. Abgestimmt nur mit einer SuSa,
    die am Tag der Liste endet: je Personenkonto, sonst mit dem Sammelkonto. Bei Lieferanten heißt eine Liste mit Vorzeichen nach
    der Mehrheit ihrer Beträge „geschuldet“; ist es nicht zu erkennen, fragt Kontor einmal. Offene Posten stehen neben der Bilanz,
    nicht im Nettovermögen. (umgesetzt in 3.18.414)
  - **Der Assistent liest Firmenwert und offene Posten** (`get_company_value`, `get_company_books`), Namen und Rechnungsnummern nur auf
    Verlangen und als Daten gekennzeichnet. **Kein Werkzeug für Lohnabrechnungen**: Kontor hat keine Daten dafür – die SuSa nennt nur
    die Summe der Personalkosten, die der Assistent schon liest; einzelne Abrechnungen wären Personaldaten Dritter ohne Nutzen für
    Vermögen und Firmenwert. Selbst entschieden (zurückzunehmen auf Wunsch). (umgesetzt in 3.18.419)
- **Steuer und Buchhaltung ein Menüpunkt** (Vorschlag des Nutzers als Frage, 2026-12-26: „Steuer und Buchhaltung liegt ja schon nah
  beisammen … Lässt sich das irgendwie zusammenfügen?“; Zuschnitt, Name und Symbol von Claude entschieden, vom Nutzer noch nicht
  bestätigt – auf Wunsch zurückzunehmen): „Steuer & Buchhaltung“ statt zweier Menüpunkte, mit einer Reiterleiste –
  Steuerübersicht (vorher „Auswertung“, neben der BWA zweideutig), Anlage V, Umsatzsteuer, Ausschüttung, Steuerberater, nach einem
  Strich Bilanz und GuV, Kennzahlen, Dateien; die gewählte Gesellschaft gilt in allen Reitern. Beide Wörter im Namen, weil
  „Buchhaltung“ allein die private Steuer verschweigt und „Steuer“ allein Bilanz und Kennzahlen; eine Reiterleiste statt zweier
  Ebenen (ein Klick weniger); die Marke „Alpha“ dort kurz als „α“, damit der Name in eine Zeile passt. Symbol: ein Taschenrechner –
  das ausgefüllte Rechteck der Steuer gefiel dem Nutzer nicht („einfach nur ein Viereck“). (umgesetzt in 3.18.385)
  - **Der Menüpunkt heißt nur noch „Steuer“** (Nutzer, 2026-12-26: „Buchhaltung ist doch der falsche Begriff, oder? Buchhaltung ist ja
    fast ganz Kontor“, „Vielleicht Naming einfach ‚Steuer‘? Oder ein anderer Oberbegriff“): fünf der acht Reiter sind Steuer, die drei
    anderen (Bilanz und GuV, Kennzahlen, Dateien) lesen, was der Steuerberater liefert; sie stehen in der Reiterleiste, und die Schnellsuche
    findet sie unter ihren Namen, auch unter „Buchhaltung“. Verworfen: „Steuer & Abschlüsse“ (lang), „Rechnungswesen“ (wieder fast ganz
    Kontor), „Gesellschaften“ (die private Steuer steht auch dort). „Buchhaltung“ bleibt der Name der Quelle neben Konten und Cashflow
    („laut Buchhaltung“, „EBITDA aus der Buchhaltung“). Die Marke steht wieder ausgeschrieben da („Alpha“ statt „α“). (umgesetzt in 3.18.428)
- **Planung: der laufende Monat als eigene Planspalte** (Nutzer, 2026-12-26 – „nur dann, wenn das automatisch angepasst wird …
  dann kommen nach und nach Zahlungen rein und gehen raus, dann sollten die entsprechend berücksichtigt werden“; sonst sollte der
  Monat bei seinen Planwerten bleiben, bis er abgeschlossen ist, änderbar, mit dem Ist daneben): Beides ist erfüllt – neben dem Ist
  (das reines Ist bleibt, siehe „der laufende Monat trägt seinen Stand im Kopf“) steht derselbe Monat als Plan: gebucht und was laut
  Plan noch kommt, je Kategorie, nach jedem Abgleich von selbst neu; eigene Planwerte bleiben änderbar, bis der Monat vorbei ist. Grund:
  Vorher fehlte in jedem Planmonat, was im laufenden noch aussteht (Gehalt, Miete, Raten) – kurz nach Monatsbeginn bis zu ein
  ganzer Monat. Planmonate, Jahressummen, Vorschau, Bilanz, Diagramme über den Plan, Excel und Assistent rechnen ab dem erwarteten Monatsende.
  Selbst entschieden: Je Kategorie zählt das Größere aus Plan und Gebuchtem (nie gegen die Richtung des Plans; eine Erstattung
  ist keine Erfüllung); was für mehrere Kategorien zusammen geplant ist, zählt zusammen; Zins und Tilgung eines Darlehens sind eine Rate
  (sonst käme der am Monatsende belastete Zins zur schon gezahlten Rate dazu); ein geplantes Ereignis gilt als bezahlt, soweit eine Kategorie
  ihrer Seite über ihrem Plan liegt, ab einem Zehntel seines Betrags (darunter ist es ein etwas teurerer Monat), der Tooltip nennt
  sie; keine Wertsteigerung im laufenden Monat (der Stand von heute enthält sie); Umsätze ohne Kategorie zählen zusätzlich, bis sie
  zugeordnet sind – Kontor ordnet nie selbst zu. Der Ausschüttungsvorschlag bleibt bei seiner eigenen, vorsichtigen Rechnung.
  (umgesetzt in 3.18.396)
- **Assistent: Vergleiche nebeneinander** (Auftrag des Nutzers, 2026-12-26: alle noch sinnvollen Funktionen umsetzen; Zuschnitt
  selbst entschieden, zurückzunehmen auf Wunsch): ein Werkzeug für Zeiträume, Bereiche, Immobilien und Gesellschaften, fertig
  gerechnet von Kontor – das Modell rechnet keinen Unterschied selbst. Höchstens sechs Spalten, jede gegen die erste. Vergleichbar
  gemacht: ein laufendes Jahr gegen dieselben Monate, ungleich lange Zeiträume je Monat, Miete und Kosten je m² und Monat, Margen; Prozent
  nur gegen eine Größe über null (gegen einen Verlust sagt es nichts). Unbekannt statt null: Schulden ohne verknüpftes
  Darlehenskonto, Kauf-, Verkaufs- und laufendes Jahr je m². Die Fläche kommt nur aus der Kalkulation (Mietverträge
  nennen nur Vermietetes). Erst ab 32 Tsd. Token (im kleinen Kontext fehlte der Platz zum Denken). Vergleichszahlen von außen: als Datei
  oder über die freigegebene Internetsuche, beides gab es schon – kein eigener Bestand an Branchenzahlen (veraltet, Lizenz
  unklar). (umgesetzt in 3.18.406)

- **Kalkulation speichert sich selbst** (Nutzer, 2026-12-26: Reste der Oberfläche einheitlich machen; umgesetzt in 3.18.403).
  Selbst entschieden (zurückzunehmen auf Wunsch): (1) Ausprobiert wird in einer Kopie; dazu „Änderungen zurücknehmen“ auf den Stand
  beim Öffnen der Immobilie – ohne Speichern-Knopf ginge sonst der Weg zurück verloren. (2) „Neu berechnen“ entfällt, das Ergebnis
  folgt jeder Eingabe. (3) Was sich nicht speichern lässt, bleibt stehen und hält das Szenario fest, bis es stimmt oder zurückgenommen
  ist. (4) Anderswo inzwischen geändert: abgelehnt statt überschrieben. (5) Die Darlehenskonten der anderen Szenarien bleiben beim
  Speichern erhalten (bisher zählten nur die Namen des offenen).
- **Echtes Minus „−“ für Beträge** (Nutzer, 2026-12-26: Reste der Oberfläche einheitlich machen; umgesetzt in 3.18.409): Beträge
  und Zahlen auf der Seite und in den Meldungen zeigen „−“ wie die Prozente schon. Eingelesen werden „-“, „−“ und „–“, die Suche findet
  mit jedem dasselbe. Selbst entschieden (zurückzunehmen auf Wunsch): Beim Kopieren aus der Seite wird daraus „-“, damit Excel und
  Numbers eine Zahl erkennen (mit „−“ bliebe es Text); Excel-Dateien enthalten ohnehin Zahlen. Den Bindestrich behalten die Texte, die
  nach MoneyMoney geschrieben werden (unverändert, sonst fände Kontor seine eigenen Buchungen anders vor), und die Briefe und PDFs.
- **„Anlage“ statt „Zielkonto“ unter Cashflow-Positionen, unter dem Ast einer Investition von selbst** (Nutzer, 2026-12-26; umgesetzt in
  dieser Version): Was unter der Kategorie einer angelegten Investition als „Sparen & Anlegen“ zählt, geht in ihr Konto – auch bei
  Beteiligungen. Selbst entschieden (zurückzunehmen auf Wunsch): nur, wenn sie genau ein Anlagekonto im Bereich hat (bei mehreren
  sagt die Kategorie nicht, welches); deine Wahl bei Kategorie oder Empfänger geht vor; es gilt der nächstliegende Ast, bei einer
  Immobilie weiterhin nur Kauf und Ausbau. Die Zeile im Cashflow heißt „Anlage ohne Konto“. „Zielkonto“ bleibt bei den
  Gegenbuchungsregeln – dort ist es das Konto, in das gebucht wird.
- **Gedächtnis auch am hinzugefügten iPhone** (Nutzer, 2026-12-26; umgesetzt in 3.18.415): Einstellungen → KI-Assistent zeigt dort
  die Notizen, wenn der Assistent vom iPhone antworten darf. Ändern, anheften und vergessen mit Face ID; ein iPhone, das nur ansehen
  darf, sieht sie ohne Knöpfe. Schalter, Exportieren und Importieren bleiben am Mac.
- **Hinweis auf ein Update schiebt keine offene Seite nach unten** (umgesetzt in 3.18.415): Selbst entschieden (zurückzunehmen auf
  Wunsch): Er steht beim Start
  sofort da, wird die Version später gefunden, erst beim Öffnen der nächsten Seite; bis dahin sagen es das Zeichen bei den Einstellungen und „Offen“ in der
  Übersicht. Abgelehnt: dauerhaft Platz dafür frei halten – kostet auf jeder Seite eine Zeile.
- **Rundgang durch alle Seiten** (Auftrag vom 2026-12-26: Uneinheitliches und Abgeschnittenes beheben; umgesetzt in dieser
  Version). Selbst entschieden (zurückzunehmen auf Wunsch): „p.a.“ überall ohne Leerzeichen; Schalter und „Alle Konten“ beginnen groß; der
  Zins steht in Sammelzeilen immer nach der Tilgung. So gelassen: „±0%“ in den schmalen Spalten der Brücken (Platz) und die Knöpfe
  „Speichern“ unter Bereiche, Konten, Cashflow-Positionen und Buchungsregeln – dort bestätigt das Speichern Vorschläge oder löst Buchungen aus.

- **E-Rechnungen selbst verknüpfen** (Auftrag des Nutzers, 2026-12-26: Regeln auch für anderes Wiederkehrendes; Zuschnitt selbst
  entschieden, zurückzunehmen auf Wunsch): Kontor verknüpft eine E-Rechnung im Belegordner selbst mit ihrem Umsatz, wenn Nummer, Betrag,
  Aussteller und Richtung sicher zu genau einem passen – nur in Kontor, einmal bestätigt (Einstellungen → Belege), ab Werk aus,
  jede Verknüpfung lösbar, im Protokoll; bei einem zweiten Treffer nie. Nur E-Rechnungen: Ihre Zahlen stehen in den Daten und gehen
  nachgerechnet auf; bei Scans und gewöhnlichen PDFs wären sie aus dem Text erraten, und ein falscher Beleg verfälscht die Vorsteuer. Die Regel
  steht in keiner Sicherung (keine Datei von außen schaltet sie ein). (umgesetzt in 3.18.418)
- **Bewusst keine weiteren Regeln, die von selbst handeln** (2026-12-26, selbst entschieden, zurückzunehmen auf Wunsch) – geprüft, was sonst
  noch wiederkehrt: *Belegart und Rechnungsdatum* aus dem Text (bleibt Vorschlag: das Datum entscheidet über den Zeitraum der Steuer, der Text
  ist nicht sicher; die E-Rechnung nennt ihres schon selbst). *Voranmeldung als abgegeben, Rechnungen, Abrechnungen, Mahnungen* (gehen
  an Dritte oder das Finanzamt: jedes Mal eine Erklärung des Nutzers; der Hinweis zum Termin nimmt die Routine schon ab).
  *Auffällige Zahlungen als erledigt* (die Regel verdeckte genau, was sie zeigen soll; ein bekannter Grund genügt dem Assistenten als
  Notiz). *Mietzahlung zum Mietvertrag, Umbuchungen* (erkennt Kontor längst selbst, ohne Regel). *Wiederkehrende Buchungen in
  Offline-Konten* (gibt es: Buchungsregeln). *Gleiche Umsatzsteuer je Zahlung* (dafür gibt es den Satz je Kategorie).

- **Demo: Beispielfragen ohne Modell** (Wunsch des Nutzers, 2026-11-22; Zuschnitt 2026-12-26 selbst entschieden, zurückzunehmen auf
  Wunsch): Ist kein Modell eingerichtet (oder der Assistent aus), zeigt der Assistent in der Demo fünf vorbereitete Fragen; die Antworten
  sind feste Texte, jede Zahl rechnet Kontor beim Klick aus der Demo-Welt, darunter steht „Beispiel ohne Sprachmodell“. Eigene
  Fragen beantwortet dort nur ein Modell – keine gespielten Antworten: Eine Demo, die mehr zeigt, als Kontor kann, täuscht. Mit
  Modell antwortet es wie bisher selbst. (umgesetzt in 3.18.421)

- **Assistent: was nicht mehr gebaut wird** (Auftrag des Nutzers, 2026-12-26: zu einem Abschluss kommen; Auswahl selbst entschieden,
  zurückzunehmen auf Wunsch). (umgesetzt in 3.18.422)
  - *Eigenes KI-Dokumentmodell für Scans und schwierige PDFs* (GLM-OCR, PaddleOCR-VL, granite-docling): Das Modell des Chats
    sieht Bilder und PDF-Seiten inzwischen selbst, Buchhaltungsdateien liest fester Code mit Abstimmung. Ein weiteres Modell kostete
    Arbeitsspeicher neben dem des Chats, und seine Zahlen müssten trotzdem alle im Text stehen – was dort nicht steht, hilft
    es nicht zu lesen. Wieder aufnehmen, wenn eine echte Auswertung am Mac falsch oder gar nicht gelesen wird.
  - *Fertige Bibliotheken in abgeschirmten Helfern:* bleibt erlaubt (oben), aber keine wird auf Vorrat eingebaut: Jede ist
    fremder Code, der feindliche Dateien liest, und braucht laufende Pflege. Kommt eine, dann so: eigener Prozess in der Sandbox ohne
    Netz (`-I -S`, Datei über stdin, geprüftes JSON zurück), nur fertige Wheels, je Paket Version, SHA-256, Lizenz (nur MIT, BSD, Apache 2.0,
    MPL 2.0) und Herkunft fest in `components.LIBRARIES`, geladen nur nach Klick, abgelegt unter `.python/libs/`; der Kern lädt nie eines.
  - *Prüfsatz für Modelle in den Einstellungen:* bleibt Entwickler-Werkzeug (`tests/assistant_eval`). Er belegte den Mac stundenlang für
    eine Entscheidung, die ein-, zweimal im Jahr ansteht; Vorschläge für Modelle kommen mit den Versionen.
  - *HEIC als Bild für das Modell:* llama.cpp liest es nicht; Kontor liest den Text darin mit der Texterkennung von macOS. Fürs
    Ansehen durch das Modell genügt ein Bildschirmfoto.
  - *Denkstufen:* umgesetzt (vorgeladenes Grundpaket, vier Stufen, zweites Modell nur für „Kurz erklären“, Neu-Eingelesenes unter der Antwort);
    ob ein zweiter Platz oder Vorausraten etwas bringt, entscheidet eine Messung („Am echten Gerät prüfen“).

- **Nachtlauf schneller** (Nutzer, 2026-12-27: „mehr Kerne in Github für den Nachtlauf belegen, damit es schneller geht“): Mit 112 Jobs, 11
  Rechnern und je einem von vier Kernen dauerte er rund 18 h, und der große Sprung wartet auf einen grünen. Jetzt 18 der 20 Rechner
  und je Job alle vier Kerne, die längsten zuerst: rund 5 h bei etwa gleich vielen Fällen. Dafür warten die Tests einer Version, die in
  dieser Zeit erscheint, etwas länger auf freie Rechner. (umgesetzt in 3.18.441)

- **Fertige Zweige löschen sich selbst** (Nutzer, 2026-12-27: „fertige Zweige sollen künftig selbst gelöscht werden. Falls das nicht geht
  bitte keine mehr erstellen“): Seit den Zwischenständen auf GitHub (3.18.326) blieb je Chat ein geleerter Zweig liegen, zuletzt 23 –
  löschen kann ihn keine Cloud-Sitzung (der Proxy lehnt ab). Jetzt löscht GitHub selbst, nach den Tests jeder Version und einmal am
  Tag, jeden Zweig `claude/…`, der genau einer veröffentlichten Version entspricht; Unveröffentlichtes bleibt, und jeder Zweig mit
  anderem Namen auch – der Nutzer legt weiter eigene an, die nie von selbst gelöscht werden. Dafür hat dieser eine Ablauf
  Schreibrecht im Repo. (umgesetzt in 3.18.441)

- **Erst die Tests, für alle Szenarien** (Nutzer, 2026-12-28: „Das Erste, was du dann anpasst, ist die Tests und nicht auf dieses eine
  konkrete Szenario, sondern für alle erdenklichen Szenarien“): Beim Kauf einer Immobilie oder Firma fiel immer wieder eine neue
  Schreibweise durch, weil jeder Test eine bestimmte prüfte. Jetzt steht der Vorgang einmal als Wahrheit und wird in jeder Schreibweise
  gebucht (`tests/test_notations.py`); jede Stelle, die Buchungen liest, muss sie zeigen. Damit gefunden und behoben: Kaufpreis, den das
  Darlehen direkt zahlte oder der als Umbuchung bzw. ohne Kategorie lief, fehlte in der Abschreibung; „Anschaffungskosten“ zählte als
  laufende Kosten; eine Wertanpassung mit Kategorie als Miete; Kaufnebenkosten mit Gegenbuchung als Kaufpreis; Verkaufskosten und
  Ausschüttungen unter „Investitionen“ oder „Firmen“ falsch; eine Sammelkategorie wird gefragt statt still geraten.
  (umgesetzt in 3.18.452)
- **Drei einfache Regeln fürs Kategorisieren** (Nutzer, 2026-12-28: alles zu komplex; „sag mir einmal, wie ich alles kategorisieren muss“):
  Auf dem Bankkonto sagt die Kategorie den Zweck; Geld zwischen zwei Konten mit Buchungen ist „Umbuchung“; auf dem Konto, das nur den
  Wert hält, braucht nie etwas eine Kategorie – steht dort eine, ändert sie nichts. Das ergänzt „Eine Kategorie zählt auf jedem Konto“:
  Im Konto einer Anlage ist, was nur ihren Wert meint („Wertanpassung“, „Abschreibung“), eine Wertänderung, nie Einnahme oder Kosten.
  Stehen in der Hilfe unter „Immobilie einrichten“, mit einer Tabelle. Aufbau, privat wie in einer GbR (seine Frage vom selben Tag): eine
  Gruppe (Name frei, etwa „Investitionen“), darunter je Objekt ein Ast mit eigenen Einnahmen und Kosten; was die ganze GbR betrifft,
  daneben. Nicht umgekehrt „Einnahmen › Objekt“ und „Ausgaben › Objekt“: Der Ast ist die Einheit, für die Ergebnis, AfA und Anlage V
  gerechnet werden, und Kauf, Verkauf und Zinsen sind weder Einnahme noch Ausgabe. Ein eigener Baum je Bereich („Privat › Ausgaben › …“,
  „Muster GmbH › Ausgaben › …“) zählt wie dieselben Kategorien ohne ihn. (umgesetzt in 3.18.452)
- **Die Zuordnung zählt, nicht der Name** (Nutzer, 2026-12-28): Wie eine Kategorie heißt und wo sie im Baum steht, darf nur Kontors ersten
  Vorschlag bestimmen; was der Nutzer zuordnet, gilt überall – Cashflow, Investition, Anlagenverzeichnis, Steuer. Umbenennen, Verschieben,
  eine flache Liste statt eines Baums ändern keine Zahl. Grund: „Der Kategorienname ist völlig irrelevant … Ich muss das immer steuern
  können.“ Bisher ließ sich unter dem Ast einer Immobilie nicht wählen, was eine Kategorie ist (Miete, Kosten, Kaufpreis …): nur ihr Name
  entschied. Fertig, wenn ein Test jede Kategorie beliebig umbenennt und verschiebt und jede Zahl gleich bleibt. Umgesetzt: wofür eine
  Kategorie da ist, lässt sich je Kategorie wählen (auch unter dem Ast einer Immobilie, auch ohne Ast); ohne Wahl gilt weiter, was ihr
  Name beim ersten Lesen sagte, auch wenn MoneyMoney sie später anders nennt. (umgesetzt in 3.18.453)
- **Fünf Positionen reichen immer; empfohlen ist, was sich wählen lässt** (Nutzer, 2026-12-28): Für jede Immobilie und jede
  Beteiligung genügen Einnahmen, Kosten, Kauf & Verkauf, Zinsen und Tilgung – für jede Zahlung, gleich wie grob oder fein der Baum in
  MoneyMoney ist, auch ganz ohne Kategorien oder mit falschen (dann geschätzt bzw. offen, nie verloren). Die Auswahl unter
  Cashflow-Positionen beginnt mit genau diesen fünf, und die „Empfohlenen Kategorien“ nennen dieselben fünf unter denselben Namen (eine
  Tabelle für beides: `core.INVESTMENT_BASE`); alles Feinere steht darunter und ist nie nötig. Grund: „Wo ordne ich die sonstigen
  Einnahmen der Immobilie zu? … nur als Miete oder Nebenkostenabrechnung“; empfohlen war „Erträge“, wählbar war es nicht – „das muss sich
  decken“; „lege nur die an, die du wirklich brauchst“, „Kontor soll eine oberflächliche Basis sein, die immer funktioniert“, Details
  pflegt er in MoneyMoney. Abgelöst: die eigenen Zeilen „Erträge“, „Kaufpreis & Investitionen“, „Kaufnebenkosten“ und „Verkaufskosten“
  der Empfehlung (jetzt „Einnahmen“ und „Kauf & Verkauf“; Nebenkosten und Verkaufskosten sind Unterkategorien, die Kontor am Namen
  erkennt). Dazu: Eine der fünf überstimmt der Name nie – er sagt höchstens genauer, welche Art es ist („Rücklage“ unter Kosten, steht
  dann daneben), die feinere Wahl gilt auch gegen den Namen. Fertig, wenn ein Test dasselbe Leben einer Immobilie und einer Beteiligung
  grob und fein, mit sprechenden und beliebigen Namen schreibt und überall dieselben Zahlen bekommt (`CoarseIsEnough`).
  (umgesetzt in 3.18.455)
- **Empfohlene Kategorien kurz, nach den Ordnern eines Baums; drei statt fünf, keine „Finanzierung“** (Nutzer, 2026-12-28): Die Karte
  nennt nur die Ordner, die ein Baum braucht – Einnahmen, Ausgaben, je Immobilie und Beteiligung ein Ordner mit Einnahmen, Ausgaben und
  Kauf & Verkauf –, dazu die wenigen Kategorien mit eigener Zeile (Umbuchung, Sparen & Anlegen, Tilgung nur ohne Konto; geschäftlich
  Umsatzsteuer und Gesellschafter): neun bis elf Zeilen statt 34, keine Überschriften. Was unter Einnahmen und Ausgaben liegt, ist frei –
  Kontor liest die Zeile des Cashflows am Namen, die Tabelle darunter legt sie fest; „Bei dir“ nennt den Ordner statt jeder Kategorie
  darin. Für eine Anlage reichen drei Grundpositionen: Zinsen sind eine ihrer Ausgaben (Summen, Steuer und Rechnung der Anlage gleich;
  im Cashflow stehen sie dann im Überschuss statt unter Finanzierung). Nur die Tilgung eines Darlehens ohne Konto ist keine Ausgabe und
  braucht eine eigene Kategorie; wer Zinsen und Tilgung eigens führen will, wählt sie im Menü unter „Darlehen ohne Konto“. Dazu: Eine
  für einen Ordner gewählte Einnahmen- oder Ausgaben-Position ist dort der Normalfall – eine Ebene darunter, deren Name Tilgung, Zinsen,
  Kauf oder Verkauf, Umsatzsteuer oder Gesellschafter sagt, zählt weiter als das (sichtbar an ihrer Zeile als „… (automatisch)“), die
  Wahl an der Kategorie selbst gilt immer, eine feinere Wahl am Ordner auch gegen die Namen. Grund: „super hässlich … voll
  unverständlich, was bei empfohlenen Kategorien erwartet wird. Viel zu aufgebläht, viel zu groß. Man muss auf einen Blick checken, was
  man jetzt kategorisieren soll“; „orientiere dich jetzt mal an meiner Struktur“ (je Bereich Einnahmen und Ausgaben, je Immobilie ein Ast
  mit Einnahmen, Ausgaben, Kauf/Verkauf); „Checke auch nicht, wofür ‚Finanzierung‘ gut sein soll, Zinsen habe ich doch bereits unter
  Ausgaben kategorisiert“. Löst ab: von „Fünf Positionen reichen immer“ (darüber) Zinsen und Tilgung als eigene Grundpositionen – der
  Rest gilt weiter (eine Tabelle für Menü und Karte, der Name überstimmt die Wahl nie); von „alle eigenen Kategorien untereinander“
  (2026-12-14) die Zeile je Kategorie, wo ein Ordner sie alle enthält – untereinander und ungekürzt bleibt; die Zeile je Cashflow-Position
  und die Zeilen „Darlehen › Tilgung/Zinsen“ der Karte („was angelegt sein muss, je eine Zeile“, 2026-11-24: bleibt erfüllt – jede Zeile
  der Karte ist jetzt ein Ordner oder eine Kategorie zum Anlegen, die Beispiele stehen grau dahinter). Fertig, wenn `CoarseIsEnough` das
  Leben einer Immobilie und einer Beteiligung auch mit drei Ordnern schreibt und dieselben Summen bekommt und ein Ordner „Ausgaben“ mit
  „Tilgung“ und „Zinsen“ darin richtig zählt. Zusammen mit „Eine Kategoriengruppe gibt den Ton an“ (3.18.458): Die Wahl für
  einen Ordner gilt für alles darin und sperrt es – deren fachliche Ausnahme reicht dafür eine Ebene tiefer: Einnahmen oder Ausgaben
  für einen Ordner im Ast einer Anlage sperren nicht, was dem Namen nach Tilgung, Zinsen, Kauf oder Verkauf, Umsatzsteuer, Kaution
  oder Geld der Gesellschafter ist (eine Tilgung ist keine Ausgabe); das zählt als das und bleibt einzeln wählbar. Umsatzsteuer, für
  eine Gruppe gewählt, gilt für alle darin (kein Normalfall wie Einnahmen und Ausgaben): Seite und Cashflow sagten dort
  Verschiedenes. (umgesetzt in 3.18.460)
- **Immobilie: was sie bringt, steht oben; ihre Einstellungen eingeklappt** (Nutzer, 2026-12-28): „Irgendwie finde ich auch den Bereich
  Investitionen noch nicht besonders übersichtlich. Also ich will einfach dort auch eine Immobilie sauber kalkulieren können und am
  Ende will ich auch sehen, wie viel macht die Immobilie Gewinn, also wie viel wächst mein Vermögen damit. Das sehe ich im Cashflow
  nicht wirklich […] es müsste dann im Cashflow gesondert auch die Immobilie angezeigt werden. Und wenn das nicht der Fall ist, dann
  sollte man es zumindest bei der Investitionsrechnung irgendwie sehen.“ Sein Maßstab ist seine eigene Tabellenkalkulation („finde ich
  immer noch besser als Kontor“): Eingaben oben, darunter je Jahr eine Spalte mit steuerlichem Ergebnis, Cashflow, Vermögensaufbau
  (Cashflow + Tilgung) und Rendite aufs Eigenkapital. Nachgerechnet: Kontors Kalkulation ist dasselbe Modell und trifft sie auf den Euro
  (Darlehen jährlich abgerechnet); wo beide abweichen, rechnet Kontor genauer (sofort abziehbare Kaufnebenkosten im ersten Jahr, die
  Abschreibung endet mit der Restnutzungsdauer, die Rendite in jedem Jahr nach derselben Formel). Es fehlte also nicht die Rechnung,
  sondern der Blick darauf – die Seite begann mit einem großen Formular, die Antwort stand im vierten Reiter. Deshalb: über den Reitern
  jeder Immobilie Kennzahlen aus ihrer Rechnung (Vermögensaufbau, Cashflow, Tilgung, Rendite aufs Eigenkapital des laufenden Jahres –
  mit Plan, wo es eine Kalkulation gibt –, Vermögensaufbau aller gebuchten Jahre, Eigenkapital heute), nichts neu gerechnet; die
  Einstellungen der Immobilie zu einer Zeile eingeklappt, sobald Kategorie und Konto verknüpft sind. Gewählt ist der zweite Weg, den er
  nennt – bei der Investition statt im Cashflow: Der Cashflow bleibt die Sicht auf das Geld eines Bereichs; dieselben Zahlungen dort
  noch einmal je Immobilie zu führen, hieße zwei Stellen für eine Zahl. Nicht angefasst: die Reiter selbst (siehe „Offen“).
  (umgesetzt in 3.18.462)
- **Auslagen zählen am Tag, an dem jemand sie zahlt** (Nutzer, 2026-12-28: privat für die GbR bezahlt, übers Kapitalkonto gespiegelt, Monate
  später erstattet): Eine Buchung mit echter Kategorie auf dem Kapitalkonto oder einem Darlehens-, Verbindlichkeits- oder
  Forderungskonto IST die Zahlung – Cashflow, Investition, Anlagenverzeichnis, Steuer und Voranmeldung zählen sie an diesem Tag (§ 11 EStG: Zahlt ein
  Dritter für dich, ist bezahlt). Die Erstattung ist nur Geld zurück, egal mit welcher Kategorie, und zählt nirgends ein zweites Mal.
  Grund: Bisher fehlten solche Kosten in der Steuer und solche Kaufnebenkosten in der Abschreibung. (umgesetzt in 3.18.453)
- **Eine Umsatzsteuer für mehrere Objekte** (Nutzer, 2026-12-28: „aus 2 Objekten vermischt“): Zahlung und Erstattung des Finanzamts stehen auf
  der Ebene der Gesellschaft, nie geschätzt auf die Objekte verteilt; im Formular ein eigener Teil „(allgemein)“. Die Miete kommt
  brutto; was davon Umsatzsteuer ist, sagt der Mietvertrag bzw. der Satz der Kategorie. Was eine Behörde nimmt (Grunderwerbsteuer,
  Grundbuch), enthält nie Vorsteuer, auch in einer Kategorie mit 19 %. (umgesetzt in 3.18.453)
- **Auf einen Schlag für andere Monate gezahlt** (Nutzer, 2026-12-28: „dass das Zahldatum nicht immer stimmen muss“, „in ganz vielen
  Beispielen“, steuerlich sauber): Die Steuer folgt der Zahlung (§ 11 EStG, Ausnahme 10-Tage-Regel) – privat und in der GbR bewusst
  nicht dem Monat, für den gezahlt wird. Mietkonto und Nebenkostenabrechnung folgen dem Monat: die Nachzahlung füllt die offenen
  Monate; Kosten eines anderen Jahres lässt man dort weg und trägt sie im richtigen ein. Beides jetzt mit Zufallsfällen geprüft.
  (umgesetzt in 3.18.452)
- **Auto-Buchungen: wann angelegt, danach sortieren; in MoneyMoney Gelöschtes nicht wieder vorschlagen** (Nutzer, 2026-12-28): Unter „Von
  Kontor angelegt“ steht Tag und Uhrzeit, zu der Kontor die Buchung eingetragen hat, sortierbar. In Kontor löschen geht weiter nicht
  (MoneyMoneys Schnittstelle kennt es nicht, 2026-12-17); stattdessen gilt eine Buchung, die in MoneyMoney gelöscht ist, wie mit ✕
  abgelehnt: Sie steht unter „Nicht gebucht“ („in MoneyMoney gelöscht“), „Wieder vorschlagen“ holt sie zurück, einzeln oder alle
  zusammen. Grund: Wer löscht, will sie nicht. Das ersetzt „in MoneyMoney löschen → Kontor schlägt sie wieder vor → ✕“ vom 2026-12-17;
  „der Wert der Beteiligung muss immer stimmen“ bleibt: die nächste Wertanpassung holt eine gelöschte nach. Zinsen rechnet Kontor mit der
  Restschuld, wie sie in MoneyMoney steht – ohne eine gelöschte Tilgung, wie nach ✕; kommt sie zurück, nennt ein Hinweis die Zinsen, die
  nicht mehr passen. Wer Kontors Buchung löscht und selbst einträgt, hat sie: sie zählt wie vorher, auch im Kontenspiegel. Was in einer
  älteren Datensicherung MoneyMoneys fehlt, gilt nicht als gelöscht. Vor dieser Version angelegte: Zeit aus dem Aktionsprotokoll, wo eindeutig, sonst
  „–“, nie geschätzt. (umgesetzt in 3.18.457)

- **Neue Kategorien werden gemeldet wie neue Konten** (Nutzer, 2026-12-28: „sobald etwas Neues kommt … dann sollte das auch entsprechend mir
  angezeigt werden“): Kommt in MoneyMoney eine Kategorie dazu, ist der Schritt Cashflow-Positionen der Einrichtung wieder offen; sie steht
  unter Offen und hervorgehoben in der Tabelle, bis der Nutzer dort speichert. Grund: Der Vorschlag kann falsch sein, und ohne Hinweis sieht
  er ihn nie. Umbenennen und Verschieben melden nichts – es zählt die Kennung aus MoneyMoney, nie Name oder Ort; auch eine neue
  Gruppe nicht (sie hat keine eigenen Umsätze). (umgesetzt in 3.18.456)
- **Wo eine Kategorie liegt, steht überall dabei** (Nutzer, 2026-12-28: „beachte bitte, dass jetzt viele Kategorien gleich heißen …
  es sollte immer auch erklärt sein, wo diese Kategorie vorkommt … ohne dass das Programm jetzt unnötig aufgebläht wird, also
  vielleicht irgendwie klein anmerken … Aber es sollte immer sichtbar sein, über Gesamtkontor hinweg“): Ein Baum nach Ordnern hat
  unter jeder Immobilie dieselben Namen („Einnahmen“, „Ausgaben“, „Miete“). Darum steht eine Kategorie nirgends mehr nur mit
  ihrem Namen: klein davor (in Listen am iPhone darunter) die Eltern, die sie von den anderen unterscheiden – so wenige wie nötig,
  „…“ für ausgelassene Ebenen, der ganze Pfad im Tooltip. Welche Eltern das sind, ergibt sich allein aus dem Baum (ein Name, der
  oft vorkommt, sagt am wenigsten und fällt zuerst weg), nie aus einem Namen im Code. (umgesetzt in 3.18.466)
  Fachliche Folge (nicht vom Nutzer): Auch eine Buchungsregel meint genau eine Kategorie – sie merkt sich deren Kennung aus
  MoneyMoney, folgt ihr, wenn sie dort umbenannt oder verschoben wird, und bucht nie in eine von mehreren gleichen Namens: Steht in
  einer älteren Regel nur ein Name, den mehrere tragen, oder ist ihre Kategorie gelöscht, geht die Buchung ohne Kategorie und Kontor
  sagt es, statt zu raten. (umgesetzt in 3.18.470)
- **Eine Kategoriengruppe gibt den Ton an** (Nutzer, 2026-12-28: „dann sollte das sich auf alle Unterkategorien beziehen und dann sollte
  ich die auch nicht mehr ändern können“): Unter Cashflow-Positionen gilt eine für die Gruppe gewählte Position für alle Kategorien
  darin, auch über deren eigene Wahl; sie sind dann gesperrt. Die Vorauswahl einer Gruppe heißt immer „Je Unterkategorie (automatisch)“.
  Grund: Eine Gruppe hat in MoneyMoney keine eigenen Umsätze, nur die Summe ihrer Unterkategorien. Die eigene Wahl der Unterkategorien
  bleibt gespeichert und gilt wieder, sobald die Gruppe zurückgestellt ist; eine in die Gruppe verschobene Kategorie zählt wie sie.
  Fachliche Ausnahme (nicht vom Nutzer): Einnahme oder laufende Ausgabe für einen ganzen Investitions-Ast oder darüber sperrt dessen
  Kategorien nicht – ein Kaufpreis ist keine Miete. Das Zielkonto (Anlage) bleibt je Unterkategorie wählbar. (umgesetzt in 3.18.458)
- **Projekt zu einem Abschluss bringen** (Nutzer, 2026-12-26): letzte Fehler beheben und alles umsetzen, was noch sinnvoll ist. Umgesetzt
  in 3.18.400 bis 3.18.423: der Fahrplan ist abgearbeitet, bis auf das, was unter „Offen“ eine Entscheidung oder einen Vordruck braucht und
  was nur am echten Gerät prüfbar ist.
  Den Schlusspunkt setzt der große Sprung 3.19.0 mit der Gesamtprüfung (Skill `major`): vom Nutzer am 2026-12-26 freigegeben, über Nacht und
  ohne Rückfragen; Geschmacks- und Produktfragen nach diesem Fahrplan, was nur er entscheiden kann, steht unter „Offen“.
  „Alpha“ ist damit an Investitionen, Steuer (samt Buchhaltung) und der Eigenkapitalquote weg. (umgesetzt in 3.19.0)

- **Laufenden Nachtlauf nicht abbrechen** (Nutzer, 2026-12-28): Vor dem großen Sprung einen laufenden Nachtlauf zu Ende laufen lassen, auch
  wenn er einen älteren Stand prüft, und erst alle Fehler beheben, bevor ein neuer startet – auch über mehrere Runden, und während der Nutzer
  in anderen Chats an Kontor weiterarbeitet. Grund: Was er findet, gilt meist auch für den neuen Stand. (umgesetzt in 3.18.454)
- **Wartezeit auf den Nachtlauf nutzen** (Nutzer, 2027-01-01: „während du wartest, an Features bauen und danach einfach die Fehler aus dem
  letzten Nachtlauf beheben“): Solange ein Nachtlauf prüft, in einem eigenen Arbeitsordner weiterbauen und verbessern; ist er durch, kommen
  seine Korrekturen und das Gebaute in möglichst wenigen Versionen auf `main`, dann der nächste. Den laufenden nie abbrechen. Für den großen
  Sprung zählt unverändert nur ein grüner Nachtlauf auf dem neuesten `main` – die letzte Runde davor ohne Neues. (umgesetzt in 3.19.1)
- **Das Vorjahr bleibt in Arbeit, bis seine Steuererklärung fällig ist** (selbst entschieden auf seinen Wunsch, Kontor in der Wartezeit zu
  verbessern, 2027-01-01; zurückzunehmen auf Wunsch): Am 1. Januar verschwanden die fehlenden Belege des alten Jahres aus „Offen“, der
  Assistent nannte seine offenen Umsätze nicht mehr, und „Steuer“ öffnete ein leeres Jahr. Bis 31. Juli (§ 149 Abs. 2 AO) zählen beide
  Jahre, je eine Zeile, die genau diese Umsätze öffnet; „Steuer“ öffnet das Vorjahr, der Reiter Umsatzsteuer nur im Januar (mit
  Dauerfristverlängerung bis Februar). Unverändert: der Zeitraum unter Kategorisieren geht am 1. Januar ins neue Jahr (oben, „Zeitraum
  statt ‚Ignorieren vor‘ und Jahr“). (umgesetzt in 3.19.1)

- **Erstattung zählt, wenn das Geld fließt – gesagt statt still verschoben** (Auftrag des Nutzers, 2027-01-01: „baue die nächsten Features ein,
  die du für sinnvoll erachtest“; Zuschnitt selbst entschieden nach der Empfehlung unter „Offen“, zurückzunehmen auf Wunsch): Nach § 17
  Abs. 1 Satz 8 UStG (BFH V R 56/06) mindert eine Erstattung Vorsteuer bzw. Umsatz in dem Monat, in dem das Geld fließt. Ohne
  Rechnungsdatum und bei E-Rechnungen war das schon so; ein von Hand eingetragenes Datum (Gutschrift auf Papier) oder der Monat im Zweck
  („Erstattung Miete Januar“) gilt weiter – sonst stünden schon abgegebene Zeiträume plötzlich auf „geändert“ –, aber beide Zeiträume
  nennen die Zahlung, und „Im … zählen“ macht sie mit einem Klick zur Berichtigung. Rücklastschriften nicht: Da kam das Geld nie an.
  (umgesetzt in 3.19.2)
- **Wert einer Immobilie nach der Miete** (Idee des Nutzers, 2026-12-28: „vielleicht kriegen wir das sogar in Kontor umgesetzt, dass da
  automatische Wertberechnungen stattfinden“; gebaut auf seinen Auftrag vom 2027-01-01, „baue die nächsten Features ein, die du für
  sinnvoll erachtest“ – die Einzelheiten wählte der Chat, sie sind änderbar) (umgesetzt in 3.19.3): Einmal im Jahr
  Nettomieten des letzten Kalenderjahres laut Mietverträgen × ein Vielfaches, das er je Immobilie einträgt (leer: aus; Kontor rät
  keins), gegen den Stand ihres Objektkontos am 31.12.; der Unterschied ist ein Vorschlag, gebucht nur über die Buchung von Hand nach
  seinem Klick – kein neuer Weg nach MoneyMoney. Nettokaltmiete allein, wie beim Kaufpreisfaktor üblich; vereinbart, nicht gezahlt (ein
  Rückstand ändert den Wert nicht). Die zwölf Monate statt „Dezember × 12“: vorsichtiger, und ein Auszug im Dezember macht das Haus
  nicht wertlos. Ein Monat ganz ohne Mietvertrag: unbekannt. Kein Schalter unter den Hinweisen: das leere Vielfache ist der Schalter.
  Vom Nutzer bestätigt (2027-01-01: „Nur Wertvorschlag“).
- **„Rechnung“, „Jahrestabelle“ und „Ergebnis“ einer Immobilie bleiben getrennte Reiter** (Nutzer, 2027-01-01): Vorgelegt waren zwei Ideen,
  der Wertvorschlag (oben) und eine gemeinsame Tabelle „Rechnung“ mit „Ergebnis“ als Block darunter; seine Antwort: „Nur Wertvorschlag“.
  Die Zusammenlegung ist damit abgelehnt, einen Grund nannte er nicht – nicht von selbst wieder vorschlagen, nur wenn er darauf zurückkommt.
- **Immobilie, seltene Buchungswege: fragen statt umrechnen** (Empfehlung aus „Offen“, gebaut auf den Auftrag des Nutzers vom 2027-01-01)
  (umgesetzt in 3.19.6): Trägt bei einem Konto für Anzahlungen nur dessen eigene Buchung die Kategorie des Kaufs, oder beim
  Verkauf direkt an einen Gesellschafter nur die Buchung im Objektkonto, fehlte der Betrag still auf der Seite oder zählte im
  Anlagenverzeichnis doppelt. Jetzt sagt die Seite, was in das Konto der Immobilie kam oder es verließ, ohne zu zählen; das Verzeichnis
  fragt bei gleichem Betrag binnen eines Monats „doppelt?“ (Einmal zählen / Beide zählen). Bewusst nicht von selbst umgerechnet: Zwei
  Anläufe, beide Seiten nach Betrag und Tag zu paaren, machten nach je einer unabhängigen Prüfung über zehn heute richtige Fälle still
  falsch (Erstattung oder Verkauf auf das Zwischenkonto; Vorsteuer und gespeicherte Wahl hängen an der Buchung; ein Anzahlungskonto für
  zwei Immobilien; ein Darlehen nur zum Teil für die Immobilie; Ausschüttungen; zwei gleiche Raten). Immer richtig ist der Weg der Hilfe
  („Anzahlung über ein eigenes Konto“).
- **Cashflow, Planung: Jahresspalten in jeder Zeile abgesetzt** (Nutzer, 2027-01-01 – „nur die ausgeklappten Zeilen werden farblich
  hinterlegt … und nicht die Überschriftszeilen … gestalte das nochmal sauber neu“): Die Hauptzeilen hatten einen eigenen Grund und
  überdeckten damit den der Jahresspalte; eine Jahressumme sah dort aus wie ein Monat. Jetzt zwei Abstufungen, die sich addieren: der Rang der
  Zeile (Teile, Hauptzeilen, Ergebnisse – in Monaten wie Jahren, hell wie dunkel in dieselbe Richtung) und darüber die Spalte. Selbst
  entschieden: Die Jahresspalte ist nicht mehr fetter als die Monate (aufgeklappte Teile standen fetter da als ihre Summe);
  Kategorien und Free Cashflow sind in jeder Spalte grau, auch im laufenden Monat und im Plan. So kräftig, wie grüne und rote Beträge
  lesbar bleiben. (umgesetzt in 3.19.7)
- **Eine Kategorie aus MoneyMoney steht im Cashflow überall klein und grau** (Nutzer, 2027-01-01: „es sollte gleich sein, wenn es was
  Ähnliches darstellen soll und nur unterschiedlich …, wenn es auch wirklich unterschiedliche Dinge darstellen soll“): auch unter
  Investitionen, wo die Kategorie selbst die Zeile ist (Sparen, Kaufkosten, „→ kein Konto in MoneyMoney“) – bisher so groß wie ein Konto.
  Normal groß bleiben Positionen, Konten, Darlehen, Beteiligungen und andere Bereiche: Das sind andere Dinge. Die Überschrift einer Art
  bleibt es auch, wenn eine einzige, gleichnamige Kategorie sie füllt. Planung ebenso (dieselbe Tabelle). (umgesetzt in 3.19.10)
- **Was mit MoneyMoney zu tun hat, antwortet sofort** (Nutzer, 2027-01-02: „In MoneyMoney eintragen … sehr lange keine Reaktion. Sollte
  sofort bestätigt oder verneint werden … der Umsatz sofort auch in Kontor entstehen, sobald er in MoneyMoney gebucht wurde … in
  Auswertungen angezeigt oder vorgeschlagen werden wie alle anderen … insbesondere sofortiges Feedback“): Jeder Knopf, der MoneyMoney
  braucht, zeigt mit dem Klick, dass er arbeitet; was daraus wurde, sagt Kontor in dem Moment, in dem es feststeht (eingetragen, läuft
  nicht, gesperrt, dort steht inzwischen etwas anderes …) – im Seitenfenster unter dem Feld, sonst als Meldung. Das Seitenfenster
  trägt deshalb wie alles andere im Hintergrund ein. Die Umsatzliste wartet nicht mehr auf den Bericht: Was gelesen, zugeordnet oder
  gebucht ist, steht sofort unter Umsätze, in der Suche und unter Kategorisieren; die Auswertungen folgen Sekunden später. Was die
  Buchungsregeln buchen, liest Kontor gleich danach aus MoneyMoney zurück (bisher stand bis zum nächsten Abgleich ein Platzhalter da,
  der sich nicht kategorisieren ließ). Selbst entschieden: Das Eintragen geht vor, ein Bericht wartet höchstens drei Sekunden darauf;
  ist Kontor am Mac offen, sieht es alle 10 statt 30 Sekunden in die Kontenliste; haben sich dort nur Offline-Konten geändert, liest es
  sofort – nicht beim vollautomatischen Buchen: Keine Regel soll auf eine Buchung antworten, die noch getippt wird. Mehrere Kategorien
  gehen weiter einzeln nach MoneyMoney (etwa eine je Sekunde): gebündelt ließe sich nicht jede direkt vor dem Schreiben prüfen. (umgesetzt in 3.19.13)

## Offen (Entscheidung steht aus – mit Empfehlung vorlegen, wenn der Punkt dran ist)
- Umsatzsteuer, was die Voranmeldung noch nicht kann (die Sondervorauszahlung und § 13b beim Grundstückskauf stehen – oben,
  „Umsatzsteuer-Voranmeldung vervollständigt“; die Aufteilung nach § 15 Abs. 4 UStG bewusst nicht, siehe „Steuer fertigstellen“; die
  Vorsteuer aus § 13b gilt als voll abziehbar): die Berichtigung der Vorsteuer nach § 15a (Wechsel der Nutzung in den zehn Jahren nach
  dem Kauf), Reverse-Charge sonst und Geschäfte in der EU. Empfehlung: erst, wenn ein Fall da ist.
- Unabhängig von MoneyMoney: woher dann die Bankdaten kommen.
- Zukunft: eine gemeinsame KI für Nutzer und Geschäftspartner (später Mitarbeiter) auf einem eigenen Rechner mit starker
  Grafikkarte, Zugang je Konto über einen sicheren Kanal, gemeinsames Gedächtnis; widerspricht heute „alles auf diesem Mac“ –
  erst nach ausdrücklicher Entscheidung. (Ein Gedächtnis über Finanzen hinaus, nur auf diesem Mac: entschieden, siehe Gedächtnis.)
- Apples Python ganz ablösen (siehe Entschieden „Aktuelles Python“; heute startet es nur noch den Starter): die Installation und
  jedes Update laden das eigene Python, die Reserve ist der vorige eigene Build (zwei nebeneinander), launchd startet direkt das
  eigene. Zu entscheiden: ob und wann – ein beschädigtes eigenes Python braucht dann das Netz zum Reparieren. Empfehlung: frühestens
  mit der nächsten Python-Version, die Kontor anbietet.
- Modelldienst auf einem zweiten eigenen Rechner (KI-Plattform: „später nur eine andere Auswahl“) – vorbereitet, nicht gebaut:
  Kontor spricht das Modell an genau einer Stelle an (`LocalAI._connect`, OpenAIs Formate; heute fest der Kindprozess auf diesem
  Mac über seine Socket-Datei). Einschalten wäre ein neuer Weg nach außen und braucht vorher, alles zusammen: nur im eigenen
  Tailnet (keine andere Adresse wählbar, nie Heimnetz oder Internet); beide Seiten weisen sich aus (je Rechner ein eigener
  Schlüssel, einmal am Mac gekoppelt – ohne ihn keine Antwort); der andere Rechner ohne Internet und dort abgeschirmt wie hier;
  dort keine Protokolle über Eingaben und Antworten, nichts davon auf der Festplatte; Programm und Modelle dort nur über Kontor
  (per SHA-256 geprüft, nie von selbst aktualisiert). Empfehlung: erst angehen, wenn ein Kauf ansteht; bis dahin nur dieser Mac.

## Am echten Gerät prüfen
Gebaut und auf GitHub getestet, aber nur mit echter Hardware, echten Modellen oder echtem Konto abschließend prüfbar:
- Secure Enclave: Touch ID nach Neustart, „Passwort vergessen“, Datenordner von einem anderen Mac (Daten erst nach Anmeldung, 3.16.83).
- Zugang vom iPhone (Passkey je iPhone, Face ID für jede Änderung, Tailscale-Prüfung): Passkey sichern, Anmelden (fragt Face ID
  beim Öffnen und bei der Rückkehr von selbst, ohne Tipp in Kontor – Safari ab iOS 17.4), Bestätigen
  (verlangt Safari vorher einen eigenen Tipp, fragt Kontor „Mit Face ID bestätigen?“) – und mit echter Tailscale-App, was
  `lock status`/`serve status` (App Store und Standalone) liefern; getestet bisher mit Software-Passkey und Chromium.
- Eigenes Python nach der Umstellung: fragt macOS erneut nach der Steuerung von MoneyMoney oder nach Ordnern (erwartet: nein, der
  Starter bleibt Apples Python); fragt die Firewall bei eingeschaltetem iPhone-Zugang einmal nach dem neuen Programm (erwartet: ja,
  einmal je Python-Version).
- Mac-App: Diagnosedatei, Export des Gedächtnisses, Excel und Einstellungspaket landen unter „Downloads“, ein Hinweis nennt dort
  die Datei (seit alle Downloads über die Seite geholt werden: ein Link auf die Adresse tat dort nichts); „Importieren …“ öffnet das Dateifenster.
- PDF-Tabellen mit echten Auswertungen (BWA, SuSa, Wertenachweis).
- Kategorie einer Buchungsregel: nimmt MoneyMoney beim Buchen die Kennung einer Kategorie an? Kontor schickt sie nur, wo weder Name noch
  Pfad eindeutig sind (etwa „Zinsen“ ganz oben neben „Zinsen“ in einem Ordner).
- Data-Warehouse: Schlüssel, Rollen und alle drei Abfragen mit echtem BigQuery (getestet mit einem Stand-in nach Googles Beschreibung der Schnittstelle; die
  Abfragen nur auf ihre Schreibweise geprüft), Kosten je Abruf, Abschirmung des Lesers dabei am Mac.
- „Sync“ mit seinen Daten: geht das komplette Lesen in Teilen durch (Protokoll: „reading in pieces“), wie lange dauert es, und
  bleibt MoneyMoney dabei bedienbar.
- Menü über der Seite am iPhone (Safari und App vom Home-Bildschirm): Wischen im Menü und daneben bewegt nur das Menü, die Seite
  bleibt stehen, ein Tipp daneben schließt nur – getestet mit Chromium (Wischen nachgestellt) und WebKit (ohne Wischen: Playwright kann
  es dort nicht). Als App vom Home-Bildschirm zudem: die Seitenleiste reicht bis unten, Sync und Sperren liegen über dem Home-Balken.
- Monatsfelder in Safari und der Mac-App (Verlauf „Monat ergänzen“, geplante Ereignisse): dort sind sie Textfelder – die Seite
  prüft JJJJ-MM und meldet sonst; ob die Meldung gut zu sehen ist und die Vorbelegung stimmt.
- MoneyMoney: wonach „from date“ beim Lesen der letzten Tage filtert (Buchungs- oder Wertstellungsdatum) – ein Umsatz mit Buchung
  vor und Wertstellung nach dem Schnitt darf beim schnellen Lesen nicht fehlen (`core.py`, Gesamtprüfung 3.18.0); was MoneyMoney
  bei einem Zeitlimit mit einer Kategorie macht, die es danach doch einträgt (Kontor merkt den Versuch und trägt ihn unter
  „Eingetragen“ nach).
- Zugang: ob der zweite Zugang (Tailscale-Adresse) nur Absender aus dem Tailnet erreicht; „Nur mit Face ID“ ohne Zertifikat;
  Sicherung vom iPhone (ohne Gedächtnis) laden.
- Belege: „Foto aufnehmen“ am iPhone öffnet die Kamera; ⌘V im Seitenfenster ohne Textfeld im Fokus legt in Safari und der Mac-App ein
  Bildschirmfoto aus der Zwischenablage ab (getestet mit Chromium und nachgestelltem Einfügen).
### KI-Assistent am echten Mac (je Punkt: was tun – woran man es erkennt)
- **Diktieren** (auch die Abschirmung des Lesers): einen Satz mit Zahl und Namen sprechen – der Text stimmt, ohne Nachfrage von macOS bei jedem Mal.
- **Modell in der Sandbox:** Einstellungen → KI-Assistent → Starten – Zustand „bereit“, die Auslastung zeigt Grafikchip. Danach die
  Liste der Dienste von macOS festlegen, die das Modell braucht (heute sind alle erlaubt, was es nicht darf, steht als Sperre im
  Profil): Probe aus dem Repo holen (`git show 7e7729a:tests/mac_sandbox_probe.py`), am Mac laufen lassen – sie nennt die
  gefragten Dienste; nur mit ihnen startet das Modell und rechnet gleich schnell. Auf GitHubs Mac (macOS 15) sind es elf
  (coreservicesd, diskarbitrationd, MTLCompilerService, analyticsd, bsd.dirhelper, logd, system.notification_center,
  opendirectoryd.libinfo und .membership, tccd.system, windowserver.active), jeder einzelne dort entbehrlich; der Grafikchip dort ist
  aber ein Ersatz, eine falsche Liste ließe das Modell nicht starten. Deshalb nicht ohne diesen Lauf.
- **Wartezeit im Chat:** dieselbe Unterhaltung fortsetzen, nachdem „Kurz erklären“ oder das Merken dazwischenkam – unter der
  Antwort steht, wie viel neu eingelesen wurde. Wenig: fertig. Fast alles: ein zweiter Platz in llama.cpp
  (`--parallel 2 --kv-unified`) lohnt sich, weil llama.cpps
  Zwischenspeicher (`--cache-ram`, Standard 8 GiB) das Verdrängen nicht auffängt. Erst danach Vorausraten (draft-mtp), nur für Modelle mit einer Datei dafür.
- **Gedächtnis:** zehn Antworten lang benutzen – gemerkt ist, was du dir merken würdest, „Aus deinen Notizen“ nennt die richtigen, das
  erste Wort kommt nicht spürbar später als ohne Gedächtnis. Sonst die Schwellen `memory.SEM_FLOOR`/`SEM_MIN` anpassen;
  Einbettungsmodell: startet mit `--embedding` in der Sandbox, Endzeichen `<|endoftext|>`, Dauer bei Tausenden Notizen.
- **Bilder und lange PDFs:** ein Foto eines Belegs und eine PDF mit 30 Seiten geben – die Zahlen stimmen, das Modell stürzt nicht ab
  (Kontor finge es ab und antwortete aus dem Text), die Dauer je Seite ist hinnehmbar.
- **Internet:** einmal je amtliche Quelle suchen lassen – jede antwortet; Claude (Stufe 4) mit echtem Schlüssel aus der
  verknüpften Console-Organisation: Antwort vollständig (höchstens 8.192 Token, 5 Websuchen, 5 Minuten), Kosten je Frage in der Console.
- **Große Modelle:** Qwen3.8 27B (genauere Datei, 22 GB) mit langem Kontext, bei 128 GB Flash Next – lädt, Tempo unter der Antwort,
  der Mac lagert keinen Arbeitsspeicher aus.

## 2. KI-Assistent: digitaler CFO
Ziel: Ein lernender, verlässlicher Mitarbeiter, der die Finanzen kennt, sich erinnert, von selbst auf Wichtiges hinweist und
Routine abnimmt – ohne je selbst etwas zu ändern. Was er heute kann: Hilfe („KI-Assistent“) und `CHANGELOG.md`.

Noch zu tun: nur, was unter „Am echten Gerät prüfen“ → „KI-Assistent am echten Mac“ steht. Neues auf Wunsch.

Bewusst nicht (mit Grund):
- Destatis-GENESIS (Konto, POST), IWF (neue Schnittstelle, Zugang unklar), Feeds von Branchenportalen, BFH und BaFin (Adressen nicht
  prüfbar) als Quellen; eine von Anthropic unterbrochene Antwort fortsetzen (wäre ein zweiter, nicht gezeigter Abruf – das Modell
  erfährt, dass sie unvollständig sein kann); Preise in Euro (nur Token).
- Modelle: GLM-5.3 Flash (antwortet nie ohne Nachdenken – das brauchen die kurzen Schritte hier), DeepSeek V4.1 Flash (nur mit eigener
  Laufzeit), MiMo-V2.6 Flash und DeepSeek V4 Flash (lesen lange Dokumente bei 160–170 GB nicht zuverlässiger als Qwen3.8 27B).

## Testwelt ausbauen (Nutzer, 2026-11-24)
Ziel: Alles, was der Nutzer heute von Hand prüft, prüfen Tests – damit Opus auf „hoch“ reicht und Fehler vor ihm auffallen.

Fertig, wenn
- Verständlichkeit (lässt sich nicht fest prüfen): bei jedem großen Versionssprung sieht sich ein Modell alle Seiten an (Skill `major`).
- Sonderfälle (Nutzer, 2026-11-28, siehe „Entschieden“): Was an Konten, Bereichen, Kategorien und Namen vorkommen kann, ist eine Art
  der Datenwelten (`tests/data_worlds.py`, `MORE`) und läuft durch Zahlen, Anfragen, Assistent und Seiten. Der Rundgang
  erkennt keinen inhaltlichen Unsinn: nach jeder neuen Art die heikelsten Seiten als Bild ansehen (so fielen die Bereichsleiste
  mit 26-mal „O…“ und die doppelten Achsenwerte auf) und, was auffällt, als Prüfung in den Rundgang schreiben.
- Reihenfolgen der Bearbeitung: in `tests/test_sequences.py` (nachts 20 feste Folgen zu 60 Schritten und neue, je Push
  3 kurze), auch Planung, Belege, Immobilien, Buchungen bestätigen/ablehnen und vom iPhone (nur bestätigt). Was neu etwas ändert,
  kommt dort als Schritt dazu.
- Einstellungen: in `tests/test_settings_values.py` – jeder Wert jeder Einstellung (jeder Schlüssel der Einstellungen, auch in
  Regeln, Bereichen, Immobilien und Listen; die Felder von Planung, Assistent, Cashflow-Positionen, Bereichen zum Zuordnen,
  Sprache, Abruf – gelesen aus dem Code des Dienstes), nachts alle auf drei Jobs verteilt, je Push eine Stichprobe von 30.
  Dazu jeder Wert jeder Anfrage der Seiten, die selbst etwas speichern (Kalkulation, Mietvertrag, Anlagenverzeichnis, Nebenkosten,
  Schreiben, Belege, Zugang, Sicherung; `Forms`, zwei Jobs). Eine neue solche Anfrage kommt dort mit einem gültigen Beispiel dazu.
- Bedienstandards: im Rundgang auf jeder Seite (`tests/test_tour.py`: Namen, Tastatur, sichtbarer Fokus, Esc/Enter in jeder
  Frage, weniger Bewegung), nachts mit Tab durch die Seiten. Neue Standards kommen dort dazu.
- Rechen-Zufallswelten (`tests/test_worlds.py`): auch Konten, die über und unter null laufen oder genau darauf stehen, und sehr
  viele Bereiche; jeder Kontostand, das Vermögen, das Geld und die Schulden je Monat nachgerechnet.

## 3. GbR-Entlastung: Immobilien, Steuer, Umsatzsteuer
Ziel: Eine vermögensverwaltende GbR lässt sich mit Kontor führen – Objekte, Steuer, Voranmeldung, Nebenkosten, Ausschüttungen –
und Kalkulation, Ist-Zahlen und Steuer passen zusammen.
Gebaut (`docs/ui/properties.md`, `docs/ui/tax.md`); was die Voranmeldung noch nicht kann, steht unter „Offen“.

Fertig, wenn
- erledigt: abgenommen mit der Gesamtprüfung 3.19.0, ohne „Alpha“; Neues auf Wunsch.

## 4. Gesellschaften: Bewertung und Buchhaltungsdaten
Ziel: Jede Gesellschaft mit sauberer Bilanz, Kennzahlen und einem nachvollziehbaren Firmenwert, der anteilig ins Privatvermögen
fließt; die Bilanz stimmt mit der des Steuerberaters überein.
Die Dateien gibt es (Steuer → Dateien, `accounting.py`): SuSa, BWA und Wertenachweis je Gesellschaft und Zeitraum als CSV, Excel oder
PDF, verschlüsselt, geprüft an sich selbst; was nicht sicher gelesen ist, zählt erst nach dem Klick. Daraus Bilanz und GuV
(`statement.py`): jedes Konto nach SKR03/SKR04 oder wie der Nutzer sagt an seinem Posten, jede Abweichung der Bilanzsumme mit Grund.
Kennzahlen (`figures.py`): Umsatz, Rohertrag, EBITDA, Ergebnis, Liquidität, Working Capital, Nettofinanzschulden, Eigenkapital – mit
Herleitung, Stand, Quelle und Vorjahr, nur für Zeiträume, die die Dateien belegen; das EBITDA der letzten zwölf Monate und die
Nettofinanzschulden für den Firmenwert liefert `Books.worth` (`valuation.py`).
Was auf keinem Bankkonto steht (`statement.beside`): in Bilanz und Übersicht der Gesellschaft je Posten Buchhaltung minus Konten in
MoneyMoney am selben Tag, mit Stand und Quelle – daneben, nicht im Nettovermögen.

Fertig, wenn
- das Data-Warehouse mit echtem BigQuery geprüft ist
  („Am echten Gerät prüfen“).

## Investitionen (Nutzer, 2026-12-13)
Ziel: Jede Anlage – Immobilie, Beteiligung – auf einer Seite mit derselben Rechnung: was hineinging, was zurückkam, was sie wert ist.
Gebaut (`investments.py`, `docs/ui/properties.md`; Jahre als Spalten statt aufklappbar – alles auf einen Blick), samt Kalkulation je Immobilie
und verknüpften Dateien. Neues auf Wunsch.

## Immobilienverwaltung (Nutzer, 2026-12-21)
Ziel: Jede Immobilie – privat, in einer GbR oder einer anderen Gesellschaft, eine oder mehrere – lässt sich in Kontor führen:
Mietverträge, Miete Soll/Ist, Index und Staffel, Rechnungen und Nebenkostenabrechnung als Dokument, Abschreibung genau,
Steuer (Anlage V, Feststellung je Gesellschafter, Umsatzsteuer-Voranmeldung) und eine saubere Rechnung je Immobilie (Ist wie
Plan, Rendite, Vermögensaufbau). Richtig und vollständig vor einfach; was Kontor nicht selbst zuordnen kann, steht als Hinweis da.
Gebaut (Entschieden: „Immobilienverwaltung in Kontor“, „Dokumente: Briefkopf, Vorlage, Ablage“).

Fertig, wenn
- die Zeilen der Anlage FE-V-Objekt 2026, die Kontor als „ungeprüft“ zeigt, am Vordruck geprüft sind, sobald er zu finden ist (am
  26.12.2026 nicht im Formularverzeichnis der Finanzverwaltung – dort steht 2025 – und nicht bei FragDenStaat; ELSTERs Anleitung
  2026 gliedert die Zeilen genau wie 2025).

## Pflege mit Termin
Was von selbst veraltet, obwohl niemand etwas ändert – ein Chat macht es, wenn der Termin da ist:
- Basiszinssatz (`arrears.BASE_RATES`): zum 1. Januar und 1. Juli nach der Bekanntgabe der Bundesbank, nie geraten; fehlt einer, wird
  der Nachtlauf rot.
- Steuer-Vordrucke jedes Jahr, sobald sie veröffentlicht sind: Voranmeldung (`vat.FORMS`), Anlage V und FE-V-Objekt – bis dahin zeigt
  Kontor „ungeprüft“. Dazu, was sich im Steuerrecht zum Jahreswechsel ändert (Freibeträge, Sätze, Grenzen).
- E-Rechnung mit Vorauszahlungen: als Summe im Feld dafür (BT-113), netto und Steuer im Hinweistext (BT-22) – nach Randnummer 3 des
  BMF-Schreibens vom 15.10.2026 nicht zu beanstanden, aber nur **bis zum 30.6.2030** (gelesen als Auszug der Suchmaschine aus dem PDF des
  BMF, nicht im Original – die Seite sperrt automatische Abrufe); danach muss die Absetzung strukturiert sein: vorher
  `einvoice.statement` umstellen. Die Pflicht zur E-Rechnung kommt ab 2027 bei mehr als 800.000 € Umsatz im Vorjahr, ab 2028 für jede
  Rechnung an Unternehmer (§ 27 Abs. 38 UStG).
- Kontors eigenes Python (`pyruntime.py`): Sicherheitsversionen etwa alle zwei Monate; llama.cpp und die Modelle (`llm_local`), wenn eine
  Version etwas bringt; Claude-Modelle für die Recherche und der Verbraucherpreisindex beim großen Sprung (Skill `major`).

## Laufend
- Sicherheit vor allem: nichts in MoneyMoney kaputt machen, keine Daten nach außen.
- Jede Rechenlogik mit Abstimmungstests (Summen müssen aufgehen) und, wo Zustände sich ändern, mit Zufallsläufen.
- Neue Lebensfälle (Einlage, Kauf, Darlehen, Auslage …) als Szenario in `tests/test_scenarios.py` ergänzen – je Tag, Monats- und Jahreswechsel –
  und als Ereignis in den Zufallswelten (`tests/test_worlds.py`), damit sie nachts in allen Kombinationen laufen.
- Oberfläche nach Apples Human Interface Guidelines, hell und dunkel, Mac und iPhone.
- Mac-App am besten geprüft (Wunsch des Nutzers, 2026-11-23: die Mac-App ist das Wichtigste, dann Safari am Mac und iPhone): ein
  Rundgang in der echten Mac-App auf GitHub (macOS-Job, eigener Prüf-Build, `tests/test_mac_webview.py`): jede Hauptseite ohne
  Skriptfehler, ein echter Rechtsklick; in der App selbst Menü, jedes Kürzel, Scrollen, Tippen und Zwischenablage. Weiter:
  Diktieren ohne Nachfrage (Playwright mit der Safari-Engine unter Linux bildet das nicht nach).

## Offen nach der Gesamtprüfung 3.19.0
Gefunden von den unabhängigen Prüfern vor 3.18.0 und 3.19.0, bewusst nicht mehr geändert – mit Empfehlung, wenn der Punkt dran ist:
- Prüfung vor dem Update: engt untergeschobene Änderungen ein, schließt sie nicht aus; nächster Schritt wäre der Dienst selbst in
  macOS' Sandbox ohne ausgehendes Netz.
- Filter der Internetsuche: Ziffern statt Buchstaben, rückwärts Geschriebenes und Umlaut-Schreibweisen erkennt er erst ab sechs
  Buchstaben (kürzere Namen gingen so durch) – jede Suche steht vorher auf einer Karte im Chat.
- Beschädigte Dateien: Sind Einstellungen, Stand und Anmeldedaten zugleich beschädigt, sperrt die Anmeldung („Schlüssel passt
  nicht“) – ein falscher Schlüssel sieht gleich aus. (Jede andere Datei wird beiseitegelegt, Kontor macht ohne sie weiter.)
- Depot mit Lücke zwischen zwei bekannten Ständen: die Änderung landet im Monat des nächsten Stands (gekennzeichnet ist nur die
  Zeit vor dem ersten); Jahrestabelle der Immobilie färbt nur nach Vorzeichen.
- Python 3.9: Die Entscheidung „keine Rücksicht mehr auf 3.9“ gilt für den Dienst; Installation und Kommandozeile laden aber
  weiter Teile im Python des Macs (`kontor.py install|uninstall|password`), und der macOS-Lauf auf GitHub prüft deshalb jeden
  Teil mit Apples Python. Empfehlung: so lassen, bis die Befehle an Kontors eigenes Python weiterreichen.
- Erkennungen nach Wortlaut (Summe eines Belegs, Zugangsdaten im Gedächtnis, Datum in der Internetsuche, „Merk dir das“): die
  Fälle aller drei Prüfrunden sind Tests; andere Schreibweisen können in beide Richtungen danebenliegen – gebaut zur sicheren
  Seite. Bekannt: die Belegsumme bleibt leer, wo zwischen Summenwort und Betrag ein anderes Wort steht; ein fremder Name mit Tag
  und Monat ohne Jahr geht bei der Internetsuche hinaus (der Filter kennt nur eigene Namen); „Merk dir das, ne?“ gilt als Nein;
  steht das geänderte Wort einer Notiz in einer Frage von dir, gilt es als gesagt.
- Kontostände aus einer Datei mit Komma als Trennzeichen: eine vollständige Zeile unter einer Kopfzeile, die jede Spalte benennt,
  gilt als richtig (`Datum,Giro,Depot` mit `2025-01-31,1,234` liest 1 und 234); eine Liste mit Kontenspalte und zwei
  unbenannten Zahlenspalten (Soll, Haben) liest nichts (die Meldung sagt, was fehlt).
- Prüfung vor dem Update, Grenzen: ein Attribut, das ein Teil setzt und ein anderer beschreibt; ein Pfad, den ein Objekt unter
  einem unbekannten Namen hält; Löschen und Anlegen von Ordnern; die 14 Namen, die `pyboot`/`pyruntime` nach außen geben;
  `sys.argv[1:]`, an Ort und Stelle geändert (bewirkt nur Kontor-Befehle).
- Guard (Entwicklung): liest nicht, was nur ein Skript oder die Shell weiß – eine ausgeführte Datei (am Mac auch
  `osascript x.scpt`), eine Pipe an eine Shell, `$G push`, ein Alias; für den Push nach main hält Gits Hook. Die
  Privatsphäre-Prüfung findet keine IBAN, die direkt an einem Wort klebt, kein `/home/<name>`, keine Namen, Anschriften, Telefonnummern.
- Die Änderungsliste unter Updates ist nur deutsch (im Englischen so gekennzeichnet).
- Am iPhone verlangt die Offline-Ansicht nach jeder Sperre wieder das Passwort.
- Offene Posten mit laufendem Saldo, Spalte „Gezahlt“ und Seitenwechsel mitten im Kunden: eine Gutschrift am Seitenanfang kann mit dem
  Saldo statt mit ihrem Betrag gelesen werden (3 von 2.000 Zufallslisten).

So umgesetzt nach den geschriebenen Regeln (strengere Lesart) – sag, wenn du es anders willst:
- Eine Sicherung vom hinzugefügten iPhone enthält das Gedächtnis des Assistenten nicht (Regel: Gedächtnis mitnehmen nur am Mac).
- „Nur mit Face ID“ gilt auch, wenn der Zugang ohne Zertifikat läuft (lädt das Zertifikat nicht, lauscht Kontor dort nicht), und
  bleibt an, wenn kein iPhone mehr hinzugefügt ist – auch wenn du den Schalter nie angefasst hast (beim Entfernen des letzten
  iPhones wird „an“ gespeichert): das Passwort meldet unterwegs dann niemanden an. Am Mac lässt er sich immer ausschalten.
- Internetsuche: ein Datum mit Jahr geht in keiner Schreibweise hinaus, ein Tag ohne Jahr nicht als Tag einer Person („geboren am
  3.4.“, „born on April 3“) – dafür sind auch „DAX 30 März 2020“ oder „Abgabefrist 31. Juli Steuererklärung 2025“ gesperrt;
  „Juli 2026“, Quartale, Jahre und „Abgabefrist 31.7.“ gehen.
- Gedächtnis: Zugangsdaten auch in Worten, abgekürzt oder buchstabiert abgelehnt (im Zweifel abgelehnt – auch „Kartennummer endet
  auf 4821“ und eine bloße Zeichenfolge ab 32 Hex-Zeichen); Vergessenes kommt mit einer älteren Sicherung nicht zurück.
- KI-Assistent: Folgt auf „Merk dir das“ mehr als ein Dank, fragt Kontor („Merken?“); eine eigene oder angeheftete Notiz wird
  erst nach Klick ersetzt, wenn das Neue nicht in deinen Worten steht oder ein „nicht“, „kein“, „ohne“ wegfällt.
- Belege: als Betrag gilt nur, was das Summenwort nennt – sonst bleibt er offen (lieber kein Betrag als ein falscher).
- Kategorisieren: den Hinweis auf verworfene Zuordnungen setzt nur der Mac oder ein iPhone, das ändern darf, auf „gesehen“.
- Planung: Wo nicht eindeutig ist, ob eine Kategorie-Zeile die Rate eines Kalkulationsdarlehens enthält, plant Kontor die Rate
  aus der Kalkulation und sagt es (Grundsatz: richtig oder sichtbarer Hinweis, nie still falsch) – lieber einmal zu viel als eine
  verlorene Rate.
- Gedächtnis: ein Code für Tür, Tor, Garage, Depot oder App wird nie gemerkt, auch neben „Rechnung“ oder einer Aktie; „Mein
  Depot Code A0F5UF, 120 Stück“ wird daher abgelehnt.
- Planung: fester Betrag und Jahresbetrag zählen bei Ausgaben immer als Abfluss (wie das Budget).
- Kontostände-Import: eine CSV, in der ein Komma zum Betrag gehören könnte, wird abgelehnt statt geraten.
