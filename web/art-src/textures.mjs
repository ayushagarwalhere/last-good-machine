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

/**
 * @param {{size:number, cell:number, base:number[], warp:number[], weft:number[], twill:boolean, seed:number}} o
 */
function weave({ size, cell, base, warp, weft, twill, seed, speck = 0 }) {
  const random = rng(seed),
    canvas = createCanvas(size, size),
    ctx = canvas.getContext('2d');
  const n = size / cell;
  if (!Number.isInteger(n)) throw new Error('tile size must be a multiple of the cell');
  const slubRow = Array.from({ length: n }, () => 0.85 + random() * 0.3); // thick and thin yarns
  const slubCol = Array.from({ length: n }, () => 0.85 + random() * 0.3);
  const cloud = periodicNoise(6, random),
    fine = periodicNoise(24, random);
  ctx.fillStyle = `rgb(${base.join(',')})`;
  ctx.fillRect(0, 0, size, size);
  const img = ctx.getImageData(0, 0, size, size),
    px = img.data;
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const i = Math.floor(x / cell),
        j = Math.floor(y / cell);
      const u = (x % cell) / cell,
        v = (y % cell) / cell;
      const over = twill ? (i + j * 1) % 4 < 2 : (i + j) % 2 === 0; // warp on top?
      const col = over ? warp : weft;
      // a yarn is round: bright along its middle, dark at its sides
      const across = over ? u : v,
        along = over ? v : u;
      const thick = over ? slubCol[i] : slubRow[j];
      const profile = Math.sin(Math.PI * Math.min(1, Math.max(0, (across - 0.5) / thick + 0.5)));
      const dip = 0.78 + 0.22 * Math.sin(Math.PI * along);
      let k =
        (0.9 + 0.1 * profile) *
        (0.94 + 0.06 * dip) *
        (0.99 + 0.015 * cloud(x / size, y / size)) *
        (0.985 + 0.02 * fine(x / size, y / size));
      if (speck && random() < speck) k *= 1.25;
      const o = (y * size + x) * 4;
      px[o] = Math.min(255, col[0] * k);
      px[o + 1] = Math.min(255, col[1] * k);
      px[o + 2] = Math.min(255, col[2] * k);
    }
  }
  ctx.putImageData(img, 0, 0);
  return canvas;
}

export const linen = () =>
  weave({ size: 336, cell: 4, base: [230, 230, 228], warp: [243, 243, 241], weft: [236, 236, 234], twill: false, seed: 11, speck: 0.002 });
export const denim = () =>
  weave({ size: 320, cell: 4, base: [26, 46, 82], warp: [36, 62, 104], weft: [54, 78, 116], twill: true, seed: 23, speck: 0.01 });
