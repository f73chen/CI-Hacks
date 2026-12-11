/* GlycoGuard decision logic. Pure functions, no DOM, no network.
   This file is the exact behaviour of the mock-up. Port it to the backend (issue D1, N1) without changing results.
   Runs in the browser (window.Logic) and in Node (require). */
(function (root) {
  'use strict';

  /* Chapter 13 (2024 update), Table 2: the most each drug allows at each kidney level. Typed in on Dec 11
     from the table's picture, every drug and every band. One list per drug, in the order of `bands`.
     A number is the most allowed in mg a day. "continue" is the table's "do not initiate but can continue",
     "reduce" its "dose reduction may be needed", "limited" its "limited data available", "nomax" its
     "no maximum daily dose", and "max:..." a limit that is not a daily mg amount. null: the table is silent.
     The same data is in app/doctor_backend/rules.py; test_rules.py checks the two are equal. */
  var TABLE2 = {
   "bands": [
    [
     60,
     "60 or above"
    ],
    [
     45,
     "45 to 59"
    ],
    [
     30,
     "30 to 44"
    ],
    [
     25,
     "25 to 29"
    ],
    [
     20,
     "20 to 24"
    ],
    [
     15,
     "15 to 19"
    ],
    [
     null,
     "under 15 or dialysis"
    ]
   ],
   "drugs": {
    "metformin": [
     2550,
     2550,
     1000,
     500,
     500,
     500,
     "avoid"
    ],
    "linagliptin": [
     5,
     5,
     5,
     5,
     5,
     5,
     5
    ],
    "saxagliptin": [
     5,
     5,
     2.5,
     2.5,
     2.5,
     2.5,
     "avoid"
    ],
    "sitagliptin": [
     100,
     100,
     50,
     25,
     25,
     25,
     25
    ],
    "tirzepatide": [
     "max:15 mg a week",
     "max:15 mg a week",
     "max:15 mg a week",
     "max:15 mg a week",
     "max:15 mg a week",
     "max:15 mg a week",
     "limited"
    ],
    "dulaglutide": [
     "max:4.5 mg a week",
     "max:4.5 mg a week",
     "max:4.5 mg a week",
     "max:4.5 mg a week",
     "max:4.5 mg a week",
     "max:4.5 mg a week",
     "limited"
    ],
    "liraglutide": [
     1.8,
     1.8,
     1.8,
     1.8,
     1.8,
     1.8,
     "limited"
    ],
    "semaglutide": [
     "max:2 mg a week by injection, or 14 mg a day by mouth",
     "max:2 mg a week by injection, or 14 mg a day by mouth",
     "max:2 mg a week by injection, or 14 mg a day by mouth",
     "max:2 mg a week by injection, or 14 mg a day by mouth",
     "max:2 mg a week by injection, or 14 mg a day by mouth",
     "max:2 mg a week by injection, or 14 mg a day by mouth",
     "limited"
    ],
    "canagliflozin": [
     300,
     100,
     100,
     "continue",
     "continue",
     "continue",
     "continue"
    ],
    "dapagliflozin": [
     10,
     10,
     10,
     10,
     "continue",
     "continue",
     "continue"
    ],
    "empagliflozin": [
     25,
     25,
     25,
     10,
     10,
     "continue",
     "continue"
    ],
    "gliclazide": [
     320,
     320,
     320,
     "reduce",
     "reduce",
     "reduce",
     "avoid"
    ],
    "glimepiride": [
     8,
     8,
     8,
     "reduce",
     "reduce",
     "reduce",
     "avoid"
    ],
    "glyburide": [
     20,
     "avoid",
     "avoid",
     "avoid",
     "avoid",
     "avoid",
     "avoid"
    ],
    "repaglinide": [
     12,
     12,
     12,
     "reduce",
     "reduce",
     "reduce",
     null
    ],
    "acarbose": [
     300,
     300,
     300,
     300,
     "limited",
     "limited",
     "limited"
    ],
    "pioglitazone": [
     45,
     45,
     45,
     45,
     45,
     45,
     45
    ],
    "insulin": [
     "nomax",
     "nomax",
     "reduce",
     "reduce",
     "reduce",
     "reduce",
     "reduce"
    ]
   },
   "notes": {
    "metformin:2550": " (2,000 mg for extended release)",
    "gliclazide:320": " (120 mg for modified release)",
    "linagliptin:5": " The same at every kidney level."
   },
   "sglt2": [
    "canagliflozin",
    "dapagliflozin",
    "empagliflozin"
   ]
  };

  function band(egfr) {
    if (egfr == null) return null;
    for (var i = 0; i < TABLE2.bands.length; i++) if (TABLE2.bands[i][0] == null || egfr >= TABLE2.bands[i][0]) return TABLE2.bands[i][1];
  }
  function amount(n) { return Number(n).toLocaleString('en-CA'); }

  /* The table's cell for one medicine at one eGFR, as {effect, limitMgPerDay, source, text, benefitFor}, or null. */
  function cellFor(med, egfr) {
    var name = band(egfr); if (name == null) return null;
    var key = isInsulin(med.cls) ? 'insulin' : med.key, row = TABLE2.drugs[key];
    var index = TABLE2.bands.map(function (x) { return x[1]; }).indexOf(name);
    var code = row ? row[index] : null; if (code == null) return null;
    var cell = { source: 'Ch 13, Table 2' }, at = 'At eGFR ' + name + ': ';
    if (typeof code === 'number') { cell.effect = 'limit'; cell.limitMgPerDay = code; cell.text = at + 'at most ' + amount(code) + ' mg a day.' + (TABLE2.notes[key + ':' + code] || ''); }
    else if (code.indexOf('max:') === 0) { cell.effect = 'none'; cell.text = at + 'at most ' + code.slice(4) + '.'; }
    else if (code === 'continue') { cell.effect = 'continue'; cell.text = at + '"do not initiate but can continue".'; }
    else if (code === 'reduce') { cell.effect = 'reduce'; cell.text = at + '"dose reduction may be needed".'; }
    else if (code === 'avoid') { cell.effect = 'avoid'; cell.text = at + 'avoid.'; }
    else if (code === 'limited') { cell.effect = 'limited'; cell.text = at + 'limited data available.'; }
    else { cell.effect = 'none'; cell.text = at + 'no maximum daily dose.'; }
    if (TABLE2.sglt2.indexOf(key) >= 0) {
      cell.benefitFor = 'heart_failure';
      if (index > 0) cell.text += ' Cardiorenal benefits preserved, but less glucose lowering expected.';
    }
    return cell;
  }
  /* Chapter 13, Figure 1 and Table 1, read from their pictures on Dec 11. Shown for an SGLT2 inhibitor, never applied by code. */
  var SGLT2_HF = { source: 'Ch 13, Figure 1', text: 'With heart failure, the figure gives an SGLT2 inhibitor as the agent to use.' };
  var SGLT2_HOLD = { source: 'Ch 13, Table 1', text: 'To prevent euglycemic DKA, SGLT2 inhibitors are held or not used if fasting, on a low-carbohydrate diet, at risk of volume depletion (diarrhea, sepsis), or before major surgery. Whether that applies to her is your call.' };
  var CH16_CHECK = { source: 'Ch 16', text: 'Non-insulin drugs are stopped while eating is irregular or the kidneys are failing. Whether that applies to her is your call.' };
  var CH16_BASAL = { source: 'Ch 16', text: 'Long-acting insulin is never stopped, so Hold is not offered.' };
  var CH16_ADJUST = { source: 'Ch 16', text: 'No amount is given for insulin: the home regimen is kept, with adjustments for meals, activity, illness and other medicines. So you set the dose.' };
  var CONFIRM_ID = 'ch16_stop_non_insulin';

  function isInsulin(cls) { return String(cls).indexOf('insulin') === 0; }

  /* home_meds: [{key, drug, cls, home_dose, daily_mg}]  facts: {egfr, heart_failure, admission_glucose, to_confirm}
     Each medicine gets one suggestion from its kidney rule, the passages behind it, and `evidence`:
     the patient's own numbers and note lines that the rule rests on. There is no question to answer first:
     where Chapter 16 may also apply, its passage and the note's lines are listed and `caution` says so. */
  function decideMeds(homeMeds, facts) {
    var noteLines = (((facts.to_confirm || [])[0] || {}).note_quotes || []).map(function (q) { return q.split(' · ')[0]; });
    return homeMeds.map(function (m) {
      var cell = cellFor(m, facts.egfr);
      var out = { key: m.key, drug: m.drug, cls: m.cls, home_dose: m.home_dose, action: null, status: 'doctor_choice',
        status_text: 'No stored rule for this drug at this kidney level. Your choice.', caution: null,
        passages: [], evidence: [], options: { hold: true, reduce: true, continue: true }, reduce_label: 'Change dose', needs_dose: false, dose_limit: null,
        dose_unit: isInsulin(m.cls) ? 'units once daily' : 'mg a day', dose_default: null };
      if (cell) out.passages.push({ source: cell.source, text: cell.text });
      if (facts.egfr != null) out.evidence.push('eGFR ' + facts.egfr);

      if (isInsulin(m.cls)) {
        out.options.hold = false;                         // never suggest stopping long-acting insulin; never stop insulin in type 1
        out.passages.push(CH16_BASAL);
        out.passages.push(CH16_ADJUST);
        out.needs_dose = true;                            // the guidelines give no amount, so the doctor types it
        if (facts.admission_glucose != null) out.evidence.push('Admission glucose ' + facts.admission_glucose);
        out.action = cell && cell.effect === 'reduce' ? 'reduce' : 'continue';
        out.status = 'suggested';
        out.status_text = out.action === 'reduce' ? 'The rule suggests reduce. You set the dose.' : 'The rule suggests continue.';
        return out;
      }

      if (m.daily_mg != null) out.evidence.push('Takes ' + m.daily_mg.toLocaleString('en-CA') + ' mg a day');
      if (cell && cell.benefitFor && facts[cell.benefitFor]) { out.evidence.push('Has heart failure'); out.passages.push(SGLT2_HF); }
      if (m.cls === 'sglt2') out.passages.push(SGLT2_HOLD);
      if (noteLines.length) {                             // Chapter 16 may apply: a judgement call, so it is shown, not applied
        out.passages.push(CH16_CHECK);
        out.evidence = out.evidence.concat(noteLines);
        out.caution = 'Another guideline rule may conflict with this. See why.';
      }
      if (!cell) return out;
      if (cell.effect === 'limit') {
        out.dose_limit = 'at most ' + cell.limitMgPerDay + ' mg a day';
        if (m.daily_mg == null) { out.status_text = 'Her daily dose could not be worked out from the note. Your choice.'; return out; }
        if (m.daily_mg > cell.limitMgPerDay) { out.action = 'reduce'; out.dose_default = String(cell.limitMgPerDay); }   // the table's own limit, shown in the box
        else out.action = 'continue';
      } else if (cell.effect === 'avoid') out.action = 'hold';
      else if (cell.effect === 'limited') { out.status_text = 'Limited data at this kidney level. Your choice.'; return out; }
      else if (cell.effect === 'reduce') out.action = 'reduce';      // the table gives no amount, so the box stays empty
      else out.action = 'continue';
      out.status = 'suggested';
      out.status_text = out.action === 'reduce' && !out.dose_default ? 'The rule suggests reduce. You set the dose.' : 'The rule suggests ' + out.action + '.';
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
  var CONFIG = { EXTRA_CHECK_CUTOFF: 0.05, MAX_EXTRA_CHECKS_PER_NIGHT: 2, EXTRA_CHECK_TIMES: ['23:30', '02:30'] };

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
      return { p: p, call: call, acked: acked, symptoms: symptoms, reading: reading, low: !!low, priority: priority,
        now: priority < 3, added: ev.filter(function (e) { return e.type === 'nurse_flag'; }).slice(-1)[0] || null,
        removed: false };
    });
    rows.forEach(function (r) {            // a later 'remove_flag' cancels the nurse's added check
      var ev = events.filter(function (e) { return e.patient === r.p.id && (e.type === 'nurse_flag' || e.type === 'remove_flag'); });
      r.added = ev.length && ev[ev.length - 1].type === 'nurse_flag' ? ev[ev.length - 1] : null;
    });
    rows.sort(function (a, b) { return a.priority - b.priority || a.p.rank - b.p.rank; });
    var extra = 0, added = 0;
    rows.forEach(function (r) { extra += (r.p.extra_checks || []).length; if (r.added) added++; });
    var need = (extra + added) * (opts.minutesPerCheck || 5), have = (opts.nurses || 2) * (opts.spareMinutesPerNurse || 20);
    return { rows: rows, extraChecks: extra, addedChecks: added, highPatients: rows.filter(function (r) { return (r.p.extra_checks || []).length; }).length,
      overbooked: need > have ? { needed_minutes: need, available_minutes: have } : null };
  }

  var api = { band: band, decideMeds: decideMeds, signCheck: signCheck, doseFor: doseFor, rankQueue: rankQueue, tierFor: tierFor, capChecks: capChecks, extraChecksFor: extraChecksFor, CONFIG: CONFIG, CONFIRM_ID: CONFIRM_ID, TABLE2: TABLE2, cellFor: cellFor };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.Logic = api;
})(typeof window !== 'undefined' ? window : globalThis);
