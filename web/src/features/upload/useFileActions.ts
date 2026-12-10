import { sendJson } from '@/api/client'
import type { AppState, UploadResult } from '@/api/types'
import { useStateChange } from '@/features/state/useAppState'

const enc = encodeURIComponent

/** Every change that returns the whole state. Each is its own mutation, so each button can
 * show its own pending state. */
export function useFileActions() {
  return {
    retryFile: useStateChange(async (fileId: string) => {
      const got = await sendJson<UploadResult>(`/files/${enc(fileId)}/retry`, 'POST')
      return got.state
    }),
    dropFailed: useStateChange((fileId: string) =>
      sendJson<AppState>(`/files/${enc(fileId)}`, 'DELETE'),
    ),
    answerUnsure: useStateChange((v: { fileId: string; keep: boolean }) =>
      sendJson<AppState>(`/unsure/${enc(v.fileId)}`, 'POST', { keep: v.keep }),
    ),
    answerReplacement: useStateChange((accept: boolean) =>
      sendJson<AppState>('/resume/replacement', 'POST', { accept }),
    ),
    removeResume: useStateChange(() => sendJson<AppState>('/resume', 'DELETE')),
    removeJob: useStateChange((jobId: string) =>
      sendJson<AppState>(`/jobs/${enc(jobId)}`, 'DELETE'),
    ),
    retryMatch: useStateChange((jobId: string) =>
      sendJson<AppState>(`/jobs/${enc(jobId)}/match`, 'POST'),
    ),
  }
}
