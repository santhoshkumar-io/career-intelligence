import type { AppState, ScoredEvent } from '@/api/types'

export interface Row {
  jobId: string
  label: string
  card: ScoredEvent['card'] | null
  matches: ScoredEvent['matches']
  error: string | null
}

/** The rows to show: the server's (the truth), then cards that arrived during an upload and
 * aren't in the state yet. Best first; failed matches last. */
export function fitRows(state: AppState, live: ScoredEvent[]): Row[] {
  const rows: Row[] = state.fit.map((f) => ({
    jobId: f.job_id,
    label: f.label,
    card: f.card,
    matches: f.matches,
    error: f.error,
  }))
  const known = new Set(rows.map((r) => r.jobId))
  for (const s of live) {
    if (known.has(s.job_id)) continue
    known.add(s.job_id)
    rows.push({ jobId: s.job_id, label: s.name, card: s.card, matches: s.matches, error: null })
  }
  const rank = (r: Row) => (r.error ? -2 : r.card ? r.card.total : -1)
  return rows.sort((a, b) => rank(b) - rank(a))
}
