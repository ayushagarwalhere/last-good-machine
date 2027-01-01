// Thread rendering on a canvas: each stitch is a short thread with a soft shadow, a lengthwise
// highlight and ±4% colour jitter. Every builder also records the needle path it drew, which the
// page uses as the reveal mask, so the reveal follows the stitches exactly.
import { createCanvas } from '@napi-rs/canvas';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';
import {
  rng,
  satinColumn,
  splitAtCorners,
  extendEnds,
  stemStitch,
  runningStitch,
  tatamiFill,
  toD,
  parsePath,
  polyLength,
  contourUnderlay,
  valueNoise,
} from './geometry.mjs';

/** Satin columns this wide or wider get a contour underlay (a machine skips it on thin columns). */
const UNDERLAY_MIN = 4;
/** Satin spacing relative to the art list's pitch (see satin()). */
const SATIN_OPEN = 1.6;

export const THREAD = { main: '#26466d', mid: '#3b587b', pale: '#b7c4de', white: '#eef0f2', cream: '#f4f1ea' };

const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const clamp = v => Math.max(0, Math.min(255, Math.round(v)));
const rgb = ([r, g, b], a = 1) => `rgba(${clamp(r)},${clamp(g)},${clamp(b)},${a})`;
const scaleRgb = (c, k) => c.map(v => v * k);
const isDark = c => c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11 < 140;

export class Embroidery {
  /**
   * @param {{w:number,h:number,scale:number,seed:number,label:string}} o
   */
  constructor({ w, h, scale = 2, seed = 1, label }) {
    Object.assign(this, { w, h, scale, label });
    this.canvas = createCanvas(Math.round(w * scale), Math.round(h * scale));
    this.ctx = this.canvas.getContext('2d');
    this.ctx.scale(scale, scale);
    this.ctx.lineCap = 'round';
    this.random = rng(seed);
    this.paths = []; // mask paths in sew order: {d, w, g}
    this.group = 0;
    this.last = null; // last needle point, for jump threads
  }

