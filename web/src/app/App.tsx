import { useRef, useState } from 'react'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { ChatPanel } from '@/features/chat/ChatPanel'
import { KeptFiles } from '@/features/files/KeptFiles'
import { FitList } from '@/features/fit/FitList'
import { SessionExpiredBanner } from '@/features/session/SessionExpiredBanner'
import { useAppState } from '@/features/state/useAppState'
import { PendingQuestions } from '@/features/upload/PendingQuestions'
import { UploadPanel } from '@/features/upload/UploadPanel'
import { useFileActions } from '@/features/upload/useFileActions'
import { useUploadFiles } from '@/features/upload/useUploadFiles'
import { Header } from './Header'

/** Two panels: files and fit on the left, the chat on the right. */
export function App() {
  const state = useAppState()
  const uploader = useUploadFiles()
  const actions = useFileActions()
  // The job the chat is about. "Ask about this job" sets it and moves to the question box.
  const [pickedJob, setPickedJob] = useState<string | null>(null)
  const questionBox = useRef<HTMLTextAreaElement>(null)
  const focusQuestion = () => questionBox.current?.focus()

  function ask(jobId: string) {
    setPickedJob(jobId)
    questionBox.current?.scrollIntoView?.({ behavior: 'smooth', block: 'center' })
    focusQuestion()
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
        <aside className="min-w-0 lg:sticky lg:top-6 lg:self-start">
          {state.data && (
            <ChatPanel
              state={state.data}
              picked={pickedJob}
              onPick={setPickedJob}
              inputRef={questionBox}
              focusInput={focusQuestion}
            />
          )}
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
