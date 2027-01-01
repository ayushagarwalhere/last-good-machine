// Original line drawings for the story grid. Sew order = array order.
// Paths use absolute M/L/C/Q/Z only; small helpers below build the repeated shapes.
import { parsePath, resample } from './geometry.mjs';

const r1 = n => Math.round(n * 10) / 10;

// Map every coordinate pair in a path through f (all commands here take x y pairs).
function tf(d, f) {
  const t = d.trim().split(/\s+/);
  const o = [];
  for (let i = 0; i < t.length;) {
    if (/^[A-Z]$/.test(t[i])) {
      o.push(t[i]);
      i += 1;
      continue;
    }
    const [x, y] = f(+t[i], +t[i + 1]);
    o.push(r1(x), r1(y));
    i += 2;
  }
  return o.join(' ');
}
const rot = (cx, cy, deg, dx = 0, dy = 0) => {
  const a = (deg * Math.PI) / 180,
    c = Math.cos(a),
    s = Math.sin(a);
  return (x, y) => [cx + (x - cx) * c - (y - cy) * s + dx, cy + (x - cx) * s + (y - cy) * c + dy];
};
const mirror = ax => (x, y) => [2 * ax - x, y];

// Slightly wobbly ellipse (hand-drawn), as 4 cubic curves. wob = max radius jitter.
function ell(cx, cy, rx, ry, { close = false, wob = 0, seed = 1, start = 0 } = {}) {
  let s = seed;
  const rnd = () => ((s = (s * 9301 + 49297) % 233280) / 233280 - 0.5) * 2 * wob;
  const k = 0.5523;
  const pts = [];
  for (let q = 0; q < 4; q++) {
    const a = start + (q * Math.PI) / 2;
    pts.push([a, rx + rnd(), ry + rnd()]);
  }
  const P = (a, fx, fy) => [cx + Math.cos(a) * fx, cy + Math.sin(a) * fy];
  let d = `M ${P(pts[0][0], pts[0][1], pts[0][2]).map(r1).join(' ')}`;
  for (let q = 0; q < 4; q++) {
    const [a0, x0, y0] = pts[q];
    const [, x1, y1] = pts[(q + 1) % 4];
    const a1n = a0 + Math.PI / 2;
    const p0 = P(a0, x0, y0),
      p1 = P(a1n, x1, y1);
    const c0 = [p0[0] - Math.sin(a0) * k * x0, p0[1] + Math.cos(a0) * k * y0];
    const c1 = [p1[0] + Math.sin(a1n) * k * x1, p1[1] - Math.cos(a1n) * k * y1];
    d += ` C ${[...c0, ...c1, ...p1].map(r1).join(' ')}`;
  }
  return close ? d + ' Z' : d;
}
// Rounded rectangle, optionally rotated about its centre.
function rrect(x, y, w, h, rad, { deg = 0, close = false } = {}) {
  const d =
    `M ${x + rad} ${y} L ${x + w - rad} ${y} Q ${x + w} ${y} ${x + w} ${y + rad} L ${x + w} ${y + h - rad} Q ${x + w} ${y + h} ${x + w - rad} ${y + h} L ${x + rad} ${y + h} Q ${x} ${y + h} ${x} ${y + h - rad} L ${x} ${y + rad} Q ${x} ${y} ${x + rad} ${y}` +
    (close ? ' Z' : '');
  return deg ? tf(d, rot(x + w / 2, y + h / 2, deg)) : tf(d, (a, b) => [a, b]);
}

const inside = (p, poly) => {
  let c = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++)
    if (poly[i].y > p.y !== poly[j].y > p.y && p.x < poly[i].x + ((p.y - poly[i].y) * (poly[j].x - poly[i].x)) / (poly[j].y - poly[i].y))
      c = !c;
  return c;
};
/**
 * Line art has no depth: a line behind a hand would be sewn straight through it. hide() drops the
 * parts of a stroke that fall inside any occluder (closed paths), keeping the rest as polylines.
 */
