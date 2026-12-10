import type { AppState } from '@/api/types'
import { StartOverButton } from '@/features/session/StartOverButton'

/** The app name, what's left this hour in plain words, and "Start over". */
export function Header({ state, busy }: { state: AppState | undefined; busy: boolean }) {
  const l = state?.limits
  return (
    <header className="border-b border-line bg-surface">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
        <div>
          <h1 className="text-lg font-semibold">Career Intelligence Assistant</h1>
          <p className="text-sm text-muted">See how your resume fits each job post.</p>
        </div>
        <div className="flex items-center gap-4">
          {l && (
            <p className="text-xs text-muted">
              {l.uploads_left} of {l.uploads_per_hour} files and {l.questions_left} of{' '}
              {l.questions_per_hour} questions left this hour
            </p>
          )}
          <StartOverButton disabled={busy || !state} />
        </div>
      </div>
    </header>
  )
}
