"""The workflow files GitHub runs: a key twice in one mapping (3.17.21: two `env:` in one step) and GitHub does not start the
run at all -- no tests for any push until it is fixed. Python's own YAML readers let the last one win, so this checks with the
standard library alone: per mapping (a list item starts a new one), each key once; text of block scalars (`run: |`) is skipped.
Also a plain (unquoted) value with ": " in it (3.17.64: `- name: Browsers (the click paths: Chromium …)`) -- YAML reads a second
key there, GitHub rejects the file and the nightly run never starts.
And the night's jobs (NightJobs): each runs exactly one random test -- two in one job take twice the time and are cancelled;
the night at 3:05 German time by GitHub's own schedule (Night). On GitHub a browser that is not there is an error, not a skip
(Browsers: KONTOR_BROWSERS in both workflows, read by tests/conftest.py)."""
import ast
import glob
import importlib.util
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = re.compile(r'^( *)(- +)?([A-Za-z_][\w.-]*|"[^"]*"|\'[^\']*\'):(?=\s|$)')


def duplicate_keys(text, colons=None):
    """(line, key) for every key that a mapping already has; colons: a list that gets (line, key) of every plain value with
    ": " in it (or ending in ":")."""
    found, stack, block = [], [], None
    for no, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        ind = len(line) - len(line.lstrip(" "))
        if block is not None:
            if ind > block:
                continue
            block = None
        m = KEY.match(line)
        if not m:
            continue
        col, dash, key = m.start(3), bool(m.group(2)), m.group(3)
        while stack and (stack[-1][0] > col or (dash and stack[-1][0] == col)):
            stack.pop()
        if stack and stack[-1][0] == col:
            if key in stack[-1][1]:
                found.append((no, key))
            stack[-1][1].add(key)
        else:
            stack.append((col, {key}))
        rest = line[m.end():].split(" #")[0].strip()
        if rest[:1] in ("|", ">"):
            block = col
        elif colons is not None and rest and rest[0] not in "\"'{[&*!" and (": " in rest or rest.endswith(":")):
            colons.append((no, key))
    return found


class Workflows(unittest.TestCase):
    def test_foreign_actions_are_pinned(self):
        """A tag can be moved to other code afterwards (it has happened: tj-actions, March 2025), a commit cannot: each action is
        named by its commit, the version beside it for people. A new one: `git ls-remote --tags https://github.com/<owner>/<action>`."""
        used = [(os.path.basename(p), line.strip()) for p in glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml"))
                for line in open(p, encoding="utf-8") if re.match(r"\s*(- )?uses:", line)]
        self.assertGreater(len(used), 5)
        self.assertEqual([x for x in used if not re.search(r"uses: (\./\S*|[\w.-]+/[\w./-]+@[0-9a-f]{40}\s+# v\d+(\.\d+)+\b.*)$", x[1])], [])

    def test_no_key_twice(self):
        files = sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml")))
        self.assertTrue(files)
        for f in files:
            with open(f, encoding="utf-8") as fh:
                self.assertEqual(duplicate_keys(fh.read()), [], os.path.basename(f))

    def test_no_colon_in_a_plain_value(self):
        for f in sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml"))):
            got = []
            with open(f, encoding="utf-8") as fh:
                duplicate_keys(fh.read(), got)
            self.assertEqual(got, [], os.path.basename(f) + ": quote the value")

    def test_finds_a_colon_in_a_plain_value(self):
        got = []
        duplicate_keys("steps:\n  - name: Browsers (the click paths: Chromium)\n    if: matrix.browsers\n"
                       "  - name: \"Quoted: fine\"\n    run: |\n      echo a: b\n    env:\n      URL: https://x.org  # c: d\n"
                       "      M: {a: 1}\n", got)
        self.assertEqual(got, [(2, "name")])

    def test_finds_what_stopped_github(self):
        bad = ("jobs:\n  t:\n    steps:\n      - name: Tests\n        env:\n          TZ: Europe/Berlin\n"
               "        run: |\n          env: not a key\n          echo x\n        env:\n          A: '1'\n"
               "      - name: Next\n        env:\n          TZ: x\n")
        self.assertEqual(duplicate_keys(bad), [(10, "env")])
        ok = "a:\n  - b: 1\n    c: 2\n  - b: 3\n    c: 4\nd: |\n  d: inside\n  d: inside\ne: 5\n"
        self.assertEqual(duplicate_keys(ok), [])

    def test_only_the_step_that_hangs_on_the_net_may_fail(self):
        # `continue-on-error` hides a failure: the update from the version before had it "for a few versions" and did not count
        # for 162 of them. Only the real llama.cpp keeps it (GitHub, Hugging Face, the release of the day) -- and says a
        # failure in the run's summary, in a step of its own
        steps = {}
        for f in sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml"))):
            with open(f, encoding="utf-8") as fh:
                for step in re.split(r"(?m)^      - ", fh.read())[1:]:
                    if re.search(r"(?m)^\s+continue-on-error:", step):
                        steps[os.path.basename(f) + ": " + step.split("\n")[0]] = step
        self.assertEqual(len(steps), 1, sorted(steps))
        (name, step), = steps.items()
        self.assertIn("The real llama.cpp over its socket file", name)
        self.assertRegex(step, r"(?m)^        id: llama$")
        with open(os.path.join(ROOT, ".github", "workflows", "tests.yml"), encoding="utf-8") as fh:
            after = fh.read().split(step, 1)[1].split("\n      - ")[0]
        self.assertRegex(after, r"(?m)^        if: \$\{\{ steps\.llama\.outcome == 'failure' \}\}$")
        self.assertIn("::warning ", after); self.assertIn('>> "$GITHUB_STEP_SUMMARY"', after)
        self.assertNotIn("continue-on-error", after)


