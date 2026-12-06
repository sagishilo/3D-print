<script setup lang="ts">
// One picture of the Bambu Studio guide: a drawing of its window (menu and tabs on top, Printer / Filament / Process
// on the left, the plate in the middle) with the place to click outlined in Bambu green and a pointer on it. A drawing,
// not a screenshot: it stays right in light and dark, on a phone, and when Bambu Studio moves a pixel. Its words are
// Bambu Studio's own (lib/studio-guide.ts), so it is translate="no" and always left to right; the last picture is the
// dashboard, in the dashboard's language.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import { STUDIO_FOLDER } from '@/lib/catalog'
import { BAMBU, DEFAULT_PRESET, PICTURE_COLOURS, PICTURE_FILE, type GuideKind, type Scene } from '@/lib/studio-guide'

const props = withDefaults(defineProps<{ scene: Scene; kind: GuideKind; n?: number; file?: string; printer?: string; label?: string }>(), {
  n: 1,
  file: PICTURE_FILE,
  printer: DEFAULT_PRESET,
  label: '',
})
const { t } = useI18n()

type Box = { x: number; y: number; w: number; h: number }

const colours = computed(() => (props.kind === 'mix' ? Math.min(Math.max(props.n, 2), 4) : 1))
const processPreset = computed(() => `${BAMBU.processPreset} @BBL ${props.printer.includes('mini') ? 'A1M' : 'A1'}`)
const active = computed(() => (props.scene === 'slice' ? BAMBU.preview : BAMBU.prepare))

// the pieces on the plate: none before the model is opened, then one, n copies, or one per colour
const count = computed(() => {
  if (props.scene === 'import') return 0
  if (props.kind === 'one' || ['printer', 'filament'].includes(props.scene)) return 1
  return props.kind === 'mix' ? colours.value : props.n
})
const lerp = (a: number, b: number, k: number) => a + (b - a) * k
const pieces = computed(() => {
  const c = Math.min(count.value, 9)
  const cols = Math.ceil(Math.sqrt(c))
  const rows = Math.ceil(c / cols)
  return Array.from({ length: c }, (_, i) => {
    const u = cols === 1 ? 0.5 : lerp(0.3, 0.7, (i % cols) / (cols - 1))
    const v = rows === 1 ? 0.55 : lerp(0.38, 0.72, Math.floor(i / cols) / (rows - 1))
    const x = lerp(lerp(290, 560, u), lerp(250, 600, u), v)
    const y = lerp(120, 330, v)
    const s = 20 + 16 * v
    const coloured = props.kind === 'mix' && ['colours', 'sequence', 'slice', 'export', 'done'].includes(props.scene)
    return { x, y, s, fill: PICTURE_COLOURS[coloured ? i % colours.value : 0] }
  })
})

const filaments = computed(() => PICTURE_COLOURS.slice(0, props.kind === 'mix' && props.scene !== 'printer' ? Math.min(colours.value, 2) : 1))

const FOCUS: Record<Scene, Box[]> = {
  import: [{ x: 180, y: 78, w: 250, h: 22 }],
  printer: [{ x: 6, y: 56, w: 186, h: 52 }],
  filament: [{ x: 6, y: 112, w: 186, h: 76 }],
  copies: [{ x: 382, y: 156, w: 166, h: 20 }, { x: 420, y: 262, w: 206, h: 76 }],
  colours: [{ x: 382, y: 196, w: 166, h: 20 }, { x: 550, y: 216, w: 80, h: 20 }],
  sequence: [{ x: 149, y: 235, w: 40, h: 17 }, { x: 6, y: 258, w: 186, h: 26 }],
  slice: [{ x: 486, y: 4, w: 74, h: 26 }],
  export: [{ x: 180, y: 98, w: 250, h: 22 }, { x: 300, y: 226, w: 330, h: 104 }],
  done: [{ x: 196, y: 248, w: 268, h: 36 }],
}
const focus = computed(() => FOCUS[props.scene])
// where the pointer's tip goes: on the thing to click, clear of the words under it
const POINTER: Record<Scene, [number, number]> = {
  import: [330, 92], printer: [150, 76], filament: [150, 150], copies: [552, 170], colours: [612, 232],
  sequence: [176, 249], slice: [540, 22], export: [410, 112], done: [420, 270],
}
const pointer = computed(() => ({ x: POINTER[props.scene][0], y: POINTER[props.scene][1] }))
const menuOpen = computed(() => props.scene === 'import' || props.scene === 'export')
const menuOn = computed(() => (props.scene === 'import' ? BAMBU.import : BAMBU.export))
const contextOn = computed(() => (props.scene === 'colours' ? BAMBU.changeFilament : BAMBU.clone))
const contextItems = [BAMBU.clone, BAMBU.fillBed, BAMBU.changeFilament, BAMBU.delete]
const TAB_X = [12, 46, 86, 116, 153]          // Quality, Strength, Speed, Support, Others at 8.5 px
const tabX = (i: number) => TAB_X[i]
const shortFile = computed(() => (props.file.length > 34 ? props.file.slice(0, 31) + '…' : props.file))
const folder = computed(() => (STUDIO_FOLDER.length > 44 ? '…' + STUDIO_FOLDER.slice(-43) : STUDIO_FOLDER))
const product = computed(() => props.file.replace(/\.gcode\.3mf$|\.3mf$/i, ''))
</script>

