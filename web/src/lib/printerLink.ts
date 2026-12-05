// Settings › Address & access code without UI: the gateway's GET /printers/{id}/link (gateway/app/printers.py) and how
// each step of a check shows (telemetry runs them in this order: printfarm/probe.py check_link).

export const LINK_STEPS = ['network', 'code', 'report', 'files', 'camera'] as const
export type LinkStepName = (typeof LINK_STEPS)[number]

export interface LinkStep {
  step: LinkStepName
  ok: boolean | null // null: not checked (an earlier step failed), or the camera did not answer (optional)
  detail: string // what to do, when it did not pass
  error: string // the error itself (Expert mode)
}

export interface LinkCheckRow {
  check_id: string
  printer_id: string
  status: 'running' | 'saved' | 'failed'
  host: string
  code_changed: boolean
  steps: LinkStep[]
  message: string
  requested_by: string
  started_at: string
  finished_at: string | null
}

export interface LinkInfo {
  printer_id: string
  host: string | null
  source: 'config' | 'settings' | null
  code_saved: boolean // typed in Settings (stored encrypted); false: the setup file's
  pinned: boolean
  updated_by: string | null
  updated_at: string | null
  check: LinkCheckRow | null
}

export type StepState = 'ok' | 'fail' | 'warn' | 'skipped' | 'running' | 'waiting'

/** How one step shows: passed, failed, optional and missing (the camera), not checked, being checked, or still to come. */
export function stepState(check: Pick<LinkCheckRow, 'steps'>, step: LinkStepName, running: boolean): StepState {
  const s = check.steps.find((x) => x.step === step)
  if (s) return s.ok === true ? 'ok' : s.ok === false ? 'fail' : s.detail ? 'warn' : 'skipped'
  if (!running) return 'skipped'
  const next = LINK_STEPS.find((name) => !check.steps.some((x) => x.step === name))
  return next === step ? 'running' : 'waiting'
}
