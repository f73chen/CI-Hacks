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
['metformin', 'empagliflozin', 'linagliptin'].forEach((k) => { assert.equal(d[k].passages.length, k === 'empagliflozin' ? 4 : 2); assert.ok(d[k].caution); });
assert.deepEqual(d.empagliflozin.passages.map((p) => p.source), ['Ch 13, Table 2', 'Ch 13, Figure 1', 'Ch 13, Table 1', 'Ch 16']);   // the benefit and the reasons to hold, side by side   // Chapter 16 is shown, not applied
assert.deepEqual(d.metformin.evidence, ['eGFR 19', 'Takes 1,000 mg a day', '"Her oral intake has been reduced over the past 3 days"', '"acute kidney injury on chronic kidney disease"']);
assert.ok(d.empagliflozin.evidence.includes('Has heart failure'));
assert.deepEqual(d.insulin_basal.evidence, ['eGFR 19', 'Admission glucose 4.3']); assert.equal(d.insulin_basal.caution, null);
assert.ok(!JSON.stringify(Object.assign({}, d.insulin_basal, { home_dose: '' })).match(/\b\d+\s*units/), 'no insulin amount is ever suggested');
assert.equal(by(L.decideMeds(meds, { egfr: 19 })).linagliptin.caution, null);          // nothing in the note, nothing to caution about
assert.equal(by(L.decideMeds(meds, {})).metformin.action, null);                         // eGFR unknown: no rule, the doctor chooses

// Chapter 13, Table 2, every band (checked against the table's picture)
const cell = (key, cls, egfr) => L.cellFor({ key, cls }, egfr);
assert.deepEqual([75, 60, 59, 45, 44, 30, 29, 25, 24, 20, 19, 15, 14, 3].map(L.band),
  ['60 or above', '60 or above', '45 to 59', '45 to 59', '30 to 44', '30 to 44', '25 to 29', '25 to 29', '20 to 24', '20 to 24', '15 to 19', '15 to 19', 'under 15 or dialysis', 'under 15 or dialysis']);
assert.equal(L.band(null), null);
assert.deepEqual([60, 45, 30, 25, 20, 15].map((e) => cell('metformin', 'metformin', e).limitMgPerDay), [2550, 2550, 1000, 500, 500, 500]);
assert.equal(cell('metformin', 'metformin', 10).effect, 'avoid');
assert.deepEqual([60, 30, 25, 20].map((e) => cell('empagliflozin', 'sglt2', e).limitMgPerDay), [25, 25, 10, 10]);
assert.deepEqual([19, 10].map((e) => cell('empagliflozin', 'sglt2', e).effect), ['continue', 'continue']);
assert.deepEqual([45, 30, 25, 24, 10].map((e) => cell('dapagliflozin', 'sglt2', e).effect), ['limit', 'limit', 'limit', 'continue', 'continue']);
assert.deepEqual([60, 45, 30, 29].map((e) => cell('canagliflozin', 'sglt2', e).limitMgPerDay), [300, 100, 100, undefined]);
assert.deepEqual([60, 30, 15, 10].map((e) => cell('linagliptin', 'dpp4', e).limitMgPerDay), [5, 5, 5, 5]);
assert.deepEqual([45, 30, 15].map((e) => cell('saxagliptin', 'dpp4', e).limitMgPerDay), [5, 2.5, 2.5]); assert.equal(cell('saxagliptin', 'dpp4', 10).effect, 'avoid');
assert.deepEqual([45, 30, 25, 10].map((e) => cell('sitagliptin', 'dpp4', e).limitMgPerDay), [100, 50, 25, 25]);
assert.deepEqual([60, 30, 29, 15, 10].map((e) => cell('gliclazide', 'sulfonylurea', e).effect), ['limit', 'limit', 'reduce', 'reduce', 'avoid']);
assert.deepEqual([60, 59, 10].map((e) => cell('glyburide', 'sulfonylurea', e).effect), ['limit', 'avoid', 'avoid']);
assert.equal(cell('repaglinide', 'meglitinide', 10), null);                                // the table names only sulfonylureas there
assert.deepEqual([25, 24].map((e) => cell('acarbose', 'acarbose', e).effect), ['limit', 'limited']);
assert.deepEqual([60, 45, 44, 10].map((e) => cell('insulin_basal', 'insulin_basal', e).effect), ['none', 'none', 'reduce', 'reduce']);
assert.equal(cell('insulin_other', 'insulin_other', 30).effect, 'reduce');
assert.equal(cell('made_up_drug', 'tzd', 30), null);
const one = (m, egfr) => L.decideMeds([m], { egfr })[0];
d = one(meds[1], 50); assert.equal(d.action, 'continue'); assert.equal(d.dose_limit, 'at most 2550 mg a day');
d = one(meds[1], 35); assert.equal(d.action, 'continue');                                   // 1,000 a day is exactly the limit at 30 to 44
d = one(meds[1], 10); assert.equal(d.action, 'hold');
d = one(Object.assign({}, meds[2], { home_dose: '25 mg once daily', daily_mg: 25 }), 22); assert.equal(d.action, 'reduce'); assert.equal(d.dose_default, '10');
d = one(meds[2], 22); assert.equal(d.action, 'continue');
d = one({ key: 'gliclazide', drug: 'Gliclazide', cls: 'sulfonylurea', home_dose: '80 mg twice daily', daily_mg: 160 }, 22);
assert.equal(d.action, 'reduce'); assert.equal(d.dose_default, null); assert.equal(d.status_text, 'The rule suggests reduce. You set the dose.');
d = one({ key: 'acarbose', drug: 'Acarbose', cls: 'acarbose', home_dose: '50 mg three times daily', daily_mg: 150 }, 22);
assert.equal(d.action, null); assert.equal(d.status_text, 'Limited data at this kidney level. Your choice.');
d = one(meds[0], 50); assert.equal(d.action, 'continue'); assert.equal(d.options.hold, false);
d = by(list);

