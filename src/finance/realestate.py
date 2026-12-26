"""Immobilienkalkulation: Objekt, Finanzierung, Indexmiete, Kosten, AfA, Steuer, Cashflow, Kennzahlen.

Rechnet auf Monatsbasis (Zeitachse ab Uebergangsstichtag, Horizont in Jahren) und verdichtet
auf Jahre. Je Darlehen waehlbar: Abrechnung monatlich (Bank: Zins auf den laufenden Saldo,
monatliche Verrechnung) oder jaehrlich (z. B. Verkaeuferdarlehen: Zins auf den Stand zum
1. Januar, nachschuessig; Tilgung = Jahreszahlung - Jahreszins).

Alle Eingaben sind reine Daten (dict), damit Kalkulationen gespeichert, kopiert (Szenarien)
und als Paket weitergegeben werden koennen. Betraege in Euro, Saetze in Prozent.

Input (every field optional, sensible defaults):
{
  "name": "Objekt", "kind": "commercial|housing", "area_sqm": 0, "units": 1,
  "purchase_price": 0, "transfer_date": "2026-05-01",          # erster Monat mit Nutzen und Lasten (Miete)
  "closing_costs": {"transfer_tax_percent": 3.5, "notary": 0, "land_register": 0, "broker_fee": 0, "other_depreciation": 0,
                  "immediately_deductible": 0},                # Posten, die zur AfA-Basis zaehlen bzw. sofort abziehbar sind
  "building_share_percent": 70, "depreciation_percent": 2.0, "remaining_life_years": null,   # remaining life overrides depreciation_percent
  "rent": {"net_rent_month": 0, "utilities_month": 0, "vacancy_percent": 0,
            "index": {"kind": "cpi|percent|none", "cpi_base": 122.7, "cpi_current": 122.7, "cpi_increase_percent": 1.9,
                      "factor": 1.0, "threshold_percent": 0, "increase_percent": 0}},
  "costs": {"non_recoverable_pa": 0, "items": [{"name": "Verwaltung", "amount_pa": 0}],   # items: further non-recoverable costs
            "reserve_pa": 0, "increase": "cpi|none|percent", "increase_percent": 0},
  "loans": [{"name": "Darlehen 1", "amount": 0, "interest_percent": 0, "kind": "annuity|repayment|bullet",
                "annuity_month": null, "initial_repayment_percent": null, "repayment_month": null,
                "special_repayment_month": 0, "special_repayment_from": null, "special_repayments": [{"date": "2027-06-01", "amount": 0}],
                "special_repayment_max_pa": null, "repayment_free_until": null,
                "fixed_rate_until": null, "followup_rate_percent": null, "followup_repayment_percent": null,
                "maturity": null, "maturity_kind": "payback|open",
                "deductible": true, "settlement": "monthly|yearly", "begin": null, "account": "UUID | Name"}],
  "partners": [{"name": "A", "share_percent": 50, "tax_rate_percent": 42, "me": false}],
  "partners_from_area": true,                                   # false: this scenario's own list, not its area's (mit_gesellschaftern)
  "distribution_percent": 48, "tax_refund_in_cashflow": true,
  "appreciation_percent": 2.0,
  "sale": {"year": null, "costs_percent": 0, "price_factor": null,             # price factor: sale price = factor x yearly net cold rent
           "prepayment_penalty": 0, "tax_rule": "private|always"},             # private: the gain is taxed within 10 years only
  "horizon_years": 25
}
"""
from __future__ import annotations

import copy
import math
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple
from i18n import tr
from model import AMOUNT_MAX



def _f(v: Any, default: float = 0.0) -> float:
    try:
        if v in (None, ""):
            return default
        x = float(str(v).replace(",", "."))
        return x if math.isfinite(x) else default          # ("NaN", "1e400": no number)
    except (TypeError, ValueError):
        return default


def _d(v: Any) -> Optional[date]:
    if not v:
        return None
    try:
        s = str(v)[:10]
        if len(s) == 7:
            s += "-01"
        return date.fromisoformat(s)
    except ValueError:
        return None


def _mk(y: int, m: int) -> str:
    return "%04d-%02d" % (y, m)


def _add(y: int, m: int, n: int) -> Tuple[int, int]:
    m += n
    while m > 12:
        y, m = y + 1, m - 12
    while m < 1:
        y, m = y - 1, m + 12
    return y, m


def _formed(obj: Any) -> dict:
    """The inputs as a copy whose parts are of the kind that is read (a group a group, a list a list of groups); null is
    left out and gets its default. Anything else: ValueError -- once an error of the service."""
    wrong = lambda: ValueError(tr("s_objekt_eingaben_ungueltig"))

    def group(d: dict, *keys: str) -> None:
        for k in keys:
            if d.get(k) is None:
                d.pop(k, None)
            elif not isinstance(d[k], dict):
                raise wrong()

    def rows(d: dict, *keys: str) -> None:
        for k in keys:
            if d.get(k) is None:
                d.pop(k, None)
            elif not isinstance(d[k], list) or not all(isinstance(x, dict) for x in d[k]):
                raise wrong()

    if obj is not None and not isinstance(obj, dict):
        raise wrong()
    o = copy.deepcopy(obj or {})
    group(o, "closing_costs", "rent", "costs", "sale")
    group(o.get("rent") or {}, "index")
    rows(o, "loans", "partners")
    rows(o.get("costs") or {}, "items")
    for l in o.get("loans") or []:
        rows(l, "special_repayments")
    if not all(isinstance(g.get("name") or "", str) for g in o.get("partners") or []):          # (its own, also where the area's count)
        raise wrong()
    return o


def normalize(obj: dict) -> dict:
    """Eingaben mit Standardwerten auffuellen (veraendert das Original nicht)."""
    o = _formed(obj)
    o.setdefault("name", "Objekt")
    o.setdefault("kind", "commercial")
    nk = o.setdefault("closing_costs", {})
    for k, v in (("transfer_tax_percent", 3.5), ("notary", 0), ("land_register", 0), ("broker_fee", 0), ("other_depreciation", 0), ("immediately_deductible", 0)):
        nk.setdefault(k, v)
    o.setdefault("building_share_percent", 70.0)
    o.setdefault("depreciation_percent", 2.0)
    mi = o.setdefault("rent", {})
    for k, v in (("net_rent_month", 0), ("utilities_month", 0), ("vacancy_percent", 0)):
        mi.setdefault(k, v)
    ix = mi.setdefault("index", {})
    for k, v in (("kind", "cpi"), ("cpi_base", 100.0), ("cpi_current", 100.0), ("cpi_increase_percent", 2.0), ("factor", 1.0), ("threshold_percent", 0), ("increase_percent", 0)):
        ix.setdefault(k, v)
    ko = o.setdefault("costs", {})
    for k, v in (("non_recoverable_pa", 0), ("reserve_pa", 0), ("increase", "cpi"), ("increase_percent", 0)):
        ko.setdefault(k, v)
    ko.setdefault("items", [])
    o.setdefault("loans", [])
    for i, l in enumerate(o["loans"]):
        l.setdefault("name", "Darlehen %d" % (i + 1))
        l.setdefault("kind", "annuity")
        l.setdefault("deductible", True)
        l.setdefault("settlement", "monthly")
        l.setdefault("special_repayments", [])
        l.setdefault("maturity_kind", "open")
    o.setdefault("partners", [{"name": tr("s_eigentuemer"), "share_percent": 100, "tax_rate_percent": 42}])
    o.setdefault("distribution_percent", 48)
    o.setdefault("tax_refund_in_cashflow", True)
    o.setdefault("appreciation_percent", 2.0)
    o.setdefault("sale", {"year": None, "costs_percent": 0})
    o.setdefault("horizon_years", 25)
    o.setdefault("transfer_date", date.today().isoformat())
    return o


