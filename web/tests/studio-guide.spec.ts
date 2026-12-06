// The Bambu Studio picture guide (after the M8 no-go): the steps of each case, a picture per step with the place to
// click outlined, the farm's folder and the file name on the export step, the tips that save a reprint, and Hebrew.
// @vitest-environment jsdom
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'

import StudioGuide from '@/components/studio/StudioGuide.vue'
import StudioScene from '@/components/studio/StudioScene.vue'
import { applyLocale } from '@/i18n'
import { BAMBU, guideSteps, guideTips } from '@/lib/studio-guide'

afterEach(() => applyLocale('en'))

describe('the steps', () => {
  it('one piece: open, printer, filament, slice, export, done', () => {
    expect(guideSteps('one').map((s) => s.scene)).toEqual(['import', 'printer', 'filament', 'slice', 'export', 'done'])
  })
  it('several pieces add the copies; several colours add one piece per colour, its colour, and one at a time', () => {
    expect(guideSteps('copies').map((s) => s.scene)).toEqual(['import', 'printer', 'filament', 'copies', 'slice', 'export', 'done'])
    expect(guideSteps('mix').map((s) => s.key)).toEqual(['open', 'printer', 'filamentMix', 'copiesMix', 'colours', 'sequence', 'slice', 'export', 'done'])
  })
  it('the tips fit the case', () => {
    expect(guideTips('one')).toEqual(['onePlate', 'offPlate', 'name'])
    expect(guideTips('one', false)).toEqual(['onePlate', 'offPlate', 'nameAny'])
    expect(guideTips('copies')).toContain('count')
    expect(guideTips('mix')).toEqual(expect.arrayContaining(['byObject', 'short', 'sameMaterial']))
  })
})

const at = async (w: ReturnType<typeof mount>, n: number) => {
  for (let i = 1; i < n; i++) await w.get('[data-testid=guide-next]').trigger('click')
}

describe('the guide', () => {
  it('walks through the copies with the numbers to type, then the folder and the file name', async () => {
    const w = mount(StudioGuide, { props: { kind: 'copies', n: 6, file: 'CUBE.gcode.3mf' } })
    expect(w.get('[data-testid=guide-count]').text()).toBe('Step 1 of 7')
    expect(w.get('[data-testid=guide-back]').attributes('disabled')).toBeDefined()
    await at(w, 4)
    expect(w.get('[data-testid=guide-title]').text()).toBe('Put 6 pieces on the plate')
    expect(w.get('[data-testid=guide-text]').text()).toContain('In Number of copies type 5 and press OK')
    expect(w.get('[data-scene]').attributes('data-scene')).toBe('copies')
    expect(w.get('[data-scene]').text()).toContain(BAMBU.clone)
    await at(w, 3)
    expect(w.get('[data-testid=guide-title]').text()).toBe('Save it into the farm’s folder')
    const exp = w.get('[data-testid=guide-export]').text()
    expect(exp).toContain('C:\\dev\\3D_Printer\\imports\\sliced')
    expect(exp).toContain('CUBE.gcode.3mf')
    expect(w.get('[data-scene]').text()).toContain('Export plate sliced file')
    await w.get('[data-testid=guide-next]').trigger('click')
    expect(w.get('[data-testid=guide-next]').text()).toBe('Done')
    await w.get('[data-testid=guide-next]').trigger('click')
    expect(w.emitted('done')).toHaveLength(1)
  })

  it('Settings: pick the case; colours ask for one piece at a time, with why', async () => {
    const w = mount(StudioGuide, { props: { pick: true } })
    await w.get('[data-testid=guide-kind-mix]').trigger('click')
    expect(w.get('[data-testid=guide-count]').text()).toBe('Step 1 of 9')
    await w.get('[data-testid=guide-dot-6]').trigger('click')
    expect(w.get('[data-testid=guide-title]').text()).toBe('Print one piece at a time')
    expect(w.get('[data-scene]').text()).toContain('By object')
    expect(w.get('[data-testid=guide-tip-byObject]').text()).toContain('about 25 min and 8 g')
    expect(w.get('[data-testid=guide-tip-short]').text()).toContain('2.5 cm')
    expect(w.get('[data-testid=guide-tip-onePlate]').text()).toContain('One plate per file.')
  })

  it('a picture keeps Bambu Studio’s English, left to right, and outlines where to click', () => {
    const w = mount(StudioScene, { props: { scene: 'slice', kind: 'one' } })
    const svg = w.get('svg')
    expect(svg.attributes('translate')).toBe('no')
    expect(svg.attributes('dir')).toBe('ltr')
    expect(svg.text()).toContain('Slice plate')
    expect(w.findAll('.hl')).toHaveLength(1)
  })

  it('in Hebrew: the steps in Hebrew, Bambu Studio’s buttons as they are', async () => {
    applyLocale('he')
    const w = mount(StudioGuide, { props: { kind: 'copies', n: 3, file: 'CUBE.gcode.3mf' } })
    expect(w.get('[data-testid=guide-count]').text()).toBe('שלב 1 מתוך 7')
    await at(w, 4)
    expect(w.get('[data-testid=guide-title]').text()).toBe('שמים 3 חלקים על המשטח')
    expect(w.get('[data-testid=guide-text]').text()).toContain('Clone (Ctrl+K)')
    expect(w.get('[data-scene]').text()).toContain('Number of copies:')
  })
})
