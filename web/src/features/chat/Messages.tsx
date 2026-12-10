import { AlertCircle } from 'lucide-react'
import type { Answer } from '@/api/types'
import { cn } from '@/lib/utils'
import { AnswerParts } from './AnswerParts'
import { Markdown } from './Markdown'

export function UserMessage({ text }: { text: string }) {
  return (
    <li className="flex justify-end">
      <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-accent px-4 py-2 text-sm whitespace-pre-wrap text-accent-ink">
        <span className="sr-only">You: </span>
        {text}
      </div>
    </li>
  )
}

/** One answer. While it streams, its text grows; when done, the code's parts appear below the
 * same text, so nothing jumps. */
export function AssistantMessage({
  text,
  answer,
  streaming = false,
}: {
  text: string
  answer: Answer | null
  streaming?: boolean
}) {
  const failed = Boolean(answer?.error)
  return (
    <li className="flex">
      <div
        className={cn(
          'flex max-w-[95%] min-w-0 flex-col gap-3 rounded-2xl rounded-bl-sm border px-4 py-3 text-sm',
          failed ? 'border-bad/30 bg-bad-soft' : 'border-line bg-surface',
        )}
        aria-busy={streaming || undefined}
      >
        <span className="sr-only">Answer: </span>
        {answer?.job_label && <p className="text-xs text-muted">About {answer.job_label}</p>}
        <div className={cn('flex gap-2', failed && 'text-bad')}>
          {failed && <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />}
          <div className="min-w-0">
            {text ? <Markdown text={text} /> : <span className="text-muted">Thinking…</span>}
            {streaming && (
              <span
                className="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-accent align-middle"
                aria-hidden="true"
              />
            )}
          </div>
        </div>
        {answer && !failed && <AnswerParts answer={answer} />}
      </div>
    </li>
  )
}

/** A note from the app, such as "X was removed." */
export function ChatNote({ text }: { text: string }) {
  return <li className="text-center text-xs text-muted">{text}</li>
}
