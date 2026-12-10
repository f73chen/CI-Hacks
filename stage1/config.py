"""Every Stage 1 setting in one place, each with its label, its reason, and its status.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. It keeps every choice the Stage 1 code needs in
one file, so open choices stay visible and nothing gets decided by accident.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * The heart files match the GEMINI Data Overview's tables, columns, types, and keys
    (pending HDN check).
  * The diabetes files match the table and column names in the 2023 public GIM docs,
    which describe the public release, not the hackathon files (pending HDN check).
  * The data folder is /gcs or /GCS, at the root or under the home folder
    (pending HDN check).
  * The folder the notebook runs from is writable (pending HDN check).
  * The heart label is acute MI present at presentation, as the overview says, so the
    label terms below name it (pending kickoff docs).
  * The diabetes label, prediction time, and allowed inputs come with the challenge
    prompt (pending kickoff docs).
  * HDN has a minimum group size for results that leave it (pending organizers).

Open choices (settings with no default, in config.py):
  * HEART_FILE_PATTERN: where each heart file sits under the data folder (pending HDN check)
  * HEART_PARTITION_TOKENS: how partitions are spelled in heart file paths (pending HDN check)
  * TRACK: which dataset this run uses
  * MIN_CELL: the smallest count any output may show (pending organizers)
  * EXPORT_DOMINANCE: how much of a feature's spread its few most extreme training values
    may hold in a linear export (pending organizers)
  * HEART_TIMESTAMP_FORMAT: how heart time text is parsed (pending HDN check)
  * DIABETES_LABEL_TABLE: which table holds the diabetes label (pending kickoff docs)
  * DIABETES_LABEL_COLUMN: which column is the diabetes label (pending kickoff docs)
  * WINDOW_END_INCLUSIVE: whether a row exactly at the window's end counts (pending kickoff docs)
  * MISSING_RESULT_TIME_RULE: what happens to labs with no usable result time
  * DIABETES_INDEX_HOURS: the diabetes prediction times (pending kickoff docs)
  * DIABETES_LOOKBACK_HOURS: how far back diabetes features look (pending kickoff docs)
  * DIABETES_ALLOW_NEGATIVE_TIMES: whether rows from before GIM admission count
    (pending kickoff docs)
  * DIABETES_LAB_LAG_HOURS: the delay before a raw value counts as available (pending organizers)
  * HEART_INCLUDE_TABLES: which heart tables feed features (every entry starts empty)
  * DIABETES_INCLUDE_TABLES: which diabetes tables feed features (every entry starts empty)
  * HEART_FEATURE_VARIABLES: which heart tests and vital signs become features
  * DIABETES_FEATURE_VARIABLES: which diabetes numeric variables become features
  * ADD_MISSING_INDICATORS: whether each variable gets a missing-value indicator
  * ADD_TIME_SINCE_LAST: whether each variable gets a time-since-last-measurement feature
  * HEART_STATIC_COLUMNS: which heart encounters columns become features (the entry starts empty)
  * DIABETES_STATIC_COLUMNS: which encounters, demographics, and baseline columns become
    diabetes features (every entry starts empty)
  * HEART_CATEGORY_LEVELS: fixed levels for heart categories (some entries pending HDN check)
  * DIABETES_CATEGORY_LEVELS: fixed levels for diabetes categories (some entries pending
    HDN check)
  * CONVERT_UNITS: whether values are converted into TARGET_UNITS
  * UNIT_MAP: conversion factors, empty until the units are known (pending HDN check)
  * TARGET_UNITS: the unit each variable is converted into
  * DIABETES_SOURCE_UNITS: the units of the raw GIM numeric values (pending organizers)
  * CONCEPTS: note concepts and their synonyms, empty until the team fills it
  * NEGATION_CUES: the words that negate a note concept
  * DIABETES_LABEL_TERMS: terms that name the diabetes label (pending kickoff docs)
  * HEART_BROADER_LABEL_TERMS: broader terms, such as ACS, that the label-term stop also denies
  * ALLOWED_HISTORY_TERMS: history phrases, such as "prior MI", that may stay features
  * CV_STRATIFY: whether cross-validation folds keep the event rate even
  * FOLD_VALIDATION_INTO_CV: whether the organizers' validation set joins cross-validation
    (pending kickoff docs)
  * SINGLE_FEATURE_AUROC_FLAG: the threshold for the single-feature screen
  * HOSPITAL_ONLY_AUROC_FLAG: the threshold for the hospital-only screen
  * DECISION_THRESHOLD: the probability cut-off for a positive prediction
  * RECALIBRATION: Platt, isotonic (evaluation only), or none
  * RESAMPLING_METHOD: oversample or undersample, read only when USE_RESAMPLING is True
  * FINAL_MODEL: which compared model the notebook scores the test set with and exports
  * DECISION_CURVE_THRESHOLDS: the threshold range for net benefit
  * HEART_SUBGROUP_COLUMNS: the heart subgroups to report
  * DIABETES_SUBGROUP_COLUMNS: the diabetes subgroups to report
  * AGE_BAND_EDGES: the age bands for subgroup tables
  * BENCHMARK_METRIC: the organizers' benchmark metric (pending kickoff docs)
  * BENCHMARK_VALUE: the benchmark's value (pending kickoff docs)
  * BENCHMARK_PARTITION: the partition the benchmark is measured on (pending kickoff docs)
  * TEST_PREDICTIONS_FILE: where test-set predictions go (pending kickoff docs)

How to use:
    from stage1 import config
    config.list_open_settings()               # every empty setting, all at once
    config.list_pending_settings()            # provisional values waiting on a check
    config.configure(TRACK="heart")           # set one or more settings by name
    config.require("MIN_CELL")                # the value, or a plain error naming it
    config.require("HEART_INCLUDE_TABLES", "labs")   # one entry of a dict setting

Read a setting when the code uses it, through require() or config.NAME. Don't copy it
with "from stage1.config import NAME", which keeps the value from import time.
config.temporary(NAME=value) sets values for one block and then restores them, so a dry
run on fake data can't leave fake values behind.

Labels follow Grace's convention in AGENTS.md. [Rubric], [Handbook], [Call], and [Docs]
are official. [Tested] and [Research] are defaults for how to build, switchable here.
[Option] is open. Every status is one of: confirmed, default, open, pending HDN check,
pending kickoff docs, or pending organizers. A pending setting may hold a provisional
value taken from documentation, which its label names.

Errors from this module are Stage1Error subclasses. Their messages name settings and
rules, never data values.
"""
from __future__ import annotations

import copy
import difflib
import hashlib
import math
import os
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

# ---- conventions shared by every module (constants, not settings) -------------------

LABELS = ("[Rubric]", "[Handbook]", "[Call]", "[Docs]", "[Tested]", "[Research]", "[Option]")
STATUSES = ("confirmed", "default", "open", "pending HDN check", "pending kickoff docs",
            "pending organizers")
TRACKS = ("heart", "diabetes")
PARTITIONS = ("train", "validation", "test")   # the code's names for the organizers' partitions
PARTITION_COLUMN = "partition"                  # added to every loaded table, so keys hold across partitions
FEATURE_KINDS = ("measured", "note_concept", "care_process")
# One dict per feature, in column order. kind is one of FEATURE_KINDS. source_table and
# source_column name the raw column a feature comes from, which the outcome deny-list
# checks. variable is the test, vital, or numeric variable a summary describes. level is
# the category value or concept an indicator encodes. Unused fields hold None.
FEATURE_SCHEMA_FIELDS = ("name", "position", "unit", "kind", "source_table", "source_column",
                         "variable", "level", "note_fillable")
# [Option] One possible negation cue list, offered side by side with writing a new one.
# It isn't validated on these notes. To use it: configure(NEGATION_CUES=EXAMPLE_NEGATION_CUES).
EXAMPLE_NEGATION_CUES = ("no", "not", "denies", "denied", "without", "negative for",
                         "no evidence of", "absence of", "free of")
