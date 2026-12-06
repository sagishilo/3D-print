<script setup lang="ts">
// One SKU (design screen 6): its picture (or its footprint on the bed), 7-day demand, print time, filament, Slice now,
// the on-sale switch and the batch toggle.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import StudioGuideDialog from '@/components/studio/StudioGuideDialog.vue'
import Icon from '@/components/ui/Icon.vue'
import ToggleSwitch from '@/components/ui/ToggleSwitch.vue'
import { type CatalogProduct, CATEGORY_LABEL, isDraft, minutes, trendLabel } from '@/lib/catalog'
import { studioFile } from '@/lib/printPlan'
import { DEFAULT_PRESET, PRINTER_PRESET } from '@/lib/studio-guide'
import { shekels } from '@/lib/format'
import { vCan } from '@/directives/can'
import { nicheColor } from '@/lib/niches'
import { useNiche } from '@/stores/niche'
import { useAuth } from '@/stores/auth'

const props = defineProps<{ product: CatalogProduct; qty: number; bed: [number, number] }>()
const emit = defineEmits<{ add: [qty: number]; qty: [qty: number]; slice: []; edit: []; active: [on: boolean]; print: [] }>()
// Print: one piece now. Blocked (no printer can print this file) or switched off: the button is off and the line says why.
const canPrint = computed(() => props.product.active && props.product.print?.state !== 'blocked')
const job = computed(() => props.product.print_job ?? null)
const { t } = useI18n()
const auth = useAuth()
// A picture that fails to load (removed meanwhile) falls back to the footprint drawing.
const broken = ref(false)
watch(() => props.product.image_url, () => (broken.value = false))
const photo = computed(() => (props.product.image_url && !broken.value ? props.product.image_url : null))

const niche = useNiche()
// The one next step a product needs, if any: a draft wants a name and price; an unsliced model wants Bambu Studio.
const draft = computed(() => isDraft(props.product))
const howTo = ref(false)
const guide = ref(false)
const trend = computed(() => trendLabel(props.product))
const trendTone = computed(() => ((props.product.trend_pct ?? 0) < 0 ? 'down' : 'up'))
/** Demand not covered by what is already being printed for stock. */
const suggested = computed(() => Math.max(1, props.product.sold_7d - props.product.in_production))
// The footprint drawn to scale on the bed (a square viewBox of the bed's larger side).
const view = computed(() => Math.max(...props.bed))
const part = computed(() => {
  const [w, d] = props.product.footprint_mm
  const [bw, bd] = props.bed
  return { x: (bw - w) / 2, y: (bd - d) / 2, w, d }
})
</script>

