"""Apple's Hardened Runtime on a real Mac (harden.py) -- what GitHub's macOS job checks beyond tests/test_harden.py, where
codesign only has a stand-in:

  attach           Kontor's hardened programs run hardened -- the kernel's own flags of the running process (csops): the
                   Hardened Runtime, no debugger allowed -- the installed service (in Kontor's own Python) and a small program
                   signed by harden.sign; and wherever this Mac keeps a debugger out of a hardened program at all, nothing of
                   the same user attaches to them: neither lldb -p nor task_for_pid -- while lldb does reach the same program
                   signed to allow it (com.apple.security.get-task-allow), so the way of attaching works here. With System
                   Integrity Protection on, not even root gets in. GitHub's Mac runs without System Integrity Protection: there
                   lldb attaches to any hardened program (a reference, hardened by codesign alone, shows it) -- the refusal
                   itself is checked only where the Mac enforces it, the flags always.
  helpers          the helpers Kontor builds itself are hardened where they lie and still do their work: the Touch ID helper
                   (transport check), the password window for balances (its answer to a wrong call), the receipt reader (an
                   empty file), Kontor's app (built by the job's earlier step: a running window, nothing attaches) -- and the
                   installed service's page says "gehärtet" for each (Einstellungen -> Updates)

attach_fails(pid) is used by tests/test_mac_model.py for llama-server's hardened twin too.

Usage: python3 tests/mac_harden.py attach|helpers   (macOS only; no data, made-up password)"""
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
__import__("program")  # the program's parts on the path (src/<area>/)

import harden  # noqa: E402

CS_VALID, CS_GET_TASK_ALLOW, CS_RUNTIME = 0x1, 0x4, 0x10000      # the kernel's code-signing flags of a running process

CSOPS = r"""
import ctypes, sys
lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
flags = ctypes.c_uint32(0)
print(flags.value if lib.csops(int(sys.argv[1]), 0, ctypes.byref(flags), 4) == 0 else -1)
"""

TASK_FOR_PID = r"""
import ctypes, sys
lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
me = ctypes.c_uint32.in_dll(lib, "mach_task_self_")
task = ctypes.c_uint32(0)
print(lib.task_for_pid(me, int(sys.argv[1]), ctypes.byref(task)))
"""


def sh(*cmd, check=True, **kw):
    r = subprocess.run(list(cmd), capture_output=True, text=True, **kw)
    if check and r.returncode != 0:
        raise SystemExit("%s: exit %d\n%s%s" % (" ".join(cmd), r.returncode, r.stdout, r.stderr))
    return r


def sip_on() -> bool:
    return "enabled" in sh("/usr/bin/csrutil", "status", check=False).stdout