def gesellschafter(area: Optional[dict]) -> List[dict]:
    """The partners an area names (Konten & Regeln -> Bereiche; core passes a partnership's only): name, share, tax rate (empty:
    42 %), the row that is you marked. As given -- a wrong one is named by pruefe, never left out quietly."""
    out = []
    for g in (area or {}).get("partners") or []:
        if isinstance(g, dict):
            out.append({"name": str(g.get("name") or "")[:200], "share_percent": g.get("share_percent"),
                        "tax_rate_percent": 42.0 if g.get("tax_rate_percent") in (None, "") else g.get("tax_rate_percent"), "me": g.get("me") is True})
    return out


def mit_gesellschaftern(inputs: Any, area: Optional[dict]) -> Any:
    """A calculation's inputs with the partners of its property's area: kept in one place, not in every scenario. Its own list when
    the scenario chose one (partners_from_area: false) or the area names none."""
    ges = gesellschafter(area)
    if not ges or not isinstance(inputs, dict) or inputs.get("partners_from_area") is False:
        return inputs
    out = dict(inputs)
    out["partners"] = ges
    return out


def taxed_partners(o: dict) -> List[dict]:
    """Who the result is taxed at: name, share and tax rate (as fractions), the one that is you marked."""
    return [{"name": g.get("name") or "Gesellschafter", "share": _f(g.get("share_percent")) / 100.0, "rate": _f(g.get("tax_rate_percent")) / 100.0,
             "me": g.get("me") is True} for g in (o.get("partners") or [])]


def nebenkosten_summe(o: dict) -> Tuple[float, float]:
    """(NK fuer AfA-Basis, sofort abziehbare NK)."""
    nk = o["closing_costs"]
    kp = _f(o.get("purchase_price"))
    afa_nk = kp * _f(nk.get("transfer_tax_percent")) / 100.0 + _f(nk.get("notary")) + _f(nk.get("land_register")) + _f(nk.get("broker_fee")) + _f(nk.get("other_depreciation"))
    return round(afa_nk, 2), round(_f(nk.get("immediately_deductible")), 2)


def _is_num(v: Any) -> bool:
    if v in (None, ""):
        return True
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return math.isfinite(v)
    try:
        return math.isfinite(float(str(v).replace(",", ".")))
    except ValueError:
        return False


NOTE_MAX, NOTES_MAX = 300, 80                             # where an input comes from: characters of one note, notes of a scenario
_NOTE_KEY = re.compile(r"[a-z_]{1,40}(?:\.[a-z_]{1,40}){0,2}")


def notizen(o: Any) -> List[Tuple[str, str]]:
    """Where the inputs come from, as you wrote it beside them: [(the input's path -- or a cost item's or loan's name --, the
    text)]. They count for nothing in the calculation."""
    o = o if isinstance(o, dict) else {}
    kept = o.get("notes") if isinstance(o.get("notes"), dict) else {}
    out = [(str(k), v.strip()) for k, v in kept.items() if isinstance(v, str) and v.strip()]
    costs = o.get("costs") if isinstance(o.get("costs"), dict) else {}
    for rows, what in ((costs.get("items"), "cost item"), (o.get("loans"), "loan")):
        out += [("%s %s" % (what, x.get("name") or i + 1), x["note"].strip()) for i, x in enumerate(rows if isinstance(rows, list) else [])
                if isinstance(x, dict) and isinstance(x.get("note"), str) and x["note"].strip()]
    return out


