"""Pieces per print (M4 of the simplicity redesign), pure: how an order of N pieces is printed with a product's
prepared plates (catalog.product_plates), and how many copies of one piece fit on a printer's bed. The coordinator's
saga plans the prints; the Print dialog (gateway/app/catalog.py) shows the same plan and the maximum per bed."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from printfarm.agents.fleet.packing import MaxRectsBin

EDGE_MARGIN_MM = 5.0        # fleet.toml [fleet] edge_margin_mm / part_spacing_mm (the defaults): an estimate, Bambu
PART_SPACING_MM = 4.0       # Studio's own arrange may fit a little more or less
MAX_COPIES = 100
PRINT_OVERHEAD_MIN = 10.0   # each print also heats up and waits for its bed to be cleared: mixing saves this


def _fc(o: dict) -> int:
    return int(o.get("filament_count") or 1)


def single_colour(options: Iterable[dict]) -> list[dict]:
    """The plates that print the product in one colour scheme: those with its fewest filaments (a product that is
    itself two-coloured has only two-filament plates). Plates with more are colour mixes (M5), not for one colour."""
    opts = list(options)
    base = min((_fc(o) for o in opts), default=1)
    return [o for o in opts if _fc(o) == base]


def mix_slots(plate: dict) -> dict[int, int] | None:
    """A plate of single-colour pieces in several colours (Bambu Studio: each copy given its own filament): pieces per
    slicer filament id, e.g. {1: 2, 2: 2}. None when it is not one (one filament, or a piece that is several colours,
    or the file does not say which piece is which colour)."""
    pf = [int(f) for f in plate.get("piece_filaments") or []]
    if _fc(plate) < 2 or not pf or 0 in pf or len(pf) != int(plate.get("pieces") or 0) or len(set(pf)) < 2:
        return None
    return dict(Counter(pf))


def plan_plates(n: int, options: list[dict], per_plate: int | None = None) -> list[tuple[dict, int]]:
    """How to print ``n`` pieces with a product's prepared plates: [(plate, pieces of the order on it)], the fewest
    prints first, then the fewest spare pieces (pure; tests/test_plates.py). ``per_plate``: only plates with that
    many pieces, when one exists (the Print dialog's choice)."""
    opts = single_colour(o for o in options if int(o.get("pieces") or 0) >= 1 and mix_slots(o) is None)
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


def _score(prints: int, minutes: float) -> float:
    return minutes + PRINT_OVERHEAD_MIN * prints


def _separate(demand: dict[str, int], singles: list[dict], per_plate: int | None) -> dict | None:
    by: dict[str, list[tuple[dict, int]]] = {}
    for colour, n in demand.items():
        if n <= 0:
            continue
        plan = plan_plates(n, singles, per_plate)
        if not plan:
            return None
        by[colour] = plan
    flat = [x for plan in by.values() for x in plan]
    return {"prints": len(flat), "minutes": round(sum(p["est_minutes"] for p, _ in flat), 1),
            "grams": round(sum(p["est_grams"] for p, _ in flat), 1),
            "spares": sum(p["pieces"] - t for p, t in flat), "by_colour": by}


def plan_mix(demand: dict[str, int], options: list[dict], per_plate: int | None = None) -> dict:
    """M5: pieces in several colours (``demand``: colour -> pieces). Either separate one-colour prints, or rounds of a
    prepared colour-mix plate (each of its filaments given one of the colours, on an AMS) with the rest printed
    separately. Compared on time (print time plus a heat-up and a bed-clear per print) and filament (the slicer's
    grams); the faster wins, then the lighter. Returns {"separate", "mixed", "choice"}; a plan is None when it cannot
    be done with the prepared plates."""
    demand = {c: n for c, n in demand.items() if n > 0}
    singles = single_colour(o for o in options if int(o.get("pieces") or 0) >= 1 and mix_slots(o) is None)
    separate = _separate(demand, singles, per_plate) if singles else None
    best: dict | None = None
    for plate in options:
        slots = mix_slots(plate)
        if not slots or len(slots) > len(demand):
            continue
        colours = sorted(demand, key=lambda c: (-demand[c], c))[:len(slots)]
        fids = sorted(slots, key=lambda f: (-slots[f], f))
        assign = dict(zip(fids, colours, strict=True))              # filament id -> colour
        for rounds in range(1, max(-(-demand[assign[f]] // slots[f]) for f in fids) + 1):
            rest = dict(demand)
            spare_by: dict[str, int] = {}
            for f in fids:
                made = rounds * slots[f]
                c = assign[f]
                spare_by[c] = spare_by.get(c, 0) + max(0, made - rest[c])
                rest[c] = max(0, rest[c] - made)
            tail = _separate(rest, singles, per_plate) if any(rest.values()) else {
                "prints": 0, "minutes": 0.0, "grams": 0.0, "spares": 0, "by_colour": {}}
            if tail is None:
                continue
            cand = {"prints": rounds + tail["prints"],
                    "minutes": round(rounds * plate["est_minutes"] + tail["minutes"], 1),
                    "grams": round(rounds * plate["est_grams"] + tail["grams"], 1),
                    "spares": sum(spare_by.values()) + tail["spares"], "plate": plate, "rounds": rounds,
                    "assign": assign, "slots": slots, "spare_by_colour": spare_by, "rest": tail["by_colour"]}
            if best is None or (_score(cand["prints"], cand["minutes"]), cand["grams"], cand["spares"]) < (
                    _score(best["prints"], best["minutes"]), best["grams"], best["spares"]):
                best = cand
    if best is None:
        choice = "separate"
    elif separate is None:
        choice = "mixed"
    else:
        choice = "mixed" if (_score(best["prints"], best["minutes"]), best["grams"]) < (
            _score(separate["prints"], separate["minutes"]), separate["grams"]) else "separate"
    return {"separate": separate, "mixed": best, "choice": choice}
