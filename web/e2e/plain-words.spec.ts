// End-to-end (M6 of the simplicity redesign): Printers, Filament and Orders in plain words, in Simple mode (everyone's
// default). Each printer tile says what it is doing with one big button; the details have Printer checks and Care, and
// Technical only in Expert. Filament starts with what is on each printer. Orders have five plain stages and one button
// per card. English and Hebrew, desktop and phone. Screenshots for review.
import { expect, type Page, test } from '@playwright/test'

const PASSWORD = process.env.PRINTFARM_PASSWORD ?? ''
const USER = process.env.PRINTFARM_USER ?? 'admin'
const SHOTS = process.env.PW_SCREENSHOTS ?? ''

test.skip(!PASSWORD, 'set PRINTFARM_PASSWORD to the admin password of the running stack')
test.describe.configure({ mode: 'serial' })

async function signIn(page: Page, path = '/') {
  await page.goto(path)
  await page.locator('#user').fill(USER)
  await page.locator('#pass').fill(PASSWORD)
  await page.locator('button[type=submit]').click()
  await expect(page.getByTestId('user-menu')).toBeVisible()
}

const csrf = async (page: Page) => (await page.context().cookies()).find((c) => c.name === 'pf_csrf')?.value ?? ''
async function setLang(page: Page, lang: 'en' | 'he') {
  const r = await page.request.patch('/api/v1/auth/prefs', { headers: { 'X-CSRF-Token': await csrf(page) }, data: { lang } })
  expect(r.ok()).toBe(true)
  await page.evaluate((l) => localStorage.setItem('pf-lang', l), lang)
}

test.afterAll(async ({ browser }) => {
  const page = await browser.newPage({ ignoreHTTPSErrors: true })
  await signIn(page)
  await setLang(page, 'en')
  await page.close()
})

const SENTENCE = /^(Printing · \d+%.*|Warming up.*|Paused · \d+%|Done: take the print off the bed|Ready|The last print failed|Not connected|In Bambu App mode|Running a printer check)$/

test('each printer says what it is doing, with one big button; the details speak plainly', async ({ page }) => {
  await signIn(page, '/fleet')
  await expect(page.getByRole('heading', { name: 'Printers', exact: true })).toBeVisible()
  await expect(page.locator('.page-head p')).toContainText('what each one is doing')
  for (const id of ['bambu-01', 'bambu-02', 'voron-01']) await expect(page.getByTestId(`tile-state-${id}`)).toHaveText(SENTENCE)
  // the big button fits the moment: Pause while printing, Bed cleared when done, Print something when ready
  await expect(page.locator('[data-tour="printer-tile"] .actions .big').first()).toBeVisible()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/m6-printers-en.png`, fullPage: true })

  await page.getByRole('button', { name: 'Details of bambu-02' }).click()
  const drawer = page.getByTestId('printer-drawer')
  await expect(drawer.getByRole('tab')).toHaveText(['Overview', 'Printer checks', 'Care', 'History'])   // no Technical
  await drawer.getByRole('tab', { name: 'Printer checks' }).click()
  await expect(drawer.getByTestId('routine-home')).toBeVisible()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/m6-printer-checks-en.png` })
})

test('Filament starts with what is on each printer, then your spools', async ({ page }) => {
  await signIn(page, '/filament')
  await expect(page.getByRole('heading', { name: 'Filament', exact: true })).toBeVisible()
  const onPrinters = page.getByTestId('on-printers')
  await expect(onPrinters.getByRole('heading', { name: 'What’s on each printer' })).toBeVisible()
  await expect(onPrinters.getByTestId('filament-bambu-01')).toBeVisible()
  await expect(onPrinters.getByTestId('put-spool-bambu-01')).toHaveText('Put a spool on this printer')
  const spools = page.locator('[data-tour="spools"]')
  await expect(spools.getByRole('heading', { name: 'Your spools' })).toBeVisible()
  expect((await onPrinters.boundingBox())!.y).toBeLessThan((await spools.boundingBox())!.y)
  await expect(page.getByTestId('register-spool')).toHaveText('Add a spool')
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/m6-filament-en.png`, fullPage: true })
})

test('Orders: five plain stages, and the button on a card is its next step', async ({ page }) => {
  const customer = `Plain ${Date.now()}`
  await signIn(page, '/orders')
  await expect(page.getByRole('heading', { name: 'Orders', exact: true })).toBeVisible()
  await expect(page.locator('[data-tour="order-board"] h3')).toHaveText(['New', 'Being made', 'Quality check', 'Ready to ship', 'Shipped'])

  await page.getByTestId('new-order-button').click()
  const dialog = page.getByTestId('new-order')
  await dialog.getByTestId('customer-name').fill(customer)
  await dialog.getByTestId('line-1').locator('input').first().fill('Noa')
  await dialog.getByRole('button', { name: 'Create order' }).click()

  // the switches are off by default: the order waits under New, with "Start making it"
  const card = page.getByTestId('column-new').locator('article', { hasText: customer })
  await expect(card).toBeVisible()
  const next = card.getByRole('button', { name: 'Start making it' })
  await expect(next).toBeVisible()
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/m6-orders-en.png`, fullPage: true })
  await next.click()
  await expect(page.getByTestId('order-drawer')).toHaveCount(0)                  // the button is not "open the order"
  await expect(page.getByTestId('column-making').locator('article', { hasText: customer })).toBeVisible({ timeout: 30_000 })
})

test('in Hebrew, and on a phone', async ({ page }) => {
  await signIn(page, '/fleet')
  await setLang(page, 'he')
  await page.reload()
  await expect(page.getByRole('heading', { name: 'מדפסות', exact: true })).toBeVisible()
  await expect(page.getByTestId('tile-state-voron-01')).not.toHaveText(SENTENCE)    // in Hebrew, not English
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/m6-printers-he.png`, fullPage: true })
  await page.goto('/filament')
  await expect(page.getByRole('heading', { name: 'פילמנט', exact: true })).toBeVisible()
  await expect(page.getByTestId('on-printers')).toContainText('מה יש על כל מדפסת')
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/m6-filament-he.png`, fullPage: true })
  await page.goto('/orders')
  await expect(page.locator('[data-tour="order-board"] h3')).toHaveText(['חדשה', 'בהכנה', 'בדיקת איכות', 'מוכנה למשלוח', 'נשלחה'])
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/m6-orders-he.png`, fullPage: true })

  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/fleet')
  await expect(page.getByTestId('tile-state-bambu-01')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(392)
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/m6-printers-he-phone.png`, fullPage: true })
})