def random_tests(path, _seen=None):
    """{class: {test, ...}} of a test file: the tests that draw random cases until the night's time is up -- they call
    fixtures.fuzz_seeds, or a function of their file that does (test_data_worlds.seeds). Read from the source alone: tests of
    a base class count for the class that inherits them (also one of another test file: test_fuzz.FuzzTests), `test_x = None`
    takes one out again."""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())

    def calls(node):
        return {getattr(c.func, "attr", getattr(c.func, "id", "")) for c in ast.walk(node) if isinstance(c, ast.Call)}
    draws = {"fuzz_seeds"} | {f.name for f in tree.body if isinstance(f, ast.FunctionDef) and "fuzz_seeds" in calls(f)}
    classes = {c.name: c for c in tree.body if isinstance(c, ast.ClassDef)}
    seen = (_seen or set()) | {os.path.abspath(path)}

    def of(cls):
        got = set()
        for b in cls.bases:
            if isinstance(b, ast.Name) and b.id in classes:
                got |= of(classes[b.id])
            elif isinstance(b, ast.Attribute) and isinstance(b.value, ast.Name):
                other = os.path.join(os.path.dirname(os.path.abspath(path)), b.value.id + ".py")
                if os.path.exists(other) and other not in seen:
                    got |= random_tests(other, seen).get(b.attr, set())
        for n in cls.body:
            if isinstance(n, ast.FunctionDef) and n.name.startswith("test"):
                got = got | {n.name} if draws & calls(n) else got - {n.name}
            elif isinstance(n, ast.Assign):
                got -= {t.id for t in n.targets if isinstance(t, ast.Name)}
        return got
    return {name: of(c) for name, c in classes.items()}


def chosen(tests, root=ROOT, skip=()):
    """What `pytest <tests>` of a night job runs of them: {(file, class, test)}. tests = files and at most one -k with a word
    or `not <word>` (pytest: part of the file's, the class's or the test's name, whatever the case) -- anything else is not
    understood here and raises."""
    args = shlex.split(tests)
    word, without = None, False
    if "-k" in args:
        i = args.index("-k")
        expr = args[i + 1].split()
        del args[i:i + 2]
        if len(expr) not in (1, 2) or (len(expr) == 2 and expr[0] != "not") or not re.fullmatch(r"\w+", expr[-1]):
            raise ValueError("-k %r: only a word or `not <word>`" % " ".join(expr))
        word, without = expr[-1].lower(), len(expr) == 2
    if not args or any(not a.endswith(".py") for a in args):
        raise ValueError("%r: only test files and -k" % tests)
    got = set()
    for f in args:
        for cls, names in random_tests(os.path.join(root, f)).items():
            for t in names:
                hit = word is not None and any(word in x.lower() for x in (os.path.basename(f), cls, t))
                if (word is None or hit != without) and "%s.%s" % (cls, t) not in skip:
                    got.add((f, cls, t))
    return got


def jobs_of(text):
    """{job id: its text} of a workflow file (the lines under `jobs:` from `  <id>:` to the next)."""
    body = text[text.index("\njobs:\n") + 7:] if "\njobs:\n" in text else ""
    parts = re.split(r"(?m)^  ([\w-]+):[^\n]*\n", body)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def night_jobs(text):
    """([(name, tests, minutes)], the job's limit in minutes) from nightly.yml: the matrix rows, each with its own or the
    workflow's KONTOR_FUZZ_MINUTES."""
    usual = int(re.search(r"KONTOR_FUZZ_MINUTES: \$\{\{ matrix\.minutes \|\| '(\d+)' \}\}", text).group(1))
    text = jobs_of(text).get("fuzz", text)               # the tests' job (a made-up text in a test has only its lines)
    limit = int(re.search(r"^    timeout-minutes: (\d+)", text, re.M).group(1))
    jobs = []
    for row in re.findall(r"^\s*- \{name: .*\}\s*$", text, re.M):
        m = re.search(r'name: "([^"]+)", tests: (?:"([^"]+)"|([^,}]+))', row)
        own = re.search(r'minutes: "(\d+)"', row)
        jobs.append((m.group(1), (m.group(2) or m.group(3)).strip(), int(own.group(1)) if own else usual))
    return jobs, limit


