// The Print dialog without UI (M4): GET /catalog/products/{sku}/plan (gateway/app/catalog.py print_plan), the
// colours a product can be printed in (the same material, loaded on a printer now), and the pieces-per-print choices.
import { splitFilament } from './colors'
import type { CatalogProduct } from './catalog'
import type { Printer } from './types'

/** One prepared plate of a product: a sliced file that makes `pieces` pieces in one print. */
export interface ProductPlate {
  pieces: number
  printer_model: string | null
  filament_count: number
  colors: string[]
  est_grams: number
  est_minutes: number
  max_z_mm: number | null
  footprint_mm: [number, number]
  piece_mm: [number, number] | null
  file_name: string
  created_at: string | null
  piece_filaments?: number[] // M5: the filament of each piece (0: several); several single-colour pieces = a colour mix
}

export interface MixNumbers {
  prints: number
  minutes: number
  grams: number
  spares: number
}

/** M5: separate one-colour prints against a prepared colour-mix plate, for pieces in several colours. */
export interface MixPlan {
  choice: 'mixed' | 'separate'
  separate: MixNumbers | null
  mixed: (MixNumbers & { rounds: number; pieces: number; colours: Record<string, string> }) | null
  plates: number[] // how many colours the prepared mix plates have
}

export interface PlanInNumbers {
  prints: number
  minutes: number
  grams: number
  spares: number // pieces printed beyond the order: they go to the shelf when the order passes its check
  plates: { pieces: number; prints: number; units: number; printer_model: string | null }[]
}

export interface PrintPlan {
  sku: string
  quantity: number
  per_plate: number | null
  piece_mm: [number, number] | null
  prepared: number[] // the pieces-per-print counts that have a prepared file
  has_per_plate: boolean // false: the chosen count has no file yet (Bambu Studio steps)
  max: number | null // about how many pieces fit on the largest bed that can print it
  printers: { printer_id: string; model: string | null; max: number | null }[]
  plan: PlanInNumbers | null
  studio_file: string // the name to export the new plate as ("CUBE.gcode.3mf")
  mix?: MixPlan | null // several colours asked for
}

export const MAX_QUANTITY = 50

export function planUrl(sku: string, quantity: number, perPlate: number | null, colours: Record<string, number> = {}): string {
  const q = new URLSearchParams({ quantity: String(Math.min(MAX_QUANTITY, Math.max(1, Math.floor(quantity) || 1))) })
  if (perPlate) q.set('per_plate', String(perPlate))
  const several = Object.entries(colours).filter(([, n]) => n > 0)
  if (several.length > 1) q.set('colors', several.map(([c, n]) => `${c}:${n}`).join(','))
  return `/api/v1/catalog/products/${encodeURIComponent(sku)}/plan?${q}`
}

/** The colours it can print in now: the product's own first, then every other colour of its material loaded on a
 *  printer (a job only goes to a printer loaded with its colour). */
export function colourChoices(product: Pick<CatalogProduct, 'material' | 'color'>, printers: Printer[]): string[] {
  const material = product.material.trim().toLowerCase()
  const out = [product.color]
  for (const p of printers) {
    const loaded = (p.ams_slots ?? 0) > 0 ? (p.ams_filaments ?? []).map(splitFilament) : [{ material: p.material ?? '', color: p.color ?? '' }]
    for (const f of loaded) {
      if (f.color && f.material.trim().toLowerCase() === material && !out.includes(f.color)) out.push(f.color)
    }
  }
  return out.filter(Boolean)
}

/** Pieces per print to offer: the prepared counts. "Let the farm choose" is null (the fewest prints, then the fewest
 *  spares); another number is typed in, up to the maximum that fits. */
export function perPlateOptions(plan: Pick<PrintPlan, 'prepared'>): number[] {
  return [...plan.prepared].sort((a, b) => a - b)
}

/** A typed pieces-per-print count: whole, at least 1, at most the maximum that fits (when known). */
export function clampPerPlate(n: number, max: number | null): number | null {
  if (!Number.isFinite(n) || n < 1) return null
  const whole = Math.floor(n)
  return max ? Math.min(whole, max) : Math.min(whole, 500)
}


/** The name to export a product's plate as in Bambu Studio: the farm adds a file of that name to the product. */
export const studioFile = (sku: string) => sku + '.gcode.3mf'

/** Pieces per colour from the dialog's rows (a colour chosen twice counts once, summed). */
export function demand(rows: { colour: string; qty: number }[]): Record<string, number> {
  const out: Record<string, number> = {}
  for (const r of rows) {
    const n = Math.max(0, Math.floor(Number(r.qty)) || 0)
    if (r.colour && n) out[r.colour] = (out[r.colour] ?? 0) + n
  }
  return out
}

/** The printers with a filament box (AMS) that have every one of these colours of the material loaded now: where a
 *  colour-mix print can go (M5). */
export function mixPrinters(material: string, colours: string[], printers: Printer[]): Printer[] {
  const m = material.trim().toLowerCase()
  return printers.filter((p) => {
    if (!(p.ams_slots ?? 0)) return false
    const loaded = (p.ams_filaments ?? []).map(splitFilament).filter((f) => f.material.trim().toLowerCase() === m).map((f) => f.color)
    return colours.every((c) => loaded.includes(c))
  })
}

/** Minutes each print adds on top of its print time (heat-up, clearing the bed): printfarm/plates.py
 *  PRINT_OVERHEAD_MIN, the same number the farm decides with. */
export const PRINT_OVERHEAD_MIN = 10

/** How much sooner (minutes, overhead included) and how many grams more the mixed plan is than the separate one. */
export function mixGain(separate: MixNumbers, mixed: MixNumbers): { minutes: number; grams: number } {
  const time = (n: MixNumbers) => n.minutes + PRINT_OVERHEAD_MIN * n.prints
  return { minutes: Math.round(time(separate) - time(mixed)), grams: Math.round(mixed.grams - separate.grams) }
}
