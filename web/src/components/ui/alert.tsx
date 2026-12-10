import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from 'lucide-react'
import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

const TONES = {
  error: { box: 'border-bad/30 bg-bad-soft text-bad', Icon: AlertCircle, label: 'Error' },
  warning: { box: 'border-warn/30 bg-warn-soft text-warn', Icon: AlertTriangle, label: 'Warning' },
  info: { box: 'border-accent/30 bg-accent-soft text-accent', Icon: Info, label: 'Note' },
  success: { box: 'border-good/30 bg-good-soft text-good', Icon: CheckCircle2, label: 'Done' },
} as const

export interface AlertProps {
  tone: keyof typeof TONES
  children: ReactNode
  onDismiss?: () => void
  action?: ReactNode
  className?: string
}

/** A message box. Errors are announced at once; the others politely. */
export function Alert({ tone, children, onDismiss, action, className }: AlertProps) {
  const { box, Icon, label } = TONES[tone]
  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={cn('flex items-start gap-3 rounded-lg border px-4 py-3 text-sm', box, className)}
    >
      <Icon className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      <span className="sr-only">{label}: </span>
      <div className="min-w-0 flex-1 text-ink">{children}</div>
      {action}
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          className="-m-1 cursor-pointer rounded p-1 text-muted hover:text-ink"
          aria-label="Dismiss"
        >
          <X className="size-4" aria-hidden="true" />
        </button>
      )}
    </div>
  )
}
