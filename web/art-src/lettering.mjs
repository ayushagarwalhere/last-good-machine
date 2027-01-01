// Lettering: single-stroke (Hershey) centrelines for satin text, opentype.js outlines for fill-stitch text.
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import opentype from 'opentype.js';
import { parsePath } from './geometry.mjs';

const require = createRequire(import.meta.url);
const CAP = 662; // Hershey Sans 1-stroke cap height in font units

const fonts = new Map();
/** Glyph map of a Hershey SVG font: char -> {adv, strokes: [[{x,y}]]} in font units, y up. */
export function hershey(name = 'HersheySans1') {
  if (fonts.has(name)) return fonts.get(name);
  const svg = readFileSync(require.resolve(`hersheytext/svg_fonts/${name}.svg`), 'utf8');
  const map = new Map();
  const unesc = u =>
    u
      .replace(/&#x([0-9a-f]+);/gi, (_, h) => String.fromCodePoint(parseInt(h, 16)))
      .replace(/&quot;/g, '"')
      .replace(/&amp;/g, '&')
      .replace(/&lt;/g, '<')
      .replace(/&gt;/g, '>')
      .replace(/&apos;/g, "'");
  for (const m of svg.matchAll(/<glyph\s+unicode="([^"]*)"[^>]*?horiz-adv-x="([\d.]+)"(?:[^>]*?\sd="([^"]*)")?/g)) {
    map.set(unesc(m[1]), { adv: Number(m[2]), strokes: m[3] ? parsePath(m[3], 4) : [] });
  }
  fonts.set(name, map);
  return map;
}

/**
 * Lay out one line of satin text.
 * @returns {{letters: {char:string, strokes:{x:number,y:number}[][]}[], width:number}}
 */
export function strokeText(text, { capHeight, x = 0, baseline, tracking = 0, font = 'HersheySans1' }) {
  const g = hershey(font),
    k = capHeight / CAP,
    letters = [];
  let pen = x;
  for (const ch of text) {
    const glyph = g.get(ch) || g.get(ch.toUpperCase());
    if (!glyph) throw new Error(`no glyph for "${ch}" in ${font}`);
    letters.push({ char: ch, strokes: glyph.strokes.map(s => s.map(p => ({ x: pen + p.x * k, y: baseline - p.y * k }))) });
    pen += glyph.adv * k + tracking;
  }
  // Hershey glyphs carry side bearings; measure the inked extent so lines can be centred.
  const xs = letters.flatMap(l => l.strokes.flat().map(p => p.x));
  const left = xs.length ? Math.min(...xs) : x,
    right = xs.length ? Math.max(...xs) : x;
  return { letters, width: right - left, left, right };
}

/** Shift every point of laid-out letters by dx. */
export function shift(letters, dx, dy = 0) {
  return letters.map(l => ({ ...l, strokes: l.strokes.map(s => s.map(p => ({ x: p.x + dx, y: p.y + dy }))) }));
}

const outline = new Map();
/** Outline polygons per letter from an OpenType font (for fill-stitch lettering). */
export function outlineText(text, { file, size, x = 0, baseline, tracking = 0 }) {
  if (!outline.has(file)) {
    const buf = readFileSync(file);
    outline.set(file, opentype.parse(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength)));
  }
  const font = outline.get(file),
    letters = [];
  let pen = x;
  for (const ch of text) {
    const glyph = font.charToGlyph(ch);
    const path = glyph.getPath(pen, baseline, size);
    const d = path.commands
      .map(c => (c.type === 'Z' ? 'Z' : `${c.type} ${[c.x1, c.y1, c.x2, c.y2, c.x, c.y].filter(v => v !== undefined).join(' ')}`))
      .join(' ');
    letters.push({ char: ch, polys: d.trim() ? parsePath(d, 0.8) : [] });
    pen += (glyph.advanceWidth / font.unitsPerEm) * size + tracking;
  }
  return { letters, width: pen - x - tracking };
}
