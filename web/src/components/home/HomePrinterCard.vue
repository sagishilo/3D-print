<script setup lang="ts">
// One printer on Home: its name, what it is doing in words, the colours loaded on it, and the one button that fits the
// moment (Pause, Resume, I took it off, Print something, How to reconnect, What to check). Details opens Printers.
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink } from 'vue-router'

import ModeBadge from '@/components/fleet/ModeBadge.vue'
import Icon from '@/components/ui/Icon.vue'
import { vCan } from '@/directives/can'
import { command, errorText, printerCommand } from '@/lib/api'
import { SWATCH } from '@/lib/colors'
import { uiLocale } from '@/lib/format'
import { printerCard } from '@/lib/home'
import type { Printer } from '@/lib/types'
import { useConfirm } from '@/stores/confirm'
import { useToasts } from '@/stores/toasts'

const props = defineProps<{ printer: Printer; now: number }>()
const { t, te } = useI18n()
const confirm = useConfirm()
const toasts = useToasts()
const busy = ref(false)

const card = computed(() => printerCard(props.printer, props.now))
const headline = computed(() => t(`home.state.${card.value.state}`, { pct: card.value.progress ?? 0 }))
const help = computed(() => (card.value.state === 'offline' && props.printer.link_problem) || t(`home.help.${card.value.state}`))
const doneAt = computed(() => card.value.doneAt?.toLocaleTimeString(uiLocale(), { hour: '2-digit', minute: '2-digit', hour12: false }) ?? '')
const colourName = (c: string) => (te(`colors.${c}`) ? t(`colors.${c}`) : c)
const linkTo = computed(() => {
  const id = encodeURIComponent(props.printer.id)
  switch (card.value.action) {
    case 'reconnect':
    case 'check':
      return `/settings?printer=${id}#printers`
    case 'print':
      return '/catalog'
    case 'details':
      return `/fleet?printer=${id}`
    default:
      return null
  }
})

async function act() {
  const id = props.printer.id
  const a = card.value.action
  if (a !== 'pause' && a !== 'resume' && a !== 'clear') return
  if (a === 'pause' && !(await confirm.ask({ title: t('home.pauseTitle', { printer: id }), text: t('home.pauseText'), confirmLabel: t('home.action.pause') }))) return
  if (a === 'clear' && !(await confirm.ask({ title: t('home.clearTitle', { printer: id }), text: t('home.clearText'),
    confirmLabel: t('home.action.clear'), requireCheck: t('home.clearCheck') }))) return
  busy.value = true
  try {
    if (a === 'clear') await command('printers.clear_bed', { printer_id: id })
    else await printerCommand(id, a)
    toasts.info(t('home.sent', { printer: id, what: t(`home.action.${a}`) }))
  } catch (err) {
    toasts.error(t('home.failed'), errorText(err))
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <article class="pcard" :class="card.tone" :data-testid="`home-printer-${printer.id}`" :data-state="card.state">
    <header>
      <div class="name">
        <b translate="no">{{ printer.id }}</b>
        <span class="muted small" translate="no">{{ printer.model }}</span>
      </div>
      <ModeBadge :printer="printer" />
    </header>

    <p class="headline" :data-testid="`home-state-${printer.id}`"><span class="dot" aria-hidden="true" />{{ headline }}</p>
    <div v-if="card.progress != null" class="bar" role="progressbar" :aria-valuenow="card.progress" aria-valuemin="0" aria-valuemax="100">
      <span :style="{ width: `${card.progress}%` }" />
    </div>
    <p class="help small">
      <template v-if="doneAt">{{ t('home.doneAt', { time: doneAt }) }} · </template>{{ help }}
    </p>

    <div class="colours small" :data-testid="`home-colours-${printer.id}`">
      <span class="muted">{{ t('home.loaded') }}:</span>
      <span v-for="(c, i) in card.colors" :key="i" class="colour">
        <i class="sw" :style="{ background: SWATCH[c.color] ?? 'var(--surface-2)' }" aria-hidden="true" />
        <span translate="no">{{ c.material }}</span> {{ colourName(c.color) }}
      </span>
      <span v-if="!card.colors.length" class="muted">{{ t('home.nothingLoaded') }}</span>
    </div>

    <footer>
      <RouterLink v-if="linkTo" class="btn" :class="{ 'btn-primary': card.action !== 'details' }" :to="linkTo" :data-testid="`home-act-${printer.id}`">
        {{ t(`home.action.${card.action}`) }}
      </RouterLink>
      <button v-else-if="card.action" v-can="'operator'" type="button" class="btn btn-primary" :disabled="busy" :data-testid="`home-act-${printer.id}`" @click="act">
        <Icon v-if="card.action === 'pause'" name="pause" :size="14" /><Icon v-else-if="card.action === 'resume'" name="play" :size="14" />
        {{ t(`home.action.${card.action}`) }}
      </button>
      <RouterLink class="details small" :to="`/fleet?printer=${encodeURIComponent(printer.id)}`">{{ t('home.details') }}</RouterLink>
    </footer>
  </article>
</template>

<style scoped>
.pcard {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 16px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: inset 0 3px 0 var(--tone, var(--border));
}
.pcard.ok { --tone: var(--ok); }
.pcard.warn { --tone: var(--warn); }
.pcard.danger { --tone: var(--danger); }
.pcard.accent { --tone: var(--accent); }
.pcard.idle { --tone: var(--idle); }
header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}
.name {
  display: flex;
  flex-direction: column;
}
.name b {
  font: 700 16px var(--font-display);
}
.headline {
  margin: 4px 0 0;
  font: 600 17px var(--font);
  display: flex;
  align-items: center;
  gap: 8px;
}
.dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--tone, var(--idle));
  flex: none;
}
.bar {
  height: 8px;
  border-radius: 4px;
  background: var(--surface-2);
  overflow: hidden;
}
.bar span {
  display: block;
  height: 100%;
  background: var(--tone, var(--accent));
}
.help {
  margin: 0;
  color: var(--muted);
}
.colours {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  align-items: center;
}
.colour {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.sw {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  border: 1px solid var(--border-strong);
}
footer {
  margin-top: auto;
  padding-top: 6px;
  display: flex;
  align-items: center;
  gap: 10px;
}
footer .btn {
  min-height: 40px;
}
.details {
  margin-inline-start: auto;
  color: var(--accent);
}
</style>
