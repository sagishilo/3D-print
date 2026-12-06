"""Farm (LAN) / Bambu App (Cloud) per printer: the connection hints (telemetry/link.py), what Print and the schedule
say about a printer in Bambu App mode, and telemetry stopping / restarting a printer's connection on a mode change."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from printfarm.agents.fleet.policy import QPrinter
from printfarm.agents.fleet.readiness import PrinterNow, check, product_job
from printfarm.agents.telemetry.link import CERT_CHANGED, CODE_REFUSED, NO_ANSWER, NOT_CONNECTING, link_hint


@pytest.mark.parametrize(("stage", "error", "hint"), [
    ("connecting (TCP, TLS, MQTT login)", "MqttError('timed out')", NO_ANSWER),
    ("connecting (TCP, TLS, MQTT login)", "ConnectionRefusedError(111, 'Connect call failed')", NO_ANSWER),
    ("connecting (TCP, TLS, MQTT login)", "OSError(113, 'No route to host')", NO_ANSWER),
    ("connecting (TCP, TLS, MQTT login)", "MqttConnectError()", CODE_REFUSED),
    ("", "error_perm('530 Login incorrect.')", CODE_REFUSED),
    ("connecting (TCP, TLS, MQTT login)", "PinMismatch(\"the printer's certificate changed (expected AB…)\")", CERT_CHANGED),
])
def test_a_failed_connection_says_what_to_check(stage, error, hint):
    assert link_hint(stage, error) == hint


def test_the_hints_name_the_fix():
    assert "Bambu App (Cloud) mode" in NO_ANSWER and "LAN Only Mode ON" in NO_ANSWER
    assert "Address & access code" in CODE_REFUSED and "new one" in CODE_REFUSED
    other = link_hint("reading reports", "ValueError('bad JSON')")
    assert other == NOT_CONNECTING and "8883" not in NO_ANSWER


def test_print_says_a_printer_is_in_bambu_app_mode():
    now = datetime(2026, 12, 5, tzinfo=UTC)
    mini = QPrinter("bambu-a1-mini", "PLA", "brown", (180, 180), now, max_z=180, model="a1-mini", real=True)
    job = product_job({"sku": "CUBE", "material": "PLA", "color": "brown", "footprint_w": 20, "footprint_d": 20,
                       "est_minutes": 30, "est_grams": 8, "sliced": True, "printer_model": "N1"})
    r = check(job, [PrinterNow(mini, "cloud")])
    assert r.state == "waits" and r.message == ("Waits for bambu-a1-mini: it is in Bambu App mode: switch it back to "
                                                "Farm (LAN) in Settings > Printers")


def test_the_schedule_takes_no_printer_in_bambu_app_mode():
    import importlib

    pytest.importorskip("fastapi")
    import gateway_support  # noqa: F401 - sets the gateway's test environment

    schedule = importlib.import_module("app.schedule")
    base = {"online": True, "calibrating": False, "busy": False, "bed_clear": True, "printer_id": "p"}
    assert schedule.why_not({**base, "op_mode": "cloud"}, set()) == "cloud"
    assert schedule.why_not({**base, "op_mode": "cloud", "online": False}, set()) == "cloud"   # not "offline"
    assert schedule.why_not({**base, "op_mode": "farm"}, set()) == ""


class FakeAdapter:
    def __init__(self):
        self.runs = 0

    async def run(self):
        self.runs += 1
        await asyncio.Event().wait()


def telemetry():
    from printfarm.agents.telemetry.agent import TelemetryAgent

    a = TelemetryAgent.__new__(TelemetryAgent)
    a.cfgs = {"bambu-a1": SimpleNamespace(id="bambu-a1")}
    a.adapters = {"bambu-a1": FakeAdapter()}
    a._runs, a._problem, a.modes, a._tasks = {}, {}, {}, set()
    a.log = SimpleNamespace(info=lambda *x: None, exception=lambda *x: None)
    a.sent, a.after = [], []
    a._make_adapter = lambda cfg: a.adapters.__setitem__(cfg.id, FakeAdapter())

    async def emit(conn, payload, cause=None):
        a.sent.append(payload)

    async def emit_now(payload):
        a.sent.append(payload)

    a.emit, a.emit_now = emit, emit_now
    a.after_commit = lambda fn: a.after.append(fn)
    return a


class Conn:
    def __init__(self):
        self.sql = []

    async def execute(self, sql, params=()):
        self.sql.append((sql, params))


async def test_telemetry_stops_and_restarts_a_printer_on_a_mode_change():
    from printfarm.contracts.messages import PrinterModeChanged

    a = telemetry()
    a._start_adapter("bambu-a1")
    await asyncio.sleep(0)
    conn = Conn()
    ev = PrinterModeChanged(printer_id="bambu-a1", mode="cloud", by="admin")
    await a.mode_changed(SimpleNamespace(id="e1"), ev, conn)
    assert "bambu-a1" not in a._runs and a.modes["bambu-a1"] == "cloud"
    assert a.sent[-1].online is False                                # the farm's view: not reachable, by choice
    assert "telemetry.printer_modes" in conn.sql[0][0]
    # Bambu App mode: connection failures are expected, so no hint is sent
    await a._on_problem("bambu-a1", "connecting", "MqttError('timed out')")
    assert len(a.sent) == 1
    # back to Farm: connects again once the change is committed
    await a.mode_changed(SimpleNamespace(id="e2"), PrinterModeChanged(printer_id="bambu-a1", mode="farm", by="admin"), conn)
    assert a.after and "bambu-a1" not in a._runs
    a.after[0]()
    await asyncio.sleep(0)
    assert "bambu-a1" in a._runs and a.adapters["bambu-a1"].runs == 1
    # replaying the same event changes nothing
    await a.mode_changed(SimpleNamespace(id="e2"), PrinterModeChanged(printer_id="bambu-a1", mode="farm", by="admin"), conn)
    assert len(a.after) == 1
    for t in list(a._runs.values()):
        t.cancel()


async def test_a_farm_printer_that_does_not_connect_gets_a_hint_now_and_then():
    a = telemetry()
    a.modes["bambu-a1"] = "farm"
    for _ in range(3):
        await a._on_problem("bambu-a1", "connecting (TCP, TLS, MQTT login)", "MqttError('timed out')")
    assert len(a.sent) == 1 and a.sent[0].hint == NO_ANSWER        # once, not on every retry
    await a._on_problem("bambu-a1", "connecting (TCP, TLS, MQTT login)", "MqttConnectError()")
    assert len(a.sent) == 2 and a.sent[1].hint == CODE_REFUSED       # a different cause: said at once
