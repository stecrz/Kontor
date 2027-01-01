"""What the service keeps of what it worked out (src/server/kept.py, service.App.keep): never out of date -- every change of the
data and the settings shows at once --, never changed by who reads it, never on the disk. Random sequences of edits check the
same after every step (test_sequences, check_kept)."""
import base64
import copy
import json
import os
import random
import sys
import threading
import time
import unittest
import urllib.parse
from datetime import date, datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
__import__("program")  # the program's parts on the path (src/<area>/), also when run alone
import core                           # noqa: E402
import einvoices                      # noqa: E402
import i18n                           # noqa: E402
import kept                           # noqa: E402
import mm_categories                  # noqa: E402
import realestate                     # noqa: E402
import service                        # noqa: E402
import tax                            # noqa: E402
from large_world import LargeWorld    # noqa: E402
from test_data_worlds import Running  # noqa: E402


def kept_requests(app, today):
    """Every request answered from what is kept (App.keep), for each area and property."""
    if app.ledger is None:
        return ["/api/dataset", "/api/reminders", "/api/deadlines"]
    q = urllib.parse.quote
    areas = [str(b["id"]) for b in service.bereiche_for(app.ledger, app.config)]
    out = ["/api/dataset", "/api/reminders", "/api/deadlines", "/api/categories/positions", "/api/vat/rates?areas=" + ",".join(q(a) for a in areas)]
    for a in areas:
        out += ["/api/vat?entity=%s&year=%d" % (q(a), today.year), "/api/tax/forms?entity=%s&year=%d" % (q(a), today.year - 1),
                "/api/tax/package?entity=%s&year=%d" % (q(a), today.year)]
    for x in app.config.get("real_estate") or []:
        if isinstance(x, dict) and x.get("id"):
            out += ["/api/properties/%s?id=%s" % (k, q(str(x["id"]))) for k in ("charges", "depreciation", "invoices")]
    return out


def compare(t, call, app, paths, why):
    """The answers now and those worked out anew are the same (a report finished in between: asked once more)."""
    state = lambda: (app.store.stamp("dataset.json"), (getattr(app.ledger, "_kat_cache", None) or (None,))[0], getattr(app.ledger, "_cat_rev", 0))
    for _ in range(20):
        before, now = state(), {p: call(p) for p in paths}
        app.kept.clear()
        getattr(app.ledger, "_results", {}).pop("leases", None)          # (core.lease_rows keeps its own, on the ledger)
        fresh = {p: call(p) for p in paths}
        if state() == before:
            break
        time.sleep(0.05)
    else:
        t.fail("%s: the report never stood still for a comparison" % why)
    for p in paths:
        t.assertTrue(now[p] == fresh[p], "%s: %s is not what it is now" % (why, p))


class KeptAlone(unittest.TestCase):
    def setUp(self):
        self.k, self.made = kept.Kept(), 0

    def make(self):
        self.made += 1
        return ["result %d" % self.made]

    def test_made_once_while_nothing_changed(self):
        first = self.k.get("a", ("state", 1), ("file", 1), self.make)
        self.assertIs(self.k.get("a", ("state", 1), ("file", 1), self.make), first)
        self.assertEqual(self.made, 1)

    def test_a_change_is_worked_out_anew(self):
        self.k.get("a", 1, (1,), self.make)
        self.assertEqual(self.k.get("a", 1, (2,), self.make), ["result 2"])          # its file
        self.assertEqual(self.k.get("a", 2, (2,), self.make), ["result 3"])          # the state
        self.assertEqual(self.k.get("a", 1, (1,), self.make), ["result 4"])          # as it was before: nothing left of then
        self.k.clear()
        self.assertEqual(self.k.get("a", 1, (1,), self.make), ["result 5"])

    def test_a_change_while_it_is_made_is_not_missed(self):
        """What was made from the state before it changed is an answer to its question, never kept for the next."""
        def slow():
            self.k.get("b", 2, (), self.make)                # another request meanwhile: the state is another
            return "of the state before"
        self.assertEqual(self.k.get("a", 1, (), slow), "of the state before")
        self.assertEqual(self.k.get("a", 2, (), self.make), ["result 2"])
        self.assertEqual(self.k.get("a", 1, (), self.make), ["result 3"])

    def test_asked_at_once_made_once(self):
        gate, got = threading.Event(), []

        def slow():
            gate.wait(10)
            return self.make()
        ts = [threading.Thread(target=lambda: got.append(self.k.get("a", 1, (), slow))) for _ in range(6)]
        for x in ts:
            x.start()
        time.sleep(0.05)
        gate.set()
        for x in ts:
            x.join(10)
        self.assertEqual((self.made, len(got), len({id(x) for x in got})), (1, 6, 1))

    def test_a_failure_is_not_kept(self):
        def wrong():
            raise ValueError("no")
        with self.assertRaises(ValueError):
            self.k.get("a", 1, (), wrong)
        self.assertEqual(self.k.get("a", 1, (), self.make), ["result 1"])

    def test_not_more_than_so_many(self):
        for i in range(kept.MOST + 20):
            self.k.get(i, 1, (), self.make)
            self.k.get(0, 1, (), self.make)                  # used again and again: it stays
        self.assertLessEqual(len(self.k._got), kept.MOST)
        n = self.made
        self.k.get(0, 1, (), self.make)
        self.assertEqual(self.made, n)

    def test_a_number_is_never_given_twice(self):
        class Led:
            pass
        seen = set()
        for _ in range(50):                                  # (an id() would come again once the object is gone)
            seen.add(kept.number_of(Led()))
        led = Led()
        self.assertEqual((len(seen), kept.number_of(led), kept.number_of(None)), (50, kept.number_of(led), 0))