def pruefe(o: dict) -> None:
    """Eingaben pruefen; wirft ValueError mit verstaendlicher Meldung (Feldname) statt still zu rechnen."""
    def num(v, label, lo=None, hi=None):
        if not _is_num(v):
            raise ValueError(tr("s_s_keine_zahl_r") % (label, v))
        if v in (None, ""):
            return 0.0
        x = _f(v)
        if not math.isfinite(x):                         # (the texts "nan", "inf", "1e999" read as numbers too)
            raise ValueError(tr("s_s_keine_zahl_r") % (label, v))
        if lo is not None and x < lo:
            raise ValueError(tr("s_s_darf_nicht_kleiner_als") % (label, lo))
        if hi is not None and x > hi:
            raise ValueError(tr("s_s_darf_nicht_groesser_als") % (label, hi))
        if abs(x) > AMOUNT_MAX:                          # an amount beyond every range: the years' figures left what a number
            raise ValueError(tr("s_zahl_zu_gross") % ("%s %s" % (label, str(v)[:40])))      # holds (Infinity, NaN in the answer)
        return x

    def dat(v, label, required=False):
        if v in (None, ""):
            if required:
                raise ValueError(tr("re_fehlt") % label)
            return
        if _d(v) is None:
            raise ValueError(tr("s_s_kein_datum_jjjj_mm") % label)

    def text(d, *keys):                                  # a text, or nothing: anything else reached the page and the Excel file as it was
        if not all(d.get(k) is None or (isinstance(d[k], str) and len(d[k]) <= 200) for k in keys):
            raise ValueError(tr("s_objekt_eingaben_ungueltig"))

    def switch(d, *keys):
        if not all(d.get(k) is None or isinstance(d[k], bool) for k in keys):
            raise ValueError(tr("s_objekt_eingaben_ungueltig"))

    text(o, "name", "kind")
    switch(o, "tax_refund_in_cashflow")

    def note(v):
        if v is not None and (not isinstance(v, str) or len(v) > NOTE_MAX):
            raise ValueError(tr("re_notiz_ungueltig") % NOTE_MAX)

    notes = o.get("notes")
    if notes is not None and (not isinstance(notes, dict) or len(notes) > NOTES_MAX or not all(isinstance(k, str) and _NOTE_KEY.fullmatch(k) for k in notes)):
        raise ValueError(tr("re_notiz_ungueltig") % NOTE_MAX)
    for v in (notes or {}).values():
        note(v)
    num(o.get("purchase_price"), tr("re_kaufpreis"), 0)
    dat(o.get("transfer_date"), tr("s_uebergang"), required=True)
    num(o.get("horizon_years"), tr("re_horizont"), 1, 60)
    num(o.get("area_sqm"), tr("s_flaeche"), 0)
    num(o.get("units"), tr("re_einheiten"), 0)
    nk = o.get("closing_costs") or {}
    num(nk.get("transfer_tax_percent"), tr("re_grunderwerbsteuer_pct"), 0, 100)
    for k, label in (("notary", tr("re_notar")), ("land_register", tr("re_grundbuch")), ("broker_fee", tr("re_makler")), ("other_depreciation", tr("re_sonstige_nebenkosten")), ("immediately_deductible", tr("re_sofort_abziehbare_nebenkosten"))):
        num(nk.get(k), label, 0)
    num(o.get("building_share_percent"), tr("s_gebaeudeanteil"), 0, 100)
    num(o.get("depreciation_percent"), tr("re_afa_pct"), 0, 100)
    num(o.get("remaining_life_years"), tr("re_restnutzungsdauer"), 0, 200)
    mi = o.get("rent") or {}
    num(mi.get("net_rent_month"), tr("re_nettokaltmiete"), 0)
    num(mi.get("utilities_month"), tr("re_umlage"), 0)
    num(mi.get("vacancy_percent"), tr("re_leerstand_pct"), 0, 100)
    ix = mi.get("index") or {}
    if ix.get("kind") not in (None, "", "cpi", "percent", "none"):
        raise ValueError(tr("re_mietanpassung_art") % ix.get("kind"))
    num(ix.get("cpi_base"), tr("re_vpi_basis"), 0.01)
    num(ix.get("cpi_current"), tr("re_vpi_aktuell"), 0.01)
    num(ix.get("cpi_increase_percent"), tr("re_vpi_annahme_pct"), -50, 100)
    num(ix.get("factor"), tr("re_weitergabe_faktor"), 0, 1)
    num(ix.get("threshold_percent"), tr("re_schwelle_pct"), 0, 100)
    num(ix.get("increase_percent"), tr("re_mietsteigerung_pct"), -50, 100)
    ko = o.get("costs") or {}
    num(ko.get("non_recoverable_pa"), tr("s_kosten_nicht_umlagefaehig"), 0)
    num(ko.get("reserve_pa"), tr("s_ruecklage"), 0)
    if ko.get("increase") not in (None, "", "cpi", "percent", "none"):
        raise ValueError(tr("re_kostensteigerung_art") % ko.get("increase"))
    num(ko.get("increase_percent"), tr("re_kostensteigerung_pct"), -50, 100)
    items = ko.get("items")
    if items not in (None, "") and (not isinstance(items, list) or len(items) > 100):
        raise ValueError(tr("re_kostenposten_ungueltig"))
    for it in items or []:
        if not isinstance(it, dict):
            raise ValueError(tr("re_kostenposten_ungueltig"))
        text(it, "name")
        num(it.get("amount_pa"), tr("re_kostenposten_n") % (it.get("name") or "?"), 0)
        note(it.get("note"))
    names = set()
    for i, l in enumerate(o.get("loans") or []):
        if not isinstance(l, dict):
            raise ValueError(tr("s_darlehen_d_ungueltig") % (i + 1))
        text(l, "name", "maturity_kind", "account", "settlement")
        switch(l, "deductible")
        label = tr("re_darlehen_n") % (l.get("name") or i + 1)
        if l.get("name") in names:
            raise ValueError(tr("re_name_doppelt") % label)
        names.add(l.get("name"))
        note(l.get("note"))
        num(l.get("amount"), label + " " + tr("x_betrag"), 0)
        num(l.get("interest_percent"), label + " " + tr("re_zins_pct"), 0, 100)
        if l.get("kind") not in (None, "", "annuity", "repayment", "bullet"):
            raise ValueError(tr("re_unbekannte_art") % (label, l.get("kind")))
        num(l.get("annuity_month"), label + " " + tr("re_annuitaet"), 0)
        num(l.get("initial_repayment_percent"), label + " " + tr("re_anfangstilgung_pct"), 0, 100)
        num(l.get("repayment_month"), label + " " + tr("re_tilgung_monat"), 0)
        num(l.get("special_repayment_month"), label + " " + tr("re_sondertilgung_monat"), 0)
        num(l.get("followup_rate_percent"), label + " " + tr("re_anschlusszins_pct"), 0, 100)
        num(l.get("followup_repayment_percent"), label + " " + tr("re_anschlusstilgung_pct"), 0, 100)
        num(l.get("special_repayment_max_pa"), label + " " + tr("re_sondertilgung_max"), 0)
        for k, lab in (("special_repayment_from", tr("re_sondertilgung_ab")), ("fixed_rate_until", tr("s_zinsbindung_bis")), ("maturity", tr("s_faelligkeit")), ("begin", tr("re_beginn")),
                       ("repayment_free_until", tr("re_tilgungsfrei_bis"))):
            dat(l.get(k), "%s %s" % (label, lab))
        for st in l.get("special_repayments") or []:
            if not isinstance(st, dict):
                raise ValueError(tr("s_s_sondertilgung_ungueltig") % label)
            dat(st.get("date"), label + " " + tr("re_sondertilgung_datum"), required=True)
            num(st.get("amount"), label + " " + tr("re_sondertilgung_betrag"), 0)
        if (l.get("kind") or "annuity") == "annuity" and _f(l.get("amount")) > 0 and not _f(l.get("annuity_month")) and l.get("initial_repayment_percent") in (None, ""):
            raise ValueError(tr("s_s_annuitaet_je_monat_oder") % label)
        if (l.get("settlement") or "monthly") not in ("monthly", "yearly"):
            raise ValueError(tr("s_s_abrechnung_muss_monatlich_oder") % label)
    ges = o.get("partners") or []
    total = 0.0
    for g in ges:
        if not isinstance(g, dict):
            raise ValueError(tr("s_gesellschafter_ungueltig"))
        text(g, "name")
        total += num(g.get("share_percent"), tr("re_ges_anteil") % (g.get("name") or "?"), 0, 100)
        num(g.get("tax_rate_percent"), tr("re_ges_steuersatz") % (g.get("name") or "?"), 0, 100)
    if ges and abs(total - 100.0) > 0.05:
        raise ValueError(tr("re_ges_summe") % total)
    if sum(1 for g in ges if g.get("me") is True) > 1:
        raise ValueError(tr("re_ges_ich_einmal"))
    if o.get("partners_from_area") not in (None, True, False):
        raise ValueError(tr("re_ges_quelle"))
    num(o.get("distribution_percent"), tr("s_ausschuettung"), 0, 100)
    num(o.get("appreciation_percent"), tr("re_wertentwicklung_pct"), -50, 100)
    vk = o.get("sale") or {}
    num(vk.get("year"), tr("re_verkaufsjahr"), 1900, 2200)
    num(vk.get("costs_percent"), tr("re_verkaufskosten_pct"), 0, 100)
    num(vk.get("price_factor"), tr("re_verkaufsfaktor"), 0, 200)
    num(vk.get("prepayment_penalty"), tr("re_vorfaelligkeit"), 0)
    if vk.get("tax_rule") not in (None, "", "private", "always"):
        raise ValueError(tr("re_verkauf_steuer_art") % vk.get("tax_rule"))


# ---------------------------------------------------------------------------
# Darlehen
# ---------------------------------------------------------------------------

