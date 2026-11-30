import { expect, test } from '@playwright/test'
import { writeFile } from 'node:fs/promises'

test('live public API works through the Vite proxy; unauthenticated builds stay protected', async ({ request }) => {
  test.setTimeout(180_000)
  const catalog = []
  let total = 1
  for (let offset = 0; offset < total; offset += 100) {
    const response = await request.get(`/api/v1/components?limit=100&offset=${offset}`)
    expect(response.status()).toBe(200)
    const page = await response.json()
    total = page.total
    catalog.push(...page.items)
  }
  expect(catalog).toHaveLength(132)
  expect(Object.fromEntries(Object.entries(catalog.reduce((counts, part) => ({ ...counts, [part.category]: (counts[part.category] || 0) + 1 }), {})).sort())).toEqual({ case: 15, cpu: 30, cpu_cooler: 6, gpu: 25, memory: 13, motherboard: 16, psu: 12, storage: 15 })
  const started = Date.now()
  const recommended = await request.post('/api/v1/builds/recommend', {
    timeout: 120_000,
    data: { budget_usd: 1500, workload: 'gaming', gaming_resolution: '1080p', minimum_storage_gb: 1000, wifi_preference: 'any' },
  })
  expect(recommended.status()).toBe(200)
  const build = await recommended.json()
  expect(build.selected_components).toHaveLength(8)
  const compatibility = await request.post('/api/v1/compatibility/check', { data: { component_ids: build.selected_components.map(part => part.id) } })
  expect(compatibility.status()).toBe(200)
  expect((await compatibility.json()).status).toBe('compatible')
  const protectedResponse = await request.get('/api/v1/builds')
  expect(protectedResponse.status()).toBe(401)
  await writeFile('e2e-artifacts/live-api-diagnostics.json', JSON.stringify({
    catalogParts: catalog.length,
    categories: [...new Set(catalog.map(part => part.category))],
    recommendationStatus: recommended.status(),
    recommendationAndChecksMs: Date.now() - started,
    compatibilityStatus: compatibility.status(),
    unauthenticatedBuildsStatus: protectedResponse.status(),
    expectedBackendWarning: 'auth_401 reason=missing header',
  }, null, 2))
})
