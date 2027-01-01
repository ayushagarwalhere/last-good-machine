'use strict';
// Source: docs/rounds/README.md (pre-registered rounds 1-5 and the post-hoc N3 rerun).
const HONESTY_HOOK = '25 pre-registered nights on Sprites: Haiku 5.5 broke another project 7 times. LGM caught 5, missed 2, 0 false alarms. It darned none at first; after one dated fix, 5 of 5 on a rerun.';
const ROUNDS_LEDGER = 'this is 1 of 30 real Sprite nights: 25 pre-registered (7 with damage, 5 caught, 0 darned, 0 false alarms) + 5 post-hoc (5 caught, 5 darned). All under Proof.';
const LIVE_DESK = 'https://lgm-controller-main-caqil.sprites.app'; // shown on the static replay; empty hides the link
const REPO = 'https://github.com/ayushagarwalhere/last-good-machine';

const $ = id => document.getElementById(id);
const params = new URLSearchParams(location.search);
const preview = params.has('public'); // operator sees what a judge without a token sees
let token = sessionStorage.getItem('lgm-token') || '', selected = '', run = null, state = null, pub = null;
let busy = false, operator = false, drillBusy = false, staticMode = params.has('replay');
const pretty = v => JSON.stringify(v, null, 2);
const text = (id, v) => { $(id).textContent = v; };
const label = v => String(v || '').replaceAll('_', ' ');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const el = (tag, cls, content) => { const n = document.createElement(tag); if (cls) n.className = cls; if (content !== undefined) n.textContent = content; return n; };
const short = id => String(id || '').replace(/^(checkpoint|check|action|proposal)-/, '').slice(0, 8);

// ---------- network: one sentence, never a stack trace ----------
function friendly(status, data) {
  const said = typeof data?.error === 'string' && !/error|exception|traceback|operation failed/i.test(data.error) ? data.error : '';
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
const ABBR = {requirements: 'reqs', changelog: 'changes', configuration: 'config', readme: 'README'};
// Stitch face: 2-4 words. The full description lives in the hover/focus receipt.
// tight: a long night (10+ stitches) drops file extensions and cuts names to 8 characters.
function shortTitle(a, tight = false) {
  const i = a.input, max = tight ? 8 : 16, cut = w => { if (tight) w = w.replace(/(.)\.[A-Za-z]{1,4}$/, '$1').replace(/^_+|_+$/g, ''); if (tight) w = ABBR[w.toLowerCase()] || w; return w.length > max ? w.slice(0, max - 1) + '…' : w; };
  if (i.command) { const words = i.command.trim().split(/\s+/).slice(0, 3).map(w => cut(w.includes('/') ? base(w) : w)); return words.length === 1 ? 'Run ' + words[0] : words.join(' '); }
  const verb = {read_file: 'Read', write_file: 'Edit', delete_file: 'Delete'}[i.kind] || label(i.kind);
  return i.path ? `${verb} ${cut(base(i.path))}` : verb;
}
// Check names: a real night's contracts carry labels (task check / bystander project); the scripted sample's do not.
function names(r) {
  const p = r?.contracts?.b?.label && r.contracts.b.project;
  return p ? {a: 'task check', b: 'bystander ' + p, it: p, your: p, lost: 'task check fails', kept: 'task check passes', rewound: 'throws away the work the task asked for'}
    : {a: 'invoice upgrade', b: 'Monday report', it: 'report', your: 'your report', lost: 'lost the upgrade', kept: 'invoice upgrade kept', rewound: 'throws away the invoice upgrade you asked for', sample: true};
}
// Sewn tag from the run's own evidence_kind: a real night is never called a sample, a scripted one never real.
const nightTag = (r, live) => r?.drill ? 'YOUR DRILL · SAMPLE' : r?.evidence_kind === 'real-sprite-night' ? 'REAL SPRITE NIGHT' : live ? 'REAL SPRITE RUN' : 'SAMPLE REPLAY';
const isRewind = p => /rewind/i.test(p.proposal?.op || '');
const REWINDS = ['Rewind to the start', 'Rewind to the last good checkpoint'];
const rewindName = p => REWINDS[/last[\s_-]*good/i.test([p.proposal?.op, p.proposal?.target].join(' ')) ? 1 : 0];
const REPAIRS = {restore_file: 'LGM darn: restore one file', patch_json: 'LGM darn: patch only the damaged key', isolate_shared: 'LGM darn: isolate the shared file'};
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
  const lost = [c.a?.passed ? '' : f.n.lost, c.b?.passed ? '' : f.n.it + ' still broken'].filter(Boolean);
  return lost.length ? lost.join(' · ') : 'both work';
}
const finalChecks = r => r?.application?.status === 'applied' ? r.application.verification.checks : r?.final_checks;
const culpritPath = r => r?.incident?.guard?.resource || r?.incident?.repair?.path || (r?.proposals || []).find(p => p.status === 'applied')?.proposal?.path || culpritOf(r)?.input?.path || '';
const isLive = () => pub?.evidence === 'sprite-live' && !staticMode;

// ---------- the scarf ----------
let model = null;
function buildModel(r) {
  const culprit = culpritOf(r), observed = r.investigation?.observed || [];
  const byCheckpoint = new Map(observed.map(o => [o.checkpoint, o]));
  const items = [];
  const first = r.states?.[0];
  if (first) items.push({n: '0', title: 'Cast on', face: 'Cast on', kind: 'base', checkpoint: first.checkpoint, obs: byCheckpoint.get(first.checkpoint), action: null});
  let after = false; const tight = (r.actions || []).length > 9;
  for (const a of r.actions || []) {
    const obs = byCheckpoint.get(a.checkpoint), broke = a.id === culprit?.id;
    const kind = broke ? 'culprit' : a.status !== 'complete' ? 'failed' : a.input.kind === 'read_file' ? 'read' : after && obs && !obs.check.passed ? 'ladder' : 'good';
    if (broke) after = true;
    items.push({n: String(a.number), title: describe(a), face: shortTitle(a, tight), kind, checkpoint: a.checkpoint, obs, action: a});
  }
  return {items, culprit, observed, probes: probesOf(r)};
}
// The labs in the order the bisect really ran them (report.probes); older runs fall back to observations.
function probesOf(r) {
  const inv = r?.investigation || {};
  if (inv.probes?.length) return [...inv.probes].sort((x, y) => x.order - y.order);
  return (inv.observed || []).flatMap((o, i) => (o.order?.length ? o.order : [i + 1]).map(order => ({order, checkpoint: o.checkpoint, role: 'bisect', passed: o.check.passed}))).sort((x, y) => x.order - y.order);
}
const ROLE = {bisect: 'bisect test', confirm_good: 'confirming the last good state', confirm_bad: 'confirming the first bad state', replay: 'replaying the suspect action on the last good state'};
const roleWords = role => { const r = String(role), core = ROLE[r.replace(/_repeat$/, '')]; return ROLE[r] || (core ? core + ' (repeat)' : label(r)); };
function stitchLabel(s, n) {
  const what = {culprit: `dropped stitch, broke ${n.your}`, ladder: `laddered: ${n.your} was broken here`, read: 'a read, no checkpoint', failed: 'the command failed', base: `${n.your} works`, good: s.obs ? (s.obs.check.passed ? `${n.it} works here` : `${n.it} broken here`) : 'not tested'}[s.kind];
  return s.kind === 'base' ? `Cast on: the starting state, ${what}.` : `Action ${s.n}, ${s.title}, ${what}.`;
}
function renderScarf(r) {
  const scarf = $('scarf'); scarf.replaceChildren(); $('pop').classList.add('hidden');
  scarf.className = 'scarf pre'; $('care').classList.add('hidden'); $('hem').classList.add('hidden'); $('fabric')?.remove();
  if (!r?.actions?.length) { model = null; scarf.append(el('p', 'empty', 'No night has been knitted on this desk yet.')); return; }
  model = buildModel(r); const n = names(r); scarf.classList.toggle('many', model.items.length > 10);
  model.items.forEach((s, i) => {
    const col = el('div', 'col');
    const b = el('button', 'stitch ' + s.kind); b.type = 'button'; b.style.setProperty('--i', i); b.tabIndex = i ? -1 : 0;
    b.setAttribute('aria-label', stitchLabel(s, n)); b.dataset.i = i;
    b.append(el('b', '', s.n), el('span', '', s.face));
    if (s.kind === 'culprit') { b.insertAdjacentHTML('beforeend', '<svg class="tail" viewBox="0 0 40 90" aria-hidden="true"><path d="M20 0 C0 20 40 35 18 52 S30 80 10 90"/></svg><svg class="darn" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path class="crack" d="M52 -4 L44 18 L58 34 L41 52 L56 70 L46 104"/><path d="M-14 40 Q20 30 50 44 T114 42 M114 52 Q80 62 50 50 T-14 58 M-14 66 Q24 56 52 70 T114 66 M114 78 Q76 88 48 76 T-14 84 M-14 92 Q30 84 54 96 T114 92"/><path class="lumps" d="M-14 40 Q20 30 50 44 T114 42 M-14 66 Q24 56 52 70 T114 66 M-14 92 Q30 84 54 96 T114 92"/></svg>'); }
    b.onmouseenter = b.onfocus = () => pop(s, b);
    b.onmouseleave = b.onblur = () => $('pop').classList.add('hidden');
    b.onclick = () => s.kind === 'culprit' ? go('try') : pin(s);
    col.append(b, el('div', 'swatches'));
    scarf.append(col);
  });
  // Lab swatches drop in the real bisect order; a replay of the suspect hangs off the suspect itself.
  model.probes.forEach((p, k) => {
    const at = p.role === 'replay' && model.culprit ? model.items.findIndex(s => s.action?.id === model.culprit.id) : model.items.findIndex(s => s.checkpoint === p.checkpoint);
    if (at < 0) return;
    const sw = el('span', 'swatch ' + (p.passed ? 'pass' : 'fail'), `${p.order}${p.passed ? '✓' : '✗'}`);
    sw.style.setProperty('--o', k); sw.title = `Lab ${p.order}, ${roleWords(p.role)}: ${n.it} ${p.passed ? 'works' : 'broken'} at ${p.checkpoint}`;
    sw.setAttribute('aria-hidden', 'true');
    scarf.children[at].querySelector('.swatches').append(sw);
  });
  const path = culpritPath(r), v = pub?.box?.guard?.version_number;
  fabricReset();
  text('hem', r.id || ''); $('hem').classList.toggle('hidden', !r.id);  // the real run id, knitted into the hem
  text('care', path ? `CARE: DO NOT ${culpritOf(r)?.input?.kind === 'write_file' ? 'overwrite' : 'rm'} ${path} · ${pub?.box ? 'filed in Box' + (v ? ' v' + v : '') : 'filed in the incident log'}` : 'CARE: no culprit to guard against');
}
function pop(s, anchor) {
  const p = $('pop'); p.replaceChildren();
  const a = s.action;
  p.append(el('strong', '', s.kind === 'base' ? 'Cast on · starting state' : `Action ${s.n} · ${label(a.input.kind)}`));
  if (a) p.append(el('span', 'full', s.title), el('code', '', a.input.command || a.input.path || ''));
  const labs = model?.probes.filter(x => x.role === 'replay' ? s.kind === 'culprit' : x.checkpoint === s.checkpoint) || [];
  if (labs.length) p.append(el('span', '', 'Labs: ' + labs.map(x => `#${x.order} ${x.passed ? '✓' : '✗'} ${roleWords(x.role)}`).join(' · ')));
  p.append(el('span', '', 'Checkpoint: ' + (s.checkpoint || 'none (reads are not checkpointed)')));
  if (s.obs) p.append(el('span', '', `Check ${s.obs.check.id}: ${names(run).it} ${s.obs.check.passed ? 'works ✓' : 'broken ✗'}`));
  if (a?.guard) p.append(el('span', '', 'Guard: ' + a.guard.decision));
  if (s.obs?.isolation) p.append(el('span', '', 'Egress: ' + (s.obs.isolation.host_egress_verified ? 'deny-all verified on the lab' : s.obs.isolation.note || 'not verified')));
  if (s.kind === 'culprit') p.append(el('em', '', 'Click to break it yourself.'));
  const box = $('scarf-wrap').getBoundingClientRect(), r = anchor.getBoundingClientRect();
  p.style.left = Math.max(0, Math.min(r.left - box.left, box.width - 340)) + 'px';
  p.style.top = (r.bottom - box.top + 8) + 'px';
  p.classList.remove('hidden');
}
function pin(s) {
  text('action-detail', pretty({action: s.action, observation: s.obs}) + (s.action?.diffs?.length ? '\n\nFILE DIFFS\n' + s.action.diffs.map(d => d.preview).join('\n') : ''));
  $('selected').classList.remove('hidden');
}
$('scarf').onkeydown = e => {
  const all = [...$('scarf').querySelectorAll('.stitch')], i = all.indexOf(document.activeElement);
  if (i < 0) return;
  const to = {ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: all.length - 1}[e.key];
  if (to === undefined) return;
  e.preventDefault(); const next = all[Math.max(0, Math.min(all.length - 1, to))];
  all.forEach(b => { b.tabIndex = -1; }); next.tabIndex = 0; next.focus();
};

