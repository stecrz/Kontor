#!/usr/bin/env python3
"""Kontor -- Automatisierung, Bilanz, Kapitalfluss, Planung und Belege auf MoneyMoney (macOS).

Commands (everything else only in the interface, after signing in -- the terminal is no way around it):
  start             run the service: web interface (http://127.0.0.1:8765/) and the scheduled syncs -- quit in the interface:
                    only a page there that starts it again once it is opened (standby.py)
  open              open the interface: Kontor's own app on this Mac, else the browser (the service must run)
  install           set up the service in the background (starts at login, keeps running); builds the Touch ID helper
  uninstall         remove Kontor: service, settings, data, log, data key (--program: the program folder too; --yes: without
                    the question) -- receipts and MoneyMoney stay; with the Kontor password or Touch ID
  password          set a new Kontor password -- with the current one or Touch ID
  version           version number

Datenordner: ~/Library/Application Support/Kontor (oder Umgebungsvariable KONTOR_DIR).
Alle Daten dort sind verschluesselt; den Schluessel gibt nur die Anmeldung frei (Passwort oder Touch ID, access.py). Klartext
sind nur kontor.log (ohne Kontonummern, Salden oder Passwoerter), service.out.log und service.err.log (was der Dienst sonst
ausgibt, etwa wenn er nicht startet), start.json (Port, Adresse, Sprache -- keine Daten), key.json (der Schluessel nur verpackt)
und service.quit (Kontor ist beendet und wartet, bis es geoeffnet wird: standby.py -- nur die Uhrzeit).
"""
from __future__ import annotations

import argparse
import fcntl
import getpass
import logging
import logging.handlers
import os
import plistlib
import socket
import subprocess
import sys
import time
from typing import List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))


def sources(root: str = HERE) -> List[str]:
    """Where the program's parts are imported from: each folder in src/, sorted -- src/<area>/<part>.py is imported as <part>
    (a part's name is unique across the areas: tests/test_rules.py). No src/ (an update cut off): none -- the starter still starts."""
    src = os.path.join(root, "src")
    names = sorted(os.listdir(src)) if os.path.isdir(src) else []
    return [os.path.join(src, d) for d in names if d[:1] not in "._" and os.path.isdir(os.path.join(src, d))]


# the areas first: a file of a part's name lying in the program folder itself is never loaded in its place
sys.path[:0] = [p for p in sources() + [HERE] if p not in sys.path]

# Before any other part of Kontor is loaded: `start` may hand the service to Kontor's own Python (pyboot.py) -- this process
# then only stays as its starter. Whatever goes wrong there is no reason not to start: the service runs here, as before.
# (This file and pyboot.py keep running with Python 3.9: it is the Mac's own Python that starts them.)
try:
    import pyboot  # noqa: E402
    if __name__ == "__main__" and pyboot.is_start(sys.argv[1:]):
        pyboot.start()                      # (nothing handed in: its folder is the one it lies in, the words are sys.argv)
except Exception as _e:  # pragma: no cover
    sys.stderr.write("Kontor: its own Python could not be started (%s: %s) -- running in this one\n" % (type(_e).__name__, _e))

import access  # noqa: E402
import auth  # noqa: E402
import updates  # noqa: E402
import i18n  # noqa: E402
from core import merged_config, version  # noqa: E402
import storage  # noqa: E402
from storage import Store  # noqa: E402
from i18n import tr  # noqa: E402

log = logging.getLogger("kontor")
DATA_DIR = os.environ.get("KONTOR_DIR") or os.path.expanduser("~/Library/Application Support/Kontor")
LAUNCHD_LABEL = updates.LABEL


