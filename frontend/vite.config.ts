import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// The dev server proxies /api to the FastAPI backend (override with API_PROXY_TARGET).
const target = process.env.API_PROXY_TARGET ?? 'http://127.0.0.1:8110'
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    rollupOptions: {
      output: { manualChunks: { recharts: ['recharts'], react: ['react', 'react-dom', 'react-router-dom'] } },
    },
  },
  server: { host: '127.0.0.1', port: 5210, proxy: { '/api': { target, changeOrigin: true } } },
  preview: { host: '127.0.0.1', port: 4210, proxy: { '/api': { target, changeOrigin: true } } },
})
