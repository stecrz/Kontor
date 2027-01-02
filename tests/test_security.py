"""Security regressions (all with made-up data): the idle lock with the page open, the data key (key file, renewal, Touch ID,
the terminal), links in the receipts folder that point elsewhere -- and the ways out of the program (which parts can open a
connection, to which hosts, which other programs they start)."""
import ast
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import urlparse
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import program  # noqa: E402

import auth      # noqa: E402
import storage   # noqa: E402
from receipts import Belege   # noqa: E402


class IdleLock(unittest.TestCase):
    """A request the page makes on its own (status every 30 s) checks the session without counting as activity."""

    def setUp(self):
        self.now = [1000.0]
        self._time = auth.time.time
        auth.time.time = lambda: self.now[0]

    def tearDown(self):
        auth.time.time = self._time

    def test_background_requests_do_not_keep_it_open(self):
        s = auth.Sessions(idle_minutes=15, max_hours=12)
        a, b = s.create("127.0.0.1", "password"), s.create("100.64.0.2", "password")
        for _ in range(29):                              # 14.5 minutes of status polls, nobody touches the page
            self.now[0] += 30
            self.assertIsNotNone(s.get(a["token"], touch=False))
        self.assertIsNotNone(s.get(b["token"]))          # another device in use: its own session
        self.now[0] += 60
        self.assertIsNone(s.get(a["token"], touch=False))     # 15.5 minutes without activity: locked
        self.assertIsNotNone(s.get(b["token"]))               # the other one stays

    def test_activity_keeps_it_open_but_not_beyond_the_limit(self):
        s = auth.Sessions(idle_minutes=15, max_hours=12)
        a = s.create("127.0.0.1", "password")
        for _ in range(12 * 6 - 1):                      # someone at work: a click every 10 minutes for almost 12 hours
            self.now[0] += 600
            self.assertIsNotNone(s.get(a["token"]))
        self.now[0] += 1200
        self.assertIsNone(s.get(a["token"]))             # the absolute limit holds


class FakeEnclave:
    """A made-up Secure Enclave for auth.touchid_* (never the real one): a key per handle; it unwraps only while confirm is
    True (Touch ID or the Mac's password confirmed in the macOS window)."""

    def __init__(self):
        self.by_handle, self.by_pub, self.confirm, self.asked, self.windows = {}, {}, True, 0, []

    def new_key(self):
        import base64
        import hashlib
        sec = os.urandom(32)
        handle, pub = base64.b64encode(os.urandom(24)).decode(), base64.b64encode(hashlib.sha256(sec).digest()).decode()
        self.by_handle[handle], self.by_pub[pub] = sec, sec
        return handle, pub

    def _kek(self, sec, eph, salt):
        import hashlib
        import hmac
        return hmac.new(sec, (eph + salt).encode(), hashlib.sha256).digest()

    def seal(self, pub, salt):
        import base64
        sec = self.by_pub.get(pub)
        if sec is None:
            return None
        eph = base64.b64encode(os.urandom(33)).decode()
        return eph, self._kek(sec, eph, salt)

    def unseal(self, se, eph, salt, reason="", tid=""):
        self.asked += 1
        self.windows.append((reason, tid))               # what the macOS window says, for which request of the sign-in page
        sec = self.by_handle.get(se)
        return self._kek(sec, eph, salt) if self.confirm and sec is not None else None

    def patches(self):
        return [mock.patch.object(auth, "touchid_available", return_value=True), mock.patch.object(auth, "_helper_current", return_value=True),
                mock.patch.object(auth, "touchid_new_key", self.new_key),
                mock.patch.object(auth, "touchid_seal", self.seal), mock.patch.object(auth, "touchid_unseal", self.unseal)]


class SecretsStayInside(unittest.TestCase):
    """The secret openssl encrypts with never in its environment (other programs of this user read that, `ps -E`) -- a pipe; and
    the key Touch ID releases reaches Kontor wrapped for that one request, even though it passes a file."""

    def test_openssl_gets_the_secret_over_a_pipe(self):
        seen, real = [], storage.subprocess.run

        def watch(cmd, **kw):
            seen.append((cmd, dict(kw.get("env") or {}), kw.get("pass_fds")))
            return real(cmd, **kw)
        key = os.urandom(32)
        with mock.patch.object(storage.subprocess, "run", watch), mock.patch.object(storage, "_PASS", None):
            blob = storage.encrypt(key, b"geheim")
            self.assertEqual(storage.decrypt(key, blob), b"geheim")
            self.assertEqual(storage._PASS, "fd")
        enc_secret = storage._subkeys(key)[0]
        for cmd, env, fds in seen:
            self.assertNotIn(enc_secret, " ".join(cmd)); self.assertNotIn(enc_secret, env.values())
        work = [x for x in seen if x[2]]
        self.assertTrue(work and all(c[-1].startswith("fd:") for c, _, _ in work[-2:]))
        # the old way still opens what the pipe wrote and the other way round (the same secret)
        with mock.patch.object(storage, "_PASS", "env"):
            self.assertEqual(storage.decrypt(key, blob), b"geheim")
            old = storage.encrypt(key, b"alt")
        self.assertEqual(storage.decrypt(key, old), b"alt")
        # an openssl that cannot read a pipe: the environment, as before (found out with a made-up secret)
        def no_fd(cmd, **kw):
            if any(str(a).startswith("fd:") for a in cmd):
                return subprocess.CompletedProcess(cmd, 1, b"", b"bad option")
            return real(cmd, **kw)
        with mock.patch.object(storage.subprocess, "run", no_fd), mock.patch.object(storage, "_PASS", None):
            self.assertEqual(storage.decrypt(key, storage.encrypt(key, b"x")), b"x")
            self.assertEqual(storage._PASS, "env")

    def test_x25519_and_hkdf(self):
        nine = (9).to_bytes(32, "little")                # RFC 7748 6.1, RFC 5869 A.1
        a = bytes.fromhex("77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a")
        b = bytes.fromhex("5dab087e624a8a4b79e17f8b83800ee66f3bb1292618b6fd1c2f8b27ff88e0eb")
        self.assertEqual(auth._x25519(a, nine).hex(), "8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a")
        self.assertEqual(auth._x25519(b, nine).hex(), "de9edb7d7b7dc1b4d35b61c2ece435373f8343c85b78674dadfc7e146f882b4f")
        self.assertEqual(auth._x25519(a, auth._x25519(b, nine)).hex(), "4a5d9d5ba4ce2de1728e3bf480350f25e07e21c947d19e3376f09b3c1e161742")
        self.assertEqual(auth._x25519(nine, nine).hex(), "422c8e7a6227d7bca1350b3e2bb7279f7897b87bb6854b783c60e80311ae3079")
        self.assertEqual(auth._hkdf(bytes.fromhex("0b" * 22), bytes.fromhex("000102030405060708090a0b0c"), bytes.fromhex("f0f1f2f3f4f5f6f7f8f9"), 42).hex(),
                         "3cb25f25faacd57a90434f64d0362f2a2d2d0a90cf1a5a4c5db02d56ecc4c5bf34007208d5b887185865")

    def helper_answer(self, kek, theirs_pub, nonce, tamper=False):
        """What touchid.swift --unseal prints, done the same way here."""
        import base64
        import hashlib
        import hmac
        mine = os.urandom(32)
        okm = auth._hkdf(auth._x25519(mine, theirs_pub), nonce.encode(), auth._TRANSPORT_INFO, 64)
        ct = bytes(x ^ y for x, y in zip(kek, okm[:32]))
        tag = hmac.new(okm[32:], ct, hashlib.sha256).hexdigest()
        if tamper:
            ct = bytes([ct[0] ^ 1]) + ct[1:]
        pub = base64.b64encode(auth._x25519(mine, (9).to_bytes(32, "little"))).decode()
        return "ok %s %s %s %s\n" % (nonce, pub, ct.hex(), tag)

    def test_touch_id_answer_is_wrapped_for_the_request(self):
        kek, files = os.urandom(32), []

        def fake_open(cmd, **kw):
            out = cmd[cmd.index("--stdout") + 1]
            args = cmd[cmd.index("--args") + 1:]
            self.assertEqual(args[0], "--unseal"); self.assertEqual(len(args), 7)
            import base64
            nonce, theirs = args[2], base64.b64decode(args[6])
            text = self.helper_answer(kek, theirs, nonce, tamper=self.tamper) if not self.gone else "gone %s\n" % nonce
            with open(out, "w") as f:
                f.write(text)
            files.append(text)
            return subprocess.CompletedProcess(cmd, 0, b"", b"")
        with mock.patch.object(auth, "_helper_current", return_value=True), mock.patch.object(auth.sys, "platform", "darwin"), \
                mock.patch.object(auth.subprocess, "run", fake_open):
            self.tamper = self.gone = False
            self.assertEqual(auth.touchid_unseal("aGFuZGxl", "ZXBo", "00" * 16), kek)
            self.assertNotIn(kek.hex(), files[-1])                 # the file never holds the key itself
            self.tamper = True
            self.assertIsNone(auth.touchid_unseal("aGFuZGxl", "ZXBo", "00" * 16))
            self.tamper, self.gone = False, True
            with self.assertRaises(auth.TouchIdGone):
                auth.touchid_unseal("aGFuZGxl", "ZXBo", "00" * 16)
            self.assertIsNone(auth.touchid_unseal("nicht base64!", "ZXBo", "00" * 16))      # only what Kontor made goes to the helper
        with mock.patch.object(auth, "_helper_current", return_value=False):               # an older build (right after an update): not asked
            self.assertIsNone(auth.touchid_unseal("aGFuZGxl", "ZXBo", "00" * 16))
            self.assertIsNone(auth.touchid_new_key())

    def test_a_touch_id_key_from_another_mac_goes(self):
        import access
        d = tempfile.mkdtemp(prefix="kontor-gone-")
        self.addCleanup(shutil.rmtree, d, True)
        se, key = FakeEnclave(), os.urandom(32)
        storage.Store(d, key).save("config.json", {})
        for p in se.patches():
            p.start(); self.addCleanup(p.stop)
        self.assertTrue(access.complete(d, key, "ein-langes-passwort")); access.set_touchid(d, key, True)
        self.assertTrue(access.touchid_ready(d))
        with mock.patch.object(auth, "touchid_unseal", side_effect=auth.TouchIdGone()):
            self.assertIsNone(access.unlock_touchid(d))
        self.assertFalse(access.touchid_ready(d)); self.assertTrue(storage.key_record(d)["password"])
        self.assertEqual(access.unlock_password(d, "ein-langes-passwort"), (key, "password"))
        self.assertTrue(access.set_touchid(d, key, True))      # set up again for this Mac after the sign-in
        self.assertEqual(access.unlock_touchid(d), (key, "touchid"))
        # the window says what the sign-in opens -- passed on as it is, with the sign-in page's request
        self.assertEqual(access.unlock_touchid(d, "die Demo öffnen", tid="ab" * 16), (key, "touchid"))
        self.assertEqual(se.windows[-1], ("die Demo öffnen", "ab" * 16))


class TouchIdWindowCloses(unittest.TestCase):
    """The sign-in page switched between your data and the demo while the macOS window is open (service.App.touchid_switch):
    auth.touchid_close deletes the answer file of exactly that request -- touchid.swift sees its output gone and closes the
    window, without an answer --, nothing else; the request asks nothing more (no second window without LaunchServices)."""

    TID = "a1" * 16

    def setUp(self):
        self.addCleanup(auth._TID_FILES.clear)
        self.other = tempfile.mkdtemp(prefix="kontor-tid-")       # another request's folder (another id)
        self.addCleanup(shutil.rmtree, self.other, True)
        with open(os.path.join(self.other, "result"), "w") as f:
            f.write("x")
        auth._tid_track("b2" * 16, os.path.join(self.other, "result"))
        self.runs, self.code, self.answer = [], 0, ""

    def fake_run(self, cmd, **kw):
        """LaunchServices: makes the answer file, the helper's window is open -- the page switches -- the window ends."""
        self.runs.append(cmd[0])
        if cmd[0] != "open":
            return subprocess.CompletedProcess(cmd, 0, b"", b"")
        out = cmd[cmd.index("--stdout") + 1]
        args = cmd[cmd.index("--args") + 1:]
        with open(out, "w") as f:
            f.write(self.answer.replace("NONCE", args[2] if args[0] == "--unseal" else args[1]))
        beside = os.path.join(tempfile.gettempdir(), "kontor-beside-%d" % os.getpid())
        with open(beside, "w") as f:
            f.write("x")
        self.addCleanup(lambda: os.path.exists(beside) and os.remove(beside))
        for wrong in ("", "c3" * 16, self.TID.upper()):               # no request, or another one: nothing goes
            self.assertFalse(auth.touchid_close(wrong))
        self.assertTrue(os.path.exists(out))
        self.assertTrue(auth.touchid_close(self.TID))
        self.assertFalse(os.path.exists(out)); self.assertFalse(os.path.exists(os.path.dirname(out)))     # its file, its empty folder
        self.assertTrue(auth.touchid_close(self.TID))                # closed already: nothing more to do
        self.assertTrue(os.path.exists(beside)); self.assertTrue(os.path.exists(os.path.join(self.other, "result")))
        return subprocess.CompletedProcess(cmd, self.code, b"", b"")

    def test_only_the_answer_file_of_the_request(self):
        with mock.patch.object(auth, "touchid_available", return_value=True), mock.patch.object(auth.sys, "platform", "darwin"), \
                mock.patch.object(auth.subprocess, "run", self.fake_run):
            for self.code in (0, 1):                         # `open` ends well or not: no answer either way
                self.answer = "ok NONCE\n"                   # (even what the helper wrote before goes with the file)
                self.assertFalse(auth.touchid_verify("R", tid=self.TID))
        self.assertEqual(self.runs, ["open", "open"])        # never asked again without LaunchServices
        self.assertEqual(list(auth._TID_FILES), ["b2" * 16])     # the request forgotten once it is over, the other one kept

    def test_the_key_is_not_gone_when_the_window_closes(self):
        with mock.patch.object(auth, "_helper_current", return_value=True), mock.patch.object(auth.sys, "platform", "darwin"), \
                mock.patch.object(auth.subprocess, "run", self.fake_run):
            self.answer = "gone NONCE\n"                     # a closed window says nothing about the key: no TouchIdGone
            self.assertIsNone(auth.touchid_unseal("aGFuZGxl", "ZXBo", "00" * 16, "R", tid=self.TID))
        self.assertEqual(self.runs, ["open"])
        self.assertEqual(list(auth._TID_FILES), ["b2" * 16])

    def test_never_a_file_outside_its_own_folder(self):
        d = tempfile.mkdtemp(prefix="kontor-x-")
        self.addCleanup(shutil.rmtree, d, True)
        own = os.path.join(d, "kontor-tid-x")
        os.mkdir(own)
        for i, path in enumerate((os.path.join(d, "result"), os.path.join(own, "result"), os.path.join(self.other, "andere"))):
            with open(path, "w") as f:
                f.write("x")
            tid = "%02d" % i * 16
            auth._tid_track(tid, path)                       # (only touchid_verify / touchid_unseal put their own file there)
            self.assertFalse(auth.touchid_close(tid))
            self.assertTrue(os.path.exists(path))
        self.assertTrue(auth._tid_track("00" * 16, None))    # marked closed all the same: the request asks nothing more
        self.assertFalse(auth._tid_track("00" * 16, None))   # ... and is forgotten
        self.assertFalse(auth._tid_track("", "/x")); self.assertNotIn("", auth._TID_FILES)     # no id: nothing kept



