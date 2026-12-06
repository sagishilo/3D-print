<script setup lang="ts">
// The Bambu Studio picture guide in its own window, opened from the Print dialog ("Show me, step by step"), a product
// that needs preparing, and Products › Add a model › From Bambu Studio.
import { onMounted, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'

import StudioGuide from '@/components/studio/StudioGuide.vue'
import Icon from '@/components/ui/Icon.vue'
import type { GuideKind } from '@/lib/studio-guide'

defineProps<{ kind?: GuideKind; n?: number | null; file?: string | null; printer?: string; pick?: boolean }>()
const emit = defineEmits<{ close: [] }>()
const { t } = useI18n()
const onKey = (e: KeyboardEvent) => {
  if (e.key === 'Escape') {
    e.stopPropagation()
    emit('close')
  }
}
onMounted(() => document.addEventListener('keydown', onKey, true))
onUnmounted(() => document.removeEventListener('keydown', onKey, true))
</script>

<template>
  <div class="scrim" @click.self="emit('close')">
    <section class="dialog" role="dialog" aria-modal="true" aria-labelledby="guide-dialog-title" data-testid="studio-guide-dialog">
      <header>
        <h2 id="guide-dialog-title">{{ t('studioGuide.title') }}</h2>
        <button type="button" class="icon-btn" :aria-label="t('common.close')" data-testid="guide-close" @click="emit('close')"><Icon name="x" /></button>
      </header>
      <StudioGuide :kind="kind" :n="n" :file="file" :printer="printer" :pick="pick" @done="emit('close')" />
    </section>
  </div>
</template>

<style scoped>
.scrim {
  position: fixed;
  inset: 0;
  background: var(--scrim);
  z-index: 60;
  display: grid;
  place-items: center;
  padding: 16px;
}
.dialog {
  width: min(980px, 100%);
  max-height: calc(100vh - 32px);
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 12px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 20px;
  box-shadow: var(--shadow);
}
header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}
header h2 {
  margin: 0;
  font-size: 1.15rem;
}
</style>
