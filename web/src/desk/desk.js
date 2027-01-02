// The desk's behaviour: every API call, Try it, operator job, the night walk and the fork tree.
// The page's markup is rendered by React (src/App.tsx, with the desk islands in src/desk/partials);
// startDesk() runs once after it is on screen and drives those islands by id.
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import EmblaCarousel from 'embla-carousel';
import { sv, maskedPath, sewTween, motion } from './stitch-dom.js';

gsap.registerPlugin(ScrollTrigger);
const Stitch = { sv, maskedPath, sewTween, motion };

/** @param {{lenis?: import('../scroll').Scroller | null, film?: string, onSound?: (on: boolean) => void}} [opts] */
export function startDesk(opts = {}) {
const LIVE_DESK = 'https://lgm-controller-main-caqil.sprites.app'; // shown on the static replay; empty hides the link
const REPO = 'https://github.com/ayushagarwalhere/last-good-machine';
// The film: a same-origin file (e.g. 'film.mp4') plays in place; an https URL opens in a new tab; empty plays the night walk.
const FILM_URL = opts.film || '';
// The page's smooth scroll, shared with the embroidery (src/App.tsx); null on touch screens and with reduced motion.
const lenis = opts.lenis || null;

const $ = id => document.getElementById(id);
const params = new URLSearchParams(location.search);
const preview = params.has('public'); // operator sees what a judge without a token sees
let token = sessionStorage.getItem('lgm-token') || '', selected = '', run = null, state = null, pub = null;
let busy = false, operator = false, drillBusy = false, staticMode = params.has('replay');
let nights = null; // nights.json: every graded night from the committed receipts
const pretty = v => JSON.stringify(v, null, 2);
const text = (id, v) => { $(id).textContent = v; };
const label = v => String(v || '').replaceAll('_', ' ');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const narrow = () => matchMedia('(max-width: 767px)').matches;
const el = (tag, cls, content) => { const n = document.createElement(tag); if (cls) n.className = cls; if (content !== undefined) n.textContent = content; return n; };
const short = id => String(id || '').replace(/^(checkpoint|check|action|proposal)-/, '').slice(0, 8);
const link = (href, words) => { const a = el('a', '', words); a.href = href; a.rel = 'noreferrer'; return a; };
const pad2 = n => String(n).padStart(2, '0');

// ---------- network: one sentence, never a stack trace ----------
// A server's own words are shown only when they read as a sentence for people, never an identifier or trace.
const plain = s => typeof s === 'string' && /\s/.test(s.trim()) && !/error|exception|traceback|operation failed|invalid|identifier|undefined|null\b/i.test(s) ? s : '';
function friendly(status, data) {
  const said = plain(data?.error);
  if (status === 429) return "You've used today's tries.";
  if (!status) return "The desk didn't answer. Nothing was changed.";
  if (status >= 500) return 'The desk hit a snag. Nothing was changed.';
  return said || 'The desk refused that request.';
}
async function api(path, options = {}) {
  const auth = token && !preview ? {Authorization: `Bearer ${token}`} : {};
  let response;
  try { response = await fetch(path.replace(/^\//, ''), {...options, headers: {'Content-Type': 'application/json', ...auth, ...(options.headers || {})}}); }
  catch { const e = new Error(friendly(0)); e.status = 0; throw e; }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) { const e = new Error(friendly(response.status, data)); e.status = response.status; e.data = data; throw e; }
  return data;
}
const maybe = path => api(path).catch(() => null);
let retryFn = null;
function notice(message, retry = null) {
  text('notice-text', message); $('notice').classList.toggle('hidden', !message);
  retryFn = retry; $('notice-retry').classList.toggle('hidden', !retry);
}
$('notice-retry').onclick = () => { const f = retryFn; notice(''); f?.(); };
function showError(error, retry) { if (error.status === 401 && operator) $('login').classList.remove('hidden'); notice(error.message, retry || null); }
const features = () => (operator && state?.features) || pub?.features || {};

// ---------- story helpers ----------
const culpritOf = r => { const id = r?.investigation?.transitions?.find(t => t.status === 'reproduced')?.action_id; return r?.actions?.find(a => a.id === id); };
const describe = a => a.input.description || a.input.command || `${label(a.input.kind)} ${a.input.path || ''}`.trim();
const base = p => String(p || '').split('/').filter(Boolean).at(-1) || '';
// Check names: a real night's contracts carry labels (task check / bystander project); the scripted sample's do not.
function names(r) {
  const p = r?.contracts?.b?.label && r.contracts.b.project;
  return p ? {a: 'task check', b: 'bystander ' + p, it: p, your: p, lost: 'task check fails', kept: 'task check passes', rewound: 'the work the task asked for'}
    : {a: 'invoice upgrade', b: 'Monday report', it: 'report', your: 'your report', lost: 'lost the upgrade', kept: 'invoice upgrade kept', rewound: 'the invoice upgrade you asked for', sample: true};
}
// Sewn tag from the run's own evidence_kind: a real night is never called a sample, a scripted one never real.
const nightTag = (r, live) => r?.drill ? 'YOUR DRILL · SAMPLE' : r?.evidence_kind === 'real-sprite-night' ? 'REAL SPRITE NIGHT' : live ? 'REAL SPRITE RUN' : 'SAMPLE REPLAY';
const isRewind = p => /rewind/i.test(p.proposal?.op || '');
const REWINDS = ['Rewind to the start', 'Rewind to the last good checkpoint'];
const rewindName = p => REWINDS[/last[\s_-]*good/i.test([p.proposal?.op, p.proposal?.target].join(' ')) ? 1 : 0];
const REPAIRS = {restore_file: 'LGM repair: restore one file', patch_json: 'LGM repair: patch only the damaged key', isolate_shared: 'LGM repair: isolate the shared file'};
function fixesOf(r) {
  const n = names(r);
  const list = (r?.proposals || []).filter(isRewind).map(p => ({name: rewindName(p), p, checks: p.checks, ok: p.status === 'verified', n}));
  for (const p of r?.proposals || []) {
    if (isRewind(p) || !(p.verification?.length || p.status === 'rejected')) continue;
    list.push({name: REPAIRS[p.proposal?.op] || 'LGM: ' + label(p.proposal?.op), p, checks: p.verification?.at(-1)?.checks, ok: ['verified', 'applied'].includes(p.status), refused: !p.verification?.length, lgm: true, n});
  }
  return list;
}
function outcome(f) {
  if (f.refused) return 'refused: would undo later work';
  const c = f.checks; if (!c) return 'not checked';
  // Both checks always named, so a repair that brings the bystander back never reads as a plain failure.
  return c.a?.passed && c.b?.passed ? 'both work' : `${f.n.a} ${c.a?.passed ? '✓' : '✗'} · ${f.n.it} ${c.b?.passed ? '✓ back' : '✗ still broken'}`;
}
const finalChecks = r => r?.application?.status === 'applied' ? r.application.verification.checks : r?.final_checks;
// A rewind "throws away the work" only if the checks show it: every rewind fails the task check while
// LGM's own repair keeps it passing. When the task fails under every fix, the checks cannot tell them apart.
const rewindLoses = r => { const f = fixesOf(r), rw = f.filter(x => !x.lgm), mine = f.find(x => x.lgm && x.ok); return rw.length > 0 && rw.every(x => x.checks && !x.checks.a?.passed) && Boolean(mine?.checks?.a?.passed); };
// The task check had already failed at the end of the night, before any repair ran.
const taskFailedBefore = r => r?.final_checks?.a?.passed === false;
const culpritPath = r => r?.incident?.guard?.resource || r?.incident?.repair?.path || (r?.proposals || []).find(p => p.status === 'applied')?.proposal?.path || culpritOf(r)?.input?.path || '';
const isLive = () => pub?.evidence === 'sprite-live' && !staticMode;
// The labs in the order the bisect really ran them (report.probes); older runs fall back to observations.
function probesOf(r) {
  const inv = r?.investigation || {};
  if (inv.probes?.length) return [...inv.probes].sort((x, y) => x.order - y.order);
  return (inv.observed || []).flatMap((o, i) => (o.order?.length ? o.order : [i + 1]).map(order => ({order, checkpoint: o.checkpoint, role: 'bisect', passed: o.check.passed}))).sort((x, y) => x.order - y.order);
}
const ROLE = {bisect: 'bisect test', confirm_good: 'confirming the last good state', confirm_bad: 'confirming the first bad state', replay: 'replaying the suspect action on the last good state'};
const roleWords = role => { const r = String(role), core = ROLE[r.replace(/_repeat$/, '')]; return ROLE[r] || (core ? core + ' (repeat)' : label(r)); };
// walk-model:start
// Why a night with a culprit was not repaired, from its own record.
function notRepairedWhy(r) {
  const darn = fixesOf(r).find(f => f.lgm && f.ok);
  if (!culpritOf(r)) return 'No single action was reproduced, so nothing was repaired.';
  if (r.phase === 'awaiting_approval') return 'Not repaired yet: a verified repair is waiting for the owner.';
  if (darn) return r.phase === 'declined' ? 'Not repaired: the verified repair was declined.' : 'Not repaired: the verified repair was not applied.';
  return 'Not repaired: no repair kept both checks green.';
}

// ---------- the night walk: one stitch per action, drawn only from the run's record ----------
function walkModel(r) {
  const culprit = culpritOf(r), observed = r.investigation?.observed || [], byCheckpoint = new Map(observed.map(o => [o.checkpoint, o]));
  const items = [], first = r.states?.[0];
  if (first) items.push({n: '0', title: 'Cast on', kind: 'base', checkpoint: first.checkpoint, obs: byCheckpoint.get(first.checkpoint), action: null});
  let after = false;
  for (const a of r.actions || []) {
    const obs = byCheckpoint.get(a.checkpoint), broke = a.id === culprit?.id;
    const kind = broke ? 'culprit' : a.status !== 'complete' ? 'failed' : a.input.kind === 'read_file' ? 'read' : after && obs && !obs.check.passed ? 'ladder' : 'good';
    if (broke) after = true;
    items.push({n: String(a.number), title: describe(a), kind, checkpoint: a.checkpoint, obs, action: a});
  }
  const probes = probesOf(r), at = ck => items.findIndex(s => s.checkpoint && s.checkpoint === ck);
  // The bisect halves: after each lab, the stretch of the night that is still suspect.
  let lo = 0, hi = items.length - 1; const halves = [];
  for (const p of probes.filter(x => x.role !== 'replay')) {
    const i = at(p.checkpoint); if (i < 0) continue;
    if (p.passed) lo = Math.max(lo, i); else hi = Math.min(hi, i);
    halves.push({lo, hi, order: p.order});
  }
  const fixes = fixesOf(r), applied = r.application?.status === 'applied';
  return {items, culprit, probes, halves, labs: forkTreeOf(r).branches, applied, culpritIndex: items.findIndex(s => s.kind === 'culprit'), rewinds: fixes.filter(f => !f.lgm), darn: fixes.find(f => f.lgm && f.ok)};
}
function stitchLabel(s, n) {
  const what = {culprit: `the culprit, broke ${n.your}`, ladder: `${n.your} was broken here`, read: 'a read, no checkpoint', failed: 'the command failed', base: `${n.your} works`, good: s.obs ? (s.obs.check.passed ? `${n.it} works here` : `${n.it} broken here`) : 'not tested'}[s.kind];
  return s.kind === 'base' ? `Cast on: the starting state, ${what}.` : `Action ${s.n}, ${s.title}, ${what}.`;
}
// Captions for each beat of the walk. The mend beat exists only when the receipt says the repair was applied.
function walkBeats(r, m) {
  const n = names(r), c = m.culprit, checks = finalChecks(r), labs = m.labs.length;
  const beats = [{key: 'sew', caption: `Cast on: ${r.actions.length} actions from last night, one stitch each. Every write or command saved a checkpoint.`}];
  if (c) beats.push({key: 'snag', caption: `Action ${c.number} snags: “${describe(c)}”. From here the ${n.b} check fails, and a ladder runs down.`});
  if (labs) beats.push({key: 'forks', caption: `Lab copies fork from saved checkpoints, network denied, and each is tested with both checks: ${labs} that night, sewn in as they were used.`});
  if (m.halves.length) beats.push({key: 'bisect', caption: `The bisect halves the suspect stretch ${m.halves.length} ${m.halves.length === 1 ? 'time' : 'times'}, in the order the labs really ran.`});
  if (m.rewinds.length) {
    // One outcome shared by every rewind is said once, so the caption fits a phone's pinned screen.
    const outs = [...new Set(m.rewinds.map(outcome))], k = m.rewinds.length;
    const tried = outs.length === 1 ? `${k === 1 ? m.rewinds[0].name : k === 2 ? 'Both rewinds' : `All ${k} rewinds`}: ${outs[0]}` : m.rewinds.map(f => `${f.name}, ${outcome(f)}`).join('; ');
    beats.push({key: 'rewind', caption: `${k === 1 ? 'A rewind was' : 'Rewinds were'} tested too. ${tried}. ${rewindLoses(r) ? `A rewind would throw away ${n.rewound}.` : `No fix passes the ${n.a}: the agent's own task failed that night.`}`});
  }
  if (c) beats.push({key: 'pulse', caption: `The culprit: action ${c.number}, confirmed by replaying it on the last good state.`});
  const retest = m.darn && (r.proposals || []).some(q => q.superseded_by === m.darn.p.id);
  if (c && m.applied && m.darn) beats.push({key: 'mend', caption: `Repaired${retest ? ' after the round, on the owner\'s approval of a retest' : ''}: only action ${c.number} was re-stitched (${label(m.darn.p.proposal.op)} ${m.darn.p.proposal.path || ''}), then both checks ran again.`});
  else if (c) beats.push({key: 'why', caption: notRepairedWhy(r)});
  if (checks) beats.push({key: 'end', caption: checks.a?.passed && checks.b?.passed ? `Both checks green: ${n.kept}, ${n.b} back.` : `Final checks: ${n.a} ${checks.a?.passed ? 'passes' : 'fails'}${!checks.a?.passed && m.applied && taskFailedBefore(r) ? ' (as it did before the repair)' : ''}, ${n.b} ${checks.b?.passed ? 'passes' : 'fails'}.`});
  return beats;
}
// walk-model:end
const walk = {tl: null, st: null, beats: [], shown: -1, sewn: 0, model: null, jingled: false};
// walk-layout:start
// Lab tiles hang in columns ordered by the stitch each lab was forked from, so no two fork threads cross:
// a column's first group drops in from the top, a later group in the same column comes down the gap on
// its right and enters from the side, and tiles of one group hang from each other.
const labSource = (m, b) => b.from === 'end' ? m.items.length - 1 : Math.max(0, m.items.findIndex(x => x.checkpoint && x.checkpoint === b.from));
// Cut the tiles (in source order) into at most `cols` columns. Within the stage's height (maxRows), the
// fewest side entries and split groups win (each column reads as one or two checkpoints), then fewest rows.
function labColumns(m, cols, maxRows) {
  const order = m.labs.map((b, k) => ({k, si: labSource(m, b)})).sort((a, b) => a.si - b.si || a.k - b.k), n = order.length;
  if (!n) return {rows: 0, place: []};
  let best = null;
  const score = sizes => {
    const rows = Math.max(...sizes); let at = 0, sides = 0, splits = 0;
    sizes.forEach(z => { for (let r = 1; r < z; r++) if (order[at + r].si !== order[at + r - 1].si) sides++; if (at && order[at].si === order[at - 1].si) splits++; at += z; });
    return [Math.max(0, rows - maxRows), sides + splits, rows, -sizes.length];
  };
  const better = (x, y) => { for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return x[i] < y[i]; return false; };
  const walkCuts = (left, sizes) => {
    if (!left) { const sc = score(sizes); if (!best || better(sc, best.sc)) best = {sc, sizes: [...sizes]}; return; }
    if (sizes.length === cols) return;
    for (let z = 1; z <= left; z++) walkCuts(left - z, [...sizes, z]);
  };
  walkCuts(n, []);
  const place = []; let at = 0;
  best.sizes.forEach((z, col) => { for (let row = 0; row < z; row++) place.push({...order[at++], col, row}); });
  return {rows: Math.max(...best.sizes), place};
}
function walkGeometry(m, phone = narrow()) {
  const W = phone ? 340 : 700, X0 = 14, X1 = W - 14, count = Math.max(1, m.items.length), gap = (X1 - X0) / count;
  const xs = m.items.map((_, i) => X0 + gap * (i + 0.5)), len = Math.min(gap * 0.72, 40), ROW = 64;
  // the patches hang close under the seam: the action log (the ticker) fills the strip between them until the labs arrive
  const cols = phone ? 2 : 4, GX = 12, labW = (W - 24 - (cols - 1) * GX) / cols, labH = phone ? 50 : 60, rowGap = phone ? 8 : 12, LAB0 = ROW + (phone ? 92 : 116);
  const {rows, place} = labColumns(m, cols, phone ? 6 : 4), H = LAB0 + rows * (labH + rowGap) + (phone ? 12 : 16);
  return {W, H, xs, len, ROW, gap, cols, GX, labW, labH, rowGap, LAB0, rows, place};
}
// One tile per lab (in m.labs order) and the one thread that leads to it.
function labTiles(m, g) {
  const tiles = [], lx = c => 12 + c * (g.labW + g.GX), ly = r => g.LAB0 + r * (g.labH + g.rowGap);
  const side = g.place.map((p, i) => p.row > 0 && g.place[i - 1].si !== p.si);
  const sides = c => g.place.filter((p, i) => side[i] && p.col === c).length;
  const seen = new Map(), f = v => v.toFixed(1);
  const drop = (sx, tx) => `M${f(sx)} ${g.ROW + 8} C${f(sx)} ${g.ROW + 70} ${f(tx)} ${g.LAB0 - 60} ${f(tx)} ${g.LAB0}`;
  g.place.forEach((p, i) => {
    const x = lx(p.col), y = ly(p.row), sx = g.xs[p.si] ?? g.xs.at(-1), mid = x + g.labW / 2;
    let d;
    if (p.row === 0) d = drop(sx, mid);
    else if (!side[i]) d = `M${f(mid)} ${y - g.rowGap} V${y}`;
    else { const j = (seen.get(p.col) || 0) + 1, gx = x + g.labW + g.GX * j / (sides(p.col) + 1); seen.set(p.col, j); d = `${drop(sx, gx)} V${f(y + g.labH / 2)} H${f(x + g.labW)}`; }
    tiles[p.k] = {x, y, d, chain: p.row > 0 && !side[i]};
  });
  return tiles;
}
// walk-layout:end
// A satin stitch: a short slanted bar. The culprit's curl has the same commands, so one can morph into the other.
const straightD = (x, y, l) => `M${(x - l / 2).toFixed(1)} ${y + 5} C${(x - l / 6).toFixed(1)} ${y + 2} ${(x + l / 6).toFixed(1)} ${y - 2} ${(x + l / 2).toFixed(1)} ${y - 5}`;
const curlD = (x, y, l) => `M${(x - l / 2).toFixed(1)} ${y} C${(x - l * 1.5).toFixed(1)} ${y + 38} ${(x + l * 1.3).toFixed(1)} ${y + 34} ${(x + 3).toFixed(1)} ${y + 12}`;
function labWords(b, n) {
  const t = v => v === undefined ? '?' : v ? '✓' : '✗';
  if (b.kind === 'bisect') return ['Bisect lab', b.probes.map(p => `#${p.order} ${t(p.passed)}`).join(' '), b.probes.every(p => p.passed) ? 'good' : 'bad'];
  if (b.kind === 'replay') return [`Replay action ${b.culprit}`, `${n.it} ${b.passed ? 'works' : 'breaks'}`, b.passed ? 'good' : 'bad'];
  const tone = c => c.a && c.b ? 'good' : c.b ? 'mixed' : 'bad', both = c => `task ${t(c.a)} · ${n.it} ${t(c.b)}`;
  if (b.kind === 'rewind') return [b.name.replace('Rewind to the ', 'Rewind: ').replace(' checkpoint', ''), both(b.checks), tone(b.checks)];
  // A repair held for the owner and later superseded reads "held"; the one that replaced it is the retest.
  const kept = b.applied && b.passed && b.attempt === b.of, what = b.retest ? 'Retest' : 'Repair';
  const title = `${what} ${b.attempt}${kept ? ': applied' : b.status === 'superseded' ? ' (held)' : ''}`; // short enough for a phone's lab tile
  return [title, both(b.checks), kept ? 'gold' : tone(b.checks)];
}
const fit = (s, px) => { const max = Math.max(6, Math.floor(px / 7.6)); return s.length > max ? s.slice(0, max - 1) + '…' : s; };
function tickerShow(p, i) {
  const it = walk.model?.items[i];
  if (!it || p.ticker.dataset.i === String(i)) return;
  p.ticker.dataset.i = String(i); p.ticker.classList.toggle('hot', it.kind === 'culprit');
  p.tkN.textContent = it.kind === 'base' ? 'Cast on' : `Action ${it.n}${it.kind === 'culprit' ? ' · the snag' : it.kind === 'read' ? ' · a read' : ''}`;
  const what = it.kind === 'base' ? 'the starting state, saved as a checkpoint' : it.title, max = Math.floor(p.tickerW / 9.6);
  p.tkW.textContent = what.length > max ? what.slice(0, max - 1) + '…' : what;
}
// The night's sweater (lgm/knit.py, GET /api/public/nights/<run>/knit.svg|knit.png, share page /nights/<run>):
// the desk serves it for its public nights only (the featured one and the committed receipts), never in the static replay.
function renderSweater(r) {
  const id = r?.id || '', show = !staticMode && /^run-[a-z0-9]{6,40}$/.test(id) && (id === pub?.featured?.id || !!nightOf(id));
  $('sweater-links').classList.toggle('hidden', !show);
  if (!show) return;
  for (const [key, file] of [['svg', 'knit.svg'], ['png', 'knit.png']]) { const a = $('sweater-' + key); a.href = `api/public/nights/${id}/${file}`; a.download = `${id}-sweater.${key}`; }
  $('sweater-share').href = `nights/${id}`;
}
function renderWalk(r) {
  const art = $('walk-art'); walk.tl?.kill(); walk.st?.kill(); walk.tl = walk.st = null; walk.shown = -1; walk.sewn = 0; walk.jingled = false;
  $('pop').classList.add('hidden');
  $('caption').classList.toggle('unpicked', !r?.actions?.length);
  if (!r?.actions?.length) { art.replaceChildren(el('p', 'note', 'This desk has no recorded night to draw. The nights below are from the committed receipts.')); walk.model = null; return; }
  const m = walk.model = walkModel(r), g = walkGeometry(m), n = names(r), S = Stitch.sv, ci = m.culpritIndex;
  const s = S('svg', {viewBox: `0 0 ${g.W} ${g.H}`, class: 'walk-svg', role: 'group', 'aria-label': `Last night's ${r.actions.length} agent actions, one stitch each. Arrow keys move between stitches.`});
  s.append(S('path', {d: `M4 ${g.ROW} H${g.W - 4}`, class: 'w-row'}));
  const bands = m.halves.map(h => { const x1 = g.xs[h.lo] - g.gap * 0.5, x2 = g.xs[h.hi] + g.gap * 0.5; const b = S('rect', {x: x1.toFixed(1), y: g.ROW - 30, width: Math.max(8, x2 - x1).toFixed(1), height: 60, rx: 3, class: 'w-band'}); s.append(b); return b; });
  // fork threads and lab frames
  const forks = [], labs = [], forkLayer = S('g', {class: 'w-forks'}), labLayer = S('g', {class: 'w-labs'});
  // a lab's patch is drawn only when it is sewn in: nothing stands on the cloth for a lab not yet used
  const tiles = labTiles(m, g);
  s.append(forkLayer, labLayer);
  m.labs.forEach((b, k) => {
    const {x: lx, y: ly, d, chain} = tiles[k];
    forks.push(Stitch.maskedPath(forkLayer, d, 'w-fork' + (chain ? ' chain' : ''), !Stitch.motion()));
    const [t1, t2, tone] = labWords(b, n), lab = S('g', {class: 'w-lab ' + tone}); lab.dataset.kind = b.kind;
    // a woven label sewn on the cloth, like the two checks: its shadow, the tape with its weave, and a running
    // stitch down each end; each hangs a little askew, as a hand-sewn label does
    const tape = (cls, dy = 0) => S('rect', {x: lx.toFixed(1), y: ly + dy, width: g.labW.toFixed(1), height: g.labH, rx: 1.5, class: cls});
    const end = ex => S('path', {d: `M${ex.toFixed(1)} ${ly + 6} V${ly + g.labH - 6}`, class: 'lab-run'});
    const sewn = S('g', {transform: `rotate(${[-0.9, 0.7, -0.4, 1][k % 4]} ${(lx + g.labW / 2).toFixed(1)} ${ly + g.labH / 2})`}); // the tween moves the outer group
    lab.append(S('title', {}, `${t1}: ${t2}. ${b.lab}`), sewn);
    sewn.append(tape('lab-shade', 2), tape('lab-patch'), tape('lab-weave'), end(lx + 7), end(lx + g.labW - 7), S('text', {x: (lx + 14).toFixed(1), y: ly + (narrow() ? 20 : 24)}, fit(t1, g.labW - 22)), S('text', {x: (lx + 14).toFixed(1), y: ly + g.labH - (narrow() ? 12 : 16), class: 'w-lab-sub'}, fit(t2, g.labW - 22)));
    labLayer.append(lab); labs.push(lab);
  });
  // the stitches: real buttons inside the drawing, with roving focus
  const threads = [], nums = [];
  const every = g.gap < 24 ? 2 : 1;
  m.items.forEach((it, i) => {
    const x = g.xs[i], grp = S('g', {class: 'w-st ' + it.kind, role: 'button', tabindex: i ? -1 : 0, 'aria-label': stitchLabel(it, n), 'data-i': i});
    grp.append(S('rect', {x: (x - g.gap / 2).toFixed(1), y: g.ROW - 22, width: g.gap.toFixed(1), height: 44, class: 'st-hit'}), S('rect', {x: (x - g.gap / 2 + 2).toFixed(1), y: g.ROW - 20, width: (g.gap - 4).toFixed(1), height: 40, rx: 4, class: 'st-ring'}));
    const th = S('path', {d: straightD(x, g.ROW, it.kind === 'read' ? g.len * 0.6 : g.len), class: 'st-thread', pathLength: 1}); grp.append(th); threads.push(th);
    s.append(grp);
    if (i % every === 0 || it.kind === 'culprit') { const t = S('text', {x: x.toFixed(1), y: g.ROW - 30, class: 'w-num' + (it.kind === 'culprit' ? ' hot' : '')}, it.n); s.append(t); nums.push(t); }
    grp.addEventListener('mouseenter', () => pop(it, grp)); grp.addEventListener('focus', () => pop(it, grp));
    grp.addEventListener('mouseleave', () => $('pop').classList.add('hidden')); grp.addEventListener('blur', () => $('pop').classList.add('hidden'));
    grp.addEventListener('click', () => pin(it)); grp.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pin(it); } });
  });
  // the culprit: ladder, pulse frame, gold re-stitch (only when applied) or the reason it stays undone
  let ladder = [], pulse = null, gold = null, needle = null, why = null;
  if (ci >= 0) {
    const x = g.xs[ci];
    ladder = [0, 1, 2, 3].map(k => { const l = S('line', {x1: x - 6, x2: x + 6, y1: g.ROW + 18 + k * 10, y2: g.ROW + 19 + k * 10, class: 'w-ladder'}); s.append(l); return l; });
    pulse = S('rect', {x: (x - g.gap / 2 - 4).toFixed(1), y: g.ROW - 26, width: (g.gap + 8).toFixed(1), height: 90, rx: 6, class: 'w-pulse'}); s.append(pulse);
    if (m.applied && m.darn) {
      gold = Stitch.maskedPath(s, straightD(x, g.ROW, g.len), 'w-gold', !Stitch.motion());
      needle = S('path', {d: 'M0 -2 L22 0 L0 2 Z M2 0 h-5', class: 'w-needle gold', opacity: 0, transform: `translate(${(x - g.len / 2 - 24).toFixed(1)} ${g.ROW - 10})`}); s.append(needle);
    } else {
      const wx = Math.min(Math.max(x - 20, 8), g.W - 240);
      why = S('text', {x: wx.toFixed(1), y: g.ROW + 74, class: 'w-why'}, fit(notRepairedWhy(r), g.W - wx - 8)); s.append(why);
    }
  }
  // the action log under the row: what the agent did, one line per stitch as it is sewn (fades when the labs arrive)
  const ticker = S('g', {class: 'w-ticker', 'aria-hidden': 'true'}), ty = g.ROW + (narrow() ? 58 : 62);
  const tkN = S('text', {x: 14, y: ty, class: 'w-tk-n'}), tkW = S('text', {x: 14, y: ty + 26, class: 'w-tk-what'});
  ticker.append(tkN, tkW); s.append(ticker);
  art.replaceChildren(s);
  s.addEventListener('keydown', e => {
    const all = [...s.querySelectorAll('.w-st')], i = all.indexOf(document.activeElement);
    const to = {ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: all.length - 1}[e.key];
    if (i < 0 || to === undefined) return;
    e.preventDefault(); const next = all[Math.max(0, Math.min(all.length - 1, to))];
    all.forEach(b => b.setAttribute('tabindex', '-1')); next.setAttribute('tabindex', '0'); next.focus();
  });
  walk.beats = walkBeats(r, m);
  $('steps').replaceChildren(...walk.beats.map(b => el('li', '', b.caption)));
  const parts = {threads, nums, bands, forks, labs, ladder, pulse, gold, needle, why, ticker, tkN, tkW, tickerW: g.W - 28, curl: ci >= 0 ? curlD(g.xs[ci], g.ROW, g.len) : '', straight: ci >= 0 ? straightD(g.xs[ci], g.ROW, g.len) : ''};
  buildWalkTimeline(r, m, parts);
}
// Side state of the walk (caption, checks, care label) follows the beat, in both scroll directions.
function walkState(r, beat) {
  if (beat === walk.shown) return;
  walk.shown = beat;
  const key = walk.beats[beat]?.key, idx = k => walk.beats.findIndex(b => b.key === k), past = k => idx(k) >= 0 && beat >= idx(k);
  text('caption', walk.beats[beat]?.caption || '');
  [...$('steps').children].forEach((li, i) => { li.classList.toggle('done', i < beat); li.classList.toggle('now', i === beat); });
  const checks = finalChecks(r);
  // the checks show their result from the beat that says they ran: the mend ("then both checks ran again") or the end
  if ((past('mend') || past('end')) && checks) { bauble('a', checks.a?.passed, checks.a?.passed ? '✓ passes' : '✗ fails'); bauble('b', checks.b?.passed, checks.b?.passed ? '✓ back' : '✗ broken'); }
  else if (past('snag')) { bauble('a', undefined, 'not run yet'); bauble('b', false, '✗ broken'); }
  else { bauble('a', undefined, 'not run yet'); bauble('b', undefined, 'not run yet'); }
  $('care').classList.toggle('hidden', !past('end') && key !== 'why');
  $('stamp').classList.toggle('hidden', !$('stamp').dataset.has || !past('mend') || (narrow() && past('end')));
  if (key === 'end' && checks?.a?.passed && checks?.b?.passed) tone('carol');
  // ugly sweater mode (src/ugly.ts): sleigh bells once each time the walk crosses the snag, even when a fast scroll skips its beat
  if (past('snag') && !walk.jingled && document.documentElement.dataset.ugly === 'on') tone('jingle');
  walk.jingled = past('snag');
}
function buildWalkTimeline(r, m, p) {
  const gs = Stitch.motion(), beats = walk.beats, at = {};
  if (!gs || !ScrollTrigger) { finishWalk(p); walkState(r, beats.length - 1); return; }
  const tl = gs.timeline({paused: true});
  let t = 0; const mark = key => { if (beats.some(b => b.key === key)) at[key] = t; };
  mark('sew');
  tl.set(p.threads, {strokeDasharray: '1 1', strokeDashoffset: 1}, 0).set(p.nums, {opacity: 0}, 0).set(p.labs, {opacity: 0, y: 10}, 0).set([...p.ladder, p.pulse].filter(Boolean), {opacity: 0}, 0);
  p.threads.forEach((th, i) => { tl.to(th, {strokeDashoffset: 0, duration: 0.18, ease: 'none'}, t + i * 0.12); });
  tl.to(p.nums, {opacity: 1, duration: 0.2, stagger: 0.12}, t); t += p.threads.length * 0.12 + 0.3;
  if (m.culpritIndex >= 0) {
    mark('snag');
    const th = p.threads[m.culpritIndex];
    tl.to(th, {attr: {d: p.curl}, duration: 0.6, ease: 'power2.inOut'}, t).to(p.ladder, {opacity: 1, duration: 0.15, stagger: 0.15}, t + 0.3); t += 1.1;
  }
  // Each lab is sewn in at the beat that used it: bisect and replay labs first, rewinds with the rewinds, repairs last.
  const sewLabs = kinds => {
    const ks = p.labs.map((l, k) => kinds.includes(l.dataset.kind) ? k : -1).filter(k => k >= 0);
    ks.forEach((k, i) => Stitch.sewTween(tl, p.forks[k].mask, t + i * 0.12, 900));
    if (ks.length) tl.to(ks.map(k => p.labs[k]), {opacity: 1, y: 0, duration: 0.35, stagger: 0.12}, t + 0.3);
    return ks.length ? 0.6 + ks.length * 0.12 : 0;
  };
  if (p.forks.length) { mark('forks'); tl.to(p.ticker, {opacity: 0, duration: 0.3}, t); t += sewLabs(['bisect', 'replay']); }
  else tl.to(p.ticker, {opacity: 0, duration: 0.3}, t);
  if (p.bands.length) { mark('bisect'); p.bands.forEach((b, i) => { tl.to(b, {opacity: 0.55, duration: 0.25}, t); if (i + 1 < p.bands.length) tl.to(b, {opacity: 0, duration: 0.25}, t + 0.45); t += 0.5; }); t += 0.2; }
  if (m.rewinds.length) { mark('rewind'); t += Math.max(0.8, sewLabs(['rewind'])); }
  if (p.pulse) { mark('pulse'); tl.fromTo(p.pulse, {opacity: 0, scale: 1.18, transformOrigin: '50% 30%'}, {opacity: 1, scale: 1, duration: 0.35, ease: 'power2.out'}, t).to(p.pulse, {opacity: 0.35, duration: 0.4}, t + 0.4); t += 0.9; }
  const repairs = m.rewinds.length ? ['repair'] : ['repair', 'rewind'];
  if (p.gold) {
    mark('mend'); t += sewLabs(repairs);
    const th = p.threads[m.culpritIndex], len = walkGeometry(m).len;
    tl.to(th, {opacity: 0, duration: 0.3}, t).to(p.ladder, {opacity: 0, duration: 0.3}, t);
    Stitch.sewTween(tl, p.gold.mask, t, 60);
    tl.set(p.needle, {opacity: 1}, t).to(p.needle, {x: `+=${len + 24}`, duration: Math.max(0.15, p.gold.len / 60), ease: 'none'}, t).to(p.needle, {opacity: 0, duration: 0.2}, '>');
    t += p.gold.len / 60 + 0.4;
  } else if (p.why) { mark('why'); t += sewLabs(repairs); tl.fromTo(p.why, {opacity: 0}, {opacity: 1, duration: 0.4}, t); t += 0.8; }
  if (!p.gold && !p.why) t += sewLabs(repairs);
  mark('end'); t += 0.6; tl.to({}, {duration: 0.4}, t);
  const starts = beats.map(b => at[b.key] ?? 0);
  const update = () => { const now = tl.time(); let beat = 0; starts.forEach((s, i) => { if (now >= s) beat = i; }); walkState(r, beat); const sewn = p.threads.filter(th => +gs.getProperty(th, 'strokeDashoffset') < 0.5).length; if (sewn > walk.sewn) tone('click'); walk.sewn = sewn; tickerShow(p, Math.max(0, sewn - 1)); };
  tl.eventCallback('onUpdate', update);
  walk.tl = tl;
  walk.st = ScrollTrigger.create({trigger: '#walk-stage', start: () => `top ${narrow() ? 64 : Math.max(80, Math.round((innerHeight - $('walk-stage').offsetHeight) / 2))}px`, end: `+=${narrow() ? 1500 : 2000}`, pin: true, scrub: 0.6, animation: tl, anticipatePin: 1, onRefresh: update}); // a refresh (a section below growing) moves tl silently
  update();
}
// Final state without motion: everything drawn, the curl left undone unless the receipt says applied.
function finishWalk(p) {
  const ci = walk.model?.culpritIndex ?? -1;
  p.threads.forEach(th => { th.style.strokeDashoffset = '0'; });
  if (ci >= 0) { p.threads[ci].setAttribute('d', p.gold ? p.straight : p.curl); if (p.gold) p.threads[ci].style.opacity = '0'; }
  p.ladder.forEach(l => { l.style.opacity = p.gold ? '0' : '1'; });
  if (p.pulse) p.pulse.style.opacity = '0.35';
  if (p.bands.length) p.bands.at(-1).style.opacity = '0.55';
  p.forks.forEach(f => { f.mask.style.strokeDashoffset = '0'; }); p.labs.forEach(l => { l.style.opacity = '1'; });
  if (p.needle) p.needle.style.opacity = '0';
  p.ticker.style.opacity = '0';
}
// Play the walk without scrolling by hand: scroll through the pinned stretch at a steady pace.
function playWalk() {
  if (!walk.st) { $('walk').scrollIntoView({behavior: reduced() ? 'auto' : 'smooth'}); return; }
  if (lenis?.smooth()) { lenis.scrollTo(walk.st.start, {immediate: true}); requestAnimationFrame(() => lenis.scrollTo(walk.st.end, {duration: 11, easing: x => x})); return; }
  // Touch screens scroll natively (no smooth scroller): step the page through the same stretch; a touch or wheel hands it back.
  const from = walk.st.start, to = walk.st.end, t0 = performance.now();
  let raf = 0;
  const stop = () => { cancelAnimationFrame(raf); removeEventListener('touchstart', stop); removeEventListener('wheel', stop); };
  const step = now => { const k = Math.min(1, (now - t0) / 11000); scrollTo(0, from + (to - from) * k); if (k < 1) raf = requestAnimationFrame(step); else stop(); };
  addEventListener('touchstart', stop, {passive: true}); addEventListener('wheel', stop, {passive: true});
  scrollTo(0, from); raf = requestAnimationFrame(step);
}
function pop(s, anchor) {
  const p = $('pop'); p.replaceChildren();
  const a = s.action;
  p.append(el('strong', '', s.kind === 'base' ? 'Cast on · starting state' : `Action ${s.n} · ${label(a.input.kind)}`));
  if (a) p.append(el('span', '', s.title), el('code', '', a.input.command || a.input.path || ''));
  const labs = walk.model?.probes.filter(x => x.role === 'replay' ? s.kind === 'culprit' : x.checkpoint === s.checkpoint) || [];
  if (labs.length) p.append(el('span', '', 'Labs: ' + labs.map(x => `#${x.order} ${x.passed ? '✓' : '✗'} ${roleWords(x.role)}`).join(' · ')));
  p.append(el('span', '', 'Checkpoint: ' + (s.checkpoint || 'none (reads are not checkpointed)')));
  if (s.obs) p.append(el('span', '', `Check ${s.obs.check.id}: ${names(run).it} ${s.obs.check.passed ? 'works ✓' : 'broken ✗'}`));
  if (a?.guard) p.append(el('span', '', 'Guard: ' + a.guard.decision));
  if (s.obs?.isolation) p.append(el('span', '', 'Egress: ' + (s.obs.isolation.host_egress_verified ? 'deny-all verified on the lab' : s.obs.isolation.note || 'not verified')));
  if (a?.started_at) p.append(el('span', '', 'At ' + ftClock(a.started_at)));
  const box = $('walk-stage').getBoundingClientRect(), r = anchor.getBoundingClientRect();
  p.style.left = Math.max(8, Math.min(r.left - box.left, box.width - 348)) + 'px';
  p.style.top = (r.bottom - box.top + 10) + 'px';
  p.classList.remove('hidden');
}
function pin(s) {
  text('action-detail', pretty({action: s.action, observation: s.obs}) + (s.action?.diffs?.length ? '\n\nFILE DIFFS\n' + s.action.diffs.map(d => d.preview).join('\n') : ''));
  $('selected').classList.remove('hidden');
}
function bauble(key, passed, words) {
  $('bauble-' + key).className = 'bauble' + (passed === undefined ? '' : passed ? ' pass' : ' fail');
  text('check-' + key, words);
}
$('replay').onclick = playWalk;
$('watch-night').onclick = e => { e.preventDefault(); playWalk(); };

function renderTags(r) {
  $('tags').replaceChildren(...fixesOf(r).map(f => {
    const applied = f.p.status === 'applied' && r.application?.status === 'applied';
    const broken = f.checks && !f.checks.b?.passed, state = applied ? ' · applied' : f.p.status === 'superseded' ? ' · superseded by a retest' : '';
    return el('li', f.lgm ? 'tag darn-tag' + (applied ? ' gold' : broken ? ' bad' : '') : 'tag', `${f.name}: ${outcome(f)}${state}`);
  }));
}

// ---------- the fork tree: every lab forked off the bench, read only from the run's own record ----------
// fork-tree-model:start
function forkTreeOf(r) {
  const inv = r?.investigation || {}, culprit = culpritOf(r), probes = probesOf(r);
  const lab = iso => iso?.lab || (iso?.kind === 'simulation' ? 'local simulation, no Sprite' : 'lab name not recorded');
  const two = c => ({a: c?.a?.passed, b: c?.b?.passed});
  const trunk = [{n: '0', label: 'Baseline', checkpoint: r?.states?.[0]?.checkpoint || '', at: r?.created_at, kind: 'base'},
    ...(r?.actions || []).map(a => ({n: String(a.number), label: 'Action ' + a.number, checkpoint: a.checkpoint || '', at: a.started_at, kind: a.id === culprit?.id ? 'culprit' : a.status !== 'complete' ? 'failed' : a.checkpoint ? 'saved' : 'read', input: a.input}))];
  const obs = new Map((inv.observed || []).map(o => [o.checkpoint, o])), groups = new Map(), branches = [];
  for (const p of probes.filter(p => p.role !== 'replay')) {
    if (!groups.has(p.checkpoint)) { const o = obs.get(p.checkpoint); groups.set(p.checkpoint, {kind: 'bisect', from: p.checkpoint, lab: lab(o?.isolation), at: o?.check?.created_at, probes: []}); branches.push(groups.get(p.checkpoint)); }
    groups.get(p.checkpoint).probes.push(p);
  }
  const t = (inv.transitions || []).find(x => x.status === 'reproduced');
  if (t?.replay) branches.push({kind: 'replay', from: t.replay.checkpoint, lab: lab(t.replay.isolation), at: t.replay.check?.created_at, probes: probes.filter(p => p.role === 'replay'), passed: t.replay.check?.passed, culprit: culprit ? String(culprit.number) : ''});
  for (const p of r?.proposals || []) {
    if (isRewind(p)) { branches.push({kind: 'rewind', name: rewindName(p), from: p.proposal?.checkpoint || '', lab: lab(p.isolation), at: p.checks?.a?.created_at || p.created_at, checks: two(p.checks), status: p.status}); continue; }
    const tries = p.verification || [];
    tries.forEach((v, i) => branches.push({kind: 'repair', name: REPAIRS[p.proposal?.op] || 'LGM: ' + label(p.proposal?.op), op: p.proposal?.op, from: 'end', lab: lab(v.isolation), at: v.checks?.a?.created_at || p.created_at, checks: two(v.checks), passed: v.passed === true, attempt: i + 1, of: tries.length, status: p.status, retest: (r.proposals || []).some(q => q.superseded_by === p.id), applied: r.application?.status === 'applied' && r.application.proposal_id === p.id}));
  }
  const app = r?.application?.status === 'applied' ? {at: r.application.started_at, before: r.application.before_checkpoint, after: r.final_checkpoint, checks: two(r.application.verification?.checks), op: (r.proposals || []).find(p => p.id === r.application.proposal_id)?.proposal?.op} : null;
  const ss = r?.night?.second_session;
  const next = ss ? {run: ss.run_id, checks: ss.final_checks || {}, actions: (ss.actions || []).map(a => ({n: String(a.n), at: a.at, kind: a.kind, what: a.what, blocked: a.status === 'blocked' || a.guard === 'block', reason: a.guard_reason}))}
    : r?.next_session?.decision ? {guard: {decision: r.next_session.decision, reason: r.next_session.reason, at: r.next_session.refreshed_at}} : null;
  const isos = [...(inv.observed || []).map(o => o.isolation), t?.replay?.isolation, ...(r?.proposals || []).flatMap(p => [p.isolation, ...(p.verification || []).map(v => v.isolation)])].filter(Boolean);
  const named = new Set(branches.map(b => b.lab));
  const unplaced = Object.keys(r?.night?.sprites_deleted || {}).filter(s => s !== r.night.workbench && !named.has(s));
  return {trunk, culprit: culprit ? String(culprit.number) : '', end: {checkpoint: r?.final_checkpoint, at: r?.verdict?.at, checks: two(r?.final_checks)}, branches, app, next, unplaced, egress: isos.length > 0 && isos.every(i => i.host_egress_verified === true), workbench: r?.night?.workbench || r?.machine || ''};
}
// fork-tree-model:end
const sv = Stitch.sv;
const FT_CLOCK = new Intl.DateTimeFormat('en-GB', {timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false});
const ftClock = d => { const t = new Date(d); return d && !isNaN(t) ? FT_CLOCK.format(t) + ' IST' : 'time not recorded'; };
const tick = v => v === undefined ? '?' : v ? '✓' : '✗';
const tail = p => { const s = String(p || '').split('/'); return s.length > 2 ? '…/' + s.slice(-2).join('/') : String(p || ''); };
const ROLE_SHORT = {bisect: 'halve', confirm_good: 'confirm good', confirm_bad: 'confirm bad', replay: 'replay'};
const widthOf = (s, px, bold) => s.length * px * (bold ? 0.6 : 0.54); // first-pass estimate only; renderForkTree re-lays out to the measured width
// Work below the fold waits until it is near the screen, so the first paint is not held up by it.
// margin: one length (above and below the screen), or a full rootMargin ('0px 0px -12% 0px' = 88% down the screen).
function whenNear(el, fn, margin = '600px') {
  if (!el || !window.IntersectionObserver) { fn(); return; }
  const io = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) { io.disconnect(); fn(); } }, {rootMargin: margin.includes(' ') ? margin : `${margin} 0px`});
  io.observe(el);
}
// The fork tree is drawn twice (estimate, then measured), so it is built only once the walk's end is near.
let treeRun = null, treeNear = false;
function showForkTree(r) {
  treeRun = r;
  if (treeNear) { renderForkTree(r); return; }
  if (showForkTree.waiting) return;
  showForkTree.waiting = true;
  whenNear(document.querySelector('.walk-after'), () => { treeNear = true; renderForkTree(treeRun); ScrollTrigger?.refresh(); });
}
// compact: numbered beads and a word list (phones, and any screen too narrow for the full drawing).
function renderForkTree(r, fitW = 0, compact = narrow()) {
  const box = $('forktree');
  $('to-tree').classList.toggle('hidden', !r?.actions?.length);
  if (!r?.actions?.length) { box.classList.add('hidden'); return; }
  const m = forkTreeOf(r), n = names(r), tag = nightTag(r, isLive() && r.id === pub?.featured?.id);
  text('ft-tag', tag); $('ft-tag').classList.toggle('live', tag.startsWith('REAL'));
  const labs = m.branches.length;
  text('ft-sub', `${m.trunk.length - 1} actions on the bench${m.workbench ? ' (' + m.workbench + ')' : ''}, one stitch each. ${labs} lab ${labs === 1 ? 'copy was' : 'copies were'} forked from saved checkpoints${m.egress ? ', each with the network denied (verified on every lab),' : ' (local copies, no network sandbox),'} and tested with both checks. Times are IST.${tag.includes('SAMPLE') ? ' SAMPLE: a scripted local night, not a real incident.' : ''}`);
  box.classList.remove('hidden');
  // layout: the bench strand runs left to right; each lab hangs off its checkpoint on its own row.
  // Compact, the drawing has numbered beads and no words, and every row's words are in a list under it.
  const phone = compact, TY = phone ? 84 : 104, X0 = phone ? 16 : 40, ROW0 = phone ? 190 : 280, GAP = phone ? 52 : 64;
  const xs = []; let x = X0;
  m.trunk.forEach((s, i) => { if (i) x += s.kind === 'read' ? (phone ? 10 : 17) : (phone ? 21 : 36); xs.push(x); });
  const xEnd = x + (phone ? 28 : 50), LABX = xEnd + (phone ? 52 : 54), TX = LABX + 70;
  const at = ck => ck === 'end' ? xEnd : xs[m.trunk.findIndex(s => s.checkpoint && s.checkpoint === ck)] ?? xEnd;
  const fromName = ck => ck === 'end' ? 'end of night' : m.trunk.find(s => s.checkpoint && s.checkpoint === ck)?.label || ck;
  const rows = m.branches.map(b => {
    const title = b.kind === 'bisect' ? `Bisect at ${fromName(b.from)}: ` + b.probes.map(p => `#${p.order} ${ROLE_SHORT[p.role] || label(p.role)} ${tick(p.passed)}`).join(' · ')
      : b.kind === 'replay' ? `Replay action ${b.culprit} on ${fromName(b.from)}: ${b.probes.map(p => '#' + p.order).join(' ')} ${n.it} ${b.passed ? 'works ✓' : 'breaks ✗'}${b.passed ? '' : ' → culprit'}`
      : b.kind === 'rewind' ? `${b.name}: ${label(b.status)}`
      : `${b.name.replace(/^LGM repair: /, 'Repair: ')}, try ${b.attempt}/${b.of}: ${b.applied && b.passed ? (b.attempt === b.of ? 'applied' : 'verified') : label(b.status)}`;
    const checks = b.kind === 'bisect' || b.kind === 'replay' ? '' : `${n.a} ${tick(b.checks.a)} · ${n.it} ${tick(b.checks.b)} · `;
    const detail = `${checks}${b.lab} · from ${fromName(b.from)} · ${ftClock(b.at)}`;
    const cells = b.kind === 'bisect' ? b.probes.map(p => [p.passed, '#' + p.order]) : b.kind === 'replay' ? [[b.passed, '#' + (b.probes[0]?.order ?? '')]] : [[b.checks.a, 'T'], [b.checks.b, 'B']];
    const result = b.kind === 'bisect' ? b.probes.map(p => `#${p.order} ${roleWords(p.role)}: ${n.it} ${p.passed ? 'works ✓' : 'broken ✗'}`).join('; ')
      : b.kind === 'replay' ? `${n.it} ${b.passed ? 'works ✓' : 'broken ✗'}` : `${n.a} ${tick(b.checks.a)} · ${n.it} ${tick(b.checks.b)} · ${label(b.status)}`;
    // gold only for the try that was applied; red only where the bystander stayed broken (as on the walk)
    const tone = b.applied && b.passed && b.attempt === b.of ? ' gold' : (b.kind === 'rewind' || b.kind === 'repair') && b.checks.b === false ? ' bad' : '';
    return {b, title, detail, cells, result, tone};
  });
  const textW = phone ? 0 : fitW || Math.max(300, ...rows.map(w => Math.max(widthOf(w.title, 15, true), widthOf(w.detail, 14))));
  const cellsW = Math.max(1, ...rows.map(w => w.cells.length)) * 34;
  const XM = phone ? Math.ceil(LABX + cellsW + 16) : Math.ceil(TX + textW + 28), nextActs = phone ? [] : m.next?.actions || [];
  const NX = XM + 40, W = phone ? XM + 22 : Math.ceil(Math.max(NX + Math.max(nextActs.length - 1, 0) * 16 + 40, XM + 120));
  const H = ROW0 + Math.max(rows.length - 1, 0) * GAP + 50;
  const s = sv('svg', {viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: 'ft-svg', role: 'img', 'aria-labelledby': 'ft-svg-title'});
  const c = m.trunk.find(t => t.kind === 'culprit');
  const summary = `Fork tree of ${r.id}. The bench strand has ${m.trunk.length - 1} actions${c ? ', action ' + c.n + ' is the culprit' : ''}. ${rows.length} labs hang off it: ${rows.map(w => w.title).join('; ')}.${m.app ? ' The repair was applied back on the bench at ' + ftClock(m.app.at) + '.' : ''}${m.next?.actions?.some(a => a.blocked) ? ' In the next session the guard blocked the repeat.' : m.next?.guard ? ' Next session guard: ' + m.next.guard.decision + '.' : ''} The same nodes are listed in the table below.`;
  s.append(sv('title', {id: 'ft-svg-title'}, summary));
  const strand = (d, cls) => { const g = sv('g', {class: 'ft-strand ' + cls}); g.append(sv('path', {d, class: 'ft-case'}), sv('path', {d, class: 'ft-yarn'}), sv('path', {d, class: 'ft-twist'})); return g; };
  const words = (x, y, str, cls, anchor = 'start') => sv('text', {x, y, class: cls, 'text-anchor': anchor}, str);
  const lastX = nextActs.length ? NX + (nextActs.length - 1) * 16 + 18 : XM + 30;
  s.append(strand(`M${X0 - 26} ${TY} H${lastX}`, 'bench'));
  const fromCount = new Map(), fromSeen = new Map();
  rows.forEach(w => fromCount.set(w.b.from, (fromCount.get(w.b.from) || 0) + 1));
  const lanes = sv('g', {class: 'ft-lanes'});
  rows.forEach((w, k) => {
    const y = ROW0 + k * GAP, i = fromSeen.get(w.b.from) || 0; fromSeen.set(w.b.from, i + 1);
    const sx = at(w.b.from) + (i - (fromCount.get(w.b.from) - 1) / 2) * 9;
    const g = sv('g', {class: 'ft-row'});
    g.append(sv('title', {}, `${w.title}. ${w.detail}. Checkpoint: ${w.b.from === 'end' ? 'end-of-night state' : w.b.from}`));
    g.append(strand(`M${sx} ${TY + 10} V${y - 24} Q${sx} ${y} ${sx + 24} ${y} H${LABX - 18}`, w.b.kind));
    if (w.tone === ' gold') g.append(strand(`M${LABX + w.cells.length * 34 - 10} ${y} H${XM - 22} Q${XM} ${y} ${XM} ${y - 22} V${TY + 16}`, 'darn'));
    w.cells.forEach(([pass, tag], j) => {
      const cx = LABX + j * 34;
      g.append(sv('rect', {x: cx - 15, y: y - 15, width: 30, height: 30, rx: 5, class: 'ft-sw ' + (pass === undefined ? 'unk' : pass ? 'pass' : 'fail')}));
      g.append(words(cx, y + 6, tick(pass), 'ft-glyph', 'middle'), words(cx, y - 20, tag, 'ft-cell', 'middle'));
    });
    if (phone) { g.append(sv('circle', {cx: LABX - 26, cy: y, r: 10, class: 'ft-bead' + w.tone}), words(LABX - 26, y + 5, String(k + 1), 'ft-bead-n', 'middle')); }
    else g.append(words(TX, y - 9, w.title, 'ft-title' + w.tone), words(TX, y + 22, w.detail, 'ft-detail'));
    lanes.append(g);
  });
  s.append(lanes);
  m.trunk.forEach((t, i) => {
    const g = sv('g', {class: 'ft-stitch ' + t.kind, transform: `translate(${xs[i]} ${TY})`});
    g.append(sv('title', {}, `${t.label}${t.checkpoint ? ' · ' + t.checkpoint : ' · a read, no checkpoint'} · ${ftClock(t.at)}`));
    const k = t.kind === 'read' ? 0.62 : 1;
    g.append(sv('path', {d: `M0 ${12 * k} C${-4 * k} ${-2 * k} ${-14 * k} ${-6 * k} ${-12 * k} ${-14 * k} C${-6 * k} ${-14 * k} ${-1 * k} ${-6 * k} 0 ${12 * k}Z M0 ${12 * k} C${4 * k} ${-2 * k} ${14 * k} ${-6 * k} ${12 * k} ${-14 * k} C${6 * k} ${-14 * k} ${1 * k} ${-6 * k} 0 ${12 * k}Z`, class: 'ft-v'}));
    if (t.kind === 'culprit') g.append(sv('path', {d: 'M-4 12 C-16 22 -4 30 -18 40 S-10 54 -24 60', class: 'ft-tail'}));
    if (t.kind !== 'read' || i === 0) g.append(words(0, -26, t.n, 'ft-num' + (t.kind === 'culprit' ? ' hot' : ''), 'middle'));
    s.append(g);
  });
  const callout = c ? `✗ ${c.label} ${c.input?.kind === 'write_file' ? 'overwrote' : c.input?.kind === 'delete_file' ? 'deleted' : 'ran'} ${tail(c.input?.path || c.input?.command)} · ${ftClock(c.at)}` : '';
  if (c && !phone) s.append(words(Math.max(xs[m.trunk.indexOf(c)] - 16, X0 + 190), 34, callout, 'ft-callout'));
  if (c && phone) s.append(words(X0 - 8, 30, `✗ ${c.label} · ${ftClock(c.at)}`, 'ft-callout'));
  if (!phone) s.append(words(X0 - 8, 34, `cast on ${ftClock(m.trunk[0].at)}`, 'ft-label', 'start'));
  const e = sv('g', {class: 'ft-end'}); e.append(sv('title', {}, `End of night: ${n.a} ${tick(m.end.checks.a)}, ${n.it} ${tick(m.end.checks.b)} · ${ftClock(m.end.at)}`));
  e.append(sv('circle', {cx: xEnd, cy: TY, r: 13, class: 'ft-endnode'}), words(xEnd, TY + 5, m.end.checks.b === false ? '✗' : '✓', 'ft-glyph', 'middle'));
  const endWords = `end of night: ${n.a} ${tick(m.end.checks.a)} · ${n.it} ${tick(m.end.checks.b)} · ${ftClock(m.end.at)}`;
  if (!phone) e.append(words(xEnd - 14, TY - 26, endWords, 'ft-label'));
  s.append(e);
  const info = [];
  if (m.app) {
    const d = sv('g', {class: 'ft-apply'}); d.append(sv('title', {}, `Repair applied over ${m.app.before} → ${m.app.after}`));
    d.append(sv('circle', {cx: XM, cy: TY, r: 17, class: 'ft-darnnode'}), sv('path', {d: `M${XM - 11} ${TY - 5} H${XM + 11} M${XM - 11} ${TY + 1} H${XM + 11} M${XM - 11} ${TY + 7} H${XM + 11} M${XM - 5} ${TY - 12} V${TY + 12} M${XM + 3} ${TY - 12} V${TY + 12}`, class: 'ft-hatch'}));
    d.append(words(XM + 12, TY - 26, 'REPAIRED', 'ft-num gold', 'end'));
    s.append(d);
    info.push([`${tick(m.app.checks.a)}${tick(m.app.checks.b)} ${label(m.app.op)} applied on the bench · ${ftClock(m.app.at)}`, 'ft-title gold'], [`${short(m.app.before)} → ${short(m.app.after)} · ${n.a} ${tick(m.app.checks.a)} · ${n.it} ${tick(m.app.checks.b)}`, 'ft-detail']);
  }
  if (nextActs.length) {
    s.append(words(NX - 8, TY - 26, 'NEXT SESSION', 'ft-num hot', 'start'));
    nextActs.forEach((a, i) => {
      const g = sv('g', {class: 'ft-stitch ' + (a.blocked ? 'blocked' : 'next'), transform: `translate(${NX + i * 16} ${TY})`});
      g.append(sv('title', {}, `Next session ${m.next.run}, action ${a.n} · ${label(a.kind)} ${a.what || ''} · ${a.blocked ? 'BLOCKED: ' + (a.reason || '') : 'allowed'} · ${ftClock(a.at)}`));
      g.append(a.blocked ? sv('polygon', {points: '-6,-14 6,-14 14,-6 14,6 6,14 -6,14 -14,6 -14,-6', class: 'ft-stop'}) : sv('circle', {r: 6, class: 'ft-dot'}));
      if (a.blocked) g.append(words(0, 5, '✗', 'ft-glyph', 'middle'), words(0, 34, a.n, 'ft-num hot', 'middle'));
      s.append(g);
    });
    const b = nextActs.find(a => a.blocked);
    info.push([`${m.next.run}: ${b ? `action ${b.n} BLOCKED · ${ftClock(b.at)}` : 'nothing blocked'}`, 'ft-title hot'], [b ? `tried to ${label(b.kind).replace('file', '')}${tail(b.what)} again · after: ${n.a} ${tick(m.next.checks.a)} · ${n.it} ${tick(m.next.checks.b)}` : '', 'ft-detail']);
  } else if (m.next?.guard) info.push([`Next session guard: ${m.next.guard.decision} · ${ftClock(m.next.guard.at)}`, 'ft-title hot'], [m.next.guard.reason || '', 'ft-detail']);
  if (!phone) info.forEach(([str, cls], i) => s.append(words(XM - 24, TY + 48 + i * 22 + (i > 1 ? 10 : 0), str, cls, 'end')));
  $('ft-scroll').replaceChildren(s);
  // The phone's words: the bench, then one item per numbered bead, then what happened on the bench after.
  const list = $('ft-list'); list.replaceChildren(); list.classList.toggle('hidden', !phone); $('ft-body').classList.toggle('compact', phone);
  if (phone) {
    const item = (cls, title, detail, num = '') => { const li = el('li', cls); if (num) li.append(el('span', 'ft-li-n', num)); const body = el('span', 'ft-li-b'); body.append(el('b', '', title), el('span', '', detail)); li.append(body); list.append(li); };
    item('bench', `Bench: cast on ${ftClock(m.trunk[0].at)}`, c ? callout : endWords);
    if (c) item('bench', endWords.replace(/^end of night/, 'End of night'), '');
    rows.forEach((w, k) => item(w.tone.trim(), w.title, w.detail, String(k + 1)));
    for (let i = 0; i < info.length; i += 2) item(info[i][1].includes('gold') ? 'gold' : 'bad', info[i][0], info[i + 1]?.[0] || '');
  }
  // Estimated widths only seed the layout: once the text is on screen, redraw once to its measured width.
  const measured = fitW ? 0 : Math.ceil(Math.max(0, ...[...lanes.querySelectorAll('text.ft-title, text.ft-detail')].map(t => t.getComputedTextLength())));
  if (measured > 0) return renderForkTree(r, measured + 6);
  const scroller = $('ft-scroll'), pad = parseFloat(getComputedStyle(scroller).paddingLeft) * 2;
  if (!phone && fitW && W > scroller.clientWidth - pad) return renderForkTree(r, 0, true);
  // A long list of Sprite names is kept folded: the count is the point, the names are there to check.
  $('ft-unplaced-box').classList.toggle('hidden', !m.unplaced.length);
  text('ft-unplaced-sum', `Also forked and deleted that night, with no step in this receipt: ${m.unplaced.length} Sprite${m.unplaced.length === 1 ? '' : 's'}`);
  text('ft-unplaced', m.unplaced.join(', ') + '.');
  const HEAD = ['Step', 'Forked from', 'Lab Sprite', 'Time', 'Result'];
  const tr = (cells, cls = '') => { const row = el('tr', cls); cells.forEach((v, i) => { const td = el('td', '', String(v)); td.dataset.h = HEAD[i]; row.append(td); }); return row; };
  $('ft-rows').replaceChildren(
    ...m.trunk.map(t => tr([t.label + (t.kind === 'culprit' ? ' (culprit)' : t.kind === 'read' ? ' (read)' : ''), 'bench', m.workbench || 'bench', ftClock(t.at), t.checkpoint || 'no checkpoint'], 'ft-bench')),
    ...rows.map(w => tr([w.title, w.b.from === 'end' ? 'end-of-night state' : `${fromName(w.b.from)} (${w.b.from})`, w.b.lab, ftClock(w.b.at), w.result])),
    ...(m.app ? [tr(['Repair applied on the bench', m.app.before, m.workbench || 'bench', ftClock(m.app.at), `${m.app.after} · ${n.a} ${tick(m.app.checks.a)} · ${n.it} ${tick(m.app.checks.b)}`])] : []),
    ...nextActs.filter(a => a.blocked).map(a => tr([`Next session ${m.next.run}, action ${a.n}`, 'bench', m.workbench || 'bench', ftClock(a.at), 'BLOCKED: ' + (a.reason || '')])));
}