class _Loan:
    def __init__(self, cfg: dict, start: Tuple[int, int]):
        self.cfg = cfg
        self.name = cfg.get("name") or "Darlehen"
        self.betrag = _f(cfg.get("amount"))
        self.rate = _f(cfg.get("interest_percent"))
        self.art = cfg.get("kind") or "annuity"
        self.abziehbar = cfg.get("deductible") is not False                # (nothing said: deductible, as the page shows it)
        self.jaehrlich = (cfg.get("settlement") or "monthly") == "yearly"
        b = _d(cfg.get("begin"))
        self.beginn = (b.year, b.month) if b else start
        self.annuitaet = _f(cfg.get("annuity_month"))
        if not self.annuitaet and cfg.get("initial_repayment_percent") not in (None, ""):
            self.annuitaet = round((self.rate + _f(cfg.get("initial_repayment_percent"))) / 100.0 * self.betrag / 12.0, 2)
        self.tilgung_monat = _f(cfg.get("repayment_month"))
        self.sonder_monat = _f(cfg.get("special_repayment_month"))
        sa = _d(cfg.get("special_repayment_from"))
        self.sonder_ab = (sa.year, sa.month) if sa else None
        self.sondertilgungen: Dict[str, float] = {}
        for s in cfg.get("special_repayments") or []:
            dd = _d(s.get("date"))
            if dd and _f(s.get("amount")):
                self.sondertilgungen[_mk(dd.year, dd.month)] = self.sondertilgungen.get(_mk(dd.year, dd.month), 0.0) + _f(s.get("amount"))
        zb = _d(cfg.get("fixed_rate_until"))
        self.zinsbindung_bis = (zb.year, zb.month) if zb else None
        self.anschluss_zins = _f(cfg.get("followup_rate_percent"), self.rate) if cfg.get("followup_rate_percent") not in (None, "") else None
        # after the fixed rate: a new instalment of (rate + this repayment) % of the debt left, as a bank offers it; 0 %: the
        # interest alone (an instalment rounded to the cent would repay a few cents of a small debt, or not cover its interest)
        self.anschluss_tilgung = _f(cfg.get("followup_repayment_percent")) if cfg.get("followup_repayment_percent") not in (None, "") else None
        self.anschluss_fertig = False
        self.nur_zins = False
        tf = _d(cfg.get("repayment_free_until"))
        self.tilgungsfrei_bis = (tf.year, tf.month) if tf else None          # interest only up to this month
        self.sonder_max = _f(cfg.get("special_repayment_max_pa")) if cfg.get("special_repayment_max_pa") not in (None, "") else None
        self.sonder_jahr: Dict[int, float] = {}                               # special repayments made per calendar year
        self.gekuerzt: Dict[int, float] = {}                                  # ... and what the yearly limit left out
        fa = _d(cfg.get("maturity"))
        self.faelligkeit = (fa.year, fa.month) if fa else None
        self.faelligkeit_art = cfg.get("maturity_kind") or "open"
        self.saldo = 0.0
        self.jahresbasis = 0.0
        self.started = False
        self.hinweise: List[str] = []

    def rate_at(self, ym: Tuple[int, int]) -> float:
        if self.zinsbindung_bis and ym > self.zinsbindung_bis and self.anschluss_zins is not None:
            return self.anschluss_zins
        return self.rate

    def step(self, ym: Tuple[int, int]) -> Tuple[float, float, float]:
        """Ein Monat: (Zins, Tilgung, Sondertilgung) als positive Betraege. Saldo wird fortgeschrieben."""
        if ym < self.beginn:
            return 0.0, 0.0, 0.0
        first = not self.started
        if first:                               # Auszahlung (auch wenn der Beginn vor dem Horizont liegt)
            self.saldo = self.betrag
            self.jahresbasis = self.betrag
            self.started = True
        if ym[1] == 1 or first:
            self.jahresbasis = self.saldo       # Stand zum Jahresanfang (fuer jaehrliche Abrechnung)
        if self.saldo <= 0.005:
            self.saldo = 0.0
            return 0.0, 0.0, 0.0
        r = self.rate_at(ym) / 100.0
        if (self.art == "annuity" and self.anschluss_tilgung is not None and self.zinsbindung_bis and ym > self.zinsbindung_bis
                and not self.anschluss_fertig):
            self.annuitaet = round((self.rate_at(ym) + self.anschluss_tilgung) / 100.0 * self.saldo / 12.0, 2)
            self.nur_zins = self.anschluss_tilgung <= 0
            self.anschluss_fertig = True
        base = self.jahresbasis if self.jaehrlich else self.saldo
        zins = base * r / 12.0
        tilg = 0.0
        if (self.tilgungsfrei_bis and ym <= self.tilgungsfrei_bis) or self.nur_zins:
            pass                                    # repayment-free: interest only
        elif self.art == "annuity":
            tilg = max(0.0, self.annuitaet - zins)
        elif self.art == "repayment":
            tilg = self.tilgung_monat
        # endfaellig: keine Tilgung
        sonder = 0.0
        if self.sonder_monat and (self.sonder_ab is None or ym >= self.sonder_ab):          # (no month given: from the beginning)
            sonder += self.sonder_monat
        sonder += self.sondertilgungen.get(_mk(*ym), 0.0)
        if self.sonder_max is not None and sonder > 0:                     # the contract's limit per calendar year
            room = max(0.0, self.sonder_max - self.sonder_jahr.get(ym[0], 0.0))
            if sonder > room + 0.005:
                self.gekuerzt[ym[0]] = self.gekuerzt.get(ym[0], 0.0) + sonder - room
                sonder = room
        frei = min(sonder, max(0.0, self.saldo - tilg))                    # (what is left of the debt: the rest was no repayment)
        self.sonder_jahr[ym[0]] = self.sonder_jahr.get(ym[0], 0.0) + frei
        if self.faelligkeit and ym == self.faelligkeit and self.faelligkeit_art == "payback":
            sonder += max(0.0, self.saldo - tilg)
        total = min(self.saldo, tilg + sonder)
        tilg = min(tilg, total)
        sonder = total - tilg
        self.saldo = self.saldo - total
        return zins, tilg, sonder


# ---------------------------------------------------------------------------
# Berechnung
# ---------------------------------------------------------------------------

