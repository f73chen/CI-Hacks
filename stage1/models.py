"""Model harness: unfitted Pipelines cloned per fold, out-of-fold predictions, and recalibration.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. It shows one way to fit any model family on the
team's folds so that nothing is fitted outside a training fold.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * The label is binary, coded 0 and 1, with 1 the event (pending kickoff docs).
  * Features arrive as numeric columns, with categories already coded from fixed level
    lists, so the linear pipelines keep the exporter's three steps (pending HDN check).
  * The folds come from the team's splits, grouped by patient for diabetes and by
    encounter for heart, and the leakage checks run on them first (pending HDN check).
  * HDN still has scikit-learn 1.4.0 and statsmodels 0.14.1. MinimumNormLinearRegression
    uses scikit-learn 1.4's _validate_data (pending HDN check).
  * A linear export may carry per-feature training medians, means, and scales when each
    describes at least MIN_CELL patients and no few values dominate the mean and scale,
    as EXPORT_DOMINANCE sets (pending organizers). The check counts the cross-validation
    groups it's given, patients for diabetes and encounters for heart, whose dictionary
    has no patient ID. Without groups it counts rows, and one patient's value can fill
    several rows, such as a static column or a summary repeated across prediction points.
    Which unit the organizers' small-count rule counts is pending organizers. For the
    count rules, counting groups is stricter than counting rows.
  * Test-set predictions go where the organizers' instructions say, in their format.
    Until then they're a row-level file that stays in HDN, in ROW_LEVEL_DIR (pending
    kickoff docs).

Open choices (settings with no default, in config.py):
  * DECISION_THRESHOLD: the probability cut-off a linear export carries
  * RECALIBRATION: platt, isotonic (evaluation in HDN only), or none
  * MIN_CELL: the smallest count the fold table and the export check accept (pending organizers)
  * EXPORT_DOMINANCE: how much of a feature's spread its few most extreme training values may
    hold in a linear export (pending organizers)
  * TEST_PREDICTIONS_FILE: where test-set predictions go (pending kickoff docs)
  * RESAMPLING_METHOD: oversample or undersample, read only when USE_RESAMPLING is True

Models. Each factory returns an unfitted Pipeline and reads its settings when called.
The two baselines are comparisons fitted on the same folds as any other model. The model
family stays open in DECISIONS.md.
    logistic_pipeline()             [Research] a regularized logistic regression baseline
    linear_probability_pipeline()   [Call] the linear probability model, named as the minimum
    hgb_pipeline()                  [Option] HistGradientBoostingClassifier, not exportable by the linear route
    BASELINES                       the two baselines, which compare_models() fits by default

Harness.
    cross_validate(model, X, y, folds, groups=None)  out-of-fold predictions, once per row per repeat.
                                                     folds can be a splits.FoldPlan or (train, test) pairs
    compare_models(X, y, folds, groups=None)         the baselines, or other models, on the same folds
    fit_pipeline(model, X, y)                        one fit, the same way as in each fold
    make_fit_predict(model)                          fit_predict(X_train, y_train, X_test) for the leakage checks
    InnerTuned(factory_for, grid)                    hyperparameters chosen inside each training fold

Recalibration [Option], fitted on out-of-fold predictions.
    fit_recalibration(cv_result, y)                    Platt (two numbers) or isotonic (HDN only)
    cross_fitted_recalibration(cv_result, y)           each fold mapped by a fit on the other folds
    fold_platt_into_pipeline(pipeline, recalibration)  Platt folded into a linear model's own numbers

Export and test scoring.
    check_export_disclosure(X_train, groups=None)       every exported statistic covers MIN_CELL groups or
                                                        more, and no few groups dominate one (EXPORT_DOMINANCE)
    linear_export_arguments(pipeline, X_train, schema, groups=None)
                                                        checked arguments for export_linear_model(). It
                                                        stops when USE_RESAMPLING is on
    score_partition(pipeline, X)                        risks for a partition, such as test
    write_test_predictions(ids, risks, ...)             a file inside ROW_LEVEL_DIR, a count, and a checksum

What the harness enforces:
  * It takes factories or unfitted Pipelines, refuses any step that is already fitted, and
    clones a fresh copy for each fold. It can't see preprocessing done to X before X
    reaches it, such as a scaler fitted on every row, so every data-dependent step
    belongs inside the Pipeline.
  * [Handbook], [Research] Class weights (USE_CLASS_WEIGHTS) and resampling
    (USE_RESAMPLING) are off by default. When switched on, they act inside each training
    fold only, the same way for every model: balanced sample weights, which match
    class_weight="balanced", and RESAMPLING_METHOD for the rows.
  * Hyperparameters come fixed from LOGISTIC_PARAMS and HGB_PARAMS, or InnerTuned picks
    them inside each training fold with inner folds grouped like the outer ones.
    GridSearchCV would need metadata routing to pass groups in scikit-learn 1.4.
  * Every random step follows SEED. logistic_pipeline() and hgb_pipeline() take
    random_state from config.derive_seed(), so a solver that uses it, such as saga for an
    L1 penalty, refits the same way.
  * Out-of-fold predictions are row-level, and fitted models hold training statistics.
    Nothing here prints them. CVResult and Recalibration print only names and counts.

The linear pipelines keep stage1/export_linear_model.py's three steps:
SimpleImputer(strategy="median"), StandardScaler(), then the model. Platt recalibration
folds into those numbers exactly: intercept a + b x intercept and coefficients b x
coefficients, so a recalibrated linear probability model exports as a logistic model.
For trees, a tree export would multiply each leaf value by b and set the baseline to
a + b x baseline. That export is deferred.

[Tested] Exactly collinear features, such as level columns that sum to 1 or summaries
that repeat each other, leave the linear probability model's least squares with many
answers. scikit-learn 1.4's LinearRegression then picks one by rounding, with
coefficients near 1e13 and risks that moved with the BLAS thread count on fake data.
LINEAR_PROBABILITY_CUTOFF "scikit-learn 1.6", the default, fits
MinimumNormLinearRegression instead, the minimum-norm answer that LinearRegression gives
from scikit-learn 1.6 on. "scikit-learn 1.4" keeps the old fit. Dropping features and a
penalized model are other options.
"""
from __future__ import annotations

import copy
import hashlib
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import linalg
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import ParameterGrid
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from stage1 import config, evaluate
from stage1 import safe_output as so

STEP_NAMES = ("impute", "scale", "model")
RESAMPLING_METHODS = ("oversample", "undersample")
LOG_ODDS = "log-odds"                   # predict_score() of a classifier
RAW_PROBABILITY = "unclipped output"    # predict_score() of the linear probability model
_TIE_TOLERANCE = 1e-9                   # relative. The export check counts numbers this close as tied
# config.RESAMPLING_METHOD is read only when config.USE_RESAMPLING is True. "oversample"
# repeats minority-class training rows at random, and "undersample" drops majority-class
# training rows at random, inside each training fold.


class ModelError(config.Stage1Error, ValueError):
    """The harness refused its inputs. Messages hold names and counts, never data values."""


