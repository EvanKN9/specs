import { supabaseTestSettings } from './environment.js'
import { safeText } from './helpers.js'

export async function passwordSession(user = 'A') {
  const email = process.env[`TEST_USER_${user}_EMAIL`]
  const password = process.env[`TEST_USER_${user}_PASSWORD`]
  if (!email || !password) throw new Error(`Test user ${user} credentials are unavailable.`)
  const { url, key } = supabaseTestSettings()
  let response
  try {
    response = await fetch(`${url}/auth/v1/token?grant_type=password`, {
      method: 'POST', headers: { apikey: key, 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }), signal: AbortSignal.timeout(30_000),
    })
  } catch { throw new Error('Supabase password-grant request could not connect.') }
  const body = await response.json().catch(() => ({}))
  if (!response.ok || !body.access_token || !body.user?.id) throw new Error(`Supabase password grant failed (${response.status}): ${safeText(body.error_description || body.msg || 'No usable access token returned.')}`)
  return { token: body.access_token, userId: body.user.id }
}

export async function liveApi(baseURL, token, path, { method = 'GET', body } = {}) {
  let response
  try {
    response = await fetch(`${baseURL}/api/v1${path}`, {
      method, headers: { Accept: 'application/json', 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }), signal: AbortSignal.timeout(120_000),
    })
  } catch { throw new Error(`Local API ${method} ${path.split('?')[0]} could not connect or timed out.`) }
  const data = response.status === 204 ? null : await response.json().catch(() => null)
  return { status: response.status, data, detail: safeText(typeof data?.detail === 'string' ? data.detail : 'No error detail.') }
}
