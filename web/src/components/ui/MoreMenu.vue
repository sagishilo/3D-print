<script setup lang="ts">
// A page's "More" button: the less used actions of a screen sit in its menu, so the page head keeps one primary
// action. The menu closes on a click outside it, on Escape, and after a choice (a click on anything inside it).
import { onMounted, onUnmounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import Icon from '@/components/ui/Icon.vue'

defineProps<{ testid: string }>()
const { t } = useI18n()
const open = ref(false)
const root = ref<HTMLElement | null>(null)
const outside = (e: MouseEvent) => {
  if (open.value && root.value && !root.value.contains(e.target as Node)) open.value = false
}
const esc = (e: KeyboardEvent) => {
  if (e.key === 'Escape') open.value = false
}
onMounted(() => {
  document.addEventListener('click', outside)
  document.addEventListener('keydown', esc)
})
onUnmounted(() => {
  document.removeEventListener('click', outside)
  document.removeEventListener('keydown', esc)
})
</script>

<template>
  <div ref="root" class="more">
    <button type="button" class="btn" :aria-expanded="open" aria-haspopup="true" :data-testid="testid" @click="open = !open">
      {{ t('nav.more') }}<Icon name="chevron-down" :size="14" />
    </button>
    <div v-if="open" class="menu" :data-testid="`${testid}-menu`" @click="open = false">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.more {
  position: relative;
}
.menu {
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
</style>
