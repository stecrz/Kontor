#!/usr/bin/env python3
"""Finishes a change of Kontor in one call: the same checks and the same steps as by hand (skill "release"), done by a script
instead of a dozen chat steps -- each of which would re-read the whole conversation. It stops at the first problem and says
what to do; nothing half is ever pushed.

    python3 .claude/tools/release.py --check [--tests "<pytest arguments>"]
        only the checks, nothing is committed -- as often as wanted while working
    python3 .claude/tools/release.py "<what changes, English>" "<Bezug>: <Punkt>" ["<Bezug>: <Punkt>" ...] [--by "<Modell>: <Link>"]
        publish: own work squashed into one commit on the newest main (rebased, never `reset --soft` onto a foreign state),
        checks, VERSION = main + 1 (third digit), changelog section on top, the guard's version chain, push. Another chat was
        faster (push refused): VERSION and changelog dropped, rebased, checked again, next number -- by itself, up to 4 times.
        --by: model and link of this session, e.g. "Claude Opus 5.5: https://claude.ai/code/session_..." -- once per clone
        (kept in .git/kontor-by). --version X.Y.0: a big version step (only after the user agreed; skill "major").
        Every change of the program brings cases for the nightly run, and no test is ever taken out (night_rules) -- the ways
        out, both said in the commit: --ohne-nachtlauf "<why>" (code the nightly run cannot run: Swift, starter, installation),
        --test-entfernt "<name>: <why the test was wrong>".
        --wait: wait for GitHub's tests of this version (at most ~9 min) -- only for a big version; otherwise not: a red run
        shows in the next chat's briefing, which fixes it ("fix ci").

The checks: node --check, pyflakes, ESLint (page changed), the tests the change touches (tests/affected.py) without a browser
and always the one for personal data (tests/test_privacy.py -- the repository is public; subject and changelog points are read
with the same patterns before anything is committed), 400 random cases when money logic changed, the starter with Python 3.9
when it changed, the help page's search in a browser when the help or its search words changed, and what --tests names (with
a browser, e.g. the change's new page test: --tests "tests/test_e2e.py -k drawer" -- the value is split as a shell splits
it: --tests "tests/test_e2e.py -k 'drawer or sheet'"); once VERSION and the changelog are written, the tests that read them.
The page changed (web/): its tests in a browser here too, in Chromium (page_runs; Safari's engine on GitHub only), red under
load once more alone; without Chromium here, as before on GitHub only (said). One test file per run, up to four side by side
(KONTOR_CHECK_JOBS), the longest first; a long one in runs of about the same time (file_runs, split) -- by the times measured in
this clone, else in the repository (.claude/tools/test_times.json; `--zeiten` writes this clone's there). The checks run in the
background and are kept per state of the files: a call waits at most ~9 minutes; still running -> "läuft noch", the same command
again waits on -- also when main moved meanwhile: the check runs to its end, then the work goes onto the newer main. On a newer
main the same own change is not checked from scratch: the code checks, the test for personal data and of the rest what the newer
versions touch as well (a file both changed and merged by Git among them), and the tests of own files that name a part they
changed (since_green, named_parts) -- where that would take over five minutes, only what shows whether both sides get on: the
short test files, of the long ones the tests either side changed, and names taken out that the own change still uses
(short_runs, gone). Own files changed since that green check (a conflict resolved otherwise than keeping both, something put
right): the tests they touch again, whole; all again only when what picks the checks changed. A red run does not stop the
others: all failures at once -- and after them only what was red, what came after it and what differs since (left_red).

    python3 .claude/tools/release.py --sichern [claude/<branch>]
        unfinished work to GitHub, so that it outlives this container (a usage limit, a session that ends): the working tree as
        it stands on the session's own branch claude/... -- never main, never a version, not checked but for personal data (the
        repository is public). Never a force-push: what was saved there before stays its history. The only way there: the guard
        locks a push of claude/... by hand. How to take it up again: said by the call and by the briefing of a new clone.

A conflict while rebasing: the files are named, the rebase stays open -- resolve (keep both sides), `git add`,
`git rebase --continue`, run the same command again. However a call ends between writing the version and the push's answer
(a lock, a refusal, the lock itself broken, cut off at the tool's time limit), the clone is back at plain own work (send); one
that could not do that any more (killed) is mended by the next call (leftover). Exit codes: 0 done, 1 checks failed, 2 usage,
3 conflict, 4 refused, 5 checks still running; 128 + the signal's number when cut off."""
import ast
import collections
import glob
import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def git_dir():
    """Git's own folder of this checkout: .git -- in a worktree, where .git is a file, the folder Git keeps for it."""
    r = subprocess.run(["git", "-C", ROOT, "rev-parse", "--absolute-git-dir"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else os.path.join(ROOT, ".git")


GIT_DIR = git_dir()
STATE = os.path.join(GIT_DIR, "kontor-checks")                   # per clone: chats side by side never share it
LOG = os.path.join(GIT_DIR, "kontor-release.log")
SEEN = os.path.join(GIT_DIR, "kontor-seen")                      # the main the own work was built on, kept across a conflict stop
SENDING = os.path.join(GIT_DIR, "kontor-sending")                # the version this script is writing just now: what a killed call leaves is known as its own
PY = os.path.expanduser("~/kontor-venv/bin/python") if os.path.exists(os.path.expanduser("~/kontor-venv/bin/python")) else sys.executable
PY39 = os.path.expanduser("~/py39/bin/python")
OWN = ("VERSION", "CHANGELOG.md")                                   # written by this script only
ROADMAP = "ROADMAP.md"
NUMBER_LATER = "umgesetzt in dieser Version"                       # in ROADMAP.md: the number set by send() -- no version of its own for it
CALC = tuple("src/finance/%s.py" % m for m in ("rules", "model", "report", "core", "realestate", "tax", "investments")) + ("tests/test_fuzz.py",)   # money logic: more random cases
STARTER = ("kontor.py", "src/update/pyboot.py", "tests/test_python.py")       # what Apple's Python 3.9 runs
HELP_SEARCH = ("docs/help.de.md", "docs/help.en.md", "tests/search_words.json", "tests/test_findable.py")  # the help page's search: in a browser
PRIVACY = "tests/test_privacy.py"                                   # the repository is public: every version, whatever it touches (under a second)
WRITTEN = ["tests/test_rules.py", "-k", "ChangelogTests or HighlightsTests"]      # the tests that read VERSION and CHANGELOG.md: again once they are written
POINT = re.compile(r"^[^:\n]{2,40}: \S[^\n]*$")
SAVED_ON = os.path.join(GIT_DIR, "kontor-saved-on")              # the branch this working tree saved its unfinished work on (--sichern)
BIG = 2 * 1024 * 1024
WAIT = float(os.environ.get("KONTOR_RELEASE_WAIT", "540"))         # seconds one call waits for the checks
PUSH_WAIT = float(os.environ.get("KONTOR_PUSH_WAIT", "300"))       # ... and for GitHub to take the push
NIGHT = ".github/workflows/nightly.yml"                             # the nightly run: every change of the program brings cases for it
NIGHT_JOBS = "tests/test_workflows.py"                               # ... and a job for each random test: with a new one it runs here too (new_random)
NIGHT_HELPERS = ("tests/data_worlds.py",)                           # ... or for the worlds its tests draw (test_data_worlds)
PROGRAM = re.compile(r"^(src/.+\.(py|jxa|swift)|web/app\.js|kontor\.py)$")
WHY = {"night": "", "gone": []}                                     # --ohne-nachtlauf, --test-entfernt: said in the version's commit
GREEN = os.path.join(STATE, "green.json")                           # the last check that ran to its end: the main it ran on, the own files, --tests; "red": the test files red then
FULL_AGAIN = ("tests/affected.py", "tests/conftest.py")              # what picks the checks: changed on main -> all again
PICKS = 1                                                           # ... and the rules here by which they are picked: +1 when they pick more than before -> all again, for every chat
JOBS = int(os.environ["KONTOR_CHECK_JOBS"]) if os.environ.get("KONTOR_CHECK_JOBS", "").isdigit() else 0
JOBS = max(1, JOBS or min(4, os.cpu_count() or 1))                  # test runs side by side
TOOK = os.path.join(STATE, "took.json")                             # seconds per test run: the longest start first
TOOK_TESTS = os.path.join(STATE, "took-tests.json")                 # seconds per test (pytest's report of each run): how a long file is split
MEASURED = os.path.join(ROOT, ".claude", "tools", "test_times.json")  # both, measured once, in the repository: every chat starts in a fresh clone
LONG_FILE = 150                                                     # a test file that took longer: its classes in several runs
SHORT_FILE = 60                                                     # ... in which a test file that takes longer runs only what either side changed
SHORT = float(os.environ.get("KONTOR_SHORT_SECONDS", "300"))       # overtaken, and checking again what the newer versions touch would take longer: the short check (short_runs)
PAGES = "tests/test_e2e.py"                                         # the page tests: in a browser here too when the page changed (page_runs)
PAGE_PART = 6                                                       # tests per run of a big class of them: no run holds the others up ...
PAGE_SECONDS = 30                                                   # ... once their times are known: runs of about this many seconds
HINT = {}                                                           # seconds of a run as the sum of its tests' (file_runs, page_runs)


def times():
    """{"runs": seconds per test run, "tests": per test without a browser, "pages": per page test in one}: this clone's own over
    the measurement in the repository (MEASURED, `--zeiten`) -- a chat starts in a fresh clone, and its first check was the one
    that waited: nothing known, test_update_guard in one run, 10 of its 11 minutes one class while three cores were idle."""
    def load(path):
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}
    seed, own, tests = load(MEASURED), load(TOOK), load(TOOK_TESTS)
    return {"runs": dict(seed.get("runs") or {}, **own), "tests": dict(seed.get("tests") or {}, **(tests.get("tests") or {})),
            "pages": dict(seed.get("pages") or {}, **(tests.get("pages") or {}))}


def save_times():
    """--zeiten: what this clone measured, into the repository (MEASURED) over what is there -- each test file's time, and each test
    of a second and more -- for the next version to bring. Whole seconds: a measurement on a busy machine, for the order and the
    split only; outdated, it costs waiting, never a test."""
    known = times()
    out = {"runs": {k: round(v) for k, v in known["runs"].items() if re.fullmatch(r"test_\w+", k)},
           "tests": {k: round(v) for k, v in known["tests"].items() if v >= 1}, "pages": {k: round(v) for k, v in known["pages"].items() if v >= 1}}
    with open(MEASURED, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, sort_keys=True, ensure_ascii=False)
        f.write("\n")
    print("Zeiten in %s: %d Testdateien, %d Tests, %d Seiten-Tests – kommt mit der nächsten Version mit." % (
        os.path.relpath(MEASURED, ROOT), len(out["runs"]), len(out["tests"]), len(out["pages"])))
    return 0


def junit_times(path):
    """{test id as pytest names it: seconds} from pytest's report of one run (--junitxml), the tests of 0.1 s and more."""
    import xml.etree.ElementTree as ET
    try:
        cases = list(ET.parse(path).getroot().iter("testcase"))
    except (OSError, ET.ParseError):
        return {}
    out = {}
    for case in cases:
        parts, rest = case.get("classname", "").split("."), []
        while parts and not os.path.isfile(os.path.join(ROOT, *parts[:-1], parts[-1] + ".py")):   # tests.test_x.Class: the file, then the class
            rest.insert(0, parts.pop())
        secs = float(case.get("time") or 0)
        if parts and secs >= 0.1:
            out["::".join(["/".join(parts) + ".py"] + rest + [case.get("name", "")])] = round(secs, 1)
    return out


def split(ids, known, n):
    """pytest's test ids in up to n runs of about the same time: a class whole (one setUpClass), its tests apart only where it
    takes more than a run's share and they were measured (test_update_guard's Program: five tests of 46 to 196 s, ten of the
    file's eleven minutes, had been one run). A test not measured counts 0.05 s (they keep only those of 0.1 s and more); if none
    of them was, each counts the same, as before. The longest first into the emptiest run. -> [(seconds or None, [ids, classes])]"""
    groups = {}
    for x in ids:
        parts = x.split("::")
        groups.setdefault("::".join(parts[:2]) if len(parts) > 2 else x, []).append(x)
    measured = any(x in known for x in ids)
    t = lambda x: known.get(x, 0.05 if measured else 1.0)
    share = sum(t(x) for x in ids) / max(1, n)
    units = []
    for key, xs in groups.items():
        whole = sum(t(x) for x in xs)
        units += [(t(x), x) for x in xs] if whole > share and len(xs) > 1 and any(x in known for x in xs) else [(whole, key)]
    bins = [[0.0, []] for _ in range(min(n, len(units)))]
    for secs, key in sorted(units, key=lambda u: -u[0]):
        b = min(bins, key=lambda b: b[0])
        b[0] += secs
        b[1].append(key)
    return [(round(secs, 1) if measured else None, keys) for secs, keys in bins]


def git(*args, check=False, timeout=120, env=None):
    r = subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, text=True, timeout=timeout, env=env)
    if check and r.returncode != 0:
        raise SystemExit("git %s: %s" % (" ".join(args), (r.stderr or r.stdout).strip()[-400:]))
    return r


