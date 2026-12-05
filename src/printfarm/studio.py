"""Bambu Studio on this PC (pure, tests/test_studio.py): its presets, and the sliced files it exports.

The personalization agent sees two read-only mounts (docker-compose.yml, README "Bambu Studio"):
  /app/bambu-studio/system, /app/bambu-studio/user   Bambu Studio's preset folders (%APPDATA%\\BambuStudio\\system and
      \\user). Never the whole folder: BambuStudio.conf holds the printers' LAN access codes.
  /app/imports/sliced   where you save "Export plate sliced file"; each sliced file there becomes a catalog draft, or
      updates the product of the same SKU.

Presets are JSON files that inherit from each other ("inherits": a parent name in the same kind's folder); only the
visible ones ("instantiation": "true") are presets a person picks. A filament preset says type, vendor, cost per kg,
density and temperature, but not the colour: Bambu Studio keeps colours in each project and in the AMS, which the
farm reads from the sliced file and from the printers.
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from collections.abc import Iterable
from pathlib import Path

KINDS = ("machine", "filament", "process")
# The printers of this farm, as Bambu Studio names their models (machine presets' printer_model).
FARM_MODELS = {"Bambu Lab A1": "a1", "Bambu Lab A1 mini": "a1-mini"}
MAX_PRESET_BYTES = 512 * 1024


def load_presets(root: Path) -> dict[str, dict[str, dict]]:
    """kind -> preset name -> its JSON, from every ``<root>/**/<kind>/**/*.json`` (system: BBL/filament/...,
    user: <user id>/filament/...). Unreadable or oversized files are skipped."""
    out: dict[str, dict[str, dict]] = {k: {} for k in KINDS}
    if not root.is_dir():
        return out
    for path in root.rglob("*.json"):
        kind = next((k for k in KINDS if k in path.relative_to(root).parts[:-1]), None)
        if kind is None or path.stat().st_size > MAX_PRESET_BYTES:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            out[kind][str(data.get("name") or path.stem)] = data
    return out


def merge(*sets: dict[str, dict[str, dict]]) -> dict[str, dict[str, dict]]:
    """Later sets win (user presets over system presets of the same name)."""
    out: dict[str, dict[str, dict]] = {k: {} for k in KINDS}
    for s in sets:
        for k in KINDS:
            out[k].update(s.get(k, {}))
    return out


def resolve(name: str, presets: dict[str, dict]) -> dict:
    """A preset with everything it inherits (the child's values win). Stops at a loop or a missing parent."""
    chain, seen = [], set()
    while name and name not in seen and name in presets:
        seen.add(name)
        chain.append(presets[name])
        name = str(presets[name].get("inherits") or "")
    out: dict = {}
    for p in reversed(chain):
        out.update(p)
    return out


def _first(v) -> str:
    if isinstance(v, list):
        v = v[0] if v else ""
    return str(v or "").strip()


def _num(v) -> float | None:
    try:
        return float(_first(v))
    except ValueError:
        return None


def _visible(p: dict) -> bool:
    return str(p.get("instantiation", "")).lower() == "true"


def printer_profiles(presets: dict[str, dict[str, dict]]) -> list[dict]:
    """The visible printer presets of this farm's models (A1, A1 mini): bed, height, nozzle."""
    out = []
    for name, raw in sorted(presets["machine"].items()):
        if not _visible(raw):
            continue
        p = resolve(name, presets["machine"])
        model = _first(p.get("printer_model"))
        if model not in FARM_MODELS:
            continue
        xs, ys = [], []
        for pt in p.get("printable_area") or []:
            m = re.match(r"^\s*(-?[\d.]+)x(-?[\d.]+)\s*$", str(pt))
            if m:
                xs.append(float(m.group(1)))
                ys.append(float(m.group(2)))
        out.append({"name": name, "model": FARM_MODELS[model], "printer_model": model,
                    "nozzle_mm": _num(p.get("nozzle_diameter")),
                    "bed_mm": [max(xs) - min(xs), max(ys) - min(ys)] if xs else None,
                    "max_z_mm": _num(p.get("printable_height")), "user": "setting_id" not in raw})
    return out


def _for_farm(name: str, p: dict) -> list[str]:
    """Which of this farm's models a filament preset is for: by its compatible printers, else by its name's suffix."""
    found = set()
    for c in p.get("compatible_printers") or []:
        for model, key in FARM_MODELS.items():
            if str(c).startswith(model + " ") and (key != "a1" or not str(c).startswith("Bambu Lab A1 mini")):
                found.add(key)
    if not found:
        if name.endswith("@BBL A1M") or " A1M " in name:
            found.add("a1-mini")
        elif re.search(r"@BBL A1(\s|$)", name):
            found.add("a1")
    return sorted(found)


def filament_profiles(presets: dict[str, dict[str, dict]]) -> list[dict]:
    """The visible filament presets for this farm's printers: type, vendor, cost per kg, density, temperature, and the
    colour where a (user) preset sets one."""
    out = []
    for name, raw in sorted(presets["filament"].items()):
        if not _visible(raw):
            continue
        p = resolve(name, presets["filament"])
        models = _for_farm(name, p)
        if not models:
            continue
        colour = _first(p.get("default_filament_colour") or p.get("filament_colour"))
        out.append({"name": name, "models": models, "type": _first(p.get("filament_type")) or "?",
                    "vendor": _first(p.get("filament_vendor")), "cost_per_kg": _num(p.get("filament_cost")),
                    "density": _num(p.get("filament_density")), "nozzle_temp": _num(p.get("nozzle_temperature")),
                    "colour": colour if re.fullmatch(r"#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?", colour) else "",
                    "user": "setting_id" not in raw})
    return out


def slice_settings(data: bytes) -> dict:
    """Which presets a sliced file was made with (Metadata/project_settings.config): printer, process, filaments."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info = z.getinfo("Metadata/project_settings.config")
            if info.file_size > 4 * 1024 * 1024:
                return {}
            cfg = json.loads(z.read(info))
    except (zipfile.BadZipFile, KeyError, ValueError):
        return {}
    fil = cfg.get("filament_settings_id")
    return {"printer": _first(cfg.get("printer_settings_id")), "process": _first(cfg.get("print_settings_id")),
            "filaments": [str(f) for f in fil] if isinstance(fil, list) else ([str(fil)] if fil else [])}


def sku_from_name(file_name: str) -> str:
    """'Cube 20mm.gcode.3mf' -> 'CUBE-20MM' (the catalog's SKU rule: A-Z, 0-9 and dashes, at most 32). A copy Windows
    numbered when saving again ('Cube 20mm (2).gcode.3mf') is the same product: another plate of it."""
    stem = re.sub(r"(\.gcode)?\.3mf$", "", Path(file_name).name, flags=re.I)
    stem = re.sub(r"\s*\(\d{1,3}\)$", "", stem)
    sku = re.sub(r"[^A-Z0-9]+", "-", stem.upper()).strip("-")[:32].strip("-")
    if len(sku) < 2:
        sku = f"STUDIO-{sku or 'FILE'}"
    return sku if sku[0].isalnum() else f"S{sku}"[:32]


def sliced_files(folder: Path) -> Iterable[Path]:
    """The .3mf files directly in the watched folder (not in subfolders), oldest first."""
    if not folder.is_dir():
        return []
    return sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".3mf"),
                  key=lambda p: p.stat().st_mtime)
