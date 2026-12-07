import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    // The backend is only reached through this proxy, so no CORS and no API keys in the browser.
    // '^/api/' (regex), not '/api': a plain prefix would also proxy the /api-explorer page itself
    proxy: { '^/api/': { target: process.env.REPOLENS_API_URL ?? 'http://127.0.0.1:8000', timeout: 0, proxyTimeout: 0 } },
  },
})
