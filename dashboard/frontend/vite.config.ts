import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'node:path'

// Dev: `npm run dev` -> http://localhost:5173, /api va /ws duoc proxy toi FastAPI (VITE_BACKEND, mac dinh 127.0.0.1:8000).
// Build: `npm run build` -> dist/, FastAPI phuc vu tinh tai "/" (khong chay Node tren Pi).
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const backend = env.VITE_BACKEND || 'http://127.0.0.1:8000'
  return {
    plugins: [react()],
    base: '/',
    resolve: { alias: { '@': path.resolve(import.meta.dirname, 'src') } },
    server: {
      port: 5173,
      proxy: {
        '/api': backend,
        '/photos': backend,
        '/ws': { target: backend.replace(/^http/, 'ws'), ws: true },
      },
    },
    build: { outDir: 'dist', chunkSizeWarningLimit: 1200 },
    test: { environment: 'jsdom', setupFiles: ['./src/test-setup.ts'] },
  }
})