export function hide(stroke, occluders) {
  const polys = occluders.flatMap(d => parsePath(d, 1));
  const runs = [];
  for (const sub of parsePath(stroke.d, 0.8)) {
    let cur = [];
    // resampled, so a long straight segment is cut where it meets an occluder, not dropped whole
    for (const p of resample(sub, 1)) {
      if (polys.some(poly => inside(p, poly))) {
        if (cur.length > 1) runs.push(cur);
        cur = [];
      } else cur.push(p);
    }
    if (cur.length > 1) runs.push(cur);
  }
  return runs.filter(r => r.length > 2).map(r => ({ ...stroke, d: r.map((p, k) => `${k ? 'L' : 'M'} ${r1(p.x)} ${r1(p.y)}`).join(' ') }));
}

const run = d => ({ d, kind: 'run' });
const sat = (d, width) => ({ d, kind: 'satin', width });
const fill = (d, angle, holes) => ({ d, kind: 'fill', angle, ...(holes ? { holes } : {}) });

// ---------- Person A: woman in her 30s, chin-length bob with curtain fringe ----------
// Drawn upright, face centre x = 282. Options pick the eyes, brows and mouth.
function headA({ eyes = 'open', brows = 'relax', mouth = 'rest', bags = false }) {
  const M = mirror(282);
  const both = (d, mk) => [mk(d), mk(tf(d, M))];
  const S = [];
  // face contour (jaw + chin) and neck
  S.push(run('M 207 214 C 201 236 199 254 201 268'));
  S.push(run('M 202 322 C 208 356 230 386 258 402 C 268 407 278 409 286 409 C 310 408 333 394 350 372'));
  S.push(run('M 201 268 C 189 259 180 271 182 289 C 184 305 191 318 202 322'));
  S.push(run('M 195 281 C 190 289 191 299 196 306'));
  S.push(run('M 252 400 C 254 425 251 450 242 472'));
  S.push(run('M 322 396 C 320 424 324 450 335 471'));
  S.nBase = S.length;
  // brows
  if (brows === 'frown') {
    S.push(sat('M 212 233 C 228 227 247 230 263 240', 5));
    S.push(sat('M 352 233 C 337 226 318 229 302 240', 5));
    S.push(run('M 279 236 C 277 242 278 247 281 251'));
    S.push(run('M 288 237 C 290 242 289 246 287 250'));
  } else if (brows === 'tired') {
    S.push(sat('M 213 240 C 226 232 245 230 262 236', 4.5));
    S.push(sat('M 351 240 C 338 231 319 229 302 235', 4.5));
  } else {
    S.push(sat('M 212 241 C 226 232 246 231 262 236', 4.5));
    S.push(sat('M 352 242 C 338 232 318 230 302 236', 4.5));
  }
  // eyes
  if (eyes === 'closed') {
    S.push(...both('M 217 263 C 226 273 248 274 260 263', d => sat(d, 3.5)));
    S.push(...both('M 226 271 L 222 277', run));
    S.push(...both('M 240 273 L 239 280', run));
    S.push(...both('M 252 271 L 255 277', run));
    S.push(...both('M 222 253 C 231 248 246 247 255 251', run));
  } else {
    const down = eyes === 'down';
    S.push(...both(down ? 'M 216 265 C 224 256 246 254 260 264' : 'M 216 264 C 223 253 246 250 260 261', d => sat(d, 4)));
    S.push(...both(down ? 'M 222 269 C 231 274 248 273 257 267' : 'M 222 268 C 230 274 248 273 257 265', run));
    S.push(...both(down ? 'M 220 254 C 230 248 246 247 256 252' : 'M 221 252 C 230 246 246 245 256 250', run));
    S.push(fill(ell(down ? 241 : 239, down ? 266.5 : 262.5, 6.5, 6.5, { close: true, wob: 0.6, seed: 3 }), 35));
    S.push(fill(ell(down ? 331 : 327, down ? 266.5 : 262.5, 6.5, 6.5, { close: true, wob: 0.6, seed: 5 }), 35));
  }
  if (bags) S.push(...both('M 225 279 C 233 284 246 284 254 279', run));
  // nose: bridge down the shaded side, then the tip and a nostril
  S.push(run('M 276 262 C 274 285 270 302 265 313 C 268 322 281 325 292 319'));
  S.push(run('M 297 312 C 301 316 300 320 296 322'));
  // mouth
  if (mouth === 'sleep') {
    S.push(sat('M 261 350 C 271 354 293 354 305 349', 3));
    S.push(run('M 270 361 C 279 365 291 365 298 360'));
  } else if (mouth === 'half') {
    S.push(sat('M 258 352 C 270 356 290 354 307 344', 3));
    S.push(run('M 308 340 C 312 344 312 349 309 353'));
    S.push(run('M 268 363 C 278 368 291 367 299 361'));
  } else if (mouth === 'tight') {
    S.push(sat('M 261 352 C 270 349 278 350 283 352 C 289 349 297 349 306 353', 3));
    S.push(run('M 270 361 C 279 364 290 364 297 360'));
  } else {
    S.push(sat('M 258 350 C 268 345 276 346 282 349 C 288 346 298 345 308 350', 3));
    S.push(run('M 266 360 C 276 366 292 366 300 359'));
  }
  // hair: crown + curtain fringe, then the two side panels of the bob
  // Side part at x~250. Left side tucked behind the ear; right side swept over the brow.
  // Locks are separate fills so thin lines of linen read as shine between them.
  S.push(
    fill(
      'M 244 106 C 204 112 172 148 164 204 C 158 262 158 340 168 398 C 182 404 198 402 210 394 C 196 372 186 348 180 322 C 174 308 172 294 175 282 C 180 252 192 228 206 210 C 222 188 236 146 244 106 Z',
      70,
    ),
  );
  S.push(
    fill(
      'M 268 100 C 330 92 390 128 402 198 C 412 258 412 330 406 394 C 398 400 390 402 382 402 C 388 360 392 320 390 262 C 388 200 356 146 300 116 C 290 110 280 105 268 100 Z',
      110,
    ),
  );
  S.push(
    fill(
      'M 294 120 C 348 150 382 204 385 262 C 387 320 382 362 377 402 C 362 404 352 402 344 398 C 358 360 366 300 362 248 C 356 208 334 180 302 166 C 292 154 288 140 292 124 Z',
      105,
    ),
  );
  S.push(
    fill(
      'M 252 110 C 262 138 278 156 296 170 C 328 188 350 212 356 242 C 336 220 306 208 274 204 C 250 201 234 197 222 192 C 234 166 244 138 249 109 Z',
      150,
    ),
  );
  // strands: flicks at the ends and a few loose hairs
  S.push(sat('M 168 398 C 178 406 194 408 210 400', 3.5));
  S.push(sat('M 406 394 C 396 406 376 410 352 402', 3.5));
  S.push(sat('M 226 192 C 218 204 212 214 208 226', 3));
  S.push(sat('M 350 236 C 358 248 362 262 360 278', 3));
  S.push(run('M 256 108 C 262 104 270 102 278 102'));
  return S;
}

