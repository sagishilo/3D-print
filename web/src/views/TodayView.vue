<script setup lang="ts">
// Home: the start page, for someone with no technical background. One sentence on how the farm is doing; the
// getting-started checklist (until it is done); one card per printer saying what it is doing, with the one button
// that fits; "Needs you" (Today's work, one sentence and one button each); quick actions.
// Expert mode keeps the full Today below: the KPI strip, 7 days of momentum, and every task in one filterable table.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink } from 'vue-router'

import HomePrinterCard from '@/components/home/HomePrinterCard.vue'
import DayBars from '@/components/today/DayBars.vue'
import RankBars from '@/components/today/RankBars.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import Icon from '@/components/ui/Icon.vue'
import NicheFilterBar from '@/components/ui/NicheFilterBar.vue'
import { vCan } from '@/directives/can'
import { api, errorText } from '@/lib/api'
import { checklist, farmCounts, summaryParts } from '@/lib/home'
import { shekels } from '@/lib/format'
import { nicheColor } from '@/lib/niches'
import { CATEGORY, FILTERS, KIND_ICON, matches, STAGE_SHORT, type TaskFilter, type TodayAction, type TodayItem, waited } from '@/lib/today'
import { useAuth } from '@/stores/auth'
import { useConfirm } from '@/stores/confirm'
import { useNiche } from '@/stores/niche'
import { useInventory } from '@/stores/inventory'
import { usePrefs } from '@/stores/prefs'
import { usePrinters } from '@/stores/printers'
import { useToday } from '@/stores/today'
import { useToasts } from '@/stores/toasts'

const today = useToday()
const auth = useAuth()
const niche = useNiche()
const confirm = useConfirm()
const toasts = useToasts()
const prefs = usePrefs()
const printers = usePrinters()
const inventory = useInventory()
const { t } = useI18n()

// "done ≈ 14:30" moves with the clock
const now = ref(Date.now())
let tick: ReturnType<typeof setInterval> | null = null
const products = ref<number | null>(null)
onMounted(() => {
  void today.load()
  void inventory.load()
  void api<{ counts: Record<string, number> }>('/api/v1/catalog/products?include_inactive=true')
    .then((r) => (products.value = Object.values(r.counts ?? {}).reduce((a, b) => a + b, 0))).catch(() => undefined)
  tick = setInterval(() => (now.value = Date.now()), 30_000)
})
onBeforeUnmount(() => {
  if (tick) clearInterval(tick)
})

const s = computed(() => today.summary)
const greeting = computed(() => {
  const h = new Date().getHours()
  const g = t(h < 12 ? 'home.morning' : h < 18 ? 'home.afternoon' : 'home.evening')
  return auth.displayName ? t('home.greeting', { greeting: g, name: auth.displayName }) : g
})
const counts = computed(() => farmCounts(printers.list, now.value))
const summary = computed(() => summaryParts(counts.value, today.count)
  .map(([k, n]) => t(`home.summary.${k}`, { n }, n)).join(' · '))

// ---------------------------------------------------------------- getting started (hidden once done or dismissed)
const START_KEY = 'pf-home-start-hidden'
const startHidden = ref((() => {
  try {
    return localStorage.getItem(START_KEY) === '1'
  } catch {
    return false
  }
})())
const steps = computed(() => checklist({
  printersConnected: printers.list.some((p) => p.online && p.op_mode !== 'cloud'),
  filamentLoaded: inventory.spools.some((x) => x.status === 'loaded') || printers.list.some((p) => !!p.filament_reported_at),
  hasProduct: (products.value ?? 0) > 0,
  printedSomething: (s.value?.week ?? []).some((d) => d.orders > 0) || counts.value.printing > 0,
}))
const stepsDone = computed(() => steps.value.filter((x) => x.done).length)
const showStart = computed(() => !startHidden.value && products.value !== null && stepsDone.value < steps.value.length)
function hideStart() {
  startHidden.value = true
  try {
    localStorage.setItem(START_KEY, '1')
  } catch {
    /* storage blocked: hidden for this visit */
  }
}

// ---------------------------------------------------------------- needs you (Simple mode)
const NEEDS_SHOWN = 6
const needsAll = ref(false)

