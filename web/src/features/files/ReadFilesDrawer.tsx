import type { KeptFile } from '@/api/types'
import { Alert } from '@/components/ui/alert'
import { Dialog } from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import { plural } from '@/lib/format'
import { FileSummary } from './FileSummary'
import { useFileText } from './useFileText'

/** A side panel with what was read from one file, then its text (plain text, never HTML). */
export function ReadFilesDrawer({ file, onClose }: { file: KeptFile | null; onClose: () => void }) {
  const text = useFileText(file?.id ?? null)
  return (
    <Dialog
      open={file !== null}
      onOpenChange={(open) => !open && onClose()}
      title={file?.name ?? ''}
      description={
        file ? `What we read from this file (${plural(file.words, 'word')}).` : undefined
      }
      side
    >
      {file && <FileSummary file={file} />}
      <div className="flex flex-col gap-2">
        <h4 className="text-sm font-medium">Text</h4>
        {text.isPending && (
          <div className="flex flex-col gap-2" role="status" aria-label="Loading the text">
            <Skeleton className="h-4" />
            <Skeleton className="h-4 w-5/6" />
            <Skeleton className="h-4 w-4/6" />
          </div>
        )}
        {text.error && <Alert tone="error">{text.error.message}</Alert>}
        {text.data && (
          <pre className="max-h-96 overflow-auto rounded-lg border border-line bg-bg p-3 text-xs whitespace-pre-wrap">
            {text.data.text}
          </pre>
        )}
      </div>
    </Dialog>
  )
}
