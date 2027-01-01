// Build every embroidered image of the desk and its reveal masks.
//   node art-src/build-art.mjs [id ...]      (no ids: build all)
// Writes ../lgm/web/art/<id>.webp (the embroidery) and <id>.json (mask paths, in sew order) straight into the
// committed art: that folder is the one source, and the page build never touches it.
import { writeFileSync, mkdirSync, readFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { Embroidery, THREAD } from './render.mjs';
import { strokeText, shift, outlineText } from './lettering.mjs';
import { linen, denim } from './textures.mjs';
import { drawings } from './drawings.mjs';
import { ART } from './art-list.mjs';

const root = fileURLToPath(new URL('..', import.meta.url));
const OUT = root + '../lgm/web/art/';
mkdirSync(OUT, { recursive: true });
const SLAB = root + 'art-src/fonts/ZillaSlab-Bold.ttf';

/** Satin text lines centred (or left-aligned) on the artboard. */
function satinLines(e, lines, { align = 'center', x = 0, color, groups = false }) {
  for (const L of lines) {
    e.last = null; // a new line starts clean: no thread across the board
    let laid = strokeText(L.text, { capHeight: L.cap, baseline: L.y, tracking: L.tracking ?? 0 });
    const room = e.w - 2 * (L.margin ?? 16) - L.width;
    if (laid.width > room) {
      // never clip a word at the artboard edge: shrink the line to fit, or fail the build
      if (L.fit === false)
        throw new Error(`"${L.text}" is ${laid.width.toFixed(0)} wide; the ${e.w} artboard has room for ${room.toFixed(0)}`);
      const k = room / laid.width;
      laid = strokeText(L.text, { capHeight: L.cap * k, baseline: L.y, tracking: (L.tracking ?? 0) * k });
    }
    const dx = align === 'center' ? (e.w - laid.width) / 2 - laid.left : (L.x ?? x) - laid.left;
    const letters = shift(laid.letters, dx);
    for (const letter of letters) {
      e.satin(letter.strokes, { width: L.width, pitch: L.pitch ?? 2.3, color: L.color ?? color, jumps: L.jumps ?? 'between' });
    }
    if (groups && (L.end ?? true)) e.nextGroup();
  }
}

/** Fill-stitch slab-serif text (nav items, buttons). */
function slabText(e, text, { size, x, y, color, angle = 8 }) {
  const { letters } = outlineText(text, { file: SLAB, size, x, baseline: y, tracking: size * 0.02 });
  for (const l of letters)
    if (l.polys.length) e.fill(l.polys, { color, angle, spacing: Math.max(0.9, size / 26), length: size / 5, maskEvery: 3 });
  return letters;
}

const builders = {
  satin: spec => {
    const e = new Embroidery(spec);
    satinLines(e, spec.lines, spec);
    return e;
  },
  slab: spec => {
    // the artboard is as wide as the word (nav items are images sized to their own text)
    const pad = spec.pad ?? 4;
    const w =
      spec.w ??
      Math.ceil(
        Math.max(...spec.lines.map(L => outlineText(L.text, { file: SLAB, size: L.size, baseline: L.y, tracking: L.size * 0.02 }).width)) +
          pad * 2,
      );
    spec = { ...spec, w, lines: spec.lines.map(L => ({ x: pad, ...L })) };
    const e = new Embroidery(spec);
    for (const L of spec.lines) slabText(e, L.text, { ...L, color: L.color ?? spec.color });
    if (spec.strike) e.satin([spec.strike], { width: 3.2, pitch: 1.4, color: spec.color, jumps: 'none' });
    return e;
  },
  drawing: spec => {
    const d = drawings[spec.drawing];
    if (!d) throw new Error(`no drawing ${spec.drawing}`);
    const e = new Embroidery({ ...spec, w: d.w, h: d.h, label: spec.label ?? d.label });
    e.drawing(d.strokes, spec);
    return e;
  },
  custom: spec => spec.draw(new Embroidery(spec), { satinLines, slabText, THREAD }),
};

const want = process.argv.slice(2);
const INDEX = root + 'src/art/index.json';
mkdirSync(root + 'src/art', { recursive: true });
// a partial build keeps the other entries
const index = want.length && existsSync(INDEX) ? JSON.parse(readFileSync(INDEX, 'utf8')) : {};
for (const spec of ART) {
  if (want.length && !want.includes(spec.id)) continue;
  const t = Date.now();
  const e = builders[spec.kind](spec);
  const out = e.save({
    png: `${OUT}${spec.id}.webp`,
    json: spec.index === false ? null : `${OUT}${spec.id}.json`,
    src: `art/${spec.id}.webp`,
  });
  if (spec.index !== false) index[spec.id] = { w: out.w, h: out.h, label: out.label };
  console.log(`${spec.id}: ${out.paths.length} mask paths, ${Date.now() - t} ms`);
}
writeFileSync(INDEX, JSON.stringify(Object.fromEntries(Object.entries(index).sort()), null, 1) + '\n');
if (!want.length || want.includes('textures')) {
  writeFileSync(`${OUT}linen.jpg`, linen().toBuffer('image/jpeg', 82));
  writeFileSync(`${OUT}denim.jpg`, denim().toBuffer('image/jpeg', 82));
  console.log('textures: linen.jpg, denim.jpg');
}
