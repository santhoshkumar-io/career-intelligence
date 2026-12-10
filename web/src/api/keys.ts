/** TanStack Query keys. Every key holds the session id, so a new session never sees old data. */
export const keys = {
  state: (sid: string | null) => ['state', sid] as const,
  chat: (sid: string | null) => ['chat', sid] as const,
  fileText: (sid: string | null, fileId: string) => ['fileText', sid, fileId] as const,
}