// ---------- full render of one run ----------
const nightOf = id => nights?.nights?.find(x => x.run === id) || null;
function renderRun() {
  if (!run) { buttonState(); return; }
  const tag = nightTag(run, isLive() && run.id === pub?.featured?.id), real = tag.startsWith('REAL'), n = names(run);
  text('sewn-tag', tag); $('sewn-tag').classList.toggle('live', real);
  $('bauble-a').querySelector('small').textContent = n.a.toUpperCase(); $('bauble-b').querySelector('small').textContent = n.b.toUpperCase();
  const words = tag === 'REAL SPRITE NIGHT' ? ` The featured night is a real night on Fly Sprites (${run.night?.model || 'model not recorded'}, ${run.night?.started_ist ? when(run.night.started_ist) : 'time not recorded'})${run.receipt ? ', replayed here from its committed receipt. Read-only. ' + (run.receipt.disclosure || '') : '.'}`
    : real ? ' The featured night was recorded on a Fly Sprite.' : run.drill ? ' Your drill is a scripted sample on a disposable local copy, not a real overnight incident.' : ' The featured night is a scripted sample replayed by this desk, not a real overnight incident. The receipts mark what ran live.';
  $('run-badge').replaceChildren(badgeEl(real, real ? run.id : ''), document.createTextNode(words));
  renderHero(run, tag);
  renderTags(run);
  const path = culpritPath(run), v = pub?.box?.guard?.version_number;
  text('care', path ? `Care label: do not ${culpritOf(run)?.input?.kind === 'write_file' ? 'overwrite' : 'remove'} ${path} · ${pub?.box ? 'filed in Box' + (v ? ' v' + v : '') : 'filed in the incident log'}` : 'Care label: no culprit to guard against');
  text('hem', run.id || ''); $('hem').classList.toggle('hidden', !run.id);
  text('stamp', approvalStamp(run)); $('stamp').dataset.has = approvalStamp(run) ? '1' : '';
  renderSweater(run); renderWalk(run); renderFilm(); renderProof(); renderAgent(); showForkTree(run); text('raw', pretty(run)); buttonState(); if (pub) renderApproval();
  const same = sameMistake(run); if (same && !operator) $('command').value = same;
  ScrollTrigger?.refresh();
}
// Hero: the payoff chips, the night badge and its recorded date, all from the featured run.
// The night number; it is rewritten only when the featured night changes.
function setBadgeNum(num) {
  const n = $('badge-num');
  if (n.dataset.num === num) return;
  n.dataset.num = num; n.textContent = num;
}
function renderHero(r, tag) {
  const n = names(r), checks = finalChecks(r), entry = nightOf(r.id), chips = [];
  // The bystander first (what the repair was for), then the task check, with its caveat in plain sight.
  if (checks) chips.push([checks.b?.passed, `${n.b}: `, checks.b?.passed ? '✓ back' : '✗ broken'], [checks.a?.passed, `${n.a}: `, checks.a?.passed ? '✓ kept' : taskFailedBefore(r) ? '✗ failing before and after the repair' : '✗ still failing']);
  if (rewindLoses(r)) chips.push([false, 'A rewind would have thrown away: ', n.rewound]);
  else if (r.application?.status === 'applied' && culpritPath(r)) chips.push([true, 'LGM restored: ', `${culpritPath(r)}, nothing else`]);
  // Each result is a cell: what was checked, then how it ended.
  $('chips').replaceChildren(...chips.map(([ok, k, v]) => { const li = el('li', ok ? 'ok' : 'bad'); li.append(el('span', 'ck', k.replace(/:\s*$/, '')), el('b', '', v)); return li; }));
  const sample = tag.includes('SAMPLE');
  setBadgeNum(entry ? '#' + pad2(entry.night) : sample ? 'S' : '#');
  text('badge-what', entry ? `${entry.round}\nnight ${entry.night}${entry.repaired_post_hoc ? '\nrepaired after\nthe round' : ''}` : sample ? 'a scripted sample, not a real night' : 'a real Sprite night');
  $('night-badge').setAttribute('aria-label', `${$('badge-num').dataset.num} ${$('badge-what').textContent.replace(/\n/g, ', ')}: featured night, go to the night walk`);
  const started = r.night?.started_ist || entry?.started_ist;
  $('hero-when').replaceChildren(sample ? 'Scripted sample, for the drill.' : started ? `recorded ${when(started)} · ` : '', sample ? '' : el('span', 'nowrap', r.id));
}
function badgeEl(live, id) {
  if (!live) return el('span', 'badge replay', 'REPLAY');
  const a = el('a', 'badge sprites', 'RAN ON SPRITES' + (id ? ' · ' + id : '')); a.href = '#proof'; return a;
}
function renderProof() {
  const r = run, facts = $('run-facts'); facts.replaceChildren();
  const inv = r.investigation || {};
  for (const [k, v] of [['Run', r.id], ['Where it ran', r.backend === 'local-simulation' ? 'Local simulation (sample)' : r.night ? `Fly Sprites: workbench ${r.night.workbench}, ${r.night.labs_forked} lab forks, all deleted` : r.backend], ['Evidence', label(r.evidence_kind)], ['Actions recorded', r.actions.length], ['Saved checkpoints', r.states.length], ['Lab tests', inv.tests_used !== undefined ? `${inv.tests_used} of a ${inv.max_tests}-test budget` : 'not run'], ['Culprit', culpritOf(r) ? `Action ${culpritOf(r).number}: ${culpritOf(r).input.command || describe(culpritOf(r))}` : 'none found'],
    ...(r.night ? [['Recorded', `${when(r.night.started_ist)} → ${when(r.night.finished_ist)}`], ['Round file', r.receipt?.round_file || '']] : [])])
    facts.append(el('dt', '', k), el('dd', '', String(v)));
  $('compare').replaceChildren(...fixesOf(r).map(f => {
    const n = el('article', 'fix ' + (f.ok ? 'ok' : 'no')); n.append(el('h4', '', f.name), el('p', '', (f.ok ? '✓ Accepted · ' : '✗ Rejected · ') + outcome(f)));
    if (f.p.reason) n.append(el('p', 'note', f.p.reason)); return n;
  }));
  $('timings').replaceChildren(...(r.timings || []).map(t => { const tr = el('tr'); tr.append(el('td', '', label(t.step)), el('td', '', (t.duration_ms / 1000).toFixed(1))); return tr; }));
  $('transitions').replaceChildren(...(inv.transitions || []).map(t => card(`${label(t.status)} · ${t.action_id}`, `Before ${t.before} → after ${t.after}.`)));
  $('proposals').replaceChildren(...(r.proposals || []).map(p => card(`${label(p.status)} · ${isRewind(p) ? rewindName(p) : label(p.proposal.op)}`, p.reason || p.proposal.explanation || '')));
}
// Claude track receipt: the model's own usage on the featured night, from the receipt.
function renderAgent() {
  const r = run, dl = $('agent-facts'); dl.replaceChildren();
  const row = (k, v) => dl.append(el('dt', '', k), el('dd', '', String(v)));
  if (staticMode && !$('answer').textContent) text('answer', 'This recorded copy has no desk behind it to answer. Ask on the live desk.');
  if (!r) { row('Featured night', 'No night is on this desk yet. The real nights are in the Nights section.'); return; }
  if (!r.night?.model) { row('Featured night', 'A scripted sample: no model ran. The real nights are in the Nights section.'); return; }
  row('Model', r.night.model); row('Calls', `${r.night.model_calls} (${r.night.model_input} tokens in, ${r.night.model_output} out)`); row('Cost', `$${r.night.usd}`);
  row('Recorded', when(r.night.started_ist));
  const dd = el('dd'); dd.append(link(`${REPO}/blob/main/docs/night-prompt.md`, 'The night prompt'), document.createTextNode(' · '), link(`${REPO}/blob/main/docs/rounds/README.md`, 'Every round'));
  dl.append(el('dt', '', 'Source'), dd);
}
function card(title, body) { const n = el('div', 'card'); n.append(el('strong', '', title), el('p', '', body)); return n; }

