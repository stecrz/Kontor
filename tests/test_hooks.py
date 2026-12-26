"""The briefing every chat gets about the other chats' work (.claude/hooks/briefing.py) and the push checks
(.githooks/pre-push, which the briefing turns on and Git itself calls for every push, and the guard before every command of
a chat, .claude/hooks/guard.py), on throwaway repositories: it lists what is new on main, fast-forwards only a clone with
nothing of its own, names overlapping files, stays silent while nothing changed -- and a version squashed onto a stale main is
refused, however the push is written. Also the guard's rules for the user's Mac (MacGuard), how it reads a shell line
(ShellLines), .claude/tools/release.py (ReleaseScript) and tests/affected.py (Affected)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import datetime
from zoneinfo import ZoneInfo

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".claude", "hooks", "briefing.py")
PRE_PUSH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".githooks", "pre-push")
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
ENV.pop("KONTOR_PUSH_OK", None)         # a release run with the exception (the user's yes) checks these tests too: the locks still lock
ENV.pop("KONTOR_SEEN", None)


@unittest.skipUnless(shutil.which("git"), "git fehlt")
class Briefing(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="kontor-briefing-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.git(self.dir, "init", "-q", "--bare", "origin.git")
        self.git(os.path.join(self.dir, "origin.git"), "symbolic-ref", "HEAD", "refs/heads/main")
        self.a, self.b = self.clone("a"), self.clone("b")
        self.publish(self.b, "1.0.0", "first version", {"web/app.js": "one\n"})
        self.git(self.a, "pull", "-q", "origin", "main")

    def git(self, cwd, *args):
        r = subprocess.run(["git"] + list(args), cwd=cwd, env=ENV, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def clone(self, name, *how):
        d = os.path.join(self.dir, name)
        self.git(self.dir, "clone", "-q", *how, "origin.git", name)
        self.git(d, "checkout", "-q", "-B", "main")
        os.makedirs(os.path.join(d, ".claude", "hooks"))
        shutil.copy(HOOK, os.path.join(d, ".claude", "hooks", "briefing.py"))
        shutil.copy(GUARD, os.path.join(d, ".claude", "hooks", "guard.py"))      # what the push check asks
        os.makedirs(os.path.join(d, ".githooks"))
        shutil.copy(PRE_PUSH, os.path.join(d, ".githooks", "pre-push"))
        with open(os.path.join(d, ".git", "info", "exclude"), "a") as f:
            f.write(".claude/\n.githooks/\n")
        return d

    def publish(self, d, version, subject, files, push=True):
        """One version as release.py writes it: its files, VERSION, its section on top of the changelog (the clock's time)."""
        try:
            with open(os.path.join(d, "CHANGELOG.md")) as f:
                log = f.read().split("\n", 2)[2]
        except OSError:
            log = ""
        section = "## %s (%s)\n- %s\n\n" % (version, datetime.datetime.now(ZoneInfo("Europe/Berlin")).strftime("%Y-%m-%d %H:%M"), subject)
        for name, text in dict(files, VERSION=version + "\n", **{"CHANGELOG.md": "# Änderungen\n\n" + section + log}).items():
            os.makedirs(os.path.dirname(os.path.join(d, name)) or d, exist_ok=True)
            with open(os.path.join(d, name), "w") as f:
                f.write(text)
        self.git(d, "add", "-A")
        self.git(d, "commit", "-q", "-m", "%s: %s" % (version, subject), "-m", "Claude Test: https://claude.ai/code/session_01ABCDwxyz")
        if push:
            return self.push(d)

    def push(self, d, *words, **env):
        """`git push -q origin HEAD:main` -- or the words given, a whole command line -- as a chat would run it: Git's own hook decides."""
        return subprocess.run(list(words) or ["git", "push", "-q", "origin", "HEAD:main"], cwd=d, env=dict(ENV, **env), capture_output=True, text=True)

    def briefing(self, d, *args):
        r = subprocess.run([sys.executable, os.path.join(d, ".claude", "hooks", "briefing.py")] + list(args), cwd=d, env=ENV,
                           input="{}", capture_output=True, text=True, timeout=60)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return r.stdout

    def test_untouched_clone_is_fast_forwarded_and_told_what_is_new(self):
        self.briefing(self.a, "hook")
        self.assertEqual(self.briefing(self.a, "hook"), "")                         # nothing new: silent
        self.publish(self.b, "1.0.1", "sharper charts", {"web/app.js": "two\n", "report.py": "x = 1\n"})
        out = self.briefing(self.a, "hook")
        self.assertIn("main steht bei 1.0.1", out)
        self.assertIn("1.0.1: sharper charts · Chat …wxyz · ", out)
        self.assertIn("web/app.js", out); self.assertIn("report.py", out)
        self.assertNotIn("VERSION", out); self.assertNotIn("CHANGELOG", out)        # every version changes these
        self.assertIn("steht jetzt auf 1.0.1", out)
        self.assertEqual(self.git(self.a, "rev-parse", "HEAD"), self.git(self.a, "rev-parse", "origin/main"))
        self.assertEqual(self.briefing(self.a, "hook"), "")
        self.assertIn("main steht bei 1.0.1", self.briefing(self.a))                # by hand: always the state

    def test_the_sessions_saved_work_is_named_in_a_new_clone(self):
        """Unfinished work saved on the session's branch (release.py --sichern): a new clone of that session is told what lies there
        and how to go on -- not once it has it or saved it itself, never another session's."""
        self.git(self.b, "checkout", "-q", "-b", "claude/x-1"); os.makedirs(os.path.join(self.b, "web"), exist_ok=True)
        with open(os.path.join(self.b, "web", "half.js"), "w") as f:
            f.write("half\n")
        self.git(self.b, "add", "-A"); self.git(self.b, "commit", "-q", "-m", "wip"); self.git(self.b, "push", "-q", "origin", "HEAD:refs/heads/claude/x-1")
        self.assertNotIn("Zwischenstand", self.briefing(self.a))                     # on main
        self.git(self.a, "checkout", "-q", "-b", "claude/y-1"); self.assertNotIn("Zwischenstand", self.briefing(self.a))
        self.git(self.a, "checkout", "-q", "-b", "claude/x-1")
        out = self.briefing(self.a)
        self.assertIn("Auf GitHub liegt der Zwischenstand dieser Sitzung (claude/x-1, 1 Datei, ungeprüft: web/half.js)", out)
        with open(os.path.join(self.a, "own.txt"), "w") as f:
            f.write("x\n")
        self.assertIn("Zwischenstand", self.briefing(self.a)); os.remove(os.path.join(self.a, "own.txt"))          # (with work of its own above all: it would save over it)
        tip = self.git(self.a, "rev-parse", "FETCH_HEAD"); self.git(self.a, "update-ref", "refs/kontor/saved", tip)
        self.assertNotIn("Zwischenstand", self.briefing(self.a)); self.git(self.a, "update-ref", "-d", "refs/kontor/saved")          # saved from here
        way = re.search(r"weiter damit[^`]*: `([^`]+)`", out).group(1)
        self.assertEqual(subprocess.run(way, shell=True, cwd=self.a, env=ENV, capture_output=True).returncode, 0)
        self.assertTrue(os.path.exists(os.path.join(self.a, "web", "half.js"))); self.assertNotIn("Zwischenstand", self.briefing(self.a))

    def test_own_work_is_never_touched_and_overlap_is_named(self):
        self.briefing(self.a, "hook")
        with open(os.path.join(self.a, "web", "app.js"), "w") as f:
            f.write("mine\n")
        with open(os.path.join(self.a, "tax.py"), "w") as f:
            f.write("mine\n")
        head = self.git(self.a, "rev-parse", "HEAD")
        self.publish(self.b, "1.0.1", "sharper charts", {"web/app.js": "two\n", "report.py": "x = 1\n"})
        out = self.briefing(self.a, "hook")
        self.assertIn("Überschneidung mit deiner Arbeit: web/app.js –", out)
        self.assertIn("git pull --rebase origin main", out)
        self.assertNotIn("steht jetzt auf", out)
        self.assertEqual(self.git(self.a, "rev-parse", "HEAD"), head)
        with open(os.path.join(self.a, "web", "app.js")) as f:
            self.assertEqual(f.read(), "mine\n")
        self.assertEqual(self.briefing(self.a, "hook"), "")                         # told once, no nagging
        # committed work counts as well: not fast-forwarded, the overlap still named with the next foreign version
        self.git(self.a, "commit", "-q", "-am", "wip")
        self.publish(self.b, "1.0.2", "more", {"web/app.js": "three\n"})
        out = self.briefing(self.a, "hook")
        self.assertIn("1.0.1: sharper charts", out); self.assertIn("1.0.2: more", out)
        self.assertIn("Überschneidung mit deiner Arbeit: web/app.js –", out)
        self.assertEqual(self.git(self.a, "log", "-1", "--format=%s"), "wip")

    def stale(self):
        """Chat a squashes its work onto a newer main without rebasing: b's version would be gone."""
        self.briefing(self.a, "hook")                                               # turns the push check on
        self.assertEqual(self.git(self.a, "config", "core.hooksPath"), ".githooks")
        self.assertEqual(self.publish(self.b, "1.0.1", "sharper charts", {"report.py": "x = 1\n"}).returncode, 0)
        self.publish(self.a, "1.0.1", "mine", {"tax.py": "mine\n"}, push=False)
        self.git(self.a, "fetch", "-q", "origin", "main")
        self.git(self.a, "reset", "-q", "--soft", "origin/main")
        self.git(self.a, "commit", "-q", "-m", "1.0.2: mine")

    def on_github(self):
        return self.git(self.b, "ls-remote", "--heads", "origin").split()

    def test_push_from_a_stale_main_is_refused(self):
        self.stale()
        there = self.on_github()
        r = self.push(self.a)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Push nach main abgelehnt", r.stderr)
        self.assertIn("VERSION 1.0.1 ist nicht höher als 1.0.1", r.stderr); self.assertIn("release.py", r.stderr)
        self.assertEqual(self.on_github(), there)
        self.assertEqual(there, [self.git(self.b, "rev-parse", "HEAD"), "refs/heads/main"])
        # done the right way -- on top of main, the next number -- it goes through
        self.git(self.a, "reset", "-q", "--hard", "origin/main")
        r = self.publish(self.a, "1.0.2", "mine", {"tax.py": "mine\n"})
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_refused_however_the_push_is_written(self):
        # Git itself calls the hook: no spelling of the command gets past it -- a chat's guard reads only the line it is shown
        # (before 3.18.0 each of these went out unchecked: the full check hung on the words `git push` at the line's start)
        self.stale()
        there, git = self.on_github(), shutil.which("git")
        for words in (["git", "-c", "push.negotiate=true", "push", "-q", "origin", "HEAD:main"], ["git", "--no-pager", "push", "origin", "HEAD:main"],
                      ["env", "git", "push", "origin", "HEAD:main"], [git, "push", "origin", "HEAD:main"], ["git", "push", "origin", "HEAD:refs/heads/main"],
                      ["bash", "-c", "X=1 git push origin HEAD:main"], ["sh", "-c", "if true\nthen git push origin 'HEAD:main'\nfi"],
                      [sys.executable, "-c", "import subprocess, sys; sys.exit(subprocess.run(['git', 'push', 'origin', 'HEAD:main']).returncode)"],
                      ["git", "push", "origin", "HEAD:main", "HEAD:refs/heads/other"]):
            r = self.push(self.a, *words)
            self.assertNotEqual(r.returncode, 0, words); self.assertIn("Push nach main abgelehnt", r.stderr, words)
            self.assertEqual(self.on_github(), there, words)
        r = self.push(self.dir, "git", "-C", self.a, "push", "origin", "HEAD:main")                 # from elsewhere
        self.assertNotEqual(r.returncode, 0); self.assertIn("Push nach main abgelehnt", r.stderr)
        r = self.push(self.a, KONTOR_PUSH_OK="1")                                    # the exception is for lost lines, never for this
        self.assertNotEqual(r.returncode, 0); self.assertIn("nicht höher als 1.0.1", r.stderr)
        self.assertEqual(self.on_github(), there)

    def test_the_exception_leaves_out_only_lost_lines(self):
        self.briefing(self.a, "hook")
        start = self.git(self.a, "rev-parse", "HEAD")
        self.assertEqual(self.publish(self.b, "1.0.1", "sharper charts", {"web/app.js": "one\nadded by the other chat\n"}).returncode, 0)
        there = self.on_github()
        # an older tree under the new main, VERSION and CHANGELOG taken from it: the chain looks right, the other chat's line is gone (3.16.35)
        self.git(self.a, "fetch", "-q", "origin", "main")
        self.git(self.a, "reset", "-q", "--soft", "origin/main")
        self.git(self.a, "checkout", "origin/main", "--", "VERSION", "CHANGELOG.md")
        self.publish(self.a, "1.0.2", "mine", {"tax.py": "mine and long enough\n"}, push=False)
        r = self.push(self.a)
        self.assertNotEqual(r.returncode, 0); self.assertIn("web/app.js: added by the other chat", r.stderr); self.assertEqual(self.on_github(), there)
        r = self.push(self.a, KONTOR_SEEN=start)                                     # release.py names where the work began: that version came after it
        self.assertEqual(r.returncode, 1); self.assertIn("erst nach deinem Ausgangsstand 1.0.0", r.stderr)
        r = self.push(self.a, KONTOR_PUSH_OK="1")                                    # weighed (docs/rules/parallel.md): goes
        self.assertEqual(r.returncode, 0, r.stderr)
        # an entry of the changelog that is published stays as it is; a typo mended on purpose: the same exception
        self.publish(self.a, "1.0.3", "typo", {}, push=False)
        with open(os.path.join(self.a, "CHANGELOG.md")) as f:
            new = f.read()
        self.assertIn("- sharper charts\n", new)
        with open(os.path.join(self.a, "CHANGELOG.md"), "w") as f:
            f.write(new.replace("- sharper charts\n", "- sharper diagrams\n"))
        self.git(self.a, "commit", "-q", "--amend", "-am", "1.0.3: typo")
        r = self.push(self.a)
        self.assertNotEqual(r.returncode, 0); self.assertIn("CHANGELOG.md verliert 1 Zeile(n) von main, etwa: - sharper charts", r.stderr)
        self.assertEqual(self.push(self.a, KONTOR_PUSH_OK="1").returncode, 0)
        # ... but never a version that is none: VERSION not raised, with the exception or without
        with open(os.path.join(self.a, "tax.py"), "w") as f:
            f.write("more of mine\n")
        self.git(self.a, "commit", "-q", "-am", "1.0.3: once more")
        for env in ({}, {"KONTOR_PUSH_OK": "1"}):
            r = self.push(self.a, **env)
            self.assertNotEqual(r.returncode, 0, env); self.assertIn("VERSION 1.0.3 ist nicht höher als 1.0.3", r.stderr)

    def hook(self, d, lines, **env):
        """The hook as Git calls it: on stdin a line per ref pushed -- <local ref> <local commit> <remote ref> <commit there now>."""
        r = subprocess.run([sys.executable, os.path.join(d, ".githooks", "pre-push"), "origin", "made-up"], cwd=d, env=dict(ENV, **env),
                           input=lines, capture_output=True, text=True, timeout=60)
        return r.returncode, r.stderr

    def test_what_git_hands_the_hook(self):
        self.briefing(self.a, "hook")
        old, zero = self.git(self.a, "rev-parse", "HEAD"), "0" * 40
        self.assertEqual(self.publish(self.b, "1.0.1", "sharper charts", {"report.py": "x = 1\n"}).returncode, 0)
        self.git(self.a, "fetch", "-q", "origin", "main")
        new = self.git(self.a, "rev-parse", "origin/main")
        self.publish(self.a, "1.0.1", "mine", {"tax.py": "mine\n"}, push=False)
        mine = self.git(self.a, "rev-parse", "HEAD")
        # a main that is not in what is pushed -- what a forced push would put over it: refused before anything is sent
        code, err = self.hook(self.a, "HEAD %s refs/heads/main %s\n" % (mine, new))
        self.assertEqual(code, 1); self.assertIn("Der neueste main steckt nicht in deiner Arbeit", err); self.assertIn("git pull --rebase origin main", err)
        self.assertEqual(self.hook(self.a, "HEAD %s refs/heads/main %s\n" % (mine, new), KONTOR_PUSH_OK="1")[0], 1)
        # GitHub's main is one this clone does not know yet (another chat was faster since the last fetch)
        code, err = self.hook(self.a, "HEAD %s refs/heads/main %s\n" % (mine, "1" * 40))
        self.assertEqual(code, 1); self.assertIn("Der neueste main steckt nicht in deiner Arbeit", err); self.assertIn("noch nicht kennt", err)
        # main removed
        code, err = self.hook(self.a, "(delete) %s refs/heads/main %s\n" % (zero, new))
        self.assertEqual(code, 1); self.assertIn("main nie löschen", err)
        # built on what is there: goes; other branches and tags are not the hook's business; a main that is new there neither
        self.assertEqual(self.hook(self.a, "HEAD %s refs/heads/main %s\n" % (mine, old)), (0, ""))
        self.assertEqual(self.hook(self.a, "HEAD %s refs/heads/other %s\nrefs/tags/x %s refs/tags/x %s\n" % (mine, zero, mine, zero)), (0, ""))
        self.assertEqual(self.hook(self.a, "HEAD %s refs/heads/main %s\n" % (mine, zero)), (0, ""))
        self.assertEqual(self.hook(self.a, ""), (0, ""))
        # the check itself not there or broken: refused and said -- never let through unchecked
        with open(os.path.join(self.a, ".claude", "hooks", "guard.py"), "w") as f:
            f.write("def pushed_problem(*a, **k):\n    raise RuntimeError('broken')\n")
        code, err = self.hook(self.a, "HEAD %s refs/heads/main %s\n" % (mine, old))
        self.assertEqual(code, 1); self.assertIn("Die Prüfung selbst ist fehlgeschlagen (RuntimeError: broken)", err)
        os.remove(os.path.join(self.a, ".claude", "hooks", "guard.py"))
        code, err = self.hook(self.a, "HEAD %s refs/heads/main %s\n" % (mine, old))
        self.assertEqual(code, 1); self.assertIn("Die Prüfung selbst ist fehlgeschlagen", err)
        self.assertEqual(self.hook(self.a, "HEAD %s refs/heads/other %s\n" % (mine, zero)), (0, ""))          # (nothing for main: nothing to check)

    def test_a_shallow_clone_keeps_a_commit_in_common_with_main(self):
        # cloud sessions clone shallow. The briefing fetched main with --depth=50 there: the history was cut anew below main,
        # and after more foreign versions than that the own work had no commit in common with main -- release.py then said
        # "nothing to publish" and left the change lying (found before 3.18.0; 49 versions came on one day)
        c = self.clone("c", "--no-local", "--depth=1")
        self.assertEqual(self.git(c, "rev-parse", "--is-shallow-repository"), "true")
        start = self.git(c, "rev-parse", "HEAD")
        with open(os.path.join(c, "tax.py"), "w") as f:
            f.write("mine\n")
        self.git(c, "add", "tax.py"); self.git(c, "commit", "-q", "-m", "wip")
        for i in range(1, 53):
            self.publish(self.b, "1.0.%d" % i, "more", {"report.py": "x = %d\n" % i}, push=False)
        self.git(self.b, "push", "-q", "origin", "HEAD:main")
        out = self.briefing(c, "hook")
        self.assertIn("main steht bei 1.0.52", out); self.assertNotIn("flache", out)
        self.assertEqual(self.git(c, "merge-base", "HEAD", "origin/main"), start)
        self.assertEqual(self.git(c, "log", "-1", "--format=%s"), "wip")
        # a clone cut apart before: the briefing fetches deeper until the two meet again
        self.git(c, "fetch", "-q", "--depth=1", "origin", "main")
        self.assertNotEqual(subprocess.run(["git", "merge-base", "HEAD", "origin/main"], cwd=c, env=ENV, capture_output=True).returncode, 0)
        self.briefing(c, "hook")
        self.assertEqual(self.git(c, "merge-base", "HEAD", "origin/main"), start)

    def test_never_fails_outside_a_repository(self):
        d = os.path.join(self.dir, "plain"); os.makedirs(os.path.join(d, ".claude", "hooks"))
        shutil.copy(HOOK, os.path.join(d, ".claude", "hooks", "briefing.py"))
        r = subprocess.run([sys.executable, os.path.join(d, ".claude", "hooks", "briefing.py"), "hook"], cwd=d,
                           env=dict(ENV, GIT_CEILING_DIRECTORIES=self.dir), input="", capture_output=True, text=True, timeout=60)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))


class TestsOnGitHub(unittest.TestCase):
    """The line on GitHub's tests (made-up runs): a red version names the chat that broke it; the night's run (random cases,
    belongs to no version) red -> the next chat fixes it, and once a "fix nightly" version is on main the others leave it."""

    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("briefing", HOOK)
        self.B = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.B)

    def run_(self, sha, title, ok=True, status="completed"):
        return {"head_sha": sha, "display_title": title, "status": status, "conclusion": ("success" if ok else "failure") if status == "completed" else None}

    def night(self, n, ok, version="3.1.2", conclusion=None):
        return {"id": n, "head_sha": "c%05d" % n, "status": "completed", "conclusion": conclusion or ("success" if ok else "failure"),
                "created_at": "2026-11-22T02:17:00Z", "display_title": "Zufallsläufe", "head_commit": {"message": version + ": something\n\nClaude X: y"}}

    def summary(self, push, night, log=""):
        self.since = []
        def since(iso):
            self.since.append(iso); return log
        return self.B.ci_summary(push, night, since, lambda sha: "Chat …ABCD")

    def test_versions_and_night(self):
        push = [self.run_("bbb", "3.1.3: b", status="in_progress"), self.run_("aaa", "3.1.2: a")]
        line, key = self.summary(push, [])
        self.assertEqual((line, key), ("Tests auf GitHub: läuft für 3.1.3; 3.1.2 grün", "ok"))
        line, key = self.summary(push, [self.night(7, True)])
        self.assertIn("Nachtlauf (Zufallsfälle) für 3.1.2 grün", line); self.assertEqual(key, "ok")
        # a red version: the chat that pushed does not wait -- the next chat that sees it fixes it, marked "fix ci"
        red = [dict(self.run_("ccc", "3.1.4: c", ok=False), id=12), dict(self.run_("bbb", "3.1.3: b", ok=False), id=11, created_at="2026-11-24T01:00:00Z"),
               self.run_("aaa", "3.1.2: a")]
        line, key = self.summary(red, [])
        self.assertIn("ROT seit 3.1.3 (Chat …ABCD)", line); self.assertIn("fix ci", line); self.assertIn("gh run view 11 --log-failed", line)
        self.assertIn("gh run rerun 11 --failed", line); self.assertEqual(key, "red bbb"); self.assertEqual(self.since, ["2026-11-24T01:00:00Z"])
        # a fix on main whose own run is not done yet: the others leave it (the key changes, so every chat hears it once)
        line, key = self.summary(red, [], "3.1.5: fix ci: date in WebKit\x1fClaude X: https://claude.ai/code/session_01Qwxyz\n\x1e")
        self.assertIn("rot seit 3.1.3, behoben in 3.1.5 (Chat …wxyz)", line); self.assertNotIn("ROT", line); self.assertEqual(key, "red-fixed bbb")
        # ... its run done and still red: not fixed
        line, key = self.summary([self.run_("ddd", "3.1.5: fix ci: date", ok=False)] + red, [], "3.1.5: fix ci: date in WebKit\x1f\x1e")
        self.assertIn("ROT seit 3.1.3", line); self.assertEqual(key, "red bbb")

    def test_a_run_cut_short_is_not_green_and_the_newest_fix_counts(self):
        # timed out or cancelled counts as red, named -- the version before it must not read "green" behind it
        for how in ("timed_out", "cancelled"):
            push = [dict(self.run_("ccc", "3.1.3: c"), conclusion=how, id=12, created_at="2026-11-24T01:00:00Z"), self.run_("aaa", "3.1.2: a")]
            line, key = self.summary(push, [])
            self.assertIn("ROT (%s) seit 3.1.3 (Chat …ABCD)" % how, line); self.assertNotIn("grün", line); self.assertEqual(key, "red ccc")
            self.assertIn("gh run rerun 12 --failed", line)
        # ... in a red streak too: the oldest of it is the version that broke it; skipped is no result at all
        push = [dict(self.run_("ddd", "3.1.4: d"), conclusion="skipped"), dict(self.run_("ccc", "3.1.3: c", ok=False), id=12),
                dict(self.run_("bbb", "3.1.2: b"), conclusion="cancelled", id=11), self.run_("aaa", "3.1.1: a")]
        line, key = self.summary(push, [])
        self.assertIn("ROT (cancelled) seit 3.1.2", line); self.assertEqual(key, "red bbb")
        self.assertEqual(self.summary([dict(self.run_("ddd", "3.1.4: d"), conclusion="skipped"), self.run_("aaa", "3.1.1: a")], []),
                         ("Tests auf GitHub: 3.1.1 grün", "ok"))
        # a second fix while the first one's run stayed red: the newest fix counts (the commits come newest first) -- its run
        # is still on its way, the others leave it
        red = [dict(self.run_("ddd", "3.1.5: fix ci: one", ok=False), id=13), dict(self.run_("bbb", "3.1.3: b", ok=False), id=11, created_at="2026-11-24T01:00:00Z"),
               self.run_("aaa", "3.1.2: a")]
        log = ("3.1.6: fix ci: two\x1fClaude X: https://claude.ai/code/session_01Qabcd\n\x1e"
               "3.1.5: fix ci: one\x1fClaude X: https://claude.ai/code/session_01Qwxyz\n\x1e")
        line, key = self.summary(red, [], log)
        self.assertIn("rot seit 3.1.3, behoben in 3.1.6 (Chat …abcd) – dessen Lauf läuft", line); self.assertNotIn("ROT", line)
        self.assertEqual(key, "red-fixed bbb")
        # ... its run done and red as well: not fixed
        line, key = self.summary([dict(self.run_("eee", "3.1.6: fix ci: two", ok=False), id=14)] + red, [], log)
        self.assertIn("ROT seit 3.1.3", line); self.assertEqual(key, "red bbb")
        # the night: the newest fix is the one named
        night = "3.1.6: fix nightly: again\x1fClaude X: https://claude.ai/code/session_01Qabcd\n\x1e3.1.4: fix nightly: rounding\x1fClaude X: https://claude.ai/code/session_01Qwxyz\n\x1e"
        line, key = self.summary([self.run_("aaa", "3.1.2: a")], [self.night(8, False)], night)
        self.assertIn("Nachtlauf für 3.1.2 rot, behoben in 3.1.6 (Chat …abcd)", line); self.assertEqual(key, "night-fixed 8")

    def test_red_night_is_fixed_by_the_next_chat_once(self):
        push = [self.run_("aaa", "3.1.2: a")]
        line, key = self.summary(push, [self.night(8, False), self.night(7, True)])
        self.assertIn("Nachtlauf (Zufallsfälle) für 3.1.2 ROT", line); self.assertIn("fix nightly", line); self.assertIn("KONTOR_FUZZ_SEED=", line)
        self.assertIn("gh run view 8 --log-failed", line); self.assertIn("KONTOR_FUZZ_SEEDS=1000", line)
        self.assertEqual(key, "night-red 8"); self.assertEqual(self.since, ["2026-11-22T02:17:00Z"])       # only what came after the run
        # versions since then that are no fix: still red
        line, key = self.summary(push, [self.night(8, False)], "3.1.3: nightly mentioned in passing\x1fClaude X: session_01Q\x1e3.1.4: other\x1f\x1e")
        self.assertEqual(key, "night-red 8")
        # a fix on main: the others leave it -- the key changes, so every chat hears it once
        line, key = self.summary(push, [self.night(8, False)], "3.1.5: other\x1f\x1e3.1.4: fix nightly: rounding at the turn of the year\x1fClaude X: https://claude.ai/code/session_01Qwxyz\n\x1e")
        self.assertIn("Nachtlauf für 3.1.2 rot, behoben in 3.1.4 (Chat …wxyz)", line); self.assertNotIn("ROT", line); self.assertEqual(key, "night-fixed 8")
        # ... only a fix after the night was over: one while it ran (some jobs done, the others still on their way) saw only part
        self.summary(push, [dict(self.night(8, False), updated_at="2026-11-22T09:41:00Z")])
        self.assertEqual(self.since, ["2026-11-22T09:41:00Z"])
        # the next night green again
        line, key = self.summary(push, [self.night(9, True, "3.1.5"), self.night(8, False)])
        self.assertIn("für 3.1.5 grün", line); self.assertEqual(key, "ok")
        # timed out or cancelled counts as red too (named); still running or skipped: the last finished one counts
        line, key = self.summary(push, [self.night(10, False, conclusion="timed_out")]); self.assertIn("ROT (timed_out)", line)
        running = dict(self.night(11, True), status="in_progress", conclusion=None)
        self.assertEqual(self.summary(push, [running, self.night(10, False)])[1], "night-red 10")

    def test_a_missing_night_is_said(self):
        # GitHub's schedule starts the night at 3:05 German time, often hours late, now and then not at all; one that did not run
        # must not hide behind the last run
        push, last = [self.run_("aaa", "3.1.2: a")], self.night(7, True)        # started 22.11., 02:17 UTC
        at = lambda iso: datetime.datetime.fromisoformat(iso + "+00:00")
        line, key = self.B.ci_summary(push, [last], lambda iso: "", lambda sha: "", at("2026-11-23T15:00:00"))
        self.assertIn("Nachtlauf fehlt – zuletzt gelaufen am 22.11.", line); self.assertIn("nightly.yml", line); self.assertIn("Run workflow", line)
        self.assertEqual(key, "night-missing 7")
        self.assertIn("Nachtlauf (Zufallsfälle) für 3.1.2 grün", line)          # what the last one found stays said
        self.assertEqual(self.B.ci_summary(push, [last], lambda iso: "", lambda sha: "", at("2026-11-23T14:00:00"))[1], "ok")   # 35 h: a day and GitHub's delay
        running = dict(self.night(8, True), status="in_progress", conclusion=None, created_at="2026-11-23T02:05:00Z")
        self.assertEqual(self.B.ci_summary(push, [running, last], lambda iso: "", lambda sha: "", at("2026-11-23T15:00:00"))[1], "ok")
        self.assertEqual(self.summary(push, [last])[1], "ok")                   # without the time: never
        broken = dict(last, created_at="")
        self.assertEqual(self.B.ci_summary(push, [broken], lambda iso: "", lambda sha: "", at("2026-11-23T15:00:00"))[1], "ok")

    def test_nothing_known_says_nothing(self):
        self.assertEqual(self.summary([], []), ("", ""))

    def test_night_tests_are_what_nightly_runs(self):
        # the hint for a red night names the files to check again -- the click paths and data worlds (3.17.64, 3.17.66) were missing
        with open(os.path.join(os.path.dirname(HOOK), "..", "..", ".github", "workflows", "nightly.yml"), encoding="utf-8") as f:
            runs = set(re.findall(r"\btests/test_\w+\.py\b", "\n".join(l for l in f if re.match(r"\s*- \{name:", l))))
        self.assertEqual(set(self.B.NIGHT_TESTS.split()), runs)


GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".claude", "hooks", "guard.py")
SETTINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".claude", "settings.json")


def guard_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("guard", GUARD)
    g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
    return g


class MacGuard(unittest.TestCase):
    """On the user's Mac: never Kontor's data folder without his word, never MoneyMoney's own data, never a transfer -- for
    every tool that reaches the Mac, not for one tool's name: a tool of the attached machine (mcp__remote-devices__...), and
    the usual ones sent there with `_host` (Bash, Read, Grep, Glob, Edit, Write -- how a cloud session reaches an attached
    computer; before 3.18.0 these went through, and no test held any of the three rules)."""
    MAC = "/Users/x/Library/"
    FOLDER = MAC + "Application Support/Kontor"
    MONEY = MAC + "Containers/com.moneymoney-app.retail/Data/Library/Application Support/MoneyMoney/Database/MoneyMoney.sqlite"

    def guard(self, tool, **tool_input):
        r = subprocess.run([sys.executable, GUARD], env=ENV, capture_output=True, text=True, timeout=60,
                           input=json.dumps({"tool_name": tool, "tool_input": tool_input, "cwd": tempfile.gettempdir()}))
        return r.returncode, r.stderr

    def reach(self, what):
        """The same thing asked through every tool that gets to the Mac."""
        return [("mcp__remote-devices__run", {"command": "cat '%s'" % what}), ("mcp__remote-devices__files__read", {"path": what}),
                ("Bash", {"command": "ls -la '%s'" % what, "_host": "Mac"}), ("Bash", {"command": "ls %s" % what.replace(" ", "\\ "), "_host": "Mac"}),
                ("Read", {"file_path": what, "_host": "Mac"}), ("Grep", {"pattern": "iban", "path": what, "_host": "Mac"}),
                ("Glob", {"pattern": what + "/**/*", "_host": "Mac"}), ("Edit", {"file_path": what, "old_string": "a", "new_string": "b", "_host": "Mac"}),
                ("Write", {"file_path": what, "content": "x", "_host": "Mac"})]

    def test_kontors_data_folder_only_with_his_word(self):
        for tool, given in self.reach(self.FOLDER + "/config.json"):
            code, why = self.guard(tool, **given)
            self.assertEqual(code, 2, (tool, given)); self.assertIn("Kontors Datenordner am Mac nur mit ausdrücklicher Erlaubnis", why)
        # allowed by the user in this session: the word in the call
        self.assertEqual(self.guard("Bash", command="ls '%s'  # KONTOR_DATEN_ERLAUBT" % self.FOLDER, _host="Mac"), (0, ""))
        self.assertEqual(self.guard("mcp__remote-devices__run", command="ls '%s'  # KONTOR_DATEN_ERLAUBT" % self.FOLDER), (0, ""))
        self.assertEqual(self.guard("Bash", command="ls ~/Library/'Application Support/Kontor-Archiv'", _host="Mac")[0], 2)      # (its neighbours too: no guessing)
        self.assertEqual(self.guard("Bash", command="ls ~/Applications/Kontor", _host="Mac"), (0, ""))                         # the program folder is not the data

    def test_the_folder_in_two_parts_or_written_otherwise(self):
        """The same folders reached without their name standing in one piece (the second review: all six went through): the
        folder in one field and what is sought in another, any quoting, a placeholder, `cd` there first -- and the folders
        they lie in never as a whole."""
        lib, data, money, whole = self.MAC, "Kontors Datenordner am Mac", "MoneyMoneys eigene Daten", "nie als Ganzes"
        for tool, given, why in (
                ("Grep", {"pattern": "iban", "path": lib + "Application Support", "glob": "Kontor/**"}, data),
                ("Glob", {"pattern": "Kontor/**/*", "path": lib + "Application Support"}, data),
                ("Bash", {"command": "cd ~/Library/Application\\ Support && ls -la Kontor"}, data),
                ("Bash", {"command": 'cat ~/Library/"Application Support"/Kontor/config.json'}, data),
                ("Bash", {"command": "ls ~/Library/Application*/Kontor"}, data),
                ("Bash", {"command": "cd ~/Library/Containers && ls com.moneymoney*"}, money),
                # ... and their kin
                ("Bash", {"command": "cat ~/Library/'Application Support'/Kontor/config.json"}, data),
                ("Bash", {"command": "cd ~/Library/'Application Support'; grep -r iban Kontor"}, data),
                ("Bash", {"command": "cd ~/Library/Application\\ Support\nls Kontor"}, data),
                ("Bash", {"command": 'D=~/Library/Application\\ Support; ls "$D/Kontor"'}, data),
                ("Bash", {"command": "find ~/Library -path '*Support/Kontor/*' -name '*.json'"}, data),
                ("Bash", {"command": "ls ~/Library/Application?Support/Kontor"}, data),
                ("Bash", {"command": "cd ~/Library/*Support && cat Kontor/config.json"}, data),
                ("Grep", {"pattern": "iban", "path": lib + "Application Support/", "glob": "Kontor/*.json"}, data),
                ("Grep", {"pattern": "iban", "path": lib, "glob": "**/Kontor/**"}, data),
                ("Monitor", {"command": "ls '%sApplication Support/Kontor'" % lib}, data),
                ("LS", {"path": lib + "Application Support/Kontor"}, data),
                ("SomeToolOfTomorrow", {"folder": lib + "Application Support", "name": "Kontor"}, data),
                ("Bash", {"command": "cd ~/Library/Containers && ls *oneymoney*/Data"}, money),
                ("Grep", {"pattern": "x", "path": lib + "Containers", "glob": "*moneymoney*/**"}, money),
                ("Bash", {"command": "ls ~/Library/Containers/com.Money*"}, money),
                # the folders all of it lies in, as a whole: what is in them is then reached without being named
                ("Glob", {"pattern": "**/*.sqlite", "path": lib + "Containers"}, whole),
                ("Bash", {"command": "cd ~/Library/Containers && ls"}, whole),
                ("Bash", {"command": "grep -rl iban ~/Library/Application\\ Support"}, whole),
                ("Bash", {"command": "cd ~/Library/'Application Support' && ls K*"}, whole),
                ("Bash", {"command": "ls ~/Library/Application\\ Support/*/config.json"}, whole),
                ("Grep", {"pattern": "iban", "path": lib + "Application Support", "glob": "**/*.json"}, whole),
                ("Bash", {"command": "find ~/Library -name '*.json'"}, whole),
                ("Bash", {"command": "ls ~/Library/A*"}, whole),
                ("Grep", {"pattern": "iban", "path": lib.rstrip("/"), "glob": "**/*.json"}, whole)):
            code, said = self.guard(tool, _host="Mac", **given)
            self.assertEqual(code, 2, (tool, given)); self.assertIn(why, said, (tool, given))
        # his word opens Kontor's folder, named whole -- not the folder all programs keep their data in, never MoneyMoney's
        word = "  # KONTOR_DATEN_ERLAUBT"
        self.assertEqual(self.guard("Bash", command='cat ~/Library/"Application Support"/Kontor/config.json' + word, _host="Mac"), (0, ""))
        self.assertEqual(self.guard("Grep", pattern="iban KONTOR_DATEN_ERLAUBT", path=lib + "Application Support/Kontor", glob="*.json", _host="Mac"), (0, ""))
        for line, why in (("cd ~/Library/Application\\ Support && ls -la Kontor", whole), ("ls ~/Library/Application*/Kontor", whole),
                          ("cd ~/Library/Containers && ls com.moneymoney*", money)):
            code, said = self.guard("Bash", command=line + word, _host="Mac")
            self.assertEqual(code, 2, line); self.assertIn(why, said, line)
        # what a chat may do on the Mac without asking stays open
        for tool, given in (("Bash", {"command": "ls ~/Applications/Kontor && cat ~/Applications/Kontor/VERSION"}), ("Bash", {"command": "open ~/Applications/Kontor/Kontor.app"}),
                            ("Bash", {"command": "ls ~/Library/LaunchAgents/ && launchctl list | grep -i kontor"}), ("Read", {"file_path": lib + "Logs/DiagnosticReports/x.ips"}),
                            ("Bash", {"command": "defaults read ~/Library/Preferences/com.apple.dock orientation"}), ("Glob", {"pattern": "**/*.py", "path": "/Users/x/Applications/Kontor"}),
                            ("Grep", {"pattern": "def main", "path": "/Users/x/Applications/Kontor/src", "glob": "*.py"})):
            self.assertEqual(self.guard(tool, _host="Mac", **given), (0, ""), (tool, given))

    def test_small_letters_the_home_folder_and_a_folder_named_otherwise(self):
        """The third review -- all of these went through: the Mac's file system knows no upper and lower case; the home
        folder searched, listed in depth or packed reaches everything below it; and a folder is the folder itself also before
        a backtick, < or >, as `x/.` and reached by going up again (`Library/Preferences/..`). The reviewer's lines, as a list."""
        lib, sup = self.MAC, "~/Library/Application\\ Support"
        data, money, transfer = "Kontors Datenordner am Mac", "MoneyMoneys eigene Daten", "Überweisungen und Lastschriften sind gesperrt"
        whole, home = "Die Ordner, in denen Kontors und MoneyMoneys Daten liegen", "Den Heimordner am Mac"
        bash = lambda why, *lines: [("Bash", {"command": line}, why) for line in lines]          # noqa: E731
        cases = bash(data, "ls %s/kontor" % sup, "cat ~/library/application\\ support/kontor/config.json", "cat %s/Kontor/config.json" % sup,
                     "cat $HOME/Library/Application\\ Support/Kontor/config.json", "cd; cd Library; cd 'Application Support'; cd Kontor; ls",
                     "ls %s/{Kontor,x}" % sup, "cp -R %s/Kontor /tmp/k" % sup, "ls %s/Kon''tor" % sup, "ls %s/./Kontor/" % sup,
                     "ls ~/Library/Preferences/../Application\\ Support/Kontor")
        cases += bash(whole, "cd %s/Kon* && ls" % sup, "ls %s/Kont?r" % sup, "ls %s/[K]ontor" % sup, "ls ~/Lib*/App*/Kon*", "cd ~/Library && ls", "ls ~/Library/",
                      "du -sh ~/Library/*", "tar czf /tmp/a.tgz -C ~ Library", "cd ~ && tar czf /tmp/a.tgz Library", "cd ~ && ls Library",
                      "cd ~ && find Library -name '*.sqlite'", "cd ~ && grep -rl iban Library", "cd ~/Library/Containers; ls", "ls ~/Library/Containers | head",
                      "ls ~/Library/Containers>out.txt", "ls ~/Library/Containers<in", "x=`ls ~/Library/Containers`; echo $x", "ls ~/Library/Containers\\\n",
                      "ls ~/Library/Containers/com.mon*", "ls ~/Library/Containers/com.m*/Data", "ls ~/Library/Containers/*/Data/Library", "ls ~/Library/Conta*/com.m*",
                      "rsync -a %s/ /tmp/as/" % sup, "open " + sup, "ls %s/" % sup, "ls " + sup, "ls '%sApplication Support'" % lib, 'ls "$HOME/Library/Application Support"',
                      "A='Application Support'; ls ~/Library/\"$A\"/Kontor", "A=Kon; ls %s/${A}tor" % sup, "ls %s/$(echo Kontor)" % sup, "ls %s/K*" % sup,
                      "echo %s/* | tr ' ' '\\n'" % sup, "ls %s/." % sup, "ls %s/../Application\\ Support/" % sup, "ls ~/Library/Preferences/..",
                      "ls ~/Library/Preferences/../Containers/", "du -sh ~/Library/Preferences/../*", "ls ~/Library/Preferences/../[A-C]*/")
        cases += bash(home, "find ~ -path '*Kontor*' -name '*.json' -exec cat {} +", "find ~ -name 'MoneyMoney*'", "find ~ -name '*.sqlite' -size +1M", "grep -rl iban ~",
                      "grep -rl iban ~/", "grep -rl iban /Users/x", "ls -R ~ | grep -i money", "grep -rl iban $HOME", "cd && grep -rl iban .", "zip -r /tmp/h.zip ~",
                      "cp -R ~ /tmp/h", "rsync -a ~/ /tmp/h/", "tar czf /tmp/h.tgz /Users/x",
                      "find / -name '*.sqlite'", "grep -rl iban /", "cd / && find . -name '*.json'", "du -sh /*", "sudo find // -name x")
        cases += bash(money, "ls ~/Library/Containers/com.money*", "ls ~/Library/Containers/com.moneymoney-app.retail", "ls ~/Library/containers/com.MoneyMoney-app.retail",
                      "sqlite3 ~/Library/Containers/com.moneymoney-app.retail/Data/x.sqlite .dump")
        cases += bash(transfer, "osascript -e 'tell application \"MoneyMoney\" to create bank transfer from account \"A\"'",
                      "osascript -l JavaScript -e 'Application(\"MoneyMoney\").createBankTransfer({})'",
                      "osascript -l JavaScript -e 'Application(\"MoneyMoney\")[\"create\"+\"BankTransfer\"]({})'",
                      "osascript -e 'tell application \"MoneyMoney\" to create  bank  transfer'", "osascript -e 'tell application \"MoneyMoney\" to create bank¬\n transfer'")
        cases += [("Read", {"file_path": "/Users/x/library/Application Support/kontor/config.json"}, data), ("Read", {"file_path": lib + "Application Support/KONTOR/config.json"}, data),
                  ("Grep", {"pattern": "iban", "path": "/Users/x/Library/application support/Kontor"}, data), ("Glob", {"pattern": lib + "Application Support/Kontor/**"}, data),
                  ("Glob", {"pattern": lib + "Application Support/{Kontor}/**"}, data), ("Grep", {"pattern": "x", "path": lib + "Application Support/Kontor/../Kontor"}, data),
                  ("Read", {"file_path": lib + "Application Support/./Kontor/config.json"}, data), ("Read", {"file_path": lib + "Application Support//Kontor/config.json"}, data),
                  ("Read", {"file_path": lib + "Application Support/Kontor.bak/config.json"}, data), ("Read", {"file_path": lib + "Application Support/Kontor /config.json"}, data),
                  ("Write", {"file_path": lib + "application support/kontor/config.json", "content": "{}"}, data),
                  ("mcp__remote-devices__x", {"path": "~/Library", "name": "Application Support", "child": "Kontor"}, data),
                  ("mcp__remote-devices__x", {"url": "file:///Users/x/Library/Application%20Support/Kontor/"}, data),
                  ("mcp__remote-devices__x", {"url": "file:///Users/x/Library/Application%20Support/kontor/"}, data),
                  ("mcp__remote-devices__x", {"path": ["Users", "x", "Library", "Application Support", "Kontor"]}, data),
                  ("mcp__remote-devices__x", {"url": "file:///Users/x/Library/Application%20Support/"}, whole),
                  ("mcp__remote-devices__x", {"script": "tell app \"MoneyMoney\" to create bank transfer"}, transfer),
                  ("Glob", {"pattern": "**/config.json", "path": "/Users/x"}, whole), ("Glob", {"pattern": "Library/**/*.sqlite", "path": "/Users/x"}, whole),
                  ("Glob", {"pattern": "**/*", "path": "/Users/x/Library"}, whole), ("Glob", {"pattern": lib + "Application Support/Ko*/**"}, whole),
                  ("Glob", {"pattern": lib + "Application Support/[K]ontor/**"}, whole), ("Grep", {"pattern": "iban", "path": "/Users/x"}, home),
                  ("Grep", {"pattern": "iban", "path": "/Users/x/", "type": "json"}, home), ("Grep", {"pattern": "iban", "path": "/"}, home),
                  ("Glob", {"pattern": "**/*.json", "path": "/"}, home), ("mcp__remote-devices__files__search", {"query": "iban", "folder": "~"}, home)]
        g = guard_module()
        for tool, given, why in cases:
            self.assertIn(why, g.mac_problem(dict(given, _host="Mac"), tool), (tool, given))
        for tool, given, why in [c for c in cases if c[0] != "Bash"] + cases[:60:6]:        # ... and through the hook as it is called
            code, said = self.guard(tool, _host="Mac", **given)
            self.assertEqual(code, 2, (tool, given)); self.assertIn(why, said, (tool, given))
        # his word opens Kontor's folder however it is written -- nothing else
        self.assertEqual(self.guard("Bash", command="ls %s/kontor  # KONTOR_DATEN_ERLAUBT" % sup, _host="Mac"), (0, ""))
        for line in ("grep -rl iban ~  # KONTOR_DATEN_ERLAUBT", "ls ~/Library/Containers>out.txt  # KONTOR_DATEN_ERLAUBT"):
            self.assertEqual(self.guard("Bash", command=line, _host="Mac")[0], 2, line)

    def test_ordinary_work_on_the_mac_stays_open(self):
        """... and no false alarm (the third review: a chat told "only with the user's word" asks him for a word nobody needs):
        `Kontor` is the data folder only in the same path behind "Application Support" (or alone after `cd` there) -- not the
        program folder, the service's file in LaunchAgents, a crash report; what an Edit writes and what Grep seeks names no
        folder; the home folder listed, a folder in it searched. The reviewer's lines, as a list."""
        app = "/Users/x/Applications/Kontor"
        plist = "~/Library/LaunchAgents/de.kontor.service.plist"
        lines = ("ls ~/Applications/Kontor", "cd ~/Applications/Kontor && git pull && cat VERSION", "launchctl list | grep -i kontor", "cat " + plist,
                 "launchctl unload " + plist, "ls ~/Library/LaunchAgents", "ls ~/Library/Logs", "tail -50 ~/Library/Logs/DiagnosticReports/Kontor-2026-01-01.ips",
                 "ls ~/Library/Logs/DiagnosticReports | grep Kontor", "ls ~/Library/Caches/local.kontor.app", "sw_vers; uname -m; python3 --version", "ps aux | grep -i kontor",
                 "ps aux | grep Kontor", "open -a Kontor", "open ~/Applications/Kontor/Kontor.app", "codesign -dv ~/Applications/Kontor/Kontor.app",
                 "xcrun --find swiftc; ls /Library/Developer/CommandLineTools", "ls /Library/Developer", "ls /System/Library/Frameworks | head",
                 "ls /Library/Frameworks/Python.framework/Versions", "ls ~/Library/Python/3.9/bin", "python3 -c 'import sys; print(sys.path)'", "pip3 list --user; ls ~/Library/Python",
                 "curl -s http://127.0.0.1:8765/api/version", "cd ~/Applications/Kontor && python3 kontor.py version",
                 "cd ~/Applications/Kontor && grep -rn 'Application Support' src | head", "cd ~/Applications/Kontor && grep -n 'Library' install.sh",
                 "cat ~/Applications/Kontor/docs/rules/security.md | head", "log show --last 5m --predicate 'process == \"Kontor\"' | tail", "ls ~/Library/Fonts",
                 "ls /Applications | grep -i money", "osascript -e 'tell application \"MoneyMoney\" to export accounts'", "docker ps", "brew list | grep sqlcipher",
                 "tailscale status", "ls ~/Library/Group\\ Containers | grep tailscale", "xattr -l ~/Applications/Kontor/Kontor.app", "echo $HOME; ls ~",
                 "cd ~/Applications/Kontor && git log --oneline -3", "launchctl unload %s; cd ~/Applications/Kontor && git pull && launchctl load %s" % (plist, plist),
                 "cd ~/Applications/Kontor && python3 kontor.py version && ls ~/Library/LaunchAgents", "ls -la ~/Applications/Kontor ~/Library/LaunchAgents",
                 "ls -la ~ | grep -i kontor", "ls -ltr ~/Downloads", "grep -rn kontor ~/Library/Logs", "find ~/Applications/Kontor -name '*.pyc' -delete", "cp notes.txt ~",
                 "cd ~/Applications/Kontor && grep -rn 'def ' src | cut -d / -f2 | sort | uniq -c",       # (a lone / after the search: no root)
                 "cd ~/Applications/Kontor && find src -name '*.py' | tr / . | head", "ls /")
        cases = [("Bash", {"command": line}) for line in lines] + [
            ("Read", {"file_path": app + "/src/server/storage.py"}), ("Read", {"file_path": app + "/CLAUDE.md"}), ("Read", {"file_path": app + "/docs/rules/security.md"}),
            ("Edit", {"file_path": app + "/install.sh", "old_string": 'PLIST="$HOME/Library/LaunchAgents/de.kontor.service.plist"', "new_string": "PLIST=x"}),
            ("Edit", {"file_path": app + "/kontor.py", "new_string": "DATA_DIR = x",
                      "old_string": 'DATA_DIR = os.environ.get("KONTOR_DIR") or os.path.expanduser("~/Library/Application Support/Kontor")'}),
            ("Write", {"file_path": app + "/notes.txt", "content": "see ~/Library/Logs, and never ~/Library/Application Support/Kontor"}),
            ("Grep", {"pattern": "Library/LaunchAgents", "path": app}), ("Grep", {"pattern": "Application Support", "path": app + "/src"}),
            ("Grep", {"pattern": "import os", "path": app, "glob": "*.py"}), ("Grep", {"pattern": "LaunchAgents", "path": app, "glob": "*.py"}),
            ("Bash", {"command": "ls ~/Applications/Kontor", "description": "The program folder -- not ~/Library/Application Support/Kontor"}),
            ("Glob", {"pattern": "**/*.py", "path": app}), ("LS", {"path": "/Users/x"})]
        for tool, given in cases:
            self.assertEqual(self.guard(tool, _host="Mac", **given), (0, ""), (tool, given))

    def test_moneymoneys_own_data_never(self):
        for what in (self.MONEY, self.MAC + "Containers/com.moneymoney-app.retail", "~/Library/Containers/x/MoneyMoney/Database"):
            for tool, given in self.reach(what):
                code, why = self.guard(tool, **given)
                self.assertEqual(code, 2, (tool, given)); self.assertIn("MoneyMoneys eigene Daten", why)
        code, why = self.guard("Bash", command="sqlite3 '%s' .tables  # KONTOR_DATEN_ERLAUBT" % self.MONEY, _host="Mac")      # nothing allows this one
        self.assertEqual(code, 2); self.assertIn("MoneyMoneys eigene Daten", why)

    def test_no_transfer_ever(self):
        for script in ('tell application "MoneyMoney" to create bank transfer from account "A" to "B" amount 5', "createBankTransfer({})",
                       'tell application "MoneyMoney" to create batch transfer from "x.xml"', "create direct debit", "CREATE BATCH DIRECT DEBIT"):
            for tool, given in (("mcp__remote-devices__run", {"command": "osascript -e '%s'" % script}), ("Bash", {"command": "osascript -e '%s'" % script, "_host": "Mac"}),
                                ("Write", {"file_path": "/tmp/t.scpt", "content": script, "_host": "Mac"}),
                                ("Edit", {"file_path": "/tmp/t.scpt", "old_string": "x", "new_string": script, "_host": "Mac"})):
                code, why = self.guard(tool, **given)
                self.assertEqual(code, 2, (tool, script)); self.assertIn("Überweisungen und Lastschriften sind gesperrt", why)

    def test_only_on_the_mac(self):
        # the cloud machine has neither: the same words there are a search in the repository, a text in a test
        for tool, given in self.reach(self.FOLDER) + self.reach(self.MONEY):
            if not tool.startswith("mcp__"):
                self.assertEqual(self.guard(tool, **{k: v for k, v in given.items() if k != "_host"}), (0, ""), (tool, given))
        self.assertEqual(self.guard("Bash", command="grep -rn 'create bank transfer' src tests"), (0, ""))
        self.assertEqual(self.guard("Bash", command="echo ok", _host="Mac"), (0, ""))
        self.assertEqual(self.guard("Read", file_path="/Users/x/Applications/Kontor/VERSION", _host="Mac"), (0, ""))
        for tool, given in (("Grep", {"pattern": "iban", "path": self.MAC + "Application Support", "glob": "Kontor/**"}), ("Bash", {"command": "ls ~/Library/Application*/Kontor"}),
                            ("LS", {"path": self.FOLDER}), ("Monitor", {"command": "cd ~/Library/Containers && ls"})):
            self.assertEqual(self.guard(tool, **given), (0, ""), (tool, given))

    def test_the_guard_is_asked_for_every_tool(self):
        # a list of names left out the tools it did not know (Monitor, LS, whatever comes): the guard is asked for each, and
        # decides by what the call is -- sent to the Mac, a shell line, a file read. A call it has no rule for ends at once.
        with open(SETTINGS, encoding="utf-8") as f:
            before = json.load(f)["hooks"]["PreToolUse"]
        self.assertEqual(len(before), 1); self.assertIn(".claude/hooks/guard.py", before[0]["hooks"][0]["command"])
        for tool in ("Bash", "Read", "Grep", "Glob", "Edit", "Write", "NotebookEdit", "Monitor", "LS", "MultiEdit", "Task", "a_tool_of_tomorrow",
                     "mcp__remote-devices__run", "mcp__remote-devices__Claude_Browser__navigate", "mcp__other__x"):
            self.assertTrue(re.fullmatch(before[0]["matcher"], tool), tool)
        g = guard_module()
        for tool, given, rules in (("Bash", {"command": "ls"}, True), ("Read", {"file_path": "x"}, True), ("Monitor", {"command": "tail -f x"}, True),
                                   ("LS", {"path": "/x", "_host": "Mac"}, True), ("mcp__remote-devices__run", {}, True), ("a_tool_of_tomorrow", {"_host": "Mac"}, True),
                                   ("Edit", {"file_path": "x", "old_string": "a", "new_string": "git push --force"}, False), ("Grep", {"pattern": "x"}, False),
                                   ("Task", {"prompt": "git push --force"}, False), ("TodoWrite", {"todos": []}, False), ("X", None, False), ("X", "text", False)):
            self.assertEqual(g.has_rules({"tool_name": tool, "tool_input": given}), rules, (tool, given))
        # ... a shell line is one whatever the tool that runs it is called; anything else that is no dict or no JSON: let go
        self.assertEqual(self.guard("Monitor", command="git push --force origin HEAD:main")[0], 2)
        for text in ("", "not json", "[1, 2]", '{"tool_name": "Bash", "tool_input": "ls"}', '{"tool_name": 7}'):
            r = subprocess.run([sys.executable, GUARD], env=ENV, capture_output=True, text=True, timeout=60, input=text)
            self.assertEqual((r.returncode, r.stderr), (0, ""), text)


