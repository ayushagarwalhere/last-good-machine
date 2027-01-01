'use strict';
// Procedural embroidery for the desk: satin-stitch lettering, running-stitch frames and dividers.
// Everything is drawn in SVG at runtime; no image files. Drawn text always keeps its real text for
// screen readers (an sr-only span); the SVG is aria-hidden decoration.
const Stitch = (() => {
  const NS = 'http://www.w3.org/2000/svg';
  const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  const motion = () => (window.gsap && !reduced() ? window.gsap : null);
  const sv = (tag, attrs = {}, content) => { const n = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); if (content !== undefined) n.textContent = content; return n; };
  // Seeded, so a frame looks the same on every load (never random per load).
  const rng = seed => () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  let uid = 0;
  // A hand-sewn line: quadratic segments with a small seeded sideways wobble.
  function wobble(x1, y1, x2, y2, rand, amp = 0.9) {
    const len = Math.hypot(x2 - x1, y2 - y1), n = Math.max(1, Math.round(len / 60)), nx = -(y2 - y1) / (len || 1), ny = (x2 - x1) / (len || 1);
    let d = `M${x1.toFixed(1)} ${y1.toFixed(1)}`;
    for (let i = 1; i <= n; i++) {
      const t = i / n, tm = (i - 0.5) / n, o = (rand() - 0.5) * 2 * amp;
      d += ` Q${(x1 + (x2 - x1) * tm + nx * o).toFixed(1)} ${(y1 + (y2 - y1) * tm + ny * o).toFixed(1)} ${(x1 + (x2 - x1) * t).toFixed(1)} ${(y1 + (y2 - y1) * t).toFixed(1)}`;
    }
    return d;
  }
  // Reveal a dashed path stitch by stitch: a solid mask path whose dashoffset steps one stitch (9 + 5) at a time.
  function sewTween(tl, maskPath, at, speed = 700) {
    const L = +maskPath.dataset.len, g = motion();
    if (!g) { maskPath.style.strokeDashoffset = '0'; return; }
    tl.to(maskPath, {strokeDashoffset: 0, duration: Math.max(0.15, L / speed), ease: `steps(${Math.max(1, Math.ceil(L / 14))})`}, at);
  }
  function maskedPath(parent, d, cls, drawn) {
    const id = 'sm' + (++uid), mask = sv('mask', {id, maskUnits: 'userSpaceOnUse', x: -20, y: -20, width: 99999, height: 99999});
    const m = sv('path', {d, class: 'mask-line'}); mask.append(m);
    const p = sv('path', {d, class: cls, mask: `url(#${id})`});
    parent.append(mask, p);
    const L = Math.ceil(m.getTotalLength ? m.getTotalLength() : 1000) + 2;
    m.dataset.len = L; m.style.strokeDasharray = `${L} ${L}`; m.style.strokeDashoffset = drawn ? '0' : String(L);
    return {mask: m, path: p, len: L};
  }
  // Running-stitch frame: four separate, slightly irregular sides, like a hand-sewn border.
  const frames = new WeakMap();
  function frame(el, seed = 1, size = null) {
    const old = frames.get(el), drawn = old ? old.drawn : reduced() || !window.gsap;
    const [w, h] = size || [el.offsetWidth, el.offsetHeight];
    if (!w || !h) return old;
    if (old && old.w === w && old.h === h) return old;
    old?.svg.remove();
    const s = sv('svg', {class: 'frame', 'aria-hidden': 'true', width: w + 8, height: h + 8, viewBox: `-4 -4 ${w + 8} ${h + 8}`});
    const r = rng(seed * 7919), p = 3, j = () => (r() - 0.5) * 2.4;
    const corners = [[p + j(), p + j()], [w - p + j(), p + j()], [w - p + j(), h - p + j()], [p + j(), h - p + j()]];
    const sides = corners.map((c, i) => { const n = corners[(i + 1) % 4]; return maskedPath(s, wobble(c[0], c[1], n[0], n[1], r), 'f-side', drawn); });
    el.prepend(s);
    const f = {svg: s, sides, w, h, drawn, el};
    frames.set(el, f);
    if (!old && window.ResizeObserver) new ResizeObserver(() => frame(el, seed)).observe(el);
    return f;
  }
  // Frame many elements: read every size first, then write, so the page is laid out once, not once per card.
  function frameAll(els, seed0 = 1) {
    const sizes = els.map(e => [e.offsetWidth, e.offsetHeight]);
    return els.map((e, i) => frame(e, seed0 + i, sizes[i]));
  }
  // Sew a frame in: its four sides in sequence, a stitch at a time.
  function sewFrame(f, tl, at = 0) {
    f = f && (frames.get(f.el) || f); // a resize may have redrawn the frame since it was handed out
    if (!f || f.drawn) return tl;
    f.drawn = true;
    const g = motion();
    if (!g) { f.sides.forEach(s => { s.mask.style.strokeDashoffset = '0'; }); return tl; }
    tl ||= g.timeline();
    const total = f.sides.reduce((t, s) => t + s.len, 0), dur = Math.min(1.1, 0.35 + total / 2400);
    let t = at;
    f.sides.forEach(s => { const d = dur * s.len / total; tl.to(s.mask, {strokeDashoffset: 0, duration: d, ease: `steps(${Math.max(1, Math.ceil(s.len / 14))})`}, t); t += d; });
    return tl;
  }
  // Show a frame already sewn, with no motion (cards scrolled out of sight sew nothing).
  function drawFrame(f) { f = f && (frames.get(f.el) || f); if (!f) return; f.drawn = true; f.sides.forEach(s => { s.mask.style.strokeDashoffset = '0'; }); }
  function unsew(f) { f = f && (frames.get(f.el) || f); if (!f) return; f.drawn = false; f.sides.forEach(s => { s.mask.style.strokeDashoffset = String(s.len); }); }

  // Embroidered lettering: SVG text filled with a satin pattern (replaced by real satin once satinize runs),
  // a soft thread shadow, a darker edge and loose jump threads between words. lines: one array of words per line.
  function lettering(text, lines, opts = {}) {
    const size = 100, lh = size * 1.02, id = 'em' + (++uid);
    const s = sv('svg', {class: 'emb ' + (opts.cls || ''), 'aria-hidden': 'true', focusable: 'false'});
    const defs = sv('defs'), mask = sv('mask', {id, maskUnits: 'userSpaceOnUse'});
    const wipe = sv('rect', {class: 'emb-wipe', x: 0, y: -40, width: 10, height: 10, fill: 'url(#wipe-grad)'});
    mask.append(wipe); defs.append(mask); s.append(defs);
    const fills = sv('g', {mask: `url(#${id})`}), edges = sv('g', {class: 'emb-edge'}), thread = sv('g', {filter: 'url(#thread)'});
    thread.append(fills, edges); s.append(thread);
    const words = [];
    lines.forEach((line, li) => {
      const y = size * 0.8 + li * lh;
      const t = sv('text', {x: 0, y, class: 'emb-text'});
      line.forEach((w, wi) => { t.append(sv('tspan', {}, (wi ? ' ' : '') + w)); });
      fills.append(t);
      words.push({t, li, y, words: line});
    });
    return {svg: s, mask, wipe, fills, edges, words, size, lh, text};
  }
  // Measure once the font is in, then set the viewBox, satin per word, edges and jump threads.
  function layout(L) {
    const s = L.svg, r = rng(L.text.length * 131);
    let W = 0, H = 0, jumps = [];
    L.words.forEach((line, li) => {
      const spans = [...line.t.children];
      spans.forEach((sp, i) => sp.setAttribute('fill', `url(#satin-${(i + li) % 2 ? 'b' : 'a'})`));
      const bb = line.t.getBBox(); W = Math.max(W, bb.x + bb.width); H = Math.max(H, bb.y + bb.height);
      L.edges.append(line.t.cloneNode(true));
      // jump threads: from the end of one word to the start of the next, sagging a little
      for (let i = 0; i + 1 < spans.length && jumps.length < 3; i++) {
        let a, b; try { a = spans[i].getExtentOfChar(spans[i].getNumberOfChars() - 1); b = spans[i + 1].getExtentOfChar(1); } catch { continue; }
        const x1 = a.x + a.width * 0.7, x2 = b.x + b.width * 0.4, y1 = a.y + a.height * (0.35 + r() * 0.3), y2 = b.y + b.height * (0.3 + r() * 0.3);
        jumps.push(`M${x1.toFixed(1)} ${y1.toFixed(1)} Q${((x1 + x2) / 2).toFixed(1)} ${(Math.max(y1, y2) + 8 + r() * 10).toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}`);
      }
    });
    if (!jumps.length && L.words[0]) { // one word: a thread from the last letter trailing off
      const bb = L.words[0].t.getBBox();
      jumps.push(`M${(bb.x + bb.width - 8).toFixed(1)} ${(bb.y + bb.height * 0.55).toFixed(1)} Q${(bb.x + bb.width + 10).toFixed(1)} ${(bb.y + bb.height * 0.9).toFixed(1)} ${(bb.x + bb.width + 24).toFixed(1)} ${(bb.y + bb.height * 0.7).toFixed(1)}`);
      W += 28;
    }
    L.jumps = jumps.map(d => { const p = sv('path', {d, class: 'jump'}); s.append(p); return p; });
    const vb = `-4 -4 ${Math.ceil(W + 10)} ${Math.ceil(H + 14)}`;
    s.setAttribute('viewBox', vb);
    L.wipe.setAttribute('width', Math.ceil(W + 60)); L.wipe.setAttribute('height', Math.ceil(H + 80)); L.wipe.setAttribute('x', -30);
    L.W = W;
  }
  const ready = () => (document.fonts?.ready || Promise.resolve()).catch(() => {});

  // ---- satin stitch: real strands, not a pattern ----
  // satin-worker.js lays the strands (distance field + stroke direction) and paints them as thread on an
  // OffscreenCanvas: a dark groove, the body shaded by its angle to the light, a thin sheen, a rolled rim.
  // Only the letters' coverage mask is drawn here. The picture replaces the pattern fill, which stays as the
  // fallback when a browser has no worker or no OffscreenCanvas.
  let worker, jobId = 0;
  const jobs = new Map();
  function satinWorker() {
    if (worker !== undefined) return worker;
    try {
      worker = new Worker('satin-worker.js');
      worker.onmessage = e => { const j = jobs.get(e.data.id); jobs.delete(e.data.id); if (j) (e.data.error ? j.reject(new Error(e.data.error)) : j.resolve(e.data.href)); };
      worker.onerror = () => { worker = null; jobs.forEach(j => j.reject(new Error('The satin worker failed'))); jobs.clear(); };
    } catch { worker = null; }
    return worker;
  }
  const paintFor = job => new Promise((resolve, reject) => {
    const wk = satinWorker(); if (!wk) { reject(new Error('No worker')); return; }
    const id = ++jobId; jobs.set(id, {resolve, reject}); wk.postMessage({id, ...job}, [job.alpha.buffer]);
  });
  async function satinLine(L, line, K) {
    const bb = line.t.getBBox(), pad = 14, ox = bb.x - pad, oy = bb.y - pad;
    const W = Math.ceil((bb.width + 2 * pad) * K), H = Math.ceil((bb.height + 2 * pad) * K);
    if (!W || !H) return null;
    const mask = document.createElement('canvas'); mask.width = W; mask.height = H;
    const m = mask.getContext('2d', {willReadFrequently: true}); m.font = `700 ${L.size * K}px ${getComputedStyle(line.t).fontFamily}`; m.fillStyle = '#000';
    m.fillText(line.t.textContent, -ox * K, (line.y - oy) * K);
    const rgba = m.getImageData(0, 0, W, H).data, alpha = new Uint8Array(W * H);
    for (let i = 0; i < alpha.length; i++) alpha[i] = rgba[i * 4 + 3];
    // the field needs about 90 px letters, whatever the output size
    const fd = Math.max(1, Math.round(L.size * K / 90));
    const href = await paintFor({alpha, W, H, fd, em: L.size * K / fd, step: L.size * K * 0.03, K});
    return sv('image', {href, x: ox.toFixed(2), y: oy.toFixed(2), width: (W / K).toFixed(2), height: (H / K).toFixed(2), preserveAspectRatio: 'none', class: 'emb-satin'});
  }
  const lettered = [];
  // Sew real satin into a drawn heading once it is on screen at its real size; the pattern fill stays until then.
  async function satinize(L) {
    if (L.satin || !L.W) return;
    const box = L.svg.getBoundingClientRect(), vb = L.svg.viewBox.baseVal;
    if (!box.height || !vb?.height) return; // hidden variant: done when it shows
    L.satin = true;
    const K = Math.min(2.5, Math.max(1, box.height / vb.height * (window.devicePixelRatio || 1)));
    try {
      const images = await Promise.all(L.words.map(line => satinLine(L, line, K)));
      images.forEach(img => img && L.fills.append(img));
      L.svg.classList.add('satin');
    } catch { L.satin = false; } // no worker or no canvas: the pattern fill is the embroidery
  }
  matchMedia('(max-width: 767px)').addEventListener?.('change', () => lettered.forEach(L => satinize(L)));
  // Replace a heading's text with embroidery. data-lines="Last Good|Machine" adds a mobile variant.
  async function embroider(el) {
    if (el.dataset.embroidered) return el._emb;
    el.dataset.embroidered = '1';
    const text = el.textContent.trim().replace(/\s+/g, ' ');
    const sr = document.createElement('span'); sr.className = 'sr-only'; sr.textContent = text;
    const desk = lettering(text, [text.split(' ')], {cls: 'emb-d'});
    const mob = el.dataset.lines ? lettering(text, el.dataset.lines.split('|').map(l => l.trim().split(' ')), {cls: 'emb-m'}) : null;
    el.replaceChildren(sr, desk.svg, ...(mob ? [mob.svg] : []));
    el.classList.add('embroidered', ...(mob ? ['has-mobile'] : []));
    await ready();
    [desk, mob].filter(Boolean).forEach(L => { layout(L); lettered.push(L); satinize(L); });
    el._emb = {desk, mob, drawn: false};
    if (!motion()) finish(el._emb);
    return el._emb;
  }
  function finish(E) { [E.desk, E.mob].filter(Boolean).forEach(L => { window.gsap?.set(L.wipe, {x: 0}); L.edges.querySelectorAll('text').forEach(t => { t.style.strokeDashoffset = '0'; }); L.jumps.forEach(j => { j.style.opacity = ''; }); L.svg.classList.add('sewn'); }); E.drawn = true; }
  // Sew the lettering: outline draws, satin wipes along the stitch direction, jump threads pull taut.
  function sewLettering(E, tl, at = 0, scale = 1) {
    const g = motion();
    if (!E || E.drawn) return tl;
    if (!g) { finish(E); return tl; }
    E.drawn = true; tl ||= g.timeline();
    [E.desk, E.mob].filter(Boolean).forEach(L => {
      const edges = L.edges.querySelectorAll('text');
      // a needle runs along the baseline while the outline is sewn
      const needle = sv('path', {d: 'M0 -3 L34 0 L0 3 Z M3 0 h-7', class: 'emb-needle'}); L.svg.append(needle);
      tl.fromTo(needle, {x: -10, y: L.size * 0.86, opacity: 1}, {x: L.W, duration: 0.7 * scale, ease: 'power1.inOut'}, at).to(needle, {opacity: 0, duration: 0.2}, at + 0.7 * scale);
      tl.fromTo(edges, {strokeDashoffset: 1200}, {strokeDashoffset: 0, duration: 0.7 * scale, ease: 'power1.inOut'}, at);
      tl.fromTo(L.wipe, {x: -(L.W + 60)}, {x: 0, duration: 0.75 * scale, ease: 'circ.out'}, at + 0.35 * scale);
      tl.fromTo(L.jumps, {scaleY: 2.6, opacity: 0}, {scaleY: 1, opacity: 1, duration: 0.5 * scale, ease: 'back.out(3)', transformOrigin: '50% 0%'}, at + 0.85 * scale);
      tl.add(() => L.svg.classList.add('sewn'), at + 1.3 * scale);
    });
    return tl;
  }
  // Prepare lettering hidden (so its first paint is the start of the sew, not the finished word).
  function hold(E) { const g = motion(); if (!E || !g || E.drawn) return; [E.desk, E.mob].filter(Boolean).forEach(L => { g.set(L.wipe, {x: -(L.W + 60)}); L.edges.querySelectorAll('text').forEach(t => { t.style.strokeDashoffset = '1200'; }); L.jumps.forEach(j => { j.style.opacity = '0'; }); }); }

  // A divider sewn across the page as you scroll past it (scrubbed).
  function divider(el, seed) {
    const w = el.offsetWidth || 800, r = rng(seed * 104729);
    const s = sv('svg', {class: 'divider-svg', 'aria-hidden': 'true', viewBox: `0 0 ${w} 16`, width: w, height: 16, preserveAspectRatio: 'none'});
    const line = maskedPath(s, wobble(4, 8, w - 4, 8, r, 2.2), 'd-line', reduced() || !window.gsap);
    el.replaceChildren(s);
    const g = motion();
    if (g && window.ScrollTrigger) g.to(line.mask, {strokeDashoffset: 0, ease: `steps(${Math.ceil(line.len / 14)})`, scrollTrigger: {trigger: el, start: 'top 95%', end: 'top 45%', scrub: 0.4}});
    return line;
  }
  return {sv, rng, wobble, frame, frameAll, sewFrame, drawFrame, unsew, embroider, sewLettering, hold, divider, maskedPath, sewTween, motion, reduced};
})();
