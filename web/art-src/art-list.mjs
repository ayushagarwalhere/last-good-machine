// Every embroidered piece on the desk. Artboards: 1366 wide on a desktop, 375 on a phone.
// Words come from src/content.ts (the statement) and lgm/web/nights.json (the night cards), so the
// stitched text can never drift from the text the page reads out.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { THREAD } from './render.mjs';

const root = fileURLToPath(new URL('..', import.meta.url));

/** The loader statement, read from content.ts so the stitched lines and the screen-reader text agree. */
export function statement() {
  const src = readFileSync(root + 'src/content.ts', 'utf8');
  const block = src.match(/export const STATEMENT = \[([\s\S]*?)\];/);
  if (!block) throw new Error('STATEMENT not found in src/content.ts');
  const lines = [...block[1].matchAll(/'([^']*)'/g)].map(m => m[1]);
  if (lines.length < 7 || lines.length > 8) throw new Error(`the statement has ${lines.length} lines; the loader wants 7 or 8`);
  return lines;
}

/** Greedy word wrap to at most `max` characters a row. */
export function wrap(text, max) {
  const rows = [];
  let row = '';
  for (const word of text.split(' ')) {
    if (row && (row + ' ' + word).length > max) {
      rows.push(row);
      row = word;
    } else row = row ? row + ' ' + word : word;
  }
  if (row) rows.push(row);
  return rows;
}

const S = statement();
const loaderPc = [
  ...S.map((text, i) => ({ text, cap: 30, y: 104 + i * 62, width: 5, pitch: 1.5, tracking: 3, end: true })),
  { text: 'LAST GOOD MACHINE', cap: 64, y: 640, width: 11, pitch: 2, tracking: 8, end: true },
];
const loaderSp = [];
{
  let y = 64;
  for (const text of S) {
    const rows = wrap(text, 24);
    rows.forEach((r, k) => {
      loaderSp.push({ text: r, cap: 13, y, width: 2.4, pitch: 1.2, tracking: 1.5, end: k === rows.length - 1 });
      y += 24;
    });
    y += 14;
  }
  loaderSp.push({ text: 'LAST GOOD', cap: 30, y: y + 30, width: 5.5, pitch: 1.5, tracking: 3 });
  loaderSp.push({ text: 'MACHINE', cap: 30, y: y + 76, width: 5.5, pitch: 1.5, tracking: 3, end: true });
}
const loaderSpH = loaderSp.at(-1).y + 40;

const title = (id, text, label) => ({
  id,
  kind: 'satin',
  w: 1100,
  h: 130,
  scale: 1.5,
  seed: id.length * 13,
  label,
  lines: [{ text, cap: 86, y: 108, width: 15, pitch: 2.2, tracking: 10 }],
});

const NAV = [
  { n: 1, text: 'LAST GOOD MACHINE', size: 30 },
  { n: 2, text: 'NIGHT 9', size: 30 },
  { n: 3, text: 'HOW IT WORKS', size: 30 },
  { n: 4, text: 'NIGHTS', size: 19 },
  { n: 5, text: 'FILM', size: 19 },
];
const nav = white =>
  NAV.map(({ n, text, size }) => ({
    id: `${white ? 'navw' : 'nav'}-${n}`,
    kind: 'slab',
    h: Math.round(size * 1.3),
    scale: 2.5,
    seed: n + (white ? 50 : 0),
    label: text,
    color: white ? THREAD.white : THREAD.main,
    pad: 3,
    lines: [{ text, size, y: Math.round(size * 1.02) }],
  }));

const strike = white => ({
  id: white ? 'strike-w' : 'strike',
  kind: 'custom',
  w: 300,
  h: 24,
  scale: 2,
  seed: white ? 91 : 90,
  label: '',
  draw: e => {
    // one hand-laid strike-through: a little uphill, not ruler-straight
    const line = [];
    for (let x = 2; x <= 298; x += 6) line.push({ x, y: 14 - x * 0.012 + Math.sin(x / 37) * 0.9 });
    e.satin([line], { width: 2.4, pitch: 1.1, color: white ? THREAD.white : THREAD.main, jumps: 'none', corner: 80 });
    return e;
  },
});

