<script setup lang="ts">
// Settings, in plain words: shortcut tiles at the top, then one section each for the printers (their mode: Farm or
// Bambu App), the filament on each printer, the Bambu Studio folder, language and display, and links to the rest
// (notifications, backups, people; System health in Expert mode). ?printer=<id> opens on that printer. Each Bambu
// printer also shows its address and access code (PrinterLinkCard: the owner changes them, checked before saved).
import { computed, nextTick, onMounted, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink, useRoute } from 'vue-router'

import PrinterModeCard from '@/components/fleet/PrinterModeCard.vue'
import PrinterFilament from '@/components/settings/PrinterFilament.vue'
import PrinterLinkCard from '@/components/settings/PrinterLinkCard.vue'
import StudioFolder from '@/components/settings/StudioFolder.vue'
import Icon from '@/components/ui/Icon.vue'
import { vCan } from '@/directives/can'
import { currentLocale, type Locale, LOCALE_NAMES, LOCALES, switchLocale } from '@/i18n'
import { useAuth } from '@/stores/auth'
import { useInventory } from '@/stores/inventory'
import { type Density, type Mode, type Theme, usePrefs } from '@/stores/prefs'
import { usePrinters } from '@/stores/printers'

const { t } = useI18n()
const route = useRoute()
const auth = useAuth()
const prefs = usePrefs()
const printers = usePrinters()
const inventory = useInventory()

onMounted(() => {
  void inventory.load()
  void printers.load()
})

const focus = computed(() => (typeof route.query.printer === 'string' ? route.query.printer : ''))
async function scrollTo() {
  await nextTick()
  const id = focus.value ? `printer-${focus.value}` : route.hash.slice(1)
  if (id) document.getElementById(id)?.scrollIntoView({ block: 'start', behavior: 'smooth' })
}
watch([() => route.hash, focus, () => printers.list.length], () => void scrollTo(), { immediate: true })

const TILES = [
  { id: 'mode', to: '#printers', icon: 'monitor' },
  { id: 'address', to: '#printers', icon: 'link' },
  { id: 'filament', to: '#filament', icon: 'disc' },
  { id: 'folder', to: '#folder', icon: 'folder' },
] as const

const lang = currentLocale()
async function setLang(l: Locale) {
  if (l === lang) return
  await prefs.set({ lang: l })
  switchLocale(l)
}
const THEMES: Theme[] = ['system', 'light', 'dark']
const DENSITIES: Density[] = ['comfortable', 'compact']
const MODES: Mode[] = ['simple', 'expert']

const links = computed(() => [
  { id: 'notifications', to: '/integrations', icon: 'external', show: auth.can('owner'), owner: true },
  { id: 'backups', to: '/system?tab=backups', icon: 'lock', show: auth.can('operator'), owner: false },
  { id: 'users', to: '/users', icon: 'users', show: auth.can('owner'), owner: true },
  { id: 'advanced', to: '/system', icon: 'gear', show: auth.can('operator') && prefs.expert, owner: false },
].filter((l) => l.show))
</script>

