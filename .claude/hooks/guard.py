"""Guard rails for Claude working on Kontor (PreToolUse hook, asked for every tool): on the user's Mac -- whatever tool
reaches it (a tool of an attached machine, or any tool sent there with `_host`) -- never touch Kontor's data folder or
MoneyMoney's own data, never use MoneyMoney's transfer commands (mac_problem: the folder however it is written or put together
from the call's fields); nowhere force-push or delete main, switch the push check off or go around it
(command_problem: read from the words of the shell line, however the call is written -- git -c ..., env ..., /usr/bin/git,
bash -c ...); never read a big text file whole (read_check: find the place, then a range -- what is read is paid again at every
later step); and before every push the version chain (push_check): what goes to main sits on the newest main and is one version
after another -- each commit raises VERSION, keeps every version section of the changelog and heads it with its own version
--, and no line of a newer version is lost; no `git reset` that sets the files on a commit outside their own history
(reset_check). Exit code 2 blocks the call and tells Claude why; anything else lets the normal flow go on. A guard rail, not a
sandbox: what holds for every push, however it is started, is .githooks/pre-push -- Git itself calls it, and it asks
pushed_problem here.

By hand / on GitHub: python3 .claude/hooks/guard.py chain <before> <after> -- the same version chain for the commits pushed.
The chain also checks the top changelog heading's time against the commit's own time: chats have no clock and guessed it, up
to 29 minutes ahead (3.17.30) -- release.py writes it from the clock."""
import json
import sys

REMOTE = "mcp__remote-devices__"        # the tools of a machine attached to the session (the user's Mac)


def has_rules(data) -> bool:
    """A call the guard has a rule for: a shell line (whatever the tool that runs it is called) or a file read here, or anything
    that goes to the user's Mac."""
    tool, given = str(data.get("tool_name") or ""), data.get("tool_input")
    return tool in ("Bash", "Read") or tool.startswith(REMOTE) or bool(isinstance(given, dict) and (given.get("_host") or isinstance(given.get("command"), str)))


ASKED = None
if __name__ == "__main__" and sys.argv[1:2] != ["chain"]:
    # As the hook it is asked for every tool (settings.json: matcher `.*` -- no tool that reaches the Mac gets by for want of
    # its name in a list). A call it has no rule for ends here, before anything more is loaded: it costs the start of Python.
    try:
        ASKED = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    if not isinstance(ASKED, dict) or not has_rules(ASKED):
        sys.exit(0)

import collections      # noqa: E402
import datetime         # noqa: E402
import difflib          # noqa: E402
import os               # noqa: E402
import re               # noqa: E402
import subprocess       # noqa: E402

ALLOWED = "KONTOR_DATEN_ERLAUBT"        # only after the user explicitly allowed it in this session
DATA = "Kontors Datenordner am Mac nur mit ausdrücklicher Erlaubnis des Nutzers (dann %s in den Befehl schreiben)." % ALLOWED
MONEY = "MoneyMoneys eigene Daten liest Kontor nur über den Upload in der Oberfläche – nie direkt."
TRANSFER = "Überweisungen und Lastschriften sind gesperrt."
WHOLE = ("Die Ordner, in denen Kontors und MoneyMoneys Daten liegen (~/Library, „Application Support“, Containers), nie als Ganzes "
         "öffnen, durchsuchen oder mit Platzhaltern nennen – nur den einen Ordner darin, ausgeschrieben (Kontors Datenordner nur mit "
         "Erlaubnis des Nutzers).")
# after a folder's name: nothing more (the folder itself -- what lies in it is then reached without being named), or a
# placeholder in the part right below it
OPEN = r"(?:/?(?=[\s,;&|)}]|$)|/[^\s,/]*[*?\[])"
PART = r"(?<![\w.-])%s(?![\w.])"        # a name as a part of a path (Kontor -- not Kontor.app, kontor.py)
SUPPORT = r"Application[ *?]+Support"   # the folder all programs keep their data in (written with a blank, or a placeholder for it)
RULES = [
    # on the user's Mac: (can the user allow it, patterns that must all be found, reason) -- read on the call's text without
    # quotes and backslashes, its folder put together with what is sought in it (mac_problem)
    (False, (r"(?i)create\s*(bank|batch)\s*transfer|create\s*(batch\s*)?direct\s*debit",), TRANSFER),
    (False, (r"(?i)com\.moneymoney|MoneyMoney\.sqlite",), MONEY),
    (False, (r"\bContainers\b", r"(?i)money"), MONEY),                          # its container by any part of its name, also after `cd` there
    (True, (r"Application Support/Kontor\b",), DATA),
    (True, (PART % "Kontor", r"\bLibrary\b|" + SUPPORT + r"|Application[*?]|[*?]Support"), DATA),      # `Kontor` beside the folders it lies in
    (False, (r"(?m)(?:" + SUPPORT + r"|(?<=/)Library|(?<=/)Containers)" + OPEN,), WHOLE),
]
FORCE = "Kein Force-Push."
NO_MAIN = "main nie löschen."
ONLY_MAIN = ("Kontor veröffentlicht nur auf main (release.py); der Zweig claude/…, den die Cloud-Sitzung vorgibt, bleibt lokal – "
             "auf GitHub gibt es nur main.")
HOOKS = ("Die Push-Prüfung (.githooks/pre-push, `core.hooksPath .githooks`) nie abschalten oder umgehen – kein `--no-verify`, kein "
         "anderes `core.hooksPath`. Veröffentlichen: `.claude/tools/release.py`.")
