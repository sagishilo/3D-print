<script setup lang="ts">
// Instant Catalog (design screen 6): ready-made SKUs from 3MF templates, ranked by 7-day demand; Import 3MF, Slice now,
// and a batch for the shelf: plates, print time and filament as the scheduler would pack them, with what is short.
// Queue batch sends one stock order (catalog.batch) that is prepared and scheduled at once.
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import ProductCard from '@/components/catalog/ProductCard.vue'
import AssignNicheDialog from '@/components/catalog/AssignNicheDialog.vue'
import ProductDialog from '@/components/catalog/ProductDialog.vue'
import StudioDialog from '@/components/catalog/StudioDialog.vue'
import AddModelChooser from '@/components/catalog/AddModelChooser.vue'
import PrintDialog from '@/components/catalog/PrintDialog.vue'
import NicheFilterBar from '@/components/ui/NicheFilterBar.vue'
import Icon from '@/components/ui/Icon.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import { errorText } from '@/lib/api'
import { batchLine, type CatalogProduct, CATEGORY_LABEL, estimateLine, shortages, SORTS } from '@/lib/catalog'
import { useCatalog } from '@/stores/catalog'
import { useNiche } from '@/stores/niche'
import { useConfirm } from '@/stores/confirm'
import { useToasts } from '@/stores/toasts'
import { vCan } from '@/directives/can'
import { useProductActions } from '@/lib/productActions'
import { usePrefs } from '@/stores/prefs'
import { type ProductFilter, productFilter, PRODUCT_FILTERS } from '@/lib/catalog'

const catalog = useCatalog()
const niche = useNiche()
const confirm = useConfirm()
const toasts = useToasts()
const actions = useProductActions()
const prefs = usePrefs()
const { t } = useI18n()

onMounted(() => {
  void catalog.load()
  void catalog.refreshEstimate()
})
watch([() => catalog.category, () => catalog.sort, () => catalog.showInactive], () => void catalog.load())
// Categories are an Expert filter: in Simple mode every category shows.
watch(() => prefs.expert, (on) => { if (!on) catalog.category = null }, { immediate: true })

const dialog = ref<{ product: CatalogProduct | null; linkFirst?: boolean } | null>(null)
const assigning = ref(false)
const studioOpen = ref(false)
const choosing = ref(false)
// More: the less used actions (Assign niche). Closes on a click outside it.
const moreOpen = ref(false)
const moreEl = ref<HTMLElement | null>(null)
const outside = (e: MouseEvent) => {
  if (moreOpen.value && moreEl.value && !moreEl.value.contains(e.target as Node)) moreOpen.value = false
}
onMounted(() => document.addEventListener('click', outside))
onUnmounted(() => document.removeEventListener('click', outside))
const printing = ref<CatalogProduct | null>(null)
// All · Ready to print · Needs your input (switched off, or no price yet: the drafts) · Needs preparing (not sliced)
const filter = ref<ProductFilter>('all')
const shown = computed(() => catalog.products.filter((p) => productFilter(p, filter.value)))
const filterCount = (f: ProductFilter) => catalog.products.filter((p) => productFilter(p, f)).length
function pick(f: ProductFilter) {
  filter.value = f
  if (f === 'input') catalog.showInactive = true
}
function chose(way: 'studio' | 'upload' | 'link') {
  choosing.value = false
  if (way === 'studio') studioOpen.value = true
  else dialog.value = { product: null, linkFirst: way === 'link' }
}
const route = useRoute()
const router = useRouter()
// ?new=1 (the command palette): open Import 3MF once.
if (route.query.new === '1') {
  dialog.value = { product: null }
  void router.replace({ query: {} })
}
// ?show=drafts (Home's "new products from Bambu Studio"): the switched-off products too, where the drafts are.
if (route.query.show === 'drafts') {
  catalog.showInactive = true
  filter.value = 'input'
  void router.replace({ query: {} })
}
const bed = computed<[number, number]>(() => catalog.estimate?.bed_mm ?? [256, 256])
const total = computed(() => Object.values(catalog.counts).reduce((a, b) => a + b, 0))
const est = computed(() => catalog.estimate)
const short = computed(() => (est.value ? shortages(est.value) : []))

async function slice(p: CatalogProduct) {
  try {
    await catalog.slice(p.sku)
    toasts.info(`Slicing ${p.sku}`, 'The product updates by itself when it is done.')
  } catch (err) {
    toasts.error('Slice failed', errorText(err))
  }
}

