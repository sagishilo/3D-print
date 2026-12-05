// Instant Catalog logic without UI: types of the gateway's catalog API (gateway/app/catalog.py), the batch the
// operator is building, and formatters for cards and the batch bar.

export interface CatalogProduct {
  sku: string
  name: string
  category: string
  material: string
  color: string
  price_agorot: number
  file_name: string
  sliced: boolean
  printer_model: string | null
  footprint_mm: [number, number]
  est_grams: number
  est_minutes: number
  estimated: boolean // grams and minutes typed in, not from a slicer
  active: boolean
  sold_7d: number
  sold_prev_7d: number
  in_production: number
  trend_pct: number | null
  created_at: string
  updated_at: string
  updated_by: string
  niche: string // the main niche (lib/niches.ts)
  tags: string[] // extra niches
  post_minutes?: number // finishing labour per piece (Wave 1 / M5)
  on_shelf?: number // finished pieces free on the shelf (Wave 1 / M4)
  pieces?: number // pieces one print of the sliced template makes (3 cubes on the plate = 3)
  image_url?: string | null // the product picture (the 3MF's preview or an uploaded one), versioned: cache it freely
  image_source?: '3mf' | 'upload' | null
  // where it comes from (contracts/sources.py): its model page, designer and licence, and what the licence allows
  source_url?: string | null
  source_site?: string | null
  source_id?: string | null
  designer?: string
  licence?: string
  licence_status?: LicenceStatus
  licence_label?: string
  trademarks?: string[] // brand words in its name: a file licence is no brand licence
  rights_confirmed_by?: string | null
  print?: PrintReadiness // can one piece print now, and if not, why (gateway: fleet/readiness.py)
  print_job?: PrintJob | null // the newest open job of this SKU
  plates?: import('./printPlan').ProductPlate[] // its prepared plates: one per number of pieces in each print (M4)
}

export interface PrintReadiness {
  state: 'ready' | 'waits' | 'blocked'
  message: string // the server's sentence ("Prints now on bambu-a1-mini"); Hebrew through the dictionary
  printer_id: string | null
  printers: { printer_id: string; ok: boolean; reason: string }[]
}

/** The folder on this PC that docker-compose.yml mounts as the watched Bambu Studio folder (imports/sliced). */
export const STUDIO_FOLDER = ['C:', 'dev', '3D_Printer', 'imports', 'sliced'].join('\\')

/** GET /catalog/studio: Bambu Studio on this PC (printfarm/studio.py). */
export interface StudioState {
  watch_folder: string
  connected: boolean // its presets were found (the folders are mounted)
  presets_at: string | null
  printers: { name: string; model: string; nozzle_mm: number | null; bed_mm: [number, number] | null; max_z_mm: number | null; user: boolean }[]
  filaments: { name: string; models: string[]; type: string; vendor: string; cost_per_kg: number | null; density: number | null; nozzle_temp: number | null; colour: string; user: boolean }[]
  imports: {
    sha256: string
    file_name: string
    bytes: number
    sku: string | null
    action: 'added' | 'updated' | 'skipped' | 'failed'
    message: string
    details: { printer_model?: string | null; filament?: string; grams?: number | null; minutes?: number | null; pieces?: number; max_z_mm?: number | null }
    seen_at: string
  }[]
}

export interface PrintJob {
  order_id: string
  status: 'queued' | 'scheduled' | 'printing'
  printer_id: string | null
  started_at: string | null
}

export type LicenceStatus = 'commercial' | 'non_commercial' | 'unknown'

/** What a 3MF says about its design (MakerWorld, Bambu Studio). */
export interface DesignMeta {
  title: string
  designer: string
  licence: string
  origin: string
  design_id: string
  licence_status: LicenceStatus
  licence_label: string
  trademarks: string[]
}

/** GET /catalog/link: the model page a link points at, and the details a site with a public API gave. */
export interface LinkInfo {
  site: string
  site_name: string
  model_id: string
  url: string
  note: string
  lookup: null | {
    title: string
    designer: string
    licence: string
    image_url: string
    files: string[]
    has_3mf: boolean
    mode: string
    licence_status: LicenceStatus
    licence_label: string
    trademarks: string[]
  }
}

// The same rules as contracts/sources.py licence_check (tests/catalog-source.spec.ts and tests/test_sources.py use
// the same cases): may prints made from this file be sold, as far as its licence text says.
const RULES: [RegExp, LicenceStatus][] = [
  [/\bstandard digital file\b/, 'non_commercial'],
  [/\bexclusive\b/, 'non_commercial'],
  [/\bpersonal use\b|\bnon commercial\b|\bnoncommercial\b/, 'non_commercial'],
  [/\b(cc )?by nc( nd| sa)?\b|\bcreative commons attribution non ?commercial\b/, 'non_commercial'],
  [/\bcommercial (licen[cs]e|use allowed|membership)\b/, 'commercial'],
  [/\bcc0\b|\bpublic domain\b|\bcc zero\b/, 'commercial'],
  [/\b(cc )?by nd\b/, 'commercial'],
  [/\b(cc )?by sa\b/, 'commercial'],
  [/^(cc )?by( \d(\s?\d)?)?$|\bcreative commons attribution\b(?! non)/, 'commercial'],
  [/\bgpl\b|\blgpl\b|\bbsd\b|\bmit\b/, 'commercial'],
]