class NightJobs(unittest.TestCase):
    """The night's jobs (nightly.yml): every random test draws new cases for the whole of KONTOR_FUZZ_MINUTES, counted from
    when that test begins. Two of them in one job take twice the time -- past the job's limit, GitHub cancels it: the cash
    flow's file has two (cash flow, plans), its job was cancelled after 240 minutes night after night, the night never green,
    and of the plans' new cases none ever ran (fixed 3.17.81). So: one random test per job, every random test in a job, and
    its time within the job's limit."""
    PROBES = ("Seeds.test_fixed_found_and_new",)        # tests the drawing itself, with a time of its own (a tenth of a second)
    SLACK = 45                                          # minutes for the setup, the browsers and the fixed 1000 before the new ones

    def test_one_random_test_per_job(self):
        with open(os.path.join(ROOT, ".github", "workflows", "nightly.yml"), encoding="utf-8") as f:
            jobs, limit = night_jobs(f.read())
        self.assertGreater(len(jobs), 10)
        ran, files = set(), set()
        for name, tests, minutes in jobs:
            got = chosen(tests, skip=self.PROBES)
            self.assertEqual(len(got), 1, "%s runs %d random tests (%s) -- each takes the job's whole time: one job each, "
                             "picked with -k" % (name, len(got), ", ".join(sorted(t for _, _, t in got)) or "none"))
            self.assertLessEqual(minutes + self.SLACK, limit, "%s: %d minutes of new cases do not fit the job's %d" % (name, minutes, limit))
            ran |= got
            files |= {a for a in shlex.split(tests) if a.endswith(".py")}
        every = set().union(*(chosen(f, skip=self.PROBES) for f in files))
        self.assertEqual(sorted(every - ran), [], "random tests no job of the night runs")

    MACHINES = 20                                       # GitHub's machines at once for a public repository (macOS among them)

    def test_room_for_every_version_while_the_night_runs(self):
        # GitHub starts the night 13-15 hours late, in the afternoon; with every machine its own for 4 hours, the tests of each
        # version waited that long (ten versions over two hours, 2026-12-14). It takes at most what leaves one version's run
        # its machines -- and keeps every case and its minutes (longer is fine: the user)
        with open(os.path.join(ROOT, ".github", "workflows", "nightly.yml"), encoding="utf-8") as f:
            night = f.read()
        with open(os.path.join(ROOT, ".github", "workflows", "tests.yml"), encoding="utf-8") as f:
            push = jobs_of(f.read())
        at_once = re.search(r"(?m)^      max-parallel: (\d+)\b", jobs_of(night)["fuzz"])
        self.assertTrue(at_once, "the night without max-parallel takes every machine")
        per_version = sum(len(re.findall(r'(?m)^          - name: "', body)) or 1 for body in push.values())
        self.assertGreaterEqual(per_version, 9)
        self.assertLessEqual(int(at_once.group(1)) + per_version, self.MACHINES)
        self.assertGreaterEqual(int(at_once.group(1)), 8, "not so few that the night runs past a day")

    def test_finds_two_in_one_job(self):
        d = tempfile.mkdtemp(prefix="kontor-night-"); self.addCleanup(shutil.rmtree, d, True)
        os.mkdir(os.path.join(d, "tests"))
        files = {"test_a.py": "import fixtures as F\n\ndef seeds(n):\n    return F.fuzz_seeds(n)\n\n"
                              "class Base:\n    def test_base(self):\n        for s in F.fuzz_seeds('B'):\n            pass\n\n"
                              "class One(Base):\n    def test_plain(self):\n        pass\n\n"
                              "    def test_cash(self):\n        for s in F.fuzz_seeds('C'):\n            pass\n\n"
                              "    def test_plans(self):\n        for i, s in enumerate(seeds('P')):\n            pass\n",
                 "test_b.py": "import fixtures as F\nimport test_a\n\nclass Two(test_a.One):\n    test_base = None\n    test_cash = None\n\n"
                              "    def test_plans(self):\n        pass\n\n    def test_own(self):\n        list(F.fuzz_seeds('O'))\n"}
        for name, text in files.items():
            with open(os.path.join(d, "tests", name), "w", encoding="utf-8") as f:
                f.write(text)
        pick = lambda tests: sorted("%s.%s" % (c, t) for _, c, t in chosen(tests, d))
        # a base class runs its random test itself, and once more in each class that inherits it
        self.assertEqual(pick("tests/test_a.py"), ["Base.test_base", "One.test_base", "One.test_cash", "One.test_plans"])
        self.assertEqual(pick("tests/test_a.py -k plans"), ["One.test_plans"])
        self.assertEqual(pick("tests/test_a.py -k 'not Plans'"), ["Base.test_base", "One.test_base", "One.test_cash"])
        self.assertEqual(pick("tests/test_a.py -k one"), ["One.test_base", "One.test_cash", "One.test_plans"])      # the class's name too
        self.assertEqual(pick("tests/test_a.py -k test_a"), pick("tests/test_a.py"))                                # and the file's
        # inherited from another file; taken out with `= None`, or replaced by one that draws nothing
        self.assertEqual(pick("tests/test_b.py"), ["Two.test_own"])
        self.assertEqual(pick("tests/test_a.py tests/test_b.py -k own"), ["Two.test_own"])
        for bad in ("tests/test_a.py -k 'cash or plans'", "tests/test_a.py -x", "-k plans"):
            with self.assertRaises(ValueError, msg=bad):
                chosen(bad, d)
        # the night as it was until 3.17.80: both of the cash flow's random tests in one job
        jobs, limit = night_jobs('    timeout-minutes: 240\n      matrix:\n        include:\n'
                                 '          - {name: "Cashflow · feste + neue Fälle", tests: tests/test_cashflow.py, fixed: "1000"}\n'
                                 '          - {name: "Seiten", tests: "tests/test_data_worlds.py -k Pages", fixed: "0", browsers: true, minutes: "150"}\n'
                                 "          KONTOR_FUZZ_MINUTES: ${{ matrix.minutes || '170' }}\n")
        self.assertEqual((jobs, limit), ([("Cashflow · feste + neue Fälle", "tests/test_cashflow.py", 170),
                                          ("Seiten", "tests/test_data_worlds.py -k Pages", 150)], 240))
        self.assertEqual(sorted(t for _, _, t in chosen(jobs[0][1])),
                         ["test_random_advances", "test_random_calculations_loans_beside_rows_by_category", "test_random_calculations_whose_rate_moves", "test_random_depreciation", "test_random_einvoice_input_tax", "test_random_forms_and_choices", "test_random_forms_and_taxes", "test_random_forms_of_the_return", "test_random_investment_branches", "test_random_leases", "test_random_lettings_with_vat_planned", "test_random_months_add_up", "test_random_months_saving_by_bank",
                          "test_random_paid_on_time_is_never_late", "test_random_plans_add_up", "test_random_plans_follow_the_bookings", "test_random_property_calculations", "test_random_property_lives", "test_random_rental_forms", "test_random_sales_paid_around_the_turn_of_the_year", "test_random_service_charges", "test_random_setups", "test_random_turn_of_year",
                          "test_random_vat_returns"])