# [Option] Broader terms that include the heart label but also cover other diagnoses, such as
# unstable angina. While HEART_BROADER_LABEL_TERMS has no value, the label-term stop denies
# these, and explore's Q13 and Q17 count them.
EXAMPLE_BROADER_LABEL_TERMS = ("acute coronary syndrome", "ACS")
CONSTANTS = ("LABELS", "STATUSES", "TRACKS", "PARTITIONS", "PARTITION_COLUMN", "FEATURE_KINDS",
             "FEATURE_SCHEMA_FIELDS", "EXAMPLE_NEGATION_CUES", "EXAMPLE_BROADER_LABEL_TERMS", "CONSTANTS")

_CONFIRMED, _DEFAULT, _OPEN = "confirmed", "default", "open"
_HDN, _KICKOFF, _ORGANIZERS = "pending HDN check", "pending kickoff docs", "pending organizers"


# ---- errors ---------------------------------------------------------------------------

class Stage1Error(Exception):
    """Base for Stage 1 errors whose messages hold names and counts, never data values.

    safe_output.safe_errors() lets these through unchanged. Raise a subclass only with a
    message that is safe to show.
    """


class SettingError(Stage1Error, ValueError):
    """A setting is unknown, or its value can't be used."""


class MissingSettingError(SettingError):
    """A setting the code needs has no value yet."""


class OutputPathError(Stage1Error, ValueError):
    """A write would land outside OUTPUT_DIR (ROW_LEVEL_DIR for row-level files) or inside the data folder."""


# ---- the registry -------------------------------------------------------------------

@dataclass(frozen=True)
class SettingInfo:
    name: str
    section: str
    label: str
    status: str
    reason: str
    default: Any
    empty_is_open: bool = False
    check: Callable[[str, Any], None] | None = None


_INFO: dict[str, SettingInfo] = {}
_SECTION = ""


def _section(name):
    global _SECTION
    _SECTION = name


def _define(name, value, label, status, reason, empty_is_open=False, check=None):
    if name in _INFO:
        raise RuntimeError(f"Setting {name} is defined twice.")
    globals()[name] = value
    _INFO[name] = SettingInfo(name, _SECTION, label, status, reason, copy.deepcopy(value),
                              empty_is_open, check)


# ---- value checks (messages name the setting, never the value) -----------------------

