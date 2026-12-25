"""On a Mac (GitHub's): Kontor's own call of MoneyMoney's script (mm_bridge.Bridge._call), with the real osascript -- what is asked
goes over its standard input and arrives whole. MoneyMoney is not there and never asked: the script refuses each of these first,
its message names what it read."""
import unittest.mock

__import__("program")          # Kontor's search path
import mm_bridge as B  # noqa: E402

for name in ("kommentar", "Bär & Söhne 😀 \"x\" \\ é", "ß" * 20000):
    with unittest.mock.patch.object(B, "is_running", lambda: True):
        try:
            B.Bridge(dry_run=False)._call("setTransaction", {"id": 1, name: "x"})
        except B.MoneyMoneyError as e:
            assert "Angabe nicht erlaubt: " + name in str(e), (name[:40], str(e)[:300], len(str(e)))
        else:
            raise SystemExit("let through: " + name[:40])
print("ok")
