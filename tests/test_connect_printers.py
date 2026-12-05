"""scripts/connect_printers.py: the guided connection of the A1 and A1 mini. The files it writes load as a valid fleet
(the printers filled in, pinned, filament from the printer), keep every other line of cameras.env and .env, and the
access code goes only to cameras.env."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from printfarm.config import FleetCfg

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("connect_printers", ROOT / "scripts/connect_printers.py")
cp = importlib.util.module_from_spec(_spec)
sys.modules["connect_printers"] = cp        # its dataclasses look the module up
_spec.loader.exec_module(cp)

FP1 = ":".join(["A1"] * 32)
FP2 = ":".join(["B2"] * 32)
FP3 = ":".join(["C3"] * 32)


def found():
    a1 = cp.Found(cp.PRINTERS[0], "192.168.1.41", "03919A1B2C3D4E5", "Ab345678", FP1, FP1, FP2)
    mini = cp.Found(cp.PRINTERS[1], "192.168.1.42", "0309DA1B2C3D4E6", "Zz345678", FP3, FP2, "")
    return [a1, mini]


def test_inputs_are_checked():
    assert cp.check_ip(" 192.168.1.41 ") == "192.168.1.41"
    for bad, msg in (("8.8.8.8", "home-network"), ("192.168.1", "IPv4"), ("printer.local", "IPv4")):
        with pytest.raises(ValueError, match=msg):
            cp.check_ip(bad)
    assert cp.check_serial("03919a1b2c3d4e5") == "03919A1B2C3D4E5"
    with pytest.raises(ValueError):
        cp.check_serial("03-919")
    assert cp.check_code(" 12ab34CD ") == "12ab34CD"
    with pytest.raises(ValueError, match="8 characters"):
        cp.check_code("1234")


def test_the_fleet_file_loads_with_both_printers_pinned(tmp_path):
    text = cp.render_fleet((ROOT / "config/fleet.toml").read_text(encoding="utf-8"), found())
    assert "Ab345678" not in text and "Zz345678" not in text            # never an access code
    path = tmp_path / "fleet.local.toml"
    path.write_text(text, encoding="utf-8")
    fleet = FleetCfg.load(path)
    p = {x.id: x for x in fleet.printers}
    a1, mini = p["bambu-a1"], p["bambu-a1-mini"]
    assert (a1.host, a1.serial, a1.model, a1.ams_slots) == ("192.168.1.41", "03919A1B2C3D4E5", "a1", 4)
    assert a1.tls_fingerprint == FP1 and a1.ftp_tls_fingerprint == "" and a1.filament_from_printer
    assert a1.access_code_env == "BAMBU_CODE_BAMBU_A1" and a1.initial_print_hours == 1116
    assert (mini.host, mini.model, mini.tls_fingerprint, mini.ftp_tls_fingerprint) == ("192.168.1.42", "a1-mini", FP3, FP2)
    assert mini.filament_from_printer and mini.material == "PLA"
    template = FleetCfg.load(ROOT / "config/fleet.toml")
    assert len(fleet.printers) == len(template.printers) + 2 and len(fleet.materials) == len(template.materials)


def test_cameras_env_and_env_keep_their_other_lines():
    existing = "# my notes\nBAMBU_CODE_X1C_02=keepme\n# BAMBU_CAMS=bambu-a1=<A1 LAN IP>,bambu-a1-mini=<A1 mini LAN IP>\n"
    updates = cp.camera_env(found(), "BAMBU_CAMS=old-p1=10.0.0.9\n")
    assert updates == {"BAMBU_CODE_BAMBU_A1": "Ab345678", "BAMBU_FP_BAMBU_A1": FP2, "BAMBU_CODE_BAMBU_A1_MINI": "Zz345678",
                       "BAMBU_CAMS": "old-p1=10.0.0.9,bambu-a1=192.168.1.41,bambu-a1-mini=192.168.1.42"}
    merged = cp.merge_env(existing, updates)
    assert "# my notes" in merged and "BAMBU_CODE_X1C_02=keepme" in merged
    assert "BAMBU_CAMS=old-p1=10.0.0.9,bambu-a1=192.168.1.41,bambu-a1-mini=192.168.1.42" in merged.splitlines()
    assert merged.count("BAMBU_CAMS=") == 1                              # the commented template line was replaced
    env = cp.merge_env("ADMIN_USERNAME=admin\nJWT_SECRET=s3cret\nFLEET_FILE=fleet.toml\n", {"FLEET_FILE": "fleet.local.toml"})
    assert env == "ADMIN_USERNAME=admin\nJWT_SECRET=s3cret\nFLEET_FILE=fleet.local.toml\n"


def test_the_camera_streams_are_switched_on():
    g = (ROOT / "infra/go2rtc/go2rtc.yaml").read_text(encoding="utf-8")
    out = cp.enable_streams(g, ["bambu-a1", "bambu-a1-mini"])
    assert "\n  bambu-a1: http://bambu-cam:8090/bambu-a1.mjpeg" in out
    assert "\n  bambu-a1-mini: http://bambu-cam:8090/bambu-a1-mini.mjpeg" in out
    assert out.count("\n") == g.count("\n")


def test_a_run_writes_the_files_and_the_code_only_to_cameras_env(tmp_path, monkeypatch):
    for rel in ("config/fleet.toml", "cameras.env.example", "infra/go2rtc/go2rtc.yaml"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text((ROOT / rel).read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / ".env").write_text("JWT_SECRET=x\nFLEET_FILE=fleet.toml\n", encoding="utf-8")
    monkeypatch.setattr(cp, "ROOT", tmp_path)
    answers = iter(["192.168.1.41", "03919A1B2C3D4E5", "", ""])             # A1, then skip the mini
    monkeypatch.setattr("builtins.input", lambda _p: next(answers))
    monkeypatch.setattr(cp.getpass, "getpass", lambda _p: "Ab345678")
    monkeypatch.setattr(cp, "peer_fp", lambda host, port: {8883: FP1, 990: FP1, 6000: FP2}[port])
    assert cp.main([]) == 0
    fleet = FleetCfg.load(tmp_path / "config/fleet.local.toml")
    assert [p.id for p in fleet.printers if p.vendor == "bambu" and not p.simulated][-1] == "bambu-a1"
    assert "Ab345678" in (tmp_path / "cameras.env").read_text(encoding="utf-8")
    for rel in ("config/fleet.local.toml", ".env", "infra/go2rtc/go2rtc.yaml"):
        assert "Ab345678" not in (tmp_path / rel).read_text(encoding="utf-8"), rel
    assert "FLEET_FILE=fleet.local.toml" in (tmp_path / ".env").read_text(encoding="utf-8")
    assert not list(tmp_path.rglob("*.tmp"))


def test_a_skipped_printer_keeps_its_entry_and_edits_stay(tmp_path):
    """2026-12-05: re-running the script for the A1 mini only (Enter on the A1) dropped the A1 from the fleet file."""
    template = (ROOT / "config/fleet.toml").read_text(encoding="utf-8")
    a1, mini = found()
    first = cp.render_fleet(template, [a1, mini]) + '\n[[materials]]\nmaterial = "PLA"\ncolor = "brown"\n' \
        'grams_per_spool = 1000\ncost_per_spool_agorot = 8500\nlead_time_days = 3\nsafety_stock_days = 7\n' \
        'baseline_daily_grams = 50\nauto_approve_limit_agorot = 0\n'
    moved = cp.Found(cp.PRINTERS[1], "192.168.1.52", mini.serial, mini.code, mini.mqtt_fp, mini.ftp_fp, "")
    again = cp.render_fleet(template, [moved], first)
    assert again.count(cp.HEADER) == 1
    path = tmp_path / "fleet.local.toml"
    path.write_text(again, encoding="utf-8")
    p = {x.id: x for x in FleetCfg.load(path).printers}
    assert p["bambu-a1"].host == "192.168.1.41" and p["bambu-a1"].tls_fingerprint == FP1      # kept
    assert p["bambu-a1-mini"].host == "192.168.1.52"                                          # updated
    assert any(m.color == "brown" for m in FleetCfg.load(path).materials)                      # your edit stays
