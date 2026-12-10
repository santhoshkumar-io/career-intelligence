import AxeBuilder from '@axe-core/playwright'
import { expect, type APIRequestContext, type Page } from '@playwright/test'

/** Set the hourly limits on the test API and clear what earlier runs used. */
export async function setLimits(
  request: APIRequestContext,
  limits: { uploads?: number; questions?: number } = {},
) {
  const res = await request.post('/api/v1/e2e/limits', {
    data: { uploads: limits.uploads ?? 30, questions: limits.questions ?? 100 },
  })
  expect(res.ok()).toBe(true)
}

/** axe on the whole page: no serious or critical issue (WCAG 2.1 A and AA). */
export async function expectNoSeriousA11yIssues(page: Page, screen: string) {
  const result = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze()
  const bad = result.violations
    .filter((v) => v.impact === 'serious' || v.impact === 'critical')
    .map((v) => `${v.id} (${v.impact}): ${v.help} — ${v.nodes.length} node(s)`)
  const all = result.violations.map((v) => `${v.id}:${v.impact ?? '?'}`).join(', ') || 'none'
  console.log(`axe ${screen} @ ${page.viewportSize()?.width ?? '?'}px: ${all}`)
  expect(bad, `axe on the ${screen} screen`).toEqual([])
  return result.violations.length
}

/** On a phone the two halves are tabs; on a wide screen both show. */
export async function show(page: Page, tab: 'Your fit' | 'Chat') {
  const tabs = page.getByRole('tablist', { name: 'Sections' })
  if (await tabs.isVisible()) await tabs.getByRole('tab', { name: new RegExp(`^${tab}`) }).click()
}

export async function trySamples(page: Page) {
  await page.getByRole('button', { name: 'Try with sample files' }).click()
  await expect(page.getByLabel(/^Fit score/)).toHaveCount(3, { timeout: 30_000 })
  await expect(page.getByText('Reading and matching your files…')).toBeHidden()
}

export async function ask(page: Page, question: string) {
  await show(page, 'Chat')
  const box = page.getByRole('textbox', { name: 'Your question' })
  await box.fill(question)
  await box.press('Enter')
}
