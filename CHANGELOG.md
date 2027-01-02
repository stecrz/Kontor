# Änderungen

## 3.19.13 (2027-01-02 03:49)
- Umsätze: „In MoneyMoney eintragen“ antwortet sofort und sagt darunter, was daraus wurde – eingetragen oder warum nicht
- Umsätze: Neues aus MoneyMoney und neue Kategorien stehen sofort in Liste, Suche und Kategorisieren, nicht erst mit dem neuen Bericht
- Auto-Buchungen: Gebuchtes steht gleich nach dem Freigeben in der Liste und lässt sich zuordnen
- Abgleich: bei geöffnetem Kontor am Mac alle 10 Sekunden ein Blick in MoneyMoney; was du dort von Hand buchst, kommt sofort
- Kategorisieren: Eintragen, Rückgängig und Konflikte melden das Ergebnis, sobald es feststeht
- Oberfläche: jeder Knopf mit MoneyMoney zeigt beim Klick, dass er arbeitet

## 3.19.12 (2027-01-01 19:49)
- Buchungsregeln: umbenannte Konten stehen überall sofort mit dem aktuellen Namen
- Briefkopf: ein umbenanntes Konto bleibt gewählt, statt als fehlend zu gelten
- KI-Assistent: nennt Konten in Regeln beim aktuellen Namen

## 3.19.11 (2027-01-01 19:15)
- Immobilien: Mietkonten werden für Auswertung und Seiten nur noch einmal berechnet

## 3.19.10 (2027-01-01 18:20)
- Cashflow und Planung: Kategorien aus MoneyMoney stehen überall klein und grau, auch unter „Investitionen“ – dort sahen sie aus wie ein Konto
- Cashflow: Lange Kategorienamen unter „Investitionen“ werden in der Mitte gekürzt statt am Ende – der Name der Kategorie bleibt lesbar

## 3.19.9 (2027-01-01 18:02)
- Cashflow und Planung: In den Farbschemata sind grüne und rote Beträge in den Jahresspalten wieder gut lesbar – der Grund dahinter war dort zu kräftig

## 3.19.8 (2027-01-01 17:47)
- Auswertung: bei sehr vielen Umsätzen schneller neu berechnet – nach einer Zuordnung um gut ein Viertel, nach einer Einstellung um gut ein Drittel

## 3.19.7 (2027-01-01 17:22)
- Cashflow, Planung: Jahresspalten in jeder Zeile farblich abgesetzt, auch bei Überschuss, Investitionen, Finanzierung
- Cashflow, Planung: Haupt- und Unterzeilen in Monaten und Jahren gleich abgestuft
- Cashflow, Bilanz, Planung: am Monatsanfang steht „Jan 27“ statt „31.12.26“ über dem neuen Monat
- Cashflow, Planung: keine Jahressumme, solange das Jahr nur einen Monat hat

## 3.19.6 (2027-01-01 17:11)
- Immobilien: Steht derselbe Betrag kurz nacheinander zweimal im Kaufpreis – etwa eine Anzahlung, die nur umgebucht wurde –, fragt Kontor unter „Abschreibung“ nach (doppelt?); ein Klick zählt ihn einmal oder beide Male
- Immobilien: Was in das Konto der Immobilie kam, ohne als gezahlt zu zählen, steht jetzt unter „Ergebnis“

## 3.19.5 (2027-01-01 16:47)
- Entwicklung: Fahrplan – der Wertvorschlag nach der Miete ist bestätigt, die gemeinsame Tabelle je Immobilie abgelehnt

## 3.19.4 (2027-01-01 16:31)
- Schnellsuche: Hat ein Abgleich einen geplanten Umsatz inzwischen gebucht, öffnet ihn der Klick trotzdem – bisher passierte nichts; gibt es ihn nicht mehr, sagt Kontor es

## 3.19.3 (2027-01-01 16:07)
- Immobilien: Einmal im Jahr schlägt Kontor den Wert nach der Miete vor – Jahresnettomiete × dein Vielfaches (in den Einstellungen der Immobilie) – und öffnet die Wertanpassung fertig ausgefüllt; eingetragen wird sie erst nach deiner Bestätigung
- KI-Assistent: findet einen Abschnitt der Hilfe, nach dessen Überschrift du fragst, immer zuerst

## 3.19.2 (2027-01-01 15:03)
- Umsatzsteuer: Zählt eine Erstattung in einem anderen Monat, als das Geld floss, sagt es die Voranmeldung – ein Klick auf „Im … zählen“ stellt es richtig (§ 17 UStG)
- KI-Assistent: nennt solche Erstattungen, wenn du nach der Voranmeldung fragst
- Entwicklung: Tempo-Messung bricht beim ersten Abgleich nicht mehr ab

## 3.19.1 (2027-01-01 09:27)
- Übersicht: Fehlende Belege des Vorjahres bleiben bis 31. Juli unter „Offen“, in einer eigenen Zeile – am 1. Januar waren sie verschwunden
- Steuer: öffnet bis 31. Juli mit dem Vorjahr, die Umsatzsteuer nur im Januar (mit Dauerfristverlängerung bis Februar)
- KI-Assistent: nennt bis dahin auch die offenen Umsätze des Vorjahres
- Investitionen: Zahlt ein Gesellschafter direkt für eine Immobilie, gilt sein Kapitalkonto nicht mehr als deren Darlehen – die Restschuld war dann viel zu hoch
- Hilfe: wie du eine Anzahlung über ein eigenes Konto buchst, damit sie genau einmal zählt

## 3.19.0 (2027-01-01 08:48)
- Investitionen, Steuer und Buchhaltung: Nach der Gesamtprüfung trägt keine Seite mehr „Alpha“
- Hilfe: auf Englisch wieder vollständig, neue Bilder in Hilfe und README
- Updates: Der Überblick nennt die großen Themen seit 3.18

## 3.18.486 (2027-01-01 03:01)
- Einstellungen: Ein markiertes Zahlenfeld bleibt markiert, auch wenn Kontor die Seite im Hintergrund neu zeichnet – sonst wurde aus einer neuen 34 eine 3434
- Umsätze & Belege: Die Zeile der geöffneten Buchung bleibt zu sehen, wenn die Liste erst danach kürzer wird
- Entwicklung: Hängt im Nachtlauf eine Seite, wird sie nach 20 Minuten beendet und gemeldet – Testfall, Seite, ob der Browser rechnete oder wartete
- Entwicklung: Test zu offenen Umsätzen hing am Jahr 2026, die Prüfung der Hilfe-Tabellen am iPhone maß gelegentlich in der falschen Schrift

## 3.18.485 (2026-12-31 18:34)
- Entwicklung: Klickpfade beurteilen Chat, wieder geöffnete Seiten und den Kategorienfilter genauer – sechs Fälle, in denen der Test irrte und Kontor richtig war

## 3.18.484 (2026-12-31 14:13)
- Umsätze & Belege: Tippt man in Chrome am iPhone neben ein offenes Ausklappmenü (etwa die Suchoptionen), während der Cursor noch in seinem Feld steht, springt die Seite nicht mehr
- Entwicklung: Test der Anmeldung am iPhone sperrt erst, nachdem die Seite verlassen ist – vorher war sie gelegentlich schon wieder angemeldet

## 3.18.483 (2026-12-31 09:06)
- Offene Posten einlesen: Steht neben dem Saldo eine Mahngebühr oder ein Skontobetrag, der zufällig genau zum nächsten Saldo passt, gilt weiter der Saldo als offener Betrag – bisher konnte Kontor stattdessen die Gebühr nehmen

## 3.18.482 (2026-12-31 07:54)
- KI-Assistent am iPhone: Eine Antwort, die noch geschrieben wird, erscheint auf seiner eigenen Seite wieder von selbst, auch wenn die Anzeige sie zwischendurch verloren hatte

## 3.18.481 (2026-12-31 02:03)
- Suche auf der Seite (⌘F): Beim Springen zum nächsten Treffer steht die gelbe Markierung sofort an der richtigen Stelle und wandert mit, wenn die Seite noch nachlädt

## 3.18.480 (2026-12-30 18:31)
- Suche auf der Seite (⌘F): Jeder Treffer ist jetzt gelb markiert – auch was in Feldern und Auswahlfeldern steht, etwa die Position eines Kontos; bisher blieben manche ohne Markierung
- Investitionen: Was eine gekostet hat, zählt nur noch bei ihr – auch wenn bei einer anderen in denselben Tagen derselbe Betrag als Wert gebucht ist; bisher konnte es bei der falschen stehen
- Entwicklung: Klickpfade – die Länge von Umsätze & Belege statt der gerade gezeichneten Zeilen, „gebucht“ mit der angeklickten Regel verglichen

## 3.18.479 (2026-12-30 12:48)
- Entwicklung: Tests – ein Abgleich neben einer offenen Seite wartet auf den, den die Seite selbst gerade macht, statt abgewiesen zu werden (gelegentlich rot)

## 3.18.478 (2026-12-30 11:22)
- Buchhaltungsdateien: Ein Konto, dem Excel die führende Null genommen hat, zählt auch dann, wenn ein anderes Konto zufällig denselben Betrag zeigt; bisher konnte es als Zwischensumme still wegfallen
- Kontenspiegel: Bei gleich hohen Einlagen wartet Kontor mit dem Buchen, solange sich der Tag noch ändern kann, weil Geld unterwegs ist; bisher konnte eine Einlage im falschen Monat landen
- Schnellsuche: Bei Dutzenden Bereichen findet und markiert sie eine Einstellung sofort, statt die Seite sekundenlang anzuhalten
- Planung und Cashflow: Mit Umschalt+Tab erreicht, kommt der Knopf zum Auf- und Zuklappen unter dem Tabellenkopf hervor
- Entwicklung: Nachtlauf – die früher gefundenen Welten verteilen sich auf die drei Teile der Datenwelten-Seiten, statt in jedem ganz zu laufen (er brach nach fünf Stunden ab)

## 3.18.477 (2026-12-30 03:24)
- Beteiligungen: Eine Erstattung ohne Kategorie, die auf beiden Seiten am selben Tag mit demselben Text gebucht ist, gehört zusammen – eine gleich hohe Rechnung desselben Tages zählt weiter als Kosten
- Herunterladen und Exportieren: Direkt danach springt die Tabulatortaste nicht mehr kurz auf einen unsichtbaren Link
- Entwicklung: Nachtlauf – die Seiten der Datenwelten in drei gleichen Teilen statt zwei; Klickpfade klicken noch einmal, wenn auf einer ausgelasteten Maschine kein Klick ankam, und kennen Elemente, die schmaler als ein Bildpunkt sind; Vorschläge für Kategorien kennen einen erlaubten Fall mehr

## 3.18.476 (2026-12-29 18:53)
- Beteiligungen: Ob ein Konto zu einem Gesellschafter gehört, entscheidet allein die Zuordnung, nicht mehr sein Name
- Umsatzsteuer aus Mietverträgen: Miete, die erst mehr als einen Monat später fällig wird, zählt in ihrem Monat; eine Rücklastschrift hebt zuerst die Miete auf, deren Monat und Mieter ihr Text nennt
- Buchhaltungsdateien: Saldenlisten als PDF werden auch gelesen, wenn auf einer Seite eine Soll- oder Haben-Spalte leer ist; fehlt einer Zeile der Saldo, obwohl sie Bewegungen hat, fragt Kontor nach, statt null anzunehmen
- Buchungsregeln: Eine kleine Rundungsdifferenz bleibt nur ungebucht, wenn die letzte Anpassung denselben Wert nennt
- Rechtsklick-Menü: In Safari bleibt die Tastatur im Menü, statt in ein Feld dahinter zu springen
- Assistent: Wer beim Schreiben der Antwort kurz nach oben und wieder ganz nach unten scrollt, bleibt sofort wieder am Ende
- Entwicklung: Nachtlauf – die Seiten der Datenwelten in zwei Teilen, die Zufallstests der Kategorien prüfen in Portionen statt alles im Speicher zu sammeln; Kontenspiegel, Offene Posten und Vorsteuer kennen erlaubte Fälle, die bisher rot waren

## 3.18.475 (2026-12-29 08:42)
- Übersicht: Der letzte Monatsname unter „Monatlicher Cashflow“ und die Überschrift „Finanziert durch“ sind in schmalen Fenstern nicht mehr angeschnitten

## 3.18.474 (2026-12-29 08:27)
- Gesamtprüfung vor 3.19.0: Immobilien: Der Kaufpreis einer Immobilie wird nicht mehr mit dem gleich hohen Wert einer anderen verwechselt, der in denselben Tagen eingetragen ist
- Auslagen: Eine zurückgezahlte Auslage und eine Entnahme über denselben Betrag in denselben Tagen werden nicht mehr vertauscht – die Ausgabe zählt einmal
- Anlagenverzeichnis: Ergeben Zahlungen für Verschiedenes (Notar, Handwerker, Kaufpreisrate) zufällig den von Hand eingetragenen Preis, fragt Kontor nach, statt sie wegzulassen
- Kontenspiegel: Sind für eine Einlage zwei Monate möglich, fragt Kontor auch dann, wenn eine andere schon gebucht ist
- Mieter mit zwei Verträgen: Eine Zahlung in genau der Höhe der nächsten Miete zählt für diesen Vertrag, auch wenn beim anderen noch ein kleiner Rest offen ist
- Offene Posten: Summen mit Datum zählen auch in anderen Schreibweisen nicht mehr als Posten („Summe Debitoren per“), der Saldovortrag eines Kunden weiterhin schon
- Mac-App: In einem niedrigen Fenster verschiebt ein Klick auf „?“ oben in einem Dialog nicht mehr das Fenster
- Entwicklung: Die Klickpfade des Nachtlaufs warten nicht mehr endlos auf eine Anfrage, die es bei sortierter Liste nicht gibt

## 3.18.473 (2026-12-29 07:07)
- Gesamtprüfung vor 3.19.0: Anlagenverzeichnis: Geht Geld vom Konto einer Immobilie an einen Gesellschafter oder ein anderes Vermögenskonto (Verkaufserlös, Rückzahlung), zählt es nicht mehr als Kaufpreis oder Baukosten
- Gesamtprüfung vor 3.19.0: Zwei Mietverträge eines Zahlers: Reiter Mieter und Umsatzsteuer lesen dieselben Monate als bezahlt; ein kleiner Rest wird vor einem künftigen Monat bezahlt
- Gesamtprüfung vor 3.19.0: Buchungsregeln älterer Versionen und aus Paketen behalten ihre Kategorie auch dann, wenn sie vor dem ersten Abgleich nach dem Update in MoneyMoney umbenannt oder getauscht wurde
- Gesamtprüfung vor 3.19.0: Nach dem Umbenennen einer Kategorie zeigen Freigabeliste und Vorschau keine Zinsen mehr, die du schon selbst gebucht hast
- Gesamtprüfung vor 3.19.0: Beteiligungen: Trägt die Regel noch eine Kategorie aus einer älteren Version, lässt sie sich auf der Karte ändern oder entfernen; eine Kategorie, die zur Gruppe wurde, wird so benannt
- Gesamtprüfung vor 3.19.0: Offene Posten: eine Summenzeile mit Datum („Summe per 31.10.2026“) zählt nicht mehr als Posten
- Cashflow: Eine Position, die für eine ganze Gruppe gewählt ist, zählt auch auf dem Konto eines Vermögenswerts für jede Kategorie darin, wie einzeln gewählt
- Auto-Buchungen: Am iPhone stehen in der Zeile einer Gruppe wieder die Kategorien statt „[object Object]“

## 3.18.472 (2026-12-29 05:59)
- Buchhaltungsdateien: Fragt Kontor nach den Spalten einer Saldenliste und nennen Dateiname und Überschrift verschiedene Monate, zeigt es keinen Monat mehr, bis die Spalten geklärt sind

## 3.18.471 (2026-12-29 04:59)
- Gesamtprüfung vor 3.19.0: Abschreibung: Kaufpreis und Nebenkosten zählen auch dann ganz, wenn ein Darlehen sie direkt bezahlt hat, nur die Gegenbuchung die Kategorie trägt oder die Überweisung an die IBAN des Objektkontos ging – ob das Konto gewählt ist oder nicht; bisher fehlte dieser Teil
- Gesamtprüfung vor 3.19.0: Offene Posten: Kunden wie „Gesamtschule …“ oder „Total …“ gelten nicht mehr als Summenzeile; eine Seite, die sich zweifach lesen lässt, bestimmt nicht mehr, wie die anderen gelesen werden
- Gesamtprüfung vor 3.19.0: Offene Posten: Kontor fragt nur noch nach Zeilen, bei denen es einen Unterschied macht, und rechnet Gezahltes beim laufenden Saldo mit
- Immobilien: Verkauf unter derselben Kategorie wie der Kauf gilt wieder als Verkauf, auch wenn der Kaufpreis der Kalkulation weit daneben liegt
- Umsatzsteuer und Mieter: Zahlt ein Mieter mit zwei Verträgen im Voraus, gilt das Geld zuerst dem laufenden Monat beider Verträge, dann dem nächsten – auf beiden Seiten gleich

## 3.18.470 (2026-12-29 04:44)
- Buchungsregeln: Bei gleichen Kategorienamen nie die falsche – mehrdeutig wird gemeldet statt geraten
- Buchungsregeln: Kategorie folgt beim Umbenennen oder Verschieben in MoneyMoney; gelöscht nie eine gleichnamige
- KI-Assistent: Regel-Kategorie nur eindeutig – sonst Rückfrage mit den möglichen Pfaden
- Entwicklung: Regel speichert den ganzen Pfad mit Kennung – Erwartung in test_a_rule_keeps_what_its_form_does_not_show und check_rule daran angepasst

## 3.18.469 (2026-12-29 02:42)
- Gesamtprüfung vor 3.19.0: Löst ein Darlehen ein anderes ab, zählt das auf der Seite der Immobilie nicht als zweiter Kauf
- Gesamtprüfung vor 3.19.0: Offene Posten: Was von einer Rechnung noch offen ist, wird nicht mit einem laufenden Saldo verwechselt; könnte es beides sein und sagt auch die Summe der Liste nichts, fragt Kontor nach
- Gesamtprüfung vor 3.19.0: Zahlt eine Gesellschaft für eine Immobilie oder Beteiligung eines anderen Bereichs, ändert die gewählte Position für den Ordner Kauf, Verkauf und Tilgung nicht mehr
- Gesamtprüfung vor 3.19.0: Kaufpreis und Kaufnebenkosten, die ein Darlehen direkt bezahlt hat, stehen getrennt und auch dann auf der Seite der Immobilie, wenn die Buchung am Darlehen eine andere Kategorie hat

## 3.18.468 (2026-12-29 01:52)
- Assistent: Bei kleinem Kontext bleibt vor der Antwort wieder Platz zum Nachdenken – die Beschreibung von Kontor, die er bei jeder Frage mitliest, ist kürzer

## 3.18.467 (2026-12-29 01:42)
- Gesamtprüfung vor 3.19.0: Kauf, Verkauf und Tilgung einer Beteiligung zählen in der Steuer nicht mehr als Werbungskosten der Vermietung oder als Kapitalertrag, wenn du für ihren Ordner Einnahmen oder Ausgaben gewählt hast
- Gesamtprüfung vor 3.19.0: Dasselbe gilt für Zahlungen an deine eigene Gesellschaft – sie bleiben Einlage und Entnahme, passend auf beiden Seiten
- Gesamtprüfung vor 3.19.0: Offene Posten mit laufendem Saldo werden auch gelesen, wenn das Neueste oben steht; ein Saldo über dem Betrag der Rechnung wird nachgefragt
- Gesamtprüfung vor 3.19.0: Offene Posten: eine Spalte für Skonto, Mahnbetrag oder Fremdwährung neben dem Saldo führt nicht mehr zu Rückfragen
- Gesamtprüfung vor 3.19.0: Der Kaufpreis einer Immobilie steht auch ohne gewähltes Konto vollständig auf ihrer Seite – samt dem Teil, den ein Darlehen direkt bezahlt hat; Kaufnebenkosten stehen immer getrennt

## 3.18.466 (2026-12-29 01:21)
- Überall: Bei einer Kategorie steht klein, wo sie liegt – auch bei gleichen Namen eindeutig
- Buchungsregeln: Kategorie-Auswahl zeigt jede Kategorie mit ihrem Ordner und merkt sich genau diese; ein Name, den mehrere tragen, wird als mehrfach gezeigt

## 3.18.465 (2026-12-29 00:56)
- Gesamtprüfung vor 3.19.0: „Einnahmen“ für eine Beteiligung oder einen Ordner darin zählt Kauf, Verkauf, Tilgung und Zinsen nicht mehr als Einnahmen und sperrt sie nicht
- Gesamtprüfung vor 3.19.0: Dasselbe gilt für Immobilien, deren Ordner unter „Weitere Kategorien“ stehen
- Gesamtprüfung vor 3.19.0: Eine Tilgung, die du in MoneyMoney aus einem Ordner „Ausgaben“ verschiebst, bleibt eine Tilgung – sie wurde zur Ausgabe, auch in der Steuer
- Gesamtprüfung vor 3.19.0: Der Umsatzsteuer-Vorschlag folgt der Position, die gilt, nicht einer älteren Wahl unter einer Gruppe
- Cashflow: Was jemand für dich eingenommen oder bezahlt hat, wird nicht mehr mit einer Kreditrate gleicher Höhe am selben Tag zur Umbuchung zusammengefasst
- Entwicklung: zwei Tests des Nachtlaufs berichtigt (Umtausch, bei dem nur die Differenz überwiesen wird; Bericht während einer abgelehnten Änderung vom iPhone)

## 3.18.464 (2026-12-29 00:22)
- Investitionen: Kaufpreis steht auf der Seite einer Immobilie auch, wenn nur ihre Kategorie gewählt ist und der gebuchte Wert dem Kaufpreis entspricht

## 3.18.463 (2026-12-28 23:56)
- Offene Posten aus einer PDF: Kontor fragt auch dann nach, statt den laufenden Saldo zu nehmen, wenn der Betrag mit Rechnung, Name oder mehreren Spalten in einer steht
- Offene Posten von Lieferanten: Sind zu viele Beträge unlesbar, fragt Kontor, was ein Minus bedeutet, statt es aus den übrigen zu schließen
- Umsätze & Belege: Die angeklickte Zeile am Listenende bleibt sichtbar, sobald sich ihr Seitenfenster öffnet

## 3.18.462 (2026-12-28 23:47)
- Investitionen: Über den Reitern einer Immobilie steht, was sie bringt – Vermögensaufbau, Cashflow, Tilgung, Rendite, Eigenkapital
- Investitionen: Einstellungen einer Immobilie eingeklappt, sobald Kategorie und Konto gewählt sind
- Entwicklung: Test für einen privaten Unternehmenskauf (Darlehen, Anzahlung, Stufen) – der Kaufpreis zählt einmal

## 3.18.461 (2026-12-28 23:28)
- Offene Posten aus einem PDF: Laufen Fälligkeit und Betrag in eine Spalte, fragt Kontor nach, statt den laufenden Saldo als offenen Betrag zu nehmen
- iPhone: Wer die Seite des KI-Assistenten verlässt, sieht die nächste Seite – der Assistent liegt nicht mehr darüber
- Tastatur: Die gezeigte Zeile in Umsätze & Belege bleibt auch am Ende der Liste im Bild, und Monatsfelder verschwinden nicht mehr unter der Titelleiste

## 3.18.460 (2026-12-28 23:17)
- Konten & Regeln: Empfohlene Kategorien kurz – nur die Ordner, die ein Baum braucht
- Konten & Regeln: je Immobilie und Beteiligung reichen Einnahmen, Ausgaben, Kauf & Verkauf; Zinsen zählen unter Ausgaben
- Konten & Regeln: Tilgung, Zinsen und Kauf in einem Ordner „Ausgaben“ zählen weiter als das, auch wenn der Ordner eine Position hat
- Konten & Regeln: Umsatzsteuer für eine Gruppe gewählt gilt für alle Kategorien darin

## 3.18.459 (2026-12-28 22:29)
- Gesamtprüfung vor 3.19.0: Auslagen: Eine Rückzahlung unter „Auslagen“, „Rückzahlung“ oder „Kreditkarte“ gilt dem, was an diesem Tag offen war – spätere Zahlungen oder Entnahmen lassen sie nicht mehr doppelt zählen
- Gesamtprüfung vor 3.19.0: Auslagen: In einer Summe zurückgezahlt, einzeln gebucht (oder umgekehrt) wird erkannt, auch wenn am selben Tag eine eigene Rechnung oder Einnahme dazwischen steht; bei zwei Gesellschaftern zählt sie bei dem, der bezahlt hat

## 3.18.458 (2026-12-28 22:04)
- Cashflow-Positionen: Eine für eine Kategoriengruppe gewählte Position gilt jetzt für alle Kategorien darin, auch über deren eigene Wahl – sie sind dann gesperrt; stellst du die Gruppe zurück, gilt die eigene Wahl wieder
- Cashflow-Positionen: Die Vorauswahl einer Kategoriengruppe heißt immer „Je Unterkategorie (automatisch)“, auch wenn für sie etwas gewählt ist

## 3.18.457 (2026-12-28 21:27)
- Auto-Buchungen: „Von Kontor angelegt“ zeigt Tag und Uhrzeit der Anlage, per Klick auf die Überschrift danach sortierbar
- Auto-Buchungen: in MoneyMoney gelöschte Buchungen von Kontor werden nicht wieder vorgeschlagen – sie stehen unter „Nicht gebucht“, einzeln oder alle zurückholbar
- Kontenspiegel: Kontors Buchung gelöscht und selbst eingetragen zählt wie vorher, nichts wird doppelt gebucht

## 3.18.456 (2026-12-28 21:08)
- Cashflow-Positionen: Neue Kategorien aus MoneyMoney werden gemeldet – in der Einrichtung, auf der Übersicht und in der Tabelle –, bis du dort speicherst
- Einrichtung: „Einrichtung prüfen“ nennt neue Konten und Kategorien, statt „Alles in Ordnung“ zu sagen

## 3.18.455 (2026-12-28 20:57)
- Cashflow-Positionen: Für jede Immobilie und Beteiligung reichen fünf Positionen – Einnahmen, Kosten, Kauf & Verkauf, Zinsen, Tilgung; Feineres freiwillig
- Cashflow-Positionen: Empfohlene Kategorien und Auswahl nennen dieselben fünf
- Steuer: gleichnamige Kategorien eines Objekts (Einnahmen › Sonstiges, Ausgaben › Sonstiges) getrennt statt verrechnet
- Investitionen: Einnahme einer Beteiligung ohne sprechenden Namen zählt als ihr Ertrag
- Entwicklung: Zufallsfälle grob, fein, ohne und falsch kategorisiert im Nachtlauf

## 3.18.454 (2026-12-28 20:34)
- Gesamtprüfung vor 3.19.0: Auslagen: Was ein anderer für dich oder eine Gesellschaft bezahlt hat, zählt genau einmal – auch wenn es in Teilen, als Summe, verspätet, ohne Kategorie oder über die Kreditkartenabrechnung zurückgezahlt wird
- Gesamtprüfung vor 3.19.0: Abschreibung: Von Hand erfasste Anlagen und ihre Zahlungen zählen nicht mehr doppelt; wo der Text Zweifel lässt (erste Baurate, Versicherung, kleiner Verkauf), fragt Kontor nach
- Gesamtprüfung vor 3.19.0: Umsatzsteuer: Eine Cashflow-Position sagt nichts mehr über den Steuersatz; Gerichtskosten und Nebenkostenabrechnungen werden richtig erkannt
- Gesamtprüfung vor 3.19.0: Kategorien, die du in MoneyMoney umbenennst, behalten ihre Zuordnung auch dann, wenn der Dienst dabei neu startet oder das Speichern einmal misslingt

## 3.18.453 (2026-12-28 18:36)
- Kategorien: Umbenennen, Verschieben oder eine flache Liste in MoneyMoney ändert keine Zahl mehr
- Cashflow-Positionen: bei Immobilien und Beteiligungen wählbar, wofür eine Zahlung ist (Miete, Hausgeld, Kaufpreis, Modernisierung …) – gilt überall
- Auslagen: Kosten und Kaufnebenkosten auf dem Kapitalkonto zählen am Tag der Zahlung auch in Steuer, Abschreibung und Umsatzsteuer, die Erstattung nicht noch einmal
- Umsatzsteuer: keine Vorsteuer aus Grunderwerbsteuer und Behördengebühren, kein Satz auf Kapitalerträge und Verkaufspreis, der Straßenname zählt nie mit
- Immobilien: weitere Kategorien stehen in den Zeilen der Immobilie; „Kauf/Verkauf“ als Ordner wird erkannt
- Hilfe: gleicher Aufbau der Kategorien für jede Immobilie
- Entwicklung: GbR mit zwei Objekten, Mietkaution und jede umbenannte Kategorie laufen als Zufallsfälle jede Nacht

## 3.18.452 (2026-12-28 17:24)
- Immobilien & Beteiligungen: Kauf, Nebenkosten und Verkauf zählen gleich, egal wie gebucht – mit Kategorie, als Umbuchung, in Raten oder vom Darlehen direkt
- Abschreibung: nimmt auch, was ohne Kategorie ins Konto der Immobilie ging oder das Darlehen direkt zahlte; Unklares fragt Kontor
- Investitionen: vom Darlehen direkt Bezahltes gehört zum Kaufpreis
- Steuer: Notar und Makler des Kaufs sind Kaufnebenkosten, auch unter „Investitionen“
- Hilfe: drei Regeln, welche Kategorie wohin gehört, mit Tabelle
- Entwicklung: jeder Vorgang wird in jeder Schreibweise geprüft, auch jede Nacht

## 3.18.451 (2026-12-28 17:11)
- Gesamtprüfung vor 3.19.0: Buchhaltungsdateien: Steht neben „Saldo September“ nur eine Spalte Soll oder Haben und nennt die Datei keinen Monat, fragt Kontor nach, statt den Saldo ungefragt zu übernehmen

## 3.18.450 (2026-12-28 15:06)
- Gesamtprüfung vor 3.19.0: Mietkonto und Umsatzsteuer: Zahlt jemand für mehrere Mietverträge, deckt eine Zahlung erst begonnene Monate, dann kommende – bisher konnte ein Monat als bezahlt gelten und nach dem Monatswechsel wieder offen sein
- Gesamtprüfung vor 3.19.0: Umsatzsteuer: Eine Miete, die im Verwendungszweck „Abrechnung“ und ihren Monat nennt, zählt für diesen Monat, auch wenn eine Nebenkostennachzahlung offen ist

## 3.18.449 (2026-12-28 11:37)
- Gesamtprüfung vor 3.19.0: Auto-Buchungen: Kam ein Abgleich, während die Seite gerade gezeichnet wurde, konnte sie auf dem Stand davor stehen bleiben – jetzt gilt immer der neueste
- Entwicklung: Tests: Seitenende erst messen, wenn ein Seitenfenster zugefahren ist; eine schon gewählte Zeile bleibt gewählt; zurückgesetzte Planung vom iPhone aus richtig verglichen

## 3.18.448 (2026-12-28 10:54)
- Gesamtprüfung vor 3.19.0: Mietkonto und Umsatzsteuer: Heißt ein Mieter wie ein Monat (Jan, Mai), gilt sein Name im Verwendungszweck nicht mehr als Monat – zahlte einer für mehrere Mieter, konnte die Miete beim falschen landen
- Gesamtprüfung vor 3.19.0: Umsätze & Belege: Ein gesetzter Filter zeigt mit der Tastatur deutlich, dass er ausgewählt ist

## 3.18.447 (2026-12-28 10:03)
- Gesamtprüfung vor 3.19.0: Assistent neben der Seite: Ein Sprung zu einer Stelle weit unten (etwa aus der Schnellsuche in die Einstellungen) schiebt die Kopfleiste nicht mehr aus dem Fenster

## 3.18.446 (2026-12-28 06:38)
- Gesamtprüfung vor 3.19.0: Immobilien: Eine Eingabe in der Kalkulation geht nicht mehr verloren, wenn du die Seite verlässt und zurückkommst, solange die vorige noch gespeichert wird
- Gesamtprüfung vor 3.19.0: Zahlen aus der Buchhaltung: Eine Summen- und Saldenliste, deren Soll und Haben nur den Monat zeigen, wird nicht mehr als die des ganzen Jahres gelesen, wenn eine Seite des Monatssaldos leer ist – Kontor fragt nach
- Gesamtprüfung vor 3.19.0: Mietkonto: Zahlt ein Mieter mit mehreren Verträgen am selben Tag mehrmals, geht die Zahlung mit genanntem Monat vor – wie in der Umsatzsteuer
- Entwicklung: Nachtlauf: zwei Fehler in Tests behoben (Angriffe, eigener Planwert eines Darlehens)

## 3.18.445 (2026-12-28 02:38)
- Entwicklung: Nachtlauf: Fehler in Tests behoben (Tabelle mit schmaler Schrift, Passwörter, die kein Text sind, Überweisungen mit Eingang auf dem zweiten Konto)

## 3.18.444 (2026-12-28 01:28)
- Gesamtprüfung vor 3.19.0: Mietverträge: Öffnest du einen Vertrag, während „Eintragen“ die neue Miete noch speichert, und änderst dort etwas, geht die neue Mietstufe nicht mehr verloren
- Gesamtprüfung vor 3.19.0: Mietkonto: Nennt eine Zahlung einen alten und einen neuen Monat und liegen mietfreie Monate dazwischen, zählt der alte Anteil zum alten Monat statt zu einem späteren
- Gesamtprüfung vor 3.19.0: Offene Posten aus PDF: Laufen Soll und Haben auf einer Seite in eine Spalte zusammen oder steht der Betrag beim Fälligkeitstag, fragt Kontor nach, statt den Posten mit falschem Vorzeichen oder den laufenden Saldo zu zählen
- Gesamtprüfung vor 3.19.0: Summen- und Saldenlisten für Januar: Steht der Monat nur in den Spaltenüberschriften, meldet Kontor Zeilen, die nicht aufgehen, statt sie ungeprüft zu zählen
- Gesamtprüfung vor 3.19.0: Tabellen mit der Tastatur: Liegt ein Feld halb unter der Seitenleiste, rückt die Tabelle zur Seite, statt dass die Seite wegspringt
- Gesamtprüfung vor 3.19.0: Umsätze: Die Spalte „Konto“ ist auch bei Namen mit vielen Großbuchstaben breit genug
- Gesamtprüfung vor 3.19.0: Buchhaltung: Liegt das Ende eines Zeitraums vor seinem Beginn, sagt Kontor das, statt nur „Diese Angabe passt nicht“
- Entwicklung: Nachtlauf: Fehler in Tests behoben (Darlehensraten mit eigenem Vorzeichen, mehr als 2000 wartende Zuordnungen, Kalenderdatei am Tag einer Mietstufe, Werte in sich selbst), mehr Zeit für die Seiten der Datenwelten

## 3.18.443 (2026-12-27 20:17)
- Entwicklung: Bearbeitungsfolgen: der Test kennt jetzt ein geplantes Ereignis, dessen Zahlung schon in einer anderen Zeile steht

## 3.18.442 (2026-12-27 18:33)
- Gesamtprüfung vor 3.19.0: Mietkonto: hat ein Mieter mehrere Verträge, zählt die Miete vom Dezember vor dem Beginn der bekannten Buchungen nicht mehr als erste Miete eines Vertrags, der erst zwei Monate später beginnt
- Gesamtprüfung vor 3.19.0: Mietanpassung in Prozent: ergibt sie weniger als einen Cent, schlägt Kontor sie nicht mehr endlos vor
- Gesamtprüfung vor 3.19.0: Summen- und Saldenlisten aus PDF: letzte Seiten ohne ein Minus oder mit Spalten, in denen nur Summen stehen, werden gelesen wie die Seiten davor – ohne fehlende Konten oder unnötige Rückfragen
- Gesamtprüfung vor 3.19.0: Mac-App: wird die Seite breiter, etwa neben dem Assistenten, verschiebt ein Klick auf den Knopf oben rechts nicht mehr das Fenster
- Gesamtprüfung vor 3.19.0: Einstellungen: eine verspätete Antwort setzt eben Gespeichertes nicht mehr zurück, und in einem Textfeld bleibt die Schreibmarke stehen, wenn sich die Seite im Hintergrund neu zeichnet
- Gesamtprüfung vor 3.19.0: Einstellungen: dasselbe noch einmal eingetippt gilt nicht mehr als ungespeicherte Änderung
- Gesamtprüfung vor 3.19.0: Belege: eine Datei lässt sich nicht mehr doppelt mit demselben Umsatz verknüpfen, auch nicht beim Umhängen
- Entwicklung: Klickpfade, Bearbeitungsfolgen, Datenwelten, Gutschriften, Wachstum, gespeicherte Werte und Zufallstest des Data-Warehouse berichtigt, wo Kontor richtig lag; alle im Nachtlauf gefundenen Fälle fest aufgenommen

## 3.18.441 (2026-12-27 12:35)
- Entwicklung: Nachtlauf schneller, rund 5 statt 18 Stunden
- Entwicklung: fertige Claude-Zweige löscht GitHub selbst

## 3.18.440 (2026-12-27 10:48)
- Gesamtprüfung vor 3.19.0: Entwicklung: Zufallstest der Zahlungserinnerungen berichtigt: kam über ein Jahr lang keine Miete, nennt Kontor mit Absicht jedes Konto, dessen Buchungen es erst seit Kurzem kennt; gefundener Fall fest aufgenommen

## 3.18.439 (2026-12-27 10:26)
- Gesamtprüfung vor 3.19.0: Umsatzsteuer – werden mehrere E-Rechnungen zusammen genau wie gefordert bezahlt, zählt ihre ganze Vorsteuer; bisher konnte in seltenen Fällen (gerundete Beträge, Skonto) ein Cent fehlen

## 3.18.438 (2026-12-27 09:46)
- Gesamtprüfung vor 3.19.0: Mietkonto – zahlt ein Mieter für mehrere Verträge und ist eine Miete so hoch wie zwei andere zusammen, galt je nach Reihenfolge der Buchungen ein bezahlter Monat als offen; jetzt geht jede Zahlung an ihren Vertrag
- Gesamtprüfung vor 3.19.0: Mietkonto – kommt zweimal im selben Monat derselbe Text („Miete April“ am 1. und am 29. März), gilt die zweite Zahlung nicht mehr als Miete für April, und der März ist nicht mehr offen
- Gesamtprüfung vor 3.19.0: Offene Posten aus einer PDF – hat eine Folgeseite getrennte Spalten für Soll und Haben und keine Fälligkeit, fragt Kontor nach; bisher konnte eine Gutschrift als Forderung zählen
- Gesamtprüfung vor 3.19.0: Summen- und Saldenliste aus einer PDF – auf einer letzten Seite nur mit Salden im Haben erkennt Kontor die Spalten jetzt an ihrem Platz; mit einer verlesenen Zahl konnte dort ein Saldo das falsche Vorzeichen bekommen
- Gesamtprüfung vor 3.19.0: Entwicklung: Der Nachtlauf hebt bestandene Zufallsfälle nicht mehr im Speicher auf (daran sind GitHubs Rechner gescheitert); Test der SuSa anderer Programme berichtigt: ein bebuchtes Konto mit leerem Saldo wird mit Absicht nachgefragt; gefundene Fälle fest aufgenommen

## 3.18.437 (2026-12-27 06:08)
- Gesamtprüfung vor 3.19.0: Wertenachweis aus einer PDF – stehen alle Überschriften in einer Zelle und ist die Spalte Soll leer, fragt Kontor nach; bisher galten die Beträge im Haben als Soll
- Gesamtprüfung vor 3.19.0: Entwicklung: Zufallstests berichtigt, wo sie selbst falsch lagen (Sondertilgung in Höhe der Rate kurz vor deren Tag am Wochenende, Abruftag der Konten in Welten nach 2026, Dateien mit halben Zeichen); gefundene Fälle fest aufgenommen

## 3.18.436 (2026-12-27 03:37)
- Gesamtprüfung vor 3.19.0: Offene Posten aus einer PDF – läuft der Saldo je Kunde fort, zählt immer der einzelne Betrag, auch auf einer kurzen Folgeseite oder wenn in der Datei Datum und Betrag ineinanderlaufen; bisher konnte dort der aufgelaufene Saldo als offener Betrag gelten
- Gesamtprüfung vor 3.19.0: Offene Posten aus einer PDF – sind die Spalten einer Folgeseite verschoben, fragt Kontor nach, statt das Rechnungsdatum als Fälligkeit zu nehmen
- Gesamtprüfung vor 3.19.0: Firmenwert – ein Gesellschafterdarlehen, das in der Bilanz bei den sonstigen Darlehen steht, zählt auch dann nur einmal, wenn das Bankkonto an dem Tag überzogen war
- Gesamtprüfung vor 3.19.0: Entwicklung: Eine um einen Cent zu viel gezahlte Rechnung gilt im Test wie in Kontor als Rundung; gefundene Zufallsfälle fest aufgenommen

## 3.18.435 (2026-12-27 01:51)
- Alle Seiten: Scrollst du, während Kontor im Hintergrund aktualisiert, springt die Seite nicht mehr zurück
- Hilfe: beim Lesen springt die Seite nicht mehr an den Anfang des Abschnitts
- Immobilien: im Browser wirkt „Zurück“ auch nach einem Sprung zu einem anderen Teil derselben Immobilie sofort
- Bericht: ohne abgeschlossenen Monat steht das jetzt da, statt nach einem Bereich zu fragen
- Umsätze: die Suchoptionen schließen sich, wenn du sie mit der Tab-Taste verlässt, statt den nächsten Knopf zu verdecken
- Entwicklung: Klickpfade berichtigt und ergänzt

## 3.18.434 (2026-12-27 01:12)
- Entwicklung: Prüfung zum Zeigen am iPhone berichtigt – sie meldete sich mit der Maus an, die dann über dem Diagramm stand

## 3.18.433 (2026-12-27 00:41)
- Auto-Buchungen: beim Wechsel auf vollautomatisch wartet weiter, was schon auf deine Freigabe wartete – Kontor bucht es nicht rückwirkend
- Auto-Buchungen: abgelehnte und mehrere gleich hohe Zahlungen – keine Tilgung wird doppelt gebucht
- Darlehen: zwei gleichnamige behalten je ihre eigenen Zinsen und Konditionen, auch in Steuer und Planung
- Immobilien: Index- und Staffelmiete – eine geänderte Vorauszahlung verschiebt keine Erhöhung mehr; doppelt gezahlte und zurückgegebene Miete zählt nicht als Miete
- Immobilien: Nebenkostenabrechnung nennt die Abrechnung, die sie ersetzt; Vorauszahlungen vor dem ersten bekannten Umsatz stehen als unbekannt statt als nicht gezahlt
- Immobilien: Abschreibung – Gewerberäume im Betriebsvermögen mit 3 %, Kaufpreisrest und Nebenkosten binnen eines Jahres zählen ab dem Kauf
- Steuer: Jahreswechsel berücksichtigt die Dauerfristverlängerung; „Mietzins“ und „Pachtzins“ sind Miete, keine Zinsen
- Gesellschaften: Firmenwert zählt ein Gesellschafterdarlehen nur einmal; die Rechtsform wird auch bei mehrteiligen Namen richtig erkannt
- Gesellschaften: offene Posten – teilweise bezahlte Rechnungen werden nachgefragt statt voll gezählt, zu lange Listen nie nur zum Teil gelesen
- Belege: E-Rechnung in fremder Währung oder mit einem Konto, das die Seite nicht zeigt, wird nicht von selbst verknüpft
- KI-Assistent: Internetsuche hält auch Mieter, Anschriften, Vertragsnummern, Investitionen, Briefkopf und Buchhaltung zurück; „neue Regeln“ und Ähnliches geht wieder durch
- KI-Assistent: was du schreibst, während er antwortet, gehört zur Frage
- Protokoll: Diagnosedatei ohne Namen zeigt von den Einstellungen nur den Aufbau – keine Mieter, Anschriften, Beträge oder Notizen
- Bedienung: späte Antworten überschreiben nicht mehr, was du inzwischen geöffnet hast; zwei Änderungen im selben Moment gehen beide ein
- iPhone: ohne Verbindung zum Mac stehen Meldungen in deiner Sprache, auch beim Herunterladen
- Hilfe: englische Fassung vollständig auf dem Stand der deutschen
- Entwicklung: Nachtlauf – „Hängendes Modell“ berichtigt, neue Zufallsfälle für Tilgungen, Kontostände je Tag und Mieten

## 3.18.432 (2026-12-26 23:36)
- Kategorisieren: Doppelklick auf „Zuordnen“ ordnet bei „Bewegung reduzieren“ nicht mehr den Umsatz mit zu, den du abgewählt hast oder der nachrückt
- Immobilien: Kalkulation neben dem offenen Assistenten bleibt lesbar – das Ergebnis steht dann unter den Eingaben
- Assistent: am iPhone sagt auch ein Tipp auf einen gesperrten Knopf beim Zeigen, was gemeint ist oder dass dort nichts steht; ein Streifen im Flussdiagramm lässt sich zeigen
- Hilfe: Suche geleert – die gelesene Stelle verrutscht am iPhone nicht mehr

## 3.18.431 (2026-12-26 22:52)
- Bedienung: Aktualisiert sich die Seite, während du einen Knopf gedrückt hältst, sagt Kontor, dass nichts passiert ist – bisher blieb es stumm
- Entwicklung: vier Prüfungen des Nachtlaufs berichtigt (Minuszeichen, Demo-Fragen, Firmenwerte ohne Buchung, gleich viele Umsätze bei mehr Immobilien)

## 3.18.430 (2026-12-26 20:56)
- Mietkonto: kein falscher Rückstand mehr – immer gleicher Verwendungszweck, erste Zahlung gilt schon einem späteren Monat, Dezember-Miete beim Wechsel auf neuen Vertrag
- Buchhaltung: zusammengelaufene Soll-/Haben-Überschriften im PDF – Spalten werden als „ohne Zeitraum“ genannt statt Haben als Soll gelesen
- Umsatzsteuer-Voranmeldung: Beträge im amtlichen Vordruck stehen immer in der richtigen Zeile

## 3.18.429 (2026-12-26 19:53)
- Buchhaltung: Habensalden mit Minus werden auch auf einer Seite mit nur ein, zwei davon gelesen
- Buchhaltung: in einer kurzen Liste mit mehreren Lesefehlern zählt nur, was Zeile für Zeile aufgeht
- Buchhaltung: ein Saldo vom Vormonat neben Umsätzen in einer Spalte „Soll Haben“ wird erfragt, nicht übernommen
- Berichte: Monats- und Jahresbericht bleiben auch bei sehr großen Beträgen auf zwei Seiten

## 3.18.428 (2026-12-26 19:49)
- Menü: „Steuer“ statt „Steuer & Buchhaltung“
- Hilfe: Quelle des EBITDA nennt auch das Data-Warehouse

## 3.18.427 (2026-12-26 19:39)
- Umsatzsteuer: Fehlt das Formular eines neuen Jahres, sagt Kontor es und liest es aus dem PDF des BMF ein; Kennzahl 50 und 37 (uneinbringlich) jetzt als positiver Betrag

## 3.18.426 (2026-12-26 17:29)
- Umsatzsteuer: Zahlt ein Mieter für mehrere Verträge, ordnet die Voranmeldung seine Zahlungen denselben Verträgen und Monaten zu wie der Reiter „Mieter“
- Umsatzsteuer: Kommt eine Rechnung samt Skonto oder Gutschrift ganz zurück, fällt genau die dafür abgezogene Vorsteuer wieder weg; nie mehr Vorsteuer, als auf der Rechnung steht
- Mieter: Beginnt ein Vertrag im Januar des Vorjahrs, zählt seine erste Miete für diesen Monat, auch wenn sie spät kommt
- Ausschüttung: Eine Sondertilgung zwischen den ersten beiden Raten oder kurz vor der nächsten bringt deren Rhythmus nicht mehr durcheinander; eine Rechnung in genau der Höhe der Umsatzsteuer gilt nicht als deren Zahlung
- Zahlungen: „doppelt?“ steht auch da, wenn zwischen den beiden eine andere Zahlung derselben Höhe liegt
- Sicherheit: Der Hinweis auf Fehlversuche beim Anmelden bleibt nach einem Neustart vollständig

## 3.18.425 (2026-12-26 17:03)
- Entwicklung: Die Tests auf GitHub hängen nicht mehr an einer übrig gebliebenen Demo; ein hängender Test wird im Lauf genannt

## 3.18.424 (2026-12-26 16:18)
- Entwicklung: Fahrplan bereinigt – nur noch wirklich Offenes, dazu was mit Termin gepflegt werden muss

## 3.18.423 (2026-12-26 16:15)
- Entwicklung: Update-Test am Mac kommt damit zurecht, dass während des Laufs eine neuere Version erscheint

## 3.18.422 (2026-12-26 16:13)
- Fahrplan: Beim KI-Assistenten steht nur noch, was am echten Mac zu prüfen ist; nicht mehr Geplantes mit Grund festgehalten

## 3.18.421 (2026-12-26 16:04)
- Demo: Der Assistent zeigt ohne eingerichtetes Modell fünf Beispielfragen mit Antworten – jede Zahl beim Klick aus den Demo-Daten gerechnet, als Beispiel gekennzeichnet

## 3.18.420 (2026-12-26 15:48)
- Bilanz und GuV: ≡ neben einem Konto zeigt seine Buchungen aus deinem Data-Warehouse – mit Datum, Gegenkonto, Beleg und Text, und ob sie genau die Veränderung des Saldos ergeben (nur am Mac; braucht die zweite Sicht aus der Hilfe).
- Data-Warehouse: Buchungen fragt Kontor nur auf Klick ab und speichert sie nicht; auch der Assistent sieht sie nicht.

## 3.18.419 (2026-12-26 15:29)
- KI-Assistent: erklärt den Firmenwert (Verfahren, Herleitung, Quelle, Bereinigungen, was fehlt)
- KI-Assistent: nennt offene Posten und Überfälliges je Gesellschaft

## 3.18.418 (2026-12-26 15:17)
- Belege: E-Rechnungen im Belegordner, die sicher zu genau einem Umsatz passen, verknüpft Kontor auf Wunsch von selbst – einmal bestätigt unter Einstellungen → Belege, sichtbar, abschaltbar, einzeln lösbar, nur in Kontor

## 3.18.417 (2026-12-26 15:09)
- Umsatzsteuer: Die Auswahl der Voranmeldung ist am iPhone wieder ganz zu lesen
- Auto-Buchungen: Betrag und €-Zeichen trennen sich am Zeilenende nicht mehr
- Oberfläche: „p.a.“ und die Beschriftung der Schalter überall gleich geschrieben, überflüssige Abstände entfernt

## 3.18.416 (2026-12-26 14:58)
- Planung: Raten mehrerer Immobiliendarlehen, die über Kategorien laufen, werden auch bei verschiedenen Auszahlungsmonaten zugeordnet – seltener „vielleicht doppelt“

## 3.18.415 (2026-12-26 14:52)
- Oberfläche: Der Hinweis auf eine neue Version erscheint beim nächsten Seitenwechsel statt über der offenen Seite
- Sperren: Fortschrittsanzeige und Face-ID-Fenster liegen danach nicht mehr über der Anmeldung
- KI-Assistent: Das Gedächtnis ist auch am hinzugefügten iPhone zu sehen, ändern nur mit Face ID
- Englisch: Statusmarken beginnen mit einem Großbuchstaben

## 3.18.414 (2026-12-26 14:45)
- Buchhaltung: Offene Posten (OPOS-Liste als CSV, Excel oder PDF) zeigen in Bilanz und Übersicht der Gesellschaft, was wann fällig und was überfällig ist
- Buchhaltung: Offene Posten werden mit der SuSa desselben Tages abgestimmt, jeder Unterschied steht mit seinem Betrag da

## 3.18.413 (2026-12-26 14:39)
- Entwicklung: Zufallstest für „Anlage“ – von selbst gefunden ergibt auf den Cent dasselbe wie von Hand gewählt

## 3.18.412 (2026-12-26 14:36)
- Cashflow-Positionen: „Zielkonto“ heißt jetzt „Anlage“
- Cashflow-Positionen: Unter dem Ast einer Investition füllt sich die Anlage von selbst, auch bei Beteiligungen; eine eigene Wahl geht vor

## 3.18.411 (2026-12-26 14:24)
- Python: Kontors eigenes Python in Version 3.15.3 – laden unter Einstellungen → Updates

## 3.18.410 (2026-12-26 14:15)
- Data-Warehouse: Kontor holt die Summen- und Saldenlisten deiner Gesellschaften aus deinem eigenen BigQuery – ab Werk aus, nur lesend, eingerichtet unter Einstellungen → Data-Warehouse (nur am Mac). Die Hilfe zeigt die nötige Sicht mit Beispiel und die zwei Rollen des Dienstkontos.
- Data-Warehouse: Der Schlüssel liegt verschlüsselt auf diesem Mac, nie in Sicherung oder Protokoll; jede Abfrage hat eine Kostengrenze. Ein Monat zählt ganz oder gar nicht, ab Werk 40 Tage nach seinem Ende.
- Bilanz und GuV: Gibt es für einen Monat Datei und Data-Warehouse, zählt deine Datei – umstellbar je Gesellschaft, Abweichungen stehen je Konto da.

## 3.18.409 (2026-12-26 14:02)
- Oberfläche: Beträge zeigen überall das echte Minus „−“ statt des kurzen Bindestrichs
- Oberfläche: Eingeben, Suchen und Kopieren (Excel, Numbers) gehen mit jedem Minuszeichen

## 3.18.408 (2026-12-26 13:29)
- Buchhaltung: Wertenachweise mit getrennten Spalten für Soll und Haben oder Aktiva und Passiva werden gelesen

## 3.18.407 (2026-12-26 13:23)
- Firmenwert: EBITDA und Nettofinanzschulden kommen aus der Buchhaltung, sobald sie zwölf Monate vollständig belegt – Quelle, Zeitraum und Stand stehen dabei, die Quelle ist je Gesellschaft wählbar
- Firmenwert: Wechselt die Quelle, wartet die Wertanpassung auf deine Freigabe

## 3.18.406 (2026-12-26 13:16)
- KI-Assistent: vergleicht Zeiträume, Bereiche, Immobilien und Gesellschaften nebeneinander – Unterschied in Betrag und Prozent, je m², je Monat, Margen; sagt, was fehlt (ab 32 Tsd. Token Kontext)
- KI-Assistent: Kaufjahr oder laufendes Jahr zählen beim Vergleich nicht als volles Jahr

## 3.18.405 (2026-12-26 13:03)
- KI-Assistent: Claude-Modell für die Recherche: Opus 5.6 und Sonnet 5.6 neu; neuere Modelle trägst du unter „Anderes…“ selbst ein
- KI-Assistent: schaltet Anthropic ein Modell ab, sagt es die Karte

## 3.18.404 (2026-12-26 12:53)
- Steuer: Ausschüttungsvorschlag auch für GmbH & Co. KG, KG, OHG und Einzelunternehmen – Gewinn aus der Buchhaltung, Gewerbesteuer und ihre Anrechnung je Gesellschafter

## 3.18.403 (2026-12-26 12:43)
- Investitionen: Die Kalkulation speichert sich bei jeder Änderung selbst – kein Speichern-Knopf mehr
- Investitionen: „Änderungen zurücknehmen“ stellt ein Szenario so wieder her, wie es beim Öffnen der Immobilie war
- Investitionen: Beim Speichern eines Szenarios bleiben die Darlehenskonten der anderen erhalten

## 3.18.402 (2026-12-26 12:26)
- Mietverträge: Basiszinssatz für Verzugszinsen selbst eintragen, wenn Kontor ihn für ein Halbjahr noch nicht kennt – einmal, der nächste Brief übernimmt ihn
- Hilfe: Zinsen und Kosten einer Mahnung zählen in der Voranmeldung nicht mit

## 3.18.401 (2026-12-26 12:17)
- Steuer: Vorfälligkeitsentschädigung je Buchung wählbar – Umschuldung (Schuldzinsen) oder Verkauf
- Steuer: Zinsen der Erhaltungsrücklage zählen als Kapitalertrag statt als Miete

## 3.18.400 (2026-12-26 11:44)
- Entwicklung: Nachtlauf wieder grün – der Test zum laufenden Monat kannte nicht, dass eine Tilgung mit der Schuld endet
- Entwicklung: Fremde Bausteine der Tests auf GitHub auf feste Stände festgelegt

## 3.18.399 (2026-12-26 10:07)
- KI-Assistent: Kennt jetzt die Umsatzsteuer-Voranmeldung – was je Zeitraum zu zahlen ist, bis wann, und woraus sich die Zahlen zusammensetzen
- KI-Assistent: Rechnet vor, was eine Gesellschaft ausschütten kann: Ergebnis, Steuer und Entnahmen je Gesellschafter, verfügbares Geld, Vorschlag
- KI-Assistent: Sagt, was Kontor getan hat und wer es angestoßen hat – etwa, woher ein Umsatz seine Kategorie hat
- KI-Assistent: Im leeren Chat stehen Fragen, die zur geöffneten Seite passen – ein Klick stellt sie

## 3.18.398 (2026-12-26 08:34)
- Konten & Regeln → Konten: Der Saldo ist auch in einem kleineren Fenster ganz zu sehen, statt am rechten Rand abgeschnitten
- Steuer & Buchhaltung am iPhone: Kennzahlen zu zweit nebeneinander, Jahr und Bereich in einer Zeile – das Wichtige auf einen Blick
- Protokoll: Alle Knöpfe in einer Zeile; die Diagnosedatei heißt kürzer „ohne Namen“ bzw. „mit Namen“
- Einstellungen → KI-Assistent: „Pausieren“ unter der Suche nach Bedeutung erscheint nur noch, wenn im Hintergrund wirklich etwas läuft

## 3.18.397 (2026-12-26 08:16)
- Entwicklung: Die Tests jeder Version laufen auf GitHub je Teil vier nebeneinander – ein Fehler fällt nach rund zehn statt 28 Minuten auf, geprüft wird dasselbe

## 3.18.396 (2026-12-26 07:22)
- Planung: Der laufende Monat steht neben dem Ist auch als Planspalte: gebucht und was noch kommt, nach jedem Abgleich von selbst neu. Alle Planzahlen rechnen ab dem erwarteten Monatsende.

## 3.18.395 (2026-12-26 06:58)
- Protokoll: Zuerst steht dort, was Kontor getan hat – eingetragene und zurückgenommene Kategorien, Buchungen, Kategorieregeln, Änderungen über den Assistenten – mit Zeitpunkt und wer es angestoßen hat (du, eine deiner Regeln, die Buchungsregeln)
- Protokoll: Jeder Eintrag lässt sich aufklappen und zeigt die Umsätze dazu; verschlüsselt auf deinem Mac, die neuesten 500
- Protokoll: Auch was MoneyMoney erst nach Ablauf der Wartezeit gebucht oder eingetragen hat, steht dort – genau einmal

## 3.18.394 (2026-12-26 06:31)
- Kontostände aus einer Tabelle: Beträge mit drei Nachkommastellen (0,125) werden nicht mehr als Tausender gelesen; was sich nicht eindeutig lesen lässt, wird mit Grund abgelehnt
- Kontostände aus einer Tabelle: Spalten mit Notizen gelten nicht mehr als Konten, eine Tabelle mit nur einem Stichtag findet den Kontonamen, ein 31.02. wird beim Namen genannt
- Assistent: Ein neuer Test pflanzt Befehle in Belege, Notizen und Umsatztexte und lässt ein gehorsames Modell sie ausführen – ohne deinen Klick ändert sich nichts

## 3.18.393 (2026-12-26 06:10)
- Kategorisieren: Neuer Reiter „Regeln“ – einmal „Automatisch eintragen“ gedrückt, trägt Kontor die Kategorie einer Gegenpartei künftig selbst ein. Nur wo keine steht, nur in den Bereichen, in denen du sie zugeordnet hast
- Kategorisieren: Jede Regel zeigt, was sie trifft und eingetragen hat, lässt sich ausschalten und löschen; sie ruht von selbst, sobald ein passender Umsatz eine andere Kategorie hat
- Kategorisieren: Unter „Eingetragen“ ist gekennzeichnet, was eine Regel eingetragen hat – einzeln oder zusammen rückgängig zu machen, danach fasst keine Regel den Umsatz mehr an
- Assistent: Sag „Bauhaus ist immer Werkzeug“ – die Karte ordnet die offenen Umsätze zu und legt mit deinem Klick gleich die Regel an
- Assistent: Auf den Karten für Kategorien und Belege läuft ein langer Verwendungszweck nicht mehr unter den Betrag

## 3.18.392 (2026-12-26 05:59)
- Entwicklung: Fahrplan mit den zuletzt gemessenen Zeiten bei sehr vielen Umsätzen

## 3.18.391 (2026-12-26 05:48)
- Übersicht: Fristen und Hinweise stehen nach einem Abgleich sofort da, auch bei sehr vielen Umsätzen und Immobilien
- Entwicklung: Der Wachstumstest verdoppelt jetzt auch die Zahl der Immobilien

## 3.18.390 (2026-12-26 04:57)
- Investitionen: Schreibst du im nächsten Feld gleich weiter, während das vorige gespeichert wird, bleibt alles stehen – bisher ging der Rest verloren und nur der Anfang wurde gespeichert
- Einstellungen: Tippst du, während sich die Seite im Hintergrund neu lädt, bleibt deine Eingabe stehen – bisher konnte der alte Wert zurückkommen
- Umsatzsteuer: Zahlt ein Mieter Verzugszinsen und Mahnkosten aus einer Mahnung mit, zählen sie nicht mehr als Umsatz – auch nicht in der Rechnung je Immobilie und in der Anlage V
- Anlage V: Nimmst du ein Schreiben zurück, stimmen die Zahlen sofort wieder
- Investitionen: Was noch nicht zugeordnet ist, steht als Liste – mit Bereich, Vorschlag und Knöpfen

## 3.18.389 (2026-12-26 04:48)
- Fristen & Termine und Bereichsbericht: Mit vielen Immobilien und Umsätzen öffnen sie wieder in etwa 2 statt 30 Sekunden

## 3.18.388 (2026-12-26 04:22)
- Assistent: liest Kennzahlen, Bilanz, GuV und Posten ohne Bankkonto aus der Buchhaltung einer Gesellschaft

## 3.18.387 (2026-12-26 03:57)
- Abgleich: Bei sehr vielen Umsätzen etwa dreimal so schnell – zerlegt wird nur noch, was sich in MoneyMoney geändert hat

## 3.18.386 (2026-12-26 03:34)
- Investitionen: Soll/Ist vergleicht netto, sobald die Umsatzsteuer eingerichtet ist – auch wenn die Gesellschaft sie für mehrere Immobilien zusammen zahlt
- Planung: Bei Immobilien mit Umsatzsteuer zieht Kontor die Steuer nicht mehr doppelt ab
- Assistent: Er vergleicht Kalkulation und Buchungen jetzt auch netto

## 3.18.385 (2026-12-26 03:21)
- Steuer & Buchhaltung: ein Menüpunkt mit gemeinsamen Reitern statt zwei
- Steuer & Buchhaltung: Taschenrechner als Symbol
- Steuer & Buchhaltung: gewählte Gesellschaft gilt in allen Reitern
- Steuer & Buchhaltung: „Auswertung“ heißt „Steuerübersicht“

## 3.18.384 (2026-12-26 03:17)
- Tests: Knopf „Zeigen“ in der Eingabe des Assistenten

## 3.18.383 (2026-12-26 03:10)
- Einstellungen: Wer eine Seite verlässt, während noch etwas getippt ist, speichert genau einmal – nicht kurz danach noch einmal

## 3.18.382 (2026-12-26 03:05)
- Bilanz, Übersicht: Ware, Forderungen, Verbindlichkeiten, Rückstellungen und Gewinnvortrag laut Buchhaltung, mit Stand und Quelle
- Bilanz, Übersicht: nur der Unterschied zu den Konten in MoneyMoney, nichts doppelt; das Nettovermögen bleibt gleich
- Buchhaltung: Rechtsklick auf Überschriften und Spaltenköpfe erklärt sie jetzt auch

## 3.18.381 (2026-12-26 02:54)
- Schnellsuche: Kürzel jetzt ⌥Leertaste statt ⇧⌘K

## 3.18.380 (2026-12-26 02:44)
- Offen: Kontor weist jetzt auf Zahlungen hin, die aus der Reihe fallen – teurer geworden, doppelt bezahlt, ausgeblieben, ungewöhnlich hoch; Einzelheiten unter Kategorisieren → Auffällig, „In Ordnung“ nimmt sie heraus
- Offen: Ändert sich eine Miete, nennt Kontor die fällige neue Dauerrechnung
- Offen: Kontor meldet fünf und mehr Fehlversuche bei der Anmeldung, ein ausgeschaltetes FileVault, eine fehlende Sicherung und ein lange unbenutztes iPhone, das noch ändern darf – „Das war ich“ unter Einstellungen → Zugang nimmt Fehlversuche weg
- Mieter: Mieten, die zu keinem Mietvertrag gehören, stehen jetzt oben – mit einem Klick dem Mieter zuordnen; Rückstand als Zeitraum statt als lange Monatsliste
- Umsatzsteuer: Kontor sagt, zu welchen Ausgaben mit Vorsteuer noch die Rechnung fehlt – in der Voranmeldung, unter „Offen“ und bei der Immobilie unter Dokumente; das Formular 2027 ist hinterlegt
- Nebenkosten: Eine Abrechnung mit Umsatzsteuer ist jetzt zugleich eine E-Rechnung (ZUGFeRD) – dem Mieter die Datei selbst schicken; fehlt etwas dafür, steht es vor dem Erstellen da
- KI-Assistent: Hängt das Modell, merkt Kontor es nach wenigen Minuten, startet es neu und stellt die Frage noch einmal; fällt es mitten in der Antwort aus, sagt Kontor es
- KI-Assistent: Am iPhone lässt sich eine Stelle der Seite zeigen – Fadenkreuz neben „+“ antippen, dann die Zahl, Zeile oder Grafik, um die es geht; sie steht als Bezug vor deiner Frage
- MoneyMoney: Beträge und Empfänger einer Buchung stehen nicht mehr kurz in der Prozessliste des Macs
- Investitionen: In der Kalkulation lässt sich zu jeder Eingabe notieren, woher sie kommt (✎ neben dem Feld) – auch im Vergleich und in der Excel-Datei, die jetzt alle Eingaben in Worten nennt; nach einem Wechsel des Bereichs steht immer das Ergebnis des neuen
- Belege: Mit Trinkgeld liest Kontor den bezahlten Betrag (Summe 40, Trinkgeld 5, bezahlt 45), so passt der Beleg zur Buchung; Rückgeld mit Minus davor verhindert nicht mehr, dass die Summe erkannt wird

## 3.18.379 (2026-12-26 02:21)
- Buchhaltung: Die Auswahl der Gesellschaft hat einen Tooltip

## 3.18.378 (2026-12-26 02:00)
- Hilfe: öffnet und durchsucht in Safari sofort – bisher stand die Seite Sekunden, beim Suchen bis über eine Minute still
- Umsätze & Belege: Spalte oder Kontoliste ziehen, während Kontor im Hintergrund neu zeichnet: bleibt nicht mehr im Ziehen hängen
- Planung: Reichweite von mehr als 1.200 Monaten als „über 100 Jahre“

## 3.18.377 (2026-12-26 01:46)
- Buchhaltung: Kennzahlen je Gesellschaft – Umsatz, Rohertrag, EBITDA, Ergebnis, Liquidität, Working Capital, Verschuldung
- Buchhaltung: jede Kennzahl mit Herleitung, Stand, Quelle und Vorjahr; fehlt eine Datei, steht „–“

## 3.18.376 (2026-12-26 01:24)
- Investitionen → Rechnung: gebuchte Jahre rechnen die Steuer je Gesellschafter nach den Anteilen von damals, wie unter Steuer; Ausgeschiedene haben eine Zeile

## 3.18.375 (2026-12-26 01:22)
- Entwicklung: Der Angriffstest kennt die richtige Antwort auf überlange Adressen – abgelehnt, bevor Kontor sie liest

## 3.18.374 (2026-12-26 01:07)
- Buchhaltung: Bilanz und GuV aus der SuSa – jedes Konto nach SKR03 oder SKR04 an seinem Posten, von dir änderbar
- Buchhaltung: Abstimmung – jede Abweichung der Bilanzsumme mit Betrag und Grund
- Buchhaltung: Wertenachweis Konto für Konto mit der SuSa verglichen

## 3.18.373 (2026-12-26 01:00)
- Planung: Planwerte bleiben auch dann beim richtigen Konto, wenn ein umbenanntes Konto wie die Zeile eines anderen hieß (etwa „Darlehen / Zinsen“)
- Oberfläche: Zurück auf einer Seite steht sie auch dann an der alten Stelle, wenn sie dabei neu gezeichnet wird

## 3.18.372 (2026-12-26 00:56)
- Mieter: Zahlungserinnerung und Mahnung als PDF – Tabelle der offenen Monate, Summe, Zahlungsziel, Bankverbindung; mit Vorschau, Kontor verschickt nichts
- Mieter: Brief nur bei aktuellem Bankabruf; Zahlungen, die passen könnten, zeigt Kontor vorher
- Mieter: Verzugszinsen (Verbraucher 5, Unternehmer 9 Prozentpunkte über dem Basiszinssatz) und Mahnkosten nur auf Wunsch
- Mieter: Stufe und Datum der Briefe am Vertrag, auch per Post oder Mail Geschicktes lässt sich vermerken
- Mieter: Hinweis, ab wann ein Kündigungsrecht wegen Mietrückstands besteht – nur für dich, nicht im Brief
- Offen: „Miete … fehlt seit …“ führt zum Brief und erledigt sich, sobald gezahlt ist
- Belege: E-Rechnung mit unlesbarem Rabatt in einer Position lässt sich öffnen, statt mit einem Fehler abzubrechen

## 3.18.371 (2026-12-26 00:49)
- Steuer → Ausschüttung für die GmbH: aus dem Bilanzgewinn, höchstens das verfügbare Geld
- GmbH-Ausschüttung: Kapitalertragsteuer und Soli abgezogen, netto für dich und die übrigen Gesellschafter

## 3.18.370 (2026-12-26 00:39)
- Assistent: Eine E-Rechnung in den Chat gezogen – er liest sie exakt und findet den Umsatz über Betrag, Skonto, IBAN und Rechnungsnummer
- Assistent: Die Karte zum Ablegen sagt, wenn die Rechnung nicht aufgeht, eine andere Währung hat oder das Geld in die falsche Richtung fließt

## 3.18.369 (2026-12-26 00:35)
- Entwicklung: Neue Zufallstests ohne Platz im Nachtlauf fallen schon vor dem Veröffentlichen auf

## 3.18.368 (2026-12-26 00:17)
- Steuer → Ausschüttung: je Gesellschafter Anteil am Ergebnis, Steuer darauf und ein Vorschlag, der sie deckt
- Verfügbares Geld: Kontostände abzüglich Raten, Umsatzsteuer, geplanter Ereignisse und deiner Rücklage – reicht es nicht, steht da, was jedem fehlt
- Ausschüttungsvorschlag: Entnahmen des Jahres werden angerechnet; Kontor überweist und bucht nichts

## 3.18.367 (2026-12-26 00:04)
- Planung: Hieß ein Konto zwischendurch wie ein anderes, übernimmt es dessen Wertentwicklung nicht mehr
- Umsätze & Belege: am iPhone stehen die Spaltennamen auf einer Linie, auch mit nur einem gewählten Konto
- Entwicklung: Klickpfade im Nachtlauf notieren die Seitenstelle beim Zurück in Safari richtig

## 3.18.366 (2026-12-25 23:56)
- Buchhaltung: neue Seite (Alpha) – SuSa, BWA und Wertenachweise je Gesellschaft laden, als CSV, Excel oder PDF
- Buchhaltung: jede Datei an sich selbst geprüft (Soll = Haben, Summenzeilen); nicht sicher Gelesenes zählt erst nach deinem Klick
- Buchhaltung: verschlüsselt abgelegt, in der Sicherung, jederzeit löschbar

## 3.18.365 (2026-12-25 23:36)
- Umsätze & Belege: Die Suche zeigt ihr Ergebnis auch bei sehr vielen Umsätzen praktisch sofort nach dem Tippen
- Entwicklung: Jede Nacht wird Kontor mit 100.000 erfundenen Umsätzen benutzt und nachgerechnet

## 3.18.364 (2026-12-25 23:29)
- Tests: Der Nachtlauf der Planung rechnet mit, dass ein Darlehen mit dem Namen einer anderen Gesellschaft deren Zahlungen zugeordnet wird

## 3.18.363 (2026-12-25 23:17)
- Entwicklung: Nach einer roten Prüfung läuft nur noch, was rot war und was sich seither geändert hat – statt alles von vorn

## 3.18.362 (2026-12-25 22:57)
- Nachtlauf: Kalkulationsdarlehen mit wechselndem Zins hat einen eigenen Job

## 3.18.361 (2026-12-25 22:56)
- Tests: Der Browser-Test der Planung wartet, bis die Zahlen geladen sind

## 3.18.360 (2026-12-25 22:20)
- Schnellsuche: zeigt nach den Worttreffern auch, was nach Bedeutung passt (mit dem Modell dafür) – „Streaming“ findet die Dienste
- Umsätze & Belege: neben den Suchergebnissen stehen Namen, deren Umsätze nach Bedeutung passen
- Hilfe: das Suchfeld nennt auch Abschnitte, die nach Bedeutung passen

## 3.18.359 (2026-12-25 22:10)
- Planung: Darlehensplan und Wertentwicklung als kompakte Tabellen, was bei Leerlassen gilt grau im Feld
- Planung: Ereignisse als Satz anlegen und ändern – „Ausgabe 60.000 € für Dach, einmalig im Juni 2027“
- Planung: Zahlung 0 € bei einem Darlehen heißt „keine Zahlung“ – bisher rechnete Kontor mit dem Durchschnitt
- Planung: Hinweis, wenn eine Rate im laufenden Monat doppelt steht, weil sie von der Kategorie auf das Darlehenskonto wechselt
- Planung: kein „Alpha“ mehr
- Sicherung: Lässt sich die Planung nicht lesen, steht der Eintrag dabei, an dem es liegt

## 3.18.358 (2026-12-25 22:01)
- Bilanz, Cashflow: „Bericht“ – Monats- oder Jahresbericht je Bereich als PDF: das Wichtigste, Vermögen, Geldfluss, Immobilien, was ansteht
- Bericht: Inhalt wählbar, mehrere Bereiche auf einmal, Ablage im Belegordner unter Export/Dokumente
- Bilanz: Stand eines geleerten Depots vor seinem ersten bekannten Stand als unbekannt gekennzeichnet
- Rechnungen, Schreiben: Fehlermeldung beim Ablegen ohne Dateipfad

## 3.18.357 (2026-12-25 21:51)
- Steuer: Anteile der Gesellschafter mit Datum – ein Wechsel mitten im Jahr teilt das Steuerjahr am richtigen Tag
- Bereiche: „Anteile geändert“ hebt die bisherigen Anteile mit ihrem letzten Tag auf
- Steuerberater-Paket: nennt für frühere Jahre deinen Anteil von damals
- Internetsuche: Namen der Gesellschafter gehen nie mit hinaus

## 3.18.356 (2026-12-25 21:35)
- Immobilie: neuer Reiter „Rechnung“ (statt „Soll/Ist“) – je Jahr Miete, Kosten, Zinsen je Darlehen, Abschreibung, Ergebnis, Steuer je Gesellschafter, Cashflow, Restschuld, Vermögensaufbau und Rendite auf das Eigenkapital: gebucht für vergangene Jahre, das laufende mit dem restlichen Plan, künftige aus der aktiven Kalkulation
- Immobilie: Soll/Ist je Jahr im Reiter „Rechnung“, jetzt mit allen Zeilen und der Abweichung
- Immobilie: Miete und Kosten stehen im Ist netto, wo die Umsatzsteuer der Immobilie zugeordnet ist – sonst sagt ein Hinweis, dass die Kalkulation netto rechnet
- Immobilie: Excel der Rechnung und des Soll/Ist-Vergleichs auf den Cent; was nicht bekannt ist, steht als „unbekannt“ da
- Assistent: kennt die Rechnung je Jahr einer Immobilie

## 3.18.355 (2026-12-25 21:32)
- Entwicklung: Nach einem gelösten Konflikt prüft das Veröffentlichen nur noch, was sich seit der grünen Prüfung geändert hat

## 3.18.354 (2026-12-25 21:29)
- Tests: Die Prüfung am Mac erwartet jetzt, dass Kontor eine übergroße E-Rechnung in einer PDF mit „zu groß“ ablehnt

## 3.18.353 (2026-12-25 21:25)
- Voranmeldung: Die Vorsteuer kommt bei einer E-Rechnung aus der Rechnung selbst – auf den Cent, je Zahlung anteilig, nie mehr als ausgewiesen
- Voranmeldung: Erstattungen zu einer E-Rechnung zählen im Monat, in dem das Geld kommt, Anzahlungen erst bei Zahlung
- Voranmeldung: Passt eine Zahlung nicht zu ihrer E-Rechnung, steht es dabei
- Belege: Das Rechnungsdatum einer E-Rechnung gilt ohne Klick, mit dem Vermerk „aus der E-Rechnung“

## 3.18.352 (2026-12-25 21:21)
- Mietverträge: eine eingetragene Mieterhöhung geht nicht mehr verloren, wenn kurz davor noch etwas am Vertrag geändert wurde
- Mietverträge: gleich nach einer Eingabe geschlossen und wieder geöffnet, bleibt die Eingabe erhalten

## 3.18.351 (2026-12-25 21:17)
- Planung: Parameter geordnet – Modell zuerst, Annahmen in einer Zeile, Seltenes zugeklappt
- Planung: jede Änderung speichert sich selbst, „Rückgängig“ nimmt sie nacheinander zurück
- Planung: eine Zeile je Kategorie, die Regel hinter einem Schild („Ø 12 Monate ▾“), Abweichendes umrandet

## 3.18.350 (2026-12-25 21:09)
- Einrichtung: auf jeder Seite dieselbe schmale Leiste – Schritt n von m, was dort offen ist, Zurück, Weiter
- Einrichtung: „Weiter“ speichert, liest oder übernimmt gleich, was der Schritt braucht
- Einrichtung: Die Leiste verschwindet, sobald die Einrichtung abgeschlossen oder verlassen ist

## 3.18.349 (2026-12-25 20:56)
- Schnellsuche: findet Umsätze nach Name, Zweck, Betrag („1.200“, „1200,50“) und Tag und öffnet genau diesen Umsatz; „Alle unter Umsätze & Belege“ zeigt die ganze Liste
- Schnellsuche: findet Belege nach Dateiname, Händler, Betrag und Datum und öffnet sie

## 3.18.348 (2026-12-25 20:48)
- Umsätze & Belege: Diagramm nennt das Konto, das einen Sprung auslöst („ab hier mit …“), mit Betrag

## 3.18.347 (2026-12-25 20:42)
- Nachtlauf: Die Rechen-Zufallswelten haben jetzt auch Konten, die über und unter null laufen oder genau darauf stehen, und sehr viele Bereiche – jeder Kontostand, Vermögen, Geld und Schulden je Monat nachgerechnet

## 3.18.346 (2026-12-25 20:38)
- Immobilien: Angaben der falschen Art in Kalkulation, Mietvertrag, Anlagenverzeichnis und Nebenkosten werden mit einer Meldung abgelehnt – vorher scheiterte die Anfrage mit einem Fehler, oder sie wurden so gespeichert
- Immobilien: Ein Name, der „true“ oder „false“ lautet, bleibt in der Kalkulation ein Name
- Sicherung: Enthält eine zurückgespielte Sicherung leere gelernte Muster, entsteht der Bericht trotzdem
- Nachtlauf: Auch jeder Wert jeder Angabe, die eine Seite selbst speichert (Kalkulation, Mietvertrag, Anlagenverzeichnis, Nebenkosten, Belege, Zugang, Sicherung), wird durchprobiert

## 3.18.345 (2026-12-25 20:30)
- Steuer, Immobilien & Übersicht: Seiten und Excel-Dateien, die auf unveränderten Daten beruhen, stehen beim nächsten Öffnen sofort da

## 3.18.344 (2026-12-25 20:23)
- Mieter: Zurückgebuchte Lastschriften gelten nicht mehr als bezahlt
- Mieter: Monate vor den ältesten bekannten Buchungen sind „unbekannt“ statt offen
- Mieter: Kein falscher Rückstand mehr bei Daueraufträgen mit festem Text und bei Miete, die am 20. des Vormonats kommt
- Mieter: Hat ein Zahler mehrere Verträge, zählt eine Zahlung zuerst für den genannten oder genau passenden
- Mieter: Kaution und Nebenkosten-Nachzahlung zählen nicht als Miete
- Mieter: Monatstabelle passt am iPhone ganz auf die Karte, überfällige Monate sind rot
- Entwicklung: Tests, die nebeneinander laufen, löschen sich die Demo-Ordner nicht mehr gegenseitig

## 3.18.343 (2026-12-25 20:15)
- Belege: Kontor liest E-Rechnungen – XRechnung als .xml und ZUGFeRD/Factur-X in der PDF – und zeigt sie als ordentliche Rechnung (Knopf „E-Rechnung“ am Beleg)
- Belege: Nummer, Datum, Brutto und Umsatzsteuer stehen aus den Daten der Rechnung direkt am Beleg; das Rechnungsdatum schlägt Kontor vor
- Belege: Jede Summe wird auf den Cent nachgerechnet – geht etwas nicht auf, steht es dabei und nichts daraus wird verwendet
- Belege: Weicht der sichtbare Text einer PDF von den Daten darin ab, weist Kontor darauf hin
- Belege: Das Original bleibt unverändert im Belegordner und geht mit in das Paket für den Steuerberater

## 3.18.342 (2026-12-25 20:10)
- Planung: Vorschau oben – Nettovermögen und Geldstand in einem Verlauf, Ist durchgezogen, Plan gestrichelt; tiefster Geldstand mit Monat, Ereignisse als Rauten
- KI-Assistent: kennt den tiefsten geplanten Geldstand samt Monat

## 3.18.341 (2026-12-25 20:02)
- Belege: Name, Notiz, Datum und Betrag werden beim Ändern geprüft – ein unbrauchbarer Wert machte sonst Export und Sicherung unlesbar
- Immobilien: Wird eine Kalkulation aktiviert, die inzwischen auf einem anderen Gerät gelöscht wurde, erscheint eine Meldung – vorher zählte danach keine mehr
- Nachtlauf: Die zufälligen Bearbeitungsfolgen planen jetzt auch, pflegen Belege, Mietverträge, Anlagenverzeichnis und Nebenkosten, bestätigen und verwerfen Buchungen und ändern vom iPhone aus

## 3.18.340 (2026-12-25 19:52)
- Mac-App: ⌘R lädt die Seite neu statt zu synchronisieren (dafür ⇧⌘R)
- Suchfelder: macOS und iPhone ändern Getipptes nicht mehr („xyz“ wurde „Xyz“)

## 3.18.339 (2026-12-25 19:36)
- Schnellsuche: Der Sprung zu einer Position ohne Betrag in den gezeigten Monaten blendet die leeren Zeilen ein – vorher führte er zu einer Tabelle ohne sie
- Schnellsuche: Vor dem Verbinden mit MoneyMoney markiert sie bei Einstellungen, die es noch nicht gibt (z. B. Briefkopf), was die Seite stattdessen sagt
- Assistent: Beim Öffnen und Schließen bleibt die Seite daneben an ihrer Stelle – sie rutschte nach oben, solange die Diagramme neu gezeichnet wurden

## 3.18.338 (2026-12-25 19:33)
- Fristen & Termine: „In Kalender…“ sichert die Termine als Kalenderdatei (.ics) – ohne Namen und Beträge oder mit; erneut geöffnet entsteht nichts doppelt

## 3.18.337 (2026-12-25 19:26)
- Investitionen: „Erste Jahre“ ohne Seitwärtsscrollen, bei wenig Platz zwei Zeilen je Jahr (iPhone drei)

## 3.18.336 (2026-12-25 19:21)
- Beteiligungen: Firmenwert je Gesellschaft nach wählbarem Verfahren – Stand des Bereichs (wie bisher), Substanzwert mit deinen Marktwerten oder EBITDA × Vielfaches minus Schulden plus Geld (Konten & Regeln → Buchungsregeln)
- Beteiligungen: Bereinigungen je Gesellschaft (Geschäftsführergehalt, Einmaliges) mit Betrag, Zeitraum und Grund – daraus das bereinigte EBITDA, vorerst aus dem Cashflow
- Beteiligungen: „Herleitung“ zeigt jeden Schritt bis zu deinem Anteil, auch über mehrere Gesellschaften – fehlt etwas, steht „Wert unbekannt“ mit dem Grund da und es wird nichts gebucht
- KI-Assistent: Nennt Verfahren, Wert und Herleitung einer Beteiligung
- Demo: Die UG ist nach EBITDA bewertet

## 3.18.335 (2026-12-25 19:12)
- Auto-Buchungen: am iPhone zwei Zeilen je Buchung, Text ganz lesbar
- Auto-Buchungen: viele fast gleiche Raten eines Darlehens in einer Zeile, aufklappbar, zusammen aus- und abwählbar

## 3.18.334 (2026-12-25 19:03)
- Einrichtung: der nächste nötige Schritt groß oben, mit Fortschritt; Optionales getrennt darunter
- Einrichtung: abschließen nennt, was noch fehlt, als Links
- Einrichtung: Stand jedes Schritts immer wie „Einrichtung prüfen“, Funde direkt am Schritt
- Einrichtung: fertig eingerichtet zeigt sie nur, was neu dazugekommen ist

## 3.18.333 (2026-12-25 18:55)
- Entwicklung: Nach fremden Versionen dauert das Nachprüfen nur noch wenige Minuten statt gut zehn

## 3.18.332 (2026-12-25 18:52)
- Dauerrechnung: Mit Umsatzsteuer ist die PDF jetzt zugleich eine E-Rechnung (ZUGFeRD nach EN 16931), wie sie gegenüber Firmen ab 2027 schrittweise Pflicht wird – dem Mieter die Datei selbst schicken, keinen Ausdruck
- Dauerrechnung: Fehlt etwas für die E-Rechnung, etwa Postleitzahl und Ort in der Anschrift des Mieters, steht es vor dem Erstellen am Vertrag
- Bilanz: Auf der Betragsachse der Grafiken vergrößert oder verkleinert das Mausrad jetzt den Wertebereich, Ziehen verschiebt ihn – am iPhone verschiebt ein Finger, ein zweiter dazu zoomt

## 3.18.331 (2026-12-25 18:44)
- Umsätze & Belege: Der Export nach Excel ist bei vielen Umsätzen fast doppelt so schnell fertig

## 3.18.330 (2026-12-25 18:42)
- Umsätze & Belege: ⌘Z nimmt Getipptes im Suchfeld auch zurück, wenn schon danach gesucht wurde

## 3.18.329 (2026-12-25 18:35)
- Tests: Die Prüfung der Seite neben dem Assistenten wartet, bis die Diagramme in der neuen Breite stehen – an Kontor ändert sich nichts

## 3.18.328 (2026-12-25 18:33)
- Umsätze & Belege: Spalten so breit wie ihr Inhalt, Konten und Namen ganz lesbar
- Umsätze & Belege: Kategorien von vorn gekürzt („… › Hausgeld“)
- Umsätze & Belege: am iPhone zwei Zeilen je Umsatz, nichts mehr außerhalb des Bildes

## 3.18.327 (2026-12-25 18:20)
- Umsatzsteuer: Bei Soll-Versteuerung zählt die Miete aus dem Mietvertrag in ihrem Monat – auch wenn sie noch nicht gezahlt ist; Ist-Versteuerung unverändert
- Umsatzsteuer: Je Mieter Soll, gezahlt und Differenz, mit Sprung zum Mietvertrag
- Umsatzsteuer: Ausgefallene Miete als Vorschlag (Kennzahl 50) – erst nach deinem Klick, zurücknehmbar; zahlt der Mieter doch, zählt es von selbst wieder
- Umsatzsteuer: Weicht ein schon abgegebener Zeitraum vom Mietvertrag ab, steht er auf „geändert“ mit dem Grund
- Umsatzsteuer: Miete ohne Mietvertrag oder ohne Zahler zählt wie bisher nach der Zahlung, mit Hinweis
- Konten & Regeln: Steuer – „ab“ Monat beim Wechsel von Ist- zu Soll-Versteuerung
- Mieter: Mietstufe mit „Vereinbart“ für rückwirkend geänderte Miete
- Mieter: Schnell nacheinander geänderte Felder eines Mietvertrags überholen sich beim Speichern nicht mehr – vorher konnte ein alter Wert zurückkommen

## 3.18.326 (2026-12-25 17:55)
- Entwicklung: Zwischenstände eines Chats liegen auf GitHub und gehen nicht mehr verloren, wenn das Nutzungslimit erreicht ist
- Entwicklung: Arbeiten viele Chats gleichzeitig, kommen Änderungen schneller bei dir an – nach fremden Versionen wird nur noch kurz nachgeprüft, ob beides zusammenpasst

## 3.18.325 (2026-12-25 17:33)
- Übersicht: Rechtsklick auf die Karte „Offen“ und die nächsten Termine erklärt sie wieder

## 3.18.324 (2026-12-25 17:18)
- Tempo: Nach einer neuen Buchung, Zuordnung oder Einstellung rechnet Kontor bei großen Datenmengen zwei- bis viermal so schnell neu, gleiche Zahlen
- Entwicklung: Werkzeug, das jede Antwort vor und nach einer Tempo-Änderung vergleicht

## 3.18.323 (2026-12-25 17:04)
- Schnellsuche: Geöffnet, während eine Seite noch aufgeht, schließt sie sich nicht mehr von selbst

## 3.18.322 (2026-12-25 16:55)
- Entwicklung: Tests der Fristen und der Mac-App unabhängig vom Tag und vom Tempo des Rechners

## 3.18.321 (2026-12-25 16:49)
- KI-Assistent: kennt die Fristen & Termine – „Was steht nächsten Monat an?“, „Wann endet der Mietvertrag im Parkweg?“

## 3.18.320 (2026-12-25 16:26)
- Fristen & Termine: neue Seite mit allen Fristen der nächsten zwölf Monate, nach Monat, Überfälliges oben – über „Nächste Termine“ in der Übersicht
- Fristen & Termine: eigene Termine (auf Wunsch jährlich, je Bereich oder Investition), Abhaken, wo Kontor es nicht selbst erkennt
- Konten & Regeln → Steuer: wer die Steuererklärungen je Bereich abgibt – danach die gesetzliche Frist mit und ohne Berater
- Übersicht: Kachel „Nächste Termine“ unter „Offen“, ohne Wiederholung

## 3.18.319 (2026-12-25 16:08)
- Bedienung: Nach dem Umlegen eines Schalters mit der Leertaste bleibt der Fokus auf ihm – vorher begann Tab wieder oben auf der Seite
- Bedienung: Mit Tab verschwindet nichts mehr hinter der Leiste mit „Speichern“ am unteren Rand
- Prüfungen: Auf GitHubs Mac wird die Mac-App selbst bedient – jeder Menüpunkt, jedes Tastenkürzel, Kopieren und Einsetzen, Scrollen

## 3.18.318 (2026-12-25 15:45)
- Bilanz: Ohne Konten hält Tab nicht mehr an einem leeren Diagrammtitel

## 3.18.317 (2026-12-25 15:31)
- Schnellsuche: neu – Feld in der Seitenleiste oder ⇧⌘K, am iPhone oben im Menü
- Schnellsuche: findet Seiten, Einstellungen, Regeln, Bereiche, Konten, Investitionen, Mieter, Kategorien, Cashflow-Positionen, Dokumente und Hilfe, springt hin und markiert die Stelle
- Schnellsuche: verzeiht Tippfehler, zeigt zuletzt Geöffnetes, letzter Eintrag fragt den Assistenten

## 3.18.316 (2026-12-25 15:16)
- Bilanz: Das Auge für ausgeblendete Zeilen lässt sich mit der Tastatur erreichen und zeigt den Fokus

## 3.18.315 (2026-12-25 14:53)
- Kategorisieren: Auffällig rechnet bei Gegenparteien mit Tausenden Umsätzen viel schneller, gleiches Ergebnis
- Entwicklung: Messwelt mit bis zu 300.000 Umsätzen, Messwerkzeug und ein Test, der zu schnell wachsenden Rechenaufwand findet

## 3.18.314 (2026-12-25 14:34)
- Bedienung: Was per Tastatur den Fokus hat, ist überall deutlich umrandet – auch Schalter, Diagramme, Filter und Tabellenzellen, hell und dunkel, in jedem Farbschema
- Bedienung: Mit Tab angesprungene Felder rutschen nicht mehr unter Titelleiste, Tabellenkopf oder Namensspalte
- Bedienung: Jede Frage bestätigt Enter und schließt Esc; danach steht der Fokus wieder dort, wo er war – auch nach Seitenleiste und Kontextmenü
- Bedienung: Geschlossene Seitenleisten sind mit Tab nicht mehr erreichbar
- Bedienung: „Bewegung reduzieren“ des Geräts gilt für alle Übergänge

## 3.18.313 (2026-12-25 14:16)
- Mieter: Nennt eine Zahlung einen Monat, der noch kommt („Miete Januar“ am 28. Dezember), bleibt sie als Guthaben für ihn – bisher füllte sie den ältesten offenen Monat und sprang erst zum Monatsbeginn um
- Mieter: Ein Dauerauftrag, der immer denselben Monat ohne Jahr nennt, zahlt jeden Monat – die letzten Zahlungen des Jahres galten sonst ab Januar für den Januar
- Mieter: Der Hinweis „Rückstand“ nennt nur noch, was nach dem Fälligkeitstag offen ist, nicht den noch nicht fälligen Monat dazu

## 3.18.312 (2026-12-25 13:43)
- Auto-Buchungen: Bucht Kontor von selbst, aktualisiert sich die geöffnete Seite sofort – nicht erst, wenn die Auswertung neu gerechnet ist
- Seiten: Neue Zahlen gehen nicht mehr verloren, wenn gerade die Seitenleiste offen war oder du in ein Zahlen- oder Datumsfeld getippt hast – sie erscheinen gleich danach

## 3.18.311 (2026-12-25 13:28)
- Seiten: Aufgeklapptes bleibt offen, wenn sich die Seite im Hintergrund aktualisiert – z. B. „Änderungen“ des KI-Assistenten, umgelegte Buchungen der Nebenkosten, Monate eines Mietvertrags
- Entwicklung: Nachtlauf – eigener Job für Mieten um den Jahreswechsel

## 3.18.310 (2026-12-25 06:10)
- Steuer: Die Umsatzsteuer-Voranmeldung und die Hinweise dazu unter „Offen“ rechnen bei vielen Umsätzen mehrfach schneller, mit denselben Zahlen

## 3.18.309 (2026-12-25 05:47)
- Übersicht: Unter „Offen“ weist Kontor von selbst auf fällige, überfällige und nach der Abgabe geänderte Umsatzsteuer-Voranmeldungen hin, auf Zinsbindungen, die in den nächsten zwölf Monaten enden, und wenn die Zahlungsmittel laut Planung unter null fallen
- Einstellungen: Unter Allgemein schaltest du jeden dieser Hinweise einzeln aus

## 3.18.308 (2026-12-25 04:57)
- Planung: Benennst du ein Konto oder eine Kategorie in MoneyMoney um – oder in Kontor einen Bereich oder eine Immobilie –, bleiben Regeln, eigene Werte, Darlehensangaben und Wertentwicklung dabei; bisher gingen sie still verloren

## 3.18.307 (2026-12-25 03:45)
- Buchung von Hand: Ist MoneyMoney geschlossen oder gesperrt, wartet die Buchung und wird genau einmal angelegt, sobald es wieder läuft; sie steht als „ausstehend“ über der Liste und lässt sich bis dahin verwerfen
- Buchung von Hand: Steht dieselbe inzwischen in MoneyMoney oder gibt es Konto oder Kategorie dort nicht mehr, bucht Kontor nicht und sagt warum – auch auf der Übersicht unter Offen
- Buchung von Hand: Antwortet MoneyMoney nicht klar, steht die Buchung als „zu prüfen“ da; gibst du sie danach neu ein und sie war doch angelegt, bucht Kontor nicht still ein zweites Mal

## 3.18.306 (2026-12-25 02:24)
- Knöpfe zum Halten: zu früh losgelassen bewirkt auch dann nichts, wenn der Mac so ausgelastet ist, dass das Loslassen spät ankommt

## 3.18.305 (2026-12-25 01:55)
- Planung: Rendite und Wertentwicklung in % p.a. ergeben nach zwölf Monaten genau diesen Satz (vorher wurden aus 6 % rund 6,17 %)

## 3.18.304 (2026-12-25 01:27)
- Auto-Buchungen: Nach „Heute buchen“ oder dem Freigeben wartet kein einzelner Cent mehr nach
- Knöpfe zum Halten: lang genug gehalten gilt auch, wenn der Mac gerade beschäftigt ist oder die Seite sich im Hintergrund aktualisiert; zu früh losgelassen bewirkt nie etwas
- Cashflow: Die angeklickte Zelle bleibt umrandet, solange ihr Seitenfenster offen ist – auch wenn sich die Fenstergröße ändert
- Entwicklung: Nachtlauf – gefundene Fälle fest aufgenommen, drei Prüfungen berichtigt (Zeile beim Einlesen, Suchoptionen unter offenem Filter, Demo auf langsamem Rechner)

## 3.18.303 (2026-12-24 16:08)
- Steuer: Anlage FE-V-Objekt 2025 – alle Zeilen und Kennzahlen am amtlichen Vordruck geprüft, kein „ungeprüft“ mehr
- Steuer: Vorsteuer steht dort wie im Vordruck unter dem Überschuss

## 3.18.302 (2026-12-24 15:52)
- Steuer: Neuer Reiter „Anlage V“ – je Objekt jede Zeile des Formulars mit Betrag, ein Klick kopiert ihn für ELSTER
- Steuer: Miete nach Mietvertrag in Miete, Umlagen und Umsatzsteuer aufgeteilt; Zeile je Kategorie änderbar
- Steuer: Vermögensverwaltende Gesellschaft ab 2025 mit Anlage FE-V-Objekt und Anteil je Gesellschafter
- Steuer: Hausgeld – Erhaltungsrücklage erst abgezogen, wenn sie ausgegeben wird (Beträge aus der Jahresabrechnung je Objekt und Jahr)
- Steuer: Paket für den Steuerberater mit Anlage V, Mietverträgen, Nebenkostenabrechnungen und den Dokumenten dazu
- Steuer: Abschreibung aus einer Kalkulation zählt nur noch im Bereich der Immobilie
- Kategorisieren: Seitenfenster einer Gruppe mit nur einem Umsatz bleibt nach dem zweiten Klick zu, auch wenn der Dienst langsam antwortet

## 3.18.301 (2026-12-24 15:17)
- Anmeldung: Sperren während der Anmeldung lädt die Seite nicht mehr neu, auch vom iPhone mit offener Face-ID-Frage; die gewählte Sprache bleibt
- Anmeldung: kein „Nicht angemeldet.“ mehr nach Sperren während des Ladens

## 3.18.300 (2026-12-24 14:09)
- Entwicklung: Nachtlauf – Prüfung der Abschreibung reicht bis zum Ende auch bei 1 % im Jahr, drei gefundene Fälle fest aufgenommen

## 3.18.299 (2026-12-24 01:13)
- Immobilien: Abschreibung nach einer Erstattung, die höher ist als der Restwert – Restbuchwert nie negativ, nie mehr abgeschrieben als gezahlt
- Immobilien: Verkaufskosten in gleicher Höhe wie eine Wertanpassung zählen nicht mehr als Einzahlung ins Konto der Immobilie – Verkaufserlös stimmt
- Immobilien: Reiter Dokumente mit Überschrift und „?“ statt Erklärtext
- Kategorisieren: Vorschläge berücksichtigen sofort neu erkannte Umbuchungen
- KI-Assistent: Endet eine Antwort, während du ein anderes Gespräch öffnest, führt der Hinweis zum richtigen Gespräch
- Entwicklung: Nachtlauf – gefundene Fälle fest aufgenommen, drei Prüfungen berichtigt (Abschreibung nach Erstattung, Vorschläge ohne Vorbild, Start des Modells)

## 3.18.298 (2026-12-22 18:27)
- Immobilien: Mieterhöhung nach Index als Schreiben an den Mieter – PDF im Belegordner, an der Immobilie verknüpft
- Immobilien: Am Vertrag und unter „Offen“ steht, bis wann das Schreiben zugehen muss; „Schon mitgeteilt“ vermerkt es ohne Schreiben
- Immobilien: Wohnung immer nach § 557b BGB (übernächster Monat, ein Jahr unverändert); nach neu vereinbarter Miete erst den Basismonat verschieben
- Immobilien: kein falsches „VPI unbekannt“ mehr nach dem Eintragen einer Indexstufe

## 3.18.297 (2026-12-22 17:50)
- Immobilien: Reiter Nebenkosten – Betriebskostenabrechnung je Immobilie, Jahr und Mieter aus den Kategorien (Umlage je Kategorie nach § 2 BetrKV) und eingetragenen Kosten (WEG-Abrechnung, Ablesedienst)
- Immobilien: Schlüssel Fläche, Einheiten, Personen (nach Tagen), Verbrauch mit Grundkostenanteil, direkt; Leerstand sowie Verwaltung und Instandhaltung bei Wohnungen trägt der Eigentümer
- Immobilien: Vorauszahlungen aus Soll/Ist (Teilzahlung zuerst auf die Vorauszahlung), Umsatzsteuer bei Option, Nachzahlung oder Guthaben, § 35a bei Wohnungen
- Immobilien: neue Vorauszahlung als Vorschlag in den Mietvertrag; Frist als Hinweis, fällige Abrechnungen am Reiter und unter Offen
- Dokumente: Betriebskostenabrechnung als Brief im Briefkopf, mit Umsatzsteuer die Vorauszahlungen netto und ihre Steuer getrennt abgezogen; erstellt per Halten

## 3.18.296 (2026-12-22 17:44)
- Tests: ein wackelnder Seitentest (Sperren nach dem Sprachwechsel) läuft stabil

## 3.18.295 (2026-12-22 17:17)
- Steuer: Umsatzsteuer-Voranmeldung mit Zeile und Feldname des Formulars je Jahr, Link zu ELSTER
- Steuer: Kopieren in der Reihenfolge des Formulars
- Steuer: Grundstückskauf mit Option (§ 13b), Berichtigung (§ 17), Sondervorauszahlung
- Umsätze & Belege: Umsatzsteuer je Zahlung wählbar, gilt auch fürs Anlagenverzeichnis

## 3.18.294 (2026-12-22 15:05)
- Immobilien: Reiter Abschreibung – Anlagenverzeichnis je Immobilie aus ihren Buchungen (Gebäude, Grund und Boden, Inventar, GWG)
- Immobilien: Art jeder Buchung änderbar und aufteilbar (z. B. Notar: Kaufvertrag / Grundschuld) – nur in Kontor, MoneyMoney bleibt unverändert
- Immobilien: AfA-Satz nach Fertigstellung, Restnutzungsdauer, degressiv 5 % (§ 7 Abs. 5a), monatsgenau bis Verkauf; nachträgliche Kosten ab Jahresbeginn
- Immobilien: anschaffungsnahe Herstellungskosten (15-%-Grenze) als Hinweis, Übernahme per Halten; Erhaltungsaufwand auf 2–5 Jahre (§ 82b)
- Immobilien: Hinweise zu unklarer Art, fehlendem Gebäudeanteil, Abweichung zur Kalkulation – auch unter Offen
- Steuer: AfA aus dem Anlagenverzeichnis statt Kalkulation; Kaufpreise und spätere Herstellungskosten zählen; Teile „sofort abziehbar“
- Steuer: Steuerberater-Paket mit Blatt Anlagenverzeichnis

## 3.18.293 (2026-12-22 14:45)
- Bereiche: Briefkopf mit Logo, Farbe, Ort und Grußformel; Bankverbindung aus einem Konto in MoneyMoney
- Dokumente: Briefvorlage nach DIN 5008 mit der Schrift des Macs eingebettet; „Muster ansehen“ zeigt den Briefkopf
- Immobilien: Dauerrechnung im neuen Briefkopf, abgelegt im Belegordner unter Export/Dokumente

## 3.18.292 (2026-12-22 12:30)
- Entwicklung: Seiten-Test der Dauerrechnung startet den Browser vor dem Umstellen von HOME

## 3.18.291 (2026-12-22 01:41)
- Entwicklung: versehentlich mitveröffentlichte Kopie von service.py aus 3.18.290 entfernt; ein Test hält solche Reste fern

## 3.18.290 (2026-12-22 01:30)
- Nutzer 2026-12-21: Immobilienverwaltung – Dauermietrechnung (Briefkopf je Gesellschaft, § 14 UStG, neu bei Index/Staffel/geänderten Beträgen)

## 3.18.289 (2026-12-22 00:03)
- Nutzer 2026-12-21: Immobilienverwaltung – VPI von selbst aktuell, sobald ein Mietvertrag einem Index folgt

## 3.18.288 (2026-12-21 23:32)
- Nutzer 2026-12-21: Immobilienverwaltung – Mietverträge (Mieter, Mietstufen, Soll/Ist, Index- und Staffelhinweise)

## 3.18.287 (2026-12-21 22:25)
- Entwicklung: Prüfung auf GitHub wieder grün (Tooltips unter Konten ohne Investition)

## 3.18.286 (2026-12-21 21:07)
- Entwicklung: Plan Immobilienverwaltung im Fahrplan

## 3.18.285 (2026-12-21 21:05)
- Entwicklung: Nachtlauf wieder grün (Klickpfade, Angriffe)

## 3.18.284 (2026-12-21 20:57)
- Nutzer 2026-12-21: Investitionen einrichten

## 3.18.283 (2026-12-21 18:51)
- Einrichtung: Schritt „Immobilien“ heißt „Investitionen“ wie die Seite
- Einrichtung: Investitionen gilt auch mit Beteiligung oder anderer Anlage als eingerichtet

## 3.18.282 (2026-12-21 16:40)
- Buchungsregeln: Beteiligung mit monatlicher Buchung – „Heute buchen“ bucht einmalig den heutigen Wert

## 3.18.281 (2026-12-21 15:22)
- KI-Assistent: Fragen auf der Seite einer Investition oder Beteiligung lesen die Seite mit
- KI-Assistent: Bezüge von dort bleiben im gespeicherten Chat
- Entwicklung: Klickpfade – die Fälle der Nacht von 3.18.278 bei jedem Push

## 3.18.280 (2026-12-21 14:58)
- Kategorisieren: Gegenpartei mit nur einem Umsatz – Klick auf ihre Zeile zeigt ihn im Seitenfenster (Offen und Auffällig)

## 3.18.279 (2026-12-21 14:36)
- KI-Assistent: Bezug auf eine Investition oder Beteiligung führt wieder zu ihrer Seite
- KI-Assistent: Bezug auf einen Umsatz öffnet die Liste dort, wo er gemacht wurde, und markiert ihn
- Immobilien: Anschlusstilgung 0 % rechnet nur den Zins, ohne Rundungstilgung
- Entwicklung: Nachtlauf – Klickpfade und Regelwelten prüfen wieder richtig

## 3.18.278 (2026-12-20 03:12)
- Entwicklung: Klickpfade lassen einen markierten Link los, wenn die Seite inzwischen neu gezeichnet wurde (ein Buchen im Hintergrund), statt an ihm zu scheitern.

## 3.18.277 (2026-12-20 03:11)
- Umsätze: Weit unten in einer langen Liste bleiben die Zeilen im Blick gezeichnet und an ihrem Platz, wenn die Liste schmaler oder breiter wird (Seitenleiste, Fenster) – vorher konnte die Ansicht leer bleiben.

## 3.18.276 (2026-12-20 02:38)
- Entwicklung: Tests – „Rückgängig“ unter Eingetragen erst, wenn alles eingetragen ist

## 3.18.275 (2026-12-20 02:24)
- Entwicklung: Nachtlauf – Klickpfade schließen ein offenes Filterfenster, bevor sie Zeilen anhaken

## 3.18.274 (2026-12-20 02:23)
- Oberfläche: Meldungen unten im Fenster fangen keine Klicks mehr ab – am iPhone verdeckten sie sonst einige Sekunden den nächsten „Zuordnen“-Knopf

## 3.18.273 (2026-12-20 02:07)
- Entwicklung: Nachtlauf – Klickpfade öffnen eine Antwort, die vor „Verläufe“ fertig war, dort wie gespeichert

## 3.18.272 (2026-12-20 02:00)
- Entwicklung: Nachtlauf – Klickpfade halten einen Knopf erst, wenn er stillsteht

## 3.18.271 (2026-12-20 01:56)
- Gegenbuchungsregel: Konten in Safari nicht mehr fälschlich angehakt, nachdem eine andere Regel mit diesem Konto entfernt wurde

## 3.18.270 (2026-12-20 01:22)
- Entwicklung: Nachtlauf – Klickpfade drehen den Chat über ihm selbst ans Ende, so oft wie nötig

## 3.18.269 (2026-12-20 01:17)
- Konten & Regeln → Steuer: „Umsatzsteuer je Kategorie“ steht neben dem Hinweis in einer Zeile
- Seitenende: kein zusätzlicher Rand unter einer aufgeklappten Tabelle am Ende (z. B. Cashflow-Positionen → Zugeordnet)
- Kategorisieren: ein neuer Bericht während des Zuordnens lädt die Liste nur neu, wenn er Umbuchungen anders paart
- Entwicklung: Nachtlauf – Klickpfade vergleichen nach „Neue Investition“ nicht mehr mit dem Stand davor

## 3.18.268 (2026-12-20 00:14)
- iPhone: Menü bleibt offen, wenn die Seite dahinter im Hintergrund neu gezeichnet wird
- Kategorisieren: Zähler folgen dem Dienst, wenn der Bericht nach dem Zuordnen eine Umbuchung neu paart
- Entwicklung: Nachtlauf – Klickpfade prüfen nach Nebenschritten, ohne Zähler in Klammern, nach Halten und Zuordnen richtig; Belegtest räumt je Fall auf; Lagebild zählt eine Korrektur erst nach Ende des Nachtlaufs

## 3.18.267 (2026-12-19 23:08)
- Kategorisieren: Ausrutscher einer Gegenpartei (einmal andere Kategorie) zählt nicht für ihre Wörter

## 3.18.266 (2026-12-19 23:00)
- Kontenspiegel: Überweisung, die das Konto nennt, vor fremder Zahlung gleichen Betrags ohne IBAN
- Entwicklung: Nachtlauf – Gutschriften-Test prüft auch, welche Buchung das andere Konto nennt

## 3.18.265 (2026-12-19 15:33)
- Cashflow-Positionen: letzte 12 Monate getrennt – Einnahmen (+) über Ausgaben
- Cashflow-Positionen: Klick auf Einnahmen bzw. Ausgaben zeigt nur diese Umsätze

## 3.18.264 (2026-12-19 15:08)
- Kategorien: „Kaufpreis & Investitionen“ – Kaufpreis, Modernisierung und Ausbau in einer Kategorie; Kontor erkennt auch „Investitionen“ unter dem Ast einer Immobilie
- Kategorien: Kauf- und Verkaufsnebenkosten nur noch empfohlen – in derselben Kategorie zählen sie genauso zum Einstand
- Kategorien: Spalte Bedarf am iPhone umbrechend – „Bei dir“ bricht nicht mehr mitten im Wort

## 3.18.263 (2026-12-19 14:49)
- Umsätze & Belege: Suche mit Klammern, Und vor Oder, entweder oder (^, genau eins); Bedingung hinzufügen mit „entweder oder“

## 3.18.262 (2026-12-19 14:26)
- Cashflow: Darlehensrate, die die Bank in Teilen gutschreibt (Tilgung + Zinsen), wird selbst erkannt – nicht mehr unter Unklar
- Kategorien: Tilgung und Zinsen „nur ohne Konto“ statt „nötig“; Hinweis: Annuität nie kategorisieren, Darlehenskonto teilt selbst

## 3.18.261 (2026-12-18 23:08)
- Entwicklung: Fahrplan – Entscheidungen zu Kategoriefilter, Zeitraum und Oder-Suche festgehalten

## 3.18.260 (2026-12-18 23:07)
- Umsätze & Belege: Bedingung hinzufügen auch mit „oder“ (name:rewe | name:edeka)

## 3.18.259 (2026-12-18 22:52)
- Cashflow: Sparen per Überweisung auf ein eigenes Anlagekonto mit Buchungen (z. B. altes Depot) zählt als Einzahlung dort statt „ohne Gegenbuchung“ unter Unklar
- Cashflow: IBAN der Zahlung geht vor Zielkonto der Kategorie und Wahl je Empfänger

## 3.18.258 (2026-12-18 22:46)
- Umsätze & Belege: Zeitraum-Vorauswahl in zwei Zeilen – Alle, 12M, die letzten sechs Jahre

## 3.18.257 (2026-12-18 22:35)
- Umsätze & Belege: Kategoriefilter zeigt lange Kategorien ganz – Liste unter dem Feld, Wörter grenzen ein, ↓/Enter wählt

## 3.18.256 (2026-12-18 22:01)
- Entwicklung: Browser-Tests warten nur noch mit Funktionen (CSP)

## 3.18.255 (2026-12-18 20:29)
- Umsätze & Belege: Suchoptionen über den Knopf rechts im Suchfeld – nur in bestimmten Feldern suchen (Name, Verwendungszweck, Umsatzart, Kommentar, Kategorie, Konto, IBAN & Referenzen, Betrag, Datum), „Ein Wort genügt“, „Nur ganze Wörter“, „Alles außer Treffern“; „Bedingung hinzufügen“ setzt Feld und Text in die Suche, so lassen sich Bedingungen kombinieren (name:rewe -zweck:pfand betrag:>100 datum:03.2026)
- Umsätze & Belege: die Suche findet auch das Buchungsdatum (Tag oder Monat), Umlaute dürfen fehlen (Mueller = Müller)
- Umsätze & Belege: „Nach diesem Namen suchen“ sucht nur in Namen

## 3.18.254 (2026-12-18 20:03)
- KI-Assistent: schreiben, während er antwortet – fließt in die laufende Antwort ein oder kommt als nächste Frage

## 3.18.253 (2026-12-18 19:42)
- Steuer: Paket für den Steuerberater – Buchungen nach Gruppen, Rechnungen und Unterlagen wählbar, Excel-Übersicht und nummerierte Belege als ZIP
- Steuer: privat zählen auch Zahlungen eines verknüpften Objekt-Asts

## 3.18.252 (2026-12-18 19:14)
- Einstellungen: gewählte Sprache, Bereiche beim Kategorisieren, Abrufart und Quelle der Kontostände bleiben erhalten, wenn gleichzeitig ein Abgleich speichert
- Entwicklung: fix ci – Anmeldung am zweiten Gerät nach dem Sperren

## 3.18.251 (2026-12-18 18:55)
- Auto-Buchungen: „Von Kontor angelegt“ direkt unter den Buchungen, darunter aufklappbar „Nicht gebucht“
- Auto-Buchungen: Rechenwege und Verlauf entfernt
- KI-Assistent: drei Punkte in der Seitenleiste enger

## 3.18.250 (2026-12-18 18:44)
- Steuer: vermögensverwaltende GbR – Steuerberater, Gründung, Kontoführung außerhalb der Äste als Vermietung (allgemein)
- Konten & Regeln: Empfohlene Kategorien – je Immobilie ein Ast, GbR-weites außerhalb, Finanzierungskosten der Grundschuld

## 3.18.249 (2026-12-18 18:11)
- Steuer: Umsatzsteuer-Voranmeldung je Monat oder Quartal mit Werten je ELSTER-Kennzahl zum Kopieren, Frist und Stand
- Konten & Regeln: Voranmeldung je Bereich und Umsatzsteuer je Kategorie (Einnahme/Ausgabe, Satz)

## 3.18.248 (2026-12-18 17:50)
- KI-Assistent: ✦ oben rechts pulsiert sanft statt drei Punkte, solange er arbeitet – nur bei geschlossenem Fenster

## 3.18.247 (2026-12-18 17:27)
- Investitionen: Immobilie wie ein Depot – Verkauf und Verkaufskosten als eigene Zeilen (nie Miete oder laufende Kosten), Vorfälligkeitsentschädigung als Zinsen
- Investitionen: was eine Zahlung ist, nur aus den Ebenen unter dem verknüpften Ast – darüber frei (Name der GbR, Immobilien)
- Investitionen: Umsatzsteuer als eigene Zeile; Umsatzsteuer der ganzen GbR als Hinweis unter jeder Immobilie mit Erträgen
- Steuer: Vermietung aus dem verknüpften Ast, wo immer er steht; Verkauf und Tilgung weder Einnahme noch Ausgabe; verknüpfte Darlehen von selbst als Schuldzinsen
- Konten & Regeln: Empfohlene Kategorien mit Verkaufskosten

## 3.18.246 (2026-12-18 17:00)
- Entwicklung: Browser-Tests des Assistenten warten, bis er bereit ist

## 3.18.245 (2026-12-18 16:39)
- Umsätze & Belege: Suchfeld verliert beim Tippen keine Buchstaben mehr, laufende Suche wird verworfen

## 3.18.244 (2026-12-18 16:28)
- Cashflow: „Plan“ standardmäßig aus, bleibt wie zuletzt geschaltet
- Bilanz: „Plan“ der großen Grafik standardmäßig aus, bleibt wie zuletzt geschaltet (nicht mehr Teil der gespeicherten Ansicht)

## 3.18.243 (2026-12-18 16:15)
- Steuer: Rechnungen ohne Rechnungsdatum mit Vorschlag aus dem Beleg
- Belege: Belegart Rechnung/Unterlage und Rechnungsdatum im Seitenfenster

## 3.18.242 (2026-12-18 16:02)
- Investitionen: „Neue Investition“ öffnet sofort, Name auf der Seite markiert statt im Fenster
- Seiten: Neuberechnung im Hintergrund nimmt nichts mehr, was gerade getippt wird

## 3.18.241 (2026-12-18 15:53)
- Kategorisieren: Klick auf einen Umsatz unter Auffällig und Offen öffnet die Detailansicht

## 3.18.240 (2026-12-18 15:36)
- Entwicklung: Tests auf GitHub wieder grün

## 3.18.239 (2026-12-18 15:22)
- KI-Assistent: wieder geöffnete Unterhaltungen nennen bei den Gedanken wieder ihre Token
- KI-Assistent: Tokenzahl während der Antwort genau (zusammen abgeholte Token zählten nur einmal)

## 3.18.238 (2026-12-18 15:04)
- Cashflow: Tilgung, die nur gegen belastete Zinsen steht, anklickbar (zeigt die Zinsbuchung)
- Investitionen: Immobilie mit Steuer (gerechnet), Ergebnis und Rendite p. a. nach Steuern

## 3.18.237 (2026-12-18 14:35)
- Entwicklung: Nachtlauf – Klickpfad der Regelseite in einem niedrigen Fenster

## 3.18.236 (2026-12-18 14:32)
- Entwicklung: Test der Umschalter misst die neue Wahl erst nach dem Wechsel

## 3.18.235 (2026-12-18 14:21)
- Steuer: Jahreswechsel (10-Tage-Regel) – Miete, Zinsen, Beiträge vom 22.12. bis 10.01. mit Vorschlag fürs richtige Jahr; Wahl je Zahlung oder „auch künftig“

## 3.18.234 (2026-12-18 14:10)
- Entwicklung: Test der gleitenden Auswahl ohne Rundungsfehler

## 3.18.233 (2026-12-18 13:25)
- Oberfläche: Seiten erscheinen sofort, ohne Einblenden
- Oberfläche: Rechtsklick-Menü am Mac sofort wie in macOS

## 3.18.232 (2026-12-18 13:13)
- Auto-Buchungen: Freigeben gedrückt halten statt Rückfrage
- Umsätze & Belege: In MoneyMoney buchen und Kategorie zuweisen gedrückt halten; Währung am Betrag
- Kategorisieren: Wahrscheinliche übernehmen, Meine eintragen und Rückgängig gedrückt halten
- KI-Assistent: Karte, die bucht oder Kategorien einträgt, gedrückt halten
- Oberfläche: Segment-Knöpfe gleiten, Schalter federn, Menü öffnet am Zeiger

## 3.18.231 (2026-12-18 03:35)
- Buchungsregeln: Kontenspiegel zuklappbar wie Darlehen und Gegenbuchungen, mit Kategorie

## 3.18.230 (2026-12-18 03:23)
- Umsätze & Belege: die Kontoauswahl im Filter zeigt zusammengefasste Konten als eines – mit den Umsätzen aller und dem gemeinsamen Saldo; die Kontenliste links bleibt wie in MoneyMoney
- Übersicht: zusammengefasste Konten im Infofenster der Vermögensblöcke als eines

## 3.18.229 (2026-12-18 03:04)
- Buchungsregeln: im Seitenfenster „… gebucht“ oben „In Umsätze & Belege öffnen“ – genau diese Buchungen als Filter

## 3.18.228 (2026-12-18 02:33)
- Cashflow: zusammengefasste Konten als eine Zeile mit der Summe, aufklappbar – auch in Grafiken und Excel-Export
- Planung: zusammengefasste Konten als eine Zeile, Planregeln bleiben je Konto (aufgeklappt); „Von“/„Nach“ geplanter Ereignisse zeigt sie als eines

## 3.18.227 (2026-12-18 01:49)
- Buchungsregeln: Gegenbuchungsregel für mehrere Konten eines Bereichs – neben dem Bereich Konten anhaken

## 3.18.226 (2026-12-18 01:34)
- Cashflow: ✱ an Veränderung Zahlungsmittel und Nettovermögen nur bei Abweichung ungleich 0 – sich ausgleichende Monate ohne ✱

## 3.18.225 (2026-12-18 01:24)
- Umsätze & Belege: Spalten beliebig breit ziehen – reicht der Platz nicht, scrollt die Tabelle seitlich
- Umsätze & Belege: auch die letzte Spalte hat einen Rand zum Ziehen; die seitliche Position bleibt beim Neuzeichnen

## 3.18.224 (2026-12-18 00:50)
- Entwicklung: Veröffentlichen – laufende Prüfung und neuer Aufruf gleichzeitig ergaben fälschlich „Dateien geändert“

## 3.18.223 (2026-12-18 00:39)
- Buchungsregeln: Gegenbuchungsregel – Pfeil im IBAN-Feld setzt die IBAN eines Kontos ein (Konten nach Bereich)
- Buchungsregeln: Gegenbuchungsregel – Name des eigenen Kontos grau neben einer bekannten IBAN

## 3.18.222 (2026-12-18 00:08)
- Umsätze & Belege: bei offenem Seitenfenster wechseln ↑ und ↓ zum Umsatz darüber bzw. darunter

## 3.18.221 (2026-12-17 23:48)
- Buchungsregeln: IBAN-Felder entfernen Leerzeichen sofort beim Tippen und Einfügen, Kleinbuchstaben werden groß
- Gegenbuchungsregeln: zeilenweise eingefügte IBANs bleiben getrennt

## 3.18.220 (2026-12-17 23:23)
- Entwicklung: Seiten-Tests warten, bis die Seite fertig gezeichnet ist

## 3.18.219 (2026-12-17 22:28)
- Sync: liest immer alle Umsätze neu, auch geänderte Kategorien älterer Umsätze; „Alles neu lesen“ entfällt
- Sync: dreht sich nur noch beim eigenen Lesen, nicht beim automatischen Abgleich
- MoneyMoney-Sync: komplettes Lesen scheiterte bei vielen Umsätzen („Leere Antwort“) – liest jetzt in Teilen

## 3.18.218 (2026-12-17 21:56)
- Buchungsregeln: Gegenbuchungsregeln mit eigenem Namen (wie Darlehen)
- Buchungsregeln: je Gegen-IBAN ein Feld, neues erscheint automatisch

## 3.18.217 (2026-12-17 21:16)
- Buchungsregeln: Anzahl gebuchter Buchungen bei jeder Regel, Klick zeigt sie in der Seitenansicht
- Buchungsregeln: „Gegenbuchungen“ heißen jetzt „Gegenbuchungsregeln“
- Buchungsregeln: am iPhone Zustand einer Regel in eigener Zeile unter dem Namen

## 3.18.216 (2026-12-17 20:56)
- iPhone: Titelleiste schon beim Öffnen scharf, nicht erst nach dem ersten Scrollen

## 3.18.215 (2026-12-17 20:45)
- „Nicht gebucht“: keine leeren Zeilen mehr

## 3.18.214 (2026-12-17 20:32)
- Auto-Buchungen: „0 gebucht“ neben „Zuletzt geprüft“ entfällt – die Zahl steht nur, wenn diese Prüfung etwas gebucht hat

## 3.18.213 (2026-12-17 20:21)
- Fahrplan: Text der Gegenbuchung bleibt ungekürzt (entschieden)

## 3.18.212 (2026-12-17 20:13)
- KI-Assistent: Mitteilung am Mac, wenn eine Antwort fertig ist, abgebrochen wurde oder auf deine Freigabe wartet und Kontor nicht vorne ist – nur mit festem Text, ein Klick öffnet die Unterhaltung
- Mac-App: neu gebaut – macOS fragt einmal neu nach dem Mikrofon und bei der ersten Frage an den Assistenten, ob Kontor Mitteilungen senden darf
- Entwicklung: Nachtlauf prüft Mitteilungen (nur feste Texte, keine auf dem iPhone oder in der Demo)

## 3.18.211 (2026-12-17 20:00)
- Entwicklung: Test zum Speichern von Einstellungen auf GitHub stabil

## 3.18.210 (2026-12-17 19:52)
- Auto-Buchungen: kein Punkt in der Seitenleiste, wenn eine Spiegelbuchung nur auf ihre Überweisung wartet
- Auto-Buchungen: wartende Spiegelbuchung unter Hinweise neutral statt als Warnung

## 3.18.209 (2026-12-17 19:26)
- Tempo: Bericht nach einem Abgleich schneller neu berechnet
- Tempo: Status während eines Abgleichs 1 KB statt Megabytes – Seiten reagieren schneller
- Tempo: Kategorisieren nach einem Abgleich schneller (Regelvorschläge, Vorschläge)
- Diagnose: Protokoll nennt je Bericht die Zeit je Bereich und den höchsten Speicherbedarf des Dienstes

## 3.18.208 (2026-12-17 19:15)
- Oberfläche: unten auf jeder Seite so viel Abstand wie zur Seitenleiste – Scrollleiste nur, wenn es etwas zu scrollen gibt
- Steuer: Fußzeile „Keine Steuerberatung.“ entfernt
- Entwicklung: Rundgang und Nachtlauf prüfen den Abstand unter jeder Seite

## 3.18.207 (2026-12-17 19:06)
- Entwicklung: Nachtlauf – Gegenbuchungswelten als eigene Läufe

## 3.18.206 (2026-12-17 18:40)
- Buchungsregeln: Gegenbuchungen – für Zahlungen mit bestimmten Gegen-IBANs schlägt Kontor die Buchung im Kapitalkonto vor (nie vollautomatisch); ein Kontenspiegel erledigt den zweiten Vorschlag

## 3.18.205 (2026-12-17 18:23)
- Kategorisieren: Zuordnen wirkt sofort – kein Ladebildschirm, die Auswertung rechnet im Hintergrund
- Kategorisieren: öffnet schneller (im Hintergrund vorbereitet)
- Kategorisieren: Vorgemerktes steht wenige Sekunden nach dem Öffnen oder Entsperren von MoneyMoney dort, auch nach einem Update

## 3.18.204 (2026-12-17 18:04)
- Entwicklung: Browser-Test des Assistenten meldet fehlenden Browser wie alle anderen

## 3.18.203 (2026-12-17 17:59)
- KI-Assistent: Zeichen neben „KI-Assistent“ und am ✦ – Punkte, solange er arbeitet, „!“, solange eine Karte auf Freigabe wartet, Punkt bei neuer Antwort

## 3.18.202 (2026-12-17 17:39)
- KI-Assistent: Verläufe zeigen den Umfang jeder Unterhaltung – die Token, die das Modell in ihr geschrieben hat (Gedanken und Antworten, auch bei gestoppten Antworten; die laufende mit dem bisher Geschriebenen)

## 3.18.201 (2026-12-17 17:20)
- Cashflow und Planung: Zeilenlinien neben den Namen wie bei den Zahlen (Safari)

## 3.18.200 (2026-12-17 17:11)
- KI-Assistent: Verläufe – Spinner dreht sauber, Klick öffnet zuverlässig
- KI-Assistent: kein Spinner mehr im Chat
- KI-Assistent: lange Fragen als Kurztitel (Ausgewogen, Gründlich)

## 3.18.199 (2026-12-17 17:09)
- Entwicklung: Test zum Fortsetzen der Bedeutungssuche endet zuverlässig

## 3.18.198 (2026-12-17 16:54)
- Entwicklung: Nachtlauf – Sparen je Bank als eigener Lauf

## 3.18.197 (2026-12-17 16:47)
- Kontenspiegel: Hinweis, wenn sich die beiden Kontostände nicht zu null ergänzen – mit dem Unterschied auf den Cent; was noch zu spiegeln ist, zählt mit

## 3.18.196 (2026-12-17 16:37)
- Konten & Regeln: Empfohlene Kategorien raten je Anlage zu einer Unterkategorie unter Sparen & Anlegen (je Depot, je Rentenversicherung)
- Hilfe: Mehrere Anlagen – je Anlage eine Kategorie mit ihrem Zielkonto

## 3.18.195 (2026-12-17 16:28)
- KI-Assistent: Chat scrollt beim Antworten nur mit, wenn er ganz unten steht

## 3.18.194 (2026-12-17 16:13)
- Cashflow: angeklickte Zahl bleibt umrandet, solange die Seitenleiste sie zeigt (auch in „Ausgaben je Monat“)

## 3.18.193 (2026-12-17 16:10)
- Entwicklung: Test zum Fortsetzen der Bedeutungssuche ohne Wartezeiten – auf GitHub zu langsam

## 3.18.192 (2026-12-17 16:01)
- Cashflow: Sparplan oder Order vom Konto bei der Depotbank – Zielkonto auch bei mehreren Depots automatisch
- KI-Assistent: keine Meldung mehr über eine nicht gefundene Markierung
- Hilfe: Depotkäufe – Kategorie, Zielkonto, mehrere Depots

## 3.18.191 (2026-12-17 15:51)
- Bilanz: in Klammern nur die angezeigte Anzahl (Gesamtzahl im Tooltip)

## 3.18.190 (2026-12-17 15:39)
- Bilanz, Cashflow, Planung: laufender Monat zeigt im Kopf den Stand (z. B. 17.12.26), Tooltip „Ist bis …, ohne Plan“
- Entwicklung: Test des Kopfs, Prüfung im Nachtlauf (Klickpfade)

## 3.18.189 (2026-12-17 15:23)
- Buchungsregeln: Beteiligungen auf- und zuklappbar wie Darlehen – Kopf mit Anteil, Beteiligungskonto und Stand

## 3.18.188 (2026-12-17 15:12)
- KI-Assistent: Suche nach Bedeutung pausierbar (Einstellungen, hält bis Fortsetzen – auch nach Neustart)
- Einstellungen: Fortschrittszeile der Suche nach Bedeutung mit Abstand zur Liste

## 3.18.187 (2026-12-17 15:01)
- Protokoll: Diagnosedatei (mit und ohne Kontonamen) wird wieder gespeichert
- Mac-App: nach jedem Download ein Hinweis, wo die Datei liegt
- Einstellungen: Einstellungspaket und Gedächtnis-Export zeigen, bis die Datei gespeichert ist

## 3.18.186 (2026-12-17 14:46)
- Umsätze & Belege: Kontostände in der Kontenliste per Auge aus- und einblendbar

## 3.18.185 (2026-12-17 14:35)
- Auto-Buchungen: Tooltip von „Mit Freigabe“/„Vollautomatisch“ nennt die Einstellung „Vollautomatisch buchen“

## 3.18.184 (2026-12-17 14:23)
- Auto-Buchungen: ✕ und Freigeben ohne Rückfrage

## 3.18.183 (2026-12-17 14:11)
- Kontostände: Zusammengefasste Konten nehmen keine eigenen Stände an – weder eingetragen noch importiert, nur je Konto

## 3.18.182 (2026-12-17 13:58)
- Umsätze & Belege: Diagramm aufklappen macht Diagramm und Liste nicht mehr schmaler – eine Scrollleiste erst, wenn die Liste nicht mehr passt

## 3.18.181 (2026-12-17 13:29)
- Kontenspiegel: was ein Lauf selbst bucht, legt die übrigen Gutschriften im selben Lauf fest
- Kontenspiegel: Tag nur sicher, wenn er auch ohne die noch erwartete Zahlung hält – keine Buchung auf fremder Gutschrift
- Kontenspiegel: kein falscher Hinweis „passt nicht mehr zum Original“
- Umsätze: „Alle“ nicht mehr angehakt, nachdem sich die Treffer geändert haben
- Umsätze: Betragsfilter mit extremen Werten kein Fehler mehr
- Entwicklung: Klickpfade prüfen die Einlesezeile in der Sprache der Oberfläche, neu gezeichnete Zeilen übersprungen

## 3.18.180 (2026-12-16 21:59)
- Kontostände: Erneutes Einlesen aus MoneyMoney behält die bisherigen Stände nicht erkannter Konten, nennt sie
- Kontostände: Beschädigte frühere Datei wird beiseitegelegt und gemeldet statt überschrieben

## 3.18.179 (2026-12-16 19:20)
- Oberfläche: Hinweis beim Laden einer Seite mittig unter der Zeile
- Entwicklung: Nachtlauf prüft zentrierte Texte auf Mittigkeit

## 3.18.178 (2026-12-16 07:16)
- Kategorisieren: Betragsgrenze zählt nur bei klar getrennten Beträgen – kein zufälliges „sicher“ bei Händlern für alles
- Filter: Knopf unter der oberen Leiste wird beim Öffnen hervorgeholt
- Zurück/Vor in Safari: Seite steht auch bei langsamem Aufbau wieder an ihrer Stelle
- Entwicklung: Nachtlauf – zwei Tests richtiggestellt (Beleg ohne Umsatz, ungültiger Text vom iPhone)

## 3.18.177 (2026-12-16 06:27)
- Kontenspiegel: Lassen die Bankdaten offen, zu welcher Überweisung eine Buchung im Kapitalkonto gehört (keine IBAN, eine fremde Gutschrift gleichen Betrags, Geld, das nicht ankam), und hängt der Monat davon ab, bucht Kontor nicht mehr selbst: Die Spiegelbuchung wartet mit „prüfen“ und allen möglichen Tagen – der richtige ist immer darunter, wählbar über ✎; die übrigen richten sich danach.
- Kontenspiegel: Kann auf einem der Bankkonten noch eine Buchung fehlen, die darüber entscheidet, wartet die Spiegelbuchung, statt zu fragen – längstens 5 Tage nach dem letzten Tag einer Überweisung, zu der sie gehören kann. Vollautomatisch bucht Kontor sie danach selbst.
- Kontenspiegel: Eine Zahlung ohne IBAN wird auch mit einer Gutschrift ohne IBAN, von fremder Bank oder von einem anderen eigenen Konto zusammengeführt. Kommt zu einer Zahlung nichts an, gilt sie nach 5 Tagen als angekommen (die Spiegelbuchung beim Empfänger am Tag des Originals, beim Zahler am Tag der Zahlung).
- Kontenspiegel: Gewählte Tage, die nicht zusammenpassen (zwei Buchungen auf eine Gutschrift), bucht Kontor nicht und sagt es. Bei sehr vielen gleichen Überweisungen gelten die gewählten Tage, wo Kontor es nicht prüfen kann, mit Hinweis. Ein früher gewählter Tag fällt weg, sobald die Bankdaten ihn nicht mehr zulassen.
- Entwicklung: Zufallswelten mit bekannter Wahrheit (auch Zahlungen ohne IBAN, auch vorsichtig und vollautomatisch Tag für Tag mit Kontors Marke), je eigener Nachtjob; Abgleich gegen das Durchprobieren aller Erklärungen.

## 3.18.176 (2026-12-16 03:40)
- Abgleich: beim Wechsel zu Kontor am Mac (letztes Lesen über eine Minute her), auch ohne neuen Kontostand – etwa eine in MoneyMoney geänderte Kategorie
- Abgleich: Zeiten unten links stimmen nach einem Abruf ohne Neues und nach einem Neustart
- Abgleich: Klick während eines laufenden Abgleichs wartet auf ihn statt „läuft bereits“
- Abgleich: „Automatischer Abgleich ist aus“ unten links, wenn er aus ist
- Abgleich: ein Fehler im Zeitplaner legt den automatischen Abgleich nicht mehr still

## 3.18.175 (2026-12-16 03:23)
- Sicherheit: Belegleser wird am Mac wieder gehärtet (seine Prüfung schlug unter macOS 15 fehl); scheitert sie, steht der Grund unter Einstellungen → Updates

## 3.18.174 (2026-12-16 03:12)
- KI-Assistent: „Modell wird gestartet …“ statt „Denkt nach …“, solange das Modell noch nicht läuft
- KI-Assistent: auch beim Neustart des Modells mitten in einer Antwort und in „Kurz erklären“

## 3.18.173 (2026-12-16 02:44)
- Umsätze & Belege: anderer Umsatz bei offenem Seitenfenster öffnet sich direkt

## 3.18.172 (2026-12-16 02:33)
- KI-Assistent: Suche nach Bedeutung – große Mengen mit halber statt voller Leistung, leiser, etwa doppelt so lange
- KI-Assistent: Seitenleiste zeigt das Vorbereiten der Suche nach Bedeutung mit Fortschritt, beim Zeigen den Grund (Grafikchip, Lüfter)

## 3.18.171 (2026-12-16 02:20)
- Umsätze & Belege: über der Liste „N Umsätze“ bzw. mit Filter „N Suchergebnisse“, „Filter aufheben“ direkt daneben
- Umsätze & Belege: Schalter des Diagramms heißt „Diagramm“

## 3.18.170 (2026-12-16 02:07)
- KI-Assistent: nach dem Nachschlagen zeigt die Zeile, wie weit das Modell das Ergebnis einliest
- KI-Assistent: kein veralteter Prozentwert mehr, sobald das Modell schreibt oder der nächste Schritt beginnt

## 3.18.169 (2026-12-16 01:56)
- Entwicklung: Härtungstest auf GitHubs Mac ohne Systemschutz: prüft dort die Flags des laufenden Programms

## 3.18.168 (2026-12-16 01:51)
- Umsätze & Belege: Beleg-Filter schaltet durch – ohne Beleg, mit Beleg, alle
- KI-Assistent: zeigt auf Wunsch nur Umsätze mit Beleg

## 3.18.167 (2026-12-16 01:29)
- Einstellungen: „gehärtet“ bei llama.cpp nach der echten Signatur statt nach der Notiz

## 3.18.166 (2026-12-16 01:03)
- Einstellungen: Schutz des Arbeitsspeichers – Texterkennung „noch nicht gebraucht“ statt „nicht installiert“, llama.cpp-Zeile nennt Diktieren und Suche nach Bedeutung

## 3.18.165 (2026-12-16 00:41)
- Sicherheit: Kontors Programme am Mac mit Apples Hardened Runtime signiert – kein anderes Programm hängt sich an oder liest ihren Arbeitsspeicher
- Einstellungen: Updates zeigen je Programm „gehärtet“ oder den Grund
- Entwicklung: Mac-Tests für gehärteten Start, Rückfall und Anhängen mit Gegenprobe

## 3.18.164 (2026-12-15 22:36)
- KI-Assistent: „Gründlicher“ im Kasten von „Kurz erklären“ entfernt – mehr Aufwand gibt es im Chat

## 3.18.163 (2026-12-15 22:14)
- Entwicklung: Fahrplan – Hardened Runtime entschieden, unklare Gutschrift im Kontenspiegel offen

## 3.18.162 (2026-12-15 19:43)
- Entwicklung: Zeitgrenze der Suche misst die Rechenzeit

## 3.18.161 (2026-12-15 19:38)
- Kontenspiegel: zu jeder Überweisung die passende Gutschrift – bevorzugt die, die dein Konto nennt, sonst der Reihe nach, unabhängig von der Reihenfolge der Konten
- Kontenspiegel: eine Gutschrift, die ein anderes deiner Konten mit gleichem Betrag nennt, zählt nicht für diese Überweisung
- Entwicklung: Zufallswelten für Gutschriften im Nachtlauf; Tests für Vor/Zurück in Safari und den Stopp im Assistenten

## 3.18.160 (2026-12-15 18:53)
- Entwicklung: Assistent-Tests lesen nur ganze Zeilen des Protokolls

## 3.18.159 (2026-12-15 18:18)
- KI-Assistent: „Kurz erklären“ denkt nie nach – in den Einstellungen nur noch das Modell; „Gründlicher“ im Kasten beantwortet einmal neu mit kurzem Nachdenken („Zügig“)

## 3.18.158 (2026-12-15 17:38)
- Immobilien: Beleihungsquote und Eigenkapital aus den auf den Cent gerundeten Beträgen
- Kategorisieren: Städte und Wörter der Kartenzahlung sind nie ein Grund für einen Vorschlag; empfohlene Kategorien passen auf dem iPhone in ihre Karte
- Buchungsregeln: als Gegenstück einer Überweisung zuerst die Gutschrift, die das Konto des Zahlers nennt
- Filter: das Feld bleibt am Knopf, auch wenn sich die Seite beim Öffnen verschiebt
- Navigation: Zurück und Vor in Safari bringen jede Seite an ihre Stelle; die Übersicht ohne Adresse verwirft „Vor“ nicht mehr
- Bilanz: ein Bezug auf eine Kennzahl klappt die Kennzahlen auf

## 3.18.157 (2026-12-15 16:59)
- Dokumente: am iPhone eine Datei aus iCloud Drive wählen – Kontor verknüpft dieselbe Datei auf dem Mac (mit Face ID)
- Dokumente: abgelehnte Verknüpfung speichert nichts mehr

## 3.18.156 (2026-12-15 16:32)
- Assistent: ■ Stopp greift in Safari auch, während die Antwort einströmt

## 3.18.155 (2026-12-15 16:07)
- Zugang: Kontor sperrt nach der eingestellten Zeit auch, während der KI-Assistent arbeitet – die Antwort läuft gesperrt weiter; Ausnahme entfernt

## 3.18.154 (2026-12-15 15:53)
- Historische Kontostände: Text gekürzt

## 3.18.153 (2026-12-15 15:26)
- Dokumente: verschobene oder umbenannte Dateien findet Kontor selbst wieder – auch in iCloud Drive vom iPhone aus, ohne Programm im Hintergrund
- Dokumente: nicht mehr auffindbare Dateien sind als „nicht gefunden“ markiert

## 3.18.152 (2026-12-15 15:00)
- KI-Assistent: Kurz erklären mit eigenem Modell und Denkaufwand (Einstellungen), parallel zum Chat

## 3.18.151 (2026-12-15 14:33)
- KI-Assistent: Nennt eine getippte Frage eine Stelle der offenen Seite beim Namen (etwa „Unklar“ im Cashflow), bekommt er deren Beschreibung gleich mit – höchstens zwei, kurz, nur in der Anfrage; so muss er weder suchen noch nachrechnen

## 3.18.150 (2026-12-15 13:35)
- KI-Assistent: Kontors Selbstbeschreibung ohne Einzelfall – jeder Buchungstext und jede Markierung, die Kontor in MoneyMoney schreibt, steht in der Beschreibung der Auto-Buchungen; ein Test hält das aktuell

## 3.18.149 (2026-12-15 07:02)
- KI-Assistent: neuer Denkaufwand „Zügig“ zwischen Schnell und Ausgewogen – die niedrigste Denkstufe des Modells

## 3.18.148 (2026-12-15 06:30)
- Tests: der Test der Auslastung stoppt das Modell, das beim Öffnen am Mac jetzt startet

## 3.18.147 (2026-12-15 06:24)
- KI-Assistent: Unter jeder Antwort steht, wie viele Token das Modell neu lesen musste und welches Modell geantwortet hat

## 3.18.146 (2026-12-15 06:06)
- KI-Assistent: Das Modell startet beim Öffnen des Assistenten – nicht bei jedem Seitenwechsel, solange er offen ist; es endet wie eingestellt

## 3.18.145 (2026-12-15 05:50)
- KI-Assistent: Öffnest du Kontor oder den Assistenten am Mac, startet das Modell und liest seine Anweisungen vorab – die erste Antwort kommt deutlich früher

## 3.18.144 (2026-12-15 05:33)
- Einstellungen: Kontor beenden – nichts läuft mehr im Hintergrund; Öffnen startet es wieder

## 3.18.143 (2026-12-15 05:11)
- KI-Assistent: Solange eine Antwort läuft, schläft der Mac nicht von selbst ein (Bildschirm sperrt wie eingestellt)

## 3.18.142 (2026-12-15 04:49)
- Umsätze & Belege: Excel-Export mit den Spalten der Tabelle in ihrer Reihenfolge
- Umsätze & Belege: Excel – Datum als Datum, Betrag und Saldo mit Währung, Belege als ganze Zahl
- Excel-Knöpfe: drehen sich, bis die Datei fertig ist, dann kurz ✓; ein Fehler wird gemeldet

## 3.18.141 (2026-12-15 04:35)
- KI-Assistent: liest Kontors eigenes Programm und seine Dokumente – Hilfe, Seitenbeschreibungen, Änderungsliste, Fahrplan –, nur lesend (ab 32 Tsd. Token Kontext), und schlägt nach, wie Kontor rechnet und bucht, statt nachzurechnen
- KI-Assistent: liest den Buchungstext einer Wertanpassung richtig – er nennt den neuen Wert der Beteiligung, gebucht wird nur die Differenz

## 3.18.140 (2026-12-15 04:19)
- Zugang: keine automatische Sperre, solange der KI-Assistent am Mac offen ist und arbeitet (abschaltbar)

## 3.18.139 (2026-12-15 04:02)
- Investitionen: Dokumente – einzelne Dateien an jede Investition hängen (Immobilie, Beteiligung …), alles optional, keine Ordner
- Investitionen: PDFs und Bilder verknüpfter Dokumente direkt in Kontor ansehen, auch vom iPhone; verknüpft wird nur am Mac

## 3.18.138 (2026-12-15 03:42)
- KI-Assistent: automatische Updates von llama.cpp und Modellen auch nach einer Frage, nicht erst nach Neustart von Kontor

## 3.18.137 (2026-12-15 03:28)
- Bilanz: Geldtransit – zweiter Klick auf dieselbe Zelle schließt die Seitenleiste

## 3.18.136 (2026-12-15 03:20)
- KI-Assistent: während er arbeitet, Zeit · Token · was er gerade tut (statt der Zahl der Schritte)

## 3.18.135 (2026-12-15 03:07)
- Umsätze & Belege: Beleg für mehrere Umsätze – Datei, Belegordner und Pfad über der Liste
- Umsätze & Belege: „Foto aufnehmen“ nur am iPhone (Kamera); am Mac Bildschirmfoto mit ⌘V als Beleg

## 3.18.134 (2026-12-15 02:55)
- KI-Assistent: Texte für die Suche nach Bedeutung – große Mengen (erstes Mal, neues Modell) mit voller Leistung, nur Nachträge und neben einer Antwort gedrosselt

## 3.18.133 (2026-12-15 02:37)
- KI-Assistent: findet alle wartenden Auto-Buchungen – die Suche gilt auch für die wartenden, mehr als 30 liest er seitenweise (vorher blieben bei 27 wartenden zwei unerreichbar)
- KI-Assistent: liest Anteilswertanpassungen richtig – der Text nennt den neuen Anteilswert, der Betrag die Änderung (er hielt das für einen Widerspruch und rechnete lange nach)

## 3.18.132 (2026-12-15 02:25)
- KI-Assistent: Unter jeder Antwort steht, wann sie lief (von der Frage bis zum Ende); die Frage zeigt ihre Sendezeit beim Darüberfahren
- KI-Assistent: Eine gestoppte Antwort nennt Zeit, Dauer und Grund – von dir, Kontor beendet oder neu gestartet, Modell gestoppt, Einstellungen geändert, Unterhaltung gelöscht
- KI-Assistent: Rechtsklick auf eine Frage oder Antwort zeigt ihre Zeiten und kopiert den Text

## 3.18.131 (2026-12-15 01:54)
- KI-Assistent: Eine laufende Antwort geht nicht mehr verloren – beim Öffnen des Assistenten, nach dem Sperren, Zuklappen oder Neuladen ist sie wieder da und läuft weiter; unter Verläufe steht sie oben mit „arbeitet“
- KI-Assistent: „Neu“ und ein anderer Verlauf beenden die laufende Antwort nicht mehr; eine neue Frage wartet, bis sie fertig ist, statt sie still zu stoppen (Ursache des unerwarteten „Gestoppt“)
- KI-Assistent: ■ stoppt nur die gezeigte Antwort – das Schließen einer Kurzerklärung trifft den Chat nicht mehr

## 3.18.130 (2026-12-15 01:29)
- Investitionen: Vergleich – alle Szenarien einer Immobilie nebeneinander, Annahmen und Ergebnis
- Investitionen: Sensitivität – wie sich die Rendite mit Anschlusszins, Leerstand, Mietsteigerung, Wertentwicklung oder Kaufpreis ändert

## 3.18.129 (2026-12-15 01:05)
- KI-Assistent: Compact-Modelle – Tempo und Genauigkeit im Text

## 3.18.128 (2026-12-15 00:56)
- Entwicklung: Bei geänderter Seite laufen die Seiten-Tests auch vor dem Push im Browser (Chromium; rot unter Last noch einmal allein, erst dann rot); lange Testdateien nach gemessener Zeit je Test aufgeteilt, mit einer Zeittabelle im Repo für den ersten Lauf eines frischen Klons (--zeiten) – eine Prüfung für eine Änderung an der Seite jetzt gut 8 min mit Seiten-Tests, vorher über 10 min ohne
- Entwicklung: Zwei Update-Tests ohne Abruf von GitHub und ohne die Dateien von ESLint (144 statt 75 s); zwei Stellen in test_ui warten auf den Zustand statt auf eine feste Zeit

## 3.18.127 (2026-12-15 00:45)
- KI-Assistent: Fettes und Kursives auch in den Gedanken
- KI-Assistent: Compact-Modelle – Vor- und Nachteil klarer beschrieben

## 3.18.126 (2026-12-15 00:28)
- Umsätze & Belege: Kontenliste zeigt alle Konten wie MoneyMoney, auch in der Bilanz ausgeblendete

## 3.18.125 (2026-12-15 00:17)
- Bereiche: Gesellschafter einer Personengesellschaft mit Anteil und Steuersatz; die Zeile „ich“ bestimmt deinen Anteil
- Immobilien: Die Kalkulation übernimmt die Gesellschafter aus dem Bereich – einmal gepflegt, für alle Szenarien; eine eigene Liste nur, wenn ein Szenario andere Anteile durchspielen soll

## 3.18.124 (2026-12-15 00:06)
- Fahrplan: Denkstufen präzisiert – keine harte Grenze von 10 Minuten

## 3.18.123 (2026-12-14 23:53)
- Cashflow-Positionen: auch Kategorien ohne Umsätze – Position vorab wählbar

## 3.18.122 (2026-12-14 23:38)
- Kontenspiegel: Eine von Hand gebuchte Hälfte wartet auch dann mit ihrem Gegenstück auf die Überweisung, wenn dieses vor „Buchen ab“ liegt – vorher wurde sie sofort gespiegelt und stand nach dem Eingang doppelt
- Kategorisieren: Der Wohnort ist auch bei wenigen Gegenparteien kein Grund mehr für einen Vorschlag
- iPhone: Nach dem Sperren am Mac bietet die Anmeldung „Stattdessen Passwort eingeben“, wenn „Nur mit Face ID“ inzwischen ausgeschaltet wurde
- Entwicklung: Nachtlauf von 3.18.97 – Regelwelten (ihr Testbetrag 1.500 € kollidierte mit einer Annuität), Datenwelten (Kategorie mit „ / “ so, wie MoneyMoney sie schreibt), Vorschläge (zufällige Ausreißer der Testwelt zählen nicht als Fehler); neue feste Fälle

## 3.18.121 (2026-12-14 23:18)
- Investitionen: Vorschlag der Kategorie einer Immobilie am Namen zählt erst nach „Übernehmen“ – auf ihrer Seite und unter der Liste
- Empfohlene Kategorien: Spalte „Bedarf“ – nötig oder empfohlen
- Empfohlene Kategorien: je Anlage ein Ast mit Erträgen, Kosten, Kaufpreis, Kaufnebenkosten, Zinsen, Tilgung

## 3.18.120 (2026-12-14 22:58)
- Fahrplan: was die drei Denkstufen des Assistenten heißen

## 3.18.119 (2026-12-14 22:57)
- Entwicklung: Nachtlauf prüft die Positionen je Rechtsform mit Zufallsfällen

## 3.18.118 (2026-12-14 22:53)
- Umsätze & Belege: am selben Tag stehen vorgemerkte Umsätze über den gebuchten

## 3.18.117 (2026-12-14 22:44)
- Entwicklung: fix ci – Sperr-Test, Bereichsname, Zeile Kauf/Modernisierung, Konflikt-Test

## 3.18.116 (2026-12-14 22:37)
- KI-Assistent: Bezug auf einen Umsatz nennt das Datum nur einmal

## 3.18.115 (2026-12-14 22:23)
- Cashflow-Positionen: Auswahl je Rechtsform des Bereichs – Privatperson ohne Personal, Gesellschaft ohne Lebenshaltung
- Cashflow-Positionen: Wahl gilt nur, wo sie zur Rechtsform passt, sonst Vorschlag; Hinweis „passt nicht zur Rechtsform“
- Cashflow: Modernisierung, Anbau, Umbau als Investition ins Konto der Immobilie statt Objektkosten
- Steuer: Modernisierung einer vermieteten Immobilie nicht als Werbungskosten
- Cashflow-Positionen: Betriebskosten privat als Wohnen

## 3.18.114 (2026-12-14 22:04)
- KI-Assistent: zeigt beim Einlesen, wie weit er ist („Liest ein … 42 %“)
- KI-Assistent: „Kurz erklären“ liest nur noch rund ein Viertel ein – deutlich schneller
- Entwicklung: Klickpfade im Nachtlauf mit „Kurz erklären“

## 3.18.113 (2026-12-14 21:49)
- Umsätze & Belege: Spalte „Beleg“ so schmal wie ihre Überschrift

## 3.18.112 (2026-12-14 21:38)
- Entwicklung: Nachtlauf lässt den Tests jeder Version Rechner frei – gleicher Umfang, dauert länger

## 3.18.111 (2026-12-14 21:35)
- Oberfläche: Bereichsleiste wird zur Auswahlliste, wenn die Bereiche nicht nebeneinander passen

## 3.18.110 (2026-12-14 21:22)
- Immobilien: AfA endet, sobald ihre Basis abgeschrieben ist (nach der Restnutzungsdauer) und mit dem Verkauf; die Rechnung endet im Verkaufsjahr
- Immobilien: Rendite Monat für Monat – IRR vor und nach Steuern, ohne Darlehen, Vervielfachung, Erlös und Steuer auf den Verkauf (privat nur innerhalb von 10 Jahren), Verkaufsfaktor, Vorfälligkeitsentschädigung
- Immobilien: Darlehen mit tilgungsfreier Zeit, Grenze für Sondertilgungen je Jahr und neuer Rate nach der Zinsbindung (Anschlusstilgung)
- Immobilien: Kostenposten einzeln; Nebenkosten leerer Flächen trägt der Eigentümer; Cash-on-Cash vor Steuern, Break-even-Vermietung, LTV je Jahr

## 3.18.109 (2026-12-14 21:05)
- Umsätze & Belege: gewählter Bereich bleibt gespeichert (je Gerät, auch nach Updates)

## 3.18.108 (2026-12-14 20:52)
- Mac-App: Pfeile zurück/vor in der Ecke der Seitenleiste – oben und rechts gleich viel Abstand

## 3.18.107 (2026-12-14 20:40)
- Entwicklung: nach dem Überholen nur die Tests gemeinsam geänderter Dateien neu prüfen, nicht alles
- Entwicklung: die Versionsnummer im Fahrplan setzt release.py – keine eigene Version mehr dafür

## 3.18.106 (2026-12-14 20:23)
- Umsätze & Belege: mehrere Umsätze mit ⌘- oder ⇧-Klick wählen; ein offenes Seitenfenster zeigt dann die Auswahl
- Umsätze & Belege: Klick irgendwo in die Haken-Spalte setzt den Haken

## 3.18.105 (2026-12-14 20:07)
- Fahrplan: Pfeile über der Versionsnummer als umgesetzt vermerkt

## 3.18.104 (2026-12-14 20:06)
- Navigation: Pfeile Zurück/Vorwärts in der Seitenleiste über der Versionsnummer (Mac-App: neben den Fensterknöpfen), der Seitentitel bleibt bündig mit dem Text

## 3.18.103 (2026-12-14 19:51)
- Fahrplan: Versionsnummer der eigenen Investitionen berichtigt

## 3.18.102 (2026-12-14 19:50)
- Investitionen: eigene anlegen – jede Art (Beteiligung, Immobiliengesellschaft, gewährtes Darlehen, Fonds …) aus Konten, Darlehen und Kategorien zusammengesetzt, etwa Anteil und Kapitalkonto einer GbR
- Investitionen: jedes Konto und jede Kategorie zählt nur in einer Investition; Nicht-Gezähltes wird genannt; Beteiligungen lassen sich ausblenden
- Investitionen: Liste nach Bereichen mit Summe je Bereich, am iPhone Wert, Ergebnis und Rendite; Felder speichern sich selbst
- Investitionen: eine gelöschte Immobilie verschwindet sofort aus der Liste

## 3.18.101 (2026-12-14 19:32)
- Umsätze & Belege: Verwendungszweck, Umsatzart und Kommentar nicht mehr grau – grau nur Vorgemerktes
- Oberfläche: braucht der Dienst länger, bleibt dieselbe Seite gedimmt stehen statt schwarzem Ladebildschirm

## 3.18.100 (2026-12-14 19:04)
- Bereiche: Rechtsform aus einer Liste (Privatperson, Personengesellschaft vermögensverwaltend/gewerblich, Kapitalgesellschaft, Stiftung/Verein) statt privat/Gesellschaft
- Bereiche: Name belegt nur vor, es gilt die gespeicherte Rechtsform
- Steuer: Bereiche nach ihrer Rechtsform statt nach dem Namen
- Cashflow: Einkommensteuer aus einer Personengesellschaft als Entnahme der Gesellschafter vorgeschlagen

## 3.18.99 (2026-12-14 18:42)
- Kategorisieren: Übertragung nach MoneyMoney im Hintergrund, wartet bei geschlossenem MoneyMoney
- Kategorisieren: Rückfrage bei schon vorgesehener Änderung; nie über in MoneyMoney Geändertes (Konflikt)
- Auffällig: Übernehmen ohne Rückfrage, Zeile blendet sofort aus
- Eingetragen: ausstehende Änderungen sichtbar und verwerfbar, auch am iPhone; keine Zahl am Reiter

## 3.18.98 (2026-12-14 18:27)
- Oberfläche: Seitentitel füllt wieder die ganze Zeile neben Zurück/Vorwärts

## 3.18.97 (2026-12-14 18:07)
- Fahrplan: Umsatzliste über alle Treffer als umgesetzt vermerkt

## 3.18.96 (2026-12-14 18:06)
- Umsätze & Belege: Liste über alle Treffer, Zeilen laden beim Scrollen – auch bei 100.000 Umsätzen flüssig
- Umsätze & Belege: Liste füllt am Mac das Fenster und scrollt für sich
- Umsätze & Belege: Anzahl der Auswahl mit Tausenderpunkt

## 3.18.95 (2026-12-14 17:46)
- Kategorisieren: Vorschläge wiegen jedes Wort danach, wie oft es in einer Kategorie landet und wie selten es sonst vorkommt – Wohnort, Bankwörter und Monatsnamen sind nie mehr ein Grund
- Kategorisieren: Ein Wort allein macht einen Vorschlag nie sicherer als „unsicher“; erst mehrere Wörter oder ein anderer Weg
- Kategorisieren: Vorschläge schon ohne jede Zuordnung – gängige Händler und Begriffe finden deine Kategorie über ihren Namen
- Tests: Zufallswelten mit Buchungstexten und erwarteter Kategorie, auch im Nachtlauf

## 3.18.94 (2026-12-14 17:32)
- iPhone: Face ID fragt beim Öffnen, bei der Rückkehr und nach Sperre am Mac von selbst – kein Tipp auf „Mit Face ID anmelden“ mehr
- Anmeldung: Klick auf das Face-ID- bzw. Touch-ID-Symbol fragt wie der Knopf
- iPhone: offene Face-ID-Bestätigung einer Änderung verschwindet beim Sperren
- Entwicklung: Anmeldung am iPhone in Zufallsfolgen, nachts eigener Job

## 3.18.93 (2026-12-14 17:17)
- Navigation: Zurück und Vorwärts – Pfeile vor dem Seitentitel in der App, ⌘[ ⌘], Menü „Gehe zu“
- Navigation: zurück an dieselbe Stelle – Scroll-Position, offene Abschnitte, Filter unter Umsätze & Belege
- Mac-App: kein Symbol mehr unter den Fensterknöpfen

## 3.18.92 (2026-12-14 16:51)
- Cashflow-Positionen: Zielkonto erklärt – „automatisch“ kann bleiben, nur „fehlt“ braucht eine Wahl
- Hilfe: Zielkonto kurz gesagt, mit Rechenbeispiel und Weg bei mehreren Depots

## 3.18.91 (2026-12-14 16:36)
- KI-Assistent: Statusanzeige bricht nicht mehr mit „Interner Fehler“ ab, wenn ein Modell-Download gerade fertig wird

## 3.18.90 (2026-12-14 16:24)
- Entwicklung: Test der Buchung von Hand wartet auf die Antwort des Dienstes

## 3.18.89 (2026-12-14 16:07)
- Cashflow-Positionen: Tooltip „Zielkonto“ kürzer und klarer – wann nötig, was ohne passiert, mehrere Depots

## 3.18.88 (2026-12-14 15:58)
- Entwicklung: Fahrplan – Versionsangabe korrigiert

## 3.18.87 (2026-12-14 15:58)
- Kategorisieren: Zahlung an oder von PayPal – Gegenbuchung auf dem eigenen PayPal-Konto erkannt, „Umbuchung“ vorgeschlagen
- Hilfe: Umbuchungen – wann Kontor über den Betrag paart

## 3.18.86 (2026-12-14 15:41)
- Konten & Regeln: Empfohlene Kategorien – alle eigenen Kategorien untereinander, ohne „und N weitere“

## 3.18.85 (2026-12-14 15:16)
- Kategorisieren: Auffällig fasst nur Umsätze mit gleicher IBAN und gleichem Namen zusammen
- Kategorisieren: Auffällig – „Behalten“ blendet die Zeile sanft aus, die Seite bleibt stehen

## 3.18.84 (2026-12-14 14:26)
- Konten & Regeln: „Empfohlene Kategorien“ neben dem Assistenten in der Karte
- Immobilie: langer Szenario-Name am iPhone in der Zeile
- Entwicklung: Fälle der Nacht als feste Klickpfade, Assistent neben „Empfohlene Kategorien“

## 3.18.83 (2026-12-14 03:34)
- Umsätze & Belege: Rechtsklick auf einen Umsatz – Details, Auswählen, Beleg, Nach diesem Namen suchen, Gegenbuchung
- Umsätze & Belege: Suche mit -wort (ausschließen) und a | b (eins von beiden)

## 3.18.82 (2026-12-14 02:44)
- Umsätze & Belege: Haken über der Liste wählt alle Treffer, auch nicht geladene
- Umsätze & Belege: Excel- und Belegexport nur für die Auswahl, in deren Leiste
- Umsätze & Belege: Liste lädt beim Scrollen nach; Hinweis „neueste 400“ entfällt

## 3.18.81 (2026-12-14 02:01)
- Tests: Spaltenprüfung wählt den Saldo, der seit 3.18.78 anfangs aus ist

## 3.18.80 (2026-12-14 01:36)
- Tests: Klickpfade melden einen mit „…“ gekürzten Zellentext nicht mehr als verdeckt

## 3.18.79 (2026-12-14 01:35)
- Tests: Prüfung des Seitentitels am iPhone auf einer Seite mit Alpha-Zeichen

## 3.18.78 (2026-12-14 01:30)
- Umsätze & Belege: alle Spalten in einer Schriftgröße, der Name fett
- Umsätze & Belege: Saldo anfangs ausgeblendet (unter „Spalten“ einblendbar)
- Umsätze & Belege: neue Spalte Referenz; „Buchungstext“ heißt jetzt Umsatzart
- Umsätze & Belege: Datum wird nie abgeschnitten, sondern zweistellig gezeigt

## 3.18.77 (2026-12-14 01:10)
- Umsätze & Belege: Filter und Suche in einer Zeile, Suche rechts
- Umsätze & Belege: gewählte Kategorien im Kategorienfilter statt eigener Zeile
- Umsätze & Belege: Konto-Menü nur ohne Kontenliste; „Filter aufheben“ neben der Trefferzahl
- Umsätze & Belege: kein „?“ an der Suche, kein Alpha mehr

## 3.18.76 (2026-12-14 00:38)
- Entwicklung: Test der Umsatzliste liest die Zeilen vor dem Klick

## 3.18.75 (2026-12-13 23:18)
- Umsätze & Belege: Betragsfilter mit Vorzeichen – Ausgaben/Einnahmen setzen nur die Grenze auf 0
- Kategorisieren: Betragsfilter ebenso mit Vorzeichen
- Umsätze & Belege: Betrag und „Ohne Beleg“ in der oberen Filterzeile

## 3.18.74 (2026-12-13 22:18)
- Filter: verschiebt sich die Seite unter einem offenen Feld, scrollt sie mit – Knopf und Feld bleiben im Blick
- Bilanz: zusammengefasste Konten in zwei Positionen in der Reihenfolge der Bilanz

## 3.18.73 (2026-12-13 21:54)
- Entwicklung: Seitentest liest die Wahl Ausgaben/Einnahmen dort, wo sie seit dem Betragsfilter steht

## 3.18.72 (2026-12-13 21:28)
- Zugang: Ändern vom iPhone nur noch je Gerät (Haken „Ändern“), kein Schalter für alle
- Zugang: neues iPhone darf nur ansehen, bis es den Haken bekommt
- Zugang: Seite neu geordnet – Stand, Geräte, Anmeldung und Offline-Ansicht, Absichern zuletzt
- Seitenleiste: Sync und Sperren am iPhone nicht mehr hinter Safaris Leiste oder dem Home-Balken

## 3.18.71 (2026-12-13 21:09)
- Entwicklung: Browser-Test des Assistenten wartet, bis das Fenster hereingeglitten ist (Safari-Engine: Klick ging daneben)

## 3.18.70 (2026-12-13 21:02)
- Investitionen: Seite (bisher Immobilien) zeigt jede Immobilie und Beteiligung mit derselben Rechnung – eingezahlt, zurück, Wert, Restschuld, Ergebnis, Vervielfachung, Rendite p. a.
- Investitionen: Rechnung je Anlage nach Jahren (Kaufpreis, Nebenkosten, Erträge, Kosten, Zinsen, Tilgung); bei Immobilien als Reiter „Ergebnis“
- Investitionen: steht der Kauf nicht in den Daten, heißt das Ergebnis „unbekannt“

## 3.18.69 (2026-12-13 20:45)
- Cashflow-Positionen: „Umschichtungen ohne Gegenbuchung“ statt „Zielkonto je Empfänger“ – nur Offenes sichtbar, Zugeordnetes eingeklappt
- Cashflow-Positionen: „Kein Konto in MoneyMoney“ für eine ganze Kategorie wählbar
- Cashflow-Positionen: Zielkonto der Kategorie nur noch aus Anlagekonten (kein Bankkonto); eines, das nichts aufnimmt, ist markiert
- Cashflow-Positionen: Empfänger mit teils fehlendem Zielkonto gilt als offen

## 3.18.68 (2026-12-13 20:31)
- Kategorisieren: Betragsfilter mit Ausgaben/Einnahmen und von–bis statt nur Mindestbetrag
- Umsätze & Belege: Betragsfilter von–bis, Ausgaben/Einnahmen darin statt eigenem Umschalter

## 3.18.67 (2026-12-13 20:09)
- Umsätze & Belege: Depots im Kontostand-Diagramm taggenau
- Kontostände: Depotstände je Tag aus MoneyMoneys Datenbank (einmal neu einlesen)

## 3.18.66 (2026-12-13 19:56)
- Umsätze & Belege: Beleg für mehrere ausgewählte Umsätze – einmal abgelegt, mit jedem verknüpft
- Umsätze & Belege: Kategorie im Seitenfenster bei jedem Umsatz änderbar, wie bei der Auswahl
- Entwicklung: Belege für eine Auswahl in Bearbeitungsfolgen und Klickpfaden des Nachtlaufs

## 3.18.65 (2026-12-13 19:45)
- Fahrplan: Version beim Kontenspiegel-Eintrag berichtigt

## 3.18.64 (2026-12-13 19:45)
- Kontenspiegel: Zahlung zwischen Bereichen mit dem Tag der Gutschrift gespiegelt – kein Vermögensloch am Monatsende
- Kontenspiegel: wartet bis zu 5 Tage auf die Gutschrift (Hinweis unter Auto-Buchungen)
- Kontenspiegel: von Hand gebuchte Enden einer Überweisung als Paar erkannt

## 3.18.63 (2026-12-13 19:27)
- Umsätze & Belege: Zeile des geöffneten Umsatzes ganz markiert, sofort beim Öffnen

## 3.18.62 (2026-12-13 19:17)
- Entwicklung: Fahrplan – Version des Menü-Eintrags berichtigt, Prüfung als App vom Home-Bildschirm ergänzt

## 3.18.61 (2026-12-13 19:15)
- iPhone: Menü – Tipp daneben schließt es nur, Seite dahinter gesperrt
- iPhone: Menü – Scrollen bewegt nur das Menü, nie die Seite

## 3.18.60 (2026-12-13 19:03)
- Erscheinungsbild: Seitentitel in jedem Farbschema gleich groß

## 3.18.59 (2026-12-13 18:51)
- Entwicklung: Version der Kontenliste im Fahrplan berichtigt

## 3.18.58 (2026-12-13 18:41)
- Umsätze & Belege: Kontenliste standardmäßig breiter
- Umsätze & Belege: ausgeblendete Kontenliste ohne Rand, Knopf zum Einblenden links neben dem Bereich
- Umsätze & Belege: „Filter aufheben“ auch bei gewähltem Konto

## 3.18.57 (2026-12-13 18:31)
- Kategorien: Namen mit „ / “ oder „›“ bleiben eine Kategorie wie in MoneyMoney
- Kategorien: Einstellungen, Steuer- und Planwerte ziehen beim ersten Abgleich mit

## 3.18.56 (2026-12-13 18:18)
- Entwicklung: Versionsangabe im Fahrplan berichtigt

## 3.18.55 (2026-12-13 18:13)
- Umsätze & Belege: Depots im Kontostand-Diagramm (Stand je Monatsende wie in der Bilanz)
- Umsätze & Belege: Konten mit Verlauf aus Kontoständen im Diagramm
- Umsätze & Belege: Trefferzahl ohne Zeilenumbruch

## 3.18.54 (2026-12-13 17:57)
- Umsätze & Belege: „Betrag“ in der Kopfzeile auf einer Linie mit den anderen
- Umsätze & Belege: Spalte „Beleg“ statt „Belege“, schmaler

## 3.18.53 (2026-12-13 17:47)
- Cashflow: Kaufpreis und Kaufnebenkosten zählen zur Immobilie bzw. Beteiligung – nicht mehr „Anlage ohne Zielkonto“
- Cashflow: Kauf unter der Kategorie einer Immobilie läuft von selbst auf ihr Konto; ihr Wert bleibt, was das Konto zeigt
- Cashflow-Positionen: Konten von Immobilien und Beteiligungen als Zielkonto je Empfänger wählbar

## 3.18.52 (2026-12-13 17:36)
- Umsätze & Belege: Alle-auswählen-Feld bleibt an, zweiter Klick wählt alle ab, „–“ bei Teilauswahl

## 3.18.51 (2026-12-13 17:29)
- Umsätze & Belege: Auswahl-Haken ohne „…“ daneben

## 3.18.50 (2026-12-13 17:15)
- Umsätze & Belege: Summe aus der Trefferzeile entfernt

## 3.18.49 (2026-12-13 17:03)
- KI-Assistent: Gedanken klappen beim Nachdenken mit jedem Klick auf und zu
- KI-Assistent: Zeile „Denkt nach …“ bleibt beim Aufklappen unter dem Mauszeiger

## 3.18.48 (2026-12-13 16:51)
- Cashflow-Positionen: Ausschüttung, Dividende oder Gewinnanteil unter dem Ast einer Beteiligung oder eines Depots zählt als Kapitalertrag (bisher Vorschlag „Sparen & Anlegen“)
- Entwicklung: Fahrplan um die Seite „Investitionen“ ergänzt; Regel „fachlich nach Standard“

## 3.18.47 (2026-12-13 16:27)
- Konten & Regeln: Empfohlene Kategorien nutzen die volle Breite – deine Kategorien ohne Zeilenumbruch

## 3.18.46 (2026-12-13 16:19)
- Filter-Menüs: erscheinen sofort an der richtigen Stelle, ohne kurzes Aufblitzen darunter
- Entwicklung: Test und Nachtlauf prüfen die Lage direkt nach dem Öffnen

## 3.18.45 (2026-12-13 15:59)
- Umsätze: Spalten- und Filterfelder bleiben im Fenster, wenn sich die Seite darunter noch aufbaut

## 3.18.44 (2026-12-13 15:22)
- Umsätze: Filterknöpfe zeigen die Wahl sofort
- Umsätze: Spalten-Menü am iPhone im Fenster und über der Tabelle
- Filter-Menüs: öffnen nach oben bzw. scrollen, wenn unten kein Platz ist
- Entwicklung: Nachtlauf – Klickpfade ohne Fehlalarme, offene Filter-Menüs geprüft

## 3.18.43 (2026-12-13 14:55)
- Steuer: Ergebnis folgt der gespeicherten AfA auch, wenn kurz zuvor neu berechnet wurde

## 3.18.42 (2026-12-13 14:02)
- Buchung von Hand: auch in Kategorien mit sehr langem Pfad
- Entwicklung: Nachtlauf – Angriffe und Bearbeitungsfolgen ohne Fehlalarme

## 3.18.41 (2026-12-13 13:43)
- Entwicklung: Nachtlauf mit eigenem Job für das Laden der Modelle
- Sperren: Kontostandsverlauf und Spaltenbreiten der Umsätze werden mit geleert

## 3.18.40 (2026-12-12 16:31)
- Fahrplan: Umsätze & Belege: Spalten anpassbar

## 3.18.39 (2026-12-12 16:31)
- Fahrplan: Umsätze & Belege: Spalten anpassbar

## 3.18.38 (2026-12-12 16:13)
- KI-Assistent: Schalter „KI-Assistent verwenden“ als eigene Zeile oben, Text fett vor dem Schalter
- Entwicklung: Nachtlauf prüft den Hauptschalter in jeder Welt

## 3.18.37 (2026-12-12 16:01)
- KI-Assistent: Modell-Download zeigt einen Fortschritt für Modell und Bildteil zusammen
- KI-Assistent: Nach Abbruch wird der Bildteil beim Weiterladen nicht erneut geladen

## 3.18.36 (2026-12-12 15:49)
- Fahrplan: Umsätze & Belege: Kontenliste, Filter, Kontostand-Diagramm

## 3.18.35 (2026-12-12 15:33)
- Cashflow: Gesamtcashflow kürzt Beträge unter 1.000 € nicht mehr ab (420 statt 0,4T)

## 3.18.34 (2026-12-12 15:16)
- Entwicklung: Kategorisieren-Tests warten auf die Antwort des Dienstes

## 3.18.33 (2026-12-12 15:09)
- Entwicklung: Fahrplan – Version der Kopfzeilen im Raster richtiggestellt

## 3.18.32 (2026-12-12 15:09)
- Kategorisieren: Anzahl, Betrag und „Umsätze“ jeder Gruppe in Spalten rechts oben – unter Offen und Auffällig
- Kategorisieren → Auffällig: Knopf und Prozent direkt vor der Kategorie

## 3.18.31 (2026-12-12 14:51)
- Kategorisieren: Filter zeigen die Wahl sofort (Bereiche, Jahr, Zeitraum)
- Entwicklung: Klickpfade prüfen die Filter direkt nach der Wahl; rote Nachtfälle von 3.18.3 nachgeprüft

## 3.18.30 (2026-12-12 14:40)
- Einstellungen: Automatischer Abgleich nennt beides – nach neuen Daten in MoneyMoney und alle N Minuten
- Einstellungen: Datenstand zeigt den Abstand, der gilt (mindestens 5 Minuten)
- KI-Assistent: kennt den Abgleich nach neuen Daten, nicht nur den Abstand

## 3.18.29 (2026-12-12 01:56)
- Umsätze & Belege: Buchung von Hand – mit ＋ Buchung eine Buchung in ein Offline-Konto von MoneyMoney eintragen, nach Rückfrage, genau einmal

## 3.18.28 (2026-12-12 01:18)
- Umsätze & Belege: Kontenliste wie in MoneyMoney neben den Umsätzen – Kontostand je Konto, Summe je Gruppe, ein Klick filtert
- Umsätze & Belege: Saldo nach jeder Buchung, wenn ein Konto gewählt ist (am iPhone unter dem Betrag)

## 3.18.27 (2026-12-12 01:06)
- Tests: Prüfungen nach 3.18.25 angepasst (Größenbeobachter der Übersicht, vierter WebKit-Start der Klickpfade)

## 3.18.26 (2026-12-12 01:04)
- Konten & Regeln: Hinweis oben unter Konten entfernt, Legende gestrichelt/durchgezogen klein am Seitenende
- Konten & Regeln: auf Bereiche kein doppelter Link in die Hilfe
- Entwicklung: Nachtlauf meldet Links in die Hilfe, die schon das ? am Seitentitel abdeckt

## 3.18.25 (2026-12-12 00:41)
- Übersicht: Grafik nie über ihrer Legende, auch in niedrigen Fenstern und neben dem Assistenten
- Übersicht: Vermögensaufbau bleibt in seiner Karte
- Übersicht: neu gezeichnet, wenn der Assistent daneben aufgeht
- Entwicklung: Klickpfade nachts auch in niedrigen Fenstern, Rundgang prüft den Platz jeder Grafik

## 3.18.24 (2026-12-12 00:40)
- Nachtlauf: die Abrufe in MoneyMoney als eigener Job – je Job nur ein Zufallstest

## 3.18.23 (2026-12-12 00:28)
- Bilanz: Konten zusammenfassen – eine Zeile mit der Summe, Klick auf den Namen klappt die Konten auf; einrichten unter Konten & Regeln → Konten
- Excel-Export: zusammengefasste Konten wie in der Bilanz

## 3.18.22 (2026-12-12 00:13)
- Datenstand: Abgleich sofort, sobald MoneyMoney alle Konten abgerufen hat – sonst nach 30 s statt 45 s
- Datenstand: Wechsel zu Kontor gleicht neue Stände sofort ab – kein „Sync“ mehr nötig
- Datenstand: Ändert sich MoneyMoney beim Lesen, liest Kontor neu statt einen halben Stand zu übernehmen

## 3.18.21 (2026-12-11 23:58)
- Entwicklung: Fahrplan nennt die Version von „Zahlungsmittel“ (3.18.20)

## 3.18.20 (2026-12-11 23:58)
- Bilanz, Cashflow, Planung: „Zahlungsmittel“ statt „Bankguthaben“

## 3.18.19 (2026-12-11 23:47)
- KI-Assistent: llama.cpp ließ sich bei „Automatisch laden“ nicht laden („keine fertige Version“) – Kontor sucht jetzt weiter zurück nach einer zwei Tage alten Version
- Entwicklung: Zufallsfälle der llama.cpp-Fassungen im Nachtlauf

## 3.18.18 (2026-12-11 23:35)
- Entwicklung: nach fremden Versionen nur nachprüfen, was sie berühren; laufende Prüfung läuft zu Ende
- Entwicklung: lokale Prüfung mit Testdateien nebeneinander, lange Dateien in Teilen

## 3.18.17 (2026-12-11 23:17)
- Entwicklung: Mac-Test wartet weiter, wenn der Neustart des Dienstes eine Antwort abschneidet

## 3.18.16 (2026-12-11 23:11)
- Kategorisieren: Auffällig – Prozentzahl statt „passt kaum“, auch beim Vorschlag
- Kategorisieren: Auffällig – Kategorien, Prozente und Knöpfe seitenweit in einer Linie
- Entwicklung: Nachtlauf prüft, dass Auffällig in einer Linie steht

## 3.18.15 (2026-12-11 22:51)
- Entwicklung: Fahrplan und Testregeln nennen die Version der Angriffe im Nachtlauf (3.18.14)

## 3.18.14 (2026-12-11 22:50)
- Sicherheit: doppeldeutige Anfragen (zwei Host-Zeilen, Transfer-Encoding), Ziele mit Schema und Host und Anfragen ohne HTTP/1-Statuszeile werden abgelehnt; als Host gilt nur Name und Port; jede Antwort trägt die Sicherheits-Kopfzeilen
- Sicherheit: Kontostände aus Excel mit festen Grenzen – Zip-Bomben und riesige Tabellen legen den Dienst nicht mehr lahm; kaputte Excel- und CSV-Dateien geben eine klare Meldung
- Datenordner: eine beschädigte Datei wird bei der Anmeldung oder der ersten Anfrage beiseitegelegt, statt jede Anfrage scheitern zu lassen; Geräteliste und Internet-Schlüssel bleiben dabei geschlossen
- Fehler: tief verschachtelte oder ungültige Eingaben, ein Objekt als Umsatz-ID, Text als Jahr im Beleg-Export, die Abrufart einer Kontogruppe und eine Immobilien-Rechnung ohne Eingaben geben eine Meldung statt eines internen Fehlers
- Entwicklung: Nachtlauf mit eigenem Job für Angriffe und Zerstörungsversuche (100 feste und neue Fälle mit je 40 Angriffen); Datenwelten mit Namen wie __proto__ und unsichtbaren Unicode-Zeichen

## 3.18.13 (2026-12-11 22:36)
- Sperren: auch die letzte Suche unter Umsätze & Belege wird aus der Seite geleert

## 3.18.12 (2026-12-11 22:13)
- Mac-App: Pfeil statt Textzeiger über dem Seitentitel und im ganzen Streifen zum Verschieben
- Mac-App: ⌘S speichert sofort nach einer Änderung
- Bedienung: Hand auf sortierbaren Spaltenköpfen, allen Aufklappern und erklärten Links
- Entwicklung: Klickpfade prüfen Mauszeiger, nachts auch als Mac-App

## 3.18.11 (2026-12-11 21:55)
- Kategorisieren: Filter in einer Leiste – Bereiche, Zeitraum, Mindestbetrag als Auswahlknöpfe
- Kategorisieren: Fortschritt und „Wahrscheinliche übernehmen“ in einer Zeile, Zählzeile entfällt

## 3.18.10 (2026-12-11 21:33)
- Kategorisieren: Kategoriefeld breiter, ganzer Name sichtbar

## 3.18.9 (2026-12-11 21:08)
- Übersicht: Grafiken in Safari wieder in voller Höhe, Legende darunter
- Entwicklung: Rundgang prüft Platz der Grafiken auf der Übersicht

## 3.18.8 (2026-12-11 20:50)
- Entwicklung: Fahrplan nennt die richtige Version für Auffällig

## 3.18.7 (2026-12-11 20:50)
- Kategorisieren: Auffällig – je Kategorie eine Zeile, „Behalten“ bzw. „Übernehmen“ daneben, nichts doppelt oder abgeschnitten
- Entwicklung: Zufallsklicks im Nachtlauf auch unter Auffällig

## 3.18.6 (2026-12-11 20:32)
- Entwicklung: englischer Seitentest an Suche und Summe der Umsätze angepasst

## 3.18.5 (2026-12-11 20:16)
- Entwicklung: Mac-Test kennt die Summe in der Trefferzeile der Umsätze

## 3.18.4 (2026-12-11 19:36)
- Umsätze & Belege: alle Angaben eines Umsatzes (ganzer Zweck, IBAN, Referenzen, Kommentar)
- Umsätze & Belege: Suche nach jedem Wort, Beträgen wie 12,50, >100, IBAN
- Umsätze & Belege: Sortieren per Spaltenkopf, weitere anzeigen, Summe der Treffer und Auswahl
- Entwicklung: jede Änderung braucht Fälle im Nachtlauf, Tests werden nie gelöscht

## 3.18.3 (2026-12-09 15:08)
- Belege: dieselbe Datei erneut hochgeladen (eine Rechnung für mehrere Umsätze) wird verknüpft statt doppelt gespeichert
- KI-Assistent: Beleg, der schon im Belegordner liegt, wird nur verknüpft; Zurücknehmen lässt die Datei

## 3.18.2 (2026-12-02 00:59)
- Entwicklung: Tests der Sperre und der Update-Seite an 3.18.1 angepasst

## 3.18.1 (2026-12-02 00:19)
- Konten & Regeln: Anteil außerhalb 0–100 % stoppt den Bericht nicht mehr, Beteiligung bucht damit nicht
- Kategorisieren: kein Fehler mehr bei ungültigen Umbuchungs-Kategorien, auch beim Paket-Import
- Kategorisieren: Stufen am iPhone in einer Zeile, bei wenig Platz nur Punkt und Anzahl
- KI-Assistent: Sprung zum Bezug scrollt nicht nach, wenn du inzwischen geklickt hast
- Entwicklung: Fälle der Nachtläufe als feste Tests

## 3.18.0 (2026-12-01 16:04)
- Hilfe: deutsch durchgesehen und berichtigt, englisch vollständig und auf dem Stand jeder Seite
- README: Überblick und Bilder für Hilfe und README neu (deutsch und englisch)
- Neu einrichten: Sicherungen und Einstellungspakete von vor 3.18.0 liest Kontor nicht mehr
- Englische Oberfläche: „Accept“, „Add to plan“ und „Undo“ statt „Take“
- Entwicklung: Fahrplan mit allem, was die Gesamtprüfung bewusst offen ließ oder nach der strengeren Lesart entschied

## 3.17.187 (2026-12-01 15:11)
- Cashflow: im Gesamtcashflow steht jeder Name neben seinem Band; lange Namen brechen in Cashflow, Planung, Bilanz und Liquiditätsbrücke um, am iPhone unter dem Text
- Immobilien: „Erste Jahre“ zeigt die Ausschüttung statt der Steuer – die Spalten ergeben den Cashflow
- Übersicht: die Vermögensstruktur zeigt am Mac Namen und Beträge ganz; alle Grafiken rechnen in „T“ statt „Tsd.“; Grau fürs Bankguthaben erklärt
- Oberfläche: Bereiche, KI-Assistent, Hilfe, Kategorisieren, Steuer und MoneyMoney-Sync aufgeräumt; Einzahl/Mehrzahl stimmt („1 Treffer von 1 Umsatz“, „1 Ausgabe 2026 ohne Beleg“)
- Englische Oberfläche: „Import“ bzw. „Apply“ statt „Take over“; „Equity stakes“, „Reallocations“, „Real estate“ einheitlich; Monate als „Oct ’26“; Beschriftungen beginnen groß
- iPhone: ein langer Seitentitel kürzt nur seinen Text, ALPHA und „?“ bleiben ganz

## 3.17.186 (2026-12-01 14:24)
- Entwicklung: der Zufallstest der Kalkulationsdarlehen läuft nachts in einem eigenen Job (CI war rot)

## 3.17.185 (2026-12-01 13:58)
- Planung: läuft die Rate eines Kalkulationsdarlehens über eine Kategorie, plant Kontor sie dort nur, wo eindeutig ist, wessen Rate es ist – sonst aus der Kalkulation, mit einem Hinweis unter dem Darlehensplan, dass sie doppelt stehen kann und was zu tun ist
- Planung: ein getilgtes Kalkulationsdarlehen bekommt keine Raten mehr; Sondertilgungen und tilgungsfreie Zeiten verfälschen die Zuordnung nicht
- Entwicklung: Zufallstest mit Kalkulationsdarlehen – je Planmonat auf den Cent richtig oder mit Hinweis

## 3.17.184 (2026-12-01 13:13)
- Planung: die Rate eines Darlehens aus einer Immobilienkalkulation wird genauer zugeordnet (tilgungsfreie Zeit, Bereitstellungszinsen, Umschuldung, Reihenfolge egal); ist es nicht sicher, nennt ein Hinweis unter dem Darlehensplan Darlehen und Art
- Internetsuche: ein Geburtsdatum mit angehängtem Monat wie im Reisepass („21NOV1990“) geht nicht hinaus
- Gedächtnis: ein Code für Tür, Tor, Garage, Depot oder App wird nie gemerkt, auch wenn im Satz „Rechnung“ steht oder von Aktien die Rede ist
- Kontostände aus einer Datei: Listen mit „Kontosaldo“, „Endsaldo“ oder „Kurswert“ neben den Kontonamen werden je Konto gelesen
- KI-Assistent, Belege: nach Gutschein, Rabatt oder Anzahlung zählt die Summe danach; Restbetrag und offener Betrag zählen wie „Zu zahlen“
- Sicherung und Einstellungspaket: Dateien von vor 3.18.0 werden mit klarer Meldung abgelehnt (Kontor neu einrichten)
- Texte: „IBAN der Gegenpartei“ und „Gesellschafterkonten“ überall gleich
- Entwicklung: Aufräumen vor 3.18.0 – toter Code, CSS und zwei ungenutzte Abfragen entfernt, veraltete Verweise berichtigt; Vorschau und Bilder setzen die Sprache vor dem ersten Laden
- Entwicklung: Guard sperrt eine Suche über die ganze Platte am Mac, ohne Fehlalarm bei einem / in der Zeile; Regeltexte zu Python 3.9 und zur Privatsphäre-Prüfung berichtigt

## 3.17.183 (2026-12-01 11:54)
- Updates: die Prüfung vor dem Update meldet, wenn ein Update an einer neuen Stelle eine Datei außerhalb von Kontors Daten schreibt, verschiebt oder ihre Rechte ändert
- Updates: weitere Wege zu Kontors eigenem Python und jede Änderung daran, aus welchem Ordner Kontor seine Teile lädt, gelten als kritisch
- Entwicklung: Guard liest nach $'…' weiter, sperrt Schreiben nach main über GitHubs Schnittstelle und Push-Ziele mit Variablen
- Entwicklung: Mac-Regeln ohne Groß/Klein, Heimordner nicht als Ganzes durchsuchen, kein Fehlalarm im Programmordner
- Entwicklung: release.py räumt nach hartem Ende selbst auf, läuft im Worktree, --tests mit -k 'a or b'
- Entwicklung: Privatsphäre-Prüfung findet IBANs in jeder Schreibweise

## 3.17.182 (2026-12-01 11:24)
- Steuer: AfA speichert sich beim Verlassen des Felds, Ergebnis und „davon Anteil“ folgen sofort; ein Darlehen ohne Objekt steht nicht mehr als Vermietung da; 0,00 ist weder grün noch rot
- Steuer: „Vermietung je Objekt“ zeigt erst die Arten, dann ihre Summe, Negatives rot
- Übersicht und KI-Assistent: Hinweise unter „Offen“ führen dorthin, wo man sie behebt (fehlende Depot-Stände zu Kontostände)
- Übersicht: Vermögensstruktur am iPhone mit Namen und Beträgen; die Zeile „Neue oder unbestätigte Konten“ über den Seiten entfällt („Offen“ nennt sie)
- Bilanz: kleine Grafiken beschriften ihre Linien richtig (97,5T stand als 98T da)
- Cashflow, Planung, Bilanz: laufender Monat und Plan besser lesbar; Bestände in Planmonaten grau; im Gesamtcashflow eine Einheit
- iPhone: Betrag unter Umsätze und Auto-Buchungen ohne seitliches Scrollen im Bild; Namen in Tabellen, Ring und Heatmap umbrochen statt gekürzt
- iPhone: Planung mit der Regel hinter der Marke ihrer Methode, Darlehensplan und Wertentwicklung als Zeilen; Zielkonto unter der Position
- iPhone: Reiterleisten zeigen, dass weitere Reiter folgen; lange Ordnerpfade machen die Seite nicht breiter; Inhaltsverzeichnis der Hilfe antippbar; Seite hinter dem Menü abgedunkelt
- Immobilien: eine leere Kalkulation sagt, was fehlt; LTV, DSCR, IRR und Cash-on-Cash erklären sich im Tooltip; am iPhone Felder beschriftet und Grafik lesbar; „Erste Jahre“ nicht mehr abgeschnitten
- Konten & Regeln: Kontenbaum eines Bereichs zeigt seine Konten; Steuer-Reiter aufgeräumt; „(Vorschlag)“ ganz lesbar; „Offline“ nur einmal je Konto
- Einstellungen: Hinweise sagen richtig, wann Kontor sich von selbst verbindet (Update-Prüfung, KI-Assistent, Preisindex bei „Kaufkraft“, Zertifikat fürs iPhone)
- KI-Assistent: Diktier- und Suchmodell mit Hersteller und Lizenz; „Automatisch prüfen“ wie unter Updates
- Lesbarkeit: Platzhalter, Code, graue Pillen, Seitenleiste und Beträge auf Kacheln mit mehr Kontrast; Überschriften der Hilfe größer
- Texte: ein Wort für dasselbe (Bereich, Darlehen, Offline-Konto, Gegenpartei, Kontostände), Einzahl/Mehrzahl stimmt, Erklärungen stehen im „?“ statt auf der Seite
- Entwicklung: Tests für ungenutzte Texte, Einzahl/Mehrzahl, undefinierte CSS-Variablen und was die Seiten zeigen (Mac und iPhone)

## 3.17.181 (2026-12-01 09:33)
- Zugang: gesperrt bleibt nichts von deinen Daten in der Seite – keine Rückfrage, kein Menü, auch nicht in einem verdeckten Fenster; nach der Anmeldung ist alles wieder da
- Zugang: Getipptes, das beim Sperren noch nicht gespeichert war, bleibt stehen; nach dem Sperren fragt nichts mehr im Hintergrund; ⌘L sperrt auch, wenn der Dienst gerade nicht antwortet
- Zugang: „Nur mit Face ID“ gilt auch ohne Zertifikat und bleibt an, wenn kein iPhone mehr hinzugefügt ist; am Mac lässt es sich immer ausschalten
- Zugang: lädt das Zertifikat nicht, ist Kontor von unterwegs nicht erreichbar statt unverschlüsselt; antwortet Tailscale nicht, steht der Grund da
- Sicherung: vom iPhone ohne das Gedächtnis des Assistenten; ein Belegordner aus einer Sicherung muss an diesem Mac bestätigt sein
- Einstellungspaket: ohne verknüpfte Dateien; Verknüpfungen zu Dateien am Mac lassen sich nur am Mac ändern
- Einstellungen: gleichzeitiges Speichern überschreibt nicht mehr, was der Abgleich nachzieht; beim Verlassen wird gespeichert statt gefragt
- Belege & Exporte: Dateien mit „€“, Gedankenstrich oder zerlegten Umlauten im Namen lassen sich wieder laden; gleichnamige Belege bleiben im Export beide erhalten
- Updates: Neustart erst, wenn alle neuen Dateien da sind; „Freigeben und installieren“ gibt genau die gezeigten Funde frei; jede Änderung an Kontors eigenem Python wird vorher gezeigt
- KI-Assistent: „Vergiss das“, „Merk dir nichts davon“ und „Merk dir das. Ne.“ merken nichts; ist unklar, ob du etwas merken lassen willst, fragt Kontor
- KI-Assistent: eine eigene oder angeheftete Notiz wird erst nach deinem Klick ersetzt, wenn das Neue nicht in deinen Worten steht
- KI-Assistent: mehrere Planregeln auf einer Karte werden alle ausgeführt; Zurücknehmen lässt andere Änderungen stehen
- KI-Assistent: Diagramm zeigt Vermögen und Verbindlichkeiten wie die Antwort daneben; Kontostände für zwei gleichnamige Konten in einer Antwort
- KI-Assistent: Kurzerklärung und Datei ohne Frage führen nichts aus, was nicht angeboten war; Buchungsregeln nur mit Datum JJJJ-MM-TT
- KI-Assistent: „Ältere als ein Jahr löschen“ funktioniert; eine Frage landet nach „Neue Unterhaltung“ nicht in der alten
- Belege lesen: als Betrag gilt nur, was das Summenwort nennt (nie Steuer, Gegebenes, Datum oder Kundennummer) – sonst bleibt er offen; eine Kundennummer ist keine IBAN
- PDF-Tabellen: (-2.500,00) bleibt negativ, Monatsangaben wie 9.2025 bleiben Text; sehr lange Listen in Sekunden gelesen
- CSV: ein Dezimalkomma wird nie zum Spaltentrenner (Miete,850,00 bleibt beisammen und gilt als unsicher); „€ 5,00“ zählt als Zahl
- Modelle: ein Download bricht ab, wenn mehr ankommt als angekündigt, und startet nicht ohne genannte Größe
- Planung: Zins und Tilgung des Darlehens einer Kalkulation stehen genau einmal im Plan – auch neben einem zweiten Darlehen oder wenn die Rate von der Kategorie aufs Darlehenskonto wechselt
- Planung: lässt sich mit deinen Einstellungen nicht rechnen, nennt die Seite den Eintrag; Löschen und „Plan zurücksetzen“ gehen immer
- Planung: eine unverändert verlassene Planzelle wird kein eigener Wert; Monat und „bis“ nur als JJJJ-MM; „nan“, „inf“ und Zahlen über 10 Billionen werden nirgends übernommen
- Cashflow und Planung: gleichnamige Konten bleiben auseinander – eigene Planwerte beim richtigen Konto
- Konten & Regeln: Bereich umbenennen stellt Art und Anteil nicht mehr um; „Konten“ speichern lässt nicht gezeigte Konten stehen und entfernt gelöschte
- Konten & Regeln: „Trotzdem speichern“ rechnet neu; „Zahlungen von“ nennt weitere Zahlungskonten eines Darlehens
- Umsätze & Belege: der Sprung von einer Kategorie unter Cashflow-Positionen blendet danach keine Umsätze mehr aus
- Immobilien: „Szenario löschen“ entfernt nie zwei
- Einrichtung: „Einrichtung abschließen“ führt wieder zur Übersicht
- Oberfläche: schlägt eine Anfrage fehl, steht es da; kein „-0“ mehr; „Noch kein Lauf“ statt „Nichts offen“
- Demo: Einstellungen → Belege speichert wieder
- Gedächtnis: Zugangsdaten werden in jeder Satzstellung erkannt, auch abgekürzt oder buchstabiert; gewöhnliche Sätze über Passwörter, ISIN oder Kostenstellen bleiben
- Sicherung: „Sicherung laden“ nennt, wie viele Notizen draußen blieben; Zurücksetzen löscht immer alles
- Internetsuche: ein Geburtsdatum geht in keiner Schreibweise hinaus; „Abgabefrist 31.7.“ und „Version 3.4.“ gehen wieder
- Kategorisieren: trägt MoneyMoney eine Kategorie erst nach Kontors Wartezeit ein, steht sie nach dem nächsten Abgleich unter „Eingetragen“
- Kategorisieren: Konflikte und wartende Zuordnungen gelten nur für genau den zugeordneten Umsatz und folgen einer umbenannten Kategorie
- Kategorisieren: Hinweise auf verworfene Zuordnungen bleiben, bis du die Seite öffnest; in MoneyMoney von Hand Zurückgenommenes zeigt Kontor nicht weiter an
- Kontostände: eine CSV mit Komma als Trennzeichen wird nie falsch gelesen – Unklares wird mit Grund abgelehnt; Spalten wie „Depotwert“ sind Kontonamen, bei „Betrag“ und „Saldo“ zählt der Saldo
- Cashflow, Steuer: Kontors Markierung im Text einer Bankzahlung macht sie nicht zu Kontors Buchung
- Entwicklung: Push-Prüfung in Gits eigenem Hook; der Guard liest Befehlszeilen Wort für Wort (Force-Push, --no-verify, core.hooksPath in jeder Form gesperrt, auch gekürzt)
- Entwicklung: Sperren für Datenordner, MoneyMoney und Überweisungen gelten für jedes Werkzeug, das den Mac erreicht – auch bei geteiltem Pfad
- Entwicklung: release.py prüft jede Version auf Persönliches, lässt keinen Versions-Commit liegen; verlorene Zeilen gegen alle Versionen seit dem Ausgangsstand
- Entwicklung: auf GitHub ist ein fehlender Browser ein Fehler; QR-Code wird in den Tests wirklich gelesen; nichts im Seitencode, was ein älteres Safari nicht kennt

## 3.17.180 (2026-12-01 08:43)
- Einstellungen: Jeder Wert jeder Einstellung geprüft – ein Wert der falschen Art führt nie mehr zu einem Dienstfehler, sein Standard gilt
- Cashflow-Positionen: ungültige Eingaben mit Meldung abgelehnt
- KI-Assistent: ungültige Einstellungen mit Meldung abgelehnt
- Immobilien: NaN zählt nicht als Betrag
- Start: Zwischenspeicher wird zuverlässig gelesen
- Entwicklung: jeder Wert jeder Einstellung im Nachtlauf (drei Jobs), Stichprobe je Push

## 3.17.179 (2026-12-01 06:37)
- Kategorisieren: steht die Kategorie in MoneyMoney schon, erscheint der Umsatz nicht wieder als offen; Zuordnen während eines Abgleichs geht nicht verloren
- Kategorisieren: nach „Rückgängig“ stimmen Zahlen und Liste sofort
- Kategorisieren: wartende Zuordnung wird nur eingetragen, solange der Umsatz derselbe ist – sonst verworfen und unter Auto-Buchungen genannt; einer umbenannten Kategorie folgt Kontor
- Kategorisieren: ein nicht lesbares Konto hält die übrigen Zuordnungen nicht auf
- Buchungsregeln: Darlehen mit Zahlungskonto in anderer Währung bucht nichts und sagt warum
- Kontostände: CSV mit Tausenderkomma im Betrag abgelehnt statt falsch gelesen
- Steuer: Kaufpreis, Kaufnebenkosten und Kaution zählen weder als Einnahme noch als Ausgabe
- Immobilien: Soll/Ist ohne Fremdwährungskonten (genannt); ein Paket mit falschen Werten ersetzt nichts Eigenes

## 3.17.178 (2026-12-01 05:54)
- Planung: „Wie Vorjahr“ nimmt nie mehr den laufenden Monat – am Monatsanfang stand der Plan ein Jahr später auf 0
- Planung: fester Betrag und Jahresbetrag zählen bei Ausgaben immer als Abfluss
- Planung: unmögliche Monate und Prozentsätze außerhalb −100 bis 1000 mit Meldung abgelehnt
- Planung: Fehler in den Planeinstellungen nimmt Bilanz und Cashflow nicht mehr mit
- Planung: Zahlungen an andere Bereiche senken das geplante Nettovermögen; Kalkulationsdarlehen ohne gebuchte Rate mit Zins und Tilgung
- Cashflow: zwei gleichnamige Konten (etwa zwei Darlehen) haben eigene Zeilen und werden beide geplant
- Cashflow: Rate mit mehrstufiger Kategorie in Tilgung und Zinsen geteilt; Sparen auf ein Konto ohne Kontostände zählt als „ohne Zielkonto“
- Kontostände: „Monat ergänzen“ nimmt nur echte Monate; Paket ohne Planung

## 3.17.177 (2026-12-01 05:25)
- KI-Assistent: merkt sich Zugangsdaten auch in Worten nicht (Passwort als Wort, Seed-Phrase, Tresor-Kombination, PIN in Worten)
- KI-Assistent: „Vergiss …“ und Löschen vergessen auch die ersetzten Fassungen einer Notiz
- KI-Assistent: Vergessenes kommt mit einer älteren Sicherung nicht zurück
- KI-Assistent: „aus der Antwort“ bleibt an der Notiz – auch nach Sicherung, Export und Import
- KI-Assistent: „Import zurücknehmen“ leert auch das Änderungsprotokoll
- Internetsuche: Seiten mit <br/> oder <img/> werden nicht mehr abgeschnitten
- Internetsuche: Datum mit Monatsname („21. November 1990“) geht nicht mehr hinaus
- Internetsuche: Abruf ohne Antwort eigens gemeldet; OpenFIGI ohne Kontor-Kennung und ohne Weiterleitungen

## 3.17.176 (2026-12-01 04:35)
- Kategorisieren: ungültige Umsatz-Nummern mit Meldung abgelehnt statt Dienstfehler
- Bereiche: Anteil über 100 % oder bis 0 als Fehler gemeldet
- Bereiche: Hinweis, wenn die gewählten Konten kein Konto enthalten
- Bilanz: absurde Zahl bei Monate zurück legt Kontor nicht mehr lahm
- Entwicklung: Zufallsfolgen von Bearbeitungen im Nachtlauf

## 3.17.175 (2026-12-01 03:47)
- Updates: Probelauf von Kontors eigenem Python nimmt nur noch zwei feste Aufträge an – ein untergeschobenes Update kann darüber keinen Code starten
- Updates: dieses Update braucht einmal deine Freigabe – ein geprüfter Aufruf hat sich geändert
- Entwicklung: Test gegen den Stand 3.16.100 → 3.17.0 entfernt (alter Aufbau des Programmordners, lief auf GitHub nie)

## 3.17.174 (2026-12-01 03:03)
- Entwicklung: Mac-Test zählt den Download von Kontors Python im neuen Protokollformat
- Entwicklung: Regel – lokaler Zweig der Sitzung wird im Abschluss nicht mehr erwähnt

## 3.17.173 (2026-12-01 02:31)
- Protokoll: jede Internetverbindung als eigene Zeile, farbig hinterlegt – Ziel, Zweck, Ergebnis, Größe, Dauer; nie Suchbegriffe oder Inhalte
- Protokoll: Ansicht „Internet“ zeigt nur die Verbindungen ins Internet
- Protokoll: lange Adressen brechen am iPhone um
- Entwicklung: Test, dass kein Aufruf nach außen am Protokoll vorbeigeht

## 3.17.172 (2026-12-01 01:47)
- Updates: Prüfung vor dem Update meldet jeden neuen Aufrufer des abgeschirmten Internet-Lesers
- Entwicklung: großer Versionssprung erst nach grünem Nachtlauf des neuesten Stands

## 3.17.171 (2026-12-01 01:05)
- Entwicklung: aufgeräumt vor 3.18.0 – toter Code, ungenutzte Texte und CSS entfernt
- Entwicklung: Regeln gekürzt – ohne Herkunft und Datum, Tabelle der Teile in docs/rules/aufbau.md
- Entwicklung: Fahrplan – Erledigtes gestrichen, Prüfungen am echten Gerät zusammengelegt

## 3.17.170 (2026-12-01 00:30)
- iPhone: Felder, Menüs, Knöpfe und Haken wieder so groß wie am Mac – mehr auf einen Blick
- Entwicklung: Prüfung der Tippflächen am iPhone aus dem Rundgang entfernt

## 3.17.169 (2026-11-30 20:28)
- Entwicklung: Auswertungslauf des Assistenten findet die Teile in src/; Regeln nennen die Lage der Dateien

## 3.17.168 (2026-11-30 20:01)
- Entwicklung: Mac-Test findet die Teile in src/

## 3.17.167 (2026-11-30 19:03)
- Updates: Programmordner neu aufgebaut – diese Version neu installieren (install.sh), nicht über die Update-Seite
- Entwicklung: Code nach Bereichen in src/ (server, finance, moneymoney, assistant, documents, access, update, macapp), Hauptordner kompakt

## 3.17.166 (2026-11-30 17:01)
- Entwicklung: Tippflächen-Prüfung am iPhone – zweiter Blick, nennt Verdeckendes

## 3.17.165 (2026-11-30 15:53)
- Updates: Python nur noch in „Verwendete Programme“, Laden und Aktualisieren direkt in seiner Zeile

## 3.17.164 (2026-11-30 13:14)
- Entwicklung: Klickpfade – Bezug zweimal geklickt: wartet auf die neue Markierung

## 3.17.163 (2026-11-30 07:05)
- KI-Assistent: viele Buchungen ohne Kategorie und lange Kategorienliste – Ergebnis nicht mehr abgeschnitten
- Entwicklung: Nachtlauf – verschobene gespiegelte Buchung neben gleichem Betrag: Hinweis „passt nicht mehr“ zählt

## 3.17.162 (2026-11-29 23:13)
- Planung: spätere Zinsänderung aus der Buchungsregel gilt in der Vorschau ab ihrem Datum

## 3.17.161 (2026-11-29 22:47)
- Planung: selbst festgelegte Zinsbasis eines Jahres (Buchungsregel) gilt auch in der Vorschau

## 3.17.160 (2026-11-29 16:31)
- Hilfe: Heatmap (höchstens zehn Positionen) und Ring (Gegenposten) beschrieben, wie sie rechnen

## 3.17.159 (2026-11-29 16:30)
- KI-Assistent: Internetsuche lässt „Q3 2025“, „H1/2026“, „KW 12 2025“ zu
- KI-Assistent: Internetsuche sendet kein Datum mehr in der Form 21/11/1990 oder 1990_11_21

## 3.17.158 (2026-11-29 15:24)
- Planung: Zinsen und Anteile in der Vorschau auf den Cent wie gebucht (kein verlorener halber Cent, Dezember-Rest bei Jahresbasis)

## 3.17.157 (2026-11-29 14:49)
- KI-Assistent: Bezug angeklickt und gleich weitergeklickt – keine falsche Meldung „nicht mehr gefunden“

## 3.17.156 (2026-11-29 07:04)
- Seitenfenster: ✕ am iPhone in der Ecke – deckt Titel und Link darunter nicht mehr ab
- Entwicklung: Nachtlauf – Datenwelten ohne Kategorien oder Buchungen, Klickpfade (Haken mit Label, stehende Spalte, neu gezeichnete Zelle) richtig geprüft

## 3.17.155 (2026-11-29 04:20)
- Farbschemata: Beschreibungen gekürzt auf Farben und Akzent

## 3.17.154 (2026-11-29 04:08)
- Farbschemata: Flanell gleich nach Neutral, dann Onyx
- Farbschemata: Onyx mit geschwungener Kante an der gewählten Seite, Abschnittstitel im Menü in Champagner
- Farbschemata: Onyx dunkel mit dezenter, auslaufender Linie neben dem Menü
- Entwicklung: Test für die Reihenfolge und den Auftritt von Onyx

## 3.17.153 (2026-11-29 03:52)
- Buchungen: Bearbeiten und Verwerfen am iPhone nebeneinander, mit Abstand
- Entwicklung: fix ci (Tippflächen in Buchungen, Safari-Engine)

## 3.17.152 (2026-11-29 03:36)
- Einrichtung: Schritt 1 heißt „App und Design“ (statt „Als App im Dock“)
- Einrichtung: Schritt 1 auch nach dem Einrichten über „Anpassen“ änderbar

## 3.17.151 (2026-11-29 03:31)
- Bilanz: gestapelte Diagramme ohne Fläche zwischen Monaten, in denen eine Position 0 ist
- Entwicklung: Test für die Glättung gestapelter Flächen

## 3.17.150 (2026-11-29 03:21)
- Entwicklung: Kontrastprüfung der Farbschemata vergleicht je Text den niedrigsten Wert

## 3.17.149 (2026-11-29 02:16)
- Farbschemata: neu Onyx und Flanell – schlicht, matt, Old Money für den Dunkelmodus
- Farbschemata: überall die Systemschrift (Messing, Wald, Bordeaux, Signal)
- Farbschemata: Bordeaux mit einfacher statt doppelter Linie um Tabellen und Grafiken
- Farbschemata: gewählte Seite im Menü mit Kante links statt Rahmen (Old Money)
- Oberfläche: Kopfzeile blitzt in Safari auf nicht scrollbaren Seiten nicht mehr auf

## 3.17.148 (2026-11-28 23:53)
- Farbschemata: neues Schema Bordeaux – Old Money ganz matt: Bordeaux, Elfenbein, Gold, goldene Doppellinie um die Karten, ohne Licht und Verlauf
- Farbschemata: keine Kante mehr unter dem Seitentitel – die Kopfzeile ist durchsichtig, Glas erst beim Scrollen
- Farbschemata: weiche Verläufe ohne sichtbare Stufen (Safari, Mac-App)

## 3.17.147 (2026-11-28 22:51)
- Hilfe: Suche nach „anders kategorisiert“ findet den Abschnitt zu Konflikten mit MoneyMoney
- Entwicklung: Hilfesuche im Browser wird vor jeder Version mit geänderter Hilfe geprüft

## 3.17.146 (2026-11-28 19:47)
- Kategorisieren: Konflikte – wartete deine Zuordnung und hast du in MoneyMoney anders kategorisiert, wählst du unter „Konflikte“: MoneyMoney behalten oder deine eintragen
- Übersicht: nennt Konflikte mit MoneyMoney unter Offen
- Entwicklung: doppelte Nachtlauf-Korrektur aus 3.17.138 zurückgenommen (3.17.137 behob es schon)

## 3.17.145 (2026-11-28 19:13)
- Entwicklung: Regeln – Standards nur, wo sie nichts an Dichte kosten; Restliste kleiner Tippflächen muss nicht leer werden

## 3.17.144 (2026-11-28 19:11)
- Einstellungen: Farbschemata mit eigenen Farben für die Positionen (Neutral bleibt), Auftritt mächtiger und ruhiger
- Einstellungen: Old Money – Messing (Marineblau, Creme, Messing) und neu Wald (Racing Green, Elfenbein, Cognac) statt Violett; Serifenschrift, goldene Haarlinien
- Einstellungen: Schrift des Schemas auf allen Seiten; Kopfzeile ohne abgesetzte Fläche
- Entwicklung: Positionsfarben je Schema mindestens so gut unterscheidbar wie in Neutral
- Entwicklung: Test des Gedächtnisses wartet, bis der Blick sicher langsam läuft (fiel unter Last zufällig aus)

## 3.17.143 (2026-11-28 18:50)
- iPhone: Felder, Menüs, Knöpfe, Reiter- und Bereichsleiste und Haken haben Tippflächen von mindestens 44 pt
- Entwicklung: Rundgang tippt am iPhone um jedes Bedienelement; die Restliste zu kleiner Tippflächen darf nur kürzer werden

## 3.17.142 (2026-11-28 18:35)
- Updates: „Verfügbar“ zeigt direkt nach einer Veröffentlichung die neue Version, nie eine ältere als installiert
- Updates: Versionsnummer wird beim Update zuletzt geschrieben – „Installiert“ ist immer vollständig

## 3.17.141 (2026-11-28 18:09)
- Updates: „Freigeben und installieren“ ohne zusätzliche Nachfrage

## 3.17.140 (2026-11-28 18:00)
- Bedienung: Tabellen mit der Tastatur – Tab springt in die Tabelle, Pfeiltasten wechseln die Zelle, Enter oder Leertaste öffnet wie ein Klick (Cashflow, Bilanz, Planung, Umsätze)
- Immobilien: Karten mit Tab und Enter zu öffnen
- Entwicklung: Rundgang prüft auf jeder Seite, dass alles Klickbare mit der Tastatur erreichbar ist

## 3.17.139 (2026-11-28 17:52)
- Einstellungen: Farbschemata mit eigenem Auftritt – Licht hinter der Seite, Glas, Verläufe auf Schaltflächen, eigene Ecken und Schrift (Messing: Serifenschrift, Signal: technische Ziffern), Nettovermögen in der Farbe des Schemas
- Einstellungen: Messing hell mit marineblauer Seitenleiste, Signal hell markiert die gewählte Seite gelb
- Entwicklung: Farbschemata auch im stärksten Licht, auf Glas und in der eigenen Seitenleiste nachgerechnet

## 3.17.138 (2026-11-28 17:47)
- Kapitalfluss: am iPhone zeigt das erste Tippen nach einem Seitenwechsel wieder die Zahlen

## 3.17.137 (2026-11-28 17:42)
- Cashflow: am iPhone zeigt ein einmal angetipptes Feld seine Zahlen erneut, nachdem die Seite verlassen wurde
- Entwicklung: Klickpfade – ein auf der Cashflow-Seite angetipptes Feld zählt auf anderen Seiten nicht mehr mit

## 3.17.136 (2026-11-28 17:31)
- Entwicklung: Gedächtnis-Test unabhängig vom Tempo des Rechners

## 3.17.135 (2026-11-28 17:23)
- Bedienung: jedes Feld, Menü und Diagrammfeld hat einen Namen für VoiceOver und Sprachsteuerung
- Entwicklung: Rundgang prüft auf jeder Seite, dass jedes Bedienelement einen Namen hat

## 3.17.134 (2026-11-28 16:51)
- Bilanz: Achsen der Diagramme nennen keinen Wert mehr doppelt (z. B. −480T, −480T bei großem Stand mit kleiner Schwankung)
- Bereiche: bei sehr vielen Bereichen bleiben die Namen in der Leiste lesbar, die Leiste scrollt; ein sehr langer gewählter Name verdrängt am iPhone die anderen nicht mehr
- KI-Assistent: zwei gleichnamige Konten in einem Bereich lassen sich einzeln ansprechen
- Entwicklung: Datenwelten mit Sonderfällen – Konten über/unter null, negatives und leeres Vermögen, ruhende und geschlossene Konten, 27 Bereiche, ohne Kategorien, ohne Konten, fünfzehn Jahre, Namen mit HTML und Sonderzeichen

## 3.17.133 (2026-11-28 16:09)
- KI-Assistent: Ausgewogen ohne Abschneiden – mittlere Denkstufe des Modells oder eine vorher genannte Grenze

## 3.17.132 (2026-11-28 15:44)
- Einstellungen: Farbschemata Kobalt, Messing, Signal und Violett neben Neutral – je zwei Grundfarben und eine Akzentfarbe, hell und dunkel, je Gerät
- Entwicklung: Farbschemata nachgerechnet (Kontrast, Akzent nie Rot oder Grün) und im Browser geprüft; Vorschau mit --palette

## 3.17.131 (2026-11-28 14:39)
- Cashflow: am iPhone zeigt das erste Tippen auf ein Feld der Heatmap wieder die Zahlen – auch direkt nach dem Schließen des Seitenfensters
- Entwicklung: Klickpfade – zweites Tippen öffnet das Seitenfenster; Bezug auf eine nach geänderten Regeln entfallene Buchung gilt als gemeldet; fester Test für beides

## 3.17.130 (2026-11-28 04:31)
- KI-Assistent: denkt auf Englisch und knapp – schneller, genauer; Antwort weiter auf Deutsch

## 3.17.129 (2026-11-28 04:01)
- Kategorisieren: Stufen der Vorschläge mit je einem Wort – wahrscheinlich, möglich, unsicher
- Kategorisieren: Sammelknopf „Wahrscheinliche übernehmen“, im Filter „Möglich“: „Mögliche übernehmen“

## 3.17.128 (2026-11-28 03:25)
- KI-Assistent: Stopp direkt nach dem Absenden geht nicht mehr verloren

## 3.17.127 (2026-11-28 03:07)
- KI-Assistent: Auslastung unter Einstellungen → Betrieb – Prozessor, Grafikchip, Arbeitsspeicher als Verlauf der letzten zwei Minuten
- KI-Assistent: Prozessoranzeige stimmt (stand immer auf 0 %); gemessen nur, solange die Anzeige zu sehen ist
- KI-Assistent: Einstellungsseite folgt, wenn das Modell von selbst endet oder startet

## 3.17.126 (2026-11-28 02:37)
- KI-Assistent: Vorbereiten der Suche nach Bedeutung im Hintergrund gedrosselt – der Mac bleibt kühler
- KI-Assistent: Unter Suche nach Bedeutung steht, wie weit das Vorbereiten ist
- KI-Assistent: „Stoppen“ hält auch die Arbeit im Hintergrund an, bis zur nächsten Frage oder „Starten“

## 3.17.125 (2026-11-28 02:14)
- Kategorisieren: oberste Stufe der Vorschläge heißt „sehr wahrscheinlich“ statt „sicher“ – auch ein grüner Vorschlag kann falsch sein
- Kategorisieren: Sammelknopf heißt „Sehr wahrscheinliche übernehmen“

## 3.17.124 (2026-11-28 01:49)
- Entwicklung: Test des Stopp-Knopfs im KI-Assistenten auf langsamen Rechnern stabil

## 3.17.123 (2026-11-28 01:23)
- KI-Assistent: unter jeder Antwort zuerst Datum und Uhrzeit, dann die Dauer (ohne Warten auf deinen Klick), dann Nachgedacht, Abfragen, Token/s

## 3.17.122 (2026-11-28 00:57)
- Entwicklung: Fahrplan nennt die richtige Version

## 3.17.121 (2026-11-28 00:56)
- Hilfe: Abschnitt „Tabellen, Schalter und Excel“ aufgelöst – Allgemeines (Monate/Jahre, Excel, Rechtsklick) unter Übersicht, Schalter „Plan“ beim Cashflow

## 3.17.120 (2026-11-28 00:51)
- Kategorisieren: „Auffällig“ zeigt deine Kategorie neben Kontors Vorschlag; jeder Knopf nennt, was danach gilt – „… übernehmen“, „… behalten“, „Andere …“

## 3.17.119 (2026-11-28 00:42)
- Bilanz: kein „?“ mehr neben „Monate / Jahre“ (auch Cashflow, Planung); Hilfe zu Tabellen über die Hilfe von Bilanz und Cashflow

## 3.17.118 (2026-11-27 20:49)
- KI-Assistent: Klick auf den Namen einer Datei im Chat öffnet sie wieder (PDF, Bild, CSV im eigenen Fenster, Excel als Download) – aus dem Arbeitsspeicher, nur in ihrer Unterhaltung
- KI-Assistent: CSV-Dateien in Windows-1252 mit einem ungewöhnlichen Zeichen: € und Umlaute bleiben richtig

## 3.17.117 (2026-11-27 19:45)
- KI-Assistent: Denkt das Modell nach und antwortet nicht, fragt Kontor einmal nach – ohne neues Nachdenken, mit seinen Gedanken
- KI-Assistent: Eine Frage ohne Antwort hängt die Unterhaltung nicht mehr auf – die nächsten Fragen werden wieder beantwortet
- KI-Assistent: Fehler von llama.cpp mitten in der Antwort werden genannt statt „nichts geantwortet“; füllte das Nachdenken den Kontext, steht das da
- KI-Assistent: Dokumente voller Zahlen (BAB, Bilanz) passen sicher in den Kontext – Ziffern zählen als eigene Token
- KI-Assistent: Dieselbe Datei noch einmal angehängt – einmal im Speicher, nicht neu gelesen, in derselben Unterhaltung dieselbe Datei
- Entwicklung: Stand-in für llama.cpp kennt Nachdenken ohne Antwort, Denken bis zum Limit und Fehler mitten im Strom

## 3.17.116 (2026-11-27 19:19)
- Entwicklung: fremde Zeilen ohne Rückfrage ersetzen, wenn ihre Absicht erhalten bleibt – fragen nur, wenn sonst etwas Beabsichtigtes verloren ginge

## 3.17.115 (2026-11-27 19:17)
- Kategorisieren: Zahl der offenen Umsätze in der Seitenleiste – für die dort gewählten Bereiche und den Zeitraum
- Kategorisieren: Zeitraum Von–Bis mit Knöpfen für laufendes Jahr, Vorjahr und Alle statt „Ignorieren vor“ und Jahr – gespeichert, anfangs das laufende Jahr; gilt auch für „Auffällig“
- Übersicht: offene Umsätze ohne Kategorie zählen wie in der Seitenleiste
- Entwicklung: Tests des Push-Schutzes sperren auch, wenn die Veröffentlichung selbst eine Ausnahme hat

## 3.17.114 (2026-11-27 18:46)
- Kategorisieren: neuer Reiter „Auffällig“ – Kategorien, die nicht zu Kontors Vorschlägen passen (grobe Ausreißer), mit Grund
- Kategorisieren: auffällige Kategorie mit einem Klick ändern (in MoneyMoney nach Rückfrage) oder „Passt so“

## 3.17.113 (2026-11-27 18:14)
- Bilanz: Schalter „Kaufkraft“ – Tabelle und alle Grafiken in heutigem Geld: Vergangenheit nach dem Verbraucherpreisindex (ab 1991), Plan nach der Inflation der Planung
- Bilanz: neue Monatswerte des Index holt Kontor bei eingeschaltetem Schalter selbst bei der Bundesbank – fester Weg, abgeschirmt, sendet nichts von dir
- Bilanz: Excel und Druck übernehmen die Kaufkraft
- Entwicklung: Lücke der Prüfung vor dem Update notiert (neue Aufrufer des abgeschirmten Lesers)

## 3.17.112 (2026-11-27 17:51)
- Bilanz: Grafik stapelt Neues außen – ein neues Darlehen kommt unter das alte, das unverändert weiterläuft; Konten mit Vorzeichenwechsel, Wegfallendes und stark Schwankendes außen, Ruhiges an der Nulllinie
- Entwicklung: Test der Stapelreihenfolge (Node)

## 3.17.111 (2026-11-27 16:57)
- Kategorisieren: jeder Vorschlag mit Sicherheitsstufe – grün sicher, gelb wahrscheinlich, rot unsicher –, Gründe am Vorschlag, Filter nach Stufe
- Kategorisieren: Vorschläge auch nach Betrag und Wörtern derselben Gegenpartei, Gegenbuchungen auf deinen Konten, Wörtern anderer Gegenparteien und – mit dem KI-Assistenten – nach Bedeutung
- Kategorisieren: „Alle sicheren übernehmen“ statt „Alle Vorschläge übernehmen“ – nie unsichere
- KI-Assistent: sagt bei offenen Umsätzen, wie sicher Kontors Vorschlag ist

## 3.17.110 (2026-11-27 16:28)
- Einrichtung: „Planung“ nicht mehr in der Einrichtung

## 3.17.109 (2026-11-27 16:02)
- Konten & Regeln: Reiter „Bereiche“ vor „Konten“
- Einrichtung: Cashflow-Positionen nötig und vor den Buchungsregeln – „Übernehmen und weiter“ übernimmt Kontors Vorschläge; „Abgleich“ und „Kategorisieren“ nicht mehr in der Einrichtung

## 3.17.108 (2026-11-27 15:13)
- Updates: Freigabe nur noch, wo etwas nach außen gehen oder Schadsoftware hineinkommen kann – Änderungen an Cashflow, Planung oder Kategorisieren fragen nicht mehr

## 3.17.107 (2026-11-27 14:59)
- Oberfläche: in Safari läuft, was nach einer Antwort des Dienstes kommt, nie mehr mitten in der Größenmeldung des Browsers – kein „ResizeObserver loop“-Fehler mehr, auch abseits des Seitenwechsels
- Entwicklung: jede gelesene Antwort über bodyOf (geprüft); WebKit-Test misst es an api() neben einer direkt gelesenen Antwort

## 3.17.106 (2026-11-27 14:46)
- Einstellungen: „!“ bzw. Punkt auch am Reiter Updates (bzw. KI-Assistent) – Klick auf die Markierung in der Seitenleiste führt direkt dorthin
- iPhone: Reiterleiste zeigt den geöffneten Reiter

## 3.17.105 (2026-11-27 14:23)
- Entwicklung: Seitenwechsel ohne „ResizeObserver loop“ in WebKit (Diagramm-Beobachter der alten Seite getrennt)

## 3.17.104 (2026-11-27 05:00)
- Entwicklung: Nachtlauf über GitHubs Zeitplan um 3:05 deutscher Zeit, ohne eigenen Wecker (GitHubs Verspätung hingenommen)

## 3.17.103 (2026-11-27 00:40)
- Entwicklung: Nachtlauf in einem Workflow – Wecker alle 2 h wartet bis zu 5½ h und startet die Zufallsläufe um 3:05 deutscher Zeit (eigener Nachtstart entfällt)
- Entwicklung: Tests je Version in sechs kürzeren Teilen nebeneinander (rund 9 statt 16 min), Klickpfade nur nachts; jede Testdatei läuft genau einmal (geprüft)
- Entwicklung: Lagebild zählt nur echte Nachtläufe, nicht die Wecker

## 3.17.102 (2026-11-27 00:07)
- Hilfe: „GbR anlegen“ und ähnliche Suchen finden den Abschnitt Bereiche wieder

## 3.17.101 (2026-11-26 18:50)
- Cashflow: erhaltene Zinsen, Dividenden und Gewinnausschüttungen nach DRS 21 unter Investitionen (Zeile Kapitalerträge), nicht mehr im Überschuss – in jedem Bereich; gezahlte bleiben unter Finanzierung
- Cashflow: Vermögensbrücke mit eigenem Schritt Kapitalerträge; Kategorien in beiden Brücken und im Gesamtcashflow aufklappbar
- Planung: Kapitalerträge wie Einnahmen geplant (Steigerung der Einnahmen), bisheriger Plan der Zeile bleibt; Sparquote ohne Kapitalerträge
- Cashflow-Positionen: „Erträge aus Beteiligungen“ und „Beteiligungserträge“ zählen als Kapitalerträge statt als Anlage

## 3.17.100 (2026-11-26 17:24)
- Entwicklung: Klickpfade – Weg in die Demo mit noch laufenden Anfragen der gesperrten Sitzung kein Fehler mehr (Nachtlauf)

## 3.17.99 (2026-11-26 15:06)
- Entwicklung: Zufallsläufe starten jede Nacht zwischen 3 und 4 Uhr (Nachtstart alle 2 h wartet auf 3:05 – GitHubs Zeitplan war 7–9 h verspätet)
- Entwicklung: Lagebild meldet eine ausgefallene Nacht

## 3.17.98 (2026-11-26 03:03)
- Cashflow-Positionen: Hinweis „gemischt?“ bei einer Kategorie mit einzelnen, viel größeren Zahlungen (etwa Kaufpreis oder Darlehensauszahlung neben der Miete) – Klick zeigt sie, „Passt so“ bestätigt sie; auch unter Offen in der Übersicht
- Kategorisieren: „Alle … Umsätze sicher zugeordnet“ mit Tausenderpunkt

## 3.17.97 (2026-11-26 02:35)
- Kategorisieren: Fortschritt über der Liste – wie viele Umsätze sicher zugeordnet sind und welcher Anteil am Betrag (den Rest schätzt der Cashflow), für die gewählten Filter

## 3.17.96 (2026-11-25 18:57)
- Hilfe: Tabellen am iPhone brechen Wörter nicht mehr mitten im Wort
- Oberfläche: kein Skriptfehler der Titelleiste mehr beim Seitenwechsel (iPhone)
- Entwicklung: Klickpfade tippen Formen auf ganzen Pixeln mit Rand (haarfeine Bänder im Flussdiagramm ausgelassen); jeder ResizeObserver wirkt im nächsten Frame (geprüft); gezielte Läufe je Ansicht beschrieben

## 3.17.95 (2026-11-25 14:50)
- Cashflow: in der Heatmap ragt der letzte Monatsname am iPhone nicht mehr in die Spalte „Ø“
- Entwicklung: Klickpfade – eine waagrecht aus dem Bild gescrollte Zelle gilt nicht als anklickbar

## 3.17.94 (2026-11-25 11:51)
- Entwicklung: Nachtlauf startet gegen 4 Uhr deutscher Zeit (3:47, Sommer wie Winter) statt 01:17 UTC

## 3.17.93 (2026-11-25 11:47)
- Hilfe: die Suche findet „Geld unterwegs“ (Geldtransit) und „Kredit“ (manuelle Darlehen) wieder

## 3.17.92 (2026-11-25 03:59)
- Darlehen: Schreibt ein Darlehenskonto nur den Tilgungsanteil einer Rate gut und bucht die Zinsen nicht, teilt Kontor die Rate selbst – die Gutschrift ist die Tilgung, der Rest die Zinsen (bisher: Rate unter „Unklar“, Gutschrift als Wertänderung). Die Rate muss das Darlehen nennen: IBAN, Kontonummer oder ein Wort wie „Darlehen“/„Tilgung“; nichts wird geteilt, wo es nicht eindeutig ist.

## 3.17.91 (2026-11-25 03:40)
- Cashflow: Umbuchungs-Kategorie auch mit Zusatz in Klammern erkannt (etwa „Umbuchung (Tagesgeld)“) – ohne Gegenbuchung offen statt Sonstige Ausgaben
- Immobilien: eine Umbuchung unter der Kategorie der Immobilie zählt im Soll-Ist-Vergleich weder als Miete noch als Kosten

## 3.17.90 (2026-11-25 02:44)
- Cashflow: erhaltene Zinsen auf gewährte Darlehen zählen unter Einnahmen → Kapitalerträge (standen unter Investitionen); gezahlte bleiben unter Finanzierung
- Darlehen: Zinsen ohne Zahlung (endfällig, gestundet, Rate unter den Zinsen) erscheinen als Aufnahme statt als positive Tilgung
- Mietkaution: zählt nicht mehr als Miete – als Kategorie Aufnahme und Tilgung, als Mieter gezahlt Sparen & Anlegen; Hilfe beschreibt das Konto dafür

## 3.17.89 (2026-11-25 02:08)
- Cashflow: eine Zahlung an einen anderen Bereich übernimmt keine von Hand gebuchte Darlehensbuchung mehr, die den Namen eines anderen Zahlers trägt
- Beteiligung: Wert bleibt auch dann auf den Cent genau, wenn eine früher erfasste Buchung der Gesellschaft später datiert ist
- Entwicklung: Klickpfade – zugeklappte Abschnitte gehören nicht zum verglichenen Zustand; Seite wird im nächsten Bild an ihrer Stelle gehalten

## 3.17.88 (2026-11-25 01:26)
- Cashflow: Wertpapierkauf und -verkauf, Sparplan und Festgeld werden auch ohne Kategorie oder mit „Umbuchung“ als Umschichtung erkannt – ins Depot bzw. Festanlagekonto, nicht mehr als Ausgabe oder „Unklar“
- Cashflow-Positionen: jede Umbuchung ohne Gegenbuchung steht unter „Zielkonto je Empfänger“ – einmal das Konto wählen, dann zählt sie dort
- Hilfe: Regeln für Geld auf Konten, die nur Stände haben (Depot, Festanlage, P2P)

## 3.17.87 (2026-11-24 23:38)
- Cashflow: Kaufpreis und Kaufnebenkosten einer Immobilie zählen als Investition, auch unter der Kategorie der Immobilie – nicht mehr als Kosten des Objekts (Cashflow, Soll/Ist, Steuerübersicht)
- Planung: Darlehen und Wert einer Immobilie gehen vom tatsächlichen Kontostand weiter statt auf die Kalkulation zu springen – eine Sondertilgung senkt die geplanten Zinsen
- Cashflow-Positionen: mehr Kategorienamen erkannt (Hypothek, Vorfälligkeit, Tagesgeld, Festgeld; Firma: Reisekosten, Bürobedarf, Porto, Telefon unter Betriebskosten; Hausgeld und Grundsteuer unter „Wohnen“ sind Wohnen)
- Hilfe: Wertpapiere kaufen und verkaufen – Kategorie mit Sparen & Anlegen statt „Umbuchung“

## 3.17.86 (2026-11-24 23:10)
- Entwicklung: Link „Mehr in der Hilfe“ hat einen eigenen Tooltip (Rundgang-Test war seit 3.17.85 rot)

## 3.17.85 (2026-11-24 22:24)
- Hilfe: neue Anleitungen „Darlehen einrichten“ und „Immobilie einrichten“ – Gegenbuchungen, volle Rate, Zinsen, Kaufnebenkosten, Darlehen direkt an den Verkäufer; auch der KI-Assistent findet sie; Links unter Buchungsregeln → Darlehen und bei Immobilien
- Cashflow-Positionen: Kaufnebenkosten und Grunderwerbsteuer zählen als Investition statt unter Wohnen und landen ohne gewähltes Zielkonto nicht mehr beim Depot

## 3.17.84 (2026-11-24 21:25)
- Oberfläche: eine wieder geöffnete Seite steht genau dort, wo sie verlassen wurde – auch wenn Diagramme oder Vorschauen erst danach erscheinen (Bilanz, Cashflow, Übersicht, Hilfe, Buchungsregeln)
- Bilanz: die Zeitraum-Knöpfe eines Diagramms stimmen auch, wenn der gewählte Zeitraum keine Werte hat
- Seitenfenster: ein langer Titel steht neben dem ✕
- Entwicklung: Klickpfade der Nacht – übrige Fehlalarme behoben (Diagrammformen dort anklicken, wo sie gezeichnet sind; „…“ in Knöpfen; Stelle einer Seite nur gegen ihre zuletzt verlassene Ansicht; Demo ohne Einstellungen); neuer Test hält die Funde fest

## 3.17.83 (2026-11-24 21:10)
- Cashflow: Gewinnausschüttung zählt immer als Kapitalertrag, auch von deiner eigenen GmbH oder GbR – der gesunkene Wert der Beteiligung steht als Wertänderung daneben (Ausnahme aus 3.17.77 zurückgenommen)
- Cashflow-Positionen: auch „Gewinnanteil“ als Kapitalertrag erkannt

## 3.17.82 (2026-11-24 20:32)
- Seitenfenster: öffnet sofort wieder, wenn du es mit einem Klick daneben schließt und gleich wieder auf dieselbe Zahl klickst (oder Enter drückst)
- Entwicklung: Nachtlauf – Klickpfade übergehen Zugeklapptes; Tests für Einlagen neben gleich hohen Zahlungen und für Beteiligungen auf den Cent

## 3.17.81 (2026-11-24 20:20)
- Entwicklung: Nachtlauf – Cashflow und Planung laufen je in einem eigenen Job (der gemeinsame wurde jede Nacht nach 240 min abgebrochen, die neuen Planungsfälle liefen nie); Test hält fest: je Job genau ein Zufallstest

## 3.17.80 (2026-11-24 20:15)
- Entschieden: Alte Jahre nicht nachträglich kategorisieren

## 3.17.79 (2026-11-24 19:39)
- Cashflow: Darlehen eines Freundes nimmt nicht mehr die Gegenbuchung einer Zahlung an einen anderen Bereich
- Entwicklung: Nachtlauf (Welten) behoben

## 3.17.78 (2026-11-24 19:11)
- Beteiligungen: Wert auf den Cent genau, auch nach einer nachträglichen Monatsbuchung
- Entwicklung: Nachtlauf (Regelwelten) behoben

## 3.17.77 (2026-11-24 18:34)
- Cashflow: Ausschüttung deiner eigenen Gesellschaft zählt als Entnahme, nicht als Kapitalertrag – ihr Gewinn steckt schon im Wert der Beteiligung; von anderen Gesellschaften weiter Kapitalertrag
- Cashflow-Positionen: Einrichtung, Ausstattung und Haushaltsgeräte unter Lebenshaltung statt Wohnen (in einer Firma Investitionen)
- Cashflow-Positionen: Hinweis „zwischen Bereichen“ an Kategorien mit Ausschüttungen deiner Gesellschaften

## 3.17.76 (2026-11-24 17:51)
- Hilfe: Suche findet jeden Abschnitt

## 3.17.75 (2026-11-24 17:23)
- Cashflow: Kategorie zählt auf jedem Konto, auch auf manuellen – etwa der einbehaltene Teil einer Kaution; ohne Kategorie weiter Wertänderung
- Cashflow: als Verbindlichkeit gebuchte Rechnung zählt bei Fälligkeit in ihrer Kategorie, die Schuld als Aufnahme

## 3.17.74 (2026-11-24 16:31)
- Cashflow-Positionen: Empfohlene Kategorien – Gruppe „Vermietung“ nur für Miete und Kosten je Immobilie
- Cashflow-Positionen: Kauf jeder Anlage (Immobilie, Firmenanteile) samt Notar und Grunderwerbsteuer unter Sparen & Anlegen

## 3.17.73 (2026-11-24 16:04)
- Cashflow: neue Position „Auslagen“ – was du für andere zahlst und erstattet bekommst (etwa Tanken für die Firma), hebt sich auf
- Cashflow-Positionen: erhaltene Gewinnausschüttung als Kapitalertrag vorgeschlagen; private Verkäufe (Kleinanzeigen, eBay) als Sonstige Einnahmen, in einer Firma Umsatzerlöse; Nebeneinkünfte als Arbeitseinkommen
- Empfohlene Kategorien: Auslagen, Sonstige Einnahmen › Verkäufe, Gehalt › Tantieme · Nebeneinkünfte, Kapitalerträge › Ausschüttungen

## 3.17.72 (2026-11-24 15:30)
- Cashflow-Positionen: Empfohlene Kategorien – Darlehen mit Tilgung und Zinsen als eigene, eingerückte Zeilen
- Cashflow-Positionen: Immobilie direkt nach den Ausgaben, Kauf eingerückt; Zeile nennt, wohin Miete, Kosten, Kauf und Darlehen zählen
- Cashflow-Positionen: Tooltip am Spaltenkopf – Zeile = anzulegende Kategorie, grau nur Beispiele; Immobilie: Unterkategorien empfohlen bei Erstattungen

## 3.17.71 (2026-11-24 13:42)
- Übersicht: Vermögensgrafik auch bei gleichbleibendem Betrag richtig (statt leer); Zahlen in den Karten brechen neben dem Assistenten um, statt in die Nachbarkarte zu ragen
- Bilanz: Kopf der ersten Spalte am iPhone zweizeilig – ↑↓ und Auge nicht mehr verdeckt
- Entwicklung: Prüfung aller Versionen seit 3.17.20 – keine verlorene Version; Fahrplan: Platzhalter 3.17.V4 → 3.17.33, tote Verweise berichtigt, Kehrtwende MCP-Dienste und Zweige unter Entschieden nachgetragen
- Entwicklung: Lagebild nennt für einen roten Nachtlauf auch Klickpfade und Datenwelten; Nachtlauf von Hand startbar (fiel am 24.11. aus); Funde des lokalen Nachtlaufs in FOUND_CLICKS und FoundTest
- Entwicklung: jede Testdatei in docs/rules/tests.md; Tests gegen Versions-Platzhalter und tote Dateiverweise im Fahrplan

## 3.17.70 (2026-11-24 12:52)
- Entwicklung: großer Versionssprung prüft mit voller Kraft – je Bereich ein eigener Prüfer, jede geänderte Datei vollständig gelesen

## 3.17.69 (2026-11-24 12:39)
- Entwicklung: Push-Sperre prüft fein, was eine fremde Version in eine Zeile schrieb – zusammengeführte Absätze gehen ohne Ausnahme
- Entwicklung: fremde Zeilen ersetzen nur noch nach Zustimmung des Nutzers

## 3.17.68 (2026-11-24 11:02)
- Cashflow: neue Positionen „Rente & Sozialleistungen“, „Unterhalt & Geschenke“, „Bildung & Betreuung“; „Geschenke & Spenden“ heißt „Unterhalt, Geschenke & Spenden“
- Cashflow-Positionen: bessere Vorschläge nach dem Namen – Minijob, Taschengeld, Sauna, Friseur; Essen auch auswärts unter Lebenshaltung; private Rentenversicherung unter Sparen & Anlegen
- Empfohlene Kategorien: Umschalter Privat | Geschäftlich, je Seite nur ihre Zeilen und Namen

## 3.17.67 (2026-11-24 10:24)
- Entwicklung: Nachtlauf startet wieder (Workflow-Datei); Test gegen „: “ in Werten ohne Anführungszeichen

## 3.17.66 (2026-11-24 07:10)
- Fremdwährung: Beträge von Konten in anderer Währung in keiner Euro-Summe mehr (Steuer, Kategorien, Umsatzsummen, Kategorisieren, KI-Assistent), überall mit ihrem Währungskennzeichen
- KI-Assistent: zu lange Ergebnisse gekürzt statt mitten drin abgeschnitten – er weiß, was fehlt; Bilanzzeilen auch in anderen Bereichen gefunden
- iPhone: lange Namen in Auswahllisten machen die Seite nicht mehr breiter
- Entwicklung: Datenwelten mit Sonderfällen (lange Namen, große Beträge, leere und volle Bereiche, Fremdwährung, Monats- und Jahreswechsel) für Seiten und Assistent, je Push und nachts

## 3.17.65 (2026-11-24 06:04)
- Hilfe: Suche Wort für Wort wie man es sagt – findet Wortformen, springt in den passendsten Abschnitt
- KI-Assistent: findet Hilfe-Abschnitte zu Alltagswörtern zuverlässiger (Kredit, Backup, Handy …)
- Oberfläche: fehlende Tooltips und „?“ ergänzt (Tabellen, kleine Grafiken, Zeitraum, Steuer, Umsatzfilter, Reiter, Schließen)
- Entwicklung: Tests – jedes Bedienelement erklärt, jede Hilfe-Stelle erreichbar, Suchwörter je Funktion

## 3.17.64 (2026-11-24 05:35)
- Menü (iPhone, schmales Fenster): esc schließt es, ein Tipp auf die offene Seite auch; auf der Seite des Assistenten liegt es nicht mehr darunter
- Entwicklung: zufällige Klickpfade jede Nacht – Seiten, Dialoge, Seitenfenster, Bezüge; hell/dunkel, Mac/iPhone, Chromium/WebKit, wechselnde Welten; je Push 3 feste
- Entwicklung: Seitentest wartet nach dem Speichern auf den Zustand statt einer festen Zeit; Demo fragt auf „Kontostände“ keine Wertpapiernamen mehr ab

## 3.17.63 (2026-11-24 05:12)
- KI-Assistent: PDFs gehen als Text und Seitenbilder an das Modell – kurze ganz, lange Seite für Seite („Lese Seite 3 von 30 …“ in den Gedanken)

## 3.17.62 (2026-11-24 04:50)
- Entwicklung: Fahrplan nennt die richtige Version

## 3.17.61 (2026-11-24 04:49)
- Updates: nach dem Installieren sofort Ladebildschirm statt schwarzem Fenster, bis die Anmeldung da ist
- Anmeldung: Touch ID kommt gleich mit der Anmeldeseite, auch direkt nach einem Neustart
- Anmeldung: nach Touch ID nicht mehr zurück zur Anmeldeseite geworfen

## 3.17.60 (2026-11-24 04:25)
- KI-Assistent: Karte einer Änderung zeigt „Bitte prüfen“ bei Zahlen, die nicht im erkannten Text der Bilder und PDFs stehen

## 3.17.59 (2026-11-24 04:06)
- KI-Assistent: liest aus Bildern alles wie aus getipptem Text, auch Zahlen; Abweichungen zur Texterkennung nennt er
- KI-Assistent: nach einem Absturz am Bild startet das Modell zuverlässig neu

## 3.17.58 (2026-11-24 03:46)
- Updates: geänderte Hooks der Entwicklung (.githooks) nicht mehr als Fund gemeldet
- Entwicklung: Update-Prüfung behandelt .githooks wie .claude (Kontors Git läuft ohne Hooks)

## 3.17.57 (2026-11-24 03:32)
- Entwicklung: Einrichtung nutzt die Playwright-Version des Servers – vorhandene Browser passen ohne Download

## 3.17.56 (2026-11-24 03:30)
- Immobilien: ohne Vermietungskategorie verknüpft Kontor die passende Kategorie unter Vermietung/Immobilien selbst (Wort aus dem Namen, Hausnummer muss passen)
- Immobilien: Miete und Objektkosten ohne Kategorie zählen geschätzt zur Immobilie, die der Verwendungszweck nennt, sonst zur einzigen des Bereichs; auch in der Planung
- Cashflow-Positionen: Kategorien-Karte zeigt Vermietung/Objektkosten ohne angelegte Immobilie unter „Je Immobilie“
- Entwicklung: Test der Update-Prüfung vergleicht mit 3.17.12 statt dem wachsenden Stand

## 3.17.55 (2026-11-24 03:15)
- Entwicklung: Sperre für Claude in Chrome und Claude Docs aufgehoben – kaum Ersparnis, nichts soll später fehlen

## 3.17.54 (2026-11-24 03:11)
- Entwicklung: Sitzungszweige werden nie hochgeladen; Löschen auf GitHub geht aus einer Sitzung nicht

## 3.17.53 (2026-11-24 03:10)
- Entwicklung: GitHub-Werkzeuge wieder frei (kosteten keinen Kontext); übrig gebliebene Sitzungszweige werden nach dem Veröffentlichen gelöscht

## 3.17.52 (2026-11-24 03:07)
- Entwicklung: Push auf claude/…-Zweige gesperrt, auf GitHub nur main
- Entwicklung: übrige Zweige löschbar ohne Versionsprüfung; MCP-Bestand in CLAUDE.md

## 3.17.51 (2026-11-24 03:04)
- Entwicklung: GitHub-Werkzeuge (MCP) in Kontor-Sitzungen gesperrt – Code und Veröffentlichen laufen über git

## 3.17.50 (2026-11-24 02:42)
- Entwicklung: Claude Docs in Kontor-Sitzungen gesperrt – weniger Grundlast je Schritt

## 3.17.49 (2026-11-24 02:37)
- Entwicklung: Claude in Chrome in Kontor-Sitzungen gesperrt – weniger Grundlast je Schritt

## 3.17.48 (2026-11-24 02:31)
- Bilanz: Depot mit einem Wertpapier – Verlauf zeigt das Wertpapier mit Namen und ISIN statt „Unbenannt 1“ (Kontostände neu einlesen)

## 3.17.47 (2026-11-24 02:16)
- Entwicklung: Sperre vor dem Push nach Herkunft – bewusst geänderte Zeilen dürfen, beim Konflikt verlorene Zeilen paralleler Chats sperren; Konflikt nennt die neuere Version; kein git reset auf fremden Stand

## 3.17.46 (2026-11-24 02:03)
- Konten & Regeln: Empfohlene Kategorien nur zur Orientierung – keine Zählung „X von Y vorhanden“, kein „fehlt“, je Zeile neutral „keine“

## 3.17.45 (2026-11-24 01:55)
- Automatische Buchungen: eigener Darlehensname in Anführungszeichen (Darlehen „Darlehen Immo A“), auch in Prüfhinweisen
- Entwicklung: Versionskette prüft die Changelog-Uhrzeit gegen die Commit-Zeit

## 3.17.44 (2026-11-24 01:27)
- Entwicklung: Lagebild holt GitHubs Testergebnisse auch ohne gh und meldet es, wenn GitHub nicht erreichbar ist

## 3.17.43 (2026-11-24 01:14)
- Bilanz: Depot mit nur einem Wertpapier – Verlauf ohne Namen aus MoneyMoney zählt zu ihm statt „Unbenannt 1“

## 3.17.42 (2026-11-24 00:48)
- Entwicklung: Abschluss jeder Version mit einem Skript (release.py) – prüfen, daraufsetzen, nummerieren, veröffentlichen in einem Schritt
- Entwicklung: Prüfen in zwei Stufen – englische Hilfe, README, Bilder, Highlights nur beim großen Versionssprung (Skill major)
- Entwicklung: große Dateien nur in Bereichen lesen, Werkzeuge beim Start der Sitzung von selbst, rot auf GitHub behebt der nächste Chat
- Entwicklung: Regeln gestrafft, Fahrplan ohne Erledigtes, Ablehnung „Updates erst bei grünen Tests“ festgehalten

## 3.17.41 (2026-11-24 00:45)
- Cashflow-Positionen: Kategorien-Karte als ein Baum für alle Bereiche, Grundregel als erste Zeile, keine Marken „privat“/„Firma“ mehr; Unpassendes „bei Bedarf“.

## 3.17.40 (2026-11-24 00:26)
- KI-Assistent: Bilder (hochgeladen oder eingefügt) gehen als Ganzes an das Modell – für Aufbau, Stempel, Grafik; Zahlen weiter nur aus der Texterkennung
- KI-Assistent: Bildteil des Modells (etwa 1 GB) kommt mit dem Modell; bei geladenen Modellen per Aktualisieren, ohne das Modell neu zu laden
- KI-Assistent: startet ein Modell mit Bildteil nicht oder fällt es an einem Bild um, geht es ohne Bild weiter – Hinweis unter der Antwort
- Einstellungen: „Verwendete Programme“ nennt den Bildteil beim Modell

## 3.17.39 (2026-11-24 00:30)
- Cashflow-Positionen: „Was Kontor von deinen Kategorien braucht“ immer eingeklappt, auch in der Einrichtung.

## 3.17.38 (2026-11-23 23:45)
- Cashflow-Positionen: Kategorien-Karte zeigt „Je Immobilie“ immer (privat und Firma), allgemeine Zeilen Mieteinnahmen/Objektkosten entfallen.

## 3.17.37 (2026-11-23 23:23)
- Entwicklung: Python 3.9 nur noch für den Starter – der übrige Code läuft und wird getestet im eigenen, aktuellen Python
- Entwicklung: Fahrplan – ganzes Bild an den Assistenten (Upload und Zwischenablage gleich) entschieden

## 3.17.36 (2026-11-23 23:21)
- Entwicklung: Regeln schlanker – Sicherheit im Detail in docs/rules/security.md (je Abschnitt nur bei Bedarf gelesen), Tests in docs/rules/tests.md
- Entwicklung: lokal nur betroffene Tests (tests/affected.py), volle Prüfung auf GitHub; auf GitHub in einem Schritt warten

## 3.17.35 (2026-11-23 23:14)
- KI-Assistent: llama.cpp und Modelle aktualisieren sich von selbst („Automatisch laden“, abschaltbar) – nur wenn der Assistent ruht
- KI-Assistent: Suche nach neuen Versionen ab Werk täglich statt monatlich
- KI-Assistent: von llama.cpp nur Fassungen, die seit zwei Tagen draußen sind, nie eine ältere
- KI-Assistent: startet eine neue llama.cpp-Fassung das Modell nicht, kommt die vorige von selbst zurück
- Entwicklung: vor dem Push nur die betroffenen Tests lokal, die volle Prüfung macht GitHub; kein Warten per Schleife

## 3.17.34 (2026-11-23 23:25)
- Cashflow: Auszahlung unter einer Tilgungs-Kategorie zählt als Darlehensaufnahme, gesondert von der Tilgung; Rücklastschrift bleibt Tilgung.
- Cashflow: Darlehen ohne Konto in MoneyMoney – Abgleich mit der Bilanz geht auf (Zeile „Darlehen ohne Konto“ unter Wertänderungen).
- Cashflow-Positionen: neue Position „Einlagen & Entnahmen“ für Mitgesellschafter – Firma unter Finanzierung, privat unter Beteiligungen.
- Cashflow-Positionen: „Sparen & Anlegen“ heißt in Firmen „Anlagevermögen & Geldanlagen“.
- Cashflow-Positionen: empfohlene Kategorien für private und Firmenbereiche, je Position eine; Kennzeichen „privat“/„Firma“.

## 3.17.33 (2026-11-23 22:48)
- KI-Assistent: Abschirmung ohne jedes Netz – das Modell lauscht auf keiner Adresse mehr, auch nicht innerhalb des Macs (eine Datei im eigenen Ordner statt 127.0.0.1)
- KI-Assistent: gilt auch für Diktieren und die Suche nach Bedeutung; ein llama.cpp, das das nicht kann, wird nicht installiert und nicht gestartet
- KI-Assistent: Tooltip und Hilfe-Abschnitt „Abschirmung“ – was sie verhindert und was nicht
- Entwicklung: macOS-Lauf prüft die Abschirmung der Modelle (Regeln fest, echtes llama.cpp als Bericht); Fahrplan: Modelldienst auf einem zweiten Rechner unter „Offen“

## 3.17.32 (2026-11-23 22:30)
- Einstellungen: speichern sich bei jeder Änderung selbst – kein „Einstellungen speichern“ mehr (MoneyMoney-Sync, Zugang, Belege, Updates, Steuer)

## 3.17.31 (2026-11-23 22:10)
- Anmeldung: wartet nach einem Start höchstens 2 s auf Tailscale, dann geht sie – Kontor braucht Tailscale nicht
- Auto-Buchungen: „Freigeben (n)“ zählt genau die angehakten Buchungen – auch nach dem Neuladen der Seite

## 3.17.30 (2026-11-23 22:05)
- Cashflow-Positionen: „Was Kontor von deinen Kategorien braucht“ als empfohlener Kategorienbaum, gegliedert wie die Positionen, je Gruppe wie am besten aufgestellt.
- Cashflow-Positionen: Investitionen und Finanzierung am besten über Konten in MoneyMoney; „Sparen & Anlegen“ und „Darlehen“ nur bei Bedarf, eine Kategorie reicht.

## 3.17.29 (2026-11-23 21:18)
- KI-Assistent: größere Modelle in mehreren Dateien – jede Datei per SHA-256 geprüft, ein Fortschritt, Platz vorab für alle, eingesetzt erst, wenn alle stimmen
- KI-Assistent: Gruppe „Für einen stärkeren Rechner“ mit Qwen3.8 Flash Next (ca. 94 GB) – sichtbar auf jedem Mac, ladbar erst ab 128 GB Arbeitsspeicher, nie empfohlen
- KI-Assistent: abgebrochener Download steht als „angefangen“ in der Liste – „Weiter laden“ oder „Verwerfen“
- KI-Assistent: „Dateien zeigen“ findet auch Modelle in Unterordnern; mehrere Dateien eines Modells als ein Eintrag
- Entwicklung: Probe im macOS-Lauf erweitert – Links im eigenen Ordner, Dienste anderer Programme nach Liste (nur Bericht)

## 3.17.28 (2026-11-23 21:05)
- Anmeldung: antwortet Tailscale nach einem Start nicht, wartet Touch ID bzw. Passwort am Mac höchstens 20 s (vorher bis ~2 min)
- Anmeldung: Satz „Abgleich und Auto-Buchungen warten auf deine Anmeldung“ entfernt; Untertitel „Dein digitaler CFO.“
- Auto-Buchungen: nach „Keine“ einzeln gewählt – neu errechnete Buchungen sind nicht mehr von selbst mit ausgewählt
- Auto-Buchungen: Klick irgendwo in die Zelle des Hakens setzt oder entfernt ihn
- Einstellungen → Allgemein: „Zahl im Dock“ (wartende Auto-Buchungen oder aus), in der Mac-App
- Entwicklung: mehrere Aufgaben nacheinander statt mit Unteragenten

## 3.17.27 (2026-11-23 20:04)
- KI-Assistent: Tabellen aus PDFs genauer – ein Strich für „nichts“ wird kein Minus, zwei Zahlen nebeneinander nie eine, Spalten verrutschen nicht mehr; Unklares bleibt Text
- KI-Assistent: lange Auswertungen (Wertenachweis über 30 Seiten) vollständig – jede Zeile einmal, jede Zahl steht so im Dokument
- KI-Assistent: Kontor rechnet nach, ob Summenzeilen, Überträge sowie Soll und Haben aufgehen – eine verlesene Zahl oder fehlende Zeile fällt auf
- KI-Assistent: sucht in langen Dateien Zeilen nach Wörtern (Konto, Name) statt Seite für Seite; nennt nichts, was er nicht gelesen hat
- KI-Assistent: CSV-Dateien werden wie Excel als Tabelle gelesen
- KI-Assistent: Summen nennen enthaltene Summenzeilen und Überträge, ausgeblendete Zeilen und Zahlen, die als Text dastehen

## 3.17.26 (2026-11-23 20:10)
- KI-Assistent: Notizen kurz und sinngemäß statt im Wortlaut – Zahlen, Namen, Daten genau
- KI-Assistent: merkt sich auch, was er in der Antwort herausfindet (Tatsache, Grund, Person) – „aus der Antwort“, mit „Zurücknehmen“
- KI-Assistent: Wünsche, Regeln, Pläne nur aus deinen Worten; aus einer Antwort mit Internet-, Beleg- oder Dateitext erst nach Klick
- Einstellungen: Gedächtnis-Liste und Export nennen Notizen aus Antworten

## 3.17.25 (2026-11-23 19:31)
- Cashflow: eine Ausgabe gleichen Betrags (z. B. Versicherung) lässt keine PayPal-Aufladung mehr die Gegenbuchung einer Einlage im Beteiligungskonto nehmen
- Entwicklung: übrige Zufallsfälle der Nacht behoben und fest aufgenommen (Testwelten: Sondertilgung vor schon gebuchtem Monatsend-Zins, verschobene Spiegelbuchung mit neu erfasstem Original)

## 3.17.24 (2026-11-23 19:40)
- Anmeldung: kein „Zugang wird geprüft“ vor dem Festlegen des Passworts; ein während der Prüfung abgeschicktes Passwort geht danach von selbst ab
- Konten: „nicht bilanzieren“ (z. B. Gruppe „Off-Balance“) steht in seinem Bereich statt unter „ohne Bereich“
- Regeln: Kontoauswahl nach Bereich ohne Bereichsnamen hinter den Konten
- Darlehen: Gegenpartei – Tooltip sagt, wofür (Tilgung und Zinsen) und was leer gilt; der Name des Darlehens grau im Feld
- Entwicklung: Regeln für optionale Felder und die Kontoauswahl; ein wackliger Browsertest robuster

## 3.17.23 (2026-11-23 19:16)
- Entwicklung: Tests auf GitHub starten wieder – seit 3.17.21 (anderer Chat) stand `env:` im Schritt „Tests“ doppelt, GitHub lehnte die Datei ab
- Entwicklung: neuer Test prüft alle Workflow-Dateien auf doppelte Schlüssel

## 3.17.22 (2026-11-23 18:45)
- KI-Assistent: Nachdenken lässt der Antwort immer Platz – auch bei kleinem Kontext und „Gründlich“ (keine abgeschnittene Antwort mehr)
- KI-Assistent: vergessene Notiz verschwindet auch aus den Gedanken der Unterhaltung
- KI-Assistent: Ursachen-Abfrage wird bei wenig Platz kleiner statt abgeschnitten
- Entwicklung: Text am Ende des Nachdenkens in den Texten der Oberfläche; Stopp-Test wartet länger

## 3.17.21 (2026-11-23 18:40)
- KI-Assistent: Modellliste ohne „Gründlich/Schnell/Klein“ – Gruppen nach Zweck, damit sie nicht wie die Wahl des Denkaufwands im Chat wirken
- Hilfe: Suche springt zum ersten Fund, ↩/⌘G zum nächsten, ⇧↩/⇧⌘G zum vorigen; „3 von 12“
- Entwicklung: Tests je Push auf vier Rechner je Python verteilt, nur 12 feste Zufallsfälle (nachts 1000), langsamste Tests im Log

## 3.17.20 (2026-11-23 17:50)
- KI-Assistent: „Beenden bei Leerlauf: nie“ heißt „läuft immer“ – Modell startet nach der Anmeldung und jedem Neustart von selbst, unabhängig von der Mac-App
- KI-Assistent: endet es von selbst, startet Kontor es nach ein paar Minuten neu; nach „Stoppen“ aus bis zur nächsten Frage
- Updates: „Jetzt prüfen“ zeigt ein Ladesymbol, bis die Prüfung fertig ist

## 3.17.19 (2026-11-23 17:41)
- KI-Assistent: „Import zurücknehmen“ unter Gedächtnis – nimmt den letzten Import in einem Schritt zurück, nur Notizen, die seitdem nicht geändert, angeheftet oder ersetzt wurden; der Rest bleibt und wird genannt (nur am Mac, im Änderungsprotokoll mit Anzahl)
- KI-Assistent: Gedächtnis-Export – Adressen in Notizen (https://…, www.…, E-Mail) bleiben Text, kein Link
- KI-Assistent: Änderungsprotokoll zeigt eine Frage an Claude ganz (bis 1.000 Zeichen), nicht nur den Anfang

## 3.17.18 (2026-11-23 17:38)
- Entwicklung: Prüfsatz für den Assistenten (`tests/assistant_eval`) – 73 Aufgaben durch den Assistenten auf der Demo-Welt; am Mac mit dem echten Modell
- Entwicklung: Fahrplan – Bildeingabe und Prüfsatz in Kontor unter Offen

## 3.17.17 (2026-11-23 16:41)
- KI-Assistent: sucht Ursachen statt Zeilen aufzuzählen – über Konten, größte Umsätze und Beteiligungen bis in die Gesellschaft dahinter
- KI-Assistent: trennt Belegtes von Vermutetem („vermutlich …, weil …“)
- KI-Assistent: jedes Modell so gefragt, wie sein Hersteller es empfiehlt (Qwen, Gemma)
- KI-Assistent: Gedanken bleiben zwischen den Abfragen einer Antwort erhalten
- KI-Assistent: „Ausgewogen“ denkt vor jeder Abfrage und vor der Antwort (je bis 4.000 Token); Qwen3.8 auf mittlerer Denkstufe
- KI-Assistent: großer Kontext – längere Ergebnisse je Abfrage (Tabellen, Seite, Internet)
- KI-Assistent: wird der Platz knapp, weichen zuerst alte Gedanken und die ältesten Fragen – nicht mehr der ganze Verlauf
- KI-Assistent: verstümmelte Abfrage des Modells beendet die Antwort nicht mehr
- Demo: Kaufnebenkosten der Parkweg GbR – ein Fall für „Warum ist mein Nettovermögen gefallen?“

## 3.17.16 (2026-11-23 15:50)
- Cashflow: Zahlung in einen anderen Bereich nimmt keine von Hand gebuchte Gegenbuchung mehr, die genauso gut zu einer anderen Zahlung ohne IBAN passt – Einlage und Entnahme stimmen auf beiden Seiten überein
- Entwicklung: Zufallsfall der Nacht (754384078) behoben und fest aufgenommen

## 3.17.15 (2026-11-23 15:49)
- KI-Assistent: fragt auf Wunsch Claude (Anthropic) – Stufe 4 der Internetsuche, ein stärkeres Modell, das selbst im Web sucht; nur mit eigenem API-Schlüssel
- KI-Assistent: jede Frage an Claude vorher im ganzen Wortlaut auf der Karte, nie ohne Klick – auch im erlaubten Chat; auf eigene Daten geprüft
- KI-Assistent: Claudes Antwort gilt als fremder Text – danach keine Änderungen im Chat; genannte Quellen lesen erst nach Klick
- Einstellungen: KI-Assistent → Internet – Claude-Schlüssel, Modell (Opus 5.5, Sonnet 5.5, Fable 5.2), Anfragen je Tag (ab Werk 20)
- Einstellungen: Protokoll nennt je Frage an Claude die Token; lange Einträge brechen um statt abgeschnitten zu werden
- Updates: dieses Update braucht deine Freigabe – neuer Weg nach außen (api.anthropic.com, nur mit deinem Schlüssel und Klick), Prüfliste ergänzt

## 3.17.14 (2026-11-23 14:29)
- Entwicklung: macOS-Test des eigenen Pythons – eine Annahme über unsignierte Programme entfernt (geladen, geprüft und probegestartet lief es dort)

## 3.17.13 (2026-11-23 13:50)
- Updates: „Verwendete Programme“ – alles Fremde, das Kontor nutzt, mit Version, Lizenz, Herkunft und ob es abgeschirmt läuft: Python, llama.cpp, jedes Modell, Bordmittel von macOS
- Hilfe: Abschnitt „Verwendete Programme“
- Entwicklung: `components.py` – künftige Bibliotheken brauchen dort einen Eintrag; ein Test verlangt die Lizenz zu jedem Modell der Listen; Platz für Bibliotheken neben Kontors Python reserviert

## 3.17.12 (2026-11-23 13:50)
- Python: Kontor läuft auf Wunsch mit einem eigenen, aktuellen Python 3.15 statt Apples 3.9 (ohne Sicherheitsupdates) – Einstellungen → Updates → Python
- Python: geladen nur nach Klick von GitHub – Prüfsumme, Vergleich jeder Datei, Test mit allen Teilen von Kontor, erst dann umgestellt
- Python: startet es einmal nicht, läuft Kontor sofort mit dem Python des Macs weiter und sagt es – „Erneut versuchen“ lädt es neu
- Installation: richtet das eigene Python gleich mit ein (ohne: `KONTOR_PYTHON=apple`); Deinstallieren entfernt es
- Übersicht: Hinweis, solange das Python des Macs keine Sicherheitsupdates bekommt
- Updates: dieses Update braucht einmal deine Freigabe – Kontor kann jetzt eine Datei von GitHub laden (Python) und sie starten; die Prüfung selbst kennt das neu
- Entwicklung: macOS-Test lädt das echte Python, stellt um, beschädigt es, deinstalliert, aktualisiert von der Version davor

## 3.17.11 (2026-11-23 13:38)
- KI-Assistent: Gedächtnis exportieren – eine Datei zum Lesen (Markdown) mit denselben Notizen als Daten für Programme (JSON); je Notiz Tag, Herkunft, angeheftet, was sie ersetzt hat
- KI-Assistent: Gedächtnis importieren – so eine Datei oder eine Liste mit einer Notiz je Zeile aus einem anderen System; vorab geprüft, ganz oder gar nicht
- KI-Assistent: Importiertes ist gekennzeichnet, nie angeheftet, ersetzt nichts; schon Gemerktes bleibt draußen, Zugangsdaten nie
- KI-Assistent: beides unter Einstellungen → KI-Assistent → Gedächtnis, nur am Mac; im Änderungsprotokoll nur die Anzahl

## 3.17.10 (2026-11-23 10:12)
- Zugang: iPhone mit eigenem Face-ID-Schlüssel (Passkey), am Mac per QR-Code hinzugefügt; Anmeldung mit Face ID
- Zugang: jede Änderung vom iPhone mit Face ID bestätigt; sonst alles wie am Mac – nur Zugang, Updates, Einrichtung des Assistenten, Sicherung laden, Zurücksetzen, Passwort am Mac
- Zugang: Geräteliste am Mac – „Ändern“ je Gerät, „Entfernen“ meldet sofort ab
- Zugang: Kategorien vom iPhone gleich in MoneyMoney; wartende Buchungen vom iPhone freigeben
- Zugang: Tailscale-Prüfung (Tailnet Lock, serve/Funnel) mit Anleitung; gibt serve/Funnel Kontor weiter, ist die Anmeldung am Mac gesperrt
- Sicherheit: über einen Proxy weitergereichte Anfragen abgelehnt – galten vorher als „am Mac“
- Entwicklung: Rundgang in macOS' WebKit zählt jetzt wie jeder Schritt

## 3.17.9 (2026-11-23 06:58)
- KI-Assistent: Modellliste verständlich – Gruppen „Gründlich“, „Schnell“, „Klein“; je Modell wofür es taugt, Hersteller, Lizenz, Größe, Speicherbedarf
- KI-Assistent: je Modell, ob es auf diesem Mac gut, knapp oder nicht läuft – was nicht passt, nennt den nötigen Arbeitsspeicher und lässt sich nicht laden
- KI-Assistent: „empfohlen“ nur das gründlichste Modell, das gut läuft (Qwen3.8 27B) – richtige Antworten vor Tempo; auf kleinen Macs keines
- KI-Assistent: Gemma 4 und kleine Modelle unter „nur für einfache Fragen“; das gewählte Modell wechselt nie von selbst
- Entwicklung: macOS-Lauf prüft mit echtem llama.cpp die Abschirmung über eine Socket-Datei statt 127.0.0.1 (nur Bericht)

## 3.17.8 (2026-11-23 05:49)
- Buchungsregeln: getilgtes oder überzahltes Darlehen – keine Zinsen mehr (auch bei Jahresbasis), Hinweis solange überzahlt; ebenso im Darlehensplan
- Entwicklung: Regel „GitHub ist das einzige Gedächtnis“; Entscheidungen zum iPhone-Zugang und zu überzahlten Darlehen im Fahrplan

## 3.17.7 (2026-11-23 04:42)
- Entwicklung: Entscheidungen vom 23.11. im Fahrplan – KI-Plattform, Claude als Recherche-Stufe, Abschirmung, aktuelles Python, fertige Bibliotheken, Gedächtnis-Export, Tailscale-Prüfung, Antworten vor Tempo

## 3.17.6 (2026-11-23 04:24)
- Planung: Regeln je Bereich, Position und Kategorie – die tiefste gewinnt; Methode und Steigerung (Standard, keine, eigene %) je für sich
- Planung: Kategorien werden geplant – Position = Summe ihrer Kategorien; eigene Werte je Zelle, auch je Kategorie
- Planung: jede Planzahl zeigt im Tooltip, wie sie entsteht – auch für den Rechtsklick des Assistenten
- Planung: Modelle mit einem Klick (Gleichmäßig, Vorsichtig, Wie Vorjahr, Budget); Kennzahlen Sparquote, Reichweite, Zinslast
- Planung: Rückfrage mit Liste, bevor eigene Werte oder Regeln ersetzt würden – behalten oder ersetzen
- Planung: Budget ohne Budget plant Ø 12 Monate statt 0; Kategorien ohne Budget in einer Position ebenso
- Cashflow: Kategorien auch in Planmonaten – Tabelle, Grafiken, Excel
- KI-Assistent: setzt Planregeln (Position, Kategorie, Bereich, Modell) – die Karte nennt, was ersetzt würde

## 3.17.5 (2026-11-23 03:20)
- Updates: Freigabe nur bei echtem Risiko (neuer Weg nach außen, gelockerte Abschirmung, ungelesene Datei, Prüfung selbst geändert)
- Updates: je Eintrag Erklärung in klaren Worten und aufklappbar die betroffenen Zeilen (− entfernt, + neu)
- Updates: geänderte bestehende Wege und der Filter der Internetsuche gebündelt je ein Eintrag; nur Strengeres ohne Freigabe, eine Zeile
- Updates: Prüfung strenger – Dateien in anderer Kodierung, nachträglich geänderte Regeln, versteckte Zeichen werden gefunden
- Updates: dieses Update braucht einmal deine Freigabe – die Prüfung selbst hat sich geändert

## 3.17.4 (2026-11-23 02:50)
- Buchungsregeln: Zins auf den Stand zum Jahresanfang – nur die letzten Monate gelesen und Darlehen im Vorjahr ruhend: im ersten Jahr fehlten die Zinsen
- Entwicklung: Zufallswelten vielfältiger – leere Monate und Jahre, Schübe mit Hunderten Buchungen, stark schwankend, konstant, saisonal, Konten mittendrin auf und zu

## 3.17.3 (2026-11-23 02:14)
- Hilfe: genannte Seiten von Kontor öffnen per Klick direkt die Seite (fett mit ↗) – Sprünge innerhalb der Hilfe bleiben unterstrichen
- Entwicklung: Rundgang in macOS' WebKit (Engine der Mac-App) auf GitHub – jede Seite ohne Skriptfehler, echter Rechtsklick auf eine Zelle

## 3.17.2 (2026-11-23 01:42)
- KI-Assistent: Rechtsklick am Mac nimmt die angeklickte Zelle oder Zahl mit Zeile, Spalte und Beschreibung – nicht mehr nur das Wort, das Safari und die Mac-App beim Rechtsklick markieren (Hauptursache falscher Kurzerklärungen)
- KI-Assistent: Beschreibung kompakter – die angeklickte Stelle ganz, die umliegenden nur in einem Satz
- KI-Assistent: Rechtsklick auf eine Kategorie im geöffneten Ring nennt ihre eigenen Zahlen statt die der Position
- KI-Assistent: Rechtsklick ordnet auch gekürzte Zahlen (420T €) und Veränderungen in Klammern ihrer Bedeutung zu
- KI-Assistent: sagt klar, wenn er nicht weiß, was eine Zahl ist – keine Vermutung als Tatsache
- KI-Assistent: übernommene Kurzerklärung als die des Assistenten gekennzeichnet, nie als Annahme des Nutzers
- KI-Assistent: Gedanken lassen sich schon während des Nachdenkens aufklappen und darin scrollen
- KI-Assistent: Bilder aus der Zwischenablage (⌘V) in den Chat einfügen
- Oberfläche: Rechtsklick-Menü schließt nicht mehr durch ein nachlaufendes Scrollen

## 3.17.1 (2026-11-22 21:43)
- KI-Assistent: kennt jede Stelle jeder Seite – Rechtsklick und Fragen zur Seite wissen, ob eine Zahl Wert des Zeitraums, Anteil oder Veränderung ist
- KI-Assistent: Rechtsklick benennt jeden Teil einer Beschriftung (Betrag, Veränderung), nennt Zeitraum, Plan- und laufende Spalten, Kennzeichen; Achsen und Knöpfe zählen nicht
- KI-Assistent: Werkzeuge mit den Begriffen der Seiten (Vermögen, liquides Vermögen, Prozent nach Größe); Umsatzsuche ohne Kontors eigene Regelbuchungen
- Cashflow: Depotänderung vor dem ersten bekannten Stand eigene Zeile „bis … unbekannt“
- Einstellungen: Speichern behält, was ein anderes Fenster oder Gerät inzwischen geändert hat; beide an derselben Stelle: Hinweis zum Neuladen
- Sperren (⌘L, Leerlauf): Eingetipptes bleibt nach der Anmeldung stehen
- Einrichtung: Passwort bei Doppelklick nur einmal festgelegt; Steuer und Belege erst nach eigener Angabe erledigt
- Auto-Buchungen: Auswahl und Änderungen bleiben beim nächsten Abgleich (neuer Hinweis: abgewählt); zurück zu „mit Freigabe“ nie durch Fehler blockiert
- Zugang: Passwort ändern mit Wiederholung; von unterwegs „Nur ansehen“ in der Seitenleiste
- Seitenfenster: Eingetipptes auch in grauen Feldern erkannt; Esc fragt vorher
- Konten & Regeln: Kontenliste nach dem Abgleich neu; Bereiche zeigen, was unter Konten zugeordnet ist; Auswahl „wie unter Bereiche“
- Konten & Regeln: Zinssätze nur mit lesbarem Datum; Kontostände-Import lehnt verrutschte Spalten ab
- Sicherung: Einstellungen in falscher Form lehnen die Datei ab
- Planung: Ø 12/6 Monate über die bekannten Monate; Darlehensplan zeigt und behält das Modell der Regel; Ereignis- und Immobilienzeilen ohne eigene Methode
- Übersicht: Vermögensstruktur zählt Schulden je Konto (Darlehen im Plus beim Vermögen); Legende nennt „Unklar“
- Immobilien: Soll/Ist mit Restschuld wie in der Kalkulation, grün = besser als geplant
- Steuer: AfA-Feld nur mit eigenem Wert, berechneter grau – Speichern übernimmt ihn nicht mehr als eigenen
- Umsätze: Umbuchungen ohne „ohne Kategorie“; Kategoriepfade lesbar; Filter einer Empfängerzeile ohne „Unklar“
- Hilfe: Planung, Buchungsregeln und laufendes Jahr wie auf den Seiten; Tooltips Geld unterwegs und Heatmap berichtigt
- Entwicklung: „Was wo gepflegt wird“ in CLAUDE.md; Beschreibung jeder Stelle in docs/ui, geprüft von test_ui_docs und dem Rundgang

## 3.17.0 (2026-11-22 18:05)
- Gesamtprüfung aller Versionen seit 3.16.0: Funktionen, Texte, Hilfe, README und Fahrplan gegen den Code geprüft, Gefundenes behoben
- Sicherheit: neu einzurichten – alte Schlüsselbund-Umstellung und Reste älterer Versionen entfernt; Sicherungen und Pakete erst ab 3.17.0
- Anmeldung: „Demo“ wirkt auch bei offener Touch-ID-Abfrage – das Fenster nennt Demo oder echtes Kontor, nie entsteht die andere Sitzung
- Sicherung: vorab ganz geprüft, ganz oder gar nicht; Zugang bleibt wie an diesem Mac; Regeln aus der Sicherung warten auf Bestätigung
- Datenordner: jede Datei atomar geschrieben; beschädigte Einstellungen werden beiseitegelegt statt auszusperren; Erneuern übergeht Beschädigtes
- KI-Assistent: Auto-Buchungen nur genau wie gezeigt, nie aus unbestätigten Regeln; jede Buchung auf der Karte und im Protokoll
- KI-Assistent: Protokoll zeigt jede Änderung Zeile für Zeile; ohne Protokolleintrag kein Abruf
- Gedächtnis: Zugangsdaten strenger erkannt (auch ohne Ziffern, Kartennummern); „Vergiss“ nur mit Befehl und passender Notiz; Vergessenes bleibt vergessen
- Internetsuche: Filter gegen eigene Daten verschärft (Namen mit „und“/Rechtsform, Umschreibungen, wartende Buchungen, eingetragene Stände)
- Abschirmung: Modell, Internet-Leser und Belegleser schreiben nie in Kontors Zwischenordner oder die Modul-Caches der Compiler
- Update-Prüfung: erkennt auch geänderte Filter, Hosts, Abschirm-Regeln und untergeschobene Dateien; im Git-Klon ganzer Stand, nur vom eingestellten Repository
- Buchungsregeln: Zinsen und Anteile exakt gerechnet, kaufmännisch auf den Cent; doppelte Buchungen von Kontor gemeldet
- Tabellen aus PDFs: 12.40 neben 2.500 bleibt Text (außer als Uhrzeit oder Datum)
- Belege: verknüpfte Dateien außer PDF und CSV nur im Finder gezeigt, nie geöffnet
- Mac-App: Fensterknöpfe, wo macOS sie hinsetzt – gleicher Abstand oben und links
- Diktieren: ohne Mikrofonfilter auch kein Pegelausgleich des Systems
- KI-Assistent: Denkaufwand nur noch oben im Panel (keine versteckte Einstellung); Hilfe-Funde nach Bedeutung gekennzeichnet
- Oberfläche: Texte, Pfade und Begriffe vereinheitlicht (de/en), Einzahl/Mehrzahl, Zeiten und Monate einheitlich, Grün im hellen Modus lesbarer
- Hilfe, README und Hilfe-Bilder neu
- Entwicklung: toter Code und ungenutzte Texte entfernt; macOS-Job prüft die Abschirmung von Modell und Internet-Leser

## 3.16.100 (2026-11-22 12:55)
- Entwicklung: Nachtlauf behoben – Zufallswelten bauen keine zwei gleich hohen PayPal-Umbuchungen im Wochenabstand mehr (bleibt bewusst offen); der gefundene Fall läuft bei jedem Test mit
- Entwicklung: Test der gespeicherten Verläufe wartet auf das Speichern (schlug unter Last zufällig fehl)
- Mac-App: Fensterknöpfe bleiben auf Höhe des Seitentitels, auch wenn macOS die Titelzeile neu anordnet (Mac-Prüfung auf GitHub war deshalb zeitweise rot)

## 3.16.99 (2026-11-22 09:19)
- KI-Assistent: findet in Hilfe und Umsätzen auch nach Bedeutung – Funde so gekennzeichnet
- Gedächtnis: Namen in von Hand angelegten Notizen gehen nie in eine Internetsuche (vom Modell erkannt)
- KI-Assistent: eine Frage direkt nach einer Antwort wird nicht mehr abgelehnt, während Kontor noch nachbereitet

## 3.16.98 (2026-11-22 07:34)
- KI-Assistent: sucht bei Bedarf auch in gespeicherten Verläufen – nach Wörtern und Bedeutung
- Verläufe: eigenes verschlüsseltes Suchverzeichnis; aus Unterhaltungen mit Internet- oder Belegtext nur deine Fragen
- Gedächtnis: Vergessenes taucht auch dort nicht wieder auf; gelöschte Verläufe verschwinden aus der Suche
- Entwicklung: Test der Suche nach Bedeutung ohne Wettlauf mit dem Einbetten

## 3.16.97 (2026-11-22 07:05)
- KI-Assistent: Suche nach Bedeutung – drittes, kleines Modell (Qwen3-Embedding 0,6B) unter Einstellungen → KI-Assistent
- Gedächtnis: findet Notizen auch ohne gemeinsames Wort („Ferien“ zu „Urlaub“); ohne das Modell weiter nach Wörtern
- Gedächtnis: Vergleichswerte der Notizen verschlüsselt neben den Notizen, im Hintergrund gemacht, weg mit der Notiz
- Updates: die Prüfung meldet eine geänderte Startzeile der Modelle – das dritte Modell startet nur für Vergleichswerte (--embedding)

## 3.16.96 (2026-11-22 06:21)
- Demo: nur noch mit deiner Anmeldung (Passwort oder Touch ID) – „Demo“ unten auf der Anmeldeseite stellt sie um
- Demo: eigene Umgebung – gesperrt bleibt sie und öffnet wieder wie zuvor; weg nach 2 Stunden ohne Anmeldung, mit neuem Passwort oder beim Neustart
- Demo: Assistent mit deinen Rechten, auch Internet (mit deinem Tavily-Schlüssel, Abrufe auch in deinem Protokoll); eigenes Gedächtnis und eigene Verläufe
- Demo: neue Beispieldaten – Privatperson über 4 Jahre, Muster UG über 2 Jahre, Parkweg GbR mit Immobilie
- Anmeldung: falsches Passwort heißt jetzt „Passwort falsch“ statt „Nicht angemeldet“

## 3.16.95 (2026-11-22 05:49)
- KI-Assistent, Internet: neue amtliche Quellen – Rechtsinformationsportal (auch BFH), Meldungen von BMF, Bundesbank und EZB, OECD, Weltbank, BIZ, Branchenzahlen (Bundesbank, Eurostat)
- Tavily (Stufe 3) auch ohne Konto; eigener Schlüssel optional für mehr Abrufe
- Eine neutrale Kennung an alle Quellen; lehnt eine Quelle ab, steht es auf der Karte

## 3.16.94 (2026-11-22 05:42)
- Diktieren: neue Einstellung „Mikrofonfilter“ – aus: das Mikrofon hört sofort nach dem Klick (statt nach etwa 2 s)
- Diktieren: ohne Filter gleicht Kontor die Lautstärke selbst aus – leise Aufnahmen gelten nicht mehr als Stille
- Diktieren: Protokoll nennt Mikrofonart und Pegel der Aufnahme

## 3.16.93 (2026-11-22 05:38)
- KI-Assistent: zur Frage passende Notizen kommen von selbst mit – auch in anderer Wortform, als Wortteil oder mit Tippfehler
- KI-Assistent: unter der Antwort „Aus deinen Notizen: …“ – worauf sie beruht
- KI-Assistent: sucht bei Bedarf selbst in deinen Notizen
- Gedächtnis: zuletzt genutzte Notizen gehen mit jeder Frage mit; die Suche in der Liste findet auch Wortformen und Tippfehler
- Gedächtnis: Vergessenes verschwindet sofort auch aus der laufenden Unterhaltung

## 3.16.92 (2026-11-22 04:57)
- KI-Assistent: Internet je Chat einmal erlauben – danach vertrauenswürdige Quellen ohne Rückfrage, im Chat sichtbar
- KI-Assistent: Seiten anderer Websites weiter immer einzeln freigeben
- Einstellungen: unter Internet wählbar, welche Quellen und Websites ohne Rückfrage gehen
- KI-Assistent: Scrollleiste langer Adressen unter dem Text statt darüber

## 3.16.91 (2026-11-22 04:50)
- Darlehen: Hinweis, wenn gebuchte Zinsen nicht mehr zu Restschuld oder Zinssatz passen – mit den richtigen Beträgen je Monat
- Darlehen: neue Zinsen rechnen schon so, als wären die genannten angepasst; ab 1 € Abweichung, nicht nach Wartendem oder Doppeltem
- Darlehen: Zinswechsel mitten im Jahr bei Jahresbasis gemeldet (gilt erst ab dem Folgejahr)
- Darlehen: Zinssatz im Buchungstext so genau wie eingegeben

## 3.16.90 (2026-11-22 04:30)
- KI-Assistent: PDF-Tabellen am Mac richtig gelesen – Wörter standen ab der zweiten Zeile an falscher Stelle (der GitHub-Lauf von 3.16.88 war deshalb rot)
- KI-Assistent: einzelne Minuszeichen und Striche in PDFs bleiben in ihrer Zeile

## 3.16.89 (2026-11-22 03:59)
- Belege nur in Kontor: Einstellung „Verweis in MoneyMoney“ entfällt, nie mehr ein Belegpfad im Kommentar eines Umsatzes
- MoneyMoney-Brücke: bei Umsätzen nur noch die Kategorie, alles andere abgewiesen

## 3.16.88 (2026-11-22 03:57)
- KI-Assistent: liest Tabellen aus PDFs und Bildern (BWA, Summenlisten, Wertenachweise) – alle Seiten, zu einer Tabelle zusammengesetzt
- KI-Assistent: Seitenköpfe, Seitenzahlen und wiederholte Tabellenköpfe fallen heraus; Summen rechnet Kontor
- KI-Assistent: Zahlen wie geschrieben (Minus davor, dahinter oder abgesetzt; S/H; fremde Währung) – Unklares bleibt Text
- KI-Assistent: gescannte Seiten über die Texterkennung des Macs, schiefe Scans gerade gerichtet
- Hilfe: Dateien im Assistenten (PDF, Bild, Excel)

## 3.16.87 (2026-11-22 03:31)
- Demo: Kontor zum Vorzeigen mit erfundenen Beispieldaten – klein und hellgrau unten auf der Anmeldeseite, ohne Passwort
- Demo: eigener Ordner und eigene Anmeldung – nie deine Daten, Einstellungen, Belege, Verläufe oder das Gedächtnis des Assistenten
- Demo: fast alles bedienbar, auch der Assistent (dein Modell, ohne Internet); Einstellungen und Einrichtung ausgeblendet
- Demo: „Beenden“ oder die Sperre löscht alles darin; auf dem Gerät und in der iPhone-Offline-Kopie bleibt nichts davon
- Entwicklung: jede Anfrage des Dienstes ist für die Demo erlaubt oder abgelehnt (Test)

## 3.16.86 (2026-11-22 03:19)
- Mac-App: Fensterknöpfe verdecken „Kontor“ nicht mehr, auch wenn die App seit vor dem Update offen ist

## 3.16.85 (2026-11-22 03:12)
- KI-Assistent: seltener Fehler bei „neuere Versionen“ behoben (ein Download endete währenddessen – der GitHub-Lauf von 3.16.81 war deshalb rot)
- Gedächtnis: wartet nach einem Neustart auf die Anmeldung – liest vorher nichts und hält keine Datei für beschädigt

## 3.16.84 (2026-11-22 02:59)
- Entwicklung: GitHub prüft am Mac, dass openssl das Geheimnis über die Pipe bekommt und die Touch-ID-Antwort aus Swift in Python aufgeht

## 3.16.83 (2026-11-22 02:44)
- Sicherheit: Daten erst nach Anmeldung lesbar – Datenschlüssel nur mit Passwort oder Touch ID, danach nur im Arbeitsspeicher; nicht mehr im Schlüsselbund
- Sicherheit: nach Neustart oder Update einmal anmelden (Mac und iPhone); Abgleich und Auto-Buchungen warten, danach laufen sie weiter, auch gesperrt
- Sicherheit: Umstellung bei der ersten Anmeldung mit Passwort; alter Schlüssel erst weg, wenn der neue jede Datei öffnet
- Sicherheit: openssl bekommt das Geheimnis über eine Pipe statt in der Umgebung (für andere Programme unsichtbar)
- Touch ID: öffnet die Daten auch nach einem Neustart (Secure Enclave); Passwort vergessen: beim Ändern altes Feld leer lassen
- Einstellungen: Datenschlüssel erneuern über die Anmeldung, Abbruch wird bei der nächsten Anmeldung abgeschlossen; Zurücksetzen mit Passwort löscht ihn mit
- Entwicklung: vor der Anmeldung ist `app.store.is_open` falsch – nichts darf die Ablage lesen (Zeitplan, Threads, Neues: vorher prüfen); neue verschlüsselte Ordner in `storage.ENC_DIRS`

## 3.16.82 (2026-11-22 02:37)
- Tastenkürzel: ⌘R lädt die Seite neu – wie im Browser, auch in der Mac-App und Safaris Dock-App
- Tastenkürzel: Mit MoneyMoney abgleichen jetzt ⇧⌘R

## 3.16.81 (2026-11-22 02:36)
- KI-Assistent: Gedächtnis, Schritt 2 – merkt sich von selbst, was du ihm sagst und was dauerhaft ist; „Merk dir …“ gilt immer, „Vergiss …“ löscht
- Unter der Antwort: „Gemerkt: …“ mit „Zurücknehmen“, bei Widerspruch „ersetzt: …“; Vergessenes lässt sich zurückholen, solange Kontor läuft
- Nur aus deinen eigenen Worten (auch Eingefügtes, so gekennzeichnet) – nie aus Buchungstexten, Belegen, Dateien, Seiten oder dem Internet
- „Merk dir das“ nimmt die Antwort davor; nach Internet- oder Belegtext in der Unterhaltung erst nach deinem Klick
- Die nächste Frage geht sofort, auch während Kontor noch merkt; von einem Gerät, das nur ansehen darf, wird nichts gemerkt
- Namen in Notizen aus dem Chat benennt das Modell – sie gehen nie in eine Internetsuche

## 3.16.80 (2026-11-22 02:18)
- KI-Assistent: eine Einstellung für die automatische Suche nach neueren Versionen (llama.cpp, Modell, Diktiermodell) – täglich, wöchentlich, monatlich, nie; Standard monatlich
- KI-Assistent: Punkt im Menü für llama.cpp und die Modelle in Gebrauch (keine Sonderregel für llama.cpp mehr); letzte Suche und Fund bleiben über Neustarts
- KI-Assistent: eigener Abschnitt „Aktualisierung“ (Automatisch suchen, Jetzt suchen, Alles aktualisieren) und „Ablage“
- KI-Assistent: Fortschritt beim Laden steht beim richtigen Teil (Diktiermodell unter „Modell zum Diktieren“)
- KI-Assistent: klarere Begriffe – „Programm“, „Modell für Antworten“, „Modell zum Diktieren“, „Diktiermodell“; Tooltips erklären den Unterschied
- Hilfe: Suche nach neueren Versionen, Netzverbindungen von selbst, Prüfung vor dem Update
- Entwicklung: Hilfe-Texte und README ab jetzt mit jeder Änderung; nur Hilfe-Bilder beim großen Versionssprung

## 3.16.79 (2026-11-22 02:10)
- Auto-Buchungen: Zinsen nach einer abgewählten Tilgung warten mit, statt aus dem Saldo ohne sie gebucht zu werden – in der Freigabe „wartet“
- Auto-Buchungen: Kennzeichen „neu“ für Buchungen, die die Neuberechnung dazunimmt, wieder sichtbar
- Entwicklung: Zufallswelten für die Buchungsregeln (Beteiligung, Darlehen, Kontenspiegel), nachts auf zwei weiteren Rechnern

## 3.16.78 (2026-11-22 02:06)
- Diktieren: Knopf wird erst rot, wenn das Mikrofon wirklich hört – nach einer Pause dreht er etwa 2 s (so lange braucht macOS), direkt nach einer Aufnahme sofort
- Diktieren: kein verschluckter Anfang mehr bei der ersten Aufnahme
- Diktieren: Protokoll nennt zusätzlich den Anteil reiner Stille

## 3.16.77 (2026-11-22 02:05)
- Updates: Hauptversion schließt die Schritte davor ab – 3.17 zeigt, was 3.16.1 bis 3.17.0 bringen; die kommende als „in Arbeit“
- Updates: Versionsspanne je Hauptversion beim Aufklappen („Alle 24 Versionen (3.15.1 bis 3.16.0)“); Überblicke neu zugeordnet
- Entwicklung: große Themen der Unterversionen 3.16.x unter „## 3.17“ in HIGHLIGHTS.md

## 3.16.76 (2026-11-22 02:01)
- KI-Assistent: Internetrecherche fragt nur noch einmal – eine Karte mit allen Abrufen, jeder abwählbar, ein Klick gibt sie frei
- KI-Assistent: höhere Stufe als Reserve „nur falls nötig“; bis zu 3 Treffer lesen mit derselben Freigabe, ohne zweite Karte
- KI-Assistent: je Abruf aufklappbar Adresse und Gesendetes; lange Adressen scrollen in ihrer Zeile
- KI-Assistent: Suchwörter mit unsichtbaren Zeichen abgelehnt; gestoppte Abrufe stehen im Protokoll

## 3.16.75 (2026-11-22 02:00)
- Updates: Zusatz „Quelle: main“ entfällt

## 3.16.74 (2026-11-22 02:45)
- Entwicklung: `Store.is_open` („Ablage offen?“) – ohne Schlüssel wirft jedes Lesen/Schreiben `StoreLocked`; wer die Ablage liest, prüft das vorher
- Entwicklung: Schlüsseldatei-Bausteine (Datenschlüssel nur mit dem Passwort verpackt), noch ungenutzt

## 3.16.73 (2026-11-22 01:55)
- Mac-App: Fensterknöpfe auf Höhe des Seitentitels; schmales Fenster mit denselben Abständen wie das breite

## 3.16.72 (2026-11-22 01:40)
- KI-Assistent: Denkaufwand nur noch oben im Assistenten wählbar, je Gerät gemerkt – nicht mehr in den Einstellungen

## 3.16.71 (2026-11-22 01:40)
- KI-Assistent: Gedächtnis, Schritt 1 – Notizen unter Einstellungen → KI-Assistent: hinzufügen, suchen, ändern, anheften, vergessen, alles vergessen; Schalter
- KI-Assistent: jede Frage bekommt angeheftete und neueste Notizen mit (höchstens 1.500 Token, egal wie viel gemerkt ist)
- Gedächtnis: verschlüsselt, in der Sicherung (als „aus einer Sicherung“ gekennzeichnet zurück), nie im Protokoll; Zurücksetzen und Deinstallieren löschen es
- Gedächtnis: nie Passwörter, PINs, TANs, Schlüssel, Kartennummern; erkannte Namen nie in der Internetsuche
- Protokoll der Änderungen: Merken, Ändern, Vergessen mit Zeit und Auslöser – Vergessenes verschwindet auch dort
- Sicherung wiederherstellen: bis 64 MB
- Noch offen: Merken im Chat („Merk dir …“) und Suche

## 3.16.70 (2026-11-22 01:26)
- KI-Assistent: sucht von selbst nach neueren Versionen (llama.cpp, Modell, Diktiermodell) – täglich, einstellbar unter Betrieb; geladen wird dabei nichts
- KI-Assistent: Punkt im Menü bei Einstellungen, wenn es für Modell oder Diktiermodell in Gebrauch Neueres gibt (llama.cpp erst nach zwei Wochen)
- KI-Assistent: „Alles aktualisieren“ lädt alles Gefundene nacheinander; Abbrechen beendet alles
- KI-Assistent: eigene Modelle lassen sich aktualisieren
- Updates: Hinweis bei „Automatisch prüfen“ stimmt wieder (auch die Suche des KI-Assistenten geht von selbst ins Netz)

## 3.16.69 (2026-11-22 01:25)
- Schmales Fenster: Bereichsauswahl mittig
- Mac-App, schmales Fenster: Menü und Seitentitel oben neben den Fensterknöpfen

## 3.16.68 (2026-11-22 01:25)
- Mac-App: Suche schließt mit erneutem ⌘F oder einem Klick daneben
- Mac-App: geschlossene oder geleerte Suche ohne gelbe Markierungen

## 3.16.67 (2026-11-22 01:11)
- Updates: Änderungen je Hauptversion (3.16, 3.15 …) – kurzer Überblick der großen Themen immer sichtbar, einzelne Versionen aufklappbar
- Updates: die neuesten drei Hauptversionen offen, ältere zusammengefaltet; Entwicklungs-Punkte blasser
- Entwicklung: Überblick je Hauptversion in HIGHLIGHTS.md – ein großes neues Thema ergänzt ihn (Regel und Test)

## 3.16.66 (2026-11-22 00:59)
- KI-Assistent: Excel-Tabellen (.xlsx) im Chat lesbar – als Raster mit Zelladressen, Summen rechnet Kontor exakt
- KI-Assistent: Datei ohne Text wird für sich bewertet statt „Lege diesen Beleg ab“; nichts vorgeschlagen
- KI-Assistent: Dateiauswahl zeigt nur lesbare Formate, Tooltip nennt sie; Belege lesen braucht nur das Leserecht
- KI-Assistent: Verlauf zeigt Fragen nur mit Datei wieder an

## 3.16.65 (2026-11-22 00:52)
- Diktieren: Mikrofon wieder mit Echo-, Rausch- und Pegelfilter (behebt verschluckte Anfänge und fehlende Sätze seit 3.16.57)
- Diktieren: Knopf wird rot, sobald der Ton ankommt – kein Warten mehr auf das erste Geräusch
- Diktieren: leise Anfänge bleiben drin (0,8 s vor dem ersten Laut statt 0,25 s), auch leise Sprache zählt

## 3.16.64 (2026-11-22 00:41)
- ⌘F sucht: in der Hilfe und bei Umsätzen im eigenen Suchfeld, sonst in der Mac-App eine Suchleiste (Treffer markiert und gezählt, ⌘G/⇧⌘G, ↩, esc)
- Suchfeld der Hilfe bleibt beim Scrollen sichtbar
- Mac-App-Menü mit Kontors Kürzeln: ⌘R abgleichen, ⌘S sichern, ⌘L sperren, ⌘K Assistent, ⌘1–9 Seiten; Neu laden jetzt ⇧⌘R
- Kürzel in den Tooltips – nur, wo sie wirken (im Browser kein ⌘R/⌘1–9)
- ⌘S speichert auch die Einstellungen (MoneyMoney, Belege)

## 3.16.63 (2026-11-22 00:32)
- Mac-App: Seiten mit denselben Abständen wie im Browser – nur die Fensterknöpfe oben in der Seitenleiste

## 3.16.62 (2026-11-22 00:20)
- Behoben: Kontenspiegel – gespiegelte Buchung verschoben, Original neu eingegeben: nicht mehr doppelt gespiegelt (bis 3 Tage, mit Hinweis)
- Kontenspiegel: abgelehnte Buchungen und von Hand gebuchte Paare werden dabei nie mitgenommen

## 3.16.61 (2026-11-22 00:17)
- Updates: jede neue Version wird vor dem Installieren gelesen – neue Netzzugriffe, Programmaufrufe, Helfer oder Umwege dorthin halten sie an
- Updates: angehaltene Version mit „!“ im Menü, Funde unter Einstellungen → Updates, installiert erst nach deiner Freigabe; unauffällige wie bisher mit einem Klick
- Sicherheit: verknüpfte Dateien öffnen nur als Dokument (Seiten, Skripte und Programme zeigt der Finder); die Oberfläche lädt Dateien nur von Kontor selbst

## 3.16.60 (2026-11-22 00:12)
- Mac-App: keine eigene Titelleiste mehr – Fensterknöpfe in der Seitenleiste, Seitentitel daneben, mehr Platz
- Mac-App: Fenster über die Titelzeile verschieben, Doppelklick wie in macOS eingestellt

## 3.16.59 (2026-11-22 00:03)
- Hilfe: Abschnitt „Internet (nur lesen)“ mit Stufen und Einrichtung des Tavily-Schlüssels; Tooltip mit den drei Schritten

## 3.16.58 (2026-11-22 00:02)
- Behoben: zwei gleich hohe Zahlungen kurz hintereinander – Gegenbuchungen nicht mehr vertauscht, keine falsche „Wertänderung“ oder „unklar“
- Behoben: Handbuchung auf einem Konto eines anderen Bereichs (z. B. „Darlehen von Partnerin“) geht nicht mehr an eine fremde Zahlung gleichen Betrags
- Behoben: gleichartige Zahlungen oder Buchungen am selben Tag werden zugeordnet statt offen gelassen
- Zuordnung: von zwei Zahlungen nimmt die nähere die Gegenbuchung; zwei „Umbuchungen“ passen eher zueinander als zu einer Handbuchung
- Entwicklung: Zufallswelten (1–3 Privatpersonen, bis 4 Firmen, Beteiligungen, Darlehen, PayPal, Miete) – jede Nacht ~3 h neue Fälle
- Entwicklung: feste Liste von Sonderfällen an jeder Art Tag zwischen jeder Art Bereich, bei jedem Testlauf

## 3.16.57 (2026-11-21 23:56)
- Diktieren: neue Einstellung „Sprachmodell starten“ – sofort (mit dem KI-Modell und beim Öffnen des Assistenten) oder erst beim Diktieren; Standard nach Arbeitsspeicher
- Diktieren: Mikrofon ohne Telefonie-Filter (Echo, Rauschen) – kein Warten mehr auf das erste Geräusch, andere Töne werden nicht leiser
- Diktieren: Startzeiten im Protokoll (Mikrofon, Sprachmodell, erstes Geräusch)

## 3.16.56 (2026-11-21 23:50)
- Entwicklung: Gedächtnis des KI-Assistenten im Fahrplan festgelegt (Entschieden)

## 3.16.55 (2026-11-21 23:49)
- Anmeldung: nach einem Update dreht sich „Kontor wird geladen …“ statt eines dunklen Fensters

## 3.16.54 (2026-11-21 23:37)
- Einstellungen → KI-Assistent: „Von wo“ vor „Internet“; Tavily-Schlüssel direkt unter dem Häkchen „Internet“

## 3.16.53 (2026-11-21 23:28)
- KI-Assistent: bei kleinem Kontext (16k) Werkzeuge kompakt (ohne Parameter-Hinweise) – mehr Platz für Frage und Unterhaltung

## 3.16.52 (2026-11-21 23:21)
- KI-Assistent: Stil geschärft – Finanzwahrheit unverblümt, Finanzen/BWL/Rechnungswesen zuerst, mentale Modelle (Psychologie, Spieltheorie, Evolution, Physik) nur wo sie etwas klären, logisch hergeleitet

## 3.16.51 (2026-11-21 23:15)
- KI-Assistent: gespeicherte Verläufe im eigenen Ordner „chats“ im Datenordner; vorhandene ziehen beim Start um
- Einstellungen: Anzahl und Größe der Verläufe, „Ältere als ein Jahr löschen“, Hinweis bei sehr vielen
- Verlaufsliste lädt in Stücken zu 100 („Ältere anzeigen“)
- Sicherheit: neuer Datenschlüssel erfasst auch den Ordner „chats“; Deinstallieren entfernt ihn

## 3.16.50 (2026-11-21 23:05)
- KI-Assistent: beim Nachdenken nur noch „Denkt nach …“ (aufklappbar, mit laufendem Schritt) – fertig wird daraus „Gedanken“

## 3.16.49 (2026-11-21 22:52)
- Belege im Assistenten: Bilder mit transparentem Hintergrund werden vor der Texterkennung auf Weiß gelegt (behebt leeren Text)

## 3.16.48 (2026-11-21 22:46)
- KI-Assistent: Internetsuche nur zum Lesen in drei Stufen – Wikipedia, Gesetze, GLEIF, EZB, Bundesbank, Eurostat / tagesschau, GDELT / Tavily mit eigenem kostenlosen Schlüssel
- Jeder Abruf erst nach deinem Klick; Filter gegen eigene Daten; abgeschirmter Abruf; danach keine Änderungen in derselben Unterhaltung
- Recht „Internet“ ab Werk aus (Einstellungen → KI-Assistent)

## 3.16.47 (2026-11-21 22:45)
- Diktieren: Aufnahme ab dem Klick – sofort lossprechen, auch wenn das Sprachmodell noch lädt; nichts geht verloren
- Diktieren: Knopf dreht, bis das Diktat läuft; erst dann rot, Zeit ab 0:00
- Diktieren: Sprachmodell startet schon beim Klick; startet es nicht, kommt der Fehler sofort

## 3.16.46 (2026-11-21 22:36)
- KI-Assistent: Belege (PDF, Bild) in den Chat ziehen – liest den Text auf diesem Mac, findet den passenden Umsatz, nennt Abweichungen
- Ablegen im Belegordner nach deinem Klick, mit Umsatz verknüpft, zurücknehmbar; Datei nur im Arbeitsspeicher

## 3.16.45 (2026-11-21 22:19)
- KI-Assistent: legt Buchungsregeln an und ändert sie (Darlehen, Beteiligungen, Kontenspiegel) – nach deinem Klick, zurücknehmbar
- Regeln vom Assistenten: ihre Buchungen warten auf Freigabe, bis du die Regel unter Konten & Regeln bestätigst
- Konten & Regeln: Speichern verweigert, wenn sich Regeln inzwischen geändert haben; andere Seiten lassen Regeln unverändert

## 3.16.44 (2026-11-21 22:17)
- Updates: „Neu in …“ zeigt alle Änderungen seit der installierten Version, nicht nur die der neuesten (nach Bezug gruppiert, ohne Entwicklung)

## 3.16.43 (2026-11-21 22:04)
- KI-Assistent: beendet sich ab Werk erst nach 30 Minuten ohne Frage (vorher 10)

## 3.16.42 (2026-11-21 22:03)
- Eigene Mac-App „Kontor“ statt Safaris Dock-App: macOS fragt nur einmal nach dem Mikrofon, danach nie wieder
- Mac-App: Menüleiste (⌘, Einstellungen, ⌘P Drucken, Zoom), Downloads in „Downloads“, Abzeichen im Dock, Darstellung wie in Kontor
- Einstellungen → Allgemein → Als App und Einrichtung Schritt 1: „Mac-App öffnen“
- Deinstallieren entfernt auch die Daten und Freigaben der Mac-App
- Entwicklung: GitHub baut und prüft die Mac-App (Kontor laden, Mikrofon ohne Nachfrage)

## 3.16.41 (2026-11-21 21:56)
- Entwicklung: Nachtlauf auf 6 Rechnern nebeneinander, je ~3 h neue Zufallsfälle; Anzahl in der Zusammenfassung des Laufs

## 3.16.40 (2026-11-21 21:48)
- Behoben: 3.16.32 wiederhergestellt (Ablage der KI-Modelle, Hilfe-Symbole, Texte zu Zurücksetzen und Deinstallieren) – von 3.16.35 versehentlich zurückgesetzt
- Entwicklung: Push-Sperre erkennt auch einen älteren Code-Stand bei richtiger Versionskette (Zeilen der neuesten Versionen verloren)
- Entwicklung: Test des KI-Fensters wartet auf das Zurücksetzen

## 3.16.39 (2026-11-21 21:35)
- Entwicklung: Nachtlauf mit 1000 festen und 1000 jede Nacht neuen Zufallsfällen (~10 min)
- Entwicklung: gefundene Fälle einzeln wiederholbar und danach bei jedem Lauf geprüft

## 3.16.38 (2026-11-21 21:26)
- KI-Assistent: lange Unterhaltungen behalten mehr Fragen im Blick – Nachgelesenes früherer Fragen fällt weg (wird bei Bedarf neu gelesen)

## 3.16.37 (2026-11-21 21:10)
- Entwicklung: Nachtlauf (1000 Zufallsläufe) im Lagebild der Chats; rot behebt ihn der nächste Chat

## 3.16.36 (2026-11-21 21:02)
- KI-Assistent: denkt in der Sprache von Kontor (Gedanken auf Deutsch statt Englisch)

## 3.16.35 (2026-11-21 20:56)
- KI-Assistent: Gedanken und Schritte („Liest die Bilanz“ …) als ein Eintrag; zeigt beim Antworten den laufenden Schritt
- Rechtsklick auf eine Zahl in Grafik oder Karte: Bezug mit Zeile und Wert (etwa „Überschuss: +48.660“) samt Details
- Klick auf den Bezug markiert genau diese Zahl bzw. Zeile (mit ihrem Hinweis), nicht nur die Karte
- Punkt in einer Grafik heißt im Bezug nach Grafik und Stelle (etwa „Nettovermögen · Oktober 2026“)

## 3.16.34 (2026-11-21 20:44)
- Bilanz-Tabelle: Klick auf einen Wert klappt die Zeile zusätzlich auf bzw. zu (Position, Depot, Kennzahlen) – Markierung in der Grafik wie bisher
- Doppelklick/Halten auf einen Wert entfällt dafür
- Auf-/Zuklappen: Seite bleibt stehen, auch wenn sich die Grafik darüber neu aufbaut

## 3.16.33 (2026-11-21 20:30)
- KI-Assistent: schlägt wartende Auto-Buchungen zur Freigabe oder zum Zurückhalten vor – gebucht erst nach deinem Klick, nur am Mac, in MoneyMoney endgültig
- KI-Assistent: was Kontor erst geprüft haben will, gibst du weiter selbst unter Auto-Buchungen frei; Paare werden zusammen zurückgehalten
- KI-Assistent: neues Recht „Auto-Buchungen“ (ab Werk an, jede Buchung erst nach dem Klick)

## 3.16.32 (2026-11-21 20:25)
- KI-Assistent: Ablage von llama.cpp und allen Modellen (auch Diktieren) angezeigt, „Im Finder zeigen“
- KI-Assistent: Hilfe-Symbole bei Programm, Modelle und Ablage
- Zurücksetzen und Deinstallieren sagen, was mit den KI-Modellen geschieht (bleiben bzw. werden gelöscht)

## 3.16.31 (2026-11-21 20:12)
- Einstellungen → KI-Assistent, Mikrofon: in der Dock-App kein falsches „Dauerhaft erlaubt“ mehr – sagt, wann sie wieder fragt, und wie es in Safari ohne Nachfrage geht

## 3.16.30 (2026-11-21 20:03)
- Behoben: KI-Modell fertig geladen – Einstellungen zeigen es sofort, ohne Neuladen
- KI-Assistent: „Dateien zeigen“ erst nach Eingabe eines Repositorys aktiv, mit Hinweis
- Diktieren: Spracherkennungsmodell wählbar, wenn mehrere geladen sind (sonst das genaueste)
- KI-Assistent: Kontext „Automatisch“ nach Arbeitsspeicher (ab 48 GB 64 Tsd., ab 24 GB 32 Tsd. Token), zur Wahl bis 128 Tsd.
- KI-Assistent: Rechte in Gruppen – Lesen (ein Schalter, Hilfe immer), Zeigen, Ändern, Von wo
- KI-Assistent: Ändern (Werte eintragen, Kategorien) an – jede Änderung erst nach deinem Klick

## 3.16.29 (2026-11-21 19:46)
- Sicherheit: „Sicherung wiederherstellen“ übernimmt Update-Quelle, unerlaubte Adressen und fremde Zertifikate nicht mehr aus der Datei
- Sicherheit: eine Sicherung schaltet „Buchen ohne Rückfrage“ und „Verweis in MoneyMoney“ nur aus, nie ein
- Entwicklung: Test listet jeden Weg nach außen – Netz-Zugriffe, Hosts, gestartete Programme; Neues fällt sofort auf

## 3.16.28 (2026-11-21 19:31)
- Entwicklung: GitHub-Prüfung aufgeräumt – nur bei Push auf main, ungenutzte Auslöser und doppelte Prüfungen entfernt
- Entwicklung: Nachtlauf nur noch 1000 Zufallsläufe (Python 3.9), statt alles erneut
- Entwicklung: Mac-Prüfung lädt alle Module (auch Assistent)
- Entwicklung: Touch-ID-Test wartet auf die Anmeldeseite (schlug zufällig fehl)

## 3.16.27 (2026-11-21 19:19)
- Rechtsklick: Gruppe „KI-Assistent“ mit „Kurz erklären“ und „Im Chat fragen“ (ohne „…“)
- „Kurz erklären“: sofort, höchstens zwei kurze Sätze, in einem kleinen Kasten am Mauszeiger – nicht im Chat; „Im Chat weiterfragen“
- Bezug genauer: Stelle in der Grafik unter dem Mauszeiger, Pfad der Zeile, ganze Zeile bei schmalen Tabellen (etwa Umsätze)
- Rechtsklick: Wert, Zeile oder Spalte kopieren (als Tabelle für Excel/Numbers), auch ohne KI-Assistent
- „Grafik drucken …“ auch für Grafiken im Chat
- Behoben: Sprung zurück zu einer Cashflow-Zeile öffnet die Tabelle tief genug

## 3.16.26 (2026-11-21 18:40)
- KI-Assistent: leeres Gespräch zeigt, was offen ist (wie in der Übersicht) – „Erledigen“ stellt dem Assistenten die passende Frage, sonst „Öffnen“

## 3.16.25 (2026-11-21 18:33)
- Entwicklung: GitHub prüft bei jedem Push die Versionskette – jeder Commit hebt VERSION, kein Changelog-Abschnitt geht verloren, oben die eigene Version
- Entwicklung: zweite Sperre vor jedem Push direkt in Claude – holt main selbst, prüft jeden Commit einzeln

## 3.16.24 (2026-11-21 18:12)
- Entwicklung: Push-Sperre – eine Version auf veraltetem Stand kann fremde Versionen nicht mehr löschen

## 3.16.23 (2026-11-21 17:55)
- KI-Assistent: antwortet ab Werk kurz, direkt und inhaltsdicht – widerspricht mit Begründung, ohne Floskeln, Fachwörter kurz erklärt
- KI-Assistent: Denkaufwand mit klarer Bedeutung – Schnell: ohne Nachdenken, Ausgewogen: bis 2.000 Token je Antwort, Gründlich: ohne Grenze; in den Einstellungen mit geschätzter Zeit
- KI-Assistent: unter jeder Antwort „Token nachgedacht · Abfragen · Token/s“, dazu „Denkgrenze erreicht“
- KI-Assistent: Gründlich nicht mehr von der Antwortlänge gedeckelt; Denkgrenze auch mit älteren llama.cpp-Versionen
- KI-Assistent: Änderungsprotokoll zeigt die Zahl der eingetragenen Umsätze richtig
- Entwicklung: Rundgang in der Safari-Engine übersteht das Neuladen nach der Anmeldung (3.16.19 war auf GitHub rot)
- KI-Assistent: Rechtsklick auf Zahl, Zeile, Spaltenkopf, Grafik oder Markierung → „KI-Assistent fragen …“, Bezug vor der Frage; „Grafik drucken …“ bei allen Grafiken (kam ohne Changelog-Eintrag)
- Entwicklung: 3.16.21 und 3.16.22 wiederhergestellt – ein späterer Commit hatte sie überschrieben

## 3.16.22 (2026-11-21 17:48)
- Entwicklung: Skill „Teamleiter“ wieder entfernt – mehrere Aufgaben in einer Nachricht teilt jeder Chat selbst auf (Unteragenten)

## 3.16.21 (2026-11-21 17:43)
- KI-Assistent: nummerierte Listen zählen weiter, auch mit Leerzeilen; Text unter einem Punkt bleibt bei ihm; Liste in der Liste.
- KI-Assistent: breite Tabelle scrollt in ihrem Rahmen, ohne die Zeile darunter zu überdecken.
- KI-Assistent: Weg zur dauerhaften Mikrofon-Freigabe der App im Dock korrigiert (Systemeinstellungen → Datenschutz & Sicherheit).
- Behoben: seltene Fehlermeldung direkt nach der Anmeldung (Einstellungen noch nicht geladen).

## 3.16.20 (2026-11-21 17:33)
- Entwicklung: Lagebild für parallele Chats – zu Beginn jeder Aufgabe, was die anderen veröffentlicht haben, Überschneidungen, Tests auf GitHub
- Entwicklung: Rot auf GitHub behebt nur der Chat, der es verursacht hat (keine doppelten Korrekturen)
- Entwicklung: Tests auf GitHub in zwei Hälften nebeneinander – rund 5 statt 9 Minuten
- Entwicklung: Skill „Teamleiter“ – viele Aufgaben auf mehrere Chats verteilen

## 3.16.19 (2026-11-21 17:20)
- KI-Assistent: schlägt Kategorien für Umsätze ohne Kategorie vor (je Gegenpartei, nur bestehende Kategorien) – eingetragen erst nach deinem Klick, wie unter Kategorisieren
- KI-Assistent: nie über eine inzwischen gesetzte Kategorie; Zurücknehmen nur, was die Karte eingetragen hat (in MoneyMoney nur am Mac)
- KI-Assistent: Karte und Änderungsprotokoll nennen Teil-Ergebnisse (wartet auf den Mac, übersprungen, inzwischen geändert) und die Anzahl
- Entwicklung: Internetsuche entschieden – kostenlos, offizielle Quellen in drei Stufen

## 3.16.18 (2026-11-21 17:11)
- Entwicklung: Ziel und Entscheidungen im Fahrplan per Test gegen Verlust gesichert; Entschiedenes wird nie gelöscht

## 3.16.17 (2026-11-21 16:57)
- KI-Assistent: Einstellungen zeigen beim Sprachmodell, ob das Mikrofon dauerhaft erlaubt ist – sonst der Weg dahin (App im Dock, Safari, iPhone) und „Jetzt freigeben“.

## 3.16.16 (2026-11-21 16:46)
- Entwicklung: Test der Feldbreite beim Diktat unabhängig von der Schriftart (war auf GitHub rot).

## 3.16.15 (2026-11-21 16:16)
- Entwicklung: Ziel geschärft („dein digitaler CFO“) – Leitlinien, Entscheidungen, Offenes in Fahrplan und Regeln
- Entwicklung: Fahrplan neu geordnet – Daten erst nach Anmeldung, KI-Assistent, GbR-Entlastung, Gesellschaften, Planung
- Anmeldung: Untertitel „Dein digitaler CFO“

## 3.16.14 (2026-11-21 16:12)
- Kopfzeile: Seitentitel wird nicht mehr abgeschnitten; Bereiche rücken bei wenig Platz zur freien Seite und kürzen dann die übrigen Namen („…“), der gewählte bleibt ganz; voller Name beim Darüberfahren.
- KI-Assistent: Senden auch während des Diktats – beendet es, schreibt es und schickt die Frage ab.

## 3.16.13 (2026-11-21 15:51)
- KI-Assistent: alle Änderungen einer Antwort auf einer Karte am Ende, ein Klick führt die angehakten aus.
- KI-Assistent: Begründung je Änderung; Protokoll der Änderungen unter Einstellungen → KI-Assistent.
- KI-Assistent: Werte eintragen ab Werk an (jede Änderung erst nach deinem Klick).

## 3.16.12 (2026-11-21 15:09)
- KI-Assistent: Diktat bis zehn Minuten (vorher knapp drei); live in Stücken, am Ende einmal als Ganzes für ein sauberes Transkript.
- KI-Assistent: Stille und Rauschen erreichen das Sprachmodell nicht mehr (keine erfundenen Sätze); Pausen am Rand abgeschnitten.
- KI-Assistent: Diktat kursiv und blasser, solange es läuft; Mikrofon übernimmt, ✕ verwirft (statt Senden).
- KI-Assistent: „+“ im Fragefeld für Dateien (Text, CSV, Code); bei mehreren Zeilen Text über die ganze Breite, Knöpfe darunter.
- Behoben: Aufnahme ließ sich manchmal erst mit dem zweiten Klick beenden.

## 3.16.11 (2026-11-20 20:50)
- KI-Assistent: Diagramme im Chat aus Kontors eigenen Zahlen (Verlauf, Cashflow, Aufteilung) – Werte beim Darüberfahren, Klick zeigt die Zahl in Bilanz oder Cashflow.
- KI-Assistent: Verläufe – Unterhaltungen verschlüsselt gespeichert, wieder öffnen und fortsetzen, einzeln oder alle löschen; Einstellung „Verläufe speichern“ (Standard an), nicht in Sicherungen.
- KI-Assistent: Symbol „Neue Unterhaltung“ als Stift.
- Entwicklung: Installationsprüfung auf dem Mac zählt jetzt mit.

## 3.16.10 (2026-11-20 19:04)
- Behoben: Korrektur aus 3.16.8 (Grafiken beim Aufklappen des Assistenten in Safari) war mit 3.16.9 verloren gegangen – wieder drin.
- Entwicklung: Schutz beim Veröffentlichen, damit kein Chat die Änderungen eines anderen überschreibt.

## 3.16.9 (2026-11-20 18:53)
- KI-Assistent: Lade-Kreisel dreht beim Nachdenken durchgehend (blieb scheinbar stehen).

## 3.16.8 (2026-11-20 18:52)
- Behoben: Fehlermeldung der Safari-Engine beim Aufklappen des Assistenten (Grafiken zeichnen sich im nächsten Bild neu).

## 3.16.7 (2026-11-20 18:42)
- KI-Assistent: Diktat erscheint schon beim Sprechen im Textfeld.
- KI-Assistent: Scrollbalken im Textfeld nur, wenn es etwas zu scrollen gibt.

## 3.16.6 (2026-11-20 18:29)
- KI-Assistent: Mikrofon erscheint gleich nach dem Laden des Sprachmodells (und verschwindet beim Löschen), ohne Neuladen.

## 3.16.5 (2026-11-20 18:16)
- Assistent neben der Seite: die Seite scrollt für sich, Scrollleiste an ihrem rechten Rand statt hinter dem Assistenten; Position bleibt beim Öffnen und Schließen.

## 3.16.4 (2026-11-20 17:25)
- KI-Assistent: Download zeigt Geschwindigkeit und Restzeit.
- Unten links: „KI-Modell lädt · 42 %“ mit Ladesymbol, auf jeder Seite; Klick führt hin, Meldung wenn fertig.
- llama.cpp: auf Apple-Chips immer die passende Version, auch wenn Python übersetzt läuft.

## 3.16.3 (2026-11-20 15:42)
- Behoben: KI-Assistent – llama.cpp ließ sich nicht installieren („keine fertige Version für macos-arm64“); Kontor nimmt jetzt den neuesten Build.
- Einrichtung: „Als App im Dock“ ist Schritt 1, mit Anleitung direkt im Schritt; Kontor erkennt die App und macht dort mit der Einrichtung weiter.
- Erster Start: direkt in die Einrichtung.
- „KI-Assistent“ heißt er jetzt in Einrichtung und Einstellungen; ohne „Alpha“.

## 3.16.2 (2026-11-20 15:04)
- Einrichtung: neuer Schritt „Als App im Dock“; Einstellungen → Allgemein zeigt den Weg (Safari: Ablage → Zum Dock hinzufügen, iPhone: Zum Home-Bildschirm).
- Chrome/Edge: Knopf „Als App installieren“; als App geöffnet gilt der Schritt als erledigt.
- Installation: Hinweis auf die App im Dock.

## 3.16.1 (2026-11-20 11:49)
- Alte Buchungsmarken „#mm-…“ (vor 3.12) und „#kontor-spiegel-…“ zählen nicht mehr als Kontors Buchungen, sondern als deine eigenen.

## 3.16.0 (2026-11-20 07:32)
- Neu: Assistent (Alpha) – Sprachmodell nur auf diesem Mac, ohne Netz; als Fenster neben jeder Seite (✦ oder ⌘K) und als Menüpunkt.
- Assistent: Fragen in normaler Sprache, auch mit eingefügten Zahlen, Tabellen, Code oder abgelegten Textdateien; antwortet in Kontors Sprache; jederzeit stoppbar.
- Assistent liest: Übersicht, Bilanz, Cashflow, Vergleiche, Planung, Steuer, Immobilien, Kategorien, Auto-Buchungen, Offenes, Wertpapiere, Umsätze mit Belegen, Hilfe.
- Assistent zeigt: öffnet die passende Ansicht, filtert Umsätze, hebt Zeilen und Felder hervor.
- Assistent trägt ein: Kontostände, Planwerte, Annahmen, Ereignisse – nur nach Klick auf die Karte, mit „Zurücknehmen“.
- Diktieren: Mikrofon im Fragefeld, eigenes Sprachmodell auf dem Mac, ohne Internet.
- Einstellungen → Assistent: llama.cpp und Modelle laden, aktualisieren, wechseln, löschen; Empfehlung passend zum Arbeitsspeicher; Rechte einzeln; Denkaufwand, Kontext, Leerlauf, Abschirmung.
- Zahlen eingeben: Monatsstände und Planwerte in der Schreibweise der Sprache (1.234,56 bzw. 1,234.56); behoben: falsche Werte bei Tausenderzeichen.
- Buchungsregeln: Konto in anderer Währung → Wert der Beteiligung „unbekannt“ statt 1:1 in Euro; Zinsen kaufmännisch gerundet.
- Sicherheit: Verwendungszweck einer fremden Zahlung macht kein Bankkonto buchbar; Fehlversuche beim Passwort zählen überall; Zugang und „Verweis in MoneyMoney“ nur am Mac einstellbar; Pakete ohne Buchungsschalter.
- Behoben: Zugang – „nur ansehen“ und „Offline-Kopie“ ließen sich nicht umschalten; „Erneut versuchen“ nach einem Ladefehler ohne Wirkung.
- Installation: Standardordner `~/Applications/Kontor`; README kürzer, Einzelheiten in der Hilfe.
- Aufgeräumt: Altlasten und ungenutzter Code entfernt; Hilfe und Bilder auf dem Stand von heute.

## 3.15.23 (2026-11-20 05:30)
- Entwicklung: Rundgang misst erst nach dem Einblenden der Seite (vorher falsche Kontrast-Meldungen auf langsamen Rechnern).

## 3.15.22 (2026-11-20 05:18)
- Entwicklung: Rundgang liest gemischte Farben richtig (keine falschen Kontrast-Meldungen in der Safari-Engine).

## 3.15.21 (2026-11-20 05:07)
- Entwicklung: Rundgang über alle Seiten (hell/dunkel, Mac/iPhone, de/en), Code-Checks, Prüfung auf dem Mac; verständliche Namen der Prüfungen.

## 3.15.20 (2026-11-20 04:28)
- Entwicklung: Zwischenspeicher bleibt klein; GitHub-Bausteine aktuell.

## 3.15.19 (2026-11-20 04:13)
- Entwicklung: Prüfung bei GitHub behält die geladenen Systempakete (schneller, unabhängig vom langsamen Paketserver); scheitert die Einrichtung, bricht sie ab statt ohne Werkzeuge weiterzulaufen.

## 3.15.18 (2026-11-20 03:46)
- Entwicklung: Prüfung bei GitHub wieder schnell und ohne Hänger (feste Systemversion, Paketsperre abwarten).

## 3.15.17 (2026-11-20 03:31)
- Entwicklung: Zeitgrenzen gegen hängende Prüfungen bei GitHub.

## 3.15.16 (2026-11-20 03:22)
- Entwicklung: ein Commit je Version, beginnt mit der Versionsnummer, mit Claude-Version und Link zum Chat.

## 3.15.15 (2026-11-20 02:53)
- Installation: lädt nur noch den aktuellen Stand (5 statt 240 MB), deutlich schneller.
- Installation: blockiert macOS den Hintergrunddienst, öffnet sie die passende Systemeinstellung und wartet, bis er läuft.

## 3.15.14 (2026-11-19 21:26)
- Kontenspiegel: Gegenbuchungen von Hand gelten nur am selben Tag als Paar; mit Tagen Abstand „prüfen“ mit Gegenstück, anfangs abgewählt, nie automatisch.
- Auto-Buchungen: Verwerfen einer Hälfte verwirft beide Seiten auf einmal.

## 3.15.13 (2026-11-19 20:22)
- Kontenspiegel: Gegenbuchungen von Hand mit bis zu 7 Tagen Abstand gelten als gespiegelt (in den Rechenwegen genannt); weiter auseinander oder doppelt zu Kontors Spiegelbuchung: Vorschlag mit „prüfen“, nie automatisch.
- Auto-Buchungen: Bereich unter jedem Konto.
- Ausgaben je Monat: höchster Wert in kräftigster Farbe, Ausreißer gerahmt mit ▲/▲▲/▲▲▲, neu mit ✦; Vorjahresskala bis 100 %.
- Einrichtung: Weg zum nächsten Schritt unter der Verbindung statt oben.

## 3.15.12 (2026-11-19 19:36)
- Bilanz in Jahren: keine grau hinterlegten Jahresspalten mehr.
- Cashflow-Tabelle: Zeilenlinien neben den Namen ohne Versatz (Safari).
- Auto-Buchungen: „alle abwählen“ wählt wirklich alles ab.

## 3.15.11 (2026-11-19 18:43)
- Übersicht: „Vermögensaufbau“ je Baustein (Beteiligungen, Immobilien, Liquidität, Schulden) mit Geldfluss und Wertänderung statt der Kennzahlen.
- Vermögensstruktur: Vorjahresvergleich nur mit bekanntem Stand; kein „neu“, ±0 % nur ohne Veränderung.

## 3.15.10 (2026-11-19 18:20)
- Übersicht: Hover-Infos in allen Grafiken (Monat, Kachel, Schritt der Brücke).
- Updates ersetzen die Dateien direkt, ohne Sicherungsordner; nicht mehr benötigte Dateien werden entfernt.

## 3.15.9 (2026-11-19 17:09)
- Seitenfenster steht immer neben der Seite (die Seite rückt zur Seite); nur bei schmalem Fenster liegt es darüber.

## 3.15.8 (2026-11-19 16:44)
- Übersicht: neue Karte „Kennzahlen“ (Sparquote, Ausgaben je Monat, Reserve, finanzielle Freiheit, Schulden, Eigenkapitalquote); Monatlicher Cashflow nur noch ein Drittel breit.
- Vermögensstruktur: Vermögen | Finanziert durch, je Kachel Betrag und Veränderung zum Vorjahr; Summe „Vermögen“ statt „Bilanzsumme“.
- Nettovermögen: 12 abgeschlossene Monate; Vermögensbrücke ohne laufenden Monat.
- Drucken immer hell.
- Seitenfenster schmaler, schließt per Klick auf den Hintergrund (bei ungespeicherten Eingaben mit Rückfrage).
- „… Buchungen offen“ unter Buchungsregeln anklickbar: Liste im Seitenfenster, Weg zur Freigabe.
- Cashflow-Positionen: Anzahl und Summe anklickbar; „Was Kontor von deinen Kategorien braucht“ mit vorhanden/fehlt, passt sich sofort an.
- Zielkonto: „nicht nötig“, „automatisch: …“ oder „fehlt – bitte wählen“; je Empfänger nur „Bitte wählen“ auszufüllen.
- Kontenspiegel: Warnung bei doppelter Regel, Fehler wenn ein Bankkonto in mehreren Kontenspiegeln steht.
- Cashflow-Tabelle: Auf- und Zuklappen ohne Sprung der Seite.

## 3.15.7 (2026-11-19 15:17)
- Zahlungen zwischen Bereichen mit Gegenbuchung: Zeile „Bereich: Konto“, eingeordnet nach Art des Kontos (Beteiligung, gewährtes Darlehen, Schuld); Darlehen an dich getrennt nach Aufnahme und Tilgung.
- Seitenfenster mit Umsätzen: Tabelle ohne seitliches Scrollen; angeklickte Zahl markiert; würde das Fenster sie verdecken, rückt die Seite zur Seite.
- Neue Szenario-Tests: Einlagen, Unternehmenskauf mit Verkäuferdarlehen, Bank- und Privatdarlehen, Darlehen zwischen Gesellschaften, Auslagen, fällige Rechnungen, Ausschüttung – je Tag, Monats- und Jahreswechsel, zufällig gemischt.

## 3.15.6 (2026-11-19 14:17)
- Einlagen mit Gegenbuchung im Kapitalkonto auch über das Monatsende verbunden (als „Geld unterwegs“).
- Geld unterwegs im laufenden Monat nicht mehr doppelt, wenn eine Buchung nach heute datiert ist.

## 3.15.5 (2026-11-19 13:39)
- MoneyMoney-Sync: Synchronisierung oben, dann Abgleich; Verbindung eingeklappt am Ende, sobald sie steht.
- Einrichtung: „Weiter“ und „Zurück zur Einrichtung“ als schmale Zeile oben (MoneyMoney-Sync, Kontostände).
- Sichern & Zurücksetzen: Erklärungen zu Sicherung und Einstellungspaket im Hilfe-Symbol statt oben; Belegordner anklickbar (zur Einstellung); Zeile Time Machine bündig.
- Belege: Unterordner-Muster nur mit bekannten Platzhaltern in geschweiften Klammern speicherbar.

## 3.15.4 (2026-11-19 13:25)
- Einlagen mit Gegenbuchung im Kapitalkonto: bis 7 Tage Abstand (Wochenende, Feiertage, Kontenspiegel); nächste Buchung zuerst, wöchentliche Einlagen bleiben verbunden.
- Einstellungen → Allgemein: keine Rückfrage mehr wegen ungespeicherter Änderungen.
- Hilfe-Symbol am Seitentitel nennt den Reiter („Belege: …“).

## 3.15.3 (2026-11-19 12:30)
- Cashflow: Einlagen/Entnahmen zwischen deinen Bereichen, die du im eigenen Kapitalkonto gegenbuchst, gehen in dieses Konto – keine Änderung des Nettovermögens, keine Wertänderung mehr (beide Seiten, auch mit Beteiligungsregel).

## 3.15.2 (2026-11-19 04:27)
- „Zuordnen“ heißt jetzt „Kategorisieren“; anfangs nur private Bereiche ausgewählt.
- Einrichtung: Buchungsregeln vor Cashflow-Positionen, Kategorisieren am Ende; „Weiter“ führt zum nächsten Schritt.
- Cashflow-Positionen: Empfohlene Kategorien für MoneyMoney (Checkliste); „Zielkonto“ statt „Angelegt auf“, Erklärung der Reihenfolge; Tooltip zu „Umbuchung“ und „Nicht berücksichtigen“; feste Spaltenköpfe.
- Übersicht in drei Spalten, kleinere Grafiken; Vermögensstruktur als Bilanz-Kacheln mit Eigenkapital und Schulden; „Offen“ rechts unten.
- Verlauf aus Umsätzen: Stand 0 ab Kontoeröffnung laut MoneyMoney, auch vor dem ersten Umsatz.
- Buchungsregeln: Konto in zwei Schritten (Bereich, dann Konto); „Manuelle Darlehen“; Buchungstext „Anteilswertanpassung“.
- Monatlicher Cashflow: Ergebnis-Strich nur innerhalb der Achse.
- Umsätze & Belege: „Kategoriefilter hinzufügen“.
- Hilfe-Symbol am Seitentitel mittig und mit etwas Abstand.
- Hilfe-Texte angepasst.

## 3.15.1 (2026-11-18 22:18)
- Zuordnen (vorher „Kategorien“): kein Schalter fürs Eintragen; Reiter „Eingetragen“ mit Rückgängig; Link zu Cashflow-Positionen.
- Kommandozeile ohne Datenzugriff; Passwort und Deinstallieren nur mit Kontor-Passwort oder Touch ID.
- Drucken (⌘P) mit Grafiken und Kopfzeile; einzelne Grafik per Rechtsklick.
- Übersicht: offene Punkte als Liste unter den Grafiken.
- Hilfe-Symbol neben jedem Seitentitel; Symbole an Grafiken und Tabellen führen zum passenden Absatz.
- Bilanz: Grafik über der Tabelle; Doppelklick/Halten auf Wert klappt auf; Verlauf auch in erster Spalte.
- Ausgaben je Monat: Umschalter Beträge / ± Vorjahr.
- Brücken: Prozent immer mit %, Farbe nur bei Einnahmen/Ausgaben, mehr Ausgaben = + und rot (war vertauscht).
- Cashflow-Grafiken: Tooltips nur Betrag fett; Zeitraumlänge in Ring und Gesamtcashflow; Summe ohne Hover; Ergebnis-Striche dezent gestrichelt; Wertänderungen gedeckter.
- Monatlicher Cashflow: Umschichtungen und Wertänderungen unten wieder sichtbar (Fehler aus 3.15.0).
- Einstellungen: Sprache gilt sofort; Sync-Knöpfe nebeneinander mit Tooltip.
- Protokoll nicht mehr im Menü (Sichern & Zurücksetzen, Synchronisierung, Hilfe).
- Umsätze & Belege: alle Filter immer sichtbar.
- Hilfe und Bilder aktualisiert.

## 3.15.0 (2026-11-18 20:28)
- Neu installieren: Einstellungen und Daten älterer Versionen werden nicht übernommen.
- Übersicht neu: vier Grafiken auf einer Seite, Klick führt in Bilanz oder Cashflow; ohne Tabellen, ohne „Alpha“.
- Datenschlüssel erneuerbar (Einstellungen → Sichern & Zurücksetzen); nie ein neuer Schlüssel über vorhandene Daten.
- Installation in einer Zeile (`install.sh`); `Uninstall.command` deinstalliert wie die App.
- Position „Eigenkapital“ entfällt.
- Interne Namen englisch (Einstellungen, Daten, API, Sicherung, Paket).
- Altlasten und unbenutzte Dateien entfernt.
- Hilfe, README und Bilder aktualisiert.

## 3.14.9 (2026-11-18 17:26)
- Einstellungen → Sicherung: Kontor deinstallieren (Dienst, Kontors Dateien, Protokoll, Schlüssel, Programmordner; Belege, verknüpfte Dokumente, fremde Dateien und MoneyMoney bleiben); Programmordner wird angezeigt.
- Installation: wartet auf Apples Kommandozeilen-Werkzeuge und läuft dann von selbst weiter.

## 3.14.8 (2026-11-18 16:36)
- Deinstallation nennt, wie man die macOS-Freigaben (Automation) entfernt.

## 3.14.7 (2026-11-18 16:24)
- Einrichtung: „Einrichtung abgeschlossen“ vor „Einrichtung prüfen“; ein Hilfe-Tooltip erklärt beide Knöpfe.

## 3.14.6 (2026-11-18 16:03)
- Cashflow-Positionen: Oberkategorie ohne eigene Wahl zeigt „Je Unterkategorie (automatisch)“; eine Wahl dort gilt für die Unterkategorien.

## 3.14.5 (2026-11-18 15:59)
- Einrichtung: bleibt in der Seitenleiste und führt Schritt für Schritt, bis du „Einrichtung abgeschlossen“ drückst; danach wieder einblendbar.

## 3.14.4 (2026-11-18 15:53)
- Konten: Tooltip zur Position erklärt die Wahl (nach Verfügbarkeit, mit Beispielen) statt Kontors Erkennungsreihenfolge.
- Position „Kapitalkonten (Eigenkapital)“ heißt „Eigenkapital“ und steht nur noch zur Auswahl, wo ein Konto sie schon nutzt.

## 3.14.3 (2026-11-18 15:22)
- Cashflow und Planung: Zeilenlinien der festen Namensspalte genau auf Höhe der Zahlen (kein Pixelversatz).

## 3.14.2 (2026-11-18 15:14)
- Brücken: Veränderungen ab 1000 % kurz als Tausender („+2T“).
- Cashflow-Tabelle: Doppelklick oder langes Halten auf eine Zahl klappt die Zeile auf bzw. zu.
- Cashflow-Tabelle: startet mit der Vergangenheit – letzter abgeschlossener und laufender Monat, eine Planspalte erst ab acht Spalten.
- Monatlicher Cashflow: Ergebnis je Monat als kurzer Strich (Nettovermögen deutlich, Bankguthaben dezent); unteres Diagramm etwas höher, ohne Legende; Höhen abgeschnittener Balken darüber statt auf dem Balken.
- Dunkelmodus: Wertänderungen blau statt graublau, Bankguthaben heller – klar unterscheidbar.
- Ausgaben je Monat: im Tooltip Summe rechtsbündig, Vorjahr und Veränderung nebeneinander.
- Gesamtcashflow: Tooltip neben der Grafik auf Höhe des Zeigers (immer sichtbar); neben den Bändern normaler Mauszeiger.
- Vorjahresvergleich: Umschalten hält die Position auch am Seitenende.

## 3.14.1 (2026-11-18 14:22)
- Seitenfenster: zweiter Klick auf dieselbe Zahl schließt es.
- „Abgleich mit der Bilanz“: Klick zeigt Gründe und die Buchungen dahinter.
- „Ausgaben je Monat“: Klick auf einen Namen (auch „Ausgaben gesamt“) zeigt die Umsätze des Zeitraums; Tooltip mit Vorjahr und Linie vor den Unterkategorien.
- Sprung in die Bilanz: Markierung länger, Grafiken richten sich auf den Monat aus.
- Bilanz: Tabelle standardmäßig vor der großen Grafik.
- Vermögensbrücke anfangs zugeklappt; Brücken: weniger Abstand unter dem Titel, Pfeile auf dem iPhone in der Titelzeile.
- Brücken: Tooltip auch auf dem Betrag, rechts neben der Grafik.
- Gesamtcashflow: Titel ohne Zusatz (steht im Tooltip); Tooltip mit genauem Betrag, Anteil, Vorperiode, Veränderung und Unterpositionen (über der Grafik); Klick neben die Bänder klappt alles auf bzw. zu; Anteile dezenter.
- Monatlicher Cashflow: erster und letzter Monat fett; im Tooltip „=“ vor den Ergebniszeilen; Monat unter dem Zeiger in der Tabelle leicht markiert.
- Vorjahresvergleich: Umschalten Ausgaben/Einnahmen hält die Position.
- Immobilien: Kennzahlen und Mieterhöhungen mit Dezimalkomma, „Mon.“ übersetzt.
- Testdaten: erfundene Immobilienzahlen; Hilfe-Bilder erneuert.

## 3.14.0 (2026-11-18 06:40)
- Gesamtprüfung: Tests mit 1000 Zufallsläufen, alle Seiten hell/dunkel auf Mac und iPhone, Hilfe, Tooltips, README und Hilfe-Bilder aktualisiert.
- Cashflow-Tabelle: jede Zahl zeigt die Umsätze dahinter (auch zusammengefasste Zeilen wie „Unklar“); auf- und zuklappen nur über den Namen.
- Sicherheit: Update-Quelle nur am Mac änderbar und angezeigt, wenn sie abweicht; Protokoll ohne Fehlertexte abgelehnter Anfragen; Parameter geprüft.
- iPhone: Hilfe nicht mehr breiter als der Bildschirm; Auto-Buchungen kompakter.
- Umsätze & Belege: Knöpfe in einer Zeile.
- Testdaten neutralisiert.

## 3.13.34 (2026-11-18 05:39)
- Umsätze hinter einer Zahl immer im Seitenfenster, auch bei „Unklar“.
- Update installieren ohne Rückfrage.
- Gesamtcashflow: Bänder behalten ihre Farbe und blassen erst kurz vor der Mitte aus.
- Vermögensbrücke: Zinsen, Einlagen/Entnahmen ohne Farbpunkt; Ring: Kategorien in eigener Farbe (Indigo-Stufen).
- Monatlicher Cashflow: Skalen senkrecht zoombar (ziehen/scrollen, Klick setzt zurück), gekappte Balken beschriftet.
- Sprung zur Bilanz: Tabelle scrollt zum Monat (auch frühere Jahre, Planmonate).
- Unklar: Lastschrift auf eine umgezogene Karte (alte IBAN) wird gepaart.

## 3.13.33 (2026-11-18 04:39)
- Vermögensbrücke: „Überschuss“ und „Zinsen“ statt „Gespart“.
- Monatlicher Cashflow: ohne Vorjahresbalken; Tooltip ohne Zeilen mit 0,00.
- Tabelle: „Veränderung Bankguthaben“ ohne Farbpunkt.
- Gesamtcashflow: Farbe in der Mitte je Höhe aus links und rechts; keine Haarlinien; Abblenden nur über einem Band; Name und Betrag in einer Zeile (iPhone zweizeilig).
- Klick auf eine Kategorie-Zahl: Umsätze im Seitenfenster statt Reiterwechsel („Unklar“ weiter auf der Seite).
- Unklar: Umbuchungen mit Kategorie auf beiden Seiten bis 7 Tage gepaart (PayPal); Rückbuchung auf demselben Konto im selben Monat zählt nicht.

## 3.13.32 (2026-11-18 04:08)
- Standard-Reihenfolge: Liquiditätsbrücke und Monatlicher Cashflow, darunter Vermögensbrücke und Gesamtcashflow.
- Monatlicher Cashflow: unten wie die Tabelle (Bankguthaben, Umschichtungen, Wertänderungen); Vorzeichen; erster/letzter Monat immer beschriftet.
- Ruhigere Farben für Umschichtungen, Wertänderungen, Einlagen; dieselben Punkte in der Tabelle.
- Gesamtcashflow: schmalere Mitte mit Zeitraum über der Summe; ohne Trennlinie; wächst mit dem Nachbarn; Klick auf die Summe klappt alles auf/zu.
- Tabelle: Abgleich vor „am Ende“; Einnahmen/Ausgaben, Umschichtungen, Wertänderungen dünner; Hand-Cursor bei „Unklar“.
- Fix: Tooltip am Anfangs-/Endbestand („undefined“); Sprung zur Bilanz bei früheren Jahren.
- „Ansicht zurücksetzen“ im Cashflow sauber ausgerichtet.
- Umsätze & Belege: nur noch ein Excel-Knopf; exportiert die gefilterten Umsätze (alle Treffer).
- Monatlicher Cashflow: gekappter Vorjahresbalken markiert; Zeitraum per Ziehen/Scrollen über der x-Achse verschieben.
- Zeitraum-Knöpfe (12 Monate, Jahre) scrollen die Tabelle zum letzten Monat.

## 3.13.31 (2026-11-18 03:04)
- Einstellungen → Zugang: Seite sofort da, der Tailscale-Teil lädt nach.
- Gesamtcashflow: Höhe nach dem Diagramm daneben (wuchs bei jedem Neuzeichnen).

## 3.13.30 (2026-11-18 02:47)
- Tabelle: Bewegungen mit Vorzeichen (+); startet auf Hauptebenen mit Einnahmen/Ausgaben; Nettovermögen klappt zu Anfang/Ende auf.
- Tabelle: Umschichtungen bis Nettovermögen etwas dünner statt abgesetzt; „✱“ statt „!“; Hand-Cursor überall; Aufklappen scrollt nicht mehr.
- Tabelle: Klick auf „Unklar“-Zahlen zeigt die Buchungen dahinter.
- Diagramme: Brücken nebeneinander, darunter Monatlicher Cashflow und Gesamtcashflow; „Ansicht zurücksetzen“; Pfeile neben dem Titel.
- Brücken schraffiert bei laufendem Monat/Plan; Gesamtcashflow mit Zeitraum, füllt die Höhe, Beträge mit einer Nachkommastelle.
- Heatmap: Ausreißer dezenter gerahmt, Betrag ohne Nachkommastelle, ▲ wenn zu schmal; Tooltip ohne Zusatztext.
- Vorjahresvergleich: nur Stücke nahe 12/6 Uhr wechseln nach rechts.
- Zeitraum: Klick auf eine Monatsüberschrift der Tabelle = 12 Monate bis dorthin; zwei Finger seitwärts über dem Monatlichen Cashflow verschieben ihn.
- Tooltip Veränderung Bankguthaben: „= Netto-Cashflow“; Bilanz: „Ansicht zurücksetzen“.

## 3.13.29 (2026-11-18 01:41)
- Protokoll: eine Datei (max. 2 MB), alte nummerierte gelöscht; keine Zeile je Seitenabruf oder 30-s-Prüfung; „gesperrt“ nur einmal.
- Protokoll-Seite: Filter Alles / Hinweise / Warnungen & Fehler; Warnungen gelb, Fehler rot.
- Diagramme mit ↑ ↓ verschiebbar (beim Darüberfahren); Vorjahresvergleich standardmäßig unten.
- Sankey und Vermögensbrücke je halb; Sankey mit fester Namensbreite, Beträge kurz.
- Vorjahresvergleich: Namen links/rechts ausgeglichen; Schalter im Ring; Trennlinie mittig.
- Heatmap: Ausreißer mit Rahmen und Betrag.
- Tabelle: Klick auf eine Zahl klappt die Zeile; bei Kategorien öffnet er die Umsätze.
- Bilanz, Geldtransit: Klick auf einen Monat zeigt die Umbuchungen über dessen Ende.

## 3.13.28 (2026-11-18 01:12)
- Zeitraum: Monatskalender statt Liste; auch laufender Monat und Plan (schraffiert); Voreinstellungen rechts.
- Diagramme neu angeordnet; Vorjahresvergleich und Ausgaben je Monat in einer Karte.
- Anfangs-/Endbestand und Bankguthaben-Zeilen: Klick springt in die Bilanz.
- Tabelle: „!“ statt Haken bei Abweichungen; laufender Monat blass wie Plan; Tooltips CFO/CFI/CFF klarer.

## 3.13.27 (2026-11-18 00:38)
- Neu: Vermögensbrücke.
- Tabelle: Zeile „Umschichtungen“ (Bankguthaben → Nettovermögen geht auf); öffnet auf dem letzten abgeschlossenen Monat; Monatsansicht ab Vorjahr.
- Liquiditätsbrücke: Achse oben, keine Textmarkierung beim Zoomen, feste Namensbreite.
- Vorjahresvergleich: Anteile im Ring, größere Schrift; Monatlicher Cashflow ohne Legende.
- Heatmap: Gesamtzeile klickbar; Sankey: Gruppen per Klick schließen.

## 3.13.26 (2026-11-17 23:45)
- **Liquiditätsbrücke:** dezente Achse mit Beträgen; einen Bereich mit der Maus aufziehen vergrößert ihn (längere Balken am Rand gekappt und markiert), „Ganze Brücke“ zeigt wieder alles. Ein Tooltip nur noch an der Veränderung: Betrag, Vorjahr, Veränderung und die Teile. Klammern je Ebene feiner: Tätigkeiten farbig, darunter grau, noch tiefer dünner.
- **Mittelherkunft & -verwendung** (statt „Geldfluss“), ein Sankey-Diagramm: Die Farben der Bänder gehen in der Mitte ineinander über statt eines grauen Balkens; breite Bänder tragen ihren Anteil; Ströme unter 3 % stehen zusammen unter „Übrige“; ein Klick auf einen Namen mit ▸ öffnet seine Teile. Fährst du über ein Band, treten die anderen zurück; die Summe steht dezent über der Mitte.

## 3.13.25 (2026-11-17 23:27)
- **Cashflow-Tabelle kompakter:** „Veränderung Bankguthaben“ klappt zu Anfangs- und Endbestand auf; der Abgleich mit der Bilanz steht als kleines ✓ an der Zahl, eine eigene Zeile nur bei Abweichung. Ab der Ebene „Positionen“ der **Free Cashflow** (CFO + CFI).
- **Heatmap:** Riesenbeträge in einzelnen Monaten färben nicht mehr alles andere blass – sie bekommen die dunkelsten Töne und eine Markierung. Neu: eine Zeile mit allen Ausgaben (bzw. Einnahmen) zusammen, auf eigener Skala.
- **Umsätze & Belege – weitere Filter:** Zeitraum von–bis und Kategorien von Hand setzen, entfernen und ergänzen; nach einem Klick aus der Heatmap sind sie schon gesetzt.
- **Zeitraum der Diagramme:** ‹ und › verschieben ihn um einen Monat; ein Klick auf einen Monat springt nicht mehr. „Monatlicher Cashflow“ heißt jetzt so.
- **Liquiditätsbrücke ohne Tooltip** – Betrag und Veränderung stehen rechts, die Teile öffnet ein Klick.
- **Kategorie „Einkommen“** wird als Arbeitseinkommen erkannt. Cashflow-Positionen markieren Kategorien mit Zahlungen zwischen deinen Bereichen, die erst mit deiner Zuordnung als Einnahme oder Ausgabe zählen („zwischen Bereichen“).
- **Monatlicher Cashflow:** mindestens vier Achsenstufen, unten Mitte und Rand beschriftet, „Veränderung Nettovermögen“ als eigener Titel; im Tooltip tragen Summen keine Farbe mehr.
- Die halb breiten Diagramme bleiben nebeneinander, bis das Fenster deutlich schmaler ist.

## 3.13.24 (2026-11-17 22:44)
- **Liquiditätsbrücke aufklappbar:** Überschuss (CFO), Investitionen (CFI) und Finanzierung (CFF) tragen ihre Farbe und spannen eine Klammer über ihre Teile – sie sind kein eigener Schritt, sondern deren Summe. Ein Klick auf eine Zeile mit ▸ teilt sie weiter auf (Positionen, Kategorien), ▾ fasst sie wieder zusammen.
- „Zu- und Abflüsse je Monat“ heißt jetzt **Monatlicher Cashflow nach Tätigkeit**.
- Auf dem iPhone steht die Legende unter „Veränderung Nettovermögen“ in eigener Zeile.

## 3.13.23 (2026-11-17 22:30)
- **Zu- und Abflüsse je Monat:** unten jetzt die Veränderung des Nettovermögens – gespart und Wertänderung gestapelt, gestrichelt derselbe Monat ein Jahr davor. Ein Klick auf einen Monat wählt die zwölf Monate bis zu ihm.
- **Umsätze aus den Diagrammen:** Ein Klick auf ein Feld der Heatmap oder auf eine Kategorie im offenen Ring zeigt die Umsätze dazu; der Filter steht oben und lässt sich mit einem Klick aufheben.
- **Vorjahresvergleich der Ausgaben** (statt „gegenüber Vorperiode“) – gemeint sind immer dieselben Monate ein Jahr davor.
- Ein Klick markiert nur noch, was etwas bewirkt; Beschriftungen im Ring reagieren auf ihrer ganzen Fläche.
- Cashflow-Tabelle: Einnahmen grün und Ausgaben rot markiert wie in den Diagrammen.
- MoneyMoney-Sync ohne Kontenliste – nur Konten, die zurückliegen, mit der Zahl der Tage; den letzten Abruf je Konto zeigt der Tooltip unter Konten & Regeln → Konten. Die Hilfe erklärt, wozu Kontor online und offline unterscheidet.
- Weniger Text: Touch ID und Offline-Ansicht ohne Erklärungen neben dem Schalter, am Mac keine Zeile zur Offline-Ansicht; schmale Auswahlfelder unter Einstellungen.
- Die automatischen Tests bei GitHub laufen wieder durch.

## 3.13.22 (2026-11-17 21:52)
- **Einstellungen → MoneyMoney-Sync** (statt „MoneyMoney & Abgleich“) zeigt nur noch den Stand des Abgleichs: Verbindung, Zeitplan, Abruf je Online-Konto.
- **Online oder offline** stellst du jetzt je Konto unter Konten & Regeln → Konten ein (Spalte „Art“, gilt sofort; der Grund der Erkennung steht im Tooltip).
- **Kontostände** (Konten & Regeln) bündeln alles zum Verlauf: Übernahme aus MoneyMoney, Wertverlauf der Depots mit Hinweis auf fehlende Monate und den Import aus einer Datei.
- **Liquiditätsbrücke:** Zuflüsse grün, Abflüsse rot, Anfangs- und Endbestand neutral.
- **Vollständig lesen** alle 30 statt 7 Tage – Kontor liest ohnehin sofort alles, wenn ein Kontostand nicht passt, sich der Kategorienbaum ändert oder neuere Umsätze umkategorisiert wurden. Wer den alten Standard hatte, bekommt einmalig den neuen.
- README und NOTICE ohne Altlasten (frühere Lizenz, Herstellername).

## 3.13.21 (2026-11-17 21:23)
- **Automatische Sperre wirkt auch bei offener Seite:** Nur echte Bedienung (Tippen, Klicken, Scrollen, Ablegen) hält die Anmeldung offen, die Statusabfrage im Hintergrund nicht mehr. Sitzungen auf anderen Geräten und die Grenze von 12 Stunden bleiben wie bisher.
- **Schlüsselbund:** Antwortet er nicht oder verweigert er den Zugriff, legt Kontor keinen neuen Schlüssel an und ersetzt keinen, sondern startet nicht; eine vorhandene Schlüsseldatei, die die Daten öffnet, wird weiter genutzt. Ein neuer Schlüssel nur, wenn es wirklich keinen Eintrag gibt.
- **Belegordner:** Verweise darin auf Dateien außerhalb werden weder angeboten noch verknüpft, angezeigt oder exportiert; Löschen trifft nie etwas außerhalb des Ordners. Ein Beleg- oder Unterordner, der selbst z. B. nach iCloud Drive zeigt, funktioniert weiter. Gesperrte Orte (Library, Datenordner) lassen sich auch mit anderer Schreibweise nicht verknüpfen.
- **Lizenz:** Apache 2.0 statt CC0; Urheber und Unabhängigkeit von MoneyMoney stehen in NOTICE.

## 3.13.20 (2026-11-17 20:45)
- **Menü neu geordnet:** „Konten & Regeln“ bündelt alles, was deine Zahlen bestimmt (Konten, Bereiche, Kontostände, Cashflow-Positionen, Buchungsregeln, Steuer). „Einstellungen“ zeigt, wie Kontor arbeitet (Allgemein, MoneyMoney & Abgleich mit der bisherigen Synchronisierung, Zugang, Belege, Updates, Sichern). Alte Lesezeichen führen an die neue Stelle.
- **Einrichtung als geführter Weg** durch diese Seiten; sie verschwindet aus dem Menü, sobald die nötigen Schritte erledigt sind („Einrichtung prüfen“ oben rechts unter Konten & Regeln). Historische Kontostände sind optional.
- **Auto-Buchen** nur noch bei den Buchungsregeln.
- **Geldfluss** statt der Liste „Mittelherkunft und -verwendung“: Herkunft links, Verwendung rechts, jedes Band so breit wie sein Betrag.
- „Überschuss kumuliert“ entfernt; Liquiditätsbrücke und Zu- und Abflüsse je halb breit nebeneinander.
- Heatmap: „(ohne Kategorie)“ immer unten. Große Veränderungen abgekürzt (+1,2T %, +10T %).
- Ungespeicherte Eingaben bleiben erhalten, wenn ein Knopf die Seite neu zeichnet; MoneyMoney wird nur noch abgefragt, solange die Verbindung fehlt.

## 3.13.19 (2026-11-17 19:43)
- **Zeitraum der Diagramme:** 12 Monate (Standard), ein Jahr oder Von–Bis nach Wahl, gut sichtbar neben der Auswahl; „Alle“ entfällt. Alle Diagramme enden am letzten abgeschlossenen Monat und folgen dem Zeitraum; Vorperiode sind dieselben Monate ein Jahr davor.
- **Liquiditätsbrücke** (statt „Vom Bankguthaben …“): Anfangsbestand, je Tätigkeit Summe und Teile, Endbestand, Veränderung zur Vorperiode; Details beim Darüberfahren.
- **Zu- und Abflüsse je Monat:** Einnahmen, Ausgaben, Investitionen und Finanzierung gestapelt, die Veränderung des Bankguthabens auf eigener Skala darunter; einzelne Riesenmonate gekappt und beschriftet.
- **Ausgaben gegenüber Vorperiode:** Ring umschaltbar auf Einnahmen; Mitte mit beiden Zeiträumen beim Darüberfahren; ein Klick hält eine Position offen und beschriftet ihre Kategorien. „±0 %“ nur bei gleichem Betrag, „Übrige“ nur mit vollständigem Vergleich.
- **Heatmap** neben dem Ring, schaltet mit ihm um: eine Skala für alle Felder, Ø je Monat rechts, im Tooltip die Kategorien des Monats.
- **Überschuss kumuliert** über den Zeitraum gegen die Vorperiode.
- Entfernt: Balken nach Position, Sparquote, Reichweite, Rollierend 12 Monate.
- **Kategorienpfade mit „›“:** Ein „/“ im Namen (z. B. „Strom/Gas“) ist keine eigene Ebene mehr; Einstellungen und wartende Zuordnungen ziehen einmalig mit.
- **Web-App im Dock:** Wischen mit zwei Fingern blättert nicht mehr zurück.

## 3.13.18 (2026-11-17 18:36)
- **Neue Diagramme im Cashflow zur Auswahl:** Zusammensetzung der Ausgaben (Ring mit Beschriftung rundherum, beim Darüberfahren die Kategorien), Einnahmen nach Position, Rollierend 12 Monate, Sparquote, Ausgaben je Monat (Jahreszahlungen und Ausreißer auf einen Blick), Reichweite des Bankguthabens und Überschuss im Jahresverlauf.
- **Abkürzungen:** CFO, CFI und CFF klein neben Überschuss, Investitionen und Finanzierung.
- **Farben:** die drei Cashflows in Cyan, Gelb und Magenta; Unterkategorien in eigenen Farben.
- **Bilanz:** Ein ruhendes Konto erscheint, wo es in den gezeigten Monaten noch ein Guthaben hatte; eine Position ohne Betrag in den gezeigten Monaten verschwindet ganz.
- „Geld in Transit“ statt „Geld unterwegs“.

## 3.13.17 (2026-11-17 18:07)
- **Anfangssaldo eines neuen Kontos** (z. B. eine neue Karte, die in MoneyMoney mit der Restschuld der alten startet): Zeigt ein anderes Bankkonto im selben Monat den Gegenbetrag, zählt er als Umbuchung; sonst steht er als „Anfangssaldo“ unter Wertänderungen – nicht mehr als „Kontostand unbekannt“.
- **„Überschuss“** statt „Operativer Cashflow“ (Einnahmen minus Ausgaben).
- **Farben:** Überschuss blau, Investitionen gelb-orange, Finanzierung lila.
- **Cashflow öffnet auf „Überblick“**, die Planung auf „Positionen“.
- **Ausgaben nach Position:** Betrag und Veränderung zur Vorperiode stehen direkt da; beim Darüberfahren die Aufteilung in eigenen Farben, „Übrige“ mit Vorperiode, Beträge sauber in ihrer Spalte.
- **Cent-Beträge** in Bilanz und Cashflow klein neben den Euro.
- Ab 100 000 % (oder aus fast null) zeigen Diagramme keine Steigerung mehr an.

## 3.13.16 (2026-11-17 17:36)
- **Cashflow-Farben:** Operativer Cashflow blau, Investitionen gelb, Finanzierung magenta – Grün und Rot bleiben für Geld, das hereinkommt bzw. hinausgeht.
- **Kürzere Überschriften:** „Investitionen“ und „Finanzierung“ statt „Investitions-Cashflow“ und „Finanzierungs-Cashflow“.
- Das Zahnrad steht direkt neben der Auswahl der Stufen.

## 3.13.15 (2026-11-17 17:22)
- **Zielkonto je Empfänger** (Cashflow-Positionen): Geld für „Sparen & Anlegen“, das auf keinem deiner Konten als Buchung ankommt (etwa in ein Depot mit Kontoständen), ordnest du je Empfänger einem Konto zu. So kann eine Kategorie wie „Sparen“ auf mehrere Konten laufen. Kontor schlägt ein Depot vor, wo es eindeutig ist.
- **Ohne Zielkonto kein Kursgewinn:** Solches Geld steht im Cashflow unter Wertänderungen als eigene Zeile „Anlage ohne Zielkonto“ (mit Link zur Einstellung), statt still als Wertzuwachs eines Depots zu zählen.
- **Cashflow-Tabelle:** vier Stufen als kleine Symbole in der Kopfzelle; die erste zeigt nur die Hauptebenen. Planspalten sind in allen Zeilen schraffiert, auch in den Summen.
- **Diagramme:** je zwei nebeneinander. „Ausgaben nach Position“ steht schmal neben der Brücke und hat rote Balken; Betrag, Anteil, Vorperiode und Veränderung erscheinen beim Darüberfahren bzw. Antippen, die Unterkategorien dann in Farben ohne Rot.

## 3.13.14 (2026-11-17 16:45)
- **Cashflow und Planung in Safari:** Beim schnellen Scrollen erschienen die Zeilennamen verspätet und die Spalten wirkten verrutscht. Die Namensspalte ist jetzt ein festes Stück und erscheint sofort mit den Zahlen.
- **Bankguthaben:** Monate, in denen ein Konto noch nicht existierte, zeigen wieder den Betrag statt „unbekannt“ – das Konto zählt dort mit 0, wie in der Bilanz.

## 3.13.13 (2026-11-17 16:11)
Cashflow als Kapitalflussrechnung.
- **Gliederung wie in einer professionellen Kapitalflussrechnung:** Operativer Cashflow (Einnahmen und Ausgaben), Investitions-Cashflow, Finanzierungs-Cashflow, dann Veränderung des Bankguthabens. „Überschuss“, „Nach Zins und Tilgung“ und „Rohertrag“ entfallen.
- **Investition und Finanzierung nach Art:** Immobilien, Wertpapiere & Geldanlagen, Beteiligungen, gewährte Darlehen bzw. Darlehensaufnahme, Tilgung, Zinsen, Einlagen und Entnahmen – die Konten und Darlehen darunter. Die Auszahlung eines Darlehens steht als **Darlehensaufnahme**, nicht mehr als „negative Tilgung“; die Planung zählt sie nicht mehr in die durchschnittliche Rate.
- **Neue Diagramme:** eine Brücke vom Bankguthaben am Anfang zum Ende, Cashflow je Monat nach Tätigkeit, Mittelherkunft und -verwendung sowie Ausgaben nach Position mit Anteil, Vorperiode und Veränderung – beim Darüberfahren teilt sich der Balken in die Kategorien.
- **Kategorien:** Bereiche, die du nicht zuordnest (z. B. eine GmbH), lassen sich abwählen; sie erscheinen nicht mehr in der Liste und zählen nicht mehr als offen.
- Excel-Export und Übersicht in derselben Gliederung.
- Ist ein Bankstand nicht bekannt, steht im Cashflow „unbekannt“ statt einer Zahl; die Legende „Plan / laufender Monat“ entfällt.

## 3.13.12 (2026-11-17 15:25)
- **Kontenspiegel und andere Kontoauswahlen:** Konten mit gleichem Namen zeigen ihre Gesellschaft (z. B. „Kapitalkonto A · Alpha GbR“) – in der Liste und im gewählten Eintrag.
- **Cashflow:** Die Auswahl „Überblick / Positionen / Details“ steht in der Kopfzelle der Tabelle, direkt über den Pfeilen; am iPhone klappt dort ein großer Pfeil mit jedem Tippen eine Stufe weiter auf, zuletzt wieder zu. Das Zahnrad daneben führt zu den Cashflow-Positionen (statt des Links oben rechts).
- **Updates:** Fettgedrucktes in den Änderungen erscheint fett.

## 3.13.11 (2026-11-17 06:45)
Cashflow neu gegliedert, mit Diagrammen.
- **Eine Gliederung, drei Stufen:** „Überblick“ zeigt den ganzen Cashflow auf einer Seite (Einnahmen, Ausgaben, Überschuss, Investitionen, Finanzierung, Veränderung Bankguthaben, Wertänderungen, Veränderung Nettovermögen), „Positionen“ und „Details“ klappen bis zu den Kategorien und einzelnen Darlehen auf. Jeder Abschnitt lässt sich ein- und ausklappen, auch Einnahmen und Ausgaben.
- **Klare Überschriften**, erklärt am „?“: „Investitionen“, „Finanzierung“, „Wertänderungen“, „Überschuss“. Die Markierung „Umschichtung“ und der Erklärtext unter der Tabelle entfallen.
- **Diagramme** unter der Tabelle für einen wählbaren Zeitraum: Einnahmen und Ausgaben je Monat mit Überschuss, Zusammensetzung der Veränderung des Bankguthabens, Ausgaben und Einnahmen nach Position mit Vergleich zur Vorperiode.
- **Jahre vor und zurück:** „‹ ab 2024 ›“ neben „Monate / Jahre“ (auch in Bilanz und Planung) ersetzt den Knopf, der nur zurück führte.
- Tabellen rasten beim seitlichen Blättern nicht mehr nachträglich ein; die erste Spalte ist fest breit, Aufklappen verschiebt keine Zahlen.
- Excel-Export und Übersicht nennen die Zeilen wie die Seite („Überschuss“, „Veränderung Nettovermögen“).
- **Cashflow-Positionen** ist eine eigene Seite unter Verwaltung (Kategorie in MoneyMoney → Position im Cashflow), erreichbar auch oben rechts im Cashflow. „Zielkonto“ heißt „Angelegt auf“.

## 3.13.10 (2026-11-17 05:52)
- **Kontenspiegel sind eine eigene Regel:** eigener Abschnitt unter Buchungsregeln, zwischen zwei beliebigen Konten – ohne Gesellschaft oder Beteiligung –, jeder mit eigenem „Buchen ab“. Bisherige Kontenspiegel sind übernommen und buchen wie zuvor. Der Abschnitt „Gesellschaften“ heißt jetzt „Beteiligungen“; „optional“ entfällt.
- Kontenspiegel zwischen Konten verschiedener Währungen bucht Kontor nicht mehr (es rechnet nicht um) und sagt es.
- **Zuordnen:** Bei Zahlungen an einen anderen deiner Bereiche (z. B. Einlage in die GbR) trägt ein Knopf deine Umbuchungs-Kategorie aus MoneyMoney ein.
- Eine Kategorie, die bei dir Einnahme und in deiner Gesellschaft Ausgabe ist (Gehalt), zählt in jedem Bereich in der passenden Position; Zinsen zwischen deinen Bereichen zählen als Zinsen.
- Nach großem Umräumen der Kategorien in MoneyMoney folgen umbenannte Kategorien weiter; Einstellungen gelöschter Konten räumt Kontor zuverlässiger auf.

## 3.13.9 (2026-11-17 04:21)
- **Sync** lädt die offene Seite neu, sobald sich etwas geändert hat.
- **Speichern scheitert nicht mehr an gelöschten Konten:** Einstellungen zu Konten, die es in MoneyMoney nicht mehr gibt, entfallen von selbst; bei einem Fehler stehen nur noch die Probleme da, nicht mehr jede geprüfte Zeile.
- **Kategorien in MoneyMoney umgeräumt** (umbenannt, verschoben, gelöscht, Umsätze umgehängt): Kontor liest dann alle Umsätze neu, deine Cashflow-Position bleibt bei der Kategorie.
- **Zuordnen:** Umbuchungen innerhalb eines Bereichs stehen nicht mehr in der Liste (auch mit Gegenbuchung von Hand in einem manuellen Konto) – sie brauchen keine Kategorie. Jeder Umsatz mit Konto, ganzem Verwendungszweck und Buchungstext. Der Knopf „Umbuchung“ entfällt.
- **Zahlungen zwischen deinen Bereichen**, mit denen du etwas bezahlst (Gehalt aus der eigenen GmbH, Miete an die eigene GbR), zählen in ihrer Position statt als Einlage oder Entnahme – nach der Kategorie, ohne Kategorie nach dem Verwendungszweck.
- Cashflow-Positionen: je Kategorie ein Name („Raumkosten“ bei Kategorien einer Gesellschaft, sonst „Wohnen“); „Zielkonto“ erklärt.

## 3.13.8 (2026-11-14 19:48)
- **Cashflow, Planung und Bilanz öffnen sofort** (vorher 1–2 Sekunden bei langer Historie): Die Monatsansicht zeigt das laufende und die zwei Jahre davor; „‹ Jahr“ oben links holt frühere Monate dazu, „Jahre“ zeigt alle.
- „Arbeit“ heißt jetzt **Arbeitseinkommen** (Gehalt, Tantieme, Bonus, Honorare); Planeinstellungen bleiben erhalten.
- Umbuchungs-Kategorien erkennt Kontor auch unter den Namen „Umbuchungen“, „Übertrag“ und „Eigene Konten“.

## 3.13.7 (2026-11-14 18:19)
Cashflow verständlicher und über alle Bereiche vergleichbar.
- **Summen unten:** Rohertrag (Umsatz − Wareneinkauf, nur wo es Umsätze gibt), Einnahmen − Ausgaben, **nach Zins und Tilgung**, Bankguthaben am Anfang, Veränderung, Bankguthaben am Ende. „davon Zinsen“ entfällt (Zinsen stehen unter Finanzierung).
- **Finanzamt getrennt:** Lohnsteuer zählt bei Gesellschaften zu Personal, Umsatzsteuer als eigene Position, der Rest unter Steuern.
- Bei Gesellschaften heißt „Wohnen“ **Raumkosten** (Miete, Nebenkosten, Energie der Geschäftsräume); bei vermietenden Gesellschaften zählen Kosten des Gebäudes zu Objektkosten.
- Geplante Ausschüttungen einer Immobilie stehen bei den Einlagen und Entnahmen der Gesellschafter unter Finanzierung.

## 3.13.6 (2026-11-14 16:55)
Cashflow nach festen Positionen statt nach dem Kategorienbaum – gleich für privat, GbR und GmbH.
- **Feste Gliederung:** Arbeit, Umsatzerlöse, Vermietung, Kapitalerträge, Erstattungen · Wareneinkauf, Personal, Betriebskosten, Wohnen, Lebenshaltung, Mobilität, Versicherungen, Steuern … · Sparen & Anlegen · Tilgung, Zinsen. ▸ vor einer Position zeigt die Kategorien darin.
- **Kategorien → Cashflow-Positionen:** Kontor schlägt je Kategorie aus MoneyMoney eine Position vor (z. B. „Rückzahlung Finanzamt“ → Erstattungen, „Sparen“ → Sparen & Anlegen); deine Wahl gilt auch für die Kategorien darunter. Ersetzt „Auswahl“ und „Cashflow-Zuordnung“.
- **Ohne Kategorie geschätzt:** nach deinen bisherigen Kategorien, sonst nach Name und Verwendungszweck (Finanzamt, Gehalt, Krankenkasse, Kartenabrechnung …) – sichtbar als „ohne Kategorie, geschätzt“. Funktioniert damit auch für eine GmbH ohne Kategorien; Zuordnen macht es genauer. In MoneyMoney wird dabei nichts eingetragen.
- Immobilien-Kategorien als eigene Zeilen „Miete“ und „Kosten“; Zinsen und Tilgung bleiben unter Finanzierung.
- Planung auf den Positionen (Budgets aus MoneyMoney je Position zusammengezählt). Frühere Planeinstellungen je Kategorie entfallen.
- Excel: Kategorien unter jeder Position (eingeklappt).
- Tabellen: senkrechtes Blättern verzieht in Safari nicht mehr die Spalten.

## 3.13.5 (2026-11-14 15:32)
Kategorien neu: MoneyMoney ist die einzige Wahrheit, Kontor hilft beim Füllen der Lücken.
- **Zuordnen trägt direkt in MoneyMoney ein** (nur das Kategoriefeld, direkt vorher geprüft; eine vorhandene Kategorie nur nach Rückfrage). Zur Auswahl stehen nur Kategorien aus MoneyMoney. Einmal am Mac einschalten.
- **Vorschläge** aus deinen bisherigen Kategorien, je Umsatz – Kontor übernimmt sie nie von selbst; „Alle Vorschläge übernehmen“ auf Wunsch. Einzelne Umsätze einer Gegenpartei lassen sich abwählen.
- **Regeln für MoneyMoney:** Ordnest du eine Gegenpartei mehrmals zu, schlägt Kontor eine Regel in MoneyMoneys Schreibweise vor – kopieren, dort einfügen, fertig.
- Vom iPhone aus Zugeordnetes trägt Kontor beim nächsten Abgleich am Mac ein; Einschalten und Ändern vorhandener Kategorien nur am Mac.
- Nur Bankkonten brauchen eine Kategorie; „Unkategorisiert“ zählt als ohne. Im Cashflow führt „zuordnen“ neben „(ohne Kategorie)“ direkt zum Zuordnen.
- Entfallen: Kontors eigene Kategorien, Regeln und „nicht verwenden“.
- Ein Einstellungspaket, das vom iPhone aus eingespielt wird, kann nichts mehr ändern, was nur am Mac geht.

## 3.13.4 (2026-11-14 14:04)
Cashflow und Kategorien sind geprüft – ohne „Alpha“.
- **Jeder Monat stimmt mit der Bilanz überein:** zwei Prüfzeilen vergleichen den Zahlungsfluss mit der Veränderung der liquiden Konten und die übrigen Zeilen mit der Veränderung des Nettovermögens. ✓ heißt auf den Cent; eine Abweichung nennt beim Darüberfahren ihren Grund (z. B. Geld, das über das Monatsende zu einem Darlehen unterwegs ist).
- **Umbuchungen Buchung für Buchung gepaart:** Darlehensraten mit Kontors Tilgung (bisher teils „Unklar“ und doppelt gezählt), Gegenbuchungen über die IBAN auch eine Woche auseinander; Bankbuchungen mit Einnahme- oder Ausgabenkategorie werden nie als Umbuchung gedeutet.
- **Zwischen Bereichen:** Zahlungen in einen anderen Bereich sind Einlage/Entnahme, in einer Gesellschaft „Einlagen/Entnahmen Gesellschafter“. Hältst du die Beteiligung, steht der Unterschied zwischen eingezahltem Geld und ihrem Wert unter Bewertung.
- Wertanpassungen der Beteiligung mit Kategorie „Umbuchung“ zählen jetzt als Bewertung (fehlten bisher im Cashflow).
- **Konten in Fremdwährung** zählt Kontor nicht mehr als Euro: Sie stehen in der Bilanz außerhalb des Nettovermögens, in ihrer Währung.
- Cashflow-Zeilen und Excel-Export auch auf Englisch; Einlagen werden in der Planung nicht mehr als Monatsdurchschnitt fortgeschrieben.

## 3.13.3 (2026-11-13 14:22)
- Beteiligung monatlich, vor 3.13.1 „nicht rückwirkend“ eingerichtet: Hattest du Kontors Buchung zum Monatsende in MoneyMoney in den nächsten Monat verschoben, prüfte Kontor das abgelaufene Monatsende nicht mehr und die Beteiligung blieb dort falsch. Jetzt wird es immer geprüft (gefunden von den nächtlichen Zufallstests).

## 3.13.2 (2026-11-12 17:05)
Grundlage für die weitere Entwicklung – an Kontor selbst ändert sich nichts.
- Fahrplan mit klaren Abnahmekriterien je Bereich (Kategorien und Cashflow zuerst).
- Jede Änderung wird nach festem Ablauf geprüft und veröffentlicht; Rechenlogik und Zugriffe auf MoneyMoney prüft vorher ein unabhängiger Durchgang.
- Feste Sperren bei der Entwicklung: kein Zugriff auf Kontors Datenordner oder MoneyMoneys Daten am Mac, keine Überweisungen.
- Automatische Tests bei jedem Update (auch mit der Python-Version des Mac) und jede Nacht mit 1000 Zufallsläufen; ein Test verhindert persönliche Daten im öffentlichen Repo.

## 3.13.1 (2026-11-10 19:35)
Auto-Buchungen ohne eigene Buchungsliste – Kontor leitet alles aus MoneyMoney und den Einstellungen ab, Änderungen dort bringen nichts mehr durcheinander.
- **Was gebucht ist, erkennt Kontor in MoneyMoney:** an der Markierung oder an einer gleichen Buchung, die du selbst angelegt hast (Tilgung mit gleichem Betrag bis 7 Tage neben der Zahlung, Zinsen mit „Zins“ im Text oder der Zinskategorie, im Kontenspiegel gleiche Buchungen auf beiden Seiten). Geänderte Buchungen gelten, wie sie jetzt sind; gelöschte schlägt Kontor wieder vor. Funktioniert auch mit Konten, die du schon von Hand geführt hast, und ohne Datensicherung.
- **Vollautomatisch bucht Kontor nur, was seit der letzten Prüfung neu ist.** Älteres – rückwirkend oder in MoneyMoney gelöscht – wartet auch dann auf deine Freigabe (Hinweis „älter“), ebenso Zinsen, die darauf aufbauen.
- **„Buchen ab“** je Gesellschaft (statt „Rückwirkend ab“): ein Tag (neu: heute) oder alles. Kontor prüft bei jedem Abgleich den ganzen Zeitraum und korrigiert genau den Tag, an dem etwas fehlt oder geändert wurde. „Erneut prüfen“ und „Neu buchen“ entfallen.
- **Echte Zinsen:** Kontors Zinsbuchung in MoneyMoney ändern oder die Zinsen selbst buchen – Kontor bucht für diesen Monat dann nichts, doppelte Zinsen in einem Monat meldet es.
- **„Nicht buchen“** wird in den Einstellungen gespeichert (also auch in der Datensicherung); „Wieder vorschlagen“ statt „Neu buchen“. Bisherige Entscheidungen werden übernommen.
- Hinweise, wenn die Zahlung zu einer Tilgung fehlt; bekommt eine Zahlung oder ein gespiegeltes Original in MoneyMoney eine neue Nummer, zählt Kontors Buchung weiter.
- Bearbeiten in der Freigabe: Betrag und Datum nur bei Darlehen (Wertanpassungen und gespiegelte Buchungen folgen MoneyMoney genau), Text überall.
- „Von Kontor angelegt“ zeigt alle Buchungen mit Kontors Markierung. Punkt an „Auto-Buchungen“ in der Seitenleiste, wenn es Hinweise gibt; umbenannte Konten sind nur noch ein Rechenweg-Hinweis.
- Fällt die Vorschau oder Neuberechnung der Regeln einmal aus, bleibt die Seite bedienbar.

## 3.13.0 (2026-11-10 18:09)
Prüfung aller Funktionen, Schwerpunkt: nie etwas in MoneyMoney kaputt machen.
- **Was Kontor in MoneyMoney schreibt, ist jetzt eng begrenzt:** neue Buchungen nur in Offline-Konten, nur mit Markierung, nie zweimal (vor jeder Buchung erneut geprüft); die Kategorie eines Umsatzes nur, wenn du sie zuordnest und das Zurückschreiben an ist; der Belegpfad wird an den Kommentar angehängt statt ihn zu ersetzen. Die Darlehensregel schreibt nichts mehr an deine Bankumsätze (Kommentar/Kategorie). Eine Buchung wird nur noch über die Konto-ID angelegt (nie über einen Namen) und nach einem Fehler oder Zeitlimit nicht blind wiederholt. Eine Kategorie, die es in MoneyMoney nicht gibt, wird nicht mitgegeben (Hinweis statt neuer Kategorie).
- **Markierung „#kontor-…“** statt „#mm-…“ – in MoneyMoney sieht man, dass Kontor die Buchung angelegt hat. Ältere Buchungen mit „#mm-…“ zählen weiter als dieselben.
- **Kontenspiegel** (vorher „Gegenkonten“): Sender bzw. Empfänger ist die Gesellschaft bzw. Person, nicht das Konto; Text „… · gespiegelt von <Konto>“. Was beim Einrichten schon da war, spiegelt Kontor nur nach Freigabe – auch bei „Vollautomatisch buchen“. Wertanpassungen werden nie gespiegelt.
- **Nach dem Speichern der Buchungsregeln** werden die Auto-Buchungen sofort neu gerechnet.
- Die Konten der Buchungsregeln werden bei jedem Abgleich vollständig gelesen – die Regeln rechnen nie auf einem älteren Stand.
- Rechnen die Buchungsregeln einmal nicht (unerwarteter Fehler), wird nichts gebucht; Lesen und Auswertung laufen weiter, der nächste Abgleich versucht es erneut.
- Beschädigte oder von Hand geänderte Einstellungen werden beim Laden bereinigt, statt Abläufe abzubrechen. Ein einzelnes nicht lesbares Konto hält den Abgleich nicht mehr auf.
- Private Kapitalkonten werden immer als „Beteiligungen“ vorgeschlagen, auch mit negativem Saldo.
- Auto-Buchungen: Hilfe-Symbol neben dem Seitentitel (Klick: Abschnitt „Auto-Buchungen“ in der Hilfe).
- Die Oberfläche lädt nach einem Update auch nach einer neuen Anmeldung die neuen Dateien.
- Neue Tests: Zufallsabläufe (Freigeben, Verwerfen, Löschen, Ändern, neue Zahlungen) mit Prüfung, dass nichts doppelt gebucht und nichts Bestehendes verändert wird; feste Liste aller Schreibwege; Verweise zwischen Oberfläche, Hilfe und Dienst.

## 3.12.35 (2026-11-10 17:21)
- Gegenkonten: Von Hand gebuchte Paare zählen nur bei gleichem Tag und Betrag – der Spiegel ist exakt.

## 3.12.34 (2026-11-10 17:14)
- Gegenkonten sind jetzt ein Spiegel: Jede Buchung im einen Konto kommt mit umgekehrtem Vorzeichen ins andere – in beide Richtungen, soweit beide Offline-Konten sind. Früher beidseitig von Hand gebuchte Paare werden erkannt. Fehlt das Original einer Gegenbuchung oder wurde es geändert, steht ein Hinweis unter „Auto-Buchungen“. Das Feld „Faktor“ entfällt.
- Wertanpassungen der Beteiligung nennen die Rechnung: „Wertanpassung: Anteil × … (Wert …) = …“.
- Auto-Buchungen: Hilfe-Symbol mit Kurzhilfe (Klick: Hilfe) und Link zu den Buchungsregeln.
- Nach einem Update lädt die Seite erst neu, wenn der Dienst wieder antwortet – keine Fehlerseite mehr in der Web-App.
- Neue Konten aus MoneyMoney erscheinen sofort, nicht erst nach dem ersten Umsatz.
- Konten mit „Kapitalkonto“ im Namen werden privat als „Beteiligungen“ vorgeschlagen (in der Gesellschaft weiter als Schuld), auch wenn sie in MoneyMoney Darlehenskonten sind.

## 3.12.33 (2026-11-10 16:52)
- Abgleich und Freigabe: links unten (und auf „Freigeben“) steht, was Kontor gerade tut – „Liest MoneyMoney …“, „Bucht 12 von 56 …“. Das Ergebnis erscheint sofort, die Auswertung rechnet Kontor danach im Hintergrund neu; ein Abgleich muss nicht mehr auf sie warten.
- Kategorien, die du zuordnest, während die Auswertung neu berechnet wird, gehen nicht mehr verloren.
- Nach einem Update lädt sich die Oberfläche selbst neu – auch wenn das Fenster im Hintergrund war und du dich neu angemeldet hast.
- Nach einer Anmeldung in einem anderen Fenster übernimmt die Seite die neue Sitzung, statt mit „CSRF-Prüfung fehlgeschlagen“ (403) abzubrechen.
- „Nicht gebucht“ und „Verlauf“ sind beim Öffnen der Seite eingeklappt; „Aktualisieren“ zählt nicht mehr als eigener Eintrag im Verlauf (höchstens 100 Einträge).

## 3.12.32 (2026-11-10 16:29)
- Auto-Buchungen: „Nicht gebucht“ bleibt nach „Neu buchen“ geöffnet und an seiner Stelle – mehrere lassen sich nacheinander neu buchen; die Freigabe wird dabei nur aus den Konten der Buchungsregeln neu gerechnet.
- Überflüssige Erklärtexte auf der Seite entfernt (stehen im Hover der Knöpfe und in der Hilfe).

## 3.12.31 (2026-11-10 15:27)
- Auto-Buchungen: „Aktualisieren“ neben „Freigeben“ liest nur die Konten neu, die die Buchungsregeln betreffen, und rechnet die Freigabe neu – schneller als „Sync“, bucht nichts.

## 3.12.30 (2026-11-10 15:01)
- Freigabe: Abwählen, Verwerfen oder Ändern einer Buchung rechnet die Liste sofort neu – die nächste Wertanpassung desselben Kontos gleicht die Differenz aus (bei Darlehen die Zinsen danach). Gebucht wird genau, was angezeigt ist; hat sich in MoneyMoney inzwischen etwas geändert, bucht Kontor nichts und zeigt die neuen Beträge.
- In MoneyMoney gelöschte oder geänderte Wertanpassungen: Kontor prüft ihren Tag einmal neu und bucht dort, was fehlt (statt der Differenz heute) – die Buchungen danach bleiben. Sie stehen nicht mehr unter „Nicht gebucht“.
- Markierungen nehmen die erste freie Nummer eines Tages (keine doppelte Markierung nach einer gelöschten Buchung).

## 3.12.29 (2026-11-10 14:23)
- Gesellschaften: alle Einstellungen direkt sichtbar (kein ausklappbarer Bereich), „Beteiligung“ heißt jetzt „Beteiligungskonto“ und ist nicht vorausgewählt.
- „Rückwirkend ab“ steht standardmäßig auf „nicht rückwirkend (ab jetzt)“.
- Die Rechnung steht grau neben dem Soll: „(= N % × Betrag Wert der Gesellschaft)“.

## 3.12.28 (2026-11-10 14:02)
- „Neu buchen“ legt eine Buchung wieder zur Freigabe vor, wo du sie vor dem Buchen ändern kannst; mit „Vollautomatisch buchen“ bucht es sie sofort.
- Verlauf unter Auto-Buchungen zeigt nur noch die Prüfungen (Zeit, Vorschläge, gebucht, Fehler) – die Buchungen selbst stehen darüber.

## 3.12.27 (2026-11-10 13:51)
- Touch ID: Der Dialog erscheint erst, wenn du zu Kontor wechselst – nicht mehr im Vordergrund, wenn Kontor im Hintergrund gesperrt wurde.
- Gegenkonten als „optional“ gekennzeichnet; Hilfe erklärt, wofür sie gut sind und wann man sie nicht braucht.
- „Buchungsregeln“ ohne Alpha-Kennzeichen.

## 3.12.26 (2026-11-10 13:44)
- Auto-Buchungen: „Nicht gebucht“ sammelt Buchungen, die du nicht gebucht hast (✕), und solche, die nachträglich in MoneyMoney gelöscht wurden. „Neu buchen“ legt sie mit Datum, Betrag und Text wie zuvor an. Den Status „fehlt“ gibt es nicht mehr; „Von Kontor angelegt“ zeigt nur, was in MoneyMoney steht. Taucht eine gelöschte Buchung dort wieder auf, gilt sie wieder als angelegt.

## 3.12.25 (2026-11-10 02:09)
- „Rückwirkend ab“: nicht rückwirkend, ab einem bestimmten Tag (Datumsfeld) oder alles seit der ersten Buchung der Gesellschaft.
- Seitenleiste: Zahl und Punkt in den Farben der Oberfläche statt rot; ab 100 wartenden Buchungen „99+“.

## 3.12.24 (2026-11-10 01:53)
- Freigabe: Auswahl einzelner Buchungen klappt jetzt auch bei zwei Gesellschaften (gleiche Markierung in verschiedenen Konten wurde verwechselt); der Kommentar an der Quellzahlung geht mit seiner Tilgung. Dieselbe Verwechslung hätte bei zwei Darlehen Zinsen übersprungen – behoben.
- Beteiligungen und Gegenkonten: „Buchen“ täglich (Standard, MoneyMoney zeigt den aktuellen Stand) oder monatlich; Empfehlung je nach Freigabe. „Rückwirkend ab“ spielt die Vergangenheit einmalig ein (täglich je Tag mit Änderung) und prüft danach nur noch den aktuellen Stand; „Erneut prüfen“ kontrolliert den ganzen Verlauf noch einmal.
- Schneller: Nach eigenen Buchungen kein vollständiges Lesen mehr (Kontor behält sie bis zum nächsten), nach der Freigabe sofort aktuell (Auswertung im Hintergrund), Wertberechnung über viele Tage deutlich schneller. Das Protokoll zeigt die Zeiten je Schritt.
- Keine macOS-Mitteilungen mehr – die Seitenleiste zeigt, was zu tun ist.

## 3.12.23 (2026-11-10 01:23)
- Seitenleiste zeigt, wo etwas zu tun ist: Zahl an „Auto-Buchungen“ für wartende Buchungen („!“ nach einem Fehler), roter Punkt an „Updates“ für eine neue Version; bei schmalem Fenster ein Punkt am Menüknopf, in der Web-App im Dock die Zahl am Symbol. Der Datenstand unten links zeigt das nicht mehr doppelt.
- „Jetzt prüfen“ entfällt: Jeder Abgleich („Sync“) prüft die Buchungsregeln – jetzt auch, wenn sich nur die Regeln, deine Entscheidungen (abgelehnt, wieder anlegen) oder der Tag geändert haben.
- „Auto-Buchungen“ ohne Alpha-Kennzeichen.

## 3.12.22 (2026-11-10 01:13)
- Auto-Buchungen: Freigabe einzeln – Häkchen entfernen nimmt eine Buchung aus (sie wartet weiter), der Stift ändert Datum, Betrag oder Text (die Markierung bleibt), ✕ lehnt sie ab. Abgelehnte schlägt Kontor nicht wieder vor („Abgelehnt“ → „Wieder vorschlagen“).
- „Von Kontor angelegt“ zeigt nur noch, was wirklich in MoneyMoney steht – nicht schon die wartenden Vorschläge. Auch die Vorschau in den Buchungsregeln rechnet mit dem Stand in MoneyMoney.
- „Nur Bericht aktualisieren“ entfällt: „Jetzt prüfen“ aktualisiert die Auswertungen ohnehin (und bucht nichts).

## 3.12.21 (2026-11-10 00:05)
- Buchungsregeln: Als Beteiligung wählbar sind nur Offline-Konten mit der Position „Beteiligungen“. Passt genau eines dem Namen nach zur Gesellschaft, ist es vorausgewählt (übernommen mit „Speichern und prüfen“). Warnung, wenn ein gespeichertes Beteiligungskonto eine andere Position hat.
- Synchronisierung: „Online-Konten“ und „Offline-Konten“; je Konto „Art“ als Auswahl (Online/Offline) statt des Häkchens „abgerufen“. Erkannte Offline-Konten heißen einheitlich „Offline-Konto“, eigene Festlegungen „von dir festgelegt“.
- Nach ⌘S fragt die Seite beim Verlassen nicht mehr nach ungespeicherten Änderungen.

## 3.12.20 (2026-11-09 20:59)
- Von Hand geführte Konten: Eine eingetragene Bankleitzahl schließt ein Konto nicht mehr aus. Ob Kontor bucht, folgt jetzt genau der Einordnung unter Synchronisierung (nie abgerufen, ohne Bank- und Kontonummer, als Offline-Konto angelegt, von Kontor bebucht – oder dort das Häkchen „abgerufen“ entfernt).

## 3.12.19 (2026-11-09 19:52)
- Von Hand geführte Konten werden zuverlässig erkannt, auch wenn MoneyMoney nach einer Buchung einen Abrufzeitpunkt setzt (Kontotyp „Offline“, „abgerufen“ unter Synchronisierung abgewählt oder schon von Kontor bebucht). Damit erscheinen sie in den Auswahllisten für Beteiligung, Gegenkonten und Darlehen. Konten mit Bankleitzahl werden weiter nie bebucht.
- „Vollautomatisch buchen“ statt „Automatisch buchen“; „Darlehen hinzufügen“ und „Gegenkonto hinzufügen“ als sichtbare Schaltflächen.
- Hinweise ohne den Zusatz „Klick: mehr in der Hilfe“.

## 3.12.18 (2026-11-09 19:07)
- Buchungsregeln (vorher „Auto-Regeln“) neu aufgebaut: Darlehen als aufklappbare Zeilen mit gegliederten Feldern; je Gesellschaft eine Karte mit Beteiligung und Gegenkonten (ersetzt „Beteiligungen“ und „Saldo-Spiegel“). Der Anteil steht nur noch unter Einrichtung → Bereiche.
- Neben jeder Regel Soll, Ist und Differenz, schon beim Ändern; neben jedem Feld ein „?“ mit Erklärung und Verweis in die Hilfe; eine Speicherleiste für die ganze Seite (⌘S).
- Rückwirkend buchen: Beteiligungen und Gegenkonten auf Wunsch ab einem Monat, je eine Buchung zum Monatsende (nur die Differenz, unbekannte Monate werden übersprungen).
- Warnung, wenn ein Gegenkonto zusätzlich zur Beteiligung doppelt zählt. Eigenkapitalquote und Einlagen im Cashflow ergeben sich aus den Gesellschaften; die Einstellung „Beteiligungsgruppen“ entfällt.
- Einrichtung: Schritte heißen nur noch nach ihrem Thema, der lange Einleitungstext entfällt.

## 3.12.17 (2026-11-09 17:49)
- Auto-Regeln: Schalter „Automatisch buchen“ oben (aus = mit Freigabe), wie in den macOS-Einstellungen; Auto-Buchungen zeigen oben rechts, was gilt, und haben „Freigeben“ und „Jetzt prüfen“ mit Symbolen.
- Erkennung geänderter Markierungen: Jede Buchung in MoneyMoney zählt nur einmal; Buchungen mit fremder Markierung zählen nicht mit.

## 3.12.16 (2026-11-09 17:31)
- Auto-Buchungen: „Vor dem Buchen fragen“ oder „Automatisch buchen“ statt „Testmodus“ (umschalten nur am Mac); „Jetzt prüfen“ und „Freigeben und buchen“. Hinweise zuerst, Rechenwege und Verlauf aufklappbar; Verweise zwischen Auto-Regeln und Auto-Buchungen.
- Nie doppelt: Kontor führt eine eigene Liste aller Buchungen, die es angelegt hat. Geänderte Markierungen erkennt es an Konto, Datum und Betrag; in MoneyMoney gelöschte Buchungen legt es nicht von selbst neu an, sondern zeigt sie als fehlend („Wieder anlegen“).
- „Von Kontor angelegt“ (statt „In MoneyMoney angelegt“) mit Status je Buchung.

## 3.12.15 (2026-11-09 16:49)
- „Regeln“ heißt jetzt „Auto-Regeln“, „Buchungen“ jetzt „Auto-Buchungen“ – es geht um automatische Buchungen.
- Auto-Buchungen: neue Liste „In MoneyMoney angelegt“ mit allen Buchungen, die Kontor angelegt hat (so, wie sie jetzt in MoneyMoney stehen); Hinweis, wie man sie löscht.
- Sicherheit: Auch der Probelauf am Mac schreibt keine Beträge, Empfänger oder Texte mehr ins Protokoll. Mitteilung „Buchungen angelegt“ auch auf Englisch.

## 3.12.14 (2026-11-09 16:14)
- Touch ID: Der Helfer startet als kleine App über macOS selbst und bekommt so den Fokus – Finger auflegen genügt, ohne erst auf den Dialog zu klicken.

## 3.12.13 (2026-11-09 15:43)
- ⌘L sperrt Kontor (auch in der Web-App im Dock).
- Touch ID: Der Dialog holt sich nach vorn, statt hinter dem Fenster zu bleiben.

## 3.12.12 (2026-11-09 15:22)
- Sicherheit: Offline-Kopie am iPhone mit dem Kontor-Passwort verschlüsselt (eigenes Schlüsselpaar je Gerät, privater Teil nur mit Passwort); die bisherige unverschlüsselte Kopie wird gelöscht. Sie entsteht neu bei der nächsten Anmeldung mit Passwort, solange der Mac erreichbar ist.
- Sicherheit: Unter 127.0.0.1 antwortet Kontor nur noch auf Namen dieses Macs (127.0.0.1, localhost, *.localhost) – fremde Webseiten, deren Name auf den Mac zeigt, bekommen nichts.

## 3.12.11 (2026-11-09 15:08)
- Öffentliches Repo: Beispielwert für den Tailscale-Zugang durch einen erfundenen ersetzt; Testdaten als erfunden gekennzeichnet (Beispiel-IBANs aus Bankunterlagen).

## 3.12.10 (2026-11-09 14:58)
- Sicherheit: Von unterwegs (auch mit „ansehen und bearbeiten“) weder Belegordner noch Dateiverknüpfungen ändern; ein Abgleich von dort ist immer ein Probelauf. Unterordner für Belege bleiben immer im Belegordner.
- Sicherheit: Passwortwechsel erneuert auch die eigene Anmeldung. Ohne Schlüsselbund kein neuer Schlüssel als Datei (Kontor startet dann nicht); liegt neben dem Schlüsselbund noch eine Schlüsseldatei, wird sie entfernt.
- Sicherheit: Protokoll ohne Bereichs- und Objektnamen; Protokolle älterer Versionen werden einmalig gelöscht.

## 3.12.9 (2026-11-09 14:10)
- Sicherheit: Ohne funktionierende Verschlüsselung startet Kontor nicht mehr (bisher: Weiterarbeit unverschlüsselt). Ein Datenschlüssel, der als Datei im Datenordner liegt, zieht in den Schlüsselbund um; die Datei wird gelöscht.
- Sicherheit: Protokoll ohne Beträge, Empfänger, Verwendungszwecke und Kontonamen von Buchungen (auch im Probelauf).
- Sicherheit: Passwortwechsel meldet alle anderen Geräte ab. Belege außerhalb des Belegordners nur noch am Mac verknüpfbar, nur Belegdateien, nichts aus versteckten Ordnern, dem Datenordner oder der Library.
- Laufender Monat: geht ohne Stufe in den Plan über.

## 3.12.8 (2026-11-09 13:56)
- Kleine Grafiken: laufender Monat und Plan wie in der großen – ein Schleier über Flächen und Kurven statt schwarzer Fläche, Plankurven etwas blasser.
- Laufender Monat (alle Grafiken): eigener heller Schleier, der zum Plan hin weich zunimmt – mit sichtbarer Kante am Schnitt und beim Übergang in den Plan.

## 3.12.7 (2026-11-09 13:45)
- Bilanzgrafik: Der laufende Monat geht als weicher Verlauf von der Vergangenheit (ohne Schleier) in den Plan über.
- Grafik 2: Zeile „Gebundenes Verm.“ beim Darüberfahren durchgehend gekürzt, damit sie in eine Zeile passt.

## 3.12.6 (2026-11-09 13:35)
- Kleine Grafiken: Zeiträume über zwei Jahren in Jahren und Monaten („2 Jahre 8 Mon.“, „2 ½ Jahre“).
- Kennzahlen unter dem Nettovermögen (Eigenkapitalquote) sind zugeklappt; ein Klick auf „Nettovermögen“ klappt sie auf.
- Grafik 2: neue Namen – „Liquides Vermögen“ (statt „Verfügbar“), „Geldanlagen“ (statt „Finanzvermögen“), neu „Geldvermögen“ (mit Beteiligungen und Forderungen, wie bei der Bundesbank), „Gebundenes Vermögen“.

## 3.12.5 (2026-11-09 04:49)
- Eigenkapitalquote erscheint jetzt auch ohne neue Daten in MoneyMoney: Nach einem Update rechnet Kontor die Auswertung einmal neu.
- Kleine Grafiken: unter den Zeitraum-Knöpfen steht die Länge des gezeigten Zeitraums; nach dem Zoomen ist der passende Knopf wieder markiert, sobald die Länge stimmt.
- Grafik 2: Die Namen der Kombinationen stehen beim Darüberfahren und in der Hilfe als schriftliche Rechnung untereinander.

## 3.12.4 (2026-11-09 04:30)
- Neu (Alpha): Eigenkapitalquote unter dem Nettovermögen – durchgerechnet durch die Gesellschaften (deren Schulden mit deinem Anteil); ein Klick zeigt die Rechnung Schritt für Schritt.
- Kapital- und Gesellschafterkonten (auch Gesellschafterdarlehen) zählen mit Guthaben standardmäßig zu den Beteiligungen statt zu den Forderungen.
- Klick auf Monatsüberschrift oder Nettovermögen: Markierung blinkt nur kurz, die kleinen Grafiken enden mit dem Monat, die Seite scrollt nicht mehr.
- Kleine Grafik 3: Klick in die Grafik ließ die Auswahl oben verschwinden – behoben.
- Kästchen etwas weicher, weniger Leerraum am Seitenende.

## 3.12.3 (2026-11-09 04:08)
- Klick auf eine Monatsüberschrift: Die große Grafik steht wieder genau über der Spalte. Klick auf einen Wert des Nettovermögens ebenso, dazu blinkt sein Punkt kurz auf.
- Große Grafik: Wert und Veränderung unter der Überschrift, Werte-Fenster leicht durchsichtig, mindestens fünf Hilfslinien, „heute“ entfällt (dafür etwas höher). „Plan“ steht links vom Monatsfeld; das Feld zählt die Monate bis zum letzten abgeschlossenen.
- Kleine Bilanz-Grafik: ohne Wertzeile, dafür höher.

## 3.12.2 (2026-11-09 03:33)
- Große Grafik: Nettovermögen, Auswahl und Zusammensetzung zeigen Wert und Veränderung wie die kleinen; die Bilanz zeigt keine Veränderung mehr (groß und klein).
- Bilanz als große Grafik: etwa ein Drittel des Zeitraums nach vorn – laufender Monat und Plan (1 J: +4 Monate, 3 J: +12). Schalter „Plan“ links neben den Zeiträumen, gehört zur Ansicht.
- Bilanz-Tabelle: erste Spalte am rechten Rand breiter oder schmaler ziehen (Doppelklick: Standard), gehört zur Ansicht.
- Goldener Strich vor „Nettovermögen“ im Werte-Fenster und in der Tabelle.
- Kleine Grafiken: Werte-Fenster leicht durchsichtig; beim Nettovermögen nur Monat und Betrag.
- Neues Logo: dunkle Kachel, helles K mit goldenem Punkt.

## 3.12.1 (2026-11-09 03:04)
- Akzente neutral statt Gold (dunkel: weiß, hell: schwarz) – sie konkurrieren nicht mehr mit den Farben der Grafiken; Gold bleibt für Logo und Nettovermögen. Links im Text unterstrichen.
- Bilanz-Tabelle: erste Spalte fest breit, damit sich beim Auf- und Zuklappen nichts verschiebt; lange Konto- und Wertpapiernamen werden gekürzt.
- Werte-Fenster der Grafiken gleich breit, lange Namen gekürzt.
- „Bruttovermögen“ heißt in der Erklärung auch „Bilanzsumme“.

## 3.12.0 (2026-11-09 02:46)
- Neuer Look: Akzentfarbe Gold statt Blau, neues goldenes Logo (auch als Symbol am iPhone).
- Dunkel ist jetzt der Standard; hell oder wie das System unter Einstellungen → Allgemein → Erscheinungsbild (je Gerät).
- Bilanz in Hilfe, README und den Hilfe-Symbolen neu beschrieben (Zeiträume, Tabelle, große Grafik, einzelne Grafiken, Anordnung und Ansicht speichern); Bilder im neuen Look.

## 3.11.8 (2026-11-09 02:36)
- Bilanz-Grafik: Nach einem Klick auf eine Fläche ist alles markiert, was aufgeklappt wurde, bis sich die Maus bewegt. Die Tabelle bleibt beim Auf- und Zuklappen stehen und rückt nur, wenn der Monat nicht schon dort steht.
- Klick auf einen Wert der Tabelle: Fläche und Monat leuchten in der großen Grafik einmal kurz und weich auf.
- Zweiter Klick auf ein Konto (bzw. Wertpapier) schließt seinen Verlauf wieder.
- Klick auf eine Spaltenüberschrift verschiebt die Grafik, ohne die Auswahl des Zeitraums (z. B. „1 J“) zu verlieren.
- Große Grafik vorausgewählt: 1 J (Monate) bzw. 3 J (Jahre).
- Grafiken: mindestens vier Hilfslinien auf der Betragsachse (z. B. 0 / 25 / 50 / 75 / 100 Tsd.).
- Kleine Bilanz-Grafik: Zeilen der Legende enger beisammen.

## 3.11.7 (2026-11-09 02:11)
- Grafiken der Bilanz: Zeiträume enden am letzten abgeschlossenen Monat (im November: „1 J“ = Oktober bis Oktober). Der laufende Monat ist gepunktet und leicht hinterlegt, der Plan gestrichelt; die senkrechte Linie markiert das Ende des letzten abgeschlossenen Monats, „heute“ den laufenden. Kürzester Zeitraum: ein Monat. Große Grafik zusätzlich mit 3 J (Monate) bzw. 5 J (Jahre), vorausgewählt 2 J bzw. 5 J.
- Auch die große Grafik lässt sich über kleine Pfeile in ihrem Kopf nach oben oder unten schieben (auch unter die kleinen Grafiken); wird mit „Ansicht speichern“ gemerkt.
- Bilanz-Tabelle: Klick auf den Namen wie bisher (aufklappen bzw. Verlauf), Klick auf einen Wert zeigt Monat und Fläche kurz in der großen Grafik. Hervorhebung beim Darüberfahren nur noch über dem Namen, ohne springende Monatslinie.
- Klick auf eine Fläche: Werte-Fenster und Hervorhebung sind danach sofort wieder da (ohne die Maus zu bewegen), ein zweiter Klick klappt gleich wieder zu; die Tabelle springt dabei wie gewohnt zum Monat.

## 3.11.6 (2026-11-09 01:46)
- Bilanz-Grafik: Über der Monatsachse erscheint das Werte-Fenster ohne Hervorhebung; Klick dort springt in die Tabelle, waagerechtes Wischen verschiebt.
- Klick auf eine Fläche klappt wie in der Tabelle auf (Position → Konten → Depot → Wertpapiere); Klick auf ein Konto oder Wertpapier klappt die Position wieder zu.
- Darüberfahren über die Tabelle hebt dieselbe Fläche in der Grafik hervor, über einer Zelle auch ihren Monat.
- Immobilien brauner, Nettovermögen gelber; im dunklen Modus trennt der Rand der Linie die Flächen nicht mehr sichtbar. Abstand, wenn die Tabelle über der Grafik steht.

## 3.11.5 (2026-11-09 01:27)
- Bilanz-Grafik schöner: weiche Kurven (an jedem Monatsende exakt), Flächen mit leichtem Verlauf, Nettovermögen als goldene Linie mit hellem Rand und Punkt für heute (auch in den kleinen Grafiken).
- Grafik „Auswahl“: Titel in Worten statt Kürzeln – „Finanzvermögen + Verbindlichkeiten“, „Nettovermögen ohne Beteiligungen“ usw., bei Platzmangel mit gekürzten Wörtern; ohne „Auswahl:“ davor. Darüberfahren über den Titel zeigt, was die Namen bedeuten (z. B. Finanzvermögen = Bankguthaben + Wertpapiere + Festanlagen).

## 3.11.4 (2026-11-09 01:11)
- Grafiken der Bilanz: erster und letzter Monat stehen immer auf der Zeitachse (hervorgehoben); die Zeitraum-Angabe oben rechts in den kleinen Grafiken entfällt dafür.
- „Als Standard“ heißt jetzt „Ansicht speichern“.

## 3.11.3 (2026-11-09 01:07)
- Zeiträume von Monatsende zu Monatsende: „1 J“ zeigt November bis November (13 Punkte), die Veränderung umfasst damit genau zwölf Monate (bisher elf); ebenso 6 M, 2 J usw.
- Bilanz-Grafiken: Die Fläche unter dem Mauszeiger wird hervorgehoben (die anderen blasser), ebenso ihre Zeile im Werte-Fenster.
- Bilanz-Tabelle: lässt sich über kleine Pfeile im Tabellenkopf über die große Grafik oder unter die einzelnen Grafiken schieben; wird mit „Als Standard“ gemerkt. Anzahl der Konten bzw. Wertpapiere („(9/13)“) nicht mehr fett.
- Namen der Wertpapiere: sagt, wie viele ihren Namen schon aus MoneyMoney haben (auch verkaufte) – nachgeschlagen werden nur die übrigen.

## 3.11.2 (2026-11-09 00:51)
- Einrichtung → Historische Kontostände, „Namen der Wertpapiere“: listet nach dem Einlesen alle Wertpapiere mit ISIN (auch verkaufte und ausgeblendete) mit ihrem Namen aus MoneyMoney bzw. dem nachgeschlagenen; Namen lassen sich dort ändern. Name aus MoneyMoney und ISIN bleiben beim Darüberfahren sichtbar.

## 3.11.1 (2026-11-09 00:44)
- Bilanz: „Als Standard“ gilt getrennt für Monate und Jahre (z. B. Monate 2 J, Jahre 10 J); die zuletzt gespeicherte Ansicht öffnet beim Start, beim Wechsel gelten die gespeicherten Zeiträume der anderen.
- Wertpapiere: eigener Name im Verlauf entfällt (wurde nicht übernommen). Stattdessen zeigt der Schritt „Namen nachschlagen“ danach alle nachgeschlagenen ISINs in einer Liste, in der sich Namen ändern oder ergänzen lassen.
- Text dieses Schritts korrigiert.
- Einlesen: Name und ISIN eines Wertpapiers werden über seine Kennung gesucht, auch wenn MoneyMoney es inzwischen einem anderen Konto zuordnet; das Protokoll nennt je Depot, wie viele Wertpapiere ISIN und Namen haben.

## 3.11.0 (2026-11-09 00:08)
- Erste allgemeine Version: Noch nicht vollständig geprüfte Seiten (Übersicht, Cashflow, Planung, Immobilien, Steuer, Umsätze & Belege, Kategorien, Buchungen, Regeln) sind nutzbar, im Menü aber blass und mit „Alpha“ markiert, ebenso am Seitentitel.
- Bilanz: Ansicht wird nicht mehr nebenbei gemerkt. Neu „Als Standard“ (merkt Monate/Jahre, Zeiträume bis heute, aufgeklappte Zeilen, Auge, große Grafik, Auswahl; je Gerät) und „Zurücksetzen“ auf den Standard von Kontor – neben Excel.
- Grafiken: ⤢ tauscht eine kleine mit der großen Grafik, die Reihenfolge ist damit frei.
- Wertpapiere: Name aus MoneyMoney und ISIN bleiben beim Darüberfahren immer sichtbar, auch bei eigenem Namen. Namen werden jetzt auch aus MoneyMoneys Datenbank übernommen, wo vorhanden.
- Einrichtung → Historische Kontostände: optionaler Schritt „Namen der Wertpapiere nachschlagen“ (nur auf Klick, sendet nur die ISINs an OpenFIGI; wieder entfernbar).
- Kontors eigene Monatsaufzeichnung der Wertpapiere wird jetzt dauerhaft gespeichert.

## 3.10.11 (2026-11-08 23:42)
- Bilanz: Jede der vier Grafiken kann die große oben sein (⤢ in einer kleinen Grafik tauscht sie); mit allen Möglichkeiten der großen Grafik (Zeitraum, „Alle“, An Tabelle ausrichten).
- Bilanz-Tabelle: Depots zeigen die Zahl ihrer Wertpapiere („(12)“ bzw. „(9/12)“); Wertpapiere nicht mehr fett; das Auge zählt ausgeblendete Wertpapiere nur aufgeklappter Positionen mit. Klick auf ein Wertpapier zeigt seinen Verlauf, dort lässt sich ein eigener Name vergeben. Ohne Namen „Unbenannt N“ statt „Wertpapier N“.
- Verlauf eines Kontos: Grafik lässt sich verschieben und zoomen, dazu 1 J / Alle.
- „Zusammensetzung“: höchstens drei Zeilen Einträge (größte zuerst, der Rest scrollt), Namen sinnvoll gekürzt (z. B. „ACWI“).
- „Auswahl“: Namen für typische Kombinationen (Verfügbar, Finanzvermögen, Gebunden, Bruttovermögen, Sachvermögen); groß angezeigt ausgeschrieben.
- Excel-Export der Bilanz: mit Konten und Wertpapieren, in Excel auf- und zuklappbar, beim Öffnen so aufgeklappt wie auf der Seite; mit Planspalten.
- Kleine Grafiken: Zeitraum fett. Fest eingestellter Wertebereich bleibt an der blau markierten Betragsachse erkennbar.

## 3.10.10 (2026-11-08 22:59)
- Bilanz-Tabelle: Konten leicht eingerückt; der Knopf in der Kopfzelle klappt wieder nur alle Positionen auf und zu, Depots öffnet man einzeln. Ein geöffnetes Depot zeigt seine Wertpapiere auch in der großen Grafik. Die Hinweise „Depot“ und „Kontostände“ neben Konten entfallen. Lange Namen werden gekürzt (ganz beim Darüberfahren).
- Wertpapiere ohne Wert in der eingestellten Zeit (Einrichtung → Konten, „Nach Aktivität“) sind wie Konten ausgeblendet; das Auge zeigt sie. Sein Hinweis nennt jetzt, wo das eingestellt wird.
- Grafiken: Auf der Betragsachse nach oben/unten ziehen vergrößert bzw. verkleinert den Wertebereich, das Mausrad verschiebt ihn, Tippen oder Klick dort macht ihn wieder automatisch. Seitlich verschieben geht über die Monatsachse.
- „Zusammensetzung“: auch kleine Beträge (z. B. 0,29 € Guthaben) erscheinen; bei vielen Einträgen werden die Namen unten gekürzt, beim Darüberfahren steht der ganze Name (bei Wertpapieren mit Depot).
- Laufendes Jahr ohne „Ist+Plan“-Zusatz: blass wie der laufende Monat (noch nicht abgeschlossen), Planjahre blass und schraffiert.
- Wertpapiernamen: Kontor sucht sie beim Einlesen auch unter anderen Spaltennamen und in anderen Tabellen von MoneyMoney und nimmt sonst Namen, die es aus MoneyMoney schon kennt; ohne Namen steht die ISIN statt „Wertpapier N“.

## 3.10.9 (2026-11-08 22:21)
- Depot-Aufschlüsselung: Wertpapiere ohne Namen in MoneyMoneys Datenbank werden nicht mehr zu einer Zeile zusammengefasst.

## 3.10.8 (2026-11-08 22:18)
- Bilanz: Depots lassen sich in ihre Wertpapiere aufklappen (▸ vor dem Depot). Der Knopf in der Kopfzelle klappt nacheinander die Konten, dann auch alle Depots auf und wieder zu. Werte je Wertpapier: frühere Monate aus den eingelesenen MoneyMoney-Kontoständen (bzw. Kontors monatlicher Aufzeichnung), der laufende Monat aus MoneyMoney; was die Wertpapiere nicht erklären, steht als „Übrige“.
- Kleine Grafik „Zusammensetzung“: „Depot“ neben der Auswahl schlüsselt Depots in ihre Wertpapiere auf (nur wo es das gibt, je Position gemerkt). Konten bzw. Wertpapiere lassen sich unten einzeln abwählen – die Linie der Position bleibt, beim Darüberfahren steht zusätzlich die Summe der Auswahl. Beim Wechsel der Position ist wieder alles gewählt.
- Für die Wertpapiere bitte die Kontostände einmal neu einlesen (dabei werden jetzt auch Name und ISIN der Wertpapiere übernommen).

## 3.10.7 (2026-11-08 21:57)
- Historische Kontostände der Depots: Macht eine Anlage fast das ganze Depot aus, wurde sie mit MoneyMoneys Eintrag für den Depotwert insgesamt verwechselt. Jetzt gilt der Eintrag, der am genauesten zur Summe der übrigen passt – also MoneyMoneys gespeicherter Depotwert. Bitte die Kontostände neu einlesen.

## 3.10.6 (2026-11-08 21:47)
- Historische Kontostände der Depots: Eine Position, die MoneyMoney später ersetzt oder entfernt hat (z. B. ein Guthaben im Depot), zählt bis zur nächsten Aktualisierung des Depots – auch über ein Monatsende hinweg. Bisher fiel sie schon mit ihrem letzten Punkt weg. Bitte die Kontostände neu einlesen.

## 3.10.5 (2026-11-08 13:15)
- Historische Kontostände: Depots, bei denen MoneyMoney zusätzlich den Depotwert insgesamt aufzeichnet (z. B. Trade Republic), wurden doppelt gezählt. Dieser Eintrag gilt jetzt allein. Bitte die Kontostände einmal neu einlesen.

## 3.10.4 (2026-11-08 04:59)
- „An Tabelle ausrichten“: Die Grafik nutzt links die volle Breite – über den Zeilenüberschriften der Tabelle zeigt sie die Monate davor.

## 3.10.3 (2026-11-08 04:54)
- Kürzel im Titel von „Auswahl“ erklärt: Darüberfahren (am iPhone Tippen) zeigt „C = Bankguthaben · WP = Wertpapiere …“; der Titel ist dafür fein unterstrichen.
- Kürzel für Bankguthaben: „C“ (Cash), in beiden Sprachen.

## 3.10.2 (2026-11-08 04:53)
- Kleine Grafik „Auswahl“: Titel wieder mit „Auswahl:“ davor („Auswahl: BG + WP + FA“).
- Kürzel: Beteiligungen „PE“ (Private Equity), Immobilien „RE“ (Real Estate), in beiden Sprachen.

## 3.10.1 (2026-11-08 04:46)
- Kleine Grafik „Auswahl“: Der Titel nennt die gewählten Positionen stark abgekürzt (z. B. „BG + WP + FA“, ausgeschrieben beim Darüberfahren); eine Position ausgeschrieben, alle Positionen „Nettovermögen“.

## 3.10.0 (2026-11-08 04:37)
Die Bilanz ist als erste Seite in ihrer neuen Form fertig.
- Avale & Bürgschaften (und Kapitalkonten als Eigenkapital) stehen gesammelt in je einer aufklappbaren Zeile unter dem Nettovermögen statt einzeln.
- Der Hinweis zu „(9/12)“ unter der Tabelle entfällt (verschob beim Umschalten die kleinen Grafiken); er steht jetzt im „?“ der Kopfzelle.
- Hilfe zur Bilanz neu gegliedert (Tabelle, große Grafik, einzelne Grafiken); Bilder in Hilfe und README neu.

## 3.9.47 (2026-11-08 04:29)
- „An Tabelle ausrichten“: Wischen oder Ziehen auf der Grafik (auch auf den Achsen) scrollt die Tabelle seitlich; danach rastet sie auf der nächsten Spalte ein.

## 3.9.46 (2026-11-08 04:27)
- Kleine Grafiken: Fläche immer zur Nulllinie hin gefüllt – bei negativen Werten nach oben, so ist das Vorzeichen sofort sichtbar.
- Kleine Grafiken: Kopf, Wertzeile und Grafik teilen sich die Zeilen – die Grafiken und ihre x-Achsen stehen auf gleicher Höhe, auch wenn eine Zeile umbricht.
- Bilanz: Tabellen-Optionen wieder ohne Abstand zur Grafik – in der Kopfzelle der Tabelle: ▸/▾ klappt alle Positionen auf bzw. zu, das Auge (mit Anzahl) zeigt leere und ausgeblendete Konten; Excel wieder oben rechts.

## 3.9.45 (2026-11-08 04:21)
- Bilanz: Klick auf eine Spaltenüberschrift verschiebt die Grafik so, dass der Monat ungefähr über der Spalte steht (statt in der Mitte).
- Bilanz: Der Erklärtext unter der Tabelle steckt jetzt im „?“ neben „Position / Konto“.
- Bilanz: „Konten zeigen“, „Ausgeblendete“ und Excel stehen jetzt direkt über der Tabelle; oben bleibt nur Monate/Jahre (gilt für Grafik und Tabelle). „Ausgeblendete“ erscheint nur, wenn es leere oder ausgeblendete Konten gibt.
- Anzahl der Konten je Position kompakt: „(9/12)“ = 9 von 12 angezeigt (statt „12, 3 ausgeblendet“), einmal kurz unter der Tabelle erklärt.
- Große Grafik: Flächen kräftiger, Positionen dadurch besser zu unterscheiden; Immobilien in wärmerem Braun (klar getrennt von Beteiligungen).

## 3.9.44 (2026-11-08 04:09)
- Bilanz-Grafiken: Standard-Zeitraum in der Monatsansicht 1 Jahr (groß und klein), in der Jahresansicht 3 Jahre; beim Wechsel der Ansicht gilt deren Standard.
- Farben nach Verfügbarkeit: Bankguthaben Grün, Wertpapiere Smaragd, Festanlagen Türkis, Forderungen Blau, Beteiligungen Violett.

## 3.9.43 (2026-11-08 03:58)
- „An Tabelle ausrichten“: Die Skala passt sich den sichtbaren Spalten an (Ausreißer weiter links verzerren nichts mehr).
- Kleine Grafiken: Achse nur so breit wie ihre Beschriftung. Nettovermögen zeigt darunter Ø je Monat, Höchst- und Tiefststand im Zeitraum.
- Farben: Forderungen in Goldgelb (statt Rosa), Immobilien dafür in Braun.
- Zeitraum-Knöpfe je nach Ansicht: Monate 6 M, 1 J, 2 J (Standard 2 J), Jahre 1 J, 3 J, 10 J (Standard 3 J); große Grafik zusätzlich „Alle“. „Alle“ bleibt jetzt auch nach dem Neuaufbau erhalten.
- Bilanz, Monatsansicht: keine Jahresspalten mehr (sie wiederholten nur den Dezember bzw. den laufenden Monat); ein feiner Strich trennt die Jahre.

## 3.9.42 (2026-11-08 03:41)
- Bilanz: „An Tabelle ausrichten“ – die große Grafik steht Spalte für Spalte über der Tabelle (jeder Wert genau über seiner Spalte) und scrollt mit; ohne Werte-Fenster, Zeitraum folgt der Tabelle.
- Kleine Grafiken: „seit …“ entfällt ganz; der Zeitraum oben rechts ist genau der Bezug von Wert (Ende) und Veränderung (Beginn).
- Kontofarben wieder wie in 3.9.40 (die kräftigere Abstufung aus 3.9.41 zurückgenommen).

## 3.9.41 (2026-11-08 03:38)
- Anmeldeseite: Hinweise (z. B. „Touch ID nicht bestätigt …“) stehen zentriert.
- Kleine Grafiken: Zeitraum kompakt oben rechts („Dez 25 – Nov 26“) statt ausgeschrieben unter der Grafik; „seit …“ steht als Hinweis an der Veränderung.
- Achsen: alle Beträge einer Achse in derselben Einheit („5T, 10T, 15T“ statt „5.000, 10T, 15T“).
- Forderungen in Rosa statt Hellblau – klar unterscheidbar von Wertpapieren und Festanlagen.
- Kontofarben innerhalb einer Position deutlicher unterschiedlich, „Zusammensetzung“ kräftiger.

## 3.9.40 (2026-11-08 03:26)
- Beträge an den Achsen: wo es eng ist (kleine Grafiken, Prozente) „T“ und „M“ ohne Leerzeichen („150T“, „1,2M“, „+12T %“), in den breiten Grafiken „Tsd.“ und „Mio.“ (Englisch jeweils „k“, „M“).

## 3.9.39 (2026-11-08 03:19)
- Kontofarben: Konten einer Position haben Abwandlungen ihrer Farbe (benachbarter Farbton, andere Helligkeit), auch bei 5–10 Konten gut unterscheidbar – gleich in Tabelle, großer Grafik und „Zusammensetzung“; ab dem elften Konto schraffiert.
- Kleine Grafiken: Summenlinie bei „Zusammensetzung“ in der Farbe der Position, bei „Auswahl“ in der Mischfarbe der gewählten Positionen statt Blau.
- Grafiken verschieben: auch auf der Monatsachse unten seitlich ziehen.
- Bilanz: Klick auf eine Spaltenüberschrift markiert den Monat in der Grafik nur noch mit der Linie, ohne Werte-Fenster (die Werte stehen in der Tabelle).
- Kurzbeträge einheitlich: „Tsd.“, „Mio.“, „Mrd.“ (Englisch „k“, „M“, „B“), auch bei Prozenten („+12 Tsd. %“).
- Konten mit „P2P“ im Namen werden als Festanlage vorgeschlagen (bisher Darlehen). Hilfe: Faustregel Wertpapiere oder Festanlagen.

## 3.9.38 (2026-11-08 02:57)
- Bilanz: Klick auf eine Spaltenüberschrift (Monat oder Jahr) zeigt diesen Monat in der Grafik – Zeitraum bleibt gleich lang, die Werte erscheinen daneben.
- Kleine Grafiken: „Zusammensetzung“ hat nur noch die Auswahl als Überschrift; bei „Auswahl“ stehen die Positionen unter der Grafik, damit alle drei Grafiken auf gleicher Höhe beginnen. Prozente über 1000 ohne Tausenderpunkt, ab 10 000 % in Tausend („12T %“), nicht berechenbar: ∞. Achsen: „T“ und „Mio.“ (Englisch „k“ und „M“).

## 3.9.37 (2026-11-08 02:39)
- Bilanz: Hauptgrafik zeigt beim Öffnen die letzten drei Jahre bis heute (statt einem Jahr).

## 3.9.36 (2026-11-08 02:31)
- „Kapitalfluss“ heißt jetzt „Cashflow“. Positionen kürzer: „Wertpapiere“ (statt Handelbare Anlagen) und „Festanlagen“ (statt Gebundene Anlagen).
- Bilanz: Tabelle zeigt beim Öffnen den laufenden Monat (bzw. das laufende Jahr) ganz rechts. „Konten zeigen“ / „Nur Positionen“ statt „alle aufklappen“, „Ausgeblendete“ statt „Alle Zeilen“ (Cashflow und Planung: „Leere Zeilen“); das „?“ daneben erklärt beides.
- Kleine Grafiken: Zeitraum oben rechts (1 J, 3 J, Alle), Standard 1 Jahr. Nettovermögen ohne Positionsliste. „Auswahl“ zeigt beim Darüberfahren jede Position einzeln und die Summe. Prozentuale Veränderung mit höchstens drei Ziffern (über 100 % ohne Nachkommastelle). „Zusammensetzung“: Auswahl unter dem Titel, nur Konten, die im Zeitraum nicht durchgehend 0 € stehen, Farben auch im Dunkelmodus gut lesbar.
- Updates: Änderungen tragen jetzt auch die Uhrzeit der Version.

## 3.9.35 (2026-11-08)
- Bilanz: dritte Grafik – eine Position wählen und ihre Zusammensetzung nach Konten sehen (gestapelt, eigene Pastellfarben, bei sehr vielen Konten zusätzlich schraffiert, mit Legende). Aufgeklappte Konten tragen in der Tabelle denselben Farbton wie in der großen Grafik.
- iPhone: Seite nicht mehr breiter als der Bildschirm – die Leiste der Bereiche (und Reiter) lässt sich bei vielen Einträgen seitlich schieben.
- Grafiken am iPhone: auf dem Streifen mit den Beträgen links seitlich ziehen verschiebt den Zeitraum; zwei Finger verschieben und zoomen, ohne dass dabei die Werte-Anzeige erscheint; nur ein Tippen springt zur Spalte.
- „?“ am iPhone: erstes Tippen zeigt den Hinweis, zweites öffnet die Hilfe. Der Zusatz „Klick: mehr in der Hilfe“ entfällt.

## 3.9.34 (2026-11-08)
- Am Mac legt Kontor keine Offline-Kopie der Seite mehr an (die gibt es nur fürs iPhone); vorhandene werden entfernt. Dadurch zeigt nach einem Portwechsel die alte Adresse keine Anmeldeseite mehr.
- Absichern über Tailscale: Schritt-für-Schritt-Anleitung (Regel kopieren, „Access controls“, „JSON editor“, gesamten Text ersetzen, „Save“) und eine Prüfung: Kontor liest die Regeln, die Tailscale auf dem Mac anwendet, und zeigt „abgesichert“, „noch weitere Ports erreichbar“ oder „Kontor gesperrt“.

## 3.9.33 (2026-11-08)
- „Zugriff einschalten“: Die Seite wartet jetzt auf den neu gestarteten Dienst und lädt dann selbst neu (vorher konnte sie zu früh neu laden und hängen bleiben). Während das Zertifikat geholt wird, steht ein Hinweis da.
- Port oder Adresse ändern (Einstellungen → Zugang → Erweitert): Kontor prüft, ob der Port frei ist, startet neu und öffnet die Seite unter dem neuen Port; die iPhone-Adresse nutzt ihn ebenfalls. Nur am Mac.
- Bilanz-Grafiken: 1/3/10 J zeigen genau so viele Monate bis heute (ohne Plan), die Veränderung bezieht sich damit auf den ganzen Zeitraum; der Plan bleibt per Wischen nach rechts oder „Alle“ erreichbar.
- Tailscale-Abfrage schneller und ohne Warten beim Öffnen der Seite.
- „Verlauf aus Umsätzen“ statt „Umsätze“.

## 3.9.32 (2026-11-08)
- Zugriff vom iPhone: Kontor fragt Tailscale jetzt direkt über dessen lokale Schnittstelle ab (wie Tailscales eigenes Kommandozeilenprogramm) und holt auch das Zertifikat so. Behebt „The Tailscale GUI failed to start“, wenn das Programm in Tailscale.app aus dem Hintergrunddienst nicht startet. Schlägt beides fehl, nennt Kontor beide Gründe.

## 3.9.31 (2026-11-08)
- README auf GitHub schlank: Einführung, Bilder, Installation, Entwicklung; alles Weitere nur noch in der Hilfe (keine doppelt gepflegten Texte). Sicherheit, Kommandozeile und Datenordner stehen jetzt vollständig in der Hilfe („Für Fortgeschrittene“); veraltete Angabe zum Dienstnamen korrigiert.
- Time Machine: Hinweis, dass „gesichert“ der Standard ist und „Ausschließen“ nur eine Markierung am Datenordner setzt (nicht die Time-Machine-Einstellungen ändert, daher nicht in deren Ausschlussliste sichtbar).

## 3.9.30 (2026-11-08)
- Bilanz: unter der Tabelle zwei eigene Kurven – Nettovermögen allein und die Summe frei wählbarer Positionen (Standard: Bankguthaben, handelbare und gebundene Anlagen), je mit eigenem Zeitraum, Zoom und einer Achse, die sich den sichtbaren Werten anpasst.
- Tabellen: Planwerte blass und schraffiert, laufender Monat nur blass (statt blau), über die ganze Spalte.
- Abgleich: liest nur die letzten 30 Tage und prüft jeden Kontostand; passt einer nicht (z. B. nachträgliche Buchung mit altem Datum), liest Kontor sofort alles. Vollständig sonst alle 7 Tage (einstellbar); „bevorzugt nachts“ entfällt.
- Adressen der Oberfläche englisch (z. B. #planning, #settings/access, #help/…); alte Lesezeichen leiten weiter. Hilfe-Dateien und Bilder englisch benannt.
- Einrichtung mit Tätigkeiten benannt („MoneyMoney verbinden“, „Historische Kontostände einlesen“ …).
- Einstellungen → Zugang: „Am Mac“ und „Passwort“ oben, „Zugriff vom iPhone“ darunter. Kontor nennt den Grund, wenn Tailscale nicht verbunden ist, prüft auf Knopfdruck neu und fragt Tailscale bei Bedarf in der Sitzung des Nutzers ab. Neu: „Absichern“ mit fertiger Tailscale-Regel, die nur Kontor erreichbar macht; Zertifikat auch mit der App-Store-Version von Tailscale.
- Updates: Änderungen der neuesten Version direkt sichtbar, frühere aufklappbar; Einstellungen → Updates führt zur Seite Updates.

## 3.9.29 (2026-11-08)
- Hilfe neu: dieselbe ausführliche Anleitung wie auf GitHub (docs/hilfe.md, docs/help.md), mit Bildern, Inhaltsverzeichnis, Suche und Sprungmarken. Die „?“ führen per Klick zum passenden Abschnitt; lange Hinweise auf den Seiten sind gekürzt und verweisen auf die Hilfe.
- README kürzer, mit Bildern des Tools (frei erfundene Daten) und Verweisen in die Hilfe; veraltete Angaben korrigiert.
- Kategorien → Kontor-Kategorien & Regeln: Erklärung passt jetzt zur Regel „MoneyMoney ist maßgeblich“.

## 3.9.28 (2026-11-08)
- Zugriff vom iPhone (Einstellungen → Zugang, auch als Schritt in der Einrichtung): Kontor erkennt Tailscale, zeigt die Einrichtung in fünf Schritten mit Häkchen und schaltet den Zugriff per Knopf ein oder aus (Zertifikat über Tailscale, Neustart automatisch) – kein Terminal mehr nötig.
- Übersicht wer/wo/was: Geräte im Tailscale-Netz, von überall ohne offenen Port, Verschlüsselung und Gültigkeit des Zertifikats; Link zum Kopieren für das iPhone.
- Feineinstellung: „Von unterwegs nur ansehen“ (Standard) oder „ansehen und bearbeiten“; Offline-Ansicht auf dem iPhone abschaltbar. Zugangseinstellungen nur am Mac.
- Ist Tailscale beim Start noch nicht verbunden, öffnet Kontor die Adresse, sobald es geht (vorher erst nach einem Neustart).

## 3.9.27 (2026-11-07)
- Einstellungen neu gegliedert: Allgemein (Betrieb, MoneyMoney, Belege), Zugang, Updates, Steuer (eigener Reiter), Sichern & Zurücksetzen. Bereiche, Konten und Kategorien nur noch in der Einrichtung; „Umsätze lesen (Monate)“ steht unter MoneyMoney und ist erklärt. „Einrichtung prüfen“ (prüft alle Konto- und Kategoriebezüge gegen MoneyMoney) steht jetzt in der Einrichtung.
- Sicherung: nur noch verschlüsselt mit eigenem Passwort (enthält deine Finanzdaten, jetzt auch die aus MoneyMoney übernommenen Kontostände); Laden fragt das Passwort ab. Sichern und Laden nur am Mac.
- Einstellungspaket: immer ohne UUIDs und ohne Planung (zum Weitergeben); Unterschied zur Sicherung oben auf der Seite erklärt.
- Time Machine: Stand wird angezeigt (gesichert/ausgeschlossen), ein Knopf schaltet um. Diagnosedatei nur noch unter Protokoll.
- Updates: Quelle als GitHub-Adresse; Port erklärt.
- Mehr Abstand zwischen Text und Eingabefeldern. Laufender Monat und laufendes Jahr leicht blass (noch nicht abgeschlossen).

## 3.9.26 (2026-11-07)
- Kategorien → Auswahl (auch als Schritt in der Einrichtung): je Kategorie aus MoneyMoney „Eigene Zeile“, „Zur Oberkategorie“ (samt Unterkategorien; Kapitalfluss und Planung, Steuer bleibt genau) oder „Nicht verwenden“ (in Kontor wie ohne Kategorie, erscheint unter Zuordnen). Schnellwahl „Nur oberste Ebene als Zeile“. In MoneyMoney ändert sich nichts.

## 3.9.25 (2026-11-07)
- Kategorien: MoneyMoney ist maßgeblich – hat ein Umsatz dort eine Kategorie, gilt sie. Umsätze ohne Kategorie ordnest du in Kontor zu.
- „Kategorien zurückschreiben“ (Einstellungen oder „Einschalten“ unter Kategorien, nur am Mac): Zuordnungen aus Kontor setzt Kontor auch in MoneyMoney – nur das Kategoriefeld, direkt vorher neu gelesen und geprüft. Eine vorhandene andere Kategorie nur nach Rückfrage („In MoneyMoney ersetzen“ oder „Nur in Kontor“); von Kontor gesetzte lassen sich ohne Rückfrage ändern.
- Fehlt die Kategorie in MoneyMoney, wartet die Zuordnung (Hinweis unter Kategorien) und wird nach dem Anlegen beim nächsten Abgleich nachgetragen.
- Kategorienbaum aus MoneyMoney mit vollständigen Pfaden (vorher nur der Name der Kategorie).
- Umsätze: Mehrfachauswahl ordnet über denselben geprüften Weg zu. „Datei hierher ziehen“ im Umsatzfenster wieder richtig beschriftet.

## 3.9.24 (2026-11-07)
- Schnelleres Lesen: Ein Abgleich liest nur die Umsätze der letzten drei Monate aus MoneyMoney und übernimmt ältere aus dem letzten vollständigen Lesen. Vollständig gelesen wird alle 24 Stunden (einstellbar, nachts schon nach 12), nach eigenen Buchungen und mit „Alles neu lesen“ (Synchronisierung).
- Bankabruf ohne neue Daten: keine Neuberechnung mehr, nur die Abrufzeiten werden aktualisiert.
- Neuberechnung etwas schneller (Regeln lernen nur beim vollständigen Lesen, Kapitalfluss ordnet jede Kategorie nur einmal ein).

## 3.9.23 (2026-11-07)
- Sync-Knopf: Zeigt nach dem Abgleich wieder „Sync“, auch wenn währenddessen ein automatischer Abgleich lief oder das Fenster im Hintergrund war (Status wird während eines Abgleichs alle 3 s und beim Zurückkehren ins Fenster sofort geprüft).
- Automatischer Abgleich nach neuen Daten in MoneyMoney: wartet, bis MoneyMoney mit dem Abruf fertig ist (45 s ohne weitere Änderung), statt je Bank einen eigenen Lauf zu starten; was ein Abgleich gerade gelesen hat, löst keinen zweiten Lauf mehr aus.

## 3.9.22 (2026-11-07)
- Einrichtung → Konten: Hinweis „Vorschlag: …“ unter den Feldern entfällt. Gestrichelt = Vorschlag gewählt, durchgezogen = eigene Wahl (jetzt bei allen Konten); der Vorschlag steht weiter in der Auswahl.
- Sprache überall als Auswahlliste (Anmeldung, Einrichtung, Einstellungen); in der Einrichtung nicht mehr abgeschnitten.
- Einrichtungsschritt „Verbindung“ heißt „MoneyMoney-Verbindung“.

## 3.9.21 (2026-11-07)
- Einstellungen in Reitern: Allgemein, Zugang, Updates, Sichern & Zurücksetzen.
- Updates: automatische Prüfung täglich, wöchentlich oder nie (Einstellungen → Updates); die Updates-Seite zeigt die Einstellung mit Link.
- Bilanz: „Geld unterwegs“ heißt „Geldtransit“; ein Klick zeigt die erkannten Buchungspaare. „Wertpapiere“ heißt „Handelbare Anlagen“ (auch Krypto und Edelmetall).
- Bilanz: Plan immer an, Planwerte blasser statt gelb; der Plan reicht immer bis Dezember. Aufgeklappte Positionen zeigen ihre Konten in der Grafik.
- Konten mit Umsätzen: Sind alle Umsätze geladen, gibt es vor dem ersten Umsatz keinen Stand mehr – wie in MoneyMoney.

## 3.9.20 (2026-11-07)
- Kontostände aus MoneyMoney, Depots: Manche Depots führen in MoneyMoney zusätzlich einen Eintrag mit dem Depotwert insgesamt (die Summe ergab deshalb genau das Doppelte). Kontor erkennt diesen Eintrag, prüft ihn über seinen ganzen Verlauf gegen die einzelnen Wertpapiere und nimmt dann ihn als Depotwert.

## 3.9.19 (2026-11-07)
- Bilanz: Positionen „Verbindlichkeiten“ und „Gebundene Anlagen“ (Festgeld, Bausparvertrag, Lebens-/Rentenversicherung); „(rechts: Plan)“ entfällt. Englisch in gängiger Finanzsprache: Cash, Securities, Term deposits & pensions, Real estate, Private equity, Receivables, Liabilities.
- Bilanz-Grafik: Standard 1 Jahr; Auswahl 1 J, 3 J, 10 J, Alle; Feld mit der Zahl der angezeigten Monate (eigene Zahl eingeben); Bedienhinweis nur noch im Fragezeichen.
- Seitenleiste: Knopf „Sync“ (gleich breit wie „Sperren“); Ladesymbol unten links sitzt richtig.
- Kontostände aus MoneyMoney: Bei nicht übernommenen Depots nennt das Protokoll Alter des letzten Punkts und Verhältnisse zum Depotwert (nur Prozent).

## 3.9.18 (2026-11-07)
- Kontostände aus MoneyMoney, Depots: Jedes Wertpapier wird für sich gelesen (Wert zum jeweiligen Zeitpunkt); der Depotwert ist die Summe der gehaltenen Wertpapiere, ein verkauftes zählt nach seinem letzten Wert nicht mehr. Übernommen, wenn das den heutigen Depotwert ergibt.
- Vor der ersten Aufzeichnung in MoneyMoney gilt der Stand davor (bei neuen Konten und Depots 0) statt „unbekannt“ mit dem ersten Wert. Neues Einlesen ersetzt den bisherigen Stand vollständig.
- Verlauf-Fenster: „Monat ergänzen“ fügt den eingegebenen Monat ein; die Grafik zeigt beim Darüberfahren Monat und Stand.

## 3.9.17 (2026-11-07)
- Kontostände aus MoneyMoney: MoneyMoney speichert je Konto und Tag die Veränderung, nicht den Saldo (Protokoll: 100 % der Tage passen so). Kontor rechnet die Monatsend-Stände jetzt wie MoneyMoney rückwärts vom aktuellen Saldo; Depots über die Wertveränderung ihrer Wertpapiere, wenn deren Summe den aktuellen Depotwert ergibt. Künftig datierte Punkte werden berücksichtigt. Die ausführliche Fehlersuche im Protokoll ist wieder entfernt.

## 3.9.16 (2026-11-07)
- Einrichtung → Verbindung: Fortschrittsbalken beim Lesen aus MoneyMoney (Konten, Umsätze, Depotbestände, Kategorien); die Dauer schätzt Kontor aus dem letzten Lesen.
- Kontostände aus MoneyMoney: Konten, deren Verlauf nicht zu den Umsätzen passt, verhindern nicht mehr die Übernahme der übrigen (vor allem der Depots); sie behalten die Salden, die Kontor aus ihren Umsätzen rechnet. Vergleich jetzt auf den Cent genau. Das Protokoll prüft für solche Konten mehrere Deutungen (nur Anteile, keine Beträge).

## 3.9.15 (2026-11-07)
- Kontostände aus MoneyMoney: Der Verlauf wird jetzt an den Salden geeicht, die Kontor aus den Umsätzen kennt (auch, ob ein Punkt den Stand vom Vortag zeigt, z. B. am Monatsersten). Ein Konto wird nur übernommen, wenn mindestens 70 % seiner Punkte passen. Gelesen wird ausschließlich (nur SELECT); ein Test stellt das sicher. Scheitert die Erkennung, nennt das Protokoll nur Anzahlen zur Fehlersuche.
- Bilanz-Grafik: Waagerechtes Wischen verschiebt den Ausschnitt bei gleicher Länge (auch am Rand); Zusammen-/Auseinanderziehen zoomt (auch in Safari); Doppelklick vergrößert auf den halben Zeitraum. Die Grafik ist immer sichtbar.
- Verlauf-Fenster eines Kontos: mit Grafik; Klick daneben schließt es.
- Übersicht: Klick auf eine Kachel oder Grafik öffnet Bilanz bzw. Kapitalfluss.
- Positionen: „Bankguthaben“ (grün), „Wertpapiere“ (blau), „Festgeld & Vorsorge“, „Forderungen“.
- Updates: alle Änderungen früherer Versionen aufklappbar.

## 3.9.14 (2026-11-07)
- Kontostände aus MoneyMoney: liest jetzt MoneyMoneys tatsächliche Tabellen – Saldo-Verlauf (balance_chart) und für Depots den Wert der Wertpapiere je Abruf (portfolio_chart). Konten werden über IBAN, sonst Kontonummer + BLZ, sonst Namen zugeordnet; gleichnamige Konten entscheidet der aktuelle Saldo. Übernommen wird nur, was eindeutig passt.

## 3.9.13 (2026-11-07)
- Bilanz: „Geld unterwegs“ unter Liquidität – Umbuchungen zwischen eigenen Konten, die am Monatsende abgebucht, aber erst im Folgemonat gutgeschrieben sind (oder umgekehrt), zählen am Monatsende mit; das Nettovermögen knickt nicht mehr scheinbar ein.
- Ansicht: nur noch „Monate“ (mit Jahressummen, Standard) und „Jahre“. Die Schalter oben rechts sind weg: „Alle Zeilen“ (leere und ausgeblendete) und „Plan“ stehen in der Werkzeugleiste von Bilanz und Kapitalfluss, „inflationsbereinigt“ nur in der Planung. Plan ist standardmäßig an.
- Bilanz: die zweite Sicht „MoneyMoney-Gruppen“ entfällt.
- Menü kürzer: „Zuordnen“ ist ein Reiter unter „Kategorien“, „Pakete“ ein Reiter unter „Einstellungen“ (Sicherung & Pakete), die Seite „Depots“ entfällt – die Positionen eines Depots stehen oben in seinem Verlauf-Fenster.
- Anmeldeseite ohne den Text „Zugang gesperrt.“; Updates zeigen das Datum der Version.
- Aufgeräumt: Übernahme von Daten und Diensten früherer Versionen, deutsche Befehlsnamen und alte Einstellungsformate entfernt; restliche feste Texte (Excel-Export, Fehlermeldungen, Kommandozeile) stehen im Sprachkatalog.

## 3.9.12 (2026-11-07)
- Kontostände aus MoneyMoney: Datenbanken mit Volltextsuche (eigener Tokenizer von MoneyMoney) und eigenen Sortierfolgen werden jetzt gelesen; solche Tabellen werden übersprungen, Vergleiche laufen binär. Das Protokoll nennt das Ergebnis der Suche (nur Tabellen- und Spaltennamen, keine Inhalte).

## 3.9.11 (2026-11-07)
- Bilanz mit Grafik: Zusammensetzung des Vermögens im Zeitverlauf in den Farben der Positionen, mit Nettovermögen, Plan und „heute“. Monatsgenau: Zeigen zeigt Monat und Werte, Ziehen vergrößert, 1/3/5/10 Jahre oder alles, Klick springt zur Spalte der Tabelle. Abschaltbar.
- Tabellen (Bilanz, Kapitalfluss, Planung): Spalten rasten ein – die erste sichtbare Spalte ist nie mehr angeschnitten, auch ganz rechts.
- Englisch als zweite Sprache: Auswahl auf der Anmeldeseite, in der Einrichtung und in den Einstellungen. Alle Texte stehen gebündelt in einem Katalog (web/i18n.js), auch die Meldungen des Dienstes.
- Kontostände aus MoneyMoney: Bibliothek wird robuster gewählt (Fallback, falls macOS-SQLite die Speicherfunktion fehlt).
- Entfernt: die nicht mehr genutzte Schätzung von Depotständen aus Käufen/Verkäufen samt Verrechnungskonto-Einstellung.

## 3.9.10 (2026-11-07)
- Kontostände aus MoneyMoney: Fehler nach dem Entschlüsseln behoben (Programmfehler beim Öffnen der Datenbank im Arbeitsspeicher auf dem Mac).

## 3.9.9 (2026-11-07)
- Technische Namen auf Englisch, die Oberfläche bleibt Deutsch (Grundlage für weitere Sprachen): Programmdateien, Datendateien, Schnittstellen-Adressen, Kommandozeilenbefehle (deutsche Befehle gehen weiter) und Protokollmeldungen.
- Vorhandene Daten werden beim Start automatisch auf die neuen Dateinamen umgestellt; der Hintergrunddienst zieht einmalig unter seinen neuen Namen um.
- `Deinstallieren.command` heißt jetzt `Uninstall.command`, Vorlagen liegen unter `templates/`.

## 3.9.8 (2026-11-07)
- Kontostände aus MoneyMoney als Einrichtungsschritt 4 (nach „Konten“): MoneyMoney beenden, „Im Finder zeigen“ (markiert MoneyMoney.sqlite, ohne Freigabe), Datei ins Fenster ziehen, Passwort im macOS-Fenster. Übernommen wird der Verlauf aller Konten als Monatsend-Stände, nur nach Prüfung am aktuellen Saldo; verschlüsselt gespeichert und in Bilanz und Verlauf-Fenster genutzt (eigene Einträge gehen vor).
- Sicherer und sparsamer: Entschlüsselung an Ort und Stelle, SQLite liest direkt aus diesem Puffer (keine Kopie, Bedarf etwa Dateigröße, Prüfung des Arbeitsspeichers); danach alles mit Nullen überschrieben. Gesucht wird in SQLite, Tabellen mit Zugangsdaten werden nicht angesehen. Verarbeitung im Hintergrund mit Fortschrittsanzeige.
- Dateien umbenannt: Präfix „mm_“ nur noch für Teile, die direkt mit MoneyMoney sprechen (mm_bridge, mm_historie).
- Bereichsauswahl oben mittig, kleine Schalter (Plan, inflationsbereinigt, leere Zeilen) rechts; Ladesymbol im Synchronisieren-Knopf mittig.

## 3.9.7 (2026-11-07)
- Depot-Historie aus MoneyMoney, Schritt 1, ohne jede macOS-Freigabe: Die Datei „MoneyMoney.sqlite“ wird unter Synchronisierung ins Fenster gezogen (bleibt verschlüsselt bis in den Arbeitsspeicher). Das Passwortfenster wird nur für diesen Vorgang erzeugt und danach gelöscht; Schlüssel und entschlüsselte Daten liegen nur in Puffern, die danach mit Nullen überschrieben werden; SQLite schreibt keine Zwischendateien. Kein sqlcipher nötig.
- Der vorab übersetzte Passwort-Helfer aus 3.9.6 wird beim Start entfernt.
- `CLAUDE.md` mit den Projektregeln (Prüfen, Version, Sicherheit).

## 3.9.6 (2026-11-07)
- Depot-Historie aus MoneyMoney, Schritt 1 (Synchronisierung → Depots): „Datenbank prüfen“ liest den Aufbau von MoneyMoneys Datenbank. Das Passwort gibst du in einem eigenen macOS-Fenster ein (kleiner Helfer, wird beim Start übersetzt); Kontor erhält nur den daraus berechneten Schlüssel, entschlüsselt nur im Arbeitsspeicher (macOS CommonCrypto, keine Kopie auf der Festplatte, kein Fremdprogramm), nur lesend und nur bei beendetem MoneyMoney. Währenddessen keine Update-Prüfung.
- Sparsamer im Hintergrund: ohne laufendes MoneyMoney nur einmal pro Minute ein kurzer Blick, mit MoneyMoney alle 30 Sekunden.
- Hinweis, wenn MoneyMoney lief, Kontor aber nicht lesen konnte (z. B. fehlende Berechtigung) – unten links und unter Synchronisierung.

## 3.9.5 (2026-11-07)
- Schnellabgleich: Ist MoneyMoney offen und entsperrt, liest Kontor alle 20 Sekunden nur die Kontenliste (unter einer Sekunde) und merkt sich die Stände – ein kurzer Blick in MoneyMoney genügt. Geänderte Daten lösen danach den vollen Abgleich aus.
- Depotstände zählen für den Monat, in dem MoneyMoney sie abgerufen hat (Abruf am 31., gelesen am 2. → richtiger Monat).
- Hat MoneyMoney ein Depot abgerufen, während Kontor nicht lief, meldet Kontor die möglicherweise fehlenden Monate (Synchronisierung, unten links). Schlief der Mac, gibt es keine Meldung, weil auch MoneyMoney nichts abgerufen hat.

## 3.9.4 (2026-11-07)
- Kein Zugriff auf MoneyMoneys Datenbank: die Prüfung aus 3.9.3 ist wieder entfernt. Kontor nutzt nur MoneyMoneys Skript-Schnittstelle (Freigabe „Automation → MoneyMoney“).
- Synchronisierung: neuer Abschnitt „Depots: Wertverlauf“ – ab wann Stände bekannt sind (eigene Aufzeichnung bzw. eingetragene Werte), mit „Stände eintragen“ je Depot.

## 3.9.3 (2026-11-07)
- Kontostand-Historie aus MoneyMoney, Schritt 1: Unter Einrichtung → Konten liest „Aufbau prüfen“ den Aufbau von MoneyMoneys Datenbank (nur Tabellen- und Spaltennamen, keine Beträge) und legt ihn als „mm-datenbank-aufbau.txt“ in den Kontor-Ordner. Nur am Mac, nur lesend, Passwort wird weder gespeichert noch protokolliert. Voraussetzung: `brew install sqlcipher`.

## 3.9.2 (2026-11-07)
- Einrichtung: oben steht nur „Einrichtung“, darunter der Name des Schritts wie im Einrichtungsplan („Verbindung“, „Bereiche“, „Konten“).
- Einzahl/Mehrzahl: „Ein Konto“ bzw. „N Konten“ statt „Konto/Konten“.
- Verlauf-Fenster: Monate untereinander; das Umstellen zwischen Umsätzen und Kontoständen ist erst eine Vorschau („Speichern“ übernimmt, „Verwerfen“ geht zurück). Aus der Kontentabelle geöffnet, zeigt es die dort gewählte, noch nicht gespeicherte Quelle.
- Keine Schätzung von Depotständen mehr (auch keine Auswahl eines Verrechnungskontos dafür); vor dem ersten bekannten Stand steht gekennzeichnet der erste Wert.
- Kapital- und Gesellschafterkonten werden wie Gesellschafterdarlehen vorgeschlagen: in der Gesellschaft Schuld an den Gesellschafter, privat Forderung. „Kapitalkonten (Eigenkapital)“ bleibt wählbar.
- Vorschlag nur gestrichelt umrandet (ohne Farbe); „Wird neu berechnet …“ passt in eine Zeile.
- Klick auf „Kontor“ führt zur Übersicht, Klick auf die Versionsnummer zu den Updates.

## 3.9.1 (2026-11-07)
- Bilanz: eine Tabelle statt Struktur + Konten – Positionen farbig und aufklappbar (anfangs zugeklappt, „alle aufklappen“), Plan-Spalten rechts in derselben Tabelle statt einer zweiten Tabelle darunter.
- Tabellen scrollen waagerecht zur aktuellen Spalte (Monat bzw. Jahr), auch in der Jahresansicht; mit Plan bleiben die Plan-Spalten rechts im Blick.
- Senkrechte Scrollposition je Reiter: beim Wechsel kommt die zuletzt dort gesehene Stelle (sonst oben), nicht die des vorigen Reiters.
- Depots ohne älteren Stand: Kennzeichen „vor … unbekannt“ (dort steht rückwärts der erste bekannte Wert). Verrechnungskonto für die Schätzung auch ohne Bankleitzahl, wenn Depot und Konto allein in einer Untergruppe liegen.
- Bilanzpositionen & Verlauf: Abweichung vom Vorschlag bleibt unter der Auswahl sichtbar („Vorschlag: …“), auch nach dem Speichern. Ausgegraute Konten folgen sofort der geänderten Monatszahl bei „nach Aktivität“.
- Privat geführtes Kapitalkonto mit Guthaben wird als Beteiligung vorgeschlagen (in einer Gesellschaft bleibt es Eigenkapital); Hilfetext erklärt, warum Kapitalkonten der Gesellschaft nicht doppelt zählen.
- Anmeldung: Touch ID bei der Einrichtung und in den Einstellungen wählbar. Eingeschaltet nur Touch ID (kein Passwortfeld, kein gleichzeitiges Ausfüllen durch den Browser), Passwort über „Stattdessen Passwort eingeben“; ausgeschaltet nur Passwort. Der macOS-Dialog heißt jetzt „Kontor möchte die Finanzübersicht entsperren“ (Helfer wird vom Dienst selbst übersetzt).

## 3.9.0 (2026-11-07)
- Konten überall in der Reihenfolge von MoneyMoney statt alphabetisch (Einrichtung, Bilanz, Gruppenansicht, Synchronisierung).
- Einrichtung · Bilanzpositionen & Verlauf: Konten nach Bereichen gruppiert, in der Reihenfolge unter „Bereiche“; doppelte Unterüberschriften in der Einrichtung entfallen.
- Vorschlag: in der Auswahl immer mit „(Vorschlag)“ gekennzeichnet (auch bei bestätigten Konten); gestrichelt, solange ein neues Konto den Vorschlag trägt – auch nach dem Zurückwechseln. Keine Kursivschrift mehr.
- Neue Seite „Synchronisierung“: Datenstand je Konto (letzter Abruf, Rückstand), Konten ohne Bankabruf getrennt, je Konto festlegbar. Unten links nur noch die beiden Zeitpunkte, ein Hinweis mit Anzahl zurückliegender Konten, Klick führt zur Seite.
- Offline-Konten zählen nicht mehr für den Datenstand: MoneyMoney setzt den Abrufzeitpunkt auch bei ihnen; erkannt werden sie an fehlender Bank-/Kontonummer, an Regeln, die in sie buchen, und an Kontor-Buchungen.
- Kopfzeile: Bereichsauswahl immer oben rechts. Ansicht (Monate/Jahre, Plan, inflationsbereinigt, leere Zeilen) steht in der Werkzeugleiste der Seite neben dem Excel-Export; der Bereichsname wird darunter nicht noch einmal genannt.
- „Verbindung prüfen“ liest jetzt auch die Depotpositionen.

## 3.8.1 (2026-11-07)
- Position und Verlauf bestätigter Konten werden auch beim automatischen Abgleich festgelegt (nicht erst beim nächsten Neuberechnen).

## 3.8.0 (2026-11-07)
- Einrichtung · Bereiche: Reihenfolge mit ▲ ▼ änderbar (gilt für die Bereichsleiste). Vorschlag ohne Einrichtung: Hauptbereich zuerst, dann weitere private Bereiche, dann Gesellschaften; Art-Erkennung wie in der Oberfläche.
- Einrichtung · Bilanzpositionen & Verlauf: kein „auto“ mehr. Position und Verlauf werden fest gespeichert; vorgeschlagen wird nur bei neuen Konten (gestrichelt markiert). Bereits bestätigte Konten mit „auto“ werden beim nächsten Neuberechnen einmalig auf den erkannten Wert festgelegt – Umbenennen, Umgruppieren oder ein anderer Kontotyp in MoneyMoney verschiebt danach nichts mehr.
- Anzeige je Konto: „nach Aktivität“ (laufend geprüft), „immer anzeigen“, „ausblenden“. Grau = ausgeblendet; ändert sich sofort mit der Auswahl. In Bilanz und Depots heißt es „ausgeblendet“ statt „inaktiv“.
- Auswahlfelder gleich breit, „Verlauf…“ steht untereinander.
- Fortschrittsanzeige beim Neuberechnen: feinere Schritte (Kategorien lernen/zuordnen, je Bereich Monatsstände/Zahlungsströme/Bilanz, nach Umsatzzahl gewichtet), laufende Streifen, Sekundenzähler, Balken rückt zwischen den Meldungen weiter.
- Schneller: Liest Kontor unveränderte Daten aus MoneyMoney (automatischer Abgleich, Synchronisieren, Verbindung prüfen), bleiben die Zwischenergebnisse erhalten – die nächste Neuberechnung braucht dann Bruchteile einer Sekunde statt eines vollständigen Durchgangs. Nach einem Neustart ohne erreichbares MoneyMoney wird die Auswertung einmal im Hintergrund vorbereitet; nach „Verbindung prüfen“ ebenso.
- Änderungserkennung genauer: Auch geänderte Texte, Kategorien oder Kontonamen in MoneyMoney gelten als Änderung (vorher nur Salden, Abrufzeit, Umsatzzahl).
- Trifft der automatische Abgleich auf eine laufende Neuberechnung, versucht er es nach einer Minute erneut statt erst im nächsten Intervall.

## 3.7.3 (2026-11-07)
- Datenstand unten links in zwei Stufen: „Banken → MM“ (letzter Bankabruf in MoneyMoney) und „MM → Kontor“ (wann Kontor zuletzt gelesen hat). Konten mit Saldo, die beim Bankabruf mehr als einen Tag zurückliegen, werden gemeldet.
- Neuer Knopf „Synchronisieren“ unten links: liest sofort aus MoneyMoney, wendet bei Änderungen die Regeln an (Testmodus laut Einstellung) und aktualisiert die Auswertungen.
- „Nächster Abgleich“ wird nicht mehr angezeigt; die Infozeile oben in der Übersicht entfällt (alles steht unten links). Buchungsvorschläge erscheinen dort als Link.
- „MoneyMoney aktualisieren“ entfernt (Knopf, Einstellung, Befehl `kontor.py aktualisieren`, Bedienungshilfen-Berechtigung).
- Buchungen: Überschrift „Regeln zuletzt angewendet“ statt „Letzter Abgleich“ – ohne Änderung in MoneyMoney werden die Regeln nicht erneut angewendet.
- Menü scrollt bei kleiner Fensterhöhe, Status und Knöpfe bleiben sichtbar.

## 3.7.2 (2026-11-07)
- Statuszeile zeigt, von wann die Daten aus MoneyMoney stammen („Daten vom …“), statt des Zeitpunkts der letzten Neuberechnung; ohne laufendes MoneyMoney kein „nächster Abgleich“.
- Test: Arbeiten ohne MoneyMoney mit dem zwischengespeicherten Stand (Neustart, Neuberechnung, Verlauf).

## 3.7.1 (2026-11-07)
- Einrichtung · Verbindung: prüft auf der Seite alle 3 Sekunden, ob MoneyMoney läuft und entsperrt ist.
- Einrichtung · Bereiche: Anteil nur bei Gesellschaften (bei „privat“ ausgeblendet).
- Einrichtungsschritte einheitlich: „Speichern“, „Speichern und weiter: …“, „Zurück zur Einrichtung“. „Speichern und weiter“ wartet mit Fortschrittsanzeige, bis die Auswertung aktualisiert ist, und öffnet erst dann den nächsten Schritt (so stimmen dort die Vorschläge).
- Neuberechnung meldet ihren Fortschritt (Schritt und Prozent).

## 3.7.0 (2026-11-07)
- Positionen: Vorschlag neu geordnet – Kontoname vor Kontotyp (z. B. „Immobilie …“ als Festgeldanlage → Immobilien), Gruppenname vor allgemeinem Kontotyp (Sparkonto in „Anlagen“ → Geldanlagen), Bausparer und Versicherungen → Geldanlagen; Darlehen und Kautionen nach Vorzeichen (Guthaben = Forderung, Schuld = Verbindlichkeit); Namen mit Wortgrenzen (z. B. „Haushaltskasse“ ist keine Immobilie).
- Neue Positionen außerhalb des Nettovermögens: „Kapitalkonten (Eigenkapital)“ und „Avale & Bürgschaften“; in der Bilanz unter dem Nettovermögen ausgewiesen. Einlagen/Entnahmen über Kapitalkonten erscheinen im Kapitalfluss. Die Beteiligungsregel bewertet eine Gesellschaft ohne ihre Kapitalkonten (vorher ergab sich so ein Wert nahe 0).
- „nicht bilanzieren“ wird überall so angezeigt (vorher teils „ignorieren“).
- Depot-Schätzung aus Käufen/Verkäufen nur noch über ein Konto derselben Bank (nicht mehr über dieselbe MoneyMoney-Gruppe, was falsche Zusammenhänge erzeugte); im Verlauf-Fenster wählbar oder abschaltbar.
- Verlauf-Fenster prüft die Rückrechnung: Anfangssaldo vor der ersten Buchung, vorgemerkte Umsätze, Konten ohne Umsätze; negative Stände bei Spar-, Tagesgeld-, Festgeld- und Bausparkonten erscheinen als Hinweis.
- Hinweis „veraltet?“ bei Konten mit Saldo, aber ohne Buchung und Aktualisierung seit N Monaten.
- „illiquide“ entfällt als Einstellung; Kennzahl „Finanzielle Unabhängigkeit“ und „liquides Nettovermögen“ aus der Übersicht entfernt; Liquidität mit Reichweite in Monaten.
- Bilanzpositionen & Verlauf: ein Hilfe-Symbol oben, Erklärungen in den Spaltenköpfen; nach dem Speichern nur noch Hinweise mit Handlungsbedarf statt aller geprüften Verweise.

## 3.6.0 (2026-11-07)
- Verlauf-Fenster rechnet das gewählte Konto sofort selbst (unter einer Sekunde, auch bei 190.000 Umsätzen) statt auf die Neuberechnung der gesamten Auswertung zu warten; Umschalten, Eintragen und Löschen zeigen das Ergebnis direkt.
- „Kontostände“ bei Bankkonten neu: eingetragene/importierte Stände sind Anker, Monate dazwischen und davor werden von dort aus mit den Buchungen gerechnet (vorher: erster Stand flach fortgeschrieben bzw. eine Depot-Schätzung, die für Bankkonten nicht passt). Die Buchungen bleiben im Kapitalfluss, Abweichungen erscheinen als „Korrektur Kontostand“. Ohne eigene Werte identisch mit „Umsätze“.
- „Umsätze“: eigene Monatswerte zählen dort nicht (Eingabe nur bei „Kontoständen“); ein Import stellt die importierten Konten automatisch auf „Kontostände“.
- Neuberechnung nach Änderungen 6- bis 10-mal schneller: unveränderte Teile (Kategorien-Lernen, Umsatzliste, Steuer, Kapitalfluss nicht betroffener Bereiche, Depot-Verrechnungskonten) werden wiederverwendet; Dateien werden kompakt gespeichert.
- Letzter MoneyMoney-Stand wird verschlüsselt zwischengespeichert: nach einem Neustart (z. B. Update) sind Auswertung und Verlauf sofort da, auch wenn MoneyMoney gesperrt oder geschlossen ist.
- Einrichtung: „Bericht aktualisieren“ aus „Bilanzpositionen & Verlauf“ entfernt (die Auswertung aktualisiert sich nach dem Speichern selbst); Karte „Erste Auswertung erstellen“ nur, solange es noch keine gibt.
- Fehler behoben: Bereichsleiste erschien nach einer Neuberechnung auch auf Seiten außerhalb der Auswertungen.

## 3.5.1 (2026-11-06)
- Verlauf-Fenster: Umschalten zwischen „Umsätze“ und „Kontoständen“ wirkt sofort (vorher zeigte das Fenster bis zum Ende der Neuberechnung die alte Quelle, dadurch schien der Knopf nicht zu reagieren); die Auswahl in der Kontentabelle zieht mit, die Werte aktualisieren sich nach der Neuberechnung von selbst; Fehler werden angezeigt.
- Speichern im Verlauf-Fenster deutlich schneller (Bericht wird nicht mehr bei jeder Anfrage kopiert).
- „Stände“ heißt jetzt „Kontostände“.

## 3.5.0 (2026-11-06)
- Dienst lädt neue Versionen selbst: liegt im Programmordner eine neue Version (Update, git pull), startet er sich neu, sobald kein Abgleich und keine Berechnung läuft; die geöffnete Seite lädt sich danach neu. Vorher lief nach einem Update der alte Code mit der neuen Oberfläche weiter (Ursache für Hänger beim Verlauf und die nicht funktionierende Update-Prüfung).
- Protokoll beginnt bei jeder neuen Version eine frische Datei (ältere bleiben als kontor.log.1 … .5; je höchstens 5 MB).
- Neues Symbol: weißes K auf Blau mit weißem Rand, auch als Symbol für den iPhone-Home-Bildschirm.
- Verständlichere Begriffe: „Abgleich“ statt „Lauf“, „Testmodus“ statt „Probelauf“, „Jetzt buchen“ statt „Scharf ausführen“; Status unten links kompakt mit Erklärung.
- Einrichtung: Verbindung ohne verwirrende Hinweise (Bereiche, Belegordner), Erklärung der Berechtigung nur im Hilfe-Symbol, Knöpfe statt Links; Bereiche ohne „Kennung“ (wird intern vergeben), Hauptbereich klar erklärt.
- Ungespeicherte Änderungen: „Weiter“ fragt „Speichern und weiter?“, Wegnavigieren fragt „verwerfen?“.
- Bilanzpositionen & Verlauf: inaktive Konten werden standardmäßig angezeigt.

## 3.4.1 (2026-11-06)
- Update-Prüfung liest die Version direkt aus dem Hauptzweig (Datei VERSION) statt aus Tags: neue Versionen werden erkannt, sobald sie gepusht sind; Neuerungen kommen aus CHANGELOG.md. Fallback auf Releases bzw. den höchsten Tag.

## 3.4.0 (2026-11-06)
- Bericht 14× schneller (190.000 Umsätze: 154 s → 11 s; Umbuchungs-Paarung und Monatssalden ohne quadratischen Aufwand, Steuer nach Jahren gebündelt). Ergebnis bitgleich zur Vorversion geprüft.
- Neubau nach Änderungen (Verlauf, Zuordnungen, Bereiche, Immobilien) läuft im Hintergrund; mehrere Änderungen werden zu einem Neubau zusammengefasst. Die Oberfläche bleibt bedienbar, unten links steht der Fortschritt, danach lädt die Ansicht selbst neu.
- Entschlüsselte Dateien und die Umsatzliste bleiben im Speicher (nur neu gelesen, wenn sie sich ändern); parallele Lese-/Schreibzugriffe auf den Verlauf gehen nicht mehr verloren.
- Kein „Offline-Ansicht“ mehr am Mac: am Mac selbst gibt es keine Offline-Kopie; am iPhone gilt ein langsamer Mac nicht als offline (Gegenprobe ohne Zeitlimit), im Offline-Modus wird die gespeicherte Kopie sofort angezeigt und alle 30 s geprüft, ob der Mac wieder da ist.
- Seitenwechsel: Ladeanzeige, wenn der Dienst nicht sofort antwortet; Überschrift und Inhalt passen immer zusammen; „Erneut versuchen“ bei Fehlern.
- Abgebrochene Verbindungen erzeugen keine Fehlerprotokolle mehr; „Verbindung prüfen“ läuft nicht doppelt.
- Update-Hinweis als blauer Punkt im Menü „Updates“; Prüfung täglich im Hintergrund (bei fehlendem Netz nach 2 h erneut), blockiert nichts.
- MoneyMoney-Status unten links alle 30 s aktuell, inkl. „gesperrt“; ist MoneyMoney gesperrt oder aus, wird der fällige Lauf jede Minute erneut versucht statt erst nach 30 Minuten.
- Berechtigungen werden erklärt (wofür Kontor sie braucht), in der Verbindung und in der Hilfe.
- „Verbindung prüfen“ mit Ladeanzeige, Knopf während der Prüfung gesperrt.
- Belegordner wird erst beim ersten Beleg und nur nach Rückfrage angelegt (oder anderen Ordner in den Einstellungen wählen).
- Tooltips bleiben immer im Fenster.
- Bereiche: Art und Hauptbereich aus dem Namen vorbelegt (GmbH/GbR/AG … = Gesellschaft, der Rest privat), Anteil in Prozent, Gruppe wählen = alle Konten darunter (angezeigt und gesperrt), einzelnes Konto abwählen löst die Gruppe auf.
- Einrichtung als geordnete Liste.
- Bilanzpositionen & Verlauf kompakter (passt auf einen Bildschirm), Tooltips zu Position, Verlauf, Anzeige; „Verlauf …“ öffnet zuverlässig wiederholt.
- Protokoll-Seite zeigt den Dateipfad und kann die Datei im Finder zeigen.

## 3.3.0 (2026-11-06)
- Installation mit einer Terminal-Zeile (`get.sh`: clone/pull + install.sh); `Installieren.command` entfällt (Gatekeeper blockiert heruntergeladene Skripte). Update aus der Oberfläche lädt das Archiv von github.com statt über die API (die mit 415 antwortete).
- Protokoll ausführlich (DEBUG in der Datei): Anfragen, MoneyMoney-Aufrufe mit Dauer, Berichtsumfang, Konfigurationsänderungen, Update-Schritte, Fehler mit Rückverfolgung.
- Touch ID erscheint nach einer Sperre automatisch, sobald das Fenster wieder aktiv ist; Sitzung wird beim Zurückkehren geprüft.
- iPhone: `python3 kontor.py tls` richtet https über ein Tailscale-Zertifikat ein (Erneuerung durch den Dienst); der Dienst hört immer auf 127.0.0.1 und zusätzlich auf der Tailscale-Adresse.
- Offline-Ansicht als App am iPhone: zuletzt geladene Daten bleiben auf dem Gerät und sind mit Passwort lesbar, wenn der Mac aus oder nicht erreichbar ist (Service Worker; Passwortprüfung auf dem Gerät mit eigenem Prüfwert; nur lesen; Sperre nach Leerlauf).
- Sicherung aller Einstellungen (Konfiguration, Planung, Kategorien, Verlauf, Belegindex) als eine Datei; Einspielen unter Pakete; Zurücksetzen des Programms über die Oberfläche (nur am Mac, mit Passwort, wahlweise samt Passwort).
- Oberfläche durchgängig mit Umlauten (Protokoll und Code bleiben ASCII).

## 3.2.0
- Kontor-eigene Kategorien: Baum aus MoneyMoney übernommen und erweiterbar, Zuordnung je Umsatz in Kontor, Regeln gelernt aus bisherigen Zuordnungen (IBAN, Gegenpartei, Gegenpartei + Zweck) plus eigene Regeln; Seite „Zuordnen“ für offene Umsätze je Gegenpartei; MoneyMoney-Kategorien bleiben Rückfall; Rückschreiben nach MoneyMoney optional.
- Konten einmal bestätigen (Bereich, Position); neue Konten in MoneyMoney erscheinen als „neu“ mit Hinweis.
- Saldenverlauf aus CSV/Excel importieren (Liste, Matrix, transponierte Matrix; Kontozuordnung mit Vorschlag); Depotstände vor dem ersten bekannten Wert aus Käufen/Verkäufen des Verrechnungskontos geschätzt statt flach fortgeschrieben.
- Einrichtung als Bausteine: Verbindung, Bereiche, Bilanzpositionen & Verlauf, Kategorien, Regeln, Immobilien, Planung, Steuer, Belege, Betrieb – einzeln einrichtbar, mit Status; Hilfe-Knöpfe an allen erklärungsbedürftigen Feldern.
- Bereiche unabhängig von der Gruppierung in MoneyMoney: Konten und Gruppen frei zuordnen, Hauptbereich, Art und Anteil je Bereich.
- Bilanz nach Positionen (Liquidität, Wertpapiere, Geldanlagen, Immobilien, Beteiligungen, Sachwerte, Forderungen, Sonstiges, Verbindlichkeiten), umschaltbar auf MoneyMoney-Gruppen; Position je Konto überschreibbar.
- Verlauf je Konto aus Umsätzen (rückwärts vom aktuellen Saldo, Startsalden unerheblich) oder aus Monatsständen; Stände eintragen oder aus Saldenexport (CSV) laden; Depots ohne Umsatzhistorie damit korrekt.
- Inaktive Konten (kein Bestand, kein Umsatz seit N Monaten) ausgeblendet, aber in Summen und Historie enthalten.
- Planung: Ereignisse (einmalig/monatlich/quartalsweise/jährlich; Umschichtung zwischen Konten, Einnahme, Ausgabe), Beteiligungskonten an das Nettovermögen eines anderen Bereichs koppeln, Übernahme der Immobilienkalkulationen.
- Immobilien: Kalkulationen je Objekt mit Szenarien (Nebenkosten, AfA, Indexmiete, Kosten, Darlehen mit monatlicher oder jährlicher Abrechnung, Sondertilgungen, Zinsbindung, Fälligkeit, Gesellschafter, Steuer, Ausschüttung, Cashflow, Vermögensaufbau, Renditen, IRR), Soll/Ist gegen MoneyMoney, AfA in die Steuer, Excel-Export, Dokumente als Verknüpfung zu Dateien auf dem Mac (auch iCloud Drive).
- Belege: Dateien außerhalb des Belegordners verknüpfen (bleiben liegen), iCloud-Status.
- Pakete enthalten Bereiche, Positionen und Immobilien; Ergänzen führt sie nach Kennung zusammen.
- Installation: `install.sh` entfernt das Quarantäne-Attribut (Gatekeeper blockierte `.command`-Dateien aus Downloads).

## 3.1.0
- Neuer Name Kontor (vorher mmtools); Datenordner `~/Library/Application Support/Kontor`, Daten und Schlüssel der Vorversion werden übernommen.
- Mehrere Bereiche (Kontengruppen) mit eigener Bilanz, Kapitalfluss, Planung; Bereichswechsel in der Oberfläche.
- Übersicht neu: Kennzahlen mit Verlauf, Vermögensstruktur, Einnahmen/Ausgaben je Monat, Jahresvergleich (kumuliert, Vorjahr gleicher Zeitraum), offene Punkte, Planvorschau, weitere Bereiche.
- Spaltenmodus Monate / Monate + Jahre / Jahre überall; Planwerte optional inflationsbereinigt.
- Planung: Inflation, getrennte Steigerung für Einnahmen und Ausgaben, Methode „MoneyMoney-Budget“, Zellen inline bearbeiten, Plan je Bereich zurücksetzen.
- Umsätze & Belege: Umsatzbrowser mit Filtern, Belege als Dateien in einem frei wählbaren Ordner, Belegexport als ZIP je Jahr/Bereich, Kategorie zuweisen (abschaltbar).
- Depots mit Positionen; Excel-Export für Bilanz, Kapitalfluss, Planung, Steuer, Umsätze, Depots, Belege, Konten.
- Einstellungspakete (Export/Import mit Kontozuordnung), Einrichtungsassistent, Updates aus GitHub, MoneyMoney-Aktualisierung auslösen, Diagnosedatei mit maskierten Namen.

## 3.0
- Dauerhafter Dienst mit Web-Oberfläche, Passwort/Touch ID, verschlüsselte Ablage, Einstellungen über die Oberfläche.

## 2.0
- Bilanz, Kapitalfluss, Planung; Regeln mit `UUID | Name`; IBAN-Erkennung; nur manuelle Konten beschreibbar.

## 1.0
- Darlehensspiegelung, Zinsen, Beteiligungswerte als Kommandozeilenwerkzeug.