AROUND = "`%s` geht an der Push-Prüfung (.githooks/pre-push) vorbei – veröffentlicht wird nur mit `.claude/tools/release.py` (bzw. `git push`)."
STALE = "Der neueste main steckt nicht in deiner Arbeit"       # release.py reads it: another chat was faster


HOME_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))     # the folder above .claude
SHELLS = ("sh", "bash", "zsh", "dash", "ksh")
DEEP = 4                                # a line inside a line inside a line ...: read that far
# words a command may begin with before the program it runs is named -- each with the letters of its own options that take a value
STARTS = {"env": "uCS", "command": "", "exec": "a", "builtin": "", "sudo": "ugphCDRTUrt", "doas": "uC", "nohup": "", "time": "", "nice": "n",
          "ionice": "cnp", "timeout": "ks", "xargs": "InPdaLsE", "stdbuf": "ioe", "setsid": "", "caffeinate": "tw",
          "if": "", "then": "", "else": "", "elif": "", "do": "", "while": "", "until": "", "!": "", "{": ""}


HERE_DOC = re.compile(r"<<(-?)[ \t]*(?:'([^'\n]*)'|\"([^\"\n]*)\"|\\?([^\s;&|()<>'\"]+))")        # << EOF, <<-'EOF', <<"EOF": its mark


class Word(str):
    """A word of a shell line; `inner`: the commands of the `$( )` or backticks in it (what they give is not known here --
    the word shows "$()" in their place)."""
    inner = ()


def _scan(text: str, i: int, closing: str):
    """Reads text from i as shell words, up to the `)` that ends a `$(` or the backtick that ends a backtick (closing; "" =
    to the end): ([commands, each a list of words], the index after it). Quotes are resolved; ; & | ( ) and line ends part
    commands; a comment (# where a word starts) ends at the line end; `$( )` and backticks -- inside double quotes too -- are
    commands of their own and leave "$()" in their word (Word.inner); the lines of a here-document are no commands (a commit
    message, a file written) unless a shell on that line reads them. `<<<` is a redirection like any other, `<<` inside
    `(( ))` a shift; and a here-document whose end mark never comes is none: its lines are read as commands -- nothing after
    it goes unread (found before 3.18.0: a here-string, and every line after it was let through)."""
    found, cur, word, quote, n, level, docs, line, start, sums, inner = [], [], None, "", len(text), 0, [], 0, i, None, []

    def put():                                          # the word is done
        nonlocal word, inner
        if word is not None:
            cur.append(Word(word))
            cur[-1].inner, word, inner = tuple(inner), None, []
    while i < n:
        c = text[i]
        if quote == "'":
            if c == "'":
                quote = ""
            else:
                word += c
        elif c == "\\" and i + 1 < n and (not quote or text[i + 1] in '"\\$`\n'):
            i += 1
            if text[i] != "\n":                         # (a line continued: nothing)
                word = (word or "") + text[i]
        elif c == "`" and closing == "`":
            i += 1
            break
        elif c == "`" or (c == "$" and text[i + 1:i + 2] == "("):
            sub, i = _scan(text, i + (1 if c == "`" else 2), "`" if c == "`" else ")")
            found += sub
            inner += sub
            word = (word or "") + "$()"
            continue
        elif quote:
            if c == '"':
                quote = ""
            else:
                word += c
        elif c in "'\"":
            quote, word = c, word or ""
        elif c == "#" and word is None:
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        elif c in " \t\r;|()\n" or (c == "&" and not (word and word[-1] in "<>") and text[i + 1:i + 2] != ">"):
            put()
            if c == ")" and closing == ")" and not level:
                i += 1
                break
            if c == "(" and sums is None and (text.startswith("((", i) or (closing == ")" and i == start)):
                sums = level                            # (( ... )) or $(( ... )): arithmetic up to its closing bracket
            level += (c == "(") - (c == ")" and level > 0)
            if sums is not None and level <= sums:
                sums = None
            if c not in " \t\r" and cur:
                found.append(cur)
                cur = []
            if c == "\n":
                i += 1
                for mark, tabs in docs:                 # here-documents begun on this line: their lines, up to the mark
                    body = i
                    while i < n:
                        end = text.find("\n", i)
                        end = n if end < 0 else end
                        if (text[i:end].lstrip("\t") if tabs else text[i:end]) == mark:
                            break
                        i = end + 1
                    if i >= n:                          # the mark never comes: these lines are read as commands
                        i = body
                        break
                    if any(os.path.basename(w) in SHELLS for words in found[line:] for w in words):
                        found += _scan(text[body:i], 0, "")[0]
                    i = min(text.find("\n", i) + 1 or n, n)
                docs, line = [], len(found)
                continue
        else:
            if c == "<" and text.startswith("<<<", i):  # a here-string: a redirection, the word after it is what it hands over
                word, i = (word or "") + "<<<", i + 3
                continue
            doc = HERE_DOC.match(text, i) if c == "<" and sums is None else None
            if doc:
                if word and not word.isdigit():
                    put()
                docs.append((next(g for g in doc.groups()[1:] if g is not None), bool(doc.group(1))))
                word, i = None, doc.end()
                continue
            word = (word or "") + c
        i += 1
    put()
    if cur:
        found.append(cur)
    return found, i