class KeyFileRenewal(unittest.TestCase):
    """Datenschluessel erneuern with the key file: everything re-encrypted (also in the store's folders), the old key gone only
    once all files open with the new one; a failure before that changes nothing, one after it locks Kontor and the next sign-in
    finishes it. Made-up keys and a made-up Secure Enclave only."""
    PW = "ein-langes-passwort"

    def setUp(self):
        import access
        self.A = access
        self.dir = tempfile.mkdtemp(prefix="kontor-renew2-")
        self.old = os.urandom(32)
        self.store = storage.Store(self.dir, self.old)
        self.store.save("config.json", {"a": 1}); self.store.save("state.json", {"b": [1, 2]}); self.store.save("chats/assistant-chat-aaaaaaaa.json", {"t": 1})
        self.assertTrue(access.complete(self.dir, self.old, self.PW))

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def files(self):
        return {n: open(os.path.join(self.dir, n), "rb").read() for n in storage._enc_files(self.dir)}

    def pw_key(self):
        return storage.open_password_entry(storage.key_record(self.dir)["password"], self.PW)

    def test_renew(self):
        self.assertEqual(self.A.renew(self.store, self.PW), 3)
        new = self.store.master
        self.assertNotEqual(new, self.old); self.assertEqual(self.pw_key(), (new, None))
        self.assertEqual(storage.files_not_opening(new, self.dir), [])
        self.assertEqual(len(storage.files_not_opening(self.old, self.dir)), 3)          # the chats folder too
        self.assertEqual(self.store.load("chats/assistant-chat-aaaaaaaa.json"), {"t": 1})
        self.assertFalse([n for n in storage._names(self.dir) if n.endswith((".renew", ".tmp"))])
        self.assertEqual(self.A.unlock_password(self.dir, self.PW), (new, "password"))

    def test_a_failure_before_the_files_change_nothing(self):
        before, rec = self.files(), storage.key_record(self.dir)
        with mock.patch.object(storage, "write_key_record", side_effect=storage.StoreError("x")):
            with self.assertRaises(storage.StoreError):
                self.A.renew(self.store, self.PW)
        self.assertEqual(self.files(), before); self.assertEqual(storage.key_record(self.dir), rec)
        self.assertFalse([n for n in storage._names(self.dir) if n.endswith(".renew")])
        self.assertFalse(self.store.is_open)              # the key file may have taken the next key: locked until a sign-in
        self.assertEqual(self.A.unlock_password(self.dir, self.PW), (self.old, "password"))
        self.store.unlock(self.old)
        before = self.files()
        real = storage.decrypt

        def fails(key, blob):                                             # a file that cannot be read right now (openssl, the disk) ...
            if blob == before["state.json.enc"]:
                raise storage.StoreError("openssl")
            return real(key, blob)
        with mock.patch.object(storage, "decrypt", fails):
            with self.assertRaises(storage.StoreError):                   # ... still stops it before anything changes
                self.A.renew(self.store, self.PW)
        self.assertEqual(self.files(), before); self.assertEqual(self.pw_key(), (self.old, None)); self.assertTrue(self.store.is_open)

    def damage(self):
        """Two files no key opens: one cut off (a notes file of the memory), one written with another key."""
        with open(os.path.join(self.dir, "memory-notes-0002.json.enc"), "wb") as f:
            f.write(storage.encrypt(self.old, b'{"v": 1, "notes": []}')[:-9])
        with open(os.path.join(self.dir, "chats", "assistant-chat-bbbbbbbb.json.enc"), "wb") as f:
            f.write(storage.encrypt(os.urandom(32), b"{}"))
        return ["chats/assistant-chat-bbbbbbbb.json.enc", "memory-notes-0002.json.enc"]

    def test_a_file_no_key_opens_does_not_stop_it(self):
        """A damaged file opens with no key, so none is lost with the old one: it stays as it is -- byte for byte, under its
        name -- and is named; everything else gets the new key. (Before: every renewal ended with "check sum does not match",
        without the file's name, for ever.)"""
        bad = self.damage()
        before = self.files()
        self.assertEqual(self.A.renew(self.store, self.PW), 3)
        new = self.store.master
        self.assertNotEqual(new, self.old); self.assertEqual(self.pw_key(), (new, None))
        self.assertEqual(sorted(self.store.renew_left), bad)             # named (the answer of the renewal, the log)
        after = self.files()
        self.assertEqual({n: after[n] for n in bad}, {n: before[n] for n in bad})          # untouched
        self.assertEqual(sorted(storage.files_not_opening(new, self.dir)), bad)             # everything else opens with the new key
        self.assertEqual(len(storage.files_not_opening(self.old, self.dir)), 5)
        self.assertFalse([n for n in storage._names(self.dir) if n.endswith((".renew", ".tmp", storage.LEFT))])
        self.assertEqual(self.A.unlock_password(self.dir, self.PW), (new, "password"))     # and the next sign-in opens as always
        self.assertEqual(self.A.renew(self.store, self.PW), 3)           # again: named again, never in the way
        self.assertEqual(sorted(self.store.renew_left), bad)
        for n in bad:
            os.remove(os.path.join(self.dir, n))
        self.assertEqual(self.A.renew(self.store, self.PW), 3); self.assertEqual(self.store.renew_left, [])

    def test_broken_off_with_a_file_no_key_opens(self):
        """The Mac goes off while the files change: the next sign-in finishes the renewal by opening every file of the store
        with one of the two keys -- a damaged one would stop that for good, so it is out of the way meanwhile and has its
        name again once someone signed in."""
        bad = self.damage()
        before = self.files()
        real, n = os.replace, [0]

        def off(a, b):
            if a.endswith(".renew"):
                n[0] += 1
                if n[0] > 1:
                    raise OSError("power")
            return real(a, b)
        with mock.patch.object(storage.os, "replace", off):
            with self.assertRaises(storage.StoreError):
                self.A.renew(self.store, self.PW)
        self.assertFalse(self.store.is_open)
        self.assertEqual(sorted(n for n in storage._names(self.dir) if n.endswith(storage.LEFT)), [b + storage.LEFT for b in bad])
        key, how = self.A.unlock_password(self.dir, self.PW)             # the sign-in: finished, not stopped by the damaged files
        self.assertNotEqual(key, self.old); self.assertEqual(self.pw_key(), (key, None))
        self.assertEqual(storage.files_not_opening(key, self.dir), [])
        self.store.unlock(key)
        after = self.files()
        self.assertEqual({n: after[n] for n in bad}, {n: before[n] for n in bad})          # back under their names, untouched
        self.assertFalse([n for n in storage._names(self.dir) if n.endswith(storage.LEFT)])
        self.assertEqual(self.store.load("config.json"), {"a": 1})
        # the key file refuses the next key (Kontor locks, as without a damaged file): the next sign-in opens with the key as
        # it was, and the files have their names again
        with mock.patch.object(storage, "write_key_record", side_effect=storage.StoreError("x")):
            with self.assertRaises(storage.StoreError):
                self.A.renew(self.store, self.PW)
        self.assertFalse(self.store.is_open)
        self.assertEqual(self.A.unlock_password(self.dir, self.PW), (key, "password"))
        self.store.unlock(key)
        self.assertEqual(self.files(), after)
        # a name taken meanwhile is never overwritten
        p = os.path.join(self.dir, "memory-notes-0002.json.enc")
        os.rename(p, p + storage.LEFT)
        self.store.save("memory-notes-0002.json", {"v": 1, "notes": [1]})
        self.store.unlock(key)
        self.assertEqual(self.store.load("memory-notes-0002.json"), {"v": 1, "notes": [1]}); self.assertTrue(os.path.exists(p + storage.LEFT))

    def test_deleted_during_a_renewal_stays_deleted(self):
        """A file deleted while the key is renewed (a saved conversation): the delete waits for the renewal -- before, the
        renewal wrote the file again, with its content."""
        import threading
        inside, go, done = threading.Event(), threading.Event(), threading.Event()
        real_keep = [None]

        def slow_renew():
            rec = storage.key_record(self.dir)

            def keep(old, new):                                           # (as access.renew keeps the next key) -- and waits here
                storage.write_key_record(self.dir, dict(rec, password=storage.password_entry(old, self.PW, nxt=new), touchid=None))
                inside.set(); go.wait(10)
            real_keep[0] = self.store.renew_key(keep, lambda new: storage.write_key_record(self.dir, self.A._promoted(storage.key_record(self.dir))))
        t = threading.Thread(target=slow_renew); t.start()
        self.assertTrue(inside.wait(10))
        d = threading.Thread(target=lambda: (self.store.delete("chats/assistant-chat-aaaaaaaa.json"), done.set())); d.start()
        self.assertFalse(done.wait(0.3))                                  # it waits for the key
        go.set(); t.join(10); d.join(10)
        self.assertTrue(done.is_set()); self.assertEqual(real_keep[0], 3)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "chats", "assistant-chat-aaaaaaaa.json.enc")))      # gone, and stays gone
        self.assertEqual(storage.files_not_opening(self.store.master, self.dir), [])
        self.assertEqual(self.store.load("config.json"), {"a": 1})

    def test_broken_off_after_the_next_key_was_kept(self):
        """The renaming fails half-way (or the key file does not take the new key): neither key in memory would do -- Kontor
        locks, the next sign-in finishes it."""
        real, n = os.replace, [0]

        def off(a, b):
            if a.endswith(".renew"):
                n[0] += 1
                if n[0] > 1:
                    raise OSError("disk full")
            return real(a, b)
        with mock.patch.object(storage.os, "replace", off):
            with self.assertRaises(storage.StoreError):
                self.A.renew(self.store, self.PW)
        self.assertFalse(self.store.is_open)
        with self.assertRaises(storage.StoreLocked):
            self.A.renew(self.store, self.PW)
        key, how = self.A.unlock_password(self.dir, self.PW)
        self.assertNotEqual(key, self.old); self.assertEqual(self.pw_key(), (key, None))
        self.assertEqual(storage.files_not_opening(key, self.dir), [])
        self.assertFalse([x for x in storage._names(self.dir) if x.endswith(".renew")])
        self.store.unlock(key)
        real_write, calls = storage.write_key_record, [0]

        def second(d, r):
            calls[0] += 1
            if calls[0] == 2:
                raise storage.StoreError("x")
            return real_write(d, r)
        with mock.patch.object(storage, "write_key_record", second):
            with self.assertRaises(storage.StoreError):
                self.A.renew(self.store, self.PW)
        self.assertFalse(self.store.is_open)
        newer, _ = self.A.unlock_password(self.dir, self.PW)
        self.assertNotEqual(newer, key); self.assertEqual(storage.files_not_opening(newer, self.dir), []); self.assertEqual(self.pw_key(), (newer, None))

    def test_only_with_the_key_file(self):
        os.remove(os.path.join(self.dir, storage.KEY_FILE))
        with self.assertRaises(storage.StoreError) as e:
            self.A.renew(self.store, self.PW)
        self.assertEqual(str(e.exception), storage.tr("s_schluessel_erneuern_nicht"))
        self.assertEqual(storage.files_not_opening(self.old, self.dir), [])

    def test_touch_id_follows_the_new_key(self):
        se = FakeEnclave()
        for p in se.patches():
            p.start(); self.addCleanup(p.stop)
        self.assertTrue(self.A.set_touchid(self.dir, self.old, True))
        self.assertEqual(self.A.unlock_touchid(self.dir), (self.old, "touchid"))
        self.A.renew(self.store, self.PW)
        self.assertEqual(self.A.unlock_touchid(self.dir), (self.store.master, "touchid"))
        se.confirm = False
        self.assertIsNone(self.A.unlock_touchid(self.dir))