class ExportDisclosureError(config.Stage1Error, ValueError):
    """An exported statistic would describe fewer than MIN_CELL groups or rows, or give back a few values."""


# ---- model factories -------------------------------------------------------------------

def logistic_pipeline(**overrides):
    """[Research] A regularized logistic regression, as the exporter's three steps.

    LOGISTIC_PARAMS is read now, with any overrides on top, as InnerTuned grids pass them.
    Class weights come from USE_CLASS_WEIGHTS at fit time, never from class_weight.
    random_state comes from config.derive_seed("logistic_random_state"). The default
    lbfgs solver ignores it, and saga, sag, and liblinear use it.
    """
    params = _model_params("LOGISTIC_PARAMS", LogisticRegression, overrides, derived=("random_state",))
    model = LogisticRegression(random_state=config.derive_seed("logistic_random_state"), **params)
    return Pipeline([(STEP_NAMES[0], SimpleImputer(strategy="median")), (STEP_NAMES[1], StandardScaler()),
                     (STEP_NAMES[2], model)])


class MinimumNormLinearRegression(LinearRegression):
    """[Tested] LinearRegression whose least squares treats rounding-level singular values as zero.

    scikit-learn 1.4's LinearRegression calls scipy.linalg.lstsq with scipy's default
    cut-off, machine epsilon x the largest singular value. With exactly collinear
    features, some singular values that should be zero come out of the SVD a little above
    that cut-off. Their inverses put about 1e13 into the coefficients, and risks then
    move with the BLAS thread count or the column order. This class uses max(rows,
    features) x machine epsilon x the largest singular value instead, as LinearRegression
    does from scikit-learn 1.6, so collinear features get the minimum-norm solution.

    That is the one convention it fixes. A row that breaks a dependency the training rows
    share, such as two columns that are equal in every training row, is scored by the
    minimum-norm coefficients. Dropping one of the columns could score it differently.

    Dense input, one outcome, and sample weights, as the harness uses it. positive=True
    isn't supported. It calls scikit-learn 1.4's _validate_data, which scikit-learn 1.6
    removed. From 1.6 on, plain LinearRegression uses this cut-off itself.
    """

    def fit(self, X, y, sample_weight=None):
        if self.positive:
            raise ModelError("MinimumNormLinearRegression doesn't support positive=True.")
        X, y = self._validate_data(X, y, dtype=np.float64, y_numeric=True)
        weights = np.ones(len(y)) if sample_weight is None else np.asarray(sample_weight, dtype=float)
        bad = weights.shape != (len(y),) or not np.isfinite(weights).all() or (weights < 0).any()
        if bad or not weights.sum() > 0:
            raise ModelError("sample_weight needs one finite weight of 0 or more per row, with a total above 0.")
        if self.fit_intercept:
            x_mean, y_mean = np.average(X, axis=0, weights=weights), float(np.average(y, weights=weights))
        else:
            x_mean, y_mean = np.zeros(X.shape[1]), 0.0
        root = np.sqrt(weights)
        A, b = (X - x_mean) * root[:, None], (y - y_mean) * root
        cutoff = max(A.shape) * np.finfo(np.float64).eps
        self.coef_, _, self.rank_, self.singular_ = linalg.lstsq(A, b, cond=cutoff)
        self.intercept_ = y_mean - float(x_mean @ self.coef_) if self.fit_intercept else 0.0
        return self


def linear_probability_pipeline():
    """[Call] The linear probability model, least squares on the 0/1 label, as three steps.

    Prof Sen named it as the minimum on the call. Its output can fall below 0 or above
    1, so predict_risk() clips it to [0, 1], as the exporter's loader does.
    LINEAR_PROBABILITY_CUTOFF [Tested] is read now. "scikit-learn 1.6" fits
    MinimumNormLinearRegression, and "scikit-learn 1.4" plain LinearRegression.
    """
    cutoff = config.require("LINEAR_PROBABILITY_CUTOFF")
    model = MinimumNormLinearRegression() if cutoff == "scikit-learn 1.6" else LinearRegression()
    return Pipeline([(STEP_NAMES[0], SimpleImputer(strategy="median")), (STEP_NAMES[1], StandardScaler()),
                     (STEP_NAMES[2], model)])


def hgb_pipeline(**overrides):
    """[Option] HistGradientBoostingClassifier with HGB_PARAMS, as a one-step Pipeline.

    It handles missing values itself, so it has no imputer or scaler. random_state comes
    from config.derive_seed("hgb_random_state"). The linear export route can't carry it.
    If trees are ever exported, a min_samples_leaf of at least MIN_CELL keeps each leaf
    describing a group.
    """
    params = _model_params("HGB_PARAMS", HistGradientBoostingClassifier, overrides, derived=("random_state",))
    model = HistGradientBoostingClassifier(random_state=config.derive_seed("hgb_random_state"), **params)
    return Pipeline([(STEP_NAMES[2], model)])


BASELINES = {"logistic": logistic_pipeline, "linear_probability": linear_probability_pipeline}
OPTIONAL_MODELS = {"hgb": hgb_pipeline}


# ---- the harness -----------------------------------------------------------------------

def check_unfitted_pipeline(pipeline):
    """Raise ModelError unless pipeline is a scikit-learn Pipeline with no fitted step.

    check_is_fitted(pipeline) looks only at the last step in scikit-learn 1.4, so each
    step is checked on its own, nested Pipelines included. A step counts as fitted when
    it has an attribute ending in an underscore, scikit-learn's mark of a fitted value.
    check_is_fitted() on the step itself isn't used, since it calls an unfitted
    FunctionTransformer fitted.
    """
    if not isinstance(pipeline, Pipeline):
        raise ModelError(f"The harness takes unfitted scikit-learn Pipelines, and got a {type(pipeline).__name__}. "
                         "Wrap a lone estimator as Pipeline([('model', estimator)]).")
    fitted = _fitted_steps(pipeline)
    if fitted:
        raise ModelError(f"These Pipeline steps are already fitted: {', '.join(fitted)}. The harness fits every "
                         "step inside each training fold, so pass an unfitted Pipeline or a factory that builds one.")


@dataclass(frozen=True, repr=False)
class Fold:
    """One training and test split, as row positions. repeat and fold count from 0."""

    repeat: int
    fold: int
    train: np.ndarray
    test: np.ndarray

    def __repr__(self):
        return (f"Fold(repeat {self.repeat + 1}, fold {self.fold + 1}: {len(self.train)} training rows, "
                f"{len(self.test)} test rows)")


