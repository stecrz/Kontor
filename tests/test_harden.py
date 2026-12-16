"""Apple's Hardened Runtime for Kontor's programs on the Mac (harden.py, and where it is used: pyruntime/pyboot for Kontor's own
Python, llm_local for llama-server, the helpers Kontor builds, Einstellungen -> Updates): only the exceptions a program needs,
tried fewest first and kept only once it passes its check, never one that lets another program in -- and whatever fails,
Kontor starts: the program as it was. codesign itself runs only on a Mac (tests/mac_harden.py on GitHub's Mac, with a real
attach that fails); here it is stood in for, and the twins are copies of the stand-ins the other tests use."""
import os
import plistlib
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import program  # noqa: E402

import fixtures as F       # noqa: E402
import harden              # noqa: E402
import llm_local as L      # noqa: E402
import pyboot              # noqa: E402
import pyruntime as R      # noqa: E402
import test_python as TP   # noqa: E402

ROOT = program.ROOT


def plist_of(cmd):
    """The entitlements a codesign command line was given (read while it runs: the file goes afterwards)."""
    with open(cmd[cmd.index("--entitlements") + 1], "rb") as f:
        return plistlib.loads(f.read())


class Done:
    """A stand-in for subprocess.run: notes each command (and the entitlements it named), answers as told."""

    def __init__(self, code=0, out="", err="", raises=None):
        self.code, self.out, self.err, self.raises, self.calls, self.plists = code, out, err, raises, [], []

    def __call__(self, cmd, **kw):
        self.calls.append(list(cmd))
        if "--entitlements" in cmd and cmd[cmd.index("--entitlements") + 1] != "-":
            self.plists.append(plist_of(cmd))
        if self.raises is not None:
            raise self.raises
        return subprocess.CompletedProcess(cmd, self.code, self.out, self.err)


class Rules(unittest.TestCase):
    """What a signature may hold: the exceptions Kontor asks for, each step of each part from them, the first step with none
    but what the part needs at all -- and never one of NEVER, wherever it would come from."""

    def test_the_exceptions_and_what_is_never_asked_for(self):
        self.assertEqual(set(harden.STEPS), set(harden.PARTS))
        self.assertEqual(set(harden.ENTITLEMENTS.values()) & harden.NEVER, set())
        for never in ("com.apple.security.get-task-allow", "com.apple.security.cs.debugger", "com.apple.security.cs.allow-dyld-environment-variables",
                      "com.apple.security.cs.disable-executable-page-protection"):
            self.assertIn(never, harden.NEVER)
        for part, steps in harden.STEPS.items():
            self.assertEqual(harden.keys_for(part, steps[0]), tuple(harden.NEEDS.get(part, ())), part)       # first: none at all
            sizes = [len(s) for s in steps]
            self.assertEqual(sizes, sorted(sizes), part)                                                      # fewest first
            for s in steps:
                keys = harden.keys_for(part, s)
                self.assertTrue(set(keys) <= set(harden.ENTITLEMENTS), (part, s))
                self.assertEqual(len(keys), len(set(keys)))
                self.assertEqual(set(plistlib.loads(harden.entitlements(keys))), {harden.ENTITLEMENTS[k] for k in keys})
        self.assertEqual(harden.keys_for("app", ()), ("microphone",)); self.assertEqual(harden.keys_for("app", ("microphone",)), ("microphone",))
        self.assertEqual(plistlib.loads(harden.entitlements(())), {})
        for bad in ("get-task-allow", "debugger", "", None):
            with self.assertRaises((KeyError, ValueError, TypeError)):
                harden.entitlements((bad,))
            with self.assertRaises((ValueError, TypeError)):
                harden.keys_for("python", (bad,))
        # should a later table ever hold one of NEVER, it is refused all the same
        with mock.patch.dict(harden.ENTITLEMENTS, {"debug": "com.apple.security.get-task-allow"}):
            with self.assertRaises(ValueError):
                harden.entitlements(("debug",))

    def test_what_a_change_of_the_steps_means(self):
        r = {p: harden.recipe(p) for p in harden.PARTS}
        self.assertEqual(r, {p: harden.recipe(p) for p in harden.PARTS})                 # the same every time
        self.assertEqual(len(set(r.values())), len(r))                                   # each part its own
        with mock.patch.dict(harden.STEPS, {"python": ((), ("library",))}):
            self.assertNotEqual(harden.recipe("python"), r["python"])                    # another set of steps: signed anew
            self.assertEqual(harden.recipe("llama"), r["llama"])

    def test_nothing_else_in_kontor_asks_for_an_exception(self):
        """Only harden.py signs with the Hardened Runtime and entitlements: nowhere else a list of its own, nowhere a way past
        NEVER -- and no file of the program names one of NEVER but harden.py's table."""
        for path in program.files("*.py") + program.files("*.swift") + program.files("*.sh") + [os.path.join(ROOT, "install.sh")]:
            if not os.path.isfile(path):
                continue
            with open(path, encoding="utf-8") as f:
                text = f.read()
            name = os.path.basename(path)
            for never in harden.NEVER:
                if name != "harden.py":
                    self.assertNotIn(never, text, name)
            if name != "harden.py":
                self.assertNotRegex(text, r'"--entitlements"|"--options"', name)
        self.assertEqual([p for p in glob_all("*.entitlements") + glob_all("*.plist") if any(n in open(p, encoding="utf-8", errors="replace").read() for n in harden.NEVER)], [])


def glob_all(pattern):
    out = []
    for d, ds, fs in os.walk(ROOT):
        ds[:] = [x for x in ds if x not in (".git", "node_modules", "__pycache__")]
        out += [os.path.join(d, f) for f in fs if re.fullmatch(pattern.replace(".", r"\.").replace("*", ".*"), f)]
    return out


