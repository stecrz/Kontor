"""Your planning (plan.json) hangs on names: a row of the cash flow is called after its account, its area or its property
(report.classify), a loan's terms and an account's growth stand under the account's name. Renamed in MoneyMoney (an area or
a property: in Kontor), its rules and values were no row's any more -- gone from the plan without a word. So plan.json keeps
beside them, per area, which names they are written in, by id (NAMES), and every new report moves what is called differently
now. Kept in that one file, saved in one go with what is moved: moved once and never twice (two names swapped would swap
back), and a backup from before the renaming follows as well.

A category renamed or moved in MoneyMoney: core.follow_plan."""
from typing import Any, Callable, Dict, List, Set, Tuple

NAMES = "names"                                          # in plan.json, beside "areas"
# what follows an account's name in its rows, by section (report.classify): "X / Zinsen" stands under financing alone -- another
# account may be called just that, and its rows stand under investing and valuation
OWN_ROWS = {"investing": ("", " / Rückzahlung"), "financing": (" / Tilgung", " / Zinsen", " / Aufnahme"),
            "valuation": ("", " / Anfangssaldo", " / Korrektur Kontostand", " / unbekannt")}
BETWEEN = "Einlage/Entnahme %s"                          # money to and from another area; " / <account>": booked against that one
BETWEEN_ROWS = ("", " / Aufnahme", " / Tilgung")
FOREIGN = "Fremdwährung "                                # into an account in another currency
PROPERTY = {"income": "%s · Miete", "expenses": "%s · Kosten"}
CHOSEN = " → "                                           # "<category> → <account>": the account you chose for a recipient
ACCOUNT_SECTIONS = ("investing", "financing", "valuation")
PARTS = ("rows", "loans", "appreciation")                # what of an area's planning hangs on names


def _dict(v: Any) -> dict:
    return v if isinstance(v, dict) else {}


def _accounts(area: Any) -> List[dict]:
    return [r for r in _dict(_dict(area).get("balance")).get("rows") or [] if isinstance(r, dict) and not r.get("group") and r.get("id") and r.get("name")]


def _rows(area: Any) -> List[Tuple[str, dict]]:
    return [(s["name"], z) for s in _dict(_dict(area).get("cashflow")).get("sections") or [] for z in s.get("rows") or []]


def names_of(dataset: Any) -> Dict[str, dict]:
    """The names a report's rows are written in, by id, per area: its accounts' [name in its rows (report.row_names), name, path],
    the areas', the properties' and the names of accounts in another currency. An area whose report failed: not in it."""
    ds = _dict(dataset)
    areas = {str(k): str(v) for k, v in _dict(ds.get("area_names")).items() if v}
    props = {str(p["id"]): str(p["name"]) for p in ds.get("real_estate") or [] if isinstance(p, dict) and p.get("id") and p.get("name")}
    return {str(b): {"accounts": {str(r["id"]): [str(r.get("row_name") or r["name"]), str(r["name"]), str(r.get("path") or r["name"])] for r in _accounts(a)},
                     "areas": {k: v for k, v in areas.items() if k != str(b)}, "properties": props,
                     "foreign": {str(z["account"]): z["row"][len(FOREIGN):] for _s, z in _rows(a) if z.get("account") and str(z.get("row")).startswith(FOREIGN)}}
            for b, a in _dict(ds.get("areas")).items() if isinstance(a, dict) and "error" not in a}


def _read(kept: Any) -> Dict[str, dict]:
    """The names plan.json keeps, as names_of gives them (a file changed by hand: what is not in form is none)."""
    texts = lambda v: {str(k): x for k, x in _dict(v).items() if isinstance(x, str) and x}
    return {str(b): {"accounts": {str(u): n for u, n in _dict(a.get("accounts")).items() if isinstance(n, list) and len(n) == 3 and all(isinstance(x, str) and x for x in n)},
                     "areas": texts(a.get("areas")), "properties": texts(a.get("properties")), "foreign": texts(a.get("foreign"))}
            for b, a in _dict(kept).items() if isinstance(a, dict)}


def _row_moves(old: dict, new: dict) -> Dict[Tuple[str, str], str]:
    """(section, row's old name) -> its name now, for the rows called after an account, an area or a property. A name that stood
    for two that are called differently now does not say which was meant: not in it."""
    found: Dict[Tuple[str, str], Set[str]] = {}

    def add(was: str, now: str, sections: Tuple[str, ...] = ACCOUNT_SECTIONS) -> None:
        for s in sections:
            found.setdefault((s, was), set()).add(now)

    def both(kind: str) -> List[Tuple[Any, Any]]:
        return [(n, new[kind][i]) for i, n in old[kind].items() if i in new[kind]]
    mine = [(a[0], b[0]) for a, b in both("accounts")]
    for a, b in mine:
        for section, tails in OWN_ROWS.items():
            for tail in tails:
                add(a + tail, b + tail, (section,))
    for a, b in both("areas"):
        add(BETWEEN % a, BETWEEN % b)
        for x, y in mine:
            for tail in BETWEEN_ROWS:
                add("%s / %s%s" % (BETWEEN % a, x, tail), "%s / %s%s" % (BETWEEN % b, y, tail))
    for a, b in both("foreign"):
        add(FOREIGN + a, FOREIGN + b)
    for a, b in both("properties"):
        for section, form in PROPERTY.items():
            add(form % a, form % b, (section,))
    return {k: next(iter(v)) for k, v in found.items() if len(v) == 1}


