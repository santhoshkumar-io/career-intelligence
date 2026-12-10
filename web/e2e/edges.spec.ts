import { expect, test } from '@playwright/test'
import { ask, setLimits, show, trySamples } from './helpers'

test('wrong file: caught in the browser, and a job post in the resume box is turned away', async ({
  page,
  request,
}) => {
  await setLimits(request)
  await page.goto('/')
  const [resumeInput, jobsInput] = [
    page.locator('input[type=file]').nth(0),
    page.locator('input[type=file]').nth(1),
  ]
  await jobsInput.setInputFiles({
    name: 'notes.docx',
    mimeType: 'application/msword',
    buffer: Buffer.from('x'),
  })
  await expect(page.getByText('notes.docx: only PDF or .txt files')).toBeVisible()
  await expect(page.getByRole('button', { name: /Analyse/ })).toBeDisabled()
  await page.getByRole('button', { name: 'Remove notes.docx' }).click()

  await resumeInput.setInputFiles('../samples/job_1_backend.txt')
  await page.getByRole('button', { name: /Analyse/ }).click()
  await expect(
    page.getByText('job_1_backend.txt looks like a job post, not a resume, so it was removed.', {
      exact: false,
    }),
  ).toBeVisible()
  await expect(
    page.getByText('Add your resume and a job post to see how well you fit.'),
  ).toBeVisible()
})

test('removed job: a toast, and the chat keeps its answers with a note', async ({
  page,
  request,
}) => {
  await setLimits(request)
  await page.goto('/')
  await trySamples(page)
  await ask(page, 'Do I know Python?')
  await expect(page.getByText('From your resume', { exact: true })).toBeVisible()

  await show(page, 'Your fit')
  await page.getByRole('button', { name: 'Remove job_3_frontend.txt' }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: 'Remove' }).click()
  await expect(
    page.getByRole('status', { name: 'Notifications' }).getByText(/was removed\.$/),
  ).toBeVisible()
  await expect(page.getByLabel(/^Fit score/)).toHaveCount(2)

  await show(page, 'Chat')
  const thread = page.getByRole('region', { name: 'Chat messages' })
  await expect(thread.getByText(/was removed\.$/)).toBeVisible()
  await expect(thread.getByText('Do I know Python?')).toBeVisible()
})

test('rate limit: the message, a countdown, and the question kept in the box', async ({
  page,
  request,
}) => {
  await setLimits(request, { questions: 1 })
  await page.goto('/')
  await trySamples(page)
  await ask(page, 'Do I know Python?')
  await expect(page.getByText('From your resume', { exact: true })).toBeVisible()

  await ask(page, 'Do I know SQL?')
  await expect(page.getByText(/questions this hour\. Try again in/)).toBeVisible()
  await expect(page.getByText(/You can ask again in \d+:\d\d/)).toBeVisible()
  await expect(page.getByRole('textbox', { name: 'Your question' })).toHaveValue('Do I know SQL?')
  await setLimits(request)
})
