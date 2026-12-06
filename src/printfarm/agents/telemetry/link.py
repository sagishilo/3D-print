"""Why a printer in Farm (LAN) mode does not connect, as a person can act on it (pure, tests/test_printer_mode.py).

Bambu printers answer on 8883 (MQTT) and 990 (FTPS) only with LAN Only Mode on; with it off (Bambu App / Cloud) the
ports are closed. Switching LAN Only Mode also makes the printer show a new access code, which the farm then lacks.
"""

from __future__ import annotations

import re

NO_ANSWER = ("the printer did not answer: it may still be in Bambu App (Cloud) mode (turn LAN Only Mode ON on its "
             "screen), switched off, asleep, or at another IP address")
CODE_REFUSED = ("the printer refused the access code: Bambu shows a new one when LAN Only Mode is switched. Type the "
                "code on its screen in Settings > Printers > Address & access code")
NOT_CONNECTING = "the printer did not connect: restart it, then check its address and access code in Settings > Printers"
CERT_CHANGED = ("another certificate answered at this address: the printer was reset or replaced, or another device has "
                "its IP. Next to the printer, check it again in Settings > Printers > Address & access code")

# A connection check from Settings (probe.check_link): its steps, in order, and what to do when one fails. Plain
# sentences without the error itself (that goes in the check's ``error`` field, shown in Expert mode only).
STEPS = ("network", "code", "report", "files", "camera")
NOT_FOUND = ("nothing answered at this address: check the IP on the printer's screen (Settings > Network) and that "
             "LAN Only Mode is on")
NEW_CERTIFICATE = ("a different printer answered at this address. If the printer was reset or replaced and its screen "
                   "shows this IP, tick \"I'm next to the printer\" and check again")
WRONG_CODE = "the printer refused the access code: type the code its screen shows now (Settings > LAN Only Mode)"
NO_REPORT = ("the printer took the code but sent nothing: check its serial number, and that LAN Only Mode and "
             "Developer Mode are on")
FILES_REFUSED = "the printer refused files with this access code: type the code its screen shows now"
FILES_FAILED = "files cannot be sent to the printer: restart it and check again"
NO_CAMERA = "the camera did not answer: printing works without it"
CHECK_BUSY = "the printer is printing or starting a print: change its address or code after the print"
CHECK_RUNNING = "this printer is already being checked"
CODE_UNREADABLE = "the access code could not be read: type it again"
NOT_BAMBU = "only Bambu printers have an address and access code here"
CHECK_INTERRUPTED = "the check stopped when the farm restarted: check again"
CHECK_SAVED = "Saved: the farm connects with the new details"
CHECK_NOT_SAVED = "Not saved: the farm keeps the details it had"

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
    return NOT_CONNECTING  # the stage and the error itself travel in PrinterLinkProblem, for Expert mode
