import { describe, expect, it, vi } from 'vitest'

const apiRequest = vi.hoisted(() => vi.fn())

vi.mock('./client', () => ({ apiRequest }))

import { savedBuildsApi } from './builds'

const component = {
  id: 'component-id',
  category: 'cpu_cooler',
  manufacturer: 'Fixture',
  model_name: 'Cooler',
  specifications: {},
}

const response = {
  id: 'build-id',
  name: 'Saved build',
  revision: 1,
  components: { cpu_cooler: component },
  created_at: '2026-01-01T00:00:00+00:00',
  updated_at: '2026-01-01T00:00:00+00:00',
}

describe('savedBuildsApi', () => {
  it('lists and creates mapped server-backed builds', async () => {
    apiRequest.mockResolvedValueOnce([response]).mockResolvedValueOnce(response)

    const listed = await savedBuildsApi.list()
    const created = await savedBuildsApi.create({ name: 'Draft', components: { cooler: 'component-id' } }, 'Saved build')

    expect(listed[0].components.cooler).toBe('component-id')
    expect(created.name).toBe('Saved build')
    expect(apiRequest).toHaveBeenNthCalledWith(1, '/builds', { requiresAuth: true })
    expect(apiRequest.mock.calls[1][0]).toBe('/builds')
  })

  it('deletes the selected server build', async () => {
    apiRequest.mockResolvedValue(null)

    await savedBuildsApi.remove('build-id')

    expect(apiRequest).toHaveBeenCalledWith('/builds/build-id', { requiresAuth: true, method: 'DELETE' })
  })
})