def _commands(text: str, depth: int = 0):
    """A shell line as its simple commands, each a list of words (_scan), redirections dropped. What a shell is handed with
    -c, and what eval gets, is read as a line of its own. Kept simple: it reads what a chat writes (the words in a quoted
    text or in a commit message are no command), not every trick -- Git's own hook holds for those."""
    out = []
    for words in _scan(text, 0, "")[0]:
        keep, skip = [], False
        for w in words:
            m = None if skip else re.fullmatch(r"\d*(?:&>>?|>>?&?|<<?<?&?|>\|)(.*)", w)
            if not skip and not m:
                keep.append(w)
            skip = bool(m) and not m.group(1)           # `> file`: the file goes with it
        if not keep:
            continue
        if depth < DEEP:
            shell = next((k for k, w in enumerate(keep) if os.path.basename(w) in SHELLS), None)
            line = next((keep[k + 1] for k in range(len(keep) - 1) if shell is not None and k > shell and re.fullmatch(r"-[A-Za-z]*c", keep[k])), "")
            if "eval" in keep[:-1]:
                line = " ".join(keep[keep.index("eval") + 1:])
            if line:
                out += _commands(line, depth + 1)
        out.append(keep)
    return out


def _program(words) -> int:
    """Where the program a command runs is named: after VAR=... and after the words that run or introduce another command
    (STARTS) with their own options -- `sudo -u me git`, `timeout 60 git`, `while ! git`. Not anywhere later: in
    `then echo git push` the program is echo, and git a word it prints."""
    k, n = 0, len(words)
    while k < n:
        w = words[k]
        if re.match(r"[A-Za-z_]\w*=", w):
            k += 1
        elif w == "function" and k + 1 < n:             # function f { git ...; }
            k += 2
        elif os.path.basename(w) in STARTS:
            valued, k = STARTS[os.path.basename(w)], k + 1
            while k < n and (words[k].startswith("-") or re.fullmatch(r"\d+(\.\d+)?[smhd]?", words[k])):
                k += 2 if len(words[k]) == 2 and words[k][1] in valued and k + 1 < n and os.path.basename(words[k + 1]) != "git" else 1
        else:
            break
    return k


Call = collections.namedtuple("Call", "sub args config dir env")      # one call of git: its command, the words after it, -c settings, where, VAR=... before it


def git_calls(command: str, cwd: str = ""):
    """Every call of git in a shell line, however it is written: after `cd`, as `git -C <dir>`, `git -c a=b`, `VAR=1 git`,
    `env git`, `command git`, `/usr/bin/git`, after `then`, inside `bash -c '...'` or `$( )`. A command that only names
    git among its words (`grep -rn git push docs`, `then echo git push`) is none: git is the program it runs (_program)."""
    def path(base, d):
        return base if not d or re.search(r"[$*?]", d) else os.path.normpath(os.path.join(base, os.path.expanduser(d)))

    def tree(d):                                        # a .git folder -> the files it belongs to
        return os.path.dirname(d.rstrip("/")) if os.path.basename(d.rstrip("/")) == ".git" else d
    calls, here = [], cwd or HOME_REPO
    for words in _commands(command):
        if words[0] in ("cd", "pushd"):
            here = path(here, next((w for w in words[1:] if not w.startswith("-")), ""))
            continue
        i = _program(words)
        if i >= len(words) or os.path.basename(words[i]) != "git":
            continue
        env = [w for w in words[:i] if re.match(r"[A-Za-z_]\w*=", w)]
        d, config, k = here, [], i + 1
        for e in env:
            if e.startswith(("GIT_DIR=", "GIT_WORK_TREE=")):
                d = path(d, tree(e.split("=", 1)[1]))
        while k < len(words) and words[k].startswith("-"):
            name, eq, value = words[k].partition("=")
            k += 1
            if not eq and name in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env", "--attr-source"):
                value = words[k] if k < len(words) else ""
                k += 1
            if name == "-C":
                d = path(d, value)
            elif name in ("--git-dir", "--work-tree"):
                d = path(d, tree(value))
            elif name in ("-c", "--config-env"):
                config.append(value)
        if k < len(words):
            calls.append(Call(words[k], words[k + 1:], config, d, env))
    return calls


def _specs(c):
    """What a push names after its remote: the refspecs (options and their values left out)."""
    words, skip = [], False
    for w in c.args:
        if not skip and not w.startswith("-"):
            words.append(w)
        skip = not skip and w in ("-o", "--push-option", "--repo", "--receive-pack", "--exec")
    return words[1:]


def _dests(c, specs, local=True):
    """[(source, branch it goes to)] of a push -- no source: the branch is removed; nothing named: the branch the clone is on."""
    out = []
    for s in specs or ["HEAD"]:
        src, colon, dst = s.lstrip("+").partition(":")
        if not colon:
            dst = src
            if src in ("HEAD", "@"):
                dst = (_git(c.dir, "symbolic-ref", "-q", "--short", "HEAD").stdout.strip() if local and os.path.isdir(c.dir) else "") or "HEAD"
        out.append((src, re.sub(r"^refs/heads/", "", dst)))
    return out


API_WRITES = {"gh": ("-f", "-F", "--field", "--raw-field", "--input"),
              "curl": ("-d", "--data", "--data-raw", "--data-binary", "--data-urlencode", "--json", "-T", "--upload-file", "-F", "--form")}


def _writes_refs(words) -> bool:
    """GitHub's interface asked to move or remove a branch (`gh api -X PATCH repos/.../git/refs/heads/main`, the same with curl):
    a push that no check sees. Reading a ref may."""
    tool = next((os.path.basename(w) for w in words if os.path.basename(w) in API_WRITES), "")
    if not tool or (tool == "gh" and "api" not in words) or not any("git/refs" in w for w in words):
        return False
    for k, w in enumerate(words):
        name, eq, value = w.partition("=")
        if name in ("-X", "--method", "--request") or re.fullmatch(r"-X[A-Za-z]+", w):
            method = value if eq else w[2:] if len(w) > 2 and not w.startswith("--") else words[k + 1] if k + 1 < len(words) else ""
            if method.upper() not in ("GET", "HEAD"):
                return True
        elif name in API_WRITES[tool]:
            return True
    return False