def out(*args):
    return git(*args).stdout.strip()


def say(text):
    print(text, flush=True)


def stop(text, code):
    say(text)
    sys.exit(code)


# ---------------------------------------------------------------- checks


def base_rev():
    """The main the work here is built on (after the rebase while publishing: the newest)."""
    return out("merge-base", "HEAD", "origin/main") or out("rev-parse", "origin/main")


def changed_files():
    """The own change: what differs from the main the work is built on (committed or not, new files too) -- not from a newer
    main it does not hold yet (its versions would count as own: other tests, and their code as changed without nightly cases)."""
    files = set(git("diff", "-z", "--no-renames", "--name-only", base_rev()).stdout.split("\0"))      # (a renamed file: both names)
    files.update(git("ls-files", "-z", "--others", "--exclude-standard").stdout.split("\0"))
    return sorted(f for f in files if f)


def files_key(extra, new_files=None):
    """The state of all files (changed or not, new ones too -- or only `new_files` of the new ones) and the extra tests:
    checks are kept per key. Returns (key, the new files counted, the tree of that state)."""
    # one copy per call: the check in the background and a new call of the script reckon at the same time -- one shared copy,
    # written by the one while the other read it, gave another key ("Dateien während der Prüfung geändert")
    idx = os.path.join(STATE, "index.%d" % os.getpid())
    os.makedirs(STATE, exist_ok=True)
    try:
        if os.path.exists(os.path.join(GIT_DIR, "index")):
            # with its time: Git reads a file anew only when it was written in the index's own second or later -- a copy dated
            # now took a change of the same length, made in the second of the checkout, for none
            shutil.copy2(os.path.join(GIT_DIR, "index"), idx)
        env = dict(os.environ, GIT_INDEX_FILE=idx)
        if new_files is None:
            new_files = sorted(out("ls-files", "--others", "--exclude-standard").split())
        git("add", "-u", env=env)
        for i in range(0, len(new_files), 200):
            git("add", "--", *[f for f in new_files[i:i + 200] if os.path.exists(os.path.join(ROOT, f))], env=env)
        tree = git("write-tree", env=env).stdout.strip()
    finally:
        for f in (idx, idx + ".lock"):
            if os.path.exists(f):
                os.remove(f)
    return hashlib.sha1((tree + "\0" + "\0".join(extra)).encode()).hexdigest()[:16], new_files, tree


def blobs(rev, files):
    """{file: its blob in `rev`} for those of `files` that exist there."""
    found = {}
    for i in range(0, len(files), 200):
        for entry in git("ls-tree", "-z", rev, "--", *files[i:i + 200]).stdout.split("\0"):
            if "\t" in entry:
                meta, path = entry.split("\t", 1)
                found[path] = meta.split()[2]
    return found


def own_lines(base, tree, path, new_blob):
    """The lines the own change takes out of `path` and puts in (`git diff -U0`, without where they stand and without the lines
    around them): the same after a rebase in which Git merged the file without a conflict -- only main's lines are new there.
    A binary file: its blob."""
    d = subprocess.run(["git", "-C", ROOT, "diff", "-U0", "--no-renames", "--no-color", "--no-ext-diff", base, tree, "--", path],
                       capture_output=True, timeout=120).stdout                      # (bytes: a file in another encoding too)
    if re.search(rb"^Binary files ", d, re.M):
        return "bin:" + new_blob
    lines = d.splitlines()
    first = next((i for i, x in enumerate(lines) if x.startswith(b"@@")), len(lines))       # the file's header before it
    keep = [x for x in lines[first:] if x[:1] in (b"+", b"-")]
    return hashlib.sha1(b"\n".join(keep)).hexdigest()[:16]


def own_state(files, tree, base):
    """The own change exactly: per changed file its blob on the main below the work and in the checked state ("" where it does
    not exist), and its own lines (own_lines). The checked state is that main with these files as they are here -- nothing
    else differs."""
    old, new = blobs(base, files), blobs(tree, files)
    return {f: [old.get(f, ""), new.get(f, ""), own_lines(base, tree, f, new.get(f, ""))] for f in files}


def since_green(own, extra, main):
    """(the files main changed since the last green check, the own files that differ since) -- if that check had the same --tests.
    The state checked then was that main with the own change as it was, the state now is this main with the own change as it is:
    nothing but these files differs, so only what they touch can have become red. An own file is the same where it is so on main
    then and now and here, or where main changed it too and Git merged it without a conflict (the same own lines in it,
    own_lines: only main's lines are new -- one of main's files, by the same rule). Any other -- a conflict resolved by hand,
    changed further, new, no longer changed -- is one of the second list: its tests run again whole, never only in part (short_runs).
    (Each of these once meant all again: with a version of another chat every ten minutes a large change met a conflict in
    nearly every check, began from scratch and never came through.) A check that ran to its end with something red counts as
    well: everything else was green in that state -- what was red (left_red) runs again whole. (It too once meant all again: half
    an hour for one test of another chat's that was red.) None: check everything (no check yet, or what picks the checks changed)."""
    try:
        with open(GREEN, encoding="utf-8") as f:
            green = json.load(f)
    except (OSError, ValueError):
        return None
    was = green.get("own")
    if green.get("extra") != extra or green.get("picks", 1) != PICKS or not isinstance(was, dict) or not green.get("main"):
        return None
    if git("merge-base", "--is-ancestor", green["main"], main).returncode != 0:
        return None
    delta = [f for f in git("diff", "-z", "--no-renames", "--name-only", green["main"], main).stdout.split("\0") if f]   # (renamed: the old name too)
    same = lambda then, now: then is not None and len(then) == 3 and then[2] == now[2]
    mine = [f for f in own if own[f] != was.get(f) and not (f in delta and same(was.get(f), own[f]))]
    mine = sorted(mine + [f for f in was if f not in own and f not in delta])       # (taken back; gone with a version published: main's)
    if any(f in FULL_AGAIN for f in delta + mine):
        return None
    return delta, mine


def green_main():
    """The main the last green check ran on ("" if there was none)."""
    try:
        with open(GREEN, encoding="utf-8") as f:
            return json.load(f).get("main") or ""
    except (OSError, ValueError, AttributeError):
        return ""


def left_red():
    """What the last check that ran to its end left to do beside what differs since: (its red test files, whether the runs after
    the tests -- the help's search, --tests -- never came: something was red before them)."""
    try:
        with open(GREEN, encoding="utf-8") as f:
            was = json.load(f)
        return [str(t) for t in was.get("red") or []], bool(was.get("after"))
    except (OSError, ValueError, AttributeError):
        return [], False


def named_parts(files, delta):
    """The own files that name a part of the program the newer versions changed (or renamed, or removed) -- its name as a word,
    as tests/affected.py finds a test of a part: what the own change uses of it may no longer be there (a function renamed,
    its arguments changed). Their tests run again, all of them."""
    stems = {os.path.splitext(os.path.basename(f))[0] for f in delta
             if f.endswith(".py") and "/" not in f or f.startswith("src/") and f.count("/") == 2}
    if not stems:
        return []
    word = re.compile(r"\b(%s)\b" % "|".join(re.escape(x) for x in sorted(stems)))
    found = []
    for f in files:
        try:
            with open(os.path.join(ROOT, f), encoding="utf-8") as fh:
                if word.search(fh.read()):
                    found.append(f)
        except (OSError, UnicodeDecodeError):
            pass
    return found


def at(rev, path):
    """A file's text in the state `rev` (None: as it is here); "" where it does not exist."""
    if rev is not None:
        r = git("show", "%s:%s" % (rev, path))
        return r.stdout if r.returncode == 0 else ""
    try:
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def differing(old, new):
    """The tests that differ between two texts of a test file: {(class or "", test)}, (class, "") for all of a class (its setUp or
    a helper in it changed, or the class is new) -- with every class that inherits from it --, None for the whole file (a statement
    beside the tests changed that has no name). A helper, a constant or a class without tests that changed: the tests that name it,
    also by way of another helper. Comments and places do not count; what is only new beside the tests (a helper, an import) has
    no old test that knows it."""
    is_test = lambda n: isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test")

    def parts(text):
        tests, own, shared, bases = {}, {}, {}, {}
        for n in ast.parse(text).body:
            if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
                continue                                              # (the file's own description)
            if isinstance(n, ast.ClassDef) and any(is_test(x) for x in n.body):
                tests.update({(n.name, x.name): ast.dump(x) for x in n.body if is_test(x)})
                own[n.name] = "\n".join(ast.dump(x) for x in n.bases + n.keywords + n.decorator_list + [x for x in n.body if not is_test(x)])
                bases[n.name] = {x.id for b in n.bases for x in ast.walk(b) if isinstance(x, ast.Name)}
            elif is_test(n):
                tests[("", n.name)] = ast.dump(n)
            else:
                name = getattr(n, "name", "") or " ".join(sorted(t.id for t in getattr(n, "targets", []) if isinstance(t, ast.Name)))
                quiet = (name or isinstance(n, (ast.Import, ast.ImportFrom, ast.AnnAssign))) and not (isinstance(n, ast.ClassDef) and n.bases)
                shared[name or ast.dump(n)] = (ast.dump(n), bool(quiet))      # (a class of its own that only inherits tests: not quiet)
        return tests, own, shared, bases
    try:
        (t0, c0, s0, _), (t1, c1, s1, bases) = parts(old), parts(new)
    except (SyntaxError, ValueError):
        return None
    imports = ("Import(", "ImportFrom(")                             # (an import gone: pyflakes says whether it is missed)
    changed = {k for k, v in s0.items() if s1.get(k) != v and not k.startswith(imports)}
    if any(not k.isidentifier() for k in changed) or any(not v[1] for k, v in s1.items() if k not in s0):
        return None
    uses = lambda dump, names: any("id='%s'" % n in dump for n in names)
    while True:                                                       # what the changed helpers and constants are used in, helper by helper
        more = {k for k, v in s1.items() if k not in changed and uses(v[0], changed)}
        if not more:
            break
        if any(not k.isidentifier() for k in more):
            return None
        changed |= more
    found = {k for k, v in t1.items() if t0.get(k) != v or uses(v, changed)} | {(c, "") for c, v in c1.items() if c0.get(c) != v or uses(v, changed)}
    while True:                                                       # the classes that inherit what differs
        more = {(c, t) for c, over in bases.items() for b, t in found if b in over and (c, t) not in t1} - found
        if not more:
            return found
        found |= more


