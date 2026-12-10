import { FileText, X } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import type { Box } from '@/api/types'
import { stageLabel, stageTone, type RowStage } from './stages'

export interface FileRowProps {
  name: string
  box: Box
  sizeBytes?: number
  stage?: RowStage
  problem?: string | null
  onRemove?: () => void
}

/** A chosen file before sending (with Remove), or its live stage while the upload runs. */
export function FileRow({ name, box, sizeBytes, stage, problem, onRemove }: FileRowProps) {
  return (
    <li className="flex items-center gap-3 rounded-lg border border-line bg-surface px-3 py-2 text-sm">
      <FileText className="size-4 shrink-0 text-muted" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium">{name}</p>
        {problem && <p className="text-xs text-bad">{problem}</p>}
      </div>
      {sizeBytes !== undefined && !stage && (
        <span className="text-xs text-muted">{Math.max(1, Math.round(sizeBytes / 1024))} KB</span>
      )}
      {stage && (
        <Badge tone={stageTone(stage)} aria-live="polite">
          {stageLabel(stage, box)}
        </Badge>
      )}
      {onRemove && (
        <button
          type="button"
          onClick={onRemove}
          className="-m-1 cursor-pointer rounded p-1 text-muted hover:text-ink"
          aria-label={`Remove ${name}`}
        >
          <X className="size-4" aria-hidden="true" />
        </button>
      )}
    </li>
  )
}