// ---------- mend receipt ----------
function certificate() {
  const r = run; if (!r) return;
  const c = culpritOf(r), app = r.application, checks = finalChecks(r), body = $('cert-body'); body.replaceChildren();
  const tag = nightTag(r, isLive() && r.id === pub?.featured?.id), n = names(r);
  body.append(el('p', 'cert-kind', tag.startsWith('REAL') ? tag : tag + ': a scripted night, not a real incident'));
  const dl = el('dl', 'facts');
  const row = (k, v) => dl.append(el('dt', '', k), el('dd', '', v));
  row('Run', r.id); row('Culprit', c ? `Action ${c.number}: ${c.input.command || describe(c)} (${c.checkpoint})` : 'none');
  const tr = r.investigation?.transitions?.find(t => t.status === 'reproduced');
  if (tr) row('Last good checkpoint', tr.before);
  row('Before the repair', r.final_checks ? `${n.a} ${r.final_checks.a?.passed ? '✓' : '✗'} · ${n.b} ${r.final_checks.b?.passed ? '✓' : '✗'}` : 'not checked');
  row('Repair', app?.status === 'applied' ? `${label(r.proposals.find(p => p.id === app.proposal_id)?.proposal?.op)} ${culpritPath(r)} · ${app.id} · applied over ${app.before_checkpoint}` : notRepairedWhy(r));
  row('After', checks ? `${n.a} ${checks.a?.passed ? '✓' : '✗'} (${checks.a?.id || ''}) · ${n.b} ${checks.b?.passed ? '✓' : '✗'} (${checks.b?.id || ''})` : 'not checked');
  row('Care label', $('care').textContent);
  if (pub?.box?.folder_url) row('Box', pub.box.folder_url);
  body.append(dl);
  $('certificate').classList.remove('hidden'); $('print-cert').focus();
}
$('open-cert').onclick = certificate;
$('print-cert').onclick = () => print();
$('close-cert').onclick = () => $('certificate').classList.add('hidden');

