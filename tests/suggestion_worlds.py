"""Worlds of transactions as banks write them, each with the category it truly belongs to -- for Kontor's suggestions under
Kategorisieren (categorize.Hints; tests/test_categories.py, its fixed worlds and the night's new ones).

A world draws its home town (the town nearly every card payment names, in capitals, with or without its umlaut), how its
bank writes card payments (the merchant in the name or only in the purpose, a terminal's number, a date and a time), the
names of its categories (Lebensmittel, Supermarkt or Lebenshaltung / Lebensmittel ...), its counterparties -- chains, local
shops of one kind (Bäckerei, Apotheke, Trattoria ...), direct debits with references, a salary, the rent, PayPal and Amazon
for many categories, friends -- and how much of it already has a category: nothing, a few counterparties, half, nearly all.
Every name, number and IBAN is made up (IBANs made at run time); chains are named as the bank writes them. The words that
tell nothing about a category (the home town, the bank's words, the months) are in World.noise: never the reason for a
suggestion."""
import random
from datetime import date, timedelta

import program

assert program.SOURCES, "src/ holds the program's parts"          # (on the path now)
import categorize  # noqa: E402
from model import Account, Ledger, Tx  # noqa: E402

TOWNS = [("Berlin", "BERLIN", "BERLIN"), ("Düsseldorf", "DUESSELDORF", "DUSSELDORF"), ("Frankfurt", "FRANKFURT", "FRANKFURT AM MAIN"),
         ("Hamburg", "HAMBURG", "HAMBURG"), ("Köln", "KOELN", "KOLN"), ("Leipzig", "LEIPZIG", "LEIPZIG"),
         ("München", "MUENCHEN", "MUNCHEN"), ("Nürnberg", "NUERNBERG", "NURNBERG"), ("Stuttgart", "STUTTGART", "STUTTGART")]
# the bank's words (and the parts of the references it writes) in every card payment or direct debit: never a reason -- and
# neither is the world's home town nor a month (World.noise); another town may be one (travels)
BANK_WORDS = {"kartenzahlung", "girocard", "visa", "debit", "debitk", "lastschrift", "eref", "mref", "datum", "terminal", "kartennr",
              "vielen", "dank", "fuer", "ihren", "einkauf", "kauf"}

SURNAMES = ["Huber", "Wagner", "Brandl", "Keller", "Lorenz", "Vogt", "Seidl", "Hartmann", "Kraus", "Winter", "Sommer", "Lindner",
            "Haas", "Roth", "Fuchs", "Pohl", "Ebner", "Kurz", "Graf", "Stadler", "Moser", "Bauer", "Reiter", "Albrecht"]
PLACES = ["Marktplatz", "Rathaus", "Dom", "Stadtpark", "Bahnhof", "Rosenhof", "Lindenplatz", "Isartor", "Schlossberg", "Wiesengrund"]

