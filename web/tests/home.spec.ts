// M2 of the simplicity redesign: the six-place sidebar with "More", Home (a card per printer with one button, the
// summary sentence, Needs you, the getting-started checklist) and Settings (shortcuts, printer mode, filament per
// printer, the Bambu Studio folder with Try again, language and display), in English and in Hebrew.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import HomePrinterCard from '@/components/home/HomePrinterCard.vue'
import SideNav from '@/components/shell/SideNav.vue'
import { applyLocale } from '@/i18n'
import { checklist, farmCounts, printerCard, summaryParts } from '@/lib/home'
import type { Printer } from '@/lib/types'
import { useAuth } from '@/stores/auth'
import { useConfirm } from '@/stores/confirm'
import { usePrinters } from '@/stores/printers'
import SettingsView from '@/views/SettingsView.vue'
import TodayView from '@/views/TodayView.vue'

import { json, on, serve, signedInAs } from './helpers'

const NOW = Date.parse('2026-12-05T12:00:00Z')
const printer = (over: Partial<Printer> = {}): Printer => ({
  id: 'bambu-a1', vendor: 'bambu', protocol: 'bambu', model: 'A1', simulated: false, bed_mm: [256, 256], nozzle_mm: 0.4,
  material: 'PLA', color: 'black', online: true, busy: false, bed_clear: true, updated_at: '2026-12-05T11:00:00Z',
  state: { printer_id: 'bambu-a1', vendor: 'bambu', status: 'idle', progress: 0, observed_at: '2026-12-05T11:59:00Z' },
  camera: false, op_mode: 'farm', ams_slots: 4, ams_filaments: ['PLA black', 'PLA blue', '', 'PETG white'], ...over,
})
const printing = (over: Partial<Printer> = {}) => printer({ busy: true, bed_clear: false,
  state: { printer_id: 'bambu-a1', vendor: 'bambu', status: 'printing', progress: 0.45, remaining_s: 5400, observed_at: '' }, ...over })
const anyRoute = () => createRouter({ history: createMemoryHistory(), routes: [{ path: '/:p(.*)*', component: { render: () => null } }] })

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  signedInAs('owner')
})
afterEach(() => {
  vi.unstubAllGlobals()
  applyLocale('en')
})

