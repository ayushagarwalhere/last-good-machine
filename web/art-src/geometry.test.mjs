import { describe, expect, it } from 'vitest';
import { dLength, parsePath, polyLength, resample, rng, runningStitch, satinColumn, splitAtCorners, tatamiFill, toD } from './geometry.mjs';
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

describe('lettering', () => {
  it('lays single-stroke letters to the cap height, left to right', () => {
    const { letters, width } = strokeText('LGM', { capHeight: 100, baseline: 100 });
    expect(letters.map(l => l.char).join('')).toBe('LGM');
    const ys = letters.flatMap(l => l.strokes.flat().map(p => p.y));
    expect(Math.max(...ys) - Math.min(...ys)).toBeCloseTo(100, -1);
    expect(width).toBeGreaterThan(200);
  });
});