async function queue() {
  const e = est.value
  if (!e) return
  const warn = [
    ...short.value,
    ...(e.unsliced.length ? [`${e.unsliced.join(', ')} not sliced: real printers refuse them`] : []),
    ...(e.too_big.length ? [`${e.too_big.join(', ')} larger than the bed`] : []),
  ]
  const ok = await confirm.ask({
    title: 'Queue this batch?',
    text: `${e.pieces} piece${e.pieces === 1 ? '' : 's'} for stock: ${estimateLine(e)}. It goes straight to the printers' queue (no approval gates) and shows on the Order Pipeline as a stock order.${warn.length ? ` Note: ${warn.join('; ')}.` : ''}`,
    confirmLabel: 'Queue batch',
  })
  if (!ok) return
  try {
    const r = await catalog.queueBatch()
    toasts.ok('Batch queued', `Stock order stk-${r.command_id.slice(0, 8)} · follow it on the Order Pipeline`)
  } catch (err) {
    toasts.error('Batch not queued', errorText(err))
  }
}
</script>

<template>
  <div class="page-head">
    <div>
      <h1>{{ t('nav.catalog') }}</h1>
      <p v-if="prefs.expert">Local 3MF templates · ranked by units sold in the last 7 days · batches packed the way the scheduler packs plates</p>
      <p v-else>{{ t('pages.catalogSub') }}</p>
    </div>
    <div class="head-actions">
      <div v-can="'operator'" ref="moreEl" class="more">
        <button type="button" class="btn" :aria-expanded="moreOpen" aria-haspopup="true" data-testid="catalog-more" @click="moreOpen = !moreOpen">
          {{ t('products.more') }}<Icon name="chevron-down" :size="14" />
        </button>
        <div v-if="moreOpen" class="menu" data-testid="catalog-more-menu">
          <button type="button" class="btn" data-testid="assign-niche" data-tour="catalog-assign-niche" :disabled="!catalog.products.length" @click="assigning = true; moreOpen = false"><Icon name="tag" :size="14" />Assign niche</button>
        </div>
      </div>
      <button type="button" class="btn btn-primary" data-testid="add-model" data-tour="catalog-add-model" @click="choosing = true"><Icon name="plus" :size="14" />{{ t('products.addModel') }}</button>
    </div>
  </div>

  <NicheFilterBar what="products of this niche and the ones tagged with it" />
  <div class="toolbar">
    <div class="cats" role="group" :aria-label="t('products.show')" data-testid="product-filters">
      <button v-for="f in PRODUCT_FILTERS" :key="f.key" type="button" class="cat" :class="{ on: filter === f.key }" :aria-pressed="filter === f.key"
        :data-testid="`filter-${f.key}`" @click="pick(f.key)">
        {{ t(f.label) }} <span class="n">{{ filterCount(f.key) }}</span>
      </button>
    </div>
    <div class="right">
      <label class="small muted check"><input v-model="catalog.showInactive" type="checkbox" /> switched off too</label>
      <label class="sort">
        <span class="sr-only">Sort</span>
        <select v-model="catalog.sort" class="select" data-testid="sort">
          <option v-for="s in SORTS" :key="s.key" :value="s.key">Sort: {{ s.label }}</option>
        </select>
      </label>
    </div>
  </div>
  <div v-if="prefs.expert" class="toolbar">
    <div class="cats" role="group" aria-label="Category" data-tour="catalog-categories">
      <button type="button" class="cat" :class="{ on: catalog.category === null }" :aria-pressed="catalog.category === null" @click="catalog.category = null">
        All <span class="n">{{ total }}</span>
      </button>
      <button
        v-for="c in catalog.categories.filter((c) => catalog.counts[c] || catalog.category === c)"
        :key="c"
        type="button"
        class="cat"
        :class="{ on: catalog.category === c }"
        :aria-pressed="catalog.category === c"
        @click="catalog.category = c"
      >
        {{ CATEGORY_LABEL[c] ?? c }} <span class="n">{{ catalog.counts[c] ?? 0 }}</span>
      </button>
    </div>
  </div>

  <p v-if="catalog.error" class="err" role="alert">{{ catalog.error }}</p>

  <div class="grid" :class="{ padded: catalog.inBatch.length }">
    <ProductCard
      v-for="p in shown"
      :key="p.sku"
      :product="p"
      :qty="catalog.batch[p.sku] ?? 0"
      :bed="bed"
      @add="catalog.setQty(p.sku, $event)"
      @qty="catalog.setQty(p.sku, $event)"
      @slice="slice(p)"
      @edit="dialog = { product: p }"
      @active="actions.setActive(p, $event)"
      @print="printing = p"
    />
  </div>
  <EmptyState v-if="catalog.loaded && !catalog.products.length && !catalog.error && niche.current && !catalog.category" icon="tag"
    :title="`No products in ${niche.name(niche.current)} yet`" text="Assign products to this niche (Assign niche, or Edit on a product), or show every niche." action-label="Show all" @action="niche.set(null)" />
  <EmptyState v-else-if="catalog.loaded && !catalog.products.length && !catalog.error && catalog.category" icon="grid"
    title="No products in this category" text="Choose another category, or All." action-label="Show all" @action="catalog.category = null" />
  <EmptyState v-else-if="catalog.loaded && !catalog.products.length && !catalog.error" icon="grid" title="No products yet"
    text="Import a 3MF: best a plate sliced in Bambu Studio or OrcaSlicer, so it prints as is."
    :action-label="t('products.addModel')" @action="choosing = true" />
  <EmptyState v-else-if="catalog.loaded && catalog.products.length && !shown.length" icon="grid" :title="t('products.noneInFilter')"
    :text="t('products.noneInFilterText')" :action-label="t('products.all')" @action="filter = 'all'" />

  <section v-if="catalog.inBatch.length" class="batch" aria-label="Batch" data-testid="batch-bar">
    <div class="what">
      <b>Batch · {{ catalog.inBatch.length }} SKU{{ catalog.inBatch.length === 1 ? '' : 's' }}</b>
      <span class="muted mono small">{{ batchLine(catalog.batch) }}</span>
    </div>
    <div class="est" data-testid="batch-estimate">
      <span v-if="est" class="mono">{{ estimateLine(est) }}</span>
      <span v-else-if="catalog.estimateError" class="text-danger small">{{ catalog.estimateError }}</span>
      <span v-else class="muted small">estimating…</span>
      <span v-for="s in short" :key="s" class="warn-pill" data-testid="batch-short"><Icon name="alert" :size="12" />{{ s }}</span>
      <span v-if="est?.unsliced.length" class="note small" :title="est.unsliced.join(', ')">{{ est.unsliced.length }} unsliced</span>
      <span v-if="est?.too_big.length" class="text-danger small">too big for the bed: {{ est.too_big.join(', ') }}</span>
    </div>
    <div class="go">
      <button type="button" class="btn" data-tour="batch-clear" @click="catalog.clearBatch()">Clear</button>
      <button v-can="'operator'" type="button" class="btn btn-primary" :disabled="!est || !est.pieces" data-testid="queue-batch" @click="queue">Queue batch</button>
    </div>
  </section>

  <ProductDialog v-if="dialog" :product="dialog.product" :categories="catalog.categories" :link-first="dialog.linkFirst" @close="dialog = null" />
  <StudioDialog v-if="studioOpen" @close="studioOpen = false; catalog.reloadSoon()" />
  <AddModelChooser v-if="choosing" @close="choosing = false" @studio="chose('studio')" @upload="chose('upload')" @link="chose('link')" />
  <PrintDialog v-if="printing" :product="printing" @close="printing = null" />
  <AssignNicheDialog v-if="assigning" :products="catalog.products" @close="assigning = false" />
