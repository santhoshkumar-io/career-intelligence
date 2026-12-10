/** V19: the first run, the edge states, the tabs, toasts and plain words. */
import { screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import type { AppState } from '@/api/types'
import { UNREACHABLE } from '@/api/client'
import { EXPIRED_MESSAGE, STORAGE_KEY } from '@/features/session/SessionProvider'
import { SAMPLE_JOBS, SAMPLE_RESUME } from '@/features/start/samples'
import { emptyState, filledState, job, resume } from '@/test/fixtures'
import { errorBody, renderApp, SESSION, sseBody } from '@/test/render'
import { server } from '@/test/server'
import { App } from './App'

function serve(state: AppState) {
  server.use(
    http.get('/api/v1/state', () => HttpResponse.json(state)),
    http.get('/api/v1/chat/messages', () => HttpResponse.json({ messages: [] })),
  )
}

const OFF_SCREEN_WORDS = /\b(session|token|embeddings?|API)\b/i

describe('First run', () => {
  it('explains the 3 steps and runs the sample files through the normal upload', async () => {
    serve(emptyState())
    let body = ''
    server.use(
      http.get('/samples/:name', ({ params }) =>
        HttpResponse.text(`sample ${String(params.name)}`),
      ),
      http.post('/api/v1/files', async ({ request }) => {
        body = await request.text()
        return new HttpResponse(
          sseBody([
            ['done', { report: { resume: [], errors: [], skipped: [] }, state: filledState() }],
          ]),
          { headers: { 'Content-Type': 'text/event-stream' } },
        )
      }),
    )
    const { user } = renderApp(<App />)
    const guide = await screen.findByRole('region', { name: 'See how your resume fits each job' })
    expect(
      within(guide)
        .getAllByRole('listitem')
        .map((li) => li.textContent),
    ).toEqual([
      '1Add your resumeA PDF or .txt file.',
      '2Add job postsUp to 5. Each gets a fit score out of 100.',
      '3AskGaps, your experience, interview prep.',
    ])
    await user.click(within(guide).getByRole('button', { name: 'Try with sample files' }))
    expect(await screen.findByRole('heading', { name: 'Data Engineer at Globex' })).toBeVisible()
    expect(body).toContain(`name="resume"; filename="${SAMPLE_RESUME}"`)
    for (const name of SAMPLE_JOBS) expect(body).toContain(`name="jobs"; filename="${name}"`)
    // Gone once there are files.
    expect(screen.queryByRole('region', { name: 'See how your resume fits each job' })).toBeNull()
  })
})

describe('Edge states', () => {
  it('session expired: plain words, and a new start straight away', async () => {
    let created = 0
    server.use(
      http.get('/api/v1/state', ({ request }) =>
        request.headers.get('X-Session-ID') === SESSION
          ? HttpResponse.json(
              errorBody(
                'session_expired',
                'Your session was cleared after 1 hour without activity. Please upload your files again.',
              ),
              { status: 410 },
            )
          : HttpResponse.json(emptyState()),
      ),
      http.get('/api/v1/chat/messages', () => HttpResponse.json({ messages: [] })),
      http.post('/api/v1/sessions', () => {
        created += 1
        return HttpResponse.json({ session_id: 'fresh', expires_in_seconds: 3600 }, { status: 201 })
      }),
    )
    renderApp(<App />)
    expect(await screen.findByText(EXPIRED_MESSAGE)).toBeVisible()
    await waitFor(() => expect(sessionStorage.getItem(STORAGE_KEY)).toBe('fresh'))
    expect(created).toBe(1)
    expect(await screen.findByRole('heading', { name: 'Add your files' })).toBeVisible()
  })

  it('the app is unreachable: a banner with Try again', async () => {
    let up = false
    server.use(
      http.post('/api/v1/sessions', () =>
        up
          ? HttpResponse.json({ session_id: 'fresh', expires_in_seconds: 3600 }, { status: 201 })
          : HttpResponse.error(),
      ),
      http.get('/api/v1/state', () => HttpResponse.json(emptyState())),
      http.get('/api/v1/chat/messages', () => HttpResponse.json({ messages: [] })),
    )
    const { user } = renderApp(<App />, { session: null })
    expect(await screen.findByRole('alert')).toHaveTextContent(UNREACHABLE)
    up = true
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('heading', { name: 'Add your files' })).toBeVisible()
  })

  it('a resume but no jobs, and jobs but no resume, each say what to add', async () => {
    serve(emptyState({ resume }))
    const first = renderApp(<App />)
    expect(await screen.findByText('Add a job post to see your fit.')).toBeVisible()
    first.unmount()

    serve(emptyState({ jobs: [job('j1', 'Data Engineer at Globex')] }))
    renderApp(<App />)
    expect(await screen.findByText('Add your resume to see your fit.')).toBeVisible()
  })

  it('all matches failed: one clear message, and Retry on each card', async () => {
    const s = filledState()
    serve({
      ...s,
      fit: s.fit.map((f) => ({
        ...f,
        card: null,
        matches: [],
        error: "Couldn't match this job. Try again.",
      })),
    })
    renderApp(<App />)
    expect(
      await screen.findByText(/None of the job posts could be matched this time/),
    ).toBeVisible()
    expect(screen.getAllByRole('button', { name: 'Retry' })).toHaveLength(2)
  })

  it('the upload limit: the server message, and the files stay chosen', async () => {
    serve(emptyState())
    server.use(
      http.post('/api/v1/files', () =>
        HttpResponse.json(
          errorBody(
            'rate_limited',
            "You've reached 30 file uploads this hour. Try again in 12 minutes.",
            700,
          ),
          { status: 429 },
        ),
      ),
    )
    const { user, container } = renderApp(<App />)
    await screen.findByRole('heading', { name: 'Add your files' })
    const input = container.querySelectorAll<HTMLInputElement>('input[type=file]')[1]
    if (!input) throw new Error('no job input')
    await user.upload(input, new File(['x'], 'a.txt', { type: 'text/plain' }))
    await user.click(screen.getByRole('button', { name: /Analyse/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent("You've reached 30 file uploads")
    expect(screen.getByText('a.txt')).toBeVisible()
  })

  it('confirms a removal with a toast', async () => {
    serve(filledState())
    server.use(
      http.delete('/api/v1/jobs/j2', () => {
        const s = filledState()
        return HttpResponse.json({ ...s, jobs: s.jobs.filter((j) => j.id !== 'j2') })
      }),
    )
    const { user } = renderApp(<App />)
    await user.click(await screen.findByRole('button', { name: 'Remove j2.txt' }))
    await user.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Remove' }),
    )
    expect(await screen.findByText('Analyst at Initech was removed.')).toBeVisible()
  })

  it('uses plain words: no "session", "token", "embedding" or "API" on screen', async () => {
    serve(filledState())
    const { user } = renderApp(<App />)
    await screen.findByRole('heading', { name: 'Data Engineer at Globex' })
    expect(document.body.textContent).not.toMatch(OFF_SCREEN_WORDS)
    await user.click(screen.getByRole('button', { name: 'Start over' }))
    expect(document.body.textContent).not.toMatch(OFF_SCREEN_WORDS)
  })
})

describe('Tabs on narrow screens', () => {
  it('switch with click or arrow keys, and badge the other tab when cards arrive', async () => {
    serve(emptyState())
    const { user, client } = renderApp(<App />)
    const tabs = await screen.findByRole('tablist', { name: 'Sections' })
    const fit = within(tabs).getByRole('tab', { name: 'Your fit' })
    const chat = within(tabs).getByRole('tab', { name: 'Chat' })
    expect(fit).toHaveAttribute('aria-selected', 'true')

    await user.click(chat)
    expect(chat).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tabpanel', { name: 'Chat' })).toBeInTheDocument()

    // Cards arrive while the chat tab shows: "Your fit" gets a badge.
    serve(filledState())
    await client.invalidateQueries()
    await screen.findByRole('heading', { name: 'Analyst at Initech' })
    expect(within(tabs).getByRole('tab', { name: 'Your fit, something new' })).toBeInTheDocument()

    chat.focus()
    await user.keyboard('{ArrowLeft}')
    expect(within(tabs).getByRole('tab', { name: 'Your fit' })).toHaveAttribute(
      'aria-selected',
      'true',
    )
    expect(within(tabs).getByRole('tab', { name: 'Your fit' })).toHaveFocus()
  })
})
