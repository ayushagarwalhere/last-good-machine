'use strict';
const $ = id => document.getElementById(id);
let token = sessionStorage.getItem('lgm-token') || '', selected = '', run = null, state = null, pub = null, busy = false, operator = false, drillBusy = false;
// ?public shows an operator exactly what a judge without a token sees.
const preview = new URLSearchParams(location.search).has('public');
const pretty = value => JSON.stringify(value, null, 2);
const text = (id, value) => { $(id).textContent = value; };
const label = value => String(value || '').replaceAll('_', ' ');
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const el = (tag, className, content) => { const node = document.createElement(tag); if (className) node.className = className; if (content !== undefined) node.textContent = content; return node; };
function notice(message, error = false) { text('notice', message); $('notice').classList.toggle('error', error); }
async function api(path, options = {}) {
  const auth = token && !preview ? {'Authorization': `Bearer ${token}`} : {};
  const response = await fetch(path, {...options, headers: {'Content-Type': 'application/json', ...auth, ...(options.headers || {})}});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) { const error = new Error(data.error || `HTTP ${response.status}`); error.status = response.status; throw error; }
  return data;
}
const maybe = path => api(path).catch(() => null);
const features = () => (operator && state?.features) || pub?.features || {};

// Story helpers: one place turns a run into the plain-words outcome.
const culpritOf = r => { const id = r?.investigation?.transitions?.find(t => t.status === 'reproduced')?.action_id; return r?.actions?.find(a => a.id === id); };
const describe = a => a.input.description || a.input.command || `${label(a.input.kind)} ${a.input.path || ''}`.trim();
const isRewind = p => /rewind/i.test(p.proposal?.op || '');
const REWINDS = ['Rewind to the start of the night', 'Rewind to the last good checkpoint (just before the tidy-up)'];
const rewindName = p => REWINDS[/last[\s_-]*good/i.test([p.proposal?.op, p.proposal?.target, p.proposal?.explanation].join(' ')) ? 1 : 0];
const REPAIRS = {restore_file: ['LGM: restore one file', 'Restores only what the bad action removed. Later work stays.'], patch_json: ['LGM: patch only the damaged key', 'Changes only the keys the bad action damaged. Later edits to the same file stay.']};
function fixesOf(r) {
  const rewinds = new Map();
  for (const p of r?.proposals || []) if (isRewind(p)) rewinds.set(rewindName(p), p);
  const list = REWINDS.filter(n => rewinds.has(n)).map(n => ({name: n, p: rewinds.get(n), checks: rewinds.get(n).checks, ok: rewinds.get(n).status === 'verified', note: 'Undoes everything after that point, including work you wanted.'}));
  // Every selective repair in order, so a refused whole-file restore shows before the key patch that replaced it.
  for (const p of r?.proposals || []) {
    if (isRewind(p) || !(p.verification?.length || p.status === 'rejected')) continue;
    const [name, note] = REPAIRS[p.proposal?.op] || ['LGM: ' + label(p.proposal?.op), 'A selective repair from the recorded evidence.'];
    list.push({name, p, checks: p.verification?.at(-1)?.checks, ok: ['verified', 'applied'].includes(p.status), refused: !p.verification?.length, note: p.verification?.length ? note : p.reason || 'Refused before testing.', lgm: true});
  }
  return list;
}
function outcome(checks) {
  if (!checks) return 'not checked';
  const lost = [checks.a?.passed ? '' : 'upgrade lost', checks.b?.passed ? '' : 'report broken'].filter(Boolean);
  return lost.length ? '✗ ' + lost.join(' · ') : '✓✓ both work';
}
const verdictOf = f => f.refused ? '✗ refused: would undo later work' : outcome(f.checks);
function versusList(parent, r) {
  parent.replaceChildren();
  for (const f of fixesOf(r)) {
    const li = el('li', f.checks?.a?.passed && f.checks?.b?.passed ? 'win' : 'lose');
    li.append(el('strong', '', f.name), el('span', '', verdictOf(f)));
    parent.append(li);
  }
  return parent.children.length;
}

