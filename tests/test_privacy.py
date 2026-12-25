"""The repository is public: no personal data in any file (names, accounts, IBANs, amounts, paths). What a machine can check:
no IBANs, e-mail addresses or home folders outside the made-up test data (and the demo's, demo.py) -- and there only the
sample IBANs from banks' documentation, example addresses and placeholder folders."""
import os
import re
import subprocess
import tempfile
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# public sample IBANs from banks' documentation (some with a changed last digit for a second account) -- add one here only
# if it is such a sample, never a real account
SAMPLE_IBANS = {"DE02100100100006820101", "DE02100100100006820102", "DE02100500000054540402", "DE02120300000000202051",
                "DE02300209000106531065", "DE02500105170137075030", "DE02500105170137075031", "DE02500105170137075032",
                "DE02701500000000594937", "DE02701500000000594938"}
# (it may stand right behind the word IBAN or an underscore: "Umsaetze_DE02...csv")
IBAN = re.compile(r"(?:(?<![A-Za-z0-9])|(?<=IBAN))[A-Z]{2}\d{2}(?:[0-9A-Z]{12,30}|(?: [0-9A-Z]{4}){3,7}(?: [0-9A-Z]{1,3})?)(?![A-Za-z0-9])")
# ... and an IBAN written any other way: in small letters, in groups of any size, with blanks (also the ones that do not
# break), hyphens, dots, %20 or a line break between them -- drawn together, then its country and check digits must fit
BETWEEN = r"(?:[ \t    .-]|%20|\r?\n[ \t]*)"
LOOSE = re.compile(r"(?i)(?:(?<![A-Za-z0-9])|(?<=IBAN))[A-Z]{2}\d{2}(?:" + BETWEEN + r"{0,3}[0-9A-Z]){11,30}(?![0-9A-Z])")       # (not the start of a longer run: a hash)
MAIL = re.compile(r"[\w.%+-]+@(?:[^\W_]|-)+(?:\.(?:[^\W_]|-)+)*\.[^\W\d_]{2,}")
# (x: the placeholder; runner: GitHub's machines -- each only as the whole name: with more behind a hyphen or a dot it is a name)
HOME = re.compile(r"/Users/(?!(?:x|runner)(?!\.?[\w-])|<)[^\W_][\w.-]*")
DOCUMENTS = (".pdf", ".zip", ".xlsx")                      # nobody looks into them here, and they are what a bank or a tenant sends: never in the repository
BINARY = (".png", ".jpg", ".jpeg", ".gif", ".ico", ".icns", ".woff", ".woff2") + DOCUMENTS
# The countries that have IBANs (the registry of ISO 13616). Two letters, two digits and groups of four are an IBAN with one
# of them in front -- whatever the check digits say: an account number with a digit changed is still one. Any other two
# letters ("DL01 2026 2027 2028": a loan and three years) only when the check digits fit (a country that joined since).
IBAN_COUNTRIES = frozenset(
    "AD AE AL AT AZ BA BE BG BH BI BR BY CH CR CY CZ DE DJ DK DO EE EG ES FI FK FO FR GB GE GI GL GR GT HN HR HU IE IL IQ IS IT JO KW KZ LB LC LI LT LU "
    "LV LY MC MD ME MK MN MR MT MU NI NL NO OM PK PL PS PT QA RO RS RU SA SC SD SE SI SK SM SO ST SV TL TN TR UA VA VG XK YE".split())
NO_ADDRESS = re.compile(r"(?i)(?:.*@[1-4]x\.(?:png|jpe?g|gif|webp|icns|ico|svg|pdf)|git@(?:github|gitlab)\.com)")     # icon@2x.png; git@github.com:owner/name


def fits(text):
    """Check digits that fit the letters and digits after them (ISO 7064, 97-10)."""
    return int("".join(str(int(c, 36)) for c in text[4:] + text[:4])) % 97 == 1


