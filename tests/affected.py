"""Which tests a change touches -- to run locally before a push (the whole suite runs on GitHub for every push).

    python3 tests/affected.py            # the test files for what differs from origin/main (committed or not)
    python3 -m pytest -q $(python3 tests/affected.py)

A changed module brings every test file that names it; texts, rules and the page bring the tests that read them.
Nothing found: the quick checks of the rules (test_rules). Kept simple on purpose: when in doubt it names more, never less.
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# files that are no module of the program, and the tests that read them
TEXTS = {
    # (test_hooks builds its own VERSION, changelog and rules in throwaway clones: these files here are not read by it -- and it
    # takes minutes)
    "CHANGELOG.md": ["test_rules.py"], "HIGHLIGHTS.md": ["test_rules.py"], "VERSION": ["test_rules.py"],
    "ROADMAP.md": ["test_rules.py"], "CLAUDE.md": ["test_rules.py"], "README.md": ["test_rules.py", "test_privacy.py"],
    "docs/help.de.md": ["test_rules.py", "test_findable.py"], "docs/help.en.md": ["test_rules.py", "test_findable.py"], "docs/ui/": ["test_ui_docs.py"],
    "docs/rules/": ["test_rules.py"], ".gitignore": ["test_python.py"],
    # the page: the tests in a browser, and every test that reads its files as text (test_hooks.Affected holds the list true)
    "web/": ["test_e2e.py", "test_tour.py", "test_clickpaths.py", "test_ui_docs.py", "test_rules.py", "test_passkeys.py", "test_update_guard.py",
             "test_netlog.py", "test_findable.py", "test_components.py", "test_memory.py", "test_security.py", "test_cashflow.py", "test_categories.py", "test_seek.py"],
    ".claude/": ["test_hooks.py"], ".githooks/": ["test_hooks.py"], ".github/": ["test_workflows.py", "test_hooks.py"],
}


def changed() -> list:
    out = set()
    for args in (["git", "diff", "--name-only", "origin/main"], ["git", "ls-files", "--others", "--exclude-standard"]):
        r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
        out.update(x for x in r.stdout.split() if x)
    return sorted(out)


def affected(files: list) -> list:
    tests = sorted(f for f in os.listdir(HERE) if f.startswith("test_") and f.endswith(".py"))
    texts = {t: open(os.path.join(HERE, t), encoding="utf-8").read() for t in tests}
    pick = set()
    for f in files:
        if f.startswith("tests/"):
            name = os.path.basename(f)
            if name in texts:
                pick.add(name)
            else:                                         # a helper of the tests (fixtures, fake_llama ...) or their data (search_words.json, assistant_eval/...): who names it or its folder
                stems = {name[:-3] if name.endswith(".py") else name} | set(f.split("/")[1:-1][:1])
                pick.update(t for t, src in texts.items() if any(re.search(r"\b%s\b" % re.escape(s), src) for s in stems))
            continue
        for key, names in TEXTS.items():
            if f == key or (key.endswith("/") and f.startswith(key)):
                pick.update(names)
        if "/" not in f and f not in TEXTS and not f.endswith(".py"):                             # install.sh, NOTICE ...: every test that names it
            pick.update(t for t, src in texts.items() if re.search(r"(?<![\w.])%s\b" % re.escape(f), src))
        if f.endswith(".py") and "/" not in f or f.startswith("src/") and f.count("/") == 2:      # a part of the program (kontor.py, src/<area>/ -- its helpers in Swift and JXA too): every test that names it
            stem = os.path.splitext(os.path.basename(f))[0]
            pick.update(t for t, src in texts.items() if re.search(r"\b%s\b" % re.escape(stem), src))
            if f.endswith(".py") and (stem in ("updates", "update_guard") or re.search(r"\b(subprocess|urllib|socket)\b", open(os.path.join(ROOT, f), encoding="utf-8").read() if os.path.exists(os.path.join(ROOT, f)) else "")):
                pick.update({"test_update_guard.py", "test_security.py"})       # it can reach out: what an update would report
        if f.endswith((".swift", ".jxa")):
            pick.update({"test_update_guard.py", "test_security.py"})
    return ["tests/" + t for t in sorted(pick)] or ["tests/test_rules.py"]


if __name__ == "__main__":
    print(" ".join(affected(sys.argv[1:] or changed())))
