"""Briefing for the parallel chats (SessionStart and UserPromptSubmit hook; by hand: python3 .claude/hooks/briefing.py):
what the other chats have published on main since this clone last looked -- versions, files touched, overlap with this
clone's own work, and the state of the tests on GitHub. It only reads from GitHub; locally it fast-forwards a clone that
has nothing of its own and turns on the push check (.githooks/pre-push), and touches nothing else. As a hook it says nothing while nothing changed, and never blocks: any
failure ends silently."""
import datetime
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OWN = {"VERSION", "CHANGELOG.md"}       # every version changes these: no sign of overlapping work
SHOWN = 12                              # newest foreign versions listed


def run(cmd, timeout=20):
    try:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout.rstrip()
    except Exception:
        return 1, ""


def git(*args, timeout=20):
    return run(["git"] + list(args), timeout)


def chat(body):
    """The last four characters of the session link in a commit message: enough to tell the chats apart."""
    m = re.search(r"session_(\w+)", body or "")
    return "Chat …" + m.group(1)[-4:] if m else ""


def foreign_commits():
    """What main has and this clone does not, oldest first: (short hash, subject, chat, files)."""
    code, out = git("log", "--reverse", "--name-only", "--format=%x1e%h%x1f%s%x1f%b%x1f", "HEAD..origin/main")
    if code != 0:
        return []
    res = []
    for rec in out.split("\x1e"):
        parts = rec.split("\x1f")
        if len(parts) < 4:
            continue
        files = [f for f in parts[3].split("\n") if f.strip()]
        res.append((parts[0].strip(), parts[1].strip()[:90], chat(parts[2]), files))
    return res


def own_files():
    """Files this clone has changed against the point where it left main (committed or not), and new ones."""
    files = set()
    code, base = git("merge-base", "HEAD", "origin/main")
    if code == 0 and base:
        files.update(f for f in git("diff", "--name-only", base)[1].split("\n") if f)
    for line in git("status", "--porcelain")[1].split("\n"):
        if line[3:].strip():
            files.add(line[3:].strip().split(" -> ")[-1])
    return files - OWN


def saved_work():
    """The unfinished work this session saved on GitHub (release.py --sichern) and this clone does not hold: a line how to take
    it up again. Only the branch the clone is on -- another chat's is its own."""
    name = git("symbolic-ref", "-q", "--short", "HEAD")[1]
    if not re.fullmatch(r"claude/[\w.-]+", name) or not git("ls-remote", "origin", "refs/heads/" + name, timeout=10)[1]:
        return ""
    if git("fetch", "-q", "origin", "refs/heads/" + name, timeout=20)[0] != 0:
        return ""
    tip = git("rev-parse", "FETCH_HEAD")[1]
    base = git("merge-base", tip, "origin/main")[1]
    if not base or git("diff", "--quiet", base, tip)[0] != 1 or git("merge-base", "--is-ancestor", tip, "HEAD")[0] == 0 or tip == git("rev-parse", "-q", "--verify", "refs/kontor/saved")[1]:
        return ""                       # (nothing in it, taken up already, or saved from here)
    files = [f for f in git("diff", "--name-only", base, tip)[1].split("\n") if f]
    return ("Auf GitHub liegt der Zwischenstand dieser Sitzung (%s, %d %s, ungeprüft: %s%s) – weiter damit, vor allem anderen (Eigenes erst committen): `git fetch origin %s && git merge --no-edit FETCH_HEAD`."
            % (name, len(files), "Datei" if len(files) == 1 else "Dateien", ", ".join(files[:6]), " …" if len(files) > 6 else "", name))


NIGHT_TESTS = ("tests/test_fuzz.py tests/test_cashflow.py tests/test_scenarios.py tests/test_worlds.py tests/test_rule_worlds.py tests/test_valuation.py tests/test_categories.py "
               "tests/test_accounting.py tests/test_open_items.py tests/test_statement.py tests/test_figures.py "
               "tests/test_clickpaths.py tests/test_data_worlds.py tests/test_sequences.py tests/test_settings_values.py tests/test_attacks.py tests/test_passkeys.py tests/test_harden.py tests/test_receipt_text.py tests/test_letters.py tests/test_growth.py tests/test_einvoice_read.py tests/test_vat_rent.py tests/test_setup.py")      # what nightly.yml runs (fixed + new cases)