/** The night cards' embroidered twins, one per row of nights.json. */
function nightCards() {
  const { nights } = JSON.parse(readFileSync(root + '../lgm/web/nights.json', 'utf8'));
  return nights.map((x, i) => {
    const round = x.round.startsWith('Post hoc') ? `RERUN ${x.round.replace('Post hoc ', '')}` : x.round.toUpperCase();
    return {
      id: `nights/${x.run}-emb`,
      kind: 'custom',
      w: 280,
      h: 150,
      scale: 2,
      seed: 300 + i,
      label: '',
      index: false,
      draw: (e, { satinLines }) => {
        const border = [
          [
            { x: 10, y: 10 },
            { x: 270, y: 10 },
            { x: 270, y: 140 },
            { x: 10, y: 140 },
            { x: 10, y: 10 },
          ],
        ];
        for (const b of border) e.running(b, { color: THREAD.mid, width: 1.8, length: 7, gap: 4 });
        e.last = null;
        satinLines(
          e,
          [
            { text: round, cap: 15, y: 44, width: 3, pitch: 1.2, tracking: 2 },
            { text: `NIGHT ${x.night}`, cap: 34, y: 94, width: 6, pitch: 1.5, tracking: 4 },
            { text: x.scenario.toUpperCase(), cap: 13, y: 126, width: 2.6, pitch: 1.1, tracking: 2, color: THREAD.mid },
          ],
          { color: THREAD.main },
        );
        return e;
      },
    };
  });
}

