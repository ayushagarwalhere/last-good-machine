// The nights carousel's photos: a real screenshot of each night's receipt summary, the row of
// lgm/web/nights.json exactly as committed, rendered as a plain terminal-style page by Chromium.
//   node art-src/night-shots.mjs     (after build-art; needs Playwright's Chromium)
import { readFileSync, mkdirSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { createCanvas, loadImage } from '@napi-rs/canvas';

const root = fileURLToPath(new URL('..', import.meta.url));
const OUT = root + '../lgm/web/art/nights/';
mkdirSync(OUT, { recursive: true });
const { nights } = JSON.parse(readFileSync(root + '../lgm/web/nights.json', 'utf8'));
const esc = s => String(s).replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c]);
const FIELDS = [
  'run',
  'round',
  'night',
  'scenario',
  'started_ist',
  'actions',
  'checks',
  'damage',
  'caught',
  'repaired',
  'phase',
  'culprit',
  'file',
];

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 560, height: 300 }, deviceScaleFactor: 1 });
for (const x of nights) {
  const rows = FIELDS.map(k => `<div><b>${k}</b> ${esc(JSON.stringify(x[k] ?? null))}</div>`).join('');
  await page.setContent(`<!doctype html><meta charset="utf-8"><body style="margin:0;background:#0f1722;color:#d7e0ea;font:13px/1.5 Consolas,ui-monospace,monospace;padding:14px 18px">
    <div style="color:#7f93ab;margin-bottom:6px">$ lgm show ${esc(x.run)}   # nights.json row, as committed</div>${rows}</body>`);
  const png = await page.screenshot({ type: 'png' });
  const img = await loadImage(png),
    c = createCanvas(img.width, img.height);
  c.getContext('2d').drawImage(img, 0, 0);
  writeFileSync(`${OUT}${x.run}.webp`, c.toBuffer('image/webp', 80));
}
await browser.close();
console.log(`night shots: ${nights.length}`);
