import { hostname } from 'node:os'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// Where the backend runs. For one on another computer: set BACKEND_URL=http://192.168.1.20:9000
const backend = (process.env.BACKEND_URL || 'http://127.0.0.1:9000').replace(/\/+$/, '')

const own = req => 'http://' + req.headers.host
const proxy = { '/api': { target: backend, changeOrigin: true, configure(link) {
  // The backend accepts changes only from its own address, so a page of this website is passed on as that.
  link.on('proxyReq', (out, req) => { if (req.headers.origin === own(req)) out.setHeader('origin', backend) })
  link.on('error', (error, req, res) => {
    if (!res.writeHead) return res.destroy()
    if (!res.headersSent) res.writeHead(502, { 'Content-Type': 'application/json' })
    res.end(JSON.stringify({ error: 'The backend is not running. Start it, then try again.' }))
  })
} } }

// The website is for this computer and the office network only.
const office = /^(::1$|(::ffff:)?(127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.))/
const officeOnly = { name: 'office-only', configurePreviewServer(server) {
  server.middlewares.use((req, res, next) => {
    if (office.test(req.socket.remoteAddress) && (!req.headers.origin || req.headers.origin === own(req))) return next()
    res.writeHead(403).end()
  })
} }

export default defineConfig({
  plugins: [vue(), officeOnly],
  server: { host: '127.0.0.1', port: 9090, strictPort: true, proxy },
  preview: {
    // set NAVDB_LOCAL_ONLY=1 keeps the website to this computer.
    host: process.env.NAVDB_LOCAL_ONLY ? '127.0.0.1' : '0.0.0.0', port: 9090, strictPort: true, proxy, cors: false,
    allowedHosts: [hostname().toLowerCase()],
    headers: { 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
      'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'" },
  },
  build: { target: 'es2022' },
})
