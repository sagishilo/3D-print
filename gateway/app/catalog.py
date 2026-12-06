"""Instant Catalog read side, the 3MF and picture uploads, product images and the batch estimate. Products change
only through commands (catalog.upsert / catalog.slice / catalog.active / catalog.delete); a batch is queued with
catalog.batch (a stock order, dispatched at once)."""

from __future__ import annotations

import asyncio
import hashlib
import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from printfarm.agents.fleet.policy import qprinter
from printfarm.agents.fleet.readiness import PrinterNow, check, product_job
from printfarm.agents.personalization.catalog import BatchItem, InvalidThreeMf, estimate_batch, inspect_3mf
from printfarm.contracts import new_message
from printfarm.contracts.catalog import (
    CATEGORIES,
    DEMAND_DAYS,
    MAX_IMAGE_BYTES,
    MAX_UPLOAD_BYTES,
    REFERENCES_SQL,
    STOCK_CHANNEL,
    UPLOAD_BUCKET,
    delete_blocker,
    image_type,
    trend_pct,
    valid_sku,
)
from printfarm.contracts.messages import ModelLookupQuery
from printfarm.contracts.sources import SITES, licence_check, parse_model_url, trademark_terms
from printfarm.hardware import sliced_for
from printfarm.plates import max_per_plate, mix_slots, plan_mix, plan_summary

from . import auth
from .niches import niche_scope

router = APIRouter(prefix="/api/v1/catalog")
DEFAULT_BED = (256.0, 256.0)      # no printer known yet: a Bambu-size bed
SORTS = {"demand": "sold_7d DESC, p.name", "name": "p.name", "newest": "p.created_at DESC", "price": "p.price_agorot DESC"}
_ITEM = re.compile(r"^([A-Z0-9][A-Z0-9-]{1,31}):(\d{1,3})$")

PRODUCTS_SQL = f"""
  SELECT p.sku, p.name, p.category, p.material, p.color, p.price_agorot, p.file_name, p.sliced, p.printer_model,
         p.footprint_w, p.footprint_d, p.est_grams, p.est_minutes, p.estimated, p.active, p.created_at, p.updated_at,
         p.updated_by, p.niche, p.post_minutes, img.sha256 AS image_sha, img.source AS image_source,
         p.source_url, p.source_site, p.source_id, p.designer, p.licence, p.rights_confirmed_by, p.rights_confirmed_at,
         p.filament_count, p.max_z_mm, p.pieces,
         coalesce((SELECT json_agg(t.niche ORDER BY t.niche) FROM catalog.product_tags t WHERE t.sku = p.sku), '[]')
           AS tags,
         coalesce((SELECT f.on_hand - f.reserved FROM coordinator.finished_goods f WHERE f.sku = p.sku), 0) AS on_shelf,
         coalesce(d.sold_7d, 0) AS sold_7d, coalesce(d.sold_prev_7d, 0) AS sold_prev_7d,
         coalesce(d.in_production, 0) AS in_production
  FROM catalog.products p
  LEFT JOIN catalog.product_images img ON img.sku = p.sku
  LEFT JOIN (
    SELECT i.sku,
           sum(i.quantity) FILTER (WHERE o.channel <> '{STOCK_CHANNEL}'
                                     AND o.created_at >= now() - interval '{DEMAND_DAYS} days') AS sold_7d,
           sum(i.quantity) FILTER (WHERE o.channel <> '{STOCK_CHANNEL}'
                                     AND o.created_at <  now() - interval '{DEMAND_DAYS} days'
                                     AND o.created_at >= now() - interval '{2 * DEMAND_DAYS} days') AS sold_prev_7d,
           sum(i.quantity) FILTER (WHERE o.channel = '{STOCK_CHANNEL}' AND s.state NOT IN ('SHIPPED', 'CANCELLED'))
             AS in_production
    FROM coordinator.order_items i
    JOIN coordinator.orders o ON o.order_id = i.order_id
    JOIN coordinator.sagas s ON s.saga_id = i.order_id
    WHERE i.sku <> '' AND s.state <> 'CANCELLED'
    GROUP BY i.sku
  ) d ON d.sku = p.sku
"""


