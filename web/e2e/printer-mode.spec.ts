// End-to-end: Farm (LAN) / Bambu App (Cloud) on the running (simulated) stack. A simulated Bambu printer goes to
// Bambu App mode (its tile says so, the farm stops connecting), then back to Farm: the card checks the connection
// until the printer reports online again. It is left in Farm mode however the test ends.
import { expect, type Page, test } from '@playwright/test'

const PASSWORD = process.env.PRINTFARM_PASSWORD ?? ''
const USER = process.env.PRINTFARM_USER ?? 'admin'
const SHOTS = process.env.PW_SCREENSHOTS ?? ''
const PRINTER = 'bambu-02'

test.skip(!PASSWORD, 'set PRINTFARM_PASSWORD to the admin password of the running stack')

async function signIn(page: Page) {
  await page.goto('/fleet')
  await page.locator('#user').fill(USER)
  await page.locator('#pass').fill(PASSWORD)
  await page.locator('button[type=submit]').click()
  await expect(page.getByTestId('user-menu')).toBeVisible()
}

async function setMode(page: Page, mode: 'farm' | 'cloud') {
  const csrf = (await page.context().cookies()).find((c) => c.name === 'pf_csrf')?.value ?? ''
  await page.request.post('/api/v1/commands/printers.mode', { headers: { 'X-CSRF-Token': csrf }, data: { printer_id: PRINTER, mode } })
}

test('a Bambu printer goes to Bambu App mode and back to Farm, with a connection check', async ({ page }) => {
  test.setTimeout(120_000)
  await signIn(page)
  try {
    const tile = page.getByTestId(`printer-${PRINTER}`)
    await expect(tile.getByTestId('mode-badge')).toHaveText('Farm (LAN)')
    await page.getByRole('button', { name: `Details of ${PRINTER}` }).click()
    const card = page.getByTestId('printer-mode')

    await card.getByTestId('mode-to-cloud').click()
    await expect(card.getByTestId('mode-steps')).toContainText('LAN Only Mode > OFF')
    await card.getByTestId('mode-tick').check()
    await card.getByTestId('mode-confirm').click()
    await expect(card.getByTestId('mode-badge')).toHaveText('Bambu App (Cloud)', { timeout: 15_000 })
    await expect(tile).toContainText('In Bambu App mode')
    const r = await page.request.get('/api/v1/printers')
    const p = ((await r.json()) as { printers: { id: string; op_mode: string; online: boolean }[] }).printers.find((x) => x.id === PRINTER)
    expect(p?.op_mode).toBe('cloud')
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/printer-mode-cloud.png`, fullPage: true })

    await card.getByTestId('mode-to-farm').click()
    await expect(card.getByTestId('mode-steps')).toContainText('Address & access code')
    await card.getByTestId('mode-tick').check()
    await card.getByTestId('mode-confirm').click()
    await expect(card.getByTestId('mode-badge')).toHaveText('Farm (LAN)', { timeout: 15_000 })
    await expect(card.getByTestId('mode-check')).toHaveText('Connected: scheduling resumes.', { timeout: 45_000 })
    await expect(tile.getByTestId('mode-badge')).toHaveText('Farm (LAN)')
  } finally {
    await setMode(page, 'farm')
  }
})