<template>
  <svg class="scene" viewBox="0 0 640 360" role="img" :aria-label="label" translate="no" dir="ltr" :data-scene="scene" data-testid="studio-scene">
    <template v-if="scene !== 'done'">
      <!-- the window -->
      <rect class="win" x="0.5" y="0.5" width="639" height="359" rx="10" />
      <path class="bar" d="M1 11 a10 10 0 0 1 10 -10 h618 a10 10 0 0 1 10 10 v23 h-638 z" />
      <rect class="btn" x="10" y="7" width="52" height="20" rx="4" />
      <text class="t" x="36" y="21" text-anchor="middle">{{ BAMBU.file }} ▾</text>
      <g v-for="(tab, i) in [BAMBU.prepare, BAMBU.preview, BAMBU.device]" :key="tab">
        <text class="t" :class="{ strong: tab === active }" :x="270 + i * 75" y="22" text-anchor="middle">{{ tab }}</text>
        <rect v-if="tab === active" class="green" :x="270 + i * 75 - 26" y="29" width="52" height="3" rx="1.5" />
      </g>
      <rect class="green" x="488" y="6" width="70" height="22" rx="4" />
      <text class="t on-green" x="523" y="21" text-anchor="middle">{{ BAMBU.slicePlate }}</text>
      <rect class="btn" x="564" y="6" width="68" height="22" rx="4" />
      <text class="t" x="598" y="21" text-anchor="middle">{{ BAMBU.printPlate }}</text>

      <!-- the left side: Printer, Filament, Process -->
      <rect class="side" x="1" y="34" width="196" height="325" />
      <text class="t strong" x="12" y="52">{{ BAMBU.printer }}</text>
      <rect class="field" x="10" y="60" width="178" height="22" rx="3" />
      <text class="t small" x="16" y="75">{{ printer }} ▾</text>
      <text class="t small muted" x="12" y="100">{{ BAMBU.plateType }}</text>
      <text class="t small" x="186" y="100" text-anchor="end">{{ BAMBU.texturedPei }}</text>
      <text class="t strong" x="12" y="126">{{ BAMBU.filament }}</text>
      <text class="t strong" x="186" y="126" text-anchor="end">+</text>
      <g v-for="(c, i) in filaments" :key="i">
        <rect class="field" x="10" :y="134 + i * 26" width="178" height="22" rx="3" />
        <rect :x="15" :y="138 + i * 26" width="14" height="14" rx="2" :fill="c" class="swatch" />
        <text class="t small num" x="22" :y="149 + i * 26" text-anchor="middle">{{ i + 1 }}</text>
        <text class="t small" x="36" :y="149 + i * 26">{{ BAMBU.plaBasic }}</text>
      </g>
      <text class="t strong" x="12" y="204">{{ BAMBU.process }}</text>
      <rect class="field" x="10" y="210" width="178" height="20" rx="3" />
      <text class="t small" x="16" y="224">{{ processPreset }}</text>
      <g v-for="(tab, i) in BAMBU.tabs" :key="tab">
        <text class="t tiny" :class="{ strong: (scene === 'sequence') === (tab === 'Others') && (scene === 'sequence' || i === 0) }" :x="tabX(i)" y="247">{{ tab }}</text>
      </g>
      <template v-if="scene === 'sequence'">
        <rect class="green" x="153" y="250" width="30" height="2" />
        <text class="t small" x="12" y="275">{{ BAMBU.printSequence }}</text>
        <rect class="field" x="104" y="262" width="84" height="18" rx="3" />
        <text class="t small strong" x="110" y="275">{{ BAMBU.byObject }} ▾</text>
      </template>
      <template v-else>
        <rect class="ghost" x="12" y="262" width="90" height="8" rx="4" />
        <rect class="ghost" x="12" y="284" width="120" height="8" rx="4" />
        <rect class="ghost" x="12" y="306" width="70" height="8" rx="4" />
      </template>

      <!-- the plate and the pieces on it -->
      <polygon class="plate" points="290,120 560,120 600,330 250,330" />
      <line v-for="k in 5" :key="k" class="grid" :x1="lerp(290, 250, k / 6)" :y1="lerp(120, 330, k / 6)" :x2="lerp(560, 600, k / 6)" :y2="lerp(120, 330, k / 6)" />
      <g v-for="(p, i) in pieces" :key="i">
        <rect :x="p.x - p.s / 2" :y="p.y - p.s" :width="p.s" :height="p.s" rx="2" :fill="p.fill" class="piece" />
        <rect :x="p.x - p.s / 2" :y="p.y - p.s" :width="p.s" :height="p.s * 0.28" rx="2" class="shine" />
      </g>
      <text v-if="count > 9" class="t strong" x="425" y="345" text-anchor="middle">× {{ count }}</text>
      <text v-if="scene === 'import'" class="t muted" x="425" y="230" text-anchor="middle">{{ BAMBU.ctrlI }}</text>

      <!-- Slice: the preview's time and weight -->
      <g v-if="scene === 'slice'">
        <rect class="menu" x="470" y="44" width="160" height="50" rx="6" />
        <text class="t small" x="482" y="64">⏱ 1h 05m</text>
        <text class="t small" x="482" y="84">⚖ 23.4 g</text>
      </g>

      <!-- File menu (open the model, export the plate) -->
      <g v-if="menuOpen">
        <rect class="menu" x="10" y="30" width="170" height="96" rx="4" />
        <text v-for="(item, i) in [BAMBU.newProject, BAMBU.openProject, BAMBU.import + ' ▸', BAMBU.export + ' ▸']" :key="item"
          class="t small" :class="{ strong: item.startsWith(menuOn) }" x="20" :y="49 + i * 21">{{ item }}</text>
        <rect class="on" x="12" :y="scene === 'import' ? 77 : 98" width="166" height="20" rx="3" />
        <rect class="menu" x="180" :y="scene === 'import' ? 78 : 98" width="250" :height="scene === 'import' ? 22 : 44" rx="4" />
        <template v-if="scene === 'import'">
          <text class="t small strong" x="188" y="93">{{ BAMBU.importModel }}</text>
          <text class="t small muted" x="424" y="93" text-anchor="end">{{ BAMBU.ctrlI }}</text>
        </template>
        <template v-else>
          <text class="t small strong" x="188" y="113">{{ BAMBU.exportPlate }}</text>
          <text class="t small muted" x="424" y="113" text-anchor="end">{{ BAMBU.ctrlG }}</text>
          <text class="t small muted" x="188" y="135">{{ BAMBU.exportAll }}</text>
        </template>
      </g>

      <!-- Export: Windows' save window, in the farm's folder, with the product's name -->
      <g v-if="scene === 'export'">
        <rect class="menu" x="300" y="226" width="330" height="104" rx="6" />
        <text class="t tiny muted" x="312" y="244">📁</text>
        <rect class="field" x="326" y="232" width="294" height="18" rx="3" />
        <text class="t tiny" x="332" y="245">{{ folder }}</text>
        <text class="t small" x="312" y="276">{{ BAMBU.fileName }}</text>
        <rect class="field" x="378" y="263" width="242" height="20" rx="3" />
        <text class="t small strong" x="384" y="277">{{ shortFile }}</text>
        <rect class="green" x="560" y="296" width="60" height="22" rx="4" />
        <text class="t on-green" x="590" y="311" text-anchor="middle">{{ BAMBU.save }}</text>
      </g>

      <!-- right-click on a piece: Clone, Fill bed with copies, Change filament -->
      <g v-if="scene === 'copies' || scene === 'colours'">
        <rect class="menu" x="380" y="150" width="170" height="90" rx="4" />
        <rect class="on" x="382" :y="scene === 'colours' ? 196 : 156" width="166" height="20" rx="3" />
        <g v-for="(item, i) in contextItems" :key="item">
          <text class="t small" :class="{ strong: item === contextOn || (kind === 'copies' && item === BAMBU.fillBed) }" x="390" :y="170 + i * 20">
            {{ item }}{{ item === BAMBU.changeFilament ? ' ▸' : '' }}
          </text>
        </g>
        <text class="t tiny muted" x="542" y="170" text-anchor="end">{{ BAMBU.ctrlK }}</text>
      </g>
      <g v-if="scene === 'copies'">
        <rect class="menu" x="420" y="262" width="206" height="76" rx="6" />
        <text class="t small strong" x="432" y="280">{{ BAMBU.clone }}</text>
        <text class="t small" x="432" y="304">{{ BAMBU.numberOfCopies }}</text>
        <rect class="field" x="530" y="291" width="40" height="20" rx="3" />
        <text class="t small strong" x="550" y="305" text-anchor="middle">{{ kind === 'mix' ? colours - 1 : n - 1 }}</text>
        <rect class="green" x="576" y="314" width="40" height="18" rx="4" />
        <text class="t tiny on-green" x="596" y="327" text-anchor="middle">{{ BAMBU.ok }}</text>
      </g>
      <g v-if="scene === 'colours'">
        <rect class="menu" x="550" y="196" width="82" :height="12 + 20 * Math.min(colours, 2)" rx="4" />
        <g v-for="(c, i) in PICTURE_COLOURS.slice(0, Math.min(colours, 2))" :key="c">
          <rect :x="558" :y="202 + i * 20" width="12" height="12" rx="2" :fill="c" class="swatch" />
          <text class="t small" :class="{ strong: i === 1 }" x="576" :y="212 + i * 20">{{ i + 1 }}</text>
        </g>
      </g>
      <text v-if="scene === 'copies' && kind === 'copies'" class="t tiny muted" x="214" y="345">{{ BAMBU.arrange }}</text>
    </template>

    <!-- Done: the product in the dashboard -->
    <template v-else>
      <rect class="win" x="0.5" y="0.5" width="639" height="359" rx="10" />
      <rect class="menu" x="196" y="40" width="268" height="250" rx="10" />
      <rect class="side" x="206" y="50" width="248" height="130" rx="6" />
      <g v-for="(p, i) in pieces" :key="i">
        <rect :x="p.x - 95 - p.s / 2" :y="p.y - 125 - p.s" :width="p.s" :height="p.s" rx="2" :fill="p.fill" class="piece" />
      </g>
      <text class="t strong big" x="210" y="206">{{ product }}</text>
      <rect class="ok-bg" x="208" y="216" width="120" height="20" rx="10" />
      <text class="t small ok" x="268" y="230" text-anchor="middle">{{ t('products.ready') }}</text>
      <rect class="green" x="206" y="252" width="248" height="28" rx="6" />
      <text class="t on-green" x="330" y="270" text-anchor="middle">▶ {{ t('catalog.print') }}</text>
    </template>

    <!-- where to click -->
    <rect v-for="(f, i) in focus" :key="i" class="hl" :x="f.x" :y="f.y" :width="f.w" :height="f.h" rx="5" />
    <path class="pointer" :transform="`translate(${pointer.x} ${pointer.y})`" d="M0 0 L0 17 L4.5 13 L8 20 L11 18.6 L7.6 12 L13 12 Z" />
  </svg>
