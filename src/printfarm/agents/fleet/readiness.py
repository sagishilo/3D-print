"""Can this product print now, and if not, why (pure, tests/test_readiness.py). Catalog's Print button and its
status line ask this; it uses the scheduler's own rules (policy.unfit) so the button and the scheduler always agree.

Three answers:
  ready    a printer can take it now ("Prints now on bambu-a1-mini");
  waits    it would be queued and print after something a person does: load the colour, clear a bed, switch a
           printer on, or a printer finishes ("Waits: load PLA yellow on bambu-a1-mini");
  blocked  no printer you have can print this file as it is: not sliced, sliced for another model, too big, too
           many colours, or switched off. Print is refused with what to fix, instead of a job waiting forever.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from printfarm.agents.fleet.policy import QJob, QPrinter, unfit
from printfarm.hardware import sliced_for

# Why a printer takes no new plate right now (gateway/app/schedule.py why_not, plus "busy"), as a person reads it.
AVAILABILITY = {
    "offline": "it is not connected: switch it on and check its connection",
    "bed": "its bed is not cleared: clear the bed and press Bed cleared",
    "stack": "its plate stack is empty: refill it",
    "calibrating": "it is running a printer check",
    "maintenance": "overdue maintenance blocks it",
    "busy": "it is printing: it starts after the current print",
    "cloud": "it is in Bambu App mode: switch it back to Farm (LAN) in Settings > Printers",
}


@dataclass(frozen=True)
class PrinterNow:
    printer: QPrinter
    why_not: str = ""            # "" = takes a plate now; else a key of AVAILABILITY


@dataclass(frozen=True)
class Readiness:
    state: str                   # ready | waits | blocked
    message: str
    printer_id: str | None = None
    printers: list[dict] = field(default_factory=list)    # per printer: {printer_id, ok, reason}

    def as_dict(self) -> dict:
        return {"state": self.state, "message": self.message, "printer_id": self.printer_id, "printers": self.printers}


def _fits_bed(p: QPrinter, j: QJob) -> bool:
    w, d = p.bed
    return (j.w <= w and j.d <= d) or (j.w <= d and j.d <= w)


def _has(p: QPrinter) -> str:
    return " · ".join(f"{m} {c}" for m, c in p.filaments()) or "nothing"


def check(job: QJob, printers: list[PrinterNow], *, active: bool = True) -> Readiness:
    if not active:
        return Readiness("blocked", "Switched off: switch it on to print it")
    if not printers:
        return Readiness("blocked", "No printer is connected to the farm")
    rows, ready, waiting, needs_colour = [], [], [], []
    for pn in printers:
        p = pn.printer
        reason = None if _fits_bed(p, job) else f"{job.w:.0f} × {job.d:.0f} mm does not fit its {p.bed[0]:.0f} × " \
                                                f"{p.bed[1]:.0f} mm bed"
        reason = reason or unfit(p, job)
        if reason is None:
            if pn.why_not:
                waiting.append(pn)
                reason = AVAILABILITY.get(pn.why_not, pn.why_not)
            else:
                ready.append(pn)
        else:
            # Would it fit with the job's filament loaded? Then loading it is all it takes.
            loaded = replace(p, loaded=(*p.loaded, (job.material, job.color)) if p.loaded else (),
                             material=job.material if not p.loaded else p.material,
                             color=job.color if not p.loaded else p.color)
            if _fits_bed(p, job) and unfit(loaded, job) is None:
                needs_colour.append(pn)
                reason = f"needs {job.material} {job.color} loaded (has {_has(p)})"
        rows.append({"printer_id": p.printer_id, "ok": reason is None, "reason": reason or ""})
    if ready:
        pid = ready[0].printer.printer_id
        return Readiness("ready", f"Prints now on {pid}", pid, rows)
    if waiting:
        pn = waiting[0]
        pid = pn.printer.printer_id
        return Readiness("waits", f"Waits for {pid}: {AVAILABILITY.get(pn.why_not, pn.why_not)}", pid, rows)
    if needs_colour:
        pid = needs_colour[0].printer.printer_id
        return Readiness("waits", f"Waits: load {job.material} {job.color} on {pid} (it has "
                                  f"{_has(needs_colour[0].printer)})", pid, rows)
    # The most useful reason: "not sliced" first, then the printer the file was sliced for, then any.
    target = [r for r, pn in zip(rows, printers, strict=True) if sliced_for(pn.printer.model, job.printer_model)]
    first = next((r["reason"] for r in rows if r["reason"].startswith("not sliced")),
                 (target or rows)[0]["reason"])
    return Readiness("blocked", f"No printer can print this file: {first}", None, rows)


def product_job(p: dict) -> QJob:
    """A catalog product as the job one piece of it becomes (catalog.products row)."""
    return QJob(job_id=f"check-{p['sku']}", order_id="check", material=p["material"], color=p["color"],
                w=float(p["footprint_w"]), d=float(p["footprint_d"]), est_minutes=float(p["est_minutes"]),
                est_grams=float(p["est_grams"]), whole_plate=bool(p["sliced"]), printer_model=p.get("printer_model"),
                filament_count=int(p.get("filament_count") or 1), max_z_mm=p.get("max_z_mm"))
