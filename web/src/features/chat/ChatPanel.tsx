import { MessageSquare } from 'lucide-react'
import { useState, type Ref } from 'react'
import type { AppState } from '@/api/types'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { Composer } from './Composer'
import { JobPicker } from './JobPicker'
import { MessageList } from './MessageList'
import { AssistantMessage, ChatNote, UserMessage } from './Messages'
import { RateLimitNotice } from './RateLimitNotice'
import { suggestions } from './suggestions'
import { useAskQuestion } from './useAskQuestion'
import { useChat } from './useChat'

export interface ChatPanelProps {
  state: AppState
  picked: string | null
  onPick: (jobId: string | null) => void
  inputRef?: Ref<HTMLTextAreaElement>
  focusInput?: () => void
  /** Called when an answer arrives (for the "new" badge on a phone). */
  onAnswer?: () => void
}

/** Ask about the files: the thread, the job picker and the question box. */
export function ChatPanel({
  state,
  picked,
  onPick,
  inputRef,
  focusInput,
  onAnswer,
}: ChatPanelProps) {
  const chat = useChat()
  const { pending, error, finished, ask, clearError, settle } = useAskQuestion()
  const [draft, setDraft] = useState('')
  const messages = chat.data?.messages ?? []
  const hasFiles = state.resume !== null || state.jobs.length > 0
  const pickedId = state.jobs.some((j) => j.id === picked) ? picked : null
  const streaming = pending !== null && pending.answer === null
  // The streamed question and answer show until the chat itself holds them: no gap, no copy.
  // Then the local copy is dropped (during render, so it can't show again if the chat is
  // later cleared by a new resume).
  const saved = pending?.answer != null && messages.length >= pending.base + 2
  if (saved) settle()
  const showPending = pending !== null && !saved

  async function send(question: string) {
    if (!question.trim() || streaming) return
    setDraft('')
    const result = await ask(question, pickedId, messages.length)
    if (result !== 'refused') onAnswer?.()
    if (result !== 'done') setDraft(question) // nothing is lost: ask again when ready
    setTimeout(() => focusInput?.(), 0) // once the box is enabled again
  }

  const starters = hasFiles && messages.length === 0 && !pending ? suggestions(state) : []

  return (
    <Card aria-labelledby="chat-title" className="flex h-[min(80vh,760px)] flex-col gap-3 p-4">
      <div className="flex flex-col gap-2">
        <h2 id="chat-title" className="flex items-center gap-2 text-lg font-semibold">
          <MessageSquare className="size-5" aria-hidden="true" />
          Chat
        </h2>
        <JobPicker jobs={state.jobs} value={pickedId} onChange={onPick} disabled={streaming} />
      </div>

      {chat.isPending && hasFiles ? (
        <div className="flex flex-1 flex-col gap-3" role="status" aria-label="Loading the chat">
          <Skeleton className="h-10 w-2/3 self-end" />
          <Skeleton className="h-24 w-5/6" />
        </div>
      ) : (
        <MessageList
          change={`${messages.length}|${pending?.text.length ?? 0}|${pending?.answer ? 1 : 0}|${starters.length}`}
        >
          {!hasFiles && (
            <li className="flex flex-col gap-2 py-6 text-center text-sm text-muted">
              <p className="font-medium text-ink">Upload your resume or a job post to start.</p>
              <p>
                Then ask what skills you&apos;re missing, what experience you have, how to prepare
                for an interview, or which job fits best. Answers use only your files, with quotes
                from your resume.
              </p>
            </li>
          )}
          {starters.length > 0 && (
            <li className="flex flex-col gap-2 py-2">
              <p className="text-sm text-muted">Try one of these:</p>
              <ul className="flex flex-wrap gap-2">
                {starters.map((s) => (
                  <li key={s}>
                    <Button
                      size="sm"
                      variant="secondary"
                      className="h-auto py-1.5 text-left"
                      onClick={() => void send(s)}
                    >
                      {s}
                    </Button>
                  </li>
                ))}
              </ul>
            </li>
          )}
          {messages.map((m, i) =>
            m.note ? (
              <ChatNote key={i} text={m.text} />
            ) : m.role === 'user' ? (
              <UserMessage key={i} text={m.text} />
            ) : (
              <AssistantMessage key={i} text={m.text} answer={m.answer} />
            ),
          )}
          {showPending && (
            <>
              <UserMessage text={pending.question} />
              <AssistantMessage text={pending.text} answer={pending.answer} streaming={streaming} />
            </>
          )}
        </MessageList>
      )}

      {chat.error && (
        <Alert
          tone="error"
          action={
            <Button size="sm" variant="secondary" onClick={() => void chat.refetch()}>
              Try again
            </Button>
          }
        >
          {chat.error.message}
        </Alert>
      )}
      {error?.code === 'rate_limited' ? (
        <RateLimitNotice
          key={error.message}
          message={error.message}
          seconds={error.retryAfter ?? 60}
          onDone={clearError}
        />
      ) : (
        error && (
          <Alert tone="error" onDismiss={clearError}>
            {error.message}
          </Alert>
        )
      )}
      <Composer
        value={draft}
        onChange={setDraft}
        onSend={() => void send(draft)}
        max={state.constants.max_question_chars}
        disabled={!hasFiles}
        busy={streaming}
        inputRef={inputRef}
      />
      <p className="sr-only" role="status">
        {finished}
      </p>
    </Card>
  )
}
