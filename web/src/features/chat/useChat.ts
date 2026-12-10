import { useQuery } from '@tanstack/react-query'
import { getJson } from '@/api/client'
import { keys } from '@/api/keys'
import type { ChatHistory } from '@/api/types'
import { useSession } from '@/features/session/session-context'

/** The chat so far: questions, finished answers and notes (GET /chat/messages). */
export function useChat() {
  const { sessionId } = useSession()
  return useQuery({
    queryKey: keys.chat(sessionId),
    queryFn: () => getJson<ChatHistory>('/chat/messages'),
    enabled: sessionId !== null,
  })
}
