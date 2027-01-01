// The sewing thread: a Verlet rope pinned at the cursor and at the needle.
// It sags under gravity while slack and snaps taut when the needle pulls away faster than it reels in.
import type { Pt } from './math';

export type Rope = { pts: Pt[]; prev: Pt[]; length: number };

export const ROPE_POINTS = 30;
const GRAVITY = 0.12; // px per frame², at 60 fps: a light cotton thread, nearly taut
const SLACK = 1.012; // the rest length the rope reels towards: 1.2 % longer than the straight line
const REEL = 0.25; // how fast the rope shortens towards that rest length, per frame
const PASSES = 12; // constraint passes per frame: enough that a 30-point rope stays near its length after a fast scroll

export function makeRope(a: Pt, b: Pt, n = ROPE_POINTS): Rope {
  const pts = Array.from({ length: n }, (_, i) => ({ x: a.x + ((b.x - a.x) * i) / (n - 1), y: a.y + ((b.y - a.y) * i) / (n - 1) }));
  return { pts, prev: pts.map(p => ({ ...p })), length: Math.hypot(b.x - a.x, b.y - a.y) };
}

/** One frame: pin both ends, integrate, then satisfy the segment lengths. */
export function stepRope(rope: Rope, anchor: Pt, needle: Pt, dt = 1): Rope {
  const { pts, prev } = rope,
    n = pts.length;
  const span = Math.hypot(needle.x - anchor.x, needle.y - anchor.y);
  // Never shorter than the straight line (a taut thread), and reeled in slowly when there is slack.
  // A machine thread is kept under tension: never more than 5 % slack, so it cannot loop.
  rope.length = Math.min(span * 1.05, Math.max(span, rope.length + (span * SLACK - rope.length) * REEL));
  const seg = rope.length / (n - 1);
  for (let i = 1; i < n - 1; i++) {
    const p = pts[i],
      q = prev[i];
    const vx = (p.x - q.x) * 0.9,
      vy = (p.y - q.y) * 0.9; // cotton damps fast: no whip
    q.x = p.x;
    q.y = p.y;
    p.x += vx;
    p.y += vy + GRAVITY * dt * dt;
  }
  pts[0] = { ...anchor };
  pts[n - 1] = { ...needle };
  prev[0] = { ...anchor };
  prev[n - 1] = { ...needle };
  for (let k = 0; k < PASSES; k++) {
    for (let i = 0; i < n - 1; i++) {
      const a = pts[i],
        b = pts[i + 1];
      const dx = b.x - a.x,
        dy = b.y - a.y,
        d = Math.hypot(dx, dy) || 1e-6,
        diff = (d - seg) / d;
      const wa = i === 0 ? 0 : i + 1 === n - 1 ? 1 : 0.5,
        wb = i + 1 === n - 1 ? 0 : i === 0 ? 1 : 0.5;
      a.x += dx * diff * wa;
      a.y += dy * diff * wa;
      b.x -= dx * diff * wb;
      b.y -= dy * diff * wb;
    }
  }
  return rope;
}

/** A smooth SVG path through the rope points (quadratic curves through the midpoints). */
export function ropePath(pts: Pt[]): string {
  if (pts.length < 2) return '';
  let d = `M${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`;
  for (let i = 1; i < pts.length - 1; i++) {
    const mx = (pts[i].x + pts[i + 1].x) / 2,
      my = (pts[i].y + pts[i + 1].y) / 2;
    d += `Q${pts[i].x.toFixed(1)} ${pts[i].y.toFixed(1)} ${mx.toFixed(1)} ${my.toFixed(1)}`;
  }
  const z = pts[pts.length - 1];
  return d + `L${z.x.toFixed(1)} ${z.y.toFixed(1)}`;
}

/** Length of the rope's polyline (for tests and the taut check). */
export const ropeLength = (pts: Pt[]) => pts.reduce((s, p, i) => (i ? s + Math.hypot(p.x - pts[i - 1].x, p.y - pts[i - 1].y) : 0), 0);
