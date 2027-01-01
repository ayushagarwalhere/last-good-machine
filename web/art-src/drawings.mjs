// Original sketch-embroidery drawings for the night 9 story. Sew order = array order.
// The language is line-led, as a hand-guided machine sketch is: outlines in stem stitch whose
// weight varies stroke to stroke, hair as separate strands, brows as short single
// stitches, and only small fills (pupils, a camera lens, a cursor, a dark neckband).
// Every line is hand-authored through a few points, then passed through a seeded wobble and a
// smooth curve, so no two strokes are geometric or alike.
import { parsePath, resample } from './geometry.mjs';

const r1 = n => Math.round(n * 10) / 10;

// ---------- seeded hand ----------
let seed = 1;
const R = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const jit = a => (R() * 2 - 1) * a;
const start = n => {
  seed = n;
};

/** A smooth curve through the points (Catmull-Rom as cubic Béziers). */
function curve(pts) {
  let d = `M ${r1(pts[0][0])} ${r1(pts[0][1])}`;
  for (let i = 0; i + 1 < pts.length; i++) {
    const p0 = pts[i - 1] ?? pts[i],
      p1 = pts[i],
      p2 = pts[i + 1],
      p3 = pts[i + 2] ?? p2;
    const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6];
    const c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
    d += ` C ${[...c1, ...c2, ...p2].map(r1).join(' ')}`;
  }
  return d;
}

/** One hand-drawn line through the points, stitched at roughly width w. */
function ln(pts, w = 2.2, wob = 0.8) {
  return { d: curve(pts.map(([x, y]) => [x + jit(wob), y + jit(wob)])), kind: 'run', width: +(w * (0.9 + R() * 0.2)).toFixed(2) };
}

/** A drawn outline of a geometric shape: resampled, wobbled and smoothed so it reads as hand-guided. */
function sk(d, w = 2.2, wob = 0.9, step = 12) {
  return parsePath(d, 0.8).map(sub => {
    const pts = resample(sub, step).map(p => [p.x, p.y]);
    return ln(pts, w, wob);
  });
}

/** Short single stitches: [[x0, y0, x1, y1], ...]. */
const ticks = (list, w = 1.7) => ({
  d: list.map(([a, b, c, e]) => `M ${r1(a)} ${r1(b)} L ${r1(c)} ${r1(e)}`).join(' '),
  kind: 'ticks',
  width: w,
});

/** Point at parameter t (0..1, by length) along a polyline of [x, y]. */
function at(poly, t) {
  const L = [0];
  for (let i = 1; i < poly.length; i++) L.push(L[i - 1] + Math.hypot(poly[i][0] - poly[i - 1][0], poly[i][1] - poly[i - 1][1]));
  const s = t * L.at(-1);
  let i = 1;
  while (i < poly.length - 1 && L[i] < s) i++;
  const u = (s - L[i - 1]) / (L[i] - L[i - 1] || 1);
  return [poly[i - 1][0] + (poly[i][0] - poly[i - 1][0]) * u, poly[i - 1][1] + (poly[i][1] - poly[i - 1][1]) * u];
}

/**
 * Hair as strands: n curves running from guide A to guide B's side of the lock, each starting and
 * ending a little differently and waving on its own.
 */
function strands(A, B, n, { w = 1.5, from = [0, 0.1], to = [0.82, 1], wob = 1.6, wave = 2 } = {}) {
  const out = [];
  for (let i = 0; i < n; i++) {
    const u = (i + 0.2 + R() * 0.6) / n;
    const t0 = from[0] + R() * (from[1] - from[0]),
      t1 = to[0] + R() * (to[1] - to[0]);
    const ph = R() * 6.28;
    const pts = [];
    for (let k = 0; k <= 6; k++) {
      const t = t0 + ((t1 - t0) * k) / 6;
      const a = at(A, t),
        b = at(B, t);
      const sway = Math.sin(ph + k * 1.1) * wave;
      pts.push([a[0] + (b[0] - a[0]) * u + sway, a[1] + (b[1] - a[1]) * u]);
    }
    out.push(ln(pts, w * (0.75 + R() * 0.55), wob * 0.5));
  }
  return out;
}

/** Short hairs along a brow curve, leaning up and outward. side: -1 left brow, 1 right brow. */
function brow(pts, side, { n = 13, len = 8, lean = 28 } = {}) {
  const list = [];
  for (let i = 0; i < n; i++) {
    const t = (i + R() * 0.5) / n;
    const [x, y] = at(pts, t);
    const [x2, y2] = at(pts, Math.min(1, t + 0.02));
    let a = Math.atan2(y2 - y, x2 - x) - ((lean + jit(10)) * Math.PI) / 180;
    if (side > 0) a += (2 * lean * Math.PI) / 180 - Math.PI;
    const l = len * (0.6 + R() * 0.6) * (0.6 + 0.4 * Math.sin(Math.PI * t));
    list.push([x - (Math.cos(a) * l) / 2, y - (Math.sin(a) * l) / 2 + 1, x + (Math.cos(a) * l) / 2, y + (Math.sin(a) * l) / 2]);
  }
  return ticks(list, 1.6);
}

// ---------- geometry helpers ----------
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
const mx = ([x, y]) => [560 - x, y]; // mirror about the face centre (x = 280)
const move = (list, f) => list.map(s => ({ ...s, d: tf(s.d, f) }));

function ell(cx, cy, rx, ry, a0 = 0, a1 = Math.PI * 2, n = 10) {
  return Array.from({ length: n + 1 }, (_, k) => {
    const a = a0 + ((a1 - a0) * k) / n;
    return [cx + Math.cos(a) * rx, cy + Math.sin(a) * ry];
  });
}
const closed = pts => `M ${pts.map(p => p.map(r1).join(' ')).join(' L ')} Z`;
function rrect(x, y, w, h, rad) {
  return `M ${x + rad} ${y} L ${x + w - rad} ${y} Q ${x + w} ${y} ${x + w} ${y + rad} L ${x + w} ${y + h - rad} Q ${x + w} ${y + h} ${x + w - rad} ${y + h} L ${x + rad} ${y + h} Q ${x} ${y + h} ${x} ${y + h - rad} L ${x} ${y + rad} Q ${x} ${y} ${x + rad} ${y} Z`;
}
const small = (pts, angle = 35) => ({ d: closed(pts), kind: 'fill', angle });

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
const hideAll = (list, occ) => list.flatMap(s => (s.kind === 'fill' ? [s] : hide(s, occ)));

