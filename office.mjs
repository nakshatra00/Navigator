import { spawn, spawnSync } from 'node:child_process'
import { existsSync, writeFileSync } from 'node:fs'
import { createServer, request } from 'node:http'
import { hostname, networkInterfaces } from 'node:os'
import { join } from 'node:path'

process.chdir(import.meta.dirname)
const mode = process.argv[2]
const python = process.env.NAVDB_PYTHON || (process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')
function run(command, args, cwd = '.') {
  const child = spawnSync(command, args, {cwd, stdio:'inherit', env:{...process.env, PYTHONPATH:join(process.cwd(),'src'), PYTHONUTF8:'1'}})
  if (child.error) console.error(child.error.message, 'See README-CMD.md for setup.')
  if (child.status !== 0) process.exit(child.status || 1)
}

if (!['setup','database'].includes(mode) && !existsSync('data/amfi.sqlite') && !existsSync('data/nav.sqlite')) {
  console.error('Missing data/amfi.sqlite. Run npm run database, or copy the office transfer folder.')
  process.exit(1)
}
const needsCheck = existsSync('transfer.json') && !existsSync('data/transfer-verified')
if (needsCheck && ['backend','serve','update'].includes(mode)) {
  console.error('Run npm run setup first to verify the transferred data.')
  process.exit(1)
}
if (mode === 'setup') {
  if (!existsSync(python)) run(process.env.NAVDB_SETUP_PYTHON || 'python', ['-m','venv','.venv'])
  const offline = existsSync('reports/office-wheels') ? ['--no-index','--find-links','reports/office-wheels'] : []
  run(python, ['-m','pip','install',...offline,'-r','requirements-lock.txt'])
  if (needsCheck) {
    run(python, ['-m','navdb.transfer','verify'])
    writeFileSync('data/transfer-verified', new Date().toISOString())
  }
  console.log('Setup complete. Next: npm run database if this folder has no data yet, otherwise npm run start.')
} else if (mode === 'serve' || mode === 'start') {
  if (mode === 'start') {
    if (existsSync('server.json') && !existsSync('data/workspace.sqlite')) { console.error('Run "1 Set up NAVigator" first.'); process.exit(1) }
    const answers = () => fetch('http://127.0.0.1:8766/api/security-token').then(r => r.ok, () => false)
    if (await answers()) { console.error('Another NAVigator is already running on this computer. Close its windows first.'); process.exit(1) }
    const backend = spawn(python, ['-m','navdb','serve','--port','8766'], {stdio:'inherit', env:{...process.env, PYTHONPATH:join(process.cwd(),'src'), PYTHONUTF8:'1'}})
    backend.on('error', error => { console.error(error.message); process.exit(1) })
    backend.on('exit', () => { console.error('NAVigator stopped.'); process.exit(1) })
    process.on('exit', () => backend.kill())
    while (!await answers()) await new Promise(done => setTimeout(done, 500))
  }
  if (existsSync('frontend/node_modules/vite/bin/vite.js')) {
    run(process.execPath, ['node_modules/vite/bin/vite.js','build'], 'frontend')
  }
  if (!existsSync('frontend/dist/index.html')) throw Error('Missing frontend build. Run npm --prefix frontend install first.')
  await fetch('http://127.0.0.1:8766/api/security-token').catch(() => {
    console.error('Start npm run backend in another terminal first.')
    process.exit(1)
  })
  const privateIP = ip => /^(127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(ip)
  const hosts = new Set(['localhost:5174','127.0.0.1:5174',hostname().toLowerCase() + ':5174'])
  for (const item of Object.values(networkInterfaces()).flat()) {
    if (item.family === 'IPv4' && privateIP(item.address)) hosts.add(item.address + ':5174')
  }
  // Only proxy the built application. Never expose the Vite development server.
  const server = createServer((req,res) => {
    const {host, origin} = req.headers
    if (!privateIP(req.socket.remoteAddress) || !hosts.has(host) ||
        (origin && origin !== 'http://' + host) || !req.url.startsWith('/')) {
      res.writeHead(403).end()
      return
    }
    const headers = {host:'127.0.0.1:8766'}
    for (const key of ['content-type','content-length','x-navdb-token','x-files','accept']) {
      if (req.headers[key]) headers[key] = req.headers[key]
    }
    if (origin) headers.origin = 'http://127.0.0.1:8766'
    const upstream = request({hostname:'127.0.0.1',port:8766,path:req.url,method:req.method,headers}, response => {
      res.writeHead(response.statusCode,response.headers)
      response.pipe(res)
    })
    upstream.on('error', () => {
      if (!res.headersSent) res.writeHead(502,{'Content-Type':'application/json'})
      res.end(JSON.stringify({error:'Backend unavailable. Start npm run backend.'}))
    })
    req.pipe(upstream)
  })
  server.on('error', error => { console.error(error.message); process.exit(1) })
  server.listen(5174,process.env.NAVDB_LOCAL_ONLY ? '127.0.0.1' : '0.0.0.0', () => {
    for (const host of hosts) {
      if (!process.env.NAVDB_LOCAL_ONLY || host.startsWith('127.')) console.log('NAVigator  http://' + host + '/#updates')
    }
  })
} else if (mode === 'database') {
  run(python,['-m','navdb','amfi-build','--download'])
} else if (mode === 'server') {
  if (existsSync('frontend/node_modules/vite/bin/vite.js')) run(process.execPath, ['node_modules/vite/bin/vite.js','build'], 'frontend')
  run(python,['-m','navdb.transfer','server',process.execPath])
} else if (mode === 'transfer' || mode === 'verify') {
  run(python,['-m','navdb.transfer',mode])
} else if (mode === 'backend' || mode === 'update') {
  run(python,['-m','navdb',...(mode === 'backend' ? ['serve','--port','8766'] : ['update'])])
} else throw Error('Unknown office command')

