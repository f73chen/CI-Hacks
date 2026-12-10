"""Leakage stop checks and review flags, run on windows, folds, feature schemas, and scores.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. It looks for the leaks the rubric calls a major
flaw, stops the run when it finds one, and flags patterns for a person to review.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * Each feature has a schema entry with config.FEATURE_SCHEMA_FIELDS, and its
    source_table and source_column name the raw column behind it. The feature builder
    has to fill them, or the outcome check stops for want of a source.
  * Outcome and discharge columns are the ones in HEART_OUTCOME_COLUMNS and
    DIABETES_OUTCOME_COLUMNS, plus the label column, and the whole label table when it
    isn't an input table. The diabetes label may add more (pending kickoff docs).
  * The heart label is acute MI present at presentation, so HEART_LABEL_TERMS names it.
    Terms match as whole words, ignoring case, and plurals match only when listed
    (pending kickoff docs). Broader terms, such as ACS, also cover other diagnoses, so
    denying them is a separate choice, HEART_BROADER_LABEL_TERMS. While it has no value,
    EXAMPLE_BROADER_LABEL_TERMS are denied.
  * A window includes its start. WINDOW_END_INCLUSIVE decides its end (pending kickoff docs).
    As in windows.py, the start applies to when a value was measured, and the end to when
    it was available, after any lag.
  * Times are recorded no finer than a few microseconds, so an offset within
    windows.EDGE_HOURS of a window edge counts as on the edge (pending HDN check).
  * The diabetes lab lag applies to raw numeric values only, in case their time is the
    collection time (pending organizers).
  * PATIENT_DK is present in every GIM partition, and patients repeat across partitions,
    since the organizers split by encounter (pending HDN check).
  * The heart data has no patient ID, so patients shared between partitions can't be
    counted for heart (pending HDN check).
  * GIM data comes from one hospital, so the hospital-only screen applies to heart only
    (pending HDN check).
  * A model fitted on training rows alone scores each held-out row on its own. That holds
    for scikit-learn pipelines, and the held-out isolation check relies on it.
  * With no signal, out-of-fold AUROC centres on 0.5. check_shuffled_labels gives each
    test fold its share of the shuffled events, so training event rates match across
    folds. Shares are whole events, so with many folds and few rows a small lean below
    0.5 remains. A model scoring only its training event rate leaned 1.9 null SDs below
    0.5 at 400 fake rows and 40 folds, and 0.35 at 2,000 rows and 20 folds. That lowers
    the check's sensitivity there, but it can't stop a clean run. A procedure that sets
    its folds before a plain shuffle can lean below 0.5, since a test fold's event count
    then moves opposite to its training fold's. Pooled cross-validated runs of the
    baselines spread 1.2 to 1.7 times wider than the Mann-Whitney null SD on fake data.
    So the stop compares the mean of several permutations with a multiple of that SD,
    above 0.5 only, since a leak raises the AUROC. That rule was tested on fake data
    only (pending HDN check).
  * Counts in outputs follow the MIN_CELL rule in safe_output (pending organizers).

Open choices (settings with no default, in config.py):
  * MIN_CELL: the smallest count any output may show (pending organizers)
  * WINDOW_END_INCLUSIVE: whether a row exactly at the window's end counts (pending kickoff docs)
  * HEART_TIMESTAMP_FORMAT: how heart time text is parsed, when times arrive as text
    (pending HDN check)
  * DIABETES_LOOKBACK_HOURS: how far back diabetes features look (pending kickoff docs)
  * DIABETES_ALLOW_NEGATIVE_TIMES: whether rows from before GIM admission count
    (pending kickoff docs)
  * DIABETES_LAB_LAG_HOURS: the delay before a raw value counts as available (pending organizers)
  * DIABETES_LABEL_TABLE: which table holds the diabetes label (pending kickoff docs)
  * DIABETES_LABEL_COLUMN: which column is the diabetes label (pending kickoff docs)
  * DIABETES_LABEL_TERMS: terms that name the diabetes label (pending kickoff docs)
  * HEART_BROADER_LABEL_TERMS: broader terms, such as ACS, that the label-term stop also denies
  * ALLOWED_HISTORY_TERMS: history phrases, such as "prior MI", that may stay features
  * SINGLE_FEATURE_AUROC_FLAG: the threshold for the single-feature screen
  * HOSPITAL_ONLY_AUROC_FLAG: the threshold for the hospital-only screen

Stop checks raise LeakageStop, a Stage1Error whose message holds names, never values:
    check_outside_window(sources)                      rows outside the window feeding features
    check_group_overlap(folds, groups)                 a patient on both sides of a team-built fold
    check_outcome_columns(schema, X)                   a feature from an outcome or label column
    check_label_terms(schema, category_values=...)     a label term among concepts or category values
    check_shuffled_labels(X, y, folds, fit_predict)    AUROC above 0.5 with shuffled labels
    check_shuffled_labels_procedure(procedure, y)      the same, for steps that use labels before the folds
    check_unfitted_pipeline(pipeline)                  a pre-fitted step, or no Pipeline at all
    check_held_out_isolation(fit_predict, X, y, folds) held-out rows changing the fit

The stop checks rest on the rubric, which names leakage as its example of a major flaw
[Rubric], and on the practices in the Stage 1 methods evidence doc [Research]. The
shuffled-label tolerance is SHUFFLED_LABEL_CHECK [Tested].

Reports and review flags never stop the run. They print a table for a person to read:
    report_partition_overlap(groups, partition)        patients shared by the organizers' partitions
    review_single_features(X, y)                       [Option] max(AUROC, 1 - AUROC) per feature
    review_hospital_only(hospital, y, folds, fit_predict)       [Option] heart only
    review_process_ablation(X, y, schema, folds, fit_predict)   [Research] process, state, all

Checks that fit models take fit_predict(X_train, y_train, X_test) -> scores, so this
module doesn't depend on models.py. fit_predict_from_pipeline(pipeline) builds one that
clones an unfitted scikit-learn Pipeline in every fold. Folds can be a splits.FoldPlan,
a fold number per row, or (training rows, test rows) pairs.

On the organizers' own partitions, patient overlap is reported and never stops the run,
since the team can't change their split. To skip a stop check after a false alarm, map
its name to a written reason:
    config.configure(STOP_CHECK_OVERRIDES={"patient_overlap": "why it's a false alarm"})
The check then prints that it was overridden, and check_log() keeps the reason for the
run summary. checks_table() lists every check run so far.
"""
from __future__ import annotations

import re
import warnings
from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from stage1 import config
from stage1 import safe_output as so
from stage1 import splits
from stage1 import windows

STOP_CHECKS = ("outside_window", "patient_overlap", "outcome_columns", "label_terms", "shuffled_labels",
               "pipeline_construction", "held_out_isolation")
REVIEW_FLAGS = ("single_feature_auroc", "hospital_only", "process_ablation")
# Tables whose times get DIABETES_LAB_LAG_HOURS before the window check are config's
# DIABETES_LAGGED_TABLES [Docs], pending organizers. windows.py reads the same setting.
# Edges are compared with windows.before_start() and windows.after_end(), so this check
# and the window filter agree on rows at an edge.
_SCORE_RTOL, _SCORE_ATOL = 1e-7, 1e-10
_LOG = []


class _Repeats(list):
    """Folds already sorted into repeats, as _fold_repeats() returns them."""


class LeakageStop(config.Stage1Error):
    """A stop check found a leak. The message names checks, tables, columns, and features only."""

    def __init__(self, message, result=None):
        super().__init__(message)
        self.result = result


class LeakageCheckError(config.Stage1Error, ValueError):
    """A check couldn't run on these inputs. The message holds names and counts, never values."""


@dataclass(eq=False)
class CheckResult:
    """What one check found. table is an aggregate table from safe_output, or None.

    kind is "stop", "report", or "review". status is one of: passed, stopped, overridden,
    reported, not applicable, flagged, not flagged, or for review.
    """
    name: str
    kind: str
    status: str
    message: str
    table: Any = None
    details: dict = field(default_factory=dict)
    override_reason: str = ""

    def __repr__(self):
        return f"CheckResult({self.name}: {self.status})"

    def __str__(self):
        return self.message


# ---- the log ----------------------------------------------------------------------------

def check_log():
    """Every result since the session started or clear_check_log() ran, stopped checks included."""
    return list(_LOG)