class ByContent(unittest.TestCase):
    """kept.Results: known by all that goes into it."""

    def test_worked_out_once_for_the_same(self):
        r, made = kept.Results(3), []

        def of(x):
            return r.get(x, lambda: made.append(1) or {"of": copy.deepcopy(x), "n": len(made)})
        first = of([1, {"a": 2.0}])
        first["of"].append("changed by its reader")
        self.assertEqual(of([1, {"a": 2.0}]), {"of": [1, {"a": 2.0}], "n": 1})
        self.assertEqual([of(x)["n"] for x in ([1, {"a": 2}], [1, {"a": True}], [1, {"b": 2.0}])], [2, 3, 4])          # (another number, another name)
        self.assertEqual(of([1, {"a": 2.0}])["n"], 5)        # (four of them: the one used longest ago went)
        self.assertEqual(of({1, 2})["n"], 6)                 # (no JSON: not kept)
        self.assertEqual(of({1, 2})["n"], 7)
        r.clear()
        self.assertEqual(r._got, {})

    def test_the_registers(self):
        """A property's register of assets, kept or worked out: the same, its bookings read twice; one booking more: only its own
        property's is worked out."""
        w = LargeWorld(1500, 24, small=True)
        run = Running(w)
        try:
            app = run.app
            app.price_refresh_soon = lambda: None
            run.wait_report()
            of = lambda: {b["id"]: service.tax_parts(app, "registers", str(b["id"])) for b in service.bereiche_for(app.ledger, app.config)}
            was = of()
            tax.REGISTERS.clear(); app.kept.clear()
            self.assertEqual(repr(of()), repr(was))
            prop = app.config["real_estate"][0]
            key = next(a["uuid"] for a in w.accounts if a["uuid"] == next(x for x in w.txs if x["categoryPath"].startswith(prop["category"]))["accountUuid"])
            w.txs.append(dict(next(x for x in w.txs if x["accountUuid"] == key), id=max(x["id"] for x in w.txs) + 1, amount=-777.0,
                              categoryPath=prop["category"] + "\\Reparatur", category="Reparatur"))
            with mock.patch.object(tax.depreciation, "build", wraps=tax.depreciation.build) as built:
                app.do_run(False, False, full=True)
                run.wait_report()
                kept_ones = of()
                self.assertLess(built.call_count, 4, "every property's register worked out for one booking")
            tax.REGISTERS.clear(); app.kept.clear()
            self.assertEqual(repr(of()), repr(kept_ones))
            self.assertNotEqual(repr(kept_ones), repr(was))
        finally:
            run.close()


