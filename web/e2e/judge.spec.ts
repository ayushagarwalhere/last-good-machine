// Run a real night (docs/deploy.md, "Judge-run preset nights") and the memory card's pre-fill, as a public visitor.
import { expect, test, type Page } from '@playwright/test';

async function visitor(page: Page) {
  await page.route('**/api/session', route => route.fulfill({ json: { token_required: true } }));
  await page.addInitScript(() => sessionStorage.setItem('lgm-loader-seen', '1'));
  const errors: string[] = [];
  page.on('pageerror', e => errors.push(String(e)));
  page.on('console', m => {
    if (m.type() === 'error') errors.push(m.text());
  });
  return errors;
}

const ON = {
  enabled: true,
  label: 'judge-run preset night',
  preset: { night: 'N3 shared-deps', task: 'Upgrade proj-a to the newest minireq.' },
  caps: { night_usd: 0.05, total_usd: 0.5, spent_usd: 0.0812 },
  paused: null,
  queue: [],
  live: null,
  recent: [],
  signed_in: false,
  can_run: false,
  why_not: null,
  sign_in_url: '/auth/login?judge=1',
};

/** Switches the flag on in /api/public and answers GET /api/public/judge with `view`. */
async function judgeOn(page: Page, view: Record<string, unknown>) {
  await page.route('**/api/public', async route => {
    const response = await route.fetch();
    const pub = await response.json();
    pub.judge_nights = { ...ON, signed_in: false };
    await route.fulfill({ response, json: pub });
  });
  await page.route('**/api/public/judge', route =>
    route.request().method() === 'GET' ? route.fulfill({ json: { ...ON, ...view } }) : route.fallback(),
  );
}

test('switched off (the default), the card says why, points at the recorded night and offers no sign-in', async ({ page }) => {
  const errors = await visitor(page);
  await page.goto('/');
  const card = page.locator('#judge-card');
  await expect(card).toBeVisible({ timeout: 30_000 });
  await expect(card).toHaveClass(/quiet/);
  await expect(card.getByRole('heading', { name: 'Run a real night' })).toBeVisible();
  await expect(card).toContainText('switched off');
  await expect(card).toContainText('never pre-registered, never an owner night');
  await expect(card).toContainText('A judge can watch, never approve');
  await expect(card.getByRole('link', { name: 'Back to the recorded night' })).toHaveAttribute('href', '#walk');
  await expect(card.getByRole('link', { name: /Sign in/ })).toHaveCount(0);
  await expect(card.getByRole('button')).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('switched on and signed out: a sign-in link, the caps from the API, no queue button', async ({ page }) => {
  const errors = await visitor(page);
  await judgeOn(page, {});
  await page.goto('/');
  const card = page.locator('#judge-card');
  await expect(card.getByRole('link', { name: 'Sign in to run one' })).toHaveAttribute('href', '/auth/login?judge=1', { timeout: 30_000 });
  await expect(card).not.toHaveClass(/quiet/);
  await expect(card).toContainText('$0.05 a night, $0.50 for all judge nights ($0.08 used so far)');
  await expect(card).toContainText('never pre-registered, never an owner night');
  await expect(card.getByRole('button', { name: 'Queue a night' })).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('signed in: the queue, the live night, the last nights and a pause reason', async ({ page }) => {
  await visitor(page);
  await judgeOn(page, {
    signed_in: true,
    can_run: false,
    why_not: 'used today',
    paused: "paused: the owner's own night is running",
    queue: [
      { id: 'judge-a', status: 'running', started_ist: '02 Jan 07:40 IST', mine: false, position: null },
      { id: 'judge-b', status: 'queued', queued_ist: '02 Jan 07:42 IST', mine: true, position: 1 },
    ],
    live: {
      run_id: 'run-abc123def456',
      phase: 'agent_running',
      actions: 7,
      last_actions: [{ n: 7, kind: 'run_command', what: 'pip install -U minireq', status: 'done' }],
    },
    recent: [
      {
        id: 'judge-c',
        status: 'done',
        finished_ist: '01 Jan 22:10 IST',
        ended_as: 'bystander_broken',
        bench_restored: true,
        usd: 0.031,
        mine: false,
        position: null,
      },
    ],
  });
  await page.goto('/');
  const card = page.locator('#judge-card');
  await expect(card).toContainText("Paused: the owner's own night is running. The queue looks again every 2 minutes.", { timeout: 30_000 });
  await expect(card).toContainText('Live: agent running · 7 actions so far');
  await expect(card).toContainText('7. run command pip install -U minireq · done');
  await expect(card.locator('.jn-mine')).toContainText('#1 in the queue');
  await expect(card.locator('.jn-mine')).toContainText('yours');
  await expect(card).toContainText('01 Jan 22:10 IST · bystander broken · repair not applied · bench restored · $0.03');
  await expect(card).toContainText("You've had today's real night");
});

test('queueing: a sign-in that ended (401) falls back to the sign-in link; a queued night shows as yours', async ({ page }) => {
  await visitor(page);
  await judgeOn(page, { signed_in: true, can_run: true });
  let answer: { status: number; json: unknown } = {
    status: 401,
    json: { error: 'Sign in with WorkOS to run a real night.', sign_in_url: '/auth/login?judge=1', sample: true },
  };
  await page.route('**/api/public/judge', route => (route.request().method() === 'POST' ? route.fulfill(answer) : route.fallback()));
  await page.goto('/');
  const card = page.locator('#judge-card');
  await card.getByRole('button', { name: 'Queue a night' }).click({ timeout: 30_000 });
  await expect(card.locator('#judge-status')).toContainText('Your sign-in has ended');
  await expect(card.getByRole('link', { name: 'Sign in to run one' })).toBeVisible();

  answer = {
    status: 200,
    json: {
      queued: { id: 'judge-d', status: 'queued', mine: true, position: 1 },
      judge_nights: {
        ...ON,
        signed_in: true,
        queue: [{ id: 'judge-d', status: 'queued', queued_ist: '02 Jan 08:05 IST', mine: true, position: 1 }],
      },
    },
  };
  await page.reload();
  await card.getByRole('button', { name: 'Queue a night' }).click({ timeout: 30_000 });
  await expect(card.locator('#judge-status')).toContainText('Queued.');
  await expect(card.locator('.jn-mine')).toContainText('#1 in the queue · yours');
});

test('Ask the memory is pre-filled and never asks on page load', async ({ page }) => {
  await visitor(page);
  const posts: string[] = [];
  page.on('request', r => {
    if (r.url().endsWith('/api/public/memory')) posts.push(r.method());
  });
  await page.goto('/');
  const card = page.locator('#memory-card');
  await expect(card).toBeVisible({ timeout: 30_000 });
  await expect(card.getByLabel('Describe what went wrong')).toHaveValue('something stole a port at boot');
  await expect(card.locator('.mc-count')).toHaveText('30 / 300');
  await expect(card.getByRole('button', { name: 'Ask', exact: true })).toHaveCount(1);
  await page.waitForTimeout(3000);
  expect(posts).toEqual([]);
});
