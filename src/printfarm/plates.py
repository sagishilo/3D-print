"""Pieces per print (M4 of the simplicity redesign), pure: how an order of N pieces is printed with a product's
prepared plates (catalog.product_plates), and how many copies of one piece fit on a printer's bed. The coordinator's
saga plans the prints; the Print dialog (gateway/app/catalog.py) shows the same plan and the maximum per bed."""

from __future__ import annotations

from printfarm.agents.fleet.packing import MaxRectsBin

EDGE_MARGIN_MM = 5.0        # fleet.toml [fleet] edge_margin_mm / part_spacing_mm (the defaults): an estimate, Bambu
PART_SPACING_MM = 4.0       # Studio's own arrange may fit a little more or less
MAX_COPIES = 100


def plan_plates(n: int, options: list[dict], per_plate: int | None = None) -> list[tuple[dict, int]]:
    """How to print ``n`` pieces with a product's prepared plates: [(plate, pieces of the order on it)], the fewest
    prints first, then the fewest spare pieces (pure; tests/test_plates.py). ``per_plate``: only plates with that
    many pieces, when one exists (the Print dialog's choice)."""
    opts = [o for o in options if int(o.get("pieces") or 0) >= 1]
    if per_plate and any(o["pieces"] == per_plate for o in opts):
        opts = [o for o in opts if o["pieces"] == per_plate]
    if n <= 0 or not opts:
        return []
    # best[k]: (prints, spares, the plate chosen first, pieces of the order on it) for k pieces still to print
    best: list[tuple[int, int, int, int]] = [(0, 0, -1, 0)]
    for k in range(1, n + 1):
        best.append(min((best[k - min(o["pieces"], k)][0] + 1,
                         best[k - min(o["pieces"], k)][1] + o["pieces"] - min(o["pieces"], k), i, min(o["pieces"], k))
                        for i, o in enumerate(opts)))
    out, k = [], n
    while k > 0:
        _prints, _spares, i, take = best[k]
        out.append((opts[i], take))
        k -= take
    return sorted(out, key=lambda x: -x[1])           # full plates first


def max_per_plate(piece_mm: tuple[float, float] | None, bed_mm: tuple[float, float], *,
                  margin: float = EDGE_MARGIN_MM, spacing: float = PART_SPACING_MM, cap: int = MAX_COPIES) -> int | None:
    """About how many copies of one piece fit on a bed (MaxRects, as the farm packs its own plates). None: the
    piece's size is not known."""
    if not piece_mm or piece_mm[0] <= 0 or piece_mm[1] <= 0:
        return None
    bin_ = MaxRectsBin(bed_mm[0], bed_mm[1], margin=margin, spacing=spacing)
    n = 0
    while n < cap and bin_.insert(f"p{n}", piece_mm[0], piece_mm[1]) is not None:
        n += 1
    return n


def plan_summary(n: int, options: list[dict], per_plate: int | None = None) -> dict | None:
    """The plan in numbers: prints, minutes, grams, spare pieces, and each plate used (pieces, how many prints)."""
    plan = plan_plates(n, options, per_plate)
    if not plan:
        return None
    used: dict[int, dict] = {}
    for plate, take in plan:
        u = used.setdefault(id(plate), {"pieces": plate["pieces"], "prints": 0, "units": 0,
                                        "printer_model": plate.get("printer_model")})
        u["prints"] += 1
        u["units"] += take
    return {"prints": len(plan), "minutes": round(sum(p["est_minutes"] for p, _ in plan), 1),
            "grams": round(sum(p["est_grams"] for p, _ in plan), 1),
            "spares": sum(p["pieces"] - take for p, take in plan),
            "plates": sorted(used.values(), key=lambda u: -u["pieces"])}
