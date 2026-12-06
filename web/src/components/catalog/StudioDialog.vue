<script setup lang="ts">
// Bambu Studio on this PC (GET /api/v1/catalog/studio; personalization agent, printfarm/studio.py): where to save
// sliced exports, what became of each file, and the printer and filament presets Bambu Studio has for this farm.
// The list refreshes every few seconds while the dialog is open (a new export shows up by itself).
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import StudioGuideDialog from '@/components/studio/StudioGuideDialog.vue'
import Icon from '@/components/ui/Icon.vue'
import { errorText } from '@/lib/api'
import { STUDIO_FOLDER, type StudioState } from '@/lib/catalog'
import { useCatalog } from '@/stores/catalog'

const emit = defineEmits<{ close: [] }>()
const { t } = useI18n()
const catalog = useCatalog()

const state = ref<StudioState | null>(null)
const error = ref('')
const tab = ref<'imports' | 'printers' | 'filaments'>('imports')
const guide = ref(false)
const search = ref('')
let timer: ReturnType<typeof setInterval> | null = null

async function load() {
  try {
    state.value = await catalog.studio()
    error.value = ''
  } catch (err) {
    error.value = errorText(err)
  }
}
onMounted(() => {
  void load()
  timer = setInterval(() => void load(), 4000)
})
onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})

const filaments = computed(() => {
  const q = search.value.trim().toLowerCase()
  const all = state.value?.filaments ?? []
  return (q ? all.filter((f) => `${f.name} ${f.type} ${f.vendor}`.toLowerCase().includes(q)) : all).slice(0, 200)
})
const fmt = (n: number | null | undefined, d = 0) => (n == null ? '—' : n.toFixed(d))
</script>

<template>
  <div class="scrim" @click.self="emit('close')" @keydown.esc="emit('close')">
    <section class="dialog" role="dialog" aria-modal="true" aria-labelledby="studio-title" data-testid="studio-dialog">
      <header>
        <h2 id="studio-title">{{ t('studio.title') }}</h2>
        <button type="button" class="icon-btn" :aria-label="t('common.close')" @click="emit('close')"><Icon name="x" /></button>
      </header>

      <div class="how" data-testid="studio-how">
        <b>{{ t('studio.howTitle') }}</b>
        <span>{{ t('studio.how') }}</span>
        <code class="mono" translate="no">{{ STUDIO_FOLDER }}</code>
        <span class="muted small">{{ t('studio.howNew') }}</span>
        <button type="button" class="btn btn-sm guide-btn" data-testid="studio-guide-open" @click="guide = true">{{ t('studioGuide.showMe') }}</button>
      </div>
      <p v-if="error" class="err" role="alert">{{ error }}</p>
      <p v-else-if="state && !state.connected" class="muted small" data-testid="studio-not-connected">{{ t('studio.notConnected') }}</p>
      <p v-else-if="state" class="muted small" data-testid="studio-connected">
        {{ t('studio.connected', { printers: state.printers.length, filaments: state.filaments.length }) }}
      </p>

      <div class="tabs" role="tablist">
        <button v-for="k in (['imports', 'printers', 'filaments'] as const)" :key="k" type="button" role="tab" class="tab"
          :class="{ on: tab === k }" :aria-selected="tab === k" :data-testid="`studio-tab-${k}`" @click="tab = k">
          {{ t(`studio.tab.${k}`) }}
        </button>
      </div>

      <ul v-if="tab === 'imports'" class="list" data-testid="studio-imports">
        <li v-if="state && !state.imports.length" class="muted small">{{ t('studio.noImports') }}</li>
        <li v-for="i in state?.imports ?? []" :key="i.sha256" :data-testid="`studio-import-${i.sha256.slice(0, 8)}`">
          <div class="row">
            <b class="mono name" translate="no">{{ i.file_name }}</b>
            <span class="chip" :class="i.action">{{ t(`studio.action.${i.action}`) }}</span>
          </div>
          <span class="small">{{ i.message }}</span>
          <span v-if="i.details?.filament" class="muted small mono" translate="no">
            {{ t('studio.detail', { sku: i.sku ?? '', printer: i.details.printer_model ?? '?', filament: i.details.filament, grams: fmt(i.details.grams, 1), minutes: fmt(i.details.minutes) }) }}
          </span>
          <span v-if="i.details?.pieces" class="small" :data-testid="`studio-pieces-${i.sha256.slice(0, 8)}`">
            {{ i.details.pieces > 1 ? t('catalog.perPrint', { n: i.details.pieces }) : t('catalog.perPrintOne') }}<template v-if="i.details.max_z_mm"> · {{ t('catalog.tall', { mm: fmt(i.details.max_z_mm) }) }}</template>
          </span>
        </li>
      </ul>

      <table v-else-if="tab === 'printers'" class="table" data-testid="studio-printers">
        <thead><tr><th>{{ t('studio.col.preset') }}</th><th>{{ t('studio.col.bed') }}</th><th>{{ t('studio.col.nozzle') }}</th></tr></thead>
        <tbody>
          <tr v-for="p in state?.printers ?? []" :key="p.name">
            <td translate="no">{{ p.name }}</td>
            <td class="mono">{{ p.bed_mm ? `${p.bed_mm[0]} × ${p.bed_mm[1]} × ${fmt(p.max_z_mm)}` : '—' }}</td>
            <td class="mono">{{ fmt(p.nozzle_mm, 1) }}</td>
          </tr>
        </tbody>
      </table>

      <template v-else>
        <input v-model="search" class="input" type="search" :placeholder="t('studio.search')" data-testid="studio-search" />
        <table class="table" data-testid="studio-filaments">
          <thead><tr><th>{{ t('studio.col.preset') }}</th><th>{{ t('studio.col.type') }}</th><th>{{ t('studio.col.printer') }}</th><th>{{ t('studio.col.cost') }}</th><th>°C</th></tr></thead>
          <tbody>
            <tr v-for="f in filaments" :key="f.name">
              <td translate="no"><span v-if="f.colour" class="swatch" :style="{ background: f.colour }" aria-hidden="true" />{{ f.name }}<span v-if="f.user" class="chip mine">{{ t('studio.mine') }}</span></td>
              <td translate="no">{{ f.type }}</td>
              <td translate="no">{{ f.models.join(', ') }}</td>
              <td class="mono">{{ fmt(f.cost_per_kg, 2) }}</td>
              <td class="mono">{{ fmt(f.nozzle_temp) }}</td>
            </tr>
          </tbody>
        </table>
        <p class="muted small">{{ t('studio.costNote') }}</p>
      </template>
    </section>
    <StudioGuideDialog v-if="guide" pick @close="guide = false" />
  </div>