def picked(test, marks, cmd, env):
    """The runs of the tests `marks` (differing) names in `test`, as pytest collects them; the whole file if it cannot say."""
    r = subprocess.run(cmd + ["--collect-only", test], cwd=ROOT, capture_output=True, text=True, env=env, timeout=600)
    if r.returncode not in (0, 5):
        return [(test[6:-3] + " (alles)", cmd + [test], env, test)]
    classes, known, usual = {}, times()["pages" if test == PAGES else "tests"], 5 if test == PAGES else 0.1
    for x in r.stdout.splitlines():
        if x.startswith(test + "::"):
            names = x.split("[")[0].split("::")[1:]
            cls = names[0] if len(names) > 1 else ""
            if (cls, names[-1]) in marks or cls and (cls, "") in marks:
                classes.setdefault(cls, []).append(x)
    out = []                                                          # runs of about PAGE_SECONDS, one class each (its setUpClass)
    for cls, ids in classes.items():
        part, secs = [], 0
        for i, x in enumerate(ids):
            part.append(x)
            secs += known.get(x, usual)
            if secs >= PAGE_SECONDS or i == len(ids) - 1:
                # (named so that its time is not taken for the file's: run_side_by_side)
                name = "%s, geänderte Tests (%d)" % ("Seiten" if test == PAGES else test[6:-3], len(out) + 1)
                HINT[name] = secs
                out.append((name, cmd + part, env, test))
                part, secs = [], 0
    return out


def short_runs(tests, files, delta, before, main, cmd, env, pages, must=()):
    """The short check after being overtaken: the own change was green on `before`, the newer versions (`before`..`main`) were
    green there without it -- new is only that both meet. What sees that: every test file of up to SHORT_FILE seconds that both
    touch, whole (among them those of the rules over the whole repository: texts, help, places, data going out), and of the
    longer ones the tests either side wrote or changed (differing) -- the own ones on their code, theirs on the own.
    `must`: tests that run whole all the same (those of own files changed since that check: green nowhere yet).
    `env`: the environments without a browser and with one -- the second for the page tests, if they run here (`pages`).
    -> (runs, the long files of which only that ran)"""
    known, runs, cut = times()["runs"], [], []
    for t in tests:
        seen = pages and t == PAGES
        whole = (lambda: page_runs(cmd, env[1])) if seen else (lambda: file_runs(t, cmd, env[0]))
        if t in must or not seen and known.get(t[6:-3], 0) <= SHORT_FILE:
            runs += whole()
            continue
        marks = [differing(at(a, t), at(b, t)) for there, a, b in ((delta, before, main), (files, main, None)) if t in there]
        if None in marks:
            runs += whole()
            continue
        cut.append(t)
        runs += picked(t, set().union(*marks), cmd, env[1 if seen else 0]) if any(marks) else []
    return runs, cut


def gone(files, delta, before):
    """What the own change still uses of a part of the program though a newer version took it out or renamed it: ["src/…/x.py:
    core.f"]. Git merges that without a conflict, and only a run of the very line would show it."""
    def names(text):
        found = set()
        try:
            queue = list(ast.parse(text).body)
        except (SyntaxError, ValueError):
            return found
        while queue:
            n = queue.pop()
            if isinstance(n, (ast.If, ast.Try, ast.With, ast.For, ast.While)):
                queue += [x for k in ("body", "orelse", "finalbody") for x in getattr(n, k, [])] + [x for h in getattr(n, "handlers", []) for x in h.body]
            elif isinstance(n, (ast.Import, ast.ImportFrom)):
                found |= {(a.asname or a.name).split(".")[0] for a in n.names}
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                found.add(n.name)
            else:
                found |= {x.id for x in ast.walk(n) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
        return found
    lost = {}
    for f in delta:
        if f.endswith(".py") and (f.startswith("src/") or "/" not in f):
            stem = os.path.splitext(os.path.basename(f))[0]
            lost[stem] = lost.get(stem, set()) | names(at(before, f))
    for f in delta:                                                   # (moved to another folder: its names are still there)
        if f.endswith(".py") and os.path.splitext(os.path.basename(f))[0] in lost:
            lost[os.path.splitext(os.path.basename(f))[0]] -= names(at(None, f))
    found = set()
    for f in files:
        if not f.endswith(".py") or not any(lost.values()):
            continue
        try:
            tree = ast.parse(at(None, f))
        except (SyntaxError, ValueError):
            continue
        known = {}                                                    # the name a part has in this file -> the part
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                known.update({a.asname or a.name: a.name for a in n.names if a.name in lost})
            elif isinstance(n, ast.ImportFrom) and n.module in lost:
                found |= {"%s: %s.%s" % (f, n.module, a.name) for a in n.names if a.name in lost[n.module]}
        for n in ast.walk(tree):
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.attr in lost.get(known.get(n.value.id), ()):
                found.add("%s: %s.%s" % (f, known[n.value.id], n.attr))
    return sorted(found)


def test_files(arguments):
    """The test files a --tests value names (tests/x.py, also with ::name)."""
    return {w.split("::")[0] for w in shlex.split(arguments) if re.match(r"^tests/[^/]+\.py(::|$)", w)}


def no_browser():
    """A folder whose `playwright` cannot be imported: the tests then skip their browser parts, as they do without it."""
    d = os.path.join(STATE, "nobrowser", "playwright")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "__init__.py"), "w") as f:
        f.write('raise ImportError("browser tests run on GitHub (release.py)")\n')
    return os.path.dirname(d)


def run_logged(cmd, env):
    with open(LOG, "a", encoding="utf-8") as f:
        start = f.tell()
        f.write("\n$ %s\n" % " ".join(cmd))
        f.flush()
        try:
            code = subprocess.run(cmd, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT, env=env, timeout=3600).returncode
        except subprocess.TimeoutExpired:
            f.write("\n(timed out after an hour)\n")
            code = 124
    return code, start


def failures(since, path=LOG):
    """The lines of the log since `since` that name what failed."""
    with open(path, encoding="utf-8", errors="replace") as f:
        f.seek(since)
        lines = f.read().splitlines()
    hits = [x for x in lines if re.match(r"^(FAILED|ERROR)\b|^E\s|^\S+:\d+:\d*:? |^\s+\d+:\d+\s+error|SyntaxError", x)]
    return "\n".join(hits[:25] or lines[-15:])


def run_side_by_side(runs, jobs=None):
    """The test runs [(name, cmd, env, path)], JOBS at a time, the longest first (as long as the last time in this clone, else
    by the size of the file): one test file per run -- a change of the service touches half the tests, one after the other
    they took 30 to 45 minutes; the machine has several cores, GitHub splits them over six machines too. Each run in its own
    process and log (a folder per check: two checks of one clone at once keep theirs apart), all kept in LOG. A red one does
    not stop the others: all failures at once, as one pytest over all files said them. -> [(name, its failures)] of the red ones."""
    try:
        with open(TOOK, encoding="utf-8") as f:
            took = json.load(f)
    except (OSError, ValueError):
        took = {}
    known, per_test = times()["runs"], {}
    waiting = sorted(runs, key=lambda r: -guess(r, known))
    logs = os.path.join(STATE, "logs", str(os.getpid()))
    os.makedirs(logs, exist_ok=True)
    going, red, n = [], [], 0
    while waiting or going:
        while len(going) < (jobs or JOBS):
            # never one file twice at once (the starter's tests in Python 3.9 beside the same file in Kontor's Python, the 400
            # random cases beside test_fuzz): a test that looks at the shared temporary folder would see the other one's files
            free = [r for r in waiting if r[3] not in {g[4] for g in going if g[0].split(" ")[0] != r[0].split(" ")[0]}]
            if not free:
                break
            name, cmd, env, path = free[0]
            waiting.remove(free[0])
            n += 1
            if "pytest" in cmd:                         # each test's time: how a long file is split next time (split)
                cmd = cmd + ["--junitxml=" + os.path.join(logs, "%d.xml" % n)]
            log = open(os.path.join(logs, "%d.log" % n), "w+", encoding="utf-8")
            log.write("\n$ %s\n" % " ".join(cmd))
            log.flush()
            going.append((name, subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env=env), log, time.time(), path, n))
        time.sleep(0.2)
        for run in list(going):
            name, proc, log, began, _, k = run
            code = proc.poll()
            if code is None and time.time() - began > 3600:
                proc.kill()
                code = proc.wait()
                log.write("\n(timed out after an hour)\n")
            if code is None:
                continue
            going.remove(run)
            took[name] = round(time.time() - began, 1)
            per_test.setdefault("pages" if name.startswith("Seiten") else "tests", {}).update(junit_times(os.path.join(logs, "%d.xml" % k)))
            if re.search(r" \d+/\d+$", name):               # a part of a long file: the file's time is the sum of its parts
                whole = name.rsplit(" ", 1)[0]
                took[whole] = round(sum(v for k, v in took.items() if k.rsplit(" ", 1)[0] == whole and k != whole), 1)
            log.seek(0)
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(log.read())
            log.close()
            if code != 0:
                red.append((name, failures(0, log.name)))
    with open(TOOK, "w", encoding="utf-8") as f:
        json.dump(took, f)
    if per_test:
        try:
            with open(TOOK_TESTS, encoding="utf-8") as f:
                kept = json.load(f)
        except (OSError, ValueError):
            kept = {}
        for space, found in per_test.items():
            kept[space] = dict(kept.get(space) or {}, **found)
        with open(TOOK_TESTS, "w", encoding="utf-8") as f:
            json.dump(kept, f)
    shutil.rmtree(logs, ignore_errors=True)
    return red


