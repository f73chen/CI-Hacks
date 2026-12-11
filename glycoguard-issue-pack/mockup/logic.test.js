/* node mockup/logic.test.js   (no dependencies) */
const L = require('./logic.js');
const assert = require('assert');
const meds = [
  { key: 'insulin_basal', drug: 'Insulin glargine', cls: 'insulin_basal', home_dose: '16 units once daily' },
  { key: 'metformin', drug: 'Metformin', cls: 'metformin', home_dose: '500 mg twice daily (1,000 mg a day)', daily_mg: 1000 },
  { key: 'empagliflozin', drug: 'Empagliflozin', cls: 'sglt2', home_dose: '10 mg once daily', daily_mg: 10 },
  { key: 'linagliptin', drug: 'Linagliptin', cls: 'dpp4', home_dose: '5 mg once daily', daily_mg: 5 }
];
const facts = { egfr: 19, diabetes_type: 2, heart_failure: true, admission_glucose: 4.3,
  to_confirm: [{ id: 'ch16_stop_non_insulin', note_quotes: ['"Her oral intake has been reduced over the past 3 days"', '"acute kidney injury on chronic kidney disease" · eGFR 19'] }] };
const by = (list) => Object.fromEntries(list.map((m) => [m.key, m]));

const list = L.decideMeds(meds, facts);
let d = by(list);
assert.equal(d.insulin_basal.action, 'reduce'); assert.equal(d.insulin_basal.options.hold, false); assert.equal(d.insulin_basal.needs_dose, true);
assert.equal(d.metformin.action, 'reduce'); assert.equal(d.metformin.dose_default, '500'); assert.equal(d.metformin.dose_unit, 'mg a day');
assert.equal(d.insulin_basal.dose_default, null); assert.equal(d.insulin_basal.dose_unit, 'units once daily');   // never an insulin amount
assert.equal(d.empagliflozin.action, 'continue'); assert.equal(d.linagliptin.action, 'continue');
['metformin', 'empagliflozin', 'linagliptin'].forEach((k) => { assert.equal(d[k].passages.length, 2); assert.ok(d[k].caution); });   // Chapter 16 is shown, not applied
assert.deepEqual(d.metformin.evidence, ['eGFR 19', 'Takes 1,000 mg a day', '"Her oral intake has been reduced over the past 3 days"', '"acute kidney injury on chronic kidney disease"']);
assert.ok(d.empagliflozin.evidence.includes('Has heart failure'));
assert.deepEqual(d.insulin_basal.evidence, ['eGFR 19', 'Admission glucose 4.3']); assert.equal(d.insulin_basal.caution, null);
assert.ok(!JSON.stringify(Object.assign({}, d.insulin_basal, { home_dose: '' })).match(/\b\d+\s*units/), 'no insulin amount is ever suggested');
assert.equal(by(L.decideMeds(meds, { egfr: 19 })).linagliptin.caution, null);          // nothing in the note, nothing to caution about
assert.equal(by(L.decideMeds(meds, { egfr: 50 })).metformin.action, null);              // no stored rule: the doctor chooses

assert.equal(L.signCheck(list, {}, {}).hint, 'Enter the new dose for insulin glargine.');
assert.equal(L.signCheck(list, {}, { insulin_basal: '12' }).ready, true);                                   // metformin's box holds the table's 500
assert.equal(L.signCheck(list, {}, { insulin_basal: '12', metformin: ' ' }).hint, 'Enter the new dose for metformin.');
assert.equal(L.signCheck(list, { linagliptin: 'reduce' }, { insulin_basal: '12' }).hint, 'Enter the new dose for linagliptin.');
assert.equal(L.signCheck(list, { linagliptin: 'reduce' }, { insulin_basal: '12', linagliptin: '2.5' }).ready, true);
assert.equal(L.signCheck(L.decideMeds(meds, { egfr: 50 }), {}, { insulin_basal: '12' }).hint, 'Choose what to do with 3 medicines.');

const ward = [
  { id: 'okafor', bed: '9', rank: 1, signed: true, extra_checks: ['23:30', '02:30'] },
  { id: 'gupta', bed: '4', rank: 2, signed: true, extra_checks: ['23:30', '02:30'] },
  { id: 'rossi', bed: '1', rank: 6, signed: true, extra_checks: [] },
  { id: 'draft', bed: '5', rank: 0, signed: false, extra_checks: [] }
];
let q = L.rankQueue(ward, []);
assert.deepEqual(q.rows.map((r) => r.p.id), ['okafor', 'gupta', 'rossi']);            // unsigned plans are not listed
q = L.rankQueue(ward, [{ patient: 'rossi', type: 'symptom', detail: 'shaky' }]);
assert.equal(q.rows[0].p.id, 'rossi');                                                  // a symptom raises priority
q = L.rankQueue(ward, [{ patient: 'rossi', type: 'symptom', detail: 'shaky' }, { patient: 'gupta', type: 'call' }]);
assert.equal(q.rows[0].p.id, 'gupta');                                                  // a call goes to the top
q = L.rankQueue(ward, [{ patient: 'gupta', type: 'call' }, { patient: 'gupta', type: 'ack' }, { patient: 'rossi', type: 'symptom', detail: 'confused' }]);
assert.equal(q.rows[0].p.id, 'rossi');                                                  // severe symptom outranks an answered call
q = L.rankQueue(ward, [{ patient: 'gupta', type: 'call' }, { patient: 'gupta', type: 'ack' }, { patient: 'gupta', type: 'reading', detail: '3.6' }]);
assert.equal(q.rows.find((r) => r.p.id === 'gupta').low, true); assert.equal(q.rows[0].p.id, 'okafor');
q = L.rankQueue(ward, [1, 2, 3].map(() => ({ patient: 'rossi', type: 'nurse_flag' })).concat([{ patient: 'okafor', type: 'nurse_flag' }, { patient: 'gupta', type: 'nurse_flag' }]), { nurses: 1 });
assert.ok(q.overbooked && q.overbooked.needed_minutes === 35 && q.overbooked.available_minutes === 20);
assert.equal(L.rankQueue(ward, [], { nurses: 5 }).extraChecks, 4);                      // spare staff never adds checks
console.log('logic.js: all checks passed');