class OneFileHandler(logging.handlers.RotatingFileHandler):
    """The log as one file: grown past maxBytes, it keeps its newest half (from the start of a line) instead of numbered copies."""

    def doRollover(self):
        if self.stream:
            self.stream.close()
            self.stream = None
        try:
            with open(self.baseFilename, "rb") as f:
                f.seek(0, 2)
                size = f.tell()
                f.seek(max(0, size - self.maxBytes // 2))
                data = f.read()
            cut = data.find(b"\n")
            with open(self.baseFilename, "wb") as f:
                f.write(data[cut + 1:] if cut >= 0 else data)
        except OSError:
            pass
        self.stream = self._open()


def setup_logging(quiet: bool) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        os.chmod(DATA_DIR, 0o700)
    except OSError:
        pass
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    path = os.path.join(DATA_DIR, "kontor.log")
    fh = OneFileHandler(path, maxBytes=2_000_000, encoding="utf-8")
    fh.setFormatter(fmt)
    fh.setLevel(logging.DEBUG)
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)          # Datei: alles (ohne Zugangsdaten); Terminal: ab INFO
    root.addHandler(fh)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    if not quiet:
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(logging.Formatter("%(message)s"))
        sh.setLevel(logging.INFO)
        root.addHandler(sh)


def start_config() -> dict:
    """What the commands need without the data (they never read them): port, address, certificate, language."""
    cfg = merged_config({"ui": access.start_settings(DATA_DIR)})
    i18n.set_lang((cfg.get("ui") or {}).get("language") or "de")
    return cfg


class Lock:
    def __init__(self, name: str):
        self.path = os.path.join(DATA_DIR, name)

    def __enter__(self):
        self.f = open(self.path, "w")
        try:
            fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            sys.exit(tr("s_kontor_laeuft_bereits_s") % self.path)
        return self

    def __exit__(self, *a):
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


# ---------------------------------------------------------------------------
# Befehle
# ---------------------------------------------------------------------------

def which_python() -> None:
    """In the service: to the starter that Kontor's parts are loaded in this Python (pyboot.py; that Kontor serves is said in
    service.serve), and to the log which Python this is -- and why not Kontor's own, when that did not start."""
    own = False
    try:
        pyboot.ready()
        pyboot.watch()
        own = bool(pyboot.starter())
        for line in pyboot.notes:
            log.error(line)
        if pyboot.hard_failed():                # (the starter noted it: the twin did not serve, the build's own program does)
            log.warning(pyboot.hard_failed())
    except Exception:  # pragma: no cover - never a reason not to serve
        log.exception("Starter")
    log.info("Python %s (%s)", ".".join(str(x) for x in sys.version_info[:3]), "Kontor's own" if own else "the Mac's")


def tidy_python() -> None:
    """In the one service that runs (it holds the lock): what an earlier try to load a Python left behind and a build no
    longer in use go."""
    try:
        import pyruntime
        pyruntime.Runtime(HERE).sweep()
    except Exception:  # pragma: no cover - never a reason not to serve
        log.exception("Python")


def cmd_start(args) -> int:
    import standby
    if standby.marked(DATA_DIR):            # Kontor was quit: only the page that starts it again, nothing of the service
        which_python()
        with Lock("service.lock"):
            opened = standby.serve(DATA_DIR, ui_port(start_config()))
        if opened:
            from service import restart_process
            restart_process()               # (as after an update: the service starts anew, now without the mark)
        return 0
    from service import App, serve
    which_python()
    with Lock("service.lock"):
        tidy_python()
        app = App(Store.closed(DATA_DIR), DATA_DIR)         # locked: the data key comes with the first sign-in
        serve(app)
    return 0


def ui_port(cfg: dict) -> int:
    return int((cfg.get("ui") or {}).get("port") or 8765)


def ui_url(cfg: dict) -> str:
    """The interface on this Mac: always http on 127.0.0.1 -- a certificate serves only the address for other devices."""
    return "http://127.0.0.1:%d/" % ui_port(cfg)


def cmd_oeffnen(args) -> int:
    cfg = start_config()
    import mac_app
    if mac_app.ready():                         # Kontor's own app on this Mac, else the browser
        mac_app.set_address(ui_port(cfg))
        if mac_app.open_app():
            return 0
    subprocess.run(["open", ui_url(cfg)])
    return 0


def unlock_cli() -> Optional[Store]:
    """The data key in the terminal -- only as in the interface: Touch ID where it is switched on and set up, else (or after a
    cancel) the Kontor password, three tries. None: not confirmed. Nothing set up yet (no key file, no data): an empty store
    without a key; encrypted data without their key file: refused (nothing to confirm with, nothing is touched)."""
    st = access.state(DATA_DIR)
    if st == "broken":
        raise storage.StoreError(tr("s_schluesseldatei_kaputt"))
    if st == "new":
        if access.has_data(DATA_DIR):
            raise storage.StoreError(tr("s_schluessel_passt_nicht"))
        return Store(DATA_DIR, None)
    cfg = start_config()
    if (cfg.get("ui") or {}).get("touchid", True) and access.touchid_ready(DATA_DIR):
        print(tr("s_cli_touchid"))
        got = access.unlock_touchid(DATA_DIR)
        if got:
            return Store(DATA_DIR, got[0])
    for _ in range(3):
        try:
            pw = getpass.getpass(tr("s_cli_passwort"))
        except (EOFError, KeyboardInterrupt):
            return None
        got = access.unlock_password(DATA_DIR, pw)
        if got:
            return Store(DATA_DIR, got[0])
        time.sleep(1)
        print(tr("s_passwort_falsch"))
    return None


def cmd_passwort(args) -> int:
    try:
        store = unlock_cli()
    except Exception as e:                  # the password check does not open: nothing is changed
        print(tr("s_fehler_s") % e); return 1
    if store is None:
        print(tr("s_cli_nicht_bestaetigt")); return 1
    if not store.encrypted:
        print(tr("s_noch_kein_passwort_wird_beim")); return 1
    pw = getpass.getpass(tr("s_neues_passwort_fuer_die_oberflaeche"))
    if pw != getpass.getpass(tr("s_cli_wiederholen")):
        print(tr("s_stimmt_nicht_ueberein")); return 1
    err = auth.password_ok(pw)
    if err:
        print(err); return 1
    try:
        access.change_password(DATA_DIR, store.master, pw)      # the key wrapped with the new password
        store.save("auth.json", auth.with_offline(auth.hash_password(pw), pw))
    except storage.StoreError as e:
        print(tr("s_fehler_s") % e); return 1
    print(tr("s_passwort_gesetzt_laufende_sitzungen_bl"))
    return 0


def launchd_path(label: str = LAUNCHD_LABEL) -> str:
    return updates.plist_path(label)


def build_touchid() -> str:
    return auth.build_touchid(force=True)


def own_python() -> None:
    """Installing: Kontor's own Python (pyruntime.py) -- loaded, checked and tried now, so that the service starts in it (also a
    newer one than the one loaded). Not when you say so here (KONTOR_PYTHON=apple); whatever goes wrong, the Mac's Python serves
    and the line says why."""
    if sys.platform != "darwin" or os.environ.get("KONTOR_PYTHON") == "apple":
        return
    try:
        import pyruntime
        rt = pyruntime.Runtime(HERE)
        st = rt.status()
        if st["supported"] and not (st["use"] == "own" and st["loaded"] and not st["newer"] and not st["failed"]):
            rt.install_now(print)
    except Exception as e:
        print(tr("s_py_cli_fehler") % ("%s: %s" % (type(e).__name__, e)))


def cmd_install(args) -> int:
    cfg = start_config()
    if not access.password_set(DATA_DIR):
        print(tr("s_noch_kein_passwort_wird_beim"))
    print(tr("s_touchid_helfer") % build_touchid())
    import mac_app
    mac_app.set_address(ui_port(cfg))
    try:                                        # Kontor's own app: a failed build stops nothing (the browser still works)
        print(tr("s_mac_app") % mac_app.build())
    except Exception as e:
        print(tr("s_mac_app") % e)
    own_python()
    import standby
    why = standby.unmark(DATA_DIR)          # installed anew: Kontor runs (also when it had been quit)
    if why:                                 # (else only the page would wait at Kontor's address -- and answer as if it ran)
        print(tr("s_standby_fehler") % why)
        return 1
    plist = {
        "Label": LAUNCHD_LABEL,
        # the Mac's own Python starts Kontor, always (pyboot.py): with Kontor's own chosen, it hands the service over at each start
        "ProgramArguments": [pyboot.launch_python(HERE), os.path.join(HERE, "kontor.py"), "--quiet", "start"],
        "RunAtLoad": True,
        "KeepAlive": True,
        "ProcessType": "Interactive",
        "EnvironmentVariables": {"KONTOR_DIR": DATA_DIR, "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"},
        "StandardOutPath": os.path.join(DATA_DIR, "service.out.log"),
        "StandardErrorPath": os.path.join(DATA_DIR, "service.err.log"),
    }
    os.makedirs(os.path.dirname(launchd_path()), exist_ok=True)
    with open(launchd_path(), "wb") as f:
        plistlib.dump(plist, f)
    port = ui_port(cfg)
    subprocess.run(["launchctl", "unload", launchd_path()], capture_output=True)
    for _ in range(50):                     # the old service lets go of the port first, else it would count as started
        if not service_answers(port):
            break
        time.sleep(0.1)
    load_service()
    print(tr("s_dienst_eingerichtet_startet_beim_anmel") % launchd_path())
    if not wait_for_service(port, sys.stdin.isatty()):
        return 1
    print(tr("s_oberflaeche_s_python3_kontor_py") % ui_url(cfg))
    print(tr("s_beim_ersten_lauf_fragt_macos"))
    return 0


def service_answers(port: int) -> bool:
    """The service listens on 127.0.0.1 (always there, always http)."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def service_loaded() -> bool:
    return subprocess.run(["launchctl", "print", "gui/%d/%s" % (os.getuid(), LAUNCHD_LABEL)], capture_output=True).returncode == 0


def stop_service() -> None:
    """Kontor's own background service ends (fixed label, this user's session) -- launchd does not start it again."""
    subprocess.run(["launchctl", "bootout", "gui/%d/%s" % (os.getuid(), LAUNCHD_LABEL)], capture_output=True)


def load_service() -> None:
    """-w: also lifts a 'launchctl disable'. Switched off under Login Items ('Allow in the Background'), macOS refuses the load
    (error 5) -- wait_for_service says so."""
    r = subprocess.run(["launchctl", "load", "-w", launchd_path()], capture_output=True, text=True)
    if r.returncode != 0 or r.stderr.strip():
        log.debug("launchctl load: %s", (r.stderr or r.stdout).strip())


def wait_for_service(port: int, interactive: bool) -> bool:
    """Until the service answers. Not loaded: macOS keeps it from running in the background -- open that page in System
    Settings and load again until it is allowed. Loaded but silent: still starting (or a dialog of macOS waits), the log helps.
    In the terminal it waits until then (ctrl-C cancels), otherwise for half a minute."""
    hint_bg = hint_log = False
    start = time.time()
    try:
        while True:
            if service_answers(port):
                if hint_bg or hint_log:
                    print(tr("s_dienst_laeuft"))
                return True
            if not service_loaded():
                if not hint_bg:
                    hint_bg = True
                    print(tr("s_hintergrund_erlauben"))
                    subprocess.run(["open", "x-apple.systempreferences:com.apple.LoginItems-Settings.extension"], capture_output=True)
                load_service()
            elif not hint_log and time.time() - start > 15:
                hint_log = True
                print(tr("s_dienst_antwortet_noch_nicht") % os.path.join(DATA_DIR, "service.err.log"))
            if not interactive and time.time() - start > 30:
                return False
            time.sleep(2 if hint_bg else 0.5)
    except KeyboardInterrupt:
        print()
        return False


def cmd_uninstall(args) -> int:
    """The same as Settings -> Backup -> Uninstall: the service, Kontor's own files in the data folder (settings, data, log),
    the data key (only when no encrypted file is left) and, with --program, the program folder. Receipts, linked documents and
    MoneyMoney stay. Asks first (unless --yes)."""
    import service
    if not args.yes:
        try:
            ans = input(tr("deinstall_frage") + (" " + tr("deinstall_programmordner") if args.program else "") + " " + tr("deinstall_ja_nein") + " ").strip().lower()
        except EOFError:
            ans = ""
        if ans not in ("j", "ja", "y", "yes"):
            print(tr("s_deinstall_abgebrochen"))
            return 1
    # the key first: encrypted data that cannot be opened stay, and so does everything else (the key might still be needed)
    try:
        store = unlock_cli()                # as in the interface: only with the Kontor password (or Touch ID)
        if store is not None:
            # settings damaged for good (the key is right): Kontor goes all the same -- only the program folder stays then,
            # as receipts or linked documents may lie in it and the settings would have said where
            raw, why = store.read_record("config.json")
            cfg = merged_config(raw)
    except Exception as e:                  # the key or the settings cannot be read right now: nothing is deleted
        print(tr("s_fehler_s") % e)
        return 1
    if store is None:
        print(tr("s_cli_nicht_bestaetigt")); return 1
    app = service.App.__new__(service.App)
    app.data_dir, app.program_dir, app.store, app.config = DATA_DIR, HERE, store, cfg
    lost = bool(why) or service.App.settings_lost(app)
    if why:
        log.warning("Uninstall: the settings do not read -- going on with the factory settings, the program folder stays")
    no = service.App.uninstall_problem(app, program=args.program and not lost)
    if no:                                  # folders that do not look like Kontor's: said before anything is touched -- the service runs on
        print(no)
        return 1
    if sys.platform == "darwin":            # stop the service: launchd would start it again
        stop_service()
    r = service.App.uninstall(app, program=args.program and not lost)
    if r.get("error"):
        print(r["error"])
        return 1
    service.remove_stale_demos(0)           # the demo's folder (the service removes it only at its own end): receipts uploaded there are not encrypted
    print(tr("deinstalliert_text" if r["key_removed"] else "deinstalliert_ohne_schluessel"))
    if lost and args.program:
        print(tr("s_deinstall_programm_bleibt"))
    if r.get("receipts"):
        print(tr("deinstall_belege_bleiben", r["receipts"]))
    if r.get("foreign"):
        print(tr("deinstall_fremd", DATA_DIR, ", ".join(r["foreign"])))
    if r.get("kept"):
        print(tr("deinstall_geblieben", ", ".join(r["kept"])))
    if sys.platform == "darwin":            # Kontor's own app: quits; what it wrote while this ran goes too
        import mac_app
        mac_app.remove_data(quit_first=True)
    if sys.platform == "darwin":            # macOS keeps the automation permissions (MoneyMoney, System Events); only tccutil removes them
        print(tr("s_freigaben_entfernen"))
    return 0


def cmd_version(args) -> int:
    print(version())
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="kontor", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quiet", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("start", cmd_start), ("open", cmd_oeffnen), ("password", cmd_passwort), ("install", cmd_install), ("version", cmd_version)):
        sub.add_parser(name).set_defaults(fn=fn)
    un = sub.add_parser("uninstall"); un.set_defaults(fn=cmd_uninstall)
    un.add_argument("--program", action="store_true"); un.add_argument("--yes", action="store_true")
    args = ap.parse_args(argv)
    setup_logging(args.quiet)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
