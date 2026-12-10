import type { Box } from '@/api/types'
import { FileRow } from './FileRow'
import type { ProgressRow } from './useUploadFiles'

export interface Chosen {
  file: File
  box: Box
  problem: string | null
}

/** The files chosen for this upload: before sending (removable), or live while it runs. */
export function SelectedFiles({
  chosen,
  rows,
  onRemove,
}: {
  chosen: Chosen[]
  rows: ProgressRow[]
  onRemove: (c: Chosen) => void
}) {
  if (rows.length > 0) {
    return (
      <ul className="flex flex-col gap-2" aria-label="Upload progress">
        {rows.map((r) => (
          <FileRow key={r.key} name={r.name} box={r.box} stage={r.stage} problem={r.message} />
        ))}
      </ul>
    )
  }
  if (chosen.length === 0) return null
  return (
    <ul className="flex flex-col gap-2" aria-label="Files to analyse">
      {chosen.map((c) => (
        <FileRow
          key={`${c.box}-${c.file.name}-${c.file.size}`}
          name={c.file.name}
          box={c.box}
          sizeBytes={c.file.size}
          problem={c.problem}
          onRemove={() => onRemove(c)}
        />
      ))}
    </ul>
  )
}
