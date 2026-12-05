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
}

export const MAX_QUANTITY = 50

export function planUrl(sku: string, quantity: number, perPlate: number | null): string {
  const q = new URLSearchParams({ quantity: String(Math.min(MAX_QUANTITY, Math.max(1, Math.floor(quantity) || 1))) })
  if (perPlate) q.set('per_plate', String(perPlate))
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
