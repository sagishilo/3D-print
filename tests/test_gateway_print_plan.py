"""M4 at the gateway: what the Print dialog shows. The prepared plates of a product, about how many pieces fit on each
printer that can print its files, and how N pieces would be printed (the saga's own plan)."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("jwt")
pytest.importorskip("argon2")
pytest.importorskip("pydantic_settings")

from gateway_support import gateway_client, login  # noqa: E402

PRODUCT = {"sku": "CUBE", "sliced": True, "pieces": 3, "printer_model": "N1", "footprint_w": 80.0, "footprint_d": 20.0,
           "est_minutes": 134.0, "est_grams": 52.35}
PRINTERS = [{"printer_id": "bambu-a1", "vendor": "bambu", "model": "a1", "bed_w": 256.0, "bed_d": 256.0},
            {"printer_id": "bambu-a1-mini", "vendor": "bambu", "model": "a1-mini", "bed_w": 180.0, "bed_d": 180.0}]


def plate(pieces: int, minutes: float, grams: float, piece=(20.0, 20.0)) -> dict:
    return {"pieces": pieces, "printer_model": "N1", "filament_count": 1, "colors": ["#0086D6"], "est_grams": grams,
            "est_minutes": minutes, "max_z_mm": 32.0, "footprint_mm": [80.0, 20.0],
            "piece_mm": list(piece) if piece else None, "file_name": f"cube x{pieces}.gcode.3mf", "created_at": None}


def test_the_plan_the_maximum_and_the_prepared_plates():
    from app.catalog import print_plan

    plan = print_plan(PRODUCT, [plate(1, 50, 17.5), plate(3, 134, 52.35)], PRINTERS, 4, None)
    assert plan["prepared"] == [1, 3] and plan["has_per_plate"] and plan["piece_mm"] == [20.0, 20.0]
    # sliced for the A1 mini (N1): only it is offered; 20 mm pieces: 7 x 7 on its 180 mm bed
    assert plan["printers"] == [{"printer_id": "bambu-a1-mini", "model": "a1-mini", "max": 49}] and plan["max"] == 49
    assert (plan["plan"]["prints"], plan["plan"]["spares"]) == (2, 0)
    assert plan["studio_file"] == "CUBE.gcode.3mf"


def test_a_count_without_its_plate_says_so():
    from app.catalog import print_plan

    plan = print_plan(PRODUCT, [plate(3, 134, 52.35)], PRINTERS, 4, 6)
    assert plan["has_per_plate"] is False and plan["per_plate"] == 6
    assert (plan["plan"]["prints"], plan["plan"]["spares"]) == (2, 2)     # until then: the plates it has


def test_no_piece_size_no_maximum():
    from app.catalog import print_plan

    plan = print_plan(PRODUCT, [plate(3, 134, 52.35, piece=None)], PRINTERS, 1, None)
    assert plan["max"] is None and plan["piece_mm"] is None


def test_the_plan_endpoint(monkeypatch):
    with gateway_client() as c:
        login(c)
        db = c.app.state.db
        db.rows["FROM catalog.products WHERE sku"] = [PRODUCT]
        db.rows["FROM catalog.product_plates"] = [{**plate(3, 134, 52.35), "sku": "CUBE", "file_sha256": "ab" * 32,
                                                   "footprint_w": 80.0, "footprint_d": 20.0, "piece_w": 20.0,
                                                   "piece_d": 20.0}]
        db.rows["FROM fleet.printers"] = PRINTERS
        body = c.get("/api/v1/catalog/products/CUBE/plan?quantity=3").json()
        assert body["plan"]["prints"] == 1 and body["max"] == 49
        assert "file_uri" not in str(body)
        assert c.get("/api/v1/catalog/products/CUBE/plan?quantity=0").status_code == 422


def test_colours_compare_mixing_with_separate_prints():
    from app.catalog import parse_colours, print_plan

    mix = {**plate(4, 150, 80), "filament_count": 2, "piece_filaments": [1, 1, 2, 2]}
    plan = print_plan(PRODUCT, [plate(1, 40, 18), mix], PRINTERS, 4, None, {"red": 2, "blue": 2})
    assert plan["prepared"] == [1]                                   # the mix plate is not a one-colour choice
    m = plan["mix"]
    assert m["choice"] == "mixed" and m["plates"] == [2]
    assert m["separate"] == {"prints": 4, "minutes": 160.0, "grams": 72.0, "spares": 0}
    assert (m["mixed"]["prints"], m["mixed"]["minutes"], m["mixed"]["grams"]) == (1, 150.0, 80.0)
    assert sorted(m["mixed"]["colours"].values()) == ["blue", "red"]
    assert print_plan(PRODUCT, [plate(1, 40, 18)], PRINTERS, 2, None, {"red": 2})["mix"] is None
    assert parse_colours("red:2,blue:1,red:1") == {"red": 3, "blue": 1}
    for bad in ("red", "Red:2", "red:2;blue:1", "red:60"):
        with pytest.raises(Exception):  # noqa: B017 - HTTPException 422
            parse_colours(bad)
