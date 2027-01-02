import { describe, expect, it } from 'vitest';
import { anchorFor, DRAW_SPEED, durationFor, layoutFor, parsePoly, pointAt, sewnLength, swingsIn, toScreen, upperBound } from './math';
import { makeRope, ropeLength, ropePath, stepRope } from './rope';

describe('stitch math', () => {
  it('sews at one constant speed: duration is length over 8150', () => {
    expect(DRAW_SPEED).toBe(8150);
    expect(durationFor(8150)).toBe(1);
    expect(durationFor(4075)).toBeCloseTo(0.5);
    expect(durationFor(100, 0)).toBe(0);
  });
  it('reads the needle position back from the dash offset, clamped to the path', () => {
    expect(sewnLength(200, 200)).toBe(0);
    expect(sewnLength(200, 50)).toBe(150);
    expect(sewnLength(200, 0)).toBe(200);
    expect(sewnLength(200, 230)).toBe(0); // the cap margin before the path starts
    expect(sewnLength(200, -5)).toBe(200);
  });
  it('maps artboard points onto the on-screen box', () => {
    expect(toScreen({ x: 683, y: 100 }, { left: 0, top: 50, width: 1366 / 2, height: 200 }, 1366, 400)).toEqual({ x: 341.5, y: 100 });
  });
  it('hangs the thread from the cursor, else bottom centre, top centre on touch', () => {
    expect(anchorFor({ x: 5, y: 6 }, 1000, 800, false)).toEqual({ x: 5, y: 6 });
    expect(anchorFor(null, 1000, 800, false)).toEqual({ x: 500, y: 800 });
    expect(anchorFor({ x: 5, y: 6 }, 1000, 800, true)).toEqual({ x: 500, y: 0 });
  });
  it('switches to the 375 artboard below 768 px', () => {
    expect(layoutFor(767)).toBe('sp');
    expect(layoutFor(768)).toBe('pc');
  });
  it('counts one swing per straight segment', () => {
    expect(swingsIn('M 0 0 L 1 1 L 2 0 L 3 1')).toBe(3);
    expect(swingsIn('M 0 0')).toBe(0);
  });
});

describe('thread rope', () => {
  it('is pinned at both ends and never loops: at most 5 % slack', () => {
    const a = { x: 0, y: 0 };
    let b = { x: 300, y: 400 };
    const rope = makeRope(a, b);
    for (let f = 0; f < 120; f++) {
      b = { x: 300 - f * 2, y: 400 - f }; // the needle moves back towards the anchor
      stepRope(rope, a, b);
    }
    expect(rope.pts[0]).toEqual(a);
    expect(rope.pts.at(-1)).toEqual(b);
    const span = Math.hypot(b.x, b.y);
    expect(rope.length).toBeGreaterThanOrEqual(span);
    expect(rope.length).toBeLessThanOrEqual(span * 1.05 + 1e-9);
    expect(ropeLength(rope.pts)).toBeLessThan(span * 1.1);
  });
  it('draws as one smooth path starting at the anchor', () => {
    const rope = makeRope({ x: 1, y: 2 }, { x: 50, y: 80 });
    expect(ropePath(rope.pts).startsWith('M1')).toBe(true);
  });
});

describe('polyline measuring', () => {
  it('measures length, top and points along an M/L path the way SVG does', () => {
    const p = parsePoly('M0 10L3 14L3 4');
    expect(p.length).toBe(15);
    expect(p.top).toBe(4);
    expect(pointAt(p, 0)).toEqual({ x: 0, y: 10 });
    expect(pointAt(p, 2.5)).toEqual({ x: 1.5, y: 12 });
    expect(pointAt(p, 10)).toEqual({ x: 3, y: 9 });
    expect(pointAt(p, 99)).toEqual({ x: 3, y: 4 });
    expect(pointAt(p, -1)).toEqual({ x: 0, y: 10 });
  });
  it('adds no length for a move, and reads implicit line-tos after M', () => {
    expect(parsePoly('M0 0L3 4M100 100L100 110').length).toBe(15);
    expect(parsePoly('M0 0 3 4').length).toBe(5);
    expect(parsePoly('').length).toBe(0);
  });
  it('refuses curves and relative commands rather than mismeasure them', () => {
    expect(() => parsePoly('M0 0C1 1 2 2 3 3')).toThrow();
    expect(() => parsePoly('M0 0l3 4')).toThrow();
  });
  it('can measure every built drawing', () => {
    const arts = import.meta.glob<{ paths?: { d: string }[] }>('../../../lgm/web/art/*.json', { eager: true, import: 'default' });
    expect(Object.keys(arts).length).toBeGreaterThan(10);
    for (const art of Object.values(arts)) for (const path of art.paths ?? []) expect(parsePoly(path.d).length).toBeGreaterThanOrEqual(0);
  });
});

describe('the sewing clock', () => {
  it('finds the path the clock is in: the count of start times at or before it', () => {
    const starts = [0, 0.5, 0.5, 2];
    expect(upperBound(starts, -1)).toBe(0);
    expect(upperBound(starts, 0)).toBe(1);
    expect(upperBound(starts, 0.5)).toBe(3); // a zero-length path shares its start with the next
    expect(upperBound(starts, 1.9)).toBe(3);
    expect(upperBound(starts, 9)).toBe(4);
    expect(upperBound([], 1)).toBe(0);
  });
});