IN_NICHE = "(p.niche = %s OR EXISTS (SELECT 1 FROM catalog.product_tags t WHERE t.sku = p.sku AND t.niche = %s))"


# ------------------------------------------------------------ can it print now (Catalog: Print, and its status line)

PRINTERS_NOW_SQL = ("SELECT printer_id, material, color, bed_w, bed_d, online, busy, bed_clear, calibrating, auto_eject, "
                    "plates_left, model, max_z, ams_slots, loaded, simulated, op_mode FROM fleet.printers ORDER BY printer_id")
# The open job of each SKU (newest first): what Print started, and where it is.
JOBS_NOW_SQL = ("SELECT DISTINCT ON (j.product_type) j.product_type AS sku, j.order_id, j.status, pl.printer_id, "
                "pl.started_at FROM fleet.jobs j LEFT JOIN fleet.plates pl ON pl.plate_id = j.plate_id "
                "WHERE j.status IN ('queued', 'scheduled', 'printing') ORDER BY j.product_type, j.created_at DESC")


async def printers_now(db) -> list[PrinterNow]:
    """Every printer as the scheduler sees it now, with why it takes no plate (schedule.why_not, or busy)."""
    from datetime import UTC, datetime

    from .schedule import maintenance_rows, why_not

    rows = await db.fetchall(PRINTERS_NOW_SQL)
    blocked = {t["printer_id"] for t in await maintenance_rows(db, datetime.now(UTC)) if t["blocks"]} if rows else set()
    now = datetime.now(UTC)
    out = []
    for r in rows:
        reason = why_not(r, blocked) or ("busy" if r["busy"] else "")
        out.append(PrinterNow(qprinter(r, now), reason))
    return out


def readiness(row: dict, printers: list[PrinterNow]) -> dict:
    return check(product_job(row), printers, active=bool(row.get("active", True))).as_dict()


async def check_batch(db, body: dict) -> None:
    """catalog.batch (Print, Queue batch): a SKU no printer can print as it is (not sliced, wrong model, too big...)
    is refused at once with what to fix, instead of a job that waits forever. One that only waits (a colour to load,
    a bed to clear, a printer to switch on) is queued."""
    items = body.get("items")
    skus = [i.get("sku") for i in items if isinstance(i, dict)] if isinstance(items, list) else []
    skus = [s for s in skus if isinstance(s, str) and valid_sku(s)]
    if not skus:
        return
    rows = await db.fetchall("SELECT * FROM catalog.products WHERE sku = ANY(%s)", (skus,))
    printers = await printers_now(db)
    blocked = [(r["sku"], r2["message"]) for r in rows if (r2 := readiness(r, printers))["state"] == "blocked"]
    if blocked:
        raise HTTPException(409, "; ".join(f"{sku}: {msg}" for sku, msg in blocked))


def _product(row: dict) -> dict:
    sha = row.pop("image_sha", None)
    # ?v= changes with the picture, so the browser may keep each version as long as it likes
    url = f"/api/v1/catalog/products/{row['sku']}/image?v={sha[:16]}" if sha else None
    lic = licence_check(row.get("licence"))
    return {**row, "footprint_mm": [row.pop("footprint_w"), row.pop("footprint_d")],
            "trend_pct": trend_pct(row["sold_7d"], row["sold_prev_7d"]), "image_url": url,
            "licence_status": lic.status, "licence_label": lic.label,
            "trademarks": trademark_terms(row.get("name"), row.get("file_name"))}