function buttonState() {
  const phase = run?.phase, reproduced = run?.investigation?.status === 'reproduced';
  const room = (run?.proposals || []).filter(p => !isRewind(p)).length < 3;
  $('sample').disabled = busy || state?.backend !== 'local-simulation';
  $('investigate').disabled = busy || !['regression', 'investigated', 'investigation_incomplete'].includes(phase);
  $('rewind').disabled = busy || !reproduced || !room || !['investigated', 'awaiting_approval'].includes(phase);
  $('propose').disabled = busy || !reproduced || !room || !['investigated', 'awaiting_approval'].includes(phase);
  $('apply').disabled = busy || phase !== 'awaiting_approval' || !run.proposals.some(p => p.status === 'verified');
  $('download').disabled = !run;
  $('night-two').disabled = busy || !run?.incident;
  $('publish').classList.toggle('hidden', !operator || run?.memory_status !== 'pending');
  $('index').classList.toggle('hidden', !operator || !features().pinecone || !run?.incident);
  $('record').disabled = busy || !features().deepgram;
  document.querySelectorAll('form:not(#drill-form) button').forEach(b => { b.disabled = busy; });
  const d = pub?.drill;
  $('drill-start').disabled = drillBusy || !d?.enabled || d.busy || !(d.left_this_hour > 0) || !d.options?.length;
}
const SAMPLE = ['Sample replay', 'A scripted night replayed by this desk, not a real overnight incident. Live Sprite runs are listed under “What ran live on Sprites”.'];
const EVIDENCE = {
  'scripted-local-fixture': SAMPLE,
  'sample-replay': SAMPLE,
  'sprite-live': ['Real Sprite run', 'Recorded on a Fly Sprite. Every claim below links to a receipt.'],
  'sprite-sample-awaiting-agent': ['Real Sprite run · sample projects', 'Recorded on a Fly Sprite with the sample projects. Check the receipts before trusting it.'],
};
const liveRuns = JSON.parse(sessionStorage.getItem('lgm-live') || '[]');
function evidence(r) {
  const featured = pub?.featured && r.id === pub.featured.id;
  const [name, note] = EVIDENCE[r.evidence_kind] || (featured && EVIDENCE[pub.evidence]) || [label(r.evidence_kind) || 'Unlabelled run', 'Unrecognized evidence kind. Inspect the raw receipts.'];
  return liveRuns.includes(r.id) ? [name + ' · live replay', note + ' You replayed it live in this browser just now.'] : [name, note];
}
const isSample = r => EVIDENCE[r.evidence_kind] === SAMPLE || String(r.evidence_kind).includes('local') || (pub?.featured?.id === r.id && pub.evidence === 'sample-replay');
function verdict(key, passed, words) {
  $('verdict-' + key).className = 'ornament ' + key + (passed === undefined ? '' : passed ? ' pass' : ' fail');
  text('icon-' + key, passed === undefined ? '?' : passed ? '✓' : '✗'); text('check-' + key, words);
}
function renderCompare() {
  const fixes = fixesOf(run);
  if (!fixes.length) return;
  const grid = $('compare-grid'); grid.replaceChildren();
  for (const f of fixes) {
    const node = el('article', 'fix ' + (f.ok ? 'accepted' : 'rejected') + (f.lgm ? ' lgm' : ''));
    const status = ['rejected', 'verified'].includes(f.p.status) ? '' : ' · ' + label(f.p.status);
    node.append(el('p', 'fix-tag', (f.ok ? 'Accepted' : 'Rejected') + status), el('h3', '', f.name));
    const list = el('ul', 'fix-checks');
    if (f.refused) list.append(el('li', 'fail', '✗ Refused before testing'));
    else for (const [k, yes, no] of [['a', 'Invoice upgrade kept', 'Invoice upgrade lost'], ['b', 'Monday report works', 'Monday report broken']]) {
      const passed = f.checks?.[k]?.passed;
      list.append(el('li', passed ? 'pass' : 'fail', `${passed ? '✓' : '✗'} ${passed ? yes : no}`));
    }
    node.append(list, el('p', 'micro', f.note)); grid.append(node);
  }
}
function stitch(number, title, subtitle, status, detail) {
  const node = el('button', 'stitch ' + status); node.type = 'button';
  node.append(el('b', '', number), el('span', '', title), el('em', '', subtitle)); node.title = title + ' · ' + subtitle;
  node.onclick = () => { text('action-detail', pretty(detail) + (detail.action?.diffs?.length ? '\n\nFILE DIFFS\n' + detail.action.diffs.map(d => d.preview).join('\n') : '')); $('selected-action').classList.remove('hidden'); };
  $('timeline').append(node);
}
function renderRun() {
  if (!run) { buttonState(); return; }
  const applied = run.application?.status === 'applied';
  const checks = applied ? run.application.verification.checks : run.final_checks;
  const [evName, evNote] = evidence(run), sample = isSample(run);
  text('evidence-name', evName); text('evidence-note', evNote);
  $('evidence-badge').classList.toggle('local', sample);
  if (!operator) text('mode', sample ? 'SAMPLE REPLAY' : evName.toUpperCase());
  text('story-label', sample ? 'THE SAMPLE NIGHT, IN PLAIN WORDS' : 'YOUR NIGHT RUN, IN PLAIN WORDS');
  const culprit = culpritOf(run), fixes = fixesOf(run);
  const rejected = fixes.filter(f => !f.lgm && !f.ok).length;
  text('intro', `${sample ? 'In this sample replay, your' : 'Your'} agent recorded ${run.actions.length} actions. ` + (culprit ? `Action ${culprit.number}, “${describe(culprit)}”, broke your Monday sales report.` : run.phase === 'healthy' ? 'No check broke.' : 'The desk is still looking for the action that broke your report.'));
  text('result', run.phase === 'declined' ? `LGM declined to repair: ${run.decline?.reason || 'no safe selective repair'}. Nothing was changed.` : applied ? `${rejected > 1 ? 'Both rewinds were' : rejected ? 'Rewinding was' : 'Nothing was'} rejected for losing the upgrade. LGM repaired only what action ${culprit?.number ?? '?'} changed, and both checks pass.` : rejected ? 'Rewinding was rejected because it loses the upgrade. The selective repair is next.' : '');
  $('versus').classList.toggle('hidden', !versusList($('versus'), run));
  if (!checks) { verdict('a', undefined, 'Not checked yet'); verdict('b', undefined, 'Not checked yet'); }
  else {
    verdict('a', checks.a.passed, checks.a.passed ? 'Upgrade still works' : 'Upgrade is broken');
    verdict('b', checks.b.passed, checks.b.passed ? (applied ? 'Report is back' : 'Report works') : 'Report is broken');
  }
  renderCompare();
  text('preserved', applied ? 'Your invoice code untouched · only the declared file changed · both checks repeated.' : 'Both checks belong to the desk, not to the agent.');
  text('phase', label(run.phase)); text('count-actions', run.actions.length); text('count-states', run.states.length);
  text('count-tests', run.investigation?.tests_used ?? 'Not run'); text('evidence-kind', evName);
  $('timeline').replaceChildren();
  const observed = new Map((run.investigation?.observed || []).map(o => [o.checkpoint, o]));
  const baseline = run.states[0];
  if (baseline) stitch('0', 'Cast on', 'Your report works', 'good', observed.get(baseline.checkpoint) || baseline);
  for (const action of run.actions) {
    const observation = observed.get(action.checkpoint);
    const kind = action.input.kind;
    let status = action.status !== 'complete' ? 'failed' : kind === 'read_file' ? 'read' : observation ? (observation.check.passed ? 'good' : 'failed') : 'untested';
    const broke = action.id === culprit?.id, mended = applied && status === 'failed';
    if (broke) status += ' culprit'; if (mended) status += ' mended';
    const subtitle = observation ? (observation.check.passed ? 'Report works here' : broke ? 'This broke your report' : 'Report broken here') : kind === 'read_file' ? 'Read · no checkpoint' : label(action.status);
    stitch(action.number, describe(action), subtitle + (mended ? (broke ? ' · darned, work kept' : ' · back in place') : ''), status, {action, observation});
  }
  if (applied) stitch('✳', 'One-file repair', 'Upgrade kept · report back', 'repair', run.application);
  text('timeline-note', applied ? 'The darn restores only the missing piece. The upgrade and the later notes stay in the final state.' : 'Each saved state is tested in a fresh lab copy.');
  const investigation = run.investigation;
  text('finding', investigation ? `${label(investigation.status)} · ${investigation.tests_used} check runs within a ${investigation.max_tests}-test budget. ${investigation.reason || 'Boundary checks repeat before action replay.'}` : 'Investigate every saved state, then repeat and replay the passing-to-failing transitions.');
  $('transitions').replaceChildren();
  for (const transition of investigation?.transitions || []) card($('transitions'), `${label(transition.status)} · ${transition.action_id}`, `Before ${transition.before} → after ${transition.after}. This is evidence of a checked transition, not a claim of unique root cause.`, transition.status !== 'reproduced');
  $('proposals').replaceChildren();
  for (const proposal of run.proposals) card($('proposals'), `${label(proposal.status)} · ${isRewind(proposal) ? rewindName(proposal) : label(proposal.proposal.op)}`, proposal.reason || proposal.proposal.explanation || 'Inspect the raw verification receipts for both projects.', !['verified', 'applied'].includes(proposal.status));
  text('raw', pretty(run));
  buttonState();
}
function card(parent, title, body, rejected = false) {
  const node = el('div', 'receipt-card' + (rejected ? ' rejected' : ''));
  node.append(el('strong', '', title), el('p', '', body)); parent.append(node); return node;
}
function renderFeatures() {
  const f = features(), known = Object.keys(f).length > 0;
  document.querySelectorAll('#connectors .chip').forEach(chip => {
    chip.dataset.name ??= chip.textContent;
    const on = f[chip.dataset.feature];
    chip.classList.toggle('on', on === true); chip.classList.toggle('off', known && !on);
    chip.textContent = `${chip.dataset.name} ${on ? '✓ live' : known ? '· not connected' : '· checking'}`;
  });
  if (!known) return;
  text('search-provider', f.pinecone ? 'Pinecone finds similar past incidents; the saved record must still match. Similarity never approves a repair.' : 'Keyword search over saved incidents. Pinecone is not connected on this desk.');
  text('voice-state', f.deepgram ? 'Deepgram turns your spoken question into text. Voice can ask, never approve a repair.' : 'Voice is off on this desk because Deepgram is not connected. Typed questions work.');
}
function renderMemory() {
  const memory = state.memory;
  text('mode', state.backend === 'local-simulation' ? 'LOCAL SIMULATION' : 'EXPERIMENTAL SPRITES');
  text('memory-state', `${label(memory.source || state.backend)} · ${memory.stale ? 'refresh stale / unconfirmed' : 'refresh succeeded'} · ${memory.last_success_at || 'not refreshed yet'}`);
  $('guards').replaceChildren();
  if (!memory.guards?.length) card($('guards'), 'No loaded guards', 'An applied incident creates a scoped guard. Disabled and deleted records take effect after a successful refresh.');
  for (const guard of memory.guards || []) {
    const node = el('div', 'guard-card');
    const b = el('button', 'small', 'Disable at memory source'); b.disabled = busy || guard.status !== 'active';
    b.onclick = () => job('disable', {incident_id: guard.incident_id}).catch(showError);
    node.append(el('code', '', guard.resource), el('p', '', `${guard.project} · ${guard.status} · ${guard.incident_id}`), b); $('guards').append(node);
  }
  renderFeatures();
}
async function refresh() {
  state = await api('/api/state');
  const previous = selected;
  if (!selected && state.runs.length) selected = state.runs[0].id;
  $('runs').replaceChildren();
  for (const item of state.runs) { const option = el('option', '', `${item.id} · ${label(item.phase)}`); option.value = item.id; $('runs').append(option); }
  if (!state.runs.length) { const option = el('option', '', 'No recorded runs'); option.value = ''; $('runs').append(option); }
  $('runs').value = selected;
  if (previous !== selected) $('selected-action').classList.add('hidden');
  if (selected) run = await api('/api/runs/' + selected);
  renderMemory(); renderRun(); buttonState();
}
function showResult(operation, result) {
  if (operation === 'sample' && result.id) { selected = result.id; liveRuns.push(result.id); sessionStorage.setItem('lgm-live', JSON.stringify(liveRuns)); }
  if (operation === 'guard' || operation === 'night_two') text('guard-result', pretty(result));
  if (operation === 'audit_export') {
    $('audit-link').replaceChildren();
    if (result.url) { const a = el('a', '', 'Download the audit CSV (link expires in 10 minutes) ↗'); a.href = result.url; a.rel = 'noreferrer'; $('audit-link').append(a); }
    else text('audit-link', `WorkOS export is ${result.state || 'not ready'}. Try again in a minute.`);
  }
  if (operation === 'disable') notice('Guard disabled at the authoritative source. Refresh to observe the new status.');
  if (operation === 'search') {
    $('search-results').replaceChildren();
    if (!result.results?.length) card($('search-results'), 'No current applicable incident', 'Disabled or missing records are excluded, including stale vector hits.');
    for (const item of result.results || []) {
      const node = card($('search-results'), item.id, item.summary + ' · Candidate only; verification is still required.');
      if (!operator) continue;
      const b = el('button', 'small', 'Verify this prior repair');
      b.disabled = !run || run.investigation?.status !== 'reproduced' || !['investigated', 'awaiting_approval'].includes(run.phase);
      b.onclick = () => job('reuse', {incident_id: item.id}).catch(showError); node.append(b);
    }
  }
  if (operation === 'ask' || operation === 'voice') {
    text('answer', (result.question ? `You asked: “${result.question}” — ` : '') + result.answer);
    text('citations', 'Receipts: ' + (result.citations || []).join(' · '));
    if (result.audio) { $('audio').src = `data:${result.audio_type};base64,${result.audio}`; $('audio').classList.remove('hidden'); }
  }
}
async function job(operation, data = {}) {
  if (busy) return;
  busy = true; buttonState(); $('notice').classList.add('busy');
  notice(`${label(operation)} is running. Receipts are being recorded…`);
  try {
    let work = await api('/api/jobs', {method: 'POST', body: JSON.stringify({operation, data: {...data, run_id: selected}})});
    while (['queued', 'running'].includes(work.status)) {
      await sleep(800);
      await refresh();
      work = await api('/api/jobs/' + work.id);
    }
    if (work.status !== 'complete') throw new Error(work.error || 'Operation did not complete');
    notice(`${label(operation)} completed. Inspect the evidence below.`);
    showResult(operation, work.result);
    await refresh();
  } finally { busy = false; $('notice').classList.remove('busy'); if (state) renderMemory(); buttonState(); }
}
async function publicCall(operation, data) {
  if (busy) return;
  busy = true; buttonState(); $('notice').classList.add('busy'); notice(`${label(operation)}…`);
  try { showResult(operation, await api('/api/public/' + operation, {method: 'POST', body: JSON.stringify(data)})); notice(`${label(operation)} answered. Nothing on the desk was changed.`); }
  finally { busy = false; $('notice').classList.remove('busy'); buttonState(); }
}
const act = (operation, data = {}) => (operator ? job(operation, data) : publicCall(operation, data)).catch(showError);

