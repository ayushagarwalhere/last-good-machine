import { defineConfig } from '@playwright/test';

// Browser checks against the real desk server serving the built lgm/web (npm run build first).
// LGM_E2E_PORT moves it off 8766 when another worktree's run holds that port.
const port = Number(process.env.LGM_E2E_PORT ?? 8766);
const baseURL = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: 'e2e',
  // the desk hydrates slowly when the machine is busy with other builds; recording video adds more
  timeout: process.env.LGM_E2E_VIDEO === 'on' ? 180_000 : 120_000,
  // the checks share one desk server (and its per-client rate limits): one at a time
  workers: 1,
  use: {
    baseURL,
    viewport: { width: 1440, height: 900 },
    // LGM_E2E_VIDEO=on records each test (the evidence clips under docs/ui-evidence/)
    video: process.env.LGM_E2E_VIDEO === 'on' ? { mode: 'on', size: { width: 1440, height: 900 } } : 'off',
    // a fake microphone, so the voice flow runs end to end without a person
    launchOptions: { args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'] },
  },
  webServer: { command: `python -m lgm serve --port ${port}`, cwd: '..', url: `${baseURL}/`, reuseExistingServer: false, timeout: 30_000 },
});
