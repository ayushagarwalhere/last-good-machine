// Stitch geometry: path flattening, satin columns, stem and running stitch, fill rows.
// Pure functions, no canvas: the same points are drawn as thread (render.mjs) and used as reveal masks.

/** Seeded PRNG (mulberry32), so every build draws the same embroidery. */
export function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * Flatten an absolute SVG path (M, L, C, Q, Z only) into subpaths of points.
 * @param {string} d
 * @param {number} [tol] max distance between samples on curves
 * @returns {{x:number,y:number}[][]}
 */
export function parsePath(d, tol = 2) {
  const tokens = d.match(/[MLCQZ]|-?\d*\.?\d+(?:e-?\d+)?/gi) || [];
  const out = [];
  let cur = null,
    i = 0,
    cmd = '',
    x = 0,
    y = 0,
    sx = 0,
    sy = 0;
  const num = () => {
    const v = Number(tokens[i++]);
    if (!Number.isFinite(v)) throw new Error(`bad number in path: ${d.slice(0, 40)}`);
    return v;
  };
  while (i < tokens.length) {
    if (/^[A-Za-z]$/.test(tokens[i])) cmd = tokens[i++];
    if (!/^[MLCQZ]$/.test(cmd)) throw new Error(`unsupported path command "${cmd}" (absolute M L C Q Z only)`);
    if (cmd === 'M') {
      x = num();
      y = num();
      sx = x;
      sy = y;
      cur = [{ x, y }];
      out.push(cur);
      cmd = 'L';
    } else if (cmd === 'L') {
      x = num();
      y = num();
      cur.push({ x, y });
    } else if (cmd === 'C' || cmd === 'Q') {
      const p = cmd === 'C' ? [num(), num(), num(), num(), num(), num()] : [num(), num(), num(), num()];
      const ex = p.at(-2),
        ey = p.at(-1);
      const est =
        Math.hypot(p[0] - x, p[1] - y) + Math.hypot(ex - p[0], ey - p[1]) + (cmd === 'C' ? Math.hypot(p[2] - p[0], p[3] - p[1]) : 0);
      const n = Math.max(2, Math.ceil(est / tol));
      for (let k = 1; k <= n; k++) {
        const t = k / n,
          u = 1 - t;
        if (cmd === 'C') {
          cur.push({
            x: u * u * u * x + 3 * u * u * t * p[0] + 3 * u * t * t * p[2] + t * t * t * ex,
            y: u * u * u * y + 3 * u * u * t * p[1] + 3 * u * t * t * p[3] + t * t * t * ey,
          });
        } else {
          cur.push({ x: u * u * x + 2 * u * t * p[0] + t * t * ex, y: u * u * y + 2 * u * t * p[1] + t * t * ey });
        }
      }
      x = ex;
      y = ey;
    } else if (cmd === 'Z') {
      if (cur && (x !== sx || y !== sy)) cur.push({ x: sx, y: sy });
      x = sx;
      y = sy;
      cmd = '';
    }
  }
  return out.filter(s => s.length > 1);
}

export const polyLength = pts => pts.reduce((s, p, k) => (k ? s + Math.hypot(p.x - pts[k - 1].x, p.y - pts[k - 1].y) : 0), 0);

/** Points every `step` units along a polyline (first and last kept). */
export function resample(pts, step) {
  const L = polyLength(pts);
  if (L === 0) return [pts[0]];
  const n = Math.max(1, Math.round(L / step)),
    out = [];
  let seg = 0,
    acc = 0;
  for (let k = 0; k <= n; k++) {
    const target = (L * k) / n;
    while (seg < pts.length - 2 && acc + Math.hypot(pts[seg + 1].x - pts[seg].x, pts[seg + 1].y - pts[seg].y) < target) {
      acc += Math.hypot(pts[seg + 1].x - pts[seg].x, pts[seg + 1].y - pts[seg].y);
      seg++;
    }
    const a = pts[seg],
      b = pts[seg + 1],
      l = Math.hypot(b.x - a.x, b.y - a.y) || 1,
      t = Math.min(1, Math.max(0, (target - acc) / l));
    out.push({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t });
  }
  return out;
}