def _move_rows(rows: dict, old: dict, new: dict, categories: Set[str]) -> bool:
    """The rows' rules and values under their names now. categories: the new report's rows called after a category -- where one has
    an account's old name, the entry is as much its own and stays; where it has the new one, its own entry is not replaced."""
    moves = _row_moves(old, new)
    chosen = sorted(((CHOSEN + n[0], CHOSEN + new["accounts"][u][0]) for u, n in old["accounts"].items()
                     if u in new["accounts"] and n[0] != new["accounts"][u][0]), key=lambda x: -len(x[0]))

    def to(key: str) -> str:
        section, _, row = str(key).partition("/")
        now = None if key in categories else moves.get((section, row))
        if now is None and section == "investing":
            now = next((row[:-len(a)] + b for a, b in chosen if row.endswith(a) and len(row) > len(a)), None)
        there = key if now is None else "%s/%s" % (section, now)
        return key if there in categories and there in rows and CHOSEN not in there else there
    moved = {to(k): v for k, v in rows.items() if to(k) != k}
    if not moved:
        return False
    out: Dict[str, Any] = {}                             # each at its place, all at once: what moves to a name wins over what is left there
    for k, v in rows.items():
        if to(k) != k:
            out[to(k)] = moved[to(k)]
        elif k not in moved:
            out[k] = v
    rows.clear()
    rows.update(out)
    return True


def _copy(v: Any) -> Any:
    return dict(v) if isinstance(v, dict) else v


def _move_loans(loans: dict, was: dict, now: dict, debts: Set[str]) -> bool:
    """A loan's terms stand under the name of its rows (report.row_names), once under its account's name, shared by the loans of
    one name: now under the name each one's rows have."""
    names: Dict[str, List[str]] = {}
    for k in loans:
        held = [u for u in was if u in now and was[u][0] == k] or [u for u in was if u in now and was[u][1] == k]
        names[k] = [now[u][0] for u in ([u for u in held if u in debts] or held)]
    out = {k: v for k, v in loans.items() if not names[k]}                                      # (no account's: as they stand)
    for k, v in loans.items():
        for name in names[k]:
            if name == k or name not in names.get(name, ()):                                    # (another loan's own terms stay)
                out[name] = _copy(v)
    if out == loans:
        return False
    loans.clear()
    loans.update(out)
    return True


def _move_growth(growth: dict, was: dict, now: dict) -> bool:
    """An account's growth (or its link to an area) stands under its id, once also under its name or path: from a renaming on under
    its id, where nothing has to follow any more -- also once another account is called so too: it would grow with it. By its
    name first, then its path, as the report reads it (apply_plan)."""
    done: Set[str] = set()
    changed = False
    for at in (1, 2):
        for k in [k for k in growth if k not in was]:
            held = [u for u in was if u in now and was[u][at] == k]
            if held and set(held) != {u for u in now if now[u][at] == k}:           # (called differently now, or another account took its name: never that one's)
                v = growth.pop(k)
                for u in held:
                    if u not in done:
                        growth[u] = _copy(v)
                        done.add(u)
                changed = True
    return changed


def follow(plan: Any, before: Any, now: Any) -> bool:
    """plan (plan.json) in the names of the report just built (now: its dataset; before: the last one's, for planning saved before
    plan.json kept its names). True when it is to be saved."""
    areas = _dict(_dict(plan).get("areas"))
    named = {b for b, a in areas.items() if any(isinstance(_dict(a).get(p), dict) and a[p] for p in PARTS)}
    if not named:                                        # nothing hangs on a name
        return isinstance(plan, dict) and plan.pop(NAMES, None) is not None
    kept, new = _read(plan.get(NAMES)), names_of(now)
    last: Dict[str, dict] = names_of(before) if named - set(kept) else {}
    names: Dict[str, dict] = {}
    changed = False
    for b in sorted(named):
        old = kept.get(b) or last.get(b)
        if b not in new:                                 # its report failed: as it stands, with the names it stands in
            if old:
                names[b] = old
            continue
        # (what this report does not have keeps its last name -- an account gone and back later under another one is still known)
        names[b] = {kind: dict((old or {}).get(kind) or {}, **n) for kind, n in new[b].items()}
        if not old or old == new[b]:
            continue
        ds, area = now["areas"][b], areas[b]
        categories = {"%s/%s" % (s, z.get("row")) for s, z in _rows(ds) if z.get("kind") in ("category", "capital_income")}
        debts = {str(r["id"]) for r in _accounts(ds) if r.get("role") in ("liabilities", "receivables")}
        moves: Dict[str, Callable[[dict], bool]] = {
            "rows": lambda d: _move_rows(d, old, new[b], categories),
            "loans": lambda d: _move_loans(d, old["accounts"], new[b]["accounts"], debts),
            "appreciation": lambda d: _move_growth(d, old["accounts"], new[b]["accounts"])}
        for part, move in moves.items():
            if isinstance(area.get(part), dict) and move(area[part]):
                changed = True
    if names != plan.get(NAMES):
        plan[NAMES] = names
        changed = True
    return changed
