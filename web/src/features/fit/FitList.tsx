import type { AppState, ScoredEvent } from '@/api/types'
import { fitRows } from './rows'
import { Alert } from '@/components/ui/alert'
import type { useFileActions } from '@/features/upload/useFileActions'
import { FitCard, FitCardSkeleton } from './FitCard'

type Actions = ReturnType<typeof useFileActions>

export interface FitListProps {
  state: AppState
  liveCards: ScoredEvent[]
  uploading: boolean
  actions: Actions
  onAsk?: (jobId: string) => void
}

export function FitList({ state, liveCards, uploading, actions, onAsk }: FitListProps) {
  const rows = fitRows(state, liveCards)
  const hasResume = state.resume !== null
  const hasJobs = state.jobs.length > 0

  let empty: string | null = null
  if (rows.length === 0 && !uploading) {
    if (hasResume && !hasJobs) empty = 'Add a job post to see your fit.'
    else if (!hasResume && hasJobs) empty = 'Add your resume to see your fit.'
    else if (!hasResume) empty = 'Add your resume and a job post to see how well you fit.'
  }

  return (
    <section aria-labelledby="fit-title" className="flex flex-col gap-3">
      <h2 id="fit-title" className="text-lg font-semibold">
        Your fit
      </h2>
      {empty && <p className="text-sm text-muted">{empty}</p>}
      {!uploading && rows.length > 0 && rows.every((r) => r.error) && (
        <Alert tone="error">
          None of the job posts could be matched this time. Press Retry on a card, or try again in a
          minute.
        </Alert>
      )}
      {rows.map((r) => (
        <FitCard
          key={r.jobId}
          jobId={r.jobId}
          label={r.label}
          card={r.card}
          matches={r.matches}
          error={r.error}
          constants={state.constants}
          onRetry={() => actions.retryMatch.mutate(r.jobId)}
          retrying={actions.retryMatch.isPending && actions.retryMatch.variables === r.jobId}
          onAsk={onAsk}
        />
      ))}
      {uploading && rows.length === 0 && <FitCardSkeleton label="Matching skills…" />}
      {actions.retryMatch.error && (
        <Alert tone="error" onDismiss={() => actions.retryMatch.reset()}>
          {actions.retryMatch.error.message}
        </Alert>
      )}
    </section>
  )
}
