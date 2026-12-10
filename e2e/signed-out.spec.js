import { expect, test } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import { mkdir, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'

const artifactDirectory = resolve(process.cwd(), 'e2e-artifacts')
const viewports = [
  { name: 'mobile', width: 390, height: 844 },
  { name: 'tablet', width: 768, height: 1024 },
  { name: 'desktop', width: 1280, height: 960 },
]
const screenshotIndex = []

function safeName(value) {
  return value.toLowerCase().replaceAll(/[^a-z0-9]+/g, '-').replaceAll(/^-|-$/g, '')
}

async function captureScreen(page, screenName) {
  await mkdir(artifactDirectory, { recursive: true })
  for (const viewport of viewports) {
    await page.setViewportSize(viewport)
    await expect(page.locator('body')).toBeVisible()
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true)
    await assertAccessible(page)
    const filename = `${safeName(screenName)}-${viewport.name}.png`
    await page.screenshot({ path: resolve(artifactDirectory, filename), fullPage: true })
    screenshotIndex.push({ screenName, viewport: `${viewport.width}×${viewport.height}`, filename })
  }
}

async function assertNoRawValues(page) {
  const text = await page.locator('body').innerText()
  expect(text).not.toMatch(/(?:\bundefined\b|\bNaN\b|\bnull\b|\[object Object\]|\{"(?:detail|error|message)"\s*:)/i)
}

async function assertAccessible(page) {
  const results = await new AxeBuilder({ page }).analyze()
  const serious = results.violations.filter((violation) => ['serious', 'critical'].includes(violation.impact))
  expect(serious, serious.map((violation) => `${violation.id}: ${violation.help}`).join('\n')).toEqual([])
}

async function assertKeyboardReachability(page) {
  const expected = await page.locator('button:visible, a[href]:visible').evaluateAll((elements) => elements.map((element, index) => ({
    index,
    label: element.getAttribute('aria-label') || element.textContent?.trim() || `control-${index}`,
  })))
  const reached = new Set()
  for (let index = 0; index < expected.length + 2; index += 1) {
    await page.keyboard.press('Tab')
    const focused = await page.evaluate(() => {
      const element = document.activeElement
      const controls = [...document.querySelectorAll('button, a[href]')].filter((candidate) => candidate.checkVisibility())
      const controlIndex = controls.indexOf(element)
      const style = element ? getComputedStyle(element) : null
      return {
        controlIndex,
        visibleOutline: Boolean(style && (style.outlineStyle !== 'none' || style.boxShadow !== 'none')),
      }
    })
    if (focused.controlIndex >= 0) {
      reached.add(focused.controlIndex)
      expect(focused.visibleOutline, `focus outline missing for ${expected[focused.controlIndex].label}`).toBe(true)
    }
  }
  expect([...reached].sort((left, right) => left - right)).toEqual(expected.map((_, index) => index))
}

function observe(page) {
  const pageErrors = []
  const consoleErrors = []
  const failedRequests = []
  page.on('pageerror', (error) => pageErrors.push(error.message))
  page.on('console', (message) => {
    if (['error', 'warning'].includes(message.type())) consoleErrors.push(message.text())
  })
  page.on('requestfailed', (request) => failedRequests.push(`${request.method()} ${request.url()} ${request.failure()?.errorText || ''}`))
  page.on('response', (response) => {
    if (response.status() >= 400 && (response.url().includes('/api/v1/') || response.url().includes('/auth/v1/'))) {
      failedRequests.push(`${response.status()} ${response.url()}`)
    }
  })
  return {
    allowExpectedFailure(fragment) {
      for (let index = failedRequests.length - 1; index >= 0; index -= 1) {
        if (failedRequests[index].includes(fragment)) failedRequests.splice(index, 1)
      }
    },
    allowExpectedConsoleError(fragment) {
      for (let index = consoleErrors.length - 1; index >= 0; index -= 1) {
        if (consoleErrors[index].includes(fragment)) consoleErrors.splice(index, 1)
      }
    },
    assertClean() {
      expect(pageErrors, `uncaught page errors:\n${pageErrors.join('\n')}`).toEqual([])
      expect(consoleErrors, `console errors:\n${consoleErrors.join('\n')}`).toEqual([])
      expect(failedRequests, `unexpected failed requests:\n${failedRequests.join('\n')}`).toEqual([])
    },
  }
}

test.afterAll(async () => {
  await mkdir(artifactDirectory, { recursive: true })
  const cards = screenshotIndex.map(({ screenName, viewport, filename }) => `<article><h2>${screenName}</h2><p>${viewport}</p><img src="${filename}" alt="${screenName} at ${viewport}"></article>`).join('\n')
  await writeFile(resolve(artifactDirectory, 'index.html'), `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>SPECS E2E contact sheet</title><style>body{font-family:system-ui;margin:2rem;background:#f4f1ea;color:#171b1c}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:1rem}article{background:#fff;padding:1rem;border:1px solid #ddd}h2{font-size:1rem;margin:0}p{margin:.25rem 0 .75rem;color:#555}img{width:100%;height:auto;border:1px solid #ddd}</style></head><body><h1>SPECS E2E contact sheet</h1><main>${cards}</main></body></html>`)
})

test('signed-out landing and authentication flow is safe, accessible, and recoverable', async ({ page }) => {
  const diagnostics = observe(page)
  const apiRequests = []
  page.on('request', (request) => {
    if (request.url().includes('/api/v1/components') || request.url().includes('/api/v1/builds')) apiRequests.push(request.url())
  })

  await page.goto('/')
  await expect(page.getByRole('heading', { name: /build from what matters/i })).toBeVisible()
  await captureScreen(page, 'landing')
  await assertNoRawValues(page)
  await assertAccessible(page)
  await assertKeyboardReachability(page)
  expect(apiRequests).toEqual([])

  await page.getByRole('button', { name: 'Sign in', exact: true }).first().click()
  await expect(page.getByRole('heading', { name: /welcome back/i })).toBeVisible()
  await page.getByRole('button', { name: /back to home/i }).click()
  await expect(page.getByRole('heading', { name: /build from what matters/i })).toBeVisible()

  await page.getByRole('button', { name: 'Get started' }).click()
  await expect(page.getByRole('heading', { name: /welcome back/i })).toBeVisible()
  await captureScreen(page, 'auth-sign-in')
  await assertNoRawValues(page)
  await assertAccessible(page)
  await assertKeyboardReachability(page)
  expect(apiRequests).toEqual([])

  await page.getByRole('button', { name: 'Sign in', exact: true }).last().click()
  await expect(page.locator('#auth-email:invalid')).toBeVisible()
  await expect(page.locator('#auth-password:invalid')).toBeVisible()

  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByRole('heading', { name: /create your account/i })).toBeVisible()
  await captureScreen(page, 'auth-sign-up')
  await page.getByRole('button', { name: 'Create account', exact: true }).last().click()
  await expect(page.locator('#auth-email:invalid')).toBeVisible()
  await expect(page.locator('#auth-password:invalid')).toBeVisible()

  await page.getByRole('button', { name: 'Switch to sign in' }).click()
  await page.route('**/auth/v1/token**', (route) => route.fulfill({ status: 400, contentType: 'application/json', body: JSON.stringify({ error_description: 'Invalid login credentials' }) }))
  await page.locator('#auth-email').fill('browser-test@example.invalid')
  await page.locator('#auth-password').fill('not-a-real-password')
  await page.getByRole('button', { name: 'Sign in', exact: true }).last().click()
  await expect(page.getByRole('alert')).toContainText(/invalid login credentials/i)
  await page.unroute('**/auth/v1/token**')
  diagnostics.allowExpectedFailure('/auth/v1/token')
  diagnostics.allowExpectedConsoleError('400 (Bad Request)')

  await page.getByRole('button', { name: /back to home/i }).click()
  await expect(page.getByRole('heading', { name: /build from what matters/i })).toBeVisible()
  expect(apiRequests).toEqual([])
  diagnostics.assertClean()
})

test('signed-out exploratory walker (seed 483927) never reaches app content', async ({ page }) => {
  const diagnostics = observe(page)
  let randomState = 483927
  const nextRandom = () => {
    randomState = (randomState * 1664525 + 1013904223) >>> 0
    return randomState / 2 ** 32
  }

  await page.goto('/')
  for (let step = 0; step < 40; step += 1) {
    const controls = page.locator('button:visible, a[href]:visible').filter({ hasNotText: 'Continue with Google' })
    const count = await controls.count()
    if (!count) break
    await controls.nth(Math.floor(nextRandom() * count)).click()
    await expect(page.locator('main')).toBeVisible()
    await assertNoRawValues(page)
    await expect(page.getByRole('heading', { name: /build from what matters|welcome back|create your account/i })).toBeVisible()
  }
  diagnostics.assertClean()
})
