<script setup lang="ts">
// The Print dialog (M4 of the simplicity redesign): how many pieces, in which colour (loaded on a printer now), and how
// many pieces in each print. The farm prints them with the fewest prints, then the fewest spare pieces (the spares go
// to the shelf when the order passes its check); a count without a prepared file gets the Bambu Studio steps.
// M5: pieces in several colours, and "Mix colours in one print" when a printer's filament box (AMS) has them all: the
// farm compares a colour-mix print with separate ones and says which it chose, and why.
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import StudioGuideDialog from '@/components/studio/StudioGuideDialog.vue'
import Icon from '@/components/ui/Icon.vue'
import { errorText } from '@/lib/api'
import { type CatalogProduct, minutes } from '@/lib/catalog'
import { DEFAULT_PRESET, type GuideKind, PRINTER_PRESET } from '@/lib/studio-guide'
import {
  clampPerPlate, colourChoices, demand, MAX_QUANTITY, mixGain, mixPrinters, perPlateOptions, type PrintPlan,
} from '@/lib/printPlan'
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
// more colours (M5): each its own row; "mix" lets them share a colour-mix print
const extra = ref<{ colour: string; qty: number }[]>([])
const mix = ref(false)
const plan = ref<PrintPlan | null>(null)
const error = ref('')
const busy = ref(false)
const guide = ref<{ kind: GuideKind; n: number } | null>(null)    // the Bambu Studio picture guide, when open
const preset = computed(() => PRINTER_PRESET[props.product.printer_model ?? ''] ?? DEFAULT_PRESET)
const pending = ref(true)          // a plan for the current choices is on its way: say so, not "no file"

onMounted(() => {
  if (!printers.list.length) void printers.load()
  document.addEventListener('keydown', onKey)
})
onUnmounted(() => document.removeEventListener('keydown', onKey))
const onKey = (e: KeyboardEvent) => e.key === 'Escape' && !guide.value && emit('close')

const colours = computed(() => colourChoices(props.product, printers.list))
const colourName = (c: string) => (te(`colors.${c}`) ? t(`colors.${c}`) : c)
const perPlate = computed<number | null>(() =>
  choice.value === 'other' ? clampPerPlate(Number(other.value), plan.value?.max ?? null) : choice.value)
const options = computed(() => (plan.value ? perPlateOptions(plan.value) : []))
const biggest = computed(() => {
  const fits = (plan.value?.printers ?? []).filter((p) => p.max)
  return fits.sort((a, b) => (b.max ?? 0) - (a.max ?? 0))[0] ?? null
})

const count = computed(() => Math.min(MAX_QUANTITY, Math.max(1, Math.floor(quantity.value) || 1)))
const wanted = computed(() => demand([{ colour: colour.value, qty: count.value }, ...extra.value]))
const several = computed(() => Object.keys(wanted.value).length > 1)
const total = computed(() => Math.min(MAX_QUANTITY, Object.values(wanted.value).reduce((a, b) => a + b, 0)))
const unused = computed(() => colours.value.filter((c) => c !== colour.value && !extra.value.some((r) => r.colour === c)))
const boxes = computed(() => mixPrinters(props.product.material, Object.keys(wanted.value), printers.list))
const canMix = computed(() => several.value && boxes.value.length > 0)
const mixing = computed(() => canMix.value && mix.value)
function addColour() {
  if (unused.value.length) extra.value.push({ colour: unused.value[0]!, qty: 1 })
}
// What will be printed: one colour, the plan; several, separate prints or (mixing, when faster) the colour-mix plan
const shown = computed(() => {
  const p = plan.value
  if (!p) return null
  if (!several.value) return p.plan
  if (mixing.value && p.mix?.choice === 'mixed' && p.mix.mixed) return p.mix.mixed
  return p.mix?.separate ?? null
})
const gain = computed(() => (plan.value?.mix?.separate && plan.value.mix.mixed ? mixGain(plan.value.mix.separate, plan.value.mix.mixed) : null))
const gramsText = (g: number) => (g > 0 ? t('printDialog.gramsMore', { n: g }) : g < 0 ? t('printDialog.gramsLess', { n: -g }) : t('printDialog.gramsSame'))

