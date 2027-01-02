// Sewing one drawing: every mask path is revealed in sew order by one gsap timeline, at a constant
// needle speed, while a thread runs from its anchor to the exact point being sewn.
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { anchorFor, DRAW_SPEED, durationFor, sewnLength, swingsIn, toScreen, type Pt } from './math';
import { threads, useStitchStore } from './store';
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

const lengths = new WeakMap<SVGGeometryElement, number>();
const lengthOf = (p: SVGGeometryElement) => {
  let L = lengths.get(p);
  if (L === undefined) {
    L = p.getTotalLength();
    lengths.set(p, L);
  }
  return L;
};

/** Live drawings, one per key: starting a key again stops the earlier drawing and its thread first. */
const active = new Map<string, Controller>();

const touch = () => matchMedia('(pointer: coarse)').matches;

/** Hide every path (dash = length) so the drawing starts unsewn. */
export function unsew(paths: SVGGeometryElement[]) {
  for (const p of paths) {
    // Pushed back by the brush width too: a round cap would otherwise show a dot where each path starts.
    const L = lengthOf(p),
      w = Number(p.getAttribute('stroke-width')) || 0;
    p.style.strokeDasharray = `${L} ${L + 2 * w + 2}`; // the gap outlasts the path, so its far end shows no cap either
    p.style.strokeDashoffset = String(L + w);
  }
}

/** Show every path finished (reduced motion, or a drawing that was already sewn). */
export function finish(paths: SVGGeometryElement[]) {
  for (const p of paths) {
    p.style.strokeDasharray = '';
    p.style.strokeDashoffset = '0';
  }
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
    const y = p.getBBox().y;
    groupTop.set(groups[i], Math.min(groupTop.get(groups[i]) ?? Infinity, y));
  });

  let group = groups[0] ?? 0;
  let box = svg.getBoundingClientRect(),
    boxAt = -1;
  const screen = (pt: Pt) => {
    const frame = gsap.ticker.frame;
    if (frame !== boxAt) {
      box = svg.getBoundingClientRect();
      boxAt = frame;
    }
    return toScreen(pt, box, o.viewW, o.viewH);
  };
  const anchor = (): Pt => {
    if (o.anchor === 'shuttle') {
      const y = screen({ x: 0, y: groupTop.get(group) ?? 0 }).y;
      return { x: group % 2 ? innerWidth : 0, y };
    }
    return anchorFor(useStitchStore.getState().mouse, innerWidth, innerHeight, touch());
  };
  const first = paths[0] ? screen(paths[0].getPointAtLength(0)) : { x: 0, y: 0 };
  const thread = { anchor, needle: first, color: o.color ?? '#3b587b', done: false };
  threads.set(o.key, thread);

  let swings = 0;
  const tl = gsap.timeline({
    paused: o.scrub,
    onComplete: () => {
      away?.disconnect();
      thread.done = true;
      active.delete(o.key);
      o.onDone?.();
    },
  });
  paths.forEach((p, i) => {
    const L = lengthOf(p),
      // one needle tick per mask swing: the art's own swing advance (p) when it gives one, else per segment
      per = Number(p.dataset.p) || L / Math.max(1, swingsIn(p.getAttribute('d') || ''));
    const v = groupSpeed.get(groups[i]) ?? speed;
    tl.to(p, {
      strokeDashoffset: 0,
      duration: durationFor(L, v),
      ease: 'none',
      onStart: () => {
        group = groups[i];
      },
      onUpdate: () => {
        const done = sewnLength(L, Number(gsap.getProperty(p, 'strokeDashoffset')));
        thread.needle = screen(p.getPointAtLength(done));
        const s = Math.floor(done / per);
        if (s !== swings) {
          swings = s;
          tick();
        }
      },
    });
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
      onUpdate: self => {
        thread.done = self.progress <= 0.001 || self.progress >= 0.999;
        if (!thread.done) threads.set(o.key, thread);
      },
    });
  }
  const ctl = {
    stop: () => {
      away?.disconnect();
      tl.kill();
      st?.kill();
      thread.done = true;
      active.delete(o.key);
    },
  };
  active.set(o.key, ctl);
  return ctl;
}
