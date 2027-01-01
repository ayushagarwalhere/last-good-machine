import { describe, expect, it } from 'vitest';
import {
  contourUnderlay,
  dLength,
  parsePath,
  polyLength,
  resample,
  rng,
  runningStitch,
  satinColumn,
  splitAtCorners,
  subtractSpans,
  tatamiFill,
  toD,
} from './geometry.mjs';
import { hide } from './drawings.mjs';
import { Embroidery } from './render.mjs';
import { strokeText } from './lettering.mjs';

describe('paths and lengths', () => {
  it('parses absolute M/L/C/Q/Z and refuses anything else', () => {
    const [line] = parsePath('M 0 0 L 30 40');
    expect(polyLength(line)).toBeCloseTo(50);
    const [curve] = parsePath('M 0 0 Q 50 50 100 0', 0.5);
    expect(polyLength(curve)).toBeGreaterThan(100);
    expect(parsePath('M 0 0 L 10 0 L 10 10 Z')[0].at(-1)).toEqual({ x: 0, y: 0 });
    expect(() => parsePath('m 0 0 l 1 1')).toThrow();
  });
  it('the mask path length equals the needle path length', () => {
    const pts = [
      { x: 0, y: 0 },
      { x: 3, y: 4 },
      { x: 3, y: 10 },
    ];
    expect(dLength(toD(pts))).toBeCloseTo(polyLength(pts));
  });
  it('resamples at a fixed step', () => {
    const pts = resample(
      [
        { x: 0, y: 0 },
        { x: 100, y: 0 },
      ],
      10,
    );
    expect(pts.length).toBe(11);
  });
  it('splits a stroke at a sharp corner only', () => {
    const v = [
      { x: 0, y: 0 },
      { x: 50, y: 100 },
      { x: 100, y: 0 },
    ];
    // it runs on the glyph's own points (render.mjs), before any resampling
    expect(splitAtCorners(v, 55).length).toBe(2);
    expect(
      splitAtCorners(
        resample(
          [
            { x: 0, y: 0 },
            { x: 100, y: 0 },
          ],
          5,
        ),
        55,
      ).length,
    ).toBe(1);
  });
});

describe('satin', () => {
  it('swings rail to rail across the stroke, within width plus overshoot', () => {
    const centre = [
      { x: 0, y: 0 },
      { x: 0, y: 200 },
    ];
    const zig = satinColumn(centre, { width: 20, pitch: 2, random: rng(3) });
    expect(zig.length).toBeGreaterThan(150);
    let alternating = 0;
    for (let k = 0; k < zig.length; k++) {
      expect(Math.abs(zig[k].x)).toBeLessThanOrEqual(10 * 1.09 + 20 * 0.1 + 1);
      if (k && Math.sign(zig[k].x) !== Math.sign(zig[k - 1].x)) alternating++;
    }
    expect(alternating / (zig.length - 1)).toBeGreaterThan(0.95);
  });
  it('is deterministic for a seed', () => {
    const a = satinColumn(
      [
        { x: 0, y: 0 },
        { x: 50, y: 0 },
      ],
      { width: 8, pitch: 2, random: rng(9) },
    );
    const b = satinColumn(
      [
        { x: 0, y: 0 },
        { x: 50, y: 0 },
      ],
      { width: 8, pitch: 2, random: rng(9) },
    );
    expect(a).toEqual(b);
  });
});

describe('machine satin', () => {
  const arc = [];
  for (let k = 0; k <= 60; k++) {
    const a = (k / 60) * Math.PI;
    arc.push({ x: 100 + Math.cos(a) * 60, y: 100 + Math.sin(a) * 60 });
  }
  it('keeps the density on the outer rail of a curve', () => {
    const zig = satinColumn(arc, { width: 20, pitch: 2, jitter: 0, overshoot: 0, random: rng(4) });
    const outer = zig.filter(p => Math.hypot(p.x - 100, p.y - 100) > 60);
    const gaps = outer.slice(1).map((p, k) => Math.hypot(p.x - outer[k].x, p.y - outer[k].y));
    // same-rail points are two swings apart, 2 * pitch/2 along the outer rail, where a column spaced
    // on its centreline would fan out to 2 * pitch/2 * 70/60 = 2.33 (single gaps breathe with the slip)
    const inner = gaps.slice(1, -1);
    expect(inner.reduce((t, g) => t + g, 0) / inner.length).toBeCloseTo(2, 1);
    expect(Math.max(...inner)).toBeLessThan(2.4);
  });
  it('lays a contour underlay inside the column that ends where the satin starts', () => {
    const under = contourUnderlay(arc, { width: 20, length: 6 });
    const zig = satinColumn(arc, { width: 20, pitch: 2, jitter: 0, overshoot: 0, random: rng(4) });
    for (const p of under) expect(Math.abs(Math.hypot(p.x - 100, p.y - 100) - 60)).toBeLessThan(10);
    const end = under.at(-1);
    expect(Math.hypot(end.x - zig[0].x, end.y - zig[0].y)).toBeLessThan(5);
  });
  it('writes a coarse, two-sided mask with its swing advance, and the underlay before it', () => {
    const e = new Embroidery({ w: 200, h: 200, scale: 1, seed: 1, label: '' });
    e.satin([arc], { width: 20, pitch: 2, jumps: 'none', corner: 80 });
    const [under, mask] = e.paths;
    expect(under.w).toBeLessThan(3);
    expect(mask.p).toBeGreaterThan(1);
    const pts = parsePath(mask.d)[0];
    const sides = pts.map(p => Math.sign(Math.hypot(p.x - 100, p.y - 100) - 60));
    const flips = sides.slice(1).filter((s, k) => s !== sides[k]).length;
    expect(flips / (pts.length - 1)).toBeGreaterThan(0.9);
    // much shorter than the thread zigzag, so it sews at a wordmark's pace
    const full = satinColumn(arc, { width: 20, pitch: 2, random: rng(1) });
    expect(dLength(mask.d)).toBeLessThan(polyLength(full) / 2);
  });
});

