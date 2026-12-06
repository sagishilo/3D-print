// M4: the Print dialog (how many, which colour, pieces in each print, the plan with its spare pieces and the Bambu
// Studio steps for a count without a file), the Products filters and the card's one next step. English and Hebrew.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import PrintDialog from '@/components/catalog/PrintDialog.vue'
import ProductCard from '@/components/catalog/ProductCard.vue'
import { applyLocale } from '@/i18n'
import { type CatalogProduct, isDraft, productFilter } from '@/lib/catalog'
import { clampPerPlate, colourChoices, demand, mixGain, mixPrinters, planUrl, type PrintPlan } from '@/lib/printPlan'
import type { Printer } from '@/lib/types'

import { type Call, json, on, serve, signedInAs } from './helpers'

beforeEach(() => {
  setActivePinia(createPinia())
  signedInAs()
})
afterEach(() => {
  applyLocale('en')
  vi.useRealTimers()
})

const SKU = 'CUBE'
const product = (over: Partial<CatalogProduct> = {}): CatalogProduct => ({
  sku: SKU, name: 'Cube 20mm', category: 'other', material: 'PLA', color: 'blue', price_agorot: 1000, file_name: 'Cube.gcode.3mf',
  sliced: true, printer_model: 'N1', footprint_mm: [80, 20], est_grams: 52, est_minutes: 134, estimated: false, active: true,
  sold_7d: 0, sold_prev_7d: 0, in_production: 0, trend_pct: null, created_at: '', updated_at: '', updated_by: 'admin',
  niche: 'unassigned', tags: [], pieces: 3,
  print: { state: 'ready', message: 'Prints now on bambu-a1-mini', printer_id: 'bambu-a1-mini', printers: [] }, print_job: null, ...over,
})
const printer = (over: Partial<Printer>): Printer => ({
  id: 'bambu-a1', vendor: 'bambu', protocol: 'bambu', model: 'a1', simulated: false, bed_mm: [256, 256], nozzle_mm: 0.4,
  material: 'PLA', color: 'black', online: true, busy: false, bed_clear: true, updated_at: '', state: null, camera: false, ...over,
})

function plan(quantity: number, perPlate: number | null): PrintPlan {
  const prepared = [1, 3]
  const has = perPlate === null || prepared.includes(perPlate)
  const per = has && perPlate ? perPlate : 3
  const prints = Math.ceil(quantity / per)
  return {
    sku: SKU, quantity, per_plate: perPlate, piece_mm: [20, 20], prepared, has_per_plate: has, max: 49,
    printers: [{ printer_id: 'bambu-a1-mini', model: 'a1-mini', max: 49 }],
    plan: { prints, minutes: prints * 134, grams: prints * 52.35, spares: prints * per - quantity,
      plates: [{ pieces: per, prints, units: quantity, printer_model: 'N1' }] },
    studio_file: `${SKU}.gcode.3mf`,
  }
}

let mixPlate = true
function stack(): Call[] {
  mixPlate = true
  return serve(
    on('GET', /\/catalog\/products\/CUBE\/plan/, (c) => {
      const q = new URL(c.url, 'https://x').searchParams
      const p = plan(Number(q.get('quantity')), q.get('per_plate') ? Number(q.get('per_plate')) : null)
      if (q.get('colors')) {
        p.mix = { choice: mixPlate ? 'mixed' : 'separate', separate: { prints: 4, minutes: 160, grams: 72, spares: 0 },
          mixed: mixPlate ? { prints: 1, minutes: 150, grams: 80, spares: 0, rounds: 1, pieces: 4, colours: { 1: 'blue', 2: 'red' } } : null,
          plates: mixPlate ? [2] : [] }
      }
      return json(200, p)
    }),
    on('GET', '/api/v1/printers', () => json(200, { printers: [
      printer({ id: 'bambu-a1', ams_slots: 4, ams_filaments: ['PLA black', 'PLA red', 'PETG white', 'PLA blue'] }),
      printer({ id: 'bambu-a1-mini', model: 'a1-mini', bed_mm: [180, 180], color: 'yellow' }),
    ] })),
    on('POST', '/api/v1/commands/catalog.batch', () => json(202, { accepted: true, command_id: 'c1' })),
  )
}

async function dialog(p = product()) {
  vi.useFakeTimers()
  const w = mount(PrintDialog, { props: { product: p }, attachTo: document.body })
  await vi.advanceTimersByTimeAsync(10)
  await flushPromises()
  return w
}
async function settle() {
  await vi.advanceTimersByTimeAsync(300)
  await flushPromises()
}

