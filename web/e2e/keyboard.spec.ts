import { expect, test, type Locator, type Page } from '@playwright/test'
import { setLimits } from './helpers'

// A whole session with the keyboard only: no click, no fill. Each step is in docs/notes/v19.md.
test.skip(({ viewport }) => (viewport?.width ?? 0) < 1024, 'one keyboard run, on the wide layout')

/** Press Tab (or Shift+Tab) until the control has focus, like a keyboard user would. */
async function tabTo(page: Page, target: Locator, { back = false, max = 80 } = {}) {
  for (let i = 0; i < max; i++) {
    if (await target.evaluate((el) => el === document.activeElement)) return
    await page.keyboard.press(back ? 'Shift+Tab' : 'Tab')
  }
  throw new Error(`could not reach ${target.toString()} with ${back ? 'Shift+Tab' : 'Tab'}`)
}

test('keyboard only: samples, proof, ask, remove with Escape and confirm, start over', async ({
  page,
  request,
}) => {
  await setLimits(request)
  await page.goto('/')

  // 1. The first Tab shows the skip link; Enter jumps to the main content.
  await page.keyboard.press('Tab')
  const skip = page.getByRole('link', { name: 'Skip to the main content' })
  await expect(skip).toBeFocused()
  await expect(skip).toBeVisible()
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/#main$/)

  // 2. Tab to "Try with sample files", Enter: three cards.
  await tabTo(page, page.getByRole('button', { name: 'Try with sample files' }))
  await page.keyboard.press('Enter')
  await expect(page.getByLabel(/^Fit score/)).toHaveCount(3, { timeout: 30_000 })

  // 3. Tab to the first card's proof list, Enter opens it.
  const proof = page.locator('summary', { hasText: 'Skill by skill' }).first()
  await tabTo(page, proof)
  await page.keyboard.press('Enter')
  await expect(page.locator('details[open] q').first()).toBeVisible()

  // 4. "Ask about this job": Enter moves focus to the question box with that job picked.
  await tabTo(page, page.getByRole('button', { name: 'Ask about this job' }).first())
  await page.keyboard.press('Enter')
  const box = page.getByRole('textbox', { name: 'Your question' })
  await expect(box).toBeFocused()

  // 5. Type, Shift+Enter adds a line, Enter sends; the answer streams in and focus stays usable.
  await page.keyboard.type('Do I know Python?')
  await page.keyboard.press('Shift+Enter')
  await expect(box).toHaveValue('Do I know Python?\n')
  await page.keyboard.press('Backspace')
  await page.keyboard.press('Enter')
  await expect(page.getByText('From your resume', { exact: true })).toBeVisible()
  await expect(box).toBeEnabled()

  // 6. Back to a card's Remove (Shift+Tab), Enter opens the confirm; Escape closes it and focus returns.
  const remove = page.getByRole('button', { name: 'Remove job_3_frontend.txt' })
  await tabTo(page, remove, { back: true, max: 120 })
  await page.keyboard.press('Enter')
  const dialog = page.getByRole('alertdialog')
  await expect(dialog).toBeVisible()
  await expect(dialog.locator(':focus')).toHaveCount(1) // focus moved into the dialog
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(remove).toBeFocused()

  // 7. Open it again, Tab inside the dialog (focus is trapped) to Remove, Enter.
  await page.keyboard.press('Enter')
  await tabTo(page, dialog.getByRole('button', { name: 'Remove' }), { max: 6 })
  await page.keyboard.press('Enter')
  await expect(
    page.getByRole('status', { name: 'Notifications' }).getByText(/was removed\.$/),
  ).toBeVisible()
  await expect(page.getByLabel(/^Fit score/)).toHaveCount(2)

  // 8. Start over from the header: Shift+Tab back to it, confirm with the keyboard.
  await tabTo(page, page.getByRole('button', { name: 'Start over' }), { back: true, max: 150 })
  await page.keyboard.press('Enter')
  await tabTo(page, dialog.getByRole('button', { name: 'Start over' }), { max: 6 })
  await page.keyboard.press('Enter')
  await expect(page.getByText('Everything was cleared. You can start again.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Try with sample files' })).toBeVisible()
})