  /**
   * One thread from a to b: a soft cast shadow, a body that darkens where it dives into the cloth,
   * twist highlights along its length, and a sheen that turns with the stitch angle.
   * `lift` (0..1) pulls the highlights toward the pale thread (fill-stitch light streaks).
   */
  thread(a, b, { color = THREAD.main, width = 2.2, sheen = 1, lift = 0 }) {
    const { ctx, random } = this;
    const dx = b.x - a.x,
      dy = b.y - a.y,
      len = Math.hypot(dx, dy);
    if (len < 0.3) return;
    width *= 0.94 + random() * 0.12; // thread is never perfectly even
    // ±7% brightness per thread, and now and then a strand from the next cone over (real thread lots vary)
    const c0 = hex(color),
      c1 = hex(color === THREAD.main ? THREAD.mid : color);
    const mix = random() < 0.12 ? random() * 0.5 : 0;
    const j = 1 + (random() * 2 - 1) * 0.07,
      base = c0.map((v, i) => (v * (1 - mix) + c1[i] * mix) * j);
    const light = hex(isDark(c0) ? THREAD.pale : '#ffffff');
    const toward = (c, t) => c.map((v, i) => v + (light[i] - v) * t);
    const nx = -dy / len,
      ny = dx / len;
    // Anisotropic sheen: with the light from the top left, a thread lying across the light's path
    // shows a bright line, one lying along it stays matte. So each satin column, whose stitches
    // share an angle, reads lighter or darker as the letter turns.
    const across = 0.5 - 0.5 * Math.cos(2 * (Math.atan2(dy, dx) - Math.PI / 4));
    const shine = sheen * (0.15 + 0.85 * across * across);
    const body = 0.86 + 0.22 * shine; // a whole column lightens or darkens with its stitch angle
    // soft shadow on the fabric, a little below-right
    ctx.strokeStyle = rgb([12, 22, 38], 0.24);
    ctx.lineWidth = width * 1.3;
    ctx.beginPath();
    ctx.moveTo(a.x + 0.45, a.y + 0.75);
    ctx.lineTo(b.x + 0.45, b.y + 0.75);
    ctx.stroke();
    // a thread is round: its flanks fall into shadow, which is what separates one stitch from the next
    ctx.strokeStyle = rgb(toward(scaleRgb(base, 0.56 * body), lift * 0.3));
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(b.x, b.y);
    ctx.stroke();
    // the crown: dark where it dives into the cloth, then the ply twist catching the light along its length
    const g = ctx.createLinearGradient(a.x, a.y, b.x, b.y);
    const end = Math.min(0.2, (width * 0.6) / len);
    g.addColorStop(0, rgb(scaleRgb(base, 0.45)));
    g.addColorStop(end, rgb(scaleRgb(base, 0.8 * body)));
    const twists = Math.max(1, Math.round(len / (width * 2.4)));
    for (let t = 0; t < twists; t++) {
      const at = end + ((t + 0.3 + random() * 0.4) / twists) * (1 - 2 * end);
      const hi = toward(scaleRgb(base, body * (0.9 + 0.4 * shine * random())), lift * 0.6 + 0.2 * shine * random() ** 2);
      g.addColorStop(Math.min(1 - end, at), rgb(hi));
    }
    g.addColorStop(1 - end, rgb(scaleRgb(base, 0.8 * body)));
    g.addColorStop(1, rgb(scaleRgb(base, 0.45)));
    ctx.strokeStyle = g;
    ctx.lineWidth = width * 0.64;
    ctx.beginPath();
    ctx.moveTo(a.x - nx * width * 0.08, a.y - ny * width * 0.08);
    ctx.lineTo(b.x - nx * width * 0.08, b.y - ny * width * 0.08);
    ctx.stroke();
    // the lengthwise highlight on the lit side of the thread, strongest where the sheen is
    if (len > width * 1.5) {
      const off = width * 0.2,
        t0 = Math.max(end, 0.16),
        t1 = 1 - t0;
      ctx.strokeStyle = rgb(toward(base, 0.5 + lift * 0.45), Math.min(0.9, 0.05 + 0.45 * shine * shine + lift * 0.5));
      ctx.lineWidth = Math.max(0.3, width * 0.22);
      ctx.beginPath();
      ctx.moveTo(a.x + dx * t0 - nx * off, a.y + dy * t0 - ny * off);
      ctx.lineTo(a.x + dx * t1 - nx * off, a.y + dy * t1 - ny * off);
      ctx.stroke();
    }
  }

  /** A loose thread between two columns (the machine's jump stitch before it is trimmed). */
  jump(to, { color = THREAD.main, width = 1, mask = 3, show = true } = {}) {
    if (!this.last) return;
    const a = this.last;
    if (Math.hypot(to.x - a.x, to.y - a.y) < 2) return;
    if (show) {
      // a slight sag, like a thread that is not pulled tight
      const mid = { x: (a.x + to.x) / 2 + (this.random() - 0.5) * 4, y: (a.y + to.y) / 2 + 3 + this.random() * 4 };
      const pts = [a, mid, to];
      // a jump thread shows pale against the cloth: its thin strand catches the light along its length
      for (let k = 0; k + 1 < pts.length; k++) this.thread(pts[k], pts[k + 1], { color, width, sheen: 1, lift: 0.65 });
      this.paths.push({ d: toD(pts), w: mask, g: this.group });
    } else {
      this.paths.push({ d: toD([a, to]), w: 0.1, g: this.group });
    }
  }

