import { defineConfig } from '@playwright/test'

const web = process.env.FDX_E2E_WEB || '13210'
const base = 'http://127.0.0.1:' + web

export default defineConfig({
  testDir: './tests',
  timeout: 90000,
  workers: 1,
  use: { baseURL: base, viewport: { width: 1440, height: 900 }, trace: 'retain-on-failure' },
  outputDir: '../../artifacts/browser-results',
  webServer: {
    command: '../../.venv/bin/python ../../scripts/dev.py --e2e',
    env: { NEXT_TELEMETRY_DISABLED: '1' },
    url: base + '/api/capabilities',
    timeout: 120000,
    reuseExistingServer: false,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 10000 },
    stderr: 'pipe',
  },
})
