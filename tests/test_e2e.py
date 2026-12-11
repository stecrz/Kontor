"""End-to-End: Kern (run_once) und Dienst (HTTP-API, Oberflaeche) gegen eine Mock-Anbindung -- kein MoneyMoney noetig."""
import base64
import copy
import io
import json
import re
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import date, timedelta
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import program  # noqa: E402  (the program's parts on the path: src/<area>/)

import fixtures as F  # noqa: E402
import mm_bridge  # noqa: E402
import core  # noqa: E402
import categorize  # noqa: E402
import updates  # noqa: E402
import changelog  # noqa: E402
from service import App, make_handler  # noqa: E402
from model import TAG_RE, Ledger, accounts_from_export, fmt_eur, tx_from_export  # noqa: E402
from storage import Store  # noqa: E402
from fixtures import new_store  # noqa: E402
from tax import build_tax  # noqa: E402

TODAY = date(2026, 11, 4)


def until(pg, js, seconds=15.0):
    """Waits for a state of the page (never a fixed time; asked from here: the page's rules allow no evaluating of strings)."""
    t0 = time.time()
    while time.time() - t0 < seconds:
        if pg.evaluate(js):
            return
        pg.wait_for_timeout(80)
    raise AssertionError("not reached: " + js)


def stored(pg, check, seconds=15.0):
    """Waits until what was saved is in the store (a state, never a fixed time); returns what check returned."""
    t0 = time.time()
    while True:
        try:
            got = check()
            if got:
                return got
        except Exception:               # not there yet
            got = None
        if time.time() - t0 > seconds:
            raise AssertionError("not saved")
        pg.wait_for_timeout(50)


def quiet(pg, seconds=60.0):
    """Waits until the page has nothing on its way from the service (every request answered, the page drawn from it) and no
    report is being rebuilt -- e.g. before typing into a page the next reload would draw anew."""
    pg.evaluate("""() => { if (window.__inflight != null) return; window.__inflight = 0; const a0 = api;
        api = async (...a) => { window.__inflight++; try { return await a0(...a); } finally { window.__inflight--; } }; }""")
    t0 = time.time()
    while not pg.evaluate("""async () => { try { await pollStatus(); } catch (e) {} const r = (S.STATUS || {}).report || {};
        return window.__inflight === 0 && !r.running && (r.as_of || '') === BER.as_of && !document.querySelector('#main .loading'); }"""):
        if time.time() - t0 > seconds:
            raise AssertionError("the page did not come to rest")
        pg.wait_for_timeout(200)


def wait_shell(pg, timeout=30000):
    """Wait for the app after login; on timeout report what the login page shows (flaky timeouts under load)."""
    try:
        pg.wait_for_selector("#shell:not(.hidden)", timeout=timeout)
    except Exception as e:
        info = pg.evaluate("({err: (document.querySelector('#login-err') || {}).textContent, login: !document.querySelector('#login').classList.contains('hidden'), btn: (document.querySelector('#login-btn') || {}).textContent})")
        raise AssertionError("shell not shown: %r" % info) from e


class MockBridge:
    """Simuliert MoneyMoney: Konten + Umsaetze im Speicher, Schreibbefehle wirken sofort."""
    instances = []
    reads = []                  # accounts of the transaction exports (None: all)
    state = {"accounts": [], "txs": []}

    def __init__(self, dry_run=True, timeout=0):
        self.dry_run = dry_run
        self.written = []
        self.accounts = copy.deepcopy(MockBridge.state["accounts"])
        self.txs = MockBridge.state["txs"]
        MockBridge.instances.append(self)

    def export_accounts(self):
        return copy.deepcopy(MockBridge.state["accounts"])

    # wie MoneyMoney: flache Liste mit Einrueckung, ohne Pfad; Standardkategorie "Unkategorisiert"
    CATS = [("Unkategorisiert", 0, False, {"default": True}), ("Umbuchung", 0, False, {}), ("Finanzierung", 0, True, {}), ("Zinsen", 1, False, {}),
            ("Wohnen", 0, True, {}), ("Miete", 1, False, {"budget": {"amount": 1500.0, "period": "monthly"}}),
            ("Einnahmen", 0, True, {}), ("Gehalt", 1, False, {}), ("Investments", 0, True, {}), ("ETF", 1, False, {}),
            ("Vermietung", 0, True, {}), ("Parkweg", 1, True, {}), ("Mieteinnahmen", 2, False, {}), ("Hausgeld", 2, False, {})]
    extra_cats: list = []

    def export_categories(self):
        out = [dict({"name": n, "indentation": i, "group": g, "uuid": F.uid("cat:" + n)}, **x) for n, i, g, x in self.CATS + MockBridge.extra_cats]
        return copy.deepcopy(out)

    def export_transactions(self, from_date, to_date=None, account=None):
        MockBridge.reads.append(account)
        return [t for t in self.txs if mm_bridge.local_date(t["bookingDate"]) >= from_date and (not account or t["accountUuid"] == account)]

    def export_portfolio(self, account):
        if account == F.uid("priv.depot"):
            return [{"name": "Welt-ETF", "isin": "IE00B4L5Y983", "quantity": 500.0, "marketPrice": 110.0, "marketValue": 55000.0, "purchaseValue": 42000.0, "currency": "EUR", "assetClass": "ETF"},
                    {"name": "Anleihen-ETF", "isin": "IE00BZ163L38", "quantity": 600.0, "marketPrice": 50.0, "marketValue": 30000.0, "purchaseValue": 31000.0, "currency": "EUR", "assetClass": "ETF"}]
        return []

    def add_transaction(self, account_ref, booking_date, payee, amount, purpose="", category=None):
        self.written.append(("add", account_ref, booking_date, amount, purpose))
        if self.dry_run:
            return
        key = [k for k, u in F.U.items() if u == account_ref][0]
        self.txs.append(F.tx(key, booking_date, amount, payee, purpose, category or ""))
        for a in MockBridge.state["accounts"]:
            if a["uuid"] == account_ref:
                a["balance"][0][0] = round(a["balance"][0][0] + amount, 2)

    def set_transaction(self, tx_id, category=None):
        self.written.append(("set", tx_id, category))
        if self.dry_run:
            return
        for t in self.txs:
            if t["id"] == tx_id:
                if category is not None:
                    import mm_categories
                    paths = {c["uuid"]: c["path"] for c in mm_categories.with_paths(self.export_categories())}
                    path = paths.get(category, category)
                    t["category"] = path.split("\\")[-1]; t["categoryPath"] = path


def private_transactions(until):
    out = []
    y, m = 2024, 10
    while date(y, m, 1) <= until:
        d = date(y, m, 1)
        out.append(F.tx("priv.giro", d, 6500.0, "Arbeitgeber", "Gehalt", "Einnahmen\\Gehalt"))
        out.append(F.tx("priv.giro", date(y, m, 3), -1450.0, "Vermieter", "Miete", "Wohnen\\Miete"))
        out.append(F.tx("priv.giro", date(y, m, 5), -320.0, "Versicherer", "Beitrag", "Versicherungen\\Haftpflicht"))
        out.append(F.tx("priv.giro", date(y, m, 15), -600.0, "Supermarkt", "Einkauf", "Lebensmittel"))
        out.append(F.tx("priv.giro", date(y, m, 16), -75.0, "Baumarkt", "Werkzeug", ""))
        out.append(F.tx("priv.giro", date(y, m, 1), -1500.0, "VR-Bank", "Annuität Darlehen", "Umbuchung", "DE02500105170137075030"))
        out.append(F.tx("priv.darl", date(y, m, 1), 1500.0, "Hausbank", "Annuität", "Umbuchung", "DE02120300000000202051"))
        out.append(F.tx("priv.darl", date(y, m, 1), -900.0, "VR-Bank", "Zinsen", "Zinsen"))
        out.append(F.tx("priv.giro", date(y, m, 2), -1000.0, "Broker", "Übertrag", "Umbuchung", "DE02100500000054540402"))
        out.append(F.tx("priv.tr", date(y, m, 2), 1000.0, "Hausbank", "Übertrag", "Umbuchung", "DE02120300000000202051"))
        out.append(F.tx("priv.tr", date(y, m, 4), -1000.0, "Broker", "Sparplan ETF", "Investments\\ETF"))
        out.append(F.tx("ga.kk", date(y, m, 5), 9500.0, "Mieter", "Miete", "Vermietung\\Parkweg\\Mieteinnahmen"))
        out.append(F.tx("ga.kk", date(y, m, 6), -800.0, "Hausverwaltung", "Hausgeld", "Vermietung\\Parkweg\\Hausgeld"))
        if m == 6:
            out.append(F.tx("priv.giro", date(y, 6, 20), -10000.0, "Alpha GbR", "Einlage", "Umbuchung", "DE02701500000000594937"))
            out.append(F.tx("ga.kk", date(y, 6, 20), 10000.0, "Gesellschafter A", "Einlage", "Umbuchung", "DE02120300000000202051"))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def config_for_test(belege_dir=None):
    cfg = {
        "dry_run": False, "notifications": False,
        "schedule": {"interval_minutes": 30, "automatic": False},
        "loans": [{
            "name": "Verkäuferdarlehen", "loan_account": F.uid("ga.vd") + " | Verkäuferdarlehen",
            "source_accounts": [F.uid("ga.kk") + " | Stadtbank Kontokorrent"],
            "detection": {"counter_iban": F.SELLER_IBAN}, "from_date": "2026-01-01",
            "interest": {"model": "yearly_base", "rate_list": [{"from_date": "2025-11-20", "percent": 3.0}], "booking_day": "with_payment"},
            "booking": {"counterparty": "Verkäufer", "category_repayment": "Umbuchung", "category_interest": "Zinsen"}}],
        "areas": [
            {"id": F.uid("priv"), "name": "Privat", "kind": "private", "main_area": True, "accounts": [F.uid("priv") + " | Privat"]},
            {"id": F.uid("ga"), "name": "Alpha GbR", "kind": "company", "share": 0.4, "accounts": [F.uid("ga") + " | Alpha GbR"]},
            {"id": F.uid("gb"), "name": "Beta GbR", "kind": "company", "share": 0.4, "accounts": [F.uid("gb") + " | Beta GbR"]}],
        "companies": [
            {"area": F.uid("ga"), "participation": F.uid("priv.bet.ga") + " | Beteiligung an Alpha GbR", "retroactive_from": TODAY.isoformat()},
            {"area": F.uid("gb"), "participation": F.uid("priv.bet.gb") + " | Beteiligung an Beta GbR", "retroactive_from": TODAY.isoformat()}],
        "balance": {"months_back": 24},
        "cashflow": {"category_to_account": {"Investments\\ETF": F.uid("priv.depot") + " | Depot"}},
        "tax": {"depreciation": {"Parkweg": {"2026": 40000}}},
        "updates": {"check_mode": "aus"},
        "ui": {"lock_minutes": 15, "port": 0},
    }
    if belege_dir:
        cfg["receipts"] = {"folder": belege_dir, "subfolder": "{year}/{entity}"}
    return cfg


ALL_NEW = {"seen": {"id": 0, "tag": "2000-01-01"}}       # Kontor last looked long ago: everything in MoneyMoney is new


def reset_mock():
    MockBridge.state = {"accounts": F.accounts_raw({"ga.vd": -1200000.0}), "txs": F.ga_transactions(TODAY) + private_transactions(TODAY)}
    MockBridge.instances = []
    MockBridge.reads = []
    MockBridge.extra_cats = []


class _FixedDate(date):
    @classmethod
    def today(cls):
        return TODAY


def patch_today():
    import service
    core.date = _FixedDate
    service.date = _FixedDate
    service.is_running = lambda: True


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="kontor-test-")
        self.store = new_store(self.dir)
        self.store.save("config.json", config_for_test(os.path.join(self.dir, "Belege")))
        self.store.save("state.json", dict(ALL_NEW))
        reset_mock()
        patch_today()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_approve_selection_change_and_reject(self):
        """With approval: book only the chosen bookings, one changed (amount, date, text; its mark stays); the others keep
        waiting; a rejected one is never proposed again; planned bookings are not in "created by Kontor"."""
        import service as MA
        cfg = core.merged_config(self.store.load("config.json")); cfg["dry_run"] = True
        res = core.run_once(self.store, cfg, TODAY, dry=True, force=True, bridge_factory=MockBridge)
        props = res["proposals"]; self.assertEqual(len(props), 24); self.assertTrue(all(p["tag"].startswith("#kontor-") for p in props))
        self.assertEqual(MA.kontor_bookings(res["_ledger"].without_planned()), [])     # planned, not made: nothing "created by Kontor"
        self.assertEqual(res["_ledger"].without_planned().accounts[F.uid("ga.vd")].balance, -1200000.0)
        zins = [p for p in props if p["kind"] == "interest"]; tilg = [p for p in props if p["kind"] == "repayment"]
        wert = [p for p in props if p["kind"] == "value"]                     # two companies: the same mark, two accounts
        self.assertEqual(len({p["tag"] for p in wert}), 1); self.assertEqual(len({p["key"] for p in wert}), 2)
        cfg["not_book"] = [core.not_booked_entry(zins[0], zins[0]["key"])]           # "Don't book" (settings)
        approve, err = MA.approval({tilg[0]["key"]: {}, wert[0]["key"]: {}, zins[1]["key"]: {"amount": "-1234,56", "purpose": "Zinsen laut Abrechnung", "date": "2026-10-15"}})
        self.assertIsNone(err)
        r = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge, approve=approve)
        self.assertEqual(r["status"], "ok", r); self.assertEqual(r["written"], 3)        # the 3 bookings, nothing else
        self.assertFalse([w for w in r["warnings"] if "nach Buchung" in w], r["warnings"])
        # 24 - 1 rejected - 3 booked, still waiting -- and one more: the value booked matches what is in MoneyMoney now (the loan
        # bookings left out not included), so once they are booked the value needs one more adjustment
        self.assertTrue(r["dry_run"]); self.assertEqual(len(r["proposals"]), 21)
        self.assertIn(wert[1]["key"], [p["key"] for p in r["proposals"]]); self.assertNotIn(wert[0]["key"], [p["key"] for p in r["proposals"]])
        more = [p for p in r["proposals"] if p["kind"] == "value" and p["account_id"] == wert[0]["account_id"]]
        self.assertEqual(len(more), 1); self.assertTrue(more[0]["tag"].endswith("-2"))
        self.assertNotIn(zins[0]["tag"], [p["tag"] for p in r["proposals"]])
        made = [t for t in MockBridge.state["txs"] if zins[1]["tag"] in (t.get("purpose") or "")]
        self.assertEqual(len(made), 1); self.assertEqual(made[0]["amount"], -1234.56)
        self.assertEqual(made[0]["purpose"], "Zinsen laut Abrechnung · " + zins[1]["tag"])
        self.assertEqual(made[0]["bookingDate"], F._dt(date(2026, 10, 15)))
        self.assertEqual(len(MA.kontor_bookings(core.fetch(MockBridge(True), cfg, TODAY))), 3)          # recognised by their marks
        # "Propose again": off the list, waiting for approval again, then approved like any other
        cfg["not_book"] = []
        r1 = core.run_once(self.store, cfg, TODAY, dry=True, force=True, bridge_factory=MockBridge)
        self.assertIn(zins[0]["key"], [p["key"] for p in r1["proposals"]])
        r2 = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge, approve={zins[0]["key"]: {}})
        self.assertEqual(r2["written"], 1)
        self.assertTrue([t for t in MockBridge.state["txs"] if zins[0]["tag"] in (t.get("purpose") or "")])
        # invalid changes and marks are refused
        self.assertIsNotNone(MA.approval({zins[2]["key"]: {"amount": "0"}})[1]); self.assertIsNotNone(MA.approval({"rm -rf": {}})[1])
        self.assertIsNotNone(MA.approval({zins[2]["key"]: {"date": "2026-13-01"}})[1]); self.assertIsNotNone(MA.approval({zins[2]["tag"]: {}})[1])

    def test_left_out_recalculated_and_deleted_value_checked_on_its_day(self):
        """What you leave out of an approval is planned as not booked (the next value adjustment takes up the difference),
        booked is exactly what you saw; a value adjustment deleted or changed in MoneyMoney is corrected on its day."""
        cfg = core.merged_config(self.store.load("config.json")); cfg["dry_run"] = True
        cfg["companies"][0].update(retroactive_from="2026-03-01", cycle="monthly")
        props = core.run_once(self.store, cfg, TODAY, dry=True, force=True, bridge_factory=MockBridge)["proposals"]
        tilg = [p for p in props if p["kind"] == "repayment"]
        st = self.store.load("state.json")
        led = core.fetch(MockBridge(True), cfg, TODAY)
        held = core.plan_pending(led, cfg, st, TODAY, {tilg[0]["key"]})
        old, new = {p["key"]: p["amount"] for p in props}, {p["key"]: p["amount"] for p in held}
        self.assertNotIn(tilg[0]["key"], new)
        moved = [k for k in new if k in old and abs(new[k] - old[k]) >= 0.005]
        self.assertEqual(len(moved), 1); self.assertTrue(moved[0].split("|")[1].startswith("#kontor-wert-"))       # only the next one
        # the amounts shown before leaving it out are not the ones booked now: nothing is written
        approve = {k: {"shown": v} for k, v in old.items() if k != tilg[0]["key"]}
        r = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge, approve=approve)
        self.assertEqual(r["written"], 0); self.assertIn(core.tr("s_betraege_geaendert"), r["warnings"]); self.assertTrue(r["dry_run"])
        # with the amounts recalculated: all of them booked, the one left out keeps waiting
        approve = {k: {"shown": v} for k, v in new.items()}
        r = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge, approve=approve)
        self.assertEqual(r["status"], "ok", r); self.assertFalse([w for w in r["warnings"] if "nach Buchung" in w], r["warnings"])
        made = {t["accountUuid"] + "|" + TAG_RE.search(t["purpose"]).group(0): t["amount"] for t in MockBridge.state["txs"] if TAG_RE.search(t.get("purpose") or "")}
        for k, v in new.items():
            self.assertAlmostEqual(made[k], v, 2)
        self.assertIn(tilg[0]["key"], [p["key"] for p in r["proposals"]])
        # booked later on: the value adjusted once more, on the first month end after it
        rest = {p["key"]: {"shown": p["amount"]} for p in r["proposals"]}
        r = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge, approve=rest)
        self.assertEqual(r["status"], "ok", r); self.assertEqual(core.run_once(self.store, cfg, TODAY, dry=True, force=True, bridge_factory=MockBridge)["proposals"], [])
        # a value adjustment of a past month end deleted in MoneyMoney: its day checked again (not under "not booked")
        txs = MockBridge.state["txs"]
        wert = sorted((t for t in txs if "#kontor-wert-2026" in (t.get("purpose") or "") and t["accountUuid"] == F.uid("priv.bet.ga")), key=lambda t: t["bookingDate"])[2]
        txs.remove(wert)
        acc = next(a for a in MockBridge.state["accounts"] if a["uuid"] == wert["accountUuid"]); acc["balance"][0][0] = round(acc["balance"][0][0] - wert["amount"], 2)
        r = core.run_once(self.store, cfg, TODAY, dry=True, force=True, bridge_factory=MockBridge)
        wtag = TAG_RE.search(wert["purpose"]).group(0)
        self.assertEqual([(p["key"], p["amount"]) for p in r["proposals"]], [(wert["accountUuid"] + "|" + wtag, wert["amount"])])
        p = r["proposals"][0]
        r = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge, approve={p["key"]: {"shown": p["amount"]}})
        self.assertEqual(r["written"], 1)
        back = [t for t in txs if wtag in (t.get("purpose") or "") and t["accountUuid"] == wert["accountUuid"]]
        self.assertEqual([(t["amount"], t["bookingDate"]) for t in back], [(wert["amount"], wert["bookingDate"])])
        # changed there: the difference back on its day
        back[0]["amount"] = round(back[0]["amount"] + 50, 2); acc["balance"][0][0] = round(acc["balance"][0][0] + 50, 2)
        r = core.run_once(self.store, cfg, TODAY, dry=True, force=True, bridge_factory=MockBridge)
        self.assertEqual([(p["amount"], p["date"]) for p in r["proposals"]], [(-50.0, p["date"])])

    def test_mirror_books_new_at_once_but_older_only_with_approval(self):
        """Account mirror with "Book fully automatically": what was there before the mirror was set up waits for your approval
        (it may be in the other account by hand already, on another day); what is booked afterwards is mirrored at once."""
        cfg = core.merged_config(self.store.load("config.json")); cfg["dry_run"] = False
        self.store.save("state.json", {})              # Kontor looks for the first time: what is there now is older
        cfg["companies"][1] = {"area": F.uid("gb"), "retroactive_from": "all"}
        cfg["account_mirrors"] = [{"a": F.uid("priv.bet.gb") + " | Beteiligung an Beta GbR", "b": F.uid("gb.kap.a") + " | Kapitalkonto A", "from_date": "all"}]
        txs = MockBridge.state["txs"]
        old = F.tx("gb.kap.a", date(2026, 9, 1), -5000.0, "Ich", "Einlage alt"); txs.append(old)
        r = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge)
        self.assertEqual(r["status"], "ok", r)
        gk = [t for t in txs if "#kontor-gk-" in (t.get("purpose") or "")]
        self.assertEqual(gk, [])                                           # the older one: not booked on its own
        wait = [p for p in r["proposals"] if p["kind"] == "mirror"]
        self.assertTrue(r["dry_run"]); self.assertEqual([(p["retroactive"], p["amount"], p["counterparty"]) for p in wait], [(True, 5000.0, "Beta GbR")])
        self.assertGreaterEqual(self.store.load("state.json")["seen"]["id"], old["id"])
        # booked after the mirror was set up: mirrored at the next sync without asking; the older one keeps waiting
        new = F.tx("gb.kap.a", TODAY, 300.0, "Ich", "Entnahme neu"); txs.append(new)
        r = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge)
        gk = [t for t in txs if "#kontor-gk-" in (t.get("purpose") or "")]
        self.assertEqual([(t["amount"], t["accountUuid"], t["name"]) for t in gk], [(-300.0, F.uid("priv.bet.gb"), "Beta GbR")])
        self.assertIn("Entnahme neu · gespiegelt von Kapitalkonto A · #kontor-gk-%d" % new["id"], gk[0]["purpose"])
        self.assertEqual([p["amount"] for p in r["proposals"] if p["kind"] == "mirror"], [5000.0])
        # approved: booked; nothing mirrored back, nothing twice
        key = next(p["key"] for p in r["proposals"] if p["kind"] == "mirror")
        r = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge, approve={key: {}})
        self.assertEqual(len([t for t in txs if "#kontor-gk-" in (t.get("purpose") or "")]), 2)
        r = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge)
        self.assertEqual(len([t for t in txs if "#kontor-gk-" in (t.get("purpose") or "")]), 2)
        self.assertFalse([p for p in r["proposals"] if p["kind"] == "mirror" and r["dry_run"]])         # no mirrored booking waits
        # entered by hand on the other side 12 days before (no pair: too far apart): a new booking is not mirrored on its own,
        # it waits with a note where the possible counterpart is
        txs.append(F.tx("priv.bet.gb", TODAY - timedelta(days=12), 700.0, "Beta GbR", "von Hand vorher"))
        txs.append(F.tx("gb.kap.a", TODAY, -700.0, "Ich", "von Hand, Eingang"))
        r = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge)
        self.assertEqual(len([t for t in txs if "#kontor-gk-" in (t.get("purpose") or "")]), 2)          # nothing booked on its own
        wait = [p for p in r["proposals"] if p["kind"] == "mirror" and abs(p["amount"]) == 700.0 and p["note"]]
        self.assertEqual(len(wait), 2)
        self.assertEqual(sorted(any(d in p["note"] for d in [TODAY.strftime("%d.%m.%Y")]) for p in wait), [False, True])
        self.assertTrue(any((TODAY - timedelta(days=12)).strftime("%d.%m.%Y") in p["note"] for p in wait))       # each names the other's day
        self.assertFalse([w for w in r["warnings"] if "Original" in w])
        # the original deleted in MoneyMoney: a note to delete the mirrored booking too (Kontor deletes nothing)
        txs.remove(new)
        acc = next(a for a in MockBridge.state["accounts"] if a["uuid"] == F.uid("gb.kap.a")); acc["balance"][0][0] = round(acc["balance"][0][0] - 300.0, 2)
        n = len(txs)
        r = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge)
        self.assertTrue([w for w in r["warnings"] if "kein Original mehr" in w], r["warnings"]); self.assertEqual(len(txs), n)

    def test_failing_rules_book_nothing_and_stop_nothing_else(self):
        """Something unexpected inside the rules: nothing is booked, the mark of the last check stays, the run itself goes on
        (reading, the report) and says so; the next sync tries again."""
        cfg = core.merged_config(self.store.load("config.json"))
        core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge)
        before = self.store.load("state.json"); n = len(MockBridge.state["txs"])
        real = core.plan_all

        def boom(*a, **k):
            raise RuntimeError("unerwartet")
        core.plan_all = boom
        try:
            MockBridge.state["txs"].append(F.tx("ga.kk", TODAY, -99.0, "x", "y"))        # something to do: the company is worth less
            kk = next(a for a in MockBridge.state["accounts"] if a["uuid"] == F.uid("ga.kk")); kk["balance"][0][0] = round(kk["balance"][0][0] - 99.0, 2)
            with self.assertLogs(level="ERROR") as cm:
                r = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge)
        finally:
            core.plan_all = real
        self.assertEqual(r["status"], "ok"); self.assertEqual(r["written"], 0); self.assertEqual(len(MockBridge.state["txs"]), n + 1)
        self.assertTrue(any("nichts gebucht" in w for w in r["warnings"]), r["warnings"])
        self.assertNotIn("unerwartet", "".join(cm.output))                            # the log names the kind and place, no contents
        after = self.store.load("state.json")
        self.assertEqual(after["seen"], before["seen"]); self.assertIsNone(after["fingerprint"])
        self.assertTrue(self.store.load("dataset.json").get("areas"))                # the report was built all the same
        r = core.run_once(self.store, cfg, TODAY, dry=False, force=False, bridge_factory=MockBridge)      # the next sync: again
        self.assertEqual(r["status"], "ok"); self.assertEqual(r["written"], 1)

    def test_settings_of_the_wrong_kind_are_dropped(self):
        """A configuration changed by hand or imported with the wrong kind of value somewhere: dropped when loaded, nothing fails."""
        cfg = self.store.load("config.json")
        cfg["loans"].append("kein Darlehen"); cfg["loans"][0]["source_accounts"] = "nur ein Text"; cfg["loans"].append({"name": 5, "from_date": "2026-13-45"})
        cfg["companies"] = [None, {"area": F.uid("ga"), "participation": 12, "threshold": "viel"}]
        cfg["account_mirrors"] = [3, {"a": [], "b": F.uid("ga.kap.a")}]
        cfg["areas"].append(7); cfg["balance"] = "kaputt"; cfg["fetch"] = {"offline": 4}
        m = core.merged_config(cfg)
        self.assertEqual(len(m["loans"]), 2); self.assertEqual(m["loans"][0]["source_accounts"], ["nur ein Text"]); self.assertFalse(m["loans"][1]["active"])
        self.assertEqual(m["companies"], [{"area": F.uid("ga"), "participation": "", "threshold": 0.01}])
        self.assertEqual(m["account_mirrors"], [{"a": "", "b": F.uid("ga.kap.a"), "from_date": ""}])      # incomplete: the check names it, nothing books
        self.assertEqual(m["balance"]["inactive_months"], 12); self.assertEqual(m["fetch"]["offline"], [])
        r = core.run_once(self.store, m, TODAY, dry=True, force=True, bridge_factory=MockBridge)
        self.assertEqual(r["status"], "ok")
        led = core.fetch(MockBridge(True), m, TODAY)
        self.assertTrue(core.check_config(led, [], m))                                  # named, not crashed
        # the sync's schedule: whole numbers within limits and a switch -- anything else is the default (a text there stopped the
        # timer for good and reached the pages as it was); a position that is none is dropped (a note of yours, "_...", stays)
        bad = '"><img src=x onerror=alert(1)>'
        S = lambda **k: core.merged_config({"schedule": k})["schedule"]
        self.assertEqual(S(interval_minutes=bad, full_read_days=bad, automatic="ja"), {"interval_minutes": 30, "automatic": True, "full_read_days": 30})
        self.assertEqual(S(interval_minutes=45, full_read_days=7, automatic=False), {"interval_minutes": 45, "automatic": False, "full_read_days": 7})
        self.assertEqual(S(interval_minutes=1, full_read_days=3650), {"interval_minutes": 1, "automatic": True, "full_read_days": 3650})       # the limits themselves
        for v in (0, -5, 100001, 2.5, True, None, [30], "30"):
            self.assertEqual(S(interval_minutes=v)["interval_minutes"], 30, v)
        for v in (0, 3651, 1.0, False, None, "7"):
            self.assertEqual(S(full_read_days=v)["full_read_days"], 30, v)
        for v in (1, 0, "true", None):
            self.assertIs(S(automatic=v)["automatic"], True, v)
        self.assertEqual(core.merged_config({"schedule": "oft"})["schedule"], core.DEFAULT_CONFIG["schedule"])
        roles = core.merged_config({"balance": {"roles": {"a | Giro": bad, "b | Depot": "securities", "c | Haus": "Immobilien", "d | X": 5, "_merke": "meins"}}})["balance"]["roles"]
        self.assertEqual(roles, {"b | Depot": "securities", "_merke": "meins"})
        # several IBANs for a loan's payments (the rules read a list): the check reads them too -- each one checked, nothing fails
        import rules
        loan = config_for_test()["loans"][0]
        two = core.merged_config({"loans": [dict(loan, detection={"counter_iban": [F.SELLER_IBAN, "DE02 1203 0000 0000 2020 51"]})]})
        self.assertEqual(two["loans"][0]["detection"]["counter_iban"], [F.SELLER_IBAN, "DE02 1203 0000 0000 2020 51"])
        self.assertFalse([f for f in core.check_config(led, [], two) if f["severity"] == "error"])
        self.assertTrue(rules.plan_all(led.fork(), two, TODAY).proposals)
        odd = core.merged_config({"loans": [dict(loan, detection={"counter_iban": [F.SELLER_IBAN, "keine IBAN"]})]})
        self.assertEqual([f["text"] for f in core.check_config(led, [], odd) if f["severity"] == "error"], ["Darlehen „Verkäuferdarlehen“: „keineIBAN“ ist keine IBAN."])
        none = core.merged_config({"loans": [dict(loan, detection={"counter_iban": []})]})
        self.assertIn("Darlehen „Verkäuferdarlehen“: Erkennung braucht die IBAN der Gegenpartei oder einen Text.", [f["text"] for f in core.check_config(led, [], none)])
        # what is kept per category, account or property: a text or a list in its place is dropped, an entry that is no text too
        # (reading a package with one failed: "'str' object has no attribute 'items'")
        m = core.merged_config({"tax": {"property_loans": "x", "positions": [1], "depreciation": "viel", "entities": "A"},
                                "cashflow": {"category_to_account": [1], "positions": "x"}, "real_estate": [{"id": "i", "name": "n", "loan_accounts": ["a"]}]})
        self.assertEqual((m["tax"]["property_loans"], m["tax"]["positions"], m["tax"]["depreciation"], m["tax"]["entities"]), ({}, {}, {}, []))
        self.assertEqual((m["cashflow"]["category_to_account"], m["cashflow"]["positions"], m["real_estate"][0]["loan_accounts"]), ({}, {}, {}))
        m = core.merged_config({"tax": {"property_loans": {"a | Darlehen": "Parkweg", "b": 5}, "entities": ["A", 3, {"group": "g"}]},
                                "cashflow": {"category_to_account": {"Sparen": "c | Depot", "x": None}, "positions": {"Wohnen": "housing", "y": ["z"]}},
                                "real_estate": [{"id": "i", "name": "n", "loan_accounts": {"L": "d | Darlehen", "M": 7}}]})
        self.assertEqual((m["tax"]["property_loans"], m["tax"]["entities"], m["cashflow"]["category_to_account"], m["cashflow"]["positions"], m["real_estate"][0]["loan_accounts"]),
                         ({"a | Darlehen": "Parkweg"}, ["A", {"group": "g"}], {"Sparen": "c | Depot"}, {"Wohnen": "housing"}, {"L": "d | Darlehen"}))
        for odd in ({"tax": {"property_loans": "x"}}, {"tax": {"property_loans": [1, 2]}}, {"cashflow": {"category_to_account": "x"}}, {"cashflow": {"category_to_account": [1]}},
                    {"cashflow": {"positions": 5}}, {"tax": {"entities": [5, None]}}, {"real_estate": [{"id": "i", "name": "n", "loan_accounts": ["a"]}]},
                    {"loans": "x"}, {"areas": [{"id": "a", "name": "A", "accounts": "x"}]}, {"account_mirrors": "x"}, {"balance": {"accounts_mapping": {"a": "b"}}}):
            for mode in ("merge", "replace"):
                got, _, _ = core.import_package(core.merged_config({}), {"kontor_package": 1, "name": "x", "config": odd}, led, mode)      # read, nothing fails
                self.assertIsInstance(core.check_config(led, [], got), list, odd)

    def test_run_progress(self):
        """Reading, rules, then each booking (n of m) -- what the interface shows while a run goes on."""
        steps = []
        cfg = core.merged_config(self.store.load("config.json"))
        res = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge, progress=lambda *a: steps.append(a))
        self.assertEqual(steps[:2], [("read", 0, 0), ("rules", 0, 0)])
        booking = [x for x in steps if x[0] == "buchen"]
        self.assertEqual(len(booking), res["booked_count"]); self.assertEqual([x[1] for x in booking], list(range(res["booked_count"])))
        self.assertEqual({x[2] for x in booking}, {res["booked_count"]}); self.assertEqual(res["booked_count"], res["written"])

    def test_report_progress_names_the_area_in_your_language(self):
        """What the page shows while the report is built: the steps inside an area said "Bereich …" in the English pages too."""
        import i18n
        cfg = core.merged_config(self.store.load("config.json"))
        led = core.fetch(MockBridge(True), cfg, TODAY)
        said = []
        try:
            i18n.set_lang("en")
            core.build_report(self.store, led, cfg, {}, TODAY, [], progress=lambda f, t: said.append(t))
        finally:
            i18n.set_lang("de")
        self.assertTrue([t for t in said if t.startswith("Area ") and ": " in t], said[:6])
        self.assertFalse([t for t in said if "Bereich" in t])

    def test_run_twice_then_dataset(self):
        cfg = core.merged_config(self.store.load("config.json"))
        res = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge)
        self.assertEqual(res["status"], "ok", res)
        self.assertEqual(res["written"], 24)      # 11 Tilgung + 11 Zins + 2 Wert -- nothing else: the payments are never touched
        self.assertFalse([w for b in MockBridge.instances for w in b.written if w[0] == "set"])
        self.assertEqual(len(res["proposals"]), 24)
        vd = [a for a in MockBridge.state["accounts"] if a["name"] == "Verkäuferdarlehen"][0]["balance"][0][0]
        self.assertAlmostEqual(vd, -1200000 + 11 * 6000 - 11 * 3000, 2)
        res2 = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge)
        self.assertEqual(res2["written"], 0)
        self.assertEqual(core.run_once(self.store, cfg, TODAY, dry=False, force=False, bridge_factory=MockBridge)["status"], "unchanged")
        cfg2 = copy.deepcopy(cfg); cfg2["companies"][0]["threshold"] = 5          # changed rules: checked again without a change in MoneyMoney
        self.assertEqual(core.run_once(self.store, cfg2, TODAY, dry=True, force=False, bridge_factory=MockBridge)["status"], "ok")
        self.assertEqual(core.run_once(self.store, cfg2, TODAY + timedelta(days=1), dry=True, force=False, bridge_factory=MockBridge)["status"], "ok")   # a new day too
        # Kontor's bookings are recognised by their marks: 24, the payments themselves carry none
        txs = MockBridge.state["txs"]
        self.assertEqual(len([t for t in txs if TAG_RE.search(t.get("purpose") or "")]), 24)
        # deleted in MoneyMoney: missing again, so proposed again -- older than the last check, so it waits for you even when
        # booking fully automatically; one whose mark you removed counts as interest you booked yourself
        zins = [t for t in txs if "#kontor-zins-" in (t.get("purpose") or "")]
        gone = zins[0]; txs.remove(gone)
        vd = next(a for a in MockBridge.state["accounts"] if a["uuid"] == gone["accountUuid"]); vd["balance"][0][0] = round(vd["balance"][0][0] - gone["amount"], 2)
        zins[1]["purpose"] = zins[1]["purpose"].replace("#kontor-zins-", "#geaendert-")
        res3 = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge)
        tag = re.findall(r"#kontor-zins-[0-9-]+", gone["purpose"])[0]
        self.assertEqual(res3["written"], 1)              # the participation follows the company's value at once (today)
        self.assertTrue(res3["dry_run"]); self.assertTrue(any("selbst gebucht" in h for h in res3["hints"]))
        wait = {p["tag"]: p for p in res3["proposals"]}
        self.assertTrue(wait[tag]["retroactive"])            # the interest waits for you; approved, today's value follows it
        self.assertEqual(sorted(p["kind"] for p in res3["proposals"]), ["interest", "value"])
        res4 = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge,
                             approve={p["key"]: {"shown": p["amount"]} for p in res3["proposals"]})
        self.assertEqual(res4["written"], 2); self.assertFalse(res4["dry_run"])
        self.assertEqual(core.run_once(self.store, cfg, TODAY, dry=True, force=True, bridge_factory=MockBridge)["proposals"], [])
        # a value adjustment deleted in MoneyMoney: proposed again on its day (the same mark, free again), approved with the
        # amount shown
        wert = [t for t in txs if "#kontor-wert-" in (t.get("purpose") or "")][0]; txs.remove(wert)
        acc = next(a for a in MockBridge.state["accounts"] if a["uuid"] == wert["accountUuid"]); acc["balance"][0][0] = round(acc["balance"][0][0] - wert["amount"], 2)
        r5 = core.run_once(self.store, cfg, TODAY, dry=True, force=True, bridge_factory=MockBridge)
        w5 = [p for p in r5["proposals"] if p["kind"] == "value"]; self.assertEqual(len(w5), 1)
        wtag = TAG_RE.search(wert["purpose"]).group(0)
        self.assertEqual(w5[0]["key"], wert["accountUuid"] + "|" + wtag); self.assertAlmostEqual(w5[0]["amount"], wert["amount"], 2)
        r6 = core.run_once(self.store, cfg, TODAY, dry=False, force=True, bridge_factory=MockBridge, approve={w5[0]["key"]: {"shown": w5[0]["amount"]}})
        self.assertEqual(r6["written"], 1)
        again = [t for t in txs if wtag in (t.get("purpose") or "") and t["accountUuid"] == wert["accountUuid"]]
        self.assertEqual(len(again), 1); self.assertEqual(again[0]["amount"], wert["amount"]); self.assertEqual(again[0]["bookingDate"], wert["bookingDate"])
        ds = self.store.load("dataset.json")
        self.assertEqual(ds["main_area"], F.uid("priv"))
        self.assertEqual(set(ds["area_names"].values()), {"Privat", "Alpha GbR", "Beta GbR"})
        self.assertIn("tax", ds); self.assertIn("accounts", ds); self.assertIn("depots", ds)
        self.assertEqual(ds["depots"][0]["name"], "Depot"); self.assertAlmostEqual(ds["depots"][0]["sum"], 85000.0, 2)
        self.assertTrue(any(abs(v - 1500.0) < 0.01 for v in ds["budgets"].values()), ds["budgets"])
        b = ds["areas"][ds["main_area"]]
        self.assertEqual(b["area"]["name"], "Privat")
        secs = {s["name"]: {z["row"]: z for z in s["rows"]} for s in b["cashflow"]["sections"]}
        self.assertAlmostEqual(secs["financing"]["Darlehen Lindenstraße / Tilgung"]["amounts"]["2026-10"], -600.0, 2)
        self.assertAlmostEqual(secs["financing"]["Darlehen Lindenstraße / Zinsen"]["amounts"]["2026-10"], -900.0, 2)
        self.assertAlmostEqual(secs["investing"]["Einlage/Entnahme Alpha GbR"]["amounts"]["2026-06"], -10000.0, 2)
        # GbR-Bereich: Mieteinnahmen in den Einnahmen, Verkaeuferdarlehen in der Finanzierung
        g = ds["areas"][F.uid("ga")]
        gs = {s["name"]: {z["row"]: z for z in s["rows"]} for s in g["cashflow"]["sections"]}
        self.assertIn("Vermietung", gs["income"])                                     # the position, its categories inside
        self.assertTrue(any("Mieteinnahmen" in d["category"] for d in gs["income"]["Vermietung"]["details"]))
        self.assertTrue(any("Verkäuferdarlehen" in k for k in gs["financing"]), list(gs["financing"]))
        # Umsatzliste ohne Gegen-IBAN
        ums = self.store.load("transactions.json")
        self.assertTrue(len(ums) > 300); self.assertNotIn("accountNumber", json.dumps(ums)); self.assertNotIn(F.SELLER_IBAN, json.dumps(ums))
        self.assertTrue(all(set(u) >= {"id", "account", "entity", "date", "amount", "category"} for u in ums))
        with open(self.store.path("dataset.json"), "rb") as fh:
            raw = fh.read()
        self.assertTrue(raw.startswith(b"MMT1")); self.assertNotIn(b"Privat", raw)

    def test_dry_run_writes_nothing(self):
        cfg = core.merged_config(self.store.load("config.json"))
        with self.assertLogs(level="DEBUG") as cm:
            res = core.run_once(self.store, cfg, TODAY, dry=True, force=True, bridge_factory=MockBridge)
        self.assertEqual(res["written"], 0); self.assertEqual(len(res["proposals"]), 24)
        # the plain-text log holds no amounts, payees, purposes or account names of the bookings
        logtext = "\n".join(cm.output)
        for p in res["proposals"]:
            self.assertNotIn(p["text"], logtext); self.assertNotIn(fmt_eur(p["amount"]), logtext)
        self.assertNotIn("Verkäuferdarlehen", logtext); self.assertNotIn("€", logtext)
        vd = [a for a in MockBridge.state["accounts"] if a["name"] == "Verkäuferdarlehen"][0]["balance"][0][0]
        self.assertEqual(vd, -1200000.0)
        self.assertTrue(any("Freigabe" in w for w in self.store.load("dataset.json")["warnings"]))

    def test_tax_report(self):
        led = Ledger(accounts_from_export(MockBridge.state["accounts"]), tx_from_export(MockBridge.state["txs"]))
        cfg = core.merged_config(config_for_test())
        t = build_tax(led, cfg, TODAY)
        pb = [e for e in t["entities"] if e["name"] == "Alpha GbR"][0]
        self.assertEqual(pb["kind"], "gbr"); self.assertEqual(pb["share"], 0.4)
        j = pb["years"]["2026"]
        self.assertIn("Parkweg", j["properties_list"])
        o = j["properties_list"]["Parkweg"]
        self.assertAlmostEqual(o["kinds"]["Mieteinnahmen"], 11 * 9500.0, 2)
        self.assertAlmostEqual(o["kinds"]["Hausgeld"], -11 * 800.0, 2)
        self.assertEqual(o["depreciation"], 40000.0)
        self.assertAlmostEqual(o["result"], 11 * 9500 - 11 * 800 - 40000, 2)
        self.assertAlmostEqual(o["share_result"], round(o["result"] * 0.4, 2), 2)
        priv = [e for e in t["entities"] if e["name"] == "Privat"][0]["years"]["2026"]
        self.assertIn("Anlage N (Arbeitslohn)", priv["positions"])
        self.assertAlmostEqual(priv["positions"]["Anlage N (Arbeitslohn)"]["amount"], 11 * 6500.0, 2)
        self.assertFalse(any("Umbuchung" in k["path"] for p in priv["positions"].values() for k in p["categories"]))
        # a property's price, its purchase costs and a deposit below the rental category: no income and no expense -- nowhere (they
        # were left out of the property's figures, but stood in "Anlage V" and in the year's expenses: -289,000 for 11,000)
        self.assertEqual((j["positions"]["Anlage V (Vermietung)"]["amount"], j["sum_income"], j["sum_expenses"]), (95700.0, 104500.0, -8800.0))
        extra = [F.tx("ga.kk", date(2026, 3, 2), -300000.0, "Verkäufer", "Kaufpreis", "Vermietung\\Parkweg\\Kaufpreis"),
                 F.tx("ga.kk", date(2026, 3, 3), -21000.55, "Notar", "Grunderwerbsteuer", "Vermietung\\Parkweg\\Kaufnebenkosten"),
                 F.tx("ga.kk", date(2026, 3, 4), 2400.0, "Mieter", "Kaution", "Vermietung\\Parkweg\\Kaution")]
        led2 = Ledger(accounts_from_export(MockBridge.state["accounts"]), tx_from_export(MockBridge.state["txs"] + extra))
        j2 = [e for e in build_tax(led2, cfg, TODAY)["entities"] if e["name"] == "Alpha GbR"][0]["years"]["2026"]
        self.assertEqual(j2["properties_list"]["Parkweg"], j["properties_list"]["Parkweg"])
        self.assertEqual((j2["positions"]["Anlage V (Vermietung)"]["amount"], j2["sum_income"], j2["sum_expenses"]), (95700.0, 104500.0, -8800.0))
        aside = j2["positions"]["Vermietung: Kauf und Kaution (weder Einnahme noch Ausgabe)"]
        self.assertEqual((aside["amount"], sorted(c["path"].split(" / ")[-1] for c in aside["categories"])), (-318600.55, ["Kaufnebenkosten", "Kaufpreis", "Kaution"]))
        self.assertEqual(round(sum(p["amount"] for p in j2["positions"].values()), 2), round(sum(c["amount"] for c in j2["categories"]), 2))     # every category in one group

    def test_property_actuals_leave_out_other_currencies(self):
        """Immobilien -> Soll/Ist: an account kept in another currency is in no euro figure (1,000 EUR and 9,500 USD of rent were
        10,500; a USD loan was a remaining debt in euros) -- its bookings are left out, the remaining debt is unknown with such a
        loan account, and the accounts are named."""
        from report import account_roles

        def actual(foreign):
            raw = F.accounts_raw({"ga.vd": -5000.0, "gb.d1": -70000.0})
            for a in raw:
                if a["uuid"] in [F.uid(k) for k in foreign]:
                    a["currency"], a["balance"] = "USD", [[a["balance"][0][0], "USD"]]
            led = Ledger(accounts_from_export(raw), tx_from_export([
                F.tx("ga.kk", date(2026, 3, 1), 1000.0, "Mieter", "Miete", "Vermietung\\Parkweg\\Mieteinnahmen"),
                F.tx("ga.kk", date(2026, 3, 5), -120.5, "Verwaltung", "Hausgeld", "Vermietung\\Parkweg\\Hausgeld"),
                F.tx("gb.kk", date(2026, 3, 2), 9500.0, "Tenant", "Rent", "Vermietung\\Parkweg\\Mieteinnahmen"),
                F.tx("gb.kk", date(2026, 3, 6), -300.0, "Manager", "Fee", "Vermietung\\Parkweg\\Hausgeld"),
                F.tx("ga.vd", date(2026, 3, 3), -70.0, "Bank", "Zinsen"), F.tx("gb.d1", date(2026, 3, 4), -210.25, "Bank", "Zinsen")]))
            im = {"id": "p1", "name": "Parkweg", "category": "Vermietung\\Parkweg", "loan_accounts": {"L": F.uid("ga.vd"), "M": F.uid("gb.d1")}}
            cfg = core.merged_config({"real_estate": [im]})
            res = {"years": [{"year": 2026, "rent": 0, "costs": 0, "reserve": 0, "interest": 0, "remaining_debt": 0}]}
            row = core.immo_soll_ist(led, cfg, im, res, account_roles(led, cfg), TODAY)[0]
            return tuple(row[k] for k in ("rent_actual", "costs_actual", "interest_actual", "remaining_debt_actual", "foreign"))
        self.assertEqual(actual([]), (10500.0, -420.5, -280.25, 75000.0, []))
        self.assertEqual(actual(["gb.kk"]), (1000.0, -120.5, -280.25, 75000.0, ["Stadtbank Kontokorrent"]))
        self.assertEqual(actual(["gb.kk", "ga.vd"]), (1000.0, -120.5, -210.25, None, ["Stadtbank Kontokorrent", "Verkäuferdarlehen"]))
        self.assertEqual(actual(["ga.vd", "gb.d1"]), (10500.0, -420.5, 0.0, None, ["Darlehen Beta fest", "Verkäuferdarlehen"]))

    def test_check_config_findings(self):
        led = Ledger(accounts_from_export(MockBridge.state["accounts"]), tx_from_export(MockBridge.state["txs"]))
        cfg = core.merged_config(config_for_test())
        f = core.check_config(led, MockBridge().export_categories(), cfg)
        self.assertFalse([x for x in f if x["severity"] == "error"], f)
        cfg["loans"][0]["loan_account"] = F.uid("priv.giro") + " | Hausbank Giro"
        f = core.check_config(led, [], cfg)
        self.assertTrue(any(x["severity"] == "error" and "Bankanbindung" in x["text"] for x in f))

    def test_a_package_never_carries_links_to_files(self):
        """The settings package is for someone else: the files linked to a property are paths on this Mac (they name its user)
        -- they do not go out with it, and a package brings none in (they would point Kontor at any file here)."""
        calc = {"id": "k1", "name": "Basis", "active": True, "inputs": {"name": "Haus", "purchase_price": 100000, "transfer_date": "2026-01-01"}}
        doc = {"id": "d1", "title": "Kaufvertrag", "path": "/Users/x/Documents/Kaufvertrag.pdf", "kind": "Vertrag", "added": "2026-10-01 10:00"}
        mine = core.merged_config(dict(config_for_test(), real_estate=[
            {"id": "im1", "name": "Haus", "calcs": [calc], "documents": [doc], "notes": ""}, {"id": "im2", "name": "Hof", "calcs": [], "documents": []}]))
        pkg = core.export_package(mine, "Vorlage")
        txt = json.dumps(pkg, ensure_ascii=False)
        self.assertEqual([im["name"] for im in pkg["config"]["real_estate"]], ["Haus", "Hof"])
        self.assertNotIn("documents", txt); self.assertNotIn("Kaufvertrag", txt); self.assertNotIn("/Users/", txt)
        self.assertEqual(mine["real_estate"][0]["documents"], [doc])            # (the settings themselves: untouched)
        there = {"kontor_package": 1, "name": "x", "config": {"real_estate": [
            {"id": "im1", "name": "Haus neu", "calcs": [calc], "documents": [dict(doc, path="/etc/hosts")]},
            {"id": "im7", "name": "Scheune", "calcs": [], "documents": [dict(doc, path="/Applications/Calculator.app")]}]}}
        for mode in ("merge", "replace"):
            got, _, _ = core.import_package(mine, there, None, mode)
            by = {im["id"]: im for im in got["real_estate"]}
            self.assertEqual((by["im1"]["name"], by["im1"]["documents"]), ("Haus neu", [doc]), mode)      # a property that was here: its own links stay
            self.assertFalse(by["im7"].get("documents"), mode)                  # a new one: none
            self.assertNotIn("/etc/hosts", json.dumps(got)); self.assertNotIn("Calculator", json.dumps(got))
            self.assertEqual("im2" in by, mode == "merge")
        got, _, _ = core.import_package(mine, {"kontor_package": 1, "config": {"schedule": {"interval_minutes": 45}}}, None, "merge")
        self.assertEqual(got["real_estate"][0]["documents"], [doc])             # (a package without properties: nothing of them changes)
        # lists of a section added to yours, each once -- a table among them too (3.18.1: tax.entities with one stopped the import,
        # "unhashable type: 'dict'"); the transfer categories as texts only
        mine2 = core.merged_config({"tax": {"entities": ["GbR", {"group": "g"}]}, "cashflow": {"transfer_categories": ["Umbuchung"]}})
        got, _, _ = core.import_package(mine2, {"kontor_package": 1, "config": {"tax": {"entities": [{"group": "g"}, {"group": "h"}, "GbR"]},
                                                                                "cashflow": {"transfer_categories": ["Umbuchung", {"x": 1}, "Übertrag"]}}}, None, "merge")
        self.assertEqual(got["tax"]["entities"], ["GbR", {"group": "g"}, {"group": "h"}])
        self.assertEqual(got["cashflow"]["transfer_categories"], ["Umbuchung", "Übertrag"])

    def test_package_roundtrip_and_mapping(self):
        led = Ledger(accounts_from_export(MockBridge.state["accounts"]), tx_from_export(MockBridge.state["txs"]))
        cfg = core.merged_config(config_for_test())
        pkg = core.export_package(cfg, "Test", strip_uuids=True, ledger=led)
        self.assertEqual(pkg["kontor_package"], 1)
        txt = json.dumps(pkg, ensure_ascii=False)
        self.assertNotIn(F.uid("ga.vd"), txt); self.assertNotIn("ui", pkg["config"]); self.assertIn("Verkäuferdarlehen", txt)
        new_cfg, unresolved, report = core.import_package(core.merged_config({}), pkg, led, "merge")
        self.assertEqual(unresolved, [], unresolved)
        self.assertEqual(new_cfg["loans"][0]["loan_account"].split(" | ")[0], F.uid("ga.vd"))
        self.assertEqual(len(new_cfg["companies"]), 2)
        # what Kontor may write into MoneyMoney without asking does not travel: not out, and not in (a package from elsewhere)
        self.assertNotIn("dry_run", pkg["config"])
        loud = copy.deepcopy(pkg); loud["config"].update(dry_run=False)
        for mode in ("merge", "replace"):
            got, _, _ = core.import_package(core.merged_config({"dry_run": True}), loud, led, mode)
            self.assertTrue(got["dry_run"], mode)
            # ... and what you set here stays, also when a package replaces everything else
            got, _, _ = core.import_package(core.merged_config({"dry_run": False, "receipts": {"folder": "~/Belege", "folder_confirmed": True}}), pkg, led, mode)
            self.assertEqual((got["dry_run"], got["receipts"]["folder"], got["receipts"]["folder_confirmed"]), (False, "~/Belege", True), mode)
        # a number that is none in a file written by hand: the default, so the service starts
        self.assertEqual([core.merged_config({"ui": {"lock_minutes": v, "port": p}})["ui"][k] for v, p, k in
                          (("", 8765, "lock_minutes"), (True, 8765, "lock_minutes"), (0, 8765, "lock_minutes"), (20, 8765, "lock_minutes"), (15, "x", "port"), (15, 80, "port"), (15, 9000, "port"))],
                         [15, 15, 15, 20, 8765, 8765, 9000])
        pkg2 = copy.deepcopy(pkg); pkg2["config"]["loans"][0]["loan_account"] = "Darlehen Fremd"
        _, unresolved, _ = core.import_package(core.merged_config({}), pkg2, led, "merge")
        self.assertEqual(len(unresolved), 1); self.assertEqual(unresolved[0]["label"], "Darlehen Fremd")
        new_cfg, unresolved, _ = core.import_package(core.merged_config({}), pkg2, led, "merge", {"Darlehen Fremd": F.uid("ga.vd") + " | Verkäuferdarlehen"})
        self.assertEqual(unresolved, []); self.assertIn(F.uid("ga.vd"), new_cfg["loans"][0]["loan_account"])
        again, _, _ = core.import_package(new_cfg, pkg, led, "merge")
        self.assertEqual(len(again["loans"]), 1)
        # a package with the wrong kind of value: it replaces no setting of yours (the sync went on with yours, not with a text),
        # and a property's calculation goes through the same check as when saved on the page -- one that fails it is left out, named
        bad = '"><img src=x onerror=alert(1)>'
        calc = lambda share: {"id": "k%s" % share, "name": "Basis", "active": True, "inputs": {
            "name": "Haus", "purchase_price": 100000, "transfer_date": "2026-01-01", "partners": [{"name": "A", "share_percent": share, "tax_rate_percent": 42}]}}
        odd = {"kontor_package": 1, "name": "x", "config": {
            "schedule": {"interval_minutes": bad, "full_read_days": bad, "automatic": "yes"}, "balance": {"roles": {"a | Giro": bad}},
            "real_estate": [{"id": "i1", "name": "Haus", "calcs": [calc(bad), calc(100), {"id": "k3"}, "x", calc("100")]}, "kein Objekt", {"id": "i2", "name": "Hof", "calcs": "x"}]}}
        mine = core.merged_config({"schedule": {"interval_minutes": 45, "full_read_days": 7, "automatic": False}})
        got, _, report = core.import_package(mine, odd, None, "merge")
        self.assertEqual(got["schedule"], {"interval_minutes": 45, "automatic": False, "full_read_days": 7}); self.assertEqual(got["balance"]["roles"], {})
        self.assertEqual([[k["inputs"]["partners"][0]["share_percent"] for k in im["calcs"]] for im in got["real_estate"]], [[100, "100"], []])
        self.assertEqual(len([r for r in report if r.startswith("Immobilie Haus: Kalkulation ausgelassen")]), 3)
        self.assertNotIn(bad, json.dumps(got))
        got, _, _ = core.import_package(mine, odd, None, "replace")
        self.assertEqual(got["schedule"], core.DEFAULT_CONFIG["schedule"]); self.assertNotIn(bad, json.dumps(got))
        import realestate
        for im in got["real_estate"]:                        # what stayed can be worked out
            for k in im["calcs"]:
                self.assertIn("figures", realestate.berechne(k["inputs"], TODAY))

    def test_diagnose_masks(self):
        cfg = core.merged_config(self.store.load("config.json"))
        core.run_once(self.store, cfg, TODAY, dry=True, force=True, bridge_factory=MockBridge)
        with open(os.path.join(self.dir, "kontor.log"), "w") as f:
            f.write("2026-11-04 INFO Lauf fuer Stadtbank Kontokorrent IBAN DE02701500000000594937 Saldo 1234567\n")
        txt = core.diagnose(self.store, self.dir, cfg, {"version": "x"}, mask_names=True)
        self.assertNotIn("DE02701500000000594937", txt); self.assertNotIn(F.SELLER_IBAN, txt)
        self.assertNotIn("Stadtbank Kontokorrent", txt); self.assertIn("Konto", txt)
        self.assertNotIn("1234567", txt)

    def test_update_check_offline(self):
        info = updates.check("stecrz/Kontor")
        self.assertIn("current", info)
        self.assertTrue(info["error"] or info["available"])
        with self.assertRaises(ValueError):
            updates._get("https://evil.example/x.zip")

    def test_update_check_uses_archive_urls(self):
        """Quelle ist VERSION im Hauptzweig (Tags nicht noetig); Archiv ueber github.com/.../archive (nicht API-Zipball, 415).
        Ohne lesbare VERSION: Release, sonst hoechster Tag."""
        calls = []

        def fake_get(url, accept="application/vnd.github+json", why=""):
            calls.append(url)
            if url.endswith("/main/VERSION"):
                return b"9.9.9\n"
            if url.endswith("/main/CHANGELOG.md"):
                return "# Änderungen\n\n## 9.9.9 (2026-01-02)\n- Neu A\n- Neu B\n\n## 9.9.8\n- Neu C\n\n## 1.0.0\n- installiert\n".encode()
            raise AssertionError(url)
        old = updates._get; updates._get = fake_get
        try:
            info = updates.check("stecrz/Kontor")
        finally:
            updates._get = old
        self.assertEqual(info["available"], "9.9.9"); self.assertTrue(info["newer"]); self.assertEqual(info["source"], "main")
        self.assertEqual(info["zip"], "https://github.com/stecrz/Kontor/archive/refs/heads/main.zip")
        self.assertEqual(info["notes"], "- Neu A\n- Neu B\n- Neu C"); self.assertEqual(info["since"], "9.9.8")      # all since the installed one
        self.assertEqual(info["date"], "2026-01-02")
        self.assertTrue(calls[0].endswith("/stecrz/Kontor.git/info/refs?service=git-upload-pack"))     # not readable: main as before

        def fake_get2(url, accept="application/vnd.github+json", why=""):
            if url.endswith("/main/VERSION"):
                raise urllib.error.HTTPError(url, 404, "nf", {}, None)
            if url.endswith("/releases/latest"):
                raise urllib.error.HTTPError(url, 404, "nf", {}, None)
            if url.endswith("/tags"):
                return json.dumps([{"name": "v9.9.10"}, {"name": "v9.9.9"}, {"name": "v10.0.0"}]).encode()
            raise AssertionError(url)
        updates._get = fake_get2
        try:
            info = updates.check("stecrz/Kontor")
        finally:
            updates._get = old
        self.assertEqual(info["available"], "v10.0.0"); self.assertEqual(info["source"], "tag")
        updates._get = lambda url, accept="", why="": (b"[]" if url.endswith("/tags") else b'{"tag_name": "v3.9.0", "body": "alt"}') \
            if "api.github.com" in url else (_ for _ in ()).throw(urllib.error.HTTPError(url, 404, "nf", {}, None))
        try:
            old_tag = updates.check("stecrz/Kontor")                 # old releases, no VERSION: never shown lower than installed
        finally:
            updates._get = old
        self.assertEqual((old_tag["available"], old_tag["newer"], old_tag["notes"]), (updates.current_version(), False, ""))
        self.assertEqual(info["zip"], "https://github.com/stecrz/Kontor/archive/refs/tags/v10.0.0.zip")
        self.assertEqual(updates.archive_url("a/b", "main", "heads"), "https://github.com/a/b/archive/refs/heads/main.zip")
        self.assertIsNone(updates.install_via_git(restart=False)) if not os.path.isdir(os.path.join(updates.HERE, ".git")) else None

    def test_update_check_reads_the_commit_main_is_at(self):
        """raw.githubusercontent.com keeps .../main/VERSION up to five minutes: the check reads VERSION in the commit main is at
        right now (git's list of refs, never kept) -- right after a push it shows the new version, not the one before. A state
        older than the installed one (kept somewhere) is never shown as available: the installed one is the newest known."""
        sha, cur = "c564de4b1aa906a262b020acbd06ebe852bcd953", updates.current_version()
        nxt = ".".join(cur.split(".")[:-1] + [str(int(cur.split(".")[-1]) + 1)])

        def pkt(s):
            return b"%04x" % (len(s) + 4) + s
        refs = (pkt(b"# service=git-upload-pack\n") + b"0000" + pkt(b"0" * 40 + b" HEAD\0multi_ack symref=HEAD:refs/heads/main\n")
                + pkt(b"1" * 40 + b" refs/heads/mainline\n") + pkt(sha.encode() + b" refs/heads/main\n") + b"0000")
        served = {"/main/VERSION": cur.encode(), "/%s/VERSION" % sha: nxt.encode() + b"\n",
                  "/%s/CHANGELOG.md" % sha: ("## %s (2026-11-28 17:42)\n- Neu\n\n## %s\n- alt\n" % (nxt, cur)).encode()}

        def fake_get(url, accept="application/vnd.github+json", why=""):
            if url == "https://github.com/stecrz/Kontor.git/info/refs?service=git-upload-pack":
                return refs
            for end, data in served.items():
                if url == "https://raw.githubusercontent.com/stecrz/Kontor" + end:
                    return data
            raise AssertionError(url)
        old = updates._get; updates._get = fake_get
        try:
            info = updates.check("stecrz/Kontor", look=False)
            self.assertEqual((info["available"], info["newer"], info["notes"], info["date"]), (nxt, True, "- Neu", "2026-11-28 17:42"))
            served["/%s/VERSION" % sha] = b"1.0.0\n"                       # older than installed
            info = updates.check("stecrz/Kontor", look=False)
            self.assertEqual((info["available"], info["newer"], info["notes"], info["error"]), (cur, False, "", None))
            for bad in (b"garbage", pkt(b"zz" * 20 + b" refs/heads/main\n"), b""):     # not readable: main as before
                refs = bad
                self.assertEqual(updates.check("stecrz/Kontor", look=False)["available"], cur)
            self.assertEqual(updates._main_sha("stecrz/Kontor"), "")
        finally:
            updates._get = old

    def test_update_install_from_archive(self):
        """Archiv wie von GitHub (Wurzelordner mit kontor.py + VERSION) wird in den Programmordner eingespielt -- direkt, ohne
        Sicherung; was die vorige Version brachte und die neue nicht mehr hat, wird entfernt (nur das, nie andere Dateien)."""
        src = os.path.join(os.path.dirname(__file__), "..")
        prog = os.path.join(self.dir, "prog")
        shutil.copytree(src, prog, ignore=shutil.ignore_patterns("tests", "__pycache__", ".git", ".old"))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for root, dirs, files in os.walk(prog):
                for fn in files:
                    full = os.path.join(root, fn)
                    rel = os.path.relpath(full, prog)
                    data = open(full, "rb").read()
                    if rel == "VERSION":
                        data = b"9.9.9\n"
                    if rel == "web/app.js":
                        data = b"// neu\n" + data
                    z.writestr("stecrz-Kontor-abc123/" + rel, data)
            z.writestr("stecrz-Kontor-abc123/neu.txt", b"x")
        open(os.path.join(prog, "weg.py"), "w").write("x"); open(os.path.join(prog, "eigen.txt"), "w").write("x")
        open(os.path.join(prog, ".files"), "w").write("weg.py\nVERSION\n../draussen.txt\n")      # the version before brought weg.py
        open(os.path.join(self.dir, "draussen.txt"), "w").write("x")
        old_get, old_here = updates._get, updates.HERE
        updates._get = lambda url, accept="", why="": buf.getvalue()
        updates.HERE = prog
        try:
            res = updates.install("stecrz/Kontor", zip_url="https://codeload.github.com/stecrz/Kontor/zip/main", restart=False)
        finally:
            updates._get, updates.HERE = old_get, old_here
        self.assertTrue(res["ok"], res); self.assertEqual(res["version"], "9.9.9")
        self.assertEqual(open(os.path.join(prog, "VERSION")).read().strip(), "9.9.9")
        self.assertTrue(open(os.path.join(prog, "web", "app.js")).read().startswith("// neu"))
        self.assertTrue(os.path.exists(os.path.join(prog, "neu.txt")))
        self.assertFalse(os.path.exists(os.path.join(prog, ".old")))                         # no copy of the version before is kept
        self.assertFalse(os.path.exists(os.path.join(prog, "weg.py")))                        # no longer part of Kontor: removed
        self.assertTrue(os.path.exists(os.path.join(prog, "eigen.txt")))                      # never brought by an update: stays
        self.assertTrue(os.path.exists(os.path.join(self.dir, "draussen.txt")))               # outside the program folder: never
        listed = open(os.path.join(prog, ".files")).read().split()
        self.assertIn("web/app.js", listed); self.assertIn("neu.txt", listed); self.assertNotIn("weg.py", listed)
        self.assertFalse([x for x in listed if x.startswith(".")])                            # no hidden folders (.github, .claude)
        self.assertFalse(os.path.exists(os.path.join(prog, "tests")))
        # again, with the cases that must not go wrong: a renamed case of a name stays (the Mac's disks are alike for both);
        # a linked folder leads outside: nothing deleted there; stopped half-way: the old number, offered again, nothing restarted
        out = os.path.join(self.dir, "fremd"); os.makedirs(out); open(os.path.join(out, "alt.md"), "w").write("x")
        os.symlink(out, os.path.join(prog, "verlinkt"))
        open(os.path.join(prog, "Kontor_Alt.py"), "w").write("x")
        open(os.path.join(prog, ".files"), "a").write("verlinkt/alt.md\nKontor_Alt.py\n")
        buf2 = io.BytesIO()
        with zipfile.ZipFile(buf2, "w") as z, zipfile.ZipFile(buf) as z0:
            for n in z0.namelist():
                z.writestr(n, b"9.9.10\n" if n.endswith("/VERSION") else z0.read(n))
            z.writestr("stecrz-Kontor-abc123/kontor_alt.py", b"y")
        updates._get = lambda url, accept="", why="": buf2.getvalue(); updates.HERE = prog
        try:
            self.assertTrue(updates.install("stecrz/Kontor", zip_url="https://codeload.github.com/x", restart=False)["ok"])
        finally:
            updates._get, updates.HERE = old_get, old_here
        self.assertTrue(os.path.exists(os.path.join(out, "alt.md")))                          # behind a link: never
        self.assertTrue(os.path.exists(os.path.join(prog, "Kontor_Alt.py")))                  # only its case changed: kept
        buf3 = io.BytesIO()
        with zipfile.ZipFile(buf3, "w") as z, zipfile.ZipFile(buf2) as z0:
            for n in z0.namelist():
                z.writestr(n, b"9.9.11\n" if n.endswith("/VERSION") else z0.read(n))
        real_copy = updates.shutil.copy2
        def stop(a, b, **kw):
            if os.sep + "web" + os.sep in b:
                raise OSError("Festplatte voll")
            return real_copy(a, b, **kw)
        updates._get = lambda url, accept="", why="": buf3.getvalue(); updates.HERE = prog; updates.shutil.copy2 = stop
        try:
            res = updates.install("stecrz/Kontor", zip_url="https://codeload.github.com/x", restart=False)
        finally:
            updates._get, updates.HERE, updates.shutil.copy2 = old_get, old_here, real_copy
        self.assertFalse(res["ok"]); self.assertIn("Festplatte voll", res["text"])
        self.assertEqual(open(os.path.join(prog, "VERSION")).read().strip(), "9.9.10")         # the old number: offered again
        self.assertFalse([d for d in os.listdir(tempfile.gettempdir()) if d.startswith("kontor-update-") and os.path.getmtime(os.path.join(tempfile.gettempdir(), d)) > time.time() - 30])
        # no list yet (the first update with this code): nothing removed
        os.remove(os.path.join(prog, ".files")); open(os.path.join(prog, "bleibt.py"), "w").write("x")
        updates._get = lambda url, accept="", why="": buf3.getvalue(); updates.HERE = prog
        try:
            self.assertTrue(updates.install("stecrz/Kontor", zip_url="https://codeload.github.com/x", restart=False)["ok"])
        finally:
            updates._get, updates.HERE = old_get, old_here
        self.assertTrue(os.path.exists(os.path.join(prog, "bleibt.py"))); self.assertEqual(open(os.path.join(prog, "VERSION")).read().strip(), "9.9.11")


class TransactionSearchTests(unittest.TestCase):
    """The words of a search on Umsätze & Belege (service.search_terms / search_fits)."""

    def test_amounts_as_written(self):
        import i18n
        import service
        try:
            i18n.set_lang("de")
            for text, x in (("12,50", 12.5), ("1.000,00", 1000.0), ("1.000", 1000.0), ("12.50", 12.5), ("1,000.00", 1000.0), ("1000", 1000.0),
                            ("0,5", 0.5), ("1.234.567,89", 1234567.89), ("1,5", 1.5)):
                self.assertEqual(service._number(text), x, text)
            i18n.set_lang("en")
            self.assertEqual((service._number("1,000"), service._number("1.000"), service._number("1,5")), (1000.0, 1.0, 1.5))
        finally:
            i18n.set_lang("de")
        for bad in ("1,2,3,4x", "a", "", "1..", ","):
            self.assertIsNone(service._number(bad), bad)

    def test_words(self):
        import service
        T = service.search_terms
        self.assertEqual(T('Miete "Parkweg 7" -800 >100 <=2.000 75 12,50€'),
                         [("text", "miete"), ("text", "parkweg 7"), ("amount", ("-", 800.0)), ("cmp", (">", 100.0)), ("cmp", ("<=", 2000.0)),
                          ("number", ("75", 75.0)), ("amount", ("", 12.5))])
        self.assertEqual(T(""), []); self.assertEqual(T('  "" '), [])
        self.assertEqual(T("2026-4711 de02"), [("text", "2026-4711"), ("text", "de02")])
        self.assertEqual(T("IBAN DE02 3002 0900 0106 5310 65 miete"), [("text", "iban"), ("text", "de02300209000106531065"), ("text", "miete")])
        fits = service.search_fits
        self.assertTrue(fits(T("75"), "x", "", -75.0)); self.assertTrue(fits(T("75"), "rechnung 75", "", -3.0))
        self.assertFalse(fits(T("75"), "x", "de75", -3.0)); self.assertTrue(fits(T("12345"), "x", "de0212345", -3.0))
        self.assertFalse(fits(T("-75"), "x", "", 75.0)); self.assertTrue(fits(T("+75"), "x", "", 75.0)); self.assertFalse(fits(T("+75"), "x", "", -75.0))
        self.assertTrue(fits(T(">100 <200"), "x", "", -150.0)); self.assertFalse(fits(T(">100 <200"), "x", "", 250.0))
        self.assertFalse(fits(T(">100"), "x", "", 100.0)); self.assertTrue(fits(T(">=100"), "x", "", -100.0))
        self.assertTrue(fits(T("de02 3002"), "x", "de02300209", 1.0))


class TailscaleTests(unittest.TestCase):
    """Tailscale state with a stand-in CLI: reason when not connected, certificate via stdout (works with the sandboxed App Store variant)."""
    def fake(self, body):
        d = tempfile.mkdtemp(prefix="kontor-ts-")
        p = os.path.join(d, "tailscale")
        with open(p, "w") as f:
            f.write("#!/bin/sh\n" + body)
        os.chmod(p, 0o755)
        return d, p

    def test_status_and_cert(self):
        import tls_cert
        orig = tls_cert.find_tailscale
        try:
            d, p = self.fake('echo "The Tailscale GUI failed to start."; exit 1\n')
            tls_cert.find_tailscale = lambda: p
            st = tls_cert.status()
            self.assertTrue(st["found"]); self.assertFalse(st["connected"]); self.assertIn("GUI failed", st["error"])
            d, p = self.fake('echo \'{"BackendState": "NeedsLogin", "Self": {}}\'\n')
            tls_cert.find_tailscale = lambda: p
            st = tls_cert.status()
            self.assertFalse(st["connected"]); self.assertEqual(st["state"], "NeedsLogin"); self.assertNotIn("error", st)
            pem = "-----BEGIN CERTIFICATE-----\\nQUFB\\n-----END CERTIFICATE-----\\n-----BEGIN EC PRIVATE KEY-----\\nS0tL\\n-----END EC PRIVATE KEY-----"
            d, p = self.fake('if [ "$1" = cert ]; then printf "%s\\n" "' + pem + '"; fi\n')
            crt, key = tls_cert.issue(p, "mac.example.ts.net", d)
            self.assertIn("BEGIN CERTIFICATE", open(crt).read()); self.assertIn("PRIVATE KEY", open(key).read())
            self.assertNotIn("PRIVATE KEY", open(crt).read())
            self.assertEqual(os.stat(key).st_mode & 0o777, 0o600)
        finally:
            tls_cert.find_tailscale = orig

    def test_the_certificate_fetch_is_in_the_log_whatever_becomes_of_it(self):
        """Tailscale fetches the certificate from Let's Encrypt for Kontor -- a connection, so a line in the log each time: also
        when Tailscale does not answer in time, cannot be started or the file cannot be written (these left no line)."""
        import subprocess
        import tls_cert
        d = tempfile.mkdtemp(prefix="kontor-ts-")
        self.addCleanup(shutil.rmtree, d, True)

        def hangs(binary, args, timeout):
            raise subprocess.TimeoutExpired([binary] + list(args), timeout)

        def gone(binary, args, timeout):
            raise OSError(2, "No such file or directory")

        def lines(run=None, write=None, err=Exception):
            with mock.patch.object(tls_cert, "localapi", side_effect=RuntimeError("no app")), self.assertLogs("kontor.net", level="INFO") as cm:
                with mock.patch.object(tls_cert, "run", run or tls_cert.run), mock.patch.object(tls_cert, "_write_private", write or tls_cert._write_private):
                    try:
                        tls_cert.issue(p, "mac.example.ts.net", d)
                    except err:
                        pass
            return cm.output
        _, p = self.fake("exit 0\n")
        for run, said in ((hangs, "failed: TimeoutExpired"), (gone, "failed: FileNotFoundError")):
            got = lines(run=run, err=(subprocess.TimeoutExpired, OSError))
            self.assertEqual(len(got), 1, got); self.assertIn(said, got[0]); self.assertIn("TAILSCALE CERT Let's Encrypt", got[0])
            self.assertTrue(got[0].startswith("WARNING:kontor.net:"), got)
        # as before: handed out none (its exit code), or one -- and one that cannot be written
        _, p = self.fake('echo "not enabled" >&2; exit 3\n')
        got = lines(err=RuntimeError)
        self.assertEqual(len(got), 1, got); self.assertIn("failed: exit 3", got[0])
        pem = "-----BEGIN CERTIFICATE-----\\nQUFB\\n-----END CERTIFICATE-----\\n-----BEGIN EC PRIVATE KEY-----\\nS0tL\\n-----END EC PRIVATE KEY-----"
        _, p = self.fake('if [ "$1" = cert ]; then printf "%s\\n" "' + pem + '"; fi\n')

        def no_room(path, data):
            raise OSError(28, "No space left on device")
        got = lines(write=no_room, err=OSError)
        self.assertEqual(len(got), 1, got); self.assertIn("failed: OSError", got[0])
        got = lines()
        self.assertEqual(len(got), 1, got); self.assertTrue(got[0].startswith("INFO:kontor.net:") and "valid until" in got[0], got)


class TailscaleLocalApiTests(unittest.TestCase):
    """Tailscale app's local interface (127.0.0.1, token from the "sameuserproof" file): status and certificate without the CLI."""
    def test_localapi(self):
        import tls_cert
        from http.server import BaseHTTPRequestHandler
        self.assertEqual(tls_cert.parse_proof("p123\nn/Users/x/Library/Group Containers/ABC.io.tailscale.ipn.macos/sameuserproof-12345-0badc0de\n"), (12345, "0badc0de"))       # made up
        self.assertIsNone(tls_cert.parse_proof("nothing here"))
        seen = []
        rules = [[{"SrcIPs": ["*"], "DstPorts": [{"IP": "*", "Ports": {"First": 0, "Last": 65535}}]}]]     # Tailscale's default: everything
        pem = "-----BEGIN EC PRIVATE KEY-----\nS0tL\n-----END EC PRIVATE KEY-----\n-----BEGIN CERTIFICATE-----\nQUFB\n-----END CERTIFICATE-----\n"

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                seen.append((self.path, self.headers.get("Host"), self.headers.get("Authorization")))
                if self.headers.get("Authorization") != "Basic " + base64.b64encode(b":tok123").decode():
                    self.send_response(401); self.end_headers(); return
                if self.path == "/localapi/v0/status":
                    body = json.dumps({"BackendState": "Running", "Self": {"DNSName": "mac.example.ts.net.", "TailscaleIPs": ["100.101.102.103", "fd7a::1"]},
                                       "CertDomains": ["mac.example.ts.net"], "Peer": {"x": {"HostName": "iPhone", "OS": "iOS", "Online": True}}}).encode()
                elif self.path == "/localapi/v0/cert/mac.example.ts.net?type=pair":
                    body = pem.encode()
                elif self.path == "/localapi/v0/debug-packet-filter-rules":
                    body = json.dumps(rules[0]).encode()
                else:
                    self.send_response(404); self.end_headers(); return
                self.send_response(200); self.end_headers(); self.wfile.write(body)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        orig_ep, orig_find = tls_cert.localapi_endpoint, tls_cert.find_tailscale
        try:
            tls_cert.localapi_endpoint = lambda: (srv.server_address[1], "tok123")
            tls_cert.find_tailscale = lambda: None                                  # no CLI at all
            st = tls_cert.status()
            self.assertTrue(st["connected"]); self.assertEqual((st["name"], st["ip"]), ("mac.example.ts.net", "100.101.102.103"))
            self.assertTrue(st["https"]); self.assertEqual(st["devices"][0]["name"], "iPhone")
            self.assertEqual(seen[0][1], "local-tailscaled.sock")
            d = tempfile.mkdtemp(prefix="kontor-tls-")
            crt, key = tls_cert.issue(None, "mac.example.ts.net", d)
            self.assertIn("BEGIN CERTIFICATE", open(crt).read()); self.assertIn("PRIVATE KEY", open(key).read())
            self.assertEqual(os.stat(key).st_mode & 0o777, 0o600)
            # which ports Tailscale lets in: default -> everything open; Kontor's rule -> only Kontor; wrong port -> Kontor blocked
            a = tls_cert.access_check(8765); self.assertEqual(a["state"], "open"); self.assertTrue(a["all"])
            rules[0] = [{"SrcIPs": ["100.64.0.0/10"], "DstPorts": [{"IP": "100.101.102.103", "Ports": {"First": 8765, "Last": 8765}}]}]
            self.assertEqual(tls_cert.access_check(8765)["state"], "secured")
            self.assertEqual(tls_cert.access_check(9000)["state"], "locked")
            rules[0].append({"SrcIPs": ["*"], "DstPorts": [{"IP": "*", "Ports": {"First": 22, "Last": 22}}]})
            a = tls_cert.access_check(8765); self.assertEqual((a["state"], a["all"], a["ports"]), ("open", False, [[22, 22]]))
            tls_cert.localapi_endpoint = lambda: (srv.server_address[1], "wrong")   # wrong token: message, no crash
            self.assertEqual(tls_cert.access_check(8765)["state"], "unknown")
            st = tls_cert.status()
            self.assertFalse(st["connected"]); self.assertIn("401", st["error"])
        finally:
            tls_cert.localapi_endpoint, tls_cert.find_tailscale = orig_ep, orig_find
            srv.shutdown()


class IncrementalReadTests(unittest.TestCase):
    """Schnelles Lesen: nur die letzten 30 Tage aus MoneyMoney, aeltere Umsaetze aus dem letzten vollstaendigen Stand."""
    def setUp(self):
        reset_mock(); patch_today()
        self.cfg = core.merged_config(config_for_test("/tmp/kontor-belege-test"))

    def test_merge_equals_full_read(self):
        from datetime import datetime as dt
        full = core.fetch(MockBridge(True), self.cfg, TODAY)
        self.assertFalse(full.incremental); self.assertIsNotNone(full.full_at)
        # In-Memory-Ueberlagerungen des letzten Stands (Probelauf-Buchung, Kontor-Kategorie) duerfen nicht mitwandern
        full.post(F.uid("priv.giro"), TODAY, -1.0, "Probelauf", "x")
        old = next(t for t in full.txs if t.id > 0 and t.booking_date < TODAY - timedelta(days=200))
        old.mm_category_path, old.category_path = old.category_path, "Kontor \\ Eigene"
        # in MoneyMoney: neuer Umsatz heute, ein vorgemerkter verschwindet
        MockBridge.state["txs"].append(F.tx("priv.giro", TODAY, -42.0, "Bäcker", "Brot", "Haushalt\\Lebensmittel"))
        pend = F.tx("priv.giro", TODAY - timedelta(days=2), -9.0, "Kiosk", "vorgemerkt", booked=False)
        MockBridge.state["txs"].append(pend)
        mid = core.fetch(MockBridge(True), self.cfg, TODAY, base=core.fetch(MockBridge(True), self.cfg, TODAY), full=False)
        self.assertIn(pend["id"], {t.id for t in mid.txs})
        MockBridge.state["txs"].remove(pend)
        inc = core.fetch(MockBridge(True), self.cfg, TODAY, base=full, full=False)
        ref = core.fetch(MockBridge(True), self.cfg, TODAY)
        self.assertTrue(inc.incremental); self.assertEqual(inc.full_at, full.full_at)
        self.assertNotIn(pend["id"], {t.id for t in inc.txs})                 # in MoneyMoney geloescht -> weg
        self.assertFalse([t for t in inc.txs if t.id < 0])                    # keine Probelauf-Buchungen
        o2 = next(t for t in inc.txs if t.id == old.id)
        self.assertEqual(o2.category_path, old.mm_category_path); self.assertIsNone(o2.mm_category_path)
        self.assertEqual([t.id for t in inc.txs], [t.id for t in ref.txs])     # gleiche Umsaetze wie beim vollstaendigen Lesen
        self.assertEqual(core.fingerprint(inc), core.fingerprint(ref))
        # anderer Zeitraum (Historie geaendert) -> vollstaendig
        cfg2 = dict(self.cfg, balance=dict(self.cfg["balance"], months_back=6))
        self.assertFalse(core.fetch(MockBridge(True), cfg2, TODAY, base=full, full=False).incremental)
        # Cache behaelt Zeitraum und Zeitpunkt des vollstaendigen Lesens
        from model import ledger_from_bytes, ledger_to_bytes
        back, _ = ledger_from_bytes(ledger_to_bytes(full))
        self.assertEqual((back.since, back.full_at), (full.since, full.full_at))
        self.assertIsInstance(back.full_at, dt)

    def test_full_read_due(self):
        from datetime import datetime as dt
        import service as MA
        app = MA.App.__new__(MA.App)
        app.config = {"schedule": {"full_read_days": 7}}
        app.ledger = None
        self.assertTrue(app.full_read_due())
        app.ledger = type("L", (), {})(); app.ledger.full_at = dt(2026, 11, 4, 15, 0)
        self.assertFalse(app.full_read_due(dt(2026, 11, 5, 3, 0)))            # nachts: kein Sonderfall mehr
        self.assertFalse(app.full_read_due(dt(2026, 11, 11, 14, 0)))          # knapp 7 Tage
        self.assertTrue(app.full_read_due(dt(2026, 11, 11, 15, 0)))           # 7 Tage
        app.config = {}
        self.assertEqual(app.full_read_info()["days"], 30)                     # Standard

    def test_late_booking_triggers_full_read(self):
        """Nachtraegliche Buchung mit altem Datum (vor dem 30-Tage-Fenster): der Kontostand passt nicht mehr -> alles lesen."""
        from datetime import datetime as dt
        full = core.fetch(MockBridge(True), self.cfg, TODAY)
        full.post(F.uid("priv.giro"), TODAY, -1.0, "Probelauf", "x")           # Probelauf veraendert nur Kontors Saldo
        full.full_at = dt.now() - timedelta(hours=13)
        self.assertTrue(core.fetch(MockBridge(True), self.cfg, TODAY, base=full, full=False).incremental)   # nichts geaendert
        late = F.tx("priv.giro", TODAY - timedelta(days=45), -77.0, "Nachzuegler", "spaet gebucht", "")
        MockBridge.state["txs"].append(late)
        for a in MockBridge.state["accounts"]:
            if a["uuid"] == F.uid("priv.giro"):
                a["balance"][0][0] = round(a["balance"][0][0] - 77.0, 2)
        full.full_at = dt.now() - timedelta(hours=1)                           # gerade erst komplett gelesen -> nicht schon wieder
        self.assertTrue(core.fetch(MockBridge(True), self.cfg, TODAY, base=full, full=False).incremental)
        full.full_at = dt.now() - timedelta(hours=13)
        r = core.fetch(MockBridge(True), self.cfg, TODAY, base=full, full=False)
        self.assertFalse(r.incremental)
        self.assertIn(late["id"], {t.id for t in r.txs})


    def test_categories_rearranged_in_moneymoney(self):
        """Moved to another category, a category renamed or deleted in MoneyMoney: everything is read again and what you set
        for the category in Kontor follows."""
        from datetime import datetime as dt
        full = core.fetch(MockBridge(True), self.cfg, TODAY)
        full.full_at = dt.now() - timedelta(hours=1)
        recent = [t for t in MockBridge.state["txs"] if t.get("categoryPath") and mm_bridge.local_date(t["bookingDate"]) >= TODAY - timedelta(days=20)]
        fresh = [t for t in recent if not t.get("x")][:1]
        self.assertTrue(fresh)
        # the first category of one that had none: the quick read is enough
        blank = [t for t in MockBridge.state["txs"] if not t.get("categoryPath") and mm_bridge.local_date(t["bookingDate"]) >= TODAY - timedelta(days=20)]
        if blank:
            blank[0]["categoryPath"] = blank[0]["category"] = "Lebensmittel"
            self.assertTrue(core.fetch(MockBridge(True), self.cfg, TODAY, base=full, full=False).incremental)
        # moved from one category to another: older ones may have moved as well
        fresh[0]["categoryPath"] = fresh[0]["category"] = "Lebensmittel" if fresh[0]["categoryPath"] != "Lebensmittel" else "Zinsen"
        self.assertFalse(core.fetch(MockBridge(True), self.cfg, TODAY, base=full, full=False).incremental)
        # the tree: ids decide (never names)
        old = [{"uuid": "1", "path": "Einkommen"}, {"uuid": "2", "path": "Einkommen\\Lohn"}, {"uuid": "3", "path": "Sparen"}, {"uuid": "4", "path": "Alt"}]
        new = [{"uuid": "1", "path": "Einnahmen"}, {"uuid": "2", "path": "Einnahmen\\Gehalt"}, {"uuid": "3", "path": "Sparen"}]
        self.assertNotEqual(core.category_tree(old), core.category_tree(new)); self.assertEqual(core.category_tree(old), core.category_tree(copy.deepcopy(old)))
        cfg = {"cashflow": {"positions": {"Einkommen / Lohn": "work_income", "Alt": "ignore", "Sparen": "saving"},
                                "category_to_account": {"Alt": "x", "Sparen": "y"}},
               "real_estate": [{"name": "Haus", "category": "Einkommen\\Lohn"}]}
        got = core.follow_categories(cfg, old, new)
        self.assertEqual(got["cashflow"]["positions"], {"Einnahmen / Gehalt": "work_income", "Sparen": "saving"})
        self.assertEqual(got["cashflow"]["category_to_account"], {"Sparen": "y"})
        self.assertEqual(got["real_estate"][0]["category"], "Einnahmen\\Gehalt")
        self.assertIsNone(core.follow_categories(cfg, old, copy.deepcopy(old)))
        self.assertIsNone(core.follow_categories(cfg, [], new))                           # nothing to compare with: nothing changes
        # one deleted, another renamed into its name: the renamed one's choice counts; deleted and made again: its choice stays
        old = [{"uuid": "1", "path": "Essen"}, {"uuid": "2", "path": "Lebensmittel"}, {"uuid": "3", "path": "A"}, {"uuid": "4", "path": "B"}, {"uuid": "5", "path": "C"}]
        cfg = {"cashflow": {"positions": {"Essen": "living", "Lebensmittel": "ignore", "C": "leisure"}}}
        got = core.follow_categories(cfg, old, [{"uuid": "1", "path": "Lebensmittel"}, {"uuid": "3", "path": "A"}, {"uuid": "4", "path": "B"}, {"uuid": "9", "path": "C"}])
        self.assertEqual(got["cashflow"]["positions"], {"Lebensmittel": "living", "C": "leisure"})
        # another set of categories altogether (another database opened in MoneyMoney): nothing is dropped
        self.assertIsNone(core.follow_categories(cfg, old, [{"uuid": "x%d" % i, "path": "Neu %d" % i} for i in range(6)]))
        # ... but one renamed in a big tidy-up still follows (by its id)
        got = core.follow_categories(cfg, old, [{"uuid": "1", "path": "Nahrung"}] + [{"uuid": "x%d" % i, "path": "Neu %d" % i} for i in range(6)])
        self.assertEqual(got["cashflow"]["positions"], {"Lebensmittel": "ignore", "C": "leisure", "Nahrung": "living"})
        # MoneyMoney's default category counts as none: its first real category is no move
        import categorize
        std, categorize.STANDARD = categorize.STANDARD, {"Unkategorisiert"}
        try:
            base = core.fetch(MockBridge(True), self.cfg, TODAY)
            t0 = next(t for t in base.txs if t.id > 0)
            t0.category_path = t0.mm_category_path = "Unkategorisiert"
            import dataclasses
            self.assertEqual(core.recategorized(base, [dataclasses.replace(t0, category_path="Lebensmittel")]), 0)
            t0.category_path = t0.mm_category_path = "Zinsen"
            self.assertEqual(core.recategorized(base, [dataclasses.replace(t0, category_path="Lebensmittel")]), 1)
        finally:
            categorize.STANDARD = std

    def test_settings_of_deleted_accounts_go(self):
        led = core.fetch(MockBridge(True), self.cfg, TODAY)
        cfg = copy.deepcopy(self.cfg)
        gone = "0d8ae4d1-0000-4000-8000-000000000000 | Gibt es nicht mehr"
        bil = cfg.setdefault("balance", {})
        bil.setdefault("roles", {})[gone] = "participations"; bil.setdefault("history_source", {})[gone] = "balances"
        bil["hidden_accounts"] = [gone]
        n = len(bil["roles"])
        self.assertFalse([f for f in core.check_config(led, [], core.merged_config(cfg)) if f["severity"] == "error"])     # no finding ...
        out = core.prune_account_settings(cfg, led)
        self.assertEqual((len(out["balance"]["roles"]), gone in out["balance"]["history_source"], out["balance"]["hidden_accounts"]), (n - 1, False, []))   # ... and gone with the next save
        self.assertEqual(core.prune_account_settings(cfg, None), cfg)
        # a name alone that is unknown stays a finding (nothing says the account was deleted); many gone at once: another
        # database is open -- nothing is dropped
        cfg2 = copy.deepcopy(self.cfg); cfg2.setdefault("balance", {}).setdefault("roles", {})["Konto das es nie gab"] = "other"
        self.assertTrue([f for f in core.check_config(led, [], core.merged_config(cfg2)) if f["severity"] == "error"])
        self.assertIn("Konto das es nie gab", core.prune_account_settings(cfg2, led)["balance"]["roles"])
        cfg3 = {"balance": {"roles": {"%08d-0000-4000-8000-000000000000 | X%d" % (i, i): "other" for i in range(8)}}}
        self.assertEqual(core.prune_account_settings(cfg3, led), cfg3)
        cfg4 = {"balance": {"roles": {}, "history_source": {"%08d-0000-4000-8000-000000000000 | X%d" % (i, i): "balances" for i in range(8)}}}
        self.assertEqual(core.prune_account_settings(cfg4, led), cfg4)


class _AppBase(unittest.TestCase):
    """Gemeinsamer Aufbau: Dienst auf freiem Port, Cookie-Jar, CSRF."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="kontor-app-")
        self.store = new_store(self.dir)
        self.belege = os.path.join(self.dir, "Belege")
        self.store.save("config.json", config_for_test(self.belege))
        self.store.save("state.json", dict(ALL_NEW))
        reset_mock()
        patch_today()
        self.app = App(self.store, self.dir, bridge_factory=MockBridge)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.csrf = None

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def call(self, path, body=None, method=None, csrf=True, origin=None, raw=False, warten=True):
        url = "http://127.0.0.1:%d%s" % (self.port, path)
        if warten and isinstance(body, dict) and "wait" not in body:
            body = {**body, "wait": True}        # Tests warten auf den Berichtsneubau (Oberflaeche: im Hintergrund)
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method or ("POST" if data else "GET"))
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if csrf and self.csrf:
            req.add_header("X-CSRF-Token", self.csrf)
        if origin:
            req.add_header("Origin", origin)
        try:
            with self.opener.open(req) as r:
                payload = r.read()
                return (r.status, payload, dict(r.headers)) if raw else (r.status, json.loads(payload.decode() or "{}"))
        except urllib.error.HTTPError as e:
            payload = e.read()
            return (e.code, payload, dict(e.headers)) if raw else (e.code, json.loads(payload.decode() or "{}"))

    def login(self):
        code, s = self.call("/api/session")
        self.assertTrue(s["setup_needed"])
        code, r = self.call("/api/setup", {"password": "kurz"})
        self.assertEqual(code, 400)
        code, r = self.call("/api/setup", {"password": "sehr-geheimes-passwort"})
        self.assertEqual(code, 200); self.csrf = r["csrf"]

    def run_and_wait(self):
        code, r = self.call("/api/run", {"dry_run": False, "force": True})
        self.assertEqual(code, 202)
        for _ in range(200):
            time.sleep(0.1)
            if not self.app.running and self.app.last_run_at:
                break
        self.wait_report()

    def wait_report(self):
        """The report follows a run in the background."""
        with self.app.rebuild_cv:
            self.app.rebuild_cv.wait_for(lambda: not self.app.rebuild_running and not self.app.rebuild_pending, timeout=60)


class AppTests(_AppBase):
    """Dienst ueber HTTP: Einrichtung, Anmeldung, CSRF, Daten, Plan, Konfiguration, Lauf, Belege, Exporte."""

    def test_run_reports_its_step_and_the_report_follows(self):
        """The status says what a run does; the report is built afterwards in the background (the bookings are there at once)."""
        self.login()
        code, st = self.call("/api/status"); self.assertIn("step", st["service"]); self.assertIsNone(st["service"]["step"])
        res = self.app.do_run(False, True)
        self.assertEqual(res["status"], "ok"); self.assertIsNone(self.app.run_step)
        self.wait_report()
        self.assertTrue(self.app.dataset().get("areas"))

    def test_approval_list_recalculated(self):
        """The approval list for your selection, from the last state read (nothing written); dropping one plans the rest again."""
        self.login()
        self.app.config["dry_run"] = True
        self.app.do_run(True, True)
        props = self.store.load("state.json")["last_run"]["proposals"]
        k = next(p["key"] for p in props if p["kind"] == "repayment")
        n_txs = len(MockBridge.state["txs"])
        code, r = self.call("/api/bookings/plan", {"hold": [k], "changes": {}})
        self.assertEqual(code, 200); rows = {p["key"]: p["amount"] for p in r["proposals"]}
        self.assertNotIn(k, rows); self.assertEqual(len(MockBridge.state["txs"]), n_txs)
        # what waits for it is named (a loan's interest after it): exactly the interest gone from the list
        self.assertEqual(sorted(r["waiting"]), sorted(p["key"] for p in props if p["kind"] == "interest" and p["key"] not in rows))
        moved = [x for x in props if x["key"] in rows and abs(rows[x["key"]] - x["amount"]) >= 0.005]
        self.assertEqual([x["kind"] for x in moved], ["value"])
        self.assertEqual(self.call("/api/bookings/plan", {"hold": ["rm -rf"]})[0], 400)
        self.assertEqual(self.call("/api/bookings/plan", {"hold": [], "changes": {k: {"amount": "0"}}})[0], 400)
        # dropped: the list waiting is planned again without it (the same amounts as above)
        self.assertEqual(self.call("/api/bookings/reject", {"key": k})[0], 200)
        lr = self.store.load("state.json")["last_run"]
        self.assertTrue(lr["dry_run"]); self.assertEqual({p["key"]: p["amount"] for p in lr["proposals"]}, rows)
        # several at once (both halves of a pair entered by hand): all turned down, none proposed again; nonsense refused
        two = [p["key"] for p in lr["proposals"]][:2]
        self.assertEqual(self.call("/api/bookings/reject", {"keys": two})[0], 200)
        nb = {x["key"] for x in self.app.config.get("not_book") or []}
        self.assertTrue(set(two) <= nb); self.assertFalse(set(two) & {p["key"] for p in self.store.load("state.json")["last_run"].get("proposals") or []})
        self.assertEqual(self.call("/api/bookings/reject", {"keys": ["rm -rf"]})[0], 400); self.assertEqual(self.call("/api/bookings/reject", {"keys": []})[0], 400)
        self.assertEqual(self.call("/api/bookings/reject", {"keys": [two[0]] * 21})[0], 400)          # more than 20: refused, nothing cut off

    def test_refresh_reads_only_the_accounts_of_the_rules(self):
        """"Aktualisieren" under Auto bookings: only the accounts the rules read or book are read again, the approval list
        planned again; nothing is written, and the next sync still sees what changed in MoneyMoney."""
        self.login()
        self.app.do_run(False, True)                                        # all booked
        self.app.config["dry_run"] = True
        fp = self.store.load("state.json")["fingerprint"]
        txs = MockBridge.state["txs"]; wert = next(t for t in txs if "#kontor-wert-" in (t.get("purpose") or ""))
        txs.remove(wert)                                                    # deleted in MoneyMoney
        acc = next(a for a in MockBridge.state["accounts"] if a["uuid"] == wert["accountUuid"]); acc["balance"][0][0] = round(acc["balance"][0][0] - wert["amount"], 2)
        MockBridge.reads.clear(); n_txs = len(txs); n_hist = len(self.store.load("state.json")["history_source"])
        code, r = self.call("/api/bookings/refresh", {})
        self.assertEqual(code, 200); self.assertEqual((r["status"], r["wartend"]), ("ok", 1))
        reads = set(MockBridge.reads)
        self.assertNotIn(None, reads)                                       # not all accounts
        self.assertTrue({wert["accountUuid"], F.uid("ga.vd"), F.uid("ga.kk"), F.uid("priv.bet.gb")} <= reads)
        self.assertNotIn(F.uid("priv.giro"), reads)
        lr = self.store.load("state.json")["last_run"]
        self.assertTrue(lr["dry_run"]); self.assertEqual([p["account_id"] for p in lr["proposals"]], [wert["accountUuid"]])
        self.assertEqual(len(txs), n_txs); self.assertEqual(self.store.load("state.json")["fingerprint"], fp)
        self.assertEqual(len(self.store.load("state.json")["history_source"]), n_hist)          # no check of its own in the history
        self.assertNotIn(wert["id"], {t.id for t in self.app.ledger.txs})  # the state read now is the one the list is planned on
        code, r = self.call("/api/bookings/plan", {"hold": [], "changes": {}})
        self.assertEqual([p["key"] for p in r["proposals"]], [p["key"] for p in lr["proposals"]])

    def test_unchanged_read_keeps_warm_state(self):
        """Unveraenderte Daten aus MoneyMoney: bisheriger Stand (mit Zwischenergebnissen) bleibt, nur der Lesezeitpunkt wird neu."""
        self.login(); self.run_and_wait()
        self.assertFalse(self.app.full_read_due())   # own bookings need no full read: the ledger keeps them until the next one
        led, t0 = self.app.ledger, self.app.ledger_time
        self.app.do_run(True, False)                 # after own bookings: a quick read is enough
        led = self.app.ledger
        self.assertFalse(self.app.full_read_due()); self.assertTrue(led.incremental)
        # the accounts of the rules are read in full at every quick read: the bookings written back to January are there as
        # MoneyMoney has them (no stand-ins), nothing is proposed again
        jan = [t for t in led.txs if "#kontor-zins-2026-01" in t.purpose]
        self.assertEqual(len(jan), 1); self.assertGreater(jan[0].id, 0)
        self.assertIn(F.uid("ga.vd"), set(MockBridge.reads)); self.assertNotIn(F.uid("priv.giro"), set(MockBridge.reads))
        again = self.app.do_run(True, True); self.assertEqual(again["proposals"], []); self.assertTrue(self.app.ledger.incremental)
        led = self.app.ledger
        time.sleep(0.01)
        self.assertEqual(self.app.do_run(None, False)["status"], "unchanged")
        self.assertIs(self.app.ledger, led); self.assertGreater(self.app.ledger_time, t0)
        self.app.refresh_ledger(); self.assertIs(self.app.ledger, led)
        # Bankabruf ohne neue Daten: keine Neuberechnung, aber die Abrufzeit ist aktuell
        giro = next(a for a in MockBridge.state["accounts"] if a["uuid"] == F.uid("priv.giro"))
        vorher = led.accounts[F.uid("priv.giro")].refresh
        giro["refreshTimestamp"] = F._dt(date(2026, 11, 3))
        self.assertEqual(self.app.do_run(None, False)["status"], "unchanged")
        self.assertIs(self.app.ledger, led); self.assertNotEqual(led.accounts[F.uid("priv.giro")].refresh, vorher)
        MockBridge.state["accounts"][-1]["name"] += " neu"     # Kontoname geaendert -> neuer Stand
        self.assertNotEqual(self.app.do_run(None, False)["status"], "unchanged")
        self.assertIsNot(self.app.ledger, led)

    def test_two_windows_keep_each_others_settings(self):
        """Two windows drawn from the same settings: the second save keeps what the first changed meanwhile (the receipts pattern,
        a new area) and takes its own (the sync interval); both changing the same setting: refused, nothing saved -- unless both
        made it the same."""
        self.login()
        drawn = copy.deepcopy(self.app.config)
        first = copy.deepcopy(drawn); first.setdefault("receipts", {})["subfolder"] = "{year}-{month}"
        first["areas"] = first["areas"] + [{"id": "neu", "name": "Neu", "accounts": []}]
        self.assertEqual(self.call("/api/config", {"config": first, "anyway": True, "seen": drawn}, method="PUT")[0], 200)
        second = copy.deepcopy(drawn); second.setdefault("schedule", {})["interval_minutes"] = 45
        code, r = self.call("/api/config", {"config": second, "anyway": True, "seen": drawn}, method="PUT")
        self.assertEqual(code, 200, r)
        c = self.app.config
        self.assertEqual((c["receipts"]["subfolder"], c["schedule"]["interval_minutes"]), ("{year}-{month}", 45))
        self.assertIn("neu", [b["id"] for b in c["areas"]])
        again = copy.deepcopy(drawn); again.setdefault("receipts", {})["subfolder"] = "{year}"
        code, r = self.call("/api/config", {"config": again, "anyway": True, "seen": drawn}, method="PUT")
        self.assertEqual(code, 409, r); self.assertTrue(r.get("stale"))
        self.assertEqual(self.app.config["receipts"]["subfolder"], "{year}-{month}")
        same = copy.deepcopy(drawn); same.setdefault("schedule", {})["interval_minutes"] = 45
        self.assertEqual(self.call("/api/config", {"config": same, "anyway": True, "seen": drawn}, method="PUT")[0], 200)
        self.assertIn("neu", [b["id"] for b in self.app.config["areas"]])

    def test_receipt_pattern_only_known_placeholders(self):
        """A sub-folder pattern with braces around anything but the placeholders is not saved (at the Mac too)."""
        self.login()
        for pat, want in (("{jahr}", 400), ("{year}/{entity}/{nope}", 400), ("../{year}", 400), ("{year}-{month}", 200)):
            cfg = copy.deepcopy(self.app.config); cfg.setdefault("receipts", {})["subfolder"] = pat
            code, r = self.call("/api/config", {"config": cfg, "anyway": True}, method="PUT")
            self.assertEqual(code, want, (pat, r))
            if want == 400:
                self.assertIn("{year}", r["error"]) if "{" in pat and ".." not in pat else self.assertTrue(r["error"])
        self.assertEqual(self.app.config["receipts"]["subfolder"], "{year}-{month}")

    def test_areas_left_out_of_categorising(self):
        """Areas you do not categorise (a company with countless bookings) stay out of the list and the count; at least one
        stays; the choice is kept in the settings."""
        self.login(); self.run_and_wait()
        led = self.app.ledger
        area = {a.uuid: str(b["id"]) for b in core.bereiche_for(led, self.app.config) for a in b["leaves"]}
        by_id = {t.id: t for t in led.txs}
        # before you choose: only the private areas
        areas = core.bereiche_for(led, self.app.config)
        self.assertIsNone(self.app.config["assign_without"])
        code, off = self.call("/api/categories/unassigned")
        self.assertEqual(off["skipped"], sorted(str(b["id"]) for b in areas if b["kind"] != "private"))
        self.assertTrue(off["skipped"]); self.assertTrue(all(area[by_id[i].account_uuid] not in off["skipped"] for g in off["groups"] for i in g["ids"]))
        self.call("/api/categories/areas", {"without": [], "wait": True})                              # all: kept as chosen
        self.assertEqual(self.app.config["assign_without"], [])
        code, off = self.call("/api/categories/unassigned")
        self.assertEqual(off["skipped"], [])
        ids = [i for g in off["groups"] for i in g["ids"]]
        self.assertTrue(ids)
        hide = area[by_id[ids[0]].account_uuid]
        before = self.store.load("dataset.json")["categories"]["total"].get("without", 0)
        code, r = self.call("/api/categories/areas", {"without": [hide], "wait": True})
        self.assertEqual((code, r["config"]["assign_without"]), (200, [hide]))
        n_all = self.store.load("dataset.json")["categories"]["total"].get("without", 0)
        self.assertLess(n_all, before)                                                                  # the count follows at once
        code, off2 = self.call("/api/categories/unassigned")
        left = [i for g in off2["groups"] for i in g["ids"]]
        self.assertTrue(all(area[by_id[i].account_uuid] != hide for i in left)); self.assertLess(len(left), len(ids))
        self.assertEqual(self.call("/api/categories/areas", {"without": "x"})[0], 400)
        self.assertEqual(self.store.load("dataset.json")["categories"]["total"].get("without", 0), n_all)       # the count without that area (set before)
        self.call("/api/categories/areas", {"without": [], "wait": True})
        self.assertEqual(len([i for g in self.call("/api/categories/unassigned")[1]["groups"] for i in g["ids"]]), len(ids))
        import categorize as CZ
        all_n = CZ.stats(CZ.load(self.store), led, None, area)["total"].get("without", 0)
        part_n = CZ.stats(CZ.load(self.store), led, None, area, {hide})["total"].get("without", 0)
        self.assertLess(part_n, all_n)

    def test_period_of_categorising(self):
        """The period under Kategorisieren (from, to; both included, '' open): only what is booked in it is listed and counted
        -- the list, the count in the sidebar and the overview (dataset) alike. Not chosen yet: the running year, moving on
        with it; chosen: kept in the settings until the next change. A pair that is none (a day that is no day, the first after
        the last, a wrong shape) is refused and changes nothing; the areas you chose stay as they are. The old "Ignorieren vor"
        becomes the start of the period. The assistant asking for a year gets that year, whatever the page shows."""
        self.login(); self.run_and_wait()
        led = self.app.ledger
        by_id = {t.id: t for t in led.txs}
        count = lambda: self.store.load("dataset.json")["categories"]["total"].get("without", 0)
        listed = lambda: sorted(by_id[i].booking_date for g in self.call("/api/categories/unassigned")[1]["groups"] for i in g["ids"])
        self.call("/api/categories/areas", {"without": [], "wait": True})
        # not chosen yet: the running year, 1 January to 31 December
        self.assertIsNone(self.app.config["assign_from"])
        code, off = self.call("/api/categories/unassigned")
        self.assertEqual((off["period"], off["period_chosen"]), ({"from": "%d-01-01" % TODAY.year, "to": "%d-12-31" % TODAY.year}, False))
        days = listed()
        self.assertTrue(days); self.assertTrue(all(d.year == TODAY.year for d in days))
        self.assertEqual((off["open"], count()), (len(days), len(days)))                                 # list, sidebar and overview alike
        # all: older years too
        code, r = self.call("/api/categories/areas", {"period": {"from": "", "to": ""}, "wait": True})
        self.assertEqual((code, r["config"]["assign_from"], r["config"]["assign_to"], r["config"]["assign_without"]), (200, "", "", []))
        every = listed()
        self.assertGreater(len(every), len(days)); self.assertLess(every[0].year, TODAY.year)
        self.assertEqual(count(), len(every))
        self.assertTrue(self.call("/api/categories/unassigned")[1]["period_chosen"])
        # from and to on days with transactions: both included, exactly those between
        uniq = sorted(set(every))
        lo, hi = uniq[len(uniq) // 4], uniq[3 * len(uniq) // 4]
        code, r = self.call("/api/categories/areas", {"period": {"from": lo.isoformat(), "to": hi.isoformat()}, "wait": True})
        self.assertEqual((code, r["config"]["assign_from"], r["config"]["assign_to"]), (200, lo.isoformat(), hi.isoformat()))
        self.assertEqual(listed(), [d for d in every if lo <= d <= hi]); self.assertIn(lo, listed()); self.assertIn(hi, listed())
        self.assertEqual(count(), len(listed()))
        years = self.store.load("dataset.json")["categories"]["years"]
        self.assertTrue(all(lo.year <= int(y) <= hi.year for y in years))
        # the year before, as its button fills it
        prev = TODAY.year - 1
        self.call("/api/categories/areas", {"period": {"from": "%d-01-01" % prev, "to": "%d-12-31" % prev}, "wait": True})
        self.assertEqual(listed(), [d for d in every if d.year == prev]); self.assertEqual(count(), len(listed()))
        # the assistant asks for a year: that year, whatever the page shows
        import service as MA
        got = MA.open_category_items(self.app, TODAY.year, None)
        self.assertEqual((got["open"], got["period"]), (len(days), {"from": "%d-01-01" % TODAY.year, "to": "%d-12-31" % TODAY.year}))
        self.assertEqual(MA.open_category_items(self.app, None, None)["period"], {"from": "%d-01-01" % prev, "to": "%d-12-31" % prev})
        for y in (0, 10000):                                                                             # no year: the period chosen
            self.assertEqual(MA.open_category_items(self.app, y, None)["period"], {"from": "%d-01-01" % prev, "to": "%d-12-31" % prev})
        self.assertEqual(self.call("/api/categories/unassigned?year=0")[0], 200)
        # refused, nothing changed
        for bad in ({"from": "2024-02-30", "to": ""}, {"from": "gestern", "to": ""}, {"from": "2026-03-01", "to": "2026-02-28"},
                    {"from": "2026-01-01"}, {"from": 5, "to": ""}, "2026-01-01", ["2026-01-01", ""], {"from": None, "to": None}):
            self.assertEqual(self.call("/api/categories/areas", {"period": bad})[0], 400, bad)
        self.assertEqual((self.app.config["assign_from"], self.app.config["assign_to"], self.app.config["assign_without"]),
                         ("%d-01-01" % prev, "%d-12-31" % prev, []))
        self.assertIn(self.call("/api/categories/areas", {"period": {"from": "2026-03-01", "to": "2026-02-28"}})[1]["error"],
                      [core.tr("s_zeitraum_verkehrt")])
        self.assertEqual(self.call("/api/categories/areas", {})[0], 400)                                 # neither given
        self.call("/api/categories/areas", {"period": {"from": "2026-05-01", "to": "2026-05-01"}, "wait": True})     # one day
        self.assertTrue(all(d == date(2026, 5, 1) for d in listed()))
        # the areas changed: the period stays
        self.call("/api/categories/areas", {"without": [], "wait": True})
        self.assertEqual((self.app.config["assign_from"], self.app.config["assign_to"]), ("2026-05-01", "2026-05-01"))
        # kept in the settings: the stored file holds the choice
        self.assertEqual({k: self.store.load("config.json").get(k) for k in ("assign_from", "assign_to")}, {"assign_from": "2026-05-01", "assign_to": "2026-05-01"})

    def test_period_settings(self):
        """How the period is read from the settings: not chosen -- the running year (moves on with it); a value that is no day
        -- open."""
        P = core.assign_period
        self.assertEqual(P({}, date(2026, 11, 4)), (date(2026, 1, 1), date(2026, 12, 31)))
        self.assertEqual(P({"assign_from": None, "assign_to": "2026-06-30"}, date(2027, 1, 2)), (date(2027, 1, 1), date(2027, 12, 31)))   # the new year, whole
        self.assertEqual(P({"assign_from": "", "assign_to": ""}), (None, None))
        self.assertEqual(P({"assign_from": "2025-01-01", "assign_to": "2025-12-31"}), (date(2025, 1, 1), date(2025, 12, 31)))
        self.assertEqual(P({"assign_from": "kein Tag", "assign_to": "2025-02-30"}), (None, None))
        m = core.merged_config
        self.assertEqual((m({})["assign_from"], m({})["assign_to"]), (None, ""))
        self.assertEqual((m({"assign_from": 5, "assign_to": 7})["assign_from"], m({"assign_from": 5, "assign_to": 7})["assign_to"]), (None, ""))
        self.assertEqual(m({"assign_from": "2025-02-30"})["assign_from"], "")                            # edited by hand, no day: open

    def test_kategorien_zurueckschreiben(self):
        """MoneyMoney ist massgeblich: Zuordnen traegt dort ein (geprueft), eigene Kategorie ohne Rueckfrage aenderbar, ein in
        MoneyMoney geaenderter Umsatz wird nicht beschrieben; von unterwegs gemerkt und beim naechsten Abgleich eingetragen;
        nur Bankkonten brauchen eine Kategorie."""
        import service as MA
        orig_loop = MA.auth.is_loopback
        self.login(); self.run_and_wait()
        sets = lambda: [w for b in MockBridge.instances for w in b.written if w[0] == "set" and w[2] is not None]
        MockBridge.state["txs"] += [F.tx("priv.giro", date(2026, 10, 20), -80.0, "Bauhaus", "Werkzeug"),
                                    F.tx("priv.giro", date(2026, 10, 27), -35.0, "Bauhaus", "Schrauben"),
                                    F.tx("priv.giro", date(2026, 10, 28), -900.0, "Alpha GbR", "Einlage Oktober", "", "DE02701500000000594937")]
        MockBridge.extra_cats = [("Haushalt", 0, True, {}), ("Werkzeug", 1, False, {}), ("Garten", 1, False, {})]
        self.app.do_run(True, False, full=True)
        ids = [t.id for t in self.app.ledger.txs if t.name == "Bauhaus"]
        code, off = self.call("/api/categories/unassigned")
        self.assertIn("Bauhaus", [g["name"] for g in off["groups"]]); self.assertEqual(off["written"], 0)          # no switch: assigning is the release
        # a payment into another area of yours: marked as such, with your category for transfers in MoneyMoney to assign
        self.assertEqual({g["name"]: g["own_account"] for g in off["groups"] if g["name"] in ("Bauhaus", "Alpha GbR")}, {"Bauhaus": False, "Alpha GbR": True})
        self.assertEqual(off["transfer"], "Umbuchung")
        um = next(g for g in off["groups"] if g["name"] == "Alpha GbR")["transactions"][0]
        self.assertEqual((um["account"], um["purpose"]), ("Hausbank Giro", "Einlage Oktober"))
        code, r = self.call("/api/categories/assign", {"ids": ids, "category": "Haushalt / Werkzeug", "wait": True})
        self.assertEqual((r["mm"]["written"], r["mm"]["later"]), (2, 0))
        self.assertEqual(sorted(w[1] for w in sets()), sorted(ids)); self.assertTrue(all(w[2] == F.uid("cat:Werkzeug") for w in sets()))
        self.assertFalse(categorize.load(self.store)["assignment"])                 # steht in MoneyMoney -- dort massgeblich
        self.assertEqual(categorize.mm_of(next(t for t in self.app.ledger.txs if t.id == ids[0])), "Haushalt / Werkzeug")
        # von Kontor geschrieben -> erneut aenderbar ohne Rueckfrage
        code, r = self.call("/api/categories/assign", {"ids": ids[:1], "category": "Haushalt / Garten", "wait": True})
        self.assertEqual((r["mm"]["written"], r["mm"]["foreign"]), (1, []))
        # Eingetragen: what Kontor entered, newest first; "before" is the category from before Kontor (none here)
        code, w = self.call("/api/categories/written"); by = {x["id"]: x for x in w["items"]}
        self.assertEqual((w["total"], self.call("/api/categories/unassigned")[1]["written"]), (2, 2))
        self.assertEqual((by[ids[0]]["old"], by[ids[0]]["new"], by[ids[0]]["undo"], by[ids[0]]["name"]), ("", "Haushalt / Garten", True, "Bauhaus"))
        self.assertEqual(w["items"][0]["id"], ids[0]) if w["items"][0]["time"] != w["items"][1]["time"] else None
        # taken back (several at once): MoneyMoney's default category again (there was none); a transaction changed there stays
        raw1 = next(t for t in MockBridge.state["txs"] if t["id"] == ids[1]); raw1["categoryPath"] = raw1["category"] = "Haushalt\\Garten"
        n0 = len(sets())
        code, r = self.call("/api/categories/undo", {"ids": ids, "wait": True})
        self.assertEqual((code, r["undone"], r["changed"], r["error"]), (200, 1, 1, 0))
        self.assertEqual(sets()[n0:], [("set", ids[0], F.uid("cat:Unkategorisiert"))])
        self.assertEqual(categorize.mm_of(next(t for t in self.app.ledger.txs if t.id == ids[0])), "")
        code, w = self.call("/api/categories/written"); self.assertEqual([x["id"] for x in w["items"]], [ids[1]])
        # MoneyMoney shows no category any more (set back there): taken back only where it still shows Kontor's -- nothing written
        raw1["categoryPath"] = raw1["category"] = "Unkategorisiert"
        n1 = len(sets()); code, r = self.call("/api/categories/undo", {"ids": [ids[1]], "wait": True})
        self.assertEqual((r["undone"], r["changed"]), (0, 1)); self.assertEqual(len(sets()), n1)
        raw1["categoryPath"] = raw1["category"] = "Haushalt\\Werkzeug"
        self.assertEqual(self.call("/api/categories/undo", {"ids": []})[0], 400)
        code, r = self.call("/api/categories/assign", {"ids": ids[:1], "category": "Haushalt / Garten", "wait": True})
        self.assertEqual(r["mm"]["written"], 1)
        # in MoneyMoney geaendert (anderer Betrag) -> nicht schreiben, MoneyMoney gilt
        raw = next(t for t in MockBridge.state["txs"] if t["id"] == ids[1]); raw["amount"] = -36.0
        n = len(sets())
        code, r = self.call("/api/categories/assign", {"ids": ids[1:], "category": "Haushalt / Garten", "wait": True})
        self.assertEqual((r["mm"]["written"], r["mm"]["error"]), (0, 1)); self.assertEqual(len(sets()), n)
        self.assertFalse(categorize.load(self.store)["assignment"])
        # von unterwegs: gemerkt (zaehlt schon), beim naechsten Abgleich am Mac eingetragen
        raw["amount"] = -35.0
        MockBridge.state["txs"].append(F.tx("priv.giro", date(2026, 10, 29), -12.0, "Bauhaus", "Duebel"))
        self.app.do_run(True, False, full=True)
        new_id = next(t.id for t in self.app.ledger.txs if t.name == "Bauhaus" and abs(t.amount + 12.0) < 0.01)
        orig = self.app.mm_write_allowed
        self.app.mm_write_allowed = lambda local: False
        try:
            code, r = self.call("/api/categories/assign", {"ids": [new_id], "category": "Haushalt / Werkzeug", "wait": True})
            self.assertEqual((r["mm"]["later"], r["mm"]["written"]), (1, 0)); self.assertEqual(len(sets()), n)
            self.assertTrue(categorize.waiting(categorize.load(self.store)["assignment"][str(new_id)]))
            self.assertEqual(self.call("/api/categories/unassigned")[1]["waiting"], 1)
            u = [x for x in self.call("/api/transactions?q=bauhaus")[1]["transactions"] if x["id"] == new_id][0]
            self.assertEqual((u["category"], u["source"]), ("Haushalt / Werkzeug", "waiting"))
        finally:
            self.app.mm_write_allowed = orig
        self.app.do_run(True, False)
        self.assertIn(new_id, [w[1] for w in sets()]); self.assertFalse(categorize.load(self.store)["assignment"])
        # MoneyMoneys Standardkategorie zaehlt als ohne -- und laesst sich ersetzen, ohne als fremd zu gelten
        MockBridge.state["txs"].append(dict(F.tx("priv.giro", date(2026, 10, 31), -9.0, "Eisenwaren", "Nägel"), categoryPath="Unkategorisiert", category="Unkategorisiert"))
        self.app.do_run(True, False, full=True)
        eid = next(t.id for t in self.app.ledger.txs if t.name == "Eisenwaren")
        self.assertIn(eid, [i for g in self.call("/api/categories/unassigned")[1]["groups"] for i in g["ids"]])
        code, r = self.call("/api/categories/assign", {"ids": [eid], "category": "Haushalt / Werkzeug", "wait": True})
        self.assertEqual((r["mm"]["written"], r["mm"]["foreign"]), (1, []))
        # Kontors Stand veraltet (leer), in MoneyMoney inzwischen "Garten": Rueckfrage zeigt "Garten", Ersetzen mit genau diesem Wert
        MockBridge.state["txs"].append(F.tx("priv.giro", date(2026, 10, 31), -4.0, "Samenhandel", "Samen"))
        self.app.do_run(True, False, full=True)
        sid = next(t.id for t in self.app.ledger.txs if t.name == "Samenhandel")
        raw = next(t for t in MockBridge.state["txs"] if t["id"] == sid); raw["categoryPath"] = raw["category"] = "Haushalt\\Garten"
        code, r = self.call("/api/categories/assign", {"ids": [sid], "category": "Haushalt / Werkzeug", "wait": True})
        self.assertEqual(r["mm"]["foreign"], [{"id": sid, "mm": "Haushalt / Garten"}])
        code, r = self.call("/api/categories/assign", {"ids": [sid], "category": "Haushalt / Werkzeug", "mode": "overwrite",
                                                         "confirmed": {str(sid): "Haushalt / Garten"}, "wait": True})
        self.assertEqual(r["mm"]["written"], 1)
        # von unterwegs ohne hinzugefuegtes iPhone (Anmeldung mit Passwort): nichts davon -- auch mit "Aenderungen vom iPhone" an
        # (ein hinzugefuegtes iPhone mit Face ID: tests/test_passkeys.py)
        MA.auth.is_loopback = lambda remote: False
        try:
            cfgr = copy.deepcopy(self.app.config); cfgr.setdefault("ui", {})["remote_read_only"] = False; self.app.save_config(cfgr)
            code, r = self.call("/api/categories/assign", {"ids": [sid], "category": "Haushalt / Garten", "wait": True})
            self.assertEqual((code, r.get("read_only")), (403, True)); self.assertFalse(categorize.load(self.store)["assignment"])
            self.assertEqual(self.call("/api/categories/undo", {"ids": [sid]})[0], 403)
            self.assertEqual(self.call("/api/categories/written")[1]["local"], False)
            code, r = self.call("/api/package/import", {"package": {"name": "x", "config": {"dry_run": False}}, "anyway": True})
            self.assertEqual(code, 403); self.assertEqual(self.app.config.get("dry_run", True), cfgr.get("dry_run", True))
        finally:
            MA.auth.is_loopback = orig_loop
        # nur Bankkonten brauchen eine Kategorie: das Verkaeuferdarlehen (Offline-Konto) erscheint nicht unter Zuordnen
        code, off = self.call("/api/categories/unassigned")
        self.assertFalse([g for g in off["groups"] if any("Verkäuferdarlehen" == k for k in g["accounts"])])
        u = [x for x in self.call("/api/transactions?account=" + F.uid("ga.vd"))[1]["transactions"]]
        self.assertTrue(u and all(x["needs"] is False for x in u))
        self.assertFalse(self.call("/api/transactions?uncategorized=1&account=" + F.uid("ga.vd"))[1]["transactions"])
        # opened from a chart: these categories and the ones below them, in these days; nonsense is no filter error
        alle = self.call("/api/transactions?limit=5000")[1]["transactions"]
        mit = [x for x in alle if x["category"]]
        self.assertTrue(mit)
        top = mit[0]["category"].replace(" › ", " / ").split(" / ")[0]
        von, bis = min(x["date"] for x in alle), max(x["date"] for x in alle)
        q = urllib.parse.quote(json.dumps([top]))
        got = self.call("/api/transactions?limit=5000&categories=%s&from=%s&to=%s" % (q, von, bis))[1]["transactions"]
        want = [x["id"] for x in alle if x["category"] and (x["category"].replace(" › ", " / ") + " / ").startswith(top + " / ")]
        self.assertEqual(sorted(x["id"] for x in got), sorted(want))
        # the total of a heat map row: also those without a category -- but not a payment between two of your areas (a contribution)
        got = self.call("/api/transactions?limit=5000&with_uncategorized=1&categories=%s&from=%s&to=%s" % (q, von, bis))[1]["transactions"]
        none = [x["id"] for x in alle if not x["category"] and x.get("needs", True) and not x.get("transfer") and not x.get("other_area")]
        self.assertTrue(none); self.assertEqual(sorted(x["id"] for x in got), sorted(want + none))
        self.assertTrue([x for x in alle if x.get("other_area")])
        # as the categories count them (a count clicked): booked, with MoneyMoney's own category -- not pending, not waiting
        keep = self.app.umsaetze
        try:
            base = dict(mit[0], booked_count=True, source="moneymoney")
            self.app.umsaetze = [dict(base, id=9001), dict(base, id=9002, booked_count=False), dict(base, id=9003, source="waiting")]
            got = self.call("/api/transactions?limit=5000&counted=1&categories=%s" % q)[1]["transactions"]
            self.assertEqual([x["id"] for x in got], [9001])
            self.assertEqual(len(self.call("/api/transactions?limit=5000&categories=%s" % q)[1]["transactions"]), 3)
        finally:
            self.app.umsaetze = keep
        self.assertFalse([x for x in got if x.get("other_area") and not x["category"]])
        self.assertFalse(self.call("/api/transactions?categories=%s" % urllib.parse.quote(json.dumps(["Gibt es nicht"])))[1]["transactions"])
        self.assertEqual(self.call("/api/transactions?categories=kaputt")[0], 200)
        m = mit[0]["date"][:7]
        one = self.call("/api/transactions?limit=5000&categories=%s&from=%s-01&to=%s-31" % (q, m, m))[1]["transactions"]
        self.assertTrue(one and all(x["date"].startswith(m) for x in one))

    def test_category_conflicts(self):
        """Yours waited for MoneyMoney and it got another category by hand meanwhile: neither wins by itself -- Kategorisieren ->
        Konflikte (user, 2026-11-28); kept, or yours entered over exactly the category shown; the same there: done; the assistant's
        card: MoneyMoney's counts, no conflict; a new assignment of yours ends one; only at the Mac or an added iPhone."""
        import service as MA
        self.login(); self.run_and_wait()
        sets = lambda: [w for b in MockBridge.instances for w in b.written if w[0] == "set" and w[2] is not None]
        MockBridge.state["txs"] += [F.tx("priv.giro", date(2026, 10, 20), -80.0, "Bauhaus", "Werkzeug"),
                                    F.tx("priv.giro", date(2026, 10, 21), -35.0, "Bauhaus", "Schrauben"),
                                    F.tx("priv.giro", date(2026, 10, 22), -12.0, "Samenhandel", "Samen"),
                                    F.tx("priv.giro", date(2026, 10, 23), -7.0, "Gartenmarkt", "Erde"),
                                    F.tx("priv.giro", date(2026, 10, 24), -9.0, "Eisenwaren", "Nägel"),
                                    F.tx("priv.giro", date(2026, 10, 25), -5.0, "Blumenladen", "Tulpen"),
                                    F.tx("priv.giro", date(2026, 10, 26), -15.0, "Holzhandel", "Bretter")]
        MockBridge.extra_cats = [("Haushalt", 0, True, {}), ("Werkzeug", 1, False, {}), ("Garten", 1, False, {}), ("Pflanzen", 1, False, {})]
        self.app.do_run(True, False, full=True)
        tid = {t.name: t.id for t in self.app.ledger.txs if t.name in ("Samenhandel", "Gartenmarkt", "Eisenwaren", "Blumenladen", "Holzhandel")}
        a, b = sorted(t.id for t in self.app.ledger.txs if t.name == "Bauhaus")
        c, d, e, f = tid["Samenhandel"], tid["Gartenmarkt"], tid["Eisenwaren"], tid["Blumenladen"]
        raw = {t["id"]: t for t in MockBridge.state["txs"]}
        cat = lambda i, p: raw[i].update(categoryPath=p, category=p)
        orig = self.app.mm_write_allowed
        self.app.mm_write_allowed = lambda local: False          # MoneyMoney cannot be written now: yours waits
        try:
            r = self.call("/api/categories/assign", {"ids": [a, b, c, d, e], "category": "Haushalt / Werkzeug", "wait": True})[1]
            self.assertEqual(r["mm"]["later"], 5)
            with categorize.LOCK:                                # from the assistant's card: only where MoneyMoney shows none
                kat = categorize.load(self.store)
                categorize.set_waiting(kat, [f], "Haushalt / Werkzeug", only_empty=True, by_id={t.id: t for t in self.app.ledger.txs}); categorize.save(self.store, kat)
        finally:
            self.app.mm_write_allowed = orig
        # meanwhile by hand in MoneyMoney: a the same, b, d, e and f another one; c none
        cat(a, "Haushalt\\Werkzeug"); cat(b, "Haushalt\\Garten"); cat(d, "Haushalt\\Garten"); cat(e, "Haushalt\\Garten"); cat(f, "Haushalt\\Pflanzen")
        n = len(sets())
        self.app.do_run(True, False, full=True)
        self.assertEqual([w[1] for w in sets()[n:]], [c])                  # only where MoneyMoney shows none -- nothing over yours by hand
        self.assertFalse(categorize.load(self.store)["assignment"])
        code, k = self.call("/api/categories/conflicts")
        self.assertEqual(sorted((x["id"], x["mm"], x["mine"]) for x in k["items"]),
                         sorted((i, "Haushalt / Garten", "Haushalt / Werkzeug") for i in (b, d, e)))       # not a (the same), not f (the card)
        self.assertEqual((k["total"], k["local"]), (3, True))
        self.assertEqual(next(x for x in k["items"] if x["id"] == b)["name"], "Bauhaus")
        self.assertEqual(self.call("/api/categories/unassigned")[1]["conflicts"], 3)
        self.assertEqual(self.call("/api/status")[1]["category_conflicts"], 3)
        self.assertEqual(categorize.mm_of(next(t for t in self.app.ledger.txs if t.id == f)), "Haushalt / Pflanzen")
        # yours over a category the list did not show (changed in MoneyMoney once more): nothing written, shown again with the new one
        cat(b, "Haushalt\\Pflanzen")
        n = len(sets())
        code, r = self.call("/api/categories/conflicts", {"ids": [b], "take": "mine", "confirmed": {str(b): "Haushalt / Garten"}})
        self.assertEqual((code, r["written"], r["changed"]), (200, 0, 1)); self.assertEqual(len(sets()), n)
        k = self.call("/api/categories/conflicts")[1]
        self.assertEqual(next(x["mm"] for x in k["items"] if x["id"] == b), "Haushalt / Pflanzen")
        # ... over exactly the one shown: written, the conflict ends, Eingetragen knows the category from before
        code, r = self.call("/api/categories/conflicts", {"ids": [b], "take": "mine", "confirmed": {str(b): "Haushalt / Pflanzen"}})
        self.assertEqual((r["written"], r["changed"]), (1, 0))
        self.assertEqual(sets()[n:], [("set", b, F.uid("cat:Werkzeug"))])
        self.assertEqual(categorize.mm_of(next(t for t in self.app.ledger.txs if t.id == b)), "Haushalt / Werkzeug")
        w = {x["id"]: x for x in self.call("/api/categories/written")[1]["items"]}
        self.assertEqual((w[b]["old"], w[b]["new"]), ("Haushalt / Pflanzen", "Haushalt / Werkzeug"))
        # MoneyMoney's kept: nothing written, the conflict ends
        n = len(sets())
        code, r = self.call("/api/categories/conflicts", {"ids": [d, 999999], "take": "mm"})
        self.assertEqual((r["kept"], r["error"]), (1, 1)); self.assertEqual(len(sets()), n)
        self.assertEqual([x["id"] for x in self.call("/api/categories/conflicts")[1]["items"]], [e])
        self.assertEqual(self.call("/api/categories/conflicts", {"ids": [e], "take": "other"})[0], 400)
        self.assertEqual(self.call("/api/categories/conflicts", {"ids": [], "take": "mm"})[0], 400)
        # from elsewhere without an added iPhone: nothing
        orig_loop = MA.auth.is_loopback
        MA.auth.is_loopback = lambda remote: False
        try:
            code, r = self.call("/api/categories/conflicts", {"ids": [e], "take": "mm"})
            self.assertEqual(code, 403); self.assertEqual(self.call("/api/categories/conflicts")[1]["local"], False)
        finally:
            MA.auth.is_loopback = orig_loop
        # a new assignment of yours ends it (the question at the Mac decides then)
        code, r = self.call("/api/categories/assign", {"ids": [e], "category": "Haushalt / Pflanzen", "wait": True})
        self.assertEqual(r["mm"]["foreign"], [{"id": e, "mm": "Haushalt / Garten"}])
        self.assertEqual((self.call("/api/categories/conflicts")[1]["total"], self.call("/api/status")[1]["category_conflicts"]), (0, 0))
        # solved in MoneyMoney itself (yours set there by hand): gone at the next sync
        cat(d, "Haushalt\\Werkzeug")
        with categorize.LOCK:
            kat = categorize.load(self.store)
            categorize.note_conflict(kat, d, "Haushalt / Werkzeug", "Haushalt / Garten", next(t for t in self.app.ledger.txs if t.id == d)); categorize.save(self.store, kat)
        self.assertEqual(self.call("/api/categories/conflicts")[1]["total"], 1)
        self.app.do_run(True, False, full=True)
        self.assertEqual(categorize.load(self.store)["conflicts"], {})
        # set in MoneyMoney between Kontor's read and the writing (what Kontor read shows none): the fresh read finds it -- a conflict too
        g = tid["Holzhandel"]
        self.app.mm_write_allowed = lambda local: False
        try:
            self.assertEqual(self.call("/api/categories/assign", {"ids": [g], "category": "Haushalt / Werkzeug", "wait": True})[1]["mm"]["later"], 1)
        finally:
            self.app.mm_write_allowed = orig
        cat(g, "Haushalt\\Garten"); n = len(sets())
        self.app.flush_pending_categories()
        self.assertEqual(len(sets()), n); self.assertFalse(categorize.load(self.store)["assignment"])
        self.assertEqual({k: (v["k"], v["mm"]) for k, v in categorize.load(self.store)["conflicts"].items()}, {str(g): ("Haushalt / Werkzeug", "Haushalt / Garten")})
        self.assertEqual(self.call("/api/status")[1]["category_conflicts"], 1)
        # ... and what Kontor holds knows it at once (an older transaction a quick sync does not read again): the list shows it
        self.assertEqual([(x["id"], x["mm"]) for x in self.call("/api/categories/conflicts")[1]["items"]], [(g, "Haushalt / Garten")])
        # the assistant's card neither sees it as open nor ends the conflict
        self.assertEqual(MA.assistant_assign_categories(self.app, [g], "Haushalt / Pflanzen", True)["skipped"], 1)
        self.assertIn(str(g), categorize.load(self.store)["conflicts"])
        # the count: nothing read yet (just signed in) -- none known, nothing kept; read -- counted
        led = self.app.ledger; self.app._conflicts_n = None; self.app.ledger = None
        try:
            self.assertEqual(self.call("/api/status")[1]["category_conflicts"], 0)
        finally:
            self.app.ledger = led
        self.assertEqual(self.call("/api/status")[1]["category_conflicts"], 1)

    def _categories_world(self, txs):
        """Signed in, read, with some transactions without a category and categories to assign: (ids by name, MoneyMoney's rows by
        id, what was set there)."""
        self.login(); self.run_and_wait()
        MockBridge.state["txs"] += txs
        MockBridge.extra_cats = [("Haushalt", 0, True, {}), ("Werkzeug", 1, False, {}), ("Garten", 1, False, {})]
        self.app.do_run(True, False, full=True)
        names = {t["name"] for t in txs}
        return ({t.name: t.id for t in self.app.ledger.txs if t.name in names}, {t["id"]: t for t in MockBridge.state["txs"]},
                lambda: [w for b in MockBridge.instances for w in b.written if w[0] == "set" and w[2] is not None])

    def test_kontor_holds_what_moneymoney_shows_after_assigning(self):
        """After you assign a category Kontor holds what MoneyMoney shows -- also where nothing was written: the same category
        was there already, or another one that stays. (Before: listed as open again, for up to 30 days -- older transactions are
        not read again by a quick sync -- and assigning it once more changed nothing.) And a category assigned while a sync is
        reading MoneyMoney is not lost when the sync takes over what it read before."""
        tid, raw, sets = self._categories_world([F.tx("priv.giro", date(2026, 8, 20), -80.0, "Eisenkrause", "Werkzeug"),
                                                 F.tx("priv.giro", date(2026, 8, 21), -81.0, "Zangenmeier", "Zange"),
                                                 F.tx("priv.giro", date(2026, 8, 22), -82.0, "Saegewerk Nord", "Säge"),
                                                 F.tx("priv.giro", date(2026, 10, 30), -83.0, "Hobelhaus", "Hobel")])
        a, b, c, d = tid["Eisenkrause"], tid["Zangenmeier"], tid["Saegewerk Nord"], tid["Hobelhaus"]
        held = lambda i: categorize.mm_of(next(t for t in self.app.ledger.txs if t.id == i))
        open_ids = lambda: {i for g in self.call("/api/categories/unassigned")[1]["groups"] for i in g["ids"]}
        self.assertTrue({a, b, c, d} <= open_ids())
        # set by hand in MoneyMoney meanwhile, Kontor has not read it: a the same category, b another one
        raw[a].update(categoryPath="Haushalt\\Werkzeug", category="Werkzeug"); raw[b].update(categoryPath="Haushalt\\Garten", category="Garten")
        n = len(sets())
        r = self.call("/api/categories/assign", {"ids": [a, b], "category": "Haushalt / Werkzeug"})[1]
        self.assertEqual((r["mm"]["written"], r["mm"]["foreign"], len(sets())), (0, [{"id": b, "mm": "Haushalt / Garten"}], n))
        self.assertEqual((held(a), held(b)), ("Haushalt / Werkzeug", "Haushalt / Garten"))
        self.assertFalse({a, b} & open_ids())
        shown = {x["id"]: (x["category"], x["source"]) for x in self.call("/api/transactions?limit=5000")[1]["transactions"] if x["id"] in (a, b)}
        self.assertEqual(shown, {a: ("Haushalt / Werkzeug", "moneymoney"), b: ("Haushalt / Garten", "moneymoney")})
        self.app.do_run(True, False, full=False); self.wait_report()        # a quick sync does not read them again: still so
        self.assertEqual((held(a), held(b)), ("Haushalt / Werkzeug", "Haushalt / Garten")); self.assertFalse({a, b} & open_ids())
        self.assertEqual(categorize.load(self.store)["assignment"], {})
        # assigned while a sync reads: the sync has MoneyMoney's rows from before the category was there, and takes them over after
        real = MockBridge.export_transactions
        giro = next(x for x in MockBridge.state["accounts"] if x["uuid"] == F.uid("priv.giro"))
        for tx_id, full in ((c, True), (d, False)):          # reading everything; a quick read (a transaction of the last days)
            done = []
            MockBridge.state["txs"].append(F.tx("priv.giro", TODAY, -3.2, "Bäckerei", "Brötchen", "Lebensmittel"))      # what the sync comes for
            giro["balance"][0][0] = round(giro["balance"][0][0] - 3.2, 2)

            def reading(bridge, from_date, to_date=None, account=None):
                rows = copy.deepcopy(real(bridge, from_date, to_date, account))       # MoneyMoney as it is at this moment ...
                if account is None and not done:                                        # ... and before the sync goes on, you assign
                    done.append(self.call("/api/categories/assign", {"ids": [tx_id], "category": "Haushalt / Garten"}, warten=False)[1])
                return rows
            MockBridge.export_transactions = reading
            try:
                self.assertEqual(self.app.do_run(True, False, full=full)["status"], "ok")
            finally:
                MockBridge.export_transactions = real
            self.assertEqual((done[0]["mm"]["written"], raw[tx_id]["categoryPath"]), (1, "Haushalt\\Garten"), full)
            self.assertEqual(held(tx_id), "Haushalt / Garten", full)                  # not the state read before it was written
            self.wait_report()
            self.assertNotIn(tx_id, open_ids())
            shown = [(x["category"], x["source"]) for x in self.call("/api/transactions?limit=5000")[1]["transactions"] if x["id"] == tx_id]
            self.assertEqual(shown, [("Haushalt / Garten", "moneymoney")], full)
            self.assertIn(tx_id, [x["id"] for x in self.call("/api/categories/written")[1]["items"] if x["undo"]])
            raw[tx_id]["purpose"] += " (Nachtrag)"           # MoneyMoney changed: the next sync takes its state over -- it shows the category
            self.app.do_run(True, False, full=True)
            self.assertEqual(held(tx_id), "Haushalt / Garten", full)
        # ... and the figures follow what Kontor holds, also where nothing else changed: a category taken back counted on (the
        # category each transaction counts with and the report's figures were kept until the next sync)
        self.wait_report()
        total = lambda: {k: v for k, v in self.call("/api/dataset")[1]["categories"]["total"].items() if k in ("moneymoney", "without")}
        before = total()
        self.assertEqual(next(t for t in self.app.ledger.txs if t.id == c).category_path, "Haushalt\\Garten")
        self.assertEqual(self.call("/api/categories/undo", {"ids": [c]})[1]["undone"], 1)
        self.assertEqual((held(c), next(t for t in self.app.ledger.txs if t.id == c).category_path), ("", ""))
        self.assertEqual(total(), {"moneymoney": before["moneymoney"] - 1, "without": before["without"] + 1})
        self.assertIn(c, open_ids())
        # a category Kontor entered, taken back by hand in MoneyMoney with nothing else changed: the sync finds MoneyMoney as at
        # the last sync -- but not as Kontor holds it. (What Kontor held said "as read": the sync kept it, the category stayed
        # shown, the transaction was not open -- until something else changed.)
        self.assertEqual(self.app.do_run(True, False, full=True)["status"], "ok"); self.wait_report()
        none = total()
        self.assertEqual(self.call("/api/categories/assign", {"ids": [c], "category": "Haushalt / Werkzeug"})[1]["mm"]["written"], 1)
        self.assertEqual((held(c), total()), ("Haushalt / Werkzeug", {"moneymoney": none["moneymoney"] + 1, "without": none["without"] - 1}))
        raw[c].update(categoryPath="Unkategorisiert", category="Unkategorisiert")
        r = self.app.do_run(True, False, full=True)
        self.assertEqual((r["status"], held(c)), ("unchanged", ""))
        self.wait_report()
        self.assertEqual(total(), none); self.assertIn(c, open_ids())
        self.assertEqual([(x["id"], x["undo"]) for x in self.call("/api/categories/written")[1]["items"] if x["id"] == c], [(c, False)])
        r = self.app.do_run(True, False, full=True)              # and the next one finds it as Kontor holds it: nothing to do
        self.assertEqual((r["status"], held(c)), ("unchanged", ""))

    def test_waiting_category_only_for_the_transaction_you_assigned(self):
        """What waits for the sync at the Mac is entered only while the transaction still is the one you assigned (account, day,
        amount, name as you saw them) and its category still is in MoneyMoney. Under the same number another transaction
        (MoneyMoney's database restored, another one opened), or none: dropped and named among the sync's notes -- never written
        to something else, no conflict about a transaction you never saw. A category renamed meanwhile is followed by its id."""
        tid, raw, sets = self._categories_world([F.tx("priv.giro", date(2026, 10, 20), -80.0, "Eisenkrause", "Werkzeug"),
                                                 F.tx("priv.giro", date(2026, 10, 21), -35.5, "Zangenmeier", "Zange"),
                                                 F.tx("priv.giro", date(2026, 10, 22), -12.0, "Saegewerk Nord", "Säge"),
                                                 F.tx("priv.giro", date(2026, 10, 23), -7.0, "Hobelhaus", "Hobel"),
                                                 F.tx("priv.giro", date(2026, 10, 24), -9.0, "Leimladen", "Leim"),
                                                 F.tx("priv.giro", date(2026, 10, 25), -3.0, "Nagelkiste", "Nägel")])
        a, b, c, d, e, f = (tid[k] for k in ("Eisenkrause", "Zangenmeier", "Saegewerk Nord", "Hobelhaus", "Leimladen", "Nagelkiste"))
        orig = self.app.mm_write_allowed

        def later(ids, category="Haushalt / Werkzeug"):
            self.app.mm_write_allowed = lambda local: False      # as from elsewhere: it waits for the sync at the Mac
            try:
                return self.call("/api/categories/assign", {"ids": ids, "category": category})[1]["mm"]
            finally:
                self.app.mm_write_allowed = orig
        mm = later([a, b, c, d, 999999991])
        self.assertEqual((mm["later"], mm["error"]), (4, 1))                          # no such transaction: nothing waits for it
        kat = categorize.load(self.store)["assignment"]
        self.assertEqual(sorted(kat), sorted(str(i) for i in (a, b, c, d)))
        self.assertEqual(kat[str(a)], {"k": "Haushalt / Werkzeug", "p": 1, "t": [F.uid("priv.giro"), "2026-10-20", -8000, "Eisenkrause"], "u": F.uid("cat:Werkzeug")})
        self.assertEqual(self.call("/api/categories/unassigned")[1]["waiting"], 4)
        # meanwhile in MoneyMoney: under a's number another transaction, under d's another one with a category; b is gone
        other = dict(bookingDate=F._dt(date(2026, 9, 3)), valueDate=F._dt(date(2026, 9, 3)))
        raw[a].update(name="Finanzamt", purpose="Einkommensteuer", amount=-4321.0, **other)
        raw[d].update(name="Stadtwerke", purpose="Abschlag", amount=-70.0, categoryPath="Haushalt\\Garten", category="Garten", **other)
        MockBridge.state["txs"].remove(raw[b])
        giro = next(x for x in MockBridge.state["accounts"] if x["uuid"] == F.uid("priv.giro"))
        giro["balance"][0][0] = round(giro["balance"][0][0] - 4321.0 + 80.0 - 70.0 + 7.0 + 35.5, 2)
        n = len(sets())
        with self.assertLogs("kontor.app", level="WARNING") as logs:
            res = self.app.do_run(True, False, full=True)
        self.assertEqual([w[1] for w in sets()[n:]], [c])                             # only the one that still is what you assigned
        self.assertEqual((raw[a]["categoryPath"], raw[d]["categoryPath"]), ("", "Haushalt\\Garten"))
        kat = categorize.load(self.store)
        self.assertEqual((kat["assignment"], kat["conflicts"]), ({}, {}))
        note = ("Kategorisieren: 3 wartende Zuordnungen nicht eingetragen – die Umsätze sind in MoneyMoney inzwischen andere oder nicht mehr da "
                "(Eisenkrause, 20.10.2026, %s; Zangenmeier, 21.10.2026, %s; Hobelhaus, 23.10.2026, %s). Bitte neu zuordnen." % (fmt_eur(-80.0), fmt_eur(-35.5), fmt_eur(-7.0)))
        self.assertEqual([w for w in res["warnings"] if "Kategorisieren" in w], [note])
        self.assertIn(note, self.store.load("state.json")["last_run"]["warnings"])
        self.assertIn(note, self.call("/api/status")[1]["last_result"]["warnings"])
        self.wait_report()
        self.assertIn(note, self.call("/api/dataset")[1]["warnings"])                 # ... and in the report (the overview names it)
        for line in logs.output:                             # the plain-text log: how many, never which
            for word in ("Eisenkrause", "Zangenmeier", "Hobelhaus", "80,00"):
                self.assertNotIn(word, line)
        # the note stays through every further sync -- with a change in MoneyMoney (a new last run) or without -- until
        # Kategorisieren was opened, which shows it too; the first sync after that lets it go (it lived in the last run alone:
        # gone with the next new transaction, at night, before anyone saw it)
        noted = lambda r: [w for w in r.get("warnings") or [] if "Kategorisieren" in w]
        asked, ask = [], self.app.request_rebuild            # a new report: only when the notes changed, not with every sync meanwhile
        self.app.request_rebuild = lambda grund="": (asked.append(grund), ask(grund))[1]
        self.addCleanup(self.app.__dict__.pop, "request_rebuild", None)
        MockBridge.state["txs"].append(F.tx("priv.giro", TODAY, -1.5, "Kiosk", "Zeitung", "Lebensmittel"))
        giro["balance"][0][0] = round(giro["balance"][0][0] - 1.5, 2)
        r2 = self.app.do_run(True, False, full=False)
        self.assertEqual((r2["status"], noted(r2), noted(self.store.load("state.json")["last_run"])), ("ok", [note], [note]))
        self.assertEqual(asked, ["after sync"])              # (the sync's own; the report takes the note from where it is kept)
        self.wait_report()
        self.assertIn(note, self.call("/api/dataset")[1]["warnings"])
        del asked[:]
        r3 = self.app.do_run(True, False, full=False)
        self.assertEqual((r3["status"], noted(r3), noted(self.store.load("state.json")["last_run"])), ("unchanged", [note], [note]))
        self.assertEqual(asked, [])                          # nothing changed: no report (it was built anew with every sync)
        # a device that only looks (signed in with the password from elsewhere) is shown the note and leaves it: "seen" is set
        # at the Mac or on an added iPhone that may change things, never by a page merely opened from elsewhere
        import service as MA
        loop = MA.auth.is_loopback
        MA.auth.is_loopback = lambda remote: False
        try:
            self.assertEqual(self.call("/api/categories/unassigned")[1]["dropped"], [note])
        finally:
            MA.auth.is_loopback = loop
        self.assertIs(self.store.load("state.json")["category_notes"]["seen"], False)
        self.assertEqual(noted(self.app.do_run(True, False, full=False)), [note])
        self.assertEqual(asked, [])
        self.assertEqual(self.call("/api/categories/unassigned")[1]["dropped"], [note])
        self.assertEqual(self.call("/api/categories/unassigned")[1]["dropped"], [note])           # (opened twice: still there until a sync)
        self.assertIs(self.store.load("state.json")["category_notes"]["seen"], True)
        r4 = self.app.do_run(True, False, full=False)
        self.assertEqual((noted(r4), noted(self.store.load("state.json")["last_run"]), self.call("/api/categories/unassigned")[1]["dropped"]), ([], [], []))
        self.assertNotIn("category_notes", self.store.load("state.json"))
        self.assertEqual(asked, ["waiting categories dropped"])      # let go: the report follows
        self.wait_report()
        self.assertNotIn(note, self.call("/api/dataset")[1]["warnings"])
        self.app.__dict__.pop("request_rebuild", None)
        # changed in MoneyMoney between Kontor's read and the writing (what Kontor holds is what you saw): found by the fresh read -- named too
        self.assertEqual(later([e])["later"], 1)
        raw[e].update(name="Farbenhaus", amount=-90.0)
        n = len(sets())
        self.app.flush_pending_categories()
        self.assertEqual((len(sets()), categorize.load(self.store)["assignment"]), (n, {}))
        self.assertEqual(self.app.category_notes, ["Kategorisieren: 1 wartende Zuordnung nicht eingetragen – der Umsatz ist in MoneyMoney inzwischen ein anderer "
                                                   "oder nicht mehr da (Leimladen, 24.10.2026, %s). Bitte neu zuordnen." % fmt_eur(-9.0)])
        self.app.category_notes = []                         # (asked directly here, not by a sync: not carried on below)
        raw[e].update(name="Leimladen", amount=-9.0)
        # on an account kept in another currency the note names the amount in it, not in euros
        usd = next(x for x in MockBridge.state["accounts"] if x["uuid"] == F.uid("priv.tr"))
        usd["currency"], usd["balance"] = "USD", [[round(usd["balance"][0][0] - 81.0, 2), "USD"]]
        MockBridge.state["txs"].append(F.tx("priv.tr", date(2026, 10, 26), -81.0, "Hardware Store", "Wrench"))
        self.app.do_run(True, False, full=True)
        g = next(t.id for t in self.app.ledger.txs if t.name == "Hardware Store")
        self.assertEqual(later([g])["later"], 1)
        raw = {t["id"]: t for t in MockBridge.state["txs"]}
        raw[g].update(name="Tool Shed")
        self.app.flush_pending_categories()
        self.assertEqual(self.app.category_notes, ["Kategorisieren: 1 wartende Zuordnung nicht eingetragen – der Umsatz ist in MoneyMoney inzwischen ein anderer "
                                                   "oder nicht mehr da (Hardware Store, 26.10.2026, -81,00 USD). Bitte neu zuordnen."])
        self.app.category_notes = []
        # Kontor's log holds the transaction too: its category under c's number is not Kontor's own for another transaction there --
        # not to take back, and not replaced without your answer
        self.assertEqual([(x["id"], x["undo"]) for x in self.call("/api/categories/written")[1]["items"]], [(c, True)])
        raw[c].update(name="Autohaus", purpose="Anzahlung", amount=-5000.0, **other)
        giro["balance"][0][0] = round(giro["balance"][0][0] - 5000.0 + 12.0, 2)
        self.app.do_run(True, False, full=True)
        self.assertEqual([(x["id"], x["undo"]) for x in self.call("/api/categories/written")[1]["items"]], [(c, False)])
        n = len(sets())
        r = self.call("/api/categories/undo", {"ids": [c]})[1]
        self.assertEqual((r["undone"], r["changed"], len(sets())), (0, 1, n))
        r = self.call("/api/categories/assign", {"ids": [c], "category": "Haushalt / Garten"})[1]
        self.assertEqual((r["mm"]["written"], r["mm"]["foreign"], len(sets())), (0, [{"id": c, "mm": "Haushalt / Werkzeug"}], n))
        # a category renamed in MoneyMoney while an assignment waits (the same category, its id stays): followed -- also when
        # another category took its old name meanwhile (the assignment went to that one); deleted: named
        self.assertEqual(later([e])["later"], 1)
        chosen = F.uid("cat:Werkzeug")
        MockBridge.extra_cats = [("Haushalt", 0, True, {}), ("Werkzeuge", 1, False, {}), ("Werkzeug", 1, False, {}), ("Garten", 1, False, {})]
        F.U["cat:Werkzeuge"], F.U["cat:Werkzeug"] = chosen, "11111111-2222-4333-8444-555555555555"
        try:
            res = self.app.do_run(True, False, full=True)
            self.assertEqual((sets()[-1], raw[e]["categoryPath"]), (("set", e, chosen), "Haushalt\\Werkzeuge"))
            self.assertEqual(([w for w in res.get("warnings") or [] if "Kategorisieren" in w], categorize.load(self.store)["assignment"]), ([], {}))
            self.assertEqual(categorize.mm_of(next(t for t in self.app.ledger.txs if t.id == e)), "Haushalt / Werkzeuge")
        finally:
            F.U["cat:Werkzeug"] = chosen; F.U.pop("cat:Werkzeuge", None)
        self.assertEqual(later([f], "Haushalt / Garten")["later"], 1)
        MockBridge.extra_cats = [("Haushalt", 0, True, {}), ("Werkzeuge", 1, False, {})]          # "Garten" deleted there
        n = len(sets())
        res = self.app.do_run(True, False, full=True)
        self.assertEqual((len(sets()), categorize.load(self.store)["assignment"]), (n, {}))
        self.assertEqual([w for w in res["warnings"] if "Kategorisieren" in w],
                         ["Kategorisieren: Wartende Zuordnungen nicht eingetragen – die Kategorie gibt es in MoneyMoney nicht mehr (Haushalt / Garten). Bitte neu zuordnen."])
        # a waiting record without its transaction (as a version before this kept them): never entered -- dropped, and said
        self.assertEqual(self.call("/api/categories/unassigned")[1]["dropped"], [w for w in res["warnings"] if "Kategorisieren" in w])
        with categorize.LOCK:
            kat = categorize.load(self.store); kat["assignment"][str(f)] = {"k": "Haushalt / Werkzeuge", "q": "manual", "p": 1}; categorize.save(self.store, kat)
        n = len(sets())
        res = self.app.do_run(True, False, full=True)
        self.assertEqual((len(sets()), categorize.load(self.store)["assignment"], raw[f]["categoryPath"]), (n, {}, ""))
        self.assertEqual(len([w for w in res["warnings"] if "nicht mehr da" in w]), 1)

    def test_waiting_categories_one_account_and_no_answer(self):
        """An account MoneyMoney does not export on its own does not hold up what waits for the others (it keeps waiting itself).
        MoneyMoney carried a category out without answering in time: entered, so it is under Eingetragen and can be taken back.
        The requests take a list of whole transaction numbers and nothing else."""
        tid, raw, sets = self._categories_world([F.tx("priv.giro", date(2026, 10, 20), -80.0, "Eisenkrause", "Werkzeug"),
                                                 F.tx("priv.tr", date(2026, 10, 21), -81.0, "Zangenmeier", "Zange"),
                                                 F.tx("priv.giro", date(2026, 10, 22), -82.0, "Saegewerk Nord", "Säge")])
        a, b, c = tid["Eisenkrause"], tid["Zangenmeier"], tid["Saegewerk Nord"]
        orig = self.app.mm_write_allowed
        self.app.mm_write_allowed = lambda local: False
        try:
            self.call("/api/categories/assign", {"ids": [a], "category": "Haushalt / Werkzeug"}); self.call("/api/categories/assign", {"ids": [b], "category": "Haushalt / Garten"})
        finally:
            self.app.mm_write_allowed = orig
        real = MockBridge.export_transactions

        def not_alone(bridge, from_date, to_date=None, account=None):
            if account == F.uid("priv.giro"):
                raise mm_bridge.MoneyMoneyError("this account is not exported on its own")
            return real(bridge, from_date, to_date, account)
        MockBridge.export_transactions = not_alone
        try:
            for _ in range(2):
                self.app.flush_pending_categories()
                self.assertEqual(([w[1] for w in sets()], sorted(categorize.load(self.store)["assignment"])), ([b], [str(a)]))
                self.assertEqual(self.app.category_notes, [])
        finally:
            MockBridge.export_transactions = real
        self.app.flush_pending_categories()
        self.assertEqual(([w[1] for w in sets()], categorize.load(self.store)["assignment"]), ([b, a], {}))
        # no answer in time for the last one, though MoneyMoney carried it out
        real_set = MockBridge.set_transaction

        def slow(bridge, tx_id, category=None):
            real_set(bridge, tx_id, category)
            if tx_id == c:
                raise mm_bridge.MoneyMoneyTimeout("no answer in time")
        MockBridge.set_transaction = slow
        try:
            r = self.call("/api/categories/assign", {"ids": [c], "category": "Haushalt / Werkzeug"})[1]
        finally:
            MockBridge.set_transaction = real_set
        self.assertEqual((r["mm"]["written"], r["mm"]["later"], raw[c]["categoryPath"]), (1, 0, "Haushalt\\Werkzeug"))
        self.assertEqual(sorted((x["id"], x["undo"]) for x in self.call("/api/categories/written")[1]["items"]), sorted([(a, True), (b, True), (c, True)]))
        r = self.call("/api/categories/undo", {"ids": [c]})[1]
        self.assertEqual((r["undone"], r["error"], raw[c]["categoryPath"]), (1, 0, "Unkategorisiert"))
        # only a list of whole numbers (or their digits, service.id_list) names transactions ("12" is not 1 and 2; 1.9 and true are not 1)
        for path, body in (("/api/categories/assign", {"category": "Haushalt / Werkzeug"}), ("/api/categories/undo", {}), ("/api/categories/conflicts", {"take": "mm"})):
            for ids in ("12", [1.9], [True], 5, [None], ["x"], [[1]], {"1": 2}):
                code, r = self.call(path, dict(body, ids=ids))
                self.assertEqual((code, r.get("error")), (400, "Ungültige Umsätze angegeben."), (path, ids))
            self.assertEqual(self.call(path, dict(body, ids=[]))[1].get("error"), "Keine Umsätze angegeben.", path)
        self.assertEqual(categorize.load(self.store)["assignment"], {})

    def test_category_without_an_answer_in_time_is_found_at_the_next_sync(self):
        """MoneyMoney does not answer in time (a dialog is open there) -- neither the entry nor the read right after -- and carries
        the entry out later. Kontor keeps what it tried, with the category from before and the transaction; the next sync reads
        it again: entered after all, it is in the log (under Eingetragen, to take back) -- it was cleared away unseen. The same
        for taking back; and what was not carried out is entered by the sync as any waiting assignment, once."""
        tid, raw, sets = self._categories_world([F.tx("priv.giro", date(2026, 10, 20), -80.0, "Eisenkrause", "Werkzeug"),
                                                 F.tx("priv.giro", date(2026, 10, 21), -81.0, "Zangenmeier", "Zange"),
                                                 F.tx("priv.giro", date(2026, 10, 22), -82.0, "Saegewerk Nord", "Säge"),
                                                 F.tx("priv.giro", date(2026, 10, 23), -83.0, "Hobelhaus", "Hobel")])
        a, b, c, d = tid["Eisenkrause"], tid["Zangenmeier"], tid["Saegewerk Nord"], tid["Hobelhaus"]
        real_set, real_read = MockBridge.set_transaction, MockBridge.export_transactions
        silent = {"read": False, "carried": True}

        def no_answer(bridge, tx_id, category=None):
            if silent["carried"]:
                real_set(bridge, tx_id, category)                # MoneyMoney carries it out ...
            silent["read"] = True
            raise mm_bridge.MoneyMoneyTimeout("no answer in time")     # ... without answering in time

        def read(bridge, from_date, to_date=None, account=None):
            if silent["read"]:                                   # nor does it answer the read right after
                silent["read"] = False
                raise mm_bridge.MoneyMoneyTimeout("no answer in time")
            return real_read(bridge, from_date, to_date, account)

        def hanging(call, *args):
            MockBridge.set_transaction, MockBridge.export_transactions = no_answer, read
            try:
                return self.call(call, *args)[1]
            finally:
                MockBridge.set_transaction, MockBridge.export_transactions = real_set, real_read
                silent["read"] = False
        tried = lambda: self.store.load("state.json").get("mm_category_tried") or {}
        entered = lambda: [(x["id"], x["old"], x["new"], x["undo"]) for x in self.call("/api/categories/written")[1]["items"]]
        held = lambda i: categorize.mm_of(next(t for t in self.app.ledger.txs if t.id == i))
        sig = lambda day, cents, name: [F.uid("priv.giro"), day, cents, name]
        # assigning
        r = hanging("/api/categories/assign", {"ids": [a], "category": "Haushalt / Werkzeug"})
        self.assertEqual((r["mm"]["written"], r["mm"]["later"], raw[a]["categoryPath"]), (0, 1, "Haushalt\\Werkzeug"))
        self.assertEqual((tried(), entered()), ({str(a): {"new": "Haushalt / Werkzeug", "old": "", "t": sig("2026-10-20", -8000, "Eisenkrause")}}, []))
        n = len(sets())
        self.app.do_run(True, False, full=True)
        self.assertEqual((len(sets()), tried(), categorize.load(self.store)["assignment"]), (n, {}, {}))       # nothing sent again
        self.assertEqual((entered(), held(a)), ([(a, "", "Haushalt / Werkzeug", True)], "Haushalt / Werkzeug"))
        # taking back, with an answer to the read: taken back (MoneyMoney's "Unkategorisiert" reads back as none)
        MockBridge.set_transaction = no_answer
        try:
            r = self.call("/api/categories/undo", {"ids": [a]})[1]
        finally:
            MockBridge.set_transaction = real_set
            silent["read"] = False
        self.assertEqual((r["undone"], r["error"], raw[a]["categoryPath"], entered(), tried(), held(a)), (1, 0, "Unkategorisiert", [], {}, ""))
        # taking back without any answer: not known yet -- the entry stays in the log until the sync has read it again
        self.assertEqual(self.call("/api/categories/assign", {"ids": [b], "category": "Haushalt / Garten"})[1]["mm"]["written"], 1)
        r = hanging("/api/categories/undo", {"ids": [b]})
        self.assertEqual((r["undone"], r["open"], raw[b]["categoryPath"]), (0, 1, "Unkategorisiert"))
        self.assertEqual((tried(), [x[0] for x in entered()]),
                         ({str(b): {"new": "Unkategorisiert", "old": "Haushalt / Garten", "t": sig("2026-10-21", -8100, "Zangenmeier"), "undo": 1}}, [b]))
        n = len(sets())
        self.app.do_run(True, False, full=True)
        self.assertEqual((len(sets()), tried(), entered(), held(b)), (n, {}, [], ""))
        # not carried out after all: the sync enters what waits, as ever -- once, and logged once
        silent["carried"] = False
        r = hanging("/api/categories/assign", {"ids": [c], "category": "Haushalt / Werkzeug"})
        self.assertEqual((r["mm"]["later"], raw[c]["categoryPath"], list(tried())), (1, "", [str(c)]))
        n = len(sets())
        self.app.do_run(True, False, full=True)
        self.assertEqual((sets()[n:], tried(), entered()), ([("set", c, F.uid("cat:Werkzeug"))], {}, [(c, "", "Haushalt / Werkzeug", True)]))
        # another category there by then (set by hand), or another transaction under the number: nothing is logged for it
        silent["carried"] = True
        r = hanging("/api/categories/assign", {"ids": [d], "category": "Haushalt / Werkzeug"})
        self.assertEqual((r["mm"]["later"], list(tried())), (1, [str(d)]))
        raw[d].update(name="Finanzamt", amount=-4321.0)
        giro = next(x for x in MockBridge.state["accounts"] if x["uuid"] == F.uid("priv.giro"))
        giro["balance"][0][0] = round(giro["balance"][0][0] - 4321.0 + 83.0, 2)
        n = len(sets())
        self.app.do_run(True, False, full=True)
        self.assertEqual((len(sets()), tried(), [x[0] for x in entered()], categorize.load(self.store)["assignment"]), (n, {}, [c], {}))

    def test_a_conflict_is_about_the_transaction_you_assigned(self):
        """A conflict holds the transaction it is about (account, day, amount, name) and your category by its id. Under the same
        number another transaction later (MoneyMoney's database restored): the conflict is gone -- "Meine übernehmen" wrote your
        category over that other one's. Your category renamed in MoneyMoney: the conflict follows it (it could not be entered)."""
        tid, raw, sets = self._categories_world([F.tx("priv.giro", date(2026, 10, 20), -80.0, "Eisenkrause", "Werkzeug"),
                                                 F.tx("priv.giro", date(2026, 10, 21), -81.0, "Zangenmeier", "Zange")])
        a, b = tid["Eisenkrause"], tid["Zangenmeier"]
        orig = self.app.mm_write_allowed
        self.app.mm_write_allowed = lambda local: False          # from elsewhere: yours waits ...
        try:
            self.call("/api/categories/assign", {"ids": [a, b], "category": "Haushalt / Werkzeug"})
        finally:
            self.app.mm_write_allowed = orig
        for i in (a, b):                                         # ... and MoneyMoney got another one by hand meanwhile
            raw[i].update(categoryPath="Haushalt\\Garten", category="Garten")
        self.app.do_run(True, False, full=True)
        conflicts = lambda: sorted((x["id"], x["name"], x["mine"], x["mm"]) for x in self.call("/api/categories/conflicts")[1]["items"])
        self.assertEqual(conflicts(), [(a, "Eisenkrause", "Haushalt / Werkzeug", "Haushalt / Garten"), (b, "Zangenmeier", "Haushalt / Werkzeug", "Haushalt / Garten")])
        kept = categorize.load(self.store)["conflicts"][str(a)]
        self.assertEqual((kept["t"], kept["u"]), ([F.uid("priv.giro"), "2026-10-20", -8000, "Eisenkrause"], F.uid("cat:Werkzeug")))
        # another transaction under a's number, with a category of its own
        raw[a].update(name="Finanzamt", purpose="Einkommensteuer", amount=-4321.0, bookingDate=F._dt(date(2026, 9, 3)), valueDate=F._dt(date(2026, 9, 3)),
                      categoryPath="Wohnen\\Miete", category="Miete")
        giro = next(x for x in MockBridge.state["accounts"] if x["uuid"] == F.uid("priv.giro"))
        giro["balance"][0][0] = round(giro["balance"][0][0] - 4321.0 + 80.0, 2)
        # (before the next sync has read it: Kontor still holds the old one -- the fresh read just before writing finds the other)
        n = len(sets())
        r = self.call("/api/categories/conflicts", {"ids": [a], "take": "mine", "confirmed": {str(a): "Haushalt / Garten"}})[1]
        self.assertEqual((r["written"], len(sets()), raw[a]["categoryPath"]), (0, n, "Wohnen\\Miete"))
        self.app.do_run(True, False, full=True)
        self.assertEqual(([x[0] for x in conflicts()], self.call("/api/status")[1]["category_conflicts"], list(categorize.load(self.store)["conflicts"])), ([b], 1, [str(b)]))
        r = self.call("/api/categories/conflicts", {"ids": [a], "take": "mine", "confirmed": {str(a): "Wohnen / Miete"}})[1]
        self.assertEqual((r["written"], r["error"], len(sets()), raw[a]["categoryPath"]), (0, 1, n, "Wohnen\\Miete"))
        # your category renamed in MoneyMoney (its id stays), another one took its name: the conflict is about the one you chose
        chosen = F.uid("cat:Werkzeug")
        MockBridge.extra_cats = [("Haushalt", 0, True, {}), ("Werkzeuge", 1, False, {}), ("Werkzeug", 1, False, {}), ("Garten", 1, False, {})]
        F.U["cat:Werkzeuge"], F.U["cat:Werkzeug"] = chosen, "11111111-2222-4333-8444-555555555555"
        try:
            self.app.do_run(True, False, full=True)
            self.assertEqual(conflicts(), [(b, "Zangenmeier", "Haushalt / Werkzeuge", "Haushalt / Garten")])
            r = self.call("/api/categories/conflicts", {"ids": [b], "take": "mine", "confirmed": {str(b): "Haushalt / Garten"}})[1]
            self.assertEqual((r["written"], r["error"], sets()[-1], raw[b]["categoryPath"]), (1, 0, ("set", b, chosen), "Haushalt\\Werkzeuge"))
        finally:
            F.U["cat:Werkzeug"] = chosen; F.U.pop("cat:Werkzeuge", None)
        self.assertEqual(conflicts(), [])

    def test_mixed_category_hint_and_confirmed(self):
        """A payment far larger than the rest of its category (a purchase among the insurance premiums): "gemischt?" under
        Cashflow-Positionen and in the overview's data; "Passt so" confirms it (saved, not reported again). No figure changes."""
        MockBridge.state["txs"].append(F.tx("priv.giro", TODAY - timedelta(days=40), -50000.0, "Autohaus", "Kaufvertrag", "Versicherungen\\Haftpflicht"))
        self.login(); self.run_and_wait()
        mixed = self.store.load("dataset.json")["categories"]["mixed"]
        self.assertEqual([(m["path"], len(m["ids"]), m["sum"]) for m in mixed], [("Versicherungen / Haftpflicht", 1, -50000.0)])
        code, p = self.call("/api/categories/positions")
        k = {r["path"]: r for r in p["categories"]}
        self.assertEqual(k["Versicherungen / Haftpflicht"]["mixed"], {"ids": mixed[0]["ids"], "sum": -50000.0})
        self.assertNotIn("mixed", k["Lebensmittel"])
        cf_vorher = json.dumps(self.store.load("dataset.json")["areas"][F.uid("priv")]["cashflow"]["sections"], sort_keys=True)
        code, r = self.call("/api/categories/positions", {"mixed_ok": mixed[0]["ids"], "wait": True})
        self.assertEqual(code, 200); self.assertEqual(r["config"]["cashflow"]["mixed_ok"], mixed[0]["ids"])
        self.assertEqual(r["config"]["cashflow"]["positions"], {})                          # the positions untouched
        self.assertEqual(self.store.load("dataset.json")["categories"]["mixed"], [])
        code, p = self.call("/api/categories/positions")
        self.assertNotIn("mixed", {r["path"]: r for r in p["categories"]}["Versicherungen / Haftpflicht"])
        self.assertEqual(json.dumps(self.store.load("dataset.json")["areas"][F.uid("priv")]["cashflow"]["sections"], sort_keys=True), cf_vorher)
        code, r = self.call("/api/categories/positions", {"mixed_ok": ["1"]})
        self.assertEqual(code, 400)

    def test_cashflow_positionen(self):
        """Kategorien -> Cashflow-Positionen: Kontor schlaegt je Kategorie eine Position vor, deine Wahl gilt auch darunter;
        Steuer und MoneyMoney bleiben unberuehrt."""
        self.login(); self.run_and_wait()
        def rows(area="priv"):
            b = self.store.load("dataset.json")["areas"][F.uid(area)]
            return {z["row"]: z for sek in b["cashflow"]["sections"] for z in sek["rows"]}
        self.assertIn("Einnahmen / Gehalt", {d["category"] for d in rows()["Arbeitseinkommen"]["details"]})
        code, p = self.call("/api/categories/positions")
        k = {r["path"]: r for r in p["categories"]}
        self.assertEqual((k["Einnahmen / Gehalt"]["proposal"], k["Wohnen / Miete"]["proposal"]), ("work_income", "housing"))
        self.assertGreater(k["Lebensmittel"]["count_all"], 0); self.assertIsNone(k["Einnahmen / Gehalt"]["own"])
        steuer_vorher = json.dumps(self.store.load("dataset.json")["tax"], sort_keys=True)
        code, r = self.call("/api/categories/positions", {"positions": {"Einnahmen / Gehalt": "other_income", "Wohnen": "ignore"}, "wait": True})
        self.assertEqual(code, 200); self.assertEqual(r["config"]["cashflow"]["positions"], {"Einnahmen / Gehalt": "other_income", "Wohnen": "ignore"})
        z = rows()
        self.assertNotIn("Arbeitseinkommen", z); self.assertIn("Einnahmen / Gehalt", {d["category"] for d in z["Sonstige Einnahmen"]["details"]})
        self.assertNotIn("Wohnen", z)                                                        # with "Wohnen / Miete" below it
        ue = self.store.load("dataset.json")["areas"][F.uid("priv")]["cashflow"]["reconciliation"]
        self.assertTrue(any(g[0] == "ue_ignoriert" for m in ue.values() for g in m["reasons"]))
        self.assertEqual(json.dumps(self.store.load("dataset.json")["tax"], sort_keys=True), steuer_vorher)
        # back to Kontor's proposal; a transfer category; nothing unknown
        code, r = self.call("/api/categories/positions", {"positions": {"Einnahmen / Gehalt": "", "Wohnen": "", "Lebensmittel": "transfer"}, "wait": True})
        self.assertEqual(r["config"]["cashflow"]["positions"], {"Lebensmittel": "transfer"})
        self.assertIn("Arbeitseinkommen", rows()); self.assertNotIn("Lebenshaltung", rows())
        code, p = self.call("/api/categories/positions")
        self.assertEqual({x["path"]: x for x in p["categories"]}["Lebensmittel"]["own"], "transfer")
        code, r = self.call("/api/categories/positions", {"positions": {"Lebensmittel": ""}})
        self.assertEqual(r["config"]["cashflow"]["positions"], {})
        self.assertEqual(self.call("/api/categories/positions", {"positions": {"Lebensmittel": "erfunden"}})[0], 400)
        self.assertEqual(self.call("/api/categories/positions", {"accounts": {"Sparen": "kein Konto"}})[0], 400)
        # the account per recipient (Zielkonto je Empfänger): your choice for the broker comes before the category's account
        an = lambda: {a["key"]: a for a in self.store.load("dataset.json")["areas"][F.uid("priv")]["cashflow"]["saving_recipients"]}
        self.assertEqual((an()["broker"]["how"], an()["broker"]["target"]), ("category", F.uid("priv.depot")))
        code, r = self.call("/api/categories/positions", {"recipient": {F.uid("priv"): {"broker": "external"}}, "wait": True})
        self.assertEqual(r["config"]["cashflow"]["recipient_to_account"], {F.uid("priv"): {"broker": "external"}})
        self.assertEqual(an()["broker"]["how"], "external"); self.assertIn("Sparen & Anlegen", {z["group"] for z in rows().values()})
        self.assertEqual(self.call("/api/categories/positions", {"recipient": {F.uid("priv"): {"broker": "kein Konto"}}})[0], 400)
        self.assertEqual(self.call("/api/categories/positions", {"recipient": {F.uid("priv"): ["broker"]}})[0], 400)
        code, r = self.call("/api/categories/positions", {"recipient": {F.uid("priv"): {"broker": ""}}, "wait": True})
        self.assertEqual(r["config"]["cashflow"]["recipient_to_account"], {}); self.assertEqual(an()["broker"]["how"], "category")
        self.assertFalse([w for b in MockBridge.instances for w in b.written if w[0] == "set" and w[2] is not None])

    def test_positions_taken_over_for_setup(self):
        """The setup's step "Cashflow-Positionen" is needed, though Kontor fills them with its proposals: "Übernehmen und weiter"
        (confirmed) takes them over as they stand -- nothing else changes, no new report; anything but true is no confirmation;
        a stored value that is no switch opens the step again instead of failing."""
        self.login(); self.run_and_wait()
        self.assertNotIn("positions_confirmed", self.store.load("config.json").get("cashflow") or {})
        vorher = json.dumps(self.store.load("dataset.json")["areas"], sort_keys=True)
        for no in (1, "true", None, False):
            code, r = self.call("/api/categories/positions", {"confirmed": no})
            self.assertEqual(code, 200); self.assertNotIn("positions_confirmed", r["config"]["cashflow"])
        code, r = self.call("/api/categories/positions", {"confirmed": True})
        self.assertEqual(code, 200); self.assertIs(r["config"]["cashflow"]["positions_confirmed"], True)
        self.assertEqual(r["config"]["cashflow"]["positions"], {}); self.assertIs(r["report"], False)       # proposals as they are
        self.assertIs(self.store.load("config.json")["cashflow"]["positions_confirmed"], True)
        self.assertEqual(json.dumps(self.store.load("dataset.json")["areas"], sort_keys=True), vorher)
        # a choice with it: saved and counted as before (the report anew), the confirmation stays
        code, r = self.call("/api/categories/positions", {"positions": {"Lebensmittel": "transfer"}, "confirmed": True, "wait": True})
        self.assertEqual(code, 200); self.assertTrue(r["report"])
        self.assertEqual((r["config"]["cashflow"]["positions"], r["config"]["cashflow"]["positions_confirmed"]), ({"Lebensmittel": "transfer"}, True))
        code, r = self.call("/api/categories/positions", {"positions": {"Lebensmittel": ""}, "wait": True})
        self.assertIs(r["config"]["cashflow"]["positions_confirmed"], True)
        for bad in ("ja", 1, [], {}):
            self.assertNotIn("positions_confirmed", core.merged_config({"cashflow": {"positions_confirmed": bad}})["cashflow"])
        self.assertIs(core.merged_config({"cashflow": {"positions_confirmed": True}})["cashflow"]["positions_confirmed"], True)
        self.assertFalse([w for b in MockBridge.instances for w in b.written if w[0] == "set" and w[2] is not None])

    def test_zugriff_vom_iphone(self):
        """Zugriff von anderen Geraeten: Stand, Ein-/Ausschalten nur am Mac, von unterwegs nur ansehen (Standard),
        Offline-Kopie abschaltbar."""
        import service as MA
        self.login(); self.run_and_wait()
        code, r = self.call("/api/remote")
        self.assertEqual(code, 200); self.assertFalse(r["active"]); self.assertTrue(r["read_only"]); self.assertTrue(r["offline_copy"]); self.assertTrue(r["local"])
        # ohne Tailscale: Einschalten scheitert mit Hinweis, nichts geaendert
        self.app._ts_cache = (time.time() + 999, {"found": False})
        orig_status = MA.App.tailscale
        MA.App.tailscale = lambda app, fresh=False: {"found": False}
        try:
            code, r = self.call("/api/remote", {"action": "enable"})
            self.assertFalse(r["ok"]); self.assertEqual(self.app.config["ui"]["bind"], "127.0.0.1")
            # mit Tailscale (verbunden), ohne Zertifikat
            MA.App.tailscale = lambda app, fresh=False: {"found": True, "connected": True, "ip": "100.101.102.103", "name": "mac.example.ts.net", "https": False, "devices": []}
            code, r = self.call("/api/remote", {"action": "enable_http"})
            self.assertTrue(r["ok"]); self.assertFalse(r["restart"])                     # im Test kein echter Neustart
            self.assertEqual(self.app.config["ui"]["bind"], "100.101.102.103")
            self.assertEqual(r["info"]["url"], "http://100.101.102.103:8765/"); self.assertTrue(r["info"]["active"])
            code, r = self.call("/api/remote", {"action": "disable"})
            self.assertEqual(self.app.config["ui"]["bind"], "127.0.0.1")
        finally:
            MA.App.tailscale = orig_status
        # von unterwegs (nicht vom Mac): Stand ja, Aenderungen nein (Standard "nur ansehen")
        orig = MA.auth.is_loopback
        MA.auth.is_loopback = lambda remote: False
        try:
            self.assertEqual(self.call("/api/remote")[1]["local"], False)
            code, r = self.call("/api/plan", {"area": F.uid("priv"), "row": "income/Arbeitseinkommen", "method": "fix", "amount": "1"})
            self.assertEqual(code, 403); self.assertIn("nur ansehen", r["error"])
            self.assertEqual(self.call("/api/remote", {"action": "disable"})[0], 403)
        finally:
            MA.auth.is_loopback = orig
        code, r = self.call("/api/remote", {"action": "settings", "remote_read_only": False, "offline_copy": False})
        self.assertTrue(r["ok"]); self.assertFalse(r["info"]["read_only"])
        MA.auth.is_loopback = lambda remote: False
        try:
            # changes allowed -- but this session was signed in with the password, not from an added iPhone: still only looking
            # (an added iPhone, Face ID for each change, what stays at the Mac: tests/test_passkeys.py)
            code, r = self.call("/api/plan", {"area": F.uid("priv"), "row": "income/Arbeitseinkommen", "method": "fix", "amount": "1"})
            self.assertEqual((code, r.get("read_only")), (403, True))
            st = self.call("/api/status")[1]
            self.assertEqual((st["read_only"], st["read_only_why"], st["trusted"]), (True, "http", False))     # (no https here: no passkeys)
            self.assertIsNone(self.call("/api/offline/verifier")[1]["offline"])            # keine Offline-Kopie
            self.assertFalse(self.call("/api/session")[1]["offline_copy"])
            cfg = copy.deepcopy(self.app.config); cfg.setdefault("schedule", {})["interval_minutes"] = 45
            self.assertEqual(self.call("/api/config", {"config": cfg}, method="PUT")[0], 403)
            runs = []; orig_run = self.app.do_run
            self.app.do_run = lambda dry, force, **kw: runs.append(dry)
            try:
                self.assertEqual(self.call("/api/run", {})[0], 202); time.sleep(0.2)            # a sync changes nothing: a test run
                self.assertEqual(self.call("/api/run", {"dry_run": False})[0], 403)
                self.assertEqual(self.call("/api/rules/preview", {"config": self.app.config})[0], 200)
            finally:
                self.app.do_run = orig_run
            self.assertEqual(runs, [True])                                                  # a dry run, whatever the test mode says
        finally:
            MA.auth.is_loopback = orig

    def test_port_aendern(self):
        """Port change: only from the Mac, must be free and valid; the answer tells the page to follow to the new port."""
        import socket
        import service as MA
        self.login()
        cfg = copy.deepcopy(self.app.config)
        busy = socket.socket(); busy.bind(("127.0.0.1", 0)); busy.listen(1)
        try:
            cfg["ui"]["port"] = busy.getsockname()[1]
            code, r = self.call("/api/config", {"config": cfg}, method="PUT")
            self.assertEqual(code, 409); self.assertIn(str(busy.getsockname()[1]), r["error"])
        finally:
            busy.close()
        cfg["ui"]["port"] = 80
        self.assertEqual(self.call("/api/config", {"config": cfg}, method="PUT")[0], 400)
        free = socket.socket(); free.bind(("127.0.0.1", 0)); port = free.getsockname()[1]; free.close()
        cfg["ui"]["port"] = port
        orig = MA.auth.is_loopback
        MA.auth.is_loopback = lambda remote: False
        try:
            self.assertEqual(self.call("/api/config", {"config": cfg}, method="PUT")[0], 403)    # not from the iPhone
        finally:
            MA.auth.is_loopback = orig
        code, r = self.call("/api/config", {"config": cfg}, method="PUT")
        self.assertEqual(code, 200); self.assertEqual(r["port"], port); self.assertTrue(r["instance"])
        self.assertFalse(r["restart"])                                                       # no real restart in tests
        self.assertEqual(self.app.config["ui"]["port"], port)
        self.assertEqual(self.call("/api/session")[1]["instance"], r["instance"])

    def test_abruf_offline_erkennung(self):
        """MoneyMoney setzt den Abrufzeitpunkt auch bei Offline-Konten: Regelziele und Konten ohne Nummern zaehlen nicht fuer den Datenstand."""
        self.login(); self.run_and_wait()
        led = copy.deepcopy(self.app.ledger)
        neu = max(a.refresh for a in led.accounts.values() if a.refresh)
        for key in ("ga.vd", "priv.bet.ga"):                 # Regelziele mit Zeitstempel (wie nach einer Buchung)
            led.accounts[F.uid(key)].refresh = neu - timedelta(days=20)
        led.fp = "x"; self.app.ledger = led
        kinds = core.abruf_arten(led, self.app.config)
        self.assertEqual(kinds[F.uid("ga.vd")]["kind"], "offline"); self.assertEqual(kinds[F.uid("ga.vd")]["reason"], "Offline-Konto")
        self.assertEqual(kinds[F.uid("priv.bet.ga")]["kind"], "offline")
        self.assertEqual(kinds[F.uid("priv.giro")]["kind"], "online"); self.assertEqual(kinds[F.uid("priv.depot")]["kind"], "online")
        self.assertEqual(self.app.bankabruf()["back_count"], 0)
        code, r = self.call("/api/sync"); self.assertEqual(code, 200)
        self.assertEqual([k["uuid"] for k in r["accounts"]][:3], [a.uuid for a in led.accounts.values() if not a.group and a.path][:3])   # Reihenfolge wie MoneyMoney
        self.assertTrue(r["read_at"]); self.assertIn("area", r["accounts"][0])
        # eigene Festlegung: Giro nicht abgerufen -> offline; zurueck -> wieder erkannt
        code, r = self.call("/api/sync", {"account": F.uid("priv.giro"), "fetched": False}); self.assertEqual(code, 200)
        self.assertEqual([k for k in r["fetch"]["accounts"] if k["uuid"] == F.uid("priv.giro")][0]["kind"], "offline")
        self.assertEqual(len(self.store.load("config.json")["fetch"]["offline"]), 1)
        self.call("/api/sync", {"account": F.uid("priv.giro"), "fetched": True})
        self.assertEqual(self.store.load("config.json")["fetch"], {"online": [], "offline": []})
        # Kontenliste in der Reihenfolge von MoneyMoney (nicht alphabetisch)
        code, k = self.call("/api/accounts")
        self.assertEqual([x["uuid"] for x in k["accounts"]], [a.uuid for a in led.accounts.values() if a.path])
        self.assertEqual([x for x in k["accounts"] if x["uuid"] == F.uid("priv.giro")][0]["role_proposal"], "cash")

    def test_schnellabgleich_und_luecken(self):
        """Kurzer Blick in MoneyMoney genuegt: Kontenliste lesen, Depotstand im Monat des Abrufs merken; Abruf waehrend Kontor
        nicht lief -> Hinweis auf moeglicherweise fehlende Monate."""
        from datetime import datetime as dt
        self.login()
        import service as MA
        MA.is_running = lambda: True
        try:
            depot = [a for a in MockBridge.state["accounts"] if a["uuid"] == F.uid("priv.depot")][0]
            depot["refreshTimestamp"] = F._dt(date(2026, 10, 31))           # Abruf am 31.10.
            self.app.prev_seen = dt(2026, 9, 15, 12, 0)                     # Kontor lief zuletzt am 15.09.
            self.app.capture()
            st = self.store.load("state.json")
            mk = [k for k, v in st["snapshots"].items() if F.uid("priv.depot") in v and k <= "2026-10"]
            self.assertTrue(mk, st["snapshots"].keys())                     # Depot im Monat des Abrufs (Ortszeit 30./31.10.)
            gaps = st.get("gaps") or []
            self.assertEqual(len(gaps), 1); self.assertEqual(gaps[0]["account"], F.uid("priv.depot")); self.assertEqual(gaps[0]["months"][0], "2026-09")
            code, r = self.call("/api/sync"); self.assertEqual(len(r["gaps"]), 1)
            code, stt = self.call("/api/status"); self.assertEqual(stt["moneymoney"]["gaps"], 1)
            self.call("/api/sync/gaps", {}); self.assertFalse(self.store.load("state.json").get("gaps"))
            # unveraendert -> kein erneuter Abgleich; geaendert -> voller Abgleich wird angestossen
            self.app.mm_retry_at = None; self.app.capture(); self.assertIsNone(self.app.mm_retry_at)
            self.app.config.setdefault("schedule", {})["automatic"] = True
            depot["balance"][0][0] += 1000; self.app.capture(); self.assertIsNotNone(self.app.mm_retry_at)
            import time as _t
            self.assertGreater(self.app.mm_retry_at, _t.time() + 30)            # erst wenn MoneyMoney fertig abgerufen hat
            self.app.do_run(True, force=False); self.assertIsNone(self.app.mm_retry_at)   # Lauf (Testmodus) hat den Stand gelesen
            self.app.capture(); self.assertIsNone(self.app.mm_retry_at)          # -> kein zweiter Lauf hinterher
            # Mac schlief (kein Abruf seit dem letzten Lauf) -> keine Meldung
            self.app.prev_seen = dt(2026, 11, 6, 12, 0); self.app._check_gaps(accounts_from_export(MockBridge.state["accounts"]))
            self.assertFalse(self.store.load("state.json").get("gaps"))
        finally:
            import mm_bridge as MB
            MA.is_running = MB.is_running

    def _mm_db(self, compat=None, mit_verlauf=True, passwort="ge'heim", zeit="unix", versatz=False, depot="value"):
        """Erfundene MoneyMoney-Datenbank (SQLCipher) im Aufbau des Originals: accounts (ohne UUID; Zuordnung ueber IBAN,
        Kontonummer + BLZ oder Name), balance_chart (Saldo je Zeitpunkt), portfolio_chart (Wert je Wertpapier, fuer das Depot),
        Zugangsdaten, Umsaetze, Volltextsuche mit eigenem Tokenizer, eigene Sortierfolge."""
        import subprocess as sp
        from datetime import datetime as DT
        led = self.app.ledger
        leaves = [a for a in led.accounts.values() if not a.group]
        ts = lambda d: int((DT(d.year, d.month, d.day) - (DT(2001, 1, 1) if zeit == "cocoa" else DT(1970, 1, 1))).total_seconds())
        q = lambda v: "NULL" if v in (None, "") else "'%s'" % str(v).replace("'", "''")
        sql = ["CREATE TABLE accounts(rowid INTEGER PRIMARY KEY, bank_key INTEGER, account TEXT, subaccount TEXT, bankcode TEXT, portfolio INTEGER, iban TEXT, "
               "currency TEXT, name TEXT COLLATE NOCASE, cred TEXT, userdata BLOB);",
               "CREATE TABLE banks(rowid INTEGER PRIMARY KEY, username TEXT, credential TEXT);", "INSERT INTO banks VALUES(1, 'GEHEIM-NUTZER', 'GEHEIM-PIN');",
               "CREATE VIRTUAL TABLE transactions_fts USING fts4(content, tokenize=simple);", "INSERT INTO transactions_fts VALUES('Suchtext');",
               "CREATE TABLE transactions(rowid INTEGER PRIMARY KEY, local_account_key INTEGER, timestamp INTEGER, amount REAL, unformatted_purpose TEXT);"]
        if mit_verlauf:
            sql += ["CREATE TABLE balance_chart(account_key INTEGER, currency TEXT, timestamp INTEGER, balance REAL);",
                    "CREATE TABLE securities(rowid INTEGER PRIMARY KEY, account_key INTEGER, quantity REAL, deleted INTEGER, comment TEXT);",
                    "CREATE TABLE portfolio_chart(account_key INTEGER, currency TEXT, timestamp INTEGER, balance REAL, securities_key INTEGER);"]
        rows = [(a, a.name) for a in leaves] + [(None, "Fremdes Konto")]
        for i, (a, name) in enumerate(rows, 1):
            if a is None:
                sql.append("INSERT INTO accounts VALUES(%d, 1, '999', NULL, '10050000', 0, NULL, 'EUR', 'Fremdes Konto', 'GEHEIM-%d', NULL);" % (i, i))
                continue
            sql.append("INSERT INTO accounts VALUES(%d, 1, %s, NULL, %s, %d, %s, 'EUR', %s, 'GEHEIM-%d', NULL);"
                       % (i, q(a.account_number), q(a.bank_code), 1 if a.portfolio else 0, q(a.iban), q(name), i))
            for k in range(3):
                sql.append("INSERT INTO transactions(local_account_key, timestamp, amount, unformatted_purpose) VALUES(%d, %d, %f, 'Text %d');" % (i, ts(date(2026, 10, 10 + k)), 12.34 + k, k))
            if not mit_verlauf:
                continue
            # wie bei MoneyMoney: je Tag die Veraenderung (Summe der Buchungen), Zeitpunkt tagsueber; Saldo = rueckwaerts vom aktuellen
            if a.portfolio and depot == "delta":          # Depot als Wertveraenderung je Wertpapier: Summe aller = aktueller Wert
                y, m, prev = 2024, 1, 0.0
                while (y, m) <= (2026, 10):
                    v = 70000.27 if (y, m) == (2025, 6) else round(a.balance * (0.5 + 0.5 * ((y - 2024) * 12 + m) / 34.0), 2)
                    delta, prev = round(v - prev, 2), v
                    part = round(delta * 0.6, 2)
                    sql.append("INSERT INTO portfolio_chart VALUES(%d, 'EUR', %d, %r, 1);" % (i, ts(date(y, m, 15)), part))
                    sql.append("INSERT INTO portfolio_chart VALUES(%d, 'EUR', %d, %r, 2);" % (i, ts(date(y, m, 15)), round(delta - part, 2)))
                    y, m = (y + 1, 1) if m == 12 else (y, m + 1)
                sql.append("INSERT INTO portfolio_chart VALUES(%d, 'EUR', %d, %r, 1);" % (i, ts(date(2026, 11, 3)), round(a.balance - prev, 2)))
                continue
            if a.portfolio:          # Depot: Wert je Wertpapier, unabhaengig voneinander erfasst; Wertpapier 3 im Juni 2024 verkauft
                sql += ["INSERT INTO securities VALUES(%d, %d, 10, 0, 'GEHEIM');" % (100 + i, i), "INSERT INTO securities VALUES(%d, %d, 5, 0, NULL);" % (200 + i, i),
                        "INSERT INTO securities VALUES(%d, %d, 0, 1, NULL);" % (300 + i, i)]
                y, m = 2024, 1
                while (y, m) <= (2026, 10):
                    v = 70000.27 if (y, m) == (2025, 6) else round(a.balance * (0.5 + 0.5 * ((y - 2024) * 12 + m) / 34.0), 2)
                    part = round(v * 0.6, 2)
                    sql.append("INSERT INTO portfolio_chart VALUES(%d, 'EUR', %d, %r, %d);" % (i, ts(date(y, m, 12)), part, 100 + i))
                    sql.append("INSERT INTO portfolio_chart VALUES(%d, 'EUR', %d, %r, %d);" % (i, ts(date(y, m, 19)), round(v - part, 2), 200 + i))
                    if (y, m) <= (2024, 6):
                        sql.append("INSERT INTO portfolio_chart VALUES(%d, 'EUR', %d, 5000.0, %d);" % (i, ts(date(y, m, 8)), 300 + i))
                    if depot in ("total", "gesamt_frei"):     # zusaetzlicher Eintrag mit dem Depotwert insgesamt (bei manchen Depots in MoneyMoney)
                        sql.append("INSERT INTO portfolio_chart VALUES(%d, 'EUR', %d, %r, %d);" % (i, ts(date(y, m, 20)), round(v + (5000.0 if (y, m) <= (2024, 6) else 0.0), 2), 900 + i))
                    y, m = (y + 1, 1) if m == 12 else (y, m + 1)
                part = round(a.balance * 0.6, 2)
                if depot in ("total", "gesamt_frei"):     # gesamt_frei: the total entry is no security of its own (e.g. Trade Republic)
                    sql += (["INSERT INTO securities VALUES(%d, %d, 1, 0, NULL);" % (900 + i, i)] if depot == "total" else []) + [
                            "INSERT INTO portfolio_chart VALUES(%d, 'EUR', %d, %r, %d);" % (i, ts(date(2026, 11, 3)), a.balance, 900 + i)]
                sql.append("INSERT INTO portfolio_chart VALUES(%d, 'EUR', %d, %r, %d);" % (i, ts(date(2026, 11, 3)), part, 100 + i))
                sql.append("INSERT INTO portfolio_chart VALUES(%d, 'EUR', %d, %r, %d);" % (i, ts(date(2026, 11, 2)), round(a.balance - part, 2), 200 + i))
                continue
            per_day = {}
            for tx in led.transactions(a.uuid):
                per_day[tx.booking_date] = round(per_day.get(tx.booking_date, 0.0) + tx.amount, 2)
            if a.uuid == F.uid("ga.immo"):
                per_day = {date(2025, 3, 3): 123.0, date(2025, 4, 3): 246.0, date(2025, 5, 3): -50.0}   # passt nicht zu den Umsaetzen
            for d, v in sorted(per_day.items()):
                sql.append("INSERT INTO balance_chart VALUES(%d, 'EUR', %d, %r);" % (i, ts(d) + 37000, v + (1000.0 if versatz else 0.0)))
        db = os.path.join(self.dir, "MoneyMoney.sqlite")
        if os.path.exists(db):
            os.remove(db)
        pre = "PRAGMA key = '%s';\n" % passwort.replace("'", "''") + ("PRAGMA cipher_compatibility = %d;\n" % compat if compat else "")
        # wie bei MoneyMoney: Volltextsuche mit eigenem Tokenizer und eigene Sortierfolge, die es hier nicht gibt
        fix = (".dbconfig defensive off\nPRAGMA writable_schema = ON;\nUPDATE sqlite_master SET sql = replace(sql, 'tokenize=simple', 'tokenize=fts_tokenize') WHERE name = 'transactions_fts';\n"
               "UPDATE sqlite_master SET sql = replace(sql, 'COLLATE NOCASE', 'COLLATE localized') WHERE name = 'accounts';\n")
        sp.run(["sqlcipher", db], input=pre + "BEGIN;\n" + "\n".join(sql) + "\nCOMMIT;\n" + fix, capture_output=True, text=True, check=True)
        with open(db, "rb") as f:
            return f.read()

    def _mm_upload(self, data, csrf=True):
        req = urllib.request.Request("http://127.0.0.1:%d/api/history/mm-import" % self.port, data=data, method="POST")
        req.add_header("Content-Type", "application/octet-stream")
        if csrf:
            req.add_header("X-CSRF-Token", self.csrf)
        try:
            with self.opener.open(req) as r:
                code, res = r.status, json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode() or "{}")
        if res.get("running"):
            for _ in range(600):
                time.sleep(0.05)
                c, st = self.call("/api/history/mm-status")
                if not st["running"]:
                    return code, st["result"]
        return code, res

    def test_kontostaende_aus_moneymoney(self):
        """Verlauf aller Konten aus der hochgeladenen (verschluesselten) Datenbank: nur im Speicher, Passwort nie in Kontor,
        geprueft am aktuellen Saldo, Monatsende uebernommen, verschluesselt gespeichert; MoneyMoney muss beendet sein."""
        import hashlib, shutil as sh, mm_history as H, service as MA
        from core import MM_HISTORY_FILE
        if not sh.which("sqlcipher"):
            self.skipTest("sqlcipher fuer die Testdatenbank fehlt")
        self.login(); self.run_and_wait()
        data = self._mm_db()
        self.assertNotIn(b"GEHEIM", data); self.assertNotIn(F.uid("priv.depot").upper().encode(), data)     # wirklich verschluesselt
        old = (H.keys_from_dialog, MA.is_running)
        H.keys_from_dialog = lambda salt: [bytearray(hashlib.pbkdf2_hmac(h, "ge'heim".encode(), salt, r, 32)) for _n, h, r in H.FORMATS]
        aufbau = os.path.join(program.ROOT, "mm-history-schema.txt")       # beside the program (service.HERE)
        try:
            self.assertEqual(self._mm_upload(data, csrf=False)[0], 403)                 # ohne CSRF-Token abgewiesen
            MA.is_running = lambda: True
            code, r = self._mm_upload(data); self.assertFalse(r["ok"]); self.assertIn("beenden", r["text"])
            MA.is_running = lambda: False
            code, r = self._mm_upload(b"kein sqlite" * 200); self.assertFalse(r["ok"]); self.assertIn("Passwort falsch", r["text"])
            sqls = []
            spy = lambda f: (lambda self_, sql, params=(): (sqls.append(sql), f(self_, sql, params))[1])
            orig_rows, orig_one = H.MemDB.rows, H.MemDB.one
            H.MemDB.rows, H.MemDB.one = spy(orig_rows), spy(orig_one)
            try:
                code, r = self._mm_upload(data); self.assertTrue(r["ok"], r)
            finally:
                H.MemDB.rows, H.MemDB.one = orig_rows, orig_one
            # nur lesend: ausschliesslich SELECT (und Einstellungen der Verbindung), nie etwas, das die Datenbank aendert
            self.assertTrue(sqls); self.assertFalse([q for q in sqls if not re.match(r"\s*(SELECT|PRAGMA (query_only|temp_store|mmap_size|cache_size|table_info))\b", q)])
            self.assertFalse([q for q in sqls if re.search(r"\b(cred|credential|username|pin|userdata|purpose|unformatted)\b", q)])   # keine Zugangsdaten, keine Umsaetze
            # uebernommen: das Depot und jedes Konto mit Umsaetzen (dessen Punkte passen); Konten ohne Umsaetze haben keine Punkte
            n = 1 + sum(1 for a in self.app.ledger.accounts.values() if not a.group and not a.portfolio
                        and any(t.booking_date < date(2026, 11, 1) for t in self.app.ledger.transactions(a.uuid)))
            self.assertEqual(r["accounts"], n); self.assertEqual(r["depots"], 1); self.assertEqual((r["date_from"], r["date_to"]), ("2024-01", "2026-10"))
            self.assertFalse(H.AKTIV.is_set()); self.assertFalse(os.path.exists(aufbau))
            self.assertFalse([f for f in os.listdir(self.dir) if f.startswith("kontor-") or f.endswith(".sqlite") and f != "MoneyMoney.sqlite"])
            mm = self.store.load(MM_HISTORY_FILE)["accounts"]
            dep = mm[F.uid("priv.depot")]
            self.assertNotIn(F.uid("ga.immo"), mm)                                      # Punkte passen nicht zu den Umsaetzen: nicht uebernommen
            look = __import__("service").balance_lookup(self.app.ledger)
            for u in mm:                                                                # Monatsende = aktueller Saldo minus spaetere Veraenderungen
                if not self.app.ledger.accounts[u].portfolio:
                    self.assertEqual(mm[u]["2026-09"], look(u, date(2026, 9, 30), False))
            self.assertEqual(dep["2025-06"], 70000.27)                                 # Summe der gehaltenen Wertpapiere am Monatsende
            self.assertGreater(dep["2024-05"] - dep["2024-06"], 3000)          # verkauftes Wertpapier zaehlt nicht mehr im Monat seines letzten Werts
            self.assertEqual(self.store.load(MM_HISTORY_FILE)["opening"][F.uid("priv.depot")], 0.0)   # vor der ersten Aufzeichnung: leer
            self.assertNotIn("2026-11", dep)                                            # laufender Monat kommt aus dem aktuellen Saldo
            with open(self.store.path(MM_HISTORY_FILE), "rb") as f:
                self.assertNotIn(b"70000", f.read())                                    # verschluesselt abgelegt
            self.assertEqual(self.store.load("state.json")["mm_history_src"]["accounts"], n)
            code, st = self.call("/api/status"); self.assertEqual(st["moneymoney"]["history"]["depots"], 1)
            self.app.rebuild_report(wait=True)
            code, h = self.call("/api/history?account=" + F.uid("priv.depot"))
            self.assertEqual(h["amounts"]["2025-06"], 70000.27); self.assertEqual(h["moneymoney"]["2025-06"], 70000.27)
            code, ab = self.call("/api/sync")
            d = next(x for x in ab["depots"] if x["uuid"] == F.uid("priv.depot")); self.assertEqual(d["first_balance"], "2024-01"); self.assertTrue(d["from_moneymoney"])
            # Bilanz nutzt die Werte
            code, ds = self.call("/api/dataset")
            row = next(z for b in ds["areas"].values() for z in b["balance"]["rows"] if z.get("id") == F.uid("priv.depot"))
            self.assertEqual(row["amounts"]["2025-06"], 70000.27)
            self.assertIsNone(row.get("projected_before"))                           # vor der Aufzeichnung leer, nicht "unbekannt"
            self.assertNotIn("kein Stand bekannt", h.get("hint") or "")
            # Verlauf der Konten mit Umsaetzen passt nirgends (versetzt): nur das Depot wird uebernommen, die Konten behalten Kontors Salden
            code, r = self._mm_upload(self._mm_db(versatz=True)); self.assertTrue(r["ok"], r); self.assertEqual((r["accounts"], r["depots"]), (1, 1))
            # aelteres Format (SQLCipher 3) und Cocoa-Zeit ebenso
            code, r = self._mm_upload(self._mm_db(compat=3, zeit="cocoa")); self.assertTrue(r["ok"], r); self.assertEqual(r["accounts"], n)
            # Depot mit zusaetzlichem Gesamt-Eintrag (Summe doppelt): der Gesamt-Eintrag gilt
            for variant in ("total", "gesamt_frei"):     # with the total entry as a security of its own or not: never counted twice
                code, r = self._mm_upload(self._mm_db(depot=variant)); self.assertTrue(r["ok"], r); self.assertEqual(r["depots"], 1)
                gd = self.store.load(MM_HISTORY_FILE)["accounts"][F.uid("priv.depot")]
                self.assertEqual(gd["2025-06"], 70000.27, variant); self.assertGreater(gd["2024-06"] - gd["2024-07"], 3000)
            # Depot als Wertveraenderung je Wertpapier ebenso
            code, r = self._mm_upload(self._mm_db(depot="delta")); self.assertTrue(r["ok"], r); self.assertEqual(r["depots"], 1)
            self.assertEqual(self.store.load(MM_HISTORY_FILE)["accounts"][F.uid("priv.depot")]["2025-06"], 70000.27)
            # ohne Verlaufstabelle: nichts uebernommen, nur der Aufbau (Namen, keine Inhalte) als Hinweis
            code, r = self._mm_upload(self._mm_db(mit_verlauf=False)); self.assertFalse(r["ok"]); self.assertIn("nicht sicher erkannt", r["text"])
            txt = open(aufbau, encoding="utf-8").read()
            self.assertIn("transactions", txt); self.assertNotIn("GEHEIM", txt); self.assertNotIn("Text 1", txt)
            self.assertEqual(self.store.load(MM_HISTORY_FILE)["accounts"][F.uid("priv.depot")]["2025-06"], 70000.27)    # bisherige Werte bleiben
            H.keys_from_dialog = lambda salt: [bytearray(hashlib.pbkdf2_hmac(h, b"falsch", salt, r, 32)) for _n, h, r in H.FORMATS]
            code, r = self._mm_upload(data); self.assertFalse(r["ok"]); self.assertIn("Passwort falsch", r["text"])
        finally:
            H.keys_from_dialog, MA.is_running = old
            if os.path.exists(aufbau):
                os.remove(aufbau)

    def test_sprache_englisch(self):
        """Sprache in den Einstellungen: Meldungen des Dienstes und Namen der Auswertung auf Englisch; Deutsch bleibt Standard."""
        import service as MA
        self.login(); self.run_and_wait()
        code, ds = self.call("/api/dataset")
        self.assertEqual(next(z for b in ds["areas"].values() for z in b["balance"]["rows"] if z.get("id") == "pos:liabilities")["name"], "Verbindlichkeiten")
        self.assertEqual(self.call("/api/language", {"language": "xx"})[0], 400)
        code, r = self.call("/api/language", {"language": "en"}); self.assertEqual(r["language"], "en")
        self.assertEqual(self.store.load("config.json")["ui"]["language"], "en")
        self.app.rebuild_report(wait=True)
        code, ds = self.call("/api/dataset")
        self.assertEqual(next(z for b in ds["areas"].values() for z in b["balance"]["rows"] if z.get("id") == "pos:liabilities")["name"], "Liabilities")
        old = MA.is_running; MA.is_running = lambda: True
        try:
            code, r = self._mm_upload(b"x" * 2048); self.assertIn("Please quit MoneyMoney first", r["text"])
        finally:
            MA.is_running = old
        code, r = self.call("/api/language", {"language": "de"})
        code, r = self.call("/api/properties", {"action": "speichern", "id": "gibtsnicht"}); self.assertIn("nicht gefunden", json.dumps(r, ensure_ascii=False))

    def test_historie_puffer_werden_ueberschrieben(self):
        """Schluessel und Klartext liegen nur in einem Puffer, der nach dem Lesen mit Nullen ueberschrieben ist;
        SQLite liest direkt aus diesem Puffer (keine Kopie); Zugangsdaten-Tabellen werden nicht angesehen."""
        import hashlib, shutil as sh, subprocess as sp, mm_history as H
        if not sh.which("sqlcipher"):
            self.skipTest("sqlcipher fehlt")
        db = os.path.join(self.dir, "w.sqlite")
        sp.run(["sqlcipher", db], input="PRAGMA key = 'x';\nCREATE TABLE t(a);\nINSERT INTO t VALUES('GEHEIMER-INHALT');\n", capture_output=True, text=True, check=True)
        buf = bytearray(open(db, "rb").read())
        seen = {}

        def keys(salt):
            seen["keys"] = [bytearray(hashlib.pbkdf2_hmac(h, b"x", salt, r, 32)) for _n, h, r in H.FORMATS]
            return seen["keys"]
        orig = H.MemDB.__init__

        def spy(self_, b):
            seen["klartext"] = b"GEHEIMER-INHALT" in bytes(b)
            seen["equal"] = b is buf
            orig(self_, b)
        H.MemDB.__init__ = spy
        try:
            found, tables, fmt = H.run(buf, {"x": {"saldo": 1.0, "depot": False, "name": "x"}}, date(2026, 11, 4), keys_fn=keys)
        finally:
            H.MemDB.__init__ = orig
        self.assertIsNone(found); self.assertEqual(tables[0]["name"], "t"); self.assertEqual(fmt, "SQLCipher 4")
        self.assertTrue(seen["klartext"]); self.assertTrue(seen["equal"])          # im selben Puffer entschluesselt
        self.assertTrue(all(not any(k) for k in seen["keys"]))                     # Schluessel genullt
        self.assertFalse(any(buf))                                                 # Klartext genullt
        real = H.sys                                                                  # macOS-Zweig (Systembibliothek fehlt hier -> Ersatz)
        H.sys = type("Mac", (), {"platform": "darwin"})()
        try:
            self.assertTrue(H._sqlite_lib().sqlite3_deserialize)
        finally:
            H.sys = real

    def test_lesefehler_wird_gemeldet(self):
        """MoneyMoney laeuft, Kontor kann aber nicht lesen (z. B. Berechtigung) -> Hinweis; erfolgreiches Lesen nimmt ihn zurueck."""
        import service as MA
        self.login()
        old = MA.is_running; MA.is_running = lambda: True
        orig = MockBridge.export_accounts
        try:
            def boom(self_):
                raise mm_bridge.MoneyMoneyNotPermitted("Keine Berechtigung")
            MockBridge.export_accounts = boom
            self.app.capture()
            code, st = self.call("/api/status"); self.assertIn("Berechtigung", st["moneymoney"]["problem_text"]["text"])
            MockBridge.export_accounts = orig
            self.app.capture()
            code, st = self.call("/api/status"); self.assertIsNone(st["moneymoney"]["problem_text"])
        finally:
            MockBridge.export_accounts = orig; MA.is_running = old

    def test_bankabruf_zurueck(self):
        """Konten mit Saldo, die beim Bankabruf mehr als einen Tag zurückliegen, werden gemeldet; uralte (aufgelöste) nicht."""
        self.login()
        self.run_and_wait()
        led = copy.deepcopy(self.app.ledger)
        neu = max(a.refresh for a in led.accounts.values() if a.refresh)
        led.accounts[F.uid("priv.giro")].refresh = neu - timedelta(days=3)
        alt = next(a for a in led.accounts.values() if a.refresh and a.uuid != F.uid("priv.giro") and not a.group)
        alt.refresh = neu - timedelta(days=800)
        self.app.ledger = led
        ba = self.app.bankabruf()
        self.assertEqual(ba["back_count"], 1); self.assertEqual(ba["back"][0]["name"], "Hausbank Giro")
        self.assertEqual(ba["newest"], neu.strftime("%Y-%m-%d %H:%M"))

    def test_auth_and_api_flow(self):
        self.assertEqual(self.call("/api/status")[0], 401)
        self.login()
        self.assertEqual(self.call("/api/setup", {"password": "noch-ein-passwort-123"})[0], 403)
        self.assertEqual(self.call("/api/run", {"dry_run": True}, csrf=False)[0], 403)
        self.assertEqual(self.call("/api/run", {"dry_run": True}, origin="http://evil.example")[0], 403)
        # DNS rebinding: a foreign name pointing to 127.0.0.1 gets nothing; *.localhost and localhost are fine
        import http.client
        for host, want in (("evil.example:%d" % self.port, 421), ("kontor.localhost:%d" % self.port, 200), ("localhost:%d" % self.port, 200)):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5); c.request("GET", "/", headers={"Host": host})
            self.assertEqual(c.getresponse().status, want, host); c.close()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("POST", "/api/login", body=b"{}", headers={"Host": "evil.example", "Origin": "http://evil.example", "Content-Type": "application/json"})
        self.assertEqual(c.getresponse().status, 403); c.close()
        code, st = self.call("/api/status")
        self.assertEqual(code, 200); self.assertTrue(st["storage"]["encrypted"]); self.assertIn("version", st)
        code, ds = self.call("/api/dataset")
        self.assertTrue(ds["empty"])
        self.run_and_wait()
        code, runs = self.call("/api/runs")
        self.assertEqual(runs["last_run"]["written"], 24)
        code, st = self.call("/api/status")
        mm = st["moneymoney"]
        self.assertNotIn("naechster_lauf", st["service"]); self.assertNotIn("aktualisieren_erlaubt", mm)
        self.assertTrue(mm["as_of"]); self.assertEqual(mm["bank_fetch"]["back_count"], 0)
        self.assertRegex(mm["bank_fetch"]["newest"], r"^2026-11-0[34] \d\d:00$")       # Fixture: Abruf 04.11. (Ortszeit)
        code, ds = self.call("/api/dataset")
        self.assertEqual(ds["main_area"], F.uid("priv")); self.assertEqual(len(ds["areas"]), 3)
        b = ds["areas"][ds["main_area"]]
        self.assertIn("figures", b); self.assertIn("plan", b); self.assertTrue(b["plan_months"])
        self.assertEqual(b["plan"]["inflation_percent_pa"], 2.0)
        code, k = self.call("/api/accounts")
        self.assertTrue(any(x["name"] == "Verkäuferdarlehen" and x["manual"] for x in k["accounts"]))
        self.assertTrue(any(x["name"] == "Hausbank Giro" and not x["manual"] for x in k["accounts"]))
        code, kats = self.call("/api/categories")
        self.assertTrue(any(c["path"] == "Vermietung / Parkweg / Mieteinnahmen" for c in kats["categories"]))
        # Plan je Bereich: Methode, Ueberschreibung, Parameter, Darlehen, Wertentwicklung
        P = ds["main_area"]
        code, r = self.call("/api/plan", {"area": P, "row": "income/Arbeitseinkommen", "method": "fix", "amount": "7000", "increase": "2"})
        self.assertEqual(code, 200)
        self.call("/api/plan", {"area": P, "row": "income/Arbeitseinkommen", "month": "2027-01", "value": "9000"})
        self.call("/api/plan", {"area": P, "parameter": {"horizon_months": 36, "inflation_percent_pa": 3},
                                "loans": {"Darlehen Lindenstraße": {"interest_percent_pa": "3.6", "model": "remaining_debt_monthly", "payment": ""}},
                                "appreciation": {"Immobilie Lindenstraße": {"percent_pa": "1.5", "base": ""}}})
        code, ds = self.call("/api/dataset")
        b = ds["areas"][P]
        self.assertEqual(len(b["plan_months"]), 37); self.assertEqual(b["plan_months"][-1][5:], "12")    # 36 Monate, bis Jahresende aufgefuellt
        self.assertEqual(b["plan"]["inflation_percent_pa"], 3)
        gz = [z for z in b["cashflow"]["sections"][0]["rows"] if z["row"] == "Arbeitseinkommen"][0]
        self.assertEqual(gz["plan"]["amounts"]["2027-01"], 9000.0)
        self.assertAlmostEqual(gz["plan"]["proposal"]["2027-01"], round(7000 * 1.02 ** (2 / 12), 2), 2)
        self.assertEqual(gz["plan"]["overwritten"], ["2027-01"])
        fz = {z["row"]: z for z in [s for s in b["cashflow"]["sections"] if s["name"] == "financing"][0]["rows"]}
        self.assertEqual(fz["Darlehen Lindenstraße / Zinsen"]["plan"]["method"], "loans")
        # Ausgaben folgen der Inflation (3 %)
        mz = [z for z in [s for s in b["cashflow"]["sections"] if s["name"] == "expenses"][0]["rows"] if z["row"] == "Wohnen"][0]
        self.assertEqual(mz["plan"]["increase_percent_pa"], 3.0)
        # Budget-Methode
        self.call("/api/plan", {"area": P, "row": "expenses/" + mz["row"], "method": "budget"})
        code, ds = self.call("/api/dataset")
        mz2 = [z for z in [s for s in ds["areas"][P]["cashflow"]["sections"] if s["name"] == "expenses"][0]["rows"] if z["row"] == "Wohnen"][0]
        self.assertEqual(mz2["plan"]["method"], "budget"); self.assertAlmostEqual(mz2["plan"]["proposal"][b["plan_months"][0]], round(-1500.0 * 1.03 ** (1 / 12), 2), 2)
        # anderer Bereich hat eigenen (leeren) Plan
        self.assertEqual(self.app.plan_for(F.uid("ga")), {})
        self.assertEqual(len(ds["areas"][F.uid("ga")]["plan_months"]), 25)       # 24 Monate, bis Jahresende aufgefuellt
        self.call("/api/plan", {"area": P, "row": "income/Arbeitseinkommen", "clear_all_overrides": True})
        code, ds = self.call("/api/dataset")
        gz = [z for z in ds["areas"][P]["cashflow"]["sections"][0]["rows"] if z["row"] == "Arbeitseinkommen"][0]
        self.assertEqual(gz["plan"]["amounts"]["2027-01"], gz["plan"]["proposal"]["2027-01"])
        # Konfiguration: Fehler wird abgewiesen, gueltige gespeichert, bind geprueft
        code, cfg = self.call("/api/config")
        bad = copy.deepcopy(cfg); bad["loans"][0]["loan_account"] = F.uid("priv.giro") + " | Hausbank Giro"
        code, r = self.call("/api/config", {"config": bad, "rules_seen": [cfg.get(k) or [] for k in ("loans", "companies", "account_mirrors")]}, method="PUT")
        self.assertEqual(code, 409); self.assertTrue(any(f["severity"] == "error" for f in r["findings"]))
        good = copy.deepcopy(cfg); good["dry_run"] = True; good["ui"]["bind"] = "0.0.0.0"
        self.assertEqual(self.call("/api/config", {"config": good}, method="PUT")[0], 400)
        good["ui"]["bind"] = "100.100.1.2"
        code, r = self.call("/api/config", {"config": good}, method="PUT")
        self.assertEqual(code, 200); self.assertTrue(r["config"]["dry_run"])
        self.assertTrue(self.store.load("config.json")["dry_run"])
        self.assertTrue(any(e["name"] == "Alpha GbR" for e in ds["tax"]["entities"]))
        # Passwort aendern, abmelden, erneut anmelden; Fehlversuche sperren
        self.assertEqual(self.call("/api/password", {"old": "falsch", "new": "neues-passwort-123"})[0], 401)
        self.assertEqual(self.call("/api/password", {"old": "sehr-geheimes-passwort", "new": "neues-passwort-123"})[0], 200)
        self.assertEqual(self.call("/api/lock", {})[0], 200)
        self.assertEqual(self.call("/api/status")[0], 401)
        for _ in range(5):
            self.assertEqual(self.call("/api/login", {"password": "falsch"})[0], 401)
        self.assertEqual(self.call("/api/login", {"password": "neues-passwort-123"})[0], 429)
        self.app.sessions.clear_fails("127.0.0.1")
        # many wrong ones at once: checked one after the other -- five, then the address waits
        codes = []
        ts = [threading.Thread(target=lambda: codes.append(self.call("/api/login", {"password": "falsch"})[0])) for _ in range(14)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual((codes.count(401), codes.count(429)), (5, 9), codes)
        self.app.sessions.clear_fails("127.0.0.1")
        # nothing is read from someone not signed in (a large body, a length that is none); the ways in take a password, not megabytes
        self.assertEqual(self.call("/api/receipts/upload", {"content": "x" * 300000})[0], 401)
        import http.client
        for path, length, want in (("/api/login", "-1", 400), ("/api/login", str(3 * 1024 * 1024), 400), ("/api/receipts/upload", "-1", 401)):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            c.putrequest("POST", path); c.putheader("Content-Type", "application/json"); c.putheader("Content-Length", length); c.endheaders()
            self.assertEqual(c.getresponse().status, want, (path, length)); c.close()
        code, r = self.call("/api/login", {"password": "neues-passwort-123"})
        self.assertEqual(code, 200)
        self.csrf = r["csrf"]
        # the password asked again behind a session counts the same way
        for _ in range(5):
            self.assertEqual(self.call("/api/password", {"old": "falsch", "new": "noch-ein-passwort-1"})[0], 401)
        self.assertEqual(self.call("/api/password", {"old": "neues-passwort-123", "new": "noch-ein-passwort-1"})[0], 429)
        self.assertEqual(self.call("/api/reset", {"password": "neues-passwort-123"})[0], 429)
        self.app.sessions.clear_fails("127.0.0.1")
        # the report worker survives an error nobody expected: said in the report, the next one is built
        orig_now, boom = self.app._rebuild_now, []
        self.app._rebuild_now = lambda: boom.append(1) or (_ for _ in ()).throw(OSError(28, "No space left on device"))
        try:
            ok, err = self.app.rebuild_report(wait=True, grund="test")
        finally:
            self.app._rebuild_now = orig_now
        self.assertEqual((ok, boom), (False, [1])); self.assertIn("No space", err)
        self.assertFalse(self.app.rebuild_running)
        self.assertEqual(self.app.rebuild_report(wait=True, grund="test"), (True, None))
        self.assertEqual(self.call("/api/touchid", {})[0], 403)
        with self.opener.open("http://127.0.0.1:%d/" % self.port) as r:
            self.assertIn("Kontor", r.read().decode()); self.assertIn("default-src 'self'", r.headers["Content-Security-Policy"])

    def test_transactions_as_in_moneymoney(self):
        """Umsätze & Belege as MoneyMoney shows them: everything of a transaction in its details, a search for every word (German
        amounts, comparisons, IBAN, references, the whole purpose), the order of a column, more than the first page."""
        self.login(); self.run_and_wait()
        long_purpose = "Rechnung 2026-4711 Wartung Heizung Parkweg " + "x" * 160 + " Endewort"
        creditor = "DE98" + "ZZZ09999999999"        # made up; a creditor ID looks like an IBAN to test_privacy, so put together here
        MockBridge.state["txs"].append(dict(F.tx("priv.giro", date(2026, 10, 28), -1234.5, "Heizungsbau Kühn", long_purpose,
                                                 counter_iban="DE02300209000106531065", booking_text="Lastschrift", comment="Termin im März"),
                                            bankCode="DUSSDEDDXXX", endToEndReference="NOTPROVIDED", mandateReference="MAND-0815",
                                            creditorId=creditor))
        self.app.do_run(True, False, full=True); self.wait_report()
        tid = next(t.id for t in self.app.ledger.txs if t.name == "Heizungsbau Kühn")
        found = lambda q: [x["id"] for x in self.call("/api/transactions?limit=5000&q=" + urllib.parse.quote(q))[1]["transactions"]]
        for q in ("heizungsbau", "1.234,50", "1234,5", "-1234,50", "1234.50 kühn", ">1000 heizung", "endewort", "lastschrift", "märz",
                  "DE02 3002", "DE02 3002 0900 0106 5310 65", "mand-0815", "de98zzz", "dussdeddxxx", '"wartung heizung"', "4711"):
            self.assertIn(tid, found(q), q)
        for q in ("+1234,50", "<1000 heizung", "heizungsbau supermarkt", '"heizung wartung"', "notprovided"):
            self.assertNotIn(tid, found(q), q)
        self.assertNotIn(tid, found("30"))            # a short number: the amount or the text, never the digits of an IBAN
        code, d = self.call("/api/transaction?id=%d" % tid)
        self.assertEqual(code, 200)
        self.assertEqual((d["purpose"], d["counter_iban"], d["counter_bic"], d["mandate"], d["creditor_id"], d["e2e"], d["comment"], d["booking_text"]),
                         (long_purpose, "DE02300209000106531065", "DUSSDEDDXXX", "MAND-0815", creditor, "", "Termin im März", "Lastschrift"))
        self.assertEqual((d["value_date"], d["booked"], d["amount"]), ("2026-10-28", True, -1234.5))
        self.assertEqual(len(self.call("/api/transactions?q=heizungsbau")[1]["transactions"][0]["purpose"]), 140)      # the list: its start
        for bad in ("abc", "999999999", "-1", ""):
            self.assertEqual(self.call("/api/transaction?id=" + bad)[0], 404, bad)
        # a column's order, either way; the list newest first otherwise
        rows = lambda q: self.call("/api/transactions?limit=5000&" + q)[1]["transactions"]
        amounts = [x["amount"] for x in rows("sort=amount&dir=asc")]
        self.assertEqual(amounts, sorted(amounts)); self.assertEqual([x["amount"] for x in rows("sort=amount&dir=desc")], sorted(amounts, reverse=True))
        names = [x["name"].lower() for x in rows("sort=name&dir=asc")]
        self.assertEqual(names, sorted(names))
        newest = [(x["date"], x["id"]) for x in rows("")]
        self.assertEqual(newest, sorted(newest, reverse=True)); self.assertEqual([(x["date"], x["id"]) for x in rows("sort=date&dir=asc")], newest[::-1])
        self.assertEqual([(x["date"], x["id"]) for x in rows("sort=kaputt")], newest)
        # more than one page, a sum of all matches
        code, u = self.call("/api/transactions?limit=3")
        self.assertEqual((code, len(u["transactions"])), (200, 3)); self.assertGreater(u["hits"], 3)
        self.assertEqual(self.call("/api/transactions?limit=x")[0], 200)
        everything = rows("")
        self.assertEqual(len(everything), u["hits"])
        self.assertAlmostEqual(u["sum"], round(sum(x["amount"] for x in everything if not x.get("currency")), 2), places=2)

    def test_umsaetze_belege_exports(self):
        self.login(); self.run_and_wait()
        code, u = self.call("/api/transactions?year=2026&uncategorized=1&limit=5")
        self.assertEqual(code, 200); self.assertTrue(u["hits"] >= 10); self.assertEqual(len(u["transactions"]), 5)
        self.assertTrue(all(not x["category"] for x in u["transactions"]))
        code, u = self.call("/api/transactions?q=supermarkt&entity=" + F.uid("priv"))
        self.assertTrue(u["transactions"]); self.assertTrue(all("Supermarkt" in x["name"] for x in u["transactions"]))
        tx = u["transactions"][0]
        pdf = b"%PDF-1.4 test"
        # Erster Beleg: Ordner wird erst nach Rueckfrage angelegt
        code, r = self.call("/api/receipts/upload", {"tx_id": tx["id"], "file_name": "rechnung.pdf", "content": base64.b64encode(pdf).decode(), "note": "Test"})
        self.assertEqual(code, 409); self.assertTrue(r["confirm_folder"]); self.assertFalse(os.path.isdir(self.belege))
        code, r = self.call("/api/receipts/upload", {"tx_id": tx["id"], "file_name": "rechnung.pdf", "content": base64.b64encode(pdf).decode(), "note": "Test", "create_folder": True})
        self.assertTrue(self.store.load("config.json")["receipts"]["folder_confirmed"])
        self.assertEqual(code, 200, r)
        e = r["entry"]
        self.assertTrue(e["path"].startswith(tx["date"][:4] + "/Privat/"), e["path"]); self.assertTrue(e["path"].endswith(".pdf"))
        self.assertTrue(os.path.isfile(os.path.join(self.belege, e["path"])))
        self.assertEqual(self.call("/api/receipts/upload", {"tx_id": tx["id"], "file_name": "x.exe", "content": base64.b64encode(b"x").decode()})[0], 400)
        code, u2 = self.call("/api/transactions?q=supermarkt&with_receipt=1")
        self.assertEqual(u2["transactions"][0]["receipts"], 1)
        code, u3 = self.call("/api/transactions?q=supermarkt&without_receipt=1")
        self.assertFalse(any(x["id"] == tx["id"] for x in u3["transactions"]))
        code, data, hdr = self.call("/api/receipts/file?id=" + e["id"], raw=True)
        self.assertEqual(code, 200); self.assertEqual(data, pdf); self.assertIn("application/pdf", hdr["Content-Type"])
        os.makedirs(os.path.join(self.belege, "2026"), exist_ok=True)
        with open(os.path.join(self.belege, "2026", "alt.pdf"), "wb") as f:
            f.write(b"%PDF-1.4 alt")
        code, bl = self.call("/api/receipts?files=1")
        self.assertTrue(any(d["path"] == "2026/alt.pdf" and not d["linked"] for d in bl["files"]))
        code, r = self.call("/api/receipts/link", {"tx_id": tx["id"], "path": "2026/alt.pdf"})
        self.assertEqual(code, 200)
        self.assertEqual(self.call("/api/receipts/link", {"tx_id": tx["id"], "path": "../../etc/passwd"})[0], 400)
        code, r = self.call("/api/receipts/export", {"year": "2026", "entity": F.uid("priv")})
        self.assertEqual(code, 200); self.assertTrue(os.path.isfile(r["file"]))
        with zipfile.ZipFile(r["file"]) as z:
            names = z.namelist()
            self.assertIn("Belege.csv", names); self.assertEqual(len(names), 3)
        code, r = self.call("/api/receipts/update", {"id": e["id"], "note": "new"})
        self.assertEqual(r["entry"]["note"], "new")
        code, r = self.call("/api/receipts/remove", {"id": e["id"], "delete_file": False})
        self.assertTrue(r["ok"]); self.assertTrue(os.path.isfile(os.path.join(self.belege, e["path"])))
        # Kategorisieren: nur nach MoneyMoney (eine vorhandene Kategorie nach Rueckfrage)
        import mm_categories
        MockBridge.extra_cats = [("Haushalt", 0, True, {}), ("Lebensmittel", 1, False, {})]
        self.app.categories_raw = mm_categories.with_paths(MockBridge().export_categories())
        kat_of = lambda: [x for x in self.call("/api/transactions?q=supermarkt")[1]["transactions"] if x["id"] == tx["id"]][0]
        self.assertEqual(self.call("/api/categories/assign", {"ids": [tx["id"]], "category": "Gibt es nicht"})[0], 400)    # nur MoneyMoneys
        self.assertEqual(self.call("/api/categories/assign", {"ids": [tx["id"]], "category": "Haushalt"})[0], 400)          # Ordner
        # in MoneyMoney steht schon "Lebensmittel" (fremd): erst nachfragen, nichts schreiben
        code, r = self.call("/api/categories/assign", {"ids": [tx["id"]], "category": "Haushalt / Lebensmittel", "wait": True})
        self.assertEqual(r["mm"]["foreign"], [{"id": tx["id"], "mm": "Lebensmittel"}]); self.assertEqual(r["mm"]["written"], 0)
        self.assertFalse(any(w[0] == "set" and w[2] is not None for b in MockBridge.instances for w in b.written))
        self.assertEqual(kat_of()["category"], "Lebensmittel")                      # bis zur Entscheidung gilt MoneyMoney
        code, r = self.call("/api/categories/assign", {"ids": [tx["id"]], "category": "Haushalt / Lebensmittel", "mode": "overwrite", "wait": True})
        self.assertEqual(r["mm"]["written"], 1)
        self.assertTrue(any(w[0] == "set" and w[1] == tx["id"] and w[2] == F.uid("cat:Lebensmittel") for b in MockBridge.instances for w in b.written))
        self.assertEqual(next(t for t in MockBridge.state["txs"] if t["id"] == tx["id"])["categoryPath"], "Haushalt\\Lebensmittel")
        self.assertEqual((kat_of()["category"], kat_of()["source"]), ("Haushalt / Lebensmittel", "moneymoney"))
        # Excel-Exporte
        for was in ("balance", "cashflow", "planning", "tax", "transactions", "holdings", "receipts", "accounts"):
            for modus in ("months", "years"):
                code, data, hdr = self.call("/api/export/%s.xlsx?mode=%s" % (was, modus), raw=True)
                self.assertEqual(code, 200, (was, data[:200])); self.assertIn("spreadsheetml", hdr["Content-Type"])
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    self.assertIn("xl/workbook.xml", z.namelist()); self.assertIn("xl/worksheets/sheet1.xml", z.namelist())
        # cash flow and planning: the names of the page (every row a text of the catalogue, none a bare key; no "Umschichtung")
        import service as MS
        # the bookings behind a cash flow figure: kept apart from the dataset, resolved on request
        self.assertNotIn('"cf_ids"', json.dumps(self.call("/api/dataset")[1])[:10**7])
        allids = self.app.store.load_shared("cf-ids.json", {})
        area, rows = next((a, r) for a, r in allids.items() if r)
        key, per = next(iter(rows.items())); m = next(iter(per))
        code, lst = self.call("/api/transactions?" + urllib.parse.urlencode({"cf_rows": json.dumps([key]), "cf_area": area, "cf_months": m}))
        self.assertEqual(code, 200); self.assertTrue(0 < lst["hits"] <= len(set(per[m]))); self.assertTrue(all(u["id"] in per[m] for u in lst["transactions"]))
        code, lst = self.call("/api/transactions?" + urllib.parse.urlencode({"cf_rows": "5", "cf_area": area, "cf_months": m}))
        self.assertEqual((code, lst["hits"]), (200, 0))                                       # not a list: nothing (no error)
        # transactions: as filtered on the page -- every match (not only the first shown), nothing else
        for flt in ({"direction": "out"}, {"direction": "in", "limit": "1"}, {"q": "zzz-nichts"}):
            code, lst = self.call("/api/transactions?" + urllib.parse.urlencode(flt))
            rows = MS.export_sheets(self.app, "transactions", None, "months", None, flt)[0].rows
            self.assertEqual(len(rows), lst["hits"], flt)
            if flt.get("direction") == "out": self.assertTrue(rows and all(r[4] < 0 for r in rows))
        self.assertEqual(len(MS.export_sheets(self.app, "transactions", None, "months", None, {})[0].rows), lst["total"])
        for was in ("cashflow", "planning"):
            names = [str(r[0]).strip() for r in MS.export_sheets(self.app, was, None, "months")[0].rows if r and r[0]]      # the table (first sheet)
            for want in ("Überschuss", "Einnahmen", "Investitionen", "Finanzierung", "Veränderung Bankguthaben", "Abgleich mit der Bilanz", "Umschichtungen", "Veränderung Nettovermögen"):
                self.assertIn(want, names, was)
            self.assertFalse([n for n in names if "_" in n or ("Umschichtung" in n and n != "Umschichtungen")], was)
        # the rows add up: change in cash + moves between accounts + changes in value = change in net worth (each column)
        sh = MS.export_sheets(self.app, "cashflow", None, "months")[0]
        rowof = {str(r[0]).strip(): r for r in sh.rows if r and r[0]}
        for i in range(1, len(sh.header)):
            got = sum((rowof[k][i] or 0) for k in ("Veränderung Bankguthaben", "Umschichtungen", "Wertänderungen") if k in rowof)
            self.assertAlmostEqual(got, rowof["Veränderung Nettovermögen"][i] or 0, delta=0.02, msg=sh.header[i])
        # balance sheet: everything in it (positions, accounts, securities), grouped; collapsed as on the page
        code, data, hdr = self.call("/api/export/balance.xlsx?mode=months&open=securities&dep=" + F.uid("priv.depot"), raw=True)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            x = z.read("xl/worksheets/sheet1.xml").decode()
        self.assertIn('outlinePr summaryBelow="0"', x); self.assertIn("Welt-ETF", x); self.assertIn('outlineLevel="2"', x)
        row = re.search(r'<row r="\d+"([^>]*)><c r="A\d+" s="\d" t="inlineStr"><is><t xml:space="preserve">\s*Welt-ETF', x)
        self.assertTrue(row and "hidden" not in row.group(1), row and row.group(1))           # the open portfolio: its securities visible
        row = re.search(r'<row r="\d+"([^>]*)><c r="A\d+" s="\d" t="inlineStr"><is><t xml:space="preserve">\s*Hausbank Giro', x)
        self.assertTrue(row and 'hidden="1"' in row.group(1))                                      # a closed position: its accounts collapsed
        try:
            import openpyxl
        except ImportError:
            openpyxl = None
        if openpyxl:
            code, data, hdr = self.call("/api/export/planning.xlsx?mode=years", raw=True)
            wb = openpyxl.load_workbook(io.BytesIO(data))
            self.assertEqual(len(wb.sheetnames), 3)
            ws = wb[wb.sheetnames[0]]
            self.assertEqual(ws["A1"].value, "Position"); self.assertTrue(any(str(c.value).startswith("20") for c in ws[1][1:]))
        # Paket-Export/-Import ueber die API
        code, data, hdr = self.call("/api/package/export?without_uuid=1&name=Test", raw=True)
        pkg = json.loads(data.decode()); self.assertEqual(pkg["name"], "Test"); self.assertNotIn(F.uid("ga.vd"), data.decode())
        pkg["config"]["loans"][0]["loan_account"] = "Darlehen Fremd"
        code, r = self.call("/api/package/import", {"package": pkg, "mode": "merge"})
        self.assertFalse(r["ok"]); self.assertEqual(r["unresolved"][0]["label"], "Darlehen Fremd")
        code, r = self.call("/api/package/import", {"package": pkg, "mode": "merge", "assignment": {"Darlehen Fremd": F.uid("ga.vd") + " | Verkäuferdarlehen"}})
        self.assertTrue(r["ok"], r); self.assertEqual(len(r["config"]["loans"]), 1)
        # a package never brings a planning (no export writes one): a "plan" in the file is not read, whatever the request says --
        # one in another form was saved unchecked, and the planning answered with an error until a reset
        mine = self.app.plan_all()
        code, r = self.call("/api/package/import", {"package": dict(pkg, plan=[1, 2, 3]), "mode": "merge", "anyway": True, "with_plan": True})
        self.assertEqual((code, r["ok"], self.app.plan_all()), (200, True, mine))
        self.assertEqual(self.call("/api/dataset")[0], 200)
        # Diagnose maskiert, Update-Status; MoneyMoney-Aktualisierung gibt es nicht mehr
        code, data, hdr = self.call("/api/diagnostics", raw=True)
        self.assertEqual(code, 200); self.assertNotIn(F.SELLER_IBAN, data.decode()); self.assertNotIn("Stadtbank Kontokorrent", data.decode())
        code, r = self.call("/api/update/status"); self.assertEqual(code, 200)
        code, r = self.call("/api/moneymoney/refresh", {}); self.assertEqual(code, 404)
        code, r = self.call("/api/update/check", {}); self.assertEqual(code, 200); self.assertIn("info", r)


GA_EINGABEN = {          # invented figures (round on purpose): a commercial property bought with a seller's loan
    "name": "Parkweg", "kind": "commercial", "purchase_price": 1500000, "transfer_date": "2026-01-01", "horizon_years": 24,
    "closing_costs": {"transfer_tax_percent": 3.5, "notary": 7500, "land_register": 3000},
    "building_share_percent": 70, "depreciation_percent": 2,
    "rent": {"net_rent_month": 9000, "utilities_month": 800,
              "index": {"kind": "cpi", "cpi_base": 120.0, "cpi_current": 120.0, "cpi_increase_percent": 2.0, "factor": 1, "threshold_percent": 0}},
    "costs": {"non_recoverable_pa": 2400, "reserve_pa": 4000, "increase": "cpi"},
    "loans": [{"name": "Verkäuferdarlehen", "amount": 1200000, "interest_percent": 3.0, "kind": "annuity", "annuity_month": 6000, "settlement": "yearly"}],
    "partners": [{"name": "A", "share_percent": 45, "tax_rate_percent": 42}, {"name": "B", "share_percent": 45, "tax_rate_percent": 42},
                       {"name": "C", "share_percent": 5, "tax_rate_percent": 42}, {"name": "D", "share_percent": 5, "tax_rate_percent": 30}],
    "distribution_percent": 50, "tax_refund_in_cashflow": False,
}


class ImmoEngineTests(unittest.TestCase):
    """Kalkulationskern gegen nachgerechnete Werte erfundener Kalkulationen (jaehrliche Zinsabrechnung, Indexmiete, Gesellschafter)."""

    def test_parity_with_spreadsheet(self):
        import realestate
        r = realestate.berechne(GA_EINGABEN, TODAY)
        J = {j["year"]: j for j in r["years"]}
        # Jahr 1: Miete 12 x 9.000; Zins 3 % auf den Stand 1.1.; Tilgung = 12 x 6.000 - Zins; AfA 2 % x 70 % x (KP + NK 63.000);
        # Ergebnis = Miete - Zins - AfA - Kosten; Steuer 41,4 % (45/45/5 % zu 42 %, 5 % zu 30 %); Ausschuettung 50 % des Ergebnisses
        self.assertEqual(J[2026]["rent"], 108000.0)
        self.assertEqual(J[2026]["interest"], -36000.0); self.assertEqual(J[2026]["repayment"], -36000.0)
        self.assertEqual(J[2026]["depreciation"], -21882.0); self.assertEqual(J[2026]["result"], 47718.0)
        self.assertAlmostEqual(J[2026]["tax"], -19755.25, delta=0.02)
        self.assertEqual(J[2026]["distribution"], -23859.0)
        self.assertEqual(J[2026]["cashflow"], 5741.0); self.assertEqual(J[2026]["wealth_build"], 41741.0)
        self.assertAlmostEqual(J[2026]["return_on_equity"], 0.115, 4); self.assertEqual(J[2026]["remaining_debt"], 1164000.0)
        # Jahr 2: Indexmiete +2 % (Faktor 1, Schwelle 0), Zins auf neuen Jahresstand, Kosten mit VPI
        self.assertEqual(J[2027]["rent"], 110160.0); self.assertEqual(J[2027]["interest"], -34920.0)
        self.assertEqual(J[2027]["repayment"], -37080.0); self.assertEqual(J[2027]["remaining_debt"], 1126920.0)
        self.assertEqual(J[2027]["costs"], -2448.0); self.assertEqual(J[2027]["reserve"], -4080.0)
        self.assertEqual(J[2027]["cashflow"], 6177.0); self.assertEqual(J[2029]["cashflow"], 7058.86)
        self.assertEqual(J[2029]["remaining_debt"], 1049389.43); self.assertEqual(J[2029]["rent"], 114610.46)
        K = r["figures"]
        self.assertEqual(K["equity_incl_costs"], 363000.0); self.assertEqual(K["depreciation_year"], 21882.0)
        self.assertAlmostEqual(K["price_factor"], 1500000 / 108000, 2)
        self.assertAlmostEqual(K["gross_rental_yield"], 108000 / 1500000, 4)
        self.assertEqual(len(r["years"]), 24); self.assertEqual(len(r["months"]), 24 * 12)
        # Planreihen: Monatswerte summieren sich auf das Jahr
        reihen = realestate.planreihen(r)
        self.assertAlmostEqual(sum(v for k, v in reihen["rent"].items() if k.startswith("2027")), 110160.0 + 9600, 1)   # inkl. Umlage (Zahlungsstrom)
        self.assertAlmostEqual(sum(v for k, v in reihen["costs"].items() if k.startswith("2027")), -2448.0 - 9600, 1)
        self.assertEqual(round(reihen["loans"]["Verkäuferdarlehen"]["balance_amount"]["2026-12"], 2), -1164000.0)
        sheets = realestate.sheets(r)
        self.assertEqual([x.name for x in sheets], ["Eingaben", "Kennzahlen", "Jahre", "Monate"])

    def test_parity_second_and_third_sheet(self):
        """Zwei weitere erfundene, nachgerechnete Kalkulationen: Teiljahr ab Mai, drei Darlehensarten (endfaellig, Tilgung mit spaeterer
        Sondertilgung, Annuitaet), Indexmiete mit Schwelle 5 % und Faktor 0,75, RND statt AfA-Satz; und ein einfaches Wohnobjekt."""
        import realestate
        o = {"name": "G", "purchase_price": 3000000, "transfer_date": "2026-05-01", "horizon_years": 10,          # invented figures
             "closing_costs": {"transfer_tax_percent": 3.5, "notary": 15000, "land_register": 9000},
             "building_share_percent": 55, "remaining_life_years": 20,
             "rent": {"net_rent_month": 14000, "utilities_month": 2000,
                       "index": {"kind": "cpi", "cpi_base": 120.0, "cpi_current": 120.2, "cpi_increase_percent": 1.9, "factor": 0.75, "threshold_percent": 5}},
             "costs": {"non_recoverable_pa": 15000, "reserve_pa": 8000, "increase": "none"},
             "loans": [{"name": "E", "amount": 600000, "interest_percent": 3.5, "kind": "bullet", "settlement": "yearly", "maturity": "2031-02"},
                          {"name": "T", "amount": 1000000, "interest_percent": 3.5, "kind": "repayment", "repayment_month": 3500, "special_repayment_month": 2000, "special_repayment_from": "2031-04", "settlement": "yearly"},
                          {"name": "A", "amount": 1000000, "interest_percent": 4.0, "kind": "annuity", "annuity_month": 6000, "settlement": "yearly"}],
             "partners": [{"name": "A", "share_percent": 45, "tax_rate_percent": 42}, {"name": "B", "share_percent": 45, "tax_rate_percent": 42},
                                {"name": "C", "share_percent": 5, "tax_rate_percent": 42}, {"name": "D", "share_percent": 5, "tax_rate_percent": 30}],
             "distribution_percent": 50, "tax_refund_in_cashflow": True}
        J = {j["year"]: j for j in realestate.berechne(o, TODAY)["years"]}
        # 8 Monate: Miete 8 x 14.000; AfA (KP + NK 129.000) x 55 % / 20 Jahre x 8/12; Zins je 8/12 der Jahreszinsen: 14.000 + 23.333,33 + 26.666,67
        self.assertEqual(J[2026]["months"], 8); self.assertEqual(J[2026]["rent"], 112000.0); self.assertEqual(J[2026]["depreciation"], -57365.0)
        self.assertEqual(J[2026]["interest"], -64000.0); self.assertEqual(J[2026]["costs"], -10000.0)
        self.assertAlmostEqual(J[2026]["result"], -19365.0, delta=0.02); self.assertAlmostEqual(J[2026]["tax"], 8017.09, delta=0.03)
        self.assertAlmostEqual(J[2026]["cashflow"], -8649.57, delta=0.02); self.assertAlmostEqual(J[2026]["return_on_equity"], 0.0769, 3)
        self.assertEqual(J[2026]["loans"]["T"]["balance_amount"], -972000.0); self.assertEqual(J[2026]["loans"]["A"]["balance_amount"], -978666.67)
        self.assertEqual(J[2027]["interest"], -94166.67); self.assertAlmostEqual(J[2027]["cashflow"], -12753.33, delta=0.03)
        # Indexmiete erst ab >5 % VPI-Aenderung (2029: +5,98 % x Faktor 0,75), dann wieder drei Jahre spaeter
        self.assertEqual(J[2028]["rent"], 168000.0); self.assertEqual(J[2029]["rent"], 175541.52); self.assertEqual(J[2032]["rent"], 183189.41)
        self.assertAlmostEqual(J[2030]["cashflow"], -7448.04, delta=0.02)
        self.assertEqual(J[2031]["special_repayment"], -18000.0)                                        # 9 x 2.000 (April bis Dezember)
        o2 = {"name": "W", "kind": "housing", "purchase_price": 300000, "transfer_date": "2026-01-01", "horizon_years": 5,
              "closing_costs": {"transfer_tax_percent": 3.5, "notary": 4500}, "building_share_percent": 50, "depreciation_percent": 2.0,
              "rent": {"net_rent_month": 900, "utilities_month": 150, "index": {"kind": "none"}},
              "costs": {"non_recoverable_pa": 900, "increase": "none"},
              "loans": [{"name": "B", "amount": 280000, "interest_percent": 3.5, "annuity_month": 1300, "settlement": "yearly"}],
              "partners": [{"name": "S", "share_percent": 100, "tax_rate_percent": 42}], "distribution_percent": 50, "tax_refund_in_cashflow": True}
        J2 = {j["year"]: j for j in realestate.berechne(o2, TODAY)["years"]}
        # Ergebnis 10.800 - 9.800 Zins - 3.150 AfA - 900 = -3.050 -> 42 % zurueck (im Cashflow); Tilgung 15.600 - 9.800
        self.assertEqual(J2[2026]["result"], -3050.0); self.assertEqual(J2[2026]["tax"], 1281.0); self.assertEqual(J2[2026]["cashflow"], -4419.0)
        self.assertEqual(J2[2026]["remaining_debt"], 274200.0); self.assertEqual(J2[2029]["remaining_debt"], 255553.33); self.assertEqual(J2[2030]["return_on_equity"], 0.0455)

    def test_first_years_add_up_to_the_cash_flow(self):
        """The columns of "Erste Jahre" give its cash flow to the cent: Miete + Kosten (with the reserve) + Zinsen + Tilgung (with
        special repayments) + Ausschüttung -- in years with a surplus (a share paid out), with a loss and the partners' refund in the
        cash flow, and with a loss without it. (The tax stood there instead of the Ausschüttung: Miete − Steuer read as the way to
        the cash flow and was 700 € off.)"""
        import realestate
        low = dict(GA_EINGABEN, rent=dict(GA_EINGABEN["rent"], net_rent_month=5000))          # 60.000 rent: a loss in the first years
        for o, kind in ((GA_EINGABEN, "surplus"), (dict(low, tax_refund_in_cashflow=True), "refund"), (dict(low, tax_refund_in_cashflow=False), "none")):
            J = realestate.berechne(o, TODAY)["years"]
            for j in J:
                shown = j["rent"] + (j["costs"] + j["reserve"]) + j["interest"] + (j["repayment"] + j["special_repayment"]) + j["distribution"]
                self.assertAlmostEqual(shown, j["cashflow"], delta=0.005, msg=(kind, j["year"]))
            first = J[0]
            if kind == "surplus":
                self.assertGreater(first["result"], 0); self.assertEqual(first["distribution"], round(-first["result"] * 0.5, 2))
            else:
                self.assertLess(first["result"], 0); self.assertEqual(first["distribution"], first["tax"] if kind == "refund" else 0.0)
                self.assertNotEqual(first["tax"], 0.0)

    def test_loan_variants_and_hints(self):
        import realestate
        base = {"name": "Test", "purchase_price": 500000, "transfer_date": "2026-05-01", "horizon_years": 12, "building_share_percent": 80,
                "rent": {"net_rent_month": 2000, "index": {"kind": "none"}}, "costs": {"non_recoverable_pa": 2400, "increase": "none"}}
        # Annuitaet monatlich mit Anfangstilgung, Sondertilgung ab Monat, Zinsbindung + Anschlusszins
        o = dict(base, loans=[{"name": "Bank", "amount": 400000, "interest_percent": 3.6, "initial_repayment_percent": 2.4, "settlement": "monthly",
                                   "special_repayment_month": 500, "special_repayment_from": "2028-01", "fixed_rate_until": "2031-04", "followup_rate_percent": 5.0,
                                   "special_repayments": [{"date": "2027-06", "amount": 20000}]}])
        r = realestate.berechne(o, TODAY)
        M = {m["month"]: m for m in r["months"]}
        self.assertEqual(M["2026-05"]["interest"], -1200.0)                    # 400000 x 3,6 % / 12
        self.assertEqual(M["2026-05"]["repayment"], -800.0)                  # Annuitaet 2000 - Zins
        self.assertEqual(M["2027-06"]["special_repayment"], -20000.0)
        self.assertEqual(M["2028-01"]["special_repayment"], -500.0); self.assertEqual(M["2027-12"]["special_repayment"], 0.0)
        s_apr = M["2031-04"]["loans"]["Bank"]["balance_amount"]; z_mai = M["2031-05"]["interest"]
        self.assertAlmostEqual(z_mai, -round(abs(s_apr) * 5.0 / 1200, 2), 1)   # Anschlusszins ab Mai 2031
        # Endfaellig mit Rueckzahlung
        o2 = dict(base, loans=[{"name": "Privat", "amount": 100000, "interest_percent": 4, "kind": "bullet", "maturity": "2028-12", "maturity_kind": "payback", "deductible": False}])
        r2 = realestate.berechne(o2, TODAY)
        M2 = {m["month"]: m for m in r2["months"]}
        self.assertEqual(M2["2028-11"]["repayment"], 0.0); self.assertEqual(M2["2028-12"]["special_repayment"], -100000.0)
        self.assertEqual(M2["2029-01"]["interest"], 0.0)
        J2 = {j["year"]: j for j in r2["years"]}
        self.assertEqual(J2[2027]["interest_deductible"], 0.0); self.assertEqual(J2[2027]["interest"], -4000.0)
        # Endfaellig offen -> Hinweis
        o3 = dict(base, loans=[{"name": "Privat", "amount": 100000, "interest_percent": 4, "kind": "bullet", "maturity": "2028-12"}])
        r3 = realestate.berechne(o3, TODAY)
        self.assertTrue(any("Privat" in h for h in r3["hints"]))
        # Verkauf mit IRR, RND statt AfA-Satz, Leerstand, feste Mietsteigerung
        o4 = dict(base, remaining_life_years=40, appreciation_percent=2, sale={"year": 2031, "costs_percent": 2},
                  rent={"net_rent_month": 2000, "vacancy_percent": 5, "index": {"kind": "percent", "increase_percent": 2}})
        r4 = realestate.berechne(o4, TODAY)
        self.assertEqual(r4["figures"]["depreciation_rate"], 2.5); self.assertIsNotNone(r4["figures"]["irr"])
        self.assertEqual(r4["figures"]["exit_year"], 2031)
        J4 = {j["year"]: j for j in r4["years"]}
        self.assertEqual(J4[2026]["rent"], round(2000 * 0.95 * 8, 2))
        self.assertAlmostEqual(J4[2028]["net_rent_monthly"], round(2000 * 1.02 ** 2, 2), 2)
        # Darlehen, das vor dem Horizont ausgezahlt wurde, laeuft ab dem ersten Monat mit
        o5 = dict(base, loans=[{"name": "Alt", "amount": 100000, "interest_percent": 3, "annuity_month": 1000, "begin": "2025-11"}])
        r5 = realestate.berechne(o5, TODAY)
        self.assertEqual(r5["months"][0]["interest"], -250.0); self.assertEqual(r5["months"][0]["repayment"], -750.0)
        # Unsinnige Eingaben: Fehler statt Absturz
        with self.assertRaises(ValueError):
            realestate.berechne({"purchase_price": 100, "transfer_date": "2026-01", "partners": [{"name": "A", "share_percent": 60}, {"name": "B", "share_percent": 60}]}, TODAY)
        with self.assertRaises(ValueError):
            realestate.berechne({"purchase_price": 100, "transfer_date": "2026-01", "loans": [{"name": "X", "amount": "viel"}]}, TODAY)
        with self.assertRaises(ValueError):
            realestate.berechne({"purchase_price": -1}, TODAY)
        with self.assertRaises(ValueError):
            realestate.berechne({"purchase_price": 100, "transfer_date": "kein-datum"}, TODAY)


class LoginTouchIdTest(unittest.TestCase):
    """Touch ID eingeschaltet: Anmeldeseite fragt nur Touch ID, Passwort erst auf Wunsch; ausgeschaltet: nur Passwort."""

    def test_login_modes(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        import auth
        d = tempfile.mkdtemp(prefix="kontor-tid-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege")))
        reset_mock(); patch_today()
        old_av, old_ver = auth.touchid_available, auth.touchid_verify
        auth.touchid_available = lambda: True
        auth.touchid_verify = lambda reason=None, tid="": False          # Dialog abgebrochen
        app = App(store, d, bridge_factory=MockBridge)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                b = p.chromium.launch(); pg = b.new_page()
                pg.goto("http://127.0.0.1:%d/" % port)
                pg.wait_for_selector("#setup-tid:not(.hidden)")                  # Einrichtung fragt nach Touch ID (sobald die Sitzung da ist)
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort")
                pg.click("#login-btn"); wait_shell(pg)
                self.assertTrue(store.load("config.json")["ui"]["touchid"])
                pg.click("#lock-btn"); pg.wait_for_selector("#login:not(.hidden)")
                pg.reload(); pg.wait_for_selector("#tid-box:not(.hidden)")
                self.assertFalse(pg.is_visible("#login-pw")); self.assertTrue(pg.is_visible("#pw-instead"))
                pg.click("#pw-instead"); self.assertTrue(pg.is_visible("#login-pw")); self.assertFalse(pg.is_visible("#tid-box"))
                self.assertTrue(pg.is_visible("#tid-instead"))
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.click("#login-btn"); wait_shell(pg)
                # ausschalten -> nur Passwort
                cfg = store.load("config.json"); cfg["ui"]["touchid"] = False; app.save_config(cfg)
                pg.click("#lock-btn"); pg.wait_for_selector("#login:not(.hidden)"); pg.reload(); pg.wait_for_selector("#login-pw")
                self.assertTrue(pg.is_visible("#login-pw")); self.assertFalse(pg.is_visible("#tid-box")); self.assertFalse(pg.is_visible("#tid-instead"))
                b.close()
        finally:
            auth.touchid_available, auth.touchid_verify = old_av, old_ver
            srv.shutdown(); srv.server_close(); shutil.rmtree(d, ignore_errors=True)


class StackOrderTests(unittest.TestCase):
    """The order of the layers in the stacked charts (stackLayers in web/app.js, run in node): what comes later, ends, changes
    sign or swings visibly lies outside, so the others keep their edges; positions stay together; equal ones keep today's order
    (the table's last row inside); the area under the pointer is the one drawn there."""

    def run_js(self, cases):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        src = open(os.path.join(root, "web", "app.js"), encoding="utf-8").read()
        a, b = src.index("const STACK_ORD = new WeakMap();"), src.index("// that area stands out in the chart")
        js = (src[a:b] + "\nconst cases = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
              "\nconsole.log(JSON.stringify(cases.map(S => { const ord = g => stackLayers(S, g).map(x => x.label);"
              "\n  const hit = g => { const T = S[0].vals.length - 1; let at = 0, ok = true; for (const x of stackLayers(S, g)) {"
              "\n    const v = Math.max(0, g * (x.vals[T] || 0)); if (v > 0 && stackHit(S, T, g * (at + v / 2)) !== x) ok = false; at += v; }"
              "\n    return ok && stackHit(S, T, g * (at + 1)) === null; };"
              "\n  return {up: ord(1), down: ord(-1), hit: hit(1) && hit(-1), same: stackLayers(S, 1) === stackLayers(S, 1)}; })));")
        import subprocess
        got = subprocess.run([node, "-e", js], input=json.dumps(cases), capture_output=True, text=True, timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr[-600:])
        return json.loads(got.stdout)

    def test_new_ones_outside(self):
        z = lambda f: [f(t) for t in range(13)]
        world = [  # in the order of the table; two positions opened into their accounts
            {"role": "cash", "label": "Giro", "vals": z(lambda t: 5000 + (t % 3) * 800)},          # wiggles too small to see
            {"role": "securities", "label": "Depot", "vals": z(lambda t: 20000 if t >= 10 else 3000)},
            {"role": "real_estate", "label": "Haus", "vals": z(lambda t: 60000 if t >= 11 else None)},
            {"role": "receivables", "acc": "r1", "label": "Forderung alt", "vals": z(lambda t: 30000 if t >= 1 else 10000)},
            {"role": "receivables", "acc": "r2", "label": "Forderung neu", "vals": z(lambda t: 80000 if t >= 6 else None)},
            {"role": "liabilities", "acc": "l1", "label": "Darlehen 1", "vals": z(lambda t: -110000 if t >= 1 else -100000)},
            {"role": "liabilities", "acc": "l2", "label": "Darlehen 2", "vals": z(lambda t: -90000 if t >= 6 else None)},
            {"role": "liabilities", "acc": "l3", "label": "Darlehen 3", "vals": z(lambda t: -60000 if t >= 11 else None)}]
        static = [{"role": r, "label": r, "vals": z(lambda t, v=v: v)} for r, v in (("a", 5), ("b", 7), ("c", 9))]
        flips = [{"role": "cash", "acc": "x", "label": "wechselt", "vals": z(lambda t: 4000 if t < 6 else -3000)},
                 {"role": "cash", "acc": "y", "label": "Guthaben", "vals": z(lambda t: 10000)},
                 {"role": "cash", "acc": "w", "label": "Kredit", "vals": z(lambda t: -2000)}]
        repaid = [{"role": "liabilities", "acc": "j", "label": "getilgt", "vals": z(lambda t: -40000 if t < 5 else 0)},
                  {"role": "liabilities", "acc": "k", "label": "bleibt", "vals": z(lambda t: -50000)}]
        portfolios = [{"acc": "d1", "label": "d1 a", "vals": z(lambda t: 100 + t)}, {"acc": "d2", "label": "d2 neu", "vals": z(lambda t: 900 if t > 8 else None)},
                      {"acc": "d1", "label": "d1 b", "vals": z(lambda t: 50)}]
        w, s, f, r, p = self.run_js([world, static, flips, repaid, portfolios])
        # each new loan below the ones before; a new receivable above the old one; the property bought last on top
        self.assertEqual(w["down"], ["Darlehen 1", "Darlehen 2", "Darlehen 3"])
        self.assertEqual(w["up"][-1], "Haus"); self.assertLess(w["up"].index("Forderung alt"), w["up"].index("Forderung neu"))
        self.assertEqual(w["up"].index("Forderung neu") - w["up"].index("Forderung alt"), 1)      # a position stays together
        self.assertLess(w["up"].index("Depot"), w["up"].index("Haus")); self.assertEqual(w["up"][0], "Giro")
        self.assertEqual(s["up"], ["c", "b", "a"]); self.assertEqual(s["down"], [])                # nothing moves: as today
        self.assertEqual(f["up"], ["Guthaben", "wechselt"]); self.assertEqual(f["down"], ["Kredit", "wechselt"])    # at the edge
        self.assertEqual(r["down"], ["bleibt", "getilgt"])                                         # the repaid one outside
        self.assertEqual(p["up"], ["d1 b", "d1 a", "d2 neu"])                                       # securities of a portfolio together
        for x in (w, s, f, r, p):
            self.assertTrue(x["hit"]); self.assertTrue(x["same"])

    def test_nothing_to_stack(self):
        e, n = self.run_js([[{"label": "leer", "vals": [None, 0]}], [{"label": "klein", "vals": [0.001, -0.001]}]])
        self.assertEqual((e["up"], e["down"], n["up"], n["down"]), ([], [], [], []))


class StackPathTests(unittest.TestCase):
    """The smoothed bands of the stacked charts (stackPaths in web/app.js, run in node): a band is never thinner than zero, stays
    empty between two months it is zero in (a property bought in September draws nothing between July and August -- smoothing each
    edge on its own drew a sliver there), passes exactly through the stacked values, and neighbouring bands share their edge."""

    def run_js(self, cases):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        src = open(os.path.join(root, "web", "app.js"), encoding="utf-8").read()
        a, b = src.index("function monoSlopes(p)"), src.index("// a band of a stacked chart: its colour")
        js = src[a:b] + r"""
const cases = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const num = s => (s.match(/-?\d+(?:\.\d+)?/g) || []).map(Number);
const at = (q, t) => { const u = 1 - t; return u * u * u * q[0] + 3 * u * u * t * q[1] + 3 * u * t * t * q[2] + t * t * t * q[3]; };
console.log(JSON.stringify(cases.map(C => {
  const tot = C.layers[0].map((_, k) => C.layers.reduce((m, l) => m + Math.abs(l[k]), 0)), sc = 200 / Math.max(1, ...tot), y = v => 250 - v * sc;
  const ps = stackPaths(C.xs, C.layers.map((l, j) => [j, l]), C.sign, y), n = C.xs.length, res = {bands: ps.map(p => p[0]), worst: 0, zero: 0, off: 0, shared: true};
  let prevTop = null;
  for (const [j, d] of ps) {
    const [tp, bp] = d.replace('Z', '').split('L'), T = num(tp), B = num(bp);
    const top = [], bot = [];                     // per segment k: [x0..x3], [y0..y3] of the upper and the lower edge (forwards)
    for (let k = 0; k < n - 1; k++) { const o = 2 + 6 * k; top.push([[T[o - 2], T[o], T[o + 2], T[o + 4]], [T[o - 1], T[o + 1], T[o + 3], T[o + 5]]]); }
    for (let r = 0; r < n - 1; r++) { const o = 2 + 6 * r, k = n - 2 - r; bot[k] = [[B[o + 4], B[o + 2], B[o], B[o - 2]], [B[o + 5], B[o + 3], B[o + 1], B[o - 1]]]; }
    if (prevTop && JSON.stringify(prevTop) !== JSON.stringify(bot)) res.shared = false;
    prevTop = top;
    const lay = C.layers[j].map(v => C.sign > 0 ? Math.max(0, v) : Math.min(0, v)), base = C.xs.map((_, k) => C.layers.slice(0, j).reduce((m, l) => m + (C.sign > 0 ? Math.max(0, l[k]) : Math.min(0, l[k])), 0));
    for (let k = 0; k < n - 1; k++) {
      res.off = Math.max(res.off, Math.abs(top[k][1][0] - y(base[k] + lay[k])), Math.abs(bot[k][1][3] - y(base[k + 1])));
      for (let s = 0; s <= 20; s++) {
        const t = s / 20, th = C.sign * (at(bot[k][1], t) - at(top[k][1], t));     // thickness in pixels (upwards for sign > 0)
        if (Math.abs(at(bot[k][0], t) - at(top[k][0], t)) > 1e-9) res.off = 99;
        res.worst = Math.min(res.worst, th);
        if (Math.abs(lay[k]) < 0.005 && Math.abs(lay[k + 1]) < 0.005) res.zero = Math.max(res.zero, Math.abs(th));
      }
    }
  }
  return res;
})));"""
        import subprocess
        got = subprocess.run([node, "-e", js], input=json.dumps(cases), capture_output=True, text=True, timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr[-600:])
        return json.loads(got.stdout)

    def check(self, r):
        self.assertGreaterEqual(r["worst"], -0.06, r)       # never thinner than zero (the path is rounded to a tenth of a pixel)
        self.assertEqual(r["zero"], 0, r)                    # nothing where the layer is zero at both ends
        self.assertLess(r["off"], 0.06, r)                   # through the stacked values, both edges at the same x
        self.assertTrue(r["shared"], r)                      # neighbouring bands share their edge

    def test_property_bought_later_draws_nothing_before(self):
        xs = [0, 100, 200, 300, 400, 500]
        r = self.run_js([{"xs": xs, "sign": 1, "layers": [[400e3, 410e3, 420e3, 425e3, 420e3, 421e3], [0, 0, 0, 300e3, 320e3, 330e3]]}])[0]
        self.assertEqual(r["bands"], [0, 1]); self.check(r)

    def test_random_stacks(self):
        import random
        rnd = random.Random(7); cases = []
        for _ in range(150):
            n, m = rnd.randint(2, 14), rnd.randint(1, 5)
            xs = sorted(rnd.sample(range(0, 1000), n))
            layers = [[0 if rnd.random() < 0.35 else round(rnd.choice([1, -1, 1]) * rnd.uniform(0, 10 ** rnd.randint(1, 6)), 2) for _ in range(n)] for _ in range(m)]
            cases.append({"xs": xs, "sign": rnd.choice([1, -1]), "layers": layers})
        for c, r in zip(cases, self.run_js(cases)):
            with self.subTest(case=c):
                self.check(r)

    def test_single_month(self):
        r = self.run_js([{"xs": [50], "sign": 1, "layers": [[5], [7]]}, {"xs": [50], "sign": -1, "layers": [[5]]}])
        self.assertEqual(r[0]["bands"], [0, 1]); self.assertEqual(r[1]["bands"], [])


class AxisLabelTests(unittest.TestCase):
    """The lines of an axis stand where their labels say (niceTicks and Fk in web/app.js, run in node): a small chart from 89T
    to 101,5T had lines at 97,5T and 92,5T labelled 98T and 93T -- whole thousands are all the axis says from 100T on."""

    def run_js(self, cases):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        src = open(os.path.join(root, "web", "app.js"), encoding="utf-8").read()
        fk = src[src.index("const Fk = "):src.index("// short amounts in charts")]
        ticks = src[src.index("function niceTicks("):src.index("// What is open")]
        js = ("const LOCALE = 'de-DE', U = {tsd_kurz: 'T', mio_kurz: 'M', mrd_kurz: 'Mrd'}, t = k => U[k], F0 = v => Math.round(v).toLocaleString(LOCALE);\n"
              + fk + ticks + "\nconst cases = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
              "\nconsole.log(JSON.stringify(cases.map(([a, b, n, least]) => { const ts = niceTicks(a, b, n, least), ref = Math.max(...ts.map(Math.abs));"
              "\n  return [ts, ts.map(v => Fk(v, ref))]; })));")
        import subprocess
        got = subprocess.run([node, "-e", js], input=json.dumps(cases), capture_output=True, text=True, timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr[-600:])
        return json.loads(got.stdout)

    @staticmethod
    def said(label):
        m = re.match(r"^(-?[\d.,]+)(T|M|Mrd)?$", label)
        return float(m.group(1).replace(".", "").replace(",", ".")) * {"T": 1e3, "M": 1e6, "Mrd": 1e9, None: 1}[m.group(2)]

    def test_lines_where_the_labels_say(self):
        (ts, labs), (ts2, labs2), (ts3, labs3) = self.run_js([[89000, 101500, 4, 4], [54000, 66500, 4, 4], [150700, 160200, 3, 3]])
        self.assertEqual(labs, ["90T", "92T", "94T", "96T", "98T", "100T"])       # was 90T, 93T, 95T, 98T, 100T for lines every 2,5T
        self.assertEqual(ts, [90000, 92000, 94000, 96000, 98000, 100000])
        self.assertIn("57,5T", labs2); self.assertIn("62,5T", labs2)              # below 100T a tenth can be said: lines every 2,5T stay
        for t, lab in zip(ts2 + ts3, labs2 + labs3):
            self.assertAlmostEqual(self.said(lab), t, places=6, msg=(ts2, labs2, ts3, labs3))

    def test_any_range(self):
        import random
        rnd = random.Random(7)
        cases = []
        for _ in range(3000):
            mid = rnd.choice([1, -1]) * 10 ** (rnd.random() * 10.5); span = 10 ** (rnd.random() * 9 - 1); lo = mid - span * rnd.random()
            cases.append([lo, lo + span, rnd.randint(2, 7), rnd.choice([0, 3, 4, 5])])
        for c, (ts, labs) in zip(cases, self.run_js(cases)):
            self.assertTrue(ts, c)
            if len(ts) > 1:              # (a single line of a range far smaller than its figure stands between two labels: nothing to compare it with)
                self.assertEqual(len(set(labs)), len(labs), (c, labs))
                for t, lab in zip(ts, labs):
                    self.assertLessEqual(abs(self.said(lab) - t), abs(t) * 1e-9 + 1e-9, (c, ts, labs))


class BereichOrderTests(unittest.TestCase):
    def test_default_order_main_private_first(self):
        accs = [F.acc("root", "Alle Konten", 0, "Kontengruppe", True),
                F.acc("g1", "Alpha Verwaltung eGbR", 1, "Kontengruppe", True), F.acc("g1.a", "Konto A", 2, balance=1.0, bank="1"),
                F.acc("g2", "Muster GmbH", 1, "Kontengruppe", True), F.acc("g2.a", "Konto B", 2, balance=1.0, bank="1"),
                F.acc("g3", "Max Mustermann", 1, "Kontengruppe", True), F.acc("g3.a", "Konto C", 2, balance=1.0, bank="1"),
                F.acc("g4", "Familie", 1, "Kontengruppe", True), F.acc("g4.a", "Konto D", 2, balance=1.0, bank="1")]
        led = Ledger(accounts_from_export(accs), [])
        out = core.bereiche_for(led, core.merged_config({}))
        self.assertEqual([b["name"] for b in out], ["Max Mustermann", "Familie", "Alpha Verwaltung eGbR", "Muster GmbH"])
        self.assertTrue(out[0]["main_area"]); self.assertEqual([b["kind"] for b in out], ["private", "private", "company", "company"])


class SetupOnceTests(_AppBase):
    """The first password, clicked twice (or ↩ twice) on a store without a key yet: set once -- the first click signs in, the second
    is told to wait (never "locked" or "the key does not fit"), and the password then opens Kontor."""

    def setUp(self):
        super().setUp()
        import storage
        self.srv.shutdown(); self.srv.server_close()
        self.dir = tempfile.mkdtemp(prefix="kontor-new-")       # as on a new Mac: an empty folder, the store closed, no key file
        self.store = storage.Store.closed(self.dir)
        self.app = App(self.store, self.dir, bridge_factory=MockBridge)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def test_two_clicks_set_it_once(self):
        import access
        slow, orig = threading.Event(), access.complete

        def complete(*a, **k):                                 # the first one takes a while (PBKDF2): the second click comes meanwhile
            slow.set(); time.sleep(0.4)
            return orig(*a, **k)
        got = []
        with mock.patch.object(access, "complete", complete):
            th = threading.Thread(target=lambda: got.append(self.call("/api/setup", {"password": "sehr-geheimes-passwort"}, warten=False)))
            th.start(); self.assertTrue(slow.wait(10), got)
            second = self.call("/api/setup", {"password": "sehr-geheimes-passwort"}, warten=False)
            th.join(20)
        self.assertEqual(got[0][0], 200, got)
        self.assertEqual(second[0], 409); self.assertIn("gerade festgelegt", second[1]["error"])
        self.assertTrue(self.call("/api/session")[1]["signed_in"])
        self.call("/api/lock", {}, csrf=False)
        self.csrf = got[0][1]["csrf"]; self.call("/api/lock", {}); self.csrf = None
        code, r = self.call("/api/login", {"password": "sehr-geheimes-passwort"})
        self.assertEqual(code, 200, r)


class SecurityHttpTests(_AppBase):
    """Over HTTP (made-up data): background requests keep no session open; a link in the receipts folder to a file elsewhere
    is not handed out."""

    def test_log_has_no_line_per_read(self):
        """A read that worked writes no line (the page asks every few seconds); one that failed does -- without its query."""
        self.login()
        import logging as _lg
        with self.assertLogs("kontor.app", level="DEBUG") as cm:
            _lg.getLogger("kontor.app").debug("start")
            self.call("/api/status"); self.call("/api/transactions?q=Erfundener+Name")
            try:
                self.call("/api/gibt-es-nicht?q=Erfundener+Name")
            except Exception:
                pass
        text = "\n".join(cm.output)
        self.assertNotIn("/api/status", text); self.assertNotIn("Erfundener", text)
        self.assertIn("/api/gibt-es-nicht 404", text)

    def _get(self, path, background=False):
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path))
        if background:
            req.add_header("X-Kontor-Background", "1")
        try:
            with self.opener.open(req) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_background_requests_are_no_activity(self):
        self.login()
        tok = next(c.value for c in self.jar if c.name == "kontor_session")
        s = self.app.sessions._s[tok]
        s["last"] -= 600; was = s["last"]
        self.assertEqual(self._get("/api/status", background=True), 200)
        self.assertEqual(s["last"], was)                                  # checked, not counted as activity
        self.assertEqual(self._get("/api/status"), 200)
        self.assertGreater(s["last"], was)                                # a request you made: activity
        s["last"] -= 16 * 60
        self.assertEqual(self._get("/api/status", background=True), 401)  # idle longer than the lock: locked

    def test_link_to_a_file_elsewhere_is_not_handed_out(self):
        self.login()
        from receipts import Belege
        os.makedirs(self.belege, exist_ok=True)
        secret = os.path.join(self.dir, "geheim.pdf")
        with open(secret, "wb") as f:
            f.write(b"%PDF-1.4 geheim")
        os.symlink(secret, os.path.join(self.belege, "Fremd.pdf"))
        with open(os.path.join(self.belege, "Echt.pdf"), "wb") as f:
            f.write(b"%PDF-1.4 echt")
        bl = Belege(self.app.store, self.app.config)
        bl.entries().extend([{"id": "aa11bb", "path": "Fremd.pdf", "name": "x"}, {"id": "cc22dd", "path": "Echt.pdf", "name": "y"}]); bl._save()
        self.assertEqual(self._get("/api/receipts/file?id=aa11bb"), 404)
        self.assertEqual(self._get("/api/receipts/file?id=cc22dd"), 200)
        code, r = self.call("/api/receipts/link", {"path": "Fremd.pdf"})
        self.assertEqual(code, 400)

    def test_a_download_with_any_name_arrives_whole(self):
        """A file's name goes into the answer's header (Content-Disposition), which holds only Latin-1: a receipt, a property or
        a package named with "€", a dash or an umlaut written as two signs broke the answer (two status lines, no file) -- and
        a line break in a package's name set a header of its own."""
        self.login()
        from receipts import Belege
        os.makedirs(self.belege, exist_ok=True)
        name = "Rechnung März – 12 €.pdf"                             # (made up: the umlaut as a + two dots, as macOS stores it)
        with open(os.path.join(self.belege, name), "wb") as f:
            f.write(b"%PDF-1.4 echt")
        bl = Belege(self.app.store, self.app.config)
        bl.entries().append({"id": "ee33ff", "path": name, "name": "z"}); bl._save()
        code, body, hdr = self.call("/api/receipts/file?id=ee33ff", raw=True)
        self.assertEqual((code, body, hdr["Content-Type"]), (200, b"%PDF-1.4 echt", "application/pdf"))
        disp = hdr["Content-Disposition"]
        self.assertTrue(disp.isascii() and disp.startswith('inline; filename="Rechnung Ma'), disp)
        self.assertIn("filename*=UTF-8''" + urllib.parse.quote(name, safe=""), disp)
        # the settings package: its name as asked for -- never a second header out of it
        code, body, hdr = self.call("/api/package/export?name=" + urllib.parse.quote("Paket € – Süd"), raw=True)
        self.assertEqual((code, json.loads(body)["name"]), (200, "Paket € – Süd"))
        self.assertIn(urllib.parse.quote("Paket € – Süd.kontor.json", safe=""), hdr["Content-Disposition"])
        code, body, hdr = self.call("/api/package/export?name=" + urllib.parse.quote("a\r\nX-Injected: 1"), raw=True)
        self.assertEqual(code, 200); self.assertNotIn("X-Injected", hdr); self.assertTrue(json.loads(body)["kontor_package"])
        self.assertNotIn("\n", hdr["Content-Disposition"]); self.assertNotIn("\r", hdr["Content-Disposition"])
        # a property's calculation as Excel: the property's name in the file's name
        code, r = self.call("/api/properties", {"action": "create", "name": "Haus „Süd“ – Nord"})
        iid = r["property"]["id"]
        code, tpl = self.call("/api/properties/template")
        self.assertEqual(self.call("/api/properties", {"action": "calc_save", "id": iid, "calc": {"inputs": tpl["inputs"], "name": "K1"}})[0], 200)
        code, body, hdr = self.call("/api/export/property.xlsx?id=" + iid, raw=True)
        self.assertEqual((code, body[:2]), (200, b"PK"))
        self.assertTrue(hdr["Content-Disposition"].isascii()); self.assertIn(urllib.parse.quote("Haus „Süd“ – Nord"), hdr["Content-Disposition"])

    def test_settings_that_could_not_be_saved_are_not_in_use(self):
        """A write that fails (the disk is full) leaves the settings as they were -- in the file and in use: before, the service
        went on with what it could not save (the test mode switched off: booking by itself until the next start)."""
        self.login()
        was = self.app.config.get("dry_run", True)
        cfg = copy.deepcopy(self.app.config); cfg["dry_run"] = not was
        real = self.app.store.save

        def full_disk(name, obj):
            if name == "config.json":
                raise OSError(28, "No space left on device")
            return real(name, obj)
        self.app.store.save = full_disk
        try:
            with self.assertRaises(OSError):
                self.app.save_config(cfg)
            self.assertEqual(self.app.config.get("dry_run", True), was)
            code, r = self.call("/api/config", {"config": cfg, "anyway": True}, method="PUT")      # the page: told, nothing in use
            self.assertEqual(code, 500, r); self.assertEqual(self.app.config.get("dry_run", True), was)
        finally:
            self.app.store.save = real
        self.assertEqual((self.app.store.load("config.json", {}) or {}).get("dry_run", True), was)
        self.app.save_config(cfg)                                              # (the disk has room again: saved, then in use)
        self.assertEqual((self.app.config["dry_run"], self.app.store.load("config.json")["dry_run"]), (not was, not was))

    def test_what_a_sync_follows_stays_when_a_page_saves_settings(self):
        """Settings are read, changed and saved in one go, one at a time (RULES_LOCK): while a page's save is being checked, the
        sync follows a category renamed in MoneyMoney and a booking is held back -- before, the page's save put its older
        settings over both (the assignment pointed at the old category for good, the booking was proposed again)."""
        import service as MA
        import mm_categories
        self.login(); self.run_and_wait()
        mapped = lambda: list((self.app.config.get("cashflow") or {}).get("category_to_account") or {})
        self.assertTrue(any("ETF" in k for k in mapped()), mapped())
        drawn = self.call("/api/config")[1]
        renamed = [dict(c, name="Fonds") if c.get("name") == "ETF" else dict(c) for c in self.app.categories_raw]
        for c in renamed:
            c.pop("path", None)
        renamed = mm_categories.with_paths(renamed)
        real, meanwhile = MA.check_config, []

        def check(ledger, cats, merged):                 # while the page's save is checked: the sync has read MoneyMoney, a booking is held back
            if not meanwhile:
                meanwhile.extend([threading.Thread(target=self.app.take_categories, args=(renamed,)),
                                  threading.Thread(target=MA.hold_back_bookings, args=(self.app, ["erfunden|#kontor-z-2026-10"]))])
                for t in meanwhile:
                    t.start()
                time.sleep(0.4)
            return real(ledger, cats, merged)
        MA.check_config = check
        try:
            page = copy.deepcopy(drawn); page.setdefault("ui", {})["theme"] = "dark"          # the page changes something else
            code, r = self.call("/api/config", {"config": page, "seen": drawn}, method="PUT")
        finally:
            MA.check_config = real
        self.assertEqual(code, 200, r)
        for t in meanwhile:
            t.join(30)
        self.assertEqual(len(meanwhile), 2); self.assertFalse(any(t.is_alive() for t in meanwhile))
        self.assertEqual(self.app.config["ui"]["theme"], "dark")
        self.assertTrue(any("Fonds" in k for k in mapped()) and not any("ETF" in k for k in mapped()), mapped())
        self.assertEqual([x["key"] for x in self.app.config.get("not_book") or []], ["erfunden|#kontor-z-2026-10"])
        self.assertEqual(self.app.store.load("config.json")["not_book"][0]["key"], "erfunden|#kontor-z-2026-10")
        # ... and the next page's save (drawn from the settings as they are now) keeps both
        drawn = self.call("/api/config")[1]
        page = copy.deepcopy(drawn); page["ui"]["theme"] = "light"
        self.assertEqual(self.call("/api/config", {"config": page, "seen": drawn}, method="PUT")[0], 200)
        self.assertTrue(any("Fonds" in k for k in mapped())); self.assertEqual(len(self.app.config["not_book"]), 1)

    def test_a_renamed_category_is_followed_again_after_a_save_that_failed(self):
        """The sync follows a category renamed in MoneyMoney; saving the settings fails (the disk is full): the tree as it was
        stays the one the next read compares with -- so it follows then. Before, the new tree was already taken over (in
        memory and in the state), the next read saw "unchanged", and the assignment pointed at the old name for good."""
        import mm_categories
        self.login(); self.run_and_wait()
        mapped = lambda: list((self.app.config.get("cashflow") or {}).get("category_to_account") or {})
        self.assertTrue(any("ETF" in k for k in mapped()), mapped())
        renamed = [dict(c, name="Fonds") if c.get("name") == "ETF" else dict(c) for c in self.app.categories_raw]
        for c in renamed:
            c.pop("path", None)
        renamed = mm_categories.with_paths(renamed)
        names = lambda cats: {c.get("name") for c in cats}
        real = self.app.store.save

        def full_disk(name, obj):
            if name == "config.json":
                raise OSError(28, "No space left on device")
            return real(name, obj)
        self.app.store.save = full_disk
        try:
            with self.assertRaises(OSError):
                self.app.take_categories(copy.deepcopy(renamed))
        finally:
            self.app.store.save = real
        self.assertIn("ETF", names(self.app.categories_raw)); self.assertNotIn("Fonds", names(self.app.categories_raw))
        self.assertNotIn("Fonds", names(self.app.store.load("state.json").get("categories_raw") or []))
        self.assertTrue(any("ETF" in k for k in mapped()))
        self.assertTrue(self.app.take_categories(copy.deepcopy(renamed)))      # the next read: the same tree from MoneyMoney -- followed now
        self.assertTrue(any("Fonds" in k for k in mapped()) and not any("ETF" in k for k in mapped()), mapped())
        self.assertIn("Fonds", names(self.app.categories_raw)); self.assertIn("Fonds", names(self.app.store.load("state.json")["categories_raw"]))
        self.assertFalse(self.app.take_categories(copy.deepcopy(renamed)))     # (and once followed: unchanged)

    def test_what_is_saved_while_tailscale_or_a_check_takes_its_time_stays(self):
        """Two requests took the settings, then waited -- for Tailscale to fetch a certificate (up to minutes), for the check of
        a package -- and saved what they had taken: a booking held back meanwhile was proposed again. Now they find out
        first and then read, change and save in one go."""
        import service as MA
        import tls_cert
        self.login(); self.run_and_wait()
        held = lambda: [x["key"] for x in self.app.config.get("not_book") or []]

        def certificate(cfg, data_dir):                  # while Tailscale fetches the certificate: a booking is held back
            MA.hold_back_bookings(self.app, ["erfunden|#kontor-z-2026-09"])
            ui = dict(cfg.get("ui") or {}, tls_cert="/erfunden/tls/mac.example.ts.net.crt", tls_key="/erfunden/tls/mac.example.ts.net.key")
            return {"ui": ui, "ip": "100.101.102.103", "url": "", "name": "mac.example.ts.net", "valid_until": None}
        with mock.patch.object(tls_cert, "setup", certificate):
            code, r = self.call("/api/remote", {"action": "enable"})
        self.assertEqual((code, r["ok"]), (200, True), r)
        ui = self.app.config["ui"]
        self.assertEqual((ui["bind"], ui["tls_cert"]), ("100.101.102.103", "/erfunden/tls/mac.example.ts.net.crt"))
        self.assertEqual(held(), ["erfunden|#kontor-z-2026-09"])
        self.assertEqual([x["key"] for x in self.app.store.load("config.json")["not_book"]], ["erfunden|#kontor-z-2026-09"])
        self.assertEqual(self.call("/api/remote", {"action": "disable"})[0], 200)
        self.assertEqual((self.app.config["ui"]["bind"], held()), ("127.0.0.1", ["erfunden|#kontor-z-2026-09"]))
        # a settings package: checked first, then taken into the settings as they are then
        real, once = MA.check_config, []

        def check(ledger, cats, merged):
            if not once:
                once.append(1)
                MA.hold_back_bookings(self.app, ["erfunden|#kontor-z-2026-10"])
                page = copy.deepcopy(self.app.config); page["ui"]["theme"] = "dark"; self.app.save_config(page)       # (another window saves)
            return real(ledger, cats, merged)
        pkg = {"kontor_package": 1, "name": "Vorlage", "config": {"schedule": {"interval_minutes": 55}}}
        with mock.patch.object(MA, "check_config", check):
            code, r = self.call("/api/package/import", {"package": pkg, "anyway": True})
        self.assertEqual((code, r["ok"], len(once)), (200, True, 1), r)
        self.assertEqual(self.app.config["schedule"]["interval_minutes"], 55)
        self.assertEqual((held(), self.app.config["ui"].get("theme")), (["erfunden|#kontor-z-2026-09", "erfunden|#kontor-z-2026-10"], "dark"))

    def test_an_approval_holds_only_real_numbers(self):
        """"Book selected": the amount you saw is compared with the one planned now -- "not a number" compares with nothing and
        was let through (booked without the check)."""
        import service as MA
        key = F.uid("priv.dl") + "|#kontor-z-2026-10"
        self.assertEqual(MA.approval({key: {"shown": 12.5, "amount": "100,50"}})[0], {key: {"shown": 12.5, "amount": 100.5}})
        for odd in ({"shown": float("nan")}, {"shown": "nan"}, {"shown": float("inf")}, {"shown": "-inf"}, {"shown": "1e999"}, {"shown": "x"}, {"shown": [1]},
                    {"amount": float("nan")}, {"amount": "nan"}, {"amount": "inf"}, {"amount": 0}, {"amount": 2e9}):
            got, err = MA.approval({key: odd})
            self.assertIsNone(got, odd); self.assertTrue(err, odd)
        self.login()
        code, r = self.call("/api/run", {"dry_run": False, "approval": {key: {"shown": float("nan")}}})       # (sent as NaN, which Python reads)
        self.assertEqual(code, 400, r); self.assertFalse(self.app.running)

    def test_a_new_version_restarts_the_service_only_once_it_is_all_there(self):
        """git writes VERSION before the other files (git pull, install.sh): the service restarts on a new VERSION only once
        the file has lain unchanged for some seconds and git is not at work in the folder -- never on a mix of old and new."""
        import service as MA
        prog = tempfile.mkdtemp(prefix="kontor-prog-")
        self.addCleanup(shutil.rmtree, prog, True)
        ver = os.path.join(prog, "VERSION")
        self.assertFalse(MA.code_settled(prog))                              # no VERSION (yet): not there
        with open(ver, "w") as f:
            f.write("99.0.0\n")
        now = os.path.getmtime(ver)
        self.assertFalse(MA.code_settled(prog, now + 1)); self.assertFalse(MA.code_settled(prog, now + MA.VERSION_SETTLED - 0.1))
        self.assertTrue(MA.code_settled(prog, now + MA.VERSION_SETTLED))
        os.makedirs(os.path.join(prog, ".git")); open(os.path.join(prog, ".git", "index.lock"), "w").close()
        lock = os.path.getmtime(os.path.join(prog, ".git", "index.lock"))
        self.assertFalse(MA.code_settled(prog, lock + 60)); self.assertFalse(MA.code_settled(prog, lock + MA.GIT_LOCK_LEFT - 1))      # git at work there
        # ... a lock that lies there for minutes was left behind by a git that ended: it holds nothing back (else the service
        # never restarted by itself again, without a word) -- said in the log, once
        with self.assertLogs("kontor", level="WARNING") as cm:
            self.assertTrue(MA.code_settled(prog, lock + MA.GIT_LOCK_LEFT)); self.assertTrue(MA.code_settled(prog, lock + 3 * 86400))
        self.assertEqual(len([x for x in cm.output if "index.lock" in x]), 1, cm.output)
        os.remove(os.path.join(prog, ".git", "index.lock"))
        self.assertTrue(MA.code_settled(prog, now + 600))
        # the schedule: it waits with the restart, and restarts once the folder has settled
        restarts = []
        self.app.program_dir, self.app.restart_allowed = prog, True
        with mock.patch.object(MA, "version_on_disk", lambda: "99.0.0"), mock.patch.object(MA, "restart_process", lambda app=None: restarts.append(app)):
            self.assertEqual(self.app.code_changed(), "99.0.0")
            self.assertFalse(self.app.restart_if_code_changed()); self.assertEqual(restarts, [])
            self.assertFalse(self.app.stop.is_set())
            os.utime(ver, (now - 60, now - 60))
            open(os.path.join(prog, ".git", "index.lock"), "w").close()
            self.assertFalse(self.app.restart_if_code_changed())
            os.remove(os.path.join(prog, ".git", "index.lock"))
            # ... and not while categories are being entered in MoneyMoney (a request holds categorize.LOCK): their log is kept
            # part by part, a restart in the middle would leave the last ones there without an entry to take them back by
            writing, done = threading.Event(), threading.Event()

            def entering():
                with categorize.LOCK:
                    writing.set(); done.wait(20)
            t = threading.Thread(target=entering); t.start(); writing.wait(20)
            try:
                self.assertFalse(self.app.restart_if_code_changed()); self.assertEqual(restarts, []); self.assertFalse(self.app.stop.is_set())
            finally:
                done.set(); t.join(20)
            self.assertTrue(self.app.restart_if_code_changed()); self.assertEqual(restarts, [self.app])
            self.assertTrue(categorize.LOCK.acquire(blocking=False)); categorize.LOCK.release()      # (the stand-in came back: given free again)
        self.app.stop.clear(); self.app.restart_allowed = False

    def test_a_restart_asked_for_ends_the_assistants_model(self):
        """A new port or another Python: the service restarts with its app handed on (restart_process ends the model first) --
        before, the model ran on until after the next sign-in."""
        import service as MA
        made = []

        class Timer:
            def __init__(self, seconds, fn, args=()):
                made.append((seconds, fn, tuple(args)))

            def start(self):
                pass
        with mock.patch.object(MA.threading, "Timer", Timer):
            self.app.request_restart()                                        # (a test server: never restarts)
            self.assertEqual(made, [])
            self.app.restart_allowed = True
            try:
                self.app.request_restart("another Python")
            finally:
                self.app.restart_allowed = False
        self.assertEqual(made, [(1.5, MA.restart_process, (self.app,))])

    def test_names_kontor_gives_follow_the_language(self):
        """A property or a calculation without a name gets one in the language set (it was German in the English interface)."""
        self.login()
        self.assertEqual(self.call("/api/language", {"language": "en"})[0], 200)
        try:
            self.assertEqual(self.call("/api/properties/template")[1]["inputs"]["name"], "New property")
            code, r = self.call("/api/properties", {"action": "create"})
            self.assertEqual((code, r["property"]["name"]), (200, "New property"))
            code, tpl = self.call("/api/properties/template")
            code, r = self.call("/api/properties", {"action": "calc_save", "id": r["property"]["id"], "calc": {"inputs": tpl["inputs"]}})
            self.assertEqual((code, r["property"]["calcs"][0]["name"]), (200, "Calculation 1"))
            code, r = self.call("/api/language", {"language": "fr"})
            self.assertEqual(code, 400); self.assertIn("language", r["error"]); self.assertTrue(r["error"].startswith("Invalid request"))
            code, r = self.call("/api/categories/areas", {})
            self.assertEqual(code, 400); self.assertTrue(r["error"].startswith("Invalid request"), r)
        finally:
            self.call("/api/language", {"language": "de"})


class DemoTests(_AppBase):
    """The demo (DemoApp): opened with the real Kontor's sign-in (password or Touch ID); made-up data in a folder of its own;
    never the real Kontor's data, sessions, conversations, memory or files; only the requests it may answer; locked like the
    real one it stays, until it has had no session for DEMO_IDLE."""

    PW = "sehr-geheimes-passwort"

    def _files(self, d):
        return {os.path.relpath(os.path.join(r, n), d): os.stat(os.path.join(r, n)).st_mtime_ns for r, _, ns in os.walk(d) for n in ns}

    def _demo(self):
        code, r = self.call("/api/login", {"password": self.PW, "demo": True})
        self.assertEqual(code, 200, r)
        self.assertTrue(r["demo"])
        self.csrf = r["csrf"]
        return self.app.demo_box.app

    def test_only_with_the_sign_in(self):
        self.login(); self.call("/api/lock", {}); self.csrf = None
        self.assertEqual(self.call("/api/login", {"demo": True})[0], 401)                      # no way in without the password
        self.assertEqual(self.call("/api/login", {"password": "falsch-falsch", "demo": True})[0], 401)
        self.assertIsNone(self.app.demo_box.app)
        self.assertEqual(len(self.app.sessions._fails.get("127.0.0.1", [])), 2)                # counted like any failed sign-in
        self.assertEqual(self.call("/api/demo", {})[0], 401)                                    # (no other way: not signed in)
        d = self._demo()
        self.assertTrue(self.call("/api/session")[1]["demo"])
        self.assertFalse(self.app.sessions.active())                                           # no session of the real Kontor came from it
        self.call("/api/lock", {}); self.csrf = None
        self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 200)                # the real Kontor: as always
        self.assertEqual(self.call("/api/login", {"password": self.PW, "demo": True})[0], 409)  # the demo not over a session of yours here
        self.app.demo_box.end(d)

    def test_made_up_world_never_the_real_one(self):
        self.login()
        self.run_and_wait()
        real_ids = {k["uuid"] for k in self.app.dataset()["accounts"]}
        self.call("/api/lock", {}); self.csrf = None
        before = {k: v for k, v in self._files(self.dir).items() if not k.startswith("key")}
        d = self._demo()
        code, s = self.call("/api/session")
        self.assertTrue(s["signed_in"] and s["demo"]); self.assertFalse(s["setup_needed"] or s["offline_copy"])
        code, body, head = self.call("/api/dataset", raw=True)
        ds = json.loads(body)
        self.assertEqual(head.get("X-Kontor-Demo"), "1")                         # the iPhone's offline copy keeps none of it
        self.assertTrue(ds["areas"] and not ds["accounts_new"])
        self.assertEqual(sorted(ds["area_names"].values()), ["Muster UG", "Parkweg GbR", "Privat"])
        self.assertFalse({k["uuid"] for k in ds["accounts"]} & real_ids)
        ums = self.call("/api/transactions?limit=5000")[1]["transactions"]
        names = {t["name"] for t in ums}
        self.assertIn("Nordwerk AG", names); self.assertNotIn("Arbeitgeber", names)        # the demo's salary, not the test world's
        self.assertTrue(all(t["date"] <= TODAY.isoformat() for t in ums))
        area_id = {v: k for k, v in ds["area_names"].items()}
        months = lambda area: len({t["date"][:7] for t in ums if t.get("entity") == area_id[area]})
        self.assertGreaterEqual(months("Privat"), 48); self.assertTrue(24 <= months("Muster UG") <= 25)      # four years private, two of the company
        st = self.call("/api/status")[1]
        self.assertTrue(st["demo"] and st["moneymoney"]["running"]); self.assertEqual((st["storage"]["folder"], st["receipts"]["folder"]), ("", ""))
        self.assertFalse(d.data_dir.startswith(self.dir)); self.assertTrue(d.store.encrypted)
        # ... nor do its settings or the list of receipts say where its folder lies on this Mac
        shown = self.call("/api/config")[1]
        self.assertEqual((shown["receipts"]["folder"], self.call("/api/receipts?files=1")[1]["folder"]), ("", ""))
        self.assertNotIn(os.path.basename(d.data_dir), json.dumps(shown) + json.dumps(st))
        # it works: a sync, a category, a receipt -- all in its own folder and its own world, nothing in MoneyMoney
        was, mm_writes = d.last_run_at, len(MockBridge.instances)
        self.assertEqual(self.call("/api/run", {"dry_run": False, "force": True})[0], 202)
        for _ in range(400):
            if not d.running and d.last_run_at != was:
                break
            time.sleep(0.05)
        tid = next(t["id"] for t in ums if t["name"] == "Baumarkt")
        code, r = self.call("/api/categories/assign", {"ids": [tid], "category": "Lebenshaltung\\Haushalt"})
        self.assertEqual(code, 200, r)
        self.assertEqual(next(x for x in d.world.txs if x["id"] == tid)["categoryPath"], "Lebenshaltung\\Haushalt")
        self.assertEqual(len(MockBridge.instances), mm_writes)                  # MoneyMoney not even asked
        code, r = self.call("/api/receipts/upload", {"content": base64.b64encode(b"%PDF-1.4 demo").decode(), "file_name": "Beleg.pdf", "tx_id": tid})
        self.assertEqual(code, 200, r)
        self.assertTrue(any(f.endswith(".pdf") for f in self._files(d.data_dir)))
        # settings it keeps: where receipts lie, access, the assistant -- whatever a page sends
        cfg = self.call("/api/config")[1]
        cfg["receipts"] = {"folder": self.dir}; cfg["ui"]["remote_read_only"] = False; cfg["assistant"] = {"enabled": False}
        cfg["areas"][0]["name"] = "Haushalt"
        cfg["real_estate"][0]["documents"] = [{"id": "d1", "title": "x", "path": "/etc/hosts", "kind": "", "added": ""}]      # a file of this Mac linked: never in the demo
        code, r = self.call("/api/config", {"config": cfg})
        self.assertEqual(code, 200, r)
        self.assertEqual(d.config["areas"][0]["name"], "Haushalt")
        self.assertEqual([im.get("documents") for im in d.config["real_estate"]], [[]]); self.assertEqual(r["config"]["receipts"]["folder"], "")
        self.assertTrue(d.config["receipts"]["folder"].startswith(d.data_dir))
        self.assertNotEqual(d.config["ui"].get("remote_read_only"), False)
        # ... and its pages save as they are drawn: Einstellungen -> Belege shows no folder of the demo (the field then holds the
        # usual one) and sends that -- taken for "changed meanwhile" before, with every save there, whatever was changed
        drawn = self.call("/api/config")[1]
        self.assertEqual(drawn["receipts"]["folder"], "")
        page = copy.deepcopy(drawn)
        page["receipts"] = dict(page["receipts"], folder="~/Documents/Kontor-Belege", subfolder="{year}/{month}", folder_confirmed=True)
        page["ui"] = dict(page["ui"], theme="dark", port=9999); page["schedule"]["interval_minutes"] = 50
        code, r = self.call("/api/config", {"config": page, "seen": drawn}, method="PUT")
        self.assertEqual((code, r.get("stale")), (200, None), r)
        self.assertEqual(d.config["schedule"]["interval_minutes"], 50)          # what the demo lets a page change: taken
        self.assertTrue(d.config["receipts"]["folder"].startswith(d.data_dir)); self.assertNotEqual(d.config["receipts"].get("subfolder"), "{year}/{month}")
        self.assertNotEqual(d.config["ui"].get("port"), 9999)                   # (what it keeps: as at its start, whatever was sent)
        self.assertEqual({k: v for k, v in self._files(self.dir).items() if not k.startswith("key")}, before)     # the real folder: nothing changed
        self.assertNotEqual(self.app.config["areas"][0]["name"], "Haushalt")
        # locked like the real one: it stays, and opens again as it was
        code, r = self.call("/api/lock", {})
        self.assertEqual(code, 200)
        self.assertFalse(self.call("/api/session")[1]["signed_in"])
        self.assertIs(self.app.demo_box.app, d); self.assertTrue(os.path.exists(d.data_dir))
        self.assertIs(self._demo(), d)
        self.assertEqual(self.call("/api/config")[1]["areas"][0]["name"], "Haushalt")
        # ended: gone, folder and all; the real Kontor's sign-in as before
        self.call("/api/lock", {}); self.csrf = None
        folder = d.data_dir
        self.app.demo_box.end()
        self.assertIsNone(self.app.demo_box.app); self.assertFalse(os.path.exists(folder))
        code, r = self.call("/api/login", {"password": self.PW})
        self.assertEqual(code, 200); self.csrf = r["csrf"]
        self.assertEqual({k["uuid"] for k in self.call("/api/dataset")[1]["accounts"]}, real_ids)

    def test_only_its_own_requests(self):
        self.login(); self.call("/api/lock", {}); self.csrf = None
        d = self._demo()
        for path in ("/api/log", "/api/offline/verifier", "/api/update/status", "/api/remote", "/api/diagnostics", "/api/timemachine",
                     "/api/remote/acl", "/api/history/mm-status", "/api/assistant/memory"):
            self.assertEqual(self.call(path), (403, {"error": "In der Demo nicht verfügbar."}), path)
        for path in ("/api/password", "/api/uninstall", "/api/reset", "/api/backup", "/api/backup/restore", "/api/key/renew", "/api/setup",
                     "/api/login", "/api/touchid", "/api/touchid/switch", "/api/update/install", "/api/remote", "/api/file/open", "/api/receipts/link",
                     "/api/receipts/open", "/api/receipts/export", "/api/package/import", "/api/securities/lookup", "/api/language",
                     "/api/assistant/settings", "/api/assistant/model/download", "/api/assistant/web", "/api/assistant/server", "/api/mac-app/open"):
            self.assertEqual(self.call(path, {"password": self.PW, "new": "x" * 12})[0], 403, path)
        code, r = self.call("/api/properties", {"action": "doc_add", "id": "im1", "path": os.path.join(self.dir, "config.json.enc")})
        self.assertEqual(code, 403)                                              # no file of this Mac linked (nor asked whether it exists)
        self.assertEqual(self.call("/api/history/mm-import", {})[0], 403)
        for m in ("uninstall", "uninstall_key", "historie_einlesen", "securities_lookup"):        # and behind the lists: refused anyway
            with self.assertRaises(ValueError):
                getattr(d, m)()
        self.assertFalse(self.app.sessions.active())

    def test_beside_the_real_kontor(self):
        """A sync of the real Kontor running: the demo waits for it (its rules booked all the same); MoneyMoney's default category
        stays the real one's; sessions at most DEMO_SESSIONS."""
        import categorize
        import core as C
        import service as MA
        self.login(); self.call("/api/lock", {}); self.csrf = None
        import mm_categories
        cats = [dict(c, default=c["name"] == "Umbuchung") for c in mm_categories.with_paths(MockBridge().export_categories())]     # a default category of another name
        self.app.categories_raw = cats
        self.assertEqual(categorize.STANDARD, {"Umbuchung"})
        C.RUN_LOCK.acquire()
        threading.Timer(1.0, C.RUN_LOCK.release).start()
        d = self._demo()
        self.assertTrue(MA.kontor_bookings(d.ledger))                           # the demo's rules booked once the real sync was done
        self.assertEqual(categorize.STANDARD, {"Umbuchung"})
        self.assertEqual(next(c["name"] for c in d.categories_raw if c.get("default")), "Umbuchung")
        with mock.patch.object(MA, "DEMO_SESSIONS", 3):
            for _ in range(2):
                self.jar.clear()
                self._demo()                                                     # another browser: a session of its own in the same demo
                self.assertIs(self.app.demo_box.app, d)
            self.jar.clear()
            self.assertEqual(self.call("/api/login", {"password": self.PW, "demo": True})[0], 429)
        self.app.demo_box.end()
        self.app.categories_raw = mm_categories.with_paths(MockBridge().export_categories())

    def test_sign_in_after_a_restart(self):
        """After a restart nobody has signed in yet (the data key not in memory): the sign-in to the demo opens the real
        Kontor's data key like any sign-in -- its settings, not its data, are what the demo takes (the assistant's)."""
        self.login(); self.call("/api/lock", {}); self.csrf = None
        from storage import Store
        real_store, self.app.store = self.app.store, Store.closed(self.dir)
        try:
            d = self._demo()
            self.assertTrue(self.app.store.is_open)
            self.assertTrue(self.call("/api/dataset")[1]["areas"])
            self.assertIsNotNone(d.assistant.peer)
            self.call("/api/lock", {})
        finally:
            self.app.demo_box.end()
            self.app.store = real_store

    def test_touch_id_and_ends_with_the_password(self):
        """Touch ID opens the demo like the real Kontor; a new password or a reset ends it (it was opened with the old one)."""
        import auth
        self.login()
        cfg = copy.deepcopy(self.app.config); cfg["ui"]["touchid"] = True; self.app.save_config(cfg)
        self.call("/api/lock", {}); self.csrf = None
        with mock.patch.object(auth, "touchid_available", return_value=True), mock.patch.object(auth, "touchid_verify", return_value=False):
            self.assertEqual(self.call("/api/touchid", {"demo": True})[0], 401)
            self.assertIsNone(self.app.demo_box.app)
        with mock.patch.object(auth, "touchid_available", return_value=True), mock.patch.object(auth, "touchid_verify", return_value=True):
            code, r = self.call("/api/touchid", {"demo": True})
        self.assertEqual(code, 200, r); self.assertTrue(r["demo"])
        demo_jar = list(self.jar)
        self.assertTrue(self.call("/api/session")[1].get("demo"))
        # another browser: the real Kontor, a new password -- the demo's sessions end with it
        self.jar.clear(); self.csrf = None
        code, r = self.call("/api/login", {"password": self.PW}); self.csrf = r["csrf"]
        code, r = self.call("/api/password", {"old": self.PW, "new": "ein-neues-langes-passwort"})
        self.assertEqual(code, 200, r)
        self.assertIsNone(self.app.demo_box.app)
        self.jar.clear()
        for c in demo_jar:
            self.jar.set_cookie(c)
        self.assertFalse(self.call("/api/session")[1]["signed_in"])
        # opened again with the new one; a reset ends it as well
        self.jar.clear(); self.csrf = None
        self.assertEqual(self.call("/api/login", {"password": "ein-neues-langes-passwort", "demo": True})[0], 200)
        self.jar.clear(); self.csrf = None
        code, r = self.call("/api/login", {"password": "ein-neues-langes-passwort"}); self.csrf = r["csrf"]
        self.assertEqual(self.call("/api/reset", {"password": "ein-neues-langes-passwort"})[0], 200)
        self.assertIsNone(self.app.demo_box.app)

    def test_follows_the_real_settings(self):
        """Rights of the assistant and "from elsewhere only look" as set in the real Kontor -- also changed while the demo lives;
        a lookup on the internet from the demo goes into the real Kontor's log too (it left this Mac)."""
        import service as MA
        self.login()
        cfg = copy.deepcopy(self.app.config); cfg["assistant"] = dict(cfg.get("assistant") or {}, rights={"remote": True, "internet": True})
        self.app.config = MA.merged_config(cfg)
        self.call("/api/lock", {}); self.csrf = None
        d = self._demo()
        self.assertTrue(MA.assistant_mod.settings(d.config)["rights"]["remote"])
        cfg = copy.deepcopy(self.app.config); cfg["assistant"]["rights"]["remote"] = False; cfg["ui"]["remote_read_only"] = False
        self.app.config = MA.merged_config(cfg)
        d.follow_real()                                                          # (what the watch does every half minute)
        self.assertFalse(MA.assistant_mod.settings(d.config)["rights"]["remote"]); self.assertFalse(d.remote_readonly())
        self.assertTrue(d.assistant.settings()["rights"]["internet"])
        d.assistant._log_web({"what": "search", "query": "Leitzins Eurozone", "source": "ecb", "tier": 1}, "erfundener Grund", "c1", "done")
        real = [c for c in self.app.store.load(MA.assistant_mod.CHANGES_FILE, []) if c.get("kind") == "web"]
        self.assertEqual([(c["title"], c["demo"], c["chat"]) for c in real], [("Leitzins Eurozone", True, "")])
        self.assertTrue(real[0]["sub"].startswith("Demo"))
        self.assertEqual([c["title"] for c in d.store.load(MA.assistant_mod.CHANGES_FILE, []) if c.get("kind") == "web"], ["Leitzins Eurozone"])
        self.app.demo_box.end()

    def test_ends_without_a_session_for_hours(self):
        import service as MA
        self.login(); self.call("/api/lock", {}); self.csrf = None
        d = self._demo()
        first, box = d.data_dir, self.app.demo_box
        tok = next(c.value for c in self.jar if c.name == "kontor_session")
        d.sessions._s[tok]["last"] -= 3600                                       # locked after the minutes set
        self.assertEqual(self.call("/api/status")[0], 401)                       # the real Kontor answers: not signed in
        box.end(d, idle=True)                                                    # (what the watch does every 30 s) ...
        self.assertIs(box.app, d)                                                # ... it stays a while
        box.idle_since -= MA.DEMO_IDLE + 1
        box.end(d, idle=True)
        self.assertIsNone(box.app); self.assertFalse(os.path.exists(first))
        d2 = self._demo()
        self.assertIsNot(d2, d); self.assertNotEqual(d2.data_dir, first)         # a new world
        box.idle_since = time.time() - MA.DEMO_IDLE - 1
        box.end(d2, idle=True)                                                   # a session still valid: it stays
        self.assertIs(box.app, d2); self.assertIsNone(box.idle_since)
        box.end()
        self.assertFalse(os.path.exists(d2.data_dir))
        old, fresh = tempfile.mkdtemp(prefix="kontor-demo-"), tempfile.mkdtemp(prefix="kontor-demo-")      # left behind by a stopped service ...
        os.utime(old, (time.time() - 3600, time.time() - 3600))
        self.assertGreaterEqual(MA.remove_stale_demos(), 1)                      # ... gone at the next start; one running beside stays
        self.assertFalse(os.path.exists(old)); self.assertTrue(os.path.exists(fresh))
        shutil.rmtree(fresh)

    def test_nothing_about_this_mac_or_the_assistants_setup(self):
        """The demo's pages get what its panel needs -- is the assistant on and ready, its rights, dictating --
        and nothing about this Mac (memory, disk, llama.cpp, the models there are, what is newer), the model set up or the
        websites trusted in the real Kontor. Its settings take nothing that reaches beyond the demo: no port is even tried."""
        import service as MA
        import test_assistant as TA
        TA.install(self.app)
        real = self.app.assistant
        real.set({"web_trusted": {"hosts": ["erfunden-vertraut.example"]}, "idle_minutes": 77})
        self.login(); self.call("/api/lock", {}); self.csrf = None
        d = self._demo()
        code, st = self.call("/api/assistant/status")
        self.assertEqual(code, 200)
        self.assertEqual(sorted(st), ["busy", "dictation", "job", "local", "question_limit", "ready", "server", "settings", "speech_early", "tools"])
        self.assertEqual(sorted(st["settings"]), sorted(MA.assistant_mod.DEMO_SETTINGS)); self.assertEqual(sorted(st["server"]), ["state", "tps"])
        self.assertTrue(st["ready"] and st["settings"]["enabled"]); self.assertEqual(st["settings"]["rights"], real.settings()["rights"])
        full = real.status(True)
        self.assertTrue(full["platform"]["ram"] and full["models"] and full["web"] and full["folder"])      # (the real Kontor's page gets all of it)
        code, cfg = self.call("/api/config")
        self.assertEqual(code, 200); self.assertNotIn("assistant", cfg); self.assertTrue(cfg["areas"])
        said = json.dumps([st, cfg, self.call("/api/status")[1]], ensure_ascii=False)
        for word in ("erfunden-vertraut", "web_trusted", "qwen3.6-35b-a3b", "disk_free", "idle_minutes", "sandbox", self.dir, os.path.basename(self.dir)):
            self.assertNotIn(word, said, word)
        self.assertTrue(MA.assistant_mod.settings(d.config)["enabled"])                # (inside, the demo's assistant follows the real settings)
        # a page of the demo sends settings: port, address, certificate, access -- nothing is taken, nothing tried
        port = d.config["ui"].get("port")
        with mock.patch.object(MA, "port_free", side_effect=AssertionError("the demo asked whether a port of this Mac is free")):
            for ui in ({"port": self.port}, {"port": 45678}, {"bind": "100.101.102.103", "tls_cert": "/x.crt", "tls_key": "/x.key"}, {"bind": "0.0.0.0"},
                       {"remote_read_only": False, "touchid": True, "lock_minutes": 100000, "offline_copy": True}):
                code, r = self.call("/api/config", {"config": dict(cfg, ui=dict(cfg["ui"], **ui), assistant={"enabled": False, "web_trusted": {"hosts": ["x.example"]}})})
                self.assertEqual(code, 200, (ui, r)); self.assertFalse(r["restart"]); self.assertNotIn("assistant", r["config"])
                self.assertEqual(d.config["ui"], cfg["ui"], ui); self.assertEqual(d.config["ui"].get("port"), port)
        self.assertEqual(real.settings()["web_trusted"]["hosts"], ["erfunden-vertraut.example"])
        code, r = self.call("/api/categories/areas", {"without": []})                  # (another answer that carries the settings)
        self.assertEqual(code, 200, r); self.assertNotIn("assistant", r["config"])
        self.call("/api/lock", {})
        self.app.demo_box.end()
        real.stop_all()

    def test_no_helper_at_the_mac(self):
        """A PDF or a picture given in the demo's chat: not read there -- the helper for text recognition is neither built nor
        started for the demo (said in a short message); an Excel table (read by Kontor itself) goes as before."""
        import service as MA
        import test_assistant as TA
        TA.install(self.app)
        self.login(); self.call("/api/lock", {}); self.csrf = None
        d = self._demo()
        b64 = lambda raw: base64.b64encode(raw).decode()
        started = []
        with mock.patch.object(MA.receipt_text, "_helper", side_effect=lambda *a, **k: started.append("helper")), \
                mock.patch.object(MA.receipt_text, "text_of", side_effect=lambda *a, **k: started.append("text")), \
                mock.patch.object(MA.receipt_text, "layout_of", side_effect=lambda *a, **k: started.append("layout")):
            for name in ("Rechnung.pdf", "Foto.png", "Scan.JPG", "Bild.heic"):
                code, r = self.call("/api/assistant/attach", {"name": name, "content": b64(b"%PDF-1.4 erfunden")})
                self.assertEqual((code, r), (400, {"error": "In der Demo liest der Assistent keine PDFs und Bilder – Excel-Tabellen gehen."}), name)
            code, r = self.call("/api/assistant/attach", {"name": "Tabelle.xlsx", "content": b64(b"PK erfunden")})
            self.assertEqual(code, 200, r)
            for hook in ("receipt_text", "receipt_layout"):                    # and behind the page: refused anyway
                with self.assertRaises(MA.receipt_text.TextUnavailable):
                    d.assistant.hooks[hook](b"%PDF-1.4 erfunden")
            f = {"id": "b1", "name": "Rechnung.pdf", "data": b"%PDF-1.4", "conv": "c", "type": "PDF"}
            self.assertEqual(d.assistant._receipt_read(f)["how"], "none"); self.assertIn("unreadable", d.assistant._table(dict(f)))
            self.assertEqual(started, [])
            self.app.assistant.hooks["receipt_text"](b"%PDF-1.4 erfunden")     # (the real Kontor's assistant does read it)
            self.assertEqual(started, ["text"])
        self.call("/api/lock", {})
        self.app.demo_box.end()
        self.app.assistant.stop_all()

    def test_asks_claude_with_the_real_kontors_key(self):
        """A question to Claude from the demo: asked on a card there too, with the key, model, day's limit and count of the real
        Kontor (the demo's pages are told none of it, its settings set none of it); the request is in the real Kontor's log as
        well -- it left this Mac -- marked as the demo's, with the figures of the answer only."""
        import service as MA
        import test_assistant as TA
        import test_web as TW
        W = MA.assistant_mod.web_search
        TA.install(self.app, rights={"internet": True})
        real = self.app.assistant
        real.set_web({"claude_key": TW.CKEY}); real.set({"claude": {"model": "claude-sonnet-5-5", "per_day": 2}})
        self.login(); self.call("/api/lock", {}); self.csrf = None
        d = self._demo()
        fake = TW.FakeWeb({TW.CLAUDE: TW.claude_says(model="claude-sonnet-5-5")})
        d.assistant.web_fetch = fake
        self.assertIs(d.assistant._web_store(), self.app.store)
        self.assertTrue(d.assistant._claude())                                   # named to the demo's model like to the real one's
        q = "Wie hoch ist der Leitzins der EZB aktuell und wann wurde er zuletzt geändert?"
        code, r = self.call("/api/assistant/ask", {"question": "call web_search %s" % json.dumps({"searches": [{"source": "claude", "query": q}], "reason": "Stand"})})
        self.assertEqual(code, 200, r)
        evs = TA.events(d.assistant, r["job"], until="web")
        card = next(e for e in evs if e["type"] == "web")
        it, = card["items"]
        self.assertEqual((card["state"], it["source"], it["model"], it["key"], json.loads(it["sent"])["model"]), ("ask", "claude", "Claude Sonnet 5.5", True, "claude-sonnet-5-5"))
        self.assertEqual(fake.calls, [])
        code, ok = self.call("/api/assistant/confirm", {"job": r["job"], "id": card["id"], "ok": True, "ids": [it["id"]]})
        self.assertEqual(code, 200, ok)
        evs = TA.events(d.assistant, r["job"])
        self.assertEqual([(e["state"], e.get("count")) for e in evs if e["type"] == "web_item" and e["state"] != "run"], [("done", 2)])
        req, = fake.calls
        self.assertEqual((req["url"], req["body"], req["key"]), (TW.CLAUDE, it["sent"], TW.CKEY))
        self.assertEqual(W.claude_status(self.app.store, real.settings()["claude"])["claude_used"], 1)        # counted in the real Kontor
        self.assertNotIn("claude_days", d.store.load(W.WEB_FILE, {}) or {})
        mine, = [c for c in d.store.load(MA.assistant_mod.CHANGES_FILE, []) if c.get("kind") == "web"]
        theirs, = [c for c in self.app.store.load(MA.assistant_mod.CHANGES_FILE, []) if c.get("kind") == "web"]
        self.assertEqual((mine["title"], mine["usage"], mine["state"]), (q, {"in": 6049, "out": 931, "searches": 1}, "fetched"))
        self.assertEqual((theirs["title"], theirs["usage"], theirs["state"], theirs["demo"], theirs["chat"]), (q, mine["usage"], "fetched", True, ""))
        self.assertTrue(theirs["sub"].startswith("Demo · Claude (Anthropic) · Claude Sonnet 5.5"))
        # the day's limit is the real Kontor's: the second goes, the third is told -- no card
        for n, card_there in ((2, True), (2, False)):
            code, r = self.call("/api/assistant/ask", {"question": "call web_search %s" % json.dumps({"searches": [{"source": "claude", "query": q + " Und davor?"}]}), "conversation": ""})
            self.assertEqual(code, 200, r)
            evs = TA.events(d.assistant, r["job"], until="web")
            cards = [e for e in evs if e["type"] == "web"]
            self.assertEqual(bool(cards), card_there)
            if cards:
                self.call("/api/assistant/confirm", {"job": r["job"], "id": cards[0]["id"], "ok": True, "ids": [x["id"] for x in cards[0]["items"]]})
                TA.events(d.assistant, r["job"])
            self.assertEqual((W.claude_status(self.app.store, real.settings()["claude"])["claude_used"], len(fake.calls)), (n, n))
        # the demo's pages: nothing of the key, the model or the limit -- and no way to set them
        code, st = self.call("/api/assistant/status")
        said = json.dumps([st, self.call("/api/config")[1], self.call("/api/assistant/changes")[1], self.call("/api/assistant/chats")[1]], ensure_ascii=False)
        self.assertNotIn("web", st); self.assertNotIn("claude", st["settings"])
        for word in (TW.CKEY, TW.CKEY[-12:], "claude_key", "per_day"):
            self.assertNotIn(word, said, word)
        for path, body in (("/api/assistant/web", {"claude_key": ""}), ("/api/assistant/settings", {"claude": {"per_day": 200}})):
            self.assertIn(self.call(path, body)[0], (403, 404), path)
        self.assertEqual((W.claude_key(self.app.store), real.settings()["claude"]), (TW.CKEY, {"model": "claude-sonnet-5-5", "per_day": 2}))
        for root, _dirs, files in os.walk(d.data_dir):                           # the demo's own folder never holds the key
            for name in files:
                with open(os.path.join(root, name), "rb") as f:
                    self.assertNotIn(TW.CKEY.encode(), f.read(), name)
        self.call("/api/lock", {})
        self.app.demo_box.end()
        real.stop_all()

    def test_assistant_shares_only_the_model(self):
        import test_assistant as TA
        TA.install(self.app)
        real = self.app.assistant
        r = real.ask({"question": "Erfundene geheime Frage"}); TA.events(real, r["job"])
        self.assertEqual(len(real.chats()), 1)
        real.memory.add("Mein Hund heißt Erfundinand", how="manual", by="settings")          # the real Kontor's memory
        self.login(); self.call("/api/lock", {}); self.csrf = None
        d = self._demo()
        code, st = self.call("/api/assistant/status")
        self.assertEqual(code, 200); self.assertTrue(st["ready"]); self.assertNotIn("folder", st); self.assertNotIn("web", st)
        self.assertEqual(st["settings"]["rights"], real.settings()["rights"])    # its rights are the real ones -- the internet too ...
        self.assertIs(d.assistant._web_store(), self.app.store)                  # ... with the real Kontor's Tavily key and count
        self.assertEqual(self.call("/api/assistant/chats")[1]["chats"], [])      # the real conversations: not there
        with open(os.path.join(os.path.dirname(real.ai.runtime()["path"]), "record"), "w"):
            pass
        real.stop_all()                                                         # the model not running: the demo starts it, as set for the real Kontor
        code, r = self.call("/api/assistant/ask", {"question": "Hallo Demo"})
        self.assertEqual(code, 200, r)
        TA.events(d.assistant, r["job"])
        with open(os.path.join(os.path.dirname(real.ai.runtime()["path"]), "request.json")) as f:
            sent = f.read()
        self.assertNotIn("geheime", sent); self.assertNotIn("Erfundinand", sent)       # nothing of the real conversation or memory reached the model
        self.assertEqual(d.assistant.memory.active(), [])
        self.assertEqual(self.call("/api/assistant/memory")[0], 403)
        code, r = self.call("/api/assistant/ask", {"question": "Merk dir: Demo-Kuchen schmeckt"})      # noted in the demo's own memory only
        self.assertEqual(code, 200, r)
        TA.events(d.assistant, r["job"])
        self.assertEqual([n["text"] for n in d.assistant.memory.active()], ["Demo-Kuchen schmeckt"])
        self.assertEqual([n["text"] for n in real.memory.active()], ["Mein Hund heißt Erfundinand"])
        self.assertIs(d.assistant.ai, real.ai)                                  # the same model, not a second one in memory
        self.assertEqual(sorted(c["title"] for c in self.call("/api/assistant/chats")[1]["chats"]), ["Hallo Demo", "Merk dir: Demo-Kuchen schmeckt"])      # its own conversations only
        self.assertEqual([c["title"] for c in real.chats()], ["Erfundene geheime Frage"])
        self.call("/api/lock", {})
        self.app.demo_box.end()
        self.assertEqual(real.ai.state, "ready")                                # the demo's end leaves the model running
        r = real.ask({"question": "Und jetzt echt"}); TA.events(real, r["job"])
        with open(os.path.join(os.path.dirname(real.ai.runtime()["path"]), "request.json")) as f:
            self.assertIn("Erfundinand", f.read())                              # (the real Kontor's questions do carry its memory)
        real.stop_all()


class TouchIdDemoSwitchTests(_AppBase):
    """The sign-in page switches between your data and the demo while the Touch ID window is open (/api/touchid/switch): what
    switched while a window is open (or just confirmed): nothing signs in, the page asks anew for what it wants now. Chosen the
    demo: never a session of the real Kontor, also when the old window is confirmed after all (it did not close); switched back:
    never the demo. The window says which; only at this Mac, only the request running; one request at a time."""

    PW = "sehr-geheimes-passwort"

    def setUp(self):
        super().setUp()
        import auth
        self.login()
        cfg = copy.deepcopy(self.app.config); cfg["ui"]["touchid"] = True; self.app.save_config(cfg)
        self.call("/api/lock", {}); self.csrf = None
        self.windows, self.cond, self.closes = [], threading.Condition(), True
        for p in (mock.patch.object(auth, "touchid_available", return_value=True), mock.patch.object(auth, "touchid_verify", self.verify),
                  mock.patch.object(auth, "touchid_close", self.close)):
            p.start(); self.addCleanup(p.stop)

    def tearDown(self):
        for w in self.windows:
            w["go"].set()
        if self.app._demo_box is not None:
            self.app.demo_box.end()
        super().tearDown()

    def verify(self, reason="", tid=""):
        """The macOS window (made up): open until the test confirms it -- or it closes."""
        w = {"reason": reason, "tid": tid, "go": threading.Event(), "ok": False}
        with self.cond:
            self.windows.append(w); self.cond.notify_all()
        w["go"].wait(60)
        return w["ok"]

    def close(self, tid):
        """auth.touchid_close: the window ends without an answer (closes False: it does not -- an older helper, a race)."""
        for w in self.windows:
            if w["tid"] == tid and not w["go"].is_set() and self.closes:
                w["go"].set()
                return True
        return False

    def window(self, n):
        with self.cond:
            self.assertTrue(self.cond.wait_for(lambda: len(self.windows) >= n, 15))
        return self.windows[n - 1]

    def ask(self, body):
        res = {}
        th = threading.Thread(target=lambda: res.update(r=self.call("/api/touchid", body)))
        th.start()
        return lambda: (th.join(150), res["r"])[1]

    def confirm(self, w):
        w["ok"] = True; w["go"].set()

    def test_switched_to_the_demo_never_a_session_of_yours(self):
        from i18n import tr
        answer = self.ask({"tid": "a1" * 16})
        w = self.window(1)
        self.assertEqual(w["reason"], tr("s_touchid_reason")); self.assertEqual(w["tid"], "a1" * 16)
        self.assertEqual(self.call("/api/touchid/switch", {"tid": "a1" * 16, "demo": True}), (200, {"ok": True}))
        self.assertEqual(answer(), (409, {"switched": True}))                 # the window closed: the page asks anew
        self.assertFalse(self.app.sessions.active()); self.assertFalse(self.call("/api/session")[1]["signed_in"])
        self.assertIsNone(self.app.demo_box.app)
        answer = self.ask({"tid": "b2" * 16, "demo": True})
        w = self.window(2)
        self.assertEqual(w["reason"], tr("s_touchid_reason_demo"))           # the new window says: the demo
        self.confirm(w)
        code, r = answer()
        self.assertEqual(code, 200, r); self.assertTrue(r["demo"])
        self.assertFalse(self.app.sessions.active())                         # the real Kontor: no session
        s = self.call("/api/session")[1]; self.assertTrue(s["signed_in"] and s["demo"])
        demo_jar = list(self.jar); self.jar.clear()
        self.assertFalse(self.call("/api/session")[1]["signed_in"])         # without the demo's cookie: nobody signed in
        for c in demo_jar:
            self.jar.set_cookie(c)
        self.csrf = r["csrf"]; self.call("/api/lock", {}); self.csrf = None
        # the window does not close (an older helper, a race) and is confirmed after all: nobody signed in -- never your data;
        # the page asks anew (the data are open now: only a confirmation), for the demo
        self.closes = False
        answer = self.ask({"tid": "c3" * 16})
        w = self.window(3)
        self.assertEqual(w["reason"], tr("s_touchid_reason"))
        self.assertEqual(self.call("/api/touchid/switch", {"tid": "c3" * 16, "demo": True})[0], 200)
        self.assertFalse(w["go"].is_set())
        self.confirm(w)
        self.assertEqual(answer(), (409, {"switched": True}))
        self.assertFalse(self.app.sessions.active()); self.assertFalse(self.call("/api/session")[1]["signed_in"])
        answer = self.ask({"tid": "c4" * 16, "demo": True})
        w = self.window(4)
        self.assertEqual(w["reason"], tr("s_touchid_reason_demo"))
        self.confirm(w)
        code, r = answer()
        self.assertEqual(code, 200, r); self.assertTrue(r["demo"])
        self.assertFalse(self.app.sessions.active())
        self.assertTrue(self.call("/api/session")[1]["demo"])

    def test_switched_back_to_your_data_never_the_demo(self):
        from i18n import tr
        answer = self.ask({"tid": "d4" * 16, "demo": True})
        w = self.window(1)
        self.assertEqual(w["reason"], tr("s_touchid_reason_demo"))
        self.assertEqual(self.call("/api/touchid/switch", {"tid": "d4" * 16, "demo": False})[0], 200)
        self.assertEqual(answer(), (409, {"switched": True}))
        answer = self.ask({"tid": "e5" * 16})
        w = self.window(2)
        self.assertEqual(w["reason"], tr("s_touchid_reason"))
        self.confirm(w)
        code, r = answer()
        self.assertEqual(code, 200, r); self.assertNotIn("demo", r)
        self.assertEqual(self.app.sessions.active(), 1); self.assertIsNone(self.app.demo_box.app)
        self.csrf = r["csrf"]; self.call("/api/lock", {}); self.csrf = None
        # the old window confirmed after all, after switching there and back: nobody signed in -- the page asks anew
        self.closes = False
        answer = self.ask({"tid": "f6" * 16, "demo": True})
        w = self.window(3)
        for demo in (False, True, False):
            self.assertEqual(self.call("/api/touchid/switch", {"tid": "f6" * 16, "demo": demo})[0], 200)
        self.confirm(w)
        self.assertEqual(answer(), (409, {"switched": True}))
        self.assertFalse(self.app.sessions.active()); self.assertIsNone(self.app.demo_box.app)

    def test_only_at_this_mac_and_only_the_request_running(self):
        import auth
        self.assertEqual(self.call("/api/touchid/switch", {"tid": "a1" * 16, "demo": True})[0], 409)       # none running
        answer = self.ask({"tid": "a1" * 16})
        w = self.window(1)
        for body in ({"tid": "b2" * 16, "demo": True}, {"tid": "A1" * 16, "demo": True}, {"demo": True}, {"tid": "a1" * 16},
                     {"tid": "a1" * 16, "demo": "ja"}, {"tid": "ä" * 32, "demo": True}, {"tid": "a1" * 16 + "0", "demo": True}):
            self.assertEqual(self.call("/api/touchid/switch", body)[0], 409, body)
        with mock.patch.object(auth, "is_loopback", return_value=False):      # from another device
            self.assertEqual(self.call("/api/touchid/switch", {"tid": "a1" * 16, "demo": True})[0], 403)
        self.assertEqual((self.app._tid["demo"], self.app._tid["switched"]), (False, False))
        self.assertFalse(w["go"].is_set())                                   # its window still open
        self.confirm(w)
        code, r = answer()
        self.assertEqual(code, 200, r); self.assertNotIn("demo", r)
        self.assertEqual(self.app.sessions.active(), 1); self.assertIsNone(self.app.demo_box.app)
        self.assertIsNone(self.app._tid)
        self.assertEqual(self.call("/api/touchid/switch", {"tid": "a1" * 16, "demo": True})[0], 409)       # over: nothing to switch

    def test_one_request_at_a_time(self):
        """A newer request replaces the one running (its window closes, it opens nothing even if confirmed); a sign-in with the
        password does too -- never two sessions, never the one not chosen."""
        answer1 = self.ask({"tid": "a1" * 16})
        w1 = self.window(1)
        self.closes = False                                                  # (as if the first window stayed open)
        answer2 = self.ask({"tid": "b2" * 16, "demo": True})
        w2 = self.window(2)
        self.confirm(w1)
        self.assertEqual(answer1()[1].get("superseded"), True)              # replaced: nothing opened
        self.assertFalse(self.app.sessions.active())
        self.assertEqual(self.app._tid["id"], "b2" * 16)
        code, r = self.call("/api/login", {"password": self.PW})             # meanwhile signed in with the password ...
        self.assertEqual(code, 200, r)
        self.assertIsNone(self.app._tid)
        self.confirm(w2)                                                     # ... the demo's window, confirmed after: nothing
        code, r = answer2()
        self.assertEqual(code, 409); self.assertTrue(r.get("superseded"))
        self.assertEqual(self.app.sessions.active(), 1); self.assertIsNone(self.app.demo_box.app)
        self.assertFalse(self.call("/api/session")[1].get("demo"))


class FeatureTests(_AppBase):
    """Bereiche unabhaengig von der MoneyMoney-Gruppierung, Positionen, Verlaufsquellen, inaktive Konten, Ereignisse, Immobilien, Dateiverknuepfungen."""

    def test_bereiche_positions_history_inactive(self):
        self.login()
        # Altes Konto ohne Bestand und ohne Umsaetze -> inaktiv
        accts = MockBridge.state["accounts"]
        accts.insert([a["uuid"] for a in accts].index(F.uid("priv.tr")) + 1, F.acc("priv.old", "Altes Sparbuch", 3, "Sparkonto", balance=0.0, iban="DE02100100100006820101", bank="10010010"))
        self.run_and_wait()
        code, ds = self.call("/api/dataset")
        P = ds["main_area"]; b = ds["areas"][P]
        self.assertIn(F.uid("priv.old"), b["accounts_inactive"])
        self.assertEqual(b["accounts_activity"][F.uid("priv.old")], 9999); self.assertEqual(b["accounts_activity"][F.uid("priv.giro")], 0)
        # an account new in MoneyMoney: shown at once, before its first booking
        accts.insert([a["uuid"] for a in accts].index(F.uid("priv.tr")) + 1, F.acc("priv.new", "Neues Konto", 3, "Offline-Konto", balance=0.0))
        self.run_and_wait()
        nb = self.call("/api/dataset")[1]["areas"][P]
        self.assertNotIn(F.uid("priv.new"), nb["accounts_inactive"]); self.assertIn(F.uid("priv.old"), nb["accounts_inactive"])
        code, ds = self.call("/api/dataset"); b = ds["areas"][P]
        code, kt = self.call("/api/accounts")
        self.assertEqual([x for x in kt["accounts"] if x["uuid"] == F.uid("priv.old")][0]["active_limit"], 9999)
        alt = [r for r in b["balance"]["rows"] if r["id"] == F.uid("priv.old")][0]
        self.assertTrue(alt["inactive"])
        pos = [r for r in b["balance"]["rows"] if r["group"]]
        self.assertEqual([r["id"] for r in pos][:2], ["pos:cash", "pos:securities"])
        self.assertTrue(all(r["id"].startswith("pos:") for r in pos))
        depot = [r for r in b["balance"]["rows"] if r["id"] == F.uid("priv.depot")][0]
        self.assertEqual(depot["role"], "securities"); self.assertEqual(depot["history_source"], "balances")
        self.assertEqual(depot["amounts"]["2026-11"], 85000.0)
        # kein aelterer Stand bekannt: keine Schaetzung -- der erste bekannte Wert steht davor, gekennzeichnet
        self.assertEqual(depot["amounts"]["2026-10"], 85000.0); self.assertEqual(depot["amounts"]["2024-11"], 85000.0)
        self.assertNotIn("geschaetzt_bis", depot); self.assertEqual(depot["projected_before"], "2026-11")
        self.assertIn("„Depot“: vor Nov 26 kein Stand bekannt – Monatsstände eintragen oder einlesen.", b["warnings"])     # short, the month as the pages write it
        # in the cash flow: what the depot did up to that month is no change in value -- a row of its own, named so
        wert = [z for z in [s for s in b["cashflow"]["sections"] if s["name"] == "valuation"][0]["rows"] if z.get("account") == F.uid("priv.depot")]
        for z in wert:
            months = [m for m, v in z["amounts"].items() if abs(v or 0) >= 0.005]
            if (z.get("lbl") or [""])[0] == "cf_wert_unbekannt":
                self.assertTrue(all(m <= "2026-11" for m in months), months)
                self.assertEqual(list(z["lbl"][1:]), ["Depot", "Nov 26"])          # "Depot (vor Nov 26 kein Stand)": the month as the note on it writes it
            else:
                self.assertTrue(all(m > "2026-11" for m in months), months)
        self.assertTrue(any((z.get("lbl") or [""])[0] == "cf_wert_unbekannt" for z in wert))
        # Verlauf: Monatsstaende setzen, Import, Quelle umstellen
        code, h = self.call("/api/history?account=" + F.uid("priv.depot"))
        self.assertEqual(h["source"], "balances"); self.assertEqual(h["recorded"]["2026-11"], 85000.0)
        # the page sends numbers (it reads what you type in your language); a text with group signs is refused, not read one way
        # or the other -- and then nothing of that request is saved
        for text in ("84.000,00", "250,000.00", "1.234.567", "viel", True):
            code, r = self.call("/api/history", {"account": F.uid("priv.depot"), "amounts": {"2026-09": 1.0, "2026-10": text}})
            self.assertEqual(code, 400, text)
        self.assertEqual(self.call("/api/history?account=" + F.uid("priv.depot"))[1]["manual"], {})
        import service
        self.assertEqual([service.number_in(x) for x in (".5", "-.25", "1e3", "12,5", "7.", 3, 2.5)], [0.5, -0.25, 1000.0, 12.5, 7.0, 3.0, 2.5])      # what a number field hands over
        code, r = self.call("/api/history", {"account": F.uid("priv.depot"), "amounts": {"2026-10": 84000.0, "2026-09": "80000", "2025-12": 60000}})
        self.assertEqual(code, 200); self.assertTrue(r["report"])
        code, ds = self.call("/api/dataset"); b = ds["areas"][P]
        depot = [r for r in b["balance"]["rows"] if r["id"] == F.uid("priv.depot")][0]
        self.assertEqual(depot["amounts"]["2026-10"], 84000.0); self.assertEqual(depot["amounts"]["2026-09"], 80000.0)
        self.assertEqual(depot["amounts"]["2026-05"], 60000.0)     # Luecken: letzter bekannter Stand
        self.assertEqual(b["balance"]["net_worth"]["2026-10"], round(sum((r["amounts"]["2026-10"] or 0) for r in b["balance"]["rows"] if not r["group"]), 2))
        csv = "Datum;Konto;Saldo\n31.03.2026;Depot;70.000,00\n30.04.2026;Depot;71.500,50\n31.03.2026;Hausbank Giro;1.000,00\n"
        code, r = self.call("/api/history/import", {"csv": csv})
        self.assertEqual(code, 200); self.assertEqual(len(r["preview"]), 2); self.assertTrue(all(v["uuid"] for v in r["preview"]))
        code, r = self.call("/api/history/import", {"csv": csv, "take_over": True})
        self.assertEqual(r["taken_over"], 3)
        code, h = self.call("/api/history?account=" + F.uid("priv.depot"))
        self.assertEqual(h["manual"]["2026-04"], 71500.5)
        # Girokonto auf "Staende" umstellen und zurueck
        code, r = self.call("/api/history", {"account": F.uid("priv.giro"), "amounts": {}, "source": "balances"})
        code, cfg = self.call("/api/config")
        self.assertEqual(cfg["balance"]["history_source"].get(F.uid("priv.giro") + " | Hausbank Giro"), "balances")
        code, ds = self.call("/api/dataset")
        giro = [r for r in ds["areas"][P]["balance"]["rows"] if r["id"] == F.uid("priv.giro")][0]
        self.assertEqual(giro["history_source"], "balances"); self.assertEqual(giro["amounts"]["2026-03"], 1000.0)
        self.call("/api/history", {"account": F.uid("priv.giro"), "amounts": {}, "source": "transactions", "delete": True})
        code, ds = self.call("/api/dataset")
        giro = [r for r in ds["areas"][P]["balance"]["rows"] if r["id"] == F.uid("priv.giro")][0]
        self.assertEqual(giro["history_source"], "transactions")
        # Bereiche frei aus Konten zusammensetzen (unabhaengig von der Gruppierung) + Position ueberschreiben + Ausblenden
        cfg["areas"] = [
            {"id": "private", "name": "Privat", "kind": "private", "main_area": True, "accounts": [F.uid("priv") + " | Privat"]},
            {"id": "properties_list", "name": "Alle Objekte", "kind": "company", "share": 0.4,
             "accounts": [F.uid("ga.immo") + " | Immobilie Parkweg", F.uid("gb.immo") + " | Immobilie Bahnhofstraße", F.uid("ga.vd") + " | Verkäuferdarlehen", F.uid("ga.kk") + " | Stadtbank Kontokorrent"]}]
        cfg["balance"]["roles"] = {F.uid("priv.immo") + " | Immobilie Lindenstraße": "real_estate", F.uid("priv.tr") + " | Broker Giro": "term_investments"}
        cfg["balance"]["hidden_accounts"] = [F.uid("priv.tr") + " | Broker Giro"]
        cfg["balance"]["inactive_months"] = 0
        code, r = self.call("/api/config", {"config": cfg}, method="PUT")
        self.assertEqual(code, 200, r)
        code, r = self.call("/api/report", {}); self.assertTrue(r["ok"])
        code, ds = self.call("/api/dataset")
        self.assertEqual(set(ds["areas"]), {"private", "properties_list"}); self.assertEqual(ds["main_area"], "private")
        ob = ds["areas"]["properties_list"]
        saldo = {k["uuid"]: k["balance_amount"] for k in ds["accounts"] if not k["group"]}
        self.assertEqual(ob["balance"]["net_worth"]["2026-11"], round(sum(saldo[F.uid(k)] for k in ("ga.immo", "gb.immo", "ga.vd", "ga.kk")), 2))
        self.assertEqual(saldo[F.uid("gb.immo")], 2800000.0)
        self.assertEqual(ds["area_info"]["properties_list"]["account_count"], 4); self.assertEqual(ds["area_info"]["properties_list"]["kind"], "company")
        pr = ds["areas"]["private"]
        immo = [r for r in pr["balance"]["rows"] if r["id"] == F.uid("priv.immo")][0]
        self.assertEqual(immo["role"], "real_estate")
        tr = [r for r in pr["balance"]["rows"] if r["id"] == F.uid("priv.tr")][0]
        self.assertEqual(tr["role"], "term_investments"); self.assertTrue(tr["inactive"])      # ausgeblendet = wie inaktiv, zaehlt aber mit
        self.assertFalse([r for r in pr["balance"]["rows"] if r["id"] == F.uid("priv.old")][0]["inactive"])   # inactive_months 0 = nie
        self.assertTrue(any(e["name"] == "Alle Objekte" and e["share"] == 0.4 for e in ds["tax"]["entities"]))
        # Konten-Export und Pakete enthalten die Bereiche
        code, data, hdr = self.call("/api/package/export?name=B", raw=True)
        pkg = json.loads(data.decode()); self.assertEqual(len(pkg["config"]["areas"]), 2)
        self.assertFalse(re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-", json.dumps(pkg["config"])))         # Paket immer ohne UUIDs
        self.assertNotIn("plan", pkg)
        self.assertTrue(any(k["name"] == "Alle Objekte" for k in ds["accounts"] if k["group"]) or ds["area_names"]["properties_list"] == "Alle Objekte")

    def test_events_and_cross_bereich(self):
        self.login(); self.run_and_wait()
        code, ds = self.call("/api/dataset"); P = ds["main_area"]
        b = ds["areas"][P]; fm = b["plan_months"]
        # Umschichtung: 100.000 aus dem Depot auf das Darlehen (Tilgung auf einen Schlag) im 4. Planmonat
        mk = fm[3]
        code, r = self.call("/api/plan", {"area": P, "loans": {"Darlehen Lindenstraße": {"interest_percent_pa": "3.6", "model": "remaining_debt_monthly"}},
                                          "event": {"text": "Rückzahlung aus Depot", "kind": "reallocation", "amount": 100000, "month": mk,
                                                       "date_from": F.uid("priv.depot") + " | Depot", "after": F.uid("priv.darl") + " | Darlehen Lindenstraße"}})
        self.assertEqual(code, 200)
        self.assertEqual(self.call("/api/plan", {"area": P, "event": {"text": "x", "amount": 1, "month": "bald"}})[0], 400)
        code, ds = self.call("/api/dataset"); b = ds["areas"][P]
        self.assertEqual(len(b["plan"]["events"]), 1); eid = b["plan"]["events"][0]["id"]
        pr = {r["id"]: r for r in b["balance"]["projection"]["rows"]}
        dep, darl = pr[F.uid("priv.depot")]["amounts"], pr[F.uid("priv.darl")]["amounts"]
        self.assertAlmostEqual(dep[fm[2]] - dep[mk], 100000, delta=1500)       # Depot sinkt (abzgl. Sparplan/Rendite)
        self.assertAlmostEqual(darl[mk] - darl[fm[2]], 100000, delta=1500)     # Darlehen steigt um 100.000 (weniger negativ) abzgl. regulaerer Tilgung
        fz = {z["row"]: z for z in [s for s in b["cashflow"]["sections"] if s["name"] == "financing"][0]["rows"]}
        z_before, z_after = fz["Darlehen Lindenstraße / Zinsen"]["plan"]["amounts"][fm[2]], fz["Darlehen Lindenstraße / Zinsen"]["plan"]["amounts"][fm[4]]
        self.assertLess(abs(z_after), abs(z_before) - 250)                    # Zins faellt nach der Sondertilgung (3,6 % auf 100.000 = 300/Monat)
        # Ausgabe-Ereignis monatlich bis Enddatum -> Zeile in Ausgaben, Liquiditaet sinkt
        liq0 = b["balance"]["projection"]["cash"]
        code, r = self.call("/api/plan", {"area": P, "event": {"text": "Kita", "kind": "expense", "amount": 400, "month": fm[0], "recurrence": "monthly", "date_to": fm[5]}})
        code, ds = self.call("/api/dataset"); b = ds["areas"][P]
        az = [z for z in [s for s in b["cashflow"]["sections"] if s["name"] == "expenses"][0]["rows"] if z["row"] == "Ereignis: Kita"][0]
        self.assertEqual(az["plan"]["amounts"][fm[0]], -400.0); self.assertEqual(az["plan"]["amounts"][fm[5]], -400.0); self.assertEqual(az["plan"]["amounts"].get(fm[6], 0.0), 0.0)
        self.assertAlmostEqual(b["balance"]["projection"]["cash"][fm[5]], liq0[fm[5]] - 2400, 0)
        # Ereignis loeschen
        self.call("/api/plan", {"area": P, "event": {"id": eid, "delete": True}})
        code, ds = self.call("/api/dataset")
        self.assertEqual([e["text"] for e in ds["areas"][P]["plan"]["events"]], ["Kita"])
        # Beteiligung an anderem Bereich: Wert = Anteil x geplantes Nettovermoegen der GbR
        code, r = self.call("/api/plan", {"area": P, "appreciation": {"Beteiligung an Alpha GbR": {"area": F.uid("ga"), "share": "0.4"}}})
        code, ds = self.call("/api/dataset"); b = ds["areas"][P]
        self.assertEqual(b["plan"]["appreciation"]["Beteiligung an Alpha GbR"], {"share": 0.4, "area": F.uid("ga")})
        pr = {r["id"]: r for r in b["balance"]["projection"]["rows"]}
        gbr_nw = ds["areas"][F.uid("ga")]["balance"]["projection"]["net_worth"]
        self.assertAlmostEqual(pr[F.uid("priv.bet.ga")]["amounts"][fm[5]], round(gbr_nw[fm[5]] * 0.4, 2), 0)

    def test_plan_and_history_take_only_what_is_calculated_and_read_back(self):
        """What /api/plan and /api/history save, the planning calculates and a backup reads back (backup_parts) -- always. A month
        that is none ("2019-13" sent the history's months on without end, "2027-Q1" stopped the planning, either made every
        backup unreadable), a figure that is no number or out of its range ("nan" made the answer no JSON, an increase of
        -150 % stopped the area) is refused, saying what is wrong, and nothing is saved."""
        import service
        self.login(); self.run_and_wait()
        P = self.call("/api/dataset")[1]["main_area"]
        depot = F.uid("priv.depot")
        state = lambda: self.app.store.load("state.json", {}) or {}
        plan = lambda: self.app.plan_all()["areas"].get(P) or {}
        for mk in ("2019-13", "2019-00", "03/2027", "2027-Q1", "9.2023", "2026-1", "", "20２６-01"):
            code, r = self.call("/api/history", {"account": depot, "amounts": {"2026-09": 1.0, mk: 5.0}})
            self.assertEqual((code, mk[:7] in r["error"] if mk else True), (400, True), (mk, r))
        self.assertNotIn(depot, state().get("history") or {})                          # nothing of those requests
        self.assertEqual(self.call("/api/history", {"account": depot, "amounts": {"2026-09": 80000, "2026-10-31": "81000"}})[0], 200)
        self.assertEqual(state()["history"][depot], {"2026-09": 80000.0, "2026-10": 81000.0})
        # (a month that is none, kept from before, can still be taken out -- and the history's months never count on from it)
        self.app.store.update("state.json", lambda st: st["history"][depot].update({"2019-13": 7.0}), {})
        code, h = self.call("/api/history?account=" + depot)
        self.assertEqual((code, min(h["amounts"]) >= "2019-01", len(h["amounts"]) < 200), (200, True, True))
        self.assertEqual(self.call("/api/history", {"account": depot, "amounts": {"2019-13": ""}})[0], 200)
        self.assertEqual(sorted(state()["history"][depot]), ["2026-09", "2026-10"])
        # (the balances not sent by month: refused as any request in another form -- it was an error of the service, 500; a
        # balance beyond every range: refused -- two of them summed to Infinity, and the dataset was no JSON any more)
        for amounts in ([1, 2], "viel", 5, {"2026-08": 1e308}, {"2026-08": "2e13"}, {"2026-08": -1.5e13}):
            code, r = self.call("/api/history", {"account": depot, "amounts": amounts})
            self.assertEqual((code, bool(r.get("error"))), (400, True), (amounts, r))
        self.assertEqual(self.call("/api/history", {"account": depot, "amounts": {"2026-08": 1e308}})[1]["error"], "Zahl zu groß: 1e+308")
        self.assertEqual(self.call("/api/history", {"account": depot, "amounts": {" 2026-08 ": 1e13}})[0], 200)       # the largest balance, its month with blanks around it
        self.assertEqual(self.call("/api/history", {"account": depot, "amounts": {"2026-08": None}})[0], 200)
        self.assertEqual(sorted(state()["history"][depot]), ["2026-09", "2026-10"])
        ev = lambda **kw: {"area": P, "event": dict({"text": "Dach", "kind": "expense", "amount": 500, "month": "2027-03"}, **kw)}
        bad = [ev(month="03/2027"), ev(month="2027-Q1", recurrence="quarterly"), ev(month="2027-13"), ev(month="11.2026"), ev(month=""), ev(date_to="2027-Q4"),
               ev(date_to="2028-00"), ev(amount="1.000,50"), ev(amount="nan"), ev(amount=9e307), ev(amount="1e14"),
               {"area": P, "row": "expenses/Wohnen", "method": "fix", "amount": "1e308"}, {"area": P, "row": "expenses/Wohnen", "month": "2027-02", "value": -2e13},
               {"area": P, "loans": {"Darlehen Lindenstraße": {"payment": 1e15}}}, {"area": P, "appreciation": {"Depot": {"base": "9e99"}}},
               {"area": P, "parameter": {"inflation_percent_pa": "abc"}}, {"area": P, "parameter": {"inflation_percent_pa": -120}},
               {"area": P, "parameter": {"return_percent_pa": "nan"}}, {"area": P, "parameter": {"income_increase_percent_pa": 1001}},
               {"area": P, "parameter": {"horizon_months": "abc"}}, {"area": P, "parameter": {"horizon_months": 0}}, {"area": P, "parameter": {"horizon_months": 241}},
               {"area": P, "parameter": {"horizon_months": 24.5}}, {"area": P, "parameter": [1]},
               {"area": P, "loans": {"Darlehen Lindenstraße": "x"}}, {"area": P, "loans": {"Darlehen Lindenstraße": {"interest_percent_pa": "nan"}}},
               {"area": P, "loans": {"Darlehen Lindenstraße": {"payment": "viel"}}}, {"area": P, "loans": [1]},
               {"area": P, "appreciation": {"Depot": {"percent_pa": "nan"}}}, {"area": P, "appreciation": {"Depot": {"percent_pa": -101}}},
               {"area": P, "appreciation": {"Depot": {"base": "1.000,00"}}}, {"area": P, "appreciation": {"Depot": {"area": F.uid("ga"), "share": 1.5}}},
               {"area": P, "appreciation": {"Depot": 5}}, {"area": P, "row": "expenses/Wohnen", "increase": "-150"}, {"area": P, "row": "expenses/Wohnen", "increase": "inf"},
               {"area": P, "row": "expenses/Wohnen", "month": "2027-13", "value": "5"}, {"area": P, "row": "expenses/Wohnen", "months": {"2027-02": "5", "Q1": "6"}},
               {"area": P, "defaults": {"income": {"increase": "2000"}}}]
        for body in bad:
            code, r = self.call("/api/plan", body)
            self.assertEqual((code, bool(r.get("error"))), (400, True), (body, r))
        self.assertEqual(plan(), {})                                                    # nothing of them saved
        self.assertEqual(self.call("/api/plan", ev(month="2027-13"))[1]["error"], "Kein Monat: 2027-13 (JJJJ-MM, Monat 01 bis 12).")
        self.assertEqual(self.call("/api/plan", {"area": P, "parameter": {"inflation_percent_pa": -120}})[1]["error"], "Prozent im Jahr: nur von -100 bis 1000 (nicht -120).")
        good = [ev(month=" 2027-03-15", date_to="  2027-12 ", recurrence="quarterly", date_from=F.uid("priv.depot") + " | Depot"), ev(id="e2", text="", amount="250,5"),
                {"area": P, "parameter": {"horizon_months": "36", "inflation_percent_pa": "-100", "income_increase_percent_pa": 1000, "expense_increase_percent_pa": "",
                                          "return_percent_pa": "4,5", "fi_real_return_percent": 3}},
                {"area": P, "loans": {"Darlehen Lindenstraße": {"interest_percent_pa": "3.6", "model": "yearly_base", "payment": "1200"}, "Nichts": {"interest_percent_pa": "", "model": "?"}}},
                {"area": P, "appreciation": {"Depot": {"percent_pa": "5", "base": ""}, "Beteiligung an Alpha GbR": {"area": F.uid("ga"), "share": "0.4"}}},
                {"area": P, "row": "expenses/Wohnen", "method": "fix", "amount": "1000", "increase": "-100"},
                {"area": P, "row": "expenses/Wohnen", "months": {"2027-02": "-5", "2027-03-01": 6}}, {"area": P, "defaults": {"income": {"method": "prev_year", "increase": "0"}}}]
        for body in good:
            code, r = self.call("/api/plan", body)
            self.assertEqual((code, r.get("ok")), (200, True), (body, r))
        p = plan()
        self.assertEqual([(e["id"], e["text"], e["month"], e["date_to"], e["amount"]) for e in p["events"]],
                         [(p["events"][0]["id"], "Dach", "2027-03", "2027-12", 500.0), ("e2", "", "2027-03", None, 250.5)])
        self.assertEqual({k: p[k] for k in service.PLAN_PARAMS if k in p}, {"horizon_months": 36, "inflation_percent_pa": -100.0, "income_increase_percent_pa": 1000.0,
                                                                            "return_percent_pa": 4.5, "fi_real_return_percent": 3.0})
        self.assertEqual(p["loans"], {"Darlehen Lindenstraße": {"interest_percent_pa": 3.6, "payment": 1200.0, "model": "yearly_base"}})
        self.assertEqual(p["appreciation"], {"Depot": {"percent_pa": 5.0}, "Beteiligung an Alpha GbR": {"share": 0.4, "area": F.uid("ga")}})
        self.assertEqual(p["rows"]["expenses/Wohnen"], {"method": "fix", "amount": 1000.0, "increase_percent_pa": -100.0, "amounts": {"2027-02": -5.0, "2027-03": 6.0}})
        # what was saved: read back by a backup, and calculated (the event without a text has its row, named in your language)
        parts = service.backup_parts({"plan": self.app.plan_all(), "history": state()["history"]})
        self.assertEqual((parts["plan"]["areas"][P], parts["history"][depot]), (p, {"2026-09": 80000.0, "2026-10": 81000.0}))
        code, ds = self.call("/api/dataset")
        b = ds["areas"][P]
        self.assertEqual((code, "error" in b, "plan_error" in b, len(b["plan_months"])), (200, False, False, 36 + 1))       # (to the end of the year)
        ez = {z["row"]: z for s in b["cashflow"]["sections"] if s["name"] == "expenses" for z in s["rows"]}
        self.assertEqual((ez["Ereignis"]["lbl"], ez["Ereignis"]["plan"]["amounts"]["2027-03"], ez["Ereignis: Dach"]["plan"]["amounts"]["2027-06"]), (["cf_ereignis_ohne"], -250.5, -500.0))
        self.assertEqual(ez["Wohnen"]["plan"]["proposal"]["2027-01"], 0.0)              # 1000 a month is money out; -100 % a year leaves nothing of it
        # the backup's own check refuses what the requests refuse
        for broken in ({"events": [{"month": "2027-03", "date_to": "2027-Q4"}]}, {"inflation_percent_pa": -150}, {"rows": {"x": {"increase_percent_pa": 5000}}},
                       {"loans": {"L": {"interest_percent_pa": "nan"}}}, {"appreciation": {"D": {"percent_pa": -200}}}):
            with self.assertRaises(ValueError, msg=broken):
                service.backup_parts({"plan": {"areas": {P: broken}}})

    def test_planning_settings_that_cannot_be_calculated_take_only_the_planning(self):
        """Settings in plan.json the planning cannot calculate (here: made so by hand; the requests refuse them) took the whole
        area with them -- balance sheet, cash flow and planning read "no data yet", nothing left to put it right on. Only the
        planning falls back, to Kontor's standard, and the area says so; the other areas are untouched; a reset clears it.
        The settings shown stay the saved ones (rules, events, rates): the page lists them, so that what is wrong can be
        changed there -- with Kontor's standard shown in their place, only a reset of everything helped."""
        from unittest import mock
        import service
        self.login(); self.run_and_wait()
        ds = self.call("/api/dataset")[1]
        P = ds["main_area"]
        nw = ds["areas"][P]["balance"]["net_worth"]
        mine = {"horizon_months": 12, "inflation_percent_pa": 7, "rows": {"expenses/Wohnen": {"method": "fix", "amount": 900.0}},
                "events": [{"id": "e1", "text": "Dach", "kind": "expense", "amount": 500.0, "month": "2027-03", "recurrence": "once", "active": True}]}
        self.app.store.save("plan.json", {"areas": {P: mine}})
        real = service.apply_plan

        def picky(dataset, plan, *a, **kw):                  # stands for anything in the settings the calculation trips over
            if plan.get("inflation_percent_pa") == 7:
                raise ValueError("no such rate")
            return real(dataset, plan, *a, **kw)
        with mock.patch.object(service, "apply_plan", picky):
            code, ds = self.call("/api/dataset")
        b = ds["areas"][P]
        said = __import__("i18n").tr("s_planung_nur_standard")
        self.assertEqual((code, "error" in b, b["plan_error"]), (200, False, said))
        self.assertEqual((b["warnings"][0], b["balance"]["net_worth"], len(b["plan_months"]) >= 24), (b["plan_error"], nw, True))        # (the standard's horizon: 24 months)
        self.assertTrue(all("error" not in x and "plan_error" not in x for k, x in ds["areas"].items() if k != P))
        self.assertTrue(b["cashflow"]["sums"][b["plan_months"][0]]["bank"])           # everything the pages read is there
        self.assertNotIn("no such rate", json.dumps(ds))                                # what went wrong stands in the log, readable text on the page
        # the figures: Kontor's standard (no fixed amount, no event) -- the settings: yours, as saved
        wohnen = next(z for s in b["cashflow"]["sections"] if s["name"] == "expenses" for z in s["rows"] if z["row"] == "Wohnen")
        self.assertEqual((wohnen["plan"]["rule"]["method"], [z["row"] for s in b["cashflow"]["sections"] for z in s["rows"] if z["row"].startswith("Ereignis")]), ("rolling12", []))
        self.assertEqual((b["plan"]["horizon_months"], b["plan"]["inflation_percent_pa"], b["plan"]["rows"], b["plan"]["events"]), (12, 7.0, mine["rows"], mine["events"]))
        # ... and can be changed one by one: the event taken out, the rule changed, the rate put right -- then the plan is yours again
        with mock.patch.object(service, "apply_plan", picky):
            self.assertEqual(self.call("/api/plan", {"area": P, "event": {"id": "e1", "delete": True}})[0], 200)
            # (a rule changed on the page asks first what lies beneath it: the calculation's error does not stop the question --
            # what a change does to figures that cannot be calculated is not told, your rules beneath it are)
            code, r = self.call("/api/plan", {"area": P, "defaults": {"expenses": {"method": "rolling6"}}, "conflicts": "ask"})
            self.assertEqual((code, r.get("ok"), [x["row"] for x in r["conflicts"]["rules"]], r["conflicts"]["values"]), (200, False, ["expenses/Wohnen"], []))
            self.assertEqual(self.call("/api/plan", {"area": P, "row": "expenses/Wohnen", "method": "fix", "amount": "950"})[0], 200)
            b = self.call("/api/dataset")[1]["areas"][P]
            self.assertEqual((b["plan_error"], b["plan"]["events"], b["plan"]["rows"]["expenses/Wohnen"]["amount"]), (said, [], 950.0))
            self.assertEqual(self.call("/api/plan", {"area": P, "parameter": {"inflation_percent_pa": 3}})[0], 200)
            b = self.call("/api/dataset")[1]["areas"][P]
        wohnen = next(z for s in b["cashflow"]["sections"] if s["name"] == "expenses" for z in s["rows"] if z["row"] == "Wohnen")
        self.assertEqual(("plan_error" in b, said in b["warnings"], wohnen["plan"]["rule"]["method"], wohnen["plan"]["amounts"][b["plan_months"][0]] < -950, b["plan"]["inflation_percent_pa"]),
                         (False, False, "fix", True, 3.0))
        self.assertEqual(self.call("/api/plan", {"area": P, "reset_flag": True})[0], 200)
        b = self.call("/api/dataset")[1]["areas"][P]
        self.assertNotIn("plan_error", b); self.assertEqual(b["plan"]["rows"], {})

    def test_the_dataset_never_holds_a_figure_that_is_no_number(self):
        """Infinity and NaN are no JSON: an answer with either is read by no page, every page stayed empty and "Plan zurücksetzen"
        was out of reach. Amounts beyond every range are refused when entered (number_in); kept from before -- here: made so by
        hand -- they never reach the answer: a plan with them is no plan (Kontor's standard, said so, your settings shown to put
        right), an area whose balances are beyond every range says so instead of its figures, the other areas stay."""
        import service
        self.login(); self.run_and_wait()
        ds = self.call("/api/dataset")[1]
        P, other = ds["main_area"], F.uid("ga")
        nw = ds["areas"][other]["balance"]["net_worth"]
        strict = lambda raw: json.loads(raw.decode(), parse_constant=lambda c: self.fail("the answer holds " + c))

        def dataset():
            code, raw, _ = self.call("/api/dataset", raw=True)
            self.assertEqual(code, 200)
            return strict(raw)
        said = __import__("i18n").tr("s_planung_nur_standard")
        for mine in ({"rows": {"expenses/Wohnen": {"method": "fix", "amount": 1e308}}},
                     {"events": [{"id": "e1", "text": "Erbe", "kind": "income", "amount": 9e307, "month": ds["areas"][P]["plan_months"][0], "recurrence": "monthly", "active": True}]},
                     {"rows": {"expenses/Wohnen": {"amounts": {ds["areas"][P]["plan_months"][2]: float("nan")}, "method": "fix", "amount": float("inf")}}}):
            self.app.store.save("plan.json", {"areas": {P: mine}})
            got = dataset()
            b = got["areas"][P]
            if "amounts" in mine.get("rows", {}).get("expenses/Wohnen", {}):         # what is no number at all counts as not set: the plan is calculated without it
                self.assertNotIn("plan_error", b)
                self.assertEqual(b["plan"]["rows"]["expenses/Wohnen"], {"amounts": {ds["areas"][P]["plan_months"][2]: None}, "method": "fix", "amount": None})
                continue
            named = "Zeile Wohnen – 1e+308" if "rows" in mine else "Ereignis: Erbe – 9e+307"          # (the entry beyond every range, named in the line)
            self.assertEqual((b.get("plan_error"), "error" in b, got["areas"][other]["balance"]["net_worth"]), ("%s Nicht lesbar: %s." % (said, named), False, nw), mine)
            self.assertEqual((b["warnings"][0], {k: b["plan"][k] for k in mine}), (b["plan_error"], mine))       # shown as saved: there it is put right
        self.assertEqual(self.call("/api/plan", {"area": P, "reset_flag": True})[0], 200)
        self.assertNotIn("plan_error", dataset()["areas"][P])
        # balances beyond every range (two of them: their sum is none) -- the area says so, nothing of it is a figure
        giro, tg = F.uid("priv.giro"), F.uid("priv.depot")
        cfg = copy.deepcopy(self.app.config)
        cfg.setdefault("balance", {}).setdefault("history_source", {})[giro] = "balances"
        self.app.save_config(cfg)
        self.app.store.update("state.json", lambda st: st.setdefault("history", {}).update({giro: {"2026-09": 1.7e308}, tg: {"2026-09": 1.7e308}}), {})
        ok, err = self.app.rebuild_report(wait=True, grund="test")
        self.assertTrue(ok, err)
        got = dataset()
        b = got["areas"][P]
        self.assertEqual((b["error"], sorted(b), got["areas"][other]["balance"]["net_worth"]), (__import__("i18n").tr("s_bereich_zahlen"), ["area", "error"], nw))
        self.assertTrue(service.only_numbers(got)); self.assertFalse(service.only_numbers({"a": [1.0, float("inf")]})); self.assertFalse(service.only_numbers(float("nan")))
        self.assertEqual(self.call("/api/history", {"account": giro, "amounts": {"2026-09": ""}})[0], 200)       # ... and can be put right
        self.assertEqual(self.call("/api/history", {"account": tg, "amounts": {"2026-09": ""}})[0], 200)
        self.assertEqual(dataset()["areas"][P]["balance"]["net_worth"], ds["areas"][P]["balance"]["net_worth"])

    def test_nothing_that_is_no_number_comes_in_or_goes_out(self):
        """JSON has no NaN and no Infinity, and Kontor calculates with neither. Only /api/dataset was kept free of them (third
        review of 3.18.0): a request carrying one was taken as sent (a setting saved it and gave it back), a table of balances
        with a cell "nan" or "1e999" was saved as a balance -- the history window, where such a value is taken out again, could
        not read its own answer --, and a property calculation with a price of 1e308 answered with Infinity and, saved, took
        the area's planning with it under an English message. No request with one is taken, no answer carries one, a table's
        cell and a calculation's amount are numbers within the largest amount Kontor takes."""
        import history_import
        import model
        import service
        self.login(); self.run_and_wait()
        ds = self.call("/api/dataset")[1]
        P, ga, depot = ds["main_area"], F.uid("ga"), F.uid("priv.depot")
        strict = lambda raw: json.loads(raw.decode(), parse_constant=lambda c: self.fail("the answer holds " + c))

        def send(path, text):                                # (as written: what json.dumps would not write)
            req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=text.encode(), method="POST")
            req.add_header("Content-Type", "application/json"); req.add_header("X-CSRF-Token", self.csrf)
            try:
                with self.opener.open(req) as r:
                    return r.status, strict(r.read())
            except urllib.error.HTTPError as e:
                return e.code, strict(e.read())
        # a request: refused as a whole, in Kontor's words, nothing saved
        before = (self.call("/api/config")[1], copy.deepcopy(self.app.plan_all()), copy.deepcopy(self.app.store.load("state.json", {}).get("history")))
        for literal, said in (("NaN", "Keine Zahl: NaN"), ("Infinity", "Keine Zahl: Infinity"), ("-Infinity", "Keine Zahl: -Infinity"), ("1e999", "Keine Zahl: 1e999"),
                              ("-1E400", "Keine Zahl: -1E400"), ("9" * 400, "Zahl zu groß: " + "9" * 40)):
            for path, body in (("/api/config", '{"config": {"budgets": {"Wohnen": %s}}}'), ("/api/plan", '{"area": "%s", "row": "expenses/Wohnen", "month": "2027-03", "value": %%s}' % P),
                               ("/api/history", '{"account": "%s", "amounts": {"2026-03": %%s}}' % depot), ("/api/properties/calculate", '{"inputs": {"purchase_price": %s}}')):
                self.assertEqual(send(path, body % literal), (400, {"error": "Ungültige Anfrage: " + said}), (path, literal))
        self.assertEqual((self.call("/api/config")[1], self.app.plan_all(), self.app.store.load("state.json", {}).get("history")), before)
        self.assertEqual(send("/api/plan", '{"area": "%s", "row": "expenses/Wohnen", "month": "2027-03", "value": 1e2}' % P)[0], 200)       # (a number as ever)
        self.assertEqual(self.call("/api/plan", {"area": P, "reset_flag": True})[0], 200)
        # a table of balances: a cell that is no such number is no balance -- its row is left out, the others are taken
        for cell in ("nan", "NaN", "inf", "-inf", "Infinity", "1e999", "1e300", "20.000.000.000.000,00"):
            code, r = self.call("/api/history/import", {"csv": "Datum;Konto;Saldo\n31.03.2026;Depot;%s\n30.04.2026;Depot;71.500,50\n" % cell, "take_over": True})
            self.assertEqual((code, r.get("taken_over"), self.app.store.load("state.json", {})["history"][depot]), (200, 1, {"2026-04": 71500.5}), cell)
        for cell in ("nan", "inf", "-inf", "Infinity", "1e999", "1e300", "(1e999)", float("nan"), float("inf"), 1e300, 10 ** 400, True, None):
            self.assertIsNone(history_import.parse_number(cell), cell)
        self.assertEqual([history_import.parse_number(c) for c in ("1e13", "10.000.000.000.000,00", "(1.234,56)", 7, -0.5)], [1e13, 1e13, -1234.56, 7.0, -0.5])
        self.assertEqual((model.AMOUNT_MAX, service.AMOUNT_MAX), (1e13, 1e13))
        # balances that are no numbers, kept from before (here: by hand): every answer can be read -- unknown instead -- and
        # the history window takes them out again
        self.app.store.update("state.json", lambda st: st["history"][depot].update({"2026-03": float("nan"), "2026-02": float("inf")}), {})
        self.assertTrue(self.app.rebuild_report(wait=True, grund="test")[0])
        for path in ("/api/history?account=" + depot, "/api/dataset", "/api/accounts", "/api/status"):
            code, raw, _ = self.call(path, raw=True)
            self.assertEqual((code, b"NaN" in raw, b"Infinity" in raw), (200, False, False), path)
            strict(raw)
        self.assertEqual(self.call("/api/history", {"account": depot, "amounts": {"2026-03": "", "2026-02": ""}})[0], 200)
        self.assertEqual(self.app.store.load("state.json", {})["history"][depot], {"2026-04": 71500.5})
        # a calculation with an amount beyond every range: refused when calculated and when saved, naming the field ...
        huge, text = copy.deepcopy(GA_EINGABEN), copy.deepcopy(GA_EINGABEN)
        huge["purchase_price"], text["rent"]["net_rent_month"] = 1e308, "1e999"
        self.assertEqual(self.call("/api/properties/calculate", {"inputs": huge}), (400, {"error": "Zahl zu groß: Kaufpreis 1e+308"}))
        self.assertEqual(self.call("/api/properties/calculate", {"inputs": text}), (400, {"error": "Nettokaltmiete: keine Zahl ('1e999')."}))
        code, raw, _ = self.call("/api/properties/calculate", {"inputs": dict(GA_EINGABEN, purchase_price=1e13)}, raw=True)        # (the largest: still numbers)
        self.assertEqual(code, 200); strict(raw)
        iid = self.call("/api/properties", {"action": "create", "name": "Parkweg", "area": ga, "category": "Vermietung \\ Parkweg",
                                            "property_account": F.uid("ga.immo") + " | Immobilie Parkweg"})[1]["property"]["id"]
        self.assertEqual(self.call("/api/properties", {"action": "calc_save", "id": iid, "calc": {"name": "Basis", "inputs": huge, "active": True}}),
                         (400, {"error": "Zahl zu groß: Kaufpreis 1e+308"}))
        # ... and one kept from before (by hand) is left out of the planning and named at the property: every answer can be
        # read, the area keeps its planning, nothing reaches a page in English
        cfg = copy.deepcopy(self.app.config)
        im = next(x for x in cfg["real_estate"] if x["id"] == iid)
        im.update(in_planning=True, calcs=[{"id": "k1", "name": "Basis", "active": True, "inputs": huge}],
                  loan_accounts={"Verkäuferdarlehen": F.uid("ga.vd") + " | Verkäuferdarlehen"})
        self.app.save_config(cfg)
        self.assertTrue(self.app.rebuild_report(wait=True, grund="test")[0])
        for path in ("/api/dataset", "/api/config"):
            code, raw, _ = self.call(path, raw=True)
            self.assertEqual((code, b"planned figures" in raw, b"Infinity" in raw), (200, False, False), path)
            got = strict(raw)
            if path == "/api/dataset":
                self.assertEqual(("error" in got["areas"][ga], "plan_error" in got["areas"][ga]), (False, False))

    def test_planning_settings_in_no_form_at_all_never_stop_a_change(self):
        """Planning settings that are not the kind of thing they stand for -- a text where a row's rule belongs, a list where
        its categories or its values of your own are (only ever from plan.json changed by hand). Changes in value kept as a
        list answered /api/dataset with an error of the program, every page stayed empty; deleting a value of your own or a
        rule beside such an entry ended in one too -- "deleting always goes" did not hold there (third review of 3.18.0). The
        plan is calculated without them, and the next change of the area takes them out: no page shows such an entry, so it
        cannot be put right, only begun anew."""
        self.login(); self.run_and_wait()
        ds = self.call("/api/dataset")[1]
        P, row = ds["main_area"], "expenses/Wohnen"
        pm = ds["areas"][P]["plan_months"]
        plan = lambda: self.app.plan_all()["areas"].get(P)
        event = {"id": "e1", "text": "Dach", "kind": "expense", "amount": 500.0, "month": pm[2], "recurrence": "once", "active": True}
        rule = {"method": "fix", "amount": -900.0}
        for what, mine, change, after in (
                ("a row that is no rule: a rule taken out", {"rows": {row: "x"}}, {"row": row, "method": ""}, {}),
                ("... a value of your own taken out", {"rows": {row: "x", "income/Arbeitseinkommen": 7}}, {"row": row, "month": pm[1], "value": ""}, {}),
                ("a row's categories a list", {"rows": {row: dict(rule, categories=[1])}}, {"row": row, "category": "Wohnen / Miete", "month": pm[1], "value": ""}, {"rows": {row: rule}}),
                ("... a value set beside them", {"rows": {row: {"categories": [1]}}}, {"row": row, "month": pm[1], "value": 5}, {"rows": {row: {"amounts": {pm[1]: 5.0}}}}),
                ("a row's own values a list", {"rows": {row: dict(rule, amounts=[1, 2])}}, {"row": row, "month": pm[1], "value": ""}, {"rows": {row: rule}}),
                ("a category that is no rule, another's values a list", {"rows": {row: {"categories": {"Wohnen / Miete": 7, "Wohnen / Strom": {"amounts": [3]}}}}},
                 {"row": row, "category": "Wohnen / Miete", "month": pm[1], "value": ""}, {}),
                ("an event that is none: the one beside it taken out", {"events": ["x", event]}, {"event": {"id": "e1", "delete": True}}, {}),
                ("... one changed", {"events": [5, event, None]}, {"event": dict(event, amount=600)}, {"events": [dict(event, amount=600.0, date_from=None, after=None, date_to=None)]}),
                ("changes in value as a list", {"appreciation": [1]}, {"parameter": {"horizon_months": 12}}, {"horizon_months": 12}),
                ("a change in value, a loan and a default that are texts", {"appreciation": {"x": "y"}, "loans": {"z": 5}, "defaults": {"income": "x", "sonst": {}}},
                 {"parameter": {"horizon_months": 12}}, {"horizon_months": 12})):
            self.app.store.save("plan.json", {"areas": {P: copy.deepcopy(mine)}})
            code, raw, _ = self.call("/api/dataset", raw=True)
            b = json.loads(raw.decode())["areas"][P] if code == 200 else {}
            self.assertEqual((code, "error" in b, "plan_error" in b, bool(b.get("plan_months"))), (200, False, False, True), what)
            code, r = self.call("/api/plan", dict(change, area=P))
            self.assertEqual((code, r.get("ok"), plan()), (200, True, after), what)
        self.assertEqual(self.call("/api/plan", {"area": P, "reset_flag": True})[0], 200)

    def test_a_refused_planning_change_names_the_entry_that_is_wrong(self):
        """Before every save the area's whole planning is checked (what is saved, a backup reads back). An entry that does not
        fit -- none can come in through the requests any more; here: kept from before -- stood in the way of every change,
        the deleting of a second such entry included, with "invalid request: planning" and nothing said which. Taking something
        out always goes (an event, a rule, a value of your own), so does putting one of them right while another waits; any
        other change is refused naming the entry -- and "Plan zurücksetzen" clears everything, as ever."""
        import i18n
        import service
        self.login(); self.run_and_wait()
        P = self.call("/api/dataset")[1]["main_area"]
        plan = lambda: self.app.plan_all()["areas"].get(P) or {}
        event = lambda i, **kw: dict({"id": "e%d" % i, "text": "Dach %d" % i, "kind": "expense", "amount": 500.0, "month": "2027-03", "recurrence": "monthly", "active": True}, **kw)
        kept = {"events": [event(1, month="2027-Q1"), event(2, month="03/2027"), event(3, date_to="12/2027")],
                "rows": {"expenses/Wohnen": {"increase_percent_pa": 1500, "amounts": {"2027-02": 1e20, "2027-04": -900.0},
                                             "categories": {"Wohnen / Miete": {"method": "fix", "amount": 1e20}}}}}
        self.app.store.save("plan.json", {"areas": {P: kept}})
        self.assertEqual(service._plan_faults(kept), ["Zeile Wohnen – 1500", "Zeile Wohnen – 1e+20", "Zeile Wohnen › Wohnen / Miete – 1e+20",
                                                      "Ereignis: Dach 1 – 2027-Q1", "Ereignis: Dach 2 – 03/2027", "Ereignis: Dach 3 – 12/2027"])
        # the planning is calculated all the same (what is unreadable does not count) -- nothing on the page tells of it
        b = self.call("/api/dataset")[1]["areas"][P]
        self.assertEqual(("plan_error" in b, "error" in b), (False, False))
        # another change: refused, naming the first entry that does not fit -- nothing saved
        for change in ({"area": P, "parameter": {"horizon_months": 36}}, {"area": P, "event": {"text": "Neu", "kind": "expense", "amount": 5, "month": "2027-05"}},
                       {"area": P, "row": "income/Arbeitseinkommen", "method": "fix", "amount": "5000"}, {"area": P, "row": "expenses/Wohnen", "month": "2027-06", "value": "-950"}):
            code, r = self.call("/api/plan", change)
            self.assertEqual((code, r.get("error")), (400, "Planung: „Zeile Wohnen – 1500“ lässt sich nicht lesen. Berichtige oder lösche diesen Eintrag – "
                                                      "vorher nimmt Kontor in diesem Bereich keine andere Änderung an."), change)
        self.assertEqual(plan(), kept)
        # taking out always goes: an event (another unreadable one beside it), a value of your own, a rule
        self.assertEqual(self.call("/api/plan", {"area": P, "event": {"id": "e2", "delete": True}})[0], 200)
        self.assertEqual([e["id"] for e in plan()["events"]], ["e1", "e3"])
        self.assertEqual(self.call("/api/plan", {"area": P, "row": "expenses/Wohnen", "month": "2027-04", "value": ""})[0], 200)       # (a readable one: out as well)
        self.assertEqual(plan()["rows"]["expenses/Wohnen"]["amounts"], {"2027-02": 1e20})
        self.assertEqual(self.call("/api/plan", {"area": P, "row": "expenses/Wohnen", "category": "Wohnen / Miete", "method": "", "amount": ""})[0], 200)
        self.assertNotIn("categories", plan()["rows"]["expenses/Wohnen"])
        # putting one right while others wait: taken -- each step leaves fewer of them
        self.assertEqual(self.call("/api/plan", {"area": P, "row": "expenses/Wohnen", "increase": "15"})[0], 200)
        self.assertEqual(self.call("/api/plan", {"area": P, "event": {"id": "e3", "text": "Dach 3", "kind": "expense", "amount": 500, "month": "2027-03", "recurrence": "monthly",
                                                                      "date_to": "2027-12"}})[0], 200)
        self.assertEqual(service._plan_faults(plan()), ["Zeile Wohnen – 1e+20", "Ereignis: Dach 1 – 2027-Q1"])
        self.assertEqual(self.call("/api/plan", {"area": P, "parameter": {"horizon_months": 36}})[1]["error"].split("“")[0], "Planung: „Zeile Wohnen – 1e+20")
        self.assertEqual(self.call("/api/plan", {"area": P, "row": "expenses/Wohnen", "clear_all_overrides": True})[0], 200)
        self.assertEqual(self.call("/api/plan", {"area": P, "parameter": {"horizon_months": 36}})[1]["error"].split("“")[0], "Planung: „Ereignis: Dach 1 – 2027-Q1")
        self.assertEqual(self.call("/api/plan", {"area": P, "event": {"id": "e1", "delete": True}})[0], 200)
        self.assertEqual(self.call("/api/plan", {"area": P, "parameter": {"horizon_months": 36}})[0], 200)       # in form again: everything goes
        self.assertEqual(plan(), {"horizon_months": 36, "rows": {"expenses/Wohnen": {"increase_percent_pa": 15.0}},
                                  "events": [event(3, date_to="2027-12", date_from=None, after=None)]})
        self.assertTrue(service._plan_form(self.app.plan_all()))
        # the reset clears whatever is there, settings in no form at all included
        self.app.store.save("plan.json", {"areas": {P: {"events": "x", "rows": [1], "loans": 7}}})
        self.assertEqual(self.call("/api/plan", {"area": P, "parameter": {"horizon_months": 30}})[0], 200)       # (a part in no form at all: begun anew)
        self.assertEqual(plan(), {"horizon_months": 30})
        self.app.store.save("plan.json", {"areas": {P: [1, 2]}})
        self.assertEqual((self.call("/api/plan", {"area": P, "reset_flag": True})[0], plan()), (200, {}))
        # every kind of entry is named as the page names it, each value that does not fit; settings in form: nothing
        for a, want in (({"inflation_percent_pa": -150}, ["Inflation (% p.a.) – -150"]), ({"horizon_months": "viele"}, ["Horizont (Monate) – viele"]),
                        ({"fi_real_return_percent": 5000}, ["fi_real_return_percent – 5000"]), ({"rows": []}, ["rows – list"]),
                        ({"rows": {"income/Arbeitseinkommen": {"amounts": {"2027-01": "x", "2027-02": 5.0, "2027-03": float("nan")}}}}, ["Zeile Arbeitseinkommen – x", "Zeile Arbeitseinkommen – nan"]),
                        ({"defaults": {"income": {"increase_percent_pa": -200}, "other": {}}}, ["Standard des Bereichs – -200", "Standard des Bereichs – other"]),
                        ({"loans": {"Darlehen Lindenstraße": {"interest_percent_pa": "nan", "payment": 1e17}}}, ["Darlehen Darlehen Lindenstraße – nan", "Darlehen Darlehen Lindenstraße – 1e+17"]),
                        ({"appreciation": {"Depot": {"percent_pa": -200, "share": None}}}, ["Wertentwicklung Depot – None", "Wertentwicklung Depot – -200"]),
                        ({"events": [{"month": "2027-03", "amount": "viel"}, 5, {"text": "Dach", "month": "03/2027", "date_to": "bald"}]},
                         ["Ereignis – viel", "Ereignis – 5", "Ereignis: Dach – bald", "Ereignis: Dach – 03/2027"]),
                        (5, ["Planung"]), ({}, []), (plan(), [])):
            self.assertEqual(service._plan_faults(a), want, a)
        try:
            i18n.set_lang("en")
            self.assertEqual(service._plan_fault({"events": [{"text": "Dach", "month": "03/2027"}]}), "Event: Dach – 03/2027")
        finally:
            i18n.set_lang("de")

    def test_plan_rules_ask_before_replacing(self):
        """A changed rule of the planning asks before it replaces what is yours beneath it: your values whose suggestion it changes
        (with the value that would come instead) and your rules further down that set what it changes -- kept, nothing of yours
        goes; replaced, they go. A planning model is the area's default for both sides; a category has its own rules and values;
        a rule saved again unchanged asks nothing."""
        import report
        self.login(); self.run_and_wait()
        code, ds = self.call("/api/dataset"); P = ds["main_area"]; fm = ds["areas"][P]["plan_months"]
        plan = lambda: self.app.plan_all()["areas"].get(P) or {}
        rows = lambda b: {s["name"] + "/" + z["row"]: z for s in b["cashflow"]["sections"] for z in s["rows"]}
        cat = rows(ds["areas"][P])["expenses/Lebenshaltung"]["details"][0]["category"]
        self.assertEqual(self.call("/api/plan", {"area": P, "row": "expenses/Wohnen", "method": "fix", "amount": "-1500"})[0], 200)
        self.assertEqual(self.call("/api/plan", {"area": P, "row": "expenses/Lebenshaltung", "category": cat, "month": fm[1], "value": "-650"})[0], 200)
        code, ds = self.call("/api/dataset")
        z = rows(ds["areas"][P])["expenses/Lebenshaltung"]
        self.assertEqual((z["details"][0]["plan"]["amounts"][fm[1]], z["details"][0]["plan"]["overwritten"]), (-650.0, [fm[1]]))
        self.assertEqual(z["plan"]["amounts"][fm[1]], round(sum(d["plan"]["amounts"][fm[1]] for d in z["details"]), 2))
        # a planning model above both: asked first, nothing saved
        code, r = self.call("/api/plan", {"area": P, "model": "prev_year", "conflicts": "ask"})
        self.assertEqual((code, r["ok"]), (200, False))
        self.assertEqual([(x["row"], x["category"], x["own"]) for x in r["conflicts"]["rules"]], [("expenses/Wohnen", None, {"method": "fix", "amount": -1500.0})])
        self.assertEqual({k: r["conflicts"]["rules"][0]["new"][k] for k in ("method", "from", "increase")}, {"method": "prev_year", "from": "area", "increase": 0.0})
        v = r["conflicts"]["values"]
        self.assertEqual([(x["row"], x["category"], x["month"], x["own"]) for x in v], [("expenses/Lebenshaltung", cat, fm[1], -650.0)])
        self.assertNotIn(v[0]["new"], (-650.0, None))
        self.assertNotIn("defaults", plan())
        # kept: the model counts, your rule and your value stay
        self.assertTrue(self.call("/api/plan", {"area": P, "model": "prev_year", "conflicts": "keep"})[1]["ok"])
        self.assertEqual(plan()["defaults"], report.PLAN_MODELS["prev_year"])
        self.assertEqual((plan()["rows"]["expenses/Wohnen"]["method"], plan()["rows"]["expenses/Lebenshaltung"]["categories"][cat]["amounts"]), ("fix", {fm[1]: -650.0}))
        self.assertEqual(self.call("/api/dataset")[1]["areas"][P]["plan"]["model"], "prev_year")
        # replaced: both go -- only with the list you were shown (without it: nothing)
        code, r = self.call("/api/plan", {"area": P, "model": "even", "conflicts": "replace"})
        self.assertEqual(code, 400, r); self.assertEqual(plan()["defaults"], report.PLAN_MODELS["prev_year"])
        shown = self.call("/api/plan", {"area": P, "model": "even", "conflicts": "ask"})[1]["conflicts"]
        self.assertTrue(self.call("/api/plan", {"area": P, "model": "even", "conflicts": "replace", "confirmed": shown})[1]["ok"])
        self.assertNotIn("rows", plan()); self.assertEqual(self.call("/api/dataset")[1]["areas"][P]["plan"]["model"], "even")
        # the same model again: nothing changes, nothing asked
        self.assertTrue(self.call("/api/plan", {"area": P, "model": "even", "conflicts": "ask"})[1]["ok"])
        # a position's rule above a category's rule
        self.call("/api/plan", {"area": P, "row": "expenses/Lebenshaltung", "category": cat, "increase": "0"})
        code, r = self.call("/api/plan", {"area": P, "row": "expenses/Lebenshaltung", "increase": "5", "conflicts": "ask"})
        self.assertEqual([(x["row"], x["category"], x["own"], x["new"]["increase"]) for x in r["conflicts"]["rules"]], [("expenses/Lebenshaltung", cat, {"increase_percent_pa": 0.0}, 5.0)])
        self.call("/api/plan", {"area": P, "row": "expenses/Lebenshaltung", "increase": "5", "conflicts": "keep"})
        self.assertEqual(plan()["rows"]["expenses/Lebenshaltung"], {"increase_percent_pa": 5.0, "categories": {cat: {"increase_percent_pa": 0.0}}})
        self.assertTrue(self.call("/api/plan", {"area": P, "row": "expenses/Lebenshaltung", "increase": "5", "conflicts": "ask"})[1]["ok"])
        # the area's default from the parameters: what it already is asks nothing; another method asks about the rules beneath
        same = {"income": {"method": "rolling12", "increase": ""}, "expenses": {"method": "rolling12", "increase": ""}}
        self.assertTrue(self.call("/api/plan", {"area": P, "defaults": same, "parameter": {"horizon_months": 30}, "conflicts": "ask"})[1]["ok"])
        self.assertEqual(plan()["horizon_months"], 30)
        code, r = self.call("/api/plan", {"area": P, "defaults": {"expenses": {"increase": "0"}}, "conflicts": "ask"})
        # (the category's own 0 % is what the new default sets anyway: no conflict, it stays)
        self.assertEqual([(x["row"], x["category"]) for x in r["conflicts"]["rules"]], [("expenses/Lebenshaltung", None)])
        self.call("/api/plan", {"area": P, "defaults": {"expenses": {"increase": "0"}}, "conflicts": "replace", "confirmed": r["conflicts"]})
        self.assertEqual(plan()["rows"], {"expenses/Lebenshaltung": {"categories": {cat: {"increase_percent_pa": 0.0}}}})
        self.assertEqual(plan()["defaults"]["expenses"], {"method": "rolling12", "increase_percent_pa": 0.0})
        for bad in ({"row": "expenses/Wohnen", "method": "magic"}, {"model": "magic"}, {"defaults": {"income": {"method": "fix"}}}):
            self.assertEqual(self.call("/api/plan", dict(bad, area=P))[0], 400, bad)

    def test_the_income_default_plans_interest_and_dividends(self):
        """Interest and dividends received stand under investing (DRS 21) and are planned like income: your rule and values for
        the row count under its key there, the area's default for income plans the row (and asks about your rule for it), the
        one for expenses does not reach it."""
        y, m = 2025, 1
        while date(y, m, 1) <= TODAY:
            MockBridge.state["txs"].append(F.tx("priv.giro", date(y, m, 15), 100.0, "Broker", "Dividende", "Einnahmen\\Kapitalerträge"))
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        self.login(); self.run_and_wait()
        code, ds = self.call("/api/dataset"); P = ds["main_area"]; fm = ds["areas"][P]["plan_months"]
        plan = lambda: self.app.plan_all()["areas"].get(P) or {}
        row = lambda: next(z for s in self.call("/api/dataset")[1]["areas"][P]["cashflow"]["sections"] if s["name"] == "investing"
                           for z in s["rows"] if z["row"] == "Kapitalerträge")
        self.assertNotIn("Kapitalerträge", [z["row"] for s in ds["areas"][P]["cashflow"]["sections"] if s["name"] == "income" for z in s["rows"]])
        self.assertEqual(self.call("/api/plan", {"area": P, "row": "investing/Kapitalerträge", "method": "fix", "amount": "200", "increase": "0"})[0], 200)
        self.assertEqual(self.call("/api/plan", {"area": P, "row": "investing/Kapitalerträge", "months": {fm[3]: "999", fm[1]: "150"}})[0], 200)
        self.assertEqual(plan()["rows"], {"investing/Kapitalerträge": {"method": "fix", "amount": 200.0, "increase_percent_pa": 0.0,
                                                                      "amounts": {fm[3]: 999.0, fm[1]: 150.0}}})
        z = row()
        self.assertEqual([z["plan"]["amounts"][k] for k in fm[:4]], [200.0, 150.0, 200.0, 999.0])
        # the area's defaults: income's plans the row -- your rule beneath it is asked about; expenses' does not reach it
        code, r = self.call("/api/plan", {"area": P, "defaults": {"expenses": {"method": "rolling6"}}, "conflicts": "ask"})
        self.assertNotIn("investing/Kapitalerträge", [x["row"] for x in (r.get("conflicts") or {}).get("rules", [])])
        code, r = self.call("/api/plan", {"area": P, "defaults": {"income": {"method": "rolling6"}}, "conflicts": "ask"})
        self.assertIn("investing/Kapitalerträge", [x["row"] for x in r["conflicts"]["rules"]])
        # a reset of its own values: gone, the rule stays
        self.call("/api/plan", {"area": P, "row": "investing/Kapitalerträge", "clear_all_overrides": True})
        self.assertEqual(plan()["rows"], {"investing/Kapitalerträge": {"method": "fix", "amount": 200.0, "increase_percent_pa": 0.0}})
        self.assertEqual(row()["plan"]["amounts"][fm[3]], 200.0)

    def test_plan_keeps_or_replaces_exactly_what_was_shown(self):
        """Behalten/Ersetzen act on exactly the list that was shown: changed meanwhile (here: a longer horizon brings another value of
        yours under the rule), nothing is done. An amount lives only with a method that uses it; a rule the change would set
        anyway is no conflict."""
        self.login(); self.run_and_wait()
        code, ds = self.call("/api/dataset"); P = ds["main_area"]
        plan = lambda: self.app.plan_all()["areas"].get(P) or {}
        cat = next(z for s in ds["areas"][P]["cashflow"]["sections"] for z in s["rows"] if z["row"] == "Wohnen")["details"][0]["category"]
        self.call("/api/plan", {"area": P, "parameter": {"horizon_months": 6}})
        pm = self.call("/api/dataset")[1]["areas"][P]["plan_months"]
        far = "%d-07" % (int(pm[-1][:4]) + 1)
        for m in (pm[1], far):
            self.call("/api/plan", {"area": P, "row": "expenses/Wohnen", "category": cat, "month": m, "value": "-1600"})
        code, r = self.call("/api/plan", {"area": P, "model": "prev_year", "conflicts": "ask"})
        shown = r["conflicts"]
        self.assertEqual([v["month"] for v in shown["values"]], [pm[1]])            # the far month lies beyond the plan: not under the rule
        self.call("/api/plan", {"area": P, "parameter": {"horizon_months": 30}})
        code, r = self.call("/api/plan", {"area": P, "model": "prev_year", "conflicts": "replace", "confirmed": shown})
        self.assertEqual(code, 400); self.assertIn("nichts geändert", r.get("error", "") + r.get("text", "") + json.dumps(r, ensure_ascii=False))
        self.assertEqual(plan()["rows"]["expenses/Wohnen"]["categories"][cat]["amounts"], {pm[1]: -1600.0, far: -1600.0}); self.assertNotIn("defaults", plan())
        code, r = self.call("/api/plan", {"area": P, "model": "prev_year", "conflicts": "ask"})
        self.assertEqual(sorted(v["month"] for v in r["conflicts"]["values"]), [pm[1], far])
        self.assertTrue(self.call("/api/plan", {"area": P, "model": "prev_year", "conflicts": "replace", "confirmed": r["conflicts"]})[1]["ok"])
        self.assertNotIn("rows", plan())
        # an amount only with a method that uses it: from fixed back to Ø 12 the page still sends the field -- it does not stay
        self.call("/api/plan", {"area": P, "row": "expenses/Wohnen", "method": "fix", "amount": "-300", "increase": ""})
        self.call("/api/plan", {"area": P, "row": "expenses/Wohnen", "method": "rolling12", "amount": "-300", "increase": ""})
        self.assertEqual(plan()["rows"]["expenses/Wohnen"], {"method": "rolling12"})
        # the area's default changes to what a row already has: that row's rule is no conflict, nothing asked
        self.call("/api/plan", {"area": P, "row": "expenses/Wohnen", "method": "rolling6"})
        code, r = self.call("/api/plan", {"area": P, "defaults": {"expenses": {"method": "rolling6"}}, "conflicts": "ask"})
        self.assertTrue(r["ok"]); self.assertEqual(plan()["rows"]["expenses/Wohnen"], {"method": "rolling6"})

    def test_equity_ratio(self):
        """Equity ratio looking through the companies: own debts plus the share of each linked company's debts; the partners'
        capital accounts are equity, never debts; nothing estimated."""
        self.login(); self.run_and_wait()
        code, ds = self.call("/api/dataset")
        P, A = F.uid("priv"), F.uid("ga")
        priv = ds["areas"][P]["balance"]["equity_ratio"]["months"]; alpha = ds["areas"][A]["balance"]["equity_ratio"]["months"]
        mk = sorted(priv)[-2]; e = priv[mk]; ea = alpha[mk]
        self.assertEqual(e["nw"], ds["areas"][P]["balance"]["net_worth"][mk]); self.assertEqual(e["capital_amount"], 0)
        self.assertEqual([f["name"] for f in e["businesses"]], ["Alpha GbR", "Beta GbR"])
        fa = e["businesses"][0]; self.assertAlmostEqual(fa["share"], 0.4); self.assertAlmostEqual(fa["debts"], ea["own"], 2)
        self.assertAlmostEqual(fa["pro_rata"], round(0.4 * ea["own"], 2), 2)
        self.assertAlmostEqual(e["debts"], e["own"] + sum(f["pro_rata"] for f in e["businesses"]), 2)
        self.assertAlmostEqual(e["quote"], round(e["equity_value"] / (e["equity_value"] + e["debts"]), 4), 4)
        # in the company: the partners' capital accounts are equity (added back), not debts
        self.assertNotIn("Kapitalkonto A", [k[0] for k in ea["accounts"]]); self.assertGreater(ea["capital_amount"], 0)
        self.assertAlmostEqual(ea["equity_value"], ds["areas"][A]["balance"]["net_worth"][mk] + ea["capital_amount"], 2)
        self.assertEqual(ds["areas"][P]["balance"]["equity_ratio"]["without_lookthrough"], [])

    def test_immobilien_api_plan_tax_export(self):
        self.login(); self.run_and_wait()
        code, r = self.call("/api/properties/template"); self.assertEqual(r["inputs"]["name"], "Neues Objekt")
        code, r = self.call("/api/properties/calculate", {"inputs": GA_EINGABEN, "without_months": True})
        self.assertEqual(code, 200); self.assertNotIn("months", r); self.assertEqual(r["years"][0]["cashflow"], 5741.0)
        self.assertEqual(self.call("/api/properties/calculate", {"inputs": {"purchase_price": "abc"}})[0], 400)
        # Objekt anlegen, Kalkulation speichern, zweites Szenario, aktiv wechseln
        code, r = self.call("/api/properties", {"action": "create", "name": "Parkweg", "area": F.uid("ga"), "category": "Vermietung \\ Parkweg",
                                                "property_account": F.uid("ga.immo") + " | Immobilie Parkweg"})
        self.assertEqual(code, 200); iid = r["property"]["id"]
        code, r = self.call("/api/properties", {"action": "calc_save", "id": iid, "calc": {"name": "Basis", "inputs": GA_EINGABEN}})
        self.assertEqual(code, 200); k1 = r["property"]["calcs"][0]; self.assertTrue(k1["active"])
        var = copy.deepcopy(GA_EINGABEN); var["rent"]["net_rent_month"] = 9500
        code, r = self.call("/api/properties", {"action": "calc_save", "id": iid, "calc": {"name": "Mehr Miete", "inputs": var}})
        k2 = r["property"]["calcs"][1]; self.assertFalse(k2["active"])
        self.assertEqual(self.call("/api/properties", {"action": "calc_save", "id": iid, "calc": {"name": "kaputt", "inputs": {"purchase_price": -5}}})[0], 400)
        code, r = self.call("/api/properties", {"action": "update", "id": iid, "in_planning": True, "loan_accounts": {"Verkäuferdarlehen": F.uid("ga.vd") + " | Verkäuferdarlehen"}})
        self.assertTrue(r["report"])
        code, ds = self.call("/api/dataset")
        im = [x for x in ds["real_estate"] if x["id"] == iid][0]
        self.assertEqual(im["figures"]["depreciation_year"], 21882.0); self.assertTrue(im["in_planning"])
        self.assertEqual(len(im["calcs"]), 2)
        # Soll/Ist: Mieteinnahmen 2026 aus Umsaetzen (9.500 x 11 Monate bis Nov) gegen Kalkulation
        si = {x["year"]: x for x in im["target_actual"]}
        self.assertEqual(si[2026]["rent_target"], 108000.0); self.assertEqual(si[2026]["rent_actual"], 9500.0 * 11)
        self.assertEqual(si[2026]["costs_actual"], -800.0 * 11); self.assertEqual(si[2026]["remaining_debt_target"], 1164000.0)
        self.assertGreater(si[2026]["remaining_debt_actual"], 0)          # what is owed, above zero like the calculation's
        # Planung der GbR: Mietzeile folgt der Kalkulation, Darlehenssaldo folgt der Kalkulation, Ausschuettung als Entnahme
        gbr = ds["areas"][F.uid("ga")]; fm = gbr["plan_months"]
        ez = [z for z in [s for s in gbr["cashflow"]["sections"] if s["name"] == "income"][0]["rows"] if z.get("property_name") == "Parkweg"][0]
        self.assertEqual(ez["plan"]["method"], "property"); self.assertEqual(ez["plan"]["amounts"][fm[0]], 9800.0)   # NKM + Umlage
        jan27 = [m for m in fm if m == "2027-01"][0]
        self.assertEqual(ez["plan"]["amounts"][jan27], 9980.0)        # 9000 x 1,02 + 800
        pr = {r["id"]: r for r in gbr["balance"]["projection"]["rows"]}
        self.assertEqual(pr[F.uid("ga.vd")]["amounts"]["2026-12"], -1164000.0)
        # the value goes on from what the property's account shows (1,500,000 at the end of November, never adjusted) with the
        # calculation's growth -- not from the calculation's own value, 25,000 higher by then (a jump nobody booked: 3.17.87)
        self.assertEqual(round(pr[F.uid("ga.immo")]["amounts"]["2026-12"]), round(1500000 * 1.02 ** (1 / 12)))
        inv = [z for z in [s for s in gbr["cashflow"]["sections"] if s["name"] == "financing"][0]["rows"] if z["row"] == "Einlagen/Entnahmen Gesellschafter"]
        self.assertTrue(inv); self.assertLess(sum(inv[0]["plan"]["amounts"].values()), 0)
        # Steuer: AfA aus der Kalkulation, wenn nicht manuell eingetragen
        code, cfg = self.call("/api/config"); cfg["tax"]["depreciation"] = {}
        self.assertEqual(self.call("/api/config", {"config": cfg}, method="PUT")[0], 200)
        self.call("/api/report", {})
        code, ds = self.call("/api/dataset")
        ent = [e for e in ds["tax"]["entities"] if e["uuid"] == F.uid("ga")][0]
        self.assertEqual(ent["years"]["2026"]["properties_list"]["Parkweg"]["depreciation"], 21882.0)
        self.assertEqual(ent["years"]["2026"]["properties_list"]["Parkweg"].get("depreciation_source"), "calc")
        # Szenario aktiv wechseln -> andere Miete in der Planung; Szenario loeschen
        code, r = self.call("/api/properties", {"action": "calc_activate", "id": iid, "calc_id": k2["id"]})
        code, ds = self.call("/api/dataset"); gbr = ds["areas"][F.uid("ga")]
        ez = [z for z in [s for s in gbr["cashflow"]["sections"] if s["name"] == "income"][0]["rows"] if z.get("property_name") == "Parkweg"][0]
        self.assertEqual(ez["plan"]["amounts"][fm[0]], 10300.0)   # 9.500 + 800
        code, r = self.call("/api/properties", {"action": "calc_delete", "id": iid, "calc_id": k2["id"]})
        self.assertTrue(r["property"]["calcs"][0]["active"])
        # Excel-Export der Kalkulation
        code, data, hdr = self.call("/api/export/property.xlsx?id=%s" % iid, raw=True)
        self.assertEqual(code, 200); self.assertIn("spreadsheetml", hdr["Content-Type"])
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertEqual(sum(1 for n in z.namelist() if n.startswith("xl/worksheets/sheet")), 4)
        self.assertEqual(self.call("/api/export/property.xlsx?id=nix", raw=True)[0], 404)
        # Dokumente: Verknuepfung zu einer Datei (bleibt liegen), fehlende Datei abgewiesen, Status
        doc = os.path.join(self.dir, "Kaufvertrag.pdf")
        with open(doc, "wb") as f:
            f.write(b"%PDF-1.4 vertrag")
        code, r = self.call("/api/properties", {"action": "doc_add", "id": iid, "title": "Kaufvertrag", "kind": "Vertrag", "path": doc})
        self.assertEqual(code, 200); self.assertEqual(r["property"]["documents"][0]["path"], doc)
        self.assertEqual(self.call("/api/properties", {"action": "doc_add", "id": iid, "path": doc + ".lacking"})[0], 400)
        did = self.call("/api/config")[1]["real_estate"][0]["documents"][0]["id"]
        code, r = self.call("/api/properties", {"action": "doc_remove", "id": iid, "document_id": did})
        self.assertEqual(r["property"]["documents"], []); self.assertTrue(os.path.isfile(doc))
        # Paket enthaelt Immobilien; Objekt loeschen
        code, data, hdr = self.call("/api/package/export?name=I", raw=True)
        self.assertEqual(len(json.loads(data.decode())["config"]["real_estate"]), 1)
        code, r = self.call("/api/properties", {"action": "delete", "id": iid}); self.assertTrue(r["ok"])
        self.assertEqual(self.call("/api/config")[1]["real_estate"], [])
        # Datei-Dialoge nur am Mac
        code, r = self.call("/api/file/choose", {"kind": "file"})
        self.assertIn(code, (400, 403))

    def test_every_scenario_of_a_property_has_its_own_id(self):
        """Scenarios saved at any moment get ids of their own (count plus clock gave the second one the first one's id when
        it was saved 999 seconds later -- "Szenario löschen" then took both); one deleted, the next id is free again."""
        import service
        from datetime import datetime

        class At(datetime):
            stamp = 0

            @classmethod
            def now(cls, tz=None):
                return datetime.fromtimestamp(cls.stamp, tz)
        self.login(); self.run_and_wait()
        iid = self.call("/api/properties", {"action": "create", "name": "Parkweg", "area": F.uid("ga")})[1]["property"]["id"]
        base = int(time.time()) // 1000 * 1000
        for name, stamp in (("Basis", base + 5), ("Mehr Miete", base + 1004), ("Weniger Miete", base + 1004)):
            At.stamp = stamp
            with mock.patch.object(service, "datetime", At):
                code, r = self.call("/api/properties", {"action": "calc_save", "id": iid, "calc": {"name": name, "inputs": GA_EINGABEN}})
            self.assertEqual(code, 200)
        calcs = r["property"]["calcs"]
        self.assertEqual([c["id"] for c in calcs], ["k1", "k2", "k3"])
        code, r = self.call("/api/properties", {"action": "calc_delete", "id": iid, "calc_id": "k2"})
        self.assertEqual([c["name"] for c in r["property"]["calcs"]], ["Basis", "Weniger Miete"])
        code, r = self.call("/api/properties", {"action": "calc_delete", "id": iid, "calc_id": "k3"})
        code, r = self.call("/api/properties", {"action": "calc_save", "id": iid, "calc": {"name": "Neu", "inputs": GA_EINGABEN}})
        self.assertEqual([c["id"] for c in r["property"]["calcs"]], ["k1", "k2"])

    def test_category_renamed_in_moneymoney(self):
        """Renamed in MoneyMoney: your cash flow position follows -- also when "check" (not a sync) reads the new names first --
        and all transactions are read again."""
        self.login(); self.run_and_wait()
        cfg = copy.deepcopy(self.app.config); cfg["cashflow"]["positions"] = {"Einnahmen / Gehalt": "other_income"}; self.app.save_config(cfg)
        orig = MockBridge.export_categories

        def renamed(b):
            out = orig(b)
            for c in out:
                if c["name"] == "Gehalt":
                    c["name"] = "Lohn"
            return out
        MockBridge.export_categories = renamed
        try:
            for t in MockBridge.state["txs"]:
                if t.get("categoryPath") == "Einnahmen\\Gehalt":
                    t["categoryPath"], t["category"] = "Einnahmen\\Lohn", "Lohn"
            code, r = self.call("/api/check", {})
            self.assertEqual(code, 200)
            self.assertEqual(self.app.config["cashflow"]["positions"], {"Einnahmen / Lohn": "other_income"})
            self.assertFalse(self.app.ledger.incremental)                                   # everything read again
            self.assertFalse([t for t in self.app.ledger.txs if t.category_path == "Einnahmen\\Gehalt"])
            self.assertEqual({c["name"] for c in self.store.load("state.json")["categories_raw"]} & {"Lohn", "Gehalt"}, {"Lohn"})
        finally:
            MockBridge.export_categories = orig

    def test_saving_with_a_deleted_account(self):
        """An account deleted in MoneyMoney still has a position in the settings: saving something else works, the entry goes."""
        self.login(); self.run_and_wait()
        code, cfg = self.call("/api/config")
        gone = "0d8ae4d1-0000-4000-8000-000000000000 | Gibt es nicht mehr"
        cfg["balance"].setdefault("roles", {})[gone] = "participations"; cfg["balance"].setdefault("history_source", {})[gone] = "balances"
        self.app.save_config(cfg)
        code, cfg = self.call("/api/config"); self.assertIn(gone, cfg["balance"]["roles"])
        code, r = self.call("/api/config", {"config": cfg}, method="PUT")
        self.assertEqual(code, 200, r)
        self.assertNotIn(gone, r["config"]["balance"]["roles"]); self.assertNotIn(gone, r["config"]["balance"]["history_source"])

    def test_categories_that_make_no_sense_and_fine_as_is(self):
        """Auffällig: one "Miete" among bakery purchases shows up (counted in the tab of Offen); "Passt so" takes it out while it
        keeps that category; nothing is written to MoneyMoney (made-up shop)."""
        for i in range(8):
            MockBridge.state["txs"].append(F.tx("priv.giro", date(2026, 3, 1) + timedelta(days=i), -4.0 - i, "Bäckerei Sonnenkorn", "Brot", "Lebensmittel"))
        odd = F.tx("priv.giro", date(2026, 3, 20), -6.5, "Bäckerei Sonnenkorn", "Brot", "Wohnen\\Miete")
        MockBridge.state["txs"].append(odd)
        MockBridge.extra_cats = [("Lebensmittel", 0, False, {})]            # (only categories that exist in MoneyMoney count)
        self.login(); self.run_and_wait()
        code, r = self.call("/api/categories/doubts")
        self.assertEqual(code, 200)
        g = next(g for g in r["groups"] if g["name"] == "Bäckerei Sonnenkorn")
        self.assertEqual((g["ids"], g["category"], g["proposal"], g["level"]), ([odd["id"]], "Wohnen / Miete", "Lebensmittel", "high"))
        self.assertEqual(self.call("/api/categories/unassigned")[1]["doubts"], r["groups_total"])
        self.assertEqual(self.call("/api/categories/doubts", {"ok": [odd["id"]]})[0], 200)
        self.assertNotIn(odd["id"], [i for g in self.call("/api/categories/doubts")[1]["groups"] for i in g["ids"]])
        self.assertEqual(categorize.load(self.store)["doubt_ok"], {str(odd["id"]): "Wohnen / Miete"})
        from service import _categories_form
        self.assertTrue(_categories_form(categorize.load(self.store)))                                 # (a backup with it is read back)
        self.assertFalse(_categories_form(dict(categorize.load(self.store), doubt_ok={"1": 2})))
        self.assertFalse([w for b in MockBridge.instances for w in b.written if w[0] == "set"])          # no category written

    def test_kontor_kategorien_und_konten_zuordnung(self):
        import mm_categories
        self.login(); self.run_and_wait()
        cfg = copy.deepcopy(self.app.config); cfg.setdefault("moneymoney", {})["allow_categorize"] = True; self.app.save_config(cfg)
        MockBridge.extra_cats = [("Haushalt", 0, True, {}), ("Werkzeug", 1, False, {})]
        self.app.categories_raw = mm_categories.with_paths(MockBridge().export_categories())
        code, k = self.call("/api/categories/positions")
        self.assertEqual(code, 200); self.assertNotIn("baum", k); self.assertNotIn("rules", k)
        self.assertGreater({r["path"]: r for r in k["categories"]}["Lebensmittel"]["count_all"], 0)
        # Offene Umsaetze: Baumarkt (ohne Kategorie) als Gruppe -- ein Vorschlag, aber nie "wahrscheinlich" ohne eigene Vergangenheit; Vorschlaege
        # ordnen nie selbst zu (alle Jahre)
        self.call("/api/categories/areas", {"period": {"from": "", "to": ""}, "wait": True})
        code, off = self.call("/api/categories/unassigned")
        self.assertTrue(off["open"] >= 20)
        g = [x for x in off["groups"] if x["name"] == "Baumarkt"][0]
        self.assertNotEqual(g["level"], "high"); self.assertEqual(sum(off["levels"].values()), off["groups_total"])
        code, ds = self.call("/api/dataset")
        self.assertEqual(set(ds["categories"]["total"]) - {"moneymoney", "without"}, set())
        # zwei zuordnen -> in MoneyMoney; danach Vorschlag fuer den Rest (nur Vorschlag) und eine Regel fuer MoneyMoney
        code, r = self.call("/api/categories/assign", {"ids": g["ids"][:2], "category": "Haushalt / Werkzeug", "wait": True})
        self.assertEqual((code, r["count"], r["mm"]["written"]), (200, 2, 2)); self.assertTrue(r["report"])
        code, off2 = self.call("/api/categories/unassigned")          # learned right after assigning: suggestion for the rest
        g2 = [x for x in off2["groups"] if x["name"] == "Baumarkt"][0]
        self.assertEqual((g2["count"], g2["proposal"]), (g["count"] - 2, "Haushalt / Werkzeug"))
        self.assertIn("party", [w["k"] for w in g2["why"]]); self.assertIn(g2["level"], ("high", "medium"))         # 2 of 2: probable at least
        code, ds = self.call("/api/dataset")
        az = [s["rows"] for s in ds["areas"][ds["main_area"]]["cashflow"]["sections"] if s["name"] == "expenses"][0]
        lh = {d["category"]: d for d in [z for z in az if z["row"] == "Lebenshaltung"][0]["details"]}
        self.assertIn("Haushalt / Werkzeug", lh)                                            # in its position ...
        self.assertIn("", lh)                                                               # ... the rest estimated (learned), not in MoneyMoney
        code, pr = self.call("/api/categories/proposals")
        v = [x for x in pr["proposals"] if x["category"] == "Haushalt / Werkzeug"]
        self.assertEqual(len(v), 1); self.assertEqual(v[0]["phrase"], 'name:"Baumarkt"')
        self.assertEqual((v[0]["yours"], v[0]["hits"], v[0]["open"]), (2, g["count"], g["count"] - 2))
        self.assertEqual(self.call("/api/categories/proposals", {"done_items": v[0]["key"]})[0], 200)
        self.assertFalse([x for x in self.call("/api/categories/proposals")[1]["proposals"] if x["key"] == v[0]["key"]])
        self.assertFalse([w for b in MockBridge.instances for w in b.written if w[0] == "set" and w[1] not in g["ids"][:2] and w[2] is not None])
        # die alten Endpunkte gibt es nicht mehr
        for path in ("/api/categories/rule", "/api/categories/tree", "/api/categories/learn", "/api/categories/legacy"):
            self.assertEqual(self.call(path, {})[0], 404)
        # Kontenzuordnung: alle Konten 'neu', nach Bestaetigung nicht mehr; Konto explizit in anderen Bereich
        code, ds = self.call("/api/dataset")
        self.assertTrue(len(ds["accounts_new"]) >= 10); self.assertTrue(any("ohne bestätigte Zuordnung" in w for w in ds["warnings"]))
        neu = {k["uuid"]: k for k in ds["accounts_new"]}
        self.assertEqual(neu[F.uid("priv.depot")]["area"], F.uid("priv")); self.assertEqual(neu[F.uid("priv.depot")]["position"], "securities")
        code, cfg = self.call("/api/config")
        cfg["balance"]["accounts_mapping"] = {k["uuid"] + " | " + k["name"]: {"area": k["area"], "position": "", "confirmed": True} for k in ds["accounts_new"]}
        cfg["balance"]["accounts_mapping"][F.uid("priv.immo") + " | Immobilie Lindenstraße"] = {"area": F.uid("ga"), "position": "real_estate", "confirmed": True}
        self.assertEqual(self.call("/api/config", {"config": cfg}, method="PUT")[0], 200)
        self.call("/api/report/rebuild", {})
        code, ds = self.call("/api/dataset")
        self.assertEqual(ds["accounts_new"], [])
        # bestaetigte Konten ohne feste Position ("auto" aus aelterer Einrichtung) werden auf den erkannten Wert festgelegt
        zu = store_cfg = self.store.load("config.json")["balance"]
        self.assertTrue(all(z["position"] in core.ROLES for z in zu["accounts_mapping"].values()))
        self.assertEqual(zu["accounts_mapping"][F.uid("priv.giro") + " | Hausbank Giro"]["position"], "cash")
        self.assertEqual(store_cfg["history_source"][F.uid("priv.depot") + " | Depot"], "balances")
        # Umbenennen und anderer Kontotyp in MoneyMoney verschieben die Position nicht mehr
        giro = [a for a in MockBridge.state["accounts"] if a["uuid"] == F.uid("priv.giro")][0]
        giro["name"], giro["type"] = "Hausbank Darlehen", "Darlehenskonto"
        self.run_and_wait()
        code, k = self.call("/api/accounts")
        self.assertEqual([x for x in k["accounts"] if x["uuid"] == F.uid("priv.giro")][0]["role"], "cash")
        giro["name"], giro["type"] = "Hausbank Giro", "Girokonto"
        self.run_and_wait()
        ga_rows = {r["id"]: r for r in ds["areas"][F.uid("ga")]["balance"]["rows"] if not r["group"]}
        self.assertIn(F.uid("priv.immo"), ga_rows); self.assertEqual(ga_rows[F.uid("priv.immo")]["role"], "real_estate")
        self.assertNotIn(F.uid("priv.immo"), {r["id"] for r in ds["areas"][ds["main_area"]]["balance"]["rows"]})
        code, k = self.call("/api/accounts")
        self.assertTrue(all(x["confirmed"] for x in k["accounts"] if not x["group"]))
        self.assertEqual([x for x in k["accounts"] if x["uuid"] == F.uid("priv.immo")][0]["area_id"], F.uid("ga"))
        # an account not on the balance sheet ("nicht bilanzieren", e.g. a group "Off-Balance") stays listed in its area
        accts = MockBridge.state["accounts"]
        accts.insert([a["uuid"] for a in accts].index(F.uid("priv.tr")) + 1, F.acc("priv.off", "Genossenschaftsanteile Off-Balance", 3, "Sparkonto", balance=500.0))
        self.run_and_wait()
        code, k = self.call("/api/accounts")
        off = [x for x in k["accounts"] if x["uuid"] == F.uid("priv.off")][0]
        self.assertEqual((off["role_proposal"], off["area_id"]), ("ignore", F.uid("priv")))
        del accts[[a["uuid"] for a in accts].index(F.uid("priv.off"))]
        self.run_and_wait()
        # Neues Konto in MoneyMoney -> wieder 'neu'
        accts.insert([a["uuid"] for a in accts].index(F.uid("priv.tr")) + 1, F.acc("priv.new", "Neues Tagesgeld", 3, "Sparkonto", balance=5000.0, iban="DE02100100100006820102", bank="10010010"))
        self.run_and_wait()
        code, ds = self.call("/api/dataset")
        self.assertEqual([x["name"] for x in ds["accounts_new"]], ["Neues Tagesgeld"]); self.assertEqual(ds["accounts_new"][0]["area"], F.uid("priv"))

    def test_history_import_file(self):
        self.login(); self.run_and_wait()
        import excel
        # Matrix wie eine eigene Vermoegensuebersicht: Zeilen = Konten, Spalten = Stichtage (XLSX ohne openpyxl geschrieben und gelesen)
        wb = excel.workbook([excel.Sheet("Konten", ["", "Konto", "31.08.2026", "30.09.2026", "31.10.2026"],
                                              [["x", "Depot", 70000, 72000, 74000.5], ["y", "Fremdes Konto", 1, 2, 3], ["z", "Hausbank Giro", 100, 200, 300]])])
        code, r = self.call("/api/history/import", {"file": base64.b64encode(wb).decode(), "name": "Vermoegen.xlsx"})
        self.assertEqual(code, 200, r)
        prev = {v["name"]: v for v in r["preview"]}
        self.assertEqual(prev["Depot"]["uuid"], F.uid("priv.depot")); self.assertEqual(prev["Depot"]["count"], 3); self.assertIsNone(prev["Fremdes Konto"]["uuid"])
        code, r = self.call("/api/history/import", {"file": base64.b64encode(wb).decode(), "name": "Vermoegen.xlsx", "take_over": True,
                                                      "assignment": {"Fremdes Konto": "", "Hausbank Giro": ""}})
        self.assertEqual(r["taken_over"], 3); self.assertEqual(r["accounts"], 1)
        code, h = self.call("/api/history?account=" + F.uid("priv.depot"))
        self.assertEqual(h["manual"]["2026-10"], 74000.5)
        code, ds = self.call("/api/dataset")
        depot = [x for x in ds["areas"][ds["main_area"]]["balance"]["rows"] if x["id"] == F.uid("priv.depot")][0]
        self.assertEqual(depot["amounts"]["2026-09"], 72000.0); self.assertEqual(depot["amounts"]["2026-11"], 85000.0)
        self.assertNotIn("geschaetzt_bis", depot); self.assertEqual(depot["projected_before"], "2026-08")     # davor unbekannt, nicht geschaetzt
        # transponiert (Stichtage in der ersten Spalte) als CSV mit Monatsnamen
        csv = "Monat;Depot;Broker Giro\nJul 2026;60000;1\nJun 2026;58000;1\n"
        code, r = self.call("/api/history/import", {"csv": csv, "take_over": True, "gaps_only": True})
        self.assertEqual(r["taken_over"], 4)
        code, h = self.call("/api/history?account=" + F.uid("priv.depot"))
        self.assertEqual(h["manual"]["2026-07"], 60000.0); self.assertEqual(h["manual"]["2026-10"], 74000.5)
        self.assertEqual(self.call("/api/history/import", {"csv": "nix"})[0], 400)
        # from an account's own window: two columns named after accounts are two columns, each under its name -- not one of
        # them as a nameless series, which that window takes for its account as certain ("Wertpapierdepot" was read as "the value")
        code, r = self.call("/api/history/import", {"csv": "Datum;Giro;Wertpapierdepot\n31.01.2025;950,00;120,00\n", "account": F.uid("priv.depot")})
        self.assertEqual((code, [(v["name"], v["count"], v["certain"]) for v in r["preview"]]), (200, [("Giro", 1, False), ("Wertpapierdepot", 1, False)]))
        code, r = self.call("/api/history/import", {"csv": "Datum;Saldo\n31.01.2025;950,00\n", "account": F.uid("priv.depot")})      # (one balance: that account's)
        self.assertEqual([(v["uuid"], v["certain"]) for v in r["preview"]], [(F.uid("priv.depot"), True)])
        # a list whose balance's head says so as a part of a word: each account under its name -- not one series "Kontosaldo"
        # with the last row's balance (the portfolio's), which the giro account's window took as certain
        code, r = self.call("/api/history/import", {"csv": "Datum;Konto;Kontosaldo\n31.01.2025;Hausbank Giro;1000,00\n31.01.2025;Depot;5000,00\n",
                                                      "account": F.uid("priv.giro")})
        self.assertEqual((code, [(v["name"], v["uuid"], v["count"], v["certain"]) for v in r["preview"]]),
                         (200, [("Depot", F.uid("priv.depot"), 1, True), ("Hausbank Giro", F.uid("priv.giro"), 1, True)]))

    def test_external_receipt_link(self):
        self.login(); self.run_and_wait()
        code, u = self.call("/api/transactions?q=supermarkt&entity=" + F.uid("priv")); tx = u["transactions"][0]
        other = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, other, True)
        ext = os.path.join(other, "Rechnung extern.pdf")
        with open(ext, "wb") as f:
            f.write(b"%PDF-1.4 extern")
        inside = os.path.join(self.dir, "Rechnung.pdf")             # in Kontor's data folder: never linked or handed out
        with open(inside, "wb") as f:
            f.write(b"%PDF-1.4 innen")
        self.assertEqual(self.call("/api/receipts/link", {"tx_id": tx["id"], "path": inside, "external": True})[0], 400)
        code, r = self.call("/api/receipts/link", {"tx_id": tx["id"], "path": ext, "external": True, "note": "liegt in iCloud"})
        self.assertEqual(code, 200, r); e = r["entry"]; self.assertTrue(e["external"]); self.assertEqual(e["status"], "ok")
        self.assertEqual(self.call("/api/receipts/link", {"tx_id": tx["id"], "path": "relativ/x.pdf", "external": True})[0], 400)
        self.assertEqual(self.call("/api/receipts/link", {"tx_id": tx["id"], "path": ext + ".lacking", "external": True})[0], 400)
        code, data, hdr = self.call("/api/receipts/file?id=" + e["id"], raw=True)
        self.assertEqual(code, 200); self.assertEqual(data, b"%PDF-1.4 extern")
        code, bl = self.call("/api/receipts")
        self.assertTrue(any(x["id"] == e["id"] and x["external"] for x in bl["entry_list"]))
        code, r = self.call("/api/receipts/export", {"year": "2026", "entity": F.uid("priv"), "create_folder": True})
        with zipfile.ZipFile(r["file"]) as z:
            self.assertTrue(any(n.startswith("external/") for n in z.namelist()))
        # Entfernen loescht externe Dateien nie
        code, r = self.call("/api/receipts/remove", {"id": e["id"], "delete_file": True})
        self.assertTrue(r["ok"]); self.assertTrue(os.path.isfile(ext))

    def test_balance_csv_parser(self):
        from service import _parse_balance_csv
        p = _parse_balance_csv("Datum;Saldo\n31.01.2026;1.234,56\n2026-02-28;2000\n15.02.2026;1500\n")
        self.assertEqual(p[""]["2026-01"], 1234.56); self.assertEqual(p[""]["2026-02"], 2000.0)    # letzter Wert je Monat
        p = _parse_balance_csv("Datum,Konto,Saldo\n2026-01-31,Depot,\"85,000.50\"\n")
        self.assertEqual(p["Depot"]["2026-01"], 85000.5)
        p = _parse_balance_csv("Datum\tKonto\tSaldo\n31.01.2026\tGiro\t-12,5\n")
        self.assertEqual(p["Giro"]["2026-01"], -12.5)
        self.assertEqual(_parse_balance_csv("nur text"), {})
        for slipped in ("2025-01-31,1234.56\n2025-02-28,1,234.56\n", "2025-01-31,1,234.56\n2025-02-28,1234.56\n", "Datum,Saldo\n2025-01-31,1,234.56\n",
                        "Konto,2025-01-31,2025-02-28\nGiro,1,234.56,2000\n"):
            with self.assertRaises(ValueError, msg=slipped):      # a comma inside an amount, not in quotes: refused (not 234,56 €, the January row lost)
                _parse_balance_csv(slipped)
        # ... also where every row is as wide as the head: no head at all, a head with a column left empty, an account beside it,
        # whole amounts, a sign or a currency before it, a row of several balances that ends early (not 234,56 or 1,00 € for 1.234,56 €)
        for slipped in ("2025-01-31,1,234.56\n2025-02-28,2,345.67\n", "Date,Balance,Note\n2025-01-31,1,234.56\n2025-02-28,2,345.67\n",
                        "2025-01-31,Giro,1,234.56\n2025-02-28,Giro,2,345.67\n", "Date,Balance,Note\n2025-01-31,1,234\n2025-02-28,950,ok\n",
                        "2025-01-31,-1,234.56\n", "2025-01-31,€ 12,345.00\n", "2025-01-31,1,234,567.89\n", "Konto,2025-01-31,2025-02-28\nGiro,1,234.56\n"):
            with self.assertRaises(ValueError, msg=slipped):
                _parse_balance_csv(slipped)
        for fine, want in (("Konto,2025-01-31,2025-02-28\nGiro,100,200\nDepot,950.10,980.20\n", {"Giro": {"2025-01": 100.0, "2025-02": 200.0}, "Depot": {"2025-01": 950.1, "2025-02": 980.2}}),
                           ("Datum,Giro,Depot\n2025-01-31,1500.00,250.00\n", {"Giro": {"2025-01": 1500.0}, "Depot": {"2025-01": 250.0}}),
                           ("Datum,Konto,Saldo\n2025-01-31,Konto 12,345.67\n", {"Konto 12": {"2025-01": 345.67}})):
            self.assertEqual(_parse_balance_csv(fine), want, fine)      # figures side by side that are no cut amount: read as before
        p = _parse_balance_csv("Kontostand-Export Depot\nDatum,Saldo\n2025-01-31,1000.00\n2025-02-28,1100.00\n")     # a title above the table: read
        self.assertEqual(p[""], {"2025-01": 1000.0, "2025-02": 1100.0})
        # a comma between the cells and more than one figure in a row with its date: only where the line above names each of their
        # columns as an account. A decimal comma is cut like a thousands comma (1234,56 was read as 56,00 or 1.234,00 €), with a
        # currency beside it too (an account "234.56 Fr." with 1,00) -- refused, each with its reason
        several = "Mit Komma als Trennzeichen ist nicht sicher, wo ein Betrag endet"
        for cut, why in (("2025-01-31,1234,56\n2025-02-28,2345,67\n", several), ("31.01.2025,1234,56\n28.02.2025,2345,67\n", several),
                         ("Datum,Saldo\n31.01.2025,1234,56\n", "Die Spalten passen nicht zusammen"), ("31.01.2025,1.234,56\n28.02.2025,2.345,67\n", several),
                         ("Datum,Konto,Saldo\n31.01.2025,Giro,12,50\n", "Die Spalten passen nicht zusammen"),
                         ("Datum,Saldo,Notiz\n31.01.2025,1234,56\n28.02.2025,2345,67\n", several), ("2025-01-31,12,34\n2025-02-28,56,78\n", several),
                         ("Datum,Giro,Depot\n2025-01-31,5,250.00\n", "Die Spalten passen nicht zusammen"),       # (1 to 3 digits before three with cents: also under names)
                         ("2025-01-31,1,234.5\n", "Die Spalten"), ("2025-01-31,1,2345.67\n", several), ("2025-01-31, 1 ,234.56 \n", "Die Spalten"),
                         ("2025-01-31,+1,234.56\n", "Die Spalten"), ("2025-01-31,1,234.56 EUR\n", "Die Spalten"), ("2025-01-31,(1,234.56)\n", "Die Spalten"),
                         ("2025-01-31,1,234-\n", several), ("2025-01-31,EUR 1,234.56\n", "Die Spalten"), ("2025-01-31,1,234.56€\n", "Die Spalten"),
                         ("2025-01-31,1,234.56 Fr.\n", "Die Spalten"), ("2025-01-31,CHF1,234.56\n", "Die Spalten"), ("2025-01-31,1,234.56 kr\n", "Die Spalten"),
                         ("2025-01-31,¥1,234\n", several), ("Datum,Saldo,x\n2025-01-31,1,234.56\n2025-02-28,999.10,\n", "Die Spalten"),
                         ("2025-01-31,1234,56 Euro\n", several), ("Kontostände 2025\n2025-01-31,950,120\n", "Die Spalten"),
                         ("Datum,Wert,Depot\n2025-01-31,950,120\n", several),                                   # (a head that names a balance, not accounts)
                         ("Datum,Giro,Depot,Bar\n2025-01-31,950,120\n", several),                               # a row narrower than its head: which two?
                         ("Konto,2025-01-31,2025-02-28,2025-03-31\nGiro,100,200\n", several),
                         ("31.01.2025,31.01.2025,1234,56\n28.02.2025,28.02.2025,2345,67\n01.03.2025,01.03.2025,3456,78\n", several)):      # booking and value date
            with self.assertRaises(ValueError, msg=cut) as refused:
                _parse_balance_csv(cut)
            self.assertIn(why, str(refused.exception), cut)
        for fine, want in (("Datum,Giro,Depot\n2025-01-31,100,200\n", {"Giro": {"2025-01": 100.0}, "Depot": {"2025-01": 200.0}}),
                           ("Datum,Giro,Depot\n2025-01-31,950,120\n2025-02-28,1500,90\n", {"Giro": {"2025-01": 950.0, "2025-02": 1500.0}, "Depot": {"2025-01": 120.0, "2025-02": 90.0}}),
                           ("Datum,Giro,Depot\n2025-01-31,950\n2025-02-28,960,120\n", {"Giro": {"2025-01": 950.0, "2025-02": 960.0}, "Depot": {"2025-02": 120.0}}),
                           ("Konto,2025-01-31,2025-02-28\nGiro,1,234\n", {"Giro": {"2025-01": 1.0, "2025-02": 234.0}}),
                           ("Konto,2025-01-31,2025-02-28,2025-03-31,2025-04-30\nGiro,1,234,2,345\n", {"Giro": {"2025-01": 1.0, "2025-02": 234.0, "2025-03": 2.0, "2025-04": 345.0}}),
                           ("Konto,2025-01-31,2025-02-28,2025-03-31\nGiro,100,200,\n", {"Giro": {"2025-01": 100.0, "2025-02": 200.0}}),
                           ("2025-01-31,Giro 2,1500.00\n2025-02-28,Giro 2,1600.00\n", {"Giro 2": {"2025-01": 1500.0, "2025-02": 1600.0}}),
                           ("Datum,IBAN,Saldo\n2025-01-31,DE02120300000000202051,1500.00\n", {"DE02120300000000202051": {"2025-01": 1500.0}}),
                           ("2025-01-31,1500\n2025-02-28,1600\n", {"": {"2025-01": 1500.0, "2025-02": 1600.0}}),
                           ("Buchung,Valuta,Saldo\n2025-01-31,2025-02-01,1500.00\n2025-02-28,2025-03-01,1600.00\n2025-03-31,2025-04-01,1700.00\n",
                            {"": {"2025-01": 1500.0, "2025-02": 1600.0, "2025-03": 1700.0}}),
                           ("Datum,Kontostand\n2025-01-31,1000.00\n", {"": {"2025-01": 1000.0}}),               # (was an account named "1000.00")
                           ("Datum;Kontostand\n31.01.2025;1.234,56\n", {"": {"2025-01": 1234.56}}),
                           ("Datum;Giro;Depot\n31.01.2025;1234,56;5,5\n", {"Giro": {"2025-01": 1234.56}, "Depot": {"2025-01": 5.5}})):      # a semicolon: nothing to doubt
            self.assertEqual(_parse_balance_csv(fine), want, fine)
        # a head names the balance only as a whole word (Saldo, Kontostand, Stand, Betrag, Wert, balance, amount, value). As a part
        # of a word it is an account's name and its figures stand under it: never an account named after an amount (below
        # "Girokonto": an account "950.00" with 120,00), never the one nameless series that an account's window takes for its
        # own ("Wertpapierdepot": Giro was lost), never refused ("Depotwert", "Bestand") -- with a comma or a semicolon
        two = lambda a, b: {a: {"2025-01": 950.0}, b: {"2025-01": 120.0}}
        for fine, want in (("Datum,Tagesgeld,Depotwert\n2025-01-31,950.00,120.00\n", two("Tagesgeld", "Depotwert")),
                           ("Datum,Girokonto,Wertpapierdepot\n2025-01-31,950.00,120.00\n", two("Girokonto", "Wertpapierdepot")),
                           ("Datum;Girokonto;Wertpapierdepot\n2025-01-31;950,00;120,00\n", two("Girokonto", "Wertpapierdepot")),
                           ("Datum;Giro;Wertpapierdepot\n2025-01-31;950,00;120,00\n", two("Giro", "Wertpapierdepot")),
                           ("Datum,Giro,Bausparer Bestand\n2025-01-31,950.00,120.00\n", two("Giro", "Bausparer Bestand")),
                           ("Datum,Giro,Depot\n2025-01-31,950,120\n", two("Giro", "Depot")),
                           ("Datum,Konto,Saldo\n31.01.2025,Giro,1000.00\n31.01.2025,Depot 2,500.00\n", {"Giro": {"2025-01": 1000.0}, "Depot 2": {"2025-01": 500.0}}),
                           ("2025-01-31,Giro,1000.00\n2025-01-31,Depot,2000.00\n", {"Giro": {"2025-01": 1000.0}, "Depot": {"2025-01": 2000.0}}),
                           ("Datum,Saldo\n31.01.2025,1234\n28.02.2025,\"1.300,50\"\n", {"": {"2025-01": 1234.0, "2025-02": 1300.5}}),
                           ("Datum;Saldo\n31.01.2025;1.234,56\n28.02.2025;-,50\n", {"": {"2025-01": 1234.56, "2025-02": -0.5}}),
                           ("Datum;Saldo EUR\n31.01.2025;1.234,56\n", {"": {"2025-01": 1234.56}}),
                           ("Date,Account,Balance\n2025-01-31,Checking,950.00\n", {"Checking": {"2025-01": 950.0}}),
                           ("Konto,Saldo,Monat\nGiro,1500,01/2025\nDepot,2500,01/2025\n", {"Giro": {"2025-01": 1500.0}, "Depot": {"2025-01": 2500.0}}),      # (a date behind the figure)
                           ("Datum,Saldo,Konto\n2025-01-31,500,1 Giro\n2025-01-31,700,2 Depot\n", {"1 Giro": {"2025-01": 500.0}, "2 Depot": {"2025-01": 700.0}}),
                           ("Datum;Betrag;Saldo\n31.01.2025;-50,00;1.234,56\n", {"": {"2025-01": 1234.56}}),      # the balance, not the amount before it (was -50,00)
                           ("Datum;Konto;Saldo\n31.01.2025;12345678;1.000,00\n31.01.2025;87654321;2.000,00\n",    # beside a balance, account numbers are names
                            {"12345678": {"2025-01": 1000.0}, "87654321": {"2025-01": 2000.0}}),
                           ("Datum;Endsaldo\n31.01.2025;1.234,56\n", {"Endsaldo": {"2025-01": 1234.56}})):        # (a part of a word: shown under its name)
            self.assertEqual(_parse_balance_csv(fine), want, fine)
        import history_import
        day = date(2025, 1, 31)
        self.assertEqual(history_import.balances_from_rows([["Datum", "Girokonto", "Wertpapierdepot"], [day, 950.0, 120.0]]),      # (an Excel sheet)
                         two("Girokonto", "Wertpapierdepot"))
        self.assertEqual(history_import.balances_from_rows([["Datum", "Konto", "Saldo"], [day, "Giro", 950.0], [day, "Depot", 120.0]]), two("Giro", "Depot"))
        # ... and with a comma still nothing that can be a cut amount: the rest of one with words behind it (was an account
        # "56 EUR Haben" with 1.234,00), a second figure beside a balance, or beside a head that says balance as part of a word
        for cut, why in (("31.01.2025,1234,56 EUR Haben\n28.02.2025,1300,56 EUR Haben\n", "Die Spalten"), ("31.01.2025,1234,56 EUR Haben\n", "Die Spalten"),
                         ("31.01.2025,1.234,56 € Soll\n", "Die Spalten"),
                         ("Konto,2025-01-31,2025-02-28\nGiro,1234,56 EUR Haben\n", "Die Spalten"), ("Datum,Girokonto,Depot\n2025-01-31,1234,56 EUR Haben\n", "Die Spalten"),
                         ("Datum,Saldo,Zinssatz\n31.01.2025,1000.00,2.5\n", several), ("Datum,Saldo EUR,Saldo USD\n31.01.2025,1000.00,500.00\n", several),
                         ("Datum,Endsaldo,Notiz\n2025-01-31,1234,56\n", several), ("Datum,Buchungsbetrag,Depot\n2025-01-31,1234,56\n", several)):
            with self.assertRaises(ValueError, msg=cut) as refused:
                _parse_balance_csv(cut)
            self.assertIn(why, str(refused.exception), cut)
        # beside a column of the accounts' names a figure is a balance, whatever its head says: "Kontosaldo", "Endsaldo" or
        # "Kurswert" (a part of a word) was no balance's head there -- one series under that name with the last account's
        # balance, which an account's window takes for its own. The head that says balance (also as a part of a word), else
        # the only column of figures; account numbers beside such a head only under "Konto" itself (never "Girokonto"), and of
        # several columns of figures under heads none of which says balance nothing -- not the last one (Haben as a balance)
        giro_depot = {"Giro": {"2025-01": 1000.0}, "Depot": {"2025-01": 5000.0}}
        for fine, want in (("Datum;Konto;Kontosaldo\n31.01.2025;Giro;1000,00\n31.01.2025;Depot;5000,00\n", giro_depot),
                           ("Datum;Konto;Endsaldo\n31.01.2025;Giro;1000,00\n31.01.2025;Depot;5000,00\n", giro_depot),
                           ("Datum,Konto,Kontosaldo\n2025-01-31,Giro,1000.00\n2025-01-31,Depot,5000.00\n", giro_depot),
                           ("Datum;Kontoname;Kurswert\n31.01.2025;Giro;1000,00\n31.01.2025;Depot;5000,00\n", giro_depot),
                           ("Datum;Konto;Kontonummer;Kontosaldo\n31.01.2025;Giro;12345678;1000,00\n31.01.2025;Depot;87654321;5000,00\n", giro_depot),
                           ("Datum;Konto;Kontosaldo;Zinssatz\n31.01.2025;Giro;1000,00;2,5\n31.01.2025;Depot;5000,00;0\n", giro_depot),
                           ("Datum;Konto;Umsatz;Endsaldo\n31.01.2025;Giro;-50,00;1000,00\n31.01.2025;Depot;20,00;5000,00\n", giro_depot),
                           ("Datum;Konto;Notiz;Kontosaldo\n31.01.2025;Giro;Miete;1000,00\n31.01.2025;Depot;;5000,00\n", giro_depot),
                           ("Datum;Konto;Bestand\n31.01.2025;Giro;1000,00\n31.01.2025;Depot;5000,00\n", giro_depot),
                           ("Datum;Konto;Kontosaldo\n31.01.2025;12345678;1.000,00\n31.01.2025;87654321;2.000,00\n",
                            {"12345678": {"2025-01": 1000.0}, "87654321": {"2025-01": 2000.0}}),
                           ("Datum;Konto-Nr.;Endsaldo\n31.01.2025;12345678;1000\n", {"12345678": {"2025-01": 1000.0}}),
                           ("Datum;Girokonto;Depotwert\n31.01.2025;1000;5000\n", {"Girokonto": {"2025-01": 1000.0}, "Depotwert": {"2025-01": 5000.0}}),
                           ("31.01.2025;Giro;-50,00;1.000,00\n31.01.2025;Depot;20,00;5.000,00\n", giro_depot),          # (no head line: the last)
                           ("Datum;Konto;Wertpapier-Nr.;Kurswert\n31.01.2025;Depot;840400;5000,00\n", {"Depot": {"2025-01": 5000.0}}),     # (its last part)
                           ("Datum;Konto;Wertpapier-Nr.;Kurs\n31.01.2025;Depot;840400;12,50\n", {}),
                           ("Datum;Konto;Soll;Haben\n31.01.2025;Giro;50,00;0,00\n", {}), ("Datum;Name;Soll;Haben\n31.01.2025;Giro;50,00;0,00\n", {})):
            self.assertEqual(_parse_balance_csv(fine), want, fine)
        self.assertEqual(history_import.balances_from_rows([["Datum", "Konto", "Kontosaldo"], [day, "Giro", 1000.0], [day, "Depot", 5000.0]]), giro_depot)
        with self.assertRaises(ValueError, msg="comma") as refused:          # (with a comma: account numbers stay refused, as before)
            _parse_balance_csv("Datum,Konto,Kontosaldo\n2025-01-31,12345678,1000.00\n")
        self.assertIn(several, str(refused.exception))

    def test_icon_und_neustart_bei_neuem_code(self):
        import service
        code, body, hdr = self.call("/icon-180.png", raw=True)
        self.assertEqual(code, 200); self.assertEqual(hdr["Content-Type"], "image/png"); self.assertTrue(body.startswith(b"\x89PNG"))
        code, body, hdr = self.call("/", raw=True)
        self.assertIn(("/icon.svg?v=%s" % core.version()).encode(), body); self.assertNotIn(b"__VERSION__", body)
        code, body, hdr = self.call("/icon.svg", raw=True)
        self.assertNotIn(b"c2pa", body); self.assertIn(b"#ffc533", body)          # the logo with its golden dot
        self.assertIsNone(self.app.code_changed())
        old = service.version_on_disk
        service.version_on_disk = lambda: "99.0.0"
        try:
            self.assertEqual(self.app.code_changed(), "99.0.0")
            self.assertFalse(self.app.restart_if_code_changed())      # Testserver: kein Selbst-Neustart
            self.login()
            code, st = self.call("/api/status")
            self.assertEqual(st["restart_pending"], "99.0.0")
        finally:
            service.version_on_disk = old

    def test_sicherung_offline_zuruecksetzen(self):
        import hashlib
        import auth
        self.login()
        # Offline-Pruefwert: eigener Salt, PBKDF2-SHA256, gleicher Hash wie WebCrypto im Browser
        code, v = self.call("/api/offline/verifier")
        self.assertEqual(code, 200); self.assertEqual(v["offline"]["rounds"], auth.OFFLINE_ROUNDS); self.assertEqual(v["lock_minutes"], 15)
        h = hashlib.pbkdf2_hmac("sha256", b"sehr-geheimes-passwort", bytes.fromhex(v["offline"]["salt"]), v["offline"]["rounds"]).hex()
        self.assertEqual(h, v["offline"]["hash"])
        self.assertNotEqual(v["offline"]["salt"], self.app.auth_record()["salt"])
        # Service Worker wird mit Versionsnummer ausgeliefert, Verifier und Sitzung werden nie zwischengespeichert
        code, body, hdr = self.call("/sw.js", raw=True)
        self.assertEqual(code, 200); self.assertIn("application/javascript", hdr["Content-Type"])
        self.assertIn(("const VERSION = '%s'" % core.version()).encode(), body); self.assertNotIn(b"__VERSION__", body)
        self.assertIn(b"'/api/session'", body); self.assertIn(b"'/api/backup'", body)
        code, mf = self.call("/manifest.webmanifest", raw=True)[:2]
        self.assertEqual(code, 200)
        # Sicherung: alles in einer Datei, wieder einspielbar
        self.run_and_wait()
        P = F.uid("priv")
        self.call("/api/plan", {"area": P, "row": "income/Arbeitseinkommen", "method": "fix", "amount": "7000", "increase": "2"})
        # nur verschluesselt (eigenes Passwort, mind. 8 Zeichen); Inhalt nicht lesbar
        self.assertEqual(self.call("/api/backup", {"password": "kurz"})[0], 400)
        code, sich = self.call("/api/backup", {"password": "sicherung-123"})
        self.assertEqual(code, 200); self.assertEqual(sich["kontor_backup_encrypted"], 1)
        self.assertNotIn("config", sich); self.assertNotIn("Gehalt", json.dumps(sich)); self.assertNotIn("sicherung-123", json.dumps(sich))
        import service as MA
        inner = MA.backup_decrypt(sich, "sicherung-123")
        self.assertEqual(inner["kontor_backup"], 1); self.assertIn("plan", inner); self.assertIn("categories", inner)
        self.assertEqual(inner["plan"]["areas"][P]["rows"]["income/Arbeitseinkommen"]["method"], "fix")
        self.assertNotIn("auth", inner)
        # Zuruecksetzen: nur lokal, nur mit Passwort; danach Einrichtung noetig, Passwort bleibt (ohne with_password)
        self.assertEqual(self.call("/api/reset", {"password": "falsch"})[0], 401)
        code, r = self.call("/api/reset", {"password": "sehr-geheimes-passwort"})
        self.assertEqual(code, 200); self.assertFalse(r["setup_again"])
        self.assertIsNone(self.store.load("config.json", None)); self.assertIsNone(self.store.load("plan.json", None))
        self.assertIsNotNone(self.store.load("auth.json", None))
        self.assertEqual(self.call("/api/status")[0], 401)      # Sitzungen verworfen
        code, sess = self.call("/api/session")
        self.assertFalse(sess["signed_in"]); self.assertFalse(sess["setup_needed"])
        code, r = self.call("/api/login", {"password": "sehr-geheimes-passwort"})
        self.assertEqual(code, 200); self.csrf = r["csrf"]
        code, cfg = self.call("/api/config")
        self.assertEqual(cfg["balance"].get("areas"), core.merged_config({})["balance"].get("areas"))
        # Sicherung laden stellt Einstellungen und Plan wieder her
        self.assertEqual(self.call("/api/backup/restore", {"backup": sich, "password": "falsch-falsch"})[0], 400)
        code, r = self.call("/api/backup/restore", {"backup": sich, "password": "sicherung-123"})
        self.assertEqual(code, 200); self.assertIn("Planung", r["parts"]); self.assertIn("Einstellungen", r["parts"])
        self.assertEqual(self.store.load("plan.json")["areas"][P]["rows"]["income/Arbeitseinkommen"]["method"], "fix")
        self.assertEqual(self.call("/api/backup/restore", {"backup": {"x": 1}})[0], 400)
        # a backup is a file (one without a password is read too, and a password proves nothing): it never decides alone whose
        # code runs here, who gets in and how, or whether it writes into MoneyMoney without asking. Everything else of it is
        # taken over.
        restore = lambda c: self.call("/api/backup/restore", {"backup": {"kontor_backup": 1, "config": c}})[0]
        self.assertTrue(self.app.config["dry_run"])                             # (after the reset; the backup above said: book without asking)
        cfg = copy.deepcopy(inner["config"])
        cfg["updates"] = {"repo": "someone/else", "check_mode": "weekly"}
        cfg["ui"] = dict(cfg.get("ui") or {}, bind="0.0.0.0", lock_minutes=7, tls_cert="/x/kontor.elsewhere.example.crt", tls_key="/x/k.key")
        cfg["receipts"] = dict(cfg.get("receipts") or {}, subfolder="../../{year}")
        cfg["dry_run"] = False
        cfg["assistant"] = {"enabled": True, "rights": {"remote": True, "change": True}}
        before = copy.deepcopy(self.app.config.get("assistant"))
        self.assertEqual(restore(cfg), 200)
        now = self.app.config
        self.assertEqual(now["updates"]["repo"], "stecrz/Kontor"); self.assertEqual(now["updates"]["check_mode"], "weekly")
        self.assertEqual(now["ui"].get("bind") or "127.0.0.1", "127.0.0.1"); self.assertEqual(now["ui"]["lock_minutes"], 7)       # fewer minutes: stricter, taken
        self.assertFalse(now["ui"].get("tls_cert")); self.assertFalse(now["ui"].get("tls_key"))
        self.assertEqual(self.call("/api/remote")[1]["url"], None)
        self.assertEqual(now["receipts"]["subfolder"], inner["config"]["receipts"]["subfolder"])
        self.assertTrue(now["dry_run"]); self.assertEqual(now.get("assistant"), before)
        # the access never gets wider through a backup: an address of Tailscale and one of Kontor's own certificates are
        # allowed in themselves -- set here by you, not by a file; Touch ID, "only look", the lock and the offline copy stay too
        tls = os.path.join(self.dir, "tls"); os.makedirs(tls, exist_ok=True)
        own = [os.path.join(tls, "mac.example.ts.net" + e) for e in (".crt", ".key")]
        for f in own:
            open(f, "w").close()
        mine = copy.deepcopy(self.app.config); mine["ui"].update(touchid=False, offline_copy=False)
        self.app.save_config(mine)
        cfg["ui"].update(bind="100.101.102.103", tls_cert=own[0], tls_key=own[1], port=9999, lock_minutes=100000, touchid=True, remote_read_only=False, offline_copy=True)
        cfg["receipts"]["subfolder"] = "{entity}/{year}"
        code, r = self.call("/api/backup/restore", {"backup": {"kontor_backup": 1, "config": cfg}})
        self.assertEqual(code, 200); self.assertFalse(r["restart"])
        now = self.app.config
        self.assertEqual(now["ui"].get("bind") or "127.0.0.1", "127.0.0.1"); self.assertFalse(now["ui"].get("tls_cert") or now["ui"].get("tls_key"))
        self.assertEqual((now["ui"]["lock_minutes"], now["ui"]["port"]), (7, mine["ui"]["port"]))
        self.assertFalse(self.app.touchid_on()); self.assertTrue(self.app.remote_readonly()); self.assertFalse(self.app.offline_copy())
        self.assertEqual(self.call("/api/remote")[1]["url"], None)
        self.assertEqual(now["receipts"]["subfolder"], "{entity}/{year}")           # (what is not about the access: a pattern inside the folder)
        import access
        self.assertNotEqual(access.start_settings(self.dir).get("bind"), "100.101.102.103")       # nor from the next start on
        # set here by you: it stays, whatever the file says -- except where the file is stricter (only this Mac)
        mine = copy.deepcopy(self.app.config); mine["ui"].update(bind="100.101.102.103", tls_cert=own[0], tls_key=own[1], lock_minutes=7)
        self.app.save_config(mine)
        cfg["ui"].update(bind="100.99.98.97", tls_cert=os.path.join(tls, "other.example.crt"), tls_key=own[1])
        self.assertEqual(restore(cfg), 200)
        now = self.app.config
        self.assertEqual(now["ui"]["bind"], "100.101.102.103"); self.assertEqual([now["ui"]["tls_cert"], now["ui"]["tls_key"]], own)
        asked = []
        self.app.request_restart = lambda: asked.append(1)
        cfg["ui"].update(bind="127.0.0.1")
        self.assertEqual(restore(cfg), 200)
        self.assertEqual(self.app.config["ui"]["bind"], "127.0.0.1"); self.assertEqual(asked, [1])      # (the other address stops answering: a restart)
        self.app.save_config(mine)
        cfg["ui"].update(bind="100.101.102.103", tls_cert=own[0], tls_key=own[1])
        # switched on at this Mac by you: a backup keeps it on or switches it off -- and a source for updates set here stays
        on = copy.deepcopy(self.app.config); on["dry_run"] = False; on["updates"]["repo"] = "mine/fork"
        self.app.save_config(on)
        self.assertEqual(restore(cfg), 200)
        self.assertFalse(self.app.config["dry_run"]); self.assertEqual(self.app.config["updates"]["repo"], "mine/fork")
        self.assertFalse(any(r.get("review") for sec in ("loans", "companies") for r in self.app.config[sec]))      # the rules as they are here: nothing to confirm
        # ... but nothing of the file books by itself: a rule that is not here as the file has it waits for your confirmation
        other = copy.deepcopy(cfg); other["companies"][0]["threshold"] = 250.0
        other["loans"].append(dict(copy.deepcopy(other["loans"][0]), name="Aus der Datei"))
        held = copy.deepcopy(self.app.config); held["not_book"] = [{"key": F.uid("ga.vd") + "|#kontor-z-2026-01", "text": "x", "account_name": "y"}]
        self.app.save_config(held)
        self.assertEqual(restore(other), 200)
        now = self.app.config
        self.assertFalse(now["dry_run"])
        self.assertEqual([bool(r.get("review")) for r in now["companies"]], [True, False]); self.assertEqual([bool(r.get("review")) for r in now["loans"]], [False, True])
        self.assertEqual([x["key"] for x in now["not_book"]], [F.uid("ga.vd") + "|#kontor-z-2026-01"])       # held back here: stays held back
        off = copy.deepcopy(cfg); off["dry_run"] = True
        self.assertEqual(restore(off), 200)
        self.assertTrue(self.app.config["dry_run"])
        for odd in (None, 0, "no", []):                                         # no clear "ask first": asking stays
            self.assertEqual(restore(dict(cfg, dry_run=odd)), 200); self.assertTrue(self.app.config["dry_run"], odd)
        # the wrong kind of value anywhere near: nothing of it is kept and every page still answers
        for odd in ({"updates": "x", "ui": {"bind": 5, "tls_cert": 5, "tls_key": 5}, "receipts": {"subfolder": ["x"], "folder": 5}},
                    {"updates": {"repo": ["a/b"], "check_mode": []}, "ui": None, "receipts": None}, {"updates": None, "ui": [["bind", "0.0.0.0"]], "receipts": 7}):
            self.assertEqual(restore(dict(cfg, **odd)), 200, odd)
            self.assertEqual(self.app.config["updates"]["repo"], "mine/fork"); self.assertIsInstance(self.app.config["updates"]["check_mode"], str)
            self.assertIn(self.app.config["ui"].get("bind") or "127.0.0.1", ("127.0.0.1", "100.101.102.103"))
            self.assertIsInstance(self.app.config["receipts"]["folder"], str)
            for page in ("/api/status", "/api/remote", "/api/config", "/api/receipts"):
                self.assertEqual(self.call(page)[0], 200, (page, odd))

    def test_a_backup_never_writes_into_moneymoney(self):
        """A category that still waited to be written into MoneyMoney when the backup was made does not come back as waiting:
        the next sync would enter it there without any click of yours. What waits here (your click) stays."""
        self.login(); self.run_and_wait()
        open_ids = [t["id"] for t in self.call("/api/transactions?limit=5000")[1]["transactions"] if t["name"] == "Baumarkt"]
        a, b = open_ids[0], open_ids[1]
        code, sich = self.call("/api/backup", {"password": "sicherung-123"})
        import service as MA
        inner = MA.backup_decrypt(sich, "sicherung-123")
        inner["categories"]["assignment"] = {str(a): {"k": "Wohnen / Miete", "q": "manual", "p": 1}}       # as if assigned from the iPhone back then
        inner["categories"]["rule_done"] = ["erfunden"]
        with categorize.LOCK:
            kat = categorize.load(self.store)
            categorize.set_waiting(kat, [b], "Wohnen\\Miete", by_id={t.id: t for t in self.app.ledger.txs})    # yours, here, still waiting for the next sync
            categorize.save(self.store, kat)
        writes = lambda tid: [w for i in MockBridge.instances for w in i.written if w[0] == "set" and w[1] == tid]
        code, r = self.call("/api/backup/restore", {"backup": inner})
        self.assertEqual(code, 200, r); self.assertIn("Kategorien", r["parts"])
        kat = categorize.load(self.store)
        self.assertEqual(list(kat["assignment"]), [str(b)]); self.assertEqual(kat["rule_done"], ["erfunden"])
        self.run_and_wait()
        self.assertEqual(writes(a), [])                                   # nothing entered in MoneyMoney for it
        self.assertFalse(next(t for t in MockBridge.state["txs"] if t["id"] == a).get("categoryPath"))
        self.assertEqual(len(writes(b)), 1)                               # (your own click went through as always)

    def test_a_backup_is_checked_whole_before_anything_is_written(self):
        """One part in a form the program does not read, and the whole file is refused with a clear message -- nothing changed.
        (Before: saved as it came; snapshots {"2026-01": 5} ended every sync with an error, receipts {"entry_list": [1]} the
        transactions and the receipts page, until a reset.)"""
        import service as MA
        self.login(); self.run_and_wait()
        P = F.uid("priv")
        self.call("/api/plan", {"area": P, "row": "income/Arbeitseinkommen", "method": "fix", "amount": "7000"})
        code, sich = self.call("/api/backup", {"password": "sicherung-123"})
        good = MA.backup_decrypt(sich, "sicherung-123")
        files = ("config.json", "plan.json", "state.json", "categories.json", "receipts.json", "mm-history.json")
        snap = lambda: {n: self.store.load(n, None) for n in files}
        before = snap()
        changed = copy.deepcopy(good)
        changed["config"]["areas"][0]["name"] = "Aus der Datei"; changed["plan"]["areas"][P]["rows"]["income/Arbeitseinkommen"]["amount"] = 1.0
        changed["history"] = {F.uid("priv.giro"): {"2026-01": 5.0}}
        for part, bad, label in (("snapshots", {"2026-01": 5}, "Verlauf"), ("receipts", {"entry_list": [1]}, "Belegindex"), ("plan", {"areas": {P: 5}}, "Planung"),
                                 ("categories", {"version": 3, "rules": [{"iban": ["x"]}]}, "Kategorien"), ("history", {"u": {"2026-01": "x"}}, "Verlauf"),
                                 ("mm_history_src", {"accounts": {"u": 5}}, "MoneyMoney"), ("memory", {"notes": 5}, "Gedächtnis")):
            code, r = self.call("/api/backup/restore", {"backup": dict(changed, **{part: bad})})
            self.assertEqual(code, 400, part); self.assertIn(label, r["error"]); self.assertIn("nichts wurde geändert", r["error"])
            self.assertEqual(snap(), before, part)
            self.assertEqual(self.app.config["areas"][0]["name"], "Privat")
        for page in ("/api/sync", "/api/transactions", "/api/receipts", "/api/status", "/api/dataset"):
            self.assertEqual(self.call(page)[0], 200, page)
        self.run_and_wait()
        self.assertNotEqual((self.app.last_result or {}).get("status"), "error")
        # a write that fails half-way puts back what was there
        before = snap()
        real = self.app.save_config
        with mock.patch.object(self.app, "save_config", side_effect=lambda c: (_ for _ in ()).throw(OSError("disk full")) if c["areas"][0]["name"] == "Aus der Datei" else real(c)):
            code, r = self.call("/api/backup/restore", {"backup": dict(changed, receipts={"entry_list": [{"id": "abc123", "path": "2026/x.pdf", "tx_id": None}]})})
        self.assertEqual(code, 500)
        self.assertEqual(snap(), before)
        # the rounds a file names for its password: bounded (answered at once, nothing computed)
        t0 = time.time()
        self.assertEqual(self.call("/api/backup/restore", {"backup": dict(sich, iter=2_000_000_000), "password": "sicherung-123"})[0], 400)
        self.assertLess(time.time() - t0, 5)
        # and the file as it was made is taken as before
        code, r = self.call("/api/backup/restore", {"backup": changed})
        self.assertEqual(code, 200, r)
        self.assertEqual(self.app.config["areas"][0]["name"], "Aus der Datei"); self.assertEqual(self.store.load("plan.json")["areas"][P]["rows"]["income/Arbeitseinkommen"]["amount"], 1.0)
        self.assertEqual(self.store.load("state.json")["history"], {F.uid("priv.giro"): {"2026-01": 5.0}})
        # a file here that no longer opens (cut off) does not stop the backup that replaces it -- nor, half-way, its return
        for n in ("plan.json", "categories.json"):
            p = self.store.path(n); raw = open(p, "rb").read()
            with open(p, "wb") as f:
                f.write(raw[:-7])
        cut = {n: open(self.store.path(n), "rb").read() for n in ("plan.json", "categories.json")}
        with mock.patch.object(self.app, "save_config", side_effect=OSError("disk full")):
            self.assertEqual(self.call("/api/backup/restore", {"backup": good})[0], 500)
        self.assertEqual({n: open(self.store.path(n), "rb").read() for n in cut}, cut)
        code, r = self.call("/api/backup/restore", {"backup": good})
        self.assertEqual(code, 200, r)
        self.assertEqual(self.store.load("plan.json"), good["plan"]); self.assertEqual(categorize.load(self.store)["rules"], good["categories"]["rules"])

    def test_history_of_a_group_of_accounts(self):
        """/api/history asked for a group (e.g. "All accounts"): a clear answer instead of an internal error -- and no balance
        is saved for a group."""
        self.login(); self.run_and_wait()
        groups = [a for a in self.app.ledger.accounts.values() if a.group]
        self.assertTrue(groups)
        for g in groups:
            for q in ("", "&source=balances", "&source=transactions"):
                code, r = self.call("/api/history?account=%s%s" % (g.uuid, q))
                self.assertEqual((code, r), (400, {"error": "Einen Verlauf gibt es nur für einzelne Konten, nicht für Gruppen."}), g.name)
            code, r = self.call("/api/history", {"account": g.uuid, "amounts": {"2026-03": 5}})
            self.assertEqual(code, 400, g.name)
        self.assertFalse(set(self.store.load("state.json").get("history") or {}) & {g.uuid for g in groups})
        self.assertEqual(self.call("/api/history?account=" + F.uid("priv.giro"))[0], 200)
        self.assertEqual(self.call("/api/history?account=gibt-es-nicht")[0], 200)

    def test_renewing_the_key_names_a_damaged_file(self):
        """A file no key opens (a damaged notes file of the memory, left untouched on purpose): the renewal goes through and
        names it -- before, every renewal ended with "check sum does not match", without the file's name."""
        self.login(); self.run_and_wait()
        p = os.path.join(self.dir, "memory-notes-0002.json.enc")
        with open(p, "wb") as f:
            f.write(b"MMT1" + os.urandom(80))
        raw, old = open(p, "rb").read(), self.app.store.master
        code, r = self.call("/api/key/renew", {"password": "sehr-geheimes-passwort"})
        self.assertEqual(code, 200, r)
        self.assertEqual(r["left"], ["memory-notes-0002.json.enc"]); self.assertGreater(r["files"], 3)
        self.assertNotEqual(self.app.store.master, old); self.assertEqual(open(p, "rb").read(), raw)
        self.assertEqual(self.call("/api/dataset")[0], 200)

    def test_uninstall_removes_kontor_keeps_receipts(self):
        """Uninstall: only at the Mac and with the password; removes the service file, Kontor's own files in the data folder (also
        the log), the data key and the program folder -- the receipts folder, linked documents and foreign files stay; folders that
        are not Kontor's are refused, the key stays while encrypted data remain."""
        import service as MA
        self.login(); self.run_and_wait()
        tmp = tempfile.mkdtemp(prefix="kontor-uninst-")
        prog = os.path.join(tmp, "Kontor")
        os.makedirs(os.path.join(prog, "web"))
        for f in ("kontor.py", "src/server/service.py", "VERSION", "web/app.js"):
            os.makedirs(os.path.dirname(os.path.join(prog, f)), exist_ok=True); open(os.path.join(prog, f), "w").close()
        os.makedirs(os.path.join(prog, "Dokumente")); open(os.path.join(prog, "Dokumente", "Vertrag.pdf"), "w").close()    # a linked document
        plist = os.path.join(tmp, "LaunchAgents", "de.kontor.service.plist"); os.makedirs(os.path.dirname(plist)); open(plist, "w").close()
        os.makedirs(self.belege, exist_ok=True)
        with open(os.path.join(self.belege, "Rechnung.pdf"), "wb") as f:
            f.write(b"%PDF-1.4")
        for name in ("kontor.log", "service.out.log", "Steuer 2024.pdf"):          # the last one is not Kontor's
            with open(os.path.join(self.dir, name), "w") as f:
                f.write("x")
        cfg = self.store.load("config.json"); cfg.setdefault("real_estate", []).append({"id": "x", "name": "X", "documents": [{"path": os.path.join(prog, "Dokumente", "Vertrag.pdf")}]})
        self.store.save("config.json", cfg); self.app.config = MA.merged_config(cfg)
        calls = []
        self.app.program_dir = prog
        self.app.uninstall_key = lambda: calls.append("key") or True        # never the real keychain
        self.app.uninstall_finish = lambda: calls.append("finish")          # never a real exit
        old_plist, old_home = MA.updates.plist_path, os.environ.get("HOME")
        MA.updates.plist_path = lambda label=MA.updates.LABEL: plist
        try:
            self.assertEqual(self.call("/api/uninstall", {"password": "falsch"})[0], 401)
            self.assertTrue(os.path.exists(self.store.path("config.json")))
            # folders that are not Kontor's: a home folder (a made-up one), a program folder without Kontor's files
            fake_home = os.path.join(tmp, "home"); os.makedirs(fake_home); open(os.path.join(fake_home, "config.json"), "w").close()
            os.environ["HOME"] = fake_home
            bad = MA.App.__new__(MA.App); bad.data_dir, bad.program_dir, bad.config, bad.store = fake_home, prog, {}, self.store
            self.assertIn("error", MA.App.uninstall(bad, True)); self.assertTrue(os.path.exists(os.path.join(fake_home, "config.json")))
            bad.data_dir, bad.program_dir = self.dir, tmp
            self.assertIn("error", MA.App.uninstall(bad, True))
            os.environ["HOME"] = old_home or ""
            code, r = self.call("/api/uninstall", {"password": "sehr-geheimes-passwort", "program_folder": True})
            self.assertEqual(code, 200); time.sleep(0.2)
            self.assertFalse(os.path.exists(plist)); self.assertFalse(os.path.exists(os.path.join(prog, "kontor.py")))
            self.assertTrue(os.path.exists(os.path.join(prog, "Dokumente", "Vertrag.pdf")))                 # linked: stays
            self.assertFalse(os.path.exists(self.store.path("config.json"))); self.assertFalse(os.path.exists(os.path.join(self.dir, "kontor.log")))
            self.assertTrue(os.path.exists(os.path.join(self.belege, "Rechnung.pdf")))                       # the receipts stay
            self.assertEqual(sorted(os.listdir(self.dir)), ["Belege", "Steuer 2024.pdf"])                     # and what is not Kontor's
            self.assertEqual(calls, ["key", "finish"]); self.assertTrue(r["key_removed"]); self.assertEqual(r["foreign"], ["Steuer 2024.pdf"]); self.assertEqual(r["kept"], [])
        finally:
            MA.updates.plist_path = old_plist
            if old_home is not None:
                os.environ["HOME"] = old_home
            shutil.rmtree(tmp, ignore_errors=True)

    def test_uninstall_from_the_terminal(self):
        """Uninstall.command / kontor.py uninstall: the same as in the app -- Kontor's files and the key go, the receipts and
        foreign files stay; without --program the program folder stays (a made-up one here)."""
        import argparse
        import kontor as K, service as MA
        self.login(); self.run_and_wait()
        os.makedirs(self.belege, exist_ok=True); open(os.path.join(self.belege, "Rechnung.pdf"), "w").close()
        open(os.path.join(self.dir, "Notiz.txt"), "w").close()
        prog = tempfile.mkdtemp(prefix="kontor-prog-")
        for f in ("kontor.py", "src/server/service.py", "VERSION"):
            os.makedirs(os.path.dirname(os.path.join(prog, f)), exist_ok=True); open(os.path.join(prog, f), "w").close()
        calls = []
        old = (K.DATA_DIR, K.HERE, MA.App.uninstall_key, MA.updates.plist_path)
        K.DATA_DIR, K.HERE = self.dir, prog
        MA.App.uninstall_key = lambda app: calls.append("key") or True          # never the real keychain
        MA.updates.plist_path = lambda label=MA.updates.LABEL: os.path.join(prog, "none.plist")
        tmp = tempfile.mkdtemp(prefix="kontor-tmp-")                            # (uninstalling takes the demo's folders there: never those of a test beside this one)
        self.addCleanup(shutil.rmtree, tmp, True)
        try:
            with mock.patch.object(K.auth, "touchid_available", return_value=False), mock.patch.object(K.time, "sleep"), mock.patch.object(tempfile, "tempdir", tmp):
                # as in the interface: only with the Kontor password -- wrong three times, nothing is removed
                with mock.patch.object(K.getpass, "getpass", return_value="falsch") as gp:
                    self.assertEqual(K.cmd_uninstall(argparse.Namespace(yes=True, program=False)), 1)
                self.assertEqual(gp.call_count, 3); self.assertEqual(calls, []); self.assertTrue(os.path.exists(self.store.path("config.json")))
                with mock.patch.object(K.getpass, "getpass", return_value="sehr-geheimes-passwort"):
                    self.assertEqual(K.cmd_uninstall(argparse.Namespace(yes=True, program=False)), 0)
        finally:
            K.DATA_DIR, K.HERE, MA.App.uninstall_key, MA.updates.plist_path = old
        self.assertEqual(calls, ["key"]); self.assertFalse(os.path.exists(self.store.path("config.json")))
        self.assertTrue(os.path.exists(os.path.join(self.belege, "Rechnung.pdf"))); self.assertTrue(os.path.exists(os.path.join(self.dir, "Notiz.txt")))
        self.assertTrue(os.path.exists(os.path.join(prog, "kontor.py")))
        shutil.rmtree(prog, ignore_errors=True)

    def test_renew_data_key(self):
        """Datenschluessel erneuern: only at the Mac, with the password; afterwards everything opens with the new key, and the key
        file holds only the new one (wrapped with the password)."""
        import storage as ST
        self.login(); self.run_and_wait()
        old = self.app.store.master
        self.assertEqual(self.call("/api/key/renew", {"password": "falsch"})[0], 401)
        self.assertEqual(self.app.store.master, old)
        code, r = self.call("/api/key/renew", {"password": "sehr-geheimes-passwort"})
        self.assertEqual(code, 200, r); self.assertGreater(r["files"], 3); self.assertNotEqual(self.app.store.master, old)
        self.assertEqual(ST.open_password_entry(ST.key_record(self.dir)["password"], "sehr-geheimes-passwort"), (self.app.store.master, None))
        self.assertTrue(Store(self.dir, self.app.store.master).load("config.json")["areas"])
        self.assertTrue(ST.files_not_opening(old, self.dir))
        self.assertEqual(self.call("/api/dataset")[0], 200)

    def test_uninstall_keeps_the_key_while_data_remain(self):
        """The receipts folder is the data folder itself: Kontor's files go, the receipts stay; an encrypted file that cannot be
        removed keeps the key."""
        import service as MA
        self.login()
        os.makedirs(self.belege, exist_ok=True)
        cfg = self.store.load("config.json"); cfg["receipts"]["folder"] = self.dir
        self.store.save("config.json", cfg); self.app.config = MA.merged_config(cfg)
        open(os.path.join(self.dir, "Beleg.pdf"), "w").close()
        calls = []
        self.app.program_dir = "/nonexistent"
        self.app.uninstall_key = lambda: calls.append("key") or True
        old_plist = MA.updates.plist_path
        MA.updates.plist_path = lambda label=MA.updates.LABEL: os.path.join(self.dir, "none.plist")
        real_remove = os.remove
        def stuck(p):
            if p.endswith("state.json.enc"):
                raise OSError("busy")
            real_remove(p)
        try:
            MA.os.remove = stuck
            r = self.app.uninstall(False)
        finally:
            MA.os.remove = real_remove; MA.updates.plist_path = old_plist
        self.assertTrue(os.path.exists(os.path.join(self.dir, "Beleg.pdf"))); self.assertFalse(os.path.exists(self.store.path("config.json")))
        self.assertIn(self.dir, r["kept"]); self.assertEqual(calls, []); self.assertFalse(r["key_removed"])          # data left: key kept
        r = self.app.uninstall(False)
        self.assertEqual(calls, ["key"]); self.assertTrue(r["key_removed"])

    def test_verlauf_quellen_semantik(self):
        """Umsaetze: nur Buchungen. Kontostaende (Bankkonto): eingetragene Staende sind Anker, dazwischen mit Buchungen gerechnet,
        Abweichung als Korrektur im Kapitalfluss. Vorschau im Verlauf-Fenster sofort, ohne auf den Neubau zu warten."""
        self.login(); self.run_and_wait()
        g = F.uid("priv.giro")
        code, h = self.call("/api/history?account=" + g)
        self.assertTrue(h["live"]); self.assertEqual(h["source"], "transactions")
        umsatz = h["amounts"]
        self.assertEqual(umsatz["2026-11"], 12000.0)
        # Vorschau "Kontostaende" ohne eigene Werte = identisch mit Umsaetzen (Bankkonto, Anker nur heutiger Saldo)
        code, h2 = self.call("/api/history?account=%s&source=balances" % g)
        self.assertEqual(h2["amounts"], umsatz)
        # Eigener Stand 2026-03 = 1.000: Monate bis 2026-03 um die Differenz verschoben, danach unveraendert
        code, r = self.call("/api/history", {"account": g, "amounts": {"2026-03": 1000}, "source": "balances"}, warten=False)
        self.assertEqual(r["report"], "requested"); self.assertEqual(r["history"]["source"], "balances")
        w = r["history"]["amounts"]; diff = 1000.0 - umsatz["2026-03"]
        self.assertEqual(w["2026-03"], 1000.0); self.assertEqual(w["2026-01"], round(umsatz["2026-01"] + diff, 2)); self.assertEqual(w["2026-04"], umsatz["2026-04"])
        self.assertIn("2026-03", r["history"]["anchor"])
        # Umsaetze ignorieren eigene Werte
        code, h3 = self.call("/api/history?account=%s&source=transactions" % g)
        self.assertEqual(h3["amounts"]["2026-03"], umsatz["2026-03"])
        # Nach dem Neubau: Bilanz wie Vorschau, Kapitalfluss mit Korrekturzeile, Buchungen des Kontos bleiben Zahlungsfluesse
        self.app.rebuild_report(wait=True)
        code, ds = self.call("/api/dataset"); b = ds["areas"][ds["main_area"]]
        row = [z for z in b["balance"]["rows"] if z["id"] == g][0]
        self.assertEqual(row["amounts"]["2026-03"], 1000.0); self.assertEqual(row["amounts"]["2026-01"], w["2026-01"])
        bew = [s for s in b["cashflow"]["sections"] if s["name"] == "valuation"]
        korr = [z for z in (bew[0]["rows"] if bew else []) if "Korrektur Kontostand" in z["row"]]
        self.assertTrue(korr)
        self.assertAlmostEqual(sum(korr[0]["amounts"].values()), -diff, places=2)       # Sprung zurueck auf die Buchungen nach dem Anker
        self.assertTrue(any(s["name"] == "income" and s["rows"] for s in b["cashflow"]["sections"]))
        # Import stellt importierte Konten auf Kontostaende um
        self.call("/api/history", {"account": g, "amounts": {}, "source": "transactions", "delete": True})
        code, r = self.call("/api/history/import", {"csv": "Datum;Konto;Saldo\n31.01.2026;Hausbank Giro;5.000,00\n", "take_over": True})
        self.assertEqual(r["switched"], 1)
        code, cfg = self.call("/api/config")
        self.assertEqual(cfg["balance"]["history_source"][g + " | Hausbank Giro"], "balances")

    def test_positionen_und_ausserhalb(self):
        """Positionsvorschlaege aus Name/Typ/Gruppe; Kapitalkonten und Avale ausserhalb des Nettovermoegens; keine Depot-Schaetzung."""
        from report import account_roles

        def role(name, typ, bal, group="Privat", bank=""):
            raw = [F.acc("r", "Alle", 0, "Kontengruppe", True), F.acc("g", group, 1, "Kontengruppe", True), F.acc("x", name, 2, typ, balance=bal, bank=bank)]
            return account_roles(Ledger(accounts_from_export(raw), []), core.merged_config({}))[F.uid("x")]
        self.assertEqual(role("Immobilie Musterweg", "Festgeldanlage", 5e5), "real_estate")       # Name vor Kontotyp
        self.assertEqual(role("Darlehen Immobilie X", "Darlehenskonto", -4e5), "liabilities")
        self.assertEqual(role("Darlehen an Firma", "Sonstiges", 1e5), "receivables")             # Guthaben = Forderung
        self.assertEqual(role("Barkaution Mieter", "Sonstiges", -5000), "liabilities")
        self.assertEqual(role("Kapitalkonto A", "Darlehenskonto", -1e5, group="Alpha GbR"), "liabilities")   # in der Gesellschaft: Schuld an den Gesellschafter
        self.assertEqual(role("Kapitalkonto Alpha GbR", "Sonstiges", 1e5), "participations")                       # privat: Teil der Beteiligung (Risikokapital)
        self.assertEqual(role("Gesellschafterdarlehen Alpha", "Darlehenskonto", 5e4), "participations")            # ebenso ein Gesellschafterdarlehen
        self.assertEqual(role("Eigenkapital A", "Sonstiges", -1e5, group="Alpha GbR"), "liabilities")       # Eigenkapital der Gesellschafter: wie ein Kapitalkonto
        self.assertEqual(role("Mietaval Laden", "Darlehenskonto", -3e4), "contingent")
        self.assertEqual(role("Bausparer", "Sparkonto", 2e4), "term_investments")
        self.assertEqual(role("P2P-Kredite", "Sonstiges", 5e3), "term_investments")                      # P2P is an investment, not a loan
        self.assertEqual(role("Sparkonto", "Sparkonto", 2e4, group="Anlagen"), "term_investments")      # Gruppe vor allgemeinem Typ
        self.assertEqual(role("Tagesgeld", "Sparkonto", 1e3, group="Liquidität"), "cash")
        self.assertEqual(role("Girokonto", "Girokonto", 1e3, group="Anlagen"), "cash")  # eindeutiger Typ vor Gruppe
        self.assertEqual(role("Haushaltskasse", "Bargeld", 300), "cash")
        self.assertEqual(role("Kreditkarte", "Kreditkarte", -300), "cash")
        self.login(); self.run_and_wait()
        code, ds = self.call("/api/dataset"); pb = ds["areas"][F.uid("ga")]
        self.assertEqual(pb["balance"]["outside"], [])                                   # Kapitalkonten zaehlen als Schuld der GbR
        rows = {r["id"]: r for r in pb["balance"]["rows"]}
        self.assertEqual(rows[F.uid("ga.kap.a")]["role"], "liabilities")
        saldo = {k["uuid"]: k["balance_amount"] for k in ds["accounts"] if not k["group"]}
        self.assertEqual(pb["balance"]["net_worth"]["2026-11"], round(sum(saldo[F.uid(k)] for k in ("ga.kk", "ga.immo", "ga.vd", "ga.kap.a", "ga.kap.b")), 2))
        code, h = self.call("/api/history?account=" + F.uid("priv.depot"))
        self.assertNotIn("geschaetzt_bis", h); self.assertIn("kein Stand bekannt", h["hint"])          # keine Schaetzung mehr
        # Pruefung im Verlauf-Fenster: Anfangssaldo und Buchungen
        code, h = self.call("/api/history?account=" + F.uid("priv.giro"))
        self.assertIn("opening_balance", h["check"]); self.assertGreater(h["check"]["bookings"], 0)

    def test_ohne_moneymoney_mit_letztem_stand(self):
        """Nach einem Neustart ohne laufendes MoneyMoney: letzter Stand aus dem Zwischenspeicher, Verlauf und Neuberechnung gehen."""
        self.login(); self.run_and_wait()
        for _ in range(100):
            if self.store.exists("moneymoney-ledger.bin"):
                break
            time.sleep(0.1)
        self.assertTrue(self.store.exists("moneymoney-ledger.bin"))

        class Weg(MockBridge):
            def export_accounts(self):
                raise mm_bridge.MoneyMoneyNotRunning("MoneyMoney läuft nicht")
            export_transactions = export_categories = lambda self, *a, **k: (_ for _ in ()).throw(mm_bridge.MoneyMoneyNotRunning("aus"))
        app2 = App(self.store, self.dir, bridge_factory=Weg)
        for _ in range(100):
            if app2.ledger is not None:
                break
            time.sleep(0.05)
        self.assertIsNotNone(app2.ledger); self.assertTrue(app2.ledger_from_cache)
        ok, err = app2.rebuild_report(wait=True)
        self.assertTrue(ok, err)
        self.assertEqual(len(app2.ledger.txs), len(self.app.ledger.txs))
        st = app2.status(True)
        self.assertTrue(st["moneymoney"]["from_cache"]); self.assertIsNotNone(st["moneymoney"]["as_of"])

    def test_bericht_im_hintergrund(self):
        """Verlauf-Aenderungen stossen den Neubau nur an; mehrere Anstoesse ergeben einen Lauf; Status zeigt den Fortschritt."""
        self.login(); self.run_and_wait()
        code, st = self.call("/api/status")
        self.assertFalse(st["report"]["running"]); self.assertIn("locked", st["moneymoney"])
        uuid = F.uid("priv.depot")
        for v in ("70000", "71000", "72000"):
            code, r = self.call("/api/history", {"account": uuid, "amounts": {"2026-09": v}}, warten=False)
            self.assertEqual(code, 200); self.assertEqual(r["report"], "requested")
        for _ in range(300):
            code, st = self.call("/api/status")
            if not st["report"]["running"] and st["report"]["as_of"]:
                break
            time.sleep(0.1)
        self.assertFalse(st["report"]["running"]); self.assertIsNone(st["report"]["error"]); self.assertIn("history", st["report"]["reason"])
        code, ds = self.call("/api/dataset")
        row = [z for z in ds["areas"][F.uid("priv")]["balance"]["rows"] if z["id"] == uuid][0]
        self.assertEqual(row["amounts"]["2026-09"], 72000.0)
        # Doppelte Pruefung wird abgewiesen, abgebrochene Verbindung bringt den Dienst nicht aus dem Tritt
        self.app.check_lock.acquire()
        try:
            self.assertEqual(self.call("/api/check", {})[0], 409)
        finally:
            self.app.check_lock.release()
        self.assertEqual(self.call("/api/check", {})[0], 200)
        # Fortschritt beim Lesen: Schritte gemeldet, Dauer je Schritt fuer die naechste Schaetzung gemerkt
        code, p = self.call("/api/check/status")
        self.assertFalse(p["running"]); self.assertEqual(p["step"], "done")
        self.assertEqual(set(self.store.load("state.json")["read_duration"]), {"accounts", "transactions", "parse", "portfolios", "categories", "save"})

    def test_tls_helpers(self):
        import tls_cert
        self.assertIsNone(tls_cert.cert_expiry(os.path.join(self.dir, "fehlt.crt")))
        cfg = {"ui": {"tls_cert": "/irgendwo/fremd.crt"}}
        self.assertFalse(tls_cert.renew_if_due(cfg, self.dir))                 # fremde Zertifikate werden nicht angefasst
        self.assertFalse(tls_cert.renew_if_due({"ui": {}}, self.dir))


class BrowserTest(unittest.TestCase):
    """Oberflaeche im echten Browser (Playwright, falls vorhanden)."""

    def test_ui(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-ui-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege")))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        shots = os.environ.get("KONTOR_SHOTS")
        stopped = False
        try:
            with sync_playwright() as p:
                b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2 if shots else 1)
                errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto("http://127.0.0.1:%d/" % port)
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn")
                wait_shell(pg)
                pg.wait_for_selector(".ov-grid .ov-plot svg")
                txt = pg.query_selector("#main").inner_text().lower()
                for needle in ("nettovermögen", "vermögensstruktur", "monatlicher cashflow", "vermögensbrücke"):
                    self.assertIn(needle, txt)
                self.assertIsNone(pg.query_selector("#main table"))                                     # the overview: charts only, no tables
                self.assertFalse(pg.evaluate("document.documentElement.scrollHeight > innerHeight + 2"))   # one screen: nothing to scroll
                # a click on a chart opens its place: the monthly cash flow, the net worth bridge, the balance chart, the table
                pg.click(".ov-card[data-ov='months']"); pg.wait_for_selector("[data-cfid='months'] svg")
                self.assertEqual(pg.evaluate("location.hash"), "#cashflow"); self.assertEqual(pg.evaluate("S.cfZeit"), "12m")
                pg.wait_for_timeout(300)
                self.assertTrue(pg.evaluate("(() => { const t = document.querySelector('[data-cfid=\"months\"]').getBoundingClientRect().top; return t >= -2 && (t < 60 || scrollY + innerHeight >= document.documentElement.scrollHeight - 2); })()"))
                pg.click("#nav a[href='#overview']"); pg.wait_for_selector(".ov-card[data-ov='nw'] svg")
                pg.click(".ov-card[data-ov='nw']"); pg.wait_for_selector("#bch"); pg.wait_for_timeout(300)
                self.assertEqual(pg.evaluate("location.hash"), "#balance")
                self.assertTrue(pg.evaluate("(() => { const t = document.querySelector('#bch').getBoundingClientRect().top; return t >= -2 && (t < 60 || scrollY + innerHeight >= document.documentElement.scrollHeight - 2); })()"))
                pg.click("#nav a[href='#overview']"); pg.wait_for_selector(".ov-card[data-ov='comp'] svg")
                pg.focus(".ov-card[data-ov='comp']"); pg.keyboard.press("Enter"); pg.wait_for_selector("tr.pos"); pg.wait_for_timeout(300)
                self.assertEqual(pg.evaluate("location.hash"), "#balance")
                self.assertTrue(pg.evaluate("(() => { const t = document.querySelector('.wrap.bil-tbl').getBoundingClientRect().top; return t >= -2 && (t < 60 || scrollY + innerHeight >= document.documentElement.scrollHeight - 2); })()"))
                pg.click("#nav a[href='#overview']"); pg.wait_for_selector(".ov-card[data-ov='wealth'] svg")
                pg.click(".ov-card[data-ov='wealth']"); pg.wait_for_selector("[data-cfid='wealth'] svg")
                pg.click("#nav a[href='#overview']"); pg.wait_for_selector(".ov-grid")
                # wealth building: per block its worth and its change (money in/out, value); the monthly cash flow takes a third
                self.assertTrue(pg.query_selector_all("#ov-build .ov-bs-r")); self.assertIn("Beteiligungen", pg.inner_text("#ov-build"))
                w = pg.evaluate("[document.querySelector('.ov-card[data-ov=\"months\"]').offsetWidth, document.querySelector('.ov-grid').offsetWidth]")
                self.assertLess(w[0], w[1] * 0.36)
                # computed: a participation (money in and value apart), property net of its linked loan (repaid), cash with an
                # account whose balance is only carried backwards (unknown, not estimated), the other debts (newly borrowed)
                got = pg.evaluate("""() => { const ms = []; for (let i = 0; i < 13; i++) { const d = new Date(2025, 9 + i, 1); ms.push(d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0')); }
                    const b = ms[0], k = ms[12], acc = (id, name, role, v0, v1, pb) => ({id, name, role, group: false, projected_before: pb || null, amounts: {[b]: v0, [k]: v1}});
                    const D = {months: [...ms, '2026-11'], actual_until: '2026-11', area: {kind: 'private'},
                      cashflow: {sums: {}, sections: [{name: 'valuation', rows: [{account: 'P', amounts: {'2026-03': 3000}}]}]},
                      balance: {net_worth: {}, rows: [acc('C', 'Giro', 'cash', 1000, 3000), acc('X', 'Depot', 'securities', 85000, 90000, '2026-06'), acc('P', 'Anteil', 'participations', 10000, 15000),
                        acc('I', 'Haus', 'real_estate', 400000, 400000), acc('L', 'Hausdarlehen', 'liabilities', -300000, -292800), acc('O', 'Kredit', 'liabilities', -5000, -6000)]}};
                    const keep = S.CFG.real_estate; S.CFG.real_estate = [{loan_accounts: {a: 'L | Hausdarlehen'}}];
                    try { CF.tips = []; const o = ovBuild(D), div = document.createElement('div'); div.innerHTML = o.svg;
                      return [...div.querySelectorAll('.ov-bs-r')].map(r => [r.querySelector('.ov-bs-n').textContent, r.querySelector('.ov-bs-d').textContent, r.querySelector('.ov-bs-s').textContent]); }
                    finally { S.CFG.real_estate = keep; } }""")
                self.assertEqual([g[0] for g in got], ["Beteiligungen", "Immobilien nach Darlehen", "Liquidität & Anlagen", "Übrige Schulden"])
                self.assertEqual(got[0][1:], ["+5.000 €", "15.000 € · Geldfluss +2.000 € · Wert +3.000 €"])
                self.assertEqual(got[1][1], "+7.200 €"); self.assertTrue(got[1][2].startswith("107.200 €"))
                self.assertEqual(got[2][1], "unbekannt"); self.assertEqual(got[2][2], "93.000 €")
                self.assertEqual(got[3][1:], ["-1.000 €", "-6.000 € · neu aufgenommen 1.000 €"])
                # the asset structure: a year before only where it is known; new or unknown: nothing, unchanged: ±0 %
                pg.hover("#ov-comp .ov-tile >> nth=1"); pg.wait_for_timeout(100)
                tiles = pg.evaluate("[...document.querySelectorAll('#ov-comp .ov-tile')].map(g => [...g.querySelectorAll('text')].map(x => x.textContent).join(' '))")
                self.assertFalse([x for x in tiles if "neu" in x])
                pg.click("#ov-build .ov-bs-r >> nth=0"); pg.wait_for_selector(".wrap.bil-tbl"); self.assertEqual(pg.evaluate("location.hash"), "#balance")
                pg.click("#nav a[href='#overview']"); pg.wait_for_selector(".ov-grid")
                self.assertRegex(pg.inner_text(".ov-card[data-ov='comp'] .ov-head"), r"Vermögen \w+ \d\d")
                # hovering a chart: the figures under the pointer (a month, a tile, a step of the bridge, a month of the net worth)
                for sel, needle in (("#ov-months .cf-hit >> nth=3", "Veränderung Bankguthaben"), ("#ov-comp .ov-tile >> nth=0", "Anteil"),
                                    ("#ov-wealth .cf-hit >> nth=1", "€"), ("#ov-nw .ov-pt >> nth=5", "ggü. Vormonat")):
                    pg.hover(sel); pg.wait_for_timeout(120)
                    self.assertFalse(pg.evaluate("document.querySelector('#cf-tip').classList.contains('hidden')"), sel); self.assertIn(needle, pg.inner_text("#cf-tip"))
                pg.mouse.move(5, 5); pg.wait_for_timeout(100); self.assertTrue(pg.evaluate("document.querySelector('#cf-tip').classList.contains('hidden')")); self.assertNotIn("Bilanzsumme", pg.inner_text(".ov-card[data-ov='comp'] .ov-head"))
                if shots: pg.screenshot(path=os.path.join(shots, "ui_uebersicht.png"), full_page=True)
                # Datenstand unten links (zweistufig), keine Infozeile mehr in der Übersicht, Synchronisieren
                sm = pg.query_selector("#status-mini").inner_text()
                self.assertIn("Banken → MM", sm); self.assertIn("MM → Kontor", sm); self.assertNotIn("nächster", sm)
                # the page knows the version of its files: a newer one at the service (also after signing in again) loads it again
                self.assertEqual(pg.evaluate("PAGE_VERSION"), core.version()); self.assertEqual(pg.inner_text("#ver"), "v" + core.version())
                self.assertFalse(pg.evaluate("checkVersion(PAGE_VERSION)"))
                self.assertTrue(pg.evaluate("checkVersion.on = true; const r = checkVersion('9.9.9'); checkVersion.on = false; sessionStorage.removeItem('kontor.reload'); r"))
                # an old token (signed in again in another window): taken anew, the request goes through
                self.assertTrue(pg.evaluate("async () => { const ok = S.csrf; S.csrf = 'old'; const r = await api('/api/bookings/plan', {hold: [], changes: {}}); return S.csrf === ok && 'proposals' in r; }"))
                self.assertIsNone(pg.query_selector(".status-strip"))
                def sync():
                    pg.evaluate("document.querySelector('#toast').textContent = ''")
                    pg.click("#sync-btn")
                    for _ in range(150):
                        t = pg.query_selector("#toast").inner_text()
                        if "Synchronisiert" in t:
                            return t
                        pg.wait_for_timeout(200)
                    return pg.query_selector("#toast").inner_text()
                self.assertIn("Synchronisiert", sync())          # erster Lauf nach eigenen Buchungen: vollständig
                runs_vorher = len(store.load("state.json").get("history_source", []))
                self.assertIn("keine Änderung", sync())
                self.assertEqual(len(store.load("state.json").get("history_source", [])), runs_vorher)      # ohne Änderung kein neuer Regellauf
                self.assertFalse(pg.query_selector("#sync-btn").is_disabled())
                # Bereichsauswahl steht oben rechts an derselben Stelle, egal wie lang der Seitentitel ist
                x_ueb = pg.evaluate("document.querySelector('#bereich-seg').getBoundingClientRect().right")
                pg.click("#nav a[href='#planning']"); pg.wait_for_selector("#main .toolbar #modus-seg")
                self.assertEqual(x_ueb, pg.evaluate("document.querySelector('#bereich-seg').getBoundingClientRect().right"))
                self.assertNotIn("Privat", pg.query_selector("#main .toolbar").inner_text())            # Bereich nicht doppelt genannt
                pg.click("#nav a[href='#overview']"); pg.wait_for_selector(".ov-grid")
                # Status unten links fuehrt zur Seite Synchronisierung
                pg.click("#status-mini .sm-link"); pg.wait_for_selector("#sync-now")
                main = pg.query_selector("#main").inner_text()
                self.assertFalse(pg.query_selector(".sync-table")); self.assertNotIn("Verkäuferdarlehen", main)      # no list of accounts: only what lags
                self.assertNotIn("Depots: Wertverlauf", main); self.assertFalse(pg.query_selector(".ab-sel"))
                self.assertIn("MoneyMoney-Sync", pg.inner_text("#main .tabs .on"))
                pg.evaluate("location.hash = '#accounts'"); pg.wait_for_selector(".acct-table .ab-sel")             # online or offline: an account's own setting
                self.assertIn("Letzter Abruf", pg.eval_on_selector("tr[data-uuid='%s'] .ab-sel" % F.uid("priv.giro"), "e => e.title"))
                # portfolios' history and the import from a file: under Kontostände
                pg.evaluate("location.hash = '#accounts/history'"); pg.wait_for_selector(".dep-hist")
                self.assertIn("Depots: Wertverlauf", pg.inner_text("#main")); self.assertTrue(pg.query_selector("#hi-drop"))
                pg.click("#nav a[href='#overview']"); pg.wait_for_selector(".ov-grid")
                # Bereich wechseln
                pg.click("#bereich-seg button:nth-child(2)"); pg.wait_for_timeout(500)
                self.assertEqual(pg.evaluate("document.querySelector('#bereich-seg .on').textContent"), "Alpha GbR")
                if shots: pg.screenshot(path=os.path.join(shots, "ui_uebersicht_gbr.png"), full_page=True)
                pg.click("#bereich-seg button:nth-child(1)"); pg.wait_for_timeout(300)
                for tab in ("balance", "cashflow", "planning", "properties", "tax", "transactions", "bookings", "categories", "accounts", "settings", "help"):
                    pg.click("#nav a[href='#%s']" % tab); pg.wait_for_timeout(400)
                    self.assertTrue(pg.query_selector("#main").inner_html().strip(), tab)
                    self.assertTrue(tab == "help" or pg.query_selector("#page-title .page-hq[data-tip]"), tab)          # beside every title: what the page does
                    if shots: pg.screenshot(path=os.path.join(shots, "ui_%s.png" % tab), full_page=(tab in ("accounts", "settings", "tax", "planning", "help", "balance")))
                # the log: not in the menu -- below the help's topics and under Sichern & Zurücksetzen (the menu marks the settings)
                self.assertIsNone(pg.query_selector("#nav a[href='#log']"))
                pg.click(".help-toc a.help-toc-x[href='#log']"); pg.wait_for_selector("#log-min")
                self.assertTrue(pg.query_selector("#nav a.on[href='#settings']"))
                pg.evaluate("location.hash = '#settings/backup'"); pg.wait_for_selector("#main a[href='#log']")
                # the help icon beside a title: a click opens its section; a chart's icon its own paragraph
                pg.click("#nav a[href='#balance']"); pg.wait_for_selector("#bch svg")
                self.assertEqual(pg.get_attribute("#page-title .page-hq", "data-help"), "balance-sheet"); self.assertEqual(pg.get_attribute("#bch .hq", "data-help"), "balance-sheet-chart")
                pg.click("#bch .hq"); pg.wait_for_selector("#hl-balance-sheet-chart")
                self.assertEqual(pg.evaluate("location.hash"), "#help/balance-sheet-chart")
                # a page of Kontor named in the help ("Einstellungen → Zugang", "unter Kategorisieren") opens it -- marked as a jump into
                # Kontor; a jump within the help stays one (#help/…); nothing inside a heading or code becomes a link
                jumps = pg.evaluate("[...document.querySelectorAll('#help-body a.app-jump')].map(a => [a.textContent, a.getAttribute('href')])")
                self.assertIn(["Einstellungen → Zugang", "#settings/access"], jumps); self.assertIn(["Konten & Regeln → Kontostände", "#accounts/history"], jumps)
                self.assertTrue(any(h == "#categories" and x == "Kategorisieren" for x, h in jumps), jumps)
                self.assertFalse(pg.evaluate("!!document.querySelector('#help-body h3 a.app-jump, #help-body code a.app-jump, #help-body a a')"))
                self.assertTrue(pg.evaluate("[...document.querySelectorAll('#help-body a[href^=\"#help/\"]')].every(a => !a.classList.contains('app-jump'))"))
                pg.click("#help-body a.app-jump[href='#settings/access']"); pg.wait_for_selector("#nav a.on[href='#settings']")
                self.assertEqual(pg.evaluate("location.hash"), "#settings/access")
                # printing one chart: its own menu (right click), everything beside it left out while printing, then back
                pg.click("#nav a[href='#balance']"); pg.wait_for_selector("#bch svg"); pg.evaluate("window.print = () => { PRINT.printed = document.body.classList.contains('print-one') && !!document.querySelector('.print-off'); }")
                pg.wait_for_timeout(800)          # the page settled (a scroll of the page closes the menu)
                pg.click("#bch .bch-head", button="right"); pg.wait_for_selector("#ctx button")
                pg.dispatch_event("#ctx button", "click"); self.assertTrue(pg.evaluate("PRINT.printed")); self.assertIsNone(pg.query_selector("#ctx"))
                pg.evaluate("document.documentElement.dataset.theme = 'dark'")
                pg.evaluate("window.dispatchEvent(new Event('beforeprint'))"); self.assertIn("Kontor", pg.inner_text("#print-head"))
                self.assertEqual(pg.evaluate("document.documentElement.dataset.theme"), "light")                   # printed: always light
                pg.evaluate("window.dispatchEvent(new Event('afterprint'))"); self.assertEqual(pg.evaluate("document.documentElement.dataset.theme"), "dark")
                pg.evaluate("delete document.documentElement.dataset.theme")
                self.assertFalse(pg.evaluate("!!document.querySelector('.print-off, .print-path, #print-head') || document.body.classList.contains('print-one')"))
                # every tab of "Konten & Regeln" and "Einstellungen" draws (the old pages live there now)
                for h in ("#accounts/areas", "#accounts/history", "#accounts/positions", "#accounts/rules", "#accounts/tax", "#settings/moneymoney", "#settings/access", "#settings/receipts", "#settings/updates", "#settings/backup", "#setup"):
                    pg.evaluate("location.hash = '%s'" % h); pg.wait_for_timeout(400)
                    self.assertEqual(pg.evaluate("location.hash"), h); self.assertTrue(pg.query_selector("#main").inner_html().strip(), h)
                    self.assertIsNone(pg.query_selector("#main .banner.err"), h)
                # Updates: changes by major version -- the newest three with their overview in view, single versions folded
                # (a click shows them), the older major versions folded together; one in work before its overview is written (the
                # first steps after a big one, 3.18.1): its topics in view instead
                pg.evaluate("location.hash = '#settings/updates'"); pg.wait_for_selector("#main .cl-series h3")
                cl = pg.evaluate("""(() => { const s = [...document.querySelectorAll('#main .cl-series')];
                  const shown = s.filter(x => !x.closest('.cl-older')), over = shown[0].querySelector(':scope > .cl li, :scope > .cl-topics');
                  return {shown: shown.map(x => x.dataset.series), older: s.length - shown.length, first: over ? over.offsetHeight : 0,
                          open: shown.some(x => x.querySelector('.cl-versions').open), folded: !document.querySelector('.cl-older').open}; })()""")
                self.assertEqual(len(cl["shown"]), 3); self.assertEqual(cl["shown"][0], changelog.release_of(updates.current_version()))
                self.assertGreater(cl["first"], 0); self.assertFalse(cl["open"]); self.assertTrue(cl["folded"]); self.assertGreater(cl["older"], 0)
                self.assertEqual(pg.evaluate("document.querySelector('.cl-series').classList.contains('wip')"), not updates.current_version().endswith(".0"))   # steps: in progress
                pg.click(".cl-series .cl-versions > summary")
                until(pg, "document.querySelector('.cl-series .cl-versions').open")
                self.assertIn(updates.current_version(), pg.inner_text(".cl-series .cl-versions h4"))   # newest first
                # requests the page makes on its own a minute after you last touched it say so (they keep no session open)
                bg = []
                pg.on("request", lambda r: bg.append(r.headers.get("x-kontor-background")) if r.url.endswith("/api/status") else None)
                pg.evaluate("USER_ACT = Date.now() - 120000"); pg.evaluate("api('/api/status')"); pg.wait_for_timeout(200)
                self.assertEqual(bg[-1], "1")
                pg.mouse.move(40, 40); pg.mouse.move(60, 60); pg.evaluate("api('/api/status')"); pg.wait_for_timeout(200)
                self.assertIsNone(bg[-1])
                pg.evaluate("location.hash = '#overview'"); pg.wait_for_timeout(300)               # the setup in the menu only while a step is open
                self.assertEqual(pg.evaluate("document.querySelector('#nav-setup').classList.contains('hidden')"), not pg.evaluate("setupOpen()"))
                # Cashflow: both checks against the balance sheet as ✓ at the change in cash and in net worth; no row of their own while all adds up
                pg.click("#nav a[href='#cashflow']"); pg.wait_for_selector("#main table.cf-tbl:not(.cf-names) tr.total")
                F_ = "#main table.cf-tbl:not(.cf-names)"; N_ = "#main table.cf-names"        # the figures; the names pinned as one piece over them
                # the row lines beside the names are the figures' own, seen through (Safari may place the pinned table a fraction apart)
                self.assertTrue(pg.evaluate("[...document.querySelectorAll('.cf-pair > .cf-names tbody td')].every(c => { const s = getComputedStyle(c); return s.backgroundClip === 'padding-box' && s.borderBottomColor === 'rgba(0, 0, 0, 0)'; })"))
                # it opens on the last finished month, the running one beside it and (four columns or more) the first plan month
                vis = pg.evaluate("""(() => { const w = document.querySelector('#main .wrap'), sw = w.querySelector('thead th').offsetWidth, x0 = w.scrollLeft + sw - 1, x1 = w.scrollLeft + w.clientWidth + 1;
                  const ths = [...w.querySelectorAll('thead th[data-key]')], cur = ths.findIndex(th => th.dataset.cur), real = ths.filter(th => !(S.mode !== 'years' && th.classList.contains('year')));
                  const seen = real.filter(th => colX(w, th) >= x0 && colX(w, th) + th.offsetWidth <= x1).map(th => th.dataset.key);
                  const last = real[real.indexOf(ths[cur]) - 1].dataset.key, plan = real.slice(real.indexOf(ths[cur]) + 1).filter(th => th.classList.contains('plan')).map(th => th.dataset.key);
                  return {seen, last, cur: ths[cur].dataset.key, plan}; })()""")
                self.assertIn(vis["last"], vis["seen"]); self.assertIn(vis["cur"], vis["seen"])
                if len(vis["seen"]) >= 4: self.assertIn(vis["plan"][0], vis["seen"])
                if len(vis["seen"]) < 8: self.assertNotIn(vis["plan"][1], vis["seen"])
                self.assertEqual(pg.evaluate("firstYear(B())"), int(vis["cur"][:4]) - 1)                     # the running year and the one before
                self.assertEqual(len(pg.query_selector_all(F_ + " tr.check")), 0)
                self.assertEqual(pg.eval_on_selector_all(F_ + " tr.total", "e => e.map(r => r.querySelectorAll('.off-mark').length > 0)"), [False, False])   # all adds up: no mark
                self.assertIsNone(pg.query_selector(F_ + " tr.bal")); self.assertIsNone(pg.query_selector(F_ + " tr.fcf"))      # overview: start and end inside, no FCF
                # Safari draws pinned cells one by one, too late while scrolling: the names are one table, the figures have no pinned cell
                self.assertEqual(pg.evaluate("[...document.querySelectorAll('#main .cf-pair td')].filter(c => getComputedStyle(c).position === 'sticky').length"), 0)
                self.assertEqual(pg.evaluate("getComputedStyle(document.querySelector('#main .cf-names')).position"), "sticky")
                self.assertEqual(pg.evaluate("""(() => { const a = [...document.querySelectorAll('#main table.cf-tbl:not(.cf-names) tr')], b = [...document.querySelectorAll('#main .cf-names tr')];
                    return a.length === b.length && a.every((r, i) => Math.abs(r.getBoundingClientRect().top - b[i].getBoundingClientRect().top) < 1 && Math.abs(r.offsetHeight - b[i].offsetHeight) < 1); })()"""), True)
                self.assertFalse(pg.evaluate("[...document.querySelectorAll('#main td.plan, #main td.part')].some(c => getComputedStyle(c).opacity !== '1')"))
                self.assertFalse(pg.query_selector_all("tr.check td.warn"))
                self.assertNotIn("✓", pg.inner_text(F_ + " tr.total"))
                # a difference: its row below the change in cash, with the amount (made up); the ✓ stays where it adds up
                pg.evaluate("""(() => { const D = B(), m = D.months.filter(m => m < D.actual_until).slice(-1)[0]; window._keep = [m, D.cashflow.reconciliation[m].diff_cash]; D.cashflow.reconciliation[m].diff_cash = 12; return route(); })()""")
                pg.wait_for_timeout(200); self.assertIsNone(pg.query_selector(F_ + " tr.check"))          # inside the change in cash: a small "!" says so
                self.assertEqual(len(pg.query_selector_all(F_ + " tr[data-tog='t:bank'] .off-mark")), 1)
                pg.evaluate("S.cfTog['t:bank'] = true; route()")
                pg.wait_for_selector(F_ + " tr.check"); self.assertEqual(len(pg.query_selector_all(F_ + " tr.check")), 1); self.assertIn("12", pg.inner_text(F_ + " tr.check"))
                # a click on it: its reasons in the side panel (here without single bookings behind them)
                pg.evaluate("(() => { const u = B().cashflow.reconciliation[window._keep[0]]; window._keep.push(u.reasons_cash); u.reasons_cash = [['ue_rest', 12, '']]; return route(); })()"); pg.wait_for_timeout(200)
                pg.click(F_ + " tr.check td.tx[data-chk]"); pg.wait_for_selector("#drawer.open .cf-tx-why li")
                self.assertTrue(pg.inner_text("#drawer h2").startswith("Abgleich mit der Bilanz · ")); self.assertIn("Ohne erkannte Ursache", pg.inner_text("#drawer .cf-tx-why"))
                pg.keyboard.press("Escape"); pg.evaluate("B().cashflow.reconciliation[window._keep[0]].reasons_cash = window._keep.pop()")
                pg.evaluate("delete S.cfTog['t:bank']"); pg.wait_for_timeout(50)
                pg.evaluate("(() => { const D = B(); D.cashflow.reconciliation[window._keep[0]].diff_cash = window._keep[1]; return route(); })()"); pg.wait_for_timeout(200)
                self.assertEqual(len(pg.query_selector_all(F_ + " tr.check")), 0)
                # one outline: sections open and close, positions open to their categories; three levels (overview: sections and results only)
                self.assertEqual(pg.get_attribute("#cf-ebene button.on", "aria-label"), "Hauptebenen")   # four levels as icons, named; the most reduced first
                self.assertEqual(len(pg.query_selector_all("#cf-ebene button svg")), 4)
                self.assertTrue(pg.query_selector("#main .cf-tbl thead th:first-child #cf-ebene"))       # in the table, over the triangles
                self.assertTrue(pg.query_selector("#main .cf-tbl thead th:first-child a.cf-set[href='#accounts/positions']"))   # the gear to the positions
                self.assertIsNone(pg.query_selector("#main .toolbar a[href='#accounts/positions']"))
                # iPhone: one large triangle -- each tap a level further, after everything closed again
                lv = lambda: pg.evaluate("S.cfEbene")
                for want in (1, 2, 3, 0, 1, 2):
                    pg.evaluate("document.querySelector('.cf-lv-btn').click()"); pg.wait_for_timeout(250)
                    self.assertEqual(lv(), want)
                # a cash flow statement: operating (income and expenses within), investing, financing -- then the cash and net worth
                tops = pg.eval_on_selector_all(F_ + " tr.sec", "e => e.map(x => x.dataset.tog)")
                self.assertEqual(tops[:3], ["s:operating", "s:investing", "s:financing"])
                self.assertEqual(pg.eval_on_selector_all(F_ + " tr.sec2", "e => e.map(x => x.dataset.tog)"), ["s:income", "s:expenses"])
                body = pg.inner_text(N_ + " tbody")
                self.assertEqual(body.count("Überschuss"), 1)                                           # the operating section's name, no extra result line
                for gone in ("Nach Zins und Tilgung", "Rohertrag"):
                    self.assertNotIn(gone, body)
                self.assertNotIn("Umschichtung", body.replace("Umschichtungen", ""))                 # transfers are no row; moves between accounts are
                self.assertIn("Tilgung", pg.inner_text(N_ + " tr.sub[data-tog='g:financing|Tilgung']")); self.assertIn("Darlehen Lindenstraße", body)
                self.assertIsNone(pg.query_selector("tr.det"))
                pg.click("button.disc[data-tog^='d:']"); pg.wait_for_selector("tr.det")                 # a position: its categories
                pg.click(N_ + " tr.sec2[data-tog='s:income'] td"); pg.wait_for_timeout(200)      # income closes (its total stays)
                self.assertIsNone(pg.query_selector("tr[data-key^='income/']")); self.assertTrue(pg.query_selector("tr[data-key^='expenses/']"))
                pg.click("#cf-ebene button[data-e='0']"); pg.wait_for_timeout(200)                        # main lines: the three cash flows, the results
                self.assertEqual(pg.eval_on_selector_all(F_ + " tbody tr", "e => e.filter(x => !x.matches('.sec, .sec2, .total, .bal, .check')).length"), 0)
                self.assertEqual(pg.eval_on_selector_all(F_ + " tr.sec", "e => e.map(x => x.dataset.tog)")[:3], ["s:operating", "s:investing", "s:financing"])
                pg.click("#cf-ebene button[data-e='1']"); pg.wait_for_timeout(200)                        # overview: activities with their kinds, no positions
                self.assertEqual(len(pg.query_selector_all("#main .cf-tbl tr[data-key^='income/'], #main .cf-tbl tr[data-key^='expenses/'], #main .cf-tbl tr[data-key^='investing/']")), 0)
                self.assertTrue(pg.query_selector("tr.sec2[data-tog='s:income']")); self.assertTrue(pg.query_selector("tr.sub[data-tog='g:investing|Wertpapiere & Geldanlagen']"))
                self.assertEqual(len(pg.query_selector_all(F_ + " tr.total")), 2); self.assertEqual(len(pg.query_selector_all(F_ + " tr.check")), 0)
                self.assertLess(pg.evaluate("document.querySelector('#main .cf-tbl').offsetHeight"), 760)   # fits on a page
                # from the level "positions": the free cash flow (CFO + CFI) and the cash at the start and the end inside its change
                pg.click("#cf-ebene button[data-e='2']"); pg.wait_for_selector(F_ + " tr.fcf")
                # the change in net worth opens like the change in cash: net worth at the start and the end (from the balance sheet)
                pg.evaluate("S.cfTog['t:nv'] = true; route()"); pg.wait_for_timeout(300)
                nvr = pg.eval_on_selector_all(F_ + " tr[data-tog='t:nv'] ~ tr.bal td.to-bal", "e => e.map(td => td.dataset.bal)")
                self.assertTrue(nvr and all(x.startswith("nw|") for x in nvr))
                pg.evaluate("delete S.cfTog['t:nv']; route()"); pg.wait_for_timeout(300)
                # opening a row far down keeps it where it was on the screen (the page is drawn anew)
                rowtop = "document.querySelector('#main table.cf-tbl:not(.cf-names) tr[data-tog=\"t:bank\"]').getBoundingClientRect().top"
                pg.evaluate("document.querySelector('#main table.cf-tbl:not(.cf-names) tr[data-tog=\"t:bank\"]').scrollIntoView({block: 'end'})"); pg.wait_for_timeout(150)
                y0 = pg.evaluate(rowtop); pg.click(N_ + " tr[data-tog='t:bank'] td"); pg.wait_for_timeout(400)
                self.assertLess(abs(pg.evaluate(rowtop) - y0), 8)
                pg.click(N_ + " tr[data-tog='t:bank'] td"); pg.wait_for_timeout(300)
                val = lambda sel: [float(x.strip().replace(".", "").replace(",", ".").replace("\u2212", "-") or 0) for x in pg.eval_on_selector_all(sel + " td", "e => e.slice(1, 4).map(c => c.firstChild ? c.firstChild.textContent + (c.childNodes[1] && c.childNodes[1].nodeType === 1 && !c.childNodes[1].classList.contains('ok-mark') ? c.childNodes[1].textContent : '') : '')")]
                o, i2, f = val(F_ + " tr.sec[data-tog='s:operating']"), val(F_ + " tr.sec[data-tog='s:investing']"), val(F_ + " tr.fcf")
                self.assertEqual([round(a + b, 2) for a, b in zip(o, i2)], f)
                self.assertEqual(len(pg.query_selector_all(F_ + " tr.bal")), 4)          # cash and net worth: start and end each
                # a year with plan months: no ✓ (only actual months are checked); the end of February
                yi = pg.evaluate("[...document.querySelectorAll('#main table.cf-tbl:not(.cf-names) thead th')].findIndex(th => th.dataset.key === B().actual_until.slice(0, 4))")
                if yi > 0 and pg.evaluate("S.plan"):
                    self.assertEqual(pg.evaluate("[...document.querySelectorAll('#main table.cf-tbl:not(.cf-names) tr.total')].map(r => !!r.cells[%d].querySelector('.off-mark'))" % yi), [False, False])
                self.assertEqual(pg.evaluate("[monthEnd('2028-02'), monthEnd('2026-02'), monthEnd('2026-12')]"), ["2028-02-29", "2026-02-28", "2026-12-31"])
                pg.click("#cf-ebene button[data-e='3']"); pg.wait_for_selector("tr.det")                 # details: everything open
                self.assertGreater(len(pg.query_selector_all(F_ + " tr.det")), 2)
                # a row opened or closed: the page does not move, not even a little (no fade-in when the same page is drawn again)
                for _ in range(2):
                    y0 = pg.evaluate("(() => { const r = document.querySelector('#main table.cf-tbl:not(.cf-names) tr[data-tog=\"s:expenses\"]'); window.scrollBy(0, r.getBoundingClientRect().top - 300); return r.getBoundingClientRect().top; })()")
                    pg.click(N_ + " tr[data-tog='s:expenses'] td >> nth=0"); pg.wait_for_timeout(400)
                    self.assertAlmostEqual(pg.evaluate("document.querySelector('#main table.cf-tbl:not(.cf-names) tr[data-tog=\"s:expenses\"]').getBoundingClientRect().top"), y0, delta=0.6)
                # a figure shows the bookings behind it -- also a section's (all its rows), in the side panel; only the name opens or closes it
                exp = pg.evaluate("""(() => { const td = [...document.querySelectorAll('#main table.cf-tbl:not(.cf-names) tr.sec[data-tog="s:investing"] td.tx')].pop(), c = CF.tblCols[td.cellIndex - 1],
                    zs = CF.zs[+td.parentNode.dataset.zs].zs; td.scrollIntoView({block: 'center', inline: 'center'}); return zs.reduce((a, z) => a + c.months.reduce((b, m) => b + ((z.n || {})[m] || 0), 0), 0); })()""")
                pg.click(F_ + " tr.sec[data-tog='s:investing'] td.tx >> nth=-1"); pg.wait_for_selector("#drawer.open #cftx-page")
                got = len(pg.query_selector_all("#drawer tbody tr")); self.assertGreater(got, 0); self.assertLessEqual(got, exp)     # fetched on the click (each booking once)
                self.assertTrue(pg.inner_text("#drawer h2").startswith("Investitionen · "))                # named as the row, without its abbreviation
                self.assertTrue(pg.query_selector(F_ + " tr[data-key^='investing/']")); pg.click("#drawer .close"); pg.wait_for_timeout(200)       # still open
                pg.click(N_ + " tr.sec[data-tog='s:investing'] td"); pg.wait_for_timeout(250)
                self.assertIsNone(pg.query_selector(F_ + " tr[data-key^='investing/']"))
                pg.click(N_ + " tr.sec[data-tog='s:investing'] td"); pg.wait_for_timeout(250)
                # a figure double-clicked: its row closes (as on the name), no side panel stays open; held: it opens again
                pg.dblclick(F_ + " tr.sec[data-tog='s:investing'] td.tx >> nth=-1"); pg.wait_for_timeout(400)
                self.assertIsNone(pg.query_selector(F_ + " tr[data-key^='investing/']")); self.assertFalse(pg.evaluate("$('#drawer').classList.contains('open')"))
                bx = pg.query_selector(F_ + " tr.sec[data-tog='s:investing'] td.tx >> nth=-1").bounding_box()
                pg.mouse.move(bx["x"] + bx["width"] / 2, bx["y"] + bx["height"] / 2); pg.mouse.down(); pg.wait_for_timeout(750); pg.mouse.up(); pg.wait_for_timeout(300)
                self.assertTrue(pg.query_selector(F_ + " tr[data-key^='investing/']")); self.assertFalse(pg.evaluate("$('#drawer').classList.contains('open')"))
                kat = pg.eval_on_selector(F_ + " tr.det[data-kat]", "tr => tr.dataset.kat")
                pg.click(F_ + " tr.det[data-kat] td:nth-child(2)"); pg.wait_for_selector("#drawer.open #cftx-page")      # a side panel: the cash flow stays
                pg.click(F_ + " tr.det[data-kat] td:nth-child(2)"); pg.wait_for_timeout(250)                    # the same figure again: closed
                self.assertFalse(pg.evaluate("$('#drawer').classList.contains('open')"))
                pg.click(F_ + " tr.det[data-kat] td:nth-child(2)"); pg.wait_for_selector("#drawer.open #cftx-page")      # and again: open
                pg.click("#page-title", position={"x": 4, "y": 4}); pg.wait_for_timeout(100); self.assertFalse(pg.evaluate("$('#drawer').classList.contains('open')"))
                pg.click(F_ + " tr.det[data-kat] td:nth-child(2)"); pg.wait_for_selector("#drawer.open #cftx-page", timeout=2000)   # closed beside it, the figure at once: open (3.17.80)
                self.assertEqual(pg.evaluate("S.tab"), "cashflow"); self.assertTrue(pg.query_selector_all("#drawer tbody tr"))
                pg.click("#cftx-page"); pg.wait_for_selector("#uf-von")                                  # ... and from there the page, to correct
                self.assertEqual(pg.evaluate("S.uf.kats"), [kat]); self.assertEqual(pg.evaluate("S.tab"), "transactions")
                # unclear bookings (by their ids) open the same side panel
                pg.click("#nav a[href='#cashflow']"); pg.wait_for_selector(F_ + " tr.det")
                pg.evaluate("""api('/api/transactions?limit=2').then(r => cfOpenTx({ids: r.transactions.map(u => u.id), months: [r.transactions[1].date.slice(0, 7), r.transactions[0].date.slice(0, 7)].sort(), title: 'unclear'}))""")
                pg.wait_for_selector("#drawer.open #cftx-page"); self.assertEqual(pg.evaluate("S.tab"), "cashflow")
                self.assertEqual(len(pg.query_selector_all("#drawer tbody tr")), 2); pg.click("#drawer .close")
                pg.click("#nav a[href='#transactions']"); pg.wait_for_selector("#uf-von")
                pg.evaluate("Object.assign(S.uf, {kats: null, date_from: '', date_to: '', title: '', est: false, ext: false})")
                pg.click("#nav a[href='#cashflow']"); pg.wait_for_selector(F_ + " tr.det")
                pg.click("#cf-ebene button[data-e='2']"); pg.wait_for_timeout(200)
                for tip in pg.eval_on_selector_all("#main .cf-tbl .hq", "e => e.map(x => x.dataset.tip)"):  # headings are explained by their "?"
                    self.assertTrue(tip)
                self.assertNotIn("Tilgung +", pg.inner_text(N_))
                # the month view starts a year back; the year stepper moves its first year back and forth
                first = pg.evaluate("document.querySelector('#main thead th[data-key]').dataset.key")
                n = len(pg.query_selector_all("#main thead th[data-key]"))
                pg.click("#von-jahr button[data-d='-1']"); pg.wait_for_timeout(300)                      # an earlier year: it starts with it
                self.assertLess(pg.evaluate("document.querySelector('#main thead th[data-key]').dataset.key"), first)
                self.assertGreater(len(pg.query_selector_all("#main thead th[data-key]")), n)
                self.assertTrue(pg.is_disabled("#von-jahr button[data-d='-1']"))                        # no earlier data
                self.assertEqual(pg.evaluate("document.querySelector('#main .wrap').scrollLeft"), 0)
                pg.click("#von-jahr button[data-d='1']"); pg.wait_for_timeout(300)
                self.assertEqual(pg.evaluate("document.querySelector('#main thead th[data-key]').dataset.key"), first)
                self.assertIsNone(pg.evaluate("S.vonJahr"))
                # scrolling sideways is left alone (no snapping a moment later)
                pg.evaluate("document.querySelector('#main .wrap').scrollLeft = 37"); pg.wait_for_timeout(700)
                self.assertEqual(pg.evaluate("document.querySelector('#main .wrap').scrollLeft"), 37)
                pg.click("button.disc[data-tog^='d:']"); pg.wait_for_selector("tr.det")                 # ... and a row opened moves nothing
                self.assertEqual(pg.evaluate("document.querySelector('#main .wrap').scrollLeft"), 37)
                pg.click("button.disc[data-tog^='d:']"); pg.wait_for_timeout(200)
                # charts below the table: one period for all, colour = activity, each mark with its figures
                num = lambda t: int("".join(c for c in t.replace("\u2212", "-") if c.isdigit() or c == "-"))
                want = pg.evaluate("""(() => { const D = B(), ms = D.months.filter(m => m < D.actual_until).slice(-12), s = n => Math.round(ms.reduce((a, m) => a + (D.cashflow.sums[m][n] || 0), 0));
                    const prev = D.months[D.months.indexOf(ms[0]) - 1]; return {ein: s('income'), aus: s('expenses'), cash: s('cash_change'), start: Math.round(D.cashflow.sums[prev].bank), end: Math.round(D.cashflow.sums[ms[11]].bank)}; })()""")
                # the table's bottom rows add up: change in cash + moves between accounts + changes in value = change in net worth
                tb = pg.evaluate("""(() => { const v = tr => tr ? [...tr.querySelectorAll('td')].slice(1).map(td => td.textContent.replace('✓', '').trim()) : null;
                  return [v(document.querySelector('.cf-tbl tr[data-tog="t:bank"]')), v(document.querySelector('.cf-tbl tr[data-tog="t:umsch"]')),
                    v(document.querySelector('.cf-tbl tr[data-tog="s:valuation"]')), v([...document.querySelectorAll('.cf-tbl tr.total')].pop())]; })()""")
                self.assertTrue(tb[1], "Umschichtungen")
                pn = lambda x: float(x.replace(".", "").replace(",", ".").replace("−", "-")) if x and x.strip() not in ("", "–") else 0.0
                for i in range(len(tb[3])):
                    self.assertAlmostEqual(pn(tb[0][i]) + pn(tb[1][i]) + (pn(tb[2][i]) if tb[2] else 0), pn(tb[3][i]), delta=0.02, msg=i)
                # 1. cash bridge: opening cash, each activity with its sum and its parts, closing cash; every bar starts where the one before ended
                rows = pg.eval_on_selector_all("#cf-bridge .cf-br-row", "e => e.map(r => [r.classList[1], r.getAttribute('aria-label').split(': ')[0], r.querySelector('.cf-br-v').textContent])")
                self.assertEqual((rows[0][:2], rows[-1][:2]), (["tot", "Anfangsbestand"], ["tot", "Endbestand"]))
                self.assertEqual((num(rows[0][2]), num(rows[-1][2])), (want["start"], want["end"]))
                kids = {n: num(v) for k, n, v in rows if k == "kid"}
                self.assertEqual((kids["Einnahmen"], kids["Ausgaben"]), (want["ein"], want["aus"])); self.assertIn("Tilgung", kids); self.assertIn("Wertpapiere & Geldanlagen", kids)
                grp = [(n, num(v)) for k, n, v in rows if k == "grp"]
                self.assertEqual([n.split()[0] for n, _ in grp], ["Überschuss", "Investitionen", "Finanzierung"])
                self.assertLessEqual(abs(sum(v for _, v in grp) - (want["end"] - want["start"])), 3)      # rounded to whole euros
                # money in green, out red -- by sign, not by activity; opening and closing cash neutral
                bars = pg.eval_on_selector_all("#cf-bridge .cf-br-row", "e => e.map(r => [r.getAttribute('aria-label').split(': ')[0], (r.querySelector('.cf-br-bar') || {classList: [null, '']}).classList[1]])")
                bar = dict(bars)
                self.assertEqual((bar["Einnahmen"], bar["Ausgaben"], bar["Anfangsbestand"], bar["Endbestand"]), ("in", "out", "tot", "tot"))
                for (k, n, v), (_, c) in zip(rows, bars):
                    if k == "kid" and num(v):
                        self.assertEqual(c, "in" if num(v) > 0 else "out", n)
                # an open activity is a bracket in its colour over its parts (not a step of its own), marked like the table
                self.assertEqual(pg.eval_on_selector_all("#cf-bridge .cf-br-row.grp.br .cf-br-brace", "e => e.map(x => x.classList[1])"), ["op", "inv", "fin"])
                self.assertEqual(pg.eval_on_selector_all("#cf-bridge .cf-br-row.grp .cf-br-dot", "e => e.map(x => x.classList[1])"), ["op", "inv", "fin"])
                # opening rows never changes the width of the names (the bars keep their place)
                x0 = pg.evaluate("CF.br_liq.L"); pg.click("#cf-bridge .cf-br-row[data-br='op|Ausgaben']"); pg.wait_for_timeout(100)
                self.assertEqual(pg.evaluate("CF.br_liq.L"), x0); pg.click("#cf-bridge .cf-br-row[data-br='op|Ausgaben']"); pg.wait_for_timeout(100)
                self.assertFalse(pg.query_selector("#cf-bridge .cf-br-row.grp .cf-br-bar"))
                # a click closes an activity: one step instead; on its parts: their positions, which add up to them
                pg.click("#cf-bridge .cf-br-row[data-br='inv']"); pg.wait_for_timeout(150)
                self.assertTrue(pg.query_selector("#cf-bridge .cf-br-row[data-br='inv'] .cf-br-bar.out")); self.assertIsNone(pg.query_selector("#cf-bridge .cf-br-row[data-br='inv'] .cf-br-brace"))
                self.assertNotIn("Beteiligungen", [n for _, n, _ in pg.eval_on_selector_all("#cf-bridge .cf-br-row", "e => e.map(r => [0, r.getAttribute('aria-label').split(': ')[0], 0])")])
                pg.click("#cf-bridge .cf-br-row[data-br='op|Ausgaben']"); pg.wait_for_timeout(150)
                deep = pg.eval_on_selector_all("#cf-bridge .cf-br-row", "e => e.map(r => [r.getAttribute('aria-label').split(': ')[0], r.querySelector('.cf-br-v').textContent, r.classList.contains('br')])")
                i = [d[0] for d in deep].index("Ausgaben"); self.assertTrue(deep[i][2])
                parts = []
                for row in deep[i + 1:]:
                    if row[0] in ("Investitionen", "Finanzierung", "Endbestand"): break
                    parts.append(num(row[1]))
                self.assertGreater(len(parts), 1); self.assertLessEqual(abs(sum(parts) - num(deep[i][1])), len(parts))      # whole euros, rounded each
                self.assertEqual(pg.eval_on_selector("#cf-bridge .cf-br-row[data-br='op|Ausgaben'] .cf-br-brace", "e => e.classList[1]"), "deep")
                self.assertEqual(rows[-1][2], pg.eval_on_selector_all("#cf-bridge .cf-br-row.tot .cf-br-v", "e => e[1].textContent"))   # the end stays the end
                pg.click("#cf-bridge .cf-br-row[data-br='op|Ausgaben']"); pg.click("#cf-bridge .cf-br-row[data-br='inv']"); pg.mouse.move(5, 5); pg.wait_for_timeout(150)
                pg.hover("#cf-bridge .cf-br-row.grp >> nth=2"); pg.wait_for_timeout(150)                  # no tooltip covering the bridge
                self.assertTrue(pg.evaluate("document.querySelector('#cf-tip').classList.contains('hidden') || !document.querySelector('#cf-tip').textContent.trim()")); pg.mouse.move(5, 5)
                self.assertFalse(pg.query_selector("#cf-bridge [data-cftip]:not(.cf-br-c):not(.cf-br-v)"))      # the change and the amount: amount, year before, change
                self.assertEqual(pg.eval_on_selector_all("#cf-bridge .cf-br-row", "rs => rs.filter(r => r.querySelector('.cf-br-c')).every(r => r.querySelector('.cf-br-v').dataset.cftip === r.querySelector('.cf-br-c').dataset.cftip)"), True)
                pg.hover("#cf-bridge .cf-br-row.grp .cf-br-c >> nth=0"); pg.wait_for_timeout(150)
                self.assertIn("Vorjahr", pg.inner_text("#cf-tip"))
                if pg.viewport_size["width"] >= 1000:                                                     # beside the chart, right of the figures (Mac: room there)
                    self.assertTrue(pg.evaluate("document.querySelector('#cf-tip').getBoundingClientRect().left >= document.querySelector('#cf-bridge svg').getBoundingClientRect().right"))
                pg.mouse.move(5, 5)
                # a quiet amount axis; dragging across the chart zooms into that range, the button shows it whole again
                self.assertGreaterEqual(len(pg.query_selector_all("#cf-bridge .cf-br-grid")), 3)
                bb = pg.evaluate("(() => { const r = document.querySelector('#cf-bridge').getBoundingClientRect(); return [r.left + CF.br_liq.L, r.left + CF.br_liq.R, r.top + 30]; })()")
                pg.mouse.move(bb[0] + 20, bb[2]); pg.mouse.down(); pg.mouse.move(bb[0] + 60, bb[2], steps=5); pg.mouse.move(bb[0] + 120, bb[2] + 90, steps=5); pg.mouse.up(); pg.wait_for_timeout(200)
                self.assertEqual(pg.evaluate("getSelection().toString()"), "")                                # moving across the rows selects no text
                self.assertTrue(pg.evaluate("!!S.cfBrZoom")); self.assertTrue(pg.is_visible("#cf-br-reset")); self.assertTrue(pg.query_selector("#cf-bridge svg.zoomed"))
                pg.click("#cf-br-reset"); pg.wait_for_timeout(150)
                self.assertFalse(pg.evaluate("!!S.cfBrZoom")); self.assertTrue(pg.is_hidden("#cf-br-reset"))
                # the closing cash leads to the balance sheet: its month in view, the cash position's cell lights up
                pg.click("#cf-bridge .cf-br-row[data-bal^='liq|'] >> nth=-1"); pg.wait_for_selector("#main tr[data-pos='cash'] td.flash-hit", timeout=4000)
                self.assertEqual(pg.evaluate("S.tab"), "balance")
                hit = pg.evaluate("(() => { const td = document.querySelector('#main tr[data-pos=\"cash\"] td.flash-hit'), i = [...td.parentNode.children].indexOf(td); return document.querySelectorAll('#main .wrap.snap thead th')[i].dataset.key; })()")
                self.assertEqual(hit, pg.evaluate("cfMonths(B(), S.cfZeit)[0].slice(-1)[0]"))
                pg.wait_for_timeout(900)
                self.assertTrue(pg.evaluate("""(() => { const td = document.querySelector('#main tr[data-pos="cash"] td.flash-hit'), w = td.closest('.wrap'), a = w.getBoundingClientRect(), r = td.getBoundingClientRect();
                    return r.left >= a.left + w.querySelector('thead th').offsetWidth - 2 && r.right <= a.right + 2; })()"""))
                pg.click("#nav a[href='#cashflow']"); pg.wait_for_selector("#cf-bridge .cf-br-row")
                # an earlier year: its opening cash is before the balance sheet's first year -- it shows from that year on, the cell lights up
                # (the balance sheet set to start with the current year: the opening month of the 12 months lies before it)
                pg.evaluate("S.vonJahr = +String(B().actual_until).slice(0, 4)")
                r = pg.query_selector("#cf-bridge .cf-br-row[data-bal^='liq|']"); start = r and r.get_attribute("data-bal").split("|")[1]
                self.assertTrue(start and pg.evaluate("m => B().months.includes(m) && +m.slice(0, 4) < firstYear(B())", start), start)
                if start:
                    pg.evaluate("window._lcSave = Object.fromEntries(Object.entries(LC).filter(([id, st]) => st && st.d).map(([id, st]) => [id, [st.i0, st.i1, st.btn]]))")
                    pg.click("#cf-bridge .cf-br-row[data-bal^='liq|'] >> nth=0"); pg.wait_for_selector("#main tr[data-pos='cash'] td.flash-hit", timeout=6000)
                    hit = pg.evaluate("(() => { const td = document.querySelector('#main tr[data-pos=\"cash\"] td.flash-hit'), i = [...td.parentNode.children].indexOf(td); return document.querySelectorAll('#main .wrap.snap thead th')[i].dataset.key; })()")
                    self.assertEqual(hit, start); pg.wait_for_timeout(900)
                    self.assertTrue(pg.evaluate("""(() => { const td = document.querySelector('#main tr[data-pos="cash"] td.flash-hit'), w = td.closest('.wrap'), a = w.getBoundingClientRect(), r = td.getBoundingClientRect();
                        return r.left >= a.left + w.querySelector('thead th').offsetWidth - 2 && r.right <= a.right + 2 && r.top >= 0 && r.bottom <= innerHeight; })()"""))      # the table moved there: the cell in view
                    # ... and as after a click on that cell, the charts line up with the month: the large one shows it, the small ones end with it
                    self.assertEqual(pg.evaluate("""m => { const i = bchIndex(m), small = Object.entries(LC).filter(([id, st]) => st && st.d && document.querySelector('#lc-' + id + '-svg'));
                        return [!!BCH.d && i >= BCH.i0 && i <= BCH.i1, small.length > 0 && small.every(([id, st]) => st.d.months[st.i1] === m)]; }""", start), [True, True])
                    pg.evaluate("Object.entries(window._lcSave).forEach(([id, v]) => lcSet(id, ...v))")      # the small charts back as before, for what follows
                    pg.evaluate("S.vonJahr = null")
                    pg.click("#nav a[href='#cashflow']"); pg.wait_for_selector("#cf-bridge .cf-br-row")
                pg.click("#cf-zeit button[data-z='12m']"); pg.wait_for_timeout(300)
                # 6. the net worth bridge: from the net worth at the start to that at the end, only what changes it (no investing, no repaying)
                wbr = lambda: pg.eval_on_selector_all("#cf-wbridge .cf-br-row", "e => e.map(r => [r.getAttribute('aria-label').split(': ')[0], r.querySelector('.cf-br-v').textContent, [...r.classList]])")
                wb = wbr(); self.assertNotIn("Einnahmen", [w[0] for w in wb])                                # closed at first
                pg.click("#cf-wbridge .cf-br-row[data-br='op']"); pg.wait_for_timeout(150); wb = wbr()
                self.assertEqual((wb[0][0], wb[-1][0]), ("Anfangsvermögen", "Endvermögen"))
                names = [w[0] for w in wb]
                for n in ("Überschuss", "Zinsen", "Wertänderungen", "Einnahmen", "Ausgaben"): self.assertIn(n, names)
                self.assertNotIn("Gespart", names)
                for n in ("Tilgung", "Wertpapiere & Geldanlagen", "Investitionen", "Finanzierung"): self.assertNotIn(n, names)
                exp = pg.evaluate("""(() => { const D = B(), [cur] = cfMonths(D, S.cfZeit), nw = D.balance.net_worth, b = D.months[D.months.indexOf(cur[0]) - 1];
                  return [nw[b], nw[cur[cur.length - 1]], cfSum(D, 'net_worth_delta', cur)]; })()""")
                self.assertAlmostEqual(num(wb[0][1]), exp[0], delta=1); self.assertAlmostEqual(num(wb[-1][1]), exp[1], delta=1)
                tops = [num(w[1]) for w in wb[1:-1] if "grp" in w[2] or "one" in w[2]]
                self.assertLessEqual(abs(num(wb[0][1]) + sum(tops) - num(wb[-1][1])), len(tops) + 1)          # the steps add up, whole euros
                if abs(exp[1] - exp[0] - exp[2]) < 0.5: self.assertNotIn("Abgleich Bilanz", names)             # reconciled: no extra step
                # the same with made-up rows: parts under 50 cents count (no false balance step), the year before from all rows,
                # saving "→ extern" between you and others, value rows by their translated group
                wt = pg.evaluate("""(() => { const M = ['2024-01', '2024-02', '2025-01', '2025-02'], w = o => Object.fromEntries(M.map(m => [m, o[m] || 0]));
                  const z = (row, kind, nw, amounts, x = {}) => ({row, group: row, kind, nw, amounts: w(amounts), details: [], ...x});
                  const D = {months: ['2023-12', ...M], balance: {net_worth: {'2024-12': 1000, '2025-02': 1000 + 1000 + 1.6 - 200 + 300 - 0.4 + 0.4}},
                    cashflow: {sections: [
                      {name: 'income', rows: [z('Gehalt', 'category', true, {'2025-01': 300, '2024-01': 1000})]},
                      {name: 'expenses', rows: []},
                      {name: 'investing', rows: [z('Sparplan → extern', 'category', true, {'2025-02': -200}), z('Depot A', 'account', false, {'2025-01': -500})]},
                      {name: 'financing', rows: [z('K / Zinsen', 'interest', true, {'2025-01': -0.4, '2024-02': -500}), z('L / Zinsen', 'interest', true, {'2025-02': 0.4})]},
                      {name: 'valuation', rows: [z('Depot A', 'depot', true, {'2025-01': 1000}), ...['B', 'C', 'D'].map(n => z('Depot ' + n, 'depot', true, {'2025-02': 0.4})),
                        z('Anlage ohne Zielkonto', 'no_target', true, {'2025-02': 0.4}, {glbl: ['cf_anlage_ohne_ziel']})]},
                      {name: 'unclear', rows: []}]}};
                  D.months = ['2023-12', '2024-01', '2024-02', '2024-12', '2025-01', '2025-02'];
                  return cfWealthTree(D, ['2025-01', '2025-02'], ['2024-01', '2024-02']).map(r => [r.id, Math.round(r.v * 100) / 100, r.p == null ? null : Math.round(r.p * 100) / 100]); })()""")
                ids = {r[0]: r for r in wt}
                self.assertNotIn("off", ids); self.assertNotIn("unk", ids)
                self.assertEqual(ids["value"][1], 1001.6); self.assertEqual(ids["ext"][1], -200); self.assertEqual(ids["op"][1:], [300, 1000]); self.assertNotIn("interest", ids)   # interest: 0 in the period
                self.assertEqual(round(ids["nw0"][1] + ids["op"][1] + ids["ext"][1] + ids["value"][1], 2), ids["nw1"][1])
                # interest and dividends received (investing, DRS 21): a step of their own in the net worth bridge -- not "between you
                # and others" --, their categories open in both bridges and in the money flow; planned with income's increase
                ci = pg.evaluate("""(() => { const M = ['2025-01', '2025-02'], w = o => Object.fromEntries(M.map(m => [m, o[m] || 0]));
                  const det = (category, amounts) => ({category, amounts: w(amounts)});
                  const z = {row: 'Kapitalerträge', group: 'Kapitalerträge', glbl: ['pos_capital_income'], lbl: ['pos_capital_income'], kind: 'capital_income', nw: true,
                    amounts: w({'2025-01': 12.34, '2025-02': 250.01}), details: [det('Kapitalerträge / Zinsen', {'2025-01': 12.34}), det('Kapitalerträge / Dividenden', {'2025-02': 250.01})]};
                  const D = {months: ['2024-12', ...M], plan_months: [], balance: {net_worth: {}}, cashflow: {sums: {}, sections: ['income', 'expenses', 'investing', 'financing', 'valuation', 'unclear'].map(name => ({name, rows: name === 'investing' ? [z] : []}))}};
                  const wt = cfWealthTree(D, M, []), y = wt.find(r => r.id === 'yield'), L = t('pos_capital_income');
                  const inv = cfBridgeTree(D, M, []).find(r => r.act === 'inv'), k = inv.kids.find(x => x.label === L), fl = cfFlowItems(D, M).src.find(x => x.label === L);
                  const r = {method: 'rolling12', from: 'area', increase: 3, inc_from: 'standard'};
                  return {ids: wt.map(x => x.id), y: [Math.round(y.v * 100) / 100, y.label, (y.kids || []).map(x => x.label).sort()], bridge: (k.kids || []).map(x => x.label).sort(),
                    flow: (fl.kids || []).map(x => x.label).sort(), inc: planRuleLines(r, false, planSec('investing', z), {}).join('|'), std: t('pw_std_einnahmen'),
                    other: planRuleLines(r, false, planSec('investing', {kind: 'category'}), {}).join('|')}; })()""")
                both = ["Kapitalerträge › Dividenden", "Kapitalerträge › Zinsen"]
                self.assertIn("yield", ci["ids"]); self.assertNotIn("ext", ci["ids"])
                self.assertEqual(ci["y"], [262.35, "Kapitalerträge", both])
                self.assertEqual((ci["bridge"], ci["flow"]), (both, both))
                self.assertIn(ci["std"], ci["inc"]); self.assertNotIn(ci["std"], ci["other"])
                flh = lambda: pg.evaluate("document.querySelector('#cf-flow svg').getBoundingClientRect().height")
                h0 = flh()
                pg.click("#cf-wbridge .cf-br-row[data-br='op|aus']"); pg.wait_for_timeout(150)
                self.assertTrue(pg.query_selector("#cf-wbridge .cf-br-row[data-br='op|aus'] .cf-br-brace"))
                self.assertIsNone(pg.query_selector("#cf-bridge .cf-br-row[data-br='op|aus']"))              # the cash bridge is left alone
                bot = lambda sel: pg.evaluate("s => document.querySelector(s).getBoundingClientRect().bottom", sel)
                opened = []
                for _ in range(8):                                                                         # open parts until the bridge is taller than the total beside it
                    if bot("#cf-wbridge") > bot("#cf-flow svg") + 30: break
                    k = pg.evaluate("(() => { const r = [...document.querySelectorAll('#cf-wbridge .cf-br-row[data-br]')].find(r => r.textContent.includes('▸')); return r ? r.dataset.br : null; })()")
                    if not k: break
                    pg.dispatch_event("#cf-wbridge .cf-br-row[data-br='%s']" % k, "click"); pg.wait_for_timeout(150); opened.append(k)
                if bot("#cf-wbridge") > h0 + 30 + pg.evaluate("document.querySelector('#cf-flow svg').getBoundingClientRect().top"):
                    self.assertLess(abs(bot("#cf-flow svg") - bot("#cf-wbridge")), 3); self.assertGreater(flh(), h0 + 20)      # beside it the total grows with it ...
                for k in reversed(opened): pg.dispatch_event("#cf-wbridge .cf-br-row[data-br='%s']" % k, "click"); pg.wait_for_timeout(120)
                pg.click("#cf-wbridge .cf-br-row[data-br='op|aus']"); pg.wait_for_timeout(100)
                self.assertLess(abs(flh() - h0), 2)                                                       # ... and shrinks back
                # 2. per month: income, expenses, investing, financing stacked; the change in cash on its own scale below
                tips = pg.evaluate("[...document.querySelectorAll('#cf-bridge [data-bal], #cf-wbridge [data-bal]')].map(e => (e.querySelector('title') || {}).textContent || e.getAttribute('title') || e.getAttribute('aria-label') || '')")
                self.assertTrue(tips); self.assertFalse([x for x in tips if "undefined" in x or "NaN" in x], tips)      # start and end: the month written out
                self.assertEqual(len(pg.query_selector_all("#cf-months .cf-hit")), 12)
                ends = pg.evaluate("(() => { const D = B(), [ms] = cfMonths(D, S.cfZeit); return [ML(ms[0]), ML(ms[ms.length - 1])]; })()")
                ticks = pg.eval_on_selector_all("#cf-months text.cf-tick", "e => e.map(x => x.textContent)")
                for w in ends: self.assertIn(w, ticks)                                                     # the first and the last month always labelled
                for c in ("ein", "aus", "inv", "fin", "bank", "umsch", "value"):          # below: as the table -- change in cash, moves between accounts, change in value
                    self.assertTrue(pg.query_selector("#cf-months .cf-col." + c), c)
                nets = pg.evaluate("[...document.querySelectorAll('#cf-months line.cf-net')].length"); self.assertGreater(nets, 0); self.assertLessEqual(nets, 24)      # the result of each month as a short line (both panels)
                self.assertFalse(pg.evaluate("[...document.querySelectorAll('#main svg *')].some(e => [...e.attributes].some(a => a.value.includes('NaN')))"))      # every part drawn (no unknown value)
                self.assertTrue(pg.query_selector("#cf-months rect.cf-col.umsch, #cf-months rect.cf-col.value"))      # reallocation and changes in value below
                nwk = pg.evaluate("""(() => { const D = B(), m = D.months.filter(m => m < D.actual_until).slice(-1)[0], s = D.cashflow.sums[m];
                    const u = -D.cashflow.sections.reduce((a, sk) => sk.name === 'valuation' ? a : a + sk.rows.reduce((c, z) => z.nw ? c : c + ((z.amounts || {})[m] || 0), 0), 0);
                    return [s.net_worth_delta, s.valuation, u]; })()""")
                pg.hover("#cf-months .cf-hit >> nth=11"); pg.wait_for_timeout(150)
                tip = pg.inner_text("#cf-tip")
                self.assertIn("=\nVeränderung Bankguthaben", tip)                                     # the results: "=" instead of a colour
                k11 = pg.get_attribute("#cf-months .cf-hit >> nth=11", "data-k")                          # its month heading in the table, softly
                self.assertEqual(pg.eval_on_selector_all(".cf-tbl:not(.cf-names) thead th.cf-hov", "e => e.map(x => x.dataset.key)"), [k11])
                for w in ("Einnahmen", "Ausgaben", "Investitionen", "Finanzierung", "Veränderung Bankguthaben", "Umschichtungen", "Wertänderungen", "Veränderung Nettovermögen"):
                    self.assertIn(w, tip)
                f0 = lambda v: pg.evaluate("v => F0(v)", v)
                self.assertIn(f0(nwk[2]), tip.split("Umschichtungen")[1][:24]); self.assertIn(f0(nwk[0] - nwk[1] - nwk[2]), tip.split("Bankguthaben")[-1][:24])          # below: the short word, as in the legend
                self.assertIn(f0(nwk[0]), tip.split("Veränderung Nettovermögen")[1][:24]); self.assertIn("+", tip)              # movements with a sign
                pg.mouse.move(5, 5)
                self.assertGreaterEqual(len(pg.query_selector_all("#cf-tip i.sw")), 5)
                # a few months far larger than the rest: the scale follows the rest, those bars are cut, marked and labelled
                cut = pg.evaluate("""(() => { const D = JSON.parse(JSON.stringify(B())), ms = D.months.filter(m => m < D.actual_until).slice(-12), id = S.area, keep = S.DATA.areas[id];
                    D.cashflow.sums[ms[3]].investing = -400000; D.cashflow.sums[ms[3]].financing = 400000; S.DATA.areas[id] = D;
                    try { cfDrawMonths(); return [document.querySelectorAll('#cf-months .cf-break:not(.nw)').length, document.querySelector('#cf-months .cf-val-l:not(.nw)').textContent]; } finally { S.DATA.areas[id] = keep; cfDrawMonths(); } })()""")
                self.assertEqual(cut[0], 2); self.assertTrue(cut[1].startswith("+40"), cut[1])                  # 406.500: income and the loan
                # the charts end at the last closed month: the running month is half booked (the table shows it hatched)
                done, running = pg.evaluate("(() => { const D = B(); return [MLL(D.months.filter(m => m < D.actual_until).slice(-1)[0]), ML(D.actual_until)]; })()")
                self.assertTrue(tip.startswith(done), tip); self.assertNotIn(running, pg.inner_text(".cf-period"))
                # 3. money flow: sources on the left, uses on the right, through one column; both sides the same sum, each band its amount
                fl = pg.evaluate("(() => { const F = CF.flow; return [F.src.reduce((a, e) => a + e.v, 0), F.use.reduce((a, e) => a + e.v, 0), F.src.map(e => e.label), F.use.map(e => e.label)]; })()")
                self.assertLess(abs(fl[0] - fl[1]), 1); self.assertIn("Arbeitseinkommen", fl[2]); self.assertIn("Mehr Bankguthaben", fl[3])
                self.assertEqual(len(pg.query_selector_all("#cf-flow .cf-fl-g")), len(fl[2]) + len(fl[3]))
                self.assertIsNone(pg.query_selector("#cf-flow .cf-fl-m")); self.assertTrue(pg.query_selector("#cf-flow linearGradient"))      # no grey bar: the colours run into one another
                self.assertIn("Arbeitseinkommen", pg.text_content("#cf-flow")); self.assertIsNone(pg.query_selector(".cf-su-col"))
                self.assertIn("%", pg.text_content("#cf-flow .cf-fl-p")); self.assertTrue(pg.query_selector("#cf-flow .cf-fl-g[data-cftip]"))       # shares inside, the rest on hover
                # a click opens a position into its categories (heights within it), the name above closes it again
                # (the made-up data has no position with several categories in the period: the largest use gets two invented parts)
                pg.evaluate("(() => { if (document.querySelector('#cf-flow .cf-fl-g[data-fl]')) return; const e = CF.flow.use[0]; e.kids = [{label: 'Teil A', v: e.v * 0.6}, {label: 'Teil B', v: e.v * 0.4}]; cfDrawFlow(); })()")
                key = pg.evaluate("(() => { const g = document.querySelector('#cf-flow .cf-fl-g[data-fl]'); return g ? g.dataset.fl : null; })()")
                self.assertTrue(key)
                # fading: only with a band under the pointer (not anywhere in the card), that band above a veil; away again: as before
                order = lambda: pg.eval_on_selector_all("#cf-flow .cf-fl-g", "e => e.map(g => g.getAttribute('aria-label'))")
                o0 = order(); bb = pg.query_selector("#cf-flow svg").bounding_box()
                pg.mouse.move(bb["x"] + 3, bb["y"] + 3); pg.wait_for_timeout(100); self.assertIsNone(pg.query_selector("#cf-flow .cf-fl-veil"))
                pg.hover("#cf-flow .cf-fl-g >> nth=1"); pg.wait_for_timeout(100)
                self.assertTrue(pg.evaluate("(() => { const v = document.querySelector('#cf-flow .cf-fl-veil'); return !!v && v.nextElementSibling.classList.contains('cf-fl-g'); })()"))
                pg.mouse.move(5, 5); pg.wait_for_timeout(100)
                self.assertIsNone(pg.query_selector("#cf-flow .cf-fl-veil")); self.assertEqual(order(), o0)
                if key:
                    n0 = len(pg.query_selector_all("#cf-flow .cf-fl-g"))
                    pg.dispatch_event("#cf-flow .cf-fl-g[data-fl='%s']" % key, "click"); pg.wait_for_timeout(150)
                    self.assertGreater(len(pg.query_selector_all("#cf-flow .cf-fl-g")), n0); self.assertTrue(pg.query_selector("#cf-flow .cf-fl-up"))
                    pg.dispatch_event("#cf-flow .cf-fl-up", "click"); pg.wait_for_timeout(150)
                    self.assertEqual(len(pg.query_selector_all("#cf-flow .cf-fl-g")), n0)
                    # a click beside the bands opens everything (every level), a second one closes it all again; the total is no button
                    self.assertIsNone(pg.query_selector("#cf-flow [data-flall], #cf-flow .cf-fl-mid[role]"))
                    pg.dispatch_event("#cf-flow .cf-fl-mid:not(.cf-fl-span)", "click"); pg.wait_for_timeout(150)
                    self.assertIsNone(pg.query_selector("#cf-flow .cf-fl-g[aria-expanded='false']")); self.assertGreater(len(pg.query_selector_all("#cf-flow .cf-fl-g")), n0)
                    pg.dispatch_event("#cf-flow .cf-fl-mid:not(.cf-fl-span)", "click"); pg.wait_for_timeout(150)
                    self.assertEqual(len(pg.query_selector_all("#cf-flow .cf-fl-g")), n0)
                    self.assertTrue(pg.evaluate("/Jahr|Monat/.test(document.querySelector('#cf-flow .cf-fl-span').textContent)"))      # the period and its length small above the total
                    # the same with a click beside the chart (the period, the empty card); one item open: the click closes all first
                    pg.dispatch_event("#cf-flow .cf-fl-span", "click"); pg.wait_for_timeout(150); self.assertGreater(len(pg.query_selector_all("#cf-flow .cf-fl-g")), n0)
                    pg.dispatch_event(".cf-card[data-cfid='flow']", "click"); pg.wait_for_timeout(150); self.assertEqual(len(pg.query_selector_all("#cf-flow .cf-fl-g")), n0)
                    pg.dispatch_event("#cf-flow .cf-fl-g[data-fl='%s']" % key, "click"); pg.wait_for_timeout(150)
                    pg.dispatch_event("#cf-flow svg", "click"); pg.wait_for_timeout(150); self.assertEqual(len(pg.query_selector_all("#cf-flow .cf-fl-g")), n0)
                    # hover on a name or band: exact amount, share and the period before -- beside the chart, always in view
                    pg.dispatch_event("#cf-flow .cf-fl-l >> nth=0", "pointerover"); pg.wait_for_timeout(100)
                    tip = pg.inner_text("#cf-tip"); self.assertIn("Betrag", tip); self.assertIn("Anteil", tip); self.assertIn("€", tip)
                    self.assertTrue(pg.evaluate("""(() => { const a = document.querySelector('#cf-tip').getBoundingClientRect(), b = document.querySelector('#cf-flow svg').getBoundingClientRect();
                        return a.top >= 0 && a.bottom <= innerHeight && (innerWidth < 700 || a.right <= b.left + b.width / 2 + 1 || a.left >= b.left + b.width / 2 - 1); })()"""))      # in view, at most over the other half
                    pg.dispatch_event("#cf-flow .cf-fl-l >> nth=0", "pointerout"); pg.wait_for_timeout(50)
                    # opening an item never narrows the bands: the names keep their share of the width
                    pg.dispatch_event("#cf-flow .cf-fl-g[data-fl='%s']" % key, "click"); pg.wait_for_timeout(150)
                    xs = pg.evaluate("[...document.querySelectorAll('#cf-flow .cf-fl-n')].map(r => +r.getAttribute('x'))")
                    pg.dispatch_event("#cf-flow .cf-fl-up", "click"); pg.wait_for_timeout(150)
                    self.assertEqual(sorted(set(xs)), sorted(set(pg.evaluate("[...document.querySelectorAll('#cf-flow .cf-fl-n')].map(r => +r.getAttribute('x'))"))))
                    # a part that opens no further closes its group again: on its band or its name
                    pg.dispatch_event("#cf-flow .cf-fl-g[data-fl='%s']" % key, "click"); pg.wait_for_timeout(150)
                    pg.dispatch_event("#cf-flow .cf-fl-g.back >> nth=0", "click"); pg.wait_for_timeout(150)
                    self.assertEqual(len(pg.query_selector_all("#cf-flow .cf-fl-g")), n0)
                    pg.dispatch_event("#cf-flow .cf-fl-g[data-fl='%s']" % key, "click"); pg.wait_for_timeout(150)
                    pg.dispatch_event("#cf-flow .cf-fl-l.back >> nth=0", "click"); pg.wait_for_timeout(150)
                    self.assertEqual(len(pg.query_selector_all("#cf-flow .cf-fl-g")), n0)
                # small flows (under 3 %) together as "the others", every amount kept
                grp = pg.evaluate("""(() => { const D = JSON.parse(JSON.stringify(B())), ms = cfDone(D).slice(-12), sek = D.cashflow.sections.find(s => s.name === 'expenses');
                    sek.rows.push({...sek.rows[0], row: 'Klein A', lbl: null, amounts: {[ms[0]]: -10}, details: []}, {...sek.rows[0], row: 'Klein B', lbl: null, amounts: {[ms[1]]: -20}, details: []});
                    const keep = CF.flow; cfSourcesUses(D, ms); const F = CF.flow; CF.flow = keep;
                    const o = F.use.find(e => e.kids && e.kids.some(k => k.label === 'Klein A')); return [!!o, o ? o.kids.map(k => k.label) : [], o ? Math.round(o.v - o.kids.reduce((a, k) => a + k.v, 0)) : null]; })()""")
                self.assertTrue(grp[0]); self.assertIn("Klein B", grp[1]); self.assertEqual(grp[2], 0)          # the others add up
                # 4. expenses by position as a ring: their sum in the middle
                self.assertEqual(num(pg.text_content("#cf-pie .cf-pie-v")), -want["aus"])
                # further charts to choose from: rolling twelve months, savings rate, expenses by month, cash runway, the year so far
                self.assertTrue(pg.query_selector("#cf-heat .cf-heat-c"))
                for gone in ("#cf-rate", "#cf-reach", "#cf-roll", "#cf-yoy"):                   # removed as not useful (rolling: in the months chart)
                    self.assertIsNone(pg.query_selector(gone), gone)
                # the heatmap beside the ring, one scale for all: the largest position darker than a smaller one
                # ... in one card with the ring (one switch for both, in the ring's head); the two bridges side by side, then the two flows
                self.assertTrue(pg.query_selector(".cf-duo #cf-pie-card #cf-pie-art")); self.assertTrue(pg.query_selector(".cf-duo #cf-pie-card + #cf-heat-card"))
                # the line between ring and heat map exactly in the middle of the card (where the gap between two half cards is)
                mid = pg.evaluate("(() => { const c = document.querySelector('.cf-duo').getBoundingClientRect(), h = document.querySelector('#cf-heat-card').getBoundingClientRect(); return [h.left - c.left, c.width / 2]; })()")
                self.assertLess(abs(mid[0] - mid[1]), 1.5)
                # the order: ↑ ↓ at each chart (shown on hover), kept in the browser; a half chart without a half neighbour takes the whole width
                self.assertEqual(pg.eval_on_selector_all(".cf-grid > .cf-card", "e => e.map(c => c.dataset.cfid)"), ["bridge", "months", "wealth", "flow", "duo"])
                self.assertIsNone(pg.query_selector("#cf-order-reset"))                                  # the default: nothing to reset
                pg.click(".cf-card[data-cfid='months'] .th-mv[data-d='1']", force=True); pg.wait_for_timeout(400)
                self.assertEqual(pg.eval_on_selector_all(".cf-grid > .cf-card", "e => e.map(c => c.dataset.cfid)"), ["bridge", "wealth", "months", "flow", "duo"])
                pg.click(".cf-card[data-cfid='duo'] .th-mv[data-d='-1']", force=True); pg.wait_for_timeout(400)
                pg.click(".cf-card[data-cfid='duo'] .th-mv[data-d='-1']", force=True); pg.wait_for_timeout(400)
                self.assertEqual(pg.eval_on_selector_all(".cf-grid > .cf-card", "e => e.map(c => [c.dataset.cfid, c.classList.contains('cf-full')])"),
                                 [["bridge", False], ["wealth", False], ["duo", True], ["months", False], ["flow", False]])
                self.assertTrue(pg.query_selector(".view-btns #cf-order-reset"))                          # styled as on the balance sheet
                pg.click("#cf-order-reset"); pg.wait_for_timeout(400)                                     # "Ansicht zurücksetzen": the default again
                self.assertEqual(pg.eval_on_selector_all(".cf-grid > .cf-card", "e => e.map(c => c.dataset.cfid)"), ["bridge", "months", "wealth", "flow", "duo"])
                self.assertIsNone(pg.query_selector("#cf-order-reset"))
                self.assertEqual(pg.evaluate("[getComputedStyle(document.querySelector('.cf-duo')).gridColumnEnd, getComputedStyle(document.querySelector('#cf-flow').closest('.cf-card')).gridColumnStart, getComputedStyle(document.querySelector('#cf-wbridge').closest('.cf-card')).gridColumnStart]"), ["-1", "span 3", "span 3"])
                ks = pg.evaluate("[...document.querySelectorAll('#cf-heat .cf-heat-c:not(.none)')].map(c => parseInt(c.style.getPropertyValue('--k')))")
                self.assertGreater(max(ks), min(ks) + 20)
                # the expenses as a ring: positions in shades of red, the total in the middle, each with amount and change beside it
                self.assertGreaterEqual(len(pg.query_selector_all(".cf-pie-sl")), 2); self.assertIn("€", pg.text_content("#cf-pie .cf-pie-v"))
                self.assertEqual(len(pg.query_selector_all(".cf-pie-lab")), len(pg.query_selector_all(".cf-pie-sl")))       # each named beside its slice
                self.assertIsNone(pg.query_selector(".cf-pie-prev")); self.assertTrue(pg.inner_text("#cf-pie-card .lc-title").startswith("Vorjahresvergleich der Ausgaben"))
                pg.hover("#cf-pie .cf-pie-c"); pg.wait_for_timeout(150)                 # the middle names both periods
                self.assertEqual(pg.inner_text("#cf-tip").count("–"), 2); pg.mouse.move(5, 5)
                # a click keeps a slice open: its categories named around it, the position in the middle; a click there goes back
                first = pg.evaluate("CF.pie.items[0].label")
                self.assertTrue(pg.evaluate("(() => { const g = document.querySelector('#cf-pie .cf-pie-lab'), r = g.getBoundingClientRect(); return g.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); })()"))   # also between its two lines
                pg.click("#cf-pie .cf-pie-lab[data-pie='0']"); pg.wait_for_selector("#cf-pie .cf-pie-sl.on")             # its name, like the slice
                self.assertEqual(pg.text_content("#cf-pie .cf-pie-cn"), first); self.assertTrue(pg.query_selector("#cf-pie .cf-pie-sl.off"))
                self.assertIn("›", pg.text_content("#cf-pie .cf-pie-lab"))                   # a category, not a position
                pg.click("#cf-pie .cf-pie-c"); pg.wait_for_timeout(150)
                self.assertIsNone(pg.query_selector("#cf-pie .cf-pie-sl.on"))
                pg.dispatch_event("#cf-pie .cf-pie-sl >> nth=1", "click"); pg.wait_for_selector("#cf-pie .cf-pie-sl.on")
                pg.keyboard.press("Escape"); pg.wait_for_timeout(150)
                self.assertIsNone(pg.query_selector("#cf-pie .cf-pie-sl.on")); self.assertEqual(len(pg.query_selector_all(".cf-pie-lab")), len(pg.query_selector_all(".cf-pie-sl")))
                # "Übrige" compare only where each of them had a period before; ±0 % only for the same amount
                self.assertEqual(pg.evaluate("[cfRestP([{p: 10}, {p: null}], true), cfRestP([{p: 10}, {p: 5}], true), cfRestP([{p: 10}], false)]"), [None, 15, None])
                self.assertEqual(pg.evaluate("[cfChange(1000, 1000, false).txt, cfChange(1002, 1000, false).txt, cfChange(1000000.6, 1000000, false).txt, cfChange(100050, 100000, false).txt, cfChange(10532, 100, false).txt, cfChange(1334, 100, false).txt]"),
                                 ["±0 %", "+0,2 %", "+<0,01 %", "+0,05 %", "+10T %", "+1,2T %"])                                  # never rounded up
                self.assertEqual(pg.evaluate("[cfChgShort(cfChange(1334, 100, false)), cfChgShort(cfChange(350, 100, true)), cfChgShort(cfChange(-2500, 100, true)), cfChgShort(cfChange(100, 100, true))]"),
                                 ["+1T%", "+250%", "−3T%", "±0%"])                                                               # the bridges' narrow column: from 1000 % only thousands, the sign of percent always
                # signed amounts (the bridges): a change of size (expenses up: worse), across zero of the amount; colour only where asked
                self.assertEqual(pg.evaluate("[cfChangeAmt(-1200, -1000, true), cfChangeAmt(900, 1000, true), cfChangeAmt(300, -500, true), cfChangeAmt(-1200, -1000, false)].map(c => [c.txt, c.cls])"),
                                 [["+20 %", "neg"], ["−10 %", "neg"], ["+160 %", "pos"], ["+20 %", ""]])
                self.assertEqual(pg.evaluate("[pctCell(45.4), pctCell(250), pctCell(1499), pctCell(12000), pctCell(-100), pctCell(0)]"), ["+45%", "+250%", "+1,5T%", "+12T%", "−100%", "±0%"])
                pg.hover("#cf-heat .cf-heat-c >> nth=0"); pg.wait_for_timeout(150); self.assertIn("€", pg.inner_text("#cf-tip")); self.assertNotIn("Ø", pg.inner_text("#cf-tip")); pg.mouse.move(5, 5)
                self.assertEqual(len(pg.query_selector_all("#cf-heat .cf-heat-v")), len(pg.query_selector_all("#cf-heat .cf-heat-n")))     # the average per row
                # all positions together: a row of its own below a line, on its own scale
                self.assertTrue(pg.query_selector("#cf-heat .cf-heat-sep + .cf-heat-n.tot")); self.assertEqual(pg.inner_text("#cf-heat .cf-heat-n.tot"), "Ausgaben gesamt")
                for sel, pre in (("#cf-heat .cf-heat-n.tot", "Ausgaben gesamt · "), ("#cf-heat .cf-heat-n.tot ~ .cf-heat-c[data-hr] >> nth=-1", "Ausgaben gesamt · "), ("#cf-heat .cf-heat-n.open >> nth=0", "")):
                    pg.click(sel); pg.wait_for_selector("#drawer.open #cftx-page"); self.assertTrue(pg.inner_text("#drawer h2").startswith(pre))
                    self.assertTrue(pg.query_selector_all("#drawer tbody tr"))
                    self.assertLessEqual(*pg.evaluate("(() => { const w = document.querySelector('#drawer .dr-wrap'); return [w.scrollWidth, w.clientWidth]; })()"))   # no sideways scrolling
                    pg.wait_for_timeout(450)                                                     # a wide window: the panel always beside the page
                    self.assertTrue(pg.evaluate("document.body.classList.contains('dock') && getComputedStyle(document.querySelector('main')).marginRight === '400px'"))
                    self.assertTrue(pg.evaluate("(() => { const s = document.querySelector('.dr-src'); if (!s) return true; return s.getBoundingClientRect().right <= innerWidth - 400 + 2; })()"))   # what you clicked: in view
                    pg.keyboard.press("Escape"); pg.wait_for_timeout(100)
                until(pg, "!document.body.classList.contains('dock')"); pg.wait_for_timeout(600)      # the page takes its width back (charts drawn anew)
                # a window too narrow for both: the panel lies over the page
                pg.set_viewport_size({"width": 1200, "height": 900}); pg.wait_for_timeout(300)
                pg.click("#cf-heat .cf-heat-n.tot"); pg.wait_for_selector("#drawer.open #cftx-page"); pg.wait_for_timeout(300)
                self.assertEqual(pg.evaluate("getComputedStyle(document.querySelector('main')).marginRight"), "0px")
                pg.keyboard.press("Escape"); pg.set_viewport_size({"width": 1440, "height": 900}); pg.wait_for_timeout(600)
                # a few huge cells (20.000 and 100.000 among values up to 2.000): they get the darkest tones and a mark, the others keep their range
                hk = pg.evaluate("""(() => { const D = JSON.parse(JSON.stringify(B())), id = S.area, keep = S.DATA.areas[id], ms = D.months.filter(m => m < D.actual_until).slice(-12);
                    const sek = D.cashflow.sections.find(s => s.name === 'expenses');
                    sek.rows.forEach((z, i) => ms.forEach((m, j) => { z.amounts[m] = -((i * 397 + j * 131) % 2000 + 1); }));
                    sek.rows[0].amounts[ms[3]] = -20000; sek.rows[1 % sek.rows.length].amounts[ms[7]] = -100000; S.DATA.areas[id] = D;
                    try { cfDrawHeat(); const ks = [...document.querySelectorAll('#cf-heat .cf-heat-n:not(.tot) ~ .cf-heat-c')].slice(0, 12 * (sek.rows.length)).map(c => [parseInt(c.style.getPropertyValue('--k')) || 0, c.classList.contains('big')]);
                      return ks; } finally { S.DATA.areas[id] = keep; cfDrawHeat(); } })()""")
                normal = [k for k, big in hk if not big]; bigs = [k for k, big in hk if big]
                self.assertEqual(len(bigs), 2); self.assertEqual(min(bigs), 100)
                self.assertLess(min(normal), 20); self.assertEqual(max(normal), 100)                # the highest regular value: the strongest colour too
                # the change against a year before: the regular scale ends at 100 % at the latest; beyond it the strongest colour,
                # a frame and one to three marks by how far; new (nothing a year before): the strongest colour and ✦, no frame
                hc = pg.evaluate("""(() => { const D = JSON.parse(JSON.stringify(B())), id = S.area, keep = S.DATA.areas[id], mode = S.cfHeatMode, ms = D.months.filter(m => m < D.actual_until);
                    const sek = D.cashflow.sections.find(s => s.name === 'expenses'), l12 = ms.slice(-12);
                    sek.rows.forEach((z, i) => ms.forEach((m, j) => { z.amounts[m] = -Math.round(1000 * (1 + ((i * 37 + j * 53) % 41 - 20) / 100)); }));
                    sek.rows[0].amounts[l12[4]] = -30000; sek.rows[1 % sek.rows.length].amounts[mShift(l12[6], -12)] = 0; S.DATA.areas[id] = D; S.cfHeatMode = 'chg';
                    try { cfDrawHeat(); return [...document.querySelectorAll('#cf-heat .cf-heat-n:not(.tot) ~ .cf-heat-c')].slice(0, 12 * sek.rows.length)
                      .map(c => [parseInt(c.style.getPropertyValue('--k')) || 0, c.classList.contains('big'), c.classList.contains('neu'), c.textContent]); }
                    finally { S.DATA.areas[id] = keep; S.cfHeatMode = mode; cfDrawHeat(); } })()""")
                big = [x for x in hc if x[1]]; neu = [x for x in hc if x[2]]
                self.assertEqual(len(big), 1); self.assertEqual(big[0][0], 100); self.assertTrue(big[0][3] in ("▲▲▲", "+2.900%", "+2,9T%") or big[0][3].startswith("+"), big)
                self.assertEqual(len(neu), 1); self.assertEqual((neu[0][0], neu[0][3]), (100, "✦")); self.assertNotIn("neu", [x[3] for x in hc])
                self.assertEqual(max(x[0] for x in hc if not x[1] and not x[2]), 100)
                # switched to income: green, the income in the middle, the title says so; and back
                y0 = pg.evaluate("(() => { const b = document.querySelector(\"#cf-pie-art button[data-a='ein']\"); b.scrollIntoView({block: 'center'}); return b.getBoundingClientRect().top; })()")
                pg.click("#cf-pie-art button[data-a='ein']"); pg.wait_for_selector("#cf-pie svg.ein"); pg.wait_for_selector("#cf-heat .cf-heat.ein")
                self.assertAlmostEqual(pg.evaluate("document.querySelector(\"#cf-pie-art button[data-a='ein']\").getBoundingClientRect().top"), y0, delta=2)     # the switch stays where it was
                self.assertEqual(pg.inner_text("#cf-heat-card .lc-title").strip().split("\n")[0], "Einnahmen je Monat")
                self.assertTrue(pg.inner_text("#cf-pie-card .lc-title").startswith("Vorjahresvergleich der Einnahmen"))
                self.assertEqual(num(pg.text_content("#cf-pie .cf-pie-v")), want["ein"])
                pg.click("#cf-pie-art button[data-a='aus']"); pg.wait_for_selector("#cf-pie svg:not(.ein)")
                # the slice's tooltip: amount, share, the period before, change
                pg.hover("#cf-pie .cf-pie-lab[data-pie='0']"); pg.wait_for_timeout(150)
                tip = pg.inner_text("#cf-tip")
                for w in ("Betrag", "Anteil", "Vorperiode", "Veränderung"):
                    self.assertIn(w, tip)
                pg.mouse.move(5, 5)
                # a position with several categories: an outer ring of them, named when kept open, the tooltip with colour and change
                html = pg.evaluate("""(() => { const D = JSON.parse(JSON.stringify(B())), ms = D.months.filter(m => m < D.actual_until);
                    const z = D.cashflow.sections.find(s => s.name === 'expenses').rows[0], w = Object.fromEntries(ms.map(m => [m, -100]));
                    z.amounts = Object.fromEntries(ms.map(m => [m, -300])); z.details = [{category: 'Wohnen / Miete', amounts: Object.fromEntries(ms.map(m => [m, -200]))}, {category: 'Wohnen / Strom <b>', amounts: w}];
                    CF.tips = []; cfPie(D, ms.slice(-12), ms.slice(-24, -12)); CF.pieSel = CF.pie.items.find(e => e.parts.length > 1).label; cfDrawPie();
                    const out = [document.querySelector('#cf-pie').innerHTML, CF.tips.join('')];
                    CF.pieSel = null; const B0 = B(), [c, p] = cfMonths(B0, S.cfZeit); document.querySelector('#cf-pie-card').outerHTML = cfPie(B0, c, p); cfDrawPie(); return out; })()""")
                self.assertIn('cf-pie-sub cat1', html[0]); self.assertIn('cf-pie-sub cat2', html[0]); self.assertIn('cf-pie-k cat2', html[0])
                self.assertIn("Strom &lt;b&gt;", html[0]); self.assertNotIn("<b>", html[0])
                self.assertIn("Wohnen › Strom &lt;b&gt;", html[1]); self.assertNotIn("<b>", html[1].replace("<b>2.400", "").replace("<b>1.200", "").split("Strom")[1][:20])
                # the balance sheet shows more than the payments (left out on purpose, money in transit): a step of its own, the bridge ends there
                st = pg.evaluate("""(() => { const D = JSON.parse(JSON.stringify(B())), ms = D.months.filter(m => m < D.actual_until).slice(-12);
                    D.cashflow.sums[ms[11]].bank += 1000; const s = cfBridgeSteps(D, ms, []);
                    return s.map(x => [x.label, Math.round(x.v), Math.round(x.b), !!x.total]); })()""")
                self.assertEqual(st[-2][:2], ["Abgleich mit der Bilanz", 1000]); self.assertEqual(st[-2][2], st[-1][1])
                # an account that did not exist yet (no balance in the balance sheet) had nothing: the bank balance is known all the same
                st2 = pg.evaluate("""(() => { const D = JSON.parse(JSON.stringify(B())), ms = D.months.filter(m => m < D.actual_until).slice(-12), prev = D.months[D.months.indexOf(ms[0]) - 1];
                    D.balance.rows.find(r => !r.group && r.role === 'cash').amounts[prev] = null; return cfBridgeSteps(D, ms, []).map(x => x.label); })()""")
                self.assertEqual((st2[0], st2[-1]), ("Bankguthaben am Anfang", "Bankguthaben am Ende"))
                fig = lambda: pg.text_content("#cf-pie .cf-pie-v")
                before = fig()
                self.assertIsNone(pg.query_selector("#cf-zeit button[data-z='all']"))          # always a period, never everything
                # the months come from a small calendar (not a long list): the year with ‹ ›, months without figures greyed
                pickm = lambda btn, m: (pg.click(btn), pg.wait_for_selector("#cf-mpick"), pg.evaluate("y => { for (let i = 0; i < 9; i++) { const p = document.querySelector('#cf-mpick'); const c = +p.querySelector('.cf-mp-h b').textContent; if (c === y) break; p.querySelectorAll('[data-py]')[c > y ? 0 : 1].click(); } }", int(m[:4])),
                                        pg.click("#cf-mpick [data-pm='%s']" % m), pg.wait_for_timeout(300))
                first = pg.evaluate("cfPick(B())[0]")
                pickm("#cf-von", first)                                                              # a range of one's own
                self.assertIsNone(pg.query_selector("#cf-mpick"))
                self.assertEqual(pg.evaluate("[S.cfZeit, document.querySelector('#cf-von').dataset.m]"), ["custom", first])
                self.assertNotEqual(fig(), before); self.assertGreater(len(pg.query_selector_all("#cf-months .cf-hit")), 12)
                self.assertEqual(len(pg.query_selector_all("#cf-heat .cf-heat-v")), len(pg.query_selector_all("#cf-heat .cf-heat-n")))
                hm = pg.evaluate("""(() => { const ms = cfMonths(B(), S.cfZeit)[0], n = ms.length <= 24 ? ms.length : new Set(ms.map(m => m.slice(0, 4) + Math.ceil(+m.slice(5) / 3))).size;
                    return [n, document.querySelector('#cf-heat .cf-heat').style.gridTemplateColumns]; })()""")      # the heatmap covers the whole period
                self.assertIn("repeat(%d," % hm[0], hm[1])
                pg.evaluate("document.querySelector('#main .wrap').scrollLeft = 0")
                pg.click("#cf-zeit button[data-z='12m']"); pg.wait_for_timeout(900)
                self.assertEqual(pg.evaluate("S.cfZeit"), "12m")
                vis = pg.evaluate("""(() => { const w = document.querySelector('#main .wrap'), th = w.querySelector('thead th.cf-endsel'), a = w.getBoundingClientRect(), r = th.getBoundingClientRect();
                    return r.left >= a.left + w.querySelector('thead th').offsetWidth - 2 && r.right <= a.right + 2; })()""")
                self.assertTrue(vis)                                                                       # a preset: the table scrolls to its last month
                y = pg.evaluate("cfDone(B()).slice(-1)[0].slice(0, 4)")
                pickm("#cf-von", y + "-01")                                                         # a whole year (so far) lights up its button
                self.assertEqual(pg.evaluate("S.cfZeit"), y); self.assertTrue(pg.query_selector("#cf-zeit button.on[data-z='%s']" % y))
                pg.click("#cf-zeit button[data-z='12m']"); pg.wait_for_timeout(200)
                # the arrows beside the period move it by a month, its length stays; at the newest month the right one rests
                ms = pg.evaluate("cfDone(B())")
                self.assertFalse(pg.is_disabled(".cf-shift[data-shift='1']"))                      # on into the running month and the plan
                pg.click(".cf-shift[data-shift='-1']"); pg.wait_for_timeout(300); pg.click(".cf-shift[data-shift='-1']"); pg.wait_for_timeout(300)
                self.assertEqual(pg.evaluate("[S.cfZeit, document.querySelector('#cf-von').dataset.m, document.querySelector('#cf-bis').dataset.m]"), ["custom", ms[-14], ms[-3]])
                self.assertEqual(pg.evaluate("document.querySelectorAll('#cf-months .cf-hit').length"), 12)
                pg.click(".cf-shift[data-shift='1']"); pg.wait_for_timeout(300); pg.click(".cf-shift[data-shift='1']"); pg.wait_for_timeout(300)
                self.assertEqual(pg.evaluate("S.cfZeit"), "12m")
                # beyond the last closed month: the running month and the plan, hatched in the charts per month
                pg.click(".cf-shift[data-shift='1']"); pg.wait_for_timeout(300); pg.click(".cf-shift[data-shift='1']"); pg.wait_for_timeout(300)
                self.assertEqual(pg.evaluate("document.querySelector('#cf-bis').dataset.m"), pg.evaluate("cfPick(B()).filter(m => m >= B().actual_until)[1]"))
                self.assertTrue(pg.query_selector("#cf-bis.open")); self.assertEqual(len(pg.query_selector_all("#cf-months .cf-ahead")), 2)
                self.assertGreaterEqual(len(pg.query_selector_all("#cf-heat .cf-heat-c.ahead")), 2)
                self.assertTrue(pg.query_selector("#cf-bridge .cf-br-hatch")); self.assertTrue(pg.query_selector("#cf-wbridge .cf-br-hatch"))      # the bridges hatched too
                wt2 = pg.evaluate("(() => { const [c] = cfMonths(B(), S.cfZeit), r = cfWealthTree(B(), c, []); return r.map(x => x.id); })()")
                self.assertNotIn("off", wt2); self.assertEqual((wt2[0], wt2[-1]), ("nw0", "nw1"))          # into the plan: it still adds up
                pg.click("#cf-zeit button[data-z='12m']"); pg.wait_for_timeout(300)
                self.assertEqual(pg.eval_on_selector_all("#cf-zeit button", "e => e.length"), 1 + len({m[:4] for m in ms[-36:]} & {str(int(ms[-1][:4]) - k) for k in range(3)}))
                # two fingers sideways on the monthly chart: the period moves a month (back and forward again)
                pg.hover("#cf-months"); pg.mouse.wheel(-120, 0); pg.wait_for_timeout(500)
                self.assertEqual(pg.evaluate("document.querySelector('#cf-bis').dataset.m"), ms[-2]); pg.wait_for_timeout(200)
                pg.hover("#cf-months"); pg.mouse.wheel(120, 0); pg.wait_for_timeout(500)
                self.assertEqual(pg.evaluate("S.cfZeit"), "12m")
                # ... over the axis also with a mouse wheel (up and down), and by dragging it
                pg.hover("#cf-months .cf-xaxis"); pg.mouse.wheel(0, -120); pg.wait_for_timeout(500)
                self.assertEqual(pg.evaluate("document.querySelector('#cf-bis').dataset.m"), ms[-2]); pg.wait_for_timeout(200)
                bb = pg.query_selector("#cf-months .cf-xaxis").bounding_box(); slot = float(pg.get_attribute("#cf-months .cf-xaxis", "data-slot"))
                pg.mouse.move(bb["x"] + bb["width"] / 2, bb["y"] + 8); pg.mouse.down()
                pg.mouse.move(bb["x"] + bb["width"] / 2 - slot * 1.3, bb["y"] + 8, steps=4); pg.wait_for_timeout(400); pg.mouse.up()
                self.assertEqual(pg.evaluate("S.cfZeit"), "12m")                                         # pulled to the left: a month later again
                # a scale: dragged up it zooms in (marked; bars beyond it cut and labelled), a click sets it back
                ya = pg.query_selector("#cf-months .cf-yax[data-p='up']").bounding_box(); n_br = len(pg.query_selector_all("#cf-months .cf-break"))
                pg.mouse.move(ya["x"] + ya["width"] / 2, ya["y"] + ya["height"] / 2); pg.mouse.down()
                pg.mouse.move(ya["x"] + ya["width"] / 2, ya["y"] + ya["height"] / 2 - 120, steps=6); pg.mouse.up(); pg.wait_for_timeout(200)
                self.assertLess(pg.evaluate("S.cfMoZ.up"), 0.5); self.assertTrue(pg.query_selector("#cf-months .cf-yax.on[data-p='up']"))
                self.assertGreater(len(pg.query_selector_all("#cf-months .cf-break")), n_br)
                pg.click("#cf-months .cf-yax[data-p='up']"); pg.wait_for_timeout(200)
                self.assertIsNone(pg.evaluate("(S.cfMoZ || {}).up ?? null")); self.assertIsNone(pg.query_selector("#cf-months .cf-yax.on"))
                # a month's heading in the table: the charts end there (12 months up to it)
                pg.click("#main table.cf-tbl:not(.cf-names) thead th[data-key='%s']" % ms[-4]); pg.wait_for_timeout(400)
                self.assertEqual(pg.evaluate("[document.querySelector('#cf-von').dataset.m, document.querySelector('#cf-bis').dataset.m]"), [ms[-15], ms[-4]])
                self.assertTrue(pg.query_selector("#main table.cf-tbl:not(.cf-names) thead th.cf-endsel[data-key='%s']" % ms[-4]))
                pg.click("#cf-zeit button[data-z='12m']"); pg.wait_for_timeout(300)
                pg.click("#cf-months .cf-hit >> nth=5"); pg.wait_for_timeout(200)
                self.assertEqual(pg.evaluate("S.cfZeit"), "12m")                                       # a month in the chart: no jump
                pg.click("#cf-bridge .cf-br-row >> nth=1"); pg.mouse.move(5, 5); pg.wait_for_timeout(100)
                self.assertEqual(pg.evaluate("getComputedStyle(document.querySelectorAll('#cf-bridge .cf-br-bg')[1]).fill"), "rgba(0, 0, 0, 0)")
                pg.click("#cf-zeit button[data-z='12m']"); pg.wait_for_timeout(200)
                # a cell of the heat map: its transactions, the filter named above them and cleared with one click
                cell = pg.evaluate("""(() => { const c = document.querySelector('#cf-heat .cf-heat-c[data-hr]'), r = CF.heat.rows[+c.dataset.hr]; c.scrollIntoView(); return [r.label, [...r.paths], c.dataset.hm]; })()""")
                pg.click("#cf-heat .cf-heat-c[data-hr='%s'][data-hm='%s']" % (pg.evaluate("document.querySelector('#cf-heat .cf-heat-c[data-hr]').dataset.hr"), cell[2]))
                pg.wait_for_selector("#drawer.open #cftx-page")
                self.assertTrue(pg.query_selector_all("#drawer tbody tr"))
                pg.click("#cftx-page"); pg.wait_for_selector("#uf-von")                                                   # the filter is there to change: dates and categories
                self.assertEqual(pg.input_value("#uf-von"), cell[2] + "-01"); self.assertTrue(pg.input_value("#uf-bis").startswith(cell[2] + "-"))
                self.assertEqual(len(pg.query_selector_all(".uf-ext .chip")), len(cell[1]))
                rows = pg.evaluate("UMS.transactions.map(u => [u.date, u.category])")
                self.assertTrue(rows)
                norm = lambda c: " / ".join(x.strip() for x in re.split(r"\\| / | › ", c or "") if x.strip())
                for dat, kat in rows:
                    self.assertTrue(dat.startswith(cell[2]), dat)
                    self.assertTrue(any(norm(kat) == norm(c) or norm(kat).startswith(norm(c) + " / ") for c in cell[1]), kat)
                pg.fill("#uf-von", cell[2][:4] + "-01-01"); pg.dispatch_event("#uf-von", "change"); pg.wait_for_timeout(400)      # by hand: a longer period
                self.assertGreaterEqual(pg.evaluate("UMS.hits"), len(rows))
                if len(cell[1]) > 1:
                    pg.click(".uf-ext .chip [data-kat-x]"); pg.wait_for_timeout(400)             # a category taken off
                    self.assertEqual(len(pg.query_selector_all(".uf-ext .chip")), len(cell[1]) - 1)
                n_all = pg.evaluate("UMS.total"); pg.click("#uf-chip-x"); pg.wait_for_timeout(400)
                self.assertIsNone(pg.query_selector(".uf-ext .chip")); self.assertGreater(pg.evaluate("UMS.hits"), len(rows)); self.assertEqual(pg.evaluate("UMS.total"), n_all)
                # the total row of the heat map: all categories of the expenses as one chip, with those without a category, outgoing only
                pg.click("#nav a[href='#cashflow']"); pg.wait_for_selector("#cf-heat .cf-heat-n.tot")
                pg.click("#cf-heat .cf-heat-sep ~ .cf-heat-c[data-hr] >> nth=11"); pg.wait_for_selector("#drawer.open #cftx-page")
                self.assertTrue(all(v.startswith("-") for v in pg.eval_on_selector_all("#drawer tbody td.num", "e => e.map(x => x.textContent.trim())")))     # outgoing only
                pg.click("#cftx-page"); pg.wait_for_selector("#uf-von")
                self.assertEqual(len(pg.query_selector_all(".uf-ext .chip")), 1); self.assertIn("Ausgaben gesamt", pg.inner_text(".uf-ext .chip"))
                self.assertTrue(all(a < 0 for a in pg.evaluate("UMS.transactions.map(u => u.amount)")))
                pg.click("[data-kat-all]"); pg.wait_for_timeout(300); self.assertIsNone(pg.query_selector(".uf-ext .chip"))
                pg.click("#uf-chip-x"); pg.wait_for_timeout(300)
                self.assertIsNone(pg.query_selector("#uf-ext"))                                       # every filter always in view
                pg.wait_for_selector("#uf-kat-add")                                                   # set by hand: a category of MoneyMoney
                kat = pg.evaluate("document.querySelector('#uf-kats option').value")
                pg.fill("#uf-kat-add", kat); pg.dispatch_event("#uf-kat-add", "change"); pg.wait_for_selector(".uf-ext .chip")
                self.assertTrue(all(norm(k2) == norm(kat) or norm(k2).startswith(norm(kat) + " / ") for k2 in pg.evaluate("UMS.transactions.map(u => u.category)")))
                pg.click("#uf-chip-x"); pg.wait_for_timeout(300)
                self.assertIsNone(pg.query_selector(".uf-ext .chip")); self.assertEqual(pg.input_value("#uf-von"), "")
                pg.click("#nav a[href='#cashflow']"); pg.wait_for_selector("#cf-pie .cf-pie-sl")
                # where a category counts is a setting: its own page under Verwaltung, linked from here (the old address leads there)
                pg.click("#main a[href='#accounts/positions']"); pg.wait_for_selector(".kp-table tr[data-p]")
                self.assertTrue(pg.inner_text("#page-title").startswith("Konten & Regeln")); self.assertTrue(pg.query_selector("#nav a.on[href='#accounts']"))
                self.assertTrue(pg.query_selector(".tabs button.on[data-next='#accounts/positions']"))
                self.assertIn("→", pg.inner_text(".kp-table tbody tr td.kp-arrow"))
                # a parent category without a choice of yours counts per subcategory; a choice on it passes down to them
                par = pg.evaluate("""(() => { const rs = [...document.querySelectorAll('.kp-table tr[data-p]')];
                    const p = rs.find(r => !r.querySelector('.kp-pos').dataset.obj && !r.querySelector('.kp-pos').value && rs.some(x => x.dataset.p.startsWith(r.dataset.p + ' / ')));
                    return p ? p.dataset.p : null; })()""")
                if par:
                    first = lambda p: pg.evaluate("p => document.querySelector(`.kp-table tr[data-p=\"${CSS.escape(p)}\"] .kp-pos`).options[0].textContent", p)
                    kid = pg.evaluate("p => [...document.querySelectorAll('.kp-table tr[data-p]')].find(r => r.dataset.p.startsWith(p + ' / ')).dataset.p", par)
                    self.assertEqual(first(par), "Je Unterkategorie (automatisch)")
                    opt = pg.evaluate("p => { const s = document.querySelector(`.kp-table tr[data-p=\"${CSS.escape(p)}\"] .kp-pos`); return [s.options[2].value, s.options[2].textContent]; }", par)
                    pg.select_option('.kp-table tr[data-p="%s"] .kp-pos' % par, opt[0]); pg.wait_for_timeout(100)
                    self.assertIn(opt[1], first(kid))
                    pg.select_option('.kp-table tr[data-p="%s"] .kp-pos' % par, ""); pg.wait_for_timeout(100); self.assertEqual(first(par), "Je Unterkategorie (automatisch)")
                # the recommended categories: for information only (no count, nothing "missing"), following a change in the table at once
                pg.evaluate("document.querySelector('details.kb').open = true")
                self.assertEqual(pg.inner_text("details.kb > summary").strip(), "Empfohlene Kategorien"); self.assertEqual(pg.locator("#kb-sum").count(), 0)
                n0 = pg.locator(".kb-table tr.kb-ok").count()
                kb = pg.inner_text(".kb-table"); self.assertIn("Finanzierung", kb); self.assertIn("Am besten jedes Darlehen", kb); self.assertIn("Empfohlen in MoneyMoney", kb); self.assertNotIn("Umsatzerlöse", kb); self.assertIn("Wohnen", kb)   # private side first
                self.assertIn("Sonstige Einnahmen", kb); self.assertIn("Auslagen", kb); self.assertIn("Tantieme · Nebeneinkünfte", kb)
                pg.click(".kb-side button[data-side='f']"); kb = pg.inner_text(".kb-table")                 # business: its rows and names
                self.assertIn("Umsatzerlöse", kb); self.assertIn("Gesellschafter", kb); self.assertIn("Raumkosten", kb); self.assertNotIn("Lebenshaltung", kb)
                self.assertIn("Auslagen", kb); self.assertNotIn("Sonstige Einnahmen", kb)
                pg.click(".kb-side button[data-side='p']"); self.assertIn("Lebenshaltung", pg.inner_text(".kb-table"))   # rows of the companies too
                # every category to create is a row of its own (✓/○): Darlehen only their parent, Tilgung and Zinsen indented below it
                # (two positions, two categories); the grey names after "›" only examples. Vermietung (rent and costs of each rented
                # property) right after the expenses, with no purchase of its own: buying is as with any investment (Sparen & Anlegen)
                kr = pg.evaluate("""[...document.querySelectorAll('.kb-table tbody tr')].map(r => ({sec: r.classList.contains('kb-sec'),
                    mark: r.cells[0].textContent.trim(), name: r.cells.length > 1 ? r.cells[1].childNodes[0].textContent.trim() : r.textContent.trim(),
                    below: !!r.querySelector('td.kb-below'), mine: r.cells.length > 2 ? r.cells[2].textContent.trim() : ''}))""")
                at = next(i for i, r in enumerate(kr) if r["name"] == "Darlehen" and not r["sec"])
                self.assertEqual((kr[at]["mark"], kr[at]["below"], kr[at]["mine"]), ("", False, ""))
                self.assertEqual([(r["name"], r["below"], r["mark"] in "✓○" and r["mark"] != "") for r in kr[at + 1:at + 3]], [("Tilgung", True, True), ("Zinsen", True, True)])
                secs = [r["name"] for r in kr if r["sec"]]
                self.assertLess(secs.index(next(x for x in secs if x.startswith("Ausgaben"))), secs.index(next(x for x in secs if x.startswith("Vermietung"))))
                self.assertLess(secs.index(next(x for x in secs if x.startswith("Vermietung"))), secs.index(next(x for x in secs if x.startswith("Investitionen"))))
                im = next(i for i, r in enumerate(kr) if r["name"] == "Immobilie ‹Name›")
                self.assertEqual((kr[im]["below"], kr[im + 1]["sec"]), (False, True)); self.assertFalse(any(r["name"] == "Kauf" for r in kr))
                self.assertIn("Immobilie", pg.evaluate("[...document.querySelectorAll('.kb-table tr')].find(r => r.cells[1] && r.cells[1].childNodes[0].textContent.trim() === 'Sparen & Anlegen').querySelector('.hq').dataset.tip"))   # its purchase there
                self.assertTrue(all(r["mark"] for r in kr if not r["sec"] and r["name"] != "Darlehen"))    # every other row: a category
                self.assertNotIn("keine für", pg.inner_text(".kb-table"))
                self.assertEqual(pg.get_attribute(".kb-table thead .hq", "data-help"), "categories-tree")
                self.assertIn("erkennt Kontor am Konto", pg.inner_text("#kb-body")); self.assertEqual(pg.locator(".kb-table .tag").count(), 0)   # the rule; one tree, no tags
                pg.select_option('.kp-table tr[data-p="Umbuchung"] .kp-pos', "living")          # (saved at once)
                until(pg, "document.querySelectorAll('.kb-table tr.kb-ok').length === %d" % (n0 - 1)); kb = pg.inner_text(".kb-table"); self.assertIn("keine", kb); self.assertNotIn("fehlt", kb); self.assertNotIn("bei Bedarf", kb)
                pg.select_option('.kp-table tr[data-p="Umbuchung"] .kp-pos', ""); until(pg, "document.querySelectorAll('.kb-table tr.kb-ok').length === %d" % n0)
                # payments that add up to nothing in the twelve months: a "0" to click, not an empty cell (a category without any transaction stays empty)
                zero = pg.evaluate("""(async () => { const a0 = api;
                    api = async (path, body) => { const r = await a0(path, body); if (path !== '/api/categories/positions' || body) return r;
                      const one = r.categories[0]; r.categories[0] = Object.assign({}, one, {count_all: 5, sum_12m: 0});
                      r.categories.push(Object.assign({}, one, {path: 'Ohne Umsatz', name: 'Ohne Umsatz', depth: 0, count: 0, count_all: 0, sum_12m: 0})); return r; };
                    try { const d = document.createElement('div'); d.innerHTML = await vPositionen(); const rows = [...d.querySelectorAll('.kp-table:not(.ka-table) tr[data-p]')], last = rows[rows.length - 1];
                      return [rows[0].cells[2].textContent.trim(), !!rows[0].querySelector('a.kp-tx[data-tx="12m"]'), last.dataset.p, last.cells[1].textContent.trim() + last.cells[2].textContent.trim()]; }
                    finally { api = a0; } })()""")
                self.assertEqual(zero, ["0", True, "Ohne Umsatz", ""])
                # the accounts to choose from stand at the field's edge -- indented only where their groups are listed with them
                self.assertTrue(pg.evaluate("[...document.querySelectorAll('.kp-konto option')].length > 0 && [...document.querySelectorAll('.kp-konto option')].every(o => !/^[\\s\\u00a0]/.test(o.textContent))"))
                self.assertTrue(pg.evaluate("S.KONTEN.some(k => k.group && k.depth >= 0) && /\\u00a0{3}/.test(acctOptions(''))"))
                self.assertTrue(pg.evaluate("[...document.querySelectorAll('.kp-wrap')].every(w => getComputedStyle(w).maxHeight === 'none')"))          # the table runs through: its end is not below the window
                # a count opens its payments in the side panel
                pg.click(".kp-table tr[data-p='Umbuchung'] a.kp-tx >> nth=0"); pg.wait_for_selector("#drawer.open tbody tr")
                self.assertTrue(pg.inner_text("#drawer h2").startswith("Umbuchung")); pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
                pg.click(".ka-table tr[data-key='broker'] a.ka-tx >> nth=0"); pg.wait_for_selector("#drawer.open tbody tr")
                pg.evaluate("$('#drawer').insertAdjacentHTML('beforeend', '<textarea id=\"h-csv\" class=\"hidden\">1</textarea>'); window._cf = window.confirm; window.confirm = () => false")
                pg.mouse.click(pg.evaluate("innerWidth") - 8, pg.evaluate("innerHeight") - 8); pg.wait_for_timeout(300)   # unsaved entries: asked first (here: kept)
                self.assertTrue(pg.evaluate("$('#drawer').classList.contains('open')"))
                pg.evaluate("$('#drawer #h-csv').remove(); window.confirm = window._cf")
                pg.mouse.click(pg.evaluate("innerWidth") - 8, pg.evaluate("innerHeight") - 8)        # a click on the panel's background closes it
                until(pg, "!$('#drawer').classList.contains('open')")
                # the account per recipient: Kontor's choice named in the first entry; a choice of your own can be saved
                sel = ".ka-table tr[data-key='broker'] select.ka-ziel"
                self.assertIn("Depot", pg.inner_text(sel + " option >> nth=0")); self.assertTrue(pg.is_disabled("#kp-save"))
                pg.select_option(sel, "external"); self.assertFalse(pg.is_disabled("#kp-save"))
                pg.select_option(sel, ""); self.assertTrue(pg.is_disabled("#kp-save"))
                pg.evaluate("location.hash = '#accounts/positions'"); pg.wait_for_timeout(400)
                self.assertEqual(pg.evaluate("location.hash"), "#accounts/positions"); self.assertTrue(pg.query_selector(".kp-table"))
                pg.click("#nav a[href='#categories']"); pg.wait_for_timeout(400)
                self.assertEqual(len(pg.query_selector_all("#main .tabs button")), 4)          # Offen, Auffällig, Regeln für MoneyMoney, Eingetragen
                # Bilanz: Positionen/Gruppen, inaktive, Konto-Klick -> Verlauf
                pg.click("#nav a[href='#balance']"); pg.wait_for_selector("tr.pos")
                self.assertIn("Bankguthaben", pg.query_selector("#main").inner_text())
                # pages not fully tested yet carry "Alpha" in the menu and at the title; the balance sheet does not
                self.assertTrue(pg.query_selector("#nav a.alpha[href='#planning'] .alpha-tag")); self.assertIsNone(pg.query_selector("#nav a[href='#balance'] .alpha-tag"))
                self.assertIsNone(pg.query_selector("#nav a[href='#cashflow'] .alpha-tag")); self.assertIsNone(pg.query_selector("#nav a[href='#categories'] .alpha-tag"))
                self.assertIsNone(pg.query_selector("#page-title .alpha-tag")); self.assertIsNone(pg.query_selector("#nav a[href='#accounts'] .alpha-tag"))
                self.assertEqual(pg.inner_text("#nav a[href='#accounts'] span"), "Konten & Regeln"); self.assertIsNone(pg.query_selector("#nav a[href='#rules']")); self.assertEqual(pg.inner_text("#nav a[href='#bookings'] span"), "Auto-Buchungen")
                # eine Tabelle: Positionen zugeklappt, aufklappbar; Plan-Spalten rechts in derselben Tabelle
                self.assertEqual(len(pg.query_selector_all("#main table")), 1); self.assertIsNone(pg.query_selector("tr.acct"))
                self.assertTrue(pg.query_selector("#main thead th.plan")); self.assertNotIn("Fortschreibung", pg.query_selector("#main").inner_text())
                pg.click("tr.pos[data-pos='cash'] td:first-child"); pg.wait_for_selector("tr.acct")
                pg.click("#pos-all"); pg.wait_for_timeout(300)
                # single curves below the table: net worth and a chosen sum (default cash + tradable + fixed-term); chips change the sum
                self.assertTrue(pg.query_selector("#lc-nw-svg path.bch-nw")); self.assertTrue(pg.query_selector("#lc-sel-svg path.bch-nw"))
                self.assertEqual(pg.inner_text("#lc-sel-title"), "Liquides Vermögen")      # a known combination gets its name
                # the selection named in words, never in codes: groups, "+", "ohne"; shortened words only in the small chart
                av = ['cash', 'securities', 'term_investments', 'real_estate', 'participations', 'liabilities']
                name = lambda sel, big=True: pg.evaluate("([s, a, l]) => lcSelTitle(s, a, l)[0]", [sel, av, big])
                self.assertEqual(name(['cash', 'securities', 'term_investments', 'liabilities']), "Geldanlagen + Verbindlichkeiten")
                self.assertEqual(name(['cash', 'securities', 'term_investments', 'liabilities'], False), "Geldanlagen + Verbindl.")
                self.assertEqual(name([r for r in av if r != 'participations']), "Nettovermögen ohne Beteiligungen")
                self.assertEqual(name(['cash', 'securities', 'term_investments', 'real_estate']), "Geldanlagen + Immobilien")      # a tie: in plus
                self.assertEqual(name(['cash', 'real_estate']), "Bankguthaben + Immobilien"); self.assertEqual(name(av), "Nettovermögen")
                pg.eval_on_selector("#lc-sel-title", "e => e.scrollIntoView({block: 'center'})"); pg.wait_for_timeout(200)      # below the table: in view first (a scroll hides a tip)
                pg.hover("#lc-sel-title"); pg.wait_for_selector(".tip"); self.assertIn("Bankguthaben + Wertpapiere", pg.inner_text(".tip")); self.assertIn("+ Wertpapiere\n= Liquides Vermögen", pg.inner_text(".tip")); pg.mouse.move(5, 5)
                # the names as one written sum, each word once
                self.assertEqual(pg.evaluate("a => lcSumTip(a)", av).split("\n"), ["\u2007 Bankguthaben", "+ Wertpapiere", "= Liquides Vermögen", "+ Festanlagen", "= Geldanlagen", "+ Beteiligungen",
                                 "= Geldvermögen", "+ Immobilien", "= Bruttovermögen", "+ Verbindlichkeiten", "= Nettovermögen", "",
                                 "Gebundenes Verm. = Bruttoverm. − Liquides Verm."])
                self.assertIn("+ Sachvermögen (Immobilien + Sachwerte)", pg.evaluate("a => lcSumTip(a)", av + ["tangibles"]))
                # composition of one position by account (stacked), chips with the accounts: deselecting one keeps the position line
                self.assertTrue(pg.query_selector("#lc-pos-svg path.lc-band")); self.assertIn("Hausbank Giro", pg.inner_text("#lc-pos-accs"))
                tot = pg.get_attribute("#lc-pos-svg path.lc-total", "d"); nb = len(pg.query_selector_all("#lc-pos-svg path.lc-band"))
                pg.click("#lc-pos-accs label:has-text('Hausbank Giro')"); pg.wait_for_timeout(200)
                self.assertLess(len(pg.query_selector_all("#lc-pos-svg path.lc-band")), nb); self.assertEqual(pg.get_attribute("#lc-pos-svg path.lc-total", "d"), tot)
                bb = pg.query_selector("#lc-pos-hit").bounding_box(); pg.mouse.move(bb["x"] + bb["width"] - 40, bb["y"] + 60); pg.wait_for_timeout(150)
                self.assertIn("Auswahl", pg.inner_text("#lc-pos-tip")); pg.mouse.move(5, 5)
                # portfolios broken down into their securities: only offered where a portfolio of the position has them
                self.assertFalse(pg.is_visible("#lc-pos-mode"))
                pg.select_option("#lc-pos-sel", "securities"); pg.wait_for_timeout(200)
                self.assertTrue(pg.is_visible("#lc-pos-mode")); pg.click("#lc-pos-mode"); pg.wait_for_timeout(200)
                pg.evaluate("lcSet('pos', LC.pos.i0, LC.pos.d.ist - 1)"); pg.wait_for_timeout(100)     # the made-up securities exist only this month
                self.assertIn("Welt-ETF", pg.inner_text("#lc-pos-accs")); pg.click("#lc-pos-mode"); pg.wait_for_timeout(200)
                self.assertNotIn("Welt-ETF", pg.inner_text("#lc-pos-accs"))
                pg.select_option("#lc-pos-sel", "liabilities"); pg.wait_for_timeout(200)
                self.assertNotIn("Hausbank Giro", pg.inner_text("#lc-pos-accs")); pg.evaluate("S.lcPos = null")
                # any small chart can become the large one (the balance sheet then shows small in its place), and back
                pg.click(".lc[data-lc='nw'] .lc-big"); pg.wait_for_selector("#bch.big-nw"); pg.wait_for_selector(".lc[data-lc='bil'] path.lc-band")
                self.assertIn("Nettovermögen", pg.inner_text("#bch .bch-head")); self.assertTrue(pg.query_selector("#bch-svg path.bch-nw"))
                self.assertIn("€", pg.inner_text("#bch-val")); self.assertIsNone(pg.query_selector("#bch-plan"))      # value and change as in the small charts, no plan ahead
                self.assertTrue(pg.evaluate("!S.bchBtn || BCH.i1 <= BCH.d.ist - 2")); self.assertIsNone(pg.query_selector("#lc-bil-val"))     # the small balance sheet: no value line, the chart is taller instead
                self.assertGreater(pg.evaluate("document.querySelector('#lc-bil-svg').getBoundingClientRect().height"), pg.evaluate("document.querySelector('#lc-sel-svg').getBoundingClientRect().height") + 20)
                self.assertTrue(pg.query_selector("#bch .bch-row2 #bch-val"))       # value and change under the title
                pg.click(".lc[data-lc='bil'] .lc-big"); pg.wait_for_timeout(300); self.assertIsNone(pg.query_selector("#bch.big-nw")); self.assertTrue(pg.query_selector(".lc[data-lc='nw']"))
                # enlarging swaps with the large one (so any order is possible); nothing of it is kept on its own -- only "Ansicht speichern"
                order = lambda: pg.eval_on_selector_all("#lc-grid .lc", "cs => cs.map(c => c.dataset.lc)")
                pg.click(".lc[data-lc='nw'] .lc-big"); pg.wait_for_selector("#bch.big-nw"); pg.click(".lc[data-lc='sel'] .lc-big"); pg.wait_for_selector("#bch.big-sel")
                self.assertEqual(order(), ["bil", "nw", "pos"])
                pg.click("#modus-seg button[data-m='years']"); pg.wait_for_timeout(300)
                pg.reload(); pg.wait_for_selector("#bch"); self.assertIsNone(pg.query_selector("#bch.big-sel")); self.assertEqual(order(), ["nw", "sel", "pos"])
                self.assertTrue(pg.query_selector("#modus-seg button[data-m='months'].on"))
                self.assertIsNone(pg.query_selector("#modus-seg + .hq"))        # no "?" beside "Monate / Jahre": it added nothing (user, 2026-11-28)
                pg.click(".lc[data-lc='pos'] .lc-big"); pg.wait_for_selector("#bch.big-pos"); pg.click("#modus-seg button[data-m='years']"); pg.wait_for_timeout(300)
                pg.click("#bch-rb button[data-m='120']"); pg.wait_for_selector("#bch-rb button[data-m='120'].on"); pg.click("#view-save"); until(pg, "!!localStorage.getItem('kontor.balanceView')")
                pg.reload(); pg.wait_for_selector("#bch.big-pos"); self.assertEqual(order(), ["nw", "sel", "bil"])
                self.assertTrue(pg.query_selector("#modus-seg button[data-m='years'].on")); self.assertTrue(pg.query_selector("#bch-rb button[data-m='120'].on"))
                # one default each for months and years: the one saved last opens, switching takes the other one's ranges
                pg.click("#modus-seg button[data-m='months']"); pg.wait_for_timeout(300); self.assertTrue(pg.query_selector("#bch-rb button[data-m='12'].on"))     # large chart: 1 J
                pg.click("#bch-rb button[data-m='36']"); pg.wait_for_selector("#bch-rb button[data-m='36'].on"); pg.click("#view-save"); until(pg, "!!localStorage.getItem('kontor.balanceView')")
                pg.click("#modus-seg button[data-m='years']"); pg.wait_for_timeout(300); self.assertTrue(pg.query_selector("#bch-rb button[data-m='120'].on"))
                pg.reload(); pg.wait_for_selector("#bch"); self.assertTrue(pg.query_selector("#modus-seg button[data-m='months'].on")); self.assertTrue(pg.query_selector("#bch-rb button[data-m='36'].on"))
                pg.click("#view-reset"); pg.wait_for_timeout(300)
                self.assertIsNone(pg.query_selector("#bch.big-pos")); self.assertEqual(order(), ["nw", "sel", "pos"]); self.assertTrue(pg.query_selector("#modus-seg button[data-m='months'].on"))
                self.assertIsNone(pg.evaluate("localStorage.getItem('kontor.balanceView')"))
                pg.click("#pos-all"); pg.wait_for_timeout(300)                       # all positions open again (as before)
                # table and large chart can be moved up and down (small arrows in their headers), kept with "Ansicht speichern"
                order3 = lambda: pg.evaluate("""() => [...document.querySelectorAll('#main #bch, #main .wrap.bil-tbl, #main #lc-grid')].map(e => e.id === 'bch' ? 'chart' : e.id === 'lc-grid' ? 'lines' : 'table')""")
                tbl = lambda mv: ".wrap .th-mv[data-blk='table'][data-mv='%s']" % mv
                self.assertEqual(order3(), ["chart", "table", "lines"])          # the chart first: opening rows does not move it
                pg.click(tbl(-1)); pg.wait_for_timeout(300); self.assertEqual(order3(), ["table", "chart", "lines"]); self.assertFalse(pg.is_visible(tbl(-1)))
                pg.click(tbl(1)); pg.wait_for_timeout(300); self.assertEqual(order3(), ["chart", "table", "lines"])
                pg.click(tbl(1)); pg.wait_for_timeout(300); self.assertEqual(order3(), ["chart", "lines", "table"])
                pg.click("#bch .th-mv[data-blk='chart'][data-mv='1']"); pg.wait_for_timeout(300); self.assertEqual(order3(), ["lines", "chart", "table"])
                pg.click("#view-save"); until(pg, "!!localStorage.getItem('kontor.balanceView')")
                self.assertEqual(pg.evaluate("JSON.parse(localStorage.getItem('kontor.balanceView')).views.months.blocks"), ["lines", "chart", "table"])
                pg.click("#view-reset"); pg.wait_for_timeout(300); self.assertEqual(order3(), ["chart", "table", "lines"]); pg.click("#pos-all"); pg.wait_for_timeout(300)
                # the same in the table: a portfolio opens into its securities (without opening the account's history)
                if not pg.query_selector("[data-dep]"):
                    pg.click("tr.pos[data-pos='securities'] td:first-child")
                pg.wait_for_selector("[data-dep]"); pg.click("[data-dep]"); pg.wait_for_selector("tr.wpr")
                self.assertIn("Welt-ETF", pg.inner_text("#main table")); self.assertFalse(pg.query_selector("#drawer.open"))
                self.assertTrue(any("ISIN IE00B4L5Y983" in x for x in pg.eval_on_selector_all("tr.wpr td:first-child", "ts => ts.map(t => t.title)")))      # MoneyMoney's identity always on hover
                checked = {x.get_attribute("data-r") for x in pg.query_selector_all("#lc-chips input:checked")}
                self.assertIn("cash", checked); self.assertTrue(checked <= {"cash", "securities", "term_investments"})
                v0 = pg.inner_text("#lc-sel-val"); pg.click("#lc-chips input[data-r='real_estate']"); pg.wait_for_timeout(200)
                self.assertNotEqual(pg.inner_text("#lc-sel-val"), v0)
                # range buttons by view: months 6 M / 1 J / 2 J, years 1 J / 3 J / 10 J
                self.assertEqual(pg.eval_on_selector_all(".lc-rb[data-lc='nw'] button", "bs => bs.map(b => b.dataset.m)"), ["6", "12", "24"])
                pg.click(".lc-rb[data-lc='nw'] button[data-m='24']"); pg.wait_for_timeout(200)
                self.assertTrue(pg.query_selector(".lc-rb[data-lc='nw'] button[data-m='24'].on"))
                self.assertEqual(pg.inner_text("#lc-nw-span"), pg.evaluate("spanText(LC.nw.i1 - LC.nw.i0)"))      # the test data is a little shorter than 2 years
                # zoomed in: no range button, the length below them; zoomed back out to a year: "1 J" marked again
                pg.evaluate("lcView('nw', LC.nw.i1 - 10, 10, false)"); pg.wait_for_timeout(100)
                self.assertIsNone(pg.query_selector(".lc-rb[data-lc='nw'] button.on")); self.assertEqual(pg.inner_text("#lc-nw-span"), "10 Monate")
                pg.evaluate("lcView('nw', LC.nw.i1 - 12, 12, false)"); pg.wait_for_timeout(100)
                self.assertTrue(pg.query_selector(".lc-rb[data-lc='nw'] button[data-m='12'].on")); self.assertEqual(pg.inner_text("#lc-nw-span"), "1 Jahr")
                self.assertEqual(pg.evaluate("[11, 18, 24, 30, 32, 37, 120].map(spanText)"), ["11 Monate", "18 Monate", "2 Jahre", "2\u202f½ Jahre", "2 Jahre 8 Mon.", "3 Jahre 1 Mon.", "10 Jahre"])
                self.assertEqual(pg.evaluate("[11, 18, 24, 30, 32, 37, 120].map(spanText)"), ["11 Monate", "18 Monate", "2 Jahre", "2\u202f½ Jahre", "2 Jahre 8 Mon.", "3 Jahre 1 Mon.", "10 Jahre"])
                self.assertEqual(pg.eval_on_selector_all("#bch-rb button", "bs => bs.map(b => b.dataset.m)"), ["6", "12", "24", "36", "0"])
                pg.evaluate("S.lcSel = null")
                pg.click("#nav a[href='#balance']"); pg.wait_for_selector("tr.pos")
                # Grafik: waagerechtes Wischen verschiebt bei gleicher Laenge (auch am linken Rand), Doppelklick halbiert den Zeitraum
                self.assertIsNone(pg.query_selector("#bch-on"))
                pg.click("#bch-rb button[data-m='12']"); pg.wait_for_timeout(200)
                # the balance sheet as the large chart: a third of the range ahead (running month + 3 plan months), "Plan" switches it off; no value
                self.assertEqual(pg.evaluate("BCH.i1"), pg.evaluate("Math.min(BCH.d.months.length - 1, BCH.d.ist + 2)")); self.assertIsNone(pg.query_selector("#bch-val"))
                pg.click("#bch-plan"); pg.wait_for_timeout(200); self.assertEqual(pg.evaluate("BCH.i1"), pg.evaluate("BCH.d.ist - 2"))
                self.assertEqual(pg.evaluate("BCH.i1 - BCH.i0"), 12); self.assertTrue(pg.query_selector("#bch-rb button[data-m='12'].on"))
                self.assertEqual(pg.eval_on_selector_all("#bch .bch-head > *", "es => es.map(e => e.id || e.querySelector('input')?.id || '')").index("bch-n") - 1,
                                 pg.eval_on_selector_all("#bch .bch-head > *", "es => es.map(e => e.id || '')").index("bch-plan"))      # Plan left of the month field
                pg.click("#bch-plan"); pg.wait_for_timeout(200); self.assertEqual(pg.evaluate("BCH.i1"), pg.evaluate("Math.min(BCH.d.months.length - 1, BCH.d.ist + 2)"))
                self.assertEqual(pg.input_value("#bch-n"), "12")         # the month field counts up to the last completed month
                pg.fill("#bch-n", "6"); pg.press("#bch-n", "Enter"); pg.wait_for_timeout(200)
                self.assertTrue(pg.query_selector("#bch-rb button[data-m='6'].on")); self.assertEqual(pg.evaluate("[BCH.i0, BCH.i1]"), pg.evaluate("[BCH.d.ist - 8, BCH.d.ist]"))
                pg.fill("#bch-n", "9"); pg.press("#bch-n", "Enter"); pg.wait_for_timeout(200)
                self.assertEqual(pg.evaluate("[BCH.i0, BCH.i1]"), pg.evaluate("[BCH.d.ist - 11, BCH.d.ist + 1]")); self.assertEqual(pg.input_value("#bch-n"), "9")
                pg.click("#bch-rb button[data-m='12']"); pg.wait_for_timeout(200)
                self.assertGreaterEqual(pg.evaluate("document.querySelectorAll('#bch-svg line.bch-grid').length"), 5)      # at least five lines on the amount axis
                # the small net worth chart: just the month and the value in its tip
                pg.query_selector("#lc-nw-plot").scroll_into_view_if_needed(); pb = pg.query_selector("#lc-nw-plot").bounding_box()
                pg.mouse.move(pb["x"] + pb["width"] * .6, pb["y"] + pb["height"] / 2); pg.wait_for_timeout(150)
                self.assertTrue(pg.query_selector("#lc-nw-tip.one"), pg.inner_html("#lc-nw-tip")); self.assertNotIn("Nettovermögen", pg.inner_text("#lc-nw-tip")); self.assertIn("€", pg.inner_text("#lc-nw-tip"))
                pg.mouse.move(5, 5); pg.wait_for_timeout(100)
                # the first column of the table: wider by dragging its edge, back by a double click
                pg.evaluate("document.querySelector('.bil-tbl').scrollIntoView({block: 'center'})"); pg.wait_for_timeout(100)      # not under the sticky top bar
                w0 = pg.evaluate("document.querySelector('.bil-tbl thead th').getBoundingClientRect().width"); gb = pg.query_selector(".bil-tbl .col-grip").bounding_box()
                pg.mouse.move(gb["x"] + 3, gb["y"] + gb["height"] / 2); pg.mouse.down(); pg.mouse.move(gb["x"] + 63, gb["y"] + gb["height"] / 2, steps=4); pg.mouse.up()
                self.assertAlmostEqual(pg.evaluate("document.querySelector('.bil-tbl thead th').getBoundingClientRect().width"), w0 + 60, delta=3); self.assertTrue(pg.evaluate("S.bilW > 0"))
                pg.dblclick(".bil-tbl .col-grip"); pg.wait_for_timeout(100); self.assertIsNone(pg.evaluate("S.bilW"))
                self.assertAlmostEqual(pg.evaluate("document.querySelector('.bil-tbl thead th').getBoundingClientRect().width"), w0, delta=1)
                pg.evaluate("document.querySelector('#bch').scrollIntoView({block: 'center'})"); pg.wait_for_timeout(150)      # the large chart below the table: in view
                # the area under the pointer stands out, its row in the tip too
                c = pg.evaluate("""() => { const ps = [...document.querySelectorAll('#bch-svg .bch-area')].map(p => p.getBoundingClientRect()).sort((a, b) => b.width * b.height - a.width * a.height);
                    const r = ps[0]; return [r.left + r.width / 2, r.top + r.height / 2]; }""")
                pg.mouse.move(c[0], c[1]); pg.wait_for_timeout(150)
                self.assertTrue(pg.query_selector("#bch-svg.hl .bch-area.hl")); self.assertTrue(pg.query_selector("#bch-tip div.on"))
                pg.mouse.move(5, 5); pg.wait_for_timeout(100); self.assertIsNone(pg.query_selector("#bch-svg.hl"))
                # over the month axis: the values without marking an area
                pb = pg.query_selector("#bch-svg .bch-pan").bounding_box(); pg.mouse.move(pb["x"] + pb["width"] / 2, pb["y"] + pb["height"] / 2); pg.wait_for_timeout(150)
                self.assertTrue(pg.is_visible("#bch-tip")); self.assertIsNone(pg.query_selector("#bch-svg.hl")); pg.mouse.move(5, 5); pg.wait_for_timeout(100)
                # a click on an area works like the table: an account closes its position, the position opens again
                centre = """f => { const ps = [...document.querySelectorAll('#bch-svg .bch-area')].filter(p => f(BCH.d.series[+p.dataset.s])).map(p => [p, p.getBoundingClientRect()])
                    .sort((a, b) => b[1].width * b[1].height - a[1].width * a[1].height); const [p, r] = ps[0]; return [r.left + r.width / 2, r.top + r.height / 2, BCH.d.series[+p.dataset.s].role]; }"""
                x, y, role = pg.evaluate("() => (%s)(x => x.acc && !x.dep)" % centre)
                pg.mouse.click(x, y); pg.wait_for_timeout(400); self.assertFalse(pg.evaluate("r => !!S.posOpen[r]", role))
                self.assertTrue(pg.is_visible("#bch-tip")); self.assertTrue(pg.query_selector("#bch-svg.hl"))      # still under the mouse, without moving it
                x, y, _ = pg.evaluate("r => (%s)(x => x.pos && x.role === r)" % centre, role)
                pg.mouse.click(x, y); pg.wait_for_timeout(400); self.assertTrue(pg.evaluate("r => !!S.posOpen[r]", role))
                n_acc = pg.evaluate("r => BCH.d.series.filter(x => x.role === r && document.querySelector(`#bch-svg .bch-area[data-s=\"${BCH.d.series.indexOf(x)}\"]`)).length", role)
                self.assertEqual(len(pg.query_selector_all("#bch-svg .bch-area.hl")), n_acc)       # all that opened, until the mouse moves
                # the mouse over the name of a row marks the same area in the chart; a click on a value shows month and area for a moment
                pg.hover("tr.acct td:first-child"); pg.wait_for_timeout(100); self.assertTrue(pg.query_selector("#bch-svg.hl .bch-area.hl")); pg.mouse.move(5, 5)
                pg.click("tr.acct td:nth-child(3)"); pg.wait_for_timeout(150)
                self.assertFalse(pg.query_selector("#drawer.open")); self.assertTrue(pg.query_selector("#bch-svg.hl .bch-area.hl")); self.assertTrue(pg.query_selector("#bch-hover .bch-cross"))
                pg.wait_for_timeout(1300); self.assertIsNone(pg.query_selector("#bch-svg.hl")); self.assertIsNone(pg.query_selector("#bch-hover .bch-cross"))
                # a click on a value of a row that opens: marked in the chart as any value, and the row closes or opens as on its name --
                # a position, a portfolio (its securities), the net worth (its key figures); the table stays where it is
                cell = """sel => { const tr = document.querySelector(sel), w = tr.closest('.wrap'), fw = w.querySelector('thead th').offsetWidth; tr.scrollIntoView({block: 'center'});
                    const wr = w.getBoundingClientRect(), td = [...tr.children].slice(1).filter(c => { const r = c.getBoundingClientRect(); return r.left >= wr.left + fw && r.right <= wr.right; })[1];
                    const r = td.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }"""
                marked = lambda: (pg.wait_for_selector("#bch-hover .bch-cross", state="attached"), self.assertFalse(pg.query_selector("#drawer.open")))
                calm = lambda: pg.wait_for_function("() => !document.querySelector('#bch-svg.hl') && !document.querySelector('#bch-hover .bch-cross')")
                def by_value(sel, state, area=True):
                    left, was = pg.evaluate("document.querySelector('#main .wrap.snap').scrollLeft"), bool(pg.evaluate(state))
                    for want in (not was, was):                                   # there and back: as found
                        xy = pg.evaluate(cell, sel); top = pg.evaluate("s => document.querySelector(s).getBoundingClientRect().top", sel)
                        pg.mouse.click(*xy); pg.wait_for_function("w => !!(%s) === w" % state, arg=want); marked()
                        if area:                                                  # (the net worth: no area; at the end of the page, which gets shorter)
                            self.assertAlmostEqual(pg.evaluate("s => document.querySelector(s).getBoundingClientRect().top", sel), top, delta=1)      # the row stays under the pointer
                            pg.wait_for_selector("#bch-svg.hl .bch-area.hl", state="attached")
                        self.assertEqual(pg.evaluate("document.querySelector('#main .wrap.snap').scrollLeft"), left); calm()
                pos = "tr.pos[data-pos='%s']" % role; n_rows = len(pg.query_selector_all("tr.acct"))
                pg.mouse.click(*pg.evaluate(cell, pos)); pg.wait_for_function("r => !S.posOpen[r]", arg=role); marked()
                self.assertLess(len(pg.query_selector_all("tr.acct")), n_rows); calm()                 # its accounts are gone
                pg.mouse.click(*pg.evaluate(cell, pos)); pg.wait_for_function("r => !!S.posOpen[r]", arg=role); marked()
                self.assertEqual(len(pg.query_selector_all("tr.acct")), n_rows); calm()
                by_value(pos, "S.posOpen[%r]" % role)
                seq = pg.evaluate("ROUTE_SEQ"); pg.mouse.dblclick(*pg.evaluate(cell, pos))              # twice: open and closed again, as on the name
                pg.wait_for_function("n => ROUTE_SEQ >= n + 2", arg=seq); self.assertTrue(pg.evaluate("r => !!S.posOpen[r]", role)); self.assertEqual(pg.evaluate("getSelection().toString()"), ""); calm()
                if not pg.query_selector("[data-dep]"):
                    pg.click("tr.pos[data-pos='securities'] td:first-child")
                pg.wait_for_selector("[data-dep]"); dep = pg.eval_on_selector("[data-dep]", "e => e.dataset.dep"); wp0 = bool(pg.query_selector("tr.wpr"))
                by_value("tr.acct[data-id='%s']" % dep, "(S.depOpen || {})[%r]" % dep); self.assertEqual(bool(pg.query_selector("tr.wpr")), wp0)
                pg.mouse.click(*pg.evaluate(cell, "tr.acct[data-id='%s']" % dep)); pg.wait_for_function("d => !!(S.depOpen || {})[d] === %s" % ("false" if wp0 else "true"), arg=dep)
                self.assertEqual(bool(pg.query_selector("tr.wpr")), not wp0); calm()
                pg.mouse.click(*pg.evaluate(cell, "tr.acct[data-id='%s']" % dep)); pg.wait_for_function("d => !!(S.depOpen || {})[d] === %s" % ("true" if wp0 else "false"), arg=dep); calm()
                self.assertTrue(pg.query_selector(".bil-tbl tr.total.fold")); by_value(".bil-tbl tr.total.fold", "S.posOpen._kennzahlen", area=False)
                self.assertFalse(pg.query_selector("#drawer.open")); pg.mouse.move(5, 5)
                pg.evaluate("document.querySelector('#bch').scrollIntoView({block: 'center'})"); pg.wait_for_function("() => { const r = document.querySelector('#bch-hit').getBoundingClientRect(); return r.top > 0 && r.bottom < innerHeight; }")
                # a second click on the name of the account whose history is open closes it
                pg.click("tr.acct td:first-child"); pg.wait_for_selector("#drawer.open"); pg.wait_for_timeout(300)
                pg.click("tr.acct td:first-child"); pg.wait_for_timeout(400); self.assertIsNone(pg.query_selector("#drawer.open"))
                span = pg.evaluate("BCH.i1 - BCH.i0"); bb = pg.query_selector("#bch-hit").bounding_box()
                pg.mouse.move(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
                for _ in range(40):
                    pg.mouse.wheel(-300, 0)
                pg.wait_for_timeout(300)
                self.assertEqual(pg.evaluate("BCH.i0"), 0); self.assertEqual(pg.evaluate("BCH.i1 - BCH.i0"), span)
                pg.mouse.dblclick(bb["x"] + bb["width"] / 2, bb["y"] + 17); pg.wait_for_timeout(300)        # above the areas (a click on one opens it)
                self.assertLessEqual(pg.evaluate("BCH.i1 - BCH.i0"), span // 2 + 1)
                # click on a month heading: chart moved (same span) so that the month lands above the column, column marked
                pg.click("#bch-rb button[data-m='12']"); pg.wait_for_timeout(200)
                for side in (0, 1):         # a visible month on the left and one on the right of the table
                    key = pg.evaluate("""side => { const w = document.querySelector('#main .wrap'), wr = w.getBoundingClientRect(), fw = w.querySelector('thead th').offsetWidth;
                        const vis = [...w.querySelectorAll('thead th[data-key]')].filter(h => { const r = h.getBoundingClientRect(); return r.left >= wr.left + fw - 1 && r.right <= wr.right + 1; });
                        return (side ? vis[vis.length - 2] : vis[1]).dataset.key; }""", side)
                    pg.evaluate("document.querySelector(\"#main .wrap thead th[data-key='%s']\").click()" % key); pg.wait_for_timeout(200)
                    self.assertEqual(pg.evaluate("BCH.i1 - BCH.i0"), span)
                    ok = pg.evaluate("""key => { const i = BCH.d.months.indexOf(key), G = BCH.geo, sr = document.querySelector('#bch-svg').getBoundingClientRect(),
                        r = document.querySelector(`#main .wrap thead th[data-key="${key}"]`).getBoundingClientRect(), step = (G.W - G.P.l - G.P.r) / (BCH.i1 - BCH.i0);
                        return [i >= BCH.i0 && i <= BCH.i1 && (Math.abs(sr.left + G.x(i) - (r.left + r.width / 2)) <= 2 || BCH.i0 === 0 || BCH.i1 === BCH.d.months.length - 1),
                            [i, BCH.i0, BCH.i1, sr.left + G.x(i), r.left + r.width / 2, step]]; }""", key)
                    self.assertTrue(ok[0], (key, ok[1]))
                self.assertTrue(pg.query_selector("#main thead th[data-key='%s'].bch-on" % key)); self.assertFalse(pg.is_visible("#bch-tip"))
                # the small charts keep their length and end with that month; the page does not scroll; the mark goes away again
                self.assertEqual(pg.evaluate("k => Object.keys(LC).filter(id => document.querySelector(`#lc-${id}-svg`)).map(id => LC[id].d.months[LC[id].i1] === k)", key), [True, True, True])
                y0 = pg.evaluate("scrollY"); pg.wait_for_timeout(1400)
                self.assertIsNone(pg.query_selector("#bch-hover .bch-cross")); self.assertIsNone(pg.query_selector("#main thead th.bch-on")); self.assertEqual(pg.evaluate("scrollY"), y0)
                bb = pg.query_selector("#lc-pos-plot").bounding_box(); pg.mouse.click(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2); pg.wait_for_timeout(200)
                self.assertTrue(pg.is_visible("#lc-pos-sel"))          # a click into chart 3 keeps its title (dropdown)
                # equity ratio (alpha) under net worth: a click shows the calculation
                self.assertIsNone(pg.query_selector("#main .bil-tbl tr.ekq"))           # folded by default; the name of net worth opens it
                pg.click("#main .bil-tbl tr.total td:first-child"); pg.wait_for_selector("#main .bil-tbl tr.ekq")
                pg.click("#main .bil-tbl tr.ekq td:first-child"); pg.wait_for_selector("#drawer.open .ekq-tbl")
                self.assertIn("Eigenkapitalquote", pg.inner_text("#drawer")); self.assertIn("Alpha GbR: 40 % von", pg.inner_text("#drawer"))
                pg.click("#drawer .close"); pg.wait_for_timeout(300)
                # a click on a net worth value: aligned as by the month heading, and the net worth dot blinks once
                k = pg.evaluate("Array.from(document.querySelectorAll('#main .bil-tbl tr.total td')).findIndex((td, n) => n > 0 && (() => { const r = td.getBoundingClientRect(), w = document.querySelector('#main .wrap').getBoundingClientRect(); return r.left > w.left + 300 && r.right < w.right - 20; })())")
                pg.evaluate("k => document.querySelectorAll('#main .bil-tbl tr.total td')[k].click()", k); pg.wait_for_timeout(150)
                self.assertTrue(pg.query_selector("#bch-hover .bch-dot.blink")); self.assertTrue(pg.evaluate("""k => { const td = document.querySelectorAll('#main .bil-tbl tr.total td')[k], key = td.closest('table').querySelector('thead tr').children[k].dataset.key,
                    i = BCH.d.months.indexOf(key), G = BCH.geo, sr = document.querySelector('#bch-svg').getBoundingClientRect(), r = td.getBoundingClientRect();
                    return Math.abs(sr.left + G.x(i) - (r.left + r.width / 2)) <= 2 || BCH.i0 === 0 || BCH.i1 === BCH.d.months.length - 1; }""", k))
                pg.wait_for_timeout(1400); self.assertIsNone(pg.query_selector("#bch-hover .bch-dot.blink"))
                self.assertIsNone(pg.query_selector("#bch-svg .bch-today-l"))        # no "heute" label above the chart
                # aligned with the table: each column centre has its point right above it, no value tip, the chart follows the table
                pg.click("#bch-link"); pg.wait_for_selector("#bch.linked"); pg.wait_for_timeout(300)
                off = pg.evaluate("""() => { const svg = document.querySelector('#bch-svg').getBoundingClientRect(), w = document.querySelector('#main .wrap'),
                    th = [...w.querySelectorAll('thead th[data-key]')].find(h => { const r = h.getBoundingClientRect(); return r.left > w.getBoundingClientRect().left + 250 && r.right < w.getBoundingClientRect().right; });
                    const r = th.getBoundingClientRect(), tick = [...document.querySelectorAll('#bch-svg .bch-tick')].map(l => +l.getAttribute('x1') + svg.left);
                    return Math.min(...tick.map(x => Math.abs(x - (r.left + r.width / 2)))); }""")
                self.assertLess(off, 1.5)
                pg.evaluate("document.querySelector('#bch').scrollIntoView({block: 'center'})"); pg.wait_for_timeout(200)      # below the table: in view
                bb = pg.query_selector("#bch-hit").bounding_box(); pg.mouse.move(bb["x"] + bb["width"] / 2, bb["y"] + 60); pg.wait_for_timeout(150)
                self.assertFalse(pg.is_visible("#bch-tip"))
                # swiping and dragging on the chart (also on the axes) scroll the table
                sl = lambda: pg.evaluate("document.querySelector('#main .wrap').scrollLeft")
                pg.evaluate("document.querySelector('#main .wrap').scrollLeft = 0"); pg.wait_for_timeout(300); s0 = sl()
                pg.mouse.move(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] - 8); pg.mouse.wheel(400, 0); pg.wait_for_timeout(600)
                self.assertGreater(sl(), s0); s1 = sl()
                pg.mouse.move(bb["x"] + bb["width"] / 2, bb["y"] + 80); pg.mouse.down(); pg.mouse.move(bb["x"] + bb["width"] / 2 + 250, bb["y"] + 80, steps=6); pg.mouse.up(); pg.wait_for_timeout(600)
                self.assertLess(sl(), s1)
                pg.click("#bch-link"); pg.wait_for_timeout(300); self.assertIsNone(pg.query_selector("#bch.linked"))
                pg.click("#bch-rb button[data-m='0']"); pg.wait_for_timeout(200)
                # waagerecht zur aktuellen Spalte gescrollt (auch in der Jahresansicht)
                self.assertGreater(pg.evaluate("document.querySelector('#main .wrap').scrollLeft"), 0)
                pg.click("#modus-seg button[data-m='years']"); pg.wait_for_timeout(300)
                self.assertIsNotNone(pg.query_selector("#main thead th[data-cur]"))
                if pg.evaluate("S.tab") == "balance": self.assertIsNone(pg.query_selector("#main td.year, #main th.year"))      # only years: none marked as a year
                pg.click("#modus-seg button[data-m='months']"); pg.wait_for_timeout(300)
                # senkrecht: Position je Reiter, nicht vom einen in den anderen uebertragen
                pg.set_viewport_size({"width": 1440, "height": 500}); pg.evaluate("window.scrollTo(0, 300)"); y_bil = pg.evaluate("window.scrollY")
                pg.click("#nav a[href='#help']"); pg.wait_for_timeout(300); self.assertEqual(pg.evaluate("window.scrollY"), 0)
                pg.click("#nav a[href='#balance']"); pg.wait_for_timeout(400); self.assertEqual(pg.evaluate("window.scrollY"), y_bil)
                pg.evaluate("window.scrollTo(0, 0)"); pg.set_viewport_size({"width": 1440, "height": 900})
                # balance sheet, month view: no year columns (they would only repeat December), a line separates the years;
                # switch in the toolbar, not top right
                self.assertEqual(len(pg.query_selector_all("#modus-seg button")), 2)
                self.assertIsNone(pg.query_selector("#main thead th.year")); self.assertTrue(pg.query_selector("#main thead th.ystart")); self.assertIsNone(pg.query_selector("#top-ctl"))
                self.assertIsNone(pg.query_selector("#main .toolbar #planan")); self.assertTrue(pg.query_selector("#main thead th.plan"))   # Bilanz immer mit Plan
                if pg.query_selector("#alle-zeilen"):        # only offered when empty or hidden accounts exist
                    n_rows = len(pg.query_selector_all("tr.acct")); pg.click("#main label:has(#alle-zeilen)"); pg.wait_for_timeout(300)
                    self.assertGreaterEqual(len(pg.query_selector_all("tr.acct")), n_rows)
                    pg.click("#main label:has(#alle-zeilen)"); pg.wait_for_timeout(300)
                pg.click("tr.acct[data-id='%s'] td" % F.uid("priv.depot")); pg.wait_for_selector("#drawer.open #h-grid")
                self.assertIn("Monatsstände", pg.query_selector("#drawer").inner_text())
                pg.click("#drawer details.holdings summary"); self.assertIn("Welt-ETF", pg.query_selector("#drawer details.holdings").inner_text())   # Depotpositionen
                pg.keyboard.press("Escape"); pg.wait_for_selector("#drawer:not(.open)")
                pg.click("tr.acct[data-id='%s'] td" % F.uid("priv.giro")); pg.wait_for_selector("#drawer.open #h-grid")     # zweites Oeffnen
                self.assertIn("Hausbank Giro", pg.query_selector("#drawer").inner_text())
                self.assertTrue(pg.query_selector("#drawer #h-chart svg"))                                  # Verlauf als Grafik
                pg.click("#page-title", position={"x": 5, "y": 5}); pg.wait_for_selector("#drawer:not(.open)")                        # Klick daneben schliesst
                pg.click("tr.acct[data-id='%s'] td" % F.uid("priv.depot")); pg.wait_for_selector("#drawer.open #h-grid")
                pg.fill("#drawer input[data-mk='2026-09']", "77000"); pg.click("#h-save")
                stored(pg, lambda: store.load("state.json")["history"][F.uid("priv.depot")]["2026-09"] == 77000.0)
                if shots: pg.screenshot(path=os.path.join(shots, "ui_verlauf_drawer.png"))
                pg.keyboard.press("Escape")
                # Einrichtung: Bausteine, Positionen-Editor speichern
                pg.click("#nav a[href='#setup']"); pg.wait_for_selector(".setup-list")
                self.assertIn("Bereiche", pg.query_selector("#main").inner_text())
                # the steps: only what is set up once -- no "Kategorisieren" (daily work), no "Abgleich" or "Planung" (defaults);
                # the cash flow positions needed and before the optional booking rules, as in the tabs of Konten & Regeln
                steps = pg.eval_on_selector_all(".setup-list .srow .t", "es => es.map(e => e.firstChild.textContent.trim())")
                self.assertNotIn("Kategorisieren", steps); self.assertNotIn("Abgleich", steps); self.assertNotIn("Planung", steps)
                self.assertLess(steps.index("Bereiche"), steps.index("Konten")); self.assertEqual(steps.index("Buchungsregeln"), steps.index("Cashflow-Positionen") + 1)
                pos_row = ".setup-list .srow:nth-child(%d)" % (steps.index("Cashflow-Positionen") + 1)
                self.assertEqual(pg.inner_text(pos_row + " .pill"), "offen")                       # needed, though Kontor proposes them
                self.assertTrue(pg.evaluate("setupMissing()"))
                # "Übernehmen und weiter" takes them over as they stand and leads to the booking rules; the step is done then
                pg.click(pos_row + " a button"); pg.wait_for_selector("#kp-next")
                self.assertIn("Buchungsregeln", pg.inner_text("#kp-next")); self.assertTrue(pg.evaluate("document.querySelector('#kp-save').disabled"))
                pg.click("#kp-next"); until(pg, "location.hash === '#accounts/rules'")
                until(pg, "positionsConfirmed() && S.CFG.cashflow.positions_confirmed === true")
                self.assertIs(store.load("config.json")["cashflow"]["positions_confirmed"], True)
                self.assertEqual(pg.eval_on_selector_all("#main .tabs button", "bs => bs.map(b => b.textContent.trim())")[:2], ["Bereiche", "Konten"])
                pg.click("#nav a[href='#setup']"); pg.wait_for_selector(".setup-list")
                self.assertEqual(pg.inner_text(pos_row + " .pill"), "eingerichtet")
                # it stays in the menu until you close it yourself; then it can be shown again
                if not pg.evaluate("setupMissing()"):
                    pg.click("#setup-done"); until(pg, "location.hash === '#overview'")
                    until(pg, "document.querySelector('#nav-setup').classList.contains('hidden') && S.CFG.ui.setup_done")
                    pg.goto("http://127.0.0.1:%d/#setup" % port); pg.wait_for_selector("#setup-again"); pg.click("#setup-again"); pg.wait_for_selector("#setup-done")
                    self.assertFalse(pg.evaluate("S.CFG.ui.setup_done"))
                    until(pg, "!document.querySelector('#nav-setup').classList.contains('hidden')")
                else:
                    self.assertTrue(pg.evaluate("document.querySelector('#setup-done').disabled"))
                pg.goto("http://127.0.0.1:%d/#accounts" % port); pg.wait_for_selector("#save-konten")
                for _ in range(2):          # "Verlauf..." laesst sich wiederholt oeffnen
                    pg.click("tr[data-uuid='%s'] .k-hist" % F.uid("priv.depot")); pg.wait_for_selector("#drawer.open #h-grid")
                    pg.keyboard.press("Escape"); pg.wait_for_selector("#drawer:not(.open)")
                # Im Verlauf-Fenster die Quelle wechseln (Umsätze <-> Stände), danach ein anderes Konto oeffnen
                pg.click("tr[data-uuid='%s'] .k-hist" % F.uid("priv.giro")); pg.wait_for_selector("#drawer.open #h-grid")
                pg.click("#drawer .hq-q[data-q='balances']"); pg.wait_for_selector("#drawer.open .hq-q.on[data-q='balances']", timeout=1000)     # sofort
                for _ in range(150):           # CSP verbietet wait_for_function mit Intervall -> selbst abfragen
                    if not pg.evaluate("document.querySelector('#drawer .hq-q').disabled"):
                        break
                    pg.wait_for_timeout(100)
                # erst Vorschau: nichts gespeichert, Tabelle unveraendert, Hinweis + Speichern/Verwerfen
                self.assertIn("Vorschau", pg.query_selector("#hq-pending").inner_text()); self.assertTrue(pg.is_visible("#h-undo"))
                self.assertEqual(pg.eval_on_selector("tr[data-uuid='%s'] .k-verlauf" % F.uid("priv.giro"), "e => e.value"), "transactions")
                self.assertNotEqual((store.load("config.json")["balance"].get("history_source") or {}).get(F.uid("priv.giro") + " | Hausbank Giro"), "balances")
                self.assertEqual(pg.evaluate("getComputedStyle(document.querySelector('#h-grid')).gridTemplateColumns.split(' ').length"), 1)   # Monate untereinander
                pg.click("#h-save")
                until(pg, "document.querySelector(\"tr[data-uuid='%s'] .k-verlauf\").value === 'balances' && document.querySelector('#hq-pending').textContent === ''" % F.uid("priv.giro"))   # nach Speichern zieht die Tabelle mit
                pg.keyboard.press("Escape"); pg.wait_for_selector("#drawer:not(.open)")
                pg.click("tr[data-uuid='%s'] .k-hist" % F.uid("priv.giro")); pg.wait_for_selector("#drawer.open .hq-q.on[data-q='balances']", timeout=10000)   # bleibt beim erneuten Oeffnen
                # Kontostaende: eigener Wert 2026-03 wirkt sofort auf die Monate davor (Vorschau ohne Neubau)
                self.assertFalse(pg.is_disabled("#drawer input[data-mk='2026-03']"))
                before = pg.get_attribute("#drawer input[data-mk='2026-01']", "placeholder")
                pg.fill("#drawer input[data-mk='2026-03']", "1000"); pg.click("#h-save")
                for _ in range(50):
                    if pg.get_attribute("#drawer input[data-mk='2026-01']", "placeholder") != before:
                        break
                    pg.wait_for_timeout(100)
                self.assertNotEqual(pg.get_attribute("#drawer input[data-mk='2026-01']", "placeholder"), before)
                self.assertEqual(pg.input_value("#drawer input[data-mk='2026-03']"), "1.000,00")
                pg.click("#drawer .hq-q[data-q='transactions']"); pg.wait_for_selector("#drawer.open .hq-q.on[data-q='transactions']", timeout=10000)
                for _ in range(100):
                    if pg.is_disabled("#drawer input[data-mk='2026-03']"):
                        break
                    pg.wait_for_timeout(50)
                self.assertTrue(pg.is_disabled("#drawer input[data-mk='2026-03']"))                     # Umsaetze: eigene Werte zaehlen nicht
                self.assertEqual(pg.get_attribute("#drawer input[data-mk='2026-01']", "placeholder"), before)
                pg.keyboard.press("Escape"); pg.wait_for_selector("#drawer:not(.open)")
                pg.click("tr[data-uuid='%s'] .k-hist" % F.uid("priv.tr")); pg.wait_for_selector("#drawer.open #h-grid", timeout=10000)
                self.assertIn("Broker Giro", pg.query_selector("#drawer").inner_text())
                pg.keyboard.press("Escape"); pg.wait_for_selector("#drawer:not(.open)")
                self.assertTrue(pg.query_selector("#k-show-inactive").is_checked())        # ausgeblendete standardmaessig sichtbar
                # keine "auto"-Optionen bei Position und Verlauf; Anzeige "nach Aktivität" / "immer anzeigen" / "ausblenden"
                self.assertEqual(pg.evaluate("document.querySelectorAll('.k-rolle option[value=\"\"], .k-verlauf option[value=\"\"]').length"), 0)
                self.assertEqual(pg.evaluate("[...document.querySelector('.k-show').options].map(o => o.text)"), ["nach Aktivität", "immer anzeigen", "ausblenden"])
                row = "tr[data-uuid='%s']" % F.uid("priv.giro")
                pg.select_option(row + " .k-show", "hide"); self.assertIn("inactive", pg.get_attribute(row, "class"))   # sofort grau
                self.assertTrue(pg.is_visible(row + " .k-vis"))
                pg.select_option(row + " .k-show", ""); self.assertNotIn("inactive", pg.get_attribute(row, "class") or "")
                # Vorschlag in der Liste gekennzeichnet; gestrichelt nur, solange ein neues Konto ihn traegt (auch nach Zurueckwechseln)
                self.assertIn("(Vorschlag)", pg.eval_on_selector(row + " .k-rolle", "e => e.options[e.selectedIndex].text"))
                neu_row = "tr.new[data-uuid]"
                if pg.query_selector(neu_row):
                    sel = neu_row + " .k-rolle"; vor = pg.get_attribute(sel, "data-vor")
                    self.assertIn("proposal", pg.get_attribute(sel, "class"))
                    pg.select_option(sel, "other" if vor != "other" else "term_investments"); self.assertNotIn("proposal", pg.get_attribute(sel, "class"))
                    pg.select_option(sel, vor); self.assertIn("proposal", pg.get_attribute(sel, "class"))
                # Konten nach Bereichen gruppiert, in der Reihenfolge der Bereiche
                groups = pg.evaluate("[...document.querySelectorAll('.acct-table tr.bgroup td')].map(t => t.textContent)")
                self.assertEqual(groups[:3], ["Privat", "Alpha GbR", "Beta GbR"])
                # Auswahlfelder gleich breit -> "Verlauf…" steht sauber untereinander
                xs = pg.evaluate("[...document.querySelectorAll('.acct-table .k-hist')].map(b => Math.round(b.getBoundingClientRect().left))")
                self.assertEqual(len(set(xs)), 1, xs)
                for _ in range(40):                                                       # the side panel closed: the page has its width back
                    if pg.evaluate("getComputedStyle(document.querySelector('main')).marginRight") == "0px":
                        break
                    pg.wait_for_timeout(50)
                pg.wait_for_timeout(100)
                self.assertLessEqual(pg.evaluate("document.querySelector('.acct-table').scrollWidth"), pg.evaluate("document.querySelector('#main').clientWidth"))   # passt in die Breite
                pg.select_option("tr[data-uuid='%s'] .k-rolle" % F.uid("priv.immo"), "real_estate")
                self.assertIsNone(pg.query_selector("#k-neu"))                                          # kein "Bericht aktualisieren" im Einrichtungsschritt
                pg.click("#save-konten"); pg.wait_for_selector("#findings-k2 .ok", timeout=20000)
                stored(pg, lambda: store.load("config.json")["balance"]["roles"][F.uid("priv.immo") + " | Immobilie Lindenstraße"] == "real_estate")
                self.assertTrue(pg.evaluate("document.querySelector('#bereich-seg').classList.contains('hidden')"))   # Bereichsleiste nur in den Auswertungen
                self.assertIn("Gespeichert", pg.query_selector("#findings-k2").inner_text())
                bil = store.load("config.json")["balance"]
                self.assertEqual(bil["roles"][F.uid("priv.immo") + " | Immobilie Lindenstraße"], "real_estate")
                self.assertEqual(bil["accounts_mapping"][F.uid("priv.giro") + " | Hausbank Giro"]["position"], "cash")    # fest gespeichert
                self.assertTrue(all(v in ("transactions", "balances") for v in bil["history_source"].values()) and len(bil["history_source"]) >= 10)
                if shots: pg.screenshot(path=os.path.join(shots, "ui_einrichtung_konten.png"), full_page=True)
                # Immobilien: Objekt + Kalkulation anlegen, Ergebnis, speichern, Jahrestabelle
                pg.goto("http://127.0.0.1:%d/#properties" % port); pg.wait_for_selector("#im-new")
                pg.once("dialog", lambda d: d.accept("Parkweg")); pg.click("#im-new"); pg.wait_for_selector("#im-kalk-new")
                pg.once("dialog", lambda d: d.accept("Basis")); pg.click("#im-kalk-new"); pg.wait_for_selector("#im-calc")
                pg.fill("input[data-p='purchase_price']", "1500000"); pg.fill("input[data-p='rent.net_rent_month']", "9000")
                pg.click("#im-loan-add"); pg.wait_for_selector(".loan-box")
                pg.fill(".loan-box input[data-p='loans.0.amount']", "1200000"); pg.fill(".loan-box input[data-p='loans.0.annuity_month']", "6000")
                pg.click("#im-calc")
                until(pg, "(document.querySelector('#im-result') || {}).innerText?.includes('Kaufpreisfaktor')")
                pg.click("#im-kalk-save")
                for _ in range(60):                                                                       # saved (a slow machine: not after a fixed time)
                    cfg_im = store.load("config.json").get("real_estate") or []
                    if cfg_im and cfg_im[0].get("calcs") and "purchase_price" in (cfg_im[0]["calcs"][0].get("inputs") or {}):
                        break
                    pg.wait_for_timeout(250)
                self.assertEqual(cfg_im[0]["calcs"][0]["inputs"]["purchase_price"], 1500000)
                self.assertEqual(cfg_im[0]["calcs"][0]["inputs"]["loans"][0]["amount"], 1200000)
                if shots: pg.screenshot(path=os.path.join(shots, "ui_immobilie.png"), full_page=True)
                pg.click(".tabs button[data-t='years']"); pg.wait_for_timeout(500)
                self.assertIn("Restschuld", pg.query_selector("#main").inner_text())
                pg.click(".tabs button[data-t='documents']"); pg.wait_for_timeout(300)
                self.assertIn("Dokumente", pg.query_selector("#main").inner_text())
                pg.click("#nav a[href='#properties']"); pg.wait_for_selector(".card[data-im]")
                if shots: pg.screenshot(path=os.path.join(shots, "ui_immobilien.png"), full_page=True)
                # Zuordnen: Kontor traegt die Kategorie in MoneyMoney ein (kein Schalter) -> Gruppe verschwindet
                import mm_categories
                MockBridge.extra_cats = [("Haushalt", 0, True, {}), ("Werkzeug", 1, False, {})]
                app.categories_raw = mm_categories.with_paths(MockBridge().export_categories())
                pg.click("#nav a[href='#categories']"); pg.wait_for_selector(".kz-group")
                self.assertTrue(pg.inner_text("#page-title").startswith("Kategorisieren")); self.assertEqual(pg.get_attribute("#page-title .page-hq", "data-help"), "categories"); self.assertIsNone(pg.query_selector("#kz-mm-on"))
                pg.wait_for_selector(".kz-save:not([disabled])")
                # how sure each suggestion is: the button that takes them all at once takes sure ones only, the filter "Unsicher"
                # never offers it; each group shows its level
                sure = pg.evaluate("() => KZ.open.groups.reduce((n, g) => n + Object.values(g.levels || {}).filter(l => l === 'high').length, 0)")
                self.assertEqual(pg.inner_text("#kz-alle") if sure else None, ("Wahrscheinliche übernehmen (%d)" % sure) if sure else None)
                self.assertIsNone(pg.query_selector("#kz-alle") if not sure else None)
                self.assertEqual(len(pg.query_selector_all(".kz-group .kz-lv")), len(pg.query_selector_all(".kz-group")))
                low = pg.evaluate("() => KZ.open.levels.low")
                pg.click(".kz-lvs button[data-lv='low']")
                until(pg, "KZ.level === 'low' && KZ.open && KZ.open.groups.every(g => g.level === 'low') && document.querySelector('.kz-lvs button.on').dataset.lv === 'low'")
                self.assertIsNone(pg.query_selector("#kz-alle"))
                self.assertEqual(len(pg.query_selector_all(".kz-group")), min(low, 300))
                pg.click(".kz-lvs button[data-lv='']")
                until(pg, "KZ.level === '' && document.querySelector('.kz-lvs button.on').dataset.lv === ''")
                pg.wait_for_selector(".kz-save:not([disabled])")
                n_before = len(pg.query_selector_all(".kz-group"))
                box = pg.query_selector(".kz-group"); box.query_selector(".kz-kat").fill("Haushalt / Werkzeug"); box.query_selector(".kz-save").click()
                until(pg, "document.querySelectorAll('.kz-group').length < %d" % n_before)
                self.assertTrue(any(w[0] == "set" and w[2] == F.uid("cat:Werkzeug") for b in MockBridge.instances for w in b.written))
                if shots: pg.screenshot(path=os.path.join(shots, "ui_zuordnen.png"), full_page=True)
                # Eingetragen: the entry listed; taken back (with the question), it leaves the list
                pg.click("#main .tabs button[data-next='#categories/written']"); pg.wait_for_selector(".kw-table tr[data-id]")
                self.assertTrue(pg.query_selector("#kw-undo").is_disabled())
                n_w = len(pg.query_selector_all(".kw-table tr[data-id]")); first_id = pg.get_attribute(".kw-sel:not([disabled])", "data-id")
                pg.click(".kw-sel:not([disabled])"); self.assertIn("1", pg.inner_text("#kw-undo"))
                pg.once("dialog", lambda d: d.accept()); pg.click("#kw-undo")
                pg.wait_for_selector(".kw-table tr[data-id='%s']" % first_id, state="detached", timeout=15000)
                self.assertEqual(len(pg.query_selector_all(".kw-table tr[data-id]")), n_w - 1)
                self.assertTrue(any(w[0] == "set" and w[2] == F.uid("cat:Unkategorisiert") for b in MockBridge.instances for w in b.written))
                # Konflikte: the tab only while there are; MoneyMoney's kept -- the conflict leaves the list, nothing is written
                self.assertIsNone(pg.query_selector("#main .tabs button[data-next='#categories/conflicts']"))
                ct = next(t for t in app.ledger.txs if t.id > 0 and categorize.mm_of(t))
                with categorize.LOCK:
                    kat = categorize.load(store); categorize.note_conflict(kat, ct.id, "Haushalt / Werkzeug", categorize.mm_of(ct), ct); categorize.save(store, kat)
                app._conflicts_n = None
                n_set = sum(1 for b in MockBridge.instances for w in b.written if w[0] == "set")
                pg.evaluate("location.hash = '#categories/conflicts'"); pg.wait_for_selector(".kc-table tr[data-id='%d']" % ct.id)
                self.assertEqual(pg.inner_text("#main .tabs button[data-next='#categories/conflicts']"), "Konflikte (1)")
                self.assertIn("Haushalt › Werkzeug", pg.inner_text(".kc-table tr[data-id='%d']" % ct.id))
                self.assertTrue(pg.query_selector("#kc-mm").is_disabled() and pg.query_selector("#kc-mine").is_disabled())
                pg.click(".kc-sel"); self.assertIn("1", pg.inner_text("#kc-mm"))
                pg.click("#kc-mm"); pg.wait_for_selector(".kc-table", state="detached", timeout=15000)
                self.assertIn("Keine Konflikte mit MoneyMoney.", pg.inner_text("#main"))
                self.assertEqual(sum(1 for b in MockBridge.instances for w in b.written if w[0] == "set"), n_set)
                self.assertEqual(categorize.load(store)["conflicts"], {})
                self.assertTrue(pg.query_selector("#main .tabs-aside[href='#accounts/positions']"))          # where categories count: one click away
                pg.click("#main .tabs button[data-next='#categories/rules']"); pg.wait_for_selector("#main .note")
                self.assertIn("Regeln", pg.query_selector("#main").inner_text())
                if shots: pg.screenshot(path=os.path.join(shots, "ui_kategorien.png"), full_page=True)
                # Planung: Ereignis anlegen -- erst wenn die Neuberechnung nach dem Zuordnen fertig und geladen ist (sonst baut
                # das Nachladen die Seite waehrend der Eingabe neu auf)
                quiet(pg)                           # asks for the status itself instead of waiting for the next poll (every 30 s)
                pg.click("#nav a[href='#planning']"); pg.wait_for_selector(".ev-row")
                row = pg.query_selector_all(".ev-row")[-1]
                row.query_selector(".ev-text").fill("Rückzahlung"); row.query_selector(".ev-betrag").fill("50000")
                row.query_selector(".ev-von").select_option(F.uid("priv.depot") + " | Depot"); row.query_selector(".ev-nach").select_option(F.uid("priv.darl") + " | Darlehen Lindenstraße")
                row.query_selector(".ev-save").click()
                until(pg, "[...document.querySelectorAll('.ev-row')].some(r => r.querySelector('.ev-del') && r.querySelector('.ev-text').value === 'Rückzahlung')")
                if shots: pg.screenshot(path=os.path.join(shots, "ui_planung_ereignisse.png"), full_page=True)
                # Jahresmodus
                pg.click("#nav a[href='#cashflow']"); pg.wait_for_timeout(300)
                pg.click("#modus-seg button[data-m='years']"); pg.wait_for_timeout(400)
                self.assertIn("2026", pg.query_selector("#main thead").inner_text())
                if shots: pg.screenshot(path=os.path.join(shots, "ui_kapitalfluss_jahre.png"))
                pg.click("#modus-seg button[data-m='months']"); pg.wait_for_timeout(200)
                # Planung: the loan plan by the loans' names (their rows are grouped by kind)
                pg.click("#nav a[href='#planning']"); pg.wait_for_selector(".edit")
                loans = pg.eval_on_selector_all("tr[data-loan]", "e => e.map(x => x.dataset.loan)")
                self.assertIn("Darlehen Lindenstraße", loans); self.assertFalse({"Tilgung", "Zinsen", "Darlehensaufnahme"} & set(loans))
                # Planung: Methode setzen
                pg.click("#nav a[href='#planning']"); pg.wait_for_selector(".edit")
                first = pg.query_selector(".edit"); first.query_selector(".meth").select_option("fix"); first.query_selector(".amount").fill("1234"); first.query_selector(".save").click()
                until(pg, "document.querySelector('#main').innerText.includes('1.234,00')")
                # Umsaetze: Zeile oeffnen -> Drawer
                pg.click("#nav a[href='#transactions']"); pg.wait_for_selector("#ums-table tbody tr")
                pg.click("#ums-table tbody tr td:nth-child(4)"); pg.wait_for_selector("#drawer.open"); pg.wait_for_timeout(400)
                self.assertIn("Belege", pg.query_selector("#drawer").inner_text())
                if shots: pg.screenshot(path=os.path.join(shots, "ui_umsaetze_drawer.png"))
                pg.keyboard.press("Escape")
                # Regeln speichern (unveraendert) -> Befunde ok
                pg.evaluate("location.hash = '#accounts/rules'"); pg.wait_for_selector("#save-rules")
                auto = pg.evaluate("S.CFG.dry_run === false"); self.assertEqual(pg.is_checked("#auto-book"), auto)      # the setting as a switch at the top
                # what a rule would book: a click on "… offen" lists it in the side panel, with the way to the approval
                if pg.query_selector("#loans .item"):
                    pg.evaluate("""() => rulesPreviewShow(document.querySelector('#main'), {preview: [{kind: 'loans', i: 0, bookings: 2, items: [
                        {date: '2026-03-31', account: 'X / Darlehen', amount: -100, purpose: 'Tilgung', older: false}, {date: '2026-04-30', account: 'X / Darlehen', amount: -100, purpose: 'Tilgung', older: true}]}]})""")
                    pg.click(".pv-open"); pg.wait_for_selector("#drawer.open #pv-go")
                    self.assertEqual(len(pg.query_selector_all("#drawer tbody tr")), 2); self.assertIn("2 Buchungen", pg.inner_text("#drawer .note"))
                    pg.click("#pv-go"); pg.wait_for_selector(".mode-chip"); self.assertEqual(pg.evaluate("location.hash"), "#bookings")
                    pg.evaluate("location.hash = '#accounts/rules'"); pg.wait_for_selector("#save-rules")
                self.assertIn("Kontor bucht" if auto else "Freigabe", pg.inner_text(".set-row"))
                pg.click("#nav a[href='#bookings']"); pg.wait_for_selector(".mode-chip"); self.assertIn("Vollautomatisch" if auto else "Mit Freigabe", pg.inner_text(".mode-chip"))
                cells = pg.evaluate("""[...document.querySelectorAll('#main table.plain')].flatMap(tb => { const i = [...tb.querySelectorAll('thead th')].findIndex(th => th.textContent.trim() === 'Konto');
                    return i < 0 ? [] : [...tb.querySelectorAll('tbody tr')].map(r => r.cells[i]).filter(Boolean).map(c => [c.firstChild && c.firstChild.textContent, (c.querySelector('.small.muted') || {}).textContent || '']); })""")
                self.assertTrue(cells and all(a in ("Privat", "Alpha GbR", "Beta GbR") for _, a in cells[:5]), cells[:5])      # each account with its area below it
                self.assertIsNone(pg.query_selector("#run-dry"))              # checked at every sync, no button of its own
                # the approval list with your selection: left out, recalculated (adjusted), new, not needed any more
                rows = pg.evaluate("""() => { const sv = {...BOOK}, A = 'a|#kontor-wert-20260131-1', B = 'a|#kontor-wert-20260228-1', C = 'a|#kontor-wert-20260331-1', D = 'a|#kontor-wert-20260430-1';
                    Object.assign(BOOK, {off: new Set([A]), edits: {}, calc: [{key: B, amount: 150}, {key: C, amount: 5}], waits: new Set(), extra: {}});
                    BOOK.extra[C] = {key: C, amount: 5};
                    const r = bkRows({proposals: [{key: A, amount: 50}, {key: B, amount: 100}, {key: D, amount: 7}]});
                    Object.assign(BOOK, sv); return r.map(x => [x.k.slice(-10), x.off, x.gone, x.b, x.adjusted, x.new]); }""")
                self.assertEqual(rows, [["20260131-1", True, False, 50, False, False], ["20260228-1", False, False, 150, True, False],
                                        ["20260430-1", False, True, 7, False, False], ["20260331-1", False, False, 5, False, True]])
                # ... as the table shows it: a loan's interest after a repayment you left out waits (it comes back with it), what
                # the recalculation adds is new
                pills = pg.evaluate("""() => { const sv = {...BOOK}, R = 'aaaaaaaa-1|#kontor-tx-1', Z = 'aaaaaaaa-1|#kontor-zins-2026-10', W = 'bbbbbbbb-2|#kontor-wert-1';
                    const P = (k, kind) => ({key: k, kind, date: '2026-10-01', amount: 5, text: 't', account: 'X', account_name: 'X'});
                    try { Object.assign(BOOK, {time: 'T-wait', off: new Set([R]), edits: {}, calc: [{key: W, amount: 5}], waits: new Set([Z]), extra: {[W]: P(W, 'value')}});
                      const d = document.createElement('div'); d.innerHTML = vBuchungen({last_run: {time: 'T-wait', dry_run: true, proposals: [P(R, 'repayment'), P(Z, 'interest')]}, history_source: [], created_at: [], not_book: []});
                      return [...d.querySelectorAll('tbody tr[data-key]')].map(r => [r.dataset.key, [...r.querySelectorAll('.pill')].map(p => p.textContent)]); } finally { Object.assign(BOOK, sv); } }""")
                self.assertEqual(pills, [["aaaaaaaa-1|#kontor-tx-1", []], ["aaaaaaaa-1|#kontor-zins-2026-10", ["wartet"]], ["bbbbbbbb-2|#kontor-wert-1", ["neu"]]])
                # a new list: what carries a note (a counterpart entered by hand?) starts not chosen -- ticked by you
                ini = pg.evaluate("""() => { const sv = {...BOOK}; try { const h = vBuchungen({last_run: {time: 'T-note', dry_run: true, proposals: [
                      {key: 'aaaaaaaa-1|#kontor-gk-1', kind: 'mirror', date: '2026-10-01', amount: 5, text: 'x', note: 'Prüfen: …', pair: 'bbbbbbbb-2|#kontor-gk-2'},
                      {key: 'bbbbbbbb-2|#kontor-gk-2', kind: 'mirror', date: '2026-10-02', amount: -5, text: 'y', note: 'Prüfen: …', pair: 'aaaaaaaa-1|#kontor-gk-1'},
                      {key: 'cccccccc-3|#kontor-gk-3', kind: 'mirror', date: '2026-10-03', amount: 7, text: 'z'}]}, history_source: [], created_at: [], not_book: []});
                    return [[...BOOK.off].sort(), BOOK.needCalc, (h.match(/bk-note/g) || []).length]; } finally { Object.assign(BOOK, sv); } }""")
                self.assertEqual(ini, [["aaaaaaaa-1|#kontor-gk-1", "bbbbbbbb-2|#kontor-gk-2"], True, 2])
                # discarding one half: both at once (one question naming both sides); without the other half in the list: one
                sent = pg.evaluate("""async () => { const a0 = api, c0 = window.confirm, out = []; let asked = '';
                    window.confirm = q => { asked = q; return true; };
                    const P = (k, d, n, pair) => ({key: k, kind: 'mirror', date: d, amount: n, text: 't', account: 'X', account_name: 'X', note: 'Prüfen', pair});
                    const fake = {last_run: {time: 'T-pair', dry_run: true, proposals: [P('aaaaaaaa-1|#kontor-gk-1', '2026-10-01', 5, 'bbbbbbbb-2|#kontor-gk-2'),
                      P('bbbbbbbb-2|#kontor-gk-2', '2026-10-03', -5, 'aaaaaaaa-1|#kontor-gk-1'), P('cccccccc-3|#kontor-gk-3', '2026-10-05', 7, 'dddddddd-4|#kontor-gk-4')]}, history_source: [], created_at: [], not_book: []};
                    api = async (path, body) => { if (path === '/api/runs') return fake; if (path === '/api/bookings/reject') { out.push([asked, body.keys]); return {ok: true}; } if (path === '/api/bookings/plan') return {proposals: []}; return a0(path, body); };
                    try { if (location.hash !== '#bookings') go('#bookings'); await new Promise(r => setTimeout(r, 300)); await route(); await new Promise(r => setTimeout(r, 300));
                      document.querySelector('tr[data-key="aaaaaaaa-1|#kontor-gk-1"] .bk-rej').click(); await new Promise(r => setTimeout(r, 400));
                      document.querySelector('tr[data-key="cccccccc-3|#kontor-gk-3"] .bk-rej').click(); await new Promise(r => setTimeout(r, 400));
                      return out; } finally { api = a0; window.confirm = c0; } }""")
                self.assertEqual([k for _, k in sent], [["aaaaaaaa-1|#kontor-gk-1", "bbbbbbbb-2|#kontor-gk-2"], ["cccccccc-3|#kontor-gk-3"]])
                self.assertIn("Beide Seiten", sent[0][0]); self.assertNotIn("Beide Seiten", sent[1][0])
                # none chosen (also what a recalculation had added): nothing to work out, no new booking chosen by itself
                none = pg.evaluate("""async () => { const sv = {...BOOK}, r0 = route, a0 = api; let asked = 0;
                    route = () => {}; api = async () => { asked++; return {proposals: [{key: 'x', amount: 1}]}; };
                    Object.assign(BOOK, {runs: {last_run: {dry_run: true, proposals: [{key: 'a', amount: 1}, {key: 'b', amount: 2}]}}, off: new Set(['a', 'b', 'c']), extra: {c: {key: 'c', amount: 3}}, calc: [{key: 'c', amount: 3}], edits: {}});
                    try { await bkRecalc(); return [asked, BOOK.calc, Object.keys(BOOK.extra), bkRows(BOOK.runs.last_run).filter(x => !x.off).length]; }
                    finally { route = r0; api = a0; Object.assign(BOOK, sv); } }""")
                self.assertEqual(none, [0, None, [], 0])
                # folded sections stay open when the page is drawn again (e.g. "Not booked" while booking several again); no
                # explanations the button at the top already gives on hover
                pg.click("details[data-keep='bk-hist'] summary"); pg.evaluate("routeKeeping(\"details[data-keep='bk-hist']\")"); pg.wait_for_timeout(500)
                self.assertTrue(pg.evaluate("document.querySelector(\"details[data-keep='bk-hist']\").open"))
                self.assertNotIn("Buchungsregeln bearbeiten", pg.inner_text("#main")); self.assertNotIn("bei jedem Abgleich", pg.inner_text("#main"))
                n_wait = pg.evaluate("((S.STATUS.last_run || {}).dry_run && (S.STATUS.last_run.proposals || []).length) || 0")
                self.assertEqual(pg.evaluate("(document.querySelector('#nav a[href=\"#bookings\"] .nbadge') || {}).textContent || ''"), str(n_wait) if n_wait else "")
                pg.evaluate("window.__st = S.STATUS; S.STATUS = Object.assign({}, S.STATUS, {last_run: {dry_run: true, time: 'x', proposals: [{}, {}, {}]}, update: {newer: true, available: '9.9.9'}}); statusMini()")
                self.assertEqual(pg.inner_text("#nav a[href='#bookings'] .nbadge"), "3"); self.assertTrue(pg.query_selector("#nav a[href='#settings'] .nbadge"))
                pg.evaluate("S.STATUS = Object.assign({}, S.STATUS, {last_run: {dry_run: true, time: 'x', proposals: Array(250).fill({})}}); statusMini()")
                self.assertEqual(pg.inner_text("#nav a[href='#bookings'] .nbadge"), "99+")
                self.assertNotIn("Freigabe", pg.inner_text("#status-mini")); self.assertIsNone(pg.query_selector("#nav a[href='#bookings'] .alpha-tag"))
                pg.evaluate("S.STATUS = window.__st; statusMini()")
                pg.click(".mode-chip"); pg.wait_for_selector("#save-rules")
                # companies come from the areas: one card each with its share, the participation chosen, target/actual live
                self.assertEqual(pg.eval_on_selector_all(".co-card h3", "e => e.map(x => x.textContent)"), ["Alpha GbR", "Beta GbR"])
                self.assertIn("40", pg.inner_text(".co-card .co-head"))
                self.assertEqual(pg.eval_on_selector(".co-card .c-bet", "e => e.value").split(" | ")[0], F.uid("priv.bet.ga"))
                until(pg, "!!(document.querySelector('.co-card [data-pv=\"b\"]') || {}).textContent?.includes('Soll')", 8)      # (a string polled by Playwright breaks on the page's rules: until asks from here)
                self.assertGreaterEqual(len(pg.query_selector_all(".co-card .hq")), 6); self.assertGreaterEqual(len(pg.query_selector_all("#loans .hq")), 15)
                self.assertTrue(pg.is_disabled("#save-rules"))
                # participation account: only offline accounts with the position "Beteiligungen", nothing chosen in advance
                opts = pg.eval_on_selector_all(".co-card:first-child .c-bet option", "e => e.map(o => o.textContent)")
                self.assertEqual(opts[1:], ["Beteiligung an Alpha GbR", "Beteiligung an Beta GbR"])
                card = """n => { const d = document.createElement('div'); d.innerHTML = companyCard({id: 'x', name: n, share: 0.5}, {}); return [d.querySelector('.c-bet').value, d.querySelector('.c-rmode').value, !!d.querySelector('details')]; }"""
                self.assertEqual(pg.evaluate(card, "Beta GbR"), ["", "date", False])          # no preselection, from a day (today), nothing folded
                # an incomplete counter account is not saved
                # account mirrors: a section of their own (no company needed); an incomplete one is not saved
                self.assertIsNone(pg.query_selector(".co-card .gk-row")); self.assertIsNone(pg.query_selector(".co-card .opt"))
                pg.click("#add-mirror"); pg.select_option("#mirrors .gk-row .g-a", index=1); pg.click("#save-rules")
                pg.wait_for_selector("#mirrors .gk-row.invalid"); self.assertEqual(store.load("config.json").get("account_mirrors") or [], [])
                self.assertTrue(pg.query_selector("#mirrors .gk-row .c-rmode"))                    # its own "Buchen ab"
                pick = """([sel, txt]) => { const s = document.querySelector(sel), o = [...s.options].find(o => o.textContent.includes(txt)); s.value = o.value; s.dispatchEvent(new Event('change', {bubbles: true})); }"""
                # an account in two steps: the area, then its accounts (only those)
                self.assertEqual(pg.eval_on_selector_all("#mirrors .gk-row .acct-pick:first-child .ap-area option", "e => e.map(o => o.textContent)")[:3], ["Privat", "Alpha GbR", "Beta GbR"])
                # accounts of the same name name their company: in the menu and as the chosen entry
                pg.evaluate(pick, ["#mirrors .gk-row .acct-pick:first-child .ap-area", "Alpha GbR"])
                self.assertEqual(pg.eval_on_selector("#mirrors .gk-row .g-a", "e => e.value"), "")          # another area: nothing chosen
                opts = pg.eval_on_selector_all("#mirrors .gk-row .g-a option", "e => e.map(o => o.textContent)")
                self.assertIn("Kapitalkonto A", opts); self.assertFalse([o for o in opts if " · " in o], opts); self.assertNotIn("Immobilie Lindenstraße", opts)   # the area is chosen: its name not repeated
                pg.evaluate(pick, ["#mirrors .gk-row .acct-pick:first-child .ap-area", "Beta GbR"])
                self.assertIn("Kapitalkonto A", pg.eval_on_selector_all("#mirrors .gk-row .g-a option", "e => e.map(o => o.textContent)"))
                pg.evaluate(pick, ["#mirrors .gk-row .acct-pick:first-child .ap-area", "Privat"])
                opts = pg.eval_on_selector_all("#mirrors .gk-row .g-a option", "e => e.map(o => o.textContent)")
                self.assertIn("Immobilie Lindenstraße", opts); self.assertFalse([o for o in opts if " · " in o], opts)
                pg.evaluate(pick, ["#mirrors .gk-row .g-a", "Immobilie Lindenstraße"]); pg.evaluate(pick, ["#mirrors .gk-row .g-b", "Immobilie Lindenstraße"])
                pg.click("#save-rules")                                                            # the same account twice: said so, not saved
                pg.wait_for_selector("#mirrors .gk-row.invalid"); until(pg, "document.querySelector('#toast').textContent.includes('dasselbe Konto')")
                self.assertEqual(store.load("config.json").get("account_mirrors") or [], [])
                # two accounts, no company involved: saved as a rule of its own, with what it would book
                pg.evaluate(pick, ["#mirrors .gk-row .gk-arrow + .acct-pick .ap-area", "Alpha GbR"]); pg.evaluate(pick, ["#mirrors .gk-row .g-b", "Kapitalkonto B"])
                pg.select_option("#mirrors .gk-row .c-rmode", "all")                                 # (the test's day is fixed: "today" here would be in its future)
                self.assertTrue(pg.is_hidden("#mirrors .gk-row .c-ab"))
                until(pg, "document.querySelector('#mirrors .gk-row .pv').innerText.trim() !== ''")         # what it would book
                pg.click("#save-rules")
                ms = stored(pg, lambda: store.load("config.json")["account_mirrors"])
                self.assertEqual([(m["a"].split(" | ")[0], m["b"].split(" | ")[0], m["from_date"], "area" in m) for m in ms],
                                 [(F.uid("priv.immo"), F.uid("ga.kap.b"), "all", False)])
                pg.click("#mirrors .gk-row .gk-del")
                pg.fill(".co-card .c-sw", "1")
                pg.keyboard.press("Meta+s")                                     # ⌘S saves
                stored(pg, lambda: store.load("config.json")["companies"][0]["threshold"] == 1 and store.load("config.json")["account_mirrors"] == [])   # the mirror removed again
                until(pg, "document.querySelector('#save-rules').disabled && document.querySelector('#findings').innerText.includes('Gespeichert')")
                # Sync: online or offline per account as a menu; offline accounts recognised as "Offline-Konto"
                self.assertFalse(pg.evaluate("DIRTY.on"))
                pg.evaluate("location.hash = '#accounts'"); pg.wait_for_selector(".ab-sel")          # leaving after ⌘S: no question (a late change event does not count)
                sel = "tr[data-uuid='%s'] .ab-sel" % F.uid("priv.bet.ga")
                self.assertEqual(pg.eval_on_selector(sel, "e => e.value"), "offline")
                self.assertEqual(pg.eval_on_selector(sel, "e => e.title"), "Offline-Konto")                       # why: as recognised (an offline account: no refresh)
                pg.select_option(sel, "online")                                                                     # saved at once ...
                stored(pg, lambda: F.uid("priv.bet.ga") in " ".join(store.load("config.json")["fetch"]["online"]))
                self.assertFalse(pg.evaluate("DIRTY.on"))                                                          # ... so no unsaved change
                pg.wait_for_selector(sel); pg.select_option(sel, "offline")
                stored(pg, lambda: F.uid("priv.bet.ga") not in " ".join(store.load("config.json")["fetch"]["online"]))
                # ⌘L locks
                pg.keyboard.press("Meta+l"); pg.wait_for_selector("#login:not(.hidden)")
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.click("#login-btn"); wait_shell(pg)
                # mobil
                pg.set_viewport_size({"width": 390, "height": 844}); pg.click("#menu-btn"); pg.click("#nav a[href='#overview']"); pg.wait_for_timeout(600)
                if shots: pg.screenshot(path=os.path.join(shots, "ui_mobile.png"), full_page=True)
                pg.click("#menu-btn"); pg.click("#lock-btn"); pg.wait_for_selector("#login:not(.hidden)")
                # Offline-Ansicht: Service Worker speichert Oberflaeche und Daten; ohne Dienst oeffnet das Passwort die Kopie (nur lesen)
                pg.set_viewport_size({"width": 1440, "height": 900})
                self.assertFalse(pg.evaluate("navigator.serviceWorker.getRegistrations().then(r => r.length)"))   # none on the Mac itself
                pg.evaluate("localStorage.setItem('kontor.testRemote', '1')"); pg.reload(); pg.wait_for_selector("#login-pw")   # act like the iPhone
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.click("#login-btn"); wait_shell(pg)
                until(pg, "!!(navigator.serviceWorker && navigator.serviceWorker.controller !== null)", 15)
                pg.reload(); pg.wait_for_selector(".ov-grid")           # jetzt laufen alle Abrufe durch den Service Worker
                pg.wait_for_function("caches.open('kontor-data-enc').then(c => c.keys()).then(k => k.some(r => r.url.endsWith('/api/offline/verifier')) && k.some(r => r.url.endsWith('/api/dataset')))", timeout=15000)
                # the stored copy is encrypted (key pair of the device, the private key only with the password): no plain text in it
                raw = pg.evaluate("caches.open('kontor-data-enc').then(c => c.match(location.origin + '/api/dataset')).then(r => r.arrayBuffer()).then(b => new TextDecoder('latin1').decode(b))")
                self.assertNotIn("Hausbank", raw); self.assertNotIn("net_worth", raw); self.assertGreater(len(raw), 1000)
                self.assertFalse(pg.evaluate("caches.has('kontor-data')"))                        # never a plain copy
                pg.goto("http://127.0.0.1:%d/#settings/access" % port); pg.wait_for_selector("#sw-state")
                self.assertIn("aktiv", pg.query_selector("#sw-state").inner_text())
                pg.click("#nav a[href='#overview']"); pg.wait_for_selector(".ov-grid")
                srv.shutdown(); srv.server_close(); stopped = True
                pg.reload(); pg.wait_for_selector("#login:not(.hidden)")
                self.assertIn("nicht erreichbar", pg.query_selector("#login-text").inner_text())
                pg.fill("#login-pw", "falsches-passwort"); pg.click("#login-btn")
                until(pg, "document.querySelector('#login-err').textContent.includes('falsch')")
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.click("#login-btn"); pg.wait_for_selector("#shell:not(.hidden)", timeout=20000)
                pg.wait_for_selector(".ov-grid")
                self.assertIn("Offline-Ansicht", pg.query_selector("#banner").inner_text())
                self.assertIn("nettovermögen", pg.query_selector("#main").inner_text().lower())
                msg = pg.evaluate("api('/api/plan', {area: 'x'}).then(() => 'ok').catch(e => e.message)")
                self.assertIn("Offline", msg)
                pg.click("#nav a[href='#balance']"); pg.wait_for_selector("tr.pos")
                self.assertIn("Bankguthaben", pg.query_selector("#main").inner_text())
                # eine Tabelle: Positionen zugeklappt, aufklappbar; Plan-Spalten rechts in derselben Tabelle
                self.assertEqual(len(pg.query_selector_all("#main table")), 1); self.assertIsNone(pg.query_selector("tr.acct"))
                self.assertTrue(pg.query_selector("#main thead th.plan")); self.assertNotIn("Fortschreibung", pg.query_selector("#main").inner_text())
                # waagerecht zur aktuellen Spalte gescrollt (auch in der Jahresansicht)
                self.assertGreater(pg.evaluate("document.querySelector('#main .wrap').scrollLeft"), 0)
                pg.dispatch_event("tr.pos[data-pos='cash'] td:first-child", "click"); pg.wait_for_selector("tr.acct")      # (a Playwright click would first scroll the sticky name column into view)
                pg.click("#pos-all"); pg.wait_for_timeout(300)
                self.assertGreater(pg.evaluate("document.querySelector('#main .wrap').scrollLeft"), 0, "after opening rows")
                pg.click("#modus-seg button[data-m='years']"); pg.wait_for_timeout(300)
                self.assertIsNotNone(pg.query_selector("#main thead th[data-cur]"))
                pg.click("#modus-seg button[data-m='months']"); pg.wait_for_timeout(300)
                # senkrecht: Position je Reiter, nicht vom einen in den anderen uebertragen
                pg.set_viewport_size({"width": 1440, "height": 500}); pg.evaluate("window.scrollTo(0, 300)"); y_bil = pg.evaluate("window.scrollY")
                pg.click("#nav a[href='#help']"); pg.wait_for_timeout(300); self.assertEqual(pg.evaluate("window.scrollY"), 0)
                pg.click("#nav a[href='#balance']"); pg.wait_for_timeout(400); self.assertEqual(pg.evaluate("window.scrollY"), y_bil)
                pg.evaluate("window.scrollTo(0, 0)"); pg.set_viewport_size({"width": 1440, "height": 900})
                if shots: pg.screenshot(path=os.path.join(shots, "ui_offline.png"), full_page=True)
                # Am Mac selbst gibt es keine Offline-Ansicht: Dienst weg -> Hinweis und neuer Versuch
                pg.evaluate("localStorage.removeItem('kontor.testRemote')")
                pg.reload(); pg.wait_for_selector("#login:not(.hidden)")
                until(pg, "document.querySelector('#login-err').textContent.includes('Dienst')")
                self.assertEqual(errors, [])
                b.close()
        finally:
            if not stopped:
                srv.shutdown(); srv.server_close()
            shutil.rmtree(d, ignore_errors=True)


class DoubtsBrowserTest(unittest.TestCase):
    """Kategorisieren → Auffällig in the browser: two lines, each category named once with its choice beside it (also on the
    iPhone, nothing cut) -- keeping yours takes a group out, taking Kontor's replaces MoneyMoney's category only after the question,
    "Andere …" opens a third line with a field (made-up shops)."""

    def test_fine_as_is_and_change_after_asking(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-ui-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege")))
        reset_mock(); patch_today()
        odd = []
        for shop in ("Bäckerei Sonnenkorn", "Metzgerei Eiche"):
            for i in range(8):
                MockBridge.state["txs"].append(F.tx("priv.giro", date(2026, 3, 1) + timedelta(days=i), -4.0 - i, shop, "Einkauf", "Lebensmittel"))
            odd.append(F.tx("priv.giro", date(2026, 3, 20), -6.5, shop, "Einkauf", "Wohnen\\Miete"))
            MockBridge.state["txs"].append(odd[-1])
        MockBridge.extra_cats = [("Lebensmittel", 0, False, {})]
        app = App(store, d, bridge_factory=MockBridge)
        app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 900})
                errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto("http://127.0.0.1:%d/" % port)
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn")
                wait_shell(pg)
                pg.goto("http://127.0.0.1:%d/#categories/doubts" % port); pg.wait_for_selector(".kd-group")
                self.assertEqual(len(pg.query_selector_all(".kd-group")), 2)
                self.assertIn("Auffällig (2)", pg.inner_text("#main .tabs"))
                # two lines, each category named once with its choice beside it: yours -- keep --, Kontor's -- take (or another)
                self.assertEqual(pg.inner_text(".kd-group .kd-take"), "Übernehmen")
                self.assertEqual(pg.inner_text(".kd-group .kd-keep"), "Behalten")
                self.assertEqual(pg.get_attribute(".kd-group .kd-take", "aria-label"), "„Lebensmittel“ übernehmen")    # (for VoiceOver: which one)
                self.assertEqual(pg.get_attribute(".kd-group .kd-keep", "aria-label"), "„Wohnen › Miete“ behalten")
                lay = pg.evaluate("""(() => { const g = document.querySelector('.kd-group'), r = [...g.querySelectorAll('.kd-row:not([hidden])')];
                  const box = el => el.getBoundingClientRect(), keep = box(g.querySelector('.kd-keep')), take = box(g.querySelector('.kd-take'));
                  return {lines: r.map(x => x.innerText.replace(/\\s+/g, ' ').trim()), text: g.innerText,
                    keep_in: r[0].contains(g.querySelector('.kd-keep')), take_in: r[1].contains(g.querySelector('.kd-take')),
                    aligned: Math.abs(keep.left - take.left) < 1 && Math.abs(keep.width - take.width) < 1, below: keep.bottom <= take.top,
                    cut: [...g.querySelectorAll('.kd-cmp button, .kd-cmp b')].filter(b => b.scrollWidth > b.clientWidth + 1).map(b => b.textContent)}; })()""")
                self.assertEqual(len(lay["lines"]), 2)
                self.assertTrue(lay["lines"][0].startswith("Deine Kategorie Wohnen › Miete"), lay["lines"])
                self.assertTrue(lay["lines"][1].startswith("Kontors Vorschlag Lebensmittel"), lay["lines"])
                self.assertEqual(lay["text"].count("Wohnen › Miete"), 1, lay["text"])          # not twice (above and in its button)
                self.assertEqual(lay["text"].count("Lebensmittel"), 1, lay["text"])
                self.assertTrue(lay["keep_in"] and lay["take_in"] and lay["below"])
                self.assertTrue(lay["aligned"], lay)                                 # one column: as wide as the wider, one under the other
                self.assertEqual(lay["cut"], [])
                self.assertFalse(pg.is_visible(".kd-group .kd-kat"))                # another one: only on a click, a third line
                pg.click(".kd-group .kd-other"); self.assertTrue(pg.is_visible(".kd-group .kd-kat"))
                self.assertEqual(pg.get_attribute(".kd-group .kd-other", "aria-expanded"), "true")
                self.assertEqual(pg.evaluate("document.querySelector('.kd-group').querySelectorAll('.kd-row:not([hidden])').length"), 3)
                # on the iPhone: the label above, the category beside its choice -- within the screen, nothing cut
                pg.set_viewport_size({"width": 390, "height": 844})
                until(pg, "document.querySelector('.kd-group .kd-keep').getBoundingClientRect().right <= innerWidth")
                narrow = pg.evaluate("""(() => { const g = document.querySelector('.kd-group'), box = el => el.getBoundingClientRect();
                  return {wide: document.documentElement.scrollWidth > innerWidth + 1, out: [...g.querySelectorAll('.kd-cmp button, .kd-cmp input')].filter(b => box(b).right > box(g).right + 1).map(b => b.textContent || b.placeholder),
                    beside: box(g.querySelector('.kd-cat')).top < box(g.querySelector('.kd-keep')).bottom && box(g.querySelector('.kd-cat')).right <= box(g.querySelector('.kd-keep')).left,
                    cut: [...g.querySelectorAll('.kd-cmp button, .kd-cmp .tag')].filter(b => b.scrollWidth > b.clientWidth + 1).map(b => b.textContent)}; })()""")
                self.assertEqual(narrow, {"wide": False, "out": [], "beside": True, "cut": []})
                pg.set_viewport_size({"width": 1440, "height": 900})
                pg.click(".kd-group[data-key*='metzgerei'] .kd-keep")               # yours is right: out of the list, nothing written
                until(pg, "document.querySelectorAll('.kd-group').length === 1")
                self.assertFalse([w for x in MockBridge.instances for w in x.written if w[0] == "set"])
                pg.click(".kd-group .kd-take")                                    # Kontor's: MoneyMoney has a category, asked first
                pg.wait_for_selector(".dlg button[data-v='overwrite']")
                self.assertFalse([w for x in MockBridge.instances for w in x.written if w[0] == "set"])
                pg.click(".dlg button[data-v='overwrite']")
                until(pg, "!document.querySelector('.kd-group')")
                self.assertTrue(any(w[0] == "set" and w[2] == F.uid("cat:Lebensmittel") for x in MockBridge.instances for w in x.written))
                self.assertEqual(errors, [])
                b.close()
        finally:
            app.assistant_stop()
            srv.shutdown()
            MockBridge.extra_cats = []


class DemoBrowserTest(unittest.TestCase):
    """The demo in the browser: a small grey link on the sign-in page switches the sign-in to the demo (the same password); the
    page loads anew into the demo and out of it (nothing of the real Kontor stays in its memory); no settings; locked like the
    real one, it opens again as it was."""

    def test_demo(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-ui-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege")))
        store.save("state.json", dict(ALL_NEW))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge); app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); url = "http://127.0.0.1:%d/" % srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1360, "height": 820})
                errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto(url); pg.wait_for_selector("#login-pw")
                self.assertFalse(pg.is_visible("#demo-btn"))                       # not while the password is first set
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn")
                wait_shell(pg); pg.wait_for_selector(".ov-grid")
                real = pg.evaluate("S.KONTEN.map(k => k.uuid).sort().join()")
                self.assertTrue(pg.is_hidden("#demo-badge"))
                pg.click("#lock-btn"); pg.wait_for_selector("#demo-btn", state="visible")
                small = pg.evaluate("""(() => { const d = getComputedStyle(document.querySelector('#demo-btn')), l = getComputedStyle(document.querySelector('#login-btn'));
                    const a = document.querySelector('#demo-btn').getBoundingClientRect(), c = document.querySelector('#login .card').getBoundingClientRect();
                    return [parseFloat(d.fontSize) < parseFloat(l.fontSize), +d.opacity < 1, a.top >= c.bottom, d.backgroundColor === 'rgba(0, 0, 0, 0)']; })()""")
                self.assertEqual(small, [True, True, True, True])                   # small, grey, below the card, no button face
                pg.evaluate("localStorage.setItem('kontor.lang', 'de')")
                pg.click("#demo-btn")                                               # the sign-in switches to the demo -- and back
                self.assertEqual((pg.inner_text("#login-btn"), pg.inner_text("#demo-btn")), ("Demo öffnen", "Zurück"))
                self.assertIn("Beispieldaten", pg.inner_text("#login-text"))
                pg.click("#demo-btn"); self.assertEqual((pg.inner_text("#login-btn"), pg.inner_text("#demo-btn")), ("Anmelden", "Demo"))
                pg.click("#demo-btn")
                pg.fill("#login-pw", "falsches-passwort"); pg.click("#login-btn")
                until(pg, "document.querySelector('#login-err').textContent.includes('falsch')")             # the password, as always
                self.assertIsNone(app.demo_box.app)
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.click("#login-btn"); wait_shell(pg); pg.wait_for_selector(".ov-grid")
                until(pg, "demoOn() && DEMO_PAGE && !!S.KONTEN.length")
                self.assertNotEqual(pg.evaluate("S.KONTEN.map(k => k.uuid).sort().join()"), real)
                self.assertTrue(pg.is_visible("#demo-badge")); self.assertEqual(pg.inner_text("#lock-btn"), "Sperren")
                self.assertTrue(pg.is_hidden("#nav a[href='#settings']")); self.assertTrue(pg.is_hidden("#nav-setup"))
                pg.goto(url + "#settings"); until(pg, "location.hash === '#overview' && S.tab === 'overview'")
                for h in ("#balance", "#cashflow", "#transactions", "#categories", "#accounts", "#properties", "#help"):
                    pg.goto(url + h); until(pg, "S.tab === %s && !document.querySelector('#main .loading')" % json.dumps(h[1:]))
                demo_areas = pg.evaluate("Object.keys(S.DATA.areas)")
                pg.evaluate("LS.set('kontor-demo-probe', '1'); LS.del('kontor.lang'); LS.set('kontor.ui', '{}')")      # as the page does it
                lang = pg.evaluate("LS.get('kontor.lang')")
                pg.click("#lock-btn"); pg.wait_for_selector("#demo-btn", state="visible")
                until(pg, "!DEMO_PAGE && !demoOn()")
                self.assertIsNone(lang)
                self.assertEqual(pg.evaluate("[localStorage.getItem('kontor-demo-probe'), localStorage.getItem('kontor.lang')]"), [None, "de"])      # nothing of the demo kept on the device
                self.assertNotIn(pg.evaluate("JSON.parse(localStorage.getItem('kontor.ui') || '{}').area || null"), demo_areas)      # the page remembers nothing of the demo
                self.assertIsNotNone(app.demo_box.app)                                  # locked, not gone
                self.assertEqual(pg.evaluate("document.querySelector('#main').childElementCount"), 0)    # loaded anew: nothing of the demo behind the sign-in
                self.assertEqual(pg.inner_text("#login-btn"), "Anmelden")                                # the sign-in to the real Kontor again
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.click("#login-btn"); wait_shell(pg)
                until(pg, "!!S.KONTEN.length")
                self.assertEqual(pg.evaluate("S.KONTEN.map(k => k.uuid).sort().join()"), real)
                self.assertTrue(pg.is_hidden("#demo-badge")); self.assertTrue(pg.is_visible("#nav a[href='#settings']"))
                # the iPhone: the link at the foot of the screen, apart from the card
                m = b.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
                m.goto(url); m.wait_for_selector("#demo-btn", state="visible")
                self.assertTrue(m.evaluate("document.querySelector('#demo-btn').getBoundingClientRect().bottom <= innerHeight"))
                self.assertEqual(errors, [])
                # as on the iPhone: the offline copy of the real Kontor stays as it is -- nothing of the demo goes into it, nothing is deleted
                pg.click("#lock-btn"); pg.wait_for_selector("#login-pw", state="visible")
                pg.evaluate("localStorage.setItem('kontor.testRemote', '1')"); pg.reload(); pg.wait_for_selector("#login-pw", state="visible")
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.click("#login-btn"); wait_shell(pg)
                until(pg, "!!(navigator.serviceWorker && navigator.serviceWorker.controller !== null)", 15)
                pg.reload(); pg.wait_for_selector(".ov-grid")
                pg.wait_for_function("caches.open('kontor-data-enc').then(c => c.keys()).then(k => k.some(r => r.url.endsWith('/api/dataset')))", timeout=15000)
                copy_js = "caches.open('kontor-data-enc').then(c => c.match(location.origin + '/api/dataset')).then(r => r.arrayBuffer()).then(b => new TextDecoder('latin1').decode(b))"
                before = pg.evaluate(copy_js)
                pg.click("#lock-btn"); pg.wait_for_selector("#demo-btn", state="visible"); pg.click("#demo-btn")
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.click("#login-btn"); wait_shell(pg); pg.wait_for_selector(".ov-grid")
                until(pg, "DEMO_PAGE && !!S.DATA")
                self.assertEqual(pg.evaluate("Object.keys(S.DATA.areas)"), demo_areas)                  # the same demo as before the lock
                pg.goto(url + "#balance"); until(pg, "S.tab === 'balance' && !!document.querySelector('tr.pos')")
                self.assertEqual(pg.evaluate(copy_js), before)
                self.assertTrue(pg.evaluate("navigator.serviceWorker.getRegistrations().then(r => r.length > 0)"))
                pg.click("#lock-btn"); pg.wait_for_selector("#demo-btn", state="visible")
                self.assertEqual(pg.evaluate(copy_js), before)
                b.close()
        finally:
            app.demo_box.end()
            srv.shutdown()
            shutil.rmtree(d, ignore_errors=True)


class TouchIdDemoBrowserTest(unittest.TestCase):
    """The sign-in page with Touch ID: the demo link works while the macOS window is open -- the card says the demo, that
    window closes and a new one asks for the demo; confirmed, the page is in the demo and the real Kontor has no session."""

    def test_demo_link_while_the_window_is_open(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        import auth
        from i18n import tr
        d = tempfile.mkdtemp(prefix="kontor-ui-")
        store = new_store(d)
        cfg = config_for_test(os.path.join(d, "Belege")); cfg.setdefault("ui", {})["touchid"] = True
        store.save("config.json", cfg); store.save("state.json", dict(ALL_NEW))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        app.first_password("sehr-geheimes-passwort")
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); url = "http://127.0.0.1:%d/" % srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        windows, cond = [], threading.Condition()

        def verify(reason="", tid=""):               # the macOS window (made up): open until confirmed or closed
            w = {"reason": reason, "tid": tid, "go": threading.Event(), "ok": False}
            with cond:
                windows.append(w); cond.notify_all()
            w["go"].wait(90)
            return w["ok"]

        def close(tid):                              # auth.touchid_close: the window ends without an answer
            hit = [w for w in windows if w["tid"] == tid and not w["go"].is_set()]
            for w in hit:
                w["go"].set()
            return bool(hit)

        def window(n):
            with cond:
                self.assertTrue(cond.wait_for(lambda: len(windows) >= n, 20), "window %d not asked" % n)
            return windows[n - 1]
        try:
            with mock.patch.object(auth, "touchid_available", return_value=True), mock.patch.object(auth, "touchid_verify", verify), \
                    mock.patch.object(auth, "touchid_close", close), sync_playwright() as p:
                b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1360, "height": 820})
                errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto(url); pg.wait_for_selector("#tid-box:not(.hidden)")
                pg.click("#touchid-btn")                       # (asked at once already where the page has the focus: the same request)
                w = window(1)
                until(pg, "TID.pending && !!TID.id")
                self.assertEqual(w["reason"], tr("s_touchid_reason")); self.assertEqual(w["tid"], pg.evaluate("TID.id"))
                self.assertEqual(pg.inner_text("#login-err"), pg.evaluate("t('touch_id_bitte_am_mac')"))
                pg.click("#demo-btn")                          # while the window is open: it works at once
                until(pg, "document.querySelector('#login-text').textContent === t('demo_anmelden') && document.querySelector('#demo-btn').textContent === t('demo_zurueck')")
                until(pg, "document.querySelector('#login-err').textContent === t('touch_id_bitte_am_mac_demo')")
                w2 = window(2)                                 # the first window closed, the page asked anew: for the demo
                self.assertTrue(w["go"].is_set()); self.assertFalse(w["ok"])
                self.assertEqual(w2["reason"], tr("s_touchid_reason_demo")); self.assertNotEqual(w2["tid"], w["tid"])
                self.assertFalse(app.sessions.active()); self.assertIsNone(app.demo_box.app)
                w2["ok"] = True; w2["go"].set()
                wait_shell(pg, 90000)
                until(pg, "demoOn() && DEMO_PAGE", 60)
                self.assertTrue(pg.is_visible("#demo-badge"))
                self.assertFalse(app.sessions.active())                           # the real Kontor: no session
                self.assertEqual(app.demo_box.app.sessions.active(), 1)
                self.assertEqual(len(windows), 2)
                self.assertEqual(errors, [])
                b.close()
        finally:
            for w in windows:
                w["go"].set()
            app.demo_box.end()
            srv.shutdown(); srv.server_close()
            shutil.rmtree(d, ignore_errors=True)


class SignInAfterUpdateBrowserTest(unittest.TestCase):
    """After an update (user, 2026-11-24): never a black window -- something turns until the sign-in is there; Touch ID asked
    with the sign-in at once; confirmed, Kontor stays open -- an answer about the session asked before (the window closing brings
    the focus back, the service answers slowly after its start) does not lock again, nor asks Touch ID a second time."""

    def test_signed_in_stays_signed_in(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        import auth
        d = tempfile.mkdtemp(prefix="kontor-ui-")
        store = new_store(d)
        cfg = config_for_test(os.path.join(d, "Belege")); cfg.setdefault("ui", {})["touchid"] = True
        store.save("config.json", cfg); store.save("state.json", dict(ALL_NEW))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        app.first_password("sehr-geheimes-passwort")
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); url = "http://127.0.0.1:%d/" % srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        windows, cond = [], threading.Condition()

        def verify(reason="", tid=""):
            w = {"tid": tid, "go": threading.Event(), "ok": False}
            with cond:
                windows.append(w); cond.notify_all()
            w["go"].wait(90)
            return w["ok"]
        try:
            with mock.patch.object(auth, "touchid_available", return_value=True), mock.patch.object(auth, "touchid_verify", verify), \
                    mock.patch.object(auth, "touchid_close", lambda tid: False), sync_playwright() as p:
                b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1360, "height": 820})
                errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
                # the service answers slowly (right after its start): the answers about the session come late
                pg.add_init_script("""window.__slow = 1500; { const of = window.fetch; window.fetch = (u, o) => String(u).includes('/api/session') && window.__slow
                    ? of(u, o).then(r => new Promise(res => setTimeout(() => res(r), window.__slow))) : of(u, o); }""")
                pg.goto(url)
                self.assertTrue(pg.is_visible("#boot .spin"))           # what the page shows until it knows: never a black window
                self.assertFalse(pg.is_visible("#login")); self.assertFalse(pg.is_visible("#shell"))
                pg.wait_for_selector("#tid-box:not(.hidden)")
                self.assertFalse(pg.is_visible("#boot"))
                if not windows:
                    pg.click("#touchid-btn")
                with cond:
                    self.assertTrue(cond.wait_for(lambda: len(windows) >= 1, 20))
                until(pg, "TID.pending && !!TID.id")
                # the window closes: the focus comes back and the page asks for the session -- its answer comes late
                pg.evaluate("() => { REVAL = 0; window.dispatchEvent(new Event('focus')); }")
                windows[0]["ok"] = True; windows[0]["go"].set()
                wait_shell(pg, 60000)
                pg.wait_for_timeout(2500)                     # the late answer is in: still open, no second window
                self.assertTrue(pg.is_visible("#shell")); self.assertFalse(pg.is_visible("#login"))
                self.assertEqual(len(windows), 1)
                self.assertEqual(app.sessions.active(), 1)
                # an update waits for its restart (a sync running) and Kontor locks meanwhile: the sign-in, never the cover over it
                with mock.patch.object(app, "code_changed", return_value="9.9.9"):
                    pg.evaluate("pollStatus()")
                    app.sessions.drop_loopback()
                    pg.wait_for_selector("#login:not(.hidden)", timeout=15000)
                    pg.wait_for_timeout(1500)
                    self.assertFalse(pg.is_visible("#boot")); self.assertTrue(pg.is_visible("#login"))
                # the update installed, Kontor restarts: covered at once, something turns with what happens
                # (looked at in the same step: the page reloads by itself once the service answers)
                got = pg.evaluate("""() => { waitAndReload(true, t('kontor_wird_aktualisiert', '9.9.9')); const b = document.querySelector('#boot');
                    return [getComputedStyle(b).display, b.querySelector('.spin') !== null, document.querySelector('#boot-text').textContent, t('kontor_wird_aktualisiert', '9.9.9')]; }""")
                self.assertEqual(got[0], "flex"); self.assertTrue(got[1]); self.assertEqual(got[2], got[3]); self.assertIn("9.9.9", got[2])
                self.assertEqual(errors, [])
                b.close()
        finally:
            for w in windows:
                w["go"].set()
            srv.shutdown(); srv.server_close()
            shutil.rmtree(d, ignore_errors=True)


class WebAppTest(unittest.TestCase):
    """Kontor as an app of its own, step 1 of the setup: the way right in it (Safari makes the app itself, no page can), a
    button where the browser offers it (Chrome, Edge). Opened as an app at the Mac for the first time, Kontor goes straight on
    with the setup there, the step done -- and the browser window it was made from says so."""

    def test_web_app(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-app-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege")))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        standalone = """(() => { const mm = window.matchMedia.bind(window);
            window.matchMedia = q => /display-mode:\\s*standalone/.test(q) ? {matches: true, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}} : mm(q); })();"""
        flag = lambda: bool((store.load("config.json").get("ui") or {}).get("webapp"))

        def until_flag(want):
            for _ in range(50):
                if flag() == want:
                    return
                time.sleep(0.1)
            self.fail("ui.webapp not %s" % want)
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                pg = b.new_page(viewport={"width": 1440, "height": 900})
                errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto("http://127.0.0.1:%d/" % port)
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn")
                wait_shell(pg)
                # step 1, in the browser: open, with the way right in it (here not Safari: "open this page in Safari, then ...")
                pg.evaluate("location.hash = '#setup'"); pg.wait_for_selector(".setup-list")
                first = pg.query_selector(".srow")
                self.assertIn("App und Design", first.inner_text()); self.assertNotIn("done", first.get_attribute("class"))
                if not pg.evaluate("!!INSTALL_PROMPT"):
                    self.assertIn("Diese Seite in Safari öffnen, dann Ablage → Zum Dock hinzufügen", first.inner_text())
                    # Safari's own menu does it: no button that cannot -- only the way to its page, as in every step
                    self.assertEqual(first.eval_on_selector_all(".a button", "bs => bs.map(b => [b.innerText, b.closest('a').getAttribute('href')])"), [["Einrichten", "#settings"]])
                # the same way under Einstellungen -> Allgemein
                pg.evaluate("location.hash = '#settings'"); pg.wait_for_selector("#webapp-row")
                if not pg.evaluate("!!INSTALL_PROMPT"):
                    self.assertEqual(pg.inner_text("#webapp-row"), "In Safari öffnen, dann Ablage → Zum Dock hinzufügen")
                self.assertFalse(flag())
                # where the browser offers it (Chrome, Edge): a button in the step, and the step is remembered once installed
                pg.evaluate("location.hash = '#setup'"); pg.wait_for_selector(".setup-list")
                pg.evaluate("""(() => { const e = new Event('beforeinstallprompt', {cancelable: true});
                    e.prompt = () => { window.__asked = (window.__asked || 0) + 1; return Promise.resolve(); };
                    e.userChoice = Promise.resolve({outcome: 'accepted'}); window.dispatchEvent(e); })()""")
                pg.wait_for_selector(".srow #webapp-install")
                self.assertIn("Als App installieren – dann Kontor als App öffnen", pg.query_selector(".srow").inner_text())
                pg.click("#webapp-install"); until_flag(True)
                self.assertEqual(pg.evaluate("window.__asked"), 1)
                pg.wait_for_selector(".srow.done")
                self.assertIn("dieses Fenster kannst du schließen", pg.query_selector(".srow").inner_text())
                # once more, with Safari: the browser window shows step 1 open ...
                cfg = store.load("config.json"); cfg["ui"]["webapp"] = False; app.save_config(cfg)
                pg.reload(); wait_shell(pg); pg.wait_for_selector(".setup-list")
                self.assertNotIn("done", pg.query_selector(".srow").get_attribute("class"))
                # ... the app, opened for the first time, goes straight to the setup, the step done there, and remembers it ...
                pg2 = b.new_page(viewport={"width": 1440, "height": 900}); pg2.add_init_script(standalone)
                pg2.on("pageerror", lambda e: errors.append(str(e)))
                pg2.goto("http://127.0.0.1:%d/" % port)
                pg2.fill("#login-pw", "sehr-geheimes-passwort"); pg2.click("#login-btn")
                wait_shell(pg2); pg2.wait_for_selector(".setup-list")
                self.assertEqual(pg2.evaluate("location.hash"), "#setup")
                self.assertIn("done", pg2.query_selector(".srow").get_attribute("class"))
                self.assertIn("Eigenes Fenster mit Symbol im Dock", pg2.query_selector(".srow").inner_text())
                # done, and still to adjust like every step (appearance, colour scheme): "Anpassen" leads to Einstellungen -> Allgemein
                self.assertEqual(pg2.eval_on_selector_all(".srow:first-child .a button", "bs => bs.map(b => [b.innerText, b.closest('a').getAttribute('href')])"), [["Anpassen", "#settings"]])
                until_flag(True)
                pg2.evaluate("location.hash = '#settings'"); pg2.wait_for_selector("#webapp-row")
                self.assertEqual(pg2.inner_text("#webapp-row"), "Läuft als App")
                # ... and the browser window says so as soon as it looks again (back to it: the status)
                pg.evaluate("pollStatus()"); pg.wait_for_selector(".srow.done")
                self.assertIn("dieses Fenster kannst du schließen", pg.query_selector(".srow").inner_text())
                # later starts of the app open where it was asked to (the setup only that first time)
                pg3 = b.new_page(viewport={"width": 1440, "height": 900}); pg3.add_init_script(standalone)
                pg3.goto("http://127.0.0.1:%d/" % port)
                pg3.fill("#login-pw", "sehr-geheimes-passwort"); pg3.click("#login-btn"); wait_shell(pg3); pg3.wait_for_timeout(300)
                self.assertNotEqual(pg3.evaluate("location.hash"), "#setup")
                self.assertEqual(errors, [])
                b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.stop.set()
            shutil.rmtree(d, ignore_errors=True)


class DataAfterSignIn(unittest.TestCase):
    """Daten erst nach Anmeldung: before a sign-in nothing in the service reads the data; the password (or Touch ID) opens the
    data key from the key file, which then lies only in memory; a renewal broken off midway loses nothing, in every folder of
    the store. Made-up keys and a made-up Secure Enclave only."""
    PW = "sehr-geheimes-passwort"

    def setUp(self):
        import access as AC
        import storage as ST
        self.ST, self.AC = ST, AC
        self.dir = tempfile.mkdtemp(prefix="kontor-key-")
        self.belege = os.path.join(self.dir, "Belege")
        self.servers = []
        reset_mock()
        patch_today()

    def tearDown(self):
        for srv in self.servers:
            srv.shutdown(); srv.server_close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def existing(self, **ui):
        """Kontor set up before: the key file with the password, the settings (ui: some of them changed), a saved conversation."""
        import auth
        key = os.urandom(32)
        st = Store(self.dir, key)
        cfg = config_for_test(self.belege)
        cfg.setdefault("ui", {}).update(ui)
        st.save("config.json", cfg); st.save("state.json", dict(ALL_NEW))
        st.save("auth.json", auth.with_offline(auth.hash_password(self.PW), self.PW))
        st.save("chats/assistant-chat-aaaaaaaa.json", {"turns": [1]})
        self.assertTrue(self.AC.complete(self.dir, key, self.PW))
        return key

    def start(self):
        """The service as launchd starts it (or after an update): locked."""
        self.app = App(Store.closed(self.dir), self.dir, bridge_factory=MockBridge)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.servers.append(srv)
        self.port, self.csrf = srv.server_address[1], None
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        return self.app

    def call(self, path, body=None):
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=json.dumps(body).encode() if body is not None else None,
                                     method="POST" if body is not None else "GET")
        req.add_header("Content-Type", "application/json")
        if self.csrf:
            req.add_header("X-CSRF-Token", self.csrf)
        try:
            with self.opener.open(req) as r:
                out = r.status, json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            out = e.code, json.loads(e.read().decode() or "{}")
        if isinstance(out[1], dict) and out[1].get("csrf"):
            self.csrf = out[1]["csrf"]
        return out

    def files(self):
        return {n: open(os.path.join(self.dir, n), "rb").read() for n in self.ST._enc_files(self.dir)}

    def no_key_on_disk(self, key):
        import base64
        for root, _, names in os.walk(self.dir):
            for n in names:
                raw = open(os.path.join(root, n), "rb").read()
                for form in (key, key.hex().encode(), base64.b64encode(key)):
                    self.assertNotIn(form, raw, n)

    def test_nothing_reads_the_data_before_a_sign_in(self):
        key = self.existing()
        tried, decrypted = [], []
        need, dec = self.ST.Store._need_key, self.ST.decrypt

        def watch(st):
            if not st.is_open:
                tried.append(1)
            return need(st)
        with mock.patch.object(self.ST.Store, "_need_key", watch), mock.patch.object(self.ST, "decrypt", lambda k, b: decrypted.append(1) or dec(k, b)):
            app = self.start()
            t = threading.Thread(target=app.scheduler, daemon=True); t.start()
            time.sleep(0.5)
            code, s = self.call("/api/session")
            self.assertEqual(code, 200)
            self.assertEqual((s["signed_in"], s["setup_needed"], s["waiting"], s["touchid"]), (False, False, True, False))
            self.assertNotIn("switch", s)
            for page in ("/api/status", "/api/dataset", "/api/config", "/api/accounts", "/api/offline/verifier", "/api/transactions"):
                self.assertEqual(self.call(page)[0], 401, page)
            for page in ("/api/run", "/api/config", "/api/backup", "/api/key/renew", "/api/assistant/ask"):
                self.assertEqual(self.call(page, {"x": 1})[0], 401, page)
            app.heartbeat()
            app.stop.set(); t.join(5)
            self.assertEqual((tried, decrypted), ([], []))            # nothing even tried to read the data
            self.assertFalse(app.store.is_open)
        self.assertEqual(self.call("/api/login", {"password": "falsch-falsch"})[0], 401)
        self.assertFalse(self.app.store.is_open)
        code, r = self.call("/api/login", {"password": self.PW})
        self.assertEqual(code, 200, r)
        self.assertTrue(self.app.store.is_open); self.assertEqual(self.app.store.master, key)
        self.assertTrue(self.app.config["areas"])                     # the settings read after the sign-in
        code, st = self.call("/api/status")
        self.assertEqual(code, 200); self.assertTrue(st["storage"]["encrypted"]); self.assertNotIn("key_source", st["storage"])
        self.no_key_on_disk(key)
        # the interface locks: the key stays in memory, the schedule goes on; a restart needs a sign-in again
        self.assertEqual(self.call("/api/lock", {})[0], 200)
        self.assertTrue(self.app.store.is_open)
        self.start()
        self.assertFalse(self.app.store.is_open); self.assertEqual(self.call("/api/status")[0], 401)
        self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 200)
        code, b = self.call("/api/backup", {"password": "sicherung-1234"})          # the backup: its own password
        self.assertEqual(code, 200, b)
        code, r = self.call("/api/backup/restore", {"backup": b, "password": "sicherung-1234"})
        self.assertEqual(code, 200, r); self.assertTrue(self.app.config["areas"])

    def test_a_damaged_file_does_not_lock_out(self):
        """config.json.enc, state.json.enc or auth.json.enc damaged for good (the key is right): the sign-in still opens Kontor
        -- the file is set aside under another name (not deleted, not changed), Kontor goes on with the factory settings or an
        empty state (nothing books by itself), never with a new key or a new setup, and says so until the note is closed or a
        backup is restored. Before: every sign-in ended with 409 "file does not have the expected format" -- no way in."""
        key = self.existing()
        st = Store(self.dir, key)
        cfg = st.load("config.json"); cfg["ui"].update(lock_minutes=7, port=45678, touchid=False, language="en")
        st.save("config.json", cfg)
        st.save("plan.json", {"areas": {"b": {"horizon_months": 12}}})
        self.start(); self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 200)      # (start.json: the access as it is)
        code, backup = self.call("/api/backup", {"password": "sicherung-1234"})
        self.assertEqual(code, 200, backup)
        rec = open(os.path.join(self.dir, "key.json"), "rb").read()
        cut = {}
        for name in ("config.json", "state.json", "auth.json"):
            p = os.path.join(self.dir, name + ".enc")
            raw = open(p, "rb").read()
            cut[name] = raw[:len(raw) // 2]
            with open(p, "wb") as f:
                f.write(cut[name])
            if name == "state.json":                     # (the key is known to be right: auth.json opens with it)
                # what may pass (openssl does not answer) is not "damaged": locked again as before, nothing set aside -- also
                # not the two damaged ones read before it
                self.start()
                read = self.ST.Store.read_bytes

                def fails(store, n):
                    if n == "auth.json":
                        raise self.ST.StoreError("openssl")
                    return read(store, n)
                with mock.patch.object(self.ST.Store, "read_bytes", fails):
                    self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 409)
                self.assertFalse(self.app.store.is_open); self.assertFalse([n for n in os.listdir(self.dir) if self.ST.DAMAGED in n])
        self.start()
        self.assertEqual(self.call("/api/login", {"password": self.PW}), (409, {"error": self.ST.tr("s_schluessel_passt_nicht")}))    # none of the three opens: is the key right at all?
        with open(os.path.join(self.dir, "auth.json.enc"), "wb") as f:                # (that one whole again -- access.py decides this, see the report)
            f.write(self.ST.encrypt(key, b'{"alg": "x"}'))
        self.start()
        code, r = self.call("/api/login", {"password": self.PW})
        self.assertEqual(code, 200, r)
        self.assertTrue(self.app.store.is_open); self.assertEqual(self.app.store.master, key)        # the same key, no new one
        self.assertEqual(open(os.path.join(self.dir, "key.json"), "rb").read(), rec)
        s = self.call("/api/session")[1]
        self.assertTrue(s["signed_in"]); self.assertFalse(s["setup_needed"])          # no new setup over the data that are left
        status = self.call("/api/status")[1]
        notes = status["storage"]["damaged"]
        self.assertEqual([n["file"] for n in notes], ["config.json", "state.json"])
        for n in notes:                                                               # set aside: there, byte for byte
            self.assertRegex(n["kept"], r"^%s\.enc\.damaged-\d{8}-\d{6}$" % re.escape(n["file"]))
            self.assertEqual(open(os.path.join(self.dir, n["kept"]), "rb").read(), cut[n["file"]])
        now = self.app.config
        self.assertEqual(now["areas"], []); self.assertEqual(now["loans"], []); self.assertTrue(now["dry_run"])       # the factory's: nothing books by itself
        self.assertEqual((now["ui"]["lock_minutes"], now["ui"]["port"], now["ui"]["touchid"], now["ui"]["language"]), (7, 45678, False, "en"))     # the access as it was
        self.assertEqual(self.app.store.load("plan.json"), {"areas": {"b": {"horizon_months": 12}}})                  # the other data: untouched
        self.assertEqual(self.app.store.load("chats/assistant-chat-aaaaaaaa.json"), {"turns": [1]})
        self.assertEqual(self.call("/api/dataset")[0], 200); self.assertEqual(self.call("/api/config")[0], 200)
        # uninstalling with the program folder: refused while it is not known where your receipts lie
        self.assertTrue(self.app.settings_lost())
        self.app.program_dir = self.dir
        self.assertIn("error", self.app.uninstall(True)); self.assertTrue(os.path.exists(os.path.join(self.dir, "plan.json.enc")))
        # the next sign-in: nothing more to set aside, the note stays
        self.start(); self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 200)
        self.assertEqual(len(self.call("/api/status")[1]["storage"]["damaged"]), 2)
        self.assertEqual(len([n for n in os.listdir(self.dir) if self.ST.DAMAGED in n]), 2)
        # closed by you -- the files stay where they are
        self.assertEqual(self.call("/api/storage/notice", {}), (200, {"ok": True}))
        self.assertEqual(self.call("/api/status")[1]["storage"]["damaged"], []); self.assertFalse(self.app.settings_lost())
        self.assertEqual(len([n for n in os.listdir(self.dir) if self.ST.DAMAGED in n]), 2)
        # ... or by the backup the note advises: the settings are back
        self.app.store.update("state.json", lambda cur: cur.__setitem__("set_aside", notes), {})
        code, r = self.call("/api/backup/restore", {"backup": backup, "password": "sicherung-1234"})
        self.assertEqual(code, 200, r)
        self.assertTrue(self.app.config["areas"]); self.assertEqual(self.call("/api/status")[1]["storage"]["damaged"], [])
        # a reset takes what was set aside with it
        self.assertEqual(self.call("/api/reset", {"password": self.PW})[0], 200)
        self.assertEqual([n for n in os.listdir(self.dir) if self.ST.DAMAGED in n], [])

    def test_a_damaged_password_record_alone(self):
        """auth.json.enc damaged (in it: the check value for the iPhone's offline view): set aside like the others; the sign-in
        with the password makes it anew."""
        self.existing()
        p = os.path.join(self.dir, "auth.json.enc")
        with open(p, "wb") as f:
            f.write(b"MMT1" + os.urandom(100))
        self.start()
        code, r = self.call("/api/login", {"password": self.PW})
        self.assertEqual(code, 200, r)
        self.assertEqual([n["file"] for n in self.call("/api/status")[1]["storage"]["damaged"]], ["auth.json"])
        self.assertTrue(self.app.config["areas"]); self.assertFalse(self.app.settings_lost())      # the settings are all there
        import auth
        self.assertTrue(auth.verify_password(self.PW, self.app.auth_record())); self.assertTrue(self.app.auth_record()["offline"])
        self.assertEqual(self.call("/api/offline/verifier")[0], 200)

    def test_a_broken_or_missing_key_file(self):
        """The key file does not read: nothing is changed and the message says what helps; gone while encrypted data are
        there: the setup is offered, but never a new key over the data."""
        key = self.existing()
        before = self.files()
        with open(os.path.join(self.dir, "key.json"), "w") as f:
            f.write("{kaputt")
        self.start()
        self.assertFalse(self.call("/api/session")[1]["setup_needed"])
        code, r = self.call("/api/login", {"password": self.PW})
        self.assertEqual(code, 409); self.assertIn("Sicherung", r["error"]); self.assertFalse(self.app.store.is_open)
        self.assertEqual(self.call("/api/setup", {"password": "ein-neues-passwort"})[0], 403)
        self.assertEqual(open(os.path.join(self.dir, "key.json")).read(), "{kaputt")
        os.remove(os.path.join(self.dir, "key.json"))
        self.start()
        code, r = self.call("/api/setup", {"password": "ein-neues-passwort"})
        self.assertEqual(code, 409); self.assertIn("Sicherung", r["error"])
        self.assertIsNone(self.ST.key_record(self.dir)); self.assertFalse(self.app.store.is_open)
        self.assertEqual(self.files(), before); self.assertEqual(self.ST.files_not_opening(key, self.dir), [])

    def test_settings_that_do_not_read_are_set_aside(self):
        """(Until 3.16.99 they kept Kontor locked for good -- see test_a_damaged_file_does_not_lock_out.) Nothing is overwritten:
        the file as it was lies beside, under another name."""
        key = self.existing()
        for odd in (b"{kaputt", b"[1, 2]", b'"text"'):               # no JSON, or none that holds settings
            Store(self.dir, key).write_bytes("config.json", odd)
            raw = open(os.path.join(self.dir, "config.json.enc"), "rb").read()
            self.start()
            self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 200)
            self.assertTrue(self.app.store.is_open); self.assertTrue(self.app.config["dry_run"]); self.assertEqual(self.app.config["areas"], [])
            kept = self.call("/api/status")[1]["storage"]["damaged"][-1]
            self.assertEqual(kept["file"], "config.json")
            self.assertEqual(open(os.path.join(self.dir, kept["kept"]), "rb").read(), raw)
            self.assertEqual(self.ST.decrypt(key, raw), odd)

    def test_renewal_broken_off_midway(self):
        key = self.existing()
        self.start(); self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 200)
        before = self.files()
        real = self.ST.write_key_record
        with mock.patch.object(self.ST, "write_key_record", side_effect=self.ST.StoreError("x")):     # the next key cannot be kept
            self.assertEqual(self.call("/api/key/renew", {"password": self.PW})[0], 409)
        self.assertEqual(self.files(), before); self.assertFalse(self.app.store.is_open)
        self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 200); self.assertEqual(self.app.store.master, key)
        self.assertEqual(self.ST.open_password_entry(self.ST.key_record(self.dir)["password"], self.PW), (key, None))
        self.assertFalse([n for n in self.ST._names(self.dir) if n.endswith(".renew")])
        real_replace, n = os.replace, [0]

        def off(a, b):
            if a.endswith(".renew"):
                n[0] += 1
                if n[0] > 2:
                    raise OSError("power off")
            return real_replace(a, b)
        with mock.patch.object(self.ST.os, "replace", off):          # broken off after the next key was kept and two files replaced
            self.assertEqual(self.call("/api/key/renew", {"password": self.PW})[0], 409)
        rec = self.ST.key_record(self.dir)
        self.assertTrue(rec["password"].get("next"))
        self.assertFalse(self.app.store.is_open)                       # neither key would do: locked
        self.assertEqual(self.call("/api/status")[0], 401)
        self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 200)      # the next sign-in finishes it
        rec = self.ST.key_record(self.dir)
        self.assertNotIn("next", rec["password"])
        new = self.ST.open_password_entry(rec["password"], self.PW)[0]
        self.assertNotEqual(new, key); self.assertEqual(self.app.store.master, new)
        self.assertEqual(self.ST.files_not_opening(new, self.dir), []); self.assertEqual(set(self.files()), set(before))
        self.assertFalse([x for x in self.ST._names(self.dir) if x.endswith(".renew")])
        self.assertEqual(self.app.store.load("chats/assistant-chat-aaaaaaaa.json"), {"turns": [1]})
        calls = [0]

        def second_fails(d, r):
            calls[0] += 1
            if calls[0] == 2:
                raise self.ST.StoreError("x")
            return real(d, r)
        with mock.patch.object(self.ST, "write_key_record", second_fails):     # the new key replaced the files, not yet the old key
            self.assertEqual(self.call("/api/key/renew", {"password": self.PW})[0], 409)
        self.assertFalse(self.app.store.is_open)
        self.start()                                                  # also after a restart
        self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 200)
        newer = self.app.store.master
        self.assertNotEqual(newer, new); self.assertEqual(self.ST.files_not_opening(newer, self.dir), [])
        self.assertNotIn("next", self.ST.key_record(self.dir)["password"])
        self.assertEqual(self.app.store.load("chats/assistant-chat-aaaaaaaa.json"), {"turns": [1]})

    def test_touch_id_opens_the_data_after_a_restart(self):
        import auth
        from test_security import FakeEnclave
        se = FakeEnclave()
        for p in se.patches():
            p.start(); self.addCleanup(p.stop)
        key = self.existing()
        self.start()
        self.assertFalse(self.call("/api/session")[1]["touchid"])       # no key for Touch ID in the key file yet: once with the password
        self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 200)
        rec = self.ST.key_record(self.dir)
        self.assertTrue(rec["touchid"]); self.no_key_on_disk(key)
        self.start()
        self.assertTrue(self.call("/api/session")[1]["touchid"])
        se.confirm = False
        self.assertEqual(self.call("/api/touchid", {})[0], 401); self.assertFalse(self.app.store.is_open)
        se.confirm = True
        self.assertEqual(self.call("/api/touchid", {})[0], 200); self.assertEqual(self.app.store.master, key)
        # signed in: the key in memory -- after the lock Touch ID only confirms you (no new unwrapping)
        self.call("/api/lock", {})
        asked = se.asked
        with mock.patch.object(auth, "touchid_verify", return_value=True):
            self.assertEqual(self.call("/api/touchid", {})[0], 200)
        self.assertEqual(se.asked, asked)
        # forgotten password: at the Mac with Touch ID, the old field left empty -- Touch ID's entry stays
        with mock.patch.object(auth, "touchid_verify", return_value=False):
            self.assertEqual(self.call("/api/password", {"old": "", "new": "neues-passwort-123"})[0], 401)
        with mock.patch.object(auth, "touchid_verify", return_value=True):
            self.assertEqual(self.call("/api/password", {"old": "", "new": "neues-passwort-123"})[0], 200)
        self.assertEqual(self.ST.key_record(self.dir)["touchid"], rec["touchid"])
        self.start()
        self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 401)
        self.assertEqual(self.call("/api/login", {"password": "neues-passwort-123"})[0], 200)
        # switched off: its entry goes -- after a restart only the password
        cfg = self.call("/api/config")[1]
        cfg["ui"]["touchid"] = False
        self.assertEqual(self.call("/api/config", {"config": cfg})[0], 200)
        self.assertIsNone(self.ST.key_record(self.dir)["touchid"])
        self.start()
        self.assertFalse(self.call("/api/session")[1]["touchid"]); self.assertEqual(self.call("/api/touchid", {})[0], 403)
        self.assertEqual(self.AC.start_settings(self.dir).get("touchid"), False)

    def test_reset_with_the_password_forgets_the_key(self):
        key = self.existing()
        self.start(); self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 200)
        self.assertEqual(self.call("/api/reset", {"password": self.PW, "with_password": True})[0], 200)
        self.assertEqual(self.ST._enc_files(self.dir), []); self.assertIsNone(self.ST.key_record(self.dir))
        self.assertFalse(self.app.store.is_open)
        s = self.call("/api/session")[1]
        self.assertTrue(s["setup_needed"]); self.assertFalse(s["waiting"])
        self.assertEqual(self.call("/api/setup", {"password": "ein-neues-passwort"})[0], 200)
        self.assertTrue(self.app.store.is_open); self.assertNotEqual(self.app.store.master, key)
        self.start()
        self.assertEqual(self.call("/api/login", {"password": "ein-neues-passwort"})[0], 200)

    def test_reset_without_the_password_keeps_the_key(self):
        key = self.existing(bind="100.64.1.2")
        self.start(); self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 200)
        self.assertEqual(self.AC.start_settings(self.dir).get("bind"), "100.64.1.2")
        self.assertEqual(self.call("/api/reset", {"password": self.PW})[0], 200)
        self.assertNotEqual(self.AC.start_settings(self.dir).get("bind"), "100.64.1.2")     # reached only at this Mac again
        self.assertIsNotNone(self.ST.key_record(self.dir))
        self.start()
        self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 200); self.assertEqual(self.app.store.master, key)

    def test_first_password_on_a_fresh_mac(self):
        self.start()
        s = self.call("/api/session")[1]
        self.assertTrue(s["setup_needed"]); self.assertFalse(s["waiting"])
        self.assertEqual(self.call("/api/status")[0], 401)
        self.assertEqual(self.call("/api/setup", {"password": self.PW, "language": "en"})[0], 200)
        key = self.app.store.master
        self.assertEqual(self.ST.open_password_entry(self.ST.key_record(self.dir)["password"], self.PW)[0], key)
        self.assertEqual(self.AC.start_settings(self.dir).get("language"), "en")
        self.assertEqual(self.call("/api/setup", {"password": "noch-ein-passwort"})[0], 403)
        self.start()
        self.assertEqual(self.app.config["ui"]["language"], "en")          # from the start settings, before the sign-in
        self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 200)
        self.no_key_on_disk(key)

    def test_start_settings_hold_no_data(self):
        self.existing(port=9876, language="en", lock_minutes=5, bind="100.64.1.2")
        self.start()
        self.assertEqual(self.AC.start_settings(self.dir), {})          # nothing known before the first sign-in: the defaults
        self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 200)         # the sign-in writes them from the settings
        self.start()                                                  # read before the next sign-in
        got = self.AC.start_settings(self.dir)
        self.assertEqual((got["port"], got["language"], got["lock_minutes"], got["bind"]), (9876, "en", 5, "100.64.1.2"))
        self.assertLessEqual(set(json.load(open(os.path.join(self.dir, "start.json")))), set(self.AC.START_KEYS))
        self.assertEqual(self.app.config["ui"]["port"], 9876)
        self.assertEqual(self.app.sessions.idle, 5 * 60)

    def test_uninstall_takes_the_key_file(self):
        import service as MA
        self.existing()
        self.start(); self.assertEqual(self.call("/api/login", {"password": self.PW})[0], 200)
        self.app.program_dir = "/nonexistent"
        with mock.patch.object(MA.updates, "plist_path", return_value=os.path.join(self.dir, "none.plist")):
            r = self.app.uninstall(program=False)
        self.assertTrue(r["key_removed"], r)
        self.assertFalse(os.path.exists(self.dir) and set(os.listdir(self.dir)) - {"Belege"})


class MacAppTests(_AppBase):
    """Kontor's own Mac app (mac_app.py, mac_app.swift): what goes into it stays the same from one Kontor version to the next
    (a new build is a new app to macOS -- it would ask for the microphone again); the service opens it only for this Mac."""

    def test_what_goes_into_the_app(self):
        import mac_app
        pl = mac_app.info_plist()
        self.assertIn("<string>local.kontor.app</string>", pl); self.assertIn("NSMicrophoneUsageDescription", pl)
        self.assertIn("nur zum Diktieren", pl); self.assertIn("NSDownloadsFolderUsageDescription", pl)
        self.assertNotIn(updates.current_version(), pl)                            # no Kontor version: an update is no new app
        self.assertIn('"NSMicrophoneUsageDescription" = "Kontor uses the microphone only', mac_app.strings("en"))
        self.assertTrue(mac_app.strings("de").endswith(";\n"))
        before = mac_app.inputs()
        self.assertEqual(before, mac_app.inputs())
        with mock.patch.object(mac_app, "SRC", os.path.join(self.dir, "other.swift")):
            self.assertNotEqual(before, mac_app.inputs())                          # its code changed: built again
        with mock.patch.object(mac_app, "supported", lambda: False):
            self.assertEqual(mac_app.build(force=True), "nicht macOS"); self.assertFalse(mac_app.open_app())
        self.assertEqual(mac_app.remove_data() if sys.platform != "darwin" else [], [])

    def test_a_failed_build_leaves_the_app(self):
        import mac_app
        app = os.path.join(self.dir, "Kontor.app")
        os.makedirs(os.path.join(app, "Contents", "MacOS")); open(os.path.join(app, "Contents", "MacOS", "Kontor"), "w").close()
        failed = mock.Mock(returncode=1, stderr="error: nope", stdout="")
        with mock.patch.dict(mac_app._state, {"building": False, "error": ""}), mock.patch.object(mac_app, "supported", lambda: True), mock.patch.object(mac_app, "HERE", self.dir), \
                mock.patch.object(mac_app, "APP", app), mock.patch.object(mac_app, "STAMP", os.path.join(self.dir, ".stamp")), \
                mock.patch.object(mac_app, "LOCKFILE", os.path.join(self.dir, ".lock")), mock.patch.object(mac_app, "_icon", lambda res, tmp: None), \
                mock.patch.object(mac_app.subprocess, "run", lambda *a, **k: failed):
            self.assertIn("nope", mac_app.build(force=True))
            self.assertTrue(os.path.isfile(os.path.join(app, "Contents", "MacOS", "Kontor")))          # the old app stays as it was
            self.assertFalse(mac_app.state()["building"]); self.assertIn("nope", mac_app.state()["error"])
            self.assertEqual([n for n in os.listdir(self.dir) if n.startswith(".mac-app-")], [])     # nothing half-built left
            with mock.patch.object(mac_app.tempfile, "mkdtemp", mock.Mock(side_effect=PermissionError("no room"))):
                self.assertIn("no room", mac_app.build(force=True))                                 # an error early on: told, not thrown
                self.assertFalse(mac_app.state()["building"])

    def test_uninstall_removes_only_the_apps_own_places(self):
        import mac_app
        home = os.path.join(self.dir, "home"); other = os.path.join(self.dir, "other")
        os.makedirs(os.path.join(home, "Library", "WebKit", "local.kontor.app", "WebsiteData")); os.makedirs(other)
        os.makedirs(os.path.join(home, "Library", "Caches")); os.makedirs(os.path.join(home, "Library", "WebKit", "com.apple.Safari"))
        os.symlink(other, os.path.join(home, "Library", "Caches", "local.kontor.app"))           # a link: removed as a link, its target stays
        with mock.patch.dict(os.environ, {"HOME": home}), mock.patch.object(mac_app, "supported", lambda: True), \
                mock.patch.object(mac_app.subprocess, "run", lambda *a, **k: mock.Mock(returncode=0, stdout="", stderr="")):
            done = mac_app.remove_data()
        self.assertEqual(sorted(os.path.relpath(p, home) for p in done), ["Library/Caches/local.kontor.app", "Library/WebKit/local.kontor.app"])
        self.assertTrue(os.path.isdir(other)); self.assertTrue(os.path.isdir(os.path.join(home, "Library", "WebKit", "com.apple.Safari")))

    def test_open_from_this_mac_only(self):
        import mac_app
        import service as MA
        self.login()
        opened, built = [], []
        with mock.patch.object(mac_app, "supported", lambda: False):
            self.assertIsNone(self.call("/api/status")[1].get("mac_app"))          # not a Mac: nothing about it
        with mock.patch.object(mac_app, "supported", lambda: True), mock.patch.object(mac_app, "ready", lambda: True), \
                mock.patch.object(mac_app, "open_app", lambda: opened.append(1) or True):
            self.assertEqual(self.call("/api/status")[1]["mac_app"], {"ready": True, "building": False, "error": ""})
            code, r = self.call("/api/mac-app/open", {})
            self.assertEqual((code, r["ok"], opened), (200, True, [1]))
            orig = MA.auth.is_loopback
            MA.auth.is_loopback = lambda remote: False
            cfg = copy.deepcopy(self.app.config); cfg.setdefault("ui", {})["remote_read_only"] = False; self.app.save_config(cfg)
            try:                                                                    # from the iPhone (changes allowed there): no app opens on the Mac
                code, r = self.call("/api/mac-app/open", {})
                self.assertEqual((code, r["error"]), (403, "Nur von diesem Mac aus möglich."))
                self.assertIsNone(self.call("/api/status")[1].get("mac_app"))
            finally:
                MA.auth.is_loopback = orig
            self.assertEqual(opened, [1])
        # not built yet: built first (in the background), then opened
        with mock.patch.object(mac_app, "supported", lambda: True), mock.patch.object(mac_app, "ready", lambda: bool(built)), \
                mock.patch.object(mac_app, "build", lambda force=False: built.append(1) or "ok"), mock.patch.object(mac_app, "open_app", lambda: opened.append(2) or True):
            code, r = self.call("/api/mac-app/open", {})
            self.assertEqual((code, r["mac_app"]["building"]), (200, True))
            for _ in range(50):
                if 2 in opened:
                    break
                time.sleep(0.05)
            self.assertEqual((built, opened), ([1], [1, 2]))


class MacAppBrowserTest(unittest.TestCase):
    """The interface with Kontor's own Mac app: in the browser and in Safari's web app a button opens it; inside it Kontor
    runs as an app, gives it the words of its menu and its theme, the microphone is macOS's once-only permission; printing
    there sends its own before/after steps -- each counts once."""

    def test_mac_app_in_the_interface(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        import mac_app
        d = tempfile.mkdtemp(prefix="kontor-macapp-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege")))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        opened = []
        shell = """window.__shell = []; window.webkit = {messageHandlers: {kontor: {postMessage: m => {
            window.__shell.push(m); return Promise.resolve(m.mic ? (window.__mic || 'prompt') : m.chrome ? {tb: 46, tl: 66, ly: 14, lb: 21} : true); }}}};"""
        standalone = """(() => { const mm = window.matchMedia.bind(window);
            window.matchMedia = q => /display-mode:\\s*standalone/.test(q) ? {matches: true, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}} : mm(q); })();"""
        try:
            with mock.patch.object(mac_app, "supported", lambda: True), mock.patch.object(mac_app, "ready", lambda: True), \
                    mock.patch.object(mac_app, "open_app", lambda: opened.append(1) or True), sync_playwright() as p:
                b = p.chromium.launch()
                errors = []
                pg = b.new_page(viewport={"width": 1440, "height": 900}); pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto("http://127.0.0.1:%d/" % port)
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn")
                wait_shell(pg)
                # signed in with an empty page (after an update the service is still starting): something turns until the data is there
                self.assertEqual(pg.evaluate("""async () => { const keep = loadAll; let go; loadAll = () => new Promise(r => { go = r; }).then(keep);
                    document.querySelector('#main').innerHTML = ''; const done = enterApp(); await new Promise(r => setTimeout(r, 0));
                    const shown = document.querySelector('#main .loading .spin') ? document.querySelector('#main .loading').innerText : '';
                    go(); await done; loadAll = keep; return shown; }"""), "Kontor wird geladen …")
                until(pg, "!document.querySelector('#main .loading') && document.querySelector('#main').childElementCount")
                # in the browser: the button, in the setup's step 1 and under Einstellungen -> Allgemein
                pg.evaluate("location.hash = '#setup'"); pg.wait_for_selector(".srow #mac-app-open")
                self.assertIn("Mac-App öffnen – im Dock mit rechter Maustaste", pg.query_selector(".srow").inner_text())
                buttons = "() => [...document.querySelectorAll('.srow:first-child .a button')].map(b => b.innerText)"
                self.assertEqual(pg.evaluate(buttons), ["Mac-App öffnen"])                      # still to do: only that
                pg.evaluate("S.CFG.ui = Object.assign({}, S.CFG.ui, {webapp: true}); route()"); until(pg, "document.querySelector('.srow.done')")
                self.assertEqual(pg.evaluate(buttons), ["Mac-App öffnen", "Anpassen"])          # done (the app ran once): its page too
                pg.evaluate("S.CFG.ui.webapp = false")
                pg.evaluate("location.hash = '#settings'"); pg.wait_for_selector("#webapp-row #mac-app-open")
                self.assertEqual(pg.inner_text("#webapp-row"), "Mac-App öffnen")
                pg.click("#mac-app-open"); until(pg, "!document.querySelector('#mac-app-open').disabled")
                self.assertEqual(opened, [1])
                self.assertFalse(pg.evaluate("SHELL"))
                # in Safari's web app: the button too, with why
                pg2 = b.new_page(viewport={"width": 1440, "height": 900}); pg2.add_init_script(standalone); pg2.on("pageerror", lambda e: errors.append(str(e)))
                pg2.goto("http://127.0.0.1:%d/#settings" % port)
                pg2.fill("#login-pw", "sehr-geheimes-passwort"); pg2.click("#login-btn"); wait_shell(pg2)
                pg2.evaluate("location.replace('#settings')"); pg2.wait_for_selector("#webapp-row #mac-app-open")
                self.assertIn("statt der Safari-App im Dock", pg2.inner_text("#webapp-row"))
                self.assertIn("Kontors eigene Mac-App", pg2.evaluate("asMicNote('granted', 'app', false).text"))
                # inside the Mac app: an app; the words of its menu (none of its own) and the theme go to it
                pg3 = b.new_page(viewport={"width": 1440, "height": 900}); pg3.add_init_script(shell); pg3.on("pageerror", lambda e: errors.append(str(e)))
                pg3.goto("http://127.0.0.1:%d/" % port)
                labels = pg3.evaluate("(window.__shell.find(m => m.labels) || {}).labels")
                self.assertEqual(set(labels), {"about", "settings", "hide", "hideOthers", "showAll", "quit", "file", "close", "print", "edit", "undo", "redo",
                                               "cut", "copy", "paste", "selectAll", "view", "reload", "actualSize", "zoomIn", "zoomOut", "fullScreen",
                                               "window", "minimize", "zoom", "help", "kontorHelp", "ok", "cancel", "find"})
                self.assertTrue(all(v and not v.startswith("mac_") for v in labels.values()), labels)
                self.assertEqual((labels["quit"], labels["cancel"]), ("Kontor beenden", "Abbrechen"))
                self.assertEqual(pg3.evaluate("window.__shell.filter(m => m.theme).map(m => m.theme)"), ["dark"])
                pg3.fill("#login-pw", "sehr-geheimes-passwort"); pg3.click("#login-btn"); wait_shell(pg3)
                self.assertTrue(pg3.evaluate("SHELL && APP_MODE"))
                pg3.evaluate("location.replace('#settings')"); pg3.wait_for_selector("#webapp-row .pill")
                self.assertEqual(pg3.inner_text("#webapp-row"), "Läuft als App")
                # no title bar of its own: the page as in the browser, the window buttons small in the top left corner where macOS
                # puts them (here: 7px from the top, ending 21px down) -- Kontor's name below them; in a narrow window the title row
                # below them too; the app learns where the page has something to click in the strip that moves the window
                self.assertFalse(pg.evaluate("document.body.classList.contains('mac-chrome')"))
                until(pg3, "document.body.classList.contains('mac-chrome')")
                top = "document.querySelector('.topbar h1').getBoundingClientRect().top"
                self.assertEqual(pg3.evaluate(top), pg.evaluate(top))
                self.assertGreaterEqual(pg3.evaluate("document.querySelector('.side .brand').getBoundingClientRect().top"), 21 + 12)
                pg3.set_viewport_size({"width": 800, "height": 900}); until(pg3, "getComputedStyle(document.querySelector('#menu-btn')).display !== 'none'")
                for sel in ('#menu-btn', '.topbar h1'):
                    self.assertGreaterEqual(pg3.evaluate("document.querySelector('%s').getBoundingClientRect().top" % sel), 21 + 4, sel)
                pg3.set_viewport_size({"width": 1440, "height": 900})
                until(pg3, """(() => { const q = document.querySelector('.topbar .page-hq').getBoundingClientRect(), d = (window.__shell.filter(m => m.drag).pop() || {}).drag || [];
                    return d.some(h => JSON.stringify(h) === JSON.stringify([q.left, q.top, q.width, q.height].map(Math.round))); })()""")
                pg3.evaluate("window.dispatchEvent(new CustomEvent('kontorchrome', {detail: {tb: 0, tl: 0, ly: 0, lb: 0}}))")          # full screen: as in the browser
                self.assertFalse(pg3.evaluate("document.body.classList.contains('mac-chrome')"))
                until(pg3, "JSON.stringify((window.__shell.filter(m => m.drag).pop() || {}).drag) === '[]'")
                pg3.select_option("#e-theme", "light"); until(pg3, "window.__shell.some(m => m.theme === 'light')")
                pg3.select_option("#e-theme", "auto"); until(pg3, "window.__shell.some(m => m.theme === 'auto')")          # like macOS: the window follows it
                # the microphone there: macOS's permission for the app -- asked once, then for good
                self.assertEqual(pg3.evaluate("asMicNote('prompt', 'shell', false)"), {"ask": True, "text": "macOS fragt einmal – danach nie wieder."})
                self.assertIn("Dauerhaft erlaubt", pg3.evaluate("asMicNote('granted', 'shell', true).text"))
                self.assertEqual(pg3.evaluate("asMicNote('denied', 'shell', false).pill"), "warn")
                pg3.evaluate("""document.body.insertAdjacentHTML('beforeend', '<div id="as-mic-perm"></div>'); asMicPerm()""")
                pg3.wait_for_selector("#as-mic-perm #as-mic-ask")
                pg3.evaluate("window.__mic = 'granted'"); pg3.click("#as-mic-perm #as-mic-ask")
                until(pg3, "document.querySelector('#as-mic-perm').innerText.includes('Dauerhaft erlaubt')")
                self.assertEqual(pg3.evaluate("window.__shell.filter(m => m.mic).map(m => m.mic)")[-2:], ["ask", "state"])
                # printing: the app's own before/after print around macOS's dialog -- with the browser's own as well, each once
                pg3.evaluate("localStorage.setItem('kontor.theme', 'dark'); applyTheme('dark')")
                pg3.evaluate("window.dispatchEvent(new Event('beforeprint')); window.dispatchEvent(new Event('beforeprint'))")
                self.assertEqual(pg3.evaluate("document.documentElement.dataset.theme"), "light")
                pg3.evaluate("window.dispatchEvent(new Event('afterprint')); window.dispatchEvent(new Event('afterprint'))")
                self.assertEqual(pg3.evaluate("[document.documentElement.dataset.theme, PRINT.on]"), ["dark", False])
                self.assertEqual(errors, [])
                b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.stop.set()
            shutil.rmtree(d, ignore_errors=True)


class KeysFindBrowserTest(unittest.TestCase):
    """Keys: ⌘F goes to the page's own search (help, transactions); the help's search stays in view while reading. In the Mac app
    its menu gets the commands with their keys (no key handled twice), ⌘F there opens a find bar where the page has no search of
    its own -- hits counted and marked, ↩ goes on, esc closes; the keys show in the tooltips only where they work."""

    def test_keys_and_find(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-keys-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege")))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        shell = """window.__shell = []; window.webkit = {messageHandlers: {kontor: {postMessage: m => { window.__shell.push(m); return Promise.resolve(true); }}}};"""
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                errors = []
                pg = b.new_page(viewport={"width": 1440, "height": 900}); pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto("http://127.0.0.1:%d/" % port)
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn")
                wait_shell(pg)
                # in a browser: ⌘F to the help's search, which stays below the title bar while reading
                pg.evaluate("location.hash = '#help'"); pg.wait_for_selector("#help-q")
                pg.click("#help-body"); pg.keyboard.press("Meta+f")
                self.assertEqual(pg.evaluate("document.activeElement.id"), "help-q")
                pg.evaluate("document.scrollingElement.scrollTop = 4000"); until(pg, "document.scrollingElement.scrollTop > 2000")
                top, bar = pg.evaluate("[document.querySelector('#help-q').getBoundingClientRect().top, document.querySelector('.topbar').getBoundingClientRect().bottom]")
                self.assertTrue(bar - 1 <= top < bar + 30, (top, bar))
                self.assertIn("(⌘F)", pg.get_attribute("#help-q", "title"))
                # typing goes to the first hit (in the section that fits best), ↩ / ⌘G to the next, ⇧↩ back -- the current one marked stronger and in view
                pg.fill("#help-q", "MoneyMoney"); until(pg, "document.querySelectorAll('#help-body mark.hm').length > 3 && document.querySelector('#help-body mark.hm.on')")
                cur = lambda: pg.evaluate("HELP.marks.findIndex(m => m.classList.contains('on'))")          # (the best section's first: test_findable)
                inview = "(r => r.top >= 0 && r.bottom <= innerHeight)(document.querySelector('#help-body mark.hm.on').getBoundingClientRect())"
                self.assertEqual(cur(), 0); until(pg, inview)
                pg.keyboard.press("Enter"); self.assertEqual(cur(), 1); pg.keyboard.press("Enter"); self.assertEqual(cur(), 2); until(pg, inview)
                pg.keyboard.press("Shift+Enter"); self.assertEqual(cur(), 1)
                pg.keyboard.press("Meta+g"); self.assertEqual(cur(), 2)
                self.assertTrue(pg.inner_text("#help-n").startswith("3 von "), pg.inner_text("#help-n"))
                pg.fill("#help-q", "")
                # Auto-Buchungen: all left out, then one chosen -- a booking the recalculation brings anew is not chosen by itself
                off = pg.evaluate("""async () => {
                  const o = api, keep = route; route = async () => {};
                  BOOK.runs = {last_run: {dry_run: true, proposals: [{key: 'a', amount: 1}, {key: 'b', amount: 2}]}}; BOOK.off = new Set(['b']); BOOK.extra = {}; BOOK.pick = true;
                  api = async (p, b) => p === '/api/bookings/plan' ? {proposals: [{key: 'a', amount: 1}, {key: 'neu', amount: 3}].filter(x => !b.hold.includes(x.key)), waiting: []} : o(p, b);
                  try { await bkRecalc(); return [...BOOK.off].sort().concat([bkChosen(BOOK.runs.last_run)]); } finally { api = o; route = keep; BOOK.runs = null; BOOK.off = new Set(); BOOK.extra = {}; BOOK.pick = false; BOOK.calc = null; }
                }""")
                # settings save themselves: a field changed is saved, no button to click
                pg.evaluate("location.hash = '#settings/moneymoney'"); pg.wait_for_selector("#e-intervall")
                self.assertIsNone(pg.query_selector("#save-settings"))
                pg.fill("#e-intervall", "45"); pg.press("#e-intervall", "Tab")
                until(pg, "(S.CFG.schedule || {}).interval_minutes === 45")
                self.assertEqual(store.load("config.json")["schedule"]["interval_minutes"], 45)
                self.assertEqual(off, ["b", "neu", 1])                                        # "Freigeben (1)": only what is ticked
                # transactions: its search; a page without one: the browser's find (nothing of Kontor's)
                pg.evaluate("location.hash = '#transactions'"); pg.wait_for_selector("#uf-q")
                pg.click("h1"); pg.keyboard.press("Meta+f")
                self.assertEqual(pg.evaluate("document.activeElement.id"), "uf-q")
                pg.evaluate("location.hash = '#overview'"); until(pg, "S.tab === 'overview' && !document.querySelector('#uf-q')")
                self.assertFalse(pg.evaluate("kontorCmd('find') && !!document.querySelector('#find')"))
                # tooltips: the browser keeps ⇧⌘R and ⌘1-9 -- not shown; ⌘S on a save button is
                self.assertNotIn("⌘", pg.get_attribute("#sync-btn", "title") + pg.get_attribute("#lock-btn", "title")); self.assertFalse(pg.get_attribute("#nav a[href='#overview']", "title"))
                pg.evaluate("location.hash = '#accounts/rules'"); pg.wait_for_selector("#main [data-cmd-s]", state="attached")
                self.assertTrue(pg.evaluate("[...document.querySelectorAll('#main [data-cmd-s]')].every(b => b.title.endsWith('(⌘S)'))"))
                # Safari's web app in the Dock: ⌘R stays the browser's (reload, as everywhere), ⇧⌘R syncs with MoneyMoney
                standalone = """(() => { const mm = window.matchMedia.bind(window);
                    window.matchMedia = q => /display-mode:\\s*standalone/.test(q) ? {matches: true, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}} : mm(q); })();"""
                pg2 = b.new_page(viewport={"width": 1440, "height": 900}); pg2.add_init_script(standalone); pg2.on("pageerror", lambda e: errors.append(str(e)))
                pg2.goto("http://127.0.0.1:%d/" % port)
                pg2.fill("#login-pw", "sehr-geheimes-passwort"); pg2.click("#login-btn"); wait_shell(pg2)
                until(pg2, "APP_MODE && !SHELL && !SYNC.busy && (document.querySelector('#sync-btn').title || '').includes('(⇧⌘R)')")     # (set with the first status)
                keys = pg2.evaluate("""(() => { let n = 0; const keep = syncNow; syncNow = () => { n++; };
                    const press = shift => { const e = new KeyboardEvent('keydown', {key: shift ? 'R' : 'r', metaKey: true, shiftKey: shift, bubbles: true, cancelable: true});
                        document.dispatchEvent(e); return [e.defaultPrevented, n]; };
                    const r = [press(false), press(true)]; syncNow = keep; return r; })()""")
                self.assertEqual(keys, [[False, 0], [True, 1]])
                pg2.close()
                # in the Mac app: its menu gets the commands; the page itself leaves the keys to it
                pg3 = b.new_page(viewport={"width": 1440, "height": 900}); pg3.add_init_script(shell); pg3.on("pageerror", lambda e: errors.append(str(e)))
                pg3.goto("http://127.0.0.1:%d/" % port)
                until(pg3, "window.__shell.some(m => m.commands)")
                first = pg3.evaluate("window.__shell.filter(m => m.commands).pop().commands")
                self.assertEqual({c["id"]: (c["key"], c["shift"], c["on"]) for c in first if c["id"] in ("sync", "find", "findPrev", "lock")},
                                 {"sync": ("r", True, False), "find": ("f", False, True), "findPrev": ("g", True, False), "lock": ("l", False, False)})
                pg3.fill("#login-pw", "sehr-geheimes-passwort"); pg3.click("#login-btn"); wait_shell(pg3)
                until(pg3, "window.__shell.filter(m => m.commands).pop().commands.some(c => c.id === 'page9')")
                cm = {c["id"]: c for c in pg3.evaluate("window.__shell.filter(m => m.commands).pop().commands")}
                self.assertEqual((cm["page1"]["title"], cm["page1"]["key"], cm["page3"]["title"]), ("Übersicht", "1", "Cashflow"))
                self.assertTrue(cm["sync"]["on"] and cm["lock"]["on"]); self.assertEqual(cm["sync"]["title"], "Mit MoneyMoney abgleichen")
                self.assertTrue(all(c["title"] and not c["title"].startswith(("mac_", "find_")) for c in cm.values()))
                self.assertIn("(⇧⌘R)", pg3.get_attribute("#sync-btn", "title")); self.assertEqual(pg3.get_attribute("#nav a[href='#cashflow']", "title"), "Cashflow (⌘3)")
                key3 = pg3.evaluate("""(() => { const h = location.hash, e = new KeyboardEvent('keydown', {key: '3', metaKey: true, bubbles: true, cancelable: true});
                    document.dispatchEvent(e); return [e.defaultPrevented, location.hash === h]; })()""")
                self.assertEqual(key3, [False, True])                                              # the key is the menu's, not the page's
                pg3.evaluate("kontorCmd('page3')"); until(pg3, "location.hash === '#cashflow'")
                # Find: the bar, every hit counted, on with ↩ and the menu, closed with esc (the marks with it)
                pg3.evaluate("kontorCmd('page1')"); until(pg3, "S.tab === 'overview' && !!document.querySelector('#main .card')")
                word = pg3.evaluate("(document.querySelector('#nav a[href=\"#cashflow\"] span') || {}).textContent")
                pg3.evaluate("kontorCmd('find')"); pg3.wait_for_selector("#find #find-q")
                self.assertEqual(pg3.evaluate("document.activeElement.id"), "find-q")
                pg3.fill("#find-q", word); until(pg3, "FIND.hits.length > 0")
                n = pg3.evaluate("FIND.hits.length")
                self.assertEqual(pg3.inner_text("#find-n"), "1 von %d" % n)
                if n > 1:
                    pg3.press("#find-q", "Enter"); until(pg3, "FIND.i === 1")
                    pg3.evaluate("kontorCmd('findPrev')"); until(pg3, "FIND.i === 0")
                self.assertTrue(pg3.evaluate("!window.Highlight || (CSS.highlights.get('kontor-find').size === %d && CSS.highlights.get('kontor-find-now').size === 1)" % n))
                self.assertTrue(pg3.evaluate("window.__shell.filter(m => m.commands).pop().commands.find(c => c.id === 'findNext').on"))
                pg3.fill("#find-q", "zzzz-nirgends"); until(pg3, "document.querySelector('#find').classList.contains('none')")
                self.assertEqual(pg3.inner_text("#find-n"), "Nicht gefunden")
                pg3.fill("#find-q", ""); until(pg3, "!window.Highlight || CSS.highlights.get('kontor-find').size === 0")          # the text gone: the marks too
                pg3.fill("#find-q", word); until(pg3, "FIND.hits.length > 0")
                pg3.press("#find-q", "Escape"); until(pg3, "!document.querySelector('#find')")
                self.assertTrue(pg3.evaluate("!window.Highlight || [...CSS.highlights.values()].every(h => h.size === 0)"))          # closed: nothing marked
                # ⌘F again closes it, so does a click anywhere else -- a click in the bar does not
                pg3.evaluate("kontorCmd('find')"); pg3.wait_for_selector("#find"); pg3.evaluate("kontorCmd('find')"); until(pg3, "!document.querySelector('#find') && !FIND.open")
                pg3.evaluate("kontorCmd('find')"); pg3.wait_for_selector("#find"); pg3.click("#find-n"); self.assertTrue(pg3.evaluate("FIND.open"))
                pg3.click("#main"); until(pg3, "!document.querySelector('#find') && !FIND.open")
                # on the help page Find is the help's own search, also in the app
                pg3.evaluate("kontorCmd('find')"); pg3.wait_for_selector("#find"); pg3.press("#find-q", "Escape")
                pg3.evaluate("location.replace('#help')"); pg3.wait_for_selector("#help-q")
                pg3.evaluate("kontorCmd('find')")
                self.assertEqual(pg3.evaluate("[document.activeElement.id, !!document.querySelector('#find')]"), ["help-q", False])
                # locked: what needs Kontor open goes off in the menu
                pg3.click("#lock-btn"); pg3.wait_for_selector("#login:not(.hidden)")
                until(pg3, "(window.__shell.filter(m => m.commands).pop().commands.find(c => c.id === 'sync') || {}).on === false")
                self.assertEqual(errors, [])
                b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.stop.set()
            shutil.rmtree(d, ignore_errors=True)


class PageFlowsBrowserTest(unittest.TestCase):
    """What the pages do around a click (found reading the code before 3.18.0): the setup closes and leads to the overview; a
    page that saves itself never asks about unsaved changes -- leaving it saves what was typed, and the next page waits for
    that; "Trotzdem speichern" does what the save button does afterwards; a look at Tailscale that fails is asked once, not
    without end; a request that fails says so; a rule keeps what its form does not show; an answer that arrives late never
    becomes the page's state."""

    def _page(self, check, change=None, tz=None, errors_expected=False, clock=None):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-flows-")
        cfg = config_for_test(os.path.join(d, "Belege"))
        if change:
            change(cfg)
        store = new_store(d); store.save("config.json", cfg)
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                ctx = b.new_context(viewport={"width": 1440, "height": 900}, **({"timezone_id": tz} if tz else {}))
                if clock:
                    ctx.clock.install(time=clock)          # the page's own clock (it goes on from there)
                pg = ctx.new_page()
                errors, dialogs = [], []
                pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.on("dialog", lambda dl: (dialogs.append(dl.message), dl.dismiss()))          # a question nobody answers: "no"
                pg.goto("http://127.0.0.1:%d/" % port)
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn")
                wait_shell(pg)
                check(pg, app, store, dialogs)
                if not errors_expected:
                    self.assertEqual(errors, [])
                b.close()
                return errors
        finally:
            srv.shutdown(); srv.server_close()
            app.stop.set()
            shutil.rmtree(d, ignore_errors=True)

    def test_setup_closes(self):
        """ "Einrichtung abschließen" with every needed step done: saved, on to the overview, out of the menu -- and back again.
        (It threw "go is not a function" since 3.14.5; the old test only clicked while nothing was missing, which never was.)"""
        def check(pg, app, store, dialogs):
            pg.evaluate("location.hash = '#accounts'"); pg.wait_for_selector("#save-konten"); pg.click("#save-konten")      # every account confirmed
            until(pg, "!!S.DATA && !(S.DATA.accounts_new || []).length", 90)
            pg.evaluate("location.hash = '#accounts/positions'"); pg.wait_for_selector("#kp-next"); pg.click("#kp-next")      # the positions taken over
            until(pg, "positionsConfirmed() && location.hash === '#accounts/rules'"); quiet(pg)
            pg.evaluate("location.hash = '#setup'"); pg.wait_for_selector("#setup-done")
            self.assertFalse(pg.evaluate("setupMissing() || document.querySelector('#setup-done').disabled"))
            pg.click("#setup-done")
            until(pg, "location.hash === '#overview' && S.tab === 'overview' && SCROLL.key === 'overview/'")
            until(pg, "S.CFG.ui.setup_done === true && document.querySelector('#nav-setup').classList.contains('hidden')")
            self.assertIs(store.load("config.json")["ui"]["setup_done"], True)
            pg.evaluate("location.hash = '#setup'"); pg.wait_for_selector("#setup-again"); pg.click("#setup-again"); pg.wait_for_selector("#setup-done")
            until(pg, "S.CFG.ui.setup_done === false && !document.querySelector('#nav-setup').classList.contains('hidden')")
            self.assertEqual(dialogs, [])
        self._page(check)

    def test_settings_are_saved_when_the_page_is_left(self):
        def check(pg, app, store, dialogs):
            sched = lambda: store.load("config.json").get("schedule") or {}
            drawn = lambda tab: until(pg, "S.tab === '%s' && SCROLL.key.startsWith('%s/') && !document.querySelector('#main .loading')" % (tab, tab))
            # typed, then straight on to another tab: saved before that page is drawn, no question
            pg.evaluate("location.hash = '#settings/moneymoney'"); pg.wait_for_selector("#e-intervall"); quiet(pg)
            pg.fill("#e-intervall", "45"); pg.click("#main .tabs button[data-next='#settings/access']")
            pg.wait_for_selector("#e-sperre")
            self.assertEqual((sched()["interval_minutes"], pg.evaluate("location.hash"), dialogs), (45, "#settings/access", []))
            # ... on to a page that is drawn at once (nothing to load): saved from the fields that stood on the page
            pg.evaluate("location.hash = '#settings/moneymoney'"); pg.wait_for_selector("#e-voll"); quiet(pg)
            pg.fill("#e-voll", "20"); pg.click("#nav a[href='#cashflow']"); drawn("cashflow")
            self.assertEqual((sched()["full_read_days"], sched()["interval_minutes"], dialogs), (20, 45, []))
            # ... without leaving the field at all (a key from the Mac app's menu): what stands in it is saved
            pg.evaluate("location.hash = '#settings/moneymoney'"); pg.wait_for_selector("#e-monate"); quiet(pg)
            pg.fill("#e-monate", "12"); pg.evaluate("go('#overview')"); drawn("overview")
            self.assertEqual((store.load("config.json")["balance"]["months_back"], dialogs), (12, []))
            quiet(pg)
            # what cannot be saved (no address at GitHub): said on the page that follows -- nothing saved, nothing asked
            pg.evaluate("location.hash = '#settings/updates'"); pg.wait_for_selector("#e-up-repo"); quiet(pg)
            pg.fill("#e-up-repo", "kein projekt"); pg.click("#nav a[href='#overview']"); drawn("overview")
            self.assertIn("GitHub-Adresse", pg.inner_text("#toast"))
            self.assertEqual((store.load("config.json")["updates"].get("repo") or "stecrz/Kontor", dialogs), ("stecrz/Kontor", []))
            # a switch of the iPhone's access that fails is nothing "unsaved": the next page comes without a question
            pg.evaluate("location.hash = '#settings/access'"); pg.wait_for_selector("#fz-modus:not([disabled])")
            pg.evaluate("""(() => { const a0 = api; window.__api0 = a0;
                api = async (p, b, ...r) => { if (p === '/api/remote' && b) throw new Error('geht gerade nicht'); return a0(p, b, ...r); }; })()""")
            pg.select_option("#fz-modus", "bearbeiten"); until(pg, "document.body.innerText.includes('geht gerade nicht')")
            pg.evaluate("void (api = window.__api0)")
            pg.fill("#pw-neu", "nur getippt")                                                    # (the password has its own button: never saved by itself)
            pg.click("#main .tabs button[data-next='#settings/receipts']"); pg.wait_for_selector("#e-bl-ordner")
            self.assertEqual(dialogs, [])
        self._page(check)

    def test_save_anyway_does_what_follows_the_save(self):
        giro = F.uid("priv.giro") + " | Hausbank Giro"

        def check(pg, app, store, dialogs):
            # "Speichern", and the page left before the save's last answer is there: the report is built anew all the same
            # (it was not, and the page's code failed on the line that was gone)
            pg.evaluate("location.hash = '#accounts'"); pg.wait_for_selector("#save-konten"); quiet(pg)
            pg.evaluate("""(() => { const a0 = api; window.__api0 = a0; Object.assign(window, {__calls: [], __put: false, __free: null});
                api = async (p, b, m, ...r) => { window.__calls.push(p);
                  if (p === '/api/config' && m === 'PUT') { const res = await a0(p, b, m, ...r); window.__put = true; return res; }
                  if (p === '/api/status' && window.__put && !window.__free) await new Promise(go => { window.__free = go; });
                  return a0(p, b, m, ...r); }; })()""")
            pg.click("#save-konten"); until(pg, "!!window.__free")
            pg.evaluate("go('#overview')"); until(pg, "S.tab === 'overview' && SCROLL.key === 'overview/' && !document.querySelector('#findings-k2')")
            pg.evaluate("window.__free()"); until(pg, "window.__calls.includes('/api/report/rebuild')")
            pg.evaluate("void (api = window.__api0)"); quiet(pg)
            # the booking rules: a rule with an error, saved anyway -- the page knows it is saved, and its next save is checked
            # against what it saved (it was refused as "changed meanwhile" until the page was loaded anew)
            pg.evaluate("location.hash = '#accounts/rules'"); pg.wait_for_selector("#save-rules", state="attached"); quiet(pg)
            pg.evaluate("""ref => { const it = document.querySelector('#loans .item'), s = it.querySelector('.f-konto'); it.open = true;
                s.insertAdjacentHTML('beforeend', '<option></option>'); s.lastElementChild.value = ref; s.value = ref;
                s.dispatchEvent(new Event('change', {bubbles: true})); }""", giro)                 # an account of a bank as the loan's: an error
            until(pg, "!document.querySelector('#save-rules').disabled")
            pg.click("#save-rules"); pg.wait_for_selector("#save-anyway")
            self.assertNotEqual(store.load("config.json")["loans"][0]["loan_account"], giro)
            pg.click("#save-anyway")
            until(pg, "document.querySelector('#save-rules').disabled && document.querySelector('#rules-state').textContent === t('regeln_gespeichert') && !DIRTY.on")
            self.assertEqual(store.load("config.json")["loans"][0]["loan_account"], giro)
            pg.fill("#loans .item .f-name", "Verkäuferdarlehen neu"); until(pg, "!document.querySelector('#save-rules').disabled")
            pg.click("#save-rules"); pg.wait_for_selector("#save-anyway")                          # the same error again, named ...
            self.assertIsNone(pg.query_selector("#findings .cfg-reload"))                           # ... and not "changed elsewhere, nothing saved"
            pg.click("#save-anyway"); stored(pg, lambda: store.load("config.json")["loans"][0]["name"] == "Verkäuferdarlehen neu")
            until(pg, "document.querySelector('#save-rules').disabled && !DIRTY.on"); quiet(pg)
            # the accounts: saved anyway, the report is built anew as after any save
            pg.evaluate("location.hash = '#accounts'"); pg.wait_for_selector("#save-konten"); quiet(pg)
            pg.evaluate("""(() => { const a0 = api; window.__api0 = a0; window.__calls = [];
                api = async (p, b, m, ...r) => { window.__calls.push(p);
                  if (p === '/api/config' && m === 'PUT' && !b.anyway) { const e = new Error('nein'); e.status = 400; e.data = {findings: [{severity: 'error', text: 'Ein Fehler'}]}; throw e; }
                  return a0(p, b, m, ...r); }; })()""")
            pg.click("#save-konten"); pg.wait_for_selector("#save-anyway")
            self.assertNotIn("/api/report/rebuild", pg.evaluate("window.__calls"))
            pg.click("#save-anyway"); until(pg, "window.__calls.includes('/api/report/rebuild')"); quiet(pg)
            # ... and "Speichern und weiter" (while Kontor is set up): saved anyway, the report anew, then on to the next step
            pg.evaluate("void (window.__calls = [])")
            pg.click("button[data-savenext='#accounts/history']"); pg.wait_for_selector("#save-anyway")
            self.assertEqual(pg.evaluate("[location.hash, window.__calls.includes('/api/report/rebuild')]"), ["#accounts", False])
            pg.click("#save-anyway"); until(pg, "location.hash === '#accounts/history' && window.__calls.includes('/api/report/rebuild')", 60)
            pg.evaluate("void (api = window.__api0)"); quiet(pg)
            self.assertEqual(dialogs, [])
        self._page(check)

    def test_access_asks_tailscale_once(self):
        def check(pg, app, store, dialogs):
            pg.evaluate("""(() => { const a0 = api; window.__api0 = a0; window.__n = 0;
                api = async (p, b, ...r) => { if (String(p).startsWith('/api/remote') && !String(p).startsWith('/api/remote/') && b === undefined) { window.__n++; throw new Error('Tailscale antwortet nicht'); }
                  return a0(p, b, ...r); }; S.remoteCache = null; })()""")
            pg.evaluate("location.hash = '#settings/access'"); pg.wait_for_selector("#fz-recheck")
            self.assertIn("Tailscale antwortet nicht", pg.inner_text("[data-ex='settings.access.iphone']"))
            pg.wait_for_timeout(700)                                     # (drawn again and again, it asked over a hundred times in this time)
            self.assertEqual(pg.evaluate("window.__n"), 1)
            self.assertIsNotNone(pg.query_selector("#e-sperre"))         # the Mac's own settings stand, whatever Tailscale says
            pg.click("#fz-recheck"); until(pg, "window.__n === 2 && !!document.querySelector('#fz-recheck:not(.busy)')")      # asked again: once
            pg.wait_for_timeout(400)
            self.assertEqual(pg.evaluate("window.__n"), 2)
            pg.evaluate("void (api = window.__api0)")
            pg.click("#fz-recheck"); pg.wait_for_selector("#fz-modus")   # an answer: the page is whole
            self.assertIsNone(pg.query_selector("#main .banner.err #fz-recheck"))
            # signed out meanwhile (401 -- the sign-in page stands in front): asked once, nothing kept, the page not drawn anew
            # for it; the page after the sign-in asks again
            pg.evaluate("""(() => { const a0 = api; window.__api0 = a0; window.__n = 0; S.remoteCache = null;
                api = async (p, b, ...r) => { if (p === '/api/remote' && b === undefined) { window.__n++; throw Object.assign(new Error('Nicht angemeldet'), {status: 401}); } return a0(p, b, ...r); };
                route(); })()""")
            until(pg, "window.__n === 1 && !S.remoteLoading"); pg.wait_for_timeout(400)
            self.assertEqual(pg.evaluate("[window.__n, S.remoteCache]"), [1, None])
            pg.evaluate("void (api = window.__api0)"); pg.evaluate("void route()"); pg.wait_for_selector("#fz-modus")
        self._page(check)

    def test_a_rule_keeps_what_its_form_does_not_show(self):
        kk, giro = F.uid("ga.kk") + " | Stadtbank Kontokorrent", F.uid("priv.giro") + " | Hausbank Giro"

        def change(cfg):          # as from a package: two accounts the loan is paid from, no monthly rate expected, a text of its own
            cfg["loans"][0].update(source_accounts=[kk, giro], expected_monthly=False)
            cfg["loans"][0]["booking"]["repayment_text"] = "Rate {date} · {tag}"

        def check(pg, app, store, dialogs):
            pg.evaluate("location.hash = '#accounts/rules'"); pg.wait_for_selector("#save-rules", state="attached"); quiet(pg)
            pg.evaluate("document.querySelector('#loans .item').open = true"); pg.fill("#loans .item .f-name", "Darlehen Verkäufer")
            pg.click("#save-rules"); stored(pg, lambda: store.load("config.json")["loans"][0]["name"] == "Darlehen Verkäufer")
            loan = store.load("config.json")["loans"][0]
            self.assertEqual(loan["source_accounts"], [kk, giro]); self.assertIs(loan["expected_monthly"], False)
            self.assertEqual(loan["booking"]["repayment_text"], "Rate {date} · {tag}"); self.assertEqual(loan["booking"]["category_interest"], "Zinsen")
            self.assertEqual(loan["interest"]["rate_list"], [{"from_date": "2025-11-20", "percent": 3.0}])
            until(pg, "document.querySelector('#save-rules').disabled && !DIRTY.on"); quiet(pg)
            # the account shown chosen anew: it is the first, none stands twice; "no interest" drops the interest as before
            got = pg.evaluate("""ref => { const it = document.querySelector('#loans .item'), s = it.querySelector('.f-quelle');
                s.insertAdjacentHTML('beforeend', '<option></option>'); s.lastElementChild.value = ref; s.value = ref; it.querySelector('.f-modell').value = '';
                const l = collectRules(true).loans[0]; return [l.source_accounts, 'interest' in l, '_new' in l]; }""", giro)
            self.assertEqual(got, [[giro], False, False])
            # the page drawn again and again: the choices of accounts it holds do not pile up
            n = pg.evaluate("(async () => { await route(); return AP.size; })()")
            self.assertEqual(pg.evaluate("(async () => { await route(); await route(); return AP.size; })()"), n)
            # the further account is named below the one shown. Another area chosen and no account yet: its line rests, the
            # account stays with the rule and is back with the next account chosen
            self.assertEqual(pg.evaluate("document.querySelector('#loans .item .f-quelle-more').textContent"), "Weitere Konten: Hausbank Giro")
            area = pg.evaluate("""() => { const it = document.querySelector('#loans .item'), q = it.querySelector('.f-quelle'), a = q.parentElement.querySelector('.ap-area'), m = it.querySelector('.f-quelle-more');
                a.selectedIndex = [...a.options].findIndex(o => !o.selected); a.dispatchEvent(new Event('change', {bubbles: true}));
                const none = [q.value, m.classList.contains('hidden'), collectRules(true).loans[0].source_accounts];
                q.selectedIndex = 1; q.dispatchEvent(new Event('change', {bubbles: true}));
                return [none, q.value, m.classList.contains('hidden'), collectRules(true).loans[0].source_accounts]; }""")
            self.assertEqual(area[0], ["", True, []]); self.assertFalse(area[2])
            self.assertEqual(area[3], [area[1]] + ([giro] if area[1].split(" | ")[0] != giro.split(" | ")[0] else []))
            # "Zahlungen von" set to none: no account the loan is paid from -- the further one goes with it (it came back before)
            none = pg.evaluate("""() => { const it = document.querySelector('#loans .item'), q = it.querySelector('.f-quelle');
                q.value = ''; q.dispatchEvent(new Event('change', {bubbles: true}));
                const now = [!!it.querySelector('.f-quelle-more'), JSON.parse(it.dataset.rest).source_accounts || null, collectRules(true).loans[0].source_accounts];
                q.selectedIndex = 1; q.dispatchEvent(new Event('change', {bubbles: true}));
                const again = collectRules(true).loans[0].source_accounts.length; q.value = ''; q.dispatchEvent(new Event('change', {bubbles: true}));
                return [now, again, JSON.parse(it.dataset.rest).expected_monthly]; }""")
            self.assertEqual(none, [[False, None, []], 1, False])
            pg.click("#save-rules"); stored(pg, lambda: store.load("config.json")["loans"][0]["source_accounts"] == [])
            self.assertIs(store.load("config.json")["loans"][0]["expected_monthly"], False)
        self._page(check, change)

    def test_a_new_loan_starts_on_the_local_day(self):
        """Half past midnight in Germany (the page's clock set to it: the day there is not UTC's yet): a new loan starts today."""
        from datetime import datetime, timezone

        def check(pg, app, store, dialogs):
            local, utc = pg.evaluate("[new Intl.DateTimeFormat('sv-SE').format(new Date()), new Date().toISOString().slice(0, 10)]")
            self.assertEqual((local, utc), ("2026-11-05", "2026-11-04"))
            pg.evaluate("location.hash = '#accounts/rules'"); pg.wait_for_selector("#add-loan"); quiet(pg); pg.click("#add-loan")
            self.assertEqual(pg.input_value("#loans .item:last-child .f-ab"), local)
            self.assertIn(local, pg.evaluate("t('sicherung_datei', isoToday())"))
        self._page(check, tz="Europe/Berlin", clock=datetime(2026, 11, 4, 23, 30, tzinfo=timezone.utc))

    def test_typed_and_saved_are_counted(self):
        """A page that saves itself knows what is typed and what is saved, however its saves overlap: typed on while a save
        waits for its last answer and left right then -- saved as well, once, though the page was asked to go twice, and the
        next page starts with nothing unsaved; a second field changed while the first one's save is still on its way -- both
        saved, nothing left "unsaved"."""
        def check(pg, app, store, dialogs):
            cfg = lambda: store.load("config.json")
            drawn = lambda tab: until(pg, "S.tab === '%s' && SCROLL.key.startsWith('%s/') && !document.querySelector('#main .loading')" % (tab, tab))
            # the status a save asks for after its PUT was answered: held back for the first save, until __free()
            hold = """(() => { const a0 = window.__api0 || api; window.__api0 = a0; Object.assign(window, {__puts: 0, __answered: 0, __held: false, __after: 0, __freed: false, __free: null});
                api = async (p, b, m, ...r) => {
                  if (p === '/api/config' && m === 'PUT') { const n = ++window.__puts, res = await a0(p, b, m, ...r); window.__answered = n; return res; }
                  if (p !== '/api/status') return a0(p, b, m, ...r);
                  const n = window.__answered, mine = n === 1 && !window.__held;
                  if (mine) { window.__held = true; await new Promise(go => { window.__free = go; }); }
                  const res = await a0(p, b, m, ...r); if (mine) window.__freed = true; else window.__after = n; return res; }; })()"""
            pg.evaluate("location.hash = '#settings/moneymoney'"); pg.wait_for_selector("#e-intervall"); quiet(pg)
            pg.evaluate(hold)
            pg.fill("#e-intervall", "45"); pg.press("#e-intervall", "Tab"); until(pg, "window.__held")
            pg.fill("#e-voll", "20")                                              # typed on, the field not left
            pg.evaluate("(() => { go('#overview'); route(); route(); })()")           # ... and away, asked more than once
            pg.wait_for_timeout(150); self.assertEqual(pg.evaluate("[S.tab, window.__puts]"), ["settings", 1])      # (waits for the save)
            pg.evaluate("window.__free()"); drawn("overview")
            self.assertEqual((cfg()["schedule"]["interval_minutes"], cfg()["schedule"]["full_read_days"]), (45, 20))
            self.assertEqual(pg.evaluate("[window.__puts, DIRTY.on]"), [2, False])
            pg.click("#nav a[href='#cashflow']"); drawn("cashflow"); self.assertEqual(dialogs, [])
            # field 2 changed while field 1 saves; the first save ends last
            pg.evaluate("location.hash = '#settings/moneymoney'"); pg.wait_for_selector("#e-intervall"); quiet(pg)
            pg.evaluate(hold)
            pg.fill("#e-intervall", "50"); pg.press("#e-intervall", "Tab"); until(pg, "window.__held")
            pg.fill("#e-monate", "6"); pg.press("#e-monate", "Tab"); until(pg, "window.__after === 2 && !DIRTY.on")      # all of it is saved by now
            pg.evaluate("window.__free()"); until(pg, "window.__freed"); pg.wait_for_timeout(100)
            self.assertFalse(pg.evaluate("DIRTY.on"))                              # ... and the first save, ending last, does not call it unsaved again
            self.assertEqual((cfg()["schedule"]["interval_minutes"], cfg()["balance"]["months_back"], pg.evaluate("window.__puts")), (50, 6, 2))
            pg.evaluate("void (api = window.__api0)"); quiet(pg)
            self.assertEqual(dialogs, [])
        self._page(check)

    def test_locked_while_typing(self):
        """Locked with something typed on a page that saves itself: the page stays as it is, nothing is sent while Kontor is
        locked and nothing is said over the sign-in ("Fehler: Nicht angemeldet" stood there) -- signed in again, the page's own
        save (DIRTY.leave) brings it in."""
        def check(pg, app, store, dialogs):
            pg.evaluate("location.hash = '#settings/receipts'"); pg.wait_for_selector("#e-bl-sub"); quiet(pg)
            pg.evaluate("""(() => { const a0 = api; window.__api0 = a0; window.__puts = 0;
                api = async (p, b, m, ...r) => { if (p === '/api/config' && m === 'PUT') window.__puts++; return a0(p, b, m, ...r); }; })()""")
            pg.fill("#e-bl-sub", "{year}/{month}")
            pg.evaluate("lockNow()"); pg.wait_for_selector("#login:not(.hidden)")
            pg.evaluate("void document.querySelector('#e-bl-sub').dispatchEvent(new Event('change', {bubbles: true}))")      # the field left as Kontor locks: its save comes due
            pg.wait_for_timeout(600)
            self.assertEqual(pg.evaluate("[window.__puts, DIRTY.on, typeof DIRTY.leave, document.querySelector('#e-bl-sub').value]"), [0, True, "function", "{year}/{month}"])
            self.assertEqual(pg.evaluate("document.querySelector('#toast').classList.contains('hidden') ? '' : document.querySelector('#toast').textContent"), "")
            pg.evaluate("(async () => { const r = await api('/api/login', {password: 'sehr-geheimes-passwort'}); S.csrf = r.csrf; await DIRTY.leave(); })()")
            self.assertEqual(store.load("config.json")["receipts"]["subfolder"], "{year}/{month}")
            self.assertEqual(pg.evaluate("[window.__puts, DIRTY.on]"), [1, False])
            pg.evaluate("void (api = window.__api0)")
        self._page(check)

    def test_a_failed_request_is_said(self):
        def check(pg, app, store, dialogs):
            toast = "(document.querySelector('#toast').classList.contains('hidden') ? '' : document.querySelector('#toast').textContent)"
            # nobody caught it: said (not prevented -- an error of the page's own code still shows as one)
            pg.evaluate("void Promise.reject(Object.assign(new Error('Der Mac antwortet nicht'), {status: 503}))")
            until(pg, toast + " === 'Der Mac antwortet nicht'")
            # signed out meanwhile: the sign-in page says it, no second message
            pg.evaluate("document.querySelector('#toast').classList.add('hidden'); void Promise.reject(Object.assign(new Error('Nicht angemeldet'), {status: 401}))")
            pg.wait_for_timeout(300)
            self.assertEqual(pg.evaluate(toast), "")
        errors = self._page(check, errors_expected=True)
        self.assertEqual(len(errors), 2, errors); self.assertIn("Der Mac antwortet nicht", errors[0])

    def test_single_places(self):
        def check(pg, app, store, dialogs):
            run = lambda js: pg.evaluate("(async () => { " + js + " })()")
            # an address that is no page (a name every object has): the overview
            pg.evaluate("location.hash = '#constructor'")
            until(pg, "S.tab === 'overview' && document.querySelector('#page-title').textContent.startsWith(t('uebersicht'))")
            # tax: the share as it is counted with, not rounded to whole per cent
            pg.evaluate("location.hash = '#tax'"); pg.wait_for_selector("#st-ent"); quiet(pg)
            tax = run("const e = S.DATA.tax.entities.find(x => x.share), was = e.share; e.share = 0.125; S.steuerEnt = e.uuid; try { return vSteuer(); } finally { e.share = was; }")
            self.assertIn("Anteil 12,5 %)", tax); self.assertIn("davon Anteil 12,5 %", tax); self.assertNotIn("13 %", tax)
            # values from the settings that are no numbers (a package from elsewhere) stay text
            inj = run("""const cfg = S.CFG, st = S.STATUS; S.CFG = JSON.parse(JSON.stringify(cfg)); S.STATUS = JSON.parse(JSON.stringify(st));
                S.CFG.schedule = {automatic: true, interval_minutes: '"><img id="inj1">', full_read_days: '"><img id="inj2">'}; S.CFG.balance.months_back = '"><img id="inj3">';
                Object.assign(S.STATUS.service, {automatic: true, interval_minutes: '<img id="inj4">'});
                IM.edit = {partners: [{name: 'A', share_percent: '"><img id="inj5">', tax_rate_percent: '"><img id="inj6">'}], loans: []};
                const d = document.createElement('div');
                try { d.innerHTML = await vEinstellungenMM() + vImmoKalk({calcs: [], loan_accounts: {}}, null); return [d.querySelectorAll('[id^=inj]').length, d.querySelectorAll('#e-intervall, #e-voll, #e-monate, [data-p$=\".share_percent\"]').length]; }
                finally { S.CFG = cfg; S.STATUS = st; IM.edit = null; IM.editFor = null; }""")
            self.assertEqual(inj, [0, 4])
            # the small buttons to remove something say what they do (a name for VoiceOver, a tooltip)
            named = run("""IM.edit = {partners: [{name: 'A'}], loans: []};
                const d = document.createElement('div');
                try { d.innerHTML = posRow('a', 'b') + vImmoDokumente({documents: [{id: '1', title: 'T', path: '/x'}]}) + vImmoKalk({calcs: [], loan_accounts: {}}, null); }
                finally { IM.edit = null; IM.editFor = null; }
                return [...d.querySelectorAll('.del-row, .doc-del, .im-ges-del')].map(b => [b.title, b.getAttribute('aria-label')]);""")
            self.assertEqual(named, [["Entfernen", "Entfernen"]] * 3)
            # a backup that is not encrypted (Kontor wrote such before 3.9.27): too old, said in the service's own words -- not
            # "no package", nothing sent, never shown as a package
            old = run("""const keep = api, sent = []; api = async (p, ...r) => { sent.push(p); return keep(p, ...r); }; document.querySelector('#toast').textContent = '';
                try { await readPkgFile(new File([JSON.stringify({kontor_backup: 1, version: '3.9.20', created: '2025-01-01', config: {loans: []}})], 'Kontor-Sicherung.json'));
                  return [document.querySelector('#toast').textContent, sent.length, PKG]; }
                finally { api = keep; }""")
            self.assertIn("Kontor 3.9.20", old[0]); self.assertIn("3.18.0", old[0]); self.assertNotIn("{", old[0])
            self.assertNotIn(pg.evaluate("t('err_kein_paket')"), old[0]); self.assertEqual(old[1:], [0, None])
            # Kategorisieren: nothing read yet is said, not "nothing open"; an answer arriving late is not the page's state;
            # "Alle ... eintragen": the error of one category stands with what the others came to
            pg.evaluate("location.hash = '#categories'"); pg.wait_for_selector("#kz-min"); quiet(pg)
            tag = run("""const a0 = api; let n = 0, go; const gate = new Promise(r => { go = r; });
                api = async (p, ...r) => { if (!String(p).startsWith('/api/categories/unassigned')) return a0(p, ...r);
                  const k = ++n, res = await a0(p, ...r); res.tag = k === 1 ? 'old' : 'new'; if (k === 1) await gate; return res; };
                try { const first = route(), second = route(); await second; go(); await first; return KZ.open.tag; } finally { api = a0; }""")
            self.assertEqual(tag, "new")
            hint = run("""const a0 = api; api = async (p, ...r) => String(p).startsWith('/api/categories/unassigned') ? {open: 0, groups: [], groups_total: 0, hint: 'Noch kein Lauf'} : a0(p, ...r);
                try { await route(); return document.querySelector('#main').innerText; } finally { api = a0; await route(); }""")
            self.assertIn("Noch kein Lauf", hint); self.assertNotIn(pg.evaluate("t('nichts_offen_2')"), hint)
            said = run("""const keep = [assignCats, loadAll, route, window.confirm, KZ.open, KZ.level, KZ.aus]; let n = 0, done;
                const fin = new Promise(r => { done = r; });
                assignCats = async () => { if (++n === 2) throw new Error('Kategorie fehlt'); return {mm: {written: 3}}; }; loadAll = async () => {}; route = async () => { done(); }; window.confirm = () => true;
                Object.assign(KZ, {level: '', aus: {}, open: {groups: [{key: 'g', level: 'high', count: 2, ids: [1, 2], proposals: {1: 'A', 2: 'B'}, levels: {1: 'high', 2: 'high'}}]}});
                const box = document.createElement('div'); box.innerHTML = '<button id="kz-alle"></button>'; bindZuordnen(box);
                try { box.querySelector('#kz-alle').click(); await fin; return document.querySelector('#toast').textContent; }
                finally { [assignCats, loadAll, route, window.confirm, KZ.open, KZ.level, KZ.aus] = keep; }""")
            self.assertIn("Kategorie fehlt", said); self.assertIn(pg.evaluate("t('0_in_moneymoney_gesetzt', 3)"), said)
            # "Wieder vorschlagen": tried again only while a check is running (409) -- any other error is said once
            again = run("""const keep = [api, routeKeeping]; let n = 0, m = 0; routeKeeping = async () => {};
                try {
                  api = async (p, ...r) => { if (p === '/api/bookings/refresh') { n++; throw Object.assign(new Error('gesperrt'), {status: 500}); } return keep[0](p, ...r); };
                  await Promise.race([nbRefresh(), new Promise(r => setTimeout(r, 2500))]);
                  api = async (p, ...r) => { if (p === '/api/bookings/refresh') { if (++m === 1) throw Object.assign(new Error('läuft'), {status: 409}); return {status: 'ok'}; } return keep[0](p, ...r); };
                  await nbRefresh(); return [n, m];
                } finally { [api, routeKeeping] = keep; }""")
            self.assertEqual(again, [1, 2])
            # a property: the request to delete it refused (an iPhone that may only look) -- said, and no error of the page
            pid = run("const r = await api('/api/properties', {action: 'create', name: 'Haus', area: S.CFG.areas[0].id}); S.CFG = await api('/api/config'); return r.property.id;")
            pg.evaluate("location.hash = '#properties/%s'" % pid); pg.wait_for_selector("#im-del")
            pg.evaluate("""(() => { const a0 = api; window.__api0 = a0; window.__confirm0 = window.confirm; window.confirm = () => true;
                api = async (p, b, ...r) => { if (p === '/api/properties' && b) throw Object.assign(new Error('Von diesem Gerät nur ansehen'), {status: 403}); return a0(p, b, ...r); }; })()""")
            pg.click("#im-del"); until(pg, "document.querySelector('#toast').textContent === 'Von diesem Gerät nur ansehen'")
            pg.evaluate("(() => { api = window.__api0; window.confirm = window.__confirm0; })()")
            # planning: "Hinzufügen" clicked twice adds one event; a field of the assumptions left empty keeps its value
            pg.evaluate("location.hash = '#planning'"); pg.wait_for_selector(".ev-row"); quiet(pg)
            area = pg.evaluate("S.area || S.DATA.main_area")
            pg.evaluate("""(() => { const rows = document.querySelectorAll('.ev-row'), row = rows[rows.length - 1], b = row.querySelector('.ev-save');
                row.querySelector('.ev-text').value = 'Bonus'; row.querySelector('.ev-betrag').value = '1000'; b.click(); b.click(); })()""")
            until(pg, "[...document.querySelectorAll('.ev-row')].some(r => r.querySelector('.ev-del') && r.querySelector('.ev-text').value === 'Bonus')"); quiet(pg)
            self.assertEqual(len([e for e in (app.plan_all()["areas"].get(area) or {}).get("events") or [] if e.get("text") == "Bonus"]), 1)
            sent = run("""const keep = planRule; let got = null; planRule = b => { got = b; };
                try { document.querySelector('#p_horizont').value = ''; document.querySelector('#p_infl').value = ''; document.querySelector('#p_rendite').value = '4'; document.querySelector('#p_save').click(); return JSON.parse(JSON.stringify(got.parameter)); }
                finally { planRule = keep; await route(); }""")
            self.assertNotIn("horizon_months", sent); self.assertNotIn("inflation_percent_pa", sent); self.assertEqual(sent["return_percent_pa"], 4)
            # transactions: the question before a category is assigned to one transaction says "1 Umsatz"
            pg.evaluate("location.hash = '#transactions'"); pg.wait_for_selector("#ums-table tbody tr"); quiet(pg)
            late = run("""const a0 = api; let n = 0, go; const gate = new Promise(r => { go = r; });
                api = async (p, ...r) => { if (!String(p).startsWith('/api/transactions?')) return a0(p, ...r);
                  const k = ++n, res = await a0(p, ...r); res.tag = k === 1 ? 'old' : 'new'; if (k === 1) await gate; return res; };
                try { const first = route(), second = route(); await second; go(); await first; return UMS.tag; } finally { api = a0; }""")
            self.assertEqual(late, "new")                                          # (the list, too, is that of the newest draw)
            pg.click("#ums-table tbody tr:first-child input.sel"); pg.wait_for_selector("#bulk-cat")
            pg.fill("#bulk-cat", "Wohnen › Miete"); pg.click("#bulk-cat-btn")
            self.assertEqual(dialogs, ["1 Umsatz die Kategorie „Wohnen › Miete“ zuweisen?"]); del dialogs[:]
            # the assistant: a question still on its way when another conversation is opened never becomes that one's
            talk = run("""const a0 = api, asked = []; let go; const gate = new Promise(r => { go = r; });
                api = async (p, b, ...r) => { if (!String(p).startsWith('/api/assistant/')) return a0(p, b, ...r); asked.push(p);
                  if (p === '/api/assistant/ask') { await gate; return {job: 'j-old', conversation: 'c-old'}; } return {}; };
                try { const sent = asSend('Was ist offen?'); await asNew(); go(); await sent; await new Promise(r => setTimeout(r, 0));
                  return [AS.conv, AS.job, AS.msgs.length, AS.busy, asked.filter(p => p.includes('/poll')).length]; }
                finally { api = a0; }""")
            self.assertEqual(talk, ["", None, 0, False, 0])
            # ... the tick of a proposed change has a name; what is open: "Erledigen" only where its question fits and may be
            # carried out (a conflict is decided on its page, approvals take the right to book)
            self.assertIn('aria-label="Planwert März"', pg.evaluate("asCard({id: 'e1', state: 'queued', title: 'Planwert März'}, true, '', '', '', '')"))
            todo = run("""const keep = AS.open_items, d = document.createElement('div'), st = book => ({ready: true, settings: {rights: {categorize: true, transactions: true, figures: true, book}}});
                AS.open_items = [['warn', 'Konflikt', '#categories/conflicts', 'categorize'], ['warn', 'Offen', '#categories', 'categorize'], ['warn', 'Buchungen', '#bookings', 'bookings']];
                const does = a => { d.innerHTML = asOpenDraw(a); return [...d.querySelectorAll('.as-todo-i')].map(r => !!r.querySelector('.as-do')); };
                try { return [does(st(false)), does(st(true))]; } finally { AS.open_items = keep; }""")
            self.assertEqual(todo, [[False, True, False], [False, True, True]])
            # ... a note of the report leads to where it is put right -- the depot without earlier balances to Kontostände (every
            # note led to Auto-Buchungen), an unclear transfer to the cash flow, a rule's own note to their list -- in either
            # language of the note, and the link drawn carries it
            jump = run("""const say = (k, ...v) => { let i = 0; return t(k).split('|')[0].replace(/%s/g, () => v[i++]).replace(/\\{0\\}/g, v[0]); };
                const notes = [say('s_s_kontostaende_vor_s_sind', 'Depot', 'Nov 26'), say('s_n_umbuchungen_unklar', 3), say('s_s_letzte_erkannte_zahlung_am', 'Verkäuferdarlehen', '01.09.2026')];
                const en = I18N.s_s_kontostaende_vor_s_sind[1].replace('%s', 'Depot').replace('%s', 'Nov 26'), share = I18N.s_s_anteil_fehlt[0].replace('%s', 'Alpha GbR');
                const items = await openItems(Object.assign({}, B(), {warnings: notes})), keep = AS.open_items, d = document.createElement('div');
                AS.open_items = items.filter(i => i[1] === notes[0]);
                try { d.innerHTML = asOpenDraw({ready: true, settings: {rights: {}}});
                  return [notes.map(n => (items.find(i => i[1] === n) || [])[2]), [notePage(en), notePage(share), notePage('etwas anderes')], d.querySelector('.as-todo-go').getAttribute('href'), notes[0]]; }
                finally { AS.open_items = keep; }""")
            self.assertEqual(jump[:3], [["#accounts/history", "#cashflow", "#bookings"], ["#accounts/history", "#accounts/areas", "#bookings"], "#accounts/history"])
            self.assertEqual(jump[3], "„Depot“: vor Nov 26 kein Stand bekannt – Monatsstände eintragen oder einlesen.")
            self.assertTrue(run("return Object.keys(NOTE_PAGE).every(k => Array.isArray(I18N[k]));"))          # (each a text of the catalogue)
            # ... more files than go with one question: said; a card of a research without requests draws
            files = run("""const keep = AS.files, ta = document.querySelector('#as-in') ? null : document.body.appendChild(Object.assign(document.createElement('textarea'), {id: 'as-in'}));
                AS.files = []; document.querySelector('#toast').textContent = '';
                try { await asFiles(Array.from({length: AS_FILES_MAX + 2}, (_, i) => new File(['a;b\\n1;2\\n'], 't' + i + '.csv', {type: 'text/csv'}))); return [AS.files.length, document.querySelector('#toast').textContent]; }
                finally { AS.files = keep; if (ta) ta.remove(); asRefsDraw(); }""")
            self.assertEqual(files, [6, "Höchstens 6 Dateien auf einmal."])
            self.assertIn("as-web", pg.evaluate("asWebCard({id: 'w', state: 'done'}, 0, 0)"))
            # ... the memory: an answer to an earlier search never replaces the list of the newest
            notes = run("""const a0 = api, box = document.createElement('div'), keep = [AS.mem, AS.memQ]; box.id = 'as-mem-list'; document.body.appendChild(box);
                let go; const gate = new Promise(r => { go = r; });
                const list = text => ({notes: 1, total: 1, profile: 1, text_max: 500, items: [{id: text, text, created: '2026-01-01', how: 'said'}]});
                api = async (p, ...r) => { if (!String(p).startsWith('/api/assistant/memory')) return a0(p, ...r); if (String(p).includes('q=alt')) { await gate; return list('alt'); } return list('neu'); };
                try { AS.memQ = 'alt'; const first = asMemLoad(); AS.memQ = 'neu'; await asMemLoad(); go(); await first; return AS.mem.items[0].text; }
                finally { api = a0; box.remove(); [AS.mem, AS.memQ] = keep; }""")
            self.assertEqual(notes, "neu")
            # ... "Ältere als ein Jahr löschen": asked, deleted -- and a conversation on screen that was never saved stays
            pg.evaluate("""(() => { const a0 = api; window.__api0 = a0; window.__del = []; window.__lists = 0; window.__confirm0 = window.confirm; window.confirm = () => true;
                api = async (p, b, ...r) => { if (p === '/api/assistant/status') return Object.assign(await a0(p, b, ...r), {chats: 3, chats_old: 2});
                  if (p === '/api/assistant/chats') { window.__lists++; return {chats: [{id: 'saved', title: 'x', updated: '2026-01-01 10:00', questions: 1}]}; }
                  if (p === '/api/assistant/chats/delete') { window.__del.push(b); return {}; } return a0(p, b, ...r); }; })()""")
            pg.evaluate("location.hash = '#settings/assistant'"); pg.wait_for_selector("#as-chats-old")
            pg.evaluate("void Object.assign(AS, {conv: 'unsaved', msgs: [{role: 'user', text: 'Frage'}]})")
            pg.click("#as-chats-old"); until(pg, "window.__del.length === 1 && window.__lists >= 2")
            self.assertEqual(pg.evaluate("[window.__del[0].older_days, AS.conv, AS.msgs.length]"), [365, "unsaved", 1])
            pg.evaluate("(() => { api = window.__api0; window.confirm = window.__confirm0; Object.assign(AS, {conv: '', msgs: []}); })()")
            self.assertEqual(dialogs, [])
        self._page(check)


class PlanningBrowserTest(unittest.TestCase):
    """Planning in the browser: a plan figure says how it came about (its tooltip -- the right click gives the assistant the same);
    a planning model asks before it replaces values or rules of your own (kept, then replaced); a category is planned and set on its
    own row, its own rule asks nothing more, the position stays the sum of its categories."""

    def test_planning(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-plan-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege"))); store.save("state.json", dict(ALL_NEW))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                errors = []
                pg = b.new_page(viewport={"width": 1440, "height": 900}); pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto("http://127.0.0.1:%d/" % port)
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn")
                wait_shell(pg)
                pg.evaluate("location.hash = '#planning'"); pg.wait_for_selector("#p_model")
                P, pm = pg.evaluate("[S.area || S.DATA.main_area, B().plan_months]")
                stored = lambda: (app.plan_all()["areas"].get(P) or {})
                # the tooltip of a plan cell: base, increase, result, where the rule comes from -- the right click says the same
                cell = 'tr[data-key="expenses/Wohnen"]:not([data-cat]) td[data-month="%s"]' % pm[1]
                pg.hover(cell); until(pg, "!!document.querySelector('.tip')")
                tip, shown = pg.inner_text(".tip"), pg.inner_text(cell)
                self.assertIn("Summe der Kategorie", tip); self.assertIn("Standard des Bereichs (Planungsmodell Gleichmäßig)", tip); self.assertIn("Standard: Inflation", tip)
                ref = pg.evaluate("refCell(document.querySelector('%s')).text" % cell.replace("'", "\\'"))
                self.assertIn("So berechnet: " + tip.split("\n")[0], ref); self.assertNotIn("Doppelklick", ref)
                pg.click("#cf-ebene button[data-e='3']")
                cat = pg.evaluate("B().cashflow.sections.find(s => s.name === 'expenses').rows.find(z => z.row === 'Wohnen').details[0].category")
                ccell = 'tr[data-key="expenses/Wohnen"][data-cat="%s"] td[data-month="%s"]' % (cat, pm[1])
                pg.wait_for_selector(ccell)
                pg.mouse.move(0, 0); until(pg, "!document.querySelector('.tip')")
                pg.hover(ccell); until(pg, "!!document.querySelector('.tip') && document.querySelector('.tip').textContent.includes('Ø der letzten 12')")
                ctip = pg.inner_text(".tip")
                self.assertIn("× 1,0033", ctip); self.assertIn("= " + shown.strip(), ctip)          # 2 % a year over 2 months; the one category = the position
                # a value of your own in the category: the position follows (the sum of its categories)
                pg.dblclick(ccell); pg.wait_for_selector(ccell + " input")
                pg.fill(ccell + " input", "-1600"); pg.press(ccell + " input", "Enter")
                until(pg, "document.querySelector('%s') && document.querySelector('%s').classList.contains('ov')" % (ccell.replace("'", "\\'"), ccell.replace("'", "\\'")))
                self.assertEqual(stored()["rows"]["expenses/Wohnen"]["categories"][cat]["amounts"], {pm[1]: -1600.0})
                self.assertIn("1.600,00", pg.inner_text(cell))
                pg.hover(ccell); until(pg, "!!document.querySelector('.tip') && document.querySelector('.tip').textContent.includes('Dein Wert')")
                # a value of the position where its only category has its own: it does not count -- no bar, the tooltip says why
                pg.mouse.move(0, 0)
                pg.evaluate("plan({row: 'expenses/Wohnen', month: '%s', value: -2000})" % pm[1])
                until(pg, "(((B().plan.rows || {})['expenses/Wohnen'] || {}).amounts || {})['%s'] === -2000 && !!document.querySelector('%s')" % (pm[1], cell.replace("'", "\\'")))
                self.assertNotIn("ov", pg.get_attribute(cell, "class").split())
                self.assertIn("-2.000,00", pg.get_attribute(cell, "data-tip")); self.assertIn("zählt nicht", pg.get_attribute(cell, "data-tip"))
                pg.evaluate("plan({row: 'expenses/Wohnen', month: '%s', value: ''})" % pm[1])
                until(pg, "!((B().plan.rows || {})['expenses/Wohnen'] || {}).amounts")
                # a planning model above it: asked first -- kept
                pg.mouse.move(0, 0)
                pg.click("#p_model button[data-m='prev_year']"); pg.wait_for_selector(".dlg .pk-list")
                self.assertIn("-1.600,00", pg.inner_text(".dlg")); self.assertNotIn("defaults", stored())
                pg.click(".dlg button[data-v='keep']")
                until(pg, "B().plan.model === 'prev_year' && document.querySelector('#p_model button.on').dataset.m === 'prev_year'")
                self.assertEqual(stored()["rows"]["expenses/Wohnen"]["categories"][cat]["amounts"], {pm[1]: -1600.0})
                # ... then replaced
                pg.click("#p_model button[data-m='even']"); pg.wait_for_selector(".dlg .pk-list")
                pg.click(".dlg button[data-v='replace']")
                until(pg, "B().plan.model === 'even' && !(B().plan.rows || {})['expenses/Wohnen']")
                self.assertNotIn("rows", stored())
                # the category's own rule: a fixed amount; the tag framed, the position the sum
                box = 'tr[data-key="expenses/Wohnen"][data-cat="%s"] .edit' % cat
                pg.wait_for_selector(box)
                pg.select_option(box + " .meth", "fix"); pg.fill(box + " .amount", "-1234"); pg.click(box + " .save")
                until(pg, "(((B().plan.rows || {})['expenses/Wohnen'] || {}).categories || {})['%s'] && document.querySelector('tr[data-key=\"expenses/Wohnen\"][data-cat=\"%s\"] .tag.own')" % (cat, cat))
                self.assertEqual(stored()["rows"]["expenses/Wohnen"]["categories"][cat], {"method": "fix", "amount": -1234.0})
                z = pg.evaluate("B().cashflow.sections.find(s => s.name === 'expenses').rows.find(z => z.row === 'Wohnen')")
                self.assertEqual(z["plan"]["amounts"][pm[0]], round(sum(dd["plan"]["amounts"][pm[0]] for dd in z["details"]), 2))
                self.assertEqual(z["details"][0]["plan"]["proposal"][pm[0]], round(-1234 * 1.02 ** (1 / 12), 2))
                # a position's rule above it: asked, the dialog names the category's rule; cancelled, nothing changes
                pbox = 'tr[data-key="expenses/Wohnen"]:not([data-cat]) .edit'
                pg.select_option(pbox + " .meth", "rolling6"); pg.click(pbox + " .save"); pg.wait_for_selector(".dlg .pk-list")
                self.assertIn("Deine Regel", pg.inner_text(".dlg"))
                pg.keyboard.press("Escape"); until(pg, "!document.querySelector('.dlg')")
                self.assertNotIn("method", stored()["rows"]["expenses/Wohnen"])
                # the key figures, each with how it is computed
                self.assertEqual(pg.eval_on_selector_all(".plan-kpis .k", "e => e.length"), 3)
                self.assertIn("Überschuss ÷ Einnahmen", pg.get_attribute(".plan-kpis .k", "data-tip"))
                self.assertEqual(errors, [])
                b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.stop.set()
            shutil.rmtree(d, ignore_errors=True)

    def test_settings_the_plan_cannot_be_calculated_with(self):
        """Planning settings the plan cannot be calculated with (here: an event beyond every range, kept from before the limit):
        the page says so in a red line, its figures are Kontor's standard -- and its settings stay the saved ones, to be put
        right there: the rates, the row's own rule, the events with "Löschen", your own values listed (the table shows the
        standard). The page showed Kontor's standard in their place (horizon 24, inflation 2, no event, no value): "correct
        them under Planung" could not be done, only everything reset. With the entry that stopped it gone, the plan is yours."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-planerr-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege"))); store.save("state.json", dict(ALL_NEW))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        app.do_run(False, True)
        self.assertTrue(app.rebuild_report(wait=True, grund="test")[0])
        ds = app.dataset()
        P = ds["main_area"]
        pm = ds["areas"][P]["plan_months"]
        mine = {"horizon_months": 12, "inflation_percent_pa": 7,
                "rows": {"expenses/Wohnen": {"method": "fix", "amount": 900.0, "amounts": {pm[2]: -950.0, pm[3]: -12345.0}}},
                "events": [{"id": "e1", "text": "Erbe", "kind": "income", "amount": 9e307, "month": pm[0], "recurrence": "monthly", "active": True},
                           {"id": "e2", "text": "Dach", "kind": "expense", "amount": 500.0, "month": pm[1], "recurrence": "once", "active": True}]}
        store.save("plan.json", {"areas": {P: mine}})
        stored = lambda: (app.plan_all()["areas"].get(P) or {})
        said = __import__("i18n").tr("s_planung_nur_standard")
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                errors = []
                pg = b.new_page(viewport={"width": 1440, "height": 900}); pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto("http://127.0.0.1:%d/" % port)
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn")
                wait_shell(pg)
                pg.evaluate("location.hash = '#planning'"); pg.wait_for_selector("#plan-error")
                self.assertEqual(pg.inner_text("#plan-error").strip(), said + " Nicht lesbar: Ereignis: Erbe – 9e+307.")       # ... and names what stops it
                # the figures: Kontor's standard (24 months and to the end of that year, no event's row) ...
                self.assertEqual(pg.evaluate("[B().plan_months.length >= 24, B().cashflow.sections.some(s => s.rows.some(z => z.row.startsWith('Ereignis')))]"), [True, False])
                # ... the settings: yours, as saved -- rates, the row's rule, the events (each with "Löschen"), your own values
                pg.wait_for_selector("#p_horizont")
                self.assertEqual((pg.input_value("#p_horizont"), pg.input_value("#p_infl")), ("12", "7"))
                box = 'tr[data-key="expenses/Wohnen"]:not([data-cat]) .edit'
                self.assertEqual((pg.input_value(box + " .meth"), pg.input_value(box + " .amount")), ("fix", "900"))
                self.assertEqual(pg.eval_on_selector_all(".ev-row[data-id]:not([data-id=''])", "e => e.map(x => [x.dataset.id, x.querySelector('.ev-text').value, !!x.querySelector('.ev-del')])"),
                                 [["e1", "Erbe", True], ["e2", "Dach", True]])
                own = pg.eval_on_selector_all("#plan-error-own .item", "e => e.map(x => [x.querySelector('.own-del').dataset.m, x.querySelector('.num').textContent, x.textContent.includes('Wohnen')])")
                self.assertEqual(own, [[pm[3], "-12.345,00", True], [pm[2], "-950,00", True]])              # the largest first
                self.assertEqual(pg.inner_text("#plan-error-own .own-del"), "Löschen")
                # the overview names it among its notes and leads here (not to the bookings)
                pg.evaluate("location.hash = '#overview'"); until(pg, "S.tab === 'overview' && [...document.querySelectorAll('#main a[href=\"#planning\"]')].some(a => a.textContent.includes('Planung: Mit deinen Einstellungen'))")
                pg.evaluate("location.hash = '#planning'"); pg.wait_for_selector("#plan-error-own .own-del")
                # taking out always goes -- a value of your own here: saved, the line stays (the event still stops the plan)
                pg.click("#plan-error-own .own-del"); until(pg, "document.querySelectorAll('#plan-error-own .item').length === 1 && !!document.querySelector('#plan-error')")
                self.assertEqual(stored()["rows"]["expenses/Wohnen"]["amounts"], {pm[2]: -950.0})
                # another change while the unreadable entry stands: refused, and the refusal names it -- nothing saved
                pg.fill("#p_infl", "3"); pg.click("#p_save")
                until(pg, "!document.querySelector('#toast').classList.contains('hidden') && document.querySelector('#toast').textContent.includes('Ereignis: Erbe – 9e+307')")
                self.assertEqual((stored()["inflation_percent_pa"], stored()["horizon_months"], len(stored()["events"])), (7, 12, 2))
                # the event that stopped it deleted: no line any more, the plan is yours -- your horizon, your rule, your value in its cell
                pg.once("dialog", lambda dlg: dlg.accept()); pg.click(".ev-row[data-id='e1'] .ev-del")
                until(pg, "!document.querySelector('#plan-error') && !B().plan_error && !!document.querySelector('#p_model')")
                self.assertEqual([e["id"] for e in stored()["events"]], ["e2"])
                self.assertIsNone(pg.query_selector("#plan-error-own"))
                self.assertEqual(pg.evaluate("[B().plan.horizon_months, B().cashflow.sections.some(s => s.rows.some(z => z.row === 'Ereignis: Dach'))]"), [12, True])
                pg.fill("#p_infl", "3"); pg.click("#p_save"); until(pg, "B().plan.inflation_percent_pa === 3")       # ... and every change goes again
                self.assertEqual(stored()["inflation_percent_pa"], 3.0)
                cell = 'tr[data-key="expenses/Wohnen"]:not([data-cat]) td[data-month="%s"]' % pm[2]
                pg.wait_for_selector(cell)
                self.assertIn("ov", pg.get_attribute(cell, "class").split()); self.assertIn("950,00", pg.inner_text(cell))
                self.assertEqual(errors, [])
                b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.stop.set()
            shutil.rmtree(d, ignore_errors=True)


class PageLogicBrowserTest(unittest.TestCase):
    """The pages' own logic in the browser (found by the review before 3.18.0). Locked, nothing of the data stays in the page and
    nothing asks on (signed in again, all of it is back; something typed in and not saved keeps the page); a name with "|" in it
    cuts no text, nothing shows "-0", an answer that cannot be read is an error; an area renamed keeps its kind, an account that
    is gone leaves no entry behind when the rows are saved, a month that is none is refused. Planning: a cell left unchanged saves nothing, in today's
    money it takes none, an area whose planning failed shows why and the way out, two accounts of one name are two rows; the
    filter "as counted" goes with its category; a chart drawn again keeps its tooltips' places."""

    def _open(self, state=None):
        d = tempfile.mkdtemp(prefix="kontor-pages-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege")))
        if state is not None:
            store.save("state.json", dict(state))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return d, store, app, srv

    def _close(self, d, app, srv):
        srv.shutdown(); srv.server_close()
        app.stop.set()
        shutil.rmtree(d, ignore_errors=True)
        import i18n
        i18n.set_lang("de")             # a page test that switched to English leaves the next test of this process in German again

    @staticmethod
    def _sign_in(pg, first=False):
        pg.fill("#login-pw", "sehr-geheimes-passwort")
        if first:
            pg.fill("#login-pw2", "sehr-geheimes-passwort")
        pg.click("#login-btn"); wait_shell(pg)

    def test_transactions_list_as_in_moneymoney(self):
        """Umsätze & Belege: a column's heading orders the list (again: the other way round, aria-sort says how), "weitere anzeigen"
        shows more rows where the page shows only the first, the sum of the matches and of a selection, a row's details show what
        MoneyMoney has of it (the whole purpose, the other side's IBAN)."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d, store, app, srv = self._open()
        url = "http://127.0.0.1:%d/" % srv.server_address[1]
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                errors = []
                pg = b.new_page(viewport={"width": 1440, "height": 900}); pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto(url); self._sign_in(pg, first=True)
                pg.evaluate("location.hash = '#transactions'"); pg.wait_for_selector("#ums-table tbody tr"); quiet(pg)
                amounts = lambda: pg.evaluate("[...document.querySelectorAll('#ums-table tbody tr')].map(r => +r.dataset.id).map(id => UMS.transactions.find(u => u.id === id).amount)")
                pg.click("#ums-table [data-sort=amount]"); until(pg, "S.uf.sort === 'amount' && document.querySelector('#ums-table th[aria-sort]')"); quiet(pg)
                got = amounts(); self.assertEqual(got, sorted(got)); self.assertEqual(pg.get_attribute("#ums-table th[aria-sort]", "aria-sort"), "ascending")
                pg.click("#ums-table [data-sort=amount]"); until(pg, "S.uf.dir === 'desc' && S.uf.sort === 'amount'"); quiet(pg)
                got = amounts(); self.assertEqual(got, sorted(got, reverse=True)); self.assertEqual(pg.get_attribute("#ums-table th[aria-sort]", "aria-sort"), "descending")
                self.assertIn("Summe", pg.inner_text(".ums-hits"))
                # the first page only: more on a click (the order kept)
                pg.evaluate("umsLimit = 5; umsKey = umsQuery().toString(); route()"); pg.wait_for_selector("#ums-more"); quiet(pg)
                self.assertEqual(pg.evaluate("document.querySelectorAll('#ums-table tbody tr').length"), 5)
                pg.click("#ums-more"); until(pg, "document.querySelectorAll('#ums-table tbody tr').length > 5"); quiet(pg)
                got = amounts(); self.assertEqual(got, sorted(got, reverse=True))
                # a selection's sum, kept up to date
                pg.click("#ums-table tbody tr:nth-child(1) input.sel"); pg.wait_for_selector("#sel-sum")
                pg.click("#ums-table tbody tr:nth-child(2) input.sel"); quiet(pg)
                two = pg.evaluate("UMS.transactions.filter(u => S.sel.has(u.id)).reduce((a, u) => a + u.amount, 0)")
                self.assertEqual(pg.inner_text("#sel-sum"), pg.evaluate("t('ums_summe', F(%r) + ' €')" % two))
                # the details: the whole purpose and the other side's IBAN in groups of four
                tid = next(t.id for t in app.ledger.txs if t.counter_iban and len(t.purpose) > 0 and t.booked)
                pg.evaluate("Object.assign(S.uf, {sort: 'date', dir: 'desc', ids: [%d], title: 'T'}); S.sel.clear(); route()" % tid); pg.wait_for_selector("#ums-table tbody tr[data-id='%d']" % tid); quiet(pg)
                pg.click("#ums-table tbody tr[data-id='%d'] td.ums-name" % tid); pg.wait_for_selector("#drawer.open .kv"); quiet(pg)
                kv = pg.inner_text("#drawer .kv")
                tx = next(t for t in app.ledger.txs if t.id == tid)
                self.assertIn(tx.purpose, kv); self.assertIn(tx.counter_iban[:4] + " " + tx.counter_iban[4:8], kv); self.assertIn("IBAN Gegenpartei", kv)
                self.assertEqual(errors, [])
                b.close()
        finally:
            self._close(d, app, srv)

    def test_lock_requests_and_forms(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d, store, app, srv = self._open()
        url = "http://127.0.0.1:%d/" % srv.server_address[1]
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                errors = []
                pg = b.new_page(viewport={"width": 1440, "height": 900}); pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.emulate_media(color_scheme="dark")
                pg.goto(url); self._sign_in(pg, first=True)
                pg.wait_for_selector(".ov-grid .ov-plot svg")
                # singular|plural: chosen first, the values go in after -- a name with "|" in it stays whole
                self.assertEqual(pg.evaluate("[tn('n_umsaetze', 1), tn('n_umsaetze', 3), tn('ov_gemischt_1', 1, 'Auto | Leasing'), tn('ov_gemischt_1', 4, 'A|B')]"),
                                 ["1 Umsatz", "3 Umsätze", pg.evaluate("t('ov_gemischt_1', 1, '#').split('|')[0].replace('#', 'Auto | Leasing')"),
                                  pg.evaluate("t('ov_gemischt_1', 4, '#').split('|')[1].replace('#', 'A|B')")])
                self.assertIn("Auto | Leasing", pg.evaluate("tn('ov_gemischt_1', 1, 'Auto | Leasing')"))
                self.assertEqual(pg.evaluate("tn('0_1_monate_2_3', 1, 'Giro', 'Jan 25', 'Jan 25', '')"), "Giro: 1 Monat (Jan 25 – Jan 25)")
                # what rounds to nothing is 0, a change is rounded before it gets its sign
                self.assertEqual(pg.evaluate("[F(-0.004), F0(-0.3), F(1000.55 - 400.20 - 600.35), FN(-0.04, 1), FS0(-0.3), FS0(0.5), FS0(-0.5), FS0(12.4), FS0(-3.6), FS0(0.2, '')]"),
                                 ["0,00", "0", "0,00", "0,0", "±0", "+1", "-1", "+12", "-4", "0"])
                self.assertEqual(pg.evaluate("[F(-0.005), F(-1234.5), F0(-0.5), F0(1234.4)]"), ["-0,01", "-1.234,50", "-1", "1.234"])
                self.assertEqual(pg.evaluate("(() => { const x = document.createElement('div'); x.innerHTML = ovDelta(-0.3) + ovDelta(0.6) + ovDelta(-7); return [...x.children].map(e => e.className + '|' + e.textContent); })()"),
                                 ["ov-d|±0 €", "ov-d pos|+1 €", "ov-d neg|-7 €"])
                # wealth building: money in/out and value, in whole euros, add up to the change
                got = pg.evaluate("""() => { const ms = []; for (let i = 0; i < 13; i++) { const d = new Date(2025, 9 + i, 1); ms.push(d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0')); }
                    const D = {months: [...ms, '2026-11'], actual_until: '2026-11', area: {kind: 'private'},
                      cashflow: {sums: {}, sections: [{name: 'valuation', rows: [{account: 'P', amounts: {'2026-03': 0.6}}]}]},
                      balance: {net_worth: {}, rows: [{id: 'P', name: 'Anteil', role: 'participations', group: false, amounts: {[ms[0]]: 10, [ms[12]]: 11.2}}]}};
                    CF.tips = []; const div = document.createElement('div'); div.innerHTML = ovBuild(D).svg;
                    return [div.querySelector('.ov-bs-d').textContent, div.querySelector('.ov-bs-s').textContent]; }""")
                self.assertEqual(got, ["+1 €", "11 € · Geldfluss ±0 € · Wert +1 €"])          # (0.6 each rounded alone: +1 and +1 for a change of +1)
                # an answer that cannot be read is an error, not an empty answer; "Face ID needed" where none can be given is asked once
                got = pg.evaluate("""async () => { const real = window.fetch, out = [];
                    try {
                      window.fetch = async () => new Response('<html>not json', {status: 200});
                      out.push(await api('/api/status').then(() => 'taken', e => e.message));
                      let n = 0; const local = IS_LOCAL; IS_LOCAL = false; OFFLINE.mode = true;
                      window.fetch = async () => { n++; return new Response(JSON.stringify({confirm: 'needed', error: 'no'}), {status: 403, headers: {'Content-Type': 'application/json'}}); };
                      out.push(await Promise.race([api('/api/plan', {}).then(() => 'taken', e => e.message), new Promise(r => setTimeout(() => r('never ends'), 3000))]), n);
                      IS_LOCAL = local; OFFLINE.mode = false;
                    } finally { window.fetch = real; }
                    return out; }""")
                self.assertEqual(got, [pg.evaluate("t('err_dienst_lokal')"), "no", 2])
                # the factors of purchasing power: a late answer for another area does not replace the one on screen; an error is not kept
                got = pg.evaluate("""async () => { const real = window.api, keep = [S.realB, S.area, S.PIX], areas = Object.keys(S.DATA.areas); let n = 0, fail = true;
                    try {
                      window.api = p => { if (!String(p).startsWith('/api/price_index')) return real(p); const mine = ++n; return new Promise(r => setTimeout(() => r({factors: {}, tag: mine}), mine === 1 ? 250 : 10)); };
                      S.realB = true; S.PIX = null; S.area = areas[0]; const p1 = pixLoad(); S.area = areas[1]; const p2 = pixLoad(); await Promise.all([p1, p2]);
                      const late = S.PIX.data.tag;
                      window.api = p => String(p).startsWith('/api/price_index') ? (fail ? Promise.reject(new Error('weg')) : Promise.resolve({factors: {}, tag: 9})) : real(p);
                      S.PIX = null; await pixLoad(); const err = S.PIX.error; fail = false; await pixLoad();
                      return [late, err, S.PIX.data && S.PIX.data.tag];
                    } finally { window.api = real; [S.realB, S.area, S.PIX] = keep; } }""")
                self.assertEqual(got, [2, "weg", 9])
                # a stored view that cannot be read does not stop Kontor; series left out of a chart are not kept in the browser
                got = pg.evaluate("""() => { const keep = LS.get(VIEW_KEY), out = [];
                    try { viewApply({mode: 'months', views: {months: {off: {pos: null}}}}); out.push('ok'); } catch (e) { out.push(String(e)); }
                    LS.set(VIEW_KEY, JSON.stringify({mode: 'months', views: {months: {pos: 'securities', off: {pos: {k: 'securities|depot', off: ['u1|DE0001234567']}}}}}));
                    const v = viewLoad(); out.push(v.views.months.pos, LS.get(VIEW_KEY).includes('DE0001234567'));
                    S.lcOff = {pos: {k: 'x', off: new Set(['u1|DE0001234567'])}}; out.push(JSON.stringify(viewSnap()).includes('DE0001234567'));
                    lcOffSet('pos', 'a|cash|accounts').add('k1'); out.push(lcOffSet('pos', 'b|cash|accounts').size);
                    if (keep == null) LS.del(VIEW_KEY); else LS.set(VIEW_KEY, keep); viewApply(viewLoad()); return out; }""")
                self.assertEqual(got, ["ok", "securities", False, False, 0])
                # the small charts: nothing of the area shown before stays where the new one has no position
                pg.evaluate("location.hash = '#balance'"); pg.wait_for_selector("#bch")
                self.assertTrue(pg.evaluate("""async () => { const real = window.lcPosRole; LC.pos = {stale: true};
                    try { window.lcPosRole = () => null; await route(); return LC.pos === undefined; } finally { window.lcPosRole = real; await route(); } }"""))
                # macOS switches to light ("like the system") over something typed in and not saved: the page stays
                pg.evaluate("location.hash = '#accounts/areas'"); pg.wait_for_selector("#bereiche .item")
                # ... each area's tree of accounts (all of MoneyMoney's, scrolling in its box) shows the area's own: its first tick
                # stands in view -- for a company further down the tree the box scrolled there --, the label at the top of the box
                seen = pg.evaluate("""[...document.querySelectorAll('#bereiche .b-konten')].map(box => { const c = box.querySelector('.b-k:checked'); if (!c) return null;
                    const a = box.getBoundingClientRect(), r = c.closest('label').getBoundingClientRect(), l = box.previousElementSibling.getBoundingClientRect();
                    return [r.top >= a.top - 1 && r.bottom <= a.bottom + 1, box.scrollHeight > box.clientHeight + 1 && box.scrollTop > 0, l.top - a.top < r.height]; })""")
                self.assertTrue(len(seen) >= 2 and all(s and s[0] and s[2] for s in seen), seen)
                self.assertTrue(any(s[1] for s in seen), seen)
                pg.evaluate("LS.set('kontor.theme', 'auto'); applyTheme('auto')")
                self.assertEqual(pg.evaluate("document.documentElement.dataset.theme"), "dark")
                alpha = "#bereiche .item:nth-child(2)"
                self.assertEqual(pg.input_value(alpha + " .b-name"), "Alpha GbR"); self.assertEqual(pg.input_value(alpha + " .b-art"), "company")
                # ... and an area already saved keeps its kind and its share while it is renamed (a new one is guessed from its name)
                pg.fill(alpha + " .b-name", "Vermietung Musterweg")
                self.assertTrue(pg.evaluate("DIRTY.on")); self.assertEqual(pg.input_value(alpha + " .b-art"), "company")
                self.assertTrue(pg.is_visible(alpha + " .b-anteil")); self.assertEqual(pg.input_value(alpha + " .b-anteil"), "40")
                pg.emulate_media(color_scheme="light"); until(pg, "document.documentElement.dataset.theme === 'light'")
                self.assertEqual(pg.input_value(alpha + " .b-name"), "Vermietung Musterweg"); self.assertTrue(pg.evaluate("DIRTY.on"))
                saved = pg.evaluate("collectBereiche().areas[1]"); self.assertEqual((saved["kind"], saved["share"]), ("company", 0.4))
                pg.click("#add-bereich"); new = "#bereiche .item:last-child"
                pg.fill(new + " .b-name", "Neue Holding GmbH"); self.assertEqual(pg.input_value(new + " .b-art"), "company")
                pg.fill(new + " .b-name", "Haushalt"); self.assertEqual(pg.input_value(new + " .b-art"), "private")
                pg.check(new + " .b-haupt")          # the main area: one "ja", every other label follows -- the new one's too
                self.assertEqual(pg.evaluate("[...document.querySelectorAll('#bereiche .b-haupt')].map(x => x.parentElement.textContent.trim())"), ["nein", "nein", "nein", "ja"])
                # locked with something not saved: the page stays as it is, to be saved after the sign-in
                pg.click("#lock-btn"); pg.wait_for_selector("#login:not(.hidden)")
                self.assertTrue(pg.evaluate("!!S.CFG && document.querySelector('#bereiche .item:nth-child(2) .b-name').value === 'Vermietung Musterweg'"))
                self._sign_in(pg)
                self.assertEqual(pg.input_value(alpha + " .b-name"), "Vermietung Musterweg")
                pg.evaluate("DIRTY.on = false; LS.del('kontor.theme'); applyTheme(themeGet())")
                # Konten: the rows on screen are what is saved -- an entry of an account that has no row any more goes (kept, its name
                # could hit another account and hide it unseen); with no row at all (MoneyMoney not read yet) everything stays.
                # A value from the settings does not become markup
                pg.evaluate("location.hash = '#accounts'"); pg.wait_for_selector("tr[data-uuid] .k-rolle")
                got = pg.evaluate("""async () => { const b = S.CFG.balance, ref = 'gone-1 | Altes Depot';
                    b.roles = Object.assign({}, b.roles, {[ref]: 'securities'}); b.history_source = Object.assign({}, b.history_source, {[ref]: 'balances'});
                    b.hidden_accounts = (b.hidden_accounts || []).concat([ref]); b.always_show = (b.always_show || []).concat(['gone-2 | Altes Giro']);
                    const c = collectKonten().balance, rows = [...document.querySelectorAll('tr[data-uuid][data-ref]')];
                    const out = [c.roles[ref] === undefined, c.history_source[ref] === undefined, c.hidden_accounts.includes(ref), c.always_show.includes('gone-2 | Altes Giro'), Object.keys(c.roles).length === rows.length];
                    rows.forEach(tr => tr.remove()); const e = collectKonten().balance;
                    out.push(e.roles[ref], e.history_source[ref], e.hidden_accounts.includes(ref), e.always_show.includes('gone-2 | Altes Giro'));
                    S.KONTEN.find(k => !k.group).role_proposal = '"><i id="inj">x</i>'; await route();
                    out.push(!!document.querySelector('#inj')); return out; }""")
                self.assertEqual(got, [True, True, False, False, True, "securities", "balances", True, True, False])
                # Verlauf: only a real month is added (a month field is plain text in some browsers)
                pg.wait_for_selector("tr[data-uuid] .k-hist")
                pg.evaluate("openHistDrawer('%s', 'balances')" % F.uid("priv.depot")); pg.wait_for_selector("#h-add")
                for bad in ("2019-13", "2019-00", "9.2023", ""):
                    pg.evaluate("v => { const f = document.querySelector('#h-von'); f.type = 'text'; f.value = v; document.querySelector('#toast').textContent = ''; }", bad)
                    pg.click("#h-add")
                    self.assertIn("JJJJ-MM", pg.inner_text("#toast"), bad); self.assertEqual(pg.eval_on_selector_all("#h-grid input[data-mk='%s']" % bad, "e => e.length"), 0)
                pg.evaluate("document.querySelector('#h-von').value = '2019-12'"); pg.click("#h-add")
                self.assertEqual(pg.eval_on_selector_all("#h-grid input[data-mk='2019-12']", "e => e.length"), 1)
                pg.evaluate("renderHist(HD.r)"); pg.keyboard.press("Escape")
                # the password dialog's field has a name
                pg.evaluate("void askPassword('Passwort?')"); pg.wait_for_selector(".dlg .dlg-pw")
                self.assertEqual(pg.get_attribute(".dlg .dlg-pw", "aria-label"), "Passwort"); pg.keyboard.press("Escape")
                self.assertEqual([pg.get_attribute(s, "aria-label") for s in ("#login-pw", "#login-pw2")], ["Passwort", "Passwort wiederholen"])
                # locked on a page that asks every few seconds: nothing asks on, the sign-in is not drawn anew
                pg.evaluate("location.hash = '#accounts/history'"); pg.wait_for_selector("#mmh-s1")
                pg.evaluate("AS.msgs.push({role: 'user', text: 'geheim'}); UMS.transactions = [{id: 1}]")
                asked = []; pg.on("request", lambda r: asked.append(r.url) if "/api/status" in r.url else None)
                pg.click("#lock-btn"); pg.wait_for_selector("#login:not(.hidden)")
                pg.evaluate("document.querySelector('#login-err').textContent = 'Passwort falsch'"); del asked[:]
                pg.wait_for_timeout(3600)
                self.assertEqual(asked, []); self.assertEqual(pg.inner_text("#login-err"), "Passwort falsch")
                # ... and nothing of the data stays in the page
                got = pg.evaluate("""[S.DATA, S.CFG, S.STATUS, S.KONTEN.length, S.KATS.length, document.querySelector('#main').childElementCount, document.querySelector('#drawer').innerHTML,
                    document.querySelector('#assist').innerHTML, document.querySelector('#status-mini').innerHTML, document.querySelector('#bereich-seg').innerHTML, AS.msgs.length, UMS.transactions.length, HD.r, BCH.d, CF.tips.length, CFG_DRAWN]""")
                self.assertEqual(got, [None, None, None, 0, 0, 0, "", "", "", "", 0, 0, None, None, 0, None])
                self.assertNotIn("Alpha GbR", pg.evaluate("document.body.innerHTML")); self.assertNotIn("Beteiligung", pg.evaluate("document.body.innerHTML"))
                # signed in again: all of it is back, the page where it was
                self._sign_in(pg); pg.wait_for_selector("#mmh-s1")
                self.assertTrue(pg.evaluate("!!S.DATA && !!S.CFG && !!S.STATUS && S.KONTEN.length > 0 && location.hash === '#accounts/history'"))
                self.assertIn("MM → Kontor", pg.inner_text("#status-mini"))
                pg.evaluate("location.hash = '#balance'"); pg.wait_for_selector("#bch"); pg.wait_for_selector("tr.pos")
                # the assistant's conversation that stood there when Kontor locked: back as Kontor saved it (never saved: a new one)
                got = pg.evaluate("""async () => { const real = window.api, st = AS.st, out = []; let saved = [{id: 'c1'}];
                    try {
                      AS.st = {settings: {enabled: true}};
                      window.api = (p, ...a) => p === '/api/assistant/chats' ? Promise.resolve({chats: saved})
                        : String(p).startsWith('/api/assistant/chat?') ? Promise.resolve({id: 'c1', turns: [{role: 'user', text: 'Frage'}, {role: 'assistant', parts: []}]}) : real(p, ...a);
                      WIPE.conv = 'c1'; await lockConvBack(); out.push(AS.conv, AS.msgs.map(m => m.role).join(), WIPE.conv);
                      Object.assign(AS, {msgs: [], conv: ''}); saved = []; WIPE.conv = 'c2'; await lockConvBack(); out.push(AS.conv, AS.msgs.length);
                    } finally { window.api = real; AS.st = st; Object.assign(AS, {msgs: [], conv: ''}); }
                    return out; }""")
                self.assertEqual(got, ["c1", "user,assistant", "", "", 0])
                self.assertEqual(errors, [])
                # another device (as the iPhone): the language chosen on its sign-in page is saved too -- page and service speak one
                ctx = b.new_context(viewport={"width": 430, "height": 900}); ph = ctx.new_page(); ph.on("pageerror", lambda e: errors.append(str(e)))
                ph.goto(url); ph.wait_for_selector("#login-pw")
                ph.evaluate("localStorage.setItem('kontor.testRemote', '1')"); ph.reload(); ph.wait_for_selector("#login-pw")
                with ph.expect_navigation(): ph.select_option("#lang-sel", "en")
                ph.wait_for_selector("#login-pw"); self._sign_in(ph)
                stored(ph, lambda: store.load("config.json")["ui"].get("language") == "en")
                self.assertFalse(ph.evaluate("IS_LOCAL")); self.assertEqual(ph.evaluate("document.documentElement.lang"), "en")
                ph.evaluate("lockNow()"); ph.wait_for_selector("#login:not(.hidden)"); self._sign_in(ph)
                until(ph, "!!(S.CFG && S.CFG.ui)")           # (the lock emptied the page: the settings are read anew after the sign-in)
                self.assertEqual(ph.evaluate("[LANG, S.CFG.ui.language]"), ["en", "en"])          # ... and it holds beyond the session
                ph.evaluate("api('/api/language', {language: 'de'})"); self.assertEqual(store.load("config.json")["ui"]["language"], "de")
                self.assertEqual(errors, [])
                b.close()
        finally:
            self._close(d, app, srv)

    def test_planning_charts_and_filters(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d, store, app, srv = self._open(ALL_NEW)
        url = "http://127.0.0.1:%d/" % srv.server_address[1]
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                errors = []
                pg = b.new_page(viewport={"width": 1440, "height": 900}); pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto(url); self._sign_in(pg, first=True)
                pg.evaluate("location.hash = '#planning'"); pg.wait_for_selector("#p_model")
                P, pm = pg.evaluate("[S.area || S.DATA.main_area, B().plan_months]")
                plan = lambda: (app.plan_all()["areas"].get(P) or {})
                esc = lambda s: s.replace("'", "\\'")
                # a plan cell opened and left unchanged saves nothing (the suggestion stays a suggestion); ↩ takes what stands there
                cell = 'tr[data-key="expenses/Wohnen"]:not([data-cat]) td[data-month="%s"]' % pm[2]
                shown = pg.inner_text(cell).strip()
                pg.dblclick(cell); pg.wait_for_selector(cell + " input"); pg.click("#page-title")
                until(pg, "!document.querySelector('%s input')" % esc(cell))
                self.assertEqual(plan().get("rows") or {}, {}); self.assertEqual(pg.inner_text(cell).strip(), shown)
                self.assertNotIn("ov", pg.get_attribute(cell, "class").split())
                pg.dblclick(cell); pg.wait_for_selector(cell + " input"); pg.press(cell + " input", "Enter")
                until(pg, "document.querySelector('%s') && document.querySelector('%s').classList.contains('ov')" % (esc(cell), esc(cell)))
                self.assertEqual(list(plan()["rows"]["expenses/Wohnen"]["amounts"]), [pm[2]])
                pg.evaluate("plan({row: 'expenses/Wohnen', month: '%s', value: ''})" % pm[2]); until(pg, "!(B().plan.rows || {})['expenses/Wohnen']")
                # in today's money a cell takes no value of your own; its tooltip names the figure shown and where to change it
                pg.wait_for_selector(cell + ".editable"); nominal = pg.inner_text(cell).strip()
                pg.click("label.switch:has(#realan)"); pg.wait_for_selector(".legend .pill")
                self.assertEqual(pg.eval_on_selector_all("td.plan.editable", "e => e.length"), 0)
                tip, real = pg.get_attribute(cell, "data-tip"), pg.inner_text(cell).strip()
                self.assertNotEqual(real, nominal); self.assertIn("In heutiger Kaufkraft: " + real, tip); self.assertIn("ausschalten", tip); self.assertNotIn("Doppelklick", tip)
                pg.dblclick(cell); pg.wait_for_timeout(150); self.assertIsNone(pg.query_selector(cell + " input"))
                pg.click("label.switch:has(#realan)"); pg.wait_for_selector(cell + ".editable")
                self.assertIn("Doppelklick", pg.get_attribute(cell, "data-tip"))
                # a year's column: a value that does not count is none of "your values" (as its month says)
                self.assertNotIn("deinem Wert", pg.evaluate("planWhyCol({plan_months: ['2027-01'], plan: {}}, 'expenses', {plan: {overwritten: ['2027-01'], ignored: ['2027-01'], rule: {}}}, null, {months: ['2027-01']})"))
                self.assertIn("deinem Wert", pg.evaluate("planWhyCol({plan_months: ['2027-01'], plan: {}}, 'expenses', {plan: {overwritten: ['2027-01'], rule: {}}}, null, {months: ['2027-01']})"))
                # a planned event: a new one starts in the first plan month; a month that is none is refused before it is sent
                new = ".ev-row:last-child"
                self.assertEqual(pg.input_value(new + " .ev-monat"), pm[0])
                pg.fill(new + " .ev-text", "Sondertilgung"); pg.fill(new + " .ev-betrag", "5000")
                for sel, bad in ((".ev-monat", "2027-Q1"), (".ev-monat", "03/2027"), (".ev-monat", ""), (".ev-bis", "2027-13")):
                    pg.evaluate("([s, v]) => { for (const c of ['.ev-monat', '.ev-bis']) { const f = document.querySelector('.ev-row:last-child ' + c); f.type = 'text'; f.value = c === s ? v : c === '.ev-monat' ? '%s' : ''; } document.querySelector('#toast').textContent = ''; }" % pm[1], [sel, bad])
                    pg.click(new + " .ev-save")
                    self.assertIn("JJJJ-MM", pg.inner_text("#toast"), bad); self.assertEqual(plan().get("events") or [], [], bad)
                pg.evaluate("document.querySelector('.ev-row:last-child .ev-bis').value = ''"); pg.click(new + " .ev-save")
                until(pg, "(B().plan.events || []).length === 1")
                self.assertEqual([(e["text"], e["month"]) for e in plan()["events"]], [("Sondertilgung", pm[1])])
                # loans and value per account: a button with a name; the value per account is kept under the account's id
                self.assertEqual(pg.eval_on_selector_all(".save-loan, .save-wert", "e => e.filter(b => b.title !== 'Übernehmen').length"), 0)
                self.assertGreater(pg.eval_on_selector_all("tr[data-loan]", "e => e.length"), 0)
                ids = pg.evaluate("B().balance.rows.filter(r => !r.group && r.role !== 'cash').map(r => r.id)")
                self.assertEqual(pg.eval_on_selector_all("tr[data-acct]", "e => e.map(x => x.dataset.acct)"), ids)
                depot = 'tr[data-acct="%s"]' % F.uid("priv.depot")
                pg.fill(depot + " .wp", "5"); pg.click(depot + " .save-wert")
                until(pg, "((B().plan.appreciation || {})['%s'] || {}).percent_pa === 5" % F.uid("priv.depot"))
                self.assertEqual(plan()["appreciation"], {F.uid("priv.depot"): {"percent_pa": 5.0}})
                pg.wait_for_selector(depot + " .wp"); self.assertEqual(pg.input_value(depot + " .wp"), "5")
                # two loans, two portfolios of one name: a row each (the loans told apart by their path); an entry under a name stays
                # where it is; an event's account found by its name, one that is gone named as missing and kept
                got = pg.evaluate("""() => { const acc = (id, name, role, path) => ({id, name, role, path, group: false, amounts: {}});
                    const D = {plan_months: ['2027-01'], loan_config: {L2: {name: 'Darlehen', model: 'yearly_base'}},
                      plan: {loans: {Darlehen: {interest_percent_pa: 4}}, appreciation: {X1: {percent_pa: 5}, Haus: {percent_pa: 2}},
                        events: [{id: 'e1', text: 'Umzug', amount: 100, month: '2027-01', date_from: 'OLD | Tagesgeld', after: 'GONE | Altes Konto'}]},
                      cashflow: {sections: [{name: 'financing', rows: [{account: 'L1', kind: 'repayment'}, {account: 'L1', kind: 'interest'}, {account: 'L2', kind: 'repayment'}]}]},
                      balance: {rows: [acc('L1', 'Darlehen', 'liabilities', 'Bank A / Darlehen'), acc('L2', 'Darlehen', 'liabilities', 'Bank B / Darlehen'), acc('X1', 'Depot', 'securities', 'A / Depot'),
                        acc('X2', 'Depot', 'securities', 'B / Depot'), acc('H1', 'Haus', 'real_estate', 'Haus'), acc('T1', 'Tagesgeld', 'cash', 'Tagesgeld')]}};
                    const div = document.createElement('div'); div.innerHTML = vPlanExtras(D); const q = s => [...div.querySelectorAll(s)];
                    return {loans: q('tr[data-loan]').map(r => [r.dataset.loan, r.cells[0].firstChild.textContent, r.querySelector('.lz').value, !!r.querySelector('.tag')]),
                      accts: q('tr[data-acct]').map(r => [r.dataset.acct, r.querySelector('.wp').value]),
                      from: q('.ev-row')[0].querySelector('.ev-von').selectedOptions[0].value, to: [...q('.ev-row')[0].querySelector('.ev-nach').selectedOptions].map(o => [o.value, o.textContent])}; }""")
                self.assertEqual(got["loans"], [["Darlehen", "Bank A › Darlehen", "4", False], ["Darlehen", "Bank B › Darlehen", "4", True]])
                self.assertEqual(got["accts"], [["L1", ""], ["L2", ""], ["X1", "5"], ["X2", ""], ["Haus", "2"]])
                self.assertEqual(got["from"], "T1 | Tagesgeld"); self.assertEqual(got["to"], [["GONE | Altes Konto", "fehlt: Altes Konto"]])
                # an area that cannot be shown at all (not even planned by Kontor's standard): its message on every page, never "no
                # data yet" -- and no advice that does not help there (no event to delete, no plan to reset, no way "to the planning":
                # that is for settings the plan cannot be calculated with, see PlanningBrowserTest)
                pg.evaluate("S.DATA.areas[S.area].error = 'Planung fehlgeschlagen: Monat'; route()")
                for tab in ("planning", "cashflow", "balance", "overview"):
                    pg.evaluate("location.hash = '#%s'" % tab); until(pg, "S.tab === '%s' && !!document.querySelector('#main #area-error')" % tab)
                    self.assertEqual(pg.inner_text("#main #area-error").strip(), "Planung fehlgeschlagen: Monat")
                    self.assertNotIn("Noch keine Daten", pg.inner_text("#main"))
                    self.assertEqual(pg.evaluate("[!!document.querySelector('#main .banner.err a'), !!document.querySelector('#p_reset'), !!document.querySelector('#main .ev-del')]"),
                                     [False, False, False], tab)
                pg.evaluate("location.hash = '#planning'; api('/api/dataset').then(d => { S.DATA = d; route(); })"); pg.wait_for_selector("#p_model")
                pg.once("dialog", lambda dlg: dlg.accept()); pg.click(".ev-row[data-id]:not([data-id='']) .ev-del")
                until(pg, "!(B().plan.events || []).length"); self.assertEqual(plan().get("events") or [], [])
                # Cashflow: a chart drawn again takes its tooltips' places again -- the list does not grow; a tooltip still shows
                pg.evaluate("location.hash = '#cashflow'"); pg.wait_for_selector("[data-cfid='months'] svg")
                n = pg.evaluate("CF.tips.length"); self.assertGreater(n, 10)
                pg.evaluate("for (let i = 0; i < 3; i++) { cfDrawBridge('liq'); cfDrawBridge('nw'); cfDrawMonths(); cfDrawPie(); cfDrawHeat(); cfDrawFlow(); }")
                self.assertEqual(pg.evaluate("CF.tips.length"), n)
                self.assertEqual(pg.evaluate("[...document.querySelectorAll('#main [data-cftip]')].filter(e => !CF.tips[+e.dataset.cftip]).length"), 0)
                pg.hover("#cf-months .cf-hit >> nth=3"); until(pg, "!document.querySelector('#cf-tip').classList.contains('hidden')")
                self.assertIn("€", pg.inner_text("#cf-tip")); pg.mouse.move(5, 5)
                # the side panel: a list that could not be loaded says why; more matches than listed are named
                cat = pg.evaluate("B().cashflow.sections.find(s => s.name === 'expenses').rows.find(z => z.row === 'Wohnen').details[0].category")
                got = pg.evaluate("""async cat => { const real = window.api, out = [], wait = f => new Promise(r => { const t = setInterval(() => { if (f()) { clearInterval(t); r(); } }, 30); });
                    const dr = document.querySelector('#drawer');
                    try {
                      window.api = (p, ...a) => String(p).startsWith('/api/transactions') ? Promise.reject(new Error('Dienst weg')) : real(p, ...a);
                      txPanel('A', {kats: [cat]}); await wait(() => dr.querySelector('.error')); out.push(dr.querySelector('.error').textContent, dr.textContent.includes(t('wird_geladen')));
                      cfOpenTx({title: 'B', kats: [cat], months: ['2026-10']}); await wait(() => dr.querySelector('.error') && dr.querySelector('h2').textContent === 'B'); out.push(dr.querySelector('.error').textContent);
                      window.api = (p, ...a) => String(p).startsWith('/api/transactions') ? Promise.resolve({hits: 1240, sum: -5, transactions: [{date: '2026-10-01', name: 'N', purpose: 'Z', amount: -5}]}) : real(p, ...a);
                      txPanel('C', {kats: [cat]}); await wait(() => dr.querySelector('.dr-tx')); out.push(dr.textContent.includes(t('cf_tx_teil', '1', '1.240')));
                    } finally { window.api = real; closeDrawer(); }
                    return out; }""", cat)
                self.assertEqual(got, ["Dienst weg", False, "Dienst weg", True])
                # "as counted" (from a category's count under Cashflow-Positionen) goes with its category: named on the page, gone with
                # "Filter aufheben", with the category chip, and never asked without a category
                pg.evaluate("cat => txPanel(CP(cat), {kats: [cat], counted: true, date_from: '', date_to: ''})", cat); pg.wait_for_selector("#tx-page"); pg.click("#tx-page")
                pg.wait_for_selector("#uf-counted")
                self.assertEqual(pg.evaluate("[S.uf.counted, umsQuery().get('counted'), S.uf.est, S.uf.ext === undefined]"), [True, "1", False, True])
                self.assertIn("MoneyMoney", pg.inner_text("#uf-counted"))
                self.assertEqual(pg.evaluate("[umsQuery(Object.assign({}, S.uf, {kats: null})).get('counted'), umsQuery(Object.assign({}, S.uf, {uncategorized_flag: true})).get('counted')]"), [None, None])
                pg.click("#uf-chip-x"); until(pg, "!document.querySelector('#uf-counted') && !document.querySelector('#uf-chip-x')")
                self.assertEqual(pg.evaluate("[S.uf.counted, S.uf.kats, umsQuery().get('counted')]"), [False, None, None])
                pg.evaluate("cat => { Object.assign(S.uf, {kats: [cat], counted: true}); return route(); }", cat); pg.wait_for_selector("#uf-counted")
                pg.click("[data-kat-x='0']"); until(pg, "!document.querySelector('#uf-counted')"); self.assertFalse(pg.evaluate("S.uf.counted"))
                pg.evaluate("cat => { Object.assign(S.uf, {kats: [cat], katsLabel: 'Alle', counted: true}); return route(); }", cat); pg.wait_for_selector("[data-kat-all]")
                pg.click("[data-kat-all]"); until(pg, "!document.querySelector('[data-kat-all]')"); self.assertFalse(pg.evaluate("S.uf.counted"))
                # a figure of the cash flow opened on the page starts without it
                pg.evaluate("cat => { S.uf.counted = true; cfOpenTx({title: 'T', kats: [cat], months: ['2026-10']}, true); }", cat)
                until(pg, "location.hash === '#transactions' && S.uf.title === 'T'"); self.assertFalse(pg.evaluate("S.uf.counted"))
                self.assertEqual(errors, [])
                b.close()
        finally:
            self._close(d, app, srv)


class LockEmptiesTest(unittest.TestCase):
    """Locked, nothing of Kontor's data stays in the page -- held against every top-level part of web/app.js that changes while
    the page runs: lockWipe empties it (back to what it held before the first sign-in), or it is named in NO_DATA with the reason
    why it holds none. A new part with data that lockWipe does not know turns this red. What is typed in and not saved keeps the
    page as it is (lockKeeps), whatever page it is on; looking at a page is no input."""

    # parts that hold nothing of the user's data: they stay as they are when Kontor locks
    NO_DATA = {n: why for why, names in {
        "what this device and browser are (language, window, printing, the app's bar)": "LS LANG CHROME PRINT IS_LOCAL INSTALL_PROMPT SHELL_CMDS FROZEN_W PAGE_DOCKED PAGE_Y",
        "the sign-in itself and the lock (what the service says before a sign-in, counters, flags)": "SESSION AUTH LOGIN PAIR PK TID REVAL OFFLINE WIPE DEMO_PAGE USER_ACT",
        "work on its way: timers, counters, flags (no content)": "TASK BER SYNC MMH MMHP VB NB DEV PY ROUTE_SEQ STAY HOLD SAVE_NEXT AS_WARM AS_WATCH SNAP_T OV_T apN TIP AS_TOUCH",
        "whether something is typed and where the pages stand (no content: the page itself is emptied)": "DIRTY SCROLL",
        "Kontor's own texts: the help, where a tooltip leads": "HELP HELP_AT",
        "the microphone: ended and emptied by asMicStop before the lock": "REC",
        "per element of the page, gone with it": "STACK_ORD KEY_SEEN"}.items() for n in names.split()}
    # ... and what stays of an emptied part: where you are and how you look at it -- no names, no amounts
    KEEP = {"S": ["csrf", "bye", "tab", "sub", "area", "steuerEnt", "mode", "plan", "real", "realB", "all", "alleB", "proposal", "cfEbene", "planEbene", "cfZeit", "cfVon", "cfBis", "cfPieArt",
                  "cfHeatMode", "steuerJahr", "vonJahr", "logMin", "bchBtn", "bchLen", "bchLink", "bchModus", "bchPlan", "bchRange", "bchYr", "lcLen", "lcModus", "lcOrder", "lcPos", "lcPosModes",
                  "lcRange", "lcSel", "lcYr", "bilW", "blocks", "posOpen", "depOpen"],
            "AS": ["open", "prev", "effort", "save", "gen", "cw", "taW", "ptr", "loadVis", "openSeq"],
            "BOOK": ["seq"], "FIND": ["tm", "mt", "mo", "hl", "hn"], "BCH": ["ro"], "LC": ["ro"], "CF": ["ro"]}
    SER = """const ser = (v, d = 0) => { if (v === null || v === undefined) return String(v); const tp = typeof v; if (tp === 'function') return 'fn';
        if (tp !== 'object') return tp === 'string' ? JSON.stringify(v) : String(v);
        if (d > 5) return '…'; if (v instanceof Node) return 'node';
        if (Array.isArray(v)) return '[' + v.map(x => ser(x, d + 1)).join(',') + ']';
        if (v instanceof Set) return 'Set[' + [...v].map(x => ser(x, d + 1)).join(',') + ']';
        if (v instanceof Map) return 'Map[' + [...v].map(([k, x]) => ser(k, d + 1) + ':' + ser(x, d + 1)).join(',') + ']';
        const p = Object.getPrototypeOf(v); if (p !== Object.prototype && p !== null) return (v.constructor && v.constructor.name) || 'object';
        return '{' + Object.keys(v).sort().map(k => k + ':' + ser(v[k], d + 1)).join(',') + '}'; };
      const part = v => v && typeof v === 'object' && !Array.isArray(v) && Object.getPrototypeOf(v) === Object.prototype ? Object.fromEntries(Object.keys(v).map(k => [k, ser(v[k], 1)])) : {'': ser(v)};"""

    @staticmethod
    def top_names(src):
        """[(const|let, name)] of every top-level declaration of the page, also the further names of one line."""
        out = []
        for m in re.finditer(r"^(const|let) ", src, re.M):
            kind, end = m.group(1), src.find("\n", m.end())
            line, j, depth, quote, expect = src[m.end():end if end >= 0 else len(src)], 0, 0, "", True
            while j < len(line):
                c = line[j]
                if quote:
                    if c == "\\":
                        j += 1
                    elif c == quote:
                        quote = ""
                elif c in "'\"`":
                    quote = c
                elif c in "([{":
                    depth += 1
                elif c in ")]}":
                    depth -= 1
                elif depth == 0 and line.startswith("//", j):
                    break
                elif depth == 0 and c == ";":
                    n = re.match(r";\s*(const|let) ", line[j:])
                    if not n:
                        break
                    kind, j, expect = n.group(1), j + n.end() - 1, True
                elif depth == 0 and c == ",":
                    expect = True
                elif expect and depth == 0 and (c.isalpha() or c in "_$"):
                    n = re.match(r"[A-Za-z_$][\w$]*", line[j:])
                    if re.match(r"\s*(=(?!=|>)|;|,|$)", line[j + n.end():]):
                        out.append((kind, n.group(0)))
                    j, expect = j + n.end() - 1, False
                j += 1
        return out

    @classmethod
    def state_names(cls, src):
        """... those that hold state: declared with let, or a const whose content is changed somewhere in the file."""
        name = r"(?<![\w$.])([A-Za-z_$][\w$]*)"
        changed = set(re.findall(name + r"(?:\.[\w$]+|\[[^\]\n]+\])+\s*(?:=(?!=|>)|\+=|-=|\+\+|--|\|\|=|\?\?=)", src))          # A.x = …, A[k] += …
        changed |= set(re.findall(name + r"(?:\.[\w$]+)*\.(?:push|pop|shift|unshift|splice|set|add|delete|clear|sort|fill)\(", src))          # A.list.push(…), A.add(…)
        changed |= set(re.findall(r"\bdelete ([A-Za-z_$][\w$]*)[.\[]", src)) | set(re.findall(r"Object\.assign\(([A-Za-z_$][\w$]*)\b", src))
        return [(kind, n) for kind, n in cls.top_names(src) if kind == "let" or n in changed]

    def test_the_list_of_parts_is_found(self):
        """The reading of the page's source finds what it must: parts of every kind, none twice, none of a function's inside."""
        names = self.top_names("const A = {x: [1, 2]}, B = new Map(); let c = 0;\nfunction f() {\n  const inner = 1;\n}\nlet D = null, E = 'a,b = 1';   // F = 2\nconst G = x => x === 1;\n")
        self.assertEqual(names, [("const", "A"), ("const", "B"), ("let", "c"), ("let", "D"), ("let", "E"), ("const", "G")])
        got = [n for _, n in self.state_names("const A = {}; const B = {};\nconst C = [];\nlet D = 1;\nconst E = new Set();\nfunction f() { A.x = 1; C.push(2); if (B.x === 1) E.add(1); }\n")]
        self.assertEqual(got, ["A", "C", "D", "E"])
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "app.js"), encoding="utf-8") as f:
            real = [n for _, n in self.state_names(f.read())]
        for n in ("S", "AS", "UMS", "KB_EFF", "AP", "BOOK", "KZ", "OFFKEY", "TYPED", "QK", "CTX", "CFG_DRAWN"):
            self.assertIn(n, real)
        self.assertEqual(sorted(set(self.NO_DATA) - set(real)), [], "named as holding no data, but no part of the page any more")

    def test_every_part_is_emptied(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "app.js"), encoding="utf-8") as f:
            state = self.state_names(f.read())
        checked = [(k, n) for k, n in state if n not in self.NO_DATA]
        snap = "() => { %s return {%s}; }" % (self.SER, ", ".join("%s: typeof %s === 'function' ? null : part(%s)" % (n, n, n) for _, n in checked))
        taint = "() => { const no = []; %s return no; }" % " ".join(
            "{ const v = %s; if (typeof v === 'function') {} else if (v instanceof Map) v.set('__probe', 'TAINT'); else if (v instanceof Set) v.add('TAINT'); else if (Array.isArray(v)) v.push('TAINT');"
            " else if (v && typeof v === 'object') v.__probe = 'TAINT'; else %s }" % (n, "%s = {__probe: 'TAINT'};" % n if kind == "let" else "no.push('%s');" % n) for kind, n in checked)
        d, store, app, srv = PageLogicBrowserTest._open(self)
        url = "http://127.0.0.1:%d/" % srv.server_address[1]
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                errors = []
                pg = b.new_page(viewport={"width": 1440, "height": 900}); pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto(url); pg.wait_for_selector("#login-pw")
                base = pg.evaluate(snap)          # before the first sign-in: what every part holds when nothing is loaded
                self.assertEqual(pg.evaluate("WIPE_KEEP"), self.KEEP)          # (what stays is named here too: nothing joins it unseen)
                PageLogicBrowserTest._sign_in(pg, first=True)
                pg.wait_for_selector(".ov-grid .ov-plot svg")
                # every page from the menu and its tabs: looking at a page is no input -- each would be emptied
                todo, seen = pg.evaluate("[...document.querySelectorAll('#nav a[href^=\"#\"]')].map(a => a.getAttribute('href'))"), []
                self.assertGreater(len(todo), 8)
                while todo:
                    h = todo.pop(0)
                    if h in seen:
                        continue
                    seen.append(h)
                    pg.evaluate("h => { location.hash = h; }", h); quiet(pg)
                    self.assertFalse(pg.evaluate("lockKeeps()"), h)
                    tab = h[1:].split("/")[0]
                    todo += [s for s in pg.evaluate("""tab => [...new Set([...document.querySelectorAll('#main a[href^="#' + tab + '/"], #main [data-next^="#' + tab + '/"]')]
                        .map(a => (a.getAttribute('href') || a.dataset.next).split('?')[0]))]""", tab) if s not in seen]
                self.assertGreater(len(seen), 20)
                pg.evaluate("location.hash = '#accounts'"); pg.wait_for_selector("tr[data-uuid] .k-hist")
                pg.evaluate("openHistDrawer('%s', 'balances')" % F.uid("priv.depot")); pg.wait_for_selector("#h-add")
                self.assertFalse(pg.evaluate("lockKeeps()"))
                # what the pages of this test cannot fill: as a session fills it -- the assistant's notes and hints, the rule page's
                # accounts, category paths, the address of the Mac, rows opened by their names, a banner naming accounts, a quick
                # answer over the page -- and every part marked, whatever it is
                pg.evaluate("""() => { AS.mem = {items: [{id: 'n1', text: 'Tochter studiert'}]}; AS.open_items = [{text: '3 Buchungen warten'}]; AS.msgs.push({role: 'user', text: 'geheim'}); AS.conv = 'c9';
                    AS.busy = true; AS.job = 'j1'; AP.set('1', {opts: [{v: 'u1 | Girokonto Musterbank'}]}); KB_EFF = [{path: 'Wohnen / Miete Musterweg'}];
                    S.remoteCache = {r: {host: 'mein-mac.example.ts.net'}}; S.cfTog['r:expenses/Wohnen'] = true; S.cfBrOpen = {'op|Miete Musterweg': true}; S.uf.q = 'Arzt'; S.sel.add('tx1');
                    const bn = document.querySelector('#banner'); bn.innerHTML = 'Neue Konten: Girokonto Musterbank'; bn.className = 'banner info';
                    void asQuick({page: 'Bilanz', label: 'Girokonto Musterbank', text: 'Okt 26: 12.345'}, 20, 20);
                    window.__badge = ''; navigator.clearAppBadge = () => { window.__badge = 'cleared'; return Promise.resolve(); }; }""")
                pg.wait_for_selector(".as-pop")
                gen = pg.evaluate("AS.gen")
                self.assertEqual(pg.evaluate(taint), [])
                self.assertFalse(pg.evaluate("lockKeeps()"))
                # locked as a lock from elsewhere does it (idle, another device) -- with a request on its way that is answered after it
                got = pg.evaluate("""async () => { const real = window.fetch; let release; const gate = new Promise(r => { release = r; });
                    window.fetch = async (u, o) => { if (!String(u).startsWith('/api/status')) return real(u, o); await gate;
                      return new Response(JSON.stringify({late: true, storage: {encrypted: true}}), {status: 200, headers: {'Content-Type': 'application/json'}}); };
                    try { const late = api('/api/status').then(r => { S.STATUS = r; return 'taken'; }, e => e.stale ? 'not taken' : e.message);
                      S.csrf = null; showLogin(); release(); return [await late, S.STATUS, document.querySelector('#login-btn').textContent]; } finally { window.fetch = real; } }""")
                self.assertEqual(got, ["not taken", None, "Anmelden"])          # (the sign-in, not the first start's form: a password is set since then)
                pg.wait_for_selector("#login:not(.hidden)")
                after = pg.evaluate(snap)
                left = []
                for _, n in checked:
                    if base[n] is None:
                        continue
                    for key in sorted(set(base[n]) | set(after[n])):
                        if key not in self.KEEP.get(n, []) and base[n].get(key) != after[n].get(key):
                            left.append("%s%s: %s" % (n, "." + key if key else "", str(after[n].get(key))[:90]))
                self.assertEqual(left, [], "left in the page after the lock -- emptied by lockWipe (wipeParts), or named in NO_DATA with the reason")
                self.assertEqual(pg.evaluate("[document.querySelector('#banner').textContent, document.querySelectorAll('.as-pop').length, window.__badge, AS.gen > %d, OFFKEY]" % gen), ["", 0, "cleared", True, None])
                body = pg.evaluate("document.body.innerHTML")
                for word in ("Musterbank", "Alpha GbR", "Beteiligung", "geheim", "12.345"):
                    self.assertNotIn(word, body)
                # signed in again: loaded anew, the page where it was
                PageLogicBrowserTest._sign_in(pg); pg.wait_for_selector("tr[data-uuid] .k-hist")
                self.assertTrue(pg.evaluate("!!S.DATA && !!S.CFG && S.KONTEN.length > 0 && location.hash === '#accounts'"))
                # a window out of sight learns of the lock too, and empties itself -- without counting as activity
                asked = []; pg.on("request", lambda r: asked.append(r.headers.get("x-kontor-background")) if r.url.endswith("/api/session") else None)
                pg.evaluate("Object.defineProperty(document, 'hidden', {configurable: true, get: () => true})")
                pg.evaluate("hiddenCheck()"); self.assertTrue(pg.evaluate("!!S.DATA && !!S.csrf"))          # still signed in: nothing happens
                app.sessions.drop_all()
                pg.evaluate("hiddenCheck()")
                self.assertEqual(pg.evaluate("[S.DATA, S.CFG, S.csrf, document.querySelector('#main').childElementCount, !document.querySelector('#login').classList.contains('hidden')]"), [None, None, None, 0, True])
                self.assertTrue(len(asked) >= 2 and set(asked) == {"1"}, asked)
                self.assertEqual(errors, [])
                b.close()
        finally:
            PageLogicBrowserTest._close(self, d, app, srv)

    def test_what_is_typed_keeps_the_page(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d, store, app, srv = PageLogicBrowserTest._open(self, ALL_NEW)
        url = "http://127.0.0.1:%d/" % srv.server_address[1]
        folder = os.path.join(d, "Belege neu"); os.makedirs(folder)
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                errors = []
                pg = b.new_page(viewport={"width": 1440, "height": 900}); pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto(url); PageLogicBrowserTest._sign_in(pg, first=True)
                keeps = lambda: pg.evaluate("lockKeeps()")

                def lock_and_back(sel=None):
                    """Locked and signed in again: kept, the page is the very same (not drawn anew)."""
                    pg.evaluate("document.querySelector('#main').firstElementChild.dataset.same = '1'")
                    pg.evaluate("lockNow()"); pg.wait_for_selector("#login:not(.hidden)")
                    pg.evaluate("showLogin()")          # the sign-in drawn again (another way to sign in chosen): a kept page is not judged a second time
                    kept = pg.evaluate("[!!S.DATA && !!S.CFG, WIPE.kept === location.hash]")
                    PageLogicBrowserTest._sign_in(pg)
                    if sel:
                        pg.wait_for_selector(sel)
                    return kept + [pg.evaluate("(document.querySelector('#main').firstElementChild || {dataset: {}}).dataset.same === '1'")]

                # Planung (no save button of the page): an event typed, a parameter, a figure in an open cell -- each keeps the page
                pg.evaluate("location.hash = '#planning'"); pg.wait_for_selector("#p_model")
                self.assertFalse(keeps())
                pm = pg.evaluate("B().plan_months")
                cell = 'tr[data-key="expenses/Wohnen"]:not([data-cat]) td[data-month="%s"]' % pm[2]
                pg.dblclick(cell); pg.wait_for_selector(cell + " input"); self.assertFalse(keeps())          # opened, nothing typed: no input
                pg.fill(cell + " input", "-99"); self.assertTrue(keeps())
                pg.press(cell + " input", "Escape"); pg.wait_for_selector(cell + ":not(:has(input))"); self.assertFalse(keeps())
                pg.fill("#p_infl", "7"); self.assertTrue(keeps()); pg.fill("#p_infl", "2"); self.assertFalse(keeps())          # back to what it was: no input
                pg.evaluate("route()"); pg.wait_for_selector("#p_model"); self.assertFalse(keeps())
                pg.click("label.switch:has(#realan)"); pg.wait_for_selector(".legend .pill"); self.assertFalse(keeps())          # a switch acts at once: no input
                pg.click("label.switch:has(#realan)"); pg.wait_for_selector(cell + ".editable")
                pg.fill(".ev-row:last-child .ev-text", "Urlaub"); self.assertTrue(keeps())
                self.assertEqual(lock_and_back(), [True, True, True])
                self.assertEqual(pg.input_value(".ev-row:last-child .ev-text"), "Urlaub")          # ... and it is still there after the sign-in
                pg.fill(".ev-row:last-child .ev-text", ""); self.assertFalse(keeps())
                # ... a plan figure that could not be saved: the field is not dead -- Esc leaves it (↩ would try again)
                pg.dblclick(cell); pg.wait_for_selector(cell + " input"); pg.fill(cell + " input", "-77")
                pg.evaluate("() => { window.__api = window.api; window.api = (p, ...a) => p === '/api/plan' ? Promise.reject(new Error('geht nicht')) : window.__api(p, ...a); }")
                pg.press(cell + " input", "Enter"); until(pg, "document.querySelector('#toast').textContent.includes('geht nicht')")
                self.assertTrue(pg.query_selector(cell + " input"))
                pg.evaluate("() => { window.api = window.__api; }"); pg.focus(cell + " input")
                pg.press(cell + " input", "Escape"); pg.wait_for_selector(cell + ":not(:has(input))")
                self.assertEqual(app.plan_all()["areas"].get(pg.evaluate("S.area"), {}).get("rows") or {}, {})
                # Kategorisieren: transactions taken out of a proposal; Auto-Buchungen and the assistant's field say it themselves
                self.assertEqual(pg.evaluate("""() => { const out = []; KZ.aus = {g1: new Set()}; out.push(lockKeeps()); KZ.aus.g1.add(7); out.push(lockKeeps()); KZ.aus = {};
                    AS.memNew = 'merk dir'; out.push(lockKeeps()); AS.memNew = ''; AS.memDraft = 'neu'; out.push(lockKeeps()); AS.memDraft = null;
                    BOOK.off.add('k1'); out.push(lockKeeps()); BOOK.off.clear(); AS.refs.push({}); out.push(lockKeeps()); AS.refs.length = 0; out.push(lockKeeps()); return out; }"""),
                                 [False, True, True, True, True, True, False])
                # the side panel: a month's balance typed -- the page stays, and after the sign-in the panel is open again with it
                pg.evaluate("location.hash = '#accounts'"); pg.wait_for_selector("tr[data-uuid] .k-hist")
                pg.evaluate("openHistDrawer('%s', 'balances')" % F.uid("priv.depot")); pg.wait_for_selector("#h-grid input:not([disabled])")
                self.assertFalse(keeps())
                field = "#h-grid label:last-child input"
                pg.fill(field, "4.321,00"); self.assertTrue(keeps())
                self.assertEqual(lock_and_back("#drawer.open"), [True, True, True])
                self.assertEqual(pg.input_value(field), "4.321,00"); self.assertTrue(pg.evaluate("HD.uuid === '%s'" % F.uid("priv.depot")))
                pg.evaluate("renderHist(HD.r); closeDrawer()"); self.assertFalse(keeps())
                # Immobilien: looking at a calculation is no input -- the page is emptied; a figure typed keeps it
                pg.evaluate("location.hash = '#properties'"); pg.wait_for_selector("#im-new")
                pg.once("dialog", lambda dl: dl.accept("Parkweg")); pg.click("#im-new"); pg.wait_for_selector("#im-kalk-new")
                pg.once("dialog", lambda dl: dl.accept("Basis")); pg.click("#im-kalk-new"); pg.wait_for_selector("#im-calc")
                quiet(pg); pg.wait_for_selector("#im-calc")
                self.assertTrue(pg.evaluate("!!IM.edit")); self.assertFalse(keeps())
                self.assertEqual(lock_and_back("#im-calc"), [False, False, False])
                pg.wait_for_selector("#main input[data-p]"); quiet(pg)
                pg.evaluate("""() => { const f = [...document.querySelectorAll('#main input[data-p]')].find(x => x.type === 'number' && x.value !== ''); f.id = 'probe-field'; }""")
                old = pg.input_value("#probe-field"); pg.fill("#probe-field", str(int(float(old.replace(",", "."))) + 1000)); self.assertTrue(keeps())
                pg.keyboard.press("Tab"); until(pg, "immoTyped()"); self.assertTrue(keeps())
                kept = pg.evaluate("(async () => { await lockNow(); return [!!S.DATA, WIPE.kept === location.hash]; })()"); self.assertEqual(kept, [True, True])
                PageLogicBrowserTest._sign_in(pg); pg.wait_for_selector("#im-calc")
                pg.evaluate("IM.edit = null; route()"); pg.wait_for_selector("#im-calc"); self.assertFalse(keeps())
                # a page that saves itself (Einstellungen -> Belege: no button): typed, locked before it is saved -- no note over the
                # sign-in, the page stays, and signing in saves what was typed
                pg.evaluate("location.hash = '#settings/receipts'"); pg.wait_for_selector("#e-bl-ordner"); quiet(pg)
                pg.fill("#e-bl-ordner", folder); self.assertTrue(pg.evaluate("DIRTY.on && !!DIRTY.leave"))
                pg.evaluate("lockNow()"); pg.wait_for_selector("#login:not(.hidden)")
                self.assertTrue(pg.evaluate("!!S.CFG && WIPE.kept === location.hash"))
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.wait_for_timeout(700)          # (the field left: its save comes too late -- said by the sign-in, not by a note)
                self.assertNotIn("angemeldet", pg.inner_text("#toast")); self.assertNotEqual(store.load("config.json")["receipts"]["folder"], folder)
                pg.click("#login-btn"); wait_shell(pg)
                stored(pg, lambda: store.load("config.json")["receipts"]["folder"] == folder)
                self.assertEqual(pg.input_value("#e-bl-ordner"), folder); until(pg, "!DIRTY.on")
                self.assertEqual(errors, [])
                b.close()
        finally:
            PageLogicBrowserTest._close(self, d, app, srv)

    def test_nothing_over_or_beside_the_sign_in(self):
        """Locked, nothing of the data is to be seen or fetched over or beside the sign-in -- also where the page stays because
        something is typed: a question with figures, the menu of a right click, a password typed, an answer that comes late. The
        kept page lies under the sign-in, out of reach. ⌘L while the service does not answer locks all the same, and the window
        does not open by itself again. What is saved is no longer typed; a field with nothing to lose keeps nothing."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d, store, app, srv = PageLogicBrowserTest._open(self, ALL_NEW)
        url = "http://127.0.0.1:%d/" % srv.server_address[1]
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                errors = []
                pg = b.new_page(viewport={"width": 1440, "height": 900}); pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto(url); PageLogicBrowserTest._sign_in(pg, first=True)
                keeps = lambda: pg.evaluate("lockKeeps()")
                idle_lock = "() => { S.csrf = null; showLogin(); }"          # as an idle lock found by a request does it (no ⌘L)
                # what is to be seen or reached outside the sign-in while locked: nothing that is drawn, nothing for Tab
                outside = """() => [...document.querySelectorAll('body *')].filter(e => !e.closest('#login, #boot') && e.getClientRects().length > 0
                    && (e.matches('input, button, select, textarea, a[href], [tabindex]') || [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()))).map(e => e.tagName + '#' + e.id + '.' + e.className).slice(0, 5)"""
                pg.evaluate("location.hash = '#planning'"); pg.wait_for_selector("#p_model")
                P, pm = pg.evaluate("[S.area, B().plan_months]")
                plan = lambda: (app.plan_all()["areas"].get(P) or {})
                cell = 'tr[data-key="expenses/Wohnen"]:not([data-cat]) td[data-month="%s"]' % pm[1]
                pbox = 'tr[data-key="expenses/Wohnen"]:not([data-cat]) .edit'
                # a value of your own in a month, then another rule for its row: Kontor asks first, the figures in the question --
                # the rule's field is typed and not saved, so the page stays when Kontor locks
                pg.evaluate("plan({row: 'expenses/Wohnen', month: '%s', value: -4321})" % pm[1])
                until(pg, "(((B().plan.rows || {})['expenses/Wohnen'] || {}).amounts || {})['%s'] === -4321 && !!document.querySelector('%s')" % (pm[1], pbox.replace("'", "\\'")))
                pg.select_option(pbox + " .meth", "fix"); pg.fill(pbox + " .amount", "-500"); pg.click(pbox + " .save"); pg.wait_for_selector(".dlg .pk-list")
                self.assertIn("4.321,00", pg.inner_text(".dlg")); self.assertTrue(keeps())
                pg.evaluate("document.querySelector('#main').insertAdjacentHTML('beforeend', '<input type=\"password\" id=\"probe-pw\" value=\"\">')")
                pg.evaluate("() => { const f = document.querySelector('#probe-pw'); f.value = 'geheim-neu'; f.dispatchEvent(new Event('input', {bubbles: true})); }")
                pg.evaluate(idle_lock); pg.wait_for_selector("#login:not(.hidden)")
                self.assertEqual(pg.evaluate("[document.querySelectorAll('.dlg-back').length, WIPE.kept === location.hash, !!S.DATA, document.querySelector('#probe-pw').value, WIPE.locked]"),
                                 [0, True, True, "", True])
                self.assertNotIn("4.321,00", pg.evaluate("document.body.innerText"))
                self.assertEqual(pg.evaluate(outside), []); self.assertTrue(pg.evaluate("document.querySelector('#shell').classList.contains('hidden') && document.querySelector('#drawer').classList.contains('hidden')"))
                until(pg, "document.querySelector('#login').contains(document.activeElement)")
                # ... and nothing is asked over the sign-in while locked
                self.assertEqual(pg.evaluate("async () => [await choose('<b>Wohnen 4.321,00</b>', [['keep', 'x']]), await askPassword('?'), document.querySelectorAll('.dlg-back').length]"), [None, None, 0])
                self.assertEqual(plan()["rows"]["expenses/Wohnen"].get("method"), None)          # (the question was cancelled: nothing saved)
                PageLogicBrowserTest._sign_in(pg); until(pg, "!!S.CFG && !!S.DATA && !!S.csrf")
                self.assertEqual(pg.input_value(pbox + " .meth"), "fix"); self.assertTrue(keeps())          # the page as it was left
                self.assertFalse(pg.evaluate("document.querySelector('#drawer').classList.contains('hidden')"))
                # the same question, its answer on the way when Kontor locks and arriving after it: nothing appears, nothing is saved
                got = pg.evaluate("""async sel => { const real = window.fetch; let release, held = 0; const gate = new Promise(r => { release = r; });
                    window.fetch = async (u, o) => { if (String(u) !== '/api/plan' || !o || o.method !== 'POST') return real(u, o); const r = await real(u, o); held++; await gate; return r; };
                    try { document.querySelector(sel + ' .save').click(); await new Promise(r => { const t = setInterval(() => { if (held) { clearInterval(t); r(); } }, 20); });
                      S.csrf = null; showLogin(); release(); await new Promise(r => setTimeout(r, 400));
                      return [held, document.querySelectorAll('.dlg-back').length, WIPE.kept === location.hash]; } finally { window.fetch = real; } }""", pbox)
                self.assertEqual(got, [1, 0, True]); self.assertEqual(plan()["rows"]["expenses/Wohnen"].get("method"), None)
                PageLogicBrowserTest._sign_in(pg); until(pg, "!!S.CFG && !!S.DATA && !!S.csrf")
                # the menu of a right click holds what was under the pointer: closed by the lock, kept page or not
                pg.evaluate("route()"); pg.wait_for_selector(cell)
                pg.fill(".ev-row:last-child .ev-text", "Urlaub"); self.assertTrue(keeps())
                pg.click(cell, button="right"); pg.wait_for_selector("#ctx"); self.assertTrue(pg.evaluate("typeof CTX.close === 'function'"))
                pg.evaluate(idle_lock); pg.wait_for_selector("#login:not(.hidden)")
                self.assertEqual(pg.evaluate("[!!document.querySelector('#ctx'), CTX.close, WIPE.kept === location.hash]"), [False, None, True]); self.assertEqual(pg.evaluate(outside), [])
                PageLogicBrowserTest._sign_in(pg); until(pg, "!!S.CFG && !!S.DATA && !!S.csrf")
                self.assertEqual(pg.input_value(".ev-row:last-child .ev-text"), "Urlaub")
                # a request that went through but is no save of the page leaves it typed; a part of the page said to be saved is not
                self.assertEqual(pg.evaluate("""async () => { const out = []; await api('/api/bookings/plan', {hold: [], changes: {}}); await api('/api/storage/notice', {}); out.push(lockKeeps());
                    typedSaved(document.querySelector('.ev-row:last-child')); out.push(lockKeeps()); return out; }"""), [True, False])
                pg.fill(".ev-row:last-child .ev-text", "Urlaub im Mai"); self.assertTrue(keeps())          # typed on: not saved again
                pg.fill(".ev-row:last-child .ev-text", ""); self.assertFalse(keeps())
                pg.click(cell, button="right"); pg.wait_for_selector("#ctx")
                pg.evaluate(idle_lock); pg.wait_for_selector("#login:not(.hidden)")
                self.assertEqual(pg.evaluate("[!!document.querySelector('#ctx'), CTX.close, S.DATA, WIPE.kept]"), [False, None, None, None]); self.assertEqual(pg.evaluate(outside), [])
                PageLogicBrowserTest._sign_in(pg); pg.wait_for_selector("#p_model"); until(pg, "!!S.CFG && !!S.DATA")
                # Steuer: a depreciation typed is kept; left, the field saves itself (the page is not drawn anew at once) -- saved, it
                # keeps nothing (an area with a rental object: the private one has none, and so no field)
                pg.evaluate("location.hash = '#tax'"); pg.wait_for_selector("#st-ent"); quiet(pg)
                pg.evaluate("() => { S.steuerEnt = S.DATA.tax.entities.find(e => e.share).uuid; return route(); }"); pg.wait_for_selector("#main .depreciation")
                self.assertFalse(keeps())
                pg.fill("#main .depreciation >> nth=0", "1234"); self.assertTrue(keeps())
                pg.press("#main .depreciation >> nth=0", "Tab"); stored(pg, lambda: 1234 in [v for o in store.load("config.json")["tax"]["depreciation"].values() for v in (o.values() if isinstance(o, dict) else [o])])
                until(pg, "!lockKeeps()"); quiet(pg)          # (the report built from it is there, the page drawn from it)
                pg.fill("#main .depreciation >> nth=0", "1300"); self.assertTrue(keeps())          # ... changed again: typed again
                pg.evaluate("route()"); pg.wait_for_selector("#main .depreciation"); self.assertFalse(keeps())
                # a field that only says how a button is to act has nothing to lose: it keeps nothing
                pg.evaluate("location.hash = '#settings/backup'"); pg.wait_for_selector("#rs-pw-reset")
                pg.check("#rs-pw-reset"); pg.fill("#pk-name", "Mein Paket"); pg.uncheck("#un-prog"); self.assertFalse(keeps())
                # ⌘L while the service does not answer: locked and emptied all the same -- and when it answers again (the session there
                # lives on: the lock never reached it) the window does not open by itself; the lock is made up for
                pg.evaluate("location.hash = '#balance'"); pg.wait_for_selector("#bch"); pg.wait_for_selector("tr.pos")
                pg.evaluate("() => { window.__fetch = window.fetch; window.fetch = () => Promise.reject(new TypeError('Failed to fetch')); }")
                pg.evaluate("lockNow()"); pg.wait_for_selector("#login:not(.hidden)")
                self.assertEqual(pg.evaluate("[S.DATA, S.CFG, S.KONTEN.length, document.querySelector('#main').childElementCount, document.querySelector('#shell').classList.contains('hidden'), !!WIPE.owed, S.csrf]"),
                                 [None, None, 0, 0, True, True, None])
                self.assertIn("5 s", pg.inner_text("#login-err")); self.assertEqual(pg.evaluate(outside), [])
                self.assertGreaterEqual(len(app.sessions._s), 1)          # (the service knows nothing of the lock yet: its sessions live on)
                pg.evaluate("() => { window.fetch = window.__fetch; }"); pg.evaluate("checkSession()")
                self.assertEqual(pg.evaluate("[!document.querySelector('#login').classList.contains('hidden'), document.querySelector('#shell').classList.contains('hidden'), S.csrf, S.DATA, WIPE.owed]"),
                                 [True, True, None, None, None])
                self.assertEqual(len(app.sessions._s), 0)
                pg.wait_for_timeout(5600)          # (the retry of the first, unanswered look at the session: it opens nothing either)
                self.assertTrue(pg.evaluate("!document.querySelector('#login').classList.contains('hidden') && !S.csrf && !S.DATA"))
                # ... the same, and the service never takes the lock (it answers the session, not the lock): the window stays shut until you sign in
                PageLogicBrowserTest._sign_in(pg); pg.wait_for_selector("#bch"); until(pg, "!!S.CFG && !!S.DATA")
                pg.evaluate("() => { window.__fetch = window.fetch; window.fetch = (u, o) => String(u) === '/api/lock' ? Promise.reject(new TypeError('Failed to fetch')) : window.__fetch(u, o); }")
                pg.evaluate("lockNow()"); pg.wait_for_selector("#login:not(.hidden)")
                self.assertEqual(pg.evaluate("[S.DATA, S.csrf, !!WIPE.owed, document.querySelector('#shell').classList.contains('hidden')]"), [None, None, True, True])
                self.assertEqual(len(app.sessions._s), 1)
                pg.evaluate("REVAL = 0; revalidate()")          # the window brought to the front: the session lives, the window stays locked
                self.assertEqual(pg.evaluate("[!document.querySelector('#login').classList.contains('hidden'), S.csrf, S.DATA, !!WIPE.owed]"), [True, None, None, True])
                pg.evaluate("() => { window.fetch = window.__fetch; }")
                PageLogicBrowserTest._sign_in(pg); pg.wait_for_selector("#bch"); until(pg, "!!S.CFG && !!S.DATA")
                self.assertEqual(pg.evaluate("[WIPE.owed, WIPE.locked]"), [None, False])
                # locked again while the sign-in still loads (the page emptied, nothing in it yet): what it asked for is from
                # before the lock all the same -- not taken into the locked page
                pg.evaluate(idle_lock); pg.wait_for_selector("#login:not(.hidden)"); self.assertEqual(pg.evaluate("[S.DATA, WIPE.kept]"), [None, None])
                pg.evaluate("""() => { const real = window.fetch; window.__fetch = real; window.__held = 0; const gate = new Promise(r => { window.__release = r; });
                    window.fetch = async (u, o) => { const r = await real(u, o); if (['/api/status', '/api/dataset', '/api/config', '/api/accounts', '/api/categories'].includes(String(u))) { window.__held++; await gate; } return r; }; }""")
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.click("#login-btn"); until(pg, "window.__held >= 5")
                pg.evaluate(idle_lock); pg.evaluate("() => { window.__release(); window.fetch = window.__fetch; }"); pg.wait_for_timeout(500)
                self.assertEqual(pg.evaluate("[S.DATA, S.CFG, S.STATUS, S.KONTEN.length, !document.querySelector('#login').classList.contains('hidden'), document.querySelector('#shell').classList.contains('hidden')]"),
                                 [None, None, None, 0, True, True])
                PageLogicBrowserTest._sign_in(pg); pg.wait_for_selector("#bch"); until(pg, "!!S.CFG && !!S.DATA")
                self.assertEqual(errors, [])
                b.close()
        finally:
            PageLogicBrowserTest._close(self, d, app, srv)


class PagesAsSeenBrowserTest(unittest.TestCase):
    """What the pages show, as found by looking at them before 3.18.0. Steuer: interest of a loan alone is no rental (no table,
    no AfA for it), nothing is neither green nor red, an area is named once, the AfA saves itself when its field is left and the
    figures follow; Umsätze, Planung, Kategorisieren, Auto-Buchungen, Einrichtung say what they should without explaining on the
    page; a share inside a slice reads on its colour, both parts of the monthly chart count in one unit. At the iPhone: the amount
    of a transaction or booking is in view without scrolling sideways, a heading scrolls with its column, names and amounts are
    whole or not there, a row's plan rule waits behind its tag, the forms below the plan stay inside their card."""

    _open = PageLogicBrowserTest._open
    _close = PageLogicBrowserTest._close
    _sign_in = staticmethod(PageLogicBrowserTest._sign_in)
    # Gesamtcashflow: every name's middle within the height of its own band -- [as many names as bands, the names that are not]
    BESIDE = """(() => { const ls = [...document.querySelectorAll('#cf-flow .cf-fl-l')], ns = [...document.querySelectorAll('#cf-flow .cf-fl-g .cf-fl-n')];
        return [ls.length > 5 && ls.length === ns.length, ls.map((l, i) => { const a = l.getBoundingClientRect(), b = ns[i].getBoundingClientRect(), m = (a.top + a.bottom) / 2;
          return m >= b.top - 3 && m <= b.bottom + 3 ? '' : l.textContent; }).filter(Boolean)]; })()"""
    # a name broken onto more lines goes on under its text, not under the triangle or the colour before it: [name, how far the
    # lines below start left of its first letter] of each broken name in the cells chosen
    BROKEN = """sel => [...document.querySelectorAll(sel)].map(td => { const w = document.createTreeWalker(td, NodeFilter.SHOW_TEXT, {acceptNode: n => n.textContent.trim() && !n.parentElement.closest('.disc, .caret') ? 1 : 3});
        const first = w.nextNode(); if (!first) return null; const r = document.createRange(); r.setStart(first, 0); r.setEnd(td, td.childNodes.length);
        const rs = [...r.getClientRects()].filter(x => x.width > 0.5), f = rs[0], below = rs.filter(x => x.top > f.bottom - 2);
        return below.length ? [r.toString().trim(), Math.round(f.left - Math.min(...below.map(x => x.left)))] : null; }).filter(Boolean)"""

    def test_at_the_mac(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d, store, app, srv = self._open(ALL_NEW)
        url = "http://127.0.0.1:%d/" % srv.server_address[1]
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                errors = []
                pg = b.new_page(viewport={"width": 1440, "height": 900}); pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.emulate_media(color_scheme="light")
                pg.goto(url); pg.evaluate("localStorage.setItem('kontor.theme', 'light')"); pg.reload(); self._sign_in(pg, first=True)
                # --- Steuer, the private area: only a loan's interest there -- no rental table, no AfA, the area named once
                pg.evaluate("location.hash = '#tax'"); pg.wait_for_selector("#st-ent"); quiet(pg)
                names = pg.eval_on_selector_all("#st-ent option", "os => os.map(o => o.textContent)")
                self.assertEqual(names[:2], ["Privat", "Alpha GbR (Anteil 40 %)"])
                loose = pg.evaluate("Object.keys(S.DATA.tax.entities.find(e => e.uuid === S.steuerEnt).years[S.steuerJahr].properties_list)")
                self.assertEqual(loose, ["(Darlehen ohne Objekt)"])              # (what the report gives: the loan's interest, no object)
                main = pg.inner_text("#main")
                self.assertIsNone(pg.query_selector('[data-ex="tax.rental"]')); self.assertIsNone(pg.query_selector(".depreciation, #afa-save"))
                self.assertNotIn("Entität", main); self.assertIn("11 Umsätze", main); self.assertIn("Keine Steuerberatung.", main)
                self.assertLess(len(pg.eval_on_selector_all("#main .note", "ns => ns[ns.length - 1].textContent")), 40)          # the long footer went into the tooltips
                # no rental: one short line with its "?" (four lines of explanation at the iPhone), and one name for the export
                self.assertEqual(pg.eval_on_selector_all("#main .note", "ns => [ns[0].textContent.trim().replace(/\\s*\\?$/, ''), !!ns[0].querySelector('.nw .hq')]"), ["Keine Vermietungskategorien in diesem Bereich.", True])
                self.assertEqual(pg.inner_text("#st-belege"), "Belege exportieren")
                # --- a company: its object with the AfA as a figure, the loose column beside it without a field, nothing coloured at 0,00
                pg.select_option("#st-ent", label=names[1]); pg.wait_for_selector(".depreciation")
                self.assertEqual(pg.input_value(".depreciation"), "40.000,00")
                # the parts above their sum (as a sum is read): what came in, "Einnahmen"; what it cost, "Werbungskosten"; interest and
                # AfA rows of their own; what is negative red, the share coloured as the result
                rows = pg.eval_on_selector_all('[data-ex="tax.rental"] tbody tr', "rs => rs.map(r => [r.className, r.cells[0].textContent.trim().split(/[ (]/)[0], r.cells[1].className])")
                self.assertEqual([r[1] for r in rows], ["Mieteinnahmen", "Einnahmen", "Hausgeld", "Werbungskosten", "Schuldzinsen", "AfA", "Ergebnis", "davon"])
                self.assertEqual([r[0] for r in rows], ["ind1", "total", "ind1", "total", "", "", "total", "total"])
                self.assertEqual([rows[i][2] for i in (0, 2, 4, 6, 7)], ["num", "num neg", "num neg", "num pos", "num pos"])
                self.assertIn("neg", pg.eval_on_selector_all('[data-ex="tax.positions"] tr.ind1 td.num', "cs => cs.filter(c => c.textContent.trim().startsWith('-'))[0].className"))
                self.assertTrue(pg.evaluate("parseFloat(getComputedStyle(document.querySelector('[data-ex=\"tax.rental\"] tr.ind1 td')).paddingLeft) > parseFloat(getComputedStyle(document.querySelector('[data-ex=\"tax.rental\"] tr.total td')).paddingLeft)"))
                self.assertIn("Vermietung", pg.inner_text('[data-ex="tax.positions"] tr.sub')); self.assertNotIn("Anlage V", pg.inner_text('[data-ex="tax.positions"]'))
                # ... below it the categories without that name again (each row began with "Vermietung ›")
                subs = pg.eval_on_selector_all('[data-ex="tax.positions"] tr.ind1 td:first-child', "cs => cs.map(c => c.textContent.trim())")
                self.assertIn("Parkweg › Mieteinnahmen", subs); self.assertFalse(any(x.startswith("Vermietung ›") for x in subs), subs)
                got = pg.evaluate("""() => { const e = S.DATA.tax.entities.find(x => x.uuid === S.steuerEnt), J = e.years[S.steuerJahr], P = J.properties_list, loose = t('tax_darlehen_ohne_objekt'), was = J.uncategorized_flag;
                    P[loose] = {kinds: {}, debt_interest: {'Darlehen X': -100}, depreciation: 0, depreciation_source: '', income_sum: 0, deductible_costs: 0, loan_interest: -100, result: -100, share_result: -40};
                    J.uncategorized_flag = {count: 0, amount: 0};
                    try { const h = vSteuer(); return [(h.match(/class="depreciation"/g) || []).length, h.includes(esc(loose)), /class="num zero">0,00</.test(h), /class="num (pos|neg)">0,00</.test(h), h.includes('#transactions?uncategorized')]; }
                    finally { delete P[loose]; J.uncategorized_flag = was; } }""")
                self.assertEqual(got, [1, True, True, False, False])
                # --- the AfA saves itself when its field is left; the figures follow; what is no number is not saved
                dep = lambda: ((store.load("config.json").get("tax") or {}).get("depreciation") or {}).get("Parkweg") or {}
                pg.fill(".depreciation", "41.000,50"); pg.press(".depreciation", "Tab")
                stored(pg, lambda: dep().get("2026") == 41000.5)
                # (the result follows without loading the page again: saved, nothing is typed any more, and the page is drawn from the
                # report built anew -- it stood at 22.700,00 until the page was loaded again)
                total = "(i => [...document.querySelectorAll('[data-ex=\"tax.rental\"] tr.total')].slice(-2)[i].cells[1])"
                until(pg, total + "(0).textContent.trim() === '21.699,50'")          # 104.500 − 8.800 − 33.000 − 41.000,50
                self.assertEqual(pg.evaluate("[%s(1).textContent.trim(), DIRTY.on, lockKeeps()]" % total), ["8.679,80", False, False])          # davon Anteil 40 %
                self.assertEqual(pg.input_value(".depreciation"), "41.000,50")
                # ... no line about unconfirmed accounts came in above the page with it ("Offen" on the overview names them)
                self.assertEqual(pg.evaluate("[(S.DATA.accounts_new || []).length > 0, document.querySelector('#banner').classList.contains('hidden') || !document.querySelector('#banner').textContent.trim()]"), [True, True])
                # the whole surplus written off: the result and the share at 0,00, neither green nor red
                pg.fill(".depreciation", "62700"); pg.press(".depreciation", "Enter")
                until(pg, total + "(0).textContent.trim() === '0,00'")
                self.assertEqual(pg.evaluate("[%s(0).className, %s(1).textContent.trim(), %s(1).className, document.querySelector('.depreciation').value]" % (total, total, total)), ["num zero", "0,00", "num zero", "62.700,00"])
                # typed and put back as it stood: nothing to save, nothing kept
                pg.fill(".depreciation", "1"); self.assertTrue(pg.evaluate("DIRTY.on")); pg.fill(".depreciation", "62.700,00"); pg.press(".depreciation", "Tab")
                until(pg, "!DIRTY.on"); self.assertEqual(dep().get("2026"), 62700)
                pg.fill(".depreciation", "41.000,50"); pg.press(".depreciation", "Tab"); stored(pg, lambda: dep().get("2026") == 41000.5); until(pg, total + "(0).textContent.trim() === '21.699,50'")
                pg.fill(".depreciation", "viel"); pg.press(".depreciation", "Tab"); pg.wait_for_selector(".depreciation.invalid")
                self.assertEqual(dep().get("2026"), 41000.5)
                pg.evaluate("location.hash = '#transactions'"); pg.wait_for_selector("#ums-table"); quiet(pg)          # leaving with it: nothing saved, nothing asked
                self.assertEqual(dep().get("2026"), 41000.5)
                # --- Umsätze: the count without a manual, the search field's hint whole
                hits = pg.inner_text(".ums-hits")
                self.assertRegex(hits, r"^\d+ Treffer von \d+ Umsätzen( · Summe [^?]+)?\s*\?$")          # with the hits' sum (3.18.4)
                self.assertTrue(pg.evaluate("(() => { const q = document.querySelector('#uf-q'); return textW(q.placeholder, parseFloat(getComputedStyle(q).fontSize)) < q.clientWidth - 20; })()"))
                self.assertEqual(pg.inner_text(".uf-filters .seg button"), "Alle"); self.assertEqual(pg.inner_text("#bl-export"), "Belege exportieren")
                # --- Planung: the three forms explain themselves in their "?", an account is named without the area chosen above
                pg.evaluate("location.hash = '#planning'"); pg.wait_for_selector(".pl-acc"); quiet(pg)
                got = pg.evaluate("""(() => { const hs = [...document.querySelectorAll('#main h2')].filter(h => h.nextElementSibling && h.nextElementSibling.matches('[data-ex^="planning."]'));
                    const area = BN() + ' / ', accs = [...document.querySelectorAll('.pl-acc tbody td:first-child')].map(td => td.textContent);
                    return [hs.length, hs.every(h => h.querySelector('.hq')), accs.length > 2 && !accs.some(a => a.startsWith(area)), document.querySelector('.lp').placeholder, document.querySelector('.wb').placeholder,
                      [...document.querySelectorAll('.pl-form .lp, .pl-form .wb, .pl-form .wa')].every(i => (i.getAttribute('aria-label') || '').includes(', '))]; })()""")
                self.assertEqual(got, [3, True, True, "Durchschnitt", "Saldo", True])
                # balances (at the beginning, at the end) are no flows: grey in the plan months too, as in the year's column
                self.assertTrue(pg.evaluate("""(() => { const s = document.createElement('span'); s.style.color = 'var(--muted)'; document.body.appendChild(s); const c = getComputedStyle(s).color; s.remove();
                    const cells = [...document.querySelectorAll('.ptable tr.bal td.plan')]; return cells.length > 4 && cells.every(x => getComputedStyle(x).color === c); })()"""))
                # --- Kategorisieren: a group's sum red as every amount; a level without groups carries no "(0)"
                pg.evaluate("location.hash = '#categories'"); pg.wait_for_selector(".kz-group"); quiet(pg)
                self.assertTrue(pg.evaluate("""(() => { const s = document.createElement('span'); s.style.color = 'var(--neg)'; document.body.appendChild(s); const c = getComputedStyle(s).color; s.remove();
                    return getComputedStyle(document.querySelector('.kz-group .num.neg')).color === c; })()"""))
                lv = pg.eval_on_selector_all(".kz-lvs button", "bs => bs.map(b => b.textContent.trim())")
                self.assertTrue(lv[0].startswith("Alle (")); self.assertFalse(any("(0)" in x for x in lv), lv); self.assertTrue(any(re.search(r"\(\d+\)$", x) for x in lv[1:]), lv)
                # --- Cashflow: the share inside a slice reads on its colour; both parts of the monthly chart in one unit
                pg.evaluate("location.hash = '#cashflow'"); pg.wait_for_selector("#cf-pie .cf-pie-p"); pg.wait_for_selector("#cf-months .cf-tick")
                self.assertEqual(pg.evaluate("[inkOn([192, 57, 43]), inkOn([250, 221, 216]), inkOn([28, 28, 30]), inkOn([255, 255, 255])]"), ["#fff", "#000", "#fff", "#000"])
                self.assertEqual(pg.evaluate("getComputedStyle(document.querySelector('#cf-pie .cf-pie-p')).fill"), "rgb(255, 255, 255)")          # the largest slice: the strong red
                ticks = pg.eval_on_selector_all("#cf-months .cf-tick", "ts => ts.map(x => x.textContent)")
                self.assertTrue(any(re.fullmatch(r"[+\-−]?\d+(,\d)?T", x) for x in ticks), ticks)
                self.assertFalse(any(re.fullmatch(r"[+\-−]?\d{1,3}\.\d{3}", x) for x in ticks), ticks)          # was +5T above and +5.000 below
                # Gesamtcashflow: the amounts of the list in one unit (17,4T stood beside 8.660), the names whole where there is room
                fl = pg.eval_on_selector_all("#cf-flow .cf-fl-l", "gs => gs.map(g => [[...g.querySelectorAll('.cf-fl-t')].map(x => [...x.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('').trim()).join(' ').trim(), [...g.querySelectorAll('.cf-fl-v')].map(x => x.textContent).join('')])")
                self.assertGreater(len(fl), 5); self.assertEqual(len({a.endswith("T") for _, a in fl}), 1, fl)
                self.assertFalse(any("…" in n for n, _ in fl), fl); self.assertIn("Wertpapiere & Geldanlagen", [n for n, _ in fl]); self.assertIn("Mehr Bankguthaben", [n for n, _ in fl])
                # ... each name beside its own band (as tall as the names need: they stood beside a neighbour's band)
                self.assertEqual(pg.evaluate(self.BESIDE), [True, []])
                # the grey of the bank in the monthly chart's lower part: the key at the row "Veränderung Bankguthaben" (explained nowhere)
                self.assertEqual(pg.evaluate("getComputedStyle(document.querySelector('tr[data-tog=\"t:bank\"] .cf-key.bank')).backgroundColor === getComputedStyle(document.querySelector('#cf-months .cf-col.bank')).fill"), True)
                # Liquiditätsbrücke: the parts of its rows (opened as it starts) are named whole, too
                self.assertIn("Wertpapiere & Geldanlagen", pg.eval_on_selector_all("#cf-bridge text", "ts => ts.map(x => x.textContent)"))
                # Übersicht: what is open takes two lines before it is cut, the whole text in its tooltip; the change in a tile reads on its tint
                pg.evaluate("location.hash = '#overview'"); pg.wait_for_selector("#ov-comp .ov-tm-c"); quiet(pg)
                got = pg.evaluate("""(() => { const rgb = c => { const x = document.createElement('canvas').getContext('2d'); x.fillStyle = c; x.fillRect(0, 0, 1, 1); return [...x.getImageData(0, 0, 1, 1).data].slice(0, 3); };
                    const lum = c => { const [r, g, b] = rgb(c).map(v => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
                    const worst = Math.min(...[...document.querySelectorAll('#ov-comp .ov-tm-c.pos, #ov-comp .ov-tm-c.neg')].map(tx => { const a = lum(getComputedStyle(tx).fill), b = lum(getComputedStyle(tx.closest('.ov-tile').querySelector('.ov-tm')).fill); return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05); }));
                    const it = [...document.querySelectorAll('.ov-todo-i')].find(a => a.textContent.includes('Konten')), sp = it.querySelector('span');
                    return [worst >= 4.5, it.title === sp.textContent, getComputedStyle(sp).webkitLineClamp, sp.scrollHeight <= sp.clientHeight + 1]; })()""")
                self.assertEqual(got, [True, True, "2", True])
                # Vermögensstruktur as wide as at a 14" MacBook: names and amounts measured, not guessed by letters -- nothing cut where
                # it fits ("Darlehen Lindenstra…"), no tile with a name and without its amount (Nettovermögen had none)
                got = pg.evaluate("""(() => { const d = document.body.appendChild(document.createElement('div')); d.innerHTML = ovComposition(B(), 323, 242).svg;
                    try { return [[...d.querySelectorAll('.ov-tm-n')].map(x => x.textContent).filter(x => x.includes('…')), [...d.querySelectorAll('.ov-tile')].filter(g => g.querySelector('.ov-tm-n') && !g.querySelector('.ov-tm-v')).map(g => g.querySelector('.ov-tm-n').textContent),
                      [...d.querySelectorAll('.ov-tm-n')].map(x => x.textContent)]; } finally { d.remove(); } })()""")
                self.assertEqual(got[:2], [[], []]); self.assertIn("Darlehen Lindenstraße", got[2]); self.assertIn("Nettovermögen", got[2])
                # --- Bilanz: the large chart in the unit of every other chart (600T, not 600 Tsd.)
                pg.evaluate("location.hash = '#balance'"); pg.wait_for_selector("#bch .bch-y"); quiet(pg)
                ticks = pg.eval_on_selector_all("#bch .bch-y", "ts => ts.map(x => x.textContent)")
                self.assertTrue(any(re.fullmatch(r"-?\d+T", x) for x in ticks), ticks); self.assertFalse(any("Tsd" in x for x in ticks), ticks)
                # --- MoneyMoney-Sync: whether MoneyMoney runs is said once (under Verbindung and in the sidebar), not again under Datenstand
                pg.evaluate("location.hash = '#settings/moneymoney'"); pg.wait_for_selector('[data-ex="settings.moneymoney.sync"] .card'); quiet(pg)
                self.assertEqual(pg.eval_on_selector_all('[data-ex="settings.moneymoney.sync"] .card .l', "ls => ls.map(l => l.textContent.trim())")[:2], ["Banken → MoneyMoney", "MoneyMoney → Kontor"])
                # --- Immobilien: nothing to calculate yet is said, not shown as a dozen zeros
                got = pg.evaluate("[immoResultHtml({figures: {purchase_price: 0, total_investment: 0}, years: [{year: 2026, months: 2, rent: 0}], hints: []}).includes(t('im_noch_nichts')), t('noch_keine_immobilie')]")
                self.assertEqual(got, [True, "Noch kein Objekt angelegt"])
                # --- Auto-Buchungen: the mode has an edge of its own (its ground is the page's in the light mode); Einrichtung: the button says what it does
                pg.evaluate("location.hash = '#bookings'"); pg.wait_for_selector(".mode-chip")
                self.assertNotEqual(pg.evaluate("getComputedStyle(document.querySelector('.mode-chip')).boxShadow"), "none")
                pg.evaluate("location.hash = '#setup'"); pg.wait_for_selector(".setup-list")
                steps = pg.inner_text(".setup-list")
                self.assertNotIn("manuelle Konten", steps); self.assertNotIn("Saldenverlauf", steps); self.assertIn("Offline-Konten", steps)
                self.assertEqual(pg.evaluate("t('einrichtung_abschliessen')"), "Einrichtung abschließen")
                self.assertEqual(errors, [])
                b.close()
        finally:
            self._close(d, app, srv)

    def test_at_the_iphone(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d, store, app, srv = self._open(ALL_NEW)
        url = "http://127.0.0.1:%d/" % srv.server_address[1]
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                errors = []
                ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
                pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto(url); self._sign_in(pg, first=True)
                in_view = """sel => { const w = document.querySelector(sel).closest('.wrap'), r = w.getBoundingClientRect();
                    return [...w.querySelectorAll('tbody tr')].slice(0, 12).every(tr => { const c = tr.querySelector('td.num'); return c && c.getBoundingClientRect().right <= r.right + 1 && c.getBoundingClientRect().left >= r.left; }); }"""
                # scrolled sideways, the first heading stays above its own column (it stood still above the amounts)
                with_head = """sel => { const t = document.querySelector(sel), w = t.closest('.wrap'); w.scrollLeft = 120; const th = t.tHead.rows[0].cells[0], td = t.tBodies[0].rows[0].cells[0];
                    const ok = w.scrollLeft > 50 && Math.abs(th.getBoundingClientRect().left - td.getBoundingClientRect().left) < 1.5; w.scrollLeft = 0; return ok; }"""
                # --- Umsätze: date, name with the account below it and the amount in view
                pg.evaluate("location.hash = '#transactions'"); pg.wait_for_selector("#ums-table tbody tr"); quiet(pg)
                self.assertTrue(pg.evaluate(in_view, "#ums-table")); self.assertTrue(pg.evaluate(with_head, "#ums-table"))
                self.assertEqual(pg.evaluate("[getComputedStyle(document.querySelector('#ums-table td.ums-acc')).display, getComputedStyle(document.querySelector('#ums-table .ums-acc-m')).display]"), ["none", "block"])
                self.assertTrue(pg.evaluate("(() => { const n = document.querySelector('.ums-hits .nw'), q = n.querySelector('.hq'); return !!q && n.getClientRects().length === 1; })()"))          # the "?" with the last word
                # --- Auto-Buchungen: the kind below the account, the amount in view -- in both lists
                pg.evaluate("location.hash = '#bookings'"); pg.wait_for_selector(".bk-made tbody tr"); quiet(pg)
                self.assertTrue(pg.evaluate(in_view, "[data-ex='bookings.list'] .bk-table")); self.assertTrue(pg.evaluate(in_view, ".bk-made .bk-table")); self.assertTrue(pg.evaluate(with_head, ".bk-made .bk-table"))
                self.assertEqual(pg.evaluate("[getComputedStyle(document.querySelector('.bk-table td.bk-art')).display, getComputedStyle(document.querySelector('.bk-table .bk-art-m')).display, getComputedStyle(document.querySelector('.bk-made')).maxHeight]"), ["none", "block", "none"])
                # --- Cashflow: every name of the table whole, with its "?" (the short names left out); Planung: results break as there
                pg.evaluate("location.hash = '#cashflow'"); pg.wait_for_selector(".cf-names tbody td"); quiet(pg)
                got = pg.evaluate("""[[...document.querySelectorAll('.cf-names tbody td')].filter(td => td.scrollWidth > td.clientWidth).map(td => td.textContent.trim()),
                    [...document.querySelectorAll('.cf-names .cf-abbr')].every(a => getComputedStyle(a).display === 'none'), document.querySelectorAll('.cf-names tbody td .hq').length >= 5]""")
                self.assertEqual(got, [[], True, True])
                broken = pg.evaluate(self.BROKEN, ".cf-names tbody td")          # (a broken name went on under the triangle)
                self.assertIn("Veränderung Bankguthaben", " ".join(n for n, _ in broken)); self.assertTrue(all(d <= 1 for _, d in broken), broken)
                # Gesamtcashflow: no share touches the total above the middle; the names whole, on two lines where one is too short
                got = pg.evaluate("""(() => { const box = e => e.getBoundingClientRect(), mids = [...document.querySelectorAll('#cf-flow .cf-fl-mid')].map(box);
                    const hit = [...document.querySelectorAll('#cf-flow .cf-fl-p')].map(box).filter(a => mids.some(b => a.left < b.right + 4 && a.right > b.left - 4 && a.top < b.bottom + 2 && a.bottom > b.top - 2)).length;
                    const svg = box(document.querySelector('#cf-flow svg')), ts = [...document.querySelectorAll('#cf-flow .cf-fl-t')];
                    return [hit, document.querySelectorAll('#cf-flow .cf-fl-p').length > 3, ts.filter(x => x.textContent.includes('…')).map(x => x.textContent), ts.every(x => box(x).left >= svg.left - 1 && box(x).right <= svg.right + 1),
                      [...document.querySelectorAll('#cf-flow .cf-fl-l')].some(g => g.querySelectorAll('.cf-fl-t').length === 3)]; })()""")
                self.assertEqual(got, [0, True, [], True, True])
                self.assertEqual(pg.evaluate(self.BESIDE), [True, []])          # ... each beside its own band (they stood a band too high)
                # Liquiditätsbrücke: a long name on two lines, as the tables break theirs (it was cut: "Wertpapiere & Geld…")
                got = pg.evaluate("[[...document.querySelectorAll('#cf-bridge .cf-br-n')].map(x => x.textContent.trim()), document.querySelectorAll('#cf-bridge .cf-br-n tspan[dy]').length]")
                self.assertIn("Wertpapiere & Geldanlagen", got[0]); self.assertFalse(any("…" in x for x in got[0]), got[0]); self.assertGreater(got[1], 0)
                # the ring's names and the heatmap's (its sum, too) whole
                pg.wait_for_selector("#cf-pie .cf-pie-n")
                got = pg.evaluate("""(() => { const svg = document.querySelector('#cf-pie svg').getBoundingClientRect();
                    return [[...document.querySelectorAll('#cf-pie .cf-pie-n')].filter(x => x.textContent.includes('…') || x.getBoundingClientRect().left < svg.left - 1 || x.getBoundingClientRect().right > svg.right + 1).map(x => x.textContent),
                      [...document.querySelectorAll('.cf-heat-n')].filter(x => x.scrollWidth > x.clientWidth + 1).map(x => x.textContent), [...document.querySelectorAll('.cf-heat-n.tot')].map(x => x.textContent.trim())]; })()""")
                self.assertEqual(got[:2], [[], []]); self.assertTrue(got[2] and all(" " in x for x in got[2]), got)
                # Bilanz: the large chart's amounts short where it is narrow (600T, not 600 Tsd.)
                pg.evaluate("location.hash = '#balance'"); pg.wait_for_selector("#bch .bch-y"); quiet(pg)
                ticks = pg.eval_on_selector_all("#bch .bch-y", "ts => ts.map(x => x.textContent)")
                self.assertTrue(any(x.endswith("T") for x in ticks), ticks); self.assertFalse(any("Tsd" in x for x in ticks), ticks)
                # ... the table's names break as Cashflow's and Planung's do (they were cut, "Verbindlichkeiten…", and the count with them)
                got = pg.evaluate("[...document.querySelectorAll('.bil-tbl tbody td:first-child')].filter(td => td.scrollWidth > td.clientWidth + 1).map(td => td.textContent.trim())")
                self.assertEqual(got, [])
                broken = pg.evaluate(self.BROKEN, ".bil-tbl tbody td:first-child")
                self.assertIn("Verbindlichkeiten (1)", [n for n, _ in broken]); self.assertTrue(all(d <= 1 for _, d in broken), broken)
                # --- Übersicht: an amount or a percentage in a tile is whole or not there
                pg.evaluate("location.hash = '#overview'"); pg.wait_for_selector("#ov-comp .ov-tile"); quiet(pg)
                texts = pg.eval_on_selector_all("#ov-comp .ov-tm-v", "ts => ts.map(x => x.textContent)")
                self.assertTrue(texts); self.assertFalse(any("…" in x for x in texts), texts)
                self.assertTrue(all(re.fullmatch(r"[\d.,]+[TM]? €|[+−±][\d.,]+T? %", x) for x in texts), texts)
                self.assertGreaterEqual(pg.evaluate("document.querySelectorAll('#ov-comp .ov-tm-n').length"), 4)          # the larger entries named (slim strips had no room)
                # ... each of them with its amount -- in a tile too low for a second line at the right of its name
                self.assertEqual(pg.evaluate("[...document.querySelectorAll('#ov-comp .ov-tile')].filter(g => g.querySelector('.ov-tm-n') && !g.querySelector('.ov-tm-v')).map(g => g.querySelector('.ov-tm-n').textContent)"), [])
                # --- Planung: a row's rule behind its tag (a tap shows it, both sides of the table as high again); the forms inside their cards
                pg.evaluate("location.hash = '#planning'"); pg.wait_for_selector(".ptable .edit", state="attached"); quiet(pg)
                row = "tr[data-key='expenses/Wohnen']:not([data-cat])"
                shown = "(() => { const e = document.querySelector(\"%s .edit\"); return !!e && e.getClientRects().length > 0; })()" % row
                self.assertFalse(pg.evaluate(shown))
                h0 = pg.evaluate("document.querySelector(\"%s\").getBoundingClientRect().height" % row)
                pg.click(row + " td > .tag.tipped"); until(pg, shown)
                hs = pg.evaluate("[...document.querySelectorAll(\"%s\")].map(r => Math.round(r.getBoundingClientRect().height))" % row)
                self.assertGreater(hs[0], h0); self.assertEqual(len(set(hs)), 1, hs)          # (names and figures: the same row height)
                pg.click(row + " td > .tag.tipped"); until(pg, "!(%s)" % shown)
                self.assertTrue(pg.evaluate("[...document.querySelectorAll('.cf-names tbody td > .tag.tipped')].every(t => t.getBoundingClientRect().right <= t.parentElement.getBoundingClientRect().right + 1)"))          # the tag whole
                got = pg.evaluate("""['planning.loans', 'planning.appreciation'].map(k => { const w = document.querySelector(`[data-ex="${k}"]`), r = w.getBoundingClientRect();
                    return w.scrollWidth <= w.clientWidth + 1 && [...w.querySelectorAll('input, select, button')].every(e => e.getBoundingClientRect().right <= r.right + 1); })""")
                self.assertEqual(got, [True, True])
                self.assertTrue(pg.evaluate("[...document.querySelectorAll('.ev-row')].every(r => { const n = r.querySelector('.ev-nach').closest('label'); return n.textContent.includes('→'); })"))
                # the names of the plan's rows whole (accounts, positions: they were cut -- "Darlehen Lindenst…" -- with no way to read them)
                got = pg.evaluate("""[[...document.querySelectorAll('.cf-names tbody td')].filter(td => td.scrollWidth > td.clientWidth + 1).map(td => td.textContent.trim().slice(0, 30)),
                    [...document.querySelectorAll('.cf-names tbody td')].some(td => td.textContent.includes('Darlehen Lindenstraße') && td.getBoundingClientRect().height > 40)]""")
                self.assertEqual(got, [[], True])
                broken = pg.evaluate(self.BROKEN, ".cf-names tbody td")
                self.assertTrue(any("Darlehen Lindenstraße" in n for n, _ in broken), broken); self.assertTrue(all(d <= 1 for _, d in broken), broken)
                # Immobilien, an object's page: each of a partner's fields under its own name (they broke apart from a heading row), the
                # chart drawn at the width of its card (its axes stood at 6 px), the first years' table pinned at its year when scrolled
                pg.evaluate("""async () => { const r = await api('/api/properties', {action: 'create', name: 'Lindenstraße 12', area: S.area}); S.CFG = await api('/api/config'); const id = r.property.id;
                    const tpl = (await api('/api/properties/template')).inputs; Object.assign(tpl, {name: 'Lindenstraße 12', purchase_price: 420000, partners: [{name: 'Eigentümer', share_percent: 100, tax_rate_percent: 42}]}); tpl.rent.net_rent_month = 1650;
                    tpl.loans = [{name: 'Darlehen 1', amount: 300000, interest_percent: 3.6, kind: 'annuity', annuity_month: 1500, settlement: 'monthly', deductible: true}];
                    await api('/api/properties', {action: 'calc_save', id, calc: {name: 'Basis', inputs: tpl}}); S.CFG = await api('/api/config'); await loadAll(); location.hash = '#properties/' + id; }""")
                pg.wait_for_selector("#im-result .im-chart svg"); pg.wait_for_selector(".im-years")
                got = pg.evaluate("""(() => { const fs = [...document.querySelectorAll('#im-ges .im-ges-f')], svg = document.querySelector('#im-result .im-chart svg'), w = document.querySelector('.im-years').closest('.wrap');
                    const under = fs.every(f => { const s = f.querySelector('span').getBoundingClientRect(), i = f.querySelector('input').getBoundingClientRect(); return s.height > 0 && s.bottom <= i.top + 1 && Math.abs(s.left - i.left) < 2; });
                    w.scrollLeft = 80; const y = w.querySelector('tbody td'), pinned = w.scrollLeft > 40 && Math.abs(y.getBoundingClientRect().left - w.getBoundingClientRect().left) < 2; w.scrollLeft = 0;
                    return [fs.length, under, Math.abs(+svg.getAttribute('viewBox').split(' ')[2] - svg.getBoundingClientRect().width) < 2, parseFloat(getComputedStyle(svg.querySelector('text')).fontSize) >= 10, pinned]; })()""")
                self.assertEqual(got, [3, True, True, True, True])
                # the first years: the columns add up to the cash flow -- Miete + Kosten + Zinsen + Tilgung + Ausschüttung (the tax stood
                # before it, and Miete − Steuer was 700 € off); whole euros each, so a euro or two apart at most
                got = pg.evaluate("""(() => { const tb = document.querySelector('.im-years'), hs = [...tb.tHead.rows[0].cells].map(c => c.textContent.replace(/\\u00ad/g, '')), ix = n => hs.indexOf(n);
                    const num = s => +s.trim().replace(/\\./g, '').replace(',', '.').replace('−', '-');
                    return [hs.slice(ix('Ergebnis')), [...tb.tBodies[0].rows].map(r => { const v = n => num(r.cells[ix(n)].textContent); return Math.abs(v('Miete') + v('Kosten') + v('Zinsen') + v('Tilgung') + v('Ausschüttung') - v('Cashflow')); })]; })()""")
                self.assertEqual(got[0][:3], ["Ergebnis", "Ausschüttung", "Cashflow"]); self.assertEqual(len(got[1]), 12); self.assertLessEqual(max(got[1]), 2, got[1])
                # --- Kategorisieren: no "?" alone on a line
                pg.evaluate("location.hash = '#categories'"); pg.wait_for_selector(".kz-group"); quiet(pg)
                got = pg.evaluate("""(() => { const seg = document.querySelector('.kz-lvs').getBoundingClientRect(), q = document.querySelector('.kz-lvs-w > .hq').getBoundingClientRect(), n = document.querySelector('[data-ex="categories.open"] .nw');
                    return [q.top < seg.bottom && q.bottom > seg.top, !!n.querySelector('.hq') && n.getClientRects().length === 1]; })()""")
                self.assertEqual(got, [True, True])
                # ... each level on one line, its count a little smaller beside it ("Alle / (1)" took two)
                got = pg.evaluate("[[...document.querySelectorAll('.kz-lvs button')].map(b => Math.round(b.getBoundingClientRect().height)), document.querySelectorAll('.kz-lvs .kz-n').length]")
                self.assertEqual(len(set(got[0])), 1, got); self.assertLess(got[0][0], 26, got); self.assertGreater(got[1], 0)
                # ... and none reaches beyond the bar under its "?" (3.18.1, a night: "Unsicher (1)" did): too little room -- the others
                # as dot and count, the chosen one whole, each name still there for VoiceOver; hundreds open as with a company
                fits = """(() => { const seg = document.querySelector('.kz-lvs'), s = seg.getBoundingClientRect(), q = document.querySelector('.kz-lvs-w > .hq').getBoundingClientRect();
                    const bs = [...seg.querySelectorAll('button')], on = seg.querySelector('button.on .nw');
                    const dots = [...seg.querySelectorAll('.kz-dot')].every(d => { const r = d.getBoundingClientRect(), n = d.closest('.nw').getBoundingClientRect(); return r.width >= 7 && r.left >= n.left - 0.5 && r.right <= n.right + 0.5; });
                    return [bs.every(b => b.getBoundingClientRect().right <= s.right + 0.5) && s.right <= q.left && dots, on.scrollWidth <= on.clientWidth + 1,
                            bs.every(b => b.textContent.replace(/\\s+/g, ' ').trim().length > 3), seg.classList.contains('tight'), document.documentElement.scrollWidth <= innerWidth]; })()"""
                self.assertEqual(pg.evaluate(fits)[:2], [True, True])
                pg.evaluate("""(() => { document.querySelectorAll('.kz-lvs button').forEach((b, i) => { let n = b.querySelector('.kz-n'); if (!n) { n = b.appendChild(document.createElement('span')); n.className = 'kz-n'; }
                    n.textContent = '(' + [1234, 456, 789, 321][i] + ')'; }); kzLevelsFit(document.querySelector('#main')); })()""")
                self.assertEqual(pg.evaluate(fits), [True, True, True, True, True])
                pg.set_viewport_size({"width": 1180, "height": 844}); pg.wait_for_timeout(150)          # turned sideways (an iPad): room for every name again
                self.assertEqual(pg.evaluate(fits)[1:4], [True, True, False])
                pg.set_viewport_size({"width": 390, "height": 844}); pg.wait_for_timeout(150)
                self.assertEqual(pg.evaluate(fits), [True, True, True, True, True])
                for w in (390, 375):                       # each level chosen in turn (the chosen one whole, or "…" where even that is too long)
                    pg.set_viewport_size({"width": w, "height": 844}); pg.wait_for_timeout(150)
                    for i in range(4):
                        pg.evaluate("i => { document.querySelectorAll('.kz-lvs button').forEach((b, k) => b.classList.toggle('on', k === i)); kzLevelsFit(document.querySelector('#main')); }", i)
                        self.assertEqual(pg.evaluate(fits)[0], True, (w, i))
                pg.set_viewport_size({"width": 390, "height": 844})
                # --- Konten & Regeln, Bereiche: a group's name and its note one text (they stood as two columns, "Alpha / GbR"), its box at the first line
                pg.evaluate("location.hash = '#accounts/areas'"); pg.wait_for_selector(".b-konten label.chk"); quiet(pg)
                got = pg.evaluate("""[...document.querySelectorAll('.b-konten label.chk')].filter(l => { const sp = l.querySelectorAll(':scope > span');
                    return sp.length !== 1 || (l.querySelector('.muted') && !sp[0].querySelector('.muted')) || Math.abs(l.querySelector('input').getBoundingClientRect().top - sp[0].getBoundingClientRect().top) > 6; }).map(l => l.textContent.trim())""")
                self.assertEqual(got, [])
                # --- Einstellungen, KI-Assistent: "Laden" and "Löschen" in a row of their own in every model's row (beside a short text,
                # below a long one, they jumped) -- two rows as the page draws them
                got = pg.evaluate("""(() => { const d = document.querySelector('#main').appendChild(document.createElement('div')); d.className = 'as-list';
                    d.innerHTML = ['Klein.', 'Für Macs mit wenig Arbeitsspeicher; bei Zahlen und langen Dokumenten unzuverlässig.'].map(x => `<div class="as-item"><label class="chk"><input type="radio" name="x"><span><b>Modell</b><br><span class="as-m-note">${x}</span></span></label><span class="as-act"><button class="small secondary as-dl">Laden</button></span></div>`).join('');
                    try { return [...d.querySelectorAll('.as-item')].map(it => it.querySelector('.as-act').getBoundingClientRect().top >= it.querySelector('.chk').getBoundingClientRect().bottom - 1); } finally { d.remove(); } })()""")
                self.assertEqual(got, [True, True])
                # --- Hilfe: "Protokoll" in the contents in the text's colour, as the chapters (grey on its surface read as locked)
                pg.evaluate("location.hash = '#help'"); pg.wait_for_selector(".help-toc a.help-toc-x")
                self.assertTrue(pg.evaluate("getComputedStyle(document.querySelector('.help-toc a.help-toc-x')).color === getComputedStyle(document.querySelector('.help-toc a:not(.help-toc-x)')).color"))
                self.assertEqual(errors, [])
                b.close()
        finally:
            self._close(d, app, srv)

    def test_in_english(self):
        """The English pages as found by looking at them before 3.18.0 (the words themselves: test_rules.CatalogTests
        .test_english_as_it_is_written): what was found counted in the right form ("1 of 379 transactions"), "To do" above the
        open items and the expenses without a receipt in one sentence, a month with its year that does not read as a day ("Oct
        ’26"), per cent set close, the sidebar's entries on one line, "(suggested)" whole in the accounts' menus, the changes
        said to be German. At the iPhone a long title gets shorter by its own text -- the Alpha mark and the "?" stay whole."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d, store, app, srv = self._open(ALL_NEW)
        url = "http://127.0.0.1:%d/" % srv.server_address[1]
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                errors = []
                pg = b.new_page(viewport={"width": 1440, "height": 900}); pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto(url); pg.wait_for_selector("#login:not(.hidden)")
                with pg.expect_navigation(): pg.select_option("#lang-sel", "en")
                pg.wait_for_selector("#login:not(.hidden)"); self._sign_in(pg, first=True)
                stored(pg, lambda: store.load("config.json")["ui"].get("language") == "en")
                self.assertEqual(pg.evaluate("[LANG, ML('2026-10'), ML('2025-03'), PCT, ELL]"), ["en", "Oct ’26", "Mar ’25", "%", "…"])
                # --- Übersicht
                pg.evaluate("location.hash = '#overview'"); pg.wait_for_selector(".ov-todo"); quiet(pg)
                self.assertEqual(pg.inner_text(".ov-todo .ov-head b"), "To do")
                self.assertRegex(pg.inner_text(".ov-todo"), r"\b\d+ expenses? in \d{4} without a receipt\b")
                main = pg.inner_text("#main")
                self.assertIn("Oct ’26", main); self.assertIsNone(re.search(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d\d\b", main)); self.assertIsNone(re.search(r"\d %", main))
                # --- Umsätze: all found, then one; the sidebar's entries each on one line
                pg.evaluate("location.hash = '#transactions'"); pg.wait_for_selector("#ums-table tbody tr"); quiet(pg)
                self.assertRegex(pg.inner_text(".ums-hits"), r"^([\d,]+) of \1 transactions( · Total [^?]+)?\s*\?$")          # with the hits' sum (3.18.4)
                pg.fill("#uf-q", '"38.000,00"'); until(pg, "UMS.hits === 1 && /^1 of /.test(document.querySelector('.ums-hits').textContent)")          # in quotes: the words of a text (3.18.4: with decimals alone, the amount)
                self.assertRegex(pg.inner_text(".ums-hits"), r"^1 of [\d,]+ transactions( · Total [^?]+)?\s*\?$")
                hs = pg.evaluate("[...document.querySelectorAll('#nav a')].filter(a => a.getClientRects().length).map(a => Math.round(a.getBoundingClientRect().height))")
                self.assertEqual(len(set(hs)), 1, hs); self.assertEqual(pg.inner_text("#nav a[href='#transactions'] span"), "Transactions")
                self.assertEqual(pg.evaluate("document.querySelector('#page-title .pt').textContent"), "Transactions & receipts")
                # --- Konten: what Kontor suggests reads whole in its menu
                pg.evaluate("location.hash = '#accounts'"); pg.wait_for_selector(".k-verlauf"); quiet(pg)
                cut = pg.evaluate("""[...document.querySelectorAll('.k-verlauf, .k-rolle')].filter(s => { const cs = getComputedStyle(s), c = document.createElement('canvas').getContext('2d');
                    c.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`; return c.measureText(s.options[s.selectedIndex].text).width + parseFloat(cs.paddingLeft) + parseFloat(cs.paddingRight) + 22 > s.clientWidth; })
                    .map(s => s.options[s.selectedIndex].text)""")          # (22: the menu's arrow)
                self.assertEqual(cut, [])
                self.assertIn("Transactions (suggested)", pg.eval_on_selector_all(".k-verlauf", "ss => ss.map(s => s.options[s.selectedIndex].text)"))
                # --- Kategorisieren: the form after the total; Updates: the list of changes is German
                pg.evaluate("location.hash = '#categories'"); pg.wait_for_selector(".kz-prog"); quiet(pg)
                self.assertRegex(pg.inner_text(".kz-prog > span:nth-child(2)"), r"^[\d,]+ of [\d,]+ transactions? categorised · \d+% of the amount$")
                self.assertEqual(pg.evaluate("tn('kz_sicher', 1, F0(1), F0(0), 0)"), "0 of 1 transaction categorised · 0% of the amount")
                pg.evaluate("location.hash = '#settings/updates'"); pg.wait_for_selector("[data-ex='settings.updates.changes'] h2"); quiet(pg)
                self.assertTrue(pg.inner_text("[data-ex='settings.updates.changes'] h2").startswith("Changes by major version (in German)"))
                # --- iPhone: the title's text shortened, the mark and the "?" whole
                ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
                ctx.add_init_script("try { localStorage.setItem('kontor.lang', 'en'); } catch (e) {}")
                ph = ctx.new_page(); ph.on("pageerror", lambda e: errors.append(str(e)))
                ph.goto(url); self._sign_in(ph)
                ph.evaluate("location.hash = '#transactions'"); ph.wait_for_selector("#ums-table tbody tr"); quiet(ph)
                got = ph.evaluate("""(() => { const h = document.querySelector('#page-title'), r = h.getBoundingClientRect(), pt = h.querySelector('.pt'), whole = el => el.scrollWidth <= el.clientWidth + 1 && el.getBoundingClientRect().right <= r.right + 0.5;
                    pt.textContent += ' – a name longer than the bar';          // (with the assistant's button beside it, the English title is cut as it is)
                    return [LANG, pt.scrollWidth > pt.clientWidth, getComputedStyle(pt).textOverflow, whole(h.querySelector('.alpha-tag')), whole(h.querySelector('.page-hq'))]; })()""")
                self.assertEqual(got, ["en", True, "ellipsis", True, True])
                self.assertEqual(errors, [])
                b.close()
        finally:
            self._close(d, app, srv)


class CategorizePeriodBrowserTest(unittest.TestCase):
    """Kategorisieren in the browser: the number beside it in the sidebar counts the open transactions of the areas and the period
    chosen there -- the same as the tab and the overview; the year buttons fill from and to, a day typed in is taken as well, each
    saved at once and kept; the first day after the last is refused and changes nothing."""

    def test_period_and_sidebar_count(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-kz-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege"))); store.save("state.json", dict(ALL_NEW))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        cfg = lambda: (store.load("config.json").get("assign_from"), store.load("config.json").get("assign_to"))
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                errors = []
                pg = b.new_page(viewport={"width": 1440, "height": 900}); pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto("http://127.0.0.1:%d/" % port)
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn")
                wait_shell(pg)
                pg.evaluate("location.hash = '#categories'"); pg.wait_for_selector("#kz-seg")
                y = pg.evaluate("new Date().getFullYear()")
                badge = lambda: pg.evaluate("(document.querySelector('#nav a[href=\"#categories\"] .nbadge') || {}).textContent || ''")
                shown = lambda: pg.evaluate("((S.DATA.categories || {}).total || {}).without || 0")
                tab = lambda: pg.inner_text("#main .tabs button[data-next='#categories']")
                # not chosen yet: the running year (of the service), the same number in the sidebar, the tab and the overview's list
                self.assertEqual(cfg(), (None, ""))
                self.assertEqual((pg.input_value("#kz-von"), pg.input_value("#kz-bis")), ("%d-01-01" % TODAY.year, "%d-12-31" % TODAY.year))
                if y == TODAY.year:
                    self.assertEqual(pg.eval_on_selector_all("#kz-seg button.on", "bs => bs.map(b => b.dataset.y)"), [str(y)])
                n0 = shown()
                self.assertTrue(n0); self.assertEqual(badge(), str(n0) if n0 < 100 else "99+"); self.assertIn("(%d)" % n0, tab())
                self.assertIn("ohne Kategorie", pg.get_attribute("#nav a[href='#categories'] .nbadge", "title"))
                self.assertTrue(pg.evaluate("openItems(B()).then(it => it.some(i => i[2] === '#categories' && i[1].startsWith('%d ')))" % n0))
                # all: more, everywhere at once; kept in the settings
                pg.click("#kz-seg button[data-y='']")
                until(pg, "document.querySelector('#kz-seg button[data-y=\"\"]').classList.contains('on')")
                self.assertEqual(cfg(), ("", ""))
                n1 = shown()
                self.assertGreater(n1, n0); self.assertEqual(badge(), str(n1) if n1 < 100 else "99+"); self.assertIn("(%d)" % n1, tab())
                # the running year and the year before: their buttons fill from and to, both
                pg.click("#kz-seg button[data-y='%d']" % y)
                until(pg, "document.querySelector('#kz-seg button[data-y=\"%d\"]').classList.contains('on')" % y)
                self.assertEqual(cfg(), ("%d-01-01" % y, "%d-12-31" % y))
                pg.click("#kz-seg button[data-y='%d']" % (y - 1))
                until(pg, "document.querySelector('#kz-seg button[data-y=\"%d\"]').classList.contains('on')" % (y - 1))
                self.assertEqual(cfg(), ("%d-01-01" % (y - 1), "%d-12-31" % (y - 1)))
                self.assertEqual((pg.input_value("#kz-von"), pg.input_value("#kz-bis")), ("%d-01-01" % (y - 1), "%d-12-31" % (y - 1)))
                self.assertEqual(badge(), (str(shown()) if shown() < 100 else "99+") if shown() else "")
                # a day typed in: taken, the end stays; no button highlighted
                pg.fill("#kz-von", "%d-03-01" % (y - 1))
                until(pg, "document.querySelector('#kz-von') && document.querySelector('#kz-von').value === '%d-03-01' && !document.querySelector('#kz-seg button.on')" % (y - 1))
                self.assertEqual(cfg(), ("%d-03-01" % (y - 1), "%d-12-31" % (y - 1)))
                # the first day after the last: refused, nothing changed
                pg.fill("#kz-von", "%d-01-01" % y)
                until(pg, "!!document.querySelector('#toast') && document.querySelector('#toast').textContent.includes('nach dem letzten')")
                self.assertEqual(cfg(), ("%d-03-01" % (y - 1), "%d-12-31" % (y - 1)))
                self.assertEqual(errors, [])
                b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.stop.set()
            shutil.rmtree(d, ignore_errors=True)


class SafariTablesTest(unittest.TestCase):
    """WebKit (Safari's engine, where installed -- GitHub Actions): the cash flow's pinned names and its figures meet row by
    row, on every row, also with everything open and scrolled sideways; the balance sheet's year view has no year marks."""

    def test_rows_meet(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-wk-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege")))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                try:
                    b = p.webkit.launch()
                except Exception:
                    self.skipTest("WebKit nicht installiert")
                for scale in (1, 2):
                    pg = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=scale)
                    pg.goto("http://127.0.0.1:%d/" % port)
                    if pg.query_selector("#login-pw2:not(.hidden)") and pg.is_visible("#login-pw2"):
                        pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort")
                    else:
                        pg.fill("#login-pw", "sehr-geheimes-passwort")
                    pg.click("#login-btn"); wait_shell(pg)
                    pg.evaluate("location.hash = '#cashflow'"); pg.wait_for_selector("table.cf-names")
                    pg.click("#cf-ebene button[data-e='3']"); pg.wait_for_selector("tr.det"); pg.wait_for_timeout(500)
                    measure = """() => { const a = document.querySelector('.cf-pair > table:not(.cf-names)'), n = document.querySelector('.cf-pair > .cf-names');
                        return [...a.rows].map((r, i) => { const x = r.getBoundingClientRect(), y = n.rows[i].getBoundingClientRect(); return [i, +(x.top - y.top).toFixed(2), +(x.bottom - y.bottom).toFixed(2)]; })
                          .filter(e => Math.abs(e[1]) > 0.25 || Math.abs(e[2]) > 0.25); }"""
                    self.assertEqual(pg.evaluate(measure), [], "scale %d" % scale)
                    pg.evaluate("document.querySelector('.cf-pair').parentElement.scrollLeft = 200; window.scrollBy(0, 333)"); pg.wait_for_timeout(300)
                    self.assertEqual(pg.evaluate(measure), [], "scale %d, scrolled" % scale)
                    self.assertTrue(pg.evaluate("[...document.querySelectorAll('.cf-pair > .cf-names tbody td')].every(c => { const s = getComputedStyle(c); return s.backgroundClip === 'padding-box' && s.borderBottomColor === 'rgba(0, 0, 0, 0)'; })"))
                    # the balance sheet in years: no column marked as a year (nothing else to tell it from)
                    pg.evaluate("location.hash = '#balance'"); pg.wait_for_selector("tr.pos")
                    pg.click("#modus-seg button[data-m='years']"); pg.wait_for_timeout(300)
                    self.assertIsNone(pg.query_selector("#main td.year, #main th.year"))
                    pg.click("#modus-seg button[data-m='months']"); pg.wait_for_timeout(200)
                    pg.close()
                b.close()
        finally:
            srv.shutdown(); srv.server_close()
            shutil.rmtree(d, ignore_errors=True)



class PageSwapObserversTest(unittest.TestCase):
    """A page swapped while the browser delivers sizes: no "ResizeObserver loop completed with undelivered notifications". WebKit
    runs what a finished request resolved inside the first observer's callback of a frame -- the page drawn then took away the
    parts the old page's charts observed, and they were reported as a loop (three click paths of one night, 3.17.105: balance or
    cash flow, then another page). Here the same, made to happen every time: the help's text arrives inside an observer's
    callback; in Chromium and in WebKit."""

    SWAP = """async () => {
      const errs = []; addEventListener('error', e => errs.push(e.message));
      const html = await vHilfe(), orig = vHilfe; let open; const gate = new Promise(r => { open = r; });
      window.vHilfe = () => gate.then(() => html);
      history.replaceState(null, '', '#help'); route();
      await new Promise(r => requestAnimationFrame(r));
      const ro = new ResizeObserver(() => { ro.disconnect(); open(); }); ro.observe(document.querySelector('.topbar'));
      await new Promise(r => setTimeout(r, 400)); window.vHilfe = orig;
      return [errs, S.tab, !!BCH.ro || !!LC.ro || !!CF.ro];
    }"""

    def test_swap_inside_an_observer(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-ro-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege")))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                engines = 0
                for eng in ("chromium", "webkit"):
                    try:
                        b = getattr(p, eng).launch()
                    except Exception:
                        continue                   # Safari's engine not installed here
                    engines += 1
                    pg = b.new_page(viewport={"width": 1440, "height": 900})
                    errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
                    pg.goto("http://127.0.0.1:%d/" % port)
                    if pg.is_visible("#login-pw2"):
                        pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort")
                    else:
                        pg.fill("#login-pw", "sehr-geheimes-passwort")
                    pg.click("#login-btn"); wait_shell(pg)
                    for page, sel in (("#balance", "#bch-plot"), ("#cashflow", ".cf-charts")):
                        pg.evaluate("location.hash = '%s'" % page); pg.wait_for_selector(sel, state="attached"); pg.wait_for_timeout(300)
                        self.assertTrue(pg.evaluate("!!BCH.ro || !!CF.ro"), page)          # the page's charts are observed
                        self.assertEqual(pg.evaluate(self.SWAP), [[], "help", False], "%s, %s" % (eng, page))
                    self.assertEqual(errors, [], eng)
                    b.close()
                self.assertGreater(engines, 0)
        finally:
            srv.shutdown(); srv.server_close()
            shutil.rmtree(d, ignore_errors=True)

class SettingsMarkTest(unittest.TestCase):
    """What waits in the settings is marked on its tab too, not only beside "Einstellungen": an update waiting for approval
    (!) on "Updates", a plain update (dot) there as well; a click on the mark beside "Einstellungen" leads straight to that tab.
    On the iPhone the row of tabs shows the open tab (it was cut off to the right). Without an update: no mark anywhere."""

    def test_marks(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-mark-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege")))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        app.do_run(False, True)
        asks = {"current": "1.0.0", "newer": True, "available": "9.9.9", "error": None, "notes": "", "date": "", "source": "main",
                "review": {"digest": "x", "findings": [{"kind": "call", "level": "review", "file": "x.py", "topic": "way_program:x.py", "what": "x", "new": False}]}}
        app.update_info = asks
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        mark = "(k => { const b = document.querySelector(`#main .tabs button[data-next=\"#settings/${k}\"] .tbadge`); return b ? [b.className, b.textContent, !!b.title] : null; })"
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                for dev in ("mac", "iphone"):
                    pg = b.new_page(**({"viewport": {"width": 1440, "height": 900}} if dev == "mac" else {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True}))
                    errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
                    pg.goto("http://127.0.0.1:%d/" % port)
                    if pg.is_visible("#login-pw2"):
                        pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort")
                    else:
                        pg.fill("#login-pw", "sehr-geheimes-passwort")
                    pg.click("#login-btn"); wait_shell(pg)
                    until(pg, "!!document.querySelector('#nav a[href=\"#settings\"] .nbadge[data-go]')")
                    self.assertEqual(pg.evaluate("(() => { const d = document.querySelector('#nav a[href=\"#settings\"] .nbadge'); return [d.textContent, d.dataset.go]; })()"), ["!", "#settings/updates"])
                    pg.evaluate("location.hash = '#settings'"); pg.wait_for_selector("#main .tabs")
                    self.assertEqual(pg.evaluate(mark + "('updates')"), ["tbadge n", "!", True], dev)
                    self.assertIsNone(pg.evaluate(mark + "('moneymoney')"))
                    if dev == "iphone":
                        pg.click("#menu-btn"); pg.wait_for_timeout(400)
                    pg.click("#nav a[href=\"#settings\"] .nbadge")                     # the mark beside "Einstellungen": to its tab
                    until(pg, "location.hash === '#settings/updates' && !!document.querySelector('#main .tabs button.on[data-next=\"#settings/updates\"]')")
                    pg.wait_for_timeout(200)
                    seen = pg.evaluate("""(() => { const box = document.querySelector('#main .tabs'), on = box.querySelector('button.on'), a = box.getBoundingClientRect(), r = on.getBoundingClientRect();
                        return r.left >= a.left - 1 && r.right <= a.right + 1; })()""")
                    self.assertTrue(seen, dev)                                             # the open tab in view (on the iPhone: scrolled to)
                    ends = pg.evaluate("""(() => { const box = document.querySelector('#main .tabs'), m = getComputedStyle(box).webkitMaskImage || getComputedStyle(box).maskImage;
                        return {wide: box.scrollWidth > box.clientWidth + 1, l: box.classList.contains('more-l'), r: box.classList.contains('more-r'), left: box.scrollLeft > 1,
                                right: box.scrollLeft + box.clientWidth < box.scrollWidth - 1, mask: !!m && m !== 'none'}; })()""")
                    self.assertEqual((ends["l"], ends["r"]), (ends["left"], ends["right"]), dev)          # the bar fades out exactly where tabs follow
                    self.assertEqual(ends["mask"], ends["wide"], dev)                                   # (the Mac: all tabs fit, nothing fades)
                    if dev == "iphone":
                        self.assertTrue(ends["wide"] and (ends["l"] or ends["r"]), ends)
                        pg.evaluate("document.querySelector('#main .tabs').scrollLeft = 0"); until(pg, "!document.querySelector('#main .tabs').classList.contains('more-l') && document.querySelector('#main .tabs').classList.contains('more-r')")
                        # Sichern: a folder's path without a space breaks -- the page stays as wide as the screen
                        pg.evaluate("location.hash = '#settings/backup'"); pg.wait_for_selector("#main .kv")
                        pg.evaluate("document.querySelector('#main .kv div:nth-child(2)').textContent = '/Users/x/' + 'EinSehrLangerOrdnernameOhneLeerzeichen'.repeat(6)")
                        self.assertLessEqual(pg.evaluate("document.documentElement.scrollWidth"), pg.evaluate("window.innerWidth"), dev)
                        self.assertLessEqual(pg.evaluate("Math.ceil(document.querySelector('#main .kv').getBoundingClientRect().right)"), pg.evaluate("window.innerWidth"), dev)
                        pg.evaluate("location.hash = '#settings/updates'"); until(pg, "!!document.querySelector('#main .tabs button.on[data-next=\"#settings/updates\"]')")
                    self.assertFalse(pg.evaluate("document.querySelector('.side').classList.contains('open')"), dev)
                    # a plain update: a dot; none: no mark
                    app.update_info = dict(asks, review={"digest": "x", "findings": []})
                    pg.evaluate("(async () => { S.STATUS = await api('/api/status'); statusMini(); })()"); pg.wait_for_timeout(300)
                    self.assertEqual(pg.evaluate(mark + "('updates')"), ["tbadge", "", True], dev)
                    app.update_info = None
                    pg.evaluate("(async () => { S.STATUS = await api('/api/status'); statusMini(); })()"); pg.wait_for_timeout(300)
                    self.assertIsNone(pg.evaluate(mark + "('updates')"), dev)
                    self.assertIsNone(pg.query_selector("#nav a[href=\"#settings\"] .nbadge"))
                    app.update_info = asks
                    self.assertEqual(errors, [], dev)
                    pg.close()
                b.close()
        finally:
            srv.shutdown(); srv.server_close()
            shutil.rmtree(d, ignore_errors=True)


class SafariAfterTheBodyTest(unittest.TestCase):
    """WebKit (Safari's engine) runs what waits for the body of a response (json, text) not at once but where it next runs
    waiting work -- that can be between two ResizeObservers it delivers in a frame (Chromium: never). Whatever changes the page
    there changes sizes while the browser still delivers them, and it reports "ResizeObserver loop completed with undelivered
    notifications" (three of a night's click paths; 3.17.105 defused the page swap: PageSwapObserversTest; 3.17.107 the cause).
    What reads a body goes on in a task of its own (bodyOf; api after decrypting too) -- measured with api itself, beside a
    body read straight away (there, in WebKit, a few percent of the continuations run inside the delivery)."""

    def test_every_body_read_goes_on_in_a_task(self):
        src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "app.js"), encoding="utf-8").read()
        helper = re.search(r"\nasync function bodyOf\(src, how\) \{[^\n]*\n", src)
        self.assertIsNotNone(helper, "bodyOf")
        self.assertIn("await inTask()", helper.group(0))
        rest = src.replace(helper.group(0), "\n")
        found = [(rest.count("\n", 0, m.start()) + 1, rest[max(0, m.start() - 40):m.end()].strip())
                 for m in re.finditer(r"\.(json|text|arrayBuffer|blob|formData)\(\)", rest)]
        self.assertEqual(found, [], "a body read without bodyOf")
        self.assertIsNone(re.search(r"getReader\(\)", src), "a stream read: its parts go on in a task too")
        api = src[src.index("\nasync function api("):]
        api = api[:api.index("\n}\n")]
        self.assertIn("data = await offOpen(await bodyOf(r, 'arrayBuffer')); } catch (e) { data = {}; unread = true; }\n    await inTask();", api)          # (an error only after it)
        self.assertIn("data = await bodyOf(r, 'json');", api)

    def test_never_between_resize_observers(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-wk-body-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege")))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        # two observers made one after the other are delivered one after the other: what runs while the first has said "in"
        # and the second not yet "out" runs inside the delivery. Both elements change together from a timer, and a third
        # observer takes a new element each time -- that makes the browser deliver sizes (headless WebKit draws no frame for a
        # mere change of style); no frame callback, no animation (they would run what waits before the observers)
        probe = """async viaApi => {
            const box = () => { const x = document.createElement('div'); x.style.cssText = 'position:fixed;left:0;bottom:0;width:100px;height:4px;background:#888;z-index:99;pointer-events:none'; document.body.appendChild(x); return x; };
            const a = box(), b = box(); let inside = false, hits = 0, n = 0, frames = 0, w = 100, fresh = null;
            const ra = new ResizeObserver(() => { inside = true; }), rb = new ResizeObserver(() => { inside = false; frames++; }), rc = new ResizeObserver(() => {});
            ra.observe(a); rb.observe(b);
            const grow = setInterval(() => { w = 100 + (w - 99) % 100; a.style.width = b.style.width = w + 'px'; if (fresh) { rc.unobserve(fresh); fresh.remove(); } fresh = box(); rc.observe(fresh); }, 3);
            const read = viaApi ? () => api('/api/help?lang=de') : () => fetch('/api/help?lang=de', {credentials: 'same-origin'}).then(r => r.json());          // a long answer: it arrives in parts
            const one = async () => { try { await read(); } catch (e) {} n++; if (inside) hits++; };
            const jobs = [], end = Date.now() + 4000;
            while (Date.now() < end) { jobs.push(one(), one(), one()); await new Promise(r => setTimeout(r, 8)); }
            await Promise.allSettled(jobs); clearInterval(grow); [ra, rb, rc].forEach(o => o.disconnect()); [a, b, fresh].forEach(x => x && x.remove());
            return {hits, n, frames};
        }"""
        try:
            with sync_playwright() as p:
                try:
                    b = p.webkit.launch()
                except Exception:
                    self.skipTest("WebKit nicht installiert")
                pg = b.new_page(viewport={"width": 1440, "height": 900})
                errors = []
                pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto("http://127.0.0.1:%d/" % port)
                if pg.query_selector("#login-pw2:not(.hidden)") and pg.is_visible("#login-pw2"):
                    pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort")
                else:
                    pg.fill("#login-pw", "sehr-geheimes-passwort")
                pg.click("#login-btn"); wait_shell(pg)
                pg.evaluate("location.hash = '#settings'"); pg.wait_for_timeout(800)
                straight = pg.evaluate(probe, False)          # (WebKit fixed one day: no hits here either -- that fails nothing)
                got = pg.evaluate(probe, True)
                self.assertGreater(got["frames"], 30, got)          # the browser delivered sizes all along
                self.assertGreater(got["n"], 200, got)
                self.assertEqual(got["hits"], 0, "%r -- a body read straight away: %r" % (got, straight))
                self.assertEqual(errors, [])
                b.close()
        finally:
            srv.shutdown(); srv.server_close()
            shutil.rmtree(d, ignore_errors=True)


class BrowserWizardTest(unittest.TestCase):
    """Leere Installation: Einrichtungsassistent, Bereiche speichern, Paket laden, Bericht erstellen."""

    def test_sprache_umschalten(self):
        """Sprache auf der Anmeldeseite waehlen (vor der Einrichtung), danach Oberflaeche und Einstellung auf Englisch; zurueck auf Deutsch."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-lang-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege")))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 860})
                errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto("http://127.0.0.1:%d/" % port); pg.wait_for_selector("#login:not(.hidden)")
                self.assertEqual(pg.inner_text("#login-btn"), "Passwort festlegen")
                with pg.expect_navigation(): pg.select_option("#lang-sel", "en")
                pg.wait_for_selector("#login:not(.hidden)")
                self.assertEqual(pg.inner_text("#login-btn"), "Set password")
                self.assertEqual(pg.get_attribute("#login-pw2", "placeholder"), "Repeat password")
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn")
                wait_shell(pg); pg.wait_for_timeout(500)
                self.assertIn("Overview", pg.inner_text("#nav")); self.assertEqual(pg.evaluate("document.documentElement.lang"), "en")
                self.assertEqual(store.load("config.json")["ui"]["language"], "en")
                pg.goto("http://127.0.0.1:%d/#setup" % port); pg.wait_for_selector(".setup-list")
                self.assertIn("Historical balances", pg.inner_text(".setup-list"))
                with pg.expect_navigation(): pg.select_option("#w-lang", "de")
                wait_shell(pg); pg.wait_for_timeout(500)
                self.assertIn("Übersicht", pg.inner_text("#nav")); self.assertEqual(store.load("config.json")["ui"]["language"], "de")
                self.assertEqual(errors, [])
                b.close()
        finally:
            srv.shutdown(); srv.server_close(); shutil.rmtree(d, ignore_errors=True)

    def test_wizard_and_package(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        d = tempfile.mkdtemp(prefix="kontor-wiz-")
        store = new_store(d)
        store.save("config.json", {"updates": {"check_mode": "aus"}, "schedule": {"automatic": False}, "receipts": {"folder": os.path.join(d, "Belege")}})
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        pkg_path = os.path.join(d, "test.kontor.json")
        led = Ledger(accounts_from_export(MockBridge.state["accounts"]), tx_from_export(MockBridge.state["txs"]))
        pkg = core.export_package(core.merged_config(config_for_test()), "Testpaket", strip_uuids=True, ledger=led)
        pkg["config"]["loans"][0]["loan_account"] = "Darlehen Fremd"       # muss zugeordnet werden
        with open(pkg_path, "w", encoding="utf-8") as f:
            json.dump(pkg, f, ensure_ascii=False)
        shots = os.environ.get("KONTOR_SHOTS")
        try:
            with sync_playwright() as p:
                b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2 if shots else 1)
                errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
                reqs = []; pg.on("request", lambda r: reqs.append(r.url))
                pg.goto("http://127.0.0.1:%d/" % port)
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn")
                wait_shell(pg); pg.wait_for_selector(".setup-list")                            # the very first start: straight into the setup
                self.assertEqual(pg.evaluate("location.hash"), "#setup")
                self.assertEqual(pg.query_selector(".srow .n").inner_text().strip(), "1")      # geordnete Liste, Schritt 1 offen
                self.assertIn("App und Design", pg.query_selector(".srow").inner_text())     # step 1: Kontor as an app, its look
                if shots: pg.screenshot(path=os.path.join(shots, "ui_einrichtung_leer.png"), full_page=True)
                pg.click(".srow a[href='#settings/moneymoney'] button"); pg.wait_for_selector(".steps")
                self.assertIn("Wofür", pg.evaluate("document.querySelector('.steps .hq').dataset.tip"))      # Erklaerung im Hilfe-Symbol
                self.assertNotIn("Wofür", pg.query_selector("#main").inner_text())                            # nicht doppelt im Text
                pg.click("#w-check")
                self.assertTrue(pg.evaluate("document.querySelector('#w-check').disabled || document.querySelector('#w-check').classList.contains('busy') || !!document.querySelector('#w-findings .ok')"))
                pg.wait_for_selector("#w-findings .ok")
                self.assertIn("Konten gelesen", pg.query_selector("#w-findings").inner_text())
                self.assertNotIn("Belegordner", pg.query_selector("#w-findings").inner_text())
                self.assertNotIn("Keine Bereiche", pg.query_selector("#w-findings").inner_text())
                self.assertTrue(pg.query_selector(".setup-nav a.next[href='#accounts/areas']"))           # the setup's way on: one slim line
                self.assertTrue(pg.evaluate("(() => { const n = document.querySelector('.setup-nav'), h = document.querySelector('#main h2'); return n.classList.contains('below') && !!(h.compareDocumentPosition(n) & Node.DOCUMENT_POSITION_FOLLOWING) && !document.querySelector('details.conn-fold'); })()"))   # below the open connection, not on top
                self.assertTrue(pg.is_visible(".steps"))                                                   # just checked: the connection stays in view
                # step 1 is checked every few seconds only while the connection is not there yet: connected, MoneyMoney is left alone
                n0 = len([r for r in reqs if "/api/status?fresh=1" in r]); pg.wait_for_timeout(3500)
                self.assertEqual(len([r for r in reqs if "/api/status?fresh=1" in r]), n0)
                if shots: pg.screenshot(path=os.path.join(shots, "ui_einrichtung_verbindung.png"), full_page=True)
                # Tooltip bleibt im Fenster (auch ganz oben)
                pg.evaluate("window.scrollTo(0, 0)")              # (clicking the button may have scrolled the short page: the symbol then sits under the title)
                pg.hover(".steps .hq"); pg.wait_for_selector(".tip")
                box = pg.evaluate("(() => { const r = document.querySelector('.tip').getBoundingClientRect(); return [r.top, r.left, r.right, window.innerWidth]; })()")
                self.assertGreaterEqual(box[0], 0); self.assertGreaterEqual(box[1], 0); self.assertLessEqual(box[2], box[3])
                pg.click(".setup-nav a.next"); pg.wait_for_selector("#save-bereiche")
                self.assertEqual(len(pg.query_selector_all("#bereiche .item")), 3)          # Vorschlag: jede Gruppe der obersten Ebene
                names = lambda: pg.evaluate("[...document.querySelectorAll('#bereiche .item .b-name')].map(i => i.value)")
                self.assertEqual(names()[0], "Privat")                                       # Hauptbereich zuerst
                self.assertTrue(pg.is_disabled("#bereiche .item:first-child .b-mv[data-d='-1']")); self.assertTrue(pg.is_disabled("#bereiche .item:last-child .b-mv[data-d='1']"))
                pg.click("#bereiche .item:nth-child(2) .b-mv[data-d='-1']"); self.assertEqual(names()[:2], ["Alpha GbR", "Privat"])
                self.assertTrue(pg.is_disabled("#bereiche .item:first-child .b-mv[data-d='-1']"))
                pg.click("#bereiche .item:first-child .b-mv[data-d='1']"); self.assertEqual(names()[:2], ["Privat", "Alpha GbR"])
                # Vorbelegung: Privat = Hauptbereich und privat, GbRs = Gesellschaft; Konten unter gewaehlter Gruppe sind enthalten
                items = {pg.evaluate("i => i.querySelector('.b-name').value", it): it for it in pg.query_selector_all("#bereiche .item")}
                self.assertTrue(items["Privat"].query_selector(".b-haupt").is_checked()); self.assertEqual(items["Privat"].query_selector(".b-art").input_value(), "private")
                self.assertEqual(items["Alpha GbR"].query_selector(".b-art").input_value(), "company"); self.assertFalse(items["Alpha GbR"].query_selector(".b-haupt").is_checked())
                alpha = items["Alpha GbR"]
                self.assertTrue(alpha.query_selector(".b-k[value^='%s']" % F.uid("ga.kk")).is_disabled())     # unter der Gruppe: enthalten, gesperrt
                alpha.query_selector(".b-anteil").fill("40")
                beta = items["Beta GbR"]
                beta.query_selector(".b-k[value^='%s']" % F.uid("gb")).click(); pg.wait_for_timeout(100)      # Gruppe abwaehlen -> Konten frei
                self.assertFalse(beta.query_selector(".b-k[value^='%s']" % F.uid("gb.kk")).is_disabled()); self.assertFalse(beta.query_selector(".b-k[value^='%s']" % F.uid("gb.kk")).is_checked())
                beta.query_selector(".b-k[value^='%s']" % F.uid("gb")).click(); pg.wait_for_timeout(100)      # wieder anhaken -> alle darunter
                self.assertTrue(beta.query_selector(".b-k[value^='%s']" % F.uid("gb.kk")).is_checked())
                pg.evaluate("[...document.querySelectorAll('#bereiche .item')].find(i => i.querySelector('.b-name').value === 'Beta GbR').querySelector('.del').click()")   # Beta GbR nicht als Bereich
                pg.wait_for_timeout(100)
                self.assertNotIn("Kennung", pg.query_selector("#bereiche").inner_text())
                if shots: pg.screenshot(path=os.path.join(shots, "ui_einrichtung_bereiche.png"), full_page=True)
                # Privat: kein Anteil; Gesellschaft: Anteil sichtbar
                self.assertTrue(pg.evaluate("[...document.querySelectorAll('#bereiche .item')].find(i => i.querySelector('.b-name').value === 'Privat').querySelector('.b-anteil-row').classList.contains('hidden')"))
                self.assertFalse(pg.evaluate("[...document.querySelectorAll('#bereiche .item')].find(i => i.querySelector('.b-name').value === 'Alpha GbR').querySelector('.b-anteil-row').classList.contains('hidden')"))
                # "Speichern und weiter": speichert, wartet mit Ladeanzeige auf die Auswertung, dann erst Positionen & Verlauf
                pg.click("button[data-savenext='#accounts']")
                pg.wait_for_selector(".busy-ov", timeout=5000)
                pg.wait_for_selector("#save-konten", timeout=30000)
                self.assertIsNone(pg.query_selector(".busy-ov"))
                self.assertFalse(self.__class__ is None or app.bericht_status()["running"])
                self.assertTrue(pg.query_selector("button[data-savenext='#accounts/history']")); self.assertTrue(pg.query_selector("button[data-next='#setup']"))
                # Schritt 4: Kontostaende aus MoneyMoney (Finder zeigen, Datei ziehen) -- MoneyMoney laeuft im Test
                pg.goto("http://127.0.0.1:%d/#accounts/history" % port); pg.wait_for_selector("#mmh-drop")
                self.assertEqual(pg.inner_text(".tabs button.on"), "Kontostände")                     # a tab of "Konten & Regeln"
                self.assertIn("⌘Q", pg.query_selector("#mmh-s1").inner_text()); self.assertTrue(pg.query_selector("#mmh-zeigen"))
                if shots: pg.screenshot(path=os.path.join(shots, "ui_einrichtung_historie.png"), full_page=True)
                # names of the securities: all listed (MoneyMoney's name first), changeable by hand; nothing is sent without a click
                store.update("state.json", lambda cur: cur.__setitem__("sec_search", {"time": "2026-11-01 10:00", "names": {"IE00B4L5Y983": "ISHARES CORE MSCI WORLD", "DE0007164600": "SAP"}, "without": []}), {})
                pg.reload(); pg.wait_for_selector("#mmh-names:not(.hidden) summary")
                self.assertIsNone(pg.query_selector("#wp-look")); self.assertIn("2 gefunden, 0 ohne Treffer", pg.inner_text("#mmh-names"))
                pg.click("#mmh-names summary"); self.assertEqual(pg.input_value(".wp-edit input[data-isin='DE0007164600']"), "SAP")
                pg.fill(".wp-edit input[data-isin='DE0007164600']", "Mein Fonds")
                pg.click("#wp-names-save"); pg.wait_for_selector("#wp-look-res .ok", timeout=30000)
                self.assertEqual(store.load("state.json")["sec_search"]["own"], {"DE0007164600": "Mein Fonds"})
                store.update("state.json", lambda cur: cur.pop("sec_search", None), {})
                pg.goto("http://127.0.0.1:%d/#accounts" % port); pg.wait_for_selector("#save-konten")
                cfg0 = store.load("config.json")
                self.assertEqual([b["name"] for b in cfg0["areas"]], ["Privat", "Alpha GbR"]); self.assertEqual(sum(1 for b in cfg0["areas"] if b["main_area"]), 1)
                self.assertTrue(all(b["id"] for b in cfg0["areas"]))
                pg.goto("http://127.0.0.1:%d/#accounts/areas" % port); pg.wait_for_selector("#save-bereiche")
                self.assertEqual([b for b in cfg0["areas"] if b["name"] == "Alpha GbR"][0]["share"], 0.4)       # Prozent -> Anteil
                self.assertEqual([b for b in cfg0["areas"] if b["name"] == "Privat"][0]["kind"], "private")
                # Paket laden mit Zuordnung
                pg.click("#nav a[href='#settings']"); pg.wait_for_selector("#e-lang")
                self.assertIsNone(pg.query_selector("#e-autobook"))                              # booking automatically: on the booking rules only
                pg.select_option("#e-theme", "light"); pg.wait_for_selector("#e-theme"); pg.select_option("#e-theme", "dark"); pg.wait_for_selector("#e-theme")
                self.assertFalse(pg.evaluate("DIRTY.on"))                                        # saves at once: nothing unsaved to ask about
                self.assertTrue(pg.get_attribute("#page-title .page-hq", "data-tip").startswith("Allgemein: "))   # the tab it is about
                pg.click("#main .tabs button[data-next='#settings/backup']"); pg.wait_for_selector("#pk-pick")
                with pg.expect_file_chooser() as fc:
                    pg.click("#pk-pick")
                fc.value.set_files(pkg_path); pg.wait_for_selector("#pk-import")
                pg.click("#pk-import"); pg.wait_for_selector(".pk-map")
                pg.select_option(".pk-map", F.uid("ga.vd") + " | Verkäuferdarlehen")
                if shots: pg.screenshot(path=os.path.join(shots, "ui_pakete_zuordnung.png"), full_page=True)
                pg.click("#pk-import2"); pg.wait_for_timeout(800)
                self.assertIn("Übernommen", pg.query_selector("#pk-report").inner_text())
                cfg = store.load("config.json")
                self.assertEqual(cfg["loans"][0]["loan_account"].split(" | ")[0], F.uid("ga.vd"))
                self.assertEqual(len(cfg["companies"]), 2)
                # Bericht erstellen -> Uebersicht mit Kennzahlen
                pg.click("#nav a[href='#setup']"); pg.wait_for_selector(".setup-list")
                self.assertIsNone(pg.query_selector("#w-report"))      # Auswertung existiert schon ("Speichern und weiter" hat auf sie gewartet)
                self.assertIn("eingerichtet", pg.query_selector(".setup-list").inner_text())
                if shots: pg.screenshot(path=os.path.join(shots, "ui_einrichtung.png"), full_page=True)
                pg.click("#nav a[href='#overview']"); pg.wait_for_selector(".ov-grid .ov-plot svg", timeout=20000)
                self.assertIn("Vermögensbrücke", pg.query_selector("#main").inner_text())
                self.assertEqual(len(pg.query_selector_all("#bereich-seg button")), 2)      # Paket ohne Bereiche laesst die eigenen Bereiche unveraendert
                self.assertEqual(errors, [])
                b.close()
        finally:
            srv.shutdown(); srv.server_close(); shutil.rmtree(d, ignore_errors=True)


class DrawerPlacesBrowserTest(unittest.TestCase):
    """The history panel of an account (a click on its name in the balance sheet) lies in places Kontor describes for the
    assistant (data-ex, docs/ui/drawer.md) -- its chart and tables like every table, chart and card of a page (test_tour,
    PLACES) -- and a right click on its chart names them, the innermost first."""

    def test_history_panel_is_described(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright fehlt")
        import assistant
        from test_tour import PLACES
        known = sorted(assistant.screen_notes(os.path.join(os.path.dirname(__file__), "..", *assistant.SCREEN_DIR)))
        d = tempfile.mkdtemp(prefix="kontor-drawer-")
        store = new_store(d); store.save("config.json", config_for_test(os.path.join(d, "Belege"))); store.save("state.json", dict(ALL_NEW))
        reset_mock(); patch_today()
        app = App(store, d, bridge_factory=MockBridge)
        app.do_run(False, True)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app)); port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                errors = []
                pg = b.new_page(viewport={"width": 1440, "height": 900}); pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.goto("http://127.0.0.1:%d/#balance" % port)
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn")
                wait_shell(pg)
                for pos, which in (("cash", "tr.acct[data-id]:not(:has([data-dep]))"), ("securities", "tr.acct[data-id]:has([data-dep])")):          # a bank account, then a portfolio
                    pg.evaluate("() => closeDrawer()")
                    pg.click("#main .bil-tbl tr.pos[data-pos='%s'] td:first-child" % pos); pg.wait_for_selector("#main .bil-tbl " + which)
                    pg.click("#main .bil-tbl %s td:first-child .nm" % which)
                    until(pg, "!!document.querySelector('#drawer.open #h-svg')")
                    pg.evaluate("() => { const h = document.querySelector('#drawer details.holdings'); if (h) h.open = true; }")          # a portfolio's holdings: their table too
                    seen = pg.evaluate("() => [...document.querySelectorAll('#drawer.open table, #drawer.open .h-chart')].filter(el => el.getClientRects().length).map(el => el.closest('[data-ex]').dataset.ex)")
                    self.assertIn("drawer.chart", seen, which)
                    self.assertEqual(pg.evaluate(PLACES, known), [], which)
                    until(pg, "document.querySelector('#drawer').getBoundingClientRect().right <= innerWidth + 1")          # slid in
                    ex = pg.evaluate("""() => { const hit = document.querySelector('#drawer #h-svg .bch-hit'), r = hit.getBoundingClientRect();
                        const ref = refAt({target: hit, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2}); return ref && ref.ex; }""")
                    self.assertEqual(ex[:2], ["drawer.chart", "drawer.hist"], which)
                    self.assertTrue(all(k in known for k in ex), ex)
                self.assertIn("drawer.hist.holdings", seen)
                self.assertEqual(errors, [])
                b.close()
        finally:
            srv.shutdown(); srv.server_close()
            app.stop.set()
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=1)