def prepare_folds(folds, n_rows):
    """Turn fold numbers or (train, test) pairs into a list of Fold, checked.

    folds can be a fold plan with .repeats and .splits(), such as splits.FoldPlan, fold
    numbers per row (one repeat), a 2-D array of them (repeats x rows), an iterable of
    (train, test) index pairs such as splitter.split(X, y, groups), or a list of Fold.
    Loose pairs are grouped into repeats in order: a new repeat starts when a test row
    has already been scored in the current one.
    """
    if hasattr(folds, "split") and hasattr(folds, "get_n_splits"):
        raise ModelError("Pass splitter.split(X, y, groups) rather than the splitter itself, so the grouping it "
                         "uses stays explicit.")
    if hasattr(folds, "repeats") and callable(getattr(folds, "splits", None)):
        plan_rows = getattr(folds, "n_rows", n_rows)
        if plan_rows != n_rows:
            raise ModelError(f"The fold plan covers {plan_rows} rows, and X has {n_rows}.")
        spec = []
        for r, repeat in enumerate(folds.repeats):
            for f, pair in enumerate(repeat):
                spec.append(_fold(pair, n_rows, len(spec), r, f))
        if not spec:
            raise ModelError("The fold plan has no folds.")
        return spec
    if isinstance(folds, (pd.Series, pd.DataFrame)):
        folds = folds.to_numpy()
    if isinstance(folds, np.ndarray):
        return _folds_from_numbers(folds, n_rows)
    items = list(folds)
    if not items:
        raise ModelError("No folds were given.")
    if all(isinstance(item, Fold) for item in items):
        return items
    if all(np.isscalar(item) for item in items):
        return _folds_from_numbers(np.asarray(items), n_rows)
    return _folds_from_pairs(items, n_rows)


@dataclass(repr=False)
class CVResult:
    """Out-of-fold predictions from cross_validate(). Rows follow X's row order.

    risk and score have shape (repeats, rows), NaN where a row wasn't tested. score is
    the model's own scale, which score_scale names: log-odds for classifiers, the
    unclipped output for the linear probability model. fold is -1 where a row wasn't
    tested. Printing shows counts only. records hold each fold's counts unsuppressed,
    for code, so print fold_table() instead.
    """

    name: str
    risk: np.ndarray
    score: np.ndarray
    fold: np.ndarray
    records: list
    chosen_params: list
    models: Any
    settings: dict
    score_scale: str = LOG_ODDS

    def __repr__(self):
        return (f"CVResult({self.name}: {self.n_repeats} repeats, {len(self.records)} fits, {self.n_rows} rows. "
                "Predictions are row-level, so they aren't shown.)")

    @property
    def n_rows(self):
        return int(self.risk.shape[1])

    @property
    def n_repeats(self):
        return int(self.risk.shape[0])

    def oof_risk(self, repeat=0):
        return self.risk[repeat]

    def oof_score(self, repeat=0):
        return self.score[repeat]

    def fold_table(self, min_cell=None):
        """Test rows, events, and non-events per fold, suppressed per repeat. Never membership."""
        k = _min_cell(min_cell)
        tables = []
        for repeat in range(self.n_repeats):
            rows = [r for r in self.records if r["repeat"] == repeat]
            frame = pd.DataFrame({
                "repeat": [repeat + 1] * len(rows), "fold": [r["fold"] + 1 for r in rows],
                "n": [r["test_rows"] for r in rows], "events": [r["test_events"] for r in rows],
                "shares_groups_with_training": [r["shares_groups"] for r in rows]})
            tables.append(so.suppress_table(frame, ["repeat", "fold"], n="n", events="events", min_cell=k))
        return so.mark_aggregate(pd.concat(tables, ignore_index=True))

    def tuning_table(self):
        """The hyperparameters InnerTuned chose in each fold. They hold no data."""
        rows = [{"repeat": r["repeat"] + 1, "fold": r["fold"] + 1, **(params or {})}
                for r, params in zip(self.records, self.chosen_params)]
        return so.mark_aggregate(pd.DataFrame(rows))

    def clipped_counts(self, repeat=0, min_cell=None):
        """How many raw linear probability scores fell below 0, inside [0, 1], or above 1, suppressed together."""
        if self.score_scale != RAW_PROBABILITY:
            raise ModelError("Only a linear probability model's raw output can leave [0, 1]. This model's scores "
                             "are log-odds, and its risks never need clipping.")
        tested = self.fold[repeat] >= 0
        score = self.score[repeat][tested]
        return so.safe_counts({"below 0": int((score < 0).sum()),
                               "inside [0, 1]": int(((score >= 0) & (score <= 1)).sum()),
                               "above 1": int((score > 1).sum())}, min_cell=_min_cell(min_cell))


class InnerTuned:
    """A model whose hyperparameters are chosen inside each training fold [Research].

    factory_for(params) returns an unfitted Pipeline for one grid point, such as
    lambda p: logistic_pipeline(C=p["C"]). grid is a dict of lists or a list of dicts.
    For each training set, an inner cross-validation on those rows only, grouped by the
    same groups, scores every grid point. The best one is refitted on all the training
    rows. metric(y, risk) scores the inner predictions, higher being better. It
    defaults to AUROC, one of the measures the evidence rates essential, and the
    organizers' benchmark metric may suit better once it's known.
    """

    def __init__(self, factory_for, grid, inner_folds=3, metric=None, name="tuned"):
        if not callable(factory_for):
            raise ModelError("factory_for must be a function that takes a params dict and returns a Pipeline.")
        points = list(ParameterGrid(grid)) if isinstance(grid, dict) else [dict(p) for p in grid]
        if not points:
            raise ModelError("The tuning grid is empty.")
        if not (isinstance(inner_folds, int) and inner_folds >= 2):
            raise ModelError("inner_folds must be a whole number of at least 2.")
        self.factory_for, self.grid, self.inner_folds, self.name = factory_for, points, inner_folds, name
        self.metric = metric if metric is not None else roc_auc_score

    def __repr__(self):
        return f"InnerTuned({self.name}: {len(self.grid)} grid points, {self.inner_folds} inner folds)"

    def template(self):
        return self.factory_for(self.grid[0])

    def fit_tuned(self, X, y, codes, purpose):
        """Choose a grid point by inner cross-validation on (X, y), then refit on all of it."""
        inner = _inner_folds(y, codes, self.inner_folds, config.rng(f"{purpose}:inner_folds"))
        scores = []
        for i, params in enumerate(self.grid):
            template = self.factory_for(params)
            check_unfitted_pipeline(template)
            oof = np.full(len(y), np.nan)
            for j, (train, test) in enumerate(inner):
                if y[train].min() == y[train].max():
                    raise ModelError("An inner training fold holds one outcome class. Use fewer inner folds.")
                fitted = _fit_plain(template, _rows(X, train), y[train], f"{purpose}:grid{i}:inner{j}")
                oof[test] = predict_risk(fitted, _rows(X, test))
            scores.append(float(self.metric(y, oof)))
        finite = np.isfinite(scores)
        if not finite.any():
            raise ModelError("No grid point gave a usable inner score.")
        best = int(np.flatnonzero(finite)[np.argmax(np.asarray(scores)[finite])])
        template = self.factory_for(self.grid[best])
        check_unfitted_pipeline(template)
        return _fit_plain(template, X, y, purpose), dict(self.grid[best])