// ---------- the owner: a woman in her thirties, shoulder-length wavy hair, side parting ----------
// Drawn upright, face centre x = 280. Returns the parts separately so each panel can order them.
function owner(mood) {
  const both = (pts, mk) => [mk(pts), mk(pts.map(mx).map(([x, y]) => [x + jit(1.5), y + jit(1.5)]))];
  const face = [
    // cheek and jaw down to the chin, a small break at the chin as a pen lifts
    ln(
      [
        [209, 246],
        [211, 290],
        [221, 334],
        [240, 366],
        [260, 385],
        [279, 392],
      ],
      2.6,
    ),
    ln(
      [
        [353, 248],
        [350, 292],
        [340, 335],
        [322, 366],
        [302, 385],
        [285, 391],
      ],
      2.6,
    ),
    ln(
      [
        [246, 378],
        [249, 420],
        [244, 424],
      ],
      2.3,
    ),
    ln(
      [
        [316, 378],
        [315, 424],
        [321, 424],
      ],
      2.3,
    ),
    ln(
      [
        [266, 426],
        [274, 430],
        [283, 430],
      ],
      1.3,
    ), // the shadow of the throat
  ];
  const f = [];
  // brows
  const B = {
    sleep: [
      [222, 245],
      [236, 240],
      [250, 240],
      [261, 243],
    ],
    down: [
      [221, 240],
      [234, 235],
      [249, 236],
      [261, 241],
    ],
    morning: [
      [222, 243],
      [235, 236],
      [249, 235],
      [261, 239],
    ],
  }[mood];
  f.push(brow(B, -1), brow(B.map(mx), 1));
  // eyes
  if (mood === 'sleep') {
    for (const E of both(
      [
        [225, 264],
        [233, 270],
        [244, 272],
        [255, 269],
        [261, 264],
      ],
      p => p,
    )) {
      f.push(ln(E, 2.4));
    }
    f.push(
      ...both(
        [
          [228, 256],
          [243, 252],
          [258, 256],
        ],
        p => ln(p, 1.2),
      ),
    );
  } else {
    const down = mood === 'down';
    const upper = down
      ? [
          [225, 266],
          [232, 260],
          [243, 258],
          [254, 259],
          [261, 264],
        ]
      : [
          [225, 265],
          [231, 257],
          [242, 253],
          [253, 255],
          [261, 261],
        ];
    const lower =
      mood === 'morning'
        ? [
            [228, 267],
            [238, 268],
            [250, 268],
            [258, 264],
          ]
        : [
            [228, 269],
            [238, 272],
            [250, 272],
            [258, 267],
          ];
    f.push(...both(upper, p => ln(p, 2.6)));
    f.push(...both(lower, p => ln(p, 1.3)));
    f.push(
      ...both(
        [
          [227, 253],
          [236, 248],
          [249, 247],
          [259, 252],
        ],
        p => ln(p, 1.2),
      ),
    );
    // irises: only what the lids leave showing, with a small dark pupil
    const iy = down ? 266 : 262;
    for (const cx of [243, 317]) {
      f.push(ln(ell(cx + (down ? 1 : 0), iy, 6.5, 6.5, down ? 0.1 : -0.35, down ? 3.0 : 3.5, 8), 1.6, 0.3));
      f.push(small(ell(cx + (down ? 1 : 0), iy + (down ? 1.5 : 0), 3.2, 3.2, 0, 6.28, 10)));
    }
    if (mood === 'morning')
      f.push(
        ...both(
          [
            [231, 278],
            [242, 281],
            [254, 278],
          ],
          p => ln(p, 1.1),
        ),
      );
  }
  // nose: a bridge on the shaded side, the wings and the tip
  f.push(
    ln(
      [
        [271, 258],
        [269, 283],
        [265, 305],
      ],
      1.4,
    ),
  );
  f.push(
    ln(
      [
        [259, 311],
        [256, 318],
        [262, 323],
        [271, 323],
      ],
      1.9,
    ),
  );
  f.push(
    ln(
      [
        [301, 311],
        [304, 318],
        [298, 323],
        [289, 323],
      ],
      1.9,
    ),
  );
  f.push(
    ln(
      [
        [275, 326],
        [280, 327],
        [285, 326],
      ],
      1.5,
    ),
  );
  // mouth
  if (mood === 'sleep') {
    f.push(
      ln(
        [
          [262, 351],
          [272, 353],
          [288, 353],
          [298, 351],
        ],
        2,
      ),
    );
    f.push(
      ln(
        [
          [270, 362],
          [280, 364],
          [290, 362],
        ],
        1.3,
      ),
    );
  } else if (mood === 'down') {
    f.push(
      ln(
        [
          [257, 352],
          [266, 350],
          [274, 350],
          [280, 352],
          [286, 350],
          [294, 350],
          [303, 352],
        ],
        2.2,
      ),
    );
    f.push(
      ln(
        [
          [267, 362],
          [280, 366],
          [293, 362],
        ],
        1.4,
      ),
    );
  } else {
    f.push(
      ln(
        [
          [256, 350],
          [266, 352],
          [280, 353],
          [294, 350],
          [305, 344],
        ],
        2.2,
      ),
    );
    f.push(
      ln(
        [
          [307, 340],
          [310, 346],
        ],
        1.3,
      ),
    );
    f.push(
      ln(
        [
          [268, 362],
          [281, 366],
          [295, 361],
        ],
        1.4,
      ),
    );
  }
  // hair: a short, tidy cut parted at x ~ 254, sewn as a few clean strands per side (crown, then
  // the lengths) with a light fringe, ending about the jaw
  const L = [
    [
      [254, 112],
      [236, 140],
      [220, 184],
      [210, 240],
      [207, 300],
    ],
    [
      [248, 106],
      [200, 116],
      [174, 170],
      [166, 240],
      [172, 312],
    ],
  ];
  const Rt = [
    [
      [260, 112],
      [300, 124],
      [336, 160],
      [352, 220],
      [356, 296],
    ],
    [
      [264, 104],
      [324, 100],
      [378, 140],
      [394, 220],
      [390, 310],
    ],
  ];
  const side = (G, n) => [
    ...strands(G[0], G[1], n - 2, { w: 1.6, from: [0, 0.04], to: [0.4, 0.5], wave: 0.6, wob: 0.8 }),
    ...strands(G[0], G[1], n, { w: 1.7, from: [0.28, 0.36], to: [0.92, 1], wave: 0.9, wob: 0.8 }),
  ];
  const hair = [
    // the outline of the hair over the crown, so the cut has volume rather than a flat top
    ln(
      [
        [168, 250],
        [172, 180],
        [196, 126],
        [236, 104],
        [262, 100],
        [312, 96],
        [362, 118],
        [388, 166],
        [396, 236],
      ],
      2.2,
      0.6,
    ),
    ...side(L, 8),
    ...side(Rt, 9),
    ...strands(
      [
        [256, 118],
        [246, 150],
        [232, 190],
        [222, 226],
      ],
      [
        [250, 112],
        [230, 130],
        [212, 170],
        [205, 216],
      ],
      4,
      { w: 1.5, to: [0.88, 1], wave: 0.5, wob: 0.6 },
    ),
    ...strands(
      [
        [258, 120],
        [282, 158],
        [314, 196],
        [344, 220],
      ],
      [
        [262, 112],
        [302, 128],
        [338, 164],
        [360, 204],
      ],
      6,
      { w: 1.5, to: [0.88, 1], wave: 0.5, wob: 0.6 },
    ),
  ];
  // a face is wider than a line sketch first guesses: broaden the whole head about its centre
  // and sit it lower, on a natural length of neck
  const wide = (x, y) => [280 + (x - 280) * 1.1, y + 42];
  return { face: move(face, wide), features: move(f, wide), hair: move(hair, wide) };
}

