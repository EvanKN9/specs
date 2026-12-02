import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiRequest, listAllComponents, setTokenProvider, setUnauthorizedHandler } from './client'

afterEach(() => {
  setTokenProvider(null)
  setUnauthorizedHandler(null)
  vi.unstubAllGlobals()
})

describe('apiRequest authentication', () => {
  it('adds a bearer token only when the provider has a session token', async () => {
    const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ ok: true }) })
    vi.stubGlobal('fetch', fetch)
    setTokenProvider(async () => 'session-token')

    await apiRequest('/builds', { requiresAuth: true })

    expect(fetch.mock.calls[0][1].headers.Authorization).toBe('Bearer session-token')
    setTokenProvider(async () => null)
    await apiRequest('/components')
    expect(fetch.mock.calls[1][1].headers.Authorization).toBeUndefined()
  })

  it('notifies the auth boundary after a protected request returns 401', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 401, json: async () => ({ detail: 'Invalid token.' }) }))
    const onUnauthorized = vi.fn()
    setTokenProvider(async () => 'session-token')
    setUnauthorizedHandler(onUnauthorized)

    await expect(apiRequest('/builds', { requiresAuth: true })).rejects.toBeInstanceOf(ApiError)

    expect(onUnauthorized).toHaveBeenCalledOnce()
  })

  it('does not sign the user out after a public request returns 401', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 401, json: async () => ({ detail: 'Unexpected public failure.' }) }))
    const onUnauthorized = vi.fn()
    setTokenProvider(async () => 'session-token')
    setUnauthorizedHandler(onUnauthorized)

    await expect(apiRequest('/components')).rejects.toBeInstanceOf(ApiError)

    expect(onUnauthorized).not.toHaveBeenCalled()
  })
})

describe('listAllComponents', () => {
  it('loads every page once and de-duplicates records', async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ items: [{ id: 'cpu-1' }, { id: 'gpu-1' }], total: 3, offset: 0, limit: 2 }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ items: [{ id: 'gpu-1' }, { id: 'psu-1' }], total: 3, offset: 2, limit: 2 }) })
    vi.stubGlobal('fetch', fetch)

    await expect(listAllComponents({ pageSize: 2 })).resolves.toEqual({ items: [{ id: 'cpu-1' }, { id: 'gpu-1' }, { id: 'psu-1' }], total: 3 })
    expect(fetch.mock.calls.map(([url]) => url)).toEqual(['/api/v1/components?limit=2&offset=0', '/api/v1/components?limit=2&offset=2'])
  })

  it('surfaces a middle-page failure for the catalog Retry UI', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ items: Array.from({ length: 2 }, (_, index) => ({ id: `part-${index}` })), total: 3 }) })
      .mockResolvedValueOnce({ ok: false, status: 503, json: async () => ({ detail: 'Catalog temporarily unavailable.' }) }))

    await expect(listAllComponents({ pageSize: 2 })).rejects.toMatchObject({ message: 'Catalog temporarily unavailable.', status: 503 })
  })
})
