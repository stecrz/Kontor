"""The finance ministry's form of the VAT return as the Mac's reader hands it over (receipt_text.layout_of) -- made up from the places
its rows have on the real one (Vordruckmuster USt 1 A 2026/2027, read off both), for any year and with any lines."""
from typing import Any, Dict, List, Optional

# (what the row says, the number of its base and its tax) from line 13 on -- the form of 2026 and 2027
ROWS = [("Steuerpflichtige Umsätze zum Steuersatz von 19 %", "81", ""), ("zum Steuersatz von 7 %", "86", ""), ("zum Steuersatz von 0 %", "87", ""),
        ("zu anderen Steuersätzen", "35", "36"), ("Lieferungen land- und forstwirtschaftlicher Betriebe nach § 24 UStG", "77", ""),
        ("Umsätze, für die eine Steuer nach § 24 UStG zu entrichten ist", "76", "80"), ("an Abnehmer mit Umsatzsteuer-Identifikationsnummer", "41", ""),
        ("neuer Fahrzeuge an Abnehmer ohne Umsatzsteuer-Identifikationsnummer", "44", ""), ("neuer Fahrzeuge außerhalb eines Unternehmens", "49", ""),
        ("Weitere steuerfreie Umsätze mit Vorsteuerabzug", "43", ""), ("Steuerfreie Umsätze ohne Vorsteuerabzug z. B. Umsätze nach § 4 Nummer 8 bis 29", "48", ""),
        ("von bestimmten Gegenständen und Anlagegold", "91", ""), ("Erwerbe zum Steuersatz von 19 %", "89", ""), ("zum Steuersatz von 7 %", "93", ""),
        ("zum Steuersatz von 0 %", "90", ""), ("zu anderen Steuersätzen", "95", "98"), ("neuer Fahrzeuge von Lieferern", "94", "96"),
        ("Sonstige Leistungen nach § 3a Absatz 2 UStG", "46", "47"), ("Umsätze, die unter das GrEStG fallen (§ 13b Absatz 2 Nummer 3 UStG)", "73", "74"),
        ("Andere Leistungen (§ 13b Absatz 2 Nummer 1, 2, 4 bis 12 UStG)", "84", "85"), ("Lieferungen des ersten Abnehmers", "42", ""),
        ("Steuerpflichtige Umsätze des leistenden Unternehmers", "60", ""), ("Nicht steuerbare sonstige Leistungen", "21", ""),
        ("Übrige nicht steuerbare Umsätze", "45", ""), ("Umsatzsteuer (Summe der Zeilen 13 bis 18 und 25 bis 32)", "", ""),
        ("Vorsteuerbeträge aus Rechnungen von anderen Unternehmern", "", "66"), ("Vorsteuerbeträge aus dem innergemeinschaftlichen Erwerb", "", "61"),
        ("Entstandene Einfuhrumsatzsteuer", "", "62"), ("Vorsteuerbeträge aus Leistungen im Sinne des § 13b UStG", "", "67"),
        ("Vorsteuerbeträge, die nach allgemeinen Durchschnittssätzen berechnet sind", "", "63"), ("Vorsteuerabzug für neue Fahrzeuge", "", "59"),
        ("Berichtigung des Vorsteuerabzugs (§ 15a UStG)", "", "64"), ("Verbleibender Betrag (Zeile 37 abzüglich der Zeilen 38 bis 44)", "", ""),
        ("Steuer infolge des Wechsels der Besteuerungsform", "", "65"), ("In Rechnungen unrichtig ausgewiesene Steuerbeträge", "", "69"),
        ("Umsatzsteuer-Vorauszahlung/Überschuss (Summe der Zeilen 45 bis 47)", "", ""), ("Abzug der festgesetzten Sondervorauszahlung", "", "39"),
        ("Verbleibende Umsatzsteuer-Vorauszahlung Verbleibender Überschuss", "", "83"),
        ("Minderung der Bemessungsgrundlage (in den Zeilen 13 bis 18 enthalten)", "50", ""),
        ("Minderung der abziehbaren Vorsteuerbeträge (in der Zeile 38 enthalten)", "", "37"), ("Verrechnung des Erstattungsbetrags erwünscht", "", "29")]
LETTER = "Muster der Vordrucke Kennzahl 81 86 48 66 83 in Zeile 18 des Vordruckmusters USt 1 A einzutragen"


def sheet(year: int, rows: Optional[List[tuple]] = None, first: int = 13, per_page: int = 20, shift: float = 0.0, step: float = 26.0,
          code: str = "%dUSt1A56%d") -> Dict[str, Any]:
    """The document: a covering letter, then the form -- its head (lines 1 to first - 1) and the rows, per_page lines on a page."""
    pages: List[dict] = []

    def page(put: List[list]) -> None:
        pages.append({"n": len(pages) + 1, "w": 5950, "h": 8420, "how": "pdf", "items": put, "letters": []})

    def say(put: List[list], x: float, y: float, text: str, size: float = 8.0) -> None:
        for w in text.split():
            wide = len(w) * size * 0.5
            put.append([round(x * 10), round(y * 10), round(wide * 10), round(size * 10), w])
            x += wide + 2.2

    letter: List[list] = []
    say(letter, 70, 200, LETTER, 11)
    page(letter)
    full = [("Kopf des Formulars", "", "")] * (first - 1) + list(ROWS if rows is None else rows)
    for a in range(0, len(full), per_page):
        put: List[list] = []
        for i, (text, base, tax) in enumerate(full[a:a + per_page]):
            y, n = 60 + shift + i * step, str(a + i + 1)
            put.append([round((58 + shift - len(n) * 3) * 10), round((y + 6) * 10), len(n) * 30, 60, n])
            say(put, 66 + shift, y + 4, text)
            for kz, x in ((base, 293), (tax, 425)):
                if kz:
                    say(put, x + shift, y, kz)
        say(put, 90, 800, code % (year, a // per_page + 1), 10)
        page(put)
    return {"pages": pages, "count": len(pages), "cut": False}


def lines(rows: Optional[List[tuple]] = None, first: int = 13) -> Dict[str, int]:
    """Number -> its line, for the rows as given."""
    return {kz: first + i for i, r in enumerate(ROWS if rows is None else rows) for kz in r[1:] if kz}
