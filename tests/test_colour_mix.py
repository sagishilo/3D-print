"""M5: mixing colours in one print. A prepared plate of single-colour pieces in several filaments (read from its
G-code: the tool in use while each labelled object prints) is a colour mix. An order of pieces in several colours,
allowed to mix, is printed with rounds of it when that is faster than separate prints (a heat-up and a bed-clear per
print), each filament fed from the AMS slot holding its colour; spares go to the shelf only in the product's colour."""

from __future__ import annotations

import pytest
from test_catalog import NS, three_mf

from printfarm.agents.coordinator.saga import ALL_AUTO, Switches, decide, start_created
from printfarm.agents.fleet.policy import QJob, QPrinter, unfit
from printfarm.agents.personalization.catalog import gcode_object_filaments, inspect_3mf, piece_filaments
from printfarm.agents.telemetry.ams import AmsError, ams_mapping
from printfarm.contracts.messages import (
    CreateOrder,
    EnqueueJob,
    JobCompleted,
    JobStarted,
    ModelReady,
    PlateOption,
    RecordQc,
    StockMoved,
)
from printfarm.contracts.orders import OrderLine
from printfarm.plates import PRINT_OVERHEAD_MIN, mix_slots, plan_mix, plan_plates

ONE = {"pieces": 1, "est_minutes": 40.0, "est_grams": 18.0, "filament_count": 1, "artifact_uri": "file:///c/one.3mf",
       "footprint_mm": (20.0, 20.0), "printer_model": "N2S"}
MIX = {"pieces": 4, "est_minutes": 150.0, "est_grams": 80.0, "filament_count": 2, "piece_filaments": [1, 1, 2, 2],
       "artifact_uri": "file:///c/mix.3mf", "footprint_mm": (80.0, 20.0), "printer_model": "N2S"}


# ---------------------------------------------------------------- the plan


def test_a_colour_mix_plate_is_single_colour_pieces_in_several_filaments():
    assert mix_slots(MIX) == {1: 2, 2: 2}
    assert mix_slots(ONE) is None
    assert mix_slots({**MIX, "piece_filaments": [1, 0, 2, 2]}) is None           # a piece in two colours
    assert mix_slots({**MIX, "piece_filaments": []}) is None                     # the file did not say
    assert mix_slots({**MIX, "piece_filaments": [1, 1, 1, 1]}) is None


def test_one_colour_never_prints_on_a_mix_plate():
    assert [(p["pieces"], t) for p, t in plan_plates(4, [ONE, MIX])] == [(1, 1)] * 4


def test_mixing_wins_when_it_is_faster():
    plan = plan_mix({"red": 2, "blue": 2}, [ONE, MIX])
    assert plan["choice"] == "mixed"
    assert (plan["separate"]["prints"], plan["separate"]["minutes"], plan["separate"]["grams"]) == (4, 160.0, 72.0)
    m = plan["mixed"]
    assert (m["prints"], m["rounds"], m["minutes"], m["grams"], m["spares"]) == (1, 1, 150.0, 80.0, 0)
    assert sorted(m["assign"].values()) == ["blue", "red"]


def test_separate_wins_when_mixing_is_slower():
    slow = {**MIX, "est_minutes": 4 * 40 + 3 * PRINT_OVERHEAD_MIN + 1}
    assert plan_mix({"red": 2, "blue": 2}, [ONE, slow])["choice"] == "separate"


def test_uneven_colours_mix_and_print_the_rest_apart():
    m = plan_mix({"red": 3, "blue": 1}, [ONE, MIX])["mixed"]
    assert m["rounds"] == 1 and m["spare_by_colour"] == {"red": 0, "blue": 1}
    assert [(p["pieces"], t) for p, t in m["rest"]["red"]] == [(1, 1)]


def test_only_a_mix_plate_still_prints_several_colours():
    plan = plan_mix({"red": 2, "blue": 2}, [MIX])
    assert plan["separate"] is None and plan["choice"] == "mixed"


# ---------------------------------------------------------------- which piece is which colour


