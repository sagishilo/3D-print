<script setup lang="ts">
// The Print dialog (M4 of the simplicity redesign): how many pieces, in which colour (loaded on a printer now), and how
// many pieces in each print. The farm prints them with the fewest prints, then the fewest spare pieces (the spares go
// to the shelf when the order passes its check); a count without a prepared file gets the Bambu Studio steps.
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import Icon from '@/components/ui/Icon.vue'
import { errorText } from '@/lib/api'
import { type CatalogProduct, minutes } from '@/lib/catalog'
import { clampPerPlate, colourChoices, MAX_QUANTITY, perPlateOptions, type PrintPlan } from '@/lib/printPlan'
import { useCatalog } from '@/stores/catalog'
import { usePrinters } from '@/stores/printers'
import { useToasts } from '@/stores/toasts'

const props = defineProps<{ product: CatalogProduct }>()
const emit = defineEmits<{ close: [] }>()
const { t, te } = useI18n()
const catalog = useCatalog()
const printers = usePrinters()
const toasts = useToasts()

const quantity = ref(1)
const colour = ref(props.product.color)
// null: the farm chooses; a number: that many in each print ('other' is a typed-in number)
const choice = ref<number | 'other' | null>(null)
const other = ref<number | null>(null)
const plan = ref<PrintPlan | null>(null)
const error = ref('')
const busy = ref(false)

onMounted(() => {
  if (!printers.list.length) void printers.load()
  document.addEventListener('keydown', onKey)
})
onUnmounted(() => document.removeEventListener('keydown', onKey))
const onKey = (e: KeyboardEvent) => e.key === 'Escape' && emit('close')

const colours = computed(() => colourChoices(props.product, printers.list))
const colourName = (c: string) => (te(`colors.${c}`) ? t(`colors.${c}`) : c)
const perPlate = computed<number | null>(() =>
  choice.value === 'other' ? clampPerPlate(Number(other.value), plan.value?.max ?? null) : choice.value)
const options = computed(() => (plan.value ? perPlateOptions(plan.value) : []))
const biggest = computed(() => {
  const fits = (plan.value?.printers ?? []).filter((p) => p.max)
  return fits.sort((a, b) => (b.max ?? 0) - (a.max ?? 0))[0] ?? null
})

let seq = 0
let timer: ReturnType<typeof setTimeout> | null = null
async function refresh() {
  const n = ++seq
  try {
    const p = await catalog.plan(props.product.sku, quantity.value, perPlate.value)
    if (n === seq) {
      plan.value = p
      error.value = ''
    }
  } catch (err) {
    if (n === seq) error.value = errorText(err)
  }
}
watch([quantity, perPlate], () => {
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => void refresh(), 250)
}, { immediate: false })
void refresh()

const count = computed(() => Math.min(MAX_QUANTITY, Math.max(1, Math.floor(quantity.value) || 1)))
const sameColour = computed(() => colour.value === props.product.color)
const waits = computed(() => sameColour.value ? props.product.print?.state === 'waits' : true)
const filament = computed(() => `${props.product.material} ${colourName(colour.value)}`)

