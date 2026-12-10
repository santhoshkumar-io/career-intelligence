import { QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactElement } from 'react'
import { makeQueryClient } from '@/app/queryClient'
import { ToastProvider } from '@/components/toast/ToastProvider'
import { SessionProvider, STORAGE_KEY } from '@/features/session/SessionProvider'

export const SESSION = 'test-session-id'

/** Render inside the real providers, with a session already started (or none). */
export function renderApp(
  ui: ReactElement,
  { session = SESSION }: { session?: string | null } = {},
) {
  if (session) sessionStorage.setItem(STORAGE_KEY, session)
  const client = makeQueryClient()
  client.setDefaultOptions({ queries: { ...client.getDefaultOptions().queries, retry: false } })
  // applyAccept off: the browser's file picker filter can be bypassed (drag and drop), so the
  // app's own check must catch a wrong type.
  const user = userEvent.setup({ applyAccept: false })
  const result = render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <SessionProvider>{ui}</SessionProvider>
      </ToastProvider>
    </QueryClientProvider>,
  )
  return { ...result, user, client }
}

/** A Server-Sent Events body, as api/sse.py writes it. */
export function sseBody(events: [string, unknown][]): ReadableStream<Uint8Array> {
  const enc = new TextEncoder()
  return new ReadableStream({
    start(c) {
      for (const [name, data] of events) {
        c.enqueue(enc.encode(`event: ${name}\ndata: ${JSON.stringify(data)}\n\n`))
      }
      c.close()
    },
  })
}

export function errorBody(code: string, message: string, retry: number | null = null) {
  return { error: { code, message, retry_after_seconds: retry, request_id: 'req-1' } }
}

/** An SSE body the test feeds one event at a time, to see the text grow. */
export function liveSse() {
  const enc = new TextEncoder()
  let ctrl: ReadableStreamDefaultController<Uint8Array> | null = null
  const stream = new ReadableStream<Uint8Array>({
    start(c) {
      ctrl = c
    },
  })
  return {
    stream,
    send(name: string, data: unknown) {
      ctrl?.enqueue(enc.encode(`event: ${name}\ndata: ${JSON.stringify(data)}\n\n`))
    },
    close() {
      ctrl?.close()
    },
  }
}