READS = ("--get", "--get-all", "--local", "--global", "--system", "--worktree", "--show-origin", "--show-scope", "--null", "-z",
         "--includes", "--no-includes", "--type", "--default")      # options with which `git config <name>` only reads


def _cut(flags, name: str, least: int) -> bool:
    """A long option as Git takes it: whole, or cut short while it still starts like it (--no-verif, --forc, --delet) --
    from `least` letters on (shorter ones Git itself refuses as unclear)."""
    return any(len(f) >= 2 + least and name.startswith(f) for f in (w.split("=")[0] for w in flags if w.startswith("--")))


def _moves_hooks(c) -> bool:
    """A `git config` that could move or remove core.hooksPath -- anything but reading it or setting it to .githooks: a value
    after it (also `--unset` written there: Git takes that as the value), an option that is none for reading (--unset,
    --replace-all, --add, cut short too), the section `core` removed or renamed, the file opened in an editor."""
    flags = [w.lower() for w in c.args if w.startswith("-")]
    words = [w for w in c.args if not w.startswith("-")]
    if "-e" in flags or _cut(flags, "--edit", 2) or words[:1] == ["edit"]:
        return True
    if _cut(flags, "--remove-section", 3) or _cut(flags, "--rename-section", 3) or words[:1] in (["remove-section"], ["rename-section"]):
        return any(w.lower() == "core" for w in words)
    at = next((k for k, w in enumerate(words) if w.lower() == "core.hookspath"), None)
    if at is None:
        return False
    verb, values = (words[0] if at else ""), words[at + 1:]
    if at > 1 or verb not in ("", "get", "set"):
        return True
    if not values and verb != "set":                    # reading it
        return any(f.split("=")[0] not in READS for f in flags)
    return values != [".githooks"] or verb == "get" or any(f != "--local" for f in flags)


def command_problem(command: str, cwd: str = "", local: bool = True) -> str:
    """What no shell line may do, however it is written: force-push (-f in any group of letters, --force-with-lease, --mirror,
    +ref), remove main, push a branch claude/..., switch Git's push check off (--no-verify, another core.hooksPath) or go
    around it (git send-pack, GitHub's interface on git/refs) -- long options also cut short, as Git takes them. local: Git
    may be asked here which branch the clone is on (not for a line that runs on the user's Mac). Returns why not, or ""."""
    for words in _commands(command):
        if _writes_refs(words):
            return AROUND % "gh api … git/refs"
    for c in git_calls(command, cwd):
        if c.sub in ("send-pack", "http-push"):
            return AROUND % ("git " + c.sub)
        if c.sub == "config" and _moves_hooks(c):
            return HOOKS
        if c.sub != "push" or "--help" in c.args or "-h" in c.args:      # (the help of push is no push)
            continue
        flags = [w for w in c.args if w.startswith("-")]
        if _cut(flags, "--no-verify", 4) or any(re.match(r"(?i)core\.hookspath=(?!\.githooks$)", x) for x in c.config) \
                or any(re.match(r"GIT_CONFIG_(COUNT|KEY_\d+|VALUE_\d+|PARAMETERS)=", e) for e in c.env):
            return HOOKS
        short = "".join(w[1:] for w in flags if not w.startswith("--"))
        specs = _specs(c)
        if _cut(flags, "--force", 1) or _cut(flags, "--mirror", 1) or any(w.startswith("--force") for w in flags) or "f" in short \
                or any(s.startswith("+") for s in specs):
            return FORCE
        dests, delete = _dests(c, specs, local), _cut(flags, "--delete", 2) or "d" in short
        if any(d == "main" and (delete or not s) for s, d in dests) or _cut(flags, "--prune", 3):
            return NO_MAIN
        if not delete and (_cut(flags, "--all", 2) or _cut(flags, "--branches", 1) or any(s and d.startswith("claude/") for s, d in dests)):
            return ONLY_MAIN
    return ""


def _git(repo: str, *args: str, timeout: float = 20, env=None):
    return subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True, timeout=timeout, env=env)


BERLIN = "Europe/Berlin"                # the user's local time, in which the changelog headings are written
STAMP = "%Y-%m-%d %H:%M"
EARLY, LATE = 1, 20                     # minutes a heading may be after / before its commit (tests and rebase in between)


TOP = r"(?m)^## \d+\.\d+\.\d+(?: \((\d{4}-\d\d-\d\d \d\d:\d\d)\))?"       # the changelog's top heading, and its time


def time_problem(repo: str, commit: str, changelog: str, name: str, before: str = "") -> str:
    """The top heading's time against the commit's own time (both Berlin): never after it, at most LATE minutes before -- and
    there, once the heading before it (in `before`, the changelog of the commit below) has one: release.py always writes it;
    only versions long published have a heading without."""
    m, was = re.search(TOP, changelog or ""), re.search(TOP, before or "")
    if not m or not (m.group(1) or (was and was.group(1))):
        return ""                                       # no version heading at all (the chain says so), or from before the times
    if not m.group(1):
        return ("%s: Uhrzeit im CHANGELOG fehlt – die oberste Überschrift heißt „## X.Y.Z (JJJJ-MM-TT HH:MM)“; VERSION und "
                "CHANGELOG.md schreibt `.claude/tools/release.py` (Zeit von der Uhr)." % name)
    made = _git(repo, "log", "-1", "--date=format-local:" + STAMP, "--format=%cd", commit, env=dict(os.environ, TZ=BERLIN)).stdout.strip()
    try:
        minutes = (datetime.datetime.strptime(m.group(1), STAMP) - datetime.datetime.strptime(made, STAMP)).total_seconds() / 60
    except ValueError:
        return ""
    if -LATE <= minutes <= EARLY:
        return ""
    return ("%s: Uhrzeit im CHANGELOG %s, Commit um %s – nie schätzen, VERSION und CHANGELOG.md schreibt "
            "`.claude/tools/release.py` (Zeit von der Uhr)." % (name, m.group(1), made))


