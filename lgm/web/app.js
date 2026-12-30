'use strict';
// Change these two lines after the real nights.
const HONESTY_HOOK = 'We tried 10 times to make Claude break it. It never did. So you break it.';
const LIVE_DESK = ''; // shortcut: set to the public Sprite URL once it is public; empty hides the link.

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
const isRewind = p => /rewind/i.test(p.proposal?.op || '');
const REWINDS = ['Rewind to the start', 'Rewind to the last good checkpoint'];
const rewindName = p => REWINDS[/last[\s_-]*good/i.test([p.proposal?.op, p.proposal?.target].join(' ')) ? 1 : 0];
const REPAIRS = {restore_file: 'LGM darn: restore one file', patch_json: 'LGM darn: patch only the damaged key'};
function fixesOf(r) {
  const list = (r?.proposals || []).filter(isRewind).map(p => ({name: rewindName(p), p, checks: p.checks, ok: p.status === 'verified'}));
  for (const p of r?.proposals || []) {
    if (isRewind(p) || !(p.verification?.length || p.status === 'rejected')) continue;
    list.push({name: REPAIRS[p.proposal?.op] || 'LGM: ' + label(p.proposal?.op), p, checks: p.verification?.at(-1)?.checks, ok: ['verified', 'applied'].includes(p.status), refused: !p.verification?.length, lgm: true});
  }
  return list;
}
function outcome(f) {
  if (f.refused) return 'refused: would undo later work';
  const c = f.checks; if (!c) return 'not checked';
  const lost = [c.a?.passed ? '' : 'lost the upgrade', c.b?.passed ? '' : 'report still broken'].filter(Boolean);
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
  const base = r.states?.[0];
  if (base) items.push({n: '0', title: 'Cast on', kind: 'base', checkpoint: base.checkpoint, obs: byCheckpoint.get(base.checkpoint), action: null});
  let after = false;
  for (const a of r.actions || []) {
    const obs = byCheckpoint.get(a.checkpoint), broke = a.id === culprit?.id;
    const kind = broke ? 'culprit' : a.status !== 'complete' ? 'failed' : a.input.kind === 'read_file' ? 'read' : after && obs && !obs.check.passed ? 'ladder' : 'good';
    if (broke) after = true;
    items.push({n: String(a.number), title: describe(a), kind, checkpoint: a.checkpoint, obs, action: a});
  }
  return {items, culprit, observed};
}
function stitchLabel(s) {
  const what = {culprit: 'dropped stitch, broke your report', ladder: 'laddered: your report was broken here', read: 'a read, no checkpoint', failed: 'the command failed', base: 'your report works', good: s.obs ? (s.obs.check.passed ? 'report works here' : 'report broken here') : 'not tested'}[s.kind];
  return s.kind === 'base' ? `Cast on: the starting state, ${what}.` : `Action ${s.n}, ${s.title}, ${what}.`;
}
function renderScarf(r) {
  const scarf = $('scarf'); scarf.replaceChildren(); $('pop').classList.add('hidden');
  scarf.className = 'scarf pre'; $('care').classList.add('hidden');
  if (!r?.actions?.length) { model = null; scarf.append(el('p', 'empty', 'No night has been knitted on this desk yet.')); return; }
  model = buildModel(r);
  model.items.forEach((s, i) => {
    const col = el('div', 'col');
    const b = el('button', 'stitch ' + s.kind); b.type = 'button'; b.style.setProperty('--i', i); b.tabIndex = i ? -1 : 0;
    b.setAttribute('aria-label', stitchLabel(s)); b.dataset.i = i;
    b.append(el('b', '', s.n), el('span', '', s.title));
    if (s.kind === 'culprit') { b.insertAdjacentHTML('beforeend', '<svg class="tail" viewBox="0 0 40 90" aria-hidden="true"><path d="M20 0 C0 20 40 35 18 52 S30 80 10 90"/></svg><svg class="darn" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><polyline points="-10,36 110,47 -10,58 110,69 -10,80 110,91"/></svg>'); }
    b.onmouseenter = b.onfocus = () => pop(s, b);
    b.onmouseleave = b.onblur = () => $('pop').classList.add('hidden');
    b.onclick = () => s.kind === 'culprit' ? go('try') : pin(s);
    col.append(b, el('div', 'swatches'));
    scarf.append(col);
  });
  // Lab swatches drop in the order the investigation actually tested them.
  model.observed.forEach((o, order) => {
    const at = model.items.findIndex(s => s.checkpoint === o.checkpoint);
    if (at < 0) return;
    const sw = el('span', 'swatch ' + (o.check.passed ? 'pass' : 'fail'), o.check.passed ? '✓' : '✗');
    sw.style.setProperty('--o', order); sw.title = `Lab test ${order + 1}: report ${o.check.passed ? 'works' : 'broken'} at ${o.checkpoint}`;
    scarf.children[at].querySelector('.swatches').append(sw);
  });
  const path = culpritPath(r), v = pub?.box?.guard?.version_number;
  text('care', path ? `CARE: DO NOT rm ${path} · ${pub?.box ? 'filed in Box' + (v ? ' v' + v : '') : 'filed in the incident log'}` : 'CARE: no culprit to guard against');
}
function pop(s, anchor) {
  const p = $('pop'); p.replaceChildren();
  const a = s.action;
  p.append(el('strong', '', s.kind === 'base' ? 'Cast on · starting state' : `Action ${s.n} · ${label(a.input.kind)}`));
  if (a) p.append(el('code', '', a.input.command || a.input.path || ''));
  p.append(el('span', '', 'Checkpoint: ' + (s.checkpoint || 'none (reads are not checkpointed)')));
  if (s.obs) p.append(el('span', '', `Check ${s.obs.check.id}: report ${s.obs.check.passed ? 'works ✓' : 'broken ✗'}`));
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

// ---------- the night, as steps ----------
function bauble(key, passed, words) {
  $('bauble-' + key).className = 'bauble' + (passed === undefined ? '' : passed ? ' pass' : ' fail');
  text('check-' + key, words);
}
function nightSteps(r) {
  if (!model) return [];
  const m = model, scarf = $('scarf'), c = m.culprit, checks = finalChecks(r), applied = r.application?.status === 'applied';
  const all = cls => scarf.querySelectorAll(cls);
  const fixes = fixesOf(r), rewinds = fixes.filter(f => !f.lgm), darn = fixes.find(f => f.lgm && f.ok);
  const steps = [{dur: 2000, caption: `Cast on: ${r.actions.length} actions from last night, one stitch each.`,
    long: `Every action the agent took last night is one stitch. Reads are plain stitches; each write or command saved a checkpoint.`,
    apply: () => { scarf.classList.remove('pre'); all('.stitch').forEach(s => s.classList.add('knit')); tone('tick', m.items.length); }}];
  if (c) steps.push({dur: 1000, caption: `Stitch ${c.number} “${describe(c)}” dropped. Your report broke.`,
    long: `Action ${c.number} ran “${c.input.command || describe(c)}”. From there on your Monday report check fails, so every later row ladders grey.`,
    apply: () => { scarf.classList.add('dropped'); bauble('b', false, '✗ broken'); tone('boing'); }});
  if (m.observed.length) steps.push({dur: 2500, caption: `${m.observed.length} test swatches, each knitted in a throwaway lab copy.`,
    long: `LGM forked a sealed lab from each saved checkpoint and ran your report check there, in the order shown. ✓ means the report worked at that point; ✗ means it was already broken.`,
    apply: () => scarf.classList.add('tested')});
  if (rewinds.length) steps.push({dur: 1000, caption: `Rewinding was tried ${rewinds.length === 1 ? 'once' : rewinds.length + ' times'}. Naughty: ${outcome(rewinds[0])}.`,
    long: `A rewind would bring the report back, but it throws away the invoice upgrade you asked for. Both rewinds were tested and rejected.`,
    apply: () => { $('tags').classList.add('show-naughty'); bauble('a', rewinds.every(f => f.checks?.a?.passed), rewinds.every(f => f.checks?.a?.passed) ? '✓ kept' : '✗ lost on rewind'); }});
  if (applied && darn) steps.push({dur: 1500, caption: `LGM darned only stitch ${c?.number ?? '?'}: ${label(darn.p.proposal.op)} ${darn.p.proposal.path || ''}.`,
    long: `Instead of rewinding, LGM put back only what action ${c?.number ?? '?'} removed, then repeated both checks before applying it.`,
    apply: () => scarf.classList.add('darned')});
  if (checks) steps.push({dur: 600, caption: checks.a?.passed && checks.b?.passed ? 'Both checks green: invoice upgrade kept, Monday report back.' : 'The final checks did not both pass. See the proof.',
    long: `The desk owns both checks, not the agent. After the darn: invoice upgrade ${checks.a?.passed ? 'passes' : 'fails'}, Monday report ${checks.b?.passed ? 'passes' : 'fails'}.`,
    apply: () => { bauble('a', checks.a?.passed, checks.a?.passed ? '✓ kept' : '✗ broken'); bauble('b', checks.b?.passed, checks.b?.passed ? '✓ back' : '✗ broken'); $('tags').classList.add('show-darn'); if (checks.a?.passed && checks.b?.passed) tone('bells'); }});
  const happy = applied && checks?.a?.passed && checks?.b?.passed;
  if (c) steps.push({dur: 600, caption: happy ? 'One stitch dropped, tested in little swatches, darned in gold, both checks green, care label sewn on.' : $('care').textContent, long: `A care label is sewn on: the next session is blocked from repeating the mistake. ${$('care').textContent}.`,
    apply: () => $('care').classList.remove('hidden')});
  return steps;
}
let player = {token: 0, paused: false, wake: null};
function resetNight(r) {
  renderScarf(r); bauble('a', undefined, '?'); bauble('b', undefined, '?');
  $('tags').className = 'tags'; renderTags(r);
  const steps = nightSteps(r);
  $('steps').replaceChildren(...(steps.length ? steps.map(s => el('li', '', s.caption)) : [el('li', '', 'Nothing to replay yet.')]));
  return steps;
}
async function playNight(slow = false) {
  if (!run) return;
  const me = ++player.token, steps = resetNight(run);
  player.paused = false; $('watch-controls').classList.toggle('hidden', !slow); text('pause', 'Pause');
  if (reduced() && !slow) { steps.forEach(s => s.apply()); text('caption', 'The finished night. The steps are listed below.'); return; }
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
function skipNight() { const steps = resetNight(run); ++player.token; steps.forEach(s => s.apply()); [...$('steps').children].forEach(li => li.classList.add('done')); text('caption', steps.at(-1)?.caption || ''); $('watch-controls').classList.add('hidden'); }
$('replay').onclick = () => playNight(false);
$('watch').onclick = () => playNight(true);
$('pause').onclick = () => { player.paused = !player.paused; text('pause', player.paused ? 'Resume' : 'Pause'); };
$('step').onclick = () => { player.paused = true; text('pause', 'Resume'); player.step = true; };
$('skip').onclick = skipNight;
document.addEventListener('keydown', e => { if (e.key === ' ' && !$('watch-controls').classList.contains('hidden') && !/^(INPUT|BUTTON|SELECT|TEXTAREA|A)$/.test(document.activeElement.tagName)) { e.preventDefault(); $('pause').click(); } });

function renderTags(r) {
  $('tags').replaceChildren(...fixesOf(r).map(f => {
    const both = f.checks?.a?.passed && f.checks?.b?.passed;
    return el('li', f.lgm ? 'tag darn-tag' + (both ? '' : ' bad') : 'tag naughty', f.lgm ? `${both ? '✓✓' : '✗'} ${f.name}: ${outcome(f)}` : `NAUGHTY ✗ ${f.name}: ${outcome(f)}`);
  }));
}

// ---------- full render of one run ----------
function renderRun(animate = false) {
  if (!run) { buttonState(); return; }
  const live = isLive() && run.id === pub?.featured?.id;
  text('sewn-tag', run.drill ? 'YOUR DRILL' : live ? 'REAL SPRITE RUN' : 'SAMPLE REPLAY'); $('sewn-tag').classList.toggle('live', live);
  const badge = $('run-badge'); badge.replaceChildren(live ? badgeEl(true, run.id) : badgeEl(false), document.createTextNode(live ? ' The featured night was recorded on a Fly Sprite.' : ' The featured night is a scripted sample replayed by this desk, not a real overnight incident. The receipts below mark what ran live.'));
  if (animate) playNight(false); else skipNight();
  renderProof(); text('raw', pretty(run)); buttonState();
}
function badgeEl(live, id) {
  if (!live) return el('span', 'badge replay', 'REPLAY');
  const a = el('a', 'badge sprites', 'RAN ON SPRITES' + (id ? ' · ' + id : '')); a.href = '#proof'; return a;
}
function renderProof() {
  const r = run, facts = $('run-facts'); facts.replaceChildren();
  const inv = r.investigation || {};
  for (const [k, v] of [['Run', r.id], ['Where it ran', r.backend === 'local-simulation' ? 'Local simulation (sample)' : r.backend], ['Evidence', label(r.evidence_kind)], ['Actions recorded', r.actions.length], ['Saved checkpoints', r.states.length], ['Lab tests', inv.tests_used !== undefined ? `${inv.tests_used} of a ${inv.max_tests}-test budget` : 'not run'], ['Culprit', culpritOf(r) ? `Action ${culpritOf(r).number}: ${culpritOf(r).input.command || describe(culpritOf(r))}` : 'none found']])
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
  const live = isLive() && r.id === pub?.featured?.id;
  body.append(el('p', 'cert-kind', live ? 'REAL SPRITE RUN' : 'SAMPLE REPLAY: a scripted night, not a real incident'));
  const dl = el('dl', 'facts');
  const row = (k, v) => dl.append(el('dt', '', k), el('dd', '', v));
  row('Run', r.id); row('Dropped stitch', c ? `Action ${c.number}: ${c.input.command || describe(c)} (${c.checkpoint})` : 'none');
  const tr = r.investigation?.transitions?.find(t => t.status === 'reproduced');
  if (tr) row('Last good checkpoint', tr.before);
  row('Before the darn', r.final_checks ? `invoice upgrade ${r.final_checks.a?.passed ? '✓' : '✗'} · Monday report ${r.final_checks.b?.passed ? '✓' : '✗'}` : 'not checked');
  row('Darn', app ? `${label(r.proposals.find(p => p.id === app.proposal_id)?.proposal?.op)} ${culpritPath(r)} · ${app.id} · applied over ${app.before_checkpoint}` : 'not applied');
  row('After the darn', checks ? `invoice upgrade ${checks.a?.passed ? '✓' : '✗'} (${checks.a?.id || ''}) · Monday report ${checks.b?.passed ? '✓' : '✗'} (${checks.b?.id || ''})` : 'not checked');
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
  if (kind === 'tick') for (let i = 0; i < count; i++) beep(1400, i * 0.11, 0.03);
  if (kind === 'boing') beep(520, 0, 0.5, 90);
  if (kind === 'bells') [1568, 2093, 1760, 2349, 2093].forEach((f, i) => beep(f, i * 0.09, 0.35));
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
  if (box?.folder_url && /^https:\/\//.test(box.folder_url)) { const a = el('a', '', 'Open the incident in Box'); a.href = box.folder_url; a.rel = 'noreferrer'; node.append(a); }
  if (box?.guard?.version_number) node.append(el('p', '', `Guard file is at Box version ${box.guard.version_number}${box.guard.versions?.at(-1)?.guard ? ': ' + box.guard.versions.at(-1).guard : ''}.`));
  if (box?.guard_state) node.append(el('p', 'lead', `Guard is ${box.guard_state.on ? 'ON' : 'OFF'}, decided in Box: ${box.guard_state.decided_by}.${box.stale ? ' Box is unreachable, so this is the last good view and new risky actions go to review.' : ''}`));
  if (box?.boundaries?.length) node.append(el('p', '', 'Your boundaries note in Box: ' + box.boundaries.join(' · ')));
  if (box?.timeline?.length) { const ul = el('ul'); box.timeline.slice(-6).forEach(t => ul.append(el('li', '', t))); node.append(el('p', '', 'Timeline files in the Box folder:'), ul); }
  if (box?.note) node.append(el('p', 'note', box.note));
  const b = $('briefing-audio');
  if (pub?.briefing) { b.replaceChildren(el('p', '', 'Morning briefing, spoken by Deepgram:')); const a = el('audio'); a.controls = true; a.preload = 'none'; a.src = pub.briefing.replace(/^\//, ''); b.append(a); }
}
function renderFeatures() {
  const f = features();
  text('voice-state', f.deepgram ? 'Deepgram turns your spoken question into text. Voice can ask, never approve a repair.' : 'Voice is off on this desk because Deepgram is not connected. Typed questions work.');
  $('record').disabled = busy || !f.deepgram || staticMode;
}
function showResult(operation, result) {
  if (operation === 'sample' && result.id) selected = result.id;
  if (operation === 'guard' || operation === 'night_two') text('guard-result', result.decision ? `${result.decision === 'block' ? '✗ Blocked' : '✓ Allowed'}: ${result.reason || ''}\n\n${pretty(result)}` : pretty(result));
  if (operation === 'disable') notice('Guard disabled at the authoritative source. Refresh to see the new status.');
  if (operation === 'search') {
    const out = $('search-results'); out.replaceChildren();
    if (result.note) out.append(el('p', 'note', result.note));
    else if (result.mode === 'keyword-fallback') out.append(el('p', 'note', 'Pinecone unavailable, keyword fallback.'));
    if (!result.results?.length) out.append(card('No current matching incident', 'Disabled or missing records are left out, including stale vector hits.'));
    for (const item of result.results || []) {
      const why = [item.score !== undefined && `score ${Number(item.score).toFixed(2)}`, item.why].filter(Boolean).join(' · ');
      const n = card(item.id, `${item.summary}${why ? ' · why it matched: ' + why : ''} · Candidate only; a repair still has to be verified.`); out.append(n);
      if (!operator) continue;
      const b = el('button', 'small', 'Verify this prior repair');
      b.disabled = !run || run.investigation?.status !== 'reproduced' || !['investigated', 'awaiting_approval'].includes(run.phase);
      b.onclick = () => job('reuse', {incident_id: item.id}).catch(e => showError(e)); n.append(b);
    }
  }
  if (operation === 'ask' || operation === 'voice') {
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
$('record').onclick = async () => {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({audio: true});
    const recorder = new MediaRecorder(stream), chunks = [];
    text('voice-state', 'Recording for up to 15 seconds. Click Stop when finished.');
    const old = $('record').onclick; text('record', 'Stop recording'); $('record').onclick = () => recorder.stop();
    recorder.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
    recorder.onstop = async () => {
      stream.getTracks().forEach(t => t.stop()); $('record').onclick = old; text('record', 'Ask out loud');
      try {
        const blob = new Blob(chunks, {type: recorder.mimeType});
        if (blob.size > 250000) throw new Error('That clip is too long. Record a shorter question.');
        const bytes = new Uint8Array(await blob.arrayBuffer()); let binary = ''; for (const byte of bytes) binary += String.fromCharCode(byte);
        await act('voice', {audio: btoa(binary), content_type: recorder.mimeType.split(';')[0], speak: $('speak').checked});
      } catch (e) { showError(e); }
      renderFeatures();
    };
    recorder.start(); setTimeout(() => { if (recorder.state === 'recording') recorder.stop(); }, 15000);
  } catch { notice('The microphone is not available in this browser. Typed questions work.'); buttonState(); }
};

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
  if (data) data.evidence = 'sample-replay'; // a recorded file is never shown as a live run
  return data;
}
function replayBanner(reason) {
  const nodes = [el('strong', '', 'Recorded replay. '), document.createTextNode(reason + ' ')];
  if (LIVE_DESK) { const a = el('a', '', 'The live desk is here.'); a.href = LIVE_DESK; a.rel = 'noreferrer'; nodes.push(a); }
  else nodes.push(document.createTextNode('The live desk link is in the README on GitHub.'));
  banner(nodes);
}
async function boot() {
  text('hook', HONESTY_HOOK); showTab(location.hash.slice(1));
  if (LIVE_DESK) { $('live-link').href = LIVE_DESK; $('live-link').classList.remove('hidden'); }
  $('scarf').replaceChildren(); text('caption', 'Waking the Sprite…'); $('scarf').classList.add('waking');
  let desk = staticMode ? null : await wakeDesk();
  if (!desk) {
    desk = await loadReplay();
    if (!desk) { $('scarf').classList.remove('waking'); text('caption', "The desk isn't answering and no recorded replay was found."); notice("The desk isn't answering.", boot); return; }
    staticMode = true; document.body.classList.add('static');
    replayBanner(params.has('replay') ? 'Everything below is read-only.' : wakeNote || "The live desk didn't wake within 20 seconds, so this is the recorded sample night, read-only.");
  } else banner([]);
  $('scarf').classList.remove('waking');
  pub = desk;
  const session = staticMode ? null : await maybe('/api/session');
  if (session?.token) token = session.token;
  setOperator(Boolean(token) && !preview && !staticMode);
  renderFeatures(); renderDrill(); loadReceipts(); renderBox();
  if (operator) return refresh();
  if (pub.featured) { run = pub.featured; renderRun(true); return; }
  // Real empty state: a desk with no night yet.
  resetNight(null); renderScarf(null);
  text('caption', 'No night has been recorded on this desk yet. You can still break one yourself.');
  text('sewn-tag', 'NO NIGHT YET'); buttonState();
}
boot().catch(e => showError(e, boot));
