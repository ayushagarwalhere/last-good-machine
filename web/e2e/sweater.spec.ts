// Ugly sweater mode and the night's sweater links, in a real browser against `lgm serve`.
// The mode is the visitor's choice: off by default, remembered, CSS only (no island re-rendered, no
// layout moved under the scroll code), and its jingle on the snag only sounds with Sound on.
import { expect, test, type Page } from '@playwright/test';

async function open(page: Page) {
  // a public visitor (no operator token), so the desk features its committed night
  await page.route('**/api/session', route => route.fulfill({ json: { token_required: true } }));
  await page.addInitScript(() => {
    sessionStorage.setItem('lgm-loader-seen', '1');
    // Record every oscillator the page starts, so a test can tell which sounds played.
    const started: number[] = [];
    (window as unknown as { __hz: number[] }).__hz = started;
    const create = AudioContext.prototype.createOscillator;
    AudioContext.prototype.createOscillator = function () {
      const o = create.call(this);
      const start = o.start.bind(o);
      o.start = (...args: Parameters<OscillatorNode['start']>) => {
        started.push(o.frequency.value);
        start(...args);
      };
      return o;
    };
  });
  await page.goto('/');
  await expect(page.locator('#walk-art svg')).toBeVisible({ timeout: 30_000 });
}

const mode = (page: Page) => page.evaluate(() => document.documentElement.dataset.ugly);
const tinsel = (page: Page) =>
  page.evaluate(() => {
    const s = getComputedStyle(document.body, '::before');
    return { image: s.backgroundImage, animation: s.animationName };
  });
/** Walk the night from the top of its section to past the end, the way a visitor scrolls. */
async function scrollThroughWalk(page: Page) {
  await page.locator('#walk').scrollIntoViewIfNeeded();
  for (let i = 0; i < 30; i++) {
    await page.mouse.wheel(0, 160);
    await page.waitForTimeout(80);
  }
  await page.waitForTimeout(800);
}
const jingled = (page: Page) => page.evaluate(() => (window as unknown as { __hz: number[] }).__hz.filter(hz => hz > 2500).length);

test('ugly sweater mode is off by default, remembered, and changes no layout', async ({ page }) => {
  await open(page);
  const toggle = page.locator('#ugly');
  await expect(toggle).toHaveAttribute('aria-pressed', 'false');
  await expect(toggle).toHaveText('Ugly sweater: off');
  expect(await mode(page)).toBe('off');
  expect((await tinsel(page)).image).toBe('none');

  // let the desk finish filling its islands below the fold before measuring the page
  await expect
    .poll(
      async () => {
        const h = await page.evaluate(() => document.documentElement.scrollHeight);
        await page.waitForTimeout(1500);
        return h === (await page.evaluate(() => document.documentElement.scrollHeight));
      },
      { timeout: 60_000 },
    )
    .toBe(true);
  const walkCaption = await page.locator('#caption').textContent();
  const before = await page.evaluate(() => {
    // mark the desk's rendered walk: a re-render would replace the node and lose the mark
    document.querySelector('#walk-art svg')!.setAttribute('data-e2e-mark', '1');
    return {
      height: document.documentElement.scrollHeight,
      walk: document.getElementById('walk')!.getBoundingClientRect().top + scrollY,
      same: true,
    };
  });
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-pressed', 'true');
  await expect(toggle).toHaveText('Ugly sweater: on');
  expect(await mode(page)).toBe('on');
  expect((await tinsel(page)).image).toContain('repeating-linear-gradient');
  expect(await page.evaluate(() => localStorage.getItem('lgm-ugly'))).toBe('on');
  // CSS only: same page height, same section offsets, the desk's island nodes untouched
  const after = await page.evaluate(() => ({
    height: document.documentElement.scrollHeight,
    walk: document.getElementById('walk')!.getBoundingClientRect().top + scrollY,
    same: document.querySelector('#walk-art svg')?.getAttribute('data-e2e-mark') === '1',
  }));
  expect(after).toEqual(before);
  await expect(page.locator('#caption')).toHaveText(walkCaption ?? '');

  await page.reload();
  await expect(page.locator('#ugly')).toHaveAttribute('aria-pressed', 'true');
  expect(await mode(page)).toBe('on');
  await page.locator('#ugly').click();
  expect(await mode(page)).toBe('off');
  expect(await page.evaluate(() => localStorage.getItem('lgm-ugly'))).toBe('off');
});

test('reduced motion: ugly mode draws its tinsel still', async ({ browser }) => {
  const page = await browser.newPage({ reducedMotion: 'reduce' });
  await page.addInitScript(() => localStorage.setItem('lgm-ugly', 'on'));
  await page.goto('/');
  await expect.poll(() => mode(page)).toBe('on');
  const s = await tinsel(page);
  expect(s.image).toContain('repeating-linear-gradient');
  expect(s.animation).toBe('none');
  await page.close();
});

test('the jingle on the snag plays only in ugly mode with Sound on', async ({ page }) => {
  test.slow(); // two wheel walks through the pinned night: about 40 s idle, past 2 min on a loaded laptop
  await open(page);
  await page.locator('#ugly').click();
  await scrollThroughWalk(page); // Sound is off: nothing may play
  expect(await jingled(page)).toBe(0);

  await page.evaluate(() => scrollTo(0, 0));
  await page.locator('#sound').click();
  await scrollThroughWalk(page);
  await expect.poll(() => jingled(page)).toBeGreaterThan(0);
});

test('without ugly mode the snag stays silent', async ({ page }) => {
  await open(page);
  await page.locator('#sound').click();
  await scrollThroughWalk(page);
  expect(await jingled(page)).toBe(0);
});

test("the night's sweater: links under the walk, the chart and the share page", async ({ page, request }) => {
  await open(page);
  const links = page.locator('#sweater-links');
  await expect(links).toBeVisible();
  const png = await page.locator('#sweater-png').getAttribute('href');
  expect(png).toMatch(/^api\/public\/nights\/run-[a-z0-9]+\/knit\.png$/);
  expect(await page.locator('#sweater-svg').getAttribute('download')).toMatch(/-sweater\.svg$/);
  const chart = await request.get('/' + png);
  expect(chart.headers()['content-type']).toBe('image/png');
  const share = await page.locator('#sweater-share').getAttribute('href');
  expect(share).toMatch(/^nights\/run-[a-z0-9]+$/);
  await page.goto('/' + share);
  await expect(page.locator('meta[property="og:image"]')).toHaveAttribute('content', /\/api\/public\/nights\/run-[a-z0-9]+\/wear\.png$/);
  const img = page.locator('main img');
  await expect.poll(() => img.evaluate(i => (i as HTMLImageElement).naturalWidth)).toBeGreaterThan(1000);
});
