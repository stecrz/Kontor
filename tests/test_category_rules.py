"""Rules of your own (Kategorisieren -> Regeln, category_rules): what a proposal becomes, what a rule enters and what it never touches --
the rules themselves, the way through the service into a stand-in of MoneyMoney (confirmed, entered, seen, taken back, off, resting)
and random worlds held against a plain reckoning of their own."""
import ast
import copy
import os
import random
import sys
import threading
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import program  # noqa: E402
import categorize as C                                       # noqa: E402
import category_rules as R                                   # noqa: E402
import fixtures as F                                         # noqa: E402
import mm_categories                                         # noqa: E402
import service                                               # noqa: E402
import test_e2e as T                                         # noqa: E402
from mm_bridge import MoneyMoneyNotRunning, MoneyMoneyTimeout                   # noqa: E402
from model import Account, Ledger, Tx                        # noqa: E402

IBAN = "DE02100100100006820101"
AREA = {"giro": "privat", "zweit": "privat", "firma": "gmbh"}
BANKS = {"giro", "zweit", "firma"}


def tx(i, name, amount=-10.0, cat="", purpose="", iban="", account="giro", day=None, booked=True):
    return Tx(id=i, account_uuid=account, booking_date=day or date(2026, 1, 1) + timedelta(days=i % 300), value_date=None, amount=amount, currency="EUR",
              name=name, purpose=purpose, category_path=cat, counter_iban=iban, booked=booked)


def world(txs):
    return Ledger({u: Account(uuid=u, name=u, type="Giro", group=False, indentation=0, balance=0.0, currency="EUR") for u in AREA}, txs)


def look(d, led, **kw):
    return R.look(d, led, BANKS, AREA, **kw)


class Drafts(unittest.TestCase):
    """What a proposal becomes."""

    def draft(self, txs, mine, cat="Haushalt"):
        C._TXT.clear()
        led = world(txs)
        got = C.rule_proposals(C.empty(), led, {str(i): {"new": cat} for i in mine})
        self.assertEqual(len(got), 1, got)
        return got[0], R.draft(got[0], led, AREA, "id-1")

    def test_name_and_the_areas_you_assigned_in(self):
        p, r = self.draft([tx(1, "Baumarkt Nord 4711", cat="Haushalt"), tx(2, "Baumarkt Nord 0815", cat="Haushalt"), tx(3, "Baumarkt Nord 77"),
                           tx(4, "Baumarkt Nord 9", account="firma")], (1, 2))
        self.assertEqual((r["p"], r["k"], r["u"], r["areas"]), ({"name": "Baumarkt Nord", "more": True}, "Haushalt", "id-1", ["privat"]))
        self.assertEqual(p["hits"], 4)                       # (the expression for MoneyMoney knows no areas)

    def test_iban_and_name_together(self):
        # a payment service books for many under one IBAN: the rule holds the name as well
        p, r = self.draft([tx(1, "Kino Mitte", cat="Freizeit", iban=IBAN), tx(2, "Kino Mitte", cat="Freizeit", iban=IBAN), tx(3, "Restaurant Sonne", iban=IBAN)],
                          (1, 2), "Freizeit")
        self.assertEqual(p["phrase"], 'remote_account:"%s"' % IBAN)
        self.assertEqual(r["p"], {"iban": IBAN, "name": "Kino Mitte", "more": False})
        self.assertFalse(C._matches(r["p"], tx(9, "Restaurant Sonne", iban=IBAN)))

    def test_names_that_share_nothing_make_no_rule(self):
        _, r = self.draft([tx(1, "Kino Mitte", cat="Freizeit", iban=IBAN), tx(2, "Zoo am Park", cat="Freizeit", iban=IBAN), tx(3, "Bad", iban=IBAN)], (1, 2), "Freizeit")
        self.assertIsNone(r)

    def test_the_payment_services_kontor_knows(self):
        """Many shops under one name: known by its start or as a word, however the bank writes it -- and no shop that only sounds like one."""
        for name in ("GoCardless Ltd", "Paddle.com Market Ltd", "VIVA WALLET.COM", "Digital River GmbH", "easycash GmbH", "EVO Payments", "Nets Denmark A/S", "Micropayment GmbH",
                     "Paysafe Pay Later", "Skrill Ltd", "Klarna Bank AB", "SumUp *Backerei", "Zettle_*Kiosk", "SQ *COFFEE", "PAYONE GmbH"):
            self.assertTrue(R.SERVICES.search(C._fold(name)), name)
        for name in ("Netscout Systems", "Paddler Verein", "Squarespace", "Netto Marken-Discount", "Baumarkt", "Stadtwerke", "Werotec GmbH", "Epaymentor"):
            self.assertFalse(R.SERVICES.search(C._fold(name)), name)

    def test_a_payment_service_only_with_words_of_the_shop(self):
        def pp(i, shop, cat=""):
            return tx(i, "PayPal Europe S.a.r.l.", cat=cat, purpose="PP.%d Ihr Einkauf bei %s" % (i, shop), iban="DE02100100100006820102")
        base = [pp(1, "Tonkanal", "Abos"), pp(2, "Tonkanal", "Abos")]
        # nothing to compare with: "Einkauf" would say as much as the shop -- no rule of Kontor's
        self.assertIsNone(self.draft(base + [pp(3, "Gartenwelt")], (1, 2), "Abos")[1])
        others = [pp(10 + i, "Laden%s" % chr(97 + i)) for i in range(12)]
        r = self.draft(base + others + [pp(40, "Tonkanal")], (1, 2), "Abos")[1]
        self.assertEqual(r["p"]["purpose"], ["tonkanal"])
        # ... and one that names itself by its name alone
        kl = [tx(1, "Klarna Bank AB", cat="Kleidung", purpose="Rechnung 1"), tx(2, "Klarna Bank AB", cat="Kleidung", purpose="Rechnung 2"),
              tx(3, "Klarna Bank AB", purpose="Rechnung 3")]
        self.assertIsNone(self.draft(kl, (1, 2), "Kleidung")[1])

    def test_words_that_say_nothing_tell_nothing_apart(self):
        """Two shops paid by PayPal, both clothes, one other booking there without "Einkauf": the words the two share would catch every shop
        that comes later -- also at a counterparty that is no payment service."""
        def pp(i, text, cat=""):
            return tx(i, "PayPal Europe S.a.r.l.", cat=cat, purpose=text, iban="DE02100100100006820102")
        base = [pp(1, "Ihr Einkauf bei Schuhhaus", "Kleidung"), pp(2, "Ihr Einkauf bei Hosenhaus", "Kleidung"), pp(3, "Abbuchung Guthaben", "Freizeit")]
        for more in ([], [pp(10 + i, "Abbuchung %s" % chr(97 + i) * 3) for i in range(9)]):
            self.assertIsNone(self.draft(base + more, (1, 2), "Kleidung")[1])
        shop = [tx(i, "Versandhaus", cat=c, purpose=w, iban=IBAN) for i, c, w in ((1, "Kleidung", "Bestellung Hose"), (2, "Kleidung", "Bestellung Hemd"), (3, "Freizeit", "Gutschein"))]
        self.assertIsNone(self.draft(shop, (1, 2), "Kleidung")[1])
        # one word that says something among them: only that one
        shop = [tx(i, "Versandhaus", cat=c, purpose=w, iban=IBAN) for i, c, w in ((1, "Kleidung", "Bestellung Hose"), (2, "Kleidung", "Bestellung Hose"), (3, "Freizeit", "Gutschein"))]
        self.assertEqual(self.draft(shop, (1, 2), "Kleidung")[1]["p"]["purpose"], ["hose"])
        self.assertTrue(all(C._words(w) == {w} for w in R.COMMON))          # (each as the words of a purpose are written)

    def test_words_and_direction_of_the_proposal_stay(self):
        _, r = self.draft([tx(1, "Hausverwaltung", -900, "Wohnen / Miete", "Miete Januar", IBAN), tx(2, "Hausverwaltung", -900, "Wohnen / Miete", "Miete Februar", IBAN),
                           tx(3, "Hausverwaltung", -120, "Wohnen / Nebenkosten", "Nebenkosten Abrechnung", IBAN)], (1, 2), "Wohnen / Miete")
        self.assertEqual(r["p"]["purpose"], ["miete"])
        _, r = self.draft([tx(1, "Freund", -50, "Geschenke"), tx(2, "Freund", -60, "Geschenke"), tx(3, "Freund", 40, "Erstattung")], (1, 2), "Geschenke")
        self.assertEqual(r["p"]["sign"], -1)

    def test_what_a_rule_entered_is_no_assignment_of_yours(self):
        led = world([tx(1, "Kiosk", cat="Essen"), tx(2, "Kiosk", cat="Essen"), tx(3, "Kiosk")])
        self.assertEqual(C.rule_proposals(C.empty(), led, {"1": {"new": "Essen"}, "2": {"new": "Essen", "r": "a" * 12}}), [])


