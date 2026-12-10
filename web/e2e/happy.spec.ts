import { expect, test } from '@playwright/test'
import { ask, expectNoSeriousA11yIssues, setLimits, show, trySamples } from './helpers'

test('happy path: sample files, three cards, the proof, then a streamed answer', async ({
  page,
  request,
}) => {
  await setLimits(request)
  await page.goto('/')
  await expect(
    page.getByRole('heading', { name: 'See how your resume fits each job' }),
  ).toBeVisible()
  await expectNoSeriousA11yIssues(page, 'empty')

  await trySamples(page)
  await expectNoSeriousA11yIssues(page, 'filled')

  // Open a card's proof.
  await page.getByText('Skill by skill, with proof from your resume').first().click()
  await expect(page.locator('details[open] q').first()).toBeVisible()

  // "Ask about this job" picks it and moves to the question box (switching tab on a phone).
  await page.getByRole('button', { name: 'Ask about this job' }).first().click()
  const box = page.getByRole('textbox', { name: 'Your question' })
  await expect(box).toBeFocused()
  await expect(page.getByRole('combobox', { name: 'Which job?' })).not.toHaveValue('')

  await ask(page, 'Do I know Python?')
  await expect(page.getByText('From your resume', { exact: true })).toBeVisible()
  await expect(page.getByText(/proof line\(s\) removed/)).toBeVisible()
  await expect(box).toBeEnabled()
  await expectNoSeriousA11yIssues(page, 'chatting')

  await show(page, 'Your fit')
  await expect(page.getByLabel(/^Fit score/)).toHaveCount(3)
})
