import { http, HttpResponse } from 'msw'
import { errorBody } from '@/test/render'
import { server } from '@/test/server'
import { ApiError, configureSession, getJson, sendJson, UNREACHABLE } from './client'
import { readSse } from './sse'

describe('api client', () => {
  it('sends the session id and reads the error shape into ApiError', async () => {
    configureSession({ getId: () => 'abc', onExpired: () => {} })
    server.use(
      http.get('/api/v1/state', ({ request }) =>
        request.headers.get('X-Session-ID') === 'abc'
          ? HttpResponse.json(errorBody('not_found', 'Not here.'), { status: 404 })
          : HttpResponse.json({}),
      ),
    )
    const err = await getJson('/state').catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err).toMatchObject({ status: 404, code: 'not_found', message: 'Not here.' })
  })

  it('tells the session code when the session expired', async () => {
    const onExpired = vi.fn()
    configureSession({ getId: () => 'abc', onExpired })
    server.use(
      http.get('/api/v1/state', () =>
        HttpResponse.json(errorBody('session_expired', 'Cleared after 60 minutes.'), {
          status: 410,
        }),
      ),
    )
    await expect(getJson('/state')).rejects.toThrow('Cleared after 60 minutes.')
    expect(onExpired).toHaveBeenCalledWith('Cleared after 60 minutes.')
  })

  it('tries a busy change once more, quietly', async () => {
    let calls = 0
    server.use(
      http.delete('/api/v1/jobs/j1', () => {
        calls += 1
        return calls === 1
          ? HttpResponse.json(errorBody('busy', 'Another change is still running.'), {
              status: 409,
            })
          : HttpResponse.json({ ok: true })
      }),
    )
    await expect(sendJson('/jobs/j1', 'DELETE')).resolves.toEqual({ ok: true })
    expect(calls).toBe(2)
  })

  it('says plainly when the app cannot be reached', async () => {
    server.use(http.get('/api/v1/state', () => HttpResponse.error()))
    await expect(getJson('/state')).rejects.toThrow(UNREACHABLE)
  })
})

describe('readSse', () => {
  const stream = (text: string) =>
    new Response(
      new ReadableStream({
        start(c) {
          // Split mid-event, as the network may.
          const enc = new TextEncoder()
          c.enqueue(enc.encode(text.slice(0, 20)))
          c.enqueue(enc.encode(text.slice(20)))
          c.close()
        },
      }),
    )

  it('reads events across chunk breaks, skips pings, and throws on an error event', async () => {
    const got: unknown[] = []
    const res = stream(
      ': ping\n\nevent: delta\ndata: {"text":"Hi"}\n\nevent: done\ndata: {"n":1}\n\n',
    )
    for await (const e of readSse(res)) got.push(e)
    expect(got).toEqual([
      { event: 'delta', data: { text: 'Hi' } },
      { event: 'done', data: { n: 1 } },
    ])

    const bad = stream(`event: error\ndata: ${JSON.stringify(errorBody('internal', 'Broke.'))}\n\n`)
    await expect(async () => {
      for await (const e of readSse(bad)) got.push(e)
    }).rejects.toThrow('Broke.')
  })
})
