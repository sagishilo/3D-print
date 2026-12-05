// End-to-end: a Bambu Studio "Export plate sliced file" (no meshes inside, only the plate's G-code and metadata) is a
// usable sliced template. The import reads the 3 cubes on the plate as 3 pieces per print; the draft card says so,
// in English and in Hebrew. The product is deleted at the end.
import { fileURLToPath } from 'node:url'

import { expect, type Page, test } from '@playwright/test'

const PASSWORD = process.env.PRINTFARM_PASSWORD ?? ''
const USER = process.env.PRINTFARM_USER ?? 'admin'
const SHOTS = process.env.PW_SCREENSHOTS ?? ''

test.skip(!PASSWORD, 'set PRINTFARM_PASSWORD to the admin password of the running stack')

const SKU = `CUBES-${Date.now().toString(36).slice(-5).toUpperCase()}`
const FIXTURE = fileURLToPath(new URL('./fixtures/cubes-plate-export.gcode.3mf', import.meta.url))

async function signIn(page: Page) {
  await page.goto('/catalog')
  await page.locator('#user').fill(USER)
  await page.locator('#pass').fill(PASSWORD)
  await page.locator('button[type=submit]').click()
  await expect(page.getByTestId('user-menu')).toBeVisible()
}

async function csrf(page: Page) {
  return (await page.context().cookies()).find((c) => c.name === 'pf_csrf')?.value ?? ''
}

async function setLang(page: Page, lang: 'en' | 'he') {
  const r = await page.request.patch('/api/v1/auth/prefs', { headers: { 'X-CSRF-Token': await csrf(page) }, data: { lang } })
  expect(r.ok()).toBe(true)
}

test('a plate export without meshes imports as a sliced draft that makes 3 pieces per print', async ({ page }) => {
  test.setTimeout(90_000)
  await signIn(page)
  try {
    await page.getByText('switched off too').locator('input').check()
    await page.getByTestId('add-model').click()
    await page.getByTestId('import-3mf').click()
    const dialog = page.getByTestId('product-dialog')
    await dialog.getByTestId('file').setInputFiles(FIXTURE)
    const info = dialog.getByTestId('upload-info')
    await expect(info).toContainText('sliced (1 plate)')
    await expect(info.getByTestId('upload-pieces')).toHaveText('3 pieces per print')
    await expect(info).toContainText('80 × 20 mm')
    await expect(info).toContainText('printer N1')
    await expect(info).not.toContainText('no objects')
    await dialog.getByTestId('sku').fill(SKU)
    await dialog.getByTestId('name').fill(`Slime cubes ${SKU}`)
    await dialog.getByTestId('price').fill('12')
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/m1-import-en.png` })
    await dialog.getByTestId('save-product').click()

    const card = page.getByTestId(`sku-${SKU}`)
    await expect(card).toBeVisible({ timeout: 20_000 })
    await expect(card).toContainText('3MF · sliced')
    await expect(card.getByTestId(`pieces-${SKU}`)).toHaveText('3 pieces per print')

    // M4: the plan for 4 pieces with this 3-per-print file: 2 prints, 2 spare pieces to the shelf
    const plan = await (await page.request.get(`/api/v1/catalog/products/${SKU}/plan?quantity=4`)).json()
    expect([plan.plan.prints, plan.plan.spares, plan.prepared]).toEqual([2, 2, [3]])
    expect(plan.studio_file).toBe(`${SKU}.gcode.3mf`)
    const six = await (await page.request.get(`/api/v1/catalog/products/${SKU}/plan?quantity=4&per_plate=6`)).json()
    expect(six.has_per_plate).toBe(false)
    // the filters: it is ready to print (sliced, on sale), not one that needs preparing
    await page.getByTestId('filter-ready').click()
    await expect(card).toBeVisible()
    await page.getByTestId('filter-preparing').click()
    await expect(card).toHaveCount(0)
    await page.getByTestId('filter-all').click()
    await expect(card).toBeVisible()
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/m4-products-en.png` })
    if (SHOTS) {
      await card.screenshot({ path: `${SHOTS}/m1-card-en.png` })
      // the Bambu Studio list (on this PC: whatever is in imports/sliced; shown, not checked)
      await page.getByTestId('add-model').click()
      await page.getByTestId('add-model-chooser').screenshot({ path: `${SHOTS}/m4-add-model-en.png` })
      await page.getByTestId('open-studio').click()
      await expect(page.getByTestId('studio-dialog')).toBeVisible()
      await page.waitForTimeout(1500)
      await page.getByTestId('studio-dialog').screenshot({ path: `${SHOTS}/m1-studio-en.png` })
      await page.keyboard.press('Escape')
    }

    await setLang(page, 'he')
    await page.reload()
    await expect(page.locator('html')).toHaveAttribute('dir', 'rtl')
    await expect(page.getByTestId(`pieces-${SKU}`)).toHaveText('3 חלקים בכל הדפסה', { timeout: 20_000 })
    if (SHOTS) {
      await page.getByTestId(`sku-${SKU}`).screenshot({ path: `${SHOTS}/m1-card-he.png` })
      await page.screenshot({ path: `${SHOTS}/m4-products-he.png` })
      await page.getByTestId('add-model').click()
      await expect(page.getByTestId('add-model-chooser')).toContainText('מ-Bambu Studio')
      await page.getByTestId('add-model-chooser').screenshot({ path: `${SHOTS}/m4-add-model-he.png` })
      await page.keyboard.press('Escape')
      await page.getByTestId('add-model').click()
      await page.getByTestId('open-studio').click()
      await expect(page.getByTestId('studio-dialog')).toBeVisible()
      await page.waitForTimeout(1500)
      await page.getByTestId('studio-dialog').screenshot({ path: `${SHOTS}/m1-studio-he.png` })
    }
  } finally {
    await setLang(page, 'en')
    await page.request.post('/api/v1/commands/catalog.delete', { headers: { 'X-CSRF-Token': await csrf(page) },
      data: { sku: SKU } })
  }
})
