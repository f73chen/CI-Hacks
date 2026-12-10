"""Features from windowed tables: window summaries, units, fixed-level categories, note concepts, and the schema.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. It tries out one way to turn windowed rows into
a numeric feature matrix with a schema, so encoding and unit bugs show up on fake data.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * Each heart lab and vital row carries its unit, and UNIT_MAP can list every (variable,
    unit) pair to convert. Explore's unit check lists the pairs (pending HDN check).
  * The raw GIM numeric table has no unit column, so each variable's unit comes from
    DIABETES_SOURCE_UNITS (pending organizers).
  * Lab, vital, and numeric values are numbers. Text such as "<5" becomes missing and is
    counted (pending HDN check).
  * Category values match the fixed levels exactly, case and spacing included. Values
    outside the levels are counted, then encoded as zeros (pending HDN check).
  * A note that states one value per variable can fill that variable's first, last, min,
    max, and mean, but not its count, change, or slope (pending kickoff docs).
  * Age is in years in both datasets, as the overview and the public GIM docs say
    (pending HDN check).
  * The concept flagger's rule, a cue earlier in the same sentence negates a concept,
    hasn't been checked on real notes (pending HDN check).

Open choices (settings with no default, in config.py):
  * MIN_CELL: the smallest count the report may show (pending organizers)
  * DIABETES_LABEL_COLUMN: which column is the diabetes label (pending kickoff docs)
  * HEART_FEATURE_VARIABLES: which heart tests and vital types become features
  * DIABETES_FEATURE_VARIABLES: which raw numeric variables become features
  * ADD_MISSING_INDICATORS: whether each variable gets a missing-value indicator
  * ADD_TIME_SINCE_LAST: whether each variable gets an hours-since-last-value feature
  * HEART_CATEGORY_LEVELS: fixed levels for heart categories (pending HDN check)
  * DIABETES_CATEGORY_LEVELS: fixed levels for diabetes categories (pending HDN check)
  * CONVERT_UNITS: whether values are converted into TARGET_UNITS
  * UNIT_MAP: conversion factors (pending HDN check)
  * TARGET_UNITS: the unit each variable is converted into
  * DIABETES_SOURCE_UNITS: the units of the raw GIM numeric values (pending organizers)
  * CONCEPTS: note concepts and their synonyms
  * NEGATION_CUES: the words that negate a note concept
  * HEART_STATIC_COLUMNS: which encounters columns become heart features
  * DIABETES_STATIC_COLUMNS: which encounters, demographics, and baseline columns become
    diabetes features

How to use:
    from stage1 import windows, features
    windowed = windows.window_tables(tables)
    fs = features.build_features(windowed, labels=tables["labels"],
                                 static_columns={"encounters": ("age", "sex")})  # made-up choice
    features.print_report(fs)          # suppressed counts only
    fs.X, fs.y, fs.groups, fs.partition, fs.hospital, fs.schema

FeatureSet has the same fields as fake_data.FakeModelData, so later modules can take
either. Its rows cover every partition, test included. y is NaN where there's no label.

How each table becomes features. This is one way among several [Option]:
    variables   labs, vitals, raw GIM numeric: SUMMARY_STATS over the rows in each window,
                plus optional missing indicators and hours since the last value
    static      chosen columns of encounters, demographics, and baseline: numbers as they
                are, and columns with CATEGORY_LEVELS entries as one 0/1 column per level
    categories  comorbidity, admission_reason, imaging modality, and the ECG fields: one
                0/1 column per fixed level, 1 when any row in the window has it
    counts      rows in the window for imaging, ECG, orders, and medications
    concepts    two 0/1 columns per note concept, present and absent
A one-row category (a static column or an ECG field) is missing (NaN) when the point has
no value for it. A many-row category (comorbidity, admission reason, modality) is 0 when
the point has no row. Values outside the fixed levels give 0 in every level column.

Fixed encodings depend on config only, not on the data, so building features before
the folds leaks nothing across folds. Steps fitted on data, such as imputation and
scaling, stay inside each fold's Pipeline. That also keeps model pipelines to the three
steps stage1/export_linear_model.py exports.

Summaries: first and last are the earliest and latest values, ties kept in file order.
change is last minus first, and slope is the least-squares slope per hour, from grouped
sums. Both are NaN unless the window holds 2 or more values at 2 or more distinct times.
count and missing indicators reflect care processes, so the schema tags them that way.

The schema has one dict per feature with config.FEATURE_SCHEMA_FIELDS, in column order.
build_features() doesn't apply the outcome or label-term deny-lists. leakage_checks does,
from each feature's source_column and level.

Before fitting, these checks may help, and the choice of fix stays open:
  * If a model has no penalty, exact collinearity makes its coefficients unstable. On
    fake heart data, a linear probability model on these features had coefficients near
    1e13 with LINEAR_PROBABILITY_CUTOFF "scikit-learn 1.4", against 1.28 at most for an
    L2 logistic regression. The default minimum-norm fit gave 37.8 at most on the heart
    dry run's features. Three sources showed up: level columns that sum to 1
    (drop_reference_levels() removes one per category), summaries that coincide when a
    window holds one value (first, last, min, max, and mean are then equal), and counts
    of variables charted together.
  * A feature missing in every training row, such as a change or slope when no window
    holds 2 values, makes SimpleImputer drop that column with a warning, so the fitted
    pipeline no longer matches the schema. empty_features() lists such features, and
    drop_features() removes named features from X and the schema together.
  * A missing one-row category is NaN in all its level columns. If median imputation
    fills them, the missing value becomes the majority level when one level covers more
    than half the rows, and all zeros otherwise.
  * If slopes are used, two values minutes apart give a slope far from all the others.
    In the default dry run on fake heart data, two heart rates one minute apart gave a
    slope of 1,440 per hour, which held 87% of heart_rate_slope's summed squared
    distances from the mean. One row then sets that feature's scale, and
    models.check_export_disclosure() refuses the feature when EXPORT_DOMINANCE allows
    less. A minimum time span for slopes, dropping slope from SUMMARY_STATS, and
    bounding values are options.

The concept flagger (ConceptMatcher, flag_concepts) and the unit converter
(conversion_factors, convert_value) use only the Python standard library, so the Stage 2
app could run the same code on its notes and inputs. concept_rules() gives the concept
list and negation rule as JSON-ready data, to export beside the schema.

Nothing here prints values, IDs, units read from the data, or note text. Errors name
settings, tables, columns, variables from settings, and counts.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from stage1 import config, safe_output as so, windows as win

PRESENT, ABSENT, NOT_MENTIONED = "present", "absent", "not mentioned"
CONCEPT_STATES = (PRESENT, ABSENT, NOT_MENTIONED)
MAX_NAME = 80   # the longest feature name stage1/export_linear_model.py accepts

# ---- fixed choices of this module -------------------------------------------------------
# Which static columns become features is config's HEART_STATIC_COLUMNS and
# DIABETES_STATIC_COLUMNS. build_features(static_columns=...) overrides them.
# [Docs] Units of static numeric columns. The overview and the public GIM docs give age
# in years (pending HDN check). Other static units come from DIABETES_SOURCE_UNITS or stay None.
STATIC_UNITS = {"age": "years"}
# [Option] Summaries a note can fill when it states one value per variable.
NOTE_FILLABLE_STATS = ("first", "last", "min", "max", "mean")

# [Option] How each table becomes features. See the module docstring.
TABLE_ENCODINGS = {
    "heart": {
        "encounters": {"kind": "static"},
        "labs": {"kind": "variables", "variable": "test_name", "value": "value", "unit": "unit"},
        "vitals": {"kind": "variables", "variable": "vital_type", "value": "value", "unit": "unit"},
        "comorbidities": {"kind": "categories", "columns": ("comorbidity",), "one_row": False},
        "admission_reasons": {"kind": "categories", "columns": ("admission_reason",), "one_row": False},
        "imaging": {"kind": "categories", "columns": ("modality",), "one_row": False, "count": True},
        "ecg": {"kind": "categories", "columns": ("rhythm", "st_segment", "t_wave", "q_wave", "affected_region",
                                                  "conduction_abnormality"), "one_row": True, "count": True},
        "presenting_complaint": {"kind": "concepts", "text": "complaint_text"},
    },
    "diabetes": {
        "encounters": {"kind": "static"},
        "demographics": {"kind": "static"},
        "baseline": {"kind": "static"},
        "numeric_variables": {"kind": "variables", "variable": "variable", "value": "numeric_value", "unit": None},
        "clinical_orders": {"kind": "counts"},
        "medication_admin": {"kind": "counts"},
    },
}
_PART = config.PARTITION_COLUMN
_EXTRA_STATS = ("missing", "hours_since_last")


class FeatureError(config.Stage1Error, ValueError):
    """Features can't be built as asked. Messages hold names and counts, never data values."""


