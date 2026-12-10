import { existsSync } from 'node:fs'
import path from 'node:path'
import { defineConfig } from '@playwright/test'

// End-to-end runs against the real API on fake models (tests/e2e_server.py): no key, no cost.
// PYTHON is the interpreter with the app's packages; by default the project's .venv.
const WIN = process.platform === 'win32'
// Relative to the repo root, where the API runs (cwd '..').
const VENV_PYTHON = path.join('.venv', WIN ? 'Scripts' : 'bin', WIN ? 'python.exe' : 'python')
const PYTHON =
  process.env.PYTHON ??
  (existsSync(path.join(import.meta.dirname, '..', VENV_PYTHON)) ? VENV_PYTHON : 'python')
const API_PORT = 8011
const WEB_PORT = 5174

export default defineConfig({
  testDir: './e2e',
  // One API process holds the sessions and the hourly limits, so runs go one at a time.
  workers: 1,
  fullyParallel: false,
  retries: 0,
  reporter: [['list']],
  timeout: 60_000,
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    channel: 'chrome', // the installed Chrome: no browser download
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'desktop-1280', use: { viewport: { width: 1280, height: 800 } } },
    { name: 'mobile-390', use: { viewport: { width: 390, height: 844 }, hasTouch: true } },
  ],
  webServer: [
    {
      command: `${PYTHON} -m tests.e2e_server ${API_PORT} --slow 0.2 --word-delay 0.02`,
      cwd: '..',
      url: `http://127.0.0.1:${API_PORT}/api/v1/health`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: `npx vite --port ${WEB_PORT} --strictPort --bypass-lock`,
      env: { API_URL: `http://127.0.0.1:${API_PORT}` },
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
})
