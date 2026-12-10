"""Fake heart and diabetes tables, fake model data, and switches that plant each leak.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. It gives every module the same invented data to
test against, with switches that plant each leak the leakage checks look for.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * The heart files follow the GEMINI Data Overview: eight tables per partition, labels
    for train and validation only, and IDs that must stay text (pending HDN check).
  * Heart times are text in one ISO 8601 format with a Z suffix. The real format is a
    guess until explore's parse check runs (pending HDN check).
  * Some heart encounter_num values repeat across partitions. The overview's rule to join
    within a partition suggests they can (pending HDN check).
  * The diabetes files follow the public GIM docs: hours since admission, negative times
    from before the ward, no unit column in the raw numeric table, and patients who
    repeat across partitions (pending HDN check).
  * No diabetes label is defined yet, so fake_labels.fake_label stands in for one
    (pending kickoff docs).

Open choices (settings with no default, in config.py):
  * None. fake_settings(track) returns the settings that describe this fake data, for
    tests and dry runs: with config.temporary(**fake_settings("heart")): ...

Every value is invented: test names, categories, codes, sentences, and numbers. None is
copied from the GEMINI or GIM documentation, which this code uses for names and
structure only.

Generators:
    make_heart(seed=None, sizes=None, leaks=(), unparseable_times=0)   -> FakeDataset
    make_diabetes(seed=None, sizes=None, leaks=())                     -> FakeDataset
    make_model_data(track, seed=None, n=400, leaks=())                 -> FakeModelData
    leaky_folds(groups, n_folds=5, seed=None)   fold numbers that split groups across folds
    prefitted_pipeline(X, y)                    preprocessing and a model fitted on every row
    fake_settings(track)                        settings that describe the fake data

FakeDataset.tables maps each table name to a DataFrame shaped the way a loader using
config.read_csv_options() returns it: every partition stacked, a "partition" column
first, IDs as text, and times as text. FakeDataset.files holds the CSV text each table
came from, keyed by (partition, table). FakeDataset.partition("train") gives one
partition's tables without the partition column.

FakeModelData holds a ready-made feature matrix, so modules that need features don't
have to wait for windows.py and features.py. X has one row per heart encounter or per
diabetes prediction point, for the train and validation partitions only. schema has
one dict per feature with config.FEATURE_SCHEMA_FIELDS.

Leak switches, each planted only when asked for and described in .planted (names and
counts only):
    outside_window        rows timed outside the window whose values track the label
    patient_overlap       duplicated patients, plus .leaky_folds that split them (model data)
    outcome_column        an outcome column that tracks the label, as a feature source
    label_term            a label term among category values or feature levels
    label_proxy           a feature that nearly copies the label
    site_shortcut         one hospital with a far higher event rate (heart)
    prefit_preprocessing  .prefitted_pipeline, fitted on every row (model data)
"""
from __future__ import annotations

import copy
import io
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from stage1 import config

LEAKS = ("outside_window", "patient_overlap", "outcome_column", "label_term", "label_proxy",
         "site_shortcut", "prefit_preprocessing")
HEART_LEAKS = ("outside_window", "outcome_column", "label_term", "label_proxy", "site_shortcut")
DIABETES_LEAKS = ("outside_window", "outcome_column", "label_proxy")
MODEL_LEAKS = ("patient_overlap", "outcome_column", "label_term", "label_proxy", "site_shortcut",
               "prefit_preprocessing")
DEFAULT_SIZES = {"train": 300, "validation": 100, "test": 100}
TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"      # how fake heart times are written (ISO 8601, UTC)
BAD_TIME = "31/02/2031 25:61"           # an impossible time, for the unparseable_times switch
FAKE_DIABETES_LABEL_TERM = "fakelabel"  # stands in for a diabetes label term

_START = pd.Timestamp("2031-01-01", tz="UTC")   # an obviously invented year
_COMORBIDITIES = ("hypertension", "diabetes", "kidney disease", "lung disease", "smoker", "high cholesterol")
_REASONS = ("chest pain", "shortness of breath", "dizziness", "weakness", "fever", "fall", "palpitations")
_SYMPTOMS = ("chest pain", "shortness of breath", "nausea", "sweating", "palpitations", "dizziness",
             "cough", "back pain", "fatigue")
_MODALITIES = ("xray", "ct", "ultrasound", "echo")
_ECG_LEVELS = {
    "rhythm": ("sinus", "atrial fibrillation", "other"),
    "st_segment": ("normal", "elevation", "depression"),
    "t_wave": ("normal", "inverted", "flattened"),
    "q_wave": ("absent", "present"),
    "affected_region": ("none", "anterior", "inferior", "lateral"),
    "conduction_abnormality": ("none", "left bundle branch block", "right bundle branch block"),
}
_TROPONIN = {1: "troponin I hs", 2: "troponin I hs", 3: "troponin I hs", 4: "troponin T hs", 5: "troponin T hs"}
_DIABETES_VARIABLES = ("lab_glucose", "lab_creatinine", "lab_sodium", "lab_potassium", "vital_pulse",
                       "vital_temperature")
_DIABETES_UNITS = {"lab_glucose": "mmol/L", "lab_creatinine": "umol/L", "lab_sodium": "mmol/L",
                   "lab_potassium": "mmol/L", "vital_pulse": "beats/min", "vital_temperature": "C"}