/** Split a polyline where it turns sharper than `deg`, as a digitizer starts a new satin column at a corner. */
export function splitAtCorners(pts, deg = 55) {
  const parts = [];
  let start = 0;
  for (let k = 1; k < pts.length - 1; k++) {
    const a = pts[k - 1],
      b = pts[k],
      c = pts[k + 1];
    const t1 = Math.atan2(b.y - a.y, b.x - a.x),
      t2 = Math.atan2(c.y - b.y, c.x - b.x);
    let turn = Math.abs(t2 - t1);
    if (turn > Math.PI) turn = 2 * Math.PI - turn;
    if ((turn * 180) / Math.PI > deg) {
      parts.push(pts.slice(start, k + 1));
      start = k;
    }
  }
  parts.push(pts.slice(start));
  return parts.filter(p => polyLength(p) > 0.5);
}

/** Extend both ends of a polyline by `by` units along its end tangents (columns overlap at joins). */
export function extendEnds(pts, by) {
  if (pts.length < 2 || by <= 0) return pts;
  const [a, b] = pts,
    [y, z] = pts.slice(-2);
  const la = Math.hypot(a.x - b.x, a.y - b.y) || 1,
    lz = Math.hypot(z.x - y.x, z.y - y.y) || 1;
  return [
    { x: a.x + ((a.x - b.x) / la) * by, y: a.y + ((a.y - b.y) / la) * by },
    ...pts,
    { x: z.x + ((z.x - y.x) / lz) * by, y: z.y + ((z.y - y.y) / lz) * by },
  ];
}

/** Smoothed unit normals along resampled points (tangent averaged over `win` neighbours). */
function normals(pts, win) {
  return pts.map((_, k) => {
    const a = pts[Math.max(0, k - win)],
      b = pts[Math.min(pts.length - 1, k + win)];
    const l = Math.hypot(b.x - a.x, b.y - a.y) || 1;
    return { x: -(b.y - a.y) / l, y: (b.x - a.x) / l };
  });
}

/**
 * A satin column: the needle swings rail to rail, advancing pitch/2 per swing.
 * Returns the zigzag needle points in sew order (these are both the stitches and the mask).
 * @param {{x:number,y:number}[]} centre
 * @param {{width:number,pitch:number,jitter?:number,overshoot?:number,random:()=>number}} o
 */
export function satinColumn(centre, { width, pitch, jitter = 0.02, overshoot = 0.015, random }) {
  // fine samples, so the needle can land on the density it wants rather than on a fixed step
  const step = Math.min(0.5, pitch / 8);
  const pts = resample(centre, step);
  // a wide window: the stitch angle turns smoothly along the column instead of following every wobble
  const win = Math.max(2, Math.round((width * 0.75) / step));
  const ns = normals(pts, win);
  const rail = (k, s) => ({ x: pts[k].x + ns[k].x * (width / 2) * s, y: pts[k].y + ns[k].y * (width / 2) * s });
  // A machine keeps the density on the OUTER rail of a curve (no fan of gaps there); the inner rail
  // takes the squeeze. So the needle swings when either rail has moved pitch/2 since the last swing,
  // interpolated within the sample step so the spacing is exact.
  const at = [{ k: 0, t: 0 }];
  let acc = 0;
  for (let k = 1; k < pts.length; k++) {
    const l0 = rail(k - 1, 1),
      l1 = rail(k, 1),
      r0 = rail(k - 1, -1),
      r1 = rail(k, -1);
    const d = Math.max(Math.hypot(l1.x - l0.x, l1.y - l0.y), Math.hypot(r1.x - r0.x, r1.y - r0.y));
    let used = 0;
    while (acc + (d - used) >= pitch / 2 - 1e-9) {
      used += pitch / 2 - acc;
      acc = 0;
      at.push({ k, t: d ? used / d : 1 });
    }
    acc += d - used;
  }
  const lastK = pts.length - 1;
  if (at.at(-1).k !== lastK || at.at(-1).t < 1 - 1e-6) at.push({ k: lastK, t: 1 });
  const lerp = (u, v, t) => ({ x: u.x + (v.x - u.x) * t, y: u.y + (v.y - u.y) * t });
  return at.map(({ k, t }, i) => {
    const p = k ? lerp(pts[k - 1], pts[k], t) : pts[0];
    const nr = k ? lerp(ns[k - 1], ns[k], t) : ns[0];
    const nl = Math.hypot(nr.x, nr.y) || 1,
      n = { x: nr.x / nl, y: nr.y / nl };
    const side = i % 2 ? -1 : 1;
    // machine satin: an even column, the edge only breathing a little (about 2 %), no spikes
    const half = (width / 2) * (1 + (random() * 2 - 1) * jitter + overshoot * random());
    const slip = (random() * 2 - 1) * width * 0.008;
    return { x: p.x + n.x * half * side + n.y * slip, y: p.y + n.y * half * side - n.x * slip };
  });
}