class Calculations(unittest.TestCase):
    """core.calculated: a property's calculation is worked out once for the same inputs, day and language."""

    def test_the_same_as_worked_out_anew(self):
        core.forget_calculations()
        rnd, days = random.Random(5), [date(2026, 6, 17), date(2026, 6, 18), date(2027, 1, 1)]
        some = [{"name": "Haus %d" % i, "kind": rnd.choice(["commercial", "housing"]), "purchase_price": rnd.randrange(10 ** 5, 10 ** 6),
                 "transfer_date": "20%02d-0%d-15" % (rnd.randrange(15, 26), rnd.randrange(1, 9)), "horizon_years": rnd.randrange(1, 30),
                 "building_share_percent": rnd.choice([60, 60.0, 75.5]), "rent": {"net_rent_month": rnd.randrange(500, 9000) / 7},
                 "loans": [{"name": "Darlehen", "amount": rnd.randrange(10 ** 5), "interest_percent": 3.1, "kind": "annuity", "annuity_month": 900}],
                 "notes": {"purchase_price": "Exposé %d" % i} if i % 2 else {}} for i in range(8)]
        plain = lambda x, day: (lambda res: dict({k: res[k] for k in ("figures", "years", "hints", "loan_names", "start")},
                                                 series_data=realestate.planreihen(res), partners=realestate.taxed_partners(res["inputs"]),
                                                 utilities_month=float(res["inputs"]["rent"].get("utilities_month") or 0),
                                                 deductible_loans=[n["name"] for n in res["inputs"]["loans"] if n.get("deductible", True)],
                                                 input_notes=dict(realestate.notizen(x))))(realestate.berechne(copy.deepcopy(x), day))
        lang = i18n.lang()
        try:
            for _ in range(60):
                x, day = rnd.choice(some), rnd.choice(days)
                i18n.set_lang(rnd.choice(["de", "en"]))
                if rnd.random() < 0.2:
                    x["rent"]["net_rent_month"] = rnd.randrange(500, 9000)          # changed where it stands
                    x["notes"] = {"transfer_date": "Notar, %d" % rnd.randrange(9)}   # (what is written beside the inputs too)
                got = core.calculated(x, day)
                self.assertEqual(repr(got), repr(plain(x, day)))
                got["years"].clear(); got["series_data"]["rent"].clear()            # the reader's own: nothing kept changes with it
        finally:
            i18n.set_lang(lang)
        self.assertLessEqual(len(core._calculations._got), 60)
        core.forget_calculations()
        self.assertEqual(core._calculations._got, {})

    def test_once_for_the_same_inputs(self):
        core.forget_calculations()
        x = {"name": "Haus", "purchase_price": 300000, "transfer_date": "2024-01-01", "rent": {"net_rent_month": 1000}}
        with mock.patch.object(realestate, "berechne", wraps=realestate.berechne) as made:
            for _ in range(3):
                core.calculated(x, date(2026, 6, 17))
            self.assertEqual(made.call_count, 1)
            for i in range(core._calculations.most + 5):
                core.calculated(dict(x, purchase_price=i + 1), date(2026, 6, 17))
        self.assertLessEqual(len(core._calculations._got), core._calculations.most)
        core.forget_calculations()


