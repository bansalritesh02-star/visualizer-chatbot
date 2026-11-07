import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    hmr: true,
    proxy: {
      '/chat': {
        target: 'http://127.0.0.1:8765',
        ws: true,
        rewriteWsOrigin: true,
      },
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
      '/workspace': {
        target: 'http://127.0.0.1:8765',
      },
    },
    watch: {
      usePolling: true,
      interval: 1000,
    },
  },
  // Vite 8 uses Oxc/Rolldown; set target via build + optimizeDeps.transform
  // instead of the deprecated top-level `esbuild` option.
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