def lldb_attaches(pid: int, root: bool = False) -> tuple:
    """Does lldb get hold of the process (and let it go again)? (attached, what it said)"""
    cmd = (["/usr/bin/sudo", "-n"] if root else []) + ["/usr/bin/lldb", "--batch", "-p", str(pid), "-o", "process detach"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return False, "lldb: no answer in time"
    said = (r.stdout + r.stderr).strip()
    return "attach failed" not in said and ("Process %d stopped" % pid) in said, said[-400:]


def task_port(pid: int, root: bool = False) -> int:
    """task_for_pid from another process (of the same user, or root): 0 when it gets the process's task port, its refusal
    (a number > 0) when not -- -1 when the probe itself did not run (no sudo, ctypes): that proves nothing."""
    cmd = (["/usr/bin/sudo", "-n"] if root else []) + [sys.executable, "-I", "-c", TASK_FOR_PID, str(pid)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    try:
        return int(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return -1


def cs_flags(pid: int) -> int:
    """The kernel's code-signing flags of the running process (csops, CS_OPS_STATUS) as another process of the same user sees
    them -- -1 when the probe did not run."""
    r = subprocess.run([sys.executable, "-I", "-c", CSOPS, str(pid)], capture_output=True, text=True, timeout=60)
    try:
        return int(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return -1


def waiting_program(work: str, name: str, *sign) -> subprocess.Popen:
    """A small program that only waits, signed with codesign's arguments `sign`, running."""
    src = os.path.join(work, "wait.c")
    with open(src, "w") as f:
        f.write("#include <unistd.h>\nint main(void) { sleep(300); return 0; }\n")
    exe = os.path.join(work, name)
    sh("/usr/bin/cc", "-o", exe, src)
    sh("/usr/bin/codesign", "--force", "--options", "runtime", *sign, "--sign", "-", exe)
    proc = subprocess.Popen([exe])
    time.sleep(1)
    return proc


_CONTROL: dict = {}


def control() -> dict:
    """The counter-proofs, once, with two small programs of the same user. One signed to allow a debugger (get-task-allow):
    lldb must attach to it -- else the proof that it cannot attach to Kontor says nothing (Developer Tools access); task_for_pid
    and root count only as far as they get that one: a probe that gets nothing anywhere proves nothing either. The other hardened
    by codesign alone, no exception: does this Mac keep a debugger out of a hardened program at all (`enforced`)? Without System
    Integrity Protection it does not -- then that lldb attaches to Kontor's says nothing about Kontor. The flags of both show that
    csops reads them (the one allowing a debugger has get-task-allow, the reference the Hardened Runtime)."""
    if _CONTROL:
        return _CONTROL
    work = tempfile.mkdtemp(prefix="kontor-control-")
    procs = []
    try:
        ent = os.path.join(work, "open.plist")
        with open(ent, "wb") as f:
            f.write(plistlib.dumps({"com.apple.security.get-task-allow": True}))
        open_ = waiting_program(work, "wait-open", "--entitlements", ent)
        procs.append(open_)
        open_flags = cs_flags(open_.pid)
        assert open_flags > 0 and open_flags & CS_GET_TASK_ALLOW, "csops does not read the flags: %d" % open_flags
        got, said = lldb_attaches(open_.pid)
        assert got, ("lldb attaches to nothing here, not even to a program that allows a debugger (Developer Tools access?): "
                     "the proof that it cannot attach to Kontor would say nothing -- " + said)
        kr = task_port(open_.pid)
        root_kr = task_port(open_.pid, root=True) if sip_on() else -1
        root_got = sip_on() and lldb_attaches(open_.pid, root=True)[0]
        ref = waiting_program(work, "wait-ref")
        procs.append(ref)
        ref_flags = cs_flags(ref.pid)
        assert ref_flags > 0 and ref_flags & CS_RUNTIME, "the reference does not run hardened: %d" % ref_flags
        enforced = not lldb_attaches(ref.pid)[0]
        _CONTROL.update(user_tfp=kr == 0, root_tfp=root_kr == 0, root_lldb=bool(root_got), enforced=enforced, ref_flags=ref_flags)
        root = ("; as root: lldb %s, task_for_pid %d" % ("attaches" if root_got else "does not attach", root_kr) if sip_on()
                else "; System Integrity Protection off -- root not tried")
        print("counter-proof (a program that allows a debugger): lldb attaches; task_for_pid as the same user %d%s" % (kr, root))
        print("reference (hardened by codesign alone, flags 0x%x): %s" % (ref_flags, "lldb refused -- this Mac keeps a debugger out"
              if enforced else "lldb attaches -- this Mac lets a debugger into any hardened program: whether one gets into "
              "Kontor's is not checked here, only that they run hardened"))
    finally:
        for p in procs:
            p.kill()
            p.wait()
        shutil.rmtree(work, ignore_errors=True)
    return _CONTROL


def attach_fails(pid: int, what: str) -> None:
    """The process runs hardened (the kernel's flags: the Hardened Runtime, no more open to a debugger than the reference) --
    and where this Mac keeps a debugger out of a hardened program at all (control: `enforced`), nothing of the same user attaches
    to it, and with System Integrity Protection on, not root either. Each way only where the counter-proof shows it works at all:
    lldb always, task_for_pid and root where they get the program that allows a debugger."""
    c = control()
    flags = cs_flags(pid)
    assert flags > 0 and flags & CS_VALID and flags & CS_RUNTIME, "%s: does not run hardened (flags %d)" % (what, flags)
    assert not flags & CS_GET_TASK_ALLOW & ~c["ref_flags"], "%s: runs open to a debugger (flags 0x%x)" % (what, flags)
    if not c["enforced"]:
        print("%s: runs hardened (flags 0x%x) -- whether lldb gets in is not checked here (see the reference)" % (what, flags))
        return
    got, said = lldb_attaches(pid)
    assert not got, "%s: lldb attached as the same user\n%s" % (what, said)
    line = "%s: runs hardened (flags 0x%x); same user -- lldb refused" % (what, flags)
    if c["user_tfp"]:
        kr = task_port(pid)
        assert kr > 0, "%s: task_for_pid as the same user (%d)" % (what, kr)
        line += ", task_for_pid %d" % kr
    if c["root_tfp"]:
        kr_root = task_port(pid, root=True)
        assert kr_root > 0, "%s: task_for_pid as root, System Integrity Protection on (%d)" % (what, kr_root)
        line += "; root -- task_for_pid %d" % kr_root
    if c["root_lldb"]:
        got_root, said_root = lldb_attaches(pid, root=True)
        assert not got_root, "%s: lldb attached as root (System Integrity Protection on)\n%s" % (what, said_root)
        line += "; root -- lldb refused"
    print(line)


def signature(path: str) -> dict:
    i = harden.info(path)
    print("  %s: %s" % (os.path.basename(path.rstrip("/")), json.dumps(i)))
    return i


def hardened(path: str, what: str, keys=None) -> None:
    i = signature(path)
    assert i.get("signed") and i.get("runtime") and not i.get("never"), "%s: not hardened (%s)" % (what, i)
    if keys is not None:
        assert sorted(i.get("keys") or []) == sorted(keys), "%s: exceptions %s, not %s" % (what, i.get("keys"), keys)


# ---------------------------------------------------------------------------------------------------------------------------
def attach() -> None:
    import pyboot
    # the service as launchd runs it: the starter (Apple's Python) and its child in Kontor's own Python, hardened
    ps = sh("/bin/ps", "-axo", "pid=,ppid=,command=").stdout.splitlines()
    kids = [(int(x.split()[0]), " ".join(x.split()[2:])) for x in ps if "kontor.py --quiet start" in x and pyboot.HARD + " " in x]
    assert len(kids) == 1, "the service does not run in Kontor's hardened Python: %s" % [x for x in ps if "kontor.py" in x]
    pid, cmd = kids[0]
    exe = cmd.split(" -I ")[0]
    print("the service: %d %s" % (pid, exe))
    hardened(exe, "Kontor's own Python")
    st = pyboot.read_state(ROOT)
    print("its note:", json.dumps(st.get("hard")))
    assert st["hard"]["ok"] is True and not st["hard"].get("failed"), st.get("hard")
    attach_fails(pid, "the service in Kontor's own Python")

    # a small program of the same user signed by harden.sign: nothing gets in (the counter-proof, a debugger allowed: control())
    work = tempfile.mkdtemp(prefix="kontor-attach-")
    proc = None
    try:
        src = os.path.join(work, "wait.c")
        with open(src, "w") as f:
            f.write("#include <unistd.h>\nint main(void) { sleep(300); return 0; }\n")
        hard = os.path.join(work, "wait-hard")
        sh("/usr/bin/cc", "-o", hard, src)
        assert harden.sign(hard, ()) == "", "harden.sign failed"
        assert harden.sign("/bin/ls", ()) == "no program" and harden.plain("/usr/bin/true") == "no program"    # never a program not Kontor's
        hardened(hard, "harden.sign", [])
        proc = subprocess.Popen([hard])
        time.sleep(1)
        attach_fails(proc.pid, "a program signed by harden.sign")
    finally:
        if proc:
            proc.kill()
            proc.wait()
        shutil.rmtree(work, ignore_errors=True)
    print("ok")


# ---------------------------------------------------------------------------------------------------------------------------
def helpers() -> None:
    import auth
    import mac_app
    import mm_history
    import receipt_text
    notes = lambda: harden.notes(ROOT)
    # the Touch ID helper: built (or already built by the service), hardened, and its check passes hardened
    print("Touch ID helper:", auth.build_touchid())
    print("  note:", json.dumps(notes().get("touchid")))
    hardened(auth.TOUCHID_APP, "Touch ID helper", [])
    assert auth._touchid_works() == "", auth._touchid_works()
    # the password window for balances: built as Kontor builds it before it asks, hardened, it answers a wrong call
    work = tempfile.mkdtemp(prefix="kontor-")
    try:
        exe = os.path.join(work, "Kontor")
        sh("swiftc", "-O", "-o", exe, mm_history.HELPER_SRC, timeout=600)
        mm_history._harden_helper(exe)
        print("password window, note:", json.dumps(notes().get("history")))
        assert (notes().get("history") or {}).get("ok") is True, notes().get("history")
        hardened(exe, "password window", [])
        assert subprocess.run([exe], capture_output=True, timeout=60).returncode == 2
    finally:
        shutil.rmtree(work, ignore_errors=True)
    # the receipt reader: hardened where it lies, still reads (an empty file: no text)
    exe = receipt_text._helper()
    print("receipt reader, note:", json.dumps(notes().get("receipts")))
    assert (notes().get("receipts") or {}).get("ok") is True, notes().get("receipts")
    hardened(exe, "receipt reader", [])
    out = json.loads(subprocess.run([exe], input=b"", capture_output=True, timeout=60).stdout.decode("utf-8"))
    assert out.get("how") == "none", out
    # Kontor's app (built by the job's step before): hardened with the microphone only; a running window, nothing attaches
    print("app, note:", json.dumps(notes().get("app")))
    hardened(mac_app.APP, "Kontor's app", ["microphone"])
    app = subprocess.Popen([os.path.join(mac_app.APP, "Contents", "MacOS", "Kontor")], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        time.sleep(4)
        assert app.poll() is None, "Kontor's app ended at once: %s" % app.stderr.read()[-600:]
        attach_fails(app.pid, "Kontor's app")
    finally:
        app.terminate()
        try:
            app.wait(20)
        except subprocess.TimeoutExpired:
            app.kill()
    # the installed service says so (Einstellungen -> Updates): every part there hardened -- what each signature says
    import mac_python
    c = mac_python.Client()
    c.sign_in()
    code, r = c.call("/api/update/status")
    rows = {x["part"]: x for x in r.get("hardened") or []}
    print("the page's lines:", json.dumps(rows))
    assert code == 200 and set(rows) == set(harden.PARTS), (code, rows)
    for part in ("python", "app", "touchid", "history", "receipts"):
        assert rows[part]["present"] and rows[part]["hardened"], rows[part]
    assert rows["app"]["keys"] == ["microphone"], rows["app"]
    print("ok")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if sys.platform != "darwin" or what not in ("attach", "helpers"):
        raise SystemExit(__doc__)
    {"attach": attach, "helpers": helpers}[what]()
