"""Evaluation tables: discrimination, calibration, decision curves, risk spread, subgroups, benchmark.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. It shows one way to report the measures the
evidence rates essential, with every count checked against MIN_CELL before it shows.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * The label is binary, coded 0 and 1, with 1 the event (pending kickoff docs).
  * Diabetes rows are grouped by PATIENT_DK and heart rows by encounter, so intervals
    resample those groups (pending HDN check).
  * A metric over at least MIN_CELL rows, events, and non-events describes a group, not a
    person. Each table protects itself. In threshold_table() and decision_curve(), the
    bands of predicted risk between shown thresholds pass that rule too, since two shown
    rows can be subtracted (pending organizers).
  * Two tables over the same rows with different groupings can still be compared with
    each other. calibration_table(), risk_histogram(), decision_curve(), and
    threshold_table() all cut rows along the same order of predicted risk. On the same
    rows, their cuts together can mark out segments smaller than MIN_CELL, with the
    events in them. The notebook's cell 13 prints all four for each model. Three options,
    side by side: one cut rule shared by these tables, printing fewer of them on the same
    rows, or asking the organizers, under Q33, whether their small-count rule covers
    tables combined like this (pending organizers).
  * Plots may not leave HDN, so every curve comes back as a table that can be redrawn
    elsewhere (pending organizers).
  * The benchmark comes as a metric name, a value, and a partition (pending kickoff docs).

Open choices (settings with no default, in config.py):
  * MIN_CELL: the smallest count any table shows (pending organizers)
  * DECISION_THRESHOLD: the cut-off for threshold metrics such as sensitivity
  * DECISION_CURVE_THRESHOLDS: the threshold range for net benefit
  * HEART_SUBGROUP_COLUMNS: the heart subgroups to report
  * DIABETES_SUBGROUP_COLUMNS: the diabetes subgroups to report
  * AGE_BAND_EDGES: the age bands for subgroup tables
  * BENCHMARK_METRIC: the organizers' benchmark metric (pending kickoff docs)
  * BENCHMARK_VALUE: the benchmark's value (pending kickoff docs)
  * BENCHMARK_PARTITION: the partition the benchmark is measured on (pending kickoff docs)

What it reports. [Research] A review rates four measures as essential: AUROC, a
calibration plot with calibration-in-the-large and slope, a decision curve, and the
spread of predicted risks by outcome. It calls the Brier score acceptable but not
essential, and advises against AUPRC, so AUPRC is a secondary figure here. [Rubric]
Tables lead with the organizers' benchmark metric once BENCHMARK_METRIC is set.

    metric_table(y, risk, groups)          estimates with bootstrap intervals
    cv_metric_tables(cv_result, y, groups) the same per repeat, plus the spread across repeats
    calibration_table(y, risk)             quantile bins, merged until each holds MIN_CELL
    risk_histogram(y, risk)                predicted risks by outcome, binned and suppressed
    decision_curve(y, risk)                net benefit by threshold, with no interval
    threshold_table(y, risk, thresholds)   sensitivity, specificity, PPV, and NPV per cut-off
    subgroup_table(y, risk, data, by)      metrics per subgroup, with small ones suppressed
    subgroup_tables(y, risk, data)         one table per configured subgroup column
    benchmark_comparison(y, risk, ...)     the estimate beside BENCHMARK_VALUE

Every function returns a table marked as aggregate, for safe_output.print_table(). None
prints rows, IDs, or single predictions. Errors from bad inputs name columns and rules,
and any other error is replaced by safe_output.safe_errors().

Definitions. Risks are clipped to [1e-6, 1 - 1e-6] before any logit, so a linear
probability model's 0 and 1 don't break the fits. Calibration-in-the-large is the
intercept of a logistic GLM with logit(risk) as an offset, so 0 is ideal. It's solved
directly from that GLM's one score equation, since statsmodels' IRLS diverged on some
clipped risks while reporting convergence. The calibration slope is the coefficient on
logit(risk) in a logistic GLM (statsmodels) with an intercept, so 1 is ideal. A fit
whose score equations don't hold at its result counts as no fit. When the outcome
classes don't overlap on logit(risk), the slope has no finite value and shows as "not
estimable". Net benefit at threshold t is
TP/n - FP/n x t/(1 - t), counting risk >= t as positive, as the exporter does. Intervals
are percentile bootstrap intervals that resample groups (patients or encounters) with
replacement, seeded from SEED, with every metric computed on the same resamples. They
treat the predictions as fixed, so they leave out the variation from refitting.
"""
from __future__ import annotations

import math
import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.special import expit
from sklearn.metrics import average_precision_score, roc_auc_score

from stage1 import config
from stage1 import safe_output as so

EPSILON = 1e-6
AGE_BAND_COLUMN = "age_band"
OUTSIDE_BANDS = "(outside the bands)"
NOT_ESTIMABLE = "not estimable"
NEEDS_THRESHOLD = "needs DECISION_THRESHOLD"
DEFAULT_METRICS = ("auroc", "calibration_in_the_large", "calibration_slope", "brier", "auprc")
SUBGROUP_METRICS = ("auroc", "calibration_in_the_large", "calibration_slope", "brier", "mean_risk")
_COUNT_ROWS = ("rows", "events", "non_events")


class EvaluationError(config.Stage1Error, ValueError):
    """Evaluation refused its inputs. Messages hold names and counts, never data values."""


@dataclass(frozen=True)
class MetricInfo:
    name: str
    role: str        # essential, acceptable, secondary, descriptive, or threshold
    label: str
    better: str      # what a better value looks like
    needs_threshold: bool = False


