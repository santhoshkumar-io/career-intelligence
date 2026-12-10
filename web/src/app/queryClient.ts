import { QueryClient } from '@tanstack/react-query'
import { ApiError } from '@/api/client'

/** Reads retry once, and never for answers that won't change (4xx). Changes never retry here:
 * the client already retries a busy 409 once. */
export function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: (count, error) =>
          count < 1 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
        refetchOnWindowFocus: false,
        staleTime: 5_000,
      },
      mutations: { retry: false },
    },
  })
}
