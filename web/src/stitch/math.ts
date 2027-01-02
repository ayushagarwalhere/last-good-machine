// The stitching's length and position math, kept free of the DOM so it is unit-tested.

export type Pt = { x: number; y: number };
export type Box = { left: number; top: number; width: number; height: number };

/** Default needle speed, in artboard units per second: every stitch moves at the same pace. */
export const DRAW_SPEED = 8150;

/** Seconds a path of `length` units takes at `speed` units per second. */
export const durationFor = (length: number, speed = DRAW_SPEED) => (speed > 0 ? length / speed : 0);

/** The needle's distance along a path, from the tween's current dashoffset. */
export const sewnLength = (length: number, dashoffset: number) => Math.min(length, Math.max(0, length - dashoffset));

/** An artboard point (viewBox units) to a screen point, given the SVG's on-screen box. */
export function toScreen(p: Pt, box: Box, viewW: number, viewH: number): Pt {
  return { x: box.left + (p.x * box.width) / viewW, y: box.top + (p.y * box.height) / viewH };
}

/**
 * Where the thread hangs from: the cursor; before any mouse move, the bottom centre of the
 * viewport; on a touch screen, the top centre.
 */
export function anchorFor(mouse: Pt | null, vw: number, vh: number, touch: boolean): Pt {
  if (touch) return { x: vw / 2, y: 0 };
  return mouse ?? { x: vw / 2, y: vh };
}

/** Which artboard a width uses: the 375-wide phone art below 768 px, the 1366-wide desktop art above. */
export const layoutFor = (width: number) => (width < 768 ? 'sp' : 'pc');

/** Number of straight segments in an "M x y L x y ..." path: one satin swing each. */
export const swingsIn = (d: string) => (d.match(/L/g) || []).length;

/** A polyline mask path ("M x y L x y ..."): its points and running lengths, measured without the DOM. */
export type Poly = { xs: number[]; ys: number[]; cum: number[]; length: number; top: number };

/** Parse an art path. A later M starts a new run and adds no length, as SVG's getTotalLength counts it. */
export function parsePoly(d: string): Poly {
  const xs: number[] = [],
    ys: number[] = [],
    cum: number[] = [];
  // the build writes absolute M/L only; anything else would be measured wrong, so refuse it
  if (/[^ML\d.\s,eE+-]/.test(d)) throw new Error(`not an M/L polyline: ${d.slice(0, 40)}`);
  // one pass over the tokens (a loader has a thousand-odd paths to measure before its first stitch)
  const token = /[ML]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?/g;
  let length = 0,
    top = Infinity,
    move = false, // the next pair is an M's own: it moves, adding no length; the pairs after it are line-tos
    x = NaN,
    m: RegExpExecArray | null;
  while ((m = token.exec(d))) {
    const t = m[0];
    if (t === 'M' || t === 'L') {
      move = t === 'M';
      x = NaN;
      continue;
    }
    if (Number.isNaN(x)) {
      x = Number(t);
      continue;
    }
    const y = Number(t),
      n = xs.length;
    if (n && !move) {
      const dx = x - xs[n - 1],
        dy = y - ys[n - 1];
      length += Math.sqrt(dx * dx + dy * dy);
    }
    move = false;
    xs.push(x);
    ys.push(y);
    cum.push(length);
    if (y < top) top = y;
    x = NaN;
  }
  return { xs, ys, cum, length, top: xs.length ? top : 0 };
}

/** The point `s` units along the polyline, clamped to its ends. */
export function pointAt(p: Poly, s: number): Pt {
  const n = p.xs.length;
  if (!n) return { x: 0, y: 0 };
  if (s <= 0) return { x: p.xs[0], y: p.ys[0] };
  if (s >= p.length) return { x: p.xs[n - 1], y: p.ys[n - 1] };
  let lo = 0,
    hi = n - 1; // binary search for the segment whose running length passes s
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (p.cum[mid] < s) lo = mid;
    else hi = mid;
  }
  const seg = p.cum[hi] - p.cum[lo],
    t = seg > 0 ? (s - p.cum[lo]) / seg : 0;
  return { x: p.xs[lo] + (p.xs[hi] - p.xs[lo]) * t, y: p.ys[lo] + (p.ys[hi] - p.ys[lo]) * t };
}

/** The number of sorted values that are <= x (the index of the first one above it). */
export function upperBound(sorted: number[], x: number): number {
  let lo = 0,
    hi = sorted.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (sorted[mid] <= x) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}
