import { describe, expect, it } from 'vitest';
import { anchorFor, DRAW_SPEED, durationFor, layoutFor, sewnLength, swingsIn, toScreen } from './math';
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
