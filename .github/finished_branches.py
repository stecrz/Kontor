#!/usr/bin/env python3
"""Deletes the finished branches claude/... on GitHub (.github/workflows/branches.yml). Each chat keeps its unfinished work on one
(release.py --sichern); once that is published, release.py makes it equal main -- deleting it is not a chat's to do, the cloud
session's proxy refuses.

Finished: its files are exactly those of a version on main (the commit "X.Y.Z: ..."). Whatever is not in a version stays, and so
does every branch of another name. A chat that saves at this very moment keeps what it saved: a branch goes only while it still
stands where it was looked at.

    python3 .github/finished_branches.py [--nur-zeigen]          (in a clone with the whole history and every branch)
"""
import re
import subprocess
import sys

OURS = re.compile(r"claude/[\w.-]+")                         # as release.py names them (WIP_BRANCH)
VERSION = re.compile(r"\d+\.\d+\.\d+: ")


def git(*args, check=True):
    return subprocess.run(["git"] + list(args), check=check, capture_output=True, text=True)


def finished():
    """[(branch, its commit)] of the finished ones, and the names of those with something of their own."""
    trees = {tree for tree, _, subject in (line.partition(" ") for line in git("log", "--first-parent", "--format=%T %s", "refs/remotes/origin/main").stdout.splitlines())
             if VERSION.match(subject)}
    if not trees:
        sys.exit("Keine Version auf main gefunden – nichts gelöscht.")
    done, open_ = [], []
    for line in git("for-each-ref", "--format=%(refname:lstrip=3) %(objectname) %(tree)", "refs/remotes/origin/").stdout.splitlines():
        name, commit, tree = line.split(" ")
        if OURS.fullmatch(name):
            (done if tree in trees else open_).append((name, commit))
    return done, [name for name, _ in open_]


def main(args):
    done, open_ = finished()
    failed = 0
    for name, commit in done:
        if "--nur-zeigen" in args:
            print("fertig: %s" % name)
            continue
        r = git("push", "--force-with-lease=refs/heads/%s:%s" % (name, commit), "origin", ":refs/heads/%s" % name, check=False)
        if r.returncode == 0:
            print("gelöscht: %s" % name)
        elif "stale info" in r.stderr or "remote ref does not exist" in r.stderr:          # (saved again, or gone, in between)
            print("bleibt, inzwischen geändert: %s" % name)
        else:
            failed = 1
            print("::error::%s nicht gelöscht: %s" % (name, " ".join(r.stderr.split())[-300:]))
    for name in open_:
        print("bleibt, noch nicht veröffentlicht: %s" % name)
    print("%d fertig, %d offen" % (len(done), len(open_)))
    return failed


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
