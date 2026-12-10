import { Check, CircleDashed, X } from 'lucide-react'
import type { SkillMatch } from '@/api/types'

const VERDICT = {
  yes: { label: 'Yes', Icon: Check, cls: 'text-good' },
  partly: { label: 'Partly', Icon: CircleDashed, cls: 'text-warn' },
  no: { label: 'No', Icon: X, cls: 'text-bad' },
} as const

/** Skill by skill, with the proof line quoted from the resume. Opens on demand. */
export function SkillProofList({ matches }: { matches: SkillMatch[] }) {
  if (matches.length === 0) return null
  return (
    <details className="group text-sm">
      <summary className="cursor-pointer font-medium text-accent">
        Skill by skill, with proof from your resume
      </summary>
      <ul className="mt-2 flex flex-col gap-1.5">
        {matches.map((m) => {
          const v = VERDICT[m.verdict]
          return (
            <li key={`${m.kind}-${m.skill}`} className="flex gap-2">
              <v.Icon className={`mt-0.5 size-4 shrink-0 ${v.cls}`} aria-hidden="true" />
              <span>
                <strong>{v.label}</strong> {m.skill}{' '}
                <span className="text-muted">
                  ({m.kind === 'must' ? 'must-have' : 'nice-to-have'})
                </span>
                {m.not_checked ? (
                  <span className="text-muted"> (not checked: “{m.not_checked}”)</span>
                ) : (
                  m.proof && (
                    <>
                      : <q className="text-muted">{m.proof}</q>
                    </>
                  )
                )}
              </span>
            </li>
          )
        })}
      </ul>
    </details>
  )
}
