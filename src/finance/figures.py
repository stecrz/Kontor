"""A company's key figures out of its trial balances and income statements: revenue, gross profit, EBITDA, liquidity, working capital, debt
-- for any stretch of months the files together prove, each with its parts, the files it comes from and what is still open.

Pure arithmetic on whole cents, nothing guessed. What was earned from one month to another is the difference of two states: every
statement says the difference between the month it begins with and the one it ends with. So a month alone is October's list less
September's, and the last twelve months are this year so far + last year - last year so far. What no chain of files reaches is
unknown, never extrapolated. No connection, no file."""
from __future__ import annotations

from collections import deque
from typing import Dict, List, Optional, Tuple

# The figures, in the order they are shown: of a stretch of time, and of a day. Each is the sum of its parts, every part in its own direction (a
# cost negative).
FLOWS = ("revenue", "gross", "ebitda", "result")
STOCKS = ("liquidity", "working_capital", "net_debt", "equity")


def of_statement(st: dict) -> Dict[str, Dict[str, int]]:
    """What a trial balance says was earned from its first month to its last (statement.build, total cost method), in cents: {figure: {part:
    cents}}. Taxes that are none on income (on cars, on land) are costs of the business: they lower the EBITDA."""
    p = st["posts"].get
    some = lambda keys: {k: p(k, 0) for k in keys if p(k, 0)}
    out = {"revenue": {"revenue": p("revenue", 0)}, "gross": {"revenue": p("revenue", 0), **some(("stock_change", "own_work", "material"))}}
    gross = sum(out["gross"].values())
    out["ebitda"] = {"gross": gross, **some(("other_income", "personnel", "write_current", "other_expense", "other_tax"))}
    ebitda = sum(out["ebitda"].values())
    parts = {"depreciation": p("depreciation", 0), "finance": sum(p(k, 0) for k in ("invest_income", "interest_income", "write_financial", "interest_expense", "transfer")), "income_tax": p("income_tax", 0)}
    out["result"] = {"ebitda": ebitda, **{k: v for k, v in parts.items() if v}}
    return out


def of_income(r: dict, i: int) -> Dict[str, Dict[str, int]]:
    """The same from a column of a short-term income statement (accounting_files.read, "bwa"; costs positive there): only from what it prints,
    or what follows from it -- a line it does not print is nothing only where the column's own sums add up. EBITDA = the operating
    result + the depreciation in it; what is neutral stands apart there, and is not in it."""
    v = {e["key"]: e["v"][i] for e in r["rows"] if e["key"] and i < len(e["v"]) and e["v"][i] is not None}
    whole = bool(r["cols"][i].get("ok")) and not r["cols"][i].get("wrong")
    got = lambda k: v.get(k, 0 if whole else None)
    out: Dict[str, Dict[str, int]] = {}
    revenue = v.get("revenue", v.get("output") if whole and "output" in v and not v.get("stock") and not v.get("own_work") else None)
    if revenue is not None:
        out["revenue"] = {"revenue": revenue}
    gross = v.get("gross")
    if gross is None and revenue is not None and whole and "material" in v:
        gross = revenue + v.get("stock", 0) + v.get("own_work", 0) - v["material"]
    if gross is not None:
        parts = {"revenue": revenue, "stock_change": got("stock"), "own_work": got("own_work"), "material": None if got("material") is None else -got("material")}
        out["gross"] = {k: x for k, x in parts.items() if x} if None not in parts.values() and sum(parts.values()) == gross else {"gross": gross}
    worked, spent = v.get("operating"), got("depreciation")
    if worked is not None and spent is not None:
        ebitda, income, costs = worked + spent, got("other_operating"), v.get("costs")
        parts = {"gross": gross, "other_income": income, "costs": None if costs is None else spent - costs}
        out["ebitda"] = {k: x for k, x in parts.items() if x or k == "gross"} if None not in parts.values() and sum(parts.values()) == ebitda else {"ebitda": ebitda}
        if v.get("result") is not None:
            tax = got("income_tax")
            parts = {"ebitda": ebitda, "depreciation": -spent, "income_tax": -(tax or 0)}
            parts["neutral"] = v["result"] - sum(parts.values())
            out["result"] = {k: x for k, x in parts.items() if x or k == "ebitda"}
    if "result" not in out and v.get("result") is not None:
        out["result"] = {"result": v["result"]}
    return out


def of_balance(st: dict) -> Dict[str, Dict[str, int]]:
    """What a trial balance says there is at its end: {figure: {part: cents}}; "total" the balance sheet's sum. Liquidity as DRS 21 has it: cash
    and banks, less what an account is overdrawn. Working capital of the trade: stock and claims on customers, less their advances and what
    is owed to suppliers. Net debt: bonds, banks and other loans, less cash and securities; what is owed to partners and companies of the group
    stands beside it ("beside"), as it may be capital in all but name."""
    p = st["posts"].get
    over = sum(-a["b"] for a in st["accounts"] if a["post"] == "loans_bank" and a.get("by_side") == "bank")
    some = lambda parts: {k: v for k, v in parts.items() if v}
    return {"liquidity": {"cash": p("cash", 0), **some({"overdraft": -over})},
            "working_capital": some({"stock": p("stock", 0), "receivables": p("receivables", 0), "advances": -p("advances", 0), "payables": -p("payables", 0)}),
            "net_debt": some({"bonds": p("bonds", 0), "loans_bank": p("loans_bank", 0), "loans_other": p("loans_other", 0), "cash": -p("cash", 0), "securities": -p("securities", 0)}),
            "equity": {"equity": st["equity"]}, "total": {"total": st["assets"]}, "beside": some({"payables_partners": p("payables_partners", 0), "payables_group": p("payables_group", 0)})}


