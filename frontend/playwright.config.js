import { defineConfig, devices } from '@playwright/test';

const testRunId = `run-${Date.now()}-${process.pid}`;

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  outputDir: 'test-results',
  reporter: [['html', { outputFolder: 'playwright-report', open: 'never' }], ['list']],
  use: {
    ...devices['Desktop Chrome'],
    baseURL: 'http://127.0.0.1:5174',
    viewport: { width: 1440, height: 900 },
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
  },
  webServer: [
    {
      command:
        `cd ../backend&& set DATABASE_URL=sqlite:///./data/e2e/${testRunId}.db&& set UPLOAD_DIR=./data/e2e/${testRunId}/uploads&& set FRAMES_DIR=./data/e2e/${testRunId}/frames&& set ENVIRONMENT=development&& set DEBUG=true&& .\\venv\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8011`,
      url: 'http://127.0.0.1:8011/health',
      timeout: 120_000,
      reuseExistingServer: false,
    },
    {
      command: 'set VITE_API_PROXY_TARGET=http://127.0.0.1:8011&& npm run dev -- --host 127.0.0.1 --port 5174',
      url: 'http://127.0.0.1:5174',
      timeout: 120_000,
      reuseExistingServer: false,
    },
  ],
});
