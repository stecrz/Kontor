"""Where the program's files are, for the tests: the parts lie in src/<area>/ and are imported by their name, as Kontor
does it (kontor.sources). Loading this puts the program folder and those folders on the path."""
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
SOURCES = [os.path.join(SRC, d) for d in sorted(os.listdir(SRC)) if d[:1] not in "._" and os.path.isdir(os.path.join(SRC, d))]
sys.path[:0] = [p for p in SOURCES + [ROOT] if p not in sys.path]


def path(name: str) -> str:
    """A file of the program by its name ("service.py", "mm_bridge.jxa", "VERSION"): in src/<area>/, else in the program folder."""
    for d in SOURCES:
        if os.path.exists(os.path.join(d, name)):
            return os.path.join(d, name)
    return os.path.join(ROOT, name)


def rel(name: str) -> str:
    """The same as a path in the repository ("src/server/service.py")."""
    return os.path.relpath(path(name), ROOT).replace(os.sep, "/")


def files(pattern: str = "*.py") -> list:
    """The program's files of a kind: in the program folder and in src/<area>/ (full paths, by name)."""
    return sorted(glob.glob(os.path.join(ROOT, pattern)) + [p for d in SOURCES for p in glob.glob(os.path.join(d, pattern))],
                  key=os.path.basename)
