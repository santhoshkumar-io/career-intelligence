import { CircleDashed, CircleHelp, CircleX } from 'lucide-react'
import type { ScoreCard } from '@/api/types'
import { Badge } from '@/components/ui/badge'

const KINDS = [
  { key: 'missing', label: 'Missing', tone: 'bad', Icon: CircleX },
  { key: 'partly', label: 'Partly there', tone: 'warn', Icon: CircleDashed },
  { key: 'not_checked', label: 'Not checked', tone: 'neutral', Icon: CircleHelp },
] as const

/** Missing, partly there and not checked skills: each with an icon and a label, not colour
 * alone. */
export function SkillChips({ card }: { card: ScoreCard }) {
  return (
    <dl className="flex flex-col gap-2 text-sm">
      {KINDS.map(({ key, label, tone, Icon }) => {
        const skills = card[key]
        if (key !== 'missing' && skills.length === 0) return null
        return (
          <div key={key} className="flex flex-wrap items-center gap-1.5">
            <dt className="mr-1 font-medium">{label}:</dt>
            {skills.length === 0 ? (
              <dd className="text-muted">nothing</dd>
            ) : (
              skills.map((s) => (
                <dd key={s}>
                  <Badge tone={tone}>
                    <Icon className="size-3" aria-hidden="true" />
                    {s}
                  </Badge>
                </dd>
              ))
            )}
          </div>
        )
      })}
      {card.not_checked.length > 0 && (
        <p className="text-xs text-muted">
          Not checked: the proof line wasn't found in your resume, or proves nothing on its own, so
          these count as missing.
        </p>
      )}
    </dl>
  )
}
