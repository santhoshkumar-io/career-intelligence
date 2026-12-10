import { setupServer } from 'msw/node'

/** The MSW server for every test; each test adds its own handlers. */
export const server = setupServer()