  /**
   * Satin lettering or satin strokes along centrelines. Each column is sewn as a machine sews it:
   * a contour underlay up one edge and back down the other (columns at least UNDERLAY_MIN wide),
   * then the satin zigzag over it. Both are recorded as mask paths, so the reveal follows the needle.
   */
  satin(lines, { width, pitch = 3.2, color = THREAD.main, threadWidth, corner = 55, extend = 0.3, jumps = 'between' } = {}) {
    // Sewn a little more open than the art list's pitch and with a fatter thread, so single stitches
    // stay countable at display size; the threads nearly touch, with a glint of linen now and then.
    pitch *= SATIN_OPEN;
    const tw = threadWidth ?? pitch * 0.76;
    lines.forEach((line, li) => {
      for (const col of splitAtCorners(line, corner)) {
        const centre = extendEnds(col, width * extend);
        // edges land a little raggedly (about 2 % of the width), as a real needle does
        const zig = satinColumn(centre, { width, pitch, jitter: 0.05, overshoot: 0.035, random: this.random });
        const under = width >= UNDERLAY_MIN ? contourUnderlay(centre, { width, length: Math.max(3, width * 0.6) }) : null;
        const first = under ? under[0] : zig[0];
        if (jumps !== 'none')
          this.jump(first, { color, show: jumps === 'all' || (jumps === 'between' && li === 0 && this.random() < 0.7) });
        if (under) {
          // mostly hidden under the satin: it shows only as a firmer, raised edge
          for (let k = 0; k + 1 < under.length; k++) this.thread(under[k], under[k + 1], { color, width: tw * 0.8, sheen: 0.3 });
          this.paths.push({ d: toD([...under, zig[0]]), w: +(tw * 0.9).toFixed(1), g: this.group });
        }
        // light drifts along a real satin column in soft bands, where the threads lie a touch flatter
        const band = valueNoise(this.random, 16),
          at = this.random() * 16;
        for (let k = 0; k + 1 < zig.length; k++) {
          const glow = 0.5 * Math.max(0, (band(at + (k * pitch) / 2 / 28, 0.5) - 0.45) / 0.55) ** 2;
          // two-tone: now and then a stitch from a paler strand, as in a real multi-ply thread
          const pale = this.random() < 0.22 ? 0.35 + this.random() * 0.5 : 0;
          this.thread(zig[k], zig[k + 1], { color, width: tw, lift: Math.max(glow, pale) });
        }
        // The mask is a coarser zigzag over the same swings (every Nth needle point, about three mask
        // swings per column width), so a wordmark sews in seconds at the engine's constant speed; its
        // brush covers the gap between mask swings. p is the mask swing advance (needle-tick pacing).
        // N must be odd: an even N would keep every point on the same rail and sew a one-sided mask
        const N = Math.max(1, 2 * Math.round((width / ((3 * pitch) / 2) - 1) / 2) + 1);
        // The widest hole between two mask swings sits on a rail, midway between their turns: about
        // adv * width / hypot(width, adv) from the nearest swing. The brush reaches it with a margin.
        const adv = (pitch / 2) * N;
        const mask = zig.filter((_, k) => k % N === 0 || k === zig.length - 1);
        const reach = ((2 * adv * width) / Math.hypot(width, adv)) * 1.15;
        this.paths.push({ d: toD(mask), w: +(Math.max(adv * 1.45, reach) + tw).toFixed(1), g: this.group, p: +adv.toFixed(2) });
        this.last = zig.at(-1);
      }
    });
  }

  /** Stem-stitched line art. */
  stem(line, { color = THREAD.main, thickness = 2.3, length = 6 } = {}) {
    const segs = stemStitch(line, { length, thickness, random: this.random });
    if (!segs.length) return;
    this.jump(segs[0][0], { color, show: false });
    for (const [a, b] of segs) this.thread(a, b, { color, width: thickness });
    this.paths.push({ d: toD(line.length > 2 ? line : [segs[0][0], segs.at(-1)[1]]), w: +(thickness * 3 + 2).toFixed(1), g: this.group });
    this.last = segs.at(-1)[1];
  }

  /** Running stitch (dashes with fabric between them). */
  running(line, { color = THREAD.main, width = 2.2, length = 9, gap = 4 } = {}) {
    const segs = runningStitch(line, { length, gap, random: this.random });
    for (const [a, b] of segs) this.thread(a, b, { color, width });
    this.paths.push({ d: toD(line), w: width * 3 + 2, g: this.group });
    this.last = line.at(-1);
  }

