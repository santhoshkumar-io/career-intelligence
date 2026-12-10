import { useRef, useState } from 'react'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { ChatPanel } from '@/features/chat/ChatPanel'
import { KeptFiles } from '@/features/files/KeptFiles'
import { FitList } from '@/features/fit/FitList'
import { fitRows } from '@/features/fit/rows'
import { MobileTabs } from '@/features/layout/MobileTabs'
import { panelId, tabId, type Tab } from '@/features/layout/tabs'
import { SessionExpiredBanner } from '@/features/session/SessionExpiredBanner'
import { FirstRunGuide } from '@/features/start/FirstRunGuide'
import { useAppState } from '@/features/state/useAppState'
import { PendingQuestions } from '@/features/upload/PendingQuestions'
import { UploadPanel } from '@/features/upload/UploadPanel'
import { useFileActions } from '@/features/upload/useFileActions'
import { useUploadFiles } from '@/features/upload/useUploadFiles'
import { cn } from '@/lib/utils'
import { Header } from './Header'

/** Two panels: files and fit on the left, the chat on the right. Below 1024 px they become
 * two tabs; both stay loaded, so switching never loses a typed question or a streaming answer. */
export function App() {
  const state = useAppState()
  const uploader = useUploadFiles()
  const actions = useFileActions()
  // The job the chat is about. "Ask about this job" sets it and moves to the question box.
  const [pickedJob, setPickedJob] = useState<string | null>(null)
  const questionBox = useRef<HTMLTextAreaElement>(null)
  const focusQuestion = () => questionBox.current?.focus()
  const [tab, setTab] = useState<Tab>('fit')

  // "new" badges: something arrived on the tab that isn't showing.
  const cards = state.data
    ? fitRows(state.data, uploader.run.liveCards).filter((r) => r.card).length
    : 0
  const [seenCards, setSeenCards] = useState(0)
  if (tab === 'fit' && seenCards !== cards) setSeenCards(cards)
  const [answers, setAnswers] = useState(0)
  const [seenAnswers, setSeenAnswers] = useState(0)
  if (tab === 'chat' && seenAnswers !== answers) setSeenAnswers(answers)
  const isNew = { fit: cards > seenCards, chat: answers > seenAnswers }

  function ask(jobId: string) {
    setPickedJob(jobId)
    setTab('chat')
    // After the chat tab is showing (on a phone).
    setTimeout(() => {
      questionBox.current?.scrollIntoView?.({ behavior: 'smooth', block: 'center' })
      focusQuestion()
    }, 0)
  }

  const s = state.data
  const firstRun =
    s &&
    !uploader.run.running &&
    !s.resume &&
    !s.pending_resume &&
    s.jobs.length === 0 &&
    s.unsure.length === 0 &&
    s.failed.length === 0

  const panel = (t: Tab) => ({
    id: panelId(t),
    role: 'tabpanel',
    'aria-labelledby': tabId(t),
    className: cn('min-w-0', tab !== t && 'max-lg:hidden'),
  })

  return (
    <div className="min-h-screen bg-bg text-ink">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:rounded focus:bg-surface focus:px-3 focus:py-2"
      >
        Skip to the main content
      </a>
      <Header state={s} busy={uploader.run.running} />
      <MobileTabs tab={tab} onTab={setTab} isNew={isNew} />
      <main
        id="main"
        tabIndex={-1}
        className="outline-none mx-auto grid max-w-7xl gap-6 px-4 py-6 lg:grid-cols-[3fr_2fr]"
      >
        <div {...panel('fit')}>
          <div className="flex flex-col gap-4">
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
            {!s && !state.error && <LoadingPanels />}
            {s && (
              <>
                {firstRun && <FirstRunGuide onTry={uploader.upload} busy={uploader.run.running} />}
                <UploadPanel state={s} uploader={uploader} />
                <PendingQuestions state={s} actions={actions} />
                <KeptFiles state={s} actions={actions} />
                <FitList
                  state={s}
                  liveCards={uploader.run.liveCards}
                  uploading={uploader.run.running}
                  actions={actions}
                  onAsk={ask}
                />
              </>
            )}
          </div>
        </div>
        <div {...panel('chat')}>
          <div className="lg:sticky lg:top-6">
            {s && (
              <ChatPanel
                state={s}
                picked={pickedJob}
                onPick={setPickedJob}
                inputRef={questionBox}
                focusInput={focusQuestion}
                onAnswer={() => setAnswers((n) => n + 1)}
              />
            )}
          </div>
        </div>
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