// ---------- story-1: asleep on a pillow, blanket pulled up ----------
function story1() {
  const f = rot(284, 470, -17, -4, 6);
  const raw = headA({ eyes: 'closed', brows: 'relax', mouth: 'sleep' });
  const NB = raw.nBase;
  const head = raw.map(s => ({ ...s, d: tf(s.d, f) }));
  const S = [];
  // pillow behind the head: edges, piping, a corner, creases where the head presses
  S.push(run('M 0 74 C 56 60 118 64 150 116'));
  S.push(run('M 0 90 C 52 78 104 82 132 122'));
  S.push(run('M 0 452 C 50 458 110 454 150 442'));
  S.push(run('M 28 150 C 46 210 50 300 42 392'));
  S.push(run('M 80 190 C 68 232 66 280 72 322'));
  S.push(run('M 96 430 C 110 440 124 444 138 444'));
  S.push(...head.slice(0, NB));
  // shoulders above the blanket
  S.push(run('M 336 474 C 392 474 448 482 512 498'));
  S.push(run('M 236 488 C 210 492 180 496 150 500'));
  S.push(...head.slice(NB));
  // blanket: hem edge, hem stitch, then three fill panels with fold gaps
  S.push(sat('M 0 500 C 80 488 162 510 252 502 C 340 494 440 510 560 494', 6));
  S.push(run('M 0 520 C 82 510 164 530 252 522 C 342 514 440 530 560 514'));
  S.push(fill('M 0 534 C 80 524 150 540 198 538 C 190 566 184 594 184 620 L 0 620 Z', 35));
  S.push(fill('M 208 538 C 280 536 330 530 386 530 C 384 560 392 592 402 620 L 194 620 C 194 594 200 566 208 538 Z', 35));
  S.push(fill('M 396 530 C 450 530 500 534 560 528 L 560 620 L 412 620 C 402 592 394 560 396 530 Z', 35));
  return {
    w: 560,
    h: 620,
    label: 'Line drawing: a woman with a short bob asleep, head tilted onto a pillow, a blanket pulled up to her shoulders',
    strokes: S,
  };
}

