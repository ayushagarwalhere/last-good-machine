// Sewing one drawing: every mask path is revealed in sew order by one gsap tween of a clock, at a constant
// needle speed, while a thread runs from its anchor to the exact point being sewn.
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import {
  anchorFor,
  DRAW_SPEED,
  durationFor,
  parsePoly,
  pointAt,
  sewnLength,
  swingsIn,
  toScreen,
  upperBound,
  type Poly,
  type Pt,
} from './math';
import { liveThread, useStitchStore } from './store';
import { tick } from './sound';

gsap.registerPlugin(ScrollTrigger);

export type SewOptions = {
  key: string;
  viewW: number;
  viewH: number;
  speed?: number;
  /** 'mouse': the thread hangs from the cursor; 'shuttle': alternate left and right edges per group. */
  anchor?: 'mouse' | 'shuttle';
  /** Per-group duration in ms (the loader's lines); overrides speed for that group. */
  groupMs?: number[];
  color?: string;
  /** Scroll-scrubbed: progress follows the scroll position, so scrolling up unpicks it. */
  scrub?: boolean;
  onDone?: () => void;
};

export type Controller = { stop: () => void };

/** How long a scrubbed drawing's thread stays up after the scroll stops moving it. */
export const SCRUB_REST_MS = 150;

// The art is polylines, measured in JS: the SVG geometry calls (getTotalLength, getBBox, getPointAtLength)
// cost a long main-thread task for the loader's thousand-odd paths, and again on every frame.
type Geo = Poly & { w: number };
const geos = new WeakMap<SVGGeometryElement, Geo>();
const geoOf = (p: SVGGeometryElement) => {
  let geo = geos.get(p);
  if (!geo) {
    geo = { ...parsePoly(p.getAttribute('d') || ''), w: Number(p.getAttribute('stroke-width')) || 0 };
    geos.set(p, geo);
  }
  return geo;
};
const lengthOf = (p: SVGGeometryElement) => geoOf(p).length;
const widthOf = (p: SVGGeometryElement) => geoOf(p).w;

/** Live drawings, one per key: starting a key again stops the earlier drawing and its thread first. */
const active = new Map<string, Controller>();

let coarse: MediaQueryList | null = null;
const touch = () => (coarse ??= matchMedia('(pointer: coarse)')).matches;

const states = new WeakMap<SVGGeometryElement, 'sewn' | 'sewing' | 'unsewn'>();

/**
 * Show a path at one dash offset. Only the path being sewn carries a dash: an unstarted path is hidden
 * and a sewn one drawn solid, the same pixels, because every dash is recomputed on every frame's paint
 * and a thousand of them made each frame of the loader a long task.
 */
function place(p: SVGGeometryElement, offset: number) {
  const L = lengthOf(p),
    w = widthOf(p);
  const state = offset <= 0 ? 'sewn' : offset >= L + w ? 'unsewn' : 'sewing';
  p.style.strokeDashoffset = String(offset);
  if (states.get(p) === state) return;
  states.set(p, state);
  p.style.visibility = state === 'unsewn' ? 'hidden' : '';
  // the gap outlasts the path, so its far end shows no cap either
  p.style.strokeDasharray = state === 'sewn' ? '' : `${L} ${L + 2 * w + 2}`;
}

/** Hide every path so the drawing starts unsewn. */
export function unsew(paths: SVGGeometryElement[]) {
  // Pushed back by the brush width too: a round cap would otherwise show a dot where each path starts.
  for (const p of paths) place(p, lengthOf(p) + widthOf(p));
}

/** Show every path finished (reduced motion, or a drawing that was already sewn). */
export function finish(paths: SVGGeometryElement[]) {
  for (const p of paths) place(p, 0);
}

