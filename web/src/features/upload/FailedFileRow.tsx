import { RefreshCw, Trash2 } from 'lucide-react'
import type { FailedFile } from '@/api/types'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'

export interface FailedFileRowProps {
  file: FailedFile
  onRetry: () => void
  onRemove: () => void
  retrying: boolean
  removing: boolean
}

export function FailedFileRow({ file, onRetry, onRemove, retrying, removing }: FailedFileRowProps) {
  return (
    <Alert
      tone="error"
      action={
        <div className="flex shrink-0 gap-2">
          <Button size="sm" onClick={onRetry} pending={retrying} disabled={removing}>
            <RefreshCw className="size-4" aria-hidden="true" />
            Retry
          </Button>
          <Button
            size="sm"
            variant="secondary"
            onClick={onRemove}
            pending={removing}
            disabled={retrying}
            aria-label={`Remove ${file.name}`}
          >
            <Trash2 className="size-4" aria-hidden="true" />
            Remove
          </Button>
        </div>
      }
    >
      {file.message}
    </Alert>
  )
}
