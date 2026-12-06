// Home (the simple start page): one card per printer that says, in words, what it is doing and offers the one action
// that fits the moment; the summary sentence above everything; the first-run checklist. Pure, unit-tested.
import { splitFilament } from '@/lib/colors'
import type { Printer } from '@/lib/types'
import { displayStatus } from '@/stores/printers'

export type CardState = 'printing' | 'heating' | 'paused' | 'clear' | 'ready' | 'failed' | 'offline' | 'app' | 'calibrating'
export type CardAction = 'pause' | 'resume' | 'clear' | 'print' | 'reconnect' | 'check' | 'details' | null
export type CardTone = 'ok' | 'warn' | 'danger' | 'idle' | 'accent'

export interface PrinterCard {
  state: CardState
  tone: CardTone
  action: CardAction
  progress: number | null          // 0-100 while printing
  doneAt: Date | null              // when the print should be done
  colors: { material: string; color: string }[]
}

export const CARD_TONE: Record<CardState, CardTone> = {
  printing: 'ok', heating: 'warn', paused: 'warn', clear: 'accent', ready: 'ok', failed: 'danger', offline: 'danger',
  app: 'idle', calibrating: 'accent',
}

/** What a printer's card says and which single button it shows. */
export function printerCard(p: Printer, now: number = Date.now()): PrinterCard {
  const status = displayStatus(p)
  const s = p.state
  const needsClearing = p.online && !p.bed_clear && ['idle', 'finished', 'failed'].includes(status)
  let state: CardState
  let action: CardAction
  if (status === 'app') [state, action] = ['app', 'reconnect']
  else if (status === 'offline') [state, action] = ['offline', 'check']
  else if (status === 'printing' || status === 'heating') [state, action] = [status, 'pause']
  else if (status === 'paused') [state, action] = ['paused', 'resume']
  else if (needsClearing) [state, action] = ['clear', 'clear']
  else if (status === 'failed') [state, action] = ['failed', 'details']
  else if (status === 'calibrating') [state, action] = ['calibrating', null]
  else [state, action] = ['ready', 'print']
  const running = state === 'printing' || state === 'heating' || state === 'paused'
  const remaining = s?.remaining_s ?? null
  return {
    state,
    tone: CARD_TONE[state],
    action,
    progress: running ? Math.round((s?.progress ?? 0) * 100) : null,
    doneAt: running && state !== 'paused' && remaining != null && remaining > 0 ? new Date(now + remaining * 1000) : null,
    colors: loaded(p),
  }
}

/** What is loaded on the printer: each filament-box slot, or its one spool. */
export function loaded(p: Printer): { material: string; color: string }[] {
  if (p.ams_filaments?.length) return p.ams_filaments.filter((f) => f && f.trim()).map(splitFilament)
  return p.material ? [{ material: p.material, color: p.color }] : []
}

export interface FarmCounts {
  printing: number
  ready: number
  clear: number
  offline: number
  app: number
  total: number
}

export function farmCounts(printers: Printer[], now: number = Date.now()): FarmCounts {
  const c: FarmCounts = { printing: 0, ready: 0, clear: 0, offline: 0, app: 0, total: printers.length }
  for (const p of printers) {
    const st = printerCard(p, now).state
    if (st === 'printing' || st === 'heating' || st === 'paused' || st === 'calibrating') c.printing += 1
    else if (st === 'ready') c.ready += 1
    else if (st === 'clear') c.clear += 1
    else if (st === 'offline') c.offline += 1
    else if (st === 'app') c.app += 1           // 'failed' (bed clear, last print failed): the card says it
  }
  return c
}

/** The summary sentence's parts, in order of what matters ([key, n] pairs; the view words them). */
export function summaryParts(c: FarmCounts, needs: number): [string, number][] {
  const parts: [string, number][] = []
  if (c.total === 0) parts.push(['noPrinters', 0])
  if (c.printing) parts.push(['printing', c.printing])
  if (c.clear) parts.push(['clear', c.clear])
  if (c.ready) parts.push(['ready', c.ready])
  if (c.offline) parts.push(['offline', c.offline])
  if (c.app) parts.push(['app', c.app])
  parts.push(needs ? ['needs', needs] : ['nothing', 0])
  return parts
}

// ---------------------------------------------------------------- the first-run checklist

export type StepId = 'connect' | 'filament' | 'model' | 'print'

export interface FirstRun {
  printersConnected: boolean      // at least one printer the farm talks to
  filamentLoaded: boolean         // a spool in the inventory sits on a printer (or a printer reports its filament)
  hasProduct: boolean             // at least one product in the catalog
  printedSomething: boolean       // an order in the last 7 days or a print running now
}

export const STEPS: { id: StepId; to: string; done: (f: FirstRun) => boolean }[] = [
  { id: 'connect', to: '/settings#printers', done: (f) => f.printersConnected },
  { id: 'filament', to: '/settings#filament', done: (f) => f.filamentLoaded },
  { id: 'model', to: '/catalog?new=1', done: (f) => f.hasProduct },
  { id: 'print', to: '/catalog', done: (f) => f.printedSomething },
]

/** The checklist shows until every step is done (or the person hides it). */
export function checklist(f: FirstRun): { id: StepId; to: string; done: boolean }[] {
  return STEPS.map((s) => ({ id: s.id, to: s.to, done: s.done(f) }))
}