/**
 * Contour underlay for a satin column: a walk up one rail and back down the other, inset from the
 * edges. Sewn first, it holds the fabric flat and gives the satin a firm edge to lie over; it ends
 * where the satin starts. Returns the needle points in sew order.
 */
export function contourUnderlay(centre, { width, inset = 0.2, length = 6 }) {
  const pts = resample(centre, Math.min(length, Math.max(0.5, polyLength(centre) / 2)));
  const ns = normals(pts, 2);
  const h = (width / 2) * (1 - inset * 2);
  const up = pts.map((p, k) => ({ x: p.x - ns[k].x * h, y: p.y - ns[k].y * h }));
  const down = pts.map((p, k) => ({ x: p.x + ns[k].x * h, y: p.y + ns[k].y * h })).reverse();
  return [...up, ...down];
}

/** Smooth 2D value noise in [0, 1] on a seeded lattice (stretch the inputs for streaks). */
export function valueNoise(random, size = 64) {
  const v = Array.from({ length: size * size }, () => random());
  const at = (i, j) => v[(((j % size) + size) % size) * size + (((i % size) + size) % size)];
  return (x, y) => {
    const x0 = Math.floor(x),
      y0 = Math.floor(y),
      tx = x - x0,
      ty = y - y0;
    const sx = tx * tx * (3 - 2 * tx),
      sy = ty * ty * (3 - 2 * ty);
    return (at(x0, y0) * (1 - sx) + at(x0 + 1, y0) * sx) * (1 - sy) + (at(x0, y0 + 1) * (1 - sx) + at(x0 + 1, y0 + 1) * sx) * sy;
  };
}

/**
 * Stem stitch for line art: short slanted stitches, each overlapping the last by half.
 * Returns stitch segments [[a,b],...] in sew order.
 */
export function stemStitch(line, { length = 6, slant = 0.35, thickness = 1.2, random }) {
  const pts = resample(line, length / 2),
    ns = normals(pts, 1),
    segs = [];
  for (let k = 0; k + 1 < pts.length; k++) {
    const a = pts[k],
      b = pts[Math.min(pts.length - 1, k + 2)],
      n = ns[k];
    const w = thickness * slant * (0.8 + random() * 0.4);
    segs.push([
      { x: a.x - n.x * w, y: a.y - n.y * w },
      { x: b.x + n.x * w, y: b.y + n.y * w },
    ]);
  }
  return segs;
}

/** Running stitch (dashes) along a line: used for panel borders. */
export function runningStitch(line, { length = 9, gap = 4, random }) {
  const L = polyLength(line),
    segs = [];
  const pts = resample(line, 1);
  let t = random() * gap;
  while (t < L - 1) {
    const l = length * (0.85 + random() * 0.3);
    const a = pts[Math.min(pts.length - 1, Math.round(t))],
      b = pts[Math.min(pts.length - 1, Math.round(t + l))];
    segs.push([a, b]);
    t += l + gap * (0.8 + random() * 0.4);
  }
  return segs;
}