// ---------- story-1: the owner goes to sleep ----------
function story1() {
  start(101);
  const H = owner('sleep');
  const f = rot(284, 470, -17, -4, 6);
  const S = [];
  // the pillow, sinking where her head lies, and a crease or two
  S.push(
    ln(
      [
        [6, 78],
        [60, 64],
        [122, 66],
        [158, 100],
      ],
      2.2,
    ),
  );
  S.push(
    ln(
      [
        [8, 96],
        [52, 86],
        [100, 88],
        [128, 118],
      ],
      1.2,
    ),
  );
  S.push(
    ln(
      [
        [6, 456],
        [60, 462],
        [118, 458],
        [152, 446],
      ],
      2.2,
    ),
  );
  S.push(
    ln(
      [
        [30, 150],
        [44, 214],
        [48, 300],
        [40, 392],
      ],
      1.4,
    ),
  );
  S.push(
    ln(
      [
        [82, 196],
        [72, 236],
        [70, 282],
        [76, 320],
      ],
      1.1,
    ),
  );
  S.push(...move(H.face, f));
  // the night at the window: a thin moon and a few stars
  S.push(
    ln(
      [
        [498, 46],
        [484, 52],
        [476, 66],
        [480, 82],
        [494, 90],
        [510, 88],
      ],
      2,
    ),
  );
  S.push(
    ln(
      [
        [498, 46],
        [490, 58],
        [490, 72],
        [497, 82],
        [510, 88],
      ],
      1.4,
    ),
  );
  S.push(
    ticks(
      [
        [432, 40, 440, 40],
        [436, 36, 436, 44],
        [536, 120, 542, 120],
        [539, 117, 539, 123],
        [458, 112, 463, 112],
        [460.5, 109.5, 460.5, 114.5],
      ],
      1.5,
    ),
  );
  S.push(...move(H.features, f));
  S.push(...move(H.hair, f));
  // shoulders under the blanket's edge
  S.push(
    ln(
      [
        [336, 474],
        [392, 476],
        [452, 484],
        [512, 500],
      ],
      2,
    ),
  );
  S.push(
    ln(
      [
        [236, 488],
        [206, 492],
        [176, 496],
        [148, 502],
      ],
      2,
    ),
  );
  // the blanket: a rolled hem, its folds, and a line of quilting
  S.push(
    ln(
      [
        [0, 502],
        [80, 490],
        [162, 510],
        [252, 503],
        [340, 494],
        [440, 510],
        [560, 495],
      ],
      2.8,
    ),
  );
  S.push(
    ln(
      [
        [0, 516],
        [82, 506],
        [164, 526],
        [252, 518],
        [342, 510],
        [440, 526],
        [560, 510],
      ],
      1.6,
    ),
  );
  S.push(
    ln(
      [
        [198, 540],
        [190, 570],
        [186, 600],
        [186, 620],
      ],
      1.6,
    ),
  );
  S.push(
    ln(
      [
        [390, 532],
        [388, 562],
        [396, 594],
        [404, 620],
      ],
      1.6,
    ),
  );
  S.push(
    ln(
      [
        [60, 540],
        [70, 566],
        [74, 596],
      ],
      1.1,
    ),
  );
  S.push(
    ln(
      [
        [470, 534],
        [466, 566],
        [474, 600],
      ],
      1.1,
    ),
  );
  S.push(
    ticks(
      Array.from({ length: 22 }, (_, i) => [8 + i * 25, 578 + Math.sin(i) * 3, 20 + i * 25, 577 + Math.sin(i + 0.5) * 3]),
      1.5,
    ),
  );
  return {
    w: 560,
    h: 620,
    label: 'Sketch: a woman asleep, her head tilted on a pillow, a blanket pulled up, a thin moon at the window',
    strokes: S,
  };
}