class UnitError(FeatureError):
    """A value can't be converted, because a unit or conversion factor is missing."""


@dataclass(repr=False)
class FeatureSet:
    """A feature matrix with its rows' labels, groups, partitions, and schema.

    X: one row per prediction point, float columns in schema order. y: labels aligned
    with X, NaN where there's no label (the test partition), or None. groups: the CV
    groups (encounter_num for heart, PATIENT_DK for diabetes). rows: each row's
    partition, encounter, and point. report: counts behind report_tables().
    """
    track: str
    X: pd.DataFrame
    y: object
    groups: pd.Series
    partition: pd.Series
    hospital: object
    schema: list
    rows: pd.DataFrame
    report: dict
    concept_rules: object = None

    def __repr__(self):
        labelled = "none" if self.y is None else f"{int(self.y.notna().sum())} labelled"
        return (f"FeatureSet({self.track}, X {self.X.shape[0]} x {self.X.shape[1]}, y {labelled}). "
                "Use features.print_report() to see its counts.")

    def subset(self, mask):
        """The rows where mask is True, such as fs.subset(fs.partition == "train")."""
        keep = np.asarray(mask, dtype=bool)
        if keep.shape != (len(self.X),):
            raise FeatureError("The mask must have one entry per row of X.")

        def pick(series):
            return None if series is None else series[keep].reset_index(drop=True)
        return FeatureSet(self.track, self.X[keep].reset_index(drop=True), pick(self.y), pick(self.groups),
                          pick(self.partition), pick(self.hospital), [dict(f) for f in self.schema],
                          self.rows[keep].reset_index(drop=True), self.report, self.concept_rules)


# ---- building -------------------------------------------------------------------------

@so.safe_errors("build features")
def build_features(windowed, labels=None, static_columns=None, on_unmapped_unit="stop"):
    """Turn windowed tables into a FeatureSet. See the module docstring for the encodings.

    labels: the label table (HEART_ or DIABETES_LABEL_TABLE), to fill y. Without it, y is None.
    static_columns: {table: (column, ...)} for the static tables, overriding
    HEART_STATIC_COLUMNS or DIABETES_STATIC_COLUMNS. on_unmapped_unit: "stop" raises when a
    feature variable's unit has no conversion. "drop" drops those rows and counts them.
    """
    if not isinstance(windowed, win.Windowed):
        raise FeatureError("build_features takes the Windowed result of windows.window_tables().")
    if on_unmapped_unit not in ("stop", "drop"):
        raise FeatureError("on_unmapped_unit must be 'stop' or 'drop'.")
    track = windowed.track
    spec = TABLE_ENCODINGS[track]
    unknown = [t for t in windowed.tables if t not in spec]
    if unknown:
        raise FeatureError(f"No feature encoding is defined for {', '.join(unknown)}. Add one to "
                           "TABLE_ENCODINGS, or exclude the table.")
    tables = {t: windowed.tables[t] for t in spec if t in windowed.tables}
    choices, extra = _static_choices(track, tables, static_columns)
    settings = _feature_settings(track, tables, choices, extra)
    builder = _Builder(track, windowed)
    variables_done = False
    for table, frame in tables.items():
        kind = spec[table]["kind"]
        if kind == "static":
            _add_static(builder, table, frame, choices[table], settings)
        elif kind == "variables" and not variables_done:
            _add_variables(builder, tables, settings, on_unmapped_unit)
            variables_done = True
        elif kind == "categories":
            _add_categories(builder, table, frame, spec[table], settings)
        elif kind == "counts":
            _add_count(builder, table, frame)
        elif kind == "concepts":
            _add_concepts(builder, table, frame, spec[table]["text"], settings)
    return builder.finish(labels)