/**
 * Tatami fill: parallel rows at `angle` degrees across the shape (even-odd), each row broken
 * into stitches of `length` with a brick offset per row. Returns {stitches, rows}: rows are the
 * row spans [start, end, rowIndex] in boustrophedon sew order (for the reveal mask, thinned by `maskEvery`).
 * `holes` are polygons left unsewn (something drawn in front of the fill, such as a hand).
 */
export function tatamiFill(polys, { angle = 30, spacing = 2.4, length = 10, holes = [], random }) {
  const a = (angle * Math.PI) / 180,
    c = Math.cos(a),
    s = Math.sin(a);
  // rotate into fill space: rows run along x'
  const rot = p => ({ x: p.x * c + p.y * s, y: -p.x * s + p.y * c });
  const back = p => ({ x: p.x * c - p.y * s, y: p.x * s + p.y * c });
  const rp = polys.map(poly => poly.map(rot));
  const rh = holes.map(poly => poly.map(rot));
  const ys = rp.flat().map(p => p.y);
  const y0 = Math.min(...ys),
    y1 = Math.max(...ys);
  const stitches = [],
    rows = [];
  let row = 0;
  for (let y = y0 + spacing / 2; y < y1; y += spacing, row++) {
    let spans = rowSpans(rp, y);
    for (const hole of rh) spans = subtractSpans(spans, rowSpans([hole], y));
    spans = spans.filter(([h0, h1]) => h1 - h0 > 0.8);
    if (row % 2) spans.reverse();
    for (const [h0, h1] of spans) {
      const dir = row % 2 ? -1 : 1,
        offset = ((row * 0.37) % 1) * length;
      const cuts = [h0];
      for (let x = Math.ceil((h0 - offset) / length) * length + offset; x < h1; x += length) if (x > h0 + 1 && x < h1 - 1) cuts.push(x);
      cuts.push(h1);
      const ordered = dir > 0 ? cuts : cuts.reverse();
      for (let k = 0; k + 1 < ordered.length; k++) {
        const j1 = (random() * 2 - 1) * 0.35,
          j2 = (random() * 2 - 1) * 0.35;
        stitches.push([back({ x: ordered[k], y: y + j1 }), back({ x: ordered[k + 1], y: y + j2 })]);
      }
      rows.push([back({ x: dir > 0 ? h0 : h1, y }), back({ x: dir > 0 ? h1 : h0, y }), row]);
    }
  }
  return { stitches, rows };
}

/** Even-odd spans [x0, x1] where the horizontal line at y crosses the polygons. */
function rowSpans(polys, y) {
  const hits = [];
  for (const poly of polys) {
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const p = poly[i],
        q = poly[j];
      if (p.y > y !== q.y > y) hits.push(p.x + ((y - p.y) * (q.x - p.x)) / (q.y - p.y));
    }
  }
  hits.sort((m, n) => m - n);
  const spans = [];
  for (let k = 0; k + 1 < hits.length; k += 2) spans.push([hits[k], hits[k + 1]]);
  return spans;
}

/** Spans minus spans (both sorted, non-overlapping). */
export function subtractSpans(spans, cut) {
  const out = [];
  for (let [a, b] of spans) {
    for (const [c, d] of cut) {
      if (d <= a || c >= b) continue;
      if (c > a) out.push([a, c]);
      a = Math.max(a, d);
      if (a >= b) break;
    }
    if (a < b) out.push([a, b]);
  }
  return out;
}

/** Compact absolute path data from a point list ("M x y L x y ..."), one decimal. */
export function toD(pts) {
  return pts.map((p, k) => `${k ? 'L' : 'M'}${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join('');
}

/** Length of a toD()-style polyline path (what getTotalLength() returns in the browser). */
export function dLength(d) {
  return parsePath(d).reduce((s, sub) => s + polyLength(sub), 0);
}
