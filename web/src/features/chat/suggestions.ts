import type { AppState, JobForm, KeptFile, ResumeForm } from '@/api/types'

function jobForm(f: KeptFile | undefined): JobForm | null {
  return f?.form && 'must_have' in f.form ? f.form : null
}

function resumeForm(f: KeptFile | null): ResumeForm | null {
  return f?.form && 'skills' in f.form ? f.form : null
}

/** Up to 4 starter questions, one per kind, using the files' own names and skills. */
export function suggestions(state: AppState): string[] {
  const first = state.jobs[0]
  const label = first ? (first.label ?? first.name) : null
  const skill = jobForm(first)?.must_have[0] ?? resumeForm(state.resume)?.skills[0] ?? null
  const out: string[] = []
  if (state.resume && label) out.push(`What skills am I missing for ${label}?`)
  if (state.resume && skill) out.push(`What experience do I have with ${skill}?`)
  if (label) out.push(`How should I prepare for the ${label} interview?`)
  if (state.resume && state.jobs.length >= 2) out.push('Which job fits me best?')
  return out.slice(0, 4)
}