@router.get("/products", dependencies=[Depends(auth.require_auth)])
async def products(request: Request, category: str | None = None, sort: str = "demand", include_inactive: bool = False,
                   niche: str | None = None):
    if category is not None and category not in CATEGORIES:
        raise HTTPException(400, f"unknown category {category!r}")
    if sort not in SORTS:
        raise HTTPException(400, f"sort is one of {', '.join(SORTS)}")
    scope = niche_scope(niche)
    where, params = [], []
    if not include_inactive:
        where.append("p.active")
    if scope:
        # The niche's own products and the ones tagged with it.
        where.append(IN_NICHE)
        params += [scope, scope]
    base = list(where)
    if category:
        where.append("p.category = %s")
        params.append(category)
    sql = PRODUCTS_SQL + (f" WHERE {' AND '.join(where)}" if where else "") + f" ORDER BY {SORTS[sort]}"
    db = request.app.state.db
    raw = await db.fetchall(sql, tuple(params))
    printers = await printers_now(db) if raw else []
    jobs = {j["sku"]: j for j in await db.fetchall(JOBS_NOW_SQL)} if raw else {}
    plates: dict[str, list[dict]] = {}
    for v in await db.fetchall(PLATES_SQL + " WHERE sku = ANY(%s) ORDER BY sku, pieces, created_at",
                               ([r["sku"] for r in raw],)) if raw else []:
        plates.setdefault(v["sku"], []).append(_plate(v))
    rows = []
    for r in raw:
        ready = readiness(r, printers)
        job = jobs.get(r["sku"])
        rows.append({**_product(r), "print": ready, "plates": plates.get(r["sku"], []), "print_job": {
            "order_id": job["order_id"], "status": job["status"], "printer_id": job["printer_id"],
            "started_at": job["started_at"]} if job else None})
    counts = await request.app.state.db.fetchall(
        "SELECT category, count(*) AS n FROM catalog.products AS p" + (f" WHERE {' AND '.join(base)}" if base else "")
        + " GROUP BY category", (scope, scope) if scope else ())
    return {"products": rows, "categories": list(CATEGORIES), "counts": {r["category"]: r["n"] for r in counts},
            "demand_days": DEMAND_DAYS}


# ------------------------------------------------------------ pieces per print (the Print dialog)

PLATES_SQL = ("SELECT sku, file_sha256, file_name, pieces, printer_model, filament_count, colors, est_grams, est_minutes, "
              "max_z_mm, footprint_w, footprint_d, piece_w, piece_d, piece_filaments, created_at FROM catalog.product_plates")


def _plate(v: dict) -> dict:
    """A prepared plate as the dashboard shows it (never its path on the volume)."""
    return {"pieces": v["pieces"], "printer_model": v["printer_model"], "filament_count": v["filament_count"],
            "colors": v["colors"] or [], "est_grams": v["est_grams"], "est_minutes": v["est_minutes"],
            "max_z_mm": v["max_z_mm"], "footprint_mm": [v["footprint_w"], v["footprint_d"]],
            "piece_mm": [v["piece_w"], v["piece_d"]] if v["piece_w"] and v["piece_d"] else None,
            "file_name": v["file_name"], "created_at": v["created_at"],
            "piece_filaments": list(v.get("piece_filaments") or [])}


def piece_size(product: dict, plates: list[dict]) -> list[float] | None:
    """One piece's footprint: from a prepared plate whose objects are alike, else the product's own when it is one
    piece per print."""
    for v in plates:
        if v["piece_mm"]:
            return v["piece_mm"]
    if (product.get("pieces") or 1) == 1:
        return [product["footprint_w"], product["footprint_d"]]
    return None


def _numbers(plan: dict | None) -> dict | None:
    return {k: plan[k] for k in ("prints", "minutes", "grams", "spares")} if plan else None


def mix_plan(demand: dict[str, int], options: list[dict], per_plate: int | None) -> dict:
    """M5, the Print dialog's "Mix colours in one print": separate prints against a colour-mix plate, in numbers."""
    pm = plan_mix(demand, options, per_plate)
    mixed = pm["mixed"]
    return {"choice": pm["choice"], "separate": _numbers(pm["separate"]),
            "mixed": {**_numbers(mixed), "rounds": mixed["rounds"], "pieces": mixed["plate"]["pieces"],
                      "colours": {str(f): c for f, c in sorted(mixed["assign"].items())}} if mixed else None,
            "plates": sorted({len(s) for o in options if (s := mix_slots(o))})}