def _is_whole(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _whole(minimum):
    def check(name, value):
        if not (_is_whole(value) and value >= minimum):
            raise SettingError(f"{name} must be a whole number of at least {minimum}.")
    return check


def _between(low, high):
    def check(name, value):
        if not (_is_number(value) and low < value < high):
            raise SettingError(f"{name} must be a number between {low:g} and {high:g}.")
    return check


def _boolean(name, value):
    if not isinstance(value, bool):
        raise SettingError(f"{name} must be True or False.")


def _choice(*options):
    def check(name, value):
        if value not in options:
            raise SettingError(f"{name} must be one of: {', '.join(repr(o) for o in options)}.")
    return check


def _text(name, value):
    if not (isinstance(value, str) and value):
        raise SettingError(f"{name} must be non-empty text.")


def _texts(allow_empty):
    def check(name, value):
        good = (isinstance(value, (list, tuple)) and (allow_empty or len(value) > 0)
                and all(isinstance(v, str) and v for v in value))
        if not good:
            raise SettingError(f"{name} must be a list of non-empty strings.")
    return check


def _hours(name, value):
    if not (_is_number(value) and value >= 0):
        raise SettingError(f"{name} must be a number of hours, 0 or more.")


def _hours_list(name, value):
    values = list(value) if isinstance(value, (list, tuple)) else [value]
    if not values or not all(_is_number(v) for v in values):
        raise SettingError(f"{name} must be a number of hours, or a list of them.")


def _entries(entry_check):
    """For dict settings whose entries may still be None (not yet set)."""
    def check(name, value):
        if not isinstance(value, dict):
            raise SettingError(f"{name} must be a dict.")
        for key, entry in value.items():
            if entry is not None:
                entry_check(f"{name}[{key!r}]", entry)
    return check


def _levels(name, value):
    if not (isinstance(value, (list, tuple)) and len(value) > 0):
        raise SettingError(f"{name} must be a non-empty list of levels.")


def _text_map(name, value):
    if not (isinstance(value, dict) and all(isinstance(k, str) and k and isinstance(v, str) and v
                                            for k, v in value.items())):
        raise SettingError(f"{name} must map names to non-empty text.")


def _unit_map(name, value):
    if not isinstance(value, dict):
        raise SettingError(f"{name} must be a dict.")
    for key, entry in value.items():
        good_key = isinstance(key, tuple) and len(key) == 3 and all(isinstance(p, str) and p for p in key)
        good_entry = (isinstance(entry, (tuple, list)) and len(entry) == 2
                      and all(_is_number(x) for x in entry) and entry[0] != 0)
        if not (good_key and good_entry):
            raise SettingError(f"{name} entries must map (variable, from_unit, to_unit) to "
                               "(scale, offset), with a non-zero scale.")


def _concepts(name, value):
    good = isinstance(value, dict) and all(
        isinstance(k, str) and k and isinstance(v, (list, tuple)) and all(isinstance(s, str) and s for s in v)
        for k, v in value.items())
    if not good:
        raise SettingError(f"{name} must map each concept name to a list of synonyms.")


def _pattern(name, value):
    if not (isinstance(value, str) and "{table}" in value and "{partition}" in value):
        raise SettingError(f"{name} must be text containing {{partition}} and {{table}}.")


def _tokens(name, value):
    if not (isinstance(value, dict) and set(value) == set(PARTITIONS)
            and all(isinstance(v, str) and v for v in value.values())):
        raise SettingError(f"{name} must map each of {', '.join(PARTITIONS)} to non-empty text.")


def _threshold_range(name, value):
    good = (isinstance(value, (list, tuple)) and len(value) == 3 and all(_is_number(v) for v in value)
            and 0 < value[0] < value[1] < 1 and value[2] > 0)
    if not good:
        raise SettingError(f"{name} must be (start, stop, step) with 0 < start < stop < 1 and step > 0.")


def _increasing(name, value):
    good = (isinstance(value, (list, tuple)) and len(value) >= 2 and all(_is_number(v) for v in value)
            and all(a < b for a, b in zip(value, value[1:])))
    if not good:
        raise SettingError(f"{name} must be at least two increasing numbers.")


def _shuffle_check(name, value):
    good = (isinstance(value, dict) and set(value) == {"permutations", "sd_multiplier"}
            and _is_whole(value["permutations"]) and value["permutations"] >= 1
            and _is_number(value["sd_multiplier"]) and value["sd_multiplier"] > 0)
    if not good:
        raise SettingError(f"{name} must be {{'permutations': whole number >= 1, 'sd_multiplier': number > 0}}.")


def _overrides(name, value):
    if not (isinstance(value, dict) and all(isinstance(k, str) and k and isinstance(v, str) and v.strip()
                                            for k, v in value.items())):
        raise SettingError(f"{name} must map each skipped check's name to a written reason.")


def _dominance(name, value):
    good = (isinstance(value, dict) and set(value) == {"values", "share"} and _is_whole(value["values"])
            and value["values"] >= 1 and _is_number(value["share"]) and 0 < value["share"] < 1)
    if not good:
        raise SettingError(f"{name} must be {{'values': whole number >= 1, 'share': number between 0 and 1}}.")


def _plain_dict(name, value):
    if not isinstance(value, dict):
        raise SettingError(f"{name} must be a dict.")


def _benchmark_value(name, value):
    if not _is_number(value):
        raise SettingError(f"{name} must be a number.")


def _subset(*options):
    def check(name, value):
        if not (isinstance(value, (list, tuple)) and value and all(v in options for v in value)):
            raise SettingError(f"{name} must list some of: {', '.join(options)}.")
    return check


# ---- the settings ---------------------------------------------------------------------
# Each line: name, value, label, status, one-line reason. Open settings start as None.

_section("Paths")
_define("DATA_DIR", "auto", "[Handbook], [Docs]", _HDN,
        "'auto' uses whichever of DATA_DIR_CANDIDATES exists. Set a path to override it.",
        check=_text)
_define("DATA_DIR_CANDIDATES", ("/gcs", "/GCS", "~/gcs", "~/GCS"), "[Handbook], [Docs]", _HDN,
        "The handbook says /gcs/ and the HDN guide /GCS/. A JupyterLab path may sit under the home folder.",
        check=_texts(allow_empty=False))
_define("OUTPUT_DIR", "stage1_outputs", "[Call]", _DEFAULT,
        "Files can't be written in the GCS data folder. A relative path resolves from where the notebook runs.",
        check=_text)
_define("ROW_LEVEL_DIR", "stage1_stays_in_hdn", "[Handbook], [Call]", _DEFAULT,
        "Row-level files, such as test predictions, go here, outside OUTPUT_DIR, and stay in HDN unless the "
        "organizers say otherwise.",
        check=_text)
_define("HEART_FILE_PATTERN", None, "[Option]", _HDN,
        "Where each heart file sits under DATA_DIR, using {partition} and {table}, such as '{partition}/{table}.csv'.",
        check=_pattern)
_define("HEART_PARTITION_TOKENS", None, "[Option]", _HDN,
        "How train, validation, and test are spelled in heart file paths, as a dict.",
        check=_tokens)
_define("DIABETES_FILE_PATTERN", "{partition}_{table}.csv", "[Docs]", _HDN,
        "The public GIM docs name files such as train_numeric_variables.csv.",
        check=_pattern)
_define("DIABETES_PARTITION_TOKENS", {"train": "train", "validation": "valid", "test": "test"}, "[Docs]", _HDN,
        "The public GIM docs use train, valid, and test as file prefixes.",
        check=_tokens)

_section("General")
_define("TRACK", None, "[Option]", _OPEN,
        "The team hasn't chosen a track (DECISIONS.md). Each HDN environment holds one dataset, so match it.",
        check=_choice(*TRACKS))
_define("SEED", 20261210, "[Tested]", _DEFAULT,
        "Every other seed derives from this one, so reruns repeat. The foundation tests check that. Cell 3's dry "
        "run keeps this default, whatever the session sets.",
        check=_whole(0))
_define("MIN_CELL", None, "[Handbook], [Call]", _ORGANIZERS,
        "Nothing describing very small groups may leave HDN. No minimum group size has been set, nor whether it "
        "counts patients, encounters, or rows.",
        check=_whole(1))
_define("EXPORT_DOMINANCE", None, "[Option]", _ORGANIZERS,
        "A mean and scale can give back one extreme value or a few, and no limit has been set. 'values' counts CV "
        "groups, or rows without groups. Group totals tied at the cut count together when fewer than MIN_CELL tie. "
        "With 2 or more values, a value MIN_CELL or more groups hold in different numbers of rows can be refused.",
        check=_dominance)
_define("EXPECTED_VERSIONS",
        {"python": "3.10.13", "numpy": "1.25.2", "pandas": "2.2.0", "scikit-learn": "1.4.0",
         "scipy": "1.11.4", "statsmodels": "0.14.1"},
        "[Tested]", _HDN,
        "Grace's HDN environment on Dec 9. Another environment may differ, so the notebook prints versions first.",
        check=_text_map)

_section("Heart data")
_define("HEART_SCHEMA", {
    "encounters": {
        "key": ("encounter_num",),
        "columns": {"encounter_num": "text", "hospital_num": "integer category",
                    "presentation_time": "UTC timestamp", "age": "integer", "sex": "category",
                    "income_quintile": "ordinal integer"}},
    "comorbidities": {
        "key": ("encounter_num", "comorbidity"),
        "columns": {"encounter_num": "text", "comorbidity": "category"}},
    "labs": {
        "key": ("lab_id",),
        "columns": {"encounter_num": "text", "lab_id": "text", "test_name": "category",
                    "value": "numeric", "unit": "category", "collection_time": "UTC timestamp",
                    "result_available_time": "not given"}},
    "vitals": {
        "key": ("encounter_num", "measurement_time", "vital_type"),
        "columns": {"encounter_num": "text", "measurement_time": "UTC timestamp",
                    "vital_type": "category", "value": "numeric", "unit": "category"}},
    "imaging": {
        "key": ("order_id",),
        "columns": {"encounter_num": "text", "order_id": "text", "modality": "category",
                    "order_time": "UTC timestamp"},
        "note": "Each row is an order, not an imaging result."},
    "ecg": {
        "key": ("encounter_num",),
        "columns": {"encounter_num": "text", "performed_date_time": "UTC timestamp",
                    "rhythm": "category", "st_segment": "category", "t_wave": "category",
                    "q_wave": "category", "affected_region": "category",
                    "conduction_abnormality": "category"}},
    "admission_reasons": {
        "key": ("encounter_num", "admission_reason"),
        "columns": {"encounter_num": "text", "admission_reason": "category"},
        "note": "Row order doesn't indicate priority."},
    "presenting_complaint": {
        "key": ("encounter_num",),
        "columns": {"encounter_num": "text", "complaint_text": "text"}},
    "labels": {
        "key": ("encounter_num",),
        "columns": {"encounter_num": "text", "label": "binary integer"},
        "note": "Training and validation only. The organizers hold the test labels."},
}, "[Docs]", _HDN,
    "Tables, columns, types, and keys from the GEMINI Data Overview. Keys hold within one partition.",
    check=_plain_dict)
_define("HEART_ID_COLUMNS", ("encounter_num", "lab_id", "order_id"), "[Docs]", _CONFIRMED,
        "The overview says to keep these as text. Reading them as numbers drops leading zeros.",
        check=_texts(allow_empty=False))
_define("HEART_CODE_COLUMNS", (), "[Docs]", _CONFIRMED,
        "The overview names no code columns besides the identifiers.",
        check=_texts(allow_empty=True))
_define("HEART_TEXT_COLUMNS", ("complaint_text",), "[Docs]", _CONFIRMED,
        "The free-text admission note. It's never printed.",
        check=_texts(allow_empty=True))
_define("HEART_NA_LITERALS", {"income_quintile": ("NA",)}, "[Docs]", _HDN,
        "The literal NA marks a missing income quintile. Elsewhere NA stays text until explore counts it.",
        check=_plain_dict)
_define("HEART_ENCOUNTER_COLUMN", "encounter_num", "[Docs]", _CONFIRMED,
        "Heart tables join on encounter_num within one partition.",
        check=_text)
_define("HEART_GROUP_COLUMN", "encounter_num", "[Docs]", _HDN,
        "The dictionary has no patient ID, so heart rows are grouped by encounter.",
        check=_text)
_define("HEART_GROUP_IDS_SPAN_PARTITIONS", False, "[Docs]", _HDN,
        "The overview joins heart tables within a partition, so one encounter_num in two partitions is two encounters.",
        check=_boolean)
_define("HEART_LABEL_TABLE", "labels", "[Docs]", _CONFIRMED,
        "labels.csv holds the label for training and validation. The organizers hold the test labels.",
        check=_text)
_define("HEART_LABEL_COLUMN", "label", "[Docs]", _CONFIRMED,
        "1 for acute myocardial infarction present at presentation, 0 otherwise.",
        check=_text)
_define("HEART_HOSPITAL_COLUMN", "hospital_num", "[Docs]", _CONFIRMED,
        "Hospitals 1 to 5, for leave-one-hospital-out folds and the hospital-only screen.",
        check=_text)
_define("HEART_INDEX_TIME_COLUMN", "presentation_time", "[Docs]", _CONFIRMED,
        "presentation_time starts the six-hour observation window.",
        check=_text)
_define("HEART_TIME_COLUMNS",
        {"vitals": "measurement_time", "imaging": "order_time", "ecg": "performed_date_time"},
        "[Docs]", _CONFIRMED,
        "The time column of each timed table. Labs use LAB_TIME_COLUMN instead.",
        check=_text_map)
_define("HEART_UNTIMED_TABLES", ("comorbidities", "admission_reasons", "presenting_complaint"),
        "[Docs]", _CONFIRMED,
        "These tables have no time column, so the window can't filter them.",
        check=_texts(allow_empty=True))
_define("HEART_TIMESTAMP_FORMAT", None, "[Option]", _HDN,
        "The pandas format for parsing heart times, such as 'ISO8601'. Explore's parse-rate check informs it.",
        check=_text)

_section("Diabetes data")
_define("DIABETES_SCHEMA", {
    "encounters": {
        "key": ("ENCOUNTER_NUM",),
        "columns": {"ENCOUNTER_NUM": "text", "SERVICE_FROM_DK": "code", "FROM_SERVICE": "category",
                    "FROM_SERVICE_CD": "code", "FROM_UNIT": "category",
                    "FROM_LOCATION_SERVICE": "category", "PATIENT_DK": "text",
                    "ADT_DISCHARGE": "category", "ICD_10": "code", "MRP_DIAGNOSIS": "category",
                    "age": "integer", "gender": "flag", "pre_gim_icu": "flag", "post_gim_icu": "flag",
                    "death": "flag", "palliative_transfer": "flag", "OUTCOME_TYPE": "category",
                    "OUTCOME_ALL": "flag", "gim_to_outcome": "numeric", "ccc": "flag",
                    "outcome_no_ccc": "category", "time_to_event": "numeric"},
        "note": "Outcome and discharge columns sit here beside the baseline covariates."},
    "demographics": {
        "key": ("ENCOUNTER_NUM",),
        "columns": {"ENCOUNTER_NUM": "text", "marital": "category", "province": "category",
                    "language": "category", "religion": "code", "no_housing": "flag",
                    "age": "integer", "sex": "flag"}},
    "baseline": {
        "key": ("ENCOUNTER_NUM",),
        "columns": {"ENCOUNTER_NUM": "text"},
        "note": "Plus one numeric column per baseline lab or vital sign, from before GIM admission."},
    "numeric_variables": {
        "key": (),
        "columns": {"ENCOUNTER_NUM": "text", "variable": "category", "time": "hours since admission",
                    "numeric_value": "numeric"},
        "note": "Raw. No unit column."},
    "clinical_orders": {
        "key": (),
        "columns": {"ENCOUNTER_NUM": "text", "order_name": "category", "type": "category",
                    "start_time": "hours since admission", "end_time": "hours since admission"},
        "note": "Raw."},
    "medication_admin": {
        "key": (),
        "columns": {"ENCOUNTER_NUM": "text", "AHFS_CODE": "code", "admin_time": "hours since admission"},
        "note": "Raw."},
    "numeric_timeseries_8hr": {
        "key": ("ENCOUNTER_NUM", "time_window"),
        "columns": {"ENCOUNTER_NUM": "text", "time_window": "8-hour window index"},
        "note": "Pre-processed. Plus <variable>, <variable>_measured, and <variable>_measured_last columns."},
    "clinical_orders_on_off_timeseries_8hr": {
        "key": ("ENCOUNTER_NUM", "time_window"),
        "columns": {"ENCOUNTER_NUM": "text", "time_window": "8-hour window index"},
        "note": "Pre-processed. Plus one on/off column per order."},
    "medication_admin_8hr": {
        "key": ("ENCOUNTER_NUM", "time_window"),
        "columns": {"ENCOUNTER_NUM": "text", "time_window": "8-hour window index"},
        "note": "Pre-processed. Plus one med_ column per AHFS code."},
    "outcome_timeseries_8hr": {
        "key": ("ENCOUNTER_NUM", "window"),
        "columns": {"ENCOUNTER_NUM": "text", "window": "8-hour window index"},
        "note": "Outcomes. Plus the outcome columns in DIABETES_OUTCOME_COLUMNS."},
    "alternate_outcome_timeseries_8hr": {
        "key": ("ENCOUNTER_NUM", "window"),
        "columns": {"ENCOUNTER_NUM": "text", "window": "8-hour window index"},
        "note": "Outcomes. Plus the sepsis_ and resp_ columns in DIABETES_OUTCOME_COLUMNS."},
    "religion_codes": {
        "key": (),
        "columns": {},
        "note": "A lookup for demographics.religion, not split by partition, so table_path() doesn't "
                "apply. Its columns aren't documented."},
}, "[Docs]", _HDN,
    "Tables and columns from the 2023 public GIM docs, which may differ from the hackathon files.",
    check=_plain_dict)
_define("DIABETES_ID_COLUMNS", ("ENCOUNTER_NUM", "PATIENT_DK"), "[Docs]", _HDN,
        "Encounter and patient identifiers. They're read as text and never printed.",
        check=_texts(allow_empty=False))
_define("DIABETES_CODE_COLUMNS", ("SERVICE_FROM_DK", "FROM_SERVICE_CD", "ICD_10", "AHFS_CODE"),
        "[Docs]", _HDN,
        "Codes are read as text so leading zeros survive. They may print as categories, with suppression.",
        check=_texts(allow_empty=True))
_define("DIABETES_TEXT_COLUMNS", (), "[Docs]", _HDN,
        "The public GIM docs list no free-text column.",
        check=_texts(allow_empty=True))
_define("DIABETES_NA_LITERALS", {}, "[Docs]", _HDN,
        "The public GIM docs name no literal missing-value marker, so only empty cells count as missing.",
        check=_plain_dict)
_define("DIABETES_ENCOUNTER_COLUMN", "ENCOUNTER_NUM", "[Docs]", _HDN,
        "Every GIM table links on ENCOUNTER_NUM.",
        check=_text)
_define("DIABETES_GROUP_COLUMN", "PATIENT_DK", "[Docs]", _HDN,
        "The split is by encounter, so one patient can appear in several partitions and folds.",
        check=_text)
_define("DIABETES_GROUP_IDS_SPAN_PARTITIONS", True, "[Docs]", _HDN,
        "The public GIM docs say one patient can appear in several partitions, so PATIENT_DK means the same patient in each.",
        check=_boolean)
_define("DIABETES_LABEL_TABLE", None, "[Option]", _KICKOFF,
        "The challenge defines the label through the organizers' pre-processing script "
        "(docs/official/diabetes-challenge.md). Which table holds it is pending HDN check.",
        check=_text)
_define("DIABETES_LABEL_COLUMN", None, "[Option]", _KICKOFF,
        "The challenge defines the label through the organizers' pre-processing script "
        "(docs/official/diabetes-challenge.md). Which column holds it is pending HDN check.",
        check=_text)
_define("DIABETES_TIME_COLUMNS",
        {"numeric_variables": "time", "clinical_orders": "start_time", "medication_admin": "admin_time"},
        "[Docs]", _HDN,
        "Hours since admission. Orders use start_time only, never end_time.",
        check=_text_map)
_define("DIABETES_UNTIMED_TABLES", ("encounters", "demographics", "baseline"), "[Docs]", _HDN,
        "Static tables with no time column.",
        check=_texts(allow_empty=True))
_define("DIABETES_OUTCOME_TABLES", ("outcome_timeseries_8hr", "alternate_outcome_timeseries_8hr"),
        "[Docs]", _HDN,
        "Tables that hold only outcomes. They're never inputs.",
        check=_texts(allow_empty=True))

_section("Windows")
_define("HEART_WINDOW_HOURS", 6.0, "[Docs]", _CONFIRMED,
        "The task uses information available during the first six hours after presentation.",
        check=_hours)
_define("HEART_WINDOW_LOOKBACK_HOURS", 0.0, "[Docs]", _KICKOFF,
        "Hours before presentation_time that still count. 0 follows the overview's window start.",
        check=_hours)
_define("WINDOW_END_INCLUSIVE", None, "[Option]", _KICKOFF,
        "Whether a row exactly at the window's end, or at the prediction time, counts.",
        check=_boolean)
_define("LAB_TIME_COLUMN", "result_available_time", "[Docs], [Research]", _HDN,
        "The result time is when a result became available for clinical use. collection_time is the alternative.",
        check=_choice("result_available_time", "collection_time"))
_define("MISSING_RESULT_TIME_RULE", None, "[Option]", _OPEN,
        "'drop' or 'collection_time', for labs whose result time is missing or won't parse.",
        check=_choice("drop", "collection_time"))
_define("DIABETES_INDEX_HOURS", None, "[Option]", _KICKOFF,
        "Prediction times in hours since admission. One number gives one point per encounter, a list gives several.",
        check=_hours_list)
_define("DIABETES_LOOKBACK_HOURS", None, "[Option]", _KICKOFF,
        "How many hours before each prediction time count.",
        check=_hours)
_define("DIABETES_ALLOW_NEGATIVE_TIMES", None, "[Option]", _KICKOFF,
        "Whether rows from before GIM admission (negative hours, such as in the emergency department) count.",
        check=_boolean)
_define("DIABETES_LAB_LAG_HOURS", None, "[Option]", _ORGANIZERS,
        "Hours before a raw numeric value counts as available, in case 'time' is the collection time.",
        check=_hours)
_define("DIABETES_LAGGED_TABLES", ("numeric_variables",), "[Docs]", _ORGANIZERS,
        "Tables whose rows wait DIABETES_LAB_LAG_HOURS. The public GIM docs time raw numeric values by when a measure "
        "was recorded, which may be the collection time (Q24), and orders and medications by start and administration.",
        check=_texts(allow_empty=True))

_section("Inputs and features")
_define("HEART_INCLUDE_TABLES",
        {"encounters": None, "comorbidities": None, "labs": None, "vitals": None, "imaging": None,
         "ecg": None, "admission_reasons": None, "presenting_complaint": None},
        "[Option]", _OPEN,
        "Include (True) or exclude (False) each heart table as a feature source.",
        check=_entries(_boolean))
_define("DIABETES_INCLUDE_TABLES",
        {"encounters": None, "demographics": None, "baseline": None, "numeric_variables": None,
         "clinical_orders": None, "medication_admin": None, "numeric_timeseries_8hr": None,
         "clinical_orders_on_off_timeseries_8hr": None, "medication_admin_8hr": None},
        "[Option]", _OPEN,
        "Include (True) or exclude (False) each table. Pre-processed tables may be normalized across partitions.",
        check=_entries(_boolean))
_define("HEART_FEATURE_VARIABLES", None, "[Option]", _OPEN,
        "Which test names and vital types become features.",
        check=_texts(allow_empty=False))
_define("DIABETES_FEATURE_VARIABLES", None, "[Option]", _OPEN,
        "Which raw numeric variables become features.",
        check=_texts(allow_empty=False))
_define("HEART_STATIC_COLUMNS", {"encounters": None}, "[Option]", _OPEN,
        "Which columns of each static heart table become features, as {table: (column, ...)}. An empty tuple chooses none.",
        check=_entries(_texts(allow_empty=True)))
_define("DIABETES_STATIC_COLUMNS", {"encounters": None, "demographics": None, "baseline": None}, "[Option]", _OPEN,
        "Which columns of each static diabetes table become features. Outcome columns share the encounters table.",
        check=_entries(_texts(allow_empty=True)))
_define("SUMMARY_STATS", ("first", "last", "min", "max", "mean", "count", "change", "slope"),
        "[Research]", _DEFAULT,
        "Min, max, mean, and count raised a logistic regression's AUROC in an ICU benchmark. The others weren't "
        "tested there. Change and slope need 2 values.",
        check=_subset("first", "last", "min", "max", "mean", "count", "change", "slope"))
_define("ADD_MISSING_INDICATORS", None, "[Option]", _OPEN,
        "Indicators helped in benchmarks, but they assume missing means the same thing at Stage 2.",
        check=_boolean)
_define("ADD_TIME_SINCE_LAST", None, "[Option]", _OPEN,
        "Time since the last measurement. Its evidence comes mainly from sequence models.",
        check=_boolean)
_define("HEART_CATEGORY_LEVELS",
        {"sex": ("F", "M"), "hospital_num": (1, 2, 3, 4, 5), "income_quintile": (1, 2, 3, 4, 5),
         "rhythm": None, "st_segment": None, "t_wave": None, "q_wave": None, "affected_region": None,
         "conduction_abnormality": None, "modality": None, "comorbidity": None, "admission_reason": None},
        "[Docs]", _HDN,
        "Fixed levels, so encodings aren't learned per fold. Levels rarer than MIN_CELL can merge into 'other'.",
        check=_entries(_levels))
_define("DIABETES_CATEGORY_LEVELS",
        {"gender": (0, 1), "no_housing": (0, 1), "sex": None, "marital": None, "province": None,
         "language": None, "religion": None, "FROM_SERVICE": None, "FROM_UNIT": None,
         "FROM_LOCATION_SERVICE": None},
        "[Docs]", _HDN,
        "Fixed levels, so encodings aren't learned per fold. The public docs code gender as 1 female, 0 male.",
        check=_entries(_levels))
_define("CONVERT_UNITS", None, "[Option]", _OPEN,
        "Whether values are converted into TARGET_UNITS. The units policy is open in DECISIONS.md.",
        check=_boolean)
_define("UNIT_MAP", {}, "[Option]", _HDN,
        "Conversion factors keyed by (variable, from_unit, to_unit), each (scale, offset). Explore lists the units.",
        empty_is_open=True, check=_unit_map)
_define("TARGET_UNITS", None, "[Option]", _OPEN,
        "One unit per variable. The handbook suggests raw SI units, or exporting the exact scaler and units.",
        check=_text_map)
_define("DIABETES_SOURCE_UNITS", {}, "[Option]", _ORGANIZERS,
        "The unit of each raw GIM numeric variable, since that table has no unit column.",
        empty_is_open=True, check=_text_map)

_section("Note text")
_define("CONCEPTS", {}, "[Option]", _OPEN,
        "Note concepts with their synonyms, as {concept: (synonym, ...)}. Filling it is a team decision.",
        empty_is_open=True, check=_concepts)
_define("NEGATION_CUES", None, "[Option]", _OPEN,
        "Words that negate a concept when they come before it in the same sentence. See EXAMPLE_NEGATION_CUES.",
        check=_texts(allow_empty=False))

_section("Deny-lists")
_define("HEART_OUTCOME_COLUMNS", ("label",), "[Docs]", _CONFIRMED,
        "The label column. A feature whose source column is listed here stops the run.",
        check=_texts(allow_empty=False))
_GIM_WINDOW_OUTCOMES = tuple(
    f"{prefix}_{hours}"
    for prefix in ("outcome_type", "outcome_all", "outcome_icu", "outcome_udeath", "outcome_pal", "sepsis", "resp")
    for hours in (24, 48, 72))
_define("DIABETES_OUTCOME_COLUMNS",
        ("ADT_DISCHARGE", "ICD_10", "MRP_DIAGNOSIS", "post_gim_icu", "death", "palliative_transfer",
         "OUTCOME_TYPE", "OUTCOME_ALL", "gim_to_outcome", "ccc", "outcome_no_ccc", "time_to_event")
        + _GIM_WINDOW_OUTCOMES,
        "[Docs]", _KICKOFF,
        "Outcome and discharge columns, matched by exact name. The new label may add columns.",
        check=_texts(allow_empty=False))
_define("HEART_LABEL_TERMS",
        ("myocardial infarction", "myocardial infarct", "MI", "AMI", "NSTEMI", "STEMI", "heart attack",
         "heart attacks"),
        "[Docs], [Rubric]", _KICKOFF,
        "Terms naming acute MI, the overview's label. They must never be concepts, category values, or features.",
        check=_texts(allow_empty=False))
_define("HEART_BROADER_LABEL_TERMS", None, "[Option]", _OPEN,
        "Broader terms such as 'ACS' also cover unstable angina, so denying them is a team judgment. While it has "
        "no value, EXAMPLE_BROADER_LABEL_TERMS stay denied. An empty tuple denies none.",
        check=_texts(allow_empty=True))
_define("DIABETES_LABEL_TERMS", None, "[Option]", _KICKOFF,
        "Terms naming the diabetes label. The challenge defines it through the organizers' pre-processing script "
        "(docs/official/diabetes-challenge.md). Which terms name it in the data is pending HDN check.",
        check=_texts(allow_empty=False))
_define("ALLOWED_HISTORY_TERMS", None, "[Option]", _OPEN,
        "History phrases, such as 'prior MI', that may stay features. An empty tuple allows none.",
        check=_texts(allow_empty=True))

_section("Cross-validation")
_define("CV_FOLDS", 5, "[Research]", _DEFAULT,
        "Methods guidance prefers repeated k-fold or the bootstrap to one split. 5 folds keeps fits quick.",
        check=_whole(2))
_define("CV_REPEATS", 1, "[Research]", _DEFAULT,
        "1 repeat while iterating keeps runs short. Raise it for the final run.",
        check=_whole(1))
_define("CV_STRATIFY", None, "[Option]", _OPEN,
        "Whether folds keep the event rate even (by patient for diabetes). It matters more when events are rare.",
        check=_boolean)
_define("FOLD_VALIDATION_INTO_CV", None, "[Option]", _KICKOFF,
        "Keep the organizers' validation set untouched until the end, or fold it into cross-validation.",
        check=_boolean)

_section("Leakage checks")
_define("SHUFFLED_LABEL_CHECK", {"permutations": 3, "sd_multiplier": 4.0}, "[Tested]", _DEFAULT,
        "4 null SDs above 0.5 stops the run, as a leak raises the AUROC. Clean fake CV runs spread 1.2 to 1.7 "
        "times that SD, and their mean of 3 held.",
        check=_shuffle_check)
_define("STOP_CHECK_OVERRIDES", {}, "[Rubric]", _DEFAULT,
        "Leakage is the rubric's example of a major flaw, so stop checks run. To skip one, map its name to a reason.",
        check=_overrides)
_define("SINGLE_FEATURE_AUROC_FLAG", None, "[Option]", _OPEN,
        "Flag any feature whose max(AUROC, 1 - AUROC) on its own exceeds this, for a person to review.",
        check=_between(0.5, 1))
_define("HOSPITAL_ONLY_AUROC_FLAG", None, "[Option]", _OPEN,
        "Flag a site shortcut when a hospital-only model's AUROC exceeds this (heart only).",
        check=_between(0.5, 1))
_define("HEART_CARE_PROCESS_TABLES", ("imaging",), "[Research]", _DEFAULT,
        "Orders can carry clinicians' suspicion, so the ablation treats these tables as care process.",
        check=_texts(allow_empty=True))
_define("DIABETES_CARE_PROCESS_TABLES",
        ("clinical_orders", "medication_admin", "clinical_orders_on_off_timeseries_8hr", "medication_admin_8hr"),
        "[Research]", _DEFAULT,
        "Orders and medications can carry clinicians' suspicion, so the ablation treats them as care process.",
        check=_texts(allow_empty=True))

_section("Models")
_define("LOGISTIC_PARAMS", {"C": 1.0, "penalty": "l2", "solver": "lbfgs", "max_iter": 1000},
        "[Research]", _DEFAULT,
        "A regularized logistic regression baseline. scikit-learn 1.4 defaults, except max_iter, raised to converge.",
        check=_plain_dict)
# random_state isn't stored here. logistic_pipeline() and hgb_pipeline() in models.py derive it from SEED.
_define("LINEAR_PROBABILITY_CUTOFF", "scikit-learn 1.6", "[Tested]", _DEFAULT,
        "Singular values under max(rows, features) x machine epsilon x the largest one count as zero, as in "
        "scikit-learn 1.6, so exactly collinear features get the minimum-norm fit, not one set by rounding.",
        check=_choice("scikit-learn 1.6", "scikit-learn 1.4"))
_define("HGB_PARAMS", {"max_iter": 100, "learning_rate": 0.1, "max_leaf_nodes": 31,
                       "min_samples_leaf": 20, "early_stopping": False},
        "[Tested]", _DEFAULT,
        "scikit-learn 1.4 defaults, except early stopping, which 'auto' turns on above 10,000 rows.",
        check=_plain_dict)
_define("USE_CLASS_WEIGHTS", False, "[Handbook], [Research]", _DEFAULT,
        "The handbook says class_weight='balanced' inflates displayed risks. Train unweighted, or calibrate.",
        check=_boolean)
_define("USE_RESAMPLING", False, "[Research]", _DEFAULT,
        "Resampling distorted predicted risks without raising AUROC in the studies the evidence doc cites.",
        check=_boolean)
_define("DECISION_THRESHOLD", None, "[Option]", _OPEN,
        "The cut-off for a positive prediction. Which error matters more is open in DECISIONS.md.",
        check=_between(0, 1))
_define("RECALIBRATION", None, "[Option]", _OPEN,
        "'platt' (two numbers, exportable), 'isotonic' (stores training scores, so HDN only), or 'none'.",
        check=_choice("platt", "isotonic", "none"))
_define("RESAMPLING_METHOD", None, "[Option]", _OPEN,
        "Read only when USE_RESAMPLING is True. 'oversample' repeats minority rows, 'undersample' drops majority rows.",
        check=_choice("oversample", "undersample"))
_define("FINAL_MODEL", None, "[Option]", _OPEN,
        "The compared model, by name such as 'logistic', that the notebook scores the test set with and exports.",
        check=_text)

_section("Evaluation")
_define("BOOTSTRAP_RESAMPLES", 200, "[Research]", _DEFAULT,
        "Intervals resample patients (diabetes) or encounters (heart). 200 keeps iterating fast. Raise it at the end.",
        check=_whole(1))
_define("CI_LEVEL", 0.95, "[Research]", _DEFAULT,
        "Reporting guidelines ask for confidence intervals. 95% is the usual level.",
        check=_between(0, 1))
_define("CALIBRATION_BINS", 10, "[Research]", _DEFAULT,
        "Quantile bins for the calibration plot. A bin with fewer than MIN_CELL rows or events is suppressed.",
        check=_whole(2))
_define("RISK_HISTOGRAM_BINS", 10, "[Research]", _DEFAULT,
        "Equal-width bins on [0, 1] for predicted risks by outcome, suppressed like any count.",
        check=_whole(2))
_define("DECISION_CURVE_THRESHOLDS", None, "[Option]", _OPEN,
        "The threshold range for net benefit, as (start, stop, step). It depends on the clinical use.",
        check=_threshold_range)
_define("HEART_SUBGROUP_COLUMNS", None, "[Option]", _OPEN,
        "Candidates: sex, age band, income quintile (missing as its own group), and hospital.",
        check=_texts(allow_empty=True))
_define("DIABETES_SUBGROUP_COLUMNS", None, "[Option]", _OPEN,
        "Candidates: age band, gender, other demographics present, and the official partition.",
        check=_texts(allow_empty=True))
_define("AGE_BAND_EDGES", None, "[Option]", _OPEN,
        "Edges of the age bands for subgroup tables, as increasing numbers.",
        check=_increasing)
_define("BENCHMARK_METRIC", None, "[Rubric]", _KICKOFF,
        "The organizers' benchmark metric. The rubric scores the prediction task against the benchmark.",
        check=_text)
_define("BENCHMARK_VALUE", None, "[Rubric]", _KICKOFF,
        "The benchmark's value on BENCHMARK_METRIC.",
        check=_benchmark_value)
_define("BENCHMARK_PARTITION", None, "[Rubric]", _KICKOFF,
        "The partition the benchmark is measured on.",
        check=_choice(*PARTITIONS))

_section("Submission")
_define("TEST_PREDICTIONS_FILE", None, "[Handbook]", _KICKOFF,
        "Where test predictions go, per the organizers. They're row-level, so they stay in HDN unless told otherwise.",
        check=_text)


# ---- reading and setting values ------------------------------------------------------

def setting_names():
    """Every setting's name, in definition order."""
    return tuple(_INFO)


def info(name):
    """The SettingInfo (label, status, reason, default) for one setting."""
    if name in _INFO:
        return _INFO[name]
    close = difflib.get_close_matches(str(name), list(_INFO), n=3)
    hint = f" Did you mean {', '.join(close)}?" if close else ""
    raise SettingError(f"There's no setting named {name}.{hint}")


def get(name):
    """The current value of a setting, with no checks. Prefer require() in pipeline code."""
    info(name)
    return globals()[name]


def require(name, key=None):
    """Return a setting's value, or raise a plain error naming it if it's empty or unusable.

    With key, return one entry of a dict setting, such as require("HEART_INCLUDE_TABLES", "labs").
    Without key, a dict setting with any empty entry raises, naming the empty entries.
    """
    meta = info(name)
    value = globals()[name]
    if key is not None:
        if not isinstance(value, dict) or key not in value:
            raise SettingError(f"{name} has no entry {key!r}.")
        entry = value[key]
        if entry is None:
            raise MissingSettingError(_missing_message(meta, f"{name}[{key!r}]"))
        if meta.check is not None:
            meta.check(name, value)
        return entry
    if value is None:
        raise MissingSettingError(_missing_message(meta, name))
    if meta.empty_is_open and _is_empty(value):
        raise MissingSettingError(_missing_message(meta, name, empty=True))
    if isinstance(value, dict):
        empty = [repr(k) for k, v in value.items() if v is None]
        if empty:
            raise MissingSettingError(_missing_message(meta, f"{name} entries {', '.join(empty)}"))
    if meta.check is not None:
        meta.check(name, value)
    return value


def configure(**values):
    """Set settings by name. Unknown names and unusable values raise before anything changes."""
    for name, value in values.items():
        meta = info(name)
        if value is not None and meta.check is not None:
            meta.check(name, value)
    for name, value in values.items():
        globals()[name] = value


@contextmanager
def temporary(**values):
    """Set settings for one block, then put the previous values back, even after an error."""
    for name in values:
        info(name)
    saved = {name: globals()[name] for name in values}
    try:
        configure(**values)
        yield
    finally:
        for name, value in saved.items():
            globals()[name] = value


def reset(names=None):
    """Put settings back to the values defined in this file (all of them by default)."""
    for name in (setting_names() if names is None else names):
        globals()[name] = copy.deepcopy(info(name).default)


def current_values(names=None):
    """A copy of current values, for a run summary. Settings hold no patient data."""
    return {name: copy.deepcopy(globals()[name]) for name in (setting_names() if names is None else names)}


def open_entries(track=None):
    """Names of empty settings and empty dict entries, such as "HEART_INCLUDE_TABLES['labs']".

    track limits the list to one track's settings. By default that's TRACK when it's set.
    """
    entries = []
    for name in _names_for_track(track):
        entries.extend(_open_parts(name)[0])
    return entries


def list_open_settings(track=None, show=True):
    """Print every setting that still needs a value, grouped by section. Return their names.

    Run it once before a real run, so every missing choice shows up together instead of
    one per error.
    """
    chosen = _resolve_track(track)
    lines, entries, section = [], [], None
    for name in _names_for_track(track):
        parts, keys = _open_parts(name)
        if not parts:
            continue
        entries.extend(parts)
        meta = _INFO[name]
        if meta.section != section:
            section = meta.section
            lines.append(section)
        which = f", empty entries {', '.join(keys)}" if keys else ""
        lines.append(f"  {name} ({meta.status}{which}): {meta.reason}")
    if show:
        scope = f" for the {chosen} track" if chosen else ""
        if entries:
            print(f"{len(entries)} settings or entries have no value yet{scope}. "
                  "Each one stops the step that needs it.")
            print("Set them with config.configure(NAME=value), or fill a dict entry in place.")
            print("\n".join(lines))
        else:
            print(f"Every setting has a value{scope}.")
    return entries


def list_pending_settings(track=None, show=True):
    """Print settings that hold a provisional value still waiting on a check. Return their names.

    Their values came from documentation, such as the GEMINI overview or the public GIM
    docs, and the check named in their status could change them. Empty settings are in
    list_open_settings() instead.
    """
    chosen = _resolve_track(track)
    names, lines = [], []
    for marker in (_HDN, _KICKOFF, _ORGANIZERS):
        group = [name for name in _names_for_track(track)
                 if _INFO[name].status == marker and _has_some_value(name)]
        if group:
            lines.append(marker[0].upper() + marker[1:])
            lines.extend(f"  {name} {_INFO[name].label}: {_INFO[name].reason}" for name in group)
            names.extend(group)
    if show:
        scope = f" for the {chosen} track" if chosen else ""
        print(f"{len(names)} settings hold provisional values waiting on a check{scope}.")
        print("\n".join(lines))
    return names


def track_name(track=None):
    """The track to use: the one given, or TRACK."""
    chosen = require("TRACK") if track is None else track
    if chosen not in TRACKS:
        raise SettingError(f"The track must be one of: {', '.join(TRACKS)}.")
    return chosen


def track_setting(base, track=None, key=None):
    """require() for a per-track setting: track_setting("OUTCOME_COLUMNS") reads HEART_ or DIABETES_."""
    return require(f"{track_name(track).upper()}_{base}", key=key)


def label_terms(track=None):
    """The terms the label-term stop denies: <TRACK>_LABEL_TERMS, then broader terms for heart.

    The broader terms are HEART_BROADER_LABEL_TERMS, or EXAMPLE_BROADER_LABEL_TERMS while
    that setting has no value. A term listed twice, ignoring case and spacing, counts once.
    """
    chosen = track_name(track)
    terms = list(track_setting("LABEL_TERMS", chosen))
    if chosen == "heart":
        broader = get("HEART_BROADER_LABEL_TERMS")
        terms += EXAMPLE_BROADER_LABEL_TERMS if broader is None else require("HEART_BROADER_LABEL_TERMS")
    unique, seen = [], set()
    for term in terms:
        key = " ".join(str(term).split()).casefold()
        if key not in seen:
            seen.add(key)
            unique.append(term)
    return tuple(unique)


def never_print_columns(track=None):
    """Identifier and free-text columns, which no output may print. Both tracks by default."""
    tracks = TRACKS if track is None else (track_name(track),)
    columns = set()
    for chosen in tracks:
        columns.update(require(f"{chosen.upper()}_ID_COLUMNS"))
        columns.update(require(f"{chosen.upper()}_TEXT_COLUMNS"))
    return frozenset(columns)


def schema_column_names():
    """Every table and column name in both schemas. Used to tell column names from values."""
    names = set()
    for schema_name in ("HEART_SCHEMA", "DIABETES_SCHEMA"):
        for table, spec in (get(schema_name) or {}).items():
            names.add(table)
            names.update(spec.get("columns", {}))
    names.update(get("DIABETES_OUTCOME_COLUMNS") or ())
    return frozenset(names)


# ---- seeds ----------------------------------------------------------------------------

def derive_seed(purpose, seed=None):
    """A seed for one purpose, derived from SEED, such as derive_seed("cv_repeat_0").

    The same SEED and purpose always give the same number, on any machine. Different
    purposes give unrelated numbers. Python's hash() isn't used, since it changes per run.
    """
    base = require("SEED") if seed is None else seed
    if not (_is_whole(base) and base >= 0):
        raise SettingError("A seed must be a whole number of at least 0.")
    if not (isinstance(purpose, str) and purpose):
        raise SettingError("derive_seed needs a purpose name, such as 'cv_repeat_0'.")
    digest = hashlib.sha256(f"{base}:{purpose}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big")


def rng(purpose, seed=None):
    """A numpy Generator seeded with derive_seed(purpose, seed)."""
    import numpy as np  # imported here so config itself stays plain Python

    return np.random.default_rng(derive_seed(purpose, seed))


# ---- paths ----------------------------------------------------------------------------

def detect_data_dir(candidates=None):
    """The one candidate data folder that exists. Raises if none or several do."""
    paths = [Path(c).expanduser() for c in (require("DATA_DIR_CANDIDATES") if candidates is None else candidates)]
    found = []
    for path in paths:
        if path.is_dir() and not any(_same_folder(path, other) for other in found):
            found.append(path)
    if len(found) == 1:
        return found[0]
    if not found:
        raise SettingError("None of DATA_DIR_CANDIDATES exists here. Set DATA_DIR to the data folder "
                           "(pending HDN check).")
    raise SettingError("More than one of DATA_DIR_CANDIDATES exists. Set DATA_DIR to the one that "
                       "holds the data.")


def data_dir():
    """The data folder: DATA_DIR, or the detected one when DATA_DIR is 'auto'."""
    value = require("DATA_DIR")
    return detect_data_dir() if value == "auto" else Path(value).expanduser()


def table_path(track, partition, table):
    """Where one table's file sits for one partition, from the track's FILE_PATTERN.

    The table must be in the track's SCHEMA, or be its LABEL_TABLE, since the diabetes
    label may come in a file the public docs don't list (pending kickoff docs).
    """
    chosen = track_name(track)
    if partition not in PARTITIONS:
        raise SettingError(f"The partition must be one of: {', '.join(PARTITIONS)}.")
    label_table = get(f"{chosen.upper()}_LABEL_TABLE")
    if table not in track_setting("SCHEMA", chosen) and table != label_table:
        raise SettingError(f"{chosen.upper()}_SCHEMA has no table named {table}, and it isn't "
                           f"{chosen.upper()}_LABEL_TABLE.")
    pattern = track_setting("FILE_PATTERN", chosen)
    token = track_setting("PARTITION_TOKENS", chosen)[partition]
    return data_dir() / pattern.format(partition=token, table=table)


def read_csv_options(track, table, columns=None):
    """Keyword arguments for pandas.read_csv that keep IDs and codes as text.

    Only empty cells, plus the literals in NA_LITERALS, count as missing. Pass the file's
    columns (pd.read_csv(path, nrows=0).columns): with pandas' default missing markers off,
    a column left out of na_values keeps its blank cells as text.
    """
    chosen = track_name(track)
    if columns is None:
        schema = track_setting("SCHEMA", chosen)
        if table not in schema:
            raise SettingError(f"{chosen.upper()}_SCHEMA has no table named {table}. Pass its columns.")
        columns = list(schema[table]["columns"])
    columns = [str(c) for c in columns]
    as_text = set(track_setting("ID_COLUMNS", chosen)) | set(track_setting("CODE_COLUMNS", chosen))
    literals = track_setting("NA_LITERALS", chosen)
    return {
        "dtype": {c: str for c in columns if c in as_text},
        "keep_default_na": False,
        "na_values": {c: [""] + list(literals.get(c, ())) for c in columns},
    }


def output_dir():
    """OUTPUT_DIR as an absolute path. A relative OUTPUT_DIR resolves from the current folder."""
    return Path(require("OUTPUT_DIR")).expanduser().resolve()


def row_level_dir():
    """ROW_LEVEL_DIR as an absolute path. A relative ROW_LEVEL_DIR resolves from the current folder."""
    return Path(require("ROW_LEVEL_DIR")).expanduser().resolve()


def check_output_path(path):
    """Return the absolute path for a write, or raise OutputPathError.

    A relative path is taken inside OUTPUT_DIR. The write must land inside OUTPUT_DIR and
    outside the data folder. Any folder named gcs (any case) counts as the data folder.
    """
    return _check_inside("OUTPUT_DIR", output_dir(), path)


def check_row_level_path(path):
    """Return the absolute path for a row-level write, such as test predictions, or raise OutputPathError.

    The same rules as check_output_path(), inside ROW_LEVEL_DIR. ROW_LEVEL_DIR can't be
    OUTPUT_DIR or sit inside it, and no row-level file may land inside OUTPUT_DIR, so
    copying OUTPUT_DIR never takes one. OUTPUT_DIR may sit inside ROW_LEVEL_DIR, so
    ROW_LEVEL_DIR can point at a folder the organizers name.
    """
    rows, out = row_level_dir(), output_dir()
    if rows.is_relative_to(out):
        raise OutputPathError("ROW_LEVEL_DIR must sit outside OUTPUT_DIR, so copying OUTPUT_DIR never takes a "
                              f"row-level file. ROW_LEVEL_DIR resolves to {rows}.")
    target = _check_inside("ROW_LEVEL_DIR", rows, path)
    if target.is_relative_to(out):
        raise OutputPathError(f"Row-level files can't go inside OUTPUT_DIR ({out}). Path: {target}")
    return target


# ---- helpers --------------------------------------------------------------------------

def _is_empty(value):
    return hasattr(value, "__len__") and len(value) == 0


def _open_parts(name):
    """(entries with no value, empty dict keys) for one setting."""
    meta, value = _INFO[name], globals()[name]
    if value is None:
        return [name], []
    if isinstance(value, dict):
        keys = [repr(k) for k, v in value.items() if v is None]
        if keys:
            return [f"{name}[{k}]" for k in keys], keys
    if meta.empty_is_open and _is_empty(value):
        return [name], []
    return [], []


def _has_some_value(name):
    meta, value = _INFO[name], globals()[name]
    if value is None or (meta.empty_is_open and _is_empty(value)):
        return False
    return not isinstance(value, dict) or any(v is not None for v in value.values()) or not value


def _resolve_track(track):
    chosen = track if track is not None else globals().get("TRACK")
    if chosen is not None and chosen not in TRACKS:
        raise SettingError(f"The track must be one of: {', '.join(TRACKS)}.")
    return chosen


def _names_for_track(track):
    chosen = _resolve_track(track)
    skip = {"heart": "DIABETES_", "diabetes": "HEART_"}.get(chosen)
    return [name for name in _INFO if not (skip and name.startswith(skip))]


def _missing_message(meta, what, empty=False):
    state = "is empty" if empty else "has no value yet"
    return (f"{what} {state} ({meta.status}). {meta.reason} Set it with config.configure() once it's "
            f"known. config.list_open_settings() lists every empty setting.")


def _same_folder(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _check_inside(name, folder, path):
    """The write rules for one folder setting: inside folder, and outside the data folder."""
    target = Path(path).expanduser()
    if not target.is_absolute():
        target = folder / target
    target = target.resolve()
    if _in_data_area(folder):
        raise OutputPathError(f"{name} is inside the data folder, where files can't be written. "
                              f"Set {name} to a folder outside it. {name} resolves to {folder}.")
    if _in_data_area(target):
        raise OutputPathError(f"Writes inside the data folder aren't allowed. Path: {target}")
    if target == folder or not target.is_relative_to(folder):
        raise OutputPathError(f"Writes must go inside {name} ({folder}). Path: {target}")
    return target


def _in_data_area(path):
    if any(part.lower() == "gcs" for part in path.parts):
        return True
    areas = [Path(c).expanduser() for c in (get("DATA_DIR_CANDIDATES") or ())]
    if get("DATA_DIR") not in (None, "auto"):
        areas.append(Path(get("DATA_DIR")).expanduser())
    text = str(path).lower()
    for area in areas:
        root = str(area.resolve()).lower().rstrip("/\\")
        if text == root or text.startswith(root + os.sep):
            return True
    return False
