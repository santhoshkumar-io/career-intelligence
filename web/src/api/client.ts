/** The one small API client: adds the session header, reads the one error shape into a typed
 * error, and tells the session code when the server says the session expired. */
import type { ErrorBody, ErrorCode } from './types'

export const BASE = '/api/v1'

export const UNREACHABLE = "Can't reach the app right now. Check your connection and try again."
export const INTERNAL = 'Something went wrong on our side. Please try again.'

export class ApiError extends Error {
  readonly status: number
  readonly code: ErrorCode | 'unreachable'
  readonly retryAfter: number | null
  readonly requestId: string | null

  constructor(
    status: number,
    code: ErrorCode | 'unreachable',
    message: string,
    retryAfter: number | null = null,
    requestId: string | null = null,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.retryAfter = retryAfter
    this.requestId = requestId
  }
}

export function errorFromBody(status: number, body: ErrorBody): ApiError {
  const e = body.error
  return new ApiError(
    status,
    e.code,
    e.message,
    e.retry_after_seconds ?? null,
    e.request_id ?? null,
  )
}

interface SessionHooks {
  getId: () => string | null
  onExpired: (message: string) => void
}

let session: SessionHooks = { getId: () => null, onExpired: () => {} }

/** Called once by the session provider. */
export function configureSession(hooks: SessionHooks) {
  session = hooks
}

async function toError(res: Response): Promise<ApiError> {
  try {
    return errorFromBody(res.status, (await res.json()) as ErrorBody)
  } catch {
    return new ApiError(res.status, 'internal', INTERNAL)
  }
}

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))
export const BUSY_RETRY_MS = 800

/** A request with the session header. Throws ApiError for any non-2xx reply. A `busy` reply
 * to a change is tried once more after a short wait, quietly (another change was finishing). */
export async function request(path: string, init: RequestInit = {}, retried = false) {
  const headers = new Headers(init.headers)
  const id = session.getId()
  if (id) headers.set('X-Session-ID', id)
  let res: Response
  try {
    res = await fetch(BASE + path, { ...init, headers })
  } catch {
    throw new ApiError(0, 'unreachable', UNREACHABLE)
  }
  if (res.ok) return res
  const err = await toError(res)
  if (err.code === 'session_expired') session.onExpired(err.message)
  if (err.code === 'busy' && !retried && init.method && init.method !== 'GET') {
    await wait(BUSY_RETRY_MS)
    return request(path, init, true)
  }
  throw err
}

export async function getJson<T>(path: string): Promise<T> {
  return (await (await request(path)).json()) as T
}

export async function sendJson<T>(
  path: string,
  method: 'POST' | 'DELETE',
  body?: unknown,
): Promise<T> {
  const init: RequestInit = { method }
  if (body !== undefined) {
    init.body = JSON.stringify(body)
    init.headers = { 'Content-Type': 'application/json' }
  }
  const res = await request(path, init)
  return (res.status === 204 ? undefined : await res.json()) as T
}
