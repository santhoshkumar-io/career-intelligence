import type { UnsureFile } from '@/api/types'
import { Button } from '@/components/ui/button'
import { Dialog } from '@/components/ui/dialog'

export interface UnsureFileDialogProps {
  item: UnsureFile | null
  open: boolean
  onOpenChange: (open: boolean) => void
  onAnswer: (keep: boolean) => void
  pending: boolean
}

/** "Is this your resume?" / "Is this a job post?", with GPT's reason, as in v1. */
export function UnsureFileDialog({
  item,
  open,
  onOpenChange,
  onAnswer,
  pending,
}: UnsureFileDialogProps) {
  if (!item) return null
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={item.question}
      description={
        <>
          <span className="font-medium text-ink">{item.file.name}</span>: the word check and GPT
          don&apos;t agree on what this file is.
        </>
      }
      footer={
        <>
          <Button variant="secondary" onClick={() => onAnswer(false)} disabled={pending}>
            No, remove it
          </Button>
          <Button onClick={() => onAnswer(true)} pending={pending}>
            Yes
          </Button>
        </>
      }
    >
      {item.reason && (
        <p className="rounded-lg bg-bg px-3 py-2 text-sm">
          <span className="text-muted">GPT says: </span>
          <em>{item.reason}</em>
        </p>
      )}
    </Dialog>
  )
}
