import { useQuery } from '@tanstack/react-query'
import { getJson } from '@/api/client'
import { keys } from '@/api/keys'
import type { FileText } from '@/api/types'
import { useSession } from '@/features/session/session-context'

/** A kept file's text, fetched only when it's opened. */
export function useFileText(fileId: string | null) {
  const { sessionId } = useSession()
  return useQuery({
    queryKey: keys.fileText(sessionId, fileId ?? ''),
    queryFn: () => getJson<FileText>(`/files/${encodeURIComponent(fileId ?? '')}/text`),
    enabled: sessionId !== null && fileId !== null,
    staleTime: Infinity,
  })
}
