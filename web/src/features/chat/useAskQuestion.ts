import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useState } from 'react'
import { ApiError, INTERNAL, request } from '@/api/client'
import { keys } from '@/api/keys'
import { cutShort, readSse } from '@/api/sse'
import type { Answer, ChatHistory, ChatMessage, DeltaEvent } from '@/api/types'
import { useSession } from '@/features/session/session-context'

/** The question being answered: its text so far, then the finished answer. */
export interface PendingAsk {
  question: string
  text: string
  answer: Answer | null
  /** How many messages the chat had when it was asked: shown until the chat holds it. */
  base: number
}

export type AskResult = 'done' | 'failed' | 'refused'

/** Ask one question and stream the answer in (POST /chat/messages, Server-Sent Events). */
export function useAskQuestion() {
  const [pending, setPending] = useState<PendingAsk | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  /** Said once by screen readers when an answer finishes (not every streamed word). */
  const [finished, setFinished] = useState('')
  const queryClient = useQueryClient()
  const { sessionId } = useSession()

  const ask = useCallback(
    async (question: string, jobId: string | null, base: number): Promise<AskResult> => {
      const q = question.trim()
      setError(null)
      setFinished('')
      setPending({ question: q, text: '', answer: null, base })
      try {
        const res = await request('/chat/messages', {
          method: 'POST',
          body: JSON.stringify({ question: q, job_id: jobId }),
          headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
        })
        let answer: Answer | null = null
        for await (const { event, data } of readSse(res)) {
          if (event === 'delta') {
            const piece = (data as DeltaEvent).text
            setPending((p) => p && { ...p, text: p.text + piece })
          } else if (event === 'done') {
            answer = data as Answer
          }
        }
        if (!answer) throw cutShort()
        const done = answer
        setPending((p) => p && { ...p, text: done.answer, answer: done })
        // Exactly what the server saved, so the finished answer takes the streamed one's place.
        const added: ChatMessage[] = [
          { role: 'user', text: q, answer: null, note: false },
          { role: 'assistant', text: done.answer, answer: done, note: false },
        ]
        queryClient.setQueryData<ChatHistory>(keys.chat(sessionId), (old) => ({
          messages: [...(old?.messages ?? []), ...added],
        }))
        void queryClient.invalidateQueries({ queryKey: keys.state(sessionId) }) // questions left
        setFinished(done.error ? 'The answer failed.' : 'Answer ready.')
        return done.error ? 'failed' : 'done'
      } catch (e) {
        setPending(null)
        const err = e instanceof ApiError ? e : new ApiError(0, 'internal', INTERNAL)
        setError(err)
        void queryClient.invalidateQueries({ queryKey: keys.chat(sessionId) })
        return err.code === 'rate_limited' ? 'refused' : 'failed'
      }
    },
    [queryClient, sessionId],
  )

  const clearError = useCallback(() => setError(null), [])
  /** The chat now holds the finished question and answer: stop showing the local copy. */
  const settle = useCallback(() => setPending(null), [])
  return { pending, error, finished, ask, clearError, settle }
}
