#!/usr/bin/env python3
"""The tests of one part of a version's run (.github/workflows/tests.yml), side by side on the machine's cores: pytest with
pytest-xdist, a free core taking over waiting tests of a busy one (--dist worksteal) -- one after the other on one of four cores
the longest part took 28 minutes.

Red under that load is tried once more alone, and only what is red alone, too, is red -- as .claude/tools/release.py does it;
each such test is named in the run. The red ones are written down by tests/conftest.py (KONTOR_RED): pytest's own list for
--last-failed forgets a test of which only a subTest failed, a second run from it would be green without having seen it.
Anything else than red tests -- nothing collected, a file that cannot be read, pytest itself broken, more than MANY red -- is
red at once.

    python .github/side_by_side.py <what pytest gets>          (KONTOR_CORES: how many side by side; else the machine's cores)
"""
import os
import subprocess
import sys
import tempfile

STUCK = 900                                 # a test that takes longer (s; the longest: 6 min) says where it stands: else a run that hangs ends after 40 min without a word
NOT_A_TEST = "not collected"                # written among the red ones by tests/conftest.py: a file of tests that could not be read
MANY = 25                                   # so many red are no matter of load: red at once, the second run would only take time


def red_ones(path):
    """The tests written down as red, each once, in their order."""
    try:
        with open(path, encoding="utf-8") as f:
            return list(dict.fromkeys(x for x in f.read().splitlines() if x))
    except OSError:
        return []


def main(args, cores=None):
    cores = cores or os.environ.get("KONTOR_CORES") or os.cpu_count() or 1
    pytest = [sys.executable, "-m", "pytest", "-q", "-rs", "-o", "faulthandler_timeout=%d" % STUCK]
    with tempfile.TemporaryDirectory(prefix="kontor-red-") as d:
        red = os.path.join(d, "red")
        code = subprocess.call(pytest + ["--durations=10", "-n", str(cores), "--dist", "worksteal"] + args, env=dict(os.environ, KONTOR_RED=red))
        again = red_ones(red)
    if NOT_A_TEST in again:                             # (a file that could not be read, beside red tests: a second run of those alone would be green without it)
        return code or 1
    if code != 1 or not 0 < len(again) <= MANY:         # 0: green; 1: tests failed; the rest: nothing a second run could clear up
        return code
    for x in again:
        print("::warning::red side by side, tried once more alone: %s" % x, flush=True)
    return subprocess.call(pytest + ["-p", "no:xdist"] + again)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