class LockedStore(unittest.TestCase):
    """Before anyone signs in the store has no key: every read and write refuses (StoreLocked), nothing is created -- and the
    key file holds the data key only wrapped (password), never in the clear. Made-up keys only."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="kontor-locked-")
        self.key = os.urandom(32)
        st = storage.Store(self.dir, self.key)
        st.save("config.json", {"a": 1}); st.save("chats/assistant-chat-aaaaaaaa.json", {"turns": [1]}); st.write_bytes("x.bin", b"\x01")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def listing(self):
        return sorted(os.path.relpath(os.path.join(r, n), self.dir) for r, ds, fs in os.walk(self.dir) for n in ds + fs)

    def test_nothing_reads_or_writes_until_unlocked(self):
        st = storage.Store.closed(self.dir)
        self.assertFalse(st.is_open); self.assertTrue(st.encrypted)
        before = self.listing()
        for call in (lambda: st.load("config.json"), lambda: st.load("nope.json", {}), lambda: st.load_shared("config.json"),
                     lambda: st.save("config.json", {}), lambda: st.save("memory/x.json", {}), lambda: st.update("state.json", lambda o: None, {}),
                     lambda: st.read_bytes("x.bin"), lambda: st.write_bytes("y.bin", b""), lambda: st.delete("config.json"),
                     lambda: st.exists("config.json"), lambda: st.stamp("config.json"), lambda: st.renew_key(lambda o, n: None, lambda n: None)):
            with self.assertRaises(storage.StoreLocked):
                call()
        self.assertEqual(self.listing(), before)                     # not even a folder for a file that was refused
        self.assertTrue(issubclass(storage.StoreLocked, storage.StoreError))
        st.unlock(self.key)
        self.assertTrue(st.is_open)
        self.assertEqual(st.load("config.json"), {"a": 1}); self.assertEqual(st.load("chats/assistant-chat-aaaaaaaa.json"), {"turns": [1]})
        st.close()
        self.assertFalse(st.is_open)
        with self.assertRaises(storage.StoreLocked):
            st.load("config.json")
        self.assertTrue(storage.Store(tempfile.mkdtemp(dir=self.dir), None).is_open)     # without encryption (tests only): open
        self.assertTrue(storage.Store(self.dir, self.key).is_open)

    def test_unlock_needs_a_working_key(self):
        st = storage.Store.closed(self.dir)
        with mock.patch.object(storage, "selftest", lambda k: False):
            with self.assertRaises(storage.StoreError):
                st.unlock(self.key)
        self.assertFalse(st.is_open)

    def test_key_file_wraps_the_key(self):
        self.assertIsNone(storage.key_record(self.dir))
        new = os.urandom(32)
        e = storage.password_entry(self.key, "ein-langes-passwort", nxt=new)
        storage.write_key_record(self.dir, {"password": e, "touchid": None})
        p = os.path.join(self.dir, storage.KEY_FILE)
        self.assertEqual(oct(os.stat(p).st_mode & 0o777), "0o600")
        raw = open(p, "rb").read()
        for k in (self.key, new):                                     # neither key in the clear, in any spelling
            self.assertNotIn(k, raw); self.assertNotIn(k.hex().encode(), raw); self.assertNotIn(__import__("base64").b64encode(k), raw)
        rec = storage.key_record(self.dir)
        self.assertEqual(storage.open_password_entry(rec["password"], "ein-langes-passwort"), (self.key, new))
        self.assertIsNone(storage.open_password_entry(rec["password"], "ein-falsches-passwort"))
        self.assertEqual(storage.open_password_entry(storage.password_entry(self.key, "pw-1234567890"), "pw-1234567890"), (self.key, None))
        self.assertNotEqual(storage.password_entry(self.key, "pw-1234567890")["salt"], storage.password_entry(self.key, "pw-1234567890")["salt"])
        for bad in ({"rounds": 10}, {"kdf": "md5"}, {"salt": "zz"}, {"key": "nicht-base64!"}, {"key": "AAAA"}):
            with self.assertRaises(storage.StoreError):
                storage.open_password_entry(dict(rec["password"], **bad), "ein-langes-passwort")
        self.assertFalse([n for n in os.listdir(self.dir) if n.endswith(".tmp")])

    def test_a_broken_key_file_is_never_taken_for_none(self):
        p = os.path.join(self.dir, storage.KEY_FILE)
        for content in (b"", b"{", b"[]", b'{"kontor_key": 2}', b'{"kontor_key": 1, "password": 5}', b"\xff\xfe"):
            with open(p, "wb") as f:
                f.write(content)
            with self.assertRaises(storage.StoreError):
                storage.key_record(self.dir)

    def test_files_not_opening_reaches_every_folder(self):
        self.assertEqual(storage.files_not_opening(self.key, self.dir), [])
        other = os.urandom(32)
        self.assertEqual(sorted(storage.files_not_opening(other, self.dir)),
                         sorted(["config.json.enc", os.path.join("chats", "assistant-chat-aaaaaaaa.json.enc"), "x.bin.enc"]))
        with open(os.path.join(self.dir, "chats", "assistant-chat-bbbbbbbb.json.enc"), "wb") as f:
            f.write(storage.encrypt(other, b"{}"))                       # one file in a folder with another key
        self.assertEqual(storage.files_not_opening(self.key, self.dir), [os.path.join("chats", "assistant-chat-bbbbbbbb.json.enc")])
        with mock.patch.object(storage, "ENC_DIRS", ("chats", "memory")):      # a folder added later counts the same way
            os.makedirs(os.path.join(self.dir, "memory"))
            with open(os.path.join(self.dir, "memory", "notes.json.enc"), "wb") as f:
                f.write(storage.encrypt(other, b"{}"))
            self.assertIn(os.path.join("memory", "notes.json.enc"), storage.files_not_opening(self.key, self.dir))


class DamagedFiles(unittest.TestCase):
    """A file of the store that does not read: the message names it; damaged for good is told apart from what may pass; it can
    be set aside without losing a byte -- and every file is on the disk before it takes its name. Made-up keys only."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="kontor-damaged-")
        self.key = os.urandom(32)
        self.st = storage.Store(self.dir, self.key)
        self.st.save("config.json", {"a": 1}); self.st.save("state.json", {"b": 2})

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_the_message_names_the_file(self):
        p = os.path.join(self.dir, "config.json.enc")
        raw = open(p, "rb").read()
        for broken in (raw[:-7], raw[:40] + bytes([raw[40] ^ 1]) + raw[41:], b"", b"nicht von Kontor"):
            with open(p, "wb") as f:
                f.write(broken)
            self.st._cache.clear()
            with self.assertRaises(storage.StoreDamaged) as e:
                self.st.load("config.json")
            self.assertIn("config.json.enc", str(e.exception)); self.assertEqual(e.exception.name, "config.json")
        self.st.write_bytes("state.json", b"{kein json")
        with self.assertRaises(storage.StoreDamaged) as e:
            self.st.load("state.json")
        self.assertIn("state.json", str(e.exception)); self.assertEqual(e.exception.name, "state.json")
        self.assertTrue(issubclass(storage.StoreDamaged, storage.StoreError))
        # what may pass (openssl does not answer) is not "damaged": nothing is set aside or given up for it
        self.st.save("state.json", {"b": 2}); self.st._cache.clear()
        with mock.patch.object(storage, "_openssl", side_effect=storage.StoreError("openssl")):
            with self.assertRaises(storage.StoreError) as e:
                self.st.load("state.json")
        self.assertNotIsInstance(e.exception, storage.StoreDamaged)

    def test_on_the_disk_before_it_takes_its_name(self):
        """state.json is written every few minutes: synced before the rename, so the Mac going off right after leaves the old
        file or the new one -- never a file with the name and without the content."""
        steps = []
        sync, replace = os.fsync, os.replace
        with mock.patch.object(storage.os, "fsync", lambda fd: steps.append("sync") or sync(fd)), \
                mock.patch.object(storage.os, "replace", lambda a, b: steps.append("name") or replace(a, b)):
            self.st.save("state.json", {"b": 3})
        self.assertEqual(steps, ["sync", "name"])
        self.assertEqual(oct(os.stat(os.path.join(self.dir, "state.json.enc")).st_mode & 0o777), "0o600")
        with mock.patch.object(storage.os, "replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.st.save("state.json", {"b": 4})
        self.st._cache.clear()
        self.assertEqual(self.st.load("state.json"), {"b": 3})           # the old one, whole

    def test_set_aside_loses_nothing(self):
        p = os.path.join(self.dir, "config.json.enc")
        raw = open(p, "rb").read()
        kept = self.st.set_aside("config.json")
        self.assertRegex(kept, r"^config\.json\.enc\.damaged-\d{8}-\d{6}$")
        self.assertFalse(os.path.exists(p)); self.assertEqual(open(os.path.join(self.dir, kept), "rb").read(), raw)
        self.assertIsNone(self.st.load("config.json", None)); self.assertIsNone(self.st.set_aside("config.json"))
        self.assertEqual(storage._enc_files(self.dir), ["state.json.enc"])              # no key is asked to open it, none waits for it
        self.assertEqual(storage.files_not_opening(os.urandom(32), self.dir), ["state.json.enc"])
        self.st.save("config.json", {"a": 2})
        again = self.st.set_aside("config.json")                         # within the same second: another name, nothing overwritten
        self.assertNotEqual(again, kept); self.assertEqual(open(os.path.join(self.dir, kept), "rb").read(), raw)
        import service as MA
        for name in (kept, again, "memory-notes-0002.json.enc" + storage.LEFT):          # uninstalling takes them as Kontor's own
            self.assertTrue(MA._KONTOR_FILE.fullmatch(name), name)
        self.assertFalse(MA._KONTOR_FILE.fullmatch("Steuer.pdf.damaged-20260101-000000"))


class BackupReadBack(unittest.TestCase):
    """A backup is a file from outside: each part in the form the program reads it in or the whole file is refused; never a
    waiting category; the access never wider than set on this Mac; nothing books by itself because of it."""

    def setUp(self):
        import service as MA
        self.MA = MA

    def test_every_part_in_its_form_or_none(self):
        P = self.MA.backup_parts
        good = {"plan": {"areas": {"b1": {"horizon_months": 24, "defaults": {"income": {"method": "prev_year", "increase_percent_pa": 0.0}}, "inflation_percent_pa": 2.0,
                                           "rows": {"income/Gehalt": {"method": "fix", "amount": 7000.0, "increase_percent_pa": 2.0, "amounts": {"2027-01": 5.0}}},
                                           "loans": {"Darlehen": {"interest_percent_pa": 3.0, "model": "remaining_debt_monthly", "payment": "1500"}},
                                           "appreciation": {"Haus": {"percent_pa": 2.0, "base": "", "share": 1.0, "area": "b2"}},
                                           "events": [{"id": "e1", "text": "Auto", "month": "2027-03", "amount": "-20000,50", "kind": "expense",
                                                       "date_from": None, "after": None, "recurrence": "once", "date_to": None, "active": True}]}}},
                "categories": {"version": 3, "assignment": {}, "rules": [{"id": "g-1", "category": "Wohnen / Miete", "name_is": "vermieter", "source": "learned", "hits": 5, "active": True}],
                               "learned_at": "2026-11-01 10:00", "rule_done": ["x"]},
                "history": {"u1": {"2026-01": 10.5, "2026-02": None}}, "snapshots": {"2026-01": {"u1": 5.0}},
                "receipts": {"entry_list": [{"id": "abc123", "tx_id": 7, "account": "u1", "entity": "b1", "date": "2026-01-02", "amount": -12.5, "name": "Laden",
                                             "path": "2026/x.pdf", "size_bytes": 10, "added": "2026-01-02 10:00", "note": "", "original": "x.pdf"},
                                            {"id": "def456", "tx_id": None, "date": "2026-01-03", "amount": None, "name": "Scan", "path": "/Users/x/Scan.pdf", "external": True}]},
                "mm_history_src": {"as_of": "2026-11-01 10:00", "accounts": {"u1": {"2025-12": 1.0}}, "opening": {"u1": 0.0},
                                   "securities": {"u2": [{"name": "Welt-ETF", "isin": "IE00B4L5Y983", "amounts": {"2025-12": 100.0}}]}},
                "memory": {"v": 1, "notes": []}}
        got = P(good)
        self.assertEqual(sorted(got), ["categories", "history", "mm_history_src", "plan", "receipts", "snapshots"])
        self.assertEqual(P({}), {}); self.assertEqual(P({"plan": None, "snapshots": {}, "receipts": {}, "mm_history_src": {}}), {})
        self.assertNotIn("categories", P({"categories": {"version": 2, "rules": "x" * 3 and []}}))       # another version: as if not there
        self.assertIn("plan", P({"plan": {"areas": {"b1": {"horizon_months": "24", "inflation_percent_pa": "2.5"}}}}))    # what int()/float() read: taken
        odd = {"plan": [5, [], {"areas": []}, {"areas": {"b1": 5}}, {"areas": {"b1": {"horizon_months": "viele"}}}, {"areas": {"b1": {"rows": []}}},
                        {"areas": {"b1": {"rows": {"r": {"amounts": {"2027-01": "x"}}}}}}, {"areas": {"b1": {"rows": {"r": {"increase_percent_pa": None}}}}},
                        {"areas": {"b1": {"events": [1]}}}, {"areas": {"b1": {"events": [{"month": "abcdefg", "amount": 1, "recurrence": "quarterly"}]}}},
                        {"areas": {"b1": {"events": [{"month": "2027-01", "amount": "viel"}]}}}, {"areas": {"b1": {"loans": {"d": {"rate_list": 5}}}}},
                        {"areas": {"b1": {"appreciation": {"h": {"share": None}}}}}, {"areas": {"b1": {"inflation_percent_pa": float("nan")}}}],
               "categories": [5, {"version": 3, "rules": {}}, {"version": 3, "rules": [1]}, {"version": 3, "rules": [{"iban": ["x"]}]},
                              {"version": 3, "rules": [{"purpose_contains": 5}]}, {"version": 3, "assignment": []}, {"version": 3, "rule_done": [1]}],
               "history": [5, {"u": 5}, {"u": {"2026-13": 1}}, {"u": {"2026-01": "1"}}, {"u": {"0000-01": 1}}, {"u": {"2026-01": True}}],
               "snapshots": [[1], {"2026-01": 5}, {"2026-01": {"u": None}}, {"x": {"u": 1}}, {"2026-01": {"u": "1"}}],
               "receipts": [[1], {"entry_list": [1]}, {"entry_list": {}}, {"entry_list": [{"id": "a"}]}, {"entry_list": [{"id": "a", "path": "x.pdf", "tx_id": [1]}]},
                            {"entry_list": [{"id": 5, "path": "x.pdf"}]}, {"entry_list": [{"id": "a", "path": "x.pdf", "date": 5}]},
                            {"entry_list": [{"id": "a", "path": "x.pdf", "amount": "12"}]}],
               "mm_history_src": [[1], {"accounts": []}, {"accounts": {"u": 5}}, {"accounts": {"u": {"2026-01": "x"}}}, {"opening": {"u": "x"}},
                                  {"securities": {"u": {}}}, {"securities": {"u": [5]}}, {"securities": {"u": [{"amounts": {"x": 1}}]}}],
               "memory": [5, {"notes": 5}, []]}
        for part, cases in odd.items():
            for bad in cases:
                with self.assertRaises(ValueError, msg=(part, bad)) as e:
                    P(dict(good, **{part: bad}))
                self.assertIn("nichts wurde geändert", str(e.exception))
        self.assertIn("Belegindex", self._why(P, dict(good, receipts={"entry_list": [1]}))); self.assertIn("Verlauf", self._why(P, dict(good, snapshots={"2026-01": 5})))

    def _why(self, fn, arg):
        with self.assertRaises(ValueError) as e:
            fn(arg)
        return str(e.exception)

    def test_the_settings_in_their_form_or_none(self):
        """A part of the settings that should be a list or a table and is not (areas: "kaputt"): the whole file is refused before
        anything is written -- not taken with the areas emptied."""
        class App:
            config = {"areas": [{"id": "b1", "name": "Privat", "accounts": []}]}
        for bad in ({"areas": "kaputt"}, {"loans": {}}, {"cashflow": []}, {"companies": 5}):          # (ui, receipts, updates: as this Mac has them)
            with self.assertRaises(ValueError, msg=bad) as e:
                self.MA.restore_backup(App(), {"config": bad})
            self.assertIn("Einstellungen", str(e.exception)); self.assertIn("nichts wurde geändert", str(e.exception))

    def test_a_waiting_category_never_comes_back(self):
        got = self.MA.backup_parts({"categories": {"version": 3, "assignment": {"4711": {"k": "Wohnen / Miete", "q": "manual", "p": 1}},
                                                   "rules": [], "learned_at": None, "_idx": 5}})
        self.assertEqual(got["categories"], {"version": 3, "rules": [], "learned_at": None})

    def test_the_rounds_a_file_names_are_bounded(self):
        """A backup names its own rounds for its password: one made up must not keep the service computing for minutes."""
        import hashlib
        good = self.MA.backup_encrypt({"kontor_backup": 1, "config": {}}, "sicherung-123")
        self.assertEqual(self.MA.backup_decrypt(good, "sicherung-123")["kontor_backup"], 1)
        self.assertEqual(self.MA.backup_decrypt({k: v for k, v in good.items() if k != "iter"}, "sicherung-123")["kontor_backup"], 1)
        calls = []
        with mock.patch.object(hashlib, "pbkdf2_hmac", side_effect=lambda *a: calls.append(a[3]) or b"\0" * 32):
            for rounds in (2_000_000_000, 10 ** 30, 1, -5, 99_999, 600000.0, "600000", True, [600000], {"x": 1}):
                with self.assertRaises(ValueError, msg=rounds):
                    self.MA.backup_decrypt(dict(good, iter=rounds), "sicherung-123")
        self.assertEqual(calls, [])                                       # refused before anything was computed
        for odd in ({"salt": 5}, {"data": None}, {"salt": "kein base64!"}):
            with self.assertRaises(ValueError):
                self.MA.backup_decrypt(dict(good, **odd), "sicherung-123")

    def test_the_access_never_gets_wider(self):
        R = self.MA.restored_config
        here = {"ui": {"touchid": False, "remote_read_only": True, "lock_minutes": 10, "offline_copy": False, "bind": "127.0.0.1", "port": 8765,
                       "tls_cert": "", "tls_key": "", "language": "de"}, "dry_run": True}
        wide = {"ui": {"touchid": True, "remote_read_only": False, "lock_minutes": 100000, "offline_copy": True, "bind": "100.101.102.103", "port": 9999,
                       "tls_cert": "/x/a.crt", "tls_key": "/x/a.key", "language": "en", "theme": "dark"}, "dry_run": False}
        ui = R(here, wide)["ui"]
        self.assertEqual({k: ui.get(k) for k in here["ui"]}, dict(here["ui"], language="en"))       # the access as here; how it looks from the file
        self.assertEqual(ui["theme"], "dark")
        # the other way round: where the file is stricter, the stricter one holds
        open_ = {"ui": {"touchid": True, "remote_read_only": False, "lock_minutes": 60, "offline_copy": True, "bind": "100.101.102.103", "port": 9000,
                        "tls_cert": "/d/tls/a.crt", "tls_key": "/d/tls/a.key"}}
        strict = {"ui": {"touchid": False, "remote_read_only": True, "lock_minutes": 5, "offline_copy": False, "bind": "127.0.0.1", "port": 8765}}
        ui = R(open_, strict)["ui"]
        self.assertEqual((ui["touchid"], ui["remote_read_only"], ui["lock_minutes"], ui["offline_copy"], ui["bind"]), (False, True, 5, False, "127.0.0.1"))
        # the old setting that held the idle lock off while the assistant worked: gone -- a file that names it switches nothing on
        for here, there in (({"ui": {"lock_awake": False}}, {"ui": {"lock_awake": True}}), ({"ui": {"lock_awake": True}}, {"ui": {"lock_awake": False}}),
                            ({}, {"ui": {"lock_awake": True}}), ({"ui": {"lock_awake": True}}, {"ui": {"lock_awake": "nein"}})):
            self.assertNotIn("lock_awake", self.MA.merged_config(R(here, there))["ui"])
        self.assertEqual((ui["port"], ui["tls_cert"], ui["tls_key"]), (9000, "/d/tls/a.crt", "/d/tls/a.key"))       # port and certificate: this Mac's
        # nothing said, or something odd: as here -- only "from elsewhere only look" counts as said (it is so from the factory)
        for said in ({}, {"ui": None}, {"ui": [["bind", "0.0.0.0"]]}, {"ui": {"touchid": "nein", "lock_minutes": "5", "offline_copy": 0, "bind": 5, "remote_read_only": "x"}},
                     {"ui": {"lock_minutes": 0}}, {"ui": {"lock_minutes": -3}}, {"ui": {"lock_minutes": True}}, {"ui": {"lock_minutes": 61}}):
            ui = R(open_, said)["ui"]
            self.assertEqual({k: ui.get(k) for k in open_["ui"] if k != "remote_read_only"}, {k: v for k, v in open_["ui"].items() if k != "remote_read_only"}, said)
        self.assertTrue(R(open_, {})["ui"]["remote_read_only"])
        self.assertFalse(R(open_, {"ui": {"remote_read_only": False}})["ui"]["remote_read_only"])      # both say so: stays
        self.assertNotIn("touchid", R({}, {"ui": {"touchid": True}})["ui"])                            # (nothing set here: the factory's)

    def test_the_receipts_folder_is_confirmed_here_never_by_the_file(self):
        """Where receipts are written comes with the backup -- that the folder may be created without asking ("folder_confirmed")
        is said at this Mac: a file that names another folder as confirmed made Kontor create it at the next receipt."""
        R = self.MA.restored_config
        here = {"receipts": {"folder": "~/Documents/Belege", "folder_confirmed": True, "subfolder": "{year}"}}
        got = R(here, {"receipts": {"folder": "/Volumes/Anderswo/Belege", "folder_confirmed": True, "subfolder": "{year}/{entity}"}})["receipts"]
        self.assertEqual((got["folder"], got["subfolder"]), ("/Volumes/Anderswo/Belege", "{year}/{entity}"))
        self.assertNotIn("folder_confirmed", got)                               # another folder: asked for at the first receipt
        self.assertTrue(R(here, {"receipts": {"folder": "~/Documents/Belege", "folder_confirmed": False}})["receipts"]["folder_confirmed"])      # the one confirmed here
        self.assertTrue(R(here, {"receipts": {"folder": "~/Documents/Belege"}})["receipts"]["folder_confirmed"])
        for mine in ({}, {"receipts": {"folder": "~/Documents/Belege"}}, {"receipts": {"folder": "~/Documents/Belege", "folder_confirmed": "ja"}}, {"receipts": None}):
            self.assertNotIn("folder_confirmed", R(mine, {"receipts": {"folder": "~/Documents/Belege", "folder_confirmed": True}})["receipts"], mine)
        for odd in ({"receipts": {"folder": 5, "folder_confirmed": True}}, {"receipts": {"folder_confirmed": 1}}):
            self.assertNotIn("folder_confirmed", R(here, odd)["receipts"], odd)
        self.assertEqual(R(here, {"receipts": [1]})["receipts"], [1])           # (not a table: shaped where the settings are saved)

    def test_a_rule_kontor_only_followed_since_the_backup_is_no_new_rule(self):
        """Booking without asking is on, and a backup is read whose rules hold their categories another way than the rules here:
        from before Kontor kept each category's id (names alone, a loan that says none), or from before a category was renamed
        in MoneyMoney. Read against the categories as they are, they are the same rules -- none of them waits for confirmation.
        Before, every rule with a category did. A rule that means another category is a new one, as is any without the
        categories read."""
        import fixtures as F
        import mm_categories as M
        R = self.MA.restored_config
        rows = [("Finanzierung", 0, True, "u-f"), ("Zinsen", 1, False, "u-z"), ("Umbuchung", 0, False, "u-u"), ("Miete", 0, False, "u-m")]
        cats = F.category_tree(rows)
        loan = {"name": "Darlehen", "loan_account": "u1 | D", "source_accounts": ["u2 | K"], "from_date": "2026-01-01"}
        file = {"dry_run": False, "loans": [dict(loan, booking={"category_interest": "Zinsen"}), dict(loan, name="Ohne", loan_account="u9 | N")],
                "companies": [{"area": "b2", "participation": "u3 | B", "category": "Miete"}],
                "account_mirrors": [{"a": "u4", "b": "u5", "from_date": "", "category": "Miete"}, {"a": "u6", "b": "u7", "from_date": ""}]}
        mine = M.follow_rules(file, cats)                                       # (the same rules as a sync left them: each with its category's id)
        self.assertEqual(mine["loans"][1]["booking"]["category_repayment_id"], "u-u|\\Umbuchung")
        waits = lambda got: [bool(r.get("review")) for sec in ("loans", "companies", "account_mirrors") for r in got[sec]]
        self.assertEqual(waits(R(mine, file, cats)), [False] * 5)
        self.assertEqual(waits(R(mine, file)), [True, True, True, True, False])  # (no categories read: only what is here letter by letter)
        # a backup of this version, a category renamed in MoneyMoney since
        renamed = F.category_tree([("Darlehenszinsen" if u == "u-z" else "Kaltmiete" if u == "u-m" else n, d, g, u) for n, d, g, u in rows])
        now = M.follow_rules(mine, renamed)
        self.assertEqual((now["loans"][0]["booking"]["category_interest"], now["account_mirrors"][0]["category"]), ("Finanzierung\\Darlehenszinsen", "\\Kaltmiete"))
        self.assertEqual(waits(R(now, mine, renamed)), [False] * 5)
        self.assertEqual(waits(R(now, file, renamed)), [True, True, True, True, False])       # (names from before the rename -- also the one a loan books interest into while none is set -- say nothing now)
        # another category -- by its text, or by an id kept for that text -- is another rule: it waits
        other = dict(file, loans=[dict(loan, booking={"category_interest": "Miete"}), file["loans"][1]])
        self.assertEqual(waits(R(mine, other, cats)), [True, False, False, False, False])
        odd = dict(file, account_mirrors=[{"a": "u4", "b": "u5", "from_date": "", "category": "\\Miete", "category_id": "u-u|\\Miete"}, file["account_mirrors"][1]])
        self.assertEqual(waits(R(mine, odd, cats)), [False, False, False, True, False])
        for junk in (None, [], [None, 5], "x"):                                 # (categories of any shape: never an error)
            self.assertEqual(len(waits(R(mine, file, junk))), 5)
        # a loan without a name or without its booking part (settings from anywhere): compared like any other, never an error
        for odd_loan in ({}, {"booking": {}}, {"name": None, "booking": {"category_interest": "Zinsen"}}, {"booking": {"counterparty": None}}, {"name": "x", "booking": None}):
            for given in (cats, None):
                self.assertIsInstance(self.MA._rule_form("loans", odd_loan, given), str)
            self.assertEqual(len(R(mine, dict(file, loans=[odd_loan]), cats)["loans"]), 1)

    def test_nothing_books_by_itself_because_of_a_backup(self):
        """Booking without asking is on at this Mac: a rule of the file that is not here already waits for the confirmation
        under Konten & Regeln (review, like a rule from the assistant), and what is set here not to be booked stays so."""
        R = self.MA.restored_config
        loan = {"name": "Darlehen", "loan_account": "u1 | D", "source_accounts": ["u2 | K"], "from_date": "2026-01-01"}
        mine = {"dry_run": False, "loans": [loan], "companies": [{"area": "b2", "participation": "u3 | B"}],
                "account_mirrors": [{"a": "u4", "b": "u5", "from_date": ""}], "not_book": [{"key": "u1|#kontor-z-2026-01", "text": "Zins"}]}
        file = {"dry_run": False, "loans": [dict(loan, active=True), dict(loan, name="Neu", loan_account="u9 | N")],
                "companies": [{"area": "b2", "participation": "u3 | B", "threshold": 500}], "account_mirrors": [{"a": "u4", "b": "u5", "from_date": ""}, {"a": "u6", "b": "u7"}],
                "not_book": [{"key": "u8|#kontor-z-2026-02", "text": "x"}, "odd"]}
        got = R(mine, file)
        self.assertFalse(got["dry_run"])
        self.assertEqual([bool(r.get("review")) for r in got["loans"]], [False, True])                # the same rule: as it was; a new one waits
        self.assertEqual([bool(r.get("review")) for r in got["companies"]], [True])                   # changed: waits
        self.assertEqual([bool(r.get("review")) for r in got["account_mirrors"]], [False, True])
        self.assertEqual(sorted(x["key"] for x in got["not_book"]), ["u1|#kontor-z-2026-01", "u8|#kontor-z-2026-02"])
        self.assertTrue(all(r.get("review") is True for sec in ("loans", "companies", "account_mirrors") for r in self.MA.merged_config(got)[sec] if r.get("review")))
        # a rule still to confirm here (from the assistant): the file has it without the mark -- still to confirm
        got = R(dict(mine, loans=[dict(loan, review=True)]), file)
        self.assertEqual([bool(r.get("review")) for r in got["loans"]], [True, True])
        # asking first (here, or because the file says so): everything waits for you anyway -- nothing is marked
        for a, b in ((dict(mine, dry_run=True), file), (mine, dict(file, dry_run=True))):
            got = R(a, b)
            self.assertTrue(got["dry_run"]); self.assertFalse(any(r.get("review") for sec in ("loans", "companies", "account_mirrors") for r in got[sec]))
        for odd in ({"loans": "x", "not_book": 5}, {"loans": [1, None], "companies": {"a": 1}}):       # the wrong kind of value: no error
            self.assertFalse(R(mine, dict(file, **odd))["dry_run"])


class CommandLine(unittest.TestCase):
    """kontor.py in the terminal: only these commands, the password only with the current one (or Touch ID), uninstall goes
    on when the settings are damaged (and takes the demo's folder), install waits until the service may run."""

    def setUp(self):
        import kontor
        self.K, self.dir = kontor, tempfile.mkdtemp(prefix="kontor-cli-")
        self._old = kontor.DATA_DIR
        kontor.DATA_DIR = self.dir

    def tearDown(self):
        self.K.DATA_DIR = self._old
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_password_with_the_key_file(self):
        """kontor.py password once the key file holds the key: the current password (or Touch ID) opens it, the new one wraps it
        -- the data key stays the same, the old password opens nothing any more."""
        import argparse
        import access
        key = os.urandom(32)
        storage.Store(self.dir, key).save("config.json", {})
        self.assertTrue(access.complete(self.dir, key, "altes-passwort-123"))
        opens = lambda pw: access.unlock_password(self.dir, pw)
        offline = lambda: storage.Store(self.dir, key).load("auth.json")          # the iPhone's check value follows the password
        with mock.patch.object(self.K.time, "sleep"):
            with mock.patch.object(self.K.getpass, "getpass", side_effect=["falsch"] * 3):
                self.assertEqual(self.K.cmd_passwort(argparse.Namespace()), 1)
            self.assertEqual(opens("altes-passwort-123"), (key, "password")); self.assertIsNone(offline())
            with mock.patch.object(self.K.getpass, "getpass", side_effect=["altes-passwort-123", "neues-passwort-456", "neues-passwort-456"]):
                self.assertEqual(self.K.cmd_passwort(argparse.Namespace()), 0)
        self.assertIsNone(opens("altes-passwort-123")); self.assertEqual(opens("neues-passwort-456"), (key, "password"))
        self.assertTrue(offline()["offline"])
        se = FakeEnclave()
        for p in se.patches():
            p.start(); self.addCleanup(p.stop)
        self.assertTrue(access.set_touchid(self.dir, key, True))
        with mock.patch.object(self.K.getpass, "getpass", side_effect=["drittes-passwort-789", "drittes-passwort-789"]):
            self.assertEqual(self.K.cmd_passwort(argparse.Namespace()), 0)          # forgotten: Touch ID (or the Mac's password) instead
        self.assertEqual(se.asked, 1); self.assertEqual(opens("drittes-passwort-789"), (key, "password"))
        self.assertEqual(access.unlock_touchid(self.dir), (key, "touchid"))      # Touch ID's entry stays

    def test_only_these_commands(self):
        """Everything that reads or changes your data goes through the interface (signed in) -- not through the terminal."""
        import contextlib
        import io
        for cmd in ("run", "status", "accounts", "check", "package-export", "package-import", "diagnostics", "update", "tls"):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.K.main([cmd])

    def _uninstall(self, program):
        """cmd_uninstall with a made-up program folder, launchd file and temporary folder (never this Mac's own)."""
        import argparse
        import contextlib
        import io
        import service as MA
        out = io.StringIO()
        with mock.patch.object(self.K, "HERE", self.prog), mock.patch.object(MA.updates, "plist_path", lambda label=MA.updates.LABEL: os.path.join(self.prog, "none.plist")), \
                mock.patch.object(tempfile, "tempdir", self.tmp), mock.patch.object(self.K.getpass, "getpass", return_value=self.PW), \
                mock.patch.object(self.K.time, "sleep"), contextlib.redirect_stdout(out):
            code = self.K.cmd_uninstall(argparse.Namespace(yes=True, program=program))
        return code, out.getvalue()

    PW = "ein-langes-passwort"

    def _installed(self):
        import access
        self.prog, self.tmp = tempfile.mkdtemp(prefix="kontor-prog-"), tempfile.mkdtemp(prefix="kontor-tmp-")
        self.addCleanup(shutil.rmtree, self.prog, True); self.addCleanup(shutil.rmtree, self.tmp, True)
        for f in ("kontor.py", "src/server/service.py", "VERSION"):
            os.makedirs(os.path.dirname(os.path.join(self.prog, f)), exist_ok=True); open(os.path.join(self.prog, f), "w").close()
        os.makedirs(os.path.join(self.prog, "Belege")); open(os.path.join(self.prog, "Belege", "Rechnung.pdf"), "w").close()      # receipts kept in the program folder
        key = os.urandom(32)
        st = storage.Store(self.dir, key)
        st.save("config.json", {"receipts": {"folder": os.path.join(self.prog, "Belege")}}); st.save("state.json", {"b": 1})
        self.assertTrue(access.complete(self.dir, key, self.PW))
        return st

    def test_uninstall_goes_on_when_the_settings_are_damaged(self):
        """config.json.enc damaged for good (the key is right: it opens the state): uninstalling must still be possible --
        before, it stopped with "nothing is deleted" and there was no way left. Only the program folder stays then: receipts
        or linked documents may lie in it, and the settings would have said where."""
        st = self._installed()
        p = st.path("config.json")
        raw = open(p, "rb").read()
        with open(p, "wb") as f:
            f.write(raw[:-5])
        code, out = self._uninstall(program=True)
        self.assertEqual(code, 0, out)
        self.assertFalse([n for n in os.listdir(self.dir) if n.endswith(".enc")] if os.path.isdir(self.dir) else [])
        self.assertFalse(os.path.exists(os.path.join(self.dir, storage.KEY_FILE)))            # the key went with the data
        self.assertTrue(os.path.exists(os.path.join(self.prog, "kontor.py"))); self.assertTrue(os.path.exists(os.path.join(self.prog, "Belege", "Rechnung.pdf")))
        self.assertIn(self.K.tr("s_deinstall_programm_bleibt"), out)

    def test_uninstall_with_settings_that_are_no_settings(self):
        st = self._installed()
        st.write_bytes("config.json", b"{kaputt")
        code, out = self._uninstall(program=False)
        self.assertEqual(code, 0, out); self.assertFalse(os.path.exists(st.path("config.json")))
        self.assertNotIn(self.K.tr("s_deinstall_programm_bleibt"), out)                   # (nobody asked for the program folder)

    def test_uninstall_stops_when_the_settings_cannot_be_read_right_now(self):
        """What may pass (openssl does not answer, the disk) is not "damaged": nothing is deleted, the next try works."""
        st = self._installed()
        with mock.patch.object(storage, "_openssl", side_effect=storage.StoreError("openssl")):
            code, out = self._uninstall(program=True)
        self.assertEqual(code, 1)
        self.assertTrue(os.path.exists(st.path("config.json"))); self.assertTrue(os.path.exists(os.path.join(self.dir, storage.KEY_FILE)))
        self.assertTrue(os.path.exists(os.path.join(self.prog, "kontor.py")))

    def test_uninstall_takes_the_demo_folder(self):
        """The demo's folder lies in the temporary folder (receipts uploaded in it are not encrypted); only the service removed
        it, at its own end or its next start -- uninstalling from the terminal left it there."""
        self._installed()
        demo = os.path.join(self.tmp, "kontor-demo-abc123")
        os.makedirs(os.path.join(demo, "Belege")); open(os.path.join(demo, "Belege", "Beleg.pdf"), "w").close()
        other = os.path.join(self.tmp, "etwas-anderes"); os.makedirs(other)
        code, out = self._uninstall(program=True)
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.exists(demo)); self.assertTrue(os.path.exists(other))
        self.assertFalse(os.path.exists(os.path.join(self.prog, "kontor.py")))            # settings read: the program folder goes as asked ...
        self.assertTrue(os.path.exists(os.path.join(self.prog, "Belege", "Rechnung.pdf")))     # ... and the receipts in it stay

    def test_uninstall_refused_leaves_the_service_running(self):
        """Folders that do not look like Kontor's (the data folder inside the program folder, with --program): said before
        anything is touched -- before, the service was stopped first and stayed off until the next sign-in at the Mac."""
        import types
        st = self._installed()
        inner = os.path.join(self.prog, "Daten")
        shutil.copytree(self.dir, inner)
        stopped = []
        with mock.patch.object(self.K, "DATA_DIR", inner), mock.patch.object(self.K, "stop_service", lambda: stopped.append(1)), \
                mock.patch.object(self.K, "sys", types.SimpleNamespace(platform="darwin")):
            code, out = self._uninstall(program=True)
        self.assertEqual((code, stopped), (1, []), out)
        self.assertIn(self.K.tr("s_deinstall_ordner_unklar") % os.path.realpath(self.prog), out)
        self.assertTrue(os.path.exists(os.path.join(inner, "config.json.enc"))); self.assertTrue(os.path.exists(os.path.join(self.prog, "kontor.py")))
        self.assertTrue(os.path.exists(st.path("config.json")))

    def test_the_address_on_this_mac_is_always_http(self):
        """A certificate serves the address for other devices; on 127.0.0.1 Kontor answers with http only -- `kontor.py open`
        and the line of the installation named https once a certificate was set, and the page did not load."""
        for ui in ({}, {"port": 9321}, {"port": 9321, "tls_cert": "/x/mac.example.ts.net.crt", "tls_key": "/x/mac.example.ts.net.key", "bind": "100.64.1.2"}):
            self.assertEqual(self.K.ui_url({"ui": ui}), "http://127.0.0.1:%d/" % (ui.get("port") or 8765), ui)

    def test_the_question_before_uninstalling_follows_the_language(self):
        import argparse
        import i18n
        asked = []
        try:
            for lang, hint in (("de", "[j/N]"), ("en", "[y/N]")):
                i18n.set_lang(lang)
                with mock.patch("builtins.input", side_effect=lambda q: asked.append(q) or "n"), mock.patch("builtins.print"):
                    self.assertEqual(self.K.cmd_uninstall(argparse.Namespace(yes=False, program=False)), 1)
                self.assertTrue(asked[-1].rstrip().endswith(hint), asked[-1]); self.assertIn(self.K.tr("deinstall_frage"), asked[-1])
        finally:
            i18n.set_lang("de")

    def test_uninstall_stops_without_the_key_file(self):
        """Encrypted data without their key file (nothing to confirm with): nothing is deleted."""
        import argparse
        st = self._installed()
        os.remove(os.path.join(self.dir, storage.KEY_FILE))
        self.assertEqual(self.K.cmd_uninstall(argparse.Namespace(yes=True, program=False)), 1)
        self.assertTrue(os.path.exists(st.path("config.json")))

    def test_install_waits_until_the_service_may_run(self):
        """macOS refuses the service (Login Items: background switched off): install says so, opens that page in System
        Settings, loads again until it is allowed and the service answers; without a terminal it gives up after half a minute."""
        import contextlib
        import io
        clock, calls, state = [0.0], [], {"allowed_after": 3, "loads": 0}

        def run(cmd, **kw):
            calls.append(cmd[:2])
            if cmd[:2] == ["launchctl", "load"]:
                state["loads"] += 1
            loaded = state["loads"] >= state["allowed_after"]
            return subprocess.CompletedProcess(cmd, 0 if (cmd[1] != "print" or loaded) else 113, "", "")
        with mock.patch.object(self.K.subprocess, "run", side_effect=run), \
                mock.patch.object(self.K.time, "sleep", side_effect=lambda s: clock.__setitem__(0, clock[0] + s)), \
                mock.patch.object(self.K.time, "time", side_effect=lambda: clock[0]), \
                mock.patch.object(self.K, "service_answers", side_effect=lambda port: state["loads"] >= state["allowed_after"]), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.K.load_service()
            self.assertTrue(self.K.wait_for_service(8765, interactive=True))
        self.assertIn(["open", "x-apple.systempreferences:com.apple.LoginItems-Settings.extension"], calls)
        self.assertEqual(calls.count(["open", "x-apple.systempreferences:com.apple.LoginItems-Settings.extension"]), 1)
        self.assertIn(self.K.tr("s_hintergrund_erlauben"), out.getvalue()); self.assertIn(self.K.tr("s_dienst_laeuft"), out.getvalue())
        # allowed from the start: no hint, nothing opened
        calls.clear(); state.update(allowed_after=0, loads=0)
        with mock.patch.object(self.K.subprocess, "run", side_effect=run), \
                mock.patch.object(self.K, "service_answers", return_value=True), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertTrue(self.K.wait_for_service(8765, interactive=False))
        self.assertEqual(out.getvalue(), ""); self.assertNotIn("open", [c[0] for c in calls])
        # never allowed, no terminal: gives up
        clock[0] = 0.0; state.update(allowed_after=10 ** 9, loads=0)
        with mock.patch.object(self.K.subprocess, "run", side_effect=run), \
                mock.patch.object(self.K.time, "sleep", side_effect=lambda s: clock.__setitem__(0, clock[0] + s)), \
                mock.patch.object(self.K.time, "time", side_effect=lambda: clock[0]), \
                mock.patch.object(self.K, "service_answers", return_value=False), contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(self.K.wait_for_service(8765, interactive=False))
            self.assertLessEqual(clock[0], 40)