// ---------- story-7: awake at night, reading a phone held near the chin ----------
// Fingers seen from the back, lying across the phone's back. phoneFinger() gives the top contour and
// the rounded tip that curls round the far edge; the last finger also closes its underside.
function phoneFinger(y, h, tx, last = false) {
  const S = [run(`M 436 ${y} C 410 ${y - 1} 378 ${y - 1} ${tx + 7} ${y} C ${tx + 1} ${y + 1} ${tx - 1} ${y + h - 3} ${tx + 6} ${y + h}`)];
  if (last) S.push(run(`M ${tx + 6} ${y + h} C 380 ${y + h + 1} 408 ${y + h + 1} 430 ${y + h - 1}`));
  return S;
}
function story7() {
  const head = headA({ eyes: 'down', brows: 'frown', mouth: 'tight' });
  const NB = head.nBase;
  const ph = rot(394, 478, 6); // the phone and the hand that holds it, tilted a little toward her
  const at = list => list.map(st => ({ ...st, d: tf(st.d, ph) }));
  const phoneBody = tf(rrect(352, 404, 76, 148, 14, { close: true }), ph);
  const hand = tf(
    'M 344 473 L 436 473 C 452 477 461 496 459 514 C 457 532 449 546 441 556 L 439 620 L 403 620 L 403 560 L 409 535 L 350 536 Z',
    ph,
  );
  const S = [];
  S.push(...head.slice(0, NB));
  // shoulders and crew neck of a dark t-shirt, passing behind the phone and her hand
  for (const d of [
    'M 242 472 C 200 482 130 494 92 516 C 62 536 46 580 40 620',
    'M 335 471 C 380 480 440 492 476 515 C 502 536 514 580 520 620',
  ])
    S.push(...hide(run(d), [phoneBody, hand]));
  S.push(sat('M 236 476 C 254 500 316 502 340 474', 6));
  // the phone seen from the back (the screen faces her): case edge, camera island, two lenses and a flash
  S.push(...hide(sat(tf(rrect(352, 404, 76, 148, 14), ph), 4.5), [hand]));
  S.push(
    ...at([run(rrect(362, 414, 27, 42, 9)), run(ell(375.5, 426, 5.5, 5.5)), run(ell(375.5, 444, 5.5, 5.5)), run(ell(399, 421, 2.2, 2.2))]),
  );
  // her fingers across its back, tips curling round the far edge, then the back of the hand and wrist
  S.push(
    ...at([
      ...phoneFinger(476, 14, 348),
      ...phoneFinger(490, 14, 345),
      ...phoneFinger(504, 14, 348),
      ...phoneFinger(518, 13, 355, true),
      run('M 436 476 C 450 480 458 496 456 514 C 454 530 448 542 440 552 C 435 572 435 596 436 620'),
      run('M 410 532 C 408 542 406 551 405 561 C 404 580 404 600 405 620'),
      run('M 440 490 C 444 494 446 500 445 506'),
    ]),
  );
  S.push(...head.slice(NB));
  // the t-shirt, sewn round the phone and the raised forearm
  S.push(
    fill(
      'M 40 620 C 46 580 62 536 92 516 C 130 494 200 482 236 476 C 256 504 316 504 340 474 C 380 480 440 492 476 515 C 502 536 514 580 520 620 Z',
      35,
      [phoneBody, hand],
    ),
  );
  return {
    w: 560,
    h: 620,
    label: 'Line drawing: the same woman awake at night, frowning slightly as she reads a phone held up near her chin',
    strokes: S,
  };
}

