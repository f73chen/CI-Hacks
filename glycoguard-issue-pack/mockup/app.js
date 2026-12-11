/* GlycoGuard mock-up: one shared store, three views. No build step; open index.html.
   Views read the same state, so signing on the doctor view changes the nurse list and the bedside card.
   Served by server.py, the state lives on the server (GET and POST /api/state, POST /api/event), so
   screens on different devices stay in step. Opened as a file, or on a host without those endpoints,
   it falls back to this browser: localStorage, and BroadcastChannel between windows. */
(function () {
  'use strict';
  const KEY = 'glycoguard-mockup-v1';
  const GUPTA = 'gupta';
  const fresh = () => ({ step: 'note', loading: false, showNote: false, extract: null, risk: null, meds: null,
    answers: {}, picked: {}, doses: {}, extraChecks: true, protocolOn: true,
    signedAt: null, draft: false, events: [], review: null, clock: '19:40', night: false, nurses: 2 });

  let S = fresh();
  try { const saved = JSON.parse(localStorage.getItem(KEY)); if (saved && saved.step) S = Object.assign(fresh(), saved, { loading: false }); } catch (e) {}
  let readingDraft = '';
  let cardLang = 'en';                                 // the language this screen's bedside card is in
  const cardText = () => CardText.TEXT[cardLang] || CardText.TEXT.en;
  let cardFor = null;                                  // which patient's bedside card this screen shows
  const chan = 'BroadcastChannel' in window ? new BroadcastChannel(KEY) : null;
  if (chan) chan.onmessage = (e) => { S = e.data; render(); };

  /* Shared store. `version` is the server's count of changes. Changes go up one at a time, in order;
     while any is on its way the once-a-second check is skipped, so an older copy cannot undo a click. */
  const LOCAL = ['loading', 'showNote'];               // what one screen is doing; never shared
  let shared = false, version = 0, waiting = 0, line = Promise.resolve();
  const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} };
  const call = (method, path, body) => fetch(path, { method, cache: 'no-store', headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined })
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
  const pad = (n) => String(n).padStart(2, '0');
  const plus = (t, mins) => { let [h, m] = t.split(':').map(Number); m += mins; h = (h + Math.floor(m / 60)) % 24; return pad(h) + ':' + pad(m % 60); };

  /* Demo clock: evening until the first bedside event, then it jumps to 03:10 and moves a little with each event. */
  function stamp(type) {
    const bedside = type === 'symptom' || type === 'call';
    if (!S.night && bedside) { S.night = true; S.clock = '03:10'; }
    else S.clock = plus(S.clock, type === 'seen' ? 0 : ({ call: 2, ack: 1, reading: 5 }[type] || 1));
    return S.clock;
  }
  function addEvent(patient, type, detail) {
    if (shared) return send('/api/event', { patient, type, detail: detail == null ? null : detail });   // the server stamps the time
    const at = stamp(type);
    set({ events: S.events.concat([{ patient, type, detail: detail == null ? null : detail, at }]) });
  }

  /* Her tier comes from the probability and the cut-off; sample data with no probability keeps its own tier. */
  function tier() { const r = S.risk || {}; return r.probability != null ? Logic.tierFor(r.probability) : (r.tier || 'high'); }
  function extraChecks() { return Logic.extraChecksFor(tier(), S.extraChecks); }

  function patients() {
    const list = Fixtures.ward.slice();
    if (S.extract) list.push({ id: GUPTA, bed: S.extract.patient.bed, name: S.extract.patient.name, tier: tier(),
      rank: Fixtures.guptaOnWard.rank, why: Fixtures.guptaOnWard.why, signed: !!S.signedAt, extra_checks: extraChecks(),
      classes: (S.extract.home_meds || []).map((m) => m.cls) });
    return list;
  }
  const queue = () => Logic.rankQueue(patients(), S.events, { nurses: S.nurses, now: S.clock });
  const SYMPTOMS = [['shaky', 'Shaky'], ['sweaty', 'Sweaty'], ['heart_pounding', 'Heart pounding'], ['very_hungry', 'Very hungry'], ['confused', 'Confused'], ['hard_to_wake', 'Hard to wake']];
  const label = (id) => (SYMPTOMS.find((s) => s[0] === id) || [id, id])[1];

  /* ---------- actions ---------- */
  const A = {
    async readNote() {
      const text = (document.getElementById('note') || {}).value || Fixtures.noteText;
      set({ loading: true });
      const extract = await Api.extractNote(text);                                   // STEP 1
      const risk = await Api.predictRisk(extract.inputs);                            // STEP 2
      const meds = await Api.decideMeds(extract.home_meds, extract.facts, {});       // STEP 3
      for (const m of meds) m.passages = await Api.explain(m, extract.facts);        // STEP 4
      set({ loading: false, step: 'plan', extract, risk, meds, answers: {}, picked: {}, doses: {} });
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
    symptom(id) { const r = cardRow(); if (r && !r.symptoms.includes(id)) addEvent(r.p.id, 'symptom', id); },
    call() { const r = cardRow(); if (r) addEvent(r.p.id, 'call'); },
    cancelCall() { const r = cardRow(); if (r) addEvent(r.p.id, 'cancel_call'); },
    ack(id) { addEvent(id, 'ack'); },
    seen(id) { addEvent(id, 'seen'); },
    saveReading(id) { if (String(readingDraft).trim()) { const v = readingDraft; readingDraft = ''; addEvent(id, 'reading', v); } },
    addCheck(id) { addEvent(id, 'nurse_flag'); },
    removeCheck(id) { addEvent(id, 'remove_flag'); },
    nurses(d) { set({ nurses: Math.max(1, Math.min(6, S.nurses + Number(d))) }); },
    reset() { readingDraft = ''; cardFor = null; cardLang = 'en'; set(fresh()); },
    listen() {
      try {
        const t = cardText(), u = new SpeechSynthesisUtterance(t.listenText);
        u.lang = t.lang; u.rate = 0.9; speechSynthesis.cancel(); speechSynthesis.speak(u);
      } catch (e) {}
    }
  };

  /* ---------- doctor ---------- */
  const pct = (p, ph) => (p == null ? ph : (p * 100).toFixed(1) + '%');
  function doctor() {
    if (S.step === 'note') return `
      <div class="eyebrow">Doctor · admission plan</div>
      <h1>New admission</h1>
      <p class="sub">Step 1 of 2. Paste the admission note. Nothing else needs typing.</p>
      <div class="card"><label class="lab" for="note">Admission note</label>
        <textarea id="note" rows="16">${esc(Fixtures.noteText)}</textarea>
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
      const chip = (p) => (p.url ? `<a class="src" href="${esc(p.url)}" target="_blank" rel="noopener" style="text-decoration:none">${esc(p.source)}</a>` : `<span class="src">${esc(p.source)}</span>`);
      return `<div class="card med">
        <div class="med-l"><div class="med-name"><b>${esc(m.drug)}</b><span class="muted">${esc(m.home_dose)}</span></div>
          <div class="status ${m.status !== 'suggested' ? 'warn' : ''}">${esc(m.status_text)}${m.caution ? ` <span class="warn">${esc(m.caution)}</span>` : ''}</div>
          <details class="why"><summary>Why</summary>
            ${(m.evidence || []).length ? `<div class="lab">From her note</div><ul>${m.evidence.map((e) => `<li>${esc(e)}</li>`).join('')}</ul>` : ''}
            ${m.passages.length ? `<div class="lab">From the guidelines</div>${m.passages.map((p) => `<div class="passage">${chip(p)}<span>${esc(p.text)}${p.section ? `<span class="muted" style="display:block">Section: ${esc(p.section)}</span>` : ''}</span></div>`).join('')}` : ''}
          </details></div>
        <div class="med-r"><div class="segs">${opt('hold', 'Hold')}${opt('reduce', 'Change dose')}${opt('continue', 'Continue')}</div>
          ${choice === 'reduce' ? `<div class="row"><label class="lab" for="dose-${esc(m.key)}">New dose</label><input id="dose-${esc(m.key)}" class="num" inputmode="decimal" value="${esc(S.doses[m.key] != null ? S.doses[m.key] : (m.dose_default || ''))}" data-input="dose" data-key="${esc(m.key)}"><span>${esc(m.dose_unit || '')}</span>${m.dose_default ? `<span class="muted">Suggested: ${esc(m.dose_limit || m.dose_default + ' ' + m.dose_unit)}</span>` : ''}</div>` : ''}</div></div>`;
    };


    return `
      <div class="head"><div><div class="eyebrow">Doctor · admission plan</div>
        <h1>${esc(x.patient.name)}, ${x.patient.age} · Bed ${esc(x.patient.bed)}</h1><p class="sub">${esc(x.patient.summary)}</p></div>
        <div class="row"><b>1 Note read</b><span aria-hidden="true">→</span><b>2 Review and sign</b>
          <button class="btn" data-act="toggleNote">${S.showNote ? 'Hide the note' : 'View the note'}</button></div></div>
      ${S.showNote ? `<div class="card note">${esc(Fixtures.noteText)}</div>` : ''}
      <div class="card"><div class="cap">Risk of a low in the next 72 hours</div>
        <div class="row base"><span class="huge">${pct(r.probability, '[X.X]%')}</span>
          <ul class="reasons">${r.reasons.map((z) => `<li>${esc(z.label || '[REASON FROM THE MODEL]')}</li>`).join('')}</ul></div></div>
      <h2>Her diabetes medicines</h2>
      ${S.meds.map(medRow).join('')}
      <div class="cols wide">
        <div class="card"><details class="why"><summary>Overnight checks and low-sugar protocol</summary>
          <label class="tick"><input type="checkbox" ${S.extraChecks ? 'checked' : ''} data-act="toggleExtra"><span><b>Extra overnight checks at 23:30 and 02:30.</b> Routine checks stay: before meals and at bedtime (Ch 16, Rec 2).</span></label>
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

  /* ---------- nurse ---------- */
  function nurse() {
    const q = queue();
    const lowRow = q.rows.find((r) => r.low && r.reading === S.events.filter((e) => e.type === 'reading').slice(-1)[0]);
    const row = (r) => {
      const p = r.p, high = (p.extra_checks || []).length > 0 || p.tier === 'high';
      const badges = [];
      const newPlan = p.id === GUPTA && !S.night && !r.looked && !S.events.some((e) => e.patient === GUPTA && e.type !== 'seen');
      const unseen = r.changed || newPlan;
      if (r.call) badges.push(r.acked ? ['info', 'You answered, ' + r.acked.at] : ['call', 'Calling, ' + r.call.at]);
      if (r.escalated) badges.push(['call', 'No answer for ' + Logic.CONFIG.ESCALATE_AFTER_MINUTES + ' min. Shown to every nurse']);
      r.symptoms.forEach((s) => badges.push(['symptom', label(s)]));
      if (r.now) badges.push(['info', 'Moved earlier']);
      if (r.low) badges.push(['call', 'Low ' + r.reading.detail + ', ' + r.reading.at]);
      if (r.recovered) badges.push(['info', 'Back to ' + r.reading.detail + ', ' + r.reading.at + '. Routine checks']);
      if (newPlan) badges.push(['info', 'New plan, signed ' + S.signedAt]);
      let next = S.night ? '07:30' : '21:00', sub = S.night ? 'before breakfast' : 'bedtime';
      if (r.now) { next = 'Now'; sub = 'was ' + (S.night ? '07:30' : '21:00'); }
      else if (r.low) { next = plus(r.reading.at, 15); sub = 'recheck after treatment'; }
      const extras = !(p.extra_checks || []).length ? 'None' : p.extra_checks.map((t) => t + (S.night ? ' done' : '')).join(' · ');
      const atBedside = r.now && (!r.call || r.acked);
      return `<tr class="${r.priority === 0 ? 'calling' : r.now ? 'raised' : ''} ${unseen ? 'unseen' : ''}" ${unseen ? `data-act="seen" data-arg="${p.id}"` : ''}>
        <th scope="row"><div class="who"><b>Bed ${esc(p.bed)} · ${esc(p.name)}</b><span class="muted">${esc(p.why)}</span>${unseen ? '<span class="newmark">New. Tap the row once seen.</span>' : ''}</div></th>
        <td><div class="pills"><span class="pill ${high ? 'high' : ''}">${high ? 'High' : 'Routine'}</span>${badges.map((b) => `<span class="pill ${b[0]}">${esc(b[1])}</span>`).join('')}</div></td>
        <td><b class="time">${next}</b><div class="muted">${sub}</div></td>
        <td>${extras}${r.added ? `<div class="flag">Added by you, ${esc(r.added.at)}</div>` : ''}</td>
        <td><div class="do">
          ${r.call && !r.acked ? `<button class="btn primary" data-act="ack" data-arg="${p.id}">On my way</button>` : ''}
          ${atBedside ? `<div class="row"><label class="lab" for="reading-${p.id}">Reading</label><input id="reading-${p.id}" class="num" inputmode="decimal" data-input="reading" value="${esc(readingDraft)}"></div>
            <button class="btn primary" data-act="saveReading" data-arg="${p.id}">Save reading</button>` : ''}
          <button class="btn" data-act="${r.added ? 'removeCheck' : 'addCheck'}" data-arg="${p.id}">${r.added ? 'Remove added check' : 'Add a check'}</button></div></td></tr>`;
    };
    return `
      <div class="head"><div><div class="eyebrow">Nurse · Ward 5B · night shift</div><h1>Sugar checks tonight</h1>
        <p class="sub">Who to see first is at the top. The list re-sorts by itself when something changes.</p></div>
        <div class="row"><span class="sample">Sample ward. Everyone except Mrs. Gupta is invented.</span><span class="clock">${esc(S.clock)}</span></div></div>
      <div class="tiles">
        <div class="card tile"><span class="muted">Extra checks ordered tonight</span><b class="big-n">${q.extraChecks}</b><span class="muted">for ${q.highPatients} high-risk patients, signed by their doctors</span></div>
        <div class="card tile"><span class="muted">Checks added by nurses</span><b class="big-n">${q.addedChecks}</b><span class="muted">each one stays flagged until removed</span></div>
        <div class="card tile"><span class="muted">Nurses on shift</span><div class="row"><button class="btn sq" data-act="nurses" data-arg="-1" aria-label="One fewer nurse">−</button><b class="big-n">${S.nurses}</b><button class="btn sq" data-act="nurses" data-arg="1" aria-label="One more nurse">+</button></div><span class="muted">a quiet shift never adds checks</span></div>
        <div class="card tile grow"><span class="muted">How the list works</span><span>Patients are ranked by risk. Extra checks go to those at ${Logic.CONFIG.EXTRA_CHECK_CUTOFF * 100}% risk or above, at most ${Logic.CONFIG.MAX_EXTRA_CHECKS_PER_NIGHT} a night each.</span></div>
      </div>
      ${q.overbooked ? `<div class="banner"><b>The shift is over capacity.</b> Extra checks need ${q.overbooked.needed_minutes} minutes and the shift has ${q.overbooked.available_minutes}. Nothing has been dropped. Tell the charge nurse.</div>` : ''}
      ${lowRow && S.protocolOn ? `<div class="protocol"><div><div class="cap light">Bed ${esc(lowRow.p.bed)} · reading ${esc(lowRow.reading.detail)} at ${esc(lowRow.reading.at)} · low</div>
          <div class="q">Low-sugar protocol, signed by her doctor</div><div class="dim">From Chapter 14, recommendations 8 to 12</div></div>
        <ol><li>Give 15 g of fast sugar now.</li><li>Recheck in 15 minutes. Repeat if still low.</li><li>If she can't swallow: glucagon or IV dextrose, and call the doctor.</li><li>This reading has gone to her doctor for review.</li></ol></div>` : ''}
      <div class="card flush"><table><thead><tr><th scope="col" style="width:27%">Patient</th><th scope="col" style="width:24%">Tonight</th><th scope="col" style="width:14%">Next check</th><th scope="col" style="width:15%">Extra checks</th><th scope="col" style="width:20%">Do</th></tr></thead>
        <tbody>${q.rows.map(row).join('')}</tbody></table></div>
      <p class="muted">${S.signedAt ? '' : 'Mrs. Gupta is not listed yet: her doctor has not signed her plan. '}The risk number is on the doctor's screen only. Routine checks before meals and at bedtime are not listed here.</p>`;
  }

  /* ---------- bedside ---------- */
  const ICON = {
    shaky: '<path d="M8 13V6a1.5 1.5 0 013 0v5M11 11V4.5a1.5 1.5 0 013 0V11M14 11V6a1.5 1.5 0 013 0v8c0 4-2.5 6.5-6 6.5-2.5 0-4-1-5.5-3.5L4 13.5a1.5 1.5 0 012.6-1.5L8 14"/><path d="M1.5 5c1 1.2 1 3 0 4.2M21 2.5c1 1.2 1 3 0 4.2"/>',
    sweaty: '<circle cx="11" cy="14" r="7.5"/><path d="M8.5 12.5h.01M13.5 12.5h.01M8.5 17c1.5-1 3.5-1 5 0"/><path d="M20 2c1 1.5 2 2.5 2 4a2 2 0 01-4 0c0-1.5 1-2.5 2-4z"/>',
    heart_pounding: '<path d="M12 20s-7-4.5-7-10a4 4 0 017-2.5A4 4 0 0119 10c0 5.5-7 10-7 10z"/><path d="M1.5 8l2 .8M1.5 12.5h2M22.5 8l-2 .8M22.5 12.5h-2"/>',
    very_hungry: '<path d="M3 12h18a9 9 0 01-18 0z"/><path d="M9 4c-1 1.5 1 2.5 0 4M14 4c-1 1.5 1 2.5 0 4"/>',
    confused: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.8a2.5 2.5 0 115 0c0 1.6-2.5 2-2.5 3.7M12 16.8h.01"/>',
    hard_to_wake: '<circle cx="10.5" cy="13.5" r="7.5"/><path d="M7 12.5h2.2M12 12.5h2.2M8.8 16.8h3.4"/><path d="M17.5 2.5h4l-4 4h4"/>',
    bell: '<path d="M6 16v-5a6 6 0 0112 0v5l2 2H4l2-2z"/><path d="M10 21a2 2 0 004 0"/>',
    sound: '<path d="M4 9v6h4l5 4V5L8 9H4z"/><path d="M16.5 9a4 4 0 010 6"/>'
  };
  const svg = (k, n) => `<svg aria-hidden="true" width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${ICON[k]}</svg>`;
  /* One card for every signed patient on insulin or a sulfonylurea. Each screen shows one of them:
     the one chosen on this screen, else Mrs. Gupta once her plan is signed, else the lowest bed. */
  function cardRows() {
    const rows = queue().rows;
    return Logic.cardPatients(rows.map((r) => r.p)).map((p) => rows.find((r) => r.p.id === p.id));
  }
  function cardRow() {
    const rows = cardRows();
    return rows.find((r) => r.p.id === cardFor) || rows.find((r) => r.p.id === GUPTA) || rows[0] || null;
  }
  function bedside() {
    const rows = cardRows(), r = cardRow();
    if (!r) return `<div class="phone empty"><div class="q">Nothing here yet</div><p>The bedside card appears after the doctor signs the plan. Every patient on insulin or a sulfonylurea gets one.</p></div>`;
    const t = cardText();
    return `<div class="row cardpick"><label class="lab" for="cardfor">This tablet is at</label><select id="cardfor" data-input="cardFor">${rows.map((z) => `<option value="${esc(z.p.id)}" ${z.p.id === r.p.id ? 'selected' : ''}>Bed ${esc(z.p.bed)} · ${esc(z.p.name)}</option>`).join('')}</select>
      <select id="cardlang" aria-label="Language" data-input="cardLang">${Object.keys(CardText.LANGS).map((k) => `<option value="${k}" ${k === cardLang ? 'selected' : ''}>${esc(CardText.LANGS[k])}</option>`).join('')}</select></div>
    <div class="phone" lang="${esc(t.lang)}">
      <div class="row between"><b>${esc(r.p.name)} · Bed ${esc(r.p.bed)}</b><button class="btn pillbtn" data-act="listen">${svg('sound', 24)}${esc(t.listen)}</button></div>
      <h1 class="ph">${esc(t.heading)}</h1>
      <div>${esc(S.night ? t.checksNight : (r.p.extra_checks || []).length ? t.checksExtra : t.checksRoutine)}</div>
      <div class="q small">${esc(t.feel)}</div>
      <div class="grid2">${SYMPTOMS.map((s) => `<button class="tilebtn ${r.symptoms.includes(s[0]) ? 'on' : ''}" aria-pressed="${r.symptoms.includes(s[0])}" data-act="symptom" data-arg="${s[0]}">${svg(s[0], 32)}${esc(t[s[0]])}</button>`).join('')}</div>
      <div class="told">${esc(r.symptoms.length ? t.toldAfter : t.toldBefore)}</div>
      ${r.call ? `<div class="calling"><div><div class="q">${esc(r.acked ? t.coming : t.calling)}</div><div class="dim">${esc(r.acked ? t.stay : t.waiting)}</div></div>
          ${r.acked ? '' : '<button class="btn darkbtn" data-act="cancelCall">' + esc(t.cancel) + '</button>'}</div>`
        : `<button class="callbtn" data-act="call">${svg('bell', 32)}${esc(t.call)}</button>`}
      <div class="urgent"><b>${esc(t.urgentBold)}</b> ${esc(t.urgentRest)}</div></div>`;
  }

  /* ---------- shell ---------- */
  const VIEWS = { doctor: ['1 Doctor', doctor], nurse: ['2 Nurse', nurse], bedside: ['3 Bedside', bedside] };
  const view = () => { const v = location.hash.slice(1); return VIEWS[v] || v === 'all' ? v : 'doctor'; };
  function render() {
    const active = document.activeElement, id = active && active.id, pos = active && active.selectionStart;
    const v = view();
    document.getElementById('tabs').innerHTML = Object.keys(VIEWS).map((k) => `<a href="#${k}" class="${v === k ? 'on' : ''}">${VIEWS[k][0]}</a>`).join('') + `<a href="#all" class="${v === 'all' ? 'on' : ''}">All three</a>`;
    document.getElementById('simclock').textContent = S.clock;
    const root = document.getElementById('app');
    root.className = v === 'all' ? 'all' : 'one ' + v;
    root.innerHTML = (v === 'all' ? Object.keys(VIEWS) : [v]).map((k) => `<section class="view v-${k}">${VIEWS[k][1]()}</section>`).join('');
    if (id) { const el = document.getElementById(id); if (el) { el.focus(); try { el.setSelectionRange(pos, pos); } catch (e) {} } }
  }
  document.addEventListener('click', (e) => {
    const t = e.target.closest('[data-act]');
    if (t && A[t.dataset.act] && !t.disabled) A[t.dataset.act](t.dataset.arg);
  });
  document.addEventListener('input', (e) => {
    const k = e.target.dataset.input;
    if (k === 'dose') set({ doses: Object.assign({}, S.doses, { [e.target.dataset.key]: e.target.value }), draft: !!S.signedAt });
    if (k === 'reading') readingDraft = e.target.value;
  });
  document.addEventListener('change', (e) => { if (e.target.dataset.input === 'cardFor') { cardFor = e.target.value; render(); }
    if (e.target.dataset.input === 'cardLang') { cardLang = e.target.value; render(); } });
  window.addEventListener('hashchange', render);
  render();

  if (location.protocol.indexOf('http') === 0) call('GET', '/api/state').then((res) => {
    shared = true;
    if (res.version) adopt(res); else send('/api/state', { patch: sharable(S) });      // the first screen in sets the start
    setInterval(() => { if (!waiting) call('GET', '/api/state').then((now) => { if (!waiting && now.version !== version) adopt(now); }).catch(() => {}); }, 1000);
  }).catch(() => {});                                                                   // no shared store here: stay in this browser
})();
