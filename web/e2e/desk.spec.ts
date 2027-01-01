// The desk's live functions in a real browser against `lgm serve`: voice boundary + Mine, WorkOS
// approve/decline and its trail, Try it (the drill), deep links and the static replay. Endpoints that
// need a live connector (Deepgram, WorkOS, the drill Sprite) are answered by page.route with fixtures
// shaped like the server's own replies; they exist only inside these tests and are never shown as data.
import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';

const CRONTAB = '.config/cron/crontab';

// The desk keeps polling after a test's last check (a drill's final refresh): let those calls drop.
test.afterEach(async ({ page }) => {
  await page.unrouteAll({ behavior: 'ignoreErrors' });
});

async function skipLoader(page: Page) {
  await page.addInitScript(() => sessionStorage.setItem('lgm-loader-seen', '1'));
}

/** The desk's real /api/public, with the given fields changed. */
async function patchPublic(page: Page, change: (pub: Record<string, unknown>) => void) {
  await page.route('**/api/public', async route => {
    const response = await route.fetch();
    const pub = await response.json();
    change(pub);
    await route.fulfill({ response, json: pub });
  });
}

/** A visitor signed in with WorkOS as the owner: no operator token, Deepgram on. */
async function asSignedInOwner(page: Page) {
  await page.route('**/api/session', route => route.fulfill({ json: { token_required: true } }));
  await page.route('**/auth/me', route => route.fulfill({ json: { signed_in: true } }));
  await patchPublic(page, pub => {
    pub.sign_in = true;
    pub.features = { ...(pub.features as object), deepgram: true };
  });
}

async function sayBoundary(page: Page) {
  await page.route('**/api/public/voice', route =>
    route.fulfill({
      json: {
        question: 'never touch my crontab',
        answer: `Did you mean ${CRONTAB}? Press Mine to keep the agent off it.`,
        boundary_path: CRONTAB,
        request_id: 'req-e2e-1',
        heard_by: 'deepgram nova-3',
      },
    }),
  );
  await page.goto('/#track=deepgram');
  const record = page.locator('#record-boundary');
  await expect(record).toBeEnabled({ timeout: 20_000 });
  await record.click();
  await expect(record).toHaveText('Stop recording');
  await page.waitForTimeout(1200); // a second of the fake microphone
  await record.click();
  await expect(page.locator('#voice-answer')).toContainText(`Did you mean ${CRONTAB}?`);
}

test('voice: say a boundary, press Mine, and see what was saved', async ({ page }) => {
  await skipLoader(page);
  await asSignedInOwner(page);
  let sent: { operation?: string; data?: Record<string, unknown> } = {};
  let polls = 0;
  await page.route('**/api/jobs', async route => {
    sent = route.request().postDataJSON();
    await route.fulfill({ status: 202, json: { id: 'job-e2e', status: 'queued' } });
  });
  await page.route('**/api/jobs/job-e2e', route =>
    route.fulfill({
      json:
        ++polls < 2
          ? { id: 'job-e2e', status: 'running' }
          : { id: 'job-e2e', status: 'complete', result: { path: CRONTAB, line: `\`${CRONTAB}\` is mine`, saved_to: 'box' } },
    }),
  );
  await sayBoundary(page);
  const mine = page.locator('#heard').getByRole('button', { name: 'Mine' });
  await expect(mine).toBeEnabled();
  await mine.click();
  // the click is answered at once, then replaced by what was saved
  await expect(page.locator('#heard .mine.saved')).toHaveText(`✓ saved: ${CRONTAB} is yours · written to your boundaries note in Box`);
  await expect(page.locator('#heard .mine.saved')).toHaveAttribute('role', 'status');
  await expect(page.locator('#heard').getByRole('button', { name: 'Mine' })).toHaveCount(0);
  // the write is tied to the spoken readback's Deepgram request
  expect(sent).toMatchObject({ operation: 'boundary', data: { path: CRONTAB, owner: 'mine', request_id: 'req-e2e-1' } });
});

test('voice: a refused Mine comes back with the reason and can be pressed again', async ({ page }) => {
  await skipLoader(page);
  await asSignedInOwner(page);
  await page.route('**/api/jobs', route =>
    route.fulfill({ status: 403, json: { error: 'WorkOS no longer lists you as admin here. Nothing was changed.' } }),
  );
  await sayBoundary(page);
  const mine = page.locator('#heard').getByRole('button', { name: 'Mine' });
  await mine.click();
  await expect(page.locator('#notice-text')).toHaveText('WorkOS no longer lists you as admin here. Nothing was changed.');
  await expect(mine).toBeEnabled();
  await expect(page.locator('#heard .mine.saved')).toHaveCount(0);
});

test('voice: without a sign-in, Mine says what it needs', async ({ page }) => {
  await skipLoader(page);
  await page.route('**/api/session', route => route.fulfill({ json: { token_required: true } }));
  await patchPublic(page, pub => {
    pub.features = { ...(pub.features as object), deepgram: true };
  });
  await sayBoundary(page);
  await expect(page.locator('#heard').getByRole('button', { name: 'Mine' })).toBeDisabled();
  await expect(page.locator('#heard')).toContainText('Sign in as the owner (or unlock the desk) to press Mine.');
});

