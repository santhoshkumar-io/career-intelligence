import { screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import type { AppState } from '@/api/types'
import { card, emptyState, filledState, job, matches, resume } from '@/test/fixtures'
import { errorBody, renderApp, SESSION, sseBody } from '@/test/render'
import { server } from '@/test/server'
import { App } from './App'

function serveState(state: AppState) {
  server.use(
    http.get('/api/v1/state', ({ request }) =>
      // As the API does: no session header, no state. Also proves the very first request
      // (straight after a refresh) already carries the kept id.
      request.headers.get('X-Session-ID') === SESSION
        ? HttpResponse.json(state)
        : HttpResponse.json(errorBody('bad_request', 'Send the session id.'), { status: 400 }),
    ),
    http.get('/api/v1/chat/messages', () => HttpResponse.json({ messages: [] })),
  )
}

function fileInputs(container: HTMLElement) {
  const [resume, jobs] = Array.from(
    container.querySelectorAll<HTMLInputElement>('input[type=file]'),
  )
  if (!resume || !jobs) throw new Error('expected two file inputs')
  return { resume, jobs }
}

const txt = (name: string, text = 'some text') => new File([text], name, { type: 'text/plain' })

describe('App: upload panel and fit list', () => {
  it('shows placeholders while the state loads (loading)', () => {
    server.use(http.get('/api/v1/state', () => new Promise(() => {})))
    renderApp(<App />)
    expect(screen.getByRole('status', { name: 'Loading' })).toBeInTheDocument()
  })

  it('says what to add first (empty)', async () => {
    serveState(emptyState())
    renderApp(<App />)
    expect(
      await screen.findByText('Add your resume and a job post to see how well you fit.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Analyse/ })).toBeDisabled()
    expect(screen.getByText('30 of 30 files and 100 of 100 questions left this hour')).toBeVisible()
  })

  it('shows the error with Try again when the app cannot be reached (error)', async () => {
    let calls = 0
    server.use(
      http.get('/api/v1/state', () => {
        calls += 1
        return calls === 1
          ? HttpResponse.json(errorBody('internal', 'Something went wrong on our side.'), {
              status: 500,
            })
          : HttpResponse.json(emptyState())
      }),
    )
    const { user } = renderApp(<App />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong on our side.')
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('heading', { name: 'Add your files' })).toBeInTheDocument()
  })

  it('shows score cards best first, with the kept files (filled)', async () => {
    serveState(filledState())
    renderApp(<App />)
    const fit = await screen.findByRole('region', { name: 'Your fit' })
    const titles = within(fit)
      .getAllByRole('heading', { level: 3 })
      .map((h) => h.textContent)
    expect(titles).toEqual(['Data Engineer at Globex', 'Analyst at Initech'])
    const files = screen.getByRole('region', { name: 'Your files' })
    expect(within(files).getByText('resume.pdf · 420 words', { exact: false })).toBeInTheDocument()
  })

  it('streams each file stage and each card, then shows the final state', async () => {
    serveState(emptyState())
    const final = emptyState({
      resume,
      jobs: [job('j1', 'Data Engineer at Globex', 'a.txt')],
      fit: [
        { job_id: 'j1', label: 'Data Engineer at Globex', card: card(72), matches, error: null },
      ],
    })
    let body = ''
    server.use(
      http.post('/api/v1/files', async ({ request }) => {
        expect(request.headers.get('Accept')).toBe('text/event-stream')
        expect(request.headers.get('X-Session-ID')).toBe('test-session-id')
        body = await request.text()
        return new HttpResponse(
          sseBody([
            ['progress', { stage: 'checked', box: 'resume', file_id: 'r1', name: 'cv.txt' }],
            ['progress', { stage: 'checked', box: 'jobs', file_id: 'j1', name: 'a.txt' }],
            ['progress', { stage: 'matched', box: 'jobs', file_id: 'j1', name: 'a.txt' }],
            ['scored', { job_id: 'j1', name: 'a.txt', card: card(72), matches }],
            ['progress', { stage: 'kept', box: 'jobs', file_id: 'j1', name: 'a.txt' }],
            ['done', { report: { resume: [], errors: [], skipped: [] }, state: final }],
          ]),
          { headers: { 'Content-Type': 'text/event-stream' } },
        )
      }),
    )
    const { user, container } = renderApp(<App />)
    await screen.findByRole('heading', { name: 'Add your files' })
    const inputs = fileInputs(container)
    await user.upload(inputs.resume, txt('cv.txt'))
    await user.upload(inputs.jobs, txt('a.txt'))
    expect(screen.getByText('cv.txt')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Analyse/ }))

    expect(await screen.findByLabelText('Fit score 72.0 out of 100')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Data Engineer at Globex' })).toBeInTheDocument()
    expect(body).toContain('name="resume"; filename="cv.txt"')
    expect(body.match(/name="jobs"/g)).toHaveLength(1)
    // The chosen files are cleared once it's done.
    await waitFor(() => expect(screen.queryByText('cv.txt')).not.toBeInTheDocument())
  })

  it('checks files in the browser before sending', async () => {
    serveState(emptyState())
    const { user, container } = renderApp(<App />)
    await screen.findByRole('heading', { name: 'Add your files' })
    await user.upload(fileInputs(container).jobs, [
      new File(['x'], 'post.docx'),
      ...['1', '2', '3', '4', '5'].map((n) => txt(`${n}.txt`)),
    ])
    expect(screen.getByText('post.docx: only PDF or .txt files')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent(
      'Up to 5 job posts. You added 6. Remove 1 to continue.',
    )
    expect(screen.getByRole('button', { name: /Analyse/ })).toBeDisabled()
  })

  it("shows the server's message when the upload is refused, and keeps the files", async () => {
    serveState(emptyState())
    server.use(
      http.post('/api/v1/files', () =>
        HttpResponse.json(
          errorBody(
            'rate_limited',
            'You have used all 30 uploads this hour. Try again in 5 minutes.',
            300,
          ),
          { status: 429 },
        ),
      ),
    )
    const { user, container } = renderApp(<App />)
    await screen.findByRole('heading', { name: 'Add your files' })
    await user.upload(fileInputs(container).jobs, txt('a.txt'))
    await user.click(screen.getByRole('button', { name: /Analyse/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('You have used all 30 uploads')
    expect(screen.getByText('a.txt')).toBeInTheDocument()
  })

  it('shows per-file messages from the report', async () => {
    serveState(emptyState())
    server.use(
      http.post(
        '/api/v1/files',
        () =>
          new HttpResponse(
            sseBody([
              [
                'done',
                {
                  report: {
                    resume: [],
                    errors: [],
                    skipped: ['a.txt is a copy of a file already added.'],
                  },
                  state: emptyState(),
                },
              ],
            ]),
            { headers: { 'Content-Type': 'text/event-stream' } },
          ),
      ),
    )
    const { user, container } = renderApp(<App />)
    await screen.findByRole('heading', { name: 'Add your files' })
    await user.upload(fileInputs(container).jobs, txt('a.txt'))
    await user.click(screen.getByRole('button', { name: /Analyse/ }))
    expect(await screen.findByText('a.txt is a copy of a file already added.')).toBeInTheDocument()
  })

  it('asks before removing a job post, then removes it', async () => {
    serveState(filledState())
    let removed = false
    server.use(
      http.delete('/api/v1/jobs/j2', () => {
        removed = true
        const s = filledState()
        return HttpResponse.json({
          ...s,
          jobs: s.jobs.filter((j) => j.id !== 'j2'),
          fit: s.fit.filter((f) => f.job_id !== 'j2'),
        })
      }),
    )
    const { user } = renderApp(<App />)
    await user.click(await screen.findByRole('button', { name: 'Remove j2.txt' }))
    const ask = screen.getByRole('alertdialog', { name: 'Remove this job post?' })
    await user.click(within(ask).getByRole('button', { name: 'Cancel' }))
    expect(removed).toBe(false)

    await user.click(screen.getByRole('button', { name: 'Remove j2.txt' }))
    await user.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Remove' }),
    )
    await waitFor(() => expect(removed).toBe(true))
    await waitFor(() =>
      expect(screen.queryByRole('heading', { name: 'Analyst at Initech' })).not.toBeInTheDocument(),
    )
  })

  it('shows what was read from a file, then its text', async () => {
    serveState(filledState())
    server.use(
      http.get('/api/v1/files/r1/text', () =>
        HttpResponse.json({
          file_id: 'r1',
          name: 'resume.pdf',
          words: 420,
          text: 'Jane <b>Doe</b>',
        }),
      ),
    )
    const { user } = renderApp(<App />)
    await user.click(await screen.findByRole('button', { name: 'View resume.pdf' }))
    const drawer = screen.getByRole('dialog', { name: 'resume.pdf' })
    expect(drawer).toHaveTextContent('Skills: Python, SQL')
    // Text from the file is shown as text, never as HTML.
    expect(await within(drawer).findByText('Jane <b>Doe</b>')).toBeInTheDocument()
  })

  it('"Ask about this job" picks that job for the chat', async () => {
    serveState(filledState())
    const { user } = renderApp(<App />)
    const card = (await screen.findByRole('heading', { name: 'Analyst at Initech' })).closest(
      'section',
    )
    if (!card) throw new Error('no card')
    await user.click(within(card).getByRole('button', { name: 'Ask about this job' }))
    expect(screen.getByRole('combobox', { name: 'Which job?' })).toHaveValue('j2')
    expect(screen.getByRole('textbox', { name: 'Your question' })).toHaveFocus()
  })

  it('asks before starting over', async () => {
    serveState(filledState())
    const { user } = renderApp(<App />)
    await user.click(await screen.findByRole('button', { name: 'Start over' }))
    expect(screen.getByRole('alertdialog', { name: 'Start over?' })).toHaveTextContent(
      'This clears your resume, job posts, scores and chat.',
    )
  })
})
