<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink, useRoute } from 'vue-router'

import Icon from '@/components/ui/Icon.vue'
import { inMore, NAV } from '@/nav'
import { useAuth } from '@/stores/auth'
import { usePrefs } from '@/stores/prefs'
import { usePrinters } from '@/stores/printers'
import { useInventory } from '@/stores/inventory'
import { useSystem } from '@/stores/system'

defineEmits<{ navigate: [] }>()

const { t } = useI18n()
const route = useRoute()
const auth = useAuth()
const prefs = usePrefs()
const system = useSystem()
// Only the screens this person's role may open.
const visible = computed(() => NAV.filter((n) => !n.minRole || auth.can(n.minRole)))
const mainItems = computed(() => visible.value.filter((n) => n.main))
const moreItems = computed(() => visible.value.filter((n) => !n.main))

// "More": closed by default in Simple mode, open in Expert; it opens by itself when you are on one of its screens and
// remembers what you chose in this browser.
const MORE_KEY = 'pf-nav-more'
function savedMore(): boolean | null {
  try {
    const v = localStorage.getItem(MORE_KEY)
    return v === null ? null : v === '1'
  } catch {
    return null
  }
}
const moreOpen = ref(savedMore() ?? prefs.expert)
watch(() => route.path, (p) => { if (inMore(p)) moreOpen.value = true }, { immediate: true })
function toggleMore() {
  moreOpen.value = !moreOpen.value
  try {
    localStorage.setItem(MORE_KEY, moreOpen.value ? '1' : '0')
  } catch {
    /* storage blocked: it still toggles */
  }
}

const printers = usePrinters()
const inventory = useInventory()

const badges = computed<Record<string, { n: number; tone: string }>>(() => {
  // Simple mode counts what an operator can act on (an agent down); dead letters are an Expert matter.
  const systemIssues = system.unhealthy + (prefs.expert ? system.dlqTotal : 0)
  const printerIssues = printers.counts.failed
  return {
    '/system': { n: systemIssues, tone: 'danger' },
    '/live': { n: printerIssues, tone: 'danger' },
    '/fleet': { n: printerIssues, tone: 'danger' },
    '/filament': { n: inventory.openAlerts.length, tone: 'warn' },
  }
})

const moreBadge = computed(() => moreItems.value.reduce((n, i) => n + (badges.value[i.to]?.n ?? 0), 0))

const AGENT_TONE: Record<string, string> = { healthy: 'ok', late: 'warn', down: 'danger', planned: 'idle' }
</script>