METRICS = {
    "auroc": MetricInfo("auroc", "essential", "[Research]", "higher"),
    "calibration_in_the_large": MetricInfo("calibration_in_the_large", "essential", "[Research]", "closer to 0"),
    "calibration_slope": MetricInfo("calibration_slope", "essential", "[Research]", "closer to 1"),
    "brier": MetricInfo("brier", "acceptable", "[Research]", "lower"),
    "auprc": MetricInfo("auprc", "secondary", "[Research]", "higher"),
    "mean_risk": MetricInfo("mean_risk", "descriptive", "[Option]", "closer to the event rate"),
    "event_rate": MetricInfo("event_rate", "descriptive", "[Option]", "none"),
    "sensitivity": MetricInfo("sensitivity", "threshold", "[Option]", "higher", True),
    "specificity": MetricInfo("specificity", "threshold", "[Option]", "higher", True),
    "ppv": MetricInfo("ppv", "threshold", "[Option]", "higher", True),
    "npv": MetricInfo("npv", "threshold", "[Option]", "higher", True),
    "accuracy": MetricInfo("accuracy", "threshold", "[Option]", "higher", True),
    "balanced_accuracy": MetricInfo("balanced_accuracy", "threshold", "[Option]", "higher", True),
    "f1": MetricInfo("f1", "threshold", "[Option]", "higher", True),
    "flagged_fraction": MetricInfo("flagged_fraction", "threshold", "[Option]", "none", True),
}

# Spellings the organizers might use for BENCHMARK_METRIC, compared in lower case with
# anything other than letters and digits removed.
METRIC_ALIASES = {
    "auroc": "auroc", "auc": "auroc", "rocauc": "auroc", "aucroc": "auroc", "cstatistic": "auroc",
    "cindex": "auroc", "areaundertheroccurve": "auroc", "areaunderthecurve": "auroc",
    "auprc": "auprc", "prauc": "auprc", "aucpr": "auprc", "averageprecision": "auprc", "ap": "auprc",
    "brier": "brier", "brierscore": "brier",
    "sensitivity": "sensitivity", "recall": "sensitivity", "tpr": "sensitivity", "truepositiverate": "sensitivity",
    "specificity": "specificity", "tnr": "specificity", "truenegativerate": "specificity",
    "ppv": "ppv", "precision": "ppv", "positivepredictivevalue": "ppv",
    "npv": "npv", "negativepredictivevalue": "npv",
    "accuracy": "accuracy", "balancedaccuracy": "balanced_accuracy", "f1": "f1", "f1score": "f1",
    "calibrationslope": "calibration_slope", "calibrationinthelarge": "calibration_in_the_large",
    "citl": "calibration_in_the_large",
}


# ---- input checks shared with models.py ------------------------------------------------

def binary_labels(y, n=None, error=EvaluationError, name="y"):
    """y as a 0/1 integer array. Raises `error` naming the rule, never a value."""
    values = y.to_numpy() if isinstance(y, (pd.Series, pd.Index)) else np.asarray(y)
    if values.ndim != 1:
        raise error(f"{name} must be one-dimensional.")
    if n is not None and len(values) != n:
        raise error(f"{name} has {len(values)} rows, but {n} were expected.")
    series = pd.Series(values)
    if series.isna().any():
        raise error(f"{name} has missing labels. Drop unlabelled rows first.")
    if pd.api.types.is_bool_dtype(series):
        return series.to_numpy(dtype=np.int64)
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.isna().any() or not numeric.isin([0, 1]).all():
        raise error(f"{name} must hold only 0 and 1, or True and False.")
    return numeric.to_numpy(dtype=np.int64)


def risk_values(risk, n=None, error=EvaluationError, name="risk"):
    """Predicted risks as a float array in [0, 1], with no missing values."""
    values = risk.to_numpy() if isinstance(risk, (pd.Series, pd.Index)) else np.asarray(risk)
    if values.ndim != 1:
        raise error(f"{name} must be one-dimensional.")
    if not (pd.api.types.is_numeric_dtype(values.dtype) and not pd.api.types.is_bool_dtype(values.dtype)):
        raise error(f"{name} must be numeric.")
    values = values.astype(float)
    if n is not None and len(values) != n:
        raise error(f"{name} has {len(values)} rows, but {n} were expected.")
    if np.isnan(values).any():
        raise error(f"{name} has missing values. Pass only rows with a prediction.")
    if (values < 0).any() or (values > 1).any():
        raise error(f"{name} must hold probabilities in [0, 1]. models.predict_risk() clips a linear "
                    "probability model's output to that range.")
    return values


def group_codes(groups, n, error=EvaluationError):
    """Integer codes for the resampling groups, or None. A DataFrame combines its columns.

    For heart rows pooled across partitions, pass the partition and encounter_num columns
    together, since encounter_num can repeat across partitions for different encounters.
    """
    if groups is None:
        return None
    if isinstance(groups, pd.DataFrame):
        if len(groups) != n:
            raise error(f"groups has {len(groups)} rows, but {n} were expected.")
        if groups.isna().to_numpy().any():
            raise error("groups has missing values. Every row needs a group.")
        return groups.groupby(list(groups.columns), sort=False).ngroup().to_numpy(dtype=np.int64)
    values = groups.to_numpy() if isinstance(groups, (pd.Series, pd.Index)) else np.asarray(groups)
    if values.ndim != 1 or len(values) != n:
        raise error(f"groups must be one-dimensional with {n} rows.")
    codes, _ = pd.factorize(pd.Series(values))
    if (codes < 0).any():
        raise error("groups has missing values. Every row needs a group.")
    return codes.astype(np.int64)


def refuse_never_print(columns, role, error=EvaluationError):
    """Refuse identifier and free-text columns by name, since their values would print."""
    blocked = {c.lower() for c in config.never_print_columns()}
    bad = [str(c) for c in columns if str(c).lower() in blocked]
    if bad:
        raise error(f"{', '.join(bad)} hold identifiers or free text, so they can't be used {role}.")


# ---- metrics ---------------------------------------------------------------------------

def auroc(y, risk, weights=None):
    """Area under the ROC curve. NaN when only one outcome class is present."""
    y, risk, w = _positive_weights(y, risk, weights)
    if not _both_classes(y):
        return math.nan
    return float(roc_auc_score(y, risk, sample_weight=w))


def auprc(y, risk, weights=None):
    """Average precision, a secondary figure. NaN when only one outcome class is present."""
    y, risk, w = _positive_weights(y, risk, weights)
    if not _both_classes(y):
        return math.nan
    return float(average_precision_score(y, risk, sample_weight=w))


def brier(y, risk, weights=None):
    """Mean squared difference between risk and outcome. Lower is better."""
    return float(np.average((np.asarray(risk, dtype=float) - y) ** 2, weights=weights))