@so.safe_errors("attach labels")
def attach_labels(rows, label_table, track=None):
    """Labels for each row of rows, joined on the partition and encounter. Returns a float Series.

    Rows with no label row (the test partition) get NaN. Labels must be 0 or 1. A label
    table with several rows per encounter, such as a label per prediction point, needs a
    join rule this function doesn't have (pending kickoff docs).
    """
    chosen = config.track_name(track)
    enc_col = config.track_setting("ENCOUNTER_COLUMN", chosen)
    label_col = config.track_setting("LABEL_COLUMN", chosen)
    win._check_columns(label_table, "the label table", [_PART, enc_col, label_col])
    keys = win.KeyIndex(label_table.reset_index(drop=True), enc_col, "the label table")
    raw = label_table[label_col].reset_index(drop=True)
    values = pd.to_numeric(raw, errors="coerce").to_numpy(dtype=float, na_value=np.nan)
    bad = int((raw.notna().to_numpy() & ~np.isin(values, (0.0, 1.0))).sum())
    if bad:
        raise FeatureError(f"{win.count_text(bad)} {label_col} values aren't 0 or 1.")
    codes = keys.codes(rows)
    out = np.full(len(rows), np.nan)
    out[codes >= 0] = values[codes[codes >= 0]]
    return pd.Series(out, name=label_col)


# ---- the summary engine ---------------------------------------------------------------

@so.safe_errors("summarize windows")
def summarize(point_rows, variables, values, hours, n_points, variable_order, stats=None, end_hours=None,
              missing_indicators=False, hours_since_last=False):
    """Window summaries for many variables at once, vectorized with numpy. Returns {(variable, stat): array}.

    point_rows: each row's point, 0 to n_points - 1. variables: each row's variable.
    values: each row's value. hours: each row's time in hours on any one clock. Rows with
    a missing value or time, or a variable outside variable_order, are skipped. stats
    defaults to SUMMARY_STATS. end_hours: each point's prediction time on the same clock,
    needed for hours_since_last. Each array has one entry per point: NaN where a summary
    is undefined, and 0 counts where a point has no rows.
    """
    stats = tuple(config.require("SUMMARY_STATS") if stats is None else stats)
    order = pd.Index(list(variable_order))
    if not order.is_unique:
        raise FeatureError("variable_order repeats a variable.")
    p = np.asarray(point_rows, dtype=np.int64)
    v = np.asarray(values, dtype=float)
    t = np.asarray(hours, dtype=float)
    code = order.get_indexer(pd.Index(np.asarray(variables, dtype=object)))
    keep = (code >= 0) & np.isfinite(v) & np.isfinite(t) & (p >= 0) & (p < n_points)
    n_vars = max(len(order), 1)
    g = p[keep] * n_vars + code[keep]
    sort = np.lexsort((t[keep], g))   # stable, so ties keep file order
    g, t, v = g[sort], t[keep][sort], v[keep][sort]
    per_group = {}
    if g.size:
        starts = np.flatnonzero(np.r_[True, g[1:] != g[:-1]])
        ends = np.r_[starts[1:], g.size] - 1
        count = ends - starts + 1
        point, var = g[starts] // n_vars, g[starts] % n_vars
        first, last, t_first, t_last = v[starts], v[ends], t[starts], t[ends]
        spread = (count >= 2) & (t_last > t_first)
        sums = np.add.reduceat(v, starts)
        per_group = {"first": first, "last": last, "min": np.minimum.reduceat(v, starts),
                     "max": np.maximum.reduceat(v, starts), "mean": sums / count, "count": count.astype(float),
                     "change": np.where(spread, last - first, np.nan)}
        if "slope" in stats:
            dt = t - np.repeat(np.add.reduceat(t, starts) / count, count)
            dv = v - np.repeat(sums / count, count)
            sxy, sxx = np.add.reduceat(dt * dv, starts), np.add.reduceat(dt * dt, starts)
            with np.errstate(divide="ignore", invalid="ignore"):
                per_group["slope"] = np.where(spread, sxy / sxx, np.nan)
        if hours_since_last:
            if end_hours is None:
                raise FeatureError("hours_since_last needs end_hours, each point's prediction time.")
            per_group["hours_since_last"] = np.asarray(end_hours, dtype=float)[point] - t_last
    else:
        point = var = np.zeros(0, dtype=np.int64)
    wanted = list(stats) + (["hours_since_last"] if hours_since_last else [])
    out = {}
    for j, name in enumerate(order):
        sel = var == j
        rows = point[sel]
        for stat in wanted:
            arr = np.zeros(n_points) if stat == "count" else np.full(n_points, np.nan)
            if rows.size:
                arr[rows] = per_group[stat][sel]
            out[(name, stat)] = arr
        if missing_indicators:
            arr = np.ones(n_points)
            arr[rows] = 0.0
            out[(name, "missing")] = arr
    return out


@so.safe_errors("encode fixed levels")
def encode_levels(values, levels, owners, n_owners, one_row=True):
    """0/1 columns for fixed levels. Returns (an n_owners x len(levels) array, counts).

    values: one category value per row. owners: each row's owner, such as an encounter
    row, from 0 to n_owners - 1. A level's column is 1 when any of the owner's rows has
    that level. one_row=True: an owner with no value is missing (NaN in every column).
    one_row=False: an owner with no row has 0s. Values outside the levels give 0s and are
    counted. Numbers match numbers (1 matches 1.0). Other levels match as exact text.
    """
    lv = list(levels)
    if not lv:
        raise FeatureError("A level list must hold at least one level.")
    raw = values if isinstance(values, pd.Series) else pd.Series(values)
    raw = raw.reset_index(drop=True)
    owners = np.asarray(owners, dtype=np.int64)
    numeric = all(isinstance(x, (int, float, np.number)) and not isinstance(x, (bool, np.bool_)) for x in lv)
    if numeric:
        index = pd.Index([float(x) for x in lv])
        found = pd.to_numeric(raw, errors="coerce").to_numpy(dtype=float, na_value=np.nan)
    else:
        index = pd.Index([str(x) for x in lv])
        found = np.where(raw.notna().to_numpy(), raw.astype(str).to_numpy(dtype=object), None)
    if not index.is_unique:
        raise FeatureError("A level list repeats a level.")
    position = index.get_indexer(pd.Index(found))
    has_value = raw.notna().to_numpy() & ~win._blank(raw).to_numpy()
    matched = has_value & (position >= 0)
    out = np.full((n_owners, len(lv)), np.nan if one_row else 0.0)
    if one_row:
        out[np.unique(owners[has_value])] = 0.0
    out[owners[matched], position[matched]] = 1.0
    counts = {"in_levels": int(matched.sum()), "outside_levels": int((has_value & ~matched).sum()),
              "missing": int((~has_value).sum())}
    return out, counts