def print_plan(product: dict, plates: list[dict], printers: list[dict], quantity: int, per_plate: int | None,
               colours: dict[str, int] | None = None) -> dict:
    """What the Print dialog shows (pure; tests/test_plates.py): the prepared plates, about how many pieces fit on
    each printer, and how ``quantity`` pieces would be printed (the saga's own plan, printfarm/plates.py)."""
    piece = piece_size(product, plates)
    models = {v["printer_model"] for v in plates if v["printer_model"]} or (
        {product["printer_model"]} if product.get("printer_model") else set())
    fits = []
    for p in printers:
        if p.get("vendor", "bambu") != "bambu" and product.get("sliced"):
            continue
        if models and not any(sliced_for(p.get("model") or "", m) is not False for m in models):
            continue
        fits.append({"printer_id": p["printer_id"], "model": p.get("model"),
                     "max": max_per_plate(tuple(piece) if piece else None, (p["bed_w"], p["bed_d"]))})
    known = [f["max"] for f in fits if f["max"]]
    options = [{**v, "artifact_uri": ""} for v in plates] or (
        [{"pieces": product.get("pieces") or 1, "est_minutes": product["est_minutes"], "est_grams": product["est_grams"],
          "printer_model": product.get("printer_model")}] if product.get("sliced") else [])
    prepared = sorted({v["pieces"] for v in options if not mix_slots(v)})     # colour mixes are offered apart
    return {"sku": product["sku"], "quantity": quantity, "per_plate": per_plate, "piece_mm": piece,
            "prepared": prepared, "has_per_plate": per_plate is None or per_plate in prepared,
            "max": max(known) if known else None, "printers": fits,
            "plan": plan_summary(quantity, options, per_plate),
            "mix": mix_plan(colours, options, per_plate) if colours and len(colours) > 1 else None,
            "studio_file": f"{product['sku']}.gcode.3mf"}


_COLOURS = re.compile(r"^[a-z]{1,20}:\d{1,2}$")


def parse_colours(text: str) -> dict[str, int] | None:
    """``red:2,blue:1`` (the Print dialog's colours and how many of each) -> {"red": 2, "blue": 1}."""
    if not text:
        return None
    out: dict[str, int] = {}
    for part in text.split(","):
        if not _COLOURS.match(part):
            raise HTTPException(422, "colors: colour:count, comma separated")
        c, n = part.split(":")
        out[c] = out.get(c, 0) + int(n)
    if not 0 < sum(out.values()) <= 50 or len(out) > 8:
        raise HTTPException(422, "colors: 1 to 50 pieces, up to 8 colours")
    return out


@router.get("/products/{sku}/plan", dependencies=[Depends(auth.require_auth)])
async def product_plan(sku: str, request: Request, quantity: int = Query(1, ge=1, le=50),
                       per_plate: int | None = Query(None, ge=1, le=500), colors: str = Query("", max_length=200)):
    if not valid_sku(sku):
        raise HTTPException(400, "bad SKU")
    colours = parse_colours(colors)
    if colours:
        quantity = sum(colours.values())
    db = request.app.state.db
    row = await db.fetchrow("SELECT sku, sliced, pieces, printer_model, footprint_w, footprint_d, est_minutes, "
                            "est_grams FROM catalog.products WHERE sku = %s", (sku,))
    if row is None:
        raise HTTPException(404, f"no SKU {sku}")
    plates = [_plate(v) for v in await db.fetchall(PLATES_SQL + " WHERE sku = %s ORDER BY pieces, created_at", (sku,))]
    printers = await db.fetchall("SELECT printer_id, vendor, model, bed_w, bed_d FROM fleet.printers ORDER BY printer_id")
    return print_plan(row, plates, printers, quantity, per_plate, colours)


@router.get("/products/{sku}", dependencies=[Depends(auth.require_auth)])
async def product(sku: str, request: Request):
    if not valid_sku(sku):
        raise HTTPException(400, "bad SKU")
    row = await request.app.state.db.fetchrow(PRODUCTS_SQL + " WHERE p.sku = %s", (sku,))
    if row is None:
        raise HTTPException(404, f"no SKU {sku}")
    return _product(row)


