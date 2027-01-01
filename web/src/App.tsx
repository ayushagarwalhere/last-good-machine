import { lazy, Suspense, useEffect, useState } from 'react';
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { FILM_URL } from './content';
import { Header } from './components/Header';
import { Loader } from './components/Loader';
import { Island } from './components/Island';
import {
  Concept,
  DenimFooter,
  DeskTools,
  Hero,
  MovieBlock,
  Nights,
  Numbers,
  Page,
  StoryGrid,
  StoryOne,
  Product,
  Walk,
} from './components/Sections';
import { ThreadOverlay } from './stitch/ThreadOverlay';
import { useStitchStore } from './stitch/store';
import { prefersReducedMotion, useReducedMotion } from './stitch/useReducedMotion';
import { startScroll } from './scroll';
import dialog from './desk/partials/dialog.html?raw';
import cert from './desk/partials/cert.html?raw';
import notice from './desk/partials/notice.html?raw';

gsap.registerPlugin(ScrollTrigger);
// The WebGL linen is decoration: loaded after the page is idle, on fine pointers, with motion allowed.
const Fabric = lazy(() => import('./components/Fabric'));

let deskStarted = false;

export function App() {
  const reduced = useReducedMotion();
  const [fabric, setFabric] = useState(false);
  useEffect(() => {
    if (deskStarted) return;
    deskStarted = true;
    // Started here, not by a wrapper component: the scroller exists before anything reads it.
    const scroller = startScroll(prefersReducedMotion());
    import('./desk/desk.js').then(m =>
      m.startDesk({ lenis: scroller, film: FILM_URL, onSound: on => useStitchStore.getState().setSound(on) }),
    );
  }, []);
  useEffect(() => {
    if (reduced || matchMedia('(pointer: coarse)').matches) return;
    const go = () => setFabric(true);
    const id = 'requestIdleCallback' in window ? requestIdleCallback(go, { timeout: 4000 }) : setTimeout(go, 2500);
    return () => {
      if ('cancelIdleCallback' in window) cancelIdleCallback(id as number);
      else clearTimeout(id as number);
    };
  }, [reduced]);
  return (
    <>
      {fabric && (
        <Suspense fallback={null}>
          <Fabric />
        </Suspense>
      )}
      {!reduced && <ThreadOverlay />}
      {/* thread patterns the night walk and the fork tree paint with (indigo satin, gold only for an applied repair) */}
      <svg className="defs" aria-hidden="true" focusable="false" width="0" height="0">
        <defs>
          <pattern id="satin-a" width="3.4" height="3.4" patternUnits="userSpaceOnUse" patternTransform="rotate(38)">
            <rect width="3.4" height="3.4" fill="#3B587B" />
            <line x1="0" y1="0.7" x2="3.4" y2="0.7" stroke="#5E7BA3" strokeWidth="0.6" />
            <line x1="0" y1="2.4" x2="3.4" y2="2.4" stroke="#2C4462" strokeWidth="1.1" />
          </pattern>
          <pattern id="satin-gold" width="3" height="3" patternUnits="userSpaceOnUse" patternTransform="rotate(40)">
            <rect width="3" height="3" fill="#B8891A" />
            <line x1="0" y1="0.8" x2="3" y2="0.8" stroke="#E2C15A" strokeWidth="0.7" />
          </pattern>
        </defs>
      </svg>
      <Loader />
      <a className="skip" href="#main">
        Skip to the content
      </a>
      <Header />
      <div id="banner" className="banner hidden" role="status"></div>
      <main id="main">
        <Hero />
        <StoryOne />
        <MovieBlock />
        <StoryGrid />
        <Walk />
        <Concept />
        <Product />
        <Numbers />
        <Nights />
        <DeskTools />
        <Island html={notice} />
      </main>
      <Island html={dialog} />
      <DenimFooter />
      <Island html={cert} />
      <Page />
    </>
  );
}