// ---------- story-2: the agent works on a Sprite, late at night ----------
function story2() {
  start(202);
  const S = [];
  S.push(
    ln(
      [
        [8, 394],
        [140, 388],
        [300, 392],
        [512, 386],
      ],
      2,
    ),
  );
  S.push(
    ln(
      [
        [30, 410],
        [160, 404],
        [300, 408],
        [480, 402],
      ],
      1.1,
    ),
  );
  // the lid and its screen, at three-quarters
  S.push(...sk('M 128 74 L 358 104 L 352 290 L 122 274 Z', 2.8, 0.7, 16));
  S.push(...sk('M 140 92 L 346 118 L 340 274 L 136 261 Z', 1.5, 0.5, 16));
  // the terminal: prompt, lines of output, the agent's line being typed, a cursor
  const rows = [112, 130, 148, 166, 184, 202, 220, 238];
  const lens = [60, 104, 70, 122, 48, 92, 38, 76];
  rows.forEach((y, i) => {
    const x0 = 152 + (i % 3 === 2 ? 18 : 0);
    const list = [];
    for (let x = x0; x < x0 + lens[i]; x += 7 + R() * 4) {
      const l = 4 + R() * 3;
      list.push([x, y + (x - 140) * 0.125, x + l, y + (x + l - 140) * 0.125]);
      if (R() < 0.18) x += 6; // a space between words
    }
    S.push(ticks(list, 1.9));
  });
  S.push(
    small(
      [
        [232, 247],
        [240, 248],
        [240, 256],
        [232, 255],
      ],
      90,
    ),
  );
  // the deck, keys and trackpad
  S.push(...sk('M 122 276 L 354 292 L 440 354 L 190 344 Z', 2.6, 0.7, 16));
  S.push(
    ln(
      [
        [190, 344],
        [190, 352],
        [440, 362],
        [440, 354],
      ],
      1.8,
    ),
  );
  S.push(
    ln(
      [
        [162, 294],
        [352, 307],
      ],
      1.2,
    ),
  );
  S.push(
    ln(
      [
        [168, 302],
        [362, 314],
      ],
      1.2,
    ),
  );
  S.push(
    ln(
      [
        [174, 310],
        [372, 321],
      ],
      1.2,
    ),
  );
  S.push(...sk('M 252 324 L 312 327 L 326 340 L 262 338 Z', 1.4, 0.4, 10));
  // the glow falling on the desk, a mug, its steam
  S.push(
    ln(
      [
        [146, 376],
        [230, 380],
        [330, 378],
      ],
      1,
    ),
  );
  S.push(ln(ell(468, 300, 30, 8, Math.PI, Math.PI * 3, 12), 2));
  S.push(
    ln(
      [
        [438, 302],
        [439, 334],
        [442, 360],
        [446, 378],
        [468, 384],
        [490, 378],
        [494, 360],
        [497, 332],
        [498, 302],
      ],
      2.4,
    ),
  );
  S.push(
    ln(
      [
        [498, 318],
        [514, 318],
        [518, 336],
        [505, 350],
        [495, 350],
      ],
      2.2,
    ),
  );
  S.push(
    ln(
      [
        [462, 284],
        [455, 270],
        [469, 262],
        [462, 248],
        [467, 232],
      ],
      1.4,
    ),
  );
  S.push(
    ln(
      [
        [478, 286],
        [472, 276],
        [484, 266],
        [478, 256],
      ],
      1.2,
    ),
  );
  return {
    w: 520,
    h: 460,
    label: 'Sketch: an open laptop on a desk at night, lines of a terminal on its screen, a mug steaming beside it',
    strokes: S,
  };
}

// ---------- story-3: two projects, one port ----------
function story3() {
  start(303);
  const S = [];
  // the wall plate, its screw and the one socket
  S.push(...sk(rrect(92, 80, 176, 236, 22), 2.8, 0.8, 14));
  S.push(ln(ell(180, 102, 6, 6, 0, 6.28, 8), 1.6, 0.3));
  S.push(
    ln(
      [
        [176, 104],
        [184, 100],
      ],
      1.4,
    ),
  );
  S.push(ln(ell(180, 204, 62, 62, 0, 6.28, 16), 2.2, 1.2));
  S.push(ln(ell(180, 204, 54, 54, 2.2, 4.4, 8), 1.1, 0.6));
  // a luggage tag on the screw, with a number scratched on it
  S.push(
    ln(
      [
        [184, 98],
        [214, 76],
        [250, 64],
        [292, 66],
      ],
      1.4,
    ),
  );
  S.push(...sk('M 300 52 L 372 52 L 372 94 L 300 94 L 286 73 Z', 2.2, 0.6, 10));
  S.push(ln(ell(302, 73, 4, 4, 0, 6.28, 8), 1.2, 0.2));
  // the port number, scratched on in a hand: 8080
  for (const cx of [316, 346]) S.push(ln(ell(cx, 67, 3.6, 4.6, -1.6, 4.7, 8), 1.6, 0.2), ln(ell(cx, 78.5, 4.6, 6, -1.6, 4.7, 8), 1.6, 0.2));
  for (const cx of [331, 361]) S.push(ln(ell(cx, 73, 4.6, 11, -1.6, 4.7, 10), 1.6, 0.2));
  // plug one, already in: body, grip lines, the cable falling away
  S.push(...sk(rrect(146, 168, 68, 76, 14), 2.6, 0.8, 12));
  S.push(
    ln(
      [
        [160, 184],
        [160, 228],
      ],
      1.2,
    ),
  );
  S.push(
    ln(
      [
        [200, 184],
        [200, 228],
      ],
      1.2,
    ),
  );
  S.push(
    ln(
      [
        [174, 244],
        [176, 300],
        [160, 352],
        [118, 394],
        [70, 428],
        [36, 450],
      ],
      2.6,
    ),
  );
  S.push(
    ln(
      [
        [186, 244],
        [188, 302],
        [172, 356],
        [128, 400],
        [80, 434],
        [44, 458],
      ],
      2.6,
    ),
  );
  // plug two, crowding in from the right, prongs out and pushing
  const p2 = rot(336, 200, -14);
  S.push(...move(sk(rrect(300, 168, 72, 64, 12), 2.6, 0.8, 12), p2));
  S.push(
    ...move(
      [
        ln(
          [
            [314, 180],
            [314, 220],
          ],
          1.2,
        ),
        ln(
          [
            [358, 180],
            [358, 220],
          ],
          1.2,
        ),
      ],
      p2,
    ),
  );
  S.push(
    ...move(
      [
        ln(
          [
            [300, 186],
            [268, 186],
          ],
          2.4,
        ),
        ln(
          [
            [268, 186],
            [268, 194],
          ],
          2.4,
        ),
        ln(
          [
            [300, 214],
            [268, 214],
          ],
          2.4,
        ),
        ln(
          [
            [268, 214],
            [268, 206],
          ],
          2.4,
        ),
      ],
      p2,
    ),
  );
  S.push(
    ln(
      [
        [372, 192],
        [412, 190],
        [440, 222],
        [446, 272],
        [458, 330],
        [480, 372],
        [512, 400],
      ],
      2.6,
    ),
  );
  S.push(
    ln(
      [
        [374, 204],
        [406, 204],
        [428, 232],
        [434, 276],
        [446, 334],
        [468, 378],
        [504, 410],
      ],
      2.6,
    ),
  );
  // it keeps pushing
  S.push(
    ln(
      [
        [392, 150],
        [404, 146],
        [416, 146],
        [426, 150],
      ],
      1.3,
    ),
  );
  S.push(
    ln(
      [
        [398, 132],
        [412, 127],
        [426, 128],
        [438, 134],
      ],
      1.3,
    ),
  );
  S.push(
    ln(
      [
        [286, 250],
        [292, 260],
        [300, 266],
        [310, 268],
      ],
      1.3,
    ),
  );
  return {
    w: 520,
    h: 460,
    label: 'Sketch: a wall socket with a small numbered tag, one plug already in it and a second plug pushing in beside it',
    strokes: S,
  };
}

