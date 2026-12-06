"""Print readiness (fleet/readiness.py) on the user's farm as it was on 2026-12-05: the A1 (AMS Lite, slot 1 PLA blue,
offline) and the A1 mini (PLA brown, online, bed clear). Ready / waits / blocked, with the reason a person acts on;
and the scheduler's new rule that a real printer takes only sliced files."""

from __future__ import annotations

from datetime import UTC, datetime

from printfarm.agents.fleet.policy import QPrinter, qprinter, unfit
from printfarm.agents.fleet.readiness import PrinterNow, check, product_job

NOW = datetime(2026, 12, 5, 16, 30, tzinfo=UTC)
A1 = QPrinter("bambu-a1", "PLA", "blue", (256, 256), NOW, loaded=(("PLA", "blue"),), ams_slots=4, max_z=256, model="a1",
              real=True)
MINI = QPrinter("bambu-a1-mini", "PLA", "brown", (180, 180), NOW, max_z=180, model="a1-mini", real=True)


def farm(a1: str = "offline", mini: str = "") -> list[PrinterNow]:
    return [PrinterNow(A1, a1), PrinterNow(MINI, mini)]


def product(**kw) -> dict:
    return {"sku": "CUBE", "material": "PLA", "color": "brown", "footprint_w": 20, "footprint_d": 20, "est_minutes": 30,
            "est_grams": 8, "sliced": True, "printer_model": "N1", "filament_count": 1, "max_z_mm": 20, **kw}


def test_a_sliced_brown_cube_for_the_mini_prints_now():
    r = check(product_job(product()), farm())
    assert (r.state, r.printer_id, r.message) == ("ready", "bambu-a1-mini", "Prints now on bambu-a1-mini")


def test_the_wrong_colour_waits_with_what_to_load():
    r = check(product_job(product(color="yellow")), farm())
    assert r.state == "waits" and r.printer_id == "bambu-a1-mini"
    assert r.message == "Waits: load PLA yellow on bambu-a1-mini (it has PLA brown)"
    a1 = next(x for x in r.printers if x["printer_id"] == "bambu-a1")
    assert "sliced for Bambu Lab A1 mini" in a1["reason"]           # the A1 is out for this file anyway


def test_an_a1_file_waits_for_the_a1_to_come_online():
    r = check(product_job(product(color="blue", printer_model="N2S")), farm())
    assert r.state == "waits" and r.message.startswith("Waits for bambu-a1: it is not connected")
    r = check(product_job(product(color="blue", printer_model="N2S")), farm(a1=""))
    assert (r.state, r.printer_id) == ("ready", "bambu-a1")


def test_a_bed_that_is_not_cleared_says_so():
    r = check(product_job(product()), farm(mini="bed"))
    assert r.state == "waits" and "clear the bed and press Bed cleared" in r.message


def test_an_unsliced_file_is_blocked_with_how_to_fix_it():
    """The two orders of 2026-12-05 (yellow sunglasses holder, green Charizard) waited forever for this."""
    r = check(product_job(product(sliced=False, printer_model=None, color="yellow")), farm())
    assert r.state == "blocked" and r.message.startswith("No printer can print this file: not ready to print")
    assert "Export plate sliced file" in r.message


def test_other_files_no_printer_can_take():
    too_big = check(product_job(product(footprint_w=200, footprint_d=40)), farm(a1=""))
    assert too_big.state == "blocked" and "does not fit its 180 × 180 mm bed" in too_big.message
    two_colours = check(product_job(product(filament_count=2)), farm(a1=""))
    assert two_colours.state == "blocked" and "needs a printer with a filament box (AMS)" in two_colours.message
    assert check(product_job(product()), farm(), active=False).message.startswith("Switched off")
    assert check(product_job(product()), []).message == "No printer is connected to the farm"


def test_the_scheduler_sends_real_printers_sliced_files_only():
    job = product_job(product(sliced=False, printer_model=None))
    assert unfit(MINI, job).startswith("not ready to print")
    sim = qprinter({"printer_id": "sim", "material": "PLA", "color": "brown", "bed_w": 256, "bed_d": 256,
                    "simulated": True}, NOW)
    assert not sim.real and unfit(sim, job) is None                  # the simulators print model-only files
    real = qprinter({"printer_id": "x", "material": "PLA", "color": "brown", "bed_w": 256, "bed_d": 256,
                     "simulated": False}, NOW)
    assert real.real
