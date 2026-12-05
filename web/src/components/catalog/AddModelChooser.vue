<script setup lang="ts">
// Products › Add a model (M4 of the simplicity redesign): one button, three ways in. From Bambu Studio (the watched
// folder), a file from this computer, or a MakerWorld link.
import { onMounted, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'

import Icon from '@/components/ui/Icon.vue'
import { useAuth } from '@/stores/auth'

const emit = defineEmits<{ close: []; studio: []; upload: []; link: [] }>()
const { t } = useI18n()
const auth = useAuth()
const onKey = (e: KeyboardEvent) => e.key === 'Escape' && emit('close')
onMounted(() => document.addEventListener('keydown', onKey))
onUnmounted(() => document.removeEventListener('keydown', onKey))
</script>

<template>
  <div class="scrim" @click.self="emit('close')">
    <div class="dialog" role="dialog" aria-modal="true" aria-labelledby="add-title" data-testid="add-model-chooser">
      <header>
        <h2 id="add-title">{{ t('products.addTitle') }}</h2>
        <button type="button" class="icon-btn" :aria-label="t('common.close')" @click="emit('close')"><Icon name="x" /></button>
      </header>
      <button type="button" class="way" data-testid="open-studio" @click="emit('studio')">
        <Icon name="download" :size="18" />
        <span><b>{{ t('products.fromStudio') }}</b><span class="muted small">{{ t('products.fromStudioText') }}</span></span>
      </button>
      <button v-if="auth.can('operator')" type="button" class="way" data-testid="import-3mf" @click="emit('upload')">
        <Icon name="plus" :size="18" />
        <span><b>{{ t('products.upload') }}</b><span class="muted small">{{ t('products.uploadText') }}</span></span>
      </button>
      <button v-if="auth.can('operator')" type="button" class="way" data-testid="import-link" @click="emit('link')">
        <Icon name="external" :size="18" />
        <span><b>{{ t('products.fromLink') }}</b><span class="muted small">{{ t('products.fromLinkText') }}</span></span>
      </button>
    </div>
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
  width: min(460px, 100%);
  display: flex;
  flex-direction: column;
  gap: 10px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 20px;
}
header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
h2 {
  margin: 0;
  font-size: 16px;
}
.way {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  text-align: start;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--text);
  font: inherit;
  cursor: pointer;
}
.way:hover,
.way:focus-visible {
  border-color: var(--accent);
  background: var(--accent-bg);
}
.way > span {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.small {
  font-size: 12px;
}
</style>