class KeptByTheService(unittest.TestCase):
    """One world with properties, leases, VAT and several areas; each change goes the way the pages make it."""

    @classmethod
    def setUpClass(cls):
        cls.w = LargeWorld(1500, 24, small=True)
        cls.run_ = Running(cls.w)
        cls.app = cls.run_.app
        cls.app.price_refresh_soon = lambda: None

    @classmethod
    def tearDownClass(cls):
        cls.run_.close()

    def settled(self):
        self.app.writing_done(60)
        self.run_.wait_report()

    def ask(self, path):
        code, r = self.run_.call(path)
        self.assertIn(code, (200, 404), (path, r))
        return code, r

    def test_every_change_shows_at_once(self):
        app, run, w = self.app, self.run_, self.w
        cfg = lambda: copy.deepcopy(app.config)
        area = str(app.config["areas"][1]["id"])
        prop = app.config["real_estate"][0]
        t = next(x for x in app.umsatzliste() if x.get("category") and not x.get("transfer") and x["entity"] == area)
        other = next(c["path"] for c in app.categories() if not c.get("group") and not c.get("default") and c["path"] != t["category"])

        def saved(change):
            new = cfg()
            change(new)
            code, r = run.call("/api/config", {"config": new, "anyway": True})
            self.assertEqual(code, 200, r)

        def arrives():
            last = max(w.txs, key=lambda x: (x["bookingDate"], x["id"]))
            w.txs.append(dict(last, id=max(x["id"] for x in w.txs) + 1, name="Neuzugang", accountUuid=last["accountUuid"]))
            app.do_run(False, False, full=False)

        def assigned(ids=(t["id"],)):
            code, r = run.call("/api/categories/assign", {"ids": list(ids), "category": other, "wait": True, "mode": "overwrite"})
            self.assertEqual((code, r.get("count")), (200, len(ids)), r)

        def planned():
            code, r = run.call("/api/plan", {"area": area, "parameter": {"horizon_months": 36, "inflation_percent_pa": 3}})
            self.assertEqual(code, 200, r)

        def in_moneymoney():                                 # (as the writer does once MoneyMoney holds it)
            mine = {x["id"]: x for x in app.umsatzliste() if x["entity"] == area and x.get("category") and not x.get("transfer")}
            x = next(x for x in app.ledger.txs if x.id in mine and x.id != t["id"] and mine[x.id]["category"] not in (t["category"], other))
            raw = other.replace(" / ", "\\")
            mm_categories.apply_to_ledger(app.ledger, {raw: {"path": raw}}, [{"id": x.id, "new": raw}])
            app.request_rebuild("written")

        def of_the_property(c):
            calc = next(p for p in c["real_estate"] if p["id"] == prop["id"])["calcs"][0]["inputs"]
            calc["building_share_percent"] = 55
            calc["loans"][0]["fixed_rate_until"] = (w.today + timedelta(200)).strftime("%Y-%m")
        paid = [x["id"] for x in app.umsatzliste() if x.get("category") == prop["category"].replace("\\", " / ") + " / Grundsteuer" and x["date"][:4] == str(w.today.year - 1)]

        def statement_made():                                # (a service charge statement: its balance goes into the VAT return of its month)
            lz = next(p for p in app.config["real_estate"] if p["id"] == prop["id"])["leases"][0]
            app.store.save("letters.json", {"issued": [{"number": "NK-1", "kind": "statement", "property": prop["id"], "lease": lz["id"], "area": prop["area"],
                                                        "date": w.today.isoformat(), "period": "%d-01" % (w.today.year - 1), "balance": 1190.0, "prepaid": 0.0}]})

        def rent_reminded():                                 # (the months due now asked for by phone: no longer due, but waiting)
            with mock.patch.object(app, "request_rebuild"):
                app.letter_reminder_told(prop["id"], "m0", w.today)
            self.assertEqual(app.letter_state(prop["id"])["m0"]["reminder"]["state"], "waiting")

        def rent_raised(c):
            for lz in next(p for p in c["real_estate"] if p["id"] == prop["id"])["leases"]:
                lz["rents"][-1]["net"] = round(lz["rents"][-1]["net"] + 200, 2)

        def an_electronic_invoice():                         # (read in the background: its tax and its day instead of the category's rate)
            year = run.call("/api/vat?entity=%s&year=%d" % (urllib.parse.quote(str(prop["area"])), w.today.year))[1]
            x = next(x for p in year["periods"] for x in p["rows"] if x.get("kz") == "66" and x["amount"] <= -1 and x.get("id"))
            inv = einvoices.of(round(-x["amount"] * 100), 7, date=x["date"])
            code, r = run.call("/api/receipts/upload", {"tx_id": x["id"], "file_name": "rechnung.xml", "content": base64.b64encode(einvoices.cii(inv)).decode(), "create_folder": True})
            self.assertEqual(code, 200, r)
            for _ in range(200):
                if any(h.get("einvoice") for h in service.Belege(app.store, app.config).hints().values()):
                    return
                time.sleep(0.05)
            self.fail("the electronic invoice was not read")

        def other_language():
            code, r = run.call("/api/language", {"language": "en"})
            self.assertEqual(code, 200, r)
        steps = [("a payment arrives", arrives), ("a category assigned", assigned), ("the planning", planned), ("a category written in MoneyMoney", in_moneymoney),
                 ("the VAT settings", lambda: saved(lambda c: c["tax"].setdefault("vat", {}).update({area: {"mode": "monthly", "basis": "soll", "extension": True}}))),
                 ("an area's legal form", lambda: saved(lambda c: next(b for b in c["areas"] if b["id"] == prop["area"]).update(form="asset_partnership"))),
                 ("a property's calculation", lambda: saved(of_the_property)), ("a property's costs assigned to another category", lambda: assigned(paid)),
                 ("a tenant reminded of the rent", rent_reminded),
                 ("a lease's rent", lambda: saved(rent_raised)), ("a service charge statement made", statement_made),
                 ("an electronic invoice", an_electronic_invoice),
                 ("a category's position", lambda: run.call("/api/categories/positions", {"positions": {t["category"]: "other_expenses"}, "wait": True})),
                 ("the language", other_language)]
        paths = kept_requests(app, w.today)
        self.settled()
        before = {p: self.ask(p) for p in paths}
        self.assertTrue(paid)
        changed, real, gate = set(), service.build_report, threading.Event()

        def later(*a, **k):                                  # (the report takes its time: every page asked before it is there)
            gate.wait(5)
            return real(*a, **k)
        for why, step in steps:
            gate.clear()
            with mock.patch.object(service, "build_report", later):
                step()
                compare(self, self.ask, app, [paths[0]], why + " (at once)")          # while the report is still being built, too
                for p in paths:                              # (... and kept from then)
                    self.ask(p)
                gate.set()
                self.settled()
            compare(self, self.ask, app, paths, why)
            now = {p: self.ask(p) for p in paths}
            differ = {p for p in paths if now[p] != before[p]}
            self.assertTrue(differ, "%s changes no answer: the case checks nothing" % why)
            if why in ("a lease's rent", "a service charge statement made", "an electronic invoice"):          # (that area's rent is taxed by what was agreed)
                self.assertTrue([p for p in differ if p.startswith("/api/vat?entity=%s&" % urllib.parse.quote(str(prop["area"])))], why)
            changed |= {p.split("?")[0] for p in differ}
            before = now
        self.assertEqual({p.split("?")[0] for p in paths} - changed, set(), "never another answer: nothing checked there")

    def test_the_leases_are_reckoned_once_for_all_properties(self):
        """What the pages say of the leases of several properties rests on one reckoning of all of them -- made anew once the
        register of letters, the price index, the settings or the bookings are others."""
        app, w = self.app, self.w
        self.settled()
        props = [x["id"] for x in app.config["real_estate"]]
        self.assertGreater(len(props), 1)

        def reckoned():
            with mock.patch.object(service, "lease_rows", side_effect=service.lease_rows) as rows:
                for p in ["/api/deadlines", "/api/reminders"] + ["/api/properties/invoices?id=" + x for x in props]:
                    self.assertEqual(self.ask(p)[0], 200, p)
            return rows.call_count
        app.kept.clear()
        self.assertEqual((reckoned(), reckoned()), (1, 0))
        for name in ("letters.json", "state.json"):
            app.store.update(name, lambda cur: cur.update(seen=1), {})
            self.assertEqual((name, reckoned(), reckoned()), (name, 1, 0))
        w.txs[-1]["purpose"] += " (ergänzt)"                 # (MoneyMoney holds something else)
        app.do_run(False, False, full=False)
        self.settled()
        for _ in range(600):                                 # (after a sync: worked out ahead, in the background -- the page waits for nothing)
            if not (app._warm_on or app._warm_due):
                break
            time.sleep(0.05)
        self.assertTrue(w.txs[-1]["purpose"].endswith("(ergänzt)") and any(t.purpose.endswith("(ergänzt)") for t in app.ledger.txs))
        self.assertEqual((reckoned(), reckoned()), (0, 0))
        got = app.reminders_now(props[0])                    # (its reader's own: changed, nothing kept is)
        got.clear()
        self.assertTrue(app.reminders_now(props[0]))

    def test_the_leases_are_kept_by_all_they_read(self):
        """The leases' accounts and reminders are kept on the ledger by the settings they read (core.LEASES_READ): they read no other
        one and no category, a change of one of these -- or of the day, the letters, the price index, the time the bank was asked last (a
        read that finds nothing new keeps the ledger and only moves that) -- works them out anew, another setting does not; what is kept
        is what they say worked out anew, and its reader's own."""
        app = self.app
        self.settled()
        led, cfg, today = app.ledger, app.config, date.today()
        read = set()

        class Noted(dict):
            def get(self, k, default=None):
                read.add(k)
                return dict.get(self, k, default)

            def __getitem__(self, k):
                read.add(k)
                return dict.__getitem__(self, k)
        areas = core.bereiche_for(led, cfg)
        plain = core._lease_rows(led, Noted(cfg), areas, today, app.price_state(), app.letters_issued())
        self.assertTrue(any(x.get("months") for rows in plain.values() for x in rows))
        self.assertEqual(read - set(core.LEASES_READ), set())
        self.assertIn("real_estate", read)

        def made(conf, day=today, issued=None):
            with mock.patch.object(core, "_lease_rows", side_effect=core._lease_rows) as rows:
                got = core.lease_rows(led, conf, core.bereiche_for(led, conf), day, app.price_state(), app.letters_issued() if issued is None else issued)
            return rows.call_count, got
        made(cfg)
        again, got = made(cfg)
        self.assertEqual((again, got), (0, plain))
        got.clear()
        self.assertEqual(made(cfg)[1], plain)
        self.assertEqual(made(dict(cfg, tax=dict(cfg.get("tax") or {}, vat_beside={"1": 2.0}), ui="x"))[0], 0)
        homes = copy.deepcopy(cfg["real_estate"])
        lease = next(lz for im in homes for lz in im.get("leases") or [] if lz.get("rents"))
        lease["rents"][-1]["net"] = round(lease["rents"][-1]["net"] + 1, 2)
        for change in (dict(cfg, real_estate=homes), dict(cfg, fetch={"offline": [led.txs[0].account_uuid]}), dict(cfg, areas=[dict(a, letterhead={"iban": "DE00"}) for a in cfg.get("areas") or [{"id": "x"}]])):
            self.assertEqual((made(change)[0], made(change)[0]), (1, 0))
            self.assertEqual(made(change)[1], core._lease_rows(led, change, core.bereiche_for(led, change), today, app.price_state(), app.letters_issued()))
        self.assertEqual((made(cfg)[0], made(cfg, today + timedelta(days=40))[0], made(cfg, issued=[{"kind": "x"}])[0]), (1, 1, 1))
        plainly = lambda: core._lease_rows(led, cfg, areas, today, app.price_state(), app.letters_issued())
        was = [(a, a.refresh) for a in led.accounts.values()]
        made(cfg)
        for back in (0, 9, 40, 400):                         # (asked today, last week, long ago: what is late, what is not known yet)
            for a, _ in was:
                a.refresh = a.refresh and datetime(today.year, today.month, today.day, 5, 1) - timedelta(days=back)
            self.assertEqual(made(cfg), (1, plainly()), back)
        for a, at in was:
            a.refresh = at
        made(cfg)
        paths = [(t, t.category_path) for t in led.txs]
        for i, t in enumerate(led.txs):
            t.category_path = ("", "Wohnen", "Vermietung\\Miete")[i % 3]
        try:
            self.assertEqual((made(cfg), plainly()), ((0, plain), plain))
        finally:
            for t, path in paths:
                t.category_path = path

    def test_the_leases_of_the_report_are_those_of_the_pages(self):
        """The report works the leases out, the pages ask for the same ones: once for both -- with no price index fetched and no
        letter made yet as with them --, whoever comes first."""
        app = self.app
        self.settled()
        led, cfg, today = app.ledger, app.config, service.date.today()          # (the day the service takes)
        areas = core.bereiche_for(led, cfg)
        state = {core.price_index.STATE: {"months": {"2026-01": 120.0, "2026-02": 120.4}}}
        for prices, letters in ((None, None), (None, {"issued": [{"kind": "x"}]}), (state[core.price_index.STATE], None)):
            with mock.patch.object(core, "_lease_rows", side_effect=core._lease_rows) as rows, mock.patch.object(app, "price_state", lambda p=prices: p or {}), \
                    mock.patch.object(app, "letters_issued", lambda x=letters: list((x or {}).get("issued") or [])):
                led.__dict__.get("_results", {}).pop("leases", None)
                said = [core.lease_rows(led, cfg, areas, today, prices, (letters or {}).get("issued")), core.lease_rows(led, cfg, areas, today, app.price_state(), app.letters_issued())]
                app.kept.clear()
                for p in cfg["real_estate"]:
                    app.reminders_now(p["id"])
                said.append(core.lease_rows(led, cfg, areas, today, prices, (letters or {}).get("issued")))
                self.assertEqual(rows.call_count, 1, (prices, letters))
                self.assertEqual(said, said[:1] * 3)
        led.__dict__.get("_results", {}).pop("leases", None)

    def test_the_transfers_the_report_finds(self):
        """Which bookings are a transfer the report finds, once it is built: what was asked while it was being built goes with it
        (the positions: a payment between two of your areas is one of its category, within one area it is none)."""
        w = LargeWorld(600, 14, small=True)
        d, cat = w.today - timedelta(20), "Lebenshaltung\\Freizeit"
        for i in range(5):
            w.add("priv.giro", d - timedelta(i), -20.0 - i, "Kino", "Kino", cat)
        for key, amount, counter, c in (("priv.giro", -8000.0, "priv.tg", cat), ("priv.tg", 8000.0, "priv.giro", "")):
            w.add(key, d, amount, "Verein", "Darlehen", c)
            w.txs[-1]["accountNumber"] = w.ibans[counter]
        run = Running(w)
        try:
            app = run.app
            app.price_refresh_soon = lambda: None
            run.wait_report()
            leaves, first = service.bereiche_for(app.ledger, app.config)[0]["leaves"], app.config["areas"][1]["accounts"][0]
            fresh = lambda: core.positions_overview(app.ledger, app.config, app.categories_raw, w.today)["categories"]
            real, gate, seen = service.build_report, threading.Event(), []

            def later(*a, **k):
                gate.wait(5)
                return real(*a, **k)
            for apart in (True, False, True):                # the savings account in the company's area, and back
                gate.clear()
                with mock.patch.object(service, "build_report", later):
                    cfg = copy.deepcopy(app.config)
                    refs = lambda want: ["%s | %s" % (a.uuid, a.name) for a in leaves if (a.name == "Tagesgeld" and apart) == want]
                    cfg["areas"][0]["accounts"], cfg["areas"][1]["accounts"] = refs(False), [first] + refs(True)
                    code, r = run.call("/api/config", {"config": cfg, "anyway": True})
                    self.assertEqual(code, 200, r)
                    app.request_rebuild("settings")
                    run.call("/api/categories/positions")
                    gate.set()
                    run.wait_report()
                got = run.call("/api/categories/positions")[1]["categories"]
                self.assertEqual(got, json.loads(json.dumps(fresh())), "apart: %s" % apart)
                seen.append([x["path"] for x in got if x.get("mixed")])
            self.assertNotEqual(seen[0], seen[1], "the report changes no transfer: the case checks nothing")
        finally:
            run.close()

    def test_a_setting_changed_and_changed_back_while_it_is_worked_out(self):
        """The settings read the same again, but what was worked out rests on the ones between: never kept."""
        app, run = self.app, self.run_
        self.settled()
        area = str(app.config["areas"][1]["id"])
        path = "/api/vat?entity=%s&year=%d" % (area, self.w.today.year)

        def saved(mode):
            cfg = copy.deepcopy(app.config)
            cfg["tax"].setdefault("vat", {})[area] = {"mode": mode, "basis": "soll", "extension": False}
            code, r = run.call("/api/config", {"config": cfg, "anyway": True})
            self.assertEqual(code, 200, r)
        saved("monthly")
        months = self.ask(path)[1]["periods"]
        app.kept.clear()
        real, start, go, done, back = service._vat_return, *(threading.Event() for _ in range(4))

        def slow(*a):
            start.set(); go.wait(20)
            got = real(*a)
            done.set(); back.wait(20)
            return got
        with mock.patch.object(service, "_vat_return", slow):
            t = threading.Thread(target=lambda: run.call(path))
            t.start(); self.assertTrue(start.wait(20))
            saved("quarterly")
            go.set(); self.assertTrue(done.wait(20))
            saved("monthly")
            self.ask("/api/dataset")
            back.set(); t.join(20)
        self.assertEqual(self.ask(path)[1]["periods"], months)
        self.settled()

    def test_a_new_state_lets_the_old_one_go(self):
        """What is kept holds the bookings it was made from: with a new state read from MoneyMoney it goes at once, not with the next page."""
        app = self.app
        self.settled()
        for p in kept_requests(app, self.w.today):
            self.ask(p)
        self.assertTrue(app.kept._got)
        led = app.ledger.fork()
        led.fp = "another"
        with mock.patch.object(app, "_save_ledger_cache", lambda *a, **k: True):
            app.set_ledger(led)
        self.assertEqual(app.kept._got, {})
        app.do_run(False, False, full=True)
        self.settled()

    def test_reading_changes_nothing_kept(self):
        """Every page, every file made of one: what is kept stays what it was (they all read the same)."""
        app, w = self.app, self.w
        # (the receipts' folder made once before: a setting saved, all that is kept goes with it)
        self.run_.call("/api/receipts/tax-package", {"year": str(w.today.year), "entity": app.config["areas"][0]["id"], "create_folder": True})
        self.settled()
        paths = kept_requests(app, w.today)
        app.kept.clear()
        first = {p: self.ask(p) for p in paths}
        held = lambda: {k: repr(v) for k, (_f, v) in app.kept._got.items()}
        frozen = held()
        q = urllib.parse.quote
        for b in app.config["areas"][:3]:
            for kind in ("balance", "cashflow", "planning", "tax", "transactions", "holdings", "accounts"):
                code, _raw = self.run_.call("/api/export/%s.xlsx?area=%s" % (kind, q(str(b["id"]))), raw=True)
                self.assertIn(code, (200, 400, 404))
            code, r = self.run_.call("/api/receipts/tax-package", {"year": str(w.today.year), "entity": b["id"], "create_folder": True})
            self.assertIn(code, (200, 400), r)
        mine = app.dataset()                                 # a copy of its own (the assistant's): changed, nothing kept is
        mine["areas"].clear(); mine["tax"] = None
        now = held()
        self.assertEqual([k for k in frozen if now.get(k) != frozen[k]], [])
        self.assertEqual({p: self.ask(p) for p in paths}, first)

    def test_nothing_of_it_on_the_disk(self):
        """Read as often as you like: no file of the data folder is written for it (only the log, which holds no figures)."""
        self.settled()
        files = lambda: {os.path.join(d, f): os.stat(os.path.join(d, f)).st_mtime_ns for d, _s, fs in os.walk(self.run_.dir) for f in fs if not f.startswith("kontor.log")}
        for p in kept_requests(self.app, self.w.today):      # (what a first look sets up)
            self.ask(p)
        before = files()
        self.app.kept.clear()
        for _ in range(2):
            for p in kept_requests(self.app, self.w.today):
                self.ask(p)
        self.assertEqual(files(), before)

    def test_gone_with_a_reset(self):
        k = self.app.kept
        self.ask("/api/dataset")
        self.assertTrue(k._got)
        with open(service.__file__, encoding="utf-8") as f:
            text = f.read()
        at = text.index('"Program reset (%s)')
        self.assertIn("app.kept.clear()", text[at - 2000:at])
        self.assertIn("forget_calculations()", text[at - 2000:at])
        self.assertIn("app._search_idx = None", text[at - 2000:at])

    def test_what_a_search_reads(self):
        """The texts a search reads are taken over from the state before, where a transaction says the same -- one changed, gone or
        new in MoneyMoney is read anew; it is worked out ahead in the background, and only what changed is folded."""
        app, w = self.app, self.w
        self.settled()
        app.do_run(False, False, full=True)                 # (Kontor's own bookings read back)
        self.settled()
        was = dict(service._search_index(app))
        mine = [x for x in w.txs if x.get("booked", True)]
        gone, other = mine[-1], mine[-2]
        w.txs.remove(gone)
        other.update(name="Ganz Neuer Näme", purpose="Zweck mit é")
        w.txs.append(dict(mine[-3], id=max(x["id"] for x in w.txs) + 9, name="Eben Gekommen"))
        app.do_run(False, False, full=True)
        self.settled()
        idx, _names, lines = service._search_texts(app)
        self.assertEqual({i for i in idx if idx[i] is not was.get(i)}, {other["id"], max(idx)}, "read anew: only what changed")
        self.assertNotIn(gone["id"], idx)
        self.assertEqual(idx[other["id"]][:2], ("ganz neuer naeme", "zweck mit e"))
        app._search_idx = None
        self.assertEqual((idx, lines), service._search_texts(app)[::2])
        self.assertEqual({i: tuple(x.split("\0")) for i, x in lines.items()}, idx)
        code, r = self.run_.call("/api/transactions?q=Ganz%20Neuer%20N%C3%A4me")
        self.assertEqual((code, [x["id"] for x in r["transactions"]]), (200, [other["id"]]))


if __name__ == "__main__":
    unittest.main()
