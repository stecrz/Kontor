#!/usr/bin/env python3
"""Whether a change that must not change anything (faster, tidier) really changes nothing: the program before (a commit, by
default origin/main) and the one here answer the same questions on the same made-up worlds -- the report, the bookings behind
each figure, every request the pages read with, every Excel file -- first as they are, then after each of a few changes (a
booking arrives, a category is assigned, a setting changes). Every difference is named; to the cent, in fact to a millionth.

    ~/kontor-venv/bin/python .claude/tools/same.py                      twelve random worlds and a small large one, about a minute
    … same.py --seeds 100-160 --base 3f2a9c1                           other worlds, another state before
    … same.py --large 20000                                            the large world (tests/large_world.py) with so many bookings

Worlds and questions are always the ones of the state here (its tests/ stands in for the older one's)."""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# what differs from run to run without a figure being another: when something was made, how long it took
CLOCK = re.compile(r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d(:\d\d(\.\d+)?)?|%s[^\s\"]*" % re.escape(tempfile.gettempdir()))     # (... and where its data lie)
RUNS = {"created", "as_of", "duration", "ledger_time", "took", "uptime", "pid", "port", "memory", "last_seen", "generated", "log", "time", "csrf",
        "version"}


def plain(x):
    if isinstance(x, dict):
        return {k: plain(v) for k, v in x.items() if k not in RUNS}
    if isinstance(x, list):
        return [plain(v) for v in x]
    return CLOCK.sub("(clock)", x) if isinstance(x, str) else x


def sheet(raw: bytes):
    """An Excel file as its parts' texts."""
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        return {n: CLOCK.sub("(clock)", z.read(n).decode("utf-8", "replace")) for n in sorted(z.namelist())}


def answers(run, w, requests):
    out = {}
    ds = run.app.dataset()
    info = {"today": w.today.isoformat(), "areas": list(ds.get("areas") or {}) * 3, "accounts": [a["uuid"] for a in w.accounts if not a["group"]],
            "properties": [str(p.get("id")) for p in run.app.config.get("real_estate") or []]}
    if info["areas"] and info["accounts"]:
        info["account"] = info["accounts"][0]
        info["properties"] = info["properties"] or ["none"]
        for path in requests(info):
            if path in ("/api/status", "/api/help"):                 # (what the service does and the manual, no figures)
                continue
            for one in ([path.replace(info["properties"][0], p) for p in info["properties"]] if "/api/properties/" in path else [path]):
                code, raw = run.call(one, raw=True)
                out[one] = [code, sheet(raw) if raw[:2] == b"PK" else plain(json.loads(raw)) if raw[:1] in b"{[" else raw.decode("utf-8", "replace")]
    for f in ("dataset.json", "cf-ids.json", "transactions.json"):
        out[f] = plain(run.app.store.load(f, None))
    return out


def child(args) -> None:
    """One state of the program: its answers, a line of JSON per world and step."""
    sys.path.insert(0, os.path.join(args.child, "tests"))
    import data_worlds as D
    import test_data_worlds as T
    from large_world import LargeWorld, requests
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    for name in args.worlds.split(","):
        w = LargeWorld(int(name[5:]), 36, small=True) if name.startswith("large") else D.World(seed=int(name)) if name.isdigit() else D.World(name)
        run = T.Running(w)
        run.app.price_refresh_soon = lambda: None
        try:
            def say(step):
                run.wait_report()
                out.write(json.dumps([name, step, answers(run, w, requests)], sort_keys=True) + "\n")
                out.flush()
            say("as it is")
            if w.txs:
                t = max(w.txs, key=lambda x: (x["bookingDate"], x["id"]))
                more = dict(t, id=max(x["id"] for x in w.txs) + 1, name="Neuzugang", amount=[-12.34, t["amount"][1]] if isinstance(t["amount"], (list, tuple)) else -12.34)
                w.txs.append(more)
                run.app.do_run(False, False, full=False)
                run.app.rebuild_report(wait=True)
                say("a booking more")
            cats = [c["path"] for c in run.app.categories() or [] if not c.get("group") and not c.get("default")]
            free = [x for x in run.app.ledger.txs if x.booked and x.id > 0 and not x.category_path][:3] if run.app.ledger else []
            if cats and free:
                T.service.assign_categories(run.app, [x.id for x in free], sorted(cats)[len(cats) // 2], "auto")
                run.app.rebuild_report(wait=True)
                say("assigned")
            run.app.config["balance"]["inactive_months"] = 5
            run.app.config.setdefault("cashflow", {})["costs_texts"] = ["zinsen"]
            run.app.rebuild_report(wait=True)
            say("a setting changed")
        finally:
            run.close()


def differences(a, b, at="") -> list:
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in sorted(set(a) | set(b)) for x in (differences(a[k], b[k], "%s/%s" % (at, k)) if k in a and k in b else
                                                             ["%s/%s: only %s" % (at, k, "before" if k in a else "here")])]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (p, q) in enumerate(zip(a, b)) for x in differences(p, q, "%s[%d]" % (at, i))]
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool) and abs(a - b) < 1e-6:
        return []
    return [] if a == b else ["%s: %s -> %s" % (at, str(a)[:90], str(b)[:90])]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--seeds", default="0-11")
    ap.add_argument("--large", type=int, default=3000)
    ap.add_argument("--child", help=argparse.SUPPRESS)
    ap.add_argument("--worlds", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.child:
        child(args)
        return 0
    lo, hi = (int(x) for x in (args.seeds + "-" + args.seeds).split("-")[:2])
    worlds = ["large%d" % args.large] + [str(i) for i in range(lo, hi + 1)]
    old = tempfile.mkdtemp(prefix="kontor-same-")
    try:
        subprocess.run(["git", "-C", ROOT, "worktree", "add", "-q", "--detach", "--force", old, args.base], check=True)
        shutil.rmtree(os.path.join(old, "tests"))
        shutil.copytree(os.path.join(ROOT, "tests"), os.path.join(old, "tests"), ignore=shutil.ignore_patterns("__pycache__"))
        parts = [p for p in (worlds[0::2], worlds[1::2]) if p]                # (two halves side by side, each with both states)
        jobs = [(part, [subprocess.Popen([sys.executable, os.path.abspath(__file__), "--child", root, "--worlds", ",".join(part)], stdout=subprocess.PIPE,
                                         stderr=open(os.path.join(old, "err-%d-%d" % (i, j)), "w"), text=True, encoding="utf-8") for j, root in enumerate((old, ROOT))])
                for i, part in enumerate(parts)]
        bad = asked = 0
        import threading
        said = []

        def follow(i, a, b):
            nonlocal asked
            for x, y in zip(a.stdout, b.stdout):
                (name, step, p), (_, _, q) = json.loads(x), json.loads(y)
                asked += len(p)
                said.extend("%s, %s: %s" % (name, step, d) for d in differences(p, q))
            for j, p in enumerate((a, b)):
                try:
                    p.wait(60)
                except subprocess.TimeoutExpired:          # (the other one stopped early: this one waits for somebody to read on)
                    p.kill()
                    continue
                if p.returncode:
                    with open(os.path.join(old, "err-%d-%d" % (i, j)), encoding="utf-8") as f:
                        said.append("stopped (%s, code %s): %s" % (("before", "here")[j], p.returncode, f.read()[-1500:]))
        threads = [threading.Thread(target=follow, args=(i, *pair)) for i, (_, pair) in enumerate(jobs)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        bad = len(said)
        for line in said[:40]:
            print(line)
        print("%d worlds, %d answers: %s" % (len(worlds), asked, "all the same" if not bad else "%d differences" % bad))
        return 1 if bad else 0
    finally:
        subprocess.run(["git", "-C", ROOT, "worktree", "remove", "--force", old], capture_output=True)
        shutil.rmtree(old, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
