import type { HTMLAttributes } from 'react'
import { cn } from '@/lib/utils'

export function Card({ className, ...props }: HTMLAttributes<HTMLElement>) {
  return (
    <section
      className={cn('rounded-[var(--radius-card)] border border-line bg-surface p-5', className)}
      {...props}
    />
  )
}
