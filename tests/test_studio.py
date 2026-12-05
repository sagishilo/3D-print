"""Bambu Studio presets and exports (printfarm/studio.py): presets resolve through their parents like Bambu Studio's,
only this farm's printers are kept, user presets win over system ones, SKUs come from file names, and a sliced file
says which presets it was made with."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

from printfarm import studio


def write(root: Path, rel: str, data: dict) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data), encoding="utf-8")


def bambu_tree(tmp_path: Path) -> tuple[Path, Path]:
    system, user = tmp_path / "system", tmp_path / "user"
    write(system, "BBL/machine/fdm_bbl_3dp_001_common.json", {"name": "fdm_bbl_3dp_001_common", "instantiation": "false",
                                                              "nozzle_diameter": ["0.4"]})
    write(system, "BBL/machine/Bambu Lab A1 mini 0.4 nozzle.json", {
        "name": "Bambu Lab A1 mini 0.4 nozzle", "inherits": "fdm_bbl_3dp_001_common", "instantiation": "true",
        "setting_id": "GM020", "printer_model": "Bambu Lab A1 mini", "printable_area": ["0x0", "180x0", "180x180", "0x180"],
        "printable_height": "180"})
    write(system, "BBL/machine/Bambu Lab X1 Carbon 0.4 nozzle.json", {
        "name": "Bambu Lab X1 Carbon 0.4 nozzle", "instantiation": "true", "setting_id": "GM001",
        "printer_model": "Bambu Lab X1 Carbon"})
    write(system, "BBL/filament/fdm_filament_common.json", {"name": "fdm_filament_common", "instantiation": "false",
                                                            "filament_type": ["PLA"], "filament_vendor": ["Generic"],
                                                            "filament_cost": ["0"], "nozzle_temperature": ["200"]})
    write(system, "BBL/filament/fdm_filament_pla.json", {"name": "fdm_filament_pla", "inherits": "fdm_filament_common",
                                                         "instantiation": "false", "filament_cost": ["20"],
                                                         "filament_density": ["1.24"], "nozzle_temperature": ["220"]})
    write(system, "BBL/filament/Bambu PLA Basic @base.json", {"name": "Bambu PLA Basic @base", "inherits": "fdm_filament_pla",
                                                              "instantiation": "false", "filament_vendor": ["Bambu Lab"],
                                                              "filament_cost": ["15.99"], "filament_density": ["1.26"]})
    write(system, "BBL/filament/Bambu PLA Basic @BBL A1M.json", {
        "name": "Bambu PLA Basic @BBL A1M", "inherits": "Bambu PLA Basic @base", "instantiation": "true",
        "setting_id": "GFSA00_02", "compatible_printers": ["Bambu Lab A1 mini 0.4 nozzle"]})
    write(system, "BBL/filament/Bambu PLA Basic @BBL X1C.json", {
        "name": "Bambu PLA Basic @BBL X1C", "inherits": "Bambu PLA Basic @base", "instantiation": "true",
        "setting_id": "GFSA00", "compatible_printers": ["Bambu Lab X1 Carbon 0.4 nozzle"]})
    write(user, "1541343113/filament/base/My brown PLA @BBL A1M.json", {
        "name": "My brown PLA @BBL A1M", "inherits": "Bambu PLA Basic @BBL A1M", "instantiation": "true",
        "default_filament_colour": ["#7C4B00"], "filament_cost": ["89"]})
    write(user, "1541343113/filament/base/broken.json", {"name": "Broken", "instantiation": "true"})
    (user / "1541343113/filament/base/garbage.json").write_text("{not json", encoding="utf-8")
    return system, user


def test_presets_resolve_through_their_parents_and_keep_this_farms_printers(tmp_path):
    system, user = bambu_tree(tmp_path)
    presets = studio.merge(studio.load_presets(system), studio.load_presets(user))
    printers = studio.printer_profiles(presets)
    assert printers == [{"name": "Bambu Lab A1 mini 0.4 nozzle", "model": "a1-mini", "printer_model": "Bambu Lab A1 mini",
                         "nozzle_mm": 0.4, "bed_mm": [180.0, 180.0], "max_z_mm": 180.0, "user": False}]
    fil = {f["name"]: f for f in studio.filament_profiles(presets)}
    assert set(fil) == {"Bambu PLA Basic @BBL A1M", "My brown PLA @BBL A1M"}        # not the X1C one, not Broken
    basic = fil["Bambu PLA Basic @BBL A1M"]
    assert (basic["type"], basic["vendor"], basic["cost_per_kg"], basic["density"], basic["nozzle_temp"]) == \
        ("PLA", "Bambu Lab", 15.99, 1.26, 220.0)
    mine = fil["My brown PLA @BBL A1M"]
    assert mine["user"] and mine["colour"] == "#7C4B00" and mine["cost_per_kg"] == 89.0 and mine["models"] == ["a1-mini"]


def test_a_loop_or_a_missing_parent_does_not_hang():
    presets = {"a": {"name": "a", "inherits": "b", "x": 1}, "b": {"name": "b", "inherits": "a", "y": 2},
               "c": {"name": "c", "inherits": "gone", "z": 3}}
    assert studio.resolve("a", presets)["x"] == 1 and studio.resolve("c", presets)["z"] == 3
    assert studio.load_presets(Path("/does/not/exist")) == {"machine": {}, "filament": {}, "process": {}}


def test_skus_come_from_file_names():
    assert studio.sku_from_name("Cube 20mm.gcode.3mf") == "CUBE-20MM"
    assert studio.sku_from_name("porta occhiali_macchina.3mf") == "PORTA-OCCHIALI-MACCHINA"
    assert studio.sku_from_name("מחזיק.3mf") == "STUDIO-FILE"
    assert len(studio.sku_from_name("x" * 80 + ".3mf")) == 32


def test_a_sliced_file_says_which_presets_made_it():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Metadata/project_settings.config", json.dumps({
            "printer_settings_id": "Bambu Lab A1 mini 0.4 nozzle", "print_settings_id": "0.20mm Standard @BBL A1M",
            "filament_settings_id": ["Bambu PLA Basic @BBL A1M"]}))
    assert studio.slice_settings(buf.getvalue()) == {"printer": "Bambu Lab A1 mini 0.4 nozzle",
                                                     "process": "0.20mm Standard @BBL A1M",
                                                     "filaments": ["Bambu PLA Basic @BBL A1M"]}
    assert studio.slice_settings(b"no zip") == {}