# canonical category -> (direction, chains as the bank writes them, kinds of local shops, how it is paid, amounts, its purposes)
KINDS = {
    "food": (-1, ["REWE Markt GmbH", "EDEKA", "ALDI SUED", "ALDI NORD", "LIDL", "NETTO Marken-Discount", "PENNY", "KAUFLAND", "Alnatura",
                  "denns Biomarkt", "tegut"],
             ["Bäckerei", "Metzgerei", "Hofladen", "Bioladen", "Feinkost", "Backstube", "Getränkemarkt", "Obst Gemüse"], "card", (3, 140), []),
    "drug": (-1, ["dm-drogerie markt", "ROSSMANN", "MUELLER DROGERIE", "BUDNI"], [], "card", (2, 60), []),
    "eat": (-1, ["MCDONALDS", "BURGER KING", "VAPIANO", "L OSTERIA", "STARBUCKS", "SUBWAY", "dean david"],
            ["Gasthaus", "Trattoria", "Pizzeria", "Ristorante", "Café", "Sushi Bar", "Brauhaus", "Wirtshaus", "Bistro", "Kebap Haus",
             "Biergarten"], "card", (4, 120), []),
    "fuel": (-1, ["ARAL Station", "Shell Station", "ESSO Station", "JET Tankstelle", "TotalEnergies Station", "AGIP Service"], ["Tankstelle"], "card", (20, 110), []),
    "transit": (-1, ["DB Vertrieb GmbH", "FlixBus", "MVG Automat", "BVG Ticket", "HVV Ticket", "Rheinbahn"], [], "card", (3, 90), []),
    "rent": (-1, [], ["Hausverwaltung", "Immobilien"], "rent", (700, 1900), ["Miete {month} {year} Wohnung {n}. OG", "Mietzahlung {month}"]),
    "energy": (-1, ["Stadtwerke {town}", "E.ON Energie Deutschland GmbH", "Vattenfall Europe Sales GmbH", "Polarstern GmbH", "Naturstrom AG", "EnBW Energie"],
               [], "sepa", (40, 160), ["Abschlag Strom Vertragskonto {n}", "Abschlag Gas {month}", "Abschlagszahlung Strom {n}"]),
    "insure": (-1, ["Allianz Versicherungs-AG", "HUK-COBURG", "ERGO Versicherung AG", "AXA Versicherung AG", "DEVK Versicherungen", "Barmenia",
                    "Debeka Krankenversicherung", "Generali Deutschland"], [], "sepa", (8, 220),
               ["Beitrag Versicherungsschein {n}", "Beitrag Haftpflichtversicherung {n}", "Hausratversicherung Beitrag {month}",
                "Kfz-Versicherung Beitrag {n}"]),
    "phone": (-1, ["Telekom Deutschland GmbH", "Vodafone GmbH", "Telefonica Germany GmbH", "1und1 Telecom GmbH", "congstar"], [], "sepa", (10, 70),
              ["Rechnung {n} Kundennummer {n}", "Mobilfunk Rechnung {month}", "Festnetz Internet {month}"]),
    "stream": (-1, ["Netflix International B.V.", "Spotify AB", "Disney Plus", "Audible GmbH", "DAZN Limited", "Apple Services"], [], "sepa", (5, 30),
               ["Abo {month}", "Monatsabo {n}", "Mitgliedschaft {month}"]),
    "health": (-1, ["DocMorris", "Shop Apotheke", "Fielmann AG"], ["Apotheke am {place}", "Zahnarztpraxis Dr.", "Physiotherapie", "Praxis Dr. med.", "Optik"],
               "card", (5, 300), []),
    "clothes": (-1, ["Zalando SE", "H M", "ZARA", "Uniqlo", "C A Mode", "Peek Cloppenburg", "About You"], ["Schuhhaus", "Modehaus", "Boutique"], "card", (15, 250), []),
    "home": (-1, ["IKEA", "BAUHAUS", "OBI Markt", "HORNBACH", "toom Baumarkt", "Depot"], ["Eisenwaren", "Gärtnerei", "Blumen", "Raumausstatter"], "card", (5, 400), []),
    "sport": (-1, ["McFit", "Urban Sports Club", "John Reed Fitness", "Decathlon"], ["Fitnessstudio", "Sportverein", "Kletterhalle", "Tennisclub"], "sepa", (15, 90),
              ["Mitgliedsbeitrag {month}", "Beitrag {year}", "Monatsbeitrag {n}"]),
    "salary": (1, [], ["Maschinenbau GmbH", "Software AG", "Logistik GmbH", "Consulting GmbH"], "salary", (2400, 6800), ["Gehalt {month} {year}", "Lohn Gehalt {mm} {year}", "Bezuege {month}"]),
    "refund": (1, ["Techniker Krankenkasse", "AOK Bayern", "BARMER", "DAK Gesundheit"], [], "transfer", (20, 400), ["Erstattung Rechnung {n}", "Kostenerstattung {n}"]),
    "cash": (-1, [], [], "atm", (20, 300), []),
    "donate": (-1, ["UNICEF", "Aerzte ohne Grenzen", "SOS Kinderdorf", "Deutsches Rotes Kreuz", "WWF Deutschland"], [], "sepa", (10, 100), ["Spende {n}", "Spende {month}"]),
}
# the names a world gives its categories (the first: the usual one) -- what a word of a category's name can find
NAMES = {"food": ["Lebensmittel", "Lebenshaltung / Lebensmittel", "Supermarkt", "Einkäufe / Lebensmittel"],
         "drug": ["Drogerie", "Lebenshaltung / Drogerie", "Körperpflege"],
         "eat": ["Restaurants", "Essen gehen", "Freizeit / Restaurant", "Gastronomie"],
         "fuel": ["Mobilität / Tanken", "Auto / Benzin", "Tankstelle", "Auto / Kraftstoff"],
         "transit": ["Mobilität / ÖPNV", "Mobilität / Bahn", "Öffentliche Verkehrsmittel", "Reisen / Bahn"],
         "rent": ["Wohnen / Miete", "Miete", "Wohnung / Miete"],
         "energy": ["Wohnen / Strom und Gas", "Energie", "Wohnen / Nebenkosten", "Strom"],
         "insure": ["Versicherungen", "Versicherung", "Vorsorge / Versicherungen"],
         "phone": ["Telefon und Internet", "Kommunikation", "Mobilfunk", "Internet"],
         "stream": ["Abos", "Freizeit / Streaming", "Unterhaltung", "Medien"],
         "health": ["Gesundheit", "Arzt und Apotheke", "Gesundheit / Apotheke"],
         "clothes": ["Kleidung", "Bekleidung", "Mode", "Shopping / Kleidung"],
         "home": ["Haushalt", "Haus und Garten", "Wohnen / Einrichtung", "Baumarkt"],
         "sport": ["Sport", "Freizeit / Sport", "Fitness"],
         "salary": ["Einkommen / Gehalt", "Gehalt", "Lohn", "Einnahmen / Gehalt"],
         "refund": ["Erstattungen", "Einnahmen / Erstattungen", "Krankenkasse"],
         "cash": ["Bargeld", "Barabhebung", "Bargeldabhebung"],
         "donate": ["Spenden", "Spenden und Geschenke", "Soziales / Spenden"],
         "gift": ["Geschenke", "Spenden und Geschenke", "Familie / Geschenke"],
         "tech": ["Elektronik", "Technik", "Computer"], "books": ["Bücher", "Bildung / Bücher", "Medien / Bücher"]}