GCODE = """; HEADER_BLOCK_START
; max_z_height: 20.00
; HEADER_BLOCK_END
M620 S0A
    T0
; start printing object, unique label id: 100
G1 X1
; stop printing object, unique label id: 100
; start printing object, unique label id: 101
G1 X2
; stop printing object, unique label id: 101
M620 S1A
    T1
; start printing object, unique label id: 102
G1 X3
; stop printing object, unique label id: 102
; start printing object, unique label id: 103
G1 X4
M620 S0A
T0
G1 X5
; stop printing object, unique label id: 103
M620 S255
T255
T1000
"""


def test_the_gcode_says_which_filament_prints_each_object():
    objs = gcode_object_filaments(GCODE.splitlines())
    assert objs == {"100": {1}, "101": {1}, "102": {2}, "103": {2, 1}}
    assert piece_filaments(["100", "101", "102", "103"], objs) == (1, 1, 2, 0)      # 103 is two-coloured
    assert piece_filaments(["100", "999"], objs) == ()                              # not every piece found


def mix_export() -> bytes:
    ids = (100, 101, 102)
    slice_info = ('<?xml version="1.0" encoding="UTF-8"?><config><plate>'
                  '<metadata key="index" value="1"/><metadata key="printer_model_id" value="N2S"/>'
                  '<metadata key="prediction" value="9000"/><metadata key="weight" value="60"/>'
                  + "".join(f'<object identify_id="{i}" name="Cube" skipped="false"/>' for i in ids)
                  + '<filament id="1" type="PLA" color="#000000" used_g="40"/>'
                  '<filament id="2" type="PLA" color="#FFFFFF" used_g="20"/></plate></config>')
    import json

    objects = [{"name": "Cube", "id": i, "bbox": [10 + 30 * n, 10, 30 + 30 * n, 30]} for n, i in enumerate(ids)]
    return three_mf({
        "3D/3dmodel.model": f"<model {NS}><resources>\n </resources><build/></model>",
        "Metadata/plate_1.gcode": GCODE.replace("103", "999"),
        "Metadata/slice_info.config": slice_info,
        "Metadata/plate_1.json": json.dumps({"bbox_all": [10, 10, 90, 30], "bbox_objects": objects}),
    })


def test_a_two_filament_export_reads_as_a_colour_mix():
    info = inspect_3mf(mix_export())
    assert info.pieces == 3 and len(info.filaments) == 2
    assert info.piece_filaments == (1, 1, 2)
    assert info.as_dict()["piece_filaments"] == [1, 1, 2]


# ---------------------------------------------------------------- the saga


def order(red: int, blue: int, *, mix: bool = True) -> CreateOrder:
    return CreateOrder(order_id="o1", customer_name="Noa", channel="whatsapp", created_by="admin", items=[
        OrderLine(product="catalog", sku="CUBE", quantity=red, color="red", unit_price_agorot=1000, mix=mix),
        OrderLine(product="catalog", sku="CUBE", quantity=blue, color="blue", unit_price_agorot=1000, mix=mix)])


def ready(item: str, mix: dict = MIX) -> ModelReady:
    return ModelReady(order_id="o1", item_id=item, artifact_uri="file:///c/one.3mf", source_uri="file:///c/one.3mf",
                      footprint_mm=(20, 20), est_grams=18, est_minutes=40, sliced=True, printer_model="N2S",
                      color="blue", plates=[PlateOption(**ONE), PlateOption(**mix)])


def scheduled(red: int, blue: int, mix_plate: dict = MIX, **kw):
    d = start_created(order(red, blue, **kw), ALL_AUTO)
    d = decide(d.state, d.context, ready("1", mix_plate), ALL_AUTO)
    return decide(d.state, d.context, ready("2", mix_plate), ALL_AUTO)


def jobs(d) -> list[EnqueueJob]:
    return [m for m in d.outgoing if isinstance(m, EnqueueJob)]


