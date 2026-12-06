// The jargon guard (M7 of the simplicity redesign): every screen in Simple mode (everyone's default), in English, is
// read as a person sees it, and a technical word fails the test with where it appeared. Expert mode keeps them.
import { expect, type Page, test } from '@playwright/test'

const PASSWORD = process.env.PRINTFARM_PASSWORD ?? ''
const USER = process.env.PRINTFARM_USER ?? 'admin'

test.skip(!PASSWORD, 'set PRINTFARM_PASSWORD to the admin password of the running stack')
test.describe.configure({ mode: 'serial' })

/** Words a person who prints things should never need. Matched as whole words, any case. */
const JARGON = ['MQTT', 'FTPS', 'telemetry', 'NATS', 'JetStream', 'DLQ', 'dead letters?', 'agents?', 'saga', 'payloads?',
  'webhooks?', 'firmware', 'protocols?', 'Moonraker', 'G-code']
const PATTERN = new RegExp(`(?<![\\w-])(${JARGON.join('|')})(?![\\w-])`, 'gi')

/** Every screen of the sidebar and its More list (the Guide is the reference manual, and keeps its terms). */
const SCREENS = ['/today', '/fleet', '/fleet/add', '/catalog', '/orders', '/filament', '/filament?tab=shelf', '/filament?tab=items',
  '/settings', '/finance', '/store', '/social', '/pricing', '/niches', '/scorecard', '/schedule', '/live', '/system',
  '/integrations', '/users']

async function signIn(page: Page) {
  await page.goto('/today')
  await page.locator('#user').fill(USER)
  await page.locator('#pass').fill(PASSWORD)
  await page.locator('button[type=submit]').click()
  await expect(page.getByTestId('user-menu')).toBeVisible()
}

/** The words a person reads: the visible text, plus the tooltips and labels of what they can point at. */
const readable = (page: Page) =>
  page.evaluate(() => {
    const parts = [document.body.innerText]
    for (const el of document.querySelectorAll<HTMLElement>('[title], [aria-label], [placeholder]'))
      if (el.offsetParent !== null) parts.push(el.title, el.getAttribute('aria-label') ?? '', el.getAttribute('placeholder') ?? '')
    return parts.join('\n')
  })

test('Simple mode speaks plainly on every screen', async ({ page }) => {
  test.setTimeout(300_000)
  await signIn(page)
  for (const path of SCREENS) {
    await page.goto(path)
    await expect(page.locator('h1').first()).toBeVisible({ timeout: 20_000 })
    await page.waitForTimeout(1500)                 // the lists load (the live feed never goes quiet: no "network idle")
    const text = await readable(page)
    const found = [...text.matchAll(PATTERN)].map((m) => {
      const at = m.index ?? 0
      return `"${m[0]}" in "…${text.slice(Math.max(0, at - 50), at + 50).replace(/\s+/g, ' ')}…"`
    })
    expect.soft([...new Set(found)], path).toEqual([])
  }
})