def _version(text: str):
    """VERSION as numbers (3.16.9 < 3.16.10), None when it is not one."""
    m = re.fullmatch(r"\s*(\d+)\.(\d+)\.(\d+)\s*", text or "")
    return tuple(int(x) for x in m.groups()) if m else None


def _sections(changelog: str):
    """The version headings of CHANGELOG.md ("## X.Y.Z (date)"), top first."""
    return re.findall(r"(?m)^## (\d+\.\d+\.\d+)\b", changelog or "")


def chain_problems(repo: str, before: str, after: str):
    """What is wrong with the commits before..after as versions on main: each raises VERSION over its predecessor (as numbers),
    keeps every "## X.Y.Z" section of its predecessor's changelog and heads it with its own version and the commit's time
    (time_problem). Empty: all right."""
    out = []
    revs = _git(repo, "rev-list", "--reverse", "%s..%s" % (before, after) if before else after).stdout.split()
    show = lambda c, f: _git(repo, "show", "%s:%s" % (c, f)).stdout if c else ""
    for c in revs:
        parent = _git(repo, "rev-parse", "--verify", "-q", c + "^").stdout.strip()
        name = "%s (%s)" % (c[:7], _git(repo, "log", "-1", "--format=%s", c).stdout.strip()[:60])
        v, pv = _version(show(c, "VERSION")), _version(show(parent, "VERSION"))
        cl, pcl = show(c, "CHANGELOG.md"), show(parent, "CHANGELOG.md")
        if v is None:
            out.append("%s: VERSION ist keine Versionsnummer." % name)
            continue
        if pv is not None and v <= pv:
            out.append("%s: VERSION %s ist nicht höher als %s davor (eine Version je Commit, Nummer aus dem neuesten main + 1)." % (
                name, ".".join(map(str, v)), ".".join(map(str, pv))))
        gone = [x for x in _sections(pcl) if x not in _sections(cl)]
        if gone:
            out.append("%s: im CHANGELOG fehlen Abschnitte, die davor da waren: %s (fremde Versionen überschrieben?)." % (name, ", ".join(gone[:6])))
        top = (_sections(cl) or [None])[0]
        if top != ".".join(map(str, v)):
            out.append("%s: oberste CHANGELOG-Überschrift %s passt nicht zu VERSION %s." % (name, top, ".".join(map(str, v))))
        late = time_problem(repo, c, cl, name, pcl)
        if late:
            out.append(late)
    return out


def _added_parts(removed, line):
    """What a version put into a line: the words it added or changed, each with words around it (at least 12 characters: a
    changed figure "= 45", not just "45"), compared with the line it replaced -- the most alike line the same change removed;
    words it took out: the words that now meet. A new line: all of it."""
    best = max(removed, key=lambda o: difflib.SequenceMatcher(None, o, line, autojunk=False).ratio(), default=None)
    if best is None or difflib.SequenceMatcher(None, best, line, autojunk=False).ratio() < 0.5:
        return [line.strip()]
    spans = [m.span() for m in re.finditer(r"\S+", line)]
    words = [line[a:b] for a, b in spans]
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, best.split(), words, autojunk=False).get_opcodes():
        if op == "equal" or not spans:
            continue
        lo, hi = (j1, j2) if op != "delete" else (j1 - 1, j1 + 1)          # taken out: the words on both sides of the gap
        lo, hi = max(lo - 1, 0), min(hi + 1, len(spans))                   # a word of context on each side ...
        while spans[hi - 1][1] - spans[lo][0] < 12 and (lo > 0 or hi < len(spans)):
            lo, hi = max(lo - 1, 0), min(hi + 1, len(spans))               # ... more, until it says something
        out.append(line[spans[lo][0]:spans[hi - 1][1]])
    return out or [line.strip()]


def lost_lines(repo: str, base: str, ref: str, recent: int = 8, seen: str = ""):
    """Lines the newest versions on main added (code, tests, texts -- not VERSION or CHANGELOG.md, nor HIGHLIGHTS.md, whose lines
    the next versions condense on purpose) that main still has and the work pushed no longer has: an older tree set on top of
    main loses them while VERSION and CHANGELOG look right (3.16.35 lost the code of 3.16.32 that way). [(commit, file, line)].
    A line counts as lost only when what that version put into it is gone (_added_parts): a long line of text another chat
    extended, merged with an own change to another part of it, keeps the other chat's words (3.17.65 had to be let through for
    that by hand). seen: the main the work was built on (release.py knows it) -- a line already in it the work changed on
    purpose (Git carried the change onto the newer main, a conflict where another version touched the same place); only lines of
    versions that came after it count: lost while resolving a conflict, or an older tree -- every version since then, however
    many (49 came on one day). Without it (a push by hand), or with one that is no commit here: the newest `recent` versions,
    and every line of them counts."""
    out, have, ours = [], {}, {}
    show = lambda c, f: _git(repo, "show", "%s:%s" % (c, f)).stdout      # noqa: E731
    if seen and not _git(repo, "rev-parse", "--verify", "-q", seen + "^{commit}").stdout.strip():
        seen = ""
    for c in _git(repo, "rev-list", *(["%s..%s" % (seen, base)] if seen else ["-n", str(recent), base])).stdout.split():
        if not _git(repo, "rev-parse", "--verify", "-q", c + "^").stdout.strip():
            continue                                    # the first commit: nothing before it
        cur, removed = None, []
        for line in _git(repo, "diff", "-U0", c + "^", c, "--", ".", ":(exclude)VERSION", ":(exclude)CHANGELOG.md",
                         ":(exclude)HIGHLIGHTS.md").stdout.split("\n"):
            if line.startswith("+++ "):
                cur = line[6:] if line.startswith("+++ b/") else None
                continue
            if line.startswith("@@"):
                removed = []                            # a new place in the file: what it replaced starts anew
                continue
            if line.startswith("-") and not line.startswith("--- "):
                removed.append(line[1:])
                continue
            if not cur or not line.startswith("+") or len(line.strip()) < 8:
                continue
            if cur not in have:
                text = show(ref, cur)
                have[cur], ours[cur] = set(show(base, cur).split("\n")), (set(text.split("\n")), text)
            if line[1:] in have[cur] and line[1:] not in ours[cur][0] and \
                    any(part not in ours[cur][1] for part in _added_parts(removed, line[1:])):
                out.append((c[:7], cur, line[1:].strip()))
    return out


