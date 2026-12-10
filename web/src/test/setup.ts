import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterAll, afterEach, beforeAll } from 'vitest'
import { configureSession } from '@/api/client'
import { sendFormDataAsBytes } from './multipart'
import { server } from './server'

let restoreFetch = () => {}

beforeAll(() => {
  server.listen({ onUnhandledFrame: 'error' })
  restoreFetch = sendFormDataAsBytes()
})
afterEach(() => {
  cleanup()
  server.resetHandlers()
  sessionStorage.clear()
  // No session hooks carry over to the next test (each provider sets its own).
  configureSession({ getId: () => null, onExpired: () => {} })
})
afterAll(() => {
  restoreFetch()
  server.close()
})