// ---------- story-8: morning, tired half-smile, mug in both hands ----------
function story8() {
  const head = headA({ eyes: 'open', brows: 'tired', mouth: 'half', bags: true });
  const NB = head.nBase;
  const M = mirror(288);
  const S = [];
  S.push(...head.slice(0, NB));
  // cardigan outline over a plain tee
  S.push(run('M 242 472 C 200 482 130 494 92 516 C 62 536 46 580 40 620'));
  S.push(run('M 335 471 C 380 480 440 492 476 515 C 502 536 514 580 520 620'));
  S.push(run('M 238 478 C 256 500 316 502 338 476'));
  S.push(run('M 236 474 C 226 520 214 570 206 620'));
  S.push(run('M 340 474 C 352 520 364 570 372 620'));
  // the mug: rim, body and base, the coffee, steam, then two hands around it, the fingertips meeting
  // in front and the thumbs resting on the rim. Whatever the hands cover is not sewn.
  const handL = 'M 236 548 C 244 536 262 534 272 540 L 287 548 L 288 600 L 247 600 L 247 620 L 225 620 C 225 598 226 562 236 548 Z';
  const hands = [handL, tf(handL, M)];
  S.push(...hide(run(ell(288, 530, 44, 11, { wob: 1, seed: 7 })), hands));
  S.push(...hide(run('M 244 531 L 245 600 C 262 610 314 610 331 600 L 332 531'), hands));
  S.push(run('M 278 512 C 270 498 286 488 278 474 C 272 464 280 456 284 450'));
  S.push(run('M 302 512 C 296 500 308 492 302 480'));
  S.push(fill(ell(288, 530.5, 36, 6, { close: true, wob: 0.8, seed: 9 }), 20));
  // each finger follows the round of the mug, dipping a little toward its tip
  const finger = (y, h, tx) =>
    run(`M 231 ${y - 1} C 248 ${y + 2} 264 ${y + 6} ${tx - 6} ${y + 7} C ${tx} ${y + 7} ${tx + 2} ${y + h + 1} ${tx - 4} ${y + h + 3}`);
  const left = [
    finger(546, 12, 282),
    finger(559, 12, 284),
    finger(572, 12, 282),
    finger(585, 10, 277),
    run('M 273 598 C 263 599 253 598 244 596'),
    // the thumb along the rim, then the outside of the hand and the wrist
    run('M 233 545 C 240 539 252 536 263 538 C 271 539 274 544 269 547 C 262 550 250 551 243 552'),
    run('M 233 545 C 228 556 227 576 230 590 C 229 600 227 610 226 620'),
    run('M 246 597 C 246 605 246 613 246 620'),
  ];
  for (const st of left) S.push(st, { ...st, d: tf(st.d, M) });
  S.push(...head.slice(NB));
  // cardigan panels, with a knit seam line over each
  S.push(fill('M 40 620 C 46 580 62 536 92 516 C 130 494 200 482 236 474 C 228 512 220 548 216 580 C 214 596 212 610 211 620 Z', 40));
  S.push(
    fill(
      'M 340 474 C 380 480 440 492 476 515 C 502 536 514 580 520 620 L 366 620 C 362 600 358 580 356 560 C 352 530 346 500 340 474 Z',
      140,
    ),
  );
  S.push(sat('M 92 540 C 110 560 124 590 128 620', 3));
  S.push(sat('M 470 540 C 452 560 438 590 434 620', 3));
  return {
    w: 560,
    h: 620,
    label: 'Line drawing: the same woman in the morning with a small tired half-smile, holding a mug of coffee in both hands',
    strokes: S,
  };
}