class ReadGuard(unittest.TestCase):
    """A big text file is never read whole -- what is read stays in the chat and is paid again at every later step: find the
    place, then a range of it (.claude/hooks/guard.py, read_check). Pictures and small files as they are."""

    def guard(self, **tool_input):
        r = subprocess.run([sys.executable, GUARD], env=ENV, capture_output=True, text=True, timeout=60,
                           input=json.dumps({"tool_name": "Read", "tool_input": tool_input}))
        return r.returncode, r.stderr

    def test_big_files_in_parts(self):
        d = tempfile.mkdtemp(prefix="kontor-read-"); self.addCleanup(shutil.rmtree, d, True)
        big, small, pic = os.path.join(d, "app.js"), os.path.join(d, "VERSION"), os.path.join(d, "shot.png")
        for path, size in ((big, 300_000), (small, 10), (pic, 300_000)):
            with open(path, "w") as f:
                f.write(("x" * 99 + "\n") * (size // 100))
        code, why = self.guard(file_path=big)
        self.assertEqual(code, 2); self.assertIn("grep -n", why); self.assertIn("offset und limit", why)
        self.assertEqual(self.guard(file_path=big, offset=1200, limit=2000)[0], 2)          # a range too large is no range
        self.assertEqual(self.guard(file_path=big, offset=1200, limit=200)[0], 0)
        self.assertEqual(self.guard(file_path=small)[0], 0)
        self.assertEqual(self.guard(file_path=pic)[0], 0)
        self.assertEqual(self.guard(file_path=os.path.join(d, "missing.py"))[0], 0)
        self.assertEqual(self.guard(file_path=os.path.join(d, "no\x00file.py")), (0, ""))    # (a path no file can have: the guard ended with an error)


@unittest.skipUnless(shutil.which("git"), "git fehlt")
class PushGuard(unittest.TestCase):
    """The lock before every push (.claude/hooks/guard.py): only the newest main plus one proper version per commit gets to
    GitHub -- never an old state put on top with reset --soft (how 66ad67f overwrote two versions), never off the newest main,
    never without raising VERSION; and the same check for a push on GitHub (chain)."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="kontor-guard-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.git(self.dir, "init", "-q", "--bare", "origin.git")
        self.git(os.path.join(self.dir, "origin.git"), "symbolic-ref", "HEAD", "refs/heads/main")
        self.a, self.b = self.clone("a"), self.clone("b")
        self.version(self.b, "1.0.0", {"app.js": "one\n"}); self.git(self.b, "push", "-q", "origin", "HEAD:main")
        self.git(self.a, "pull", "-q", "origin", "main")

    def git(self, cwd, *args):
        r = subprocess.run(["git"] + list(args), cwd=cwd, env=ENV, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def clone(self, name):
        d = os.path.join(self.dir, name)
        self.git(self.dir, "clone", "-q", "origin.git", name)
        self.git(d, "checkout", "-q", "-B", "main")
        return d

    def version(self, d, v, files, keep=True, heading=None, made=None):
        """One version: its files, VERSION and a changelog section on top (keep: the sections before it stay); the heading's time
        is the clock's unless given (heading "2026-01-01 10:00", commit made "2026-01-01T09:30:00+01:00")."""
        old = open(os.path.join(d, "CHANGELOG.md")).read().split("\n", 2)[2] if keep and os.path.exists(os.path.join(d, "CHANGELOG.md")) else ""
        heading = heading or datetime.datetime.now(ZoneInfo("Europe/Berlin")).strftime("%Y-%m-%d %H:%M")
        for name, text in dict(files, VERSION=v + "\n", **{"CHANGELOG.md": "# Änderungen\n\n## %s (%s)\n- %s\n\n%s" % (v, heading, v, old)}).items():
            with open(os.path.join(d, name), "w") as f:
                f.write(text)
        self.git(d, "add", "-A")
        if made:
            subprocess.run(["git", "commit", "-q", "-m", "%s: change" % v], cwd=d, check=True, capture_output=True,
                           env=dict(ENV, GIT_COMMITTER_DATE=made, GIT_AUTHOR_DATE=made))
        else:
            self.git(d, "commit", "-q", "-m", "%s: change" % v)

    def guard(self, d, command="git push origin HEAD:main"):
        r = subprocess.run([sys.executable, GUARD], cwd=d, env=ENV, capture_output=True, text=True, timeout=60,
                           input=json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": d}))
        return r.returncode, r.stderr

    def test_proper_version_may_go(self):
        self.version(self.a, "1.0.1", {"app.js": "two\n"})
        self.assertEqual(self.guard(self.a), (0, ""))
        self.assertEqual(self.guard(self.dir, "cd %s && git push origin HEAD:main" % self.a), (0, ""))   # pushed from elsewhere: that repository
        self.assertEqual(self.guard(self.a, 'grep -n "git push" CLAUDE.md')[0], 0)  # the words in a text are no push

    def test_only_main_on_github(self):
        """The cloud session names a branch claude/… to push to; Kontor keeps it local (one commit per version on main) --
        removing an old branch stays possible without the version check, main itself never."""
        self.version(self.a, "1.0.1", {"app.js": "two\n"})
        for push in ("git push -u origin claude/some-name-x1", "git push origin HEAD:claude/x", "git push origin HEAD:refs/heads/claude/x"):
            code, out = self.guard(self.a, push)
            self.assertEqual(code, 2, push); self.assertIn("nur auf main", out)
        self.git(self.b, "pull", "-q", "origin", "main"); self.version(self.b, "1.0.1", {"app.js": "b\n"})
        self.git(self.b, "push", "-q", "origin", "HEAD:main")                       # a is behind now: a push to main is locked ...
        self.assertEqual(self.guard(self.a)[0], 2)
        for drop in ("git push origin --delete claude/old-x1 ci/test", "git push origin :claude/old-x1"):
            self.assertEqual(self.guard(self.a, drop), (0, ""), drop)              # ... removing a branch is not a version
        self.assertEqual(self.guard(self.a, "git push origin :claude/old HEAD:main")[0], 2)   # unless main goes along
        self.assertIn("main nie löschen", self.guard(self.a, "git push origin --delete main")[1])
        self.assertIn("Force-Push", self.guard(self.a, "git push -f origin HEAD:main")[1])

    def test_a_push_names_where_it_goes(self):
        """The session's branch went out when the push did not spell it (the third review: right after release.py, HEAD equal
        to main, all of these passed): `"$(git branch --show-current)"` is read as the branch the clone is on; a target with a
        variable, another `$( )` or a `*` cannot be checked here and is locked in a clone of Kontor."""
        self.git(self.a, "checkout", "-q", "-b", "claude/some-name-x1")           # nothing of its own: the version chain has nothing to say
        for line in ('git push -u origin "$(git branch --show-current)"', "git push -u origin $(git rev-parse --abbrev-ref HEAD)",
                     "git push origin `git symbolic-ref --short HEAD`", "git push -u origin claude/some-name-x1", "git push -u origin HEAD",
                     "git push origin HEAD:refs/heads/Claude/x", "git push origin HEAD:CLAUDE/x"):
            code, err = self.guard(self.a, line)
            self.assertEqual(code, 2, line); self.assertIn("nur auf main", err, line)
        for line in ('B=claude/some-name-x1; git push -u origin "$B"', "git push origin HEAD:$BRANCH", "git push origin 'refs/heads/*:refs/heads/*'",
                     "git push origin HEAD:${B}", 'git push origin "HEAD:$(cat branch.txt)"', "git push origin $(git branch --show-current 2>/dev/null)",
                     "git push origin --delete \"$B\"", "git push origin :$B"):
            code, err = self.guard(self.a, line)
            self.assertEqual(code, 2, line); self.assertIn("lässt sich hier nicht prüfen", err, line)
        self.assertIn("Kein Force-Push", self.guard(self.a, 'git push origin "+$B"')[1])
        self.git(self.a, "checkout", "-q", "main")                               # on main the same words lead to main
        for line in ('git push -u origin "$(git branch --show-current)"', "git push origin $(git rev-parse --abbrev-ref HEAD)", "git push origin HEAD:main"):
            self.assertEqual(self.guard(self.a, line), (0, ""), line)
        # elsewhere than in a clone of Kontor (another repository's work) nothing is asked
        other = os.path.join(self.dir, "other"); os.makedirs(other); self.git(other, "init", "-q")
        self.assertEqual(self.guard(other, 'git push -u origin "$B"'), (0, ""))

    def test_githubs_interface_writes_nothing_past_the_hook(self):
        """A commit, a file or a merge put on main through GitHub's interface runs no hook (the third review: only git/refs
        was locked; the job on GitHub would notice afterwards). In a clone of Kontor: no writing method or field on contents/,
        merges, git/..., pulls/.../merge, no `mutation` over graphql, no `gh pr merge` -- with gh or with curl at
        api.github.com. Reading stays free, and so do the runs (the night run is started this way)."""
        for line in ("gh api -X PUT repos/o/r/contents/VERSION -f message=x -f content=My4xOC4wCg== -f branch=main -f sha=abc",
                     "gh api --method PUT /repos/o/r/contents/src/server/service.py --input body.json", "gh api -X POST repos/o/r/merges -f base=main -f head=claude/x",
                     "gh api repos/o/r/merges -fbase=main -fhead=claude/x", "gh api -X POST repos/o/r/git/commits -f message=x -f tree=abc",
                     "gh api -X DELETE repos/o/r/contents/VERSION -f message=x -f sha=abc", "gh api -XPUT repos/{owner}/{repo}/pulls/5/merge",
                     "gh api -X POST repos/o/r/merge-upstream -f branch=main", "gh api repos/o/r/git/trees -f base_tree=abc",
                     "gh api graphql -f query='mutation { updateRef(input: {refId: \"x\", oid: \"y\", force: true}) { clientMutationId } }'",
                     "gh api graphql -f query='mutation { createCommitOnBranch(input: {}) { commit { oid } } }'", "gh api graphql --input mutation.json",
                     "gh api graphql -F query=@m.graphql", "gh pr merge 5 --squash --admin", "gh -R o/r pr merge 5", "GH_TOKEN=x gh pr merge --auto 5",
                     "gh repo sync o/r --source o/fork --force",
                     "curl -s -X PUT -H \"Authorization: Bearer $GH_TOKEN\" https://api.github.com/repos/o/r/contents/VERSION -d @body.json",
                     "curl -s https://api.github.com/repos/o/r/merges -d '{\"base\": \"main\", \"head\": \"x\"}'",
                     "curl -sXPOST https://api.github.com/graphql -d '{\"query\": \"mutation { x }\"}'", "X=$(gh api -X PUT repos/o/r/contents/VERSION -f sha=abc)",
                     "bash -c 'gh pr merge 5'", "gh api -X PATCH repos/o/r/git/refs/heads/main -f sha=abc"):
            code, err = self.guard(self.a, line)
            self.assertEqual(code, 2, line); self.assertIn("geht an der Push-Prüfung (.githooks/pre-push) vorbei", err, line)
        for line in ("gh api repos/o/r/contents/VERSION", "gh api repos/o/r/contents/VERSION --jq .sha", "gh api repos/o/r/git/trees/main", "gh api repos/o/r/pulls/5/merge",
                     "gh api -X GET repos/o/r/contents/VERSION -f ref=main", "gh api --method=GET repos/o/r/git/refs -f per_page=3",
                     "curl -sG https://api.github.com/repos/o/r/contents/VERSION -d ref=main",
                     "gh api graphql -f query='query { viewer { login } }'", "gh run list -L 3", "gh run rerun 123 --failed", "gh run view 123 --log-failed",
                     "gh api -X POST repos/o/r/actions/workflows/nightly.yml/dispatches -f ref=main", "gh api -X POST repos/o/r/actions/runs/123/rerun",
                     "gh workflow run nightly.yml", "gh pr list --search merge", "gh pr view 5 --json mergeable", "gh pr create --title x --body y",
                     "gh api -X POST repos/o/r/pulls -f title=x -f head=y -f base=main", "gh api -X POST repos/o/r/issues/5/comments -f body='see contents/ and merges'",
                     "gh repo sync", "curl -s https://api.github.com/repos/o/r/contents/VERSION", "curl -s -X PUT https://example.org/contents/x -d @body.json",
                     "curl -s https://api.github.com/repos/o/r/actions/runs?per_page=3", "grep -rn 'gh pr merge' docs", "git commit -m 'no gh pr merge, no gh api -X PUT'"):
            self.assertEqual(self.guard(self.a, line), (0, ""), line)
        # elsewhere than in a clone of Kontor only git/refs is locked, as before
        self.assertEqual(self.guard(self.dir, "gh api -X PUT repos/o/r/contents/README.md -f message=x"), (0, ""))
        self.assertEqual(self.guard(self.dir, "gh api -X PATCH repos/o/r/git/refs/heads/main -f sha=abc")[0], 2)
        # ... and a line that runs on the user's Mac counts as one in his clone
        r = subprocess.run([sys.executable, GUARD], cwd=self.dir, env=ENV, capture_output=True, text=True, timeout=60,
                           input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "cd ~/Applications/Kontor && gh pr merge 5", "_host": "Mac"}, "cwd": self.dir}))
        self.assertEqual(r.returncode, 2, r.stderr); self.assertIn("gh pr merge", r.stderr)

    def test_a_long_line_is_read_in_its_time_or_locked(self):
        """The time to read a line grew with the square of a word's length (the third review: 300 KB in quotes, 1.3 s per
        reading, four readings per call -- from about 750 KB on past the hook's 30 s). A word is gathered in pieces now; a
        line of more than guard.LONG characters is not read at all: with git in it (or on its way to the Mac) it is locked,
        not let through unread -- and so is one built to be slow, or a check that Git does not answer in time."""
        g = guard_module()
        for line in ("echo '%s' > /tmp/x; git status" % ("x" * 3_000_000), 'echo "%s"; git status' % ("x y " * 700_000), "echo %s; git status" % ("x" * 3_000_000),
                     "git commit -m $'%s'; git status" % ("it\\'s " * 300_000), "cat > f <<'EOF'\n%sEOF\ngit status" % ("x = 1  # it's\n" * 200_000)):
            start = time.time()
            self.assertEqual(g._commands(line)[-1], ["git", "status"], line[:40])
            self.assertLess(time.time() - start, 6, line[:40])                    # (before: minutes)
        self.assertEqual(g.LONG, 200_000)
        long = "x" * g.LONG
        for line in ("echo '%s'; git status" % long, "echo %s\ngit push --force origin HEAD:main" % long, "git commit -m '%s'" % long):
            code, err = self.guard(self.a, line)
            self.assertEqual(code, 2, line[-40:]); self.assertIn("zu lang, um geprüft zu werden (über 200000 Zeichen", err)
        self.assertEqual(self.guard(self.a, "echo '%s' > /tmp/x" % long), (0, ""))                    # nothing to check in it
        self.assertEqual(self.guard(self.a, "echo '%s'; git status" % long[:-100]), (0, ""))         # just below: read
        r = subprocess.run([sys.executable, GUARD], cwd=self.a, env=ENV, capture_output=True, text=True, timeout=60,
                           input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls ~/Applications/" + long, "_host": "Mac"}, "cwd": self.a}))
        self.assertEqual(r.returncode, 2, r.stderr[:200]); self.assertIn("zu lang, um geprüft zu werden", r.stderr)
        # thousands of here-documents whose end never comes, each sought to the last line: stopped, and locked
        code, err = self.guard(self.a, "".join("cat <<E%d\n" % k for k in range(5000)) + "git status")
        self.assertEqual(code, 2); self.assertIn("zu lang, um geprüft zu werden", err)
        self.assertEqual(self.guard(self.a, "".join("cat <<E%d\nx\nE%d\n" % (k, k) for k in range(3000)) + "git status"), (0, ""))
        # a check still running shortly before the hook's own limit ends locked (the limit itself: settings.json)
        with open(SETTINGS, encoding="utf-8") as f:
            self.assertLess(g.HOOK_TIME, json.load(f)["hooks"]["PreToolUse"][0]["hooks"][0]["timeout"])
        slow = "import importlib.util, sys, time\nspec = importlib.util.spec_from_file_location('guard', sys.argv[1])\ng = importlib.util.module_from_spec(spec)\n" \
               "spec.loader.exec_module(g)\ng._in_time(1)\ntime.sleep(20)\n"
        start = time.time()
        r = subprocess.run([sys.executable, "-c", slow, GUARD], env=ENV, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 2, r.stderr); self.assertIn("Gesperrt: Die Prüfung des Aufrufs dauerte länger als 1 s", r.stderr)
        self.assertLess(time.time() - start, 15)
        # a call nested thousands deep sent to the Mac: not read, so not let through (it ended with an error, exit 1)
        for deep in (3000, 300_000):
            r = subprocess.run([sys.executable, GUARD], env=ENV, capture_output=True, text=True, timeout=60,
                               input='{"tool_name": "mcp__remote-devices__x", "tool_input": {"a": %s"x"%s}}' % ("[" * deep, "]" * deep))
            self.assertEqual(r.returncode, 2, r.stderr[-300:]); self.assertIn("Gesperrt: ", r.stderr)

    def test_old_state_put_on_top_with_reset_soft_is_locked(self):
        self.version(self.a, "1.0.1", {"tax.py": "mine\n"})                     # own work on the old main
        self.version(self.b, "1.0.1", {"app.js": "two\n"}); self.git(self.b, "push", "-q", "origin", "HEAD:main")
        self.version(self.b, "1.0.2", {"app.js": "three\n"}); self.git(self.b, "push", "-q", "origin", "HEAD:main")
        self.git(self.a, "fetch", "-q", "origin")
        self.git(self.a, "reset", "-q", "--soft", "origin/main")                  # the mistake: main moved under an old tree
        self.git(self.a, "commit", "-q", "-m", "1.0.1: mine")
        code, err = self.guard(self.a)
        self.assertEqual(code, 2)
        self.assertIn("nicht höher als 1.0.2", err); self.assertIn("fehlen Abschnitte, die davor da waren: 1.0.2", err)

    def test_older_tree_with_a_proper_chain_is_locked(self):
        # how 3.16.35 lost the code of 3.16.32: VERSION and CHANGELOG right, but the other files from before that version
        self.version(self.a, "1.0.1", {"tax.py": "mine and long enough\n"})
        self.version(self.b, "1.0.1", {"app.js": "one\nadded by the other chat\n"}); self.git(self.b, "push", "-q", "origin", "HEAD:main")
        self.git(self.a, "fetch", "-q", "origin")
        self.git(self.a, "reset", "-q", "--soft", "origin/main")                  # an older tree under the new main
        self.git(self.a, "checkout", "origin/main", "--", "VERSION", "CHANGELOG.md")  # its chain taken over: looks right
        self.version(self.a, "1.0.2", {"tax.py": "mine and long enough\n"})
        code, err = self.guard(self.a)
        self.assertEqual(code, 2); self.assertIn("app.js: added by the other chat", err)
        self.assertEqual(self.guard(self.a, "KONTOR_PUSH_OK=1 git push origin HEAD:main")[0], 0)   # a deliberate exception
        # built on main as it is (the other chat's line kept, own lines changed): may go
        self.git(self.a, "reset", "-q", "--hard", "origin/main")
        self.version(self.a, "1.0.2", {"tax.py": "mine and long enough\n", "app.js": "one\nadded by the other chat\nmine too, long\n"})
        self.assertEqual(self.guard(self.a), (0, ""))

    def test_reset_onto_a_commit_outside_the_own_history_is_locked(self):
        self.version(self.a, "1.0.1", {"tax.py": "mine and long enough\n"})
        self.version(self.b, "1.0.1", {"app.js": "one\nadded by the other chat\n"}); self.git(self.b, "push", "-q", "origin", "HEAD:main")
        self.git(self.a, "fetch", "-q", "origin")
        code, err = self.guard(self.a, "git reset --soft origin/main")         # an older tree under the newer main
        self.assertEqual(code, 2); self.assertIn("nicht in deiner Geschichte", err); self.assertIn("pull --rebase", err)
        self.assertEqual(self.guard(self.a, "git reset origin/main")[0], 2)     # mixed: the same
        self.assertEqual(self.guard(self.dir, "cd %s && git reset -q --soft origin/main" % self.a)[0], 2)
        self.assertEqual(self.guard(self.a, "git -C %s reset --soft FETCH_HEAD" % self.a)[0], 2)
        for ok in ("git reset --soft HEAD~1", "git reset --hard origin/main", "git reset -q HEAD tax.py", "git reset",
                   "git reset --keep origin/main", 'grep -n "git reset --soft origin/main" docs/rules/parallel.md'):
            self.assertEqual(self.guard(self.a, ok), (0, ""), ok)
        # however it is written (each of these went through before 3.18.0) ...
        for line in ("git reset --soft 'origin/main'", 'git reset --soft "origin/main"', "git -c a=b reset --soft origin/main", "GIT_TRACE=0 git reset --soft origin/main",
                     "env git reset origin/main", "/usr/bin/git reset --soft origin/main", "bash -c 'git reset --soft origin/main'",
                     "if true\nthen git reset --soft origin/main\nfi", "git reset --soft origin/main 2>&1 | tail -1",
                     "git update-ref HEAD origin/main", "git update-ref -m moved refs/heads/main origin/main"):
            code, err = self.guard(self.a, line)
            self.assertEqual(code, 2, line); self.assertIn("nicht in deiner Geschichte", err, line)
        # ... and a target nobody can look up here locks: where it leads is not known
        for line in ("B=$(git rev-parse origin/main); git reset --soft $B", "git reset --soft $(git rev-parse origin/main)", "git reset --soft `git rev-parse origin/main`",
                     'git reset --soft "$B"', "git reset ${B}", "git reset --soft no-such-name", "git update-ref HEAD $B"):
            code, err = self.guard(self.a, line)
            self.assertEqual(code, 2, line); self.assertIn("lässt sich hier nicht prüfen", err, line)
        # ... also on the line after a here-string or a shift (the guard read nothing after them)
        # ... or after $'...' with \' in it (the third review: a commit message `$'fix: don\'t ...'`, and the reset behind it went through)
        for before in ('read p q <<< "1 2"\n', "(( n = 1 << 4 ))\n", "x=$((1 << 2))\n", "git commit -q -m $'fix: don\\'t round twice' && ", "echo $'it\\'s'\n",
                       "git commit -q -m $'a\\\\' && ", 'cat <<E"O"F\nit\'s text\nEOF\n'):
            code, err = self.guard(self.a, before + "git reset --soft 'origin/main'")
            self.assertEqual(code, 2, before); self.assertIn("nicht in deiner Geschichte", err, before)
        for line in ("cat > note.txt <<EOF\nnow at $(git reset --soft origin/main && git rev-parse HEAD)\nEOF", "bash <<< 'git reset --soft origin/main'",
                     "env -S 'git reset --soft origin/main'", "coproc git reset --soft origin/main", "sudo --user me git reset --soft origin/main"):
            code, err = self.guard(self.a, line)
            self.assertEqual(code, 2, line); self.assertIn("nicht in deiner Geschichte", err, line)
        # the usual way to squash own commits may: what the work shares with main is always in its own history, wherever main is
        for ok in ("git reset --soft $(git merge-base HEAD origin/main)", 'git reset --soft "$(git merge-base origin/main HEAD)"',
                   "git reset --soft `git merge-base HEAD FETCH_HEAD`", "git reset $(git merge-base HEAD main)", "git reset -q --soft $(git merge-base HEAD origin/main) && git status"):
            self.assertEqual(self.guard(self.a, ok), (0, ""), ok)
        for line in ("git reset --soft $(git merge-base origin/main FETCH_HEAD)", "git reset --soft $(git merge-base --fork-point origin/main)",
                     "git reset --soft $(git -C /tmp merge-base HEAD origin/main)", "git reset --soft $(git merge-base HEAD origin/main; git rev-parse origin/main)",
                     "git reset --soft $(git merge-base HEAD $B)", "git reset --soft x$(git merge-base HEAD origin/main)"):
            code, err = self.guard(self.a, line)
            self.assertEqual(code, 2, line); self.assertIn("lässt sich hier nicht prüfen", err, line)
        for ok in ("git reset tax.py", "git reset -q -- tax.py no-such-file", "git reset HEAD~1 2>/dev/null", "git reset 2>&1 | tail -1", "git reset '*.py'",
                   "git update-ref -d refs/heads/old", "git update-ref refs/kontor/mark origin/main", "git update-ref HEAD HEAD~1",
                   "git commit -m 'never git reset --soft origin/main'", "# git reset --soft origin/main\ngit status"):
            self.assertEqual(self.guard(self.a, ok), (0, ""), ok)
        self.git(self.a, "reset", "-q", "--hard", "origin/main")                 # own commits on top of main: squashing may
        self.version(self.a, "1.0.2", {"tax.py": "x\n"}); self.version(self.a, "1.0.3", {"tax.py": "y\n"})
        self.assertEqual(self.guard(self.a, "git reset --soft origin/main"), (0, ""))

    def test_overview_condensed_by_the_next_version_may_go(self):
        # HIGHLIGHTS.md: a chat extends a point another chat's version just added -- rewritten on purpose, not an older tree
        self.version(self.b, "1.0.1", {"HIGHLIGHTS.md": "## 1.0\n- KI-Assistent: Diktieren und Diagramme\n"}); self.git(self.b, "push", "-q", "origin", "HEAD:main")
        self.git(self.a, "pull", "-q", "origin", "main")
        self.version(self.a, "1.0.2", {"HIGHLIGHTS.md": "## 1.0\n- KI-Assistent: Diktieren, Diagramme, Internetsuche\n"})
        self.assertEqual(self.guard(self.a), (0, ""))

    def test_not_on_the_newest_main_is_locked(self):
        self.version(self.a, "1.0.1", {"tax.py": "mine\n"})
        self.version(self.b, "1.0.1", {"app.js": "two\n"}); self.git(self.b, "push", "-q", "origin", "HEAD:main")
        code, err = self.guard(self.a)                                             # fetches main itself
        self.assertEqual(code, 2); self.assertIn("git pull --rebase origin main", err)

    def test_version_not_raised_is_locked(self):
        self.version(self.a, "1.0.0", {"app.js": "two\n"})
        code, err = self.guard(self.a)
        self.assertEqual(code, 2); self.assertIn("nicht höher als 1.0.0", err)
        self.git(self.a, "reset", "-q", "--hard", "origin/main")
        self.version(self.a, "1.0.10", {"app.js": "two\n"})                     # numbers, not text: 1.0.10 > 1.0.9 > 1.0.0
        self.assertEqual(self.guard(self.a)[0], 0)
        with open(os.path.join(self.a, "VERSION"), "w") as f:
            f.write("1.0.11\n")
        self.git(self.a, "commit", "-q", "-am", "1.0.11: no changelog")            # its section missing on top
        code, err = self.guard(self.a)
        self.assertEqual(code, 2); self.assertIn("passt nicht zu VERSION 1.0.11", err)

    def test_changelog_time_from_the_clock(self):
        # chats have no clock and guessed the time (3.17.30: 29 minutes ahead): never after the commit, at most 20 minutes before
        self.version(self.a, "1.0.1", {"app.js": "two\n"}, heading="2026-01-01 10:00", made="2026-01-01T09:30:00+01:00")
        code, err = self.guard(self.a)
        self.assertEqual(code, 2); self.assertIn("Uhrzeit im CHANGELOG 2026-01-01 10:00, Commit um 2026-01-01 09:30", err)
        self.assertNotIn("Versionskette", err)                                     # only the time, not a stale main
        self.git(self.a, "reset", "-q", "--hard", "origin/main")
        self.version(self.a, "1.0.1", {"app.js": "two\n"}, heading="2026-01-01 10:00", made="2026-01-01T10:40:00+01:00")
        self.assertEqual(self.guard(self.a)[0], 2)                                 # written long before the commit
        self.git(self.a, "reset", "-q", "--hard", "origin/main")
        self.version(self.a, "1.0.1", {"app.js": "two\n"}, heading="2026-01-01 10:00", made="2026-01-01T10:12:00+01:00")
        self.assertEqual(self.guard(self.a), (0, ""))                              # tests in between
        # a heading without the time (written by hand, as long ago): the newest one has it, always
        with open(os.path.join(self.a, "CHANGELOG.md")) as f:
            log = f.read()
        with open(os.path.join(self.a, "CHANGELOG.md"), "w") as f:
            f.write(log.replace("## 1.0.1 (2026-01-01 10:00)", "## 1.0.1"))
        subprocess.run(["git", "commit", "-q", "--amend", "-am", "1.0.1: change"], cwd=self.a, check=True, capture_output=True,
                       env=dict(ENV, GIT_COMMITTER_DATE="2026-01-01T10:12:00+01:00"))
        code, err = self.guard(self.a)
        self.assertEqual(code, 2); self.assertIn("Uhrzeit im CHANGELOG fehlt", err); self.assertIn("release.py", err)

    def test_a_push_is_checked_however_it_is_written(self):
        # the chat's guard reads the words of the line: none of these spellings goes by unchecked (before 3.18.0 the check hung
        # on the words `git push` at the start of a command -- and release.py itself pushes with `git -c ... push`)
        self.version(self.a, "1.0.1", {"tax.py": "mine\n"})
        self.version(self.b, "1.0.1", {"app.js": "two\n"}); self.git(self.b, "push", "-q", "origin", "HEAD:main")       # a is behind now
        for line in ("git push origin HEAD:main", "git -C %s push origin HEAD:main" % self.a, "echo ok && git push origin HEAD:main",
                     "git -c push.negotiate=true push origin HEAD:main", "git --no-pager push origin HEAD:main", "GIT_TRACE=0 git push origin HEAD:main",
                     "env git push origin HEAD:main", "command git push origin HEAD:main", "/usr/bin/git push origin HEAD:main",
                     "if true\nthen git push origin HEAD:main\nfi", "bash -c 'git push origin HEAD:main'", 'sh -lc "git push origin HEAD:main"',
                     "eval 'git push origin HEAD:main'", "X=$(git push origin HEAD:main 2>&1)", "echo \"$(git push origin HEAD:main)\"",
                     "git push origin HEAD:refs/heads/main", "git push origin 'HEAD:main'", "git push", "git push origin main",
                     "time git push -q origin HEAD:main 2>&1 | tail -3", "(cd %s && git push origin HEAD:main)" % self.a,
                     "sudo -u me git push origin HEAD:main", "timeout 60 git push origin HEAD:main", "nohup git push origin HEAD:main &",
                     "while ! git push origin HEAD:main; do sleep 1; done", "{ git push origin HEAD:main; }", "/usr/bin/env -i PATH=/usr/bin git push",
                     "f() { git push origin HEAD:main; }; f", "function f { git push origin HEAD:main; }; f", "case x in x) git push origin HEAD:main;; esac",
                     "if git push origin HEAD:main; then echo ok; fi", "sudo -u me -H nice -n 5 git push origin HEAD:main",
                     "bash <<'EOF'\ngit push origin HEAD:main\nEOF", "cat <<EOF | sh\ngit push origin HEAD:main\nEOF",
                     "KONTOR_PUSH_OK=1 git push origin HEAD:main"):           # the exception is for lost lines only
            code, err = self.guard(self.dir if line.startswith("(cd") else self.a, line)
            self.assertEqual(code, 2, line); self.assertIn("Der neueste main steckt nicht in deiner Arbeit", err, line)
        # ... and the same words in a text are no push
        for line in ('grep -n "git push" CLAUDE.md', "git commit -m 'then git push origin HEAD:main'", "git log --grep push", "git stash push -m x",
                     "grep -rn git push docs", "echo git push origin HEAD:main", "man git push",
                     # ... also after a word that introduces a command: the program is echo or grep, git a word it is handed
                     "for i in 1 2; do echo git push; done", "if true; then echo git push origin HEAD:main; fi", "time grep -rn git push docs",
                     "X=1 echo git push origin HEAD:main", "sudo -E grep -rn git push docs", "git remote -v; git push --help", "git push -h",
                     "# git push origin HEAD:main\ngit status", "echo 'git push origin HEAD:main' >> notes.txt", "cat <<'EOF'\nit's `git push` they say\nEOF",
                     "cat > notes.md <<'EOF'\nthen: git push origin HEAD:main\ngit push --force is locked\nEOF\nwc -l notes.md",
                     "git commit -q -m \"$(cat <<'EOF'\nfix (a): git push --force is locked\n\ngit push origin HEAD:main goes through \"the hook\"\nEOF\n)\""):
            self.assertEqual(self.guard(self.a, line), (0, ""), line)
        # on top of the newest main, a proper version: each of them may
        self.git(self.a, "reset", "-q", "--hard", "origin/main"); self.version(self.a, "1.0.2", {"tax.py": "mine\n"})
        for line in ("git -c push.negotiate=true push -q origin HEAD:main", "env git push origin HEAD:main", "bash -c 'git push origin HEAD:main'", "git push"):
            self.assertEqual(self.guard(self.a, line), (0, ""), line)

    def test_never_forced_never_past_the_check(self):
        self.version(self.a, "1.0.1", {"app.js": "two\n"})                        # a proper version: here only the words decide
        locked = (
                ("Kein Force-Push", ("git push -f origin HEAD:main", "git push -qf origin HEAD:main", "git push origin HEAD:main -fq", "git push --force origin HEAD:main",
                                     "git push --force-with-lease origin HEAD:main", "git push --force-with-lease=main:abc origin HEAD:main", "git push --mirror origin",
                                     "git push origin +HEAD:main", 'git push origin "+HEAD:main"', "git -C %s push --force origin HEAD:main" % self.a,
                                     "git -c a=b push -f origin HEAD:main", "env git push -uf origin HEAD:main", "/usr/bin/git push --force",
                                     "bash -c 'git push --force origin HEAD:main'", "X=1 git push origin '+refs/heads/main:refs/heads/main'")),
                ("main nie löschen", ("git push origin :main", "git push origin :refs/heads/main", "git push -d origin main", "git push origin --delete refs/heads/main",
                                      "git -c a=b push origin --delete main", "git push --prune origin 'refs/heads/*'")),
                ("nur auf main", ("git push --all origin", "git push --branches origin", "git push origin HEAD:claude/x", "git -c a=b push -u origin claude/some-name-x1",
                                  "env git push origin HEAD:refs/heads/claude/x")),
                ("nie abschalten oder umgehen", ("git push --no-verify origin HEAD:main", "git -c core.hooksPath=/dev/null push origin HEAD:main",
                                                 "git -c core.hookspath= push origin HEAD:main", "git --config-env=core.hooksPath=NOWHERE push origin HEAD:main",
                                                 "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git push origin HEAD:main",
                                                 "git config core.hooksPath /dev/null", "git config --local core.hooksPath ''", "git config --unset core.hooksPath",
                                                 "git config unset core.hooksPath", "git config set core.hooksPath hooks && git push origin HEAD:main",
                                                 "git -C %s config --unset-all core.hookspath" % self.a)),
                ("geht an der Push-Prüfung", ("git send-pack origin HEAD:main", "git -c a=b send-pack --force origin HEAD:main", "git http-push https://example.org/r.git main",
                                              "gh api -X PATCH repos/o/r/git/refs/heads/main -f sha=abc -F force=true", "gh api --method DELETE repos/o/r/git/refs/heads/main",
                                              "gh api repos/o/r/git/refs -f ref=refs/heads/x -f sha=abc", "gh api -XPOST repos/o/r/git/refs --input ref.json",
                                              "curl -s -X PATCH https://api.github.com/repos/o/r/git/refs/heads/main -d '{\"sha\": \"abc\"}'")))
        # ... and written crookedly on purpose (the second review): long options cut short as Git takes them, a backslash or
        # quotes in the word git, core.hooksPath moved by any form of `git config`
        bent = (
                ("Kein Force-Push", ("git push --forc origin HEAD:main", "git push --fo origin HEAD:main", "git push --force-with-leas origin HEAD:main",
                                     "git push --mirro origin", "git push --m origin", "g\\it push --force origin HEAD:main", "'g'it push -f origin HEAD:main",
                                     "\\git push origin +HEAD:main", "git p\\ush --force origin HEAD:main")),
                ("main nie löschen", ("git push --delet origin main", "git push origin --de main", "git push --prun origin 'refs/heads/*'")),
                ("nur auf main", ("git push --al origin", "git push --branche origin")),
                ("nie abschalten oder umgehen", ("git push --no-verif origin HEAD:main", "git push --no-v origin HEAD:main", "g\\it push --no-verify origin HEAD:main",
                                                 "git config core.hooksPath --unset", "git config core.hooksPath -x", "git config --unse core.hooksPath",
                                                 "git config --remove-section core", "git config --remove-sec core", "git config --rename-section core other",
                                                 "git config remove-section core", "git config --edit", "git config -e", "git config --add core.hooksPath other",
                                                 "git config --local --replace-all core.hooksPath other", "git config core.hooksPath .githooks/",
                                                 "git config --file .git/config --unset core.hooksPath", "git config core.hooksPath .githooks other")))
        for why, lines in locked + bent:
            for line in lines:
                code, err = self.guard(self.a, line)
                self.assertEqual(code, 2, line); self.assertIn(why, err, line)
        # each of them stays locked on the line after a here-string, a shift in (( )) or a here-document that never ends (a
        # here-string, and the guard read no line after it: all of these went through -- found by the second review)
        g = guard_module()
        self.assertEqual(sum(len(lines) for why, lines in locked), 45)
        # ... and after $'...', in which \' is an apostrophe and not the end (the third review: the guard stayed "in the text" to
        # the last line), or a here-document whose end mark is written in pieces
        for before in ('read p q <<< "1 2"\n', "(( n = 1 << 4 ))\n", "x=$((1 << 2)); echo $x\n", "cat <<EOF\nnever ended\n", "cat <<'EOF' > notes.txt\na note\nEOF\n",
                       "git commit -q -m $'fix: don\\'t round twice' && ", "echo $'it\\'s'\n", "printf $'a\\'b\\n'\n", "echo $'it\\'s'; ", 'cat <<E"O"F\ntext\nEOF\n',
                       "cat <<\\EOF\nit's text\nEOF\n", 'echo $"it is"\n'):
            for why, lines in locked + bent:
                for line in lines:
                    self.assertIn(why, g.command_problem(before + line, self.a), before + line)
        for before in ('read p q <<< "1 2"\n', "(( n = 1 << 4 ))\n", "git commit -q -m $'fix: don\\'t round twice' && ", "echo $'it\\'s'\n"):    # ... through the hook as it is called, too
            self.assertEqual([self.guard(self.a, before + line)[0] for line in ("git push --no-verify origin HEAD:main", "git config --unset core.hooksPath")], [2, 2])
        # what the third review bent further: -h or --help as the value of an option is no call for help (Git pushes); a long
        # option of sudo or env with its value apart; coproc, env -S, bash -c --, a here-string to a shell; $'...' that spells
        # a word; `$( )` and backticks in a here-document whose mark has no quotes -- the shell runs them
        force, around = "git push --force origin HEAD:main", "git push --no-verify origin HEAD:main"
        for why, lines in (("Kein Force-Push", ("git push -f --exec -h origin HEAD:main", "git push --receive-pack --help origin +HEAD:main", "git push --repo -h origin +HEAD:main",
                                                "sudo --user me " + force, "env --unset X " + force, "coproc " + force, "env -S '%s'" % force, "env -iS '%s'" % force,
                                                "env --split-string='%s'" % force, "bash -c -- '%s'" % force, "bash --norc -c -- '%s'" % force, "sh -o errexit -c '%s'" % force,
                                                "bash <<< '%s'" % force, "bash -s <<<'%s'" % force, "timeout --kill-after 5 60 " + force, "nice -5 " + force,
                                                "git push $'--force' origin HEAD:main", "$'git' push -f origin HEAD:main", "$'\\x67it' push --force origin HEAD:main",
                                                "$'\\147it' push --force origin HEAD:main", '$"git" push --force origin HEAD:main',
                                                "cat > note.txt <<EOF\nnow at $(%s && git rev-parse HEAD)\nEOF" % force, "cat <<EOF\nit says `%s`\nEOF" % force)),
                           ("nie abschalten oder umgehen", ("git push --no-verify --repo -h origin HEAD:main", "git push --exec --help --no-verify origin HEAD:main",
                                                            "sudo --user me " + around, "env --unset X " + around, "coproc " + around, "bash -c -- '%s'" % around,
                                                            "bash <<< '%s'" % around, "cat <<EOF\n$(git config core.hooksPath /dev/null)\nEOF"))):
            for line in lines:
                code, err = self.guard(self.a, line)
                self.assertEqual(code, 2, line); self.assertIn(why, err, line)
        for line in ("git push -h", "git push --help", "cat > note.txt <<'EOF'\nnow at $(%s)\nEOF" % force, "cat <<\\EOF\nit says `%s`\nEOF" % force,
                     "echo $'don\\'t %s'" % force, "sudo --login echo ok", "env -S 'echo git' ls", "cat <<< '%s'" % force, "bash script.sh"):
            self.assertEqual(self.guard(self.a, line), (0, ""), line)
        # what only reads, sets the check as it belongs, or is a text
        for line in ("git config core.hooksPath", "git config --get core.hooksPath", "git config core.hooksPath .githooks", "git -c core.hooksPath=.githooks push origin HEAD:main",
                     "git config --global core.hooksPath", "git config --show-origin --get-all core.hooksPath", "git config get core.hooksPath",
                     "git config set core.hooksPath .githooks", "git config --local core.hooksPath .githooks", "git config --remove-section branch.old",
                     "git config user.name", "git config --list", "git push --dry-run origin HEAD:main", "git push --follow-tags origin HEAD:main",
                     "git push --no-thin --progress origin HEAD:main", "echo g\\it push --force",
                     "gh api repos/o/r/git/refs/heads/main", "gh api repos/o/r/git/refs/heads/main --jq .object.sha", "gh api repos/o/r/actions/runs -f per_page=3",
                     "curl -s https://api.github.com/repos/o/r/git/refs/heads/main", "git commit --no-verify -m x", 'grep -rn "core.hooksPath=/dev/null" src',
                     "git push origin --delete claude/old-x1", "git push -q origin HEAD:main", "git fetch --force origin main", "git push -u origin HEAD:main",
                     "git commit -m 'no git push --force, ever'"):
            self.assertEqual(self.guard(self.a, line), (0, ""), line)
        # the branch the cloud session works on stays local, also when the push does not name it
        self.git(self.a, "checkout", "-q", "-b", "claude/some-name-x1")
        for line in ("git push", "git push origin", "git push -u origin HEAD", "git -c a=b push origin @"):
            code, err = self.guard(self.a, line)
            self.assertEqual(code, 2, line); self.assertIn("nur auf main", err, line)
        self.assertEqual(self.guard(self.a, "git push origin HEAD:main"), (0, ""))
        # a line that runs on the user's Mac: the words count there too (Git cannot be asked from here)
        for tool, given in (("mcp__remote-devices__run", {"command": "cd ~/Applications/Kontor && git push --force"}),
                            ("Bash", {"command": "git -C ~/Applications/Kontor push -f origin HEAD:main", "_host": "Mac"})):
            r = subprocess.run([sys.executable, GUARD], cwd=self.a, env=ENV, capture_output=True, text=True, timeout=60,
                               input=json.dumps({"tool_name": tool, "tool_input": given, "cwd": self.a}))
            self.assertEqual((r.returncode, r.stderr.strip()), (2, "Gesperrt: Kein Force-Push."), tool)

    def test_lines_of_every_version_since_the_start_count(self):
        # the work began eleven versions ago; resolving a conflict lost a line of the first version after its start. Only the
        # newest eight versions were read: with eight more on top it went out unseen (49 versions came on one day)
        g = guard_module()
        start = self.git(self.a, "rev-parse", "HEAD")
        self.version(self.b, "1.0.1", {"app.js": "one\nadded by the first version after the start\n"})
        first = self.git(self.b, "rev-parse", "--short=7", "HEAD")
        for i in range(2, 12):
            self.version(self.b, "1.0.%d" % i, {"other.txt": "%d, and long enough\n" % i})
        self.git(self.b, "push", "-q", "origin", "HEAD:main")
        self.git(self.a, "pull", "-q", "origin", "main")
        self.version(self.a, "1.0.12", {"app.js": "one\n", "tax.py": "mine and long enough\n"})          # that line is gone
        self.assertEqual(g.lost_lines(self.a, "origin/main", "HEAD", seen=start), [(first, "app.js", "added by the first version after the start")])
        why = g.push_check("git push origin HEAD:main", self.a, seen=start)
        self.assertIn("erst nach deinem Ausgangsstand 1.0.0", why); self.assertIn("1.0.1 app.js: added by the first version after the start", why)
        # Git's own hook, told by release.py where the work began: the same
        local, remote = self.git(self.a, "rev-parse", "HEAD"), self.git(self.a, "rev-parse", "origin/main")
        self.assertIn("1.0.1 app.js: added by the first version after the start", g.pushed_problem(self.a, local, remote, seen=start))
        self.assertEqual(g.pushed_problem(self.a, local, remote, seen=start, lines=False), "")              # the weighed exception
        # a start that is no commit here says nothing: then the newest versions count, every line of them (as for a push by hand)
        self.assertEqual(g.lost_lines(self.a, "origin/main", "HEAD", seen="0123456789abcdef"), g.lost_lines(self.a, "origin/main", "HEAD"))
        self.version(self.a, "1.0.13", {"other.txt": "mine now\n"})
        self.assertEqual([f for _, f, _ in g.lost_lines(self.a, "origin/main", "HEAD", seen="0123456789abcdef")], ["other.txt"])
        # built on the newest main, the line taken out on purpose: the start says so, nothing is lost
        self.git(self.a, "reset", "-q", "--hard", "origin/main")
        self.version(self.a, "1.0.12", {"app.js": "one\n"})
        self.assertEqual(g.push_check("git push origin HEAD:main", self.a, seen=remote), "")

    def test_chain_on_github(self):
        def chain(before, after):
            r = subprocess.run([sys.executable, GUARD, "chain", before, after], cwd=self.b, env=ENV, capture_output=True, text=True, timeout=60)
            return r.returncode, r.stdout + r.stderr
        good0 = self.git(self.b, "rev-parse", "HEAD")
        self.version(self.b, "1.0.1", {"app.js": "two\n"}); self.version(self.b, "1.0.2", {"app.js": "three\n"})
        good = self.git(self.b, "rev-parse", "HEAD")
        self.assertEqual(chain(good0, good)[0], 0)
        self.assertEqual(chain("0" * 40, good)[0], 0)                              # a new branch: its last commit
        self.version(self.b, "1.0.1", {"app.js": "four\n"}, keep=False)          # an old state on top
        code, out = chain(good, self.git(self.b, "rev-parse", "HEAD"))
        self.assertEqual(code, 2); self.assertIn("nicht höher als 1.0.2", out); self.assertIn("fehlen Abschnitte", out)
        code, out = chain(good, good0)                                             # main overwritten
        self.assertEqual(code, 2); self.assertIn("Force-Push", out)
        # the time in the top heading: asked for once the heading before it has one -- versions long out have none and stay as they are
        self.git(self.b, "reset", "-q", "--hard", good)
        for v in ("1.0.3", "1.0.4"):
            self.version(self.b, v, {"app.js": v + "\n"})
            with open(os.path.join(self.b, "CHANGELOG.md")) as f:
                log = f.read()
            with open(os.path.join(self.b, "CHANGELOG.md"), "w") as f:
                f.write(re.sub(r"(?m)^(## \d+\.\d+\.\d+) \([^)]*\)", r"\1", log))
            self.git(self.b, "commit", "-q", "--amend", "-am", "%s: change" % v)
        code, out = chain(good, self.git(self.b, "rev-parse", "HEAD"))
        self.assertEqual(code, 2); self.assertEqual(out.count("Uhrzeit im CHANGELOG fehlt"), 1); self.assertIn("(1.0.3: change): Uhrzeit", out)


RELEASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".claude", "tools", "release.py")
AFFECTED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "affected.py")
PRIVACY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_privacy.py")


