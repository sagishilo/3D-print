// End-to-end (M2 of the simplicity redesign): the six-place sidebar with More, Home (a card per printer, the summary
// sentence, Needs you, quick actions) and Settings (shortcuts, each printer's mode, filament per printer, the Bambu
// Studio folder, language and display), in English and in Hebrew, at desktop and phone width. Screenshots for review.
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

test('the sidebar has six main places and More; Home says how the farm is doing', async ({ page }) => {
  await signIn(page)
  const nav = page.getByRole('navigation', { name: 'Main' })
  await expect(nav.locator('.item.main')).toHaveText(['Home', 'Printers', 'Products', 'Orders', /^Filament\d*$/, 'Settings'])   // a number: open alerts
  await expect(page.getByTestId('nav-more-list')).toBeHidden()
  await page.getByTestId('nav-more').click()
  await expect(page.getByTestId('nav-more-list')).toBeVisible()
  await expect(page.getByTestId('nav-finance')).toHaveText('Money')
  await page.getByTestId('nav-more').click()                         // closed again for the screenshots

  await expect(page.getByRole('heading', { name: 'Home', exact: true })).toBeVisible()
  await expect(page.getByTestId('home-summary')).toContainText(/printing|ready|not connected/)
  for (const id of ['bambu-01', 'bambu-02', 'voron-01']) await expect(page.getByTestId(`home-printer-${id}`)).toBeVisible()
  await expect(page.getByTestId('home-printer-bambu-01').getByTestId('home-act-bambu-01')).toBeVisible()
  await expect(page.getByTestId('home-quick')).toContainText('Add a model')
  await expect(page.getByTestId('kpi-printers')).toHaveCount(0)        // the KPI strip is Expert mode's
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/m2-home-en.png`, fullPage: true })

  await page.getByTestId('quick-settings').click()
  await expect(page).toHaveURL(/\/settings$/)
})

test('Settings: shortcuts, each printer\'s mode, filament per printer, the Bambu Studio folder, display', async ({ page }) => {
  await signIn(page, '/settings')
  await expect(page.getByRole('heading', { name: 'Settings', exact: true })).toBeVisible()
  await expect(page.getByTestId('settings-tiles').locator('.tile')).toHaveCount(4)
  await expect(page.getByTestId('settings-printer-bambu-01')).toContainText('Farm (LAN)')
  await expect(page.getByTestId('filament-bambu-01')).toBeVisible()
  await expect(page.getByTestId('studio-folder')).toHaveText('C:\\dev\\3D_Printer\\imports\\sliced')
  await expect(page.getByTestId('settings-display')).toContainText('Simple or Expert')
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/m2-settings-en.png`, fullPage: true })

  // a printer link from Home (What to check, How to reconnect) opens on that printer
  await page.goto('/settings?printer=bambu-02#printers')
  await expect(page.getByTestId('settings-printer-bambu-02')).toHaveClass(/focus/)
  await expect(page.getByTestId('settings-printer-bambu-02')).toBeInViewport()

  await page.getByTestId('tile-folder').click()
  await expect(page.locator('#folder')).toBeInViewport()
})

test('in Hebrew, right to left', async ({ page }) => {
  await signIn(page)
  await setLang(page, 'he')
  await page.goto('/today')
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl')
  await expect(page.getByRole('heading', { name: 'בית', exact: true })).toBeVisible()
  const nav = page.locator('[data-tour="sidebar"]')
  await expect(nav.locator('.item.main')).toHaveText(['בית', 'מדפסות', 'מוצרים', 'הזמנות', /^פילמנט\d*$/, 'הגדרות'])
  await expect(page.getByTestId('home-quick')).toContainText('הוספת מודל')
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/m2-home-he.png`, fullPage: true })
  await page.goto('/settings')
  await expect(page.getByRole('heading', { name: 'הגדרות', exact: true })).toBeVisible()
  await expect(page.getByTestId('tile-folder')).toContainText('התיקייה של Bambu Studio')
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/m2-settings-he.png`, fullPage: true })
})

test.describe('on a phone', () => {
  test.use({ viewport: { width: 390, height: 844 } })

  test('Home and Settings fit the screen, in English and in Hebrew', async ({ page }) => {
    await signIn(page)
    for (const lang of ['en', 'he'] as const) {
      await setLang(page, lang)
      for (const path of ['/today', '/settings']) {
        await page.goto(path)
        await expect(page.locator('h1')).toBeVisible()
        await page.waitForTimeout(500)
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
        expect(overflow, `${lang} ${path}`).toBeLessThanOrEqual(0)
        if (SHOTS) await page.screenshot({ path: `${SHOTS}/m2-phone-${lang}${path.replace('/', '-')}.png`, fullPage: true })
      }
    }
    await setLang(page, 'en')
  })
})
