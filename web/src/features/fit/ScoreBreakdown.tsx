import type { Constants, ScoreCard } from '@/api/types'
import { points, years } from '@/lib/format'

function Part({
  label,
  got,
  max,
  extra,
}: {
  label: string
  got: number
  max: number
  extra?: string
}) {
  const pct = max > 0 ? Math.min(100, (got / max) * 100) : 0
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-baseline justify-between gap-2 text-sm">
        <span>{label}</span>
        <span className="font-medium tabular-nums">
          {points(got)} / {max}
        </span>
      </div>
      <div className="h-1.5 rounded-full bg-line" aria-hidden="true">
        <div className="h-full rounded-full bg-accent" style={{ width: `${pct}%` }} />
      </div>
      {extra && <p className="text-xs text-muted">{extra}</p>}
    </div>
  )
}

/** The three parts of the score, each out of its maximum. Numbers come from the API. */
export function ScoreBreakdown({ card, c }: { card: ScoreCard; c: Constants }) {
  const needed = card.years_needed ? `${years(card.years_needed)} needed` : 'none stated'
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      <Part label="Must-have skills" got={card.must} max={c.must_points} />
      <Part label="Nice-to-have" got={card.nice} max={c.nice_points} />
      <Part
        label="Years"
        got={card.years_points}
        max={card.years_points_max}
        extra={`you: ${years(card.your_years)}, ${needed}`}
      />
    </div>
  )
}