class Running(unittest.TestCase):
    """What the rules enter -- and what they never touch."""

    def setUp(self):
        C._TXT.clear()
        self.d = C.empty()

    def rule(self, k="Essen", areas=("privat",), **p):
        return R.add(self.d, {"p": R.pattern(p or {"name": "Kiosk"}), "k": k, "u": "", "name": "Kiosk", "areas": list(areas)})

    def test_only_what_is_empty_booked_and_in_its_area(self):
        rid = self.rule()
        led = world([tx(1, "Kiosk"), tx(2, "Kiosk", cat="Essen"), tx(3, "Kiosk", account="firma"), tx(4, "Kiosk", booked=False), tx(5, "Bäcker"),
                     tx(6, "Kiosk", account="zweit"), tx(-7, "Kiosk")])
        now = look(self.d, led)[rid]
        self.assertEqual((now["open"], now["hits"], now["rest"]), ([1, 6], 3, ""))
        self.assertEqual([(r["id"], ids) for r, ids in R.due(self.d, {rid: now})], [(rid, [1, 6])])
        # an account that is no bank account: its category does not matter
        self.assertEqual(R.look(self.d, led, {"giro"}, AREA)[rid]["open"], [1])

    def test_transfers_what_waits_and_conflicts_stay(self):
        rid = self.rule()
        led = world([tx(1, "Kiosk"), tx(2, "Kiosk"), tx(3, "Kiosk"), tx(4, "Kiosk")])
        led._paired = {"privat": {1}}
        self.d["conflicts"] = {"2": {"k": "X"}}
        C.set_waiting(self.d, [3], "Essen", by_id={t.id: t for t in led.txs})
        self.assertEqual(look(self.d, led)[rid]["open"], [4])

    def test_every_transaction_at_most_once(self):
        rid = self.rule()
        led = world([tx(1, "Kiosk"), tx(2, "Kiosk")])
        by = {t.id: t for t in led.txs}
        R.touch(self.d, [by[1]])
        self.assertEqual(look(self.d, led)[rid]["open"], [2])
        # another transaction under the number later is a new one
        self.assertEqual(look(self.d, world([tx(1, "Kiosk", -99)]))[rid]["open"], [1])
        R.touch(self.d, [tx(i, "Kiosk") for i in range(10, 10 + R.SEEN_MAX)])
        self.assertEqual(len(self.d["rules_seen"]), R.SEEN_MAX)
        self.assertNotIn("1", self.d["rules_seen"])          # (the oldest goes)

    def test_rests_over_another_category_until_you_let_it_go_on(self):
        rid = self.rule()
        led = world([tx(1, "Kiosk"), tx(2, "Kiosk", cat="Geschenke")])
        now = look(self.d, led)
        self.assertEqual((now[rid]["rest"], now[rid]["clash"], now[rid]["open"], R.due(self.d, now)), ("clash", [2], [1], []))          # (open: once let go on)
        self.assertTrue(R.go_on(self.d, rid, now[rid]["clash"]))
        now = look(self.d, led)
        self.assertEqual((now[rid]["rest"], now[rid]["open"]), ("", [1]))
        # the next one you decide otherwise: it rests again
        self.assertEqual(look(self.d, world(led.txs + [tx(3, "Kiosk", cat="Auto")]))[rid]["clash"], [3])

    def test_rests_while_its_category_is_gone(self):
        rid = self.rule()
        led = world([tx(1, "Kiosk")])
        self.assertEqual(look(self.d, led, usable={"Essen"})[rid]["open"], [1])
        self.assertEqual(look(self.d, led, usable={"Auto"})[rid]["rest"], "gone")
        # another category took the path of the deleted one: not that one
        self.d["auto"][0]["u"] = "alt"
        self.assertEqual(look(self.d, led, usable={"Essen"}, ids_of={"Essen": "neu"})[rid]["rest"], "gone")
        # renamed: followed by its id
        self.assertTrue(C.follow_renamed(self.d, {"alt": "Leben / Essen"}))
        self.assertEqual((R.listed(self.d)[0]["k"], look(self.d, led, usable={"Leben / Essen"}, ids_of={"Leben / Essen": "alt"})[rid]["open"]), ("Leben / Essen", [1]))

    def test_a_name_is_the_name_or_how_it_starts(self):
        """Nobody looks at what a rule catches later: the words anywhere in a name (MoneyMoney's name:"…") are not enough."""
        fits = lambda name, of="", **p: R.fits(R.pattern(dict({"name": "Rewe"}, **p)), tx(1, name, iban=of))
        self.assertEqual([fits(n) for n in ("Rewe", "REWE", "Rewe Markt", "Zum Rewe", "Rewerk")], [True, True, False, False, False])
        self.assertEqual([fits(n, more=True) for n in ("Rewe", "REWE Markt 12", "Zum Rewe", "Rewerk")], [True, True, False, False])
        self.assertEqual([fits(n, IBAN, iban=IBAN) for n in ("Rewe Markt", "Zum Rewe")], [True, False])

    def test_two_rules_that_disagree_enter_nothing(self):
        a, b = self.rule(name="Kiosk", more=True), self.rule("Haushalt", name="Kiosk am Markt")
        led = world([tx(1, "Kiosk am Markt"), tx(2, "Kiosk")])
        now = look(self.d, led)
        self.assertEqual((now[a]["open"], now[b]["open"], now[a]["split"], now[b]["split"]), ([2], [], [1], [1]))
        R.switch(self.d, b, False)
        self.assertEqual(look(self.d, led)[a]["open"], [1, 2])
        # the same category twice: entered once
        self.d["auto"] = []
        a, b = self.rule(name="Kiosk", more=True), self.rule("Essen", name="Kiosk am Markt")
        now = look(self.d, led)
        self.assertEqual((now[a]["open"], now[b]["open"]), ([1, 2], []))

    def test_off_and_removed_drop_what_still_waits(self):
        rid = self.rule()
        led = world([tx(1, "Kiosk"), tx(2, "Kiosk"), tx(3, "Kiosk")])
        by = {t.id: t for t in led.txs}
        C.set_waiting(self.d, [1, 2], "Essen", only_empty=True, by_id=by, rule=rid); R.touch(self.d, [by[1], by[2]])
        C.set_waiting(self.d, [3], "Essen", by_id=by)        # yours
        self.assertTrue(R.switch(self.d, rid, False))
        self.assertEqual(sorted(self.d["assignment"]), ["3"])
        now = look(self.d, led)
        self.assertEqual((now[rid]["open"], R.due(self.d, now)), ([1, 2], []))          # (what it would enter once it is on again)
        R.switch(self.d, rid, True)
        self.assertEqual(look(self.d, led)[rid]["open"], [1, 2])            # looked at anew
        self.assertTrue(R.remove(self.d, rid))
        self.assertEqual((R.listed(self.d), sorted(self.d["assignment"])), ([], ["3"]))
        for f in (lambda: R.remove(self.d, rid), lambda: R.switch(self.d, rid, True), lambda: R.go_on(self.d, rid, [1])):
            self.assertFalse(f())

    def test_what_waits_goes_with_a_rule_that_is_off_or_gone(self):
        a, b = self.rule(), self.rule("Haushalt", name="Bäcker")
        led = world([tx(1, "Kiosk"), tx(2, "Bäcker"), tx(3, "Laden")])
        by = {t.id: t for t in led.txs}
        for i, rid in ((1, a), (2, b), (3, "f" * 12)):
            C.set_waiting(self.d, [i], "Essen", only_empty=True, by_id=by, rule=rid)
        self.assertEqual(R.stray(self.d), {"f" * 12})
        self.d["auto"][1]["on"] = False                      # (as a backup would leave it)
        self.assertEqual((R.stray(self.d), R.withdraw(self.d, R.stray(self.d)), sorted(self.d["assignment"]), R.stray(self.d)), ({b, "f" * 12}, 2, ["1"], set()))

    def test_one_with_a_category_already_is_never_filled_later(self):
        """You assigned it, or it is an exception: emptied in MoneyMoney later, it stays empty -- also under another number."""
        rid = self.rule()
        one, new = tx(1, "Kiosk", cat="Essen"), tx(2, "Kiosk", -20.0)
        led = world([one, new])
        now = look(self.d, led)
        self.assertEqual((now[rid]["had"], now[rid]["open"]), ([1], [2]))
        R.touch(self.d, [one], room=True)
        one.category_path = ""
        self.assertEqual(look(self.d, led)[rid]["open"], [2])
        # MoneyMoney's database restored: the same booking under another number, another one under its old number
        again = tx(77, "Kiosk", day=one.booking_date)
        for others in ([], [tx(1, "Kiosk", -99.0)]):
            self.assertEqual(look(self.d, world([again, new] + others))[rid]["open"], [2] + [t.id for t in others])
        # two bookings alike on one day, both still there: each on its own
        self.assertEqual(look(self.d, world([one, tx(3, "Kiosk", day=one.booking_date)]))[rid]["open"], [3])
        # as many as there is room for: these never push out what you took back
        self.d["rules_seen"] = {str(i): "x" for i in range(100, 99 + R.SEEN_MAX)}
        R.touch(self.d, [tx(5, "a"), tx(6, "b")], room=True)
        self.assertEqual((len(self.d["rules_seen"]), "5" in self.d["rules_seen"], "6" in self.d["rules_seen"], "100" in self.d["rules_seen"]), (R.SEEN_MAX, True, False, True))

    def test_only_what_was_shown_is_confirmed(self):
        """The sign of a proposal: the same for the same, another as soon as it would match or do something else."""
        r = {"id": "0" * 12, "p": R.pattern({"name": "Kiosk"}), "k": "Essen", "u": "u1", "name": "Kiosk", "areas": ["privat"], "made": "", "on": True, "fine": []}
        was = R.sig(r)
        look(self.d, world([tx(1, "Kiosk")]), drafts=[r])
        self.assertEqual((R.sig(r), R.sig(dict(r, id="1" * 12, name="KIOSK", made="x"))), (was, was))
        others = [{"areas": ["gmbh", "privat"]}, {"k": "Freizeit"}, {"u": "u2"}] + [{"p": R.pattern(p)} for p in (
            {"name": "Kiosk", "more": True}, {"name": "Kios"}, {"name": "Kiosk", "sign": -1}, {"name": "Kiosk", "purpose": ["eis"]}, {"name": "Kiosk", "iban": IBAN})]
        nows = [{"open": [1]}, {"open": [1, 2]}, {"clash": [1]}, {"open": [1], "clash": [2]}]
        self.assertEqual(len({R.sig(dict(r, **o)) for o in others} | {R.sig(r, n) for n in nows} | {was}), len(others) + len(nows) + 1)
        self.assertEqual((R.sig(r, {"open": [2, 1]}), R.sig(r, {"open": [], "clash": [], "hits": 5})), (R.sig(r, nows[1]), was))

    def test_the_same_rule_is_found_after_it_was_looked_at(self):
        """What looking at a rule keeps on it is not part of it: neither saved nor another rule."""
        r = {"id": "0" * 12, "p": R.pattern({"name": "Kiosk"}), "k": "Essen", "u": "", "name": "Kiosk", "areas": ["privat"], "made": "", "on": True, "fine": []}
        look(self.d, world([tx(1, "Kiosk")]), drafts=[r])
        self.assertEqual(R.add(self.d, r), R.add(self.d, dict(r, p=R.pattern({"name": "Kiosk"}))))
        self.assertEqual([x["p"] for x in self.d["auto"]], [{"name": "Kiosk", "more": False}])

    def test_the_same_rule_once_with_all_its_areas(self):
        a = self.rule()
        self.assertEqual(self.rule(areas=("gmbh",)), a)
        self.assertEqual([(r["on"], r["areas"]) for r in R.listed(self.d)], [(True, ["gmbh", "privat"])])
        # off here, confirmed for another area: only that one runs -- shown was only that
        R.switch(self.d, a, False); self.d["auto"][0]["areas"] = ["privat"]
        stands = lambda: [(r["id"], r["on"], r["areas"]) for r in R.listed(self.d)]
        before = R.listed(self.d)
        b = self.rule(areas=("gmbh",))
        self.assertEqual(stands(), [(a, False, ["privat"]), (b, True, ["gmbh"])])
        R.back(self.d, b, before)
        self.assertEqual(stands(), [(a, False, ["privat"])])
        # ... for both: that one runs, for both; part of the areas of one that is off: that part
        self.assertEqual((self.rule(areas=("gmbh", "privat")), stands()), (a, [(a, True, ["gmbh", "privat"])]))
        R.switch(self.d, a, False)
        c = self.rule(areas=("gmbh",))
        self.assertEqual(stands(), [(a, False, ["privat"]), (c, True, ["gmbh"])])
        before, again = R.listed(self.d), self.rule(areas=("gmbh", "privat"))
        self.assertEqual((again, stands()), (c, [(c, True, ["gmbh", "privat"])]))
        # taken back: as before -- what you switched off or removed since stays so
        for since, want in ((lambda: None, [(c, True, ["gmbh"]), (a, False, ["privat"])]), (lambda: R.switch(self.d, c, False), [(c, False, ["gmbh"]), (a, False, ["privat"])]),
                            (lambda: R.remove(self.d, c), [])):
            self.d["auto"] = [dict(before[1], areas=["gmbh", "privat"])]
            since(); R.back(self.d, c, before)
            self.assertEqual(stands(), want)
        self.d["auto"] = [dict(before[0], on=True)]
        self.d["auto"] = [dict(R.listed(self.d)[0], id="%012x" % i, p={"name": "Laden%d" % i, "more": False}) for i in range(R.RULES_MAX)]
        with self.assertRaises(ValueError):
            self.rule()

    def test_its_category_made_anew_under_the_same_name(self):
        """The rule off, its category deleted and made again in MoneyMoney: confirmed anew it runs with the one that is there now."""
        rid = self.rule(); R.switch(self.d, rid, False)
        self.assertEqual(R.add(self.d, dict(R.listed(self.d)[0], u="NEU")), rid)
        self.assertEqual([(r["on"], r["u"]) for r in R.listed(self.d)], [(True, "NEU")])

    def test_the_card_takes_back_only_its_own(self):
        """A card's rule taken back is gone; confirmed on the page for more areas since, it is yours and stays as it is."""
        rid = self.rule(); after = R.listed(self.d)[0]
        self.assertEqual(self.rule(areas=("gmbh",)), rid)
        kept = R.listed(self.d)
        R.back(self.d, rid, [], after)
        self.assertEqual((R.listed(self.d), kept[0]["areas"]), (kept, ["gmbh", "privat"]))
        R.back(self.d, rid, [], kept[0])
        self.assertEqual(R.listed(self.d), [])

    def test_a_backup_never_switches_a_rule_on(self):
        rid, off = self.rule(), self.rule("Haushalt", name="Bäcker")
        R.switch(self.d, off, False); R.go_on(self.d, rid, [7]); R.touch(self.d, [tx(1, "Kiosk")])
        here, foreign = R.listed(self.d), {"id": "f" * 12, "p": {"name": "Alles"}, "k": "Essen", "u": "", "name": "x", "areas": ["privat"], "made": "", "on": True, "fine": [1]}
        file = {"auto": [dict(here[0], fine=[1, 2, 3]), dict(here[1], on=True), foreign, dict(here[0], id="e" * 12), "kaputt"], "rules_seen": {"9": "x", "1": "alt"}}
        got = R.restored(self.d, file, {"privat"})
        self.assertEqual([r["on"] for r in R.restored(self.d, file, {"gmbh"})["auto"]], [False] * 4)          # (other accounts in its area by the backup)
        self.assertEqual([(r["id"], r["on"], r["fine"]) for r in got["auto"]], [(rid, True, [7]), (off, False, []), ("f" * 12, False, []), ("e" * 12, False, [])])
        self.assertEqual(got["rules_seen"], {"9": "x", "1": self.d["rules_seen"]["1"]})
        # the same rule with something else behind its name: not the one that runs here
        for change in ({"k": "Auto"}, {"p": {"name": "Alles"}}, {"areas": ["privat", "gmbh"]}):
            self.assertFalse(R.restored(self.d, {"auto": [dict(here[0], **change)]}, {"privat", "gmbh"})["auto"][0]["on"], change)
        self.assertFalse(R.restored({}, {"auto": [here[0]]}, {"privat"})["auto"][0]["on"])           # (another Mac, a damaged file here)
        self.assertEqual(R.restored(self.d, {}), {"auto": [], "rules_seen": self.d["rules_seen"]})

    def test_a_file_changed_by_hand_never_makes_a_rule_for_everything(self):
        good = R.listed(self.d) if self.rule() is None else R.listed(self.d)[0]
        bad = [None, 1, "x", {}, dict(good, id="../../x"), dict(good, p=None), dict(good, p={}), dict(good, p={"iban": ""}), dict(good, p={"iban": "DE1"}),
               dict(good, p={"name": "a"}), dict(good, p={"name": "a--"}), dict(good, p={"name": "--- "}), dict(good, p={"iban": IBAN}), dict(good, p={"iban": IBAN, "name": ""}), dict(good, p={"name": 5}), dict(good, p={"purpose": ["x"]}), dict(good, p={"sign": -1}),
               dict(good, p={"name": "Kiosk", "purpose": "abc"}), dict(good, p={"name": "Kiosk", "purpose": [1]}), dict(good, p={"name": "Kiosk", "sign": 7}),
               dict(good, k=""), dict(good, k=None), dict(good, areas=None)]
        led = world([tx(1, "Kiosk"), tx(2, "Andere")])
        for b in bad:
            self.d["auto"] = [b]
            self.assertEqual((R.listed(self.d), look(self.d, led)), ([], {}), b)
        self.d["auto"] = "kaputt"
        self.assertEqual(R.listed(self.d), [])
        self.d["auto"] = [good, dict(good), dict(good, id="b" * 12, on="ja")]          # twice the same id; "on" that is no yes: off
        self.assertEqual([(r["id"], r["on"]) for r in R.listed(self.d)], [(good["id"], True), ("b" * 12, False)])
        C.follow_renamed({"auto": [dict(good, u=["x"], ou={})]}, {"x": "Anders"})          # (an id that is none)
        self.d["rules_seen"] = ["x"]
        self.assertEqual(look(self.d, led)[good["id"]]["open"], [1])
        R.touch(self.d, [led.txs[0]])
        self.assertEqual(look(self.d, led)[good["id"]]["open"], [])


