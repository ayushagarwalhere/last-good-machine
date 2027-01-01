'use strict';
// Satin stitches for embroidered lettering, computed off the main thread.
// In: the letters' coverage mask. Out: one straight strand per stitch, each running edge to edge
// across the stroke (perpendicular to the stroke's direction), the way satin stitch is sewn.
// The direction comes from the distance field: its smoothed gradient orientation points across
// the stroke everywhere, round the bowls of o and G as well as along straight stems.

function boxBlur(src, w, h, r) {
  const tmp = new Float32Array(w * h), out = new Float32Array(w * h), n = 2 * r + 1;
  for (let y = 0; y < h; y++) {
    const o = y * w; let acc = 0;
    for (let x = -r; x <= r; x++) acc += src[o + Math.min(w - 1, Math.max(0, x))];
    for (let x = 0; x < w; x++) { tmp[o + x] = acc / n; acc += src[o + Math.min(w - 1, x + r + 1)] - src[o + Math.max(0, x - r)]; }
  }
  for (let x = 0; x < w; x++) {
    let acc = 0;
    for (let y = -r; y <= r; y++) acc += tmp[Math.min(h - 1, Math.max(0, y)) * w + x];
    for (let y = 0; y < h; y++) { out[y * w + x] = acc / n; acc += tmp[Math.min(h - 1, y + r + 1) * w + x] - tmp[Math.max(0, y - r) * w + x]; }
  }
  return out;
}

// inside: Uint8Array w*h (1 = thread). em: the font size in mask pixels. Returns Float32Array of
// [x, y, angle, half-length, shade] per strand, in mask pixels.
function satinStrands(inside, w, h, em, seed = 7) {
  const N = w * h, D = new Float32Array(N);
  // chamfer 3-4 distance to the nearest outside pixel
  for (let i = 0; i < N; i++) D[i] = inside[i] ? 1e9 : 0;
  for (let y = 1; y < h; y++) for (let x = 1; x < w - 1; x++) {
    const i = y * w + x; if (!D[i]) continue;
    D[i] = Math.min(D[i], D[i - 1] + 3, D[i - w] + 3, D[i - w - 1] + 4, D[i - w + 1] + 4);
  }
  for (let y = h - 2; y >= 0; y--) for (let x = w - 2; x > 0; x--) {
    const i = y * w + x; if (!D[i]) continue;
    D[i] = Math.min(D[i], D[i + 1] + 3, D[i + w] + 3, D[i + w + 1] + 4, D[i + w - 1] + 4);
  }
  for (let i = 0; i < N; i++) D[i] = D[i] >= 1e9 ? 0 : D[i] / 3;
  // structure tensor of the gradient, smoothed: a stable orientation even on the stroke's ridge
  const jxx = new Float32Array(N), jxy = new Float32Array(N), jyy = new Float32Array(N);
  for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) {
    const i = y * w + x, gx = (D[i + 1] - D[i - 1]) / 2, gy = (D[i + w] - D[i - w]) / 2;
    jxx[i] = gx * gx; jxy[i] = gx * gy; jyy[i] = gy * gy;
  }
  const r = Math.max(2, Math.round(em * 0.035));
  const Sxx = boxBlur(jxx, w, h, r), Sxy = boxBlur(jxy, w, h, r), Syy = boxBlur(jyy, w, h, r);
  let s = seed >>> 0 || 1;
  const rand = () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
  const step = em * 0.03, lim = em * 0.45, out = [];
  const reach = (x0, y0, cx, cy) => {
    let d = 0;
    while (d < lim) {
      const xx = (x0 + cx * d) | 0, yy = (y0 + cy * d) | 0;
      if (xx < 0 || yy < 0 || xx >= w || yy >= h || !inside[yy * w + xx]) break;
      d += 1;
    }
    return d;
  };
  for (let y = 0; y < h; y += step * 0.75) for (let x = 0; x < w; x += step * 0.75) {
    const jx = x + (rand() - 0.5) * step * 0.4, jy = y + (rand() - 0.5) * step * 0.4, i = (jy | 0) * w + (jx | 0);
    if (jx < 0 || jy < 0 || jx >= w || jy >= h || !inside[i]) continue;
    const th = 0.5 * Math.atan2(2 * Sxy[i], Sxx[i] - Syy[i]);
    // A strand across the stroke is about twice the distance-to-edge at its middle. At stroke ends the
    // field points along the stroke, so the strand is turned a quarter and tried again.
    for (const t of [th, th + Math.PI / 2]) {
      const cx = Math.cos(t), cy = Math.sin(t), a0 = reach(jx, jy, -cx, -cy), a1 = reach(jx, jy, cx, cy);
      const mx = jx + cx * (a1 - a0) / 2, my = jy + cy * (a1 - a0) / 2, dm = D[(my | 0) * w + (mx | 0)] || 0;
      if (a0 + a1 <= 2 * dm * 1.35 + 2 * step) { out.push(mx, my, t, (a0 + a1) / 2 + 1, rand()); break; }
    }
  }
  return new Float32Array(out);
}