def berechne(obj: dict, heute: Optional[date] = None) -> dict:
    o = normalize(obj)
    pruefe(o)
    heute = heute or date.today()
    start_d = _d(o.get("transfer_date")) or heute
    start = (start_d.year, start_d.month)
    horizon = max(1, min(60, int(_f(o.get("horizon_years"), 25))))
    end_year = start[0] + horizon - 1
    kp = _f(o.get("purchase_price"))
    nk_afa, nk_sofort = nebenkosten_summe(o)
    gesamtinvest = kp + nk_afa + nk_sofort
    geb = _f(o.get("building_share_percent")) / 100.0
    rnd = o.get("remaining_life_years")
    afa_satz = (1.0 / _f(rnd)) if rnd not in (None, "", 0, "0") and _f(rnd) > 0 else _f(o.get("depreciation_percent"), 2.0) / 100.0
    afa_basis = round(geb * (kp + nk_afa), 2)
    afa_jahr = round(afa_satz * afa_basis, 2)
    mi, ix, ko = o["rent"], o["rent"]["index"], o["costs"]
    nkm0 = _f(mi.get("net_rent_month"))
    umlage = _f(mi.get("utilities_month"))
    leer = _f(mi.get("vacancy_percent")) / 100.0
    loans = [_Loan(l, start) for l in o.get("loans") or []]
    darlehen_summe = sum(l.betrag for l in loans)
    ek = kp - darlehen_summe
    ges = taxed_partners(o)
    aussch = _f(o.get("distribution_percent")) / 100.0
    erstattung_cf = o.get("tax_refund_in_cashflow") is not False
    wert_g = _f(o.get("appreciation_percent")) / 100.0
    vk = o.get("sale") or {}
    vk_jahr = int(_f(vk.get("year"))) if vk.get("year") not in (None, "") else None
    vk_kosten = _f(vk.get("costs_percent")) / 100.0
    if vk_jahr is not None and start[0] <= vk_jahr <= end_year:
        end_year = vk_jahr                    # sold at the end of that year: nothing after it (no rent, no AfA, no interest)
    else:
        vk_jahr = None                        # (outside the horizon: the IRR values the property at the horizon's end)
    vk_faktor = _f(vk.get("price_factor"))
    vfe = _f(vk.get("prepayment_penalty"))
    kosten_pa = _f(ko.get("non_recoverable_pa")) + sum(_f(x.get("amount_pa")) for x in ko.get("items") or [] if isinstance(x, dict))

    # Index/Steigerungslogik je Jahr (Anpassung zum Jahresbeginn; im ersten Jahr: Ausgangsmiete)
    years = list(range(start[0], end_year + 1))
    nkm_year: Dict[int, float] = {}
    kosten_faktor: Dict[int, float] = {}
    vpi_year: Dict[int, float] = {}
    vpi = _f(ix.get("cpi_current"), 100.0)
    vpi_last = _f(ix.get("cpi_base"), vpi)
    vpi_g = _f(ix.get("cpi_increase_percent")) / 100.0
    faktor = _f(ix.get("factor"), 1.0)
    schwelle = _f(ix.get("threshold_percent")) / 100.0
    art = ix.get("kind") or "cpi"
    nkm = nkm0
    kf = 1.0
    anpassungen: List[dict] = []
    for i, y in enumerate(years):
        if i > 0:
            if art == "cpi":
                vpi = vpi * (1 + vpi_g)
            elif art == "percent":
                nkm = nkm * (1 + _f(ix.get("increase_percent")) / 100.0)
        vpi_year[y] = vpi
        if art == "cpi":
            erh = vpi / vpi_last - 1 if vpi_last else 0.0
            if abs(erh) > schwelle + 1e-12 and faktor:
                nkm = nkm * (1 + erh * faktor)
                anpassungen.append({"year": y, "cpi": round(vpi, 2), "raise_percent": round(erh * 100, 2), "net_rent_new": round(nkm, 2)})
                vpi_last = vpi
        nkm_year[y] = nkm
        # Kostensteigerung
        if i > 0:
            if ko.get("increase") == "cpi":
                kf = kf * (1 + vpi_g)
            elif ko.get("increase") == "percent":
                kf = kf * (1 + _f(ko.get("increase_percent")) / 100.0)
        kosten_faktor[y] = kf

    # Monatsschleife
    monate: List[dict] = []
    ym = start
    cum_cf = 0.0
    wert = kp
    afa_rest, afa_ende = afa_basis, None
    while ym[0] <= end_year:
        y, m = ym
        miete = nkm_year[y] * (1 - leer)
        nk_u = umlage * (1 - leer)            # the service charges of empty space: the owner's (in Kosten)
        kosten = -kosten_pa * kosten_faktor[y] / 12.0 - umlage * leer
        ruecklage = -_f(ko.get("reserve_pa")) * kosten_faktor[y] / 12.0
        # AfA: never more than its base -- it ends once the base is written off (after the remaining life)
        a = afa_satz * afa_basis / 12.0
        if afa_rest - a < 0.005:
            a = max(0.0, afa_rest)
            if afa_ende is None and afa_basis > 0:
                afa_ende = _mk(y, m)          # the month of its last part
        afa_rest -= a
        afa = -a
        row = {"month": _mk(y, m), "rent": miete, "recoverable_costs": nk_u, "costs": kosten, "reserve": ruecklage, "depreciation": afa,
               "interest": 0.0, "interest_deductible": 0.0, "repayment": 0.0, "special_repayment": 0.0, "loans": {}}
        for l in loans:
            z, t, s = l.step(ym)
            row["loans"][l.name] = {"interest": -z, "repayment": -t, "special_repayment": -s, "balance_amount": -l.saldo}
            row["interest"] += -z
            if l.abziehbar:
                row["interest_deductible"] += -z
            row["repayment"] += -t
            row["special_repayment"] += -s
        wert = wert * (1 + wert_g) ** (1 / 12.0) if ym != start else kp
        row["value"] = wert
        row["remaining_debt"] = sum(l.saldo for l in loans)
        monate.append(row)
        ym = _add(y, m, 1)

    # Jahre verdichten
    jahre: List[dict] = []
    cum_vermoegensaufbau = 0.0
    cum_cf = 0.0
    cum_afa = 0.0
    for y in years:
        rows = [r for r in monate if int(r["month"][:4]) == y]
        if not rows:
            continue
        n = len(rows)
        miete = round(sum(r["rent"] for r in rows), 2)
        kosten = round(sum(r["costs"] for r in rows), 2)
        ruecklage = round(sum(r["reserve"] for r in rows), 2)
        zins = round(sum(r["interest"] for r in rows), 2)
        zins_abz = round(sum(r["interest_deductible"] for r in rows), 2)
        tilg = round(sum(r["repayment"] for r in rows), 2)
        sonder = round(sum(r["special_repayment"] for r in rows), 2)
        afa = round(round(cum_afa + sum(r["depreciation"] for r in rows), 2) - round(cum_afa, 2), 2)   # (the years add up to the base to the cent)
        cum_afa += sum(r["depreciation"] for r in rows)
        sofort = -nk_sofort if y == start[0] else 0.0
        ergebnis = round(miete + kosten + zins_abz + afa + sofort, 2)
        steuer_ges = []
        steuer_sum = 0.0
        for g in ges:
            st = round(-g["share"] * ergebnis * g["rate"], 2)
            steuer_ges.append({"name": g["name"], "share_result": round(g["share"] * ergebnis, 2), "tax": st, "me": g["me"]})
            steuer_sum += st
        steuer_sum = round(steuer_sum, 2)
        if ergebnis > 0:
            ausschuettung = round(-ergebnis * aussch, 2)
        else:
            ausschuettung = steuer_sum if erstattung_cf else 0.0
        cashflow = round(miete + kosten + ruecklage + ausschuettung + zins + tilg + sonder, 2)
        vor_steuer = round(miete + kosten + ruecklage + zins + tilg + sonder, 2)
        vermoegensaufbau = round(cashflow - tilg - sonder, 2)
        basis = ek + nk_afa + nk_sofort + cum_vermoegensaufbau
        ek_rendite = round(vermoegensaufbau / basis, 4) if basis > 0 else None
        cum_vermoegensaufbau += vermoegensaufbau
        cum_cf += cashflow
        restschuld = round(rows[-1]["remaining_debt"], 2)      # (to the cent, as shown: the LTV and the equity from what the page shows)
        wert_y = round(rows[-1]["value"], 2)
        kapitaldienst = round(-(zins + tilg), 2)
        noi = round(miete + kosten + ruecklage, 2)
        jahre.append({
            "year": y, "months": n, "rent": miete, "recoverable_costs": round(sum(r["recoverable_costs"] for r in rows), 2), "costs": kosten, "reserve": ruecklage,
            "interest": zins, "interest_deductible": zins_abz, "repayment": tilg, "special_repayment": sonder, "depreciation": afa, "immediately_deductible": sofort,
            "result": ergebnis, "tax": steuer_sum, "tax_partners": steuer_ges, "result_after_tax": round(ergebnis + steuer_sum, 2),
            "distribution": ausschuettung, "cashflow": cashflow, "cashflow_cumulative": round(cum_cf, 2), "cashflow_pre_tax": vor_steuer,
            "wealth_build": vermoegensaufbau, "return_on_equity": ek_rendite,
            "remaining_debt": restschuld, "value": wert_y, "equity_property": round(wert_y - restschuld, 2),
            "ltv": round(restschuld / wert_y, 4) if wert_y > 0 else None,
            "debt_service": kapitaldienst, "dscr": round(noi / kapitaldienst, 2) if kapitaldienst > 0 else None,
            "loans": {l.name: {"interest": round(sum(r["loans"][l.name]["interest"] for r in rows), 2),
                                  "repayment": round(sum(r["loans"][l.name]["repayment"] + r["loans"][l.name]["special_repayment"] for r in rows), 2),
                                  "balance_amount": rows[-1]["loans"][l.name]["balance_amount"]} for l in loans},
            "net_rent_monthly": nkm_year[y], "cpi": round(vpi_year.get(y, 0.0), 2),
        })

    # Monatszeilen fuer die Ausgabe runden
    for r in monate:
        for k in ("rent", "recoverable_costs", "costs", "reserve", "depreciation", "interest", "interest_deductible", "repayment", "special_repayment", "value", "remaining_debt"):
            r[k] = round(r[k], 2)
        for d in r["loans"].values():
            for k in d:
                d[k] = round(d[k], 2)
    for j in jahre:
        j["net_rent_monthly"] = round(j["net_rent_monthly"], 2)
        for k in ("remaining_debt", "value", "equity_property"):
            j[k] = round(j[k], 2)
        for d in j["loans"].values():
            d["balance_amount"] = round(d["balance_amount"], 2)

    # Kennzahlen
    jahresmiete = nkm0 * 12
    kennzahlen = {
        "purchase_price": kp, "closing_costs": round(nk_afa + nk_sofort, 2), "total_investment": round(gesamtinvest, 2),
        "equity": round(ek, 2), "equity_incl_costs": round(ek + nk_afa + nk_sofort, 2), "loans": round(darlehen_summe, 2),
        "equity_ratio": round(ek / kp, 4) if kp else None, "ltv": round(darlehen_summe / kp, 4) if kp else None,
        "price_factor": round(kp / jahresmiete, 2) if jahresmiete else None,
        "gross_rental_yield": round(jahresmiete / kp, 4) if kp else None,
        "net_rental_yield": round((jahresmiete - kosten_pa - _f(ko.get("reserve_pa"))) / gesamtinvest, 4) if gesamtinvest else None,
        "price_sqm": round(kp / _f(o.get("area_sqm")), 2) if _f(o.get("area_sqm")) else None,
        "rent_sqm": round(nkm0 / _f(o.get("area_sqm")), 2) if _f(o.get("area_sqm")) else None,
        "depreciation_base": afa_basis, "depreciation_year": afa_jahr, "depreciation_rate": round(afa_satz * 100, 4),
        "debt_service_month": round(sum(l.annuitaet if l.art == "annuity" else (l.betrag * l.rate / 1200.0 + (l.tilgung_monat if l.art == "repayment" else 0)) for l in loans), 2),
        "rent_adjustments": anpassungen,
    }
    first_full = next((j for j in jahre if j["months"] == 12), jahre[0] if jahre else None)
    einsatz = ek + nk_afa + nk_sofort                 # your own money at the start: equity incl. closing costs
    if first_full:
        y1 = first_full["year"]
        kennzahlen["cashflow_year1"] = first_full["cashflow"]
        # cash-on-cash as the trade has it: the cash flow before tax and before special repayments ÷ the money put in
        coc = first_full["rent"] + first_full["costs"] + first_full["reserve"] + first_full["interest"] + first_full["repayment"]
        kennzahlen["cash_on_cash"] = round(coc / einsatz, 4) if einsatz > 0 else None
        kennzahlen["dscr_year1"] = first_full["dscr"]
        kennzahlen["result_year1"] = first_full["result"]
        # break-even: the share of the rent that has to come in for a cash flow (before tax) of 0 -- an empty unit's service
        # charges are the owner's
        n = first_full["months"]
        fix = (kosten_pa + _f(ko.get("reserve_pa"))) * kosten_faktor[y1] * n / 12.0 - first_full["interest"] - first_full["repayment"]
        voll = (nkm_year[y1] + umlage) * n
        kennzahlen["break_even_occupancy"] = round((fix + umlage * n) / voll, 4) if voll > 0 else None
    exit_year = jahre[-1]["year"] if jahre else None   # sold in the sale year, else valued at the horizon's end
    kennzahlen["exit_year"] = exit_year
    kennzahlen["sold"] = vk_jahr is not None
    kennzahlen["my_share"] = next((round(g["share"], 6) for g in ges if g["me"]), None)     # your part (the partner marked as you)
    # what each euro of the property's taxable result costs its partners together (share x tax rate, summed): the rate the booked
    # result is taxed at in its account (investments: tax effect)
    kennzahlen["tax_rate"] = round(sum(g["share"] * g["rate"] for g in ges), 6)
    if exit_year:
        je = jahre[-1]
        preis = round(vk_faktor * nkm_year[exit_year] * 12, 2) if vk_faktor > 0 else je["value"]
        kosten_vk = round(preis * vk_kosten, 2)
        restbuch = kp + nk_afa + sum(r["depreciation"] for r in monate)        # purchase price + closing costs − AfA so far
        gewinn = round(preis - kosten_vk - vfe - restbuch, 2)
        rule = vk.get("tax_rule") or "private"
        innerhalb = (exit_year - start[0]) * 12 + (12 - start[1]) + 1 <= 120    # held up to 10 years (to its end)
        pflichtig = rule == "always" or innerhalb
        satz = sum(g["share"] * g["rate"] for g in ges)
        steuer = round((gewinn if rule == "always" else max(0.0, gewinn)) * satz, 2) if pflichtig else 0.0
        netto = round(preis - kosten_vk - vfe - je["remaining_debt"], 2)
        kennzahlen.update(sale_price=preis, sale_costs=kosten_vk, prepayment_penalty=round(vfe, 2), sale_gain=gewinn, sale_taxable=pflichtig,
                          sale_tax=steuer, net_sale_proceeds=netto, net_sale_proceeds_after_tax=round(netto - steuer, 2))
        # the money's way month by month: put in at the start, the cash flows, the proceeds at the end (the last month)
        vor = [r["rent"] + r["costs"] + r["reserve"] + r["interest"] + r["repayment"] + r["special_repayment"] for r in monate]
        vor[0] -= einsatz
        nach = list(vor)
        i = -1
        for j in jahre:                               # the partners' tax of a year at its end (a refund: plus)
            i += j["months"]
            nach[i] += j["tax"]
        vor[-1] += netto
        nach[-1] += netto - steuer
        ohne = [r["rent"] + r["costs"] + r["reserve"] for r in monate]       # without the loans: the property alone
        ohne[0] -= gesamtinvest
        ohne[-1] += preis - kosten_vk
        kennzahlen["irr"] = _irr(vor)
        kennzahlen["irr_after_tax"] = _irr(nach)
        kennzahlen["irr_unlevered"] = _irr(ohne)
        rein, raus = sum(x for x in vor if x > 0), -sum(x for x in vor if x < 0)
        kennzahlen["equity_multiple"] = round(rein / raus, 2) if raus > 0.005 else None
    if afa_ende:
        kennzahlen["depreciation_end"] = afa_ende
    hinweise: List[str] = []
    for l in loans:
        if l.faelligkeit and l.faelligkeit_art == "open" and l.faelligkeit[0] <= end_year:
            rest = next((j["loans"][l.name]["balance_amount"] for j in jahre if j["year"] == l.faelligkeit[0]), 0.0)
            if abs(rest) > 0.5:
                hinweise.append(tr("s_s_faellig_02d_d_mit")
                                % (l.name, l.faelligkeit[1], l.faelligkeit[0], _eur(-rest)))
        if l.zinsbindung_bis and l.anschluss_zins is None and l.zinsbindung_bis[0] <= end_year:
            hinweise.append(tr("s_s_zinsbindung_endet_02d_d")
                            % (l.name, l.zinsbindung_bis[1], l.zinsbindung_bis[0]))
        cut = sorted(y for y, v in l.gekuerzt.items() if v > 0.005)
        if sum(l.gekuerzt[y] for y in cut) > 0.5:                          # one line a loan: its years and what was left out
            hinweise.append(tr("re_sondertilgung_gekuerzt") % (l.name, _eur(l.sonder_max or 0.0), _eur(sum(l.gekuerzt[y] for y in cut)),
                                                               str(cut[0]) if len(cut) == 1 else "%d–%d" % (cut[0], cut[-1])))
        if (vk_jahr and l.zinsbindung_bis and (vk_jahr, 12) < l.zinsbindung_bis and not vfe and jahre
                and abs(jahre[-1]["loans"][l.name]["balance_amount"]) > 0.5):
            hinweise.append(tr("re_verkauf_in_zinsbindung") % (vk_jahr, l.name, l.zinsbindung_bis[1], l.zinsbindung_bis[0]))
    if afa_ende:
        hinweise.append(tr("re_afa_endet") % (int(afa_ende[5:]), int(afa_ende[:4])))
    if jahre:
        worst = min(jahre, key=lambda j: j["cashflow_cumulative"])
        if worst["cashflow_cumulative"] < -0.5:
            hinweise.append(tr("s_kumulierter_cashflow_bis_d_negativ") % (worst["year"], _eur(worst["cashflow_cumulative"])))
    return {"inputs": o, "figures": kennzahlen, "years": jahre, "months": monate, "hints": hinweise,
            "loan_names": [l.name for l in loans], "loans_yearly": [l.name for l in loans if l.jaehrlich], "start": _mk(*start)}


