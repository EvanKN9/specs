import { execFileSync } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'
import { parseEnv } from 'node:util'

export function readEnvironmentFile(path) {
  return existsSync(path) ? parseEnv(readFileSync(path, 'utf8')) : {}
}

export function loadTestCredentials() {
  const path = 'e2e/.env.local'
  if (!existsSync(path)) return
  try { execFileSync('git', ['check-ignore', '--quiet', '--', path], { stdio: 'ignore', windowsHide: true }) }
  catch { throw new Error('Refusing to read e2e/.env.local because git does not ignore it.') }
  const values = readEnvironmentFile(path)
  for (const key of ['TEST_USER_A_EMAIL', 'TEST_USER_A_PASSWORD', 'TEST_USER_B_EMAIL', 'TEST_USER_B_PASSWORD']) {
    if (!process.env[key] && values[key]) process.env[key] = values[key]
  }
}

export function supabaseTestSettings() {
  const frontend = readEnvironmentFile('.env.local')
  const backend = readEnvironmentFile('backend/.env')
  const url = process.env.VITE_SUPABASE_URL || frontend.VITE_SUPABASE_URL
  const key = process.env.VITE_SUPABASE_PUBLISHABLE_KEY || frontend.VITE_SUPABASE_PUBLISHABLE_KEY
  if (!url || !key || key.startsWith('sb_secret_')) throw new Error('A configured Supabase URL and publishable key are required.')
  if (!key.startsWith('sb_publishable_')) {
    let role
    try { role = JSON.parse(Buffer.from(key.split('.')[1], 'base64url').toString('utf8')).role } catch { /* Reject unknown key formats. */ }
    if (role !== 'anon') throw new Error('Refusing to use a non-publishable Supabase key for live tests.')
  }
  return { url: url.replace(/\/$/, ''), key, backend, frontend }
}