// Paint the strands as thread on an OffscreenCanvas and encode it, all off the main thread.
// alpha: the letters' coverage at output size (W*H bytes). fd: output pixels per field pixel.
const LIGHT = -0.9, LO = [40, 62, 94], HI = [112, 140, 180];
const mix = (p, q, t) => p.map((v, k) => Math.round(v + (q[k] - v) * t)).join(',');
// Canvases here are CPU-backed (willReadFrequently): thousands of short strokes on a GPU canvas would
// queue in the GPU process, and the page's own frames wait behind them.
const ctx2d = cv => cv.getContext('2d', {willReadFrequently: true});
async function renderSatin({alpha, W, H, fd, em, step, K}) {
  if (typeof OffscreenCanvas === 'undefined') throw new Error('No OffscreenCanvas');
  const fw = Math.ceil(W / fd), fh = Math.ceil(H / fd), inside = new Uint8Array(fw * fh);
  for (let y = 0; y < fh; y++) for (let x = 0; x < fw; x++) {
    const sx = Math.min(W - 1, x * fd + (fd >> 1)), sy = Math.min(H - 1, y * fd + (fd >> 1));
    inside[y * fw + x] = alpha[sy * W + sx] > 127 ? 1 : 0;
  }
  const st = satinStrands(inside, fw, fh, em);
  const rgba = new Uint8ClampedArray(W * H * 4);
  for (let i = 0; i < W * H; i++) rgba[i * 4 + 3] = alpha[i];
  const mask = new OffscreenCanvas(W, H); ctx2d(mask).putImageData(new ImageData(rgba, W, H), 0, 0);
  const out = new OffscreenCanvas(W, H), c = ctx2d(out);
  c.drawImage(mask, 0, 0); c.globalCompositeOperation = 'source-in'; c.fillStyle = 'rgb(30,46,70)'; c.fillRect(0, 0, W, H); // underlay
  c.globalCompositeOperation = 'source-over'; c.lineCap = 'round';
  const order = []; for (let i = 0; i < st.length; i += 5) order.push(i);
  order.sort((a, b) => st[a + 4] - st[b + 4]);
  const line = (x, y, dx, dy) => { c.beginPath(); c.moveTo(x - dx, y - dy); c.lineTo(x + dx, y + dy); c.stroke(); };
  for (const i of order) {
    // groove, then the thread body shaded by its angle to the light (the satin shimmer), then a thin sheen
    const x = st[i] * fd, y = st[i + 1] * fd, th = st[i + 2], half = st[i + 3] * fd, k = st[i + 4];
    const dx = Math.cos(th) * half, dy = Math.sin(th) * half, lit = 0.5 + 0.5 * Math.cos(2 * (th - LIGHT));
    c.lineWidth = step * 1.05; c.strokeStyle = 'rgb(24,38,60)'; line(x, y, dx, dy);
    c.lineWidth = step * 0.7; c.strokeStyle = `rgb(${mix(LO, HI, lit * 0.85 + k * 0.15)})`; line(x, y, dx, dy);
    c.lineWidth = step * 0.22; c.strokeStyle = `rgba(200,214,236,${(0.12 + 0.4 * lit).toFixed(2)})`; line(x, y, dx * 0.55, dy * 0.55);
  }
  c.globalCompositeOperation = 'destination-in'; c.drawImage(mask, 0, 0);
  // The satin rolls under at its edges: the outside, blurred, darkens a soft rim just inside the letters.
  if ('filter' in c) {
    const rim = new OffscreenCanvas(W, H), r = ctx2d(rim);
    r.fillStyle = 'rgba(12,22,38,0.55)'; r.fillRect(0, 0, W, H); r.globalCompositeOperation = 'destination-out'; r.drawImage(mask, 0, 0);
    c.globalCompositeOperation = 'source-atop'; c.filter = `blur(${(K * 1.5).toFixed(1)}px)`; c.drawImage(rim, 0, 0); c.filter = 'none';
  }
  // The thread sits on the cloth: a soft shadow one pixel down, baked in here (an SVG filter over the
  // picture would cost the page a slow repaint every frame of the sewing).
  const sh = new OffscreenCanvas(W, H), g = ctx2d(sh);
  g.fillStyle = 'rgba(11,21,34,0.32)'; g.fillRect(0, 0, W, H); g.globalCompositeOperation = 'destination-in'; g.drawImage(mask, 0, 0);
  const done = new OffscreenCanvas(W, H), f = ctx2d(done);
  if ('filter' in f) f.filter = `blur(${(K * 0.6).toFixed(1)}px)`;
  f.drawImage(sh, 0, K); f.filter = 'none'; f.drawImage(out, 0, 0);
  let blob = await done.convertToBlob({type: 'image/webp', quality: 0.92});
  if (blob.type !== 'image/webp') blob = await done.convertToBlob({type: 'image/png'});
  // The page's CSP allows data: images but not blob: ones.
  return new FileReaderSync().readAsDataURL(blob);
}

if (typeof self !== 'undefined' && typeof self.postMessage === 'function' && typeof module === 'undefined' && typeof document === 'undefined') {
  self.onmessage = async e => {
    const {id} = e.data;
    try {
      self.postMessage({id, href: await renderSatin(e.data)});
    } catch (err) {
      self.postMessage({id, error: String(err && err.message || err)});
    }
  };
}
if (typeof module !== 'undefined') module.exports = {satinStrands};