# ---- units (plain Python) ---------------------------------------------------------------

def conversion_factors(variable, from_unit, to_unit, unit_map=None):
    """(scale, offset) that convert a variable from one unit to another, so new = value * scale + offset.

    The same unit needs no entry. Any other pair needs an entry (variable, from_unit,
    to_unit) in UNIT_MAP, or in unit_map when given. Plain Python, for Stage 2 reuse.
    The error names the variable and the target unit, not the unit converted from.
    """
    if from_unit == to_unit:
        return 1.0, 0.0
    table = config.get("UNIT_MAP") if unit_map is None else unit_map
    entry = (table or {}).get((variable, from_unit, to_unit))
    if entry is None:
        raise UnitError(f"UNIT_MAP has no entry converting {variable} into {to_unit} from one of its units.")
    ok = (isinstance(entry, (tuple, list)) and len(entry) == 2
          and all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in entry)
          and entry[0] != 0)
    if not ok:
        raise UnitError(f"A UNIT_MAP entry for {variable} isn't (scale, offset) with a non-zero scale.")
    return float(entry[0]), float(entry[1])


def convert_value(value, variable, from_unit, to_unit, unit_map=None):
    """One value converted with conversion_factors(). None and NaN pass through. Plain Python."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return value
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise UnitError(f"convert_value needs a number or None for {variable}.")
    scale, offset = conversion_factors(variable, from_unit, to_unit, unit_map)
    return float(value) * scale + offset


@so.safe_errors("convert units")
def convert_values(variables, units, values, targets=None, unit_map=None, on_unmapped="stop"):
    """Convert many values into their variables' target units. Returns (values, kept, counts).

    targets: {variable: unit}, TARGET_UNITS by default. A row whose unit is missing, or
    whose (variable, unit, target) has no UNIT_MAP entry, raises UnitError ("stop") or is
    left out of kept ("drop"). counts: {variable: {"as_is", "converted", "unmapped"}}.
    """
    goal = config.require("TARGET_UNITS") if targets is None else targets
    names = np.asarray(variables, dtype=object)
    scale, offset, mapped, _ = _resolve_units(names, units, True, goal, unit_map)
    if on_unmapped == "stop":
        _stop_on_unmapped(names, mapped, True)
    changed = mapped & ((scale != 1.0) | (offset != 0.0))
    counts = {name: {"as_is": int((sel & mapped & ~changed).sum()), "converted": int((sel & changed).sum()),
                     "unmapped": int((sel & ~mapped).sum())}
              for name, sel in ((n, names == n) for n in pd.unique(names))}
    return np.asarray(values, dtype=float) * scale + offset, mapped, counts


def _resolve_units(variables, units, convert, targets, unit_map):
    """Per-row (scale, offset), whether each row's unit is usable, and each variable's final unit.

    convert=False checks that each variable has a single unit and converts nothing. It
    raises UnitError when a variable mixes units.
    """
    var = np.asarray(variables, dtype=object)
    unit = np.asarray(units, dtype=object)
    if var.size == 0:
        return np.ones(0), np.zeros(0), np.ones(0, dtype=bool), {}
    ids = pd.DataFrame({"v": var, "u": unit}).groupby(["v", "u"], sort=False, dropna=False).ngroup().to_numpy()
    _, first = np.unique(ids, return_index=True)
    scale, offset = np.ones(first.size), np.zeros(first.size)
    mapped = np.ones(first.size, dtype=bool)
    units_seen = {}
    for j, row in enumerate(first):
        name, u = var[row], unit[row]
        if u is None or (isinstance(u, float) and math.isnan(u)):
            mapped[j] = False
        elif not convert:
            units_seen.setdefault(name, set()).add(u)
        else:
            try:
                scale[j], offset[j] = conversion_factors(name, u, targets[name], unit_map)
            except UnitError:
                mapped[j] = False
    if convert:
        final = {name: targets[name] for name in pd.unique(var)}
    else:
        mixed = sorted(str(name) for name, seen in units_seen.items() if len(seen) > 1)
        if mixed:
            raise UnitError(f"With CONVERT_UNITS False, these feature variables mix units: {', '.join(mixed)}. "
                            "Their summaries would mix units too. Set CONVERT_UNITS, TARGET_UNITS, and UNIT_MAP.")
        final = {name: next(iter(seen)) for name, seen in units_seen.items()}
    return scale[ids], offset[ids], mapped[ids], final


def _stop_on_unmapped(names, mapped, convert):
    """Raise UnitError naming each variable with rows whose unit can't be used, with counts."""
    if mapped.all():
        return
    detail = ", ".join(f"{name} ({win.count_text(int((names == name)[~mapped].sum()))} rows)"
                       for name in pd.unique(names[~mapped]))
    what = "no unit, or a unit with no UNIT_MAP entry into its TARGET_UNITS unit" if convert else "no unit"
    raise UnitError(f"Some rows of feature variables have {what}: {detail}. Explore's unit check lists the units "
                    "with suppressed counts. Add UNIT_MAP entries, or pass on_unmapped_unit='drop'.")


# ---- note concepts (plain Python) -------------------------------------------------------