def file_runs(test, cmd, env):
    """The runs for one test file: one -- or, if it took longer than LONG_FILE seconds (in this clone, else as measured in the
    repository: times), its tests in up to JOBS runs of about the same time (split: the longest alone took 9 minutes, all others
    side by side were done long before). What runs is what pytest itself collects (a class with inherited tests too); if
    collecting fails, the file in one run, which then says why. -> [(name, cmd, env, path)]"""
    name, known = test[6:-3], times()
    if JOBS < 2 or known["runs"].get(name, 0) <= LONG_FILE:
        return [(name, cmd + [test], env, test)]
    r = subprocess.run(cmd + ["--collect-only", test], cwd=ROOT, capture_output=True, text=True, env=env, timeout=600)
    parts = split([x for x in r.stdout.splitlines() if x.startswith(test + "::")] if r.returncode == 0 else [], known["tests"], JOBS)
    if len(parts) < 2:
        return [(name, cmd + [test], env, test)]
    out = []
    for i, (secs, keys) in enumerate(parts):
        out.append(("%s %d/%d" % (name, i + 1, len(parts)), cmd + keys, env, test))
        if secs is not None:
            HINT[out[-1][0]] = secs
    return out


def page_runs(cmd, env):
    """The page tests in a browser in small runs, as pytest collects them: a class each, a big class in parts of PAGE_PART tests --
    the queue (run_side_by_side) starts the next when one ends, so no core waits while one long run holds up the end (by file,
    the longest part alone took 7 of the 9 minutes). Its tests measured (times): runs of about PAGE_SECONDS, the longest first
    (HINT: the sum of their times; else the run's own time, else its share of its class's lines). Collecting fails: the file in one run, which then says why. -> [(name, cmd, env, path)]"""
    r = subprocess.run(cmd + ["--collect-only", PAGES], cwd=ROOT, capture_output=True, text=True, env=env, timeout=600)   # (cmd has -q: once more, and pytest names only the files)
    ids = [x for x in r.stdout.splitlines() if x.startswith(PAGES + "::")] if r.returncode == 0 else []
    if not ids:
        return [("Seiten", cmd + [PAGES], env, PAGES)]
    try:
        with open(os.path.join(ROOT, PAGES), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        text = ""
    starts = [(m.start(), m.group(1)) for m in re.finditer(r"(?m)^class (\w+)", text)] + [(len(text), "")]
    lines = {c: text.count("\n", a, b) for (a, c), (b, _) in zip(starts, starts[1:])}
    groups, known = {}, times()
    for x in ids:
        groups.setdefault(x.split("::")[1], []).append(x)
    runs = []
    for cls, tests in groups.items():
        if any(x in known["pages"] for x in tests):          # measured: in runs of about PAGE_SECONDS (split)
            parts = split(tests, known["pages"], max(1, round(sum(known["pages"].get(x, 0) for x in tests) / PAGE_SECONDS)))
        else:
            parts = [(None, tests[i:i + PAGE_PART]) for i in range(0, len(tests), PAGE_PART)]
        for i, (secs, part) in enumerate(parts):
            name = "Seiten %s" % cls + (" %d/%d" % (i + 1, len(parts)) if len(parts) > 1 else "")
            # (not measured: as the size of a file guesses its time)
            HINT[name] = secs if secs is not None else known["runs"].get(name) or lines.get(cls, 200) / 20.0 * len(part) / len(tests)
            runs.append((name, cmd + part, env, PAGES))
    return runs


def browser_here():
    """Whether Playwright's Chromium starts here (.claude/tools/setup.sh installs it). KONTOR_PAGE_BROWSER=1/0 says so instead
    (test_hooks: page tests of its own that need none, and a machine without one)."""
    if os.environ.get("KONTOR_PAGE_BROWSER") in ("0", "1"):
        return os.environ["KONTOR_PAGE_BROWSER"] == "1"
    try:
        return subprocess.run([PY, "-c", "from playwright.sync_api import sync_playwright\nwith sync_playwright() as p:\n    p.chromium.launch().close()"],
                              cwd=ROOT, capture_output=True, timeout=120).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def guess(run, known):
    """About how long a run takes: measured, else its share of its file's time or size."""
    part = re.search(r" \d+/(\d+)$", run[0])
    whole = run[0][:part.start()] if part else run[0]
    path = os.path.join(ROOT, run[3] or "")
    size = os.path.getsize(path) / 2000 if run[3] and os.path.exists(path) else 0
    return HINT.get(run[0]) or known.get(run[0]) or known.get(whole, size) / (int(part.group(1)) if part else 1)


def named_tests(files):
    """The tests these files touch, as tests/affected.py names them: (set, ""), or (None, what went wrong)."""
    if not files:
        return set(), ""
    r = subprocess.run([PY, "tests/affected.py"] + list(files), cwd=ROOT, capture_output=True, text=True)
    return (set(r.stdout.split()), "") if r.returncode == 0 else (None, r.stderr.strip()[-600:])


def run_checks(extra, files=None, delta=None, before="", mine=(), red_then=(), after=False, left=None):
    """Code checks and the tests the change touches (without a browser) plus `extra` (with one): (ok, text for the chat).
    `delta` (the files main changed since the last green check, see since_green) and `mine` (own files that differ since): the
    code checks and the test for personal data again, of the rest only what those files touch as well (tests/affected.py for
    both) -- what they do not touch stays as it was green, by the same rule that picks the tests at all. `red_then`, `after`: what
    that check left red or never came to (left_red): whole. `left`: filled when all tests ran and some were red -- their files
    ("red"), and "after". Where that would take longer than SHORT
    (`before`: the main that check ran on), the short check (short_runs): with many chats at once the next version came sooner
    than the check was through, and a change of the page was never published. GitHub runs everything after the push."""
    start = time.time()
    files = changed_files() if files is None else files
    env = dict(os.environ, TZ="Europe/Berlin")
    quiet = dict(env, PYTHONPATH=no_browser() + os.pathsep + env.get("PYTHONPATH", ""), KONTOR_BROWSERS="")    # (GitHub alone insists on its browsers: tests/conftest.py)
    steps = [("node --check " + f, ["node", "--check", f], env) for f in ("web/app.js", "web/i18n.js", "web/sw.js")
             if os.path.exists(os.path.join(ROOT, f))]
    py = sorted(glob.glob(os.path.join(ROOT, "*.py")) + glob.glob(os.path.join(ROOT, "src", "*", "*.py")) + glob.glob(os.path.join(ROOT, "tests", "*.py"))
                + glob.glob(os.path.join(ROOT, ".claude", "hooks", "*.py")) + glob.glob(os.path.join(ROOT, ".claude", "tools", "*.py")))
    steps.append(("pyflakes", [PY, "-m", "pyflakes"] + [os.path.relpath(p, ROOT) for p in py], env))
    if any(f.startswith(("web/", ".github/eslint")) for f in files):
        eslint = os.path.join(ROOT, "node_modules", ".bin", "eslint")
        if not os.path.exists(eslint):
            return False, "ESLint fehlt: erst `bash .claude/tools/setup.sh`."
        steps.append(("eslint", [eslint, "-c", ".github/eslint.config.mjs", "web"], env))
    named = subprocess.run([PY, "tests/affected.py"] + files, cwd=ROOT, capture_output=True, text=True)
    if named.returncode != 0:                   # never a green check on an empty list of tests
        return False, "Prüfung fehlgeschlagen: tests/affected.py nennt die betroffenen Tests nicht\n%s" % named.stderr.strip()[-600:]
    tests = [t for t in sorted(set(named.stdout.split()) | {PRIVACY}) if os.path.exists(os.path.join(ROOT, t))]
    again, mine, must = lambda test, group: True, list(mine), set()                # everything (no green check of this own change yet)
    if delta is not None:
        touched, wrong = named_tests(delta)
        if touched is None:
            return False, "Prüfung fehlgeschlagen: tests/affected.py nennt die Tests der neuen Versionen nicht\n%s" % wrong
        users, wrong = named_tests(named_parts(files, delta))
        must, why = named_tests(mine + named_parts(files, mine))
        if users is None or must is None:
            return False, "Prüfung fehlgeschlagen: tests/affected.py nennt die Tests der eigenen Dateien nicht\n%s" % (wrong or why)
        must |= set(red_then)
        tests = sorted(set(tests) | {t for t in red_then if os.path.exists(os.path.join(ROOT, t))})         # (red on main's own account: no test of this change)
        touched |= users | must
        again = lambda test, group: test in touched or any(f in group for f in delta + mine)
        held = [t for t in tests if t != PRIVACY and not again(t, ())]
        tests = [t for t in tests if t == PRIVACY or again(t, ())]
    pytest = [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    # the page changed: its tests in a browser here too, side by side in small runs (page_runs) -- before only on GitHub, and 18
    # of 25 red runs there were these; without Chromium here as before (said)
    pages = PAGES in tests and any(f.startswith("web/") or f == PAGES for f in files)
    pages = pages and browser_here() or (False if not pages else None)
    runs = [r for t in tests if not (pages and t == PAGES) for r in file_runs(t, pytest, quiet)]      # side by side, without a browser
    if pages:
        runs += page_runs(pytest, env)
    cut, wrong = [], []
    if delta and before and sum(guess(r, times()["runs"]) for r in runs) / JOBS > SHORT:
        again = lambda test, group: test in must or test in delta or any(f in group for f in delta + mine)       # (400 random cases, the starter: only if they changed there)
        runs, cut = short_runs(tests, files, delta, before, base_rev(), pytest, (quiet, env), pages, must)
        wrong = gone(files, delta, before)
    if wrong:
        return False, ("Prüfung fehlgeschlagen: Eine neuere Version auf main hat entfernt oder umbenannt, was deine Änderung noch benutzt:\n%s"
                       % "\n".join(wrong[:12]))
    if any(f in CALC for f in files) and again("tests/test_fuzz.py", CALC):
        runs.append(("400 Zufallsfälle", pytest + ["tests/test_fuzz.py"], dict(quiet, KONTOR_FUZZ_SEEDS="400"), "tests/test_fuzz.py"))
    if new_random(files) and os.path.exists(os.path.join(ROOT, NIGHT_JOBS)) and NIGHT_JOBS not in tests:
        runs.append(("Plan des Nachtlaufs", pytest + [NIGHT_JOBS, "-k", "NightJobs"], quiet, NIGHT_JOBS))
    if any(f in STARTER for f in files) and again("tests/test_python.py", STARTER):
        if not os.path.exists(PY39):
            return False, "Python 3.9 für den Starter fehlt: erst `bash .claude/tools/setup.sh`."
        runs.append(("Starter mit Python 3.9", [PY39, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_python.py"], quiet, "tests/test_python.py"))
    browser = []                                                    # then, alone as before: in a browser, on a busy machine they were flaky
    if any(f in HELP_SEARCH for f in files) and (after or again("tests/test_findable.py", HELP_SEARCH)):   # a few seconds; twice it was red only on GitHub
        browser.append(("Hilfesuche im Browser", pytest + ["tests/test_findable.py", "-k", "PageFinds"], env))
    browser += [("Tests " + e, pytest + shlex.split(e), env) for e in extra      # (as a shell splits it: -k 'a or b' is one word)
                if not test_files(e) or cut or (after or any(again(t, ()) for t in test_files(e))) and not (pages and test_files(e) == {PAGES})]
    for name, cmd, e in steps:
        code, since = run_logged(cmd, e)
        if code != 0:
            return False, "Prüfung fehlgeschlagen: %s\n%s\n(alles: %s)" % (name[:200], failures(since), LOG)
    red = run_side_by_side(runs)
    loaded = [n for n, _ in red if n.startswith("Seiten")]
    if loaded:          # red under the load of four runs: once more alone -- red again is red (GitHub runs them all anyway)
        again_red = {n for n, _ in run_side_by_side([r for r in runs if r[0] in loaded], jobs=1)}
        red = [x for x in red if not x[0].startswith("Seiten") or x[0] in again_red]
        loaded = [n for n in loaded if n not in again_red]
    kept = left if left is not None else {}
    if red:
        names = {n for n, _ in red}
        kept.update(red=sorted({r[3] for r in runs if r[0] in names}), after=bool(browser))
        return False, "Prüfung fehlgeschlagen: %s\n%s\n(alles: %s)" % (
            ", ".join(n for n, _ in red)[:200], "\n".join("[%s]\n%s" % (n, f) if len(red) > 1 else f for n, f in red[:6]), LOG)
    for name, cmd, e in browser:
        code, since = run_logged(cmd, e)
        if code != 0:
            kept.update(red=[], after=True)
            return False, "Prüfung fehlgeschlagen: %s\n%s\n(alles: %s)" % (name[:200], failures(since), LOG)
    took = int(time.time() - start)
    text = "Geprüft in %d:%02d – %s; %s" % (
        took // 60, took % 60, "; ".join([n for n, _, _ in steps if not n.startswith("node")]
                                         + (["Tests " + " ".join(t[6:-3] for t in tests)] if tests else [])
                                         + [r[0] for r in runs if r[3] not in tests and not r[0].startswith("Seiten")
                                            or r[3] in tests and not r[0].startswith(("Seiten", r[3][6:-3]))]
                                         + [n for n, _, _ in browser]
                                         + (["%d Läufe nebeneinander" % JOBS] if len(runs) > 1 and JOBS > 1 else [])),
        "Seiten-Tests im Browser hier (Chromium, %s)%s, auf GitHub dazu die Safari-Engine" % (
            (lambda n: "1 Lauf" if n == 1 else "%d Läufe" % n)(sum(1 for r in runs if r[0].startswith("Seiten"))),
            "; unter Last rot, allein grün: " + ", ".join(loaded) if loaded else "")
        if pages else "Seiten-Tests im Browser: auf GitHub" + (" (Chromium startet hier nicht: `bash .claude/tools/setup.sh`)" if pages is None else ""))
    if delta is not None:
        text += ("\nSeit der letzten grünen Prüfung nur nachgeprüft, was die neuen Versionen auf main mitberühren (%d Dateien)%s; schon grün und nicht berührt: %s"
                 % (len(delta), " und was du seither geändert hast (%s)" % ", ".join(mine[:12] + ["…"] * (len(mine) > 12)) if mine else "",
                    " ".join(t[6:-3] for t in held) or "–"))
        if red_then:
            text += "\nZuletzt rot, jetzt grün: %s." % " ".join(t[6:-3] for t in red_then)
    if cut:
        text += ("\nKurz nachgeprüft: aus %s nur die Tests, die deine Änderung oder die neuen Versionen anfassen – den Rest prüft GitHub nach dem Push."
                 % " ".join(t[6:-3] for t in cut))
    return True, text


def night_files():
    """The test files the nightly run walks (its matrix names them) and the worlds they draw from."""
    try:
        text = open(os.path.join(ROOT, NIGHT), encoding="utf-8").read()
    except OSError:
        return []
    return sorted(set(re.findall(r"\btests:\s*\"?(tests/[A-Za-z0-9_]+\.py)", text)) | set(NIGHT_HELPERS))


_TEST = re.compile(r"^\s*(?:async )?def (test_\w+)\s*\(", re.M)


def test_names(text):
    return set(_TEST.findall(text or ""))


def new_random(files):
    """A random test new in these files: it needs a job of its own in the nightly run (test_workflows.NightJobs) -- found by
    GitHub only after the push before, main red for every chat."""
    base = out("merge-base", "HEAD", "origin/main") or "origin/main"
    names = lambda text: {n for n in test_names(text) if n.startswith("test_random")}
    return any(names(open(os.path.join(ROOT, f), encoding="utf-8").read()) - names(out("show", "%s:%s" % (base, f)))
               for f in files if re.match(r"tests/test_\w+\.py$", f) and os.path.exists(os.path.join(ROOT, f)))


def night_rules(files):
    """The two rules of the tests (CLAUDE.md, Prüfen): every new or changed part of the program brings cases for the nightly run
    -- lines added to one of its tests --, and no test is ever taken out (one that moved to another file is still there).
    -> what is wrong ("" when nothing). The way out is named and goes into the version's commit."""
    wrong = []
    base = out("merge-base", "HEAD", "origin/main") or "origin/main"
    nightly = night_files()
    program = [f for f in files if PROGRAM.match(f)]
    if program and nightly and not WHY["night"]:
        added = lambda f: (f in out("ls-files", "--others", "--exclude-standard").split() or
                           any(l.startswith("+") and not l.startswith("+++") for l in out("diff", base, "--", f).splitlines()))
        if not any(f in files and added(f) for f in nightly):
            wrong.append("Programm geändert (%s), aber kein neuer Fall im Nachtlauf. Jede neue oder geänderte Funktion braucht Fälle im "
                         "Nachtlauf (CLAUDE.md, Prüfen; wo welche hingehören: docs/rules/tests.md, „Nachtlauf für jede Funktion“) – in "
                         "einer dieser Dateien ergänzen: %s. Nur Code, den der Nachtlauf nicht ausführen kann (Swift, Starter, Installation): "
                         "--ohne-nachtlauf \"<Grund>\" – steht dann im Commit."
                         % (", ".join(program[:4]) + (" …" if len(program) > 4 else ""), ", ".join(os.path.basename(f) for f in nightly)))
    now, was = collections.Counter(), collections.Counter()          # (how often each name: test_random_cases of one class gone, another's still there)
    for f in glob.glob(os.path.join(ROOT, "tests", "*.py")):
        now.update(_TEST.findall(open(f, encoding="utf-8").read()))
    for f in out("ls-tree", "-r", "--name-only", base, "tests").split():
        if f.endswith(".py"):
            was.update(_TEST.findall(out("show", "%s:%s" % (base, f)) or ""))
    gone = sorted(was - now)
    named = {w.split(":")[0].strip() for w in WHY["gone"]}
    missing = [n for n in gone if n not in named]
    if missing:
        wrong.append("Test entfernt: %s. Tests werden nie gelöscht – nur, wenn sicher ist, dass der Test selbst falsch war (dann "
                     "--test-entfernt \"<Name>: <warum falsch>\", steht im Commit); umbenannt oder in eine andere Datei verschoben "
                     "zählt nicht als entfernt, wenn der Name bleibt." % ", ".join(missing))
    return "\n".join(wrong)


def checks(extra):
    """The checks for the files as they are now, run once per state in the background (a long test run outlasts one call):
    True green, False red (said), or the call ends with exit 5 while they still run. First, at once and every time: the rules
    of the tests (night_rules)."""
    wrong = night_rules(changed_files())
    if wrong:
        say("Prüfung fehlgeschlagen: " + wrong)
        return False
    key, new_files, tree = files_key(extra)
    with open(os.path.join(STATE, key + ".files"), "w", encoding="utf-8") as f:
        f.write("\n".join(new_files))
    result, pid_file = os.path.join(STATE, key + ".json"), os.path.join(STATE, key + ".pid")
    alive = running(key)
    if not os.path.exists(result) and not alive:
        files, main = changed_files(), base_rev()
        own = own_state(files, tree, main)
        delta, mine = since_green(own, extra, main) or (None, [])
        red, after = left_red() if delta is not None else ([], False)
        with open(os.path.join(STATE, key + ".plan"), "w", encoding="utf-8") as f:
            json.dump({"main": main, "files": files, "own": own, "delta": delta, "mine": mine, "before": green_main(), "red": red, "after": after}, f)
        open(LOG, "w").close()
        p = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--run-checks", key] + sum([["--tests", e] for e in extra], []),
                             cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        with open(pid_file, "w") as f:
            f.write(str(p.pid))
    started = os.path.getmtime(pid_file) if os.path.exists(pid_file) else time.time()
    deadline = time.time() + WAIT
    while not os.path.exists(result):
        try:
            pid = int(open(pid_file).read().strip())
            os.kill(pid, 0)
            if os.waitpid(pid, os.WNOHANG)[0] == pid:              # our own child that ended (a zombie still answers kill)
                raise OSError
        except ChildProcessError:
            pass                                                    # started by an earlier call: not our child, alive
        except (OSError, ValueError):
            time.sleep(1)
            if not os.path.exists(result):
                say("Die Prüfung brach ab (%s) – denselben Befehl erneut." % LOG)
                if os.path.exists(pid_file):
                    os.remove(pid_file)
                return False
        if time.time() > deadline:
            stop("Prüfung läuft noch (seit %d min) – denselben Befehl erneut aufrufen, sie läuft weiter." % ((time.time() - started) // 60), 5)
        time.sleep(2)
    r = json.load(open(result, encoding="utf-8"))
    say(r["text"])
    if not r["ok"]:
        os.remove(result)                       # after a fix the state differs anyway; the same state again: check again
    return r["ok"]


def running(key):
    """Whether a check of the state `key` runs just now."""
    try:
        os.kill(int(open(os.path.join(STATE, key + ".pid")).read().strip()), 0)
        return not os.path.exists(os.path.join(STATE, key + ".json"))
    except (OSError, ValueError):
        return False


def background(key, extra):
    """The worker of checks(): runs them and keeps the result for the key -- only if the files did not change meanwhile. Green:
    kept as the last check (GREEN), so that after newer versions on main only what they touch is checked again -- red ones too,
    once all tests ran: with what was red (left_red). One that broke off earlier (pyflakes, a name gone) says nothing of the tests."""
    listed = os.path.join(STATE, key + ".files")
    new_files = open(listed, encoding="utf-8").read().split("\n") if os.path.exists(listed) else []
    try:
        with open(os.path.join(STATE, key + ".plan"), encoding="utf-8") as f:
            plan = json.load(f)
    except (OSError, ValueError):
        plan = {}
    left = {}
    ok, text = run_checks(extra, plan.get("files"), plan.get("delta"), plan.get("before", ""), plan.get("mine") or [], plan.get("red") or [], bool(plan.get("after")), left)
    if files_key(extra, [f for f in new_files if f])[0] != key:      # what the tests make themselves does not count
        ok, text, left = False, "Dateien während der Prüfung geändert – denselben Befehl erneut.", {}
    if (ok or left) and plan.get("main"):
        with open(GREEN + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"main": plan["main"], "own": plan["own"], "extra": extra, "picks": PICKS, **left}, f)
        os.replace(GREEN + ".tmp", GREEN)
    with open(os.path.join(STATE, key + ".json.tmp"), "w", encoding="utf-8") as f:
        json.dump({"ok": ok, "text": text}, f)
    os.replace(os.path.join(STATE, key + ".json.tmp"), os.path.join(STATE, key + ".json"))
    try:
        os.remove(os.path.join(STATE, key + ".pid"))
    except OSError:
        pass


# ---------------------------------------------------------------- publishing


def by_line(given):
    keep = os.path.join(GIT_DIR, "kontor-by")
    if given:
        with open(keep, "w", encoding="utf-8") as f:
            f.write(given.strip())
        return given.strip()
    if os.path.exists(keep):
        return open(keep, encoding="utf-8").read().strip()
    stop('Einmal je Klon angeben: --by "<Modell>: <Link dieser Sitzung>" (aus den Hinweisen der Sitzung).', 2)


def bump(main_version, wanted):
    old = tuple(int(x) for x in main_version.strip().split("."))
    if wanted:
        new = tuple(int(x) for x in wanted.split("."))
        if len(new) != 3 or new <= old or new[0] != old[0]:
            stop("--version %s passt nicht zu main (%s)." % (wanted, main_version.strip()), 2)
        return wanted
    return "%d.%d.%d" % (old[0], old[1], old[2] + 1)


def changelog(version, points):
    path = os.path.join(ROOT, "CHANGELOG.md")
    text = open(path, encoding="utf-8").read()
    try:
        from zoneinfo import ZoneInfo
        now = datetime.now(ZoneInfo("Europe/Berlin"))
    except Exception:
        now = datetime.now()
    section = "## %s (%s)\n%s\n\n" % (version, now.strftime("%Y-%m-%d %H:%M"), "\n".join("- " + p for p in points))
    i = text.find("\n## ")
    text = (text[:i + 1] + section + text[i + 1:]) if i >= 0 else text.rstrip("\n") + "\n\n" + section
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def number_roadmap(version, back=False):
    """ROADMAP.md: NUMBER_LATER -> "umgesetzt in <version>" (back: the other way, for a version that did not get out -- its
    number is new, no line on main can name it). Before, a chat learnt the number only from the push and brought it in with
    a version of its own ("roadmap: ... came in X"): one in twenty versions, each a run on GitHub and an overtaking for the
    others. -> whether the file changed."""
    path = os.path.join(ROOT, ROADMAP)
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return False
    done = "umgesetzt in " + version
    new = re.sub(re.escape(done) + r"(?!\d)", NUMBER_LATER, text) if back else text.replace(NUMBER_LATER, done)
    if new == text:
        return False
    with open(path, "w", encoding="utf-8") as f:
        f.write(new)
    return True


def back_to_wip(version=""):
    """The version commit -- or the own work with VERSION and changelog already written -- back to plain own work (both files
    as on the main below it, the roadmap's number for `version` back to NUMBER_LATER)."""
    git("checkout", "HEAD~1", "--", *OWN, check=True)
    if version and number_roadmap(version, back=True):
        git("add", ROADMAP, check=True)
    git("commit", "--amend", "-q", "--no-verify", "-m", "wip", check=True)


def load(name, *path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *path))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def guard():
    return load("kontor_guard", ".claude", "hooks", "guard.py")


def leftover():
    """What a call of this script left behind and could not take back itself (killed at the tool's time limit, the machine
    gone) -- known as its own by the note it keeps while it writes a version (SENDING): the version commit that never got
    out, or VERSION and the changelog written and not committed yet (killed while the tests that read them ran). Taken back
    to plain own work, as every other end does (back_to_wip) -- before 3.18.0 the commit stayed, and the way out the next
    call named led back to itself once main had moved on. A version that is out stays, of course. And a commit "X.Y.Z: ..."
    that never got out and is not this script's -- made by hand -- is not replaced without a word: the call stops and says
    how to make plain work of it."""
    try:
        sending = open(SENDING, encoding="utf-8").read().strip()
    except OSError:
        sending = ""
    m = re.match(r"(\d+\.\d+\.\d+): ", out("log", "-1", "--format=%s"))
    if m and out("show", "HEAD:VERSION") == m.group(1) and out("rev-parse", "--verify", "-q", "HEAD~1"):
        git("fetch", "-q", "origin", "main")
        if git("merge-base", "--is-ancestor", "HEAD", "origin/main").returncode != 0 \
                and not set(OWN) - set(out("diff", "--name-only", "HEAD~1", "HEAD").splitlines()):       # not out, and both files written
            if sending != m.group(1):
                stop("Der oberste Commit „%s“ trägt eine Versionsnummer, ist nie veröffentlicht und stammt nicht von diesem Skript "
                     "(von Hand gemacht?) – es ersetzt ihn nicht ungefragt. VERSION und CHANGELOG.md schreibt nur dieses Skript: "
                     "`git checkout HEAD~1 -- VERSION CHANGELOG.md && git commit --amend -m wip` (deine übrigen Änderungen darin "
                     "bleiben), dann denselben Befehl erneut – die Punkte als Argumente." % out("log", "-1", "--format=%s")[:80], 4)
            back_to_wip(m.group(1))
            say("Ein liegen gebliebener Versions-Commit (%s, nie veröffentlicht) ist zurückgenommen – deine Arbeit darin ist unverändert." % m.group(1))
    elif sending and out("status", "--porcelain", "--", *OWN):
        git("checkout", "HEAD", "--", *OWN, check=True)
        number_roadmap(sending, back=True)
        say("VERSION und Changelog eines abgebrochenen Laufs (%s, nie veröffentlicht) sind zurückgenommen – deine Arbeit ist unverändert." % sending)
    forget(SENDING)


def send(version, subject, points, by, seen, stale):
    """VERSION and the changelog written, the tests that read them, the version commit made, locked and pushed: "" when it is
    out, else why it was overtaken (main has moved: once more from the newer main) -- or the script stops and says why.
    Whatever happens in between -- a test fails, the lock breaks, the push gets no answer, the call is cut off (finally) --,
    the clone is left with plain own work, never with a version that is not out."""
    is_out = False
    try:
        with open(SENDING, "w", encoding="utf-8") as f:                 # (for the call after one that was killed: leftover)
            f.write(version + "\n")
        with open(os.path.join(ROOT, "VERSION"), "w", encoding="utf-8") as f:
            f.write(version + "\n")
        changelog(version, points)
        numbered = number_roadmap(version)
        wrong = written_right()
        if wrong:
            stop("Prüfung fehlgeschlagen mit VERSION %s und ihrem Changelog-Abschnitt:\n%s\n(alles: %s)\nNicht veröffentlicht. "
                 "Beheben, dann denselben Befehl erneut." % (version, wrong, LOG), 1)
        git("add", *(OWN + ((ROADMAP,) if numbered else ())), check=True)
        body = [by] + (["Ohne neuen Fall im Nachtlauf: " + WHY["night"]] if WHY["night"] else []) + ["Test entfernt: " + w for w in WHY["gone"]]
        git("commit", "--amend", "-q", "--no-verify", "-m", "%s: %s" % (version, subject), "-m", "\n".join(body), check=True)
        try:
            why = guard_says(seen)
        except Exception as e:
            stop("Die Sperre vor dem Push ist selbst fehlgeschlagen (%s: %s) – nichts veröffentlicht, deine Arbeit liegt als ein Commit "
                 "hier. Ursache beheben (.claude/hooks/guard.py), dann denselben Befehl erneut." % (type(e).__name__, e), 4)
        if why.startswith(stale):       # main moved in the seconds since it was fetched: overtaken, as when GitHub refuses the push
            return why
        if why:
            stop("Gesperrt vor dem Push: " + why, 4)
        try:                            # Git's own hook (.githooks/pre-push) checks once more; it is told where the work began
            r = git("-c", "push.negotiate=true", "push", "-q", "origin", "HEAD:main", timeout=PUSH_WAIT, env=dict(os.environ, KONTOR_SEEN=seen))
        except subprocess.TimeoutExpired:
            stop("Push nach %d Sekunden ohne Antwort abgebrochen – VERSION und Changelog wieder wie auf main, deine Arbeit liegt als ein "
                 "Commit hier. Ob GitHub ihn doch angenommen hat, zeigt `git fetch origin main && git log -1 origin/main`; sonst denselben "
                 "Befehl erneut." % PUSH_WAIT, 4)
        if r.returncode == 0:
            is_out = True
            return ""
        # overtaken: GitHub has a main this push does not hold -- Git's words for it (also when main moved while the push was on
        # its way: "is at ... but expected ..."), or the push hook's. Anything else (a protected branch, no right to write, no
        # network, another lock of the hook) is said as it is, not tried again
        if not re.search(r"fetch first|non-fast-forward|is at [0-9a-f]+ but expected|" + re.escape(stale), r.stderr):
            stop("Push fehlgeschlagen – nichts veröffentlicht:\n" + r.stderr.strip()[-600:], 4)
        return r.stderr.strip()[-600:] or "abgelehnt"
    finally:
        if not is_out:
            back_to_wip(version)
        forget(SENDING)


def personal(texts):
    """What of the commit's own words -- [(what, text)]: subject, changelog points, --by -- looks personal, by the same
    patterns as the files (tests/test_privacy.py): they go into the public history with the version and cannot be taken back."""
    if not os.path.exists(os.path.join(ROOT, PRIVACY)):
        return []
    priv = load("kontor_privacy", PRIVACY)
    texts = list(texts) + [("Autor der Commits (git config user.email)", priv.without_claude(out("var", "GIT_AUTHOR_IDENT") + "\n" + out("var", "GIT_COMMITTER_IDENT")))]
    return [x for what, text in texts for x in priv.found_in(what, text)]


WIP_BRANCH = re.compile(r"claude/[\w.-]+")


def own_branch(given=""):
    """The session's branch claude/...: the one given, the one this working tree saved on last, the one this checkout is on, or
    (a worktree beside it) the clone's own."""
    try:
        with open(SAVED_ON, encoding="utf-8") as f:
            given = given or f.read().strip()
    except OSError:
        pass
    if given:
        return given
    for repo in (ROOT, os.path.dirname(os.path.abspath(os.path.join(ROOT, out("rev-parse", "--git-common-dir"))))):
        name = subprocess.run(["git", "-C", repo, "symbolic-ref", "-q", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        if WIP_BRANCH.fullmatch(name):
            return name
    return ""


def ref(name):
    """The commit a reference names, "" without it."""
    return out("rev-parse", "-q", "--verify", name + "^{commit}")


def raw(*args, given=None):
    """Git's answer in bytes: names and contents as they are (no quoting, no guess at their encoding). A question Git does not
    answer is no "nothing found"."""
    r = subprocess.run(["git", "-C", ROOT] + list(args), input=given, capture_output=True, timeout=300)
    if r.returncode != 0:
        stop("Was hinausginge, lässt sich nicht durchsuchen – nichts gesichert:\n" + r.stderr.decode("utf-8", "replace").strip()[-600:], 4)
    return r.stdout


def going_out(tip, known):
    """What a push of tip brings to GitHub beyond main and what was saved before (known): every version of every file in any of its
    commits, under every name it had, their messages and authors -- as (what of it is personal or cannot be looked through,
    pictures and the like: only named). Of a file only its lines that main does not have: what is published already is no news."""
    priv = load("kontor_privacy", PRIVACY)
    beyond = [tip, "--not", "origin/main"] + ([known] if known else [])
    found = priv.found_in("Commit", priv.without_claude(raw("log", "--format=%an <%ae>%n%cn <%ce>%n%B", *beyond).decode("utf-8", "replace")))
    # every (name, content) a commit brought, commit by commit (rev-list names each content once: a file renamed or copied kept its
    # other name to itself); of a merge what none of its parents had. ":<mode>.. <mode> <sha>.. <sha> <status>\0<name>\0"
    cells, sent = raw("-c", "log.showRoot=true", "log", "-c", "--raw", "-z", "--no-abbrev", "--no-renames", "--format=", *beyond).split(b"\0"), {}
    for i, cell in enumerate(cells[:-1]):
        if re.fullmatch(rb"\n?:+\d{6} [0-7 ]*[0-9a-f ]{40,}[A-Z]+\d*", cell):
            n = len(cell.strip()) - len(cell.strip().lstrip(b":"))
            part = cell.strip().lstrip(b":").split(b" ")
            if part[2 * n + 1].strip(b"0"):                    # (not: taken away)
                sent.setdefault(cells[i + 1].decode("utf-8", "replace"), {})[part[2 * n + 1]] = part[n]
    shas = sorted({sha for per in sent.values() for sha, mode in per.items() if mode != b"160000"})       # (another repository's commit: only its name goes)
    answer, at, contents = raw("cat-file", "--batch", given=b"\n".join(shas) + b"\n") if shas else b"", 0, {}
    while at < len(answer):                                    # "<sha> <type> <size>\n<content>\n"
        head, at = answer[at:answer.index(b"\n", at)].split(), answer.index(b"\n", at) + 1
        contents[head[0]] = answer[at:at + int(head[2])]
        at += int(head[2]) + 1
    pictures = set()
    for name in sorted(sent):
        found += priv.found_in("Dateiname", name)
        there = subprocess.run(["git", "-C", ROOT, "show", "origin/main:" + name], capture_output=True)
        was = set(there.stdout.split(b"\n")) if there.returncode == 0 else None
        for sha, mode in sent[name].items():
            content = contents.get(sha, b"")
            if was is None and len(content) > BIG:
                found.append("%s: neu und über 2 MB" % name)
            if name.lower().endswith(priv.DOCUMENTS) and mode != b"120000":        # (a link's content is where it leads)
                found.append("%s: ein Dokument, nicht zu durchsuchen" % name)
                continue
            if name.lower().endswith(priv.BINARY) and mode != b"120000":
                pictures.add(name)
                continue
            try:
                text = b"\n".join(line for line in content.split(b"\n") if was is None or line not in was).decode("utf-8")
                assert "\0" not in text
            except (UnicodeDecodeError, AssertionError):
                found.append("%s: kein lesbarer Text, nicht zu durchsuchen" % name)
                continue
            found += priv.found_in(name, text, priv.made_up(name))
    return list(dict.fromkeys(found)), sorted(pictures)


NO_BASE = ("Kein gemeinsamer Stand mit origin/main in diesem Klon (flach geholt? `git rev-parse --is-shallow-repository`) – mehr "
           "Geschichte holen: `git fetch --deepen=200 origin main` (reicht es nicht: erneut, oder `git fetch --unshallow origin main`), "
           "dann denselben Befehl erneut. ")
SAVED, SAVED_HERE = "refs/kontor/saved", "refs/worktree/kontor-saved"       # what this clone / this working tree saved last on GitHub


def put_wip(branch, tree, before):
    """The commit of a saved state on the session's branch: its tree on the own commits and on what was saved before. "" or why not."""
    head = out("rev-parse", "HEAD")
    parents = ["-p", head] + (["-p", before] if before and git("merge-base", "--is-ancestor", before, head).returncode != 0 else [])
    tip = git("commit-tree", tree, *parents, "-m", "wip: unfinished work, not checked", check=True).stdout.strip()
    found, pictures = going_out(tip, before)
    if found:
        return ("Persönliches oder nicht zu Durchsuchendes im Zwischenstand (öffentliches Repo, nicht zurückzuholen; auch in früheren "
                "eigenen Commits) – nichts gesichert:\n- " + "\n- ".join(found[:20])), pictures
    sent = git("push", "--no-follow-tags", "origin", "%s:refs/heads/%s" % (tip, branch))        # (a tag's text was not searched)
    if sent.returncode != 0:
        return "Der Zwischenstand ist nicht gesichert – GitHub lehnt ab:\n" + sent.stderr.strip()[-600:], pictures
    for name in (SAVED, SAVED_HERE):
        git("update-ref", name, tip)
    with open(SAVED_ON, "w", encoding="utf-8") as f:
        f.write(branch + "\n")
    return "", pictures


def saved_far(branch):
    """What lies on the session's branch on GitHub, fetched: its commit, "" for nothing, None: GitHub does not answer."""
    far = git("ls-remote", "origin", "refs/heads/" + branch)
    if far.returncode != 0:
        return None
    before = far.stdout.split()[0] if far.stdout.split() else ""
    return before if not before or git("fetch", "-q", "origin", "refs/heads/" + branch).returncode == 0 else None


def names_differing(a, b):
    return {x for x in raw("diff", "--name-only", "-z", "--no-renames", a, b).split(b"\0") if x}


def left_open(state, tree, version=()):
    """The files a saved state had changed that tree does not hold as they were there -- without those the version changed itself
    (the work went on after it was saved)."""
    since = out("merge-base", state, "origin/main")
    if not since:
        return ["?"]
    return sorted(os.fsdecode(x) for x in (names_differing(since, state) & names_differing(state, tree)) - set(version))


def take_up():
    """Before publishing: a saved state this clone merged is its own from here on (it is squashed into the version right after,
    and nothing would tell any more where it came from)."""
    branch = own_branch()
    try:
        far = saved_far(branch) if WIP_BRANCH.fullmatch(branch) else ""
        if far and far != ref(SAVED_HERE) and git("merge-base", "--is-ancestor", far, "HEAD").returncode == 0:
            git("update-ref", SAVED_HERE, far)
    except subprocess.TimeoutExpired:
        pass


def save_wip(given=""):
    """--sichern: the working tree as it stands (index and branch untouched) as a commit on the session's branch on GitHub."""
    branch = own_branch(given)
    if not WIP_BRANCH.fullmatch(branch):
        stop("Welcher Zweig? `--sichern claude/<name>` – der Zweig dieser Sitzung (nie main).", 2)
    before = saved_far(branch) if git("fetch", "-q", "origin", "main").returncode == 0 else None
    if before is None:
        stop("GitHub nicht erreichbar – der Zwischenstand ist nicht gesichert.", 4)
    base = out("merge-base", "HEAD", "origin/main")
    if not base:
        stop(NO_BASE + "Nichts gesichert.", 4)
    fd, index = tempfile.mkstemp(prefix="kontor-index-")
    os.close(fd); os.remove(index)
    try:
        env = dict(os.environ, GIT_INDEX_FILE=index)
        git("read-tree", "HEAD", check=True, env=env)
        git("add", "-A", check=True, env=env)
        tree = git("write-tree", check=True, env=env).stdout.strip()
    finally:
        if os.path.exists(index):
            os.remove(index)
    if before and before != ref(SAVED_HERE) and git("merge-base", "--is-ancestor", before, "HEAD").returncode != 0 and left_open(before, tree):
        stop("Auf %s liegt schon ein Zwischenstand, den dieser Arbeitsbaum nicht kennt – er ginge verloren. Erst übernehmen: eigene "
             "Änderungen committen, `git fetch origin %s && git merge --no-edit FETCH_HEAD`, dann erneut. Gehört er zu einem anderen "
             "Arbeitsbaum oder Chat: `--sichern claude/<eigener Name>`." % (branch, branch), 4)
    if before and git("merge-base", "--is-ancestor", out("merge-base", before, "origin/main") or before, "HEAD").returncode != 0:
        # (both are parents of the commit saved: the versions in between would count as taken back on purpose)
        stop("Der Zwischenstand auf %s beruht auf einer neueren Version von main als dein Arbeitsbaum – so gesichert, nähme er sie zurück. Erst "
             "Eigenes committen, `git pull --rebase origin main`, dann erneut." % branch, 4)
    if before and tree == out("rev-parse", before + "^{tree}"):
        return say("Schon gesichert: %s auf GitHub entspricht deinem Stand." % branch)
    files = raw("diff", "--name-status", "--no-renames", base, tree).decode("utf-8", "replace").splitlines()
    if not before and not files:
        return say("Nichts zu sichern: kein Unterschied zu main.")
    why, pictures = put_wip(branch, tree, before)
    if why:
        stop(why, 4)
    if not files:
        return say("Zwischenstand auf GitHub geleert: %s entspricht main, nichts mehr offen." % branch)
    new = [x.split("\t", 1)[1] for x in files if x.startswith("A")]
    say("Zwischenstand gesichert (ungeprüft, keine Version): %s, %d %s gegenüber main%s%s.\nIn einem neuen Klon weiter: "
        "`git fetch origin %s && git merge --no-edit FETCH_HEAD`." % (branch, len(files), "Datei" if len(files) == 1 else "Dateien",
                                                                     ", neu: " + ", ".join(new[:12]) + (" …" if len(new) > 12 else "") if new else "",
                                                                     " – nicht durchsucht: " + ", ".join(pictures[:12]) if pictures else "", branch))


def empty_wip():
    """After publishing: what this working tree had saved is in main now -- the branch says so, or a new clone would bring it back.
    Only a state this very tree saved or took up, and only where the version holds it: work put aside for the version stays there,
    named. Whatever fails here leaves the version as it is."""
    try:
        branch, mine = own_branch(), ref(SAVED_HERE)
        if not mine or not WIP_BRANCH.fullmatch(branch) or saved_far(branch) != mine or not names_differing(out("merge-base", mine, "origin/main"), mine):
            return
        left = left_open(mine, "HEAD", names_differing("HEAD~1", "HEAD"))
        if left:
            return say("Der Zwischenstand auf %s bleibt liegen – nicht in dieser Version: %s%s. Ist davon nichts mehr offen: `release.py --sichern` "
                       "leert den Zweig." % (branch, ", ".join(left[:12]), " …" if len(left) > 12 else ""))
        why = put_wip(branch, out("rev-parse", "HEAD^{tree}"), mine)[0]
        if why:
            say(why)
    except (SystemExit, subprocess.SubprocessError, OSError) as e:
        say("Veröffentlicht ist die Version; nur der Zwischenstand auf GitHub ist nicht geleert (%s) – nachholen: `release.py --sichern`." % type(e).__name__)


def written_right():
    """The tests that read VERSION and CHANGELOG.md, with the new version in them (the checks ran before it was written):
    "" or what failed."""
    if not os.path.exists(os.path.join(ROOT, WRITTEN[0])):
        return ""
    code, since = run_logged([PY, "-m", "pytest", "-q", "-p", "no:cacheprovider"] + WRITTEN, dict(os.environ, TZ="Europe/Berlin"))
    return "" if code in (0, 5) else failures(since)            # 5: none of these tests here


def guard_says(seen):
    """The lock before the push, knowing the main the work was built on: lines of versions already in it the work changed on
    purpose (named, so it can be traced); lines of versions after it lost lock it -- unless KONTOR_PUSH_OK=1: only where what the
    other version meant by them stays (overtaken by the chat's own decided change; named to the user), else after the user's yes."""
    g = guard()
    why = g.push_check("git push origin HEAD:main", ROOT, seen=seen)
    if not why:
        mine = g.lost_lines(ROOT, "origin/main", "HEAD")
        if mine:
            say("Bewusst geändert: %d Zeile(n) aus %s – standen schon in deinem Ausgangsstand %s."
                % (len(mine), ", ".join(sorted({g._subject(ROOT, c) for c, f, l in mine})), out("show", seen + ":VERSION") or seen[:7]))
    elif os.environ.get("KONTOR_PUSH_OK") == "1" and why.startswith("Dein Stand löscht Zeilen von Versionen"):
        say("KONTOR_PUSH_OK=1 – fremde Zeilen ersetzt (ihre Absicht bleibt erhalten oder der Nutzer hat zugestimmt; dem Nutzer nennen):\n"
            + why.split("\nDie fremde Version")[0])
        return ""
    return why


def seen_base(base):
    """The main the own work was built on: the oldest of the fork point now and the one kept from a run that stopped at a
    conflict (after `git rebase --continue` the fork point is already the newer main -- what came there the work never had)."""
    try:
        kept = open(SEEN, encoding="utf-8").read().strip()
    except OSError:
        kept = ""
    if kept and git("merge-base", "--is-ancestor", kept, base).returncode == 0:
        return kept
    return base


def forget(note):
    try:
        os.remove(note)
    except OSError:
        pass


def forget_seen():
    forget(SEEN)


def theirs(seen, files):
    """Per file in a conflict: the newer versions on main that changed it since the work's own start."""
    lines = []
    for f in files:
        vs = out("log", "--format=%s", "%s..origin/main" % seen, "--", f).splitlines()
        lines.append("- %s: %s" % (f, "; ".join(v[:70] for v in vs[:3]) or "?"))
    return "\n".join(lines)


def repo_slug():
    m = re.search(r"github\.com[/:]([^/]+/[^/]+?)(?:\.git)?/?$", out("remote", "get-url", "origin"))
    return m.group(1) if m else "stecrz/Kontor"


def wait_for_github(sha):
    slug, deadline = repo_slug(), time.time() + 540
    while time.time() < deadline:
        r = subprocess.run(["gh", "run", "list", "-R", slug, "-c", sha, "-L", "1", "--json", "databaseId,status,conclusion"],
                           capture_output=True, text=True)
        runs = json.loads(r.stdout or "[]") if r.returncode == 0 else []
        if runs and runs[0]["status"] == "completed":
            if runs[0]["conclusion"] == "success":
                return say("GitHub: grün.")
            jobs = subprocess.run(["gh", "run", "view", str(runs[0]["databaseId"]), "-R", slug, "--json", "jobs", "-q",
                                   '.jobs[] | select(.conclusion=="failure") | .name'], capture_output=True, text=True).stdout.strip()
            return say("GitHub: ROT (%s) – %s\nFehler: gh run view %s -R %s --log-failed | grep -E 'FAILED|Error' | head -30"
                       % (runs[0]["conclusion"], jobs.replace("\n", "; "), runs[0]["databaseId"], slug))
        time.sleep(20)
    say("GitHub: läuft noch – Ergebnis meldet das Lagebild.")


def publish(subject, points, by, wanted, wait, extra):
    if git("rev-parse", "--verify", "-q", "origin/main").returncode != 0:
        git("fetch", "-q", "origin", "main", check=True)
    if os.path.exists(os.path.join(GIT_DIR, "rebase-merge")) or os.path.exists(os.path.join(GIT_DIR, "rebase-apply")):
        stop("Ein Rebase ist noch offen: Konflikte lösen, `git add`, `git rebase --continue`, dann erneut.", 3)
    leftover()
    base = out("merge-base", "HEAD", "origin/main")
    if not base:                        # a shallow clone whose history no longer reaches main: never "nothing to publish"
        stop(NO_BASE + "Nichts veröffentlicht, deine Änderungen liegen unverändert hier.", 4)
    git("add", "-A", check=True)
    take_up()
    big = [f for f in out("diff", "--cached", "--name-only", "--diff-filter=A", base).splitlines()
           if os.path.isfile(os.path.join(ROOT, f)) and os.path.getsize(os.path.join(ROOT, f)) > BIG]
    if big:
        stop("Neue große Dateien (über 2 MB) – gehören die wirklich ins Repo? %s\nSonst entfernen bzw. in .gitignore." % ", ".join(big), 4)
    if [f for f in out("diff", "--cached", "--name-only", base).splitlines() if f in OWN]:
        # (against the commit the work sits on -- not origin/main: once main has moved on, that led back to this very stop)
        stop("VERSION und CHANGELOG.md schreibt nur dieses Skript: `git checkout %s -- VERSION CHANGELOG.md` (der Stand, auf dem deine "
             "Arbeit sitzt), Punkte als Argumente." % base[:12], 4)
    if not out("diff", "--cached", "--name-only", base):
        forget_seen()
        stop("Nichts zu veröffentlichen.", 0)
    seen = seen_base(base)
    with open(SEEN, "w", encoding="utf-8") as f:
        f.write(seen + "\n")
    git("reset", "-q", "--soft", base, check=True)                     # own work as one commit on the main it was built on
    git("commit", "-q", "--no-verify", "-m", "wip", check=True)
    refused, stale = "", guard().STALE
    for attempt in range(4):
        git("fetch", "-q", "origin", "main", check=True)
        behind = git("merge-base", "--is-ancestor", "origin/main", "HEAD").returncode != 0
        if behind and running(files_key(extra)[0]):
            # a check of this very state runs: it runs to its end first (every newer version on main started all checks anew,
            # five times in an hour), then the work goes onto the newer main and only what the newer versions touch is checked again
            say("main ist weiter – die laufende Prüfung läuft zu Ende, danach nur nachprüfen, was die neuen Versionen berühren.")
        elif behind:
            r = git("rebase", "-q", "origin/main")
            if r.returncode != 0:
                files = out("diff", "--name-only", "--diff-filter=U").splitlines()
                stop("Konflikt: eine neuere Version auf main hat dieselben Stellen geändert wie du (deine Arbeit beruht auf %s):\n%s\n"
                     "Zwischen `<<<<<<< HEAD` und `=======` steht ihr Teil – der neuere, schon veröffentlichte Stand –, bis `>>>>>>> … (wip)` "
                     "deiner, der ihn nicht kannte. "
                     "Beide Absichten zusammenführen, Fremdes nie verwerfen; Unvereinbares dem Nutzer mit Empfehlung vorlegen. Dann "
                     "`git add`, `git rebase --continue`, denselben Befehl erneut – die Sperre prüft, dass keine ihrer Zeilen verloren ging."
                     % (out("show", seen + ":VERSION") or seen[:7], theirs(seen, files) or "?"), 3)
        if out("rev-parse", "HEAD") == out("rev-parse", "origin/main"):
            forget_seen()
            stop("Nichts mehr zu veröffentlichen – steckt schon in main.", 0)
        if not checks(extra):                                           # per state: after a rebase onto new versions again
            stop("Nicht veröffentlicht. Beheben, dann denselben Befehl erneut.", 1)
        git("fetch", "-q", "origin", "main", check=True)
        if git("merge-base", "--is-ancestor", "origin/main", "HEAD").returncode != 0:
            say("main ist während der Prüfung weiter – neu daraufsetzen.")
            continue
        version = bump(out("show", "origin/main:VERSION"), wanted)
        refused = send(version, subject, points, by, seen, stale)
        if not refused:
            forget_seen()
            sha = out("rev-parse", "HEAD")
            git("fetch", "-q", "origin", "main")
            n = len(out("diff", "--name-only", "HEAD~1", "HEAD").splitlines())
            added = out("diff", "--name-only", "--diff-filter=A", "HEAD~1", "HEAD").splitlines()
            say("%s veröffentlicht (%s, %d Dateien%s). Tests auf GitHub laufen; ein rotes Ergebnis meldet das Lagebild."
                % (version, sha[:7], n, ", neu: " + ", ".join(added[:12]) + (" …" if len(added) > 12 else "") if added else ""))
            empty_wip()
            if wait:
                wait_for_github(sha)
            return
        say("Ein anderer Chat war schneller – neu daraufsetzen, prüfen, nächste Nummer.")
    stop("Viermal überholt – denselben Befehl erneut. Zuletzt:\n" + refused, 4)


def main():
    args, by, wanted, wait, check_only, extra, worker, keep = [], None, None, False, False, [], None, False
    it = iter(sys.argv[1:])
    for a in it:
        if a == "--by":
            by = next(it, "")
        elif a == "--version":
            wanted = next(it, "")
        elif a == "--tests":
            extra.append(next(it, ""))
        elif a == "--wait":
            wait = True
        elif a == "--ohne-nachtlauf":
            WHY["night"] = next(it, "").strip()
        elif a == "--test-entfernt":
            WHY["gone"].append(next(it, "").strip())
            if not re.fullmatch(r"test_\w+\s*:\s*\S.*", WHY["gone"][-1], re.S):
                stop("--test-entfernt braucht Name und Grund: \"<Name>: <warum der Test falsch war>\".", 2)
        elif a == "--check":
            check_only = True
        elif a == "--zeiten":
            return save_times()
        elif a == "--sichern":
            keep = True
        elif a == "--run-checks":
            worker = next(it, "")
        elif a in ("-h", "--help"):
            stop(__doc__, 0)
        else:
            args.append(a)
    os.chdir(ROOT)
    if worker:
        return background(worker, extra)
    if git("config", "core.hooksPath").stdout.strip() != ".githooks":
        git("config", "core.hooksPath", ".githooks")
    if keep:
        return save_wip(args[0] if args else "")
    if check_only:
        if git("rev-parse", "--verify", "-q", "origin/main").returncode != 0:
            git("fetch", "-q", "origin", "main")
        sys.exit(0 if checks(extra) else 1)
    if len(args) < 2:
        stop(__doc__, 2)
    subject, points = args[0].strip(), [re.sub(r"^\s*-\s*", "", p).strip() for p in args[1:]]
    if re.match(r"^\d+\.\d+\.\d+", subject) or "\n" in subject:
        stop("Betreff ohne Versionsnummer, eine Zeile (die Nummer setzt das Skript).", 2)
    bad = [p for p in points if not POINT.match(p)]
    if bad:
        stop("Changelog-Punkt je eine Zeile mit Bezug vorn („KI-Assistent: …“, nur Regeln/Tests/CI: „Entwicklung: …“): %s" % bad[0], 2)
    by = by_line(by)
    found = personal([("Betreff", subject)] + [("Changelog-Punkt", p) for p in points] + [("--by", by)]
                     + [("--ohne-nachtlauf", WHY["night"])] + [("--test-entfernt", w) for w in WHY["gone"]])
    if found:                           # before anything is committed: the repository is public, its history stays
        stop("Persönliches in dem, was mit der Version veröffentlicht würde (öffentliches Repo, nicht zurückzuholen) – ohne es neu "
             "schreiben:\n- " + "\n- ".join(found), 4)
    for sig in (signal.SIGTERM, signal.SIGHUP):     # cut off (the tool's time limit): ends as an exit, so that what is half done is taken back
        signal.signal(sig, lambda number, frame: sys.exit(128 + number))
    publish(subject, points, by, wanted, wait, extra)


if __name__ == "__main__":
    main()
