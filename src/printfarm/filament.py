"""What filament a printer has loaded, as the printer itself reports it (pure, tests/test_filament_sync.py).

Bambu printers report every AMS slot (``ams.ams[].tray[]``) and the external spool (``vt_tray``, the A1 mini's only
spool) with a material and an "RRGGBBAA" colour. The telemetry agent turns a report into a snapshot and sends it when
it changes; the fleet agent names each colour with the farm's colour names ("black", "white"...: the names jobs and
spools use) and keeps fleet.printers.loaded / material / color up to date, so nobody edits fleet.toml at a spool swap.
"""

from __future__ import annotations

import colorsys
from collections.abc import Iterable

# The farm's colour names (the dashboard's colour list and fleet.toml use these). A reported colour is named by hue,
# saturation and lightness, which matches how people name filament far better than RGB distance does.
NAMES = ("black", "white", "grey", "red", "orange", "brown", "yellow", "gold", "green", "cyan", "blue", "purple",
         "pink", "clear")


def _rgb(hex_: str) -> tuple[int, int, int] | None:
    h = (hex_ or "").lstrip("#")
    if len(h) < 6:
        return None
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return None


def is_transparent(hex_: str) -> bool:
    """Bambu reports transparent filament with alpha 00 ("#RRGGBB00")."""
    h = (hex_ or "").lstrip("#")
    return len(h) == 8 and h[6:8] == "00"


def color_name(hex_: str) -> str:
    """The farm's name for a reported colour ("#RRGGBB[AA]"): black, white, grey, red, orange... ; "clear" for
    transparent filament; "" for no colour."""
    if is_transparent(hex_):
        return "clear"
    rgb = _rgb(hex_)
    if rgb is None:
        return ""
    h, light, sat = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    hue = h * 360
    if light < 0.13:
        return "black"
    if light > 0.9 or (light > 0.8 and sat < 0.3):
        return "white"
    if sat < 0.15 or (sat < 0.25 and 0.25 < light < 0.75 and not 15 <= hue < 60):
        return "grey"
    if hue < 8 or hue >= 330:
        return "pink" if light > 0.6 else "red"
    if hue < 45:
        if light < 0.45:
            return "brown"
        return "gold" if hue >= 35 and sat < 0.8 else "orange"
    if hue < 60 and sat < 0.8 and light < 0.7:
        return "gold"
    if hue < 70:
        return "yellow"
    if hue < 165:
        return "green"
    if hue < 200:
        return "cyan"
    if hue < 250:
        return "blue"
    if hue < 290 or light < 0.5:
        return "purple"
    return "pink"


Slot = tuple[int, str, str]          # (slot index: unit * 4 + slot, material, "#RRGGBB[AA]")


def snapshot(raw: dict) -> tuple[tuple[Slot, ...], Slot | None] | None:
    """(loaded AMS slots, external spool) from a Bambu report; None when the report says nothing about filament
    (a partial report must not look like an empty AMS)."""
    if "ams" not in raw and "vt_tray" not in raw:
        return None
    slots: list[Slot] = []
    for unit in (raw.get("ams") or {}).get("ams") or []:
        try:
            u = int(unit.get("id") or 0)
        except (TypeError, ValueError):
            continue
        for t in unit.get("tray") or []:
            kind = str(t.get("tray_type") or "").strip().upper()
            if not kind:
                continue                                  # an empty slot
            try:
                slot = u * 4 + int(t.get("id") or 0)
            except (TypeError, ValueError):
                continue
            slots.append((slot, kind, "#" + str(t.get("tray_color") or "")[:8]))
    ext = None
    vt = raw.get("vt_tray")
    if isinstance(vt, dict) and str(vt.get("tray_type") or "").strip():
        ext = (254, str(vt["tray_type"]).strip().upper(), "#" + str(vt.get("tray_color") or "")[:8])
    return tuple(sorted(slots)), ext


def named(slots: Iterable[Slot]) -> list[list[str]]:
    """[[material, colour name], ...] in slot order: the shape of fleet.printers.loaded."""
    return [[m, color_name(c)] for _, m, c in sorted(slots)]