_ORDERS = ("img_fake_xray", "img_fake_ct", "consult_fake_a", "diet_fake_a", "resp_fake_oxygen")
_AHFS = ("F1:01.01", "F1:01.02", "F2:01.01", "F3:01.01")
_SERVICES = ("svc_a", "svc_b", "svc_c")
_UNITS = ("unit_a", "unit_b", "unit_c")
_LOCATIONS = ("loc_a", "loc_b")


@dataclass
class FakeDataset:
    track: str
    tables: dict
    files: dict
    planted: dict = field(default_factory=dict)

    def partition(self, name):
        """One partition's tables, without the partition column, like separate files."""
        out = {}
        for table, frame in self.tables.items():
            part = frame[frame[config.PARTITION_COLUMN] == name]
            if len(part):
                out[table] = part.drop(columns=config.PARTITION_COLUMN).reset_index(drop=True)
        return out


@dataclass
class FakeModelData:
    track: str
    X: pd.DataFrame
    y: pd.Series
    groups: pd.Series
    partition: pd.Series
    hospital: Any
    schema: list
    planted: dict = field(default_factory=dict)
    prefitted_pipeline: Any = None
    leaky_folds: Any = None


# ---- heart ----------------------------------------------------------------------------

def make_heart(seed=None, sizes=None, leaks=(), unparseable_times=0):
    """Fake heart tables for train, validation, and test, as files and as loaded tables.

    sizes: encounters per partition (default DEFAULT_SIZES). leaks: any of HEART_LEAKS.
    unparseable_times: how many labs collection times to replace with BAD_TIME.
    """
    leaks = _leak_set(leaks, HEART_LEAKS, "make_heart")
    sizes = _sizes(sizes)
    rng = config.rng("fake_heart", seed)
    ids = _heart_ids(rng, sizes)
    counters = {"lab": int(rng.integers(0, 10**6)), "order": int(rng.integers(0, 10**6))}
    planted = {}
    raw = {p: _heart_partition(rng, p, ids[p], leaks, planted, counters) for p in config.PARTITIONS}
    if unparseable_times:
        _plant_bad_times(rng, raw, int(unparseable_times), planted)
    files = {(p, table): frame.to_csv(index=False) for p in config.PARTITIONS for table, frame in raw[p].items()}
    return FakeDataset("heart", _load("heart", files), files, planted)