class PushJobs(unittest.TestCase):
    """Every version's tests (tests.yml) in parts side by side, a few minutes each (the user, 2026-11-27): every test file runs
    in exactly one part with Kontor's own Python -- a new one lands in "Übrige" by itself; the click paths (random walks) only
    at night, where they must be. Nothing lost when parts are cut anew, nothing twice."""
    NIGHT_ONLY = {"tests/test_clickpaths.py"}

    def parts(self):
        with open(os.path.join(ROOT, ".github", "workflows", "tests.yml"), encoding="utf-8") as f:
            text = jobs_of(f.read())["test"]
        rows = re.findall(r'(?m)^          - name: "([^"]+)"\n((?:            [^\n]*\n)+)', text)
        self.assertGreater(len(rows), 4)
        every = {os.path.relpath(f, ROOT) for f in glob.glob(os.path.join(ROOT, "tests", "test_*.py"))}
        out = []
        for name, body in rows:
            python = re.search(r'(?m)^            python: "([\d.]+)"', body).group(1)
            args = shlex.split(re.search(r"(?m)^            tests: (.+)$", body).group(1))
            ignored = {a.split("=", 1)[1] for a in args if a.startswith("--ignore=")}
            self.assertEqual(sorted(ignored - every), [], "%s leaves out a file that is not there" % name)
            files = set()
            for a in args:
                if a == "tests":
                    files |= every - ignored
                elif not a.startswith("-"):
                    self.assertIn(a, every, name)
                    files.add(a)
            out.append((name, python, files))
        return out, every

    def test_every_file_once(self):
        parts, every = self.parts()
        seen = {}
        for name, python, files in parts:
            if python == "3.9":
                self.assertEqual(files, {"tests/test_python.py"}, "Apple's 3.9: only the starter")
                continue
            for f in files:
                self.assertIsNone(seen.get(f), "%s runs in %s and in %s" % (f, seen.get(f), name))
                seen[f] = name
        self.assertEqual(sorted(every - set(seen) - self.NIGHT_ONLY), [], "test files no part runs")
        self.assertEqual(sorted(self.NIGHT_ONLY & set(seen)), [], "the click paths: at night only")
        with open(os.path.join(ROOT, ".github", "workflows", "nightly.yml"), encoding="utf-8") as f:
            night = {t for _, tests, _ in night_jobs(f.read())[0] for t in shlex.split(tests) if t.endswith(".py")}
        self.assertEqual(sorted(self.NIGHT_ONLY - night), [], "not run at night either")