class ConceptMatcher:
    """Flags concepts in note text as present, absent (negated), or not mentioned. Plain Python.

    concepts: {name: (synonym, ...)}, CONCEPTS by default. negation_cues: NEGATION_CUES by
    default. Each concept matches its name and each synonym as whole words, ignoring case,
    with spaces or hyphens between words. Sentences end at . ! or ? followed by a space,
    and at semicolons and line breaks. A mention is negated when a cue ends earlier in the
    same sentence. A concept is present when any mention isn't negated, absent when every
    mention is negated, and not mentioned otherwise. Words such as "but" don't end a cue's
    reach, so "no fever but chest pain" marks chest pain absent.
    """
    _SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|[;\n\r]+")

    def __init__(self, concepts=None, negation_cues=None):
        concepts = config.require("CONCEPTS") if concepts is None else concepts
        cues = config.require("NEGATION_CUES") if negation_cues is None else negation_cues
        if not (isinstance(concepts, dict) and concepts and all(
                isinstance(k, str) and k.strip() and isinstance(s, (list, tuple))
                and all(isinstance(x, str) and x.strip() for x in s) for k, s in concepts.items())):
            raise FeatureError("concepts must map each concept name to a list of non-empty synonyms.")
        if not (isinstance(cues, (list, tuple)) and cues and all(isinstance(c, str) and c.strip() for c in cues)):
            raise FeatureError("negation_cues must be a list of non-empty strings.")
        self.concepts = {name: tuple(synonyms) for name, synonyms in concepts.items()}
        self.cues = tuple(cues)
        self._patterns = {name: re.compile("|".join(_phrase(term) for term in (name,) + synonyms), re.IGNORECASE)
                          for name, synonyms in self.concepts.items()}
        self._cue = re.compile("|".join(_phrase(cue) for cue in self.cues), re.IGNORECASE)

    def flag(self, text):
        """{concept: state} for one note. Raises FeatureError, without the text, if it isn't a string."""
        if not isinstance(text, str):
            raise FeatureError("Note text must be a string.")
        states = dict.fromkeys(self.concepts, NOT_MENTIONED)
        for sentence in self._SENTENCE_BREAK.split(text):
            if not sentence:
                continue
            cue = self._cue.search(sentence)
            cue_end = cue.end() if cue else None
            for name, pattern in self._patterns.items():
                if states[name] == PRESENT:
                    continue
                for mention in pattern.finditer(sentence):
                    if cue_end is not None and cue_end <= mention.start():
                        states[name] = ABSENT
                    else:
                        states[name] = PRESENT
                        break
        return states


def flag_concepts(text, concepts=None, negation_cues=None):
    """{concept: "present", "absent", or "not mentioned"} for one note. Plain Python."""
    return ConceptMatcher(concepts, negation_cues).flag(text)


def flag_notes(texts, concepts=None, negation_cues=None):
    """flag_concepts() for many notes, with one compiled matcher. Missing notes give None."""
    matcher = ConceptMatcher(concepts, negation_cues)
    return [matcher.flag(text) if isinstance(text, str) and text.strip() else None for text in texts]


def concept_rules(concepts=None, negation_cues=None):
    """The concept list and negation rule as JSON-ready data, to export beside the schema."""
    matcher = ConceptMatcher(concepts, negation_cues)
    return {"concepts": {name: list(synonyms) for name, synonyms in matcher.concepts.items()},
            "negation_cues": list(matcher.cues),
            "states": list(CONCEPT_STATES),
            "rule": ("Whole words, ignoring case. A concept matches its name or a synonym. A mention is negated "
                     "when a negation cue ends earlier in the same sentence. Present if any mention isn't "
                     "negated, absent if all are, not mentioned otherwise.")}


def _phrase(term):
    words = [re.escape(w) for w in re.split(r"[\s\-]+", term.strip()) if w]
    if not words:
        raise FeatureError("A concept term or negation cue has no words, only spaces or hyphens.")
    return r"(?<!\w)" + r"[\s\-]+".join(words) + r"(?!\w)"


# ---- reports ----------------------------------------------------------------------------

@so.safe_errors("build the feature report")
def report_tables(fs, min_cell=None):
    """The feature report as tables marked aggregate, with small counts suppressed.

    Returns a dict of DataFrames: "features" (how many features of each kind), and when
    they apply "variables" (rows by unit handling), "static" and "categories" (values by
    how they were read), "concepts" (points by concept state), and "labels".
    """
    k = win._min_cell(min_cell)
    report = fs.report
    kinds = pd.DataFrame([{"kind": kind, "features": sum(f["kind"] == kind for f in fs.schema),
                           "note_fillable": sum(f["kind"] == kind and bool(f["note_fillable"]) for f in fs.schema)}
                          for kind in config.FEATURE_KINDS])
    out = {"features": so.mark_aggregate(kinds)}
    sections = (("variables", "variable"), ("static", "column"), ("categories", "column"), ("concepts", "concept"))
    for name, label in sections:
        if report.get(name):
            out[name] = win._suppressed_row_table(list(report[name].items()), label, k)
    if report.get("labels"):
        out["labels"] = win._suppressed_row_table([("all rows", report["labels"])], "rows", k)
    return out


def print_report(fs, min_cell=None):
    """Print the feature report: feature counts by kind, then suppressed counts."""
    titles = {"features": "Features by kind", "variables": "Variable rows by unit handling",
              "static": "Static numeric values", "categories": "Category values against the fixed levels",
              "concepts": "Points by note concept state", "labels": "Rows with and without a label"}
    for name, table in report_tables(fs, min_cell).items():
        so.print_table(table, title=titles.get(name, name))
        print()


def drop_reference_levels(fs):
    """A copy of fs without the first level's column for each one-row category.

    A one-row category (a static column with fixed levels, or an ECG field) gets one 0/1
    column per level, and those columns sum to 1 wherever the value is known. With an
    intercept, that's exact collinearity. Penalized models and trees cope with it. An
    unpenalized linear model gave coefficients near 1e13 in tests. That was the linear
    probability model with LINEAR_PROBABILITY_CUTOFF "scikit-learn 1.4". The default
    minimum-norm fit gave 37.8 at most on the heart dry run's features, and 36.6 after
    this function. In this copy, the first level in CATEGORY_LEVELS is the reference.
    Summaries and counts can be collinear too. See the module docstring.
    """
    one_row = {t for t, spec in TABLE_ENCODINGS[fs.track].items()
               if spec["kind"] == "static" or spec.get("one_row")}
    groups = {}
    for entry in fs.schema:
        if entry["kind"] != "note_concept" and entry["level"] is not None and entry["source_table"] in one_row:
            groups.setdefault((entry["source_table"], entry["source_column"]), []).append(entry["name"])
    drop = {names[0] for names in groups.values()}
    schema = []
    for entry in fs.schema:
        if entry["name"] not in drop:
            schema.append(dict(entry, position=len(schema)))
    keep = [entry["name"] for entry in schema]
    return FeatureSet(fs.track, fs.X[keep].copy(), fs.y, fs.groups, fs.partition, fs.hospital, schema, fs.rows,
                      fs.report, fs.concept_rules)


def drop_features(fs, names):
    """A copy of fs without the named features, with the schema's positions renumbered.

    Dropping from X and the schema together keeps them in step for the exporter, which
    checks that each feature's schema position matches its column. Which features to
    drop is the caller's choice.
    """
    drop = {str(name) for name in names}
    unknown = sorted(drop - {str(c) for c in fs.X.columns})
    if unknown:
        raise FeatureError(f"There are no features named {', '.join(unknown)}.")
    schema = [dict(entry) for entry in fs.schema if entry["name"] not in drop]
    for position, entry in enumerate(schema):
        entry["position"] = position
    keep = [entry["name"] for entry in schema]
    return FeatureSet(fs.track, fs.X[keep].copy(), fs.y, fs.groups, fs.partition, fs.hospital, schema, fs.rows,
                      fs.report, fs.concept_rules)


