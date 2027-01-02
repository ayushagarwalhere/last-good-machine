// The opening: LGM's statement stitches in line by line on bare linen, the thread swinging from the
// left edge to the right edge and back like a shuttle; then the wordmark, a pause, and the wipe.
import { useEffect, useRef, useState } from 'react';
import { gsap } from 'gsap';
import { STATEMENT } from '../content';
import { Stitch } from '../stitch/Stitch';
import { useStitchStore } from '../stitch/store';
import { prefersReducedMotion } from '../stitch/useReducedMotion';

// Seven statement lines and the closing wordmark, 1–2 s each (the wordmark gets the longest).
const LINE_MS = [1000, 1500, 1500, 1500, 1000, 1500, 1500, 2000];
const SEEN = 'lgm-loader-seen';

export function Loader() {
  const finishIntro = useStitchStore(s => s.finishIntro);
  const ref = useRef<HTMLDivElement>(null);
  const [show, setShow] = useState(true);
  const left = useRef(false);
  const leave = (wait: number) => {
    if (left.current) return;
    left.current = true;
    const el = ref.current;
    sessionStorage.setItem(SEEN, '1');
    // The page scrolls from the moment the wipe starts, not when it ends.
    const free = () => {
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
      duration: 0.9,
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
    const safety = setTimeout(skip, LINE_MS.reduce((a, b) => a + b, 0) + 2000);
    return () => {
      clearTimeout(safety);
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
          onDone={() => leave(1)}
        />
      </div>
      <button type="button" className="loader-skip" onClick={() => leave(0)} aria-label="Skip the opening">
        <span aria-hidden="true">→</span>
      </button>
    </div>
  );
}