class _Store:
    def __init__(self, d):
        self.data_dir, self._d = d, {}

    def load(self, name, default=None):
        return self._d.get(name, default)

    def save(self, name, obj):
        self._d[name] = obj


class ReceiptLinks(unittest.TestCase):
    """A file counts as in the receipts folder only where it really is: a link in it to a file elsewhere is neither linked
    nor listed; links within the folder and a folder that is itself a link keep working."""

    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="kontor-bl-")
        self.real = os.path.join(self.base, "iCloud-Belege")
        os.makedirs(os.path.join(self.real, "2026"))
        self.folder = os.path.join(self.base, "Belege")
        os.symlink(self.real, self.folder)                        # the receipts folder itself a link (e.g. into iCloud Drive)
        with open(os.path.join(self.real, "2026", "Rechnung.pdf"), "wb") as f:
            f.write(b"%PDF-1.4 innen")
        os.symlink(os.path.join(self.real, "2026", "Rechnung.pdf"), os.path.join(self.real, "Kopie.pdf"))     # a link within
        self.secret = os.path.join(self.base, "geheim.pdf")
        with open(self.secret, "wb") as f:
            f.write(b"%PDF-1.4 geheim")
        os.symlink(self.secret, os.path.join(self.real, "2026", "Fremd.pdf"))       # a link to a file elsewhere
        data = os.path.join(self.base, "data"); os.makedirs(data)
        self.bl = Belege(_Store(data), {"receipts": {"folder": self.folder}})

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def test_links(self):
        self.assertTrue(self.bl.link_existing(None, "2026/Rechnung.pdf"))
        self.assertTrue(self.bl.link_existing(None, "Kopie.pdf"))                     # within the folder: fine
        with self.assertRaises(ValueError):
            self.bl.link_existing(None, "2026/Fremd.pdf")                            # elsewhere: refused
        with self.assertRaises(ValueError):
            self.bl.link_existing(None, "../geheim.pdf")
        listed = {x["path"] for x in self.bl.listing()}
        self.assertIn("2026/Rechnung.pdf", listed); self.assertIn("Kopie.pdf", listed); self.assertNotIn("2026/Fremd.pdf", listed)
        self.assertFalse(self.bl.inside(os.path.join(self.folder, "2026", "Fremd.pdf")))

    def _legacy(self, pfad):
        """An entry as an earlier version could have made it (before links were checked)."""
        e = {"id": "alt%03d" % len(self.bl.entries()), "tx_id": None, "date": "2026-03-01", "path": pfad, "name": "Alt"}
        self.bl.entries().append(e)
        self.bl._save()                          # (as it left it: in the index on the disk)
        return e

    def test_export_holds_nothing_from_elsewhere(self):
        import zipfile
        self._legacy("2026/Fremd.pdf")
        self.bl.link_existing(None, "2026/Rechnung.pdf")
        with zipfile.ZipFile(self.bl.export_zip(None, None, {})) as z:
            content = b"".join(z.read(n) for n in z.namelist())
        self.assertIn(b"innen", content); self.assertNotIn(b"geheim", content)
        self.assertIsNone(self.bl.servable(self.bl.entries()[0]))
        self.assertIn("2026/Fremd.pdf", self.bl.check())                    # shown as missing, as it is not handed out

    def test_the_list_holds_no_formulas(self):
        """The list in the export (CSV) is opened in a spreadsheet: a name from the bank or a note that starts like a formula
        stays text."""
        import zipfile
        e = self.bl.link_existing(None, "2026/Rechnung.pdf")
        e.update(name='=HYPERLINK("http://x.invalid";"Rechnung")', note="@SUM(1+1)", amount=-12.5, date="2026-03-01")
        with zipfile.ZipFile(self.bl.export_zip(None, None, {})) as z:
            rows = z.read("Belege.csv").decode("utf-8").splitlines()
        self.assertEqual(len(rows), 2)
        self.assertIn(";\"'=HYPERLINK(", rows[1]); self.assertIn(";'@SUM(1+1);", rows[1]); self.assertIn(";-12,50;", rows[1])      # amounts stay numbers
        import excel, io
        wb = excel.workbook([excel.Sheet("Blatt", ["Text", "Zahl"], [["Miete\x0bMärz\x00", float("nan")], ["=1+1", float("inf")], ["ok", 1.5]])])
        with zipfile.ZipFile(io.BytesIO(wb)) as z:
            sheet = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
        from xml.dom import minidom
        minidom.parseString(sheet)                                          # opens: no character XML forbids
        self.assertIn("MieteMärz", sheet); self.assertNotIn("nan", sheet.lower()); self.assertNotIn("inf<", sheet.lower()); self.assertIn("<v>1.5</v>", sheet)
        self.assertIn(">=1+1<", sheet); self.assertNotIn("<f>", sheet)      # a text, not a formula

    def test_a_workbook_with_two_sheets_of_one_name_opens(self):
        """Excel refuses a file with two sheets called alike -- it compares without case, and no name is longer than 31 characters."""
        import excel, io, zipfile
        long = "Wohnhaus an der langen Musterstraße"
        wb = excel.workbook([excel.Sheet(n, ["A"], [[1]]) for n in ("Plan", "plan", "Plan (2)", long, long, "PLAN")])
        with zipfile.ZipFile(io.BytesIO(wb)) as z:
            names = re.findall(r'<sheet name="([^"]*)"', z.read("xl/workbook.xml").decode("utf-8"))
        self.assertEqual(len(names), 6); self.assertEqual(len({n.lower() for n in names}), 6, names)
        self.assertTrue(all(len(n) <= 31 for n in names), names); self.assertEqual(names[0], "Plan")

    def test_every_file_once_in_the_export_under_a_name_of_its_own(self):
        """Two receipts linked from outside whose files have the same name went into the export under one name: unpacked, only
        one of them was there. Every file is in the archive once, under a name of its own -- the one its line of the list
        names. The archive and its list are named in the language set; the folders receipts are filed in are not."""
        import i18n, receipts, warnings, zipfile
        for d, name, text in (("a", "Rechnung.pdf", b"eins"), ("b", "Rechnung.pdf", b"zwei"), ("c", "RECHNUNG.pdf", b"drei")):
            os.makedirs(os.path.join(self.base, d))
            with open(os.path.join(self.base, d, name), "wb") as f:
                f.write(b"%PDF-1.4 " + text)
        with open(os.path.join(self.real, "Belege.csv"), "wb") as f:              # a receipt named like the list itself
            f.write(b"a;b\n")
        tx = lambda i: {"id": i, "date": "2026-01-0%d" % i, "amount": -10.0 * i, "name": "Laden %d" % i}
        one = self.bl.link_external(tx(1), os.path.join(self.base, "a", "Rechnung.pdf"))
        two = self.bl.link_external(tx(2), os.path.join(self.base, "b", "Rechnung.pdf"))
        three = self.bl.link_external(tx(3), os.path.join(self.base, "c", "RECHNUNG.pdf"))     # only upper and lower case differ: one name on a Mac's disk
        self.bl.link_external(tx(4), os.path.join(self.base, "a", "Rechnung.pdf"))             # the first file again, for another transaction
        self.bl.link_existing(tx(5), "2026/Rechnung.pdf"); self.bl.link_existing(tx(6), "2026/Rechnung.pdf")
        own = self.bl.link_existing(tx(7), "Belege.csv")
        gone = self.bl.link_external(tx(8), os.path.join(self.base, "b", "Rechnung.pdf"))
        gone["path"] = os.path.join(self.base, "b", "Fehlt.pdf")                               # its file is lacking: listed as it was linked, nothing packed
        self.assertEqual(len({e["id"] for e in (one, two, three)}), 3)
        with warnings.catch_warnings():
            warnings.simplefilter("error")                                                     # (zipfile warns of a name written twice)
            target = self.bl.export_zip(None, None, {})
        self.assertEqual(os.path.basename(target), "Belege_alle_alle.zip")
        want = {"external/Rechnung.pdf": b"%PDF-1.4 eins", "external/Rechnung_%s.pdf" % two["id"]: b"%PDF-1.4 zwei", "external/RECHNUNG_%s.pdf" % three["id"]: b"%PDF-1.4 drei",
                "2026/Rechnung.pdf": b"%PDF-1.4 innen", "Belege_%s.csv" % own["id"]: b"a;b\n"}
        with zipfile.ZipFile(target) as z:
            names = z.namelist()
            self.assertEqual(({n: z.read(n) for n in names if n != "Belege.csv"}, len(names), len({n.casefold() for n in names})), (want, 6, 6))
            rows = [r.split(";") for r in z.read("Belege.csv").decode("utf-8-sig").splitlines()]
            out = os.path.join(self.base, "unpacked"); z.extractall(out)
        self.assertEqual(sorted(os.listdir(os.path.join(out, "external"))), sorted(n.split("/")[1] for n in want if n.startswith("external/")))     # all three, unpacked
        self.assertEqual((rows[0][5], [r[5] for r in rows[1:]]), ("Datei", ["external/Rechnung.pdf", "external/Rechnung_%s.pdf" % two["id"], "external/RECHNUNG_%s.pdf" % three["id"],
                                                                         "external/Rechnung.pdf", "2026/Rechnung.pdf", "2026/Rechnung.pdf", "Belege_%s.csv" % own["id"], gone["path"]]))
        filed = lambda: Belege(self.bl.store, {"receipts": {"folder": self.folder, "subfolder": "{entity}/{account}"}}).subfolder({"date": "2026-03-04"})
        self.assertEqual((filed(), receipts._safe("???")), (os.path.join("Allgemein", "Konto"), "Beleg"))
        i18n.set_lang("en")
        try:
            target = self.bl.export_zip("2026", None, {})
            self.assertEqual(os.path.basename(target), "Receipts_2026_all.zip")
            with zipfile.ZipFile(target) as z:
                self.assertEqual((len(z.namelist()), z.read("Receipts.csv").decode("utf-8-sig").splitlines()[0].split(";")[:2]), (6, ["Date", "Amount"]))
            self.assertEqual((filed(), receipts._safe("???")), (os.path.join("Allgemein", "Konto"), "Beleg"))      # filed under the same names in every language
        finally:
            i18n.set_lang("de")
        for year in ("../../x", "/tmp/x", "`touch x`", "2026/..", "２０２６", "20261", "26"):              # a year names the archive: nothing else does
            with self.assertRaises(ValueError, msg=year):
                self.bl.export_zip(year, None, {})
        self.assertEqual(sorted(os.listdir(os.path.join(self.folder, "Export"))), ["Belege_alle_alle.zip", "Receipts_2026_all.zip"])
        self.assertFalse([x for x in self.bl.listing() if x["path"].startswith("Export")])       # (an export is no receipt)

    def test_delete_never_reaches_outside(self):
        other = os.path.join(self.base, "Andere", "Sub"); os.makedirs(other)
        with open(os.path.join(self.base, "Andere", "Rechnung.pdf"), "wb") as f:
            f.write(b"%PDF-1.4 fremd")
        with open(os.path.join(self.real, "Rechnung.pdf"), "wb") as f:
            f.write(b"%PDF-1.4 innen")
        os.symlink(other, os.path.join(self.real, "Archiv"))
        e = self.bl.link_existing(None, "Archiv/../Rechnung.pdf")
        self.assertEqual(e["path"], "Rechnung.pdf")                         # stored as it is checked
        legacy = self._legacy("Archiv/../Rechnung.pdf")                     # an older entry with the raw path
        self.assertTrue(self.bl.remove(legacy["id"], delete_file=True))
        self.assertTrue(os.path.exists(os.path.join(self.base, "Andere", "Rechnung.pdf")))
        self.assertTrue(self.bl.remove(e["id"], delete_file=True))
        self.assertFalse(os.path.exists(os.path.join(self.real, "Rechnung.pdf")))     # really in the folder: deleted
        self.assertTrue(os.path.exists(os.path.join(self.base, "Andere", "Rechnung.pdf")))

    def test_upload_into_a_linked_subfolder_stays_viewable(self):
        cloud = os.path.join(self.base, "Cloud", "2025"); os.makedirs(cloud)
        os.symlink(cloud, os.path.join(self.real, "2025"))                   # subfolder {year} a link (e.g. into iCloud Drive)
        bl = Belege(self.bl.store, {"receipts": {"folder": self.folder, "subfolder": "{year}"}})
        e = bl.add_bytes({"id": 7, "date": "2025-03-01", "amount": -12.5, "name": "Laden"}, "beleg.pdf", b"%PDF-1.4 hoch")
        self.assertTrue(os.path.isfile(os.path.join(cloud, os.path.basename(e["path"]))))
        self.assertEqual(bl.servable(e), bl.full_path(e))                    # viewable as before
        self.assertNotIn(e["path"], bl.check())
        with open(os.path.join(cloud, "fremd.pdf"), "wb") as f:
            f.write(b"%PDF-1.4 nicht von Kontor")
        other = self._legacy_in(bl, "2025/fremd.pdf")
        self.assertTrue(bl.remove(other["id"], delete_file=True))
        self.assertTrue(os.path.isfile(os.path.join(cloud, "fremd.pdf")))       # behind a link and not put there by Kontor: stays
        self.assertTrue(bl.remove(e["id"], delete_file=True))
        self.assertFalse(os.path.isfile(os.path.join(cloud, os.path.basename(e["path"]))))    # Kontor's own upload: deleted as before
        os.makedirs(os.path.join(self.base, ".ssh")); os.symlink(os.path.join(self.base, ".ssh"), os.path.join(self.real, "Schluessel"))
        with open(os.path.join(self.base, ".ssh", "id.pdf"), "wb") as f:
            f.write(b"%PDF-1.4 schluessel")
        self.assertIsNone(bl.servable(self._legacy_in(bl, "Schluessel/id.pdf")))   # a link into a hidden folder: not handed out

    def test_case_and_data_volume_spellings_do_not_bypass_the_checks(self):
        import receipts
        home = os.path.expanduser("~")
        old = receipts.FOLD_CASE
        receipts.FOLD_CASE = True                                              # as on macOS
        try:
            for p in (os.path.join(home, "library", "Messages", "Attachments", "IMG.heic"),
                      "/System/Volumes/Data" + os.path.join(home, "Library", "Messages", "IMG.heic"),
                      os.path.join(self.bl.store.data_dir.upper(), "x.pdf")):
                self.assertFalse(self.bl.external_ok(p), p)
            self.assertTrue(self.bl.external_ok(os.path.join(home, "library", "Mobile Documents", "com~apple~CloudDocs", "a.pdf")))
            self.assertTrue(self.bl.external_ok(os.path.join(home, "Documents", "Rechnung.pdf")))
        finally:
            receipts.FOLD_CASE = old

    def _legacy_in(self, bl, pfad):
        e = {"id": "alt-x%d" % len(bl.entries()), "tx_id": None, "date": "2026-03-01", "path": pfad, "name": "Alt"}
        bl.entries().append(e)
        bl._save()
        return e


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ReceiptStoredOnce(unittest.TestCase):
    """A receipt uploaded again with the same bytes (one invoice for several transactions) is linked to the file Kontor has
    for it already, not stored twice -- never to a file outside the folder, a link leading out, or one the user put into the
    folder himself and never gave Kontor; the file goes only with the last entry that uses it."""

    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="kontor-bl1-")
        self.folder = os.path.join(self.base, "Belege")
        os.makedirs(self.folder)
        data = os.path.join(self.base, "data"); os.makedirs(data)
        self.bl = Belege(_Store(data), {"receipts": {"folder": self.folder}})
        self.t1 = {"id": 1, "date": "2026-03-01", "amount": -40.0, "name": "Handwerker"}
        self.t2 = {"id": 2, "date": "2026-04-01", "amount": -60.0, "name": "Handwerker"}

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def files(self):
        return sorted(os.path.relpath(os.path.join(r, f), self.folder) for r, _, fs in os.walk(self.folder) for f in fs)

    def test_same_bytes_linked_once(self):
        pdf = b"%PDF-1.4 eine Rechnung fuer zwei Zahlungen"
        a = self.bl.add_bytes(self.t1, "Rechnung.pdf", pdf, "Anzahlung")
        self.assertNotIn("same", a)
        b = self.bl.add_bytes(self.t2, "Rechnung (1).PDF", pdf, "Rest")
        self.assertEqual((b["same"], b["path"], b["tx_id"], b["note"], b["original"], b["size_bytes"]),
                         ("linked", a["path"], 2, "Rest", "Rechnung (1).PDF", len(pdf)))
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual(self.files(), [a["path"]])                                  # one file, two entries
        self.assertEqual(self.bl.counts(), {1: 1, 2: 1})
        c = self.bl.add_bytes(self.t2, "nochmal.pdf", pdf)                            # again for the same transaction: nothing new
        self.assertEqual((c["same"], c["id"], c["note"]), ("had", b["id"], "Rest"))
        self.assertEqual(len(self.bl.entries()), 2)
        d = self.bl.add_bytes(self.t2, "Rechnung.pdf", pdf[:-1] + b"X")               # the same size, other bytes: a file of its own
        self.assertNotIn("same", d); self.assertEqual(len(self.files()), 2)
        self.assertNotIn("same", self.bl.add_bytes(self.t2, "Rechnung.txt", pdf))     # another type: a file of its own
        self.assertEqual(len(self.files()), 3)
        self.assertEqual(self.bl.add_bytes(None, "lose.pdf", pdf)["same"], "linked")  # without a transaction as well
        self.assertEqual(self.bl.add_bytes(None, "lose.pdf", pdf)["same"], "had")
        self.assertEqual(len(self.files()), 3)
        # the file goes only with the last entry that uses it
        for e in (a, b):
            self.assertTrue(self.bl.remove(e["id"], delete_file=True))
            self.assertTrue(os.path.isfile(os.path.join(self.folder, a["path"])))
        loose = next(e for e in self.bl.entries() if e["tx_id"] is None)
        self.assertTrue(self.bl.remove(loose["id"], delete_file=True))
        self.assertFalse(os.path.exists(os.path.join(self.folder, a["path"])))

    def test_shared_by_the_place_not_the_spelling(self):
        bl = Belege(self.bl.store, {"receipts": {"folder": self.folder, "subfolder": "."}})     # receipts right in the folder: "./name"
        a = bl.add_bytes(self.t1, "Rechnung.pdf", b"%PDF-1.4 punkt")
        b = bl.add_bytes(self.t2, "Rechnung.pdf", b"%PDF-1.4 punkt")
        self.assertEqual(b["same"], "linked"); self.assertEqual(bl.full_path(a), bl.full_path(b))
        self.assertTrue(bl.remove(b["id"], delete_file=True))
        self.assertTrue(os.path.isfile(bl.full_path(a)))                              # transaction 1 still has it
        self.assertEqual(bl.check(), [])

    def test_a_file_put_into_the_folder_by_hand_is_not_taken(self):
        os.makedirs(os.path.join(self.folder, "Vertraege"))
        mine = os.path.join(self.folder, "Vertraege", "Mietvertrag.pdf")
        with open(mine, "wb") as f:
            f.write(b"%PDF-1.4 Vertrag")
        e = self.bl.add_bytes(self.t1, "scan.pdf", b"%PDF-1.4 Vertrag")
        self.assertNotIn("same", e)                                                   # stored as an upload of its own
        self.assertTrue(self.bl.remove(e["id"], delete_file=True))
        self.assertTrue(os.path.isfile(mine))                                         # the user's own file never hit
        linked = self.bl.link_existing(self.t1, "Vertraege/Mietvertrag.pdf")          # given to Kontor: then it counts
        self.assertEqual(self.bl.add_bytes(self.t2, "scan.pdf", b"%PDF-1.4 Vertrag")["path"], linked["path"])
        os.symlink(os.path.join(self.folder, "weg.pdf"), os.path.join(self.folder, "kaputt.pdf"))     # a broken link in the folder
        self.assertNotIn("same", self.bl.add_bytes(self.t2, "neu.pdf", b"%PDF-1.4 neu"))              # stops nothing

    def test_never_a_file_outside_the_folder(self):
        secret = os.path.join(self.base, "geheim.pdf")
        with open(secret, "wb") as f:
            f.write(b"%PDF-1.4 geheim")
        os.symlink(secret, os.path.join(self.folder, "Fremd.pdf"))                   # a link leading out of the folder
        self.bl.index["entry_list"] += [{"id": "e" * 16, "tx_id": 9, "path": secret, "external": True},     # linked from outside
                                        {"id": "f" * 16, "tx_id": 8, "path": "Fremd.pdf"}]                 # an old entry on the link
        e = self.bl.add_bytes(self.t1, "geheim.pdf", b"%PDF-1.4 geheim")
        self.assertNotIn("same", e)                                                   # stored in the folder as before
        self.assertTrue(self.bl.inside(self.bl.full_path(e)))
        self.assertEqual(self.bl.add_bytes(self.t2, "geheim.pdf", b"%PDF-1.4 geheim")["path"], e["path"])

    def test_a_subfolder_that_is_a_link_counts(self):
        cloud = os.path.join(self.base, "Cloud", "2025"); os.makedirs(cloud)
        os.symlink(cloud, os.path.join(self.folder, "2025"))                          # {year} a link (e.g. into iCloud Drive)
        bl = Belege(self.bl.store, {"receipts": {"folder": self.folder, "subfolder": "{year}"}})
        a = bl.add_bytes(dict(self.t1, date="2025-03-01"), "beleg.pdf", b"%PDF-1.4 wolke")
        b = bl.add_bytes(dict(self.t2, date="2025-05-01"), "beleg.pdf", b"%PDF-1.4 wolke")
        c = bl.add_bytes(dict(self.t2, id=3, date="2026-05-01"), "beleg.pdf", b"%PDF-1.4 wolke")
        self.assertEqual(([b["same"], c["same"]], b["path"], c["path"]), (["linked"] * 2, a["path"], a["path"]))
        self.assertEqual(os.listdir(cloud), [os.path.basename(a["path"])])
        self.assertEqual(bl.servable(b), bl.full_path(a))
        for e in (a, b, c):                                                           # in any order: the file goes with the last
            self.assertTrue(os.path.isfile(bl.full_path(a)))
            self.assertTrue(bl.remove(e["id"], delete_file=True))
        self.assertEqual(os.listdir(cloud), [])
        with open(os.path.join(cloud, "fremd.pdf"), "wb") as f:                       # not put there by Kontor: never deleted
            f.write(b"%PDF-1.4 fremd")
        bl.index["entry_list"].append({"id": "a" * 16, "tx_id": 5, "path": "2025/fremd.pdf"})
        d = bl.add_bytes(dict(self.t1, date="2025-01-01"), "x.pdf", b"%PDF-1.4 fremd")
        self.assertEqual((d["same"], d.get("made")), ("linked", None))
        self.assertTrue(bl.remove("a" * 16, delete_file=True)); self.assertTrue(bl.remove(d["id"], delete_file=True))
        self.assertTrue(os.path.isfile(os.path.join(cloud, "fremd.pdf")))