describe('a printer card', () => {
  it('says what the printer is doing and offers the one button that fits', () => {
    expect(printerCard(printer(), NOW)).toMatchObject({ state: 'ready', action: 'print', progress: null })
    const p = printerCard(printing(), NOW)
    expect([p.state, p.action, p.progress, p.doneAt?.toISOString()]).toEqual(['printing', 'pause', 45, '2026-12-05T13:30:00.000Z'])
    expect(printerCard(printing({ state: { ...printing().state!, status: 'paused' } }), NOW)).toMatchObject({ state: 'paused', action: 'resume', doneAt: null })
    expect(printerCard(printer({ bed_clear: false, state: { ...printer().state!, status: 'finished' } }), NOW)).toMatchObject({ state: 'clear', action: 'clear' })
    expect(printerCard(printer({ online: false }), NOW)).toMatchObject({ state: 'offline', action: 'check', tone: 'danger' })
    expect(printerCard(printer({ online: false, op_mode: 'cloud' }), NOW)).toMatchObject({ state: 'app', action: 'reconnect', tone: 'idle' })
    expect(printerCard(printer({ state: { ...printer().state!, status: 'failed' } }), NOW)).toMatchObject({ state: 'failed', action: 'details' })
  })

  it('lists what is loaded: each slot of the filament box, or the one spool', () => {
    expect(printerCard(printer(), NOW).colors).toEqual([{ material: 'PLA', color: 'black' }, { material: 'PLA', color: 'blue' },
      { material: 'PETG', color: 'white' }])
    expect(printerCard(printer({ ams_slots: 0, ams_filaments: [], material: 'PETG', color: 'red' }), NOW).colors).toEqual([{ material: 'PETG', color: 'red' }])
  })

  it('renders in words, with its button; Pause asks first', async () => {
    const calls = serve(on('POST', /\/pause$/, () => json(202, { command_id: 'c1' })))
    const ask = vi.spyOn(useConfirm(), 'ask').mockResolvedValue(true)
    const w = mount(HomePrinterCard, { props: { printer: printing(), now: NOW }, global: { plugins: [anyRoute()] } })
    expect(w.get('[data-testid="home-state-bambu-a1"]').text()).toBe('Printing · 45%')
    expect(w.text()).toContain('done ≈')
    expect(w.get('[data-testid="home-colours-bambu-a1"]').text()).toContain('PLA blue')
    await w.get('[data-testid="home-act-bambu-a1"]').trigger('click')
    await flushPromises()
    expect(ask).toHaveBeenCalledWith(expect.objectContaining({ title: 'Pause bambu-a1?' }))
    expect(calls.find((c) => c.method === 'POST')?.url).toBe('/api/v1/commands/printers/bambu-a1/pause')
  })

  it('a printer in Bambu App mode links to how to reconnect; a farm printer that does not connect says why', () => {
    const app = mount(HomePrinterCard, { props: { printer: printer({ online: false, op_mode: 'cloud' }), now: NOW }, global: { plugins: [anyRoute()] } })
    expect(app.get('[data-testid="home-state-bambu-a1"]').text()).toBe('In Bambu App mode')
    expect(app.get('[data-testid="home-act-bambu-a1"]').attributes('href')).toBe('/settings?printer=bambu-a1#printers')
    const off = mount(HomePrinterCard, { props: { printer: printer({ online: false, link_problem: 'no answer on 8883' }), now: NOW },
      global: { plugins: [anyRoute()] } })
    expect(off.text()).toContain('no answer on 8883')
    expect(off.get('[data-testid="home-act-bambu-a1"]').text()).toBe('What to check')
  })

  it('in Hebrew', () => {
    applyLocale('he')
    const w = mount(HomePrinterCard, { props: { printer: printing(), now: NOW }, global: { plugins: [anyRoute()] } })
    expect(w.get('[data-testid="home-state-bambu-a1"]').text()).toBe('מדפיסה · 45%')
    expect(w.get('[data-testid="home-act-bambu-a1"]').text()).toContain('השהיה')
    expect(w.get('[data-testid="home-colours-bambu-a1"]').text()).toContain('כחול')
  })
})

describe('the summary sentence and the checklist', () => {
  it('counts the farm and words it in order of what matters', () => {
    const c = farmCounts([printing(), printer({ id: 'b' }), printer({ id: 'c', online: false, op_mode: 'cloud' })], NOW)
    expect(c).toMatchObject({ printing: 1, ready: 1, app: 1, offline: 0, total: 3 })
    expect(summaryParts(c, 2)).toEqual([['printing', 1], ['ready', 1], ['app', 1], ['needs', 2]])
    expect(summaryParts(farmCounts([], NOW), 0)).toEqual([['noPrinters', 0], ['nothing', 0]])
  })

  it('ticks each step from the farm\'s own data', () => {
    expect(checklist({ printersConnected: true, filamentLoaded: false, hasProduct: true, printedSomething: false })
      .map((s) => [s.id, s.done])).toEqual([['connect', true], ['filament', false], ['model', true], ['print', false]])
  })
})

