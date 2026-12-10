import { Button } from '@/components/ui/button'
import { Dialog } from '@/components/ui/dialog'

export interface ReplaceResumeDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  current: string
  next: string
  onAnswer: (accept: boolean) => void
  pending: boolean
}

export function ReplaceResumeDialog({
  open,
  onOpenChange,
  current,
  next,
  onAnswer,
  pending,
}: ReplaceResumeDialogProps) {
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Replace your current resume?"
      description="Your scores will be worked out again for the new resume, and the chat starts fresh."
      footer={
        <>
          <Button variant="secondary" onClick={() => onAnswer(false)} disabled={pending}>
            No, keep current
          </Button>
          <Button onClick={() => onAnswer(true)} pending={pending}>
            Yes, replace
          </Button>
        </>
      }
    >
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
        <dt className="text-muted">Current</dt>
        <dd className="font-medium break-all">{current}</dd>
        <dt className="text-muted">New</dt>
        <dd className="font-medium break-all">{next}</dd>
      </dl>
    </Dialog>
  )
}
