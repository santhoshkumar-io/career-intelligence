import type { KeyboardEvent } from 'react'
import { cn } from '@/lib/utils'
import { panelId, tabId, type Tab } from './tabs'

const TABS: { id: Tab; label: string }[] = [
  { id: 'fit', label: 'Your fit' },
  { id: 'chat', label: 'Chat' },
]

/** Below 1024 px: "Your fit" and "Chat" as tabs (arrow keys move between them), with a "new"
 * badge on the other tab when something arrives there. Hidden on wide screens. */
export function MobileTabs({
  tab,
  onTab,
  isNew,
}: {
  tab: Tab
  onTab: (t: Tab) => void
  isNew: Record<Tab, boolean>
}) {
  function onKeyDown(e: KeyboardEvent) {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
    e.preventDefault()
    const other: Tab = tab === 'fit' ? 'chat' : 'fit'
    onTab(other)
    document.getElementById(tabId(other))?.focus()
  }

  return (
    <div
      role="tablist"
      aria-label="Sections"
      onKeyDown={onKeyDown}
      className="sticky top-0 z-30 flex border-b border-line bg-surface lg:hidden"
    >
      {TABS.map(({ id, label }) => {
        const selected = tab === id
        return (
          <button
            key={id}
            id={tabId(id)}
            type="button"
            role="tab"
            aria-selected={selected}
            aria-controls={panelId(id)}
            tabIndex={selected ? 0 : -1}
            onClick={() => onTab(id)}
            className={cn(
              'flex flex-1 cursor-pointer items-center justify-center gap-2 border-b-2 px-4 py-3 text-sm font-medium',
              selected ? 'border-accent text-accent' : 'border-transparent text-muted',
            )}
          >
            {label}
            {isNew[id] && !selected && (
              <>
                <span
                  className="rounded-full bg-accent px-1.5 py-0.5 text-xs text-accent-ink"
                  aria-hidden="true"
                >
                  new
                </span>
                <span className="sr-only">, something new</span>
              </>
            )}
          </button>
        )
      })}
    </div>
  )
}