// ---------- story-4: ten actions, each one saved; the ninth is the one that broke ----------
// Hand-lettered digits on a 8 x 14 box, one stroke list each.
const DIGITS = {
  0: [ell(4, 7, 4, 7, -1.6, 4.7, 10)],
  1: [
    [
      [2, 3],
      [5, 0],
      [5, 14],
    ],
  ],
  2: [
    [
      [0, 3],
      [2, 0],
      [6, 0],
      [8, 3],
      [7, 6],
      [0, 14],
      [8, 14],
    ],
  ],
  3: [
    [
      [0, 1],
      [6, 0],
      [8, 3],
      [4, 6.5],
      [8, 10],
      [6, 14],
      [0, 13],
    ],
  ],
  4: [
    [
      [6, 14],
      [6, 0],
      [0, 9],
      [8, 9],
    ],
  ],
  5: [
    [
      [8, 0],
      [1, 0],
      [0, 6],
      [5, 5.5],
      [8, 9],
      [6, 14],
      [0, 13],
    ],
  ],
  6: [
    [
      [7, 0],
      [2, 4],
      [0, 10],
      [3, 14],
      [7, 13],
      [8, 9],
      [4, 7],
      [0, 9],
    ],
  ],
  7: [
    [
      [0, 0],
      [8, 0],
      [3, 14],
    ],
  ],
  8: [ell(4, 3.5, 3.5, 3.5, 1.6, 7.9, 8), ell(4, 10.3, 4, 3.7, -1.6, 4.7, 8)],
  9: [
    [
      [8, 5],
      [4, 8],
      [0, 5],
      [2, 0],
      [6, 0],
      [8, 5],
      [6, 14],
    ],
  ],
};
const number = (n, x, y) =>
  String(n)
    .split('')
    .flatMap((ch, k, all) =>
      DIGITS[ch].map(pts =>
        ln(
          pts.map(([px, py]) => [x + px + (k - (all.length - 1) / 2) * 11 - 4, y + py]),
          1.6,
          0.2,
        ),
      ),
    );

function story4() {
  start(404);
  const S = [];
  const xs = Array.from({ length: 10 }, (_, i) => 62 + i * 64);
  const sag = x => 104 + 86 * Math.sin((Math.PI * (x - 10)) / 680);
  const split = xs[8];
  // the thread, pinned at both ends, broken at the ninth bead: each side ends in a frayed tuft
  S.push(
    ln(
      [
        [10, 104],
        [4, 120],
        [10, 136],
        [22, 142],
      ],
      1.6,
    ),
  );
  S.push(
    ln(
      [
        [690, 104],
        [696, 120],
        [690, 136],
        [678, 142],
      ],
      1.6,
    ),
  );
  const beads = xs.filter(x => x !== split).map(x => closed(ell(x, sag(x), 22, 21, 0, 6.28, 16)));
  const left = Array.from({ length: 30 }, (_, k) => 10 + ((split - 38 - 10) * k) / 29).map(x => [x, sag(x)]);
  const right = Array.from({ length: 6 }, (_, k) => split + 40 + ((690 - split - 40) * k) / 5).map(x => [x, sag(x)]);
  S.push(...hide(ln(left, 1.6, 0.3), beads));
  S.push(...hide(ln(right, 1.6, 0.3), beads));
  const fray = (x, y, dir) =>
    ticks(
      [-16, -6, 4, 14].map(a => [x, y, x + dir * (13 + R() * 5), y + a * 0.6 + jit(1.5)]),
      1.3,
    );
  S.push(fray(split - 38, sag(split - 38), 1), fray(split + 40, sag(split + 40), -1));
  xs.forEach((x, i) => {
    const y = sag(x);
    if (x === split) {
      // the bead split in two, the halves knocked apart, a chip flying off
      S.push(ln(ell(x - 12, y + 3, 22, 21, 1.75, 4.55, 9), 2.6, 0.8));
      S.push(
        ln(
          [
            [x - 16, y - 18],
            [x - 11, y - 9],
            [x - 17, y - 1],
            [x - 11, y + 8],
            [x - 15, y + 17],
            [x - 11, y + 23],
          ],
          1.8,
          0.3,
        ),
      );
      S.push(ln(ell(x + 14, y - 3, 22, 21, -1.35, 1.45, 9), 2.6, 0.8));
      S.push(
        ln(
          [
            [x + 11, y - 24],
            [x + 16, y - 15],
            [x + 10, y - 7],
            [x + 16, y + 2],
            [x + 11, y + 11],
            [x + 15, y + 18],
          ],
          1.8,
          0.3,
        ),
      );
      S.push(
        ticks(
          [
            [x + 34, y - 30, x + 39, y - 35],
            [x + 30, y + 30, x + 34, y + 36],
            [x - 34, y + 28, x - 38, y + 34],
          ],
          1.6,
        ),
      );
    } else {
      // a bead: a loose outline, a second pass on its shadow side, a glint
      S.push(ln(ell(x, y, 24, 23, -1.6 + jit(0.2), 4.9, 14), 2.6, 1));
      S.push(ln(ell(x, y, 21, 20, 0.2, 1.9, 6), 1.2, 0.4));
      S.push(
        ln(
          [
            [x - 14, y - 7],
            [x - 11, y - 13],
            [x - 5, y - 16],
            [x + 1, y - 16],
          ],
          1.5,
        ),
      );
    }
    // each action's number, stitched under its bead
    S.push(...number(i + 1, x, y + 36));
  });
  return {
    w: 700,
    h: 300,
    label: 'Sketch: ten numbered beads on a thread, one per saved action; the ninth bead is split and the thread frayed there',
    strokes: S,
  };
}

