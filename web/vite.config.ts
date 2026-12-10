/// <reference types="vitest/config" />
import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In development the API runs separately (uvicorn on port 8000, or tests/e2e_server.py);
// Vite passes /api through to it, so the browser sees one origin and no CORS is needed.
const API_URL = process.env.API_URL ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': path.resolve(import.meta.dirname, 'src') } },
  server: {
    port: 5173,
    proxy: { '/api': { target: API_URL, changeOrigin: false } },
  },
  // `vite preview` serves the built app (used for Lighthouse) with the same /api pass-through.
  preview: {
    port: 4173,
    proxy: { '/api': { target: API_URL, changeOrigin: false } },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'], // e2e/ is Playwright's
    css: false,
  },
})