def calibration_in_the_large(y, risk, weights=None):
    """Intercept of a logistic GLM with logit(risk) as an offset. 0 is ideal.

    Above 0, the model underestimates risk on average. Below 0, it overestimates it.
    The intercept a solves sum of w x (y - expit(a + logit(risk))) = 0. The left side
    falls steadily as a rises, so with both classes present it has exactly one root,
    found here by bracketing. statsmodels 0.14.1's IRLS reported converged=True with an
    intercept near -1.8e15 on a bootstrap resample of clipped linear probability risks
    whose root was -0.31, so the GLM isn't used for this one.
    """
    y, risk, w = _positive_weights(y, risk, weights)
    if not _both_classes(y):
        return math.nan
    return _offset_intercept(np.asarray(y, dtype=float), clipped_logit(risk), w)


def calibration_slope(y, risk, weights=None):
    """Coefficient on logit(risk) in a logistic GLM with an intercept. 1 is ideal.

    Below 1, predictions are too extreme, which often comes with overfitting. NaN when
    the classes don't overlap on logit(risk), since the slope then has no finite value.
    """
    return logistic_line(clipped_logit(risk), y, weights)[1]


def logistic_line(x, y, weights=None):
    """(intercept, slope) of a logistic GLM of y on one score x, or (nan, nan) with no finite fit.

    The calibration slope uses x = logit(risk). Platt recalibration in models.py uses the
    model's own score. statsmodels 0.14.1 reports converged=True with a huge slope on
    separated data, so separation is checked here first.
    """
    x = np.asarray(x, dtype=float)
    y, x, w = _positive_weights(np.asarray(y), x, weights)
    if not _classes_overlap(x, y):
        return math.nan, math.nan
    params = _logistic_glm(y, np.column_stack([np.ones_like(x), x]), weights=w)
    if params is None:
        return math.nan, math.nan
    return float(params[0]), float(params[1])


def clipped_logit(risk):
    """logit(risk) after clipping risk to [EPSILON, 1 - EPSILON]."""
    p = np.clip(np.asarray(risk, dtype=float), EPSILON, 1.0 - EPSILON)
    return np.log(p) - np.log1p(-p)


def compute_metric(name, y, risk, weights=None, threshold=None):
    """One metric by name, from METRICS. Threshold metrics need a threshold."""
    if name not in METRICS:
        raise EvaluationError(f"Unknown metric {name}. Known: {', '.join(METRICS)}.")
    if name == "auroc":
        return auroc(y, risk, weights)
    if name == "auprc":
        return auprc(y, risk, weights)
    if name == "brier":
        return brier(y, risk, weights)
    if name == "calibration_in_the_large":
        return calibration_in_the_large(y, risk, weights)
    if name == "calibration_slope":
        return calibration_slope(y, risk, weights)
    if name == "mean_risk":
        return float(np.average(risk, weights=weights))
    if name == "event_rate":
        return float(np.average(y, weights=weights))
    if threshold is None:
        raise EvaluationError(f"{name} needs a threshold. Set DECISION_THRESHOLD or pass threshold=.")
    return _threshold_metric(name, *_confusion(y, risk, threshold, weights))


# ---- the metric table and bootstrap intervals ------------------------------------------

@so.safe_errors("metric table")
def metric_table(y, risk, groups=None, metrics=None, threshold=None, bootstrap=True, resamples=None,
                 ci_level=None, min_cell=None, purpose="bootstrap"):
    """Counts and metrics for one set of predictions, with bootstrap intervals.

    groups: patient IDs (diabetes) or encounters (heart), so intervals resample groups.
    Without groups, rows are resampled, which understates the width when a patient has
    several rows. Everything is suppressed when rows, events, or non-events fall under
    MIN_CELL. A threshold metric is suppressed when its flagged or unflagged group fails
    the same rule. threshold defaults to DECISION_THRESHOLD when that is set. Two calls
    with the same purpose and the same groups draw the same resamples, so intervals for
    two models scored on the same rows are paired.
    """
    k = _min_cell(min_cell)
    y = binary_labels(y)
    risk = risk_values(risk, len(y))
    codes = group_codes(groups, len(y))
    names = _metric_names(metrics)
    threshold = _threshold_or_setting(threshold)
    return _metric_table(y, risk, codes, names, threshold, bootstrap, resamples, ci_level, k, purpose)


@so.safe_errors("bootstrap intervals")
def bootstrap_intervals(y, risk, groups=None, metrics=None, threshold=None, resamples=None, ci_level=None,
                        min_cell=None, purpose="bootstrap"):
    """Percentile intervals per metric: {name: (low, high, resamples used)}.

    It refuses rows whose count, events, or non-events fall under MIN_CELL, as
    metric_table() does. A resample where a metric is undefined, such as one with a
    single outcome class, is left out of that metric's interval and counted.
    """
    k = _min_cell(min_cell)
    y = binary_labels(y)
    risk = risk_values(risk, len(y))
    if so.suppress_rows([len(y)], [int(y.sum())], k)[0]:
        raise EvaluationError("Too few rows, events, or non-events for intervals under MIN_CELL.")
    names = _metric_names(metrics)
    values = _bootstrap(y, risk, group_codes(groups, len(y)), names, _threshold_or_setting(threshold),
                        resamples, purpose)
    level = _ci_level(ci_level)
    return {name: _interval(values[:, j], level) for j, name in enumerate(names)}