@router.get("/studio", dependencies=[Depends(auth.require_auth)])
async def studio(request: Request, limit: int = Query(30, ge=1, le=200)):
    """Bambu Studio on this PC (personalization agent, printfarm/studio.py): the printer and filament presets it found,
    and what became of the sliced files saved into the watched folder."""
    db = request.app.state.db
    presets = await db.fetchall("SELECT kind, data, updated_at FROM catalog.studio_presets ORDER BY kind, name")
    # A skipped or failed file that was saved again since (same name, newer content) is history: not listed.
    imports = await db.fetchall(
        "SELECT sha256, file_name, bytes, sku, action, message, details, seen_at FROM catalog.studio_imports i "
        "WHERE i.action IN ('added', 'updated') OR NOT EXISTS (SELECT 1 FROM catalog.studio_imports n "
        "WHERE n.file_name = i.file_name AND n.seen_at > i.seen_at) ORDER BY seen_at DESC LIMIT %s", (limit,))
    return {"watch_folder": r"imports\sliced", "connected": bool(presets),
            "presets_at": max((r["updated_at"] for r in presets), default=None),
            "printers": [r["data"] for r in presets if r["kind"] == "printer"],
            "filaments": [r["data"] for r in presets if r["kind"] == "filament"],
            "imports": imports}


@router.get("/products/{sku}/image", dependencies=[Depends(auth.require_auth)])
async def product_image(sku: str, request: Request):
    """The product's picture (the 3MF's preview or an uploaded one). Served only as the type its bytes show."""
    if not valid_sku(sku):
        raise HTTPException(400, "bad SKU")
    row = await request.app.state.db.fetchrow(
        "SELECT sha256, mime, data FROM catalog.product_images WHERE sku = %s", (sku,))
    if row is None:
        raise HTTPException(404, f"no image for {sku}")
    data = bytes(row["data"])
    mime = image_type(data)
    if mime is None:
        raise HTTPException(404, f"no image for {sku}")
    return Response(data, media_type=mime, headers={
        "Cache-Control": "private, max-age=31536000, immutable", "ETag": f'"{row["sha256"]}"',
        "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox"})


LOOKUP_WAIT_S = 10.0


@router.get("/link", dependencies=[Depends(auth.require_auth)])
async def model_link(request: Request, url: str = Query("", max_length=600)):
    """Import from link: which model page this is, its canonical address, and, for a site with a public API whose
    connector is switched on (Thingiverse), the details it states. The farm never fetches MakerWorld or Printables
    pages (no public API; they refuse automated requests): their details come from the downloaded 3MF."""
    try:
        link = parse_model_url(url)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    out = {"site": link.site, "site_name": SITES[link.site], "model_id": link.model_id, "url": link.url,
           "lookup": None, "note": ""}
    if link.site != "thingiverse":
        out["note"] = (f"{SITES[link.site]} has no public API: open the page, download the 3MF and choose it here. "
                       "Its title, designer and licence are read from the file.")
        return out
    env = new_message(ModelLookupQuery(site=link.site, model_id=link.model_id), source="/gateway")
    try:
        reply = (await request.app.state.bus.request(env, timeout=LOOKUP_WAIT_S)).data
    except Exception as exc:  # noqa: BLE001 - no agent, a timeout: the link still works without details
        out["note"] = f"the integrations agent did not answer ({type(exc).__name__}): fill the details in yourself"
        return out
    if reply.get("found"):
        lic = licence_check(reply.get("licence"))
        out["lookup"] = {k: reply.get(k) for k in ("title", "designer", "licence", "image_url", "files", "has_3mf", "mode")} | {
            "licence_status": lic.status, "licence_label": lic.label, "trademarks": trademark_terms(reply.get("title"))}
    else:
        out["note"] = str(reply.get("reason") or "no details")
    return out


