import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { card, emptyState, matches } from '@/test/fixtures'
import { FitCard } from './FitCard'
import { fitRows } from './rows'

const constants = emptyState().constants

describe('FitCard', () => {
  it('shows the total and each part out of its maximum (filled)', async () => {
    const onAsk = vi.fn()
    render(
      <FitCard
        jobId="j1"
        label="Data Engineer at Globex"
        card={card(72.4, { partly: ['Airflow'] })}
        matches={matches}
        error={null}
        constants={constants}
        onAsk={onAsk}
      />,
    )
    expect(screen.getByRole('heading', { name: 'Data Engineer at Globex' })).toBeInTheDocument()
    expect(screen.getByLabelText('Fit score 72.4 out of 100')).toBeInTheDocument()
    expect(screen.getByText('30.0 / 60')).toBeInTheDocument()
    expect(screen.getByText('10.0 / 20')).toBeInTheDocument()
    expect(screen.getByText('12.0 / 20')).toBeInTheDocument()
    expect(screen.getByText('you: 3, 5 needed')).toBeInTheDocument()
    expect(screen.getByText('Missing:').parentElement).toHaveTextContent('Missing:Spark')
    expect(screen.getByText('Partly there:')).toBeInTheDocument()
    // The proof, quoted from the resume.
    await userEvent.click(screen.getByText('Skill by skill, with proof from your resume'))
    expect(screen.getByText('Built pipelines in Python')).toBeVisible()

    await userEvent.click(screen.getByRole('button', { name: 'Ask about this job' }))
    expect(onAsk).toHaveBeenCalledWith('j1')
  })

  it('says "none stated" when the post gives no years, and "nothing" when nothing is missing', () => {
    render(
      <FitCard
        jobId="j1"
        label="X"
        card={card(90, { years_needed: null, missing: [] })}
        matches={[]}
        error={null}
        constants={constants}
      />,
    )
    expect(screen.getByText('you: 3, none stated')).toBeInTheDocument()
    expect(screen.getByText('nothing')).toBeInTheDocument()
  })

  it('shows a failed match with Retry (error)', async () => {
    const onRetry = vi.fn()
    render(
      <FitCard
        jobId="j1"
        label="X"
        card={null}
        matches={[]}
        error="Couldn't match skills for this job post. Try again."
        constants={constants}
        onRetry={onRetry}
      />,
    )
    expect(screen.getByRole('alert')).toHaveTextContent("Couldn't match skills")
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(onRetry).toHaveBeenCalled()
  })

  it('holds its place while matching (loading)', () => {
    render(
      <FitCard jobId="j1" label="X" card={null} matches={[]} error={null} constants={constants} />,
    )
    expect(screen.getByText('Matching skills…')).toBeInTheDocument()
  })
})

describe('fitRows', () => {
  it('sorts best first, failed last, and adds live cards not yet in the state', () => {
    const state = emptyState({
      fit: [
        { job_id: 'a', label: 'A', card: null, matches: [], error: 'failed' },
        { job_id: 'b', label: 'B', card: card(40), matches: [], error: null },
      ],
    })
    const rows = fitRows(state, [
      { job_id: 'b', name: 'b.txt', card: card(99), matches: [] },
      { job_id: 'c', name: 'c.txt', card: card(80), matches: [] },
    ])
    expect(rows.map((r) => r.jobId)).toEqual(['c', 'b', 'a'])
    // The state wins over a live card for the same job.
    expect(rows[1]?.card?.total).toBe(40)
  })
})