export function sew(svg: SVGSVGElement, paths: SVGGeometryElement[], o: SewOptions): Controller {
  active.get(o.key)?.stop();
  const groups = paths.map(p => Number(p.dataset.g || 0));
  unsew(paths);
  const speed = o.speed ?? DRAW_SPEED;
  // Per-group speeds: a group's total length over its duration.
  const groupSpeed = new Map<number, number>();
  if (o.groupMs) {
    const total = new Map<number, number>();
    paths.forEach((p, i) => total.set(groups[i], (total.get(groups[i]) || 0) + lengthOf(p)));
    total.forEach((L, g) => groupSpeed.set(g, L / Math.max(0.2, (o.groupMs![g] ?? 1500) / 1000)));
  }
  // The top of each group's line, in artboard units (the shuttle anchor's height).
  const groupTop = new Map<number, number>();
  paths.forEach((p, i) => {
    groupTop.set(groups[i], Math.min(groupTop.get(groups[i]) ?? Infinity, geoOf(p).top));
  });

  let group = groups[0] ?? 0;
  // The layout is read once per tick, first, before this frame's writes to the paths and the thread:
  // a read after a write forces a fresh layout, and that was most of each sewing frame's main-thread time.
  let box = svg.getBoundingClientRect(),
    vw = innerWidth,
    vh = innerHeight;
  const measure = () => {
    box = svg.getBoundingClientRect();
    vw = innerWidth;
    vh = innerHeight;
  };
  gsap.ticker.add(measure, false, true);
  const screen = (pt: Pt) => toScreen(pt, box, o.viewW, o.viewH);
  const anchor = (): Pt => {
    if (o.anchor === 'shuttle') {
      const y = screen({ x: 0, y: groupTop.get(group) ?? 0 }).y;
      return { x: group % 2 ? vw : 0, y };
    }
    return anchorFor(useStitchStore.getState().mouse, vw, vh, touch());
  };
  const first = paths[0] ? screen(pointAt(geoOf(paths[0]), 0)) : { x: 0, y: 0 };
  const thread = { anchor, needle: first, color: o.color ?? '#3b587b', done: Boolean(o.scrub), bare: o.anchor !== 'shuttle' && touch() };
  liveThread(o.key, thread);

  // One clock for the whole drawing, each path sewn in turn at its own speed: a single tween, not one per
  // path, because building a thousand tweens was a long task before the loader's first stitch.
  const starts: number[] = [],
    durations: number[] = [],
    pers: number[] = [];
  let total = 0;
  paths.forEach((p, i) => {
    const L = lengthOf(p);
    const d = durationFor(L, groupSpeed.get(groups[i]) ?? speed);
    starts.push(total);
    durations.push(d);
    // one needle tick per mask swing: the art's own swing advance (p) when it gives one, else per segment
    pers.push(Number(p.dataset.p) || L / Math.max(1, swingsIn(p.getAttribute('d') || '')));
    total += d;
  });
  /** Path i's dash offset at clock time t: from pushed back (unsewn) to 0 (sewn) across its own slot. */
  const offsetAt = (i: number, t: number) => {
    const f = durations[i] > 0 ? Math.min(1, Math.max(0, (t - starts[i]) / durations[i])) : t >= starts[i] ? 1 : 0;
    return (lengthOf(paths[i]) + widthOf(paths[i])) * (1 - f);
  };
  let swings = 0,
    shown = 0; // the path the clock was last in; every path before it is sewn, every one after unsewn
  // A scrubbed drawing has no end of its own: its thread is let go once the scroll has rested this long.
  let rest = 0;
  const moved = (t: number) => {
    clearTimeout(rest);
    thread.done = t <= 0 || t >= total;
    if (thread.done) return;
    liveThread(o.key, thread);
    rest = window.setTimeout(() => (thread.done = true), SCRUB_REST_MS);
  };
  const render = (t: number) => {
    if (!paths.length) return;
    if (o.scrub) moved(t);
    const i = Math.max(0, upperBound(starts, t) - 1);
    // a jump (a nav jump, a scrub back) re-places every path it passed over, in either direction
    for (let k = Math.min(shown, i); k <= Math.max(shown, i); k++) place(paths[k], offsetAt(k, t));
    shown = i;
    group = groups[i];
    const done = sewnLength(lengthOf(paths[i]), offsetAt(i, t));
    thread.needle = screen(pointAt(geoOf(paths[i]), done));
    const s = pers[i] > 0 ? Math.floor(done / pers[i]) : 0;
    if (s !== swings) {
      swings = s;
      tick();
    }
  };
  // gsap writes the clock through this setter on every render, events or not (scrub, refresh, progress)
  let now = 0;
  const clock = {
    get t() {
      return now;
    },
    set t(v: number) {
      now = v;
      render(v);
    },
  };
  const tl = gsap.to(clock, {
    t: total,
    duration: total,
    ease: 'none',
    paused: o.scrub,
    onComplete: () => {
      // a scrubbed drawing can be unpicked again, so it keeps measuring until it is stopped
      if (!o.scrub) gsap.ticker.remove(measure);
      away?.disconnect();
      thread.done = true;
      active.delete(o.key);
      o.onDone?.();
    },
  });

  // A drawing scrolled away mid-sew (a nav jump passes through it) finishes at once: its thread
  // would otherwise run off-screen across the page, and it is sewn when the reader comes back.
  let away: IntersectionObserver | null = null;
  if (!o.scrub) {
    away = new IntersectionObserver(es => {
      if (es.some(e => !e.isIntersecting) && tl.isActive()) tl.progress(1);
    });
    away.observe(svg);
  }

  let st: ScrollTrigger | null = null;
  if (o.scrub) {
    st = ScrollTrigger.create({
      trigger: svg,
      start: 'top 92%',
      // The footer mark sits at the page end, so clamp the end to the last reachable scroll position.
      end: () => {
        const r = svg.getBoundingClientRect();
        return Math.min(r.bottom + window.scrollY - innerHeight * 0.55, ScrollTrigger.maxScroll(window) - 2);
      },
      invalidateOnRefresh: true,
      scrub: 0.4,
      animation: tl,
    });
  }
  const ctl = {
    stop: () => {
      gsap.ticker.remove(measure);
      away?.disconnect();
      tl.kill();
      st?.kill();
      clearTimeout(rest);
      thread.done = true;
      active.delete(o.key);
    },
  };
  active.set(o.key, ctl);
  return ctl;
}
