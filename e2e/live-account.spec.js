import { expect, test } from '@playwright/test'
import { writeFile } from 'node:fs/promises'
import { journal, privateInput } from './helpers.js'
import { liveApi, passwordSession } from './live-api-helpers.js'

test('LIVE account: real login, guided/manual saves, edit, rename, compare, import, persistence and cleanup', async ({ page, baseURL }) => {
  test.setTimeout(600_000)
  if (!process.env.TEST_USER_A_EMAIL || !process.env.TEST_USER_A_PASSWORD) throw new Error('STOP: real test credentials are required; mocks are not permitted.')
  const session = await passwordSession()
  const baseline = await liveApi(baseURL, session.token, '/builds')
  expect(baseline.status).toBe(200)
  const log = await journal(page, 'live-account')
  const createdIds = new Set()
  const pending = new Set()
  let order = []
  let sessionEstablished = false
  const protectedRequests = []
  const evidence = { realNetworkOnly: true, steps: [], isolation: 'Skipped: second-user credentials not configured.' }
  page.on('request', request => {
    const path = new URL(request.url()).pathname
    if (!path.startsWith('/api/v1/builds') || path === '/api/v1/builds/recommend') return
    protectedRequests.push({ afterSession: sessionEstablished, bearerPresent: Boolean(request.headers().authorization?.startsWith('Bearer ')) })
  })
  page.on('response', response => {
    const path = new URL(response.url()).pathname
    if (path === '/auth/v1/token' && response.ok()) sessionEstablished = true
    if (!path.startsWith('/api/v1/builds') || !response.ok()) return
    const task = (async () => {
      const method = response.request().method()
      if (method === 'DELETE') {
        const id = path.split('/').at(-1)
        createdIds.delete(id)
        order = order.filter(value => value !== id)
      } else {
        const body = await response.json()
        if (path === '/api/v1/builds' && method === 'GET') order = body.map(build => build.id)
        if (path === '/api/v1/builds' && method === 'POST') {
          createdIds.add(body.id)
          if (!order.includes(body.id)) order.push(body.id)
        }
        if (path === '/api/v1/builds/import') for (const build of body.imported) createdIds.add(build.id)
      }
    })()
    pending.add(task)
    task.finally(() => pending.delete(task))
  })
  const step = label => { log.step(label); evidence.steps.push(label) }
  const waitResponse = (path, method) => page.waitForResponse(response => new URL(response.url()).pathname === path && response.request().method() === method, { timeout: 120_000 })
  const settle = async () => { await page.waitForLoadState('networkidle'); await Promise.all([...pending]) }
  const login = async () => {
    await page.getByRole('button', { name: 'Get started', exact: true }).click()
    await privateInput(page, '#auth-email', process.env.TEST_USER_A_EMAIL)
    await privateInput(page, '#auth-password', process.env.TEST_USER_A_PASSWORD)
    const response = waitResponse('/api/v1/builds', 'GET')
    await page.getByRole('button', { name: 'Sign in', exact: true }).click()
    expect((await response).status()).toBe(200)
    await expect(page.getByRole('heading', { name: 'What should the system make easy?' })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Get started', exact: true })).toHaveCount(0)
    await expect(page.locator('#auth-password')).toHaveCount(0)
    await settle()
  }
  const save = async () => {
    const response = waitResponse('/api/v1/builds', 'POST')
    await page.getByRole('button', { name: 'Save build', exact: true }).click()
    const saved = await response
    expect(saved.status()).toBe(201)
    const body = await saved.json()
    createdIds.add(body.id)
    await settle()
    return body
  }
  // Resolve cards by this run's IDs, never by potentially duplicated names.
  const card = async id => {
    await settle()
    expect(createdIds.has(id), 'Only a build created by this run may be edited').toBe(true)
    expect(order.includes(id)).toBe(true)
    await expect(page.locator('.saved-item')).toHaveCount(order.length)
    return page.locator('.saved-item').nth(order.indexOf(id))
  }
  try {
    step('signed-out')
    await page.goto('/')
    await expect(page.getByRole('button', { name: 'Get started', exact: true })).toBeVisible()
    expect(protectedRequests.length).toBe(0)
    step('real-login')
    await login()
    await log.checkpoint('brief')
    step('refresh-session')
    const refreshed = waitResponse('/api/v1/builds', 'GET')
    await page.reload()
    expect((await refreshed).status()).toBe(200)
    await settle()
    await expect(page.locator('#auth-password')).toHaveCount(0)
    step('guided-recommendation-save')
    await page.locator('#budget').fill('1500')
    const recommendation = waitResponse('/api/v1/builds/recommend', 'POST')
    await page.getByRole('button', { name: /Generate recommendation/ }).click()
    expect((await recommendation).status()).toBe(200)
    const parts = (await (await recommendation).json()).selected_components
    await expect(page.locator('.component-row')).toHaveCount(8, { timeout: 120_000 })
    await log.checkpoint('recommendation')
    const guided = await save()
    expect(Object.keys(guided.components).length).toBe(8)
    step('manual-empty-partial-full-all-categories')
    await page.getByRole('button', { name: 'Edit manually' }).click()
    for (let index = 0; index < 8; index += 1) await page.locator('.manual-slot').nth(index).getByRole('button', { name: 'Remove', exact: true }).click()
    await expect(page.getByText('Not selected', { exact: true })).toHaveCount(8)
    await settle()
    await log.checkpoint('manual-empty')
    for (let index = 0; index < 8; index += 1) {
      const slot = page.locator('.manual-slot').nth(index)
      const category = (await slot.locator('small').innerText()).trim().toLowerCase()
      const part = parts.find(item => item.category === (category === 'cooler' ? 'cpu_cooler' : category))
      expect(Boolean(part)).toBe(true)
      await slot.getByRole('button', { name: 'Add', exact: true }).click()
      await expect(page.getByRole('dialog')).toBeVisible()
      await page.locator('.picker-option').filter({ hasText: `${part.manufacturer} ${part.model_name}` }).click()
      if (index === 0) { await settle(); await log.checkpoint('manual-partial') }
    }
    await expect(page.getByText('Not selected', { exact: true })).toHaveCount(0)
    await settle()
    await log.checkpoint('manual-full')
    const manual = await save()
    expect(Object.keys(manual.components).length).toBe(8)
    await page.getByRole('button', { name: /Inspect compatibility/ }).click()
    await log.checkpoint('compatibility')
    await page.getByRole('button', { name: 'Close panel' }).click()
    step('saved-list-rename-open-edit')
    await page.getByRole('button', { name: /My builds/ }).click()
    await log.checkpoint('saved-list')
    const renamed = waitResponse(`/api/v1/builds/${guided.id}`, 'PUT')
    await (await card(guided.id)).getByRole('button', { name: 'Rename', exact: true }).click()
    expect((await renamed).status()).toBe(200)
    await expect((await card(guided.id)).locator('.section-kicker')).toHaveText(`${guided.name} renamed`)
    await (await card(guided.id)).getByRole('button', { name: 'Open', exact: true }).click()
    await expect(page.locator('.component-row')).toHaveCount(8)
    await log.checkpoint('saved-open')
    await page.getByRole('button', { name: 'Edit manually' }).click()
    await page.locator('.manual-slot').first().getByRole('button', { name: 'Remove', exact: true }).click()
    const edited = await save()
    expect(Object.keys(edited.components).length).toBe(7)
    step('compare-two-own-builds')
    await page.getByRole('button', { name: /My builds/ }).click()
    await (await card(guided.id)).getByRole('checkbox').check()
    await (await card(manual.id)).getByRole('checkbox').check()
    await page.getByRole('button', { name: /Compare selected builds/ }).click()
    await log.checkpoint('compare')
    await page.getByRole('button', { name: 'Choose builds' }).click()
    step('delete-cancel-confirm')
    await (await card(edited.id)).getByRole('button', { name: 'Delete', exact: true }).click()
    await log.checkpoint('delete-confirmation')
    await page.getByRole('dialog').getByRole('button', { name: 'Cancel', exact: true }).click()
    expect((await liveApi(baseURL, session.token, `/builds/${edited.id}`)).status).toBe(200)
    await (await card(edited.id)).getByRole('button', { name: 'Delete', exact: true }).click()
    const deleted = waitResponse(`/api/v1/builds/${edited.id}`, 'DELETE')
    await page.getByRole('dialog').getByRole('button', { name: 'Delete build', exact: true }).click()
    expect((await deleted).status()).toBe(204)
    await settle()
    step('device-import-valid-and-invalid')
    await page.evaluate(({ cpu, suffix }) => {
      localStorage.setItem('specs-saved-builds', JSON.stringify([
        { id: `live-valid-${suffix}`, name: 'Live imported build', components: { cpu } },
        { id: `live-invalid-${suffix}`, name: 'Invalid device build', components: { cpu: 'not-a-uuid' } },
      ]))
    }, { cpu: parts.find(part => part.category === 'cpu').id, suffix: Date.now() })
    await page.reload()
    await expect(page.getByRole('dialog')).toContainText('2 builds saved')
    await settle()
    await log.checkpoint('import-prompt')
    const imported = waitResponse('/api/v1/builds/import', 'POST')
    await page.getByRole('button', { name: 'Import', exact: true }).click()
    expect((await imported).status()).toBe(200)
    const result = await (await imported).json()
    for (const build of result.imported) createdIds.add(build.id)
    expect(result.imported.length).toBe(1)
    expect(result.skipped.length).toBe(1)
    await expect(page.getByRole('status')).toContainText('Imported 1 of 2.')
    await settle()
    await log.checkpoint('import-result')
    await page.reload()
    await expect(page.getByRole('dialog')).toContainText('1 build saved')
    await page.getByRole('button', { name: 'Skip', exact: true }).click()
    await settle()
    await page.reload()
    await settle()
    await expect(page.getByRole('dialog')).toHaveCount(0)
    step('sign-out-and-back-in-persistence')
    const signedOut = page.waitForResponse(response => new URL(response.url()).pathname === '/auth/v1/logout' && response.request().method() === 'POST' && response.status() === 204)
    await page.getByRole('button', { name: 'Sign out', exact: true }).click()
    await signedOut
    await expect(page.getByRole('button', { name: 'Get started', exact: true })).toBeVisible()
    await expect(page.locator('.saved-item, .manual-slot')).toHaveCount(0)
    sessionEstablished = false
    await login()
    await page.getByRole('button', { name: /My builds/ }).click()
    await expect((await card(guided.id)).locator('.section-kicker')).toHaveText(`${guided.name} renamed`)
    await card(manual.id)
    await log.checkpoint('persisted-saved-list')
    if (process.env.TEST_USER_B_EMAIL && process.env.TEST_USER_B_PASSWORD) {
      step('cross-user-isolation')
      const other = await passwordSession('B')
      const list = await liveApi(baseURL, other.token, '/builds')
      expect(list.status).toBe(200)
      expect(list.data.some(build => createdIds.has(build.id))).toBe(false)
      log.expectFailure(/"type":"backend-log".*404/)
      for (const method of ['GET', 'PUT', 'DELETE']) {
        const body = method === 'PUT' ? { name: 'Must not change', components: {}, revision: 1 } : undefined
        expect((await liveApi(baseURL, other.token, `/builds/${guided.id}`, { method, body })).status).toBe(404)
      }
      evidence.isolation = 'Passed: hidden from list; GET, PUT and DELETE return 404.'
    }
    expect(protectedRequests.length).toBeGreaterThan(0)
    expect(protectedRequests.every(request => request.afterSession && request.bearerPresent), 'All protected requests must follow session creation and carry a Bearer header').toBe(true)
    const requestsBefore = protectedRequests.length
    await log.checkpoint('final')
    expect(protectedRequests.length, 'No background retry loop while idle').toBe(requestsBefore)
    evidence.protectedRequestsWithSessionAndBearer = true
  } finally {
    await Promise.all([...pending])
    evidence.cleanupCount = createdIds.size
    const failures = []
    for (const id of createdIds) {
      const response = await liveApi(baseURL, session.token, `/builds/${id}`, { method: 'DELETE' })
      if (response.status !== 204) failures.push(response.status)
    }
    evidence.cleanupSucceeded = failures.length === 0
    const remaining = await liveApi(baseURL, session.token, '/builds')
    evidence.cleanupVerified = remaining.status === 200 && remaining.data.every(build => !createdIds.has(build.id))
    evidence.originalBuildsUnchanged = remaining.status === 200 && baseline.data.every(original => remaining.data.some(build => build.id === original.id && build.revision === original.revision && build.name === original.name))
    await writeFile('e2e-artifacts/real-account-summary.json', JSON.stringify(evidence, null, 2))
    expect(failures, 'All builds created by this test must be deleted').toEqual([])
    expect(evidence.cleanupVerified && evidence.originalBuildsUnchanged, 'Cleanup must remove test data and preserve all original builds').toBe(true)
    await log.finish()
  }
})