def clear_check_log():
    _LOG.clear()


@contextmanager
def kept_check_log():
    """Run a block, such as the notebook's dry run, then put the log back as it was, even after an error."""
    saved = list(_LOG)
    try:
        yield
    finally:
        _LOG[:] = saved


def checks_table(results=None):
    """An aggregate table of check names, outcomes, and override reasons, for the run summary."""
    chosen = check_log() if results is None else list(results)
    rows = [{"check": r.name, "kind": r.kind, "status": r.status, "override_reason": r.override_reason}
            for r in chosen]
    return so.mark_aggregate(pd.DataFrame(rows, columns=["check", "kind", "status", "override_reason"]))


# ---- rows outside the window ------------------------------------------------------------

@dataclass(frozen=True)
class WindowBounds:
    """A window in hours around each row's index time (presentation, or a prediction time).

    A row counts when start_hours <= offset and offset + lag <= end_hours, or
    offset + lag < end_hours when end_inclusive is False. lag is the row's table's entry
    in lag_hours, the delay before a value counts as available, and 0 otherwise. So the
    start applies to when a value was measured, and the end to when it was available, as
    in windows.py. min_absolute_hours, when set, also rules out rows timed before it on
    their own clock, such as diabetes rows from before GIM admission. Edges follow
    windows.before_start() and windows.after_end().
    """
    track: str
    start_hours: float
    end_hours: float
    end_inclusive: bool
    min_absolute_hours: Any = None
    lag_hours: dict = field(default_factory=dict)

    def describe(self):
        end = "end included" if self.end_inclusive else "end excluded"
        text = f"from {self.start_hours:g} h to {self.end_hours:g} h around the index time, {end}"
        if self.min_absolute_hours is not None:
            text += f", never before hour {self.min_absolute_hours:g} since admission"
        for table, lag in self.lag_hours.items():
            if lag:
                text += f", with {table} values counted {lag:g} h after their time"
        return text


def window_bounds(track=None, tables=()):
    """The configured window for a track. An open setting it needs raises a plain error naming it.

    Heart: [presentation - HEART_WINDOW_LOOKBACK_HOURS, presentation + HEART_WINDOW_HOURS].
    Diabetes: [prediction time - DIABETES_LOOKBACK_HOURS, prediction time], plus
    DIABETES_ALLOW_NEGATIVE_TIMES, and DIABETES_LAB_LAG_HOURS when tables include a
    table in DIABETES_LAGGED_TABLES.
    """
    chosen = config.track_name(track)
    inclusive = config.require("WINDOW_END_INCLUSIVE")
    if chosen == "heart":
        return WindowBounds("heart", 0.0 - float(config.require("HEART_WINDOW_LOOKBACK_HOURS")),
                            float(config.require("HEART_WINDOW_HOURS")), inclusive)
    lookback = float(config.require("DIABETES_LOOKBACK_HOURS"))
    allow_negative = config.require("DIABETES_ALLOW_NEGATIVE_TIMES")
    lags = {table: float(config.require("DIABETES_LAB_LAG_HOURS"))
            for table in config.require("DIABETES_LAGGED_TABLES") if table in tables}
    return WindowBounds("diabetes", 0.0 - lookback, 0.0, inclusive, None if allow_negative else 0.0, lags)


def check_outside_window(sources, track=None, *, bounds=None, min_cell=None, show=True):
    """Stop if any row that feeds a feature falls outside the window.

    sources maps each table name to (event times, index times), one pair per row that
    feeds a feature after windowing. Heart times can be datetimes, or text parsed with
    HEART_TIMESTAMP_FORMAT. Diabetes times are hours since admission, and the index time
    is the prediction time. Pass the time each row is used at: for heart labs, the
    LAB_TIME_COLUMN value or its fallback under MISSING_RESULT_TIME_RULE. A row whose
    time is missing or won't parse can't be shown to be inside, so it stops the check.
    """
    chosen = config.track_name(track)
    _validate_overrides()
    if not isinstance(sources, Mapping) or not sources:
        raise LeakageCheckError("sources must map each table name to (event times, index times).")
    window = window_bounds(chosen, tuple(sources)) if bounds is None else bounds
    counts = {}
    for table, pair in sources.items():
        with so.safe_errors(f"checking the window for {table}"):
            counts[str(table)] = _window_counts(str(table), pair, window)
    k = _min_cell_or_none(min_cell)
    table = None if k is None else _parts_table("table", counts, k)
    problems = {t: [name for name in _OUTSIDE_PARTS if parts.get(name, 0)] for t, parts in counts.items()}
    problems = {t: names for t, names in problems.items() if names}
    untimed = tuple(config.track_setting("UNTIMED_TABLES", chosen))
    notes = f" The window runs {window.describe()}."
    if untimed:
        notes += (f" Untimed tables ({', '.join(untimed)}) have no time column, so this check can't cover "
                  "them. Their include settings decide whether they feed features.")
    if k is None:
        notes += " Counts show once MIN_CELL is set."
    if problems:
        where = ", ".join(f"{t} ({', '.join(names)})" for t, names in problems.items())
        found = f"rows outside the window, or with no usable time, feed features in: {where}."
        kinds = {name for names in problems.values() for name in names}
        reasons = {"after the window": " Rows after the window carry information from after the prediction time.",
                   "before the window": " Rows before the window fall outside the lookback the settings define.",
                   "before admission": " Rows from before admission are ruled out by DIABETES_ALLOW_NEGATIVE_TIMES.",
                   "no usable time": (" Rows with no usable time can't be placed in the window. For heart labs,"
                                      " MISSING_RESULT_TIME_RULE decides what happens to them.")}
        found += "".join(text for name, text in reasons.items() if name in kinds)
        return _stop("outside_window", found + notes, table, {"tables": sorted(problems)}, show)
    message = f"Passed (outside_window): every row feeding features in {', '.join(counts)} is inside the window.{notes}"
    return _finish(CheckResult("outside_window", "stop", "passed", message, table, {"tables": list(counts)}), show)


_OUTSIDE_PARTS = ("before the window", "after the window", "before admission", "no usable time")


def _window_counts(table, pair, window):
    if not (isinstance(pair, (tuple, list)) and len(pair) == 2):
        raise LeakageCheckError(f"sources[{table!r}] must be a pair: (event times, index times).")
    offsets, absolute = _offsets(pair[0], pair[1], table)
    available = offsets + float(window.lag_hours.get(table, 0.0))
    usable = np.isfinite(available)
    remaining = usable.copy()
    early = None
    if window.min_absolute_hours is not None:
        if absolute is None:
            raise LeakageCheckError(f"{table}: the rule on time before admission needs hours since admission.")
        early = remaining & windows.before_start(absolute, window.min_absolute_hours)
        remaining = remaining & ~early
    before = remaining & windows.before_start(offsets, window.start_hours)   # when measured, as in windows.py
    after = remaining & windows.after_end(available, window.end_hours, window.end_inclusive)
    parts = {"inside the window": remaining & ~before & ~after, "before the window": before, "after the window": after}
    if early is not None:
        parts["before admission"] = early
    parts["no usable time"] = ~usable
    return {name: int(mask.sum()) for name, mask in parts.items()}


def _offsets(event, index, table):
    """Hours from each row's index time, plus the event times themselves when they're hours."""
    e = pd.Series(event).reset_index(drop=True)
    i = pd.Series(index).reset_index(drop=True)
    if len(e) != len(i):
        raise LeakageCheckError(f"{table}: event times and index times have different lengths.")
    if _is_numbers(e) != _is_numbers(i):
        # A time column with no values at all can load as empty numbers. Its times are just missing.
        if _is_numbers(e) and e.isna().all():
            e = pd.Series(pd.NaT, index=e.index, dtype="datetime64[ns, UTC]")
        elif _is_numbers(i) and i.isna().all():
            i = pd.Series(pd.NaT, index=i.index, dtype="datetime64[ns, UTC]")
    if _is_numbers(e) and _is_numbers(i):
        hours = e.to_numpy(dtype=float, na_value=np.nan)
        return hours - i.to_numpy(dtype=float, na_value=np.nan), hours
    if _is_numbers(e) or _is_numbers(i):
        raise LeakageCheckError(f"{table}: event and index times must both be hours, or both timestamps.")
    delta = _as_utc(e) - _as_utc(i)
    return (delta.dt.total_seconds() / 3600.0).to_numpy(dtype=float, na_value=np.nan), None