@so.safe_errors("cross-validation")
def cross_validate(model, X, y, folds, groups=None, name=None, keep_models=False):
    """Fit one model per fold and collect out-of-fold predictions.

    model: a factory returning an unfitted Pipeline, an unfitted Pipeline, or InnerTuned.
    folds: see prepare_folds(). groups: patients (diabetes) or encounters (heart). They
    feed InnerTuned's inner folds, and each fold records whether a group sits on both
    sides. leakage_checks owns the stop for that. keep_models keeps each fold's fitted
    Pipeline in memory, for checks. Fitted models hold training statistics, so they
    stay in HDN.
    """
    X = _check_features(X)
    yv = evaluate.binary_labels(y, len(X), error=ModelError)
    codes = evaluate.group_codes(groups, len(X), error=ModelError)
    spec = prepare_folds(folds, len(X))
    label = name or _model_name(model)
    template = None if isinstance(model, InnerTuned) else _template(model)
    if isinstance(model, InnerTuned):
        check_unfitted_pipeline(model.template())
    repeats = max(f.repeat for f in spec) + 1
    risk = np.full((repeats, len(X)), np.nan)
    score = np.full((repeats, len(X)), np.nan)
    fold_ids = np.full((repeats, len(X)), -1, dtype=np.int64)
    records, chosen, fitted_models = [], [], ([] if keep_models else None)
    for f in spec:
        y_train = yv[f.train]
        if y_train.min() == y_train.max():
            raise ModelError(f"Repeat {f.repeat + 1}, fold {f.fold + 1}: the training rows hold one outcome class.")
        purpose = f"{label}:repeat{f.repeat}:fold{f.fold}"
        train_codes = None if codes is None else codes[f.train]
        if isinstance(model, InnerTuned):
            fitted, params = model.fit_tuned(_rows(X, f.train), y_train, train_codes, purpose)
        else:
            fitted, params = _fit_plain(template, _rows(X, f.train), y_train, purpose), None
        X_test = _rows(X, f.test)
        risk[f.repeat, f.test] = predict_risk(fitted, X_test)
        score[f.repeat, f.test] = predict_score(fitted, X_test)
        fold_ids[f.repeat, f.test] = f.fold
        shares = bool(codes is not None and np.intersect1d(train_codes, codes[f.test]).size)
        records.append({"repeat": f.repeat, "fold": f.fold, "train_rows": len(f.train), "test_rows": len(f.test),
                        "train_events": int(y_train.sum()), "test_events": int(yv[f.test].sum()),
                        "shares_groups": "yes" if shares else ("no" if codes is not None else "unknown")})
        chosen.append(params)
        if keep_models:
            fitted_models.append(fitted)
        scale = LOG_ODDS if hasattr(fitted, "decision_function") else RAW_PROBABILITY
    return CVResult(label, risk, score, fold_ids, records, chosen, fitted_models, run_settings(), scale)


@so.safe_errors("model comparison")
def compare_models(X, y, folds, groups=None, models=None, keep_models=False):
    """cross_validate() for several models on the same folds. models defaults to BASELINES.

    Returns {name: CVResult}. The folds are prepared once, so every model sees the same
    splits, which is what makes the comparison fair.
    """
    chosen = BASELINES if models is None else models
    if not isinstance(chosen, dict) or not chosen:
        raise ModelError("models must be a dict of {name: factory}.")
    spec = prepare_folds(folds, len(X))
    return {name: cross_validate(model, X, y, spec, groups=groups, name=name, keep_models=keep_models)
            for name, model in chosen.items()}


@so.safe_errors("fit")
def fit_pipeline(model, X, y, groups=None, purpose="final"):
    """Fit one model on all the rows given, the same way the harness fits each fold.

    Use it for the final model on the training partition, so class weights, resampling,
    and tuning apply exactly as they did in cross-validation. Returns the fitted Pipeline.
    """
    X = _check_features(X)
    yv = evaluate.binary_labels(y, len(X), error=ModelError)
    if yv.min() == yv.max():
        raise ModelError("The training rows hold one outcome class.")
    codes = evaluate.group_codes(groups, len(X), error=ModelError)
    if isinstance(model, InnerTuned):
        return model.fit_tuned(X, yv, codes, purpose)[0]
    return _fit_plain(_template(model), X, yv, purpose)


def make_fit_predict(model, groups=None, purpose="fit_predict"):
    """fit_predict(X_train, y_train, X_test) -> risks, for leakage_checks.

    It fits exactly as cross_validate() does, so the checks run the same pipeline,
    tuning included. groups, as a Series indexed like X, lets InnerTuned group its inner
    folds when X_train is a DataFrame slice. Without it, inner folds group by row.
    The model is checked for fitted steps now, so a pre-fitted one fails early.
    """
    if isinstance(model, InnerTuned):
        check_unfitted_pipeline(model.template())
    else:
        _template(model)
    if groups is not None and not isinstance(groups, pd.Series):
        raise ModelError("groups must be a pandas Series indexed like X, so rows can be matched by index.")

    @so.safe_errors("fit_predict")
    def fit_predict(X_train, y_train, X_test):
        X_tr, X_te = _check_features(X_train), _check_features(X_test)
        both_frames = isinstance(X_tr, pd.DataFrame) and isinstance(X_te, pd.DataFrame)
        if both_frames and list(X_tr.columns) != list(X_te.columns):
            raise ModelError("X_test's columns differ from X_train's, in names or order.")
        y_tr = evaluate.binary_labels(y_train, len(X_tr), error=ModelError)
        if y_tr.min() == y_tr.max():
            raise ModelError("The training rows hold one outcome class.")
        codes = _codes_by_index(groups, X_tr)
        if isinstance(model, InnerTuned):
            fitted = model.fit_tuned(X_tr, y_tr, codes, purpose)[0]
        else:
            fitted = _fit_plain(_template(model), X_tr, y_tr, purpose)
        return predict_risk(fitted, X_te)

    return fit_predict


def predict_risk(pipeline, X):
    """Probability of the event: predict_proba for classifiers, output clipped to [0, 1] otherwise."""
    if hasattr(pipeline, "predict_proba"):
        classes = list(pipeline.classes_)
        if 1 not in classes:
            raise ModelError("The fitted model has no class 1, so it can't give the event's probability.")
        return np.asarray(pipeline.predict_proba(X)[:, classes.index(1)], dtype=float)
    return np.clip(np.asarray(pipeline.predict(X), dtype=float), 0.0, 1.0)


def predict_score(pipeline, X):
    """The model's own scale: decision_function (log-odds) for classifiers, raw predict otherwise."""
    if hasattr(pipeline, "decision_function"):
        return np.asarray(pipeline.decision_function(X), dtype=float).ravel()
    return np.asarray(pipeline.predict(X), dtype=float).ravel()


def balanced_weights(y):
    """Sample weights n / (2 x class count), the same as class_weight="balanced"."""
    y = np.asarray(y, dtype=np.int64)
    counts = np.bincount(y, minlength=2).astype(float)
    return (len(y) / (2.0 * counts))[y]


