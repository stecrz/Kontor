"""The text of a receipt and the transaction it belongs to -- for the assistant (a file dropped into the chat) and Kontor itself.

* Text: a PDF's text layer or Apple's text recognition, on this Mac only: a small Swift helper (receipt_ocr.swift), compiled once
  into Kontor's program folder, gets the file on stdin and prints its text. It always runs in the macOS sandbox, whatever is set
  for the assistant's model -- no network, no other programs, no Apple events, writes only into a folder of its own made for this
  run (never into Kontor's temporary folders), reads nothing in the home folder (so neither Kontor's nor MoneyMoney's data) --
  with a time and size limit, and ends. Elsewhere (not a Mac) there is no text: said so, nothing guessed.
* What it says (read_fields): amounts, the total, dates, IBANs and the issuer, from the text by fixed rules -- no model involved.
* Which transaction (candidates): Kontor's own transactions ranked by amount, date, IBAN and name; each with its differences.
The file itself is never written here: storing it as a receipt is receipts.Belege, after the user's click."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unicodedata
import base64
import binascii
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

from i18n import tr
import harden

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))       # the program folder (this file: src/<area>/)
HELPER_SRC = os.path.join(HERE, "receipt_ocr.swift")
HELPER_DIR = os.path.join(ROOT, ".receipt_ocr")
HELPER_BIN = os.path.join(HELPER_DIR, "receipt_ocr")
SANDBOX = "/usr/bin/sandbox-exec"
MAX_INPUT = 60 * 1024 * 1024             # as a receipt file (receipts.MAX_FILE)
MAX_TEXT = 20000
MAX_PAGES = 10                           # pages whose text is read (receipt_ocr.swift: maxPages)
SECONDS = 90
MAX_LAYOUT = 60 * 1024 * 1024            # the words of all pages with their places, as JSON
LAYOUT_SECONDS = 300                     # many pages, scanned ones through text recognition
MAX_PICTURES = 80 * 1024 * 1024          # the pictures of all pages, as JSON (60 pages of about 300 KB, in base64)
MAX_PAGE_PICTURE = 4 * 1024 * 1024       # one of them
MAX_EMBEDDED = 20 * 1024 * 1024          # the XML of an electronic invoice inside a PDF (einvoice_read.MAX_XML)


class TextUnavailable(Exception):
    """No text recognition here (not a Mac, Apple's developer tools missing): the reason, in the user's words."""


class TextFailed(TextUnavailable):
    """The reader ran, but this one file gave no text (it failed on it, or took too long): the reason, in the user's words."""


def _profile(home: str, data_dir: str, work: str) -> str:
    """The sandbox of the helper: as llm_local's "strict", no connection at all, and writing only into its own folder of this run
    and the system's caches (text recognition keeps its models there) -- never into Kontor's temporary folders (kontor-..., where
    e.g. the helper for MoneyMoney's password is built) nor into the compilers' module caches among the caches."""
    q = lambda p: json.dumps(os.path.realpath(p), ensure_ascii=False)
    return "\n".join([
        "(version 1)", "(allow default)", "(deny network*)",
        "(deny process-exec*)", "(allow process-exec* (literal %s))" % q(HELPER_BIN),
        "(deny appleevent-send)", "(deny lsopen)", "(deny signal)", "(allow signal (target self))",
        '(deny mach-lookup (global-name "com.apple.pasteboard.1"))',
        "(deny file-write*)",
        '(allow file-write* (subpath %s) (regex #"^/private/var/folders/[^/]+/[^/]+/C/") (literal "/dev/null"))' % q(work),
        '(deny file-write* (regex #"^/private/var/folders/[^/]+/[^/]+/C/(clang|org\\.llvm\\.clang)"))',      # (the compilers' modules: Kontor's helpers are built from them)
        '(deny file-write* (regex #"/kontor-[^/]*(/|$)"))',
        "(deny file-read* (subpath %s) (subpath %s))" % (q(home), q(data_dir)),
        "(allow file-read* (subpath %s))" % q(HELPER_DIR),          # its own program (Kontor's folder may lie in the home folder)
        "(allow file-read-metadata (vnode-type DIRECTORY))"])


def _sha(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


_BUILDING = threading.Lock()           # one at a time builds and signs the helper (the reading in the background, the assistant)


def _helper() -> str:
    """The compiled helper, built once (again when its source changed) -- Apple's Swift compiler, as for Touch ID."""
    with _BUILDING:
        return _built()


def _built() -> str:
    if sys.platform != "darwin":
        raise TextUnavailable(tr("s_beleg_text_nur_mac"))
    want = _sha(HELPER_SRC)
    stamp = HELPER_BIN + ".sha256"
    tmp = HELPER_BIN + ".new"
    try:
        with open(stamp) as f:
            src, built = (f.read().split() + ["", ""])[:2]
        if src == want and os.access(HELPER_BIN, os.X_OK) and _sha(HELPER_BIN) == built:      # its source, the program as built
            if (harden.notes(ROOT).get("receipts") or {}).get("recipe") == harden.recipe("receipts"):     # ... and signed
                return HELPER_BIN
            shutil.copy2(HELPER_BIN, tmp)          # built before it was hardened: hardened as it is, not built anew (swiftc may be gone)
            return _settle(tmp, want, stamp)
    except OSError:
        pass
    os.makedirs(HELPER_DIR, mode=0o700, exist_ok=True)
    try:
        r = subprocess.run(["swiftc", "-O", "-o", tmp, HELPER_SRC], capture_output=True, text=True, timeout=600)
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        r = None
    if r is None or r.returncode != 0:
        raise TextUnavailable(tr("s_beleg_text_werkzeuge"))
    return _settle(tmp, want, stamp)


def _settle(tmp: str, want: str, stamp: str) -> str:
    """The helper (tmp: beside its place) hardened, put in its place, and noted with its source and itself as signed."""
    _harden_helper(tmp)
    os.replace(tmp, HELPER_BIN)
    with open(stamp, "w") as f:
        f.write("%s %s" % (want, _sha(HELPER_BIN)))
    return HELPER_BIN


def _harden_helper(exe: str) -> None:
    """The reader, just built, with Apple's Hardened Runtime (harden.py): no other program may read a receipt from its memory.
    Tried before it reads anything of yours -- an empty file must come back as "no text"; does that not work, it keeps the
    plain signature it was built with."""
    def reads() -> str:
        try:
            r = subprocess.run([exe], input=b"", capture_output=True, timeout=60, env={"PATH": "/usr/bin:/bin"})
            out = json.loads(r.stdout.decode("utf-8")) if r.returncode == 0 else None
        except (OSError, subprocess.TimeoutExpired, ValueError, UnicodeDecodeError) as e:
            return str(e)[:200] or type(e).__name__
        if isinstance(out, dict) and out.get("how") == "none":
            return ""
        said = r.stderr.decode("utf-8", "replace").strip()             # (its own words: why -- the file was empty, no receipt in them)
        return ("exit %d: %s" % (r.returncode, " ".join(said.split())) if said else "exit %d" % r.returncode)[:200]
    try:
        harden.in_place(ROOT, "receipts", exe, reads)
    except Exception as e:                       # (whatever it is: the reader as built)
        harden.log.warning("Hardened Runtime: receipt reader not hardened (%s)", str(e)[:200])


def _ask(data: bytes, data_dir: str, layout: bool = False, word: str = "") -> Optional[bytes]:
    """The helper's answer to one file (its text, or with layout its words and their places, or with word "pictures" its pages
    as pictures, "invoices" the electronic invoice inside it) -- always the same program, in its sandbox, with nothing handed to it but the file and that one fixed word.
    None when it failed."""
    word = "layout" if layout else word if word in ("pictures", "invoices") else ""
    if not data or len(data) > MAX_INPUT:
        raise ValueError(tr("s_leere_datei") if not data else tr("s_datei_zu_gross_max_d") % (MAX_INPUT // (1024 * 1024)))
    exe = _helper()
    work = tempfile.mkdtemp(prefix="rcpt-")              # its own folder for this run (not kontor-...: those it may not write)
    try:
        r = subprocess.run([SANDBOX, "-p", _profile(os.path.expanduser("~"), data_dir, work), exe] + ([word] if word else []),
                           input=data, capture_output=True, timeout=LAYOUT_SECONDS if word in ("layout", "pictures") else SECONDS, cwd=work,
                           env={"PATH": "/usr/bin:/bin", "TMPDIR": work})
    except subprocess.TimeoutExpired:
        raise TextFailed(tr("s_beleg_text_zeit"))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return r.stdout if r.returncode == 0 else None


def text_of(data: bytes, data_dir: str) -> Dict[str, str]:
    """{"text", "how": "pdf" | "ocr" | "none"} of a receipt (PDF or picture) -- recognized on this Mac, always in the sandbox.
    TextUnavailable when it cannot be done here."""
    raw = _ask(data, data_dir)
    try:
        out = json.loads(raw[:4 * MAX_TEXT].decode("utf-8")) if raw is not None else None
    except (ValueError, UnicodeDecodeError):
        out = None
    if not isinstance(out, dict) or not isinstance(out.get("text"), str) or out.get("how") not in ("pdf", "ocr", "none"):
        raise TextFailed(tr("s_beleg_text_fehler"))
    return {"text": out["text"][:MAX_TEXT], "how": out["how"]}


def layout_of(data: bytes, data_dir: str) -> Dict[str, Any]:
    """Every page of a document (PDF or picture) with its words and where they stand -- {"pages": [{"n", "w", "h", "how",
    "items": [[x, y, width, height, text] in tenths of a point, y from the top]}], "count", "cut"} -- for its tables
    (pdf_tables.book checks every value). Recognized on this Mac, in the same sandbox. TextUnavailable when it cannot be done."""
    raw = _ask(data, data_dir, layout=True)
    try:
        out = json.loads(raw[:MAX_LAYOUT].decode("utf-8")) if raw is not None and len(raw) <= MAX_LAYOUT else None
    except (ValueError, UnicodeDecodeError, RecursionError):
        out = None
    if not isinstance(out, dict) or not isinstance(out.get("pages"), list):
        raise TextUnavailable(tr("s_beleg_text_fehler"))
    return out


def pictures_of(data: bytes, data_dir: str) -> Dict[str, Any]:
    """Every page of a PDF as the language model is shown it -- {"pages": [{"n", "jpeg": bytes}], "count", "cut"} (count: its
    pages, cut: more than were drawn). Drawn on this Mac by the same helper in the same sandbox; each picture checked (a JPEG,
    within its size, page numbers in order). TextUnavailable when it cannot be done."""
    raw = _ask(data, data_dir, word="pictures")
    try:
        out = json.loads(raw.decode("utf-8")) if raw is not None and len(raw) <= MAX_PICTURES else None
    except (ValueError, UnicodeDecodeError, RecursionError):
        out = None
    if not isinstance(out, dict) or not isinstance(out.get("pages"), list) or not isinstance(out.get("count"), int):
        raise TextUnavailable(tr("s_beleg_text_fehler"))
    pages, last = [], 0
    for p in out["pages"]:
        try:
            n, jpeg = p["n"], base64.b64decode(p["jpeg"], validate=True)
        except (KeyError, TypeError, ValueError, binascii.Error):
            continue
        if isinstance(n, int) and last < n <= out["count"] and jpeg[:3] == b"\xff\xd8\xff" and len(jpeg) <= MAX_PAGE_PICTURE:
            pages.append({"n": n, "jpeg": jpeg})
            last = n
    return {"pages": pages, "count": max(0, out["count"]), "cut": out.get("cut") is True}


def invoices_of(data: bytes, data_dir: str) -> Dict[str, Any]:
    """The electronic invoice inside a PDF (ZUGFeRD, Factur-X: an XML file with one of the names einvoice_read.EMBEDDED) --
    {"files": [{"name", "data": bytes}], "pages": its pages}; no such file in it: "files" is empty. Taken out on this Mac by the same
    helper in the same sandbox; what it says is checked (names, sizes). TextUnavailable when it cannot be done;
    einvoice_read.Unreadable("big"): one is in it, too large to read."""
    from einvoice_read import EMBEDDED, Unreadable
    raw = _ask(data, data_dir, word="invoices")
    try:
        out = json.loads(raw.decode("utf-8")) if raw is not None and len(raw) <= 4 * MAX_EMBEDDED else None
        big = out.get("big") is True
        files = [{"name": f["name"].lower(), "data": base64.b64decode(f["data"], validate=True)} for f in out["files"]]
        pages = out["pages"]
    except (ValueError, UnicodeDecodeError, RecursionError, KeyError, TypeError, AttributeError, binascii.Error):
        raise TextFailed(tr("s_beleg_text_fehler"))
    if not isinstance(pages, int) or len(files) > 4 or any(f["name"] not in EMBEDDED or len(f["data"]) > MAX_EMBEDDED for f in files):
        raise TextFailed(tr("s_beleg_text_fehler"))
    if big:                                                   # (there is one, packed or unpacked larger than Kontor reads: said, not "none in it")
        raise Unreadable("big")
    return {"files": files, "pages": max(0, pages)}


# -- what a receipt says ---------------------------------------------------------------------------------------------------------

# an amount as written, with two decimals -- never a piece of something longer (a date 14.12.2026, a figure 1.234,567 or
# 1'190.00 without its thousand) and never a rate (19,00 %); a plain space is no thousands separator (1 150,00: one at 150,00).
# A minus right behind it makes it negative (119,00-)
_AMOUNT = re.compile(r"(?<![\d.,])(?<!\d['’])([-−]?(?:\d{1,3}(?:['’]\d{3})+[.,]\d{2}|\d{1,3}(?:[.\u00a0\u202f]\d{3})*,\d{2}|\d+,\d{2}|\d{1,3}(?:,\d{3})*\.\d{2}|\d+\.\d{2}))"
                     r"(?!\d|[.,]\d|\s*%)([-−](?![\w(]))?")
_ROUND = re.compile(r"(\d{1,3}(?:\.\d{3}){1,2}|\d{1,8})[.,][-–—]{1,2}(?![\w,])")       # 45,- and 1.190,-- (45.-): a round amount
_MONEY = r"(?:€|us\$|\$|£|(?<![^\W\d_])(?:euro|eur|usd|chf|sfr|gbp|pln|czk|dkk|sek|nok|jpy)\b)"       # (as pdf_tables knows it)
_SPACED = re.compile(r"(?i)%s\s?(\d{1,3}(?: \d{3})+,\d{2})(?![\d.,])" % _MONEY)       # EUR 1 190,00: thousands parted by a blank -- read so only right behind the money
_WHOLE = re.compile(r"(?i)(\d{1,8})\s?%s|%s\s?(\d{1,8})(?![\w.,'’]|\s\d{3})" % (_MONEY, _MONEY))      # 1190 EUR, EUR 250: a whole amount, named with its money
_DAY = re.compile(r"(?:0?[1-9]|[12]\d|3[01])\.(?:0[1-9]|1[0-2])")       # 14.12: it may be a day and its month
_TIME = re.compile(r"(?:[01]?\d|2[0-3])\.[0-5]\d")                     # 14.30: it may be a time of day
_CLOCK = re.compile(r"\s?Uhr\b")
_HINTS = r"(?:bis zum|bis|zum|am|vom|ab|um|by|until|on|before|f(?:ä|ae)llig(?: am| bis| zum)?|uhrzeit|zeit|time|datum|date)"       # a day or a time of day follows
_HINT = re.compile(r"(?i)\b%s[\s:]*$" % _HINTS)
_HINTWORD = re.compile(r"(?i)%s\b[\s:]*" % _HINTS)
_WHEN = re.compile(r"\d{1,2}[./]\d{1,2}[./]\d{2,4}(?!\d)|\d{4}-\d{2}-\d{2}(?!\d)|\d{1,2}:\d{2}(?::\d{2})?(?!\d)(?:\s?Uhr\b)?")       # a date or a time of day, written out
_DAYTIME = re.compile(r"(?i)\d{1,2}\.\d{2}(?!\d)\.?(?:\s?Uhr\b)?|(?:19|20)\d\d(?![\w.,]|\s?%s)" % _MONEY)       # 14.12, 03.10., 14.30 Uhr: a day or a time of day, written short -- or a year (2025, not 2025 EUR)
_UNITS = r"(?-i:x|g|l|m|h)|×|stk|stck|st(?:ü|ue)ck|st|kg|ltr|liter|ml|cm|km|qm|m²|kwh|std|punkte|pkt|points|pcs|cent|ct"
_UNIT = re.compile(r"(?i)\s?(?:%s)(?!\w)" % _UNITS)                    # behind a figure: a quantity, no amount (12,50 kg, 3,00 Stk)
_QUANT = re.compile(r"(?i)\d+(?:[.,]\d+)?\s?(?:%s|positionen|position|pos|artikel|teile|items?)(?!\w)\.?" % _UNITS)       # 2 Artikel, 3,5 kg
_TIMES = re.compile(r"\d+(?:[.,]\d+)?\s?[x×*]\s?\d[\d.,]*")              # 3 x 4,00: so many at the price of one
_RATE = re.compile(r"\d+(?:[.,]\d+)?\s?%")
# the words that name the total: what is to pay (1st group), the invoice's amount (2nd), a sum (3rd) -- an earlier group counts
# before a later one (Gesamt 119,00 / Rabatt -19,00 / Zu zahlen 100,00). "Gesamt" only alone or with a word for money behind:
# Gesamtgewicht, Gesamtmenge and Gesamtersparnis name none
_TOTAL = re.compile(r"(?i)\b(?:(zu (?:zahlen|(?:ü|ue)berweisen)(?:der betrag)?|zahlbetrag|endbetrag|endsumme|rest(?:betrag|summe)|offener (?:rechnungs)?betrag"
                    r"|total amount due|amount due|total due|balance due|amount outstanding|outstanding (?:amount|balance)|remaining balance)"
                    r"|((?:gesamt)?rechnungs(?:end|gesamt)?betrag|rechnungssumme|invoice amount|invoice total|grand total)"
                    r"|(gesamt(?:betrag|summe|preis|kosten|brutto)?|summe|total(?: amount)?|betrag|brutto(?:betrag|summe)?))\b")
_NO_TOTAL = re.compile(r"(?i)[\s:]*(?:savings|saved|ersparnis|gespart|rabatt\w*|discount\w*|punkte|points|gewicht|weight|menge|anzahl|quantity)\b")      # behind such a word: Total savings
_NO_TOTAL_BEFORE = re.compile(r"(?i)\b\w*(?:punkte|points|rabatt|ersparnis|savings|discount)[\s:]+$")         # ... or before it: Punkte gesamt
_PART = re.compile(r"(?i)[\s:]*(?:netto|net|mwst|ust|vat|tax|mehrwertsteuer|umsatzsteuer|steuer|exkl|excl|zzgl)\b")         # right behind it (Summe netto, Total tax, Total excl. VAT) ...
_PART_BEFORE = re.compile(r"(?i)\b(?:netto|net|mwst|ust|vat|tax|steuer)[\s-]+$")                           # ... or before it (USt-Betrag): one amount there is a part, no total
_PART_LINE = re.compile(r"(?i)(?<![^\W\d_])(?:netto\w*|net|mwst|ust|vat|tax|mehrwertsteuer|umsatzsteuer|steuer)(?![^\W\d_])")      # a line of the tax or the net amount (no Taxi, no Internet)
_DIRECT = re.compile(r"(?i)[\s:*]*(?:%s[\s:*]*)?" % _MONEY)             # between such a word and its figure: a colon, the money -- "right at it"
# a word that takes something off (Gutschein, Mengenrabatt, Anzahlung, bereits bezahlt): between two sums the later one is
# what is left (_left)
_CUT = re.compile(r"(?i)gutschein|gutschrift|rabatt|nachlass|skonto|anzahlung|vorauszahlung|abschlag|abz(?:ü|ue)glich|abzgl"
                  r"|bereits (?:be|ge)zahlt|bereits beglichen|coupon|voucher|discount|down payment|already paid")
# what a till hands back is no part taken off a sum (Bar 50,00 / Rückgeld -10,00); a tip comes on top of the sum, and what was
# paid names both together (Summe 40,00 / Trinkgeld 5,00 / Bezahlt 45,00: 45,00 is the payment)
_CHANGE = re.compile(r"(?i)r(?:ü|ue)ckgeld|wechselgeld|\bzur(?:ü|ue)ck\b|\bchange\b")
_TIP = re.compile(r"(?i)\b(?:trinkgeld|tips?|gratuity)\b")
_PAID = re.compile(r"(?i)\b(?:(?:be|ge)zahlt|zahlung|\w*kart(?:e|en\w*)|ec|girocard|maestro|mastercard|visa|v ?pay|amex|debit|credit|card|paid|belastet|charged|summe|gesamt\w*|total|betrag)\b")
# what may stand between a word naming the total and its amounts (net, tax, what is to pay) -- any other word ends them:
_SEP = re.compile(r"[\s:;,.()\[\]=+*/|'\"·…_]+|[-–—]+(?=\s|$)")
_ALSO = re.compile(r"(?i)(?:%s|(?:netto|net|gross|mwst|ust|vat|tax|inkl|incl|zzgl|exkl|excl|mehrwertsteuer|umsatzsteuer|steuer)(?!\w)\.?)" % _MONEY)
_LINK = re.compile(r"(?i)(?:ist|is|betr(?:ä|ae)gt|lautet|von|of|(?:ü|ue)ber|in h(?:ö|oe)he von|in|inklusive|including|(?:der|dieser) rechnung|zahlbar|f(?:ä|ae)llig|payable|due)(?!\w)")       # before the first of them only
_FIGURISH = re.compile(r"[-+–−]?\d")
_ONLY = re.compile(r"(?i)(?:%s|[\s:;,.()=+*/|-])*" % _MONEY)
_DATE = re.compile(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4}|\d{2})\b|\b(\d{4})-(\d{2})-(\d{2})\b")       # 3.10.2026, 03/10/2026 (day first), 2026-10-03
_MONTHS = {"jan": 1, "januar": 1, "january": 1, "jän": 1, "feb": 2, "februar": 2, "february": 2, "mär": 3, "märz": 3, "maerz": 3, "mar": 3, "march": 3,
           "apr": 4, "april": 4, "mai": 5, "may": 5, "jun": 6, "juni": 6, "june": 6, "jul": 7, "juli": 7, "july": 7, "aug": 8, "august": 8,
           "sep": 9, "sept": 9, "september": 9, "okt": 10, "oktober": 10, "oct": 10, "october": 10, "nov": 11, "november": 11,
           "dez": 12, "dezember": 12, "dec": 12, "december": 12}
_M = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DATE_DM = re.compile(r"(?i)\b(\d{1,2})\.?\s*(%s)\.?\s+(\d{4})\b" % _M)          # 3. Oktober 2026, 3 Oct 2026
_DATE_MD = re.compile(r"(?i)\b(%s)\.?\s+(\d{1,2}),?\s+(\d{4})\b" % _M)            # October 3, 2026
_GAP = "[ \u00a0\u2007\u2009\u202f]"                 # what may part an IBAN's groups: a blank of any width -- never the end of the line
_IBAN = re.compile(r"(?<![A-Z0-9])[A-Z]{2}[0-9]{2}(?:%s?[A-Z0-9]){11,30}" % _GAP)       # where one may stand: its country and check digits, then letters and digits
_GOES_ON = re.compile(r"[A-Z0-9]|%s[0-9]" % _GAP)       # behind what has an IBAN's length: the number is longer than one
# how long an IBAN is, by its country (the IBAN registry) -- the same table as web_search.IBAN_LENGTH (test_receipt_text holds
# them equal); kept here too, so that reading a receipt does not load the internet search
IBAN_LENGTH = {"AD": 24, "AE": 23, "AL": 28, "AT": 20, "AZ": 28, "BA": 20, "BE": 16, "BG": 22, "BH": 22, "BI": 27, "BR": 29, "BY": 28, "CH": 21, "CR": 22,
               "CY": 28, "CZ": 24, "DE": 22, "DJ": 27, "DK": 18, "DO": 28, "EE": 20, "EG": 29, "ES": 24, "FI": 18, "FK": 18, "FO": 18, "FR": 27, "GB": 22,
               "GE": 22, "GI": 23, "GL": 18, "GR": 27, "GT": 28, "HN": 28, "HR": 21, "HU": 28, "IE": 22, "IL": 23, "IQ": 23, "IS": 26, "IT": 27, "JO": 30,
               "KW": 30, "KZ": 20, "LB": 28, "LC": 32, "LI": 21, "LT": 20, "LU": 20, "LV": 21, "LY": 25, "MC": 27, "MD": 24, "ME": 22, "MK": 19, "MN": 20,
               "MR": 27, "MT": 31, "MU": 30, "NI": 28, "NL": 18, "NO": 15, "OM": 23, "PK": 24, "PL": 28, "PS": 29, "PT": 25, "QA": 29, "RO": 24, "RS": 22,
               "RU": 33, "SA": 24, "SC": 31, "SD": 18, "SE": 24, "SI": 19, "SK": 24, "SM": 27, "SO": 23, "ST": 25, "SV": 28, "TL": 23, "TN": 24, "TR": 26,
               "UA": 29, "VA": 22, "VG": 24, "XK": 20, "YE": 30}


def _amounts(line: str, comma: bool = False, named: Tuple[int, ...] = ()) -> List[Tuple[int, int, float]]:
    """The amounts of a line, each with where it begins and ends: by the rules of a document's figures (pdf_tables.figure --
    03.10 is no amount: none begins with a nought). A minus right behind makes it negative (119,00-); with its unit behind it
    is a quantity and no amount (12,50 kg); right behind the money, thousands may be parted by a blank (EUR 1 190,00).
    Written with a point, a figure may be a day or a time of day instead. Right at a word naming the total (named: where
    such words end -- a colon or the money between them at most) it is the amount: "Summe 12.10", also where the other
    amounts are written with a comma (comma) -- there only "Summe 14.12." with its point behind is none. Elsewhere it is none
    with "Uhr" behind, behind a word that announces a day or a time (bis, am, by, until: _HINT), as a day with its point
    behind (14.12.), and where amounts are written with a comma whenever it may be a day or a time (14.12, 14.30)."""
    import pdf_tables                                    # (its rules for a figure as written; no part of it reads a file)
    out, k = [], 0                                        # (k: how many of those words end before the figure)
    spaced = {m.end(1): m.start(1) for m in _SPACED.finditer(line)}
    for m in _AMOUNT.finditer(line):
        start, s = m.start(), m.group(1).replace("−", "-")
        if spaced.get(m.end(1), start) < start:
            start = spaced[m.end(1)]
            s = line[start:m.end(1)].replace(" ", "")
        point = s[-3] == "."
        if _UNIT.match(line, m.end()):
            continue
        if point:
            day, dot = _DAY.fullmatch(s) is not None, line[m.end():m.end() + 1] == "."
            maybe = day or _TIME.fullmatch(s) is not None
            if _CLOCK.match(line, m.end()) or (maybe and _HINT.search(line, max(0, start - 24), start)):
                continue
            while k < len(named) and named[k] <= start:
                k += 1
            if k and _DIRECT.fullmatch(line, named[k - 1], start):
                if comma and day and dot:
                    continue
            elif (comma and maybe) or (day and dot):
                continue
        kind, v = pdf_tables.figure(s.replace("’", "'"), de=not point)
        if kind == "n" and abs(float(v)) < 1e8:
            v = round(float(v), 2)
            out.append((start, m.end(), -v if m.group(2) and v > 0 else v))
    return out


def _named(line: str, at: int, found: Dict[int, Tuple[int, float]], stops: set) -> Tuple[List[float], bool, int]:
    """What a word naming the total names (it ends at `at`): the amounts behind it, up to the next word that is not the money
    or a word of the tax (EUR, netto, MwSt, inkl. ...) -- "Summe EUR 23,45 Bar 50,00" names 23,45, never what was given or
    a customer's number further on. Passed over: a rate (19 %), a quantity (2 Artikel, 3,5 kg, 3 x 4,00), a date, a day or a
    time behind bis, am, by ... Only here a round amount (45,-) and a whole one named with its money (1190 EUR) are read.
    The second value: a figure stands there that cannot be read as its amount (1 150,00, 1.250 €, a bare 14.12 or 2025 with
    no amount behind it) -- the total then stays unknown, it is never the largest of the rest. The third: where it ends."""
    got: List[float] = []
    pos, unsure = at, False
    while pos < len(line) and pos not in stops:
        m = _SEP.match(line, pos) or _TIMES.match(line, pos)
        if m is None and pos in found:
            pos, v = found[pos]
            got.append(v)
            continue
        m = m or _RATE.match(line, pos) or _QUANT.match(line, pos)
        if m is None:
            hint = _HINTWORD.match(line, pos)
            day = hint.end() if hint else pos
            m = _WHEN.match(line, day) or _DATE_DM.match(line, day) or _DATE_MD.match(line, day)
            if m is None and day not in found:
                m = _DAYTIME.match(line, day)
                unsure = unsure or (m is not None and hint is None)        # (no word says it is a day: it may have been the amount)
        if m is None:
            m = _ROUND.match(line, pos) or _WHOLE.match(line, pos)
            if m is not None:
                got.append(float(m.group(m.lastindex).replace(".", "")))
        if m is None:
            m = _ALSO.match(line, pos) or (None if got else _LINK.match(line, pos))
        if m is None:
            unsure = unsure or _FIGURISH.match(line, pos) is not None
            break
        pos = m.end()
    return got, unsure and not got, pos


def _before(line: str, upto: int, found: List[Tuple[int, int, float]]) -> List[float]:
    """The amounts before a word naming the total (it begins at `upto`), where nothing but them and their money stands there
    ("119,00 EUR Gesamtbetrag")."""
    got: List[float] = []
    at = 0
    for a, b, v in found:
        if b > upto:
            break
        if not _ONLY.fullmatch(line, at, a):
            return []
        got.append(v)
        at = b
    return got if got and _ONLY.fullmatch(line, at, upto) else []


def _pick(values: List[float]) -> Optional[float]:
    """Of the amounts one word names, the largest -- where the others may be its parts: the tax in it (up to 30 %), the net
    amount before it (from 75 %). "Summe 100,00 19,00 119,00" is 119,00; of "Summe 100,00 150,00" nobody can tell: None."""
    top = max(values, key=abs)
    rest = list(values)
    rest.remove(top)
    return top if all(abs(v) <= 0.3 * abs(top) or abs(v) >= 0.75 * abs(top) for v in rest) else None


def _taken_off(line: str, n: int, found: List[Tuple[int, int, float]], spans: List[Tuple[int, int]]) -> List[Tuple[Tuple[int, int], float]]:
    """What line n takes off, outside the stretches its words naming the total hold (spans): the amounts of a stretch with a
    word that takes off (_CUT: Gutschein, Rabatt, Anzahlung, bereits bezahlt -- such a word with none too: nought), elsewhere
    a negative amount. Each with where it stands and how much."""
    out: List[Tuple[Tuple[int, int], float]] = []
    at, k = 0, 0                                         # (found is in the order of the line: each amount looked at once)
    for a, b in sorted(spans) + [(len(line), len(line))]:
        if a > at:
            while k < len(found) and found[k][0] < at:
                k += 1
            mine = []
            while k < len(found) and found[k][1] <= a:
                mine.append(found[k])
                k += 1
            word = _CUT.search(line, at, a)
            if _CHANGE.search(line, at, a):
                pass                                     # (handed back at the till: the sum stays the sum)
            elif word:
                out.append(((n, word.start()), sum(abs(v) for _, _, v in mine)))
            else:
                out += [((n, s), -v) for s, _, v in mine if v < 0]
        at = max(at, b)
    return out


def _left(sums: List[Tuple[Tuple[int, int], float]], cuts: List[Tuple[Tuple[int, int], float]]) -> Optional[float]:
    """Of several sums of one weight (Summe, Gesamt, Betrag, Brutto -- each with where it stands), the largest: what is added
    comes after the net amount (Summe 100,00 / MwSt 19,00 / Brutto 119,00). Where something is taken off between two of them
    (cuts: a voucher, a discount, a down payment, what was paid already), the later one counts instead of those before it --
    it is what is left (Summe 24,98 / Gutschein -10,00 / Gesamt 14,98: 14,98, not the larger 24,98) -- unless it is smaller
    than they less all that was taken off: then nobody can tell, None. A sum so replaced does not count again where a later
    line repeats it (the tax table's gross before the voucher)."""
    held: List[float] = []
    gone: set = set()
    last, j = None, 0                                    # (both in the order of the text: each cut looked at once)
    for at, v in sums:
        off = []
        while j < len(cuts) and cuts[j][0] < at:
            if last is not None:
                off.append(cuts[j][1])
            j += 1
        if off and held:
            if abs(v) < max(abs(x) for x in held) - sum(off) - 0.005:
                return None
            gone |= {round(abs(x), 2) for x in held} - {round(abs(v), 2)}
            held = [v]
        elif round(abs(v), 2) not in gone:
            held.append(v)
        last = at
    return max(held, key=abs) if held else None


def _iban_ok(iban: str) -> bool:
    s = re.sub(r"\s", "", iban)
    if not 15 <= len(s) <= 34 or not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]+", s):
        return False
    digits = "".join(str(int(c, 36)) for c in s[4:] + s[:4])
    return int(digits) % 97 == 1


def _ibans(text: str) -> List[str]:
    """The valid IBANs a text names, without blanks: the country's own length (IBAN_LENGTH) from where one begins, its check
    digits right, and ending there -- no letter or digit joined on, no further group of digits a blank behind it (the number
    goes on: nobody can tell). Nothing is tried shorter or longer: a customer number in groups of four is no IBAN because a
    piece of it happens to fit; a word behind one (BIC, Bank) does not belong to it. What is none does not hide one that
    begins inside it."""
    out, at = set(), 0
    while True:
        m = _IBAN.search(text, at)
        if m is None:
            return sorted(out)
        at = m.start() + 1
        run, need = m.group(0), IBAN_LENGTH.get(m.group(0)[:2], 0)
        ends = [i + 1 for i, c in enumerate(run) if not c.isspace()]         # where its first, second ... letter or digit ends
        if need and len(ends) >= need:
            end = m.start() + ends[need - 1]
            if not _GOES_ON.match(text, end) and _iban_ok(text[m.start():end]):
                out.add(re.sub(r"\s", "", text[m.start():end]))
                at = end


def _with_tip(lines: List[str], total: float, comma: bool) -> float:
    """The sum with the tip given on top, where the receipt itself says so: a line of the tip behind the sum, then what was paid
    -- exactly both together, no change handed back (Summe 45,00 / Bezahlt 50,00 / Rückgeld 5,00 names no tip on top)."""
    if any(_CHANGE.search(ln) for ln in lines):
        return total
    seen, tip = False, 0.0
    for ln in lines:
        at = 0
        for a, b, v in _amounts(ln, comma):
            word = ln[at:a]
            at = b
            if tip and _PAID.search(word) and abs(v - total - tip) < 0.005:
                return v
            if seen and _TIP.search(word) and 0 < v <= total:
                tip = v
            seen = seen or abs(v - total) < 0.005
    return total


def read_fields(text: str) -> Dict[str, Any]:
    """What the text of a receipt says, by fixed rules: the amounts, the total, the dates (newest first), valid IBANs and the
    issuer (its first line with letters). Unknown stays out -- a wrong total is worse than none. The total is what a word
    naming it names (_named: the amounts right behind it; of net, tax and what is to pay the largest -- "Summe 100,00 19,00
    119,00": 119,00). Of several such words: what is to pay (Zu zahlen, Zahlbetrag, Endbetrag, Restbetrag, offener Betrag,
    amount due -- the last of them) before the invoice's amount (Rechnungsbetrag) before a sum (Gesamt, Summe, Total,
    Betrag, Brutto -- the largest; after something taken off between two of them the later one: _left); nought is none. A
    word of at least that weight whose figure cannot be read (1 150,00; net, tax and gross that do not fit) leaves the total
    out. Only where no such word has an amount behind it on its line, the total is the largest amount
    of the lines without one -- never a net amount or the tax (Summe netto 100,00; MwSt 19,00), never a figure further on
    its line (Betrag Kundennummer 123456,78)."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    comma = any(m.group(1)[-3] == "," for ln in lines for m in _AMOUNT.finditer(ln))       # it writes its amounts with a comma: 14.11 is no amount on it
    amounts: List[float] = []
    plain: List[float] = []                # the amounts of the lines without a word naming the total, the tax or the net amount
    said: List[Tuple[int, float, Tuple[int, int]]] = []     # what such words name, each with the weight of its word (3: what is to pay) and where
    cuts: List[Tuple[Tuple[int, int], float]] = []          # what is taken off between them (_taken_off)
    unread, guess = 0, True                # the weight of a word whose figure could not be read; whether the largest amount may stand in
    for n, ln in enumerate(lines):
        words = list(_TOTAL.finditer(ln))
        real = [m for m in words if not (_NO_TOTAL.match(ln, m.end()) or _NO_TOTAL_BEFORE.search(ln, max(0, m.start() - 40), m.start()))]
        found = _amounts(ln, comma, tuple(m.end() for m in real))
        amounts += [v for _, _, v in found]
        if not words and not _PART_LINE.search(ln):
            plain += [v for _, _, v in found]
        at, stops = {a: (b, v) for a, b, v in found}, {m.start() for m in words}
        spans = []                                       # what these words hold of the line: the rest may take something off
        for m in real:
            weight = 4 - m.lastindex
            got, bad, end = _named(ln, m.end(), at, stops)
            begin = m.start()
            if not got and not bad and m is words[0]:
                got = _before(ln, m.start(), found)
                if got:
                    begin, end = 0, m.end()              # (119,00 EUR Gesamtbetrag: its amounts stand before it)
            spans.append((begin, end))
            one = _pick(got) if got else None
            if bad or (got and one is None):
                unread = max(unread, weight)
            elif len(got) == 1 and (_PART.match(ln, m.end()) or _PART_BEFORE.search(ln, max(0, m.start() - 20), m.start())):
                guess = False                            # Summe netto 100,00: a part of it -- no total, and none is guessed
            elif got and abs(one) >= 0.005:
                said.append((weight, one, (n, m.start())))
            elif got or (found and found[-1][0] >= m.end()):
                guess = False                            # nought (Amount due 0.00), or a figure further on that it does not name (Betrag Kundennummer 123456,78)
        cuts += _taken_off(ln, n, found, spans)
    total = None
    top = max((w for w, _, _ in said), default=0)
    if top > unread:
        of_top = [(where, v) for w, v, where in said if w == top]
        total = of_top[-1][1] if top == 3 else _left(of_top, cuts)
    elif not said and not unread and guess and plain:
        total = max(plain, key=abs)
    if total is not None and total > 0 and _TIP.search(text or ""):
        total = _with_tip(lines, total, comma)
    days = []
    found = [(int(m.group(4)), int(m.group(5)), int(m.group(6))) if m.group(4) else (int(m.group(3)), int(m.group(2)), int(m.group(1)))
             for m in _DATE.finditer(text or "")]
    found += [(int(m.group(3)), _MONTHS[m.group(2).lower()], int(m.group(1))) for m in _DATE_DM.finditer(text or "")]
    found += [(int(m.group(3)), _MONTHS[m.group(1).lower()], int(m.group(2))) for m in _DATE_MD.finditer(text or "")]
    for y, mo, dd in found:
        try:
            d = date(y + 2000 if y < 100 else y, mo, dd)
        except ValueError:
            continue
        if date(1990, 1, 1) <= d <= date.today() + timedelta(days=366):
            days.append(d)
    ibans = _ibans((text or "").upper())
    issuer = next((ln[:80] for ln in lines if re.search(r"[A-Za-zÄÖÜäöüß]{3}", ln)), "")
    out: Dict[str, Any] = {}
    if total is not None:
        out["total"] = total
    if amounts or total is not None:                     # (a whole or round total -- 1190 EUR, 45,- -- is an amount too)
        out["amounts"] = sorted(set(amounts + [total] if total is not None else amounts), key=abs, reverse=True)[:8]
    if days:
        out["dates"] = [d.isoformat() for d in sorted(set(days), reverse=True)[:5]]
    if ibans:
        out["ibans"] = ibans[:3]
    if issuer:
        out["issuer"] = issuer
    return out


# What kind of paper a receipt is, and the day it was written (invoice_hint). "invoice": it proves a payment -- an invoice, a
# receipt from a till, a notice to pay (Bescheid), a statement of charges (Abrechnung); "document": what goes with it -- a contract,
# a policy, an account statement, an offer, information. The words a title is made of: a word that ends in one of them (Mietvertrag,
# Schlussrechnung, Nebenkostenabrechnung, Grundsteuerbescheid) -- not one that only begins with it (Vertragsnummer, Berechnung).
_L = "a-zäöüß"
_INVOICE = re.compile(r"(?i)(?<![%s])(?:(?:schluss|abschlags|teil|beitrags|jahres|sammel|end|honorar|gut)?rechnung|rechnungs(?:nummer|nr|datum|betrag)"
                      r"|[%s]*abrechnung|[%s]*bescheid|quittung|kassenbon|kassenbeleg|zahlungsbeleg|honorarnote|gutschrift|invoice|receipt)(?![%s])"
                      % (_L, _L, _L, _L))
_PAPER = re.compile(r"(?i)(?<![%s])(?:[%s]*vertrag|[%s]*vereinbarung|police|versicherungsschein|kontoauszug|depotauszug|expos[ée]|protokoll|satzung"
                    r"|urkunde|grundbuchauszug|angebot|kostenvoranschlag|vollmacht|merkblatt|informationen|widerrufsbelehrung|datenschutzhinweise"
                    r"|allgemeine geschäftsbedingungen|contract|agreement|policy|statement|quotation|offer)(?![%s])" % (_L, _L, _L, _L))
_TITLE_LINES = 15                    # where a paper says what it is
# a title of an invoice: such a word at the start of its line (nothing but marks before it, or "Ihre"/"Unsere"; no amount on it) --
# it wins over a paper named above it, which is then only a reference (Versicherungsschein-Nr., Vertrag 4711, unser Angebot Nr. 88)
_INVOICE_TITLE = re.compile(r"(?i)^[^\w]*(?:(?:ihre|unsere|your|our)\s+)?(?:(?:schluss|abschlags|teil|beitrags|jahres|sammel|end|honorar|gut)?rechnung"
                            r"|[%s]*abrechnung|[%s]*bescheid|quittung|kassenbon|kassenbeleg|zahlungsbeleg|honorarnote|gutschrift|invoice|receipt)(?![%s])"
                            r"(?!\s*[-:]?\s*(?:date|datum|total|amount|betrag|summe|due|period|zeitraum)\b)" % (_L, _L, _L))
_MONEY_ON = re.compile(r"\d,\d\d(?!\d)|€|\bEUR\b|\bUSD\b")
# the day an invoice was written: named by these words -- a date right behind them ("Rechnungsdatum: 03.10.2026", "... vom 3.10."),
# else, where the word stands first in its line with nothing behind it, a date at the start of the next line (a table read column
# by column); a plain "Datum" or "Date" only where no such word names one, and never the day something else happens
# (Lieferdatum, Fälligkeitsdatum, due date, Datum Ihres Schreibens, Datum der Bestellung)
_DAY_NAMED = re.compile(r"(?i)(?<![%s])(?:rechnungs-?datum|datum der rechnung|invoice date|date of invoice|belegdatum|ausstellungsdatum|ausgestellt am"
                        r"|bescheiddatum|datum des bescheids|abrechnungsdatum)(?![%s])" % (_L, _L))
_DAY_PLAIN = re.compile(r"(?i)(?<![%s-])(?:datum|date)(?![%s])" % (_L, _L))
_NOT_THE_DAY = re.compile(r"(?i)(?:\b(?:due|delivery|service|order|payment|shipping|shipment|value|booking|print|start|end)\s*$)"
                          r"|^\W*(?:ihres|ihrer|der lieferung|der leistung|des schreibens|der bestellung|des auftrags|of (?:delivery|order|service|payment|shipment))")
_RIGHT_BEHIND = re.compile(r"(?i)[\s:=.\-–/|]*(?:(?:vom|am|from|of|on)\s+)?")
# a line that tells of another day (delivery, service, due, payment, order, contract, a period) -- its date is never the invoice's
_OTHER_DAY = re.compile(r"(?i)(?<![%s])(?:[%s]*(?:liefer|leistung|fällig|faellig|zahlbar|zahlungsziel|zahlungseingang|bestell|auftrag|angebot|vertrag"
                        r"|zeitraum|gültig|gueltig|beginn|kündig|kuendig|überweis|ueberweis|spätestens|spaetestens|abbuch|lastschrift|eingezogen|einzug"
                        r"|valuta|wertstellung|versand|versendet|schreiben)|bis|ab|seit|due|deliver\w*|order\w*|payable|payment|period|valid\w*|service\w*"
                        r"|ship\w*|expir\w*|until|from|since|debit\w*)" % (_L, _L))


def _dates_in(s: str) -> List[Tuple[int, date]]:
    """The dates written in a piece of text, each with where it stands -- as read_fields reads them (day first)."""
    out = []
    for m in _DATE.finditer(s):
        y, mo, dd = (int(m.group(4)), int(m.group(5)), int(m.group(6))) if m.group(4) else (int(m.group(3)), int(m.group(2)), int(m.group(1)))
        out.append((m.start(), y, mo, dd))
    out += [(m.start(), int(m.group(3)), _MONTHS[m.group(2).lower()], int(m.group(1))) for m in _DATE_DM.finditer(s)]
    out += [(m.start(), int(m.group(3)), _MONTHS[m.group(1).lower()], int(m.group(2))) for m in _DATE_MD.finditer(s)]
    days = []
    for at, y, mo, dd in sorted(out):
        try:
            d = date(y + 2000 if y < 100 else y, mo, dd)
        except ValueError:
            continue
        if date(1990, 1, 1) <= d <= date.today() + timedelta(days=366):
            days.append((at, d))
    return days


def _named_day(lines: List[str], label: "re.Pattern") -> List[date]:
    """The days the label names: a date right behind it on its line; else, where the label stands first in its line with
    nothing behind it, a date at the very start of the next line. A date further on ("... nach Rechnungsdatum bis zum 15.03.")
    or in another column ("Leistungsdatum Rechnungsdatum" above "28.02. 01.03.") names nothing."""
    got = []
    for n, ln in enumerate(lines):
        for m in label.finditer(ln):
            if label is _DAY_PLAIN and (_NOT_THE_DAY.search(ln[:m.start()]) or _NOT_THE_DAY.match(ln[m.end():])):
                continue
            rest = ln[m.end():]
            behind = _dates_in(rest)
            if behind:
                if behind[0][0] == _RIGHT_BEHIND.match(rest).end():
                    got.append(behind[0][1])
            elif not re.search(r"\w", rest) and not re.search(r"\w", ln[:m.start()]) and n + 1 < len(lines):
                nxt = _dates_in(lines[n + 1])
                if nxt and nxt[0][0] == 0:
                    got.append(nxt[0][1])
    return got


def invoice_hint(text: str) -> Dict[str, str]:
    """{"kind": "invoice" | "document" | "", "date": "YYYY-MM-DD" | ""} -- what a receipt's text says it is and when it was
    written, by fixed rules; only a proposal (entered by the user's click). The kind: an invoice where one of its first lines
    starts with an invoice's title (_INVOICE_TITLE), else what the first of these words in its first lines names, else
    "invoice" where it names an invoice anywhere and has a total, "document" where it names only a paper of that kind -- in
    doubt an invoice (it is listed until it has a date; a paper taken for one would vanish from that list). The day: the one its
    invoice date names (Rechnungsdatum, Invoice date, Belegdatum ...), else the one a plain "Datum" names, else the only date it
    has, where no other day is told on its line (_OTHER_DAY) -- several different ones of the same rank: none (rather none than
    a wrong one)."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    kind = "invoice" if any(_INVOICE_TITLE.match(ln) and not _MONEY_ON.search(ln) for ln in lines[:_TITLE_LINES]) else ""
    for ln in ([] if kind else lines[:_TITLE_LINES]):
        a, b = _INVOICE.search(ln), _PAPER.search(ln)
        if a or b:
            kind = "invoice" if a and (not b or a.start() <= b.start()) else "document"
            break
    if not kind:
        whole = "\n".join(lines)
        if _INVOICE.search(whole) and "total" in read_fields(whole):
            kind = "invoice"
        elif _PAPER.search(whole) and not _INVOICE.search(whole):
            kind = "document"
    day = ""
    for label in (_DAY_NAMED, _DAY_PLAIN):
        named = set(_named_day(lines, label))
        if named:
            day = named.pop().isoformat() if len(named) == 1 else ""
            break
    else:
        dated = [(ln, {d for _, d in _dates_in(ln)}) for ln in lines]
        every = set().union(*(ds for _, ds in dated)) if dated else set()
        if len(every) == 1 and not any(ds and _OTHER_DAY.search(ln) for ln, ds in dated):
            day = every.pop().isoformat()
    return {"kind": kind, "date": day}


def _words(s: str) -> set:
    return {w for w in re.findall(r"[a-zäöüß0-9]{3,}", (s or "").lower()) if w not in {"gmbh", "und", "der", "die", "das", "mbh", "kg"}}


def _days(given: List[Any]) -> List[date]:
    """The days among what was given as YYYY-MM-DD: only those the calendar has."""
    out = []
    for d in given:
        try:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(d)):
                out.append(date.fromisoformat(str(d)))
        except ValueError:
            pass
    return out


def _telling(number: str) -> bool:
    """An invoice number that stands for one invoice alone: at least five letters and digits, three of them digits."""
    s = re.sub(r"[^0-9A-Za-z]", "", number)
    return len(s) >= 5 and sum(c.isdigit() for c in s) >= 3


def of_mine(fields: Dict[str, Any], mine: Any) -> Dict[str, Any]:
    """The fields of an electronic invoice, marked where it is to be paid into an account of the user's own (mine: their IBANs): their
    own invoice (way_differs)."""
    return dict(fields, own=True) if "credit" in fields and set(fields.get("ibans") or []) & set(mine) else fields


def _way_in(fields: Dict[str, Any], counter_iban: str) -> Optional[bool]:
    """Does the money of an electronic invoice come in (True) or go out? An invoice is paid, a credit note or a balance in your favour
    paid back ("credit"); one into an account of your own comes in -- but where that account is the other side (one company of yours
    pays the other): goes out. None: not to be told (a credit note naming your account: a supplier's to you, or yours to a customer)."""
    if not fields.get("own"):
        return bool(fields["credit"])
    return None if fields["credit"] else not _paid_into(fields, counter_iban)


def _paid_into(fields: Dict[str, Any], counter_iban: str) -> bool:
    return str(counter_iban or "").replace(" ", "").upper() in (fields.get("ibans") or [])


def way_differs(fields: Dict[str, Any], amount: float, counter_iban: str = "") -> bool:
    """Does the money of a transaction go the other way than an electronic invoice says (_way_in)? Not told: no."""
    way = _way_in(fields, counter_iban) if "credit" in fields and amount else None
    return way is not None and (amount > 0) != way


def _dated(number: str) -> bool:
    """An invoice number that is a day or a year with a running number, whatever stands before it (20260310, 2026/03, RE-2026-001,
    10.03.26): many issuers have the same one, and a purpose names days -- it says less."""
    s = re.sub(r"^[A-Za-z]+", "", re.sub(r"[^0-9A-Za-z]", "", number))
    if not s.isdigit() or len(s) > 8:
        return False
    if re.match(r"(?:19|20)\d\d", s) or re.search(r"(?:19|20)\d\d$", s):
        return True
    return len(s) == 6 and any(1 <= int(d) <= 31 and 1 <= int(s[2:4]) <= 12 for d in (s[:2], s[4:]))


def _number_in(number: str) -> Optional["re.Pattern"]:
    """An invoice number as a bank's purpose may hold it: its letters and digits in their order, broken by spaces, dashes, slashes or
    what the number itself has (RE-2026/0001: "RE 2026 0001", "RE20260001"; never 10234 as "102,34"), not inside a longer number or word.
    None: nothing to look for."""
    between = "[%s]{0,3}" % re.escape("".join(sorted(set(re.sub(r"[0-9A-Za-z]", "", number)[:40]) | set(" -/_\n\t"))))
    s = re.sub(r"[^0-9A-Z]", "", unicodedata.normalize("NFKC", number).upper())[:40]
    if not s or not any(c.isdigit() for c in s):
        return None
    edge = lambda c: "[0-9]" if c.isdigit() else "[A-Z]"
    return re.compile("(?<!%s)" % edge(s[0]) + between.join(s) + "(?!%s)" % edge(s[-1]))


def candidates(fields: Dict[str, Any], transactions: List[dict], amount: Optional[float] = None, day: Optional[str] = None,
               name: str = "", limit: int = 5) -> List[dict]:
    """The transactions a receipt may belong to, best first, each with what differs: amount (the total, or as given), date
    (within 60 days), the IBAN of the other side, words of the issuer or name in the transaction. Only real matches count:
    without an amount within 2 %, a matching IBAN or the invoice's number in the purpose, nothing is offered.
    An electronic invoice (einvoice_read.fields) says more: what is to pay and the whole amount ("totals"), either less its discount
    ("discounts": amount -> per cent), its "number" (looked for in the purpose, however the bank broke it: _number_in; only beside a
    fitting amount, IBAN or name -- other issuers have the same one), its "currency" (another one: the amounts are not
    compared, and it is said) and which way the money goes ("credit"); paid before its day is said, and counts less where it waits for a transfer
    ("waits"; a card's or a shop's is paid first) -- each with what fits ("fits": amount, discount, iban, number, name)."""
    want = abs(amount) if amount is not None else (abs(fields["total"]) if fields.get("total") is not None else None)
    wants = [want] if amount is not None or want is None else [abs(x) for x in fields.get("totals") or [want]]
    off = {} if amount is not None else fields.get("discounts") or {}
    number = _number_in(fields.get("number") or "")
    days = _days([day]) or _days(fields.get("dates") or [])          # (a day given that is none -- 2026-02-30 -- counts as not given)
    words = _words(name or fields.get("issuer") or "")
    cur, dated = fields.get("currency") or "EUR", _dated(fields.get("number") or "")
    out = []
    for t in transactions:
        try:
            amt, tday = abs(float(t.get("amount") or 0)), date.fromisoformat(str(t.get("date")))
        except (TypeError, ValueError):
            continue
        score, diffs, fits = 0, [], []
        said = number.search(" ".join(str(t.get(k) or "") for k in ("purpose", "name", "e2e")).upper()) if number else None
        name_hit = bool(words) and bool(words & _words(" ".join(str(t.get(k) or "") for k in ("name", "purpose"))))
        iban_hit = _paid_into(fields, t.get("counter_iban") or "")
        named = bool(said) and _telling(fields["number"]) and (iban_hit or name_hit)
        other = amount is None and "currency" in fields and (t.get("currency") or "EUR") != cur                 # (100 dollars are no 100 euros; a text does not always say which)
        if want is not None and want > 0 and not other:
            near = min(wants, key=lambda w: abs(amt - w))
            gap = round(amt - near, 2)
            less = off.get("%.2f" % amt)
            if abs(gap) < 0.005:
                score += 52 if len(wants) > 1 and abs(amt - wants[0]) < 0.005 else 50          # (what is to pay before the whole amount)
                fits.append("amount")
            elif less:                                       # (paid less the discount it grants)
                score += 45
                fits.append("discount")
                diffs.append({"what": "amount", "by": gap, "discount_percent": less})
            elif abs(gap) <= max(0.02 * near, 0.05):
                score += 25
                diffs.append({"what": "amount", "by": gap})
            elif not (iban_hit or named):
                continue
            else:
                diffs.append({"what": "amount", "by": gap})
        elif not (iban_hit or named):
            continue
        if other:
            diffs.append({"what": "currency", "receipt": cur, "transaction": t.get("currency") or "EUR"})
        if days:
            gap_d = min(abs((tday - d).days) for d in days)
            if gap_d > (400 if named else 60):               # (an invoice named in the purpose: paid late, all the same it)
                continue
            early = "credit" in fields and not _days([day]) and all(tday < d for d in days)          # (an electronic invoice's day is certain)
            score += 5 if early and fields.get("waits") else 20 if gap_d <= 3 else 12 if gap_d <= 14 else 5
            if gap_d > 3 or early:
                diffs.append({"what": "date", "days": gap_d, **({"before": True} if early else {})})
        if iban_hit:
            score += 40
            fits.append("iban")
        if said and (named or fits or (want and any(d["what"] == "amount" for d in diffs))):                         # (a short number -- 17 -- says something only beside the amount or the IBAN)
            score += (30 if dated else 60) if _telling(fields["number"]) else 10
            fits.append("number")
        if "credit" in fields:                               # (an invoice is paid, a credit note paid back: tells two alike apart, never found by it)
            way = _way_in(fields, t.get("counter_iban") or "")
            if way is not None and way_differs(fields, float(t["amount"]), t.get("counter_iban") or ""):
                diffs.append({"what": "direction", "transaction": "money in" if float(t["amount"]) > 0 else "money out"})
            else:
                score += 16 if fits and way is not None else 0
        if name_hit:
            score += 15
            fits.append("name")
        out.append({"score": score, "tx": t, "differences": diffs, "fits": fits})
    out.sort(key=lambda c: (c["score"], str(c["tx"].get("date") or "")), reverse=True)          # alike: the newest first
    return out[:limit]
