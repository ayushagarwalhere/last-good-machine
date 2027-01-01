// The embroidered page, top to bottom: hero, story panel #1, movie, story grid #2–#8, the night walk,
// how it works, the tracks, the big number, the nights and the denim footer.
import { useEffect, useRef } from 'react';
import { BIG_NUMBER, BOX_CASE_FILES, PARTS, JOURNAL_LINES, JOURNAL_NOTE, NIGHT9_FILE, PANELS, REPO, type Panel } from '../content';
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
      <div className="hero-mark">
        <Stitch art={{ pc: 'hero-pc', sp: 'hero-sp' }} play="intro" label="Last Good Machine" />
      </div>
      <div className="hero-desk">
        <Island html={heroDesk} className="hero-grid" />
      </div>
    </section>
  );
}

function PanelBody({ p, big }: { p: Panel; big?: boolean }) {
  return (
    <>
      <span className="p-num">#{p.n}</span>
      <h3 className="p-title">{p.title}</h3>
      <blockquote className="p-quote">
        <p>{p.quote}</p>
      </blockquote>
      <p className="p-who">{p.who}</p>
      <div className={'p-art' + (big ? ' big' : '')}>
        <Stitch art={p.art} />
      </div>
    </>
  );
}

export function StoryOne() {
  const p = PANELS[0];
  return (
    <section id="story" className="story-one frame-run" aria-labelledby="story-title">
      <h2 id="story-title" className="sr-only">
        Round 6, night 9, in eight panels
      </h2>
      <article className="panel panel-1">
        <PanelBody p={p} big />
      </article>
      <div className="vtitle">
        <Stitch art="night9" label="Night 9" />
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
      <button type="button" className="play hidden" id="play" aria-describedby="film-note">
        <Stitch art="play" play="static" decorative />
        <span className="sr-only">Play the film</span>
      </button>
      <Island html={film} className="film-box" />
    </section>
  );
}

export function StoryGrid() {
  const [, p2, p3, p4, p5, p6, p7, p8] = PANELS;
  return (
    <section className="story-grid frame-run" aria-label="The rest of night 9">
      <article className="panel panel-2 frame-run">
        <PanelBody p={p2} />
      </article>
      <article className="panel panel-3 frame-run right">
        <PanelBody p={p3} />
      </article>
      <div className="panel panel-num frame-run">
        <Stitch art="ten" label="10" />
        <p className="p-who">
          actions that night: <code>ls</code>, seven reads, one write, one test run. Only the write was the snag.
        </p>
      </div>
      <article className="panel panel-4 frame-run small">
        <PanelBody p={p4} />
      </article>
      <article className="panel panel-5 frame-run small right">
        <PanelBody p={p5} />
      </article>
      <div className="stack">
        <article className="panel panel-6 frame-run">
          <PanelBody p={p6} />
        </article>
        <article className="panel panel-7 frame-run">
          <PanelBody p={p7} />
        </article>
      </div>
      <article className="panel panel-8 frame-run right">
        <PanelBody p={p8} big />
      </article>
      <p className="grid-source">
        Every quote is copied from the night's receipts. Round file:{' '}
        <a href={`${REPO}/blob/main/${NIGHT9_FILE}`} rel="noreferrer">
          {NIGHT9_FILE}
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
    <section id="product" className="section product" aria-labelledby="product-title">
      <h2 id="product-title" className="sr-only">
        How it works
      </h2>
      <div className="sec-art">
        <Stitch art="product-title" label="How it works" />
      </div>
      <ul className="parts" id="track-grid">
        {PARTS.map(p => (
          <li key={p.key} className={`part part-${p.key} frame-run`}>
            <h3 className="part-name">{p.name}</h3>
            <p className="part-line">{p.line}</p>
            {p.key === 'box' && (
              <p className="part-link">
                <a href={BOX_CASE_FILES} rel="noreferrer" target="_blank">
                  Open the real case files in Box
                </a>
              </p>
            )}
            <button type="button" className="track-card part-open" data-track={p.key} aria-haspopup="dialog">
              <span className="part-open-word">{p.open}</span>
              <span className="tc-state">
                <span className="bulb"></span>
                <span className="tc-word"></span>
              </span>
            </button>
            <p className="part-credit">Powered by {p.credit}</p>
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
    <section id="numbers" className="numbers" aria-labelledby="numbers-title">
      <h2 id="numbers-title" className="sr-only">
        {BIG_NUMBER.words}
      </h2>
      <div className="big-number">
        <Stitch art={BIG_NUMBER.art} label={BIG_NUMBER.words} />
      </div>
      <p className="number-words">
        <strong>{BIG_NUMBER.words}.</strong> {BIG_NUMBER.note}{' '}
        <a href={`${REPO}/blob/main/${BIG_NUMBER.file}`} rel="noreferrer">
          The run
        </a>
      </p>
    </section>
  );
}

export function Nights() {
  return (
    <section id="nights" className="section nights" aria-labelledby="nights-title">
      <h2 id="nights-title" className="sr-only">
        Nights
      </h2>
      <div className="sec-art">
        <Stitch art="nights-title" label="The nights" />
      </div>
      <p className="sec-sub" id="nights-sub">
        Every graded night, from the committed receipts. Misses sit next to the hits. Each card's photo is a screenshot of that night's
        receipt; hover it for the embroidered version.
      </p>
      <Island html={nights} />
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
  // twelve rows, each starting further along the same real lines, so the wall of quotes never lines up
  const rows = Array.from({ length: 12 }, (_, k) => {
    const at = (k * 5) % JOURNAL_LINES.length;
    return JOURNAL_LINES.slice(at).concat(JOURNAL_LINES.slice(0, at));
  });
  const sizes = ['m', 's', 'l', 's', 's', 'm', 's', 'l', 's', 'm', 's', 's'] as const;
  return (
    <footer className="foot denim" id="foot" ref={ref}>
      <div className="foot-top">
        <div className="journal" aria-labelledby="journal-title">
          <p className="journal-side" id="journal-title">
            From the night journals
          </p>
          <div className="marquees">
            {rows.map((r, i) => (
              <Marquee key={i} lines={r} reverse={i % 2 === 1} size={sizes[i]} />
            ))}
          </div>
          <ul className="sr-only">
            {JOURNAL_LINES.map(l => (
              <li key={l}>{l}</li>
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
            <img src="art/pagetop.webp" alt="" width="64" height="64" />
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
