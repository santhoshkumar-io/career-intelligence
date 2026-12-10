import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import type { AppState } from '@/api/types'
import { emptyState, job, resume } from '@/test/fixtures'
import { renderApp } from '@/test/render'
import { server } from '@/test/server'
import { PendingQuestions } from './PendingQuestions'
import { ReplaceResumeDialog } from './ReplaceResumeDialog'
import { UnsureFileDialog } from './UnsureFileDialog'
import { useFileActions } from './useFileActions'

const unsureItem = {
  file: job('u1', 'Maybe a job', 'notes.txt'),
  box: 'jobs' as const,
  question: 'Is notes.txt a job post?',
  reason: 'It reads like meeting notes.',
}

describe('UnsureFileDialog', () => {
  it("asks the question with GPT's reason, and answers", async () => {
    const onAnswer = vi.fn()
    render(
      <UnsureFileDialog
        item={unsureItem}
        open
        onOpenChange={() => {}}
        onAnswer={onAnswer}
        pending={false}
      />,
    )
    const dialog = screen.getByRole('dialog', { name: 'Is notes.txt a job post?' })
    expect(dialog).toHaveTextContent("the word check and GPT don't agree")
    expect(dialog).toHaveTextContent('GPT says: It reads like meeting notes.')
    await userEvent.click(within(dialog).getByRole('button', { name: 'No, remove it' }))
    expect(onAnswer).toHaveBeenCalledWith(false)
    await userEvent.click(within(dialog).getByRole('button', { name: 'Yes' }))
    expect(onAnswer).toHaveBeenCalledWith(true)
  })

  it('shows nothing without a question (empty)', () => {
    render(
      <UnsureFileDialog item={null} open onOpenChange={() => {}} onAnswer={() => {}} pending />,
    )
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('locks the buttons while the answer is sent (loading)', () => {
    render(
      <UnsureFileDialog
        item={unsureItem}
        open
        onOpenChange={() => {}}
        onAnswer={() => {}}
        pending
      />,
    )
    expect(screen.getByRole('button', { name: 'Yes' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'No, remove it' })).toBeDisabled()
  })
})

describe('ReplaceResumeDialog', () => {
  it('names both files and answers', async () => {
    const onAnswer = vi.fn()
    render(
      <ReplaceResumeDialog
        open
        onOpenChange={() => {}}
        current="old.pdf"
        next="new.pdf"
        onAnswer={onAnswer}
        pending={false}
      />,
    )
    const dialog = screen.getByRole('dialog', { name: 'Replace your current resume?' })
    expect(dialog).toHaveTextContent('Currentold.pdf')
    expect(dialog).toHaveTextContent('Newnew.pdf')
    await userEvent.click(screen.getByRole('button', { name: 'Yes, replace' }))
    expect(onAnswer).toHaveBeenCalledWith(true)
    await userEvent.click(screen.getByRole('button', { name: 'No, keep current' }))
    expect(onAnswer).toHaveBeenCalledWith(false)
  })
})

function Harness({ state }: { state: AppState }) {
  return <PendingQuestions state={state} actions={useFileActions()} />
}

describe('PendingQuestions (against MSW)', () => {
  it('opens the question by itself, can be put off and reopened, and sends the answer', async () => {
    let sent: unknown = null
    server.use(
      http.post('/api/v1/unsure/u1', async ({ request }) => {
        sent = await request.json()
        return HttpResponse.json(emptyState())
      }),
    )
    const { user } = renderApp(<Harness state={emptyState({ unsure: [unsureItem] })} />)
    expect(screen.getByRole('dialog', { name: 'Is notes.txt a job post?' })).toBeInTheDocument()

    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByText(/Waiting for your answer/).closest('[role=status]')).toHaveTextContent(
      'Waiting for your answer: notes.txt: Is notes.txt a job post?',
    )

    await user.click(screen.getByRole('button', { name: 'Answer' }))
    await user.click(screen.getByRole('button', { name: 'Yes' }))
    await vi.waitFor(() => expect(sent).toEqual({ keep: true }))
  })

  it('asks to replace the resume when a second one waits', () => {
    renderApp(
      <Harness
        state={emptyState({ resume, pending_resume: { ...resume, id: 'r2', name: 'new.pdf' } })}
      />,
    )
    expect(screen.getByRole('dialog', { name: 'Replace your current resume?' })).toHaveTextContent(
      'new.pdf',
    )
  })

  it('shows a failed file with Retry and Remove, and the error if Retry fails', async () => {
    server.use(
      http.post('/api/v1/files/f1/retry', () =>
        HttpResponse.json(
          {
            error: {
              code: 'rate_limited',
              message: 'You have used all 30 uploads this hour.',
              retry_after_seconds: 60,
              request_id: 'x',
            },
          },
          { status: 429 },
        ),
      ),
    )
    const { user } = renderApp(
      <Harness
        state={emptyState({
          failed: [
            { file_id: 'f1', name: 'cv.pdf', box: 'resume', message: "Couldn't read cv.pdf." },
          ],
        })}
      />,
    )
    expect(screen.getByText("Couldn't read cv.pdf.")).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Remove cv.pdf' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('You have used all 30 uploads this hour.')).toBeInTheDocument()
  })
})
