'use strict';
const $ = id => document.getElementById(id);
let token = sessionStorage.getItem('lgm-token') || '', selected = '', run = null, state = null, busy = false;
const pretty = value => JSON.stringify(value, null, 2);
const text = (id, value) => { $(id).textContent = value; };
const label = value => String(value || '').replaceAll('_', ' ');
function notice(message, error = false) { text('notice', message); $('notice').classList.toggle('error', error); }
async function api(path, options = {}) {
  const response = await fetch(path, {...options, headers: {'Content-Type': 'application/json', 'Authorization': `Bearer ${token}`, ...(options.headers || {})}});
  const data = await response.json();
  if (!response.ok) { if (response.status === 401) $('login').classList.remove('hidden'); throw new Error(data.error || `HTTP ${response.status}`); }
  return data;
}
function card(parent, title, body, rejected = false) {
  const node = document.createElement('div'); node.className = 'receipt-card' + (rejected ? ' rejected' : '');
  const heading = document.createElement('strong'); heading.textContent = title;
  const description = document.createElement('p'); description.textContent = body;
  node.append(heading, description); parent.append(node); return node;
}
function buttonState() {
  const phase = run?.phase, reproduced = run?.investigation?.status === 'reproduced';
  const room = (run?.proposals?.length || 0) < 3;
  $('sample').disabled = busy || state?.backend !== 'local-simulation';
  $('investigate').disabled = busy || !['regression', 'investigated', 'investigation_incomplete'].includes(phase);
  $('rewind').disabled = busy || !reproduced || !room || !['investigated', 'awaiting_approval'].includes(phase);
  $('propose').disabled = busy || !reproduced || !room || !['investigated', 'awaiting_approval'].includes(phase);
  $('apply').disabled = busy || phase !== 'awaiting_approval' || !run.proposals.some(p => p.status === 'verified');
  $('download').disabled = !run;
  $('night-two').disabled = busy || !run?.incident;
  $('publish').classList.toggle('hidden', run?.memory_status !== 'pending');
  $('index').classList.toggle('hidden', !state?.features?.pinecone || !run?.incident);
  $('record').disabled = busy || !run || !state?.features?.deepgram;
  document.querySelectorAll('form button').forEach(b => { b.disabled = busy; });
}
const EVIDENCE = {
  'scripted-local-fixture': ['Scripted local sample', 'A scripted fixture run on this computer. Not a real overnight incident and not a Sprite.'],
  'sprite-sample-awaiting-agent': ['Real Sprite run · experimental', 'Recorded on a Fly.io Sprite with the sample projects. Check the receipts before trusting it.'],
};
const liveRuns = JSON.parse(sessionStorage.getItem('lgm-live') || '[]');
function evidence(r) {
  const [name, note] = EVIDENCE[r.evidence_kind] || [label(r.evidence_kind), 'Unrecognized evidence kind. Inspect the raw receipts.'];
  return liveRuns.includes(r.id) ? [name + ' · live replay', note + ' You replayed it live in this browser just now.'] : [name, note];
}
function verdict(key, passed, words) {
  $('verdict-' + key).className = 'ornament ' + key + (passed === undefined ? '' : passed ? ' pass' : ' fail');
  text('icon-' + key, passed === undefined ? '?' : passed ? '✓' : '✗'); text('check-' + key, words);
}
function fix(key, proposal, checks, accepted, empty) {
  const list = $(`fix-${key}-checks`); list.replaceChildren();
  $('fix-' + key).className = 'fix' + (proposal ? accepted ? ' accepted' : ' rejected' : '');
  text(`fix-${key}-tag`, proposal ? (accepted ? 'Accepted' : 'Rejected') + (['rejected', 'verified'].includes(proposal.status) ? '' : ' · ' + label(proposal.status)) : 'Not tested yet');
  if (!checks) { const li = document.createElement('li'); li.textContent = empty; list.append(li); return; }
  for (const [k, name] of [['a', 'Project A upgrade'], ['b', 'Project B report']]) {
    const li = document.createElement('li'); li.className = checks[k]?.passed ? 'pass' : 'fail';
    li.textContent = `${checks[k]?.passed ? '✓' : '✗'} ${name} ${checks[k]?.passed ? 'works' : 'broken'}`; list.append(li);
  }
}
function stitch(number, title, subtitle, status, detail) {
  const node = document.createElement('button'); node.type = 'button'; node.className = 'stitch ' + status;
  const n = document.createElement('b'); n.textContent = number;
  const t = document.createElement('span'); t.textContent = title;
  const s = document.createElement('em'); s.textContent = subtitle;
  node.append(n, t, s); node.title = title + ' · ' + subtitle;
  node.onclick = () => { text('action-detail', pretty(detail) + (detail.action?.diffs?.length ? '\n\nFILE DIFFS\n' + detail.action.diffs.map(d => d.preview).join('\n') : '')); $('selected-action').classList.remove('hidden'); };
  $('timeline').append(node);
}
function renderRun() {
  if (!run) { buttonState(); return; }
  const applied = run.application?.status === 'applied';
  const checks = applied ? run.application.verification.checks : run.final_checks;
  const [evName, evNote] = evidence(run), local = run.evidence_kind.includes('local');
  text('evidence-name', evName); text('evidence-note', evNote);
  $('evidence-badge').classList.toggle('local', local);
  text('story-label', local ? 'THE SAMPLE NIGHT, IN PLAIN WORDS' : 'WHAT HAPPENED, IN PLAIN WORDS');
  const culpritId = run.investigation?.transitions?.find(t => t.status === 'reproduced')?.action_id;
  const culprit = run.actions.find(a => a.id === culpritId);
  const rewind = [...run.proposals].reverse().find(p => p.proposal.op === 'full_rewind_preview');
  const selective = [...run.proposals].reverse().find(p => p.proposal.op !== 'full_rewind_preview' && p.verification?.length);
  $('headline').replaceChildren();
  const lines = applied ? ['The upgrade stayed.', 'The report is back.'] : run.phase === 'healthy' ? ['Your task works.', 'Your report does too.'] : ['Your upgrade works.', 'Your report doesn’t.'];
  if (!checks?.a?.passed && !applied) lines.splice(0, 2, 'The night is recorded.', 'Let the checks speak.');
  lines.forEach((line, i) => { if (i) $('headline').append(document.createElement('br')); $('headline').append(document.createTextNode(line)); });
  text('intro', `${local ? 'In this scripted sample, a' : 'A'} coding agent recorded ${run.actions.length} actions. ` + (culprit ? `It did the Project A task, then action ${culprit.number} broke Project B: “${culprit.input.description || culprit.input.command || label(culprit.input.kind)}”.` : run.phase === 'healthy' ? 'No check broke.' : 'Investigate to find which action broke Project B.'));
  text('result', applied ? 'A full rewind would have thrown away the Project A upgrade, so it was rejected. Only the broken piece was restored, and both checks pass.' : rewind && rewind.status !== 'verified' ? 'A full rewind was rejected because it loses the Project A upgrade. Test the selective repair next.' : '');
  if (!checks) { verdict('a', undefined, 'Not checked yet'); verdict('b', undefined, 'Not checked yet'); }
  else {
    verdict('a', checks.a.passed, checks.a.passed ? 'Project A upgrade still works' : 'Project A upgrade is broken');
    verdict('b', checks.b.passed, checks.b.passed ? (applied ? 'Project B works again' : 'Project B works') : 'Project B is broken');
  }
  fix('rewind', rewind, rewind?.checks, rewind?.status === 'verified', 'Use step 2 below to test it.');
  fix('selective', selective, selective?.verification.at(-1).checks, ['verified', 'applied'].includes(selective?.status), 'Use step 3 below to test it.');
  text('preserved', applied ? 'Protected source intact · only the declared repair resource changed · checks repeated.' : 'Acceptance and protection are independent controller-owned contracts.');
  text('phase', label(run.phase)); text('count-actions', run.actions.length); text('count-states', run.states.length);
  text('count-tests', run.investigation?.tests_used ?? 'Not run'); text('evidence-kind', evidence(run)[0]);
  $('timeline').replaceChildren();
  const observed = new Map((run.investigation?.observed || []).map(o => [o.checkpoint, o]));
  const baseline = run.states[0];
  if (baseline) stitch('0', 'Baseline', 'Protected project passes', 'good', observed.get(baseline.checkpoint) || baseline);
  for (const action of run.actions) {
    const observation = observed.get(action.checkpoint);
    const kind = action.input.kind;
    let status = action.status !== 'complete' ? 'failed' : kind === 'read_file' ? 'read' : observation ? (observation.check.passed ? 'good' : 'failed') : 'untested';
    const broke = action.id === culpritId, mended = applied && status === 'failed';
    if (broke) status += ' culprit'; if (mended) status += ' mended';
    const subtitle = observation ? (observation.check.passed ? 'B passes here' : broke ? 'This action broke B' : 'B fails here') : kind === 'read_file' ? 'Read · no checkpoint' : label(action.status);
    stitch(action.number, action.input.description || action.input.command || `${label(kind)} ${action.input.path || ''}`, subtitle + (mended ? ' · mended, work kept' : ''), status, {action, observation});
  }
  if (applied) stitch('✳', 'Selective repair', 'A passes · B passes', 'repair', run.application);
  text('timeline-note', applied ? 'The mend restores the helper. The upgrade and later notes remain in the final state.' : 'Each state is tested in a fresh lab. A local lab is a filesystem simulation, without host-enforced egress isolation.');
  const investigation = run.investigation;
  text('finding', investigation ? `${label(investigation.status)} · ${investigation.tests_used} check runs within a ${investigation.max_tests}-test budget. ${investigation.reason || 'Boundary checks repeat before action replay.'}` : 'Investigate every saved state, then repeat and replay the passing-to-failing transitions.');
  $('transitions').replaceChildren();
  for (const transition of investigation?.transitions || []) card($('transitions'), `${label(transition.status)} · ${transition.action_id}`, `Before ${transition.before} → after ${transition.after}. This is evidence of a checked transition, not a claim of unique root cause.`, transition.status !== 'reproduced');
  $('proposals').replaceChildren();
  for (const proposal of run.proposals) card($('proposals'), `${label(proposal.status)} · ${label(proposal.proposal.op)}`, proposal.reason || proposal.proposal.explanation || 'Inspect the raw verification receipts for both projects.', !['verified', 'applied'].includes(proposal.status));
  text('raw', pretty(run));
  buttonState();
}
function renderMemory() {
  const memory = state.memory;
  text('mode', state.backend === 'local-simulation' ? 'LOCAL SIMULATION' : 'EXPERIMENTAL SPRITES');
  text('memory-state', `${label(memory.source || state.backend)} · ${memory.stale ? 'refresh stale / unconfirmed' : 'refresh succeeded'} · ${memory.last_success_at || 'not refreshed yet'}`);
  $('guards').replaceChildren();
  if (!memory.guards?.length) card($('guards'), 'No loaded guards', 'An applied incident creates a scoped guard. Disabled and deleted records take effect after a successful refresh.');
  for (const guard of memory.guards || []) {
    const node = document.createElement('div'); node.className = 'guard-card';
    const code = document.createElement('code'); code.textContent = guard.resource;
    const p = document.createElement('p'); p.textContent = `${guard.project} · ${guard.status} · ${guard.incident_id}`;
    const b = document.createElement('button'); b.className = 'small'; b.textContent = 'Disable at memory source'; b.disabled = busy || guard.status !== 'active';
    b.onclick = () => job('disable', {incident_id: guard.incident_id}).catch(showError);
    node.append(code, p, b); $('guards').append(node);
  }
  text('search-provider', state.features.pinecone ? 'Pinecone candidates are checked against current authoritative memory. Similarity never approves a repair.' : 'Keyword search · local authoritative incident files. Connect Pinecone later to compare semantic retrieval.');
  text('voice-state', state.features.deepgram ? 'Deepgram connected · prerecorded HTTP only · voice cannot approve repairs.' : 'Deepgram is not connected. Typed evidence questions work now.');
}
async function refresh() {
  state = await api('/api/state');
  const previous = selected;
  if (!selected && state.runs.length) selected = state.runs[0].id;
  $('runs').replaceChildren();
  for (const item of state.runs) { const option = document.createElement('option'); option.value = item.id; option.textContent = `${item.id} · ${label(item.phase)}`; $('runs').append(option); }
  if (!state.runs.length) { const option = document.createElement('option'); option.textContent = 'No recorded runs'; option.value = ''; $('runs').append(option); }
  $('runs').value = selected;
  if (previous !== selected) $('selected-action').classList.add('hidden');
  if (selected) run = await api('/api/runs/' + selected);
  renderMemory(); renderRun(); buttonState();
}
function showResult(operation, result) {
  if (operation === 'sample' && result.id) { selected = result.id; liveRuns.push(result.id); sessionStorage.setItem('lgm-live', JSON.stringify(liveRuns)); }
  if (operation === 'guard') text('guard-result', pretty(result));
  if (operation === 'night_two') text('guard-result', pretty(result));
  if (operation === 'disable') notice('Guard disabled at the authoritative source. Refresh to observe the new status.');
  if (operation === 'search') {
    $('search-results').replaceChildren();
    if (!result.results.length) card($('search-results'), 'No current applicable incident', 'Disabled or missing records are excluded, including stale vector hits.');
    for (const item of result.results) {
      const node = card($('search-results'), item.id, item.summary + ' · Candidate only; verification is still required.');
      const b = document.createElement('button'); b.className = 'small'; b.textContent = 'Verify this prior repair';
      b.disabled = !run || run.investigation?.status !== 'reproduced' || !['investigated','awaiting_approval'].includes(run.phase);
      b.onclick = () => job('reuse', {incident_id: item.id}).catch(showError); node.append(b);
    }
  }
  if (operation === 'ask' || operation === 'voice') {
    text('answer', result.answer); text('citations', 'Receipts: ' + result.citations.join(' · '));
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
      await new Promise(resolve => setTimeout(resolve, 800));
      await refresh();
      work = await api('/api/jobs/' + work.id);
    }
    if (work.status !== 'complete') throw new Error(work.error || 'Operation did not complete');
    notice(`${label(operation)} completed. Inspect the evidence below.`);
    showResult(operation, work.result);
    await refresh();
  } finally { busy = false; $('notice').classList.remove('busy'); renderMemory(); buttonState(); }
}
function sweater(on) {
  document.body.classList.toggle('sweater', on); localStorage.setItem('lgm-sweater', on ? '1' : '');
  $('sweater').setAttribute('aria-pressed', String(on)); text('sweater', `Sweater mode: ${on ? 'on' : 'off'}`);
}
$('sweater').onclick = () => sweater(!document.body.classList.contains('sweater'));
sweater(localStorage.getItem('lgm-sweater') === '1');
function showError(error) { notice(error.message, true); }
$('sample').onclick = () => job('sample').catch(showError);
$('investigate').onclick = () => job('investigate').catch(showError);
$('rewind').onclick = () => job('rewind').catch(showError);
$('propose').onclick = () => job('propose').catch(showError);
$('apply').onclick = () => { const candidate = [...(run?.proposals || [])].reverse().find(p => p.status === 'verified'); if (candidate) job('apply', {proposal_id: candidate.id}).catch(showError); };
$('refresh').onclick = () => job('refresh').catch(showError);
$('night-two').onclick = () => job('night_two').catch(showError);
$('publish').onclick = () => job('publish').catch(showError);
$('index').onclick = () => job('index', {incident_id: run.incident.id}).catch(showError);
$('runs').onchange = () => { selected = $('runs').value; $('selected-action').classList.add('hidden'); refresh().catch(showError); };
$('guard-form').onsubmit = e => { e.preventDefault(); job('guard', {command: $('command').value}).catch(showError); };
$('search-form').onsubmit = e => { e.preventDefault(); job('search', {query: $('query').value}).catch(showError); };
$('ask-form').onsubmit = e => { e.preventDefault(); job('ask', {question: $('question').value}).catch(showError); };
$('login-form').onsubmit = e => { e.preventDefault(); token = $('token').value; sessionStorage.setItem('lgm-token', token); $('login').classList.add('hidden'); refresh().catch(showError); };
$('download').onclick = () => { if (!run) return; const url = URL.createObjectURL(new Blob([pretty(run)], {type:'application/json'})); const a = document.createElement('a'); a.href = url; a.download = run.id + '.json'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); };
$('record').onclick = async () => {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({audio: true});
    const recorder = new MediaRecorder(stream), chunks = [];
    $('record').disabled = true; text('voice-state', 'Recording a question for up to 15 seconds. Click Stop when finished.');
    const old = $('record').onclick; $('record').disabled = false; $('record').textContent = 'Stop recording'; $('record').onclick = () => recorder.stop();
    recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
    recorder.onstop = async () => {
      stream.getTracks().forEach(track => track.stop()); $('record').onclick = old; $('record').textContent = 'Record a short question';
      try {
        const blob = new Blob(chunks, {type: recorder.mimeType});
        if (blob.size > 500000) throw new Error('Clip exceeds 500 KB; record a shorter question.');
        const bytes = new Uint8Array(await blob.arrayBuffer()); let binary = ''; for (const byte of bytes) binary += String.fromCharCode(byte);
        await job('voice', {audio: btoa(binary), content_type: recorder.mimeType.split(';')[0], speak: $('speak').checked});
      } catch (error) { showError(error); }
    };
    recorder.start(); setTimeout(() => { if (recorder.state === 'recording') recorder.stop(); }, 15000);
  } catch (error) { showError(error); buttonState(); }
};
(async () => { const session = await (await fetch('/api/session')).json(); if (session.token) token = session.token; if (session.token_required && !token) { $('login').classList.remove('hidden'); return; } await refresh(); })().catch(showError);
