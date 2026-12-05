"""printfarm probe: what it prints from a report (the live checks run against the simulator in the E2E stack)."""

from __future__ import annotations

from test_filament_sync import A1_REPORT, MINI_REPORT

from printfarm.probe import summarize


def test_the_summary_says_what_the_farm_will_see():
    lines = summarize({**A1_REPORT, "gcode_state": "IDLE", "nozzle_temper": 24, "bed_temper": 23, "wifi_signal": "-52dBm"},
                      "01.04.00.00")
    assert lines[0].startswith("  firmware 01.04.00.00 · state IDLE · nozzle 24°C · bed 23°C")
    assert "  AMS slot 1: PLA black (#000000FF)" in lines and "  AMS slot 4: PETG red (#C12E1FFF)" in lines
    assert summarize(MINI_REPORT, None)[-1] == "  external spool: PLA green (#00AE42FF)"
    assert "did not say" in summarize({"gcode_state": "IDLE"}, None)[-1]
    assert summarize({"ams": {"ams": []}}, None)[-1] == "  filament: nothing loaded"


def test_the_command_is_there():
    import pytest

    from printfarm import cli

    with pytest.raises(SystemExit) as e:
        cli.main(["probe", "--help"])
    assert e.value.code == 0


def test_each_stuck_step_says_what_to_check():
    from printfarm.probe import no_report_hint

    assert "did not accept the MQTT connection" in no_report_hint("S1", "connecting (TCP, TLS, MQTT login)", 25)
    assert "refused the report topic" in no_report_hint("S1", "subscribing to the printer's reports", 25)
    sent_nothing = no_report_hint("S1", "reading reports", 25)
    assert "sent nothing" in sent_nothing and "S1" in sent_nothing
    assert "access code" in no_report_hint("S1", "", 25)


async def test_requests_go_out_with_qos_0():
    """The Bambu broker sends no PUBACK: a QoS 1 publish waited, timed out and dropped every session."""
    from types import SimpleNamespace

    from printfarm.agents.telemetry.adapters import BambuMqttAdapter

    sent = []

    class Client:
        async def publish(self, topic, payload, qos=0, **kw):
            sent.append((topic, qos))

    async def nop(*_a):
        return None

    cfg = SimpleNamespace(id="bambu-a1", serial="03919D521701988")
    a = BambuMqttAdapter.__new__(BambuMqttAdapter)
    a.cfg, a._client, a._replies = cfg, Client(), {}
    import itertools

    a._seq = itertools.count(1)
    await a._request({"pushing": {"command": "pushall"}})
    assert sent == [("device/03919D521701988/request", 0)]
