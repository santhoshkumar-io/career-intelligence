/** Quick checks in the browser, for instant feedback. The server stays the judge: its
 * messages are shown as they come. The wording follows the server's. */
import type { AppState } from '@/api/types'

type Constants = AppState['constants']

export function fileProblem(file: File, c: Constants): string | null {
  const ext = file.name.split('.').pop()?.toLowerCase() ?? ''
  if (!c.allowed_types.includes(ext)) return `${file.name}: only PDF or .txt files`
  if (file.size === 0) return `${file.name}: the file is empty`
  if (file.size > c.max_file_mb * 1024 * 1024) {
    return `${file.name}: must be under ${c.max_file_mb} MB`
  }
  return null
}

/** Job post slots already used: kept, waiting on a question, or waiting on Retry. */
export function jobSlotsUsed(state: AppState): number {
  return (
    state.jobs.length +
    state.unsure.filter((u) => u.box === 'jobs').length +
    state.failed.filter((f) => f.box === 'jobs').length
  )
}

export function tooManyJobs(have: number, adding: number, max: number): string | null {
  if (have + adding <= max) return null
  const extra = have + adding - max
  const start = `Up to ${max} job posts.`
  const end = `Remove ${extra} to continue.`
  return have
    ? `${start} You have ${have} already and added ${adding}. ${end}`
    : `${start} You added ${adding}. ${end}`
}