def is_iban(text):
    """Letters and digits that are an account's number: an IBAN country in front, or check digits that fit."""
    return text[:2] in IBAN_COUNTRIES or fits(text)


def ibans(text):
    """The IBANs in a text, each drawn together to its letters and digits, in the order they stand: in the usual writing
    (capitals, in one piece or in groups of four) as is_iban says; written any other way (LOOSE) with an IBAN country in
    front and check digits that fit -- up to the end of one of its groups (what follows may be the next word)."""
    found, usual = [], []
    for m in IBAN.finditer(text):
        usual.append(m.span())
        if is_iban(m.group(0).replace(" ", "")):
            found.append((m.start(), m.group(0).replace(" ", "")))
    for m in LOOSE.finditer(text):
        iban = ""
        for group in [] if any(a <= m.start() < b for a, b in usual) else re.split(BETWEEN + "+", m.group(0).upper()):
            iban += group
            if 15 <= len(iban) <= 34 and iban[:2] in IBAN_COUNTRIES and fits(iban):
                found.append((m.start(), iban))
                break
    return [iban for _, iban in sorted(found)]


def files():
    try:
        # (-z: names as they are -- without it Git writes one with an umlaut in quotes and numbers, and the file went unread)
        out = subprocess.run(["git", "-C", ROOT, "ls-files", "-coz", "--exclude-standard"], capture_output=True, check=True).stdout
        names = [os.fsdecode(n) for n in out.split(b"\0") if n]
    except (OSError, subprocess.CalledProcessError):
        names = [os.path.relpath(os.path.join(r, f), ROOT) for r, _, fs in os.walk(ROOT) if "/." not in r for f in fs]
    return [n for n in names if not n.lower().endswith(BINARY) and os.path.isfile(os.path.join(ROOT, n))]


def made_up(name):
    """A file of the tests' and the demo's world: made-up data, where the sample IBANs may stand."""
    return name.startswith("tests/") or name == "src/server/demo.py"


def without_claude(text):
    """A commit's words without the address Claude signs with: nobody's."""
    return text.replace("noreply@" + "anthropic.com", "")


def found_in(name, text, made_up=False):
    """What of a text looks personal, each as "<name>: what" -- made_up: the tests' and the demo's world, where the sample IBANs
    may stand. Also asked by .claude/tools/release.py for a version's subject and changelog points: they are published too."""
    found = []
    for iban in ibans(text):
        if not (made_up and iban in SAMPLE_IBANS):
            found.append("%s: IBAN %s…" % (name, iban[:6]))
    for m in MAIL.finditer(text):
        domain = m.group(0).rsplit("@", 1)[1].lower()
        if domain not in ("example.com", "example.org", "example.net") and domain.rsplit(".", 1)[-1] not in ("invalid", "example", "test") \
                and not NO_ADDRESS.fullmatch(m.group(0)):          # (the names kept free for examples: nobody has an address there)
            found.append("%s: e-mail address @%s" % (name, domain))
    for m in HOME.finditer(text):
        found.append("%s: home folder %s" % (name, m.group(0)[:12]))
    return found


