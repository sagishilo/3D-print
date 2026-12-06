// Farm (LAN) / Bambu App (Cloud): the status a printer in Bambu App mode shows, the batch actions it skips, and the
// guided switch (steps, the tick, the command, the connection check after a switch back to Farm, the hint).
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import PrinterModeCard from '@/components/fleet/PrinterModeCard.vue'
import PrinterTile from '@/components/live/PrinterTile.vue'
import { describe as describeEvent } from '@/lib/events'
import { planBatch } from '@/lib/fleet'
import type { Printer } from '@/lib/types'
import { displayStatus, statusLabel, usePrinters } from '@/stores/printers'

import { json, on, serve, signedInAs } from './helpers'

beforeEach(() => {
  setActivePinia(createPinia())
  signedInAs()
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

function bambu(over: Partial<Printer> = {}): Printer {
  return {
    id: 'bambu-a1', vendor: 'bambu', protocol: 'Bambu MQTT', model: 'a1', simulated: false, bed_mm: [256, 256], nozzle_mm: 0.4,
    material: 'PLA', color: 'blue', online: true, busy: false, bed_clear: true, updated_at: '', camera: false, op_mode: 'farm',
    state: { printer_id: 'bambu-a1', vendor: 'bambu', status: 'idle', progress: 0, observed_at: '2026-12-05T09:00:00Z' },
    ...over,
  }
}

describe('a printer in Bambu App mode', () => {
  it('shows "Bambu App", not offline, and batch actions skip it', () => {
    const p = bambu({ op_mode: 'cloud', online: false, state: null })
    expect(displayStatus(p)).toBe('app')
    expect(statusLabel('app')).toBe('Bambu App')
    expect(planBatch('home', [p], displayStatus).skipped[0].reason).toBe('in Bambu App mode')
    expect(usePrinters().counts.app).toBe(0)
  })

  it('says so on its tile, with the mode badge', () => {
    const w = mount(PrinterTile, { props: { printer: bambu({ op_mode: 'cloud', online: false, state: null }) }, global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } } })
    expect(w.get('[data-testid=mode-badge]').text()).toBe('Bambu App (Cloud)')
    expect(w.text()).toContain('In Bambu App mode')
    expect(w.text()).not.toContain('Not connected')
  })

  it('a Farm printer that does not connect says what to check on its tile', () => {
    const w = mount(PrinterTile, { props: { printer: bambu({ online: false, state: null, link_problem: 'no answer on 8883' }) }, global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } } })
    expect(w.get('[data-testid=mode-badge]').text()).toBe('Farm (LAN)')
    expect(w.text()).toContain('Not connecting')
  })

  it('the feed describes a mode change and a connection hint', () => {
    const ev = (type: string, data: Record<string, unknown>) =>
      describeEvent({ type: `io.printfarm.${type}.v1`, time: '2026-12-05T09:00:00Z', data } as never)
    expect(ev('fleet.printer.mode_changed', { printer_id: 'bambu-a1', mode: 'cloud', by: 'admin' }).text)
      .toBe('bambu-a1: Bambu App (Cloud) (admin)')
    expect(ev('printer.link.problem', { printer_id: 'bambu-a1', hint: 'no answer on 8883' }).text).toBe('bambu-a1: no answer on 8883')
  })
})

describe('PrinterModeCard', () => {
  it('to Bambu App: the steps, the tick, then the command', async () => {
    const calls = serve(on('POST', '/api/v1/commands/printers.mode', () => json(202, { accepted: true })))
    const w = mount(PrinterModeCard, { props: { printer: bambu() } })
    await w.get('[data-testid=mode-to-cloud]').trigger('click')
    expect(w.get('[data-testid=mode-steps]').text()).toContain('Settings > LAN Only Mode > OFF')
    expect(w.get('[data-testid=mode-confirm]').attributes('disabled')).toBeDefined()
    await w.get('[data-testid=mode-tick]').setValue(true)
    await w.get('[data-testid=mode-confirm]').trigger('click')
    await flushPromises()
    expect(calls[0].body).toEqual({ printer_id: 'bambu-a1', mode: 'cloud' })
    expect(w.find('[data-testid=mode-steps]').exists()).toBe(false)
  })

  it('warns that the farm stops watching a print that is running', async () => {
    const p = bambu({ state: { printer_id: 'bambu-a1', vendor: 'bambu', status: 'printing', progress: 0.3, observed_at: '' } })
    const w = mount(PrinterModeCard, { props: { printer: p } })
    await w.get('[data-testid=mode-to-cloud]').trigger('click')
    expect(w.text()).toContain('the farm stops watching this print')
  })

  it('back to Farm: checks the connection until the printer reports online', async () => {
    vi.useFakeTimers()
    serve(on('POST', '/api/v1/commands/printers.mode', () => json(202, { accepted: true })))
    const w = mount(PrinterModeCard, { props: { printer: bambu({ op_mode: 'cloud', online: false, state: null }) }, global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } } })
    await w.get('[data-testid=mode-to-farm]').trigger('click')
    expect(w.get('[data-testid=mode-steps]').text()).toContain('LAN Only Mode > ON')
    expect(w.get('[data-testid=mode-steps]').text()).toContain('Address & access code')
    await w.get('[data-testid=mode-tick]').setValue(true)
    await w.get('[data-testid=mode-confirm]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid=mode-check]').text()).toBe('Checking the connection…')
    await w.setProps({ printer: bambu({ op_mode: 'farm', online: false, state: null }) })
    vi.advanceTimersByTime(61_000)
    await flushPromises()
    expect(w.get('[data-testid=mode-check]').text()).toContain('No answer yet')
    await w.setProps({ printer: bambu({ op_mode: 'farm', online: true }) })
    expect(w.get('[data-testid=mode-check]').text()).toBe('Connected: scheduling resumes.')
  })

  it('shows the farm\'s hint while a Farm printer does not connect', () => {
    const hint = 'no answer on 8883: the printer may still be in Bambu App (Cloud) mode'
    const w = mount(PrinterModeCard, { props: { printer: bambu({ online: false, state: null, link_problem: hint }) } })
    expect(w.get('[data-testid=link-problem]').text()).toContain(hint)
    expect(w.get('[data-testid=link-problem]').text()).toContain('or need a new access code')
  })

  it('is not shown for a printer without a Bambu App mode', () => {
    const w = mount(PrinterModeCard, { props: { printer: bambu({ vendor: 'moonraker' }) } })
    expect(w.find('[data-testid=printer-mode]').exists()).toBe(false)
  })
})
