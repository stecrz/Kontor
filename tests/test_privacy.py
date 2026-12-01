"""The repository is public: no personal data in any file (names, accounts, IBANs, amounts, paths). What a machine can check:
no IBANs, e-mail addresses or home folders outside the made-up test data (and the demo's, demo.py) -- and there only the
sample IBANs from banks' documentation, example addresses and placeholder folders."""
import os
import re
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# public sample IBANs from banks' documentation (some with a changed last digit for a second account) -- add one here only
# if it is such a sample, never a real account
SAMPLE_IBANS = {"DE02100100100006820101", "DE02100100100006820102", "DE02100500000054540402", "DE02120300000000202051",
                "DE02300209000106531065", "DE02500105170137075030", "DE02500105170137075031", "DE02500105170137075032",
                "DE02701500000000594937", "DE02701500000000594938"}
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[0-9A-Z]{12,30}|(?: [0-9A-Z]{4}){3,7}(?: [0-9A-Z]{1,3})?)\b")
MAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
HOME = re.compile(r"/Users/(?!x\b|runner\b|<)[A-Za-z][\w.-]*")      # (x: the placeholder; runner: GitHub's machines)
BINARY = (".png", ".jpg", ".jpeg", ".gif", ".ico", ".icns", ".pdf", ".zip", ".xlsx", ".woff", ".woff2")
# The countries that have IBANs (the registry of ISO 13616). Two letters, two digits and groups of four are an IBAN with one
# of them in front -- whatever the check digits say: an account number with a digit changed is still one. Any other two
# letters ("DL01 2026 2027 2028": a loan and three years) only when the check digits fit (a country that joined since).
IBAN_COUNTRIES = frozenset(
    "AD AE AL AT AZ BA BE BG BH BI BR BY CH CR CY CZ DE DJ DK DO EE EG ES FI FK FO FR GB GE GI GL GR GT HN HR HU IE IL IQ IS IT JO KW KZ LB LC LI LT LU "
    "LV LY MC MD ME MK MN MR MT MU NI NL NO OM PK PL PS PT QA RO RS RU SA SC SD SE SI SK SM SO ST SV TL TN TR UA VA VG XK YE".split())
NO_ADDRESS = re.compile(r"(?i)(?:.*@[1-4]x\.(?:png|jpe?g|gif|webp|icns|ico|svg|pdf)|git@.*)")       # icon@2x.png; git@github.com:owner/name


def is_iban(text):
    """Letters and digits that are an account's number: an IBAN country in front, or check digits that fit (ISO 7064, 97-10)."""
    return text[:2] in IBAN_COUNTRIES or int("".join(str(int(c, 36)) for c in text[4:] + text[:4])) % 97 == 1


def files():
    try:
        out = subprocess.run(["git", "-C", ROOT, "ls-files", "-co", "--exclude-standard"], capture_output=True, text=True, check=True).stdout
        names = [n for n in out.splitlines() if n]
    except (OSError, subprocess.CalledProcessError):
        names = [os.path.relpath(os.path.join(r, f), ROOT) for r, _, fs in os.walk(ROOT) if "/." not in r for f in fs]
    return [n for n in names if not n.lower().endswith(BINARY) and os.path.isfile(os.path.join(ROOT, n))]


