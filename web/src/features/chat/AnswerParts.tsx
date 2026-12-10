import { CircleDashed, CircleX, Quote } from 'lucide-react'
import type { Answer } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { points } from '@/lib/format'

function SkillLists({ missing, partly }: { missing: string[]; partly: string[] }) {
  const rows = [
    { label: 'Missing', skills: missing, tone: 'bad' as const, Icon: CircleX },
    { label: 'Partly there', skills: partly, tone: 'warn' as const, Icon: CircleDashed },
  ]
  return (
    <dl className="flex flex-col gap-1.5 text-sm">
      {rows.map(({ label, skills, tone, Icon }) => (
        <div key={label} className="flex flex-wrap items-center gap-1.5">
          <dt className="mr-1 font-medium">{label}:</dt>
          {skills.length === 0 ? (
            <dd className="text-muted">nothing</dd>
          ) : (
            skills.map((s) => (
              <dd key={s}>
                <Badge tone={tone}>
                  <Icon className="size-3" aria-hidden="true" />
                  {s}
                </Badge>
              </dd>
            ))
          )}
        </div>
      ))}
    </dl>
  )
}

function cell(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'number') return points(value)
  return typeof value === 'string' ? value : JSON.stringify(value)
}

/** The comparison table: one row per job, read from the score cards by code. */
export function CompareTable({ rows }: { rows: Record<string, unknown>[] }) {
  const first = rows[0]
  if (!first) return null
  const columns = Object.keys(first)
  return (
    <div className="overflow-x-auto rounded-lg border border-line">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">How the jobs compare</caption>
        <thead className="bg-bg text-xs text-muted">
          <tr>
            {columns.map((c) => (
              <th key={c} scope="col" className="px-3 py-2 font-medium whitespace-nowrap">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className="border-t border-line">
              {columns.map((c, j) =>
                j === 0 ? (
                  <th key={c} scope="row" className="min-w-40 px-3 py-2 font-medium">
                    {cell(row[c])}
                  </th>
                ) : (
                  <td key={c} className="px-3 py-2 whitespace-nowrap tabular-nums">
                    {cell(row[c])}
                  </td>
                ),
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ProofQuotes({ lines }: { lines: string[] }) {
  return (
    <div className="text-sm">
      <p className="mb-1 font-medium">From your resume</p>
      <ul className="flex flex-col gap-1">
        {lines.map((line) => (
          <li key={line} className="flex gap-2 text-muted">
            <Quote className="mt-1 size-3 shrink-0" aria-hidden="true" />
            <q>{line}</q>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** What the code adds below the answer: lists, the table, the proof, and what was removed. */
export function AnswerParts({ answer }: { answer: Answer }) {
  const missing = answer.missing ?? []
  const partly = answer.partly ?? []
  const table = answer.table ?? []
  const proof = answer.proof_lines ?? []
  return (
    <>
      {/* For a skill-gaps answer, "Missing: nothing" is itself the answer. */}
      {(missing.length > 0 || partly.length > 0 || answer.question_type === 'skill_gaps') && (
        <SkillLists missing={missing} partly={partly} />
      )}
      {table.length > 0 && <CompareTable rows={table} />}
      {proof.length > 0 && <ProofQuotes lines={proof} />}
      {answer.not_checked > 0 && (
        <p className="text-xs text-muted">
          Not checked: {answer.not_checked} proof line(s) removed, because they weren&apos;t found
          in your resume or proved nothing on their own.
        </p>
      )}
    </>
  )
}
