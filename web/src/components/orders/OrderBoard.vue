<script setup lang="ts">
// The Kanban board: one column per stage. Dropping a card asks the coordinator to move it; columns that cannot take
// the dragged card say why. Cards that need attention stay in the column they came from. Keyboard / touch: open a
// card (Enter) and use the actions in the order panel. Simple mode (M6): five plain stages, no dragging; each card shows
// the one button for its next step.
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import type { OrderCard } from '@/lib/order-types'
import { COLUMNS, type DropAction, dropAction, SIMPLE_STAGES, simpleStage, type Stage } from '@/lib/orders'

import OrderCardView from './OrderCard.vue'

const props = withDefaults(defineProps<{ cards: OrderCard[]; simple?: boolean }>(), { simple: false })
const emit = defineEmits<{ open: [id: string]; drop: [card: OrderCard, action: DropAction]; next: [card: OrderCard] }>()
const { t } = useI18n()
const live = computed(() => props.cards.filter((o) => o.state !== 'CANCELLED'))
const plain = computed(() =>
  SIMPLE_STAGES.map((id) => ({ id, label: t(`orders.stage.${id}`), hint: t(`orders.stageHint.${id}`), cards: live.value.filter((o) => simpleStage(o) === id) })),
)

const dragging = ref<OrderCard | null>(null)
const over = ref<Stage | null>(null)

const columns = computed(() => COLUMNS.map((c) => ({ ...c, cards: live.value.filter((o) => o.stage === c.stage) })))
const verdict = (stage: Stage) => (dragging.value ? dropAction(dragging.value, stage) : null)

function onDragStart(e: DragEvent, card: OrderCard) {
  dragging.value = card
  e.dataTransfer?.setData('text/plain', card.order_id)
  if (e.dataTransfer) e.dataTransfer.effectAllowed = 'move'
}
function onDragEnd() {
  dragging.value = null
  over.value = null
}
function onDrop(stage: Stage) {
  const card = dragging.value
  onDragEnd()
  if (card && card.stage !== stage) emit('drop', card, dropAction(card, stage))
}
</script>

<template>
  <div v-if="simple" class="board plain" role="list" :aria-label="t('orders.title')" data-tour="order-board">
    <section v-for="col in plain" :key="col.id" class="column" role="listitem" :data-testid="`column-${col.id}`">
      <header>
        <h3>{{ col.label }}</h3>
        <span class="n">{{ col.cards.length }}</span>
      </header>
      <p class="hint">{{ col.hint }}</p>
      <OrderCardView v-for="c in col.cards" :key="c.order_id" :card="c" simple @open="emit('open', $event)" @next="emit('next', c)" />
    </section>
  </div>
  <div v-else class="board" role="list" aria-label="Order pipeline" data-tour="order-board">
    <section
      v-for="col in columns"
      :key="col.stage"
      class="column"
      role="listitem"
      :class="{ over: over === col.stage, can: verdict(col.stage)?.ok, cannot: verdict(col.stage) && !verdict(col.stage)?.ok }"
      :data-testid="`column-${col.stage}`"
      @dragover.prevent="over = col.stage"
      @dragleave="over === col.stage && (over = null)"
      @drop.prevent="onDrop(col.stage)"
    >
      <header>
        <h3>{{ col.label }}</h3>
        <span class="n">{{ col.cards.length }}</span>
      </header>
      <p class="hint">
        {{ dragging ? (verdict(col.stage)?.ok ? 'Drop here' : (verdict(col.stage) as { reason: string }).reason) : col.hint }}
      </p>
      <OrderCardView
        v-for="c in col.cards"
        :key="c.order_id"
        :card="c"
        @open="emit('open', $event)"
        @dragstart="onDragStart($event, c)"
        @dragend="onDragEnd"
      />
    </section>
  </div>
</template>

<style scoped>
.board {
  display: grid;
  grid-template-columns: repeat(7, minmax(150px, 1fr));
  gap: 10px;
  overflow-x: auto;
  padding-bottom: 6px;
}
.board.plain {
  grid-template-columns: repeat(5, minmax(170px, 1fr));
}
.column {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-height: 220px;
  padding: 10px;
  border-radius: var(--radius);
  border: 1px solid var(--border);
  background: var(--surface);
  transition: border-color 0.1s ease, background 0.1s ease;
}
.column.can {
  border-style: dashed;
  border-color: var(--accent);
}
.column.cannot {
  opacity: 0.6;
}
.column.over.can {
  background: var(--accent-bg);
}
header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
h3 {
  font: 600 13px var(--font);
}
.n {
  font: 600 12px var(--font-mono);
  color: var(--muted);
}
.hint {
  font-size: 11px;
  color: var(--idle);
  min-height: 14px;
}
</style>
