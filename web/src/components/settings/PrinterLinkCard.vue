<script setup lang="ts">
// Settings › Printers › Address & access code (M3): where the farm finds a Bambu printer and whether its code was
// saved here (never the code itself). The owner types a new IP and/or code; "Check & save" sends them (the gateway
// seals the code for telemetry, printfarm/sealed.py) and the steps show as telemetry runs them: found on the network,
// code accepted, the printer answered, can receive files, camera. Nothing is saved unless the printer takes them.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, command, errorText } from '@/lib/api'
import { dateTime } from '@/lib/format'
import { LINK_STEPS, type LinkInfo, stepState } from '@/lib/printerLink'
import type { Printer } from '@/lib/types'
import { useAuth } from '@/stores/auth'
import { usePrefs } from '@/stores/prefs'
import { useToasts } from '@/stores/toasts'

const props = defineProps<{ printer: Printer }>()
const { t } = useI18n()
const auth = useAuth()
const prefs = usePrefs()
const toasts = useToasts()

const POLL_MS = 1000
const TOO_LONG_MS = 90_000

const info = ref<LinkInfo | null>(null)
const editing = ref(false)
const host = ref('')
const code = ref('')
const trust = ref(false)
const sending = ref(false)
const checkId = ref<string | null>(null)        // the check this page started (followed until it ends)
const tooLong = ref(false)
let timer: ReturnType<typeof setTimeout> | null = null
let startedAt = 0

const url = (check?: string | null) =>
  `/api/v1/printers/${encodeURIComponent(props.printer.id)}/link${check ? `?check=${encodeURIComponent(check)}` : ''}`

async function load(check?: string | null) {
  try {
    info.value = await api<LinkInfo>(url(check))
  } catch {
    /* shown as not known yet; the next poll tries again */
  }
}

function stop() {
  if (timer) clearTimeout(timer)
  timer = null
}

async function poll() {
  await load(checkId.value)
  const c = info.value?.check
  if (c && c.check_id === checkId.value && c.status !== 'running') {
    checkId.value = null
    if (c.status === 'saved') {
      editing.value = false
      code.value = ''
      trust.value = false
      toasts.info(t('settings.link.saved'))
    }
    return
  }
  tooLong.value = Date.now() - startedAt > TOO_LONG_MS
  timer = setTimeout(() => void poll(), POLL_MS)
}

onMounted(() => void load())
onBeforeUnmount(stop)

const check = computed(() => info.value?.check ?? null)
const running = computed(() => !!checkId.value || check.value?.status === 'running')
const canSend = computed(() => !sending.value && !running.value && (host.value.trim() !== (info.value?.host ?? '') || code.value.trim() !== ''))

function edit() {
  host.value = info.value?.host ?? ''
  code.value = ''
  trust.value = false
  editing.value = true
}

