import { spawn, spawnSync } from 'node:child_process'
import { existsSync } from 'node:fs'
import { createServer, request } from 'node:http'
import { hostname, networkInterfaces } from 'node:os'
import { join } from 'node:path'

process.chdir(import.meta.dirname)
const mode = process.argv[2]
const venv = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'
const python = process.env.NAVDB_PYTHON || (existsSync(venv) ? venv : 'python')
function run(command, args, cwd = '.') {
  const child = spawnSync(command, args, {cwd, stdio:'inherit', env:{...process.env, PYTHONPATH:join(process.cwd(),'src'), PYTHONUTF8:'1'}})
  if (child.error) console.error(child.error.message, 'See README.md.')
  if (child.status !== 0) process.exit(child.status || 1)
}

if (!existsSync('data/amfi.sqlite') && !existsSync('data/nav.sqlite')) {
  console.error('There is no data in this folder yet. Copy data\\amfi.sqlite from another PC, or run: python download_database.py')
  process.exit(1)
}
if (mode === 'serve' || mode === 'start') {
  if (mode === 'start') {
    if (existsSync('server.json') && !existsSync('data/workspace.sqlite')) { console.error('Run "1 Set up NAVigator" first.'); process.exit(1) }
    const answers = () => fetch('http://127.0.0.1:9000/api/security-token').then(r => r.ok, () => false)
    if (await answers()) { console.error('Another NAVigator is already running on this computer. Close its windows first.'); process.exit(1) }
    const backend = spawn(python, ['-m','navdb','serve','--port','9000'], {stdio:'inherit', env:{...process.env, PYTHONPATH:join(process.cwd(),'src'), PYTHONUTF8:'1'}})
    backend.on('error', error => { console.error(error.message); process.exit(1) })
    backend.on('exit', () => { console.error('NAVigator stopped.'); process.exit(1) })
    process.on('exit', () => backend.kill())
    while (!await answers()) await new Promise(done => setTimeout(done, 500))
  }
  const vite = 'frontend/node_modules/vite/bin/vite.js'
  // A fresh clone has neither the website nor what builds it, so the first run fetches that with npm.
  if (!existsSync(vite) && !existsSync('frontend/dist/index.html') && process.env.npm_execpath) {
    console.log('First run: installing what the website needs. This needs internet and is done once.')
    run(process.execPath, [process.env.npm_execpath,'install','--no-package-lock','--no-audit','--no-fund'], 'frontend')
  }
  if (existsSync(vite)) run(process.execPath, ['node_modules/vite/bin/vite.js','build'], 'frontend')
  if (!existsSync('frontend/dist/index.html')) throw Error('Missing frontend build. Run npm --prefix frontend install first.')
  const ready = () => fetch('http://127.0.0.1:9000/api/security-token').then(r => r.ok, () => false)
  if (!await ready()) {
    console.log('Waiting for the backend. Start it in another window: python -m uvicorn main:app --port 9000')
    while (!await ready()) await new Promise(done => setTimeout(done, 1000))
  }
  const privateIP = ip => /^(127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(ip)
  const hosts = new Set(['localhost:9090','127.0.0.1:9090',hostname().toLowerCase() + ':9090'])
  for (const item of Object.values(networkInterfaces()).flat()) {
    if (item.family === 'IPv4' && privateIP(item.address)) hosts.add(item.address + ':9090')
  }
  // Only proxy the built application. Never expose the Vite development server.
  const server = createServer((req,res) => {
    const {host, origin} = req.headers
    if (!privateIP(req.socket.remoteAddress) || !hosts.has(host) ||
        (origin && origin !== 'http://' + host) || !req.url.startsWith('/')) {
      res.writeHead(403).end()
      return
    }
    const headers = {host:'127.0.0.1:9000','x-shared-site':'1'}
    for (const key of ['content-type','content-length','x-navdb-token','x-files','accept']) {
      if (req.headers[key]) headers[key] = req.headers[key]
    }
    if (origin) headers.origin = 'http://127.0.0.1:9000'
    const upstream = request({hostname:'127.0.0.1',port:9000,path:req.url,method:req.method,headers}, response => {
      res.writeHead(response.statusCode,response.headers)
      response.pipe(res)
    })
    upstream.on('error', () => {
      if (!res.headersSent) res.writeHead(502,{'Content-Type':'application/json'})
      res.end(JSON.stringify({error:'Backend unavailable. Start it with: python -m uvicorn main:app --port 9000'}))
    })
    req.pipe(upstream)
  })
  server.on('error', error => { console.error(error.message); process.exit(1) })
  server.listen(9090,process.env.NAVDB_LOCAL_ONLY ? '127.0.0.1' : '0.0.0.0', () => {
    for (const host of hosts) {
      if (!process.env.NAVDB_LOCAL_ONLY || host.startsWith('127.')) console.log('NAVigator  http://' + host + '/#updates')
    }
  })
} else if (mode === 'server') {
  if (existsSync('frontend/node_modules/vite/bin/vite.js')) run(process.execPath, ['node_modules/vite/bin/vite.js','build'], 'frontend')
  run(python,['-m','navdb.transfer','server',process.execPath])
} else throw Error('Unknown office command')

