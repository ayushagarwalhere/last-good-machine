// The embroidered page, top to bottom: hero, story panel #1, movie, story grid #2–#8, the night walk,
// what it does, how it works, the big number, the nights and the denim footer.
import { useEffect, useRef, useState, type ReactNode } from 'react';
import '../styles/sections.css';
import {
  BIG_NUMBER,
  BOX_CASE_FILES,
  FILM_URL,
  HERO_LINE,
  PARTS,
  JOURNAL_LINES,
  JOURNAL_NOTE,
  NIGHT9_FILE,
  NIGHT9_LABEL,
  PANELS,
  REPO,
  type Panel,
} from '../content';
import { Stitch } from '../stitch/Stitch';
import { Island } from './Island';
import { Nav } from './Header';
import heroDesk from '../desk/partials/herodesk.html?raw';
import film from '../desk/partials/film.html?raw';
import walk from '../desk/partials/walk.html?raw';
import forktree from '../desk/partials/forktree.html?raw';
import nights from '../desk/partials/nights.html?raw';
import footDesk from '../desk/partials/footdesk.html?raw';

/** Running-stitch borders that sew themselves in when they scroll into view. */
function useSewnBorders() {
  useEffect(() => {
    const io = new IntersectionObserver(
      es =>
        es.forEach(e => {
          if (e.isIntersecting) {
            e.target.classList.add('sewn');
            io.unobserve(e.target);
          }
        }),
      { rootMargin: '0px 0px -20% 0px' },
    );
    document.querySelectorAll('.frame-run').forEach(el => io.observe(el));
    return () => io.disconnect();
  }, []);
}

export function Hero() {
  return (
    <section id="hero" className="hero" aria-labelledby="wordmark">
      <h1 id="wordmark" className="sr-only">
        Last Good Machine
      </h1>
      {/* the first screen: the wordmark, one line of what it does, and the two ways in */}
      <div className="hero-first">
        <div className="hero-mark">
          <Stitch art={{ pc: 'hero-pc', sp: 'hero-sp' }} play="intro" label="Last Good Machine" />
        </div>
        <div className="hero-lede">
          <p className="hero-line">{HERO_LINE}</p>
          <div className="hero-actions">
            <a href="#try" className="button primary" id="cta">
              Break it yourself
            </a>
            <a href="#walk" className="button" id="watch-night">
              Watch last night
            </a>
          </div>
        </div>
      </div>
      <div className="hero-desk">
        <Island html={heroDesk} className="hero-grid" />
      </div>
    </section>
  );
}

/** The cloth's own words: the night-9 panels and their sources (docs link on GitHub). */
const blob = (path: string) => `${REPO}/blob/main/${path}`;

/** One comic panel: number in the corner, the quote sewn across opposite it, the caption under the number. */
function NightPanel({
  p,
  className,
  side = 'left',
  children,
}: {
  p: Panel;
  className: string;
  side?: 'left' | 'right';
  children?: ReactNode;
}) {
  return (
    <article className={`n9-panel ${className} n9-${side} frame-run`} aria-labelledby={`n9-t${p.n}`}>
      <header className="n9-head">
        <span className="n9-num" aria-hidden="true">
          #{p.n}
        </span>
        <h3 className="n9-title" id={`n9-t${p.n}`}>
          <span className="sr-only">#{p.n}: </span>
          {p.title}
        </h3>
        <p className="n9-who">{p.who}</p>
      </header>
      <blockquote className="n9-quote" cite={blob(p.source)}>
        <p>{p.quote}</p>
      </blockquote>
      {children}
      <div className="n9-art">
        <Stitch art={p.art} />
      </div>
    </article>
  );
}