describe('running and fill stitches', () => {
  it('leaves fabric between running stitches', () => {
    const segs = runningStitch(
      [
        { x: 0, y: 0 },
        { x: 130, y: 0 },
      ],
      { length: 9, gap: 4, random: rng(1) },
    );
    expect(segs.length).toBeGreaterThan(8);
    const sewn = segs.reduce((s, [a, b]) => s + Math.hypot(b.x - a.x, b.y - a.y), 0);
    expect(sewn).toBeLessThan(130);
  });
  it('fills only inside the polygon', () => {
    const square = [
      { x: 0, y: 0 },
      { x: 40, y: 0 },
      { x: 40, y: 40 },
      { x: 0, y: 40 },
      { x: 0, y: 0 },
    ];
    const { stitches, rows } = tatamiFill([square], { angle: 30, spacing: 2, length: 8, random: rng(2) });
    expect(rows.length).toBeGreaterThan(15);
    for (const [a, b] of stitches)
      for (const p of [a, b]) {
        expect(p.x).toBeGreaterThanOrEqual(-0.5);
        expect(p.x).toBeLessThanOrEqual(40.5);
        expect(p.y).toBeGreaterThanOrEqual(-0.5);
        expect(p.y).toBeLessThanOrEqual(40.5);
      }
  });
});

describe('holes and occlusion', () => {
  it('subtracts spans', () => {
    expect(subtractSpans([[0, 10]], [[3, 5]])).toEqual([
      [0, 3],
      [5, 10],
    ]);
    expect(subtractSpans([[0, 10]], [[-1, 11]])).toEqual([]);
    expect(
      subtractSpans(
        [
          [0, 4],
          [6, 10],
        ],
        [[3, 7]],
      ),
    ).toEqual([
      [0, 3],
      [7, 10],
    ]);
  });
  it('leaves a hole unsewn in a fill, even one that reaches outside it', () => {
    const sq = (x0, y0, s) => [
      { x: x0, y: y0 },
      { x: x0 + s, y: y0 },
      { x: x0 + s, y: y0 + s },
      { x: x0, y: y0 + s },
    ];
    const { stitches } = tatamiFill([sq(0, 0, 40)], { angle: 0, spacing: 2, length: 8, holes: [sq(20, -10, 60)], random: rng(5) });
    expect(stitches.length).toBeGreaterThan(20);
    for (const [a, b] of stitches) expect(Math.max(a.x, b.x)).toBeLessThanOrEqual(20.5);
  });
  it('drops the part of a line behind an occluder', () => {
    const parts = hide({ d: 'M 0 50 L 100 50', kind: 'run' }, ['M 40 0 L 60 0 L 60 100 L 40 100 Z']);
    expect(parts.length).toBe(2);
    for (const part of parts) for (const p of parsePath(part.d)[0]) expect(p.x < 40.5 || p.x > 59.5).toBe(true);
  });
});

describe('lettering', () => {
  it('lays single-stroke letters to the cap height, left to right', () => {
    const { letters, width } = strokeText('LGM', { capHeight: 100, baseline: 100 });
    expect(letters.map(l => l.char).join('')).toBe('LGM');
    const ys = letters.flatMap(l => l.strokes.flat().map(p => p.y));
    expect(Math.max(...ys) - Math.min(...ys)).toBeCloseTo(100, -1);
    expect(width).toBeGreaterThan(200);
  });
});