</template>

<style scoped>
.scene {
  width: 100%;
  height: auto;
  display: block;
  direction: ltr;
}
.win {
  fill: var(--surface);
  stroke: var(--border-strong);
}
.bar {
  fill: var(--surface-2);
}
.side {
  fill: var(--surface-2);
}
.btn,
.field {
  fill: var(--surface);
  stroke: var(--border);
}
.menu {
  fill: var(--surface);
  stroke: var(--border-strong);
  filter: drop-shadow(0 2px 4px var(--scrim));
}
.on {
  fill: var(--accent-bg);
}
.green {
  fill: var(--brand-bambu);
}
.ok-bg {
  fill: var(--ok-bg);
}
.ghost {
  fill: var(--border);
}
.plate {
  fill: var(--surface-2);
  stroke: var(--border-strong);
}
.grid {
  stroke: var(--border);
}
.piece {
  stroke: var(--border-strong);
  stroke-width: 0.8;
}
.shine {
  fill: var(--surface);
  opacity: 0.35;
}
.swatch {
  stroke: var(--border-strong);
  stroke-width: 0.8;
}
.t {
  font-family: var(--font);
  font-size: 11px;
  fill: var(--text);
}
.t.small {
  font-size: 9.5px;
}
.t.tiny {
  font-size: 8.5px;
}
.t.big {
  font-size: 14px;
}
.t.strong {
  font-weight: 700;
}
.t.muted {
  fill: var(--muted);
}
.t.ok {
  fill: var(--ok);
  font-weight: 600;
}
.t.num {
  font-weight: 700;
  fill: var(--text);
}
.t.on-green {
  fill: var(--on-brand);
  font-weight: 600;
}
.hl {
  fill: none;
  stroke: var(--brand-bambu);
  stroke-width: 2.5;
  animation: pulse 1.6s ease-in-out infinite;
}
.pointer {
  fill: var(--text);
  stroke: var(--surface);
  stroke-width: 1.2;
}
@keyframes pulse {
  50% {
    stroke-opacity: 0.35;
  }
}
@media (prefers-reduced-motion: reduce) {
  .hl {
    animation: none;
  }
}
</style>
