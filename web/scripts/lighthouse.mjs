// Lighthouse accessibility on the built app (dist/), on a phone and a desktop.
// Needs the API running at API_URL (default http://127.0.0.1:8000), e.g. tests/e2e_server.py.
// Usage: npm run lighthouse   (builds first)   Fails below MIN.
import { writeFileSync } from 'node:fs'
import * as chromeLauncher from 'chrome-launcher'
import lighthouse from 'lighthouse'
import desktopConfig from 'lighthouse/core/config/desktop-config.js'
import { preview } from 'vite'

const MIN = 95
const server = await preview({ preview: { port: 4173, strictPort: true } })
const url = 'http://localhost:4173/'
const chrome = await chromeLauncher.launch({ chromeFlags: ['--headless=new'] })
let failed = false
const report = {}
try {
  for (const [name, config] of [
    ['mobile', undefined],
    ['desktop', desktopConfig],
  ]) {
    const result = await lighthouse(
      url,
      { port: chrome.port, onlyCategories: ['accessibility'], output: 'json', logLevel: 'error' },
      config,
    )
    const lhr = result.lhr
    const score = Math.round((lhr.categories.accessibility.score ?? 0) * 100)
    const failing = Object.values(lhr.audits)
      .filter((a) => a.score !== null && a.score < 1 && a.scoreDisplayMode === 'binary')
      .map((a) => a.id)
    report[name] = { score, failing, lighthouse: lhr.lighthouseVersion, fetchTime: lhr.fetchTime }
    console.log(
      `Lighthouse accessibility (${name}): ${score}${failing.length ? `  failing: ${failing.join(', ')}` : ''}`,
    )
    if (score < MIN) failed = true
  }
} finally {
  await chrome.kill()
  await server.close()
}
writeFileSync('lighthouse-report.json', JSON.stringify(report, null, 2) + '\n')
if (failed) {
  console.error(`Below ${MIN}.`)
  process.exit(1)
}