assert.equal(L.signCheck(list, {}, {}).hint, 'Enter the new dose for insulin glargine.');
assert.equal(L.signCheck(list, {}, { insulin_basal: '12' }).ready, true);                                   // metformin's box holds the table's 500
assert.equal(L.signCheck(list, {}, { insulin_basal: '12', metformin: ' ' }).hint, 'Enter the new dose for metformin.');
assert.equal(L.signCheck(list, { linagliptin: 'reduce' }, { insulin_basal: '12' }).hint, 'Enter the new dose for linagliptin.');
assert.equal(L.signCheck(list, { linagliptin: 'reduce' }, { insulin_basal: '12', linagliptin: '2.5' }).ready, true);
assert.equal(L.signCheck(L.decideMeds(meds, {}), {}, { insulin_basal: '12' }).hint, 'Choose what to do with 3 medicines.');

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

// the cut-off: at or above it is "high"
assert.equal(L.tierFor(0.05), 'high'); assert.equal(L.tierFor(0.0588), 'high'); assert.equal(L.tierFor(0.0499), 'routine');
assert.equal(L.tierFor(null), 'routine'); assert.equal(L.tierFor(undefined), 'routine'); assert.equal(L.tierFor(''), 'routine');
assert.equal(L.tierFor(0.08, 0.1), 'routine'); assert.equal(L.tierFor(0.1, 0.1), 'high');
// the cap: never more than MAX_EXTRA_CHECKS_PER_NIGHT extra checks for one patient
assert.equal(L.CONFIG.EXTRA_CHECK_CUTOFF, 0.05); assert.equal(L.CONFIG.MAX_EXTRA_CHECKS_PER_NIGHT, 2);
assert.deepEqual(L.extraChecksFor('high', true), ['23:30', '02:30']);
assert.deepEqual(L.extraChecksFor('high', true, ['21:00', '23:30', '02:30', '05:00']), ['21:00', '23:30']);
assert.deepEqual(L.extraChecksFor('high', true, ['21:00', '23:30', '02:30'], 1), ['21:00']);
assert.deepEqual(L.extraChecksFor('high', false), []);                                   // the doctor unticked them
assert.deepEqual(L.extraChecksFor('routine', true), []);                                 // below the cut-off: none
const many = ward.map((p) => p.id === 'okafor' ? Object.assign({}, p, { extra_checks: ['21:00', '23:30', '02:30', '05:00'] }) : p);
q = L.rankQueue(many, []);
assert.deepEqual(q.rows.find((r) => r.p.id === 'okafor').p.extra_checks, ['21:00', '23:30']); assert.equal(q.extraChecks, 4);
assert.equal(L.rankQueue(many, [], { maxExtraChecks: 1 }).extraChecks, 2);
assert.equal(many.find((p) => p.id === 'okafor').extra_checks.length, 4);                // the plan itself is not changed
console.log('logic.js: all checks passed');
