/// <reference types="vitest/config" />
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// `npm run dev`: the app on :5173, API calls go to the gateway of the dev stack (`make up`, :8090).
export default defineConfig({
  plugins: [vue()],
  server: {
    proxy: { '/api': process.env.AB_GATEWAY ?? 'http://localhost:8090' },
  },
  build: { target: 'es2022', sourcemap: false },
  test: { environment: 'jsdom', include: ['src/**/*.test.ts'] },
})
