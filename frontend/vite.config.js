import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: { port: 9090, strictPort: true, proxy: { '/api': { target: 'http://127.0.0.1:9000', changeOrigin: true } } },
  build: { target: 'es2022' },
})