def _as_utc(values):
    if pd.api.types.is_datetime64_any_dtype(values):
        return pd.to_datetime(values, utc=True)
    return pd.to_datetime(values, format=config.require("HEART_TIMESTAMP_FORMAT"), utc=True, errors="coerce")


def _is_numbers(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


# ---- patients on both sides of a fold ---------------------------------------------------

def check_group_overlap(folds, groups, *, partition=None, track=None, min_cell=None, show=True):
    """Stop if a patient (for heart, an encounter) sits on both sides of a team-built fold.

    folds: a splits.FoldPlan, a fold number per row (or one row of them per repeat), or
    (training rows, test rows) pairs. groups: the ID per row, such as PATIENT_DK, or heart
    encounter_num with partition. For the organizers' own split, a FoldPlan from
    splits.official_split(), this reports the overlap and never stops.
    """
    chosen = config.track_name(track)
    _validate_overrides()
    if isinstance(folds, splits.FoldPlan):
        partition = folds.partition if partition is None else partition
        if not folds.team_built:
            return report_partition_overlap(groups, partition, track=chosen, rows=folds.rows(), min_cell=min_cell,
                                            show=show)
    with so.safe_errors("checking group overlap"):
        keys = splits.group_keys(groups, partition, track=chosen)
    repeats = _fold_repeats(folds, len(keys))
    noun, a_noun = ("encounter", "an encounter") if chosen == "heart" else ("patient", "a patient")
    records, spanning, n_bad, n_total = [], set(), 0, 0
    for r, pairs in enumerate(repeats, start=1):
        affected = 0
        for train, test in pairs:
            shared = np.intersect1d(keys[train], keys[test])
            if shared.size:
                affected += 1
                spanning.update(shared.tolist())
        records.append({"repeat": r, "folds": len(pairs), "folds_with_overlap": affected})
        n_bad += affected
        n_total += len(pairs)
    table = so.mark_aggregate(pd.DataFrame(records, columns=["repeat", "folds", "folds_with_overlap"]))
    if n_bad:
        k = _min_cell_or_none(min_cell)
        count = "" if k is None else f" {noun.capitalize()}s on both sides: {_one_count(len(spanning), k)}."
        found = (f"the same {noun} appears in the training and test rows of {n_bad} of {n_total} folds.{count} "
                 f"A model scored on {a_noun} it trained on looks better than it will on new ones. "
                 f"splits.grouped_kfold keeps each {noun}'s rows in one fold.")
        if chosen == "heart" and partition is None:
            found += " If rows come from more than one partition, pass partition, since encounter_num holds only within one."
        return _stop("patient_overlap", found, table, {"folds_with_overlap": n_bad, "folds": n_total}, show)
    message = (f"Passed (patient_overlap): no {noun} appears on both sides of any fold "
               f"({_plural(n_total, 'fold')} over {_plural(len(repeats), 'repeat')}).")
    return _finish(CheckResult("patient_overlap", "stop", "passed", message, table, {"folds": n_total}), show)


def report_partition_overlap(groups, partition, *, track=None, rows=None, min_cell=None, show=True):
    """Report, never stop: patients and rows of each partition that also appear in an earlier one.

    The organizers split by encounter, so patients can repeat across their partitions
    (public GIM docs, pending HDN check). The team can't change that split, so this only
    reports it, with small counts suppressed. Heart has no patient ID, so there it says
    the count isn't possible.
    """
    chosen = config.track_name(track)
    if chosen == "heart":
        message = ("Report (patient_overlap): not applicable to heart. The heart data has no patient ID "
                   "(pending HDN check), so patients shared between the organizers' partitions can't be counted.")
        return _finish(CheckResult("patient_overlap", "report", "not applicable", message), show)
    with so.safe_errors("comparing the organizers' partitions"):
        keys = splits.group_keys(groups, partition, track=chosen)
        names = splits.partition_names(partition)
        if len(names) != len(keys):
            raise LeakageCheckError("partition and groups have different lengths.")
        used = np.ones(len(keys), dtype=bool)
        if rows is not None:
            used[:] = False
            used[_row_positions(rows, len(keys))] = True
        keys, names = keys[used], names[used]
        present = [p for p in config.PARTITIONS if (names == p).any()]
        counts = []
        for i, later in enumerate(present):
            for earlier in present[:i]:
                earlier_keys = np.unique(keys[names == earlier])
                later_rows = keys[names == later]
                later_keys = np.unique(later_rows)
                shared_patients = int(np.isin(later_keys, earlier_keys).sum())
                shared_rows = int(np.isin(later_rows, earlier_keys).sum())
                counts.append((later, earlier, "patients", shared_patients, len(later_keys) - shared_patients))
                counts.append((later, earlier, "rows", shared_rows, len(later_rows) - shared_rows))
    k = _min_cell_or_none(min_cell)
    table = None
    if k is not None:
        records = []
        for later, earlier, unit, shared, new in counts:
            shown = so.safe_counts({"shared": shared, "new": new}, k)
            records.append({"partition": later, "compared_with": earlier, "unit": unit,
                            "also_in_compared": shown["shared"], "not_in_compared": shown["new"]})
        table = so.mark_aggregate(pd.DataFrame(records, columns=["partition", "compared_with", "unit",
                                                                 "also_in_compared", "not_in_compared"]))
    message = ("Report (patient_overlap): the organizers' partitions, compared by patient. This never stops the "
               "run, since the team can't change the organizers' split. When patients repeat across partitions, "
               "scores on the organizers' validation or test set include returning patients, while "
               "patient-grouped cross-validation estimates performance on new patients.")
    if k is None:
        message += " Counts show once MIN_CELL is set."
    return _finish(CheckResult("patient_overlap", "report", "reported", message, table,
                               {"partitions": present}), show)


# ---- outcome and label columns ----------------------------------------------------------

def check_outcome_columns(schema, X=None, *, track=None, show=True):
    """Stop if any feature comes from an outcome or label column, or from an outcome-only table.

    Checks each feature's source_column against the track's OUTCOME_COLUMNS and LABEL_COLUMN,
    and its source_table against DIABETES_OUTCOME_TABLES (diabetes) and LABEL_TABLE. The
    whole label table is denied only when it isn't an input table (a key of HEART_ or
    DIABETES_INCLUDE_TABLES), such as heart's labels.csv. If the label shares an input
    table, as GIM keeps outcome columns beside baseline covariates, that table is checked
    by column. Then a column that comes with the label, such as its time, needs to be in
    OUTCOME_COLUMNS. Names match exactly, ignoring case. With X, every column of the final
    feature matrix needs a schema entry, or it can't be traced and the check stops.
    """
    chosen = config.track_name(track)
    _validate_overrides()
    features = _schema_entries(schema)
    deny_columns = {str(c).lower() for c in config.track_setting("OUTCOME_COLUMNS", chosen)}
    deny_columns.add(str(config.track_setting("LABEL_COLUMN", chosen)).lower())
    label_table = str(config.track_setting("LABEL_TABLE", chosen))
    inputs = {str(t).lower() for t in config.get(f"{chosen.upper()}_INCLUDE_TABLES") or ()}
    shared = label_table.lower() in inputs   # the label sits beside covariates, so it's denied by column
    deny_tables = set() if shared else {label_table.lower()}
    if chosen == "diabetes":
        deny_tables.update(str(t).lower() for t in config.require("DIABETES_OUTCOME_TABLES"))
    problems = []
    if X is not None:
        named = {str(f["name"]) for f in features}
        problems.extend((str(c), "", "", "no schema entry") for c in X.columns if str(c) not in named)
    for feature in features:
        source_table = _text_or_blank(feature.get("source_table"))
        source_column = _text_or_blank(feature.get("source_column"))
        reasons = []
        if not source_column:
            reasons.append("no source column in the schema")
        elif source_column.lower() in deny_columns:
            reasons.append("outcome or label column")
        if source_table.lower() in deny_tables:
            reasons.append("outcome or label table")
        if str(feature["name"]).lower() in deny_columns:
            reasons.append("named like an outcome column")
        if reasons:
            problems.append((str(feature["name"]), source_table, source_column, ", ".join(reasons)))
    table = so.mark_aggregate(pd.DataFrame(problems, columns=["feature", "source_table", "source_column", "problem"]))
    if problems:
        names = ", ".join(p[0] for p in problems)
        verb = "comes" if len(problems) == 1 else "come"
        found = (f"{_plural(len(problems), 'feature')} {verb} from outcome or label columns, or can't be traced to "
                 f"a source column: {names}. A feature from an outcome column hands the answer to the model.")
        return _stop("outcome_columns", found, table, {"features": [p[0] for p in problems]}, show)
    message = (f"Passed (outcome_columns): no feature comes from an outcome or label column, or from an outcome or "
               f"label table ({_plural(len(features), 'feature')} checked against {chosen.upper()}_OUTCOME_COLUMNS "
               "and the label, by exact name, ignoring case).")
    if shared:
        message += (f" The label table, {label_table}, is also an input table, so it's checked by column. A column "
                    f"that comes with the label, such as its time, stops the run only when "
                    f"{chosen.upper()}_OUTCOME_COLUMNS lists it.")
    return _finish(CheckResult("outcome_columns", "stop", "passed", message, None, {"features": len(features)}), show)


def check_label_terms(schema=None, *, category_values=None, concepts=None, track=None, min_cell=None, show=True):
    """Stop if a term naming the label appears among concepts, feature levels, or category values.

    Checks, with whole-word matching that ignores case and treats spaces, hyphens, and
    underscores as word breaks:
      * each feature's name, variable, and level in the schema
      * each concept and synonym in CONCEPTS (or concepts)
      * the config category levels of columns that feed features
      * category_values, a mapping {column: values} or a DataFrame of category columns
        used as features. Matching values are counted, never shown.
    Phrases in ALLOWED_HISTORY_TERMS are removed before matching, so "prior MI" can stay
    if the team lists it. While that setting is empty, no history phrase is allowed.
    The terms come from config.label_terms(): the track's LABEL_TERMS and, for heart, the
    broader terms in HEART_BROADER_LABEL_TERMS. While that setting has no value,
    EXAMPLE_BROADER_LABEL_TERMS are denied, and a stop they cause names the setting.
    """
    chosen = config.track_name(track)
    _validate_overrides()
    terms = [(term, _word_pattern(term)) for term in config.label_terms(chosen)]
    allowed_setting = config.get("ALLOWED_HISTORY_TERMS")
    allowed = [_word_pattern(phrase) for phrase in (allowed_setting or ())]
    concepts = config.get("CONCEPTS") if concepts is None else concepts
    if concepts is not None and not isinstance(concepts, Mapping):
        raise LeakageCheckError("concepts must map each concept name to its synonyms, as CONCEPTS does.")
    features = [] if schema is None else _schema_entries(schema)
    found, history_used, checked = [], [], []

    def scan(source, name, texts):
        matched, used = [], False
        for text in texts:
            cleaned, removed = _strip_phrases(str(text), allowed)
            used = used or removed
            for term, pattern in terms:
                if term not in matched and pattern.search(cleaned):
                    matched.append(term)
        if used:
            history_used.append(name)
        found.extend((source, name, term, "") for term in matched)

    for feature in features:
        scan("feature", str(feature["name"]),
             [feature.get(key) for key in ("name", "variable", "level") if feature.get(key) is not None])
    if features:
        checked.append(f"{len(features)} features")
    for concept, synonyms in (concepts or {}).items():
        scan("concept", str(concept), [concept, *synonyms])
    if concepts:
        checked.append(f"{len(concepts)} concepts")
    levels = config.get(f"{chosen.upper()}_CATEGORY_LEVELS") or {}
    used_columns = {str(f.get("source_column")) for f in features} if features else set(levels)
    level_columns = [c for c, values in levels.items() if values is not None and c in used_columns]
    for column in level_columns:
        scan("category levels in config", column, levels[column])
    if level_columns:
        checked.append(f"the config levels of {len(level_columns)} category columns")
    k = _min_cell_or_none(min_cell)
    value_columns = _category_columns(category_values)
    for column, values in value_columns.items():
        with so.safe_errors(f"matching label terms in {column}"):
            counts = pd.Series(values).dropna().astype(str).value_counts()
            rows = {}
            for text, n in counts.items():
                cleaned, removed = _strip_phrases(text, allowed)
                if removed and column not in history_used:
                    history_used.append(column)
                for term, pattern in terms:
                    if pattern.search(cleaned):
                        rows[term] = rows.get(term, 0) + int(n)
        found.extend(("category values in the data", column, term, "" if k is None else _one_count(n, k))
                     for term, n in rows.items())
    if value_columns:
        checked.append(f"the values of {len(value_columns)} category columns")
    table = so.mark_aggregate(pd.DataFrame(found, columns=["source", "name", "term", "rows"]))
    history_note = ""
    if history_used:
        history_note = (f" Allowed history phrases matched in: {', '.join(history_used)}. Run "
                        "review_single_features on those features, since history terms stay only with that screen.")
    if found:
        where = ", ".join(f"{source} {name} ({term})" for source, name, term, _ in found)
        text = (f"label terms appear among: {where}. A feature that names the diagnosis hands the label to "
                "the model. If a match is a history phrase the team decides to keep, list it in "
                "ALLOWED_HISTORY_TERMS.")
        if allowed_setting is None:
            text += " ALLOWED_HISTORY_TERMS has no value yet, so no history phrase is allowed."
        broader_open = chosen == "heart" and config.get("HEART_BROADER_LABEL_TERMS") is None
        if broader_open and any(term in config.EXAMPLE_BROADER_LABEL_TERMS for _, _, term, _ in found):
            text += (" HEART_BROADER_LABEL_TERMS has no value yet, so broader terms such as ACS stay denied. "
                     "List the broader terms to deny, or () for none.")
        return _stop("label_terms", text + history_note, table, {"matches": [(s, n, t) for s, n, t, _ in found]},
                     show)
    scope = ", ".join(checked) if checked else "nothing, since no schema, concepts, or category values were given"
    message = f"Passed (label_terms): no {chosen} label term appears among {scope}.{history_note}"
    return _finish(CheckResult("label_terms", "stop", "passed", message, None, {"history_used": history_used}), show)


def _word_pattern(term):
    words = [w for w in re.split(r"[\s_\-]+", str(term).strip()) if w]
    if not words:
        raise LeakageCheckError("A label term or history phrase is empty.")
    body = r"[\s_\-]+".join(re.escape(w) for w in words)
    return re.compile(rf"(?<![^\W_]){body}(?![^\W_])", re.IGNORECASE)   # no letter or digit on either side


def _strip_phrases(text, patterns):
    removed = False
    for pattern in patterns:
        text, count = pattern.subn(" ", text)
        removed = removed or count > 0
    return text, removed


def _category_columns(values):
    if values is None:
        return {}
    if isinstance(values, pd.DataFrame):
        return {str(c): values[c] for c in values.columns}
    if isinstance(values, Mapping):
        return {str(c): v for c, v in values.items()}
    raise LeakageCheckError("category_values must map column names to values, or be a DataFrame.")


# ---- shuffled labels --------------------------------------------------------------------

_SHUFFLE_SCOPE = ("It doesn't cover timing leaks, label proxies, outcome columns, or patient overlap, since those "
                  "follow the true labels, which shuffling removes. The window, outcome, label-term, and overlap "
                  "checks cover those. A pass doesn't prove that nothing leaks.")


def check_shuffled_labels(X, y, folds, fit_predict, *, repeat=0, permutations=None, sd_multiplier=None, show=True):
    """Stop if the cross-validated pipeline finds signal in shuffled labels.

    Each seeded permutation shuffles y among the rows the folds use, and gives every test
    fold its share of the events by size, so training event rates match across folds. It
    reruns fit_predict on every fold of one repeat and scores the pooled out-of-fold AUROC
    against the shuffled labels. With no leak, that AUROC sits near 0.5. The run stops
    when the mean distance above 0.5, in null SDs from the actual event and non-event
    counts, passes SHUFFLED_LABEL_CHECK's sd_multiplier. A leak raises the AUROC, so a low
    one doesn't stop the run. Shares are whole events, so test folds can differ by one
    event. With many folds and few rows, that leaves a small lean below 0.5, about 1.9
    null SDs at 400 fake rows and 40 folds for a model that scores its training event
    rate. That lowers the check's sensitivity there, but it can't stop a clean run. The
    check covers label use inside fit_predict and the fold loop. Steps that use labels
    before the folds need check_shuffled_labels_procedure.
    """
    n = _n_rows(X)
    repeats = _fold_repeats(folds, n)
    if not (isinstance(repeat, int) and 0 <= repeat < len(repeats)):
        raise LeakageCheckError("repeat is outside the folds given.")
    pairs = repeats[repeat]
    used, tested = np.zeros(n, dtype=bool), np.zeros(n, dtype=bool)
    for train, test in pairs:
        used[train] = True
        used[test] = True
        tested[test] = True
    blocks = [test for _, test in pairs]   # each test fold gets its share of the shuffled events
    if (used & ~tested).any():
        blocks.append(np.flatnonzero(used & ~tested))   # rows only ever trained on form one more block

    def procedure(labels):
        return out_of_fold_scores(X, labels, _Repeats([pairs]), fit_predict)[0]

    covers = ("It covers label use inside fit_predict and the fold loop, such as resampling, feature selection, "
              "target encoding, or tuning that reaches held-out rows, and state kept between folds. Steps that "
              "use labels before the folds aren't covered unless check_shuffled_labels_procedure runs them.")
    return _shuffled(procedure, y, np.flatnonzero(used), covers, permutations, sd_multiplier, show, blocks=blocks)


def check_shuffled_labels_procedure(procedure, y, *, rows=None, permutations=None, sd_multiplier=None, show=True):
    """The shuffled-label check for a whole procedure, steps before the folds included.

    procedure(labels) runs every step that uses labels, such as feature selection, target
    encoding, resampling, tuning, and the cross-validation itself, and returns one
    out-of-fold score per row (NaN for rows it doesn't score). rows limits the shuffle to
    some rows, such as the training partition. The tolerance rule is the same as in
    check_shuffled_labels. The shuffle here is plain, since the procedure's folds aren't
    known. So a procedure that sets its folds before the shuffle can lean below 0.5, as a
    test fold's event count then moves opposite to its training fold's. That doesn't stop
    the run.
    """
    n = len(np.asarray(y))
    positions = np.arange(n) if rows is None else _row_positions(rows, n)
    covers = ("It covers every label-using step inside the procedure it ran, and nothing outside it.")
    return _shuffled(procedure, y, positions, covers, permutations, sd_multiplier, show)


def _shuffled(procedure, y, positions, covers, permutations, sd_multiplier, show, blocks=None):
    """The shared shuffled-label run. blocks, when given, are row groups that each get their share of the events."""
    _validate_overrides()
    setting = config.require("SHUFFLED_LABEL_CHECK")
    p = setting["permutations"] if permutations is None else permutations
    m = setting["sd_multiplier"] if sd_multiplier is None else sd_multiplier
    if not (isinstance(p, int) and not isinstance(p, bool) and p >= 1) or not (isinstance(m, (int, float)) and m > 0):
        raise LeakageCheckError("permutations must be a whole number of at least 1, and sd_multiplier above 0.")
    labels = _binary01(y, positions)
    aucs, z_scores, sds = [], [], []
    for i in range(p):
        shuffled = labels.copy()
        generator = config.rng(f"leakage.shuffled_labels.permutation_{i}")
        if blocks is None:
            shuffled[positions] = generator.permutation(labels[positions])
        else:
            dealt = _dealt_events(blocks, int(labels[positions].sum()), len(labels), generator)
            shuffled[positions] = dealt[positions]
        with so.safe_errors(f"the pipeline on shuffled labels, permutation {i + 1}"):
            scores = np.asarray(procedure(shuffled), dtype=float).ravel()
        if scores.shape != (len(labels),):
            raise LeakageCheckError("The procedure must return one score per row, with NaN for rows it doesn't score.")
        scored = positions[np.isfinite(scores[positions])]
        auc = auroc(shuffled[scored], scores[scored])
        n1 = int(shuffled[scored].sum())
        sd = null_auroc_sd(n1, len(scored) - n1)
        aucs.append(auc)
        sds.append(sd)
        z_scores.append((auc - 0.5) / sd)
    mean_auc, mean_z, tolerance = float(np.mean(aucs)), float(np.mean(z_scores)), m * float(np.mean(sds))
    table = so.mark_aggregate(pd.DataFrame({"permutation": np.arange(1, p + 1), "auroc": np.round(aucs, 3),
                                            "null_sds_from_0.5": np.round(z_scores, 2)}))
    details = {"mean_auroc": mean_auc, "aurocs": aucs, "mean_null_sds": mean_z, "tolerance": tolerance,
               "permutations": p, "sd_multiplier": m}
    noun = "permutation" if p == 1 else "permutations"
    summary = (f"with shuffled labels, out-of-fold AUROC averaged {mean_auc:.3f} over {p} {noun}, "
               f"{abs(mean_z):.1f} null SDs {'below' if mean_z < 0 else 'above'} 0.5 (the stop is more than {m:g} "
               f"above, here an AUROC above about {0.5 + tolerance:.3f}, from the event and non-event counts).")
    if mean_z > m:
        found = (summary + " Labels may be reaching held-out rows, through resampling, feature selection, target "
                 "encoding, or tuning on rows outside the training fold, or through state kept between folds. "
                 f"{covers} {_SHUFFLE_SCOPE}")
        return _stop("shuffled_labels", found, table, details, show)
    message = f"Passed (shuffled_labels): {summary} {covers} {_SHUFFLE_SCOPE}"
    if mean_z < -m:
        message += (" An AUROC this far below 0.5 isn't a sign of a leak, since a leak raises the AUROC. Folds set "
                    "before a plain shuffle can cause it, when scores follow each training fold's event rate.")
    return _finish(CheckResult("shuffled_labels", "stop", "passed", message, table, details), show)


def _dealt_events(blocks, events, n_rows, generator):
    """0/1 labels that give each block of rows its share of the events by size, at random places inside it.

    Shares are rounded by largest remainder, with ties broken by the generator, so they add up
    to events and no block gets more events than rows.
    """
    blocks = [np.asarray(block, dtype=np.int64) for block in blocks]
    sizes = np.array([len(block) for block in blocks], dtype=np.int64)
    out = np.zeros(n_rows, dtype=np.int64)
    if not sizes.sum():
        return out
    counts, remainders = np.divmod(int(events) * sizes, int(sizes.sum()))
    order = np.lexsort((generator.random(len(blocks)), -remainders))   # largest remainder first
    counts[order[:int(events) - int(counts.sum())]] += 1
    for block, count in zip(blocks, counts):
        out[block[generator.permutation(len(block))[:count]]] = 1
    return out


# ---- pipelines by construction ----------------------------------------------------------

def check_unfitted_pipeline(estimator, *, show=True):
    """Stop unless the model is an unfitted scikit-learn Pipeline.

    Every step, nested ones included, is checked on its own. scikit-learn 1.4's
    check_is_fitted on a Pipeline looks only at the last step, so it misses a pre-fitted
    imputer or scaler. Stateless steps such as FunctionTransformer always look fitted, so
    they're skipped.
    """
    from sklearn.pipeline import Pipeline

    _validate_overrides()
    if not isinstance(estimator, Pipeline):
        found = (f"the model is a {type(estimator).__name__}, not a scikit-learn Pipeline. Put every preprocessing "
                 "step and the model in one unfitted Pipeline, so each fold fits them on its own training rows.")
        return _stop("pipeline_construction", found, None, {"type": type(estimator).__name__}, show)
    fitted = _fitted_steps(estimator)
    if fitted:
        found = (f"these steps are already fitted: {', '.join(fitted)}. A step fitted before cross-validation "
                 "has seen held-out rows. Pass the Pipeline unfitted, and each fold fits a fresh clone.")
        return _stop("pipeline_construction", found, None, {"fitted_steps": fitted}, show)
    message = "Passed (pipeline_construction): an unfitted Pipeline. Each fold fits a fresh clone on its training rows."
    return _finish(CheckResult("pipeline_construction", "stop", "passed", message), show)


def fit_predict_from_pipeline(pipeline):
    """A fit_predict that clones the unfitted Pipeline in every call, so no fold shares fitted state.

    The Pipeline is checked first with check_unfitted_pipeline. Scores are the class-1
    probability, or decision_function, or predict for a model without either, such as a
    linear probability model.
    """
    check_unfitted_pipeline(pipeline, show=False)

    def fit_predict(X_train, y_train, X_test):
        from sklearn.base import clone

        return _positive_scores(clone(pipeline).fit(X_train, y_train), X_test)

    return fit_predict


def check_held_out_isolation(fit_predict, X, y, folds, *, repeat=0, fold=0, show=True):
    """Stop if changing some held-out rows changes the scores of other held-out rows.

    A model fitted on training rows alone scores each held-out row on its own. Here half
    of one fold's held-out rows are moved far from the training data, and the other
    half's scores must stay the same. If they change, fit_predict uses held-out rows
    when fitting, for example by imputing or scaling training and test rows together.
    fit_predict has to give the same scores on two identical runs, so set random_state
    in every step that takes one.
    """
    _validate_overrides()
    n = _n_rows(X)
    repeats = _fold_repeats(folds, n)
    if not (0 <= repeat < len(repeats) and 0 <= fold < len(repeats[repeat])):
        raise LeakageCheckError("repeat or fold is outside the folds given.")
    train, test = repeats[repeat][fold]
    if len(test) < 2:
        raise LeakageCheckError("The chosen fold needs at least two held-out rows.")
    y_values = np.asarray(y)
    where = f"fold {fold + 1} of repeat {repeat + 1}"
    first = _fit_predict_fold(fit_predict, X, y_values, train, test, where)
    again = _fit_predict_fold(fit_predict, X, y_values, train, test, where)
    if not np.allclose(first, again, rtol=_SCORE_RTOL, atol=_SCORE_ATOL):
        raise LeakageCheckError("fit_predict gave different scores on two identical runs, so this check can't run. "
                                "Set random_state in every step that takes one.")
    kept, moved = np.arange(0, len(test), 2), test[1::2]
    with so.safe_errors("moving held-out rows", columns=getattr(X, "columns", ())):
        changed_X = _move_rows(X, moved, train)
    changed = _fit_predict_fold(fit_predict, changed_X, y_values, train, test, where)
    if not np.allclose(first[kept], changed[kept], rtol=_SCORE_RTOL, atol=_SCORE_ATOL):
        found = (f"scores for held-out rows changed when other held-out rows changed, in {where}. fit_predict "
                 "uses held-out rows when it fits, for example by imputing or scaling training and test rows "
                 "together. Fit every step on X_train only, such as inside one scikit-learn Pipeline.")
        return _stop("held_out_isolation", found, None, {"fold": where}, show)
    message = (f"Passed (held_out_isolation): moving half of the held-out rows in {where} left the other half's "
               "scores unchanged.")
    return _finish(CheckResult("held_out_isolation", "stop", "passed", message, None, {"fold": where}), show)


def _fitted_steps(pipeline):
    from sklearn.base import BaseEstimator
    from sklearn.pipeline import Pipeline

    names = []
    for name, value in pipeline.get_params(deep=True).items():
        if isinstance(value, BaseEstimator) and not isinstance(value, Pipeline) and _looks_fitted(value):
            names.append(name)
    return names


def _looks_fitted(estimator):
    from sklearn.exceptions import NotFittedError
    from sklearn.utils.validation import check_is_fitted

    tags = {}
    get_tags = getattr(estimator, "_get_tags", None)
    if callable(get_tags):
        try:
            tags = dict(get_tags())
        except Exception:
            tags = {}
    if tags.get("stateless", False) or not tags.get("requires_fit", True):
        return False
    try:
        check_is_fitted(estimator)
    except (NotFittedError, TypeError):
        return False
    return True


def _positive_scores(model, X_test):
    if hasattr(model, "predict_proba"):
        classes = list(getattr(model, "classes_", []))
        if 1 not in classes:
            raise LeakageCheckError("The fitted model has no class 1, so its event probability can't be read. "
                                    "A training fold may hold no events.")
        return np.asarray(model.predict_proba(X_test))[:, classes.index(1)]
    if hasattr(model, "decision_function"):
        return np.asarray(model.decision_function(X_test), dtype=float)
    return np.asarray(model.predict(X_test), dtype=float)


def _move_rows(X, rows, train):
    """A copy of X with the given rows' numeric values moved far from the training rows."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)   # a column with no training values has no spread
        if isinstance(X, pd.DataFrame):
            out = X.copy()
            numeric = [c for c in out.columns if _is_numbers(out[c])]
            if not numeric:
                raise LeakageCheckError("X has no numeric columns to move.")
            for column in numeric:
                values = out[column].to_numpy(dtype=float, na_value=np.nan)
                spread = float(np.nan_to_num(np.nanstd(values[train])))
                values[rows] = values[rows] + 10.0 * (spread + 1.0)
                out[column] = values
            return out
        arr = np.array(X, dtype=float)
        spread = np.nan_to_num(np.nanstd(arr[train], axis=0))
        arr[rows] = arr[rows] + 10.0 * (spread + 1.0)
        return arr


# ---- review flags -----------------------------------------------------------------------

def review_single_features(X, y, *, schema=None, threshold=None, min_cell=None, show=True):
    """Flag features that separate the outcome on their own, for a person to review [Option].

    For each feature: max(AUROC, 1 - AUROC) on the rows that have a value, and the same
    for its missing-value indicator on every row, since who gets tested can carry signal.
    Infinite values count as missing. A feature is flagged when either passes
    SINGLE_FEATURE_AUROC_FLAG.
      * The value AUROC needs MIN_CELL events and MIN_CELL non-events among the rows with
        a value. With fewer, it's too noisy to screen, and the value isn't screened.
      * The indicator AUROC uses every row, so it's screened whenever some values are
        missing. Its number shows only when the rows with and without a value each hold
        MIN_CELL events and non-events. A flag still shows when the number can't, since
        the strongest missingness proxies leave a group with no events at all.
    Run it on training rows. If the organizers' validation set stays untouched, leave
    its rows out.
    """
    k = _resolve_min_cell(min_cell)
    limit = config.require("SINGLE_FEATURE_AUROC_FLAG") if threshold is None else threshold
    if not (isinstance(limit, (int, float)) and 0.5 < limit < 1):
        raise LeakageCheckError("threshold must be a number between 0.5 and 1.")
    n = _n_rows(X)
    labels = _binary01(y, np.arange(n))
    kinds = {str(f["name"]): f.get("kind") or "" for f in _schema_entries(schema)} if schema is not None else {}
    frame = X if isinstance(X, pd.DataFrame) else pd.DataFrame(np.asarray(X, dtype=float)).add_prefix("x")
    records, flagged, unscreened = [], [], []
    for column in frame.columns:
        name = str(column)
        record = {"feature": name, "kind": kinds.get(name, "")}
        if not (pd.api.types.is_numeric_dtype(frame[column]) or pd.api.types.is_bool_dtype(frame[column])):
            record.update({"rows_with_value": "", "rows_missing": "", "auroc": "", "max_auroc": "",
                           "missing_indicator_max_auroc": "", "flagged": "not screened (not numeric)"})
            records.append(record)
            unscreened.append(name)
            continue
        with so.safe_errors(f"screening {name}", columns=[name]):
            values = frame[column].to_numpy(dtype=float, na_value=np.nan)
            present = np.isfinite(values)
            events_with, rows_with = int(labels[present].sum()), int(present.sum())
            events_missing, rows_missing = int(labels[~present].sum()), int((~present).sum())
            coverage = so.safe_counts({"with": rows_with, "missing": rows_missing}, k)
            value_auc = (auroc(labels[present], values[present])
                         if min(events_with, rows_with - events_with) >= k else None)
            missing_auc = auroc(labels, (~present).astype(float)) if rows_missing else None
            missing_shown = missing_auc is not None and min(events_with, rows_with - events_with, events_missing,
                                                            rows_missing - events_missing) >= k
        strengths = [max(a, 1 - a) for a in (value_auc, missing_auc) if a is not None]
        is_flagged = any(s > limit for s in strengths)
        if is_flagged:
            status = "yes"
        elif value_auc is None:
            status = "not screened (small group)"
            unscreened.append(name)
        else:
            status = "no"
        if is_flagged:
            flagged.append(name)
        record.update({
            "rows_with_value": coverage["with"], "rows_missing": coverage["missing"],
            "auroc": _rounded(value_auc), "max_auroc": _rounded(None if value_auc is None else max(value_auc, 1 - value_auc)),
            "missing_indicator_max_auroc": ("" if not rows_missing else
                                            _rounded(max(missing_auc, 1 - missing_auc) if missing_shown else None)),
            "flagged": status})
        records.append(record)
    table = so.mark_aggregate(pd.DataFrame(records, columns=["feature", "kind", "rows_with_value", "rows_missing",
                                                             "auroc", "max_auroc", "missing_indicator_max_auroc",
                                                             "flagged"]))
    if flagged:
        head = (f"Review (single_feature_auroc): {len(flagged)} of {_plural(len(records), 'feature')} pass "
                f"max(AUROC, 1 - AUROC) > {limit:g} on their own, by value or by missingness: {', '.join(flagged)}. "
                "A feature this strong may copy the label or come from after the prediction time.")
    else:
        head = f"Review (single_feature_auroc): no feature passes max(AUROC, 1 - AUROC) > {limit:g} on its own."
    message = (head + " A strong feature isn't always a leak. Troponin, for example, is expected to be strong for "
               "MI, so check a flagged feature's source and timing. AUROC on rows with a value depends on who got "
               "tested, so missingness is screened separately.")
    if unscreened:
        message += f" Not screened, from small groups or non-numeric values: {', '.join(unscreened)}."
    return _finish(CheckResult("single_feature_auroc", "review", "flagged" if flagged else "not flagged", message,
                               table, {"flagged": flagged, "not_screened": unscreened, "threshold": limit}), show)


def review_hospital_only(hospital, y, folds, fit_predict, *, track=None, threshold=None, show=True):
    """Fit a model that sees only the hospital, and flag a high AUROC, for heart only [Option].

    The hospital is one-hot coded from the fixed levels in HEART_CATEGORY_LEVELS, with an
    "other" column for any value outside them. Use cross-validation folds, not
    leave-one-hospital-out, since a hospital-only model can't learn about a hospital it
    never saw. Flagged when the mean out-of-fold AUROC passes HOSPITAL_ONLY_AUROC_FLAG.
    With no site effect, the AUROC scatters around 0.5 and often falls below it, since a
    hospital with more events in a test fold has fewer in that fold's training rows. On
    400 fake rows it ranged from 0.38 to 0.53 over six seeds.
    """
    chosen = config.track_name(track)
    if chosen != "heart":
        message = ("Review (hospital_only): not applicable. GIM data comes from one hospital (public GIM docs, "
                   "pending HDN check), so a hospital-only model has nothing to separate.")
        return _finish(CheckResult("hospital_only", "review", "not applicable", message), show)
    limit = config.require("HOSPITAL_ONLY_AUROC_FLAG") if threshold is None else threshold
    if not (isinstance(limit, (int, float)) and 0.5 < limit < 1):
        raise LeakageCheckError("threshold must be a number between 0.5 and 1.")
    values = pd.Series(np.asarray(hospital, dtype=object))
    if values.isna().any():
        raise LeakageCheckError("hospital has missing values. Every row needs a hospital.")
    levels = config.require("HEART_CATEGORY_LEVELS", config.require("HEART_HOSPITAL_COLUMN"))
    level_text = [_level_key(level) for level in levels]
    text = values.map(_level_key)
    onehot = pd.DataFrame({f"hospital_{level}": (text == level).astype(float).to_numpy() for level in level_text})
    other = ~text.isin(level_text).to_numpy()
    if other.any():
        onehot["hospital_other"] = other.astype(float)
    repeats = _fold_repeats(folds, len(values))
    codes = pd.factorize(text)[0]
    for pairs in repeats:
        for train, test in pairs:
            if not np.isin(codes[test], codes[train]).any():
                raise LeakageCheckError("A fold tests only hospitals its training rows lack, as in "
                                        "leave-one-hospital-out. Use cross-validation folds for this screen.")
    scores = out_of_fold_scores(onehot, y, repeats, fit_predict)
    labels = _binary01(y, np.flatnonzero(np.isfinite(scores).any(axis=0)))
    aucs = [auroc(labels[np.isfinite(row)], row[np.isfinite(row)]) for row in scores]
    mean_auc = float(np.mean(aucs))
    flagged = mean_auc > limit
    table = so.mark_aggregate(pd.DataFrame([{"model": "hospital only", "repeats": len(aucs),
                                             "mean_auroc": round(mean_auc, 3), "threshold": limit,
                                             "flagged": "yes" if flagged else "no"}]))
    verdict = "so it's flagged" if flagged else "below the flag"
    message = (f"Review (hospital_only): a model given only the hospital scored a mean out-of-fold AUROC of "
               f"{mean_auc:.3f}, {verdict} ({limit:g}). A high value means event rates differ by site. That can be "
               "real case mix, or a shortcut the full model could lean on. Leave-one-hospital-out results show how "
               "the full model does on a site it never saw.")
    return _finish(CheckResult("hospital_only", "review", "flagged" if flagged else "not flagged", message, table,
                               {"mean_auroc": mean_auc, "threshold": limit}), show)


def review_process_ablation(X, y, schema, folds, fit_predict, *, track=None, show=True):
    """Compare care-process-only, patient-state-only, and all-feature models on the same folds [Research].

    Care-process features are those of kind "care_process", plus any feature from the
    track's CARE_PROCESS_TABLES, since orders can carry clinicians' suspicion. The rest
    (measured values and note concepts) are patient state. Reports the mean out-of-fold
    AUROC over repeats for each set.
    """
    chosen = config.track_name(track)
    features = _schema_entries(schema)
    if not isinstance(X, pd.DataFrame):
        raise LeakageCheckError("X must be a DataFrame whose columns match the schema's feature names.")
    names = [str(c) for c in X.columns]
    described = {str(f["name"]): f for f in features}
    missing = [c for c in names if c not in described]
    if missing:
        raise LeakageCheckError(f"These columns have no schema entry: {', '.join(missing)}.")
    care_tables = {str(t) for t in config.track_setting("CARE_PROCESS_TABLES", chosen)}
    care = [c for c in names if described[c].get("kind") == "care_process"
            or str(described[c].get("source_table")) in care_tables]
    state = [c for c in names if c not in set(care)]
    repeats = _fold_repeats(folds, len(X))
    records = []
    for label, columns in (("care process only", care), ("patient state only", state), ("all features", names)):
        record = {"feature_set": label, "features": len(columns), "mean_auroc": "", "repeats": len(repeats)}
        if columns:
            scores = out_of_fold_scores(X[columns], y, repeats, fit_predict)
            labels = _binary01(y, np.flatnonzero(np.isfinite(scores).any(axis=0)))
            aucs = [auroc(labels[np.isfinite(row)], row[np.isfinite(row)]) for row in scores]
            record["mean_auroc"] = round(float(np.mean(aucs)), 3)
        records.append(record)
    table = so.mark_aggregate(pd.DataFrame(records, columns=["feature_set", "features", "mean_auroc", "repeats"]))
    message = ("Review (process_ablation): out-of-fold AUROC with care-process features only, patient-state features "
               "only, and all features [Research]. If care-process-only comes close to all features, tests, orders, "
               "and timing may be carrying clinicians' suspicion into the model. Patient-state-only shows what is "
               "left without them. Which features to keep is a team decision.")
    if not care:
        message += " No feature is care process here, so that row is empty."
    return _finish(CheckResult("process_ablation", "review", "for review", message, table,
                               {"care_process": care, "patient_state": state}), show)


# ---- shared helpers ---------------------------------------------------------------------

def out_of_fold_scores(X, y, folds, fit_predict, *, repeat=None):
    """Scores from fit_predict on each fold's held-out rows: one row per repeat, NaN where untested.

    fit_predict(X_train, y_train, X_test) gets X rows (a DataFrame stays a DataFrame) and
    y as a numpy array. Errors inside it show only their type and place.
    """
    n = _n_rows(X)
    repeats = _fold_repeats(folds, n)
    chosen = range(len(repeats)) if repeat is None else [repeat]
    y_values = np.asarray(y)
    if len(y_values) != n:
        raise LeakageCheckError("X and y have different numbers of rows.")
    out = np.full((len(chosen), n), np.nan)
    for i, r in enumerate(chosen):
        tested = np.zeros(n, dtype=bool)
        for f, (train, test) in enumerate(repeats[r]):
            if tested[test].any():
                raise LeakageCheckError(f"Repeat {r + 1} tests some rows in more than one fold, so out-of-fold "
                                        "scores aren't defined. Pass one repeat's folds at a time.")
            tested[test] = True
            out[i, test] = _fit_predict_fold(fit_predict, X, y_values, train, test, f"fold {f + 1} of repeat {r + 1}")
    return out


def auroc(y, scores):
    """AUROC from ranks, with ties counted as half. y holds 0 and 1."""
    labels = np.asarray(y, dtype=float)
    values = np.asarray(scores, dtype=float)
    if labels.shape != values.shape or labels.ndim != 1:
        raise LeakageCheckError("y and scores must be one-dimensional and the same length.")
    if not np.all(np.isfinite(values)):
        raise LeakageCheckError("Scores must be finite to compute AUROC.")
    n1, n0 = int((labels == 1).sum()), int((labels == 0).sum())
    if n1 == 0 or n0 == 0 or n1 + n0 != len(labels):
        raise LeakageCheckError("AUROC needs 0 and 1 labels, with at least one of each.")
    ranks = pd.Series(values).rank(method="average").to_numpy()
    return float((ranks[labels == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def null_auroc_sd(n_events, n_non_events):
    """The SD of AUROC when scores carry no signal (Mann-Whitney): sqrt((n1 + n0 + 1) / (12 n1 n0))."""
    n1, n0 = int(n_events), int(n_non_events)
    if n1 < 1 or n0 < 1:
        raise LeakageCheckError("The null SD needs at least one event and one non-event.")
    return float(np.sqrt((n1 + n0 + 1) / (12.0 * n1 * n0)))


def _fit_predict_fold(fit_predict, X, y_values, train, test, where):
    with so.safe_errors(f"fit_predict on {where}", columns=getattr(X, "columns", ())):
        scores = np.asarray(fit_predict(_take(X, train), y_values[train], _take(X, test)), dtype=float).ravel()
    if scores.shape != (len(test),):
        raise LeakageCheckError(f"fit_predict must return one score per held-out row, on {where}.")
    if not np.all(np.isfinite(scores)):
        raise LeakageCheckError(f"fit_predict returned missing or infinite scores on {where}.")
    return scores


def _fold_repeats(folds, n_rows):
    """Folds as a list of repeats, each a list of (training rows, test rows) position arrays."""
    if isinstance(folds, _Repeats):
        return folds
    if isinstance(folds, splits.FoldPlan):
        if folds.n_rows != n_rows:
            raise LeakageCheckError("The fold plan was built for a different number of rows than these data have.")
        return _Repeats(list(pairs) for pairs in folds.repeats)
    if isinstance(folds, (np.ndarray, pd.Series)):
        numbers = np.asarray(folds)
        numbers = numbers[None, :] if numbers.ndim == 1 else numbers
        if numbers.ndim != 2 or numbers.shape[1] != n_rows or not np.issubdtype(numbers.dtype, np.integer):
            raise LeakageCheckError("Fold numbers need one whole number per row, or one row of them per repeat.")
        return _Repeats([(np.flatnonzero((row >= 0) & (row != f)), np.flatnonzero(row == f))
                         for f in np.unique(row[row >= 0])] for row in numbers)
    try:
        pairs = [_pair(pair, n_rows) for pair in folds]
    except TypeError:
        raise LeakageCheckError("folds must be a FoldPlan, fold numbers, or (training rows, test rows) pairs.") from None
    if not pairs:
        raise LeakageCheckError("folds is empty.")
    return _Repeats([pairs])


def _pair(pair, n_rows):
    try:
        train, test = pair
    except (TypeError, ValueError):
        raise LeakageCheckError("Each fold must be a (training rows, test rows) pair.") from None
    return _row_positions(train, n_rows), _row_positions(test, n_rows)


def _row_positions(rows, n_rows):
    arr = np.asarray(rows)
    if arr.dtype == bool:
        if arr.shape != (n_rows,):
            raise LeakageCheckError("A boolean row mask needs one entry per row.")
        return np.flatnonzero(arr)
    if arr.ndim != 1 or (arr.size and not np.issubdtype(arr.dtype, np.integer)):
        raise LeakageCheckError("Rows must be whole-number positions or a boolean mask.")
    arr = arr.astype(np.int64)
    if arr.size and (arr.min() < 0 or arr.max() >= n_rows):
        raise LeakageCheckError("Some fold rows are outside the data.")
    return arr


def _take(X, rows):
    return X.iloc[rows] if isinstance(X, (pd.DataFrame, pd.Series)) else np.asarray(X)[rows]


def _n_rows(X):
    try:
        return len(X)
    except TypeError:
        raise LeakageCheckError("X must be a DataFrame or an array with one row per example.") from None


def _binary01(y, positions):
    """y as an integer array, checked to hold only 0 and 1 on the given rows. Other rows become 0."""
    values = pd.Series(np.asarray(y, dtype=object))
    chosen = pd.to_numeric(values.iloc[positions], errors="coerce")
    if chosen.isna().any() or not chosen.isin([0, 1]).all():
        raise LeakageCheckError("y must hold only 0 and 1, with no missing labels, on the rows checked.")
    out = np.zeros(len(values), dtype=np.int64)
    out[positions] = chosen.to_numpy(dtype=np.int64)
    return out


def _schema_entries(schema):
    if schema is None:
        raise LeakageCheckError("A feature schema is needed: one dict per feature, with config.FEATURE_SCHEMA_FIELDS.")
    entries = schema.to_dict("records") if isinstance(schema, pd.DataFrame) else list(schema)
    for entry in entries:
        if not isinstance(entry, Mapping) or "name" not in entry:
            raise LeakageCheckError("Each schema entry must be a dict with at least a name.")
    return entries


def _text_or_blank(value):
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return ""
    return str(value)


def _min_cell_or_none(min_cell):
    """MIN_CELL when it's set (or min_cell when given). Stop checks still run without it."""
    if min_cell is not None:
        return _resolve_min_cell(min_cell)
    try:
        return _resolve_min_cell(None)
    except config.MissingSettingError:
        return None


def _resolve_min_cell(min_cell):
    k = config.require("MIN_CELL") if min_cell is None else min_cell
    if not (isinstance(k, int) and not isinstance(k, bool) and k >= 1):
        raise LeakageCheckError("min_cell must be a whole number of at least 1.")
    return k


def _one_count(n, k):
    return int(n) if n == 0 or n >= k else so.SUPPRESSED


def _parts_table(label, counts, k):
    """One row per item, its parts suppressed together, plus a total shown under the same rule."""
    records = []
    for item, parts in counts.items():
        shown = so.safe_counts(parts, k)
        records.append({label: item, "rows": _one_count(sum(parts.values()), k), **shown})
    return so.mark_aggregate(pd.DataFrame(records))


def _level_key(value):
    """Category levels as text, with 3.0 and 3 both as "3", so loaded floats match fixed levels."""
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value)


def _plural(n, noun):
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"


def _rounded(value):
    return so.SUPPRESSED if value is None else round(float(value), 3)


def _validate_overrides():
    overrides = config.require("STOP_CHECK_OVERRIDES")
    unknown = sorted(set(overrides) - set(STOP_CHECKS))
    if unknown:
        raise LeakageCheckError(f"STOP_CHECK_OVERRIDES names no stop check called {', '.join(unknown)}. "
                                f"The stop checks are: {', '.join(STOP_CHECKS)}.")
    return overrides


def _stop(name, found, table, details, show):
    reason = _validate_overrides().get(name)
    if reason is None:
        return _finish(CheckResult(name, "stop", "stopped", f"Stop ({name}): {found}", table, details), show)
    message = (f"Overridden ({name}): {found} The run continues, because STOP_CHECK_OVERRIDES gives this reason: "
               f"{reason.strip()}")
    return _finish(CheckResult(name, "stop", "overridden", message, table, details, reason.strip()), show)


def _finish(result, show):
    _LOG.append(result)
    if show:
        if result.status != "stopped":
            print(result.message)
        if result.table is not None and len(result.table):
            so.print_table(result.table)
    if result.status == "stopped":
        raise LeakageStop(result.message, result)
    return result
