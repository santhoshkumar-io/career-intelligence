import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useState } from 'react'
import { ApiError, INTERNAL, request } from '@/api/client'
import { keys } from '@/api/keys'
import { cutShort, readSse } from '@/api/sse'
import type { Box, ProgressEvent, ScoredEvent, UploadReport, UploadResult } from '@/api/types'
import { useSession } from '@/features/session/session-context'
import { useSetAppState } from '@/features/state/useAppState'
import type { RowStage } from './stages'

export interface ProgressRow {
  key: string
  name: string
  box: Box
  stage: RowStage
  fileId: string | null
  message: string | null
}

export interface UploadRun {
  running: boolean
  rows: ProgressRow[]
  /** Score cards that arrived before the upload finished. */
  liveCards: ScoredEvent[]
  report: UploadReport | null
  error: ApiError | null
}

const IDLE: UploadRun = { running: false, rows: [], liveCards: [], report: null, error: null }

function rowsFor(resume: File | null, jobs: File[]): ProgressRow[] {
  const rows: ProgressRow[] = []
  const add = (f: File, box: Box) =>
    rows.push({
      key: `${box}-${rows.length}`,
      name: f.name,
      box,
      stage: 'sending',
      fileId: null,
      message: null,
    })
  if (resume) add(resume, 'resume')
  jobs.forEach((f) => add(f, 'jobs'))
  return rows
}

/** Apply one progress event: to the row with that file id, or the first row with the same
 * name and box that has no id yet. */
function applyProgress(rows: ProgressRow[], p: ProgressEvent): ProgressRow[] {
  let i = rows.findIndex((r) => r.fileId === p.file_id)
  if (i === -1) i = rows.findIndex((r) => !r.fileId && r.name === p.name && r.box === p.box)
  if (i === -1) return rows // e.g. a job post already kept, matched again against a new resume
  return rows.map((r, j) =>
    j === i ? { ...r, fileId: p.file_id, stage: p.stage, message: p.message ?? null } : r,
  )
}

/** Upload with live progress: each file's stage and each score card as it arrives. */
export function useUploadFiles() {
  const [run, setRun] = useState<UploadRun>(IDLE)
  const setState = useSetAppState()
  const queryClient = useQueryClient()
  const { sessionId } = useSession()

  const upload = useCallback(
    async (resume: File | null, jobs: File[]): Promise<boolean> => {
      setRun({ ...IDLE, running: true, rows: rowsFor(resume, jobs) })
      const form = new FormData()
      if (resume) form.append('resume', resume)
      jobs.forEach((f) => form.append('jobs', f))
      try {
        const res = await request('/files', {
          method: 'POST',
          body: form,
          headers: { Accept: 'text/event-stream' },
        })
        let result: UploadResult | null = null
        for await (const { event, data } of readSse(res)) {
          if (event === 'progress') {
            setRun((r) => ({ ...r, rows: applyProgress(r.rows, data as ProgressEvent) }))
          } else if (event === 'scored') {
            setRun((r) => ({ ...r, liveCards: [...r.liveCards, data as ScoredEvent] }))
          } else if (event === 'done') {
            result = data as UploadResult
          }
        }
        if (!result) throw cutShort()
        setState(result.state)
        void queryClient.invalidateQueries({ queryKey: keys.chat(sessionId) })
        setRun({ ...IDLE, report: result.report })
        return true
      } catch (e) {
        const error = e instanceof ApiError ? e : new ApiError(0, 'internal', INTERNAL)
        setRun({ ...IDLE, error })
        // Something may have been kept before it broke: show what the server has.
        void queryClient.invalidateQueries({ queryKey: keys.state(sessionId) })
        return false
      }
    },
    [queryClient, sessionId, setState],
  )

  const clearMessages = useCallback(() => setRun((r) => ({ ...r, report: null, error: null })), [])

  return { run, upload, clearMessages }
}