test('WorkOS: approve and decline are plain links, and the trail has its six columns', async ({ page }) => {
  await skipLoader(page);
  await page.route('**/api/public/audit', route =>
    route.fulfill({
      json: {
        sign_in: true,
        notice: "Signing in records your WorkOS user id and first name in this desk's audit log.",
        pending: [
          {
            run_id: 'run-abc123',
            title: 'Owner-governed night',
            owner_night: true,
            proposal_sha256: '89ee6324d09f0ad8',
            approve_url: '/auth/login?approve=run-abc123',
            decline_url: '/auth/login?decline=run-abc123',
          },
          // a link that is not the desk's own sign-in is never drawn
          { run_id: 'run-x', proposal_sha256: 'x', approve_url: 'https://evil.example/', decline_url: 'javascript:alert(1)' },
        ],
        trail: [
          {
            decision: 'refused',
            actor_type: 'user',
            role: 'member',
            run_id: 'run-abc123',
            time_ist: '2027-01-02 01:05:09 IST',
            source: 'live journal',
          },
          {
            decision: 'approved',
            actor_type: 'user',
            role: 'admin',
            via: 'workos',
            step_up: true,
            run_id: 'run-918f0c7731cb',
            time_ist: '2027-01-01 01:32:47 IST',
            source: 'recorded 1 Jan 2027, round 6 night 9 receipt',
          },
        ],
      },
    }),
  );
  await page.goto('/#track=workos');
  const box = page.locator('#approve-try');
  await expect(box.getByRole('link', { name: 'Try to approve' })).toHaveCount(1);
  await expect(box.getByRole('link', { name: 'Try to approve' })).toHaveAttribute('href', 'auth/login?approve=run-abc123');
  await expect(box.getByRole('link', { name: 'Decline' })).toHaveAttribute('href', 'auth/login?decline=run-abc123');
  await expect(box).toContainText('repair 89ee6324d09f0ad8');
  const rows = page.locator('#audit-rows tr');
  await expect(rows).toHaveCount(2);
  await expect(page.locator('#audit-trail thead th')).toHaveText(['Time (IST)', 'Decision', 'Who', 'Role', 'Run', 'Source']);
  await expect(rows.nth(1).locator('td')).toHaveText([
    '2027-01-01 01:32:47 IST',
    'approved (step-up)',
    'user',
    'admin · workos',
    'run-918f0c7731cb',
    'recorded 1 Jan 2027, round 6 night 9 receipt',
  ]);
  await expect(rows.nth(1)).toHaveClass(/recorded/);
  await expect(rows.nth(0).locator('td').nth(3)).toHaveText('member');
});

test('Try it: break it, watch the drill run, and read what LGM found', async ({ page }) => {
  await skipLoader(page);
  // the drill's result is a whole night record: the committed round 6 night 9 receipt stands in for one
  const featured = JSON.parse(readFileSync(new URL('../../lgm/web/replay.json', import.meta.url), 'utf-8')).featured;
  await patchPublic(page, pub => {
    pub.drill = { ...(pub.drill as object), enabled: true, busy: false, left_this_hour: 3 };
  });
  let polls = 0;
  await page.route('**/api/public/drill', route => route.fulfill({ status: 202, json: { id: 'drill-e2e', status: 'queued' } }));
  await page.route('**/api/public/drill/drill-e2e', route =>
    route.fulfill({
      json:
        ++polls < 2
          ? { id: 'drill-e2e', status: 'running' }
          : { id: 'drill-e2e', status: 'complete', option: 'delete-helper', result: featured },
    }),
  );
  await page.goto('/#try');
  const start = page.locator('#drill-start');
  await expect(start).toBeEnabled({ timeout: 20_000 });
  await start.click();
  await expect(page.locator('#drill-progress')).toBeVisible();
  const result = page.locator('#drill-result');
  await expect(result).toBeVisible({ timeout: 20_000 });
  await expect(result).toContainText('LGM FOUND, FROM THE STATES ALONE');
  await expect(result).toBeInViewport();
  await expect(result).toContainText('Action');
  await expect(page.locator('#drill-steps li.done')).toHaveCount(3);
});

test('deep links: #track=<key> opens that part, and #tracks lands on #product', async ({ page }) => {
  await skipLoader(page);
  await page.goto('/#track=box');
  await expect(page.locator('#track-dialog')).toBeVisible({ timeout: 20_000 });
  await expect(page.locator('#dlg-num')).toHaveText('Powered by Box');
  await expect(page.locator('#memory')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.locator('#track-dialog')).toBeHidden();
  await expect(page).toHaveURL(/#product$/);

  await page.goto('/#tracks');
  await expect(page).toHaveURL(/#product$/, { timeout: 20_000 });
  await expect(page.locator('#product')).toBeInViewport();
});

test('the memory slot stays empty and hidden until its card lands', async ({ page }) => {
  await skipLoader(page);
  await page.goto('/');
  await expect(page.locator('#track-grid .part-open').first()).toBeVisible();
  await page.waitForTimeout(2000);
  await expect(page.locator('#memory-card')).toBeHidden();
  await expect(page.locator('#memory-card')).toBeEmpty();
});

test('the static replay is read-only and says so', async ({ page }) => {
  await skipLoader(page);
  await page.goto('/?replay');
  await expect(page.locator('#banner')).toContainText('Recorded replay.', { timeout: 20_000 });
  await expect(page.locator('body')).toHaveClass(/static/);
  await expect(page.locator('#box-card')).toBeHidden();
  await page.goto('/?replay#try');
  await expect(page.locator('#drill-start')).toBeDisabled();
  await expect(page.locator('#drill-left')).toHaveText('This is a recorded replay; the drill runs on the live desk.');
});