def found_in(name, text, made_up=False):
    """What of a text looks personal, each as "<name>: what" -- made_up: the tests' and the demo's world, where the sample IBANs
    may stand. Also asked by .claude/tools/release.py for a version's subject and changelog points: they are published too."""
    found = []
    for m in IBAN.finditer(text):
        iban = m.group(0).replace(" ", "")
        if is_iban(iban) and not (made_up and iban in SAMPLE_IBANS):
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
    def test_no_personal_data_in_the_repository(self):
        found = []
        for name in files():
            try:
                text = open(os.path.join(ROOT, name), encoding="utf-8").read()
            except (UnicodeDecodeError, OSError):
                continue
            found += found_in(name, text, name.startswith("tests/") or name == "src/server/demo.py")      # made-up data: the tests' and the demo's world
        self.assertEqual(found, [])

    def test_finds_what_it_looks_for(self):
        # the patterns themselves (release.py reads a version's subject and changelog points with them): made up, put together here
        iban, mail, home = "DE02 1001 0010 0006 8201 01", "someone" + chr(64) + "posteo.de", "/Users/" + "anna/Documents"
        self.assertEqual(found_in("x", "Konto %s, %s, %s" % (iban, mail, home)), ["x: IBAN DE0210…", "x: e-mail address @posteo.de", "x: home folder " + home[:11]])
        self.assertEqual(found_in("tests/x", "Konto " + iban, True), [])                # a bank's sample IBAN, in the tests' world only
        self.assertEqual(found_in("x", "Zugang: Mail an hilfe" + chr(64) + "example.org, Ordner /Users/x/Kontor, 3.17.175"), [])

    def test_what_only_looks_like_it_passes(self):
        # subjects and changelog points with these were refused (the second review): a picture for sharp screens, a
        # repository's address for Git, the folder of GitHub's machines, two letters and a few years or numbers
        for harmless in ("Mac-App: Symbol icon@2x.png schärfer, auch Icon@3x.PNG", "Entwicklung: git@github.com:o/r.git als origin, ssh://git@github.com/o/r.git",
                         "Entwicklung: Runner-Pfad /Users/runner/work auf macos-15", "Bilanz: Darlehen DL01 2026 2027 2028 fortgeschrieben",
                         "Entwicklung: Schlüssel ED25 5190 ABCD EF01 im Test", "Konten: Kontonummer AB12 3456 7890 1234 (erfunden)",
                         "Entwicklung: TS26 1201 0514 2500 als Zeitstempel", "Belege: Rechnung RE2026 0001 0002 0003 erkannt",
                         "Wertpapiere: ISIN DE0005140008 und US0378331005 über OpenFIGI", "Entwicklung: actions/checkout@v7, eslint@9, playwright@1.49.0",
                         "Hilfe: support@kontor.invalid als Beispiel"):
            self.assertEqual(found_in("x", harmless), [], harmless)
        # ... and the real thing is found as before -- an address at any host, a home folder with a name, an IBAN of any country
        # that has them (also with a digit changed), and of any other when its check digits fit (all put together here)
        at = chr(64)
        for real, what in (("icon" + at + "posteo.de", "e-mail address @posteo.de"), ("gitte" + at + "web.de", "e-mail address @web.de"),
                           ("2x" + at + "firma.io", "e-mail address @firma.io"), ("noreply" + at + "anthropic.com", "e-mail address @anthropic.com"),
                           ("/Users/" + "runner2/x", "home folder"), ("/Users/" + "Anna.Muster/Documents", "home folder"),
                           ("AT61" + " 1904 3002 3457 3201", "IBAN AT6119"), ("DE99" + " 1001 0010 0006 8201 01", "IBAN DE9910"),
                           ("GB82" + "WEST12345698765432", "IBAN GB82WE")):
            self.assertEqual(len(found_in("x", "Hilfe: %s eingetragen" % real)), 1, real); self.assertIn(what, found_in("x", real)[0], real)
        rest = "1001" "0010" "0006" "8201"                                      # a country not in the list: by its check digits
        check = 98 - int("".join(str(int(c, 36)) for c in rest + "ZZ00")) % 97
        self.assertEqual(found_in("x", "ZZ%02d " % check + " ".join(rest[i:i + 4] for i in range(0, 16, 4))), ["x: IBAN ZZ%02d10…" % check])
        self.assertEqual(found_in("x", "ZZ%02d " % ((check + 1) % 97 or 1) + " ".join(rest[i:i + 4] for i in range(0, 16, 4))), [])
        self.assertTrue(all(len(c) == 2 and c.isupper() for c in IBAN_COUNTRIES)); self.assertGreater(len(IBAN_COUNTRIES), 80)


if __name__ == "__main__":
    unittest.main()
