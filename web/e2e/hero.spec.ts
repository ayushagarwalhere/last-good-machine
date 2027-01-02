import { expect, test } from '@playwright/test';

test('the hero wordmark sews itself, letter by letter, with the thread on the needle', async ({ page }, info) => {
  await page.addInitScript(() => sessionStorage.setItem('lgm-loader-seen', '1'));
  await page.goto('/');
  const hero = page.locator('#hero svg.stitch');
  await expect(hero).toHaveAttribute('role', 'img');
  await expect(hero).toHaveAttribute('aria-label', 'Last Good Machine');
  await expect(hero).toHaveAttribute('data-state', 'sewing');
  // mid-stitch: some letters are finished and some are not started yet
  await page.waitForFunction(() => {
    const ps = [...document.querySelectorAll<SVGPathElement>('#hero mask path')];
    const off = ps.map(p => parseFloat(p.style.strokeDashoffset || '0'));
    return off.some(o => o === 0) && off.some(o => o > 0);
  });
  // the live thread runs from its anchor to the needle on the wordmark
  const thread = page.locator('.thread-overlay .thread-line').first();
  await expect(thread).toHaveAttribute('d', /^M/);
  const box = (await hero.boundingBox())!;
  // one of the live needles (the logo may be sewing too) sits on the wordmark
  const needles = await page.locator('.thread-overlay .needle').evaluateAll(ns => ns.map(n => n.getAttribute('transform') || ''));
  const onHero = needles
    .map(t => t.match(/translate\(([-\d.]+) ([-\d.]+)\)/))
    .filter(Boolean)
    .map(m => ({ x: +m![1], y: +m![2] }))
    .some(p => p.x >= box.x - 4 && p.x <= box.x + box.width + 4 && p.y >= box.y - 8 && p.y <= box.y + box.height + 8);
  expect(onHero, needles.join(' | ')).toBe(true);
  await info.attach('hero mid-stitch', { body: await page.screenshot(), contentType: 'image/png' });
  // and it finishes: every letter sewn
  await expect(hero).toHaveAttribute('data-state', 'sewn', { timeout: 20_000 });
});

test('the thread is let go within 400 ms of a drawing finishing', async ({ page }) => {
  await page.addInitScript(() => sessionStorage.setItem('lgm-loader-seen', '1'));
  await page.goto('/');
  const hero = page.locator('#hero svg.stitch');
  await expect(hero).toHaveAttribute('data-state', 'sewing');
  // the wordmark's own thread (keyed by its mask) is up while it sews
  const key = await hero.locator('mask').getAttribute('id');
  await expect(page.locator(`.thread-overlay .thread-line[data-key="${key}"]`)).toHaveCount(1);
  // from the frame the drawing reads as sewn, time how long its thread stays up
  const held = await page.evaluate(
    k =>
      new Promise<number>(done => {
        const svg = document.querySelector('#hero svg.stitch')!;
        let sewnAt = 0;
        const look = (now: number) => {
          if (!sewnAt && svg.getAttribute('data-state') === 'sewn') sewnAt = now;
          if (sewnAt && !document.querySelector(`.thread-overlay [data-key="${k}"]`)) return done(now - sewnAt);
          requestAnimationFrame(look);
        };
        requestAnimationFrame(look);
      }),
    key,
  );
  expect(held).toBeLessThan(400);
});

test('on a touch screen the needle sews without a thread across the text', async ({ browser, baseURL }) => {
  const ctx = await browser.newContext({ viewport: { width: 375, height: 812 }, isMobile: true, hasTouch: true });
  const page = await ctx.newPage();
  await page.addInitScript(() => sessionStorage.setItem('lgm-loader-seen', '1'));
  await page.goto(`${baseURL}/`);
  await expect(page.locator('#hero svg.stitch')).toHaveAttribute('data-state', 'sewing');
  await expect(page.locator('.thread-overlay .needle').first()).toBeAttached();
  await expect(page.locator('.thread-overlay .thread-line')).toHaveCount(0);
  await ctx.close();
});

test('reduced motion: finished art, no thread, no loader', async ({ browser, baseURL }) => {
  const page = await browser.newPage({ reducedMotion: 'reduce' });
  await page.goto(`${baseURL}/`);
  await expect(page.locator('.loader')).toHaveCount(0);
  await expect(page.locator('.thread-overlay')).toHaveCount(0);
  await expect(page.locator('#hero svg.stitch')).toHaveAttribute('data-state', 'sewn');
});

// The Box card follows docs/box-card.md. These are test fixtures for the browser only, never shown as data.
const BOX = {
  owner_nights_run: 0,
  shared_link: 'https://app.box.com/s/xx1ef8ixcqc99zauqumhlcia3w8w3mpb',
  label: 'Owner-governed nights from Box: not a pre-registered round',
  last_owner_actions: [
    { what: 'edited my-boundaries.txt', line: 'fixture line', recorded: '01 Jan 2027', proof: 'examples/box-live-e/receipt.json' },
  ],
  last_file_written: null,
  owner_note_block: null,
  search_before_repair: null,
  sha1_checks: { passed: 15, failed: 0, sources: [{ what: 'trusted records', passed: 15, failed: 0 }] },
  refused: ['describe', 'move', 'copy', 'tag', 'share'].map(call => ({
    call,
    status: 403,
    said: 'not supported',
    recorded: '01 Jan 2027',
  })),
};

