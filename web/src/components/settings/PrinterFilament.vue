<script setup lang="ts">
// Settings › Filament on each printer: what the printer itself reports in each slot (or its one spool), which spool
// from your stock is marked as on it, and "Put a spool on this printer" (the inventory's spools.load command). On the
// Filament page (usedUp) each spool on the printer also has "Used up" (the spool is weighed at 0 and marked empty).
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { vCan } from '@/directives/can'
import { errorText } from '@/lib/api'
import { SWATCH, splitFilament } from '@/lib/colors'
import type { Printer } from '@/lib/types'
import { useConfirm } from '@/stores/confirm'
import { useInventory } from '@/stores/inventory'
import { useToasts } from '@/stores/toasts'

const props = defineProps<{ printer: Printer; usedUp?: boolean }>()
const { t, te } = useI18n()
const inventory = useInventory()
const toasts = useToasts()

const slots = computed(() => {
  const p = props.printer
  if ((p.ams_slots ?? 0) > 0) {
    return Array.from({ length: p.ams_slots ?? 0 }, (_, i) => {
      const f = p.ams_filaments?.[i] ?? ''
      return { label: t('settings.slot', { n: i + 1 }), ...(f ? splitFilament(f) : { material: '', color: '' }) }
    })
  }
  return [{ label: t('settings.onlySpool'), material: p.material, color: p.color }]
})
const onIt = computed(() => inventory.spools.filter((s) => s.status === 'loaded' && s.printer_id === props.printer.id))
const stock = computed(() => inventory.spools.filter((s) => s.status === 'stock'))
const colourName = (c: string) => (te(`colors.${c}`) ? t(`colors.${c}`) : c)

const confirm = useConfirm()
async function finished(sp: { spool_id: string; material: string; color: string }) {
  const name = `${sp.material} ${colourName(sp.color)}`
  if (!(await confirm.ask({ title: t('filament.usedUpTitle', { spool: name }), text: t('filament.usedUpText'), confirmLabel: t('filament.usedUp') }))) return
  try {
    await inventory.adjust(sp.spool_id, 0, 'empty')
    toasts.ok(t('filament.usedUpDone', { spool: name }))
    inventory.reloadSoon()
  } catch (err) {
    toasts.error(t('filament.usedUpFailed'), errorText(err))
  }
}

const putting = ref(false)
const spoolId = ref('')
const slot = ref(1)
const sending = ref(false)
async function put() {
  const sp = stock.value.find((s) => s.spool_id === spoolId.value)
  if (!sp) return
  sending.value = true
  try {
    const where = (props.printer.ams_slots ?? 0) > 0 ? `AMS · slot ${slot.value}` : ''
    await inventory.loadSpool(sp.spool_id, props.printer.id, where)
    toasts.ok(t('settings.putDone', { spool: `${sp.material} ${colourName(sp.color)}`, printer: props.printer.id }))
    putting.value = false
    spoolId.value = ''
    inventory.reloadSoon()
  } catch (err) {
    toasts.error(t('settings.putFailed'), errorText(err))
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <article class="pf panel" :data-testid="`filament-${printer.id}`">
    <header>
      <b translate="no">{{ printer.id }}</b>
      <span class="muted small">{{ printer.filament_reported_at ? t('settings.reports') : t('settings.reportsConfig') }}</span>
    </header>
    <ul class="slots">
      <li v-for="(s, i) in slots" :key="i">
        <span class="muted small">{{ s.label }}</span>
        <span v-if="s.material" class="what">
          <i class="sw" :style="{ background: SWATCH[s.color] ?? 'var(--surface-2)' }" aria-hidden="true" />
          <span translate="no">{{ s.material }}</span> {{ colourName(s.color) }}
        </span>
        <span v-else class="muted">{{ t('settings.empty') }}</span>
      </li>
    </ul>
    <p class="small">
      <span class="muted">{{ t('settings.spoolOn') }}: </span>
      <template v-if="onIt.length">
        <span v-for="sp in onIt" :key="sp.spool_id" class="on">
          <span class="chip" translate="no">{{ sp.material }} {{ colourName(sp.color) }} · {{ Math.round(sp.remaining_grams) }} g</span>
          <button v-if="usedUp" v-can="'operator'" type="button" class="btn btn-sm" :data-testid="`used-up-${sp.spool_id}`" @click="finished(sp)">{{ t('filament.usedUp') }}</button>
        </span>
      </template>
      <span v-else class="muted">{{ t('settings.noSpool') }}</span>
    </p>
    <button v-if="!putting" v-can="'operator'" type="button" class="btn btn-sm" :data-testid="`put-spool-${printer.id}`" @click="putting = true">
      {{ t('settings.putSpool') }}
    </button>
    <div v-else class="put">
      <p v-if="!stock.length" class="muted small">{{ t('settings.noStock') }}</p>
      <template v-else>
        <label class="small">{{ t('settings.pickSpool') }}
          <select v-model="spoolId" class="input" :data-testid="`put-spool-pick-${printer.id}`">
            <option value="" disabled />
            <option v-for="sp in stock" :key="sp.spool_id" :value="sp.spool_id">{{ sp.material }} {{ colourName(sp.color) }} · {{ Math.round(sp.remaining_grams) }} g · {{ sp.spool_id }}</option>
          </select>
        </label>
        <label v-if="(printer.ams_slots ?? 0) > 0" class="small">{{ t('settings.pickSlot') }}
          <select v-model.number="slot" class="input">
            <option v-for="n in printer.ams_slots" :key="n" :value="n">{{ t('settings.slot', { n }) }}</option>
          </select>
        </label>
        <button type="button" class="btn btn-sm btn-primary" :disabled="!spoolId || sending" :data-testid="`put-spool-go-${printer.id}`" @click="put">{{ t('settings.put') }}</button>
      </template>
      <button type="button" class="btn btn-sm" @click="putting = false">{{ t('common.cancel') }}</button>
    </div>
  </article>
</template>

<style scoped>
.pf {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
header {
  display: flex;
  flex-direction: column;
}
.slots {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
  gap: 6px;
}
.slots li {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
}
.what {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.sw {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  border: 1px solid var(--border-strong);
}
.chip {
  margin-inline-end: 6px;
}
.on {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-inline-end: 10px;
}
.put {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 8px;
}
.put label {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
p {
  margin: 0;
}
</style>