def month_no(m: str) -> int:
    return int(m[:4]) * 12 + int(m[5:]) - 1


def month_of(n: int) -> str:
    return "%04d-%02d" % (n // 12, n % 12 + 1)


class Months:
    """What was earned between the ends of months, out of every statement there is. add(from, to, kind, source, figures); between(from, to)."""

    def __init__(self) -> None:
        self.steps: List[dict] = []

    def add(self, lo: str, hi: str, kind: str, source: str, figures: Dict[str, Dict[str, int]]) -> None:
        self.steps.append({"a": month_no(lo), "b": month_no(hi) + 1, "kind": kind, "source": source, "figures": figures})

    def between(self, lo: str, hi: str, key: str, ways: Tuple[Tuple[str, ...], ...] = (("susa",), ("bwa",), ("susa", "bwa"))) -> Optional[dict]:
        """{"v", "parts", "of": [(source, +1 | -1)], "mixed"}: a figure from the first month to the last, by the shortest chain of statements --
        of trial balances alone, else of income statements alone, else of both. The two draw the line between operating and neutral differently
        (said: "mixed"): an EBITDA of both is put together from whole stretches of the one and of the other, never the one less the other --
        what is neutral of nine months would stand in the tenth. None: the files do not say it."""
        a, b = month_no(lo), month_no(hi) + 1
        for kinds in ways:
            chain = self._stretches(a, b, key, kinds) if len(kinds) > 1 else self._chain(a, b, key, kinds)
            apart = chain is not None
            if chain is None and len(kinds) > 1 and key != "ebitda":
                chain = self._chain(a, b, key, kinds)
            if chain is not None:
                parts: Dict[str, int] = {}
                for step, sign in chain:
                    for k, v in step["figures"][key].items():
                        parts[k] = parts.get(k, 0) + sign * v
                if not apart and key == "result":        # (the EBITDA in it would be such a one)
                    parts = {"result": sum(parts.values())}
                return {"v": sum(parts.values()), "parts": parts, "of": [(x["source"], sign) for x, sign in sorted(chain, key=lambda s: (-s[1], -s[0]["b"]))], "mixed": len({x["kind"] for x, _ in chain}) > 1,
                        "kind": chain[0][0]["kind"]}
        return None

    def _stretches(self, a: int, b: int, key: str, kinds: Tuple[str, ...]) -> Optional[List[Tuple[dict, int]]]:
        """From a to b in stretches one after the other, each by statements of one kind alone; the fewest statements in all."""
        best: Dict[int, List[Tuple[dict, int]]] = {a: []}
        ends = {x for s in self.steps if key in s["figures"] for x in (s["a"], s["b"])}
        for at in sorted({a} | {x for x in ends if a < x < b}):
            for kind in kinds if at in best else ():
                came = self._reach(at, key, (kind,))
                for there in [x for x in came if at < x <= b]:
                    chain = best[at] + self._back(came, at, there)
                    if there not in best or len(chain) < len(best[there]):
                        best[there] = chain
        return best.get(b)

    def _chain(self, a: int, b: int, key: str, kinds: Tuple[str, ...]) -> Optional[List[Tuple[dict, int]]]:
        came = self._reach(a, key, kinds)
        return self._back(came, a, b) if b in came else None

    @staticmethod
    def _back(came: Dict[int, Tuple[int, dict, int]], a: int, b: int) -> List[Tuple[dict, int]]:
        out = []
        while b != a:
            b, step, sign = came[b]
            out.append((step, sign))
        return out[::-1]

    def _reach(self, a: int, key: str, kinds: Tuple[str, ...]) -> Dict[int, Tuple[int, dict, int]]:
        """Every month's end that statements of these kinds join with a, by the fewest of them: {end: (the end before it, statement, sign)}."""
        came: Dict[int, Tuple[int, dict, int]] = {}
        todo, seen = deque([a]), {a}
        while todo:
            at = todo.popleft()
            for step in self.steps:
                if key not in step["figures"] or step["kind"] not in kinds:
                    continue
                for here, there, sign in ((step["a"], step["b"], 1), (step["b"], step["a"], -1)):
                    if here == at and there not in seen:
                        seen.add(there); came[there] = (at, step, sign); todo.append(there)
        return came


def margin(part: Optional[int], whole: Optional[int]) -> Optional[float]:
    """A share in percent, one digit; None without a whole above nothing."""
    return None if part is None or not whole or whole <= 0 else round(100 * part / whole + 0.0, 1)


def times(debt: Optional[int], ebitda: Optional[int]) -> Optional[float]:
    """Net debt as a multiple of a year's EBITDA; None where there is no debt, or nothing earned to pay it with."""
    return None if debt is None or ebitda is None or debt <= 0 or ebitda <= 0 else round(debt / ebitda, 1)
