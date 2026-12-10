import { defineConfig } from '@playwright/test'
import { existsSync } from 'node:fs'
import { loadTestCredentials } from './e2e/environment.js'

loadTestCredentials()

const reuseExistingServer = !process.env.CI && process.env.E2E_OWN_SERVERS !== '1'
const backendPort = process.env.E2E_BACKEND_PORT || '8000'
const frontendPort = process.env.E2E_FRONTEND_PORT || '5173'
// Playwright 1.57 otherwise writes an unmasked DOM snapshot on failure.
process.env.PLAYWRIGHT_NO_COPY_PROMPT = '1'
// Prefer the explicitly installed local runtime when the user-profile cache is unavailable.
if (!process.env.PLAYWRIGHT_BROWSERS_PATH && existsSync('node_modules/playwright/node_modules/playwright-core/.local-browsers')) {
  process.env.PLAYWRIGHT_BROWSERS_PATH = '0'
}

export default defineConfig({
  testDir: './e2e',
  ...(process.env.E2E_LIVE_ONLY === '1' ? { testMatch: ['**/live-00-auth.spec.js', '**/live-account.spec.js'] } : {}),
  timeout: 45_000,
  fullyParallel: false,
  workers: 1,
  globalTeardown: './e2e/teardown.js',
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: `http://127.0.0.1:${frontendPort}`,
    browserName: 'chromium',
    headless: true,
    screenshot: 'off',
    trace: 'off',
    video: 'off',
    actionTimeout: 10_000,
  },
  webServer: [
    {
      command: 'node e2e/server.js backend',
      url: `http://127.0.0.1:${backendPort}/docs`,
      timeout: 120_000,
      reuseExistingServer,
    },
    {
      command: 'node e2e/server.js frontend',
      url: `http://127.0.0.1:${frontendPort}`,
      timeout: 120_000,
      reuseExistingServer,
    },
  ],
})
