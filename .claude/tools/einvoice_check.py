#!/usr/bin/env python3
"""Checks Kontor's e-invoices (src/documents/einvoice.py, the PDF/A-3 parts of pdf_write.py) against what is published for the format: the
schema and the rules (Schematron) of ZUGFeRD / Factur-X, profile EN 16931, and PDF/A-3 b with veraPDF. By hand after a change there --
the tests (test_letters.EInvoice) hold the same form without anything from outside.

    python3 .claude/tools/einvoice_check.py [how many random invoices, 60]

Fetches two fixed files from Maven Central (their SHA-256 below) into a folder in the temporary directory, and lxml and saxonche from
PyPI into a venv there; needs Java. Nothing of it goes into the repository."""
import glob
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MAVEN = "https://repo1.maven.org/maven2/"
RULES = (MAVEN + "com/helger/phive/rules/phive-rules-zugferd/5.1.4/phive-rules-zugferd-5.1.4.jar", "38f7cb83a80577ef1a0565e7f88383c4a2154cf12acde9c3360d7fa0a0d93df3")
VERA = (MAVEN + "org/verapdf/apps/greenfield-apps/1.28.2/greenfield-apps-1.28.2.jar", "687d4d8bcfec48c9f7e931cf78ed061f1eeccfba55d4cdc000ba9b4d8aa46ce6")
XSD, XSLT = "external/schemas/2.6/en16931/FACTUR-X_EN16931.xsd", "external/schematron/2.6/FACTUR-X_EN16931.xslt"
CHECK = '''
import glob, sys
from lxml import etree
import saxonche
schema = etree.XMLSchema(etree.parse(sys.argv[1])); NS = {"s": "http://purl.oclc.org/dsdl/svrl"}; bad = 0
with saxonche.PySaxonProcessor(license=False) as pr:
    rules = pr.new_xslt30_processor().compile_stylesheet(stylesheet_file=sys.argv[2])
    files = sorted(glob.glob(sys.argv[3] + "/*.xml"))
    for f in files:
        says = [] if schema.validate(etree.parse(f)) else [str(e) for e in schema.error_log]
        got = etree.fromstring(rules.transform_to_string(source_file=f).encode())
        says += ["%s: %s" % (x.get("id"), " ".join("".join(x.itertext()).split())) for k in ("failed-assert", "successful-report") for x in got.findall(".//s:" + k, NS)]
        if says:
            bad += 1; print(f, *says[:5], sep="\\n  ")
print("Schema und Regeln: %d von %d ohne Befund" % (len(files) - bad, len(files)))
sys.exit(1 if bad or not files else 0)
'''


def fetched(what, folder):
    url, sha = what
    path = os.path.join(folder, url.rsplit("/", 1)[1])
    if not os.path.exists(path):
        urllib.request.urlretrieve(url, path + ".part"); os.replace(path + ".part", path)
    with open(path, "rb") as f:
        if hashlib.sha256(f.read()).hexdigest() != sha:
            os.remove(path)
            sys.exit("nicht die erwartete Datei: " + url)
    return path


def invoices(folder, n):
    """n invoices of random made-up companies and leases and as many service charge statements, as the tests draw them
    (test_letters.EInvoice), and one with an embedded font."""
    sys.path.insert(0, os.path.join(HERE, "tests"))
    import random
    import test_letters as T
    t, made = T.EInvoice("test_random_e_invoices"), []
    for name in ("rent_invoice", "charges_statement"):
        def kept(*a, real=getattr(T.LT, name), **kw):
            made.append(real(*a, **kw))
            return made[-1]
        setattr(T.LT, name, kept)
    for seed in range(n):
        t.random_case(random.Random("e-invoice %d" % seed)); t.random_statement(random.Random("statement %d" % seed))
    faces = []
    for p in sorted(glob.glob("/usr/share/fonts/**/*Sans-Regular.ttf", recursive=True) + glob.glob("/usr/share/fonts/**/*Sans.ttf", recursive=True)):
        with open(p, "rb") as f:
            try:
                faces += [x for x in T.PF.faces(f.read()) if x.embeddable]
            except T.PF.FontError:
                continue
    for i, face in enumerate(faces[:2]):
        with open(os.path.join(folder, "font%d.pdf" % i), "wb") as f:
            f.write(t.made(no="MV-2027-%02d" % i, fonts=T.P.embedded((face, face)))[1])
    for i, pdf in enumerate(made):
        for name, (data, _kind) in T.attached(pdf).items():
            with open(os.path.join(folder, "%04d.xml" % i), "wb") as f:
                f.write(data)


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    keep = os.path.join(tempfile.gettempdir(), "kontor-einvoice-check"); os.makedirs(keep, exist_ok=True)
    rules, vera = fetched(RULES, keep), fetched(VERA, keep)
    with zipfile.ZipFile(rules) as z:
        z.extractall(os.path.join(keep, "rules"), [x for x in z.namelist() if re.match(r"external/schem(as|atron)/2\.6/", x)])
    py = os.path.join(keep, "venv", "bin", "python")
    if not os.path.exists(py):
        subprocess.run([sys.executable, "-m", "venv", os.path.join(keep, "venv")], check=True)
        subprocess.run([py, "-m", "pip", "install", "-q", "lxml", "saxonche"], check=True)
    with tempfile.TemporaryDirectory(prefix="kontor-einvoices-") as d:
        invoices(d, n)
        ok = subprocess.run([py, "-I", "-c", CHECK, os.path.join(keep, "rules", XSD), os.path.join(keep, "rules", XSLT), d]).returncode == 0
        pdfs = sorted(glob.glob(os.path.join(d, "*.pdf")))
        if not pdfs:
            print("PDF/A: nicht geprüft (keine Schrift gefunden, die sich einbetten lässt)")
            return 0 if ok else 1
        out = subprocess.run(["java", "-cp", vera, "org.verapdf.apps.GreenfieldCliWrapper", "-f", "3b", "--format", "text", "-v"] + pdfs, capture_output=True, text=True).stdout
        good = len(re.findall(r"^PASS ", out, re.M))
        print("PDF/A-3b (veraPDF): %d von %d bestanden" % (good, len(pdfs)))
        if good < len(pdfs):
            print(out)
        return 0 if ok and good == len(pdfs) else 1


if __name__ == "__main__":
    sys.exit(main())