describe('Home', () => {
  const TODAY = { now: [{ id: 'link:bambu-a1', kind: 'link', priority: 'now', title: 'bambu-a1 is not connected', why: 'no answer on 8883',
    action: { type: 'link', to: '/settings?printer=bambu-a1', label: 'What to check' }, min_role: 'operator', visible_to: 'viewer',
    expert: false, niche: null, age_s: 60, count: 1, score: 300 }], today: [], week: [], count: 1, generated_at: '' }

  function mountHome() {
    serve(on('GET', '/api/v1/today', () => json(200, TODAY)), on('GET', /\/api\/v1\/today\/summary/, () => json(404, {})),
      on('GET', /\/api\/v1\/catalog\/products/, () => json(200, { products: [], categories: [], counts: { toys: 2 } })),
      on('GET', /\/api\/v1\/inventory\//, () => json(200, { spools: [], reservations: [], materials: [], alerts: [], pos: [], usage: [] })))
    usePrinters().list = [printing(), printer({ id: 'bambu-a1-mini', model: 'A1 mini', online: false, op_mode: 'cloud' })]
    return mount(TodayView, { global: { plugins: [anyRoute()] } })
  }

  it('says how the farm is doing in one sentence, shows a card per printer and what needs you', async () => {
    const w = mountHome()
    await flushPromises()
    expect(w.get('h1').text()).toBe('Home')
    expect(w.get('[data-testid="home-summary"]').text()).toContain('one printing · one in Bambu App mode · one thing needs you')
    expect(w.findAll('[data-testid^="home-printer-"]').map((x) => x.attributes('data-state'))).toEqual(['printing', 'app'])
    expect(w.get('[data-testid="today-go-link:bambu-a1"]').attributes('href')).toBe('/settings?printer=bambu-a1')
    expect(w.get('[data-testid="home-quick"]').text()).toContain('Add a model')
    expect(w.find('[data-testid="kpi-printers"]').exists()).toBe(false)                 // the KPI strip is Expert mode's
  })

  it('shows the getting-started checklist until it is done or hidden', async () => {
    const w = mountHome()
    await flushPromises()
    expect(w.get('[data-testid="home-step-model"]').attributes('data-done')).toBe('true')
    expect(w.get('[data-testid="home-step-filament"]').attributes('data-done')).toBe('false')
    await w.get('[data-testid="home-start-hide"]').trigger('click')
    expect(w.find('[data-testid="home-start"]').exists()).toBe(false)
    expect(localStorage.getItem('pf-home-start-hidden')).toBe('1')
  })

  it('in Hebrew', async () => {
    applyLocale('he')
    const w = mountHome()
    await flushPromises()
    expect(w.get('h1').text()).toBe('בית')
    expect(w.get('[data-testid="home-summary"]').text()).toContain('אחת מדפיסה · אחת במצב Bambu App · דבר אחד מחכה לכם')
  })
})

describe('the sidebar', () => {
  async function nav(role: 'owner' | 'viewer' = 'owner', path = '/') {
    signedInAs(role)
    serve()
    const router = anyRoute()
    await router.push(path)
    return mount(SideNav, { global: { plugins: [router] } })
  }

  it('has six main places, and the rest under More (closed in Simple mode, open on one of its screens)', async () => {
    const w = await nav()
    expect(w.findAll('.item.main').map((x) => x.text())).toEqual(['Home', 'Printers', 'Products', 'Orders', 'Filament', 'Settings'])
    const shown = (x: typeof w) => !(x.get('[data-testid="nav-more-list"]').attributes('style') ?? '').includes('display: none')
    expect(shown(w)).toBe(false)
    await w.get('[data-testid="nav-more"]').trigger('click')
    expect(shown(w)).toBe(true)
    expect(w.get('[data-testid="nav-more-list"]').text()).toContain('Money')
    expect(localStorage.getItem('pf-nav-more')).toBe('1')
    localStorage.clear()
    const onMore = await nav('owner', '/finance')
    expect(shown(onMore)).toBe(true)
  })

  it('in Hebrew', async () => {
    applyLocale('he')
    const w = await nav()
    expect(w.findAll('.item.main').map((x) => x.text())).toEqual(['בית', 'מדפסות', 'מוצרים', 'הזמנות', 'פילמנט', 'הגדרות'])
    expect(w.get('[data-testid="nav-more"]').text()).toContain('עוד')
  })
})

describe('Settings', () => {
  const STUDIO = { watch_folder: '/app/imports/sliced', connected: true, presets_at: null, printers: [], filaments: [],
    imports: [{ sha256: 'e'.repeat(64), file_name: 'plain.3mf', bytes: 9, sku: null, action: 'skipped', message: 'not sliced', details: {}, seen_at: '2026-12-05T10:00:00Z' },
      { sha256: 'f'.repeat(64), file_name: 'cubes.gcode.3mf', bytes: 9, sku: 'CUBES', action: 'added', message: 'added as a draft', details: {}, seen_at: '2026-12-05T10:01:00Z' }] }
  const SPOOLS = [{ spool_id: 'sp-1', material: 'PLA', color: 'red', brand: 'Bambu', initial_grams: 1000, remaining_grams: 800,
    printer_id: null, slot: null, status: 'stock', location: null, tag: null, weighed_at: null, created_at: '' }]

  function mountSettings(path = '/settings') {
    const calls = serve(on('GET', '/api/v1/printers', () => json(200, { printers: [printer(), printer({ id: 'bambu-a1-mini', model: 'A1 mini', ams_slots: 0, ams_filaments: [], material: 'PLA', color: 'blue', op_mode: 'cloud', online: false })] })),
      on('GET', '/api/v1/catalog/studio', () => json(200, STUDIO)),
      on('GET', /\/api\/v1\/inventory\/spools/, () => json(200, { spools: SPOOLS, reservations: [] })),
      on('GET', /\/api\/v1\/inventory\//, () => json(200, { materials: [], alerts: [], pos: [], usage: [] })),
      on('POST', /\/api\/v1\/commands\//, () => json(202, { command_id: 'c1' })),
      on('PATCH', '/api/v1/auth/prefs', (c) => json(200, { prefs: c.body })))
    const router = anyRoute()
    void router.push(path)
    return { calls, w: mount(SettingsView, { global: { plugins: [router] } }) }
  }

  it('has shortcut tiles, each printer\'s mode, and what is loaded on each printer', async () => {
    const { w } = mountSettings()
    await flushPromises()
    expect(w.findAll('[data-testid^="tile-"]').map((x) => x.text())).toEqual([
      expect.stringContaining('Printer mode'), expect.stringContaining('Address & access code'),
      expect.stringContaining('Filament on each printer'), expect.stringContaining('Bambu Studio folder')])
    expect(w.get('[data-testid="settings-printer-bambu-a1-mini"]').text()).toContain('Bambu App (Cloud)')
    expect(w.get('[data-testid="filament-bambu-a1"]').text()).toContain('Slot 2')
    expect(w.get('[data-testid="filament-bambu-a1-mini"]').text()).toContain('Its spool')
  })

  it('puts a spool from stock on a printer, in a slot of its filament box', async () => {
    const { w, calls } = mountSettings()
    await flushPromises()
    await w.get('[data-testid="put-spool-bambu-a1"]').trigger('click')
    await w.get('[data-testid="put-spool-pick-bambu-a1"]').setValue('sp-1')
    await w.get('[data-testid="put-spool-go-bambu-a1"]').trigger('click')
    await flushPromises()
    const post = calls.find((c) => c.method === 'POST')
    expect([post?.url, post?.body]).toEqual(['/api/v1/commands/spools.load', { spool_id: 'sp-1', printer_id: 'bambu-a1', slot: 'AMS · slot 1', location: '' }])
  })

  it('shows the Bambu Studio folder, the latest files and Try again on a skipped one', async () => {
    const { w, calls } = mountSettings()
    await flushPromises()
    expect(w.get('[data-testid="studio-folder"]').text()).toBe('C:\\dev\\3D_Printer\\imports\\sliced')
    expect(w.get('[data-testid="studio-watching"]').text()).toContain('watching')
    expect(w.find(`[data-testid="studio-retry-${'f'.repeat(8)}"]`).exists()).toBe(false)     // added: nothing to retry
    await w.get(`[data-testid="studio-retry-${'e'.repeat(8)}"]`).trigger('click')
    await flushPromises()
    const post = calls.find((c) => c.method === 'POST')
    expect([post?.url, post?.body]).toEqual(['/api/v1/commands/catalog.studio.retry', { file_name: 'plain.3mf' }])
  })

  it('switches Simple and Expert; Expert adds the System health link', async () => {
    const { w, calls } = mountSettings()
    await flushPromises()
    expect(w.find('[data-testid="settings-link-advanced"]').exists()).toBe(false)
    await w.get('[data-testid="set-mode-expert"]').trigger('click')
    await flushPromises()
    expect(calls.find((c) => c.method === 'PATCH')?.body).toEqual({ mode: 'expert' })
    expect(useAuth().prefs.mode).toBe('expert')
    expect(w.find('[data-testid="settings-link-advanced"]').exists()).toBe(true)
  })

  it('in Hebrew', async () => {
    applyLocale('he')
    const { w } = mountSettings()
    await flushPromises()
    expect(w.get('h1').text()).toBe('הגדרות')
    expect(w.get('[data-testid="tile-folder"]').text()).toContain('התיקייה של Bambu Studio')
    expect(w.get('[data-testid="filament-bambu-a1"]').text()).toContain('תא 2')
  })
})
