// The opening: LGM's statement stitches in line by line on bare linen, the thread swinging from the
// left edge to the right edge and back like a shuttle; then the wordmark, a pause, and the wipe.
import { useEffect, useRef, useState } from 'react';
import { gsap } from 'gsap';
import { STATEMENT } from '../content';
import { Stitch } from '../stitch/Stitch';
import { useStitchStore } from '../stitch/store';
import { prefersReducedMotion } from '../stitch/useReducedMotion';

// Seven statement lines and the closing wordmark, sewn quickly (the wordmark gets the longest): under 2 s in all.
const LINE_MS = [180, 220, 220, 220, 180, 220, 220, 340];
/** The hard cap: whatever the drawing is doing, the opening starts to leave this long after the page started loading. */
const CAP_MS = 2500;
/** When the stylesheet's own backstop starts to hide the opening (page.css: .loader's animation delay). */
const BACKSTOP_MS = 2600;
/** The wipe; the page under it is usable from its first frame. */
const WIPE_S = 0.5;
const SEEN = 'lgm-loader-seen';

export function Loader() {
  const finishIntro = useStitchStore(s => s.finishIntro);
  const open = useStitchStore(s => s.open);
  const ref = useRef<HTMLDivElement>(null);
  const [show, setShow] = useState(true);
  const left = useRef(false);
  const firstLine = useRef<ReturnType<typeof setTimeout>>(undefined);
  const leave = (wait: number) => {
    if (left.current) return;
    left.current = true;
    const el = ref.current;
    sessionStorage.setItem(SEEN, '1');
    // The page scrolls and takes clicks from the moment the wipe starts, not when it ends.
    const free = () => {
      el?.classList.add('leaving');
      document.documentElement.classList.remove('loading');
      finishIntro();
    };
    if (!el) {
      finishIntro();
      setShow(false);
      return;
    }
    gsap.to(el, {
      clipPath: 'inset(0 0 100% 0)',
      duration: WIPE_S,
      ease: 'power3.inOut',
      delay: wait,
      onStart: free,
      onComplete: () => setShow(false),
    });
    if (!wait) free();
  };
  const leaveNow = useRef(leave);
  useEffect(() => {
    leaveNow.current = leave;
  });
  useEffect(() => {
    // Reduced motion: no loader at all. A second visit in the same tab skips it too.
    // The prerendered page always carries the loader (the server cannot know); the client drops it here.
    if (prefersReducedMotion() || sessionStorage.getItem(SEEN)) {
      finishIntro();
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setShow(false);
      return;
    }
    // In time, the script takes the opening over from the stylesheet's backstop (page.css, 2.6 s); too late,
    // the backstop has already hidden it, and it leaves at once below.
    if (performance.now() < BACKSTOP_MS) ref.current?.classList.add('live');
    document.documentElement.classList.add('loading');
    // The first scroll gesture skips the opening, and a stalled stitch can never trap the page.
    const skip = () => leaveNow.current(0);
    const keys = new Set([' ', 'ArrowDown', 'ArrowUp', 'PageDown', 'PageUp', 'End', 'Home']);
    const onKey = (e: KeyboardEvent) => keys.has(e.key) && skip();
    const opts = { passive: true } as const;
    addEventListener('wheel', skip, opts);
    addEventListener('touchmove', skip, opts);
    addEventListener('pointerdown', skip, opts);
    addEventListener('keydown', onKey);
    // A slow drawing (its art still loading, a busy machine) is cut short: nobody waits on the opening.
    const cap = setTimeout(skip, Math.max(0, CAP_MS - performance.now()));
    return () => {
      clearTimeout(cap);
      clearTimeout(firstLine.current);
      removeEventListener('wheel', skip);
      removeEventListener('touchmove', skip);
      removeEventListener('pointerdown', skip);
      removeEventListener('keydown', onKey);
      document.documentElement.classList.remove('loading');
    };
  }, [finishIntro]);
  useEffect(() => {
    if (!show) document.documentElement.classList.remove('loading');
  }, [show]);
  if (!show) return null;
  return (
    <div className="loader" ref={ref} role="dialog" aria-label="Last Good Machine: what it does" aria-modal="false">
      <p className="sr-only">{STATEMENT.join(' ')} Last Good Machine.</p>
      <div className="loader-art">
        <Stitch
          art={{ pc: 'loader-pc', sp: 'loader-sp' }}
          play="now"
          anchor="shuttle"
          groupMs={LINE_MS}
          decorative
          onShown={() => (firstLine.current = setTimeout(open, LINE_MS[0]))}
          onDone={() => leave(0.15)}
        />
      </div>
      <button type="button" className="loader-skip" onClick={() => leave(0)} aria-label="Skip the opening">
        <span aria-hidden="true">→</span>
      </button>
    </div>
  );
}