</template>

<style scoped>
.scrim {
  position: fixed;
  inset: 0;
  background: var(--scrim);
  z-index: 45;
  display: flex;
  align-items: flex-start;
  justify-content: center;
  overflow-y: auto;
  padding: 60px 16px;
}
.dialog {
  width: min(720px, 100%);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
h2 {
  font: 700 17px var(--font-display);
}
.how {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  font-size: 13px;
}
.guide-btn {
  align-self: flex-start;
}
.how code {
  direction: ltr;
  align-self: flex-start;
  padding: 2px 6px;
  border-radius: 4px;
  background: var(--surface-2, var(--bg));
}
.tabs {
  display: flex;
  gap: 6px;
}
.tab {
  min-height: 32px;
  padding: 0 12px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--muted);
  cursor: pointer;
}
.tab.on {
  border-color: var(--accent);
  color: var(--text);
  background: var(--accent-bg);
}
.list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.list li {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 10px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
}
.row {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  align-items: center;
}
.name {
  overflow-wrap: anywhere;
}
.chip {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 999px;
  border: 1px solid var(--border);
  white-space: nowrap;
}
.chip.added,
.chip.updated {
  color: var(--ok);
  border-color: var(--ok);
}
.chip.skipped {
  color: var(--warn);
  border-color: var(--warn);
}
.chip.failed {
  color: var(--danger);
  border-color: var(--danger);
}
.chip.mine {
  margin-inline-start: 6px;
  color: var(--accent);
  border-color: var(--accent);
}
.table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
.table th,
.table td {
  text-align: start;
  padding: 6px 8px;
  border-bottom: 1px solid var(--border);
}
.swatch {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  margin-inline-end: 6px;
  vertical-align: middle;
}
.small {
  font-size: 12px;
}
.err {
  color: var(--danger);
}
</style>