// ---------- story-5: nine sealed labs ----------
function story5() {
  start(505);
  const S = [];
  const cx = 260,
    crown = 318,
    Rr = 196;
  // the trunk as two hand lines with bark between, roots spreading into the ground line
  S.push(
    ln(
      [
        [176, 498],
        [214, 493],
        [306, 493],
        [344, 498],
      ],
      1.6,
    ),
  );
  S.push(
    ln(
      [
        [253, 492],
        [254, 450],
        [252, 390],
        [255, 326],
      ],
      2.6,
    ),
  );
  S.push(
    ln(
      [
        [267, 492],
        [266, 452],
        [268, 392],
        [265, 326],
      ],
      2.6,
    ),
  );
  S.push(
    ticks(
      Array.from({ length: 8 }, (_, i) => [257, 470 - i * 18, 262, 464 - i * 18]),
      1.3,
    ),
  );
  S.push(
    ln(
      [
        [253, 488],
        [240, 494],
        [226, 497],
      ],
      1.8,
    ),
  );
  S.push(
    ln(
      [
        [267, 488],
        [282, 494],
        [296, 497],
      ],
      1.8,
    ),
  );
  const locks = Array.from({ length: 9 }, (_, i) => {
    const phi = ((166 - i * 19) * Math.PI) / 180;
    return [cx + Rr * Math.cos(phi), crown - Rr * Math.sin(phi), i];
  });
  for (const [x, y, i] of locks) {
    const sp = (i - 4) / 4;
    const bx = cx + sp * 30,
      by = crown - 46 + Math.abs(sp) * 18;
    const ex = x - (x - cx) * 0.08,
      ey = y + 16 + 34 - Math.abs(sp) * 28;
    const pts = [];
    for (let k = 0; k <= 6; k++) {
      const t = k / 6,
        u = 1 - t;
      pts.push([
        u ** 3 * (cx + sp * 4) + 3 * u * u * t * bx + 3 * u * t * t * ex + t ** 3 * x,
        u ** 3 * (crown + 4) + 3 * u * u * t * by + 3 * u * t * t * ey + t ** 3 * (y + 16),
      ]);
    }
    S.push(ln(pts, 1.9, 0.6));
  }
  // each lab a padlock: shackle, body, keyhole
  for (const [x, y] of locks) {
    const top = y - 14;
    S.push(
      ln(
        [
          [x - 10, top + 2],
          [x - 11, top - 12],
          [x - 5, top - 20],
          [x + 5, top - 20],
          [x + 11, top - 12],
          [x + 10, top + 2],
        ],
        2.2,
        0.5,
      ),
    );
    S.push(...sk(`M ${x - 18} ${top} L ${x + 18} ${top + 0.6} L ${x + 17.5} ${top + 29} L ${x - 17.5} ${top + 28.4} Z`, 2.4, 0.6, 10));
    S.push(
      ln(
        [
          [x - 14, top + 22],
          [x - 4, top + 23],
        ],
        1.1,
      ),
    );
    S.push(ln(ell(x, top + 11, 3, 3, 0, 6.28, 6), 1.5, 0.2));
    S.push(
      ln(
        [
          [x, top + 14],
          [x, top + 20],
        ],
        1.6,
      ),
    );
  }
  return { w: 520, h: 520, label: 'Sketch: one trunk opening into nine branches, each ending in a closed padlock', strokes: S };
}

// ---------- story-6: the culprit ----------
function story6() {
  start(606);
  const S = [];
  const card = rot(260, 240, -4);
  S.push(...move(sk('M 46 96 L 476 96 L 476 392 L 46 392 Z', 2.2, 0.8, 18), card));
  S.push(
    ...move(
      [
        ln(
          [
            [60, 144],
            [200, 145],
            [330, 143],
            [462, 144],
          ],
          2.2,
        ),
      ],
      card,
    ),
  );
  for (const y of [194, 240, 286, 332, 378])
    S.push(
      ...move(
        [
          ln(
            [
              [60, y],
              [180, y + 0.6],
              [320, y - 0.4],
              [462, y],
            ],
            1.1,
            0.3,
          ),
        ],
        card,
      ),
    );
  // handwriting on the ruled lines; the line under the lens is the crontab entry
  const scrawl = (y, x0, x1, w) => {
    const list = [];
    for (let x = x0; x < x1; x += 6 + R() * 5) {
      const l = 3 + R() * 4;
      list.push([x, y - 2 - R() * 5, x + l, y - 1 - R() * 3]);
      if (R() < 0.15) x += 8;
    }
    return move([ticks(list, w)], card);
  };
  S.push(...scrawl(186, 70, 300, 1.4), ...scrawl(278, 70, 420, 1.4), ...scrawl(324, 70, 240, 1.4));
  S.push(...scrawl(232, 160, 350, 2.2));
  // the lens: rim in two passes, the glare, then the handle with its grain
  S.push(ln(ell(252, 228, 84, 84, -0.3, 6.1, 20), 3, 1.2));
  S.push(ln(ell(252, 228, 76, 76, 0.2, 6.3, 20), 1.6, 0.8));
  S.push(
    ln(
      [
        [198, 190],
        [210, 172],
        [230, 160],
        [252, 157],
      ],
      1.4,
    ),
  );
  S.push(
    ln(
      [
        [208, 204],
        [218, 190],
      ],
      1.2,
    ),
  );
  S.push(
    ln(
      [
        [310, 290],
        [334, 314],
        [322, 328],
        [298, 304],
      ],
      2.2,
      0.4,
    ),
  );
  S.push(
    ln(
      [
        [330, 312],
        [368, 348],
        [410, 388],
        [446, 422],
        [448, 434],
        [436, 438],
        [398, 404],
        [356, 364],
        [318, 326],
      ],
      2.4,
      0.6,
    ),
  );
  S.push(
    ln(
      [
        [346, 340],
        [380, 372],
        [418, 408],
      ],
      1.1,
    ),
  );
  return { w: 520, h: 460, label: 'Sketch: a magnifying glass held over one handwritten line of an index card', strokes: S };
}