describe('the plan in the browser', () => {
  it('colours of the same material loaded on a printer, the product’s own first', () => {
    const printers = [printer({ ams_slots: 4, ams_filaments: ['PLA black', 'PLA red', 'PETG white', 'PLA blue'] }),
      printer({ id: 'm', color: 'yellow' })]
    expect(colourChoices({ material: 'PLA', color: 'blue' }, printers)).toEqual(['blue', 'black', 'red', 'yellow'])
    expect(colourChoices({ material: 'PETG', color: 'white' }, printers)).toEqual(['white'])
  })

  it('a typed count is whole and at most what fits', () => {
    expect(clampPerPlate(7.6, 49)).toBe(7)
    expect(clampPerPlate(80, 49)).toBe(49)
    expect(clampPerPlate(0, 49)).toBeNull()
    expect(clampPerPlate(Number.NaN, null)).toBeNull()
    expect(planUrl('CUBE', 99, 3)).toBe('/api/v1/catalog/products/CUBE/plan?quantity=50&per_plate=3')
  })

  it('the filters: a draft needs your input, an unsliced model needs preparing', () => {
    const draft = { active: false, price_agorot: 0, sliced: true }
    expect(isDraft(draft)).toBe(true)
    expect([productFilter(draft, 'ready'), productFilter(draft, 'input'), productFilter(draft, 'preparing')]).toEqual([false, true, false])
    const model = { active: true, price_agorot: 900, sliced: false }
    expect([productFilter(model, 'ready'), productFilter(model, 'input'), productFilter(model, 'preparing')]).toEqual([false, false, true])
  })
})

describe('the Print dialog', () => {
  it('4 pieces: 2 prints of 3, 2 spares to the shelf; then 3 per print sent with the order', async () => {
    const calls = stack()
    const w = await dialog()
    await w.get('[data-testid=pd-qty]').setValue(4)
    await settle()
    expect(w.get('[data-testid=pd-summary]').text()).toContain('2 prints · about 4 h 28 m · 105 g PLA blue')
    expect(w.get('[data-testid=pd-spares]').text()).toBe('2 spare pieces go to the shelf')
    expect(w.get('[data-testid=pd-max]').text()).toBe('About 49 fit on bambu-a1-mini.')
    expect(w.find('[data-testid=pd-per-1]').exists() && w.find('[data-testid=pd-per-3]').exists()).toBe(true)
    await w.get('[data-testid=pd-color]').setValue('red')
    expect(w.get('[data-testid=pd-ready]').text()).toBe('Waits for a printer with PLA red loaded.')
    await w.get('[data-testid=pd-per-3]').setValue(true)
    await settle()
    expect(w.get('[data-testid=pd-print]').text()).toBe('Add 4 to the waiting list')
    await w.get('form').trigger('submit')
    await flushPromises()
    const sent = calls.find((c) => c.method === 'POST')
    expect(sent?.body).toEqual({ items: [{ product: 'catalog', sku: SKU, quantity: 4, color: 'red', per_plate: 3 }], notes: 'Print' })
    expect(w.emitted('close')).toHaveLength(1)
    w.unmount()
  })

  it('a count without its file: the Bambu Studio steps, with the file name', async () => {
    stack()
    const w = await dialog()
    expect(w.find('[data-testid=pd-studio-steps]').exists()).toBe(false)
    await w.get('[data-testid=pd-per-other]').setValue(true)
    await w.get('[data-testid=pd-per-other-n]').setValue(6)
    await settle()
    const steps = w.get('[data-testid=pd-studio-steps]').text()
    expect(steps).toContain('No file with 6 pieces per print yet')
    expect(steps).toContain('Clone and type 5 in Number of copies (6 pieces in all)')
    expect(steps).toContain('named CUBE.gcode.3mf')
    expect(w.get('[data-testid=pd-print]').text()).toBe('Print 1')
    w.unmount()
  })

  it('in Hebrew', async () => {
    applyLocale('he')
    stack()
    const w = await dialog()
    await w.get('[data-testid=pd-qty]').setValue(2)
    await settle()
    expect(w.get('#pd-title').text()).toBe('הדפסת Cube 20mm')
    expect(w.get('[data-testid=pd-spares]').text()).toBe('חלק עודף אחד הולך למדף')
    expect(w.get('[data-testid=pd-print]').text()).toBe('הדפסת 2')
    w.unmount()
  })
})

describe('the card’s next step', () => {
  const card = (p: CatalogProduct) => mount(ProductCard, { props: { product: p, qty: 0, bed: [256, 256] }, global: { stubs: { RouterLink: true } } })

  it('a draft: add a name and price, Finish opens the editor', async () => {
    const w = card(product({ active: false, price_agorot: 0 }))
    expect(w.get(`[data-testid=next-${SKU}]`).text()).toContain('Draft · add a name and price')
    await w.get(`[data-testid=finish-${SKU}]`).trigger('click')
    expect(w.emitted('edit')).toHaveLength(1)
  })

  it('a model that needs preparing: how to, with the file name', async () => {
    const w = card(product({ sliced: false }))
    await w.get(`[data-testid=howto-${SKU}]`).trigger('click')
    expect(w.get(`[data-testid=next-${SKU}]`).text()).toContain('Export plate sliced file into the farm’s folder with the name CUBE.gcode.3mf')
  })

  it('ready: no next step', () => {
    expect(card(product()).find(`[data-testid=next-${SKU}]`).exists()).toBe(false)
  })
})