<template>
  <article class="card" :class="{ inactive: !product.active, picked: qty > 0 }" :data-testid="`sku-${product.sku}`" data-tour="sku-card">
    <div v-if="photo" class="thumb photo">
      <img :src="photo" :alt="t('catalog.imageAlt', { name: product.name })" loading="lazy" decoding="async" :data-testid="`sku-image-${product.sku}`" @error="broken = true" />
      <span class="dims-chip mono" translate="no">{{ product.footprint_mm[0] }} × {{ product.footprint_mm[1] }} mm</span>
    </div>
    <svg v-else class="thumb" :viewBox="`0 0 ${view} ${view}`" role="img" :aria-label="t('catalog.footprintAlt', { w: product.footprint_mm[0], d: product.footprint_mm[1], bw: bed[0], bd: bed[1] })">
      <rect class="bed" x="0" y="0" :width="bed[0]" :height="bed[1]" rx="6" />
      <rect class="part" :x="part.x" :y="part.y" :width="part.w" :height="part.d" rx="2" />
      <text class="dims" :x="bed[0] / 2" :y="bed[1] - 10" text-anchor="middle">{{ product.footprint_mm[0] }} × {{ product.footprint_mm[1] }} mm</text>
    </svg>

    <div class="head">
      <div class="titles">
        <b class="name">{{ product.name }}</b>
        <span class="sku mono">{{ product.sku }}</span>
        <span class="niche" :data-testid="`sku-niche-${product.sku}`"><span class="dot" :style="{ background: nicheColor(niche.bySlug[product.niche]) }" />{{ niche.name(product.niche) }}</span>
      </div>
      <span class="tag" :class="product.sliced ? 'ok' : 'warn'" :title="product.sliced ? `sliced${product.printer_model ? ` for ${product.printer_model}` : ''}` : 'model only: a real printer needs it sliced'">
        3MF · {{ product.sliced ? 'sliced' : 'unsliced' }}
      </span>
      <span v-if="product.sliced && (product.pieces ?? 1) > 1" class="tag" :data-testid="`pieces-${product.sku}`">{{ t('catalog.perPrint', { n: product.pieces }) }}</span>
    </div>
    <span class="muted small">{{ CATEGORY_LABEL[product.category] ?? product.category }} · {{ product.material }} {{ product.color }} · {{ shekels(product.price_agorot) }}</span>
    <div v-if="product.source_url || product.licence_status === 'non_commercial' || product.licence_status === 'commercial' || product.trademarks?.length" class="rights">
      <a v-if="product.source_url" class="src small" :href="product.source_url" target="_blank" rel="noopener noreferrer" :data-testid="`source-${product.sku}`">
        <Icon name="external" :size="12" />{{ product.designer ? `${product.designer} · ` : '' }}{{ t('catalog.source') }}
      </a>
      <span v-if="product.licence_status === 'non_commercial'" class="chip warn" :title="product.licence_label" :data-testid="`licence-${product.sku}`">
        {{ product.rights_confirmed_by ? t('catalog.rightsBy', { by: product.rights_confirmed_by }) : t('catalog.licenceNo') }}
      </span>
      <span v-else-if="product.licence_status === 'commercial'" class="chip ok" :title="product.licence_label" :data-testid="`licence-${product.sku}`">{{ t('catalog.licenceOk') }}</span>
      <span v-if="product.trademarks?.length" class="chip warn" :title="t('catalog.brandWarn', { terms: product.trademarks.join(', ') })" :data-testid="`brand-${product.sku}`">™ {{ product.trademarks.join(', ') }}</span>
    </div>

    <dl class="stats">
      <div>
        <dt>Sold 7 d</dt>
        <dd>
          <b class="mono">{{ product.sold_7d }}</b>
          <span v-if="trend" class="trend" :class="trendTone">{{ trend }}</span>
        </dd>
      </div>
      <div>
        <dt>Print</dt>
        <dd class="mono">{{ minutes(product.est_minutes) }}<span v-if="product.estimated" class="est" title="typed in, not from the slicer">~</span></dd>
      </div>
      <div>
        <dt>Filament</dt>
        <dd class="mono">{{ Math.round(product.est_grams) }} g</dd>
      </div>
    </dl>
    <span v-if="product.on_shelf" class="shelf small" :data-testid="`on-shelf-${product.sku}`">{{ product.on_shelf }} on the shelf · sold from stock first</span>
    <span v-if="product.in_production" class="muted small">{{ product.in_production }} in production for stock</span>

    <div class="actions">
      <button v-can="'operator'" type="button" class="btn btn-sm" :disabled="product.sliced" :data-testid="`slice-${product.sku}`" data-tour="sku-slice" @click="emit('slice')">
        {{ product.sliced ? 'Sliced ✓' : 'Slice now' }}
      </button>
      <button v-can="'operator'" type="button" class="btn btn-sm" :aria-label="`Edit ${product.sku}`" @click="emit('edit')"><Icon name="gear" :size="14" /></button>
      <span class="sale" :data-testid="`sale-${product.sku}`">
        <ToggleSwitch
          :model-value="product.active"
          :label="product.active ? t('catalog.switchOffLabel', { sku: product.sku }) : t('catalog.switchOnLabel', { sku: product.sku })"
          :disabled="!auth.can('operator')"
          :data-testid="`active-${product.sku}`"
          @update:model-value="emit('active', $event)"
        />
        <span class="sale-label" :class="{ on: product.active }">{{ product.active ? t('catalog.onSale') : t('catalog.off') }}</span>
      </span>
      <span class="grow" />
      <template v-if="qty > 0">
        <label class="qty">
          <span class="sr-only">Pieces of {{ product.sku }} in the batch</span>
          <input class="input mono" type="number" min="0" max="999" :value="qty" :data-testid="`qty-${product.sku}`" @change="emit('qty', Number(($event.target as HTMLInputElement).value))" />
        </label>
        <button type="button" class="btn btn-sm btn-ok" :data-testid="`in-batch-${product.sku}`" title="Remove from the batch" @click="emit('qty', 0)">In batch ✓</button>
      </template>
      <button v-can="'operator'" v-else type="button" class="btn btn-sm" :disabled="!canPrint" :data-testid="`add-${product.sku}`" data-tour="sku-add" :title="`adds ${suggested}: sold this week minus stock in production`" @click="emit('add', suggested)">
        <Icon name="plus" :size="14" />Add to batch
      </button>
    </div>

    <p v-if="draft" class="next" :data-testid="`next-${product.sku}`">
      <span>{{ t('products.draft') }}</span>
      <button v-can="'operator'" type="button" class="btn btn-sm" :data-testid="`finish-${product.sku}`" @click="emit('edit')">{{ t('products.finish') }}</button>
    </p>
    <div v-else-if="!product.sliced" class="next" :data-testid="`next-${product.sku}`">
      <span>{{ t('products.preparing') }}</span>
      <button type="button" class="btn btn-sm" :aria-expanded="howTo" :data-testid="`howto-${product.sku}`" @click="howTo = !howTo">{{ t('products.howTo') }}</button>
      <p v-if="howTo" class="small howto">{{ t('products.howToText', { file: studioFile(product.sku) }) }}</p>
      <button v-if="howTo" type="button" class="btn btn-sm" :data-testid="`guide-${product.sku}`" @click="guide = true">{{ t('studioGuide.showMe') }}</button>
      <StudioGuideDialog v-if="guide" kind="one" :file="studioFile(product.sku)" :printer="PRINTER_PRESET[product.printer_model ?? ''] ?? DEFAULT_PRESET" @close="guide = false" />
    </div>
    <div class="print-row" :data-testid="`print-row-${product.sku}`">
      <button v-can="'operator'" type="button" class="btn btn-primary print" :disabled="!canPrint" :aria-label="t('catalog.printLabel', { sku: product.sku })" :title="canPrint ? '' : product.print?.message" :data-testid="`print-${product.sku}`" @click="emit('print')">
        <Icon name="play" :size="14" />{{ t('catalog.print') }}
      </button>
      <p class="print-status" :class="job ? 'job' : product.print?.state" role="status" :data-testid="`print-status-${product.sku}`">
        <template v-if="job">
          <b v-if="job.status === 'printing'">{{ t('catalog.printing', { printer: job.printer_id ?? '' }) }}</b>
          <b v-else-if="job.status === 'scheduled'">{{ t('catalog.sending', { printer: job.printer_id ?? '' }) }}</b>
          <template v-else>
            <b>{{ t('catalog.queued') }}</b>
            <span v-if="product.print && product.print.state !== 'ready'">{{ product.print.message }}</span>
          </template>
          <RouterLink class="small" to="/orders">{{ t('catalog.followOrder') }}</RouterLink>
        </template>
        <template v-else-if="!product.active"><span>{{ t('catalog.printOff') }}</span></template>
        <template v-else-if="product.print"><span>{{ product.print.message }}</span></template>
      </p>
    </div>
  </article>