// ---------------------------------------------------------------- tasks
const tasks = computed<TodayItem[]>(() => [...today.groups.now, ...today.groups.today, ...today.groups.week])
const needs = computed(() => (needsAll.value ? tasks.value : tasks.value.slice(0, NEEDS_SHOWN)))
const filter = ref<TaskFilter>('all')
const shown = computed(() => tasks.value.filter((t) => matches(t, filter.value)))
const countOf = (f: TaskFilter) => tasks.value.filter((t) => matches(t, f)).length
const PRIORITY_LABEL = { now: 'Now', today: 'Today', week: 'This week' } as const

// ---------------------------------------------------------------- KPIs and charts
const stockAlerts = computed(() => (s.value ? s.value.alerts.filament + s.value.alerts.parts + s.value.alerts.shelf : 0))
const revenueDays = computed(() => (s.value?.week ?? []).map((d) => ({ day: d.day, value: d.revenue_agorot ?? 0 })))
const orderDays = computed(() => (s.value?.week ?? []).map((d) => ({ day: d.day, value: d.orders })))
const breakdown = ref<'stage' | 'niche'>('stage')
const stageRows = computed(() => (s.value?.stages ?? []).filter((x) => x.count > 0)
  .map((x) => ({ key: x.state, label: STAGE_SHORT[x.state] ?? x.state, value: x.count, to: '/orders' })))
const nicheRows = computed(() => (s.value?.niches ?? []).filter((x) => x.revenue_agorot > 0)
  .map((x) => ({ key: x.niche, label: x.name, value: x.revenue_agorot, color: `var(--niche-${x.color})` })))
const count = (v: number) => String(v)
const money = (v: number) => shekels(v).replace(/\.00$/, '')

async function run(item: TodayItem, action: TodayAction = item.action) {
  if (action.type === 'approvals') {
    window.dispatchEvent(new CustomEvent('pf:open-approvals'))
    return
  }
  if (action.type !== 'command') return
  const ok = await confirm.ask({ title: item.title, text: action.confirm, confirmLabel: action.label })
  if (!ok) return
  try {
    await today.act(item, action)
    toasts.info(`${action.label}: sent`, 'Today updates when the agent confirms.')
  } catch (err) {
    toasts.error(`${action.label} failed`, errorText(err))
  }
}
</script>