@router.get("/products/{sku}/references", dependencies=[Depends(auth.require_auth)])
async def product_references(sku: str, request: Request):
    """What still points at a SKU (orders, stock, store listings), and why it cannot be deleted, if it cannot."""
    if not valid_sku(sku):
        raise HTTPException(400, "bad SKU")
    db = request.app.state.db
    if await db.fetchrow("SELECT 1 FROM catalog.products WHERE sku = %s", (sku,)) is None:
        raise HTTPException(404, f"no SKU {sku}")
    refs = dict(await db.fetchrow(REFERENCES_SQL, {"sku": sku}))
    return {**refs, "blocked": delete_blocker(refs)}


async def check_delete(db, body: dict) -> None:
    """catalog.delete answers at once when it cannot happen (the agent checks again before it deletes)."""
    sku = body.get("sku")
    if not isinstance(sku, str) or not valid_sku(sku):
        return                                            # the contract's validation says what is wrong
    if await db.fetchrow("SELECT 1 FROM catalog.products WHERE sku = %s", (sku,)) is None:
        raise HTTPException(404, f"no SKU {sku} in the catalog")
    blocked = delete_blocker(dict(await db.fetchrow(REFERENCES_SQL, {"sku": sku})))
    if blocked:
        raise HTTPException(409, f"{sku} cannot be deleted: {blocked}")


@router.post("/images", status_code=201)
async def upload_image(request: Request, _c: dict = Depends(auth.OPERATOR_CHANGE)):
    """A product picture as the raw request body (PNG, JPEG or WebP, up to 2 MB), kept 7 days in the uploads store
    under its SHA-256 for catalog.upsert (``image_upload``)."""
    length = request.headers.get("content-length")
    too_big = f"a picture may be at most {MAX_IMAGE_BYTES // (1024 * 1024)} MB"
    if length and length.isdigit() and int(length) > MAX_IMAGE_BYTES:
        raise HTTPException(413, too_big)
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_IMAGE_BYTES:
            raise HTTPException(413, too_big)
    if not data:
        raise HTTPException(400, "send the picture as the request body")
    mime = image_type(bytes(data))
    if mime is None:
        raise HTTPException(415, "the picture must be a PNG, JPEG or WebP image")
    sha = hashlib.sha256(data).hexdigest()
    await request.app.state.bus.blob_put(UPLOAD_BUCKET, sha, bytes(data))
    return {"image_upload": sha, "type": mime, "bytes": len(data)}


@router.post("/uploads", status_code=201)
async def upload(request: Request, name: str = Query("", max_length=120), _c: dict = Depends(auth.OPERATOR_CHANGE)):
    """The raw 3MF as the request body. Kept 7 days in the uploads object store under its SHA-256, for the
    personalization agent to take with catalog.upsert; the reply says what the file holds, to prefill the form."""
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"a template may be at most {MAX_UPLOAD_BYTES // (1024 * 1024)} MB")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"a template may be at most {MAX_UPLOAD_BYTES // (1024 * 1024)} MB")
    if not data:
        raise HTTPException(400, "send the 3MF file as the request body")
    try:
        info = await asyncio.to_thread(inspect_3mf, bytes(data))
    except InvalidThreeMf as exc:
        raise HTTPException(422, str(exc)) from None
    sha = hashlib.sha256(data).hexdigest()
    await request.app.state.bus.blob_put(UPLOAD_BUCKET, sha, bytes(data))
    return {"upload": sha, "name": name, "bytes": len(data), "info": info.as_dict()}


async def _available(db) -> dict[tuple[str, str], float]:
    """Grams free for new work per filament: on spools, minus scheduled plates' reservations and queued jobs."""
    out: dict[tuple[str, str], float] = {}
    for sql, sign in (
        ("SELECT material, color, sum(remaining_grams) AS g FROM inventory.spools WHERE status <> 'empty' GROUP BY 1, 2", 1),
        ("SELECT material, color, sum(grams) AS g FROM inventory.reservations GROUP BY 1, 2", -1),
        ("SELECT material, color, sum(est_grams) AS g FROM fleet.jobs WHERE status = 'queued' GROUP BY 1, 2", -1),
    ):
        for r in await db.fetchall(sql):
            key = (r["material"], r["color"])
            out[key] = out.get(key, 0.0) + sign * float(r["g"] or 0)
    return {k: max(0.0, v) for k, v in out.items()}


