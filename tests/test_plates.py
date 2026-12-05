"""M4: pieces per print. A sliced plate that makes several pieces covers several order units: the fewest prints first,
then the fewest spare pieces, and the spares go to the shelf when the order passes QC. A failed plate re-queues all
its units. The Print dialog shows the same plan and about how many pieces fit on each printer's bed."""

from __future__ import annotations

import pytest

from printfarm.agents.coordinator.saga import ALL_AUTO, State, Switches, decide, start_created
from printfarm.contracts.messages import (
    CreateOrder,
    EnqueueJob,
    JobCompleted,
    JobFailed,
    JobStarted,
    ModelReady,
    PlateOption,
    RecordQc,
    StockMoved,
)
from printfarm.contracts.orders import OrderLine
from printfarm.plates import max_per_plate, plan_plates, plan_summary


def plate(pieces: int, minutes: float = 30.0, grams: float = 10.0, model: str | None = "N1") -> dict:
    return {"pieces": pieces, "artifact_uri": f"file:///c/CUBE-{pieces}.3mf", "footprint_mm": (60.0, 20.0),
            "est_grams": grams * pieces, "est_minutes": minutes * pieces ** 0.8, "printer_model": model,
            "filament_count": 1, "max_z_mm": 20.0, "colors": []}


def shape(plan) -> list[tuple[int, int]]:
    return [(p["pieces"], take) for p, take in plan]


@pytest.mark.parametrize("n, options, per_plate, expected", [
    (3, [3], None, [(3, 3)]),                       # exact fill
    (4, [3], None, [(3, 3), (3, 1)]),               # a partial plate: 2 spares
    (4, [1, 3], None, [(3, 3), (1, 1)]),            # 2 prints either way: no spare wins
    (6, [1, 3, 6], None, [(6, 6)]),                 # one print
    (5, [6, 1], None, [(6, 5)]),                    # 1 print with a spare beats 5 prints
    (6, [1, 3, 6], 3, [(3, 3), (3, 3)]),            # the dialog's choice
    (2, [1, 3], 4, [(3, 2)]),                       # no plate of 4 yet: the farm chooses (1 print, a spare)
    (0, [3], None, []),
    (3, [], None, []),
])
def test_the_fewest_prints_then_the_fewest_spares(n, options, per_plate, expected):
    got = plan_plates(n, [plate(p) for p in options], per_plate)
    assert shape(got) == expected
    assert sum(take for _, take in got) == (n if options else 0)


def test_the_plan_in_numbers():
    s = plan_summary(4, [plate(3, minutes=40, grams=10)])
    assert (s["prints"], s["spares"], s["grams"]) == (2, 2, 60.0)
    assert s["plates"] == [{"pieces": 3, "prints": 2, "units": 4, "printer_model": "N1"}]


def test_how_many_fit_on_a_bed():
    assert max_per_plate((40, 40), (256, 256)) == 25          # (256 - 2*5 + 4) / (40 + 4) = 5 per side
    assert max_per_plate((20, 20), (180, 180)) == 49          # the A1 mini's bed
    assert max_per_plate((300, 10), (256, 256)) == 0
    assert max_per_plate(None, (256, 256)) is None
    assert max_per_plate((1, 1), (256, 256)) == 100            # capped


# ---------------------------------------------------------------- the saga


def order(qty: int, per_plate: int | None = None) -> CreateOrder:
    return CreateOrder(order_id="o1", customer_name="Noa", channel="whatsapp", created_by="admin",
                       items=[OrderLine(product="catalog", sku="CUBE", quantity=qty, unit_price_agorot=1000,
                                        per_plate=per_plate)])


def ready(*pieces: int) -> ModelReady:
    return ModelReady(order_id="o1", item_id="1", artifact_uri="file:///c/CUBE.3mf", source_uri="file:///c/CUBE.3mf",
                      footprint_mm=(60, 20), est_grams=30, est_minutes=60, sliced=True, printer_model="N1", pieces=3,
                      plates=[PlateOption(**{k: v for k, v in plate(p).items()}) for p in pieces])


def run(d, msg, sw=ALL_AUTO):
    return decide(d.state, d.context, msg, sw)


def jobs(d) -> list[EnqueueJob]:
    return [m for m in d.outgoing if isinstance(m, EnqueueJob)]


def scheduled(qty: int, *pieces: int, per_plate: int | None = None):
    d = start_created(order(qty, per_plate), ALL_AUTO)
    return run(d, ready(*pieces))


