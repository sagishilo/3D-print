<script setup lang="ts">
// Settings › Bambu Studio folder: where on this PC to save sliced files (with a Copy button: a browser cannot open a
// Windows folder), the three steps in Bambu Studio, whether the farm is watching, the latest files with what became of
// each ("Try again" on one that was skipped or failed), and a file picker that opens the same import as Products.
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import ProductDialog from '@/components/catalog/ProductDialog.vue'
import Icon from '@/components/ui/Icon.vue'
import { vCan } from '@/directives/can'
import { command, errorText } from '@/lib/api'
import { STUDIO_FOLDER, type StudioState } from '@/lib/catalog'
import { dateTime } from '@/lib/format'
import { useCatalog } from '@/stores/catalog'
import { useToasts } from '@/stores/toasts'

const { t } = useI18n()
const catalog = useCatalog()
const toasts = useToasts()

const state = ref<StudioState | null>(null)
const error = ref('')
const copied = ref(false)
const importing = ref(false)
const retrying = ref<Set<string>>(new Set())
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
  timer = setInterval(() => void load(), 5000)
})
onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})

async function copy() {
  try {
    await navigator.clipboard.writeText(STUDIO_FOLDER)
    copied.value = true
    setTimeout(() => (copied.value = false), 2000)
  } catch {
    /* no clipboard (an insecure page): the path is on screen to select */
  }
}

async function tryAgain(fileName: string) {
  retrying.value = new Set([...retrying.value, fileName])
  try {
    await command('catalog.studio.retry', { file_name: fileName })
    toasts.info(t('settings.retried'))
  } catch (err) {
    toasts.error(t('home.failed'), errorText(err))
  } finally {
    setTimeout(() => {
      const next = new Set(retrying.value)
      next.delete(fileName)
      retrying.value = next
    }, 5000)
  }
}

const TONE: Record<string, string> = { added: 'ok', updated: 'ok', skipped: 'warn', failed: 'danger' }
</script>

<template>
  <div class="studio" data-testid="settings-studio">
    <p class="small">{{ t('settings.folderPath') }}</p>
    <div class="path">
      <code class="mono" translate="no" data-testid="studio-folder">{{ STUDIO_FOLDER }}</code>
      <button type="button" class="btn btn-sm" data-testid="studio-copy" @click="copy"><Icon name="copy" :size="14" />{{ copied ? t('settings.copied') : t('settings.copy') }}</button>
    </div>
    <ol class="how small">
      <li>{{ t('settings.how1') }}</li>
      <li>{{ t('settings.how2') }}</li>
      <li>{{ t('settings.how3') }}</li>
    </ol>
    <p v-if="error" class="err" role="alert">{{ error }}</p>
    <p v-else-if="state" class="small watch" :class="{ on: state.connected || state.imports.length }" data-testid="studio-watching">
      <span class="dot" aria-hidden="true" />{{ state.connected || state.imports.length ? t('settings.watching') : t('settings.notWatching') }}
    </p>

    <h3>{{ t('settings.recent') }}</h3>
    <ul class="files" data-testid="studio-files">
      <li v-if="state && !state.imports.length" class="muted small">{{ t('settings.noFiles') }}</li>
      <li v-for="i in (state?.imports ?? []).slice(0, 8)" :key="i.sha256" :data-testid="`studio-file-${i.sha256.slice(0, 8)}`">
        <span class="chip" :class="TONE[i.action]">{{ t(`settings.result.${i.action}`) }}</span>
        <span class="fname">
          <b class="mono small" translate="no">{{ i.file_name }}</b>
          <span class="muted small">{{ i.message }} · {{ dateTime(i.seen_at) }}</span>
        </span>
        <button v-if="i.action === 'skipped' || i.action === 'failed'" v-can="'operator'" type="button" class="btn btn-sm"
          :disabled="retrying.has(i.file_name)" :data-testid="`studio-retry-${i.sha256.slice(0, 8)}`" @click="tryAgain(i.file_name)">
          {{ t('settings.tryAgain') }}
        </button>
      </li>
    </ul>

    <div v-can="'operator'" class="drop">
      <span class="muted small">{{ t('settings.drop') }}</span>
      <button type="button" class="btn btn-sm" data-testid="studio-choose" @click="importing = true"><Icon name="download" :size="14" />{{ t('settings.dropButton') }}</button>
    </div>
    <ProductDialog v-if="importing" :product="null" :categories="catalog.categories" @close="importing = false" />
  </div>
</template>

<style scoped>
.studio {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
p {
  margin: 0;
}
.path {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.path code {
  padding: 6px 10px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--surface-2);
  direction: ltr;
  user-select: all;
}
.how {
  margin: 0;
  padding-inline-start: 20px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.watch {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--muted);
}
.watch .dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--idle);
}
.watch.on .dot {
  background: var(--ok);
}
h3 {
  font: 600 13px var(--font);
  margin: 6px 0 0;
}
.files {
  list-style: none;
  margin: 0;
  padding: 0;
}
.files li {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  gap: 10px;
  align-items: center;
  padding: 8px 0;
  border-top: 1px solid var(--border);
}
.fname {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.fname b {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.chip.ok {
  border-color: var(--ok);
}
.chip.warn {
  border-color: var(--warn);
}
.chip.danger {
  border-color: var(--danger);
}
.drop {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px;
  border: 1px dashed var(--border-strong);
  border-radius: var(--radius-sm);
}
</style>
