// Catalog › Bambu Studio: where to save sliced exports, what became of each file, and the presets found; English
// and Hebrew.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import StudioDialog from '@/components/catalog/StudioDialog.vue'
import { applyLocale } from '@/i18n'
import type { StudioState } from '@/lib/catalog'

import { json, on, serve, signedInAs } from './helpers'

beforeEach(() => {
  setActivePinia(createPinia())
  signedInAs()
})
afterEach(() => {
  applyLocale('en')
  vi.unstubAllGlobals()
})

const STATE: StudioState = {
  watch_folder: 'imports\\sliced', connected: true, presets_at: '2026-12-05T18:00:00Z',
  printers: [{ name: 'Bambu Lab A1 mini 0.4 nozzle', model: 'a1-mini', nozzle_mm: 0.4, bed_mm: [180, 180], max_z_mm: 180, user: false }],
  filaments: [
    { name: 'Bambu PLA Basic @BBL A1M', models: ['a1-mini'], type: 'PLA', vendor: 'Bambu Lab', cost_per_kg: 15.99, density: 1.26, nozzle_temp: 220, colour: '', user: false },
    { name: 'Bambu PETG HF @BBL A1', models: ['a1'], type: 'PETG', vendor: 'Bambu Lab', cost_per_kg: 19.99, density: 1.25, nozzle_temp: 240, colour: '', user: false },
    { name: 'My brown PLA @BBL A1M', models: ['a1-mini'], type: 'PLA', vendor: 'Bambu Lab', cost_per_kg: 89, density: 1.26, nozzle_temp: 220, colour: '#7C4B00', user: true },
  ],
  imports: [
    { sha256: 'a'.repeat(64), file_name: 'Cube 20mm.gcode.3mf', bytes: 9000, sku: 'CUBE-20MM', action: 'added',
      message: 'added as a draft, switched off: set its name and price, then switch it on',
      details: { printer_model: 'N1', filament: 'PLA brown', grams: 8.2, minutes: 31 }, seen_at: '2026-12-05T18:01:00Z' },
    { sha256: 'b'.repeat(64), file_name: 'holder.3mf', bytes: 500, sku: null, action: 'skipped',
      message: 'not sliced: in Bambu Studio use File > Export > Export plate sliced file and save it into this folder', details: {}, seen_at: '2026-12-05T18:00:00Z' },
  ],
}

async function open(state: StudioState = STATE) {
  serve(on('GET', '/api/v1/catalog/studio', () => json(200, state)))
  const w = mount(StudioDialog)
  await flushPromises()
  return w
}

describe('Catalog › Bambu Studio', () => {
  it('says where to save exports and what became of each file', async () => {
    const w = await open()
    expect(w.get('[data-testid=studio-how]').text()).toContain('C:\\dev\\3D_Printer\\imports\\sliced')
    expect(w.get('[data-testid=studio-connected]').text()).toContain('1 printer and 3 filament profiles')
    const added = w.get(`[data-testid=studio-import-${'a'.repeat(8)}]`)
    expect(added.text()).toContain('Cube 20mm.gcode.3mf')
    expect(added.text()).toContain('added')
    expect(added.text()).toContain('CUBE-20MM · N1 · PLA brown · 8.2 g · 31 min')
    expect(added.get('.chip').classes()).toContain('added')
    const skipped = w.get(`[data-testid=studio-import-${'b'.repeat(8)}]`)
    expect(skipped.get('.chip').classes()).toContain('skipped')
    expect(skipped.text()).toContain('Export plate sliced file')
  })

  it('without the presets mounted, it says how to connect them', async () => {
    const w = await open({ ...STATE, connected: false, printers: [], filaments: [], imports: [] })
    expect(w.get('[data-testid=studio-not-connected]').text()).toContain('BAMBU_STUDIO_DIR')
    expect(w.get('[data-testid=studio-imports]').text()).toContain('Nothing yet')
  })

  it('lists the printer presets and finds filament presets', async () => {
    const w = await open()
    await w.get('[data-testid=studio-tab-printers]').trigger('click')
    expect(w.get('[data-testid=studio-printers]').text()).toContain('180 × 180 × 180')
    await w.get('[data-testid=studio-tab-filaments]').trigger('click')
    expect(w.findAll('[data-testid=studio-filaments] tbody tr')).toHaveLength(3)
    await w.get('[data-testid=studio-search]').setValue('petg')
    const rows = w.findAll('[data-testid=studio-filaments] tbody tr')
    expect(rows).toHaveLength(1)
    expect(rows[0].text()).toContain('Bambu PETG HF @BBL A1')
    await w.get('[data-testid=studio-search]').setValue('brown')
    expect(w.get('[data-testid=studio-filaments] tbody').text()).toContain('yours')
  })

  it('in Hebrew, right to left', async () => {
    applyLocale('he')
    const w = await open()
    expect(document.documentElement.dir).toBe('rtl')
    expect(w.get('[data-testid=studio-tab-imports]').text()).toBe('קבצים שנקלטו')
    expect(w.get(`[data-testid=studio-import-${'a'.repeat(8)}]`).text()).toContain('נוסף')
    expect(w.get(`[data-testid=studio-import-${'a'.repeat(8)}]`).text()).toContain('8.2 ג׳ · 31 דק׳')
  })
})
