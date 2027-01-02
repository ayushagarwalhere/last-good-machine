// Fixed header: the stitched LGM logo, the woven label with the name, and the embroidered nav whose
// current item carries a hand-stitched strike-through thread. Sound and owner sign-in sit under the nav.
import { useEffect, useState } from 'react';
import { NAV } from '../content';
import { Stitch } from '../stitch/Stitch';
import { applyUgly, setUgly, useUgly } from '../ugly';
import index from '../art/index.json';

const size = (id: string) => (index as Record<string, { w: number; h: number }>)[id];

export function Nav({ white = false, current }: { white?: boolean; current?: string }) {
  // the white nav sits in the footer: its art waits until the reader nears it
  const loading = white ? 'lazy' : undefined;
  return (
    <ul className={'emb-nav' + (white ? ' white' : '')}>
      {NAV.map(n => (
        <li key={n.href} className={n.big ? 'big' : 'small'}>
          <a href={n.href} aria-current={current === n.href ? 'location' : undefined}>
            <img
              src={`art/${white ? 'navw' : 'nav'}-${n.art.slice(4)}.webp`}
              alt=""
              width={size(n.art).w}
              height={size(n.art).h}
              decoding="async"
              loading={loading}
            />
            <span className="sr-only">{n.words}</span>
            <img
              className="strike"
              src={`art/${white ? 'strike-w' : 'strike'}.webp`}
              alt=""
              width="300"
              height="24"
              decoding="async"
              loading={loading}
            />
          </a>
        </li>
      ))}
    </ul>
  );
}

export function Header() {
  const [current, setCurrent] = useState('#hero');
  const [onDenim, setOnDenim] = useState(false);
  const ugly = useUgly();
  useEffect(() => applyUgly(ugly), [ugly]);
  useEffect(() => {
    // The strike-through follows the section in view; over the denim footer the header's nav steps aside.
    const ids = NAV.map(n => n.href.slice(1));
    const io = new IntersectionObserver(
      es => {
        for (const e of es) if (e.isIntersecting) setCurrent('#' + e.target.id);
      },
      { rootMargin: '-45% 0px -50% 0px' },
    );
    ids.forEach(id => {
      const el = document.getElementById(id);
      if (el) io.observe(el);
    });
    const foot = document.getElementById('foot');
    const fo = new IntersectionObserver(es => setOnDenim(es.some(e => e.isIntersecting)), { rootMargin: '0px 0px -85% 0px' });
    if (foot) fo.observe(foot);
    return () => {
      io.disconnect();
      fo.disconnect();
    };
  }, []);
  return (
    <header className={'top' + (onDenim ? ' on-denim' : '')} id="top">
      <a href="#hero" className="brand" aria-label="LGM, Last Good Machine, back to the top">
        <Stitch art="logo" play="intro" decorative />
      </a>
      <p className="label-tab">
        <span>Last Good Machine</span>
      </p>
      <nav className="nav" aria-label="Sections">
        <Nav current={current} />
        <div className="top-right">
          {/* the folded replay notice (desk.js shows it on a recorded copy and opens the notice again) */}
          <button id="replay-tag" type="button" className="woven-tag hidden" aria-controls="banner" aria-expanded="false">
            Replay<span className="sr-only"> notice</span>
          </button>
          <a id="auth-login" className="owner-link hidden" href="auth/login">
            Owner sign-in
          </a>
          <button id="ugly" type="button" className="toggle ugly-toggle" aria-pressed={ugly} onClick={() => setUgly(!ugly)}>
            Ugly sweater: {ugly ? 'on' : 'off'}
          </button>
          <button id="sound" type="button" className="toggle sound-toggle" aria-pressed="false">
            Sound: off
          </button>
        </div>
      </nav>
    </header>
  );
}