</template>

<style scoped>
.card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface);
  min-width: 0;
}
.card.picked {
  border-color: var(--accent);
}
.card.inactive .thumb,
.card.inactive .head {
  opacity: 0.6;
}
.thumb {
  width: 100%;
  aspect-ratio: 16 / 9;
  background: var(--surface-2, var(--bg));
  border-radius: calc(var(--radius) - 2px);
}
.photo {
  position: relative;
  overflow: hidden;
}
.photo img {
  width: 100%;
  height: 100%;
  object-fit: contain;
  display: block;
}
.dims-chip {
  position: absolute;
  inset-inline-end: 6px;
  bottom: 6px;
  padding: 1px 6px;
  border-radius: 999px;
  font-size: 11px;
  color: var(--muted);
  background: var(--surface);
  border: 1px solid var(--border);
}
.rights {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 8px;
  align-items: center;
}
.src {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--accent);
  text-decoration: none;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.src:hover {
  text-decoration: underline;
}
.chip {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 999px;
  border: 1px solid var(--border);
  white-space: nowrap;
}
.chip.warn {
  color: var(--warn);
  border-color: var(--warn);
}
.chip.ok {
  color: var(--ok);
  border-color: var(--ok);
}
.next {
  margin: 0;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  padding: 6px 8px;
  border-radius: calc(var(--radius) - 2px);
  background: var(--warn-bg);
  color: var(--warn);
  font-size: 12px;
}
.next .howto {
  flex-basis: 100%;
  margin: 0;
  color: var(--text);
}
.print-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.print-row .print {
  width: 100%;
  justify-content: center;
}
.print-status {
  margin: 0;
  font-size: 12px;
  display: flex;
  flex-wrap: wrap;
  gap: 2px 6px;
  align-items: baseline;
  color: var(--muted);
}
.print-status.ready {
  color: var(--ok);
}
.print-status.waits {
  color: var(--warn);
}
.print-status.blocked {
  color: var(--danger);
}
.print-status.job b {
  color: var(--accent);
}
.sale {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.sale-label {
  font-size: 12px;
  color: var(--muted);
}
.sale-label.on {
  color: var(--ok);
}
.bed {
  fill: none;
  stroke: var(--border);
  stroke-width: 2;
  stroke-dasharray: 6 6;
}
.part {
  fill: var(--accent);
  opacity: 0.75;
}
.dims {
  fill: var(--muted);
  font-size: 16px;
  font-family: var(--font-mono, monospace);
}
.head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  align-items: flex-start;
}
.titles {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.shelf {
  color: var(--ok);
}
.niche {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: var(--muted);
}
.niche .dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}
.sku {
  color: var(--muted);
  font-size: 12px;
}
.tag {
  flex-shrink: 0;
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid var(--border);
  white-space: nowrap;
}
.tag.ok {
  color: var(--ok);
  border-color: var(--ok);
}
.tag.warn {
  color: var(--warn);
  border-color: var(--warn);
}
.small {
  font-size: 12px;
}
.stats {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  margin: 0;
}
.stats dt {
  font-size: 11px;
  color: var(--muted);
}
.stats dd {
  margin: 0;
  display: flex;
  gap: 6px;
  align-items: baseline;
}
.trend {
  font-size: 12px;
}
.trend.up {
  color: var(--ok);
}
.trend.down {
  color: var(--danger);
}
.est {
  color: var(--warn);
  margin-inline-start: 2px;
}
.actions {
  display: flex;
  gap: 6px;
  align-items: center;
  flex-wrap: wrap;
  margin-top: auto;
}
.grow {
  flex: 1;
}
.qty .input {
  width: 64px;
}
.btn-ok {
  color: var(--ok);
  border-color: var(--ok);
}
</style>