# (one line each from here on: two chats that add a file at the same time do not meet in one line)
NIGHT_TESTS += " tests/test_area_report.py"
NIGHT_TESTS += " tests/test_arrears.py"
NIGHT_TESTS += " tests/test_warehouse.py"
NIGHT_TESTS += " tests/test_quick_find.py"
NIGHT_TESTS += " tests/test_partners.py"
NIGHT_TESTS += " tests/test_distributions.py"
NIGHT_TESTS += " tests/test_reminders.py"
NIGHT_TESTS += " tests/test_assistant.py"
NIGHT_TESTS += " tests/test_mm_plist.py"
NIGHT_TESTS += " tests/test_category_rules.py"
NIGHT_TESTS += " tests/test_receipt_rules.py tests/test_examples.py"
NIGHT_TESTS += " tests/test_history_import.py"
NIGHT_TESTS += " tests/test_planted.py"
NIGHT_TESTS += " tests/test_journal.py"
NIGHT_TESTS += " tests/test_rules.py"
NIGHT_TESTS += " tests/test_notations.py"
NIGHT_TESTS += " tests/test_made.py"
NIGHT_TESTS += " tests/test_e2e.py"


def tests_on_github():
    """One line on the tests of the newest versions on main and of the last night's run, and a key that changes when they turn
    red or green again."""
    url = git("remote", "get-url", "origin")[1]
    m = re.search(r"([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", url)
    if not m or "://" not in url and "@" not in url:     # a folder as origin (tests): nothing to ask GitHub
        return "", ""

    def runs(path):
        code, out = run(["gh", "api", "repos/%s/%s/actions/%s" % (m.group(1), m.group(2), path)], 8)
        if code != 0:                   # no gh or not signed in: the repository is public, GitHub answers without it too
            try:
                import urllib.request
                req = urllib.request.Request("https://api.github.com/repos/%s/%s/actions/%s" % (m.group(1), m.group(2), path),
                                             headers={"Accept": "application/vnd.github+json", "User-Agent": "kontor-briefing"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    out = r.read().decode("utf-8")
            except Exception:
                return None
        try:
            return json.loads(out).get("workflow_runs") or []
        except (ValueError, AttributeError):
            return None
    push = runs("runs?branch=main&event=push&per_page=8")
    if push is None:                    # said, never silent: a red run must not go unnoticed
        return ("Tests auf GitHub: nicht erreichbar (weder `gh` noch GitHubs Schnittstelle) – von Hand: "
                "`gh run list -R %s/%s -L 3`" % (m.group(1), m.group(2))), "github-unreachable"
    night = runs("workflows/nightly.yml/runs?branch=main&per_page=5") or []
    since = lambda iso: git("log", "--since=" + iso, "--format=%s%x1f%b%x1e", "origin/main")[1] if iso else ""
    who = lambda sha: chat(git("log", "-1", "--format=%b", sha)[1])
    return ci_summary(push, night, since, who, datetime.datetime.now(datetime.timezone.utc))


def _ver(text):
    m = re.match(r"\s*(\d+)\.(\d+)\.(\d+)", text or "")
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def ci_summary(push, night, since, who, now=None):
    """The line and its key from GitHub's runs: push = the runs of the newest versions on main (newest first), night = those of
    nightly.yml (newest first); since(iso) = subjects and bodies of the commits on main since then, who(sha) = the chat of a
    commit. A red run -- of a version or of the night -- is fixed by the next chat that sees it (the chat that pushed does not
    wait for GitHub): "fix ci" / "fix nightly" in the fix's commit subject marks it, so the others leave it. With `now` (aware):
    a night that did not run (GitHub's schedule: 3:05 German time, often hours late, now and then left out) is said, not left
    behind an old run."""
    name = lambda r: str(r.get("display_title") or "").split(":")[0][:20] or str(r.get("head_sha"))[:7]
    # a run that timed out or was cancelled counts as red too (named), as for the night: a version must not read "green" behind it
    done = [r for r in push if r.get("status") == "completed" and r.get("conclusion") not in (None, "skipped", "neutral")]
    parts, keys = [], []
    if push and push[0].get("status") != "completed":
        parts.append("läuft für %s" % name(push[0]))
    if done and done[0]["conclusion"] == "success":
        parts.append("%s grün" % name(done[0]))
    elif done:
        first = done[0]
        for r in done:                  # the oldest red one of the streak: the version that broke it
            if r["conclusion"] == "success":
                break
            first = r
        w, sha = who(str(first.get("head_sha"))), str(first.get("head_sha"))[:7]
        # the commits since then come newest first: the newest fix counts (a second one, while the first stayed red)
        fix = [c.split("\x1f") for c in since(str(first.get("created_at") or "")).split("\x1e") if "fix ci" in c.split("\x1f")[0].lower()]
        fixed = fix[0][0].strip().split(":")[0] if fix else ""
        if fixed and _ver(name(done[0])) < _ver(fixed):           # the fix's own run not done yet
            keys.append("red-fixed " + sha)
            parts.append("rot seit %s, behoben in %s%s – dessen Lauf läuft" % (name(first), fixed,
                         " (%s)" % chat(fix[0][1]) if len(fix[0]) > 1 and chat(fix[0][1]) else ""))
        else:
            run_id = str(first.get("id") or "<id>")
            keys.append("red " + sha)
            parts.append("ROT%s seit %s%s – behebe es jetzt als eigene Version, vor der eigenen Aufgabe, Commit-Betreff mit „fix ci“ "
                         "(`release.py \"fix ci: …\" …`), damit die anderen Chats es liegen lassen (ein anderer war schneller: eigene "
                         "Korrektur verwerfen). Fehler: `gh run view %s --log-failed | grep -E 'FAILED|Error' | head -30`; nur die "
                         "Umgebung ausgefallen (Download, Spiegel, Einrichten): `gh run rerun %s --failed`"
                         % ("" if first["conclusion"] == "failure" else " (%s)" % first["conclusion"], name(first),
                            " (%s)" % w if w else "", run_id, run_id))
    nd = [r for r in night if r.get("status") == "completed" and r.get("conclusion") not in (None, "skipped", "neutral")]
    if nd:
        r = nd[0]
        ver = str((r.get("head_commit") or {}).get("message") or "").split(":")[0][:20] or str(r.get("head_sha"))[:7]
        if r["conclusion"] == "success":
            parts.append("Nachtlauf (Zufallsfälle) für %s grün" % ver)
        else:
            # only a fix once the night was over: one while it ran saw the jobs done by then, not what the others found (a fix
            # of one job read as the whole night fixed)
            fix = [c.split("\x1f") for c in since(str(r.get("updated_at") or r.get("created_at") or "")).split("\x1e") if "fix nightly" in c.split("\x1f")[0].lower()]
            if fix:
                keys.append("night-fixed %s" % r.get("id"))
                parts.append("Nachtlauf für %s rot, behoben in %s%s – die nächste Nacht prüft es" % (ver, fix[0][0].strip().split(":")[0],
                             " (%s)" % chat(fix[0][1]) if len(fix[0]) > 1 and chat(fix[0][1]) else ""))
            else:
                keys.append("night-red %s" % r.get("id"))
                parts.append("Nachtlauf (Zufallsfälle) für %s ROT%s – gehört zu keiner Version: behebe es jetzt als eigene "
                             "Version, Commit-Nachricht mit „fix nightly“ (`X.Y.Z: fix nightly: …`), damit die anderen Chats es "
                             "liegen lassen. Fehler: `gh run view %s --log-failed | tail -80`; der Fall („seed …“) einzeln: "
                             "`KONTOR_FUZZ_SEED=<Nummer>`, ein neuer (ab 1000000) danach in FOUND (tests/fixtures.py); nachprüfen: "
                             "`KONTOR_FUZZ_SEEDS=1000 KONTOR_CLICK_SEEDS=40 TZ=Europe/Berlin python3 -m pytest -q <Datei des roten Jobs: %s>`"
                             % (ver, "" if r["conclusion"] == "failure" else " (%s)" % r["conclusion"], r.get("id"), NIGHT_TESTS))
    created = lambda r: datetime.datetime.fromisoformat(str(r.get("created_at") or "").replace("Z", "+00:00"))
    try:
        late = now and night and now - created(night[0]) > datetime.timedelta(hours=36)     # a day and GitHub's delay (up to 9 h)
    except (ValueError, TypeError):
        late = False
    if late:
        keys.append("night-missing %s" % night[0].get("id"))
        parts.append("Nachtlauf fehlt – zuletzt gelaufen am %s; GitHubs Zeitplan (3:05 deutscher Zeit, `.github/workflows/nightly.yml`) "
                     "hat ihn ausgelassen: von Hand GitHub → Actions → Nachtlauf → „Run workflow“ (startet sofort)"
                     % created(night[0]).strftime("%d.%m."))
    if not parts:
        return "", ""
    return "Tests auf GitHub: " + "; ".join(parts), " ".join(keys) or "ok"


def main() -> int:
    hook = "hook" in sys.argv[1:]
    if hook:
        try:
            sys.stdin.read()            # the hook's input is not needed
        except Exception:
            pass
    if git("rev-parse", "--git-dir")[0] != 0:
        return 0
    if os.path.isfile(os.path.join(ROOT, ".githooks", "pre-push")) and git("config", "core.hooksPath")[1] != ".githooks":
        git("config", "core.hooksPath", ".githooks")     # the push check against undoing other chats' versions
    # a shallow clone (cloud sessions) too: without --depth the new commits join the history the clone has -- with it the
    # history was cut anew below main, and after more foreign versions than that the own work had no common commit with main
    # left (release.py then found "nothing to publish")
    fetched = git("fetch", "-q", "origin", "main", timeout=20)[0] == 0
    code, remote = git("rev-parse", "origin/main")
    if code != 0:
        return 0
    apart = ""
    if git("rev-parse", "--is-shallow-repository")[1] == "true" and git("merge-base", "HEAD", "origin/main")[0] != 0:
        for _ in range(2):              # cut apart before: fetch deeper, as far as the hook's time allows
            if git("fetch", "-q", "--deepen=200", "origin", "main", timeout=10)[0] != 0 or git("merge-base", "HEAD", "origin/main")[0] == 0:
                break
        if git("merge-base", "HEAD", "origin/main")[0] != 0:
            apart = ("Dieser flache Klon hat keinen gemeinsamen Stand mit main mehr – vor dem Veröffentlichen mehr Geschichte holen: "
                     "`git fetch --deepen=200 origin main` (wiederholen, oder `git fetch --unshallow origin main`).")
    if not fetched and not hook:
        print("GitHub nicht erreichbar – Stand vom letzten Holen.")
    version = git("show", "origin/main:VERSION")[1] or "?"
    mine = git("show", "HEAD:VERSION")[1] or "?"
    ci, ci_key = tests_on_github()
    state_file = os.path.join(ROOT, git("rev-parse", "--git-dir")[1], "kontor-briefing")
    state = ("%s %s%s" % (remote, ci_key, " apart" if apart else "")).strip()
    if hook:
        try:
            with open(state_file, encoding="utf-8") as f:
                if f.read().strip() == state:
                    return 0            # nothing new since the last briefing
        except OSError:
            pass
    saved = saved_work()
    foreign = foreign_commits()
    ahead = git("rev-list", "--count", "origin/main..HEAD")[1]
    ahead = int(ahead) if ahead.isdigit() else 0
    dirty = bool(git("status", "--porcelain")[1])
    lines = ["Kontor-Lagebild: main steht bei %s." % version]
    if foreign:
        lines[0] += " Neu von anderen Chats (du: %s):" % mine
        if len(foreign) > SHOWN:
            lines.append("- … %d ältere" % (len(foreign) - SHOWN))
        for h, subject, who, files in foreign[-SHOWN:]:
            shown = [f for f in files if f not in OWN]
            lines.append("- %s%s · %s" % (subject, " · " + who if who else "", ", ".join(shown[:8]) + (" …" if len(shown) > 8 else "")))
        if not ahead and not dirty and git("symbolic-ref", "--short", "HEAD")[1] == "main" \
                and git("merge", "-q", "--ff-only", "origin/main")[0] == 0:
            lines.append("Dein Klon hatte nichts Eigenes und steht jetzt auf %s – vorher gelesene Dateien aus der Liste neu lesen." % version)
        else:
            touched = set(f for c in foreign for f in c[3])
            both = sorted(own_files() & touched)
            if both:
                lines.append("Überschneidung mit deiner Arbeit: %s – die fremden Änderungen dort erst lesen "
                             "(`git diff HEAD...origin/main -- <Datei>`)." % ", ".join(both[:10]))
            lines.append("Jetzt daraufsetzen, bevor du weiterarbeitest (je früher, desto kleiner der Konflikt): eigene Änderungen "
                         "lokal committen, dann `git pull --rebase origin main`; nach dem Rebase die betroffenen Tests.")
    elif not hook:
        lines[0] += " Dein Klon ist auf dem Stand%s." % (" (mit eigener Arbeit)" if ahead or dirty else "")
    if ci:
        lines.append(ci)
    if apart:
        lines.append(apart)
    if saved:
        lines.append(saved)
    if hook and len(lines) == 1 and not ci:
        pass                            # only the version, and it is the clone's own: not worth a line
    else:
        print("\n".join(lines))
    try:
        with open(state_file, "w", encoding="utf-8") as f:
            f.write(state)
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