def _subject(repo: str, c: str) -> str:
    """A commit as its version ("3.17.45") -- else its short id."""
    s = _git(repo, "log", "-1", "--format=%s", c).stdout.strip()
    m = re.match(r"(\d+\.\d+\.\d+):", s)
    return m.group(1) if m else c[:7]


def _kontor(d: str) -> str:
    """The top folder of the clone of Kontor that d lies in -- "" for anything else."""
    top = _git(d, "rev-parse", "--show-toplevel").stdout.strip() if os.path.isdir(d) else ""
    return top if top and os.path.isfile(os.path.join(top, "VERSION")) and os.path.isfile(os.path.join(top, "CHANGELOG.md")) else ""


def _own_base(inner) -> bool:
    """`git merge-base HEAD <name>` and nothing else: the commit the work shares with <name> -- always one of its own history."""
    return len(inner) == 1 and len(inner[0]) == 4 and list(inner[0][:2]) == ["git", "merge-base"] and "HEAD" in inner[0][2:] \
        and not any(w.startswith("-") or "$" in w for w in inner[0][2:])


def reset_check(command: str, cwd: str) -> str:
    """`git reset` (soft or mixed) onto a commit that is not in the work's own history keeps the files and moves the history under
    them -- an older tree set on a newer main (3.16.9, 66ad67f, 3.16.35), and the main the work seems built on is wrong, so the
    lock on lost lines would trust it. Squashing own commits (onto a commit below HEAD), unstaging and --hard/--keep/--merge may.
    A target that cannot be looked up here (`$B`, `$(git rev-parse ...)`, an unknown name) locks: nobody can say where it leads
    -- but `$(git merge-base HEAD origin/main)`, the usual way to squash: what the work shares with main is its own.
    `git update-ref` of HEAD or a branch does the same as a soft reset and is read the same way. Returns why not, or ""."""
    for c in git_calls(command, cwd):
        soft = "--soft" in c.args
        if c.sub == "reset":
            if any(w in ("--hard", "--keep", "--merge") for w in c.args):
                continue
            before = c.args[:c.args.index("--")] if "--" in c.args else c.args
            target = next((w for w in before if not w.startswith("-")), "")
        elif c.sub == "update-ref":
            words = [w for k, w in enumerate(c.args) if not w.startswith("-") and c.args[k - 1:k] != ["-m"]]
            if "-d" in c.args or "--stdin" in c.args or len(words) < 2 or not (words[0] == "HEAD" or words[0].startswith("refs/heads/")):
                continue
            target, soft = words[1], True
        else:
            continue
        top = _kontor(c.dir)
        if not target or not top:
            continue                                    # nothing named (unstaging all), or not Kontor
        if target == "$()" and _own_base(getattr(target, "inner", ())):
            continue                                    # `$(git merge-base HEAD origin/main)`: own commits squashed, wherever main is
        sha = _git(c.dir, "rev-parse", "--verify", "-q", target + "^{commit}").stdout.strip()
        if sha and _git(top, "merge-base", "--is-ancestor", sha, "HEAD").returncode == 0:
            continue                                    # own commits squashed
        if not sha and not soft and "$" not in target and (os.path.lexists(os.path.join(c.dir, target))
                                                           or _git(c.dir, "ls-files", "--", target).stdout.strip()
                                                           or _git(c.dir, "cat-file", "-e", "HEAD:./" + target).returncode == 0):
            continue                                    # a path: taken out of the index
        if not sha:
            return ("`git %s %s`: wohin das Ziel führt, lässt sich hier nicht prüfen (Variable, Unterbefehl oder unbekannter Name) – "
                    "den Namen oder Hash ausschreiben. Neuen main holen: `git pull --rebase origin main`; veröffentlichen: "
                    "`.claude/tools/release.py`." % (c.sub, target))
        return ("`git %s %s` setzt deine Dateien auf einen Stand, der nicht in deiner Geschichte liegt – so landeten alte Bäume "
                "auf dem neuen main (3.16.35). Neuen main holen: `git pull --rebase origin main` (Konflikte zeigt Git); nichts "
                "Eigenes mehr: `git reset --hard origin/main`; veröffentlichen: `.claude/tools/release.py`." % (c.sub, target))
    return ""