@so.safe_errors("cross-validation metric tables")
def cv_metric_tables(cv_result, y, groups=None, metrics=None, threshold=None, bootstrap=True, resamples=None,
                     ci_level=None, min_cell=None):
    """Metrics per repeat of a models.CVResult, and their spread across repeats.

    Returns {"per_repeat": table, "across_repeats": table}. Each repeat's out-of-fold
    predictions get their own bootstrap interval. The spread across repeats (mean, SD,
    min, max of the point estimates) is reported separately, since pooling repeats
    would count each row once per repeat.
    """
    k = _min_cell(min_cell)
    y = binary_labels(y)
    risk_all, fold_all = np.asarray(cv_result.risk, dtype=float), np.asarray(cv_result.fold)
    if risk_all.ndim != 2 or risk_all.shape[1] != len(y) or fold_all.shape != risk_all.shape:
        raise EvaluationError("cv_result doesn't match y: its predictions need one column per row of y.")
    codes = group_codes(groups, len(y))
    names = _metric_names(metrics)
    threshold = _threshold_or_setting(threshold)
    tables = []
    for repeat in range(risk_all.shape[0]):
        tested = fold_all[repeat] >= 0
        repeat_codes = None if codes is None else codes[tested]
        table = _metric_table(y[tested], risk_values(risk_all[repeat][tested]), repeat_codes, names, threshold,
                              bootstrap, resamples, ci_level, k, f"bootstrap:{cv_result.name}:repeat{repeat}")
        table.insert(0, "repeat", repeat + 1)
        tables.append(table)
    per_repeat = so.mark_aggregate(pd.concat(tables, ignore_index=True))
    records = []
    for name in names:
        estimates = per_repeat.loc[per_repeat["metric"] == name, "estimate"]
        numbers = np.array([v for v in estimates if _is_number(v)], dtype=float)
        hidden = len(numbers) < len(estimates)
        record = {"metric": name, "repeats": int(len(estimates))}
        reasons = [v for v in estimates if not _is_number(v)]
        for key, fn in (("mean", np.mean), ("sd", lambda a: np.std(a, ddof=1)), ("min", np.min), ("max", np.max)):
            if hidden:
                record[key] = so.SUPPRESSED if so.SUPPRESSED in reasons else reasons[0]
            elif key == "sd" and len(numbers) < 2:
                record[key] = ""
            else:
                record[key] = round(float(fn(numbers)), 4)
        records.append(record)
    across = so.mark_aggregate(pd.DataFrame(records, columns=["metric", "repeats", "mean", "sd", "min", "max"]))
    return {"per_repeat": per_repeat, "across_repeats": across}


# ---- calibration, risk spread, decision curve, thresholds ------------------------------

@so.safe_errors("calibration table")
def calibration_table(y, risk, bins=None, min_cell=None):
    """Calibration-plot data: mean predicted risk and observed rate in quantile bins.

    bins (CALIBRATION_BINS by default) equal-count bins by predicted risk are merged with
    their neighbours, from the lowest risk up, until each holds at least MIN_CELL rows,
    events, and non-events. Bin labels are ranks, such as "2-4 of 10", never risk values,
    so no single prediction shows.
    """
    k = _min_cell(min_cell)
    y = binary_labels(y)
    risk = risk_values(risk, len(y))
    if not len(y):
        raise EvaluationError("There are no rows to evaluate.")
    m = min(_whole(config.require("CALIBRATION_BINS") if bins is None else bins, "bins", 1), len(y))
    order = np.argsort(risk, kind="stable")
    rank_bin = np.empty(len(y), dtype=np.int64)
    rank_bin[order] = (np.arange(len(y)) * m) // len(y)
    counts = np.bincount(rank_bin, minlength=m)
    events = np.bincount(rank_bin, weights=y, minlength=m).round().astype(np.int64)
    sums = np.bincount(rank_bin, weights=risk, minlength=m)
    records = []
    for first, last in _merge_spans(counts, events, k):
        n, ev, total = int(counts[first:last + 1].sum()), int(events[first:last + 1].sum()), sums[first:last + 1].sum()
        label = f"{first + 1} of {m}" if first == last else f"{first + 1}-{last + 1} of {m}"
        records.append({"risk_bins": label, "n": n, "events": ev,
                        "mean_risk": round(total / n, 4), "observed_rate": round(ev / n, 4)})
    table = pd.DataFrame(records, columns=["risk_bins", "n", "events", "mean_risk", "observed_rate"])
    return so.suppress_table(table, "risk_bins", n="n", events="events", min_cell=k)


@so.safe_errors("risk histogram")
def risk_histogram(y, risk, bins=None, min_cell=None, merge_sparse=False):
    """Counts of events and non-events per equal-width bin of predicted risk on [0, 1].

    bins defaults to RISK_HISTOGRAM_BINS. A bin under MIN_CELL rows, events, or
    non-events is suppressed, with complementary suppression, and a Total row follows.
    merge_sparse=True merges neighbouring bins instead, as calibration_table() does, so
    the labels show the merged range.
    """
    k = _min_cell(min_cell)
    y = binary_labels(y)
    risk = risk_values(risk, len(y))
    m = _whole(config.require("RISK_HISTOGRAM_BINS") if bins is None else bins, "bins", 1)
    edges = np.arange(m + 1) / m
    index = np.clip(np.searchsorted(edges, risk, side="right") - 1, 0, m - 1)
    counts = np.bincount(index, minlength=m)
    events = np.bincount(index, weights=y, minlength=m).round().astype(np.int64)
    spans = _merge_spans(counts, events, k) if merge_sparse else [(i, i) for i in range(m)]
    records = []
    for first, last in spans:
        closing = "]" if last == m - 1 else ")"
        records.append({"risk_range": f"[{edges[first]:.2f}, {edges[last + 1]:.2f}{closing}",
                        "n": int(counts[first:last + 1].sum()), "events": int(events[first:last + 1].sum())})
    table = pd.DataFrame(records, columns=["risk_range", "n", "events"])
    return so.suppress_table(table, "risk_range", n="n", events="events", min_cell=k, total=True)


@so.safe_errors("decision curve")
def decision_curve(y, risk, thresholds=None, min_cell=None):
    """Net benefit of the model, of treating everyone, and of treating no one, by threshold.

    thresholds: DECISION_CURVE_THRESHOLDS (start, stop, step) by default, or a list.
    No interval is given, as the evidence advises for net benefit. A threshold whose
    flagged or unflagged group falls under MIN_CELL rows, events, or non-events shows
    the model's net benefit as suppressed. So does a threshold where the band of
    predicted risks between it and the next shown threshold does, since two shown net
    benefits can be solved for the rows and events between them. Such bands merge with
    their neighbours, as in calibration_table().
    """
    k = _min_cell(min_cell)
    y = binary_labels(y)
    risk = risk_values(risk, len(y))
    grid = _threshold_grid(thresholds)
    n, events = len(y), int(y.sum())
    overall_hidden = bool(so.suppress_rows([n], [events], k)[0])
    visible = _visible_thresholds(y, risk, grid, k)
    records = []
    for t in grid:
        flagged = risk >= t
        tp, fp = int((flagged & (y == 1)).sum()), int((flagged & (y == 0)).sum())
        odds = t / (1.0 - t)
        hidden = (overall_hidden or t not in visible
                  or _two_by_two_hidden(tp, fp, events - tp, n - events - fp, k))
        treat_all = events / n - (1.0 - events / n) * odds
        records.append({"threshold": round(float(t), 6),
                        "net_benefit_model": so.SUPPRESSED if hidden else round(tp / n - fp / n * odds, 6),
                        "net_benefit_treat_all": so.SUPPRESSED if overall_hidden else round(treat_all, 6),
                        "net_benefit_treat_none": 0.0})
    columns = ["threshold", "net_benefit_model", "net_benefit_treat_all", "net_benefit_treat_none"]
    return so.mark_aggregate(pd.DataFrame(records, columns=columns))


