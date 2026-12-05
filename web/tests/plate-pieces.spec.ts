// Pieces per print: a sliced plate with several copies of the product (Bambu Studio's plate export) says how many
// pieces one print makes, on the product card, in the import's file details and in the Bambu Studio list, in English
// and in Hebrew.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import ProductCard from '@/components/catalog/ProductCard.vue'
import StudioDialog from '@/components/catalog/StudioDialog.vue'
import { applyLocale } from '@/i18n'
import type { CatalogProduct, StudioState } from '@/lib/catalog'

import { json, on, serve, signedInAs } from './helpers'

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  signedInAs()
})
afterEach(() => {
  vi.unstubAllGlobals()
  applyLocale('en')
})

const BED: [number, number] = [256, 256]
const product = (over: Partial<CatalogProduct> = {}): CatalogProduct => ({
  sku: 'SLIME-CUBE', name: 'Slime cube', category: 'toys', material: 'PLA', color: 'blue', price_agorot: 1200,
  file_name: 'Mini_Slime_Fluid_Cube_Square.gcode.3mf', sliced: true, printer_model: 'N1', footprint_mm: [120, 129.5],
  est_grams: 52.4, est_minutes: 133.6, estimated: false, active: false, sold_7d: 0, sold_prev_7d: 0, in_production: 0,
  trend_pct: null, niche: 'kids', tags: [], created_at: '2026-12-05T00:00:00Z', updated_at: '2026-12-05T00:00:00Z',
  updated_by: 'bambu-studio', pieces: 3, ...over,
})

describe('pieces per print', () => {
  it('the card says how many pieces one print makes, only when it is more than one', () => {
    const w = mount(ProductCard, { props: { product: product(), qty: 0, bed: BED } })
    expect(w.get('[data-testid=pieces-SLIME-CUBE]').text()).toBe('3 pieces per print')
    expect(mount(ProductCard, { props: { product: product({ pieces: 1 }), qty: 0, bed: BED } })
      .find('[data-testid=pieces-SLIME-CUBE]').exists()).toBe(false)
    expect(mount(ProductCard, { props: { product: product({ pieces: undefined }), qty: 0, bed: BED } })
      .find('[data-testid=pieces-SLIME-CUBE]').exists()).toBe(false)
  })

  it('in Hebrew', () => {
    applyLocale('he')
    const w = mount(ProductCard, { props: { product: product(), qty: 0, bed: BED } })
    expect(w.get('[data-testid=pieces-SLIME-CUBE]').text()).toBe('3 חלקים בכל הדפסה')
  })

  it('the Bambu Studio list shows the pieces and the height of an imported plate', async () => {
    const state: StudioState = {
      watch_folder: '/app/imports/sliced', connected: true, presets_at: null, printers: [], filaments: [],
      imports: [
        { sha256: 'c'.repeat(64), file_name: 'Mini_Slime_Fluid_Cube_Square.gcode.3mf', bytes: 2914099, sku: 'MINI-SLIME-FLUID-CUBE-SQUARE',
          action: 'added', message: 'added as a draft, switched off: set its name and price, then switch it on',
          details: { printer_model: 'N1', filament: 'PLA blue', grams: 52.4, minutes: 133.6, pieces: 3, max_z_mm: 32 },
          seen_at: '2026-12-05T20:00:00Z' },
        { sha256: 'd'.repeat(64), file_name: 'one cube.gcode.3mf', bytes: 9, sku: 'ONE-CUBE', action: 'added', message: '',
          details: { printer_model: 'N1', filament: 'PLA blue', grams: 17.5, minutes: 50.7, pieces: 1, max_z_mm: null },
          seen_at: '2026-12-05T20:01:00Z' },
      ],
    }
    serve(on('GET', '/api/v1/catalog/studio', () => json(200, state)))
    const w = mount(StudioDialog)
    await flushPromises()
    expect(w.get(`[data-testid=studio-pieces-${'c'.repeat(8)}]`).text()).toBe('3 pieces per print · 32 mm tall')
    expect(w.get(`[data-testid=studio-pieces-${'d'.repeat(8)}]`).text()).toBe('1 piece per print')
  })
})