def _heart_ids(rng, sizes):
    total = sum(sizes.values())
    if total > 100_000:
        raise ValueError("Fake heart data is limited to 100,000 encounters.")
    numbers = rng.choice(200_000, size=total, replace=False)
    ids, start = {}, 0
    for p in config.PARTITIONS:
        ids[p] = [f"{x:06d}" for x in numbers[start:start + sizes[p]]]
        start += sizes[p]
    reuse = max(1, sizes["train"] // 20) if sizes["train"] else 0
    for p in ("validation", "test"):
        k = min(reuse, sizes[p], sizes["train"])
        for j, r in enumerate(rng.choice(sizes["train"], size=k, replace=False) if k else []):
            ids[p][j] = ids["train"][int(r)]   # the same number, a different encounter
    return ids


def _heart_partition(rng, partition, enc_ids, leaks, planted, counters):
    n = len(enc_ids)
    hospital = rng.integers(1, 6, size=n)
    age = np.clip(np.round(rng.normal(64, 15, size=n)), 18, 99).astype(int)
    sex = rng.choice(np.array(["F", "M"]), size=n)
    quintile = rng.integers(1, 6, size=n).astype(object)
    quintile[rng.random(n) < 0.08] = "NA"
    presentation = _START + pd.to_timedelta(np.floor(rng.uniform(0, 364 * 24 * 60, size=n)), unit="min")
    logit = -1.5 + 0.03 * (age - 64) + 0.4 * (sex == "M")
    if "site_shortcut" in leaks:
        logit = logit + np.where(hospital == 1, 3.0, -0.8)
        planted["site_shortcut"] = {"column": "hospital_num", "hospital": 1}
    label = (rng.random(n) < _sigmoid(logit)).astype(int)

    encounters = pd.DataFrame({"encounter_num": enc_ids, "hospital_num": hospital,
                               "presentation_time": presentation.strftime(TIME_FORMAT), "age": age,
                               "sex": sex, "income_quintile": quintile})
    if "outcome_column" in leaks:
        encounters["label"] = label
        planted["outcome_column"] = {"table": "encounters", "column": "label"}
    comorbidities, labs, vitals, imaging, ecg, reasons, notes = [], [], [], [], [], [], []
    counts = {"labs_after": 0, "labs_before": 0, "vitals_before": 0, "nstemi_reasons": 0, "proxy_rows": 0}
    for i in range(n):
        enc, t0, h, y = enc_ids[i], presentation[i], int(hospital[i]), int(label[i])
        for name in rng.choice(_COMORBIDITIES, size=min(int(rng.poisson(1.0)), 3), replace=False):
            comorbidities.append((enc, name))
        _heart_labs(rng, labs, counters, enc, t0, h, y, leaks, counts)
        _heart_vitals(rng, vitals, enc, t0, h, y, leaks, counts)
        for _ in range(min(int(rng.poisson(0.5 + 0.7 * y)), 3)):
            counters["order"] += 1
            imaging.append((enc, f"{counters['order']:08d}", rng.choice(_MODALITIES),
                            _at(t0, rng.uniform(0.1, 5.9))))
        if rng.random() < 0.85:
            st = rng.choice(_ECG_LEVELS["st_segment"], p=[0.45, 0.35, 0.2] if y else [0.86, 0.04, 0.1])
            ecg.append((enc, _at(t0, rng.uniform(0.05, 3.0)), rng.choice(_ECG_LEVELS["rhythm"]), st,
                        rng.choice(_ECG_LEVELS["t_wave"]), rng.choice(_ECG_LEVELS["q_wave"]),
                        rng.choice(_ECG_LEVELS["affected_region"]),
                        rng.choice(_ECG_LEVELS["conduction_abnormality"])))
        weights = np.array([3.0 if y else 1.0] + [1.0] * (len(_REASONS) - 1))
        chosen = list(rng.choice(_REASONS, size=int(rng.integers(1, 3)), replace=False, p=weights / weights.sum()))
        planted_term = "label_term" in leaks and y == 1 and rng.random() < 0.6
        if planted_term:
            chosen.append("NSTEMI")
            counts["nstemi_reasons"] += 1
        reasons.extend((enc, r) for r in chosen)
        if rng.random() < 0.95:
            notes.append((enc, _note(rng, y, planted_term)))
    if "outside_window" in leaks:
        add = planted.setdefault("outside_window", {"labs_after": 0, "labs_before": 0, "vitals_before": 0})
        for key in add:
            add[key] += counts[key]
    if "label_term" in leaks:
        term = planted.setdefault("label_term", {"table": "admission_reasons", "column": "admission_reason",
                                                 "value": "NSTEMI", "rows": 0})
        term["rows"] += counts["nstemi_reasons"]
    if "label_proxy" in leaks:
        proxy = planted.setdefault("label_proxy", {"table": "labs", "test_name": "proxy_marker", "rows": 0})
        proxy["rows"] += counts["proxy_rows"]

    tables = {
        "encounters": encounters,
        "comorbidities": pd.DataFrame(comorbidities, columns=["encounter_num", "comorbidity"]),
        "labs": pd.DataFrame(labs, columns=list(config.info("HEART_SCHEMA").default["labs"]["columns"])),
        "vitals": pd.DataFrame(vitals, columns=list(config.info("HEART_SCHEMA").default["vitals"]["columns"])),
        "imaging": pd.DataFrame(imaging, columns=list(config.info("HEART_SCHEMA").default["imaging"]["columns"])),
        "ecg": pd.DataFrame(ecg, columns=list(config.info("HEART_SCHEMA").default["ecg"]["columns"])),
        "admission_reasons": pd.DataFrame(reasons, columns=["encounter_num", "admission_reason"]),
        "presenting_complaint": pd.DataFrame(notes, columns=["encounter_num", "complaint_text"]),
    }
    if partition != "test":
        tables["labels"] = pd.DataFrame({"encounter_num": enc_ids, "label": label})
    return tables


def _heart_labs(rng, rows, counters, enc, t0, hospital, y, leaks, counts):
    def add(test, value, unit, hours, lag_hours=None):
        counters["lab"] += 1
        collected = t0 + pd.Timedelta(seconds=round(hours * 3600))
        lag = rng.uniform(0.25, 2.0) if lag_hours is None else lag_hours
        result = "" if rng.random() < 0.06 else _fmt(collected + pd.Timedelta(seconds=round(lag * 3600)))
        rows.append((enc, f"{counters['lab']:08d}", test, value, unit, _fmt(collected), result))

    base = rng.lognormal(np.log(120.0 if y else 8.0), 0.8 if y else 0.7)
    for j, hours in enumerate(np.sort(rng.uniform(0.1, 5.9, size=int(rng.integers(1, 4))))):
        value = base * (1.0 + 0.6 * j) if y else base * rng.uniform(0.8, 1.2)
        add(_TROPONIN[hospital], round(float(value), 1), "ng/L", hours)
    creatinine = rng.normal(85.0, 22.0) + (8.0 if y else 0.0)
    if hospital == 3:
        add("creatinine", round(float(creatinine) / 88.4, 2), "mg/dL", rng.uniform(0.1, 5.9))
    else:
        add("creatinine", round(float(creatinine)), "umol/L", rng.uniform(0.1, 5.9))
    add("hemoglobin", round(float(rng.normal(135.0, 18.0))), "g/L", rng.uniform(0.1, 5.9))
    add("potassium", round(float(rng.normal(4.2, 0.5)), 1), "mmol/L", rng.uniform(0.1, 5.9))
    if rng.random() < 0.7:
        glucose = rng.lognormal(np.log(6.5), 0.25)
        if hospital == 5:
            add("glucose", round(float(glucose) * 18.0), "mg/dL", rng.uniform(0.1, 5.9))
        else:
            add("glucose", round(float(glucose), 1), "mmol/L", rng.uniform(0.1, 5.9))
    if "label_proxy" in leaks:
        add("proxy_marker", round(float(10.0 * y + rng.normal(0.0, 1.0)), 2), "units", rng.uniform(0.1, 5.9))
        counts["proxy_rows"] += 1
    if "outside_window" in leaks and (y or rng.random() < 0.3):
        value = round(float(5000.0 + rng.normal(0, 200)) if y else float(rng.uniform(3, 6)), 1)
        add(_TROPONIN[hospital], value, "ng/L", rng.uniform(6.5, 10.0))
        add(_TROPONIN[hospital], value, "ng/L", rng.uniform(-4.0, -2.5), lag_hours=rng.uniform(0.25, 1.5))
        counts["labs_after"] += 1
        counts["labs_before"] += 1


def _heart_vitals(rng, rows, enc, t0, hospital, y, leaks, counts):
    minutes = np.sort(rng.choice(np.arange(5, 355), size=int(rng.integers(1, 4)), replace=False))
    for m in minutes:
        when = _fmt(t0 + pd.Timedelta(minutes=int(m)))
        temperature = rng.normal(36.9, 0.5)
        rows.extend([
            (enc, when, "heart_rate", round(float(rng.normal(85 + 10 * y, 14))), "beats/min"),
            (enc, when, "systolic_bp", round(float(rng.normal(132 - 4 * y, 20))), "mmHg"),
            (enc, when, "resp_rate", round(float(rng.normal(18 + 2 * y, 3))), "breaths/min"),
            (enc, when, "spo2", round(float(min(100.0, rng.normal(96 - y, 2)))), "%"),
            (enc, when, "temperature", round(float(temperature * 9 / 5 + 32), 1) if hospital == 2
             else round(float(temperature), 1), "F" if hospital == 2 else "C"),
        ])
    if "outside_window" in leaks and (y or rng.random() < 0.3):
        value = round(float(rng.normal(125, 5))) if y else round(float(rng.normal(70, 5)))
        rows.append((enc, _fmt(t0 - pd.Timedelta(hours=2)), "heart_rate", value, "beats/min"))
        counts["vitals_before"] += 1


def _note(rng, y, planted_term):
    weights = np.array([4.0 if y and s in ("chest pain", "sweating") else 1.0 for s in _SYMPTOMS])
    present = list(rng.choice(_SYMPTOMS, size=int(rng.integers(1, 4)), replace=False, p=weights / weights.sum()))
    others = [s for s in _SYMPTOMS if s not in present]
    negated = list(rng.choice(others, size=int(rng.integers(0, 3)), replace=False))
    sentences = ["Presents with " + " and ".join(present) + "."]
    sentences += [f"{rng.choice(['Denies', 'No'])} {s}." for s in negated]
    if rng.random() < 0.4:
        sentences.append(f"History of {rng.choice(_COMORBIDITIES)}.")
    if rng.random() < 0.05:
        sentences.append("History of MI.")
    if planted_term:
        sentences.append("Concern for NSTEMI.")
    return " ".join(sentences)


def _plant_bad_times(rng, raw, k, planted):
    frames = [raw[p]["labs"] for p in config.PARTITIONS if len(raw[p]["labs"])]
    total = sum(len(f) for f in frames)
    if k > total:
        raise ValueError("unparseable_times is larger than the number of fake lab rows.")
    chosen = set(rng.choice(total, size=k, replace=False).tolist())
    offset = 0
    for frame in frames:
        rows = [i - offset for i in chosen if offset <= i < offset + len(frame)]
        frame.loc[frame.index[rows], "collection_time"] = BAD_TIME
        offset += len(frame)
    planted["unparseable_times"] = {"table": "labs", "column": "collection_time", "rows": k}


# ---- diabetes -------------------------------------------------------------------------

def make_diabetes(seed=None, sizes=None, leaks=()):
    """Fake GIM-style tables: encounters, raw numeric values, orders, medications, and fake labels.

    sizes: encounters per partition (default DEFAULT_SIZES). leaks: any of DIABETES_LEAKS.
    """
    leaks = _leak_set(leaks, DIABETES_LEAKS, "make_diabetes")
    sizes = _sizes(sizes)
    rng = config.rng("fake_diabetes", seed)
    total = sum(sizes.values())
    if total > 100_000:
        raise ValueError("Fake diabetes data is limited to 100,000 encounters.")
    n_patients = max(2, int(total * 0.7))
    patients = [f"{x:07d}" for x in rng.choice(2_000_000, size=n_patients, replace=False)]
    encounters = [f"{x:06d}" for x in rng.choice(400_000, size=total, replace=False)]
    owner = rng.integers(0, n_patients, size=total)
    if sizes["train"] >= 2:
        owner[1] = owner[0]                  # one patient twice within train
    if sizes["train"] >= 1 and sizes["validation"] >= 1:
        owner[sizes["train"]] = owner[0]     # and again in validation
    planted, files, start = {}, {}, 0
    for p in config.PARTITIONS:
        idx = range(start, start + sizes[p])
        start += sizes[p]
        raw = _diabetes_partition(rng, p, [encounters[i] for i in idx], [patients[owner[i]] for i in idx],
                                  leaks, planted)
        for table, frame in raw.items():
            files[(p, table)] = frame.to_csv(index=False)
    return FakeDataset("diabetes", _load("diabetes", files), files, planted)


def _diabetes_partition(rng, partition, encs, patients, leaks, planted):
    n = len(encs)
    age = rng.choice(np.arange(20, 100, 5), size=n)
    gender = rng.integers(0, 2, size=n)
    level = rng.lognormal(np.log(7.0), 0.3, size=n)   # each encounter's typical glucose, invented
    label = (rng.random(n) < _sigmoid(-1.7 + 0.6 * (level - 7.0) + 0.01 * (age - 60))).astype(int)
    if "outcome_column" in leaks:
        death = (label * (rng.random(n) < 0.6)).astype(int)
        outcome_all = label.copy()
        planted["outcome_column"] = {"table": "encounters", "columns": ["death", "OUTCOME_ALL"]}
    else:
        death = (rng.random(n) < 0.05).astype(int)
        outcome_all = (rng.random(n) < 0.15).astype(int)
    encounters = pd.DataFrame({
        "ENCOUNTER_NUM": encs,
        "SERVICE_FROM_DK": rng.choice(np.array(["001", "002", "003", "004"]), size=n),
        "FROM_SERVICE": rng.choice(_SERVICES, size=n),
        "FROM_SERVICE_CD": rng.choice(np.array(["01", "02", "03"]), size=n),
        "FROM_UNIT": rng.choice(_UNITS, size=n),
        "FROM_LOCATION_SERVICE": rng.choice(_LOCATIONS, size=n),
        "PATIENT_DK": patients,
        "ADT_DISCHARGE": rng.choice(np.array(["disposition_a", "disposition_b", "disposition_c"]), size=n),
        "ICD_10": rng.choice(np.array(["ZZ1.0", "ZZ2.0", "ZZ3.0"]), size=n),
        "MRP_DIAGNOSIS": rng.choice(np.array(["diagnosis_a", "diagnosis_b", "diagnosis_c"]), size=n),
        "age": age,
        "gender": gender,
        "pre_gim_icu": (rng.random(n) < 0.08).astype(int),
        "post_gim_icu": (rng.random(n) < 0.06).astype(int),
        "death": death,
        "palliative_transfer": (rng.random(n) < 0.04).astype(int),
        "OUTCOME_TYPE": rng.integers(0, 5, size=n),
        "OUTCOME_ALL": outcome_all,
        "gim_to_outcome": np.round(rng.uniform(0.5, 20.0, size=n), 1),
        "ccc": (rng.random(n) < 0.05).astype(int),
        "outcome_no_ccc": rng.integers(0, 5, size=n),
        "time_to_event": np.round(rng.uniform(5.0, 480.0, size=n), 1),
    })
    numeric, orders, meds = [], [], []
    late = proxy = 0
    for i in range(n):
        m = int(rng.integers(10, 31))
        hours = rng.uniform(-12.0, 96.0, size=m)
        if i == 0:
            hours[0] = -float(rng.uniform(0.5, 12.0))   # at least one negative time per partition
        for t, variable in zip(hours, rng.choice(_DIABETES_VARIABLES, size=m)):
            numeric.append((encs[i], variable, round(float(t), 2), _diabetes_value(rng, variable, level[i])))
        if "label_proxy" in leaks:
            numeric.append((encs[i], "lab_proxy_marker", round(float(rng.uniform(0.0, 24.0)), 2),
                            round(float(10.0 * label[i] + rng.normal(0.0, 1.0)), 2)))
            proxy += 1
        if "outside_window" in leaks:
            numeric.append((encs[i], "lab_late_marker", round(float(rng.uniform(72.0, 120.0)), 2),
                            round(float((20.0 if label[i] else 5.0) + rng.normal(0.0, 1.0)), 2)))
            late += 1
        for _ in range(int(rng.poisson(2.0 + label[i]))):
            name = rng.choice(_ORDERS)
            start = float(rng.uniform(-6.0, 96.0))
            end = "" if rng.random() < 0.1 else round(start + float(rng.uniform(1.0, 72.0)), 2)
            orders.append((encs[i], name, name.split("_")[0], round(start, 2), end))
        for _ in range(int(rng.poisson(4.0))):
            meds.append((encs[i], rng.choice(_AHFS), round(float(rng.uniform(-2.0, 96.0)), 2)))
    if "label_proxy" in leaks:
        entry = planted.setdefault("label_proxy", {"table": "numeric_variables", "variable": "lab_proxy_marker",
                                                   "rows": 0})
        entry["rows"] += proxy
    if "outside_window" in leaks:
        entry = planted.setdefault("outside_window", {"table": "numeric_variables", "variable": "lab_late_marker",
                                                      "earliest_hour": 72.0, "rows": 0})
        entry["rows"] += late
    schema = config.info("DIABETES_SCHEMA").default   # the schema as defined, not as edited at run time
    tables = {
        "encounters": encounters,
        "numeric_variables": pd.DataFrame(numeric, columns=list(schema["numeric_variables"]["columns"])),
        "clinical_orders": pd.DataFrame(orders, columns=list(schema["clinical_orders"]["columns"])),
        "medication_admin": pd.DataFrame(meds, columns=list(schema["medication_admin"]["columns"])),
    }
    if partition != "test":
        tables["fake_labels"] = pd.DataFrame({"ENCOUNTER_NUM": encs, "fake_label": label})
    return tables


def _diabetes_value(rng, variable, level):
    if variable == "lab_glucose":
        return round(float(rng.lognormal(np.log(level), 0.15)), 1)
    centre, spread, digits = {"lab_creatinine": (90.0, 25.0, 0), "lab_sodium": (138.0, 3.0, 0),
                              "lab_potassium": (4.2, 0.5, 1), "vital_pulse": (85.0, 15.0, 0),
                              "vital_temperature": (36.9, 0.5, 1)}[variable]
    return round(float(rng.normal(centre, spread)), digits)


# ---- model data -----------------------------------------------------------------------

def make_model_data(track, seed=None, n=400, leaks=()):
    """A fake feature matrix with labels, groups, partitions, and a feature schema.

    track: "heart" or "diabetes". n: rows before any planted duplicates. leaks: any of
    MODEL_LEAKS. Rows are in the train and validation partitions only.
    """
    chosen = config.track_name(track)
    leaks = _leak_set(leaks, MODEL_LEAKS, "make_model_data")
    if "patient_overlap" in leaks and chosen == "heart":
        raise ValueError("patient_overlap needs patient IDs, which the heart data doesn't have. Use diabetes.")
    if "site_shortcut" in leaks and chosen == "diabetes":
        raise ValueError("site_shortcut needs several hospitals, and GIM is one hospital. Use heart.")
    rng = config.rng(f"fake_model_{chosen}", seed)
    data = _heart_model(rng, int(n), leaks) if chosen == "heart" else _diabetes_model(rng, int(n), leaks, seed)
    if "prefit_preprocessing" in leaks:
        data.prefitted_pipeline = prefitted_pipeline(data.X, data.y)
        data.planted["prefit_preprocessing"] = {"fitted_rows": len(data.X),
                                                "partitions": sorted(set(data.partition))}
    return data


def _heart_model(rng, n, leaks):
    partition = np.where(rng.random(n) < 0.75, "train", "validation")
    ids = [f"{x:06d}" for x in rng.choice(200_000, size=n, replace=False)]
    for a, b in zip(np.flatnonzero(partition == "train")[:3], np.flatnonzero(partition == "validation")[:3]):
        ids[b] = ids[a]   # the same number in two partitions, two different encounters
    hospital = rng.integers(1, 6, size=n)
    age = np.clip(np.round(rng.normal(64, 15, size=n)), 18, 99)
    male = rng.integers(0, 2, size=n).astype(float)
    logit = -1.5 + 0.03 * (age - 64) + 0.4 * male
    planted = {}
    if "site_shortcut" in leaks:
        logit = logit + np.where(hospital == 1, 3.0, -0.8)
        planted["site_shortcut"] = {"column": "hospital_num", "hospital": 1}
    y = (rng.random(n) < _sigmoid(logit)).astype(int)
    features = {
        "age": age,
        "sex_male": male,
        "income_quintile": np.where(rng.random(n) < 0.08, np.nan, rng.integers(1, 6, size=n)),
        "troponin_max": np.round(rng.lognormal(np.where(y == 1, np.log(60.0), np.log(10.0)), 0.9), 1),
        "troponin_change": np.where(rng.random(n) < 0.4, np.nan,
                                    np.where(y == 1, rng.lognormal(np.log(60.0), 0.7, size=n), rng.normal(0, 3, size=n))),
        "heart_rate_mean": np.round(rng.normal(85 + 10 * y, 14), 1),
        "creatinine_last": np.where(rng.random(n) < 0.1, np.nan, np.round(rng.normal(85 + 8 * y, 22))),
        "st_elevation": np.where(rng.random(n) < 0.15, np.nan, (rng.random(n) < np.where(y == 1, 0.35, 0.04)) * 1.0),
        "concept_chest_pain": (rng.random(n) < np.where(y == 1, 0.8, 0.35)) * 1.0,
        "lab_count": rng.poisson(5 + 2 * y).astype(float),
        "imaging_count": rng.poisson(0.5 + 0.7 * y).astype(float),
    }
    specs = [
        ("age", "years", "measured", "encounters", "age", None, None, True),
        ("sex_male", "0/1", "measured", "encounters", "sex", None, "M", True),
        ("income_quintile", "quintile", "measured", "encounters", "income_quintile", None, None, False),
        ("troponin_max", "ng/L", "measured", "labs", "value", "troponin", None, True),
        ("troponin_change", "ng/L", "measured", "labs", "value", "troponin", None, False),
        ("heart_rate_mean", "beats/min", "measured", "vitals", "value", "heart_rate", None, True),
        ("creatinine_last", "umol/L", "measured", "labs", "value", "creatinine", None, True),
        ("st_elevation", "0/1", "measured", "ecg", "st_segment", None, "elevation", True),
        ("concept_chest_pain", "0/1", "note_concept", "presenting_complaint", "complaint_text", None,
         "chest pain", True),
        ("lab_count", "count", "care_process", "labs", "lab_id", None, None, False),
        ("imaging_count", "count", "care_process", "imaging", "order_id", None, None, False),
    ]
    if "outcome_column" in leaks:
        features["label_copy"] = np.where(rng.random(n) < 0.03, 1 - y, y).astype(float)
        specs.append(("label_copy", "0/1", "measured", "labels", "label", None, None, False))
        planted["outcome_column"] = {"feature": "label_copy", "source_column": "label"}
    if "label_term" in leaks:
        features["admission_reason_nstemi"] = ((y == 1) & (rng.random(n) < 0.6)) * 1.0
        specs.append(("admission_reason_nstemi", "0/1", "measured", "admission_reasons", "admission_reason",
                      None, "NSTEMI", True))
        planted["label_term"] = {"feature": "admission_reason_nstemi", "level": "NSTEMI"}
    if "label_proxy" in leaks:
        features["proxy_marker_last"] = np.round(10.0 * y + rng.normal(0.0, 1.0, size=n), 2)
        specs.append(("proxy_marker_last", "units", "measured", "labs", "value", "proxy_marker", None, False))
        planted["label_proxy"] = {"feature": "proxy_marker_last"}
    X = pd.DataFrame(features)
    return FakeModelData("heart", X, pd.Series(y, name="label"), pd.Series(ids, name="encounter_num"),
                         pd.Series(partition, name=config.PARTITION_COLUMN),
                         pd.Series(hospital, name="hospital_num"), _schema(specs), planted)


def _diabetes_model(rng, n, leaks, seed):
    n_patients = max(2, int(n * 0.6))
    patients = np.array([f"{x:07d}" for x in rng.choice(2_000_000, size=n_patients, replace=False)])
    groups = patients[rng.integers(0, n_patients, size=n)]
    partition = np.where(rng.random(n) < 0.75, "train", "validation")
    age = rng.choice(np.arange(20, 100, 5), size=n).astype(float)
    gender = rng.integers(0, 2, size=n).astype(float)
    level = rng.lognormal(np.log(7.0), 0.3, size=n)
    y = (rng.random(n) < _sigmoid(-1.7 + 0.6 * (level - 7.0) + 0.01 * (age - 60))).astype(int)
    features = {
        "age": age,
        "gender": gender,
        "glucose_mean": np.round(level + rng.normal(0, 0.4, size=n), 2),
        "glucose_last": np.round(level * rng.lognormal(0, 0.1, size=n), 2),
        "creatinine_last": np.where(rng.random(n) < 0.15, np.nan, np.round(rng.normal(90 + 10 * y, 25))),
        "pulse_mean": np.round(rng.normal(85 + 6 * y, 12), 1),
        "order_count": rng.poisson(2 + y).astype(float),
        "med_count": rng.poisson(4 + y).astype(float),
    }
    specs = [
        ("age", "years", "measured", "encounters", "age", None, None, True),
        ("gender", "0/1", "measured", "encounters", "gender", None, None, True),
        ("glucose_mean", "mmol/L", "measured", "numeric_variables", "numeric_value", "lab_glucose", None, False),
        ("glucose_last", "mmol/L", "measured", "numeric_variables", "numeric_value", "lab_glucose", None, True),
        ("creatinine_last", "umol/L", "measured", "numeric_variables", "numeric_value", "lab_creatinine", None, True),
        ("pulse_mean", "beats/min", "measured", "numeric_variables", "numeric_value", "vital_pulse", None, True),
        ("order_count", "count", "care_process", "clinical_orders", "order_name", None, None, False),
        ("med_count", "count", "care_process", "medication_admin", "AHFS_CODE", None, None, False),
    ]
    planted = {}
    if "outcome_column" in leaks:
        features["death"] = ((y == 1) & (rng.random(n) < 0.9) | (rng.random(n) < 0.02)) * 1.0
        specs.append(("death", "0/1", "measured", "encounters", "death", None, None, False))
        planted["outcome_column"] = {"feature": "death", "source_column": "death"}
    if "label_term" in leaks:
        features["order_fakelabel"] = ((y == 1) & (rng.random(n) < 0.6)) * 1.0
        specs.append(("order_fakelabel", "0/1", "care_process", "clinical_orders", "order_name", None,
                      FAKE_DIABETES_LABEL_TERM, False))
        planted["label_term"] = {"feature": "order_fakelabel", "level": FAKE_DIABETES_LABEL_TERM}
    if "label_proxy" in leaks:
        features["lab_proxy_marker_last"] = np.round(10.0 * y + rng.normal(0.0, 1.0, size=n), 2)
        specs.append(("lab_proxy_marker_last", "units", "measured", "numeric_variables", "numeric_value",
                      "lab_proxy_marker", None, False))
        planted["label_proxy"] = {"feature": "lab_proxy_marker_last"}
    X = pd.DataFrame(features)
    y_series = pd.Series(y, name="label")
    groups_series = pd.Series(groups, name="PATIENT_DK")
    part_series = pd.Series(partition, name=config.PARTITION_COLUMN)
    folds = None
    if "patient_overlap" in leaks:
        train_rows = np.flatnonzero(partition == "train")
        copies = rng.choice(train_rows, size=max(2, len(train_rows) // 10), replace=False)
        X = pd.concat([X, X.iloc[copies]], ignore_index=True)   # the same patient again, same values
        y_series = pd.concat([y_series, y_series.iloc[copies]], ignore_index=True)
        groups_series = pd.concat([groups_series, groups_series.iloc[copies]], ignore_index=True)
        part_series = pd.concat([part_series, part_series.iloc[copies]], ignore_index=True)
        folds = leaky_folds(groups_series, n_folds=5, seed=seed)
        planted["patient_overlap"] = {"duplicated_rows": int(len(copies)), "groups_column": "PATIENT_DK"}
    data = FakeModelData("diabetes", X, y_series, groups_series, part_series, None, _schema(specs), planted)
    data.leaky_folds = folds
    return data


def _schema(specs):
    fields = config.FEATURE_SCHEMA_FIELDS
    return [dict(zip(fields, (name, position, unit, kind, table, column, variable, level, fillable)))
            for position, (name, unit, kind, table, column, variable, level, fillable) in enumerate(specs)]


def leaky_folds(groups, n_folds=5, seed=None):
    """Fold numbers by row that put every multi-row group in at least two folds.

    This is the "patient in both training and evaluation folds" leak, for testing the
    overlap check. Raises if no group has two or more rows.
    """
    if not (isinstance(n_folds, int) and n_folds >= 2):
        raise ValueError("n_folds must be a whole number of at least 2.")
    labels = pd.Series(groups).astype(str).to_numpy()
    folds = config.rng("fake_leaky_folds", seed).integers(0, n_folds, size=len(labels))
    _, inverse, counts = np.unique(labels, return_inverse=True, return_counts=True)
    repeated = np.flatnonzero(counts >= 2)
    if repeated.size == 0:
        raise ValueError("leaky_folds needs at least one group with two or more rows.")
    for group in repeated:
        rows = np.flatnonzero(inverse == group)
        if np.all(folds[rows] == folds[rows[0]]):
            folds[rows[1]] = (folds[rows[0]] + 1) % n_folds
    return folds


def prefitted_pipeline(X, y):
    """Imputation, scaling, and a logistic regression fitted on every row given.

    This is the "preprocessing fitted on all data" leak, as an object a harness should
    refuse. It has the same three steps as stage1/export_linear_model.py expects.
    """
    from sklearn.impute import SimpleImputer   # imported here, so the fake tables need no scikit-learn
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    pipeline = Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler()),
                         ("model", LogisticRegression(max_iter=1000))])
    return pipeline.fit(X, y)