@so.safe_errors("threshold table")
def threshold_table(y, risk, thresholds=None, min_cell=None):
    """Sensitivity, specificity, PPV, NPV, and the flagged fraction at each threshold.

    thresholds defaults to DECISION_THRESHOLD. To choose that setting without touching
    validation or test rows, run this on training out-of-fold predictions with a list of
    candidate thresholds, and compare them side by side. A threshold whose flagged or
    unflagged group falls under MIN_CELL rows, events, or non-events is suppressed. So
    is a threshold where the band of predicted risks between it and the next shown
    threshold does, since two shown rows can be subtracted. Such bands merge with their
    neighbours, as in calibration_table().
    """
    k = _min_cell(min_cell)
    y = binary_labels(y)
    risk = risk_values(risk, len(y))
    if thresholds is None:
        grid = [config.require("DECISION_THRESHOLD")]
    else:
        grid = [thresholds] if np.isscalar(thresholds) else list(thresholds)
    grid = _check_thresholds(grid)
    visible = _visible_thresholds(y, risk, grid, k)
    names = ("sensitivity", "specificity", "ppv", "npv", "flagged_fraction")
    records = []
    for t in grid:
        tp, fp, fn, tn = _confusion(y, risk, t)
        hidden = t not in visible or _two_by_two_hidden(int(tp), int(fp), int(fn), int(tn), k)
        record = {"threshold": round(float(t), 6)}
        for name in names:
            record[name] = so.SUPPRESSED if hidden else _number(_threshold_metric(name, tp, fp, fn, tn))
        records.append(record)
    return so.mark_aggregate(pd.DataFrame(records, columns=["threshold", *names]))


# ---- subgroups -------------------------------------------------------------------------

def age_bands(values, edges=None):
    """Age-band labels such as "[40, 65)", from AGE_BAND_EDGES. The last band includes its top edge.

    Missing ages become "(missing)" and ages outside the edges "(outside the bands)", so
    every row lands in exactly one group.
    """
    edges = list(config.require("AGE_BAND_EDGES") if edges is None else edges)
    if len(edges) < 2 or not all(_is_number(e) for e in edges) or any(a >= b for a, b in zip(edges, edges[1:])):
        raise EvaluationError("Age band edges must be at least two increasing numbers.")
    series = values if isinstance(values, pd.Series) else pd.Series(np.asarray(values))
    if not (pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)):
        raise EvaluationError("Ages must be numeric to fall into bands.")
    ages = series.to_numpy(dtype=float)
    labels = np.full(len(ages), OUTSIDE_BANDS, dtype=object)
    labels[np.isnan(ages)] = so.MISSING_LABEL
    for i, (low, high) in enumerate(zip(edges, edges[1:])):
        last = i == len(edges) - 2
        inside = (ages >= low) & ((ages <= high) if last else (ages < high))
        labels[inside] = f"[{low:g}, {high:g}{']' if last else ')'}"
    return pd.Series(labels, index=series.index, name=AGE_BAND_COLUMN)


@so.safe_errors("subgroup table")
def subgroup_table(y, risk, data, by, groups=None, metrics=SUBGROUP_METRICS, threshold=None, bootstrap=True,
                   resamples=None, ci_level=None, min_cell=None, purpose="subgroups"):
    """Counts and metrics per subgroup, with intervals, and small subgroups suppressed.

    data: a DataFrame aligned row by row with y and risk, holding the `by` columns.
    by: one column, or several for an intersection such as sex by age band. Missing
    values form their own "(missing)" group. A subgroup under MIN_CELL rows, events, or
    non-events is hidden with its label, and complementary suppression hides more until
    the hidden ones can't be recovered from the total.
    """
    k = _min_cell(min_cell)
    y = binary_labels(y)
    risk = risk_values(risk, len(y))
    if not isinstance(data, pd.DataFrame) or len(data) != len(y):
        raise EvaluationError("data must be a DataFrame with one row per prediction.")
    by = [by] if isinstance(by, str) else list(by)
    missing = [str(c) for c in by if c not in data.columns]
    if missing:
        raise EvaluationError(f"Subgroup columns not in data: {', '.join(missing)}.")
    refuse_never_print(by, "as subgroups")
    clash = [c for c in by if c in ("n", "events", "non_events")]
    if clash:
        raise EvaluationError(f"Rename {', '.join(clash)} first, since the table uses that name.")
    codes = group_codes(groups, len(y))
    names = _metric_names(metrics, lead_with_benchmark=False)
    threshold = _threshold_or_setting(threshold)
    keys = data[by].reset_index(drop=True).astype(object)
    keys = keys.where(keys.notna(), so.MISSING_LABEL)
    positions = keys.groupby(by, sort=False, dropna=False).indices
    found = sorted(((key if isinstance(key, tuple) else (key,), pos) for key, pos in positions.items()),
                   key=lambda item: tuple(_sort_key(v) for v in item[0]))
    sizes = [len(pos) for _, pos in found]
    event_counts = [int(y[pos].sum()) for _, pos in found]
    hide = so.suppress_rows(sizes, event_counts, k)
    level = _ci_level(ci_level)
    records = []
    for (key, pos), hidden, n, ev in zip(found, hide, sizes, event_counts):
        record = dict(zip(by, key))
        record.update({"n": n, "events": ev})
        if not hidden:
            sub_codes = None if codes is None else codes[pos]
            label = ",".join(str(v) for v in key)
            values = (_bootstrap(y[pos], risk[pos], sub_codes, names, threshold, resamples, f"{purpose}:{label}")
                      if bootstrap else None)
            for j, name in enumerate(names):
                estimate = _estimate(name, y[pos], risk[pos], threshold, k)
                record[name] = estimate
                if bootstrap:
                    low, high, _ = _interval(values[:, j], level)
                    shown = _is_number(estimate)
                    record[f"{name}_low"] = _number(low) if shown else estimate
                    record[f"{name}_high"] = _number(high) if shown else estimate
        records.append(record)
    columns = list(by) + ["n", "events"]
    for name in names:
        columns += [name] + ([f"{name}_low", f"{name}_high"] if bootstrap else [])
    table = pd.DataFrame(records, columns=columns)
    return so.suppress_table(table, by, n="n", events="events", min_cell=k)