export const ART = [
  {
    id: 'hero-pc',
    kind: 'satin',
    w: 1366,
    h: 400,
    scale: 1.5,
    seed: 7,
    label: 'Last Good Machine',
    lines: [
      { text: 'LAST GOOD', cap: 150, y: 172, width: 30, tracking: 12 },
      { text: 'MACHINE', cap: 140, y: 372, width: 28, tracking: 30 },
    ],
  },
  {
    id: 'hero-sp',
    kind: 'satin',
    w: 375,
    h: 330,
    scale: 3,
    seed: 8,
    label: 'Last Good Machine',
    lines: [
      { text: 'LAST', cap: 78, y: 96, width: 15, pitch: 2.2, tracking: 6 },
      { text: 'GOOD', cap: 78, y: 204, width: 15, pitch: 2.2, tracking: 6 },
      { text: 'MACHINE', cap: 62, y: 306, width: 12, pitch: 2, tracking: 4 },
    ],
  },
  {
    id: 'loader-pc',
    kind: 'satin',
    w: 1366,
    h: 700,
    scale: 1.25,
    seed: 11,
    label: 'Last Good Machine: what it does',
    groups: true,
    lines: loaderPc,
  },
  {
    id: 'loader-sp',
    kind: 'satin',
    w: 375,
    h: loaderSpH,
    scale: 2.5,
    seed: 12,
    label: 'Last Good Machine: what it does',
    groups: true,
    lines: loaderSp,
  },
  {
    id: 'logo',
    kind: 'custom',
    w: 132,
    h: 64,
    scale: 3,
    seed: 21,
    label: 'LGM',
    draw: (e, { satinLines }) => {
      const oval = [];
      for (let k = 0; k <= 64; k++) {
        const a = (k / 64) * Math.PI * 2;
        oval.push({ x: 66 + Math.cos(a) * 60, y: 32 + Math.sin(a) * 27 });
      }
      e.running(oval, { color: THREAD.main, width: 1.8, length: 6, gap: 3 });
      e.last = null;
      satinLines(e, [{ text: 'LGM', cap: 28, y: 46, width: 6, pitch: 1.5, tracking: 5 }], { color: THREAD.main });
      return e;
    },
  },
  ...nav(false),
  ...nav(true),
  strike(false),
  strike(true),
  {
    id: 'night9',
    kind: 'satin',
    w: 96,
    h: 560,
    scale: 2,
    seed: 31,
    label: 'Night 9',
    lines: [...'NIGHT']
      .map((ch, i) => ({ text: ch, cap: 60, y: 76 + i * 86, width: 11, pitch: 1.9 }))
      .concat([{ text: '9', cap: 66, y: 76 + 5 * 86 + 20, width: 12, pitch: 1.9 }]),
  },
  ...['story-1', 'story-2', 'story-3', 'story-4', 'story-5', 'story-6', 'story-7', 'story-8', 'movie'].map((id, i) => ({
    id,
    kind: 'drawing',
    drawing: id,
    scale: 1.5,
    seed: 40 + i,
  })),
  {
    id: 'play',
    kind: 'custom',
    w: 250,
    h: 84,
    scale: 2.5,
    seed: 51,
    label: 'Play',
    draw: (e, { satinLines }) => {
      satinLines(e, [{ text: 'PLAY', cap: 44, y: 64, width: 8, pitch: 1.6, tracking: 6, x: 8 }], { align: 'left', color: THREAD.main });
      const ring = [];
      for (let k = 0; k <= 48; k++) {
        const a = (k / 48) * Math.PI * 2 - Math.PI / 2;
        ring.push({ x: 206 + Math.cos(a) * 30, y: 42 + Math.sin(a) * 30 });
      }
      e.last = null;
      e.satin([ring], { width: 5, pitch: 1.4, color: THREAD.main, corner: 80, jumps: 'none' });
      e.fill(
        [
          [
            { x: 197, y: 28 },
            { x: 222, y: 42 },
            { x: 197, y: 56 },
          ],
        ],
        { color: THREAD.main, angle: 90, spacing: 1.2, length: 6, maskEvery: 3 },
      );
      return e;
    },
  },
  {
    id: 'ten',
    kind: 'satin',
    w: 240,
    h: 190,
    scale: 2,
    seed: 61,
    label: '10',
    lines: [{ text: '10', cap: 150, y: 172, width: 26, pitch: 2.2, tracking: 14 }],
  },
  {
    id: 'number',
    kind: 'satin',
    w: 1100,
    h: 300,
    scale: 1.5,
    seed: 71,
    label: '95 of 95',
    lines: [{ text: '95/95', cap: 230, y: 270, width: 40, pitch: 2.6, tracking: 20 }],
  },
  title('walk-title', 'ACTION BY ACTION', 'Action by action'),
  title('concept-title', 'WHAT IT DOES', 'What it does'),
  title('product-title', 'HOW IT WORKS', 'How it works'),
  title('nights-title', 'THE NIGHTS', 'The nights'),
  {
    id: 'pagetop',
    kind: 'custom',
    w: 96,
    h: 96,
    scale: 3,
    seed: 81,
    label: 'Back to the top',
    draw: e => {
      const ring = [];
      for (let k = 0; k <= 48; k++) {
        const a = (k / 48) * Math.PI * 2 + Math.PI / 2;
        ring.push({ x: 48 + Math.cos(a) * 42, y: 48 + Math.sin(a) * 42 });
      }
      e.satin([ring], { width: 5, pitch: 1.4, color: THREAD.white, corner: 80, jumps: 'none' });
      e.last = null;
      e.satin(
        [
          [
            { x: 48, y: 70 },
            { x: 48, y: 26 },
          ],
          [
            { x: 32, y: 42 },
            { x: 48, y: 26 },
            { x: 64, y: 42 },
          ],
        ],
        { width: 6, pitch: 1.4, color: THREAD.white, corner: 100, jumps: 'none' },
      );
      return e;
    },
  },
  {
    id: 'foot-pc',
    kind: 'satin',
    w: 1366,
    h: 400,
    scale: 1.5,
    seed: 91,
    label: 'Last Good Machine',
    color: THREAD.white,
    lines: [
      { text: 'LAST GOOD', cap: 150, y: 172, width: 30, tracking: 12 },
      { text: 'MACHINE', cap: 140, y: 372, width: 28, tracking: 30 },
    ],
  },
  {
    id: 'foot-sp',
    kind: 'satin',
    w: 375,
    h: 330,
    scale: 3,
    seed: 92,
    label: 'Last Good Machine',
    color: THREAD.white,
    lines: [
      { text: 'LAST', cap: 78, y: 96, width: 15, pitch: 2.2, tracking: 6 },
      { text: 'GOOD', cap: 78, y: 204, width: 15, pitch: 2.2, tracking: 6 },
      { text: 'MACHINE', cap: 62, y: 306, width: 12, pitch: 2, tracking: 4 },
    ],
  },
  // running-stitch border tiles for the story panels (repeated by CSS, sewn in by a clip reveal)
  ...[
    ['run-h', 240, 10],
    ['run-v', 10, 240],
  ].map(([id, w, h], i) => ({
    id,
    kind: 'custom',
    w,
    h,
    scale: 2,
    seed: 95 + i,
    label: '',
    index: false,
    draw: e => {
      // a tile must repeat seamlessly: the dashes start and end half a gap in from each edge
      const horizontal = w > h,
        len = horizontal ? w : h,
        line = [];
      for (let t = 2; t <= len - 2; t += 4) line.push(horizontal ? { x: t, y: h / 2 } : { x: w / 2, y: t });
      e.running(line, { color: THREAD.main, width: 2, length: 18, gap: 2 });
      return e;
    },
  })),
  ...nightCards(),
];
