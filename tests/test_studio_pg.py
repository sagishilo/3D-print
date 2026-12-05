"""The Bambu Studio watcher (personalization agent) on a real Postgres: a sliced export becomes a switched-off draft
with the slicer's data; the same content is never imported twice (also after a restart); a new export of the same
file name updates that product; an unsliced file is skipped with what to do; a file still being written is left
until it holds still; presets are kept for the dashboard. Runs when TEST_DATABASE_URL is set."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest
from test_catalog import plain_model, stripped_export
from test_studio import bambu_tree

DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="needs TEST_DATABASE_URL")

FIX = Path(__file__).resolve().parents[1] / "web/e2e/fixtures"
SLICED = (FIX / "slab-easel.3mf").read_bytes()                   # sliced: printer C12, PLA #000000, 90 min, 31.3 g
SLICED_V2 = (FIX / "easel-with-preview.3mf").read_bytes()         # the same plate, another export
UNSLICED = plain_model()                                          # a model only, no plate G-code
STRIPPED = stripped_export()                                      # a plate export without meshes: 3 cubes
SKUS = ["STUDIO-EASEL", "STUDIO-PLAIN", "STUDIO-CUBES"]


class Bus:
    def __init__(self):
        self.blobs: dict[str, bytes] = {}

    async def blob_put(self, bucket, name, data):
        self.blobs[name] = data

    async def blob_get(self, bucket, name):
        return self.blobs.get(name)


@pytest.fixture
async def db():
    from printfarm.store.db import Database

    d = Database(DB_URL)
    await d.open()
    await d.migrate()

    async def clean():
        async with d.tx() as conn:
            await conn.execute("DELETE FROM catalog.products WHERE sku = ANY(%s)", (SKUS,))
            await conn.execute("DELETE FROM catalog.studio_imports WHERE sha256 = ANY(%s)",
                               ([hashlib.sha256(x).hexdigest() for x in (SLICED, SLICED_V2, UNSLICED, STRIPPED)],))
            await conn.execute("DELETE FROM catalog.studio_presets")
            await conn.execute("DELETE FROM messaging.outbox WHERE producer = 'personalization'")

    await clean()
    yield d
    await clean()
    await d.close()


@pytest.fixture
def agent(db, tmp_path, monkeypatch):
    from printfarm.agents.personalization.agent import PersonalizationAgent
    from printfarm.config import FleetCfg, Settings

    a = PersonalizationAgent(Bus(), db, Settings(database_url=DB_URL, artifact_dir=str(tmp_path / "artifacts")),
                             FleetCfg(printers=[], materials=[], spools=[]))
    a._studio_watch = tmp_path / "sliced"
    a._studio_watch.mkdir()
    system, user = bambu_tree(tmp_path / "bambu")
    a._studio_presets = tmp_path / "bambu"
    return a


async def one(db, sql, *params):
    async with db.tx() as conn:
        return await (await conn.execute(sql, params)).fetchone()


async def test_a_sliced_export_becomes_a_switched_off_draft_once(agent, db):
    last, done = {}, {}
    (agent._studio_watch / "studio easel.gcode.3mf").write_bytes(SLICED)
    assert await agent.studio_scan(last, done) == []               # first look: maybe still being written
    [r] = await agent.studio_scan(last, done)
    assert (r["action"], r["sku"]) == ("added", "STUDIO-EASEL") and "switched off" in r["message"]
    assert r["details"]["filament"] == "PLA black" and r["details"]["minutes"] == 90 and r["details"]["grams"] == 31.3
    p = await one(db, "SELECT * FROM catalog.products WHERE sku = %s", "STUDIO-EASEL")
    assert (p["active"], p["price_agorot"], p["sliced"], p["printer_model"], p["material"], p["color"]) == \
        (False, 0, True, "C12", "PLA", "black")
    assert p["updated_by"] == "bambu-studio" and p["est_minutes"] == 90
    assert await agent.studio_scan(last, done) == []               # handled: nothing more
    # a restart forgets what it looked at, but the same content is never imported twice
    again = await agent.studio_ingest("studio easel.gcode.3mf", SLICED)
    assert again["action"] == "added"
    assert (await one(db, "SELECT count(*) AS n FROM catalog.studio_imports WHERE sku = %s", "STUDIO-EASEL"))["n"] == 1


async def test_a_new_export_of_the_same_file_updates_the_product_and_keeps_your_edits(agent, db):
    await agent.studio_ingest("studio easel.gcode.3mf", SLICED)
    async with db.tx() as conn:
        await conn.execute("UPDATE catalog.products SET name = 'Easel', price_agorot = 3500 WHERE sku = 'STUDIO-EASEL'")
    r = await agent.studio_ingest("studio easel.gcode.3mf", SLICED_V2)
    assert r["action"] == "updated" and r["sku"] == "STUDIO-EASEL"
    p = await one(db, "SELECT name, price_agorot, active, file_sha256 FROM catalog.products WHERE sku = %s", "STUDIO-EASEL")
    assert (p["name"], p["price_agorot"], p["active"]) == ("Easel", 3500, False)      # your name and price stay
    assert p["file_sha256"] == hashlib.sha256(SLICED_V2).hexdigest()


async def test_an_unsliced_file_is_skipped_with_what_to_do(agent, db):
    r = await agent.studio_ingest("studio plain.3mf", UNSLICED)
    assert r["action"] == "skipped" and "Export plate sliced file" in r["message"]
    assert await one(db, "SELECT 1 FROM catalog.products WHERE sku = %s", "STUDIO-PLAIN") is None
    row = await one(db, "SELECT action, sku FROM catalog.studio_imports WHERE sha256 = %s", hashlib.sha256(UNSLICED).hexdigest())
    assert row == {"action": "skipped", "sku": None}


async def test_a_plate_export_skipped_by_an_older_farm_is_imported_now_with_its_pieces(agent, db):
    sha = hashlib.sha256(STRIPPED).hexdigest()
    async with db.tx() as conn:                          # what the farm before this fix recorded for the file
        await conn.execute("INSERT INTO catalog.studio_imports (sha256, file_name, bytes, action, message, seen_at) "
                           "VALUES (%s, 'studio cubes.gcode.3mf', 1, 'skipped', 'not a usable 3MF: the 3MF has no "
                           "objects on its build plate', now() - interval '1 hour')", (sha,))
    r = await agent.studio_ingest("studio cubes.gcode.3mf", STRIPPED)
    assert (r["action"], r["sku"]) == ("added", "STUDIO-CUBES")
    assert (r["details"]["pieces"], r["details"]["max_z_mm"], r["details"]["filament"]) == (3, 32.0, "PLA blue")
    p = await one(db, "SELECT pieces, sliced, printer_model, footprint_w, footprint_d, max_z_mm, active "
                      "FROM catalog.products WHERE sku = %s", "STUDIO-CUBES")
    assert p == {"pieces": 3, "sliced": True, "printer_model": "N1", "footprint_w": 80, "footprint_d": 20,
                 "max_z_mm": 32.0, "active": False}
    row = await one(db, "SELECT action, sku, seen_at > now() - interval '1 minute' AS moved FROM catalog.studio_imports "
                        "WHERE sha256 = %s", sha)
    assert row == {"action": "added", "sku": "STUDIO-CUBES", "moved": True}   # the new outcome shows on top
    assert (await agent.studio_ingest("studio cubes.gcode.3mf", STRIPPED))["action"] == "added"   # now final


async def test_the_same_skip_again_keeps_its_place_in_the_list(agent, db):
    await agent.studio_ingest("studio plain.3mf", UNSLICED)
    sha = hashlib.sha256(UNSLICED).hexdigest()
    async with db.tx() as conn:
        await conn.execute("UPDATE catalog.studio_imports SET seen_at = now() - interval '1 hour' WHERE sha256 = %s", (sha,))
    r = await agent.studio_ingest("studio plain.3mf", UNSLICED)       # looked at again (a restart): still skipped
    assert r["action"] == "skipped"
    row = await one(db, "SELECT seen_at < now() - interval '30 minutes' AS kept FROM catalog.studio_imports "
                        "WHERE sha256 = %s", sha)
    assert row == {"kept": True}


async def test_a_file_still_being_written_waits_until_it_holds_still(agent):
    last, done = {}, {}
    f = agent._studio_watch / "studio easel.gcode.3mf"
    f.write_bytes(SLICED[: len(SLICED) // 2])
    assert await agent.studio_scan(last, done) == []
    f.write_bytes(SLICED)                                          # grew: not yet
    os.utime(f, (f.stat().st_atime, f.stat().st_mtime + 1))
    assert await agent.studio_scan(last, done) == []
    [r] = await agent.studio_scan(last, done)                      # held still: now
    assert r["action"] == "added"


async def test_presets_are_kept_for_the_dashboard_and_reread_only_when_changed(agent, db):
    sig = await agent.studio_presets(None)
    async with db.tx() as conn:
        rows = {(r["kind"], r["name"]) for r in await (await conn.execute(
            "SELECT kind, name FROM catalog.studio_presets")).fetchall()}
    assert rows == {("printer", "Bambu Lab A1 mini 0.4 nozzle"), ("filament", "Bambu PLA Basic @BBL A1M"),
                    ("filament", "My brown PLA @BBL A1M")}
    assert await agent.studio_presets(sig) == sig                  # unchanged: not re-read


async def test_try_again_reads_a_handled_file_again_on_the_next_scan(agent):
    from printfarm.contracts.messages import RetryStudioImport

    last: dict = {}
    agent._studio_done = done = {}
    (agent._studio_watch / "studio plain.3mf").write_bytes(UNSLICED)
    assert await agent.studio_scan(last, done) == []
    [r] = await agent.studio_scan(last, done)
    assert r["action"] == "skipped"
    assert await agent.studio_scan(last, done) == []               # handled: not again by itself
    await agent.studio_retry(None, RetryStudioImport(file_name="studio plain.3mf", requested_by="admin"), None)
    [again] = await agent.studio_scan(last, done)                  # Settings › Try again: read once more
    assert again["action"] == "skipped" and again["file_name"] == "studio plain.3mf"
    await agent.studio_retry(None, RetryStudioImport(file_name="never seen.3mf"), None)   # unknown: nothing happens


async def test_each_pieces_per_print_is_a_plate_of_the_same_product(agent, db):
    """M4: "Cube (2)" is the same product as "Cube": a plate of 1 next to the plate of 3; a newer plate of 3 replaces
    the older one; an order's model carries every plate."""
    from printfarm.contracts import new_message
    from printfarm.contracts.messages import ModelReady, PrepareCatalogItem

    single = stripped_export(("Cube",))
    three_again = stripped_export(("Box", "Box", "Box"))              # another export of 3: other bytes, same kind
    try:
        assert (await agent.studio_ingest("studio cubes.gcode.3mf", STRIPPED))["action"] == "added"
        r = await agent.studio_ingest("studio cubes (2).gcode.3mf", single)
        assert (r["action"], r["sku"]) == ("updated", "STUDIO-CUBES")
        async with db.tx() as conn:
            plates = await (await conn.execute("SELECT pieces, file_sha256, piece_w, piece_d FROM catalog.product_plates "
                                               "WHERE sku = 'STUDIO-CUBES' ORDER BY pieces")).fetchall()
        assert [(p["pieces"], p["piece_w"], p["piece_d"]) for p in plates] == [(1, 20, 20), (3, 20, 20)]
        await agent.studio_ingest("studio cubes.gcode.3mf", three_again)
        async with db.tx() as conn:
            plates = await (await conn.execute("SELECT pieces, file_sha256 FROM catalog.product_plates "
                                               "WHERE sku = 'STUDIO-CUBES' ORDER BY pieces")).fetchall()
            await conn.execute("UPDATE catalog.products SET active = true WHERE sku = 'STUDIO-CUBES'")
        assert [p["pieces"] for p in plates] == [1, 3]
        assert plates[1]["file_sha256"] == hashlib.sha256(three_again).hexdigest()
        cmd = PrepareCatalogItem(order_id="o-plates", item_id="1", sku="STUDIO-CUBES")
        async with db.tx() as conn:
            await agent.prepare_catalog_item(new_message(cmd, source="/test"), cmd, conn)
        ev = await one(db, "SELECT envelope->'data' AS d FROM messaging.outbox WHERE subject = %s ORDER BY seq DESC LIMIT 1",
                       ModelReady.subject)
        assert sorted(p["pieces"] for p in ev["d"]["plates"]) == [1, 3]
    finally:
        async with db.tx() as conn:
            await conn.execute("DELETE FROM catalog.studio_imports WHERE sha256 = ANY(%s)",
                               ([hashlib.sha256(x).hexdigest() for x in (single, three_again)],))