@so.safe_errors("subgroup tables")
def subgroup_tables(y, risk, data, columns=None, track=None, age_column="age", **options):
    """subgroup_table() for each column in HEART_ or DIABETES_SUBGROUP_COLUMNS.

    "age_band" in the list is built from data[age_column] with AGE_BAND_EDGES when data
    has no such column. Returns {column: table}. Other options pass to subgroup_table().
    """
    chosen = config.track_setting("SUBGROUP_COLUMNS", track) if columns is None else columns
    chosen = [chosen] if isinstance(chosen, str) else list(chosen)
    frame = data
    if AGE_BAND_COLUMN in chosen and AGE_BAND_COLUMN not in data.columns:
        if age_column not in data.columns:
            raise EvaluationError(f"age_band needs the {age_column} column, which data doesn't have.")
        frame = data.assign(**{AGE_BAND_COLUMN: age_bands(data[age_column]).to_numpy()})
    return {column: subgroup_table(y, risk, frame, column, **options) for column in chosen}


# ---- the benchmark ---------------------------------------------------------------------

def benchmark_metric_name(text):
    """The METRICS name for a benchmark metric as the organizers might write it, such as "AUC"."""
    if not (isinstance(text, str) and text.strip()):
        raise EvaluationError("The benchmark metric must be a name, such as 'AUROC'.")
    key = "".join(ch for ch in text.lower() if ch.isalnum())
    if key in METRIC_ALIASES:
        return METRIC_ALIASES[key]
    supported = sorted(set(METRIC_ALIASES.values()))
    raise EvaluationError(f"BENCHMARK_METRIC isn't one this module computes. Supported: {', '.join(supported)}. "
                          "Add it to METRICS and METRIC_ALIASES, or compare it by hand.")


@so.safe_errors("benchmark comparison")
def benchmark_comparison(y, risk, evaluated_partition, groups=None, metric=None, value=None, partition=None,
                         threshold=None, bootstrap=True, resamples=None, ci_level=None, min_cell=None):
    """The team's estimate beside the organizers' benchmark, as a two-column table.

    metric, value, and partition default to BENCHMARK_METRIC, BENCHMARK_VALUE, and
    BENCHMARK_PARTITION (pending kickoff docs). evaluated_partition names where the
    predictions come from, such as "validation" or "cross-validation (train)". The table
    gives the difference and whether the interval includes the benchmark value, and
    says so when the two partitions differ. It doesn't grade the difference.
    """
    k = _min_cell(min_cell)
    if not (isinstance(evaluated_partition, str) and evaluated_partition.strip()):
        raise EvaluationError("evaluated_partition must name where the predictions come from, such as 'validation'.")
    given = config.require("BENCHMARK_METRIC") if metric is None else metric
    name = benchmark_metric_name(given)
    bench = config.require("BENCHMARK_VALUE") if value is None else value
    if not _is_number(bench):
        raise EvaluationError("The benchmark value must be a number.")
    bench_partition = config.require("BENCHMARK_PARTITION") if partition is None else partition
    y = binary_labels(y)
    risk = risk_values(risk, len(y))
    codes = group_codes(groups, len(y))
    threshold = _threshold_or_setting(threshold)
    table = _metric_table(y, risk, codes, [name], threshold, bootstrap, resamples, ci_level, k, "bootstrap:benchmark")
    row = table[table["metric"] == name].iloc[0]
    estimate, low, high = row["estimate"], row["ci_low"], row["ci_high"]
    info = METRICS[name]
    items = [("benchmark metric", given), ("computed as", name), ("benchmark value", float(bench)),
             ("benchmark partition", bench_partition), ("evaluated partition", evaluated_partition),
             ("estimate", estimate), ("interval low", low), ("interval high", high)]
    if _is_number(estimate):
        items.append(("difference (estimate minus benchmark)", round(float(estimate) - float(bench), 4)))
        if _is_number(low) and _is_number(high):
            if low <= bench <= high:
                position = "the interval includes the benchmark value"
            elif low > bench:
                position = "the interval lies above the benchmark value"
            else:
                position = "the interval lies below the benchmark value"
            items.append(("position", position))
    items.append(("better values are", info.better))
    if evaluated_partition.strip().lower() != str(bench_partition).lower():
        note = (f"The benchmark is measured on {bench_partition}, and this estimate comes from "
                f"{evaluated_partition}, so the two aren't measured on the same rows.")
        if str(bench_partition).lower() == "test":
            note += " The organizers hold the test labels, so a test comparison needs their score."
        items.append(("note", note))
    out = pd.DataFrame(items, columns=["item", "value"])
    out["value"] = out["value"].astype(object)
    return so.mark_aggregate(out)


# ---- helpers ---------------------------------------------------------------------------

def _metric_table(y, risk, codes, names, threshold, bootstrap, resamples, ci_level, k, purpose):
    n, events = len(y), int(y.sum())
    hidden = bool(so.suppress_rows([n], [events], k)[0])
    records = [{"metric": label, "role": "count", "label": "", "estimate": so.SUPPRESSED if hidden else count,
                "ci_low": "", "ci_high": "", "resamples_used": ""}
               for label, count in zip(_COUNT_ROWS, (n, events, n - events))]
    values = None
    if bootstrap and not hidden:
        values = _bootstrap(y, risk, codes, names, threshold, resamples, purpose)
    level = _ci_level(ci_level) if bootstrap else None
    for j, name in enumerate(names):
        info = METRICS[name]
        record = {"metric": name, "role": info.role, "label": info.label}
        if hidden:
            estimate = so.SUPPRESSED
        else:
            estimate = _estimate(name, y, risk, threshold, k)
        record["estimate"] = estimate
        if values is not None and _is_number(estimate):
            low, high, used = _interval(values[:, j], level)
            record.update({"ci_low": _number(low), "ci_high": _number(high), "resamples_used": used})
        else:
            shown = estimate if not _is_number(estimate) else ""
            record.update({"ci_low": shown, "ci_high": shown, "resamples_used": ""})
        records.append(record)
    columns = ["metric", "role", "label", "estimate", "ci_low", "ci_high", "resamples_used"]
    return so.mark_aggregate(pd.DataFrame(records, columns=columns, dtype=object))   # counts stay whole numbers


