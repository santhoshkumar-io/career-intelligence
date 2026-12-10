/** The files in `samples/`, bundled with the screen (web/public/samples/). */
export const SAMPLE_RESUME = 'sample_resume.pdf'
export const SAMPLE_JOBS = ['job_1_backend.txt', 'job_2_data_engineer.txt', 'job_3_frontend.txt']

async function load(name: string): Promise<File> {
  const res = await fetch(`/samples/${name}`)
  if (!res.ok) throw new Error(`Couldn't load the sample file ${name}.`)
  const type = name.endsWith('.pdf') ? 'application/pdf' : 'text/plain'
  return new File([await res.blob()], name, { type })
}

export async function loadSamples(): Promise<{ resume: File; jobs: File[] }> {
  const [resume, ...jobs] = await Promise.all([SAMPLE_RESUME, ...SAMPLE_JOBS].map(load))
  if (!resume) throw new Error("Couldn't load the sample files.")
  return { resume, jobs }
}