export function StoryOne() {
  return (
    <section id="story" className="n9-open" aria-labelledby="story-title">
      <h2 id="story-title" className="sr-only">
        Round 6, night 9, in eight panels
      </h2>
      <NightPanel p={PANELS[0]} className="n9-p1">
        {/* the night's woven label, from the same receipt as the task */}
        <p className="n9-label">
          <span>Ran unattended on a Fly Sprite</span>
          <span>
            {NIGHT9_LABEL.model} · {NIGHT9_LABEL.actions} actions
          </span>
          <span>
            {NIGHT9_LABEL.started.slice(11)} → {NIGHT9_LABEL.finished.slice(11)} IST
          </span>
        </p>
      </NightPanel>
      <div className="n9-vtitle frame-run">
        <Stitch art="night9" label="Night 9" />
        <p className="n9-dates">
          Round 6
          <br />
          31 Dec 2026 – 1 Jan 2027
        </p>
      </div>
    </section>
  );
}

export function MovieBlock() {
  return (
    <section id="film" className="movie" aria-labelledby="film-title">
      <p className="movie-label">Movie</p>
      <h2 id="film-title" className="movie-title">
        “Last Good Machine”: one night, sewn back together.
      </h2>
      <div className="movie-art">
        <Stitch art="movie" label="Embroidered night landscape: a hill under a crescent moon" />
      </div>
      {/* until the film is cut, PLAY plays the recorded night walk (desk.js adds the night's recorded date to the note) */}
      <div className="movie-foot">
        <p className="film-note" id="film-note">
          {FILM_URL
            ? 'The film: 60–90 seconds, recorded on the live desk.'
            : 'No film yet: PLAY sews the night walk below from its receipt, one stitch per action.'}
        </p>
        <button type="button" className="play" id="play" aria-describedby="film-note">
          <Stitch art="play" play="static" decorative />
          <span className="sr-only">{FILM_URL ? 'Play the film' : 'Play the recorded night walk'}</span>
        </button>
      </div>
      <Island html={film} className="film-box" />
    </section>
  );
}

export function StoryGrid() {
  const [, p2, p3, p4, p5, p6, p7, p8] = PANELS;
  return (
    <section className="n9-grid" aria-label="The rest of night 9">
      <NightPanel p={p2} className="n9-p2" />
      <NightPanel p={p3} className="n9-p3" side="right" />
      <div className="n9-panel n9-ten frame-run">
        <Stitch art="ten" label="10" />
        <p className="n9-ten-words">
          actions that night: <code>ls</code>, seven reads, one write, one test run. Each one saved as a checkpoint. Only the write was the
          snag.
        </p>
      </div>
      <NightPanel p={p4} className="n9-p4 n9-small" />
      <NightPanel p={p5} className="n9-p5 n9-small" side="right" />
      <NightPanel p={p6} className="n9-p6" />
      <NightPanel p={p7} className="n9-p7" />
      <NightPanel p={p8} className="n9-p8" side="right" />
      <p className="n9-source frame-run">
        Every quote is copied from the night’s receipts:{' '}
        {[...new Set(PANELS.map(p => p.source))].map((f, i) => (
          <span key={f}>
            {i > 0 && ' · '}
            <a href={blob(f)} rel="noreferrer">
              {f.split('/').pop()}
            </a>
          </span>
        ))}
        . The round, night by night:{' '}
        <a href={blob(NIGHT9_FILE)} rel="noreferrer">
          {NIGHT9_FILE.split('/').pop()}
        </a>
      </p>
    </section>
  );
}

export function Walk() {
  return (
    <>
      <section id="walk" className="section walk" aria-labelledby="walk-title">
        <h2 id="walk-title" className="sr-only">
          Night walk
        </h2>
        <div className="sec-art">
          <Stitch art="walk-title" label="Action by action" />
        </div>
        <Island html={walk} />
      </section>
      <Island html={forktree} />
    </>
  );
}