class PrivacyTests(unittest.TestCase):
    def test_no_documents_in_the_repository(self):
        """A PDF, an Excel file, an archive: nothing here can look into it -- the tests make theirs while they run."""
        try:
            listed = subprocess.run(["git", "-C", ROOT, "ls-files", "-coz", "--exclude-standard"], capture_output=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("kein Git-Arbeitsstand")
        self.assertEqual([n for n in map(os.fsdecode, listed.split(b"\0")) if n.lower().endswith(DOCUMENTS)], [])

    def test_no_personal_data_in_the_repository(self):
        found = []
        for name in files():
            found += found_in("file name", name)
            try:
                text = open(os.path.join(ROOT, name), encoding="utf-8").read()
            except OSError:
                continue
            except UnicodeDecodeError:
                found.append("%s: no text that can be searched (a picture and the like: BINARY)" % name)
                continue
            found += found_in(name, text, made_up(name))
        self.assertEqual(found, [])

    def test_every_file_is_read_whatever_its_name(self):
        """A name with an umlaut, a blank or a quote: Git's list writes it in quotes unless asked not to -- its file was never read."""
        name = 'Kontoauszüge "neu".csv'
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "init", "-q", d], check=True, capture_output=True)
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write("x\n")
            with unittest.mock.patch.dict(globals(), ROOT=d):
                self.assertEqual(files(), [name])

    def test_finds_what_it_looks_for(self):
        # the patterns themselves (release.py reads a version's subject and changelog points with them): made up, put together here
        iban, mail, home = "DE02 1001 0010 0006 8201 01", "someone" + chr(64) + "posteo.de", "/Users/" + "anna/Documents"
        self.assertEqual(found_in("x", "Konto %s, %s, %s" % (iban, mail, home)), ["x: IBAN DE0210…", "x: e-mail address @posteo.de", "x: home folder " + home[:11]])
        self.assertEqual(found_in("tests/x", "Konto " + iban, True), [])                # a bank's sample IBAN, in the tests' world only
        # as names of files have them: behind an underscore or the word itself, before one; an address with an umlaut in it
        whole = iban.replace(" ", "")
        for name in ("Umsaetze_%s.csv" % whole, "konto_%s_2026" % whole, "IBAN%s" % whole, "iban%s" % whole.lower(), "x_" + iban):
            self.assertEqual(found_in("x", name), ["x: IBAN DE0210…"], name)
        self.assertEqual(found_in("x", "anna" + chr(64) + "müller-bau.de"), ["x: e-mail address @müller-bau.de"])
        self.assertEqual(found_in("x", "Zugang: Mail an hilfe" + chr(64) + "example.org, Ordner /Users/x/Kontor, 3.17.175"), [])

    def test_what_only_looks_like_it_passes(self):
        # subjects and changelog points with these were refused (the second review): a picture for sharp screens, a
        # repository's address for Git, the folder of GitHub's machines, two letters and a few years or numbers
        for harmless in ("Mac-App: Symbol icon@2x.png schärfer, auch Icon@3x.PNG", "Entwicklung: git@github.com:o/r.git als origin, ssh://git@github.com/o/r.git",
                         "Entwicklung: Runner-Pfad /Users/runner/work auf macos-15", "Bilanz: Darlehen DL01 2026 2027 2028 fortgeschrieben",
                         "Entwicklung: Schlüssel ED25 5190 ABCD EF01 im Test", "Konten: Kontonummer AB12 3456 7890 1234 (erfunden)",
                         "Entwicklung: TS26 1201 0514 2500 als Zeitstempel", "Belege: Rechnung RE2026 0001 0002 0003 erkannt",
                         "Wertpapiere: ISIN DE0005140008 und US0378331005 über OpenFIGI", "Entwicklung: actions/checkout@v7, eslint@9, playwright@1.49.0",
                         "Hilfe: support@kontor.invalid als Beispiel", "Entwicklung: git@gitlab.com:o/r.git als zweiter Ort",
                         "Entwicklung: Platzhalter /Users/x. Der Runner arbeitet in /Users/runner", "Tests: Ordner /Users/x/Library und /Users/<name>/x"):
            self.assertEqual(found_in("x", harmless), [], harmless)
        # ... and the real thing is found as before -- an address at any host, a home folder with a name, an IBAN of any country
        # that has them (also with a digit changed), and of any other when its check digits fit (all put together here)
        at = chr(64)
        for real, what in (("icon" + at + "posteo.de", "e-mail address @posteo.de"), ("gitte" + at + "web.de", "e-mail address @web.de"),
                           ("2x" + at + "firma.io", "e-mail address @firma.io"), ("noreply" + at + "anthropic.com", "e-mail address @anthropic.com"),
                           ("/Users/" + "runner2/x", "home folder"), ("/Users/" + "Anna.Muster/Documents", "home folder"),
                           # (the third review: an address at a server of one's own that begins with git; a name behind the placeholders)
                           ("git" + at + "muster-familie.de:kontor.git", "e-mail address @muster-familie.de"), ("Git" + at + "git.firma.io", "e-mail address @git.firma.io"),
                           ("/Users/" + "runner-anna/x", "home folder"), ("/Users/" + "runner.anna/x", "home folder"), ("/Users/" + "x-anna/Kontor", "home folder"),
                           ("/Users/" + "x.anna", "home folder"), ("/Users/" + "1anna/x", "home folder"), ("/Users/" + "Özlem/x", "home folder"),
                           ("AT61" + " 1904 3002 3457 3201", "IBAN AT6119"), ("DE99" + " 1001 0010 0006 8201 01", "IBAN DE9910"),
                           ("GB82" + "WEST12345698765432", "IBAN GB82WE")):
            self.assertEqual(len(found_in("x", "Hilfe: %s eingetragen" % real)), 1, real); self.assertIn(what, found_in("x", real)[0], real)
        rest = "1001" "0010" "0006" "8201"                                      # a country not in the list: by its check digits
        check = 98 - int("".join(str(int(c, 36)) for c in rest + "ZZ00")) % 97
        self.assertEqual(found_in("x", "ZZ%02d " % check + " ".join(rest[i:i + 4] for i in range(0, 16, 4))), ["x: IBAN ZZ%02d10…" % check])
        self.assertEqual(found_in("x", "ZZ%02d " % ((check + 1) % 97 or 1) + " ".join(rest[i:i + 4] for i in range(0, 16, 4))), [])
        self.assertTrue(all(len(c) == 2 and c.isupper() for c in IBAN_COUNTRIES)); self.assertGreater(len(IBAN_COUNTRIES), 80)

    def test_an_iban_however_it_is_written(self):
        # the third review: in small letters, with two blanks, blanks that do not break, hyphens, dots, %20 or a line break
        # between the groups, in groups of another size -- all of these went through. Drawn together, then checked.
        iban = "DE02 1001 0010 0006 8201 01"                                   # (a bank's public sample)
        for written in (iban.lower(), iban.replace(" ", "").lower(), iban.replace(" ", "  "), iban.replace(" ", " "), iban.replace(" ", " "),
                        iban.replace(" ", "-"), iban.replace(" ", "."), iban.replace(" ", "%20"), iban[:14] + "\n" + iban[15:], iban[:14] + "\r\n    " + iban[15:],
                        "DE02 10010010 0006820101", "DE02 100100100006820101", "De02 1001 0010 0006 8201 01", iban.lower() + " giro", "de02 1001-0010 0006.8201 01"):
            self.assertEqual(found_in("x", "Hilfe: Konto %s eingetragen" % written), ["x: IBAN DE0210…"], written)
            self.assertEqual(found_in("tests/x", written, True), [], written)   # the sample, in the tests' world: as before
        self.assertEqual(found_in("x", "gb82" + " west 1234 5698 7654 32"), ["x: IBAN GB82WE…"])       # (put together here: the documentation's sample)
        self.assertEqual(found_in("x", iban + ", " + iban.lower()), ["x: IBAN DE0210…"] * 2)
        # ... and what only begins like one stays: a hash (the first one this found was SHA-256 of "abc": a country's letters,
        # two digits, and by chance check digits that fit), words, a version, a date
        for harmless in ("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", "Entwicklung: at40 und dann noch viel mehr als zwanzig Zeichen",
                         "is24 hours of sunlight in summer and none in winter", "Belege: no12.34.56.78.90.12.34.56 als Nummer", "Mac-App: de15-2026-01-01-12-00-00.log"):
            self.assertEqual(found_in("x", harmless), [], harmless)


if __name__ == "__main__":
    unittest.main()
