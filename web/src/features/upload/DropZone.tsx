import { FileUp } from 'lucide-react'
import { useId, useRef, useState, type DragEvent } from 'react'
import { cn } from '@/lib/utils'

export interface DropZoneProps {
  label: string
  hint: string
  multiple?: boolean
  disabled?: boolean
  onFiles: (files: File[]) => void
}

/** Drop files here, or press it to choose them (keyboard: Tab to it, Enter or Space). */
export function DropZone({
  label,
  hint,
  multiple = false,
  disabled = false,
  onFiles,
}: DropZoneProps) {
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const hintId = useId()

  function drop(e: DragEvent) {
    e.preventDefault()
    setOver(false)
    if (disabled) return
    const files = Array.from(e.dataTransfer.files)
    if (files.length) onFiles(multiple ? files : files.slice(0, 1))
  }

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault()
        if (!disabled) setOver(true)
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
    >
      <button
        type="button"
        disabled={disabled}
        onClick={() => input.current?.click()}
        aria-describedby={hintId}
        className={cn(
          'flex w-full cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed px-4 py-6 text-center transition-colors',
          over ? 'border-accent bg-accent-soft' : 'border-line bg-bg hover:border-accent/60',
          disabled && 'cursor-not-allowed opacity-60',
        )}
      >
        <FileUp className="size-6 text-accent" aria-hidden="true" />
        <span className="font-medium">{label}</span>
        <span id={hintId} className="text-xs text-muted">
          {hint}
        </span>
      </button>
      <input
        ref={input}
        type="file"
        className="hidden"
        accept=".pdf,.txt,application/pdf,text/plain"
        multiple={multiple}
        tabIndex={-1}
        aria-hidden="true"
        onChange={(e) => {
          const files = Array.from(e.target.files ?? [])
          if (files.length) onFiles(files)
          e.target.value = '' // the same file can be chosen again
        }}
      />
    </div>
  )
}