// ---------- story-2: laptop at 3/4 on a desk, code on screen, coffee mug ----------
function story2() {
  const S = [];
  S.push(run('M 10 392 C 140 386 300 390 510 384'));
  // screen lid, bezel, hinge
  S.push(sat('M 128 72 L 356 104 C 362 105 364 108 364 114 L 356 290 L 122 272 L 122 80 C 122 75 124 72 128 72', 5));
  S.push(run('M 138 90 L 348 118 L 342 276 L 136 261 Z'));
  // base deck and front edge
  S.push(sat('M 122 274 L 356 292 L 440 354 L 190 344 Z', 4));
  S.push(run('M 190 344 L 190 352 L 440 362 L 440 354'));
  // keyboard well, key rows, trackpad
  S.push(run('M 152 286 L 344 300 L 384 326 L 180 316 Z'));
  S.push(run('M 162 293 L 352 306'));
  S.push(run('M 168 301 L 362 313'));
  S.push(run('M 174 309 L 372 320'));
  S.push(run('M 252 324 L 312 327 L 326 340 L 262 338 Z'));
  // code lines (slope follows the screen)
  const code = [
    [152, 112, 60],
    [152, 130, 96],
    [170, 148, 70],
    [170, 166, 120],
    [188, 184, 54],
    [188, 202, 88],
    [170, 220, 40],
    [152, 238, 74],
  ];
  for (const [x, y, len] of code) S.push(sat(`M ${x} ${y} L ${x + len} ${r1(y + len * 0.115)}`, 3));
  S.push(run('M 240 140 L 280 145'));
  S.push(run('M 256 194 L 300 199'));
  // mug
  S.push(run(ell(468, 300, 30, 9, { wob: 0.8, seed: 11 })));
  S.push(run('M 438 301 C 438 330 440 360 444 378 C 456 386 480 386 492 378 C 496 360 498 330 498 301'));
  S.push(sat('M 498 316 C 516 314 518 344 496 352', 5));
  S.push(fill(ell(468, 301, 24, 5.5, { close: true, wob: 0.5, seed: 12 }), 15));
  S.push(run('M 462 284 C 454 270 470 262 462 248 C 456 238 464 230 468 224'));
  S.push(run('M 478 286 C 472 276 484 268 478 256'));
  return {
    w: 520,
    h: 460,
    label: 'Line drawing: an open laptop on a desk, a few lines of code on its screen, a small coffee mug beside it',
    strokes: S,
  };
}

// ---------- story-3: one wall socket, two plugs fighting for it ----------
function story3() {
  const S = [];
  // wall plate, screw, socket face
  S.push(sat(rrect(92, 80, 176, 236, 22), 5));
  S.push(run(ell(180, 102, 6, 6, { wob: 0.4, seed: 2 })));
  S.push(run('M 176 104 L 184 100'));
  S.push(run(ell(180, 204, 64, 64, { wob: 1.2, seed: 4 })));
  // tag tied to the screw
  S.push(run('M 184 98 C 214 74 250 62 292 66'));
  S.push(sat('M 300 52 L 372 52 L 372 94 L 300 94 L 286 73 L 300 52', 4));
  S.push(run(ell(302, 73, 4, 4, { wob: 0.3, seed: 6 })));
  // plug 1, already in: body over the socket, cable dropping away
  S.push(run(rrect(146, 168, 68, 76, 14)));
  S.push(fill(rrect(152, 174, 56, 64, 10, { close: true }), 45));
  S.push(sat('M 180 244 C 180 300 164 350 120 392 C 96 414 70 430 40 450', 7));
  S.push(run('M 172 244 L 172 262 L 188 262 L 188 244'));
  // plug 2, crowding in from the right, prongs aimed at the occupied socket
  S.push(run(rrect(300, 168, 72, 64, 12, { deg: -14 })));
  S.push(fill(rrect(306, 174, 60, 52, 9, { deg: -14, close: true }), 135));
  S.push(sat('M 300 190 L 270 196', 4));
  S.push(sat('M 304 212 L 274 218', 4));
  S.push(sat('M 372 196 C 410 190 440 220 446 270 C 452 320 470 370 510 400', 7));
  // motion marks: it keeps pushing
  S.push(run('M 390 150 C 402 146 414 146 424 150'));
  S.push(run('M 396 132 C 410 127 424 128 436 134'));
  S.push(run('M 286 248 C 292 258 300 264 310 266'));
  return {
    w: 520,
    h: 460,
    label: 'Line drawing: a wall socket with a small tag, one plug already in it and a second plug crowding in beside it',
    strokes: S,
  };
}