def empty_features(fs, mask=None):
    """Names of features with no observed value in the rows (all, or where mask is True).

    SimpleImputer(strategy="median") drops such a column with a warning when it's fitted,
    so the fitted pipeline would no longer match the schema, and the exporter would refuse
    it. A change or slope with no window holding 2 values is one example.
    """
    X = fs.X if mask is None else fs.X[np.asarray(mask, dtype=bool)]
    return [str(name) for name in X.columns if not np.isfinite(X[name].to_numpy(dtype=float)).any()]


@so.safe_errors("find rare features")
def rare_features(fs, mask=None, min_cell=None):
    """Names of features whose rows (all, or where mask is True) describe a small group.

    A feature is listed when it has fewer than MIN_CELL non-missing values, or, for a 0/1
    feature, fewer than MIN_CELL ones or zeros. Exported medians, means, and scales of
    such a feature could describe a few patients. Merging rare levels or dropping the
    feature are options.
    """
    k = win._min_cell(min_cell)
    X = fs.X if mask is None else fs.X[np.asarray(mask, dtype=bool)]
    out = []
    for name in X.columns:
        values = X[name].to_numpy(dtype=float)
        present = values[np.isfinite(values)]
        binary = present.size > 0 and np.isin(present, (0.0, 1.0)).all()
        ones = int((present == 1.0).sum())
        if present.size < k or (binary and (ones < k or present.size - ones < k)):
            out.append(name)
    return out


# ---- builder internals --------------------------------------------------------------------

class _Builder:
    """Collects feature columns and schema entries in order."""

    def __init__(self, track, windowed):
        self.track = track
        self.windowed = windowed
        self.points = windowed.points
        self.n = len(windowed.points)
        self.enc_rows = windowed.points[win.ENCOUNTER_ROW].to_numpy(dtype=np.int64)
        sizes = [int(self.enc_rows.max()) + 1 if self.n else 0]
        sizes += [int(f[win.ENCOUNTER_ROW].max()) + 1 for f in windowed.tables.values()
                  if win.ENCOUNTER_ROW in f.columns and len(f)]
        self.n_enc = max(sizes)
        self.care_tables = set(config.track_setting("CARE_PROCESS_TABLES", track))
        self.columns, self.schema = {}, []
        self.report = {"variables": {}, "static": {}, "categories": {}, "concepts": {}}
        self.concept_rules = None

    def add(self, name, values, unit, kind, table, column, variable=None, level=None, fillable=False):
        if name in self.columns:
            raise FeatureError(f"Two features would share the name {name}. Choose a column or variable "
                               "from one table only, or rename one.")
        if len(name) > MAX_NAME:
            raise FeatureError(f"The feature name starting {name[:40]} is longer than {MAX_NAME} characters.")
        self.columns[name] = np.asarray(values, dtype=float)
        entry = (name, len(self.schema), unit, kind, table, column, variable, level, bool(fillable))
        self.schema.append(dict(zip(config.FEATURE_SCHEMA_FIELDS, entry)))

    def per_point(self, by_encounter):
        """Spread per-encounter values to every point of each encounter."""
        return np.asarray(by_encounter)[self.enc_rows]

    def finish(self, labels):
        points = self.points
        enc_col = config.track_setting("ENCOUNTER_COLUMN", self.track)
        group_col = config.track_setting("GROUP_COLUMN", self.track)
        keep = [_PART, enc_col, win.POINT_COLUMN] + ([win.INDEX_HOURS] if win.INDEX_HOURS in points.columns else [])
        rows = points[keep].reset_index(drop=True)
        X = pd.DataFrame(self.columns, index=pd.RangeIndex(self.n)) if self.columns else pd.DataFrame(
            index=pd.RangeIndex(self.n))
        hospital_col = config.get("HEART_HOSPITAL_COLUMN")
        hospital = (points[hospital_col].reset_index(drop=True)
                    if self.track == "heart" and hospital_col in points.columns else None)
        y = None
        if labels is not None:
            y = attach_labels(rows, labels, self.track)
            has = y.notna().to_numpy()
            self.report["labels"] = {"labelled": int(has.sum()), "no_label": int((~has).sum())}
        report = {name: part for name, part in self.report.items() if part}
        return FeatureSet(self.track, X, y, points[group_col].reset_index(drop=True),
                          points[_PART].reset_index(drop=True), hospital, self.schema, rows, report,
                          self.concept_rules)


def _static_choices(track, tables, static_columns):
    """The static columns chosen for each included static table, and lines for any not chosen."""
    setting = f"{track.upper()}_STATIC_COLUMNS"
    configured = config.get(setting) or {}
    given = static_columns or {}
    static_tables = [t for t, spec in TABLE_ENCODINGS[track].items() if spec["kind"] == "static"]
    unknown = [str(t) for t in given if t not in static_tables]
    if unknown:
        raise FeatureError(f"static_columns names {', '.join(unknown)}, but the {track} static tables are "
                           f"{', '.join(static_tables)}.")
    choices, missing = {}, []
    for table in tables:
        if TABLE_ENCODINGS[track][table]["kind"] != "static":
            continue
        chosen = given.get(table, configured.get(table))
        if chosen is None:
            missing.append(f"  {setting}[{table!r}] ({config.info(setting).status}): which {table} columns become "
                           f"features. Set it with config.configure(), or pass static_columns={{{table!r}: (...)}}.")
            continue
        if isinstance(chosen, str) or not all(isinstance(c, str) and c for c in chosen):
            raise FeatureError(f"The static columns for {table} must be a list of column names.")
        choices[table] = tuple(chosen)
    return choices, missing


