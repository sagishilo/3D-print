// End-to-end: Print on the running (simulated) stack. A sliced product says where it would print; one click on Print
// sends one piece, and the line under the button follows the job until a printer has it. The stock order is
// cancelled at the end if it is still open.
import { fileURLToPath } from 'node:url'

import { expect, type Page, test } from '@playwright/test'

const PASSWORD = process.env.PRINTFARM_PASSWORD ?? ''
const USER = process.env.PRINTFARM_USER ?? 'admin'
const SHOTS = process.env.PW_SCREENSHOTS ?? ''

test.skip(!PASSWORD, 'set PRINTFARM_PASSWORD to the admin password of the running stack')

const SKU = `PRINT-${Date.now().toString(36).slice(-5).toUpperCase()}`

async function signIn(page: Page) {
  await page.goto('/catalog')
  await page.locator('#user').fill(USER)
  await page.locator('#pass').fill(PASSWORD)
  await page.locator('button[type=submit]').click()
  await expect(page.getByTestId('user-menu')).toBeVisible()
}

test('one click on Print sends one piece, and the card follows it to a printer', async ({ page }) => {
  test.setTimeout(90_000)
  await signIn(page)
  await page.getByTestId('add-model').click()
  await page.getByTestId('import-3mf').click()
  const dialog = page.getByTestId('product-dialog')
  await dialog.getByTestId('file').setInputFiles(fileURLToPath(new URL('./fixtures/slab-easel.3mf', import.meta.url)))
  await expect(dialog.getByTestId('upload-info')).toContainText('sliced')
  await dialog.getByTestId('sku').fill(SKU)
  await dialog.getByTestId('name').fill(`Print test ${SKU}`)
  await dialog.getByTestId('price').fill('10')
  await dialog.getByTestId('save-product').click()

  const status = page.getByTestId(`print-status-${SKU}`)
  await expect(status).toContainText(/Prints now on|Waits for/, { timeout: 20_000 })   // a simulated printer fits
  await expect(page.getByTestId(`print-${SKU}`)).toBeEnabled()
  // the Print dialog (M4): one piece, the product's colour, the farm chooses; it says the plan, then prints
  await page.getByTestId(`print-${SKU}`).click()
  const pd = page.getByTestId('print-dialog')
  await expect(pd.getByTestId('pd-summary')).toContainText('one print · about')
  await expect(pd.getByTestId('pd-spares')).toHaveText('no spare pieces')
  // a count without its file: the Bambu Studio steps, with the name to export it as
  await pd.getByTestId('pd-per-other').check()
  await pd.getByTestId('pd-per-other-n').fill('4')
  await expect(pd.getByTestId('pd-studio-steps')).toContainText(`named ${SKU}.gcode.3mf`)
  if (SHOTS) await pd.screenshot({ path: `${SHOTS}/m4-print-dialog-steps-en.png` })
  // the same steps with pictures, over the Print dialog; Escape closes only the guide
  await pd.getByTestId('pd-guide-copies').click()
  const guide = page.getByTestId('studio-guide-dialog')
  await expect(guide.getByTestId('guide-count')).toHaveText('Step 1 of 7')
  for (let i = 0; i < 3; i++) await guide.getByTestId('guide-next').click()
  await expect(guide.getByTestId('guide-title')).toHaveText('Put 4 pieces on the plate')
  await expect(guide.getByTestId('guide-text')).toContainText('type 3 and press OK')
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/guide-print-dialog-copies-en.png` })
  for (let i = 0; i < 2; i++) await guide.getByTestId('guide-next').click()
  await expect(guide.getByTestId('guide-export')).toContainText(`${SKU}.gcode.3mf`)
  await page.keyboard.press('Escape')
  await expect(guide).toHaveCount(0)
  await expect(pd).toBeVisible()
  await pd.getByTestId('pd-per-auto').check()
  await expect(pd.getByTestId('pd-studio-steps')).toHaveCount(0)
  if (SHOTS) await pd.screenshot({ path: `${SHOTS}/m4-print-dialog-en.png` })
  await pd.getByTestId('pd-print').click()
  await expect(pd).toHaveCount(0)
  await expect(page.getByText(new RegExp(`${SKU}: (sent to print|on the waiting list)`)).first()).toBeVisible({ timeout: 15_000 })
  await expect(status).toContainText(/Waiting:|Sending to|Printing on/, { timeout: 30_000 })
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/print-now.png`, fullPage: true })

  // the job really exists: the products API says where it is
  const r = await page.request.get('/api/v1/catalog/products')
  const p = ((await r.json()) as { products: { sku: string; print_job: { order_id: string } | null }[] }).products.find((x) => x.sku === SKU)
  expect(p?.print_job?.order_id).toMatch(/^stk-/)
  const csrf = (await page.context().cookies()).find((c) => c.name === 'pf_csrf')?.value ?? ''
  await page.request.post('/api/v1/commands/orders.cancel', { headers: { 'X-CSRF-Token': csrf },
    data: { order_id: p!.print_job!.order_id, reason: 'e2e cleanup' } })

  // M5: two colours. No simulated printer has a filament box (AMS), so the dialog offers no mixing: each colour prints
  // apart, on the printer that has it loaded. The plan with colours compares (no mix plate: separate).
  await page.getByTestId(`print-${SKU}`).click()
  const two = page.getByTestId('print-dialog')
  await two.getByTestId('pd-add-colour').click()
  await expect(two.getByTestId('pd-colour-row-1')).toBeVisible()
  await expect(two.getByTestId('pd-mix-off')).toContainText('load them all in a printer’s filament box')
  await expect(two.getByTestId('pd-mix')).toHaveCount(0)
  await expect(two.getByTestId('pd-ready')).toHaveText('Each colour goes to a printer with it loaded.')
  await expect(two.getByTestId('pd-summary')).toContainText('2 prints')
  await expect(two.getByTestId('pd-print')).toHaveText('Add 2 to the waiting list')
  if (SHOTS) await two.screenshot({ path: `${SHOTS}/m5-colours-en.png` })
  const colours = await (await page.request.get(`/api/v1/catalog/products/${SKU}/plan?colors=black:1,white:1`)).json()
  expect([colours.mix.choice, colours.mix.mixed, colours.mix.separate.prints]).toEqual(['separate', null, 2])
  await page.request.patch('/api/v1/auth/prefs', { headers: { 'X-CSRF-Token': csrf }, data: { lang: 'he' } })
  await page.evaluate(() => localStorage.setItem('pf-lang', 'he'))
  await page.reload()
  await page.getByTestId(`print-${SKU}`).click()
  await page.getByTestId('print-dialog').getByTestId('pd-add-colour').click()
  await expect(page.getByTestId('pd-mix-off')).toContainText('קופסת הפילמנט')
  await expect(page.getByTestId('pd-summary')).toContainText('2 הדפסות')
  if (SHOTS) await page.getByTestId('print-dialog').screenshot({ path: `${SHOTS}/m5-colours-he.png` })
  await page.request.patch('/api/v1/auth/prefs', { headers: { 'X-CSRF-Token': csrf }, data: { lang: 'en' } })
  await page.evaluate(() => localStorage.setItem('pf-lang', 'en'))
})
