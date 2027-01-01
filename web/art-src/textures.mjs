// Seamless woven textures, drawn thread by thread: off-white linen (plain weave) and navy denim (twill).
import { createCanvas } from '@napi-rs/canvas';
import { rng } from './geometry.mjs';

/** Periodic value noise: n cells across, wraps at the tile edge. */
function periodicNoise(n, random) {
  const v = Array.from({ length: n * n }, () => random());
  return (x, y) => {
    const fx = (((x % 1) + 1) % 1) * n,
      fy = (((y % 1) + 1) % 1) * n;
    const x0 = Math.floor(fx),
      y0 = Math.floor(fy),
      tx = fx - x0,
      ty = fy - y0;
    const at = (i, j) => v[((j + n) % n) * n + ((i + n) % n)];
    const sx = tx * tx * (3 - 2 * tx),
      sy = ty * ty * (3 - 2 * ty);
    return (at(x0, y0) * (1 - sx) + at(x0 + 1, y0) * sx) * (1 - sy) + (at(x0, y0 + 1) * (1 - sx) + at(x0 + 1, y0 + 1) * sx) * sy;
  };
}

/** Per-pixel hash in [0, 1): fibre-level grain that is not a lattice. */
const hash = (x, y, s) => {
  let h = Math.imul(x * 374761393 + y * 668265263 + s * 2147483647, 1274126177);
  h = Math.imul(h ^ (h >>> 13), 1103515245);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
};

/**
 * A woven tile, drawn yarn by yarn at 2x (the CSS shows it at half size, crisp on retina screens).
 * Each crossing shows the yarn on top as a rounded crown that dives into the cloth at its ends;
 * between crowns the yarn underneath shows in shadow, and at the corners the gaps of the weave.
 * Every random quantity is indexed per yarn modulo the cell count, so the tile repeats seamlessly.
 * @param {{n:number, size:number, warp:number[], weft:number[], mean:number[], twill:boolean, seed:number, speck?:number, contrast?:number}} o
 */
