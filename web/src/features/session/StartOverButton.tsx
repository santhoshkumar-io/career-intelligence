import { RotateCcw } from 'lucide-react'
import { useState } from 'react'
import { useToast } from '@/components/toast/toast-context'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { Button } from '@/components/ui/button'
import { useSession } from './session-context'

export function StartOverButton({ disabled = false }: { disabled?: boolean }) {
  const { startOver } = useSession()
  const [open, setOpen] = useState(false)
  const [pending, setPending] = useState(false)
  const { toast } = useToast()

  async function confirm() {
    setPending(true)
    try {
      await startOver()
      setOpen(false)
      toast('Everything was cleared. You can start again.')
    } finally {
      setPending(false)
    }
  }

  return (
    <>
      <Button variant="secondary" size="sm" onClick={() => setOpen(true)} disabled={disabled}>
        <RotateCcw className="size-4" aria-hidden="true" />
        Start over
      </Button>
      <ConfirmDialog
        open={open}
        onOpenChange={setOpen}
        title="Start over?"
        description="This clears your resume, job posts, scores and chat."
        confirmLabel="Start over"
        danger
        pending={pending}
        onConfirm={() => void confirm()}
      />
    </>
  )
}
