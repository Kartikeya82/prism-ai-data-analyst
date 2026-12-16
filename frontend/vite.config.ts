import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  test: { environment: 'node', include: ['src/**/*.test.{ts,tsx}'] },
  // The backend, run separately. `vite preview` uses the same proxy.
  server: { proxy: Object.fromEntries(['/datasets', '/connections', '/sessions', '/chats', '/models', '/runs', '/sources', '/stream', '/engines', '/api'].map((path) => [path, 'http://127.0.0.1:8000'])) },
})