<template>
  <nav aria-label="Main" class="sidenav" data-tour="sidebar">
    <div class="brand">
      <div class="logo" aria-hidden="true"><Icon name="brand" :size="16" :stroke-width="2.2" /></div>
      <div class="brand-text">
        <span class="name">PrintFarm Ops</span>
        <span class="sub">Operator console</span>
      </div>
    </div>

    <div class="groups">
      <RouterLink
        v-for="item in mainItems"
        :key="item.to"
        :to="item.to"
        class="item main"
        :class="{ active: route.path.startsWith(`${item.to}/`) }"
        active-class="active"
        :data-testid="`nav-${item.id}`"
        @click="$emit('navigate')"
      >
        <Icon :name="item.icon" :size="18" />
        <span>{{ t(`nav.${item.id}`) }}</span>
        <span v-if="badges[item.to]?.n" class="badge" :class="badges[item.to].tone">{{ badges[item.to].n }}</span>
      </RouterLink>

      <button v-if="moreItems.length" type="button" class="item more-toggle" :aria-expanded="moreOpen" aria-controls="nav-more-list"
        :title="t('nav.moreHint')" data-testid="nav-more" @click="toggleMore">
        <Icon name="more" :size="18" />
        <span>{{ t('nav.more') }}</span>
        <span v-if="!moreOpen && moreBadge" class="badge danger">{{ moreBadge }}</span>
        <Icon name="chevron" :size="14" class="chev" :class="{ open: moreOpen }" />
      </button>
      <div v-show="moreOpen" id="nav-more-list" class="more-list" data-testid="nav-more-list">
        <RouterLink
          v-for="item in moreItems"
          :key="item.to"
          :to="item.to"
          class="item"
          :class="{ active: route.path.startsWith(`${item.to}/`) }"
          active-class="active"
          :data-testid="`nav-${item.id}`"
          @click="$emit('navigate')"
        >
          <Icon :name="item.icon" />
          <span>{{ t(`nav.${item.id}`) }}</span>
          <span v-if="item.phase" class="soon" :title="`Arrives in phase ${item.phase}`">P{{ item.phase }}</span>
          <span v-else-if="badges[item.to]?.n" class="badge" :class="badges[item.to].tone">{{ badges[item.to].n }}</span>
        </RouterLink>
      </div>
    </div>

    <div class="agents">
      <span v-if="prefs.expert" class="group" data-testid="nav-agents">{{ t('nav.agents') }}</span>
      <component
        :is="auth.can('operator') ? RouterLink : 'span'"
        v-for="a in prefs.expert ? system.coreAgents : []"
        :key="a.name"
        v-bind="auth.can('operator') ? { to: { path: '/system', query: { tab: 'agents' } } } : {}"
        class="agent"
      >
        <span class="dot" :class="AGENT_TONE[a.status]" aria-hidden="true" />{{ a.label }}
        <span class="sr-only">: {{ a.status }}</span>
      </component>
      <span v-if="prefs.expert && !system.coreAgents.length" class="agent muted">Loading…</span>
      <RouterLink to="/help" class="agent help" data-testid="nav-help" @click="$emit('navigate')">User guide · <span lang="he">מדריך למשתמש</span></RouterLink>
    </div>
  </nav>
</template>

<style scoped>
.sidenav {
  background: var(--surface);
  border-inline-end: 1px solid var(--border);
  padding: 20px 14px;
  display: flex;
  flex-direction: column;
  gap: 20px;
  min-height: 100%;
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 6px;
}
.logo {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  background: var(--accent);
  color: var(--on-accent);
  display: flex;
  align-items: center;
  justify-content: center;
}
.brand-text {
  display: flex;
  flex-direction: column;
}
.name {
  font: 700 14px var(--font-display);
}
.sub {
  font-size: 11px;
  color: var(--muted);
}
.groups {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.group {
  font: 600 11px var(--font);
  color: var(--muted);
  letter-spacing: 0.06em;
  text-transform: uppercase;
  padding: 10px 12px 4px;
}
.item {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 40px;
  padding: 0 12px;
  border-radius: var(--radius-sm);
  text-decoration: none;
  font: 500 13px var(--font);
  color: var(--muted);
  border: 1px solid transparent;
}
.item:hover {
  color: var(--text);
}
.item.active {
  color: var(--text);
  background: var(--surface-2);
  border-color: var(--border);
}
.item.active :deep(svg) {
  color: var(--accent);
}
.item .badge {
  margin-inline-start: auto;
}
.item.main {
  min-height: 44px;
  font: 600 14px var(--font);
}
.more-toggle {
  background: none;
  width: 100%;
  cursor: pointer;
  margin-top: 8px;
  text-align: start;
}
.more-toggle .chev {
  margin-inline-start: auto;
  transition: transform 0.15s;
}
.more-toggle .badge + .chev {
  margin-inline-start: 6px;
}
.chev.open {
  transform: rotate(90deg);
}
[dir='rtl'] .chev:not(.open) {
  transform: rotate(180deg);
}
.more-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding-inline-start: 8px;
}
.more-list .item {
  min-height: 36px;
}
.soon {
  margin-inline-start: auto;
  font: 500 10px var(--font-mono);
  color: var(--idle);
  border: 1px solid var(--border);
  border-radius: 4px;
  padding: 0 4px;
}
.agents {
  margin-top: auto;
  border-top: 1px solid var(--border);
  padding: 14px 6px 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.agents .group {
  padding: 0;
}
.agent {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--muted);
  text-decoration: none;
}
.agent.help {
  margin-top: 10px;
  color: var(--accent);
}
.agent .dot {
  width: 6px;
  height: 6px;
}
</style>