async function send() {
  sending.value = true
  const body: Record<string, unknown> = { printer_id: props.printer.id, trust_new_certificate: trust.value }
  if (host.value.trim() && host.value.trim() !== info.value?.host) body.host = host.value.trim()
  if (code.value.trim()) body.access_code = code.value.trim()
  try {
    const accepted = await command('printers.link.update', body)
    code.value = ''                                   // never kept in the page longer than needed
    checkId.value = accepted.command_id
    startedAt = Date.now()
    tooLong.value = false
    stop()
    timer = setTimeout(() => void poll(), 300)
  } catch (err) {
    toasts.error(t('settings.link.notSaved'), errorText(err))
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <section class="link-card" :data-testid="`link-${printer.id}`">
    <h3>{{ t('settings.link.title') }}</h3>
    <p class="muted small">{{ t('settings.link.help') }}</p>

    <dl class="facts">
      <dt>{{ t('settings.link.address') }}</dt>
      <dd><code class="mono" translate="no" :data-testid="`link-host-${printer.id}`">{{ info?.host ?? '—' }}</code></dd>
      <dt>{{ t('settings.link.code') }}</dt>
      <dd :data-testid="`link-code-${printer.id}`">{{ info?.code_saved ? t('settings.link.codeSaved') : t('settings.link.fromFile') }}</dd>
    </dl>
    <p v-if="info?.source === 'settings' && info.updated_at" class="muted small">
      {{ t('settings.link.savedBy', { at: dateTime(info.updated_at), by: info.updated_by ?? '—' }) }}
    </p>

    <!-- the check: the one running, or the last one -->
    <div v-if="check" class="check" :data-testid="`link-check-${printer.id}`" :data-status="running ? 'running' : check.status">
      <ul class="steps">
        <li v-for="s in LINK_STEPS" :key="s" :class="stepState(check, s, running)" :data-testid="`link-step-${s}`">
          <span class="mark" aria-hidden="true" />
          <span>{{ t(`settings.link.steps.${s}`) }}</span>
          <span v-if="stepState(check, s, running) === 'waiting'" class="muted small">{{ t('settings.link.waiting') }}</span>
          <span v-else-if="stepState(check, s, running) === 'skipped'" class="muted small">{{ t('settings.link.skipped') }}</span>
        </li>
      </ul>
      <template v-for="s in check.steps" :key="`d-${s.step}`">
        <p v-if="s.detail" class="detail" :class="{ warn: s.ok === null }">{{ s.detail }}</p>
        <p v-if="s.error && prefs.expert && s.ok !== true" class="muted small mono" translate="no">{{ s.error }}</p>
      </template>
      <p v-if="running && tooLong" class="muted small">{{ t('settings.link.tooLong') }}</p>
      <p v-else-if="!running" class="result" :class="check.status" role="status" :data-testid="`link-result-${printer.id}`">
        {{ check.status === 'saved' ? t('settings.link.saved') : check.steps.length ? t('settings.link.notSaved') : check.message }}
      </p>
      <p v-if="!running" class="muted small">{{ t('settings.link.lastCheck', { at: dateTime(check.finished_at ?? check.started_at) }) }}</p>
    </div>

    <form v-if="editing" class="form" autocomplete="off" @submit.prevent="send">
      <label>
        <span>{{ t('settings.link.newAddress') }}</span>
        <input v-model="host" type="text" inputmode="decimal" dir="ltr" spellcheck="false" maxlength="253" :data-testid="`link-input-host-${printer.id}`" />
        <small class="muted">{{ t('settings.link.addressHelp') }}</small>
      </label>
      <label>
        <span>{{ t('settings.link.newCode') }}</span>
        <input v-model="code" type="password" dir="ltr" autocomplete="new-password" spellcheck="false" maxlength="32"
          :placeholder="t('settings.link.codePlaceholder')" :data-testid="`link-input-code-${printer.id}`" />
        <small class="muted">{{ t('settings.link.codeHelp') }}</small>
      </label>
      <label class="tick">
        <input v-model="trust" type="checkbox" :data-testid="`link-trust-${printer.id}`" />
        <span>{{ t('settings.link.trust') }}<br /><small class="muted">{{ t('settings.link.trustHelp') }}</small></span>
      </label>
      <div class="actions">
        <button type="submit" class="btn btn-sm btn-primary" :disabled="!canSend" :data-testid="`link-send-${printer.id}`">
          {{ running ? t('settings.link.checking') : t('settings.link.check') }}
        </button>
        <button type="button" class="btn btn-sm" :disabled="running" @click="editing = false">{{ t('settings.link.cancel') }}</button>
      </div>
    </form>
    <div v-else class="actions">
      <button v-if="auth.can('owner')" type="button" class="btn btn-sm" :disabled="running" :data-testid="`link-change-${printer.id}`" @click="edit">
        {{ t('settings.link.change') }}
      </button>
      <span v-else class="muted small">{{ t('settings.link.ownerOnly') }}</span>
    </div>
  </section>
</template>

<style scoped>
.link-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 14px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
}
h3 {
  font: 600 14px var(--font);
  margin: 0;
}
p {
  margin: 0;
}
.facts {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 4px 12px;
  margin: 0;
  font-size: 13px;
}
.facts dt {
  color: var(--muted);
}
.facts dd {
  margin: 0;
}
.facts code {
  direction: ltr;
  unicode-bidi: isolate;
}
.steps {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 13px;
}
.steps li {
  display: flex;
  align-items: center;
  gap: 8px;
}
.mark {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 2px solid var(--border-strong);
  flex: none;
}
.steps li.ok .mark {
  background: var(--ok);
  border-color: var(--ok);
}
.steps li.fail .mark {
  background: var(--danger);
  border-color: var(--danger);
}
.steps li.warn .mark {
  background: var(--warn);
  border-color: var(--warn);
}
.steps li.running .mark {
  border-color: var(--accent);
  border-top-color: transparent;
  animation: spin 0.9s linear infinite;
}
.steps li.skipped,
.steps li.waiting {
  color: var(--muted);
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
@media (prefers-reduced-motion: reduce) {
  .steps li.running .mark {
    animation: none;
  }
}
.detail {
  font-size: 13px;
  padding: 6px 10px;
  border-inline-start: 3px solid var(--danger);
  background: var(--surface-2);
}
.detail.warn {
  border-color: var(--warn);
}
.result {
  font-size: 13px;
  font-weight: 600;
}
.result.saved {
  color: var(--ok);
}
.form {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.form label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 13px;
}
.form input[type='text'],
.form input[type='password'] {
  max-width: 260px;
}
.form .tick {
  flex-direction: row;
  align-items: flex-start;
  gap: 8px;
}
.actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
}
</style>
