// Browser-only test doubles. No fake session is ever sent to the real backend.
import { randomUUID } from 'node:crypto'

export const categories = ['cpu', 'motherboard', 'gpu', 'memory', 'storage', 'psu', 'case', 'cpu_cooler']
export const parts = categories.map((category, index) => ({
  id: `00000000-0000-4000-8000-${String(index + 1).padStart(12, '0')}`,
  category, manufacturer: 'Fixture', model_name: category,
  specifications: { power_w: 30, capacity_w: 750 }, price: '100.00',
  price_is_illustrative: true, currency: 'USD',
}))
export const compatibility = count => ({
  status: count === 8 ? 'compatible' : 'incomplete',
  rules: [{ rule: 'component_selection', status: count === 8 ? 'compatible' : 'incomplete', component_ids: [], explanation: count === 8 ? 'All eight categories are selected.' : 'Select all eight categories.', details: {} }],
})
export const recommendation = {
  selected_components: parts, workload: 'gaming', budget_usd: '1500', estimated_total_price_usd: '800', score: 1,
  scoring_summary: {}, explanations: {}, compatibility: compatibility(8),
}

export async function frontendFixture(page, { livePublic = false } = {}) {
  const builds = []
  const requests = []
  const catalog = [...parts, { ...parts.find(part => part.category === 'gpu'), id: '00000000-0000-4000-8000-000000000009', model_name: 'alternate gpu' }]
  await page.route('**/src/lib/supabase.js*', route => route.fulfill({
    contentType: 'application/javascript',
    body: `
      let listener = () => {};
      let session = sessionStorage.getItem('fixture-signed-out') ? null : {user: {id:'fixture-user',email:'fixture@example.invalid'}, access_token:'public-test-fixture'};
      export const supabaseConfigurationError = null;
      export const supabase = {auth: {
        getSession: async () => ({data: {session}}),
        onAuthStateChange: callback => {listener = callback; return {data:{subscription:{unsubscribe(){}}}}},
        signOut: async () => {session = null; sessionStorage.setItem('fixture-signed-out','true'); listener('SIGNED_OUT',null); return {error:null}},
      }};
    `,
  }))
  const create = data => {
    const build = { ...data, id: randomUUID(), revision: 1, created_at: new Date().toISOString(), updated_at: new Date().toISOString(), components: Object.fromEntries(Object.entries(data.components || {}).map(([category, id]) => [category, catalog.find(part => part.id === id)])) }
    builds.push(build)
    return build
  }
  await page.route('**/api/v1/**', async route => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    const method = request.method()
    requests.push({ path, method })
    if (livePublic && (path.endsWith('/components') || path.includes('/components/') || path.endsWith('/compatibility/check') || path.endsWith('/builds/recommend'))) {
      const headers = { ...request.headers() }
      delete headers.authorization
      return route.fallback({ headers })
    }
    const data = request.postDataJSON()
    const json = (body, status = 200) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })
    if (path.endsWith('/components')) return json({ items: catalog, total: catalog.length, offset: 0, limit: 100 })
    if (path.endsWith('/compatibility/check')) return json(compatibility(data.component_ids.length))
    if (path.endsWith('/builds/recommend')) return json(recommendation)
    if (path.endsWith('/builds/import')) {
      const imported = [], skipped = []
      for (const [index, entry] of data.builds.entries()) {
        if (Object.values(entry.components).every(id => catalog.some(part => part.id === id))) imported.push(create(entry))
        else skipped.push({ index, reason: 'Component not found.' })
      }
      return json({ imported, skipped })
    }
    if (path.endsWith('/builds')) return json(method === 'GET' ? builds : create(data), method === 'GET' ? 200 : 201)
    const index = builds.findIndex(build => build.id === path.split('/').at(-1))
    if (index >= 0 && method === 'DELETE') { builds.splice(index, 1); return route.fulfill({ status: 204 }) }
    if (index >= 0 && method === 'PUT') { builds[index] = { ...builds[index], ...data, components: builds[index].components, revision: data.revision + 1 }; return json(builds[index]) }
    return json({ detail: 'Unexpected fixture request.' }, 500)
  })
  return { builds, requests }
}
