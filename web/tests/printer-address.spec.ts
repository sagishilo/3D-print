// M3 of the simplicity redesign: Settings › Printers › Address & access code. Where the farm finds a printer and whether
// its code was saved here (never the code), the owner's form, "Check & save" sending the code once and following the
// check step by step, and the steps in plain words, in English and in Hebrew.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import PrinterLinkCard from '@/components/settings/PrinterLinkCard.vue'
import { applyLocale } from '@/i18n'
import { type LinkCheckRow, type LinkInfo, stepState } from '@/lib/printerLink'
import type { Printer } from '@/lib/types'

import { json, on, serve, signedInAs } from './helpers'

const printer = { id: 'bambu-a1', vendor: 'bambu', model: 'A1', online: false, op_mode: 'farm' } as Printer
const step = (s: string, ok: boolean | null, detail = '') => ({ step: s, ok, detail, error: ok === false ? 'MqttConnectError' : '' })
const check = (over: Partial<LinkCheckRow> = {}): LinkCheckRow => ({
  check_id: 'c1', printer_id: 'bambu-a1', status: 'running', host: '10.0.0.9', code_changed: true, steps: [], message: '',
  requested_by: 'admin', started_at: '2026-12-05T10:00:00Z', finished_at: null, ...over,
} as LinkCheckRow)
const info = (over: Partial<LinkInfo> = {}): LinkInfo => ({
  printer_id: 'bambu-a1', host: '10.0.0.8', source: 'config', code_saved: false, pinned: true, updated_by: 'fleet file',
  updated_at: '2026-12-01T10:00:00Z', check: null, ...over,
})

describe('how each step of a check shows', () => {
  it('passed, failed, optional and missing, not checked, being checked, still to come', () => {
    const c = check({ steps: [step('network', true), step('code', true)] as LinkCheckRow['steps'] })
    expect(['network', 'code', 'report', 'files', 'camera'].map((s) => stepState(c, s as never, true)))
      .toEqual(['ok', 'ok', 'running', 'waiting', 'waiting'])
    const failed = check({ status: 'failed', steps: [step('network', true), step('code', false, 'wrong'), step('report', null),
      step('files', null), step('camera', null)] as LinkCheckRow['steps'] })
    expect(['network', 'code', 'report'].map((s) => stepState(failed, s as never, false))).toEqual(['ok', 'fail', 'skipped'])
    const noCamera = check({ steps: [step('camera', null, 'the camera did not answer')] as LinkCheckRow['steps'] })
    expect(stepState(noCamera, 'camera', false)).toBe('warn')
  })
})

describe('Address & access code', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    applyLocale('en')
  })
  afterEach(() => vi.unstubAllGlobals())

  function mountCard(replies: (LinkInfo | (() => LinkInfo))[], role: 'owner' | 'operator' = 'owner') {
    signedInAs(role)
    let n = 0
    const calls = serve(
      on('GET', /\/api\/v1\/printers\/bambu-a1\/link/, () => {
        const r = replies[Math.min(n++, replies.length - 1)]
        return json(200, typeof r === 'function' ? r() : r)
      }),
      on('POST', '/api/v1/commands/printers.link.update', () => json(202, { command_id: 'c1', accepted: true })))
    return { calls, w: mount(PrinterLinkCard, { props: { printer } }) }
  }

  it('shows where the printer is and where its code comes from, never the code', async () => {
    const { w } = mountCard([info({ source: 'settings', code_saved: true, host: '10.0.0.9', updated_by: 'admin' })])
    await flushPromises()
    expect(w.get('[data-testid="link-host-bambu-a1"]').text()).toBe('10.0.0.9')
    expect(w.get('[data-testid="link-code-bambu-a1"]').text()).toBe('Saved here, encrypted')
    expect(w.text()).toContain('by admin')
  })

  it('only the owner changes them', async () => {
    const { w } = mountCard([info()], 'operator')
    await flushPromises()
    expect(w.find('[data-testid="link-change-bambu-a1"]').exists()).toBe(false)
    expect(w.text()).toContain('Only the owner can change these.')
  })

  it('sends the code once, empties the field, and follows the check until it is saved', async () => {
    vi.useFakeTimers()
    const running = info({ check: check({ steps: [step('network', true)] as LinkCheckRow['steps'] }) })
    const saved = info({ host: '10.0.0.9', source: 'settings', code_saved: true, check: check({
      status: 'saved', finished_at: '2026-12-05T10:00:20Z',
      steps: ['network', 'code', 'report', 'files', 'camera'].map((s) => step(s, true)) as LinkCheckRow['steps'] }) })
    const { w, calls } = mountCard([info(), running, saved])
    await flushPromises()
    await w.get('[data-testid="link-change-bambu-a1"]').trigger('click')
    const code = w.get('[data-testid="link-input-code-bambu-a1"]')
    expect(code.attributes('type')).toBe('password')
    await w.get('[data-testid="link-input-host-bambu-a1"]').setValue('10.0.0.9')
    await code.setValue('a1B2c3D4')
    await w.get('form').trigger('submit')
    await flushPromises()
    const post = calls.find((c) => c.method === 'POST')!
    expect(post.body).toEqual({ printer_id: 'bambu-a1', host: '10.0.0.9', access_code: 'a1B2c3D4', trust_new_certificate: false })
    expect((w.get('[data-testid="link-input-code-bambu-a1"]').element as HTMLInputElement).value).toBe('')
    await vi.advanceTimersByTimeAsync(400)
    await flushPromises()
    expect(w.get('[data-testid="link-check-bambu-a1"]').attributes('data-status')).toBe('running')
    expect(w.get('[data-testid="link-step-network"]').classes()).toContain('ok')
    expect(w.get('[data-testid="link-step-code"]').classes()).toContain('running')
    expect(calls.at(-1)!.url).toContain('?check=c1')
    await vi.advanceTimersByTimeAsync(1100)
    await flushPromises()
    expect(w.get('[data-testid="link-result-bambu-a1"]').text()).toBe('Saved: the farm connects with the new details.')
    expect(w.find('form').exists()).toBe(false)
    vi.useRealTimers()
  })

  it('says what to do when a step fails, in Hebrew too', async () => {
    applyLocale('he')
    const failed = info({ check: check({ status: 'failed', finished_at: '2026-12-05T10:00:20Z', steps: [step('network', true),
      step('code', false, 'the printer refused the access code'), step('report', null), step('files', null),
      step('camera', null)] as LinkCheckRow['steps'] }) })
    const { w } = mountCard([failed])
    await flushPromises()
    expect(w.text()).toContain('כתובת וקוד גישה')
    expect(w.get('[data-testid="link-step-code"]').text()).toContain('קוד הגישה התקבל')
    expect(w.get('[data-testid="link-step-code"]').classes()).toContain('fail')
    expect(w.get('[data-testid="link-result-bambu-a1"]').text()).toBe('לא נשמר: החווה ממשיכה עם הפרטים שהיו לה.')
    expect(w.text()).not.toContain('MqttConnectError')                     // the error itself: Expert mode only
  })
})
