"""Filament from the printer (printfarm/filament.py): what a Bambu report says is loaded, named with the farm's colour
names; the telemetry agent sends it only when it changes (filament_from_printer printers only); the A1 mini's
external spool reaches the Hardware panel."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from printfarm.agents.telemetry.adapters import bambu_hardware
from printfarm.filament import color_name, is_transparent, named, snapshot

A1_REPORT = {"ams": {"ams": [{"id": "0", "humidity": "4", "temp": "24.1", "tray": [
    {"id": "0", "tray_type": "PLA", "tray_color": "000000FF", "remain": 80},
    {"id": "1", "tray_type": "PLA", "tray_color": "FFFFFFFF", "remain": 35},
    {"id": "2"},                                                              # empty slot
    {"id": "3", "tray_type": "petg", "tray_color": "C12E1FFF", "remain": -1},
]}]}, "vt_tray": {"id": "254", "tray_type": "", "tray_color": "00000000"}}
MINI_REPORT = {"vt_tray": {"id": "254", "tray_type": "PLA", "tray_color": "00AE42FF", "remain": 60}}


# Bambu Lab PLA Basic colours as the AMS reports them, and a few edge cases.
@pytest.mark.parametrize(("hex_", "name"), [
    ("#000000FF", "black"), ("#161616", "black"), ("#FFFFFFFF", "white"), ("#F7F3F0", "white"), ("#C12E1F", "red"),
    ("#8B0000", "red"), ("#00AE42FF", "green"), ("#0A2989", "blue"), ("#0086D6", "blue"), ("#F4EE2A", "yellow"),
    ("#FF6A13", "orange"), ("#9D432C", "brown"), ("#E4BD68", "gold"), ("#8E9089", "grey"), ("#545454", "grey"),
    ("#5E43B7", "purple"), ("#F55A74", "pink"), ("#3F8E8E", "cyan"), ("#00000000", "clear"), ("", ""), ("zz", ""),
])
def test_reported_colours_get_the_farms_names(hex_, name):
    assert color_name(hex_) == name


def test_transparent_is_alpha_00():
    assert is_transparent("#FFFFFF00") and not is_transparent("#FFFFFF") and not is_transparent("#FFFFFFFF")


def test_a_snapshot_lists_the_loaded_slots_and_the_external_spool():
    slots, ext = snapshot(A1_REPORT)
    assert slots == ((0, "PLA", "#000000FF"), (1, "PLA", "#FFFFFFFF"), (3, "PETG", "#C12E1FFF"))
    assert ext is None                                               # vt_tray without a type: nothing on it
    assert named(slots) == [["PLA", "black"], ["PLA", "white"], ["PETG", "red"]]
    assert snapshot(MINI_REPORT) == ((), (254, "PLA", "#00AE42FF"))
    assert snapshot({"mc_percent": 40}) is None                      # a partial report: not an empty AMS


def test_the_external_spool_reaches_the_hardware_panel():
    hw = bambu_hardware(MINI_REPORT, "01.04.00.00")
    assert hw.external is not None and (hw.external.material, hw.external.color, hw.external.remaining_pct) == \
        ("PLA", "#00AE42", 60)
    assert bambu_hardware(A1_REPORT, None).external is None


def telemetry(filament_from_printer: bool = True):
    from printfarm.agents.telemetry.agent import TelemetryAgent

    a = TelemetryAgent.__new__(TelemetryAgent)
    a.cfgs = {"a1": SimpleNamespace(filament_from_printer=filament_from_printer)}
    a.adapters = {"a1": SimpleNamespace(raw={})}
    a._filament = {}
    a.log = SimpleNamespace(info=lambda *x: None)
    a.sent = []

    async def emit_now(payload):
        a.sent.append(payload)

    a.emit_now = emit_now
    return a


def test_telemetry_sends_the_filament_only_when_it_changes():
    a = telemetry()
    raw = a.adapters["a1"].raw
    asyncio.run(a._filament_changed("a1"))                           # nothing reported yet
    raw.update(A1_REPORT)
    asyncio.run(a._filament_changed("a1"))
    asyncio.run(a._filament_changed("a1"))                           # the same again: not sent twice
    assert len(a.sent) == 1 and [s.material for s in a.sent[0].slots] == ["PLA", "PLA", "PETG"]
    raw["ams"]["ams"][0]["tray"][1] = {"id": "1", "tray_type": "PLA", "tray_color": "0A2989FF"}   # white -> blue
    asyncio.run(a._filament_changed("a1"))
    assert len(a.sent) == 2 and a.sent[1].slots[1].color == "#0A2989FF"
    off = telemetry(False)
    off.adapters["a1"].raw.update(A1_REPORT)
    asyncio.run(off._filament_changed("a1"))
    assert off.sent == []                                            # simulators and fleet.toml-only printers


def test_the_dashboard_offers_every_colour_a_printer_can_report():
    """A job only goes to a printer loaded with its colour: a reported colour the dashboard cannot pick (brown on the
    A1 mini, 2026-12-05) would leave that printer without work."""
    import re
    from pathlib import Path

    from printfarm.filament import NAMES

    ts = (Path(__file__).resolve().parents[1] / "web/src/lib/colors.ts").read_text(encoding="utf-8")
    start = ts.index("FILAMENT_COLORS")
    listed = re.findall(r"'([a-z]+)'", ts[start:ts.index("] as const", start)])
    assert tuple(listed) == NAMES