let seq = 0
let timer: ReturnType<typeof setTimeout> | null = null
async function refresh() {
  const n = ++seq
  try {
    const p = await catalog.plan(props.product.sku, total.value, perPlate.value, several.value ? wanted.value : {})
    if (n === seq) {
      plan.value = p
      error.value = ''
    }
  } catch (err) {
    if (n === seq) error.value = errorText(err)
  } finally {
    if (n === seq) pending.value = false
  }
}
watch([total, perPlate, () => JSON.stringify(wanted.value)], () => {
  pending.value = true
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => void refresh(), 250)
}, { immediate: false })
void refresh()

const sameColour = computed(() => colour.value === props.product.color)
const waits = computed(() => several.value || !sameColour.value || props.product.print?.state === 'waits')
const filament = computed(() => `${props.product.material} ${colourName(colour.value)}`)

async function print() {
  busy.value = true
  try {
    const [first, ...rest] = Object.entries(wanted.value).map(([c, n]) => ({ color: c, quantity: n }))
    await catalog.print(props.product.sku, { ...first!, per_plate: perPlate.value, mix: mixing.value }, rest)
    const ready = !waits.value && props.product.print?.state === 'ready'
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
      <div v-for="(r, i) in extra" :key="i" class="row" :data-testid="`pd-colour-row-${i + 1}`">
        <label class="field">
          <span class="sr-only">{{ t('printDialog.qtyOf', { colour: colourName(r.colour) }) }}</span>
          <input v-model.number="r.qty" class="input mono qty" type="number" min="1" :max="MAX_QUANTITY" :data-testid="`pd-qty-${i + 1}`" />
        </label>
        <label class="field">
          <span class="sr-only">{{ t('printDialog.colour') }}</span>
          <select v-model="r.colour" class="select" :data-testid="`pd-color-${i + 1}`">
            <option v-for="c in colours" :key="c" :value="c">{{ product.material }} {{ colourName(c) }}</option>
          </select>
        </label>
        <button type="button" class="icon-btn" :aria-label="t('printDialog.removeColour', { colour: colourName(r.colour) })"
          :data-testid="`pd-remove-${i + 1}`" @click="extra.splice(i, 1)"><Icon name="x" :size="14" /></button>
      </div>
      <p v-if="colours.length > 1" class="muted small colour-hint">
        {{ t('printDialog.colourHint', { material: product.material }) }}
        <button v-if="unused.length" type="button" class="btn btn-sm" data-testid="pd-add-colour" @click="addColour">{{ t('printDialog.anotherColour') }}</button>
      </p>

      <section v-if="several" class="mix" data-testid="pd-mix-section">
        <label v-if="canMix" class="opt">
          <input v-model="mix" type="checkbox" data-testid="pd-mix" />
          <span><b>{{ t('printDialog.mix') }}</b> <span class="muted small">{{ t('printDialog.mixHint', { printer: boxes.map((p) => p.id).join(', ') }) }}</span></span>
        </label>
        <p v-else class="small muted" data-testid="pd-mix-off">{{ t('printDialog.mixOff') }}</p>
        <template v-if="mixing && plan?.mix">
          <p v-if="plan.mix.mixed && gain && plan.mix.choice === 'mixed'" class="small spare" data-testid="pd-mix-why">
            {{ t('printDialog.mixFaster', { prints: t('printDialog.prints', plan.mix.mixed.prints), sep: plan.mix.separate?.prints ?? 0, time: minutes(gain.minutes), grams: gramsText(gain.grams) }) }}
          </p>
          <p v-else-if="plan.mix.mixed && gain" class="small" data-testid="pd-mix-why">
            {{ t('printDialog.mixSlower', { time: minutes(-gain.minutes) }) }}
          </p>
          <div v-else-if="!plan.mix.mixed" class="steps" data-testid="pd-mix-steps">
            <b>{{ t('printDialog.mixNone') }}</b>
            <ol class="small">
              <li>{{ t('printDialog.mixStep1') }}</li>
              <li>{{ t('printDialog.mixStep2') }}</li>
              <li>{{ t('printDialog.mixStep3') }}</li>
              <li>{{ t('printDialog.mixStep4', { file: plan.studio_file }) }}</li>
            </ol>
            <button type="button" class="btn btn-sm" data-testid="pd-guide-mix" @click="guide = { kind: 'mix', n: Object.keys(wanted).length }">
              {{ t('studioGuide.showMe') }}
            </button>
          </div>
        </template>
      </section>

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
          <li>{{ t('printDialog.step2', { n: perPlate, more: perPlate - 1 }) }}</li>
          <li>{{ t('printDialog.step3') }}</li>
          <li>{{ t('printDialog.step4', { file: plan.studio_file }) }}</li>
        </ol>
        <button type="button" class="btn btn-sm" data-testid="pd-guide-copies" @click="guide = { kind: perPlate > 1 ? 'copies' : 'one', n: perPlate }">
          {{ t('studioGuide.showMe') }}
        </button>
      </section>

      <section class="summary" data-testid="pd-summary" aria-live="polite">
        <b>{{ t('printDialog.summary') }}</b>
        <p v-if="pending && !error" class="small muted">{{ t('printDialog.planning') }}</p>
        <template v-else-if="plan && shown">
          <p>
            {{ t('printDialog.prints', shown.prints) }} · {{ t('printDialog.about', { time: minutes(shown.minutes) }) }}
            · {{ t('printDialog.grams', { n: Math.round(shown.grams), filament: several ? product.material : filament }) }}
          </p>
          <p v-if="!several && plan.plan" class="small muted">
            <span v-for="(u, i) in plan.plan.plates" :key="i">{{ i ? ' + ' : '' }}{{ t('printDialog.plateLine', { prints: u.prints, pieces: u.pieces }) }}</span>
          </p>
          <p class="small" :class="shown.spares ? 'spare' : 'muted'" data-testid="pd-spares">
            {{ shown.spares ? t('printDialog.spares', shown.spares) : t('printDialog.noSpares') }}
          </p>
          <p v-if="plan.printers.length" class="small muted">{{ t('printDialog.on', { printers: plan.printers.map((p) => p.printer_id).join(', ') }) }}</p>
        </template>
        <p v-else-if="plan" class="small">{{ t('printDialog.noPlan') }}</p>
        <p v-if="error" class="err small" role="alert">{{ error }}</p>
      </section>

      <p class="readiness small" :class="several || !sameColour ? 'waits' : product.print?.state" data-testid="pd-ready">
        {{ several ? t('printDialog.severalWait') : sameColour ? product.print?.message : t('printDialog.otherColour', { colour: filament }) }}
      </p>

      <footer>
        <button type="button" class="btn" @click="emit('close')">{{ t('common.cancel') }}</button>
        <button type="submit" class="btn btn-primary" :disabled="busy || pending || !shown" data-testid="pd-print">
          <Icon name="play" :size="14" />{{ waits ? t('printDialog.queue', { n: total }) : t('printDialog.print', { n: total }) }}
        </button>
      </footer>
    </form>
    <StudioGuideDialog v-if="guide" :kind="guide.kind" :n="guide.n" :file="plan?.studio_file" :printer="preset" @close="guide = null" />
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
.mix {
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 8px 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.mix .steps ol {
  margin: 4px 0 0;
  padding-inline-start: 20px;
}
.colour-hint {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin: 0;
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