class WhoSetsThemGoing(unittest.TestCase):
    def test_only_the_places_that_may(self):
        """A report lets the rules run only where the call says so: the start, a sync, the pages' own report at the Mac, a click on a rule --
        a new place that says it is looked at here (it must be the Mac or a confirmed click, never a device that only looks)."""
        with open(program.path("service.py"), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        said = set()
        for fn in ast.walk(tree):
            for x in ast.walk(fn) if isinstance(fn, ast.FunctionDef) and fn.name != "make_handler" else ():          # (_route is in it)
                if isinstance(x, ast.Call) and getattr(x.func, "attr", "") in ("request_rebuild", "rebuild_report"):
                    how = [ast.unparse(k.value) for k in x.keywords if k.arg == "rules"]
                    self.assertLessEqual(len(x.args), 2)          # (never by its place, where nobody sees it)
                    said |= {(fn.name, h) for h in how}
        self.assertEqual(said, {("_load_ledger_cache", "True"), ("do_run", "write"), ("_rules_catch_up", "True"), ("_enter_by_rules", "True"), ("rule_keep", "True"), ("rule_back", "True"),
                                ("rule_change", "True"), ("_route", "mac"), ("rebuild_report", "rules")})


class Service(T._AppBase):
    """The way through the service: proposed, confirmed, entered in MoneyMoney (a stand-in), seen, taken back."""
    CAT = "Vermietung / Parkweg / Hausgeld"

    def ready(self, n=2):
        self.login(); self.run_and_wait()
        self.shop = sorted((t for t in self.app.ledger.txs if t.name == "Baumarkt"), key=lambda t: t.id)
        self.assertGreater(len(self.shop), 5)
        code, r = self.call("/api/categories/assign", {"ids": [t.id for t in self.shop[:n]], "category": self.CAT})
        self.assertEqual((code, r["mm"]["written"]), (200, n), r)
        self.settle()

    def settle(self):
        for _ in range(4):
            self.wait_report()
            self.assertTrue(self.app.writing_done())
        self.wait_report()

    def view(self):
        code, r = self.call("/api/categories/proposals")
        self.assertEqual(code, 200)
        return r

    def shown(self):
        """The Baumarkt's bookings as MoneyMoney has them: id -> category."""
        return {t["id"]: t.get("categoryPath") or "" for t in T.MockBridge.state["txs"] if t["name"] == "Baumarkt"}

    def confirm(self):
        p = self.view()["proposals"]
        self.assertEqual([(x["category"], x["auto"]["name"], x["auto"]["areas"], x["auto"]["open"]) for x in p], [(self.CAT, "Baumarkt", ["Privat"], len(self.shop) - 2)])
        self.assertEqual([x["name"] for x in p[0]["auto"]["rows"]], ["Baumarkt"] * (len(self.shop) - 2))
        self.assertNotIn("mine", p[0])
        code, r = self.call("/api/categories/rules", {"add": p[0]["key"], "sig": p[0]["auto"]["sig"]})
        self.assertEqual(code, 200, r)
        self.settle()
        return r["id"]

    def refused(self, *bodies):
        for body in bodies:
            code, r = self.call("/api/categories/rules", body)
            self.assertEqual((code, r.get("error")), (400, service.tr("s_kr_geaendert")), body)

    def in_mm(self, tid, cat):
        """You set it in MoneyMoney itself ('' none), and Kontor reads everything anew."""
        for t in T.MockBridge.state["txs"]:
            if t["id"] == tid:
                t["category"], t["categoryPath"] = cat.split("\\")[-1], cat

    def read_anew(self):
        self.app.refresh_ledger(full=True); self.app.request_rebuild("all read anew"); self.settle()

    def by_rules(self):
        """How many of the Baumarkt's bookings have the category in MoneyMoney."""
        return sum(1 for c in self.shown().values() if c == self.CAT.replace(" / ", "\\"))

    def transfer(self, amount=500.0):
        """A transfer between two private accounts that looks like the Baumarkt's bookings; its own side."""
        a, b = F.tx("priv.giro", T.TODAY, -amount, "Baumarkt", "Umbuchung", ""), F.tx("priv.immo", T.TODAY, amount, "Baumarkt", "Umbuchung", "")
        T.MockBridge.state["txs"] += [a, b]
        return a["id"]

    def new_booking(self, name="Baumarkt", amount=-31.0, day=None):
        t = F.tx("priv.giro", day or T.TODAY, amount, name, "Farbe", "")
        T.MockBridge.state["txs"].append(t)
        return t["id"]

    def test_confirmed_once_it_enters_by_itself_and_everything_can_be_taken_back(self):
        self.ready()
        self.assertEqual(self.view()["rules"], [])
        before = {t["id"]: t.get("categoryPath") for t in T.MockBridge.state["txs"] if t["name"] != "Baumarkt"}
        rid = self.confirm()
        self.assertEqual(set(self.shown().values()), {self.CAT.replace(" / ", "\\")})
        self.assertNotIn(mm_categories.TRIED_KEY, self.store.load("state.json", {}))          # (kept beforehand, answered)
        self.assertEqual({t["id"]: t.get("categoryPath") for t in T.MockBridge.state["txs"] if t["name"] != "Baumarkt"}, before)       # nothing else
        v = self.view()
        self.assertEqual(v["proposals"], [])                 # the rule says it already
        r = v["rules"][0]
        self.assertEqual((r["id"], r["on"], r["rest"], r["entered"], r["waiting"], r["open"], r["hits"]), (rid, True, "", len(self.shop) - 2, 0, 0, len(self.shop)))
        # a new booking: entered with the next sync, nobody clicks
        new = self.new_booking()
        self.run_and_wait(); self.settle()
        self.assertEqual(self.shown()[new], self.CAT.replace(" / ", "\\"))
        w = self.call("/api/categories/written")[1]
        mine = [x for x in w["items"] if x["rule"] == rid]
        self.assertEqual((len(mine), w["rules"], {x["old"] for x in mine}), (len(self.shop) - 1, {rid: "Baumarkt"}, {""}))
        # taken back: empty again, and no rule enters it anew
        code, r = self.call("/api/categories/undo", {"ids": [new]})
        self.assertEqual((code, r["undone"]), (200, 1), r)
        self.settle(); self.run_and_wait(); self.settle()
        self.assertIn(self.shown()[new], ("", "Unkategorisiert"))
        self.assertEqual(self.view()["rules"][0]["open"], 0)
        # emptied in MoneyMoney itself: left as you left it
        other = self.shop[3].id
        for t in T.MockBridge.state["txs"]:
            if t["id"] == other:
                t["category"] = t["categoryPath"] = ""
        self.app.refresh_ledger(full=True); self.app.request_rebuild("all read anew"); self.settle()
        self.assertEqual(([C.mm_of(t) for t in self.app.ledger.txs if t.id == other], self.shown()[other]), ([""], ""))
        # removed: what it entered stays, nothing new is entered
        self.assertEqual(self.call("/api/categories/rules", {"id": rid, "remove": True})[0], 200)
        late = self.new_booking(amount=-12.5)
        self.run_and_wait(); self.settle()
        self.assertEqual((self.view()["rules"], self.shown()[late], self.shown()[self.shop[4].id]), ([], "", self.CAT.replace(" / ", "\\")))

    def test_off_resting_and_going_on(self):
        self.ready()
        rid = self.confirm()
        self.assertEqual(self.call("/api/categories/rules", {"id": rid, "on": False})[0], 200)
        a = self.new_booking(amount=-20.0)
        self.run_and_wait(); self.settle()
        self.assertEqual((self.shown()[a], self.view()["rules"][0]["on"]), ("", False))
        v = self.view()["rules"][0]                          # (what it would enter once it is on again: shown)
        self.assertEqual((v["open"], [x["id"] for x in v["rows"]]), (1, [a]))
        # you give that one another category: on again, the rule rests -- and says so
        code, r = self.call("/api/categories/assign", {"ids": [a], "category": "Wohnen / Miete"})
        self.assertEqual((code, r["mm"]["written"]), (200, 1))
        self.settle()
        self.refused({"id": rid, "on": True}, {"id": rid, "on": True, "sig": v["sig"]})          # (another page than the one now)
        self.assertEqual(self.call("/api/categories/rules", {"id": rid, "on": True, "sig": self.view()["rules"][0]["sig"]})[0], 200)
        b = self.new_booking(amount=-21.0)
        self.run_and_wait(); self.settle()
        v = self.view()["rules"][0]
        self.assertEqual((v["rest"], v["clash"], [x["id"] for x in v["other"]], [x["id"] for x in v["rows"]], self.shown()[b]), ("clash", 1, [a], [b], ""))
        self.assertEqual(self.call("/api/status")[1]["category_rules_rest"], 1)
        self.refused({"id": rid, "go_on": True}, {"id": rid, "go_on": True, "sig": "0" * 12})
        self.assertEqual(self.call("/api/categories/rules", {"id": rid, "go_on": True, "sig": v["sig"]})[1]["entered"], 1)
        self.settle()
        self.assertEqual((self.shown()[b], self.shown()[a]), (self.CAT.replace(" / ", "\\"), "Wohnen\\Miete"))
        self.assertEqual(self.call("/api/status")[1]["category_rules_rest"], 0)

    def test_a_backup_brings_rules_switched_off(self):
        self.ready()
        rid = self.confirm()
        backup = service.backup_decrypt(self.call("/api/backup", {"password": "sicherung-123"})[1], "sicherung-123")
        self.assertEqual(self.call("/api/categories/rules", {"id": rid, "remove": True})[0], 200)
        new = self.new_booking(amount=-44.0)
        self.assertIn(service.tr("s_teil_kategorien"), service.restore_backup(self.app, backup, with_receipts=False))
        self.settle(); self.run_and_wait(); self.settle()
        self.assertEqual(([(r["id"], r["on"]) for r in self.view()["rules"]], self.shown()[new]), ([(rid, False)], ""))

    def test_a_transfer_that_just_came_is_none_of_theirs(self):
        """The sync ends while the report of the state before is still being made: which of the new bookings are transfers says only the
        next report -- until then no rule runs, not even at a click."""
        self.ready()
        rid, app = self.confirm(), self.app
        i, inside, gate, real = self.transfer(), threading.Event(), threading.Event(), service.build_report

        def slow(*a, **k):
            r = real(*a, **k)
            if not gate.is_set():
                inside.set(); gate.wait(30)
            return r
        service.build_report = slow
        self.addCleanup(setattr, service, "build_report", real)
        app.request_rebuild("a setting changed")
        self.assertTrue(inside.wait(30))
        app.do_run(False, True, full=True)
        self.assertIn(i, {t.id for t in app.ledger.txs})
        self.assertEqual(app.apply_rules(), 0)
        gate.set(); self.settle()
        self.assertEqual((i in C.paired(app.ledger), self.shown()[i], self.view()["rules"][0]["open"], self.view()["rules"][0]["id"]), (True, "", 0, rid))
        # the new state is there, its report not even asked for: the same
        due, j, ask = self.new_booking(amount=-23.0), self.transfer(700.0), app.request_rebuild
        app.request_rebuild = lambda *a, **k: None
        app.do_run(False, True, full=True)
        self.assertEqual((app.apply_rules(), app._apply_rules(), app._apply_rules(after_report=True), app.rules_due), (0, None, None, True))
        app.request_rebuild = ask
        app.request_rebuild("after it", rules=True); self.settle()
        self.assertEqual((self.shown()[j], j in C.paired(app.ledger), self.shown()[due]), ("", True, self.CAT.replace(" / ", "\\")))
        # another report is on its way (an area changed, a category that breaks a pair): it waits for that one
        self.new_booking(amount=-24.0)
        app.request_rebuild = lambda *a, **k: None
        app.do_run(False, True, full=True)
        app._rules_ready = (app.ledger, app.area_of(app.ledger, app.config))
        app.request_rebuild = ask
        for pending, running in ((True, False), (False, True), (True, True)):
            app.rebuild_pending, app.rebuild_running = pending, running
            self.assertEqual((app._apply_rules(), app._apply_rules(after_report=True) if pending else None), (None, None))
        app.rebuild_pending = app.rebuild_running = False
        areas, app._rules_ready = app._rules_ready[1], (app.ledger, {})
        self.assertEqual((app._apply_rules(), app.rules_due), (None, True))          # (the accounts' areas are others than in that report)
        app._rules_ready = (app.ledger, areas)
        self.assertEqual(app.apply_rules(), 1)
        self.settle()

    def test_what_you_emptied_or_left_empty_stays_empty(self):
        self.ready()
        rid, (hand, other) = self.confirm(), [t.id for t in self.shop[:2]]
        self.in_mm(hand, ""); self.read_anew()               # one you assigned by hand
        self.assertEqual(self.shown()[hand], "")
        # an exception of the rule, emptied later
        self.in_mm(other, "Wohnen\\Miete"); self.read_anew()
        v = self.view()["rules"][0]
        self.assertEqual((v["rest"], self.call("/api/categories/rules", {"id": rid, "go_on": True, "sig": v["sig"]})[0]), ("clash", 200))
        self.settle(); self.in_mm(other, ""); self.read_anew()
        self.assertEqual((self.shown()[other], self.view()["rules"][0]["rest"]), ("", ""))
        # a conflict: MoneyMoney's (none) counts
        new = self.new_booking(amount=-55.0)
        self.in_mm(new, "Wohnen\\Miete"); self.read_anew()
        self.call("/api/categories/rules", {"id": rid, "go_on": True, "sig": self.view()["rules"][0]["sig"]}); self.settle()
        real, self.app.bridge_factory = self.app.bridge_factory, self.closed
        self.assertEqual(self.call("/api/categories/assign", {"ids": [new], "category": "Einnahmen / Gehalt", "mode": "overwrite", "background": True})[0], 200)
        self.wait_report(); self.in_mm(new, ""); self.app.bridge_factory = real
        self.run_and_wait(); self.settle()
        self.assertEqual([x["id"] for x in self.call("/api/categories/conflicts")[1]["items"]], [new])
        self.assertEqual(self.call("/api/categories/conflicts", {"ids": [new], "take": "mm"})[1]["kept"], 1)
        self.app.request_rebuild("solved"); self.settle()
        self.assertEqual((self.shown()[new], self.view()["rules"][0]["open"]), ("", 0))

    def test_the_cards_entries_taken_back_are_none_of_theirs(self):
        self.login(); self.run_and_wait()
        self.shop = sorted((t for t in self.app.ledger.txs if t.name == "Baumarkt"), key=lambda t: t.id)
        real, self.app.bridge_factory = self.app.bridge_factory, self.closed
        ids = [t.id for t in self.shop[:3]]
        service.assistant_assign_categories(self.app, ids, self.CAT, True); self.wait_report()
        p = self.view()["proposals"][0]
        self.assertEqual(self.call("/api/categories/rules", {"add": p["key"], "sig": p["auto"]["sig"]})[0], 200); self.wait_report()
        self.assertEqual(sorted(service.unassign_categories(self.app, ids, self.CAT, True)["dropped"]), ids)
        self.app.bridge_factory = real
        self.run_and_wait(); self.settle()
        self.assertEqual(({self.shown()[i] for i in ids}, self.by_rules()), ({""}, len(self.shop) - 3))

    def test_taken_back_or_left_empty_before_there_was_a_rule(self):
        """The card's entries taken back and a conflict solved with MoneyMoney's (none) -- then a rule: it does not offer them, nor enters."""
        self.ready()
        real, self.app.bridge_factory = self.app.bridge_factory, self.closed
        back, left = [t.id for t in self.shop[3:5]], self.shop[6].id
        self.in_mm(left, "Wohnen\\Miete"); self.app.bridge_factory = real; self.read_anew(); self.app.bridge_factory = self.closed
        self.assertEqual(self.call("/api/categories/assign", {"ids": [left], "category": self.CAT, "mode": "overwrite", "background": True})[0], 200)
        service.assistant_assign_categories(self.app, back, self.CAT, True); self.wait_report()
        self.assertEqual(sorted(service.unassign_categories(self.app, back, self.CAT, True)["dropped"]), back)
        self.in_mm(left, ""); self.app.bridge_factory = real
        self.run_and_wait(); self.settle()
        self.assertEqual(self.call("/api/categories/conflicts", {"ids": [left], "take": "mm"})[1]["kept"], 1)
        self.read_anew()
        p = self.view()["proposals"][0]
        self.assertEqual((p["auto"]["open"], {x["id"] for x in p["auto"]["rows"]} & {left, *back}), (len(self.shop) - 5, set()))
        self.assertEqual(self.call("/api/categories/rules", {"add": p["key"], "sig": p["auto"]["sig"]})[1]["entered"], len(self.shop) - 5)
        self.settle()
        self.assertEqual({self.shown()[i] for i in (left, *back)}, {""})

    def test_off_while_it_writes_stops_it(self):
        """Switched off at the second one: that one may still get there, nothing after it -- also where MoneyMoney stops answering then."""
        for fails in (False, True):
            with self.subTest(fails=fails):
                self.ready() if not fails else None
                bridge, real, n, app = T.MockBridge, T.MockBridge.set_transaction, [0], self.app
                if fails:                                    # (once more, from the start: the rule and what it entered gone)
                    self.assertEqual(self.call("/api/categories/rules", {"id": R.listed(C.load(app.store))[0]["id"], "remove": True})[0], 200)
                    self.assertEqual(self.by_rules(), 4); self.settle()

                def off(b, tx_id, category=None):
                    n[0] += 1
                    if n[0] == 2:
                        app.rule_change({"id": R.listed(C.load(app.store))[0]["id"], "on": False})
                        if fails:
                            raise MoneyMoneyTimeout("a dialog is open")
                    return real(b, tx_id, category)
                bridge.set_transaction = off
                try:
                    p = self.view()["proposals"][0]
                    self.assertEqual(self.call("/api/categories/rules", {"add": p["key"], "sig": p["auto"]["sig"]})[0], 200)
                    self.settle()
                finally:
                    bridge.set_transaction = real
                kat = C.load(app.store)
                self.assertEqual((n[0], self.by_rules(), [z for z in kat["assignment"].values() if z.get("r")], R.listed(kat)[0]["on"]), (2, 5 if fails else 4, [], False))
                self.run_and_wait(); self.settle()
                self.assertEqual(self.by_rules(), 5 if fails else 4)
                self.assertGreater(self.view()["rules"][0]["open"], 3)          # (what it would enter once it is on again)

    def test_kontor_stops_in_the_middle_and_nothing_is_lost_from_the_list(self):
        """Kontor killed while it writes a rule's: what is in MoneyMoney by then stands under Eingetragen with the rule at the next start."""
        self.ready()
        bridge, real, n, app = T.MockBridge, T.MockBridge.set_transaction, [0], self.app
        keep, dead = app.log_categories, [True]

        def die(b, tx_id, category=None):
            n[0] += 1
            if n[0] == 11:
                raise SystemExit
            return real(b, tx_id, category)
        app.log_categories = lambda ws: (_ for _ in ()).throw(SystemExit()) if dead[0] and n[0] >= 11 else keep(ws)
        bridge.set_transaction = die
        self.addCleanup(setattr, bridge, "set_transaction", real)
        p = self.view()["proposals"][0]
        app.write_waiting = lambda: None                     # (written here, in this thread: what kills it is caught)
        self.assertEqual(self.call("/api/categories/rules", {"add": p["key"], "sig": p["auto"]["sig"]})[0], 200)
        with self.assertRaises(SystemExit):
            app.flush_pending_categories()
        self.assertEqual((self.by_rules(), len([x for x in app.categories_written()["items"] if not x["pending"]])), (12, 2))
        dead[0], bridge.set_transaction = False, real
        after = service.App(self.store, self.dir, bridge_factory=bridge)
        after.do_run(False, True, full=True)
        with after.rebuild_cv:
            after.rebuild_cv.wait_for(lambda: not after.rebuild_running and not after.rebuild_pending, timeout=60)
        self.assertTrue(after.writing_done())
        items = after.categories_written()["items"]
        self.assertEqual((self.by_rules(), sum(1 for x in items if x["rule"]), sum(1 for x in items if not x["rule"])), (len(self.shop), len(self.shop) - 2, 2))
        self.assertNotIn(mm_categories.TRIED_KEY, self.store.load("state.json", {}))

    def test_the_click_confirms_what_was_shown(self):
        """A proposal that grew since the page showed it, and a rule that would enter more by now: refused, shown again."""
        self.login(); self.run_and_wait()

        def mk(acc, name, amount):
            t = F.tx(acc, T.TODAY, amount, name, "Rechnung", "", IBAN)
            T.MockBridge.state["txs"].append(t)
            return t["id"]
        a, b = mk("priv.giro", "Funknetz Festnetz", -40.0), mk("priv.giro", "Funknetz Festnetz", -41.0)
        c, d, e = mk("ga.kk", "Funknetz Mobil", -60.0), mk("ga.kk", "Funknetz Mobil", -61.0), mk("priv.giro", "Funknetz Mobil", -62.0)
        self.run_and_wait()
        self.call("/api/categories/assign", {"ids": [a, b], "category": "Wohnen / Miete"}); self.settle()
        p = self.view()["proposals"][0]
        self.assertEqual((p["auto"]["name"], p["auto"]["areas"], p["auto"]["open"]), ("Funknetz Festnetz", ["Privat"], 0))
        self.call("/api/categories/assign", {"ids": [c], "category": "Wohnen / Miete"}); self.settle()          # (on the iPhone, say)
        self.refused({"add": p["key"], "sig": p["auto"]["sig"]})
        self.assertEqual(self.view()["rules"], [])
        p = self.view()["proposals"][0]
        self.assertEqual((p["auto"]["name"], p["auto"]["open"], {x["id"] for x in p["auto"]["rows"]}), ("Funknetz", 2, {d, e}))
        self.assertEqual(self.call("/api/categories/rules", {"add": p["key"], "sig": p["auto"]["sig"]})[1]["entered"], 2)
        self.settle()

    def test_a_test_run_from_another_device_writes_nothing(self):
        self.ready(); self.confirm()
        i = self.new_booking(amount=-77.0)
        self.app.do_run(True, True, write=False); self.settle()
        self.assertEqual((self.shown()[i], self.view()["rules"][0]["open"]), ("", 1))
        self.app.rebuild_report(wait=True, grund="from there", rules=False); self.settle()
        self.assertEqual(self.shown()[i], "")
        self.app.rebuild_report(wait=True, grund="whoever asks"); self.settle()          # (nobody says that rules may run: they do not)
        self.assertEqual((self.shown()[i], self.app.rules_due), ("", True))
        # (whether one rests is said all the same, at once)
        self.assertEqual(self.app._rules_rest, 0)
        service.assign_categories(self.app, [i], "Wohnen / Miete"); self.settle()
        self.assertEqual(self.app._rules_rest, 1)
        self.assertEqual(self.call("/api/categories/undo", {"ids": [i], "wait": True})[0], 200); self.settle()
        self.assertEqual(self.app._rules_rest, 0); self.assertIn(self.shown()[i], ("", "Unkategorisiert"))
        i = self.new_booking(amount=-77.5)
        self.app.do_run(True, True, write=False); self.settle()
        self.assertEqual((self.shown()[i], self.app.rules_due), ("", True))
        # ... the next sync at the Mac does, though it finds nothing new in MoneyMoney
        self.assertEqual(self.app.do_run(None, False)["status"], "unchanged"); self.settle()
        self.assertEqual((self.shown()[i], self.app.rules_due), (self.CAT.replace(" / ", "\\"), False))
        # nothing due: such a sync asks for no report
        self.run_and_wait(); self.settle()
        asked, ask = [], self.app.request_rebuild
        self.app.request_rebuild = lambda *a, **k: asked.append(a) or ask(*a, **k)
        self.assertEqual((self.app.do_run(None, False)["status"], asked), ("unchanged", []))
        # a report whose rules may run, and right after it one whose may not: they still get their turn
        self.app.request_rebuild = ask
        j, real = self.new_booking(amount=-78.0), self.app._apply_rules

        def another(after_report=False):
            self.app._apply_rules = real
            ask("from there")
            return real(after_report)
        self.app._apply_rules = another
        self.app.do_run(True, True); self.settle()
        self.assertEqual(self.shown()[j], self.CAT.replace(" / ", "\\"))

    def test_what_fails_is_tried_again_and_never_fails_the_sync(self):
        self.ready(); self.confirm(); app, save = self.app, C.save
        i = self.new_booking(amount=-79.0)
        app.do_run(True, True, write=False); self.settle()
        self.assertEqual((self.shown()[i], app.rules_due), ("", True))

        def full(*a, **k):
            raise OSError(28, "No space left on device")
        self.addCleanup(setattr, C, "save", save)
        C.save = full
        with self.assertLogs("kontor", "ERROR"):
            self.assertEqual(app.do_run(None, False)["status"], "unchanged")          # (the sync itself went well)
        self.assertEqual((self.shown()[i], app.rules_due), ("", True))
        C.save = save
        self.assertEqual(app.do_run(None, False)["status"], "unchanged"); self.settle()
        self.assertEqual(self.shown()[i], self.CAT.replace(" / ", "\\"))

    def test_nothing_to_do_asks_for_no_report(self):
        """No rule, or MoneyMoney named no category at all: a sync that found nothing new builds no report for them."""
        self.login(); self.run_and_wait(); self.settle(); app, asked = self.app, []
        app.do_run(True, False); self.settle()
        real, raw = app.request_rebuild, app.categories_raw
        app.request_rebuild = lambda *a, **k: asked.append(a) or real(*a, **k)
        app.categories_raw, app.rules_due = [], True
        app.do_run(None, False)
        self.assertEqual((asked, app.rules_due), ([], False))
        app.categories_raw = raw; app.request_rebuild = real
        self.shop = sorted((t for t in app.ledger.txs if t.name == "Baumarkt"), key=lambda t: t.id)
        ids = [t.id for t in self.shop]
        got = app.rule_for(ids, self.CAT); service.assistant_assign_categories(app, ids, self.CAT, True); app.rule_keep(got["rule"]); self.settle()
        app.do_run(True, False); self.settle()
        app.request_rebuild = lambda *a, **k: asked.append(a) or real(*a, **k)
        app.categories_raw, app.rules_due, asked[:] = [], True, []
        take, app.take_categories = app.take_categories, lambda cats, read=None: None
        self.addCleanup(setattr, app, "take_categories", take)
        app.do_run(None, False)
        self.assertEqual((asked, app.rules_due), ([], True))

    def test_the_card_makes_no_rule_against_one_of_yours(self):
        """A rule of yours wants them elsewhere: with a second one neither would enter anything -- so there is none, said as it is."""
        self.login(); self.run_and_wait(); app = self.app
        ids = [self.new_booking("Kiosk Muster", -5.0 - k) for k in range(2)]; self.run_and_wait(); self.settle()
        got = app.rule_for(ids, self.CAT); service.assistant_assign_categories(app, ids, self.CAT, True); app.rule_keep(got["rule"]); self.settle()
        self.assertEqual(self.call("/api/categories/undo", {"ids": ids, "wait": True})[0], 200); self.settle(); self.run_and_wait(); self.settle()
        self.assertEqual({C.mm_of(t) for t in app.ledger.txs if t.id in ids}, {""})
        self.assertEqual(app.rule_for(ids, "Einnahmen / Gehalt"), {"why": "against"})
        rid = self.view()["rules"][0]["id"]
        self.assertEqual(self.call("/api/categories/rules", {"id": rid, "on": False})[0], 200); self.settle()
        self.assertIn("rule", app.rule_for(ids, "Einnahmen / Gehalt"))          # (off, it wants nothing any more)

    def test_a_card_whose_rule_would_enter_more_by_now_makes_none(self):
        """Between the card and the click a booking more, or one with another category: neither was on the card -- the categories are
        entered, there is no rule."""
        for cat in ("", "Wohnen\\Miete"):
            with self.subTest(cat=cat):
                self.setUp() if cat else None
                self.login(); self.run_and_wait(); app = self.app
                ids = sorted(t.id for t in app.ledger.txs if t.name == "Baumarkt")
                got = app.rule_for(ids[:3], self.CAT)
                self.assertEqual({m["id"] for m in got["more"]} | set(ids[:3]), set(ids))
                late = self.new_booking(amount=-444.0)
                self.in_mm(late, cat) if cat else None
                self.run_and_wait(); self.settle()
                self.assertEqual(len(service.assistant_assign_categories(app, ids, self.CAT, True)["done"]), len(ids))
                with self.assertRaises(ValueError) as e:
                    app.rule_keep(got["rule"])
                self.assertIn("Keine Regel angelegt", str(e.exception)); self.settle()
                self.assertEqual((self.view()["rules"], self.shown()[late]), ([], cat))
                self.tearDown() if not cat else None

    def test_a_widened_rule_taken_back(self):
        """The card widens a rule of yours to another area; taken back, what it set waiting there is dropped. One you confirmed on the
        page for more areas since is yours and stays."""
        self.ready(); rid = self.confirm(); app = self.app
        there = [F.tx("ga.kk", T.TODAY, -90.0 - k, "Baumarkt", "Farbe", "") for k in range(3)]
        T.MockBridge.state["txs"] += there
        self.run_and_wait(); self.settle()
        ids = [t["id"] for t in there]
        self.assertEqual([self.shown()[i] for i in ids], ["", "", ""])
        got = app.rule_for(ids, self.CAT)
        done = service.assistant_assign_categories(app, ids, self.CAT, True)["done"]
        was = app.rule_keep(got["rule"]); self.settle()
        self.assertEqual((was["id"], len(R.listed(C.load(app.store))[0]["areas"])), (rid, 2))
        late = F.tx("ga.kk", T.TODAY, -99.0, "Baumarkt", "Farbe", ""); T.MockBridge.state["txs"].append(late)
        real, set_it = app.bridge_factory, T.MockBridge.set_transaction

        def busy(b, *a, **k):
            raise MoneyMoneyTimeout("a dialog is open")
        T.MockBridge.set_transaction = busy
        self.addCleanup(setattr, T.MockBridge, "set_transaction", set_it)
        app.do_run(True, True); self.settle()
        self.assertEqual(C.load(app.store)["assignment"][str(late["id"])]["r"], rid)
        app.rule_back(was); self.settle()
        self.assertEqual(([(r["id"], r["on"], len(r["areas"])) for r in R.listed(C.load(app.store))], C.load(app.store)["assignment"].get(str(late["id"]))), ([(rid, True, 1)], None))
        T.MockBridge.set_transaction, app.bridge_factory = set_it, real
        self.run_and_wait(); self.settle()
        self.assertEqual((self.shown()[late["id"]], len(done)), ("", 3))

    def test_your_own_choice_goes_before_what_a_rule_still_writes(self):
        """Switched off while it writes, and what is still open there assigned otherwise: nothing of the rule gets there any more."""
        self.ready(); bridge, real, n, app, late = T.MockBridge, T.MockBridge.set_transaction, [0], self.app, []

        def meanwhile(b, tx_id, category=None):
            n[0] += 1
            if n[0] == 2:
                app.rule_change({"id": R.listed(C.load(app.store))[0]["id"], "on": False})
                late.extend([t.id for t in self.shop if t.id != tx_id and not self.shown().get(t.id)][:2])
                with C.LOCK:
                    kat = C.load(app.store)
                    self.assertEqual(C.set_waiting(kat, late, "Wohnen / Miete", only_empty=True, by_id={t.id: t for t in app.ledger.txs}), 2)
                    C.save(app.store, kat)
            return real(b, tx_id, category)
        bridge.set_transaction = meanwhile
        try:
            p = self.view()["proposals"][0]
            self.assertEqual(self.call("/api/categories/rules", {"add": p["key"], "sig": p["auto"]["sig"]})[0], 200)
            self.settle()
        finally:
            bridge.set_transaction = real
        self.assertEqual(len(late), 2)
        self.assertEqual([w for b in bridge.instances for w in b.written if w[0] == "set" and w[1] in late and w[2] != "Wohnen\\Miete"], [])
        self.run_and_wait(); self.settle()
        self.assertEqual({self.shown()[i] for i in late}, {"Wohnen\\Miete"})

    def test_a_backup_without_the_rule_takes_what_waits_along(self):
        self.ready()
        backup = service.backup_decrypt(self.call("/api/backup", {"password": "sicherung-123"})[1], "sicherung-123")
        real, self.app.bridge_factory = self.app.bridge_factory, self.closed
        self.confirm_waiting()
        service.restore_backup(self.app, backup, with_receipts=False); self.wait_report()
        self.app.bridge_factory = real
        self.run_and_wait(); self.settle()
        self.assertEqual((self.view()["rules"], self.by_rules()), ([], 2))

    def test_a_backup_that_moves_accounts_into_its_area_switches_a_rule_off(self):
        self.ready(); rid = self.confirm()
        backup = service.backup_decrypt(self.call("/api/backup", {"password": "sicherung-123"})[1], "sicherung-123")
        there = F.tx("gb.kk", T.TODAY, -88.0, "Baumarkt", "Farbe", "")
        T.MockBridge.state["txs"].append(there)
        self.run_and_wait(); self.settle()
        self.assertEqual(self.shown()[there["id"]], "")
        service.restore_backup(self.app, copy.deepcopy(backup), with_receipts=False); self.app.request_rebuild("backup", rules=True); self.settle()
        self.assertEqual([(r["id"], r["on"]) for r in self.view()["rules"]], [(rid, True)])          # (its own: goes on)
        before = copy.deepcopy(backup["config"])
        areas = {a["name"]: a for a in backup["config"]["areas"]}
        areas["Privat"]["accounts"] += areas["Beta GbR"]["accounts"]
        areas["Beta GbR"]["accounts"] = []
        whole = copy.deepcopy(backup)
        for alone in (False, True):                          # (the settings alone move them just as well)
            with self.subTest(alone=alone):
                if alone:
                    service.restore_backup(self.app, dict(whole, config=before), with_receipts=False); self.run_and_wait(); self.settle()
                    v = self.view()["rules"][0]
                    self.assertEqual(self.call("/api/categories/rules", {"id": rid, "on": True, "sig": v["sig"]})[0], 200); self.settle()
                    backup = {k: v for k, v in whole.items() if k != "categories"}
                service.restore_backup(self.app, copy.deepcopy(backup), with_receipts=False); self.app.request_rebuild("backup", rules=True); self.settle()
                self.run_and_wait(); self.settle()
                self.assertEqual(([(r["id"], r["on"]) for r in self.view()["rules"]], self.shown()[there["id"]]), ([(rid, False)], ""))
                self.assertIn(there["accountUuid"], [a.uuid for b in service.bereiche_for(self.app.ledger, self.app.config) if b["name"] == "Privat" for a in b["leaves"]])

    def test_a_settings_package_that_moves_accounts_switches_a_rule_off(self):
        self.ready(); rid = self.confirm()
        there = F.tx("gb.kk", T.TODAY, -88.0, "Baumarkt", "Farbe", ""); T.MockBridge.state["txs"].append(there)
        areas = copy.deepcopy(self.app.config["areas"])
        self.assertEqual(self.call("/api/package/import", {"package": {"kontor_package": 1, "name": "x", "config": {"areas": areas}}, "anyway": True})[0], 200)
        self.run_and_wait(); self.settle()
        self.assertEqual([(r["id"], r["on"]) for r in self.view()["rules"]], [(rid, True)])          # (the same accounts: goes on)
        by = {a["name"]: a for a in areas}
        by["Privat"]["accounts"] += by["Beta GbR"]["accounts"]; by["Beta GbR"]["accounts"] = []
        code, r = self.call("/api/package/import", {"package": {"kontor_package": 1, "name": "x", "config": {"areas": areas}}, "anyway": True})
        self.assertEqual((code, r.get("ok")), (200, True), r)
        self.app.request_rebuild("package", rules=True); self.settle(); self.run_and_wait(); self.settle()
        self.assertEqual(([(r["id"], r["on"]) for r in self.view()["rules"]], self.shown()[there["id"]]), ([(rid, False)], ""))
        self.assertIn(there["accountUuid"], [a.uuid for b in service.bereiche_for(self.app.ledger, self.app.config) if b["name"] == "Privat" for a in b["leaves"]])

    def test_the_list_of_one_rule_has_all_of_it(self):
        self.ready(); rid = self.confirm()
        w = self.call("/api/categories/written")[1]
        one = self.call("/api/categories/written?rule=" + rid)[1]
        self.assertEqual((one["total"], {x["rule"] for x in one["items"]}, w["total"]), (len(self.shop) - 2, {rid}, len(self.shop)))
        self.assertEqual(self.call("/api/categories/written?rule=" + "0" * 12)[1]["items"], [])

    def test_moneymoney_closed_it_waits_and_never_overwrites(self):
        self.ready()
        real, self.app.bridge_factory = self.app.bridge_factory, self.closed
        rid = self.confirm_waiting()
        self.assertEqual(self.shown()[self.shop[5].id], "")
        self.assertEqual(self.view()["rules"][0]["waiting"], len(self.shop) - 2)
        # meanwhile another category set there by hand: it stays, the rule's is dropped
        for t in T.MockBridge.state["txs"]:
            if t["id"] == self.shop[5].id:
                t["category"], t["categoryPath"] = "Miete", "Wohnen\\Miete"
        # one withdrawn by you while it waits: never again
        self.call("/api/categories/undo", {"withdraw": [self.shop[4].id]})
        self.app.bridge_factory = real
        self.run_and_wait(); self.settle()
        got = self.shown()
        self.assertEqual((got[self.shop[5].id], got[self.shop[4].id]), ("Wohnen\\Miete", ""))
        self.assertEqual(sum(1 for c in got.values() if c == self.CAT.replace(" / ", "\\")), len(self.shop) - 2)
        self.assertEqual(self.view()["rules"][0]["rest"], "clash")          # (you decided otherwise there)
        self.assertEqual(self.call("/api/categories/conflicts")[1]["total"], 0)
        self.assertTrue(rid)

    @staticmethod
    def closed(dry=True):
        raise MoneyMoneyNotRunning("closed")

    def confirm_waiting(self):
        p = self.view()["proposals"][0]
        code, r = self.call("/api/categories/rules", {"add": p["key"], "sig": p["auto"]["sig"]})
        self.assertEqual((code, r["entered"]), (200, len(self.shop) - 2), r)
        self.wait_report()
        return r["id"]

    def test_only_kontors_own_proposals_and_only_who_may_change(self):
        self.ready()
        p = self.view()["proposals"][0]
        for body in ({"add": "Wohnen / Miete|name:\"*\""}, {"add": {"p": {}}}, {"add": p["key"] + "x"}, {"add": p["key"]}, {"add": p["key"], "sig": "0" * 12}, {"id": "a" * 12, "on": True}, {"id": "a" * 12, "remove": True},
                     {"id": "a" * 12, "go_on": True}, {}, {"id": None}, {"on": "ja"}):
            code, r = self.call("/api/categories/rules", body)
            self.assertEqual((code, bool(r.get("error"))), (400, True), (body, r))
        self.assertEqual(self.view()["rules"], [])
        # a rule whose text the page sends along: only the key counts
        code, r = self.call("/api/categories/rules", {"add": p["key"], "sig": p["auto"]["sig"], "p": {"name": "Arbeitgeber"}, "category": "Wohnen / Miete"})
        self.assertEqual(code, 200)
        self.settle()
        v = self.view()["rules"][0]
        self.assertEqual((v["name"], v["category"]), ("Baumarkt", self.CAT))
        # its category renamed in MoneyMoney: followed; deleted: it rests
        T.MockBridge.CATS = [(("Instandhaltung" if n == "Hausgeld" else n), i, g, x) for n, i, g, x in T.MockBridge.CATS]
        self.addCleanup(setattr, T.MockBridge, "CATS", [(("Hausgeld" if n == "Instandhaltung" else n), i, g, x) for n, i, g, x in T.MockBridge.CATS])


class RandomWorlds(unittest.TestCase):
    def test_random_worlds_of_rules(self):
        """Made-up counterparties, accounts of two areas, rules made, switched, removed, let go on, entries taken back -- step by step held
        against a plain reckoning: a rule enters only an empty, booked transaction of its areas that fits it, once, and never where
        another rule that runs says otherwise or it rests."""
        for seed in F.fuzz_seeds("Kategorieregeln"):
            with self.subTest(seed=seed):
                self.world(random.Random("category rules %d" % seed))

    def world(self, rnd):
        C._TXT.clear()
        parties = [("Kiosk", ""), ("Kiosk am Markt", ""), ("Zum Kiosk", ""), ("Kioskbedarf", ""), ("Bäckerei Ähre", ""), ("Stadtwerke", IBAN), ("Hausverwaltung", IBAN), ("PayPal Europe", "DE02100100100006820102"), ("", "")]
        cats, words = ["Essen", "Wohnen / Strom", "Wohnen / Miete", "Freizeit"], ["miete", "strom", "abschlag", "einkauf", "danke"]
        nr, txs = [0], []

        def some(n):
            for _ in range(n):
                nr[0] += 1
                name, iban = rnd.choice(parties)
                txs.append(tx(nr[0], name + (" %d" % rnd.randint(1, 99) if rnd.random() < 0.3 else ""), rnd.choice((-1, -1, 1)) * rnd.randint(1, 90000) / 100,
                              rnd.choice(cats) if rnd.random() < 0.25 else "", " ".join(rnd.sample(words, 2)), iban, rnd.choice(list(AREA)), booked=rnd.random() < 0.95))
        some(rnd.randint(5, 60))
        d, entered, left = C.empty(), {}, set()              # left: the bookings themselves (not their numbers) that no rule touches (again)
        for _ in range(rnd.randint(3, 14)):
            led = world(txs)
            led._paired = {"privat": set(rnd.sample([t.id for t in txs], min(len(txs), rnd.randint(0, 3))))}
            by = {t.id: t for t in txs}
            step, ids = rnd.random(), [r["id"] for r in R.listed(d)]
            if step < 0.35:
                name, iban = rnd.choice(parties)
                p = R.pattern(dict({"name": name, "more": rnd.random() < 0.5}, **({"iban": iban} if iban and rnd.random() < 0.7 else {}),
                                   **({"purpose": [rnd.choice(words)]} if rnd.random() < 0.4 else {}), **({"sign": rnd.choice((-1, 1))} if rnd.random() < 0.3 else {})))
                if p is not None:
                    R.add(d, {"p": p, "k": rnd.choice(cats), "u": "", "name": name, "areas": rnd.sample(["privat", "gmbh"], rnd.randint(1, 2))})
            elif step < 0.45 and ids:
                R.switch(d, rnd.choice(ids), rnd.random() < 0.5)
            elif step < 0.5 and ids:
                R.remove(d, rnd.choice(ids))
            elif step < 0.6 and ids:
                rid = rnd.choice(ids)
                R.go_on(d, rid, look(d, led)[rid]["clash"])
            elif step < 0.7 and entered:                     # taken back
                i = rnd.choice(sorted(entered))
                if i not in by:
                    continue
                by[i].category_path = by[i].mm_category_path = ""
                R.touch(d, [by[i]])
            elif step < 0.8:
                t = rnd.choice(txs)
                t.category_path = t.mm_category_path = rnd.choice(cats + ["", ""])      # changed in MoneyMoney itself
            elif step < 0.85:                                # its database restored: some have another number
                for t in rnd.sample(txs, min(len(txs), 5)):
                    nr[0] += 1
                    entered.pop(t.id, None)
                    t.id = nr[0]
                C._TXT.clear()
                led = world(txs); led._paired = {}; by = {t.id: t for t in txs}
            else:
                some(rnd.randint(1, 20))
                led = world(txs); led._paired = {}; by = {t.id: t for t in txs}
            usable = set(cats) if rnd.random() < 0.9 else set(cats[:-1])
            now = look(d, led, usable=usable)
            rules = R.listed(d)
            fits = {r["id"]: [t for t in txs if t.booked and t.id > 0 and AREA[t.account_uuid] in r["areas"] and self.plain(r["p"], t)] for r in rules}
            rest = {r["id"]: "gone" if r["k"] not in usable else "clash" if any((t.mm_category_path or t.category_path) not in ("", r["k"]) and t.id not in r["fine"]
                                                                                for t in fits[r["id"]]) else "" for r in rules}
            self.assertEqual({k: (v["hits"], v["rest"]) for k, v in now.items()}, {r["id"]: (len(fits[r["id"]]), rest[r["id"]]) for r in rules})
            want, once = {}, {r["id"]: [] for r in rules}
            for t in txs:
                if t.category_path or id(t) in left or t.id in led._paired.get("privat", ()):
                    continue
                say = [r for r in rules if r["on"] and rest[r["id"]] != "gone" and t in fits[r["id"]]]
                runs = any(not rest[r["id"]] for r in say) and len({r["k"] for r in say}) == 1
                if runs:
                    want[t.id] = say[0]["k"]
                for r in rules:                              # ... and what one would enter once it is switched on or let go on
                    if t in fits[r["id"]] and not runs and {x["k"] for x in say} <= {r["k"]} and rest[r["id"]] == ("clash" if r["on"] else ""):
                        once[r["id"]].append(t.id)
            got = {i: r["k"] for r, its in R.due(d, now) for i in its}
            self.assertEqual(got, want)
            self.assertEqual({r["id"]: sorted(now[r["id"]]["open"]) for r in rules if not r["on"] or rest[r["id"]]}, {r["id"]: sorted(once[r["id"]]) for r in rules if not r["on"] or rest[r["id"]]})
            had = [t for t in txs if t.category_path and any(t in fits[r["id"]] for r in rules)]
            self.assertEqual({i for v in now.values() for i in v["had"]}, {t.id for t in had})
            R.touch(d, had, room=True)
            left |= {id(t) for t in had}
            for r, its in R.due(d, now):                     # entered, as the service does
                C.set_waiting(d, its, r["k"], only_empty=True, by_id=by, rule=r["id"])
                R.touch(d, [by[i] for i in its])
                for i in its:
                    self.assertNotIn(id(by[i]), left, "entered twice")
                    left.add(id(by[i]))
                    entered[i] = r["k"]
                    self.assertEqual(d["assignment"].pop(str(i))["r"], r["id"])
                    by[i].category_path = by[i].mm_category_path = r["k"]
            self.assertEqual(R.due(d, look(d, led, usable=usable)), [])               # at once again: nothing more

    @staticmethod
    def plain(p, t):
        """Does the transaction fit -- reckoned on its own, word by word."""
        fold = lambda s: s.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
        name, want = fold(t.name).split(), fold(p.get("name") or "").split()
        hit = not want or name == want or (" ".join(name) + " ").startswith(" ".join(want) + " ") and bool(p.get("more") or p.get("iban"))
        return hit and (not p.get("iban") or t.counter_iban == p["iban"]) and all(w in fold(t.purpose).split() for w in p.get("purpose") or []) \
            and (not p.get("sign") or (t.amount < 0) == (p["sign"] < 0))


if __name__ == "__main__":
    unittest.main()