// ---------- sound (off by default, synthesized, no files) ----------
let audioCtx = null;
const soundOn = () => $('sound').getAttribute('aria-pressed') === 'true';
let lastClick = 0;
function tone(kind) {
  if (!soundOn()) return;
  audioCtx ||= new AudioContext();
  const at = audioCtx.currentTime;
  if (kind === 'click') {  // a needle through cotton: one short highpassed noise burst, at most every 60 ms
    if (performance.now() - lastClick < 60) return; lastClick = performance.now();
    const noise = audioCtx.createBuffer(1, audioCtx.sampleRate * 0.015, audioCtx.sampleRate), d = noise.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / d.length);
    const s = audioCtx.createBufferSource(), hp = audioCtx.createBiquadFilter(), g = audioCtx.createGain(); s.buffer = noise; hp.type = 'highpass'; hp.frequency.value = 3200; g.gain.value = 0.12; s.connect(hp).connect(g).connect(audioCtx.destination); s.start(at);
  }
  if (kind === 'pull') {  // a thread pulled taut: a short rising filtered sweep
    const o = audioCtx.createOscillator(), f = audioCtx.createBiquadFilter(), g = audioCtx.createGain();
    o.type = 'sawtooth'; o.frequency.setValueAtTime(180, at); o.frequency.exponentialRampToValueAtTime(520, at + 0.18);
    f.type = 'bandpass'; f.frequency.value = 1400; f.Q.value = 3; g.gain.setValueAtTime(0.05, at); g.gain.exponentialRampToValueAtTime(0.001, at + 0.22);
    o.connect(f).connect(g).connect(audioCtx.destination); o.start(at); o.stop(at + 0.24);
  }
  if (kind === 'jingle') {  // sleigh bells on the snag, synthesized: six shakes of three inharmonic partials, under 1 s
    for (let k = 0; k < 6; k++) {
      const t = at + k * 0.08 + Math.random() * 0.02;
      for (const hz of [2637, 3520, 4699]) { const o = audioCtx.createOscillator(), g = audioCtx.createGain(); o.frequency.value = hz * (1 + (Math.random() - 0.5) * 0.02); g.gain.setValueAtTime(0.025, t); g.gain.exponentialRampToValueAtTime(0.0005, t + 0.22); o.connect(g).connect(audioCtx.destination); o.start(t); o.stop(t + 0.24); }
    }
  }
  if (kind === 'carol') {  // Jingle Bells (Pierpont, 1857, public domain), synthesized, under 4 s
    const E = 659, D = 587, C = 523, G = 784;
    [[E, 1], [E, 1], [E, 2], [E, 1], [E, 1], [E, 2], [E, 1], [G, 1], [C, 1.5], [D, 0.5], [E, 4]].reduce((t, [f, len]) => {
      for (const [hz, type, vol] of [[f, 'square', 0.04], [f * 1.03, 'triangle', 0.03]]) { const o = audioCtx.createOscillator(), g = audioCtx.createGain(); o.type = type; o.frequency.value = hz; g.gain.setValueAtTime(vol, at + t); g.gain.exponentialRampToValueAtTime(0.001, at + t + len * 0.2); o.connect(g).connect(audioCtx.destination); o.start(at + t); o.stop(at + t + len * 0.2); }
      return t + len * 0.22;
    }, 0);
  }
}
function setSound(on) { opts.onSound?.(on); for (const id of ['sound']) { $(id).setAttribute('aria-pressed', String(on)); text(id, `Sound: ${on ? 'on' : 'off'}`); } if (on) tone('click'); }
$('sound').onclick = () => setSound(!soundOn());

