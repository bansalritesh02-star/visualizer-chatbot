import path from 'node:path'
import { fileURLToPath } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const rootDir = path.dirname(fileURLToPath(import.meta.url))

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(rootDir, 'src'),
    },
  },
  server: {
    host: '0.0.0.0',
    port: 5174,
    strictPort: true,
    hmr: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8765',
      },
      '/interrupt': {
        target: 'http://127.0.0.1:8765',
      },
      '/permission': {
        target: 'http://127.0.0.1:8765',
      },
      '/resume': {
        target: 'http://127.0.0.1:8765',
      },
      '/health': {
        target: 'http://127.0.0.1:8765',
      },
    },
    watch: {
      usePolling: true,
      interval: 1000,
    },
  },
  build: {
    target: 'chrome87',
  },
  optimizeDeps: {
    rolldownOptions: {
      transform: {
        target: 'chrome87',
      },
    },
  },
})
