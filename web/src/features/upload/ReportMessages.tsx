import { Alert } from '@/components/ui/alert'
import type { UploadReport } from '@/api/types'

/** Messages about single files: problems as errors, copies and wrong-box files as warnings. */
export function ReportMessages({
  report,
  onDismiss,
}: {
  report: UploadReport | null
  onDismiss: () => void
}) {
  if (!report) return null
  const errors = [...report.resume, ...report.errors]
  if (errors.length === 0 && report.skipped.length === 0) return null
  return (
    <div className="flex flex-col gap-2">
      {errors.length > 0 && (
        <Alert tone="error" onDismiss={onDismiss}>
          <ul className="flex flex-col gap-1">
            {errors.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </Alert>
      )}
      {report.skipped.length > 0 && (
        <Alert tone="warning" onDismiss={onDismiss}>
          <ul className="flex flex-col gap-1">
            {report.skipped.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </Alert>
      )}
    </div>
  )
}
