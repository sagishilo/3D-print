"""Why a printer in Farm (LAN) mode does not connect, as a person can act on it (pure, tests/test_printer_mode.py).

Bambu printers answer on 8883 (MQTT) and 990 (FTPS) only with LAN Only Mode on; with it off (Bambu App / Cloud) the
ports are closed. Switching LAN Only Mode also makes the printer show a new access code, which the farm then lacks.
"""

from __future__ import annotations

import re

NO_ANSWER = ("no answer on 8883: the printer may still be in Bambu App (Cloud) mode (turn LAN Only Mode ON on its "
             "screen), switched off, asleep, or at another IP address")
CODE_REFUSED = ("the printer refused the access code: Bambu shows a new one when LAN Only Mode is switched. Run python "
                "scripts/connect_printers.py with the code on its screen (Settings > LAN Only Mode)")
CERT_CHANGED = ("another certificate answered at this address: the printer was reset or replaced, or another device has "
                "its IP. Next to the printer, run python scripts/connect_printers.py again")

# What the errors say (patterns, matched on the error's repr in lower case)
_CERT = re.compile(r"certificate changed|pinmismatch")
_CODE = re.compile(r"mqttconnecterror|not authorized|bad user name or password|\b530\b|login incorrect")
_NO_ANSWER = re.compile(r"timed out|timeout|refused|unreachable|no route|name or service|errno 11[13]")


def link_hint(stage: str, error: str) -> str:
    """The hint for one failed connection: its stage (adapter.stage) and the error's repr."""
    e = error.lower()
    if _CERT.search(e):
        return CERT_CHANGED
    if _CODE.search(e):
        return CODE_REFUSED
    if (stage.startswith("connecting") or not stage) and _NO_ANSWER.search(e):
        return NO_ANSWER
    return f"cannot connect while {stage or 'connecting'}: {error[:120]}"