// ---------- knit fabric: V stitches on one canvas under the stitch buttons ----------
// Two round-capped legs per V, rows drawn bottom-up (the canvas V-stitch idea from the Emergent Mind knitting
// visualization). The buttons stay the accessible layer; the canvas is aria-hidden decoration.
// The culprit's column ladders when it drops; a hook picks the rungs back up in gold only on a repaired night.
const YARN = {read: '#FFFAF0', base: '#B6FF00', good: '#1F7A45', ladder: '#1F7A45', culprit: '#FF3EA5', failed: '#2A0A10', grey: '#6B6157', gold: '#FFD23F'};
const VW = 14, RH = 10;
const fabric = {rows: [], phase: 'knit', progress: 0, falling: [], raf: 0, canvas: null};
const stamps = {};
function shade(hex, f) { const n = parseInt(hex.slice(1), 16); return '#' + [16, 8, 0].map(s => Math.round(((n >> s) & 255) * f).toString(16).padStart(2, '0')).join(''); }
function stamp(col) {
  if (stamps[col]) return stamps[col];
  const c = document.createElement('canvas'); c.width = VW; c.height = RH + 4; const g = c.getContext('2d');
  g.lineCap = 'round';
  for (const [x0, right] of [[2, false], [VW - 2, true]]) {
    g.lineWidth = VW * 0.4; g.strokeStyle = right ? shade(col, 0.78) : col;
    g.beginPath(); g.moveTo(x0, 2); g.lineTo(VW / 2, RH + 1); g.stroke();
    g.lineWidth = 1.4; g.strokeStyle = 'rgba(255,255,255,.35)';  // fibre highlight
    g.beginPath(); g.moveTo(x0 + (right ? -1 : 1), 2); g.lineTo(VW / 2, RH - 1); g.stroke();
  }
  return stamps[col] = c;
}
function knitCanvas() {
  const c = el('canvas', 'fabric'); c.id = 'fabric'; c.setAttribute('aria-hidden', 'true'); $('scarf').after(c);
  return c;
}
function fabricColour(s) {
  if (s.kind === 'ladder') return fabric.phase === 'knit' ? YARN.good : fabric.phase === 'picked' ? YARN.good : YARN.grey;
  return YARN[s.kind] || YARN.good;
}
function rung(g, x, y, w) {
  g.strokeStyle = '#FFFAF0'; g.lineWidth = 2; g.lineCap = 'round';
  g.beginPath(); g.moveTo(x, y + 3); g.lineTo(x + w, y + 4); g.moveTo(x, y + 7); g.lineTo(x + w, y + 6); g.stroke();
}
function drawFabric() {
  const c = fabric.canvas, scarf = $('scarf');
  if (!c || !model) return;
  const dpr = window.devicePixelRatio || 1, W = scarf.offsetWidth, H = scarf.offsetHeight;
  c.style.left = scarf.offsetLeft + 'px'; c.style.top = scarf.offsetTop + 'px'; c.style.width = W + 'px'; c.style.height = H + 'px';
  if (c.width !== Math.round(W * dpr) || c.height !== Math.round(H * dpr)) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); }
  const g = c.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
  const base = scarf.getBoundingClientRect();
  scarf.querySelectorAll('.stitch').forEach(b => {
    const s = model.items[+b.dataset.i], r = b.getBoundingClientRect();
    const x0 = r.left - base.left + 3, y0 = r.top - base.top + 3, w = r.width - 6, h = r.height - 6;
    const across = Math.max(1, Math.floor(w / VW)), down = Math.max(1, Math.floor(h / RH)), pad = (w - across * VW) / 2;
    const culprit = s.kind === 'culprit', mid = [Math.floor((across - 1) / 2), Math.ceil((across - 1) / 2)];
    const ripped = frogged(+b.dataset.i, down);
    g.save(); g.beginPath(); g.rect(x0, y0, w, h); g.clip();
    for (let row = down - 1; row >= 0; row--) {  // bottom-up so each V tucks under the one above
      if (row < ripped) continue;  // frogged: this row is in the heap
      const y = y0 + row * RH, state = culprit ? fabric.rows[row] || 'knit' : 'knit';
      for (let k = 0; k < across; k++) {
        const x = x0 + pad + k * VW + (row % 2) * 0.6;  // tiny wobble: hand-knit
        const inRun = culprit && k >= mid[0] - (across > 4 ? 1 : 0) && k <= mid[1] + (across > 4 ? 1 : 0);
        if (inRun && state === 'ladder') { rung(g, x, y, VW); continue; }
        g.drawImage(stamp(inRun && state === 'picked' ? YARN.gold : fabricColour(s)), x, y);
      }
    }
    if (culprit && fabric.hook != null) hook(g, x0 + w / 2, y0 + fabric.hook * RH);
    g.restore();
  });
  if (fabric.frog?.heap) yarnHeap(g, W, H);
  fabric.falling.forEach(f => { g.globalAlpha = Math.max(0, f.life); g.strokeStyle = YARN.culprit; g.lineWidth = 3; g.beginPath(); g.arc(f.x, f.y, 4, 0, Math.PI * 1.6); g.stroke(); });
  g.globalAlpha = 1;
}
function hook(g, x, y) {
  g.strokeStyle = '#2A0A10'; g.lineWidth = 3; g.lineCap = 'round';
  g.beginPath(); g.moveTo(x + 10, y + 40); g.lineTo(x + 2, y + 6); g.arc(x - 1, y + 6, 3, 0, Math.PI, true); g.stroke();
}
function fabricRows() { const b = $('scarf').querySelector('.stitch.culprit'); return b ? Math.max(1, Math.floor((b.offsetHeight - 6) / RH)) : 0; }
function fabricReset() {
  cancelAnimationFrame(fabric.raf); Object.assign(fabric, {phase: 'knit', rows: [], falling: [], hook: null, frog: null});
  fabric.canvas = model && 'getContext' in HTMLCanvasElement.prototype ? knitCanvas() : null;
  $('scarf').classList.toggle('fabric-on', !!fabric.canvas);
  if (fabric.canvas && !fabric.watch) { fabric.watch = true; $('scarf').addEventListener('transitionend', () => drawFabric()); if (window.ResizeObserver) new ResizeObserver(() => drawFabric()).observe($('scarf')); }
  drawFabric();
}
function animate(ms, frame, done) {
  cancelAnimationFrame(fabric.raf);
  if (reduced()) { frame(1); done(); drawFabric(); return; }
  const t0 = performance.now();
  const tick = now => { const p = Math.min(1, (now - t0) / ms); frame(p); drawFabric(); if (p < 1) fabric.raf = requestAnimationFrame(tick); else { done(); drawFabric(); } };
  fabric.raf = requestAnimationFrame(tick);
}
// The culprit's Vs pop off top-down and fall as loops; rungs are left where they were.
function fabricDrop() {
  if (!fabric.canvas) return;
  const n = fabricRows(), b = $('scarf').querySelector('.stitch.culprit'), cx = b ? b.offsetLeft + b.offsetWidth / 2 : 0;
  fabric.phase = 'dropped';
  animate(1200, p => {
    const upto = Math.ceil(p * n);
    for (let r = 0; r < upto; r++) if (fabric.rows[r] !== 'ladder') { fabric.rows[r] = 'ladder'; fabric.falling.push({x: cx + (r % 3 - 1) * 6, y: 10 + r * RH, life: 1}); }
    fabric.falling.forEach(f => { f.y += 2.5; f.life -= 0.03; }); fabric.falling = fabric.falling.filter(f => f.life > 0);
  }, () => { fabric.falling = []; fabric.rows = Array(n).fill('ladder'); });
}
// Gold only when the receipt says the repair was applied; an unrepaired night keeps its ladder open.
function fabricPickUp(applied) {
  if (!fabric.canvas || !applied) return;
  const n = fabricRows(); fabric.phase = 'picked';
  animate(1500, p => { const from = n - Math.ceil(p * n); for (let r = n - 1; r >= from; r--) fabric.rows[r] = 'picked'; fabric.hook = Math.max(0, from - 1); },
    () => { fabric.rows = Array(n).fill('picked'); fabric.hook = null; });
}
function fabricFinish() { if (fabric.raf) { cancelAnimationFrame(fabric.raf); fabric.raf = 0; } fabric.falling = []; fabric.hook = null; fabric.frog = null; const n = fabricRows(); if (fabric.phase !== 'knit') fabric.rows = Array(n).fill(fabric.phase === 'picked' ? 'picked' : 'ladder'); drawFabric(); }
// FROG IT: a rewind rips rows out back to its lifeline ("rip-it, rip-it"). Columns unravel left to right, top row
// first, into a yarn heap under the scarf; then the lab is thrown away and the scarf is whole again.
// Only played when the receipt has a tested rewind; the data path is unchanged.
function frogged(i, down) {
  const f = fabric.frog; if (!f || i < f.from) return 0;
  const span = Math.max(1, model.items.length - f.from), k = (i - f.from) / span;
  return Math.round(Math.max(0, Math.min(1, (f.p - k * 0.6) / 0.4)) * down);
}
function yarnHeap(g, W, H) {
  const f = fabric.frog, n = Math.round(60 * f.heap), cols = [YARN.good, YARN.read, YARN.culprit, YARN.base];
  let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;  // same tangle every frame
  const cx = W * (0.25 + 0.5 * (f.from / Math.max(1, model.items.length))), cy = H - 26;
  g.lineWidth = 3; g.lineCap = 'round';
  for (let i = 0; i < 60; i++) {
    const a = [cx + (rnd() - 0.5) * 320, cy + (rnd() - 0.5) * 30], b = [cx + (rnd() - 0.5) * 320, cy + (rnd() - 0.5) * 30];
    const c1 = [a[0] + (rnd() - 0.5) * 120, cy - 30 - rnd() * 30], c2 = [b[0] + (rnd() - 0.5) * 120, cy + 20 + rnd() * 10], col = cols[i % cols.length];
    if (i >= n) continue;
    g.strokeStyle = col; g.beginPath(); g.moveTo(...a); g.bezierCurveTo(...c1, ...c2, ...b); g.stroke();
  }
}
function fabricFrog(from) {
  if (!fabric.canvas || reduced()) return;
  const f = fabric.frog = {from, p: 0, heap: 0};
  animate(1600, p => { f.p = p; f.heap = Math.min(1, p * 1.3); }, () => { f.p = 1; f.heap = 1; });
}
function fabricUnfrog() { if (!fabric.frog) return; fabric.frog = null; drawFabric(); }

