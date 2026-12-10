import { AlertDialog as A } from 'radix-ui'
import { useRef, type ReactNode } from 'react'
import { Button } from './button'

export interface ConfirmDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description: ReactNode
  confirmLabel: string
  cancelLabel?: string
  onConfirm: () => void
  danger?: boolean
  pending?: boolean
}

/**
 * Ask before doing something that can't be undone. Escape and Cancel do nothing.
 * Opened from our own buttons (no Radix Trigger), so it returns focus itself: to the control
 * that opened it, or, when that control is gone (the file was removed), to the main area.
 */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel,
  cancelLabel = 'Cancel',
  onConfirm,
  danger = false,
  pending = false,
}: ConfirmDialogProps) {
  const opener = useRef<HTMLElement | null>(null)
  return (
    <A.Root open={open} onOpenChange={onOpenChange}>
      <A.Portal>
        <A.Overlay className="fixed inset-0 z-40 bg-ink/40" />
        <A.Content
          onOpenAutoFocus={() => {
            opener.current =
              document.activeElement instanceof HTMLElement ? document.activeElement : null
          }}
          onCloseAutoFocus={(e) => {
            e.preventDefault()
            const back = opener.current?.isConnected
              ? opener.current
              : document.getElementById('main')
            back?.focus()
          }}
          className="fixed top-1/2 left-1/2 z-50 flex w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 flex-col gap-3 rounded-[var(--radius-card)] bg-surface p-6 shadow-xl outline-none"
        >
          <A.Title className="text-lg font-semibold">{title}</A.Title>
          <A.Description className="text-sm text-muted">{description}</A.Description>
          <div className="mt-3 flex flex-wrap justify-end gap-2">
            <A.Cancel asChild>
              <Button variant="secondary">{cancelLabel}</Button>
            </A.Cancel>
            <Button variant={danger ? 'danger' : 'primary'} pending={pending} onClick={onConfirm}>
              {confirmLabel}
            </Button>
          </div>
        </A.Content>
      </A.Portal>
    </A.Root>
  )
}