# ---- settings that describe the fake data -------------------------------------------

def fake_settings(track):
    """Settings that match the fake data, to use with config.temporary(**fake_settings(track)).

    They describe the fake files only. They aren't guesses about the real data, and they
    leave team choices such as TARGET_UNITS, MIN_CELL, and the include switches empty.
    Category levels cover the base fake data, not planted leak values.
    """
    chosen = config.track_name(track)
    if chosen == "heart":
        levels = copy.deepcopy(config.info("HEART_CATEGORY_LEVELS").default)
        levels.update({name: tuple(values) for name, values in _ECG_LEVELS.items()})
        levels.update({"modality": _MODALITIES, "comorbidity": _COMORBIDITIES, "admission_reason": _REASONS})
        return {
            "HEART_TIMESTAMP_FORMAT": "ISO8601",
            "HEART_FILE_PATTERN": "{partition}/{table}.csv",
            "HEART_PARTITION_TOKENS": {"train": "train", "validation": "validation", "test": "test"},
            "HEART_CATEGORY_LEVELS": levels,
            "UNIT_MAP": {
                ("creatinine", "mg/dL", "umol/L"): (88.4, 0.0),
                ("creatinine", "umol/L", "mg/dL"): (1 / 88.4, 0.0),
                ("glucose", "mg/dL", "mmol/L"): (1 / 18.0, 0.0),
                ("glucose", "mmol/L", "mg/dL"): (18.0, 0.0),
                ("temperature", "F", "C"): (5 / 9, -160 / 9),
                ("temperature", "C", "F"): (9 / 5, 32.0),
            },
        }
    levels = copy.deepcopy(config.info("DIABETES_CATEGORY_LEVELS").default)
    levels.update({"FROM_SERVICE": _SERVICES, "FROM_UNIT": _UNITS, "FROM_LOCATION_SERVICE": _LOCATIONS})
    return {
        "DIABETES_LABEL_TABLE": "fake_labels",
        "DIABETES_LABEL_COLUMN": "fake_label",
        "DIABETES_LABEL_TERMS": (FAKE_DIABETES_LABEL_TERM,),
        "DIABETES_SOURCE_UNITS": dict(_DIABETES_UNITS),
        "DIABETES_CATEGORY_LEVELS": levels,
    }