def _irr(cfs: List[float]) -> Optional[float]:
    """Internal rate of return of payments a month apart, per year: (1 + r)^12 − 1. None without money put in first or without
    a rate that makes them 0."""
    if len(cfs) < 2 or cfs[0] >= 0:
        return None
    lo, hi = -0.5, 1.0                                # (−0.5 a month: −99.98 % a year; lower, 720 months leave what a number holds)

    def npv(r):                                       # (Horner: no powers -- hundreds of months)
        v, x = 1.0 / (1 + r), 0.0
        for cf in reversed(cfs):
            x = x * v + cf
        return x
    try:
        a, b = npv(lo), npv(hi)
        if not (math.isfinite(a) and math.isfinite(b)) or (a < 0) == (b < 0):
            return None
        for _ in range(100):
            mid = (lo + hi) / 2
            if (npv(mid) < 0) == (a < 0):
                lo = mid
            else:
                hi = mid
        r = (lo + hi) / 2
        return round((1 + r) ** 12 - 1, 4)
    except (OverflowError, ZeroDivisionError):
        return None


def _eur(v: float) -> str:
    s = "{:,.2f}".format(v).replace(",", "X").replace(".", ",").replace("X", ".").replace("-", "\u2212")
    return s


# ---------------------------------------------------------------------------
# Monatsreihen fuer die Planung (Bereich)
# ---------------------------------------------------------------------------

