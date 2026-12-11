/* GlycoGuard decision logic. Pure functions, no DOM, no network.
   This file is the exact behaviour of the mock-up. Port it to the backend (issue D1, N1) without changing results.
   Runs in the browser (window.Logic) and in Node (require). */
(function (root) {
  'use strict';

  function band(egfr) {
    if (egfr == null) return null;
    if (egfr >= 60) return '60 or above';
    if (egfr >= 45) return '45 to 59';
    if (egfr >= 30) return '30 to 44';
    if (egfr >= 15) return '15 to 29';
    return 'under 15';
  }

  /* Chapter 13, Table 2: what each drug allows at each kidney level.
     ONLY the eGFR 15 to 29 cells for Mrs. Gupta's four drugs are typed in (from the team's reading of the table).
     TODO(D1): type in every other drug and band from the table itself, each with its exact quote. */
  var KIDNEY = {
    '15 to 29': {
      insulin_basal: { effect: 'reduce', source: 'Ch 13, Table 2', text: 'At this kidney level: "dose reduction may be needed".' },
      metformin: { effect: 'limit', limitMgPerDay: 500, source: 'Ch 13, Table 2', text: 'At eGFR 15 to 29 the most allowed is 500 mg a day.' },
      empagliflozin: { effect: 'continue', source: 'Ch 13', text: 'At this kidney level: "do not initiate but can continue". Recommended for heart failure (Grade A).', benefitFor: 'heart_failure' },
      linagliptin: { effect: 'none', source: 'Ch 13, Table 2', text: 'No dose change is needed at any kidney level.' }
    }
  };
  var CH16_CHECK = { source: 'Ch 16', text: 'Non-insulin drugs are stopped while eating is irregular or the kidneys are failing. Whether that applies to her is your call.' };
  var CH16_BASAL = { source: 'Ch 16', text: 'Long-acting insulin is never stopped, so Hold is not offered.' };
  var CONFIRM_ID = 'ch16_stop_non_insulin';

  function isInsulin(cls) { return String(cls).indexOf('insulin') === 0; }

  /* home_meds: [{key, drug, cls, home_dose, daily_mg}]  facts: {egfr, heart_failure, admission_glucose, to_confirm}
     Each medicine gets one suggestion from its kidney rule, the passages behind it, and `evidence`:
     the patient's own numbers and note lines that the rule rests on. There is no question to answer first:
     where Chapter 16 may also apply, its passage and the note's lines are listed and `caution` says so. */
  function decideMeds(homeMeds, facts) {
    var cells = KIDNEY[band(facts.egfr)] || {};
    var noteLines = (((facts.to_confirm || [])[0] || {}).note_quotes || []).map(function (q) { return q.split(' · ')[0]; });
    return homeMeds.map(function (m) {
      var cell = cells[m.key] || cells[m.cls] || null;
      var out = { key: m.key, drug: m.drug, cls: m.cls, home_dose: m.home_dose, action: null, status: 'doctor_choice',
        status_text: 'No stored rule for this drug at this kidney level. Your choice.', caution: null,
        passages: [], evidence: [], options: { hold: true, reduce: true, continue: true }, reduce_label: 'Change dose', needs_dose: false, dose_limit: null,
        dose_unit: isInsulin(m.cls) ? 'units once daily' : 'mg a day', dose_default: null };
      if (cell) out.passages.push({ source: cell.source, text: cell.text });
      if (facts.egfr != null) out.evidence.push('eGFR ' + facts.egfr);

      if (isInsulin(m.cls)) {
        out.options.hold = false;                         // never suggest stopping long-acting insulin; never stop insulin in type 1
        out.passages.push(CH16_BASAL);
        out.needs_dose = true;                            // the guidelines give no amount, so the doctor types it
        if (facts.admission_glucose != null) out.evidence.push('Admission glucose ' + facts.admission_glucose);
        out.action = cell && cell.effect === 'reduce' ? 'reduce' : 'continue';
        out.status = 'suggested';
        out.status_text = out.action === 'reduce' ? 'The rule suggests reduce. You set the dose.' : 'The rule suggests continue.';
        return out;
      }

      if (m.daily_mg != null) out.evidence.push('Takes ' + m.daily_mg.toLocaleString('en-CA') + ' mg a day');
      if (cell && cell.benefitFor && facts[cell.benefitFor]) out.evidence.push('Has heart failure');
      if (noteLines.length) {                             // Chapter 16 may apply: a judgement call, so it is shown, not applied
        out.passages.push(CH16_CHECK);
        out.evidence = out.evidence.concat(noteLines);
        out.caution = 'Chapter 16 may also apply. See why.';
      }
      if (!cell) return out;
      if (cell.effect === 'limit') {
        out.dose_limit = 'at most ' + cell.limitMgPerDay + ' mg a day';
        if (m.daily_mg == null) { out.status_text = 'Her daily dose could not be worked out from the note. Your choice.'; return out; }
        if (m.daily_mg > cell.limitMgPerDay) { out.action = 'reduce'; out.dose_default = String(cell.limitMgPerDay); }   // the table's own limit, shown in the box
        else out.action = 'continue';
      } else if (cell.effect === 'avoid') out.action = 'hold';
      else out.action = 'continue';
      out.status = 'suggested';
      out.status_text = 'The rule suggests ' + out.action + '.';
      return out;
    });
  }

  /* The dose in a medicine's box: what the doctor typed, else the table's limit where there is one.
     An insulin never has a default: the guidelines give no amount, so none is suggested. */
  function doseFor(m, doses) {
    var typed = (doses || {})[m.key];
    return String(typed != null ? typed : (m.dose_default || '')).trim();
  }

  /* Sign is allowed only when every medicine has a choice and every changed dose is filled in. */
  function signCheck(meds, picked, doses) {
    var missing = meds.filter(function (m) { return !(picked[m.key] || m.action); }).length;
    if (missing) return { ready: false, hint: 'Choose what to do with ' + missing + (missing === 1 ? ' medicine.' : ' medicines.') };
    var noDose = meds.filter(function (m) { return (picked[m.key] || m.action) === 'reduce' && !doseFor(m, doses); });
    if (noDose.length) return { ready: false, hint: 'Enter the new dose for ' + noDose[0].drug.toLowerCase() + '.' };
    return { ready: true, hint: 'Everything is chosen. Ready to sign.' };
  }

  var SEVERE = { confused: true, hard_to_wake: true };

  /* TEAM DECIDES. The same names and values as app/doctor_backend/config.py; change both together. */
  var CONFIG = { EXTRA_CHECK_CUTOFF: 0.05, MAX_EXTRA_CHECKS_PER_NIGHT: 2, EXTRA_CHECK_TIMES: ['23:30', '02:30'], ESCALATE_AFTER_MINUTES: 5 };

  /* Minutes from one HH:MM to a later one, across midnight. A time that looks earlier counts as 0. */
  function minutesBetween(from, to) {
    var m = function (t) { var p = String(t).split(':'); return Number(p[0]) * 60 + Number(p[1]); };
    var d = (m(to) - m(from) + 1440) % 1440;
    return isNaN(d) || d > 720 ? 0 : d;
  }

  /* Tier is "high" at or above the cut-off, "routine" below it or when there is no probability. */
  function tierFor(probability, cutoff) {
    var p = Number(probability), cut = cutoff == null ? CONFIG.EXTRA_CHECK_CUTOFF : cutoff;
    return probability != null && probability !== '' && !isNaN(p) && p >= cut ? 'high' : 'routine';
  }

  /* Never more than the cap of extra checks for one patient in a night. */
  function capChecks(times, cap) {
    var n = cap == null ? CONFIG.MAX_EXTRA_CHECKS_PER_NIGHT : cap;
    return (times || []).slice(0, Math.max(0, n));
  }

  /* The extra checks one plan orders: none for a routine patient or when the doctor unticked them,
     otherwise the set times up to the cap. */
  function extraChecksFor(tier, ordered, times, cap) {
    return tier === 'high' && ordered ? capChecks(times || CONFIG.EXTRA_CHECK_TIMES, cap) : [];
  }

  /* Worklist order: 1 unanswered call, 2 severe symptom, 3 other symptom, 4 everyone else by risk rank.
     A reading clears the call and symptoms recorded before it. Only signed plans are listed.
     patients: [{id, bed, name, why, tier, rank, signed, extra_checks:[...]}]  events: [{patient, type, at, detail}] */
  function rankQueue(patients, events, opts) {
    opts = opts || {};
    var rows = patients.filter(function (p) { return p.signed; }).map(function (p) {
      p = Object.assign({}, p, { extra_checks: capChecks(p.extra_checks, opts.maxExtraChecks) });   // the cap holds whatever a plan says
      var ev = events.filter(function (e) { return e.patient === p.id; });
      var lastRead = -1;
      ev.forEach(function (e, i) { if (e.type === 'reading') lastRead = i; });
      var open = ev.slice(lastRead + 1);
      var call = null, acked = null, symptoms = [];
      open.forEach(function (e) {
        if (e.type === 'call') { call = e; acked = null; }
        if (e.type === 'cancel_call') { call = null; acked = null; }
        if (e.type === 'ack') acked = e;
        if (e.type === 'symptom' && symptoms.indexOf(e.detail) < 0) symptoms.push(e.detail);
      });
      var severe = symptoms.some(function (s) { return SEVERE[s]; });
      var reading = lastRead >= 0 ? ev[lastRead] : null;
      var low = reading && parseFloat(reading.detail) <= 3.9;       // Chapter 16's number
      var priority = call && !acked ? 0 : severe ? 1 : (call || symptoms.length) ? 2 : 3;
      // Changed since the nurse last looked: something from the bedside after her last tap, answer or reading.
      var lastLook = -1, looked = false;
      ev.forEach(function (e, i) { if (e.type === 'seen' || e.type === 'ack' || e.type === 'reading') lastLook = i; if (e.type === 'seen') looked = true; });
      var changed = ev.slice(lastLook + 1).some(function (e) { return e.type === 'symptom' || e.type === 'call' || e.type === 'cancel_call'; });
      // A call nobody has answered for ESCALATE_AFTER_MINUTES goes to every nurse.
      var wait = opts.escalateAfter == null ? CONFIG.ESCALATE_AFTER_MINUTES : opts.escalateAfter;
      var escalated = !!(call && !acked && opts.now && minutesBetween(call.at, opts.now) >= wait);
      // Step-down: a reading above 3.9 after a low one ends the 15-minute rechecks; routine checks resume.
      var before = lastRead > 0 ? ev.slice(0, lastRead).filter(function (e) { return e.type === 'reading'; }).slice(-1)[0] : null;
      var recovered = !!(reading && !low && before && parseFloat(before.detail) <= 3.9);
      return { p: p, call: call, acked: acked, symptoms: symptoms, reading: reading, low: !!low, priority: priority,
        changed: changed, looked: looked, escalated: escalated, recovered: recovered,
        now: priority < 3, added: ev.filter(function (e) { return e.type === 'nurse_flag'; }).slice(-1)[0] || null,
        removed: false };
    });
    rows.forEach(function (r) {            // a later 'remove_flag' cancels the nurse's added check
      var ev = events.filter(function (e) { return e.patient === r.p.id && (e.type === 'nurse_flag' || e.type === 'remove_flag'); });
      r.added = ev.length && ev[ev.length - 1].type === 'nurse_flag' ? ev[ev.length - 1] : null;
    });
    rows.sort(function (a, b) { return a.priority - b.priority || (b.escalated - a.escalated) || a.p.rank - b.p.rank; });
    var extra = 0, added = 0;
    rows.forEach(function (r) { extra += (r.p.extra_checks || []).length; if (r.added) added++; });
    var need = (extra + added) * (opts.minutesPerCheck || 5), have = (opts.nurses || 2) * (opts.spareMinutesPerNurse || 20);
    return { rows: rows, extraChecks: extra, addedChecks: added, highPatients: rows.filter(function (r) { return (r.p.extra_checks || []).length; }).length,
      overbooked: need > have ? { needed_minutes: need, available_minutes: have } : null };
  }

  /* The symptom card goes to every signed patient on insulin or a sulfonylurea, whatever their tier.
     classes: the drug classes of the patient's diabetes medicines (the `cls` values). */
  function getsCard(p) {
    return !!p.signed && (p.classes || []).some(function (c) { return isInsulin(c) || c === 'sulfonylurea'; });
  }
  function cardPatients(patients) {
    return patients.filter(getsCard).sort(function (a, b) { return Number(a.bed) - Number(b.bed); });
  }

  var api = { band: band, decideMeds: decideMeds, signCheck: signCheck, doseFor: doseFor, rankQueue: rankQueue, minutesBetween: minutesBetween, getsCard: getsCard, cardPatients: cardPatients, tierFor: tierFor, capChecks: capChecks, extraChecksFor: extraChecksFor, CONFIG: CONFIG, CONFIRM_ID: CONFIRM_ID, KIDNEY: KIDNEY };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.Logic = api;
})(typeof window !== 'undefined' ? window : globalThis);