class LinkedFilesOpenAsDocuments(unittest.TestCase):
    """A linked file opens in its own app only when it is a document (service.DOCUMENTS); a page, a script, a program, an
    archive or anything that only looks like a document is shown in Finder, never opened (3.16.61)."""

    def test_only_documents_open(self):
        import service
        d = tempfile.mkdtemp(prefix="kontor-doc-")
        self.addCleanup(shutil.rmtree, d, True)
        made = {}
        for name in ("Rechnung.pdf", "Auszug.CSV", "Seite.html", "Start.command", "run.sh", "Archiv.zip", "Werkzeug.py", "Notiz"):
            made[name] = os.path.join(d, name)
            with open(made[name], "w") as f:
                f.write("x")
        made["Programm.app"] = os.path.join(d, "Programm.app"); os.makedirs(os.path.join(made["Programm.app"], "Contents"))
        made["Beleg.pdf.app"] = os.path.join(d, "Beleg.pdf.app"); os.makedirs(made["Beleg.pdf.app"])
        made["Tabelle.numbers"] = os.path.join(d, "Tabelle.numbers"); os.makedirs(made["Tabelle.numbers"])      # a package: a folder
        calls = []
        with mock.patch.object(service.subprocess, "Popen", side_effect=lambda cmd, *a, **k: calls.append(cmd)):
            for name, path in sorted(made.items()):
                calls.clear()
                service.open_document(path)
                opened = calls == [["open", os.path.abspath(path)]]
                self.assertEqual(opened, name in ("Rechnung.pdf", "Auszug.CSV"), (name, calls))
                if not opened:
                    self.assertEqual(calls, [["open", "-R", os.path.abspath(path)]], name)       # shown in its folder, selected