def resample_rows(X, y, method, rng):
    """Training rows resampled to balance the classes: "oversample" or "undersample". Seeded by rng."""
    if method not in RESAMPLING_METHODS:
        raise config.SettingError(f"RESAMPLING_METHOD must be one of: {', '.join(RESAMPLING_METHODS)}.")
    y = np.asarray(y, dtype=np.int64)
    rows = np.arange(len(y))
    positive, negative = rows[y == 1], rows[y == 0]
    minority, majority = (positive, negative) if len(positive) <= len(negative) else (negative, positive)
    if method == "oversample":
        extra = rng.choice(minority, size=len(majority) - len(minority), replace=True)
        chosen = np.concatenate([rows, extra])
    else:
        chosen = np.sort(np.concatenate([minority, rng.choice(majority, size=len(minority), replace=False)]))
    return _rows(X, chosen), y[chosen]


def run_settings():
    """The settings the harness used, for an aggregate run summary. They hold no data."""
    return config.current_values(("SEED", "LOGISTIC_PARAMS", "LINEAR_PROBABILITY_CUTOFF", "HGB_PARAMS",
                                  "USE_CLASS_WEIGHTS", "USE_RESAMPLING", "RESAMPLING_METHOD", "DECISION_THRESHOLD",
                                  "RECALIBRATION"))


# ---- recalibration ---------------------------------------------------------------------

@dataclass(repr=False)
class Recalibration:
    """A fitted recalibration. Platt: risk = sigmoid(intercept + slope x score).

    Isotonic stores sorted training scores and pooled labels, so it never leaves HDN.
    Printing shows the method and, for Platt, its two numbers.
    """

    method: str
    intercept: float = float("nan")
    slope: float = float("nan")
    isotonic: Any = None
    exportable: bool = False

    def __repr__(self):
        if self.method == "platt":
            return f"Recalibration(platt: intercept {self.intercept:.4f}, slope {self.slope:.4f}, exportable)"
        where = "HDN only" if self.method == "isotonic" else "no change"
        return f"Recalibration({self.method}: {where})"

    def transform(self, score=None, risk=None):
        """Recalibrated risks. Platt takes scores (predict_score), isotonic takes risks (predict_risk)."""
        if self.method == "platt":
            if score is None:
                raise ModelError("Platt recalibration maps scores. Pass score=predict_score(pipeline, X).")
            return _sigmoid(self.intercept + self.slope * np.asarray(score, dtype=float))
        if risk is None:
            raise ModelError(f"{self.method} recalibration maps risks. Pass risk=predict_risk(pipeline, X).")
        if self.method == "isotonic":
            return np.asarray(self.isotonic.predict(np.asarray(risk, dtype=float)), dtype=float)
        return np.asarray(risk, dtype=float)


@so.safe_errors("recalibration")
def fit_recalibration(cv_result, y, method=None):
    """Fit RECALIBRATION on out-of-fold predictions, pooled over repeats.

    The result is optimistic if it's judged on the same out-of-fold predictions it was
    fitted on. cross_fitted_recalibration() or the organizers' validation set judges it
    on rows the mapping didn't see.
    """
    chosen = _recalibration_method(method)
    yv = evaluate.binary_labels(y, cv_result.n_rows, error=ModelError)
    tested = cv_result.fold >= 0
    labels = np.broadcast_to(yv, cv_result.fold.shape)[tested]
    return _fit_recalibration(chosen, cv_result.score[tested], cv_result.risk[tested], labels)


@so.safe_errors("cross-fitted recalibration")
def cross_fitted_recalibration(cv_result, y, method=None, repeat=0):
    """Recalibrated out-of-fold risks, each fold mapped by a fit on the other folds only.

    This judges recalibration on rows its mapping didn't see. The other folds' scores
    came from models that trained on this fold's rows, a second-order overlap that the
    organizers' untouched validation set avoids.
    """
    chosen = _recalibration_method(method)
    yv = evaluate.binary_labels(y, cv_result.n_rows, error=ModelError)
    folds, score, risk = cv_result.fold[repeat], cv_result.score[repeat], cv_result.risk[repeat]
    out = np.full(len(yv), np.nan)
    for f in np.unique(folds[folds >= 0]):
        others, this = (folds >= 0) & (folds != f), folds == f
        mapping = _fit_recalibration(chosen, score[others], risk[others], yv[others])
        out[this] = mapping.transform(score=score[this], risk=risk[this])
    return out


@so.safe_errors("folding Platt into the pipeline")
def fold_platt_into_pipeline(pipeline, recalibration):
    """A copy of a fitted three-step linear pipeline with Platt recalibration in its numbers.

    Logistic regression: intercept a + b x intercept, coefficients b x coefficients. The
    linear probability model becomes a logistic model with those numbers on its own
    score, so export_linear_model() exports it as logistic_regression. The copy's
    predict_proba equals recalibration.transform(score=predict_score(pipeline, X)).
    """
    if not isinstance(recalibration, Recalibration) or recalibration.method != "platt":
        raise ModelError("Only Platt recalibration folds into an export. Isotonic stores training scores, "
                         "so it stays in HDN for evaluation.")
    if not (isinstance(pipeline, Pipeline) and len(pipeline.steps) == 3):
        raise ModelError("Folding needs the exporter's three-step Pipeline: imputer, scaler, and a linear model.")
    model = pipeline.steps[-1][1]
    if not isinstance(model, (LogisticRegression, LinearRegression)) or not hasattr(model, "coef_"):
        raise ModelError("The last step must be a fitted LogisticRegression or LinearRegression.")
    a, b = recalibration.intercept, recalibration.slope
    folded = copy.deepcopy(pipeline)
    coefs = np.asarray(model.coef_, dtype=float).reshape(1, -1)
    intercept = float(np.ravel(model.intercept_)[0])
    if isinstance(model, LogisticRegression):
        if len(model.classes_) != 2:
            raise ModelError("Only binary logistic models can be folded.")
        new = folded.steps[-1][1]
    else:
        new = LogisticRegression()   # never fitted, so its hyperparameters don't matter
        new.classes_ = np.array([0, 1])
        new.n_features_in_ = coefs.shape[1]
        if hasattr(model, "feature_names_in_"):
            new.feature_names_in_ = model.feature_names_in_
        new.n_iter_ = np.array([0], dtype=np.int32)
    new.coef_ = b * coefs
    new.intercept_ = np.array([a + b * intercept])
    folded.steps[-1] = (folded.steps[-1][0], new)
    return folded


# ---- export ----------------------------------------------------------------------------

