// The picture guide to preparing a print in Bambu Studio (after the M8 no-go: the farm does not slice, Bambu Studio
// on this PC does). Three cases: one piece, several pieces on one print, several colours on one print. Each step
// has a picture (components/studio/StudioScene.vue) and words in en.ts / he.ts under studioGuide.
//
// Bambu Studio's own words below are its English interface, checked against its source (v02.09.02.62: MainFrame.cpp,
// GUI_Factories.cpp, Plater.cpp, Tab.cpp, PrintConfig.cpp, KBShortcutsDialog.cpp). Bambu Studio has no Hebrew, so the
// pictures keep them in English (translate="no") and the Hebrew steps name them the same way.

export type GuideKind = 'one' | 'copies' | 'mix'
export type Scene = 'import' | 'printer' | 'filament' | 'copies' | 'colours' | 'sequence' | 'slice' | 'export' | 'done'

export interface GuideStep {
  scene: Scene
  key: string // studioGuide.step.<key>.title / .text
}

export const GUIDE_KINDS: GuideKind[] = ['one', 'copies', 'mix']

/** The steps of one case, in order. */
export function guideSteps(kind: GuideKind): GuideStep[] {
  const steps: GuideStep[] = [
    { scene: 'import', key: 'open' },
    { scene: 'printer', key: 'printer' },
    { scene: 'filament', key: kind === 'mix' ? 'filamentMix' : 'filament' },
  ]
  if (kind === 'copies') steps.push({ scene: 'copies', key: 'copies' })
  if (kind === 'mix') steps.push({ scene: 'copies', key: 'copiesMix' }, { scene: 'colours', key: 'colours' }, { scene: 'sequence', key: 'sequence' })
  steps.push({ scene: 'slice', key: 'slice' }, { scene: 'export', key: 'export' }, { scene: 'done', key: 'done' })
  return steps
}

/** The tips of one case ("Good to know"), as studioGuide.tip.<key>. */
export function guideTips(kind: GuideKind, forProduct = true): string[] {
  const tips = ['onePlate', 'offPlate', forProduct ? 'name' : 'nameAny']
  if (kind === 'copies') tips.push('count', 'gap')
  if (kind === 'mix') tips.push('byObject', 'short', 'sameMaterial')
  return tips
}

/** How many pieces a case shows when nobody said (Settings' guide): 4 on one print, 2 colours. */
export const defaultPieces = (kind: GuideKind) => (kind === 'copies' ? 4 : kind === 'mix' ? 2 : 1)

/** Bambu Studio's words, as it shows them. */
export const BAMBU = {
  file: 'File',
  newProject: 'New Project',
  openProject: 'Open Project...',
  saveProject: 'Save Project',
  import: 'Import',
  importModel: 'Import 3MF/STL/STEP/SVG/OBJ/AMF...',
  export: 'Export',
  exportPlate: 'Export plate sliced file...',
  exportAll: 'Export all plate sliced file...',
  ctrlI: 'Ctrl+I',
  ctrlG: 'Ctrl+G',
  ctrlK: 'Ctrl+K',
  prepare: 'Prepare',
  preview: 'Preview',
  device: 'Device',
  slicePlate: 'Slice plate',
  printPlate: 'Print plate',
  printer: 'Printer',
  plateType: 'Plate type',
  texturedPei: 'Textured PEI Plate',
  filament: 'Filament',
  plaBasic: 'Bambu PLA Basic',
  process: 'Process',
  processPreset: '0.20mm Standard',
  tabs: ['Quality', 'Strength', 'Speed', 'Support', 'Others'],
  printSequence: 'Print sequence',
  byLayer: 'By layer',
  byObject: 'By object',
  clone: 'Clone',
  numberOfCopies: 'Number of copies:',
  ok: 'OK',
  fillBed: 'Fill bed with copies',
  changeFilament: 'Change filament',
  delete: 'Delete',
  arrange: 'A: Arrange',
  fileName: 'File name:',
  save: 'Save',
} as const

/** The printer names Bambu Studio lists (Printer box), by the farm's model codes. */
export const PRINTER_PRESET: Record<string, string> = {
  N1: 'Bambu Lab A1 mini 0.4 nozzle',
  N2S: 'Bambu Lab A1 0.4 nozzle',
}
export const DEFAULT_PRESET = PRINTER_PRESET.N1

/** Filament colours in the pictures: blue, red, yellow, white (Bambu PLA Basic shades). */
export const PICTURE_COLOURS = ['#0086D6', '#C12E1F', '#F4D53F', '#F5F5F5']
/** Bambu Studio's green (its buttons and highlights). */
export const BAMBU_GREEN = '#00AE42'
/** The file name a picture shows when there is no product yet. */
export const PICTURE_FILE = 'Card stand.gcode.3mf'
