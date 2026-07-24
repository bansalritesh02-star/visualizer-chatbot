import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react({ fastRefresh: true })],
  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    hmr: true,
    proxy: {
      '/chat': {
        target: 'ws://127.0.0.1:8765',
        ws: true,
        rewriteWsOrigin: true,
      },
    },
    watch: {
      usePolling: true,
      interval: 1000,
    },
  },
  esbuild: {
    target: 'chrome87',
  },
  optimizeDeps: {
    esbuildOptions: {
      target: 'chrome87',
    },
    rolldownOptions: {
      output: {
        format: 'es',
      },
    },
  },
})
