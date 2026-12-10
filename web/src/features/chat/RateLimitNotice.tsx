import { useEffect, useState } from 'react'
import { Alert } from '@/components/ui/alert'

function clock(seconds: number): string {
  const m = Math.floor(seconds / 60)
  const s = seconds % 60
  return `${m}:${String(s).padStart(2, '0')}`
}

/** The hourly limit was reached: the server's message, and a live countdown. The question
 * stays in the box. */
export function RateLimitNotice({
  message,
  seconds,
  onDone,
}: {
  message: string
  seconds: number
  onDone: () => void
}) {
  const [until] = useState(() => Date.now() + seconds * 1000)
  const [left, setLeft] = useState(seconds)

  useEffect(() => {
    const timer = setInterval(() => {
      const now = Math.max(0, Math.ceil((until - Date.now()) / 1000))
      setLeft(now)
      if (now === 0) onDone()
    }, 1000)
    return () => clearInterval(timer)
  }, [until, onDone])

  return (
    <Alert tone="warning" onDismiss={onDone}>
      <p>{message}</p>
      {/* The ticking clock isn't read out every second. */}
      <p className="text-muted" aria-live="off">
        You can ask again in <span className="tabular-nums">{clock(left)}</span>. Your question is
        still in the box.
      </p>
    </Alert>
  )
}
