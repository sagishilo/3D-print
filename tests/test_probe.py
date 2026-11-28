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