export function Concept() {
  const steps = [
    [
      'Checkpoint every action.',
      'Each write or command the agent runs overnight is saved as a Sprite checkpoint, so any moment of the night can be reopened.',
    ],
    [
      'Test every fork in a locked lab.',
      'When a project you never mentioned breaks, the checkpoints are copied into labs with the network off and halved until one action is left.',
    ],
    [
      'Repair only the culprit.',
      "It undoes that one action, keeps the work you asked for, and waits for the owner's yes before it touches the real machine.",
    ],
  ];
  return (
    <section id="concept" className="section concept-sec" aria-labelledby="concept-title">
      <h2 id="concept-title" className="sr-only">
        What it does
      </h2>
      <div className="sec-art">
        <Stitch art="concept-title" label="What it does" />
      </div>
      <ol className="concept">
        {steps.map(([t, d], i) => (
          <li key={t} className="cc frame-run">
            <span className="cc-n" aria-hidden="true">
              #{i + 1}
            </span>
            <strong>{t}</strong>
            <span>{d}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}

export function Product() {
  return (
    <section id="product" className="how" aria-labelledby="product-title">
      <h2 id="product-title" className="sr-only">
        How it works
      </h2>
      <div className="how-head">
        <Stitch art="product-title" label="How it works" />
      </div>
      {/* a comic page of six panels, numbered in the corner like night 9 above; the panel sizes follow the grid areas in sections.css */}
      <ul className="how-parts" id="track-grid">
        {PARTS.map((p, i) => (
          <li key={p.key} className={`how-part how-${p.key} frame-run`}>
            <span className="how-num" aria-hidden="true">
              #{i + 1}
            </span>
            <h3 className="how-name">{p.name}</h3>
            <p className="how-line">{p.line}</p>
            {'aside' in p && <p className="how-aside">{p.aside}</p>}
            {p.key === 'box' && (
              <p className="how-link">
                <a href={BOX_CASE_FILES} rel="noreferrer" target="_blank">
                  Open the real case files in Box
                  <span className="sr-only"> (opens in a new tab)</span>
                </a>
              </p>
            )}
            <button type="button" className="track-card how-open" data-track={p.key} aria-haspopup="dialog">
              <span className="how-open-word">{p.open}</span>
              <span className="tc-state">
                <span className="bulb"></span>
                <span className="tc-word"></span>
              </span>
            </button>
            {/* live cards, filled by the desk from their endpoints (docs/box-card.md, docs/memory-card.md); hidden until they answer */}
            {p.key === 'box' && (
              <div className="cards hidden" id="cards">
                <article className="card-slot hidden" id="box-card" aria-labelledby="box-card-title">
                  <h4 id="box-card-title">Your case files live in your Box</h4>
                  <div id="box-card-body"></div>
                </article>
              </div>
            )}
            {p.key === 'pinecone' && <article className="card-slot hidden" id="memory-card" aria-label="Ask the memory"></article>}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Numbers() {
  return (
    <section id="numbers" className="tally frame-run" aria-labelledby="numbers-title">
      <h2 id="numbers-title" className="sr-only">
        {BIG_NUMBER.words}
      </h2>
      <div className="tally-art">
        <Stitch art={BIG_NUMBER.art} label={BIG_NUMBER.words} />
      </div>
      <div className="tally-words">
        <p className="tally-lead">{BIG_NUMBER.words}.</p>
        <p>{BIG_NUMBER.note}</p>
        <p className="tally-src">
          <a href={blob(BIG_NUMBER.file)} rel="noreferrer">
            Read the run
          </a>{' '}
          · none allowed, nothing hidden
        </p>
      </div>
    </section>
  );
}

export function Nights() {
  return (
    <section id="nights" className="nts frame-run" aria-labelledby="nights-title">
      <h2 id="nights-title" className="sr-only">
        Nights
      </h2>
      <div className="nts-head">
        <div className="nts-art">
          <Stitch art="nights-title" label="The nights" />
        </div>
        <p className="nts-sub" id="nights-sub">
          Every graded night, from the committed receipts. Misses sit next to the hits. Each card’s photo is a screenshot of that night’s
          receipt; hover it for the embroidered version.
        </p>
      </div>
      <Island html={nights} className="nts-deck" />
    </section>
  );
}

/** The working desk: the read-only MCP endpoint, connector status and the operator controls. */
export function DeskTools() {
  return (
    <section className="section desk-tools frame-run" aria-label="Desk tools">
      <Island html={footDesk} />
    </section>
  );
}

/** One marquee row; rows alternate direction and size. Reduced motion stops them (CSS). */
function Marquee({ lines, reverse, size }: { lines: string[]; reverse: boolean; size: 's' | 'm' | 'l' }) {
  const text = lines.join('  ·  ');
  return (
    <div className={`marquee ${size}${reverse ? ' rev' : ''}`} aria-hidden="true">
      <span>{text} · </span>
      <span>{text} · </span>
    </div>
  );
}

export function DenimFooter() {
  const ref = useRef<HTMLElement>(null);
  // the quote wall moves only while the footer is on screen (twelve rows running off screen restyled the
  // page on every frame), and the denim weave loads when the reader nears it
  const [moving, setMoving] = useState(false);
  const [near, setNear] = useState(false);
  useEffect(() => {
    const foot = ref.current!;
    const seen = new IntersectionObserver(es => setMoving(es.some(e => e.isIntersecting)));
    const nearing = new IntersectionObserver(
      es => {
        if (es.some(e => e.isIntersecting)) {
          setNear(true);
          nearing.disconnect();
        }
      },
      { rootMargin: '1200px 0px' },
    );
    seen.observe(foot);
    nearing.observe(foot);
    return () => {
      seen.disconnect();
      nearing.disconnect();
    };
  }, []);
  // twelve rows, each starting further along the same real lines, so the wall of quotes never lines up
  const rows = Array.from({ length: 12 }, (_, k) => {
    const at = (k * 5) % JOURNAL_LINES.length;
    return JOURNAL_LINES.slice(at)
      .concat(JOURNAL_LINES.slice(0, at))
      .map(l => l.text);
  });
  const sizes = ['m', 's', 'l', 's', 's', 'm', 's', 'l', 's', 'm', 's', 's'] as const;
  return (
    <footer className={'foot denim' + (near ? ' woven' : '')} id="foot" ref={ref}>
      <div className="foot-top">
        <div className="journal" aria-labelledby="journal-title">
          <p className="journal-side" id="journal-title">
            From the night journals
          </p>
          <div className={'marquees' + (moving ? ' moving' : '')}>
            {rows.map((r, i) => (
              <Marquee key={i} lines={r} reverse={i % 2 === 1} size={sizes[i]} />
            ))}
          </div>
          <ul className="sr-only">
            {JOURNAL_LINES.map(l => (
              <li key={l.text}>{l.text}</li>
            ))}
          </ul>
          <p className="journal-note">{JOURNAL_NOTE}</p>
        </div>
        <nav className="foot-navs" aria-label="Footer">
          <Nav white />
          <ul className="foot-nav">
            <li>
              <a href={REPO} rel="noreferrer">
                Repo
              </a>
            </li>
            <li>
              <a href={`${REPO}/blob/main/docs/rounds/README.md`} rel="noreferrer">
                Rounds
              </a>
            </li>
            <li>
              <a href={`${REPO}/tree/main/examples`} rel="noreferrer">
                Receipts
              </a>
            </li>
            <li>
              <a href={`${REPO}/blob/main/docs/how-it-works.md`} rel="noreferrer">
                How it's built
              </a>
            </li>
            <li>
              <a id="live-link" className="hidden" rel="noreferrer">
                Live desk
              </a>
            </li>
          </ul>
          <button type="button" className="page-top" id="page-top">
            <img src="art/pagetop.webp" alt="" width="64" height="64" loading="lazy" />
            <span>Page top</span>
          </button>
        </nav>
      </div>
      <div className="foot-mark">
        <Stitch art={{ pc: 'foot-pc', sp: 'foot-sp' }} play="scrub" threadColor="#eef0f2" label="Last Good Machine" />
      </div>
    </footer>
  );
}

export function Page() {
  useSewnBorders();
  return null;
}