describe('several colours (M5)', () => {
  it('the pieces per colour, the printers that can mix them, and what mixing gains', () => {
    expect(demand([{ colour: 'blue', qty: 2 }, { colour: 'red', qty: 1 }, { colour: 'blue', qty: 1 }, { colour: 'red', qty: 0 }]))
      .toEqual({ blue: 3, red: 1 })
    const a1 = printer({ ams_slots: 4, ams_filaments: ['PLA black', 'PLA red', 'PETG white', 'PLA blue'] })
    const mini = printer({ id: 'mini', color: 'red' })
    expect(mixPrinters('PLA', ['red', 'blue'], [a1, mini]).map((p) => p.id)).toEqual(['bambu-a1'])
    expect(mixPrinters('PLA', ['red', 'white'], [a1, mini])).toEqual([])          // white is PETG there
    expect(mixGain({ prints: 4, minutes: 160, grams: 72, spares: 0 }, { prints: 1, minutes: 150, grams: 80, spares: 0 }))
      .toEqual({ minutes: 40, grams: 8 })
    expect(planUrl('CUBE', 3, null, { blue: 2, red: 1 })).toBe('/api/v1/catalog/products/CUBE/plan?quantity=3&colors=blue%3A2%2Cred%3A1')
  })

  it('2 blue + 2 red mixed on the A1: one print, 40 min sooner, 8 g more; sent as two lines that may mix', async () => {
    const calls = stack()
    const w = await dialog()
    await w.get('[data-testid=pd-qty]').setValue(2)
    await w.get('[data-testid=pd-add-colour]').trigger('click')
    await w.get('[data-testid=pd-color-1]').setValue('red')
    await w.get('[data-testid=pd-qty-1]').setValue(2)
    await settle()
    expect(w.get('[data-testid=pd-summary]').text()).toContain('4 prints')            // apart until mixing is ticked
    expect(w.get('[data-testid=pd-mix-section]').text()).toContain('On bambu-a1')
    await w.get('[data-testid=pd-mix]').setValue(true)
    await settle()
    expect(w.get('[data-testid=pd-mix-why]').text()).toBe('Mixed is faster: one print instead of 4, about 40 m sooner, 8 g more filament.')
    expect(w.get('[data-testid=pd-summary]').text()).toContain('one print · about 2 h 30 m · 80 g PLA')
    expect(w.get('[data-testid=pd-ready]').text()).toBe('Each colour goes to a printer with it loaded.')
    expect(w.get('[data-testid=pd-print]').text()).toBe('Add 4 to the waiting list')
    await w.get('form').trigger('submit')
    await flushPromises()
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ items: [
      { product: 'catalog', sku: SKU, quantity: 2, color: 'blue', mix: true },
      { product: 'catalog', sku: SKU, quantity: 2, color: 'red', mix: true }], notes: 'Print' })
    w.unmount()
  })

  it('no mix plate yet: the Bambu Studio steps with the waste-saving settings', async () => {
    stack()
    mixPlate = false
    const w = await dialog()
    await w.get('[data-testid=pd-add-colour]').trigger('click')
    await w.get('[data-testid=pd-color-1]').setValue('red')
    await w.get('[data-testid=pd-mix]').setValue(true)
    await settle()
    const steps = w.get('[data-testid=pd-mix-steps]').text()
    expect(steps).toContain('Change filament')
    expect(steps).toContain('By object')
    expect(steps).toContain('named CUBE.gcode.3mf')
    w.unmount()
  })

  it('a colour no filament box has: no mixing, each colour apart', async () => {
    stack()
    const w = await dialog()
    await w.get('[data-testid=pd-add-colour]').trigger('click')
    await w.get('[data-testid=pd-color-1]').setValue('yellow')                       // only on the mini's spool
    await settle()
    expect(w.find('[data-testid=pd-mix]').exists()).toBe(false)
    expect(w.get('[data-testid=pd-mix-off]').text()).toContain('load them all in a printer’s filament box')
    w.unmount()
  })

  it('in Hebrew', async () => {
    applyLocale('he')
    stack()
    const w = await dialog()
    await w.get('[data-testid=pd-add-colour]').trigger('click')
    await w.get('[data-testid=pd-color-1]').setValue('red')
    await w.get('[data-testid=pd-mix]').setValue(true)
    await settle()
    expect(w.get('[data-testid=pd-mix-section]').text()).toContain('ערבוב צבעים בהדפסה אחת')
    expect(w.get('[data-testid=pd-mix-why]').text()).toContain('ערבוב מהיר יותר')
    w.unmount()
  })
})
