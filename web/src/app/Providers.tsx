import { QueryClientProvider } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { ToastProvider } from '@/components/toast/ToastProvider'
import { SessionProvider } from '@/features/session/SessionProvider'
import { ErrorBoundary } from './ErrorBoundary'
import { makeQueryClient } from './queryClient'

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(makeQueryClient)
  return (
    <ErrorBoundary>
      <QueryClientProvider client={client}>
        <ToastProvider>
          <SessionProvider>{children}</SessionProvider>
        </ToastProvider>
      </QueryClientProvider>
    </ErrorBoundary>
  )
}
