import { Sparkles } from 'lucide-react'
import { useState } from 'react'
import type { AppState } from '@/api/types'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { DropZone } from './DropZone'
import { fileProblem, jobSlotsUsed, tooManyJobs } from './precheck'
import { ReportMessages } from './ReportMessages'
import { SelectedFiles, type Chosen } from './SelectedFiles'
import type { useUploadFiles } from './useUploadFiles'

type Uploader = ReturnType<typeof useUploadFiles>

/** Two drop zones (resume; job posts), the chosen files, and one Analyse button. */
export function UploadPanel({ state, uploader }: { state: AppState; uploader: Uploader }) {
  const { run, upload, clearMessages } = uploader
  const c = state.constants
  const [resume, setResume] = useState<File | null>(null)
  const [jobs, setJobs] = useState<File[]>([])

  const chosen: Chosen[] = [
    ...(resume ? [{ file: resume, box: 'resume' as const, problem: fileProblem(resume, c) }] : []),
    ...jobs.map((file) => ({ file, box: 'jobs' as const, problem: fileProblem(file, c) })),
  ]
  const countProblem = tooManyJobs(jobSlotsUsed(state), jobs.length, c.max_job_posts)
  const blocked = chosen.some((x) => x.problem) || countProblem !== null
  const hasResume = state.resume !== null

  async function analyse() {
    clearMessages()
    if (await upload(resume, jobs)) {
      setResume(null)
      setJobs([])
    }
  }

  function remove(x: Chosen) {
    if (x.box === 'resume') setResume(null)
    else setJobs((all) => all.filter((f) => f !== x.file))
  }

  return (
    <Card aria-labelledby="upload-title" className="flex flex-col gap-4">
      <div>
        <h2 id="upload-title" className="text-lg font-semibold">
          Add your files
        </h2>
        <p className="text-sm text-muted">
          PDF or .txt, under {c.max_file_mb} MB each. 1 resume and up to {c.max_job_posts} job
          posts.
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <DropZone
          label={hasResume ? 'Replace your resume' : 'Your resume'}
          hint="Drop a file, or press to choose"
          disabled={run.running}
          onFiles={(files) => setResume(files[0] ?? null)}
        />
        <DropZone
          label="Job posts"
          hint={`Up to ${c.max_job_posts}. Drop files, or press to choose`}
          multiple
          disabled={run.running}
          onFiles={(files) => setJobs((all) => [...all, ...files])}
        />
      </div>
      <SelectedFiles chosen={chosen} rows={run.rows} onRemove={remove} />
      {countProblem && !run.running && <Alert tone="error">{countProblem}</Alert>}
      {run.error && (
        <Alert tone="error" onDismiss={clearMessages}>
          {run.error.message}
        </Alert>
      )}
      <ReportMessages report={run.report} onDismiss={clearMessages} />
      <div className="flex items-center justify-end gap-3">
        {run.running && (
          <span className="text-sm text-muted" role="status">
            Reading and matching your files…
          </span>
        )}
        <Button
          size="lg"
          onClick={() => void analyse()}
          disabled={chosen.length === 0 || blocked}
          pending={run.running}
        >
          <Sparkles className="size-4" aria-hidden="true" />
          Analyse
        </Button>
      </div>
    </Card>
  )
}
