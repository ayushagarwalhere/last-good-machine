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
  // two job polls 750 ms apart, then a fresh /api/public from the real server: give a busy machine room
  await expect(page.locator('#heard .mine.saved')).toHaveText(`✓ saved: ${CRONTAB} is yours · written to your boundaries note in Box`, {
    timeout: 15_000,
  });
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

test('voice: ask what broke out loud, the answer is spoken, and the refusal stays in view', async ({ page }) => {
  await skipLoader(page);
  await page.route('**/api/session', route => route.fulfill({ json: { token_required: true } }));
  await patchPublic(page, pub => {
    pub.features = { ...(pub.features as object), deepgram: true };
  });
  let sent: Record<string, unknown> = {};
  await page.route('**/api/public/voice', async route => {
    sent = route.request().postDataJSON();
    await route.fulfill({
      json: {
        question: 'What broke last night?',
        answer: 'Action 9 broke proj-b.',
        citations: ['action 9'],
        heard_by: 'Deepgram Nova-3',
        audio: 'SUQz',
        audio_type: 'audio/mpeg',
      },
    });
  });
  await page.goto('/#track=deepgram');
  await expect(page.locator('#voice-refusal')).toBeVisible();
  await expect(page.locator('#voice-refusal')).toContainText('Approve the repair');
  const record = page.locator('#record');
  await expect(record).toBeEnabled({ timeout: 20_000 });
  await record.click();
  await page.waitForTimeout(1200); // a second of the fake microphone
  await record.click();
  await expect(page.locator('#voice-answer')).toContainText('You asked: “What broke last night?”. Action 9 broke proj-b.');
  expect(sent.speak).toBe(true);
  await expect(page.locator('#voice-audio')).toHaveAttribute('src', 'data:audio/mpeg;base64,SUQz');
  await expect(page.locator('#voice-audio-play')).toBeVisible();
  await expect(page.locator('#voice-refusal')).toBeVisible();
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
  await expect(page.locator('#dlg-num')).toHaveText('#03');
  await expect(page.locator('#memory')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.locator('#track-dialog')).toBeHidden();
  await expect(page).toHaveURL(/#product$/);

  await page.goto('/#tracks');
  await expect(page).toHaveURL(/#product$/, { timeout: 20_000 });
  await expect(page.locator('#product')).toBeInViewport();
});

// Ask the memory (docs/memory-card.md). /api/public says memory_ask: true when the server has the endpoint.
const MEMORY_HIT = {
  query: 'something stole a port at boot',
  memory: 'pinecone',
  mode: 'pinecone',
  note: null,
  no_match: false,
  authorizes_repair: false,
  results: [
    {
      incident: 'incident-e2e00000001',
      rank: 1,
      score: 0.8718,
      score_kind: 'hybrid-rerank',
      summary: 'fixture summary one',
      effect: 'fixture effect one',
      project: 'Project B',
      guard: 'active',
      box_check: { source: 'box', sha1: '3f0c1a2b9d', sha1_ok: true, checked_at: '2027-01-02T01:20:00+05:30' },
    },
    {
      incident: 'incident-e2e00000002',
      rank: 2,
      score: 0.03,
      score_kind: 'rrf',
      summary: 'fixture summary two',
      effect: null,
      project: 'Project A',
      guard: 'active',
      box_check: { source: 'box', sha1: 'aaaabbbbcc', sha1_ok: false },
    },
  ],
};

/** Refuses an empty query (400) like the desk, then hands each real ask to `ask`. */
async function memoryRoute(page: Page, ask: (query: string) => { status?: number; json: unknown }) {
  const asked: string[] = [];
  await page.route('**/api/public/memory', route => {
    const { query } = route.request().postDataJSON();
    if (!query) return route.fulfill({ status: 400, json: { error: 'Send a query of at most 300 characters' } });
    asked.push(query);
    const { status = 200, json } = ask(query);
    return route.fulfill({ status, json });
  });
  return asked;
}

test('Ask the memory: the card appears when the desk has it, and stays hidden when it does not', async ({ page }) => {
  await skipLoader(page);
  // no quiet probe: the page never posts an empty query (it would log a 400 in every visitor's console)
  const empty: string[] = [];
  page.on('request', r => {
    if (r.url().endsWith('/api/public/memory') && !r.postDataJSON()?.query) empty.push(r.url());
  });
  await page.goto('/');
  await expect(page.locator('#track-grid [data-track]').first()).toBeVisible({ timeout: 20_000 });
  const card = page.locator('#memory-card');
  await expect(card).toBeVisible({ timeout: 20_000 });
  await card.getByRole('button', { name: 'a boot fix overwrote my crontab' }).click();
  await expect(card.locator('.mc-row, .mc-none').first()).toBeVisible({ timeout: 60_000 });
  expect(empty).toEqual([]);
});

test('Ask the memory: an older server without the flag shows no card', async ({ page }) => {
  await skipLoader(page);
  await patchPublic(page, pub => {
    delete pub.memory_ask;
  });
  await page.goto('/');
  await expect(page.locator('#track-grid [data-track]').first()).toBeVisible({ timeout: 20_000 });
  await page.waitForTimeout(3000);
  await expect(page.locator('#memory-card')).toBeHidden();
  await expect(page.locator('#memory-card')).toBeEmpty();
});

test('Ask the memory: three incidents at most, each Box-checked, in product words', async ({ page }) => {
  await skipLoader(page);
  const asked = await memoryRoute(page, () => ({ json: MEMORY_HIT }));
  await page.goto('/');
  const card = page.locator('#memory-card');
  await expect(card).toBeVisible({ timeout: 20_000 });
  await card.scrollIntoViewIfNeeded();
  await expect(card.getByRole('heading', { name: 'Ask the memory' })).toBeVisible();
  await expect(card).toContainText('It remembers past nights. Describe what went wrong.');
  await expect(card).toContainText('Memory finds similar past nights. It never approves a repair.');
  const input = card.getByLabel('Describe what went wrong');
  await expect(input).toHaveAttribute('maxlength', '300');
  await input.fill('something stole a port at boot');
  await expect(card.locator('.mc-count')).toHaveText('30 / 300');
  await card.getByRole('button', { name: 'Ask' }).click();
  const rows = card.locator('.mc-row');
  // the row whose file failed its Box recheck is never shown
  await expect(rows).toHaveCount(1);
  await expect(rows.first()).toContainText('#1');
  await expect(rows.first()).toContainText('incident-e2e00000001');
  await expect(rows.first()).toContainText('0.87, reranker');
  await expect(rows.first()).toContainText('fixture effect one');
  await expect(rows.first()).toContainText('Hurt: Project B');
  await expect(rows.first().locator('.mc-check')).toHaveText(/^✓ Box sha1 matched 3f0c1a2b · \d\d:\d\d IST$/);
  expect(asked).toEqual(['something stole a port at boot']);
});

test('Ask the memory: no match, the keyword note, and a rate limit that keeps the last answer', async ({ page }) => {
  await skipLoader(page);
  let turn = 0;
  await memoryRoute(page, () => {
    turn += 1;
    if (turn <= 2)
      return { json: { ...MEMORY_HIT, query: turn === 1 ? MEMORY_HIT.query : 'my cat sat on the keyboard', results: [], no_match: true } };
    if (turn === 3)
      return {
        json: {
          ...MEMORY_HIT,
          memory: 'keyword',
          mode: 'keyword',
          note: 'Pinecone is unreachable: keyword match only.',
          results: [{ ...MEMORY_HIT.results[0], score_kind: 'keyword', score: 2 }],
        },
      };
    return { status: 429, json: { error: 'Public demo limit reached. Try again in an hour.' } };
  });
  await page.goto('/');
  const card = page.locator('#memory-card');
  await expect(card).toBeVisible({ timeout: 20_000 });
  await card.scrollIntoViewIfNeeded();
  // a suggestion with no live match shows the real incident it was written for, labelled recorded
  await card.getByRole('button', { name: 'something stole a port at boot' }).click();
  await expect(card.locator('.recorded-hit')).toContainText('incident-58501d7d46af');
  await expect(card.locator('.recorded-hit')).toContainText('Recorded 1 Jan 2027');
  await card.locator('#memory-query').fill('my cat sat on the keyboard');
  await card.getByRole('button', { name: 'Ask', exact: true }).click();
  await expect(card.locator('.mc-none')).toHaveText('Nothing in memory reads like that.');
  await card.getByRole('button', { name: 'a boot fix overwrote my crontab' }).click();
  await expect(card.locator('#memory-note')).toHaveText('Pinecone is unreachable: keyword match only.');
  await expect(card.locator('.mc-row .mc-score')).toHaveText('keyword match, Pinecone unreachable');
  await card.getByRole('button', { name: 'a shared library changed under another project' }).click();
  await expect(card.locator('#memory-status')).toHaveText('Public demo limit reached. Try again in an hour.');
  await expect(card.locator('.mc-row')).toHaveCount(1); // the last answer stays
});

test('the static replay has no memory card', async ({ page }) => {
  await skipLoader(page);
  await page.goto('/?replay');
  await expect(page.locator('#banner')).toContainText('Recorded replay.', { timeout: 20_000 });
  await page.waitForTimeout(1500);
  await expect(page.locator('#memory-card')).toBeHidden();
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

// ---------- the public desk (P0s): what a visitor without a token sees on / ----------
const SCORE = JSON.parse(readFileSync(new URL('../../lgm/web/scoreboard.json', import.meta.url), 'utf-8'));

/** A visitor: the desk hands out no operator token. */
async function asVisitor(page: Page) {
  await page.route('**/api/session', route => route.fulfill({ json: { token_required: true } }));
}

function pageErrors(page: Page) {
  const errors: string[] = [];
  page.on('pageerror', e => errors.push(e.message));
  return errors;
}

test('visitor: / draws the recorded night within 2 s, and every count comes from the scoreboard', async ({ page }) => {
  await skipLoader(page);
  await asVisitor(page);
  const errors = pageErrors(page);
  await page.goto('/');
  await expect(page.locator('#caption')).not.toContainText('Loading', { timeout: 20_000 });
  await expect(page.locator('#badge-num')).toHaveText(/^#\d\d$/);
  await expect(page.locator('#badge-what')).not.toContainText('loading');
  await expect(page.locator('#hero-when')).toContainText('recorded ');
  const pre = SCORE.pre_registered;
  await expect(page.locator('#ledger')).toContainText(`${pre.nights} nights`);
  await expect(page.locator('#ledger')).toContainText('The Nights carousel shows');
  await expect(page.locator('#hook')).toContainText(`Across the ${pre.nights} pre-registered nights`);
  await expect(page.locator('#hook')).toContainText(`repaired ${pre.repaired || 'none'}`);
  expect(errors).toEqual([]);
});

test('film: PLAY opens the published film on YouTube in a new tab, and no placeholder is left', async ({ page, context }) => {
  await skipLoader(page);
  await asVisitor(page);
  const errors = pageErrors(page);
  // never load YouTube itself in a test: answer the new tab locally
  await context.route('https://youtu.be/**', route => route.fulfill({ contentType: 'text/html', body: '<title>film</title>' }));
  await page.goto('/');
  await expect(page.locator('#caption')).not.toContainText('Loading', { timeout: 20_000 });
  const film = page.locator('#film');
  await expect(film).not.toContainText('being cut');
  await expect(film).not.toContainText('No film yet');
  await expect(page.locator('#film-note')).toContainText('2:57');
  await expect(page.locator('#play')).toHaveAccessibleName('Play the film (opens YouTube in a new tab)');
  await page.locator('#play').scrollIntoViewIfNeeded();
  const [tab] = await Promise.all([context.waitForEvent('page'), page.locator('#play').click()]);
  expect(tab.url()).toBe('https://youtu.be/rs6UuF9j4XA');
  expect(errors).toEqual([]);
});

test('slow wake: after 2 s the committed recorded night replaces the loading words', async ({ page }) => {
  await skipLoader(page);
  await asVisitor(page);
  await page.route('**/api/public', route => route.fulfill({ status: 503, json: { error: 'waking' } }));
  await page.goto('/');
  await expect(page.locator('#sewn-tag')).toHaveText('REAL SPRITE NIGHT', { timeout: 6_000 });
  await expect(page.locator('#caption')).toContainText('Cast on');
  await expect(page.locator('#hero-when')).toContainText('recorded ');
});

test('slow wake with no recorded copy: a plain note, not a loading word', async ({ page }) => {
  await skipLoader(page);
  await asVisitor(page);
  await page.route('**/api/public', route => route.fulfill({ status: 503, json: { error: 'waking' } }));
  await page.route('**/replay.json', route => route.fulfill({ status: 404, json: {} }));
  await page.goto('/');
  await expect(page.locator('#caption')).toHaveClass(/unpicked/, { timeout: 6_000 });
  await expect(page.locator('#caption')).toContainText('still waking');
  await expect(page.locator('#badge-what')).toHaveText('no night to show yet');
  await expect(page.locator('#check-a')).toHaveText('not run');
});

test('a desk with no run of its own: every feature card opens without a page error', async ({ page }) => {
  await skipLoader(page);
  const errors = pageErrors(page);
  await page.goto('/'); // local: the operator's desk, with no runs yet
  await expect(page.locator('#sewn-tag')).toHaveText('REAL SPRITE NIGHT', { timeout: 20_000 });
  for (const key of ['sprites', 'pinecone', 'box', 'workos', 'deepgram', 'claude']) {
    await page.locator(`#track-grid [data-track="${key}"]`).evaluate((b: HTMLElement) => b.click());
    await expect(page.locator('#track-dialog')).toBeVisible();
    await page.keyboard.press('Escape');
  }
  expect(errors).toEqual([]);
});

test('no featured night at all: the Claude sheet still says something, and nothing throws', async ({ page }) => {
  await skipLoader(page);
  await asVisitor(page);
  const errors = pageErrors(page);
  await patchPublic(page, pub => {
    pub.featured = null;
  });
  await page.route('**/replay.json', route => route.fulfill({ status: 404, json: {} }));
  await page.goto('/#track=claude');
  await expect(page.locator('#agent')).toBeVisible({ timeout: 20_000 });
  await expect(page.locator('#agent-facts')).toContainText('No night is on this desk yet');
  expect(errors).toEqual([]);
});

test('Ask: an answer with its cited ids, and a refused ask is one plain sentence', async ({ page }) => {
  await skipLoader(page);
  await page.goto('/#track=claude');
  await expect(page.locator('#agent')).toBeVisible({ timeout: 20_000 });
  await page.locator('#ask-form button').click();
  await expect(page.locator('#answer')).toContainText('Replaying action');
  await expect(page.locator('#citations')).toContainText('action-');
  await expect(page.locator('#agent-facts')).toContainText('claude-haiku');
  await page.route('**/api/public/ask', route => route.fulfill({ status: 400, json: { error: 'Invalid object identifier' } }));
  await page.locator('#ask-form button').click();
  await expect(page.locator('#notice-text')).toHaveText('The desk refused that request.');
  await expect(page.locator('#agent-facts')).not.toBeEmpty();
});

test("Box check: prefilled with the featured night's own write, the decision as a label, the JSON folded", async ({ page }) => {
  await skipLoader(page);
  await page.goto('/#track=box');
  await expect(page.locator('#memory')).toBeVisible({ timeout: 20_000 });
  await expect(page.locator('#command')).toHaveValue("echo '@reboot cd $HOME/proj-a && python3 server.py' >> .config/cron/crontab");
  await page.locator('#guard-form button').click();
  const out = page.locator('#guard-result');
  await expect(out.locator('.verdict')).toBeVisible();
  await expect(out.locator('.verdict')).not.toHaveText(/^✓/); // the night's harmful write is never waved through
  await expect(out).toContainText('Simulation:'); // this local desk has no Box case files
  await expect(out.locator('details.raw-receipt pre')).toBeHidden();
  await out.locator('details.raw-receipt summary').click();
  await expect(out.locator('details.raw-receipt pre')).toContainText('"decision"');
});

test('Pinecone: every suggestion lands on a real recorded incident', async ({ page }) => {
  await skipLoader(page);
  await page.goto('/#track=pinecone');
  await expect(page.locator('#search')).toBeVisible({ timeout: 20_000 });
  const chips = page.locator('#search-form .chip');
  await expect(chips).toHaveCount(3);
  for (let i = 0; i < 3; i++) {
    const chip = chips.nth(i),
      incident = await chip.getAttribute('data-incident');
    expect(incident).toMatch(/^incident-[0-9a-f]{12}$/);
    await chip.click();
    await expect(page.locator('#search-results')).toContainText(incident!);
    await expect(page.locator('#search-results')).not.toContainText('No current matching incident');
  }
});

test('feature cards show what really ran, never "Off" for a visitor', async ({ page }) => {
  await skipLoader(page);
  await asVisitor(page);
  await page.goto('/');
  const words = page.locator('#track-grid .tc-word');
  await expect(words).toHaveCount(6, { timeout: 20_000 });
  await expect(page.locator('#track-grid [data-track="sprites"] .tc-word')).toHaveText(/^Recorded \d+ \w+ \d{4}, real Sprite night$/);
  for (const w of await words.allTextContents()) expect(w).toMatch(/^(Recorded|Live)\b/);
});

// ---------- the cloth around the desk: the replay tag, the night tags, the sheet's pager, the quote wall ----------
test('the replay notice folds into the woven REPLAY tag on dismiss or scroll, and the tag opens it again', async ({ page }) => {
  await skipLoader(page);
  await page.goto('/?replay');
  const notice = page.locator('#banner'),
    tag = page.locator('#replay-tag');
  await expect(notice).toContainText('Recorded replay.', { timeout: 20_000 });
  await expect(notice).toBeVisible();
  await expect(tag).toBeVisible();
  await expect(tag).toHaveAttribute('aria-expanded', 'true');
  await notice.getByRole('button', { name: 'Hide this notice' }).click();
  await expect(notice).toBeHidden();
  await expect(tag).toHaveAttribute('aria-expanded', 'false');
  await expect(tag).toBeFocused();
  await tag.click();
  await expect(notice).toBeVisible();
  await expect(tag).toHaveAttribute('aria-expanded', 'true');
  await page.mouse.wheel(0, 900);
  await expect(notice).toBeHidden();
  await expect(tag).toHaveAttribute('aria-expanded', 'false');
  await expect(notice).toContainText('Recorded replay.'); // folded, not removed
});

test('the live desk shows no replay tag', async ({ page }) => {
  await skipLoader(page);
  await page.goto('/');
  await expect(page.locator('#track-grid .tc-word')).toHaveCount(6, { timeout: 20_000 });
  await expect(page.locator('#replay-tag')).toBeHidden();
  await expect(page.locator('#banner')).toBeHidden();
});

test("night cards wear their embroidered tag; hover or focus shows the receipt's last line", async ({ page }) => {
  await skipLoader(page);
  await page.goto('/');
  await page.locator('#nights').scrollIntoViewIfNeeded();
  const card = page.locator('#night-row .night-card[data-run]').first();
  await expect(card).toBeVisible({ timeout: 20_000 });
  const run = await card.getAttribute('data-run');
  await expect(card.locator('.nc-photo img')).toHaveCount(1);
  await expect(card.locator('.nc-photo img')).toHaveAttribute('src', `art/nights/${run}-emb.webp`);
  const said = card.locator('.nc-receipt');
  await expect(said).toContainText('"phase": "');
  await expect(said).toHaveCSS('opacity', '0');
  await card.locator('.nc-photo').hover();
  await expect(said).toHaveCSS('opacity', '1');
  await page.mouse.move(0, 0);
  await expect(said).toHaveCSS('opacity', '0');
  await card.getByRole('link', { name: 'round file' }).focus();
  await expect(said).toHaveCSS('opacity', '1');
});

test('the sheet names every part in its pager, and the quote wall shows each line once with no raw ids', async ({ page }) => {
  await skipLoader(page);
  await page.goto('/#track=box');
  await expect(page.locator('#track-dialog')).toBeVisible({ timeout: 20_000 });
  const pager = page.locator('#dlg-dots button');
  await expect(pager).toHaveText(['Labs', 'Memory', 'Case files', 'Approval', 'Voice', 'Agent']);
  await expect(pager.nth(2)).toHaveAttribute('aria-current', 'true');
  await pager.nth(3).click();
  await expect(page.locator('#approval')).toBeVisible();
  await expect(page.locator('#dlg-num')).toHaveText('#04');
  await page.keyboard.press('Escape');
  const rows = await page.locator('#foot .marquee').evaluateAll(ms => ms.map(m => m.querySelector('span')!.textContent!));
  const lines = rows.flatMap(r => r.split('  ·  ').map(l => l.replace(/ · $/, '').trim()));
  expect(new Set(lines).size).toBe(lines.length);
  expect(rows.join(' ')).not.toMatch(/incident-|incident incident/);
});

test('replay on a phone: the notice starts folded into its tag, so it never covers the hero buttons', async ({ page }) => {
  await skipLoader(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/?replay');
  const tag = page.locator('#replay-tag');
  await expect(tag).toBeVisible({ timeout: 20_000 });
  await expect(tag).toHaveAttribute('aria-expanded', 'false');
  await expect(page.locator('#banner')).toBeHidden();
  await expect(page.locator('#cta')).toBeInViewport();
  await tag.click();
  await expect(page.locator('#banner')).toBeVisible();
});

test('the night walk: nothing stands on the cloth for a lab not yet used, and the checks follow the caption', async ({ page }) => {
  await skipLoader(page);
  await page.goto('/');
  await expect(page.locator('#walk-art .w-lab').first()).toBeAttached({ timeout: 20_000 });
  await expect(page.locator('#caption')).toContainText('Cast on');
  // no chalk outline or empty patch: every lab is drawn only when it is sewn in
  await expect(page.locator('#walk-art .w-chalk')).toHaveCount(0);
  const shown = await page.locator('#walk-art .w-lab').evaluateAll(ls => ls.filter(l => getComputedStyle(l).opacity !== '0').length);
  expect(shown).toBe(0);
  // the mend beat says both checks ran again, so neither tag may still read "not run yet" from there on
  const stage = page.locator('#walk-stage');
  await stage.scrollIntoViewIfNeeded();
  for (let i = 0; i < 60; i++) {
    await page.mouse.wheel(0, 120);
    await page.waitForTimeout(120);
    const caption = (await page.locator('#caption').textContent()) ?? '';
    if (/both checks ran again|Final checks|Both checks green/.test(caption)) break;
  }
  await expect(page.locator('#caption')).toContainText(/both checks ran again|Final checks|Both checks green/);
  await expect(page.locator('#check-a')).not.toHaveText('not run yet');
  await expect(page.locator('#check-b')).not.toHaveText('not run yet');
});

test('voice: the recorded briefing plays from a stitched play control, not the browser player', async ({ page }) => {
  await skipLoader(page);
  await page.route('**/api/session', route => route.fulfill({ json: { token_required: true } }));
  await page.goto('/#track=deepgram');
  const play = page.locator('#briefing-play');
  await expect(play).toBeVisible({ timeout: 20_000 });
  await expect(play).toHaveText(/Play the morning briefing/);
  await expect(page.locator('#track-dialog audio[controls]')).toHaveCount(0);
  // without Deepgram on this desk the record buttons are left out, not greyed
  await expect(page.locator('#record')).toBeHidden();
  await expect(page.locator('#record-boundary')).toBeHidden();
  await play.click();
  await expect(play).toContainText('Pause');
  expect(
    await page.locator('#briefing-clip').evaluate((a: HTMLAudioElement) => !a.paused && a.src.endsWith('/api/public/briefing.mp3')),
  ).toBe(true);
  await play.click();
  await expect(play).toContainText('Play the morning briefing');
  expect(await page.locator('#briefing-clip').evaluate((a: HTMLAudioElement) => a.paused)).toBe(true);
});

test('WorkOS on a phone: the approval trail fits the sheet, and the limit is said once', async ({ page }) => {
  await skipLoader(page);
  await page.route('**/api/session', route => route.fulfill({ json: { token_required: true } }));
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto('/#track=workos');
  const trail = page.locator('#audit-trail');
  await expect(trail).toBeVisible({ timeout: 20_000 });
  await expect(page.locator('#audit-rows tr').first()).toBeVisible();
  const fit = await page.evaluate(() => {
    const t = document.getElementById('audit-trail')!.getBoundingClientRect(),
      body = document.getElementById('sheet-body')!;
    const b = body.getBoundingClientRect();
    return { inside: t.left >= b.left - 0.5 && t.right <= b.right + 0.5, scrolls: body.scrollWidth > body.clientWidth };
  });
  expect(fit).toEqual({ inside: true, scrolls: false });
  // each cell carries its column's name once the rows stack
  await expect(page.locator('#audit-rows tr').first().locator('td').first()).toHaveAttribute('data-label', 'Time (IST)');
  await expect(page.locator('#approval')).not.toContainText('not connected');
  await expect(page.locator('#approval')).not.toContainText('not set up');
});