function weave({ n, size, warp, weft, mean, twill, seed, speck = 0, contrast = 1 }) {
  const random = rng(seed),
    canvas = createCanvas(size, size),
    ctx = canvas.getContext('2d');
  const cell = size / n;
  // thick and thin yarns, and the odd slub where a yarn swells for a few crossings
  const yarn = () => Array.from({ length: n }, () => 0.86 + random() * 0.22);
  const thickCol = yarn(),
    thickRow = yarn();
  const shadeCol = Array.from({ length: n }, () => 0.985 + random() * 0.03),
    shadeRow = Array.from({ length: n }, () => 0.985 + random() * 0.03);
  const crossing = Array.from({ length: n * n }, () => 0.985 + random() * 0.03);
  // the gaps of the weave, where four crossings meet: most show as a small dark pore, some are closed
  const pore = Array.from({ length: n * n }, () => (random() < 0.75 ? 0.1 + random() * 0.14 : 0));
  // a real yarn wanders: each crossing's crown sits a little off the grid and is a little fatter or thinner
  const wander = Array.from({ length: n * n }, () => [(random() - 0.5) * 0.16, 0.9 + random() * 0.2]);
  const cloud = periodicNoise(5, random),
    mottle = periodicNoise(18, random);
  const lum = new Float32Array(size * size),
    top = new Uint8Array(size * size);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const fx = (x + 0.5) / cell,
        fy = (y + 0.5) / cell;
      const i = Math.floor(fx) % n,
        j = Math.floor(fy) % n;
      const u = fx - Math.floor(fx),
        v = fy - Math.floor(fy);
      const over = twill ? (i + j) % 4 !== 3 : (i + j) % 2 === 0; // warp (vertical) on top?
      const [shift, fat] = wander[j * n + i];
      const across = (over ? u : v) - shift,
        // a twill warp floats over three picks: it dives only at the ends of its float
        along = over ? (twill ? (((i + j) % 4) + v) / 3 : v) : u;
      // a twill's warp floats are packed shoulder to shoulder; a plain weave leaves a little room
      const hw = (twill && over ? 0.52 : 0.47) * fat * (over ? thickCol[i] : thickRow[j]);
      let k;
      const off = Math.abs(across - 0.5);
      if (off < hw) {
        // the crown: a rounded nub, lit from the top left, falling away as the yarn dives at its ends
        const r = Math.min(1, Math.hypot(off / hw, (along - 0.5) / 0.56));
        const lit = 1 + 0.04 * (0.5 - across) * (over ? 1 : -1);
        k = (0.92 + 0.08 * Math.cos((r * Math.PI) / 2)) * lit * (over ? shadeCol[i] : shadeRow[j]);
        top[y * size + x] = over ? 1 : 2;
      } else {
        // between crowns: the crossing yarn, in a little shadow
        k = 0.9;
        top[y * size + x] = over ? 2 : 1;
      }
      {
        // a pore at the nearest corner, stretched along the weft as canvas pores are
        const ci = (Math.floor(fx) + (u > 0.5 ? 1 : 0)) % n,
          cj = (Math.floor(fy) + (v > 0.5 ? 1 : 0)) % n;
        const pr = pore[cj * n + ci];
        const d = Math.hypot((u > 0.5 ? 1 - u : u) / 1.6, v > 0.5 ? 1 - v : v);
        if (pr && d < pr) k *= 0.74 + 0.26 * (d / pr) ** 2;
      }
      k *= crossing[j * n + i];
      k *= 0.995 + 0.01 * cloud(x / size, y / size);
      k *= 0.99 + 0.02 * mottle(x / size, y / size);
      k *= 0.97 + 0.06 * hash(x, y, seed); // fibres
      if (speck && hash(y, x, seed + 1) < speck) k *= 1.18; // stray bright fibre
      lum[y * size + x] = k ** contrast; // dark cloth shows its weave harder than pale cloth
    }
  }
  // a touch of softness, as a photograph of cloth has (wraps at the edges, so the tile stays seamless)
  const soft = new Float32Array(size * size);
  for (let y = 0; y < size; y++)
    for (let x = 0; x < size; x++) {
      let t = 0;
      for (let dy = -1; dy <= 1; dy++)
        for (let dx = -1; dx <= 1; dx++) t += lum[((y + dy + size) % size) * size + ((x + dx + size) % size)] * (dx || dy ? 1 : 4);
      soft[y * size + x] = t / 12;
    }
  lum.set(soft);
  // scale so the tile's average colour is exactly the page's fabric colour
  const acc = [0, 0, 0];
  for (let p = 0; p < size * size; p++) {
    const col = top[p] === 1 ? warp : weft;
    for (let c = 0; c < 3; c++) acc[c] += col[c] * lum[p];
  }
  const gain = acc.map((s, c) => (mean[c] * size * size) / s);
  const img = ctx.createImageData(size, size),
    px = img.data;
  for (let p = 0; p < size * size; p++) {
    const col = top[p] === 1 ? warp : weft;
    for (let c = 0; c < 3; c++) px[p * 4 + c] = Math.max(0, Math.min(255, Math.round(col[c] * lum[p] * gain[c])));
    px[p * 4 + 3] = 255;
  }
  ctx.putImageData(img, 0, 0);
  return canvas;
}

// Linen: plain weave, about 4.7 CSS px a yarn, on a 336 CSS px tile (672 px image).
export const linen = () =>
  weave({ n: 72, size: 672, warp: [246, 246, 244], weft: [238, 238, 235], mean: [228, 228, 226], twill: false, seed: 11, speck: 0.002 });
// Denim: 3/1 twill, navy warp over a slightly paler weft, averaging the page's denim colour, on a 320 CSS px tile (640 px image).
export const denim = () =>
  weave({
    n: 80,
    size: 640,
    warp: [30, 56, 100],
    weft: [40, 62, 104],
    mean: [32, 56, 96],
    twill: true,
    seed: 23,
    speck: 0.006,
    contrast: 3,
  });