// ---------- story-4: ten beads on a thread, bead nine cracked ----------
function story4() {
  const S = [];
  const xs = Array.from({ length: 10 }, (_, i) => 62 + i * 64);
  const yAt = x => 118 + 70 * Math.sin((Math.PI * (x - 10)) / 680);
  S.push(run('M 10 118 C 4 132 8 146 18 150'));
  S.push(run('M 690 118 C 696 132 692 146 682 150'));
  // the thread line above is a cubic, so put beads on that curve
  const bez = t => {
    const p0 = [10, yAt(10)],
      p1 = [200, yAt(10) + 110],
      p2 = [500, yAt(690) + 110],
      p3 = [690, yAt(690)];
    const u = 1 - t;
    return [0, 1].map(k => u * u * u * p0[k] + 3 * u * u * t * p1[k] + 3 * u * t * t * p2[k] + t * t * t * p3[k]);
  };
  const onCurve = x => {
    let lo = 0,
      hi = 1;
    for (let i = 0; i < 40; i++) {
      const m = (lo + hi) / 2;
      if (bez(m)[0] < x) lo = m;
      else hi = m;
    }
    return bez(lo);
  };
  const q = (a, b) => {
    const [ax, ay] = onCurve(a),
      [bx, by] = onCurve(b),
      [mx, my] = onCurve((a + b) / 2);
    return run(`M ${r1(ax)} ${r1(ay)} Q ${r1(2 * mx - (ax + bx) / 2)} ${r1(2 * my - (ay + by) / 2)} ${r1(bx)} ${r1(by)}`);
  };
  const gaps = [[10.5, xs[0] - 25]];
  for (let i = 0; i < 9; i++) gaps.push([xs[i] + 25, xs[i + 1] - 25]);
  gaps.push([xs[9] + 25, 689.5]);
  S.push(...gaps.map(([a, b]) => q(a, b)));
  xs.forEach((x, i) => {
    const [cx, cy] = onCurve(x);
    S.push(sat(ell(cx, cy, 25, 24, { wob: 1.2, seed: 20 + i, start: -Math.PI / 2 }), 5));
    if (i === 8) {
      S.push(
        sat(
          `M ${r1(cx - 20)} ${r1(cy - 12)} L ${r1(cx - 9)} ${r1(cy - 2)} L ${r1(cx - 2)} ${r1(cy - 12)} L ${r1(cx + 5)} ${r1(cy + 4)} L ${r1(cx + 13)} ${r1(cy - 3)} L ${r1(cx + 21)} ${r1(cy + 11)}`,
          3,
        ),
      );
      S.push(run(`M ${r1(cx + 5)} ${r1(cy + 4)} L ${r1(cx + 2)} ${r1(cy + 16)}`));
      S.push(run(`M ${r1(cx + 30)} ${r1(cy + 14)} L ${r1(cx + 35)} ${r1(cy + 20)}`));
      S.push(run(`M ${r1(cx + 26)} ${r1(cy + 26)} L ${r1(cx + 28)} ${r1(cy + 33)}`));
    } else {
      S.push(run(`M ${r1(cx - 14)} ${r1(cy - 6)} C ${r1(cx - 12)} ${r1(cy - 13)} ${r1(cx - 6)} ${r1(cy - 16)} ${r1(cx)} ${r1(cy - 16)}`));
    }
  });
  return { w: 700, h: 300, label: 'Line drawing: ten round beads on a sagging thread, the ninth bead cracked', strokes: S };
}

// ---------- story-5: a branching trunk, nine branches, each ending in a padlock ----------
// One trunk rises and opens into nine branches at its crown. Each branch leaves the crown heading a
// little further from upright than the one before and arrives at its lock from below, so the fan
// stays smooth and no two branches cross.
function story5() {
  const S = [];
  const cx = 260,
    crown = 318,
    R = 196;
  S.push(run('M 176 498 C 214 492 306 492 344 498'));
  S.push(sat(`M ${cx} 492 C ${cx - 1} 450 ${cx + 2} 380 ${cx} ${crown + 6}`, 13));
  S.push(sat(`M ${cx - 2} 488 C ${cx - 12} 494 ${cx - 24} 496 ${cx - 36} 497`, 5));
  S.push(sat(`M ${cx + 2} 488 C ${cx + 12} 494 ${cx + 24} 496 ${cx + 36} 497`, 5));
  const locks = Array.from({ length: 9 }, (_, i) => {
    const phi = ((166 - i * 19) * Math.PI) / 180;
    return { x: r1(cx + R * Math.cos(phi)), y: r1(crown - R * Math.sin(phi)), i };
  });
  for (const { x, y, i } of locks) {
    const spread = (i - 4) / 4; // -1 (far left) .. 1 (far right)
    const ex = x,
      ey = r1(y + 16); // the bottom of the lock body
    const c1x = r1(cx + spread * 30),
      c1y = r1(crown - 46 + Math.abs(spread) * 18);
    const c2x = r1(ex - (ex - cx) * 0.08),
      c2y = r1(ey + 34 - Math.abs(spread) * 28);
    S.push(sat(`M ${cx + spread * 4} ${crown + 4} C ${c1x} ${c1y} ${c2x} ${c2y} ${ex} ${ey}`, 3.2));
  }
  for (const { x, y } of locks) {
    const top = r1(y - 14);
    S.push(
      sat(`M ${r1(x - 10)} ${r1(top + 2)} C ${r1(x - 11)} ${r1(top - 26)} ${r1(x + 11)} ${r1(top - 26)} ${r1(x + 10)} ${r1(top + 2)}`, 4),
    );
    S.push(
      fill(
        tf('M -18 0 L 18 0.6 C 19 10 19 20 17.5 29 L -17.5 28.4 C -19 19 -19 10 -18 0 Z', (px, py) => [px + x, py + top]),
        45,
      ),
    );
    S.push({ ...run(`M ${r1(x)} ${r1(top + 10)} L ${r1(x)} ${r1(top + 17)}`), tone: 'pale' }); // the keyhole, in pale thread on the navy body
  }
  return {
    w: 520,
    h: 520,
    label: 'Line drawing: a tree diagram, one thick trunk with nine thin branches, each ending in a closed padlock',
    strokes: S,
  };
}

