// Real printers: the A1 mini's external spool in the Hardware panel, the live-feed line when a printer reports what
// it has loaded, and the remote-access hint, in English and in Hebrew (right to left).
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import HardwarePanel from '@/components/fleet/HardwarePanel.vue'
import { applyLocale } from '@/i18n'
import { en } from '@/i18n/en'
import { he } from '@/i18n/he'
import { describe as describeEvent } from '@/lib/events'
import type { Envelope, Printer } from '@/lib/types'

import { signedInAs } from './helpers'

beforeEach(() => {
  setActivePinia(createPinia())
  signedInAs()
})
afterEach(() => applyLocale('en'))

function mini(): Printer {
  return {
    id: 'bambu-a1-mini', vendor: 'bambu', protocol: 'Bambu MQTT', model: 'a1-mini', simulated: false, bed_mm: [180, 180], nozzle_mm: 0.4,
    material: 'PLA', color: 'green', online: true, busy: false, bed_clear: true, updated_at: '', camera: true,
    filament_reported_at: '2026-11-28T10:00:00Z',
    state: {
      printer_id: 'bambu-a1-mini', vendor: 'bambu', status: 'idle', progress: 0, nozzle_temp: 25, nozzle_target: 0,
      observed_at: '2026-11-28T10:00:00Z',
      hardware: {
        chamber_temp: null, fans: {}, speed_mode: null, speed_pct: null, nozzle_diameter: 0.4, nozzle_type: null, wifi_dbm: -50,
        firmware: '01.04.00.00', stage: null, homed_axes: null, bed_mesh: null, host_load: null, hms: [], ams: [],
        external: { unit: 255, slot: 254, material: 'PLA', color: '#00AE42', remaining_pct: 12 },
      },
    },
  } as Printer
}

const env = (type: string, data: Record<string, unknown>): Envelope => ({
  id: 'x', source: '/agents/telemetry', type, time: '2026-11-28T10:00:00Z', kind: 'event', correlationid: 'x', data,
})

describe('the external spool', () => {
  it('shows in the Hardware panel with what is left', () => {
    const w = mount(HardwarePanel, { props: { printer: mini() } })
    const spool = w.get('[data-testid=hw-external]')
    expect(spool.text()).toContain('External spool')
    expect(spool.text()).toContain('PLA')
    expect(spool.text()).toContain('12%')
    expect(spool.find('.low').exists()).toBe(true)                    // under 15 % is flagged
    expect(spool.get('.swatch').attributes('style')).toContain('background: rgb(0, 174, 66)')
  })

  it('in Hebrew, right to left', () => {
    applyLocale('he')
    expect(document.documentElement.dir).toBe('rtl')
    expect(mount(HardwarePanel, { props: { printer: mini() } }).get('[data-testid=hw-external]').text()).toContain('גליל חיצוני')
  })
})

describe('the live feed', () => {
  it('says what a printer reports loaded', () => {
    const d = describeEvent(env('io.printfarm.printer.filament.changed.v1', { printer_id: 'bambu-a1', external: null,
      slots: [{ slot: 0, material: 'PLA', color: '#000000FF' }, { slot: 3, material: 'PETG', color: '#C12E1FFF' }] }))
    expect(d.text).toBe('bambu-a1 reports its filament: PLA #000000 · PETG #C12E1F')
    const m = describeEvent(env('io.printfarm.printer.filament.changed.v1', { printer_id: 'bambu-a1-mini', slots: [],
      external: { slot: 254, material: 'PLA', color: '#00AE42FF' } }))
    expect(m.text).toBe('bambu-a1-mini reports its filament: PLA #00AE42')
  })
})

describe('remote access', () => {
  it('points to the script, tailnet only, no router port', () => {
    expect(en.phone.away).toContain('remote_access.ps1')
    expect(en.phone.away).toContain('no router port')
    expect(he.phone.away).toContain('remote_access.ps1')
  })
})