def test_one_print_covers_several_units():
    d = scheduled(3, 3, 1)
    assert d.state == State.SCHEDULING
    [j] = jobs(d)
    assert (j.job_id, j.pieces, j.units, j.whole_plate, j.artifact_uri) == ("o1-i1-u1-a1", 3, 3, True, "file:///c/CUBE-3.3mf")
    assert {k: u["job"] for k, u in d.context["units"].items()} == {"1.1": j.job_id, "1.2": j.job_id, "1.3": j.job_id}
    d = run(d, JobStarted(job_id=j.job_id, order_id="o1", plate_id="pl1", printer_id="a1"))
    assert d.state == State.PRINTING and {u["status"] for u in d.context["units"].values()} == {"printing"}
    d = run(d, JobCompleted(job_id=j.job_id, order_id="o1", plate_id="pl1"), Switches())
    assert d.state == State.QC and not [m for m in d.outgoing if isinstance(m, StockMoved)]     # no spare


def test_spare_pieces_go_to_the_shelf_when_qc_passes():
    d = scheduled(4, 3)
    first, second = jobs(d)
    assert (first.units, second.units, second.pieces) == (3, 1, 3)
    for j in (first, second):
        d = run(d, JobCompleted(job_id=j.job_id, order_id="o1", plate_id="p"), Switches())
    assert d.state == State.QC and d.context["spares"] == {"CUBE": 2}
    d = run(d, RecordQc(order_id="o1", passed=True, inspected_by="dana"), Switches())
    [move] = [m for m in d.outgoing if isinstance(m, StockMoved)]
    assert (move.sku, move.delta_on_hand, move.reason, move.order_id) == ("CUBE", 2, "built", "o1")
    assert d.context["spares"] == {}


def test_auto_pass_moves_the_spares_too():
    d = scheduled(2, 3)
    [j] = jobs(d)
    d = run(d, JobCompleted(job_id=j.job_id, order_id="o1", plate_id="p"))
    assert d.state == State.QC and [(m.delta_on_hand, m.reason) for m in d.outgoing if isinstance(m, StockMoved)] == [(1, "built")]


def test_a_failed_plate_requeues_all_its_units():
    d = scheduled(3, 3)
    [j] = jobs(d)
    d = run(d, JobFailed(job_id=j.job_id, order_id="o1", plate_id="p", reason="spaghetti"))
    [again] = jobs(d)
    assert again.job_id == "o1-i1-u1-a2" and again.units == 3
    assert {u["attempt"] for u in d.context["units"].values()} == {2}
    d = run(d, JobFailed(job_id=j.job_id, order_id="o1", plate_id="p", reason="late echo"))
    assert not d.changed                                         # the old attempt's job: ignored
    d = run(d, JobFailed(job_id=again.job_id, order_id="o1", plate_id="p", reason="spaghetti"))
    assert d.state == State.NEEDS_ATTENTION and "units 1.1, 1.2, 1.3" in d.reason


def test_qc_failure_of_one_piece_reprints_it_on_the_smallest_plate():
    d = scheduled(3, 3, 1)
    [j] = jobs(d)
    d = run(d, JobCompleted(job_id=j.job_id, order_id="o1", plate_id="p"), Switches())
    d = run(d, RecordQc(order_id="o1", passed=False, failed_units=["1.2"], reason="warped", inspected_by="dana"), Switches())
    [again] = jobs(d)
    assert (again.job_id, again.pieces, again.units) == ("o1-i1-u2-a2", 1, 1)


def test_the_dialogs_pieces_per_print_is_used():
    d = scheduled(6, 1, 3, 6, per_plate=3)
    assert [(j.pieces, j.units) for j in jobs(d)] == [(3, 3), (3, 3)]


def test_without_prepared_plates_each_unit_is_its_own_job():
    d = start_created(order(2), ALL_AUTO)
    d = run(d, ModelReady(order_id="o1", item_id="1", artifact_uri="file:///c/x.stl", source_uri="file:///c/x.scad",
                          footprint_mm=(20, 20), est_grams=5, est_minutes=10, sliced=False))
    assert [(j.job_id, j.units) for j in jobs(d)] == [("o1-i1-u1-a1", 1), ("o1-i1-u2-a1", 1)]


def test_an_order_queued_before_this_change_still_finds_its_units():
    d = start_created(order(1), ALL_AUTO)
    d = run(d, ModelReady(order_id="o1", item_id="1", artifact_uri="file:///c/x.stl", source_uri="file:///c/x.scad",
                          footprint_mm=(20, 20), est_grams=5, est_minutes=10, sliced=False))
    ctx = d.context
    for u in ctx["units"].values():
        u.pop("job")                                            # as stored by an older coordinator
    d = decide(d.state, ctx, JobStarted(job_id="o1-i1-u1-a1", order_id="o1", plate_id="p", printer_id="a1"), ALL_AUTO)
    assert d.context["units"]["1.1"]["status"] == "printing"


def test_only_a_catalog_line_has_pieces_per_print():
    with pytest.raises(ValueError):
        OrderLine(text="Noa", per_plate=3)
