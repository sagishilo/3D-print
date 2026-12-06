// Print on a product card: one click prints one piece; the line under the button says whether it prints now, what
// it waits for, or why no printer can print it, and then where its job is. English and Hebrew.
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import ProductCard from '@/components/catalog/ProductCard.vue'
import { applyLocale } from '@/i18n'
import type { CatalogProduct, PrintReadiness } from '@/lib/catalog'
import { useCatalog } from '@/stores/catalog'

import { json, on, serve, signedInAs } from './helpers'

beforeEach(() => {
  setActivePinia(createPinia())
  signedInAs()
})
afterEach(() => applyLocale('en'))

const BED: [number, number] = [256, 256]
const SKU = 'CUBE-1'
const ready: PrintReadiness = { state: 'ready', message: 'Prints now on bambu-a1-mini', printer_id: 'bambu-a1-mini', printers: [] }
const product = (over: Partial<CatalogProduct> = {}): CatalogProduct => ({
  sku: SKU, name: 'Test cube', category: 'other', material: 'PLA', color: 'brown', price_agorot: 1000, file_name: 'cube.gcode.3mf',
  sliced: true, printer_model: 'N1', footprint_mm: [20, 20], est_grams: 8, est_minutes: 30, estimated: false, active: true,
  sold_7d: 0, sold_prev_7d: 0, in_production: 0, trend_pct: null, created_at: '', updated_at: '', updated_by: 'admin',
  niche: 'unassigned', tags: [], print: ready, print_job: null, ...over,
})
const card = (p: CatalogProduct) => mount(ProductCard, { props: { product: p, qty: 0, bed: BED }, global: { stubs: { RouterLink: true } } })

describe('the Print button', () => {
  it('ready: one click, and the line says where it prints', async () => {
    const w = card(product())
    const status = w.get(`[data-testid=print-status-${SKU}]`)
    expect(status.text()).toBe('Prints now on bambu-a1-mini')
    expect(status.classes()).toContain('ready')
    const btn = w.get(`[data-testid=print-${SKU}]`)
    expect(btn.attributes('disabled')).toBeUndefined()
    await btn.trigger('click')
    expect(w.emitted('print')).toHaveLength(1)
  })

  it('waits: still printable, and says what it waits for', () => {
    const w = card(product({ color: 'yellow', print: { ...ready, state: 'waits', message: 'Waits: load PLA yellow on bambu-a1-mini (it has PLA brown)' } }))
    expect(w.get(`[data-testid=print-status-${SKU}]`).classes()).toContain('waits')
    expect(w.get(`[data-testid=print-status-${SKU}]`).text()).toContain('load PLA yellow on bambu-a1-mini')
    expect(w.get(`[data-testid=print-${SKU}]`).attributes('disabled')).toBeUndefined()
  })

  it('blocked: the button is off and the reason is right there', () => {
    const why = 'No printer can print this file: not sliced: a real printer prints only a plate sliced for it (Bambu Studio: Export plate sliced file)'
    const w = card(product({ sliced: false, print: { ...ready, state: 'blocked', message: why, printer_id: null } }))
    const btn = w.get(`[data-testid=print-${SKU}]`)
    expect(btn.attributes('disabled')).toBeDefined()
    expect(btn.attributes('title')).toBe(why)
    expect(w.get(`[data-testid=print-status-${SKU}]`).text()).toBe(why)
    expect(w.get(`[data-testid=add-${SKU}]`).attributes('disabled')).toBeDefined()   // no batch of it either
  })

  it('switched off: off, with what to do', () => {
    const w = card(product({ active: false }))
    expect(w.get(`[data-testid=print-${SKU}]`).attributes('disabled')).toBeDefined()
    expect(w.get(`[data-testid=print-status-${SKU}]`).text()).toBe('Switched off: switch it on to print it')
  })

  it('then follows its job: queued with the reason, sending, printing', async () => {
    const waits = { ...ready, state: 'waits' as const, message: 'Waits for bambu-a1-mini: its bed is not cleared: clear the bed and press Bed cleared' }
    const w = card(product({ print: waits, print_job: { order_id: 'stk-1', status: 'queued', printer_id: null, started_at: null } }))
    expect(w.get(`[data-testid=print-status-${SKU}]`).text()).toContain('Waiting:')
    expect(w.get(`[data-testid=print-status-${SKU}]`).text()).toContain('its bed is not cleared')
    await w.setProps({ product: product({ print_job: { order_id: 'stk-1', status: 'scheduled', printer_id: 'bambu-a1-mini', started_at: null } }) })
    expect(w.get(`[data-testid=print-status-${SKU}]`).text()).toContain('Sending to bambu-a1-mini…')
    await w.setProps({ product: product({ print_job: { order_id: 'stk-1', status: 'printing', printer_id: 'bambu-a1-mini', started_at: null } }) })
    expect(w.get(`[data-testid=print-status-${SKU}]`).text()).toContain('Printing on bambu-a1-mini')
  })

  it('a viewer sees the status, but cannot print', () => {
    signedInAs('viewer', 'dana')
    const w = card(product())
    expect(w.get(`[data-testid=print-${SKU}]`).attributes('disabled')).toBeDefined()
    expect(w.get(`[data-testid=print-status-${SKU}]`).text()).toBe('Prints now on bambu-a1-mini')
  })

  it('sends one piece as a stock order', async () => {
    const calls = serve(on('POST', '/api/v1/commands/catalog.batch', () => json(202, { accepted: true, command_id: 'abc' })))
    await useCatalog().printNow(SKU)
    expect(calls[0].body).toEqual({ items: [{ product: 'catalog', sku: SKU, quantity: 1 }], notes: 'Print' })
  })

  it('in Hebrew, right to left', () => {
    applyLocale('he')
    expect(document.documentElement.dir).toBe('rtl')
    const w = card(product({ print_job: { order_id: 'stk-1', status: 'printing', printer_id: 'bambu-a1-mini', started_at: null } }))
    expect(w.get(`[data-testid=print-${SKU}]`).text()).toBe('הדפסה')
    expect(w.get(`[data-testid=print-status-${SKU}]`).text()).toContain('מודפס ב-bambu-a1-mini')
  })
})