// ---------- story-6: magnifying glass over one line of an index card ----------
function story6() {
  const S = [];
  const card = rot(260, 240, -4);
  S.push(run(tf('M 46 96 L 476 96 L 476 392 L 46 392 Z', card)));
  S.push(sat(tf('M 60 144 L 462 144', card), 3));
  const lines = [194, 240, 286, 332, 378];
  for (const y of lines) S.push(run(tf(`M 60 ${y} L 462 ${y}`, card)));
  // handwriting dashes on the line under the lens
  for (const [x0, x1] of [
    [176, 214],
    [222, 244],
    [252, 300],
    [308, 330],
  ])
    S.push(sat(tf(`M ${x0} 228 C ${x0 + 8} 222 ${x1 - 8} 224 ${x1} 228`, card), 5));
  // lens rim, glare, handle
  S.push(sat(ell(252, 228, 84, 84, { wob: 1.5, seed: 31 }), 11));
  S.push(run('M 200 188 C 212 170 232 160 252 158'));
  S.push(run('M 312 294 L 336 318 L 324 330 L 300 306'));
  S.push(run('M 330 312 C 366 346 410 388 448 424 C 456 432 446 444 436 438 C 398 404 354 362 318 326'));
  S.push(fill('M 336 318 C 370 350 410 388 444 420 C 448 426 442 432 436 428 C 400 396 360 358 324 330 Z', 45));
  return { w: 520, h: 460, label: 'Line drawing: a magnifying glass held over one ruled line of an index card', strokes: S };
}

// ---------- movie: rolling hill under a crescent moon ----------
function movie() {
  const S = [];
  S.push(fill('M 0 430 L 0 196 C 110 160 220 164 330 198 C 440 232 540 250 652 214 C 762 180 862 160 980 188 L 980 430 Z', 25));
  S.push(run('M 60 232 C 140 212 230 218 310 244'));
  S.push(run('M 470 290 C 540 298 600 290 660 266'));
  S.push(run('M 720 240 C 790 218 860 210 940 222'));
  S.push(run('M 200 330 C 300 318 380 330 450 352'));
  S.push(
    fill(
      'M 826 40 C 796 42 772 66 772 96 C 772 126 798 150 828 150 C 846 150 862 142 872 130 C 842 134 812 116 808 88 C 806 66 814 50 826 40 Z',
      30,
    ),
  );
  const stars = [
    [120, 60],
    [260, 100],
    [420, 46],
    [560, 120],
    [660, 58],
    [930, 70],
    [740, 130],
  ];
  stars.forEach(([x, y], i) => {
    const s = i % 3 === 0 ? 9 : 6;
    S.push(run(`M ${x - s} ${y + 1} L ${x + s} ${y - 1}`));
    S.push(run(`M ${x + 1} ${y - s} L ${x - 1} ${y + s}`));
  });
  return { w: 980, h: 430, label: 'Line drawing: a rolling hill at night under a crescent moon and a few small stars', strokes: S };
}

export const drawings = {
  'story-1': story1(),
  'story-2': story2(),
  'story-3': story3(),
  'story-4': story4(),
  'story-5': story5(),
  'story-6': story6(),
  'story-7': story7(),
  'story-8': story8(),
  movie: movie(),
};
