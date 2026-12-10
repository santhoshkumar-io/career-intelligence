import { ArrowDown } from 'lucide-react'
import { useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { Button } from '@/components/ui/button'

const NEAR_BOTTOM_PX = 48

/** The thread. It follows new text while the reader is at the bottom; once they scroll up it
 * stays put and offers "Jump to latest". `change` is any value that differs when there is
 * new content. */
export function MessageList({ children, change }: { children: ReactNode; change: string }) {
  const box = useRef<HTMLDivElement>(null)
  const following = useRef(true)
  const [scrolledUp, setScrolledUp] = useState(false)

  useLayoutEffect(() => {
    const el = box.current
    if (el && following.current) el.scrollTop = el.scrollHeight
  }, [change])

  function onScroll() {
    const el = box.current
    if (!el) return
    following.current = el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM_PX
    setScrolledUp(!following.current)
  }

  function jump() {
    const el = box.current
    if (!el) return
    following.current = true
    setScrolledUp(false)
    el.scrollTo?.({ top: el.scrollHeight, behavior: 'smooth' })
  }

  return (
    <div className="relative min-h-0 flex-1">
      <div
        ref={box}
        onScroll={onScroll}
        className="h-full overflow-y-auto px-1 py-2"
        tabIndex={0}
        aria-label="Chat messages"
        role="region"
      >
        <ol className="flex flex-col gap-3">{children}</ol>
      </div>
      {scrolledUp && (
        <Button
          size="sm"
          variant="secondary"
          className="absolute bottom-2 left-1/2 -translate-x-1/2 shadow"
          onClick={jump}
        >
          <ArrowDown className="size-4" aria-hidden="true" />
          Jump to latest
        </Button>
      )}
    </div>
  )
}