export function licenceStatus(text: string | null | undefined): LicenceStatus {
  const t = (text ?? '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()
  if (!t) return 'unknown'
  return RULES.find(([re]) => re.test(t))?.[1] ?? 'unknown'
}

/** What still refers to a SKU (GET /catalog/products/{sku}/references); ``blocked``: why it cannot be deleted. */
export interface ProductReferences {
  orders: number
  stock: number
  store_maps: number
  blocked: string | null
}

export interface ImageUpload {
  image_upload: string // SHA-256 in the uploads bucket, for catalog.upsert
  type: string
  bytes: number
}

export const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/webp']
export const MAX_IMAGE_BYTES = 2 * 1024 * 1024

export interface ThreeMfInfo {
  sliced: boolean
  plates: number
  objects: number
  footprint_mm: [number, number] | null
  est_grams: number | null
  est_minutes: number | null
  printer_model: string | null
  filament: string | null
  warnings: string[]
  design?: DesignMeta | null
  pieces?: number // copies of the product on the sliced plate
  max_z_mm?: number | null
}

export interface Upload {
  upload: string // SHA-256, the name in the uploads object store
  name: string
  bytes: number
  info: ThreeMfInfo
}

export interface MaterialNeed {
  material: string
  color: string
  need_grams: number
  available_grams: number
  short_grams: number
}

export interface BatchEstimate {
  skus: number
  pieces: number
  plates: number
  minutes: number
  grams: number
  bed_mm: [number, number]
  too_big: string[]
  materials: MaterialNeed[]
  unsliced: string[]
}

export const SORTS = [
  { key: 'demand', label: '7-day demand' },
  { key: 'newest', label: 'Newest' },
  { key: 'name', label: 'Name' },
  { key: 'price', label: 'Price' },
] as const
export type Sort = (typeof SORTS)[number]['key']

export const CATEGORY_LABEL: Record<string, string> = {
  stands: 'Card stands',
  displays: 'Slab displays',
  storage: 'Storage',
  home: 'Home',
  gifts: 'Gifts',
  kids: 'Kids',
  seasonal: 'Seasonal',
  other: 'Other',
}

/** Print time from minutes: "3 h 10 m", "42 m". */
export function minutes(m: number | null | undefined): string {
  if (m == null || !Number.isFinite(m)) return '—'
  const total = Math.max(0, Math.round(m))
  const h = Math.floor(total / 60)
  const rest = total % 60
  return h ? `${h} h ${String(rest).padStart(2, '0')} m` : `${rest} m`
}

/** "+64%", "−6%", "new" (sold this week, nothing the week before), "" (no sales at all). */
export function trendLabel(p: Pick<CatalogProduct, 'trend_pct' | 'sold_7d'>): string {
  if (p.trend_pct === null) return p.sold_7d > 0 ? 'new' : ''
  if (p.trend_pct === 0) return '±0%'
  return `${p.trend_pct > 0 ? '+' : '−'}${Math.abs(Math.round(p.trend_pct))}%`
}

export type Batch = Record<string, number> // sku -> pieces

export function batchItems(batch: Batch): string[] {
  return Object.entries(batch)
    .filter(([, n]) => n > 0)
    .map(([sku, n]) => `${sku}:${n}`)
}

export function estimateUrl(batch: Batch): string {
  return `/api/v1/catalog/estimate?${batchItems(batch).map((i) => `items=${encodeURIComponent(i)}`).join('&')}`
}

/** "STD-SLAB-5T × 4 · STD-SLAB-1E × 8" */
export function batchLine(batch: Batch): string {
  return Object.entries(batch)
    .filter(([, n]) => n > 0)
    .map(([sku, n]) => `${sku} × ${n}`)
    .join(' · ')
}

/** "3 plates · 9 h 40 m · 640 g" */
export function estimateLine(e: BatchEstimate): string {
  return `${e.plates} plate${e.plates === 1 ? '' : 's'} · ${minutes(e.minutes)} · ${Math.round(e.grams)} g`
}

/** "PLA black short by 330 g" for every filament the batch would run out of. */
export function shortages(e: BatchEstimate): string[] {
  return e.materials.filter((m) => m.short_grams > 0).map((m) => `${m.material} ${m.color} short by ${Math.round(m.short_grams)} g`)
}

/** SKU rules of contracts/catalog.py, for the form. */
export function skuError(sku: string): string | null {
  if (!sku) return 'the SKU is missing'
  return /^[A-Z0-9][A-Z0-9-]{1,31}$/.test(sku) ? null : 'a SKU is 2-32 capitals, digits and dashes (e.g. STD-SLAB-1E)'
}

/** A file name to a SKU suggestion: "slab easel v2.3mf" -> "SLAB-EASEL-V2". */
export function skuFromName(name: string): string {
  return name
    .replace(/\.(gcode\.)?3mf$/i, '')
    .toUpperCase()
    .replace(/[^A-Z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 32)
}

// Products › filter chips (M4): All · Ready to print · Needs your input · Needs preparing.
export type ProductFilter = 'all' | 'ready' | 'input' | 'preparing'
export const PRODUCT_FILTERS: { key: ProductFilter; label: string }[] = [
  { key: 'all', label: 'products.all' },
  { key: 'ready', label: 'products.ready' },
  { key: 'input', label: 'products.needsInput' },
  { key: 'preparing', label: 'products.needsPreparing' },
]

/** A draft: new from Bambu Studio or an upload, switched off and without a price yet. */
export const isDraft = (p: Pick<CatalogProduct, 'active' | 'price_agorot'>) => !p.active && !p.price_agorot

export function productFilter(p: Pick<CatalogProduct, 'active' | 'price_agorot' | 'sliced'>, f: ProductFilter): boolean {
  if (f === 'ready') return p.active && p.sliced
  if (f === 'input') return !p.active || !p.price_agorot
  if (f === 'preparing') return !p.sliced
  return true
}
