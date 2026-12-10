import type { JobForm, KeptFile, ResumeForm } from '@/api/types'
import { years } from '@/lib/format'

function List({ title, items, none }: { title: string; items: string[]; none: string }) {
  return (
    <div>
      <h4 className="font-medium">{title}</h4>
      {items.length === 0 ? (
        <p className="text-muted">{none}</p>
      ) : (
        <ul className="list-disc pl-5">
          {items.map((x, i) => (
            <li key={i}>{x}</li>
          ))}
        </ul>
      )}
    </div>
  )
}

function isJob(form: ResumeForm | JobForm): form is JobForm {
  return 'must_have' in form
}

export function ResumeSummary({ form }: { form: ResumeForm }) {
  return (
    <div className="flex flex-col gap-3 text-sm">
      <p>
        <span className="font-medium">Skills: </span>
        {form.skills.join(', ') || <span className="text-muted">none found</span>}
      </p>
      <List
        title="Jobs"
        none="None found"
        items={form.jobs.map(
          (j) => `${j.title ?? ''}${j.company ? ` at ${j.company}` : ''} (${j.start} – ${j.end})`,
        )}
      />
      {form.projects.length > 0 && (
        <List
          title="Projects"
          none=""
          items={form.projects.map((p) => `${p.name}: ${p.summary}`)}
        />
      )}
      <List title="Education" none="None found" items={form.education} />
    </div>
  )
}

export function JobSummary({ form }: { form: JobForm }) {
  return (
    <div className="flex flex-col gap-3 text-sm">
      <p className="font-medium">
        {form.title ?? 'Untitled role'} at {form.company ?? 'company not named'}
      </p>
      <p>
        <span className="font-medium">Years needed: </span>
        {form.years_needed !== null ? years(form.years_needed) : 'not stated'}
      </p>
      <List title="Must have" none="None listed" items={form.must_have} />
      <List title="Nice to have" none="None listed" items={form.nice_to_have} />
      <List title="Duties" none="None listed" items={form.duties} />
    </div>
  )
}

/** What was read from a file: the resume or job post form. */
export function FileSummary({ file }: { file: KeptFile }) {
  if (!file.form) return null
  return isJob(file.form) ? <JobSummary form={file.form} /> : <ResumeSummary form={file.form} />
}
