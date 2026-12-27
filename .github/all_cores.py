#!/usr/bin/env python3
"""One part of the night (.github/workflows/nightly.yml) on all of its machine's cores: the same random test several times at
once, each process with its own share of the fixed, the found and the new cases (KONTOR_FUZZ_PART, tests/fixtures.py) -- one
process left three of four cores idle, and the night took 18 hours.

Not fewer cases for it: GitHub's four cores are two with two threads each, four processes at once do not draw four times as many.
Each counts as WORTH of one alone, so the time is cut to minutes / (processes * WORTH): 170 minutes become 61.

What cannot share a machine -- a browser with its waiting times, the attacks with their slow and parallel requests -- runs alone
as before (`cores: "1"` in its row). Red is what is red in any of them; nothing is tried again. Each one's output comes whole when all
are done, the red ones last; one that hangs is ended LATE minutes after its time and is red.

    python .github/all_cores.py <what pytest gets>             (KONTOR_CORES: how many at once; else the machine's cores)
"""
import os
import re
import signal
import subprocess
import sys
import tempfile
import time

WORTH = 0.7                 # of a process alone, each of several that fill the machine
LATE = 60                   # minutes beyond its time (the fixed cases come first, the last one may be long): then it hangs
DREW = re.compile(r"- (.+): (\d+) feste, (\d+) gefundene, (\d+) neue Fälle")          # (written by fixtures.fuzz_seeds)


def part_env(env, i, n):
    """The environment of process i of n: its share of the cases, its time, and of the job's share of the settings (test_settings_values) its part."""
    minutes = float(env.get("KONTOR_FUZZ_MINUTES") or 0) / (n * WORTH)
    mine = dict(env, KONTOR_FUZZ_PART="%d/%d" % (i, n), KONTOR_FUZZ_MINUTES="%.3f" % minutes)
    if env.get("KONTOR_SETTINGS_SHARD"):
        job, jobs = (int(x) for x in env["KONTOR_SETTINGS_SHARD"].split("/"))
        mine["KONTOR_SETTINGS_SHARD"] = "%d/%d" % ((job - 1) * n + i, jobs * n)
    return mine, minutes


def summed(texts):
    """The processes' lines for the run's summary as one: their cases added up, anything else once."""
    counts, rest = {}, []
    for line in "\n".join(texts).splitlines():
        m = DREW.fullmatch(line)
        if m:
            counts[m.group(1)] = [a + int(b) for a, b in zip(counts.get(m.group(1), (0, 0, 0)), m.groups()[1:])]
        elif line and line not in rest:
            rest.append(line)
    return ["- %s: %d feste, %d gefundene, %d neue Fälle" % ((name,) + tuple(c)) for name, c in counts.items()] + rest


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def main(args, cores=None, late=LATE):
    n = int(cores or os.environ.get("KONTOR_CORES") or os.cpu_count() or 1)
    pytest = [sys.executable, "-m", "pytest", "-q", "-rs"] + args
    if n < 2:
        return subprocess.call(pytest)
    with tempfile.TemporaryDirectory(prefix="kontor-night-") as d:
        at = lambda kind, i: os.path.join(d, "%s-%d" % (kind, i))
        running, codes = {}, {}
        for i in range(1, n + 1):
            env, minutes = part_env(os.environ, i, n)
            if os.environ.get("GITHUB_STEP_SUMMARY"):
                env["GITHUB_STEP_SUMMARY"] = at("summary", i)
            with open(at("out", i), "w") as out:                  # (a group of its own: ended with what it started)
                running[i] = subprocess.Popen(pytest + ["-p", "no:cacheprovider"], env=env, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        until = time.monotonic() + 60 * (minutes + late)
        try:
            for i, p in running.items():
                try:
                    codes[i] = p.wait(max(0.1, until - time.monotonic()))
                except subprocess.TimeoutExpired:
                    codes[i] = "hängt: %d min über seiner Zeit" % late
        finally:                                            # (also when GitHub ends the job: what there is, is said)
            for i, p in running.items():
                if p.poll() is None:
                    os.killpg(p.pid, signal.SIGKILL)
                    p.wait()
            for i in sorted(running, key=lambda i: (codes.get(i) != 0, i)):
                print("== Teil %d von %d: %s\n%s" % (i, n, "grün" if codes.get(i) == 0 else "ROT (%s)" % codes.get(i, "abgebrochen"), read(at("out", i))), flush=True)
            if os.environ.get("GITHUB_STEP_SUMMARY"):
                with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                    f.write("".join(x + "\n" for x in summed([read(at("summary", i)) for i in running])))
    return next((c if isinstance(c, int) and c > 0 else 1 for c in codes.values() if c != 0), 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