def test_two_colours_print_on_one_mix_plate_each_filament_its_colour():
    d = scheduled(2, 2)
    [j] = jobs(d)
    assert (j.pieces, j.units, j.filament_count, j.artifact_uri) == (4, 4, 2, "file:///c/mix.3mf")
    assert sorted(j.colors) == ["blue", "red"] and j.color == j.colors[0]
    assert {u["job"] for u in d.context["units"].values()} == {j.job_id}
    d = decide(d.state, d.context, JobStarted(job_id=j.job_id, order_id="o1", plate_id="p", printer_id="a1"), ALL_AUTO)
    assert {u["status"] for u in d.context["units"].values()} == {"printing"}


def test_without_mix_each_colour_prints_apart():
    d = scheduled(2, 2, mix=False)
    assert [(j.color, j.pieces, j.colors) for j in jobs(d)] == [("red", 1, [])] * 2 + [("blue", 1, [])] * 2


def test_spares_go_to_the_shelf_only_in_the_products_colour():
    d = scheduled(3, 1, {**MIX, "est_minutes": 100.0})        # a quick mix plate: mixing is faster
    js = jobs(d)
    mixed = next(j for j in js if j.colors)
    assert mixed.units == 3 and len(js) == 2                     # 2 red + 1 blue on the mix plate, 1 red apart
    for j in js:
        d = decide(d.state, d.context, JobCompleted(job_id=j.job_id, order_id="o1", plate_id="p"), Switches())
    assert d.context["spares"] == {"CUBE": 1}                    # the blue spare; blue is the product's colour
    d = decide(d.state, d.context, RecordQc(order_id="o1", passed=True, inspected_by="dana"), Switches())
    [move] = [m for m in d.outgoing if isinstance(m, StockMoved)]
    assert (move.sku, move.delta_on_hand) == ("CUBE", 1)


def test_a_spare_in_another_colour_stays_off_the_shelf():
    d = start_created(CreateOrder(order_id="o1", customer_name="Noa", channel="whatsapp", created_by="admin", items=[
        OrderLine(product="catalog", sku="CUBE", quantity=1, color="red", unit_price_agorot=1000)]), ALL_AUTO)
    three = {**ONE, "pieces": 3, "artifact_uri": "file:///c/three.3mf"}
    d = decide(d.state, d.context, ModelReady(
        order_id="o1", item_id="1", artifact_uri="file:///c/three.3mf", source_uri="x", footprint_mm=(60, 20),
        est_grams=50, est_minutes=100, sliced=True, color="blue", plates=[PlateOption(**three)]), ALL_AUTO)
    [j] = jobs(d)
    d = decide(d.state, d.context, JobCompleted(job_id=j.job_id, order_id="o1", plate_id="p"), Switches())
    assert not d.context.get("spares")


def test_only_catalog_items_mix():
    with pytest.raises(ValueError):
        OrderLine(text="Noa", mix=True)


# ---------------------------------------------------------------- the printer


def test_a_mix_job_needs_every_colour_loaded():
    a1 = QPrinter("a1", "PLA", "black", (256, 256), None, loaded=(("PLA", "red"), ("PLA", "blue")), ams_slots=4)
    job = QJob("j", "o", "PLA", "red", 80, 20, 150, 80, whole_plate=True, filament_count=2, colors=("red", "blue"))
    assert unfit(a1, job) is None
    green = QJob("j", "o", "PLA", "red", 80, 20, 150, 80, whole_plate=True, filament_count=2, colors=("red", "green"))
    assert unfit(a1, green) == "needs PLA green loaded"


TRAYS = [(0, "PLA", "#000000"), (1, "PLA", "#FFFFFF"), (2, "PLA", "#D63A3A"), (3, "PLA", "#1F6FD6")]


def test_each_filament_of_a_mix_plate_is_fed_from_its_colours_slot():
    file = [(1, "PLA", "#000000"), (2, "PLA", "#FFFFFF")]                 # sliced black and white
    assert ams_mapping(file, TRAYS, wants=["red", "blue"]) == [2, 3]
    assert ams_mapping(file, TRAYS, wants=["blue", "red"]) == [3, 2]
    with pytest.raises(AmsError, match="needs PLA green"):
        ams_mapping(file, TRAYS, wants=["red", "green"])
    assert ams_mapping(file, TRAYS) == [0, 1]                             # no colours asked: the file's own