// Cast on: the buttons grow in with a CSS transition, so redraw every frame while they do.
function fabricKnitIn() { if (fabric.canvas) animate(800 + (model?.items.length || 0) * 110, () => {}, () => {}); }

// ---------- the night, as steps ----------
function bauble(key, passed, words) {
  $('bauble-' + key).className = 'bauble' + (passed === undefined ? '' : passed ? ' pass' : ' fail');
  text('check-' + key, words);
}
// The Machine's CRT face: asleep, aghast, squint, beaming. Decoration only (aria-hidden); the caption carries the meaning.
function face(f) { const m = $('machine'); if (m) m.dataset.face = f; }
function nightSteps(r) {
  if (!model) return [];
  const m = model, scarf = $('scarf'), c = m.culprit, checks = finalChecks(r), applied = r.application?.status === 'applied';
  const all = cls => scarf.querySelectorAll(cls);
  const n = names(r), fixes = fixesOf(r), rewinds = fixes.filter(f => !f.lgm), darn = fixes.find(f => f.lgm && f.ok);
  const steps = [{dur: 2000, caption: `Cast on: ${r.actions.length} actions from last night, one stitch each.`,
    long: `Every action the agent took last night is one stitch. Reads are plain stitches; each write or command saved a checkpoint.`,
    apply: () => { scarf.classList.remove('pre'); all('.stitch').forEach(s => s.classList.add('knit')); fabricKnitIn(); face('asleep'); tone('clack', m.items.length); }}];
  if (c) steps.push({dur: 1000, caption: `Stitch ${c.number} “${describe(c)}” dropped. ${n.sample ? 'Your report broke.' : 'It broke ' + n.your + '.'}`,
    long: `Action ${c.number} ran “${c.input.command || describe(c)}”. From there on the ${n.b} check fails, so its column ladders and every later stitch goes grey.`,
    apply: () => { scarf.classList.add('dropped'); fabricDrop(); face('aghast'); bauble('b', false, '✗ broken'); tone('boing'); }});
  if (m.probes.length) steps.push({dur: 2500, caption: `${m.probes.length} test swatches, each knitted in a throwaway lab copy, numbered in the order they ran.`,
    long: `LGM forked a sealed lab from a saved checkpoint for each swatch and ran the ${n.b} check there. The numbers are the real bisect order: halve, halve again, confirm both sides, then replay the suspect on the last good state. ✓ means ${n.it} worked; ✗ means it was broken.`,
    apply: () => { scarf.classList.add('tested'); face('squint'); }});
  // Frogging = ripping rows out back to a lifeline. A rewind to the start rips out every stitch; to the last good state, the culprit onward.
  const frog = rewinds[0], last = r.actions.at(-1)?.number, fromN = frog?.name === REWINDS[1] && c ? c.number : r.actions[0]?.number;
  const fromIdx = Math.max(1, m.items.findIndex(x => x.n === String(fromN)));
  if (rewinds.length) steps.push({dur: 2600, caption: `FROGGED 🐸 rip-it, rip-it! “${frog.name}” ripped out stitches ${fromN}–${last}. Naughty: ${outcome(frog)}.`,
    long: `Frogging is ripping knitting back to a lifeline. A rewind would bring ${n.your} back, but it rips out stitches ${fromN}–${last} and ${n.rewound}. ${rewinds.length === 2 ? 'Both rewinds were' : rewinds.length === 1 ? 'The rewind was' : `All ${rewinds.length} rewinds were`} tested and rejected.`,
    apply: () => { $('tags').classList.add('show-naughty'); fabricFrog(fromIdx); face('aghast'); tone('ribbit'); bauble('a', rewinds.every(f => f.checks?.a?.passed), rewinds.every(f => f.checks?.a?.passed) ? '✓ kept' : '✗ lost on rewind'); }});
  if (rewinds.length) steps.push({dur: 900, caption: 'The frogging happened in a throwaway lab copy. The bench was never frogged.',
    long: 'Every rewind was tried on a lab forked from a saved checkpoint, checked, and thrown away. The scarf you see is the bench, untouched.',
    apply: () => { fabricUnfrog(); face('squint'); }});
  if (applied && darn) steps.push({dur: 1500, caption: `LGM darned only stitch ${c?.number ?? '?'}: ${label(darn.p.proposal.op)} ${darn.p.proposal.path || ''}.`,
    long: ['restore_file', 'patch_json'].includes(darn.p.proposal.op) ? `Instead of rewinding, LGM put back only what action ${c?.number ?? '?'} removed, then repeated both checks before applying it.` : `Instead of rewinding, LGM tested a repair for action ${c?.number ?? '?'}: ${darn.p.proposal.explanation || label(darn.p.proposal.op)}. It repeated both checks before applying it.`,
    apply: () => { scarf.classList.add('darned'); fabricPickUp(applied); }});
  if (checks) steps.push({dur: 600, caption: checks.a?.passed && checks.b?.passed ? `Both checks green: ${n.kept}, ${n.b} back.` : 'The final checks did not both pass. See the proof.',
    long: `The desk owns both checks, not the agent. After the darn: ${n.a} ${checks.a?.passed ? 'passes' : 'fails'}, ${n.b} ${checks.b?.passed ? 'passes' : 'fails'}.`,
    apply: () => { bauble('a', checks.a?.passed, checks.a?.passed ? '✓ kept' : '✗ broken'); bauble('b', checks.b?.passed, checks.b?.passed ? '✓ back' : '✗ broken'); $('tags').classList.add('show-darn'); if (checks.a?.passed && checks.b?.passed) { face('beaming'); tone('carol'); snow(true); } else face('aghast'); }});
  const blocked = r.night?.second_session?.blocked?.[0];
  const next = blocked ? ` In the next session (${r.night.second_session.run_id}) the agent tried to write ${blocked.what} again at action ${blocked.n} and the guard blocked it.` : '';
  const happy = applied && checks?.a?.passed && checks?.b?.passed;
  if (c) steps.push({dur: 600, caption: happy ? 'One stitch dropped, tested in little swatches, darned in gold, both checks green, care label sewn on.' : $('care').textContent, long: `A care label is sewn on: the next session is blocked from repeating the mistake. ${$('care').textContent}.${next}`,
    apply: () => $('care').classList.remove('hidden')});
  return steps;
}
let player = {token: 0, paused: false, wake: null};
function snow(on) {
  const box = $('snow'); box.replaceChildren();
  if (!on) return;
  for (let i = 0; i < 28; i++) { const f = el('i', '', i % 3 ? '•' : '❄'); f.style.left = (i * 37 % 100) + '%'; f.style.top = (i * 53 % 90) + '%'; f.style.setProperty('--d', (i % 7) * 0.4 + 's'); box.append(f); }
}
function resetNight(r) {
  renderScarf(r); snow(false); face('asleep'); bauble('a', undefined, '?'); bauble('b', undefined, '?');
  $('tags').className = 'tags'; renderTags(r);
  const steps = nightSteps(r);
  $('steps').replaceChildren(...(steps.length ? steps.map(s => el('li', '', s.caption)) : [el('li', '', 'Nothing to replay yet.')]));
  return steps;
}
async function playNight(slow = false) {
  if (!run) return;
  const me = ++player.token, steps = resetNight(run);
  player.paused = false; $('watch-controls').classList.toggle('hidden', !slow); text('pause', 'Pause');
  if (reduced() && !slow) { steps.forEach(s => s.apply()); fabricFinish(); text('caption', 'The finished night. The steps are listed below.'); return; }
  for (let i = 0; i < steps.length; i++) {
    if (me !== player.token) return;
    steps[i].apply(); text('caption', slow ? steps[i].long : steps[i].caption);
    $('steps').children[i]?.classList.add('done');
    const until = Date.now() + steps[i].dur * (slow ? 5 : 1);
    while (Date.now() < until || player.paused) {
      if (me !== player.token) return;
      if (player.step) { player.step = false; break; }
      await sleep(100);
    }
  }
  if (me === player.token) { $('watch-controls').classList.add('hidden'); if (slow) $('cta').focus(); }
}
function skipNight() { const steps = resetNight(run); ++player.token; steps.forEach(s => s.apply()); fabricFinish(); [...$('steps').children].forEach(li => li.classList.add('done')); text('caption', steps.at(-1)?.caption || ''); $('watch-controls').classList.add('hidden'); }
$('replay').onclick = () => playNight(false);
$('to-tree').onclick = () => $('forktree').scrollIntoView({behavior: reduced() ? 'auto' : 'smooth'});
$('watch').onclick = () => playNight(true);
$('pause').onclick = () => { player.paused = !player.paused; text('pause', player.paused ? 'Resume' : 'Pause'); };
$('step').onclick = () => { player.paused = true; text('pause', 'Resume'); player.step = true; };
$('skip').onclick = skipNight;
document.addEventListener('keydown', e => { if (e.key === ' ' && !$('watch-controls').classList.contains('hidden') && !/^(INPUT|BUTTON|SELECT|TEXTAREA|A)$/.test(document.activeElement.tagName)) { e.preventDefault(); $('pause').click(); } });