def _feature_settings(track, tables, choices, extra):
    """Read every setting this build needs, raising one error that names all the empty ones."""
    prefix = track.upper()
    spec = TABLE_ENCODINGS[track]
    kinds = {t: spec[t]["kind"] for t in tables}
    levels_name = f"{prefix}_CATEGORY_LEVELS"
    levels = config.get(levels_name) or {}
    requests = []
    if "variables" in kinds.values():
        requests += [(f"{prefix}_FEATURE_VARIABLES", None), ("SUMMARY_STATS", None),
                     ("ADD_MISSING_INDICATORS", None), ("ADD_TIME_SINCE_LAST", None), ("CONVERT_UNITS", None)]
        if config.get("CONVERT_UNITS") is True:
            requests.append(("TARGET_UNITS", None))
    columns = [c for t in tables if kinds[t] == "categories" for c in spec[t]["columns"]]
    columns += [c for cols in choices.values() for c in cols if c in levels]
    for column in columns:
        if column not in levels:
            raise FeatureError(f"{levels_name} has no entry for {column}. Add its fixed levels "
                               "(explore lists the values with suppressed counts).")
        if (levels_name, column) not in requests:
            requests.append((levels_name, column))
    if "concepts" in kinds.values():
        requests += [("CONCEPTS", None), ("NEGATION_CUES", None)]
    values = win.require_all(requests, extra)
    values["levels"] = {column: values[(levels_name, column)] for column in columns}
    return values


def _add_static(builder, table, frame, columns, settings):
    track = builder.track
    enc_col = config.track_setting("ENCOUNTER_COLUMN", track)
    blocked = set(config.never_print_columns()) | {_PART, enc_col, config.track_setting("GROUP_COLUMN", track),
                                                    win.ENCOUNTER_ROW}
    if track == "heart":
        blocked.add(config.require("HEART_INDEX_TIME_COLUMN"))
    bad = [c for c in columns if c in blocked]
    if bad:
        raise FeatureError(f"{', '.join(bad)} can't be static features, since they hold identifiers, times, "
                           "partitions, or free text.")
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise FeatureError(f"{table} has no column {', '.join(missing)}.")
    owners = frame[win.ENCOUNTER_ROW].to_numpy(dtype=np.int64)
    repeats = int(len(owners) - np.unique(owners).size)
    if repeats:
        raise FeatureError(f"{table} has {win.count_text(repeats)} rows that repeat an encounter, so its "
                           "columns can't be static features as they are.")
    care = table in builder.care_tables
    kind = "care_process" if care else "measured"
    for column in columns:
        if column in settings["levels"]:
            levels = settings["levels"][column]
            matrix, counts = encode_levels(frame[column], levels, owners, builder.n_enc, one_row=True)
            builder.report["categories"][f"{table}.{column}"] = counts
            for j, level in enumerate(levels):
                builder.add(f"{_slug(column)}_{_slug_level(column, level, j)}", builder.per_point(matrix[:, j]),
                            "0/1", kind, table, column, level=level, fillable=not care)
            continue
        raw = frame[column].reset_index(drop=True)
        numbers = pd.to_numeric(raw, errors="coerce").to_numpy(dtype=float, na_value=np.nan)
        present = raw.notna().to_numpy() & ~win._blank(raw).to_numpy()
        not_numeric = int((present & ~np.isfinite(numbers)).sum())
        if present.any() and not_numeric == int(present.sum()):
            raise FeatureError(f"{table}.{column} isn't numeric and has no entry in "
                               f"{track.upper()}_CATEGORY_LEVELS, so it can't be encoded.")
        builder.report["static"][f"{table}.{column}"] = {
            "numeric": int(np.isfinite(numbers).sum()), "missing": int((~present).sum()), "not_numeric": not_numeric}
        by_encounter = np.full(builder.n_enc, np.nan)
        finite = np.isfinite(numbers)
        by_encounter[owners[finite]] = numbers[finite]
        unit = STATIC_UNITS.get(column)
        if unit is None and track == "diabetes":
            unit = (config.get("DIABETES_SOURCE_UNITS") or {}).get(column)
        builder.add(_slug(column), builder.per_point(by_encounter), unit, kind, table, column, fillable=not care)


