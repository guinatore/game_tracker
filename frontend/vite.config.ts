import { execSync } from 'node:child_process'
import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

/*
The commit this build comes from, for the Settings page: "a4722ac", with
"-dirty" when the checkout has uncommitted changes. Read once, when Vite starts.
*/
const BUILD_COMMIT = execSync('git describe --always --dirty').toString().trim()

export default defineConfig({
  plugins: [vue()],
  // Vite replaces __BUILD_COMMIT__ in the code with this string.
  define: { __BUILD_COMMIT__: JSON.stringify(BUILD_COMMIT) },
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  build: {
    // FastAPI serves this folder directly (see backend/main.py).
    outDir: 'dist',
    emptyOutDir: true,
  },
  server: {
    port: 5173,
    // `npm run dev` gives HMR while FastAPI keeps serving the real API on 8000.
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false },
    },
  },
})