async def _bed(db) -> tuple[float, float]:
    row = await db.fetchrow("SELECT bed_w, bed_d FROM fleet.printers ORDER BY bed_w * bed_d DESC LIMIT 1")
    return (float(row["bed_w"]), float(row["bed_d"])) if row else DEFAULT_BED


@router.get("/estimate", dependencies=[Depends(auth.require_auth)])
async def estimate(request: Request, items: Annotated[list[str] | None, Query()] = None):
    """What a batch takes: ``items=SKU:quantity`` (repeated). Plates are packed as the scheduler packs them."""
    items = items or []
    if len(items) > 50:
        raise HTTPException(400, "at most 50 items per batch")
    wanted: dict[str, int] = {}
    for raw in items:
        m = _ITEM.match(raw)
        if not m:
            raise HTTPException(400, f"bad item {raw!r}: use SKU:quantity")
        wanted[m.group(1)] = wanted.get(m.group(1), 0) + int(m.group(2))
    db = request.app.state.db
    rows = await db.fetchall("SELECT * FROM catalog.products WHERE sku = ANY(%s)", (list(wanted),)) if wanted else []
    missing = sorted(set(wanted) - {r["sku"] for r in rows})
    if missing:
        raise HTTPException(404, f"not in the catalog: {', '.join(missing)}")
    batch = [BatchItem(r["sku"], wanted[r["sku"]], r["material"], r["color"], (r["footprint_w"], r["footprint_d"]),
                       r["est_grams"], r["est_minutes"], r["sliced"]) for r in rows]
    bed = await _bed(db)
    est = estimate_batch(batch, await _available(db), bed=bed)
    return {
        "skus": est.skus, "pieces": est.pieces, "plates": est.plates, "minutes": est.minutes, "grams": est.grams,
        "bed_mm": list(bed), "too_big": list(est.too_big),
        "materials": [{"material": m.material, "color": m.color, "need_grams": m.need_grams,
                       "available_grams": m.available_grams, "short_grams": m.short_grams} for m in est.materials],
        "unsliced": sorted(r["sku"] for r in rows if not r["sliced"]),
    }


async def resolve_lines(db, body: dict) -> dict:
    """Catalog lines of a new order or batch take the catalog's filament (and price, unless one was typed in)."""
    items = body.get("items")
    if not isinstance(items, list):
        return body
    skus = [i.get("sku") for i in items if isinstance(i, dict) and i.get("product") == "catalog"]
    if not all(isinstance(s, str) and valid_sku(s) for s in skus):
        raise HTTPException(400, "a catalog item needs a valid SKU")
    rows = {r["sku"]: r for r in await db.fetchall(
        "SELECT sku, name, material, color, price_agorot, active, niche FROM catalog.products WHERE sku = ANY(%s)",
        (skus,))} if skus else {}
    out = []
    for item in items:
        if isinstance(item, dict):
            # The niche is never the browser's to say: a catalog line is sold under its product's niche (a
            # snapshot), anything else under the coordinator's default (a nameplate is a personalised gift).
            item = {k: v for k, v in item.items() if k != "niche"}
            if item.get("product") == "catalog":
                p = rows.get(item["sku"])
                if p is None or not p["active"]:
                    raise HTTPException(400, f"SKU {item['sku']} is not in the catalog" if p is None
                                        else f"SKU {item['sku']} is switched off in the catalog")
                # The colour may be chosen (the Print dialog: a colour loaded on a printer); the material is the file's
                colour = item.get("color") if isinstance(item.get("color"), str) and item.get("color", "").strip() else p["color"]
                item = {**item, "material": p["material"], "color": colour.strip()[:20],
                        "text": item.get("text") or p["name"][:40], "niche": p["niche"]}
                if item.get("unit_price_agorot") is None:
                    item["unit_price_agorot"] = p["price_agorot"]
        out.append(item)
    return {**body, "items": out}