<template>
  <div class="page-head">
    <div>
      <h1>{{ t('home.title') }}</h1>
      <p data-testid="home-summary">{{ greeting }} · {{ summary }}</p>
    </div>
    <button type="button" class="btn btn-sm" data-testid="today-refresh" @click="today.load(), printers.load()"><Icon name="refresh" :size="14" />{{ t('home.refresh') }}</button>
  </div>
  <p v-if="today.error" class="err" role="alert">{{ today.error }}</p>

  <!-- ------------------------------------------------ getting started -->
  <section v-if="showStart" class="panel start" data-testid="home-start" data-tour="home-start">
    <div class="panel-head">
      <h2>{{ t('home.start') }}</h2>
      <span class="panel-note">{{ t('home.startDone', { done: stepsDone, all: steps.length }) }}</span>
      <button type="button" class="btn btn-sm hide" data-testid="home-start-hide" @click="hideStart">{{ t('home.hide') }}</button>
    </div>
    <ol class="steps">
      <li v-for="(st, i) in steps" :key="st.id" :class="{ done: st.done }" :data-testid="`home-step-${st.id}`" :data-done="st.done">
        <span class="num" aria-hidden="true"><Icon v-if="st.done" name="check" :size="14" /><template v-else>{{ i + 1 }}</template></span>
        <RouterLink :to="st.to" class="step-text">
          <b>{{ t(`home.step.${st.id}`) }}</b>
          <span class="muted small">{{ t(`home.stepHelp.${st.id}`) }}</span>
        </RouterLink>
      </li>
    </ol>
  </section>

  <!-- ------------------------------------------------ printers -->
  <section class="home-printers" data-testid="home-printers" data-tour="home-printers">
    <h2 class="sec">{{ t('home.printers') }}</h2>
    <div v-if="printers.list.length" class="pcards">
      <HomePrinterCard v-for="p in printers.list" :key="p.id" :printer="p" :now="now" />
    </div>
    <div v-else-if="!printers.loading" class="panel none">
      <span class="muted">{{ t('home.noPrinters') }}</span>
      <RouterLink v-can="'operator'" class="btn btn-primary" to="/fleet/add">{{ t('home.connect') }}</RouterLink>
    </div>
  </section>

  <div class="home-grid" :class="{ expert: prefs.expert }">
    <!-- ---------------------------------------------- needs you (Simple mode; Expert has the full table below) -->
    <section v-if="!prefs.expert" class="panel needs" data-testid="home-needs" data-tour="home-needs">
      <div class="panel-head">
        <h2>{{ t('home.needs') }} <span v-if="tasks.length" class="count" :class="{ urgent: today.urgent }">{{ tasks.length }}</span></h2>
      </div>
      <ul v-if="tasks.length" class="needs-list">
        <li v-for="i in needs" :key="i.id" :class="i.priority" :data-testid="`today-item-${i.id}`">
          <span class="ic" aria-hidden="true"><Icon :name="KIND_ICON[i.kind] ?? 'alert'" :size="16" /></span>
          <span class="what">
            <b>{{ i.title }}</b>
            <span class="muted small">{{ i.why }}</span>
          </span>
          <span class="act">
            <RouterLink v-if="i.action.type === 'link'" class="btn btn-sm" :class="{ 'btn-primary': i.priority === 'now' }" :to="i.action.to" :data-testid="`today-go-${i.id}`">{{ i.action.label }}</RouterLink>
            <button v-else v-can="i.min_role" type="button" class="btn btn-sm" :class="{ 'btn-primary': i.priority !== 'week' }" :data-testid="`today-act-${i.id}`" @click="run(i)">{{ i.action.label }}</button>
            <button v-if="i.meta?.alt" v-can="i.min_role" type="button" class="btn btn-sm" :data-testid="`today-alt-${i.id}`" @click="run(i, i.meta.alt)">{{ i.meta.alt.label }}</button>
          </span>
        </li>
      </ul>
      <p v-else-if="today.loaded && !today.error" class="muted none-text" data-testid="today-clear">{{ t('home.needsNone') }}</p>
      <button v-if="tasks.length > NEEDS_SHOWN" type="button" class="link more" data-testid="home-needs-all" @click="needsAll = !needsAll">
        {{ needsAll ? t('home.needsLess') : t('home.needsAll', { n: tasks.length }) }}
      </button>
    </section>

    <!-- ---------------------------------------------- quick actions -->
    <section class="panel quick" data-testid="home-quick" data-tour="home-quick">
      <div class="panel-head"><h2>{{ t('home.quick') }}</h2></div>
      <div class="qgrid">
        <RouterLink class="qa" to="/catalog?new=1" data-testid="quick-add"><Icon name="plus" :size="20" /><b>{{ t('home.quickAdd') }}</b><span class="muted small">{{ t('home.quickAddHelp') }}</span></RouterLink>
        <RouterLink class="qa" to="/catalog" data-testid="quick-print"><Icon name="play" :size="20" /><b>{{ t('home.quickPrint') }}</b><span class="muted small">{{ t('home.quickPrintHelp') }}</span></RouterLink>
        <RouterLink class="qa" to="/settings#filament" data-testid="quick-filament"><Icon name="disc" :size="20" /><b>{{ t('home.quickFilament') }}</b><span class="muted small">{{ t('home.quickFilamentHelp') }}</span></RouterLink>
        <RouterLink class="qa" to="/settings" data-testid="quick-settings"><Icon name="sliders" :size="20" /><b>{{ t('home.quickSettings') }}</b><span class="muted small">{{ t('home.quickSettingsHelp') }}</span></RouterLink>
      </div>
    </section>
  </div>

  <template v-if="prefs.expert">
  <NicheFilterBar what="orders, revenue and stock of this niche · printers and alerts stay farm-wide" />

  <!-- ------------------------------------------------ at a glance -->
  <div class="kpis" data-tour="today-kpis">
    <RouterLink class="kpi" to="/live" data-testid="kpi-printers">
      <span class="k-label">Printers at work</span>
      <b class="k-value">{{ s ? `${s.printers.printing}/${s.printers.online}` : '—' }}<small v-if="s"> printing</small></b>
      <span class="meter" role="meter" :aria-valuenow="s?.printers.utilization_pct ?? 0" aria-valuemin="0" aria-valuemax="100" :aria-label="`Utilization ${s?.printers.utilization_pct ?? 0}%`">
        <span :style="{ width: `${s?.printers.utilization_pct ?? 0}%` }" />
      </span>
      <span class="k-sub">{{ s ? `${s.printers.utilization_pct}% busy${s.printers.total > s.printers.online ? ` · ${s.printers.total - s.printers.online} offline` : ''}` : '' }}</span>
    </RouterLink>
    <button type="button" class="kpi" :class="{ urgent: today.urgent > 0 }" :aria-pressed="filter === 'now'" data-testid="kpi-urgent" @click="filter = filter === 'now' ? 'all' : 'now'">
      <span class="k-label">Urgent now</span>
      <b class="k-value">{{ today.urgent }}<small> task{{ today.urgent === 1 ? '' : 's' }}</small></b>
      <span class="k-sub">{{ today.urgent ? 'stops the farm until someone acts' : 'nothing urgent' }} · {{ today.count }} in all</span>
    </button>
    <RouterLink class="kpi" to="/orders" data-testid="kpi-orders">
      <span class="k-label">Today's orders{{ niche.current ? ` · ${niche.name(niche.current)}` : '' }}</span>
      <b class="k-value">{{ s?.orders_today ?? '—' }}<small> order{{ s?.orders_today === 1 ? '' : 's' }}</small></b>
      <span class="k-sub">{{ s?.revenue_today_agorot != null ? `${money(s.revenue_today_agorot)} received today (net)` : 'new orders since midnight' }}</span>
    </RouterLink>
    <RouterLink class="kpi" :class="{ warn: stockAlerts > 0 }" to="/filament" data-testid="kpi-stock">
      <span class="k-label">Stock alerts</span>
      <b class="k-value">{{ s ? stockAlerts : '—' }}<small v-if="s"> open</small></b>
      <span class="k-sub">{{ s ? `${s.alerts.filament} filament · ${s.alerts.parts} parts · ${s.alerts.shelf} shelf` : '' }}</span>
    </RouterLink>
  </div>

  <!-- ------------------------------------------------ momentum and where work piles up -->
  <div v-if="s" class="charts">
    <section class="panel" data-testid="today-trend" data-tour="today-trend">
      <div class="panel-head"><h2>Last 7 days</h2><span class="panel-note">{{ niche.current ? niche.name(niche.current) : 'all niches' }} · today on the right</span></div>
      <div class="multiples">
        <DayBars v-if="s.money" title="Revenue (net)" :points="revenueDays" :format="money" testid="chart-revenue" />
        <DayBars title="New orders" :points="orderDays" :format="count" testid="chart-orders" />
      </div>
    </section>
    <section class="panel" data-testid="today-breakdown" data-tour="today-breakdown">
      <div class="panel-head">
        <h2>{{ breakdown === 'stage' ? 'Open orders by stage' : 'Revenue by niche · 7 days' }}</h2>
        <div v-if="s.money" class="seg" role="group" aria-label="Breakdown">
          <button type="button" :aria-pressed="breakdown === 'stage'" data-testid="breakdown-stage" @click="breakdown = 'stage'">Stage</button>
          <button type="button" :aria-pressed="breakdown === 'niche'" data-testid="breakdown-niche" @click="breakdown = 'niche'">Niche</button>
        </div>
      </div>
      <RankBars v-if="breakdown === 'stage'" :rows="stageRows" :format="count" testid="stages" empty="No open orders." />
      <RankBars v-else :rows="nicheRows" :format="money" testid="niches" empty="No revenue in the last 7 days." />
    </section>
  </div>

  <!-- ------------------------------------------------ tasks -->
  <section class="panel tasks" data-testid="today-tasks" data-tour="today-tasks">
    <div class="panel-head">
      <h2>Tasks</h2>
      <div class="pills" role="tablist" aria-label="Filter tasks" data-tour="today-filters">
        <button v-for="f in FILTERS" :key="f.id" type="button" role="tab" class="pill" :class="{ on: filter === f.id, urgent: f.id === 'now' && countOf('now') > 0 }"
          :aria-selected="filter === f.id" :data-testid="`filter-${f.id}`" @click="filter = f.id">
          {{ f.label }} <span class="n">{{ countOf(f.id) }}</span>
        </button>
      </div>
    </div>
    <div v-if="shown.length" class="table" role="table" aria-label="Tasks">
      <div class="row head" role="row">
        <span role="columnheader">Priority</span><span role="columnheader">Category</span><span role="columnheader">Task</span><span role="columnheader" class="sr-only">Action</span>
      </div>
      <div v-for="i in shown" :key="i.id" class="row" :class="i.priority" role="row" :data-testid="`today-item-${i.id}`">
        <span role="cell"><span class="badge" :class="i.priority">{{ PRIORITY_LABEL[i.priority] }}</span></span>
        <span role="cell" class="cat"><Icon :name="KIND_ICON[i.kind] ?? 'alert'" :size="14" />{{ CATEGORY[i.kind]?.label ?? i.kind }}</span>
        <span role="cell" class="what">
          <b>{{ i.title }}</b>
          <span class="muted small">
            {{ i.why }}
            <template v-if="i.age_s > 600"> · waiting {{ waited(i.age_s) }}</template>
            <span v-if="i.niche" class="niche"><i :style="{ background: nicheColor(niche.bySlug[i.niche]) }" />{{ niche.name(i.niche) }}</span>
            <span v-if="i.expert" class="tech">technical</span>
          </span>
        </span>
        <span role="cell" class="act">
          <RouterLink v-if="i.action.type === 'link'" class="btn btn-sm" :to="i.action.to" :data-testid="`today-go-${i.id}`">{{ i.action.label }}</RouterLink>
          <button v-else v-can="i.min_role" type="button" class="btn btn-sm" :class="{ 'btn-primary': i.priority !== 'week' }" :data-testid="`today-act-${i.id}`" @click="run(i)">{{ i.action.label }}</button>
          <button v-if="i.meta?.alt" v-can="i.min_role" type="button" class="btn btn-sm" :data-testid="`today-alt-${i.id}`" @click="run(i, i.meta.alt)">{{ i.meta.alt.label }}</button>
        </span>
      </div>
    </div>
    <p v-else-if="tasks.length" class="muted empty-filter" data-testid="filter-empty">Nothing in this filter. <button type="button" class="link" @click="filter = 'all'">Show all</button></p>
    <EmptyState v-else-if="today.loaded && !today.error" icon="check" title="All clear"
      text="No bed to clear, no order waiting, nothing low on stock. New work shows here the moment it appears." data-testid="today-clear" />
  </section>
  </template>