@so.safe_errors("export disclosure check")
def check_export_disclosure(X_train, min_cell=None, dominance=None, groups=None):
    """Raise ExportDisclosureError if an exported median, mean, or scale would describe too few.

    groups: the cross-validation groups, one per row of X_train in row order, as
    fit_pipeline() takes them. The notebook passes cv_groups: patients for diabetes, and
    (partition, encounter) for heart. With groups, every count below counts distinct
    groups. Without them, it counts rows. One patient's value can fill several rows,
    such as a static column or a summary repeated across prediction points, so rows can
    overcount patients.

    For each feature, the training median shows only when at least MIN_CELL observed
    values lie on each side, the rule safe_output uses for quantiles. Values that differ
    from the median, such as the 1s of a rare indicator, must number 0 or at least
    MIN_CELL, since the mean and scale would otherwise describe them. With three distinct
    values or fewer, the row count, mean, and scale give each value's count, so each
    value needs MIN_CELL. Merging rare levels into "other" before fitting is one option.

    A few values far from the rest can also dominate the mean and scale. With one such
    value, mean + scale x sqrt(n - 1) gives it back almost exactly. EXPORT_DOMINANCE, or
    dominance, is {"values": n, "share": s}. On each feature as the scaler sees it, with
    missing values filled by the median, each group's contribution is the sum of its
    rows' squared distances from the mean. The n largest contributions may hold at most
    s of the total. So may one value held by fewer than MIN_CELL groups, however many
    rows hold it. _dominated() gives the rule for ties. n counts groups, or rows without
    groups. Messages name features, not counts.
    """
    k = _min_cell(min_cell)
    rule = _dominance_rule(dominance)
    X = _check_features(X_train)
    if not isinstance(X, pd.DataFrame):
        raise ModelError("Pass the training features as a DataFrame, so problems can be named.")
    codes = evaluate.group_codes(groups, len(X), error=ModelError)
    codes = np.arange(len(X)) if codes is None else codes   # without groups, each row is its own group
    if rule["values"] >= np.unique(codes).size:
        raise ModelError("EXPORT_DOMINANCE values must be smaller than the number of training groups, or of "
                         "training rows without groups.")
    too_few, rare, dominated = [], [], []
    for column in X.columns:
        values = X[column].to_numpy(dtype=float)
        seen = ~np.isnan(values)
        if _count(codes, seen) * 0.5 < k:
            too_few.append(str(column))
            continue
        median = np.median(values[seen])
        filled = np.where(seen, values, median)   # what SimpleImputer(strategy="median") hands on
        differ = _count(codes, seen & (values != median))
        levels = np.unique(filled)
        few_levels = levels.size <= 3 and min(_count(codes, filled == level) for level in levels) < k
        if 0 < differ < k or few_levels:
            rare.append(str(column))
        elif _dominated(filled, rule["values"], rule["share"], k, codes):
            dominated.append(str(column))
    problems = []
    if too_few:
        problems.append(f"Features with too few observed training values for MIN_CELL on each side of the "
                        f"median: {', '.join(too_few)}.")
    if rare:
        problems.append(f"Features where fewer than MIN_CELL values differ from the median, or where one value "
                        f"of a feature with three values or fewer is that rare, such as a rare level: "
                        f"{', '.join(rare)}.")
    if dominated:
        problems.append(f"Features whose most extreme values hold more of the spread than EXPORT_DOMINANCE "
                        f"allows, so the mean and scale would give those values back: {', '.join(dominated)}.")
    if problems:
        raise ExportDisclosureError(" ".join(problems) + " Their exported statistics would describe a very "
                                    "small group. Options include dropping them, merging rare levels, bounding "
                                    "or transforming values before the Pipeline, or asking the organizers.")


def export_units(schema, feature_names):
    """{feature: unit} from the feature schema, in feature order, for export_linear_model()."""
    names = [str(n) for n in feature_names]
    entries = {}
    for entry in schema:
        if not isinstance(entry, dict) or "name" not in entry:
            raise ModelError("Each schema entry must be a dict with a name, as in config.FEATURE_SCHEMA_FIELDS.")
        entries[str(entry["name"])] = entry
    missing = [n for n in names if n not in entries]
    no_unit = [n for n in names if n in entries and not (isinstance(entries[n].get("unit"), str)
                                                         and entries[n]["unit"])]
    moved = [n for i, n in enumerate(names) if n in entries and entries[n].get("position") not in (None, i)]
    problems = []
    if missing:
        problems.append(f"features missing from the schema: {', '.join(missing)}")
    if no_unit:
        problems.append(f"features with no unit in the schema: {', '.join(no_unit)}")
    if moved:
        problems.append(f"features whose schema position differs from their column position: {', '.join(moved)}")
    if problems:
        sentences = ". ".join(p[0].upper() + p[1:] for p in problems)
        raise ModelError(f"The schema doesn't match the features. {sentences}.")
    return {n: entries[n]["unit"] for n in names}


@so.safe_errors("linear export arguments")
def linear_export_arguments(pipeline, X_train, schema, threshold=None, min_cell=None, dominance=None, groups=None):
    """Checked keyword arguments for export_linear_model.export_linear_model().

    Runs check_export_disclosure() on the training features, takes units from the
    schema, and takes the threshold from DECISION_THRESHOLD unless one is passed. groups
    are the training rows' cross-validation groups, such as the notebook's cv_groups.
    With them the check counts groups, and without them it counts rows. The exporter then
    checks the three steps and the column order itself. With USE_RESAMPLING on, the
    imputer and scaler saw resampled rows that the check can't count, so it stops.
    """
    if config.require("USE_RESAMPLING"):
        raise ModelError("USE_RESAMPLING changed the rows the imputer and scaler were fitted on, so the "
                         "disclosure check can't count what the export describes. Options include fitting the "
                         "exported model with USE_RESAMPLING off, or checking the resampled rows.")
    check_export_disclosure(X_train, min_cell, dominance, groups)
    names = [str(c) for c in X_train.columns]
    chosen = config.require("DECISION_THRESHOLD") if threshold is None else threshold
    return {"pipeline": pipeline, "feature_names": names, "units": export_units(schema, names), "threshold": chosen}


# ---- test-set scoring (pending kickoff docs) -------------------------------------------

@so.safe_errors("scoring a partition")
def score_partition(pipeline, X, recalibration=None):
    """Risks for every row of X from a fitted pipeline, recalibrated if a mapping is given."""
    X = _check_features(X)
    if recalibration is None or recalibration.method == "none":
        return predict_risk(pipeline, X)
    if recalibration.method == "platt":
        return recalibration.transform(score=predict_score(pipeline, X))
    return recalibration.transform(risk=predict_risk(pipeline, X))


def predictions_text(ids, risks, id_column, risk_column, decimals=6):
    """CSV text with one row per prediction. A placeholder format until the organizers give theirs."""
    ids = pd.Series(ids.to_numpy() if isinstance(ids, (pd.Series, pd.Index)) else np.asarray(ids))
    values = evaluate.risk_values(risks, len(ids), error=ModelError, name="risks")
    if ids.isna().any():
        raise ModelError("Some IDs are missing.")
    if ids.duplicated().any():
        raise ModelError("Some IDs repeat. Test predictions need one row per ID.")
    if not (isinstance(decimals, int) and 1 <= decimals <= 17):
        raise ModelError("decimals must be a whole number from 1 to 17.")
    frame = pd.DataFrame({id_column: ids.astype(str), risk_column: values})
    return frame.to_csv(index=False, float_format=f"%.{decimals}f", lineterminator="\n")