</template>

<style scoped>
.head-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.more {
  position: relative;
}
.more .menu {
  position: absolute;
  inset-inline-end: 0;
  top: calc(100% + 4px);
  z-index: 30;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 8px;
  min-width: 180px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
}
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.cats {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}
.cat {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  min-height: 34px;
  padding: 0 12px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--muted);
  font: 500 13px var(--font);
  cursor: pointer;
}
.cat.on {
  border-color: var(--accent);
  color: var(--text);
  background: var(--accent-bg);
}
.cat .n {
  font: 500 11px var(--font-mono);
  color: var(--muted);
}
.right {
  display: flex;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
}
.check {
  display: flex;
  gap: 6px;
  align-items: center;
}
.small {
  font-size: 12px;
}
.err {
  color: var(--danger);
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(250px, 100%), 1fr));
  gap: 12px;
}
.grid.padded {
  padding-bottom: 110px;
}
.batch {
  position: sticky;
  bottom: 12px;
  z-index: 20;
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  padding: 12px 16px;
  border: 1px solid var(--accent);
  border-radius: var(--radius);
  background: var(--surface);
  box-shadow: var(--shadow);
}
.what {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.what .small {
  overflow-wrap: anywhere;
}
.est {
  flex: 1;
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
  font-size: 13px;
}
.warn-pill {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--warn-bg);
  color: var(--warn);
  font-size: 12px;
}
.note {
  color: var(--warn);
}
.go {
  display: flex;
  gap: 8px;
}
</style>