</template>

<style scoped>
/* ---------- Home */
.sec {
  font: 600 15px var(--font);
  margin: 0 0 10px;
}
.home-printers {
  margin-bottom: var(--gap);
}
.pcards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: var(--gap);
}
.none {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.home-grid {
  display: grid;
  grid-template-columns: minmax(0, 3fr) minmax(0, 2fr);
  gap: var(--gap);
  margin-bottom: var(--gap);
  align-items: start;
}
.home-grid.expert {
  grid-template-columns: minmax(0, 1fr);
}
.start {
  margin-bottom: var(--gap);
}
.start .hide {
  margin-inline-start: auto;
}
.steps {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 10px;
}
.steps li {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  padding: 10px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
}
.steps li.done {
  opacity: 0.65;
}
.steps .num {
  flex: none;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--accent-bg);
  border: 1px solid var(--accent-line);
  font-weight: 700;
  font-size: 12px;
}
.steps li.done .num {
  background: var(--ok);
  border-color: var(--ok);
  color: var(--on-accent);
}
.step-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  color: var(--text);
  text-decoration: none;
}
.count {
  display: inline-block;
  min-width: 22px;
  padding: 0 7px;
  border-radius: 999px;
  background: var(--surface-2);
  border: 1px solid var(--border);
  font-size: 12px;
  text-align: center;
}
.count.urgent {
  background: var(--danger);
  border-color: var(--danger);
  color: var(--on-accent);
}
.needs-list {
  list-style: none;
  margin: 0;
  padding: 0;
}
.needs-list li {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  gap: 12px;
  align-items: center;
  padding: 12px 4px;
  border-top: 1px solid var(--border);
}
.needs-list li:first-child {
  border-top: 0;
}
.needs-list li.now .ic {
  color: var(--danger-text);
}
.ic {
  color: var(--muted);
}
.none-text {
  padding: 8px 4px;
}
.more {
  margin-top: 8px;
}
.qgrid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.qa {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 14px;
  min-height: 96px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--surface-2);
  color: var(--text);
  text-decoration: none;
}
.qa:hover {
  border-color: var(--accent-line);
}
.qa :deep(svg) {
  color: var(--accent);
}
@media (max-width: 900px) {
  .home-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (max-width: 640px) {
  .needs-list li {
    grid-template-columns: auto minmax(0, 1fr);
  }
  .needs-list .act {
    grid-column: 1 / -1;
    justify-self: start;
  }
}
/* ---------- KPI strip */
.kpis {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--gap);
  margin-bottom: var(--gap);
}
.kpi {
  display: flex;
  flex-direction: column;
  gap: 4px;
  text-align: start;
  padding: var(--pad-panel);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  color: var(--text);
  text-decoration: none;
  font: inherit;
  cursor: pointer;
}
.kpi:hover {
  border-color: var(--border-strong);
}
.kpi.urgent {
  border-color: var(--danger-text);
  box-shadow: inset calc(3px * var(--dir-x, 1)) 0 0 var(--danger-text);
}
.kpi.warn {
  box-shadow: inset calc(3px * var(--dir-x, 1)) 0 0 var(--warn);
}
.k-label {
  font-size: 12px;
  color: var(--muted);
}
.k-value {
  font: 700 26px var(--font-display);
  line-height: 1.1;
}
.k-value small {
  font: 500 13px var(--font-body, inherit);
  color: var(--muted);
}
.kpi.urgent .k-value {
  color: var(--danger-text);
}
.k-sub {
  font-size: 12px;
  color: var(--muted);
}
.meter {
  display: block;
  height: 6px;
  border-radius: 3px;
  background: var(--surface-2);
  overflow: hidden;
}
.meter span {
  display: block;
  height: 100%;
  background: var(--accent);
  border-radius: 3px;
}
/* ---------- charts */
.charts {
  display: grid;
  grid-template-columns: minmax(0, 3fr) minmax(0, 2fr);
  gap: var(--gap);
  margin-bottom: var(--gap);
}
.multiples {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 20px;
}
.seg {
  margin-inline-start: auto;
  display: inline-flex;
  border: 1px solid var(--border);
  border-radius: 999px;
  overflow: hidden;
}
.seg button {
  background: none;
  border: 0;
  padding: 3px 10px;
  font-size: 12px;
  color: var(--muted);
  cursor: pointer;
}
.seg button[aria-pressed='true'] {
  background: var(--accent-bg);
  color: var(--text);
}
/* ---------- tasks */
.tasks .panel-head {
  flex-wrap: wrap;
  gap: 10px;
}
.pills {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-inline-start: auto;
}
.pill {
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--muted);
  border-radius: 999px;
  padding: 4px 12px;
  font-size: 12px;
  cursor: pointer;
}
.pill.on {
  background: var(--accent-bg);
  border-color: var(--accent-line);
  color: var(--text);
}
.pill .n {
  font-variant-numeric: tabular-nums;
  margin-inline-start: 2px;
}
.pill.urgent .n {
  color: var(--danger-text);
  font-weight: 700;
}
.table {
  display: flex;
  flex-direction: column;
}
.row {
  display: grid;
  grid-template-columns: 92px 120px minmax(0, 1fr) auto;
  gap: 12px;
  align-items: center;
  padding: var(--cell-y) 4px;
  border-top: 1px solid var(--border);
}
.row.head {
  border-top: 0;
  font-size: 11px;
  color: var(--muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.row.now {
  background: linear-gradient(90deg, var(--toast-danger, transparent), transparent 40%);
}
.badge {
  display: inline-block;
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid var(--border);
  color: var(--muted);
  background: var(--surface-2);
}
.badge.now {
  background: var(--danger);
  border-color: var(--danger);
  color: var(--on-accent);
}
.badge.today {
  border-color: var(--accent-line);
  color: var(--text);
  background: var(--accent-bg);
}
.cat {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--muted);
}
.what {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.what b {
  font-size: 14px;
}
.niche {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-inline-start: 6px;
  padding: 0 6px;
  border: 1px solid var(--border);
  border-radius: 999px;
}
.niche i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}
.tech {
  margin-inline-start: 6px;
  font-size: 11px;
}
.act {
  justify-self: end;
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.link {
  background: none;
  border: 0;
  padding: 0;
  color: var(--accent);
  cursor: pointer;
  text-decoration: underline;
  font: inherit;
}
.empty-filter {
  padding: 12px 4px;
}
.err {
  color: var(--danger-text);
}
@media (max-width: 1100px) {
  .kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .charts {
    grid-template-columns: minmax(0, 1fr);
  }
}
/* Phones: each task becomes a card (badge and category on top, the task, the action below). */
@media (max-width: 640px) {
  .row {
    grid-template-columns: auto 1fr;
    grid-template-areas: 'pri cat' 'what what' 'act act';
    gap: 6px 10px;
  }
  .row.head {
    display: none;
  }
  .row > :nth-child(1) { grid-area: pri; }
  .row > :nth-child(2) { grid-area: cat; }
  .row > :nth-child(3) { grid-area: what; }
  .row > :nth-child(4) { grid-area: act; justify-self: start; }
  .pills {
    margin-inline-start: 0;
  }
}
@media (max-width: 420px) {
  .kpis {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
