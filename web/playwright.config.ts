import { defineConfig } from '@playwright/test';

// One browser check against the real desk server serving the built lgm/web (npm run build first).
export default defineConfig({
  testDir: 'e2e',
  timeout: 120_000, // the desk hydrates slowly when the machine is busy with other builds
  use: { baseURL: 'http://127.0.0.1:8766', viewport: { width: 1440, height: 900 } },
  webServer: {
    command: 'python -m lgm serve --port 8766',
    cwd: '..',
    url: 'http://127.0.0.1:8766/',
    reuseExistingServer: false,
    timeout: 30_000,
  },
});