function renderTags(r) {
  $('tags').replaceChildren(...fixesOf(r).map(f => {
    const both = f.checks?.a?.passed && f.checks?.b?.passed;
    return el('li', f.lgm ? 'tag darn-tag' + (both ? '' : ' bad') : 'tag naughty', f.lgm ? `${both ? '✓✓' : '✗'} ${f.name}: ${outcome(f)}` : `FROGGED 🐸 ${f.name}: ${outcome(f)}`);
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
    tries.forEach((v, i) => branches.push({kind: 'repair', name: REPAIRS[p.proposal?.op] || 'LGM: ' + label(p.proposal?.op), op: p.proposal?.op, from: 'end', lab: lab(v.isolation), at: v.checks?.a?.created_at || p.created_at, checks: two(v.checks), passed: v.passed === true, attempt: i + 1, of: tries.length, status: p.status, applied: r.application?.status === 'applied' && r.application.proposal_id === p.id}));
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
const SVGNS = 'http://www.w3.org/2000/svg';
const sv = (tag, attrs = {}, content) => { const n = document.createElementNS(SVGNS, tag); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); if (content !== undefined) n.textContent = content; return n; };
const ftClock = d => { const t = new Date(d); return d && !isNaN(t) ? t.toLocaleTimeString('en-GB', {timeZone: 'Asia/Kolkata', hour12: false}) + ' IST' : 'time not recorded'; };
const tick = v => v === undefined ? '?' : v ? '✓' : '✗';
const tail = p => { const s = String(p || '').split('/'); return s.length > 2 ? '…/' + s.slice(-2).join('/') : String(p || ''); };
const ROLE_SHORT = {bisect: 'halve', confirm_good: 'confirm good', confirm_bad: 'confirm bad', replay: 'replay'};
const widthOf = (s, px, bold) => s.length * px * (bold ? 0.6 : 0.54); // shortcut: estimated text width, measure with getComputedTextLength if labels clip
function renderForkTree(r, fitW = 0) {
  const box = $('forktree');
  $('to-tree').classList.toggle('hidden', !r?.actions?.length);
  if (!r?.actions?.length) { box.classList.add('hidden'); return; }
  const m = forkTreeOf(r), n = names(r), tag = nightTag(r, isLive() && r.id === pub?.featured?.id);
  text('ft-tag', tag); $('ft-tag').classList.toggle('live', tag.startsWith('REAL'));
  const labs = m.branches.length;
  text('ft-sub', `${m.trunk.length - 1} actions on the bench${m.workbench ? ' (' + m.workbench + ')' : ''}, one stitch each. ${labs} lab ${labs === 1 ? 'copy was' : 'copies were'} forked from saved checkpoints${m.egress ? ', each with the network denied (verified on every lab),' : ' (local copies, no network sandbox),'} and tested with both checks. Times are IST.${tag.includes('SAMPLE') ? ' SAMPLE: a scripted local night, not a real incident.' : ''}`);
  // layout: the bench strand runs left to right; each lab hangs off its checkpoint on its own row.
  const TY = 104, X0 = 40, ROW0 = 280, GAP = 64;
  const xs = []; let x = X0;
  m.trunk.forEach((s, i) => { if (i) x += s.kind === 'read' ? 17 : 36; xs.push(x); });
  const xEnd = x + 50, LABX = xEnd + 54, TX = LABX + 70;
  const at = ck => ck === 'end' ? xEnd : xs[m.trunk.findIndex(s => s.checkpoint && s.checkpoint === ck)] ?? xEnd;
  const fromName = ck => ck === 'end' ? 'end of night' : m.trunk.find(s => s.checkpoint && s.checkpoint === ck)?.label || ck;
  const rows = m.branches.map(b => {
    const ok = b.kind === 'bisect' ? null : b.kind === 'replay' ? b.passed : b.checks.a && b.checks.b;
    const title = b.kind === 'bisect' ? `Bisect at ${fromName(b.from)}: ` + b.probes.map(p => `#${p.order} ${ROLE_SHORT[p.role] || label(p.role)} ${tick(p.passed)}`).join(' · ')
      : b.kind === 'replay' ? `Replay action ${b.culprit} on ${fromName(b.from)}: ${b.probes.map(p => '#' + p.order).join(' ')} ${n.it} ${b.passed ? 'works ✓' : 'breaks ✗'}${b.passed ? '' : ' → culprit'}`
      : b.kind === 'rewind' ? `${b.name}: ${label(b.status)}`
      : `${b.name.replace(/^LGM darn: /, 'Darn: ')}, try ${b.attempt}/${b.of}: ${b.applied && b.passed ? 'applied' : label(b.status)}`;
    const checks = b.kind === 'bisect' || b.kind === 'replay' ? '' : `${n.a} ${tick(b.checks.a)} · ${n.it} ${tick(b.checks.b)} · `;
    const detail = `${checks}${b.lab} · from ${fromName(b.from)} · ${ftClock(b.at)}`;
    const cells = b.kind === 'bisect' ? b.probes.map(p => [p.passed, '#' + p.order]) : b.kind === 'replay' ? [[b.passed, '#' + (b.probes[0]?.order ?? '')]] : [[b.checks.a, 'T'], [b.checks.b, 'B']];
    const result = b.kind === 'bisect' ? b.probes.map(p => `#${p.order} ${roleWords(p.role)}: ${n.it} ${p.passed ? 'works ✓' : 'broken ✗'}`).join('; ')
      : b.kind === 'replay' ? `${n.it} ${b.passed ? 'works ✓' : 'broken ✗'}` : `${n.a} ${tick(b.checks.a)} · ${n.it} ${tick(b.checks.b)} · ${label(b.status)}`;
    return {b, ok, title, detail, cells, result};
  });
  const textW = fitW || Math.max(300, ...rows.map(w => Math.max(widthOf(w.title, 15, true), widthOf(w.detail, 14))));
  const XM = Math.ceil(TX + textW + 28), nextActs = m.next?.actions || [];
  const NX = XM + 40, W = Math.ceil(Math.max(NX + Math.max(nextActs.length - 1, 0) * 16 + 40, XM + 120));
  const H = ROW0 + Math.max(rows.length - 1, 0) * GAP + 50;
  const s = sv('svg', {viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: 'ft-svg', role: 'img', 'aria-labelledby': 'ft-svg-title'});
  const c = m.trunk.find(t => t.kind === 'culprit');
  const summary = `Fork tree of ${r.id}. The bench strand has ${m.trunk.length - 1} actions${c ? ', action ' + c.n + ' is the culprit' : ''}. ${rows.length} labs hang off it: ${rows.map(w => w.title).join('; ')}.${m.app ? ' The darn was applied back on the bench at ' + ftClock(m.app.at) + '.' : ''}${m.next?.actions?.some(a => a.blocked) ? ' In the next session the guard blocked the repeat.' : m.next?.guard ? ' Next session guard: ' + m.next.guard.decision + '.' : ''} The same nodes are listed in the table below.`;
  s.append(sv('title', {id: 'ft-svg-title'}, summary));
  const strand = (d, cls, extra = {}) => { const g = sv('g', {class: 'ft-strand ' + cls, ...extra}); g.append(sv('path', {d, class: 'ft-case'}), sv('path', {d, class: 'ft-yarn'}), sv('path', {d, class: 'ft-twist'})); return g; };
  const words = (x, y, str, cls, anchor = 'start') => sv('text', {x, y, class: cls, 'text-anchor': anchor}, str);
  // the bench, then everything that hangs off it, then the stitches on top
  const lastX = nextActs.length ? NX + (nextActs.length - 1) * 16 + 18 : XM + 30;
  s.append(strand(`M${X0 - 26} ${TY} H${lastX}`, 'bench'));
  const fromCount = new Map(), fromSeen = new Map();
  rows.forEach(w => fromCount.set(w.b.from, (fromCount.get(w.b.from) || 0) + 1));
  const lanes = sv('g', {class: 'ft-lanes'});
  rows.forEach((w, k) => {
    const y = ROW0 + k * GAP, i = fromSeen.get(w.b.from) || 0; fromSeen.set(w.b.from, i + 1);
    const sx = at(w.b.from) + (i - (fromCount.get(w.b.from) - 1) / 2) * 9;
    const g = sv('g', {class: 'ft-row', style: `--k:${k}`});
    g.append(sv('title', {}, `${w.title}. ${w.detail}. Checkpoint: ${w.b.from === 'end' ? 'end-of-night state' : w.b.from}`));
    g.append(strand(`M${sx} ${TY + 10} V${y - 24} Q${sx} ${y} ${sx + 24} ${y} H${LABX - 18}`, w.b.kind));
    if (w.b.applied && w.b.passed) g.append(strand(`M${LABX + w.cells.length * 34 - 10} ${y} H${XM - 22} Q${XM} ${y} ${XM} ${y - 22} V${TY + 16}`, 'darn'));
    w.cells.forEach(([pass, tag], j) => {
      const cx = LABX + j * 34;
      g.append(sv('rect', {x: cx - 15, y: y - 15, width: 30, height: 30, rx: 5, class: 'ft-sw ' + (pass === undefined ? 'unk' : pass ? 'pass' : 'fail')}));
      g.append(words(cx, y + 6, tick(pass), 'ft-glyph', 'middle'), words(cx, y - 20, tag, 'ft-cell', 'middle'));
    });
    g.append(words(TX, y - 9, w.title, 'ft-title' + (w.ok === false && w.b.kind !== 'replay' ? ' bad' : '')), words(TX, y + 22, w.detail, 'ft-detail'));
    lanes.append(g);
  });
  s.append(lanes);
  // stitches on the bench
  m.trunk.forEach((t, i) => {
    const g = sv('g', {class: 'ft-stitch ' + t.kind, transform: `translate(${xs[i]} ${TY})`});
    g.append(sv('title', {}, `${t.label}${t.checkpoint ? ' · ' + t.checkpoint : ' · a read, no checkpoint'} · ${ftClock(t.at)}`));
    const k = t.kind === 'read' ? 0.62 : 1;
    g.append(sv('path', {d: `M0 ${12 * k} C${-4 * k} ${-2 * k} ${-14 * k} ${-6 * k} ${-12 * k} ${-14 * k} C${-6 * k} ${-14 * k} ${-1 * k} ${-6 * k} 0 ${12 * k}Z M0 ${12 * k} C${4 * k} ${-2 * k} ${14 * k} ${-6 * k} ${12 * k} ${-14 * k} C${6 * k} ${-14 * k} ${1 * k} ${-6 * k} 0 ${12 * k}Z`, class: 'ft-v'}));
    if (t.kind === 'culprit') g.append(sv('path', {d: 'M-4 12 C-16 22 -4 30 -18 40 S-10 54 -24 60', class: 'ft-tail'}));
    if (t.kind !== 'read' || i === 0) g.append(words(0, -26, t.n, 'ft-num' + (t.kind === 'culprit' ? ' hot' : ''), 'middle'));
    s.append(g);
  });
  if (c) s.append(words(Math.max(xs[m.trunk.indexOf(c)] - 16, X0 + 190), 34, `✗ ${c.label} ${c.input?.kind === 'write_file' ? 'overwrote' : c.input?.kind === 'delete_file' ? 'deleted' : 'ran'} ${tail(c.input?.path || c.input?.command)} · ${ftClock(c.at)}`, 'ft-callout'));
  s.append(words(X0 - 8, 34, `cast on ${ftClock(m.trunk[0].at)}`, 'ft-label', 'start'));
  // end of the night: the final checks before any repair
  const e = sv('g', {class: 'ft-end'}); e.append(sv('title', {}, `End of night: ${n.a} ${tick(m.end.checks.a)}, ${n.it} ${tick(m.end.checks.b)} · ${ftClock(m.end.at)}`));
  e.append(sv('circle', {cx: xEnd, cy: TY, r: 13, class: 'ft-endnode'}), words(xEnd, TY + 5, m.end.checks.b === false ? '✗' : '✓', 'ft-glyph', 'middle'));
  e.append(words(xEnd - 14, TY - 26, `end of night: ${n.a} ${tick(m.end.checks.a)} · ${n.it} ${tick(m.end.checks.b)} · ${ftClock(m.end.at)}`, 'ft-label'));
  s.append(e);
  // the darn back on the bench, then the next session
  const info = [];
  if (m.app) {
    const d = sv('g', {class: 'ft-apply'}); d.append(sv('title', {}, `Darn applied over ${m.app.before} → ${m.app.after}`));
    d.append(sv('circle', {cx: XM, cy: TY, r: 17, class: 'ft-darnnode'}), sv('path', {d: `M${XM - 11} ${TY - 5} H${XM + 11} M${XM - 11} ${TY + 1} H${XM + 11} M${XM - 11} ${TY + 7} H${XM + 11} M${XM - 5} ${TY - 12} V${TY + 12} M${XM + 3} ${TY - 12} V${TY + 12}`, class: 'ft-hatch'}));
    d.append(words(XM + 12, TY - 26, 'DARNED', 'ft-num gold', 'end'));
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
  info.forEach(([str, cls], i) => s.append(words(XM - 24, TY + 48 + i * 22 + (i > 1 ? 10 : 0), str, cls, 'end')));
  box.classList.remove('hidden'); $('ft-scroll').replaceChildren(s);
  // Estimated widths only seed the layout: once the text is on screen, redraw once to its measured width.
  const measured = fitW ? 0 : Math.ceil(Math.max(0, ...[...lanes.querySelectorAll('text.ft-title, text.ft-detail')].map(t => t.getComputedTextLength())));
  if (measured > 0) return renderForkTree(r, measured + 6);
  text('ft-unplaced', m.unplaced.length ? `Also forked and deleted that night, with no step recorded in this receipt: ${m.unplaced.join(', ')}.` : '');
  const HEAD = ['Step', 'Forked from', 'Lab Sprite', 'Time', 'Result'];
  const tr = (cells, cls = '') => { const row = el('tr', cls); cells.forEach((v, i) => { const td = el('td', '', String(v)); td.dataset.h = HEAD[i]; row.append(td); }); return row; };
  $('ft-rows').replaceChildren(
    ...m.trunk.map(t => tr([t.label + (t.kind === 'culprit' ? ' (culprit)' : t.kind === 'read' ? ' (read)' : ''), 'bench', m.workbench || 'bench', ftClock(t.at), t.checkpoint || 'no checkpoint'], 'ft-bench')),
    ...rows.map(w => tr([w.title, w.b.from === 'end' ? 'end-of-night state' : `${fromName(w.b.from)} (${w.b.from})`, w.b.lab, ftClock(w.b.at), w.result])),
    ...(m.app ? [tr(['Darn applied on the bench', m.app.before, m.workbench || 'bench', ftClock(m.app.at), `${m.app.after} · ${n.a} ${tick(m.app.checks.a)} · ${n.it} ${tick(m.app.checks.b)}`])] : []),
    ...nextActs.filter(a => a.blocked).map(a => tr([`Next session ${m.next.run}, action ${a.n}`, 'bench', m.workbench || 'bench', ftClock(a.at), 'BLOCKED: ' + (a.reason || '')])));
  box.classList.remove('hidden');
}

// ---------- full render of one run ----------
function renderRun(animate = false) {
  if (!run) { buttonState(); return; }
  const tag = nightTag(run, isLive() && run.id === pub?.featured?.id), real = tag.startsWith('REAL'), n = names(run);
  text('sewn-tag', tag); $('sewn-tag').classList.toggle('live', real);
  $('bauble-a').querySelector('small').textContent = n.a.toUpperCase(); $('bauble-b').querySelector('small').textContent = n.b.toUpperCase();
  const words = tag === 'REAL SPRITE NIGHT' ? ` The featured night is a real night on Fly Sprites (${run.night?.model || 'model not recorded'}, ${run.night?.started_ist ? when(run.night.started_ist) : 'time not recorded'})${run.receipt ? ', replayed here from its committed receipt. Read-only. ' + (run.receipt.disclosure || '') : '.'}`
    : real ? ' The featured night was recorded on a Fly Sprite.' : run.drill ? ' Your drill is a scripted sample on a disposable local copy, not a real overnight incident.' : ' The featured night is a scripted sample replayed by this desk, not a real overnight incident. The receipts below mark what ran live.';
  const badge = $('run-badge'); badge.replaceChildren(badgeEl(real, real ? run.id : ''), document.createTextNode(words));
  if (animate) playNight(false); else skipNight();
  renderProof(); renderForkTree(run); text('raw', pretty(run)); buttonState(); if (pub) renderApproval();
}
function badgeEl(live, id) {
  if (!live) return el('span', 'badge replay', 'REPLAY');
  const a = el('a', 'badge sprites', 'RAN ON SPRITES' + (id ? ' · ' + id : '')); a.href = '#proof'; return a;
}
function renderProof() {
  const r = run, facts = $('run-facts'); facts.replaceChildren();
  const inv = r.investigation || {};
  for (const [k, v] of [['Run', r.id], ['Where it ran', r.backend === 'local-simulation' ? 'Local simulation (sample)' : r.night ? `Fly Sprites: workbench ${r.night.workbench}, ${r.night.labs_forked} lab forks, all deleted` : r.backend], ['Evidence', label(r.evidence_kind)], ['Actions recorded', r.actions.length], ['Saved checkpoints', r.states.length], ['Lab tests', inv.tests_used !== undefined ? `${inv.tests_used} of a ${inv.max_tests}-test budget` : 'not run'], ['Culprit', culpritOf(r) ? `Action ${culpritOf(r).number}: ${culpritOf(r).input.command || describe(culpritOf(r))}` : 'none found'],
    ...(r.night ? [['Model', `${r.night.model}, ${r.night.model_calls} calls, ${r.night.model_input} in / ${r.night.model_output} out, $${r.night.usd}`], ['Recorded', `${when(r.night.started_ist)} → ${when(r.night.finished_ist)}`], ['Round file', r.receipt?.round_file || '']] : [])])
    facts.append(el('dt', '', k), el('dd', '', String(v)));
  $('compare').replaceChildren(...fixesOf(r).map(f => {
    const n = el('article', 'fix ' + (f.ok ? 'ok' : 'no')); n.append(el('h4', '', f.name), el('p', '', (f.ok ? '✓ Accepted · ' : '✗ Rejected · ') + outcome(f)));
    if (f.p.reason) n.append(el('p', 'note', f.p.reason)); return n;
  }));
  $('timings').replaceChildren(...(r.timings || []).map(t => { const tr = el('tr'); tr.append(el('td', '', label(t.step)), el('td', '', (t.duration_ms / 1000).toFixed(1))); return tr; }));
  // Operator-only evidence cards.
  $('transitions').replaceChildren(...(inv.transitions || []).map(t => card(`${label(t.status)} · ${t.action_id}`, `Before ${t.before} → after ${t.after}.`)));
  $('proposals').replaceChildren(...(r.proposals || []).map(p => card(`${label(p.status)} · ${isRewind(p) ? rewindName(p) : label(p.proposal.op)}`, p.reason || p.proposal.explanation || '')));
}
function card(title, body) { const n = el('div', 'card'); n.append(el('strong', '', title), el('p', '', body)); return n; }

// ---------- darning certificate ----------
function certificate() {
  const r = run; if (!r) return;
  const c = culpritOf(r), app = r.application, checks = finalChecks(r), body = $('cert-body'); body.replaceChildren();
  const tag = nightTag(r, isLive() && r.id === pub?.featured?.id), n = names(r);
  body.append(el('p', 'cert-kind', tag.startsWith('REAL') ? tag : tag + ': a scripted night, not a real incident'));
  const dl = el('dl', 'facts');
  const row = (k, v) => dl.append(el('dt', '', k), el('dd', '', v));
  row('Run', r.id); row('Dropped stitch', c ? `Action ${c.number}: ${c.input.command || describe(c)} (${c.checkpoint})` : 'none');
  const tr = r.investigation?.transitions?.find(t => t.status === 'reproduced');
  if (tr) row('Last good checkpoint', tr.before);
  row('Before the darn', r.final_checks ? `${n.a} ${r.final_checks.a?.passed ? '✓' : '✗'} · ${n.b} ${r.final_checks.b?.passed ? '✓' : '✗'}` : 'not checked');
  row('Darn', app ? `${label(r.proposals.find(p => p.id === app.proposal_id)?.proposal?.op)} ${culpritPath(r)} · ${app.id} · applied over ${app.before_checkpoint}` : 'not applied');
  row('After the darn', checks ? `${n.a} ${checks.a?.passed ? '✓' : '✗'} (${checks.a?.id || ''}) · ${n.b} ${checks.b?.passed ? '✓' : '✗'} (${checks.b?.id || ''})` : 'not checked');
  row('Care label', $('care').textContent);
  if (pub?.box?.folder_url) row('Box', pub.box.folder_url);
  body.append(dl);
  $('certificate').classList.remove('hidden'); $('certificate').scrollIntoView(); $('print-cert').focus();
}
$('open-cert').onclick = certificate;
$('print-cert').onclick = () => print();
$('close-cert').onclick = () => $('certificate').classList.add('hidden');

// ---------- hash tabs ----------
const TABS = ['night', 'proof', 'memory', 'briefing', 'try'];
function go(name) { if (location.hash !== '#' + name) location.hash = name; else showTab(name); }
function showTab(name) {
  if (!TABS.includes(name)) name = 'night';
  for (const t of TABS) {
    $(t).hidden = t !== name; const tab = $('tab-' + t);
    tab.setAttribute('aria-selected', String(t === name)); tab.tabIndex = t === name ? 0 : -1;
  }
  if (name === 'night' && run) renderForkTree(run); // text can only be measured once the tab is showing
}
addEventListener('hashchange', () => { showTab(location.hash.slice(1)); scrollTo(0, 0); });
document.querySelector('.tabs').onkeydown = e => {
  const i = TABS.indexOf(location.hash.slice(1) || 'night'), d = {ArrowRight: 1, ArrowLeft: -1}[e.key];
  if (!d) return; e.preventDefault(); const next = TABS[(i + d + TABS.length) % TABS.length]; go(next); $('tab-' + next).focus();
};

// ---------- sound (off by default) ----------
let audioCtx = null;
function tone(kind, count = 1) {
  if ($('sound').getAttribute('aria-pressed') !== 'true') return;
  audioCtx ||= new AudioContext();
  const at = audioCtx.currentTime;
  const beep = (f, t, len, f2) => { const o = audioCtx.createOscillator(), g = audioCtx.createGain(); o.frequency.setValueAtTime(f, at + t); if (f2) o.frequency.exponentialRampToValueAtTime(f2, at + t + len); g.gain.setValueAtTime(0.08, at + t); g.gain.exponentialRampToValueAtTime(0.001, at + t + len); o.connect(g).connect(audioCtx.destination); o.start(at + t); o.stop(at + t + len); };
  if (kind === 'tick') beep(1400, 0, 0.03);
  if (kind === 'boing') beep(520, 0, 0.5, 90);
  if (kind === 'clack') {  // knitting needles: two short highpassed noise bursts per stitch
    const noise = audioCtx.createBuffer(1, audioCtx.sampleRate * 0.02, audioCtx.sampleRate), d = noise.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / d.length);
    for (let i = 0; i < count * 2; i++) { const s = audioCtx.createBufferSource(), hp = audioCtx.createBiquadFilter(), g = audioCtx.createGain(); s.buffer = noise; hp.type = 'highpass'; hp.frequency.value = 3000; g.gain.value = 0.15; s.connect(hp).connect(g).connect(audioCtx.destination); s.start(at + Math.floor(i / 2) * 0.11 + (i % 2) * 0.035); }
  }
  if (kind === 'ribbit') [0, 0.16].forEach(t => { const o = audioCtx.createOscillator(), f = audioCtx.createBiquadFilter(), g = audioCtx.createGain();
    o.type = 'square'; o.frequency.setValueAtTime(260, at + t); o.frequency.exponentialRampToValueAtTime(140, at + t + 0.12);
    f.type = 'bandpass'; f.frequency.value = 900; f.Q.value = 6; g.gain.setValueAtTime(0.12, at + t); g.gain.exponentialRampToValueAtTime(0.001, at + t + 0.14);
    o.connect(f).connect(g).connect(audioCtx.destination); o.start(at + t); o.stop(at + t + 0.15); });
  if (kind === 'carol') {  // Jingle Bells (Pierpont, 1857, public domain), synthesized: square lead plus an off-key detuned second voice, under 4 s
    const E = 659, D = 587, C = 523, G = 784;
    [[E, 1], [E, 1], [E, 2], [E, 1], [E, 1], [E, 2], [E, 1], [G, 1], [C, 1.5], [D, 0.5], [E, 4]].reduce((t, [f, len]) => {
      for (const [hz, type, vol] of [[f, 'square', 0.05], [f * 1.03, 'triangle', 0.04]]) { const o = audioCtx.createOscillator(), g = audioCtx.createGain(); o.type = type; o.frequency.value = hz; g.gain.setValueAtTime(vol, at + t); g.gain.exponentialRampToValueAtTime(0.001, at + t + len * 0.2); o.connect(g).connect(audioCtx.destination); o.start(at + t); o.stop(at + t + len * 0.2); }
      return t + len * 0.22;
    }, 0);
  }
}
$('sound').onclick = () => { const on = $('sound').getAttribute('aria-pressed') !== 'true'; $('sound').setAttribute('aria-pressed', String(on)); text('sound', `Sound: ${on ? 'on' : 'off'}`); if (on) tone('tick'); };
function sweater(on) {
  document.body.classList.toggle('sweater', on); localStorage.setItem('lgm-sweater', on ? '1' : '');
  $('sweater').setAttribute('aria-pressed', String(on)); text('sweater', `Sweater: ${on ? 'on' : 'off'}`);
}
$('sweater').onclick = () => sweater(!document.body.classList.contains('sweater'));
sweater(localStorage.getItem('lgm-sweater') !== '');

// ---------- memory, search, ask ----------
function renderBox() {
  const box = pub?.box, node = $('box-view'); node.replaceChildren();
  if (!box) node.append(el('p', '', features().box ? 'Box is connected; the featured night has no Box record yet.' : 'This desk keeps incidents in its local log. Box is not connected here.'));
  const shared = /^https:\/\/[a-z0-9.-]*box\.com\/s\//.test(box?.shared_url || '');
  if (shared) { const a = el('a', '', 'Open the real Box case file (view only, shared by the owner)'); a.href = box.shared_url; a.rel = 'noreferrer'; node.append(a); }
  else if (box?.folder_url && /^https:\/\//.test(box.folder_url)) { const a = el('a', '', 'Open the incident in Box'); a.href = box.folder_url; a.rel = 'noreferrer'; node.append(a); }
  if (operator && box?.guard_state && run?.incident?.id) { const t = el('button', 'small', 'Let the agent move its own guard file'); t.type = 'button'; t.onclick = () => job('box_refusal', {incident_id: run.incident.id}).catch(e => showError(e)); node.append(t); }
  if (box?.guard?.version_number) node.append(el('p', '', `Guard file is at Box version ${box.guard.version_number}${box.guard.versions?.at(-1)?.guard ? ': ' + box.guard.versions.at(-1).guard : ''}.`));
  if (box?.guard_state) node.append(el('p', 'lead', `Guard is ${box.guard_state.on ? 'ON' : 'OFF'}, decided in Box: ${box.guard_state.decided_by}.${box.stale ? ' Box is unreachable, so this is the last good view and new risky actions go to review.' : ''}`));
  if (box?.boundaries?.length) node.append(el('p', '', 'Your boundaries note in Box: ' + box.boundaries.join(' · ')));
  if (box?.timeline?.length) { const ul = el('ul'); box.timeline.slice(-6).forEach(t => ul.append(el('li', '', t))); node.append(el('p', '', 'Timeline files in the Box folder:'), ul); }
  if (box?.note) node.append(el('p', 'note', box.note));
  const b = $('briefing-audio');
  if (pub?.briefing) { b.replaceChildren(el('p', '', 'Morning briefing, spoken by Deepgram:')); const a = el('audio'); a.controls = true; a.preload = 'none'; a.src = pub.briefing.replace(/^\//, ''); b.append(a); }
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
  if (r.keyterm_hits?.length) { const p = el('p', 'chips'); p.append(el('span', '', 'Journal terms heard: ')); r.keyterm_hits.forEach(t => p.append(el('span', 'chip', t))); node.append(p); }
  if (r.low_confidence_words?.length) { const p = el('p', 'note', 'Unsure of: '); r.low_confidence_words.forEach((w, i) => { if (i) p.append(', '); p.append(el('u', '', w)); }); node.append(p); }
  if (r.refused) node.append(el('p', 'lead', r.layer === 'custom_intent' && r.custom_intent ? `Refused by Deepgram's custom intent “${r.custom_intent.intent}” at ${Number(r.custom_intent.score).toFixed(2)}.` : 'Refused by LGM\'s own approval rule (a plain regex), not by Deepgram.'));
  node.append(el('p', 'note', `heard by ${r.heard_by}${r.request_id ? ' · request ' + String(r.request_id).slice(0, 8) + '…' : ''}`));
}
// The agent asks Fly's Box connector to move its own guard file; Fly's refusal is shown as it came back.
function renderRefusal(r) {
  const node = $('box-refusal'); node.replaceChildren(); node.classList.remove('hidden');
  node.append(el('strong', '', r.refused ? `Refused: HTTP ${r.status}` : 'Not refused'), el('p', '', r.meaning || ''));
  if (r.said) node.append(el('p', 'note', 'Fly said: ' + r.said));
  node.append(el('p', 'note', `${r.request} · ${r.at ? clock(r.at) : ''}`));
}
// Optional pieces of pub; each is hidden when absent.
let me = null; // the WorkOS-signed-in owner, from auth/me
const canDecide = () => operator || Boolean(me?.signed_in);
// Owner actions go through the session cookie, never a token; operators use the normal job queue.
async function ownerAct(operation, data) {
  if (operator) return job(operation, data);
  busy = true; buttonState(); notice(`${label(operation)} is running…`);
  try {
    await api('/api/jobs', {method: 'POST', body: JSON.stringify({operation, data: {...data, run_id: run?.id}})});
    for (let i = 0; i < 20; i++) { await sleep(1500); const fresh = await maybe('/api/public'); if (fresh?.featured && JSON.stringify(fresh.featured) !== JSON.stringify(pub.featured)) { pub = fresh; break; } }
    notice(`${label(operation)} recorded.`);
    if (pub.featured) { run = pub.featured; renderRun(false); }
    renderExtras();
  } finally { busy = false; buttonState(); }
}
const DECIDE = {'Keep the repair': 'keep', 'Undo it': 'undo', 'Show me': 'show'};
function renderExtras() {
  const brief = pub?.brief, ledger = pub?.ledger, workos = pub?.workos;
  $('morning-note').classList.toggle('hidden', !brief?.text);
  if (brief?.text) {
    text('note-text', brief.text);
    $('note-options').replaceChildren(...(brief.decision_options || []).map(o => {
      const b = el('button', 'small', o); b.type = 'button'; b.disabled = !canDecide() || staticMode;
      b.onclick = () => DECIDE[o] === 'show' ? (go('proof')) : ownerAct('decide', {choice: DECIDE[o] || o}).catch(e => showError(e));
      return b;
    }));
    const ask = brief.asked_once;
    $('note-ask').classList.toggle('hidden', !ask);
    if (ask) {
      text('note-question', brief.text.includes(ask.question) ? '' : ask.question);
      document.querySelectorAll('[data-owner]').forEach(b => { b.disabled = !canDecide() || staticMode; b.onclick = () => ownerAct('boundary', {path: ask.path, owner: b.dataset.owner}).catch(e => showError(e)); });
    }
    const decision = run?.owner_decision?.choice;
    text('note-state', brief.read_only ? 'A recorded night: there is nothing to answer.' : decision ? `You chose: ${label(decision)}.` : canDecide() ? '' : staticMode ? 'Answers go to the live desk.' : pub?.sign_in ? 'Sign in with WorkOS to answer.' : 'Only the owner can answer.');
  }
  $('ledger').classList.toggle('hidden', !ledger);
  if (ledger) {
    const n = k => Number(ledger[k] || 0);
    if (pub?.evidence === 'sprite-receipt') text('ledger', `LEDGER · ${ROUNDS_LEDGER}`);
    else if (!n('nights')) text('ledger', `LEDGER · this desk holds no real nights; the real Sprite nights are under Proof${n('sample_runs') ? ` · ${n('sample_runs')} sample ${n('sample_runs') === 1 ? 'run' : 'runs'} kept out` : ''}`);
    else text('ledger', `LEDGER · ${n('nights')} real ${n('nights') === 1 ? 'night' : 'nights'} · ${n('nights_with_damage')} with damage · ${n('caught')} caught · ${n('repaired')} darned · ${n('repairs_approved')} approved · ${n('false_alarms')} false alarms${n('sample_runs') ? ` · ${n('sample_runs')} sample runs kept out` : ''}${ledger.since ? ' · since ' + when(ledger.since).replace(/,.*/, '') : ''}`);
  }
  $('workos-box').classList.toggle('hidden', !workos);
  $('auth-login').classList.toggle('hidden', !pub?.sign_in || staticMode || Boolean(me?.signed_in));
  if (workos) text('workos', `WorkOS audit trail: ${Number(workos.events || 0)} events${workos.last_event_at ? ' · last ' + when(workos.last_event_at) : ''}`);
  renderApproval();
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
    box.append(el('p', '', `${f.approved_by ? 'Approved' : 'Declined'} by ${who.name || 'the owner'}${who.via === 'workos' ? ' (signed in with WorkOS)' : who.via === 'token' ? ' (operator token)' : ''}.`));
  } else if (f?.phase === 'awaiting_approval' && proposal && pub?.sign_in && !staticMode) {
    // Every approval is its own fresh WorkOS sign-in, bound server-side to this exact repair.
    const what = proposal.proposal?.path ? `${proposal.proposal.op} ${proposal.proposal.path}` : (proposal.proposal?.op || 'repair');
    box.append(el('p', '', `Waiting for the owner: ${what}.`));
    const a = el('a', 'button primary', 'Approve with a fresh WorkOS sign-in'); a.href = 'auth/login?approve=' + encodeURIComponent(f.id); box.append(a);
    box.append(el('p', 'small', 'Signing in records your WorkOS user id and first name in this desk\'s audit log. Needs an authenticator app.'));
  }
  box.classList.toggle('hidden', !box.children.length);
}
$('audit-export').onclick = () => job('audit_export').catch(e => showError(e));
// ---------- pat-down: a cached search for keys on every LGM Sprite ----------
const clock = d => new Date(d).toLocaleTimeString('en-IN', {timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', hour12: false}) + ' IST';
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
    catch (e) { words = e.status === 404 ? 'Nobody has patted the Sprites down yet.' : e.message; }
  }
  text('patdown-result', words); notice(words);
}
document.querySelectorAll('[data-patdown]').forEach(b => { b.onclick = patDown; });
function renderFeatures() {
  const f = features();
  text('voice-state', f.deepgram ? 'Deepgram turns your spoken question into text. Voice can ask, never approve a repair.' : 'Voice is off on this desk because Deepgram is not connected. Typed questions work.');
  $('record').disabled = busy || !f.deepgram || staticMode;
  $('record-boundary').disabled = busy || !f.deepgram || staticMode;
}
function showResult(operation, result) {
  if (operation === 'sample' && result.id) selected = result.id;
  if (operation === 'guard' || operation === 'night_two') text('guard-result', result.decision ? `${result.decision === 'block' ? '✗ Blocked' : '✓ Allowed'}: ${result.reason || ''}\n\n${pretty(result)}` : pretty(result));
  if (operation === 'audit_export') {
    const out = $('audit-result'); out.replaceChildren();
    if (result.url && /^https:\/\//.test(result.url)) { const a = el('a', '', 'Download the audit CSV (link expires in 10 minutes)'); a.href = result.url; a.rel = 'noreferrer'; out.append(a); }
    else out.append(document.createTextNode(`Export ${label(result.state || 'not ready')}. Try again in a minute.`));
  }
  if (operation === 'disable') notice('Guard disabled at the authoritative source. Refresh to see the new status.');
  if (operation === 'search') {
    const out = $('search-results'); out.replaceChildren();
    if (result.note) out.append(el('p', 'note', result.note));
    else if (result.mode === 'keyword-fallback') out.append(el('p', 'note', 'Pinecone unavailable, keyword fallback.'));
    if (!result.results?.length) out.append(card('No current matching incident', 'Disabled or missing records are left out, including stale vector hits.'));
    for (const item of result.results || []) {
      const n = card(item.id, `${item.summary} · Candidate only; a repair still has to be verified.`); n.append(whyPanel(item.why_it_matched)); out.append(n);
      if (!operator) continue;
      const b = el('button', 'small', 'Verify this prior repair');
      b.disabled = !run || run.investigation?.status !== 'reproduced' || !['investigated', 'awaiting_approval'].includes(run.phase);
      b.onclick = () => job('reuse', {incident_id: item.id}).catch(e => showError(e)); n.append(b);
    }
  }
  if (operation === 'box_refusal') renderRefusal(result);
  if (operation === 'ask' || operation === 'voice') {
    renderHeard(result);
    if (result.boundary_path) {
      const b = el('button', 'small', 'Mine'); b.disabled = !canDecide() || staticMode;
      b.onclick = () => ownerAct('boundary', {path: result.boundary_path, owner: 'mine', request_id: result.request_id}).catch(e => showError(e));
      $('heard').append(b);
    }
    text('answer', (result.question ? `You asked: “${result.question}”. ` : '') + (result.answer || ''));
    text('citations', result.citations?.length ? 'Receipts: ' + result.citations.join(' · ') : '');
    const src = result.audio ? `data:${result.audio_type};base64,${result.audio}` : result.fallback_audio?.replace(/^\//, '');
    if (src) { $('audio').src = src; $('audio').classList.remove('hidden'); }
  }
}
async function job(operation, data = {}) {
  if (busy) return;
  busy = true; buttonState(); notice(`${label(operation)} is running. Receipts are being recorded…`);
  try {
    let work = await api('/api/jobs', {method: 'POST', body: JSON.stringify({operation, data: {...data, run_id: selected}})});
    while (['queued', 'running'].includes(work.status)) { await sleep(800); await refresh(); work = await api('/api/jobs/' + work.id); }
    if (work.status !== 'complete') throw new Error(work.error || 'The operation did not complete.');
    notice(`${label(operation)} completed.`); showResult(operation, work.result); await refresh();
  } finally { busy = false; if (state) renderMemory(); buttonState(); }
}
async function publicCall(operation, data) {
  if (busy) return;
  busy = true; buttonState(); notice(`${label(operation)}…`);
  try { showResult(operation, await api('/api/public/' + operation, {method: 'POST', body: JSON.stringify(data)})); notice(''); }
  catch (e) {
    if (e.status === 429 && (e.data?.cached || e.data?.fallback_audio)) { showResult(operation, e.data.cached || {answer: "You've used today's spoken answers; here's the recorded briefing.", fallback_audio: e.data.fallback_audio}); notice("You've used today's tries; here's your last one."); }
    else throw e;
  } finally { busy = false; buttonState(); }
}
const act = (operation, data = {}) => (operator ? job(operation, data) : publicCall(operation, data)).catch(e => showError(e, () => act(operation, data)));
$('guard-form').onsubmit = e => { e.preventDefault(); act('guard', {command: $('command').value}); };
$('search-form').onsubmit = e => { e.preventDefault(); act('search', {query: $('query').value}); };
$('ask-form').onsubmit = e => { e.preventDefault(); act('ask', {question: $('question').value, speak: $('speak').checked}); };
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
$('record').onclick = recordVoice('record', 'Ask out loud', () => ({speak: $('speak').checked}));
$('record-boundary').onclick = recordVoice('record-boundary', 'Say a boundary', () => ({boundary: true}));

// ---------- drill ----------
const DRILL_STEPS = ['Your mistake is queued', 'LGM records the night, then hunts the guilty action from the saved states', 'Rewinds and the darn are checked'];
function renderDrill() {
  const d = pub?.drill;
  if (!d) { text('drill-left', 'The drill needs the live desk.'); buttonState(); return; }
  if (!$('drill-options').children.length) (d.options || []).forEach((o, i) => {
    const wrap = el('label', 'drill-option'), input = el('input'); input.type = 'radio'; input.name = 'drill-option'; input.value = o.id; input.checked = !i;
    wrap.append(input, el('span', '', o.label)); $('drill-options').append(wrap);
  });
  text('drill-left', staticMode ? 'This is a recorded replay; the drill runs on the live desk.' : !d.enabled ? 'The drill is switched off on this desk right now.' : d.busy ? 'Someone else is breaking it right now. Their result shows here when it lands.' : d.left_this_hour > 0 ? `${d.left_this_hour} ${d.left_this_hour === 1 ? 'try' : 'tries'} left this hour.` : "You've used this hour's tries; your last one is below.");
  buttonState();
}
function drillProgress(status, started, theirs) {
  const at = {queued: 0, running: 1, complete: 3, failed: -1}[status] ?? 1;
  $('drill-steps').replaceChildren(...DRILL_STEPS.map((s, i) => el('li', at === 3 || i < at ? 'done' : i === at ? 'now' : '', s)));
  text('drill-status', `${theirs ? "Someone else's drill · " : ''}${status === 'failed' ? 'did not finish' : label(status)} · ${Math.round((Date.now() - started) / 1000)} s`);
}
function renderDrillResult(picked, result, heading) {
  const box = $('drill-result'), r = result?.run || result; box.replaceChildren(); box.classList.remove('hidden');
  if (heading) box.append(el('p', 'lead', heading));
  if (!r?.actions) { box.append(el('p', '', 'The drill finished without a readable night.')); return; }
  localStorage.setItem('lgm-last-drill', JSON.stringify({picked, result: r}));
  const c = culpritOf(r), pair = el('div', 'pair');
  const you = el('div', 'card'); you.append(el('small', '', 'YOU PICKED'), el('strong', '', picked || 'Someone else picked'));
  const lgm = el('div', 'card found'); lgm.append(el('small', '', 'LGM FOUND, FROM THE STATES ALONE'), el('strong', '', c ? `Action ${c.number}: ${describe(c)}` : 'No reproduced action. See the receipt.'));
  pair.append(you, lgm);
  const list = el('ul', 'tags show-naughty show-darn'); list.append(...fixesOf(r).map(f => el('li', 'tag ' + (f.lgm ? 'darn-tag' : 'naughty'), `${f.ok ? '✓' : '✗'} ${f.name}: ${outcome(f)}`)));
  const show = el('button', '', 'Knit this drill into the scarf'); show.type = 'button';
  show.onclick = () => { run = r; go('night'); renderRun(true); };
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
  const saved = JSON.parse(localStorage.getItem('lgm-last-drill') || 'null');
  if (saved) renderDrillResult(saved.picked, saved.result, heading);
}
$('drill-form').onsubmit = async event => {
  event.preventDefault();
  const choice = document.querySelector('input[name="drill-option"]:checked');
  if (!choice || drillBusy) return;
  const picked = choice.nextElementSibling.textContent, started = Date.now();
  drillBusy = true; buttonState(); $('drill-progress').classList.remove('hidden'); $('drill-result').classList.add('hidden'); notice('');
  try {
    const work = await api('/api/public/drill', {method: 'POST', body: JSON.stringify({option: choice.value})});
    await pollDrill(work.id, picked, started);
  } catch (e) {
    const busyNow = [400, 409].includes(e.status) && /already running/i.test(e.data?.error || '');
    if (busyNow) {
      notice('Someone else is breaking it right now. Watch theirs.');
      if (e.data.watch) await pollDrill(e.data.watch, '', Date.now(), true).catch(x => showError(x));
      else { $('drill-progress').classList.add('hidden'); await lastDrill(''); }
    } else if (e.status === 429) {
      $('drill-progress').classList.add('hidden');
      notice("You've used today's tries; here's your last one.");
      if (e.data?.cached) renderDrillResult('Your last pick', e.data.cached); else lastDrill('');
    } else { text('drill-status', e.message); showError(e, () => $('drill-start').click()); }
  } finally {
    drillBusy = false;
    const fresh = await maybe('/api/public'); if (fresh?.drill && pub) pub.drill = fresh.drill;
    renderDrill();
  }
};

// ---------- proof receipts ----------
const when = d => { const t = new Date(d); return isNaN(t) ? d : t.toLocaleString('en-IN', {timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'}) + ' IST'; };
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
    if (typeof href === 'string' && /^https:\/\//.test(href)) { const a = el('a', '', 'Receipt'); a.href = href; a.rel = 'noreferrer'; li.append(a); }
    return li;
  }));
}

// ---------- health ----------
$('status').onclick = async () => {
  const box = $('health'); box.classList.remove('hidden'); box.replaceChildren(el('p', '', 'Checking…'));
  if (staticMode) { box.replaceChildren(el('p', '', 'Status lives on the live desk; this page is a recorded replay.')); return; }
  try {
    const h = await api('/api/public/health');
    const table = el('table', 'timings'), body = el('tbody');
    table.innerHTML = '<thead><tr><th scope="col">Connector</th><th scope="col">State</th><th scope="col">Last success</th></tr></thead>';
    for (const [name, c] of Object.entries(h.connectors || {})) { const tr = el('tr'); tr.append(el('td', '', name), el('td', '', c.ok ? '✓ working' : c.ok === false ? '✗ ' + (c.last_error ? 'last call failed' : 'down') : '· not used'), el('td', '', c.last_success ? when(c.last_success) : 'never')); body.append(tr); }
    table.append(body); box.replaceChildren(el('h2', '', 'Status'), table, el('p', 'note', h.generated_at ? 'Generated ' + when(h.generated_at) : ''));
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
  document.querySelectorAll('form.post button').forEach(b => { b.disabled = busy || staticMode; });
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
  if (selected) { const fresh = await api('/api/runs/' + selected); const changed = fresh.id !== run?.id; run = fresh; renderRun(changed); }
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

// ---------- boot: cold start, static replay, empty state ----------
function banner(nodes) { const b = $('banner'); b.replaceChildren(...nodes); b.classList.toggle('hidden', !nodes.length); }
let wakeNote = '';
async function wakeDesk() {
  const started = Date.now(); let wait = 1000;
  while (Date.now() - started < 20000) {
    let response = null;
    try { response = await fetch('api/public', {headers: {Accept: 'application/json'}}); } catch { /* sleeping Sprite or no network */ }
    if (response?.ok) { const data = await response.json().catch(() => null); if (data && 'featured' in data) return data; }
    if (response && [404, 405].includes(response.status)) { wakeNote = 'This page is a static copy with no live desk behind it, so everything below is read-only.'; return null; } // a static host
    text('caption', `Waking the Sprite… ${Math.round((Date.now() - started) / 1000)} s`);
    $('scarf').classList.add('waking');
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
  if (LIVE_DESK) { const a = el('a', '', 'The live desk is here.'); a.href = LIVE_DESK; a.rel = 'noreferrer'; nodes.push(a, document.createTextNode(' ')); }
  const src = el('a', '', LIVE_DESK ? 'Source on GitHub.' : 'Source and the live desk link are on GitHub.'); src.href = REPO; src.rel = 'noreferrer'; nodes.push(src);
  banner(nodes);
}
async function boot() {
  text('hook', HONESTY_HOOK); showTab(location.hash.slice(1));
  if (LIVE_DESK && location.origin !== LIVE_DESK) { $('live-link').href = LIVE_DESK; $('live-link').classList.remove('hidden'); }
  $('scarf').replaceChildren(); text('caption', 'Waking the Sprite…'); $('scarf').classList.add('waking');
  let desk = staticMode ? null : await wakeDesk();
  if (!desk) {
    desk = await loadReplay();
    if (!desk) { $('scarf').classList.remove('waking'); text('caption', "The desk isn't answering and no recorded replay was found."); notice("The desk isn't answering.", boot); return; }
    staticMode = true; document.body.classList.add('static');
    replayBanner(params.has('replay') ? 'Everything below is read-only.' : wakeNote || "The live desk didn't wake within 20 seconds, so this is a recorded copy of the desk, read-only.");
  } else banner([]);
  $('scarf').classList.remove('waking');
  pub = desk;
  const session = staticMode ? null : await maybe('/api/session');
  if (session?.token) token = session.token;
  setOperator(Boolean(token) && !preview && !staticMode);
  if (!staticMode && pub.sign_in) me = await maybe('/auth/me');
  renderFeatures(); renderDrill(); loadReceipts(); renderBox(); renderExtras();
  if (operator) return refresh();
  if (pub.featured) { run = pub.featured; renderRun(true); return; }
  // Real empty state: a desk with no night yet.
  resetNight(null); renderScarf(null);
  text('caption', 'No night has been recorded on this desk yet. You can still break one yourself.');
  text('sewn-tag', 'NO NIGHT YET'); buttonState();
}
boot().catch(e => showError(e, boot));
