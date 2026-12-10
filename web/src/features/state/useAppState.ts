import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getJson } from '@/api/client'
import { keys } from '@/api/keys'
import type { AppState } from '@/api/types'
import { useSession } from '@/features/session/session-context'

/** The whole screen's state from GET /state. */
export function useAppState() {
  const { sessionId } = useSession()
  return useQuery({
    queryKey: keys.state(sessionId),
    queryFn: () => getJson<AppState>('/state'),
    enabled: sessionId !== null,
  })
}

/** Store a state the server just returned (every change returns the whole state). */
export function useSetAppState() {
  const queryClient = useQueryClient()
  const { sessionId } = useSession()
  return (state: AppState) => queryClient.setQueryData(keys.state(sessionId), state)
}

/** A change that returns the whole state: remove a job, answer a question, retry… */
export function useStateChange<V>(change: (vars: V) => Promise<AppState>) {
  const setState = useSetAppState()
  const queryClient = useQueryClient()
  const { sessionId } = useSession()
  return useMutation({
    mutationFn: change,
    onSuccess: (state) => {
      setState(state)
      // The chat clears on a new resume and gets a note when a job is removed.
      void queryClient.invalidateQueries({ queryKey: keys.chat(sessionId) })
    },
  })
}
