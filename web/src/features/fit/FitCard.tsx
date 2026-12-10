import { MessageSquare, RotateCw } from 'lucide-react'
import type { Constants, ScoreCard, SkillMatch } from '@/api/types'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { points } from '@/lib/format'
import { ScoreBreakdown } from './ScoreBreakdown'
import { SkillChips } from './SkillChips'
import { SkillProofList } from './SkillProofList'

export interface FitCardProps {
  jobId: string
  label: string
  card: ScoreCard | null
  matches: SkillMatch[]
  error: string | null
  constants: Constants
  onRetry?: () => void
  retrying?: boolean
  onAsk?: (jobId: string) => void
}

/** One job's fit: the total, its three parts, the skill gaps and the proof. */
export function FitCard(p: FitCardProps) {
  const titleId = `fit-${p.jobId}`
  if (p.error) {
    return (
      <Card aria-labelledby={titleId} className="flex flex-col gap-3">
        <h3 id={titleId} className="font-semibold">
          {p.label}
        </h3>
        <Alert
          tone="error"
          action={
            p.onRetry && (
              <Button size="sm" variant="secondary" onClick={p.onRetry} pending={p.retrying}>
                <RotateCw className="size-4" aria-hidden="true" />
                Retry
              </Button>
            )
          }
        >
          {p.error}
        </Alert>
      </Card>
    )
  }
  if (!p.card) return <FitCardSkeleton label={p.label} />
  const c = p.card
  return (
    <Card aria-labelledby={titleId} className="flex flex-col gap-4">
      <div className="flex items-start justify-between gap-4">
        <h3 id={titleId} className="font-semibold">
          {p.label}
        </h3>
        <p className="text-right" aria-label={`Fit score ${points(c.total)} out of 100`}>
          <span className="text-3xl font-bold tabular-nums">{points(c.total)}</span>
          <span className="text-sm text-muted"> / 100</span>
        </p>
      </div>
      <ScoreBreakdown card={c} c={p.constants} />
      <SkillChips card={c} />
      {c.notes.map((n) => (
        <p key={n} className="text-xs text-muted">
          {n}
        </p>
      ))}
      <SkillProofList matches={p.matches} />
      {p.onAsk && (
        <div className="flex justify-end">
          <Button size="sm" variant="secondary" onClick={() => p.onAsk?.(p.jobId)}>
            <MessageSquare className="size-4" aria-hidden="true" />
            Ask about this job
          </Button>
        </div>
      )}
    </Card>
  )
}

/** Holds the card's place while its match runs. */
export function FitCardSkeleton({ label }: { label: string }) {
  return (
    <Card className="flex flex-col gap-4" aria-busy="true">
      <div className="flex items-start justify-between">
        <h3 className="font-semibold">{label}</h3>
        <Skeleton className="h-9 w-20" />
      </div>
      <span className="sr-only">Matching skills…</span>
      <div className="grid gap-3 sm:grid-cols-3">
        <Skeleton className="h-8" />
        <Skeleton className="h-8" />
        <Skeleton className="h-8" />
      </div>
      <Skeleton className="h-5 w-2/3" />
    </Card>
  )
}
