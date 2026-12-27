"""Made-up companies for the tests of the bookkeeping files: a year or two of double entries on accounts of SKR03 or SKR04 --
and from them the files an accountant hands out (trial balance, short-term income statement, statement of values), written the
many ways they come: CSV, Excel, the pages of a PDF; signs, marks S/H, debit and credit apart; long account numbers, customers
and suppliers, sums, two lines of headings. What every figure must be is known from the entries, never from Kontor's reading."""
import os
import datetime
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import table_text as X          # noqa: E402
import test_pdf_tables as T     # noqa: E402
import test_tables              # noqa: E402

# (key, number in SKR03, in SKR04, name, line of the BWA it belongs to, post of the balance sheet or income statement)
ACCOUNTS = [
    ("software", "0027", "0135", "EDV-Software", "", "intangible"),
    ("cars", "0320", "0520", "Pkw", "", "tangible"),
    ("fittings", "0430", "0640", "Ladeneinrichtung", "", "tangible"),
    ("office", "0420", "0650", "Büroeinrichtung", "", "tangible"),
    ("loan", "0650", "3170", "Verbindlichkeiten gegenüber Kreditinstituten Restlaufzeit größer 5 Jahre", "", "bank_debt"),
    ("capital", "0800", "2900", "Gezeichnetes Kapital", "", "capital"),
    ("carried", "0860", "2970", "Gewinnvortrag vor Verwendung", "", "carried"),
    ("tax_prov", "0957", "3020", "Steuerrückstellungen", "", "provisions"),
    ("other_prov", "0970", "3070", "Sonstige Rückstellungen", "", "provisions"),
    ("prepaid", "0980", "1900", "Aktive Rechnungsabgrenzung", "", "prepaid"),
    ("cash", "1000", "1600", "Kasse", "", "cash"),
    ("bank", "1200", "1800", "Bank", "", "cash"),
    ("bank2", "1210", "1810", "Bank 1", "", "cash"),
    ("transit", "1360", "1460", "Geldtransit", "", "cash"),
    ("receivables", "1400", "1200", "Forderungen aus Lieferungen und Leistungen", "", "receivables"),
    ("deposits", "1525", "1350", "Kautionen", "", "other_assets"),
    ("input_tax", "1576", "1406", "Abziehbare Vorsteuer 19 %", "", "vat"),
    ("payables", "1600", "3300", "Verbindlichkeiten aus Lieferungen und Leistungen", "", "payables"),
    ("wages_due", "1740", "3720", "Verbindlichkeiten aus Lohn und Gehalt", "", "other_debt"),
    ("vat", "1776", "3806", "Umsatzsteuer 19 %", "", "vat"),
    ("interest", "2110", "7310", "Zinsaufwendungen für kurzfristige Verbindlichkeiten", "interest_paid", "interest_paid"),
    ("income_tax", "2200", "7600", "Körperschaftsteuer", "income_tax", "income_tax"),
    ("interest_got", "2650", "7100", "Sonstige Zinsen und ähnliche Erträge", "interest_earned", "interest_earned"),
    ("purchases", "3400", "5400", "Wareneingang 19 % Vorsteuer", "material", "material"),
    ("stock_change", "3960", "5880", "Bestandsveränderungen Waren", "material", "material"),
    ("stock", "3980", "1140", "Bestand Waren", "", "stock"),
    ("salaries", "4120", "6020", "Gehälter", "staff", "staff"),
    ("social", "4130", "6110", "Gesetzliche soziale Aufwendungen", "staff", "staff"),
    ("rent", "4210", "6310", "Miete, unbewegliche Wirtschaftsgüter", "rooms", "other_costs"),
    ("power", "4240", "6325", "Gas, Strom, Wasser", "rooms", "other_costs"),
    ("insurance", "4360", "6400", "Versicherungen", "insurance", "other_costs"),
    ("car_tax", "4510", "7685", "Kfz-Steuern", "operating_taxes", "operating_taxes"),
    ("car_costs", "4530", "6530", "Laufende Kfz-Betriebskosten", "cars", "other_costs"),
    ("adverts", "4610", "6600", "Werbekosten", "travel", "other_costs"),
    ("freight", "4730", "6740", "Ausgangsfrachten", "delivery", "other_costs"),
    ("depreciation", "4830", "6220", "Abschreibungen auf Sachanlagen", "depreciation", "depreciation"),
    ("repairs", "4805", "6470", "Reparaturen Betriebs- und Geschäftsausstattung", "repairs", "other_costs"),
    ("phone", "4920", "6805", "Telefon", "other_costs", "other_costs"),
    ("supplies", "4930", "6815", "Bürobedarf", "other_costs", "other_costs"),
    ("advice", "4950", "6825", "Rechts- und Beratungskosten", "other_costs", "other_costs"),
    ("sales7", "8300", "4300", "Erlöse 7 % USt", "revenue", "revenue"),
    ("sales", "8400", "4400", "Erlöse 19 % USt", "revenue", "revenue"),
    ("other_income", "8590", "4947", "Verrechnete sonstige Sachbezüge", "other_operating", "other_operating"),
]
BY = {a[0]: a for a in ACCOUNTS}
RESULT = {a[0] for a in ACCOUNTS if a[4]}                # accounts of the income statement
COSTS = [("staff", "Personalkosten"), ("rooms", "Raumkosten"), ("operating_taxes", "Betriebliche Steuern"), ("insurance", "Versicherungen/Beiträge"),
         ("special", "Besondere Kosten"), ("cars", "Kfz-Kosten (ohne Steuer)"), ("travel", "Werbe-/Reisekosten"), ("delivery", "Kosten Warenabgabe"),
         ("depreciation", "Abschreibungen"), ("repairs", "Reparatur/Instandhaltung"), ("other_costs", "Sonstige Kosten")]
MONTH = ["Jan", "Feb", "Mrz", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
LONG = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]