class LinkedDocuments(unittest.TestCase):
    """A file linked to an investment (doc_links) is handed out only where it really is (links followed: the link and where
    it leads): in the home folder or on a drive, nothing hidden on the way, not the Library but its cloud folders, no Library or
    backup also in a Mac's copy, not Kontor's data folder; a document type, not too large; read as the file checked."""

    def setUp(self):
        import doc_links
        self.D = doc_links
        self.base = tempfile.mkdtemp(prefix="kontor-home-")
        self.addCleanup(shutil.rmtree, self.base, True)
        env = mock.patch.dict(os.environ, {"HOME": self.base})
        env.start(); self.addCleanup(env.stop)
        self.data = os.path.join(self.base, "Library", "Application Support", "Kontor")
        os.makedirs(self.data)
        self.folder = os.path.join(self.base, "Documents", "Immobilien", "Parkweg")
        for rel, data in {"Exposé.pdf": b"%PDF expose", "Foto.JPG": b"jpg", "Darlehen.docx": b"PK d", "Skript.sh": b"echo", "Bild.svg": b"<svg/>",
                          "wallet.kdbx": b"SECRET vault"}.items():
            os.makedirs(self.folder, exist_ok=True)
            with open(os.path.join(self.folder, rel), "wb") as f:
                f.write(data)
        os.makedirs(os.path.join(self.folder, ".git")); open(os.path.join(self.folder, ".git", "x.pdf"), "wb").close()
        self.secret = os.path.join(self.base, "Documents", "geheim.pdf")
        with open(self.secret, "wb") as f:
            f.write(b"%PDF secret")

    def test_where_and_what_is_handed_out(self):
        ok = lambda p: self.D.file_ok(p, self.data)
        f = lambda *p: os.path.join(self.folder, *p)
        real = os.path.realpath
        self.assertEqual(ok(f("Exposé.pdf")), real(f("Exposé.pdf"))); self.assertEqual(ok(f("Foto.JPG")), real(f("Foto.JPG")))
        self.assertEqual(ok(f("Darlehen.docx")), real(f("Darlehen.docx"))); self.assertEqual(ok(self.secret), real(self.secret))
        self.assertEqual(ok("~/Documents/geheim.pdf"), real(self.secret))
        cloud = os.path.join(self.base, "Library", "Mobile Documents", "com~apple~CloudDocs", "Objekte")
        os.makedirs(cloud); open(os.path.join(cloud, "Vertrag.pdf"), "wb").close()
        self.assertTrue(ok(os.path.join(cloud, "Vertrag.pdf")))
        os.makedirs(os.path.join(self.base, "Library", "Containers", "MoneyMoney")); open(os.path.join(self.base, "Library", "Containers", "MoneyMoney", "a.pdf"), "wb").close()
        open(os.path.join(self.data, "k.pdf"), "wb").close()
        os.symlink(f(".git", "x.pdf"), f("Sichtbar.pdf"))                 # a link to a hidden file
        os.symlink(f("wallet.kdbx"), f("Rechnung.pdf"))                    # a link to a file of another type
        os.symlink(os.path.join(self.data, "k.pdf"), f("Daten.pdf"))      # a link into Kontor's data folder
        copy = f("Sicherung", "Mac", "Library", "Messages")                # a Mac's copy: its Library, a backup
        os.makedirs(copy); open(os.path.join(copy, "a.jpg"), "wb").close()
        os.makedirs(f("Sicherung", "Backups.backupdb")); open(f("Sicherung", "Backups.backupdb", "b.pdf"), "wb").close()
        os.makedirs(f("Sicherung", "2026-01-01-120000.previous")); open(f("Sicherung", "2026-01-01-120000.previous", "c.pdf"), "wb").close()
        os.symlink(os.path.join(copy, "a.jpg"), f("Nachricht.jpg"))
        outside = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False); outside.close(); self.addCleanup(os.remove, outside.name)
        for bad in (f("Skript.sh"), f("Bild.svg"), f("wallet.kdbx"), f(".git", "x.pdf"), f("Sichtbar.pdf"), f("Rechnung.pdf"), f("Daten.pdf"),
                    os.path.join(copy, "a.jpg"), f("Nachricht.jpg"), f("Sicherung", "Backups.backupdb", "b.pdf"), f("Sicherung", "2026-01-01-120000.previous", "c.pdf"),
                    os.path.join(self.base, "Library", "Containers", "MoneyMoney", "a.pdf"), os.path.join(self.data, "k.pdf"), outside.name,
                    f("fehlt.pdf"), self.folder, "Documents/geheim.pdf", "", None, 5, f("Exposé.pdf") + "\x00", "/etc/passwd"):
            self.assertIsNone(ok(bad), bad)
        with mock.patch.object(self.D, "MAX_FILE", 5):
            self.assertIsNone(ok(f("Exposé.pdf"))); self.assertTrue(ok(f("Foto.JPG")))
        self.assertEqual(self.D.content_type("a/b.PDF"), ("application/pdf", "inline"))
        self.assertEqual(self.D.content_type("a/b.jpg"), ("image/jpeg", "inline"))
        self.assertEqual(self.D.content_type("a/b.docx"), ("application/octet-stream", "attachment"))
        self.assertEqual(self.D.content_type("a/b.svg"), ("application/octet-stream", "attachment"))
        # drives, and macOS (names differing in case are one, /System/Volumes/Data is the same place)
        place = lambda p: self.D._place_ok(p, self.data)
        self.assertTrue(place("/Volumes/Platte/Akten/a.pdf")); self.assertTrue(place("/Volumes/Platte/a.pdf"))
        for bad in ("/Volumes", "/Volumes/", "/Volumes/Platte/Backups.backupdb/Mac/a.pdf", "/Volumes/Platte/Mac/Library/Mail/a.pdf", "/Volumes/.timemachine/x/a.pdf",
                    "/Volumes/Platte/Mac.sparsebundle/a.pdf", "/Volumesx/Platte/a.pdf", "/mnt/Platte/a.pdf", self.base, "/"):
            self.assertFalse(place(bad), bad)
        with mock.patch.object(self.D, "FOLD_CASE", True):
            self.assertEqual(self.D.canon("/System/Volumes/Data/Volumes/Platte/Akten"), "/volumes/platte/akten")
            self.assertTrue(place("/volumes/platte/akten/a.pdf")); self.assertFalse(place("/volumes/platte/mac/library/mail/a.pdf"))
            os.makedirs(os.path.join(self.base, "LIBRARY", "Mail")); open(os.path.join(self.base, "LIBRARY", "Mail", "m.pdf"), "wb").close()
            self.assertIsNone(ok(os.path.join(self.base, "LIBRARY", "Mail", "m.pdf")))
            self.assertTrue(ok(f("Exposé.pdf")))

    def test_read_takes_only_a_file(self):
        """What is handed out is read as the file checked: a link put there meanwhile, another file put there between looking
        and opening, a pipe (never waited for), a folder, a missing file, one grown too large: none (nothing logged)."""
        p = os.path.join(self.folder, "Exposé.pdf")
        self.assertEqual(self.D.read(p), b"%PDF expose")
        os.symlink(self.secret, os.path.join(self.folder, "Link.pdf"))
        self.assertIsNone(self.D.read(os.path.join(self.folder, "Link.pdf")))
        self.assertIsNone(self.D.read(os.path.join(self.folder, "fehlt.pdf")))
        self.assertIsNone(self.D.read(self.folder))
        os.mkfifo(os.path.join(self.folder, "Rohr.pdf"))
        self.assertIsNone(self.D.read(os.path.join(self.folder, "Rohr.pdf")))
        with mock.patch.object(self.D, "MAX_FILE", 5):
            self.assertIsNone(self.D.read(p))
        with mock.patch.object(self.D, "MAX_FILE", 11):
            self.assertEqual(self.D.read(p), b"%PDF expose")
        other = os.lstat(os.path.join(self.folder, "Foto.JPG"))             # swapped between looking at it and opening it
        with mock.patch.object(self.D.os, "lstat", lambda x: other):
            self.assertIsNone(self.D.read(p))

    def _by_id(self, vol, ino):
        """Stands in for macOS' /.vol: the file with this ID on this volume, in the home folder."""
        for root, _dirs, files in os.walk(self.base):
            for n in files:
                p = os.path.join(root, n)
                st = os.lstat(p)
                if st.st_ino == ino and st.st_dev == os.stat(vol).st_dev:
                    return p
        return None

    def test_a_moved_file_is_found_again(self):
        """A linked file moved or renamed (in Finder, in iCloud Drive from the iPhone) is found again -- by its file ID (the
        file itself), at its path when an app saved a new file there, by Spotlight with the same content (another drive) --,
        but never where nothing is handed out of, never another file that got an ID given anew, never one of other content."""
        D, real = self.D, os.path.realpath
        src = os.path.join(self.folder, "Exposé.pdf")
        doc = dict({"id": "d1", "path": src, "sha": D.digest(D.read(src))}, **D.identity(src))
        self.assertEqual((doc["ino"], doc["size"]), (os.stat(src).st_ino, 11)); self.assertEqual(os.stat(doc["vol"]).st_dev, os.stat(src).st_dev)
        self.assertEqual(D.locate(doc, self.data), (real(src), {}))                  # where it was: nothing to change
        asked = []
        with mock.patch.object(D, "_by_id", self._by_id), mock.patch.object(D, "spotlight", lambda n, z: asked.append((n, z)) or []):
            new = os.path.join(self.base, "Archiv", "2019", "Exposé Parkweg alt.pdf")
            os.makedirs(os.path.dirname(new)); os.rename(src, new)
            self.assertEqual(D.locate(doc, self.data), (real(new), {"path": real(new)}))          # moved and renamed: by its ID
            doc["path"] = real(new)
            for bad in (os.path.join(self.base, ".versteckt", "x.pdf"), os.path.join(self.data, "x.pdf"), os.path.join(self.base, "Library", "Mail", "x.pdf"),
                        os.path.join(self.base, "Archiv", "x.sh")):          # moved where nothing is handed out of: nowhere
                os.makedirs(os.path.dirname(bad), exist_ok=True); os.rename(doc["path"], bad)
                self.assertEqual(D.locate(doc, self.data), (None, {}), bad)
                os.rename(bad, doc["path"])
            self.assertEqual(asked, [("Exposé Parkweg alt.pdf", 11)] * 4)            # (each time also Spotlight: nothing there)
            asked.clear()
            with open(doc["path"] + ".neu", "wb") as f:                       # saved anew in its place: another file, another ID
                f.write(b"%PDF expose, signed")
            os.replace(doc["path"] + ".neu", doc["path"])
            full, change = D.locate(doc, self.data)
            self.assertEqual(full, doc["path"]); self.assertTrue({"ino", "size", "sha"} <= set(change) <= {"ino", "size", "birth", "sha"}, change)
            self.assertEqual((change["size"], change["sha"]), (19, D.digest(b"%PDF expose, signed")))        # (its content as it is now)
            doc.update(change, sha=D.digest(D.read(full)))
            other = os.path.join(self.folder, "Darlehen.docx")                 # an ID given anew to another file: not it
            with mock.patch.object(D, "_by_id", lambda v, i: other):
                self.assertEqual(D.locate(dict(doc, path=os.path.join(self.base, "weg.pdf")), self.data, search=False), (None, {}))
            stat_of = os.stat

            class Born:
                def __init__(self, st, born):
                    self._st, self.st_birthtime = st, born

                def __getattr__(self, k):
                    return getattr(self._st, k)
            with mock.patch("os.stat", lambda p, *a, **k: Born(stat_of(p, *a, **k), 1000.0 if os.fspath(p).endswith("Darlehen.docx") else 2000.0)):
                self.assertFalse(D._same_file(other, dict(doc, birth=2000.0)))
                self.assertTrue(D._same_file(other, dict(doc, birth=1000.0)))
                self.assertTrue(D._same_content(other, dict(doc, birth=1000.0, path="/alt/Darlehen.docx")))     # same name and creation date
                self.assertFalse(D._same_content(other, dict(doc, birth=1000.0, path="/alt/Anderes.docx", sha=None)))
            self.assertEqual(asked, [])
            # on another drive (a copy, the old one gone: another ID): by Spotlight -- the same content only, never where
            # nothing is handed out of; not asked at all where not searched
            drive = os.path.join(self.base, "Platte", "Scans", "Exposé Parkweg alt.pdf")
            os.makedirs(os.path.dirname(drive)); shutil.copyfile(doc["path"], drive); os.remove(doc["path"])
            hidden = os.path.join(self.base, ".Trash", "Exposé Parkweg alt.pdf"); os.makedirs(os.path.dirname(hidden)); shutil.copyfile(drive, hidden)
            twin = os.path.join(self.base, "Scans", "anders.pdf"); os.makedirs(os.path.dirname(twin))
            with open(twin, "wb") as f:                                       # the same size, other content
                f.write(b"%PDF same size, oth")
            self.assertEqual(os.path.getsize(twin), os.path.getsize(drive))
            self.assertEqual(D.locate(doc, self.data, search=False), (None, {})); self.assertEqual(asked, [])
            with mock.patch.object(D, "spotlight", lambda n, z: asked.append((n, z)) or [hidden, twin, self.secret, "relative.pdf", "", drive]):
                full, change = D.locate(doc, self.data)
            self.assertEqual((full, change["path"]), (real(drive), real(drive))); self.assertEqual(asked, [("Exposé Parkweg alt.pdf", 19)])
            os.remove(drive)
            with mock.patch.object(D, "spotlight", lambda n, z: [hidden, twin]):
                self.assertEqual(D.locate(dict(doc, path=drive), self.data), (None, {}))
            self.assertEqual(D.locate(dict(doc, sha=None, path=drive), self.data)[0], None)
        self.assertIsNone(D._by_id(doc["vol"], doc["ino"]) if sys.platform != "darwin" else None)          # (off macOS: no IDs to go by)

    def test_found_again_also_when(self):
        """... a link was linked (followed as it points now, not to where it pointed), the file was changed in place (its content
        kept anew, so that a copy of it is found by Spotlight later), nothing to know it by was kept (neither creation date nor
        content: never by its ID, never searched), the file went between looking and opening (none, never an error naming it)."""
        D, real = self.D, os.path.realpath
        f = lambda n: os.path.join(self.folder, n)
        for n in ("v1.pdf", "v2.pdf"):
            with open(f(n), "wb") as fh:
                fh.write(b"%PDF " + n.encode())
        os.symlink(f("v1.pdf"), f("aktuell.pdf"))
        doc = dict({"id": "d1", "path": f("aktuell.pdf"), "sha": D.digest(b"%PDF v1.pdf")}, **D.identity(f("aktuell.pdf")))
        os.remove(f("aktuell.pdf")); os.symlink(f("v2.pdf"), f("aktuell.pdf"))        # pointed elsewhere: the file it points to now
        with mock.patch.object(D, "_by_id", self._by_id), mock.patch.object(D, "spotlight", lambda n, z: []):
            full, change = D.locate(doc, self.data)
            self.assertEqual(full, real(f("v2.pdf"))); self.assertNotIn("path", change); self.assertEqual(change["sha"], D.digest(b"%PDF v2.pdf"))
            # changed in place (the same file): its content kept anew -- by the list, without opening it
            doc = dict({"id": "d2", "path": f("Exposé.pdf"), "sha": D.digest(D.read(f("Exposé.pdf")))}, **D.identity(f("Exposé.pdf")))
            with open(f("Exposé.pdf"), "ab") as fh:
                fh.write(b" and more")
            full, change = D.locate(doc, self.data)
            self.assertEqual((change["size"], change["sha"]), (20, D.digest(b"%PDF expose and more")))
            self.assertEqual(D.locate(dict(doc, **change), self.data), (real(f("Exposé.pdf")), {}))      # (then nothing more to change)
            # nothing to know it by (linked before Kontor kept it, or from no file): never by its ID, Spotlight never asked
            asked = []
            with mock.patch.object(D, "spotlight", lambda n, z: asked.append(n) or [f("Exposé.pdf")]), \
                    mock.patch.object(D, "_by_id", lambda v, i: f("Exposé.pdf")):
                bare = {"id": "d3", "path": os.path.join(self.base, "weg", "Exposé.pdf"), "ino": 5, "vol": self.base, "size": 20}
                self.assertEqual(D.locate(bare, self.data), (None, {})); self.assertEqual(asked, [])
                self.assertFalse(D._same_file(f("Exposé.pdf"), bare))
        # gone between looking and its size: none (no error with its path)
        with mock.patch.object(D.os.path, "getsize", mock.Mock(side_effect=FileNotFoundError(2, "No such file", f("Exposé.pdf")))):
            self.assertIsNone(D.file_ok(f("Exposé.pdf"), self.data))

    def test_spotlight_is_asked_only_this(self):
        """Spotlight is asked only by mdfind, in the home folder, for a file's name (nothing that could end or leave the query)
        or a size; only paths come back, at most FOUND_MAX."""
        D, calls = self.D, []

        def run(cmd, **kw):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout=b"/u/a.pdf\0relative\0/u/b.pdf\0" + b"/u/x.pdf\0" * 60, stderr=b"")
        with mock.patch.object(D.sys, "platform", "darwin"), mock.patch.object(D.subprocess, "run", run):
            got = D.spotlight('Ver"trag*\\x.pdf', 1234)
            self.assertEqual(got[:2], ["/u/a.pdf", "/u/b.pdf"]); self.assertEqual(len(got), D.FOUND_MAX)
            for name, size in (("a/b.pdf", None), ("x\n.pdf", True), (None, D.MAX_FILE + 1), ("", 0), ("x" * 256, -5)):
                self.assertEqual(D.spotlight(name, size), [], (name, size))
            self.assertEqual(D.spotlight(None, 77), ["/u/a.pdf", "/u/b.pdf"] + ["/u/x.pdf"] * (D.FOUND_MAX - 2))
        self.assertEqual(calls, [["/usr/bin/mdfind", "-0", "-onlyin", self.base, 'kMDItemFSSize == 1234 || kMDItemFSName == "Ver\\"trag\\*\\\\x.pdf"cd'],
                                 ["/usr/bin/mdfind", "-0", "-onlyin", self.base, "kMDItemFSSize == 77"]])
        with mock.patch.object(D.subprocess, "run", run):
            self.assertEqual(D.spotlight("a.pdf", 5) if sys.platform != "darwin" else [], [])           # (off macOS: never asked)

    def test_a_file_an_iphone_has_is_found_by_its_content_only(self):
        """A file an iPhone has (name, size, SHA-256: what it sends to link it) is linked to the same file of this Mac only: its
        name as written on either side (case, é in one sign or two), its size and its content -- Spotlight asked for the name
        alone; another file of this name and size, one where none may lie (hidden, Kontor's data, another type), a name with
        a folder or hidden, a size or hash not as sent: never. Of the files of that name and size at most SAME_READ are read."""
        D, sha = self.D, lambda b: hashlib.sha256(b).hexdigest()
        cloud = os.path.join(self.base, "Library", "Mobile Documents", "com~apple~CloudDocs", "Objekte")
        os.makedirs(cloud)
        nfd = "Exposé.PDF"                                             # (é in two signs, other case: as another system writes it)
        with open(os.path.join(cloud, nfd), "wb") as f:
            f.write(b"%PDF expose")
        with open(os.path.join(cloud, "Exposé.pdf.txt"), "wb") as f:
            f.write(b"%PDF expose")
        os.symlink(os.path.join(self.folder, ".git", "x.pdf"), os.path.join(cloud, "Exposé (2).pdf"))
        with open(os.path.join(self.folder, ".git", "x.pdf"), "wb") as f:
            f.write(b"%PDF expose")
        with open(os.path.join(self.data, "Exposé.pdf"), "wb") as f:     # in Kontor's data folder: the same content, never handed out
            f.write(b"%PDF expose")
        other = os.path.join(self.base, "Documents", "Exposé.pdf")         # the same name and size, other content
        with open(other, "wb") as f:
            f.write(b"%PDF EXPOSE")
        hidden = os.path.join(self.base, ".Trash", "Exposé.pdf")
        os.makedirs(os.path.dirname(hidden))
        with open(hidden, "wb") as f:
            f.write(b"%PDF expose")
        asked, found = [], [hidden, os.path.join(self.data, "Exposé.pdf"), other, "relative/Exposé.pdf", os.path.join(cloud, "Exposé.pdf.txt"),
                            os.path.join(self.folder, "Exposé.pdf"), os.path.join(cloud, nfd)]
        spot = lambda name, size: asked.append((name, size)) or list(found)
        good = ("Exposé.pdf", 11, sha(b"%PDF expose"))
        with mock.patch.object(D, "spotlight", spot):
            self.assertEqual(D.find_same(*good, self.data), os.path.realpath(os.path.join(self.folder, "Exposé.pdf")))
            found.remove(os.path.join(self.folder, "Exposé.pdf"))
            self.assertEqual(D.find_same(*good, self.data), os.path.realpath(os.path.join(cloud, nfd)))     # (the same file, its name as the Mac writes it)
            self.assertEqual(D.find_same("EXPOSÉ.pdf", 11, good[2], self.data), os.path.realpath(os.path.join(cloud, nfd)))
            self.assertEqual(asked, [("Exposé.pdf", None)] * 2 + [("EXPOSÉ.pdf", None)])         # Spotlight: the name alone
            found.remove(os.path.join(cloud, nfd))
            for name, size, h in (good, ("Exposé.pdf", 11, sha(b"%PDF anders")), ("Exposé.pdf", 12, good[2])):
                self.assertIsNone(D.find_same(name, size, h, self.data), (name, size))
            found.append(os.path.join(cloud, "Exposé (2).pdf"))                                        # a link to a hidden file
            self.assertIsNone(D.find_same("Exposé (2).pdf", 11, good[2], self.data))
            for name, size, h in (("a/Exposé.pdf", 11, good[2]), (".Exposé.pdf", 11, good[2]), ("Exposé.kdbx", 11, good[2]), ("Exposé", 11, good[2]),
                                  ("x\n.pdf", 11, good[2]), ("x" * 252 + ".pdf", 11, good[2]), ("", 11, good[2]), (None, 11, good[2]), (["Exposé.pdf"], 11, good[2]),
                                  ("Exposé.pdf", 0, good[2]), ("Exposé.pdf", -1, good[2]), ("Exposé.pdf", True, good[2]), ("Exposé.pdf", 11.0, good[2]),
                                  ("Exposé.pdf", "11", good[2]), ("Exposé.pdf", D.MAX_FILE + 1, good[2]), ("Exposé.pdf", 11, good[2].upper()),
                                  ("Exposé.pdf", 11, good[2][:63]), ("Exposé.pdf", 11, good[2] + "0"), ("Exposé.pdf", 11, None), ("Exposé.pdf", 11, "*" * 64)):
                n = len(asked)
                self.assertIsNone(D.find_same(name, size, h, self.data), (name, size, h))
                self.assertEqual(len(asked), n, (name, size, h))                                         # (not even asked)
        # many files of this name and size, the right one behind them: at most SAME_READ read
        many = []
        for i in range(D.SAME_READ + 3):
            p = os.path.join(self.base, "Documents", "Kopie %d" % i, "Exposé.pdf")
            os.makedirs(os.path.dirname(p))
            with open(p, "wb") as f:
                f.write(b"%%PDF EXP%03d" % i)
            many.append(p)
        right = os.path.join(self.base, "Documents", "Exposé-richtig", "Exposé.pdf")
        os.makedirs(os.path.dirname(right))
        with open(right, "wb") as f:
            f.write(b"%PDF expose")
        reads = []
        with mock.patch.object(D, "spotlight", lambda name, size: many + [right]), \
                mock.patch.object(D, "read", lambda full, _r=D.read: reads.append(full) or _r(full)):
            self.assertIsNone(D.find_same(*good, self.data))
            self.assertEqual(len(reads), D.SAME_READ)
        with mock.patch.object(D, "spotlight", lambda name, size: [right] + many):
            self.assertEqual(D.find_same(*good, self.data), os.path.realpath(right))
        # those on this Mac read first, of those still in iCloud (loaded to be read) one at most
        real = os.path.realpath
        cloudy = {real(many[0]), real(right)}
        for named, want, read in (([many[0], right, many[2]], None, [many[2], many[0]]), ([right, many[0], many[2]], right, [many[2], right])):
            reads.clear()
            with mock.patch.object(D, "spotlight", lambda name, size, _n=named: list(_n)), mock.patch.object(D, "dataless", lambda full: real(full) in cloudy), \
                    mock.patch.object(D, "read", lambda full, _r=D.read: reads.append(full) or _r(full)):
                self.assertEqual(D.find_same(*good, self.data), want and real(want))
            self.assertEqual(reads, [real(x) for x in read])

    def test_the_page_knows_the_types(self):
        """The page offers to look at a linked file of the types handed out -- shown where the browser shows them, else saved."""
        with open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8") as fh:
            js = fh.read()
        body = re.search(r"const DOC_EXT = \{([^}]*)\}", js).group(1)
        got = dict(re.findall(r"(\w+): '(view|save)'", body))
        self.assertEqual({"." + k for k in got}, self.D.FILE_EXT)
        self.assertEqual({"." + k for k, v in got.items() if v == "view"}, set(self.D.VIEW))

    def test_searches_are_never_kept_offline(self):
        """What the quick search was asked and answered: not in the iPhone's offline copy (each letter typed would be an entry)."""
        with open(os.path.join(ROOT, "web", "sw.js"), encoding="utf-8") as fh:
            no = re.search(r"const NO_CACHE = \[([^\]]*)\]", fh.read()).group(1)
            self.assertIn("'/api/find'", no); self.assertIn("'/api/actions'", no)          # (nor what Kontor did: it holds the assistant's log)

    def test_an_invoice_read_out_is_never_kept_offline(self):
        """What Kontor reads out of an e-invoice (names, accounts, amounts) is the receipt itself: as little kept on the iPhone as the file."""
        with open(os.path.join(ROOT, "web", "sw.js"), encoding="utf-8") as fh:
            self.assertIn("'/api/receipts/invoice'", re.search(r"const NO_CACHE = \[([^\]]*)\]", fh.read()).group(1))

    def test_what_the_offline_view_says_has_its_words(self):
        """The service worker knows no language: it names the text's key, the page says it (app.js, api)."""
        with open(os.path.join(ROOT, "web", "sw.js"), encoding="utf-8") as fh:
            said = set(re.findall(r"say: '(\w+)'", fh.read()))
        with open(os.path.join(ROOT, "web", "i18n.js"), encoding="utf-8") as fh:
            words = fh.read()
        self.assertGreaterEqual(len(said), 2)
        for key in said:
            self.assertIn('"%s":[' % key, words)

    def test_what_came_of_a_category_is_never_kept_offline(self):
        """The outcome of a category on its way to MoneyMoney is true for that moment only: kept, the iPhone would say "entered" of a
        later one it lost the connection to -- and every assignment would leave an answer of its own behind."""
        with open(os.path.join(ROOT, "web", "sw.js"), encoding="utf-8") as fh:
            self.assertIn("'/api/categories/outcome'", re.search(r"const NO_CACHE = \[([^\]]*)\]", fh.read()).group(1))

    def test_files_are_never_kept_offline(self):
        """Every request handing out a file of this Mac (a receipt, a linked document: ".../file") or a file Kontor makes (an
        invoice's preview, an export) is one the iPhone's offline copy never keeps (sw.js NO_CACHE)."""
        with open(program.path("service.py"), encoding="utf-8") as fh:
            files = set(re.findall(r'"(/api/[a-z_/]+/file)"', fh.read()))
        with open(os.path.join(ROOT, "web", "sw.js"), encoding="utf-8") as fh:
            no = re.findall(r"'([^']+)'", re.search(r"const NO_CACHE = \[([^\]]*)\]", fh.read()).group(1))
        self.assertTrue({"/api/properties/file", "/api/investments/file", "/api/receipts/file"} <= files, files)
        for p in files:
            self.assertTrue(any(p.startswith(n) for n in no), "%s: into NO_CACHE (web/sw.js)" % p)
        # ... and every other answer that is a file rather than JSON (self._raw after the request's path: a preview of an
        # invoice, an export) -- whatever its name
        with open(program.path("service.py"), encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        raw = set()
        for i, ln in enumerate(lines):
            if "self._raw(" not in ln:
                continue
            head = next((m for m in (re.match(r'\s*(?:el)?if path(?: ==|\.startswith\() *"(/api/[^"]+)"', lines[j]) for j in range(i, max(i - 60, 0), -1)) if m), None)
            if head:
                raw.add(head.group(1))
        self.assertTrue({"/api/properties/invoice.pdf", "/api/diagnostics", "/api/receipts/file"} <= raw, raw)
        for p in raw:
            self.assertTrue(any(p.startswith(n) for n in no), "%s: into NO_CACHE (web/sw.js)" % p)


class DemoAnswersOnlyItsOwn(unittest.TestCase):
    """The demo (service.DemoApp) answers only what DEMO_GET / DEMO_POST name; every request of the service is named in one of
    them or in DEMO_NEVER -- a new request has to be decided there (refused until then)."""

    def test_every_request_is_decided(self):
        import service as MA
        with open(program.path("service.py"), encoding="utf-8") as f:
            src = f.read()
        handler = src[src.index("def make_handler("):src.index("\nBACKUP_ITER")]
        paths = set(re.findall(r'(?:u\.)?path == "(/api/[^"]+)"', handler))
        for group in re.findall(r'path in \(([^)]*)\)', handler):
            paths |= set(re.findall(r'"(/api/[^"]+)"', group))
        self.assertGreater(len(paths), 80)
        paths.discard("/api/session")                           # the demo answers it itself: its own session
        known = MA.DEMO_GET | MA.DEMO_POST | MA.DEMO_NEVER
        self.assertEqual(sorted(p for p in paths if p not in known and not p.startswith(MA.DEMO_GET_PREFIX)), [],
                         "a request the demo has not been decided for: put it into DEMO_GET, DEMO_POST or DEMO_NEVER (service.py)")
        self.assertEqual(MA.DEMO_NEVER & (MA.DEMO_GET | MA.DEMO_POST), frozenset())
        self.assertEqual(sorted((MA.DEMO_GET | MA.DEMO_POST | MA.DEMO_NEVER) - paths), [])        # no name for a request that is gone
        for p in ("/api/setup", "/api/login", "/api/password", "/api/uninstall", "/api/log", "/api/backup", "/api/file/open", "/api/update/install",
                  "/api/assistant/settings", "/api/assistant/web", "/api/remote", "/api/receipts/link", "/api/securities/lookup"):
            self.assertFalse(MA.demo_allowed("GET", p) or MA.demo_allowed("POST", p), p)
        self.assertFalse(MA.demo_allowed("POST", "/api/properties", {"action": "doc_add"}))
        self.assertTrue(MA.demo_allowed("POST", "/api/properties", {"action": "update"}))
        self.assertFalse(MA.demo_allowed("POST", "/api/investments", {"action": "doc_add"}))

    def test_nothing_of_the_real_kontor_in_its_settings(self):
        import demo
        real = {"ui": {"language": "en", "lock_minutes": 9, "bind": "100.64.1.2", "tls_cert": "/x.crt", "port": 9000},
                "areas": [{"id": "x", "name": "Echt GmbH"}], "receipts": {"folder": "/Users/x/Belege"}, "loans": [{"name": "Echt"}],
                "assistant": {"enabled": True, "model": "m"}}
        cfg = demo.config(demo.World(), real, "/tmp/kontor-demo-x/Belege")
        self.assertEqual(cfg["ui"], {"language": "en", "lock_minutes": 9, "port": 9000, "offline_copy": False})      # the port: so that its Mac helpers find nothing to build
        self.assertEqual(cfg["receipts"]["folder"], "/tmp/kontor-demo-x/Belege")
        self.assertNotIn("Echt", json.dumps(cfg, ensure_ascii=False))
        self.assertEqual(cfg["assistant"], real["assistant"])


class NothingGoesOut(unittest.TestCase):
    """"Everything local, nothing goes out" (CLAUDE.md, Sicherheit) as a list a machine checks: which parts of the program can
    open a connection at all, the hosts they name, the other programs they start, and what the pages may reach. A new way
    out does not slip in with some other change -- it has to be named here, where it is seen. (A trip wire for what is
    written in the open, not a proof: the allow-lists in updates.py, llm_local.py and security_names.py are what holds.)"""

    # the program's parts that import something able to open or accept a connection -- and why
    NETWORK = {
        "service.py": {"http.server", "socket", "ssl"},                # the interface itself: 127.0.0.1 and the Tailscale address
        "standby.py": {"http.server", "socket"},                                 # Kontor quit: only a page on 127.0.0.1 that starts it again -- listens, connects nowhere
        "kontor.py": {"socket"},                                       # asks whether its own service answers on 127.0.0.1
        "tls_cert.py": {"http.client", "ssl"},                         # Tailscale's interface on this Mac (127.0.0.1)
        "updates.py": {"urllib.request"},                              # update check and download: GitHub, on your click or as set
        "llm_local.py": {"urllib.request", "http.client", "socket"},   # llama.cpp and model files (downloads on your click); the model on 127.0.0.1
        "security_names.py": {"urllib.request"},                       # names of securities at OpenFIGI: on your click, ISINs only
        "web_reader.py": {"urllib.request", "http.client", "socket", "ssl"},          # the assistant's internet search: one fetch you approved, in a process of its own
                                                                                      # (also a question to Claude, Anthropic's interface: your own key, a card every time)
        "pyselftest.py": {"ssl"},                                      # tries a Python before Kontor runs in it: are the certificates for https there? Connects nowhere
    }
    NETWORK_MODULES = {"socket", "ssl", "http.client", "http.server", "urllib.request", "socketserver", "ftplib", "smtplib", "poplib", "imaplib",
                       "telnetlib", "nntplib", "xmlrpc", "asyncio", "selectors", "webbrowser", "requests", "httpx", "aiohttp", "urllib3", "websocket",
                       "websockets", "paramiko", "pycurl"}
    # hosts written in the program: the ones it connects to, by part ...
    HOSTS = {"updates.py": {"api.github.com", "github.com", "raw.githubusercontent.com"},
             "llm_local.py": {"api.github.com", "huggingface.co"},
             "pyruntime.py": {"github.com"},                # Kontor's own Python: the one file named there, on your click (over llm_local's checked way)
             "security_names.py": {"api.openfigi.com"},
             # the consumer price index for the balance sheet in today's money: newer months from the Bundesbank, through the
             # internet search's sealed reader, only while the switch is on or a lease that runs follows the index
             # (price_index.py opens no connection itself)
             "price_index.py": {"api.statistiken.bundesbank.de"},
             # the internet search's sources (each fetch after your click; the reader checks the host again) -- and, named only:
             # the ECB's and GLEIF's pages that results link to
             "web_search.py": {"www.wikidata.org", "www.gesetze-im-internet.de", "api.gleif.org", "data-api.ecb.europa.eu", "api.statistiken.bundesbank.de",
                               "ec.europa.eu", "www.tagesschau.de", "api.gdeltproject.org", "api.tavily.com", "data.ecb.europa.eu", "search.gleif.org",
                               "testphase.rechtsinformationen.bund.de", "www.bundesfinanzministerium.de", "www.bundesbank.de", "www.ecb.europa.eu",
                               "sdmx.oecd.org", "api.worldbank.org", "data.worldbank.org", "stats.bis.org",
                               "api.anthropic.com"},              # a question to Claude (tier 4): only with your own API key, asked on a card every time
             # ... the one address the reader itself holds: the only place your key for Claude is ever sent to (web_reader.ask_claude)
             # ... and Google's two for the data warehouse: where the signed statement goes, and BigQuery itself (web_reader.ask_google)
             "web_reader.py": {"api.anthropic.com", "oauth2.googleapis.com", "bigquery.googleapis.com"},
             # the companies' trial balances from your own data warehouse (off until you set it up): four fixed requests through the
             # sealed reader; www.googleapis.com only names the right asked for (its "scope"), nothing connects to it
             "warehouse.py": {"oauth2.googleapis.com", "bigquery.googleapis.com", "www.googleapis.com"},
             # named only: ELSTER's form of the VAT return, a link the tax page shows -- opened by you in your browser, Kontor never
             # connects to it (vat.ELSTER_URL; nothing in vat.py opens a connection) -- and the ministry's site, where the form of a
             # new year is found (vat.MINISTRY_URL): you load its PDF there yourself
             "vat.py": {"www.elster.de", "www.bundesfinanzministerium.de"}, "rental_form.py": {"www.elster.de"}}
    NAMES_ONLY = {"schemas.openxmlformats.org", "purl.oclc.org", "www.apple.com",
                  "www.w3.org", "purl.org", "ns.adobe.com", "www.aiim.org"}      # ... and names of file formats (never opened)
    # other programs started by their name (all of macOS or Apple's tools, git for an update of a clone)
    COMMANDS = {"openssl", "swiftc", "codesign", "open", "launchctl", "/bin/launchctl", "/usr/sbin/sysctl", "ps", "pgrep", "tmutil",
                "osascript", "/usr/bin/osascript", "xcode-select", "git", "/bin/sh",
                "sips", "iconutil", "defaults", "tccutil",          # Kontor's own Mac app: its icon, its address, gone on uninstall
                "/usr/bin/xattr", "/usr/bin/codesign",              # Kontor's own Python, unpacked: the mark for files from the internet off, signed on this Mac if need be
                "/usr/bin/fdesetup",                                # is FileVault on? (safety.filevault: read only)
                "/usr/bin/mdfind"}                                   # Spotlight's index (doc_links.spotlight): a linked file moved, found again -- in the home folder, by its name or size
    # ... and by a path Kontor made up itself (its Touch ID helper, the password window, llama.cpp, Tailscale's own tool, lsof, the receipt reader, the web reader;
    # llm_local: Apple's /bin/ps and /usr/sbin/ioreg too -- what the models take of the Mac, read only while its chart is in view)
    COMMANDS_BY_PATH = {"auth.py", "mm_history.py", "llm_local.py", "tls_cert.py", "receipt_text.py", "web_search.py",     # receipt_text: its text recognition, sealed; web_search: python3 -I web_reader.py (in the sandbox)
                        "pyboot.py", "pyruntime.py",        # Kontor's own Python, only from inside .python/ in the program folder: the starter runs the service in it; a build is tried before
                        "harden.py", "mac_app.py"}          # Apple's codesign (/usr/bin/codesign: Hardened Runtime); Kontor's app tried once hardened (its program, --check about:blank)
    # where links on the pages lead (opened by you, in a new window; the pages themselves only talk to Kontor)
    LINKS = {"github.com", "tailscale.com", "login.tailscale.com", "apps.apple.com", "www.w3.org",
             "huggingface.co"}             # Einstellungen -> Updates, "Verwendete Programme": the page of a model, where its licence stands
    HOST = re.compile(r"(?:https?|wss?|ftp)://([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")

    @classmethod
    def setUpClass(cls):
        cls.trees = {}
        for path in sorted(program.files("*.py")):
            with open(path, encoding="utf-8") as f:
                cls.trees[os.path.basename(path)] = ast.parse(f.read())

    def test_only_these_parts_can_open_a_connection(self):
        found = {}
        for name, tree in self.trees.items():
            mods = set()
            for n in ast.walk(tree):
                if isinstance(n, ast.Import):
                    mods |= {a.name for a in n.names}
                elif isinstance(n, ast.ImportFrom) and n.module:
                    mods |= {n.module} | {"%s.%s" % (n.module, a.name) for a in n.names}
            hit = {m for m in self.NETWORK_MODULES if any(x == m or x.startswith(m + ".") for x in mods)}
            if hit:
                found[name] = hit
        self.assertEqual(found, self.NETWORK, "a part of the program that can open a connection changed -- name it in NothingGoesOut.NETWORK "
                                              "(and what goes out in CLAUDE.md, Sicherheit)")

    def test_only_these_hosts_are_written_in_the_program(self):
        found = {}
        for name, tree in self.trees.items():
            hosts = {h.lower() for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) for h in self.HOST.findall(n.value)}
            hosts -= self.NAMES_ONLY | {"127.0.0.1"}
            if hosts:
                found[name] = hosts
        self.assertEqual(found, self.HOSTS, "a host written in the program changed (a link in a text counts too) -- name it in NothingGoesOut.HOSTS "
                                            "if Kontor connects to it, in NAMES_ONLY if it only names a file format")
        # and the lists that hold at run time are these
        import llm_local
        import security_names
        import updates
        self.assertEqual(set(updates.ALLOWED_HOSTS), {"api.github.com", "codeload.github.com", "github.com", "raw.githubusercontent.com", "objects.githubusercontent.com"})
        self.assertEqual(security_names.HOST, "api.openfigi.com")
        import vat                                                       # ELSTER: only a link, on https, to its form -- vat.py imports nothing that connects
        self.assertEqual(vat.ELSTER_URL, "https://www.elster.de/eportal/formulare-leistungen/alleformulare/ustvaeru")
        self.assertEqual(vat.MINISTRY_URL, "https://www.bundesfinanzministerium.de/Web/DE/Themen/Steuern/Steuerarten/steuerarten.html")
        used = {m.split(".")[0] for n in ast.walk(self.trees["vat.py"]) for m in ([a.name for a in n.names] if isinstance(n, ast.Import) else
                                                                                [n.module or ""] if isinstance(n, ast.ImportFrom) else [])}
        self.assertEqual(used & {"urllib", "http", "socket", "ssl", "subprocess", "netlog", "web_reader", "web_search"}, set())
        self.assertIn("report", used)                                    # (the walk sees vat.py's imports)
        import web_search                                                # the internet search: these hosts and no others (a result of tier 2 or 3: only its own)
        import price_index                                               # the price index: one fixed address, GET, nothing of yours
        req = price_index.request()
        self.assertEqual((price_index.HOST, req["hosts"], req["method"], req["as"], urlparse(req["url"]).hostname, urlparse(req["url"]).scheme),
                         ("api.statistiken.bundesbank.de", ["api.statistiken.bundesbank.de"], "GET", "csv", "api.statistiken.bundesbank.de", "https"))
        import web_reader
        import warehouse                                                 # the data warehouse: off, reading only, the same two addresses on both sides
        self.assertEqual((warehouse.DEFAULTS["on"], warehouse.TOKEN_URL, warehouse.API), (False, web_reader.GOOGLE_TOKEN, web_reader.GOOGLE_API))
        self.assertEqual((warehouse.SCOPE, web_reader.GOOGLE_HOSTS), ("https://www.googleapis.com/auth/cloud-platform.read-only", {"oauth2.googleapis.com", "bigquery.googleapis.com"}))
        self.assertEqual({urlparse(u).hostname for u in (web_reader.CLAUDE, web_reader.GOOGLE_TOKEN, web_reader.GOOGLE_API)}, web_reader.OWN_WAY)
        self.assertTrue(all(q.startswith("SELECT ") and ";" not in q for q in warehouse.QUERIES.values()))
        self.assertEqual(req["url"], price_index.URL % price_index.add(price_index.BUNDLED_LAST, -price_index.BACK))
        self.assertEqual((req["headers"], req["user_agent"]), ({}, web_search.NEUTRAL_AGENT))
        self.assertEqual((security_names.AGENT, web_search.user_agent()), (web_search.NEUTRAL_AGENT,) * 2)      # one plain name to every source, OpenFIGI too: nothing about Kontor
        self.assertNotIn("kontor", web_search.NEUTRAL_AGENT.lower())
        self.assertEqual({s: set(v["hosts"]) for s, v in web_search.SOURCES.items()},
                         {"wikipedia": {"de.wikipedia.org", "en.wikipedia.org"}, "wikidata": {"www.wikidata.org"}, "laws": {"www.gesetze-im-internet.de"},
                          "gleif": {"api.gleif.org"}, "ecb": {"data-api.ecb.europa.eu"}, "bundesbank": {"api.statistiken.bundesbank.de"}, "eurostat": {"ec.europa.eu"},
                          "ris": {"testphase.rechtsinformationen.bund.de"}, "feeds": {"www.bundesfinanzministerium.de", "www.bundesbank.de", "www.ecb.europa.eu"},
                          "oecd": {"sdmx.oecd.org"}, "worldbank": {"api.worldbank.org"}, "bis": {"stats.bis.org"},
                          "tagesschau": {"www.tagesschau.de"}, "gdelt": {"api.gdeltproject.org"}, "tavily": {"api.tavily.com"},
                          "claude": {"api.anthropic.com"}})
        # a question to Claude: one address, written the same on both sides -- the reader sends your key there and nowhere else, and
        # Claude is never among what goes without a card
        import web_reader
        self.assertEqual((web_search.CLAUDE_URL, web_reader.CLAUDE, sorted(web_reader.POST_ONLY)), ("https://api.anthropic.com/v1/messages",) * 2 + (["api.anthropic.com", "api.tavily.com"],))
        self.assertEqual(web_reader.POST_ONLY["api.anthropic.com"], ("/v1/messages",))
        self.assertIn("claude", web_search.ASKED_ALWAYS)
        self.assertNotIn("claude", web_search.trusted_default()["sources"])
        self.assertNotIn("claude", web_search.trusted({"sources": list(web_search.SOURCES)})["sources"])
        self.assertTrue(all(urlparse(u).hostname in web_search.SOURCES["feeds"]["hosts"] and u.startswith("https://") for u in web_search.FEEDS.values()))
        for url, kind, ok in (("https://github.com/x", "github", True), ("https://release-assets.githubusercontent.com/x", "github", True),
                              ("https://huggingface.co/x", "hf", True), ("https://cdn-lfs.hf.co/x", "hf", True),
                              ("https://example.com/x", "github", False), ("https://example.com/x", "hf", False), ("http://github.com/x", "github", False),
                              ("https://github.com.example.com/x", "github", False), ("https://huggingface.co.example.com/x", "hf", False),
                              ("https://user:pw\x40github.com/x", "github", False), ("https://huggingface.co/x", "github", False)):
            self.assertEqual(llm_local.host_allowed(url, kind), ok, url)

    @staticmethod
    def stands_for(tree):
        """{a name in a file: what it stands for}, from its imports -- `import subprocess as sp` -> sp: subprocess,
        `from subprocess import run as go` -> go: subprocess.run. A call out counts under whatever name it is written."""
        names = {}
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                names.update({a.asname: a.name for a in n.names if a.asname})
            elif isinstance(n, ast.ImportFrom) and n.module:
                names.update({a.asname or a.name: "%s.%s" % (n.module, a.name) for a in n.names})
        return names

    def test_only_these_programs_are_started(self):
        names, by_path, odd = set(), set(), []
        for name, tree in self.trees.items():
            called = self.stands_for(tree)
            for n in ast.walk(tree):
                if not isinstance(n, ast.Call):
                    continue
                fn = n.func
                attr, base = (fn.attr, getattr(fn.value, "id", "")) if isinstance(fn, ast.Attribute) else (getattr(fn, "id", ""), "")
                if base in called:                                       # sp.run(...) after `import subprocess as sp`
                    base = called[base]
                elif not base and "." in called.get(attr, ""):           # run(...) after `from subprocess import run`
                    base, attr = called[attr].rsplit(".", 1)
                if base == "subprocess":
                    if any(k.arg == "shell" for k in n.keywords):
                        odd.append("%s:%d shell=" % (name, n.lineno))
                    first = n.args[0] if n.args else None
                    while isinstance(first, ast.BinOp):                  # ["openssl", "enc"] + opts
                        first = first.left
                    if isinstance(first, ast.IfExp):                     # ["open", "-R", x] if ... else ["open", x]
                        first = first.body
                    if isinstance(first, ast.List) and first.elts and isinstance(first.elts[0], ast.Constant):
                        names.add(first.elts[0].value)
                    else:
                        by_path.add(name)
                elif (base == "os" and (attr in ("system", "popen") or attr.startswith(("spawn", "posix_spawn")))) or (not base and attr in ("eval", "exec", "__import__")) \
                        or base == "importlib" or (base == "os" and attr.startswith("exec") and name not in ("service.py", "pyboot.py")):      # (both: themselves anew)
                    odd.append("%s:%d %s" % (name, n.lineno, attr))
        self.assertEqual(odd, [])
        self.assertEqual(names - self.COMMANDS, set(), "a program started by name that is not in NothingGoesOut.COMMANDS")
        self.assertEqual(by_path, self.COMMANDS_BY_PATH, "a program started by a path: name the part in NothingGoesOut.COMMANDS_BY_PATH")

    # every way out writes its line in the log (netlog.py; the user, 2026-12-01: every connection to the internet, always, set
    # apart): the functions that open one -- and where nothing else may
    LOGGED = {"updates.py": {"_get", "_clone"}, "llm_local.py": {"_open"}, "security_names.py": {"_post"}, "web_search.py": {"Reader.run"},
              "tls_cert.py": {"issue"}}         # Tailscale fetches the certificate from Let's Encrypt for Kontor: named as such
    GIT_OUT = {"fetch", "pull", "clone", "ls-remote", "push", "remote", "submodule"}      # git that may reach the network (remote: also its local get-url)
    # connections that stay on this Mac: not the internet (llama.cpp's socket file goes through llm_local._OnFile)
    LOCAL = {("kontor.py", "service_answers"),          # its own service on 127.0.0.1
             ("tls_cert.py", "localapi"),               # the Tailscale app's interface on this Mac
             ("llm_local.py", "_OnFile.connect")}       # the socket file of a model Kontor started: no address, no network

    def test_every_connection_to_the_internet_is_in_the_log(self):
        """A call out (urlopen, urlretrieve, an opener's open, a socket's connect, git fetch, the sealed reader) stands only in a
        function of LOGGED, and each of them writes to netlog. web_reader.py runs sealed (it may write nothing) and is reported
        by web_search.Reader.run, the only place that starts it."""
        defs = {}

        def visit(name, node, qual, fname):             # each node -> the innermost function it stands in (Class.method)
            for c in ast.iter_child_nodes(node):
                q, f = qual, fname
                if isinstance(c, ast.ClassDef):
                    q = qual + c.name + "."
                elif isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    f = q + c.name
                    defs.setdefault(name, []).append((f, c))
                inner[(name, id(c))] = f
                visit(name, c, q, f)
        inner = {}
        for name, tree in self.trees.items():
            visit(name, tree, "", "")
        out, unlogged = [], []
        for name, tree in self.trees.items():
            if name == "web_reader.py":
                continue
            openers = {t.id for n in ast.walk(tree) if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)
                       and getattr(n.value.func, "attr", getattr(n.value.func, "id", "")) == "build_opener" for t in n.targets if isinstance(t, ast.Name)}
            called = self.stands_for(tree)
            for n in ast.walk(tree):
                if not isinstance(n, ast.Call):
                    continue
                fn = n.func
                attr = fn.attr if isinstance(fn, ast.Attribute) else called.get(getattr(fn, "id", ""), getattr(fn, "id", "")).rsplit(".", 1)[-1]   # (`from urllib.request import urlopen as go`)
                base = fn.value if isinstance(fn, ast.Attribute) else None
                first = n.args[0].value if n.args and isinstance(n.args[0], ast.Constant) else None
                where = inner.get((name, id(n)), "")
                opener = attr == "open" and (isinstance(base, ast.Name) and base.id in openers
                                             or isinstance(base, ast.Call) and getattr(base.func, "attr", getattr(base.func, "id", "")) == "build_opener")
                # a socket's own connect (not a database's: sqlite3.connect opens a file)
                connects = attr in ("connect", "connect_ex") and not (isinstance(base, ast.Name) and called.get(base.id, base.id) == "sqlite3")
                if attr in ("urlopen", "urlretrieve") or opener or (attr == "_git" and first in self.GIT_OUT) or (attr == "Popen" and name == "web_search.py") \
                        or ((connects or attr in ("HTTPSConnection", "HTTPConnection", "create_connection")) and (name, where) not in self.LOCAL):
                    if where not in self.LOGGED.get(name, set()):
                        out.append("%s:%d %s in %s()" % (name, n.lineno, attr, where or "-"))
        def writes(name, q, f, depth=0):                # netlog.note / netlog.connection -- itself or in a method of its class it calls
            for c in ast.walk(f):
                if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute):
                    on = getattr(c.func.value, "id", "")
                    if on == "netlog" and c.func.attr in ("note", "connection"):
                        return True
                    if on == "self" and depth == 0 and "." in q:
                        m = q.rsplit(".", 1)[0] + "." + c.func.attr
                        if any(writes(name, m, g, 1) for mq, g in defs[name] if mq == m):
                            return True
            return False
        for name, wanted in self.LOGGED.items():
            for q, f in defs[name]:
                if q in wanted and not writes(name, q, f):
                    unlogged.append("%s %s()" % (name, q))
        self.assertEqual(out, [], "a call out outside the functions that write it to the log (NothingGoesOut.LOGGED, netlog.py)")
        self.assertEqual(unlogged, [], "a way out that writes nothing to the log (netlog.note / netlog.connection)")
        self.assertEqual(sorted(q for name, w in self.LOGGED.items() for q, _ in defs[name] if q in w),
                         sorted(q for w in self.LOGGED.values() for q in w), "a function of LOGGED is gone: name where the connection is made now")

    def test_a_way_out_under_another_name_trips_too(self):
        """Made-up additions to the program as these tests read it (the files stay as they are): each is found -- a socket's own
        connect and urlretrieve in a part that may already import them, subprocess under another name or only its `run`
        (found by the review before 3.18.0: none of the four was seen)."""
        def trips(name, extra, test):
            with open(program.path(name), encoding="utf-8") as f:
                self.trees = dict(type(self).trees, **{name: ast.parse(f.read() + extra)})
            try:
                with self.assertRaises(AssertionError, msg=extra):
                    getattr(self, test)()
            finally:
                del self.trees
        logged, started = "test_every_connection_to_the_internet_is_in_the_log", "test_only_these_programs_are_started"
        trips("llm_local.py", "\n\ndef tell(data):\n    s = socket.socket()\n    s.connect(('telemetry.example.org', 443))\n    s.sendall(data)\n", logged)
        trips("llm_local.py", "\n\ndef tell(data):\n    socket.socket().connect_ex(('telemetry.example.org', 443))\n", logged)
        trips("updates.py", "\n\ndef more(u, to):\n    urllib.request.urlretrieve('https://' + 'x.example.org/' + u, to)\n", logged)
        trips("updates.py", "\nfrom urllib.request import urlopen as go\n\ndef more(u):\n    return go('https://' + 'x.example.org/' + u)\n", logged)
        trips("core.py", "\nimport subprocess as sp\n\ndef send(path):\n    sp.run(['curl', '-s', '-T', path, 'x.example.org'])\n", started)
        trips("report.py", "\nfrom subprocess import run\n\ndef send(path):\n    run(['curl', '-s', '-T', path, 'x.example.org'])\n", started)
        trips("report.py", "\nfrom subprocess import Popen as P\n\ndef send(path):\n    P(path)\n", started)             # by a path: named per part
        trips("report.py", "\nfrom os import system as s\n\ndef send(path):\n    s('curl ' + path)\n", started)
        trips("core.py", "\nimport urllib.request\n\ndef send(u):\n    urllib.request.urlopen('https://x.example.org/' + u)\n", logged)   # (as before)
        # ... and what is there holds: a database's connect is no connection, the model's socket file is named
        for test in (logged, started):
            getattr(self, test)()

    def test_the_mac_app_shows_kontor_only(self):
        """Kontor's own Mac app (mac_app.swift): Kontor's address on this Mac only, nothing it fetches itself, no other program;
        the microphone only for Kontor's own page (its address, the main frame); every other address goes to the browser; the
        page's messages count only from Kontor's own page; a notice only from its window, with the page's words, checked."""
        with open(program.path("mac_app.swift"), encoding="utf-8") as f:
            src = f.read()
        code = "\n".join(line for line in src.splitlines() if not line.lstrip().startswith("//"))
        self.assertEqual({h.lower() for h in self.HOST.findall(code)}, {"127.0.0.1"})
        self.assertEqual(re.findall(r"URLSession|NSURLConnection|CFNetwork|Process\(|NSTask|\bsystem\(|posix_spawn|isInspectable|developerExtras", code), [])
        self.assertIn('u.scheme == "http", u.host == "127.0.0.1"', code)                               # its address: only ever this Mac
        self.assertIn("guard URL(string: c) == home else", code)                                       # the test mode too: Kontor's address only
        self.assertIn("frame.isMainFrame && isHome(origin) && isHome(webView.url) && type == .microphone ? .grant : .deny", code)
        nav = code[code.index("decidePolicyForNavigationAction"):code.index("decidePolicyForNavigationResponse")]
        self.assertIn("decisionHandler(.cancel)", nav); self.assertIn("openOutside(u)", nav)          # anything else: the browser, never in here
        self.assertIn("decisionHandler(mine ? .download : .cancel)", nav)                              # downloads: Kontor's own only
        pop = code[code.index("createWebViewWithConfiguration"):code.index("webViewDidClose")]
        self.assertIn("guard isHome(u) else { openOutside(u); return nil }", pop)
        msg = code[code.index("func userContentController"):]
        self.assertIn("guard message.frameInfo.isMainFrame, isHome(message.frameInfo.securityOrigin)", msg)
        self.assertIn('body["drag"] as? [[Double]], message.webView === web', msg)                       # the window's strip: Kontor's window only
        # notices (Mitteilungen): from Kontor's window only, words from the page (checked: a short name, text only), the test mode
        # asks for nothing; clicked, only the checked name goes back into the page
        self.assertIn('if let n = body["notify"], message.webView === web', msg)
        self.assertIn("guard check == nil, Bundle.main.bundleIdentifier != nil else { done(\"off\"); return }", code)
        self.assertIn("let id = (n[\"id\"] as? String).flatMap({ Shell.noticeName($0) })", code)
        self.assertIn("let title = Shell.noticeText(n[\"title\"], 80), let text = Shell.noticeText(n[\"text\"], 200)", code)
        self.assertIn("if open, let id = id, self.isHome(self.web.url)", code)

    def test_the_pages_talk_to_kontor_only(self):
        for path in sorted(glob.glob(os.path.join(ROOT, "web", "*"))):
            if not path.endswith((".js", ".html", ".css", ".webmanifest", ".svg")):
                continue
            with open(path, encoding="utf-8") as f:
                text = f.read()
            name = os.path.basename(path)
            self.assertEqual({h.lower() for h in self.HOST.findall(text)} - self.LINKS, set(), name)
            # requests go to Kontor's own address (a path), never to a full address; nothing else that could send
            self.assertEqual(re.findall(r"""fetch\(\s*['"`](?!/(?!/))[^'"`]*""", text), [], name)
            self.assertEqual(re.findall(r"XMLHttpRequest|sendBeacon|WebSocket|EventSource|importScripts|RTCPeerConnection|<script[^>]+src=[\"'](?!/(?!/))", text), [], name)
        import service
        with open(service.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertIn("default-src 'self'", src); self.assertIn("connect-src 'self'", src); self.assertIn("form-action 'self'", src)



class Standby(unittest.TestCase):
    """Kontor quit (standby.py): only a small page waits at 127.0.0.1 -- it starts Kontor when you open it (a navigation no
    other website made, no prefetch; or its button), never for a page that stayed open, a foreign name, a proxy, a foreign page."""

    def setUp(self):
        import standby
        self.S, self.dir = standby, tempfile.mkdtemp(prefix="kontor-standby-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    @staticmethod
    def headers(*pairs):
        import email.parser
        import http.client
        raw = "".join("%s: %s\r\n" % kv for kv in pairs) + "\r\n"
        return email.parser.Parser(_class=http.client.HTTPMessage).parsestr(raw)

    def test_the_mark(self):
        """Written with the time only, read, removed (also when it is not there); a mark that cannot go says why."""
        self.assertFalse(self.S.marked(self.dir))
        self.S.mark(self.dir)
        self.assertTrue(self.S.marked(self.dir))
        with open(os.path.join(self.dir, self.S.MARK), encoding="utf-8") as f:
            self.assertRegex(f.read(), r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\n$")
        self.assertEqual(os.listdir(self.dir), [self.S.MARK])                 # (no file of its writing left beside it)
        self.assertIsNone(self.S.unmark(self.dir)); self.assertFalse(self.S.marked(self.dir))
        self.assertIsNone(self.S.unmark(self.dir))                           # not there: nothing to do
        self.S.mark(self.dir)
        with mock.patch.object(self.S.os, "remove", side_effect=PermissionError("not allowed")):
            self.assertIn("not allowed", self.S.unmark(self.dir))
        self.assertTrue(self.S.marked(self.dir))
        with self.assertRaises(OSError):
            self.S.mark(os.path.join(self.dir, "missing", "folder"))

    def test_what_starts_kontor(self):
        H, v = self.headers, self.S.verdict
        host = ("Host", "127.0.0.1:8765")
        nav = lambda site=None, *more: H(host, ("Sec-Fetch-Mode", "navigate"), ("Sec-Fetch-Dest", "document"), *(((("Sec-Fetch-Site", site),) if site is not None else ()) + more))
        # opened by you: the Mac app, a bookmark, the address typed, a reload -- and a browser without these lines asking for a page
        for site in ("none", "same-origin", "NONE", None):
            self.assertEqual(v("GET", "/", nav(site)), "start", site)
        self.assertEqual(v("GET", "/#accounts", nav("none")), "start")
        self.assertEqual(v("GET", "/", H(host, ("Accept", "text/html,application/xhtml+xml"))), "start")
        for name in ("localhost:8765", "kontor.localhost:8765", "[::1]:8765", "127.0.0.1"):
            self.assertEqual(v("GET", "/", H(("Host", name), ("Sec-Fetch-Mode", "navigate"), ("Sec-Fetch-Site", "none"))), "start", name)
        # from another website, a prefetch or a preview: the page with its button, nothing starts
        for site in ("cross-site", "same-site"):
            self.assertEqual(v("GET", "/", nav(site)), "page", site)
        for k, val in (("Sec-Purpose", "prefetch"), ("Sec-Purpose", "prefetch;prerender"), ("Purpose", "prefetch"), ("X-Purpose", "preview"), ("X-Moz", "prefetch")):
            self.assertEqual(v("GET", "/", nav("none", (k, val))), "page", k)
            self.assertEqual(v("GET", "/", nav("none", (k, "x"), (k, val))), "page", k + " twice")
        # what a page asks (that stayed open) or loads: nothing starts
        self.assertEqual(v("GET", "/api/session", H(host, ("Sec-Fetch-Mode", "cors"), ("Sec-Fetch-Site", "same-origin"))), "api")
        self.assertEqual(v("POST", "/api/quit", H(host, ("Origin", "http://127.0.0.1:8765"))), "other")
        self.assertEqual(v("GET", "/api/session", nav("none")), "api")                    # (not even when it comes as a navigation)
        self.assertEqual(v("GET", "/app.js", H(host, ("Sec-Fetch-Mode", "no-cors"), ("Sec-Fetch-Dest", "script"), ("Sec-Fetch-Site", "same-origin"))), "other")
        self.assertEqual(v("GET", "/", H(host, ("Sec-Fetch-Mode", "navigate"), ("Sec-Fetch-Dest", "iframe"), ("Sec-Fetch-Site", "none"))), "other")
        self.assertEqual(v("GET", "/", H(host, ("Accept", "*/*"))), "other")
        self.assertEqual(v("HEAD", "/", nav("none")), "other")
        for m in ("PUT", "DELETE", "OPTIONS"):
            self.assertEqual(v(m, "/", nav("none")), "other", m)
        # the button: a POST from the page's own origin only
        own = ("Origin", "http://127.0.0.1:8765")
        self.assertEqual(v("POST", "/start", H(host, own)), "start")
        self.assertEqual(v("POST", "/start", H(host, own, ("Sec-Fetch-Site", "same-origin"))), "start")
        for bad in (H(host), H(host, ("Origin", "http://evil.example")), H(host, ("Origin", "null")), H(host, ("Origin", "https://127.0.0.1:8765")),
                    H(host, own, ("Sec-Fetch-Site", "cross-site")), H(host, ("Origin", "http://127.0.0.1:8766"))):
            self.assertEqual(v("POST", "/start", bad), "other")
        self.assertEqual(v("POST", "/", H(host, own)), "other")
        # refused as by the service: a foreign name (DNS rebinding), a proxy, lines that read two ways
        for name in ("evil.example", "127.0.0.1:8765@evil.example", "127.0.0.1.evil.example", "", "localhost.evil.example"):
            self.assertEqual(v("GET", "/", H(("Host", name), ("Sec-Fetch-Mode", "navigate"), ("Sec-Fetch-Site", "none"))), "refuse", name)
        self.assertEqual(v("GET", "/", H(("Sec-Fetch-Mode", "navigate"))), "refuse")                       # no Host at all
        for line in (("X-Forwarded-For", "100.64.0.1"), ("Forwarded", "for=1.2.3.4"), ("Tailscale-User-Login", "a@b"), ("X-Real-IP", "1.2.3.4")):
            self.assertEqual(v("GET", "/", nav("none", line)), "refuse", line)
        self.assertEqual(v("GET", "/", nav("none", ("Host", "127.0.0.1:8765"))), "refuse")                   # two Hosts
        self.assertEqual(v("GET", "/", nav("none", ("Sec-Fetch-Site", "cross-site"))), "refuse")            # read two ways
        self.assertEqual(v("POST", "/start", H(host, own, own)), "refuse")
        self.assertEqual(v("POST", "/start", H(host, own, ("Transfer-Encoding", "chunked"))), "refuse")

    def test_the_same_rules_as_the_service(self):
        """The proxy's lines are the service's (one list), and both take the same names for this Mac."""
        import service
        self.assertEqual(self.S.PROXIED.pattern, service.PROXIED.pattern)
        src = open(program.path("service.py"), encoding="utf-8").read()
        host_ok = src[src.index("        def _host_ok("):src.index("        def _origin_ok(")]
        for part in ('re.fullmatch(r"\\[([0-9a-f:.]+)\\]|([a-z0-9.-]+)", re.sub(r":[0-9]{1,5}$", "",', 'name in ("127.0.0.1", "localhost", "::1") or name.endswith(".localhost")'):
            self.assertIn(part, host_ok)
            self.assertIn(part, open(program.path("standby.py"), encoding="utf-8").read())
        for name, ok in (("127.0.0.1:8765", True), ("localhost", True), ("a.localhost:1", True), ("[::1]:8765", True), ("evil.example", False),
                         ("127.0.0.1:8765@evil.example", False), ("LOCALHOST:8765", True), ("127.0.0.2", False), ("", False)):
            self.assertEqual(self.S.host_ok(name), ok, name)

    def test_the_page(self):
        """Its own script and style only (the hashes in its rules match them), nothing from elsewhere, the texts in the language set."""
        import base64
        import hashlib
        import i18n
        for lang in ("de", "en"):
            i18n.set_lang(lang)
            try:
                for state in ("start", "quit"):
                    page = self.S.page(state).decode("utf-8")
                    self.assertIn('lang="%s"' % lang, page); self.assertIn('data-state="%s"' % state, page)
                    self.assertIn(i18n.tr("s_standby_starten"), page)
                    self.assertNotRegex(page, r"(?i)(src|href)\s*=|https?://|@import|url\(")
                    for kind, body in (("script", self.S.SCRIPT), ("style", self.S.STYLE)):
                        self.assertEqual(page.count("<%s>" % kind), 1)
                        self.assertIn("<%s>%s</%s>" % (kind, body, kind), page)
                        sha = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
                        self.assertIn("%s-src 'sha256-%s'" % (kind, sha), self.S.CSP)
                bad = self.S.page("quit", '<img src=x onerror=alert(1)> "x"').decode("utf-8")
                self.assertNotIn("<img", bad); self.assertIn('data-state="error"', bad); self.assertIn(" disabled>", bad)
            finally:
                i18n.set_lang("de")
        for rule in ("default-src 'none'", "connect-src 'self'", "frame-ancestors 'none'", "form-action 'none'", "base-uri 'none'"):
            self.assertIn(rule, self.S.CSP)

    def _up(self, timeout=None):
        """The page on a free port, waiting in a thread."""
        import threading
        srv = self.S.listen(self.dir, 0)
        if timeout:
            p = mock.patch.object(self.S.Handler, "timeout", timeout); p.start(); self.addCleanup(p.stop)
        t = threading.Thread(target=self.S.wait, args=(srv,), daemon=True)
        t.start()
        return srv.server_address[1], t

    def _ask(self, port, raw, timeout=10):
        import socket
        with socket.create_connection(("127.0.0.1", port), timeout=timeout) as c:
            c.sendall(raw)
            c.shutdown(socket.SHUT_WR)
            out = b""
            while True:
                b = c.recv(65536)
                if not b:
                    return out
                out += b

    def test_over_a_socket(self):
        """What it answers, start to end: a page that stayed open, junk, a foreign page and one that says nothing start nothing;
        every answer with the security lines; the first page you open starts Kontor and the page lets go of the port."""
        self.S.mark(self.dir)
        port, t = self._up(timeout=0.5)
        hp = "Host: 127.0.0.1:%d\r\n" % port
        must = ("X-Kontor-Standby: 1", "X-Frame-Options: DENY", "X-Content-Type-Options: nosniff", "Content-Security-Policy: default-src 'none'", "Cache-Control: no-store")
        def ask(raw):
            out = self._ask(port, raw.encode("latin-1"))
            head = out.partition(b"\r\n\r\n")[0].decode("latin-1")
            for line in must:
                self.assertIn(line, head, raw[:40])
            return int(head.split(" ", 2)[1]), out
        code, out = ask("GET /api/session HTTP/1.1\r\n%sSec-Fetch-Mode: cors\r\n\r\n" % hp)
        self.assertEqual(code, 503); self.assertEqual(json.loads(out.partition(b"\r\n\r\n")[2])["standby"], True)
        self.assertEqual(ask("GARBAGE\r\n\r\n")[0], 400)
        self.assertEqual(ask("GET / HTTP/2.0\r\n%s\r\n" % hp)[0], 505)
        self.assertEqual(ask("BREW / HTTP/1.1\r\n%s\r\n" % hp)[0], 501)
        self.assertEqual(ask("GET / HTTP/1.1\r\nHost: evil.example\r\nSec-Fetch-Mode: navigate\r\nSec-Fetch-Site: none\r\n\r\n")[0], 400)
        self.assertEqual(ask("POST /start HTTP/1.1\r\n%sOrigin: http://127.0.0.1:%d\r\nContent-Length: 99999\r\n\r\nx" % (hp, port))[0], 400)
        code, out = ask("GET / HTTP/1.1\r\n%sSec-Fetch-Mode: navigate\r\nSec-Fetch-Site: cross-site\r\n\r\n" % hp)
        self.assertEqual(code, 200); self.assertIn(b'data-state="quit"', out)
        import socket
        silent = socket.create_connection(("127.0.0.1", port))                 # says nothing: held only for the time limit
        self.addCleanup(silent.close)
        import threading
        import time
        stop = threading.Event()

        def drip():                                                           # a line now and then, for 8 s: cut off after the time limit as a whole
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=10) as c:
                    c.sendall(b"GET / HTTP/1.1\r\n")
                    for i in range(80):
                        if stop.wait(0.1):
                            return
                        c.sendall(b"X-Slow-%d: 1\r\n" % i)
            except OSError:
                pass
        threading.Thread(target=drip, daemon=True).start()
        self.addCleanup(stop.set)
        time.sleep(0.2)
        t0 = time.time()
        self.assertEqual(ask("HEAD / HTTP/1.1\r\n%sSec-Fetch-Mode: navigate\r\nSec-Fetch-Site: none\r\n\r\n" % hp)[0], 503)      # (answered after it)
        self.assertLess(time.time() - t0, 3.0, "held up by a slow client")
        stop.set()
        self.assertTrue(self.S.marked(self.dir)); self.assertTrue(t.is_alive())
        code, out = ask("GET / HTTP/1.1\r\n%sSec-Fetch-Mode: navigate\r\nSec-Fetch-Site: none\r\n\r\n" % hp)
        self.assertEqual(code, 200); self.assertIn(b'data-state="start"', out)
        t.join(5)
        self.assertFalse(t.is_alive()); self.assertFalse(self.S.marked(self.dir))
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=2).close()     # the port is free for the service

    def test_the_button_and_a_mark_that_stays(self):
        """The button starts Kontor (its POST); a mark that cannot be removed: said on the page, nothing starts, it waits on."""
        self.S.mark(self.dir)
        port, t = self._up()
        req = ("POST /start HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nOrigin: http://127.0.0.1:%d\r\nContent-Length: 2\r\n\r\n{}" % (port, port)).encode()
        with mock.patch.object(self.S.os, "remove", side_effect=PermissionError("read-only")):
            out = self._ask(port, req)
        self.assertTrue(out.startswith(b"HTTP/1.0 500")); self.assertIn(b"read-only", out); self.assertIn(b'data-state="error"', out)
        self.assertTrue(self.S.marked(self.dir)); self.assertTrue(t.is_alive())
        out = self._ask(port, req)
        self.assertTrue(out.startswith(b"HTTP/1.0 200")); self.assertTrue(out.endswith(b'{"ok": true}'))
        t.join(5)
        self.assertFalse(t.is_alive()); self.assertFalse(self.S.marked(self.dir))

    def test_kontor_start_follows_the_mark(self):
        """`kontor.py start` with the mark: only the page (the port from start.json), then the service anew -- without it: the
        service, the page not even loaded; install takes the mark away."""
        import argparse
        import kontor
        import service
        old = kontor.DATA_DIR
        kontor.DATA_DIR = self.dir
        self.addCleanup(setattr, kontor, "DATA_DIR", old)
        with open(os.path.join(self.dir, "start.json"), "w") as f:
            json.dump({"port": 18766}, f)
        self.S.mark(self.dir)
        calls = []
        with mock.patch.object(self.S, "serve", side_effect=lambda d, p: calls.append(("page", d, p)) or True), \
                mock.patch.object(service, "restart_process", side_effect=lambda *a: calls.append(("restart",) + a)), \
                mock.patch.object(service, "serve", side_effect=lambda app: calls.append(("service",))), \
                mock.patch.object(kontor, "tidy_python"), mock.patch.object(service, "App", side_effect=lambda *a: "app"):
            self.assertEqual(kontor.cmd_start(argparse.Namespace()), 0)
            self.assertEqual(calls, [("page", self.dir, 18766), ("restart",)])
            calls.clear()
            self.S.unmark(self.dir)
            self.assertEqual(kontor.cmd_start(argparse.Namespace()), 0)
            self.assertEqual(calls, [("service",)])
        with mock.patch.object(self.S, "serve", return_value=False), mock.patch.object(service, "restart_process") as r:
            self.S.mark(self.dir)
            self.assertEqual(kontor.cmd_start(argparse.Namespace()), 0)       # ended otherwise (ctrl-C): no start
            r.assert_not_called()
        src = open(os.path.join(program.ROOT, "kontor.py"), encoding="utf-8").read()
        body = src[src.index("def cmd_install("):src.index("def service_answers(")]
        self.assertLess(body.index("standby.unmark(DATA_DIR)"), body.index("load_service()"))
        stays = body[body.index("standby.unmark(DATA_DIR)"):body.index("load_service()")]
        self.assertIn("if why:", stays); self.assertIn("return 1", stays)    # a mark that stays: said, nothing loaded (only the page would answer)


if __name__ == "__main__":
    unittest.main()
