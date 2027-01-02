// One fixed overlay holding the live thread for every drawing that is sewing: a Verlet rope from the
// anchor to the needle, its soft shadow on the cloth, and a silver needle that bobs at stitch frequency.
import { useEffect, useRef } from 'react';
import { makeRope, ropePath, stepRope, type Rope } from './rope';
import { onThread, threads } from './store';

const NS = 'http://www.w3.org/2000/svg';

type Live = { rope: Rope; shadow: SVGPathElement; line: SVGPathElement; needle: SVGGElement; doneAt: number };

/** A let-go thread fades out over this long, then it is removed (well inside the 400 ms the page allows). */
const LET_GO_MS = 200;

export function ThreadOverlay() {
  const ref = useRef<SVGSVGElement>(null);
  useEffect(() => {
    const svg = ref.current!;
    const live = new Map<string, Live>();
    let raf = 0;
    const make = (key: string, color: string): Live => {
      const t = threads.get(key)!;
      const shadow = document.createElementNS(NS, 'path'),
        line = document.createElementNS(NS, 'path');
      shadow.setAttribute('class', 'thread-shadow');
      line.setAttribute('class', 'thread-line');
      line.dataset.key = key;
      line.style.stroke = color;
      const needle = (document.getElementById('needle-sprite') as unknown as SVGGElement).cloneNode(true) as SVGGElement;
      needle.removeAttribute('id');
      needle.setAttribute('class', 'needle');
      // a bare thread is the needle alone: no rope crossing the text
      if (t.bare) svg.append(needle);
      else svg.append(shadow, line, needle);
      svg.style.willChange = 'contents';
      return { rope: makeRope(t.anchor(), t.needle), shadow, line, needle, doneAt: 0 };
    };
    // The loop runs only while a thread is up: an idle overlay asks for no frames at all.
    const frame = (now: number) => {
      raf = 0;
      for (const [key, t] of threads) {
        let l = live.get(key);
        if (!l) {
          l = make(key, t.color);
          live.set(key, l);
        }
        let fade = 1;
        if (t.done) {
          // the thread is let go: it fades by the clock (not per frame, so a slow frame rate cannot hold it up), then it is removed
          l.doneAt ||= now;
          fade = 1 - (now - l.doneAt) / LET_GO_MS;
          if (fade <= 0) {
            l.shadow.remove();
            l.line.remove();
            l.needle.remove();
            live.delete(key);
            threads.delete(key);
            continue;
          }
        } else l.doneAt = 0;
        if (!t.bare) {
          stepRope(l.rope, t.anchor(), t.needle);
          const d = ropePath(l.rope.pts);
          l.line.setAttribute('d', d);
          l.shadow.setAttribute('d', d);
        }
        l.line.style.opacity = l.shadow.style.opacity = l.needle.style.opacity = String(fade);
        // the needle dips through the cloth and back about 14 times a second
        const bob = Math.sin(now / 11) * 2.2;
        l.needle.setAttribute('transform', `translate(${t.needle.x.toFixed(1)} ${(t.needle.y + bob).toFixed(1)})`);
      }
      if (threads.size) raf = requestAnimationFrame(frame);
      else svg.style.willChange = '';
    };
    const wake = () => {
      raf ||= requestAnimationFrame(frame);
    };
    const off = onThread(wake);
    wake();
    return () => {
      off();
      cancelAnimationFrame(raf);
    };
  }, []);
  return (
    <svg ref={ref} className="thread-overlay" aria-hidden="true" focusable="false">
      <defs>
        <radialGradient id="dimple">
          <stop offset="0" stopColor="#fff" stopOpacity=".55" />
          <stop offset=".45" stopColor="#fff" stopOpacity=".1" />
          <stop offset=".7" stopColor="#0b1522" stopOpacity=".18" />
          <stop offset="1" stopColor="#0b1522" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="steel" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="#f4f6f8" />
          <stop offset=".5" stopColor="#a9b1bb" />
          <stop offset="1" stopColor="#5f6872" />
        </linearGradient>
      </defs>
      {/* the needle sprite, cloned for each live thread: eye at the top, point where it pierces the cloth */}
      <g id="needle-sprite" className="needle-src">
        <circle r="5" fill="url(#dimple)" />
        <path d="M-1.3 -30 Q0 -32 1.3 -30 L1 -2 L0 1.5 L-1 -2 Z" fill="url(#steel)" stroke="#4d5560" strokeWidth=".4" />
        <path d="M-.4 -28 L.4 -28 L.35 -23 L-.35 -23 Z" fill="#2a3038" />
      </g>
    </svg>
  );
}
