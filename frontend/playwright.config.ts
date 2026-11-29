import { defineConfig, devices } from '@playwright/test'

// Member 3 - E2E tests. They need the full stack running:
//   docker compose up -d --build   (or backend + frontend started manually)
//   cd backend && python scripts/create_initial_data.py   (manager@example.com / password)
// Override with E2E_BASE_URL / E2E_API_URL / E2E_MANAGER_EMAIL / E2E_MANAGER_PASSWORD.
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:3000',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
})