  /**
   * Fill stitch (tatami) inside closed polygons; the mask sweeps the rows. Light catches a fill in
   * long streaks where the rows lie a little looser: a noise field stretched along the stitch
   * direction lifts those threads toward the pale highlight.
   */
  fill(polys, { color = THREAD.main, angle = 30, spacing = 2.3, length = 10, threadWidth, maskEvery = 5, streaks = 1, holes = [] } = {}) {
    const tw = threadWidth ?? spacing * 0.95;
    const { stitches, rows } = tatamiFill(polys, { angle, spacing, length, holes, random: this.random });
    if (!stitches.length) return;
    this.jump(stitches[0][0], { color, show: false });
    const a = (angle * Math.PI) / 180,
      c = Math.cos(a),
      s = Math.sin(a);
    const noise = valueNoise(this.random),
      grain = valueNoise(this.random);
    for (const [p, q] of stitches) {
      const mx = (p.x + q.x) / 2,
        my = (p.y + q.y) / 2;
      const u = mx * c + my * s, // along the rows
        v = -mx * s + my * c; // across them
      // long thin streaks (about 120 units along a row, a row or two across), broken up by a finer grain
      const n = noise(u / 120, v / 3.5) * 0.7 + grain(u / 26, v / 2) * 0.3;
      // crisp, sparse streaks near the pale thread, plus the odd loose thread catching the light
      const lift = streaks * Math.max(Math.min(1, Math.max(0, (n - 0.74) / 0.12)), this.random() < 0.03 ? 0.45 : 0);
      this.thread(p, q, { color, width: tw, sheen: 1.15, lift });
    }
    // The reveal does not need every row: a wide brush over every Nth row keeps the mask small.
    const pts = [];
    // Thin by row, not by span: a row crossing two strokes of a letter has two spans, and thinning
    // by span would skip whole rows of one stroke. The last row is always kept, so no edge is left bare.
    const lastRow = rows.at(-1)?.[2];
    rows.filter(([, , r]) => r % maskEvery === 0 || r === lastRow).forEach(([m, n]) => pts.push(m, n));
    if (pts.length) this.paths.push({ d: toD(pts), w: +(spacing * maskEvery * 1.35).toFixed(1), g: this.group });
    this.last = stitches.at(-1)[1];
  }

  /** Strokes from an SVG drawing spec ({d, kind: run|satin|fill}). */
  drawing(strokes, { color = THREAD.main, fillColor = THREAD.mid, lineThickness = 2.3 } = {}) {
    for (const s of strokes) {
      const subs = parsePath(s.d, 1.2);
      if (s.kind === 'fill')
        this.fill(subs, {
          color: s.tone ? THREAD[s.tone] : fillColor,
          angle: s.angle ?? 35,
          spacing: 2.1,
          length: 14,
          holes: (s.holes ?? []).flatMap(h => parsePath(h, 1.2)),
        });
      else if (s.kind === 'satin')
        this.satin(subs, {
          width: s.width ?? 6,
          pitch: 1.9,
          color: s.tone ? THREAD[s.tone] : color,
          corner: 70,
          extend: 0.1,
          jumps: 'none',
        });
      else if (s.kind === 'ticks') {
        // short single stitches (brow hairs, lashes, handwriting): one thread each, one mask path through them all
        const c = s.tone ? THREAD[s.tone] : color,
          w = s.width ?? 1.8;
        const segs = subs.filter(p => p.length > 1).map(p => [p[0], p.at(-1)]);
        if (!segs.length) continue;
        this.jump(segs[0][0], { color: c, show: false });
        for (const [a, b] of segs) this.thread(a, b, { color: c, width: w });
        const reach = Math.max(...segs.map(([a, b]) => Math.hypot(b.x - a.x, b.y - a.y)));
        this.paths.push({ d: toD(segs.flat()), w: +(reach + w * 2).toFixed(1), g: this.group });
        this.last = segs.at(-1)[1];
      } else
        for (const sub of subs)
          if (polyLength(sub) > 1)
            this.stem(sub, {
              color: s.tone ? THREAD[s.tone] : color,
              thickness: s.width ?? lineThickness,
              length: s.width && s.width < 1.8 ? 5 : 6,
            });
    }
  }

  /** Start a new mask group (e.g. one line of the loader statement). */
  nextGroup() {
    this.group += 1;
    this.last = null;
  }

  save({ png, json, src }) {
    mkdirSync(dirname(png), { recursive: true });
    writeFileSync(png, this.canvas.toBuffer('image/webp', 84));
    // groups actually sewn (a trailing nextGroup() opens an empty one)
    const groups = this.paths.reduce((m, p) => Math.max(m, p.g + 1), 0);
    const out = { w: this.w, h: this.h, src, label: this.label, groups, paths: this.paths };
    if (json) writeFileSync(json, JSON.stringify(out));
    return out;
  }
}
