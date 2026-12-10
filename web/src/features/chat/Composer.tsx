import { SendHorizontal } from 'lucide-react'
import { useId, type FormEvent, type KeyboardEvent, type Ref } from 'react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

export interface ComposerProps {
  value: string
  onChange: (value: string) => void
  onSend: () => void
  max: number
  disabled: boolean
  busy: boolean
  inputRef?: Ref<HTMLTextAreaElement>
}

/** Enter sends; Shift+Enter adds a line. Shows the count once the question is near the limit. */
export function Composer({
  value,
  onChange,
  onSend,
  max,
  disabled,
  busy,
  inputRef,
}: ComposerProps) {
  const countId = useId()
  const length = value.trim().length
  const near = value.length >= max * 0.9
  const over = value.length > max
  const canSend = !disabled && !busy && length > 0 && !over

  function submit(e?: FormEvent) {
    e?.preventDefault()
    if (canSend) onSend()
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      submit()
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-1">
      <label htmlFor={`${countId}-q`} className="sr-only">
        Your question
      </label>
      <div className="flex items-end gap-2">
        <textarea
          id={`${countId}-q`}
          ref={inputRef}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
          disabled={disabled || busy}
          rows={2}
          placeholder="Ask about fit, skill gaps, experience or interview prep"
          aria-describedby={near ? countId : undefined}
          aria-invalid={over || undefined}
          className={cn(
            'max-h-40 min-h-11 flex-1 resize-y rounded-lg border bg-surface px-3 py-2 text-sm outline-none focus-visible:border-accent disabled:opacity-60',
            over ? 'border-bad' : 'border-line',
          )}
        />
        <Button type="submit" disabled={!canSend} pending={busy} aria-label="Send question">
          <SendHorizontal className="size-4" aria-hidden="true" />
        </Button>
      </div>
      {near && (
        <p id={countId} className={cn('text-right text-xs', over ? 'text-bad' : 'text-muted')}>
          {value.length.toLocaleString('en')} / {max.toLocaleString('en')} characters
          {over && ' (too long to send)'}
        </p>
      )}
    </form>
  )
}