class Signing(unittest.TestCase):
    """harden.sign / plain / info: Apple's codesign at its fixed place, with a list of exceptions written for the call (also
    when it is empty) -- never on anything but a program file or an app's folder, never through a link."""

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="kontor-sign-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.prog = os.path.join(self.dir, "helper")
        with open(self.prog, "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(self.prog, 0o755)

    def test_only_at_the_mac(self):
        if sys.platform != "darwin":
            run = Done()
            with mock.patch.object(harden.subprocess, "run", run):
                self.assertEqual(harden.sign(self.prog, ()), "not macOS")
                self.assertEqual(harden.plain(self.prog), "not macOS")
                self.assertEqual(harden.info(self.prog), {})
                self.assertFalse(harden.hardened(self.prog))
            self.assertEqual(run.calls, [])

    def test_the_command_and_its_list_of_exceptions(self):
        run = Done()
        tmp_before = set(os.listdir(tempfile.gettempdir()))
        with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(harden.subprocess, "run", run):
            self.assertEqual(harden.sign(self.prog, ()), "")
            self.assertEqual(harden.sign(self.prog, ("library", "memory")), "")
            self.assertEqual(harden.plain(self.prog), "")
        (a, b, c) = run.calls
        for cmd in (a, b):
            ent = cmd[cmd.index("--entitlements") + 1]
            self.assertEqual(cmd, [harden.CODESIGN, "--force", "--options", "runtime", "--entitlements", ent, "--sign", "-", self.prog])
            self.assertFalse(os.path.exists(ent))                                         # the list goes after the call
        self.assertEqual(run.plists, [{}, {harden.ENTITLEMENTS["library"]: True, harden.ENTITLEMENTS["memory"]: True}])
        self.assertEqual(c, [harden.CODESIGN, "--force", "--sign", "-", self.prog])     # the plain one: as Kontor always signed its helpers
        self.assertEqual(harden.CODESIGN, "/usr/bin/codesign")
        self.assertEqual({n for n in set(os.listdir(tempfile.gettempdir())) - tmp_before if n.startswith("kontor-sign-")}, set())

    def test_what_is_not_signed(self):
        run = Done()
        link = os.path.join(self.dir, "link")
        os.symlink(self.prog, link)
        with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(harden.subprocess, "run", run):
            for path in (link, "helper", os.path.join(self.dir, "gone"), "", None, 7):
                self.assertEqual(harden.sign(path, ()), "no program", path)
                self.assertEqual(harden.plain(path), "no program", path)
            self.assertTrue(harden.sign(self.prog, ("get-task-allow",)).startswith("not allowed"))
            with mock.patch.dict(harden.ENTITLEMENTS, {"debug": "com.apple.security.cs.debugger"}):
                self.assertTrue(harden.sign(self.prog, ("debug",)).startswith("not allowed"))
        self.assertEqual(run.calls, [])
        # never another's program: only in the program folder, in a kontor-... folder of the temporary folder, or a twin being made
        other = os.path.realpath(tempfile.mkdtemp(prefix="other-"))
        try:
            foreign, twin = os.path.join(other, "prog"), os.path.join(other, "prog" + harden.TWIN + harden.NEW)
            for p in (foreign, twin):
                shutil.copy2(self.prog, p)
            os.mkdir(os.path.join(other, "kontor-x"))
            with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(harden.subprocess, "run", run):
                for path in (foreign, other, os.path.join(other, "kontor-x"), "/bin/sh", "/usr/bin/env", os.path.dirname(harden.PROGRAM)):
                    self.assertEqual(harden.sign(path, ()), "no program", path)
                    self.assertEqual(harden.plain(path), "no program", path)
                    self.assertEqual(harden.info(path), {}, path)
                self.assertEqual(run.calls, [])
                self.assertEqual(harden.sign(twin, ()), "")                                   # a copy Kontor just made, wherever it lies
                self.assertEqual(harden.sign(os.path.join(harden.PROGRAM, "kontor.py"), ()), "")      # in the program folder
            self.assertEqual(len(run.calls), 2)
            # a finished twin outside the program folder (llama-server's lies in the data folder): its signature is read, as the
            # line under Einstellungen -> Updates shows it -- but it is never signed there, nor a link to it read
            done = os.path.join(other, "prog" + harden.TWIN)
            shutil.copy2(self.prog, done)
            os.symlink(done, os.path.join(other, "link" + harden.TWIN))
            said = Done(out="Executable=x\n", err="flags=0x10000(runtime)\n")
            with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(harden.subprocess, "run", said):
                self.assertEqual(harden.info(done), {"signed": True, "runtime": True, "never": [], "keys": []})
                self.assertTrue(harden.hardened(done))
                self.assertEqual(harden.info(os.path.join(other, "link" + harden.TWIN)), {})
                self.assertEqual(harden.info(os.path.join(other, "missing" + harden.TWIN)), {})
                self.assertEqual((harden.sign(done, ()), harden.plain(done)), ("no program", "no program"))
            self.assertEqual([c[:2] for c in said.calls], [[harden.CODESIGN, "-d"]])
        finally:
            shutil.rmtree(other, ignore_errors=True)
        # codesign refuses, is not there, hangs: said, never raised
        for done, said in ((Done(1, "", "error: the codesign_allocate helper tool cannot be found"), "codesign_allocate"),
                           (Done(1), "exit 1"), (Done(raises=FileNotFoundError("no codesign")), "no codesign"),
                           (Done(raises=subprocess.TimeoutExpired("codesign", 120)), "timed out")):
            with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(harden.subprocess, "run", done):
                self.assertIn(said, harden.sign(self.prog, ("library",)))
                self.assertIn(said, harden.plain(self.prog))

    def test_what_a_signature_says(self):
        said = lambda flags: "Executable=%s\nIdentifier=helper\nFormat=Mach-O thin (arm64)\nCodeDirectory v=20500 size=400 flags=%s hashes=8+2 location=embedded\nSignature=adhoc\n" % (self.prog, flags)
        ents = lambda *names: plistlib.dumps({n: True for n in names}).decode()
        cases = [(Done(0, ents(harden.ENTITLEMENTS["library"]), said("0x10002(adhoc,runtime)")), {"signed": True, "runtime": True, "never": [], "keys": ["library"]}, True),
                 (Done(0, "", said("0x2(adhoc)")), {"signed": True, "runtime": False, "never": [], "keys": []}, False),
                 (Done(0, ents("com.apple.security.get-task-allow", harden.ENTITLEMENTS["jit"]), said("0x10002(adhoc,runtime)")),
                  {"signed": True, "runtime": True, "never": ["com.apple.security.get-task-allow"], "keys": ["jit"]}, False),
                 (Done(1, "", "%s: code object is not signed at all\n" % self.prog), {"signed": False, "runtime": False, "never": [], "keys": []}, False)]
        for i, (run, want, hard) in enumerate(cases):
            with open(self.prog, "a") as f:
                f.write("# %d\n" % i)                                                     # (another file: read anew)
            with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(harden.subprocess, "run", run):
                self.assertEqual(harden.info(self.prog), want, i)
                self.assertEqual(harden.hardened(self.prog), hard, i)
                self.assertEqual(len(run.calls), 1, i)                                    # read once until the file changes
                self.assertEqual(run.calls[0], [harden.CODESIGN, "-d", "--verbose=2", "--entitlements", "-", self.prog])
        with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(harden.subprocess, "run", Done(raises=OSError("gone"))):
            with open(self.prog, "a") as f:
                f.write("# again\n")
            self.assertEqual(harden.info(self.prog), {})
        # an app: its program inside says when it changed
        app = os.path.join(self.dir, "Kontor.app")
        os.makedirs(os.path.join(app, "Contents", "MacOS"))
        shutil.copy(self.prog, os.path.join(app, "Contents", "MacOS", "Kontor"))
        self.assertEqual(harden._main(app), os.path.join(app, "Contents", "MacOS", "Kontor"))
        self.assertEqual(harden.file_sha(app), harden.file_sha(self.prog))
        self.assertEqual(harden.file_sha(os.path.join(self.dir, "gone")), "")


class Climbing(unittest.TestCase):
    """climb: the steps in order, each signed and then checked -- the first that works is kept, nothing after it is tried;
    none works: why (the last that failed), and the program keeps its signature (in_place: the plain one again)."""

    def test_fewest_first_the_first_that_works_kept(self):
        for works in range(len(harden.STEPS["python"])):
            signed = []

            def check():
                return "" if len(signed) - 1 == works else "selftest: no ctypes"
            out = harden.climb("python", lambda keys: signed.append(keys) or "", check)
            self.assertEqual(out["ok"], True)
            self.assertEqual(out["keys"], list(harden.STEPS["python"][works]))
            self.assertEqual(signed, [tuple(s) for s in harden.STEPS["python"][:works + 1]])
            self.assertEqual(out["recipe"], harden.recipe("python")); self.assertRegex(out["at"], r"^\d{4}-\d\d-\d\d \d\d:\d\d$")

    def test_none_works(self):
        out = harden.climb("llama", lambda keys: "", lambda: "no Metal")
        self.assertEqual((out["ok"], out["why"], out["detail"]), (False, "check", "no Metal"))
        out = harden.climb("llama", lambda keys: "codesign: refused", lambda: self.fail("never checked unsigned"))
        self.assertEqual((out["ok"], out["why"], out["detail"]), (False, "sign", "codesign: refused"))
        boom = lambda: (_ for _ in ()).throw(RuntimeError("crashed"))
        out = harden.climb("touchid", lambda keys: "", boom)
        self.assertEqual((out["ok"], out["why"]), (False, "check")); self.assertIn("crashed", out["detail"])
        # the app: its microphone in every step
        seen = []
        harden.climb("app", lambda keys: seen.append(keys) or "", lambda: "no")
        self.assertEqual(seen, [("microphone",)])
        self.assertLessEqual(len(harden.climb("app", lambda k: "", lambda: "x" * 1000)["detail"]), 300)

    def test_a_helper_hardened_where_it_lies_or_back_to_plain(self):
        d = os.path.realpath(tempfile.mkdtemp(prefix="kontor-inplace-"))
        self.addCleanup(shutil.rmtree, d, True)
        prog = os.path.join(d, "helper")
        with open(prog, "w") as f:
            f.write("#!/bin/sh\n")
        plain = []
        with mock.patch.object(harden, "sign", lambda p, keys: ""), mock.patch.object(harden, "plain", lambda p: plain.append(p) or ""):
            out = harden.in_place(d, "history", prog, lambda: "")
            self.assertEqual((out["ok"], out["keys"], plain), (True, [], []))
            n = harden.notes(d)["history"]
            self.assertEqual((n["ok"], n["sha"], n["recipe"]), (True, harden.file_sha(prog), harden.recipe("history")))
            with mock.patch.object(harden, "hardened", lambda p: True):
                self.assertFalse(harden.due(d, "history", prog))                                  # done for this program, this recipe
                with open(prog, "a") as f:
                    f.write("# built anew\n")
                self.assertTrue(harden.due(d, "history", prog))                                   # built anew
            with mock.patch.object(harden, "hardened", lambda p: False):
                harden.in_place(d, "history", prog, lambda: "")
                self.assertTrue(harden.due(d, "history", prog))                                   # noted as hardened, and it is not (any more)
            with mock.patch.object(harden, "hardened", lambda p: True), mock.patch.dict(harden.STEPS, {"history": ((), ("library",))}):
                self.assertTrue(harden.due(d, "history", prog))                                   # another recipe
            out = harden.in_place(d, "history", prog, lambda: "exit 6")
            self.assertEqual((out["ok"], out["why"], plain), (False, "check", [prog]))            # back to the plain signature
            self.assertFalse(harden.notes(d)["history"]["ok"])
            with mock.patch.object(harden, "hardened", lambda p: False):
                self.assertFalse(harden.due(d, "history", prog))                                  # not tried again for the same program
        self.assertEqual(sorted(os.listdir(d)), sorted(["helper", harden.NOTE, harden.NOTE + ".lock"]))      # (no .tmp left; the lock file stays, empty)
        self.assertEqual(set(harden.notes(d)), {"history"})
        for junk in ("[]", "{", '{"history": 7, "other": {}}', '"x"'):
            with open(os.path.join(d, harden.NOTE), "w") as f:
                f.write(junk)
            self.assertEqual(harden.notes(d), {}, junk)
        self.assertEqual(harden.notes(os.path.join(d, "gone")), {})

    def test_two_processes_note_at_once(self):
        """The installer (Touch ID) and the starting service (the app) note at the same time: neither part is lost -- a lost
        note of the app would sign it anew, and macOS would ask for the microphone once more."""
        d = os.path.realpath(tempfile.mkdtemp(prefix="kontor-notes-"))
        self.addCleanup(shutil.rmtree, d, True)
        code = ("import sys; sys.path.insert(0, %r); import harden\n"
                "for i in range(150):\n    harden.note(%r, sys.argv[1], {'ok': True, 'at': str(i), 'keys': []})\n") % (os.path.dirname(harden.__file__), d)
        procs = [subprocess.Popen([sys.executable, "-c", code, part]) for part in ("app", "touchid", "receipts")]
        self.assertEqual([p.wait(120) for p in procs], [0, 0, 0])
        n = harden.notes(d)
        self.assertEqual(set(n), {"app", "touchid", "receipts"})
        self.assertEqual({v["at"] for v in n.values()}, {"149"})
        self.assertEqual(sorted(os.listdir(d)), sorted([harden.NOTE, harden.NOTE + ".lock"]))

    def test_a_line_for_the_page(self):
        self.assertEqual(harden.row("app", "/x", None, False), {"part": "app", "present": False, "hardened": False, "keys": [], "why": "none", "detail": ""})
        with mock.patch.object(harden, "mac", lambda: False):
            self.assertEqual(harden.row("app", "/x", {"ok": True})["why"], "mac")
        with mock.patch.object(harden, "mac", lambda: True):
            with mock.patch.object(harden, "info", lambda p: {}):                                 # nothing to read: what was noted
                self.assertEqual(harden.row("llama", "/x", {"ok": True, "keys": ["library", "evil"]}), {"part": "llama", "present": True, "hardened": True, "keys": ["library"], "why": "", "detail": ""})
                self.assertEqual(harden.row("llama", "/x", {"ok": False, "why": "sign", "detail": "d" * 500})["detail"], "d" * 200)
                self.assertEqual(harden.row("llama", "/x", {"ok": False, "why": "<b>"})["why"], "check")       # nothing else reaches the page
                self.assertEqual(harden.row("llama", "", None)["why"], "pending")
            with mock.patch.object(harden, "info", lambda p: {"signed": True, "runtime": True, "never": [], "keys": ["jit"]}):
                self.assertEqual(harden.row("python", "/x", {"ok": False}, True, "restart")["hardened"], True)  # what the signature says wins
            with mock.patch.object(harden, "info", lambda p: {"signed": True, "runtime": True, "never": ["com.apple.security.get-task-allow"], "keys": []}):
                self.assertEqual(harden.row("python", "/x", {"ok": True})["hardened"], False)


class StarterLogic(unittest.TestCase):
    """pyboot.start with the hardened twin, in this process (the runs themselves stand in): the twin first, the build's own
    program in the same start when it does not serve, the Mac's Python after that -- and what is noted."""

    def setUp(self):
        self.here = os.path.realpath(tempfile.mkdtemp(prefix="kontor-hardboot-"))
        self.addCleanup(shutil.rmtree, self.here, True)
        TP.program_at(self, self.here)

    def test_not_noted_the_macs_python_serves(self):
        exe = TP.put_build(self.here)
        twin = exe + pyboot.HARD
        shutil.copy2(exe, twin)
        st = pyboot.read_state(self.here); st["hard"] = {"ok": True}; pyboot.write_state(self.here, st)
        calls = []

        def serve():
            calls.append(pyboot.chosen(pyboot.PROGRAM))
            return "start", "exit 4"
        del pyboot.notes[:]
        with mock.patch.object(pyboot, "_serve", serve), mock.patch.object(pyboot, "write_state", mock.Mock(side_effect=OSError("read-only"))):
            pyboot.start()                                    # comes back: this process serves (the Mac's Python)
        self.assertEqual(calls, [twin])                       # the build's own program not tried: the twin would be taken again next time
        self.assertTrue(any("could not be noted" in n for n in pyboot.notes), pyboot.notes)
        self.assertEqual(pyboot.read_state(self.here)["hard"], {"ok": True})
        del pyboot.notes[:]


class Said(unittest.TestCase):
    """The service says at each start why it does not run hardened (pyboot.hard_failed, kontor.which_python)."""

    def test_the_line_for_the_log(self):
        here = os.path.realpath(tempfile.mkdtemp(prefix="kontor-hardsaid-"))
        self.addCleanup(shutil.rmtree, here, True)
        TP.program_at(self, here)
        exe = TP.put_build(here)
        st = pyboot.read_state(here); st["hard"] = {"ok": True, "failed": {"at": "x", "why": "start", "detail": "exit 4"}}; pyboot.write_state(here, st)
        self.assertEqual(pyboot.hard_failed(), "")                                         # not the service a starter runs
        with mock.patch.dict(os.environ, {pyboot.ENV_STARTER: "4711", pyboot.ENV_PYTHON: exe}):
            self.assertEqual(pyboot.hard_failed(), "Kontor's own Python did not start hardened (start: exit 4) -- it serves as loaded")
            st["hard"] = {"ok": True}; pyboot.write_state(here, st)
            self.assertEqual(pyboot.hard_failed(), "")
            st["hard"] = "junk"; pyboot.write_state(here, st)
            self.assertEqual(pyboot.hard_failed(), "")
            st["hard"] = {"ok": True, "failed": {"why": "exec"}}; pyboot.write_state(here, st)
            self.assertEqual(pyboot.hard_failed(), "Kontor's own Python did not start hardened (exec) -- it serves as loaded")
        with mock.patch.dict(os.environ, {pyboot.ENV_STARTER: "4711", pyboot.ENV_PYTHON: exe + pyboot.HARD}):
            self.assertEqual(pyboot.hard_failed(), "")                                     # it runs hardened


class Served(BaseException):
    pass


def starter_case(test, seed):
    """One random start: a build, maybe a twin (passed, failed, not passed, a link, not runnable, gone), what each run does
    (serves, does not start, ends before it serves, too slow, cannot be run) -- and the state file perhaps not writable.
    What is tried, in which order, what is noted, and what the next start takes are as the rules say (security.md,
    Hardened Runtime)."""
    r = random.Random(seed)
    here = os.path.realpath(tempfile.mkdtemp(prefix="kontor-hardcase-"))
    try:
        with mock.patch.object(pyboot, "PROGRAM", here), mock.patch.object(pyboot, "RETRY_SECONDS", 0):
            exe = TP.put_build(here)
            twin = exe + pyboot.HARD
            file_kind = r.choice(["ok", "ok", "ok", "gone", "link", "plain-file"])
            if file_kind in ("ok", "plain-file"):
                shutil.copy2(exe, twin)
                if file_kind == "plain-file":
                    os.chmod(twin, 0o644)
            elif file_kind == "link":
                os.symlink(exe, twin)
            hard = r.choice([{"ok": True, "keys": []}, {"ok": True, "keys": ["library"]}, {"ok": True, "failed": {"why": "start"}},
                             {"ok": False, "why": "check"}, None, "junk"])
            st = pyboot.read_state(here)
            if hard is not None:
                st["hard"] = hard
            pyboot.write_state(here, st)
            outcomes = ["serves", ("start", "exit 3"), ("ended", "exit 2"), ("slow", "1 s"), ("exec", "denied")]
            plan = {k: [r.choice(outcomes), r.choice(outcomes)] for k in ("twin", "plain")}
            readonly = r.random() < 0.15
            twin_ok = file_kind == "ok" and isinstance(hard, dict) and hard.get("ok") is True and not hard.get("failed")
            test.assertEqual(pyboot.chosen(here), twin if twin_ok else exe)
            calls = []

            def serve():
                ran = pyboot.chosen(pyboot.PROGRAM)
                kind = "twin" if ran == twin else "plain" if ran == exe else "none"
                calls.append(kind)
                out = plan[kind].pop(0)
                if out == "serves":
                    raise Served()
                return out
            want_calls, served = [], None

            def runs(kind):
                p = list(plan[kind])
                want_calls.append(kind)
                if p[0] == "serves":
                    return "serves"
                if p[0][0] == "ended":
                    want_calls.append(kind)
                    return p[1]
                return p[0]
            before = pyboot.read_state(here)
            got = runs("twin" if twin_ok else "plain")
            want_hard, want_failed, want_pending = before.get("hard"), None, False
            if got == "serves":
                served = want_calls[-1]
            elif twin_ok and readonly:
                pass                                          # neither noted: the Mac's Python serves, nothing changes
            elif twin_ok:
                want_hard = dict(before["hard"], failed={"why": got[0], "detail": got[1]})
                got2 = runs("plain")
                if got2 == "serves":
                    served = "plain"
                else:
                    want_hard = before["hard"]
                    want_failed, want_pending = (None, True) if got2[0] == "ended" else (got2[0], False)
            else:
                want_failed, want_pending = (None, True) if got[0] == "ended" else (got[0], False)
            del pyboot.notes[:]; del pyboot.pending[:]
            real_write = pyboot.write_state
            try:
                with mock.patch.object(pyboot, "_serve", serve), \
                        mock.patch.object(pyboot, "write_state", mock.Mock(side_effect=OSError("read-only")) if readonly else real_write):
                    pyboot.start()
                test.assertIsNone(served, "came back though %s served" % served)
            except Served:
                test.assertEqual(calls[-1], served)
            test.assertEqual(calls, want_calls)
            after = pyboot.read_state(here)
            if readonly:
                test.assertEqual(after, before)
                quiet = bool(served) or (not twin_ok and got[0] == "ended")       # (served, or decided later: nothing to note yet)
                test.assertEqual(any("could not be noted" in n for n in pyboot.notes), not quiet, pyboot.notes)
                return
            got_hard = after.get("hard")
            if isinstance(want_hard, dict) and "failed" in want_hard and isinstance(got_hard, dict):
                got_hard = dict(got_hard, failed={k: got_hard["failed"].get(k) for k in want_hard["failed"]})      # (not its time)
            test.assertEqual(got_hard, want_hard)
            test.assertEqual((after.get("failed") or {}).get("why"), want_failed)
            test.assertEqual(bool(pyboot.pending), want_pending)
            # the next start: never the twin after it failed, never the own Python after it failed
            nxt = pyboot.chosen(here)
            if want_failed:
                test.assertEqual(nxt, "")
            elif isinstance(want_hard, dict) and want_hard.get("failed"):
                test.assertEqual(nxt, exe)
            else:
                test.assertEqual(nxt, twin if twin_ok else exe)
    finally:
        del pyboot.notes[:]; del pyboot.pending[:]
        shutil.rmtree(here, ignore_errors=True)


def climb_case(test, seed):
    """One random climb: for each step whether codesign signs and whether the part then works -- the kept step is the first
    that does, the steps tried are exactly those before it, no signature ever holds one of NEVER, and a helper that passes
    no step is signed plain again (in_place) and noted with its SHA-256."""
    r = random.Random(seed)
    part = r.choice(harden.PARTS)
    steps = harden.STEPS[part]
    fate = [(r.random() < 0.2, r.choice(["", "", "fails", "raises"])) for _ in steps]
    signed, plains = [], []

    def sign_with(keys):
        signed.append(keys)
        test.assertEqual(set(plistlib.loads(harden.entitlements(keys))) & harden.NEVER, set())
        test.assertTrue(set(harden.NEEDS.get(part, ())) <= set(keys))
        return "codesign: no" if fate[len(signed) - 1][0] else ""

    def check():
        k = fate[len(signed) - 1][1]
        if k == "raises":
            raise OSError("ended by a signal")
        return k
    first = next((i for i, (bad_sign, how) in enumerate(fate) if not bad_sign and how == ""), None)
    d = os.path.realpath(tempfile.mkdtemp(prefix="kontor-climb-"))
    try:
        prog = os.path.join(d, "p")
        with open(prog, "wb") as f:
            f.write(os.urandom(64))
        with mock.patch.object(harden, "sign", lambda p, keys: sign_with(keys)), mock.patch.object(harden, "plain", lambda p: plains.append(p) or ""):
            out = harden.in_place(d, part, prog, check)
        if first is None:
            test.assertEqual((out["ok"], len(signed), plains), (False, len(steps), [prog]))
            test.assertEqual(out["why"], "sign" if fate[-1][0] else "check")
        else:
            test.assertEqual((out["ok"], out["keys"], plains), (True, list(harden.keys_for(part, steps[first])), []))
            test.assertEqual(len(signed), first + 1)
        test.assertEqual(signed, [harden.keys_for(part, s) for s in steps[:len(signed)]])
        n = harden.notes(d)[part]
        test.assertEqual((n["ok"], n["sha"], n["recipe"]), (out["ok"], harden.file_sha(prog), harden.recipe(part)))
        place_case(test, r, d)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def place_case(test, r, kontor_tmp):
    """Which program codesign may be given (_program): a random place and name -- only one of Kontor's own (the program folder,
    a kontor-... folder of the temporary folder, a twin being made), never a link, never a folder that is not there."""
    other = os.path.realpath(tempfile.mkdtemp(prefix=r.choice(["other-", "tmp", "kontor"])))      # ("kontor" without "-": not Kontor's)
    try:
        folder = r.choice([os.path.join(kontor_tmp, "place"), other, os.path.join(other, "kontor-x"), os.path.join(kontor_tmp, "sub", "deeper")])
        os.makedirs(folder, exist_ok=True)
        name = r.choice(["p", "llama-server", "python3" + harden.TWIN, "p" + harden.TWIN + harden.NEW, "Kontor.app"])
        path = os.path.join(folder, name)
        kind = r.choice(["file", "folder", "link", "none"])
        if kind == "file":
            with open(path, "wb") as f:
                f.write(b"x")
        elif kind == "folder":
            os.mkdir(path)
        elif kind == "link":
            os.symlink(os.path.join(kontor_tmp, "p"), path)
        ours = os.path.realpath(path).startswith(os.path.realpath(kontor_tmp) + os.sep)
        want = kind in ("file", "folder") and (ours or (kind == "file" and name.endswith(harden.TWIN + harden.NEW)))
        test.assertEqual(harden._program(path), want, (folder, name, kind))
        with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(harden.subprocess, "run", Done()):
            test.assertEqual(harden.sign(path, ()) == "no program", not want, (folder, name, kind))
            # its signature is read (codesign -d) where it may be signed -- and of a finished twin wherever it lies (llama-server's
            # in the data folder), never of a link or of another's program
            read = want or (kind == "file" and name.endswith(harden.TWIN))
            test.assertEqual(harden.info(path) != {}, read, (folder, name, kind))
    finally:
        shutil.rmtree(other, ignore_errors=True)


def reader_case(test, r, d, code=None, said=None, err=None):
    """The receipt reader's check before it is hardened (receipt_text._harden_helper): an empty file in, "no text" out --
    passed only with exit 0 and how "none" (ImageIO on macOS 15 makes a picture of nothing: the reader ends with 2, it
    says no text only since it asks for nothing at all); otherwise the plain signature again, and why with the reader's
    own words, on one line, at most 200 characters."""
    import receipt_text as RT
    code = r.choice([0, 0, 1, 2, 6]) if code is None else code
    said = r.choice(['{"text": "", "how": "none"}', '{"text": "x", "how": "ocr"}', "kein json", ""]) if said is None else said
    if err is None:
        err = r.choice([b"", b"picture not readable", b"vision: " + " ".join(r.choice(["Bild", "nicht", "lesbar", "\n"]) for _ in range(120)).encode(),
                        b"\xff\xfe kaputt\n zweite Zeile"])
    exe = os.path.join(d, "receipt_ocr")
    with open(exe, "w") as f:                    # (anything but an empty file in: it says so, 99)
        f.write("#!/bin/sh\n[ -z \"$(cat)\" ] || exit 99\nprintf '%%s' '%s'\nprintf '%s' >&2\nexit %d\n"
                % (said, "".join("\\%03o" % b for b in err), code))
    os.chmod(exe, 0o755)
    signed, plains = [], []
    with mock.patch.object(harden, "sign", lambda p, keys: signed.append((p, tuple(keys))) or ""), \
            mock.patch.object(harden, "plain", lambda p: plains.append(p) or ""), mock.patch.object(RT, "ROOT", d):
        RT._harden_helper(exe)
    n = harden.notes(d)["receipts"]
    ok = code == 0 and said.endswith('"none"}')
    test.assertEqual((n["ok"], signed, plains), (ok, [(exe, ())], [] if ok else [exe]), (code, said, err))
    if ok:
        return n
    words = " ".join(err.decode("utf-8", "replace").split())
    if code == 0 and not said.startswith("{"):
        test.assertNotIn("exit", n["detail"])                         # (what it wrote was no answer)
    else:
        test.assertEqual(n["detail"], ("exit %d: %s" % (code, words) if words else "exit %d" % code)[:200], (code, said, err))
    test.assertLessEqual(len(n["detail"]), 200); test.assertNotIn("\n", n["detail"]); test.assertEqual(n["why"], "check")
    return n


class Random(unittest.TestCase):
    """At night (nightly.yml): many random starts and climbs -- see starter_case and climb_case."""

    def test_random_hardening(self):
        for seed in F.fuzz_seeds("Gehärtete Programme"):
            with self.subTest(seed=seed), F.case(seed):
                starter_case(self, seed)
                climb_case(self, seed)
                d = os.path.realpath(tempfile.mkdtemp(prefix="kontor-reader-"))
                try:
                    reader_case(self, random.Random(seed), d)
                finally:
                    shutil.rmtree(d, ignore_errors=True)


class PythonTwin(unittest.TestCase):
    """Kontor's own Python: its program copied beside it, signed, tried with the self test as the twin -- kept only when it
    passes; the build's own program never changed. When it is due (a new version of Kontor), what the page says, and the one
    restart into it."""

    def setUp(self):
        self.here = os.path.realpath(tempfile.mkdtemp(prefix="kontor-hardpy-"))
        self.addCleanup(shutil.rmtree, self.here, True)
        TP.program_at(self, self.here)
        with open(os.path.join(self.here, "VERSION"), "w") as f:
            f.write("9.9.1\n")
        self.exe = TP.put_build(self.here)
        self.signed = []
        p = mock.patch.object(harden, "mac", lambda: True)
        p.start(); self.addCleanup(p.stop)

    def sign(self, path, keys):
        """codesign's stand-in: the twin's self test fails without the exception "library" (a file "broken" beside the
        program: the stand-in Python then ends with 9 -- the build's own program is never run meanwhile)."""
        self.signed.append((path, keys))
        broken = os.path.join(os.path.dirname(self.exe), "broken")
        if "library" in keys:
            if os.path.exists(broken):
                os.remove(broken)
        else:
            open(broken, "w").close()
        return ""

    def test_made_tried_kept(self):
        with open(self.exe, "rb") as f:
            original = f.read()
        rt = R.Runtime(self.here)
        self.assertTrue(rt.harden_due())
        with mock.patch.object(harden, "sign", self.sign):
            out = rt.harden_now()
        self.assertEqual((out["ok"], out["keys"]), (True, ["library"]))
        self.assertEqual([k for _p, k in self.signed], [(), ("library",)])               # fewest first, kept at the first that passed
        self.assertEqual({p for p, _k in self.signed}, {self.exe + pyboot.HARD + harden.NEW})     # only the copy is signed
        twin = self.exe + pyboot.HARD
        self.assertTrue(os.path.isfile(twin)); self.assertFalse(os.path.exists(twin + harden.NEW))
        with open(self.exe, "rb") as f:
            self.assertEqual(f.read(), original)                                          # the build's own program as loaded
        st = pyboot.read_state(self.here)
        self.assertEqual((st["hard"]["ok"], st["hard"]["for"], st["hard"]["recipe"]), (True, "9.9.1", harden.recipe("python")))
        self.assertEqual(pyboot.chosen(self.here), twin)
        self.assertFalse(rt.harden_due())
        self.assertIsNone(rt.harden_now())                                                # nothing to do
        # the service runs in the build's own program now: one restart into the twin; in the twin, none
        with mock.patch.object(pyboot, "serving", lambda here: self.exe):
            self.assertTrue(rt.restart_hardened())
            self.assertEqual((rt.hard_row()["hardened"], rt.hard_row()["why"]), (False, "restart"))      # hardened from the next start
        with mock.patch.object(pyboot, "serving", lambda here: twin):
            self.assertFalse(rt.restart_hardened())
            self.assertEqual((rt.hard_row()["hardened"], rt.hard_row()["keys"]), (True, ["library"]))     # (noted: no codesign to ask here)
        with mock.patch.object(pyboot, "serving", lambda here: ""):
            self.assertFalse(rt.restart_hardened())
            self.assertEqual(rt.hard_row()["why"], "apple")
        # due again: a new version of Kontor, another set of steps, the twin gone
        with open(os.path.join(self.here, "VERSION"), "w") as f:
            f.write("9.9.2\n")
        self.assertTrue(rt.harden_due())
        with mock.patch.object(harden, "sign", self.sign):
            rt.harden_now()
        self.assertFalse(rt.harden_due())
        with mock.patch.dict(harden.STEPS, {"python": ((), ("library",), ("library", "jit"))}):
            self.assertTrue(rt.harden_due())
        os.remove(twin)
        self.assertTrue(rt.harden_due())
        self.assertEqual(pyboot.chosen(self.here), self.exe)

    def test_none_passes_or_it_failed_to_start(self):
        rt = R.Runtime(self.here)
        with mock.patch.object(harden, "sign", self.sign):
            rt.harden_now()
        twin = self.exe + pyboot.HARD
        # a later version whose steps all fail: no twin any more, the build's own program serves, said why
        with open(os.path.join(self.here, "VERSION"), "w") as f:
            f.write("9.9.3\n")
        with mock.patch.object(harden, "sign", lambda p, keys: "codesign: the signature is not valid"):
            out = rt.harden_now()
        self.assertEqual((out["ok"], out["why"]), (False, "sign"))
        self.assertFalse(os.path.exists(twin)); self.assertFalse(os.path.exists(twin + harden.NEW))
        self.assertEqual(pyboot.chosen(self.here), self.exe)
        self.assertFalse(rt.harden_due())                                                 # not again until the next version
        with mock.patch.object(pyboot, "serving", lambda here: self.exe):
            row = rt.hard_row()
            self.assertEqual((row["hardened"], row["why"]), (False, "sign")); self.assertIn("not valid", row["detail"])
        # the twin did not start (the starter noted it): not tried again in this version, said so
        with open(os.path.join(self.here, "VERSION"), "w") as f:
            f.write("9.9.4\n")
        with mock.patch.object(harden, "sign", self.sign):
            rt.harden_now()
        st = pyboot.read_state(self.here); st["hard"]["failed"] = {"at": "2026-12-15 09:00", "why": "start", "detail": "exit 4"}; pyboot.write_state(self.here, st)
        self.assertFalse(rt.harden_due())
        self.assertEqual(pyboot.chosen(self.here), self.exe)
        with mock.patch.object(pyboot, "serving", lambda here: self.exe):
            row = rt.hard_row()
            self.assertEqual((row["hardened"], row["why"], row["detail"]), (False, "start", "start exit 4"))
            self.assertFalse(rt.restart_hardened())
        # never at another place than Kontor's own, never without a build, never in the Mac's Python
        self.assertFalse(R.Runtime(self.here + "-other").harden_due())
        with mock.patch.object(harden, "mac", lambda: False):
            self.assertFalse(rt.harden_due())
            self.assertEqual(R.hardened_twin(TP.NAME, TP.NOW)["why"], "mac")
        self.assertEqual(R.hardened_twin("cpython-none", TP.NOW)["why"], "none")
        st = pyboot.read_state(self.here); st["use"] = "apple"; pyboot.write_state(self.here, st)
        self.assertFalse(rt.harden_due())

    def test_the_twin_is_run_only_by_its_fixed_name(self):
        new = self.exe + pyboot.HARD + harden.NEW
        with self.assertRaises(ValueError):
            R.run_python(TP.NAME, "version", 30, twin=True)                               # none being made
        shutil.copy2(self.exe, new)
        self.assertEqual(R.run_python(TP.NAME, "version", 60, twin=True).stdout.strip(), TP.NOW)
        for twin in ("yes", 1, None, new):
            with self.assertRaises(ValueError):
                R.run_python(TP.NAME, "version", 30, twin=twin)
        os.remove(new); os.symlink(self.exe, new)
        with self.assertRaises(ValueError):
            R.run_python(TP.NAME, "version", 30, twin=True)                               # a link: not the twin
        os.remove(new)
        # busy loading or trying: not hardened meanwhile
        rt = R.Runtime(self.here)
        with rt.hard_lock:
            self.assertIsNone(rt.harden_now())


class Llama(unittest.TestCase):
    """llama-server: its twin made when llama.cpp is installed or Kontor is new, tried as a new build is (its version, its
    options, the Mac's graphics chips) -- started when it passed; should it not start a model, the program as loaded starts
    it in the same call, and the twin rests until the next version of Kontor."""

    @classmethod
    def setUpClass(cls):
        import test_assistant as TA
        cls.TA = TA

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="kontor-hardllama-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.prog = os.path.join(self.dir, "program")
        os.makedirs(self.prog)
        self.version("9.9.1")
        keep = L._open
        self.addCleanup(setattr, L, "_open", keep)
        self.net = self.TA.Net()
        L._open = self.net.open
        self.signed = []
        p = mock.patch.object(harden, "mac", lambda: True)
        p.start(); self.addCleanup(p.stop)
        q = mock.patch.object(harden, "sign", lambda path, keys: self.signed.append((path, keys)) or "")
        q.start(); self.addCleanup(q.stop)
        self.ai = L.LocalAI(os.path.join(self.dir, "assistant"), self.dir, self.prog)
        self.addCleanup(self.ai.stop)
        self.ai.install_runtime()
        self.assertEqual(self.TA.wait_job(self.ai)["state"], "done", self.ai.job)
        self.ai.download_model("qwen3.6-35b-a3b")
        self.assertEqual(self.TA.wait_job(self.ai, 60)["state"], "done", self.ai.job)

    def version(self, v):
        with open(os.path.join(self.prog, "VERSION"), "w") as f:
            f.write(v + "\n")

    def beside(self, name, on=True):
        p = os.path.join(os.path.dirname(self.ai.runtime()["plain"]), name)
        if on:
            open(p, "w").close()
        elif os.path.exists(p):
            os.remove(p)

    def test_made_at_install_and_started(self):
        rt = self.ai.runtime()
        self.assertTrue(rt["hardened"]); self.assertEqual(rt["path"], rt["plain"] + harden.TWIN)
        self.assertEqual(self.signed, [(rt["plain"] + harden.TWIN + harden.NEW, ())])     # passed without an exception
        hard = self.ai._load("runtime.json")["hard"]
        self.assertEqual((hard["ok"], hard["for"], hard["recipe"]), (True, "9.9.1", harden.recipe("llama")))
        self.assertFalse(self.ai.harden_due())
        self.ai.ensure("qwen3.6-35b-a3b", 8192, "off")
        self.assertEqual((self.ai.state, self.ai.proc.args[0]), ("ready", rt["path"]))
        self.assertEqual(self.ai.hard_row()["hardened"], True)
        self.ai.stop()
        # a twin that is a link, or noted as not passed: the program as loaded
        for bad in ("link", "noted"):
            twin = rt["plain"] + harden.TWIN
            if bad == "link":
                os.rename(twin, twin + ".keep"); os.symlink(rt["plain"], twin)
            else:
                r = self.ai._load("runtime.json"); r["hard"]["ok"] = False; self.ai._save("runtime.json", r)
            self.assertEqual((self.ai.runtime()["path"], self.ai.runtime()["hardened"]), (rt["plain"], False), bad)
            if bad == "link":
                os.remove(twin); os.rename(twin + ".keep", twin)
        # not at the Mac: nothing is due, nothing made
        with mock.patch.object(harden, "mac", lambda: False):
            self.version("9.9.2")
            self.assertFalse(self.ai.harden_due())

    def test_a_twin_that_does_not_start_the_model(self):
        self.beside("hardened-refuses")
        self.ai.ensure("qwen3.6-35b-a3b", 8192, "off")                                    # the twin refuses: the program as loaded, in the same call
        rt = self.ai.runtime()
        self.assertEqual((self.ai.state, self.ai.proc.args[0]), ("ready", rt["plain"]))
        self.assertFalse(rt["hardened"])
        hard = self.ai._load("runtime.json")["hard"]
        self.assertEqual(hard["failed"]["why"], "start")
        self.assertEqual(self.ai.bad_builds(), [])                                        # the build is fine: nothing marked
        row = self.ai.hard_row()
        self.assertEqual((row["hardened"], row["why"]), (False, "start"))
        self.ai.stop()
        self.ai.ensure("qwen3.6-35b-a3b", 8192, "off")                                    # not tried again in this version
        self.assertEqual(self.ai.proc.args[0], rt["plain"])
        self.ai.stop()
        # a new version of Kontor tries again: made anew, and once it starts the model it is the one
        self.beside("hardened-refuses", False)
        self.version("9.9.2")
        self.assertTrue(self.ai.harden_due())
        self.ai.ensure("qwen3.6-35b-a3b", 8192, "off")
        self.assertEqual(self.ai.proc.args[0], rt["plain"] + harden.TWIN)
        self.assertNotIn("failed", self.ai._load("runtime.json")["hard"])
        self.ai.stop()
        # neither starts it (the model is the trouble): nothing noted of the twin
        self.beside("refuse")
        with self.assertRaises(L.ModelError):
            self.ai.ensure("qwen3.6-35b-a3b", 8192, "off")
        self.assertNotIn("failed", self.ai._load("runtime.json")["hard"])
        self.assertTrue(self.ai.runtime()["hardened"])

    def test_a_twin_that_does_not_run_at_all(self):
        self.beside("hardened-broken")
        self.version("9.9.2")
        self.signed.clear()
        self.ai.ensure("qwen3.6-35b-a3b", 8192, "off")                                    # hardened first: no step passes -- started as loaded
        rt = self.ai.runtime()
        self.assertEqual([k for _p, k in self.signed], [tuple(s) for s in harden.STEPS["llama"]])
        self.assertEqual((self.ai.state, self.ai.proc.args[0], rt["hardened"]), ("ready", rt["plain"], False))
        self.assertFalse(os.path.exists(rt["plain"] + harden.TWIN)); self.assertFalse(os.path.exists(rt["plain"] + harden.TWIN + harden.NEW))
        hard = self.ai._load("runtime.json")["hard"]
        self.assertEqual((hard["ok"], hard["why"], hard["for"]), (False, "check", "9.9.2"))
        self.assertFalse(self.ai.harden_due())
        self.assertEqual(self.ai.hard_row()["why"], "check")


class Overview(unittest.TestCase):
    """Einstellungen -> Updates: each part a line -- present or not, hardened or not, with which exceptions or why not."""

    def test_the_lines(self):
        import service as MA
        here = os.path.realpath(tempfile.mkdtemp(prefix="kontor-hardrows-"))
        self.addCleanup(shutil.rmtree, here, True)
        TP.program_at(self, here)
        ai = L.LocalAI(os.path.join(here, "assistant"), here, here)
        ns = types.SimpleNamespace(python=R.Runtime(here), assistant=types.SimpleNamespace(ai=ai), program_dir=here)
        with mock.patch.object(harden, "mac", lambda: False):
            self.assertEqual(MA.App.hardened(ns), [])                                      # not a Mac: nothing to show
        harden.note(here, "app", {"ok": True, "keys": ["microphone"], "recipe": harden.recipe("app")})
        harden.note(here, "receipts", {"ok": False, "why": "check", "detail": "exit 6"})
        import mac_app
        import receipt_text
        with mock.patch.object(harden, "mac", lambda: True), mock.patch.object(mac_app, "ready", lambda: True), \
                mock.patch.object(receipt_text, "HELPER_BIN", os.path.join(here, "VERSION")):
            open(os.path.join(here, "VERSION"), "w").close()
            rows = MA.App.hardened(ns)
        self.assertEqual([r["part"] for r in rows], list(harden.PARTS))
        by = {r["part"]: r for r in rows}
        self.assertEqual((by["python"]["hardened"], by["python"]["why"]), (False, "apple"))       # the Mac's Python serves here
        self.assertEqual(by["llama"]["present"], False)
        self.assertEqual((by["app"]["hardened"], by["app"]["keys"]), (True, ["microphone"]))
        self.assertEqual((by["history"]["present"], by["history"]["why"]), (True, "pending"))     # made when balances are read
        self.assertEqual((by["receipts"]["hardened"], by["receipts"]["why"], by["receipts"]["detail"]), (False, "check", "exit 6"))
        for r in rows:
            self.assertEqual(set(r), {"part", "present", "hardened", "keys", "why", "detail"})
            self.assertIn(r["why"], harden.WHYS + ("",))


class Places(unittest.TestCase):
    """Where it is done: the service starts anew in the hardened twin once (never again in it, never in a loop when the twin
    then fails); the Mac app and the Touch ID helper signed once, not at every start (macOS would ask for the microphone each
    time); a receipt reader built before is hardened as it is -- not built anew (swiftc may be gone)."""

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="kontor-places-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.signed, self.runtime = [], {}

    def sign(self, path, keys):
        self.signed.append((path, tuple(keys)))
        self.runtime[path] = True
        return ""

    def info(self, path):
        return {"signed": True, "runtime": bool(self.runtime.get(path)), "never": [], "keys": []}

    def hardening(self):
        return [mock.patch.object(harden, "sign", self.sign), mock.patch.object(harden, "plain", lambda p: self.runtime.pop(p, None) and ""),
                mock.patch.object(harden, "info", self.info)]

    def patched(self, *patches):
        for p in patches:
            p.start(); self.addCleanup(p.stop)

    def test_the_service_starts_anew_in_the_twin_once(self):
        import service as S
        from fixtures import new_store
        from test_e2e import MockBridge, config_for_test, patch_today, reset_mock
        store = new_store(self.dir); store.save("config.json", config_for_test(os.path.join(self.dir, "Belege")))
        reset_mock(); patch_today()
        restarts = []
        self.patched(mock.patch.object(S, "restart_process", lambda app=None: restarts.append(app)), mock.patch.object(S, "code_settled", lambda *a: True),
                     mock.patch.object(S, "version_on_disk", S.version), mock.patch.object(harden, "mac", lambda: True))
        made = {"out": {"ok": True, "keys": ["library"]}, "twin_chosen": True}

        class Python:                                   # Kontor's own Python (pyruntime.Runtime): what came of hardening it
            def harden_now(self):
                if isinstance(made["out"], Exception):
                    raise made["out"]
                return made["out"]

            def restart_hardened(self):
                return made["twin_chosen"]
        app = S.App(store, self.dir, bridge_factory=MockBridge)
        app._python, app.restart_allowed = Python(), True
        self.assertFalse(app.hard_restart); self.assertFalse(app.restart_if_code_changed())
        app.harden_python()
        self.assertTrue(app.hard_restart)
        app.running = True
        self.assertFalse(app.restart_if_code_changed()); self.assertEqual(restarts, [])           # not while something is half done
        app.running = False
        with self.assertLogs("kontor", level="INFO") as cm:
            self.assertTrue(app.restart_if_code_changed())
        self.assertEqual(restarts, [app]); self.assertTrue(any("hardened now" in x for x in cm.output), cm.output)
        app.stop.clear()
        # the new start (in the twin, or back in the build's own program when the twin failed): nothing due -- no start anew
        for out, chosen in ((None, True), ({"ok": True, "keys": []}, False), ({"ok": False, "why": "check"}, True), (RuntimeError("codesign hung"), True)):
            again = S.App(store, self.dir, bridge_factory=MockBridge)
            again._python, again.restart_allowed = Python(), True
            made.update(out=out, twin_chosen=chosen)
            again.harden_python()
            self.assertFalse(again.hard_restart, out); self.assertFalse(again.restart_if_code_changed(), out)
        self.assertEqual(restarts, [app])
        # not at all where there is no Mac, nor in the demo
        made.update(out={"ok": True, "keys": []}, twin_chosen=True)
        for mac, demo in ((False, False), (True, True)):
            other = S.App(store, self.dir, bridge_factory=MockBridge)
            other._python, other.DEMO = Python(), demo
            with mock.patch.object(harden, "mac", lambda: mac):
                other.harden_python()
            self.assertFalse(other.hard_restart)

    def test_the_mac_app_signed_once(self):
        import mac_app as M
        app = os.path.join(self.dir, "Kontor.app")
        main = os.path.join(app, "Contents", "MacOS", "Kontor")
        os.makedirs(os.path.dirname(main))
        with open(main, "w") as f:
            f.write("app")
        with open(os.path.join(self.dir, "stamp"), "w") as f:
            f.write("w1\n")
        self.patched(*self.hardening(), mock.patch.object(M, "ROOT", self.dir), mock.patch.object(M, "APP", app),
                     mock.patch.object(M, "STAMP", os.path.join(self.dir, "stamp")), mock.patch.object(M, "LOCKFILE", os.path.join(self.dir, "lock")),
                     mock.patch.object(M, "supported", lambda: True), mock.patch.object(M, "ready", lambda: True),
                     mock.patch.object(M, "inputs", lambda: "w1"), mock.patch.object(M, "_starts", lambda a: ""))
        self.assertEqual(M.build(), "ok")
        self.assertEqual(self.signed, [(app, ("microphone",))])                    # built before this version: hardened once
        for _ in range(3):
            self.assertEqual(M.build(), "ok")
        self.assertEqual(len(self.signed), 1)                                     # ... and not at every start
        self.runtime.clear()                                                      # its signature is not hardened any more
        self.assertEqual(M.build(), "ok"); self.assertEqual(len(self.signed), 2)
        with open(main, "a") as f:
            f.write(" changed")                                                   # another program
        self.assertEqual(M.build(), "ok"); self.assertEqual(len(self.signed), 3)
        self.assertEqual(M.build(), "ok"); self.assertEqual(len(self.signed), 3)
        # it does not start hardened: its plain signature, and not tried again for the same app
        with open(main, "a") as f:
            f.write(" again")
        with mock.patch.object(M, "_starts", lambda a: "exit 9"):
            self.assertEqual(M.build(), "ok"); self.assertEqual(M.build(), "ok")
        self.assertEqual(len(self.signed), 4); self.assertFalse(self.runtime.get(app))
        self.assertFalse(harden.notes(self.dir)["app"]["ok"])

    def test_the_touch_id_helper_signed_once(self):
        import auth as A
        app = os.path.join(self.dir, ".touchid", "Kontor.app")
        exe = os.path.join(app, "Contents", "MacOS", "Kontor")
        os.makedirs(os.path.dirname(exe))
        with open(exe, "w") as f:
            f.write("#!/bin/sh\n")
        os.chmod(exe, 0o755)
        src = os.path.join(self.dir, "touchid.swift")
        with open(src, "w") as f:
            f.write("// source\n")
        os.utime(src, (1, 1))
        works = {"said": ""}
        self.patched(*self.hardening(), mock.patch.object(A, "ROOT", self.dir), mock.patch.object(A, "TOUCHID_APP", app),
                     mock.patch.object(A, "TOUCHID_BIN", exe), mock.patch.object(A, "TOUCHID_SRC", src), mock.patch.object(A.sys, "platform", "darwin"),
                     mock.patch.object(A, "_touchid_works", lambda: works["said"]))
        self.assertEqual(A.build_touchid(), "ok")
        self.assertEqual(self.signed, [(app, ())])
        self.assertEqual(A.build_touchid(), "ok"); self.assertEqual(len(self.signed), 1)
        # built anew, and the hardened one does not pass its check: back to its plain signature -- Touch ID as before
        with open(exe, "a") as f:
            f.write("# anew\n")
        works["said"] = "exit 1 no transport"
        self.assertEqual(A.build_touchid(), "ok")
        self.assertEqual(len(self.signed), 2); self.assertFalse(self.runtime.get(app)); self.assertTrue(A.touchid_available())

    def test_the_receipt_reader_passes_its_check_with_an_empty_file(self):
        r = random.Random(0)
        n = reader_case(self, r, self.dir, 2, "", b"picture not readable")     # (as on macOS 15 before: no picture, exit 2)
        self.assertEqual((n["ok"], n["why"], n["detail"]), (False, "check", "exit 2: picture not readable"))
        self.assertEqual(reader_case(self, r, self.dir, 1, "", b"")["detail"], "exit 1")
        self.assertTrue(reader_case(self, r, self.dir, 0, '{"text": "", "how": "none"}', b"")["ok"])
        # the reader itself: nothing at all is no picture -- no text, before ImageIO is asked (it makes a source of nothing)
        with open(program.path("receipt_ocr.swift")) as f:
            src = f.read()
        self.assertIn("} else if !data.isEmpty, let source = CGImageSourceCreateWithData(data as CFData, nil) {", src)

    def test_a_receipt_reader_built_before_is_hardened_as_it_is(self):
        import receipt_text as RT
        d = os.path.join(self.dir, ".receipt_ocr")
        os.makedirs(d)
        src, exe = os.path.join(self.dir, "receipt_ocr.swift"), os.path.join(d, "receipt_ocr")
        with open(src, "w") as f:
            f.write("// the reader\n")
        with open(exe, "w") as f:
            f.write("#!/bin/sh\ncat >/dev/null\necho '{\"how\": \"none\"}'\n")
        os.chmod(exe, 0o755)
        with open(exe + ".sha256", "w") as f:
            f.write("%s %s" % (RT._sha(src), RT._sha(exe)))                    # built by an earlier version, never hardened
        compiled = []
        real_run = RT.subprocess.run

        def run(cmd, **kw):
            if cmd and cmd[0] == "swiftc":
                compiled.append(cmd)
                raise FileNotFoundError("swiftc")                                # the developer tools gone since (a macOS update)
            return real_run(cmd, **kw)
        self.patched(*self.hardening(), mock.patch.object(RT, "ROOT", self.dir), mock.patch.object(RT, "HELPER_DIR", d),
                     mock.patch.object(RT, "HELPER_BIN", exe), mock.patch.object(RT, "HELPER_SRC", src), mock.patch.object(RT.sys, "platform", "darwin"),
                     mock.patch.object(RT.subprocess, "run", run))
        self.assertEqual(RT._helper(), exe)
        self.assertEqual((compiled, self.signed), ([], [(exe + ".new", ())]))       # hardened as it is, not built anew
        self.assertTrue(harden.notes(self.dir)["receipts"]["ok"]); self.assertFalse(os.path.exists(exe + ".new"))
        self.assertEqual(RT._helper(), exe); self.assertEqual(len(self.signed), 1)
        # its source changed: built anew -- without swiftc, said so (as before)
        with open(src, "a") as f:
            f.write("// changed\n")
        with self.assertRaises(RT.TextUnavailable):
            RT._helper()
        self.assertEqual(len(compiled), 1)



class Page(unittest.TestCase):
    """The lines on the page (#hd-box) in a browser, Mac and iPhone: the parts, gehärtet / nicht gehärtet with the reason,
    the exceptions -- nothing runs out of the window; not shown where there is no Mac."""

    @classmethod
    def setUpClass(cls):
        from http.server import ThreadingHTTPServer
        from test_tour import PASSWORD as PW, _playwright, settle
        from test_e2e import MockBridge, config_for_test, patch_today, reset_mock
        from service import App, make_handler
        from fixtures import new_store
        cls.sync_playwright, cls.settle, cls.password = staticmethod(_playwright()), staticmethod(settle), PW
        cls.dir = tempfile.mkdtemp(prefix="kontor-hd-ui-")
        store = new_store(cls.dir); store.save("config.json", config_for_test(os.path.join(cls.dir, "Belege")))
        reset_mock(); patch_today()
        cls.app = App(store, cls.dir, bridge_factory=MockBridge)
        cls.app.do_run(False, True)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.app))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d/" % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_the_lines_on_the_page(self):
        rows = [{"part": "python", "present": True, "hardened": True, "keys": ["library"], "why": "", "detail": ""},
                {"part": "llama", "present": True, "hardened": False, "keys": [], "why": "start", "detail": "<b>exit 4</b>"},
                {"part": "app", "present": True, "hardened": True, "keys": ["microphone"], "why": "", "detail": ""},
                {"part": "touchid", "present": False, "hardened": False, "keys": [], "why": "none", "detail": ""},
                {"part": "history", "present": True, "hardened": False, "keys": [], "why": "pending", "detail": ""},
                {"part": "receipts", "present": True, "hardened": True, "keys": [], "why": "", "detail": ""}]
        box = "#hd-box"
        with self.sync_playwright() as p:
            b = p.chromium.launch()
            for device in ({"viewport": {"width": 1440, "height": 900}}, {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True}):
                pg = b.new_context(**device).new_page()
                errors = []
                pg.on("pageerror", lambda e: errors.append(str(e)))
                with mock.patch.object(type(self.app), "hardened", lambda app: rows):
                    pg.goto(self.base); pg.fill("#login-pw", self.password)
                    if pg.is_visible("#login-pw2"):
                        pg.fill("#login-pw2", self.password)
                    pg.click("#login-btn"); pg.wait_for_selector("#shell:not(.hidden)", timeout=30000); self.settle(pg)
                    pg.evaluate("location.hash = '#settings/updates'"); pg.wait_for_selector(box, timeout=15000)
                    text = pg.inner_text(box)
                    for said in ("Schutz des Arbeitsspeichers", "Python (darin läuft Kontor)", "erlaubt: Bibliotheken ohne Apples Signatur",
                                 "gehärtet nicht gestartet, läuft wie bisher – neuer Versuch mit dem nächsten Update: <b>exit 4</b>",
                                 "erlaubt: Mikrofon", "nicht installiert", "wird beim nächsten Einlesen gehärtet", "ohne Ausnahme"):
                        self.assertIn(said, text)
                    self.assertEqual(pg.evaluate("document.querySelectorAll('#hd-box .pill.ok').length"), 3)
                    self.assertEqual(pg.evaluate("document.querySelectorAll('#hd-box .pill.warn').length"), 2)
                    self.assertIsNone(pg.query_selector("#hd-box b b"))                         # the detail is text, never markup
                    self.assertEqual(pg.evaluate("document.querySelector('#hd-box[data-ex=\"settings.updates.hardened\"] h2 .hq').dataset.help"), "hardened")
                    self.assertLessEqual(pg.evaluate("document.documentElement.scrollWidth - innerWidth"), 1)
                # the receipt reader not built yet: nothing to install -- made the first time the assistant reads a file
                later = [dict(r, present=False, hardened=False, why="none") if r["part"] == "receipts" else r for r in rows]
                with mock.patch.object(type(self.app), "hardened", lambda app: later):
                    pg.reload(); pg.wait_for_selector(box, timeout=15000); self.settle(pg)
                    text = pg.inner_text(box)
                    for said in ("Texterkennung für Belege und Bilder im Chat", "noch nicht gebraucht", "entsteht beim ersten Beleg oder Bild",
                                 "llama.cpp (Assistent, Diktieren, Suche nach Bedeutung)"):
                        self.assertIn(said, text)
                    self.assertEqual(text.count("nicht installiert"), 1)                          # (the Touch ID helper only)
                with mock.patch.object(type(self.app), "hardened", lambda app: []):
                    pg.reload(); pg.wait_for_selector("#vp-box, #up-check", timeout=15000); self.settle(pg)
                    self.assertIsNone(pg.query_selector(box))                                    # not a Mac: no lines
                self.assertEqual(errors, [])
                pg.context.close()
            b.close()


if __name__ == "__main__":
    unittest.main()
