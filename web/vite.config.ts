/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The Python server (server/, port 8443) serves the API and, in production, this app's dist/.
// In development `npm run dev` proxies /api and /ws to it (HTTPS since story A1: its mkcert
// certificate is not checked on this loopback hop). 127.0.0.1, not localhost (CLAUDE.md).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      '/api': { target: 'https://127.0.0.1:8443', secure: false },
      '/ws': { target: 'wss://127.0.0.1:8443', ws: true, secure: false },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test-setup.ts'],
  },
})
