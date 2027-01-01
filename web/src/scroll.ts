// Smooth scrolling that can never trap the page. Lenis runs on gsap's ticker; if it cannot start, or it
// takes a wheel while no frame has ticked, it is destroyed and the browser's own scrolling takes over.
import Lenis from 'lenis';
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';

type Target = number | HTMLElement;
type To = { offset?: number; immediate?: boolean; duration?: number; easing?: (t: number) => number };

/** What the desk calls: the same three methods whether Lenis is alive or not. */
export type Scroller = { scrollTo: (target: Target, o?: To) => void; stop: () => void; start: () => void; smooth: () => boolean };

/** How long a taken wheel may wait for a frame before native scrolling takes over. */
export const STALL_MS = 700;

export function startScroll(reduced: boolean): Scroller {
  let lenis: Lenis | null = null;
  let ticks = 0;
  const raf = (t: number) => {
    ticks++;
    lenis?.raf(t * 1000);
  };
  const giveUp = () => {
    if (!lenis) return;
    gsap.ticker.remove(raf);
    removeEventListener('wheel', watch);
    lenis.destroy();
    lenis = null;
  };
  // A wheel Lenis has taken must be followed by frames; none at all means its loop is starved or dead.
  const watch = () => {
    const seen = ticks;
    setTimeout(() => ticks === seen && giveUp(), STALL_MS);
  };
  if (!reduced) {
    try {
      lenis = new Lenis({ lerp: 0.1, autoRaf: false });
      lenis.on('scroll', ScrollTrigger.update);
      gsap.ticker.add(raf);
      gsap.ticker.lagSmoothing(0);
      addEventListener('wheel', watch, { passive: true });
    } catch {
      lenis = null;
    }
  }
  const top = (t: Target, offset = 0) => (typeof t === 'number' ? t : t.getBoundingClientRect().top + scrollY) + offset;
  return {
    scrollTo: (t, o = {}) => {
      if (lenis) {
        lenis.resize(); // its page height is cached: a section that just grew would clamp the target short
        lenis.scrollTo(t, o);
      } else scrollTo({ top: top(t, o.offset), behavior: o.immediate || reduced ? 'auto' : 'smooth' });
    },
    stop: () => lenis?.stop(),
    start: () => lenis?.start(),
    smooth: () => lenis !== null,
  };
}
