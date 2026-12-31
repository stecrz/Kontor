"""Access from an iPhone with its own passkey (webauthn.py, devices.py, qr.py, service.py): the strict readers (CBOR, COSE, DER),
ECDSA on P-256 against fixed vectors, registration and sign-in with a software authenticator written here -- and every way it
must fail; the one-time pairing link and challenges; over HTTP: adding an iPhone, signing in with Face ID, each change confirmed
for exactly that request, what stays at the Mac, a removed device, the data locked after a restart, the demo."""
import copy
import hashlib
import json
import os
import random
import secrets
import shutil
import sys
import tempfile
import threading
import unittest
import time as _t
from unittest import mock
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import program  # noqa: E402

import webauthn as W  # noqa: E402
import devices as D  # noqa: E402
import qr  # noqa: E402

RP = "kontor-mac.tail0000.ts.net"           # made up
PORT = 8765
ORIGIN = "https://%s:%d" % (RP, PORT)


# -- a small CBOR writer (tests only) ---------------------------------------------------------------------------------------
def cbor(v) -> bytes:
    def head(major, n):
        if n < 24:
            return bytes([major << 5 | n])
        for info, size in ((24, 1), (25, 2), (26, 4), (27, 8)):
            if n < 1 << (8 * size):
                return bytes([major << 5 | info]) + n.to_bytes(size, "big")
        raise ValueError(n)
    if v is False or v is True or v is None:
        return bytes([0xF4 + (1 if v is True else 2 if v is None else 0)])
    if isinstance(v, int):
        return head(0, v) if v >= 0 else head(1, -1 - v)
    if isinstance(v, bytes):
        return head(2, len(v)) + v
    if isinstance(v, str):
        b = v.encode("utf-8")
        return head(3, len(b)) + b
    if isinstance(v, list):
        return head(4, len(v)) + b"".join(cbor(x) for x in v)
    if isinstance(v, dict):
        return head(5, len(v)) + b"".join(cbor(k) + cbor(x) for k, x in v.items())
    raise TypeError(v)


