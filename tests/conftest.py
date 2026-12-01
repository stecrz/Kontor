"""pytest: the program's parts are found as Kontor finds them (program.py). And on GitHub a browser that is not there is an
error, not a skip: the workflows name the browsers their run installs in KONTOR_BROWSERS ("chromium,webkit"); a test that
would skip for the lack of one of them -- playwright not there, Safari's engine not installed -- fails instead, so a run
cannot turn green without the pages having been looked at (locally, without that variable, such tests skip as ever)."""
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