def predictions_digest(text):
    """{"rows", "checksum"} for prediction text, to print in place of the predictions."""
    rows = max(text.count("\n") - 1, 0)
    return {"rows": rows, "checksum": "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]}


@so.safe_errors("writing test predictions")
def write_test_predictions(ids, risks, id_column, risk_column, path=None, decimals=6):
    """Write test predictions inside ROW_LEVEL_DIR, and return only a row count and a checksum.

    A placeholder until the organizers' instructions arrive (pending kickoff docs). path
    defaults to TEST_PREDICTIONS_FILE. The file is row-level, so it goes in ROW_LEVEL_DIR,
    apart from OUTPUT_DIR's files, and stays in HDN unless the organizers say otherwise.
    If they name a folder for it, ROW_LEVEL_DIR can point there, outside OUTPUT_DIR.
    """
    target = config.require("TEST_PREDICTIONS_FILE") if path is None else path
    text = predictions_text(ids, risks, id_column, risk_column, decimals)
    written = so.write_row_level(target, text)
    return {**predictions_digest(text), "file": written.name}


# ---- helpers ---------------------------------------------------------------------------

def _model_params(setting, estimator, overrides, derived=()):
    params = dict(config.require(setting))
    params.update(overrides)
    unknown = sorted(set(params) - set(estimator().get_params()))
    if unknown:
        raise ModelError(f"{setting} or its overrides name parameters {estimator.__name__} doesn't have: "
                         f"{', '.join(unknown)}.")
    if "class_weight" in params:
        raise ModelError(f"Use USE_CLASS_WEIGHTS instead of class_weight in {setting}, so every model is "
                         "weighted the same way.")
    clash = sorted(set(params) & set(derived))
    if clash:
        raise ModelError(f"{', '.join(clash)} comes from SEED through config.derive_seed(), so leave it out of "
                         f"{setting}.")
    return params


def _fitted_steps(pipeline, prefix=""):
    found = []
    for name, step in pipeline.steps:
        if step is None or isinstance(step, str):
            continue
        if isinstance(step, Pipeline):
            found.extend(_fitted_steps(step, f"{prefix}{name}."))
        elif not hasattr(step, "fit"):
            raise ModelError(f"Step {prefix}{name} isn't a scikit-learn estimator.")
        elif any(key.endswith("_") and not key.startswith("__") for key in vars(step)):
            found.append(f"{prefix}{name}")
    return found


def _template(model):
    if isinstance(model, Pipeline):
        template = model
    elif callable(model) and not isinstance(model, InnerTuned):
        template = model()
    else:
        raise ModelError("A model must be a factory that returns an unfitted Pipeline, an unfitted Pipeline, "
                         "or an InnerTuned.")
    check_unfitted_pipeline(template)
    return template


def _fit_plain(template, X, y, purpose):
    """Clone the template, apply resampling and class weights inside these rows only, and fit."""
    pipeline = clone(template)
    X_fit, y_fit = X, y
    if config.require("USE_RESAMPLING"):
        X_fit, y_fit = resample_rows(X, y, _resampling_method(), config.rng(f"{purpose}:resample"))
    params = {}
    if config.require("USE_CLASS_WEIGHTS"):
        params[f"{pipeline.steps[-1][0]}__sample_weight"] = balanced_weights(y_fit)
    return pipeline.fit(X_fit, y_fit, **params)


def _resampling_method():
    """config.RESAMPLING_METHOD, which USE_RESAMPLING=True needs. Its check refuses other names."""
    return config.require("RESAMPLING_METHOD")


def _fit_recalibration(method, score, risk, y):
    if y.min() == y.max():
        raise ModelError("Recalibration needs both outcome classes among the rows it's fitted on.")
    if method == "platt":
        a, b = evaluate.logistic_line(score, y)
        if not (np.isfinite(a) and np.isfinite(b)):
            raise ModelError("Platt recalibration has no finite fit: the outcome classes don't overlap on the "
                             "scores. A label copy among the features can cause this.")
        if b <= 0:
            raise ModelError("Platt recalibration found a slope of 0 or below, so it would reverse or erase the "
                             "model's ranking. The scores carry no usable signal here.")
        return Recalibration("platt", intercept=a, slope=b, exportable=True)
    if method == "isotonic":
        mapping = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0, increasing=True)
        return Recalibration("isotonic", isotonic=mapping.fit(risk, y), exportable=False)
    return Recalibration("none", exportable=True)


def _recalibration_method(method):
    chosen = config.require("RECALIBRATION") if method is None else method
    if chosen not in ("platt", "isotonic", "none"):
        raise config.SettingError("RECALIBRATION must be one of: 'platt', 'isotonic', 'none'.")
    return chosen


def _inner_folds(y, codes, k, rng):
    """Inner folds over whole groups, dealt round-robin after a seeded shuffle, event groups last."""
    local = np.arange(len(y)) if codes is None else np.unique(codes, return_inverse=True)[1]
    n_groups = int(local.max()) + 1
    if n_groups < k:
        raise ModelError(f"Inner tuning needs at least {k} groups in each training set.")
    has_event = np.bincount(local, weights=y, minlength=n_groups) > 0
    shuffled = rng.permutation(n_groups)
    order = shuffled[np.argsort(has_event[shuffled], kind="stable")]
    group_fold = np.empty(n_groups, dtype=np.int64)
    group_fold[order] = np.arange(n_groups) % k
    row_fold = group_fold[local]
    return [(np.flatnonzero(row_fold != j), np.flatnonzero(row_fold == j)) for j in range(k)]


def _folds_from_numbers(numbers, n_rows):
    arr = np.asarray(numbers)
    if arr.ndim == 1:
        arr = arr[None, :]
    if arr.ndim != 2 or arr.shape[1] != n_rows:
        raise ModelError(f"Fold numbers must have one entry per row ({n_rows}), or one row of them per repeat.")
    if not np.issubdtype(arr.dtype, np.integer) or (arr < 0).any():
        raise ModelError("Fold numbers must be whole numbers of 0 or more, one per row.")
    spec = []
    for repeat, row in enumerate(arr):
        values = np.unique(row)
        if values.size < 2:
            raise ModelError(f"Repeat {repeat + 1} has fewer than 2 folds.")
        for fold, value in enumerate(values):
            spec.append(Fold(repeat, fold, np.flatnonzero(row != value), np.flatnonzero(row == value)))
    return spec


def _folds_from_pairs(items, n_rows):
    spec, scored, repeat, fold = [], np.zeros(n_rows, dtype=bool), 0, 0
    for k, item in enumerate(items):
        checked = _fold(item, n_rows, k, repeat, fold)
        if scored[checked.test].any():
            repeat, fold = repeat + 1, 0
            scored[:] = False
            checked = Fold(repeat, fold, checked.train, checked.test)
        scored[checked.test] = True
        spec.append(checked)
        fold += 1
    return spec