// ---------- story-7: only the owner can say yes ----------
function story7() {
  start(707);
  const H = owner('down');
  const S = [];
  // the phone, tilted toward her, its screen a little toward us: an approval waiting for a thumb
  const turn = rot(402, 480, 10),
    ph = (x, y) => turn(392 + (x - 402) * 1.3, 500 + (y - 480) * 1.3); // held up close, at chest height
  const body = tf(rrect(356, 396, 86, 160, 14), ph);
  // palm and thumb (in front of the phone); the fingertips wrap round its far edge, behind it
  const hand = tf(
    'M 362 548 C 372 540 390 534 402 528 L 398 512 C 404 500 412 488 420 484 C 430 480 440 488 444 498 L 446 508 C 458 522 462 548 458 572 C 454 592 448 606 446 620 L 384 620 C 380 600 370 574 362 548 Z',
    ph,
  );
  S.push(...H.face);
  // shoulders and the t-shirt, sewn round the phone and the hand
  S.push(
    ...hideAll(
      [
        ln(
          [
            [242, 470],
            [200, 480],
            [130, 492],
            [92, 514],
            [62, 536],
            [46, 580],
            [40, 620],
          ],
          2.6,
        ),
        ln(
          [
            [335, 470],
            [380, 480],
            [440, 492],
            [476, 514],
            [502, 536],
            [514, 580],
            [520, 620],
          ],
          2.6,
        ),
      ],
      [body, hand],
    ),
  );
  S.push(
    ln(
      [
        [236, 474],
        [256, 500],
        [296, 506],
        [340, 472],
      ],
      2.2,
    ),
  );
  S.push(
    small(
      [
        [238, 476],
        [258, 498],
        [296, 503],
        [338, 474],
        [340, 482],
        [298, 512],
        [256, 508],
        [234, 484],
      ],
      20,
    ),
  ); // the dark neckband
  S.push(
    ...hideAll(
      [
        ln(
          [
            [120, 540],
            [132, 580],
            [136, 620],
          ],
          1.2,
        ),
        ln(
          [
            [470, 560],
            [460, 600],
          ],
          1.2,
        ),
      ],
      [body, hand],
    ),
  );
  // the phone: case, screen, the message card and its yes button
  S.push(...hide(sk(rrect(356, 396, 86, 160, 14), 2.6, 0.6, 12).map(s => ({ ...s, d: tf(s.d, ph) }))[0], [hand]));
  S.push(...hideAll(move(sk(rrect(364, 408, 70, 136, 8), 1.3, 0.4, 12), ph), [hand]));
  S.push(
    ...move(
      [
        ln(
          [
            [374, 424],
            [420, 424],
          ],
          1.6,
        ),
        ln(
          [
            [374, 436],
            [412, 436],
          ],
          1.2,
        ),
        ln(
          [
            [374, 446],
            [418, 446],
          ],
          1.2,
        ),
      ],
      ph,
    ),
  );
  S.push(...move(sk(rrect(374, 458, 48, 20, 8), 1.8, 0.3, 8), ph));
  S.push(
    ...move(
      [
        ln(
          [
            [389, 468],
            [395, 474],
            [407, 462],
          ],
          2,
        ),
      ],
      ph,
    ),
  );
  // her hand: three fingertips curl round the far edge of the phone; the palm cups it from below
  // and the thumb comes across the screen to rest on the yes button, its nail showing
  S.push(
    ...move(
      [
        ln(
          [
            [357, 470],
            [349, 472],
            [346, 480],
            [349, 488],
            [357, 490],
          ],
          2.2,
          0.3,
        ),
        ln(
          [
            [357, 494],
            [348, 496],
            [345, 504],
            [348, 512],
            [357, 514],
          ],
          2.2,
          0.3,
        ),
        ln(
          [
            [357, 518],
            [349, 520],
            [347, 527],
            [350, 534],
            [358, 536],
          ],
          2.2,
          0.3,
        ),
        ln(
          [
            [362, 548],
            [372, 540],
            [390, 534],
            [402, 528],
          ],
          2.3,
        ),
        ln(
          [
            [362, 548],
            [368, 566],
            [376, 588],
            [384, 620],
          ],
          2.5,
        ),
        ln(
          [
            [446, 508],
            [458, 524],
            [462, 548],
            [458, 572],
            [452, 594],
            [446, 620],
          ],
          2.5,
        ),
        // the thumb: back contour, round tip, underside, then its nail
        ln(
          [
            [446, 508],
            [440, 494],
            [430, 483],
            [420, 480],
            [410, 482],
          ],
          2.4,
          0.3,
        ),
        ln(
          [
            [410, 482],
            [404, 487],
            [404, 495],
            [410, 500],
          ],
          2.3,
          0.2,
        ),
        ln(
          [
            [410, 500],
            [418, 504],
            [428, 512],
            [436, 522],
            [440, 532],
          ],
          2.2,
          0.3,
        ),
        ln(
          [
            [412, 485],
            [418, 484],
            [421, 489],
            [417, 494],
            [411, 493],
          ],
          1.3,
          0.1,
        ),
        // a crease at the base of the thumb and one across the palm
        ln(
          [
            [440, 532],
            [432, 548],
            [420, 560],
          ],
          1.3,
        ),
        ln(
          [
            [380, 576],
            [400, 584],
            [420, 584],
          ],
          1.2,
        ),
      ],
      ph,
    ),
  );
  S.push(...H.features);
  S.push(...hideAll(H.hair, [body, hand])); // the phone is in front of her hair
  return {
    w: 560,
    h: 620,
    label: 'Sketch: the same woman awake at night, looking down at a phone in her hand, her thumb over an approve button',
    strokes: S,
  };
}