def planreihen(res: dict) -> dict:
    """Monatsreihen (JJJJ-MM -> Betrag, Vorzeichen wie im Kapitalfluss) fuer die Uebernahme in die Planung."""
    out = {"rent": {}, "costs": {}, "reserve": {}, "distribution": {}, "value": {}, "loans": {}}
    for r in res["months"]:
        mk = r["month"]
        out["rent"][mk] = r["rent"] + r["recoverable_costs"]
        out["costs"][mk] = r["costs"] - r["recoverable_costs"]
        out["reserve"][mk] = r["reserve"]
        out["value"][mk] = r["value"]
        for name, d in r["loans"].items():
            # (yearly: settled once a year on the balance of 1 January -- the plan carries it on from the account that way)
            x = out["loans"].setdefault(name, {"interest": {}, "repayment": {}, "balance_amount": {}, "yearly": name in (res.get("loans_yearly") or ())})
            x["interest"][mk] = d["interest"]
            x["repayment"][mk] = d["repayment"] + d["special_repayment"]
            x["balance_amount"][mk] = d["balance_amount"]
    # Ausschuettung: Jahresbetrag gleichmaessig auf die Monate des Jahres (vereinfachend)
    for j in res["years"]:
        n = j["months"] or 12
        for r in res["months"]:
            if int(r["month"][:4]) == j["year"]:
                out["distribution"][r["month"]] = round(j["distribution"] / n, 2)
    return out


# ---------------------------------------------------------------------------
# Excel-Export
# ---------------------------------------------------------------------------

# the steps of the sensitivity: how far each assumption moves (its unit: pp = percentage points on the rate as given, abs = the
# value itself, rel = % of the value as given, factor = the sale factor itself)
SENS_STEPS = {"followup": (-1, 0, 1, 2, 3), "vacancy": (0, 5, 10, 20), "rent": (-2, -1, 0, 1, 2),
              "appreciation": (-2, -1, 0, 1, 2), "price_factor": (-4, -2, 0, 2, 4), "price": (-10, -5, 0, 5, 10)}


def _sens_figures(o: dict, heute: Optional[date]) -> dict:
    try:
        r = berechne(o, heute)
    except ValueError:                                   # (a step the inputs do not allow: no figures, the others stand)
        return {"irr": None, "irr_after_tax": None, "equity_multiple": None, "cashflow_total": None}
    K, J = r["figures"], r["years"]
    # the cash flow before tax and distribution: with them a dearer loan would look better (less result, less paid out)
    return {"irr": K.get("irr"), "irr_after_tax": K.get("irr_after_tax"), "equity_multiple": K.get("equity_multiple"),
            "cashflow_total": round(sum(j["cashflow_pre_tax"] for j in J), 2) if J else None}


def sensitivitaet(obj: dict, heute: Optional[date] = None) -> List[dict]:
    """How the returns move when one assumption moves and the others stay as given: the follow-up rate of every loan whose fixed
    rate ends within the horizon, the vacancy, the rent's yearly increase (index or fixed), the exit (the sale factor if one is
    given, else the appreciation), the purchase price (the loans as given: the equity takes the difference). Each row: its steps,
    each with IRR before and after tax, the multiple and the cash flow before tax summed over the horizon (rent, costs, reserve,
    interest, repayments: no tax, no distribution, no proceeds); the step as given marked."""
    o = normalize(obj)
    pruefe(o)
    heute = heute or date.today()
    start = _d(o.get("transfer_date")) or heute
    end_year = start.year + max(1, min(60, int(_f(o.get("horizon_years"), 25)))) - 1
    rows: List[dict] = []

    def row(key: str, unit: str, given: float, steps, apply, value=None) -> None:
        out = []
        for s in steps:
            x = copy.deepcopy(o)
            apply(x, s)
            out.append(dict({"step": s, "value": value(s) if value else None, "base": s == given}, **_sens_figures(x, heute)))
        rows.append({"key": key, "unit": unit, "steps": out})

    ending = [i for i, l in enumerate(o["loans"]) if _d(l.get("fixed_rate_until")) and _d(l.get("fixed_rate_until")).year <= end_year
              and _f(l.get("amount")) > 0]
    if ending:
        def followup(x, s):
            for i in ending:
                l = x["loans"][i]
                was = l.get("followup_rate_percent")
                l["followup_rate_percent"] = max(0.0, (_f(l.get("interest_percent")) if was in (None, "") else _f(was)) + s)
        one = o["loans"][ending[0]]
        was = _f(one.get("interest_percent")) if one.get("followup_rate_percent") in (None, "") else _f(one.get("followup_rate_percent"))
        row("followup", "pp", 0, SENS_STEPS["followup"], followup, (lambda s: max(0.0, round(was + s, 4))) if len(ending) == 1 else None)
    leer = _f(o["rent"].get("vacancy_percent"))
    row("vacancy", "abs", leer, sorted(set(SENS_STEPS["vacancy"]) | {leer}),
        lambda x, s: x["rent"].__setitem__("vacancy_percent", s), lambda s: s)
    ix = o["rent"]["index"]
    field = {"cpi": "cpi_increase_percent", "percent": "increase_percent"}.get(ix.get("kind"))
    if field:
        def rent(x, s):
            x["rent"]["index"][field] = _f(ix.get(field)) + s
        row("rent", "pp", 0, SENS_STEPS["rent"], rent, lambda s: round(_f(ix.get(field)) + s, 4))
    faktor = _f((o.get("sale") or {}).get("price_factor"))
    if faktor > 0:
        row("price_factor", "factor", faktor, sorted({max(0.5, faktor + s) for s in SENS_STEPS["price_factor"]}),
            lambda x, s: x["sale"].__setitem__("price_factor", s), lambda s: s)
    else:
        row("appreciation", "pp", 0, SENS_STEPS["appreciation"],
            lambda x, s: x.__setitem__("appreciation_percent", _f(o.get("appreciation_percent")) + s),
            lambda s: round(_f(o.get("appreciation_percent")) + s, 4))
    kp = _f(o.get("purchase_price"))
    if kp > 0:
        row("price", "rel", 0, SENS_STEPS["price"], lambda x, s: x.__setitem__("purchase_price", round(kp * (1 + s / 100.0), 2)),
            lambda s: round(kp * (1 + s / 100.0), 2))
    return rows