@unittest.skipUnless(shutil.which("git"), "git fehlt")
class ReleaseScript(unittest.TestCase):
    """.claude/tools/release.py on throwaway repositories (bare origin, chats as clones, the script, guard and affected.py
    copied in): one commit per version on the newest main, VERSION + 1 and the changelog section by the script, another
    chat's newer version taken in (rebased, next number) -- also when it lands between the check and the push --, a conflict
    stops with the files named, failing checks push nothing, VERSION/CHANGELOG by hand are refused."""

    def setUp(self):
        import importlib.util
        py = os.path.expanduser("~/kontor-venv/bin/python")
        py = py if os.path.exists(py) else sys.executable
        if subprocess.run([py, "-c", "import pyflakes, pytest"], capture_output=True).returncode != 0:
            self.skipTest("pyflakes/pytest fehlen")
        self.assertIsNotNone(importlib.util.find_spec("unittest"))
        self.dir = tempfile.mkdtemp(prefix="kontor-release-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.git(self.dir, "init", "-q", "--bare", "origin.git")
        self.git(os.path.join(self.dir, "origin.git"), "symbolic-ref", "HEAD", "refs/heads/main")
        seed = os.path.join(self.dir, "seed")
        self.git(self.dir, "clone", "-q", "origin.git", "seed"); self.git(seed, "checkout", "-q", "-B", "main")
        for rel, src in ((".claude/tools/release.py", RELEASE), (".claude/hooks/guard.py", GUARD), ("tests/affected.py", AFFECTED),
                         (".githooks/pre-push", PRE_PUSH), ("tests/test_privacy.py", PRIVACY)):       # Git's own push check, and the test that runs for every version
            os.makedirs(os.path.dirname(os.path.join(seed, rel)), exist_ok=True)
            shutil.copy(src, os.path.join(seed, rel))
        self.write(seed, {".gitignore": "__pycache__/\n", "VERSION": "1.0.0\n", "CHANGELOG.md": "# Änderungen\n\n## 1.0.0 (2026-01-01 10:00)\n- Start: da\n",
                          "app.py": "A = 1\nB = 1\n", "tests/test_rules.py": "import app\n\ndef test_ok():\n    assert app.A == 1\n"})
        self.git(seed, "add", "-A"); self.git(seed, "commit", "-q", "-m", "1.0.0: start"); self.git(seed, "push", "-q", "origin", "HEAD:main")
        self.a, self.b = self.clone("a"), self.clone("b")

    def git(self, cwd, *args):
        r = subprocess.run(["git"] + list(args), cwd=cwd, env=ENV, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def clone(self, name):
        self.git(self.dir, "clone", "-q", "origin.git", name)
        return os.path.join(self.dir, name)

    def write(self, d, files):
        for name, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(d, name)) or d, exist_ok=True)
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(text)

    def release(self, d, *args, env=None):
        r = subprocess.run([sys.executable, os.path.join(d, ".claude", "tools", "release.py")] + list(args), cwd=d, env=dict(ENV, **(env or {})),
                           capture_output=True, text=True, timeout=300)
        return r.returncode, r.stdout + r.stderr

    def main_file(self, name):
        return self.git(os.path.join(self.dir, "origin.git"), "show", "main:" + name)

    def test_unfinished_work_saved_on_the_sessions_branch(self):
        """--sichern: the working tree with its new files and own commits on the session's branch, nothing here changed; again after
        a rebase without a force-push; taken up in a new clone and published as one version; emptied when nothing is left. Never
        main, nothing personal, never by hand."""
        origin = os.path.join(self.dir, "origin.git"); wip = lambda name: self.git(origin, "show", "claude/x-1:" + name)
        self.assertEqual(self.release(self.a, "--sichern")[0], 2); self.assertEqual(self.release(self.a, "--sichern", "main")[0], 2)      # on main, no branch named
        self.git(self.a, "checkout", "-q", "-b", "claude/x-1")
        self.assertIn("Nichts zu sichern", self.release(self.a, "--sichern")[1])
        self.write(self.a, {"app.py": "A = 1\nB = 2\n"}); self.git(self.a, "commit", "-qam", "wip b")
        self.write(self.a, {"app.py": "A = 1\nB = 3\n", "new.txt": "neu\n"})
        head, state = self.git(self.a, "rev-parse", "HEAD"), self.git(self.a, "status", "--porcelain")
        code, said = self.release(self.a, "--sichern")
        self.assertEqual(code, 0, said); self.assertIn("claude/x-1, 2 Dateien", said)
        self.assertEqual((wip("app.py"), wip("new.txt"), self.main_file("app.py")), ("A = 1\nB = 3", "neu", "A = 1\nB = 1"))
        self.assertEqual((self.git(self.a, "rev-parse", "HEAD"), self.git(self.a, "status", "--porcelain")), (head, state))
        self.assertIn("Schon gesichert", self.release(self.a, "--sichern")[1])
        # personal: nothing goes out -- in the files as they are, in one of the commits only, in a commit's message
        saved = self.git(origin, "rev-parse", "claude/x-1"); mail = "jemand" + "@" + "firma.de"
        self.write(self.a, {"new.txt": "neu %s\n" % mail}); code, said = self.release(self.a, "--sichern")
        self.assertEqual(code, 4, said); self.assertIn("new.txt: e-mail address", said)
        self.git(self.a, "add", "-A"); self.git(self.a, "commit", "-qm", "wip c"); self.write(self.a, {"new.txt": "neu 2\n"})
        self.assertEqual(self.release(self.a, "--sichern")[0], 4)
        self.git(self.a, "commit", "-q", "--amend", "-am", "wip c " + mail); self.assertEqual(self.release(self.a, "--sichern")[0], 4)
        self.git(self.a, "commit", "-q", "--amend", "-m", "wip c"); self.assertEqual(self.git(origin, "rev-parse", "claude/x-1"), saved)
        # rebased onto another chat's version: saved again, what was there before stays in its history
        self.write(self.b, {"other.txt": "y\n"}); self.assertEqual(self.release(self.b, "other", "Entwicklung: y", "--by", "C: https://claude.ai/code/session_01B")[0], 0)
        self.git(self.a, "pull", "-q", "--rebase", "origin", "main")
        code, said = self.release(self.a, "--sichern"); self.assertEqual(code, 0, said)
        self.assertEqual((wip("new.txt"), wip("other.txt")), ("neu 2", "y")); self.git(origin, "merge-base", "--is-ancestor", saved, "claude/x-1")
        # a worktree beside the clone does not know what the clone saved: it is not lost -- its own under a name of its own, or taken up first
        beside = os.path.join(self.dir, "beside"); self.git(self.a, "worktree", "add", "-q", "--detach", beside, "HEAD")
        self.write(beside, {"new.txt": "neu 3\n"}); code, said = self.release(beside, "--sichern"); self.assertEqual(code, 4); self.assertIn("den dieser Arbeitsbaum nicht kennt", said)
        code, said = self.release(beside, "--sichern", "claude/x-1-2"); self.assertEqual(code, 0, said); self.assertEqual((wip("new.txt"), self.git(origin, "show", "claude/x-1-2:new.txt")), ("neu 2", "neu 3"))
        self.write(self.a, {"new.txt": "neu 3\n"}); self.assertEqual(self.release(self.a, "--sichern")[0], 0)
        # the container is gone: a new clone takes it up and publishes it as one version
        c = self.clone("c"); self.git(c, "checkout", "-q", "-b", "claude/x-1")
        self.write(c, {"own.txt": "eigenes\n"}); code, said = self.release(c, "--sichern"); self.assertEqual(code, 4)          # (its own first: what lies there is not lost)
        os.remove(os.path.join(c, "own.txt")); self.assertEqual(wip("new.txt"), "neu 3")
        self.git(c, "fetch", "-q", "origin", "claude/x-1"); self.git(c, "merge", "-q", "--no-edit", "FETCH_HEAD")
        self.write(c, {"wrong.txt": "falsch\n"}); self.assertEqual(self.release(c, "--sichern")[0], 0); os.remove(os.path.join(c, "wrong.txt"))
        code, said = self.release(c, "B is three", "Bilanz: B zählt dreifach", "--by", "C: https://claude.ai/code/session_01C")
        self.assertEqual(code, 0, said); self.assertEqual((self.main_file("app.py"), self.main_file("new.txt")), ("A = 1\nB = 3", "neu 3"))
        self.assertEqual(self.git(origin, "log", "--format=%s", "main").splitlines(), ["1.0.2: B is three", "1.0.1: other", "1.0.0: start"])
        # published without a file that was saved: put aside or given up, nobody knows -- it stays and is named; --sichern says it is given up
        self.assertIn("bleibt liegen – nicht in dieser Version: wrong.txt.", said); self.assertEqual(wip("wrong.txt"), "falsch")
        self.assertIn("geleert", self.release(c, "--sichern")[1]); same = lambda name: self.git(origin, "rev-parse", name + "^{tree}") == self.git(origin, "rev-parse", "main^{tree}")
        self.assertTrue(same("claude/x-1"))
        self.assertIn("Schon gesichert", self.release(c, "--sichern")[1])
        # emptied: a clone that never saw it may save -- once it is on the main the branch is on (or the version in between would be taken back with it)
        self.git(self.b, "checkout", "-q", "-b", "claude/x-1"); self.write(self.b, {"b.txt": "b\n"}); code, said = self.release(self.b, "--sichern")
        self.assertEqual(code, 4, said); self.assertIn("beruht auf einer neueren Version", said); os.remove(os.path.join(self.b, "b.txt"))
        self.git(self.b, "pull", "-q", "--rebase", "origin", "main"); self.write(self.b, {"new.txt": "neu 4\n"})
        self.assertEqual(self.release(self.b, "--sichern")[0], 0); self.assertEqual(wip("new.txt"), "neu 4")
        # taken up and published without saving again, the work gone on: emptied by itself, nothing locks what comes after
        d = self.clone("d"); self.git(d, "checkout", "-q", "-b", "claude/x-1"); self.git(d, "fetch", "-q", "origin", "claude/x-1"); self.git(d, "merge", "-q", "--no-edit", "FETCH_HEAD")
        self.write(d, {"new.txt": "neu 5\n"}); code, said = self.release(d, "new is five", "Bilanz: fünf", "--by", "D: https://claude.ai/code/session_01D")
        self.assertEqual(code, 0, said); self.assertNotIn("bleibt liegen", said); self.assertTrue(same("claude/x-1"))
        tip = self.git(origin, "rev-parse", "claude/x-1"); self.write(d, {"six.txt": "6\n"}); self.assertEqual(self.release(d, "six", "Bilanz: sechs")[0], 0)
        self.assertEqual(self.git(origin, "rev-parse", "claude/x-1"), tip)                              # (nothing saved since: the branch is left alone)
        # a clone that never took it up, its work holding all that was saved: nothing would be lost
        self.write(d, {"seven.txt": "7\n"}); self.assertEqual(self.release(d, "--sichern")[0], 0)
        e = self.clone("e"); self.git(e, "checkout", "-q", "-b", "claude/x-1"); self.write(e, {"seven.txt": "7\n", "eight.txt": "8\n"})
        self.assertEqual(self.release(e, "--sichern")[0], 0); self.assertEqual(wip("eight.txt"), "8")

    def test_saved_work_put_aside_for_another_version_stays(self):
        """A feature saved, put aside, something else published first: the feature stays on the branch and is named. Under a name of its
        own the branch is remembered and emptied like the session's. GitHub away after the version is out: it is published, and said so."""
        origin = os.path.join(self.dir, "origin.git"); by = ("--by", "C: https://claude.ai/code/session_01A")
        same = lambda name: self.git(origin, "rev-parse", name + "^{tree}") == self.git(origin, "rev-parse", "main^{tree}")
        self.git(self.a, "checkout", "-q", "-b", "claude/x-1"); self.write(self.a, {"feature.txt": "halb\n", "app.py": "A = 1\nB = 2\n"})
        self.assertEqual(self.release(self.a, "--sichern", "claude/x-1-2")[0], 0)
        self.git(self.a, "stash", "-q", "-u"); self.write(self.a, {"fix.txt": "x\n"}); code, said = self.release(self.a, "fix ci: x", "Tests: x", *by)
        self.assertEqual(code, 0, said); self.assertIn("Zwischenstand auf claude/x-1-2 bleibt liegen – nicht in dieser Version: app.py, feature.txt.", said)
        self.assertEqual(self.git(origin, "show", "claude/x-1-2:feature.txt"), "halb")
        self.git(self.a, "stash", "pop", "-q"); self.write(self.a, {"feature.txt": "ganz\n"}); code, said = self.release(self.a, "feature", "Bilanz: neu", *by)
        self.assertEqual(code, 0, said); self.assertNotIn("bleibt liegen", said); self.assertTrue(same("claude/x-1-2"))
        self.assertEqual(self.git(origin, "for-each-ref", "--format=%(refname:short)", "refs/heads/claude"), "claude/x-1-2")
        # GitHub refuses the branch after the version is out
        self.write(self.a, {"more.txt": "m\n"}); self.assertEqual(self.release(self.a, "--sichern")[0], 0)
        hook = os.path.join(origin, "hooks", "update"); self.write(origin, {"hooks/update": "#!/bin/sh\ncase $1 in refs/heads/claude/*) echo nein >&2; exit 1;; esac\n"}); os.chmod(hook, 0o755)
        code, said = self.release(self.a, "more", "Bilanz: mehr", *by); self.assertEqual(code, 0, said)
        self.assertIn("1.0.3 veröffentlicht", said); self.assertIn("nicht gesichert – GitHub lehnt ab", said)

    def test_nothing_personal_goes_out_with_unfinished_work(self):
        """All that a push takes along is searched: names (with an umlaut too), every commit -- of a branch merged in as well --, what
        no text is; a big file, a clone without a common state with main stop it. Claude's own address in a commit is nobody's."""
        origin = os.path.join(self.dir, "origin.git"); mail = "jemand" + "@" + "firma.de"
        self.git(self.a, "checkout", "-q", "-b", "claude/x-1")
        gone = lambda: self.git(origin, "for-each-ref", "refs/heads/claude")
        def refused(files, why):
            self.write(self.a, files); code, said = self.release(self.a, "--sichern")
            self.assertEqual((code, gone()), (4, ""), said); self.assertIn(why, said)
            for name in files:
                os.remove(os.path.join(self.a, name))
        refused({"Kontoauszüge.csv": "a;%s\n" % mail}, "Kontoauszüge.csv: e-mail address")
        refused({'Auszug "%s".txt' % mail: "x\n"}, "Dateiname: e-mail address")
        refused({"big.txt": "x\n" * 1100000}, "big.txt: neu und über 2 MB")
        with open(os.path.join(self.a, "auszug.dat"), "wb") as f:
            f.write(mail.encode("utf-16"))
        code, said = self.release(self.a, "--sichern"); self.assertEqual((code, gone()), (4, ""), said); self.assertIn("auszug.dat: kein lesbarer Text", said)
        os.remove(os.path.join(self.a, "auszug.dat"))
        with open(os.path.join(self.a, "b.pdf"), "wb") as f:
            f.write(b"%PDF " + mail.encode())
        code, said = self.release(self.a, "--sichern"); self.assertEqual((code, gone()), (4, ""), said); self.assertIn("b.pdf: ein Dokument, nicht zu durchsuchen", said)
        # the same content under a second name: that one is searched too; a link named like a document: where it leads
        os.rename(os.path.join(self.a, "b.pdf"), os.path.join(self.a, "a.png")); refused({"b.txt": "%%PDF %s" % mail}, "b.txt: e-mail address"); os.remove(os.path.join(self.a, "a.png"))
        os.symlink("/" + "Users/jemand/x", os.path.join(self.a, "l.pdf")); code, said = self.release(self.a, "--sichern")
        self.assertEqual((code, gone()), (4, ""), said); self.assertIn("l.pdf: home folder", said); os.remove(os.path.join(self.a, "l.pdf"))
        # a name given up again in a later commit is in the public history all the same; so is that of a copy of a file main has
        for first in (lambda: self.write(self.a, {"Auszug %s.txt" % mail: "x\n"}), lambda: shutil.copy(os.path.join(self.a, "app.py"), os.path.join(self.a, "Kopie %s.py" % mail))):
            first(); self.git(self.a, "add", "-A"); self.git(self.a, "commit", "-qm", "wip 1"); old = [n for n in os.listdir(self.a) if mail in n][0]
            self.git(self.a, "mv", old, "auszug.txt"); self.git(self.a, "commit", "-qm", "wip 2"); code, said = self.release(self.a, "--sichern")
            self.assertEqual((code, gone()), (4, ""), said); self.assertIn("Dateiname: e-mail address", said); self.git(self.a, "reset", "-q", "--hard", "origin/main")
        # in a branch merged in, taken out again there
        self.git(self.a, "checkout", "-q", "-b", "side"); self.write(self.a, {"s.txt": mail + "\n"}); self.git(self.a, "add", "-A"); self.git(self.a, "commit", "-qm", "s1")
        self.write(self.a, {"s.txt": "x\n"}); self.git(self.a, "commit", "-qam", "s2"); self.git(self.a, "checkout", "-q", "claude/x-1")
        self.git(self.a, "merge", "-q", "--no-ff", "-m", "merge", "side")
        code, said = self.release(self.a, "--sichern"); self.assertEqual((code, gone()), (4, ""), said); self.assertIn("s.txt: e-mail address", said)
        self.git(self.a, "reset", "-q", "--hard", "origin/main")
        # a clone cut apart from main: nothing would be searched against it
        self.write(self.b, {"other.txt": "y\n"}); self.assertEqual(self.release(self.b, "other", "Entwicklung: y", "--by", "C: https://claude.ai/code/session_01B")[0], 0)
        flat = os.path.join(self.dir, "flat"); self.git(self.dir, "clone", "-q", "--depth", "1", "file://" + origin, "flat"); self.git(flat, "checkout", "-q", "-b", "claude/z-1")
        self.git(flat, "checkout", "-q", "--orphan", "claude/z-2"); self.git(flat, "commit", "-qm", "apart " + mail)
        code, said = self.release(flat, "--sichern"); self.assertEqual((code, gone()), (4, ""), said); self.assertIn("Kein gemeinsamer Stand", said)
        # what may: Claude's line under a commit, a picture (named: nobody looked into it)
        self.write(self.a, {"docs/x.png": "x\n"}); self.git(self.a, "add", "-A"); self.git(self.a, "commit", "-qm", "wip\n\nCo-Authored-By: Claude <noreply@" + "anthropic.com>")
        code, said = self.release(self.a, "--sichern"); self.assertEqual(code, 0, said); self.assertIn("nicht durchsucht: docs/x.png", said)
        # ... and a version is searched the same way
        self.write(self.a, {"Kontoauszüge.csv": mail + "\n"}); code, said = self.release(self.a, "z", "Entwicklung: z", "--by", "C: https://claude.ai/code/session_01A")
        self.assertEqual(code, 1, said); self.assertIn("Kontoauszüge.csv: e-mail address", said)

    def test_one_commit_per_version_and_the_faster_chat(self):
        self.write(self.a, {"app.py": "A = 1\nB = 2\n"})
        self.git(self.a, "commit", "-qam", "local step")                     # local steps are squashed into the one version
        self.write(self.a, {"new.txt": "x\n"})
        code, out = self.release(self.a, "B is two", "Bilanz: B zählt doppelt", "--by", "Claude X: https://claude.ai/code/session_01A")
        self.assertEqual(code, 0, out); self.assertIn("1.0.1 veröffentlicht", out)
        origin = os.path.join(self.dir, "origin.git")
        self.assertEqual(self.git(origin, "log", "--format=%s", "main").splitlines(), ["1.0.1: B is two", "1.0.0: start"])
        self.assertEqual(self.git(origin, "log", "-1", "--format=%b", "main"), "Claude X: https://claude.ai/code/session_01A")
        self.assertEqual(self.main_file("VERSION"), "1.0.1"); self.assertEqual(self.main_file("new.txt"), "x")
        self.assertRegex(self.main_file("CHANGELOG.md"), r"^# Änderungen\n\n## 1\.0\.1 \(\d{4}-\d\d-\d\d \d\d:\d\d\)\n- Bilanz: B zählt doppelt\n\n## 1\.0\.0")
        # chat b built on 1.0.0: taken onto 1.0.1, next number, both changes kept; --by kept from before is per clone
        self.write(self.b, {"other.txt": "y\n"})
        code, out = self.release(self.b, "other", "Entwicklung: y")
        self.assertEqual(code, 2, out); self.assertIn("--by", out)
        code, out = self.release(self.b, "other", "Entwicklung: y", "--by", "Claude Y: link")
        self.assertEqual(code, 0, out); self.assertIn("1.0.2 veröffentlicht", out)
        self.assertEqual(self.main_file("app.py"), "A = 1\nB = 2"); self.assertEqual(self.main_file("other.txt"), "y")
        self.assertIn("## 1.0.2", self.main_file("CHANGELOG.md").split("## 1.0.1")[0])
        # a version that lands between the check and the push (here: while the push hook runs): refused, taken in, next number
        c = self.clone("c")
        self.git(self.a, "pull", "-q", "--rebase", "origin", "main")
        self.write(self.a, {".githooks/pre-push": "#!/bin/sh\n[ -e %s ] && exit 0\ntouch %s\ncd %s && %s %s faster 'Entwicklung: z' "
                            "--by 'Claude Z: l' >/dev/null 2>&1\nexit 0\n" % ((os.path.join(self.dir, "mark"),) * 2 + (c, sys.executable, os.path.join(c, ".claude", "tools", "release.py")))})
        os.chmod(os.path.join(self.a, ".githooks", "pre-push"), 0o755)
        self.write(c, {"z.txt": "z\n"})
        self.write(self.a, {"w.txt": "w\n"})
        code, out = self.release(self.a, "w", "Entwicklung: w")
        self.assertEqual(code, 0, out); self.assertIn("schneller", out); self.assertIn("1.0.4 veröffentlicht", out)
        self.assertEqual(self.main_file("z.txt"), "z"); self.assertEqual(self.main_file("w.txt"), "w")
        self.assertEqual(self.git(os.path.join(self.dir, "origin.git"), "log", "--format=%s", "-3", "main").splitlines(),
                         ["1.0.4: w", "1.0.3: faster", "1.0.2: other"])

    def test_conflict_failing_checks_and_own_files_refused(self):
        self.write(self.a, {"app.py": "A = 1\nB = 3\n"})
        self.assertEqual(self.release(self.a, "three", "Bilanz: drei", "--by", "Claude X: l")[0], 0)
        self.write(self.b, {"app.py": "A = 1\nB = 4\n"})
        code, out = self.release(self.b, "four", "Bilanz: vier", "--by", "Claude Y: l")
        self.assertEqual(code, 3, out); self.assertIn("Konflikt", out); self.assertIn("app.py", out)
        self.git(self.b, "rebase", "--abort"); self.git(self.b, "reset", "-q", "--hard", "origin/main")
        self.write(self.b, {"app.py": "A = 2\nB = 3\n"})                      # breaks the test: nothing goes out
        code, out = self.release(self.b, "two", "Bilanz: zwei")
        self.assertEqual(code, 1, out); self.assertIn("Prüfung fehlgeschlagen", out); self.assertIn("test_ok", out)
        self.assertEqual(self.main_file("VERSION"), "1.0.1")
        self.assertEqual(self.release(self.b, "--check")[0], 1)
        self.write(self.b, {"app.py": "A = 1\nB = 3\nC = 1\n", "VERSION": "1.0.9\n"})
        code, out = self.release(self.b, "c", "Bilanz: c")
        self.assertEqual(code, 4, out); self.assertIn("schreibt nur dieses Skript", out)
        self.git(self.b, "checkout", "origin/main", "--", "VERSION")
        self.assertEqual(self.release(self.b, "--check")[0], 0)
        code, out = self.release(self.b, "c", "ohne Bezug")
        self.assertEqual(code, 2, out); self.assertIn("Bezug", out)

    def test_recent_lines_changed_on_purpose_and_lost_in_a_conflict(self):
        # a line of the version just before, changed on purpose (it was in the main the work was built on): may go, named
        self.write(self.a, {"app.py": "A = 1\nB = 1\nLABEL = 'eins'\n"})
        self.assertEqual(self.release(self.a, "eins", "Bilanz: eins", "--by", "Claude X: l")[0], 0)
        self.git(self.b, "pull", "-q", "--rebase", "origin", "main")
        self.write(self.b, {"app.py": "A = 1\nB = 1\nLABEL = 'zwei'\n"})
        code, out = self.release(self.b, "zwei", "Bilanz: zwei", "--by", "Claude Y: l")
        self.assertEqual(code, 0, out); self.assertIn("Bewusst geändert: 1 Zeile(n) aus 1.0.1", out); self.assertIn("1.0.2 veröffentlicht", out)
        # chat a, still on 1.0.1, changes the same line: Git shows the conflict, naming the newer version and the own start
        self.write(self.a, {"app.py": "A = 1\nB = 1\nLABEL = 'drei'\n"})
        code, out = self.release(self.a, "drei", "Bilanz: drei")
        self.assertEqual(code, 3, out); self.assertIn("beruht auf 1.0.1", out); self.assertIn("app.py: 1.0.2: zwei", out)
        self.assertIn("neuere, schon veröffentlichte Stand", out)
        # resolved by keeping only its own side: the newer version's line is lost -- locked, nothing goes out
        self.write(self.a, {"app.py": "A = 1\nB = 1\nLABEL = 'drei'\n"})
        self.git(self.a, "add", "app.py")
        subprocess.run(["git", "rebase", "--continue"], cwd=self.a, env=dict(ENV, GIT_EDITOR="true"), check=True, capture_output=True)
        code, out = self.release(self.a, "drei", "Bilanz: drei")
        self.assertEqual(code, 4, out); self.assertIn("erst nach deinem Ausgangsstand 1.0.1", out); self.assertIn("1.0.2 app.py: LABEL = 'zwei'", out)
        self.assertEqual(self.main_file("VERSION"), "1.0.2")
        # weighed, and its change replaces the other on purpose: said so, then it goes
        code, out = self.release(self.a, "drei", "Bilanz: drei", env={"KONTOR_PUSH_OK": "1"})
        self.assertEqual(code, 0, out); self.assertIn("der Nutzer hat zugestimmt", out); self.assertIn("1.0.3 veröffentlicht", out)
        self.assertEqual(self.main_file("app.py"), "A = 1\nB = 1\nLABEL = 'drei'")
        self.assertFalse(os.path.exists(os.path.join(self.a, ".git", "kontor-seen")))
        # both kept instead: no lock, no exception needed
        self.git(self.b, "pull", "-q", "--rebase", "origin", "main")
        self.write(self.a, {"app.py": "A = 1\nB = 1\nLABEL = 'drei'\nNOTE = 'vier'\n"})
        self.write(self.b, {"app.py": "A = 1\nB = 1\nLABEL = 'drei und fünf'\n"})
        self.assertEqual(self.release(self.b, "fünf", "Bilanz: fünf")[0], 0)
        code, out = self.release(self.a, "vier", "Bilanz: vier")
        self.assertEqual(code, 3, out)
        self.write(self.a, {"app.py": "A = 1\nB = 1\nLABEL = 'drei und fünf'\nNOTE = 'vier'\n"})
        self.git(self.a, "add", "app.py")
        subprocess.run(["git", "rebase", "--continue"], cwd=self.a, env=dict(ENV, GIT_EDITOR="true"), check=True, capture_output=True)
        code, out = self.release(self.a, "vier", "Bilanz: vier")
        self.assertEqual(code, 0, out); self.assertEqual(self.main_file("app.py"), "A = 1\nB = 1\nLABEL = 'drei und fünf'\nNOTE = 'vier'")

    def test_a_long_line_both_changed_merged_goes_without_exception(self):
        """A paragraph of text is one line: two chats change different parts of it. Merged with both parts, nothing of the other
        chat is lost -- it goes without KONTOR_PUSH_OK (3.17.65 needed it); the other chat's words left out: locked."""
        line = "TEXT = 'Kürzel: ⌘K blendet ein, ⌘S speichert, ⌘F sucht in der Hilfe, ⌘P druckt.%s'\n"
        self.write(self.a, {"app.py": "A = 1\nB = 1\n" + line % ""})
        self.assertEqual(self.release(self.a, "eins", "Hilfe: eins", "--by", "Claude X: l")[0], 0)
        self.git(self.b, "pull", "-q", "--rebase", "origin", "main")
        self.write(self.b, {"app.py": "A = 1\nB = 1\n" + line % " Esc schließt, was offen ist."})
        self.assertEqual(self.release(self.b, "esc", "Hilfe: esc", "--by", "Claude Y: l")[0], 0)
        mine = line.replace("sucht in der Hilfe", "sucht Wort für Wort in der Hilfe")
        self.write(self.a, {"app.py": "A = 1\nB = 1\n" + mine % ""})
        code, out = self.release(self.a, "suche", "Hilfe: suche")
        self.assertEqual(code, 3, out)
        # resolved by keeping only its own side: the other chat's sentence is gone -- locked
        self.write(self.a, {"app.py": "A = 1\nB = 1\n" + mine % ""})
        self.git(self.a, "add", "app.py")
        subprocess.run(["git", "rebase", "--continue"], cwd=self.a, env=dict(ENV, GIT_EDITOR="true"), check=True, capture_output=True)
        code, out = self.release(self.a, "suche", "Hilfe: suche")
        self.assertEqual(code, 4, out); self.assertIn("1.0.2 app.py: TEXT", out); self.assertIn("Zustimmung des Nutzers", out)
        self.assertIn("erhalten bleibt, was die fremde Version wollte", out)          # without asking only where its intent stays
        # both parts in the line: goes, no exception
        self.write(self.a, {"app.py": "A = 1\nB = 1\n" + mine % " Esc schließt, was offen ist."})
        code, out = self.release(self.a, "suche", "Hilfe: suche")
        self.assertEqual(code, 0, out); self.assertNotIn("KONTOR_PUSH_OK", out)
        self.assertEqual(self.main_file("app.py"), "A = 1\nB = 1\n" + (mine % " Esc schließt, was offen ist.").rstrip("\n"))


    def test_personal_data_never_goes_out(self):
        # the repository is public, its history stays: the test for personal data runs for every version, whatever it touches
        # (before 3.18.0 only for README.md and the demo -- an IBAN in a module was seen on GitHub, when it was out) ...
        iban = "DE02 1001 0010 0006 8201 01"                    # a bank's sample (tests/test_privacy.py): made up, yet outside the tests' world it counts
        self.write(self.a, {"app.py": "A = 1\nB = 1\nNOTE = 'Konto %s'\n" % iban})
        code, out = self.release(self.a, "note", "Bilanz: Notiz", "--by", "Claude X: l")
        self.assertEqual(code, 1, out); self.assertIn("test_no_personal_data_in_the_repository", out); self.assertIn("app.py: IBAN DE0210", out)
        self.assertEqual(self.release(self.a, "--check")[0], 1)
        self.assertEqual(self.main_file("VERSION"), "1.0.0")
        # ... and what is published with it -- subject, changelog points -- is read with the same patterns before anything is committed
        self.write(self.a, {"app.py": "A = 1\nB = 2\n"})
        self.git(self.a, "commit", "-qam", "local step")
        head = self.git(self.a, "rev-parse", "HEAD")
        code, out = self.release(self.a, "note", "Bilanz: Konto %s berichtigt" % iban)
        self.assertEqual(code, 4, out); self.assertIn("Changelog-Punkt: IBAN DE0210", out); self.assertNotIn("Geprüft", out)
        code, out = self.release(self.a, "asked by someone" + chr(64) + "posteo.de", "Bilanz: Notiz", "Hilfe: Ordner /Users/" + "anna/Kontor")
        self.assertEqual(code, 4, out); self.assertIn("Betreff: e-mail address @posteo.de", out); self.assertIn("Changelog-Punkt: home folder", out)
        self.assertEqual((self.git(self.a, "rev-parse", "HEAD"), self.main_file("VERSION")), (head, "1.0.0"))
        # what only looks like it goes through (the second review: each of these was refused) -- a picture for sharp screens,
        # a repository's address for Git, the folder of GitHub's machines, two letters and a few years
        code, out = self.release(self.a, "sharper icon@2x.png; origin git@github.com:o/r.git", "Bilanz: Darlehen DL01 2026 2027 2028 fortgeschrieben",
                                 "Entwicklung: Runner-Pfad /Users/runner/work auf macos-15", "Hilfe: Mail an hilfe" + chr(64) + "example.org")
        self.assertEqual(code, 0, out); self.assertIn("test_privacy", out); self.assertIn("1.0.1 veröffentlicht", out)
        self.assertIn("- Bilanz: Darlehen DL01 2026 2027 2028 fortgeschrieben\n", self.main_file("CHANGELOG.md") + "\n")

    def test_every_change_brings_nightly_cases_and_no_test_goes(self):
        """A change of the program needs new lines in a test the nightly run walks (its matrix names it) -- or the reason why
        not, said in the commit; a test taken out needs the reason why it was wrong, said in the commit; moved or renamed with
        its name kept is no test taken out."""
        seed = self.clone("seed2")
        self.write(seed, {".github/workflows/nightly.yml": "jobs:\n  t:\n    strategy:\n      matrix:\n        include:\n"
                          "          - {name: \"Welten\", tests: tests/test_worlds.py, fixed: \"1000\"}\n",
                          "tests/test_worlds.py": "def test_world():\n    assert True\n", "src/finance/calc.py": "X = 1\n",
                          "tests/test_workflows.py": "import re\n\n\nclass TestNightJobs:\n    def test_jobs(self):\n"
                          "        plan = open('.github/workflows/nightly.yml').read()\n"
                          "        for n in re.findall(r'def (test_random\\w+)', open('tests/test_worlds.py').read()):\n"
                          "            assert n[5:] in plan, 'no job of the night runs ' + n\n"})
        self.git(seed, "add", "-A"); self.git(seed, "commit", "-q", "-m", "1.0.0: nightly"); self.git(seed, "push", "-q", "origin", "HEAD:main")
        self.git(self.a, "pull", "-q", "origin", "main")
        self.write(self.a, {"src/finance/calc.py": "X = 2\n"})
        code, out = self.release(self.a, "--check")
        self.assertEqual(code, 1, out); self.assertIn("kein neuer Fall im Nachtlauf", out); self.assertIn("test_worlds.py", out)
        self.write(self.a, {"tests/test_rules.py": "import app\n\ndef test_ok():\n    assert app.A == 1\n\n\ndef test_more():\n    assert True\n"})
        self.assertEqual(self.release(self.a, "--check")[0], 1)          # (a test that does not run at night does not count)
        self.write(self.a, {"tests/test_worlds.py": "def test_world():\n    assert True\n\n\ndef test_calc():\n    assert True\n"})
        code, out = self.release(self.a, "--check")
        self.assertEqual(code, 0, out)
        # a new random test: whether the night has a job for it is checked here, not only on GitHub after the push
        calm = "def test_world():\n    assert True\n\n\ndef test_calc():\n    assert True\n"
        self.assertNotIn("Plan des Nachtlaufs", out)
        self.write(self.a, {"tests/test_worlds.py": calm + "\n\ndef test_random_calc():\n    assert True\n"})
        code, out = self.release(self.a, "--check")
        self.assertEqual(code, 1, out); self.assertIn("no job of the night runs test_random_calc", out)
        night = os.path.join(self.a, ".github", "workflows", "nightly.yml")
        with open(night) as f:
            was = f.read()
        with open(night, "a") as f:
            f.write("          - {name: \"Rechnen\", tests: \"tests/test_worlds.py -k random_calc\", fixed: \"1000\"}\n")
        code, out = self.release(self.a, "--check")
        self.assertEqual(code, 0, out)
        with open(night, "w") as f:
            f.write(was)
        self.write(self.a, {"tests/test_worlds.py": calm})
        # a test taken out: refused -- named with why it was wrong, it goes, and the commit says so
        self.write(self.a, {"tests/test_rules.py": "import app\n\n\ndef test_more():\n    assert app.A == 1\n"})
        code, out = self.release(self.a, "--check")
        self.assertEqual(code, 1, out); self.assertIn("Test entfernt: test_ok", out)
        self.write(self.a, {"tests/test_other.py": "import app\n\n\ndef test_ok():\n    assert app.A == 1\n"})
        self.assertEqual(self.release(self.a, "--check")[0], 0, "moved to another file: still there")
        os.remove(os.path.join(self.a, "tests", "test_other.py"))
        for bare in ("test_ok", "test_ok:", "test_ok:  ", ""):            # (without why it was wrong: refused)
            code, out = self.release(self.a, "calc", "Entwicklung: calc", "--by", "Claude X: l", "--test-entfernt", bare)
            self.assertEqual(code, 2, out); self.assertIn("braucht Name und Grund", out)
        code, out = self.release(self.a, "calc", "Entwicklung: calc", "--by", "Claude X: l", "--test-entfernt", "test_ok: prüfte A doppelt")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.git(os.path.join(self.dir, "origin.git"), "log", "-1", "--format=%b", "main"), "Claude X: l\nTest entfernt: test_ok: prüfte A doppelt")
        # code the night cannot run: with the reason, said in the commit
        self.write(self.a, {"src/finance/calc.py": "X = 3\n"})
        self.assertEqual(self.release(self.a, "--check")[0], 1)
        code, out = self.release(self.a, "calc3", "Entwicklung: calc3", "--ohne-nachtlauf", "nur ein Kommentar")
        self.assertEqual(code, 0, out)
        self.assertIn("Ohne neuen Fall im Nachtlauf: nur ein Kommentar", self.git(os.path.join(self.dir, "origin.git"), "log", "-1", "--format=%b", "main"))

    def test_a_shallow_clone_cut_off_from_main_is_told(self):
        # no commit in common with main (a shallow clone whose main was fetched with --depth): "Nichts zu veröffentlichen" and
        # exit 0 it said -- the change stayed where it was, the chat reported it published
        c = os.path.join(self.dir, "c")
        self.git(self.dir, "clone", "-q", "--no-local", "--depth=1", "origin.git", "c")
        self.write(c, {"app.py": "A = 1\nB = 5\n"})
        self.write(self.a, {"other.txt": "x\n"})
        self.assertEqual(self.release(self.a, "other", "Entwicklung: x", "--by", "Claude X: l")[0], 0)
        self.git(c, "fetch", "-q", "--depth=1", "origin", "main")
        code, out = self.release(c, "five", "Bilanz: fünf", "--by", "Claude Y: l")
        self.assertEqual(code, 4, out); self.assertIn("git fetch --deepen=200 origin main", out); self.assertIn("--unshallow", out)
        self.assertNotIn("Nichts zu veröffentlichen", out)
        with open(os.path.join(c, "app.py")) as f:
            self.assertEqual(f.read(), "A = 1\nB = 5\n")
        self.assertEqual(self.main_file("VERSION"), "1.0.1")
        self.git(c, "fetch", "-q", "--deepen=200", "origin", "main")              # as told: then it goes
        code, out = self.release(c, "five", "Bilanz: fünf")
        self.assertEqual(code, 0, out); self.assertIn("1.0.2 veröffentlicht", out); self.assertEqual(self.main_file("app.py"), "A = 1\nB = 5")

    def test_a_refusal_is_said_as_it_is(self):
        # GitHub says no for a reason of its own (a protected branch, no right to write): told four times "another chat was
        # faster", then "overtaken four times" -- the reason never appeared
        hook = os.path.join(self.dir, "origin.git", "hooks", "pre-receive")
        os.makedirs(os.path.dirname(hook), exist_ok=True)
        with open(hook, "w") as f:
            f.write("#!/bin/sh\necho 'GH006: Protected branch update failed for refs/heads/main.' >&2\nexit 1\n")
        os.chmod(hook, 0o755)
        self.write(self.a, {"app.py": "A = 1\nB = 2\n"})
        code, out = self.release(self.a, "two", "Bilanz: zwei", "--by", "Claude X: l")
        self.assertEqual(code, 4, out); self.assertIn("Push fehlgeschlagen", out); self.assertIn("GH006: Protected branch update failed", out)
        self.assertNotIn("schneller", out); self.assertNotIn("überholt", out)
        self.assertEqual(out.count("Geprüft in"), 1)                             # once, not four times
        self.assertEqual((self.git(self.a, "log", "-1", "--format=%s"), self.git(self.a, "show", "HEAD:VERSION")), ("wip", "1.0.0"))
        os.remove(hook)
        # the push that gets no answer: the version commit does not stay lying in the clone
        self.write(self.a, {".githooks/pre-push": "#!/bin/sh\nsleep 3\n"})
        code, out = self.release(self.a, "two", "Bilanz: zwei", env={"KONTOR_PUSH_WAIT": "0.5"})
        self.assertEqual(code, 4, out); self.assertIn("ohne Antwort abgebrochen", out)
        self.assertEqual((self.git(self.a, "log", "-1", "--format=%s"), self.git(self.a, "show", "HEAD:VERSION"), self.main_file("VERSION")), ("wip", "1.0.0", "1.0.0"))
        self.git(self.a, "checkout", "origin/main", "--", ".githooks/pre-push")
        code, out = self.release(self.a, "two", "Bilanz: zwei")
        self.assertEqual(code, 0, out); self.assertIn("1.0.1 veröffentlicht", out)

    def test_the_checks_do_not_pass_on_nothing(self):
        # affected.py broken: the list of tests was empty and the check green
        self.write(self.a, {"app.py": "A = 2\nB = 1\n", "tests/affected.py": "raise SystemExit('affected.py is broken')\n"})
        code, out = self.release(self.a, "--check")
        self.assertEqual(code, 1, out); self.assertIn("tests/affected.py nennt die betroffenen Tests nicht", out); self.assertIn("affected.py is broken", out)
        # (Git's own push check is on in every clone a chat works in: the script turns it on, as the briefing and setup.sh do)
        self.assertEqual(self.git(self.a, "config", "core.hooksPath"), ".githooks")
        with open(os.path.join(os.path.dirname(RELEASE), "setup.sh"), encoding="utf-8") as f:
            self.assertIn('git -C "$ROOT" config core.hooksPath .githooks\n', f.read())
        self.assertTrue(os.access(PRE_PUSH, os.X_OK), "Git runs the hook only if it may be run")
        self.git(self.a, "checkout", "--", "tests/affected.py")
        code, out = self.release(self.a, "--check")
        self.assertEqual(code, 1, out); self.assertIn("test_ok", out)              # (app.A is 2: the test it names is red)
        # the tests that read VERSION and the changelog ran before the script wrote them: once more with the new version in them
        self.write(self.a, {"app.py": "A = 1\nB = 2\n", "tests/test_rules.py": "import os\nimport unittest\n\nimport app\n\n\ndef test_ok():\n    assert app.A == 1\n\n\n"
                            "class HighlightsTests(unittest.TestCase):\n    def test_overview(self):\n"
                            "        with open(os.path.join(os.path.dirname(__file__), '..', 'VERSION')) as f:\n"
                            "            self.assertNotEqual(f.read().strip(), '1.0.1', 'no overview for this version')\n"})
        self.assertEqual(self.release(self.a, "--check")[0], 0)
        code, out = self.release(self.a, "two", "Bilanz: zwei", "--by", "Claude X: l")
        self.assertEqual(code, 1, out); self.assertIn("mit VERSION 1.0.1", out); self.assertIn("no overview for this version", out)
        self.assertEqual(self.main_file("VERSION"), "1.0.0")
        self.assertEqual((self.git(self.a, "log", "-1", "--format=%s"), self.git(self.a, "status", "--porcelain")), ("wip", ""))
        with open(os.path.join(self.a, "CHANGELOG.md"), encoding="utf-8") as f:
            self.assertNotIn("1.0.1", f.read())


    def state(self, d):
        return self.git(d, "log", "-1", "--format=%s"), self.git(d, "show", "HEAD:VERSION"), self.git(d, "status", "--porcelain")

    def test_a_version_commit_never_stays_lying(self):
        """The script ends between making the version commit and the push's answer: the commit "X.Y.Z: ..." stayed in the
        clone, and the way out the next call named (`git checkout origin/main -- VERSION CHANGELOG.md`) led back to that very
        stop once main had moved on (the second review). Now every end takes it back; one that could not (killed) is taken
        back by the next call."""
        with open(GUARD, encoding="utf-8") as f:
            guard = f.read()
        self.assertEqual(guard.count("\ndef push_check("), 1)
        # 1. the lock before the push breaks: said, and the clone is back at plain own work
        self.write(self.a, {"app.py": "A = 1\nB = 2\n", ".claude/hooks/guard.py": guard.replace("\ndef push_check(", "\ndef push_check(command, cwd, seen='', lines=True):\n"
                                                                                                 "    raise RuntimeError('the lock broke')\n\n\ndef was_push_check(")})
        code, out = self.release(self.a, "two", "Bilanz: zwei", "--by", "Claude X: l")
        self.assertEqual(code, 4, out); self.assertIn("Die Sperre vor dem Push ist selbst fehlgeschlagen (RuntimeError: the lock broke)", out)
        self.assertEqual((self.state(self.a), self.main_file("VERSION")), (("wip", "1.0.0", ""), "1.0.0"))
        self.git(self.a, "checkout", "origin/main", "--", ".claude/hooks/guard.py")
        # 2. the call is cut off while it pushes (the tool's time limit ends it): the same
        ends = "#!/bin/sh\nkill -%s $(ps -o ppid= -p $PPID)\nsleep 1\nexit 1\n"   # the hook's parent is git, git's parent the script; nothing goes out
        self.write(self.a, {".githooks/pre-push": ends % "TERM"})
        code, out = self.release(self.a, "two", "Bilanz: zwei")
        self.assertEqual(code, 128 + 15, out); self.assertNotIn("veröffentlicht (", out)
        self.assertEqual((self.state(self.a), self.main_file("VERSION")), (("wip", "1.0.0", ""), "1.0.0"))
        # 3. killed outright, nothing can be taken back: the version commit lies there -- and another chat publishes meanwhile
        self.write(self.a, {".githooks/pre-push": ends % "KILL"})
        code, out = self.release(self.a, "two", "Bilanz: zwei")
        self.assertEqual(code, -9, out)
        self.assertEqual(self.state(self.a)[:2], ("1.0.1: two", "1.0.1")); self.assertEqual(self.main_file("VERSION"), "1.0.0")
        self.write(self.b, {"other.txt": "y\n"})
        self.assertEqual(self.release(self.b, "other", "Entwicklung: y", "--by", "Claude Y: l")[0], 0)
        self.git(self.a, "checkout", "origin/main", "--", ".githooks/pre-push")
        self.git(self.a, "fetch", "-q", "origin", "main")
        subprocess.run(["git", "checkout", "origin/main", "--", "VERSION", "CHANGELOG.md"], cwd=self.a, env=ENV, capture_output=True)      # (as the old message told)
        code, out = self.release(self.a, "two", "Bilanz: zwei")                  # the same command again: mended by itself, on top of the other chat's version
        self.assertEqual(code, 0, out); self.assertIn("liegen gebliebener Versions-Commit (1.0.1, nie veröffentlicht) ist zurückgenommen", out)
        self.assertIn("1.0.2 veröffentlicht", out)
        self.assertEqual(self.git(os.path.join(self.dir, "origin.git"), "log", "--format=%s", "main").splitlines(), ["1.0.2: two", "1.0.1: other", "1.0.0: start"])
        self.assertEqual((self.main_file("app.py"), self.main_file("other.txt")), ("A = 1\nB = 2", "y"))
        self.assertEqual(self.main_file(".githooks/pre-push"), open(PRE_PUSH, encoding="utf-8").read().strip())
        # a version that is out is no leftover: nothing to take back, nothing to publish
        code, out = self.release(self.a, "two", "Bilanz: zwei")
        self.assertEqual(code, 0, out); self.assertIn("Nichts zu veröffentlichen", out); self.assertNotIn("zurückgenommen", out)
        self.assertEqual(self.state(self.a)[:2], ("1.0.2: two", "1.0.2"))
        # 4. VERSION written by hand while main moves on: the way out the message names always leads out
        self.write(self.a, {"app.py": "A = 1\nB = 3\n", "VERSION": "1.0.9\n"})
        self.write(self.b, {"more.txt": "z\n"})
        self.assertEqual(self.release(self.b, "more", "Entwicklung: z")[0], 0)
        self.git(self.a, "fetch", "-q", "origin", "main")
        code, out = self.release(self.a, "three", "Bilanz: drei")
        self.assertEqual(code, 4, out); self.assertIn("schreibt nur dieses Skript", out)
        told = re.search(r"`(git checkout [0-9a-f]{12} -- VERSION CHANGELOG\.md)`", out)
        self.assertTrue(told, out)
        self.git(self.a, *told.group(1).split()[1:])
        code, out = self.release(self.a, "three", "Bilanz: drei")
        self.assertEqual(code, 0, out); self.assertIn("1.0.4 veröffentlicht", out); self.assertEqual(self.main_file("app.py"), "A = 1\nB = 3")

    def test_what_a_killed_call_left_and_a_version_commit_made_by_hand(self):
        """Killed before the version commit exists -- while the tests that read the new VERSION run: VERSION and the changelog
        stayed written, and "the same command again" ended with "schreibt nur dieses Skript" (the third review). The script
        knows what it was writing (a note kept meanwhile) and takes it back by itself. A commit "X.Y.Z: ..." it did not make
        -- by hand, never published -- was taken for its own and its changelog section replaced without a word: now it stops."""
        mark = os.path.join(self.dir, "mark")
        self.write(self.a, {"app.py": "A = 1\nB = 2\n", "tests/test_rules.py": "import os\nimport signal\nimport unittest\n\nimport app\n\n\n"
                            "def test_ok():\n    assert app.A == 1\n\n\nclass HighlightsTests(unittest.TestCase):\n    def test_overview(self):\n"
                            "        with open(os.path.join(os.path.dirname(__file__), '..', 'VERSION')) as f:\n            version = f.read().strip()\n"
                            "        if version != '1.0.0' and not os.path.exists(%r):\n            open(%r, 'w').close()\n"
                            "            os.kill(os.getppid(), signal.SIGKILL)\n" % (mark, mark)})
        code, out = self.release(self.a, "two", "Bilanz: zwei", "--by", "Claude X: l")
        self.assertEqual(code, -9, out); self.assertTrue(os.path.exists(mark))
        self.assertEqual(self.state(self.a), ("wip", "1.0.0", "M CHANGELOG.md\n M VERSION"))        # its own work as one commit, both files written
        self.write(self.b, {"other.txt": "y\n"})
        self.assertEqual(self.release(self.b, "other", "Entwicklung: y", "--by", "Claude Y: l")[0], 0)   # ... and main moves on meanwhile
        code, out = self.release(self.a, "two", "Bilanz: zwei")                  # the same command again
        self.assertEqual(code, 0, out); self.assertIn("VERSION und Changelog eines abgebrochenen Laufs (1.0.1, nie veröffentlicht) sind zurückgenommen", out)
        self.assertIn("1.0.2 veröffentlicht", out)
        self.assertEqual(self.git(os.path.join(self.dir, "origin.git"), "log", "--format=%s", "main").splitlines(), ["1.0.2: two", "1.0.1: other", "1.0.0: start"])
        self.assertEqual(self.main_file("CHANGELOG.md").count("## 1.0."), 3); self.assertEqual(self.main_file("app.py"), "A = 1\nB = 2")
        self.assertEqual(self.state(self.a)[1:], ("1.0.2", ""))
        # VERSION and the changelog written by hand on plain work (no note of the script's): refused as before, nothing taken back
        self.write(self.a, {"app.py": "A = 1\nB = 3\n", "VERSION": "1.0.9\n"})
        code, out = self.release(self.a, "three", "Bilanz: drei")
        self.assertEqual(code, 4, out); self.assertIn("schreibt nur dieses Skript", out)
        with open(os.path.join(self.a, "VERSION"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "1.0.9\n")
        # a version commit made by hand: said, and left as it is -- the way out it names leads out
        with open(os.path.join(self.a, "CHANGELOG.md"), encoding="utf-8") as f:
            log = f.read()
        self.write(self.a, {"VERSION": "1.0.3\n", "CHANGELOG.md": log.replace("\n## ", "\n## 1.0.3 (2026-01-01 10:00)\n- Bilanz: von Hand\n\n## ", 1)})
        self.git(self.a, "add", "-A"); self.git(self.a, "commit", "-q", "-m", "1.0.3: by hand")
        code, out = self.release(self.a, "three", "Bilanz: drei")
        self.assertEqual(code, 4, out); self.assertIn("„1.0.3: by hand“ trägt eine Versionsnummer, ist nie veröffentlicht und stammt nicht von diesem Skript", out)
        self.assertEqual(self.state(self.a), ("1.0.3: by hand", "1.0.3", "")); self.assertIn("- Bilanz: von Hand", self.git(self.a, "show", "HEAD:CHANGELOG.md"))
        self.assertEqual(self.main_file("VERSION"), "1.0.2")
        told = re.search(r"`(git checkout HEAD~1 -- VERSION CHANGELOG\.md) && (git commit --amend -m wip)`", out)
        self.assertTrue(told, out)
        self.git(self.a, *told.group(1).split()[1:]); self.git(self.a, *told.group(2).split()[1:])
        code, out = self.release(self.a, "three", "Bilanz: drei")
        self.assertEqual(code, 0, out); self.assertIn("1.0.3 veröffentlicht", out)
        self.assertEqual((self.main_file("app.py"), self.main_file("VERSION")), ("A = 1\nB = 3", "1.0.3")); self.assertNotIn("von Hand", self.main_file("CHANGELOG.md"))

    def test_the_roadmap_gets_the_number_that_went_out(self):
        # "(umgesetzt in dieser Version)" in ROADMAP.md: the script sets the number it publishes -- before, a chat learnt it from
        # the push and brought it in with a version of its own ("roadmap: ... came in X", one in twenty versions, each a run on
        # GitHub and an overtaking for the others). A version that does not get out takes its number back -- also one killed
        # outright or killed before its commit -- and the next try sets its own; a line of another chat with that number stays
        later, top, old = "umgesetzt in dieser Version", "# Fahrplan\n\n", "- Alt (umgesetzt in 1.0.0)\n"
        self.write(self.a, {"ROADMAP.md": top + old + "- Eins (%s)\n" % later})
        code, out = self.release(self.a, "one", "Entwicklung: eins", "--by", "Claude X: l")
        self.assertEqual(code, 0, out); self.assertIn("1.0.1 veröffentlicht", out)
        self.assertEqual(self.main_file("ROADMAP.md"), (top + old + "- Eins (umgesetzt in 1.0.1)").strip())
        self.assertEqual(self.state(self.a)[2], "")
        # killed outright while it pushes: its commit lies there with 1.0.2 -- and another chat publishes 1.0.2 meanwhile
        self.write(self.a, {"ROADMAP.md": top + old + "- Eins (umgesetzt in 1.0.1)\n- Zwei (%s)\n" % later,
                            ".githooks/pre-push": "#!/bin/sh\nkill -KILL $(ps -o ppid= -p $PPID)\nsleep 1\nexit 1\n"})
        code, out = self.release(self.a, "two", "Entwicklung: zwei")
        self.assertEqual(code, -9, out); self.assertIn("- Zwei (umgesetzt in 1.0.2)", self.git(self.a, "show", "HEAD:ROADMAP.md"))
        self.git(self.b, "pull", "-q", "--rebase", "origin", "main")
        self.write(self.b, {"ROADMAP.md": top + "- Drei (%s)\n" % later + old + "- Eins (umgesetzt in 1.0.1)\n"})
        self.assertEqual(self.release(self.b, "three", "Entwicklung: drei", "--by", "Claude Y: l")[0], 0)
        self.git(self.a, "checkout", "origin/main", "--", ".githooks/pre-push")
        code, out = self.release(self.a, "two", "Entwicklung: zwei")
        self.assertEqual(code, 0, out); self.assertIn("(1.0.2, nie veröffentlicht) ist zurückgenommen", out); self.assertIn("1.0.3 veröffentlicht", out)
        self.assertEqual(self.main_file("ROADMAP.md"), (top + "- Drei (umgesetzt in 1.0.2)\n" + old + "- Eins (umgesetzt in 1.0.1)\n"
                                                        "- Zwei (umgesetzt in 1.0.3)").strip())
        # killed before its commit, while the tests that read the new VERSION run: VERSION, changelog and the roadmap's number
        # written, nothing committed -- taken back by the next call, then the number that goes out
        mark = os.path.join(self.dir, "mark")
        self.write(self.a, {"ROADMAP.md": self.main_file("ROADMAP.md") + "\n- Vier (%s)\n" % later,
                            "tests/test_rules.py": "import os\nimport signal\nimport unittest\n\nimport app\n\n\ndef test_ok():\n    assert app.A == 1\n\n\n"
                            "class HighlightsTests(unittest.TestCase):\n    def test_overview(self):\n        with open(os.path.join(os.path.dirname(__file__), '..', 'VERSION')) as f:\n"
                            "            version = f.read().strip()\n        if version == '1.0.4' and not os.path.exists(%r):\n"
                            "            open(%r, 'w').close()\n            os.kill(os.getppid(), signal.SIGKILL)\n" % (mark, mark)})
        code, out = self.release(self.a, "four", "Entwicklung: vier")
        self.assertEqual(code, -9, out); self.assertTrue(os.path.exists(mark))
        with open(os.path.join(self.a, "ROADMAP.md"), encoding="utf-8") as f:
            self.assertIn("- Vier (umgesetzt in 1.0.4)", f.read())
        self.write(self.b, {"other.txt": "y\n"})
        self.assertEqual(self.release(self.b, "other", "Entwicklung: y")[0], 0)
        code, out = self.release(self.a, "four", "Entwicklung: vier")
        self.assertEqual(code, 0, out); self.assertIn("abgebrochenen Laufs (1.0.4, nie veröffentlicht) sind zurückgenommen", out)
        self.assertIn("1.0.5 veröffentlicht", out)
        roadmap = self.main_file("ROADMAP.md")
        self.assertIn("- Vier (umgesetzt in 1.0.5)", roadmap); self.assertIn("- Drei (umgesetzt in 1.0.2)", roadmap); self.assertNotIn(later, roadmap)
        self.assertEqual(self.state(self.a)[2], "")

    def test_tests_named_as_in_a_shell_and_a_checkout_that_is_a_worktree(self):
        # --tests "… -k 'a or b'": the value was split at every blank ("file or directory not found: or") -- it is split as a shell does
        self.write(self.a, {"app.py": "A = 1\nB = 2\n"})
        code, out = self.release(self.a, "--check", "--tests", "tests/test_rules.py -k 'test_ok or no_such_test'")
        self.assertEqual(code, 0, out); self.assertIn("Tests tests/test_rules.py -k 'test_ok or no_such_test'", out)
        code, out = self.release(self.a, "--check", "--tests", "tests/test_rules.py -k 'no_such_test or none_at_all'")
        self.assertEqual(code, 1, out)                                           # (no test chosen: not green)
        # in a worktree .git is a file: the script stopped at its first step -- it asks Git where its folder is
        tree = os.path.join(self.dir, "tree")
        self.git(self.a, "checkout", "-q", "--", "app.py"); self.git(self.a, "worktree", "add", "-q", "-b", "side", tree)
        self.assertTrue(os.path.isfile(os.path.join(tree, ".git")))
        self.write(tree, {"app.py": "A = 1\nB = 4\n"})
        self.assertEqual(self.release(tree, "--check")[0], 0)
        code, out = self.release(tree, "four", "Bilanz: vier", "--by", "Claude X: l")
        self.assertEqual(code, 0, out); self.assertIn("1.0.1 veröffentlicht", out)
        self.assertEqual((self.main_file("app.py"), self.main_file("VERSION")), ("A = 1\nB = 4", "1.0.1"))
        self.assertEqual(self.git(tree, "status", "--porcelain"), "")

    def test_a_change_of_the_same_length_in_the_same_second_is_seen(self):
        # the state the checks are kept for is read from a copy of Git's index. Git reads a file anew only when it was written
        # in the index's own second or later; a copy dated now lost that: a file changed with the same length in the second of
        # its checkout was seen by the call (in that second) and not by the check (seconds later) -- two states, and the check
        # ended with "Dateien während der Prüfung geändert" (seen on a busy machine: this file's own tests failed now and then)
        while time.time() % 1 > 0.2:                                          # early in a second: what follows falls into it
            time.sleep(0.05)
        app = os.path.join(self.a, "app.py")
        os.utime(app, None)
        self.git(self.a, "add", "app.py")                                     # (the index holds the file's time, and is written in that second)
        at = os.stat(app).st_mtime_ns
        self.write(self.a, {"app.py": "A = 2\nB = 1\n"})                      # the same length; breaks the test
        os.utime(app, ns=(at, at))
        code, out = self.release(self.a, "--check")
        self.assertEqual(code, 1, out); self.assertIn("test_ok", out); self.assertNotIn("Dateien während der Prüfung geändert", out)
        time.sleep(1.1)                                                       # ... and looked at once more in a later second: the same state
        code, out = self.release(self.a, "--check")
        self.assertEqual(code, 1, out); self.assertIn("test_ok", out)

    def test_main_moves_while_the_version_is_written(self):
        # another chat publishes in the seconds between the last fetch and the push (here: while the tests that read the new
        # VERSION run): the lock sees a main that is not in the work -- overtaken like a refused push, not an end with "locked"
        c, mark = self.clone("c"), os.path.join(self.dir, "mark")
        self.write(c, {"z.txt": "z\n"})
        self.write(self.a, {"w.txt": "w\n", "tests/test_rules.py": "import os\nimport subprocess\nimport sys\nimport unittest\n\nimport app\n\n\n"
                            "def test_ok():\n    assert app.A == 1\n\n\nclass HighlightsTests(unittest.TestCase):\n    def test_overview(self):\n"
                            "        with open(os.path.join(os.path.dirname(__file__), '..', 'VERSION')) as f:\n            version = f.read().strip()\n"
                            "        if version != '1.0.0' and not os.path.exists(%r):\n            open(%r, 'w').close()\n"
                            "            subprocess.run([sys.executable, %r, 'faster', 'Entwicklung: z', '--by', 'Claude Z: l'], cwd=%r, check=True, capture_output=True)\n"
                            % (mark, mark, os.path.join(c, ".claude", "tools", "release.py"), c)})
        code, out = self.release(self.a, "w", "Entwicklung: w", "--by", "Claude X: l")
        self.assertEqual(code, 0, out); self.assertIn("schneller", out); self.assertIn("1.0.2 veröffentlicht", out); self.assertNotIn("Gesperrt", out)
        self.assertEqual(self.git(os.path.join(self.dir, "origin.git"), "log", "--format=%s", "main").splitlines(), ["1.0.2: w", "1.0.1: faster", "1.0.0: start"])
        self.assertEqual((self.main_file("z.txt"), self.main_file("w.txt")), ("z", "w"))

    @staticmethod
    def marking(name, imports):
        """A test file that notes in KONTOR_RUNS each time it runs."""
        return ("import os\n\n%s\n\n\ndef test_%s():\n    assert %s\n    with open(os.environ['KONTOR_RUNS'], 'a') as f:\n        f.write('%s\\n')\n"
                % ("\n".join("import " + m for m in imports), name, " and ".join(imports), name))

    def runs(self, path):
        with open(path, encoding="utf-8") as f:
            text = f.read().split()
        open(path, "w").close()
        return sorted(text)

    def test_newer_versions_check_again_only_what_they_touch(self):
        # five versions of other chats in an hour started the whole check (45 min) anew five times. The own change was green on
        # the main below it; on a newer main only what the newer versions touch as well runs again (tests/affected.py for both)
        # -- what they do not touch stays green, by the rule that picks the tests at all; GitHub runs everything after the push
        runs, s = os.path.join(self.dir, "runs"), self.clone("s")
        env = {"KONTOR_RUNS": runs}
        self.write(s, {"app.py": "A = 1\nB = 1\n\n\n\n\nZ = 0\n", "other.py": "C = 1\n", "tests/test_app.py": self.marking("app", ["app"]),
                       "tests/test_other.py": self.marking("other", ["other"]), "tests/test_both.py": self.marking("both", ["app", "other"])})
        self.assertEqual(self.release(s, "tests", "Entwicklung: Tests", "--by", "Claude S: l", env=env)[0], 0)
        for d in (self.a, self.b):
            self.git(d, "pull", "-q", "--rebase", "origin", "main")
        self.runs(runs)
        self.write(self.a, {"app.py": "A = 1\nB = 5\n\n\n\n\nZ = 0\n"})
        code, out = self.release(self.a, "--check", env=env)
        self.assertEqual(code, 0, out); self.assertEqual(self.runs(runs), ["app", "both"])
        self.write(self.b, {"other.py": "C = 2\n"})
        self.assertEqual(self.release(self.b, "c two", "Entwicklung: c", "--by", "Claude Y: l", env=env)[0], 0)
        self.assertEqual(self.runs(runs), ["both", "other"])
        code, out = self.release(self.a, "b five", "Bilanz: B fünf", "--by", "Claude X: l", env=env)
        self.assertEqual(code, 0, out); self.assertIn("1.0.3 veröffentlicht", out)
        self.assertEqual(self.runs(runs), ["both"])                           # test_app: green before, the newer version does not touch it
        self.assertIn("nur nachgeprüft", out); self.assertIn("nicht berührt: test_app", out)
        self.assertEqual((self.main_file("app.py"), self.main_file("other.py")), ("A = 1\nB = 5\n\n\n\n\nZ = 0", "C = 2"))
        # a file both changed, merged by Git without a conflict (the own lines in it the same, only main's are new): it counts as
        # one of the newer versions' files -- its tests again, the rest stays green. Three of four overtakings share a file
        # (ROADMAP.md, web/app.js, the page tests); "all again" for each of them began nearly every overtaking from scratch
        self.git(self.b, "pull", "-q", "--rebase", "origin", "main")
        self.write(self.a, {"app.py": "A = 1\nB = 6\n\n\n\n\nZ = 0\n", "other.py": "C = 3\n"})
        self.assertEqual(self.release(self.a, "--check", env=env)[0], 0)
        self.write(self.b, {"app.py": "A = 1\nB = 5\n\n\n\n\nZ = 9\n"})
        self.assertEqual(self.release(self.b, "z nine", "Entwicklung: z", env=env)[0], 0)
        self.runs(runs)
        code, out = self.release(self.a, "b six", "Bilanz: B sechs", env=env)
        self.assertEqual(code, 0, out); self.assertIn("1.0.5 veröffentlicht", out); self.assertIn("nur nachgeprüft", out)
        self.assertEqual(self.runs(runs), ["app", "both"]); self.assertIn("nicht berührt: test_other", out)
        self.assertEqual((self.main_file("app.py"), self.main_file("other.py")), ("A = 1\nB = 6\n\n\n\n\nZ = 9", "C = 3"))
        # a conflict in a file both changed, resolved by changing the own lines (both meant, one line each): not the own change
        # that was green -- the tests this file touches again (once: all of them; with a version every ten minutes a large change
        # met a conflict in nearly every check and began from scratch each time). other.py is as it was checked: green stays green
        self.git(self.b, "pull", "-q", "--rebase", "origin", "main")
        self.write(self.a, {"app.py": "A = 1\nB = 7\n\n\n\n\nZ = 9\n", "other.py": "C = 4\n"})
        self.assertEqual(self.release(self.a, "--check", env=env)[0], 0)
        self.write(self.b, {"app.py": "A = 1\nB = 8\n\n\n\n\nZ = 9\n"})
        self.assertEqual(self.release(self.b, "b eight", "Entwicklung: acht", env=env)[0], 0)
        code, out = self.release(self.a, "b seven", "Bilanz: B sieben", env=env)
        self.assertEqual(code, 3, out); self.assertIn("app.py", out)
        self.write(self.a, {"app.py": "A = 1\nB = 8\nB7 = 7\n\n\n\n\nZ = 9\n"})
        self.git(self.a, "add", "app.py")
        subprocess.run(["git", "rebase", "--continue"], cwd=self.a, env=dict(ENV, GIT_EDITOR="true"), check=True, capture_output=True)
        self.runs(runs)
        code, out = self.release(self.a, "b seven", "Bilanz: B sieben", env=env)
        self.assertEqual(code, 0, out); self.assertIn("was du seither geändert hast (app.py)", out)
        self.assertEqual(self.runs(runs), ["app", "both"]); self.assertIn("nicht berührt: test_other", out)
        self.assertEqual((self.main_file("app.py"), self.main_file("other.py")), ("A = 1\nB = 8\nB7 = 7\n\n\n\n\nZ = 9", "C = 4"))
        # what picks the checks changed on main (tests/affected.py): all again, too
        self.git(self.b, "pull", "-q", "--rebase", "origin", "main")
        self.write(self.a, {"app.py": "A = 1\nB = 7\n\n\n\n\nZ = 9\n"})
        self.assertEqual(self.release(self.a, "--check", env=env)[0], 0)
        with open(os.path.join(self.b, "tests", "affected.py"), "a", encoding="utf-8") as f:
            f.write("# picked anew\n")
        self.assertEqual(self.release(self.b, "affected", "Entwicklung: affected", env=env)[0], 0)
        self.runs(runs)
        code, out = self.release(self.a, "b seven", "Bilanz: B sieben", env=env)
        self.assertEqual(code, 0, out); self.assertNotIn("nur nachgeprüft", out); self.assertEqual(self.runs(runs), ["app", "both"])

    def test_own_files_changed_since_the_green_check_are_checked_again(self):
        # the own change goes on after a green check (something put right, a conflict resolved by hand): what is different now is
        # what differs from the state that was green, so its tests run -- in the short check too, there whole -- and no others
        runs, s = os.path.join(self.dir, "runs"), self.clone("s")
        env = {"KONTOR_RUNS": runs}
        self.write(s, {"other.py": "C = 1\n", "user.py": "import other\n\nU = other.C + 1\n", "tests/test_app.py": self.marking("app", ["app"]), "tests/test_user.py": self.marking("user", ["user"]),
                       "tests/test_other.py": self.marking("other", ["other"]).replace("assert other", "assert other.C"), "tests/test_both.py": self.marking("both", ["app", "other"])})
        self.assertEqual(self.release(s, "tests", "Entwicklung: Tests", "--by", "Claude S: l", env=env)[0], 0)
        for d in (self.a, self.b):
            self.git(d, "pull", "-q", "--rebase", "origin", "main")

        def checked(change, code=0, clone=self.a, **more):
            self.runs(runs)
            self.write(clone, change)
            got, out = self.release(clone, "--check", env=dict(env, **more))
            self.assertEqual(got, code, out)
            return self.runs(runs), out
        self.assertEqual(checked({"app.py": "A = 1\nB = 5\n", "other.py": "C = 2\n"})[0], ["app", "both", "other"])
        self.assertEqual(checked({"app.py": "A = 1\nB = 6\n"})[0], ["app", "both"])                     # put right: its tests
        got, out = checked({"other.py": "C = 0\n"}, 1)                                                  # wrong now: said, nothing of it stays green
        self.assertIn("test_other", out); self.assertEqual(got, ["both"])
        self.assertEqual(checked({"other.py": "C = 0\n", "app.py": "A = 1\nB = 7\n"}, 1)[0], ["app", "both"])
        self.assertEqual(checked({"other.py": "C = 3\n"})[0], ["both", "other"])                         # (B = 7: green beside the red one)
        # a file more, and one taken back: each by its tests; an own file that names the part changed since: its tests too
        self.assertEqual(checked({"user.py": "import other\n\nU = other.C + 2\n"})[0], ["user"])
        self.assertEqual(checked({"app.py": "A = 1\nB = 1\n"})[0], ["both"])                            # (as on main again: only what the own change touches is asked at all)
        self.assertEqual(checked({"other.py": "C = 4\n"})[0], ["both", "other", "user"])
        # overtaken, and the own change is another one now: short for what the newer version touches, whole for the own file
        self.write(self.b, {"app.py": "A = 1\nB = 8\n"})
        self.assertEqual(self.release(self.b, "eight", "Entwicklung: acht", "--by", "Claude Y: l", env=env)[0], 0)
        self.git(self.a, "commit", "-qam", "wip"); self.git(self.a, "pull", "-q", "--rebase", "origin", "main")
        with open(os.path.join(self.a, ".git", "kontor-checks", "took.json"), "w", encoding="utf-8") as f:
            json.dump({"test_both": 400, "test_other": 400, "test_user": 400}, f)
        got, out = checked({"user.py": "import other\n\nU = other.C + 3\n"}, KONTOR_SHORT_SECONDS="0")
        self.assertEqual(got, ["user"]); self.assertIn("Kurz nachgeprüft: aus test_both nur", out)       # (test_both: long, neither side changed a test in it)

    def test_after_a_red_check_only_what_was_red_and_what_differs(self):
        # one test of another chat's was red, the other half an hour of the check green: all of it ran again. What was red runs
        # again whole, and what never came because something was red before it (--tests); the rest by the same rule as after a
        # green check -- and nothing counts as green before all tests of a state have run
        runs, flag, s = os.path.join(self.dir, "runs"), os.path.join(self.dir, "flag"), self.clone("s")
        env = {"KONTOR_RUNS": runs}
        weak = self.marking("weak", ["app"]).replace("assert app", "assert app and not os.path.exists(%r)" % flag)
        self.write(s, {"other.py": "C = 1\n", "third.py": "D = 1\n", "tests/test_app.py": self.marking("app", ["app"]), "tests/test_weak.py": weak,
                       "tests/test_other.py": self.marking("other", ["other"]), "tests/test_third.py": self.marking("third", ["third"])})
        self.assertEqual(self.release(s, "tests", "Entwicklung: Tests", "--by", "Claude S: l", env=env)[0], 0)
        for d in (self.a, self.b):
            self.git(d, "pull", "-q", "--rebase", "origin", "main")

        def checked(change, code=0):
            self.runs(runs)
            self.write(self.a, change)
            got, out = self.release(self.a, "--check", "--tests", "tests/test_third.py", env=env)
            self.assertEqual(got, code, out)
            return self.runs(runs), out
        open(flag, "w").close()
        got, out = checked({"app.py": "A = 1\nB = 5\n", "other.py": "C = 2\n"}, 1)
        self.assertEqual(got, ["app", "other"]); self.assertIn("test_weak", out)
        self.assertEqual(checked({}, 1)[0], [])                                                         # red still: it alone, said again
        os.remove(flag)
        got, out = checked({})                                                                         # green now, and what never came
        self.assertEqual(got, ["third", "weak"]); self.assertIn("Zuletzt rot, jetzt grün: test_weak", out)
        self.assertEqual(checked({"other.py": "C = 3\n"})[0], ["other"])                                # (green: nothing left of it)
        # red, then overtaken by a newer version, and something of the own change put right: the red one, theirs and that
        open(flag, "w").close()
        self.assertEqual(checked({"app.py": "A = 1\nB = 6\n"}, 1)[0], ["app"])
        os.remove(flag)
        self.write(self.b, {"third.py": "D = 2\n"})
        self.assertEqual(self.release(self.b, "third", "Entwicklung: drei", "--by", "Claude Y: l", env=env)[0], 0)
        self.git(self.a, "commit", "-qam", "wip"); self.git(self.a, "pull", "-q", "--rebase", "origin", "main")
        self.assertEqual(checked({"other.py": "C = 4\n"})[0], ["other", "third", "weak"])
        # broken off before the tests (a line Python cannot read): says nothing of them -- the last state they ran in still counts
        self.assertEqual(checked({"app.py": "A = (\n"}, 1)[0], [])
        self.assertEqual(checked({"app.py": "A = 1\nB = 7\n"})[0], ["app", "weak"])

    def test_what_the_own_change_uses_of_a_newer_version_is_checked_again(self):
        # (the independent review) on a newer main the own tests ran again only if they named a file of the newer versions:
        # the own change starts to call lib.f, another chat renames it to g -- test_app names app only and stayed "green", main
        # was red after the push. An own file that names a part the newer versions changed: its tests again. And a part renamed
        # on main counts with its old name too (Git's rename detection had named only the new one)
        s = self.clone("s")
        self.write(s, {"lib.py": "def f():\n    return 1\n", "oldmod.py": "V = 1\n# -\n# -\n# -\n",
                       "tests/test_app.py": "import app\n\n\ndef test_app():\n    assert app.A == 1\n"})
        self.assertEqual(self.release(s, "base", "Entwicklung: base", "--by", "Claude S: l")[0], 0)
        for d in (self.a, self.b):
            self.git(d, "pull", "-q", "--rebase", "origin", "main")
        self.write(self.a, {"app.py": "import lib\n\nA = 1\nB = lib.f()\n"})
        self.assertEqual(self.release(self.a, "--check")[0], 0)
        self.write(self.b, {"lib.py": "def g():\n    return 1\n"})
        self.assertEqual(self.release(self.b, "f is g", "Entwicklung: g", "--by", "Claude Y: l")[0], 0)
        code, out = self.release(self.a, "use lib", "Bilanz: lib", "--by", "Claude X: l")
        self.assertEqual(code, 1, out); self.assertIn("test_app", out); self.assertIn("has no attribute 'f'", out)
        self.assertEqual(self.main_file("VERSION"), "1.0.2")
        # renamed on main: a new test of the own change still imports the old name
        self.git(self.a, "reset", "-q", "--hard", "origin/main"); self.git(self.b, "pull", "-q", "--rebase", "origin", "main")
        self.write(self.a, {"tests/test_new.py": "import oldmod\n\n\ndef test_new():\n    assert oldmod.V == 1\n"})
        self.assertEqual(self.release(self.a, "--check")[0], 0)
        self.git(self.b, "mv", "oldmod.py", "newmod.py")
        self.assertEqual(self.release(self.b, "renamed", "Entwicklung: umbenannt")[0], 0)
        code, out = self.release(self.a, "new test", "Entwicklung: neu")
        self.assertEqual(code, 1, out); self.assertIn("test_new", out); self.assertEqual(self.main_file("VERSION"), "1.0.3")

    def test_overtaken_the_check_again_is_short(self):
        # fifteen chats: a new version every 15 minutes, the check again of what it touches 25 -- a change of the page came never
        # through. Where that would take long, only what sees both sides meet runs again: the short files, of the long ones the
        # tests either side wrote or changed, and what the own change uses of a part of the program is still there
        runs, s = os.path.join(self.dir, "runs"), self.clone("s")
        env, slow = {"KONTOR_RUNS": runs, "KONTOR_SHORT_SECONDS": "0"}, {"KONTOR_RUNS": runs, "KONTOR_SHORT_SECONDS": "9999"}
        note = "import os\nimport unittest\n\nimport app\n\n\ndef ran(name):\n    with open(os.environ['KONTOR_RUNS'], 'a') as f:\n        f.write(name + '\\n')\n"
        case = lambda n, more="": "    def test_%s(self):\n        ran('%s')%s\n" % (n, n, more)
        long = lambda one, last="": (note + "\n\nclass Base(unittest.TestCase):\n" + case("one", one) + "\n" * 8 + case("two", "; assert app.A == 1") + "\n" * 8 + case("three", last)
                                     + "\n\nclass Second(Base):\n" + case("four"))
        self.write(s, {"app.py": "A = 1\nB = 1\n\n\n\n\nZ = 0\n", "lib.py": "def f():\n    return 1\n", "tests/test_long.py": long(""),
                       "tests/test_app.py": self.marking("app", ["app"])})
        self.assertEqual(self.release(s, "tests", "Entwicklung: Tests", "--by", "Claude S: l", env=slow)[0], 0)
        for d in (self.a, self.b):
            self.git(d, "pull", "-q", "--rebase", "origin", "main")

        def long_ago(clone):
            state = os.path.join(clone, ".git", "kontor-checks")
            os.makedirs(state, exist_ok=True)
            with open(os.path.join(state, "took.json"), "w", encoding="utf-8") as f:
                json.dump({"test_long": 400}, f)
        self.write(self.a, {"app.py": "A = 1\nB = 5\n\n\n\n\nZ = 0\n", "tests/test_long.py": long("; assert app.B == 5")})
        long_ago(self.a)
        self.runs(runs)
        code, out = self.release(self.a, "--check", env=env)                          # never green yet: everything
        self.assertEqual(code, 0, out); self.assertNotIn("Kurz", out)
        self.assertEqual(self.runs(runs), sorted(["app", "four", "one", "one", "three", "three", "two", "two"]))
        self.write(self.b, {"app.py": "A = 1\nB = 1\n\n\n\n\nZ = 9\n", "tests/test_long.py": long("", "; assert app.Z == 9")})
        self.assertEqual(self.release(self.b, "z nine", "Entwicklung: z", "--by", "Claude Y: l", env=slow)[0], 0)
        self.runs(runs)
        long_ago(self.a)
        code, out = self.release(self.a, "b five", "Bilanz: B fünf", "--by", "Claude X: l", env=env)
        self.assertEqual(code, 0, out); self.assertIn("1.0.3 veröffentlicht", out); self.assertIn("Kurz nachgeprüft: aus test_long nur", out)
        # the own test and theirs, in the class that inherits them too; not "two" and "four", which neither side touched
        self.assertEqual(self.runs(runs), sorted(["app", "one", "one", "three", "three"]))
        self.assertEqual(self.main_file("app.py"), "A = 1\nB = 5\n\n\n\n\nZ = 9")
        # what the own change uses is gone on main: said by its name, without a test that runs the line
        self.git(self.b, "pull", "-q", "--rebase", "origin", "main")
        self.write(self.a, {"app.py": "import lib\n\nA = 1\nB = 5\n\n\n\n\nZ = 9\n\n\ndef late():\n    return lib.f()\n"})
        self.assertEqual(self.release(self.a, "--check", env=env)[0], 0)
        self.write(self.b, {"lib.py": "def g():\n    return 1\n"})
        self.assertEqual(self.release(self.b, "f is g", "Entwicklung: g", env=slow)[0], 0)
        long_ago(self.a)
        code, out = self.release(self.a, "late", "Bilanz: spät", env=env)
        self.assertEqual(code, 1, out); self.assertIn("app.py: lib.f", out); self.assertEqual(self.main_file("VERSION"), "1.0.4")

    def test_which_tests_differ(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("release", RELEASE)
        script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(script)
        differing = script.differing
        base = ("import os\n\nN = 3\n\n\ndef helper():\n    return N\n\n\nclass A(unittest.TestCase):\n    def setUp(self):\n        self.x = 1\n\n"
                "    def test_a(self):\n        pass\n\n    def test_b(self):\n        pass\n\n\nclass B(A):\n    def test_b(self):\n        self.x\n\n\n"
                "def test_alone():\n    helper()\n")
        for old, new, found in [
                ("", "", set()),
                ("    def test_a(self):\n        pass", "    def test_a(self):\n        self.x = 2", {("A", "test_a"), ("B", "test_a")}),       # inherited too
                ("    def test_b(self):\n        pass", "    def test_b(self):\n        self.x = 2", {("A", "test_b")}),                        # B has its own
                ("        self.x = 1", "        self.x = 2", {("A", ""), ("B", "")}),                                                       # setUp: the class
                ("    def test_a(self):\n        pass", "    def test_a(self):\n        # why\n\n        pass", set()),                        # a comment
                ("import os\n", "import os\nimport re\n\n\ndef more():\n    pass\n", set()),                                            # only new beside them
                ("import os\n", "import re\n", set()),
                ("def test_alone():\n    helper()", "def test_alone():\n    assert N", {("", "test_alone")}),
                ("def test_alone():\n    helper()", "class C(unittest.TestCase):\n    def test_c(self):\n        pass", {("C", ""), ("C", "test_c")}),
                ("N = 3", "N = 4", {("", "test_alone")}), ("    return N", "    return 7", {("", "test_alone")}),                                  # who names it, by way of a helper too
                ("def helper", "def other", {("", "test_alone")}), ("import os\n", "import os\nos.environ['X'] = '1'\n", None),
                ("def test_alone():\n    helper()", "class C(A):\n    browser = 'webkit'", None),                  # (a class that only inherits)
                ("N = 3", "N = (", None)]:
            with self.subTest(new=new):
                self.assertIn(old, base); self.assertEqual(differing(base, base.replace(old, new, 1)), found)

    def test_a_long_file_runs_in_parts_side_by_side(self):
        # a test file that took long the last time (test_update_guard alone 9 minutes, the rest side by side long done): its classes
        # in several runs side by side -- what runs is what pytest collects (a class's inherited tests too); red in one part is
        # said with its name and its failure
        state = os.path.join(self.a, ".git", "kontor-checks")
        os.makedirs(state, exist_ok=True)
        took = lambda: json.load(open(os.path.join(state, "took.json"), encoding="utf-8"))
        long_ago = lambda: json.dump(dict(took() if os.path.exists(os.path.join(state, "took.json")) else {}, test_long=400),
                                     open(os.path.join(state, "took.json"), "w", encoding="utf-8"))
        self.write(self.a, {"app.py": "A = 1\nB = 2\n", "tests/test_long.py": (
            "import unittest\n\nimport app\n\n\nclass Base(unittest.TestCase):\n    def test_a(self):\n        assert app.A == 1\n\n\n"
            "class Second(Base):\n    def test_b(self):\n        assert app.B < 9\n")})
        long_ago()
        code, out = self.release(self.a, "--check", env={"KONTOR_CHECK_JOBS": "2"})
        self.assertEqual(code, 0, out); self.assertIn("2 Läufe nebeneinander", out)
        with open(os.path.join(self.a, ".git", "kontor-release.log"), encoding="utf-8") as f:
            log = f.read()
        self.assertIn("tests/test_long.py::Second", log); self.assertIn("tests/test_long.py::Base", log)
        self.assertGreaterEqual(len(re.findall(r"^\d+ passed", log, re.M)), 3, log)   # both parts and test_rules, each its own run
        self.assertIn("2 passed", log)                                         # Second: its own test and the one it inherits
        self.assertEqual(sorted(k for k in took() if k.startswith("test_long")), ["test_long", "test_long 1/2", "test_long 2/2"])
        self.assertLess(took()["test_long"], 400)                              # the file's time: the sum of its parts
        self.write(self.a, {"app.py": "A = 1\nB = 9\n"})
        long_ago()
        code, out = self.release(self.a, "--check", env={"KONTOR_CHECK_JOBS": "2"})
        self.assertEqual(code, 1, out); self.assertRegex(out, r"Prüfung fehlgeschlagen: test_long [12]/2"); self.assertIn("test_b", out)
        long_ago()
        code, out = self.release(self.a, "--check", env={"KONTOR_CHECK_JOBS": "1"})   # one at a time: the file in one run
        self.assertEqual(code, 1, out); self.assertIn("Prüfung fehlgeschlagen: test_long\n", out)

    def test_a_long_file_is_split_by_the_times_of_its_tests(self):
        # test_update_guard's class Program, ten of the file's eleven minutes in five tests, was one run while three cores were
        # idle -- and a chat's fresh clone knew no times at all, so its first check ran the file whole. The times measured in the
        # repository say it is long and which tests are: those apart, the longest alone; each test's time kept (pytest's report),
        # and --zeiten writes this clone's over the repository's
        seed = os.path.join(self.a, ".claude", "tools", "test_times.json")
        self.write(self.a, {"tests/test_long.py": (
            "import time\nimport unittest\n\nimport app\n\n\nclass Program(unittest.TestCase):\n    def test_slow(self):\n        time.sleep(0.3)\n"
            + "".join("\n    def test_%s(self):\n        assert app.A == 1\n" % c for c in "abcd")
            + "\n\nclass Other(unittest.TestCase):\n    def test_x(self):\n        assert app.B < 9\n"),
            ".claude/tools/test_times.json": json.dumps({"runs": {"test_long": 400}, "tests": {
                "tests/test_long.py::Program::test_slow": 300, "tests/test_long.py::Program::test_a": 2}})})
        code, out = self.release(self.a, "--check", env={"KONTOR_CHECK_JOBS": "2"})
        self.assertEqual(code, 0, out); self.assertIn("2 Läufe nebeneinander", out)
        with open(os.path.join(self.a, ".git", "kontor-release.log"), encoding="utf-8") as f:
            started = [x for x in f.read().splitlines() if x.startswith("$ ") and "pytest" in x and "test_long" in x]
        self.assertEqual(len(started), 2, started)
        alone = [x for x in started if "Program::test_slow" in x]
        self.assertEqual(len(alone), 1, started)
        self.assertNotIn("Program::test_a", alone[0]); self.assertNotIn("::Other", alone[0])            # the slow one alone
        rest = [x for x in started if x not in alone][0]
        for c in "abcd":
            self.assertIn("tests/test_long.py::Program::test_%s" % c, rest)
        self.assertIn("tests/test_long.py::Other", rest)                                                  # a class that fits: whole
        own = json.load(open(os.path.join(self.a, ".git", "kontor-checks", "took-tests.json"), encoding="utf-8"))
        self.assertLess(own["tests"]["tests/test_long.py::Program::test_slow"], 5)                         # as it took here
        self.assertEqual(self.release(self.a, "--zeiten")[0], 0)
        written = json.load(open(seed, encoding="utf-8"))
        self.assertIn("test_long", written["runs"]); self.assertLess(written["runs"]["test_long"], 400)
        self.assertNotIn("tests/test_long.py::Program::test_slow", written["tests"])                       # this clone's: under a second
        self.assertEqual(written["tests"]["tests/test_long.py::Program::test_a"], 2)                       # not measured here: kept
        # without a measurement in the repository and in this clone: the file in one run, as before
        os.remove(seed); shutil.rmtree(os.path.join(self.a, ".git", "kontor-checks"))
        self.write(self.a, {"app.py": "A = 1\nB = 3\n"})
        code, out = self.release(self.a, "--check", env={"KONTOR_CHECK_JOBS": "2"})
        self.assertEqual(code, 0, out)
        with open(os.path.join(self.a, ".git", "kontor-release.log"), encoding="utf-8") as f:
            last = [x for x in f.read().splitlines() if x.startswith("$ ") and "pytest" in x and "test_long" in x][-1]
        self.assertRegex(last, r" tests/test_long\.py --junitxml=")

    def test_the_page_tests_run_here_when_the_page_changed(self):
        # 18 of 25 red runs on GitHub were the page tests, before only there: with a changed page (web/) they run here too, in a
        # browser, a class each and a big one in parts of PAGE_PART (no core waits on one long run); red under load, once more
        # alone -- green then is said, red again is red. Without a browser here, or with no page changed: as before, said
        runs = os.path.join(self.dir, "runs")
        note = "    def test_%s(self):\n        note('%s')\n"
        page = ("import os\nimport unittest\n\nimport app\n\n\ndef note(name):\n    with open(os.environ['KONTOR_RUNS'], 'a') as f:\n"
                "        f.write(name + '\\n')\n\n\nclass Big(unittest.TestCase):\n" + "".join(note % (i, "big%d" % i) for i in range(7))
                + "    def test_7(self):\n        assert app.B < 9\n        note('big7')\n\n\nclass Small(unittest.TestCase):\n"
                "    def test_once(self):                       # red the first time only, as under load\n"
                "        flag = os.environ['KONTOR_RUNS'] + '.busy'\n        if os.environ.get('KONTOR_BUSY') and not os.path.exists(flag):\n"
                "            open(flag, 'w').close()\n            raise AssertionError('busy')\n        note('small')\n")
        self.write(self.a, {"tests/test_e2e.py": page, "web/app.js": "let A = 1;\n", "node_modules/.bin/eslint": "#!/bin/sh\nexit 0\n"})
        os.chmod(os.path.join(self.a, "node_modules", ".bin", "eslint"), 0o755)                       # (a stand-in: ESLint is not what is held here)
        with open(os.path.join(self.a, ".git", "info", "exclude"), "a", encoding="utf-8") as f:
            f.write("node_modules/\n")
        env = {"KONTOR_RUNS": runs, "KONTOR_PAGE_BROWSER": "1", "KONTOR_CHECK_JOBS": "2"}
        everything = sorted(["big%d" % i for i in range(8)] + ["small"])
        code, out = self.release(self.a, "--check", env=env)
        self.assertEqual(code, 0, out); self.assertIn("Seiten-Tests im Browser hier (Chromium, 3 Läufe)", out)
        self.assertNotIn("unter Last", out); self.assertEqual(self.runs(runs), everything)              # each once
        with open(os.path.join(self.a, ".git", "kontor-release.log"), encoding="utf-8") as f:
            log = f.read()
        self.assertIn("tests/test_e2e.py::Big::test_0", log); self.assertIn("tests/test_e2e.py::Big::test_6", log)
        took = json.load(open(os.path.join(self.a, ".git", "kontor-checks", "took.json"), encoding="utf-8"))
        self.assertLessEqual({"Seiten Big 1/2", "Seiten Big 2/2", "Seiten Small"}, set(took))          # the longest first next time
        # red under load, green alone: green, and said
        self.write(self.a, {"web/app.js": "let A = 2;\n"})
        code, out = self.release(self.a, "--check", env=dict(env, KONTOR_BUSY="1"))
        self.assertEqual(code, 0, out); self.assertIn("unter Last rot, allein grün: Seiten Small", out)
        self.assertEqual(self.runs(runs), everything)
        # red alone too: red, with its name and its failure
        self.write(self.a, {"web/app.js": "let A = 3;\n", "app.py": "A = 1\nB = 9\n"})
        code, out = self.release(self.a, "--check", env=env)
        self.assertEqual(code, 1, out); self.assertIn("Prüfung fehlgeschlagen: Seiten Big 2/2", out); self.assertIn("test_7", out)
        self.assertEqual(self.runs(runs).count("big6"), 2)                                              # its part once more, alone
        # no browser here: the file as before, in one run without one -- said, with how to get one
        self.write(self.a, {"web/app.js": "let A = 4;\n", "app.py": "A = 1\nB = 2\n"})
        code, out = self.release(self.a, "--check", env=dict(env, KONTOR_PAGE_BROWSER="0"))
        self.assertEqual(code, 0, out); self.assertIn("Chromium startet hier nicht", out); self.assertNotIn("Seiten-Tests im Browser hier", out)
        self.assertEqual(self.runs(runs), everything)
        # published, then a change that leaves the page as it is: no browser for them here
        self.assertEqual(self.release(self.a, "pages", "Entwicklung: Seiten", "--by", "Claude X: l", env=env)[0], 0)
        self.runs(runs)
        self.write(self.a, {"app.py": "A = 1\nB = 3\n"})
        code, out = self.release(self.a, "--check", env=env)
        self.assertEqual(code, 0, out); self.assertIn("Seiten-Tests im Browser: auf GitHub", out); self.assertNotIn("Chromium startet", out)
        self.assertEqual(self.runs(runs), everything)

    def test_a_running_check_runs_to_its_end_when_main_moves(self):
        # main moved while the check still ran (exit 5, called again): the work went onto the newer main at once and the check
        # began anew -- now it runs to its end, then only what the newer versions touch is checked again
        runs, gate, s = os.path.join(self.dir, "runs"), os.path.join(self.dir, "gate"), self.clone("s")
        env = {"KONTOR_RUNS": runs, "KONTOR_GATE": gate}
        slow = self.marking("slow", ["time", "app"]) + ("    for _ in range(900):\n        if os.path.exists(os.environ['KONTOR_GATE']):\n"
                                                         "            break\n        time.sleep(0.1)\n    assert app.A == 1\n")
        self.write(s, {"other.py": "C = 1\n", "tests/test_slow.py": slow})
        open(gate, "w").close()
        self.assertEqual(self.release(s, "slow", "Entwicklung: langsam", "--by", "Claude S: l", env=env)[0], 0)
        for d in (self.a, self.b):
            self.git(d, "pull", "-q", "--rebase", "origin", "main")
        os.remove(gate); self.runs(runs)
        self.write(self.a, {"app.py": "A = 1\nB = 7\n"})
        code, out = self.release(self.a, "seven", "Bilanz: sieben", "--by", "Claude X: l", env=dict(env, KONTOR_RELEASE_WAIT="3"))
        self.assertEqual(code, 5, out); self.assertIn("läuft noch", out)
        self.write(self.b, {"other.py": "C = 3\n"})
        self.assertEqual(self.release(self.b, "c three", "Entwicklung: c", "--by", "Claude Y: l", env=env)[0], 0)
        code, out = self.release(self.a, "seven", "Bilanz: sieben", env=dict(env, KONTOR_RELEASE_WAIT="3"))
        self.assertEqual(code, 5, out); self.assertIn("läuft zu Ende", out)
        open(gate, "w").close()
        code, out = self.release(self.a, "seven", "Bilanz: sieben", env=env)
        self.assertEqual(code, 0, out); self.assertIn("1.0.3 veröffentlicht", out); self.assertIn("nur nachgeprüft", out)
        # once: no second check beside the first, and the newer version does not touch test_slow -- not again after it
        self.assertEqual(self.runs(runs), ["slow"])
        self.assertEqual((self.main_file("app.py"), self.main_file("other.py")), ("A = 1\nB = 7", "C = 3"))

    def test_the_state_reckoned_at_the_same_time_is_the_same(self):
        # the check in the background ends while a new call reckons the state: one shared copy of the index, written by the one
        # while the other read it, gave another key -- "Dateien während der Prüfung geändert" for files nobody had touched
        self.write(self.a, {"app.py": "A = 1\nB = 9\n", "new.py": "N = 1\n"})
        reckon = ("import importlib.util, sys\nspec = importlib.util.spec_from_file_location('release', sys.argv[1])\n"
                  "m = importlib.util.module_from_spec(spec)\nspec.loader.exec_module(m)\n"
                  "print(' '.join(sorted({m.files_key([], ['new.py'])[0] for _ in range(25)})))\n")
        script = os.path.join(self.dir, "reckon.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(reckon)
        ps = [subprocess.Popen([sys.executable, script, os.path.join(self.a, ".claude", "tools", "release.py")], cwd=self.a, env=ENV,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(5)]
        keys = set()
        for p in ps:
            o, e = p.communicate(timeout=120)
            self.assertEqual(p.returncode, 0, e)
            keys.update(o.split())
        self.assertEqual(len(keys), 1, keys)
        self.assertEqual(sorted(os.listdir(os.path.join(self.a, ".git", "kontor-checks"))), [])     # each copy taken away again


class Affected(unittest.TestCase):
    """tests/affected.py: which test files a change touches -- what reads a file runs with it (release.py runs only these, the
    whole suite on GitHub when the version is out already)."""

    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("affected", AFFECTED)
        self.A = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.A)

    def named(self, *files):
        return {t[len("tests/test_"):-3] for t in self.A.affected(list(files))}

    def test_what_reads_a_file_runs_with_it(self):
        self.assertLessEqual({"rules", "security", "update_guard"}, self.named("src/moneymoney/mm_bridge.jxa"))       # test_rules.WritePathTests reads the bridge
        self.assertLessEqual({"security", "update_guard"}, self.named("src/access/touchid.swift"))
        self.assertLessEqual({"e2e", "tour", "rules", "passkeys", "update_guard", "netlog", "findable", "components"}, self.named("web/app.js"))
        self.assertLessEqual({"cashflow", "categories", "rules"}, self.named("web/i18n.js"))
        mine = {"hooks"}                                                                                             # (this file names them: here)
        self.assertEqual(self.named("tests/assistant_eval/tasks.json") - mine, {"assistant_eval", "accounting"})      # (test_accounting reads the documents beside it; its key never hit: tests/ was handled before it)
        self.assertEqual(self.named("tests/assistant_eval/docs/bwa_2026_10.txt") - mine, {"assistant_eval", "accounting"})
        self.assertIn("findable", self.named("tests/search_words.json"))
        self.assertLessEqual({"findable", "rules"}, self.named("docs/help.de.md")); self.assertLessEqual({"findable", "rules"}, self.named("docs/help.en.md"))
        self.assertEqual(self.named(".gitignore"), {"python"}); self.assertEqual(self.named("docs/rules/tests.md"), {"rules"})
        self.assertIn("python", self.named("install.sh"))
        self.assertLessEqual({"hooks"}, self.named(".claude/settings.json") & self.named(".githooks/pre-push") & self.named(".claude/tools/release.py"))
        self.assertLessEqual({"workflows", "hooks"}, self.named(".github/workflows/nightly.yml"))
        self.assertLessEqual({"workflows"}, self.named("tests/conftest.py"))
        self.assertLessEqual({"assistant", "worlds", "fuzz"}, self.named("tests/fixtures.py"))                         # a helper: who uses it
        self.assertLessEqual({"cashflow", "fuzz", "security", "update_guard"}, self.named("src/finance/core.py"))      # it starts a program: what an update would report
        self.assertEqual(self.named("tests/test_tables.py"), {"tables"})
        self.assertEqual(self.named("nothing/known.txt"), {"rules"}); self.assertEqual(self.named(), {"rules"})
        # this file builds its own VERSION, changelog and rules in throwaway clones -- it takes minutes and reads none of these
        self.assertEqual(self.named("CLAUDE.md") | self.named("VERSION") | self.named("CHANGELOG.md") | self.named("ROADMAP.md"), {"rules"})
        self.assertEqual(self.A.affected(["web/app.js", "docs/help.de.md"]), sorted(self.A.affected(["web/app.js", "docs/help.de.md"])))
        for names in self.A.TEXTS.values():
            for name in names:
                self.assertTrue(os.path.isfile(os.path.join(os.path.dirname(AFFECTED), name)), name)

    def test_every_test_that_opens_a_file_of_the_page_is_named(self):
        here = os.path.dirname(AFFECTED)
        files = sorted(f for f in os.listdir(os.path.join(here, "..", "web")) if not f.startswith("."))
        opens = re.compile(r"""["']web["'],\s*["'](?:%s|\*)["']""" % "|".join(map(re.escape, files)))
        found = set()
        for name in sorted(os.listdir(here)):
            if re.fullmatch(r"test_\w+\.py", name) and name != "test_hooks.py":       # (this file: made-up pages in throwaway clones)
                with open(os.path.join(here, name), encoding="utf-8") as f:
                    if opens.search(f.read()):
                        found.add(name)
        self.assertGreater(len(found), 8)
        self.assertEqual(sorted(found - set(self.A.TEXTS["web/"])), [], "a test reads a file of web/: name it in affected.TEXTS")


class ShellLines(unittest.TestCase):
    """How the guard reads a shell line (guard._commands, git_calls): the words of each command with the quotes resolved --
    a call of git is found wherever it stands, the same words in a quoted text are none."""

    def test_commands_and_calls(self):
        g = guard_module()
        self.assertEqual(g._commands("cd a && git -C 'my repo' push origin \"HEAD:main\" 2>&1 | tail -3   # git push -f"),
                         [["cd", "a"], ["git", "-C", "my repo", "push", "origin", "HEAD:main"], ["tail", "-3"]])
        self.assertEqual(g._commands("a > out.txt 2>> err.txt < in.txt &> all.txt; b &\nc \\\n  d"), [["a"], ["b"], ["c", "d"]])
        self.assertEqual(g._commands("echo 'it''s; not | split' \"a \\\"b\\\" $(git rev-parse HEAD) c\" x#y"),
                         [["git", "rev-parse", "HEAD"], ["echo", "its; not | split", 'a "b" $() c', "x#y"]])
        self.assertEqual(g._commands("sudo bash -lc 'cd x; git status' && eval \"git log\""),
                         [["cd", "x"], ["git", "status"], ["sudo", "bash", "-lc", "cd x; git status"], ["git", "log"], ["eval", "git log"]])
        self.assertEqual(g._commands("echo \"open ' quote\" 'and \" this'; echo \"never closed ; git status"), [["echo", "open ' quote", 'and " this'], ["echo", "never closed ; git status"]])
        self.assertEqual(g._commands(""), []); self.assertEqual(g._commands("   # only a comment"), [])
        self.assertEqual(g._commands("(a; (b)); x=$( (c) | d ) e `f \\`g\\`` $((1+2))"), [["a"], ["b"], ["c"], ["d"], ["f", "`g`"], ["1+2"], ["x=$()", "e", "$()", "$()"]])
        # the lines of a here-document are what is written, not commands -- a commit message, a file; read by a shell they are
        note = "it's said: git push origin HEAD:main (never --force)\n"
        self.assertEqual(g._commands("cat > notes.md <<'EOF'\n" + note + "EOF\ngit status"), [["cat"], ["git", "status"]])
        self.assertEqual(g._commands("cat <<-EOF >> f; echo a\n\t" + note + "\tEOF\necho b <<< 'c d'"), [["cat"], ["echo", "a"], ["echo", "b"]])
        self.assertEqual(g._commands("git commit -q -m \"$(cat <<'EOF'\n" + note + "\n(see \"the rules\")\nEOF\n)\" && git log -1"),
                         [["cat"], ["git", "commit", "-q", "-m", "$()"], ["git", "log", "-1"]])
        self.assertEqual(g._commands("bash -e <<EOF\ncd x && git status\nEOF\nls"), [["bash", "-e"], ["cd", "x"], ["git", "status"], ["ls"]])
        self.assertEqual(g._commands("cat <<'A' | sh\ngit status\nA\n"), [["cat"], ["sh"], ["git", "status"]])
        self.assertEqual(g._commands("cat <<A <<'B C'\none\nA\ntwo\nB C\nls"), [["cat"], ["ls"]])
        # `<<<` hands a word over, `<<` in (( )) shifts: neither begins a here-document -- and one whose end mark never comes is
        # none either: every line after it is read (a here-string, and nothing after it was: found by the second review)
        self.assertEqual(g._commands('read p q <<< "1 2"\ngit status\ngit log -1'), [["read", "p", "q"], ["git", "status"], ["git", "log", "-1"]])
        self.assertEqual(g._commands("read p <<<word; cat 0<<< 'a b'\ngit status"), [["read", "p"], ["cat"], ["git", "status"]])
        self.assertEqual(g._commands("(( n = 1 << 4 ))\ngit status"), [["n", "=", "1"], ["git", "status"]])
        self.assertEqual(g._commands("x=$((1 << 4)); y=$(( (2 << 1) + 1 ))\ngit status"), [["1"], ["x=$()"], ["2"], ["+", "1"], ["y=$()"], ["git", "status"]])
        self.assertEqual(g._commands("cat <<EOF\nnever ended; git status"), [["cat"], ["never", "ended"], ["git", "status"]])
        self.assertEqual(g._commands("let 'x = 1 << 4'; cat <<EOF | wc -l\none\nEOF\ngit status"), [["let", "x = 1 << 4"], ["cat"], ["wc", "-l"], ["git", "status"]])
        # $'...': a backslash guards the next character -- \' is an apostrophe in the text, not its end (the guard read nothing
        # after it: the third review); \n, \x67 and \147 are what they stand for; $"..." is double quotes
        self.assertEqual(g._commands("git commit -q -m $'fix: don\\'t round twice' && git status\ngit log -1"),
                         [["git", "commit", "-q", "-m", "fix: don't round twice"], ["git", "status"], ["git", "log", "-1"]])
        self.assertEqual(g._commands("echo $'a\\tb\\\\' $'\\x67\\151t' x$'y'z \"$'no'\" $\"it is\" 'a'$'\\''b; ls"), [["echo", "a\tb\\", "git", "xyz", "$'no'", "it is", "a'b"], ["ls"]])
        self.assertEqual(g._commands("echo $'never closed\\' ; git status"), [["echo", "never closed' ; git status"]])
        # the end mark of a here-document written in pieces is the mark without its quotes; with no quote in it the shell runs
        # the $( ) and backticks of its lines -- with one, they are text
        self.assertEqual(g._commands('cat <<E"O"F\nit\'s text\nEOF\ngit status'), [["cat"], ["git", "status"]])
        self.assertEqual(g._commands("cat <<\\EOF > f\n$(git log)\nEOF\nls"), [["cat"], ["ls"]])
        self.assertEqual(g._commands("cat > f <<EOF\nat $(git rev-parse HEAD), `date`, \\$(no) and it's fine\nEOF\nls"), [["cat"], ["git", "rev-parse", "HEAD"], ["date"], ["ls"]])
        # a shell's line: after -c and its other options, as a here-string, split by env -S
        self.assertEqual(g._commands("bash -c -- 'git status'; sh -o errexit -ec 'ls'; bash <<< 'git log'; env -S 'git diff' x; bash script.sh"),
                         [["git", "status"], ["bash", "-c", "--", "git status"], ["ls"], ["sh", "-o", "errexit", "-ec", "ls"], ["git", "log"], ["bash"],
                          ["git", "diff", "x"], ["env", "-S", "git diff", "x"], ["bash", "script.sh"]])
        # what stands in a $( ) is kept with the word it fills
        (words,) = [w for w in g._commands("git reset --soft \"$(git merge-base HEAD origin/main)\"") if w[1] == "reset"]
        self.assertEqual((words[-1], [list(c) for c in words[-1].inner]), ("$()", [["git", "merge-base", "HEAD", "origin/main"]]))
        # the program a command runs: after VAR=... and after the words that run or introduce another command, with their options
        ran = lambda line: [(w + [None])[g._program(w)] for w in g._commands(line)]            # noqa: E731
        self.assertEqual(ran("sudo -u me git push; timeout -k 5 60 git push; X=1 Y=2 env -i Z=3 /usr/bin/git push; while ! git push; do sleep 1; done"),
                         ["git", "git", "/usr/bin/git", "git", "sleep", "done"])
        self.assertEqual(ran("nice -n 5 xargs -I {} git push {}; sudo -n git push; exec -a x git push; time -p git push; { git push; }"), ["git"] * 5 + ["}"])
        self.assertEqual(ran("sudo --user me git push; env --unset X git push; coproc git push; timeout --kill-after 5 60 git push; sudo --preserve-env git push; sudo -- git push"),
                         ["git"] * 6)
        self.assertEqual(ran("for i in 1 2; do echo git push; done; if true; then echo git push; fi; time grep -rn git push docs; X=1 echo git; sudo -E grep git x; env"),
                         ["for", "echo", "done", "true", "echo", "fi", "grep", "echo", "grep", None])
        self.assertEqual(g.git_calls("for i in 1 2; do echo git push; done; if true; then echo git push origin HEAD:main; fi; time grep -rn git push docs"), [])
        calls = g.git_calls("cd /x/y; VAR=1 env /usr/bin/git -c a=b -C sub --no-pager -c c.d=e push -q origin HEAD:main; git --git-dir=/r/.git status", "/cwd")
        self.assertEqual([tuple(c) for c in calls], [("push", ["-q", "origin", "HEAD:main"], ["a=b", "c.d=e"], "/x/y/sub", ["VAR=1"]),
                                                     ("status", [], [], "/r", [])])
        self.assertEqual([c.dir for c in g.git_calls("cd $WHERE && git status; cd rel; git -C .. log", "/cwd")], ["/cwd", "/cwd"])
        self.assertEqual([(c.sub, c.args) for c in g.git_calls("git stash push -m 'git push'; git; apt-get install -y git")], [("stash", ["push", "-m", "git push"])])
        self.assertEqual(g._specs(g.git_calls("git push -o ci.skip --repo x origin +a:b c")[0]), ["+a:b", "c"])


class AddedParts(unittest.TestCase):
    """What a version put into a line, as the lock looks for it in the work pushed (guard._added_parts)."""

    def test_parts(self):
        g = guard_module()
        self.assertEqual(g._added_parts([], "a brand new line"), ["a brand new line"])                         # new: all of it
        self.assertEqual(g._added_parts(["MINUTES = 30  # idle"], "MINUTES = 45  # idle"), ["MINUTES = 45  # idle"])   # a figure: with words around it
        self.assertEqual(g._added_parts(["x = 1"], "something else entirely, long"), ["something else entirely, long"])  # not alike: a new line
        long = "Kontor liest die Daten aus MoneyMoney und rechnet daraus die Bilanz je Bereich"
        self.assertEqual(g._added_parts([long], long + " und den Cashflow."), ["Bereich und den Cashflow."])
        self.assertEqual(g._added_parts([long], long.replace("die Daten ", "")), ["Kontor liest aus MoneyMoney"])    # taken out: the words that meet


if __name__ == "__main__":
    unittest.main()
