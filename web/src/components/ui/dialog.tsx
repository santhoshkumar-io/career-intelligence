import { X } from 'lucide-react'
import { Dialog as D } from 'radix-ui'
import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

export interface DialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: ReactNode
  children?: ReactNode
  footer?: ReactNode
  /** A panel from the right (a drawer) instead of a centred box. */
  side?: boolean
}

/** Radix Dialog: traps focus, closes on Escape, and returns focus to what opened it. */
export function Dialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  footer,
  side = false,
}: DialogProps) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-40 bg-ink/40 data-[state=open]:animate-in data-[state=open]:fade-in-0" />
        <D.Content
          className={cn(
            'fixed z-50 flex flex-col gap-4 bg-surface shadow-xl outline-none',
            side
              ? 'inset-y-0 right-0 w-full max-w-xl overflow-y-auto p-6 data-[state=open]:animate-in data-[state=open]:slide-in-from-right'
              : 'top-1/2 left-1/2 max-h-[90vh] w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-[var(--radius-card)] p-6 data-[state=open]:animate-in data-[state=open]:zoom-in-95',
          )}
          {...(description ? {} : { 'aria-describedby': undefined })}
        >
          <div className="flex items-start justify-between gap-4">
            <D.Title className="text-lg font-semibold">{title}</D.Title>
            <D.Close
              className="-m-1 cursor-pointer rounded p-1 text-muted hover:text-ink"
              aria-label="Close"
            >
              <X className="size-5" aria-hidden="true" />
            </D.Close>
          </div>
          {description && (
            <D.Description className="text-sm text-muted">{description}</D.Description>
          )}
          {children}
          {footer && <div className="mt-2 flex flex-wrap justify-end gap-2">{footer}</div>}
        </D.Content>
      </D.Portal>
    </D.Root>
  )
}
