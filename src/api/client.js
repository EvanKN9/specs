const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/$/, '')

let tokenProvider = async () => null
let unauthorizedHandler = () => {}

export function setTokenProvider(provider) {
  tokenProvider = typeof provider === 'function' ? provider : async () => null
}

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = typeof handler === 'function' ? handler : () => {}
}

export class ApiError extends Error {
  constructor(message, status = 0, body = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.body = body
  }
}

export async function apiRequest(path, { requiresAuth = false, ...options } = {}) {
  let response
  let token
  try {
    token = await tokenProvider()
  } catch {
    token = null
  }
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers: {
        Accept: 'application/json',
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(options.headers || {}),
      },
    })
  } catch (error) {
    throw new ApiError('The backend is unavailable. Start FastAPI and try again.', 0, error)
  }
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    if (response.status === 401 && token && requiresAuth) unauthorizedHandler()
    const detail = typeof body?.detail === 'string' ? body.detail : body?.detail?.message
    throw new ApiError(detail || `Backend request failed (${response.status}).`, response.status, body)
  }
  return body
}

export async function listAllComponents({ category, pageSize = 100 } = {}) {
  const limit = Math.min(100, Math.max(1, Number(pageSize) || 100))
  const items = []
  const seen = new Set()
  let offset = 0
  let total = null

  for (let page = 0; page < 100; page += 1) {
    const response = await api.listComponents({ category, limit, offset })
    const pageItems = Array.isArray(response?.items) ? response.items : []
    if (Number.isInteger(response?.total) && response.total >= 0) total = response.total
    const countBefore = seen.size
    for (const item of pageItems) {
      if (item?.id && !seen.has(item.id)) {
        seen.add(item.id)
        items.push(item)
      }
    }
    if (!pageItems.length || pageItems.length < limit || (total !== null && offset + pageItems.length >= total)) return { items, total: total ?? items.length }
    if (seen.size === countBefore) throw new ApiError('The backend returned a repeated catalog page.', 0)
    offset += pageItems.length
  }
  throw new ApiError('The backend returned too many catalog pages.', 0)
}

export const api = {
  async listComponents({ category, limit = 100, offset = 0 } = {}) {
    const params = new URLSearchParams({ limit: String(limit) })
    params.set('offset', String(offset))
    if (category && category !== 'all') params.set('category', category === 'cooler' ? 'cpu_cooler' : category)
    return apiRequest(`/components?${params}`)
  },
  listAllComponents,
  getComponent(id) { return apiRequest(`/components/${id}`) },
  recommend(preferences) { return apiRequest('/builds/recommend', { method: 'POST', body: JSON.stringify(preferences) }) },
  advise(prompt) { return apiRequest('/advisor', { method: 'POST', body: JSON.stringify({ prompt }) }) },
  checkCompatibility(componentIds) { return apiRequest('/compatibility/check', { method: 'POST', body: JSON.stringify({ component_ids: componentIds }) }) },
}

export { API_BASE_URL }