test('the Box card shows what the endpoint returns, and hides when there is none', async ({ page }) => {
  await page.addInitScript(() => sessionStorage.setItem('lgm-loader-seen', '1'));
  await page.route('**/api/public/box', r => r.fulfill({ json: BOX }));
  await page.goto('/');
  const card = page.locator('#box-card');
  await expect(card).toBeVisible({ timeout: 20_000 });
  await card.scrollIntoViewIfNeeded();
  await expect(card.getByRole('link', { name: 'Open the real case files in Box' })).toHaveAttribute('href', BOX.shared_link);
  // zero-state rows stay out: no "Last file LGM wrote" without a file, no "0 nights you started"
  await expect(card).not.toContainText('Last file LGM wrote');
  await expect(card).not.toContainText('nights you started');
  await expect(card).toContainText('15 passed, 0 failed');
  await expect(card.locator('.bc-chip')).toHaveCount(5);
  await expect(card).not.toContainText("Owner's note stopped a write");

  await page.unroute('**/api/public/box');
  await page.route('**/api/public/box', r => r.fulfill({ status: 404, json: { error: 'Not found' } }));
  const answered = page.waitForResponse('**/api/public/box');
  await page.reload();
  await answered;
  await expect(card).toBeHidden();
  // the plain link to the case files stays in the product section either way
  await expect(page.locator('#product .how-link a')).toHaveAttribute('href', BOX.shared_link);
});

test('the first scroll skips the opening and the page scrolls at once', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('.loader')).toBeVisible();
  await page.waitForTimeout(1000);
  await page.mouse.move(700, 450);
  await page.mouse.wheel(0, 800);
  await expect.poll(() => page.evaluate(() => scrollY), { timeout: 1500 }).toBeGreaterThan(0);
  await expect(page.locator('html')).not.toHaveClass(/\bloading\b/);
  await expect(page.locator('.loader')).toHaveCount(0, { timeout: 5000 });
});

test('with no gesture at all, the opening leaves by its cap and the hero buttons take clicks by 3 s', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('.loader')).toBeVisible();
  // measured in the page, from navigation start: the first moment the button is what a click would hit
  const at = await page.evaluate(
    () =>
      new Promise<number>(done => {
        const look = () => {
          const b = document.getElementById('cta')!.getBoundingClientRect();
          const hit = document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2);
          if (hit?.closest('#cta')) return done(performance.now());
          setTimeout(look, 20);
        };
        look();
      }),
  );
  expect(at).toBeLessThan(3000);
  await expect(page.locator('html')).not.toHaveClass(/\bloading\b/);
  await page.locator('#watch-night').click();
  await expect.poll(() => page.evaluate(() => scrollY), { timeout: 5000 }).toBeGreaterThan(0);
  await expect(page.locator('.loader')).toHaveCount(0);
});

test('reduced motion: the prerendered opening is never shown, even before the script runs', async ({ browser, baseURL }) => {
  const ctx = await browser.newContext({ reducedMotion: 'reduce', javaScriptEnabled: false });
  const page = await ctx.newPage();
  await page.goto(`${baseURL}/`);
  await expect(page.locator('.loader')).toBeAttached();
  await expect(page.locator('.loader')).toBeHidden();
  await expect(page.locator('#cta')).toBeVisible();
  await ctx.close();
});

test('on a software renderer the WebGL linen never mounts and the static linen stays', async ({ page }) => {
  await page.addInitScript(() => sessionStorage.setItem('lgm-loader-seen', '1'));
  await page.goto('/');
  // headless Chromium renders WebGL in software (SwiftShader); a browser with a real GPU cannot check this
  const renderer = await page.evaluate(() => {
    const gl = document.createElement('canvas').getContext('webgl');
    const info = gl?.getExtension('WEBGL_debug_renderer_info');
    return gl ? String(gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER)) : 'none';
  });
  test.skip(!/swiftshader|llvmpipe|software|basic render|none/i.test(renderer), `a hardware renderer: ${renderer}`);
  // the linen would mount within the idle callback's 4 s timeout of the page opening
  await page.waitForTimeout(6000);
  await expect(page.locator('canvas')).toHaveCount(0);
  expect(await page.evaluate(() => getComputedStyle(document.body).backgroundImage)).toContain('linen.jpg');
});

test('after the opening the wheel scrolls the page', async ({ page }) => {
  await page.addInitScript(() => sessionStorage.setItem('lgm-loader-seen', '1'));
  await page.goto('/');
  await page.waitForTimeout(1000);
  await page.mouse.move(700, 450);
  await page.mouse.wheel(0, 800);
  await expect.poll(() => page.evaluate(() => scrollY), { timeout: 2000 }).toBeGreaterThan(0);
});

test('with no animation frames at all, the wheel still scrolls natively', async ({ page }) => {
  // a starved or dead frame loop: smooth scrolling must hand the wheel back to the browser
  await page.addInitScript(() => {
    sessionStorage.setItem('lgm-loader-seen', '1');
    window.requestAnimationFrame = () => 0;
  });
  await page.goto('/');
  await page.waitForTimeout(1000);
  await page.mouse.move(700, 450);
  await expect
    .poll(
      async () => {
        await page.mouse.wheel(0, 400);
        return page.evaluate(() => scrollY);
      },
      { timeout: 5000, intervals: [400] },
    )
    .toBeGreaterThan(0);
});