class SideBySide(unittest.TestCase):
    """Every version's parts run four tests at a time (.github/side_by_side.py; one after the other the longest took 28 min); red
    under that load is tried once more alone. A red test must never turn green that way unseen: tried with real runs of a small
    file -- one of which only a subTest is red (pytest's own --last-failed forgets it), whose class cannot be set up or taken
    down, whose process dies."""
    PROBE = """import os
import time
import unittest

BAD = os.environ.get("PROBE", "").split(",")
LOAD = bool(os.environ.get("PYTEST_XDIST_WORKER"))


class Sub(unittest.TestCase):
    def test_sub(self):
        for i in range(3):
            with self.subTest(i):
                self.assertFalse("sub" in BAD and i == 0)

    def test_skipped_after(self):
        with self.subTest("a"):
            self.assertNotIn("after", BAD)
        with self.subTest("b"):
            self.skipTest("nothing here")


class Plain(unittest.TestCase):
    def test_plain(self):
        self.assertNotIn("plain", BAD)

    def test_load(self):
        self.assertFalse("load" in BAD and LOAD)

    def test_load_sub(self):
        with self.subTest("x"):
            self.assertFalse("load" in BAD and LOAD)

    def test_dies(self):
        if "dies" in BAD:
            os._exit(3)

    def test_hangs(self):
        if "hangs" in BAD:
            time.sleep(6)


class Up(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if "up" in BAD:
            raise RuntimeError("up")

    def test_up(self):
        pass


class Down(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        if "down" in BAD:
            raise RuntimeError("down")

    def test_down(self):
        pass


class Many(unittest.TestCase):
    pass


for n in range(30):
    setattr(Many, "test_many_%d" % n, lambda self: self.assertNotIn("many", BAD))
"""

    def setUp(self):
        if importlib.util.find_spec("xdist") is None:
            if os.environ.get("KONTOR_BROWSERS"):
                self.fail("GitHub's runs need pytest-xdist (tests.yml, Tools)")
            self.skipTest("pytest-xdist not installed")
        self.dir = tempfile.mkdtemp(prefix="kontor-side-"); self.addCleanup(shutil.rmtree, self.dir, True)
        with open(os.path.join(self.dir, "test_probe.py"), "w", encoding="utf-8") as f:
            f.write(self.PROBE)

    def run_it(self, bad="", *args):
        env = dict(os.environ, PROBE=bad, KONTOR_CORES="2", PYTHONPATH=os.path.join(ROOT, "tests") + os.pathsep + os.environ.get("PYTHONPATH", ""))
        for name in ("KONTOR_BROWSERS", "PYTEST_XDIST_WORKER", "PYTEST_XDIST_WORKER_COUNT", "PYTEST_XDIST_TESTRUNUID", "KONTOR_RED"):
            env.pop(name, None)                                    # (this test itself may run side by side with others)
        r = subprocess.run([sys.executable, os.path.join(ROOT, ".github", "side_by_side.py"), "-p", "no:cacheprovider", "-p", "conftest"] +
                           list(args or ["test_probe.py"]), cwd=self.dir, env=env, capture_output=True, text=True, timeout=120)
        return r.returncode, re.findall(r"(?m)^::warning::.*?: (.+)$", r.stdout), r.stdout + r.stderr

    def test_green(self):
        self.assertEqual(self.run_it()[:2], (0, []))

    def test_one_that_hangs_is_named(self):
        """Where it stands is in the run's text while it still hangs -- a run cut off after 40 minutes said nothing."""
        code, again, text = self.run_it("hangs", "test_probe.py", "-o", "faulthandler_timeout=2")
        self.assertEqual((code, again), (0, []), text); self.assertRegex(text, r"in test_hangs")
        with open(os.path.join(ROOT, ".github", "side_by_side.py"), encoding="utf-8") as f:
            self.assertIn('"faulthandler_timeout=%d" % STUCK', f.read())

    def test_every_red_one_stays_red(self):
        for bad, name in (("sub", "Sub::test_sub"), ("after", "Sub::test_skipped_after"), ("plain", "Plain::test_plain"),
                          ("dies", "Plain::test_dies"), ("up", "Up::test_up"), ("down", "Down::test_down")):
            with self.subTest(bad):
                code, again, text = self.run_it(bad)
                self.assertNotEqual(code, 0, text)
                self.assertEqual(again, ["test_probe.py::" + name], text)
        code, again, text = self.run_it("sub,load")                # one only under load, one for good: red
        self.assertEqual((code, sorted(again)), (1, ["test_probe.py::Plain::test_load", "test_probe.py::Plain::test_load_sub", "test_probe.py::Sub::test_sub"]), text)

    def test_a_passed_case_is_counted_not_kept(self):
        """conftest.LetGo: a night of random cases is over ten million of them -- pytest kept each, until GitHub's machine was gone. The
        failed ones are named as ever, alone and side by side."""
        with open(os.path.join(self.dir, "test_cases.py"), "w", encoding="utf-8") as f:
            f.write("import unittest\nclass Cases(unittest.TestCase):\n    def test_cases(self):\n        for i in range(500):\n"
                    "            with self.subTest(seed=i):\n                self.assertNotIn(i, (3, 400))\n")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_XDIST", "KONTOR_RED", "KONTOR_BROWSERS"))}
        env["PYTHONPATH"] = os.path.join(ROOT, "tests") + os.pathsep + env.get("PYTHONPATH", "")
        for more in ([], ["-n", "2"]):
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "conftest", *more, "test_cases.py"], cwd=self.dir, env=env, capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("498 cases passed", r.stdout); self.assertNotIn("subtests passed", r.stdout)          # (what pytest says of those it kept)
            self.assertEqual(re.findall(r"(?m)^SUBFAILED\(seed='?(\d+)'?\)", r.stdout), ["3", "400"], r.stdout)

    def test_red_only_under_load_is_named(self):
        code, again, text = self.run_it("load")
        self.assertEqual((code, sorted(again)), (0, ["test_probe.py::Plain::test_load", "test_probe.py::Plain::test_load_sub"]), text)

    def test_what_a_second_run_cannot_clear_up_is_red_at_once(self):
        code, again, text = self.run_it("many")
        self.assertEqual((code, again), (1, []), text)
        with open(os.path.join(self.dir, "test_broken.py"), "w", encoding="utf-8") as f:
            f.write("import nothing_of_this_name\n")
        # ... also beside a test that is red under load alone: the second run of that one would be green without the broken file
        code, again, text = self.run_it("load", "test_probe.py", "test_broken.py", "--continue-on-collection-errors")
        self.assertNotEqual(code, 0, text); self.assertEqual(again, [], text)
        for args in (["test_probe.py", "test_broken.py"], ["test_missing.py"], ["test_probe.py", "-k", "nothing_like_this"]):
            code, again, text = self.run_it("", *args)
            self.assertNotEqual(code, 0, text); self.assertEqual(again, [], text)

    def test_each_core_begins_with_one_of_the_longest(self):
        """conftest.spread: nothing lost, nothing twice, the rest in its order, a long test at the beginning of each core's run --
        and the names are tests (a renamed one would wait again behind another)."""
        import conftest
        rnd = random.Random(7)
        for _ in range(300):
            cores, count, few = rnd.randint(1, 8), rnd.randint(0, 60), rnd.randint(0, 9)
            long = rnd.sample(conftest.LONG, few)
            names = ["tests/test_a.py::A::test_%d" % i for i in range(count)] + long; rnd.shuffle(names)
            out = conftest.spread(names, cores)
            self.assertEqual(sorted(out), sorted(names))
            first = [x for x in conftest.LONG if x in long][:cores]
            self.assertEqual([x for x in out if x not in first], [x for x in names if x not in first])
            runs, left = [], list(out)
            for i in range(cores):                                 # as xdist's worksteal hands them out at the start
                n = len(left) // (cores - i); runs.append(left[:n]); left = left[n:]
            self.assertEqual([x[0] for x in runs if x][:len(first)], first[:len([x for x in runs if x])], (cores, len(names)))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--collect-only", *conftest.LONG],
                           cwd=ROOT, capture_output=True, text=True, timeout=300, env=dict(os.environ, PYTEST_ADDOPTS=""))
        self.assertEqual((r.returncode, sorted(x for x in r.stdout.splitlines() if "::" in x)), (0, sorted(conftest.LONG)), r.stdout[-2000:] + r.stderr[-2000:])

    def test_the_order_reaches_the_cores(self):
        with open(os.path.join(self.dir, "test_probe.py"), "w", encoding="utf-8") as f:
            f.write("import os, unittest\n\n\nclass A(unittest.TestCase):\n    pass\n\n\nfor n in range(8):\n"
                    "    def one(self, n=n):\n        with open('order-' + os.environ['PYTEST_XDIST_WORKER'], 'a') as f:\n            f.write('%d ' % n)\n"
                    "    setattr(A, 'test_%d' % n, one)\n")
        with open(os.path.join(self.dir, "longest.py"), "w", encoding="utf-8") as f:
            f.write("import conftest\nconftest.LONG = ('test_probe.py::A::test_7', 'test_probe.py::A::test_3')\n")
        code, again, text = self.run_it("", "-p", "longest", "test_probe.py")
        self.assertEqual((code, again), (0, []), text)
        begun = sorted(open(os.path.join(self.dir, x), encoding="utf-8").read().split()[0] for x in os.listdir(self.dir) if x.startswith("order-"))
        self.assertEqual(begun, ["3", "7"], text)


