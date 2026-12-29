import { defineConfig, devices } from '@playwright/test'

// Browser test of the whole flow (S6-3). Runs against the test stack of `make test-int` (:8091) in its
// second phase, when the test speech worker (`tts-test`) is running. Two screen sizes: phone and desktop.
export default defineConfig({
  testDir: 'e2e',
  timeout: 90_000,
  expect: { timeout: 30_000 },
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: process.env.AB_GATEWAY ?? 'http://localhost:8091',
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 860 } } },
    { name: 'phone', use: { ...devices['Desktop Chrome'], viewport: { width: 375, height: 812 } } },
  ],
})