def _estimate(name, y, risk, threshold, k):
    """A metric's point estimate as a rounded number, or the reason it doesn't show."""
    if METRICS[name].needs_threshold:
        if threshold is None:
            return NEEDS_THRESHOLD
        tp, fp, fn, tn = _confusion(y, risk, threshold)
        if _two_by_two_hidden(int(tp), int(fp), int(fn), int(tn), k):
            return so.SUPPRESSED
    return _number(compute_metric(name, y, risk, threshold=threshold))


def _bootstrap(y, risk, codes, names, threshold, resamples, purpose):
    """A (resamples x metrics) array of metric values on group resamples. NaN where undefined."""
    count = _whole(config.require("BOOTSTRAP_RESAMPLES") if resamples is None else resamples, "resamples", 1)
    if codes is None:
        codes = np.arange(len(y))
    _, codes = np.unique(codes, return_inverse=True)
    n_groups = int(codes.max()) + 1 if len(codes) else 0
    rng = config.rng(purpose)
    values = np.full((count, len(names)), np.nan)
    usable = [j for j, name in enumerate(names) if not (METRICS[name].needs_threshold and threshold is None)]
    if not n_groups:
        return values
    for b in range(count):
        weights = np.bincount(rng.integers(0, n_groups, size=n_groups), minlength=n_groups)[codes].astype(float)
        keep = weights > 0
        yb, rb, wb = y[keep], risk[keep], weights[keep]
        for j in usable:
            values[b, j] = compute_metric(names[j], yb, rb, wb, threshold)
    return values


def _interval(column, level):
    finite = column[np.isfinite(column)]
    if not finite.size:
        return math.nan, math.nan, 0
    tail = (1.0 - level) / 2.0
    low, high = np.quantile(finite, [tail, 1.0 - tail])
    return float(low), float(high), int(finite.size)


def _logistic_glm(y, exog, offset=None, weights=None):
    """statsmodels GLM parameters, or None when no fit solves the score equations.

    statsmodels 0.14.1 can report converged=True far from the optimum, so the score
    equations are checked at the result. If IRLS fails that check, Newton's method gets
    one try before the fit counts as none.
    """
    model = sm.GLM(y, exog, family=sm.families.Binomial(), offset=offset, freq_weights=weights)
    for options in ({}, {"method": "newton", "maxiter": 200}):
        with warnings.catch_warnings(), np.errstate(all="ignore"):
            warnings.simplefilter("ignore")
            try:
                result = model.fit(**options)
            except (ValueError, np.linalg.LinAlgError, OverflowError):
                continue
        params = np.asarray(result.params, dtype=float)
        if (getattr(result, "converged", True) and np.all(np.isfinite(params))
                and _solves_score_equations(y, exog, params, offset, weights)):
            return params
    return None


def _solves_score_equations(y, exog, params, offset=None, weights=None, tolerance=1e-6):
    """True when each logistic score equation, sum of w x (y - p) x column, is near 0 at params."""
    exog = np.asarray(exog, dtype=float)
    w = np.ones(len(y)) if weights is None else np.asarray(weights, dtype=float)
    eta = exog @ params + (0.0 if offset is None else np.asarray(offset, dtype=float))
    residual = w * (np.asarray(y, dtype=float) - expit(eta))
    score = exog.T @ residual
    size = np.abs(exog).T @ w
    return bool(np.all(np.abs(score) <= tolerance * size + 1e-9))


def _offset_intercept(y, offset, weights=None):
    """The intercept a solving sum of w x (y - expit(a + offset)) = 0. Both classes must be present.

    The sum falls steadily from sum(w x y) > 0 to sum(w x y) - sum(w) < 0 as a rises, so
    the root is bracketed by doubling and then found by Newton steps kept inside the
    bracket, with bisection when a step would leave it.
    """
    w = np.ones(len(y)) if weights is None else np.asarray(weights, dtype=float)

    def score(a):
        return float(np.sum(w * (y - expit(a + offset))))

    low, high = -1.0, 1.0
    for _ in range(64):
        if score(low) > 0:
            break
        low *= 2.0
    for _ in range(64):
        if score(high) < 0:
            break
        high *= 2.0
    if not (score(low) > 0 > score(high)):
        return math.nan
    a = 0.0
    for _ in range(200):
        s = score(a)
        if s > 0:
            low = a
        elif s < 0:
            high = a
        else:
            return float(a)
        p = expit(a + offset)
        slope = float(np.sum(w * p * (1.0 - p)))
        step = a + s / slope if slope > 0 else math.nan
        new = step if low < step < high else (low + high) / 2.0
        if abs(new - a) <= 1e-12 * (1.0 + abs(a)):
            return float(new)
        a = new
    return float(a)


def _positive_weights(y, risk, weights):
    """Drop rows whose bootstrap weight is 0, so the fits see only the rows in a resample."""
    if weights is None:
        return y, risk, None
    weights = np.asarray(weights, dtype=float)
    keep = weights > 0
    return y[keep], risk[keep], weights[keep]


def _both_classes(y):
    return bool(len(y)) and 0 < int(np.sum(y)) < len(y)


def _classes_overlap(x, y):
    """True when a one-score logistic fit has a finite maximum: neither class sits wholly to one side."""
    x1, x0 = x[y == 1], x[y == 0]
    return bool(x1.size and x0.size) and x1.min() < x0.max() and x0.min() < x1.max()


def _confusion(y, risk, threshold, weights=None):
    w = np.ones(len(y)) if weights is None else np.asarray(weights, dtype=float)
    flagged = np.asarray(risk) >= threshold
    event = np.asarray(y) == 1
    return (float(w[flagged & event].sum()), float(w[flagged & ~event].sum()),
            float(w[~flagged & event].sum()), float(w[~flagged & ~event].sum()))


