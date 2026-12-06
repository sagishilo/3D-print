// End-to-end: preparing a print in Bambu Studio, with pictures (after the M8 no-go). Settings › Bambu Studio folder
// has the guide: pick a case, go step by step, each picture outlines where to click; the colours case asks for one
// piece at a time and says why. English and Hebrew, desktop and phone. Screenshots for review.
import { expect, type Page, test } from '@playwright/test'

const PASSWORD = process.env.PRINTFARM_PASSWORD ?? ''
const USER = process.env.PRINTFARM_USER ?? 'admin'
const SHOTS = process.env.PW_SCREENSHOTS ?? ''

test.skip(!PASSWORD, 'set PRINTFARM_PASSWORD to the admin password of the running stack')
test.describe.configure({ mode: 'serial' })

async function signIn(page: Page, path = '/settings') {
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

test('Settings: the Bambu Studio guide, step by step with a picture each', async ({ page }) => {
  await signIn(page)
  const guide = page.getByTestId('studio-guide')
  await guide.scrollIntoViewIfNeeded()
  await expect(guide.getByTestId('guide-count')).toHaveText('Step 1 of 6')
  await expect(guide.getByTestId('studio-scene')).toHaveAttribute('data-scene', 'import')
  await expect(guide.getByTestId('studio-scene')).toContainText('Import 3MF/STL/STEP/SVG/OBJ/AMF')
  if (SHOTS) await guide.screenshot({ path: `${SHOTS}/guide-1-open-en.png` })

  await guide.getByTestId('guide-kind-copies').click()
  await guide.getByTestId('guide-dot-4').click()
  await expect(guide.getByTestId('guide-title')).toHaveText('Put 4 pieces on the plate')
  await expect(guide.getByTestId('studio-scene')).toContainText('Fill bed with copies')
  if (SHOTS) await guide.screenshot({ path: `${SHOTS}/guide-2-copies-en.png` })

  await guide.getByTestId('guide-kind-mix').click()
  await guide.getByTestId('guide-dot-5').click()
  await expect(guide.getByTestId('guide-title')).toHaveText('Give each piece its colour')
  if (SHOTS) await guide.screenshot({ path: `${SHOTS}/guide-3-colours-en.png` })
  await guide.getByTestId('guide-next').click()
  await expect(guide.getByTestId('guide-title')).toHaveText('Print one piece at a time')
  await expect(guide.getByTestId('studio-scene')).toContainText('By object')
  await expect(guide.getByTestId('guide-tip-byObject')).toContainText('about 25 min and 8 g')
  if (SHOTS) await guide.screenshot({ path: `${SHOTS}/guide-4-one-at-a-time-en.png` })
  await guide.getByTestId('guide-dot-7').click()
  await expect(guide.getByTestId('studio-scene')).toContainText('Slice plate')
  if (SHOTS) await guide.screenshot({ path: `${SHOTS}/guide-5-slice-en.png` })
  await guide.getByTestId('guide-next').click()
  await expect(guide.getByTestId('guide-export')).toContainText('C:\\dev\\3D_Printer\\imports\\sliced')
  if (SHOTS) await guide.screenshot({ path: `${SHOTS}/guide-6-export-en.png` })
})

test('Products › Add a model › From Bambu Studio opens the same guide', async ({ page }) => {
  await signIn(page, '/catalog')
  await page.getByTestId('add-model').click()
  await page.getByTestId('open-studio').click()
  await page.getByTestId('studio-guide-open').click()
  const dialog = page.getByTestId('studio-guide-dialog')
  await expect(dialog.getByTestId('guide-kind-one')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(page.getByTestId('studio-dialog')).toBeVisible()
})

test('in Hebrew, and on a phone', async ({ page }) => {
  await signIn(page)
  await setLang(page, 'he')
  await page.reload()
  const guide = page.getByTestId('studio-guide')
  await guide.scrollIntoViewIfNeeded()
  await expect(guide.getByTestId('guide-count')).toHaveText('שלב 1 מתוך 6')
  await guide.getByTestId('guide-kind-mix').click()
  await guide.getByTestId('guide-dot-6').click()
  await expect(guide.getByTestId('guide-title')).toHaveText('מדפיסים חלק אחד בכל פעם')
  await expect(guide.getByTestId('studio-scene')).toContainText('Print sequence')     // Bambu Studio's English stays
  if (SHOTS) await guide.screenshot({ path: `${SHOTS}/guide-4-one-at-a-time-he.png` })

  await page.setViewportSize({ width: 390, height: 844 })
  await guide.scrollIntoViewIfNeeded()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(392)
  if (SHOTS) await guide.screenshot({ path: `${SHOTS}/guide-phone-he.png` })
})