async function print() {
  busy.value = true
  try {
    await catalog.print(props.product.sku, { quantity: count.value, color: colour.value, per_plate: perPlate.value })
    const ready = sameColour.value && props.product.print?.state === 'ready'
    toasts.ok(t(ready ? 'catalog.printSent' : 'catalog.printQueued', { sku: props.product.sku }), props.product.print?.message ?? '')
    catalog.reloadSoon()
    emit('close')
  } catch (err) {
    toasts.error(t('catalog.printFailed', { sku: props.product.sku }), errorText(err))
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="scrim" @click.self="emit('close')">
    <form class="dialog" role="dialog" aria-modal="true" aria-labelledby="pd-title" data-testid="print-dialog" @submit.prevent="print">
      <header>
        <h2 id="pd-title">{{ t('printDialog.title', { name: product.name }) }}</h2>
        <button type="button" class="icon-btn" :aria-label="t('common.close')" @click="emit('close')"><Icon name="x" /></button>
      </header>

      <div class="row">
        <label class="field">
          <span>{{ t('printDialog.howMany') }}</span>
          <input v-model.number="quantity" class="input mono qty" type="number" min="1" :max="MAX_QUANTITY" data-testid="pd-qty" />
        </label>
        <label class="field">
          <span>{{ t('printDialog.colour') }}</span>
          <select v-model="colour" class="select" data-testid="pd-color">
            <option v-for="c in colours" :key="c" :value="c">{{ product.material }} {{ colourName(c) }}</option>
          </select>
        </label>
      </div>
      <p v-if="colours.length > 1" class="muted small">{{ t('printDialog.colourHint', { material: product.material }) }}</p>

      <fieldset class="per" data-testid="pd-per-plate">
        <legend>{{ t('printDialog.perPrint') }}</legend>
        <label class="opt">
          <input v-model="choice" type="radio" :value="null" name="per" data-testid="pd-per-auto" />
          <span><b>{{ t('printDialog.farmChooses') }}</b> <span class="muted small">{{ t('printDialog.farmChoosesHint') }}</span></span>
        </label>
        <label v-for="n in options" :key="n" class="opt">
          <input v-model="choice" type="radio" :value="n" name="per" :data-testid="`pd-per-${n}`" />
          <span>{{ t('printDialog.nPerPrint', { n }) }}</span>
        </label>
        <label class="opt">
          <input v-model="choice" type="radio" value="other" name="per" data-testid="pd-per-other" />
          <span>{{ t('printDialog.another') }}</span>
          <input v-if="choice === 'other'" v-model.number="other" class="input mono qty" type="number" min="1" :max="plan?.max ?? 500"
            :aria-label="t('printDialog.anotherLabel')" data-testid="pd-per-other-n" />
        </label>
        <p class="muted small" data-testid="pd-max">
          <template v-if="biggest">{{ t('printDialog.maxHint', { n: biggest.max, printer: biggest.printer_id }) }}</template>
          <template v-else-if="plan && !plan.piece_mm">{{ t('printDialog.maxUnknown') }}</template>
        </p>
      </fieldset>

      <section v-if="plan && !plan.has_per_plate && perPlate" class="steps" data-testid="pd-studio-steps">
        <b>{{ t('printDialog.notPrepared', { n: perPlate }) }}</b>
        <p class="small">{{ t('printDialog.notPreparedText') }}</p>
        <ol class="small">
          <li>{{ t('printDialog.step1') }}</li>
          <li>{{ t('printDialog.step2', { n: perPlate }) }}</li>
          <li>{{ t('printDialog.step3') }}</li>
          <li>{{ t('printDialog.step4', { file: plan.studio_file }) }}</li>
        </ol>
      </section>

      <section class="summary" data-testid="pd-summary" aria-live="polite">
        <b>{{ t('printDialog.summary') }}</b>
        <template v-if="plan?.plan">
          <p>
            {{ t('printDialog.prints', plan.plan.prints) }} · {{ t('printDialog.about', { time: minutes(plan.plan.minutes) }) }}
            · {{ t('printDialog.grams', { n: Math.round(plan.plan.grams), filament }) }}
          </p>
          <p class="small muted">
            <span v-for="(u, i) in plan.plan.plates" :key="i">{{ i ? ' + ' : '' }}{{ t('printDialog.plateLine', { prints: u.prints, pieces: u.pieces }) }}</span>
          </p>
          <p class="small" :class="plan.plan.spares ? 'spare' : 'muted'" data-testid="pd-spares">
            {{ plan.plan.spares ? t('printDialog.spares', plan.plan.spares) : t('printDialog.noSpares') }}
          </p>
          <p v-if="plan.printers.length" class="small muted">{{ t('printDialog.on', { printers: plan.printers.map((p) => p.printer_id).join(', ') }) }}</p>
        </template>
        <p v-else-if="plan" class="small">{{ t('printDialog.noPlan') }}</p>
        <p v-else-if="!error" class="small muted">{{ t('printDialog.planning') }}</p>
        <p v-if="error" class="err small" role="alert">{{ error }}</p>
      </section>

      <p class="readiness small" :class="sameColour ? product.print?.state : 'waits'" data-testid="pd-ready">
        {{ sameColour ? product.print?.message : t('printDialog.otherColour', { colour: filament }) }}
      </p>

      <footer>
        <button type="button" class="btn" @click="emit('close')">{{ t('common.cancel') }}</button>
        <button type="submit" class="btn btn-primary" :disabled="busy || !plan?.plan" data-testid="pd-print">
          <Icon name="play" :size="14" />{{ waits ? t('printDialog.queue', { n: count }) : t('printDialog.print', { n: count }) }}
        </button>
      </footer>
    </form>
  </div>
</template>

<style scoped>
.scrim {
  position: fixed;
  inset: 0;
  background: var(--scrim);
  z-index: 45;
  display: grid;
  place-items: center;
  padding: 16px;
}
.dialog {
  width: min(520px, 100%);
  max-height: calc(100vh - 32px);
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 12px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 20px;
}
header,
footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
footer {
  justify-content: flex-end;
}
h2 {
  margin: 0;
  font-size: 16px;
}
.row {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}
.field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--muted);
}
.qty {
  width: 80px;
}
.per {
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 8px 12px;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.per legend {
  font-size: 12px;
  color: var(--muted);
  padding: 0 4px;
}
.opt {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  min-height: 28px;
}
.steps {
  border: 1px solid var(--warn);
  border-radius: var(--radius);
  padding: 8px 12px;
  background: var(--warn-bg);
}
.steps p,
.steps ol {
  margin: 4px 0 0;
}
.steps ol {
  padding-inline-start: 20px;
}
.summary p {
  margin: 4px 0 0;
}
.spare {
  color: var(--accent);
}
.readiness {
  margin: 0;
}
.readiness.ready {
  color: var(--ok);
}
.readiness.waits {
  color: var(--warn);
}
.readiness.blocked {
  color: var(--danger);
}
.small {
  font-size: 12px;
}
.err {
  color: var(--danger);
}
</style>
