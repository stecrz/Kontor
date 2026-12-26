"""Rules of your own (Kategorisieren -> Regeln, category_rules): what a proposal becomes, what a rule enters and what it never touches --
the rules themselves, the way through the service into a stand-in of MoneyMoney (confirmed, entered, seen, taken back, off, resting)
and random worlds held against a plain reckoning of their own."""
import os
import random
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import program  # noqa: E402,F401
import categorize as C                                       # noqa: E402
import category_rules as R                                   # noqa: E402
import fixtures as F                                         # noqa: E402
import service                                               # noqa: E402
import test_e2e as T                                         # noqa: E402
from mm_bridge import MoneyMoneyNotRunning                   # noqa: E402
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
        self.assertEqual((now[rid]["rest"], now[rid]["clash"], now[rid]["open"], R.due(self.d, now)), ("clash", [2], [], []))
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
        self.assertTrue(R.switch(self.d, rid, False, writing={2}))
        self.assertEqual(sorted(self.d["assignment"]), ["2", "3"])          # (2 is being written right now)
        self.assertEqual(R.due(self.d, look(self.d, led)), [])
        R.switch(self.d, rid, True)
        self.assertEqual(look(self.d, led)[rid]["open"], [1])               # looked at anew
        self.assertTrue(R.remove(self.d, rid))
        self.assertEqual((R.listed(self.d), sorted(self.d["assignment"])), ([], ["3"]))
        for f in (lambda: R.remove(self.d, rid), lambda: R.switch(self.d, rid, True), lambda: R.go_on(self.d, rid, [1])):
            self.assertFalse(f())

    def test_only_what_was_shown_is_confirmed(self):
        """The sign of a proposal: the same for the same, another as soon as it would match or do something else."""
        r = {"id": "0" * 12, "p": R.pattern({"name": "Kiosk"}), "k": "Essen", "u": "u1", "name": "Kiosk", "areas": ["privat"], "made": "", "on": True, "fine": []}
        was = R.sig(r)
        look(self.d, world([tx(1, "Kiosk")]), drafts=[r])
        self.assertEqual((R.sig(r), R.sig(dict(r, id="1" * 12, name="KIOSK", made="x"))), (was, was))
        others = [{"areas": ["gmbh", "privat"]}, {"k": "Freizeit"}, {"u": "u2"}] + [{"p": R.pattern(p)} for p in (
            {"name": "Kiosk", "more": True}, {"name": "Kios"}, {"name": "Kiosk", "sign": -1}, {"name": "Kiosk", "purpose": ["eis"]}, {"name": "Kiosk", "iban": IBAN})]
        self.assertEqual(len({R.sig(dict(r, **o)) for o in others} | {was}), len(others) + 1)

    def test_the_same_rule_is_found_after_it_was_looked_at(self):
        """What looking at a rule keeps on it is not part of it: neither saved nor another rule."""
        r = {"id": "0" * 12, "p": R.pattern({"name": "Kiosk"}), "k": "Essen", "u": "", "name": "Kiosk", "areas": ["privat"], "made": "", "on": True, "fine": []}
        look(self.d, world([tx(1, "Kiosk")]), drafts=[r])
        self.assertEqual(R.add(self.d, r), R.add(self.d, dict(r, p=R.pattern({"name": "Kiosk"}))))
        self.assertEqual([x["p"] for x in self.d["auto"]], [{"name": "Kiosk", "more": False}])

    def test_the_same_rule_once_with_all_its_areas(self):
        a = self.rule()
        R.switch(self.d, a, False)
        self.assertEqual(self.rule(areas=("gmbh",)), a)
        self.assertEqual([(r["on"], r["areas"]) for r in R.listed(self.d)], [(True, ["gmbh", "privat"])])
        self.d["auto"] = [dict(R.listed(self.d)[0], id="%012x" % i, p={"name": "Laden%d" % i, "more": False}) for i in range(R.RULES_MAX)]
        with self.assertRaises(ValueError):
            self.rule()

    def test_a_backup_never_switches_a_rule_on(self):
        rid, off = self.rule(), self.rule("Haushalt", name="Bäcker")
        R.switch(self.d, off, False); R.go_on(self.d, rid, [7]); R.touch(self.d, [tx(1, "Kiosk")])
        here, foreign = R.listed(self.d), {"id": "f" * 12, "p": {"name": "Alles"}, "k": "Essen", "u": "", "name": "x", "areas": ["privat"], "made": "", "on": True, "fine": [1]}
        file = {"auto": [dict(here[0], fine=[1, 2, 3]), dict(here[1], on=True), foreign, dict(here[0], id="e" * 12), "kaputt"], "rules_seen": {"9": "x", "1": "alt"}}
        got = R.restored(self.d, file)
        self.assertEqual([(r["id"], r["on"], r["fine"]) for r in got["auto"]], [(rid, True, [7]), (off, False, []), ("f" * 12, False, []), ("e" * 12, False, [])])
        self.assertEqual(got["rules_seen"], {"9": "x", "1": self.d["rules_seen"]["1"]})
        # the same rule with something else behind its name: not the one that runs here
        for change in ({"k": "Auto"}, {"p": {"name": "Alles"}}, {"areas": ["privat", "gmbh"]}):
            self.assertFalse(R.restored(self.d, {"auto": [dict(here[0], **change)]})["auto"][0]["on"], change)
        self.assertFalse(R.restored({}, {"auto": [here[0]]})["auto"][0]["on"])           # (another Mac, a damaged file here)
        self.assertEqual(R.restored(self.d, {}), {"auto": [], "rules_seen": self.d["rules_seen"]})

    def test_a_file_changed_by_hand_never_makes_a_rule_for_everything(self):
        good = R.listed(self.d) if self.rule() is None else R.listed(self.d)[0]
        bad = [None, 1, "x", {}, dict(good, id="../../x"), dict(good, p=None), dict(good, p={}), dict(good, p={"iban": ""}), dict(good, p={"iban": "DE1"}),
               dict(good, p={"name": "a"}), dict(good, p={"name": "--- "}), dict(good, p={"name": 5}), dict(good, p={"purpose": ["x"]}), dict(good, p={"sign": -1}),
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
        self.d["rules_seen"] = ["x"]
        self.assertEqual(look(self.d, led)[good["id"]]["open"], [1])
        R.touch(self.d, [led.txs[0]])
        self.assertEqual(look(self.d, led)[good["id"]]["open"], [])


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
        # you give that one another category: on again, the rule rests -- and says so
        code, r = self.call("/api/categories/assign", {"ids": [a], "category": "Wohnen / Miete"})
        self.assertEqual((code, r["mm"]["written"]), (200, 1))
        self.assertEqual(self.call("/api/categories/rules", {"id": rid, "on": True})[0], 200)
        b = self.new_booking(amount=-21.0)
        self.run_and_wait(); self.settle()
        v = self.view()["rules"][0]
        self.assertEqual((v["rest"], v["clash"], [x["id"] for x in v["rows"]], self.shown()[b]), ("clash", 1, [a], ""))
        self.assertEqual(self.call("/api/status")[1]["category_rules_rest"], 1)
        self.assertEqual(self.call("/api/categories/rules", {"id": rid, "go_on": True})[1]["entered"], 1)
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
        d, entered = C.empty(), {}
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
                by[i].category_path = by[i].mm_category_path = ""
                R.touch(d, [by[i]])
            elif step < 0.8:
                t = rnd.choice(txs)
                t.category_path = t.mm_category_path = rnd.choice(cats + [""])          # changed in MoneyMoney itself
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
            want = {}
            for t in txs:
                say = [r for r in rules if r["on"] and rest[r["id"]] != "gone" and t in fits[r["id"]]]
                if say and len({r["k"] for r in say}) == 1 and any(not rest[r["id"]] for r in say) and not t.category_path and not R.seen(d, t) \
                        and t.id not in led._paired.get("privat", ()):
                    want[t.id] = say[0]["k"]
            got = {i: r["k"] for r, its in R.due(d, now) for i in its}
            self.assertEqual(got, want)
            for r, its in R.due(d, now):                     # entered, as the service does
                C.set_waiting(d, its, r["k"], only_empty=True, by_id=by, rule=r["id"])
                R.touch(d, [by[i] for i in its])
                for i in its:
                    self.assertNotIn(i, entered, "entered twice")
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