def _fold(item, n_rows, k, repeat, fold):
    """One checked Fold from a (train, test) pair. k counts pairs from 0, for messages."""
    try:
        train, test = item
    except (TypeError, ValueError):
        raise ModelError(f"Fold {k + 1} isn't a (train, test) pair.") from None
    train, test = _positions(train, n_rows, k), _positions(test, n_rows, k)
    if not len(train) or not len(test):
        raise ModelError(f"Fold {k + 1} has no training rows or no test rows.")
    if np.intersect1d(train, test).size:
        raise ModelError(f"Fold {k + 1} uses some rows for both training and testing.")
    return Fold(repeat, fold, train, test)


def _positions(index, n_rows, k):
    arr = np.asarray(index)
    if arr.dtype == bool:
        if arr.shape != (n_rows,):
            raise ModelError(f"Fold {k + 1}'s boolean mask needs one entry per row.")
        return np.flatnonzero(arr)
    if arr.ndim != 1 or not (np.issubdtype(arr.dtype, np.integer) or arr.size == 0):
        raise ModelError(f"Fold {k + 1} must hold row positions as whole numbers.")
    arr = arr.astype(np.int64)
    if arr.size and (arr.min() < 0 or arr.max() >= n_rows):
        raise ModelError(f"Fold {k + 1} points at rows outside X.")
    if np.unique(arr).size != arr.size:
        raise ModelError(f"Fold {k + 1} lists a row twice.")
    return arr


def _check_features(X):
    """X as a numeric DataFrame or 2-D array. Problems are named by column, never by value."""
    if isinstance(X, pd.DataFrame):
        if X.columns.duplicated().any():
            raise ModelError("Feature names must be unique.")
        names = [str(c) for c in X.columns]
        evaluate.refuse_never_print(names, "as features", error=ModelError)
        bad = [str(c) for c in X.columns
               if not (pd.api.types.is_numeric_dtype(X[c]) or pd.api.types.is_bool_dtype(X[c]))]
        if bad:
            raise ModelError(f"Features must be numeric. Columns that aren't: {', '.join(bad)}. Code categories "
                             "as numbers before modelling.")
        values = X.to_numpy(dtype=float, na_value=np.nan)
        infinite = [names[j] for j in np.flatnonzero(np.isinf(values).any(axis=0))]
        if infinite:
            raise ModelError(f"Columns with infinite values: {', '.join(infinite)}. Use NaN for missing values.")
        return X
    if isinstance(X, np.ndarray):
        if X.ndim != 2 or X.dtype.kind not in "biuf":
            raise ModelError("X must be a numeric DataFrame or a 2-D numeric array.")
        if np.isinf(X.astype(float)).any():
            raise ModelError("X holds infinite values. Use NaN for missing values.")
        return X
    raise ModelError(f"X must be a pandas DataFrame or a numpy array, not a {type(X).__name__}.")


def _codes_by_index(groups, X):
    if groups is None:
        return None
    if not isinstance(X, pd.DataFrame):
        raise ModelError("With groups, pass X_train as a DataFrame whose index matches groups' index.")
    if not groups.index.is_unique:
        raise ModelError("groups needs a unique index to match training rows.")
    missing = ~X.index.isin(groups.index)
    if missing.any():
        raise ModelError("Some training rows have no group in groups.")
    return evaluate.group_codes(groups.loc[X.index], len(X), error=ModelError)


def _rows(X, index):
    return X.iloc[index] if isinstance(X, pd.DataFrame) else X[index]


def _model_name(model):
    if isinstance(model, InnerTuned):
        return model.name
    name = getattr(model, "__name__", None)
    return name.replace("_pipeline", "") if isinstance(name, str) else type(model).__name__


def _min_cell(min_cell):
    k = config.require("MIN_CELL") if min_cell is None else min_cell
    if not (isinstance(k, (int, np.integer)) and not isinstance(k, (bool, np.bool_)) and k >= 1):
        raise ModelError("min_cell must be a whole number of at least 1.")
    return int(k)


def _dominance_rule(dominance):
    """EXPORT_DOMINANCE, or the rule passed, checked as config checks the setting."""
    rule = config.require("EXPORT_DOMINANCE") if dominance is None else dominance
    try:
        config.info("EXPORT_DOMINANCE").check("dominance", rule)
    except config.SettingError:
        raise ModelError("dominance must be {'values': whole number >= 1, 'share': number between 0 and 1}."
                         ) from None
    return rule


def _count(codes, rows):
    """How many distinct groups the chosen rows hold. Each row is its own group without groups."""
    return int(np.count_nonzero(np.bincount(codes[rows], minlength=1)))


def _dominated(filled, n, share, k, codes):
    """True when a few groups, or one value that few groups hold, hold more than share of the spread.

    The spread is the sum of every row's squared distance from the mean, as the scaler's
    mean and scale see it. A group's contribution is the sum of its rows' squared
    distances. The n largest contributions may hold at most share of the spread.
    Numbers within a small relative tolerance count as tied, since sums of equal values
    can differ in their last digit. When the cut between the n largest and the rest
    falls inside a run of tied contributions, the run counts whole. It counts with the n
    largest when fewer than k (MIN_CELL) groups tie there, since a small tied group can
    be given back as one value. It never counts when k or more tie, so a common level
    held in the same number of rows by each group still passes. A tied run that starts
    after the n largest doesn't count. Groups that hold one value in different numbers
    of rows don't tie. So with an n of 2 or more, a value that k or more groups hold can
    be refused, and for n from 2 to k - 2, counting groups can pass a case that counting
    rows refuses.

    Rows whose squared distances tie hold one value, or a value and its mirror across the
    mean. Such a value held by fewer than k groups may also hold at most share on its
    own, however many rows hold it, since mean + scale x sqrt((N - r) / r) gives it back
    from its row count r. Values close together but not tied count only as far as n
    reaches, so an n of k - 1 covers any group smaller than k.
    """
    squared = (filled - filled.mean()) ** 2
    total = float(squared.sum())
    if not total > 0:
        return False
    limit = share * total
    contributions = np.bincount(codes, weights=squared)
    cut = np.partition(contributions, contributions.size - n - 1)[contributions.size - n - 1]   # the (n + 1)th
    tied = np.abs(contributions - cut) <= _TIE_TOLERANCE * cut
    counted = (contributions > cut) & ~tied
    if counted.sum() < n and tied.sum() < k:   # the cut falls inside a tied run of fewer than k groups
        counted |= tied
    if float(contributions[counted].sum()) > limit:
        return True
    order = np.argsort(squared)   # runs of tied squared distances, one value or its mirror each
    ranked = squared[order]
    starts = np.r_[0, np.flatnonzero(np.diff(ranked) > _TIE_TOLERANCE * ranked[1:]) + 1]
    ends = np.r_[starts[1:], ranked.size]
    heavy = np.flatnonzero(np.add.reduceat(ranked, starts) > limit)
    return any(_count(codes, order[starts[j]:ends[j]]) < k for j in heavy)


def _sigmoid(x):
    x = np.asarray(x, dtype=float)
    e = np.exp(-np.abs(x))
    return np.where(x >= 0, 1.0 / (1.0 + e), e / (1.0 + e))
