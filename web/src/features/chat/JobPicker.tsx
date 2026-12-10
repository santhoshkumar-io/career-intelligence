import { useId } from 'react'
import type { KeptFile } from '@/api/types'

/** Which job the questions are about. Changing it never clears the chat. */
export function JobPicker({
  jobs,
  value,
  onChange,
  disabled,
}: {
  jobs: KeptFile[]
  value: string | null
  onChange: (jobId: string | null) => void
  disabled?: boolean
}) {
  const id = useId()
  if (jobs.length === 0) return null
  return (
    <div className="flex items-center gap-2 text-sm">
      <label htmlFor={id} className="text-muted">
        Which job?
      </label>
      <select
        id={id}
        value={value ?? ''}
        onChange={(e) => onChange(e.target.value || null)}
        disabled={disabled}
        className="min-w-0 flex-1 rounded-lg border border-line bg-surface px-2 py-1.5"
      >
        <option value="">All jobs</option>
        {jobs.map((j) => (
          <option key={j.id} value={j.id}>
            {j.label ?? j.name}
          </option>
        ))}
      </select>
    </div>
  )
}
