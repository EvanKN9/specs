import { expect, test } from '@playwright/test'
import { frontendFixture, parts } from './frontend-fixture.js'
import { journal } from './helpers.js'

test.describe('frontend browser flows with mocked account and API (no live authentication)', () => {
  test.setTimeout(180_000)

  test('guided save, refresh, saved edit, compare, delete and sign out', async ({ page }) => {
    const fixture = await frontendFixture(page)
    const log = await journal(page, 'frontend-guided')
    try {
      await page.goto('/')
      await expect(page.getByRole('heading', { name: 'What should the system make easy?' })).toBeVisible()
      await expect(page.getByRole('button', { name: 'Get started', exact: true })).toHaveCount(0)
      await log.checkpoint('brief')
      await page.reload()
      await expect(page.getByRole('heading', { name: 'What should the system make easy?' })).toBeVisible()
      await page.locator('#budget').fill('400')
      await expect(page.getByText('Enter at least $500.')).toBeVisible()
      await page.locator('#budget').fill('1500')
      await page.getByRole('button', { name: /Generate recommendation/ }).click()
      await expect(page.locator('.component-row')).toHaveCount(8)
      await log.checkpoint('recommendation')
      await page.getByRole('button', { name: 'Save build', exact: true }).click()
      await expect.poll(() => fixture.builds.length).toBe(1)
      await page.getByRole('button', { name: /My builds/ }).click()
      await log.checkpoint('saved-list')
      await page.getByRole('button', { name: 'Rename', exact: true }).click()
      await expect(page.locator('.saved-item')).toContainText('Recommended build renamed')
      await page.getByRole('button', { name: 'Duplicate', exact: true }).click()
      await expect(page.locator('.saved-item')).toHaveCount(2)
      await page.locator('.saved-item input[type=checkbox]').nth(0).check()
      await page.locator('.saved-item input[type=checkbox]').nth(1).check()
      await page.getByRole('button', { name: /Compare selected builds/ }).click()
      await log.checkpoint('compare')
      await page.getByRole('button', { name: 'Choose builds' }).click()
      await page.getByRole('button', { name: 'Open', exact: true }).first().click()
      await expect(page.locator('.component-row')).toHaveCount(8)
      await log.checkpoint('saved-open')
      await page.getByRole('button', { name: 'Edit manually' }).click()
      await page.locator('.manual-slot').first().getByRole('button', { name: 'Remove' }).click()
      await expect(page.getByText('Not selected', { exact: true })).toHaveCount(1)
      await page.getByRole('button', { name: /My builds/ }).click()
      await page.getByRole('button', { name: 'Delete', exact: true }).first().click()
      await log.checkpoint('delete-confirmation')
      await page.getByRole('dialog').getByRole('button', { name: 'Cancel', exact: true }).focus()
      await page.keyboard.press('Tab')
      await expect(page.getByRole('button', { name: 'Close panel' })).toBeFocused()
      await page.keyboard.press('Shift+Tab')
      await expect(page.getByRole('button', { name: 'Cancel', exact: true })).toBeFocused()
      await page.getByRole('button', { name: 'Cancel', exact: true }).click()
      await expect(page.locator('.saved-item')).toHaveCount(2)
      for (let remaining = 2; remaining > 0; remaining -= 1) {
        await page.getByRole('button', { name: 'Delete', exact: true }).first().click()
        await page.getByRole('dialog').getByRole('button', { name: 'Delete build', exact: true }).click()
        await expect(page.locator('.saved-item')).toHaveCount(remaining - 1)
      }
      await log.checkpoint('saved-empty')
      await page.setViewportSize({ width: 390, height: 844 })
      await page.getByRole('button', { name: 'Sign out', exact: true }).click()
      await expect(page.getByRole('button', { name: 'Get started' })).toBeVisible()
      await expect(page.locator('.manual-slot')).toHaveCount(0)
    } finally { await log.finish() }
  })

  test('manual empty, partial, full and every category including compatibility panels', async ({ page }) => {
    const fixture = await frontendFixture(page)
    const log = await journal(page, 'frontend-manual')
    try {
      await page.goto('/')
      await page.getByRole('button', { name: 'Manual builder', exact: true }).click()
      await expect(page.locator('.manual-slot')).toHaveCount(8)
      await log.checkpoint('empty')
      await page.getByRole('button', { name: 'Save build', exact: true }).click()
      await expect.poll(() => fixture.builds.length).toBe(1)
      await page.getByRole('button', { name: /Inspect compatibility/ }).click()
      await expect(page.getByRole('dialog')).toBeVisible()
      await log.checkpoint('empty-compatibility')
      await page.getByRole('button', { name: 'Close panel' }).click()
      for (let index = 0; index < 8; index += 1) {
        await page.locator('.manual-slot').nth(index).getByRole('button', { name: 'Add', exact: true }).click()
        await log.checkpoint(`picker-${index}`)
        await page.locator('.picker-option').first().click()
        if (index === 0) {
          await log.checkpoint('partial')
          await page.getByRole('button', { name: 'Save build', exact: true }).click()
          await expect.poll(() => fixture.builds.length).toBe(2)
        }
      }
      await expect(page.getByText('Not selected', { exact: true })).toHaveCount(0)
      await log.checkpoint('full')
      await page.getByRole('button', { name: 'Save build', exact: true }).click()
      await expect.poll(() => fixture.builds.length).toBe(3)
      await page.getByRole('button', { name: /Inspect compatibility/ }).click()
      await log.checkpoint('full-compatibility')
      await page.keyboard.press('Escape')
      await page.getByRole('button', { name: /My builds/ }).click()
      await page.getByRole('button', { name: 'Open', exact: true }).first().click()
      await log.checkpoint('open-empty-build')
    } finally { await log.finish() }
  })

  test('device import, skip and malformed JSON', async ({ page }) => {
    await frontendFixture(page)
    const log = await journal(page, 'frontend-import')
    const reload = async () => {
      await page.waitForLoadState('networkidle')
      await page.reload()
      await page.waitForLoadState('networkidle')
    }
    try {
      await page.goto('/')
      // Reloading before the initial fixture requests settle produces ERR_ABORTED noise.
      await page.waitForLoadState('networkidle')
      await page.evaluate((partId) => {
        localStorage.setItem('specs-saved-builds', JSON.stringify([
          { id: 'fixture-import-valid', name: 'Device build', components: { cpu: partId } },
          { id: 'fixture-import-invalid', name: 'Invalid device build', components: { cpu: 'not-a-uuid' } },
        ]))
      }, parts[0].id)
      await reload()
      await log.checkpoint('prompt')
      await page.getByRole('button', { name: 'Import', exact: true }).click()
      await expect(page.getByRole('status')).toContainText('Imported 1 of 2.')
      await log.checkpoint('result')
      await reload()
      await expect(page.getByRole('dialog')).toContainText('1 build saved')
      await page.getByRole('button', { name: 'Skip', exact: true }).click()
      await reload()
      await expect(page.getByRole('dialog')).toHaveCount(0)
      await page.evaluate(() => { localStorage.clear(); localStorage.setItem('specs-saved-builds', '{bad JSON') })
      await reload()
      await expect(page.getByRole('heading', { name: 'What should the system make easy?' })).toBeVisible()
      await expect(page.getByRole('dialog')).toHaveCount(0)
      await log.checkpoint('malformed')
    } finally { await log.finish() }
  })

  test('catalog network failure, saved 500, saved loading, retry and expired session', async ({ page }) => {
    const fixture = await frontendFixture(page)
    const log = await journal(page, 'frontend-errors')
    log.expectFailure(/ERR_FAILED|Failed to fetch|Backend fixture unavailable|Session fixture expired|"type":"console-error".*(?:500|401)/)
    try {
      let catalogDown = true
      let savedDown = true
      await page.route('**/api/v1/components?*', route => catalogDown ? route.abort('failed') : route.fallback())
      await page.route('**/api/v1/builds', route => savedDown && route.request().method() === 'GET' ? route.fulfill({ status: 500, json: { detail: 'Backend fixture unavailable' } }) : route.fallback())
      await page.goto('/')
      await page.getByRole('button', { name: 'Catalog', exact: true }).click()
      await expect(page.getByRole('alert')).toContainText("Can't reach the server")
      await log.checkpoint('catalog-offline')
      catalogDown = false
      await page.getByRole('button', { name: 'Retry', exact: true }).click()
      await expect(page.locator('.catalog-item')).toHaveCount(9)
      await log.checkpoint('catalog-recovered')
      await page.getByRole('button', { name: /My builds/ }).click()
      await expect(page.getByRole('alert')).toContainText('Backend fixture unavailable')
      await expect(page.getByText('No saved builds yet.')).toHaveCount(0)
      await log.checkpoint('saved-error')
      savedDown = false
      let release
      const blocked = new Promise(resolve => { release = resolve })
      await page.route('**/api/v1/builds', async route => { await blocked; await route.fallback() })
      await page.getByRole('button', { name: 'Retry', exact: true }).click()
      await expect(page.getByText('Loading your saved builds…')).toBeVisible()
      await log.checkpoint('saved-loading')
      release()
      await expect(page.getByText('No saved builds yet.')).toBeVisible()
      await log.checkpoint('saved-empty')
      await page.route('**/api/v1/builds', route => route.fulfill({ status: 401, json: { detail: 'Session fixture expired' } }))
      await page.reload()
      await expect(page.getByRole('alert')).toContainText('Your session expired.')
      const count = fixture.requests.length
      await log.checkpoint('expired-session')
      expect(fixture.requests.length).toBe(count)
    } finally { await log.finish() }
  })

  test('a failed compatibility refresh shows an error and can be retried', async ({ page }) => {
    await frontendFixture(page)
    const log = await journal(page, 'frontend-compatibility-error')
    log.expectFailure(/Compatibility fixture unavailable|"type":"console-error".*500/)
    try {
      await page.goto('/')
      await page.getByRole('button', { name: /Generate recommendation/ }).click()
      await expect(page.locator('.component-row')).toHaveCount(8)
      let fail = true
      await page.route('**/api/v1/compatibility/check', route => fail ? route.fulfill({ status: 500, json: { detail: 'Compatibility fixture unavailable' } }) : route.fallback())
      await page.getByRole('button', { name: 'Edit manually' }).click()
      await expect(page.getByRole('alert')).toContainText('Compatibility fixture unavailable')
      await expect(page.getByText('Unknown', { exact: true })).toBeVisible()
      await log.checkpoint('failed')
      fail = false
      await page.getByRole('button', { name: 'Retry compatibility' }).click()
      await expect(page.getByRole('alert')).toHaveCount(0)
      await expect(page.getByText('Compatible', { exact: true })).toBeVisible()
      await log.checkpoint('recovered')
    } finally { await log.finish() }
  })

  test('a failed save is visible in the builder and can be retried', async ({ page }) => {
    const fixture = await frontendFixture(page)
    const log = await journal(page, 'frontend-save-error')
    log.expectFailure(/Save fixture unavailable|"type":"console-error".*500/)
    try {
      await page.goto('/')
      await page.getByRole('button', { name: 'Manual builder', exact: true }).click()
      let fail = true
      await page.route('**/api/v1/builds', route => fail && route.request().method() === 'POST' ? route.fulfill({ status: 500, json: { detail: 'Save fixture unavailable' } }) : route.fallback())
      await page.getByRole('button', { name: 'Save build', exact: true }).click()
      await expect(page.getByRole('alert')).toContainText('Save fixture unavailable')
      await log.checkpoint('failed')
      fail = false
      await page.getByRole('button', { name: 'Retry save' }).click()
      await expect.poll(() => fixture.builds.length).toBe(1)
      await expect(page.getByRole('alert')).toHaveCount(0)
    } finally { await log.finish() }
  })

  test('real catalog and recommendation render with a mocked account (public API only)', async ({ page }) => {
    await frontendFixture(page, { livePublic: true })
    const log = await journal(page, 'frontend-live-public')
    try {
      await page.goto('/')
      await page.getByRole('button', { name: 'Catalog', exact: true }).click()
      await expect(page.locator('.catalog-item')).toHaveCount(132, { timeout: 30_000 })
      await log.checkpoint('catalog')
      await page.getByRole('button', { name: 'Open manual builder' }).click()
      for (const [category, count] of Object.entries({ cpu: 30, motherboard: 16, gpu: 25, memory: 13, storage: 15, psu: 12, case: 15, cooler: 6 })) {
        const slot = page.locator('.manual-slot').filter({ has: page.getByText(category, { exact: true }) })
        await slot.getByRole('button', { name: 'Add', exact: true }).click()
        await expect(page.locator('.picker-option')).toHaveCount(count)
        await page.getByRole('button', { name: 'Close panel' }).click()
      }
      await page.getByRole('button', { name: 'Start over', exact: true }).click()
      await page.locator('#budget').fill('1500')
      await page.getByRole('button', { name: /Generate recommendation/ }).click()
      await expect(page.locator('.component-row')).toHaveCount(8, { timeout: 120_000 })
      await log.checkpoint('recommendation')
      await page.getByRole('button', { name: /Inspect compatibility/ }).click()
      await log.checkpoint('compatibility')
    } finally { await log.finish() }
  })

  test('header and journey navigation, history and replacement panel', async ({ page }) => {
    await frontendFixture(page)
    const log = await journal(page, 'frontend-navigation')
    try {
      await page.goto('/')
      await page.getByRole('button', { name: 'Catalog', exact: true }).click()
      await page.getByRole('button', { name: 'Manual builder', exact: true }).click()
      await page.getByRole('button', { name: 'Go back', exact: true }).click()
      await expect(page.getByRole('heading', { name: 'Find the part that fits the system.' })).toBeVisible()
      await page.getByRole('button', { name: 'Go forward', exact: true }).click()
      await expect(page.getByRole('heading', { name: 'Choose each relationship yourself.' })).toBeVisible()
      await page.getByRole('button', { name: /SP SPECS/ }).click()
      await expect(page.getByRole('heading', { name: 'Build from what matters.' })).toBeVisible()
      await log.checkpoint('home')
      await page.getByRole('button', { name: /Define your build brief/ }).click()
      await page.getByRole('button', { name: /Generate recommendation/ }).click()
      await expect(page.locator('.component-row')).toHaveCount(8)
      await page.getByRole('navigation', { name: 'Build journey' }).getByRole('button', { name: /Replacement/ }).click()
      await log.checkpoint('replacement')
      await page.getByRole('radio').check()
      await page.getByRole('button', { name: /Apply this trade-off/ }).click()
      await expect(page.getByText('1 component changed', { exact: true })).toBeVisible()
      await log.checkpoint('updated')
      await page.getByRole('navigation', { name: 'Build journey' }).getByRole('button', { name: /Brief/ }).click()
      await expect(page.getByRole('heading', { name: 'What should the system make easy?' })).toBeVisible()
    } finally { await log.finish() }
  })
})
