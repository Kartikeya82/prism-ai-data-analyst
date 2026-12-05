import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

// The build rewrites the entry script and drops `blocking="render"`, which the page transition needs.
const renderBlockingEntry: Plugin = {
  name: 'render-blocking-entry',
  apply: 'build',
  transformIndexHtml: {
    order: 'post',
    handler: (html) => html.replace('<script type="module" crossorigin', '<script type="module" blocking="render" crossorigin'),
  },
}

export default defineConfig({
  plugins: [react(), tailwindcss(), renderBlockingEntry],
})