def sheets(res: dict):
    from excel import Sheet
    o, K, J = res["inputs"], res["figures"], res["years"]
    notes = {k: v.strip() for k, v in (o.get("notes") or {}).items() if isinstance(v, str)}
    rent, costs, index, vk = o["rent"], o["costs"], o["rent"]["index"], o.get("sale") or {}
    choice = lambda v, **names: tr(names[v]) if v in names else v
    steady = lambda v: choice(v or "none", cpi="mit_vpi", percent="fester_satz", none="keine_wahl")
    kind = index.get("kind") or "cpi"
    inputs = []

    def row(label: str, value: Any, path: str = "") -> None:
        inputs.append([label, value, notes.pop(path, "") if path else ""])

    row(tr("re_objekt"), o.get("name"))
    row(tr("re_art"), choice(o.get("kind"), commercial="gewerbe", housing="wohnen"), "kind")
    for label, path in (("flaeche_m2", "area_sqm"), ("re_einheiten", "units")):
        row(tr(label), o.get(path) if o.get(path) not in (None, "") else "", path)
    row(tr("s_uebergang"), o.get("transfer_date"), "transfer_date")
    row(tr("horizont_jahre"), o.get("horizon_years") or 25, "horizon_years")
    row(tr("re_kaufpreis"), _f(o.get("purchase_price")), "purchase_price")
    for label, k in (("re_grunderwerbsteuer_pct", "transfer_tax_percent"), ("re_notar", "notary"), ("re_grundbuch", "land_register"), ("re_makler", "broker_fee"),
                     ("re_sonstige_nebenkosten", "other_depreciation"), ("re_sofort_abziehbare_nebenkosten", "immediately_deductible")):
        row(tr(label), _f(o["closing_costs"].get(k)), "closing_costs." + k)
    row(tr("re_nebenkosten_afa_basis"), K["closing_costs"])
    row(tr("re_gesamtinvestition"), K["total_investment"])
    row(tr("re_eigenkapital"), K["equity"])
    row(tr("s_gebaeudeanteil"), _f(o.get("building_share_percent")), "building_share_percent")
    if o.get("remaining_life_years") not in (None, "", 0, "0"):
        row(tr("re_restnutzungsdauer"), _f(o.get("remaining_life_years")), "remaining_life_years")
    row(tr("re_afa_satz_pct"), K["depreciation_rate"], "depreciation_percent")
    row(tr("re_afa_basis"), K["depreciation_base"])
    row(tr("re_afa_p_a"), K["depreciation_year"])
    row(tr("re_nettokaltmiete_monat"), _f(rent.get("net_rent_month")), "rent.net_rent_month")
    row(tr("re_umlage_monat"), _f(rent.get("utilities_month")), "rent.utilities_month")
    row(tr("re_leerstand_pct"), _f(rent.get("vacancy_percent")), "rent.vacancy_percent")
    row(tr("anpassung"), choice(kind, cpi="indexmiete_vpi", percent="feste_steigerung_p_a", none="keine_wahl"), "rent.index.kind")
    for label, k, of in (("re_vpi_basis", "cpi_base", "cpi"), ("re_vpi_aktuell", "cpi_current", "cpi"), ("re_vpi_annahme_pct", "cpi_increase_percent", "cpi"),
                         ("re_weitergabe_faktor", "factor", "cpi"), ("re_schwelle_pct", "threshold_percent", "cpi"), ("re_mietsteigerung_pct", "increase_percent", "percent")):
        if kind == of or (k == "cpi_increase_percent" and costs.get("increase") == "cpi"):
            row(tr(label), _f(index.get(k)), "rent.index." + k)
    row(tr("s_kosten_nicht_umlagefaehig_p_a"), _f(costs.get("non_recoverable_pa")), "costs.non_recoverable_pa")
    inputs += [[tr("re_kostenposten_n") % (x.get("name") or ""), _f(x.get("amount_pa")), x.get("note") or ""] for x in costs.get("items") or [] if isinstance(x, dict)]
    row(tr("re_ruecklage_p_a"), _f(costs.get("reserve_pa")), "costs.reserve_pa")
    row(tr("re_kostensteigerung"), steady(costs.get("increase")), "costs.increase")
    if costs.get("increase") == "percent":
        row(tr("re_kostensteigerung_pct"), _f(costs.get("increase_percent")), "costs.increase_percent")
    row(tr("re_wertentwicklung_pct_p_a"), _f(o.get("appreciation_percent")), "appreciation_percent")
    row(tr("s_ausschuettung_des_ergebnisses"), _f(o.get("distribution_percent")), "distribution_percent")
    row(tr("steuererstattung_im_cashflow"), tr("ja") if o.get("tax_refund_in_cashflow") else tr("nein"), "tax_refund_in_cashflow")
    row(tr("re_verkaufsjahr"), vk.get("year") or "", "sale.year")
    row(tr("re_verkaufskosten_pct"), _f(vk.get("costs_percent")), "sale.costs_percent")
    row(tr("re_verkaufsfaktor"), vk.get("price_factor") or "", "sale.price_factor")
    row(tr("re_vorfaelligkeit"), _f(vk.get("prepayment_penalty")), "sale.prepayment_penalty")
    row(tr("re_verkauf_steuer"), tr("re_verkauf_steuer_always") if vk.get("tax_rule") == "always" else tr("re_verkauf_steuer_private"), "sale.tax_rule")
    for l in o.get("loans") or []:
        inputs.append([tr("re_darlehen_n") % l.get("name"), tr("s_s_s_s_annuitaet_s") % (
            _f(l.get("amount")), _f(l.get("interest_percent")), choice(l.get("kind") or "annuity", annuity="annuitaet", repayment="tilgungsdarlehen", bullet="endfaellig"),
            l.get("annuity_month") or "", l.get("repayment_month") or "", l.get("special_repayment_month") or "",
            l.get("special_repayment_from") or "", l.get("fixed_rate_until") or "", l.get("followup_rate_percent") or "",
            choice(l.get("settlement") or "monthly", monthly="monatlich_bank", yearly="jaehrlich_stand_1_1"))
            + tr("re_darlehen_mehr") % (l.get("repayment_free_until") or "–", l.get("special_repayment_max_pa") or "–", l.get("followup_repayment_percent") or "–"), l.get("note") or ""])
    for g in o.get("partners") or []:
        inputs.append([tr("re_gesellschafter_n") % g.get("name") + (" (%s)" % tr("re_ich") if g.get("me") is True else ""),
                       tr("s_s_steuersatz_s") % (_f(g.get("share_percent")), _f(g.get("tax_rate_percent"))), ""])
    kz = [[k, v] for k, v in K.items() if not isinstance(v, (list, dict))]
    names = res["loan_names"]
    head = [tr("re_jahr"), tr("re_monate"), tr("re_miete"), tr("re_umlage"), tr("re_kosten"), tr("s_ruecklage"), tr("re_zinsen"), tr("re_tilgung"), tr("re_sondertilgung"), tr("re_afa"), tr("re_sofort_abziehbar"), tr("re_ergebnis"), tr("re_steuer"), tr("re_ergebnis_n_st"),
            tr("s_ausschuettung_2"), tr("re_cashflow"), tr("re_cashflow_kum"), tr("re_vermoegensaufbau"), tr("re_ek_rendite"), tr("re_restschuld"), tr("re_objektwert"), tr("re_ek_im_objekt"), tr("re_dscr"), tr("re_nkm_monat"), tr("re_vpi"),
            tr("re_cashflow_vor_steuer"), tr("re_ltv")]
    for n in names:
        head += [n + " " + tr("re_zins"), n + " " + tr("re_tilgung"), n + " " + tr("x_saldo")]
    rows = []
    for j in J:
        r = [j["year"], j["months"], j["rent"], j["recoverable_costs"], j["costs"], j["reserve"], j["interest"], j["repayment"], j["special_repayment"], j["depreciation"], j["immediately_deductible"], j["result"], j["tax"],
             j["result_after_tax"], j["distribution"], j["cashflow"], j["cashflow_cumulative"], j["wealth_build"], j["return_on_equity"], j["remaining_debt"], j["value"], j["equity_property"], j["dscr"], j["net_rent_monthly"], j["cpi"],
             j["cashflow_pre_tax"], j["ltv"]]
        for n in names:
            d = j["loans"][n]
            r += [d["interest"], d["repayment"], d["balance_amount"]]
        rows.append(r)
    mhead = [tr("re_monat"), tr("re_miete"), tr("re_umlage"), tr("re_kosten"), tr("s_ruecklage"), tr("re_zinsen"), tr("re_tilgung"), tr("re_sondertilgung"), tr("re_afa"), tr("re_restschuld"), tr("re_objektwert")]
    mrows = [[m["month"], m["rent"], m["recoverable_costs"], m["costs"], m["reserve"], m["interest"], m["repayment"], m["special_repayment"], m["depreciation"], m["remaining_debt"], m["value"]] for m in res["months"]]
    return [Sheet(tr("re_eingaben"), [tr("re_parameter"), tr("re_wert"), tr("im_notiz")], inputs, widths=[34, 80, 60], freeze="A2"),
            Sheet(tr("re_kennzahlen"), [tr("re_kennzahl"), tr("re_wert")], kz, widths=[34, 20], freeze="A2"),
            Sheet(tr("re_jahre"), head, rows, widths=[8] + [12] * (len(head) - 1), freeze="B2"),
            Sheet(tr("re_monate"), mhead, mrows, widths=[10] + [12] * (len(mhead) - 1), freeze="B2")]