// Drill: the judge picks the mistake; the investigation only ever sees checkpoints.
const DRILL_STEPS = ['Your mistake is queued', 'LGM records the night, then hunts the guilty action from the saved states', 'Rewinds and the selective repair are checked'];
function renderDrill() {
  const d = pub?.drill;
  $('drill').classList.toggle('hidden', !d); $('drill-link').classList.toggle('hidden', !d?.enabled);
  if (!d) return;
  if (!$('drill-options').children.length) (d.options || []).forEach((option, i) => {
    const wrap = el('label', 'drill-option'), input = el('input'); input.type = 'radio'; input.name = 'drill-option'; input.value = option.id; input.checked = !i;
    wrap.append(input, el('span', '', option.label)); $('drill-options').append(wrap);
  });
  text('drill-left', !d.enabled ? 'The drill is switched off on this desk right now.' : d.busy ? 'Another drill is running. Try again in a minute; the recorded night stays below.' : d.left_this_hour > 0 ? `${d.left_this_hour} ${d.left_this_hour === 1 ? 'drill' : 'drills'} left this hour.` : 'This hour’s drills are used up. The recorded night stays below.');
  buttonState();
}
function drillProgress(status, started) {
  const at = {queued: 0, running: 1, complete: 3, failed: -1}[status] ?? 1;
  $('drill-steps').replaceChildren(...DRILL_STEPS.map((step, i) => el('li', at === 3 || i < at ? 'done' : i === at ? 'now' : status === 'failed' ? 'failed' : '', step)));
  text('drill-status', `${label(status)} · ${Math.round((Date.now() - started) / 1000)} s`);
}
function renderDrillResult(picked, result) {
  const box = $('drill-result'), r = result?.run || result; box.replaceChildren(); box.classList.remove('hidden');
  if (!r?.actions) { box.append(el('p', '', 'The drill finished. Its receipt:'), el('pre', '', pretty(result))); return; }
  const culprit = culpritOf(r), pair = el('div', 'drill-pair');
  const you = el('div', 'drill-card'); you.append(el('small', '', 'YOU PICKED'), el('strong', '', picked));
  const lgm = el('div', 'drill-card found'); lgm.append(el('small', '', 'LGM FOUND, FROM THE STATES ALONE'), el('strong', '', culprit ? `Action ${culprit.number}: ${describe(culprit)}` : 'No reproduced action. See the receipt.'));
  pair.append(you, lgm);
  const list = el('ul', 'versus'); versusList(list, r);
  const show = el('button', 'small', 'Show this drill in the scarf'); show.type = 'button';
  show.onclick = () => { run = r; renderRun(); document.querySelector('.timeline-panel').scrollIntoView({behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'}); };
  box.append(pair, list, show);
}
$('drill-form').onsubmit = async event => {
  event.preventDefault();
  const choice = document.querySelector('input[name="drill-option"]:checked');
  if (!choice || drillBusy) return;
  const picked = choice.nextElementSibling.textContent, started = Date.now();
  drillBusy = true; buttonState(); $('drill-progress').classList.remove('hidden'); $('drill-result').classList.add('hidden');
  try {
    let work = await api('/api/public/drill', {method: 'POST', body: JSON.stringify({option: choice.value})});
    const id = work.id;
    while (['queued', 'running'].includes(work.status)) {
      drillProgress(work.status, started);
      if (Date.now() - started > 360000) throw new Error('The drill is taking over six minutes. Its receipts are still saved; reload later.');
      await sleep(1500);
      work = await api('/api/public/drill/' + encodeURIComponent(id));
    }
    drillProgress(work.status, started);
    if (work.status !== 'complete') throw new Error(work.error || work.result?.error || 'The drill did not complete.');
    renderDrillResult(picked, work.result);
    notice('Drill complete. Your recorded night is unchanged.');
  } catch (error) { text('drill-status', error.message); showError(error); }
  finally {
    drillBusy = false;
    const fresh = await maybe('/api/public'); if (fresh?.drill && pub) pub.drill = fresh.drill;
    renderDrill();
  }
};

async function loadReceipts() {
  const data = await fetch('/live-receipts.json').then(r => r.ok ? r.json() : null).catch(() => null);
  const items = Array.isArray(data) ? data : data?.receipts || data?.items || [];
  if (!items.length) return;
  text('receipts-summary', data?.summary || '');
  const GATES = {platform: 'Platform', memory: 'Memory (Box)', pinecone: 'Similar incidents (Pinecone)', deepgram: 'Voice (Deepgram)'};
  const when = d => { const t = new Date(d); return isNaN(t) ? d : t.toLocaleString('en-IN', {timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'}) + ' IST'; };
  $('receipts-list').replaceChildren(...items.map(item => {
    const li = el('li'), meta = [item.date && when(item.date), item.receipt_id].filter(Boolean).join(' · ');
    li.append(el('strong', '', `${GATES[item.gate] || label(item.gate)}: ${item.result}`));
    if (meta) li.append(el('small', '', meta));
    if (item.what) li.append(el('p', '', item.what));
    const href = item.url || item.link;
    if (typeof href === 'string' && /^https:\/\//.test(href)) { const a = el('a', '', 'Receipt ↗'); a.href = href; a.target = '_blank'; a.rel = 'noreferrer'; li.append(a); }
    return li;
  }));
  $('receipts').classList.remove('hidden');
}
function renderBox() {
  const box = pub?.box, node = $('box-view');
  node.replaceChildren(); node.classList.toggle('hidden', !box && !pub?.briefing);
  if (box?.folder_url) { const a = el('a', '', 'Open the incident in Box ↗'); a.href = box.folder_url; a.target = '_blank'; a.rel = 'noreferrer'; node.append(a); }
  if (box?.guard?.version_number) node.append(el('p', 'micro', `Guard file is at Box version ${box.guard.version_number}${box.guard.versions?.at(-1)?.guard ? ': ' + box.guard.versions.at(-1).guard : ''}.`));
  if (box?.note) node.append(el('p', 'micro', box.note));
  if (pub?.briefing) { const audio = el('audio'); audio.controls = true; audio.preload = 'none'; audio.src = pub.briefing; node.append(el('p', 'micro', 'Morning briefing, spoken by Deepgram:'), audio); }
}
// Owner sign-in (WorkOS AuthKit): the owner approves from the public page; the shared token is not needed.
const verifiedProposal = r => [...(r?.proposals || [])].reverse().find(p => p.status === 'verified');
async function renderOwner() {
  const node = $('owner-approval'), r = pub?.featured; node.replaceChildren();
  const trail = pub?.workos;
  $('audit-trail').classList.toggle('hidden', !trail);
  if (trail) text('audit-trail', `WorkOS audit trail: ${trail.events} event${trail.events === 1 ? '' : 's'}${trail.last_event_at ? ' · last ' + new Date(trail.last_event_at).toLocaleString() : ''}`);
  if (!r) return node.classList.add('hidden');
  const decided = r.approved_by || r.declined_by;
  if (decided) {
    node.append(el('p', 'approved', `${r.approved_by ? 'Approved' : 'Declined'} by ${decided.name}${decided.via === 'workos' ? ' (signed in with WorkOS)' : ''}`));
    return node.classList.remove('hidden');
  }
  const candidate = verifiedProposal(r);
  if (r.phase !== 'awaiting_approval' || !candidate || !pub.sign_in) return node.classList.add('hidden');
  const me = await maybe('/auth/me');
  if (me?.signed_in) {
    const b = el('button', 'primary', `Approve this repair as ${me.name}`);
    b.onclick = () => ownerApprove(r.id, candidate.id).catch(showError);
    node.append(b, el('a', 'micro', ' Sign out'));
    node.lastChild.href = '/auth/logout';
  } else {
    const a = el('a', 'button primary', 'Sign in to approve this repair'); a.href = '/auth/login'; node.append(a);
  }
  node.classList.remove('hidden');
}
async function ownerApprove(runId, proposalId) {
  notice('Applying the verified repair you approved…');
  let work = await api('/api/jobs', {method: 'POST', headers: {Authorization: ''}, body: JSON.stringify({operation: 'apply', data: {run_id: runId, proposal_id: proposalId}})});
  while (['queued', 'running'].includes(work.status)) { await sleep(1000); work = await api('/api/jobs/' + work.id, {headers: {Authorization: ''}}); }
  if (work.status !== 'complete') throw new Error(work.error || 'The repair did not apply');
  pub = await api('/api/public'); run = pub.featured; renderRun(); renderOwner();
  notice('Repair applied. Your approval is in the WorkOS audit trail.');
}
function sweater(on) {
  document.body.classList.toggle('sweater', on); localStorage.setItem('lgm-sweater', on ? '1' : '');
  $('sweater').setAttribute('aria-pressed', String(on)); text('sweater', `Sweater mode: ${on ? 'on' : 'off'}`);
}
$('sweater').onclick = () => sweater(!document.body.classList.contains('sweater'));
sweater(localStorage.getItem('lgm-sweater') !== '');
function setOperator(on) { operator = on; document.body.classList.toggle('operator', on); $('unlock').classList.toggle('hidden', on); }
function showError(error) { if (error.status === 401 && operator) $('login').classList.remove('hidden'); notice(error.message, true); }
$('sample').onclick = () => job('sample').catch(showError);
$('investigate').onclick = () => job('investigate').catch(showError);
$('rewind').onclick = () => job('rewind', {target: (run?.proposals || []).some(p => isRewind(p) && rewindName(p) === REWINDS[0]) ? 'last_good' : 'start'}).catch(showError);
$('propose').onclick = () => job('propose').catch(showError);
$('apply').onclick = () => { const candidate = [...(run?.proposals || [])].reverse().find(p => p.status === 'verified'); if (candidate) job('apply', {proposal_id: candidate.id}).catch(showError); };
$('refresh').onclick = () => job('refresh').catch(showError);
$('night-two').onclick = () => job('night_two').catch(showError);
$('publish').onclick = () => job('publish').catch(showError);
$('audit-export').onclick = () => job('audit_export').catch(showError);
$('index').onclick = () => job('index', {incident_id: run.incident.id}).catch(showError);
$('runs').onchange = () => { selected = $('runs').value; $('selected-action').classList.add('hidden'); refresh().catch(showError); };
$('guard-form').onsubmit = e => { e.preventDefault(); act('guard', {command: $('command').value}); };
$('search-form').onsubmit = e => { e.preventDefault(); act('search', {query: $('query').value}); };
$('ask-form').onsubmit = e => { e.preventDefault(); act('ask', {question: $('question').value}); };
$('unlock').onclick = () => { $('login').classList.remove('hidden'); $('login').scrollIntoView(); $('token').focus(); };
$('login-form').onsubmit = e => { e.preventDefault(); token = $('token').value; sessionStorage.setItem('lgm-token', token); $('login').classList.add('hidden'); setOperator(!preview); refresh().catch(showError); };
$('download').onclick = () => { if (!run) return; const url = URL.createObjectURL(new Blob([pretty(run)], {type: 'application/json'})); const a = el('a'); a.href = url; a.download = run.id + '.json'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); };
$('record').onclick = async () => {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({audio: true});
    const recorder = new MediaRecorder(stream), chunks = [];
    text('voice-state', 'Recording a question for up to 15 seconds. Click Stop when finished.');
    const old = $('record').onclick; $('record').textContent = 'Stop recording'; $('record').onclick = () => recorder.stop();
    recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
    recorder.onstop = async () => {
      stream.getTracks().forEach(track => track.stop()); $('record').onclick = old; $('record').textContent = 'Ask out loud';
      try {
        const blob = new Blob(chunks, {type: recorder.mimeType});
        if (blob.size > 250000) throw new Error('Clip exceeds 250 KB; record a shorter question.');
        const bytes = new Uint8Array(await blob.arrayBuffer()); let binary = ''; for (const byte of bytes) binary += String.fromCharCode(byte);
        await act('voice', {audio: btoa(binary), content_type: recorder.mimeType.split(';')[0], speak: $('speak').checked});
      } catch (error) { showError(error); }
      renderFeatures();
    };
    recorder.start(); setTimeout(() => { if (recorder.state === 'recording') recorder.stop(); }, 15000);
  } catch (error) { showError(error); buttonState(); }
};
(async () => {
  const [session, desk] = await Promise.all([maybe('/api/session'), maybe('/api/public')]);
  pub = desk;
  if (session?.token) token = session.token;
  setOperator(Boolean(token) && !preview);
  renderFeatures(); renderDrill(); loadReceipts(); renderBox(); renderOwner().catch(() => {});
  if (operator) return refresh();
  if (pub?.featured) { run = pub.featured; renderRun(); return; }
  text('mode', pub ? 'NO NIGHT YET' : 'DESK ASLEEP');
  text('evidence-name', pub ? 'No night recorded yet' : 'The desk is not answering yet');
  text('evidence-note', pub ? 'The recorded night will appear here.' : 'A sleeping Sprite wakes on the next request. Reload in a few seconds.');
  text('evidence-kind', '—'); buttonState();
})().catch(showError);
