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
} from './geometry.mjs';

export const THREAD = { main: '#26466d', mid: '#3b587b', pale: '#b7c4de', white: '#eef0f2', cream: '#f4f1ea' };

const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const clamp = v => Math.max(0, Math.min(255, Math.round(v)));
const rgb = ([r, g, b], a = 1) => `rgba(${clamp(r)},${clamp(g)},${clamp(b)},${a})`;
const scaleRgb = (c, k) => c.map(v => v * k);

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

  /** One thread from a to b. */
  thread(a, b, { color = THREAD.main, width = 2.2, sheen = 1 }) {
    const { ctx, random } = this;
    const dx = b.x - a.x,
      dy = b.y - a.y,
      len = Math.hypot(dx, dy);
    if (len < 0.3) return;
    // ±4% brightness per thread, and now and then a strand from the next cone over (real thread lots vary)
    const c0 = hex(color),
      c1 = hex(color === THREAD.main ? THREAD.mid : color);
    const mix = random() < 0.12 ? random() * 0.5 : 0;
    const j = 1 + (random() * 2 - 1) * 0.04,
      base = c0.map((v, i) => (v * (1 - mix) + c1[i] * mix) * j);
    const nx = -dy / len,
      ny = dx / len;
    // satin sheen turns with the stitch: threads lying across the light (from the top left) shine most
    sheen *= 0.75 + 0.5 * Math.abs(Math.cos(Math.atan2(dy, dx) - Math.PI / 4));
    // soft shadow on the fabric, a little below-right
    ctx.strokeStyle = rgb([12, 22, 38], 0.22);
    ctx.lineWidth = width * 1.25;
    ctx.beginPath();
    ctx.moveTo(a.x + 0.5, a.y + 0.8);
    ctx.lineTo(b.x + 0.5, b.y + 0.8);
    ctx.stroke();
    // body: darker where it dives into the cloth, lighter where the twist catches light
    const g = ctx.createLinearGradient(a.x, a.y, b.x, b.y);
    const peak = 0.3 + random() * 0.4; // where the twist catches the light
    g.addColorStop(0, rgb(scaleRgb(base, 0.55)));
    g.addColorStop(Math.max(0.05, peak - 0.25), rgb(scaleRgb(base, 0.82)));
    g.addColorStop(peak, rgb(scaleRgb(base, 1.0 + 0.25 * sheen * random() * random())));
    g.addColorStop(Math.min(0.95, peak + 0.3), rgb(scaleRgb(base, 0.8)));
    g.addColorStop(1, rgb(scaleRgb(base, 0.56)));
    ctx.strokeStyle = g;
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(b.x, b.y);
    ctx.stroke();
    // lengthwise highlight on the lit side of the thread
    if (len > width * 1.5) {
      const off = width * 0.22,
        t0 = 0.22,
        t1 = 0.78;
      ctx.strokeStyle = rgb([255, 255, 255], 0.13 * sheen + random() * 0.06);
      ctx.lineWidth = Math.max(0.35, width * 0.28);
      ctx.beginPath();
      ctx.moveTo(a.x + dx * t0 - nx * off, a.y + dy * t0 - ny * off);
      ctx.lineTo(a.x + dx * t1 - nx * off, a.y + dy * t1 - ny * off);
      ctx.stroke();
    }
  }

  /** A loose thread between two columns (the machine's jump stitch before it is trimmed). */
  jump(to, { color = THREAD.main, width = 0.7, mask = 3, show = true } = {}) {
    if (!this.last) return;
    const a = this.last;
    if (Math.hypot(to.x - a.x, to.y - a.y) < 2) return;
    if (show) {
      // a slight sag, like a thread that is not pulled tight
      const mid = { x: (a.x + to.x) / 2 + (this.random() - 0.5) * 4, y: (a.y + to.y) / 2 + 3 + this.random() * 4 };
      const pts = [a, mid, to];
      for (let k = 0; k + 1 < pts.length; k++) this.thread(pts[k], pts[k + 1], { color, width, sheen: 0.5 });
      this.paths.push({ d: toD(pts), w: mask, g: this.group });
    } else {
      this.paths.push({ d: toD([a, to]), w: 0.1, g: this.group });
    }
  }

  /** Satin lettering or satin strokes along centrelines. */
  satin(lines, { width, pitch = 3.2, color = THREAD.main, threadWidth, corner = 55, extend = 0.3, jumps = 'between' } = {}) {
    const tw = threadWidth ?? pitch * 0.78; // threads touch: an even, packed column
    lines.forEach((line, li) => {
      for (const col of splitAtCorners(line, corner)) {
        const zig = satinColumn(extendEnds(col, width * extend), { width, pitch, random: this.random });
        if (jumps !== 'none')
          this.jump(zig[0], { color, show: jumps === 'all' || (jumps === 'between' && li === 0 && this.random() < 0.45) });
        for (let k = 0; k + 1 < zig.length; k++) this.thread(zig[k], zig[k + 1], { color, width: tw });
        this.paths.push({ d: toD(zig), w: +(pitch * 1.9 + tw).toFixed(1), g: this.group });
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

  /** Fill stitch (tatami) inside closed polygons; the mask sweeps the rows. */
  fill(polys, { color = THREAD.main, angle = 30, spacing = 2.3, length = 10, threadWidth, maskEvery = 5 } = {}) {
    const tw = threadWidth ?? spacing * 0.95;
    const { stitches, rows } = tatamiFill(polys, { angle, spacing, length, random: this.random });
    if (!stitches.length) return;
    this.jump(stitches[0][0], { color, show: false });
    for (const [a, b] of stitches) this.thread(a, b, { color, width: tw, sheen: 0.8 });
    // The reveal does not need every row: a wide brush over every Nth row keeps the mask small.
    const pts = [];
    rows.filter((_, k) => k % maskEvery === 0).forEach(([a, b]) => pts.push(a, b));
    if (pts.length) this.paths.push({ d: toD(pts), w: +(spacing * maskEvery * 1.35).toFixed(1), g: this.group });
    this.last = stitches.at(-1)[1];
  }

  /** Strokes from an SVG drawing spec ({d, kind: run|satin|fill}). */
  drawing(strokes, { color = THREAD.main, fillColor = THREAD.mid, lineThickness = 2.3 } = {}) {
    for (const s of strokes) {
      const subs = parsePath(s.d, 1.2);
      if (s.kind === 'fill') this.fill(subs, { color: s.tone ? THREAD[s.tone] : fillColor, angle: s.angle ?? 35, spacing: 2.1, length: 8 });
      else if (s.kind === 'satin')
        this.satin(subs, {
          width: s.width ?? 6,
          pitch: 1.9,
          color: s.tone ? THREAD[s.tone] : color,
          corner: 70,
          extend: 0.1,
          jumps: 'none',
        });
      else
        for (const sub of subs)
          if (polyLength(sub) > 1) this.stem(sub, { color: s.tone ? THREAD[s.tone] : color, thickness: lineThickness });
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