def state_check(top: str, base: str, ref: str, seen: str = "", lines: bool = True) -> str:
    """What goes to main (ref) over the main that is there (base): base in it; every commit on top one proper version; no line
    of a newer version lost, no line of an old changelog entry gone (seen: the main the work was built on, from release.py --
    see lost_lines). lines False (KONTOR_PUSH_OK=1, a weighed exception): only the last two are left out -- the newest main and
    the version chain hold always. Returns why not, or ""."""
    if _git(top, "merge-base", "--is-ancestor", base, ref).returncode != 0:
        return (STALE + ": erst `git pull --rebase origin main` (Konflikte: beide Seiten "
                "erhalten), Tests erneut, Nummer aus dem neuen main + 1 – nie `reset --soft` auf einen fremden Stand.")
    problems = chain_problems(top, base, ref)
    lost = lost_lines(top, base, ref, seen=seen) if lines and not problems else []
    if lost and seen:
        built = _git(top, "show", seen + ":VERSION").stdout.strip() or seen[:7]
        return ("Dein Stand löscht Zeilen von Versionen, die erst nach deinem Ausgangsstand %s kamen – beim Lösen eines Konflikts "
                "verloren?\n- " % built + "\n- ".join("%s %s: %s" % (_subject(top, c), f, l[:90]) for c, f, l in lost[:8])
                + ("\n- … und %d weitere" % (len(lost) - 8) if len(lost) > 8 else "")
                + "\nDie fremde Version ist der neuere, schon veröffentlichte Stand; deine Arbeit kannte sie nicht. Beide Absichten "
                "zusammenführen (die Zeilen wieder aufnehmen, deine Änderung darauf anwenden), dann denselben Befehl erneut. Fremde Zeilen "
                "ersetzen (KONTOR_PUSH_OK=1 davor) nur, wenn erhalten bleibt, was die fremde Version wollte – dann die Zeilen samt Grund dem "
                "Nutzer nennen; ginge ihre Absicht verloren, nur mit Zustimmung des Nutzers: die Zeilen mit Empfehlung im Chat vorlegen.")
    if lost:
        return ("Dein Stand löscht Zeilen, die die neuesten Versionen auf main gebracht haben – er beruht auf einem älteren Baum "
                "(wie 3.16.35):\n- " + "\n- ".join("%s %s: %s" % (c, f, l[:90]) for c, f, l in lost[:8])
                + ("\n- … und %d weitere" % (len(lost) - 8) if len(lost) > 8 else "")
                + "\nEigene Änderungen auf den frisch geholten main setzen (`git pull --rebase origin main`), nie `reset --soft` auf einen "
                "fremden Stand. Fremde Zeilen ersetzen nur, wenn ihre Absicht erhalten bleibt, sonst nur mit Zustimmung des Nutzers "
                "(dann KONTOR_PUSH_OK=1).")
    if problems and all("Uhrzeit im CHANGELOG" in p for p in problems):
        return "Changelog-Zeit stimmt nicht:\n- " + "\n- ".join(problems)
    if problems:
        return ("Versionskette stimmt nicht – so würden fremde Versionen überschrieben (wie 66ad67f):\n- " + "\n- ".join(problems)
                + "\nEigene Arbeit ohne VERSION und CHANGELOG.md neu auf den frisch geholten main setzen, dann als nächste Nummer.")
    gone = [x[1:] for x in _git(top, "diff", "--unified=0", base, ref, "--", "CHANGELOG.md").stdout.splitlines()
            if x.startswith("-") and not x.startswith("---") and x[1:].strip()] if lines else []
    if gone:
        return ("CHANGELOG.md verliert %d Zeile(n) von main, etwa: %s\nWas veröffentlicht ist, bleibt stehen – der eigene Abschnitt kommt "
                "oben dazu (`.claude/tools/release.py`). Einen alten Eintrag bewusst berichtigt (Tippfehler): KONTOR_PUSH_OK=1 davor."
                % (len(gone), gone[0][:100]))
    return ""


def push_check(command: str, cwd: str, seen: str = "", lines: bool = True) -> str:
    """Before a push to Kontor's main, for every `git push` of the line: the newest main fetched (at most 5 s; else the last
    one fetched) and in the work pushed, then state_check. Returns why not, or "" (also for other repositories)."""
    for c in git_calls(command, cwd):
        if c.sub != "push" or "--help" in c.args or "-h" in c.args:      # (the help of push is no push)
            continue
        specs = _specs(c)
        dests = _dests(c, specs)
        if ("--delete" in c.args or "-d" in c.args or any(not s for s, d in dests)) and not any(d == "main" for s, d in dests):
            continue                                    # removing a branch (main itself: command_problem): nothing goes to main
        top = _kontor(c.dir)
        if not top:
            continue                                    # not Kontor
        try:
            _git(top, "fetch", "-q", "origin", "main", timeout=5)
        except subprocess.TimeoutExpired:
            pass                                        # checked against the main fetched last
        if not _git(top, "rev-parse", "--verify", "-q", "origin/main").stdout.strip():
            continue
        ref = next((s or "HEAD" for s, d in dests if d == "main" and s != d), "main" if "main" in specs else "HEAD")   # SRC of `SRC:main`, a bare `main`, else HEAD
        why = state_check(top, "origin/main", ref, seen, lines)
        if why:
            return why
    return ""


