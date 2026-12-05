<script setup lang="ts">
// Farm (LAN) / Bambu App (Cloud) for one Bambu printer: what the mode means, the steps on the printer's screen
// before a switch, and after a switch back to Farm a live connection check (connected, or what to look at).
// In Farm mode a printer that does not connect shows the farm's hint (telemetry/link.py) at any time.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { command, errorText } from '@/lib/api'
import { dateTime } from '@/lib/format'
import type { Printer, PrinterMode } from '@/lib/types'
import { vCan } from '@/directives/can'
import { displayStatus } from '@/stores/printers'
import { useToasts } from '@/stores/toasts'

import ModeBadge from './ModeBadge.vue'

const props = defineProps<{ printer: Printer }>()
const { t } = useI18n()
const toasts = useToasts()

const NO_ANSWER_AFTER_MS = 60_000

const mode = computed<PrinterMode>(() => props.printer.op_mode ?? 'farm')
const target = ref<PrinterMode | null>(null)          // the switch being prepared (its steps are shown)
const ticked = ref(false)
const sending = ref(false)
const check = ref<'' | 'checking' | 'connected' | 'slow'>('')
let timer: ReturnType<typeof setTimeout> | null = null

const printing = computed(() => ['printing', 'heating', 'paused'].includes(props.printer.state?.status ?? '') && props.printer.online)
const steps = computed(() => target.value === 'cloud'
  ? [t('printerMode.toCloudStep1'), t('printerMode.toCloudStep2'), t('printerMode.toCloudStep3')]
  : [t('printerMode.toFarmStep1'), t('printerMode.toFarmStep2'), t('printerMode.toFarmStep3')])
const problem = computed(() => mode.value === 'farm' && !props.printer.online ? props.printer.link_problem ?? null : null)

function open(to: PrinterMode) {
  target.value = to
  ticked.value = false
}

function stopTimer() {
  if (timer) clearTimeout(timer)
  timer = null
}

async function send() {
  const to = target.value
  if (!to) return
  sending.value = true
  try {
    await command('printers.mode', { printer_id: props.printer.id, mode: to })
    toasts.info(t('printerMode.switched', { printer: props.printer.id, mode: t(to === 'cloud' ? 'printerMode.cloud' : 'printerMode.farm') }))
    target.value = null
    stopTimer()
    if (to === 'farm') {
      check.value = 'checking'
      timer = setTimeout(() => { if (check.value === 'checking') check.value = 'slow' }, NO_ANSWER_AFTER_MS)
    } else {
      check.value = ''
    }
  } catch (err) {
    toasts.error(t('printerMode.failed'), errorText(err))
  } finally {
    sending.value = false
  }
}

// The check after a switch to Farm: the printer reporting online (and in Farm mode) means connected.
watch(() => [props.printer.online, mode.value, displayStatus(props.printer)] as const, ([online, m]) => {
  if ((check.value === 'checking' || check.value === 'slow') && m === 'farm' && online) {
    check.value = 'connected'
    stopTimer()
  }
  if (m === 'cloud') check.value = ''
})
watch(() => props.printer.id, () => {
  target.value = null
  check.value = ''
  stopTimer()
})
onBeforeUnmount(stopTimer)
</script>

<template>
  <section v-if="printer.vendor === 'bambu'" class="mode-card" data-testid="printer-mode" data-tour="printer-mode">
    <div class="head">
      <h3>{{ t('printerMode.title') }}</h3>
      <ModeBadge :printer="printer" />
    </div>
    <p class="help">{{ mode === 'cloud' ? t('printerMode.cloudHelp') : t('printerMode.farmHelp') }}</p>
    <p v-if="printer.mode_changed_at" class="muted small">
      {{ t('printerMode.changed', { by: printer.mode_changed_by ?? '—', at: dateTime(printer.mode_changed_at) }) }}
    </p>

    <p v-if="check === 'checking'" class="status" role="status" data-testid="mode-check">{{ t('printerMode.checking') }}</p>
    <p v-else-if="check === 'connected'" class="status ok" role="status" data-testid="mode-check">{{ t('printerMode.connected') }}</p>
    <p v-else-if="check === 'slow' && !problem" class="status warn" role="status" data-testid="mode-check">{{ t('printerMode.noAnswer') }}</p>

    <div v-if="problem" class="problem" role="alert" data-testid="link-problem">
      <b>{{ t('printerMode.problem') }}</b>
      <span>{{ problem }}</span>
      <small>{{ t('printerMode.problemHint') }}</small>
    </div>

    <div v-if="target" class="steps" data-testid="mode-steps">
      <h4>{{ target === 'cloud' ? t('printerMode.toCloudTitle', { printer: printer.id }) : t('printerMode.toFarmTitle', { printer: printer.id }) }}</h4>
      <ol>
        <li v-for="(s, i) in steps" :key="i">{{ s }}</li>
      </ol>
      <p v-if="target === 'cloud' && printing" class="status warn">{{ t('printerMode.toCloudPrinting') }}</p>
      <label class="tick">
        <input v-model="ticked" type="checkbox" data-testid="mode-tick" />
        {{ target === 'cloud' ? t('printerMode.toCloudCheck') : t('printerMode.toFarmCheck') }}
      </label>
      <div class="actions">
        <button type="button" class="btn btn-sm btn-primary" :disabled="!ticked || sending" data-testid="mode-confirm" @click="send">
          {{ t('printerMode.confirm') }}
        </button>
        <button type="button" class="btn btn-sm" @click="target = null">{{ t('printerMode.cancel') }}</button>
      </div>
    </div>
    <div v-else class="actions">
      <button v-if="mode === 'farm'" type="button" class="btn btn-sm" data-testid="mode-to-cloud" v-can="'operator'" @click="open('cloud')">
        {{ t('printerMode.toCloud') }}
      </button>
      <button v-else type="button" class="btn btn-sm" data-testid="mode-to-farm" v-can="'operator'" @click="open('farm')">
        {{ t('printerMode.toFarm') }}
      </button>
    </div>
  </section>
</template>

<style scoped>
.mode-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 14px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--bg);
}
.head {
  display: flex;
  align-items: center;
  gap: 8px;
}
h3 {
  font-size: 14px;
}
h4 {
  font-size: 13px;
}
.help,
.small {
  font-size: 13px;
}
.muted {
  color: var(--muted);
}
.status {
  font-size: 13px;
  color: var(--muted);
}
.status.ok {
  color: var(--ok);
}
.status.warn {
  color: var(--warn);
}
.problem {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 8px 10px;
  border-radius: var(--radius-xs);
  background: var(--warn-bg);
  border: 1px solid var(--warn);
  font-size: 13px;
}
.problem small {
  color: var(--muted);
}
.steps {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px;
  border: 1px solid var(--accent-line);
  border-radius: var(--radius-xs);
}
.steps ol {
  padding-inline-start: 20px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 13px;
}
.tick {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  font-size: 13px;
}
.actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
</style>
