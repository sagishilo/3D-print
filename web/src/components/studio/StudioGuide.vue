<script setup lang="ts">
// Preparing a print in Bambu Studio, one step at a time with a picture each (lib/studio-guide.ts): one piece, several
// pieces on one print, or several colours. The export step has the farm's folder and the file name, each with Copy.
// "Good to know" holds the few rules that save a reprint: one plate per file, nothing beside the plate, and for
// colours, one piece at a time. Used in Settings (with the three cases to pick from), the Print dialog and Products.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import StudioScene from '@/components/studio/StudioScene.vue'
import Icon from '@/components/ui/Icon.vue'
import { STUDIO_FOLDER } from '@/lib/catalog'
import { defaultPieces, GUIDE_KINDS, guideSteps, guideTips, type GuideKind } from '@/lib/studio-guide'

const props = withDefaults(defineProps<{ kind?: GuideKind; pick?: boolean; n?: number | null; file?: string | null; printer?: string }>(), {
  kind: 'one',
  pick: false,
  n: null,
  file: null,
  printer: undefined,
})
const emit = defineEmits<{ done: [] }>()
const { t } = useI18n()

const kind = ref<GuideKind>(props.kind)
const at = ref(0)
watch(() => props.kind, (k) => (kind.value = k))
watch(kind, () => (at.value = 0))

const steps = computed(() => guideSteps(kind.value))
const step = computed(() => steps.value[Math.min(at.value, steps.value.length - 1)])
const last = computed(() => at.value >= steps.value.length - 1)
const pieces = computed(() => (kind.value === 'one' ? 1 : Math.max(2, props.n ?? defaultPieces(kind.value))))
const fileName = computed(() => props.file || t('studioGuide.anyName'))
const vars = computed(() => ({ n: pieces.value, more: pieces.value - 1, file: fileName.value, folder: STUDIO_FOLDER }))
const title = computed(() => t(`studioGuide.step.${step.value.key}.title`, vars.value))

const copied = ref('')
async function copy(what: 'folder' | 'file') {
  await navigator.clipboard?.writeText(what === 'folder' ? STUDIO_FOLDER : fileName.value)
  copied.value = what
  setTimeout(() => (copied.value = ''), 2000)
}
function next() {
  if (last.value) emit('done')
  else at.value++
}
</script>

<template>
  <div class="guide" data-tour="studio-guide" data-testid="studio-guide">
    <div v-if="pick" class="kinds" role="tablist" :aria-label="t('studioGuide.which')">
      <button v-for="k in GUIDE_KINDS" :key="k" type="button" role="tab" class="kind" :class="{ on: kind === k }" :aria-selected="kind === k"
        :data-testid="`guide-kind-${k}`" @click="kind = k">
        {{ t(`studioGuide.kind.${k}`) }}
      </button>
    </div>

    <div class="stage">
      <div class="picture">
        <StudioScene :scene="step.scene" :kind="kind" :n="pieces" :file="file ?? undefined" :printer="printer" :label="title" />
      </div>
      <div class="words">
        <span class="muted small" data-testid="guide-count">{{ t('studioGuide.stepOf', { n: at + 1, total: steps.length }) }}</span>
        <h3 data-testid="guide-title">{{ title }}</h3>
        <p data-testid="guide-text">{{ t(`studioGuide.step.${step.key}.text`, vars) }}</p>
        <div v-if="step.scene === 'export'" class="copies" data-testid="guide-export">
          <span class="muted small">{{ t('studioGuide.folder') }}</span>
          <span class="line">
            <code class="mono" translate="no">{{ STUDIO_FOLDER }}</code>
            <button type="button" class="btn btn-sm" data-testid="guide-copy-folder" @click="copy('folder')">
              <Icon name="copy" :size="14" />{{ copied === 'folder' ? t('settings.copied') : t('settings.copy') }}
            </button>
          </span>
          <span class="muted small">{{ t('studioGuide.name') }}</span>
          <span class="line">
            <code class="mono" translate="no">{{ fileName }}</code>
            <button v-if="file" type="button" class="btn btn-sm" data-testid="guide-copy-file" @click="copy('file')">
              <Icon name="copy" :size="14" />{{ copied === 'file' ? t('settings.copied') : t('settings.copy') }}
            </button>
          </span>
        </div>
        <p v-if="at === 0" class="muted small">{{ t('studioGuide.english') }}</p>
        <div class="nav">
          <button type="button" class="btn" :disabled="at === 0" data-testid="guide-back" @click="at--">{{ t('studioGuide.back') }}</button>
          <button type="button" class="btn btn-primary" data-testid="guide-next" @click="next">{{ last ? t('studioGuide.finish') : t('studioGuide.next') }}</button>
        </div>
      </div>
    </div>

    <ol class="dots">
      <li v-for="(s, i) in steps" :key="s.key">
        <button type="button" class="dot" :class="{ on: i === at, past: i < at }" :aria-current="i === at ? 'step' : undefined"
          :aria-label="t(`studioGuide.step.${s.key}.title`, vars)" :data-testid="`guide-dot-${i + 1}`" @click="at = i">{{ i + 1 }}</button>
      </li>
    </ol>

    <aside class="tips" data-testid="guide-tips">
      <b>{{ t('studioGuide.goodToKnow') }}</b>
      <ul>
        <li v-for="tip in guideTips(kind, !!file)" :key="tip" :data-testid="`guide-tip-${tip}`">
          <b>{{ t(`studioGuide.tip.${tip}.title`) }}</b> {{ t(`studioGuide.tip.${tip}.text`, vars) }}
        </li>
      </ul>
    </aside>
  </div>
</template>

<style scoped>
.guide {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.kinds {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.kind {
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  border-radius: 999px;
  padding: 5px 12px;
  font: inherit;
  cursor: pointer;
}
.kind.on {
  background: var(--accent-bg);
  border-color: var(--accent-line);
  font-weight: 600;
}
.stage {
  display: grid;
  grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}
@media (max-width: 760px) {
  .stage {
    grid-template-columns: minmax(0, 1fr);
  }
}
.words {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.words h3 {
  margin: 0;
  font-size: 1.05rem;
}
.words p {
  margin: 0;
  line-height: 1.5;
}
.copies {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.line {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.line code {
  overflow-wrap: anywhere;
  background: var(--surface-2);
  padding: 2px 6px;
  border-radius: var(--radius-xs);
}
.nav {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  margin-top: 4px;
}
.dots {
  display: flex;
  gap: 6px;
  list-style: none;
  margin: 0;
  padding: 0;
  flex-wrap: wrap;
}
.dot {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--muted);
  font: inherit;
  font-size: 0.8rem;
  cursor: pointer;
}
.dot.past {
  color: var(--text);
}
.dot.on {
  background: var(--brand-bambu);
  border-color: var(--brand-bambu);
  color: var(--on-brand);
  font-weight: 700;
}
.tips {
  border: 1px solid var(--border);
  border-inline-start: 3px solid var(--brand-bambu);
  border-radius: var(--radius-sm);
  padding: 10px 12px;
  background: var(--surface-2);
}
.tips ul {
  margin: 6px 0 0;
  padding-inline-start: 18px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  line-height: 1.45;
}
</style>