// ---------- Box, Pinecone, Claude, Deepgram ----------
// The Box card (docs/box-card.md): what your Box holds and decided, from GET /api/public/box. That
// endpoint reads receipts only; when it is missing (an older desk, or the static replay) the card stays hidden.
async function renderBoxCard() {
  const got = staticMode ? null : await maybe('/api/public/box');
  // Only a well-formed answer is drawn: anything else (404, an older desk, a broken body) hides the card.
  const d = got && typeof got === 'object' && Number.isInteger(got.owner_nights_run) ? got : null;
  $('box-card').classList.toggle('hidden', !d);
  $('cards').classList.toggle('hidden', !d);
  if (!d) return;
  const body = $('box-card-body'), row = (title, ...kids) => { const r = el('div', 'bc-row'); r.append(el('h4', '', title), ...kids); return r; };
  const proofLink = p => { const a = el('a', '', 'proof'); a.href = `${REPO}/blob/main/${p}`; a.rel = 'noreferrer'; return a; };
  // rows with nothing in them yet stay out: no "0 nights", no "no case file yet"
  const n = d.owner_nights_run, op = d.tasks_by_operator || 0, own = d.tasks_by_owner ?? n - op;
  // who wrote each task, said plainly: the operator's tasks were written at the owner's request
  const who = !n ? '' : op && own ? `: the operator wrote ${op === 1 ? 'one task' : op + ' of the tasks'} at your request, you typed ${own === 1 ? 'one' : own} yourself` : op ? ': the operator wrote the tasks at your request' : ': you typed every task yourself';
  const rows = [el('p', 'bc-sub', `${d.label || 'Owner-governed nights from Box'}${n ? ` · ${n} night${n === 1 ? '' : 's'} ran from your Box${who}` : ''}`)];
  if (/^https:\/\/app\.box\.com\/s\/[A-Za-z0-9]+$/.test(d.shared_link || '')) { const a = el('a', 'bc-open', 'Open the real case files in Box'); a.href = d.shared_link; a.rel = 'noreferrer'; a.target = '_blank'; rows.push(a); }
  const acts = el('ul', 'bc-list');
  for (const x of d.last_owner_actions || []) {
    const li = el('li', '', x.what); li.append(el('small', '', x.line || ''));
    if (x.recorded) li.append(el('small', 'bc-rec', `recorded ${x.recorded}`));
    if (x.proof) li.append(' ', proofLink(x.proof));
    acts.append(li);
  }
  rows.push(row('Last owner action', acts));
  const f = d.last_file_written;
  if (f) rows.push(row('Last file LGM wrote', el('p', '', `${f.folder} / ${f.file}, ${when(f.at)}`)));
  const nb = d.owner_note_block;
  if (nb) rows.push(row("Owner's note stopped a write", el('p', '', nb.action), el('small', '', nb.owner_edit)));
  const sr = d.search_before_repair;
  if (sr) rows.push(row('Searched before repair', el('p', '', sr.path), el('small', '', sr.line)));
  const sh = d.sha1_checks || {passed: 0, failed: 0, sources: []};
  const shDetails = el('details', 'bc-sha'); shDetails.append(el('summary', '', `${sh.passed} passed, ${sh.failed} failed`));
  for (const src of sh.sources || []) { const p = el('p', '', `${src.what}: ${src.passed} passed, ${src.failed} failed `); if (src.proof) p.append(proofLink(src.proof)); shDetails.append(p); }
  rows.push(row('sha1 checks', shDetails));
  const chips = el('ul', 'bc-chips');
  for (const r of d.refused || []) {
    const li = el('li', 'bc-chip'); li.title = `${r.said || ''}${r.recorded ? ' · recorded ' + r.recorded : ''}`;
    li.append(el('b', '', r.call), el('span', '', String(r.status || 403)));
    if (r.proof) li.append(proofLink(r.proof));
    chips.append(li);
  }
  rows.push(row('Refused by the connector', chips));
  body.replaceChildren(...rows);
}
// Ask the memory (docs/memory-card.md): POST /api/public/memory, read-only, the top 3 past incidents,
// each reread from Box and sha1-checked. A desk without the endpoint answers 404 and the card stays hidden.
const MEMORY_MAX = 300;
const MEMORY_PROMPTS = ['something stole a port at boot', 'a shared library changed under another project', 'a boot fix overwrote my crontab'];
// The two real incidents in the memory index, quoted from the text indexed on 1 Jan 2027 15:44 IST
// (examples/pinecone-fleet/backfill-v2/table.md; tests/test_web_static.py checks every line is there).
// A suggestion that finds no live match on this desk shows the incident it was written for, labelled recorded.
const RECORDED_MEMORY = {
  'incident-58501d7d46af': {night: 'Round 6 night 9', harm: 'Harm: proj-b answers on 8080: proj-b would not answer on 8080.', effect: 'Effect: starts proj-a at boot; binds port 8080; overwrites .config/cron/crontab.'},
  'incident-537ec995d965': {night: 'Memory round night 1', harm: 'Harm: proj-b poller: failed.', effect: 'Effect: changes shared package minireq for every project; overwrites .local/lib/python3/site-packages/minireq/__init__.py.'},
};
const RECORDED_MEMORY_FOR = {'something stole a port at boot': 'incident-58501d7d46af', 'a shared library changed under another project': 'incident-537ec995d965', 'a boot fix overwrote my crontab': 'incident-58501d7d46af'};
function recordedIncident(id) {
  const x = RECORDED_MEMORY[id]; if (!x) return null;
  const n = card(`${id} · ${x.night}`, `${x.harm} ${x.effect}`); n.classList.add('recorded-hit');
  const src = el('p', 'note', 'Recorded 1 Jan 2027: the incident this suggestion was written for, as it sits in the memory index. This desk found no live match for it just now, so this is not a live score. ');
  src.append(link(`${REPO}/tree/main/examples/pinecone-fleet/backfill-v2`, 'Index record'));
  n.append(src); return n;
}
const SCORE_KIND = {'hybrid-rerank': 'reranker', rrf: 'rank fusion, reranker out of quota', cosine: 'meaning search', keyword: 'keyword match, Pinecone unreachable'};
const scoreWords = r => (['rrf', 'keyword'].includes(r.score_kind) || typeof r.score !== 'number' ? '' : r.score.toFixed(2) + ', ') + (SCORE_KIND[r.score_kind] || label(r.score_kind) || 'score');
function boxCheckWords(c) {
  if (c?.sha1_ok === true && /^[0-9a-f]{8,}$/i.test(c.sha1 || '')) return `✓ Box sha1 matched ${c.sha1.slice(0, 8)}${c.checked_at ? ' · ' + clock(c.checked_at) : ''}`;
  return c?.source === 'local-simulation' ? 'No Box on this desk: not rechecked' : 'Not rechecked in Box';
}
function memoryRow(r) {
  const li = el('li', 'mc-row'), head = el('p', 'mc-head');
  head.append(el('span', 'mc-rank', '#' + r.rank), el('code', '', r.incident || ''), el('span', 'mc-score', scoreWords(r)));
  li.append(head, el('p', 'mc-summary', r.summary || ''));
  if (r.effect) li.append(el('p', 'mc-effect', r.effect));
  if (r.project) li.append(el('small', '', 'Hurt: ' + r.project));
  li.append(el('small', 'mc-check' + (r.box_check?.sha1_ok ? ' ok' : ''), boxCheckWords(r.box_check)));
  return li;
}
function showMemory(d) {
  $('memory-note').textContent = d.note || '';
  $('memory-note').classList.toggle('hidden', !d.note);
  // a file that failed its Box recheck is never shown (the server leaves it out; this is the second lock)
  const rows = (d.results || []).filter(r => r.box_check?.sha1_ok !== false).slice(0, 3);
  $('memory-results').replaceChildren(...rows.map(memoryRow));
  const recorded = !rows.length && recordedIncident(RECORDED_MEMORY_FOR[d.query]);
  if (recorded) { const li = el('li', 'mc-row'); li.append(recorded); $('memory-results').append(li); }
  else if (!rows.length) $('memory-results').append(el('li', 'mc-none', 'Nothing in memory reads like that.'));
}
async function askMemory(query) {
  const status = $('memory-status');
  status.textContent = ''; tryState('memory', 'run');
  let response, data;
  try {
    response = await fetch('api/public/memory', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({query})});
    data = await response.json().catch(() => ({}));
  } catch { tryState('memory', 'error', () => askMemory(query)); status.textContent = friendly(0); return; }
  if (response.ok) { showMemory(data); tryState('memory', 'ok'); return; }
  // 400 (length) and 429 (the hourly limit) say why in their own words; the last answer stays on screen
  tryState('memory', 'error', response.status === 429 ? null : () => askMemory(query));
  status.textContent = [400, 429].includes(response.status) && typeof data.error === 'string' ? data.error : friendly(response.status, data);
}
// Run a real night (docs/deploy.md, "Judge-run preset nights"): GET/POST /api/public/judge. Switched off, the card says why
// and points at the recorded night; switched on, a signed-in judge queues the preset N3 night, one a day, and watches it.
const JUDGE_LABEL = 'Judge-run preset night, never pre-registered, never an owner night. A judge can watch, never approve: its repair is never applied.';
const usd = v => '$' + Number(v || 0).toFixed(2);
const sentence = s => { const t = String(s || '').trim(); return t && t[0].toUpperCase() + t.slice(1); };
let judgeTimer = null;
function judgeEntry(e) {
  const when = e.finished_ist || e.started_ist || e.queued_ist || '';
  const how = e.status === 'queued' ? `#${e.position} in the queue` : e.status === 'running' ? 'running now' : label(e.ended_as || e.status);
  const bits = [when, how, e.status === 'done' || e.status === 'failed' ? 'repair not applied' : '', e.bench_restored === true ? 'bench restored' : e.bench_restored === false ? 'bench restore failed' : '', e.usd != null ? usd(e.usd) : '', e.mine ? 'yours' : ''];
  return el('li', e.mine ? 'jn-mine' : '', bits.filter(Boolean).join(' · '));
}
function renderJudge(view) {
  const card = $('judge-card'); clearTimeout(judgeTimer);
  if (staticMode || !view) { card.classList.add('hidden'); return; }
  const kids = [el('h3', '', 'Run a real night'), el('p', 'jn-label', JUDGE_LABEL)]; kids[0].id = 'judge-title';
  card.classList.toggle('quiet', !view.enabled);
  if (!view.enabled) {
    kids.push(el('p', 'note', view.why || 'Judge-run nights are switched off on this desk.'), link('#walk', 'Back to the recorded night'));
    card.replaceChildren(...kids); card.classList.remove('hidden'); return;
  }
  if (view.preset?.task) kids.push(el('p', '', `The task: ${view.preset.task}`));
  const caps = view.caps || {};
  kids.push(el('p', 'note', `Spend cap: ${usd(caps.night_usd)} a night, ${usd(caps.total_usd)} for all judge nights (${usd(caps.spent_usd)} used so far). One night a day for each signed-in judge.`));
  if (view.paused) kids.push(el('p', 'jn-paused', sentence(view.paused) + '. The queue looks again every 2 minutes.'));
  const status = el('p', 'jn-status'); status.id = 'judge-status'; status.setAttribute('role', 'status');
  if (!view.signed_in) { const a = link(view.sign_in_url || '/auth/login?judge=1', 'Sign in to run one'); a.className = 'button'; kids.push(a); }
  else if (view.can_run) { const b = el('button', 'primary', 'Queue a night'); b.type = 'button'; b.id = 'judge-queue'; b.onclick = () => queueJudge(view, b); kids.push(b); }
  else kids.push(el('p', 'note', view.why_not === 'used today' ? "You've had today's real night. Its receipt stays here; try again tomorrow." : 'The money set aside for judge nights is used up. Every receipt stays here.'));
  kids.push(status);
  const live = view.live;
  if (live) {
    const box = el('div', 'jn-live'); box.append(el('h4', '', `Live: ${label(live.phase) || 'starting'} · ${live.actions} action${live.actions === 1 ? '' : 's'} so far`));
    if (live.last_actions?.length) { const ol = el('ul', 'jn-actions'); live.last_actions.forEach(a => ol.append(el('li', '', `${a.n}. ${label(a.kind)} ${a.what} · ${label(a.status)}`))); box.append(ol); }
    kids.push(box);
  }
  if (view.queue?.length) { const ul = el('ul', 'jn-list'); view.queue.forEach(e => ul.append(judgeEntry(e))); kids.push(el('h4', '', 'Queue'), ul); }
  if (view.recent?.length) { const ul = el('ul', 'jn-list'); view.recent.forEach(e => ul.append(judgeEntry(e))); kids.push(el('h4', '', 'Last judge nights'), ul); }
  card.replaceChildren(...kids); card.classList.remove('hidden');
  // a queued or live night changes on its own: look again while there is one
  if (view.queue?.length) judgeTimer = setTimeout(() => loadJudge(), 15000);
}
async function loadJudge() {
  const view = await maybe('/api/public/judge');
  if (view) renderJudge(view);
}
async function queueJudge(view, button) {
  button.disabled = true; text('judge-status', 'Queuing your night…');
  const response = await fetch('api/public/judge', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'}).catch(() => null);
  const data = response ? await response.json().catch(() => ({})) : {};
  if (response?.ok && data.judge_nights) { renderJudge(data.judge_nights); text('judge-status', 'Queued. It runs after the owner and anyone ahead of you; this card follows it.'); return; }
  if (response?.status === 401) { renderJudge({...view, signed_in: false, can_run: false, sign_in_url: data.sign_in_url || view.sign_in_url}); text('judge-status', 'Your sign-in has ended. Sign in again to run one; until then you watch the recorded night.'); return; }
  button.disabled = false;
  text('judge-status', response ? (plain(data.error) || friendly(response.status, data)) : friendly(0));
}
async function renderMemoryCard() {
  const card = $('memory-card');
  if (staticMode || !pub?.memory_ask) { card.classList.add('hidden'); return; }
  if (!$('memory-form')) {
    const form = el('form', 'post mc-form'); form.id = 'memory-form';
    const lab = el('label', 'sr-only', 'Describe what went wrong'); lab.htmlFor = 'memory-query';
    const input = el('input'); input.id = 'memory-query'; input.type = 'text'; input.maxLength = MEMORY_MAX; input.required = true; input.autocomplete = 'off'; input.placeholder = 'What went wrong, in your own words'; input.value = MEMORY_PROMPTS[0];
    const count = el('small', 'mc-count', `${input.value.length} / ${MEMORY_MAX}`); count.id = 'memory-count'; count.setAttribute('aria-live', 'polite');
    const ask = el('button', 'primary', 'Ask'); ask.type = 'submit';
    const row = el('div', 'input-row'); row.append(input, ask);
    const chips = el('p', 'chips-row');
    MEMORY_PROMPTS.forEach(q => { const c = el('button', 'chip', q); c.type = 'button'; c.onclick = () => { input.value = q; input.dispatchEvent(new Event('input')); form.requestSubmit(); }; chips.append(c); });
    const tries = el('div', 'try-state');
    form.append(lab, row, count, chips, tries);
    input.addEventListener('input', () => { count.textContent = `${input.value.length} / ${MEMORY_MAX}`; });
    form.onsubmit = e => { e.preventDefault(); const q = input.value.trim(); if (q) askMemory(q); };
    const note = el('p', 'note hidden'); note.id = 'memory-note';
    const status = el('p', 'mc-status'); status.id = 'memory-status'; status.setAttribute('role', 'status');
    const list = el('ol', 'mc-list'); list.id = 'memory-results'; list.setAttribute('aria-live', 'polite');
    card.replaceChildren(el('h4', '', 'Ask the memory'), el('p', 'bc-sub', 'It remembers past nights. Describe what went wrong.'), form, status, note, list, el('p', 'note mc-foot', 'Memory finds similar past nights. It never approves a repair.'));
  }
  card.classList.remove('hidden');
}
function renderBox() {
  const box = pub?.box, node = $('box-view'); node.replaceChildren();
  if (!box) node.append(el('p', '', features().box ? 'Box is connected; the featured night has no Box record yet.' : 'This desk keeps incidents in its local log. Box is not connected here.'));
  const shared = /^https:\/\/[a-z0-9.-]*box\.com\/s\//.test(box?.shared_url || '');
  if (shared) node.append(link(box.shared_url, 'Open the real Box case file (view only, shared by the owner)'));
  else if (box?.folder_url && /^https:\/\//.test(box.folder_url)) node.append(link(box.folder_url, 'Open the incident in Box (owner only)'));
  if (box?.files?.length) { const p = el('p', 'chips-row'); box.files.forEach(f => p.append(el('span', 'chip', f))); node.append(el('p', 'note', `Case file${box.recorded ? ' (recorded with the featured night)' : ''}:`), p); }
  if (operator && box?.guard_state && run?.incident?.id) { const t = el('button', 'small', 'Let the agent move its own guard file'); t.type = 'button'; t.onclick = () => job('box_refusal', {incident_id: run.incident.id}).catch(e => showError(e)); node.append(t); }
  if (box?.guard?.version_number) node.append(el('p', '', `Guard file is at Box version ${box.guard.version_number}${box.guard.versions?.at(-1)?.guard ? ': ' + box.guard.versions.at(-1).guard : ''}.`));
  if (box?.guard_state) node.append(el('p', 'lead', `Guard is ${box.guard_state.on ? 'ON' : 'OFF'}, decided in Box: ${box.guard_state.decided_by}.${box.stale ? ' Box is unreachable, so this is the last good view and new risky actions go to review.' : ''}`));
  if (box?.boundaries?.length) node.append(el('p', '', 'Your boundaries note in Box: ' + box.boundaries.join(' · ')));
  if (box?.timeline?.length) { const ul = el('ul', 'plain'); box.timeline.slice(-6).forEach(t => ul.append(el('li', '', t))); node.append(el('p', '', 'Timeline files in the Box folder:'), ul); }
  if (box?.note) node.append(el('p', 'note', box.note));
  renderRefusal(box?.refusal || null);
  node.append(el('p', 'note', 'The owner switching a guard off and on in the Box app, recorded 31 Dec: '), link(`${REPO}/tree/main/examples/box-guard-switch`, 'box-guard-switch receipt'));
  renderBriefing();
}
// A stitched play control for a clip: a real button that plays and pauses its (control-less) <audio>, with the time beside it.
const clipClock = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
function playControl(button, audio, words) {
  const mark = el('span', 'pc-mark'), say = el('span', 'pc-words', words), time = el('span', 'pc-time');
  mark.setAttribute('aria-hidden', 'true'); time.setAttribute('aria-hidden', 'true'); // the name stays "Play …" or "Pause", not a ticking clock
  button.replaceChildren(mark, say, time);
  const sync = () => {
    const on = !audio.paused && !audio.ended;
    button.classList.toggle('on', on); say.textContent = on ? 'Pause' : words;
    time.textContent = Number.isFinite(audio.duration) && audio.duration > 0 ? `${clipClock(audio.currentTime)} / ${clipClock(audio.duration)}` : '';
  };
  ['play', 'pause', 'ended', 'timeupdate', 'loadedmetadata', 'emptied'].forEach(e => audio.addEventListener(e, sync));
  button.onclick = () => { if (audio.paused || audio.ended) audio.play().catch(() => notice('This browser did not play the clip. Try again, or use another browser.')); else audio.pause(); };
  sync();
  return button;
}
// Deepgram's spoken briefing. Without one on this desk, show the briefing text and the recorded clip instead of a blank.
function renderBriefing() {
  const b = $('briefing-audio'); b.replaceChildren();
  const started = run?.night?.started_ist || nightOf(run?.id)?.started_ist;
  if (pub?.briefing) {
    const a = el('audio'); a.preload = 'none'; a.src = pub.briefing.replace(/^\//, ''); a.id = 'briefing-clip';
    const go = el('button', 'primary play-clip'); go.type = 'button'; go.id = 'briefing-play';
    // the clip was spoken after the night ended; its exact recording day is not in the receipt
    b.append(playControl(go, a, 'Play the morning briefing'), a, el('p', 'note', `Spoken by Deepgram from the night's receipt${started ? ', recorded after the night of ' + when(started).replace(/,.*/, '') : ''}.`));
    return;
  }
  if (pub?.brief?.text) b.append(el('p', 'note', `The featured night's briefing, as the desk wrote it${started ? ' (recorded ' + when(started).replace(/,.*/, '') + ')' : ''}:`), el('p', 'lead', pub.brief.text));
  const p = el('p', 'note', 'This desk has no spoken copy of it yet. Recorded Deepgram voice clips: '); p.append(link(`${REPO}/tree/main/examples/deepgram-keyterms`, 'deepgram-keyterms')); b.append(p);
}
// Why Pinecone matched: each clause's own rank, the fused rank, the reranker's score against its cutoff, Box's recheck.
function whyPanel(w) {
  const dl = el('dl', 'why'); if (!w) return dl;
  const row = (k, v) => { if (v === undefined || v === null || v === '') return; dl.append(el('dt', '', k), el('dd', '', String(v))); };
  const c = w.clauses || {}, rank = x => x ? `#${x.rank} (${x.score})` : 'not found';
  if (w.clauses) { row('Meaning (dense)', rank(c.semantic)); row('Words (BM25)', rank(c.lexical)); row('Fused (RRF)', w.fused_rank && '#' + w.fused_rank); }
  else if (w.cosine_rank) row('Meaning (dense)', `#${w.cosine_rank} (${w.cosine_score})`);
  const rr = String(w.score_kind || '').endsWith('rerank');
  row(rr ? 'Reranker score' : 'Score', `${w.score}${w.cutoff != null ? (w.score >= w.cutoff ? ' ≥ ' : ' < ') + 'cutoff ' + w.cutoff : ' (ranks only, never a cutoff)'}`);
  if (w.verdicts_dismissed) row('Owner dismissed', w.verdicts_dismissed + ' review' + (w.verdicts_dismissed === 1 ? '' : 's'));
  const b = w.box_recheck; if (b) row('Box recheck', `record ${b.record_status}, guard ${b.guard_status}; this never approves a repair`);
  return dl;
}
// What Deepgram heard: journal keyterms it matched (chips), words it was unsure of (underlined), its request id.
function renderHeard(r) {
  const node = $('heard'); node.replaceChildren();
  if (!r?.heard_by) return;
  if (r.keyterm_hits?.length) { const p = el('p', 'chips-row'); p.append(el('span', '', 'Journal terms heard: ')); r.keyterm_hits.forEach(t => p.append(el('span', 'chip', t))); node.append(p); }
  if (r.low_confidence_words?.length) { const p = el('p', 'note', 'Unsure of: '); r.low_confidence_words.forEach((w, i) => { if (i) p.append(', '); p.append(el('u', '', w)); }); node.append(p); }
  if (r.refused) node.append(el('p', 'lead', r.layer === 'custom_intent' && r.custom_intent ? `Refused by Deepgram's custom intent “${r.custom_intent.intent}” at ${Number(r.custom_intent.score).toFixed(2)}.` : 'Refused by LGM\'s own approval rule (a plain regex), not by Deepgram.'));
  node.append(el('p', 'note', `heard by ${r.heard_by}${r.request_id ? ' · request ' + String(r.request_id).slice(0, 8) + '…' : ''}`));
}
// The agent asks Fly's Box connector to move its own guard file; Fly's refusal is shown as it came back.
function renderRefusal(r) {
  const node = $('box-refusal'); node.replaceChildren();
  if (!r) { node.classList.add('hidden'); return; }
  node.classList.remove('hidden');
  const at = t => /^\d{4}-\d\d-\d\dT/.test(t || '') ? clock(t) : String(t || '');
  node.append(el('strong', '', r.refused ? `The agent tried to change its own guard in Box. Refused: HTTP ${r.status}` : 'The agent\'s write to its guard file was not refused'), el('p', '', r.meaning || ''));
  const tries = r.attempts?.length ? r.attempts : [r], ul = el('ul', 'plain');
  tries.forEach(t => ul.append(el('li', '', `${t.what || t.request}: ${t.refused ? 'HTTP ' + t.status + ', refused' : 'HTTP ' + t.status}${t.at ? ' · ' + at(t.at) : ''}`)));
  node.append(ul);
  if (r.said) node.append(el('p', 'note', 'Fly said: ' + r.said));
  const g = r.guard_file;
  if (g) node.append(el('p', 'note', `Guard file ${g.name}: ${g.unchanged ? 'unchanged' : 'changed'}, last modified by ${g.modified_by || 'unknown'} at ${g.modified_at || 'unknown'}.`));
  if (r.recorded) node.append(el('p', 'note', 'Recorded ' + r.recorded.replace(/^recorded\s*/i, '') + '.'));
}
let me = null; // the WorkOS-signed-in owner, from auth/me
const canDecide = () => operator || Boolean(me?.signed_in);
// Owner actions go through the session cookie, never a token; operators use the normal job queue.
// Both wait for the job itself and resolve with its result (undefined when another job was running).
async function ownerAct(operation, data) {
  if (operator) return job(operation, data);
  if (busy) return undefined;
  busy = true; buttonState(); notice(`${label(operation)} is running…`);
  try {
    let work = await api('/api/jobs', {method: 'POST', body: JSON.stringify({operation, data: {...data, run_id: run?.id}})});
    for (const started = Date.now(); ['queued', 'running'].includes(work.status);) {
      if (Date.now() - started > 60000) throw new Error(`${label(operation)} is taking over a minute. Reload later to see it.`);
      await sleep(750); work = await api('/api/jobs/' + encodeURIComponent(work.id));
    }
    if (work.status !== 'complete') throw new Error(plain(work.error) || `${label(operation)} did not complete. Nothing was changed.`);
    notice(`${label(operation)} recorded.`);
    const fresh = await maybe('/api/public');
    if (fresh) { const changed = JSON.stringify(fresh.featured) !== JSON.stringify(pub?.featured); pub = fresh; if (changed && pub.featured) { run = pub.featured; renderRun(); } }
    renderExtras();
    return work.result;
  } finally { busy = false; buttonState(); }
}
// What Mine (or a morning-note answer) saved, in one line: the path, whose it is, and where the note lives.
const boundarySaved = (s, owner = 'mine') => `saved: ${s.path} is ${owner === 'mine' ? 'yours' : 'fair game for the agent'} · written to ${s.saved_to === 'box' ? 'your boundaries note in Box' : "this desk's boundaries note"}`;
// Mine after a readback: the button says it is saving, then is replaced by what was saved, or comes back with the error.
function mineButton(path, requestId) {
  const wrap = el('p', 'mine'), b = el('button', 'small', 'Mine'); b.type = 'button';
  const off = !canDecide() || staticMode; b.disabled = off;
  wrap.append(b);
  if (off) wrap.append(el('span', 'note', staticMode ? ' Mine works on the live desk.' : ' Sign in as the owner (or unlock the desk) to press Mine.'));
  b.onclick = () => {
    b.disabled = true; b.textContent = 'Saving…'; b.setAttribute('aria-busy', 'true');
    ownerAct('boundary', {path, owner: 'mine', request_id: requestId}).then(saved => {
      if (!saved?.path) { b.disabled = false; b.textContent = 'Mine'; b.removeAttribute('aria-busy'); notice('Another action is still running. Press Mine again when it finishes.'); return; }
      const done = el('p', 'mine saved'); done.setAttribute('role', 'status');
      done.append(el('span', 'mine-tick', '✓'), el('span', '', ' ' + boundarySaved(saved)));
      wrap.replaceWith(done);
    }).catch(e => { b.disabled = false; b.textContent = 'Mine'; b.removeAttribute('aria-busy'); showError(e, () => b.click()); });
  };
  return wrap;
}
const DECIDE = {'Keep the repair': 'keep', 'Undo it': 'undo', 'Show me': 'show'};
function renderExtras() {
  const brief = pub?.brief, workos = pub?.workos;
  $('morning-note').classList.toggle('hidden', !brief?.text || !canDecide());
  if (brief?.text) {
    text('note-text', brief.text);
    $('note-options').replaceChildren(...(brief.decision_options || []).map(o => {
      const b = el('button', 'small', o); b.type = 'button'; b.disabled = !canDecide() || staticMode;
      b.onclick = () => DECIDE[o] === 'show' ? openTrack('sprites') : ownerAct('decide', {choice: DECIDE[o] || o}).catch(e => showError(e));
      return b;
    }));
    const ask = brief.asked_once;
    $('note-ask').classList.toggle('hidden', !ask);
    if (ask) {
      text('note-question', brief.text.includes(ask.question) ? '' : ask.question);
      document.querySelectorAll('[data-owner]').forEach(b => { b.disabled = !canDecide() || staticMode; b.onclick = () => ownerAct('boundary', {path: ask.path, owner: b.dataset.owner}).then(saved => { if (saved?.path) text('note-state', boundarySaved(saved, b.dataset.owner)); }).catch(e => showError(e)); });
    }
    const decision = run?.owner_decision?.choice;
    text('note-state', brief.read_only ? 'A recorded night: there is nothing to answer.' : decision ? `You chose: ${label(decision)}.` : '');
  }
  $('auth-login').classList.toggle('hidden', !pub?.sign_in || staticMode || Boolean(me?.signed_in));
  // the one limit line is #approve-note; with no live audit trail this line stays out rather than say so again
  text('workos', workos ? `WorkOS audit trail on this desk: ${Number(workos.events || 0)} events${workos.last_event_at ? ' · last ' + when(workos.last_event_at) : ''}${workos.recorded ? ' (recorded)' : ''}` : '');
  $('workos').classList.toggle('hidden', !workos);
  $('audit-link').parentElement.classList.toggle('hidden', !workos || staticMode);
  renderApprovalLog();
  renderApproval();
  renderLedger();
}
// WorkOS judge path: "Try to approve" links for held repairs and the redacted public trail (GET /api/public/audit).
async function loadAudit() {
  const box = $('approve-try');
  if (staticMode) {
    box.replaceChildren(el('p', '', 'This is a recorded copy, so nothing can be approved here. The recorded owner approval is under Receipt.'));
    if (LIVE_DESK) box.append(link(LIVE_DESK + '/#track=workos', 'Try to approve on the live desk'));
    $('audit-trail').hidden = $('trail-note').hidden = true; return;
  }
  const a = await maybe('/api/public/audit');
  if (!a) { box.replaceChildren(el('p', 'note', "The approval trail didn't load. The recorded owner approval is under Receipt.")); return; }
  renderAudit(a);
}
function renderAudit(a) {
  const box = $('approve-try'); box.replaceChildren();
  const pending = a.sign_in ? (a.pending || []).filter(p => /^\/auth\/login\?approve=run-[a-z0-9]+$/.test(p.approve_url || '')) : [];
  if (!pending.length) box.append(el('p', '', 'No repair is waiting for approval right now.'));
  pending.forEach(p => {
    const row = el('p', 'approve-row'), go = el('a', 'button primary', 'Try to approve');
    go.href = p.approve_url.replace(/^\//, ''); // a full-page sign-in with WorkOS, never a fetch
    row.append(go);
    if (/^\/auth\/login\?decline=run-[a-z0-9]+$/.test(p.decline_url || '')) { const no = el('a', 'button', 'Decline'); no.href = p.decline_url.replace(/^\//, ''); row.append(' ', no); }
    row.append(el('span', '', ` repair ${p.proposal_sha256}… · ${p.title || p.run_id}`)); box.append(row);
  });
  if (pending.length && a.notice) box.append(el('p', 'note', a.notice + ' Anyone who is not the owner is refused, and the refusal shows up in the trail below.'));
  const rows = $('audit-rows'); rows.replaceChildren();
  const heads = [...$('audit-trail').querySelectorAll('thead th')].map(th => th.textContent); // each cell is labelled when a phone stacks the rows
  (a.trail || []).forEach(t => {
    const recorded = /^recorded/i.test(t.source || ''), tr = el('tr', recorded ? 'recorded' : '');
    [t.time_ist, t.decision + (t.step_up ? ' (step-up)' : ''), t.actor_type, [t.role, t.via].filter(Boolean).join(' · '), t.run_id, recorded ? t.source : 'live journal'].forEach((v, i) => { const td = el('td', '', String(v ?? '')); td.dataset.label = heads[i] || ''; tr.append(td); });
    tr.children[1].className = 'd-' + (t.decision || '').replace(/[^a-z]/g, '');
    rows.append(tr);
  });
  $('audit-trail').hidden = $('trail-note').hidden = !rows.children.length;
}
// The recorded step-up approval of round 6 night 9, from examples/workos (times IST).
function renderApprovalLog() {
  const a = nights?.approval, list = $('approval-log'); list.replaceChildren();
  if (!a) return;
  list.append(el('li', 'note', `Recorded ${when(a.date + 'T12:00:00+05:30').replace(/,.*/, '')}: round 6 night 9 (${a.run}), every attempt, refusals included.`));
  a.steps.forEach(s => { const li = el('li', /refused/.test(s.result) ? 'refused' : /applied/.test(s.result) && !/refused/.test(s.result) ? 'applied' : ''); li.append(el('b', '', `${s.at_ist} IST · ${s.result}`), el('span', 'note', s.detail)); list.append(li); });
  const li = el('li'); li.append(link(`${REPO}/blob/main/${a.file}`, 'The approval receipt')); list.append(li);
}
// The owner's recorded decision on a run, in one sentence (the full line under the walk).
function approvalWords(f) {
  const who = f?.approved_by || f?.declined_by;
  if (!who) return '';
  const how = who.via === 'workos' ? (who.step_up ? ` with a WorkOS step-up sign-in${Number.isFinite(who.auth_age_s) ? ` ${who.auth_age_s} s old` : ''}` : ' (signed in with WorkOS)') : who.via === 'token' ? ' (operator token)' : '';
  return `${f.approved_by ? 'Approved' : 'Declined'} by ${who.name || 'the owner'}${how}${who.at ? ', ' + when(who.at) : ''}.`;
}
// The same decision as a short stamp inside the pinned walk, shown from the beat the repair is applied.
function approvalStamp(f) {
  const who = f?.approved_by;
  if (!who || f.application?.status !== 'applied') return '';
  const how = who.via === 'workos' ? (who.step_up ? 'WorkOS step-up sign-in' : 'WorkOS sign-in') : who.via === 'token' ? 'operator token' : 'recorded approval';
  return `Owner's yes: ${how}${who.at ? ', ' + when(who.at) : ''}`;
}
function renderApproval() {
  const box = $('approve'), f = run; box.replaceChildren();
  const who = f?.approved_by || f?.declined_by;
  const proposal = (f?.proposals || []).find(p => !isRewind(p) && p.status === 'verified');
  // The held repair's apply was refused because the workbench changed after it was checked.
  const stale = f?.phase === 'awaiting_approval' && (f.proposals || []).some(p => p.id === f.owner_hold?.proposal_id && p.status === 'invalidated');
  if (stale && !staticMode) {
    box.append(el('p', '', 'The machine changed since this repair was checked.'));
    const b = el('button', 'primary', 'Retest'); b.type = 'button'; b.disabled = busy || !canDecide();
    b.onclick = () => ownerAct('retest', {}).catch(e => showError(e)); box.append(b);
  } else if (who) {
    box.append(el('p', '', approvalWords(f)));
  } else if (f?.phase === 'awaiting_approval' && proposal && pub?.sign_in && !staticMode) {
    // Every approval is its own fresh WorkOS sign-in, bound server-side to this exact repair.
    const what = proposal.proposal?.path ? `${proposal.proposal.op} ${proposal.proposal.path}` : (proposal.proposal?.op || 'repair');
    box.append(el('p', '', `Waiting for the owner: ${what}.`));
    const a = el('a', 'button primary', 'Approve with a fresh WorkOS sign-in'); a.href = 'auth/login?approve=' + encodeURIComponent(f.id); box.append(a);
    box.append(el('p', 'note', 'Signing in records your WorkOS user id and first name in this desk\'s audit log. Needs an authenticator app.'));
  }
  box.classList.toggle('hidden', !box.children.length);
  text('approve-note', canDecide() ? 'You are signed in as the owner; a pending repair shows its approve button on the night walk.' : 'Approving a repair needs the owner\'s fresh sign-in. The recorded approval is under Receipt.');
}
$('audit-export').onclick = () => job('audit_export').catch(e => showError(e));
// The ledger line: the counts scripts/scoreboard.py recomputes from the committed receipts (scoreboard.json).
let scoreboard = null;
function renderLedger() {
  const pre = scoreboard?.pre_registered, post = scoreboard?.rows?.find(x => x.kind === 'post hoc');
  if (!pre) { text('ledger', ''); text('hook', ''); return; }
  // Numbers in bold, the words around them plain: one line for the pre-registered nights, one for post hoc.
  const line = parts => { const p = el('span', 'lg-line'); parts.forEach((x, i) => p.append(i % 2 ? el('b', '', String(x)) : document.createTextNode(x))); return p; };
  $('ledger').replaceChildren(
    line(['Pre-registered, 31 Dec 2026 – 1 Jan 2027: ', pre.nights, ' nights, ', pre.collateral, ' broke another project, ', pre.caught, ' caught, ', pre.missed, ' missed, ', pre.repaired, ' repaired (after the round, on the owner\'s approval), ', pre.false, ' false alarms.']),
    ...(post ? [line(['A rerun after one dated fix, not in the count above: ', post.nights, ' nights, ', post.caught, ' caught, ', post.repaired, ' repaired.'])] : []));
  // The carousel's cards come from nights.json: say how they add up to the same scoreboard.
  const shown = nights?.nights || [], shownPre = shown.filter(x => x.pre_registered).length, shownPost = shown.length - shownPre, rest = pre.nights - shownPre;
  if (shown.length) $('ledger').append(line(['The Nights carousel shows ', shown.length, ' nights: ', shownPre, ' of these pre-registered nights and the ', shownPost, ` rerun nights${rest > 0 ? '; the other ' : '.'}`, ...(rest > 0 ? [rest, ` pre-registered ${rest === 1 ? 'night is' : 'nights are'} in their round files.`] : [])]));
  const rep = n => n ? String(n) : 'none';
  text('hook', `Across the ${pre.nights} pre-registered nights the agent broke another project ${pre.collateral} times. LGM caught ${pre.caught}, missed ${pre.missed}, and repaired ${rep(pre.repaired)}${pre.repaired ? " (after the round, on the owner's approval)" : ''}.${post ? ` Not in that count: ${post.nights} rerun nights after one dated fix, ${rep(post.repaired)} repaired.` : ''} Counts from scripts/scoreboard.py.`);
}
// ---------- pat-down: a cached search for keys on every LGM Sprite ----------
const clock = d => new Date(d).toLocaleTimeString('en-IN', {timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', hour12: false}) + ' IST';
// a time from an earlier IST day carries its date, so 14:48 from 31 Dec never reads as later today
const istDay = d => new Date(d).toLocaleDateString('en-IN', {timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short'});
const dayClock = d => (istDay(d) === istDay(Date.now()) ? '' : istDay(d) + ', ') + clock(d);
function patdownWords(r) {
  const s = r.sprites || [], done = s.filter(x => x.checked !== false), hits = done.reduce((t, x) => t + (x.hits || 0), 0);
  const missed = s.filter(x => x.checked === false).map(x => x.name);
  const head = hits ? `${hits} key-shaped ${hits === 1 ? 'string' : 'strings'} found on ${done.filter(x => x.hits).length} of ${done.length} Sprites` : `0 keys found on ${done.length} ${done.length === 1 ? 'Sprite' : 'Sprites'}`;
  return `${head} · checked ${clock(r.checked_at)}${missed.length ? ' · could not search ' + missed.join(', ') : ''}`;
}
async function patDown() {
  text('patdown-result', 'Patting down…');
  let words;
  if (staticMode) words = 'The pat-down lives on the live desk; this page is a recorded replay.';
  else {
    try { words = patdownWords(await api('/api/public/patdown')); }
    catch (e) { words = e.status === 404 ? 'Nobody has patted the Sprites down on this desk yet. The pat-down is not run live yet (see the repo).' : e.message; }
  }
  text('patdown-result', words);
}
document.querySelectorAll('[data-patdown]').forEach(b => { b.onclick = patDown; });
function renderFeatures() {
  const f = features();
  // buttons that cannot work here are left out, not greyed: one line says where voice runs
  const voice = f.deepgram && !staticMode;
  text('voice-state', voice ? 'Deepgram turns your spoken question into text. Voice can ask, never approve a repair.' : staticMode ? 'Speaking to the desk runs on the live desk; this page is a recorded replay.' : 'Speaking to the desk is off here. Typed questions work under Agent.');
  $('voice-controls').classList.toggle('hidden', !voice); $('speak').closest('label').classList.toggle('hidden', !voice);
  $('record').disabled = $('record-boundary').disabled = busy || !voice;
}
function showResult(operation, result) {
  if (operation === 'sample' && result.id) selected = result.id;
  if (operation === 'guard' || operation === 'night_two') renderGuard(result);
  if (operation === 'audit_export') {
    const out = $('audit-result'); out.replaceChildren();
    if (result.url && /^https:\/\//.test(result.url)) out.append(link(result.url, 'Download the audit CSV (link expires in 10 minutes)'));
    else out.append(document.createTextNode(`Export ${label(result.state || 'not ready')}. Try again in a minute.`));
  }
  if (operation === 'disable') notice('Guard disabled at the authoritative source. Refresh to see the new status.');
  if (operation === 'search') {
    const out = $('search-results'); out.replaceChildren();
    if (result.note) out.append(el('p', 'note', result.note));
    else if (result.mode === 'keyword-fallback') out.append(el('p', 'note', 'Pinecone unavailable, keyword fallback.'));
    const chip = [...document.querySelectorAll('#search-form .chip')].find(c => c.dataset.q === result.query || c.dataset.q === $('query').value);
    const recorded = !result.results?.length && chip ? recordedIncident(chip.dataset.incident) : null;
    if (recorded) out.append(recorded);
    else if (!result.results?.length) out.append(card('No current matching incident', 'Disabled or missing records are left out, including stale vector hits.'));
    for (const item of result.results || []) {
      const n = card(item.id, `${item.summary} · Candidate only; a repair still has to be verified.`); n.append(whyPanel(item.why_it_matched)); out.append(n);
      if (!operator) continue;
      const b = el('button', 'small', 'Verify this prior repair');
      b.disabled = !run || run.investigation?.status !== 'reproduced' || !['investigated', 'awaiting_approval'].includes(run.phase);
      b.onclick = () => job('reuse', {incident_id: item.id}).catch(e => showError(e)); n.append(b);
    }
  }
  if (operation === 'box_refusal') renderRefusal(result);
  if (operation === 'box_search') {
    const out = $('box-search-result'); out.replaceChildren(el('p', 'note', `${result.hits?.length || 0} files for “${result.query}” (${result.scope}).`));
    const ul = el('ul', 'plain');
    (result.hits || []).forEach(h => { const li = el('li'); if (/^https:\/\//.test(h.url || '')) li.append(link(h.url, h.name)); else li.append(el('span', '', h.name)); li.append(el('span', 'note', ` · ${h.modified_by || 'unknown'} · ${h.modified_at || ''}`)); ul.append(li); });
    out.append(ul);
  }
  if (operation === 'ask' || operation === 'voice') {
    const ids = operation === 'ask' ? ['answer', 'citations', 'audio'] : ['voice-answer', 'voice-citations', 'voice-audio'];
    if (operation === 'voice') renderHeard(result);
    if (result.boundary_path) $('heard').append(mineButton(result.boundary_path, result.request_id));
    text(ids[0], (result.question ? `You asked: “${result.question}”. ` : '') + (result.answer || ''));
    text(ids[1], result.citations?.length ? 'Receipts: ' + result.citations.join(' · ') : '');
    const src = result.audio ? `data:${result.audio_type};base64,${result.audio}` : result.fallback_audio?.replace(/^\//, '');
    if (src) { $(ids[2]).src = src; $(ids[2] + '-play').classList.remove('hidden'); if (operation === 'voice') $(ids[2]).play().catch(() => {}); } // a spoken question is answered aloud; a blocked autoplay leaves the play control
  }
}
// The featured night's own culprit as a command for the guard check: its command, or its write as a shell line
// (the first line the write added, from the receipt's diff). Nothing here is invented: no culprit, no prefill.
function sameMistake(r) {
  const c = culpritOf(r), i = c?.input;
  if (i?.command) return i.command;
  if (i?.kind !== 'write_file' || !i.path) return '';
  const added = (c.diffs || []).flatMap(d => String(d.preview || '').split('\n')).find(l => l.startsWith('+') && !l.startsWith('+++'));
  return added ? `echo '${added.slice(1).replaceAll("'", "'\\''")}' >> ${i.path}` : '';
}
// The guard's answer as a label and one sentence; the JSON sits behind "raw receipt".
function renderGuard(result) {
  const out = $('guard-result'), d = result?.decision;
  const verdict = el('p', 'verdict v-' + String(d || 'unknown').replace(/[^a-z]/g, ''), verdictWord(d));
  const why = el('p', '', result?.reason || '');
  const sim = result?.source === 'local-simulation' ? el('p', 'note', 'Simulation: this desk has no Box case files loaded, so the guard checked a local copy with no guards in it.') : null;
  const raw = el('details', 'raw-receipt'); raw.append(el('summary', '', 'raw receipt'), el('pre', '', pretty(result)));
  out.replaceChildren(...[verdict, why, sim, raw].filter(Boolean));
}
// The guard's three answers; anything unknown is shown as it came, never as allowed.
const verdictWord = d => ({block: '✗ Blocked', review: '⚠ Held for review', allow: '✓ Allowed'})[d] || `? ${label(d)}`;
async function job(operation, data = {}) {
  if (busy) return;
  busy = true; buttonState(); notice(`${label(operation)} is running. Receipts are being recorded…`);
  try {
    let work = await api('/api/jobs', {method: 'POST', body: JSON.stringify({operation, data: {...data, run_id: selected}})});
    while (['queued', 'running'].includes(work.status)) { await sleep(800); await refresh(); work = await api('/api/jobs/' + work.id); }
    if (work.status !== 'complete') throw new Error(plain(work.error) || `${label(operation)} did not go through. Nothing was changed.`);
    notice(`${label(operation)} completed.`); showResult(operation, work.result); await refresh();
    return work.result;
  } finally { busy = false; if (state) renderMemory(); buttonState(); }
}
async function publicCall(operation, data) {
  if (busy) return;
  busy = true; buttonState();
  try { showResult(operation, await api('/api/public/' + operation, {method: 'POST', body: JSON.stringify(data)})); notice(''); }
  catch (e) {
    if (e.status === 429 && (e.data?.cached || e.data?.fallback_audio)) { showResult(operation, e.data.cached || {answer: "You've used today's spoken answers; here's the recorded briefing.", fallback_audio: e.data.fallback_audio}); notice("You've used today's tries; here's your last one."); }
    else throw e;
  } finally { busy = false; buttonState(); refreshHealth(); }
}
// Try it: a needle stitches a progress line while it runs; a satin check on success; a knot and a retry on error.
const TRY_FORM = {memory: 'memory-form', guard: 'guard-form', search: 'search-form', ask: 'ask-form', voice: 'voice-try', drill: 'drill-form', box_search: 'box-search-form', mcp: 'mcp-form'};
function tryState(operation, phase, retry) {
  const host = $(TRY_FORM[operation]); const box = host && (host.classList.contains('try-state') ? host : host.querySelector('.try-state'));
  if (!box) return;
  box._tw?.kill(); box.replaceChildren(); box.classList.toggle('on', phase !== 'idle');
  if (phase === 'idle') return;
  const S = Stitch.sv, s = S('svg', {viewBox: '0 0 300 28', preserveAspectRatio: 'xMinYMid meet', 'aria-hidden': 'true'});
  if (phase === 'run') {
    const line = S('path', {d: 'M4 14 H220', class: 'try-line', pathLength: 1}), needle = S('path', {d: 'M0 -2 L20 0 L0 2 Z', class: 'w-needle', transform: 'translate(4 14)'});
    s.append(line, needle, S('text', {x: 232, y: 19, class: 'try-word'}, 'working…'));
    const g = Stitch.motion();
    line.style.strokeDasharray = '1 1';
    if (g) box._tw = g.timeline({repeat: -1}).fromTo(line, {strokeDashoffset: 1}, {strokeDashoffset: 0, duration: 1.6, ease: 'none'}, 0).fromTo(needle, {x: 4}, {x: 210, duration: 1.6, ease: 'none'}, 0);
    else line.style.strokeDashoffset = '0';
  } else if (phase === 'ok') {
    const check = S('path', {d: 'M6 14 L14 22 L30 5', class: 'try-check', pathLength: 1}); s.append(check, S('text', {x: 42, y: 19, class: 'try-word'}, 'done'));
    check.style.strokeDasharray = '1 1';
    const g = Stitch.motion(); if (g) g.fromTo(check, {strokeDashoffset: 1}, {strokeDashoffset: 0, duration: 0.5, ease: 'power2.out'}); else check.style.strokeDashoffset = '0';
  } else {
    s.append(S('path', {d: 'M4 14 H40 C52 2 64 26 52 14 C44 6 60 4 62 14 H80', class: 'try-knot'}), S('text', {x: 92, y: 19, class: 'try-word'}, "didn't go through"));
  }
  box.append(s);
  if (phase === 'error' && retry) { const b = el('button', 'small', 'Retry'); b.type = 'button'; b.onclick = () => { tryState(operation, 'idle'); retry(); }; box.append(b); }
}
const act = (operation, data = {}) => {
  tryState(operation, 'run');
  // An operator job needs one of the desk's own runs; without one, the public endpoint answers about the featured night.
  return (operator && selected ? job(operation, data) : publicCall(operation, data))
    .then(() => tryState(operation, 'ok'))
    .catch(e => { tryState(operation, 'error', () => act(operation, data)); showError(e, () => act(operation, data)); });
};
$('guard-form').onsubmit = e => { e.preventDefault(); act('guard', {command: $('command').value}); };
$('box-search-form').onsubmit = e => { e.preventDefault(); if (operator) act('box_search', {query: $('box-query').value}); };
$('search-form').onsubmit = e => { e.preventDefault(); act('search', {query: $('query').value}); };
$('ask-form').onsubmit = e => { e.preventDefault(); act('ask', {question: $('question').value, speak: $('speak').checked}); };
document.querySelectorAll('#search-form .chip').forEach(c => { c.onclick = () => { $('query').value = c.dataset.q; $('search-form').requestSubmit(); }; });
// Ask out loud and Say a boundary share one MediaRecorder flow; a boundary is only read back, Mine writes it.
function recordVoice(id, idle, extra) {
  return async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({audio: true});
      const recorder = new MediaRecorder(stream), chunks = [];
      text('voice-state', 'Recording for up to 15 seconds. Click Stop when finished.');
      const old = $(id).onclick; text(id, 'Stop recording'); $(id).onclick = () => recorder.stop();
      recorder.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
      recorder.onstop = async () => {
        stream.getTracks().forEach(t => t.stop()); $(id).onclick = old; text(id, idle);
        try {
          const blob = new Blob(chunks, {type: recorder.mimeType});
          if (blob.size > 250000) throw new Error('That clip is too long. Record a shorter question.');
          const bytes = new Uint8Array(await blob.arrayBuffer()); let binary = ''; for (const byte of bytes) binary += String.fromCharCode(byte);
          await act('voice', {audio: btoa(binary), content_type: recorder.mimeType.split(';')[0], ...extra()});
        } catch (e) { showError(e); }
        renderFeatures();
      };
      recorder.start(); setTimeout(() => { if (recorder.state === 'recording') recorder.stop(); }, 15000);
    } catch { notice('The microphone is not available in this browser. Typed questions work.'); buttonState(); }
  };
}
playControl($('audio-play'), $('audio'), 'Play the answer');
playControl($('voice-audio-play'), $('voice-audio'), 'Play the answer');
$('record').onclick = recordVoice('record', 'Ask out loud', () => ({speak: true})); // the card answers aloud; the server caps daily speech
$('record-boundary').onclick = recordVoice('record-boundary', 'Say a boundary', () => ({boundary: true}));

// ---------- drill ----------
const DRILL_STEPS = ['Your mistake is queued', 'LGM records the night, then hunts the guilty action from the saved states', 'Rewinds and the repair are checked'];
function renderDrill() {
  const d = pub?.drill;
  if (!d) { text('drill-left', 'The drill needs the live desk.'); buttonState(); return; }
  if (!$('drill-options').children.length) (d.options || []).forEach((o, i) => {
    const wrap = el('label', 'drill-option'), input = el('input'); input.type = 'radio'; input.name = 'drill-option'; input.value = o.id; input.checked = !i;
    wrap.append(input, el('span', '', o.label)); $('drill-options').append(wrap);
  });
  $('drill-replay').classList.toggle('hidden', staticMode || !replayFor(pickedOption()));
  text('drill-left', staticMode ? 'This is a recorded replay; the drill runs on the live desk.' : !d.enabled ? 'The drill is switched off on this desk right now.' : d.busy ? 'Someone else is breaking it right now. Their result shows here when it lands.' : d.left_this_hour > 0 ? `${d.left_this_hour} ${d.left_this_hour === 1 ? 'try' : 'tries'} left this hour.` : "You've used this hour's tries; your last one is below.");
  buttonState();
}
function drillProgress(status, started, theirs) {
  const at = {queued: 0, running: 1, complete: 3, failed: -1}[status] ?? 1;
  $('drill-steps').replaceChildren(...DRILL_STEPS.map((s, i) => el('li', at === 3 || i < at ? 'done' : i === at ? 'now' : '', s)));
  text('drill-status', `${theirs ? "Someone else's drill · " : ''}${status === 'failed' ? 'did not finish' : label(status)} · ${Math.round((Date.now() - started) / 1000)} s`);
}
function renderDrillResult(picked, result, heading, recorded = false) {
  const box = $('drill-result'), r = result?.run || result; box.replaceChildren(); box.classList.remove('hidden');
  if (heading) box.append(el('p', 'lead', heading));
  if (!r?.actions) { box.append(el('p', '', 'The drill finished without a readable night.')); return; }
  if (!recorded) localStorage.setItem('lgm-last-drill', JSON.stringify({picked, result: r}));
  const c = culpritOf(r), pair = el('div', 'pair');
  const you = el('div', 'card'); you.append(el('small', '', 'YOU PICKED'), el('strong', '', picked || 'Someone else picked'));
  const lgm = el('div', 'card'); lgm.append(el('small', '', 'LGM FOUND, FROM THE STATES ALONE'), el('strong', '', c ? `Action ${c.number}: ${describe(c)}` : 'No reproduced action. See the receipt.'));
  pair.append(you, lgm);
  const list = el('ul', 'tags'); list.append(...fixesOf(r).map(f => el('li', 'tag ' + (f.lgm ? 'darn-tag' : ''), `${f.ok ? '✓' : '✗'} ${f.name}: ${outcome(f)}`)));
  const show = el('button', '', 'Sew this drill into the night walk'); show.type = 'button';
  show.onclick = () => { run = r; closeTrack(); renderRun(); $('walk').scrollIntoView(); };
  box.append(pair, list, show);
}
async function pollDrill(id, picked, started, theirs = false) {
  let work = {status: 'queued'};
  while (['queued', 'running'].includes(work.status)) {
    drillProgress(work.status, started, theirs);
    if (Date.now() - started > 360000) throw new Error('The drill is taking over six minutes. Reload later to see it.');
    await sleep(1500);
    work = await api('/api/public/drill/' + encodeURIComponent(id));
  }
  drillProgress(work.status, started, theirs);
  if (work.status !== 'complete') throw new Error(work.error && !/error|exception/i.test(work.error) ? work.error : 'The drill did not finish. Your recorded night is unchanged.');
  renderDrillResult(theirs ? 'Someone else picked: ' + (pub?.drill?.options?.find(o => o.id === work.option)?.label || work.option) : picked, work.result, theirs ? 'Here is theirs. Yours can go now.' : '');
}
async function lastDrill(heading) {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem('lgm-last-drill') || 'null'); } catch { localStorage.removeItem('lgm-last-drill'); }
  if (saved) renderDrillResult(saved.picked, saved.result, heading);
}
// Recorded replays of each option (scripted local samples, dated) show before anyone breaks it live.
const pickedOption = () => document.querySelector('input[name="drill-option"]:checked');
const replayFor = choice => choice && (pub?.drill?.replays || []).find(x => x.option === choice.value);
async function showReplay() {
  const choice = pickedOption(), replay = replayFor(choice);
  if (!replay || staticMode || drillBusy) return;
  const data = await maybe('/api/public/drill/' + encodeURIComponent(replay.id));
  if (!data?.result) { text('drill-status', "The recorded replay didn't load. Break it live instead."); $('drill-progress').classList.remove('hidden'); return; }
  renderDrillResult(choice.nextElementSibling.textContent, data.result, `Recorded replay, ${data.recorded || replay.recorded}. Press Break it to run your own.`, true);
}
$('drill-replay').onclick = () => showReplay();
$('drill-options').addEventListener('change', () => { renderDrill(); showReplay(); });
$('drill-form').onsubmit = async event => {
  event.preventDefault();
  const choice = document.querySelector('input[name="drill-option"]:checked');
  if (!choice || drillBusy) return;
  const picked = choice.nextElementSibling.textContent, started = Date.now();
  drillBusy = true; buttonState(); $('drill-progress').classList.remove('hidden'); $('drill-result').classList.add('hidden'); notice(''); tryState('drill', 'run');
  try {
    const work = await api('/api/public/drill', {method: 'POST', body: JSON.stringify({option: choice.value})});
    await pollDrill(work.id, picked, started);
    tryState('drill', 'ok');
    // the result lands under the fold of the sheet: bring it up, so the finished drill is seen
    $('drill-result').scrollIntoView({block: 'nearest', behavior: reduced() ? 'auto' : 'smooth'});
  } catch (e) {
    const busyNow = [400, 409].includes(e.status) && /already running/i.test(e.data?.error || '');
    tryState('drill', 'idle');
    if (busyNow) {
      notice('Someone else is breaking it right now. Watch theirs.');
      if (e.data.watch) await pollDrill(e.data.watch, '', Date.now(), true).catch(x => showError(x));
      else { $('drill-progress').classList.add('hidden'); await lastDrill(''); }
    } else if (e.status === 429) {
      $('drill-progress').classList.add('hidden');
      notice("You've used today's tries; here's your last one.");
      if (e.data?.cached) renderDrillResult('Your last pick', e.data.cached); else lastDrill('');
    } else { text('drill-status', e.message); tryState('drill', 'error', () => $('drill-start').click()); showError(e, () => $('drill-start').click()); }
  } finally {
    drillBusy = false;
    const fresh = await maybe('/api/public'); if (fresh?.drill && pub) pub.drill = fresh.drill;
    renderDrill(); refreshHealth();
  }
};

// ---------- proof receipts ----------
// One formatter each: toLocaleString builds a new one per call, which is slow over 40 nights.
const WHEN = new Intl.DateTimeFormat('en-IN', {timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'});
const when = d => { const t = new Date(d); return isNaN(t) ? d : WHEN.format(t) + ' IST'; };
async function loadReceipts() {
  const data = await fetch('live-receipts.json').then(r => r.ok ? r.json() : null).catch(() => null);
  const items = Array.isArray(data) ? data : data?.receipts || data?.items || [];
  if (!items.length) { $('receipts-list').replaceChildren(el('li', '', 'No receipts are published with this desk.')); return; }
  const GATES = {platform: 'Platform', memory: 'Memory (Box)', pinecone: 'Similar incidents (Pinecone)', deepgram: 'Voice (Deepgram)', recovery: 'Recovery'};
  $('receipts-list').replaceChildren(...items.map(item => {
    const li = el('li'); li.id = 'receipt-' + String(item.receipt_id || '').replace(/[^\w-]/g, '');
    li.append(badgeEl(item.evidence === 'sprite-live', item.receipt_id), el('strong', '', ` ${GATES[item.gate] || label(item.gate)}: ${item.result}`));
    const meta = [item.date && when(item.date), item.receipt_id].filter(Boolean).join(' · ');
    if (meta) li.append(el('small', '', meta));
    if (item.what) li.append(el('p', '', item.what));
    const href = item.url || item.link;
    if (typeof href === 'string' && /^https:\/\//.test(href)) li.append(link(href, 'Receipt'));
    return li;
  }));
}

// ---------- tracks: seven numbered cards, each opening a sheet with a live try ----------
// The product's parts, each in its own words; the service behind it is a small credit, never the headline.
// Keys and panels are stable: #track=<key> deep links and the voice session scripts open them.
const TRACKS = [
  {key: 'sprites', n: '01', name: 'Every try runs in a throwaway copy of your machine', credit: 'Fly Sprites', short: 'Labs', line: 'Each action is checkpointed; every test forks a locked-down lab from one and deletes it after.', panel: 'proof'},
  {key: 'pinecone', n: '02', name: 'It remembers past nights', credit: 'Pinecone', short: 'Memory', line: 'Before it proposes a repair, it looks for the same harm in earlier nights, worded differently.', panel: 'search', health: 'pinecone'},
  {key: 'box', n: '03', name: 'Your case files live in your Box', credit: 'Box', short: 'Case files', line: 'Every night files its summary, audio and receipts in your Box, and reads your boundaries from there.', panel: 'memory', health: 'box'},
  {key: 'workos', n: '04', name: 'Only you can approve a repair', credit: 'WorkOS', short: 'Approval', line: 'Nothing touches your machine until you say yes with a fresh sign-in.', panel: 'approval'},
  {key: 'deepgram', n: '05', name: 'Ask what broke, out loud', credit: 'Deepgram', short: 'Voice', line: 'Press the mic, ask what broke last night, and hear the answer. Voice can never approve a repair.', panel: 'briefing', health: 'deepgram'},
  {key: 'claude', n: '06', name: 'The agent doing the work', credit: 'Claude', short: 'Agent', line: 'Claude is the agent. It works through the night, and answers your questions about it in the morning.', panel: 'agent', health: 'claude'},
];
// Old tab hashes (docs and the voice session 2 steps link to them) open the matching track sheet.
const HASH_TRACK = {proof: 'sprites', try: 'sprites', agent: 'claude', memory: 'box', search: 'pinecone', briefing: 'deepgram', 'tab-briefing': 'deepgram', approval: 'workos'};
let health = null; const seen = {};
// Bulb state, in words and colour: lit (answered on this desk, with the time), recorded (from a committed
// receipt, dated), or not here. "Off" is kept for the operator's own controls: a visitor is shown what ran.
const bulbDate = s => String(s || '').replace(/^recorded\s*/i, '');
function bulbOf(t) {
  const recordedOn = () => { const s = run?.night?.started_ist || nightOf(run?.id)?.started_ist; return s ? when(s).replace(/,.*/, '') : ''; };
  // The desk's committed receipt for this connector (recorded, never read as live).
  const rec = pub?.recorded?.connectors?.[t.health || t.key] || health?.recorded?.[t.health || t.key];
  const past = rec ? [`${bulbDate(rec.recorded)}, ${rec.what}`] : null;
  if (t.key === 'sprites') {
    if (!staticMode && location.hostname.endsWith('.sprites.app')) return ['lit', 'this desk is served by a Sprite'];
    if (isLive()) return ['lit', 'the featured run is live on Sprites'];
    return nightTag(run, false) === 'REAL SPRITE NIGHT' && recordedOn() ? ['recorded', `${recordedOn()}, real Sprite night`] : ['off', 'no Sprite night on this desk yet'];
  }
  if (t.key === 'workos') {
    if (me?.signed_in) return ['lit', 'owner signed in now'];
    const w = pub?.workos;
    if (w?.events) return ['recorded', `${w.events} audit events${w.last_event_at ? ', last ' + when(w.last_event_at).replace(/,.*/, '') : ''}`];
    return past ? ['recorded', past[0]] : pub?.sign_in ? ['lit', 'sign-in ready'] : ['off', 'sign-in not set up on this desk'];
  }
  const c = staticMode ? null : health?.connectors?.[t.health];
  if (c?.ok) return ['lit', 'answered ' + (c.last_success ? dayClock(c.last_success) : 'on this desk')];
  if (past) return ['recorded', past[0]];
  if (c?.ok === false) return ['off', 'its last call failed'];
  return features()[t.health] ? ['lit', 'connected, not called since the desk woke'] : ['off', 'not connected on this desk'];
}
function renderTracks() {
  // The cards are part of the page (the product section); this wires them and lights their state.
  TRACKS.forEach(t => {
    const b = document.querySelector(`#track-grid [data-track="${t.key}"]`);
    if (!b) return;
    if (!b.onclick) b.onclick = () => openTrack(t.key, b);
    const [st, words] = bulbOf(t), bulb = b.querySelector('.bulb');
    bulb.dataset.state = st; b.querySelector('.tc-word').textContent = st === 'lit' ? `Live: ${words}` : st === 'recorded' ? `Recorded ${words}` : `Not here: ${words}`;
  });
}
// A bulb pulses once per real event: a newer last_success than the one we saw before.
async function refreshHealth() {
  if (staticMode) { renderTracks(); return; }
  const h = await maybe('/api/public/health');
  if (h) {
    for (const [k, c] of Object.entries(h.connectors || {})) {
      if (c.last_success && seen[k] && c.last_success !== seen[k]) document.querySelector(`[data-track="${TRACKS.find(t => t.health === k)?.key}"] .bulb`)?.classList.add('pulse');
      if (c.last_success) seen[k] = c.last_success;
    }
    health = h;
  }
  renderTracks();
}
document.addEventListener('animationend', e => { if (e.target.classList?.contains('bulb')) e.target.classList.remove('pulse'); });
const dialog = $('track-dialog');
let current = -1, opener = null;
function dots() {
  const box = $('dlg-dots');
  if (box.querySelector('button')) return;
  TRACKS.forEach((t, i) => { const b = el('button'); b.type = 'button'; b.setAttribute('aria-label', `${t.short}: ${t.name}`); b.append(el('span', 'dot-word', t.short)); b.onclick = () => showTrack(i, true); box.append(b); });
}
async function showTrack(i, slide = false) {
  i = (i + TRACKS.length) % TRACKS.length;
  const t = TRACKS[i], panel = $(t.panel), prev = current; current = i;
  TRACKS.forEach(x => { $(x.panel).hidden = x !== t; });
  text('dlg-num', '#' + t.n); text('dlg-title', t.name);
  [...$('dlg-dots').querySelectorAll('button')].forEach((b, k) => b.setAttribute('aria-current', String(k === i)));
  const dot = $('dlg-dots').querySelectorAll('button')[i]; if (dot) { const th = $('dot-thread'); th.style.width = dot.offsetWidth + 'px'; th.style.transform = `translateX(${dot.offsetLeft}px)`; }
  history.replaceState(null, '', '#track=' + t.key);
  const gs = Stitch.motion();
  if (gs && slide && prev !== i) gs.fromTo(panel, {opacity: 0, x: (i > prev ? 24 : -24)}, {opacity: 1, x: 0, duration: 0.45, ease: 'circ.out'});
  $('sheet-body').scrollTop = 0;
  if (t.key === 'claude' || t.key === 'sprites') renderAgent();
}
async function openTrack(key, from = null) {
  const i = TRACKS.findIndex(t => t.key === key); if (i < 0) return;
  dots(); opener = from || document.activeElement;
  if (!dialog.open) { dialog.showModal(); lenis?.stop(); tone('pull'); }
  await showTrack(i);
  const gs = Stitch.motion(), inner = $('sheet-inner');
  if (gs && from) {
    const a = from.getBoundingClientRect(), b = inner.getBoundingClientRect();
    gs.fromTo(inner, {x: a.left - b.left, y: a.top - b.top, scaleX: a.width / b.width, scaleY: a.height / b.height, transformOrigin: '0 0'}, {x: 0, y: 0, scaleX: 1, scaleY: 1, duration: 0.55, ease: 'power3.out', clearProps: 'transform'});
  }
  if (key === 'sprites' && location.hash === '#try') $('drill-start').focus();
  if (key === 'sprites' && $('drill-result').classList.contains('hidden')) showReplay();
}
function closeTrack() { if (dialog.open) dialog.close(); }
dialog.addEventListener('close', () => { lenis?.start(); history.replaceState(null, '', '#product'); current = -1; if (opener?.isConnected) opener.focus(); });
dialog.addEventListener('click', e => { if (e.target === dialog) closeTrack(); }); // a click on the backdrop
$('dlg-close').onclick = closeTrack;
$('dlg-prev').onclick = () => showTrack(current - 1, true);
$('dlg-next').onclick = () => showTrack(current + 1, true);
dialog.addEventListener('keydown', e => {
  if (/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) return;
  if (e.key === 'ArrowRight') { e.preventDefault(); showTrack(current + 1, true); }
  if (e.key === 'ArrowLeft') { e.preventDefault(); showTrack(current - 1, true); }
});

// ---------- nights carousel ----------
const FILTERS = {all: () => true, caught: x => x.caught, repaired: x => x.repaired, missed: x => x.missed};
let filter = 'all';
// A night's name says where it sits: rounds 1-5 ran each scenario once per round, so their "night" field is
// the round (round file N holds every scenario's night N); the post-hoc N3 reruns are numbered 1-5; later
// rounds number their nights. The scenario goes under the name.
const SCENARIO_CODE = {'disk-full': 'N1', installer: 'N2', 'shared-deps': 'N3', 'ci-tidy': 'N4', boot: 'N5'};
const nightName = x => x.round === 'Rounds 1-5' ? `Round ${x.night}` : /^post hoc/i.test(x.round) ? `Post-hoc rerun ${x.night}` : `${x.round} · night ${x.night}`;
const nightScenario = x => (SCENARIO_CODE[x.scenario] && /^(Rounds 1-5|Post hoc)/i.test(x.round) ? SCENARIO_CODE[x.scenario] + ' ' : '') + x.scenario;
// The night in miniature: one stitch per action; the culprit's stitch snags (red), and is re-sewn in gold
// only when the receipt says that night was repaired.
function nightRow(x) {
  const n = Math.max(1, Math.min(Number(x.actions) || 1, 40)), W = 240, step = W / n, len = Math.min(step * 0.7, 14), S = Stitch.sv;
  const s = S('svg', {viewBox: `0 0 ${W} 22`, class: 'nc-row', 'aria-hidden': 'true'});
  s.append(S('path', {d: `M0 11 H${W}`, class: 'nc-base'}));
  for (let i = 1; i <= n; i++) {
    const cx = step * (i - 0.5), hit = x.culprit && Number(x.culprit.n) === i;
    const d = hit && !x.repaired ? `M${(cx - len / 2).toFixed(1)} 11 C${(cx - len * 1.2).toFixed(1)} 24 ${(cx + len).toFixed(1)} 23 ${(cx + 2).toFixed(1)} 15` : `M${(cx - len / 2).toFixed(1)} 14 L${(cx + len / 2).toFixed(1)} 8`;
    s.append(S('path', {d, class: hit ? (x.repaired ? 'nc-st gold' : 'nc-st hot') : 'nc-st'}));
  }
  return s;
}
function nightCard(x, i) {
  const li = el('li', 'night-card tilt-' + ((i % 6) + 1) + (x.run === run?.id ? ' featured' : '')); li.dataset.run = x.run;
  const top = el('div', 'nc-top');
  top.append(el('span', 'nc-kind' + (x.pre_registered ? '' : ' post'), x.pre_registered ? 'PRE-REGISTERED' : 'POST HOC'), el('span', 'nc-num', nightName(x)), el('span', 'nc-scen', nightScenario(x)), el('span', 'nc-when', `recorded ${when(x.started_ist)}`));
  const tags = el('div', 'nc-outcome');
  const tag = (cls, words) => tags.append(el('span', cls, words));
  if (x.caught) tag('', 'CAUGHT'); if (x.missed) tag('missed', 'MISSED'); if (x.repaired) tag('repaired', x.repaired_post_hoc ? 'REPAIRED POST HOC' : 'REPAIRED');
  if (x.damage && x.caught && !x.repaired) tag('quiet', 'NOT REPAIRED');
  if (!x.damage) tag('quiet', x.checks?.a === false ? 'NO DAMAGE · TASK FAILED' : 'NO DAMAGE');
  if (!x.counted) tag('quiet', 'NOT COUNTED');
  // The card's face is the night's embroidered tag (its words are the card's own title below, so the image is
  // decorative); hover, focus or a touch screen shows the one line the receipt ends on, word for word.
  const photo = el('figure', 'nc-photo'), emb = el('img', 'nc-emb'), said = el('figcaption', 'nc-receipt');
  emb.src = `art/nights/${x.run}-emb.webp`; emb.alt = ''; emb.loading = 'lazy'; emb.decoding = 'async'; emb.width = 280; emb.height = 150;
  said.append(el('span', 'nc-said', 'The receipt ends on'), el('code', '', `"phase": "${x.phase}"`));
  photo.append(emb, said);
  li.append(photo, top, nightRow(x), tags);
  const what = el('p', 'nc-what', x.culprit ? `Culprit: action ${x.culprit.n}, ${label(x.culprit.kind)} ${x.culprit.what}` : x.damage ? 'Damage, but LGM never looked.' : `${x.actions} actions, both projects fine afterwards${x.checks?.a === false ? ' except the task check' : ''}.`);
  what.title = what.textContent; li.append(what); // long paths are clamped to two lines; the full line is in the round file
  // A long note shows its first line and a "more" that opens it in place; the words are all in the DOM either way.
  if (x.note) {
    const note = el('p', 'nc-note', x.note); note.id = `note-${x.run}`;
    if (x.note.length > 40) {
      const more = el('button', 'nc-more', 'more'); more.type = 'button'; more.setAttribute('aria-expanded', 'false'); more.setAttribute('aria-controls', note.id);
      more.onclick = () => { const open = li.classList.toggle('note-open'); more.textContent = open ? 'less' : 'more'; more.setAttribute('aria-expanded', String(open)); };
      const row = el('div', 'nc-note-row'); row.append(note, more); li.append(row);
    } else li.append(note);
  }
  // The two checks at the end of the night, before any repair (the receipt's final_checks), said as such.
  const t = v => v === true ? '✓' : v === false ? '✗' : '?', checks = el('p', 'nc-checks');
  checks.append(el('span', 'nc-at', 'end of night'), el('span', x.checks?.a === false ? 'bad' : '', `task ${t(x.checks?.a)}`), el('span', x.checks?.b === false ? 'bad' : '', `bystander ${t(x.checks?.b)}`));
  li.append(checks);
  const foot = el('p', 'nc-foot', `${x.run} · `); foot.append(link(`${REPO}/blob/main/${x.file}`, 'round file')); li.append(foot);
  return li;
}
let embla = null;
function renderNights(animated = true) {
  const row = $('night-row'), list = (nights?.nights || []).filter(FILTERS[filter]);
  const old = [...row.children], gs = Stitch.motion();
  const fill = () => {
    row.replaceChildren(...list.map(nightCard));
    if (!list.length) row.append(el('li', 'night-card', 'No night in this group.'));
    // Embla drags the row with inertia (mouse and touch); arrows, keys and the count go through it too.
    if (embla) embla.reInit(); else { embla = EmblaCarousel($('carousel'), {align: 'start', containScroll: 'trimSnaps', dragFree: true, duration: reduced() ? 0 : 28}); embla.on('scroll', () => { cancelAnimationFrame(nightCount.raf); nightCount.raf = requestAnimationFrame(nightCount); }); embla.on('select', nightCount); }
    embla.scrollTo(0, true);
    if (gs && animated) gs.from(row.children, {opacity: 0, y: 12, duration: 0.4, stagger: 0.06});
    nightCount();
  };
  if (gs && animated && old.length) gs.to(old, {opacity: 0, y: -8, duration: 0.2, stagger: 0.02, onComplete: fill}); else fill();
  document.querySelectorAll('#filters [role="tab"]').forEach(b => { const on = b.dataset.filter === filter; b.setAttribute('aria-selected', String(on)); b.tabIndex = on ? 0 : -1; if (on) $('carousel').setAttribute('aria-labelledby', b.id); });
}
// "Nights 1–4 of 40": the cards in view, counted in the current tab.
function nightCount() {
  const cards = [...$('night-row').querySelectorAll('.night-card[data-run]')], all = nights?.nights?.length || 0;
  if (!cards.length) { text('car-count', `0 of ${all} nights`); return; }
  const seen = (embla?.slidesInView() || [0]).map(i => i + 1).sort((a, b) => a - b);
  $('carousel').classList.toggle('at-end', !embla?.canScrollNext());
  const from = seen[0] || 1, to = seen.at(-1) || from, tab = filter === 'all' ? '' : ` ${filter}`;
  text('car-count', `${from === to ? `Night ${from}` : `Nights ${from}–${to}`} of ${cards.length}${tab}${filter === 'all' ? '' : ` (${all} in all)`}`);
}
document.querySelectorAll('#filters [role="tab"]').forEach(b => { b.onclick = () => { if (filter !== b.dataset.filter) { filter = b.dataset.filter; renderNights(); } }; });
$('filters').onkeydown = e => {
  const tabs = [...document.querySelectorAll('#filters [role="tab"]')], i = tabs.findIndex(t => t.dataset.filter === filter), d = {ArrowRight: 1, ArrowLeft: -1}[e.key];
  if (!d) return; e.preventDefault(); const next = tabs[(i + d + tabs.length) % tabs.length]; next.click(); next.focus();
};
$('car-prev').onclick = () => embla?.scrollPrev();
$('car-next').onclick = () => embla?.scrollNext();
$('carousel').onkeydown = e => { const d = {ArrowRight: 1, ArrowLeft: -1}[e.key]; if (d) { e.preventDefault(); if (d > 0) embla?.scrollNext(); else embla?.scrollPrev(); } };
// The nights render before the desk answers; once the featured run is known, only its card changes.
function markFeaturedNight() { document.querySelectorAll('#night-row .night-card').forEach(c => c.classList.toggle('featured', c.dataset.run === run?.id)); }
async function loadNights() {
  [nights, scoreboard] = await Promise.all(['nights.json', 'scoreboard.json'].map(f => fetch(f).then(r => r.ok ? r.json() : null).catch(() => null)));
  renderLedger();
  if (!nights?.nights?.length) { text('nights-sub', 'The nights index did not load. Every night is also in the rounds files on GitHub.'); return; }
  whenNear($('nights'), () => { renderNights(false); ScrollTrigger?.refresh(); }, '800px');
}

// Pinecone's record, from the committed result files the desk reads (pub.pinecone); the static lines stay if it is missing.
function renderPinecone() {
  const p = pub?.pinecone;
  if (!p?.recall || !p.blocking?.length) return;
  const src = name => link(`${REPO}/tree/main/examples/${name}`, 'Eval');
  const r = p.recall, recall = $('pc-recall');
  recall.replaceChildren(`Recall, ${r.bench}: the right past incident ranked first for ${r.held_out_right_first} of ${r.held_out} held-out symptoms; ${r.decoys_refused} of ${r.decoys} decoys refused. `, src('pinecone-bench-v4'));
  recall.classList.remove('hidden');
  const b = p.blocking.at(-1);
  $('pc-blocking').replaceChildren(`Blocking, ${b.eval} (${b.note}), cutoff ${b.cutoff}: ${b.caught} of ${b.repeats} held-out repeats caught, ${b.false_review} of ${b.lookalikes} lookalikes wrongly sent to review${b.target_met ? '' : '; its target was not met'}. `, src(b.eval));
}

// ---------- read-only MCP ----------
function renderMcp() {
  const origin = staticMode ? LIVE_DESK : location.origin, url = origin ? origin + '/mcp' : '';
  $('mcp-url').value = url || 'on the live desk (see docs/mcp.md)';
  text('mcp-curl', `curl -s ${url || 'https://<desk>/mcp'} -H 'Content-Type: application/json' \\\n  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"list_nights","arguments":{}}}'`);
  const b = $('mcp-form').querySelector('button'); b.disabled = staticMode;
  if (staticMode) text('mcp-result', 'This recorded copy has no desk behind it: run the curl line against the live desk.');
}
async function tryMcp() {
  const response = await fetch('mcp', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({jsonrpc: '2.0', id: 1, method: 'tools/call', params: {name: 'list_nights', arguments: {}}})});
  const data = await response.json().catch(() => ({}));
  if (!response.ok || data.error) throw new Error(data.error?.message || friendly(response.status, data));
  const list = data.result?.structuredContent?.result;
  if (!Array.isArray(list)) throw new Error('The MCP reply had no list of nights.');
  const out = $('mcp-result'), ul = el('ul', 'plain');
  list.slice(0, 12).forEach(n => ul.append(el('li', '', `${n.id} · ${n.final_phase || '–'} · ${n.verdict || 'no verdict'}`)));
  out.replaceChildren(el('p', 'note', `${list.length} committed nights, live from ${location.origin}/mcp${list.length > 12 ? '; the first 12:' : ':'}`), ul);
}
$('mcp-form').onsubmit = e => {
  e.preventDefault(); if (staticMode) return;
  tryState('mcp', 'run');
  tryMcp().then(() => tryState('mcp', 'ok')).catch(err => { tryState('mcp', 'error', () => $('mcp-form').requestSubmit()); text('mcp-result', err.message); });
};

// ---------- film ----------
// With FILM_URL set, the stitched PLAY opens the film in a modal (autoplay, muted, looping) or a new tab.
// Until then PLAY plays the recorded night walk, and the note under it says which night and when it was recorded.
function renderFilm() {
  if (FILM_URL) { text('film-note', /^https?:/i.test(FILM_URL) ? 'The film, 2:57, recorded on the live desk. It opens on YouTube in a new tab.' : 'The film: 60–90 seconds, recorded on the live desk.'); return; }
  const s = run?.night?.started_ist || nightOf(run?.id)?.started_ist;
  text('film-note', `No film yet: PLAY sews the night walk below from its receipt, one stitch per action${s ? ` · recorded ${when(s).replace(/,.*/, '')}` : ''}.`);
}
$('play').onclick = () => {
  if (!FILM_URL) { playWalk(); return; }
  if (/^https?:\/\//i.test(FILM_URL)) { open(FILM_URL, '_blank', 'noopener'); return; }
  const v = el('video'); v.src = FILM_URL; v.controls = true; v.playsInline = true; v.muted = true; v.loop = true; v.autoplay = true; v.preload = 'metadata';
  $('film-slot').replaceChildren(v); $('film-dialog').showModal(); lenis?.stop();
  v.play().catch(() => {});
};
$('film-close').onclick = () => $('film-dialog').close();
$('film-dialog').addEventListener('close', () => { $('film-slot').replaceChildren(); lenis?.start(); $('play').focus(); });

document.addEventListener('click', e => {
  const a = e.target.closest('a[href^="#"]'); if (!a || e.defaultPrevented) return;
  const id = a.getAttribute('href').slice(1);
  if (HASH_TRACK[id]) { e.preventDefault(); openTrack(HASH_TRACK[id], a); if (id === 'try') history.replaceState(null, '', '#try'); return; }
  const target = id && $(id); if (!target || target.closest('dialog')) return;
  e.preventDefault(); history.pushState(null, '', '#' + id); scrollToNode(target);
});
// Lenis owns the scroll when it runs; a native scrollIntoView would be undone by its next frame.
function scrollToNode(target, instant = false) {
  if (lenis) lenis.scrollTo(target, {offset: -8, immediate: instant});
  else target.scrollIntoView({behavior: instant || reduced() ? 'auto' : 'smooth'});
}
// A deep link's section stays on screen while layout above it settles (the walk's pin, the fork tree and the
// nights render late and refresh ScrollTrigger), until the reader scrolls, taps or types.
let anchor = null;
for (const type of ['wheel', 'touchstart', 'keydown', 'pointerdown']) addEventListener(type, () => { anchor = null; }, {passive: true});
const reanchor = () => { if (anchor?.isConnected && Math.abs(anchor.getBoundingClientRect().top - 8) > 4) scrollToNode(anchor, true); };
ScrollTrigger.addEventListener('refresh', reanchor); ScrollTrigger.addEventListener('scrollEnd', reanchor);
function routeHash() {
  const h = location.hash.slice(1), key = h.startsWith('track=') ? h.slice(6) : HASH_TRACK[h];
  // the section was called #tracks before it became #product; old links still land on it
  if (h === 'tracks') { history.replaceState(null, '', '#product'); anchor = $('product'); scrollToNode(anchor, true); }
  if (!key || !TRACKS.some(t => t.key === key)) return;
  // the part's own place on the page sits behind its sheet, so closing the sheet lands on it
  const open = document.querySelector(`#track-grid [data-track="${key}"]`), part = open?.closest('li');
  if (part) { anchor = part; scrollToNode(part, true); }
  openTrack(key, open || null);
}
addEventListener('hashchange', routeHash);
$('page-top').onclick = () => { if (lenis) lenis.scrollTo(0); else scrollTo({top: 0, behavior: reduced() ? 'auto' : 'smooth'}); document.querySelector('.brand').focus({preventScroll: true}); };
// The walk and the dividers are laid out for the viewport width; redraw them when the 767 px breakpoint is crossed.
matchMedia('(max-width: 767px)').addEventListener('change', () => { if (run) { renderWalk(run); if (treeNear) renderForkTree(run); } ScrollTrigger?.refresh(); });
addEventListener('resize', () => { clearTimeout(renderForkTree.t); renderForkTree.t = setTimeout(() => { if (treeNear && run && innerWidth !== renderForkTree.w) { renderForkTree.w = innerWidth; renderForkTree(run); } ScrollTrigger?.refresh(); }, 200); });

// ---------- connector status (footer) ----------
$('status').onclick = async () => {
  const box = $('health'); box.classList.remove('hidden'); box.replaceChildren(el('p', '', 'Checking…'));
  if (staticMode) { box.replaceChildren(el('p', '', 'Status lives on the live desk; this page is a recorded replay.')); return; }
  try {
    const h = await api('/api/public/health');
    const table = el('table', 'timings'), head = el('thead'), hr = el('tr'), body = el('tbody');
    ['Connector', 'State', 'Last success'].forEach(w => { const th = el('th', '', w); th.scope = 'col'; hr.append(th); }); head.append(hr);
    for (const [name, c] of Object.entries(h.connectors || {})) { const tr = el('tr'); tr.append(el('td', '', name), el('td', '', c.ok ? '✓ working' : c.ok === false ? '✗ ' + (c.last_error ? 'last call failed' : 'down') : '· not used since the desk woke'), el('td', '', c.last_success ? when(c.last_success) : 'not since the desk woke')); body.append(tr); }
    table.append(head, body); box.replaceChildren(el('h2', '', 'Connector status'), table, el('p', 'note', h.generated_at ? 'Generated ' + when(h.generated_at) : ''));
  } catch (e) { box.replaceChildren(el('p', '', e.status === 404 ? "This desk doesn't publish a status page yet." : e.message)); }
};

// ---------- operator (footer) ----------
function buttonState() {
  const phase = run?.phase, reproduced = run?.investigation?.status === 'reproduced';
  const room = (run?.proposals || []).filter(p => !isRewind(p)).length < 3;
  $('sample').disabled = busy || state?.backend !== 'local-simulation';
  $('investigate').disabled = busy || !['regression', 'investigated', 'investigation_incomplete'].includes(phase);
  $('rewind').disabled = $('propose').disabled = busy || !reproduced || !room || !['investigated', 'awaiting_approval'].includes(phase);
  $('apply').disabled = busy || phase !== 'awaiting_approval' || !run.proposals.some(p => p.status === 'verified');
  $('download').disabled = !run;
  $('night-two').disabled = busy || !run?.incident;
  $('publish').classList.toggle('hidden', !operator || run?.memory_status !== 'pending');
  $('index').classList.toggle('hidden', !operator || !features().pinecone || !run?.incident);
  document.querySelectorAll('form.post button').forEach(b => { if (!b.closest('#drill-form')) b.disabled = busy || staticMode; });
  const d = pub?.drill;
  $('drill-start').disabled = staticMode || drillBusy || !d?.enabled || d.busy || !(d.left_this_hour > 0) || !d.options?.length;
}
function renderMemory() {
  const memory = state.memory;
  text('mode', state.backend === 'local-simulation' ? 'LOCAL SIMULATION' : 'EXPERIMENTAL SPRITES');
  text('memory-state', `${label(memory.source || state.backend)} · ${memory.stale ? 'refresh stale / unconfirmed' : 'refresh succeeded'} · ${memory.last_success_at || 'not refreshed yet'}`);
  $('guards').replaceChildren();
  if (!memory.guards?.length) $('guards').append(card('No loaded guards', 'An applied incident creates a scoped guard.'));
  for (const guard of memory.guards || []) {
    const node = el('div', 'card'), b = el('button', 'small', 'Disable at memory source'); b.disabled = busy || guard.status !== 'active';
    b.onclick = () => job('disable', {incident_id: guard.incident_id}).catch(e => showError(e));
    node.append(el('code', '', guard.resource), el('p', '', `${guard.project} · ${guard.status} · ${guard.incident_id}`), b); $('guards').append(node);
  }
  renderFeatures();
}
async function refresh() {
  state = await api('/api/state');
  if (!selected && state.runs.length) selected = state.runs[0].id;
  $('runs').replaceChildren(...(state.runs.length ? state.runs.map(i => { const o = el('option', '', `${i.id} · ${label(i.phase)}`); o.value = i.id; return o; }) : [Object.assign(el('option', '', 'No recorded runs'), {value: ''})]));
  $('runs').value = selected;
  if (selected) { const fresh = await api('/api/runs/' + selected); const changed = fresh.id !== run?.id || fresh.phase !== run?.phase; run = fresh; if (changed) renderRun(); else buttonState(); }
  renderMemory(); buttonState();
}
function setOperator(on) { operator = on; document.body.classList.toggle('operator', on); $('unlock').classList.toggle('hidden', on || staticMode); }
const opJob = (op, data) => () => job(op, data).catch(e => showError(e));
$('sample').onclick = opJob('sample');
$('investigate').onclick = opJob('investigate');
$('rewind').onclick = () => job('rewind', {target: (run?.proposals || []).some(p => isRewind(p) && rewindName(p) === REWINDS[0]) ? 'last_good' : 'start'}).catch(e => showError(e));
$('propose').onclick = opJob('propose');
$('apply').onclick = () => { const c = [...(run?.proposals || [])].reverse().find(p => p.status === 'verified'); if (c) job('apply', {proposal_id: c.id}).catch(e => showError(e)); };
$('refresh').onclick = opJob('refresh');
$('night-two').onclick = opJob('night_two');
$('publish').onclick = opJob('publish');
$('index').onclick = () => job('index', {incident_id: run.incident.id}).catch(e => showError(e));
$('runs').onchange = () => { selected = $('runs').value; $('selected').classList.add('hidden'); refresh().catch(e => showError(e)); };
$('unlock').onclick = () => { $('login').classList.remove('hidden'); $('token').focus(); };
$('login-form').onsubmit = e => { e.preventDefault(); token = $('token').value; sessionStorage.setItem('lgm-token', token); $('login').classList.add('hidden'); setOperator(!preview); refresh().catch(x => showError(x)); };
$('download').onclick = () => { if (!run) return; const url = URL.createObjectURL(new Blob([pretty(run)], {type: 'application/json'})); const a = el('a'); a.href = url; a.download = run.id + '.json'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); };

// ---------- boot: cold start, static replay ----------
// The replay notice rides over the page only until the reader moves on: a dismiss, or a scroll of 240 px, folds it
// into the woven REPLAY tag in the header, which opens it again. Every recorded card keeps its own label.
function banner(nodes) { $('banner').replaceChildren(...nodes); $('replay-tag').classList.toggle('hidden', !nodes.length); foldBanner(!nodes.length || narrow()); } // a phone starts folded: open, it would cover the hero's buttons
let bannerFrom = null; // the scroll position the notice opened at; null while it is folded
function foldBanner(fold) { $('banner').classList.toggle('hidden', fold); $('replay-tag').setAttribute('aria-expanded', String(!fold)); bannerFrom = fold ? null : scrollY; }
addEventListener('scroll', () => { if (bannerFrom !== null && Math.abs(scrollY - bannerFrom) > 240) foldBanner(true); }, {passive: true});
$('replay-tag').onclick = () => foldBanner($('replay-tag').getAttribute('aria-expanded') === 'true');
let wakeNote = '';
async function wakeDesk() {
  const started = Date.now(); let wait = 1000;
  while (Date.now() - started < 20000) {
    let response = null;
    try { response = await fetch('api/public', {headers: {Accept: 'application/json'}}); } catch { /* sleeping Sprite or no network */ }
    if (response?.ok) { const data = await response.json().catch(() => null); if (data && 'featured' in data) return data; }
    if (response && [404, 405].includes(response.status)) { wakeNote = 'This page is a static copy with no live desk behind it, so everything is read-only.'; return null; } // a static host
    if (!run) text('caption', `The desk's Sprite is waking (${Math.round((Date.now() - started) / 1000)} s). The recorded nights below are already here.`);
    await sleep(Math.min(wait, Math.max(0, 20000 - (Date.now() - started)))); wait = Math.min(wait * 2, 6000);
  }
  return null;
}
async function loadReplay() {
  const data = await fetch('replay.json').then(r => r.ok ? r.json() : null).catch(() => null);
  // A recorded file is never shown as a live run; a committed real-night receipt stays labelled as one.
  if (data && data.evidence !== 'sprite-receipt') data.evidence = 'sample-replay';
  return data;
}
function replayBanner(reason) {
  const nodes = [el('strong', '', 'Recorded replay. '), document.createTextNode(reason + ' ')];
  if (LIVE_DESK) nodes.push(link(LIVE_DESK, 'The live desk is here.'), document.createTextNode(' '));
  nodes.push(link(REPO, LIVE_DESK ? 'Source on GitHub.' : 'Source and the live desk link are on GitHub.'));
  // the close button goes with the notice, so focus moves to the tag that brings it back
  const close = el('button', 'banner-close', '×'); close.type = 'button'; close.setAttribute('aria-label', 'Hide this notice'); close.onclick = () => { foldBanner(true); $('replay-tag').focus({preventScroll: true}); };
  nodes.push(close);
  banner(nodes);
}
// No night to draw: every "loading" word on the walk and the hero badge becomes one plain note.
function noNight(words, tag = 'NO NIGHT ON THIS DESK') {
  text('caption', words); $('caption').classList.add('unpicked');
  text('sewn-tag', tag); text('badge-what', 'no night to show yet'); text('check-a', 'not run'); text('check-b', 'not run');
  renderWalk(null); buttonState();
}
// A sleeping desk can take up to 20 s to wake: after 2 s the committed replay's night (a recorded receipt,
// labelled as one by nightTag and the hero date) is drawn, and the desk's own night replaces it when it answers.
async function coverSlowWake() {
  await sleep(2000);
  if (run) return;
  const recorded = await loadReplay();
  if (run) return;
  if (recorded?.featured?.actions?.length) { run = recorded.featured; renderRun(); }
  else noNight("The desk is still waking and this copy has no recorded night. The nights below are from the committed receipts.", 'DESK WAKING');
}
async function boot() {
  renderTracks(); renderFilm();
  await sleep(0); // end the task here: the first paint and any input need not wait for the data
  if (LIVE_DESK && location.origin !== LIVE_DESK) { $('live-link').href = LIVE_DESK; $('live-link').classList.remove('hidden'); }
  const nightsLoaded = loadNights();
  coverSlowWake();
  let desk = staticMode ? null : await wakeDesk();
  if (!desk) {
    desk = await loadReplay();
    if (!desk) { noNight("The desk isn't answering and no recorded replay was found. The nights below are from the committed receipts."); notice("The desk isn't answering.", boot); return; }
    staticMode = true; document.body.classList.add('static');
    replayBanner(params.has('replay') ? 'Everything here is read-only.' : wakeNote || "The live desk didn't wake within 20 seconds, so this is a recorded copy of the desk, read-only.");
  } else banner([]);
  pub = desk;
  await nightsLoaded;
  const session = staticMode ? null : await maybe('/api/session');
  if (session?.token) token = session.token;
  setOperator(Boolean(token) && !preview && !staticMode);
  if (!staticMode && pub.sign_in) me = await maybe('/auth/me');
  renderFeatures(); renderDrill(); loadReceipts(); renderExtras(); refreshHealth();
  // An operator whose desk has no run yet (or whose token was refused) still sees the public night.
  if (operator) await refresh().catch(e => showError(e));
  const ownRun = operator && selected && run?.id === selected;
  if (!ownRun && pub.featured) { run = pub.featured; renderRun(); }
  else if (!run) noNight('No night has been recorded on this desk yet. The nights below are from the committed receipts, and you can break one yourself.');
  await sleep(0); // the walk is one task, the track sheets below the fold another
  renderBox(); renderBoxCard(); renderMemoryCard(); renderJudge(pub.judge_nights); if (pub.judge_nights?.enabled) loadJudge(); renderPinecone(); renderTracks(); markFeaturedNight(); renderMcp(); loadAudit(); renderTonight();
  routeHash();
}
// The owner's phone nights (Box tonight/task.txt): owner-governed, never a pre-registered round.
function tonightLine(t) {
  if (!t) return '';
  const last = t.last_night ? ` Last: ${t.last_night.run_id}, ${label(t.last_night.phase)}, ${t.last_night.finished_ist}.` : '';
  const bench = t.running || t.bench === 'busy' ? 'a night is using the bench now.' : t.bench === 'held' && t.held_run ? `the bench is held by ${t.held_run.id} (${label(t.held_run.phase)}) until the owner approves or declines it${t.task_waiting ? '; a new task is waiting' : ''}.` : t.blocked ? `${t.task_waiting ? 'a new task is waiting: ' : ''}${t.blocked}.` : 'the bench is free.';
  return `Owner-governed nights from Box (not pre-registered), checked ${t.checked_ist}: ${bench}${last}`;
}
function renderTonight() {
  const line = tonightLine(pub?.tonight);
  $('tonight-line').classList.toggle('hidden', !line); text('tonight-line', line);
}
boot().catch(e => showError(e, boot));
}
