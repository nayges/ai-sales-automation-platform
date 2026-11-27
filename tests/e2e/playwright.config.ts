import { defineConfig, devices } from '@playwright/test'

// Starts the FastAPI backend (port 8111) and the Vite dev server (port 5211) unless already running.
// Requires PostgreSQL; set DATABASE_URL (defaults to the local sales_e2e database).
const PY = process.env.PYTHON ?? '.venv/bin/python'
const API_PORT = process.env.E2E_API_PORT ?? '8111'
const WEB_PORT = process.env.E2E_WEB_PORT ?? '5211'
const DATABASE_URL = process.env.DATABASE_URL ?? 'postgresql+psycopg://sales:sales_local_dev@localhost:5433/sales_e2e'

export default defineConfig({
  testDir: '.',
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['json', { outputFile: 'test-results/results.json' }]],
  use: { baseURL: `http://127.0.0.1:${WEB_PORT}`, trace: 'retain-on-failure', viewport: { width: 1440, height: 1000 } },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 1000 } } }],
  webServer: [
    {
      command: `${PY} -m uvicorn app.main:app --host 127.0.0.1 --port ${API_PORT}`,
      cwd: '../../backend',
      env: { DATABASE_URL, APP_MODE: 'demo', RATE_LIMIT_PER_MINUTE: '10000', PUBLIC_BASE_URL: `http://127.0.0.1:${API_PORT}` },
      url: `http://127.0.0.1:${API_PORT}/api/health`,
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
    },
    {
      command: `npm run dev -- --port ${WEB_PORT} --strictPort`,
      cwd: '../../frontend',
      env: { API_PROXY_TARGET: `http://127.0.0.1:${API_PORT}` },
      url: `http://127.0.0.1:${WEB_PORT}`,
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
    },
  ],
})
