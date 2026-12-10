import { expect } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'

export const widths = [390, 768, 1280]
export function safeText(value) {
  let text = String(value)
  for (const key of ['TEST_USER_A_EMAIL', 'TEST_USER_A_PASSWORD', 'TEST_USER_B_EMAIL', 'TEST_USER_B_PASSWORD']) {
    if (process.env[key]) text = text.replaceAll(process.env[key], '[REDACTED]')
  }
  return text.replace(/Bearer\s+\S+/gi, 'Bearer [REDACTED]')
    .replace(/\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b/g, '[REDACTED JWT]')
    .replace(/sb_(?:publishable|secret)_\S+/g, '[REDACTED KEY]')
    .replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi, '[REDACTED EMAIL]')
}

export async function journal(page, name) {
  const events = []
  const problems = []
  const pending = new Set()
  const expected = []
  let step = 'setup'
  const logOffsets = {}
  for (const source of ['backend', 'vite']) {
    const text = await readFile(`e2e-artifacts/${source}.log`, 'utf8').catch(() => '')
    logOffsets[source] = text.length
  }
  const record = (event, problem = false) => {
    const safe = { step, ...event }
    events.push(safe)
    if (problem) problems.push(safe)
  }
  page.on('pageerror', error => record({ type: 'pageerror', detail: safeText(error.message) }, true))
  page.on('console', message => {
    if (['warning', 'error'].includes(message.type())) record({ type: `console-${message.type()}`, detail: safeText(message.text()) }, true)
  })
  page.on('requestfailed', request => {
    const task = (async () => {
      const event = { type: 'network', path: new URL(request.url()).pathname, method: request.method(), status: 0, detail: safeText(request.failure()?.errorText || '') }
      const response = await request.response().catch(() => null)
      // Chromium can report a no-body logout response as aborted after receiving
      // its successful headers. Do not suppress genuine logout/network failures.
      const completedLogout = event.path === '/auth/v1/logout' && event.method === 'POST' && response?.status() === 204 && event.detail === 'net::ERR_ABORTED'
      if (completedLogout) Object.assign(event, { type: 'network-noise', responseStatus: 204, classification: 'Successful no-body logout response.' })
      record(event, !completedLogout)
    })()
    pending.add(task)
    task.finally(() => pending.delete(task))
  })
  page.on('response', response => {
    const task = (async () => {
      const path = new URL(response.url()).pathname
      if (!path.startsWith('/api/') && !path.startsWith('/auth/')) return
      const event = { type: 'network', path, method: response.request().method(), status: response.status() }
      if (response.status() >= 400) {
        const body = await response.json().catch(() => null)
        event.detail = safeText(typeof body?.detail === 'string' ? body.detail : typeof body?.detail?.message === 'string' ? body.detail.message : body?.error_description || `HTTP ${response.status()}`)
      }
      record(event, response.status() >= 400)
    })()
    pending.add(task)
    task.finally(() => pending.delete(task))
  })
  const cards = []
  return {
    events,
    step(label) { step = label },
    expectFailure(pattern) { expected.push(pattern) },
    async checkpoint(label, { screenshots = true, accessibility = true } = {}) {
      step = label
      const text = safeText(await page.locator('body').innerText())
      const rawValues = [...text.matchAll(/\bundefined\b|\bNaN\b|\bnull\b|\[object Object\]|\{"(?:detail|error|message)"\s*:/gi)].map(match => text.slice(Math.max(0, match.index - 50), match.index + 80))
      expect(rawValues, `${label} raw values`).toEqual([])
      for (const width of widths) {
        await page.setViewportSize({ width, height: 960 })
        await page.mouse.move(0, 0)
        await page.evaluate(async () => {
          await Promise.all(document.getAnimations().filter(animation => animation.effect?.getComputedTiming().iterations !== Infinity).map(animation => animation.finished.catch(() => {})))
        })
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth), `${label} overflow at ${width}`).toBe(true)
        if (accessibility) {
          const { violations } = await new AxeBuilder({ page }).analyze()
          const issues = violations.filter(item => ['serious', 'critical'].includes(item.impact)).map(item => ({ id: item.id, impact: item.impact, targets: item.nodes.map(node => node.target) }))
          expect(issues, `${label} accessibility at ${width}`).toEqual([])
        }
        if (screenshots) {
          const filename = `${name}-${label}-${width}.png`.replaceAll(/[^a-zA-Z0-9.-]/g, '-')
          await mkdir('e2e-artifacts', { recursive: true })
          const modal = page.getByRole('dialog')
          const hasModal = await modal.count() > 0
          if (hasModal) await modal.first().evaluate(element => { element.scrollTop = 0 })
          await page.screenshot({ path: resolve('e2e-artifacts', filename), fullPage: !hasModal, mask: [page.locator('.account-email, #auth-email, #auth-password')], maskColor: '#999999' })
          cards.push({ label, width, filename })
        }
      }
      await Promise.all([...pending])
      expect(problems.filter(item => !expected.some(pattern => pattern.test(JSON.stringify(item))))).toEqual([])
    },
    async finish() {
      await Promise.all([...pending])
      for (const source of ['backend', 'vite']) {
        const contents = await readFile(`e2e-artifacts/${source}.log`, 'utf8').catch(() => '')
        const delta = contents.slice(logOffsets[source])
        for (const [index, line] of delta.split('\n').entries()) {
          if (/WARNING|ERROR|Traceback|" [45]\d\d|proxy error/.test(line)) record({ type: `${source}-log`, line: safeText(line), deltaLine: index + 1 }, true)
        }
      }
      await mkdir('e2e-artifacts', { recursive: true })
      await writeFile(`e2e-artifacts/${name}-diagnostics.json`, JSON.stringify({ events, expected: expected.map(String), cards }, null, 2))
      expect(problems.filter(item => !expected.some(pattern => pattern.test(JSON.stringify(item))))).toEqual([])
    },
  }
}

// Avoid Playwright fill() failure messages ever including real credentials.
export async function privateInput(page, selector, value) {
  try {
    await page.locator(selector).evaluate((input, text) => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, text)
      input.dispatchEvent(new Event('input', { bubbles: true }))
    }, value)
  } catch { throw new Error('Unable to enter the private sign-in field.') }
}