class Browsers(unittest.TestCase):
    """On GitHub a missing browser is an error: every browser test skips where playwright or Safari's engine is not there
    (right on a chat's machine) -- on GitHub that would be a green run that looked at no page. The workflows name the browsers
    they install (KONTOR_BROWSERS), tests/conftest.py turns such a skip into a failure, the click paths raise instead of
    walking in Chromium alone."""

    def test_the_workflows_name_their_browsers(self):
        read = lambda name: open(os.path.join(ROOT, ".github", "workflows", name), encoding="utf-8").read()
        push, night = jobs_of(read("tests.yml"))["test"], jobs_of(read("nightly.yml"))["fuzz"]
        # every part with Kontor's own Python installs both and has to have both; Apple's 3.9 (the starter) Chromium only
        self.assertIn("playwright install --with-deps chromium ${{ matrix.python == '3.15' && 'webkit' || '' }}", push)
        self.assertRegex(push, r"(?m)^          KONTOR_BROWSERS: \$\{\{ matrix\.python == '3\.15' && 'chromium,webkit' \|\| 'chromium' \}\}$")
        self.assertRegex(push, r"(?m)^        run: python \.github/side_by_side\.py \$\{\{ matrix\.tests \}\}")       # (pytest -q -rs in it: SideBySide)
        # the night: the jobs that install browsers (the click paths, the pages of the data worlds and of the large one, the sign-in on an added iPhone, the setup)
        self.assertIn("if: matrix.browsers", night); self.assertIn("playwright install --with-deps chromium webkit", night)
        self.assertRegex(night, r"(?m)^          KONTOR_BROWSERS: \$\{\{ matrix\.browsers && 'chromium,webkit' \|\| '' \}\}$")
        self.assertRegex(night, r"(?m)^          python -m pytest -q -rs ")              # what was skipped is said there too
        rows = re.findall(r"(?m)^\s*- \{name: .*\}\s*$", night)
        with_browsers = {re.search(r"tests: \"?(tests/\w+\.py)", r).group(1) for r in rows if "browsers: true" in r}
        with_browsers.remove("tests/test_growth.py")          # (the pages of the large world: there too)
        self.assertEqual(with_browsers, {"tests/test_clickpaths.py", "tests/test_data_worlds.py", "tests/test_passkeys.py", "tests/test_setup.py"})

    def test_a_skip_for_a_missing_browser_fails_there(self):
        d = tempfile.mkdtemp(prefix="kontor-browsers-"); self.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(d, "test_probe.py"), "w", encoding="utf-8") as f:
            f.write("import unittest\n\n\nclass Probe(unittest.TestCase):\n"
                    "    def test_playwright(self):\n        self.skipTest('playwright fehlt')\n\n"
                    "    def test_missing(self):\n        raise unittest.SkipTest('playwright missing')\n\n"
                    "    def test_webkit(self):\n        self.skipTest('WebKit nicht installiert')\n\n"
                    "    def test_other(self):\n        self.skipTest('node not installed')\n\n"
                    "    def test_fine(self):\n        pass\n")
        here = os.path.dirname(os.path.abspath(__file__))

        def run(browsers):
            env = dict(os.environ, PYTHONPATH=here + os.pathsep + os.environ.get("PYTHONPATH", ""))
            env.pop("KONTOR_BROWSERS", None)
            if browsers is not None:
                env["KONTOR_BROWSERS"] = browsers
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", "-p", "conftest", "--rootdir", d, "test_probe.py"],
                               cwd=d, env=env, capture_output=True, text=True, timeout=120)
            return r.returncode, r.stdout + r.stderr
        code, out = run(None)                                       # a chat's machine: skipped, as ever
        self.assertEqual(code, 0, out); self.assertIn("1 passed, 4 skipped", out)
        code, out = run("")
        self.assertEqual(code, 0, out); self.assertIn("1 passed, 4 skipped", out)
        code, out = run("chromium,webkit")                          # GitHub, Kontor's own Python: both have to be there
        self.assertEqual(code, 1, out); self.assertIn("3 failed, 1 passed, 1 skipped", out)
        self.assertIn("KONTOR_BROWSERS=chromium,webkit", out); self.assertIn("node not installed", out)
        for name in ("test_playwright", "test_missing", "test_webkit"):
            self.assertRegex(out, r"_ Probe\.%s _" % name)
        code, out = run("chromium")                                 # Apple's 3.9: Safari's engine is not installed there
        self.assertEqual(code, 1, out); self.assertIn("2 failed, 1 passed, 2 skipped", out)

    def test_which_skips_count(self):
        import conftest as C
        self.assertEqual(C.missing_browser("Skipped: playwright fehlt", ["chromium", "webkit"]), "chromium")
        self.assertEqual(C.missing_browser("Skipped: WebKit nicht installiert", ["chromium", "webkit"]), "webkit")
        self.assertEqual(C.missing_browser("Skipped: WebKit nicht installiert", ["chromium"]), "")
        self.assertEqual(C.missing_browser("Skipped: playwright fehlt", []), "")
        self.assertEqual(C.missing_browser("Skipped: sqlcipher fehlt", ["chromium", "webkit"]), "")
        # every reason a browser test gives for skipping is one of these: a new wording would slip through on GitHub
        here, other = os.path.dirname(os.path.abspath(__file__)), []
        for path in sorted(glob.glob(os.path.join(here, "test_*.py"))):
            if os.path.basename(path) == "test_workflows.py":
                continue
            with open(path, encoding="utf-8") as f:
                for reason in re.findall(r"""(?:skipTest|SkipTest)\(\s*["']([^"']*)["']""", f.read()):
                    if re.search(r"(?i)playwright|webkit|chromium|browser", reason) and not C.missing_browser(reason, ["chromium", "webkit"]):
                        other.append("%s: %s" % (os.path.basename(path), reason))
        self.assertEqual(other, [])
        import fixtures as F
        with open(os.path.join(here, "test_clickpaths.py"), encoding="utf-8") as f:
            walks = f.read()
        launches = walks.count("p.webkit.launch()")          # every start of WebKit in the walks, each one raising when it is wanted
        self.assertGreaterEqual(launches, 4)
        self.assertEqual(len(re.findall(r"p\.webkit\.launch\(\)\)?\n\s+except Exception:\n\s+if F\.browser_wanted\(\"webkit\"\):\n\s+raise\b", walks)), launches)
        self.assertNotRegex(walks, r"except Exception:\n\s+pass\s+# Safari")
        old = os.environ.get("KONTOR_BROWSERS")
        try:
            os.environ["KONTOR_BROWSERS"] = "chromium, WebKit"
            self.assertTrue(F.browser_wanted("webkit")); self.assertFalse(F.browser_wanted("firefox")); self.assertEqual(C.browsers_wanted(), ["chromium", "webkit"])
            os.environ["KONTOR_BROWSERS"] = ""
            self.assertFalse(F.browser_wanted("webkit")); self.assertEqual(C.browsers_wanted(), [])
        finally:
            os.environ.pop("KONTOR_BROWSERS", None) if old is None else os.environ.update(KONTOR_BROWSERS=old)


