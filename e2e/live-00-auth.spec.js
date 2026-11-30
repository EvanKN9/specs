import { expect, test } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import { writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { supabaseTestSettings } from './environment.js'
import { passwordSession, liveApi } from './live-api-helpers.js'

test('LIVE API first: real password grant, strict token verification, protected builds and users row', async ({ baseURL }) => {
  test.setTimeout(180_000)
  if (!process.env.TEST_USER_A_EMAIL || !process.env.TEST_USER_A_PASSWORD) throw new Error('STOP: real test credentials are required; mocks are not permitted.')
  const { url, backend } = supabaseTestSettings()
  const configured = process.env.SUPABASE_URL || backend.SUPABASE_URL
  const audience = process.env.SUPABASE_JWT_AUDIENCE || backend.SUPABASE_JWT_AUDIENCE || 'authenticated'
  expect(Boolean(configured), 'Backend SUPABASE_URL must be configured').toBe(true)
  expect(configured.endsWith('/') || /[\s'"]/.test(configured), 'Backend project URL must have no slash, quotes or spaces').toBe(false)
  expect(configured === url, 'Frontend/backend project URLs must agree').toBe(true)
  expect(audience).toBe('authenticated')
  let jwksResponse
  try { jwksResponse = await fetch(`${configured}/auth/v1/.well-known/jwks.json`, { signal: AbortSignal.timeout(30_000) }) }
  catch { throw new Error('STOP: project JWKS fetch failed; check project signing-key configuration and connectivity.') }
  const jwks = await jwksResponse.json().catch(() => ({}))
  if (!jwksResponse.ok || !jwks.keys?.length) throw new Error('STOP: project JWKS has no usable keys. Configure an asymmetric signing key in Supabase; no shared-secret fallback is allowed.')
  const session = await passwordSession()
  const authenticated = await liveApi(baseURL, session.token, '/builds')
  const anonymous = await liveApi(baseURL, null, '/builds')
  const evidence = {
    backendProjectHost: new URL(configured).host, backendUrlWellFormed: true,
    audience,
    jwksStatus: jwksResponse.status, keyCount: jwks.keys.length, algorithms: [...new Set(jwks.keys.map(key => key.alg))],
    authenticatedBuildsStatus: authenticated.status, anonymousBuildsStatus: anonymous.status,
    authenticatedDetail: authenticated.status === 200 ? 'List returned.' : authenticated.detail,
  }
  await writeFile('e2e-artifacts/real-auth-api.json', JSON.stringify(evidence, null, 2))
  expect(authenticated.status, `Real JWT GET /builds: ${authenticated.detail}; inspect safe backend warning logs if 401`).toBe(200)
  expect(Array.isArray(authenticated.data)).toBe(true)
  expect(anonymous.status).toBe(401)
  let row
  try {
    row = JSON.parse(execFileSync(resolve('backend/.venv/Scripts/python.exe'), ['-m', 'e2e.check_user'], {
      input: JSON.stringify({ user_id: session.userId }), encoding: 'utf8', windowsHide: true,
      stdio: ['pipe', 'pipe', 'pipe'],
    }))
  } catch { throw new Error('Read-only test-user row verification failed; no identity or database configuration was logged.') }
  Object.assign(evidence, row)
  await writeFile('e2e-artifacts/real-auth-api.json', JSON.stringify(evidence, null, 2))
  expect(row.userRowExists).toBe(true)
  expect(row.backendProjectHost).toBe(new URL(url).hostname)
  expect(row.audience).toBe('authenticated')
  expect(row.issuerDerivedCorrectly && row.jwksDerivedCorrectly).toBe(true)
})
