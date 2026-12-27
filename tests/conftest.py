"""pytest: the program's parts are found as Kontor finds them (program.py). And on GitHub a browser that is not there is an
error, not a skip: the workflows name the browsers their run installs in KONTOR_BROWSERS ("chromium,webkit"); a test that
would skip for the lack of one of them -- playwright not there, Safari's engine not installed -- fails instead, so a run
cannot turn green without the pages having been looked at (locally, without that variable, such tests skip as ever).
KONTOR_RED names a file: every red test is written there (.github/side_by_side.py tries those once more alone). Side by side,
each core begins with one of the longest tests (LONG)."""
import os
import re

import pytest

import program

assert program.SOURCES, "src/ holds the program's parts"

# why a test skips when a browser is missing -> which browser that is ("" = any)
NO_BROWSER = ((r"playwright (fehlt|missing)", ""), (r"WebKit nicht installiert", "webkit"))


def browsers_wanted():
    """The browsers this run has to have: KONTOR_BROWSERS, names apart by commas or blanks."""
    return [b for b in re.split(r"[,\s]+", os.environ.get("KONTOR_BROWSERS", "").lower()) if b]


def missing_browser(reason, wanted=None):
    """The browser a skip is for, when this run has to have it -- else ""."""
    wanted = browsers_wanted() if wanted is None else wanted
    for pattern, browser in NO_BROWSER:
        if re.search(pattern, reason or "", re.I) and (browser in wanted if browser else wanted):
            return browser or wanted[0]
    return ""


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.skipped and browsers_wanted():
        reason = report.longrepr[2] if isinstance(report.longrepr, tuple) and len(report.longrepr) == 3 else str(report.longrepr)
        if missing_browser(reason):
            report.outcome = "failed"
            report.longrepr = "KONTOR_BROWSERS=%s: this run has to have its browsers, but the test would skip (%s)" % (
                os.environ.get("KONTOR_BROWSERS", ""), reason)


class LetGo:
    """A passed case of a random test (a subtest) is counted, its report let go: pytest kept every one until the end -- over a million in
    a few minutes, a night's three hours more than GitHub's machine holds: it was gone, and the part red without a case. A failed one
    stays as ever."""

    def __init__(self, reporter):
        self.reporter, self.passed = reporter, 0

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_logreport(self, report):
        yield
        if type(report).__name__ == "SubtestReport" and report.passed:
            for kept in self.reporter.stats.values():
                if kept and kept[-1] is report:
                    kept.pop()
                    self.passed += 1

    def pytest_terminal_summary(self):
        if self.passed:
            self.reporter.write_line("%d cases passed" % self.passed)


@pytest.hookimpl(trylast=True)          # (once pytest's own display is there)
def pytest_configure(config):
    reporter = config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        config.pluginmanager.register(LetGo(reporter), "kontor-let-go")


# The tests that take more than a minute or two, the longest of each part of a version's run first: side by side they were
# handed out as they stand in their files -- the two tours one behind the other on one core, the other three long done. A new
# long one that is missing here costs time only (test_workflows.SideBySide: each name is one).
LONG = ("tests/test_tour.py::PageTourTest::test_tour_webkit", "tests/test_tour.py::PageTourTest::test_tour_chromium",
        "tests/test_data_worlds.py::Figures::test_fixed_worlds", "tests/test_data_worlds.py::Pages::test_fixed_worlds",
        "tests/test_data_worlds.py::Pages::test_fixed_worlds_second_third", "tests/test_data_worlds.py::Pages::test_fixed_worlds_last_third",
        "tests/test_update_guard.py::Program::test_who_asks_the_sealed_reader", "tests/test_update_guard.py::Program::test_changes_to_guarded_places",
        "tests/test_python.py::Guard::test_a_later_change_is_one_entry_about_python", "tests/test_python.py::Guard::test_inside_the_three_files_every_change_is_shown",
        "tests/test_sequences.py::Sequences::test_random_sequences", "tests/test_settings_values.py::EveryValue::test_every_value_of_every_setting",
        "tests/test_attacks.py::Attacks::test_random_attacks",
        "tests/test_e2e.py::BrowserTest::test_ui", "tests/test_e2e.py::CoreTests::test_update_install_from_archive",
        "tests/test_assistant.py::Meanwhile::test_random_meanwhile", "tests/test_assistant.py::Browser::test_panel")


def spread(names, cores):
    """The order in which pytest-xdist hands them out (--dist worksteal: a run of neighbours for each core, the lengths as it
    reckons them) with one of LONG at the beginning of each core's run; the others stay as they are."""
    first = [x for x in LONG if x in names][:cores]
    rest, out = [x for x in names if x not in first], []
    for i in range(cores):
        n = (len(names) - len(out)) // (cores - i)
        if first and n:
            out.append(first.pop(0)); n -= 1
        out, rest = out + rest[:n], rest[n:]
    return out + first + rest


def pytest_collection_modifyitems(config, items):
    cores = getattr(config, "workerinput", {}).get("workercount", 1)
    if cores > 1:
        at = {}
        for x in items:
            at.setdefault(x.nodeid, []).append(x)
        items[:] = [at[x].pop(0) for x in spread([x.nodeid for x in items], cores)]


def pytest_runtest_logreport(report):
    """KONTOR_RED: the tests that are red, one a line -- also one of which only a subTest is, one whose class could not be set up
    or taken down, one whose process died (pytest's own list for --last-failed forgets the first of these). Written by the process
    that hears of all of them, not by those that run them side by side."""
    path = os.environ.get("KONTOR_RED")
    if path and report.failed and not os.environ.get("PYTEST_XDIST_WORKER"):
        with open(path, "a", encoding="utf-8") as f:
            f.write(report.nodeid + "\n")


def pytest_collectreport(report):
    """... and that a file of tests could not be read at all: none of its tests is in the list, a second run of the red ones alone
    would not miss them (.github/side_by_side.py, NOT_A_TEST)."""
    path = os.environ.get("KONTOR_RED")
    if path and report.failed and not os.environ.get("PYTEST_XDIST_WORKER"):
        with open(path, "a", encoding="utf-8") as f:
            f.write("not collected\n")
