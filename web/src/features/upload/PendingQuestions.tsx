import { HelpCircle } from 'lucide-react'
import { useState } from 'react'
import type { AppState } from '@/api/types'
import { useToast } from '@/components/toast/toast-context'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { FailedFileRow } from './FailedFileRow'
import { ReplaceResumeDialog } from './ReplaceResumeDialog'
import { UnsureFileDialog } from './UnsureFileDialog'
import type { useFileActions } from './useFileActions'

type Actions = ReturnType<typeof useFileActions>

/** What waits on the user: a question about a file (asked in a dialog that opens by itself,
 * and can be put off) and failed files (Retry or Remove). */
export function PendingQuestions({ state, actions }: { state: AppState; actions: Actions }) {
  const [putOff, setPutOff] = useState<Set<string>>(new Set())
  const { toast } = useToast()
  const unsure = state.unsure[0] ?? null
  const replace = state.pending_resume && state.resume ? state.pending_resume : null
  const unsureKey = unsure ? `unsure:${unsure.file.id}` : null
  const replaceKey = replace ? `replace:${replace.id}` : null
  // One dialog at a time: "Is this…?" first, then "Replace…?".
  const current = unsureKey ?? replaceKey
  const later = (key: string | null) => () => key && setPutOff((s) => new Set(s).add(key))
  const reopen = (key: string) =>
    setPutOff((s) => {
      const next = new Set(s)
      next.delete(key)
      return next
    })

  const waiting = [
    ...state.unsure.map((u) => ({
      key: `unsure:${u.file.id}`,
      text: `${u.file.name}: ${u.question}`,
    })),
    ...(replace ? [{ key: `replace:${replace.id}`, text: 'Replace your current resume?' }] : []),
  ].filter((w) => putOff.has(w.key))

  return (
    <>
      {waiting.map((w) => (
        <Alert
          key={w.key}
          tone="info"
          action={
            <Button size="sm" variant="secondary" onClick={() => reopen(w.key)}>
              <HelpCircle className="size-4" aria-hidden="true" />
              Answer
            </Button>
          }
        >
          Waiting for your answer: {w.text}
        </Alert>
      ))}
      {state.failed.map((f) => (
        <FailedFileRow
          key={f.file_id}
          file={f}
          onRetry={() => actions.retryFile.mutate(f.file_id)}
          onRemove={() => actions.dropFailed.mutate(f.file_id)}
          retrying={actions.retryFile.isPending && actions.retryFile.variables === f.file_id}
          removing={actions.dropFailed.isPending && actions.dropFailed.variables === f.file_id}
        />
      ))}
      {[actions.retryFile, actions.dropFailed, actions.answerUnsure, actions.answerReplacement]
        .filter((m) => m.error)
        .map((m, i) => (
          <Alert key={i} tone="error" onDismiss={() => m.reset()}>
            {m.error?.message}
          </Alert>
        ))}
      <UnsureFileDialog
        item={unsure}
        open={current === unsureKey && unsureKey !== null && !putOff.has(unsureKey)}
        onOpenChange={(open) => !open && later(unsureKey)()}
        onAnswer={(keep) =>
          unsure &&
          actions.answerUnsure.mutate(
            { fileId: unsure.file.id, keep },
            {
              onSuccess: () =>
                toast(keep ? `${unsure.file.name} was added.` : `${unsure.file.name} was removed.`),
            },
          )
        }
        pending={actions.answerUnsure.isPending}
      />
      {replace && state.resume && (
        <ReplaceResumeDialog
          open={current === replaceKey && replaceKey !== null && !putOff.has(replaceKey)}
          onOpenChange={(open) => !open && later(replaceKey)()}
          current={state.resume.name}
          next={replace.name}
          onAnswer={(accept) =>
            actions.answerReplacement.mutate(accept, {
              onSuccess: () =>
                toast(
                  accept
                    ? 'Your resume was replaced. The chat starts fresh.'
                    : 'Kept your current resume.',
                ),
            })
          }
          pending={actions.answerReplacement.isPending}
        />
      )}
    </>
  )
}
