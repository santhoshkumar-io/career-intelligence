import { useQueryClient } from '@tanstack/react-query'
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { ApiError, configureSession, sendJson } from '@/api/client'
import type { SessionCreated } from '@/api/types'
import { SessionContext } from './session-context'

/** The id lives in sessionStorage: one per browser tab, kept across a refresh, gone when the
 * tab closes (decision 0008). */
export const STORAGE_KEY = 'cia.session'

export function SessionProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [sessionId, setSessionId] = useState<string | null>(() =>
    sessionStorage.getItem(STORAGE_KEY),
  )
  const [expiredMessage, setExpiredMessage] = useState<string | null>(null)
  const [startError, setStartError] = useState<string | null>(null)
  const idRef = useRef(sessionId)
  const creating = useRef<Promise<void> | null>(null)

  const adopt = useCallback((id: string | null) => {
    idRef.current = id
    if (id) sessionStorage.setItem(STORAGE_KEY, id)
    else sessionStorage.removeItem(STORAGE_KEY)
    setSessionId(id)
  }, [])

  const create = useCallback(() => {
    // One at a time: several calls failing with 410 together start one new session.
    creating.current ??= (async () => {
      try {
        adopt(null)
        const made = await sendJson<SessionCreated>('/sessions', 'POST')
        setStartError(null)
        adopt(made.session_id)
      } catch (e) {
        setStartError(e instanceof ApiError ? e.message : String(e))
      } finally {
        creating.current = null
      }
    })()
    return creating.current
  }, [adopt])

  // A layout effect: it runs before the children's effects, so the first request after a
  // refresh already carries the kept session id.
  useLayoutEffect(() => {
    configureSession({
      getId: () => idRef.current,
      onExpired: (message) => {
        setExpiredMessage(message)
        queryClient.clear()
        void create()
      },
    })
  }, [create, queryClient])

  useEffect(() => {
    if (!idRef.current) void create()
  }, [create])

  const startOver = useCallback(async () => {
    try {
      await sendJson<unknown>('/sessions/current', 'DELETE')
    } catch (e) {
      if (!(e instanceof ApiError) || e.code !== 'session_expired') throw e
    }
    queryClient.clear()
    setExpiredMessage(null)
    await create()
  }, [create, queryClient])

  const value = useMemo(
    () => ({
      sessionId,
      expiredMessage,
      dismissExpired: () => setExpiredMessage(null),
      startOver,
      startError,
      retryStart: () => void create(),
    }),
    [sessionId, expiredMessage, startOver, startError, create],
  )
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}
