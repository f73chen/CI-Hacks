/* GlycoGuard: the doctor view. No build step; open index.html.
   Served by server.py, the state lives on the server (GET and POST /api/state), so a nurse or bedside
   screen can read the signed plan from GET /api/plans and post events to POST /api/event
   (docs/nurse-handoff.md). Those two views are in the Next.js app (app/). Opened as a file, or on a
   host without those endpoints, the page falls back to this browser's localStorage. */
(function () {
  'use strict';
  const KEY = 'glycoguard-mockup-v1';
  const GUPTA = 'gupta';
  const fresh = () => ({ step: 'note', loading: false, showNote: false, extract: null, risk: null, meds: null,
    answers: {}, picked: {}, doses: {}, extraChecks: true, protocolOn: true,
    noteText: null, pdfNote: null, signedAt: null, draft: false, events: [], review: null, clock: '19:40', night: false, nurses: 2 });

  let S = fresh();
  try { const saved = JSON.parse(localStorage.getItem(KEY)); if (saved && saved.step) S = Object.assign(fresh(), saved, { loading: false }); } catch (e) {}
  const chan = 'BroadcastChannel' in window ? new BroadcastChannel(KEY) : null;
  if (chan) chan.onmessage = (e) => { S = e.data; render(); };

  /* Shared store. `version` is the server's count of changes. Changes go up one at a time, in order;
     while any is on its way the once-a-second check is skipped, so an older copy cannot undo a click. */
  const LOCAL = ['loading', 'showNote', 'pdfNote'];               // what one screen is doing; never shared
  let shared = false, version = 0, waiting = 0, line = Promise.resolve();
  const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} };
  const call = (method, path, body) => fetch(path.replace(/^\//, ''), {   /* relative, so the page also works under /plan/ in the main app */ method, cache: 'no-store', headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined })
    .then((r) => { if (!r.ok) throw new Error(path + ' answered ' + r.status); return r.json(); });
  function adopt(res) {
    const mine = {}; LOCAL.forEach((k) => { mine[k] = S[k]; });
    version = res.version; S = Object.assign(fresh(), res.state, mine); keep(); render();
  }
  function send(path, body) {
    waiting++;
    line = line.then(() => call('POST', path, body)).then((res) => { waiting--; if (!waiting) adopt(res); }, () => { waiting--; });
  }
  const sharable = (patch) => { const out = {}; Object.keys(patch).forEach((k) => { if (!LOCAL.includes(k)) out[k] = patch[k]; }); return out; };

  function set(patch) {
    Object.assign(S, patch);
    keep();
    const up = sharable(patch);
    if (shared) { if (Object.keys(up).length) send('/api/state', { patch: up }); } else if (chan) chan.postMessage(S);
    render();
  }
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  const SYMPTOMS = [['shaky', 'Shaky'], ['sweaty', 'Sweaty'], ['heart_pounding', 'Heart pounding'], ['very_hungry', 'Very hungry'], ['confused', 'Confused'], ['hard_to_wake', 'Hard to wake']];
  const label = (id) => (SYMPTOMS.find((s) => s[0] === id) || [id, id])[1];

  /* ---------- actions ---------- */
  const A = {
    async readPdf(file) {
      set({ loading: true, pdfNote: 'Reading ' + file.name + '…' });
      try {
        const res = await Api.readPdf(file);
        set({ loading: false, noteText: res.text, pdfNote: `${file.name}: parse finished.${res.cut ? ' Later pages were left out.' : ''}` });
      } catch (e) {
        set({ loading: false, pdfNote: 'Could not read ' + file.name + '. Paste the note instead.' });
        console.error(e);
      }
    },
    async readNote() {
      const text = (document.getElementById('note') || {}).value || Fixtures.noteText;
      S.noteText = text;
      set({ loading: true });
      let extract;
      try { extract = await Api.extractNote(text); }                                 // STEP 1
      catch (e) { set({ loading: false, pdfNote: 'The note could not be read. Check the API key in the terminal running server.py.' }); throw e; }
      const risk = await Api.predictRisk(extract.inputs);                            // STEP 2
      const meds = await Api.decideMeds(extract.home_meds, extract.facts, {});       // STEP 3
      for (const m of meds) m.passages = await Api.explain(m, extract.facts);        // STEP 4
      set({ loading: false, step: 'plan', noteText: text, extract, risk, meds, answers: {}, picked: {}, doses: {} });
    },
    toggleNote() { set({ showNote: !S.showNote }); },
    async answer(v) {
      const answers = Object.assign({}, S.answers, { [Logic.CONFIRM_ID]: v });
      const meds = await Api.decideMeds(S.extract.home_meds, S.extract.facts, answers);
      for (const m of meds) m.passages = await Api.explain(m, S.extract.facts);
      set({ answers, meds, picked: {}, draft: !!S.signedAt });
    },
    pick(arg) { const [key, action] = arg.split(':'); set({ picked: Object.assign({}, S.picked, { [key]: action }), draft: !!S.signedAt }); },
    toggleExtra() { set({ extraChecks: !S.extraChecks, draft: !!S.signedAt }); },
    toggleProtocol() { set({ protocolOn: !S.protocolOn, draft: !!S.signedAt }); },
    sign() {
      if (!Logic.signCheck(S.meds, S.picked, S.doses).ready) return;
      set(S.signedAt ? { draft: false, review: S.review === 'no' ? 'resigned' : S.review } : { signedAt: '19:42', clock: '19:45', draft: false });
    },
    review(v) { set({ review: v, draft: v === 'no' }); },
    reset() { set(fresh()); }
  };

  /* ---------- doctor ---------- */
  const pct = (p, ph) => (p == null ? ph : (p * 100).toFixed(1) + '%');
  function doctor() {
    if (S.step === 'note') return `
      <h1>New admission</h1>
      <p class="sub">Choose a PDF or paste the admission note.</p>
      <div class="card"><label class="lab" for="note">Admission note</label>
        <div class="row"><label class="btn filebtn" for="pdf">Choose a PDF note</label><input id="pdf" type="file" class="hide" ${S.loading ? 'disabled' : ''}>
          <span class="muted">${esc(S.pdfNote || 'or paste the note below')}</span></div>
        <textarea id="note" rows="16">${esc(S.noteText != null ? S.noteText : Fixtures.noteText)}</textarea>
        <div class="row"><button class="btn primary big" data-act="readNote" ${S.loading ? 'disabled' : ''}>${S.loading ? 'Reading the note…' : 'Read note and build plan'}</button>
        <span class="muted">Reads the note, scores her risk, applies the rules and finds the guideline passages.</span></div></div>`;

    const x = S.extract, r = S.risk;
    const check = Logic.signCheck(S.meds, S.picked, S.doses);
    const canEdit = !S.signedAt || S.draft;
    const typeText = { symptom: (e) => `Tapped "${label(e.detail).toLowerCase()}" on the bedside card`, call: () => 'Pressed Call my nurse', cancel_call: () => 'Cancelled the call',
      ack: () => 'Nurse on the way', reading: (e) => `Reading ${esc(e.detail)}${parseFloat(e.detail) <= 3.9 ? '. Treated under the low-sugar protocol' : ''}`,
      nurse_flag: () => 'Nurse added an extra check', remove_flag: () => 'Nurse removed the added check' };
    const mine = S.events.filter((e) => e.patient === GUPTA && typeText[e.type]);   // 'seen' and any newer type stay off this list
    const lowReading = mine.filter((e) => e.type === 'reading' && parseFloat(e.detail) <= 3.9).slice(-1)[0];

    const medRow = (m) => {
      const choice = S.picked[m.key] || m.action;
      const opt = (name, text) => (m.options[name] ? `<button class="seg ${name} ${choice === name ? 'on' : ''}" aria-pressed="${choice === name}" data-act="pick" data-arg="${m.key}:${name}">${esc(text)}</button>` : '');
      const chip = (p) => `<span class="src">${esc(p.source)}</span>`;
      const open = (p) => (p.url ? `<a class="srclink" href="${esc(p.url)}" target="_blank" rel="noopener">Open in the guideline${p.section ? `: ${esc(p.section)}` : ''} <span aria-hidden="true">↗</span></a>` : (p.section ? `<span class="muted" style="display:block">Section: ${esc(p.section)}</span>` : ''));
      const names = [['hold', 'Hold'], ['reduce', 'Change dose'], ['continue', 'Continue']].filter(([name]) => m.options[name]);
      const mark = (name) => `<span>${m.action === name ? (m.by === 'ai' ? '▲ AI suggests' : '▲ Suggested') : ''}</span>`;
      return `<div class="card med">
        <div class="med-l"><div class="med-name"><b>${esc(m.drug)}</b><span class="muted">${esc(m.home_dose)}</span></div>
          ${m.status === 'suggested' && m.action
            ? `<div class="sugg ${m.action}"><svg class="arrow ${m.action}" viewBox="0 0 24 24" aria-hidden="true"><path d="${{ reduce: 'M12 4v15M5 13l7 7 7-7', increase: 'M12 20V5M5 11l7-7 7 7', continue: 'M4 13l5 5L20 6', hold: 'M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18M6 18L18 6' }[m.action]}"/></svg><b>${{ hold: 'Hold', reduce: 'Decrease dose', increase: 'Increase dose', continue: 'Continue' }[m.action]}${m.action === 'reduce' ? (m.dose_limit ? ' to' : '*') : ''}</b>${m.action === 'reduce' ? ' ' + (m.dose_limit ? `<span class="amt">${esc(m.dose_limit)}</span>` : '') : ''}</div>${m.caution ? `<div class="status warn">${esc(m.caution)}</div>` : ''}`
            : `<div class="status warn">${esc(m.status_text)}${m.caution ? ` ${esc(m.caution)}` : ''}</div>`}
          ${m.why ? `<div class="aiwhy">${esc(m.why)}</div>` : ''}
          <details class="why"><summary>Why</summary>
            ${(m.evidence || []).length ? `<div class="lab">From her note</div><ul>${m.evidence.map((e) => `<li>${esc(e)}</li>`).join('')}</ul>` : ''}
            ${m.passages.length ? `<div class="lab">From the guidelines</div>${m.passages.map((p) => `<div class="passage">${chip(p)}<span>${String(p.text).startsWith('No amount is given for insulin') ? '* ' : ''}${esc(p.text)}${open(p)}</span></div>`).join('')}` : ''}
          </details></div>
        <div class="med-r"><div class="slide" role="group" aria-label="What to do with ${esc(m.drug)}">${names.map(([name, text]) => opt(name, text)).join('')}</div>
          <div class="slidecap" aria-hidden="true">${names.map(([name]) => mark(name)).join('')}</div>
          ${choice === 'reduce' ? `<div class="row"><label class="lab" for="dose-${esc(m.key)}">New dose</label><input id="dose-${esc(m.key)}" class="num" inputmode="decimal" value="${esc(S.doses[m.key] != null ? S.doses[m.key] : (m.dose_default || ''))}" data-input="dose" data-key="${esc(m.key)}"><span>${esc(m.dose_unit || '')}</span>${m.dose_default ? `<span class="dosehint">Suggested: ${esc(m.dose_limit || m.dose_default + ' ' + m.dose_unit)}</span>` : ''}</div>` : (choice === 'hold' || choice === 'continue' ? `<div class="row outcome"><span class="lab">${choice === 'hold' ? 'Stopped' : 'Continued at'}</span><b>${choice === 'hold' ? 'for now' : esc(m.home_dose || 'the home dose')}</b></div>` : '')}</div></div>`;
    };


    return `
      <div class="head"><div>
        <h1>${esc(x.patient.name)}</h1>${x.patient.age ? `<p class="subhead">${esc(x.patient.age)} years</p>` : ''}</div>
        <div class="row">
          <button class="btn" data-act="toggleNote">${S.showNote ? 'Hide the note' : 'View the note'}</button></div></div>
      ${S.showNote ? `<div class="card note">${esc(S.noteText != null ? S.noteText : Fixtures.noteText)}</div>` : ''}
      <div class="card"><div class="riskgrid">
          <div><div class="cap">Risk of a low in the next 72 hours</div><span class="huge">${pct(r.probability, '[X.X]%')}</span></div>
          <div><div class="cap">Why</div><ul class="reasons">${r.reasons.map((z) => `<li>${esc(z.label || '[REASON FROM THE MODEL]')}</li>`).join('')}</ul></div>
          <div><div class="cap">Admitted with</div><ul class="reasons strong">${String(x.patient.summary || '').split(/\.\s*/).filter(Boolean).map((z) => `<li>${esc(z)}</li>`).join('')}</ul></div></div>
        ${r.tier === 'high' ? `<div class="prio"><b>Advice:</b> ${r.times_ward_average ? `${Number(r.times_ward_average).toFixed(1)} times the average risk of admitted patients. ` : ''}Check her glucose early.</div>` : ''}</div>
      <h2>Her diabetes medicines</h2>
      ${S.meds.some((m) => m.by === 'ai') ? '<p class="ainote">Suggested by AI from the cited guideline passages. Check each source before you sign.</p>' : ''}
      <div class="medlist">${S.meds.map(medRow).join('')}</div>
      <div class="cols wide">
        <div class="card"><details class="why"><summary>Overnight checks and low-sugar protocol</summary>
          <label class="tick"><input type="checkbox" ${S.extraChecks ? 'checked' : ''} data-act="toggleExtra"><span><b>Extra overnight checks.</b> Routine checks stay: before meals and at bedtime (Ch 16, Rec 2).</span></label>
          <label class="tick"><input type="checkbox" ${S.protocolOn ? 'checked' : ''} data-act="toggleProtocol"><span><b>Low-sugar protocol on.</b> 15 g of sugar, recheck in 15 minutes, repeat if still low (Ch 14, Recs 8 to 12).</span></label>
          <div>Targets: 5.0 to 8.0 before meals, under 10.0 at any time (Ch 16, Rec 5). A reading of 3.9 or lower comes back to you (Ch 16).</div></details></div>
        <div class="card center">${canEdit ? `
          <div class="${check.ready ? '' : 'warn'}">${S.draft ? 'Draft. The signed plan stays in force until you sign again. ' : ''}${esc(check.hint)}</div>
          <button class="btn primary big" data-act="sign" ${check.ready ? '' : 'disabled'}>${S.signedAt ? 'Sign the changes' : 'Sign plan'}</button>
          <div class="muted">Signing sends the checks to the nurse list and the symptom card to her bedside.</div>` : `
          <div class="q">Signed at ${esc(S.signedAt)}</div>
          <div>Sent to the nurse list and her bedside card. Changing any choice above starts a new draft that needs your signature.</div>`}</div>
      </div>
      ${S.signedAt && mine.length ? `<div class="card overnight"><div class="half"><div class="cap warn">Since you signed</div>
          <div class="timeline">${mine.map((e) => `<b>${esc(e.at)}</b><span>${typeText[e.type](e)}</span>`).join('')}</div></div>
        ${lowReading ? `<div class="half"><div class="q">Needs your review</div>
          <div>A reading of 3.9 or lower calls for a review of her plan, unless the low is easily explained, for example by a missed meal (Ch 16). Was it easily explained?</div>
          <div class="segs"><button class="seg tall ${S.review === 'yes' ? 'on' : ''}" data-act="review" data-arg="yes">Yes, no change</button>
            <button class="seg tall ${S.review === 'no' || S.review === 'resigned' ? 'on' : ''}" data-act="review" data-arg="no">No, reopen her medicines</button></div>
          <div class="muted">${S.review === 'yes' ? 'Recorded. The plan stays as signed.' : S.review === 'resigned' ? 'Changes signed.' : S.review === 'no' ? 'Her medicines are open above. Nothing changes until you sign again.' : 'Nothing changes until you answer.'}</div></div>` : ''}</div>` : ''}`;
  }

  /* ---------- shell ---------- */
  const EMBED = new URLSearchParams(location.search).has('embed');   // shown inside the Next.js app's /doctor page, which has its own header
  if (EMBED) document.body.classList.add('embed');
  let mainApp = '';                                                  // where the nurse and patient views run (GET /api/config)
  const VIEWS = [['doctor', 'Doctor'], ['nurse', 'Nurse'], ['patient', 'Patient']];   // the tab is this screen's own choice (the address's #part), never shared
  /* The doctor view only. The nurse and patient views are in the Next.js app (app/). A nurse or bedside
     screen reads the signed plan from GET /api/plans (docs/nurse-handoff.md). */
  function render() {
    const active = document.activeElement, id = active && active.id, pos = active && active.selectionStart;
    document.getElementById('simclock').textContent = S.clock;
    const root = document.getElementById('app');
    const dkey = (d) => ((d.closest('.card') || d).querySelector('b') || {}).textContent + '|' + d.querySelector('summary').textContent;
    const opened = [...root.querySelectorAll('details[open]')].map(dkey);   // a redraw must not close what the doctor opened
    const view = VIEWS.some((v) => v[0] === location.hash.slice(1)) ? location.hash.slice(1) : 'doctor';
    document.getElementById('tabs').innerHTML = VIEWS.map(([id, name]) => `<a href="#${id}" class="${id === view ? 'on' : ''}" ${id === view ? 'aria-current="page"' : ''}>${name}</a>`).join('');
    root.className = 'one ' + view;
    root.innerHTML = view === 'doctor' ? `<section class="view v-doctor">${doctor()}</section>`
      : `<section class="view"><h1>${view === 'nurse' ? 'Nurse' : 'Patient'} view</h1><p class="soon">This mock-up has the doctor view only. The nurse and patient views are in the main app.</p>${mainApp ? `<p><a class="srclink" href="${esc(mainApp)}/${view}">Open the ${view} view in the main app <span aria-hidden="true">↗</span></a></p><p class="muted">The main app must be running at ${esc(mainApp)}. It does not yet read the plan signed here.</p>` : ''}</section>`;
    root.querySelectorAll('details').forEach((d) => { if (opened.includes(dkey(d))) d.open = true; });
    if (id) { const el = document.getElementById(id); if (el) { el.focus(); try { el.setSelectionRange(pos, pos); } catch (e) {} } }
  }
  window.addEventListener('hashchange', () => render());
  document.addEventListener('click', (e) => {
    const t = e.target.closest('[data-act]');
    if (t && A[t.dataset.act] && !t.disabled) A[t.dataset.act](t.dataset.arg);
  });
  document.addEventListener('change', (e) => {
    if (e.target.id === 'pdf' && e.target.files[0]) A.readPdf(e.target.files[0]);
  });
  document.addEventListener('input', (e) => {
    const k = e.target.dataset.input;
    if (k === 'dose') set({ doses: Object.assign({}, S.doses, { [e.target.dataset.key]: e.target.value }), draft: !!S.signedAt });
  });
  render();

  if (location.protocol.indexOf('http') === 0) call('GET', '/api/config').then((res) => { mainApp = res.main_app || ''; render(); }).catch(() => {});
  if (location.protocol.indexOf('http') === 0) call('GET', '/api/state').then((res) => {
    shared = true;
    if (res.version) adopt(res); else send('/api/state', { patch: sharable(S) });      // the first screen in sets the start
    setInterval(() => { if (!waiting) call('GET', '/api/state').then((now) => { if (!waiting && now.version !== version) adopt(now); }).catch(() => {}); }, 1000);
  }).catch(() => {});                                                                   // no shared store here: stay in this browser
})();
