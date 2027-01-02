// <Stitch>: one embroidered picture (a build-time photo-real embroidery image) revealed through a mask
// made of its own needle path, so it sews itself stitch by stitch.
import { startTransition, useEffect, useId, useRef, useState, useSyncExternalStore } from 'react';
import index from '../art/index.json';
import { finish, sew, unsew, type Controller } from './engine';
import { layoutFor } from './math';
import { useStitchStore } from './store';
import { useReducedMotion } from './useReducedMotion';

type ArtPath = { d: string; w: number; g: number; p?: number };
type Art = { w: number; h: number; src: string; label: string; groups: number; paths: ArtPath[] };
type IndexEntry = { w: number; h: number; label: string };
const ART = index as Record<string, IndexEntry>;

const cache = new Map<string, Promise<Art>>();
export function loadArt(id: string): Promise<Art> {
  let p = cache.get(id);
  if (!p) {
    p = fetch(`art/${id}.json`).then(r => {
      if (!r.ok) throw new Error(`art ${id}: HTTP ${r.status}`);
      return r.json() as Promise<Art>;
    });
    cache.set(id, p);
  }
  return p;
}

const wide = () => (typeof innerWidth === 'number' ? layoutFor(innerWidth) : 'pc');
const subscribeWidth = (fn: () => void) => {
  const m = matchMedia('(max-width: 767px)');
  m.addEventListener('change', fn);
  return () => m.removeEventListener('change', fn);
};
/** 'pc' or 'sp', re-evaluated when the 768 px breakpoint is crossed (the phone art is a different layout). */
export const useLayout = () => useSyncExternalStore(subscribeWidth, wide, () => 'pc' as const);

export type StitchProps = {
  art: string | { pc: string; sp: string };
  /** scroll: sew when it scrolls 80 % up the screen (once); intro: sew when the loader is done;
   *  now: sew on mount; scrub: progress follows the scroll; static: always finished. */
  play?: 'scroll' | 'intro' | 'now' | 'scrub' | 'static';
  speed?: number;
  anchor?: 'mouse' | 'shuttle';
  groupMs?: number[];
  threadColor?: string;
  className?: string;
  /** The words the art shows, if they differ from the art's own label. */
  label?: string;
  decorative?: boolean;
  /** Called once the drawing's image has loaded and been painted. */
  onShown?: () => void;
  onDone?: () => void;
};

export function Stitch({
  art,
  play = 'scroll',
  speed,
  anchor,
  groupMs,
  threadColor,
  className,
  label,
  decorative,
  onShown,
  onDone,
}: StitchProps) {
  const layout = useLayout();
  const id = typeof art === 'string' ? art : art[layout];
  // While hydrating, a phone still renders the prerendered desktop art and swaps on the next render:
  // fetching before then would load both drawings.
  const settled = typeof art === 'string' || art[wide()] === id;
  const meta = ART[id];
  if (!meta) throw new Error(`unknown art ${id}: run npm run art`);
  const reduced = useReducedMotion();
  // Only the drawings that wait on the opening follow it: every other drawing (and its thousand-odd mask
  // paths) is left alone when the opening ends, instead of re-rendering and restarting its trigger.
  const introDone = useStitchStore(s => play === 'intro' && s.introDone);
  // the drawings the opening covers load once it is under way, so they never hold its own drawing back
  const opened = useStitchStore(s => play === 'intro' && s.opened);
  const maskId = 'm' + useId().replace(/[^a-zA-Z0-9]/g, '');
  const svgRef = useRef<SVGSVGElement>(null);
  const [data, setData] = useState<Art | null>(null);
  const [near, setNear] = useState(play === 'now');
  const wanted = near || (play === 'intro' && opened);
  const [sewn, setSewn] = useState(false);
  const ctl = useRef<Controller | null>(null);
  const done = useRef(onDone);
  const shown = useRef(onShown);
  useEffect(() => {
    done.current = onDone;
    shown.current = onShown;
  }, [onDone, onShown]);

  // Fetch the mask and image only when the picture is within a screen of the viewport.
  useEffect(() => {
    if (near || play === 'intro' || !svgRef.current) return;
    const io = new IntersectionObserver(
      es => {
        if (es.some(e => e.isIntersecting)) {
          setNear(true);
          io.disconnect();
        }
      },
      { rootMargin: '900px 0px' },
    );
    io.observe(svgRef.current);
    return () => io.disconnect();
  }, [near, play]);
  useEffect(() => {
    if (!wanted || !settled) return;
    let live = true;
    loadArt(id).then(
      a => {
        // a transition, so rendering a drawing's thousand-odd mask paths yields to input between slices
        if (live) startTransition(() => setData(a));
      },
      () => {
        if (live) setData(null);
      },
    );
    return () => {
      live = false;
    };
  }, [id, wanted, settled]);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg || !data) return;
    const paths = [...svg.querySelectorAll<SVGPathElement>('mask path')];
    if (reduced || play === 'static' || sewn) {
      finish(paths);
      return;
    }
    unsew(paths);
    const start = () => {
      ctl.current = sew(svg, paths, {
        key: maskId,
        viewW: data.w,
        viewH: data.h,
        speed,
        anchor,
        groupMs,
        color: threadColor,
        scrub: play === 'scrub',
        onDone: () => {
          if (play !== 'scrub') setSewn(true);
          done.current?.();
        },
      });
    };
    let io: IntersectionObserver | null = null;
    if (play === 'now' || play === 'scrub') start();
    else if (play === 'intro') {
      if (introDone) start();
    } else {
      // ScrollTrigger's 'top 80%': start when the picture's top passes 80 % of the viewport height.
      io = new IntersectionObserver(
        es => {
          if (es.some(e => e.isIntersecting)) {
            io?.disconnect();
            start();
          }
        },
        { rootMargin: '0px 0px -20% 0px' },
      );
      io.observe(svg);
    }
    return () => {
      io?.disconnect();
      ctl.current?.stop();
      ctl.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- a drawing restarts only when its art, data or trigger changes
  }, [data, reduced, play, introDone]);

  // the image is in and the next frame has painted it (a failed image counts too: nothing may wait forever)
  const painted = () => {
    if (shown.current) requestAnimationFrame(() => requestAnimationFrame(() => shown.current?.()));
  };
  const words = label ?? meta.label;
  return (
    <svg
      ref={svgRef}
      className={'stitch ' + (className ?? '')}
      viewBox={`0 0 ${meta.w} ${meta.h}`}
      {...(decorative ? { 'aria-hidden': true, focusable: false } : { role: 'img', 'aria-label': words })}
      data-art={id}
      data-state={data ? (sewn || reduced ? 'sewn' : 'sewing') : 'waiting'}
    >
      <defs>
        <mask id={maskId} maskUnits="userSpaceOnUse" x="0" y="0" width={meta.w} height={meta.h}>
          {data?.paths.map((p, i) => (
            <path
              key={i}
              d={p.d}
              data-g={p.g}
              data-p={p.p}
              stroke="#fff"
              strokeWidth={p.w}
              fill="none"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          ))}
        </mask>
      </defs>
      {data && (
        <image
          href={data.src}
          width={meta.w}
          height={meta.h}
          preserveAspectRatio="none"
          mask={`url(#${maskId})`}
          onLoad={painted}
          onError={painted}
        />
      )}
    </svg>
  );
}
