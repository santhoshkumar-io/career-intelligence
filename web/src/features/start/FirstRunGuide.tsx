import { FileText, MessageSquare, Briefcase, Wand2 } from 'lucide-react'
import { useState } from 'react'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { loadSamples } from './samples'

const STEPS = [
  { Icon: FileText, title: 'Add your resume', text: 'A PDF or .txt file.' },
  { Icon: Briefcase, title: 'Add job posts', text: 'Up to 5. Each gets a fit score out of 100.' },
  { Icon: MessageSquare, title: 'Ask', text: 'Gaps, your experience, interview prep.' },
]

/** The first screen: the 3 steps, and a way to see it work without your own files. */
export function FirstRunGuide({
  onTry,
  busy,
}: {
  onTry: (resume: File, jobs: File[]) => Promise<unknown>
  busy: boolean
}) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function trySamples() {
    setLoading(true)
    setError(null)
    try {
      const { resume, jobs } = await loadSamples()
      await onTry(resume, jobs)
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't load the sample files.")
    } finally {
      setLoading(false)
    }
  }

  return (
    <Card aria-labelledby="start-title" className="flex flex-col gap-4">
      <div>
        <h2 id="start-title" className="text-lg font-semibold">
          See how your resume fits each job
        </h2>
        <p className="text-sm text-muted">
          Scores are worked out by code from what is in your files, with quotes as proof.
        </p>
      </div>
      <ol className="grid gap-3 sm:grid-cols-3">
        {STEPS.map(({ Icon, title, text }, i) => (
          <li key={title} className="flex gap-3 rounded-lg border border-line bg-bg p-3">
            <span
              className="flex size-7 shrink-0 items-center justify-center rounded-full bg-accent-soft text-sm font-semibold text-accent"
              aria-hidden="true"
            >
              {i + 1}
            </span>
            <div>
              <p className="flex items-center gap-1.5 font-medium">
                <Icon className="size-4 text-accent" aria-hidden="true" />
                {title}
              </p>
              <p className="text-sm text-muted">{text}</p>
            </div>
          </li>
        ))}
      </ol>
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="secondary" onClick={() => void trySamples()} pending={loading || busy}>
          <Wand2 className="size-4" aria-hidden="true" />
          Try with sample files
        </Button>
        <p className="text-sm text-muted">A sample resume and 3 job posts. No account needed.</p>
      </div>
      {error && <Alert tone="error">{error}</Alert>}
    </Card>
  )
}