def _add_variables(builder, tables, settings, on_unmapped):
    track = builder.track
    spec = TABLE_ENCODINGS[track]
    wanted = list(settings[f"{track.upper()}_FEATURE_VARIABLES"])
    if len(set(wanted)) != len(wanted):
        raise FeatureError(f"{track.upper()}_FEATURE_VARIABLES repeats a variable.")
    stats = tuple(settings["SUMMARY_STATS"])
    convert = settings["CONVERT_UNITS"]
    targets = settings.get("TARGET_UNITS") or {}
    if convert:
        no_target = [v for v in wanted if v not in targets]
        if no_target:
            raise UnitError(f"CONVERT_UNITS is True, but TARGET_UNITS has no unit entry for {', '.join(no_target)}.")
    parts, source_of = [], {}
    for table, frame in tables.items():
        enc = spec[table]
        if enc["kind"] != "variables":
            continue
        cols = [enc["variable"], enc["value"]] + ([enc["unit"]] if enc["unit"] else [])
        win._check_columns(frame, table, cols)
        sel = frame[enc["variable"]].isin(wanted).to_numpy()
        found = pd.unique(frame.loc[sel, enc["variable"]].to_numpy(dtype=object))
        for name in found:
            if name in source_of:
                raise FeatureError(f"{name} appears in both {source_of[name]} and {table}. Variables need one "
                                   "source table.")
            source_of[name] = table
        part = frame.loc[sel].reset_index(drop=True)
        units = part[enc["unit"]] if enc["unit"] else None
        parts.append((table, enc, part, units))
    absent = [v for v in wanted if v not in source_of]
    if absent:
        raise FeatureError(f"These feature variables have no rows inside any window: {', '.join(absent)}. Check "
                           "their spelling against the data, and that their table is included.")
    names = np.concatenate([p[enc["variable"]].to_numpy(dtype=object) for _, enc, p, _ in parts])
    raw_values = pd.concat([p[enc["value"]].reset_index(drop=True) for _, enc, p, _ in parts if len(p)],
                           ignore_index=True) if any(len(p) for _, _, p, _ in parts) else pd.Series([], dtype=float)
    values = pd.to_numeric(raw_values, errors="coerce").to_numpy(dtype=float, na_value=np.nan)
    present = raw_values.notna().to_numpy() & ~win._blank(raw_values).to_numpy()
    not_numeric = present & ~np.isfinite(values)
    hours = np.concatenate([p[win.HOURS_FROM_INDEX].to_numpy(dtype=float) for _, _, p, _ in parts])
    point_rows = np.concatenate([p[win.POINT_ROW].to_numpy(dtype=np.int64) for _, _, p, _ in parts])
    for name in wanted:   # rows with no usable number, counted before any unit is looked at
        sel = names == name
        builder.report["variables"][name] = {"missing_value": int((sel & ~present).sum()),
                                             "not_numeric": int((sel & not_numeric).sum())}
    valued = np.flatnonzero(present & ~not_numeric)   # only rows with a number need a unit
    names, values, hours, point_rows = names[valued], values[valued], hours[valued], point_rows[valued]
    if track == "heart":
        units = np.concatenate([u.to_numpy(dtype=object) for _, _, _, u in parts])[valued]
        scale, offset, mapped, final = _resolve_units(names, units, convert, targets, None)
    else:
        source_units = config.get("DIABETES_SOURCE_UNITS") or {}
        if convert:
            no_source = [v for v in wanted if v not in source_units]
            if no_source:
                raise UnitError(f"CONVERT_UNITS is True, but DIABETES_SOURCE_UNITS has no unit for "
                                f"{', '.join(no_source)}.")
            units = np.array([source_units[n] for n in names], dtype=object)
            scale, offset, mapped, final = _resolve_units(names, units, True, targets, None)
        else:
            scale, offset, mapped = np.ones(names.size), np.zeros(names.size), np.ones(names.size, dtype=bool)
            final = {n: source_units.get(n) for n in wanted}
    if on_unmapped == "stop":
        _stop_on_unmapped(names, mapped, convert)
    converted = values * scale + offset
    use = mapped & np.isfinite(converted)
    changed = (scale != 1.0) | (offset != 0.0)
    for name in wanted:
        sel = names == name
        builder.report["variables"][name].update({
            "as_is": int((sel & use & ~changed).sum()), "converted": int((sel & use & changed).sum()),
            "unmapped_unit": int((sel & ~mapped).sum())})
    summaries = summarize(point_rows[use], names[use], converted[use], hours[use], builder.n, wanted, stats,
                          end_hours=builder.points[win.WINDOW_END].to_numpy(dtype=float),
                          missing_indicators=settings["ADD_MISSING_INDICATORS"],
                          hours_since_last=settings["ADD_TIME_SINCE_LAST"])
    time_columns = builder.windowed.time_columns
    for name in wanted:
        table = source_of[name]
        value_col = spec[table]["value"]
        unit = final.get(name)
        for stat in stats + tuple(s for s in _EXTRA_STATS if (name, s) in summaries):
            if stat == "count":
                kind, stat_unit, column = "care_process", "count", value_col
            elif stat == "missing":
                kind, stat_unit, column = "care_process", "0/1", value_col
            elif stat == "hours_since_last":
                kind, stat_unit, column = "care_process", "hours", time_columns.get(table, value_col)
            else:
                kind, column = "measured", value_col
                stat_unit = (f"{unit}/hour" if unit else None) if stat == "slope" else unit
            fillable = kind == "measured" and stat in NOTE_FILLABLE_STATS
            builder.add(f"{_slug(name)}_{stat}", summaries[(name, stat)], stat_unit, kind, table, column,
                        variable=name, fillable=fillable)


def _add_categories(builder, table, frame, enc, settings):
    care = table in builder.care_tables
    kind = "care_process" if care else "measured"
    win._check_columns(frame, table, list(enc["columns"]))
    owners = frame[win.POINT_ROW].to_numpy(dtype=np.int64) if win.POINT_ROW in frame.columns else None
    by_point = owners is not None
    if not by_point:
        owners = frame[win.ENCOUNTER_ROW].to_numpy(dtype=np.int64)
    size = builder.n if by_point else builder.n_enc
    for column in enc["columns"]:
        levels = settings["levels"][column]
        matrix, counts = encode_levels(frame[column], levels, owners, size, one_row=enc["one_row"])
        builder.report["categories"][f"{table}.{column}"] = counts
        for j, level in enumerate(levels):
            values = matrix[:, j] if by_point else builder.per_point(matrix[:, j])
            builder.add(f"{_slug(column)}_{_slug_level(column, level, j)}", values, "0/1", kind, table, column,
                        level=level, fillable=not care)
    if enc.get("count"):
        _add_count(builder, table, frame)


def _add_count(builder, table, frame):
    rows = frame[win.POINT_ROW].to_numpy(dtype=np.int64)
    counts = np.bincount(rows, minlength=builder.n).astype(float) if rows.size else np.zeros(builder.n)
    column = builder.windowed.time_columns.get(table, win.POINT_ROW)
    builder.add(f"{table}_count", counts, "count", "care_process", table, column)


def _add_concepts(builder, table, frame, text_col, settings):
    win._check_columns(frame, table, [text_col])
    matcher = ConceptMatcher(settings["CONCEPTS"], settings["NEGATION_CUES"])
    builder.concept_rules = concept_rules(settings["CONCEPTS"], settings["NEGATION_CUES"])
    owners = frame[win.ENCOUNTER_ROW].to_numpy(dtype=np.int64)
    names = list(matcher.concepts)
    rank = {NOT_MENTIONED: 0, ABSENT: 1, PRESENT: 2}   # several notes: present beats absent beats unmentioned
    best = {n: np.full(builder.n_enc, -1, dtype=np.int64) for n in names}   # -1: no note
    for owner, text in zip(owners, frame[text_col].tolist()):
        if not (isinstance(text, str) and text.strip()):
            continue
        for name, state in matcher.flag(text).items():
            best[name][owner] = max(best[name][owner], rank[state])
    for name in names:
        state = builder.per_point(best[name])
        has_note = state >= 0
        p = np.where(has_note, (state == 2).astype(float), np.nan)
        a = np.where(has_note, (state == 1).astype(float), np.nan)
        builder.report["concepts"][name] = {"present": int((state == 2).sum()), "absent": int((state == 1).sum()),
                                            "not_mentioned": int((state == 0).sum()), "no_note": int((~has_note).sum())}
        builder.add(f"note_{_slug(name)}_present", p, "0/1", "note_concept", table, text_col, level=name,
                    fillable=True)
        builder.add(f"note_{_slug(name)}_absent", a, "0/1", "note_concept", table, text_col, level=name,
                    fillable=True)


def _slug(text):
    slug = re.sub(r"[^0-9a-z]+", "_", str(text).lower()).strip("_")
    if not slug:
        raise FeatureError("A name has no letters or digits to build a feature name from.")
    return slug


def _slug_level(column, level, position):
    slug = re.sub(r"[^0-9a-z]+", "_", str(level).lower()).strip("_")
    if not slug:
        raise FeatureError(f"Level {position + 1} of {column} has no letters or digits to name its column.")
    return slug