def schedule(text):
    """[{key: value}] of the entries under `on: schedule:`, values unquoted."""
    m = re.search(r"^  schedule:[^\n]*\n((?:(?:    | *#)[^\n]*\n)+)", text, re.M)
    out = []
    for line in (m.group(1) if m else "").splitlines():
        k = re.match(r"^    (- |  )(\w+): *(\"[^\"]*\"|'[^']*'|[^#\s][^#]*?)\s*(#.*)?$", line)
        if not k:
            continue
        if k.group(1) == "- " or not out:
            out.append({})
        out[-1][k.group(2)] = k.group(3).strip("\"'")
    return out


class Night(unittest.TestCase):
    """The night: GitHub's own schedule, 3:05 Europe/Berlin every day, summer and winter (the user, 2026-11-27: set the time
    there; no wake-up of our own -- GitHub starts it late under load, that is accepted). Two kinds of tests, one workflow
    each. GitHub's parser takes only `cron` and `timezone` in a schedule entry (@actions/workflow-parser: "Invalid schedule
    key" for anything else -- the file would be rejected)."""

    def test_at_three_german_time_and_by_hand(self):
        self.assertEqual(sorted(os.path.basename(f) for f in glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml"))),
                         ["nightly.yml", "tests.yml"], "two kinds of tests (the user, 2026-11-27): every version, every night")
        self.assertFalse(os.path.exists(os.path.join(ROOT, ".github", "nightly.py")), "no wake-up of our own")
        with open(os.path.join(ROOT, ".github", "workflows", "nightly.yml"), encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(schedule(text), [{"cron": "5 3 * * *", "timezone": "Europe/Berlin"}])
        self.assertRegex(text, r"(?m)^  workflow_dispatch:")
        self.assertEqual(sorted(jobs_of(text)), ["fuzz"])
        self.assertNotIn("if: github.event_name", text, "every start runs the tests, by schedule or by hand")

    def test_reads_the_schedule(self):
        text = ("on:\n  schedule:                # a comment\n                           # more\n"
                "    - cron: \"17 1 * * *\"\n      timezone: 'Europe/Berlin'  # c\n    - cron: \"5 2 * * 1\"\n"
                "  workflow_dispatch:\n")
        self.assertEqual(schedule(text), [{"cron": "17 1 * * *", "timezone": "Europe/Berlin"}, {"cron": "5 2 * * 1"}])
        self.assertEqual(schedule("on:\n  push:\n"), [])


class MacUpdate(unittest.TestCase):
    """tests/mac_python.py approves an update as you would, also while another chat publishes: what it was asked about anew it
    approves anew (3.18.419 was red for that); the same files refused although approved stay an error."""
    def run_with(self, answers, asked=()):
        import mac_python
        sent, left = [], list(answers)

        class Stub:
            def call(self, path, body):
                sent.append((path, body.get("approved")))
                return left.pop(0)
        return mac_python.approve(Stub(), list(asked)), sent, left

    def waits(self, digest):
        return 200, {"ok": False, "needs_approval": True, "review": {"digest": digest, "findings": [{}]}}

    def test_a_version_published_in_between_is_approved_anew(self):
        done = (200, {"ok": True, "text": "da"})
        for names in ([], ["a"], ["a", "b"], ["a", "b", "c"]):
            r, sent, left = self.run_with([self.waits(n) for n in names] + [done], asked=names)
            self.assertEqual((r["text"], left), ("da", []))
            self.assertEqual(sent, [("/api/update/install", x) for x in [None] + names])      # never approved unseen

    def test_what_is_wrong_stays_red(self):
        done = (200, {"ok": True})
        for answers, asked in (([self.waits("a"), self.waits("a"), done], ["x"]),              # the approval did not count
                               ([done], ["x"]),                                                # installed without asking
                               ([(200, {"ok": False, "text": "Fehler"})], []), ([(500, {})], []),
                               ([self.waits(""), done], ["x"]), ([self.waits(str(i)) for i in range(9)], ["x"])):
            with self.assertRaises(AssertionError):
                self.run_with(answers, asked)


if __name__ == "__main__":
    unittest.main()