def pushed_problem(repo: str, local: str, remote: str, seen: str = "", lines: bool = True) -> str:
    """For .githooks/pre-push -- Git calls it for every push, however the command is written (git -c ..., env git, bash -c,
    a script): what Git is about to put on main (local) over what GitHub has there at this moment (remote), as commits.
    The same checks as before a push from the chat (state_check). Returns why not, or ""."""
    if not local.strip("0"):
        return NO_MAIN
    if not remote.strip("0"):
        return ""                                       # main is new there: nothing to compare
    if _git(repo, "cat-file", "-e", remote + "^{commit}").returncode != 0:
        return STALE + ": GitHub hat einen neueren Stand, den dieser Klon noch nicht kennt – erst `git pull --rebase origin main`."
    return state_check(repo, remote, local, seen, lines)


BIG_FILE = 100_000          # bytes: above this a text file is read in parts (web/app.js, assistant.py, service.py, the big tests ...)
MOST_LINES = 400            # ... of at most this many lines -- whatever is read stays in the chat and is paid again at every step
PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".ipynb")


def read_check(tool_input: dict) -> str:
    """A big text file is never read whole (one read of web/app.js would be ~50,000 tokens, carried along every later step):
    find the place first, then read a range around it. Returns why not, or ""."""
    path = str(tool_input.get("file_path") or "")
    if not path or path.lower().endswith(PICTURES):
        return ""
    try:
        size = os.path.getsize(path)
    except OSError:
        return ""
    limit = tool_input.get("limit")
    if size <= BIG_FILE or (isinstance(limit, int) and 0 < limit <= MOST_LINES):
        return ""
    return ("%s hat %d KB – nie ganz lesen. Erst die Stelle suchen (`grep -n '<Funktion oder Text>' %s`), dann Read mit "
            "offset und limit (höchstens %d Zeilen) um die gefundene Zeile." % (os.path.basename(path), size // 1024, path, MOST_LINES))


def main() -> int:
    if sys.argv[1:2] == ["chain"]:                     # GitHub: the commits of a push (before..after)
        before, after = (sys.argv[2:4] + ["", ""])[:2]
        if not after:
            print("usage: guard.py chain <before> <after>", file=sys.stderr)
            return 2
        repo = os.getcwd()
        if not before or set(before) == {"0"} or _git(repo, "cat-file", "-e", before + "^{commit}").returncode != 0:
            before = _git(repo, "rev-parse", "--verify", "-q", after + "^").stdout.strip()     # a new branch: its last commit
        elif _git(repo, "merge-base", "--is-ancestor", before, after).returncode != 0:
            print("Gesperrt: %s ist nicht im neuen Stand – main wurde überschrieben (Force-Push)." % before[:7], file=sys.stderr)
            return 2
        problems = chain_problems(repo, before, after)
        for p in problems:
            print("Versionskette: " + p, file=sys.stderr)
        if not problems:
            print("Versionskette in Ordnung: %s..%s" % (before[:7], after[:7]))
        return 2 if problems else 0
    data = ASKED
    if data is None:                                    # (called from elsewhere than the hook's start above)
        try:
            data = json.load(sys.stdin)
        except Exception:
            return 0
    if not isinstance(data, dict) or not has_rules(data):
        return 0
    tool = str(data.get("tool_name") or "")
    given = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    remote = tool.startswith(REMOTE)
    on_mac = remote or bool(given.get("_host"))         # a tool of an attached machine, or any tool sent there
    why = mac_problem(given) if on_mac else read_check(given) if tool == "Read" else ""
    if why:
        print("Gesperrt: " + why, file=sys.stderr)
        return 2
    cwd = str(data.get("cwd") or "")
    for command in _strings(given) if remote else [given["command"]] if isinstance(given.get("command"), str) else []:
        if not re.search(r"\b(git|gh|curl)\b", re.sub(r"[\\'\"]", "", command)):      # (g\it, 'g'it: the shell reads git)
            continue
        try:
            why = command_problem(command, cwd, local=not on_mac)
            if not why and not on_mac:                  # (on the Mac Git cannot be asked from here)
                why = reset_check(command, cwd) or push_check(command, cwd, lines="KONTOR_PUSH_OK=1" not in command)
        except Exception as e:                          # the check itself broke: said, not silently let through
            why = ("Prüfung des Befehls fehlgeschlagen (%s) – veröffentlichen: `.claude/tools/release.py`; neuen main holen: "
                   "`git pull --rebase origin main`; die Kette von Hand: python3 .claude/hooks/guard.py chain origin/main HEAD" % type(e).__name__)
        if why:
            print("Gesperrt: " + why, file=sys.stderr)
            return 2
    return 0


def _strings(value):
    """Every text in what a tool was given (whatever its fields are called)."""
    if isinstance(value, str):
        return [value]
    return [s for v in (value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()) for s in _strings(v)]


def mac_problem(given) -> str:
    """What a call that reaches the user's Mac must not touch (RULES) -- read on everything the call names, as the Mac will
    read it: without quotes and backslashes (`~/Library/"Application Support"/Kontor`, `Application\\ Support`), and its folder
    put together with what is sought in it (`path` + `glob`: a search in "Application Support" for `Kontor/**`). A rule's
    patterns may stand anywhere in the call: `cd` into the folder, then `Kontor` alone. Returns why not, or ""."""
    texts = _strings(given)
    for key in ("path", "file_path", "cwd", "directory", "dir", "root", "notebook_path"):
        base = given.get(key) if isinstance(given, dict) else None
        if isinstance(base, str) and base:
            texts += [base.rstrip("/") + "/" + t.lstrip("/") for k, v in given.items() if k not in (key, "_host") for t in _strings(v)]
    plain = re.sub(r"[\\'\"]", "", "\n".join(texts))
    for can_allow, patterns, reason in RULES:
        if all(re.search(p, plain) for p in patterns) and not (can_allow and ALLOWED in plain):
            return reason
    return ""


if __name__ == "__main__":
    sys.exit(main())