<template>
  <div class="page-head">
    <div>
      <h1>{{ t('settings.title') }}</h1>
      <p>{{ t('settings.subtitle') }}</p>
    </div>
  </div>

  <!-- ------------------------------------------------ shortcuts -->
  <nav class="tiles" :aria-label="t('settings.shortcuts')" data-testid="settings-tiles" data-tour="settings-tiles">
    <RouterLink v-for="tile in TILES" :key="tile.id" class="tile" :to="{ hash: tile.to, query: {} }" :data-testid="`tile-${tile.id}`">
      <Icon :name="tile.icon" :size="22" />
      <b>{{ t(`settings.tile.${tile.id}`) }}</b>
      <span class="muted small">{{ t(`settings.tile.${tile.id}Help`) }}</span>
    </RouterLink>
  </nav>

  <!-- ------------------------------------------------ printers: mode -->
  <section id="printers" class="sect" data-testid="settings-printers" data-tour="settings-printers">
    <h2>{{ t('settings.printers') }}</h2>
    <p v-if="!printers.list.length && !printers.loading" class="muted">
      {{ t('settings.noPrinters') }}
      <RouterLink v-can="'operator'" to="/fleet/add">{{ t('settings.addPrinter') }}</RouterLink>
    </p>
    <div class="grid">
      <article v-for="p in printers.list" :id="`printer-${p.id}`" :key="p.id" class="panel printer" :class="{ focus: focus === p.id }" :data-testid="`settings-printer-${p.id}`">
        <header>
          <b translate="no">{{ p.id }}</b>
          <span class="muted small" translate="no">{{ p.model }}</span>
        </header>
        <PrinterModeCard v-if="p.vendor === 'bambu'" :printer="p" />
        <PrinterLinkCard v-if="p.vendor === 'bambu'" :id="`address-${p.id}`" :printer="p" />
      </article>
    </div>
  </section>

  <!-- ------------------------------------------------ filament on each printer -->
  <section id="filament" class="sect" data-testid="settings-filament" data-tour="settings-filament">
    <h2>{{ t('settings.filament') }}</h2>
    <p class="muted small">{{ t('settings.changeColour') }}</p>
    <div class="grid">
      <PrinterFilament v-for="p in printers.list" :key="p.id" :printer="p" />
    </div>
  </section>

  <!-- ------------------------------------------------ Bambu Studio folder -->
  <section id="folder" class="sect panel" data-tour="settings-folder">
    <h2>{{ t('settings.folder') }}</h2>
    <StudioFolder />
  </section>

  <!-- ------------------------------------------------ language and display -->
  <section id="display" class="sect panel" data-testid="settings-display" data-tour="settings-display">
    <h2>{{ t('settings.display') }}</h2>
    <div class="prefs">
      <div class="pref">
        <span class="label">{{ t('settings.language') }}</span>
        <div class="seg" role="radiogroup" :aria-label="t('settings.language')" translate="no">
          <button v-for="l in LOCALES" :key="l" type="button" role="radio" :aria-checked="lang === l" :lang="l"
            :class="{ on: lang === l }" :data-testid="`set-lang-${l}`" @click="setLang(l)">{{ LOCALE_NAMES[l] }}</button>
        </div>
      </div>
      <div class="pref">
        <span class="label">{{ t('settings.theme') }}</span>
        <div class="seg" role="radiogroup" :aria-label="t('settings.theme')">
          <button v-for="th in THEMES" :key="th" type="button" role="radio" :aria-checked="prefs.theme === th"
            :class="{ on: prefs.theme === th }" :data-testid="`set-theme-${th}`" @click="prefs.set({ theme: th })">{{ t(`settings.themes.${th}`) }}</button>
        </div>
      </div>
      <div class="pref">
        <span class="label">{{ t('settings.density') }}</span>
        <div class="seg" role="radiogroup" :aria-label="t('settings.density')">
          <button v-for="d in DENSITIES" :key="d" type="button" role="radio" :aria-checked="prefs.density === d"
            :class="{ on: prefs.density === d }" :data-testid="`set-density-${d}`" @click="prefs.set({ density: d })">{{ t(`settings.densities.${d}`) }}</button>
        </div>
      </div>
      <div class="pref">
        <span class="label">{{ t('settings.view') }}</span>
        <div class="seg" role="radiogroup" :aria-label="t('settings.view')">
          <button v-for="m in MODES" :key="m" type="button" role="radio" :aria-checked="prefs.mode === m"
            :class="{ on: prefs.mode === m }" :data-testid="`set-mode-${m}`" @click="prefs.set({ mode: m })">{{ t(`settings.views.${m}`) }}</button>
        </div>
        <span class="muted small">{{ prefs.expert ? t('settings.expertHelp') : t('settings.simpleHelp') }}</span>
      </div>
    </div>
  </section>

  <!-- ------------------------------------------------ more -->
  <section v-if="links.length" class="sect" data-testid="settings-more">
    <h2>{{ t('settings.more') }}</h2>
    <div class="tiles small-tiles">
      <RouterLink v-for="l in links" :key="l.id" class="tile" :to="l.to" :data-testid="`settings-link-${l.id}`">
        <Icon :name="l.icon" :size="18" />
        <b>{{ t(`settings.${l.id}`) }}</b>
        <span class="muted small">{{ t(`settings.${l.id}Help`) }}</span>
        <span v-if="l.owner" class="chip owner">{{ t('settings.ownerOnly') }}</span>
      </RouterLink>
    </div>
  </section>
</template>

<style scoped>
.tiles {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: var(--gap);
  margin-bottom: calc(var(--gap) * 1.5);
}
.tile {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 16px;
  min-height: 108px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--text);
  text-decoration: none;
}
.tile:hover {
  border-color: var(--accent-line);
}
.tile :deep(svg) {
  color: var(--accent);
}
.small-tiles .tile {
  min-height: 0;
}
.chip.owner {
  align-self: flex-start;
  font-size: 11px;
}
.sect {
  margin-bottom: calc(var(--gap) * 1.5);
  scroll-margin-top: 16px;
}
.sect h2 {
  font: 600 16px var(--font);
  margin: 0 0 10px;
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: var(--gap);
}
.printer {
  display: flex;
  flex-direction: column;
  gap: 10px;
  scroll-margin-top: 16px;
}
.printer.focus {
  border-color: var(--accent);
  box-shadow: 0 0 0 2px var(--accent-bg);
}
.printer header {
  display: flex;
  flex-direction: column;
}
.prefs {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 16px;
}
.pref {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.label {
  font-size: 12px;
  color: var(--muted);
}
.seg {
  display: inline-flex;
  flex-wrap: wrap;
  border: 1px solid var(--border);
  border-radius: 999px;
  overflow: hidden;
  align-self: flex-start;
}
.seg button {
  background: none;
  border: 0;
  padding: 6px 14px;
  font-size: 13px;
  color: var(--muted);
  cursor: pointer;
}
.seg button.on {
  background: var(--accent-bg);
  color: var(--text);
  font-weight: 600;
}
</style>