// ---------- story-8: the crontab, put back — morning coffee ----------
function story8() {
  start(808);
  const H = owner('morning');
  const S = [];
  S.push(...H.face);
  // a soft cardigan over a t-shirt: outline, lapels, a few folds and the ribbed edge
  S.push(
    ln(
      [
        [242, 470],
        [200, 480],
        [130, 492],
        [92, 514],
        [62, 536],
        [46, 580],
        [40, 620],
      ],
      2.6,
    ),
  );
  S.push(
    ln(
      [
        [335, 470],
        [380, 480],
        [440, 492],
        [476, 514],
        [502, 536],
        [514, 580],
        [520, 620],
      ],
      2.6,
    ),
  );
  S.push(
    ln(
      [
        [238, 478],
        [258, 498],
        [296, 502],
        [338, 476],
      ],
      1.8,
    ),
  );
  S.push(
    ln(
      [
        [236, 474],
        [226, 520],
        [214, 570],
        [206, 620],
      ],
      2.2,
    ),
  );
  S.push(
    ln(
      [
        [340, 474],
        [352, 520],
        [364, 570],
        [372, 620],
      ],
      2.2,
    ),
  );
  S.push(
    ticks(
      Array.from({ length: 14 }, (_, i) => [222 - i * 1.2, 500 + i * 9, 230 - i * 1.2, 502 + i * 9]),
      1.3,
    ),
  );
  S.push(
    ticks(
      Array.from({ length: 14 }, (_, i) => [346 + i * 1.3, 500 + i * 9, 354 + i * 1.3, 498 + i * 9]),
      1.3,
    ),
  );
  S.push(
    ln(
      [
        [92, 540],
        [108, 562],
        [122, 592],
        [128, 620],
      ],
      1.3,
    ),
  );
  S.push(
    ln(
      [
        [470, 540],
        [452, 562],
        [438, 592],
        [434, 620],
      ],
      1.3,
    ),
  );
  S.push(
    ln(
      [
        [150, 512],
        [166, 530],
        [176, 556],
      ],
      1.1,
    ),
  );
  S.push(
    ln(
      [
        [420, 512],
        [404, 534],
        [398, 560],
      ],
      1.1,
    ),
  );
  // the mug, held by its handle in her right hand while the left hand cradles its base
  const grip =
    'M 340 546 C 356 536 378 534 392 542 C 404 552 410 572 410 594 C 412 606 414 614 416 620 L 372 620 C 366 604 356 592 340 588 Z';
  const cradle = 'M 226 620 C 224 606 228 596 240 592 C 262 586 300 586 330 592 L 332 612 C 300 614 260 616 250 620 Z';
  const occ = [grip, cradle];
  S.push(...hide(ln(ell(288, 526, 44, 11, 0, 6.28, 14), 2.2, 0.6), occ));
  S.push(
    ...hide(
      ln(
        [
          [244, 527],
          [245, 562],
          [246, 598],
          [262, 606],
          [314, 606],
          [331, 598],
          [332, 562],
          [332, 527],
        ],
        2.4,
      ),
      occ,
    ),
  );
  S.push(small(ell(288, 526.5, 34, 5.5, 0, 6.28, 14), 15));
  S.push(
    ...hide(
      ln(
        [
          [332, 542],
          [350, 540],
          [360, 556],
          [356, 576],
          [332, 582],
        ],
        2.3,
      ),
      occ,
    ),
  );
  S.push(
    ln(
      [
        [278, 510],
        [272, 498],
        [284, 488],
        [279, 476],
      ],
      1.4,
    ),
  );
  S.push(
    ln(
      [
        [300, 510],
        [296, 500],
        [304, 492],
      ],
      1.2,
    ),
  );
  // right hand: the index finger hooked through the handle, the thumb on top of it, the other
  // fingers folded under, each separated by a short crease; knuckles along the back of the hand
  S.push(
    ln(
      [
        [348, 548],
        [344, 540],
        [350, 533],
        [362, 531],
        [376, 534],
      ],
      2.2,
      0.3,
    ),
  ); // thumb
  S.push(
    ln(
      [
        [352, 536],
        [356, 533],
        [359, 537],
      ],
      1.2,
      0.1,
    ),
  ); // its nail
  S.push(
    ln(
      [
        [376, 534],
        [390, 540],
        [402, 552],
        [408, 570],
        [410, 594],
        [414, 620],
      ],
      2.5,
    ),
  ); // back of the hand
  S.push(
    ln(
      [
        [340, 552],
        [346, 556],
        [356, 558],
        [368, 556],
      ],
      2.2,
      0.3,
    ),
  ); // index, through the handle
  S.push(
    ln(
      [
        [344, 566],
        [354, 570],
        [368, 570],
        [382, 566],
      ],
      2.1,
      0.3,
    ),
  ); // middle finger
  S.push(
    ln(
      [
        [346, 580],
        [356, 584],
        [370, 584],
        [384, 580],
      ],
      2.1,
      0.3,
    ),
  ); // ring finger
  S.push(
    ln(
      [
        [348, 580],
        [342, 586],
        [348, 592],
        [362, 594],
        [376, 592],
      ],
      2.1,
      0.3,
    ),
  ); // little finger
  S.push(
    ln(
      [
        [340, 552],
        [336, 559],
        [344, 566],
        [340, 573],
        [346, 580],
      ],
      2.1,
      0.3,
    ),
  ); // the fingertips
  S.push(
    ln(
      [
        [376, 592],
        [372, 604],
        [372, 620],
      ],
      2.3,
    ),
  ); // the wrist
  S.push(
    ticks(
      [
        [388, 552, 392, 548],
        [392, 568, 397, 565],
        [394, 584, 399, 582],
      ],
      1.5,
    ),
  ); // knuckles
  // left hand: the palm under the base, four fingertips showing along the front
  S.push(
    ln(
      [
        [226, 620],
        [224, 606],
        [230, 596],
        [242, 592],
      ],
      2.4,
    ),
  );
  S.push(
    ln(
      [
        [242, 592],
        [262, 590],
        [290, 590],
        [316, 592],
        [332, 596],
      ],
      2.2,
      0.4,
    ),
  );
  S.push(
    ln(
      [
        [332, 596],
        [336, 604],
        [330, 612],
      ],
      2.2,
      0.2,
    ),
  );
  S.push(
    ticks(
      [
        [262, 596, 262, 606],
        [284, 597, 284, 608],
        [306, 597, 306, 607],
      ],
      1.4,
    ),
  ); // between the fingers
  S.push(
    ln(
      [
        [246, 620],
        [250, 612],
        [270, 610],
        [300, 610],
        [330, 612],
      ],
      2.1,
      0.4,
    ),
  );
  S.push(...H.features);
  S.push(...H.hair);
  return {
    w: 560,
    h: 620,
    label: 'Sketch: the same woman in the morning with a small tired smile, holding a mug of coffee in both hands',
    strokes: S,
  };
}

// ---------- movie: rolling hill under a crescent moon (the film section keeps its filled look) ----------
function movie() {
  const S = [];
  const run = d => ({ d, kind: 'run' });
  S.push({
    d: 'M 0 430 L 0 196 C 110 160 220 164 330 198 C 440 232 540 250 652 214 C 762 180 862 160 980 188 L 980 430 Z',
    kind: 'fill',
    angle: 25,
  });
  S.push(run('M 60 232 C 140 212 230 218 310 244'));
  S.push(run('M 470 290 C 540 298 600 290 660 266'));
  S.push(run('M 720 240 C 790 218 860 210 940 222'));
  S.push(run('M 200 330 C 300 318 380 330 450 352'));
  S.push({
    d: 'M 826 40 C 796 42 772 66 772 96 C 772 126 798 150 828 150 C 846 150 862 142 872 130 C 842 134 812 116 808 88 C 806 66 814 50 826 40 Z',
    kind: 'fill',
    angle: 30,
  });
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
