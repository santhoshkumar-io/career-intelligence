import { MessageSquare } from 'lucide-react'
import { useRef, useState } from 'react'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { KeptFiles } from '@/features/files/KeptFiles'
import { FitList } from '@/features/fit/FitList'
import { SessionExpiredBanner } from '@/features/session/SessionExpiredBanner'
import { useAppState } from '@/features/state/useAppState'
import { PendingQuestions } from '@/features/upload/PendingQuestions'
import { UploadPanel } from '@/features/upload/UploadPanel'
import { useFileActions } from '@/features/upload/useFileActions'
import { useUploadFiles } from '@/features/upload/useUploadFiles'
import { Header } from './Header'

/** Two panels: files and fit on the left, the chat on the right (V18). */
export function App() {
  const state = useAppState()
  const uploader = useUploadFiles()
  const actions = useFileActions()
  // "Ask about this job" picks the job the chat is about (the chat itself comes in V18).
  const [pickedJob, setPickedJob] = useState<string | null>(null)
  const chatRef = useRef<HTMLHeadingElement>(null)
  const pickedLabel = state.data?.jobs.find((j) => j.id === pickedJob)?.label ?? null

  function ask(jobId: string) {
    setPickedJob(jobId)
    chatRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'start' })
    chatRef.current?.focus()
  }

  return (
    <div className="min-h-screen bg-bg text-ink">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:rounded focus:bg-surface focus:px-3 focus:py-2"
      >
        Skip to the main content
      </a>
      <Header state={state.data} busy={uploader.run.running} />
      <main id="main" className="mx-auto grid max-w-7xl gap-6 px-4 py-6 lg:grid-cols-[3fr_2fr]">
        <div className="flex min-w-0 flex-col gap-4">
          <SessionExpiredBanner />
          {state.error && (
            <Alert
              tone="error"
              action={
                <Button size="sm" variant="secondary" onClick={() => void state.refetch()}>
                  Try again
                </Button>
              }
            >
              {state.error.message}
            </Alert>
          )}
          {!state.data && !state.error && <LoadingPanels />}
          {state.data && (
            <>
              <UploadPanel state={state.data} uploader={uploader} />
              <PendingQuestions state={state.data} actions={actions} />
              <KeptFiles state={state.data} actions={actions} />
              <FitList
                state={state.data}
                liveCards={uploader.run.liveCards}
                uploading={uploader.run.running}
                actions={actions}
                onAsk={ask}
              />
            </>
          )}
        </div>
        <aside aria-labelledby="chat-title">
          <Card className="flex flex-col gap-2 lg:sticky lg:top-6">
            <h2
              id="chat-title"
              ref={chatRef}
              tabIndex={-1}
              className="flex items-center gap-2 text-lg font-semibold"
            >
              <MessageSquare className="size-5" aria-hidden="true" />
              Chat
            </h2>
            <p className="text-sm text-muted">
              Ask about your gaps, interview prep or which job fits best. Coming in the next step.
            </p>
            <p className="text-sm" aria-live="polite">
              Questions will be about: <strong>{pickedLabel ?? 'all jobs'}</strong>
            </p>
          </Card>
        </aside>
      </main>
    </div>
  )
}

function LoadingPanels() {
  return (
    <div className="flex flex-col gap-4" role="status" aria-label="Loading">
      <Skeleton className="h-56" />
      <Skeleton className="h-40" />
    </div>
  )
}