for k, extra in (("food", "Lebenshaltung"), ("clothes", "Shopping"), ("home", "Wohnen / Sonstiges"), ("eat", "Ausgehen / Essen"), ("sport", "Hobbys")):
    NAMES[k].append(extra)                               # names nothing known fits
# what else a purchase at a shop can be (a drugstore's food, a supermarket's plant): now and then a booking takes one of these
ASIDE = {"food": ["drug", "home"], "drug": ["food", "health"], "eat": ["food"], "home": ["clothes", "food"], "clothes": ["home", "sport"],
         "fuel": ["food"], "health": ["drug"], "sport": ["clothes"]}
SYLLABLES = ["Kor", "Velo", "Lum", "Nor", "Tal", "Sil", "Bri", "Mon", "Fen", "Gal", "Ori", "Pax", "Ru", "Sel", "Vin", "Zé"]
MONTHS = ["Januar", "Februar", "Maerz", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
SHARES = ("none", "few", "half", "most")


def iban(rng: random.Random) -> str:
    """A German IBAN with right check digits, made at run time (never one in a file)."""
    bban = "%08d%010d" % (rng.randrange(10 ** 7, 10 ** 8), rng.randrange(10 ** 9, 10 ** 10))
    check = 98 - int(bban + "131400") % 97
    return "DE%02d%s" % (check, bban)


class World:
    """World(seed): a ledger with categories (some of them taken away again by share) and truth: id -> the category."""

    def __init__(self, seed: int, share: str = ""):
        rng = self.rng = random.Random(seed)
        self.seed, self.share = seed, share or rng.choice(SHARES)
        self.town = rng.choice(TOWNS)
        self.noise = BANK_WORDS | {w.lower() for x in self.town for w in x.replace("ü", "ue").replace("ö", "oe").split()} | {m.lower() for m in MONTHS}
        self.style = rng.choice(("name", "purpose", "both"))       # where the bank writes a card payment's merchant
        self.cat = {k: rng.choice(v) if rng.random() < 0.5 else v[0] for k, v in NAMES.items()}
        if self.cat["donate"] == self.cat["gift"] == "Spenden und Geschenke":
            self.cat["gift"] = "Geschenke"
        self.day0 = date(2025, 1, 1)
        self.days = rng.choice((120, 240, 400))
        self.txs, self.truth, self.parties = [], {}, {}
        self.aside = set()                                  # put into a neighbouring category by chance (a drugstore's food): no word can tell
        self.shop = {}                                      # id -> the counterparty it was made for (whatever town the bank wrote with it)
        self.acc = {"giro": Account(uuid="giro", name="Giro", type="Giro", group=False, indentation=0, balance=0.0, currency="EUR", iban=iban(rng))}
        kinds = [k for k in KINDS if rng.random() < 0.9]
        for kind in kinds:
            self._counterparties(kind)
        self._paypal(); self._amazon(); self._friends()
        self._unlabel()
        self.ledger = Ledger(self.acc, self.txs)
        self.assignable = sorted({c for c in self.truth.values()} | {self.cat[k] for k in ("tech", "books")})

    # -- the counterparties -------------------------------------------------------------------------------------------------
    def _counterparties(self, kind: str) -> None:
        rng = self.rng
        sign, chains, local, how, (lo, hi), purposes = KINDS[kind]
        names = [c for c in chains if rng.random() < 0.6]
        if how == "card":                                    # brands no word of which says what they sell
            names += [rng.choice(SYLLABLES) + rng.choice(SYLLABLES).lower() + rng.choice(("", " Store", " & Co", " Berlin")) for _ in range(rng.choice((0, 1, 2)))]
        for shop in local:
            for _ in range(rng.choice((0, 1, 1, 2, 3))):
                names.append(self._local(shop))
        if how in ("rent", "salary") and local:
            names = [self._local(rng.choice(local))]
        if how == "atm":
            names = ["Geldautomat"]
        for nm in names:
            n = rng.choice((1, 1, 2, 3, 5, 8, 12)) if how == "card" else max(1, self.days // 30 - rng.randrange(0, 3))
            ib = iban(rng) if how in ("sepa", "rent", "salary", "transfer") else ""
            for i in range(n):
                self._add(nm, kind, sign * round(rng.uniform(lo, hi), 2) if how not in ("rent", "salary") else sign * float(lo + 37 * len(nm)),
                          how, ib, purposes, i)

    def _local(self, shop: str) -> str:
        rng = self.rng
        if "{place}" in shop:
            return shop.replace("{place}", rng.choice(PLACES))
        return shop + " " + rng.choice(SURNAMES) if rng.random() < 0.7 else rng.choice(SURNAMES) + " " + shop

    def _add(self, nm: str, kind: str, amount: float, how: str, ib: str, purposes: list, i: int, name: str = None, purpose: str = None) -> None:
        rng = self.rng
        day = self.day0 + timedelta(days=rng.randrange(self.days))
        town = self.town if rng.random() < 0.8 else rng.choice(TOWNS)
        nm = nm.replace("{town}", town[0])
        fill = {"month": MONTHS[day.month - 1], "year": str(day.year), "mm": "%02d" % day.month, "n": str(rng.randrange(1000, 99999999))}
        bt = ""
        if name is not None:
            pass
        elif how == "card":
            up = nm.upper().replace("Ä", "AE").replace("Ö", "OE").replace("Ü", "UE")
            stamp = "%sT%02d:%02d" % (day.isoformat(), rng.randrange(7, 22), rng.randrange(60))
            where = rng.choice(town[1:]) if rng.random() < 0.8 else town[0]
            bt = rng.choice(("Kartenzahlung", "Kartenzahlung girocard", "VISA Debit"))
            if self.style == "name":
                name, purpose = nm, rng.choice(("%s Debitk.%d %s" % (stamp, rng.randrange(1, 9), day.strftime("%Y-%m")),
                                                "Kartenzahlung girocard %s %s" % (stamp, where), "%s //%s/DE" % (up, where)))
            elif self.style == "purpose":
                name, purpose = "", "VISA Debit %s %s DE Kartennr. %d Datum %s" % (up, where, rng.randrange(1000, 9999), day.strftime("%d.%m.%Y"))
            else:
                name, purpose = "%s %s" % (up, where), rng.choice(("Kartenzahlung", "Kauf %s Terminal %d" % (stamp, rng.randrange(10 ** 5, 10 ** 6)),
                                                                     "Vielen Dank fuer Ihren Einkauf"))
        elif how == "atm":
            name, purpose, bt = "", "Bargeldauszahlung GA %d %s %s" % (rng.randrange(1000, 9999), town[1], day.strftime("%d.%m")), "Bargeldauszahlung"
        else:
            name = nm
            purpose = rng.choice(purposes).format(**fill) if purposes else "Rechnung %s" % fill["n"]
            if how == "sepa":
                purpose += " EREF: %d MREF: M%d" % (rng.randrange(10 ** 9, 10 ** 10), rng.randrange(10 ** 5, 10 ** 6))
                bt = "Lastschrift"
            else:
                bt = {"rent": "Dauerauftrag", "salary": "Gutschrift", "transfer": "Gutschrift"}.get(how, "Ueberweisung")
        if purpose is None:
            purpose = ""
        tid = len(self.txs) + 1
        aside = kind in ASIDE and rng.random() < 0.06
        if aside:
            kind = rng.choice(ASIDE[kind])
        cat = self.cat[kind]
        self.txs.append(Tx(id=tid, account_uuid="giro", booking_date=day, value_date=None, amount=amount, currency="EUR", name=name,
                           purpose=purpose, booking_text=bt, category_path=cat.replace(" / ", "\\"), counter_iban=ib))
        self.truth[tid], self.shop[tid] = cat, nm
        if aside:
            self.aside.add(tid)
        self.parties.setdefault(categorize.party_key(self.txs[-1]), set()).add(tid)

    def _paypal(self) -> None:
        """PayPal for many categories: its IBAN for all of them, the merchant only in the purpose."""
        rng = self.rng
        if rng.random() < 0.3:
            return
        pp = "LU%02d751%013d" % (rng.randrange(10, 99), rng.randrange(10 ** 12, 10 ** 13))
        shops = [("Lieferando", "eat"), ("Zalando", "clothes"), ("Spotify", "stream"), ("IKEA", "home"), ("eBay Verkaeufer", "home"),
                 ("Thalia", "books"), ("MediaMarkt", "tech"), ("Decathlon", "sport"), ("Flink", "food")]
        for shop, kind in rng.sample(shops, rng.randrange(3, len(shops))):
            for _ in range(rng.choice((1, 2, 4, 6))):
                ref = "%d%d" % (rng.randrange(10 ** 8, 10 ** 9), rng.randrange(10 ** 4, 10 ** 5))
                self._add("", kind, -round(rng.uniform(8, 120), 2), "sepa", pp, [], 0, name="PayPal Europe S.a.r.l. et Cie S.C.A",
                          purpose="PP.%s.PP . %s, Ihr Einkauf bei %s" % (ref, shop, shop))
                self.txs[-1].booking_text = "Lastschrift"

    def _amazon(self) -> None:
        """Amazon for several categories: nothing in its text says which."""
        rng = self.rng
        if rng.random() < 0.4:
            return
        ib = iban(rng)
        for _ in range(rng.randrange(3, 15)):
            kind = rng.choice(("home", "clothes", "tech", "books"))
            self._add("", kind, -round(rng.uniform(5, 200), 2), "sepa", ib, [], 0, name="AMAZON PAYMENTS EUROPE S.C.A.",
                      purpose="%03d-%07d-%07d Amazon.de %d" % (rng.randrange(100, 999), rng.randrange(10 ** 6, 10 ** 7), rng.randrange(10 ** 6, 10 ** 7), rng.randrange(10 ** 9, 10 ** 10)))

    def _friends(self) -> None:
        """Friends: a gift, a dinner shared -- by person, their words few."""
        rng = self.rng
        for _ in range(rng.randrange(0, 4)):
            nm, ib = "%s %s" % (rng.choice(("Anna", "Jonas", "Lea", "Paul", "Mia", "Felix")), rng.choice(SURNAMES)), iban(rng)
            for _ in range(rng.randrange(1, 4)):
                kind, text = rng.choice((("gift", "Geschenk Geburtstag"), ("gift", "Hochzeitsgeschenk"), ("eat", "Essen gestern"), ("eat", "Pizza Abend")))
                self._add(nm, kind, -round(rng.uniform(10, 80), 2), "transfer", ib, [text], 0)

    # -- what has a category ------------------------------------------------------------------------------------------------
    def _unlabel(self) -> None:
        """none: nothing has a category; few: some counterparties have theirs; half: half of them, some newer bookings without;
        most: nine in ten bookings at random."""
        rng = self.rng
        parties = list(self.parties.values())
        rng.shuffle(parties)
        keep = set()
        if self.share == "few":
            for ids in parties[:max(1, len(parties) // 12)]:
                keep |= ids
        elif self.share == "half":
            for ids in parties[:len(parties) // 2]:
                keep |= {i for i in ids if rng.random() < 0.85}
        elif self.share == "most":
            keep = {t.id for t in self.txs if rng.random() < 0.9}
        for t in self.txs:
            if t.id not in keep:
                t.category_path = ""
        self.open = [t for t in self.txs if not t.category_path]

    def describe(self) -> str:
        return "%s, %d bookings, %d open, home %s, card payments by %s" % (self.share, len(self.txs), len(self.open), self.town[0], self.style)
