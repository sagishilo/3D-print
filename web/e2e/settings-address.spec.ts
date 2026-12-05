// End-to-end (M3 of the simplicity redesign): Settings › Printers › Address & access code on a simulated printer. A
// wrong access code is checked and not saved (the simulator lets any MQTT login in, so its FTPS login is where a wrong
// code shows); the right one passes every step and is saved, encrypted. The code never shows up in the audit log, in
// a command's answer, or in the page after sending. Screenshots in English and Hebrew.
//
// The printer is put in Bambu App (Cloud) mode first, so the scheduler sends it no plate while it is checked (a
// printing printer is not checked: its connection stops for the check), and back in Farm mode at the end.
import { expect, type Page, test } from '@playwright/test'

const PASSWORD = process.env.PRINTFARM_PASSWORD ?? ''
const USER = process.env.PRINTFARM_USER ?? 'admin'
const SHOTS = process.env.PW_SCREENSHOTS ?? ''
const PRINTER = 'bambu-02'
const SIM_CODE = '12345678'          // the simulated printers' access code (docker-compose.yml SIM_ACCESS_CODE)
const CHECK_MS = 75_000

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
async function setMode(page: Page, mode: 'farm' | 'cloud') {
  const r = await page.request.post('/api/v1/commands/printers.mode', { headers: { 'X-CSRF-Token': await csrf(page) },
    data: { printer_id: PRINTER, mode } })
  expect(r.ok()).toBe(true)
}
async function setLang(page: Page, lang: 'en' | 'he') {
  const r = await page.request.patch('/api/v1/auth/prefs', { headers: { 'X-CSRF-Token': await csrf(page) }, data: { lang } })
  expect(r.ok()).toBe(true)
  await page.evaluate((l) => localStorage.setItem('pf-lang', l), lang)
}

async function checkWith(page: Page, code: string) {
  const card = page.getByTestId(`link-${PRINTER}`)
  const change = card.getByTestId(`link-change-${PRINTER}`)
  if (await change.isVisible()) await change.click()          // after a failed check the form stays open to try again
  await expect(card.getByTestId(`link-input-host-${PRINTER}`)).toHaveValue('mosquitto')
  const field = card.getByTestId(`link-input-code-${PRINTER}`)
  await expect(field).toHaveAttribute('type', 'password')
  await field.fill(code)
  const sent = page.waitForResponse((r) => r.url().includes('/commands/printers.link.update'))
  await card.getByTestId(`link-send-${PRINTER}`).click()
  const answer = await sent
  expect(answer.status()).toBe(202)
  expect(await answer.text()).not.toContain(code)
  await expect(field).toHaveValue('')                             // not kept in the page
  await expect(card.getByTestId(`link-check-${PRINTER}`)).toHaveAttribute('data-status', /saved|failed/, { timeout: CHECK_MS })
  return card
}

test.afterAll(async ({ browser }) => {
  const page = await browser.newPage({ ignoreHTTPSErrors: true })
  await signIn(page)
  await setLang(page, 'en')
  await setMode(page, 'farm')
  await page.close()
})

test('a wrong access code is checked and not saved; the right one is saved, encrypted', async ({ page }) => {
  test.setTimeout(4 * CHECK_MS)
  await signIn(page)
  await setMode(page, 'cloud')
  await page.goto(`/settings?printer=${PRINTER}#printers`)
  const card = page.getByTestId(`link-${PRINTER}`)
  await expect(card.getByTestId(`link-host-${PRINTER}`)).toHaveText('mosquitto')
  await expect(card.getByTestId(`link-code-${PRINTER}`)).toHaveText('From the setup file')

  await checkWith(page, 'wrong123')
  await expect(card.getByTestId(`link-check-${PRINTER}`)).toHaveAttribute('data-status', 'failed')
  await expect(card.getByTestId('link-step-network')).toHaveClass(/ok/)
  await expect(card.getByTestId('link-step-files')).toHaveClass(/fail/)
  await expect(card).toContainText('the printer refused files with this access code')
  await expect(card.getByTestId(`link-result-${PRINTER}`)).toHaveText('Not saved: the farm keeps the details it had.')
  await expect(card.getByTestId(`link-code-${PRINTER}`)).toHaveText('From the setup file')
  if (SHOTS) await card.screenshot({ path: `${SHOTS}/m3-address-wrong-en.png` })

  await checkWith(page, SIM_CODE)
  await expect(card.getByTestId(`link-check-${PRINTER}`)).toHaveAttribute('data-status', 'saved')
  for (const s of ['network', 'code', 'report', 'files']) await expect(card.getByTestId(`link-step-${s}`)).toHaveClass(/ok/)
  await expect(card.getByTestId(`link-result-${PRINTER}`)).toHaveText('Saved: the farm connects with the new details.')
  await expect(card.getByTestId(`link-code-${PRINTER}`)).toHaveText('Saved here, encrypted')
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/m3-settings-address-en.png`, fullPage: true })

  // the audit log says a code was changed; it holds neither the code nor its sealed form
  const audit = await (await page.request.get('/api/v1/system/audit?action=cmd.telemetry.update_link&limit=10')).json()
  const rows = (audit.entries as { subject: string; payload: Record<string, unknown> }[])
    .filter((e) => e.subject === 'cmd.telemetry.update_link')
  expect(rows.length).toBeGreaterThanOrEqual(2)
  for (const r of rows) {
    expect(r.payload.code_sealed).toBe('(a new access code)')
    expect(JSON.stringify(r)).not.toContain(SIM_CODE)
    expect(JSON.stringify(r)).not.toContain('wrong123')
    expect(JSON.stringify(r)).not.toContain('pf1.')
  }
  const link = await (await page.request.get(`/api/v1/printers/${PRINTER}/link`)).json()
  expect(JSON.stringify(link)).not.toContain(SIM_CODE)
  expect(link.code_saved).toBe(true)
})

test('in Hebrew, right to left', async ({ page }) => {
  await signIn(page)
  await setLang(page, 'he')
  await page.goto(`/settings?printer=${PRINTER}#printers`)
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl')
  const card = page.getByTestId(`link-${PRINTER}`)
  await expect(card).toContainText('כתובת וקוד גישה')
  await expect(card.getByTestId(`link-code-${PRINTER}`)).toHaveText('נשמר כאן, מוצפן')
  await expect(card.getByTestId(`link-result-${PRINTER}`)).toHaveText('נשמר: החווה מתחברת עם הפרטים החדשים.')
  if (SHOTS) await card.screenshot({ path: `${SHOTS}/m3-address-he.png` })
})