# ---- helpers --------------------------------------------------------------------------

def _leak_set(leaks, allowed, where):
    chosen = {leaks} if isinstance(leaks, str) else set(leaks)
    unknown = sorted(chosen - set(LEAKS))
    if unknown:
        raise ValueError(f"Unknown leak switches: {', '.join(unknown)}. Known: {', '.join(LEAKS)}.")
    unsupported = sorted(chosen - set(allowed))
    if unsupported:
        raise ValueError(f"{where} doesn't plant {', '.join(unsupported)}. outside_window lives in make_heart "
                         "and make_diabetes. patient_overlap and prefit_preprocessing live in make_model_data.")
    return frozenset(chosen)


def _sizes(sizes):
    out = dict(DEFAULT_SIZES)
    if sizes is not None:
        unknown = set(sizes) - set(config.PARTITIONS)
        if unknown:
            raise ValueError(f"sizes keys must be among: {', '.join(config.PARTITIONS)}.")
        out.update(sizes)
    if not all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in out.values()):
        raise ValueError("Each size must be a whole number of 0 or more.")
    return out


def _load(track, files):
    stacked = {}
    for (partition, table), text in files.items():
        header = pd.read_csv(io.StringIO(text), nrows=0).columns
        frame = pd.read_csv(io.StringIO(text), **config.read_csv_options(track, table, header))
        frame.insert(0, config.PARTITION_COLUMN, partition)
        stacked.setdefault(table, []).append(frame)
    out = {}
    for table, frames in stacked.items():
        filled = [f for f in frames if len(f)] or frames[:1]
        out[table] = pd.concat(filled, ignore_index=True)
    return out


def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def _fmt(timestamp):
    return timestamp.strftime(TIME_FORMAT)


def _at(t0, hours):
    return _fmt(t0 + pd.Timedelta(seconds=round(float(hours) * 3600)))
