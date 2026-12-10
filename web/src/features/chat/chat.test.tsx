import { render, screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import type { AppState, ChatMessage } from '@/api/types'
import { answer, emptyState, filledState } from '@/test/fixtures'
import { errorBody, liveSse, renderApp, sseBody } from '@/test/render'
import { server } from '@/test/server'
import { ChatPanel } from './ChatPanel'
import { AssistantMessage } from './Messages'

const SSE = { headers: { 'Content-Type': 'text/event-stream' } }

function serveChat(messages: ChatMessage[] = []) {
  server.use(http.get('/api/v1/chat/messages', () => HttpResponse.json({ messages })))
  server.use(http.get('/api/v1/state', () => HttpResponse.json(filledState())))
}

function panel(state: AppState = filledState(), picked: string | null = null) {
  return renderApp(<ChatPanel state={state} picked={picked} onPick={() => {}} />)
}

const box = () => screen.getByRole('textbox', { name: 'Your question' })
const thread = () => screen.getByRole('region', { name: 'Chat messages' })

describe('ChatPanel states', () => {
  it('explains what it can do before any upload, with the box off (empty)', async () => {
    serveChat()
    panel(emptyState())
    expect(await screen.findByText('Upload your resume or a job post to start.')).toBeVisible()
    expect(box()).toBeDisabled()
  })

  it('holds the space while the chat loads (loading)', () => {
    server.use(http.get('/api/v1/chat/messages', () => new Promise(() => {})))
    panel()
    expect(screen.getByRole('status', { name: 'Loading the chat' })).toBeInTheDocument()
  })

  it('shows the error with Try again (error)', async () => {
    server.use(
      http.get('/api/v1/chat/messages', () =>
        HttpResponse.json(errorBody('internal', 'Something went wrong on our side.'), {
          status: 500,
        }),
      ),
    )
    panel()
    expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('suggests questions that use the files, one per kind (filled, empty chat)', async () => {
    serveChat()
    panel()
    expect(
      await screen.findByRole('button', {
        name: 'What skills am I missing for Data Engineer at Globex?',
      }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'What experience do I have with Python?' }),
    ).toBeVisible()
    expect(
      screen.getByRole('button', {
        name: 'How should I prepare for the Data Engineer at Globex interview?',
      }),
    ).toBeVisible()
    expect(screen.getByRole('button', { name: 'Which job fits me best?' })).toBeVisible()
  })

  it('shows notes as small centred lines, and the thread in order (filled)', async () => {
    serveChat([
      { role: 'user', text: 'Do I know SQL?', answer: null, note: false },
      { role: 'assistant', text: 'Yes.', answer: answer({ answer: 'Yes.' }), note: false },
      { role: 'assistant', text: 'Analyst at Initech was removed.', answer: null, note: true },
    ])
    panel()
    const t = await screen.findByRole('region', { name: 'Chat messages' })
    expect(
      within(t)
        .getAllByRole('listitem')
        .map((li) => li.textContent),
    ).toEqual(['You: Do I know SQL?', 'Answer: Yes.', 'Analyst at Initech was removed.'])
    expect(await within(thread()).findByText('Analyst at Initech was removed.')).toHaveClass(
      'text-center',
    )
    expect(within(thread()).getByText('Do I know SQL?')).toBeInTheDocument()
  })
})

describe('Each question type shows its parts', () => {
  const table = [
    {
      Job: 'Data Engineer at Globex',
      'Fit score': 72.4,
      'Must-have (/60)': 30,
      'Nice-to-have (/20)': 10,
      'Years (/20)': 12,
      Missing: 'Spark',
    },
    {
      Job: 'Analyst at Initech',
      'Fit score': null,
      'Must-have (/60)': null,
      'Nice-to-have (/20)': null,
      'Years (/20)': null,
      Missing: 'Not matched yet',
    },
  ]

  it('skill gaps: the missing and partly-there lists', () => {
    render(
      <ol>
        <AssistantMessage
          text="You need Spark."
          answer={answer({ question_type: 'skill_gaps', missing: ['Spark'], partly: ['Airflow'] })}
        />
      </ol>,
    )
    expect(screen.getByText('Missing:').parentElement).toHaveTextContent('Missing:Spark')
    expect(screen.getByText('Partly there:').parentElement).toHaveTextContent(
      'Partly there:Airflow',
    )
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('skill gaps with nothing missing says so', () => {
    render(
      <ol>
        <AssistantMessage
          text="You have it all."
          answer={answer({ question_type: 'skill_gaps' })}
        />
      </ol>,
    )
    expect(screen.getByText('Missing:').parentElement).toHaveTextContent('Missing:nothing')
  })

  it('compare jobs: the table from the score cards', () => {
    render(
      <ol>
        <AssistantMessage
          text="Globex fits best."
          answer={answer({ question_type: 'compare_jobs', table })}
        />
      </ol>,
    )
    const t = screen.getByRole('table', { name: 'How the jobs compare' })
    expect(
      within(t)
        .getAllByRole('columnheader')
        .map((c) => c.textContent),
    ).toEqual(Object.keys(table[0] ?? {}))
    expect(
      within(t).getByRole('rowheader', { name: 'Data Engineer at Globex' }).closest('tr'),
    ).toHaveTextContent('72.430.010.012.0Spark')
    expect(
      within(t).getByRole('rowheader', { name: 'Analyst at Initech' }).closest('tr'),
    ).toHaveTextContent('————Not matched yet')
  })

  it('experience: proof quotes, and how many lines were removed', () => {
    render(
      <ol>
        <AssistantMessage
          text="Yes, in Python."
          answer={answer({ proof_lines: ['Built pipelines in Python'], not_checked: 1 })}
        />
      </ol>,
    )
    expect(screen.getByText('From your resume')).toBeVisible()
    expect(screen.getByText('Built pipelines in Python').tagName).toBe('Q')
    expect(
      screen.getByText(/Not checked: 1 proof line\(s\) removed, because they weren't found/),
    ).toBeVisible()
  })

  it('interview prep: the advice, with proof where there is some', () => {
    render(
      <ol>
        <AssistantMessage
          text={'Prepare for:\n\n- system design\n- Spark basics'}
          answer={answer({
            question_type: 'interview_prep',
            job_label: 'Data Engineer at Globex',
            proof_lines: ['Built pipelines in Python'],
          })}
        />
      </ol>,
    )
    expect(screen.getByText('About Data Engineer at Globex')).toBeVisible()
    expect(screen.getByText('system design').tagName).toBe('LI')
    expect(screen.getByText('From your resume')).toBeVisible()
  })

  it('off topic: the fixed reply only', () => {
    const text = 'I can only help with your resume and these job posts.'
    render(
      <ol>
        <AssistantMessage
          text={text}
          answer={answer({ answer: text, question_type: 'off_topic' })}
        />
      </ol>,
    )
    expect(screen.getByText(text)).toBeVisible()
    expect(screen.queryByText('From your resume')).not.toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('never renders raw HTML from an answer', () => {
    const { container } = render(
      <ol>
        <AssistantMessage
          text={'<img src=x onerror="alert(1)"> <b>raw</b> **bold** ![pic](x.png)'}
          answer={null}
        />
      </ol>,
    )
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('b')).toBeNull()
    expect(screen.getByText('bold').tagName).toBe('STRONG')
  })
})

describe('Asking', () => {
  it('streams the text in visibly, then the finished answer takes its place once', async () => {
    serveChat()
    const live = liveSse()
    let sent: unknown = null
    server.use(
      http.post('/api/v1/chat/messages', async ({ request }) => {
        sent = await request.json()
        return new HttpResponse(live.stream, SSE)
      }),
    )
    const { user } = panel(filledState(), 'j1')
    await user.type(box(), 'Do I know Python?{Enter}')

    expect(await within(thread()).findByText('Do I know Python?')).toBeVisible()
    expect(box()).toBeDisabled()
    live.send('delta', { text: 'You have ' })
    expect(await within(thread()).findByText('You have')).toBeVisible()
    live.send('delta', { text: 'strong Python experience.' })
    expect(await within(thread()).findByText('You have strong Python experience.')).toBeVisible()

    live.send(
      'done',
      answer({
        answer: 'You have strong Python experience.',
        proof_lines: ['Built pipelines in Python'],
      }),
    )
    live.close()
    expect(await within(thread()).findByText('From your resume')).toBeVisible()
    expect(within(thread()).getAllByText('You have strong Python experience.')).toHaveLength(1)
    expect(within(thread()).getAllByText('Do I know Python?')).toHaveLength(1)
    expect(sent).toEqual({ question: 'Do I know Python?', job_id: 'j1' })
    await waitFor(() => expect(box()).toBeEnabled())
    expect(box()).toHaveValue('')
    expect(screen.getByText('Answer ready.')).toBeInTheDocument()
  })

  it('a finished answer is not shown again after the chat is cleared (new resume)', async () => {
    let messages: ChatMessage[] = []
    server.use(
      http.get('/api/v1/chat/messages', () => HttpResponse.json({ messages })),
      http.post('/api/v1/chat/messages', () => {
        messages = [
          { role: 'user', text: 'Do I know SQL?', answer: null, note: false },
          { role: 'assistant', text: 'Yes.', answer: answer({ answer: 'Yes.' }), note: false },
        ]
        return new HttpResponse(sseBody([['done', answer({ answer: 'Yes.' })]]), SSE)
      }),
    )
    const { user, client } = panel()
    await user.type(box(), 'Do I know SQL?{Enter}')
    expect(await within(thread()).findByText('Yes.')).toBeVisible()
    messages = [] // the server cleared the chat
    await client.invalidateQueries()
    await waitFor(() => expect(within(thread()).queryByText('Yes.')).not.toBeInTheDocument())
    expect(within(thread()).queryByText('Do I know SQL?')).not.toBeInTheDocument()
  })

  it('a failed answer shows its message in the thread and puts the question back', async () => {
    serveChat()
    server.use(
      http.post(
        '/api/v1/chat/messages',
        () =>
          new HttpResponse(
            sseBody([
              [
                'done',
                answer({
                  answer: "Couldn't write an answer this time. Please try again.",
                  error: "Couldn't write an answer this time. Please try again.",
                }),
              ],
            ]),
            SSE,
          ),
      ),
    )
    const { user } = panel()
    await user.type(box(), 'Why?{Enter}')
    expect(
      await within(thread()).findByText("Couldn't write an answer this time. Please try again."),
    ).toBeVisible()
    await waitFor(() => expect(box()).toHaveValue('Why?'))
  })

  it('an error mid-stream shows the message and puts the question back', async () => {
    serveChat()
    server.use(
      http.post(
        '/api/v1/chat/messages',
        () =>
          new HttpResponse(
            sseBody([
              ['delta', { text: 'Half' }],
              [
                'error',
                errorBody('internal', 'Something went wrong on our side. Please try again.'),
              ],
            ]),
            SSE,
          ),
      ),
    )
    const { user } = panel()
    await user.type(box(), 'Why?{Enter}')
    expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong on our side.')
    await waitFor(() => expect(box()).toHaveValue('Why?'))
  })

  it('at the hourly limit: the message, a live countdown, and the question kept', async () => {
    serveChat()
    server.use(
      http.post('/api/v1/chat/messages', () =>
        HttpResponse.json(
          errorBody(
            'rate_limited',
            "You've reached 100 questions this hour. Try again in 5 minutes.",
            300,
          ),
          { status: 429 },
        ),
      ),
    )
    const { user } = panel()
    await user.type(box(), 'Do I know Rust?{Enter}')
    expect(
      await screen.findByText("You've reached 100 questions this hour. Try again in 5 minutes."),
    ).toBeVisible()
    expect(screen.getByText(/You can ask again in/)).toHaveTextContent('5:00')
    await waitFor(() => expect(box()).toHaveValue('Do I know Rust?'))
    expect(within(thread()).queryByText('Do I know Rust?')).not.toBeInTheDocument()
  })

  it('Enter sends, Shift+Enter adds a line, and the count shows near the limit', async () => {
    serveChat()
    const { user } = panel()
    await user.type(box(), 'line one{Shift>}{Enter}{/Shift}line two')
    expect(box()).toHaveValue('line one\nline two')

    await user.clear(box())
    await user.click(box())
    await user.paste('x'.repeat(1850))
    expect(screen.getByText('1,850 / 2,000 characters')).toBeVisible()
    await user.paste('x'.repeat(200))
    expect(screen.getByText('2,050 / 2,000 characters (too long to send)')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Send question' })).toBeDisabled()
  })

  it('a suggested question is sent as it is', async () => {
    serveChat()
    let sent: unknown = null
    server.use(
      http.post('/api/v1/chat/messages', async ({ request }) => {
        sent = await request.json()
        return new HttpResponse(sseBody([['done', answer({ answer: 'Globex.' })]]), SSE)
      }),
    )
    const { user } = panel()
    await user.click(await screen.findByRole('button', { name: 'Which job fits me best?' }))
    await waitFor(() => expect(sent).toEqual({ question: 'Which job fits me best?', job_id: null }))
  })
})

describe('JobPicker', () => {
  it('offers All jobs and each label, and changing it keeps the chat', async () => {
    serveChat([{ role: 'user', text: 'Do I know SQL?', answer: null, note: false }])
    const onPick = vi.fn()
    const { user } = renderApp(<ChatPanel state={filledState()} picked={null} onPick={onPick} />)
    const picker = screen.getByRole('combobox', { name: 'Which job?' })
    expect(
      within(picker)
        .getAllByRole('option')
        .map((o) => o.textContent),
    ).toEqual(['All jobs', 'Data Engineer at Globex', 'Analyst at Initech'])
    await user.selectOptions(picker, 'j2')
    expect(onPick).toHaveBeenCalledWith('j2')
    expect(await within(thread()).findByText('Do I know SQL?')).toBeVisible()
  })
})
