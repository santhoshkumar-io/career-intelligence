import { createContext, useContext } from 'react'

export interface SessionValue {
  /** null while the first session is being created. */
  sessionId: string | null
  /** The message to show after the server cleared an idle session, until dismissed. */
  expiredMessage: string | null
  dismissExpired: () => void
  /** Clear everything now and start an empty session ("Start over"). */
  startOver: () => Promise<void>
  /** Set when a new session couldn't be created (the app is unreachable). */
  startError: string | null
  retryStart: () => void
}

export const SessionContext = createContext<SessionValue | null>(null)

export function useSession(): SessionValue {
  const value = useContext(SessionContext)
  if (!value) throw new Error('useSession must be used inside <SessionProvider>')
  return value
}
