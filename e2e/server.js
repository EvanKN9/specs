// Playwright owns this wrapper and its child; existing listeners are never stopped.
import { spawn } from 'node:child_process'
import { mkdirSync, readFileSync, appendFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'

const backend = process.argv[2] === 'backend'
const port = backend ? process.env.E2E_BACKEND_PORT || '8000' : process.env.E2E_FRONTEND_PORT || '5173'
const sensitive = Object.entries(process.env).filter(([key, value]) => /PASSWORD|SECRET|TOKEN|KEY|DATABASE_URL|TEST_USER.*EMAIL/i.test(key) && value).map(([, value]) => value)
for (const file of ['backend/.env', '.env.local']) {
  let contents = ''
  try { contents = readFileSync(file, 'utf8') } catch { /* Optional local config. */ }
  for (const line of contents.split(/\r?\n/)) {
    const match = line.match(/^\s*([^#=]+)\s*=\s*(.*?)\s*$/)
    if (match && /PASSWORD|SECRET|TOKEN|KEY|DATABASE_URL/i.test(match[1])) sensitive.push(match[2].replace(/^['"]|['"]$/g, ''))
  }
}
function redact(value) {
  let safe = value
  for (const secret of sensitive.filter(Boolean)) safe = safe.replaceAll(secret, '[REDACTED]')
  return safe.replace(/Bearer\s+\S+/gi, 'Bearer [REDACTED]')
    .replace(/\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b/g, '[REDACTED JWT]')
    .replace(/postgres(?:ql)?(?:\+\w+)?:\/\/[^\s'"]+/gi, '[REDACTED DATABASE URL]')
    .replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi, '[REDACTED EMAIL]')
}
mkdirSync('e2e-artifacts', { recursive: true })
const log = resolve('e2e-artifacts', backend ? 'backend.log' : 'vite.log')
writeFileSync(log, '')
const executable = backend ? resolve('backend/.venv/Scripts/python.exe') : process.execPath
const args = backend
  ? ['-m', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1', '--port', port]
  : ['node_modules/vite/bin/vite.js', '--config', 'e2e/vite.config.js', '--host', '127.0.0.1', '--port', port, '--strictPort']
const child = spawn(executable, args, { cwd: process.cwd(), windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] })
for (const stream of [child.stdout, child.stderr]) {
  let pending = ''
  stream.on('data', (chunk) => {
    pending += chunk.toString()
    const lines = pending.split(/\r?\n/)
    pending = lines.pop()
    for (const line of lines) {
      const safe = `${redact(line)}\n`
      appendFileSync(log, safe)
      process.stdout.write(safe)
    }
  })
  stream.on('end', () => { if (pending) appendFileSync(log, redact(pending)) })
}
child.on('error', () => { console.error('E2E server could not start; check the configured executable.'); process.exitCode = 1 })
child.on('exit', (code) => { process.exitCode = code || 0 })
for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => child.kill())