def der(r: int, s: int) -> bytes:
    def i(x):
        b = x.to_bytes((x.bit_length() + 8) // 8, "big")
        return b"\x02" + bytes([len(b)]) + b
    body = i(r) + i(s)
    return b"\x30" + bytes([len(body)]) + body


def scalar_mult(k: int, point=W.G):
    return W._affine(W._mul2(k, point, 0, point))


class SoftKey:
    """A software passkey (tests only): what an iPhone does after Face ID."""

    def __init__(self, rp=RP, origin=ORIGIN, count_step=0):
        self.rp, self.origin, self.step = rp, origin, count_step
        self.d = secrets.randbelow(W.N - 1) + 1
        self.x, self.y = scalar_mult(self.d)
        self.cred = secrets.token_bytes(20)
        self.count = 0

    def cose(self):
        return {1: 2, 3: -7, -1: 1, -2: self.x.to_bytes(32, "big"), -3: self.y.to_bytes(32, "big")}

    def client_data(self, kind, challenge, **extra):
        cd = {"type": kind, "challenge": W.b64u(challenge), "origin": self.origin, "crossOrigin": False}
        cd.update(extra)
        return json.dumps(cd).encode()

    def auth_data(self, flags=W.UP | W.UV, attested=False, rp=None, count=None, cose=None, extra=b""):
        ad = hashlib.sha256((rp or self.rp).encode()).digest() + bytes([flags | (W.AT if attested else 0)]) + (self.count if count is None else count).to_bytes(4, "big")
        if attested:
            ad += bytes(16) + len(self.cred).to_bytes(2, "big") + self.cred + cbor(cose if cose is not None else self.cose())
        return ad + extra

    def create(self, challenge, **kw):
        cdj = self.client_data("webauthn.create", challenge)
        att = cbor({"fmt": "none", "attStmt": {}, "authData": self.auth_data(attested=True, **kw)})
        return cdj, att

    def sign(self, msg: bytes, low_s=False):
        e = int.from_bytes(hashlib.sha256(msg).digest(), "big")
        while True:
            k = secrets.randbelow(W.N - 1) + 1
            r = scalar_mult(k)[0] % W.N
            s = pow(k, W.N - 2, W.N) * (e + r * self.d) % W.N
            if r and s:
                return r, s

    def get(self, challenge, flags=W.UP | W.UV, cdj=None, ad=None):
        self.count += self.step
        cdj = cdj or self.client_data("webauthn.get", challenge)
        ad = ad if ad is not None else self.auth_data(flags=flags)
        r, s = self.sign(ad + hashlib.sha256(cdj).digest())
        return cdj, ad, der(r, s)


class Base64Url(unittest.TestCase):
    def test_strict(self):
        self.assertEqual(W.b64u_decode(W.b64u(b"\x00\xff\x10")), b"\x00\xff\x10")
        for bad in ("ab=", "a+b", "a/b", "a", "ab c", "AB" * 3000, None, 12, "QR"):          # "QR": stray bits
            with self.assertRaises(W.Invalid, msg=repr(bad)[:20]):
                W.b64u_decode(bad)


class Cbor(unittest.TestCase):
    def test_reads_what_authenticators_send(self):
        v = {"fmt": "none", "attStmt": {}, "authData": b"\x01" * 40, 1: -7, -3: [True, False, None], "n": 70000}
        self.assertEqual(W.cbor_decode(cbor(v)), v)

    def test_refuses_anything_else(self):
        for name, data in (("indefinite map", b"\xbf\x61a\x01\xff"), ("indefinite bytes", b"\x5f\x41a\xff"), ("tag", b"\xc2\x41\x01"),
                           ("float", b"\xfa\x3f\x80\x00\x00"), ("simple 16", b"\xf0"), ("not shortest 1", b"\x18\x05"),
                           ("not shortest 2", b"\x19\x00\x10"), ("not shortest 4", b"\x1a\x00\x00\xff\xff"), ("reserved", b"\x1c"),
                           ("duplicate key", b"\xa2\x01\x01\x01\x02"), ("bool key", b"\xa1\xf5\x01"), ("bytes key", b"\xa1\x41a\x01"),
                           ("bad utf-8", b"\x62\xc3\x28"), ("short", b"\x43ab"), ("trailing", b"\x01\x02"), ("empty", b""),
                           ("too deep", b"\x81" * 6 + b"\x01"), ("too many", b"\x98\x21" + b"\x01" * 33), ("huge length", b"\x5b" + b"\xff" * 8),
                           ("too large", cbor(b"x" * 5000))):
            with self.subTest(name), self.assertRaises(W.Invalid):
                W.cbor_decode(data)


class Ecdsa(unittest.TestCase):
    # RFC 6979, A.2.5: ECDSA, 256 bits (prime field), SHA-256
    D = 0xC9AFA9D845BA75166B5C215767B1D6934E50C3DB36E89B127B8A622B120F6721
    UX = 0x60FED4BA255A9D31C961EB74C6356D68C049B8923B61FA6CE669622E60F29FB6
    UY = 0x7903FE1008B8BC99A41AE9E95628BC64F2F1B20C2D7E9F5177A3C294D4462299
    VECTORS = ((b"sample", 0xEFD48B2AACB6A8FD1140DD9CD45E81D69D2C877B56AAF991C34D0EA84EAF3716, 0xF7CB1C942D657C41D436C7A1B6E29F65F3E900DBB9AFF4064DC4AB2F843ACDA8),
               (b"test", 0xF1ABB023518351CD71D881567B1EA663ED3EFCF6C5132B354F28D3B0B7D38367, 0x019F4113742A2B14BD25926B49C649155F267E60D3814B4C0CC84250E46F0083))

    def test_rfc6979_vectors(self):
        self.assertEqual(scalar_mult(self.D), (self.UX, self.UY))
        self.assertTrue(W.on_curve(*W.G) and W.on_curve(self.UX, self.UY))
        for msg, r, s in self.VECTORS:
            h = hashlib.sha256(msg).digest()
            self.assertTrue(W.ecdsa_verify(self.UX, self.UY, h, r, s))
            self.assertEqual(W.der_signature(der(r, s)), (r, s))
            self.assertFalse(W.ecdsa_verify(self.UX, self.UY, hashlib.sha256(msg + b".").digest(), r, s))       # another message
            self.assertFalse(W.ecdsa_verify(self.UX, self.UY, h, r, (s + 1) % W.N))
            self.assertFalse(W.ecdsa_verify(self.UX, self.UY, h, r ^ 1, s))
            self.assertFalse(W.ecdsa_verify(self.UX, (self.UY + 1) % W.P, h, r, s))             # off the curve
            self.assertFalse(W.ecdsa_verify(self.UX, W.P - self.UY, h, r, s))                   # the other point with this x
            for rr, ss in ((0, s), (r, 0), (W.N, s), (r, W.N), (r + W.N, s), (-r, s)):
                self.assertFalse(W.ecdsa_verify(self.UX, self.UY, h, rr, ss))

    def test_software_key_and_curve_edges(self):
        k = SoftKey()
        for _ in range(5):
            msg = secrets.token_bytes(50)
            r, s = k.sign(msg)
            self.assertTrue(W.ecdsa_verify(k.x, k.y, hashlib.sha256(msg).digest(), r, s))
            self.assertTrue(W.ecdsa_verify(k.x, k.y, hashlib.sha256(msg).digest(), r, W.N - s))      # (ECDSA: s and n - s both hold)
        self.assertFalse(W.on_curve(0, 0)); self.assertFalse(W.on_curve(W.P, 0)); self.assertFalse(W.on_curve(True, 1))
        self.assertFalse(W.ecdsa_verify(W.G[0], W.G[1], b"\x00" * 31, 1, 1))                   # a digest of another length

    def test_der_strict(self):
        r, s = self.VECTORS[0][1:]
        good = der(r, s)
        bad = {"long form length": b"\x30\x81" + bytes([len(good) - 2]) + good[2:], "wrong total": good[:1] + bytes([good[1] + 1]) + good[2:],
               "trailing": good + b"\x00", "not integer": good[:2] + b"\x03" + good[3:], "negative": der(r, s)[:4] + b"\x80" + der(r, s)[5:],
               "padded": b"\x30\x08\x02\x02\x00\x01\x02\x02\x00\x01", "zero r": der(0, s), "r = n": der(W.N, s), "empty": b"",
               "too long": b"\x30\x48" + b"\x02\x22" + b"\x00" * 34 + b"\x02\x22" + b"\x00" * 34}
        for name, sig in bad.items():
            with self.subTest(name), self.assertRaises(W.Invalid):
                W.der_signature(sig)


class Cose(unittest.TestCase):
    def test_only_es256_p256_with_five_fields(self):
        k = SoftKey()
        self.assertEqual(W.cose_es256(k.cose()), (k.x, k.y))
        for name, change in (("RS256", {3: -257}), ("EdDSA kty", {1: 1}), ("P-384", {-1: 2}), ("short x", {-2: b"\x01" * 31}),
                             ("x as int", {-2: 5}), ("bool kty", {1: True}), ("off curve", {-3: ((k.y + 1) % W.P).to_bytes(32, "big")}),
                             ("extra field", {4: b"k"}), ("x too big", {-2: W.P.to_bytes(32, "big")})):
            key = k.cose(); key.update(change)
            with self.subTest(name), self.assertRaises(W.Invalid):
                W.cose_es256(key)
        key = k.cose(); key.pop(-3)
        with self.assertRaises(W.Invalid):
            W.cose_es256(key)


class Registration(unittest.TestCase):
    def setUp(self):
        self.k, self.ch = SoftKey(), secrets.token_bytes(32)

    def reg(self, cdj, att, ch=None, origin=ORIGIN, rp=RP):
        return W.verify_registration(cdj, att, ch or self.ch, origin, rp)

    def test_a_new_passkey(self):
        got = self.reg(*self.k.create(self.ch))
        self.assertEqual((got["cred_id"], got["x"], got["y"], got["count"]), (self.k.cred, self.k.x, self.k.y, 0))
        cdj, _ = self.k.create(self.ch)                                                # backed up in iCloud (BE, BS): fine
        att = cbor({"fmt": "none", "attStmt": {}, "authData": self.k.auth_data(flags=W.UP | W.UV | W.BE | W.BS, attested=True)})
        self.assertEqual(self.reg(cdj, att)["cred_id"], self.k.cred)
        att = cbor({"fmt": "none", "attStmt": {}, "authData": self.k.auth_data(flags=W.UP | W.UV | W.ED, attested=True, extra=cbor({"credProtect": 2}))})
        self.assertEqual(self.reg(cdj, att)["cred_id"], self.k.cred)                   # extensions: a map, read and set aside

    def test_refused(self):
        k, ch = self.k, self.ch
        cdj, att = k.create(ch)
        ad = lambda **kw: cbor({"fmt": "none", "attStmt": {}, "authData": k.auth_data(attested=True, **kw)})
        cd = lambda **kw: json.dumps(dict({"type": "webauthn.create", "challenge": W.b64u(ch), "origin": ORIGIN}, **kw)).encode()
        cases = {
            "another challenge": (cdj, att, secrets.token_bytes(32), ORIGIN, RP),
            "another origin": (cdj, att, ch, "https://%s:9999" % RP, RP),
            "another rpId": (cdj, att, ch, ORIGIN, "other-mac.tail0000.ts.net"),
            "type get": (cd(type="webauthn.get"), att, ch, ORIGIN, RP),
            "cross origin": (cd(crossOrigin=True), att, ch, ORIGIN, RP),
            "top origin": (cd(topOrigin="https://example.com"), att, ch, ORIGIN, RP),
            "token binding": (cd(tokenBinding={"status": "present", "id": "x"}), att, ch, ORIGIN, RP),
            "duplicate key in client data": (b'{"type":"webauthn.create","type":"webauthn.create","challenge":"%s","origin":"%s"}' % (W.b64u(ch).encode(), ORIGIN.encode()), att, ch, ORIGIN, RP),
            "client data not JSON": (b"x" * 40, att, ch, ORIGIN, RP),
            "client data an array": (b"[" + b'"x",' * 10 + b'"x"]', att, ch, ORIGIN, RP),
            "client data too large": (cd(pad="x" * 3000), att, ch, ORIGIN, RP),
            "not verified (no UV)": (cdj, ad(flags=W.UP), ch, ORIGIN, RP),
            "not present (no UP)": (cdj, ad(flags=W.UV), ch, ORIGIN, RP),
            "BS without BE": (cdj, ad(flags=W.UP | W.UV | W.BS), ch, ORIGIN, RP),
            "passkey for another host": (cdj, ad(rp="evil.example"), ch, ORIGIN, RP),
            "trailing bytes": (cdj, ad(extra=b"\x00"), ch, ORIGIN, RP),
            "extensions not a map": (cdj, ad(flags=W.UP | W.UV | W.ED, extra=cbor([1])), ch, ORIGIN, RP),
            "RSA key": (cdj, ad(cose={1: 3, 3: -257, -1: b"n" * 256, -2: b"\x01\x00\x01"}), ch, ORIGIN, RP),
            "attestation packed": (cdj, cbor({"fmt": "packed", "attStmt": {}, "authData": k.auth_data(attested=True)}), ch, ORIGIN, RP),
            "attestation statement": (cdj, cbor({"fmt": "none", "attStmt": {"sig": b"x"}, "authData": k.auth_data(attested=True)}), ch, ORIGIN, RP),
            "extra field": (cdj, cbor({"fmt": "none", "attStmt": {}, "authData": k.auth_data(attested=True), "x": 1}), ch, ORIGIN, RP),
            "no credential data": (cdj, cbor({"fmt": "none", "attStmt": {}, "authData": k.auth_data()}), ch, ORIGIN, RP),
            "authData not bytes": (cdj, cbor({"fmt": "none", "attStmt": {}, "authData": "x" * 40}), ch, ORIGIN, RP),
        }
        for name, args in cases.items():
            with self.subTest(name), self.assertRaises(W.Invalid):
                W.verify_registration(*args)
        short = SoftKey(); short.cred = b"\x01" * 8                                       # a credential id shorter than 16 bytes
        with self.assertRaises(W.Invalid):
            self.reg(*short.create(ch))


class Assertion(unittest.TestCase):
    def setUp(self):
        self.k, self.ch = SoftKey(), secrets.token_bytes(32)

    def check(self, cdj, ad, sig, ch=None, count=0, x=None):
        return W.verify_assertion(cdj, ad, sig, ch or self.ch, ORIGIN, RP, x or self.k.x, self.k.y, count)

    def test_signed_with_face_id(self):
        self.assertEqual(self.check(*self.k.get(self.ch))["count"], 0)
        k = SoftKey(count_step=1)                                                       # a key that counts: each use higher
        self.assertEqual(W.verify_assertion(*k.get(self.ch), self.ch, ORIGIN, RP, k.x, k.y, 0)["count"], 1)
        got = k.get(self.ch)
        self.assertEqual(W.verify_assertion(*got, self.ch, ORIGIN, RP, k.x, k.y, 1)["count"], 2)
        with self.assertRaises(W.Invalid):                                              # the same count again: a copy of the key?
            W.verify_assertion(*got, self.ch, ORIGIN, RP, k.x, k.y, 2)
        with self.assertRaises(W.Invalid):                                              # 0 after it counted
            self.check(*self.k.get(self.ch), count=5)

    def test_refused(self):
        k, ch = self.k, self.ch
        other = SoftKey()
        cases = {
            "another challenge": (k.get(ch), {"ch": secrets.token_bytes(32)}),
            "another key": (other.get(ch), {}),
            "cross origin": (k.get(ch, cdj=k.client_data("webauthn.get", ch, crossOrigin=True)), {}),
            "type create": (k.get(ch, cdj=k.client_data("webauthn.create", ch)), {}),
            "another origin": (k.get(ch, cdj=json.dumps({"type": "webauthn.get", "challenge": W.b64u(ch), "origin": "https://evil.example"}).encode()), {}),
            "no Face ID (UV)": (k.get(ch, flags=W.UP), {}),
            "no UP": (k.get(ch, flags=W.UV), {}),
            "credential data in a sign-in": (k.get(ch, ad=k.auth_data(attested=True)), {}),
            "another rpId": (k.get(ch, ad=k.auth_data(rp="evil.example")), {}),
            "trailing bytes": (k.get(ch, ad=k.auth_data(extra=b"\x00")), {}),
            "short authData": (k.get(ch, ad=b"\x00" * 36), {}),
        }
        for name, (got, kw) in cases.items():
            with self.subTest(name), self.assertRaises(W.Invalid):
                self.check(*got, ch=kw.get("ch"))
        c, a, s = k.get(ch)
        for name, args in (("signature of other data", (c, k.auth_data(count=7), s)), ("client data changed", (c.replace(b'"crossOrigin": false', b'"crossOrigin": null'), a, s)),
                           ("signature cut", (c, a, s[:-1])), ("no signature", (c, a, b""))):
            with self.subTest(name), self.assertRaises(W.Invalid):
                self.check(*args)


class StricterChecks(unittest.TestCase):
    """crossOrigin only absent or exactly false; extensions at sign-in only as a map; BE as at registration."""

    def test_cross_origin_only_absent_or_false(self):
        k, ch = SoftKey(), secrets.token_bytes(32)
        for bad in (None, 0, "false", [], {}, 1, True):
            cdj = json.dumps({"type": "webauthn.get", "challenge": W.b64u(ch), "origin": ORIGIN, "crossOrigin": bad}).encode()
            with self.subTest(bad), self.assertRaises(W.Invalid):
                W.verify_assertion(*k.get(ch, cdj=cdj), ch, ORIGIN, RP, k.x, k.y, 0)
        cdj = json.dumps({"type": "webauthn.get", "challenge": W.b64u(ch), "origin": ORIGIN}).encode()        # absent: fine
        self.assertEqual(W.verify_assertion(*k.get(ch, cdj=cdj), ch, ORIGIN, RP, k.x, k.y, 0)["count"], 0)

    def test_extensions_at_sign_in(self):
        k, ch = SoftKey(), secrets.token_bytes(32)
        ok = k.get(ch, ad=k.auth_data(flags=W.UP | W.UV | W.ED, extra=cbor({"credProtect": 2})))
        self.assertEqual(W.verify_assertion(*ok, ch, ORIGIN, RP, k.x, k.y, 0)["count"], 0)
        for extra in (cbor([1]), cbor("x"), b"", cbor({"a": 1}) + b"\x00", b"\xa1"):
            with self.subTest(extra), self.assertRaises(W.Invalid):
                W.verify_assertion(*k.get(ch, ad=k.auth_data(flags=W.UP | W.UV | W.ED, extra=extra)), ch, ORIGIN, RP, k.x, k.y, 0)

    def test_backup_eligibility_as_at_registration(self):
        k, ch = SoftKey(), secrets.token_bytes(32)
        synced = k.get(ch, flags=W.UP | W.UV | W.BE | W.BS)
        self.assertEqual(W.verify_assertion(*synced, ch, ORIGIN, RP, k.x, k.y, 0, backup_eligible=True)["count"], 0)
        with self.assertRaises(W.Invalid):
            W.verify_assertion(*synced, ch, ORIGIN, RP, k.x, k.y, 0, backup_eligible=False)
        with self.assertRaises(W.Invalid):
            W.verify_assertion(*k.get(ch), ch, ORIGIN, RP, k.x, k.y, 0, backup_eligible=True)


def qr_read(m):
    """What a scanner reads from the modules of a QR code (rows of True = dark, no quiet zone): (text, {version, level, mask}).
    ISO/IEC 18004 written here anew, apart from qr.py -- none of its tables or functions is asked, so a slip there (a mask, the
    spread over the blocks, a codeword out of place) does not read back as right: the patterns a scanner looks for, the format
    bits (both copies, their BCH code), the version (from the size; from version 7 both copies of its bits), the modules in
    their zigzag order with the mask taken off, the blocks put apart again, every block's Reed-Solomon check (all syndromes
    zero: nothing to mend), then the text in byte mode and the padding after it. ValueError where a scanner would give up or
    would have to mend."""
    n = len(m)
    version = (n - 17) // 4
    if n < 21 or (n - 17) % 4 or version > 40 or any(len(row) != n for row in m):
        raise ValueError("no size of a QR code")
    function = [[False] * n for _ in range(n)]

    def need(ok, what):
        if not ok:
            raise ValueError(what)

    def fixed(x, y, dark=None):
        function[y][x] = True
        need(dark is None or bool(m[y][x]) == dark, "pattern broken at %d, %d" % (x, y))
    for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):                                     # finders, their light separators
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                if 0 <= cx + dx < n and 0 <= cy + dy < n:
                    fixed(cx + dx, cy + dy, max(abs(dx), abs(dy)) in (0, 1, 3))
    for i in range(8, n - 8):                                                           # timing
        fixed(i, 6, i % 2 == 0)
        fixed(6, i, i % 2 == 0)
    count = version // 7 + 2 if version > 1 else 0                                      # alignment patterns: where the standard puts them
    step = 26 if version == 32 else (version * 4 + count * 2 + 1) // (count * 2 - 2) * 2 if count else 0
    centres = [6] + [n - 7 - i * step for i in range(count - 2, -1, -1)] if count else []
    for cx in centres:
        for cy in centres:
            if (cx, cy) not in ((6, 6), (6, n - 7), (n - 7, 6)):
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        fixed(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)
    fixed(8, n - 8, True)                                                               # the dark module

    def bch(value, bits, poly, length):                                                 # the check bits that belong to `value`
        rem = value << length
        for i in range(bits + length - 1, length - 1, -1):
            if rem >> i & 1:
                rem ^= poly << (i - length)
        return rem
    first = [(8, i) for i in range(6)] + [(8, 7), (8, 8), (7, 8)] + [(14 - i, 8) for i in range(9, 15)]     # format bits 0..14, twice
    second = [(n - 1 - i, 8) for i in range(8)] + [(8, n - 15 + i) for i in range(8, 15)]
    words = []
    for cells in (first, second):
        for x, y in cells:
            fixed(x, y)
        words.append(sum(bool(m[y][x]) << i for i, (x, y) in enumerate(cells)) ^ 0x5412)
    need(words[0] == words[1], "the two copies of the format bits differ")
    data = words[0] >> 10
    need(bch(data, 5, 0x537, 10) == words[0] & 0x3FF, "format bits: check bits wrong")
    level, mask = "MLHQ"[data >> 3], data & 7
    if version >= 7:                                                                    # version bits 0..17, twice
        copies = []
        for cells in ([(n - 11 + i % 3, i // 3) for i in range(18)], [(i // 3, n - 11 + i % 3) for i in range(18)]):
            for x, y in cells:
                fixed(x, y)
            copies.append(sum(bool(m[y][x]) << i for i, (x, y) in enumerate(cells)))
        need(copies[0] == copies[1] and copies[0] >> 12 == version and bch(version, 6, 0x1F25, 12) == copies[0] & 0xFFF, "version bits wrong")
    masks = (lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0, lambda x, y: (x + y) % 3 == 0,
             lambda x, y: (y // 2 + x // 3) % 2 == 0, lambda x, y: x * y % 2 + x * y % 3 == 0,
             lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0, lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0)
    bits, right, up = [], n - 1, True
    while right > 0:                                                                    # two columns at a time, from the right, up and down
        right -= right == 6                                                             # (the timing column is skipped)
        for y in (range(n - 1, -1, -1) if up else range(n)):
            for x in (right, right - 1):
                if not function[y][x]:
                    bits.append(bool(m[y][x]) ^ masks[mask](x, y))
        right, up = right - 2, not up
    codewords = [sum(b << (7 - i) for i, b in enumerate(bits[k:k + 8])) for k in range(0, len(bits) - len(bits) % 8, 8)]
    need(version <= 10 and level == "M", "only level M up to version 10 is known here")
    need(len(codewords) == (26, 44, 70, 100, 134, 172, 196, 242, 292, 346)[version - 1], "codewords of this version")
    ec, blocks = ((10, 1), (16, 1), (26, 1), (18, 2), (24, 2), (16, 4), (18, 4), (22, 4), (22, 5), (26, 5))[version - 1]    # level M: check codewords per block, blocks
    short, longer = len(codewords) // blocks - ec, len(codewords) % blocks              # data codewords of a short block; blocks with one more
    sizes = [short + (b >= blocks - longer) for b in range(blocks)]
    order = [b for j in range(short + 1) for b in range(blocks) if j < sizes[b]] + [b for j in range(ec) for b in range(blocks)]
    parts = [[] for _ in range(blocks)]
    for b, c in zip(order, codewords):
        parts[b].append(c)
    exp = [1] * 255                                                                     # GF(256), x^8 + x^4 + x^3 + x^2 + 1
    for i in range(1, 255):
        exp[i] = exp[i - 1] << 1 ^ (0x11D if exp[i - 1] & 0x80 else 0)
    log = {v: i for i, v in enumerate(exp)}
    for block in parts:
        for root in range(ec):                                                          # the block as a polynomial, at each root of the generator
            value = 0
            for c in block:
                value = (exp[(log[value] + root) % 255] if value else 0) ^ c
            need(value == 0, "a block's error correction does not fit its data")
    stream = "".join(format(c, "08b") for b, block in enumerate(parts) for c in block[:sizes[b]])
    need(stream[:4] == "0100", "not byte mode")
    width = 8 if version < 10 else 16
    length = int(stream[4:4 + width], 2)
    end = 4 + width + 8 * length
    need(end <= len(stream), "longer than the code")
    rest = stream[end:]
    pad = rest[min(4, len(rest)):]                                                      # the terminator, zeros to the next codeword, then EC 11 EC 11 ...
    pad = pad[(len(stream) - len(pad)) % 8 and 8 - (len(stream) - len(pad)) % 8:] if pad else pad
    need(set(rest[:len(rest) - len(pad)]) <= {"0"} and all(pad[k:k + 8] == ("11101100", "00010001")[k // 8 % 2] for k in range(0, len(pad), 8)), "padding wrong")
    raw = bytes(int(stream[k:k + 8], 2) for k in range(4 + width, end, 8))
    return raw.decode("utf-8"), {"version": version, "level": level, "mask": mask}


class LockWhileSigningIn(unittest.TestCase):
    """Locked while the page still signs in (enterApp: loadAll, then syncLang) -- one of its requests on its way or its answer not
    yet taken, the language chosen on the sign-in page being saved (its Face ID still asked, from the iPhone), at the Mac or from
    the iPhone (the page's side: kontor.testRemote), by ⌘L, at the Mac and seen by the next request or by the request held itself:
    the sign-in stands, the page is not loaded anew, nothing is drawn behind it, no error below it, the language chosen kept;
    signed in again, page and service speak the language chosen (it was saved, or it is sent again) or the one they spoke.
    KONTOR_CLICK_SEEDS fixed cases (3 by hand; nightly.yml: more, and new ones); KONTOR_FUZZ_SEED=<number> walks one again."""
    ASKS = ["/api/status", "/api/dataset", "/api/config", "/api/accounts", "/api/categories"]
    # what the review found: the language's Face ID left open by a lock (47 at the Mac, 54 by ⌘L), its request seeing the lock
    # itself (94 from the iPhone: loaded anew in the language before; 171 at the Mac: the choice lost)
    FOUND = [47, 54, 94, 171]
    # one request of the sign-in held -- before it goes out or after its answer came --, let go once the page is locked; or the
    # language, its Face ID asked in Kontor's own window to tap (as on the iPhone, where Face ID needs a tap), left open
    HOLD = """([path, when]) => {
        const real = window.fetch; window.__held = ''; window.__go = null; const gate = new Promise(r => { window.__go = r; });
        window.fetch = async (u, o) => {
          if (new URL(String(u), location.href).pathname !== path || window.__held) return real(u, o);
          if (when === 'faceid') { window.__held = 'faceid';
            return new Response(JSON.stringify({confirm: 'needed', error: 'Face ID'}), {status: 403, headers: {'Content-Type': 'application/json'}}); }
          window.__held = 'waiting';
          if (when === 'request') { await gate; return real(u, o); }
          const r = await real(u, o); window.__held = 'answered'; await gate; return r; };
        window.faceConfirm = () => pkTap(() => new Promise(() => {}));
        const enter = enterApp; window.__entered = 0;
        window.enterApp = async (...a) => { try { return await enter(...a); } finally { window.__entered++; } };
        window.addEventListener('beforeunload', () => sessionStorage.setItem('__unload', '1')); }"""

    def test_random_lock_while_signing_in(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright missing")
        import test_e2e as E
        import fixtures as F
        page = E.PageLogicBrowserTest                    # (its service and sign-in)
        d, store, app, srv = page._open(self)
        url = "http://127.0.0.1:%d/" % srv.server_address[1]
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                try:
                    first = b.new_page(); first.goto(url); page._sign_in(first, first=True); first.close()
                    for seed in F.fuzz_seeds("Sperren während der Anmeldung", "KONTOR_CLICK_SEEDS", 3, self.FOUND):
                        with self.subTest(seed=seed):
                            self.case(E, b, url, store, app, random.Random(seed), seed)
                finally:
                    b.close()
        finally:
            page._close(self, d, app, srv)

    def case(self, E, b, url, store, app, rnd, seed):
        had = rnd.choice(["de", "en"])
        remote, change = rnd.random() < 0.6, rnd.random() < 0.7
        chosen = ("en" if had == "de" else "de") if change else had
        hold = rnd.choice(self.ASKS + (["/api/language"] * 3 if change else []))
        when = rnd.choice(["request", "answer"] + (["faceid", "faceid"] if remote and hold == "/api/language" else []))
        how = rnd.choice(["lock", "lock", "elsewhere"] + (["unnoticed"] if when == "request" else []))
        case = "seed %d: %s, %s, %s gehalten (%s), %s" % (seed, "iPhone" if remote else "Mac", "%s -> %s" % (had, chosen) if change else had,
                                                       hold, when, how)
        cfg = copy.deepcopy(app.config); cfg.setdefault("ui", {})["language"] = had; app.save_config(cfg)
        ctx = b.new_context(viewport={"width": 430 if remote else 1360, "height": 900})
        ctx.add_init_script("localStorage.getItem('kontor.lang') || localStorage.setItem('kontor.lang', %s)%s"
                            % (json.dumps(had), "; localStorage.setItem('kontor.testRemote', '1')" if remote else ""))
        pg = ctx.new_page(); errors, loads = [], []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("load", lambda q: loads.append(q.url))       # (loaded anew -- a new hash or history entry is no load)
        try:
            pg.goto(url); pg.wait_for_selector("#login-pw")
            if change:
                with pg.expect_navigation(): pg.select_option("#lang-sel", chosen)
                pg.wait_for_selector("#login-pw")
            pg.evaluate(self.HOLD, [hold, when]); seen = len(loads)
            pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.click("#login-btn")
            if when == "faceid":
                pg.wait_for_selector("#pk-tap button[data-a='no']")
            else:
                E.until(pg, "window.__held === %s" % json.dumps("waiting" if when == "request" else "answered"))
            if how == "lock":
                pg.evaluate("lockNow()")                 # (awaited: a page loaded anew by it would end it)
            elif how == "elsewhere":                     # locked at the Mac, seen with the page's next request
                app.sessions.drop_all(); pg.evaluate("api('/api/status').catch(() => null)")
            else:                                        # locked at the Mac, seen by the request held itself
                app.sessions.drop_all(); pg.evaluate("window.__go && window.__go()")
            pg.wait_for_selector("#login:not(.hidden)")
            pg.evaluate("window.__go && window.__go()")
            pg.wait_for_function("() => window.__entered >= 1 || sessionStorage.getItem('__unload') === '1'", timeout=15000)
            got = pg.evaluate("""() => ({unload: sessionStorage.getItem('__unload'), shell: !$('#shell').classList.contains('hidden'),
                                       login: !$('#login').classList.contains('hidden'), err: $('#login-err').textContent.trim(),
                                       drawn: !!$('#main [data-ex]'), data: !!(S.DATA || S.CFG || S.STATUS), tap: !!$('#pk-tap'),
                                       lang: LANG, pending: localStorage.getItem('kontor.lang.pending')})""")
            self.assertEqual((got["unload"], len(loads) - seen), (None, 0), case + ": loaded anew behind the sign-in")
            self.assertEqual((got["shell"], got["login"], got["err"], got["drawn"], got["data"], got["tap"]), (False, True, "", False, False, False), case)
            self.assertEqual((got["lang"], got["pending"]), (chosen, "1" if change else None), case + ": the language chosen kept")
            # signed in again: one language on both sides -- the one chosen
            E.PageLogicBrowserTest._sign_in(pg)
            E.until(pg, "window.__entered >= 2 && !!(S.CFG && S.CFG.ui && S.STATUS)")
            self.assertEqual(pg.evaluate("[LANG, S.CFG.ui.language, localStorage.getItem('kontor.lang.pending')]"), [chosen, chosen, None], case)
            self.assertEqual((store.load("config.json").get("ui") or {}).get("language") or "de", chosen, case)
            self.assertEqual((len(loads) - seen, errors), (0, []), case)
        finally:
            ctx.close()


class QrCode(unittest.TestCase):
    def test_reed_solomon_and_bits(self):
        # the classic example ("HELLO WORLD", version 1-M): its data codewords and the error correction that belongs to them
        self.assertEqual(qr.rs_remainder([32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17], 10),
                         [196, 35, 39, 119, 235, 215, 231, 226, 93, 23])
        self.assertEqual(qr.format_bits(0), 0b101010000010010)                          # level M, mask 0
        self.assertEqual(qr.version_bits(7), 0x07C94)

    def test_structure(self):
        for n, version in ((10, 1), (95, 6), (200, 10)):
            m = qr.matrix(("https://%s:%d/#pair=" % (RP, PORT) + secrets.token_urlsafe(160))[:n])
            self.assertEqual(len(m), version * 4 + 17)
            for cx, cy in ((3, 3), (len(m) - 4, 3), (3, len(m) - 4)):                   # the three finder patterns
                self.assertTrue(all(m[cy][cx + d] for d in (-1, 0, 1)) and not m[cy][cx - 2] and m[cy][cx - 3])
            self.assertTrue(m[len(m) - 8][8])                                           # the dark module
        size, path = qr.svg_path("https://%s:%d/#pair=x" % (RP, PORT))
        self.assertEqual(size, len(qr.matrix("https://%s:%d/#pair=x" % (RP, PORT))) + 8)
        self.assertRegex(path, r"^(M\d+ \d+h\d+v1h-\d+z)+$")
        with self.assertRaises(ValueError):
            qr.matrix("x" * 214)

    def test_a_scanner_reads_it(self):
        """The code read back the way a scanner does (qr_read, written apart from qr.py) -- on every machine, no library: a
        link of every length a code can hold (each version up to 10 with its block layout, whatever mask Kontor chose), always
        in the smallest code that holds it."""
        holds = (14, 26, 42, 62, 84, 106, 122, 152, 180, 213)                          # bytes a version holds at level M
        for n in range(1, 214):
            link = ("https://%s:%d/#pair=" % (RP, PORT) + secrets.token_urlsafe(200))[:n]
            text, how = qr_read(qr.matrix(link))
            self.assertEqual((text, how["version"], how["level"]), (link, 1 + sum(n > h for h in holds), "M"), n)
        self.assertEqual(qr_read(qr.matrix("Zugang für Küche & Büro – größer"))[0], "Zugang für Küche & Büro – größer")     # UTF-8

    def test_every_mask_is_read(self):
        # Kontor takes the mask with the lowest penalty; a scanner reads whichever the format bits name -- all eight, small and large
        for text in ("https://%s:%d/#pair=abc" % (RP, PORT), "https://%s:%d/#pair=" % (RP, PORT) + "k" * 150):
            raw = text.encode("utf-8")
            version = len(qr.matrix(text)) // 4 - 4
            for mask in range(8):
                g = qr._Grid(version)
                g.functions()
                g.place(qr._interleave(qr._data_codewords(raw, version), version))
                g.format(mask)
                self.assertEqual(qr_read(g.masked(mask)), (text, {"version": version, "level": "M", "mask": mask}))

    def test_the_reader_gives_up_on_a_wrong_code(self):
        # the reader is no rubber stamp: what a scanner could not read (or would have to mend) is refused
        text = "https://%s:%d/#pair=" % (RP, PORT) + "k" * 80
        good = qr.matrix(text)
        n = len(good)
        self.assertEqual(qr_read(good)[0], text)

        def changed(*cells):
            m = [list(row) for row in good]
            for x, y in cells:
                m[y][x] = not m[y][x]
            return m
        for what, bad in (("a data module", changed((n - 1, n - 1))), ("one in the middle", changed((n // 2 + 2, n // 2 + 1))),
                          ("a format bit", changed((8, 0), (n - 1, 8))), ("a finder pattern", changed((3, 3))),
                          ("the timing pattern", changed((6, 10))), ("the dark module", changed((8, n - 8))),
                          ("not a square", good[:-1]), ("no size of a code", [row[:-1] for row in good[:-1]])):
            with self.assertRaises(ValueError, msg=what):
                qr_read(bad)
        g = qr._Grid(n // 4 - 4)                                                       # the mask named is not the mask used
        g.functions()
        g.place(qr._interleave(qr._data_codewords(text.encode("utf-8"), g.version), g.version))
        g.format(3)
        with self.assertRaises(ValueError):
            qr_read(g.masked(5))
        g.format(5)
        self.assertEqual(qr_read(g.masked(5))[0], text)


class FakeStore:
    is_open = True

    def __init__(self):
        self.files, self.aside, self.broken = {}, [], None

    def load_shared(self, name, default=None):
        if self.broken is not None and name in self.files:
            raise self.broken
        return self.files.get(name, default)

    def update(self, name, fn, default=None):
        obj = copy.deepcopy(self.load_shared(name, default if default is not None else {}))
        fn(obj)
        self.files[name] = obj
        return obj

    def save(self, name, obj):
        self.files[name] = copy.deepcopy(obj)

    def set_aside(self, name):
        self.aside.append(name)
        self.files.pop(name, None)
        self.broken = None
        return name + ".enc.damaged-20261123-120000"

    def delete(self, name):
        self.files.pop(name, None)


class Devices(unittest.TestCase):
    def setUp(self):
        self.now = [1000.0]
        self.d = D.Devices(FakeStore(), clock=lambda: self.now[0])

    def test_pairing_link(self):
        t = self.d.pairing_new(True, by="sid-mac")
        self.assertGreaterEqual(len(t), 40)
        self.assertIsNotNone(self.d.pairing_check(t)); self.assertIsNotNone(self.d.pairing_check(t))      # valid until used
        self.assertEqual(self.d.pairing_check(t)["by"], "sid-mac")
        for bad in (t[:-1], t + "x", t.upper(), "", None, 5, "x" * 30):
            self.assertIsNone(self.d.pairing_check(bad))
        t2 = self.d.pairing_new(False)                                                 # a new one: the one before is gone
        self.assertIsNone(self.d.pairing_check(t)); self.assertFalse(self.d.pairing_check(t2)["changes"])
        self.assertTrue(self.d.pairing_set(True)); self.assertTrue(self.d.pairing_check(t2)["changes"])
        self.assertIsNotNone(self.d.pairing_take(t2)); self.assertIsNone(self.d.pairing_take(t2)); self.assertIsNone(self.d.pairing_check(t2))
        t3 = self.d.pairing_new(True)
        self.now[0] += D.PAIR_SECONDS - 1
        self.assertIsNotNone(self.d.pairing_check(t3))
        self.now[0] += 2
        self.assertIsNone(self.d.pairing_check(t3)); self.assertIsNone(self.d.pairing_take(t3)); self.assertIsNone(self.d.pairing_state())

    def test_challenges(self):
        c = self.d.challenge_new("confirm", "s1", {"sid": "s1"})
        self.assertIsNone(self.d.challenge_take(c, "login", "s1"))                     # made for something else
        self.assertIsNone(self.d.challenge_take(c, "confirm", "s2"))                   # ... or someone else
        self.assertEqual(self.d.challenge_take(c, "confirm", "s1"), {"sid": "s1"})
        self.assertIsNone(self.d.challenge_take(c, "confirm", "s1"))                   # once
        c = self.d.challenge_new("login", "10.0.0.1", {})
        self.now[0] += D.CHALLENGE_SECONDS
        self.assertIsNone(self.d.challenge_take(c, "login", "10.0.0.1"))               # expired
        self.assertIsNone(self.d.challenge_take(b"x" * 31, "login", "10.0.0.1"))

    def test_nobody_pushes_out_anothers_challenges(self):
        mine = self.d.challenge_new("confirm", "session-a", {"n": "a"})
        login = self.d.challenge_new("login", "100.64.0.9", {"n": "phone"})
        for i in range(500):                                                           # someone else, as often as they like
            self.d.challenge_new("login", "100.64.0.66", {"n": i})
            self.d.challenge_new("confirm", "session-b", {"n": i})
            self.d.challenge_new("pair", "100.64.0.66", {"n": i})
        self.assertEqual(self.d.challenge_take(mine, "confirm", "session-a"), {"n": "a"})
        self.assertEqual(self.d.challenge_take(login, "login", "100.64.0.9"), {"n": "phone"})
        own = [self.d.challenge_new("confirm", "session-a", {"n": i}) for i in range(D.PER_OWNER["confirm"] + 1)]
        self.assertIsNone(self.d.challenge_take(own[0], "confirm", "session-a"))       # a session's own oldest goes, nobody else's
        self.assertEqual(self.d.challenge_take(own[-1], "confirm", "session-a"), {"n": D.PER_OWNER["confirm"]})
        firsts = [self.d.challenge_new("login", "100.64.%d.%d" % (i // 250, i % 250), {}) for i in range(D.MAX_OWNERS + 5)]
        self.assertIsNone(self.d.challenge_take(firsts[0], "login", "100.64.0.0"))     # many addresses: the longest waiting goes
        self.assertIsNotNone(self.d.challenge_take(firsts[-1], "login", "100.64.%d.%d" % ((D.MAX_OWNERS + 4) // 250, (D.MAX_OWNERS + 4) % 250)))

    def test_budget_for_sign_in_challenges(self):
        self.assertTrue(all(self.d.allow("100.64.0.66") for _ in range(D.OPTIONS_PER_MINUTE)))
        self.assertFalse(self.d.allow("100.64.0.66")); self.assertTrue(self.d.allow("100.64.0.9"))
        self.now[0] += 61
        self.assertTrue(self.d.allow("100.64.0.66"))

    def test_devices_and_names(self):
        k = SoftKey()
        self.assertFalse(self.d.passkey_only())
        dev = self.d.add("  Mein\u200b iPhone\n", k.cred, k.x, k.y, b"u" * 16, RP, 0, changes=True, be=True)
        self.assertEqual((dev["name"], dev["changes"], dev["be"]), ("Mein iPhone", True, True)); self.assertTrue(self.d.passkey_only())     # on once a device is there
        self.assertEqual(self.d.by_credential(k.cred)["id"], dev["id"])
        with self.assertRaises(ValueError):
            self.d.add("x", k.cred, k.x, k.y, b"u" * 16, RP, 0)                        # the same passkey twice
        self.d.set_passkey_only(False); self.assertFalse(self.d.passkey_only())
        self.assertTrue(self.d.set_changes(dev["id"], False)); self.assertFalse(self.d.get(dev["id"])["changes"])
        self.d.used(dev["id"], 7); self.d.used(dev["id"], 3)
        self.assertEqual(self.d.get(dev["id"])["count"], 7)                            # never lower than before
        c = self.d.challenge_new("confirm", "s1", {"device": dev["id"]})
        self.assertEqual(self.d.remove(dev["id"])["id"], dev["id"])
        self.assertIsNone(self.d.get(dev["id"])); self.assertIsNone(self.d.challenge_take(c, "confirm", "s1"))     # its challenges went with it
        self.assertIsNone(self.d.remove(dev["id"])); self.assertIsNone(self.d.get("../x"))
        self.assertEqual(D.clean_name(""), "iPhone"); self.assertEqual(len(D.clean_name("x" * 100)), D.NAME_MAX)
        # "only with Face ID" set by hand holds as set -- also with the last device gone (lost, removed): the password then
        # signs nobody in from elsewhere until it is switched off at the Mac; never touched: on only while a device is added
        self.assertFalse(self.d.passkey_only())                                        # (switched off above: off)
        self.d.set_passkey_only(True)
        self.assertTrue(self.d.store.files["devices.json"]["passkey_only"]); self.assertEqual(self.d.all(), [])
        self.assertTrue(self.d.passkey_only())
        self.d.add("z", k.cred, k.x, k.y, b"u" * 16, RP, 0)
        self.assertTrue(self.d.passkey_only())                                         # one added again: as set
        fresh = D.Devices(FakeStore(), clock=lambda: self.now[0])
        new = fresh.add("n", k.cred, k.x, k.y, b"u" * 16, RP, 0)
        self.assertNotIn("passkey_only", fresh.store.files["devices.json"]); self.assertTrue(fresh.passkey_only())
        other = fresh.add("m", SoftKey().cred, k.x, k.y, b"w" * 16, RP, 0)
        fresh.remove(other["id"])                                                      # one of two removed: nothing stored for it
        self.assertNotIn("passkey_only", fresh.store.files["devices.json"]); self.assertTrue(fresh.passkey_only())
        # the last one removed while it was on by itself (never set): it stays on, stored -- the iPhone lost and removed
        fresh.remove(new["id"])
        self.assertIs(fresh.store.files["devices.json"]["passkey_only"], True); self.assertTrue(fresh.passkey_only())
        fresh.set_passkey_only(False)                                                  # switched off at the Mac: off, and it stays off
        again = fresh.add("n", k.cred, k.x, k.y, b"u" * 16, RP, 0)
        self.assertFalse(fresh.passkey_only())
        fresh.remove(again["id"])
        self.assertIs(fresh.store.files["devices.json"]["passkey_only"], False); self.assertFalse(fresh.passkey_only())
        for odd in ("ja", 1, None, []):                                                # not a yes or no: as if not set (no device: off)
            fresh.store.files["devices.json"]["passkey_only"] = odd
            self.assertFalse(fresh.passkey_only(), odd)
        # a damaged list was set aside (no devices, on): switched off at the Mac, it is off
        self.d.store.files["devices.json"] = {"devices": [], "passkey_only": True, "damaged": {"kept": "x", "time": "2026-11-23 12:00"}}
        self.assertTrue(self.d.passkey_only())
        self.d.set_passkey_only(False); self.assertFalse(self.d.passkey_only()); self.assertTrue(self.d.damaged())

    def test_a_damaged_list_is_set_aside_and_fails_closed(self):
        import storage
        k = SoftKey()
        self.d.add("x", k.cred, k.x, k.y, b"u" * 16, RP, 0)
        self.d.set_passkey_only(False)
        self.d.store.broken = storage.StoreDamaged("devices.json.enc: check sum", "devices.json")
        self.assertEqual(self.d.all(), [])
        self.assertEqual(self.d.store.aside, ["devices.json"])
        self.assertTrue(self.d.passkey_only())                                         # fail closed: no password from elsewhere
        self.assertEqual(self.d.damaged()["kept"], "devices.json.enc.damaged-20261123-120000")
        self.d.add("y", k.cred, k.x, k.y, b"u" * 16, RP, 0)                            # added again: the note is done
        self.assertIsNone(self.d.damaged()); self.assertTrue(self.d.passkey_only())
        self.d.store.broken = storage.StoreError("openssl not there")                  # may pass: nothing set aside, nothing let in
        self.assertEqual(self.d.all(), []); self.assertTrue(self.d.passkey_only()); self.assertEqual(self.d.store.aside, ["devices.json"])
        self.d.store.broken = None
        self.d.store.files["devices.json"] = ["not", "a", "list"]                      # JSON, but not the list: damaged too
        self.assertEqual(self.d.all(), []); self.assertEqual(len(self.d.store.aside), 2)


class DevicesStore(unittest.TestCase):
    def test_only_with_face_id_reads_the_list_once_and_a_failed_read_is_closed(self):
        """An iPhone is added, "Nur mit Face ID" on by itself: the list was read twice for it, and a second read that failed
        (a passing error) made it "off" -- open, the password signed in from elsewhere. One read; one that fails: closed."""
        import storage
        st = FakeStore()
        d = D.Devices(st)
        k = SoftKey()
        d.add("x", k.cred, k.x, k.y, b"u" * 16, RP, 0)
        self.assertTrue(d.passkey_only())
        real, reads = st.load_shared, []

        def fails_at(nth):
            def load(name, default=None):
                reads.append(name)
                if len(reads) == nth:
                    raise storage.StoreError("openssl not there")
                return real(name, default)
            return load
        for nth in (1, 2, 3):
            del reads[:]
            st.load_shared = fails_at(nth)
            self.assertTrue(d.passkey_only(), nth)
            self.assertEqual(reads, ["devices.json"], nth)                              # read once, whatever becomes of it
        st.load_shared = real
        d.set_passkey_only(False)                                                      # switched off at the Mac: off while it reads ...
        self.assertFalse(d.passkey_only())
        st.broken = storage.StoreError("openssl not there")
        self.assertTrue(d.passkey_only())                                              # ... and closed while it does not
        st.broken = None
        self.assertFalse(d.passkey_only())

    def test_rights_per_device_from_one_read_and_closed_while_it_fails(self):
        """The mark that each device's tick alone decides (per_device) and its carrying over (adopt): from one read of the
        list; a read that fails is closed -- never "no device, so per device" (the old switch "Nur ansehen" would no longer
        stop a ticked device), never "done" without the mark written (the old switch would be dropped, the ticks not carried)."""
        import storage
        st = FakeStore()
        d = D.Devices(st)
        self.assertTrue(d.per_device())                                                # no file yet: no device
        k = SoftKey()
        d.add("x", k.cred, k.x, k.y, b"u" * 16, RP, 0, changes=True)
        self.assertIs(st.files["devices.json"]["per_device"], True)                    # the first one: nothing to carry over
        st.files["devices.json"].pop("per_device")                                     # as written before the update
        self.assertFalse(d.per_device())
        st.broken = storage.StoreError("openssl not there")
        self.assertFalse(d.per_device())                                               # not readable right now: closed
        self.assertFalse(d.adopt(True))
        st.broken = None
        real, reads = st.load_shared, []

        def fails_at(nth):
            def load(name, default=None):
                reads.append(name)
                if len(reads) == nth:
                    raise storage.StoreError("openssl not there")
                return real(name, default)
            return load
        for nth in (1, 2, 3):                                                          # whichever read fails: no "done" without the mark
            del reads[:]
            st.load_shared = fails_at(nth)
            try:
                done = d.adopt(False)
            except D.NotWritable:
                done = False
            st.load_shared = real
            self.assertEqual(done, st.files["devices.json"].get("per_device") is True, nth)
            if done:
                break
        self.assertTrue(d.per_device()); self.assertEqual([x["changes"] for x in d.all()], [True])     # "Mit Face ID ändern": the tick stays
        st.files["devices.json"].pop("per_device")
        self.assertTrue(d.adopt(True)); self.assertEqual([x["changes"] for x in d.all()], [False])     # "Nur ansehen": off
        d.set_changes(d.all()[0]["id"], True)
        self.assertTrue(d.adopt(True)); self.assertEqual([x["changes"] for x in d.all()], [True])      # once: a tick set afterwards stays
        d.store.is_open = False
        self.assertFalse(d.per_device()); self.assertFalse(d.adopt(True))

    def test_not_writable_and_not_readable_right_now(self):
        import storage
        st = FakeStore()
        d = D.Devices(st)
        k = SoftKey()
        dev = d.add("x", k.cred, k.x, k.y, b"u" * 16, RP, 0)
        self.assertIs(d.present(dev["id"]), True); self.assertIs(d.present("d" + "0" * 16), False); self.assertTrue(d.readable())
        st.broken = storage.StoreError("openssl not there")                           # a passing error: nothing ends, nothing let in
        self.assertIsNone(d.present(dev["id"])); self.assertFalse(d.readable()); self.assertIsNone(d.get(dev["id"]))
        with self.assertRaises(D.NotWritable) as e:                                    # never written over what did not read
            d.set_passkey_only(False)
        self.assertEqual(str(e.exception), D.tr("s_pk_liste_nicht_speicherbar"))
        self.assertEqual(st.aside, [])
        st.broken = None
        self.assertIs(d.present(dev["id"]), True)
        d._closed = {"kept": "", "time": ""}                                           # damaged and not written anew
        for act in (lambda: d.set_passkey_only(True), lambda: d.add("y", SoftKey().cred, 1, 2, b"v" * 16, RP, 0)):
            self.assertRaises(D.NotWritable, act)
        self.assertFalse(d.set_changes(dev["id"], True)); self.assertIsNone(d.remove(dev["id"]))       # (none there to change)
        d.used(dev["id"], 5)                                                           # (nothing to note it in: no error)
        self.assertIs(d.present(dev["id"]), False)


class TailscaleCheck(unittest.TestCase):
    """Tailnet Lock and "tailscale serve"/Funnel, read from Tailscale (tls_cert.ask, exposure): only two fixed questions."""

    def test_what_is_found(self):
        import tls_cert as T
        given = {}
        orig = T.ask
        T.ask = lambda what: copy.deepcopy(given.get(what))
        web = lambda target: {"TCP": {"443": {"HTTPS": True}}, "Web": {"mac.example.ts.net:443": {"Handlers": {"/": {"Proxy": target}}}}}
        try:
            for lock, serve, want in (
                    ({"Enabled": True}, {}, (True, "none")),
                    ({"Enabled": False}, web("http://127.0.0.1:8765"), (False, "serve")),
                    ({"Enabled": False}, dict(web("http://localhost:8765/"), AllowFunnel={"mac.example.ts.net:443": True}), (False, "funnel")),
                    ({}, dict(web("http://127.0.0.1:8765"), AllowFunnel={"mac.example.ts.net:443": False}), (None, "serve")),
                    (None, {"TCP": {"8765": {"TCPForward": "127.0.0.1:8765"}}}, (None, "serve")),
                    ({"Enabled": "yes"}, {"Services": {"svc:x": web("8765")}}, (None, "serve")),
                    ({"Enabled": True}, web("http://127.0.0.1:3000"), (True, "none")),
                    ({"Enabled": True}, web("http://127.0.0.1"), (True, "none")),
                    ({"Enabled": True}, None, (True, "unknown")),
                    # only what is this Mac counts: another device in the network with the same port is not Kontor
                    ({"Enabled": True}, web("http://192.168.1.10:8765"), (True, "none")),
                    ({"Enabled": True}, web("http://nas.local:8765"), (True, "none")),
                    ({"Enabled": True}, web("http://100.64.1.9:8765"), (True, "none")),
                    ({"Enabled": True}, web("http://100.64.1.2:8765"), (True, "serve")),          # this Mac's own address (given)
                    ({"Enabled": True}, web("http://Kontor-Mac.tail0000.ts.net.:8765"), (True, "serve")),
                    ({"Enabled": True}, web("https+insecure://[::1]:8765"), (True, "serve")),
                    ({"Enabled": True}, web("http://127.0.0.2:8765/x"), (True, "serve")),
                    ({"Enabled": True}, web("http://[::ffff:7f00:1]:8765"), (True, "serve")),            # 127.0.0.1 written in IPv6
                    ({"Enabled": True}, web("http://[0:0:0:0:0:ffff:127.0.0.1]:8765"), (True, "serve")),
                    ({"Enabled": True}, web("http://[::]:8765"), (True, "serve")),
                    ({"Enabled": True}, {"TCP": {"8765": {"TCPForward": "0.0.0.0:8765"}}}, (True, "serve")),
                    ({"Enabled": True}, {"TCP": {"8765": {"TCPForward": "kontor.localhost:8765"}}}, (True, "serve")),
                    ({"Enabled": True}, T.OFF, (None, "off"))):                                # Tailscale does not run: nothing passed on
                given = {"lock": lock, "serve": serve}
                got = T.exposure(8765, ("100.64.1.2", "kontor-mac.tail0000.ts.net", ""))
                self.assertEqual((got["lock"], got["serve"]), want, (lock, serve))
        finally:
            T.ask = orig

    def test_off_only_when_tailscale_does_not_run(self):
        """"off" (nothing can pass anything on) only when neither Tailscale's app nor its program answers because it does not
        run -- an answer refused, a program that hangs or does not start in the background is no answer (the last state holds)."""
        import subprocess
        import tls_cert as T
        orig = (T.localapi, T.find_tailscale, T.run)
        no_app = lambda path, timeout=15: (_ for _ in ()).throw(RuntimeError("Tailscale local interface not found"))
        app_fails = lambda path, timeout=15: (_ for _ in ()).throw(RuntimeError("Tailscale 500: busy"))
        cli = lambda code, out: (lambda binary, args, timeout: subprocess.CompletedProcess(args, code, "", out))
        hang = lambda binary, args, timeout: (_ for _ in ()).throw(subprocess.TimeoutExpired(args, timeout))
        try:
            for api, binary, run, want in (
                    (no_app, None, None, T.OFF),                                               # neither app nor program on this Mac
                    (app_fails, None, None, None),                                             # its app runs, but answers nothing
                    (no_app, "/usr/local/bin/tailscale", cli(1, "failed to connect to local tailscaled; it doesn't appear to be running (sudo systemctl start tailscaled ?)"), T.OFF),
                    (no_app, "/usr/local/bin/tailscale", cli(1, "Failed to connect to local Tailscale daemon for /localapi/v0/serve-config; not running? Error: dial unix: no such file"), T.OFF),
                    (no_app, "/usr/local/bin/tailscale", cli(1, "Failed to connect to local Tailscale daemon: permission denied"), None),
                    (no_app, "/Applications/Tailscale.app/Contents/MacOS/Tailscale", cli(1, "The Tailscale GUI failed to start"), None),
                    (no_app, "/usr/local/bin/tailscale", hang, None),
                    (no_app, "/usr/local/bin/tailscale", cli(0, ""), {}),                       # runs, serves nothing
                    (no_app, "/usr/local/bin/tailscale", lambda binary, args, timeout: subprocess.CompletedProcess(args, 0, "null\n", ""), {}),     # ... as it says it
                    (lambda path, timeout=15: b"null", None, None, {})):                        # its app: nothing served (or signed out)
                T.localapi, T.find_tailscale = api, (lambda b=binary: b)
                if run:
                    T.run = run
                with self.subTest(binary=binary, want=want):
                    self.assertEqual(T.ask("serve"), want)
        finally:
            T.localapi, T.find_tailscale, T.run = orig

    def test_only_the_fixed_questions(self):
        import subprocess
        import tls_cert as T
        calls = []
        orig = (T.localapi, T.find_tailscale, T.run)
        T.localapi = lambda path, timeout=15: (_ for _ in ()).throw(RuntimeError("no app"))
        T.find_tailscale = lambda: "/usr/local/bin/tailscale"
        T.run = lambda binary, args, timeout: calls.append(list(args)) or subprocess.CompletedProcess(args, 0, '{"Enabled": false}', "")
        try:
            self.assertIsNone(T.ask("status")); self.assertIsNone(T.ask("serve --bg 8765"))
            self.assertEqual(T.ask("lock"), {"Enabled": False})
            self.assertEqual(T.ask("serve"), {"Enabled": False})
            self.assertEqual(calls, [["lock", "status", "--json"], ["serve", "status", "--json"]])
        finally:
            T.localapi, T.find_tailscale, T.run = orig


class PageLists(unittest.TestCase):
    def test_the_page_asks_face_id_where_the_service_wants_it(self):
        """The page's lists (web/app.js) are the service's: what goes without Face ID, the ways in."""
        import re
        import service as MA
        with open(os.path.join(os.path.dirname(__file__), "..", "web", "app.js"), encoding="utf-8") as f:
            js = f.read()
        lst = lambda name: set(re.findall(r"'(/api/[^']+)'", re.search(r"const %s = \[(.*?)\];" % name, js, re.S).group(1)))
        self.assertEqual(lst("NO_CONFIRM"), set(MA.CONFIRM_FREE | MA.CONFIRM_MAYBE))
        self.assertEqual(lst("SIGN_IN"), set(MA.SIGN_IN))
        self.assertEqual(len(re.findall(r"navigator\.credentials\.", js)), 2)            # both in pkCall, nowhere else
        # "Nur mit Face ID": at the Mac it can be unticked whenever it is on -- also with no device left (a list that did not read)
        box = re.search(r'<input type="checkbox" id="fz-pkonly"[^>]*>', js).group(0)
        self.assertIn("${lokal && r && (r.devices || r.passkey_only) ? '' : 'disabled'}", box)
        self.assertIn("${r && r.passkey_only ? 'checked' : ''}", box)                  # on is shown as on, with or without a device ...
        self.assertIn("r && r.passkey_only && !r.devices ? `<div class=\"small muted\" id=\"fz-pkonly-note\">${t('pk_nur_ohne_geraet')}</div>`", js)       # ... then with what it means
        self.assertEqual(js.count("navigator.credentials"), 3)


# -- over HTTP ---

# -- over HTTP ---------------------------------------------------------------------------------------------------------------
class Client:
    def __init__(self, port):
        self.port, self.jar, self.csrf = port, CookieJar(), None
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def call(self, path, body=None, method=None, headers=None, raw=False):
        data = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=data, method=method or ("POST" if data is not None else "GET"))
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if self.csrf:
            req.add_header("X-CSRF-Token", self.csrf)
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with self.opener.open(req) as r:
                return r.status, json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode() or "{}")


class OverHttp(unittest.TestCase):
    """The service with an iPhone simulated: Kontor's address in the Tailscale network with its certificate (made up), requests
    from it arrive from another address over https (both patched -- the checks behind are the real ones)."""

    def setUp(self):
        import service as MA
        import fixtures as F
        import test_e2e as E
        self.MA = MA
        self.dir = tempfile.mkdtemp(prefix="kontor-pk-")
        store = F.new_store(self.dir)
        cfg = E.config_for_test(os.path.join(self.dir, "Belege"))
        cfg["ui"] = dict(cfg.get("ui") or {}, bind="100.64.1.2", tls_cert="/tmp/tls/%s.crt" % RP, tls_key="/tmp/tls/%s.key" % RP, port=PORT)
        store.save("config.json", cfg)
        store.save("state.json", dict(E.ALL_NEW))
        E.reset_mock()
        E.patch_today()
        self.app = MA.App(store, self.dir, bridge_factory=E.MockBridge)
        self.app.tailscale = lambda fresh=False: {"found": False}
        import tls_cert
        self.T, self.orig_exposure = tls_cert, tls_cert.exposure                       # Tailscale's answer, as the test sets it
        self.answer = {"serve": "none", "lock": None}
        tls_cert.exposure = lambda port, own=(): dict(self.answer, port=port)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), MA.make_handler(self.app))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.remote = [False]
        self.orig = (MA.auth.is_loopback, MA.tls_connection)
        MA.auth.is_loopback = lambda addr: not self.remote[0] and addr in ("127.0.0.1", "::1", "localhost")
        MA.tls_connection = lambda conn: self.remote[0]
        self.mac = Client(self.srv.server_address[1])
        code, r = self.mac.call("/api/setup", {"password": "sehr-geheimes-passwort"})
        self.assertEqual(code, 200)
        self.mac.csrf = r["csrf"]

    def tearDown(self):
        self.MA.auth.is_loopback, self.MA.tls_connection = self.orig
        self.T.exposure = self.orig_exposure
        self.srv.shutdown(); self.srv.server_close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def at_mac(self, path, body=None):
        self.remote[0] = False
        return self.mac.call(path, body)

    def phone(self):
        return Client(self.srv.server_address[1])

    def on_phone(self, client, path, body=None, **kw):
        self.remote[0] = True
        return client.call(path, body, **kw)

    def link(self, changes=True):
        code, r = self.at_mac("/api/devices/pair", {"action": "new", "changes": changes})
        self.assertEqual(code, 200, r)
        return r["url"].split("#pair=")[1]

    def pair(self, client=None, key=None, changes=True, password="sehr-geheimes-passwort", name="Testgerät"):
        client, key = client or self.phone(), key or SoftKey()
        token = self.link(changes)
        code, opt = self.on_phone(client, "/api/pair/begin", {"token": token, "name": name, "password": password})
        self.assertEqual(code, 200, opt)
        self.assertEqual((opt["rp"]["id"], opt["user"]["name"]), (RP, name))
        cdj, att = key.create(W.b64u_decode(opt["challenge"]))
        code, r = self.on_phone(client, "/api/pair/finish", {"token": token, "id": W.b64u(key.cred), "client_data": W.b64u(cdj), "attestation": W.b64u(att)})
        self.assertEqual(code, 200, r)
        client.csrf = r["csrf"]
        return client, key

    def confirmed(self, client, key, path, body, method="POST"):
        """A change from the iPhone: the challenge for exactly this request, Face ID (the software key), the request."""
        raw = json.dumps(body).encode()
        code, c = self.on_phone(client, "/api/confirm", {"method": method, "path": path, "body": hashlib.sha256(raw).hexdigest()})
        self.assertEqual(code, 200, c)
        self.assertEqual(c["credential"], W.b64u(key.cred))
        cdj, ad, sig = key.get(W.b64u_decode(c["challenge"]))
        hdr = ".".join(W.b64u(x) for x in (key.cred, cdj, ad, sig))
        return self.on_phone(client, path, raw, method=method, headers={"X-Kontor-Confirm": hdr}), hdr, raw

    def sign_in(self, key, client=None, demo=False):
        client = client or self.phone()
        code, opt = self.on_phone(client, "/api/passkey/options", {})
        self.assertEqual(code, 200, opt)
        cdj, ad, sig = key.get(W.b64u_decode(opt["challenge"]))
        code, r = self.on_phone(client, "/api/passkey/login", dict({"id": W.b64u(key.cred), "client_data": W.b64u(cdj), "auth_data": W.b64u(ad), "signature": W.b64u(sig)},
                                                                   **({"demo": True} if demo else {})))
        client.csrf = r.get("csrf")
        return code, r, client

    def test_no_category_rule_runs_from_a_device_that_only_looks(self):
        """Your category rules write into MoneyMoney: a device signed in with the password only (no Face ID) sets them going with nothing
        it may ask for -- they wait for the next sync at the Mac."""
        import time
        import fixtures as F
        import test_e2e as T
        service, a = self.MA, self.app

        def settle():
            for _ in range(3):
                with a.rebuild_cv:
                    a.rebuild_cv.wait_for(lambda: not a.rebuild_running and not a.rebuild_pending, timeout=60)
                a.writing_done()
        self.app.do_run(True, True, full=True); settle()
        shop = [t.id for t in self.app.ledger.txs if t.name == "Baumarkt"]
        self.assertEqual(self.at_mac("/api/categories/assign", {"ids": shop[:2], "category": "Vermietung / Parkweg / Hausgeld"})[0], 200); settle()
        p = self.at_mac("/api/categories/proposals")[1]["proposals"][0]
        self.assertEqual(self.at_mac("/api/categories/rules", {"add": p["key"], "sig": p["auto"]["sig"]})[0], 200); settle()
        c = self.phone()
        code, r = self.on_phone(c, "/api/login", {"password": "sehr-geheimes-passwort"}); c.csrf = r.get("csrf")
        self.assertEqual(code, 200)
        self.assertEqual(self.on_phone(c, "/api/categories/rules", {"id": "x", "on": True})[0], 403)          # (a change from there: refused)
        new = []

        def came():
            t = F.tx("priv.giro", T.TODAY, -71.0 - len(new), "Baumarkt", "Farbe", "")
            T.MockBridge.state["txs"].append(t); new.append(t)
        free = sorted(service.CONFIRM_FREE | service.CONFIRM_MAYBE)
        self.assertIn("/api/check", free)
        for path in free:
            if path in ("/api/lock", "/api/confirm"):        # (signs out, or asks for Face ID)
                continue
            came()
            self.on_phone(c, path, {"dry_run": True} if path == "/api/run" else {})
            for _ in range(200):
                if not self.app.running:
                    break
                time.sleep(0.05)
            settle()
            self.assertEqual([t["id"] for t in new if t.get("categoryPath")], [], "POST " + path)
        for path in sorted(service.DEMO_GET):
            self.on_phone(c, path)
        settle()
        self.assertEqual([t["id"] for t in new if t.get("categoryPath")], [], "GET")
        self.assertEqual(self.at_mac("/api/run", {"dry_run": True})[0], 202)
        for _ in range(200):
            if not self.app.running:
                break
            time.sleep(0.05)
        settle()
        self.assertEqual([t["id"] for t in new if not t.get("categoryPath")], [])

    def test_adding_an_iphone(self):
        self.assertEqual(self.app.devices_changing(), 0)                              # a new Kontor: only look from elsewhere
        self.assertTrue(self.app.remote_changes())                                    # ... decided per device: no switch for all
        self.assertEqual(self.at_mac("/api/devices")[1]["devices"], [])
        token = self.link()
        self.assertEqual(self.app.devices_changing(), 0)                              # the link alone switches nothing
        st = self.at_mac("/api/devices")[1]
        self.assertTrue(st["pairing"]["active"]); self.assertIn("#pair=" + token, st["pairing"]["url"])
        self.assertTrue(st["pairing"]["url"].startswith("https://%s:%d/" % (RP, PORT)))
        p = self.phone()
        self.assertEqual(self.on_phone(p, "/api/devices")[0], 401)
        self.assertFalse(self.on_phone(p, "/api/session")[1]["passkey"])               # no device yet
        # a wrong link, a wrong password: refused and counted
        self.assertEqual(self.on_phone(p, "/api/pair/begin", {"token": token[:-2] + "xx", "name": "x", "password": "sehr-geheimes-passwort"})[0], 403)
        self.assertEqual(self.on_phone(p, "/api/pair/begin", {"token": token, "name": "x", "password": "falsch-falsch"})[0], 401)
        # not from the Mac itself
        self.remote[0] = False
        self.assertEqual(self.mac.call("/api/pair/begin", {"token": token, "name": "x", "password": "sehr-geheimes-passwort"})[0], 403)
        key = SoftKey()
        code, opt = self.on_phone(p, "/api/pair/begin", {"token": token, "name": "Testgerät", "password": "sehr-geheimes-passwort"})
        self.assertEqual(code, 200)
        ch = W.b64u_decode(opt["challenge"])
        # a passkey made for another host, or over another challenge: refused, the link stays
        for bad in (SoftKey(rp="evil.example"), SoftKey(origin="https://evil.example")):
            cdj, att = bad.create(ch)
            self.assertEqual(self.on_phone(p, "/api/pair/finish", {"token": token, "id": W.b64u(bad.cred), "client_data": W.b64u(cdj), "attestation": W.b64u(att)})[0], 400)
        code, opt = self.on_phone(p, "/api/pair/begin", {"token": token, "name": "Testgerät", "password": "sehr-geheimes-passwort"})
        cdj, att = key.create(W.b64u_decode(opt["challenge"]))
        other = self.phone()                                                           # the challenge belongs to this address and link
        self.assertEqual(self.on_phone(other, "/api/pair/finish", {"token": "y" * 43, "id": W.b64u(key.cred), "client_data": W.b64u(cdj), "attestation": W.b64u(att)})[0], 400)
        code, opt = self.on_phone(p, "/api/pair/begin", {"token": token, "name": "Testgerät", "password": "sehr-geheimes-passwort"})
        cdj, att = key.create(W.b64u_decode(opt["challenge"]))
        body = {"token": token, "id": W.b64u(key.cred), "client_data": W.b64u(cdj), "attestation": W.b64u(att)}
        code, r = self.on_phone(p, "/api/pair/finish", body)
        self.assertEqual(code, 200, r)
        self.assertEqual(self.app.devices_changing(), 1)                              # the first iPhone added, ticked at the Mac (the API's "changes")
        self.assertNotIn("remote_read_only", self.app.config["ui"])                     # nothing for all devices is set
        self.assertTrue(self.app.devices.per_device())
        self.assertEqual(self.on_phone(p, "/api/pair/finish", body)[0], 400)           # the link and its challenge: used up
        self.assertEqual(self.on_phone(self.phone(), "/api/pair/begin", {"token": token, "name": "x", "password": "sehr-geheimes-passwort"})[0], 403)
        devs = self.at_mac("/api/devices")[1]["devices"]
        self.assertEqual([(d["name"], d["current"]) for d in devs], [("Testgerät", True)])
        stored = json.dumps(self.app.devices.all())
        self.assertNotIn(str(key.d), stored); self.assertNotIn("%064x" % key.d, stored)          # (the private key never leaves the iPhone)
        self.assertNotIn("Testgerät", open(os.path.join(self.dir, "devices.json.enc"), "rb").read().decode("latin-1"))      # encrypted

    def test_each_change_confirmed_for_exactly_that_request(self):
        p, key = self.pair()
        p.csrf = p.csrf
        st = self.on_phone(p, "/api/status")[1]
        self.assertEqual((st["read_only"], st["confirm"], st["trusted"]), (False, True, True))
        body = {"area": self.area(), "row": "income/Arbeitseinkommen", "method": "fix", "amount": "1"}
        code, r = self.on_phone(p, "/api/plan", body)
        self.assertEqual((code, r.get("confirm")), (403, "needed"))                    # without Face ID: nothing
        (code, r), hdr, raw = self.confirmed(p, key, "/api/plan", body)
        self.assertEqual(code, 200, r)
        self.assertEqual(self.on_phone(p, "/api/plan", raw, headers={"X-Kontor-Confirm": hdr})[0], 403)          # the same confirmation again
        # a confirmation for one request does not carry another: other body, other path, other method
        raw2 = json.dumps(dict(body, amount="2")).encode()
        code, c = self.on_phone(p, "/api/confirm", {"method": "POST", "path": "/api/plan", "body": hashlib.sha256(raw).hexdigest()})
        cdj, ad, sig = key.get(W.b64u_decode(c["challenge"]))
        hdr = ".".join(W.b64u(x) for x in (key.cred, cdj, ad, sig))
        self.assertEqual(self.on_phone(p, "/api/plan", raw2, headers={"X-Kontor-Confirm": hdr})[0], 403)
        code, c = self.on_phone(p, "/api/confirm", {"method": "POST", "path": "/api/plan", "body": hashlib.sha256(raw).hexdigest()})
        cdj, ad, sig = key.get(W.b64u_decode(c["challenge"]))
        hdr = ".".join(W.b64u(x) for x in (key.cred, cdj, ad, sig))
        self.assertEqual(self.on_phone(p, "/api/language", raw, headers={"X-Kontor-Confirm": hdr})[0], 403)
        # ... nor another session, nor another passkey
        code, r, p2 = self.sign_in(key)
        self.assertEqual(code, 200, r)
        code, c = self.on_phone(p, "/api/confirm", {"method": "POST", "path": "/api/plan", "body": hashlib.sha256(raw).hexdigest()})
        cdj, ad, sig = key.get(W.b64u_decode(c["challenge"]))
        self.assertEqual(self.on_phone(p2, "/api/plan", raw, headers={"X-Kontor-Confirm": ".".join(W.b64u(x) for x in (key.cred, cdj, ad, sig))})[0], 403)
        stranger = SoftKey()
        code, c = self.on_phone(p, "/api/confirm", {"method": "POST", "path": "/api/plan", "body": hashlib.sha256(raw).hexdigest()})
        cdj, ad, sig = stranger.get(W.b64u_decode(c["challenge"]))
        for cred in (stranger.cred, key.cred):
            self.assertEqual(self.on_phone(p, "/api/plan", raw, headers={"X-Kontor-Confirm": ".".join(W.b64u(x) for x in (cred, cdj, ad, sig))})[0], 403)
        # without Face ID (UV), or a header that is no confirmation
        code, c = self.on_phone(p, "/api/confirm", {"method": "POST", "path": "/api/plan", "body": hashlib.sha256(raw).hexdigest()})
        cdj, ad, sig = key.get(W.b64u_decode(c["challenge"]), flags=W.UP)
        self.assertEqual(self.on_phone(p, "/api/plan", raw, headers={"X-Kontor-Confirm": ".".join(W.b64u(x) for x in (key.cred, cdj, ad, sig))})[0], 403)
        for junk in ("x", "a.b.c.d", "." * 3, "A" * 7000, "!!.##.$$.%%"):
            self.assertEqual(self.on_phone(p, "/api/plan", raw, headers={"X-Kontor-Confirm": junk})[0], 403)
        # the challenge only for changes that need one; and never for what stays at the Mac
        for bad in ({"method": "GET", "path": "/api/plan"}, {"method": "POST", "path": "/api/lock"}, {"method": "POST", "path": "/api/reset"},
                    {"method": "POST", "path": "/api/plan", "body": "x"}, {"method": "POST", "path": "https://evil.example/api/plan"}):
            self.assertEqual(self.on_phone(p, "/api/confirm", dict({"body": "0" * 64}, **bad))[0], 400, bad)
        # CSRF stays: a confirmed request without the session's token is refused
        code, c = self.on_phone(p, "/api/confirm", {"method": "POST", "path": "/api/plan", "body": hashlib.sha256(raw).hexdigest()})
        cdj, ad, sig = key.get(W.b64u_decode(c["challenge"]))
        csrf, p.csrf = p.csrf, None
        code, r = self.on_phone(p, "/api/plan", raw, headers={"X-Kontor-Confirm": ".".join(W.b64u(x) for x in (key.cred, cdj, ad, sig))})
        self.assertEqual((code, r.get("csrf")), (403, "invalid"))
        p.csrf = csrf

    def area(self):
        import fixtures as F
        return F.uid("priv")

    def test_every_change_waits_for_face_id_and_the_mac_keeps_its_own(self):
        """Every POST request of the service, from an added iPhone without a confirmation: refused before anything is done --
        unless it changes nothing (CONFIRM_FREE, CONFIRM_MAYBE as asked) or is a way in."""
        import re
        p, key = self.pair()
        with open(program.path("service.py"), encoding="utf-8") as f:
            src = f.read()
        handler = src[src.index("def make_handler("):src.index("\nBACKUP_ITER")]
        posts = set(self.MA.DEMO_POST | self.MA.DEMO_NEVER) - set(self.MA.DEMO_GET) - {"/api/offline/verifier", "/api/log", "/api/actions", "/api/remote/acl",
                                                                                         "/api/timemachine", "/api/diagnostics", "/api/update/status",
                                                                                         "/api/history/mm-status", "/api/devices"}
        posts |= {p_ for p_ in set(re.findall(r'path == "(/api/[^"]+)"', handler)) if p_ not in self.MA.DEMO_GET}
        self.assertGreater(len(posts), 70)
        self.assertTrue(self.MA.MAC_ONLY <= posts and self.MA.CONFIRM_FREE <= posts | {"/api/confirm"})
        free = set(self.MA.CONFIRM_FREE) | set(self.MA.SIGN_IN) | set(self.MA.CONFIRM_MAYBE)
        for path in sorted(posts - free):
            if path == "/api/history/mm-import":
                continue                                                                # (an upload in its own form: MAC_ONLY, below)
            code, r = self.on_phone(p, path, {})
            with self.subTest(path):
                self.assertEqual(code, 403, (path, r))
                self.assertTrue(r.get("confirm") == "needed" or r.get("mac_only"), (path, r))
        for path in sorted(self.MA.MAC_ONLY):                                           # what stays at the Mac: no challenge for it -- and also with Face ID
            self.assertEqual(self.on_phone(p, "/api/confirm", {"method": "POST", "path": path, "body": hashlib.sha256(b"{}").hexdigest()})[0], 400, path)
            code, c = self.on_phone(p, "/api/confirm", {"method": "POST", "path": "/api/language", "body": hashlib.sha256(b"{}").hexdigest()})
            cdj, ad, sig = key.get(W.b64u_decode(c["challenge"]))
            code, r = self.on_phone(p, path, b"{}", headers={"X-Kontor-Confirm": ".".join(W.b64u(x) for x in (key.cred, cdj, ad, sig))})
            with self.subTest(path):
                self.assertEqual((code, r.get("mac_only")), (403, True), path)
        # what changes nothing goes without Face ID; a sync is a test run, a booking only with Face ID
        self.assertEqual(self.on_phone(p, "/api/rules/preview", {"config": self.app.config})[0], 200)
        self.assertEqual(self.on_phone(p, "/api/run", {"dry_run": False, "approval": {}})[1].get("confirm"), "needed")
        runs = []
        self.app.do_run = lambda dry, force, **kw: runs.append(dry)
        self.assertEqual(self.on_phone(p, "/api/run", {})[0], 202)
        self.assertEqual(self.confirmed(p, key, "/api/run", {"dry_run": False})[0][0], 403)          # booking from an iPhone: only what was approved
        self.assertEqual(self.confirmed(p, key, "/api/run", {"dry_run": False, "approval": {}})[0][0], 202)
        self.assertEqual(runs, [True, False])
        # a file on the Mac linked to a selection of transactions: only at the Mac, also with Face ID (before any transaction is looked up)
        (code, r), _h, _b = self.confirmed(p, key, "/api/receipts/link", {"tx_ids": [1, 2], "path": "/tmp/Rechnung.pdf", "external": True})
        self.assertEqual((code, r.get("error")), (403, self.MA.tr("s_nur_von_diesem_mac_aus")))
        # settings: the iPhone saves what it may -- who gets in, the receipts folder and where updates come from stay
        cfg = copy.deepcopy(self.app.config)
        cfg["ui"]["remote_read_only"] = True; cfg["ui"]["lock_minutes"] = 999; cfg["ui"]["lock_awake"] = False
        cfg.setdefault("schedule", {})["interval_minutes"] = 47
        (code, r), _h, _b = self.confirmed(p, key, "/api/config", {"config": cfg}, method="PUT")
        self.assertEqual(code, 200, r)
        self.assertEqual(self.app.config["schedule"]["interval_minutes"], 47)
        self.assertIsNone(self.app.config["ui"].get("remote_read_only")); self.assertNotEqual(self.app.config["ui"].get("lock_minutes"), 999)      # (the old switch: never set from there)
        self.assertNotIn("lock_awake", self.app.config["ui"])                         # (an old setting: never taken, from nowhere)
        self.assertTrue(self.app.remote_changes())
        for change in ({"receipts": dict(cfg.get("receipts") or {}, folder="/")}, {"updates": {"repo": "someone/else"}},
                       {"ui": dict(cfg["ui"], port=9999)}):
            c2 = dict(copy.deepcopy(self.app.config), **change)
            self.assertEqual(self.confirmed(p, key, "/api/config", {"config": c2}, method="PUT")[0][0], 403, change)

    def test_sign_in_with_face_id_and_removing_the_device(self):
        p, key = self.pair()
        s = self.on_phone(self.phone(), "/api/session")[1]
        self.assertEqual((s["passkey"], s["passkey_only"]), (True, True))
        # the password from elsewhere: no longer, once a device is added (it can be switched back on at the Mac)
        code, r = self.on_phone(self.phone(), "/api/login", {"password": "sehr-geheimes-passwort"})
        self.assertEqual((code, r.get("passkey_only")), (403, True))
        code, r, p2 = self.sign_in(key)
        self.assertEqual(code, 200, r)
        self.assertEqual(self.on_phone(p2, "/api/status")[0], 200)
        # replayed, another challenge, a key nobody added, Face ID left out
        code, opt = self.on_phone(self.phone(), "/api/passkey/options", {})
        cdj, ad, sig = key.get(W.b64u_decode(opt["challenge"]))
        login = {"id": W.b64u(key.cred), "client_data": W.b64u(cdj), "auth_data": W.b64u(ad), "signature": W.b64u(sig)}
        self.assertEqual(self.on_phone(self.phone(), "/api/passkey/login", login)[0], 200)
        self.assertEqual(self.on_phone(self.phone(), "/api/passkey/login", login)[0], 401)
        code, opt = self.on_phone(self.phone(), "/api/passkey/options", {})
        stranger = SoftKey()
        cdj, ad, sig = stranger.get(W.b64u_decode(opt["challenge"]))
        self.assertEqual(self.on_phone(self.phone(), "/api/passkey/login", {"id": W.b64u(stranger.cred), "client_data": W.b64u(cdj), "auth_data": W.b64u(ad), "signature": W.b64u(sig)})[0], 401)
        code, opt = self.on_phone(self.phone(), "/api/passkey/options", {})
        cdj, ad, sig = key.get(W.b64u_decode(opt["challenge"]), flags=W.UP)
        self.assertEqual(self.on_phone(self.phone(), "/api/passkey/login", {"id": W.b64u(key.cred), "client_data": W.b64u(cdj), "auth_data": W.b64u(ad), "signature": W.b64u(sig)})[0], 401)
        self.app.sessions.clear_fails("127.0.0.1")
        # switched off at the Mac: the password signs in again (only looking: no device, no Face ID)
        self.assertEqual(self.at_mac("/api/remote", {"action": "settings", "passkey_only": False})[0], 200)
        pw = self.phone()
        code, r = self.on_phone(pw, "/api/login", {"password": "sehr-geheimes-passwort"})
        self.assertEqual(code, 200); pw.csrf = r["csrf"]
        st = self.on_phone(pw, "/api/status")[1]
        self.assertEqual((st["read_only"], st["read_only_why"]), (True, "password"))
        self.assertEqual(self.on_phone(pw, "/api/confirm", {"method": "POST", "path": "/api/plan", "body": "0" * 64})[0], 403)
        # removed at the Mac: its sessions end at once, its passkey works no more
        did = self.at_mac("/api/devices")[1]["devices"][0]["id"]
        code, r = self.at_mac("/api/devices/remove", {"id": did})
        self.assertEqual((code, r["ok"]), (200, True)); self.assertGreaterEqual(r["ended"], 2)
        self.assertEqual(self.on_phone(p, "/api/status")[0], 401); self.assertEqual(self.on_phone(p2, "/api/status")[0], 401)
        self.assertEqual(self.on_phone(self.phone(), "/api/passkey/options", {})[0], 409)          # no device left
        self.pair(key=SoftKey())
        code, opt = self.on_phone(self.phone(), "/api/passkey/options", {})
        cdj, ad, sig = key.get(W.b64u_decode(opt["challenge"]))
        self.assertEqual(self.on_phone(self.phone(), "/api/passkey/login", {"id": W.b64u(key.cred), "client_data": W.b64u(cdj), "auth_data": W.b64u(ad), "signature": W.b64u(sig)})[0], 401)

    def test_after_a_restart_the_password_once_then_face_id(self):
        p, key = self.pair()
        self.app.sessions.drop_all(); self.app.store.close()                          # as after a restart: the data locked
        code, r = self.on_phone(self.phone(), "/api/passkey/options", {})
        self.assertEqual((code, r.get("need_password")), (409, True))
        s = self.on_phone(self.phone(), "/api/session")[1]
        self.assertFalse(s["passkey"]); self.assertTrue(s["waiting"])
        c = self.phone()
        code, r = self.on_phone(c, "/api/login", {"password": "sehr-geheimes-passwort"})
        self.assertEqual((code, r.get("passkey_needed"), r.get("csrf")), (200, True, None))     # the data open -- no session from the password alone
        self.assertTrue(self.app.store.is_open)
        self.assertEqual(self.on_phone(c, "/api/status")[0], 401)
        code, r, c = self.sign_in(key, client=c)
        self.assertEqual(code, 200)
        self.assertEqual(self.on_phone(c, "/api/status")[1]["confirm"], True)

    def test_only_look_and_the_demo(self):
        p, key = self.pair(changes=False)
        self.assertEqual(self.app.devices_changing(), 0)                              # added without the tick: it only looks
        st = self.on_phone(p, "/api/status")[1]
        self.assertEqual((st["read_only"], st["read_only_why"]), (True, "device"))
        self.assertEqual(self.on_phone(p, "/api/confirm", {"method": "POST", "path": "/api/plan", "body": "0" * 64})[0], 403)
        self.assertEqual(self.on_phone(p, "/api/plan", {"area": self.area()})[1].get("read_only"), True)
        # the demo from the iPhone with Face ID: a session of the demo that follows this iPhone (it only looks), never its devices
        code, r, d = self.sign_in(key, demo=True)
        self.assertEqual((code, r.get("demo")), (200, True))
        demo = self.app.demo_box.current()[0]
        try:
            self.assertIsNone(demo.devices)
            self.assertTrue(all(not s.get("device") and s.get("opened_by") for s in demo.sessions._s.values()))
            for path in ("/api/devices", "/api/confirm", "/api/passkey/options", "/api/devices/pair"):
                self.assertEqual(self.on_phone(d, path, {} if path != "/api/devices" else None)[0], 403, path)
        finally:
            self.app.demo_box.end()

    def test_failed_attempts_count_like_wrong_passwords(self):
        p, key = self.pair()
        for _ in range(5):                                                             # a guessed link, a passkey nobody added
            self.on_phone(self.phone(), "/api/pair/begin", {"token": secrets.token_urlsafe(32), "name": "x", "password": "sehr-geheimes-passwort"})
        for path in ("/api/passkey/options", "/api/pair/begin", "/api/login"):
            self.assertEqual(self.on_phone(self.phone(), path, {"token": "x" * 43, "password": "sehr-geheimes-passwort"})[0], 429, path)
        self.app.sessions.clear_fails("127.0.0.1")
        code, opt = self.on_phone(self.phone(), "/api/passkey/options", {})
        self.assertEqual(code, 200)
        stranger = SoftKey()
        for _ in range(5):
            cdj, ad, sig = stranger.get(W.b64u_decode(opt["challenge"]))
            self.on_phone(self.phone(), "/api/passkey/login", {"id": W.b64u(stranger.cred), "client_data": W.b64u(cdj), "auth_data": W.b64u(ad), "signature": W.b64u(sig)})
        self.assertEqual(self.on_phone(self.phone(), "/api/passkey/options", {})[0], 429)

    def test_requests_passed_on_by_a_proxy_are_never_answered(self):
        """"tailscale serve" and Funnel pass the Host on and add their own headers: such a request is refused, whatever it asks."""
        for hdr in ({"X-Forwarded-For": "203.0.113.7"}, {"X-Forwarded-Host": "kontor.example"}, {"X-Forwarded-Proto": "https"},
                    {"Forwarded": "for=203.0.113.7"}, {"X-Real-IP": "203.0.113.7"}, {"Tailscale-Funnel-Request": "?1"},
                    {"Tailscale-User-Login": "x@example.com"}, {"x-forwarded-for": "203.0.113.7"}):
            for path, body in (("/api/login", {"password": "sehr-geheimes-passwort"}), ("/api/touchid", {}), ("/api/session", None), ("/api/status", None),
                               ("/", None), ("/api/remote", {"action": "disable"})):
                self.remote[0] = False
                code, r = self.mac.call(path, body, headers=hdr) if path != "/" else (self._raw_get("/", hdr), {})
                with self.subTest(path=path, hdr=hdr):
                    self.assertEqual(code, 403, (path, hdr, r))
        self.assertEqual(self.mac.call("/api/status")[0], 200)                         # without them: as ever
        # a header line Python stops at (space before the colon): what follows would go unseen -- refused as well
        import socket
        for extra in (["X-Forwarded-For : 203.0.113.7"], ["X-Kontor-Background : 1", "X-Forwarded-For: 203.0.113.7"]):
            for line in ("GET / HTTP/1.1", "GET /api/session HTTP/1.1"):
                with socket.create_connection(("127.0.0.1", self.srv.server_address[1])) as c:
                    c.sendall(("\r\n".join([line, "Host: 127.0.0.1:%d" % self.srv.server_address[1]] + extra) + "\r\n\r\n").encode("latin-1"))
                    first = c.recv(64).split(b"\r\n")[0]
                with self.subTest(extra=extra, line=line):
                    self.assertIn(b" 403 ", first + b" ")

    def _raw_get(self, path, headers):
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.srv.server_address[1], path), headers=headers)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_while_serve_passes_kontor_on_nothing_signs_in_from_this_mac(self):
        """A plain TCP forward carries no headers: while Tailscale passes Kontor's port on, a request from this Mac's address
        may come from anywhere -- no sign-in, no Touch ID, no first password, nothing that stays at the Mac; unknown blocks nothing."""
        import time as _t
        p, key = self.pair()
        for state, blocked in (("serve", True), ("funnel", True), ("unknown", False), ("none", False)):
            self.app.__dict__["_exposure"] = {"serve": state, "lock": None, "at": _t.time()}
            fresh = Client(self.srv.server_address[1])
            self.remote[0] = False
            code, r = fresh.call("/api/login", {"password": "sehr-geheimes-passwort"})
            with self.subTest(state):
                self.assertEqual(code == 403 and r.get("exposed") is True, blocked, (state, code, r))
                self.assertEqual(fresh.call("/api/session")[1]["exposed"], blocked)
                self.assertEqual(self.mac.call("/api/touchid", {})[1].get("exposed") is True, blocked)
                code, r = self.mac.call("/api/remote", {"action": "settings", "offline_copy": True})
                self.assertEqual(code == 403, blocked, r)                              # a session from before: what stays at the Mac, not now
                self.assertEqual(self.mac.call("/api/devices")[0] == 403, blocked)
                self.assertEqual(self.mac.call("/api/status")[1]["exposed"], blocked)
                self.assertEqual(self.on_phone(p, "/api/status")[0], 200)                # the iPhone (its own address) as before
        self.app.__dict__["_exposure"] = {"serve": "unknown", "lock": None, "at": _t.time()}

    def _no_look(self):
        """A service just started: Tailscale not looked at yet, its first look on its way (the test gives its answers)."""
        self.app.__dict__.pop("_exposure", None)
        self.app.__dict__["_exposure_running"] = True
        self.app.__dict__["_exposure_start"] = _t.time()

    def test_a_silent_tailscale_never_holds_the_sign_in_long(self):
        """Tailscale answers nothing (each look runs into its timeouts): EXPOSURE_FIRST seconds after the start it counts as
        "unknown" -- the sign-in at the Mac goes, whatever the looks still running; an answer later replaces it."""
        self.MA.EXPOSURE_WAIT, wait = 0.05, self.MA.EXPOSURE_WAIT
        try:
            self._no_look()
            fresh = Client(self.srv.server_address[1])
            self.remote[0] = False
            self.assertEqual(fresh.call("/api/login", {"password": "sehr-geheimes-passwort"})[0], 200)        # just started: goes after a moment
            self.app.__dict__["_exposure_start"] = _t.time() - self.MA.EXPOSURE_FIRST - 1
            self.remote[0] = False
            self.assertEqual(fresh.call("/api/login", {"password": "sehr-geheimes-passwort"})[0], 200)
            self.assertEqual(self.app.exposure()["serve"], "unknown")
            self.app._exposure_set({"serve": "funnel", "lock": None}, running=False)       # an answer at last: it counts
            self.assertEqual(self.app.exposure()["serve"], "funnel")
        finally:
            self.MA.EXPOSURE_WAIT = wait
            self.app.__dict__["_exposure"] = {"serve": "unknown", "lock": None, "at": _t.time()}

    def test_the_wait_for_tailscale_counts_from_the_start(self):
        """The first look began with the service: a sign-in (and the look at the session) waits for it at most until
        EXPOSURE_WAIT after the start, not EXPOSURE_WAIT from each request -- a page coming back after an update finds the
        sign-in and Touch ID at once (user, 2026-11-24); right after the start it still waits for the look."""
        self.MA.EXPOSURE_WAIT, wait = 0.4, self.MA.EXPOSURE_WAIT
        try:
            self._no_look()
            self.app.__dict__["_exposure_start"] = _t.time() - 1.0          # started a while ago, Tailscale still silent
            t0 = _t.time()
            self.assertIsNone(self.app.exposure_block(self.MA.EXPOSURE_WAIT))
            self.assertLess(_t.time() - t0, 0.2)
            t0 = _t.time()
            self.assertFalse(Client(self.srv.server_address[1]).call("/api/session")[1]["exposed"])
            self.assertLess(_t.time() - t0, 0.3)
            self.app.__dict__["_exposure_start"] = _t.time()                 # just started: it waits for the first look
            t0 = _t.time()
            self.assertIsNone(self.app.exposure_block(self.MA.EXPOSURE_WAIT))
            self.assertGreaterEqual(_t.time() - t0, 0.3)
            self.app.__dict__["_exposure_start"] = _t.time() - 1.0          # a look that knows: it counts at once, waited or not
            self.app._exposure_set({"serve": "funnel", "lock": None}, running=True)
            self.assertEqual(self.app.exposure_block(self.MA.EXPOSURE_WAIT), "exposed")
        finally:
            self.MA.EXPOSURE_WAIT = wait
            self.app.__dict__["_exposure_running"] = False
            self.app.__dict__["_exposure"] = {"serve": "unknown", "lock": None, "at": _t.time()}

    def test_a_sign_in_never_waits_long_for_tailscale(self):
        """Right after a start Kontor does not know yet whether "tailscale serve" passes its port on: a sign-in from this Mac's
        address waits a moment (EXPOSURE_WAIT) for the first look and then goes -- Kontor works without Tailscale (user,
        2026-11-23); what stays at the Mac goes as well; a look that finds the port passed on refuses it and ends the sessions."""
        p, key = self.pair()
        self.MA.EXPOSURE_WAIT, wait = 0.05, self.MA.EXPOSURE_WAIT
        try:
            self._no_look()
            fresh = Client(self.srv.server_address[1])
            self.remote[0] = False
            code, r = fresh.call("/api/login", {"password": "sehr-geheimes-passwort"})
            self.assertEqual(code, 200, r)
            self.assertFalse(fresh.call("/api/session")[1].get("checking"))
            self.assertEqual(self.on_phone(p, "/api/status")[0], 200)                  # the iPhone (its own address) as before
            self.app._exposure_set({"serve": "serve", "lock": None})                   # found passed on: the session at the Mac ends
            self.assertEqual(fresh.call("/api/status")[0], 401)
            self.remote[0] = False
            self.assertEqual(Client(self.srv.server_address[1]).call("/api/login", {"password": "sehr-geheimes-passwort"})[0], 403)
            for answer in ({"serve": "off", "lock": None}, {"serve": "none", "lock": True}):     # Tailscale does not run / passes nothing on
                self._no_look()
                self.app._exposure_set(answer)
                self.remote[0] = False
                self.assertEqual(Client(self.srv.server_address[1]).call("/api/login", {"password": "sehr-geheimes-passwort"})[0], 200, answer)
        finally:
            self.MA.EXPOSURE_WAIT = wait
            self.app.__dict__["_exposure_running"] = False
        # the first look after a start comes while the sign-in waits for it: it goes through
        self.app.__dict__.pop("_exposure", None)
        self.answer = {"serve": "none", "lock": None}
        self.remote[0] = False
        code, r = Client(self.srv.server_address[1]).call("/api/login", {"password": "sehr-geheimes-passwort"})
        self.assertEqual(code, 200, r)
        self.assertEqual(self.app.exposure()["serve"], "none")

    def test_looked_at_often_in_the_first_minutes(self):
        """Tailscale may come up after Kontor (both start at sign-in to the Mac): in the first minutes after the start Kontor
        looks again every few seconds even after an answer "nothing passed on" -- later once a minute."""
        import time
        started = []
        keep = self.app._exposure_run
        self.app._exposure_run = lambda: started.append(1) or self.app.__dict__.__setitem__("_exposure_running", False)
        try:
            self.app.__dict__["_exposure_running"] = False
            self.app.__dict__["_exposure"] = {"serve": "none", "lock": None, "at": time.time() - self.MA.EXPOSURE_RETRY - 1, "failed": 0}
            self.app.__dict__["_exposure_start"] = time.time()                           # young: looked at again
            self.app.exposure_tick()
            t0 = time.time()
            while not started and time.time() - t0 < 5:                                  # (the look runs in a thread of its own)
                time.sleep(0.02)
            self.assertEqual(started, [1]); started.clear()
            self.app.__dict__["_exposure_start"] = time.time() - self.MA.EXPOSURE_YOUNG - 1  # later: not yet
            self.app.__dict__["_exposure"]["at"] = time.time() - self.MA.EXPOSURE_RETRY - 1
            self.app.exposure_tick()
            self.assertEqual(started, [])
        finally:
            self.app._exposure_run = keep
            self.app.__dict__["_exposure_running"] = False

    def test_a_look_without_an_answer_keeps_what_was_known(self):
        self.app.__dict__["_exposure_running"] = True                                  # (no look of its own meanwhile)
        try:
            self.app._exposure_set({"serve": "serve", "lock": False})
            for failed in (None, {"serve": "unknown", "lock": None}, {"serve": "pending"}):
                self.app._exposure_set(failed)
                self.assertEqual((self.app.exposure()["serve"], self.app.exposure()["lock"]), ("serve", False), failed)
                self.remote[0] = False
                code, r = Client(self.srv.server_address[1]).call("/api/login", {"password": "sehr-geheimes-passwort"})
                self.assertEqual((code, r.get("exposed")), (403, True), failed)
            self.app._exposure_set({"serve": "none", "lock": True})                    # an answer: off now
            self.app._exposure_set(None)
            self.assertEqual(self.app.exposure()["serve"], "none")
            self.remote[0] = False
            self.assertEqual(Client(self.srv.server_address[1]).call("/api/login", {"password": "sehr-geheimes-passwort"})[0], 200)
        finally:
            self.app.__dict__["_exposure_running"] = False

    def test_it_is_looked_at_again_right_before_a_session_at_the_mac(self):
        """Found passed on while a sign-in is on its way (a Touch ID window open for minutes, the password being checked): no
        session comes of it."""
        self.app.__dict__["_exposure_running"] = True
        orig = (self.MA.auth.touchid_available, self.app.sign_in)
        try:
            self.app._exposure_set({"serve": "none", "lock": None})
            self.MA.auth.touchid_available = lambda: True
            self.app.touchid_on = lambda: True
            self.app.sign_in_touchid = lambda demo, rid: self.app._exposure_set({"serve": "serve", "lock": None}) is not None
            n = len(self.app.sessions._s)
            self.remote[0] = False
            code, r = Client(self.srv.server_address[1]).call("/api/touchid", {})
            self.assertEqual((code, r.get("exposed")), (403, True), r)
            self.app._exposure_set({"serve": "none", "lock": None})
            n = len(self.app.sessions._s)
            self.app.sign_in = lambda pw, _f=orig[1]: (self.app._exposure_set({"serve": "funnel", "lock": None}), _f(pw))[1]
            code, r = Client(self.srv.server_address[1]).call("/api/login", {"password": "sehr-geheimes-passwort"})
            self.assertEqual((code, r.get("exposed")), (403, True), r)
            self.assertEqual(len(self.app.sessions._s), 0)                             # (and the session from before: ended)
            self.assertLessEqual(len(self.app.sessions._s), n)
        finally:
            self.MA.auth.touchid_available, self.app.sign_in = orig
            for k in ("touchid_on", "sign_in_touchid"):
                self.app.__dict__.pop(k, None)
            self.app.__dict__["_exposure_running"] = False

    def test_found_passed_on_ends_every_session_at_the_mac(self):
        """Sessions signed in at this Mac's own address before it was found may have come from elsewhere: they end (also the
        demo's); the iPhone's go on. Off again: signing in at the Mac works as before."""
        self.app.__dict__["_exposure_running"] = True
        p, key = self.pair()
        code, r, d = self.sign_in(key, demo=True)                                      # the demo: from the iPhone ...
        self.assertEqual(code, 200)
        try:
            md = Client(self.srv.server_address[1])                                    # ... and at the Mac
            self.remote[0] = False
            code, r = md.call("/api/login", {"password": "sehr-geheimes-passwort", "demo": True})
            self.assertEqual((code, r.get("demo")), (200, True), r)
            md.csrf = r["csrf"]
            self.assertEqual(self.mac.call("/api/status")[0], 200)
            self.app._exposure_set({"serve": "serve", "lock": None})
            self.remote[0] = False
            self.assertEqual(self.mac.call("/api/status")[0], 401)
            self.assertEqual(md.call("/api/status")[0], 401)
            self.assertEqual(self.on_phone(p, "/api/status")[0], 200)
            self.assertEqual(self.on_phone(d, "/api/status")[0], 200)
            self.app._exposure_set({"serve": "none", "lock": None})
            self.remote[0] = False
            code, r = self.mac.call("/api/login", {"password": "sehr-geheimes-passwort"})
            self.assertEqual(code, 200)
        finally:
            self.app.demo_box.end()
            self.app.__dict__["_exposure_running"] = False

    def test_the_demo_follows_the_iphone_that_opened_it(self):
        """In the demo (its assistant uses the real model and the real Tavily key): a session opened with an iPhone's passkey
        follows that iPhone -- "Änderungen vom iPhone", its tick, Face ID for each change (also a yes on the assistant's card);
        one opened with the password only looks."""
        p, key = self.pair()                                                           # may change (the first, ticked)
        p2, key2 = self.pair(changes=False, name="Nur ansehen")
        self.at_mac("/api/remote", {"action": "settings", "passkey_only": False})
        code, r, d = self.sign_in(key, demo=True)
        self.assertEqual(code, 200)
        try:
            code, r, d2 = self.sign_in(key2, demo=True)
            self.assertEqual(code, 200)
            dp = self.phone()
            code, r = self.on_phone(dp, "/api/login", {"password": "sehr-geheimes-passwort", "demo": True})
            self.assertEqual((code, r.get("demo")), (200, True), r)
            dp.csrf = r["csrf"]
            card = {"job": "x", "id": "y", "ok": True}
            for client, why in ((d2, "device"), (dp, "password")):
                st = self.on_phone(client, "/api/status")[1]
                self.assertEqual((st["read_only"], st["read_only_why"], st["confirm"]), (True, why, False))
                self.assertEqual(self.on_phone(client, "/api/assistant/confirm", card)[1].get("read_only"), True, why)
                self.assertEqual(self.on_phone(client, "/api/confirm", {"method": "POST", "path": "/api/plan", "body": "0" * 64})[0], 403, why)
            st = self.on_phone(d, "/api/status")[1]
            self.assertEqual((st["read_only"], st["confirm"]), (False, True))
            code, r = self.on_phone(d, "/api/assistant/confirm", card)
            self.assertEqual((code, r.get("confirm")), (403, "needed"))                 # a yes on the card: Face ID first
            (code, r), hdr, raw = self.confirmed(d, key, "/api/assistant/confirm", card)
            self.assertEqual((code, r.get("error")), (403, self.MA.tr("s_nur_von_diesem_mac_aus")))          # confirmed -- the assistant's right "vom iPhone" decides
            cfg = copy.deepcopy(self.app.config)
            cfg.setdefault("assistant", {}).setdefault("rights", {})["remote"] = True
            self.app.save_config(cfg)
            self.app.demo_box.current()[0].follow_real()
            self.assertEqual(self.on_phone(d, "/api/assistant/confirm", card)[1].get("confirm"), "needed")
            (code, r), hdr, raw = self.confirmed(d, key, "/api/assistant/confirm", card)
            self.assertEqual(code, 400, r)                                             # through to the assistant (nothing waits under this id)
            # a confirmation made in the demo is for the demo's session only -- not for the real Kontor's
            raw = json.dumps(card).encode()
            code, c = self.on_phone(d, "/api/confirm", {"method": "POST", "path": "/api/assistant/confirm", "body": hashlib.sha256(raw).hexdigest()})
            cdj, ad, sig = key.get(W.b64u_decode(c["challenge"]))
            hdr = ".".join(W.b64u(x) for x in (key.cred, cdj, ad, sig))
            self.assertEqual(self.on_phone(p, "/api/assistant/confirm", raw, headers={"X-Kontor-Confirm": hdr})[1].get("confirm"), "needed")
            self.at_mac("/api/devices/set", {"id": self.app.devices.by_credential(key.cred)["id"], "changes": False})      # its tick off at the Mac: the demo too
            self.assertEqual(self.on_phone(d, "/api/status")[1]["read_only_why"], "device")
            self.assertEqual(self.on_phone(d, "/api/assistant/confirm", card)[1].get("read_only"), True)
        finally:
            self.app.demo_box.end()

    def test_a_passing_read_error_of_the_device_list_ends_nothing(self):
        """devices.json not readable for a moment (openssl, the disk): sessions stay, nothing changes from them and nobody
        signs in with a passkey meanwhile (not counted); afterwards as before."""
        import storage
        p, key = self.pair()
        st, orig = self.app.store, self.app.store.load_shared

        def flaky(name, default=None):
            if name == "devices.json":
                raise storage.StoreError("openssl not there")
            return orig(name, default)
        st.load_shared = flaky
        try:
            status = self.on_phone(p, "/api/status")
            self.assertEqual(status[0], 200)
            self.assertEqual((status[1]["read_only"], status[1]["trusted"]), (True, False))
            self.assertEqual(self.on_phone(p, "/api/language", {"language": "de"})[0], 403)
            self.assertEqual(self.on_phone(self.phone(), "/api/passkey/options", {})[0], 503)
            self.assertEqual(self.app.sessions.locked("127.0.0.1"), 0)
            code, r = self.at_mac("/api/devices/set", {"id": "d" + "0" * 16, "changes": True})
            self.assertEqual(code, 200)
            code, r = self.at_mac("/api/remote", {"action": "settings", "passkey_only": True})
            self.assertEqual(self.app.devices.present(None), None)
        finally:
            st.load_shared = orig
        self.assertEqual(self.on_phone(p, "/api/status")[1]["confirm"], True)
        self.assertEqual(self.confirmed(p, key, "/api/language", {"language": "de"})[0][0], 200)

    def test_the_device_list_not_writable_says_so(self):
        p, key = self.pair()
        did = self.app.devices.all()[0]["id"]
        self.app.devices._closed = {"kept": "", "time": ""}
        try:
            self.assertEqual(self.at_mac("/api/devices/set", {"id": did, "changes": False})[1], {"ok": False})      # (none there to change)
            code, r = self.at_mac("/api/remote", {"action": "settings", "passkey_only": False})
            self.assertEqual(r.get("error") or r.get("text"), self.MA.tr("s_pk_liste_nicht_speicherbar"), r)
        finally:
            self.app.devices._closed = None
        import storage
        st, orig = self.app.store, self.app.store.update
        token = self.link()
        k2, p2 = SoftKey(), self.phone()
        code, opt = self.on_phone(p2, "/api/pair/begin", {"token": token, "name": "x", "password": "sehr-geheimes-passwort"})
        cdj, att = k2.create(W.b64u_decode(opt["challenge"]))
        st.update = lambda name, fn, default=None: (_ for _ in ()).throw(storage.StoreError("disk full")) if name == "devices.json" else orig(name, fn, default)
        try:
            code, r = self.on_phone(p2, "/api/pair/finish", {"token": token, "id": W.b64u(k2.cred), "client_data": W.b64u(cdj), "attestation": W.b64u(att)})
        finally:
            st.update = orig
        self.assertEqual((code, r.get("error")), (409, self.MA.tr("s_pk_liste_nicht_speicherbar")))

    def test_the_first_iphone_switches_changes_on_only_once_added_with_the_tick(self):
        """(Named after the switch for all devices, gone: the first iPhone switches nothing for all -- a link cancelled, run
        out or added with its tick, only that device's own tick counts.)"""
        self.link(changes=True)
        self.at_mac("/api/devices/pair", {"action": "cancel"})                         # cancelled: nothing added, nothing switched
        self.link(changes=True)
        self.app.devices._pair["until"] = 0                                            # ran out: the same
        self.assertIsNone(self.app.devices.pairing_state())
        self.assertEqual((self.app.devices.all(), self.app.devices_changing()), ([], 0))
        self.assertNotIn("remote_read_only", self.app.config["ui"])
        p, key = self.pair(changes=True)                                               # the first, ticked: this one may, nothing else is set
        self.assertEqual(self.app.devices_changing(), 1); self.assertNotIn("remote_read_only", self.app.config["ui"])
        self.pair(changes=False, name="Zweites")
        self.assertEqual(self.app.devices_changing(), 1)

    def test_a_new_iphone_only_looks_until_ticked(self):
        self.assertEqual(self.at_mac("/api/devices/pair", {"action": "new"})[1]["changes"], False)        # not said: only look
        self.assertEqual(self.at_mac("/api/devices/pair", {"action": "new", "changes": "ja"})[1]["changes"], False)   # only a true yes
        token = self.link(changes=True)
        self.at_mac("/api/devices/pair", {"action": "changes", "changes": False})      # the tick taken away before it was added
        key, p = SoftKey(), self.phone()
        code, opt = self.on_phone(p, "/api/pair/begin", {"token": token, "name": "x", "password": "sehr-geheimes-passwort"})
        cdj, att = key.create(W.b64u_decode(opt["challenge"]))
        code, r = self.on_phone(p, "/api/pair/finish", {"token": token, "id": W.b64u(key.cred), "client_data": W.b64u(cdj), "attestation": W.b64u(att)})
        self.assertEqual(code, 200); p.csrf = r["csrf"]
        self.assertEqual(self.app.devices_changing(), 0)
        self.assertEqual(self.on_phone(p, "/api/status")[1]["read_only_why"], "device")
        self.assertEqual(self.on_phone(p, "/api/confirm", {"method": "POST", "path": "/api/language", "body": "0" * 64})[0], 403)
        # ticked at the Mac: this iPhone changes things -- each change with Face ID; nothing for all devices is set by it
        did = self.app.devices.by_credential(key.cred)["id"]
        self.assertTrue(self.at_mac("/api/devices/set", {"id": did, "changes": True})[1]["ok"])
        self.assertEqual(self.on_phone(p, "/api/language", {"language": "de"})[1].get("confirm"), "needed")
        self.assertEqual(self.confirmed(p, key, "/api/language", {"language": "de"})[0][0], 200)
        self.assertNotIn("remote_read_only", self.app.config["ui"])
        self.pair(changes=False, name="Zweites")                                       # another one: only looks, the first stays
        self.assertEqual(self.app.devices_changing(), 1)

    def test_one_flag_per_device_and_pairing_never_switches_all(self):
        p, key = self.pair()                                                           # the first: ticked
        self.assertTrue(self.app.remote_changes())
        token = self.link(changes=True)
        code, r = self.at_mac("/api/remote", {"action": "settings", "remote_read_only": True})       # the old switch for all: no setting any more
        self.assertEqual(code, 200); self.assertNotIn("remote_read_only", self.app.config["ui"]); self.assertFalse(r["info"]["read_only"])
        key2, p2 = SoftKey(), self.phone()
        code, opt = self.on_phone(p2, "/api/pair/begin", {"token": token, "name": "Zweites", "password": "sehr-geheimes-passwort"})
        cdj, att = key2.create(W.b64u_decode(opt["challenge"]))
        code, r = self.on_phone(p2, "/api/pair/finish", {"token": token, "id": W.b64u(key2.cred), "client_data": W.b64u(cdj), "attestation": W.b64u(att)})
        self.assertEqual(code, 200); p2.csrf = r["csrf"]
        self.assertTrue(self.app.remote_changes())
        devs = {d["name"]: d for d in self.at_mac("/api/devices")[1]["devices"]}
        self.assertEqual((devs["Testgerät"]["changes"], devs["Zweites"]["changes"]), (True, True))
        self.assertEqual(self.app.devices_changing(), 2)
        self.assertEqual(self.at_mac("/api/devices/set", {"id": devs["Zweites"]["id"], "changes": False})[1]["ok"], True)
        self.assertEqual(self.on_phone(p2, "/api/status")[1]["read_only_why"], "device")
        code, r = self.on_phone(p2, "/api/confirm", {"method": "POST", "path": "/api/language", "body": "0" * 64})
        self.assertEqual((code, r.get("read_only")), (403, True))
        self.assertEqual(self.on_phone(p2, "/api/language", {"language": "de"})[0], 403)
        self.assertEqual(self.confirmed(p, key, "/api/language", {"language": "de"})[0][0], 200)          # the other one may
        self.assertEqual(self.on_phone(p, "/api/devices/set", {"id": devs["Zweites"]["id"], "changes": True})[1].get("mac_only"), True)
        self.assertEqual(self.at_mac("/api/remote")[1]["changing"], 1)

    def test_the_old_switch_carried_over_never_widens(self):
        """After the update to rights per device: with the old "Änderungen vom iPhone" at "Nur ansehen" every tick goes off
        once (what a device may do never widens); at "Mit Face ID ändern" the ticks stay. Ticks and mark in one write; the
        list not saveable: the old switch keeps holding."""
        import storage
        for only_look in (True, None, False):                                          # (None: never set -- the factory's "only look")
            with self.subTest(only_look=only_look):
                self.app.devices.forget()
                p, key = self.pair(changes=True)
                p2, key2 = self.pair(changes=False, name="Zweites")
                self.app.devices._update(lambda doc: doc.pop("per_device", None))      # as written before the update
                cfg = copy.deepcopy(self.app.config)
                if only_look is None:
                    cfg["ui"].pop("remote_read_only", None)
                else:
                    cfg["ui"]["remote_read_only"] = only_look
                self.app.save_config(cfg)
                self.assertFalse(self.app.devices.per_device())
                self.assertEqual(self.app.remote_changes(), only_look is False)        # until carried over: the old switch holds
                if only_look is not False:
                    self.assertEqual(self.on_phone(p, "/api/status")[1]["read_only_why"], "setting")
                    self.assertEqual(self.on_phone(p, "/api/confirm", {"method": "POST", "path": "/api/language", "body": "0" * 64})[0], 403)
                # not saveable right now: nothing carried over, the old switch still holds
                st, orig = self.app.store, self.app.store.update
                st.update = lambda name, fn, default=None: (_ for _ in ()).throw(storage.StoreError("disk full")) if name == "devices.json" else orig(name, fn, default)
                try:
                    self.app.adopt_device_rights()
                finally:
                    st.update = orig
                self.assertFalse(self.app.devices.per_device()); self.assertEqual(self.app.remote_changes(), only_look is False)
                self.assertEqual("remote_read_only" in self.app.config["ui"], only_look is not None)
                if only_look is not False:                                             # one read that fails: still closed, not "no device"
                    real = st.load_shared
                    st.load_shared = lambda name, default=None: (_ for _ in ()).throw(storage.StoreError("x")) if name == "devices.json" else real(name, default)
                    try:
                        self.assertFalse(self.app.remote_changes())
                    finally:
                        st.load_shared = real
                    self.assertEqual(self.on_phone(p, "/api/confirm", {"method": "POST", "path": "/api/language", "body": "0" * 64})[0], 403)
                if only_look is None:                                                  # a sign-in (the data open already) carries it over ...
                    self.assertTrue(self.app.sign_in("sehr-geheimes-passwort"))
                else:
                    self.at_mac("/api/devices")                                        # ... and the Mac's page
                self.assertTrue(self.app.devices.per_device()); self.assertTrue(self.app.remote_changes())
                self.assertNotIn("remote_read_only", self.app.config["ui"])
                self.assertEqual(sorted((d["name"], d["changes"]) for d in self.app.devices.all()),
                                 [("Testgerät", only_look is False), ("Zweites", False)])
                self.assertEqual(self.app.devices_changing(), 1 if only_look is False else 0)
                self.app.adopt_device_rights()                                         # once: a tick set afterwards stays
                self.app.devices.set_changes(self.app.devices.by_credential(key.cred)["id"], True)
                self.app.adopt_device_rights()
                self.assertEqual(self.app.devices_changing(), 1)
                st = self.on_phone(p, "/api/status")[1]
                self.assertEqual((st["read_only"], st["confirm"]), (False, True))

    def test_the_link_ends_with_the_macs_session(self):
        token = self.link()
        self.at_mac("/api/lock", {})                                                   # locked at the Mac: the link is gone
        self.assertIsNone(self.app.devices.pairing_state())
        code, r = self.mac.call("/api/login", {"password": "sehr-geheimes-passwort"})
        self.mac.csrf = r["csrf"]
        token = self.link()
        self.app.sessions.drop_all()                                                   # the Mac's session over (idle, ended)
        self.assertEqual(self.on_phone(self.phone(), "/api/pair/begin", {"token": token, "name": "x", "password": "sehr-geheimes-passwort"})[0], 403)

    def test_a_removed_iphone_ends_the_demo_it_opened(self):
        p, key = self.pair()
        code, r, d = self.sign_in(key, demo=True)
        self.assertEqual(code, 200)
        try:
            self.assertEqual(self.on_phone(d, "/api/status")[0], 200)
            did = self.app.devices.all()[0]["id"]
            self.at_mac("/api/devices/remove", {"id": did})
            self.assertEqual(self.on_phone(d, "/api/status")[0], 401)
            code, r, d2 = self.sign_in(self.pair()[1], demo=True)                    # ... also when the list goes another way (damaged)
            self.app.devices._closed = {"kept": "", "time": ""}
            self.assertEqual(self.on_phone(d2, "/api/status")[0], 401)
        finally:
            self.app.devices._closed = None
            self.app.demo_box.end()

    def test_a_damaged_device_list_over_http(self):
        p, key = self.pair()
        self.at_mac("/api/remote", {"action": "settings", "passkey_only": False})
        path = os.path.join(self.dir, "devices.json.enc")
        raw = bytearray(open(path, "rb").read()); raw[len(raw) // 2] ^= 0x01
        with open(path, "wb") as f:
            f.write(bytes(raw))
        self.app.store._cache.clear()
        for path_, body in (("/api/devices", None), ("/api/remote", None), ("/api/devices/remove", {"id": "d0000000000000000"})):
            self.assertEqual(self.at_mac(path_, body)[0], 200, path_)
        self.assertTrue([n for n in os.listdir(self.dir) if n.startswith("devices.json.enc.damaged-")])
        st = self.at_mac("/api/devices")[1]
        self.assertEqual(st["devices"], []); self.assertTrue(st["damaged"]["kept"].startswith("devices.json.enc.damaged-"))
        self.assertTrue(self.app.passkey_only())                                       # fail closed
        self.assertEqual(self.on_phone(p, "/api/status")[0], 401)                      # its session: over
        self.assertEqual(self.on_phone(self.phone(), "/api/session")[0], 200)
        code, r = self.on_phone(self.phone(), "/api/login", {"password": "sehr-geheimes-passwort"})
        self.assertEqual((code, r.get("passkey_only")), (403, True))                   # no password session from elsewhere
        self.assertEqual(self.at_mac("/api/status")[0], 200)                           # the Mac: as ever

    def test_a_damaged_device_list_at_the_next_start(self):
        """Damaged while Kontor was off: the sign-in sets aside what will never open -- the device list looks after its own
        damage (fail closed), never set aside as a file like any other (then gone: the password alone would do from elsewhere)."""
        p, key = self.pair()
        self.assertTrue(self.app.passkey_only())
        self.srv.shutdown(); self.srv.server_close()
        path = os.path.join(self.dir, "devices.json.enc")
        raw = bytearray(open(path, "rb").read()); raw[len(raw) // 2] ^= 0x01
        with open(path, "wb") as f:
            f.write(bytes(raw))
        import storage
        import test_e2e as E
        self.app = self.MA.App(storage.Store.closed(self.dir), self.dir, bridge_factory=E.MockBridge)
        self.app.tailscale = lambda fresh=False: {"found": False}
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), self.MA.make_handler(self.app))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.mac = Client(self.srv.server_address[1])
        code, r = self.at_mac("/api/login", {"password": "sehr-geheimes-passwort"})
        self.assertEqual(code, 200, r)
        self.mac.csrf = r["csrf"]
        code, r = self.on_phone(self.phone(), "/api/login", {"password": "sehr-geheimes-passwort"})
        self.assertEqual((code, r.get("passkey_only")), (403, True))                   # no password session from elsewhere
        self.assertTrue(self.app.passkey_only()); self.assertTrue(self.app.devices.damaged())
        st = self.at_mac("/api/devices")[1]
        self.assertEqual(st["devices"], []); self.assertTrue(st["damaged"]["kept"].startswith("devices.json.enc.damaged-"))
        self.assertFalse([x for x in self.app.set_aside() if x["file"] == "devices.json"])   # (said under Zugang, not twice)

    def test_sign_in_challenges_have_a_budget_and_confirmations_stay(self):
        p, key = self.pair()
        raw = json.dumps({"language": "de"}).encode()
        code, c = self.on_phone(p, "/api/confirm", {"method": "POST", "path": "/api/language", "body": hashlib.sha256(raw).hexdigest()})
        codes = [self.on_phone(self.phone(), "/api/passkey/options", {})[0] for _ in range(70)]
        self.assertIn(429, codes); self.assertLessEqual(codes.count(200), 10)
        cdj, ad, sig = key.get(W.b64u_decode(c["challenge"]))
        self.assertEqual(self.on_phone(p, "/api/language", raw, headers={"X-Kontor-Confirm": ".".join(W.b64u(x) for x in (key.cred, cdj, ad, sig))})[0], 200)

    def test_what_changes_nothing_and_what_does(self):
        p, key = self.pair()
        runs = []
        self.app.do_run = lambda dry, force, **kw: runs.append((dry, kw.get("write")))
        self.assertEqual(self.on_phone(p, "/api/run", {})[0], 202)                     # a test run from the iPhone: nothing into MoneyMoney
        self.at_mac("/api/run", {"dry_run": True})
        self.assertEqual(runs, [(True, False), (True, True)])
        self.assertEqual(self.on_phone(p, "/api/properties/calculate", {"inputs": {}})[0], 200)      # only computes
        self.assertTrue(self.MA.remote_change("/api/assistant/confirm", {"ok": True}))  # a yes on a card (also to the internet): Face ID
        self.assertFalse(self.MA.remote_change("/api/assistant/confirm", {"ok": False}))
        # notes and the change log from an iPhone only with the assistant's right "vom iPhone"
        self.assertFalse(self.MA.assistant_mod.settings(self.app.config)["rights"]["remote"])
        self.assertEqual(self.on_phone(p, "/api/assistant/memory")[0], 403)
        self.assertEqual(self.confirmed(p, key, "/api/assistant/memory", {"action": "add", "text": "x"})[0][0], 403)
        # Tailscale's rules: the Mac or an added iPhone, not a session signed in with the password
        self.assertEqual(self.on_phone(p, "/api/remote/acl")[0], 200)
        self.at_mac("/api/remote", {"action": "settings", "passkey_only": False})
        pw = self.phone()
        code, r = self.on_phone(pw, "/api/login", {"password": "sehr-geheimes-passwort"}); pw.csrf = r["csrf"]
        self.assertEqual(self.on_phone(pw, "/api/remote/acl")[0], 403)

    def test_the_moneymoney_upload_refused_from_an_iphone_answers(self):
        p, key = self.pair()
        self.remote[0] = True
        req = urllib.request.Request("http://127.0.0.1:%d/api/history/mm-import" % self.srv.server_address[1], data=os.urandom(300000), method="POST",
                                     headers={"Content-Type": "application/octet-stream", "X-CSRF-Token": p.csrf})
        try:
            p.opener.open(req)
            code, r = 200, {}
        except urllib.error.HTTPError as e:
            code, r = e.code, json.loads(e.read().decode() or "{}")
        self.assertEqual((code, r.get("mac_only")), (403, True))

    def test_reset_forgets_the_devices(self):
        self.pair()
        self.assertTrue(self.app.devices.all())
        self.assertEqual(self.at_mac("/api/reset", {"password": "sehr-geheimes-passwort"})[0], 200)
        self.assertEqual(self.app.devices.all(), [])
        self.assertFalse(os.path.exists(os.path.join(self.dir, "devices.json.enc")))

    def put_at_mac(self, cfg, **more):
        self.remote[0] = False
        return self.mac.call("/api/config", dict({"config": cfg, "anyway": True}, **more), method="PUT")

    def test_booking_by_itself_is_switched_from_an_added_iphone_with_face_id(self):
        """"Vollautomatisch buchen" (dry_run off) is a setting like any other: an added iPhone switches it with Face ID, as the
        Mac does (decided 2026-11-23: from the iPhone everything goes as at the Mac) -- never without the confirmation."""
        p, key = self.pair()
        self.assertEqual(self.put_at_mac(dict(copy.deepcopy(self.app.config), dry_run=True))[0], 200)
        self.assertTrue(self.app.config["dry_run"])
        on = dict(copy.deepcopy(self.app.config), dry_run=False)
        code, r = self.on_phone(p, "/api/config", {"config": on, "anyway": True}, method="PUT")
        self.assertEqual(code, 403, r)                      # not without Face ID
        self.assertTrue(self.app.config["dry_run"])
        (code, r), _h, _b = self.confirmed(p, key, "/api/config", {"config": on, "anyway": True}, method="PUT")
        self.assertEqual(code, 200, r); self.assertFalse(self.app.config["dry_run"])
        self.assertFalse(self.app.store.load("config.json")["dry_run"])
        off = dict(copy.deepcopy(self.app.config), dry_run=True)
        self.assertEqual(self.confirmed(p, key, "/api/config", {"config": off, "anyway": True}, method="PUT")[0][0], 200)
        self.assertTrue(self.app.config["dry_run"])

    def test_links_to_files_on_the_mac_are_set_only_there(self):
        """A property's documents are paths on the Mac: "doc_add" is refused from an iPhone -- and saving the settings from there
        leaves them as they are (it took any path before)."""
        p, key = self.pair()
        code, r = self.at_mac("/api/properties", {"action": "create", "name": "Haus"})
        iid = r["property"]["id"]
        doc = os.path.join(self.dir, "Kaufvertrag.pdf")
        with open(doc, "wb") as f:
            f.write(b"%PDF-1.4 erfunden")
        self.assertEqual(self.at_mac("/api/properties", {"action": "doc_add", "id": iid, "path": doc, "title": "Kaufvertrag"})[0], 200)
        docs = lambda: [[d["path"] for d in im.get("documents") or []] for im in self.app.config["real_estate"]]
        self.assertEqual(docs(), [[doc]])
        self.assertEqual(self.confirmed(p, key, "/api/properties", {"action": "doc_add", "id": iid, "path": "/etc/hosts"})[0][0], 403)
        cfg = copy.deepcopy(self.app.config)
        cfg["real_estate"][0]["documents"] = [{"id": "d1", "title": "x", "path": "/etc/hosts", "kind": "", "added": ""}]
        cfg["real_estate"][0]["notes"] = "vom iPhone"
        cfg["real_estate"].append({"id": "im9", "name": "Neu", "calcs": [], "documents": [{"id": "d2", "title": "y", "path": "/etc/passwd"}]})
        (code, r), _h, _b = self.confirmed(p, key, "/api/config", {"config": cfg}, method="PUT")
        self.assertEqual(code, 200, r)
        self.assertEqual(docs(), [[doc], []])                                          # as stored; a new property: none
        self.assertEqual(self.app.config["real_estate"][0]["notes"], "vom iPhone")     # (the rest of what it saved: taken)
        cfg = copy.deepcopy(self.app.config); cfg["real_estate"][0]["documents"] = []
        self.assertEqual(self.confirmed(p, key, "/api/config", {"config": cfg}, method="PUT")[0][0], 200)
        self.assertEqual(docs(), [[doc], []])                                          # nor removed from there
        # a settings package brings none either -- from the iPhone (it took any path) or at the Mac: paths on another Mac
        pkg = {"kontor_package": 1, "name": "x", "config": {"real_estate": [
            {"id": iid, "name": "Haus", "calcs": [], "documents": [{"id": "d3", "title": "z", "path": "/etc/hosts"}]},
            {"id": "im7", "name": "Hof", "calcs": [], "documents": [{"id": "d4", "title": "z", "path": "/Applications/Calculator.app"}]}]}}
        for mode in ("merge", "replace"):
            (code, r), _h, _b = self.confirmed(p, key, "/api/package/import", {"package": pkg, "mode": mode, "anyway": True})
            self.assertEqual(code, 200, r)
            self.assertEqual({im["id"]: [d["path"] for d in im.get("documents") or []] for im in self.app.config["real_estate"] if im["id"] in (iid, "im7")},
                             {iid: [doc], "im7": []}, mode)
            self.assertNotIn("/etc/hosts", json.dumps(self.app.config)); self.assertNotIn("Calculator", json.dumps(self.app.config))
        self.assertEqual(self.at_mac("/api/package/import", {"package": pkg, "anyway": True})[0], 200)
        self.assertEqual([d["path"] for d in self.app.config["real_estate"][0]["documents"]], [doc])
        self.assertNotIn("/etc/hosts", json.dumps(self.app.config))
        # ... and the package made here holds none of yours (the path names this Mac's user)
        self.remote[0] = False
        req = urllib.request.Request("http://127.0.0.1:%d/api/package/export?name=Vorlage" % self.srv.server_address[1])
        out = self.mac.opener.open(req).read().decode("utf-8")
        self.assertIn('"Haus"', out); self.assertNotIn("documents", out); self.assertNotIn("Kaufvertrag", out); self.assertNotIn(self.dir, out)
        self.assertEqual(self.put_at_mac(cfg)[0], 200)                                 # at the Mac: as sent
        self.assertEqual([im.get("documents") for im in self.app.config["real_estate"] if im["id"] == iid], [[]])

    def test_an_investments_links_are_set_only_at_the_mac(self):
        """Another investment's documents as a property's: "doc_add" refused from an iPhone, the settings saved from there leave
        them as they are; the file itself to look at from there, with Face ID's session."""
        p, key = self.pair()
        vid = self.at_mac("/api/investments", {"action": "create"})[1]["investment"]["id"]
        home = tempfile.mkdtemp(prefix="kontor-home-"); self.addCleanup(shutil.rmtree, home, True)
        env = mock.patch.dict(os.environ, {"HOME": home}); env.start(); self.addCleanup(env.stop)
        doc = os.path.join(home, "Gesellschaftsvertrag.pdf")
        with open(doc, "wb") as f:
            f.write(b"%PDF-1.4 erfunden")
        code, r = self.at_mac("/api/investments", {"action": "doc_add", "id": vid, "path": doc})
        self.assertEqual(code, 200, r)
        docs = lambda: [[d["path"] for d in iv.get("documents") or []] for iv in self.app.config["investments"]]
        self.assertEqual(docs(), [[doc]])
        self.assertEqual(self.confirmed(p, key, "/api/investments", {"action": "doc_add", "id": vid, "path": "/etc/hosts"})[0][0], 403)
        cfg = copy.deepcopy(self.app.config)
        cfg["investments"][0]["documents"] = [{"id": "d1", "title": "x", "path": "/etc/hosts"}]
        cfg["investments"][0]["notes"] = "vom iPhone"
        cfg["investments"].append({"id": "iv9", "name": "Neu", "kind": "fund", "documents": [{"id": "d2", "title": "y", "path": "/etc/passwd"}]})
        (code, r), _h, _b = self.confirmed(p, key, "/api/config", {"config": cfg}, method="PUT")
        self.assertEqual(code, 200, r)
        self.assertEqual(docs(), [[doc], []]); self.assertEqual(self.app.config["investments"][0]["notes"], "vom iPhone")
        self.assertNotIn("/etc/", json.dumps(self.app.config))

    def test_a_file_the_iphone_has_is_linked_to_the_same_on_the_mac(self):
        """From an added iPhone a file it has itself (iCloud Drive: the same on both) is linked -- it sends its name, size and
        SHA-256, never a path; Kontor links the same file of this Mac (property and other investment), with Face ID only, from
        a device that may change only. A file of other content, a name with a folder or hidden, a path: never."""
        p, key = self.pair()
        home = tempfile.mkdtemp(prefix="kontor-home-"); self.addCleanup(shutil.rmtree, home, True)
        env = mock.patch.dict(os.environ, {"HOME": home}); env.start(); self.addCleanup(env.stop)
        cloud = os.path.join(home, "Library", "Mobile Documents", "com~apple~CloudDocs", "Objekte")
        os.makedirs(cloud)
        doc, other = os.path.join(cloud, "Mietvertrag.pdf"), os.path.join(home, "Mietvertrag.pdf")
        with open(doc, "wb") as f:
            f.write(b"%PDF-1.4 erfunden")
        with open(other, "wb") as f:
            f.write(b"%PDF-1.4 anderes!")                                             # the same name and size, other content
        sha = hashlib.sha256(b"%PDF-1.4 erfunden").hexdigest()
        asked = []
        spot = mock.patch.object(self.MA.doc_links, "spotlight", lambda name, size: asked.append(name) or [other, doc]); spot.start(); self.addCleanup(spot.stop)
        iid = self.at_mac("/api/properties", {"action": "create", "name": "Haus"})[1]["property"]["id"]
        vid = self.at_mac("/api/investments", {"action": "create"})[1]["investment"]["id"]
        lists = lambda: {k: [[d["path"] for d in x.get("documents") or []] for x in self.app.config[k]] for k in ("real_estate", "investments")}
        send = {"name": "Mietvertrag.pdf", "size": 17, "sha": sha, "title": "Mietvertrag", "kind": "Vertrag"}
        # without Face ID, from a device that may only look: nothing
        self.assertEqual(self.on_phone(p, "/api/properties", dict(send, action="doc_add", id=iid))[0], 403)
        q = self.pair(changes=False, name="Nur ansehen")[0]
        raw = json.dumps(dict(send, action="doc_add", id=iid)).encode()
        self.assertEqual(self.on_phone(q, "/api/confirm", {"method": "POST", "path": "/api/properties", "body": hashlib.sha256(raw).hexdigest()})[0], 403)
        self.assertEqual(self.on_phone(q, "/api/properties", raw)[0], 403)
        self.assertEqual(lists(), {"real_estate": [[]], "investments": [[]]}); self.assertEqual(asked, [])
        # never a path, a name that is none, another content or size: nothing linked
        for i, (body, code) in enumerate(((dict(send, path=doc), 403), (dict(send, path="/etc/hosts"), 403), (dict(send, name="../Mietvertrag.pdf"), 403),
                           (dict(send, name=".Mietvertrag.pdf"), 403), (dict(send, name="Mietvertrag.sh"), 403), (dict(send, name=None), 403),
                           (dict(send, sha=hashlib.sha256(b"x").hexdigest()), 404), (dict(send, size=18), 404), (dict(send, sha="geheim"), 404),
                           ({k: v for k, v in send.items() if k != "sha"}, 404))):
            api, oid = (("/api/properties", iid), ("/api/investments", vid))[i % 2]
            with mock.patch.object(self.app, "save_config", wraps=self.app.save_config) as saved:
                (c, r), _h, _b = self.confirmed(p, key, api, dict(body, action="doc_add", id=oid))
            self.assertEqual(c, code, (body, r))
            self.assertNotIn(home, json.dumps(r), body)                                   # (where it looked: not named)
            self.assertEqual(saved.call_count, 0, body)                                   # refused: nothing saved (and answered once)
        self.assertEqual(lists(), {"real_estate": [[]], "investments": [[]]})
        # with Face ID: the same file of this Mac, found anew by its ID when moved (as one linked at the Mac) -- what is saved
        # while Kontor looks for it (another page, a sync) is kept (the settings read before the search were saved whole after it)
        def meanwhile(name, size):
            cfg = copy.deepcopy(self.app.config)
            cfg["real_estate"][0]["notes"] = "inzwischen"
            self.app.save_config(cfg)
            return [other, doc]
        with mock.patch.object(self.MA.doc_links, "spotlight", meanwhile):
            (c, r), _h, _b = self.confirmed(p, key, "/api/properties", dict(send, action="doc_add", id=iid, sha=sha.upper()))
        self.assertEqual(c, 200, r)
        self.assertEqual(self.app.config["real_estate"][0]["notes"], "inzwischen")
        (c, r), _h, _b = self.confirmed(p, key, "/api/investments", dict(send, action="doc_add", id=vid))
        self.assertEqual(c, 200, r)
        self.assertEqual(lists(), {"real_estate": [[os.path.realpath(doc)]], "investments": [[os.path.realpath(doc)]]})
        d = self.app.config["real_estate"][0]["documents"][0]
        self.assertEqual((d["title"], d["kind"], d["sha"], d["size"]), ("Mietvertrag", "Vertrag", sha, 17))
        self.assertEqual(set(asked), {"Mietvertrag.pdf"})
        code, r = self.on_phone(p, "/api/properties/documents?id=" + iid)
        self.assertEqual((code, [x["found"] for x in r["documents"]]), (200, [True]))

    def test_a_backup_made_on_an_iphone_goes_without_the_assistants_memory(self):
        """What the assistant was told to remember is carried elsewhere only at the Mac (its export is MAC_ONLY): a backup made
        from an added iPhone held every note all the same -- also without the assistant's right "vom iPhone"."""
        p, key = self.pair()
        self.assertFalse(self.MA.assistant_mod.settings(self.app.config)["rights"]["remote"])
        note = "Die Steuerberaterin heißt Erika Mustermann"
        self.assertEqual(self.at_mac("/api/assistant/memory", {"action": "add", "text": note})[0], 200)
        self.assertEqual(self.on_phone(p, "/api/assistant/memory")[0], 403)
        (code, r), _h, _b = self.confirmed(p, key, "/api/backup", {"password": "sicherung-1234"})
        self.assertEqual(code, 200, r)
        from_phone = self.MA.backup_decrypt(r, "sicherung-1234")
        self.assertNotIn("memory", from_phone); self.assertNotIn("Mustermann", json.dumps(from_phone, ensure_ascii=False))
        self.assertTrue(from_phone["kontor_backup"] and from_phone["config"])          # (the rest of it: there)
        code, r = self.at_mac("/api/backup", {"password": "sicherung-1234"})
        at_mac = self.MA.backup_decrypt(r, "sicherung-1234")
        self.assertEqual([n["text"] for n in at_mac["memory"]["notes"]], [note])
        # loaded again (at the Mac): the notes that are here stay as they are -- the file brings none and takes none
        mem = lambda: [(n["id"], n["text"]) for n in self.app.assistant.memory.export()["notes"]]
        was = mem()
        code, r = self.at_mac("/api/backup/restore", {"backup": from_phone})
        self.assertEqual(code, 200, r); self.assertEqual(mem(), was)
        self.assertNotIn(self.MA.tr("s_teil_gedaechtnis"), r["parts"])

    def test_only_with_face_id_holds_without_a_certificate_too(self):
        """"Nur mit Face ID hinzugefügter iPhones" is on, the access then runs without a certificate (no Face ID over http): the
        password alone signs in from elsewhere no more than before -- it did, and the page went on showing the switch as on."""
        p, key = self.pair()
        self.assertEqual(self.on_phone(self.phone(), "/api/login", {"password": "sehr-geheimes-passwort"})[1].get("passkey_only"), True)
        cfg = copy.deepcopy(self.app.config); cfg["ui"]["tls_cert"], cfg["ui"]["tls_key"] = "", ""      # as "Ohne Zertifikat einschalten" leaves it
        self.assertEqual(self.put_at_mac(cfg)[0], 200)
        self.assertIsNone(self.app.passkey_site()); self.assertTrue(self.app.passkey_only())
        over_https = self.MA.tls_connection
        self.MA.tls_connection = lambda conn: False                                    # (from elsewhere, over http now)
        try:
            c = self.phone()
            code, r = self.on_phone(c, "/api/login", {"password": "sehr-geheimes-passwort"})
            self.assertEqual((code, r.get("passkey_only"), r.get("csrf")), (403, True, None))
            self.assertEqual(self.on_phone(c, "/api/status")[0], 401)
            self.assertEqual(self.on_phone(c, "/api/login", {"password": "falsch-falsch"})[0], 403)          # (not even tried)
            # after a restart the password opens the data once -- and still no session comes of it
            self.app.sessions.drop_all(); self.app.store.close()
            code, r = self.on_phone(c, "/api/login", {"password": "sehr-geheimes-passwort"})
            self.assertEqual((code, r.get("passkey_only"), r.get("passkey_needed"), r.get("csrf")), (403, True, None, None))
            self.assertTrue(self.app.store.is_open); self.assertEqual(self.on_phone(c, "/api/status")[0], 401)
            # at the Mac the password signs in as always; switched off there, it signs in from elsewhere again (to look)
            self.remote[0] = False
            code, r = self.mac.call("/api/login", {"password": "sehr-geheimes-passwort"})
            self.assertEqual(code, 200, r); self.mac.csrf = r["csrf"]
            self.assertEqual(self.at_mac("/api/remote", {"action": "settings", "passkey_only": False})[0], 200)
            code, r = self.on_phone(c, "/api/login", {"password": "sehr-geheimes-passwort"})
            self.assertEqual(code, 200, r); c.csrf = r["csrf"]
            self.assertTrue(self.on_phone(c, "/api/status")[1]["read_only"])
        finally:
            self.MA.tls_connection = over_https

    def test_only_with_face_id_holds_as_set_also_with_no_iphone_left(self):
        """The switch was set by hand (stored), then the last iPhone was removed (lost): it holds as set -- the password signs
        nobody in from elsewhere, with a certificate or without. Nobody is locked out by it: at the Mac the password signs in
        as always, the switch can always be switched off there (and on only while an iPhone is added), and the refusal from
        elsewhere says where. Never touched, it is on only while an iPhone is added. A list that did not read: closed."""
        p, key = self.pair()
        self.assertEqual(self.at_mac("/api/remote", {"action": "settings", "passkey_only": False})[0], 200)
        self.assertEqual(self.at_mac("/api/remote", {"action": "settings", "passkey_only": True})[0], 200)
        did = self.at_mac("/api/devices")[1]["devices"][0]["id"]
        self.assertEqual(self.at_mac("/api/devices/remove", {"id": did})[0], 200)
        self.assertTrue(self.app.store.load("devices.json")["passkey_only"])           # (as stored: on)
        self.assertTrue(self.app.passkey_only())
        info = self.at_mac("/api/remote")[1]
        self.assertEqual((info["passkey_only"], info["devices"]), (True, 0))           # the page: ticked, with its note (PageLists, the browser test)
        self.assertEqual((self.at_mac("/api/devices")[1]["passkey_only"], self.on_phone(self.phone(), "/api/session")[1]["passkey"]), (True, False))
        with_cert = copy.deepcopy(self.app.config)
        for https in (True, False):                                                    # with the certificate and without
            if not https:
                cfg = copy.deepcopy(self.app.config); cfg["ui"]["tls_cert"], cfg["ui"]["tls_key"] = "", ""
                self.assertEqual(self.put_at_mac(cfg)[0], 200)
            over = self.MA.tls_connection
            self.MA.tls_connection = (lambda conn: self.remote[0]) if https else (lambda conn: False)
            try:
                c = self.phone()
                code, r = self.on_phone(c, "/api/login", {"password": "sehr-geheimes-passwort"})
                self.assertEqual((code, r.get("passkey_only"), r.get("csrf")), (403, True, None), https)
                self.assertIn(self.MA.tr("zugang"), r["error"]); self.assertIn("Mac", r["error"])      # says where it is changed
                self.assertEqual(self.on_phone(c, "/api/status")[0], 401)
            finally:
                self.MA.tls_connection = over
        self.assertEqual(self.put_at_mac(with_cert)[0], 200)
        # at the Mac itself: the password signs in as always, whatever the switch says
        self.assertEqual(self.at_mac("/api/lock", {})[0], 200)
        self.remote[0] = False
        code, r = self.mac.call("/api/login", {"password": "sehr-geheimes-passwort"})
        self.assertEqual(code, 200, r); self.mac.csrf = r["csrf"]
        # switched off there: the password signs in from elsewhere again (to look) -- and on again only once an iPhone is added
        self.assertEqual(self.at_mac("/api/remote", {"action": "settings", "passkey_only": False})[0], 200)
        self.assertFalse(self.app.passkey_only())
        c = self.phone()
        code, r = self.on_phone(c, "/api/login", {"password": "sehr-geheimes-passwort"})
        self.assertEqual(code, 200, r); c.csrf = r["csrf"]
        self.assertTrue(self.on_phone(c, "/api/status")[1]["read_only"])
        code, r = self.at_mac("/api/remote", {"action": "settings", "passkey_only": True, "offline_copy": False})
        self.assertEqual((code, r.get("error")), (400, self.MA.tr("s_pk_nur_ohne_geraet")))
        self.assertFalse(self.app.passkey_only()); self.assertTrue(self.app.offline_copy())      # (nothing of that request was taken)
        self.pair(key=SoftKey())
        self.assertFalse(self.app.passkey_only())                                      # (an iPhone added: still as set -- off)
        self.assertEqual(self.at_mac("/api/remote", {"action": "settings", "passkey_only": True})[0], 200)
        self.assertEqual(self.on_phone(self.phone(), "/api/login", {"password": "sehr-geheimes-passwort"})[0], 403)
        # never set by hand: on as soon as an iPhone is added -- and it stays on when the last one is removed (the iPhone
        # lost): the page showed it as on, the password signs nobody in from elsewhere; switched off at the Mac, as always
        self.app.devices._update(lambda doc: doc.pop("passkey_only", None))
        self.assertTrue(self.app.passkey_only()); self.assertNotIn("passkey_only", self.app.store.load("devices.json"))
        for d in self.at_mac("/api/devices")[1]["devices"]:
            self.assertEqual(self.at_mac("/api/devices/remove", {"id": d["id"]})[0], 200)
        self.assertIs(self.app.store.load("devices.json")["passkey_only"], True)
        info = self.at_mac("/api/remote")[1]
        self.assertEqual((info["passkey_only"], info["devices"]), (True, 0))           # (the page: ticked, with its note)
        code, r = self.on_phone(self.phone(), "/api/login", {"password": "sehr-geheimes-passwort"})
        self.assertEqual((code, r.get("passkey_only")), (403, True))
        self.assertEqual(self.at_mac("/api/remote", {"action": "settings", "passkey_only": False})[0], 200)
        self.assertEqual(self.on_phone(self.phone(), "/api/login", {"password": "sehr-geheimes-passwort"})[0], 200)
        # switched off by hand it stays off: an iPhone added and removed again changes nothing of it
        self.pair(key=SoftKey())
        self.assertFalse(self.app.passkey_only())
        for d in self.at_mac("/api/devices")[1]["devices"]:
            self.assertEqual(self.at_mac("/api/devices/remove", {"id": d["id"]})[0], 200)
        self.assertIs(self.app.store.load("devices.json")["passkey_only"], False)
        self.assertEqual(self.on_phone(self.phone(), "/api/login", {"password": "sehr-geheimes-passwort"})[0], 200)
        # the list damaged: closed, as the rule says -- and at the Mac it is switched off like any setting
        self.pair(key=SoftKey())
        path = os.path.join(self.dir, "devices.json.enc")
        raw = bytearray(open(path, "rb").read()); raw[len(raw) // 2] ^= 0x01
        with open(path, "wb") as f:
            f.write(bytes(raw))
        self.app.store._cache.clear()
        self.assertTrue(self.app.passkey_only()); self.assertEqual(self.app.devices.all(), [])
        info = self.at_mac("/api/remote")[1]
        self.assertEqual((info["passkey_only"], info["devices"]), (True, 0))
        self.assertEqual(self.on_phone(self.phone(), "/api/login", {"password": "sehr-geheimes-passwort"})[0], 403)
        self.assertEqual(self.at_mac("/api/remote", {"action": "settings", "passkey_only": False})[0], 200)
        self.assertFalse(self.app.passkey_only())
        self.assertEqual(self.on_phone(self.phone(), "/api/login", {"password": "sehr-geheimes-passwort"})[0], 200)

    def test_a_certificate_that_does_not_load_is_never_replaced_by_plain_http(self):
        """The certificate set for the access does not load (the file is gone or damaged): Kontor does not listen at the address
        for other devices at all and says why under Zugang -- it served it over plain http before, without a word."""
        MA = self.MA
        made = []

        class Listener:
            def __init__(self, addr, handler):
                self.addr, self.socket, self.closed = addr, object(), False
                made.append(self)

            def server_close(self):
                self.closed = True

            def serve_forever(self):
                pass
        with mock.patch.object(MA, "_Server", Listener):
            self.app._handler, self.app.remote_listening = object(), None
            with self.assertLogs("kontor", level="ERROR") as cm:
                self.app.start_remote()                                                # (the certificate of the test: no such file)
                self.app.start_remote()                                                # the schedule tries again: said once
        self.assertEqual(len(made), 2); self.assertTrue(all(x.closed for x in made))
        self.assertIsNone(self.app.remote_listening)
        self.assertEqual(len([x for x in cm.output if "Certificate not loaded" in x]), 1, cm.output)
        info = self.app.remote_info()
        self.assertEqual((info["listening"], info["tls"]), (False, True))
        self.assertEqual(info["error"], MA.tr("s_zertifikat_laedt_nicht"))             # Kontor's words -- the raw error only in the log
        self.assertNotIn("Errno", info["error"]); self.assertNotIn("No such file", info["error"])
        self.assertTrue(any("No such file" in x or "Errno" in x for x in cm.output), cm.output)
        # the address not there yet (Tailscale not connected): the page's own line says so -- no error text of the system beside it
        def no_address(addr, handler):
            raise OSError(49, "Can't assign requested address")
        with mock.patch.object(MA, "_Server", no_address), self.assertLogs("kontor", level="ERROR") as cm2:
            self.app.start_remote(); self.app.start_remote()
        self.assertEqual((self.app.remote_listening, self.app.remote_info()["error"], len(cm2.output)), (None, None, 1), cm2.output)
        # without one set (your choice under Zugang): http, as before
        cfg = copy.deepcopy(self.app.config); cfg["ui"]["tls_cert"], cfg["ui"]["tls_key"] = "", ""
        self.app.config = MA.merged_config(cfg)
        with mock.patch.object(MA, "_Server", Listener):
            self.app.start_remote()
        self.assertEqual((self.app.remote_listening, self.app.remote_error, made[-1].closed), (("http", "100.64.1.2"), None, False))
        self.app.remote_listening = None

    def test_what_kontor_entered_is_taken_back_from_an_added_iphone_too(self):
        """Kategorisieren -> Eingetragen: taking back goes at the Mac and from an added iPhone that may change things, with
        Face ID (a session signed in with the password: tests/test_e2e.py)."""
        import fixtures as F
        import test_e2e as E
        from datetime import date
        p, key = self.pair()
        E.MockBridge.state["txs"] += [F.tx("priv.giro", date(2026, 10, 20), -80.0, "Bauhaus", "Werkzeug")]
        E.MockBridge.extra_cats = [("Haushalt", 0, True, {}), ("Werkzeug", 1, False, {})]
        self.addCleanup(setattr, E.MockBridge, "extra_cats", [])
        self.app.do_run(True, False, full=True)
        tid = next(t.id for t in self.app.ledger.txs if t.name == "Bauhaus")
        sets = lambda: [w for b in E.MockBridge.instances for w in b.written if w[0] == "set" and w[2] is not None]
        code, r = self.at_mac("/api/categories/assign", {"ids": [tid], "category": "Haushalt / Werkzeug", "wait": True})
        self.assertEqual((code, r["mm"]["written"]), (200, 1))
        w = self.on_phone(p, "/api/categories/written")[1]
        self.assertEqual(([x["id"] for x in w["items"]], w["local"]), ([tid], True))
        body = {"ids": [tid], "wait": True}
        code, r = self.on_phone(p, "/api/categories/undo", body)
        self.assertEqual((code, r.get("confirm")), (403, "needed"))                    # without Face ID: nothing
        n = len(sets())
        (code, r), _h, _b = self.confirmed(p, key, "/api/categories/undo", body)
        self.assertEqual((code, r.get("undone")), (200, 1), r)
        self.assertEqual(sets()[n:], [("set", tid, F.uid("cat:Unkategorisiert"))])
        self.assertEqual(self.on_phone(p, "/api/categories/written")[1]["items"], [])


class BrowserFaceId(unittest.TestCase):
    """The pages with Chromium's virtual authenticator in place of Face ID: the Mac shows the QR code's link, the iPhone adds
    itself with it, a change goes through only confirmed (refused when Face ID fails), signing in again with Face ID, and a
    device removed at the Mac is signed out. The iPhone's page runs on http://localhost (a secure context, as https is for
    the real one), its requests counted as from another device over https (patched; the checks behind are the real ones)."""

    def test_pairing_and_a_confirmed_change(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright missing")
        import service as MA
        import fixtures as F
        import test_e2e as E
        d = tempfile.mkdtemp(prefix="kontor-pkb-")
        store = F.new_store(d)
        cfg = E.config_for_test(os.path.join(d, "Belege"))
        cfg["ui"] = dict(cfg.get("ui") or {}, bind="100.64.1.2", tls_cert="/tmp/tls/%s.crt" % RP, tls_key="/tmp/tls/%s.key" % RP, port=PORT)
        store.save("config.json", cfg)
        store.save("state.json", dict(E.ALL_NEW))
        E.reset_mock()
        E.patch_today()
        app = MA.App(store, d, bridge_factory=E.MockBridge)
        app.tailscale = lambda fresh=False: {"found": False}
        srv = ThreadingHTTPServer(("127.0.0.1", 0), MA.make_handler(app))
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        app.passkey_site = lambda: ("localhost", "http://localhost:%d" % port)
        remote = [False]
        orig = (MA.auth.is_loopback, MA.tls_connection)
        MA.auth.is_loopback = lambda addr: not remote[0] and addr in ("127.0.0.1", "::1", "localhost")
        MA.tls_connection = lambda conn: remote[0]
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                mac = b.new_page(viewport={"width": 1360, "height": 900})
                mac.goto("http://127.0.0.1:%d/" % port)
                mac.wait_for_selector("#login-pw")
                mac.fill("#login-pw", "sehr-geheimes-passwort"); mac.fill("#login-pw2", "sehr-geheimes-passwort"); mac.click("#login-btn")
                mac.wait_for_selector("#shell:not(.hidden)")
                mac.goto("http://127.0.0.1:%d/#settings/access" % port)
                mac.wait_for_selector("#dev-add:not([disabled])")
                # switched on, but the address is not there (yet): the page's own line -- or Kontor's reason in its place, never
                # both at once and never an error text of the system
                warn = "[data-ex='settings.access.iphone'] .banner.warn"
                self.assertEqual(mac.inner_text(warn).strip(), mac.evaluate("() => t('fern_an_wartet')"))
                app.remote_error = MA.tr("s_zertifikat_laedt_nicht")
                mac.reload(); mac.wait_for_selector("#dev-add:not([disabled])")
                self.assertEqual(mac.inner_text(warn).strip(), MA.tr("s_zertifikat_laedt_nicht"))
                app.remote_error = None
                # "Nur mit Face ID": no iPhone added and never set -- off and not to be switched on; set by hand (the iPhone
                # lost and removed) it is shown as on, with what that means, and the Mac can switch it off
                self.assertEqual((mac.is_checked("#fz-pkonly"), mac.is_disabled("#fz-pkonly"), mac.query_selector("#fz-pkonly-note")), (False, True, None))
                app.devices.set_passkey_only(True)
                mac.reload(); mac.wait_for_selector("#fz-pkonly:not([disabled])")
                self.assertTrue(mac.is_checked("#fz-pkonly"))
                self.assertEqual(mac.inner_text("#fz-pkonly-note").strip(), mac.evaluate("() => t('pk_nur_ohne_geraet')"))
                mac.uncheck("#fz-pkonly")
                mac.wait_for_selector("#fz-pkonly[disabled]")
                self.assertFalse(app.devices.passkey_only()); self.assertFalse(mac.is_checked("#fz-pkonly"))
                self.assertIsNone(mac.query_selector("#fz-pkonly-note"))
                app.devices._update(lambda doc: doc.pop("passkey_only", None))            # (as never set, for what follows)
                mac.wait_for_selector("#dev-add:not([disabled])")
                mac.click("#dev-add")
                mac.wait_for_selector(".pair-card .qr svg path")
                url = mac.get_attribute("#pair-copy", "data-url")
                self.assertIn("#pair=", url)
                token = url.split("#pair=")[1]
                self.assertIsNone(mac.query_selector("#pair-changes, #fz-modus"))          # who may change: only the tick in the list, nothing for all
                mac.close()
                remote[0] = True
                ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
                ctx.add_init_script("localStorage.setItem('kontor.testRemote', '1')")
                ctx.add_init_script(SignInPaths.COUNT)
                phone = ctx.new_page()
                cdp = ctx.new_cdp_session(phone)
                cdp.send("WebAuthn.enable")
                auth = cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {"protocol": "ctap2", "transport": "internal", "hasResidentKey": True,
                                                                                  "hasUserVerification": True, "isUserVerified": True,
                                                                                  "automaticPresenceSimulation": True}})["authenticatorId"]
                phone.goto("http://localhost:%d/#pair=%s" % (port, token))
                phone.wait_for_selector("#pair-form:not(.hidden)")
                self.assertNotIn("pair=", phone.url)                                      # the link is out of the address at once
                phone.fill("#pair-name", "Testgerät"); phone.fill("#pair-pw", "sehr-geheimes-passwort"); phone.click("#pair-btn")
                phone.wait_for_selector("#shell:not(.hidden)", timeout=30000)
                self.assertEqual([(x["name"], x["changes"]) for x in app.devices.all()], [("Testgerät", False)])      # a new iPhone only looks ...
                phone.wait_for_function("() => S.STATUS && S.STATUS.read_only === true && S.STATUS.read_only_why === 'device'")
                app.devices.set_changes(app.devices.all()[0]["id"], True)                 # ... until ticked "Ändern" at the Mac
                phone.reload(); phone.wait_for_selector("#shell:not(.hidden)", timeout=30000)
                self.assertTrue(app.remote_changes()); self.assertEqual(app.devices_changing(), 1)
                phone.wait_for_function("() => S.STATUS && S.STATUS.confirm === true")
                # a change: Face ID (the virtual authenticator) for exactly this request, then it is taken
                import categorize
                done = lambda: categorize.load(store).get("rule_done") or []
                got = phone.evaluate("() => api('/api/categories/proposals', {done_items: 'test-a'}).then(r => r.ok, e => 'error: ' + e.message)")
                self.assertEqual(got, True)
                self.assertEqual(done(), ["test-a"])
                # a document linked from the iPhone: a file of its own (iCloud Drive) chosen -- its name, size and SHA-256 sent,
                # confirmed with Face ID, the same file of the Mac linked
                home = tempfile.mkdtemp(prefix="kontor-home-")
                mine = os.path.join(home, "Library", "Mobile Documents", "com~apple~CloudDocs", "Mietvertrag.pdf")
                os.makedirs(os.path.dirname(mine))
                with open(mine, "wb") as f:
                    f.write(b"%PDF-1.4 erfunden " * 300)
                with mock.patch.dict(os.environ, {"HOME": home}), mock.patch.object(MA.doc_links, "spotlight", lambda name, size: [mine]):
                    pid = phone.evaluate("() => api('/api/properties', {action: 'create', name: 'Haus'}).then(async r => { S.CFG = await api('/api/config'); return r.property.id; })")
                    phone.evaluate("id => { location.hash = '#properties/' + id; }", pid)
                    phone.click(".tabs button[data-t='documents']")
                    phone.wait_for_selector("#doc-datei", state="attached")
                    self.assertTrue(phone.is_disabled("#doc-add")); self.assertIsNone(phone.query_selector("#doc-pfad"))   # (no path on the Mac from there)
                    phone.set_input_files("#doc-datei", mine)
                    self.assertEqual((phone.inner_text("#doc-name"), phone.input_value("#doc-titel"), phone.is_disabled("#doc-add")), ("Mietvertrag.pdf", "Mietvertrag", False))
                    phone.click("#doc-add")
                    phone.wait_for_selector(".doc-rows .doc")
                    self.assertEqual([(x["title"], x["path"], x["sha"]) for x in app.config["real_estate"][-1]["documents"]],
                                     [("Mietvertrag", os.path.realpath(mine), hashlib.sha256(b"%PDF-1.4 erfunden " * 300).hexdigest())])
                shutil.rmtree(home, True)
                # booking by itself is a setting like any other (switched from an added iPhone with Face ID, as at the Mac);
                # a backup made here says that it goes without the assistant's memory
                phone.evaluate("() => { location.hash = '#accounts/rules'; }")
                phone.wait_for_selector("#auto-book", state="attached")               # (the switch draws its own knob over it)
                self.assertFalse(phone.is_disabled("#auto-book"))
                self.assertNotIn(phone.evaluate("() => t('nur_am_mac_klammer')"), phone.inner_text("[data-ex='accounts.rules.auto']"))
                phone.evaluate("() => { location.hash = '#settings/backup'; }")
                phone.wait_for_selector("#bk-save")
                self.assertIn(phone.evaluate("() => t('sicherung_ohne_gedaechtnis')"), phone.inner_text("[data-ex='settings.backup.backup']"))
                # what the assistant remembers: here too once it may answer from the iPhone -- changed with Face ID; its switch, taking
                # the notes along and reading them in only at the Mac; without that right only the line that it is set up there
                phone.evaluate("() => { location.hash = '#settings/assistant'; }")
                phone.wait_for_selector("[data-ex='settings.assistant'] .note")
                self.assertIsNone(phone.query_selector("#as-mem-list"))
                app.assistant.set({"rights": {"remote": True}})
                app.assistant.memory_do({"action": "add", "text": "Ziel: weniger Fixkosten"})
                phone.evaluate("() => route()")
                phone.wait_for_selector("#as-mem-list .as-mem-it")
                self.assertEqual(phone.evaluate("() => ['#as-mem', '#as-mem-export', '#as-mem-import', '#as-mem-all'].map(x => !!$(x))"), [False, False, False, True])
                phone.fill("#as-mem-new", "Neues Dach erst 2030"); phone.click("#as-mem-add")
                phone.wait_for_function("() => $$('#as-mem-list .as-mem-it').length === 2")
                phone.click("#as-mem-list .as-mem-it:has-text('Neues Dach') .as-mem-pin")
                phone.wait_for_selector("#as-mem-list .as-mem-pin.on")
                self.assertEqual(sorted((x["text"], x["pinned"]) for x in app.assistant.memory_list({})["items"]),
                                 [("Neues Dach erst 2030", True), ("Ziel: weniger Fixkosten", False)])
                app.devices.set_changes(app.devices.all()[0]["id"], False)                # (an iPhone that may only look: the notes, no buttons)
                phone.evaluate("async () => { S.STATUS = await api('/api/status'); await route(); }")
                phone.wait_for_selector(".as-mem.ro .as-mem-it")
                self.assertEqual(phone.evaluate("() => [$$('.as-mem-it').length, $$('.as-mem button').length, !!$('#as-mem-new')]"), [2, 0, False])
                app.devices.set_changes(app.devices.all()[0]["id"], True)
                phone.evaluate("async () => { S.STATUS = await api('/api/status'); await route(); }")
                # Face ID fails: refused at once, the page offers a tap (Safari wants one) -- cancelled, nothing changes
                cdp.send("WebAuthn.setUserVerified", {"authenticatorId": auth, "isUserVerified": False})
                phone.evaluate("() => { window.__r = api('/api/categories/proposals', {done_items: 'test-b'}).then(r => 'taken', e => 'refused: ' + e.message); }")
                phone.wait_for_selector("#pk-tap button[data-a='no']")
                phone.click("#pk-tap button[data-a='no']")
                phone.wait_for_function("() => window.__r && true")
                self.assertTrue(phone.evaluate("() => window.__r").startswith("refused"))
                self.assertEqual(done(), ["test-a"])
                # a change waiting for its Face ID ("Mit Face ID bestätigen?" open) when Kontor is locked elsewhere: the question
                # goes with the lock, nothing is taken, no note over the sign-in -- and the sign-in does not ask beside it
                phone.evaluate("() => { window.__r = api('/api/categories/proposals', {done_items: 'test-c'}).then(r => 'taken', e => 'refused: ' + e.message); }")
                phone.wait_for_selector("#pk-tap button[data-a='no']")
                asks = phone.evaluate("() => __pk.asks")
                app.sessions.drop_all()
                phone.evaluate("() => api('/api/status').catch(() => null)")
                phone.wait_for_selector("#fid-box:not(.hidden)")
                self.assertTrue(phone.evaluate("() => window.__r").startswith("refused"))
                phone.wait_for_timeout(500)
                self.assertEqual(phone.evaluate("() => [!!$('#pk-tap'), __pk.asks, __pk.most, PK.calls, PK.pending, $('#toast').classList.contains('hidden')]"),
                                 [False, asks, 1, 0, False, True])
                self.assertEqual(done(), ["test-a"])
                cdp.send("WebAuthn.setUserVerified", {"authenticatorId": auth, "isUserVerified": True})
                # "Nur mit Face ID" switched off at the Mac while this page was signed in, then locked there: the sign-in as the
                # service says now -- "Stattdessen Passwort eingeben" there (the page knew it as on from its own sign-in: the
                # password only after a switch to another app; night of 3.18.97) -- and Face ID not asked a second time for it
                self.assertFalse(phone.is_visible("#fid-pw"))
                phone.click("#fid-btn")
                phone.wait_for_selector("#shell:not(.hidden)")
                app.devices.set_passkey_only(False)
                cdp.send("WebAuthn.setUserVerified", {"authenticatorId": auth, "isUserVerified": False})      # (asked by itself: turned down)
                asks = phone.evaluate("() => __pk.asks")
                app.sessions.drop_all()
                phone.evaluate("() => api('/api/status').catch(() => null)")
                phone.wait_for_selector("#fid-pw", state="visible")
                phone.wait_for_function("() => !PK.pending && PK.calls === 0")
                phone.wait_for_timeout(500)
                self.assertLessEqual(phone.evaluate("() => __pk.asks") - asks, 1)
                cdp.send("WebAuthn.setUserVerified", {"authenticatorId": auth, "isUserVerified": True})
                phone.click("#fid-pw")
                phone.wait_for_selector("#login-pw", state="visible")
                phone.click("#fid-instead")
                phone.wait_for_selector("#shell:not(.hidden)")
                app.devices.set_passkey_only(True)
                # locked on purpose, then signed in again with Face ID -- not asked at once after the lock, its button asks
                phone.evaluate("() => lockNow()")
                phone.wait_for_selector("#fid-box:not(.hidden)")
                self.assertFalse(phone.is_visible("#login-pw"))                            # only Face ID once a device is added
                phone.wait_for_timeout(600)
                self.assertTrue(phone.evaluate("() => !PK.pending && !$('#login').classList.contains('hidden')"))
                phone.click("#fid-btn")
                phone.wait_for_selector("#shell:not(.hidden)")
                # Kontor opened (locked meanwhile): Face ID at once, without a tap
                opened_locked(phone, app)
                phone.wait_for_selector("#shell:not(.hidden)", timeout=30000)
                # turned down when asked by itself: the page says nothing and offers no window of its own (#pk-tap) -- the
                # sign-in stays; coming back to Kontor (another app in between) asks again
                cdp.send("WebAuthn.setUserVerified", {"authenticatorId": auth, "isUserVerified": False})
                opened_locked(phone, app)
                phone.wait_for_selector("#fid-box:not(.hidden)")
                phone.wait_for_function("() => PK.asked && !PK.pending")
                self.assertEqual((phone.query_selector("#pk-tap"), phone.inner_text("#login-err").strip()), (None, ""))
                self.assertFalse(phone.is_visible("#shell"))
                cdp.send("WebAuthn.setUserVerified", {"authenticatorId": auth, "isUserVerified": True})
                phone.wait_for_timeout(2500)                                               # (REVAL: the last look at the session longer ago)
                phone.evaluate("""() => { const away = v => { Object.defineProperty(document, 'hidden', {value: v, configurable: true});
                                                              document.dispatchEvent(new Event('visibilitychange')); };
                                         away(true); delete document.hidden; away(false); }""")
                phone.wait_for_selector("#shell:not(.hidden)", timeout=30000)
                # the symbol asks as its button does
                phone.evaluate("() => lockNow()")
                phone.wait_for_selector("#fid-box:not(.hidden)")
                phone.click("#fid-box .tid-icon")
                phone.wait_for_selector("#shell:not(.hidden)")
                # removed at the Mac: signed out with its next request
                remote[0] = False
                did = app.devices.all()[0]["id"]
                app.devices.remove(did); app.sessions.drop_device(did)
                remote[0] = True
                phone.evaluate("() => api('/api/status').catch(() => null)")
                phone.wait_for_selector("#login:not(.hidden)")
                b.close()
        finally:
            MA.auth.is_loopback, MA.tls_connection = orig
            srv.shutdown(); srv.server_close()
            shutil.rmtree(d, ignore_errors=True)


    def test_setup_while_tailscale_is_looked_at(self):
        """Right after a start (the first look at Tailscale on its way): the page asks for the password as always -- no note
        about Tailscale -- and the password set goes through at once (Kontor works without Tailscale)."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright missing")
        import service as MA
        import fixtures as F
        import test_e2e as E
        d = tempfile.mkdtemp(prefix="kontor-pkc-")
        store = F.new_store(d)
        store.save("config.json", E.config_for_test(os.path.join(d, "Belege")))
        store.save("state.json", dict(E.ALL_NEW))
        E.reset_mock()
        E.patch_today()
        app = MA.App(store, d, bridge_factory=E.MockBridge)
        app.tailscale = lambda fresh=False: {"found": False}
        app.__dict__.pop("_exposure", None); app.__dict__["_exposure_running"] = True      # the first look: on its way
        wait, MA.EXPOSURE_WAIT = MA.EXPOSURE_WAIT, 0.05
        srv = ThreadingHTTPServer(("127.0.0.1", 0), MA.make_handler(app))
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                pg = b.new_page(viewport={"width": 1360, "height": 900})
                pg.goto("http://127.0.0.1:%d/" % port)
                pg.wait_for_selector("#login-pw2")
                self.assertEqual(pg.inner_text("#login-err").strip(), "")
                pg.fill("#login-pw", "sehr-geheimes-passwort"); pg.fill("#login-pw2", "sehr-geheimes-passwort"); pg.click("#login-btn")
                pg.wait_for_selector("#shell:not(.hidden)", timeout=15000)                     # it goes: Kontor works without Tailscale
                b.close()
        finally:
            MA.EXPOSURE_WAIT = wait
            srv.shutdown(); srv.server_close()
            shutil.rmtree(d, ignore_errors=True)


# walks a night found -- once fixed, walked on every push: night of 3.18.97, "Nur mit Face ID" switched off at the Mac after the
# iPhone signed in, then locked there -- the sign-in still without "Stattdessen Passwort eingeben"
FOUND_SIGN_IN = [517482454]


def opened_locked(page, app):
    """Kontor opened anew, locked while it was closed: the page is left first. Locked while it still loads, an answer on its way tells it so,
    it asks Face ID by itself and is signed in again before it is loaded anew -- then rightly nobody is asked (one walk in fifty)."""
    url = page.url
    page.goto(url.split("#")[0].rstrip("/") + "/icon.svg")
    app.sessions.drop_all()
    page.goto(url)


class SignInPaths(unittest.TestCase):
    """Signing in on an added iPhone, walked at random (each push two fixed cases, at night as many as fit: nightly.yml): Kontor
    opened anew, locked on purpose, another app in between, the window coming to the front, the button, the symbol, "Stattdessen
    Passwort eingeben" and back, Face ID given or turned down, "Nur mit Face ID" on or off, locked elsewhere (at the Mac), a
    change confirmed with Face ID (where the iPhone may change) -- turned down, its "Mit Face ID bestätigen?" taken, left or
    locked away. After each step Face ID was asked exactly as often as it should be -- by itself on opening, on coming back and
    when locked elsewhere (once each time), never right after a lock on purpose, never beside a change's Face ID, never twice at
    once, never in a loop; asked by itself and turned down, the page says nothing and offers no window of its own; asked by a
    tap and turned down, it says so (Chromium refuses at once: Kontor's own "Mit Face ID bestätigen?" comes, taken or not);
    given, Kontor is open; nothing over the sign-in; no script error. A failure names its case and every step:
    KONTOR_FUZZ_SEED=<number> walks it again (python3 -m pytest -q tests/test_passkeys.py -k sign_in_paths)."""

    # every request to the system for a passkey counted in the page (__pk): how many, how many at once at most
    COUNT = r"""(() => { const c = navigator.credentials; if (!c) return; const get = c.get.bind(c); window.__pk = {asks: 0, now: 0, most: 0};
      c.get = o => { __pk.asks++; __pk.now++; __pk.most = Math.max(__pk.most, __pk.now); return get(o).finally(() => { __pk.now--; }); }; })()"""
    AWAY = r"""() => { const v = h => { Object.defineProperty(document, 'hidden', {value: h, configurable: true}); document.dispatchEvent(new Event('visibilitychange')); };
      v(true); delete document.hidden; v(false); }"""
    SETTLED = r"""([n, open]) => window.__pk && __pk.asks >= n && __pk.now === 0 && typeof PK === 'object' && !PK.pending
      && !$((open ? '#shell' : '#login')).classList.contains('hidden')"""

    def test_random_sign_in_paths(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright missing")
        import service as MA
        import fixtures as F
        with sync_playwright() as p:
            b = p.chromium.launch()
            try:
                for seed in F.fuzz_seeds("Anmeldung vom iPhone", "KONTOR_CLICK_SEEDS", 2, FOUND_SIGN_IN):
                    with self.subTest(seed=seed), F.case(seed):
                        log = []
                        try:
                            self.walk(b, MA, F, seed, log)
                        except Exception as e:
                            raise AssertionError("seed %d: %s\nWeg:\n  %s" % (seed, e, "\n  ".join(log))) from e
            finally:
                b.close()

    def walk(self, b, MA, F, seed, log):
        import test_e2e as E
        rnd = random.Random(seed)
        d = tempfile.mkdtemp(prefix="kontor-pkw-")
        store = F.new_store(d)
        cfg = E.config_for_test(os.path.join(d, "Belege"))
        cfg["ui"] = dict(cfg.get("ui") or {}, bind="100.64.1.2", tls_cert="/tmp/tls/%s.crt" % RP, tls_key="/tmp/tls/%s.key" % RP, port=PORT)
        store.save("config.json", cfg)
        store.save("state.json", dict(E.ALL_NEW))
        E.reset_mock()
        E.patch_today()
        app = MA.App(store, d, bridge_factory=E.MockBridge)
        app.tailscale = lambda fresh=False: {"found": False}
        srv = ThreadingHTTPServer(("127.0.0.1", 0), MA.make_handler(app))
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        app.passkey_site = lambda: ("localhost", "http://localhost:%d" % port)
        remote = [False]
        orig = (MA.auth.is_loopback, MA.tls_connection)
        MA.auth.is_loopback = lambda addr: not remote[0] and addr in ("127.0.0.1", "::1", "localhost")
        MA.tls_connection = lambda conn: remote[0]
        ctx = None
        try:
            # at the Mac: the password, then the link to add an iPhone
            mac = b.new_page(viewport={"width": 1360, "height": 900})
            mac.goto("http://127.0.0.1:%d/" % port)
            mac.wait_for_selector("#login-pw")
            mac.fill("#login-pw", "sehr-geheimes-passwort"); mac.fill("#login-pw2", "sehr-geheimes-passwort"); mac.click("#login-btn")
            mac.wait_for_selector("#shell:not(.hidden)")
            mac.goto("http://127.0.0.1:%d/#settings/access" % port)
            mac.wait_for_selector("#dev-add:not([disabled])")
            mac.click("#dev-add")
            mac.wait_for_selector(".pair-card .qr svg path")
            token = mac.get_attribute("#pair-copy", "data-url").split("#pair=")[1]
            mac.close()
            # the iPhone: added, signed in
            remote[0] = True
            ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
            ctx.add_init_script("localStorage.setItem('kontor.testRemote', '1')")
            ctx.add_init_script(self.COUNT)
            phone = ctx.new_page()
            errors = []
            phone.on("pageerror", lambda e: errors.append(str(e)))
            cdp = ctx.new_cdp_session(phone)
            cdp.send("WebAuthn.enable")
            auth = cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {"protocol": "ctap2", "transport": "internal", "hasResidentKey": True,
                                                                              "hasUserVerification": True, "isUserVerified": True,
                                                                              "automaticPresenceSimulation": True}})["authenticatorId"]
            phone.goto("http://localhost:%d/#pair=%s" % (port, token))
            phone.wait_for_selector("#pair-form:not(.hidden)")
            phone.fill("#pair-name", "Testgerät"); phone.fill("#pair-pw", "sehr-geheimes-passwort"); phone.click("#pair-btn")
            phone.wait_for_selector("#shell:not(.hidden)", timeout=30000)
            pk_only = rnd.random() < 0.5
            if not pk_only:
                app.devices.set_passkey_only(False)          # (as switched off at the Mac: "Stattdessen Passwort eingeben" there)
            changes = rnd.random() < 0.5
            if changes:                                      # ticked "Ändern" at the Mac: each change with Face ID
                app.devices.set_changes(app.devices.all()[0]["id"], True)
                phone.reload(); phone.wait_for_selector("#shell:not(.hidden)", timeout=30000)
                phone.wait_for_function("() => S.STATUS && S.STATUS.confirm === true")
            log.append("Nur mit Face ID: %s, Ändern: %s" % ("an" if pk_only else "aus", "ja" if changes else "nein"))
            abort = phone.evaluate("() => t('pk_abgebrochen')")
            # the page as it should be: open, the password form, Face ID given, the line below the sign-in, asked since in view
            m = {"open": True, "pw": False, "uv": True, "err": "", "asked": False}
            # at most 8 steps: each asks for a sign-in challenge at most once, and the service gives 10 a minute to an address
            for step in range(rnd.randint(3, 8)):
                if m["open"]:
                    what = rnd.choice(["lock", "lock", "reopen", "away", "focus", "uv", "elsewhere"] + (["change", "change"] if changes else []))
                elif m["pw"]:
                    what = rnd.choice(["reopen", "away", "focus", "uv", "back", "back"])
                else:
                    what = rnd.choice(["reopen", "away", "focus", "uv", "button", "icon"] + ([] if pk_only else ["pw"]))
                base = phone.evaluate("() => window.__pk ? __pk.asks : 0")
                ask = None                                   # "auto": asked by itself; "tap": asked by a tap
                extra = 0                                    # Face ID asked for a change
                log.append("%d. %s (%s, Face ID %s%s)" % (step + 1, what, "offen" if m["open"] else "Passwort" if m["pw"] else "Anmeldung",
                                                          "gegeben" if m["uv"] else "abgelehnt", ", schon gefragt" if m["asked"] else ""))
                # by itself only where its button stands, not asked since in view: the sign-in drawn (opened, locked) or come back
                auto = lambda: "auto" if not m["open"] and not m["pw"] and not m["asked"] else None
                if what == "lock":                           # locked on purpose: not asked at once
                    phone.evaluate("() => lockNow()")
                    m.update(open=False, err="", asked=True)
                elif what == "reopen":                       # Kontor opened anew (locked meanwhile): asked by itself
                    if m["open"]:
                        opened_locked(phone, app)
                    else:
                        phone.reload()
                    base = 0
                    m.update(open=False, pw=False, err="", asked=False)
                    ask = auto()
                elif what == "elsewhere":                    # locked at the Mac, seen with the page's next request: asked by itself
                    app.sessions.drop_all()
                    phone.evaluate("() => api('/api/status').catch(() => null)")
                    m.update(open=False, err="")
                    ask = auto()
                elif what in ("away", "focus"):              # another app in between, then back / only to the front again
                    # (the last look at the session longer ago than revalidate waits, the last answer than a window closing takes)
                    phone.wait_for_function("() => typeof REVAL === 'number' && Date.now() - REVAL > 2200 && Date.now() - PK.ended > 1700", timeout=10000)
                    if what == "away":
                        phone.evaluate(self.AWAY)
                        m["asked"] = False
                    else:
                        phone.evaluate("() => window.dispatchEvent(new Event('focus'))")
                    ask = auto()
                elif what == "uv":
                    m["uv"] = not m["uv"]
                    cdp.send("WebAuthn.setUserVerified", {"authenticatorId": auth, "isUserVerified": m["uv"]})
                elif what in ("button", "icon"):
                    phone.click("#fid-btn" if what == "button" else "#fid-box .tid-icon")
                    ask = "tap"
                elif what == "pw":
                    phone.click("#fid-pw")
                    m.update(pw=True, err="")
                elif what == "back":                         # "Mit Face ID anmelden" below the password: asks at once
                    phone.click("#fid-instead")
                    m.update(pw=False, err="")
                    ask = "tap"
                elif what == "change":                       # a change from here: Face ID for it
                    phone.evaluate("() => { window.__c = api('/api/categories/proposals', {done_items: 'walk-%d'}).then(r => 'taken', e => 'refused'); }" % step)
                    extra = 1
                    if not m["uv"]:                          # refused at once: Kontor's own window -- taken, left, or locked away
                        phone.wait_for_selector("#pk-tap button[data-a='no']", timeout=15000)
                        how = rnd.choice(["go", "no", "lock"])
                        log.append("   Mit Face ID bestätigen? %s" % {"go": "ja", "no": "abbrechen", "lock": "offen, am Mac gesperrt"}[how])
                        if how == "lock":                    # the question goes with the lock, the sign-in does not ask beside it
                            app.sessions.drop_all()
                            phone.evaluate("() => api('/api/status').catch(() => null)")
                            m.update(open=False, err="")
                        else:
                            phone.click("#pk-tap button[data-a='%s']" % how)
                            extra += 1 if how == "go" else 0
                    got_c = phone.evaluate("() => window.__c")
                    self.assertEqual(got_c, "taken" if m["uv"] else "refused", "the change of step %d" % (step + 1))
                n = (1 if ask else 0) + extra
                if ask:
                    m["asked"] = True
                if ask and m["uv"]:
                    m.update(open=True, err="", asked=False)
                elif ask == "auto":
                    m["err"] = ""
                elif ask == "tap":                           # refused at once: Kontor's own window, taken or not
                    phone.wait_for_selector("#pk-tap button[data-a='no']", timeout=15000)
                    go = rnd.random() < 0.5
                    log.append("   Mit Face ID bestätigen? %s" % ("ja" if go else "abbrechen"))
                    phone.click("#pk-tap button[data-a='%s']" % ("go" if go else "no"))
                    n += 1 if go else 0
                    m["err"] = abort
                phone.wait_for_function(self.SETTLED, arg=[base + n, m["open"]], timeout=30000)
                phone.wait_for_timeout(400)                  # (nothing more comes after it: no second request, no loop)
                got = phone.evaluate("""() => ({asks: __pk.asks, most: __pk.most, tap: !!$('#pk-tap'), err: $('#login-err').textContent.trim(),
                                              open: !$('#shell').classList.contains('hidden'), pw: !$('#login-form').classList.contains('hidden'),
                                              pending: PK.pending || PK.calls > 0, asked: PK.asked,
                                              note: !$('#shell').classList.contains('hidden') || $('#toast').classList.contains('hidden')})""")
                want = {"asks": base + n, "most": min(got["most"], 1), "tap": False, "err": got["err"] if m["open"] else m["err"],
                        "open": m["open"], "pw": False if m["open"] else m["pw"], "pending": False, "asked": m["asked"], "note": True}
                if got["open"]:
                    got["pw"] = False
                self.assertEqual(got, want, "after step %d (%s)" % (step + 1, what))
                self.assertEqual(errors, [])
        finally:
            if ctx is not None:
                ctx.close()
            MA.auth.is_loopback, MA.tls_connection = orig
            srv.shutdown(); srv.server_close()
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
