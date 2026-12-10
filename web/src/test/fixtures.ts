/** Test data in the API's own (generated) types. */
import type {
  Answer,
  AppState,
  JobForm,
  KeptFile,
  ResumeForm,
  ScoreCard,
  SkillMatch,
} from '@/api/types'

export const resumeForm: ResumeForm = {
  document_type: 'resume',
  type_reason: 'Has work history and skills.',
  skills: ['Python', 'SQL'],
  jobs: [
    {
      title: 'Data Engineer',
      company: 'Acme',
      start: '2021-01',
      end: 'present',
      summary: 'Built pipelines.',
    },
  ],
  projects: [],
  education: ['BSc Computer Science'],
}

export const jobForm: JobForm = {
  document_type: 'job_post',
  type_reason: 'Lists duties and requirements.',
  title: 'Data Engineer',
  company: 'Globex',
  must_have: ['Python', 'Spark'],
  nice_to_have: ['Airflow'],
  years_needed: 5,
  duties: ['Build pipelines'],
}

export const resume: KeptFile = {
  id: 'r1',
  name: 'resume.pdf',
  words: 420,
  label: null,
  form: resumeForm,
}

export function job(id: string, label: string, name = `${id}.txt`): KeptFile {
  return { id, name, words: 300, label, form: { ...jobForm, title: label } }
}

export function card(total: number, over: Partial<ScoreCard> = {}): ScoreCard {
  return {
    total,
    must: 30,
    nice: 10,
    years_points: 12,
    must_points: 60,
    nice_points: 20,
    years_points_max: 20,
    your_years: 3,
    years_needed: 5,
    missing: ['Spark'],
    partly: [],
    not_checked: [],
    notes: [],
    ...over,
  }
}

export const matches: SkillMatch[] = [
  { skill: 'Python', kind: 'must', verdict: 'yes', proof: 'Built pipelines in Python' },
  { skill: 'Spark', kind: 'must', verdict: 'no', proof: null },
]

export function emptyState(over: Partial<AppState> = {}): AppState {
  return {
    resume: null,
    pending_resume: null,
    jobs: [],
    unsure: [],
    failed: [],
    fit: [],
    removed_jobs: [],
    limits: {
      uploads_left: 30,
      uploads_per_hour: 30,
      questions_left: 100,
      questions_per_hour: 100,
    },
    constants: {
      max_job_posts: 5,
      max_file_mb: 5,
      allowed_types: ['pdf', 'txt'],
      max_words_resume: 3000,
      max_words_job: 2000,
      max_question_chars: 2000,
      must_points: 60,
      nice_points: 20,
      years_points: 20,
    },
    ...over,
  }
}

export function filledState(): AppState {
  const a = job('j1', 'Data Engineer at Globex')
  const b = job('j2', 'Analyst at Initech')
  return emptyState({
    resume,
    jobs: [a, b],
    fit: [
      { job_id: 'j2', label: 'Analyst at Initech', card: card(55), matches, error: null },
      { job_id: 'j1', label: 'Data Engineer at Globex', card: card(72), matches, error: null },
    ],
  })
}

export function answer(over: Partial<Answer> = {}): Answer {
  return {
    answer: 'You have strong Python experience.',
    question_type: 'experience',
    proof_lines: [],
    not_found: false,
    missing: [],
    partly: [],
    table: [],
    not_checked: 0,
    job_id: null,
    job_label: null,
    error: null,
    search_fallback: false,
    ...over,
  }
}