class Company:
    """A company's ledger: opening balances and entries (month, debit account, credit account, cents), so that it always balances."""

    def __init__(self, seed: int, year: int = 2026, scale: int = 1, before: "Company" = None) -> None:
        self.rnd = rnd = random.Random("%s %s" % (seed, year))
        self.year, self.entries, self.scale = year, [], scale
        self.customers, self.suppliers = {}, {}
        if before:
            self.open = {k: v for k, v in before.balances(12).items() if k not in RESULT}
            self.open["carried"] = self.open.get("carried", 0) + sum(v for k, v in before.balances(12).items() if k in RESULT)
        else:
            self.open = {k: scale * rnd.randint(1, 9000000) for k in ("software", "cars", "fittings", "office", "cash", "bank", "bank2", "receivables", "deposits", "stock", "prepaid", "input_tax")
                         if rnd.random() < 0.85}
            self.open.update({k: -scale * rnd.randint(1, 4000000) for k in ("loan", "tax_prov", "other_prov", "payables", "wages_due", "vat") if rnd.random() < 0.85})
            self.open["capital"] = -2500000
            self.open["carried"] = -sum(self.open.values())
        for m in range(1, 13):
            self.month(m)

    def book(self, m: int, debit: str, credit: str, cents: int) -> None:
        if cents:
            self.entries.append((m, debit, credit, cents) if cents > 0 else (m, credit, debit, -cents))

    def month(self, m: int) -> None:
        rnd, some = self.rnd, lambda a, b: self.scale * self.rnd.randint(a, b)
        for k, rate in (("sales", 19), ("sales7", 7)):
            net = some(500000, 12000000)
            self.book(m, "receivables", k, net); self.book(m, "receivables", "vat", net * rate // 100)
        buy = some(200000, 7000000)
        self.book(m, "purchases", "payables", buy); self.book(m, "input_tax", "payables", buy * 19 // 100)
        self.book(m, "bank", "receivables", some(400000, 11000000)); self.book(m, "payables", rnd.choice(["bank", "bank2"]), some(200000, 7000000))
        self.book(m, "stock", "stock_change", some(-900000, 900000))
        pay = some(100000, 2500000)
        self.book(m, "salaries", "wages_due", pay); self.book(m, "social", "wages_due", pay // 5); self.book(m, "wages_due", "bank", some(90000, 2500000))
        for k in ("rent", "power", "insurance", "car_tax", "car_costs", "adverts", "freight", "repairs", "phone", "supplies", "advice"):
            if rnd.random() < 0.8:
                self.book(m, k, rnd.choice(["bank", "cash", "payables"]), some(-2000, 400000))
        for k in ("software", "cars", "fittings", "office"):
            if rnd.random() < 0.9:
                self.book(m, "depreciation", k, some(1, 90000))
        self.book(m, "loan", "bank", some(0, 300000)); self.book(m, "interest", "bank", some(1, 60000)); self.book(m, "bank", "interest_got", some(0, 5000))
        self.book(m, "receivables", "other_income", some(0, 90000)); self.book(m, "vat", "bank", some(0, 900000))
        self.book(m, "transit", "cash", some(-5000, 5000)); self.book(m, "rent", "prepaid", some(-9000, 9000)); self.book(m, "advice", "other_prov", some(-9000, 40000))
        if m % 3 == 0:
            self.book(m, "income_tax", "tax_prov", some(-9000, 400000))

    def moves(self, lo: int, hi: int) -> dict:
        """{account: [debit, credit]} of the months lo to hi."""
        out = {}
        for m, d, c, v in self.entries:
            if lo <= m <= hi:
                out.setdefault(d, [0, 0])[0] += v
                out.setdefault(c, [0, 0])[1] += v
        return out

    def balances(self, m: int) -> dict:
        out = dict(self.open)
        for k, (d, c) in self.moves(1, m).items():
            out[k] = out.get(k, 0) + d - c
        return out

    def bwa(self, lo: int, hi: int) -> dict:
        """The lines of the short-term income statement for the months lo to hi, by their key -- added up from the entries."""
        mv = {k: d - c for k, (d, c) in self.moves(lo, hi).items()}
        line = lambda key: sum(v for k, v in mv.items() if BY[k][4] == key)
        out = {"revenue": -line("revenue"), "material": line("material"), "other_operating": -line("other_operating"), "interest_paid": line("interest_paid"),
               "interest_earned": -line("interest_earned"), "income_tax": line("income_tax"), **{k: line(k) for k, _ in COSTS}}
        out["output"] = out["revenue"]
        out["gross"] = out["output"] - out["material"]
        out["operating_gross"] = out["gross"] + out["other_operating"]
        out["costs"] = sum(out[k] for k, _ in COSTS)
        out["operating"] = out["operating_gross"] - out["costs"]
        out["neutral_costs"], out["neutral_income"] = out["interest_paid"], out["interest_earned"]
        out["before_tax"] = out["operating"] - out["neutral_costs"] + out["neutral_income"]
        out["result"] = out["before_tax"] - out["income_tax"]
        return out


# -- tables: rows of cells, each ("t", text) or ("c", cents) or None ----------------------------------------------------------
def number(no: str, digits: int) -> str:
    return no + "0" * (digits - 4)


def trial_balance(co: Company, month: int, rnd: random.Random, chart: str = "SKR03", digits: int = 4, personal: bool = False, bal: str = "", opening: str = "", sums: bool = True,
                  title: bool = True, monthly: bool = True, turnover: bool = True, two_rows: bool = False):
    """(rows, truth): the trial balance as a table; truth: {account number: balance in cents}. bal/opening: how a balance is
    written -- signed (credit negative), marked (a column S/H behind), inline (1,00 S), pair (Soll | Haben)."""
    col = 1 if chart == "SKR03" else 2
    now, year, bals = co.moves(month, month), co.moves(1, month), co.balances(month)
    lines = []
    for a in ACCOUNTS:
        k = a[0]
        if k in bals or k in year:
            lines.append((number(a[col], digits), a[3], co.open.get(k, 0), now.get(k, [0, 0]), year.get(k, [0, 0]), bals.get(k, 0)))
    if personal:                                         # customers and suppliers: together what the collective account says, spread by chance
        for k, first, word in (("receivables", 10000, "Kunde"), ("payables", 70000, "Lieferant")):
            rest, n = [co.open.get(k, 0), list(year.get(k, [0, 0]))], rnd.randint(2, 6)
            for i in range(n):
                last = i == n - 1
                part = lambda v: v if last else rnd.randint(0, abs(v)) * (1 if v >= 0 else -1)
                o, d, c = part(rest[0]), part(rest[1][0]), part(rest[1][1])
                rest = [rest[0] - o, [rest[1][0] - d, rest[1][1] - c]]
                lines.append((str((first + i * 7) * 10 ** (digits - 4)), "%s %s" % (word, T.PLACES[i]), o, [0, 0], [d, c], o + d - c))
    lines.sort(key=lambda e: (len(e[0]), e[0]))
    y, mon = co.year, MONTH[month - 1]
    head = [("Konto", "")]

    def balance_cols(style: str, name: str) -> list:
        return {"signed": [(name, "")], "inline": [(name, "")], "marked": [(name, ""), ("S/H", "")], "pair": [(name, "Soll"), (name, "Haben")]}[style] if style else []

    def balance_cells(style: str, v: int) -> list:
        if not style:
            return []
        side = "S" if v > 0 else "H" if v < 0 else ""
        return {"signed": [("c", v)], "inline": [("i", v)], "marked": [("c", abs(v)), ("t", side) if side else None],
                "pair": [("c", v) if v > 0 else None, ("c", -v) if v < 0 else None]}[style]
    head += [("Beschriftung", "")] + balance_cols(opening, "EB-Wert")
    head += [("%s/%d" % (mon, y), "Soll"), ("%s/%d" % (mon, y), "Haben")] if monthly and turnover else []
    span = "Jan/%d - %s/%d" % (y, mon, y)
    head += [(span, "Soll"), (span, "Haben")] if turnover else []
    head += balance_cols(bal, "Saldo")
    rows = []
    if title:
        rows += [[("t", "Beispiel Handels GmbH")], [("t", "Summen- und Saldenliste")], [("t", "%s %d" % (LONG[month - 1], y))], []]
    if two_rows:
        rows.append([("t", a) if i == 0 or a != head[i - 1][0] else None for i, (a, _) in enumerate(head)])
        rows.append([("t", b) if b else None for _, b in head])
    else:
        rows.append([("t", (a + " " + b).strip()) for a, b in head])

    def cells(no, name, o, mv, yr, b, always=False):
        out = [("a", no) if no else None, ("t", name)] + balance_cells(opening, o)
        money = lambda v: ("c", v) if v or always or rnd_zero else None
        out += [money(mv[0]), money(mv[1])] if monthly and turnover else []
        out += [money(yr[0]), money(yr[1])] if turnover else []
        return out + balance_cells(bal, b)
    rnd_zero = rnd.random() < 0.5
    truth, group = {}, []

    def total(name, some):
        add = lambda f: [sum(f(e)[0] for e in some), sum(f(e)[1] for e in some)]
        rows.append(cells("", name, sum(e[2] for e in some), add(lambda e: e[3]), add(lambda e: e[4]), sum(e[5] for e in some), True))
    general = [e for e in lines if len(e[0]) == digits]
    for i, e in enumerate(lines):
        rows.append(cells(*e))
        truth[e[0]] = e[5]
        group.append(e)
        if sums and (i + 1 == len(lines) or lines[i + 1][0][0] != e[0][0] or len(lines[i + 1][0]) != len(e[0])):
            total("Summe Klasse %s" % e[0][0], group); group = []
        if sums and e is general[-1]:
            total("Summe Sachkonten", general)
    return rows, truth


def other_shape(co: Company, month: int, rnd: random.Random, chart: str = "SKR03"):
    """(rows, truth, clear, right): a trial balance as other programs and people's own tables write it: several balances (the month before,
    the year before, the month alone), only what was booked, credits written negative, sums that carry a number. clear: the headings say
    which column is the balance -- every balance has to be read; else nothing may count, and right is the user's answer (the places of the
    columns; None: the file does not hold the balance)."""
    col, y, mon = 1 if chart == "SKR03" else 2, co.year, MONTH[month - 1]
    now, year, bals = co.moves(month, month), co.moves(1, month), co.balances(month)
    lines = []
    for a in ACCOUNTS:
        k = a[0]
        if k in bals or k in year:
            o, (d, c), (md, mc), b = co.open.get(k, 0), year.get(k, [0, 0]), now.get(k, [0, 0]), bals.get(k, 0)
            lines.append((a[col], a[3], {"open": o, "yd": d, "yc": c, "md": md, "mc": mc, "bal": b, "before": b - md + mc, "months": b - md + mc - o, "net": md - mc, "old": o - 700 if k not in RESULT else -3 * d + 2 * c}))
    lines.sort()
    split = lambda f, sign=1: [lambda v: max(v[f], 0) or None, lambda v: sign * max(-v[f], 0) or None]
    pick = lambda *k: [lambda v, x=x: v[x] or None for x in k]
    minus = rnd.random() < 0.3
    booked = rnd.choice([("Soll", "Haben"), ("Jan-%s Soll" % mon, "Jan-%s Haben" % mon), ("Jahr Soll", "Jahr Haben"), ("kum. Soll", "kum. Haben")])
    before = rnd.choice(["Saldo Vormonat", "Saldo alt", "Vormonat"])
    shapes = {                                           # name: (headings, values, clear, the user's answer)
        "no opening": (list(booked) + ["Saldo"], pick("yd", "yc", "bal"), True, None),
        "opening by another name": ([rnd.choice(["Anfang", "Stand 1.1.", "Beginn", "Übernahme"])] + list(booked) + ["Saldo"], pick("open", "yd", "yc", "bal"), True, None),
        "balance in two columns": (list(booked) + ["Saldo Soll", "Saldo Haben"], pick("yd", "yc") + split("bal", -1 if minus else 1), True, None),
        "year before": (rnd.choice([["Saldo %d" % (y - 1), "Saldo %d" % y], ["Saldo VJ", "Saldo"], ["Saldo Vorjahr", "Saldo %s %d" % (mon, y)], ["Saldo 31.12.%d" % (y - 1), "Saldo"]]), pick("old", "bal"), True, None),
        "year before behind": (["Saldo %d" % y, "Saldo %d" % (y - 1)], pick("bal", "old"), True, None),
        "month before": ([before, "Soll", "Haben", rnd.choice(["Saldo", "Saldo neu", "Endsaldo"])], pick("before", "md", "mc", "bal"), True, None),
        "carried and before": (["Saldovortrag", "Saldo Vormonate", "Soll Berichtszeitraum", "Haben Berichtszeitraum", rnd.choice(["Kumulierter Saldo", "Saldo"])], pick("open", "months", "md", "mc", "bal"), True, None),
        "month beside year": (["Monat Soll", "Monat Haben", "Monat Saldo", "Jahr Soll", "Jahr Haben", "Saldo"], pick("md", "mc", "net", "yd", "yc", "bal"), True, None),
        "month beside whole": (["Soll", "Haben", "Saldo", "Saldo kumuliert"], pick("md", "mc", "net", "bal"), True, None),
        "two balances": (["Saldo A", "Saldo B"], pick("old", "bal"), False, "1"),
        "only booked": (rnd.choice([["Umsatz Soll", "Umsatz Haben"], ["Jahresverkehrszahlen Soll", "Jahresverkehrszahlen Haben"], ["Soll", "Haben"]]), pick("yd", "yc"), False, None),
        "opening and month": (["EB-Wert", "Soll %s/%d" % (mon, y), "Haben %s/%d" % (mon, y)], pick("open", "md", "mc"), False, "0+1-2" if month == 1 else None),
        "opening and booked": (["EB-Wert"] + ["Soll", "Haben"], pick("open", "yd", "yc"), False, "0+1-2"),
        "months booked": (["%s %d" % (m, y) for m in MONTH[max(0, month - 3):month]] + ["Summe"], [lambda v: v["net"] or None] * (min(3, month)) + pick("bal"), False, None),
        "amounts": (["Betrag 1", "Betrag 2"], pick("bal", "old"), False, "0"),
    }
    name = rnd.choice(sorted(shapes))
    head, values, clear, right = shapes[name]
    rows = [[("t", "Beispiel Handels GmbH")], [("t", "Summen- und Saldenliste %s %d" % (LONG[month - 1], y))], [("t", h) for h in ["Konto", "Bezeichnung"] + head]]
    money = lambda f, v: None if f(v) is None else ("c", f(v))
    groups = rnd.choice([0, 0, 1, 3]) if name in ("year before", "month before", "no opening", "balance in two columns") else 0
    put = lambda no, label, v: rows.append([("a", no), ("t", label)] + [money(f, v) for f in values])
    for i, (no, label, v) in enumerate(lines):
        put(no, label, v)
        if groups and (i + 1 == len(lines) or lines[i + 1][0][:groups] != no[:groups]):
            some = [w for n, _, w in lines if n[:groups] == no[:groups]]
            put(no[:groups], "Gruppe %s" % rnd.choice(["Bestand", "Erträge", "Konten", "Guthaben"]), {k: sum(w[k] for w in some) for k in v})
    return rows, {no: v["bal"] for no, _, v in lines}, clear, right, name


# the headings other programs give a column, by what stands in it (any_columns); "%s" once for debit, once for credit
_BALANCES = {
    "EB": ["EB-Wert", "Eröffnungssaldo", "Saldovortrag", "Anfangsbestand", "Saldo 01.01.2026", "Saldo 1.1.2026"],
    "VM": ["Saldo Vormonat", "Saldo alt", "Saldo 30.09.2026", "Saldo Sep 2026"],
    "MN": ["Saldo Monat", "Monatssaldo", "Saldo Okt", "Bewegung", "Umsatzsaldo", "Saldo Periode", "Saldo des Monats"],
    "B": ["Saldo", "Endsaldo", "Saldo kumuliert", "Saldo 31.10.2026", "Saldo Okt 2026", "Saldo 2026", "Endbestand", "Saldo neu", "Jahressaldo", "Saldo kum."],
    "VJ": ["Saldo 2025", "Vorjahr", "Saldo Vorjahr", "Saldo 31.12.2025", "Saldo Okt 2025"], "PL": ["Plan", "Budget 2026"]}
_BOOKED = {
    "MM": ["Monat %s", "%s Okt/2026", "Umsatz Monat %s", "%s Okt", "Per. 10 %s", "MVZ %s"],
    "YY": ["Jahr %s", "%s Jan-Okt/2026", "JVZ %s", "Umsatz Jahr %s", "%s kum.", "Jahresverkehrszahlen %s", "Per. 1 - 10 %s", "%s 01-10/2026"],
    "II": ["%s inkl. EB", "kumuliert inkl. Vortrag %s"], "SH": ["%s"]}
_ORDERS = ("B|EB B|YY B|MM B|SH B|EB YY B|EB SH B|EB MM B|VM MM B|VM SH B|EB MM YY B|MM YY B|EB VM MM B|MM MN YY B|MM MN B|EB YY|EB MM|EB SH|VM SH|EB MM YY|MM YY|YY|MM|II|EB II|EB II B|II B|B VJ|VJ B|EB YY B VJ|YY B VJ|MN B|VM B"
           "|B PL|YY MN B|EB MM MN YY B|VJ EB YY B|MM YY MN B|VM MM MN B|MN|EB YY MN|EB SH MN|SH MN").split("|")


def any_columns(rnd: random.Random):
    """(rows, truth, what): the trial balance of October in any of the orders programs print its columns in, under any of the headings they
    give them, with or without a title -- also those that do not hold the balance at all, or do not say which it is. Nothing may count but
    the balance itself."""
    acc = [("0320", "Pkw", 9000, 0, 900), ("0420", "Büroeinrichtung", 1000, 0, 100), ("0650", "Darlehen Bank", -8000, 500, 0), ("0800", "Gezeichnetes Kapital", -2500, 0, 0), ("0860", "Gewinnvortrag", -3500, 0, 0),
           ("0970", "Sonstige Rückstellungen", -1200, 200, 0), ("1200", "Bank", 5000, 9000, 8000), ("1210", "Bank 1", 200, 900, 300), ("1400", "Forderungen aus Lieferungen und Leistungen", 3000, 6000, 6500),
           ("1600", "Verbindlichkeiten aus Lieferungen und Leistungen", -2800, 3000, 1500), ("1740", "Verbindlichkeiten aus Lohn und Gehalt", -200, 700, 900), ("4120", "Gehälter", 0, 2500, 0),
           ("4210", "Miete", 0, 500, 0), ("4920", "Telefon", 0, 120, 0), ("8300", "Erlöse 7 % USt", 0, 0, 520), ("8400", "Erlöse 19 % USt", 0, 0, 4700)]
    acc = [(no, name, o * k, d * k, c * k) for k in [rnd.choice([1, 7, 100])] for no, name, o, d, c in acc]
    gone = rnd.choice([0, 0, 0.2])
    acc = [a for a in acc if rnd.random() >= gone]
    d, c = {}, {}
    for no, _, _, yd, yc in acc:                         # what October has of the year
        d[no], c[no] = yd * rnd.randint(0, 3) // 7, yc * rnd.randint(0, 4) // 9
    bal = lambda a: a[2] + a[3] - a[4]
    value = {"EB": lambda a: a[2], "VM": lambda a: bal(a) - d[a[0]] + c[a[0]], "MN": lambda a: d[a[0]] - c[a[0]], "B": bal, "VJ": lambda a: a[2] * 2 + 7 if a[2] else a[3] * 2 - a[4] * 3, "PL": lambda a: bal(a) + 3}
    sides = {"MM": lambda a: (d[a[0]], c[a[0]]), "YY": lambda a: (a[3], a[4]), "II": lambda a: (a[3] + max(a[2], 0), a[4] + max(-a[2], 0))}
    order, heads, cells = rnd.choice(_ORDERS), [], []
    title = rnd.choice(["Oktober 2026", "Januar - Oktober 2026", "01.01.2026 - 31.10.2026", "Geschäftsjahr 2026", "Stichtag 31.10.2026", "Geschäftsjahr 2026 Periode 10", "Zeitraum: 01.10.2026 - 31.10.2026", ""])
    names = {k: rnd.choice(v) for k, v in _BALANCES.items()}
    # (Soll and Haben alone: what the title says was booked then -- the month where it is about one, or a column beside says "Monat")
    month = "VM" in order or "01.10." in title or (rnd.random() < 0.5 and (not title.startswith(("Januar", "01.01.")) or "MN" in order and "monat" in names["MN"].lower()))
    sides["SH"] = sides["MM"] if month else sides["YY"]
    money = lambda v: ("c", v) if v else None
    for k in order.split():
        if k in _BOOKED:
            head = rnd.choice(_BOOKED[k])
            heads += [head % "Soll", head % "Haben"]
            cells += [lambda a, k=k: money(sides[k](a)[0]), lambda a, k=k: money(sides[k](a)[1])]
            continue
        head, f, how = names[k], value[k], rnd.choice(["signed", "two", "mark", "bare", "in it"]) if k != "PL" else "signed"
        if how == "two":
            heads += [head + " Soll", head + " Haben"]
            cells += [lambda a, f=f: money(max(f(a), 0)), lambda a, f=f: money(max(-f(a), 0))]
        elif how == "mark":
            heads += [head, "S/H"]
            cells += [lambda a, f=f: money(abs(f(a))), lambda a, f=f: ("t", "S" if f(a) > 0 else "H") if f(a) else None]
        else:
            heads.append(head)
            cells.append(lambda a, f=f, how=how: money(f(a)) if how == "signed" else money(abs(f(a))) if how == "bare" else ("i", f(a)) if f(a) else None)
    rows = [[("t", "Beispiel Handels GmbH")], [("t", ("Summen- und Saldenliste " + title).strip())], [("t", h) for h in ["Konto", "Bezeichnung"] + heads]]
    rows += [[("a", a[0]), ("t", a[1])] + [f(a) for f in cells] for a in acc]
    return rows, {a[0]: bal(a) for a in acc}, "%s: %s" % (title, "|".join(heads))


def income_statement(co: Company, month: int, before: Company = None, percent: bool = True, own: bool = False, negative: bool = False):
    """(rows, truth): the short-term income statement; truth: {(from, to): {line: cents}}. own: a cost line of the company's own;
    negative: costs printed as what they take away."""
    y, mon = co.year, MONTH[month - 1]
    cols = [("%s/%d" % (mon, y), co.bwa(month, month), ("%d-%02d" % (y, month),) * 2), ("Jan/%d - %s/%d" % (y, mon, y), co.bwa(1, month), ("%d-01" % y, "%d-%02d" % (y, month)))]
    if before:
        cols += [("%s/%d" % (mon, y - 1), before.bwa(month, month), ("%d-%02d" % (y - 1, month),) * 2),
                 ("Jan/%d - %s/%d" % (y - 1, mon, y - 1), before.bwa(1, month), ("%d-01" % (y - 1), "%d-%02d" % (y - 1, month)))]
    rows = [[("t", "Beispiel Handels GmbH")], [("t", "Kurzfristige Erfolgsrechnung")], [("t", "%s %d" % (LONG[month - 1], y))], []]
    head = [("t", "Bezeichnung")]
    for name, _, _ in cols:
        head += [("t", name)] + ([("t", "%-Ges.-Leistg.")] if percent else [])
    rows.append(head)
    split = {}

    def line(key, label, values=None):
        sign = -1 if negative and key in ("material", "costs", "interest_paid", "neutral_costs", "income_tax", "own") + tuple(k for k, _ in COSTS) else 1
        out = [("t", label)]
        for i, (_, v, _) in enumerate(cols):
            x = values[i] if values else v[key]
            out += [("c", sign * x)] + ([("c", 10000 * x // v["output"] if v["output"] else 0)] if percent else [])
        rows.append(out)
    line("revenue", "Umsatzerlöse"); line("output", "Gesamtleistung"); line("material", "Mat./Wareneinkauf"); line("gross", "Rohertrag")
    line("other_operating", "So. betr. Erlöse"); line("operating_gross", "Betriebl. Rohertrag")
    rows.append([("t", "Kostenarten:")])
    for key, label in COSTS:
        if own and key == "other_costs":                 # a line of the company's own takes a part of the other costs
            split = [v[key] // 3 for _, v, _ in cols]
            line("own", "Lizenzen und Plattformen", split)
            line(key, label, [v[key] - p for (_, v, _), p in zip(cols, split)])
        else:
            line(key, label)
    line("costs", "Gesamtkosten"); line("operating", "Betriebsergebnis"); line("interest_paid", "Zinsaufwand"); line("neutral_costs", "Neutraler Aufwand")
    line("interest_earned", "Zinserträge"); line("neutral_income", "Neutraler Ertrag"); line("before_tax", "Ergebnis vor Steuern")
    line("income_tax", "Steuern Eink. u. Ertr."); line("result", "Vorläufiges Ergebnis")
    truth = {p: dict(v) for _, v, p in cols}
    if own:
        for (_, v, p), part in zip(cols, split):
            truth[p]["other_costs"] = v["other_costs"] - part
    return rows, truth


_STATEMENT = [("revenue", "Umsatzerlöse"), ("output", "Gesamtleistung"), ("material", "Mat./Wareneinkauf"), ("gross", "Rohertrag"), ("other_operating", "So. betr. Erlöse"), ("operating_gross", "Betriebl. Rohertrag"),
              ("costs", "Gesamtkosten"), ("operating", "Betriebsergebnis")]


def any_statement(rnd: random.Random):
    """(rows, truth, what): the income statement of October under any of the headings programs give the month and the year so far, in any order;
    truth: {(from, to): {line: cents}} -- no other period, and no figure of one under another, may come out."""
    co = Company(rnd.randrange(10 ** 6), 2026)
    month, year = ("2026-10",) * 2, ("2026-01", "2026-10")
    heads = {month: ["Okt/2026", "Oktober 2026", "10/2026", "Monat", "lfd. Monat", "Okt", "Monat Okt/2026", "01.10.2026 - 31.10.2026", "Berichtsmonat"],
             year: ["Jan/2026 - Okt/2026", "Kumuliert", "kum.", "01-10/2026", "01.-10.2026", "Jan-Okt", "Jan-Okt/2026", "lfd. Jahr", "Jahr", "Kumuliert Okt/2026", "Januar bis Oktober", "01.01.2026 - 31.10.2026", "Aufgelaufen"],
             ("2025-10",) * 2: ["Okt/2025", "10/2025"], ("2025-01", "2025-10"): ["Jan/2025 - Okt/2025", "01-10/2025"]}
    title = rnd.choice(["Oktober 2026", "Oktober 2026", "31.10.2026", "Januar - Oktober 2026", "Geschäftsjahr 2026 Periode 10", ""])
    if rnd.random() < 0.4:                               # headings in two lines, the upper one above several columns: Ist and Plan above Monat and Kumuliert, or the other way round
        of, plain = (lambda y, k: (y + "-10" if k == "m" else y + "-01", y + "-10")), {"m": ["Monat", "Oktober", "Okt", "lfd. Monat"], "y": ["Kumuliert", "kum.", "Jan-Okt", "lfd. Jahr", "Januar bis Oktober"]}
        years = {"Ist": "2026", "Vorjahr": "2025", rnd.choice(["Plan", "Budget", "Soll", "Planwerte 2026"]): ""} if rnd.random() < 0.7 else {"2026": "2026", "2025": "2025"}
        some, both = rnd.sample(sorted(years), rnd.randint(1, len(years))), rnd.sample("my", rnd.randint(1, 2))
        some = some if any(years[x] for x in some) else some + ["Ist"]
        pairs = [(x, k) for x in some for k in both] if rnd.random() < 0.5 else [(x, k) for k in both for x in some]
        upper = 0 if pairs == [(x, k) for x in some for k in both] else 1
        word = {**{k: rnd.choice(plain[k]) for k in both}, **{x: x for x in some}}
        cols, before = [], Company(co.year * 7 + 1, 2025)
        for i, pair in enumerate(pairs):
            y = years[pair[0]]
            v = {"2026": co, "2025": before, "": Company(co.year * 7 + 2, 2026)}[y].bwa(1 if pair[1] == "y" else 10, 10)
            cols.append((word[pair[upper]] if not i or pairs[i - 1][upper] != pair[upper] else None, word[pair[1 - upper]], v, of(y, pair[1]) if y else None))
        title = title or "Oktober 2026"
        rows = [[("t", "Beispiel Handels GmbH")], [("t", ("Betriebswirtschaftliche Auswertung " + title).strip())], [], [("t", "Bezeichnung")] + [("t", a) if a else None for a, _, _, _ in cols], [None] + [("t", b) for _, b, _, _ in cols]]
        rows += [[("t", label)] + [("c", v[key]) for _, _, v, _ in cols] for key, label in _STATEMENT]
        return rows, {p: v for _, _, v, p in cols if p}, "%s: %s" % (title, "|".join("%s/%s" % (a or "", b) for a, b, _, _ in cols))
    some = rnd.sample(sorted(heads), rnd.choice([1, 2, 2, 2, 3, 4]))
    before = Company(co.year * 7 + 1, 2025)
    cols = [(rnd.choice(heads[p]), (co if p[1][:4] == "2026" else before).bwa(int(p[0][5:]), int(p[1][5:])), p) for p in some]
    if rnd.random() < 0.3:
        cols.insert(rnd.randint(0, len(cols)), (rnd.choice(["Plan Okt/2026", "Budget", "Abw. %", "Differenz", "Notiz"]), {k: v + 100 for k, v in cols[0][1].items()}, None))
    rows = [[("t", "Beispiel Handels GmbH")], [("t", ("Betriebswirtschaftliche Auswertung " + title).strip())], [], [("t", "Bezeichnung")] + [("t", h) for h, _, _ in cols]]
    for key, label in _STATEMENT:
        rows.append([("t", label)] + [("c", v[key]) for _, v, _ in cols])
    return rows, {p: v for _, v, p in cols if p}, "%s: %s" % (title, "|".join(h for h, _, _ in cols))


def any_proof(rnd: random.Random):
    """(rows, truth, what): a statement of values -- accounts under the lines of the balance sheet, a day or two, with or without a column of the
    lines' sums, with signs or marks; truth: {account: {day: cents}}. A figure of last year said for the line alone is no account's."""
    items = [("I. Sachanlagen", ["0320 Pkw", "0420 Büroeinrichtung", "0430 Ladeneinrichtung"]), ("II. Forderungen", ["1400 Forderungen", "1500 Sonstige Vermögensgegenstände"]),
             ("III. Kassenbestand", ["1000 Kasse", "1200 Bank", "1210 Bank 1"]), ("Verbindlichkeiten", ["1600 Verbindlichkeiten aus L+L", "1740 Lohn und Gehalt"])]
    sums, last, side = rnd.random() < 0.5, rnd.choice(["", "account", "item"]), rnd.choice(["", "mark", "in it"])
    if last == "item" and not sums:
        last = "account"
    if rnd.random() < 0.3:                               # as DATEV prints it: the accounts under EUR alone, the sums under the year, last year's for each line only
        year, rows, truth = rnd.choice(["2025", "2026"]), [], {}
        rows = [[("t", "Beispiel Handels GmbH")], [("t", "Kontennachweis zur Bilanz zum 31.12.%s" % year)]] + rnd.choice([[[("t", h) for h in ("Konto", "Bezeichnung", "EUR", "Geschäftsjahr EUR", "Vorjahr EUR")]],
                [[("t", "Konto"), ("t", "Bezeichnung"), ("t", "Geschäftsjahr"), None, ("t", "Vorjahr")], [None, None, ("t", "EUR"), ("t", "EUR"), ("t", "EUR")]]])
        for item, accounts in items:
            rows.append([None, ("t", item)])
            now = [rnd.randint(1, 10 ** 7) for _ in accounts]
            for i, a in enumerate(accounts):
                end = i + 1 == len(accounts)
                rows.append([("a", a.split(" ", 1)[0]), ("t", a.split(" ", 1)[1]), ("c", now[i]), ("c", sum(now)) if end else None, ("c", rnd.randint(1, 10 ** 7)) if end else None])
                truth[a.split(" ", 1)[0]] = {year + "-12": now[i]}
        return rows, truth, "as DATEV prints it " + year
    head = ["Konto", "Bezeichnung", "31.10.2026"] + (["S/H"] if side == "mark" else []) + ([rnd.choice(["31.10.2026", "31.10.2026 Summe"])] if sums else []) + (["31.12.2025"] if last else [])
    rows, truth = [[("t", "Beispiel Handels GmbH")], [("t", "Wertenachweis zur Bilanz zum 31.10.2026")], [("t", h) for h in head]], {}
    for item, accounts in items:
        rows.append([None, ("t", item)])
        sign = -1 if item.startswith("Verb") else 1
        now, old = [[rnd.randint(1, 10 ** 7) for _ in accounts] for _ in range(2)]
        for i, a in enumerate(accounts):
            no, name = a.split(" ", 1)
            v, end = sign * now[i], i + 1 == len(accounts)
            row = [("a", no), ("t", name), ("i", v) if side == "in it" else ("c", abs(v) if side == "mark" else v)] + ([("t", "S" if v > 0 else "H")] if side == "mark" else [])
            if sums:
                row.append((("i" if side == "in it" else "c"), sign * sum(now)) if end else None)
            if last:
                row.append((("i" if side == "in it" else "c"), sign * (old[i] if last == "account" else sum(old))) if last == "account" or end else None)
            rows.append(row)
            truth[no] = {"2026-10": v, **({"2025-12": sign * old[i]} if last == "account" else {})}
    return rows, truth, "%s, sums %s, last %s" % (side or "signed", sums, last)


def sided_proof(rnd: random.Random):
    """(pages, truth, what): a statement of values with a column for debit and one for credit (Soll | Haben, Aktiva | Passiva) for each day, on one
    page or several of which only the first may have headings; truth: {account: {day: signed cents}}, None: nothing of it may be read --
    what was booked in debit and credit, not a balance."""
    booked, last, kept = rnd.random() < 0.25, rnd.random() < 0.5, rnd.random() < 0.5
    a, b = rnd.choice([("Soll", "Haben"), ("Aktiva", "Passiva"), ("S", "H"), ("Saldo Soll", "Saldo Haben"), ("Soll EUR", "Haben EUR")])
    turned = rnd.random() < 0.2
    names = [b, a] if turned else [a, b]
    days = ["31.12.2026"] + (["31.12.2025"] if last else [])
    way = rnd.choice(["above", "inside", "behind"] + ([] if last else ["title"]))
    top = [[("t", "Beispiel Handels GmbH")], [("t", "Wertenachweis zum 31.12.2026")]]
    if way == "above":
        heads = [[None, None] + [x for d in days for x in (("t", d), None)], [("t", "Konto"), ("t", "Bezeichnung")] + [("t", n) for _ in days for n in names]]
    elif way == "title":
        heads = [[("t", "Konto"), ("t", "Bezeichnung")] + [("t", n) for n in names]]
    else:
        heads = [[("t", "Konto"), ("t", "Bezeichnung")] + [("t", "%s %s" % ((d, n) if way == "inside" else (n, d))) for d in days for n in names]]
    if booked:                                           # (one account at least booked on both sides)
        heads = [[(c[0], c[1].replace("Saldo ", "")) if c else None for c in row] for row in heads]
    pages, truth = [], {}
    count = rnd.randint(1, 3)
    for i in range(count):
        rows = (top if i == 0 else []) + (heads if i == 0 or kept else [])
        for k in range(rnd.randint(4, 9)):
            no = "%04d" % (1000 + 200 * i + 10 * k)
            row = [("a", no), ("t", "Konto %s" % rnd.choice(["Bank", "Darlehen", "Kapital", "Kasse"]))]
            for d in days:
                v = rnd.choice([1, -1]) * rnd.randint(1, 10 ** 8)
                two = [("c", v) if v > 0 else None, ("c", -v) if v < 0 else None]
                if booked and (k == 0 and i == count - 1 or rnd.random() < 0.3):
                    two = [("c", abs(v)), ("c", rnd.randint(1, 10 ** 8))]
                row += two[::-1] if turned else two
                truth.setdefault(no, {})[d[6:] + "-" + d[3:5]] = v
            rows.append(row)
        pages.append(rows)
    return pages, None if booked else truth, "%s | %s %s, %d pages%s%s" % (names[0], names[1], way, count, "" if kept else ", headings once", ", booked" if booked else "")


def open_list(rnd: random.Random, who=None, books=None):
    """(rows, truth, what): a list of open items as programs write it -- the account on each line or above its items, the amount in debit and credit, with
    its mark, with a sign or plain, a balance that runs along, days overdue beside, sums under each account and at the end; truth: [(whose, account, number,
    date, due, cents -- debit positive)]. books: {account: its balance} -- the items of each add up to it."""
    who = who or rnd.choice(["customers", "suppliers", "both"])
    day = lambda n: (datetime.date(2026, 10, 31) + datetime.timedelta(days=n))
    said = lambda d: d.strftime("%d.%m.%Y") if d else None
    accounts = books or {**({"%d" % (10000 + 7 * i): None for i in range(rnd.randint(2, 6))} if who != "suppliers" else {}), **({"%d" % (70000 + 7 * i): None for i in range(rnd.randint(2, 6))} if who != "customers" else {})}
    groups, truth = [], []
    for no, bal in accounts.items():
        w, sign = ("customers", 1) if no[0] in "123456" else ("suppliers", -1)
        vs = [sign * rnd.randint(100, 10 ** 7) * (-1 if rnd.random() < 0.1 and k else 1) for k in range(rnd.randint(1, 5))]
        if bal is not None:
            vs[-1] = bal - sum(vs[:-1])
        mine = []
        for k, v in enumerate(vs):
            if v:
                at = day(-rnd.randint(0, 200))
                due = at + datetime.timedelta(days=rnd.randint(0, 60)) if rnd.random() < 0.85 else None
                mine.append((w, no, "R-%s-%d" % (no, k + 1), at.isoformat(), due.isoformat() if due else "", v, at, due))
        groups.append((no, "Konto %s" % rnd.choice(["Meier", "Schulz", "Huber"]), mine))
        truth += [m[:6] for m in mine]
    shape = rnd.choice(["pair", "mark", "in it", "signed", "plain"] if who != "both" else ["pair", "mark", "in it", "signed"])
    above, days, running, total, each = rnd.random() < 0.4, rnd.random() < 0.4, rnd.random() < 0.3, rnd.random() < 0.6, rnd.random() < 0.4
    amounts = {"pair": [rnd.choice(["Betrag Soll", "Soll"]), rnd.choice(["Betrag Haben", "Haben"])], "mark": [rnd.choice(["Betrag", "Offener Betrag"]), "S/H"]}.get(shape, [rnd.choice(["Betrag", "Offener Betrag", "offen EUR", "Restbetrag"])])
    if running and amounts[0] == "Betrag" and shape in ("signed", "plain"):
        amounts = amounts + ["Saldo"]
    running = amounts[-1] == "Saldo"
    heads = ["Konto", rnd.choice(["Name", "Kontobezeichnung", "Bezeichnung"]), rnd.choice(["Rechnungs-Nr.", "Rechnungsnummer", "Belegfeld 1", "Rechnung", "Beleg-Nr."]), rnd.choice(["Rechnungsdatum", "Datum", "Belegdatum"]),
             rnd.choice(["Fälligkeit", "Fällig am", "Fälligkeitsdatum", "Fällig"])] + (["Fällig seit Tagen"] if days else []) + amounts
    flat = -1 if shape == "plain" and who == "suppliers" else 1

    def money(v):
        return {"pair": [("c", v) if v > 0 else None, ("c", -v) if v < 0 else None], "mark": [("c", abs(v)), ("t", "S" if v > 0 else "H")], "in it": [("i", v)]}.get(shape) or [("c", flat * v)]
    title = {"customers": "Offene Posten Debitoren", "suppliers": "Offene Posten Kreditoren", "both": "OPOS-Liste"}[who]
    rows = [[("t", "Beispiel Handels GmbH")], [("t", title + rnd.choice([" Stand 31.10.2026", " per 31.10.2026", " Oktober 2026"]))], [("t", h) for h in heads]]
    for no, name, mine in groups:
        if above and mine:
            rows.append([("a", no), ("t", name)])
        now = 0
        for w, _, ref, _, _, v, at, due in mine:
            now += v
            rows.append([None if above else ("a", no), None if above else ("t", name), ("t", ref), ("t", said(at)), ("t", said(due)) if due else None]
                        + ([("t", str(max(0, (datetime.date(2026, 10, 31) - due).days))) if due else None] if days else []) + money(v) + ([("c", flat * now)] if running else []))
        if each and mine and sum(m[5] for m in mine):
            rows.append([None, ("t", "Summe %s" % no), None, None, None] + ([None] if days else []) + money(sum(m[5] for m in mine)))
    if total and sum(t[5] for t in truth):
        rows.append([None, ("t", "Gesamtsumme"), None, None, None] + ([None] if days else []) + money(sum(t[5] for t in truth)))
    return rows, truth, "%s, %s%s%s%s" % (who, shape, ", account above" if above else "", ", running" if running else "", ", sums" if each else "")


# -- the same table as a file -------------------------------------------------------------------------------------------------
def written(v: int, grouped: bool = True, english: bool = False) -> str:
    a = "{:,}".format(abs(v) // 100)
    a = a if english else a.replace(",", ".")
    if not grouped:
        a = a.replace(".", "").replace(",", "")
    return ("-" if v < 0 else "") + a + ("." if english else ",") + "%02d" % (abs(v) % 100)


def _said(cell, **how) -> str:
    if cell is None:
        return ""
    if cell[0] == "c":
        return written(cell[1], **how)
    if cell[0] == "i":
        return written(abs(cell[1]), **how) + (" S" if cell[1] > 0 else " H" if cell[1] < 0 else "")
    return cell[1]


def as_csv(rows, delimiter: str = ";", encoding: str = "cp1252", **how) -> bytes:
    field = lambda s: '"%s"' % s if delimiter in s else s
    return "\r\n".join(delimiter.join(field(_said(c, **how)) for c in row) for row in rows).encode(encoding, "surrogatepass" if encoding.startswith("utf") else "strict")          # (half a character, by an attack: bytes nobody can read)


def as_excel(rows, numbers: bool = True) -> bytes:
    """numbers: account numbers as numbers (their noughts in front are lost, as Excel does), else as text."""
    return as_workbook([("Tabelle1", rows, None)], numbers)


def as_workbook(sheets, numbers: bool = True) -> bytes:
    """[(name, rows, state)] as an .xlsx."""
    out = []
    for name, rows, state in sheets:
        xml = []
        for r, row in enumerate(rows, 1):
            for i, c in enumerate(row):
                at = "%s%d" % (X.col_name(i), r)
                if c is None:
                    continue
                if c[0] == "c" or (c[0] == "a" and numbers):
                    xml.append((r, '<c r="%s"><v>%s</v></c>' % (at, repr(c[1] / 100.0) if c[0] == "c" else int(c[1]))))
                else:
                    text = _said(c).replace("&", "&amp;").replace("<", "&lt;")
                    xml.append((r, '<c r="%s" t="inlineStr"><is><t>%s</t></is></c>' % (at, text)))
        lines = "".join('<row r="%d">%s</row>' % (r, "".join(x for n, x in xml if n == r)) for r in range(1, len(rows) + 1))
        out.append((name, "<sheetData>%s</sheetData>" % lines, state))
    return test_tables.book(out)


def as_pages(rows, size: float = 7.5, per_page: int = 58, gap: float = 9.0) -> T.Doc:
    """The table as the words of a PDF's pages (what the Mac's helper finds): figures to the right, texts to the left; the headings on
    every page."""
    width = max(len(r) for r in rows)
    first = next(i for i, r in enumerate(rows) if len(r) == width and len([c for c in r if c]) >= min(3, width))          # the headings begin here
    heads = [r for r in rows[first:first + 2] if not any(c and c[0] in "aci" for c in r)]
    body = rows[first + len(heads):]
    wide = [0.0] * width
    for r in heads + body:
        for i, c in enumerate(r):
            wide[i] = max(wide[i], T.width(_said(c), size))
    left, x = [], 30.0
    for w in wide:
        left.append(x)
        x += w + gap
    texts = {i for i in range(width) if any(i < len(r) and r[i] and r[i][0] in "at" for r in body)}
    d = T.Doc(max(595, x + 20))
    for start in range(0, max(1, len(body)), per_page):
        if start:
            d.page()
        y = 30.0
        for r in rows[:first]:
            if r and r[0]:
                d.put(30, y, _said(r[0]), size=size)
                y += size * 1.6
        for r in heads + body[start:start + per_page]:
            for i, c in enumerate(r):
                s = _said(c)
                if s:
                    if i in texts:
                        d.put(left[i], y, s, size=size)
                    else:
                        d.put(left[i] + wide[i], y, s, "r", size)
            y += size * 1.6
    return d
