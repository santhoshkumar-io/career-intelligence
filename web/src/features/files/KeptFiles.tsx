import { Eye, FileText, Trash2 } from 'lucide-react'
import { useState } from 'react'
import type { AppState, KeptFile } from '@/api/types'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { useToast } from '@/components/toast/toast-context'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import type { useFileActions } from '@/features/upload/useFileActions'
import { plural } from '@/lib/format'
import { ReadFilesDrawer } from './ReadFilesDrawer'

type Actions = ReturnType<typeof useFileActions>
type Removing = { kind: 'resume' | 'job'; file: KeptFile }

function Row({
  file,
  what,
  onView,
  onRemove,
}: {
  file: KeptFile
  what: string
  onView: () => void
  onRemove: () => void
}) {
  return (
    <li className="flex items-center gap-3 rounded-lg border border-line px-3 py-2 text-sm">
      <FileText className="size-4 shrink-0 text-muted" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium">{file.label ?? file.name}</p>
        <p className="truncate text-xs text-muted">
          {what} · {file.name} · {plural(file.words, 'word')}
        </p>
      </div>
      <Button size="sm" variant="ghost" onClick={onView} aria-label={`View ${file.name}`}>
        <Eye className="size-4" aria-hidden="true" />
        <span className="max-sm:sr-only">View</span>
      </Button>
      <Button size="sm" variant="ghost" onClick={onRemove} aria-label={`Remove ${file.name}`}>
        <Trash2 className="size-4" aria-hidden="true" />
        <span className="max-sm:sr-only">Remove</span>
      </Button>
    </li>
  )
}

/** The files kept so far, each with View (what was read) and Remove (asks first). */
export function KeptFiles({ state, actions }: { state: AppState; actions: Actions }) {
  const [viewing, setViewing] = useState<KeptFile | null>(null)
  const [removing, setRemoving] = useState<Removing | null>(null)
  const { toast } = useToast()
  if (!state.resume && state.jobs.length === 0) return null
  const mutation = removing?.kind === 'resume' ? actions.removeResume : actions.removeJob

  function confirm() {
    if (!removing) return
    const name = removing.file.label ?? removing.file.name
    const done = (message: string) => ({
      onSuccess: () => toast(message),
      onSettled: () => setRemoving(null),
    })
    if (removing.kind === 'resume') {
      actions.removeResume.mutate(undefined, done('Your resume was removed.'))
    } else {
      actions.removeJob.mutate(removing.file.id, done(`${name} was removed.`))
    }
  }

  return (
    <section aria-labelledby="kept-title" className="flex flex-col gap-2">
      <h2 id="kept-title" className="text-sm font-semibold text-muted">
        Your files
      </h2>
      <ul className="flex flex-col gap-2">
        {state.resume && (
          <Row
            file={state.resume}
            what="Resume"
            onView={() => state.resume && setViewing(state.resume)}
            onRemove={() => state.resume && setRemoving({ kind: 'resume', file: state.resume })}
          />
        )}
        {state.jobs.map((j) => (
          <Row
            key={j.id}
            file={j}
            what="Job post"
            onView={() => setViewing(j)}
            onRemove={() => setRemoving({ kind: 'job', file: j })}
          />
        ))}
      </ul>
      {[actions.removeResume, actions.removeJob]
        .filter((m) => m.error)
        .map((m, i) => (
          <Alert key={i} tone="error" onDismiss={() => m.reset()}>
            {m.error?.message}
          </Alert>
        ))}
      <ReadFilesDrawer file={viewing} onClose={() => setViewing(null)} />
      <ConfirmDialog
        open={removing !== null}
        onOpenChange={(open) => !open && setRemoving(null)}
        title={removing?.kind === 'resume' ? 'Remove your resume?' : 'Remove this job post?'}
        description={
          removing?.kind === 'resume'
            ? 'Your scores and chat will be cleared. Your job posts stay.'
            : `${removing?.file.label ?? removing?.file.name ?? ''} and its score will be removed.`
        }
        confirmLabel="Remove"
        danger
        pending={mutation.isPending}
        onConfirm={confirm}
      />
    </section>
  )
}