def _threshold_metric(name, tp, fp, fn, tn):
    total = tp + fp + fn + tn
    sensitivity, specificity = _ratio(tp, tp + fn), _ratio(tn, tn + fp)
    formulas = {
        "sensitivity": sensitivity, "specificity": specificity,
        "ppv": _ratio(tp, tp + fp), "npv": _ratio(tn, tn + fn), "accuracy": _ratio(tp + tn, total),
        "balanced_accuracy": (sensitivity + specificity) / 2.0, "f1": _ratio(2 * tp, 2 * tp + fp + fn),
        "flagged_fraction": _ratio(tp + fp, total),
    }
    if name not in formulas:
        raise EvaluationError(f"{name} isn't a threshold metric.")
    return formulas[name]


def _ratio(a, b):
    return a / b if b > 0 else math.nan


def _two_by_two_hidden(tp, fp, fn, tn, k):
    """The flagged and unflagged groups, as two rows of a count table, under the MIN_CELL rules."""
    return bool(so.suppress_rows([tp + fp, fn + tn], [tp, fn], k).any())


def _merge_spans(counts, events, k):
    """Merge neighbouring bins, lowest first, until each span holds k rows, events, and non-events.

    A failing remainder joins the span before it. If even the total fails, one span holds
    everything, and suppress_table() then hides it.
    """
    spans, start, n_sum, e_sum = [], 0, 0, 0
    for i in range(len(counts)):
        n_sum += int(counts[i])
        e_sum += int(events[i])
        if n_sum >= k and e_sum >= k and n_sum - e_sum >= k:
            spans.append([start, i])
            start, n_sum, e_sum = i + 1, 0, 0
    if start < len(counts):
        if spans:
            spans[-1][1] = len(counts) - 1
        else:
            spans.append([0, len(counts) - 1])
    return [tuple(span) for span in spans]


def _visible_thresholds(y, risk, thresholds, k):
    """The thresholds that may show in threshold_table() and decision_curve(), as a set of floats.

    Rows flagged at a higher threshold are a subset of those flagged at a lower one. So
    two shown thresholds can be subtracted, which gives the rows and events in the band
    of predicted risk between them. Each band between neighbouring shown thresholds, and
    the bands below the lowest and from the highest up, must pass the rule suppress_rows()
    applies to one row: at least k rows, events, and non-events. Bands that fail merge
    with their neighbours, lowest first, as calibration_table() merges bins, and a
    threshold inside a merged band is hidden. A threshold below every predicted risk
    flags everyone, and one above them all flags no one. Neither cuts out a band, so the
    2x2 rule alone decides them.
    """
    edges = np.unique(np.asarray(thresholds, dtype=float))
    band = np.searchsorted(edges, risk, side="right")   # rows flagged at edges[j] sit in the bands above j
    counts = np.bincount(band, minlength=len(edges) + 1)
    events = np.bincount(band, weights=y, minlength=len(edges) + 1).round().astype(np.int64)
    used = np.flatnonzero(counts)
    if not used.size:   # no rows, so every threshold flags no one
        return {float(t) for t in edges}
    low, high = int(used[0]), int(used[-1])
    spans = _merge_spans(counts[low:high + 1], events[low:high + 1], k)
    inside = {float(edges[low + first - 1]) for first, _ in spans[1:]}
    outside = {float(t) for j, t in enumerate(edges) if j < low or j >= high}
    return inside | outside


def _metric_names(metrics, lead_with_benchmark=True):
    names = list(DEFAULT_METRICS if metrics is None else ([metrics] if isinstance(metrics, str) else metrics))
    unknown = [str(m) for m in names if m not in METRICS]
    if unknown:
        raise EvaluationError(f"Unknown metrics: {', '.join(unknown)}. Known: {', '.join(METRICS)}.")
    if not names:
        raise EvaluationError("Name at least one metric.")
    if lead_with_benchmark and config.get("BENCHMARK_METRIC"):
        try:
            lead = benchmark_metric_name(config.get("BENCHMARK_METRIC"))
        except EvaluationError:
            lead = None
        if lead is not None:
            names = [lead] + [m for m in names if m != lead]
    return list(dict.fromkeys(names))


def _threshold_or_setting(threshold):
    if threshold is None:
        threshold = config.get("DECISION_THRESHOLD")
        if threshold is None:
            return None
    return _check_thresholds([threshold])[0]


def _check_thresholds(values):
    if not values or not all(_is_number(t) and 0 < t < 1 for t in values):
        raise EvaluationError("Thresholds must be numbers strictly between 0 and 1.")
    return [float(t) for t in values]


def _threshold_grid(thresholds):
    if thresholds is None:
        start, stop, step = config.require("DECISION_CURVE_THRESHOLDS")
        grid = np.round(np.arange(start, stop + step / 2.0, step), 10)
        return _check_thresholds([float(t) for t in grid if 0 < t < 1])
    return _check_thresholds([thresholds] if np.isscalar(thresholds) else list(thresholds))


def _min_cell(min_cell):
    k = config.require("MIN_CELL") if min_cell is None else min_cell
    if not (isinstance(k, (int, np.integer)) and not isinstance(k, (bool, np.bool_)) and k >= 1):
        raise EvaluationError("min_cell must be a whole number of at least 1.")
    return int(k)


def _ci_level(ci_level):
    level = config.require("CI_LEVEL") if ci_level is None else ci_level
    if not (_is_number(level) and 0 < level < 1):
        raise EvaluationError("The interval level must be a number between 0 and 1.")
    return float(level)


def _whole(value, name, minimum):
    if not (isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_)) and value >= minimum):
        raise EvaluationError(f"{name} must be a whole number of at least {minimum}.")
    return int(value)


def _number(value):
    return NOT_ESTIMABLE if not _is_number(value) else round(float(value), 4)


def _is_number(value):
    return (isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, (bool, np.bool_))
            and math.isfinite(float(value)))


def _sort_key(value):
    """Numbers in numeric order, then text, with "(missing)" last."""
    if _is_number(value):
        return (0, float(value), "")
    return (2 if value == so.MISSING_LABEL else 1, 0.0, str(value))
