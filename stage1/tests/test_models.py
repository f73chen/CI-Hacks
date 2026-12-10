"""Tests for models.py, the model harness, on fake data only.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. These tests check that the harness fits nothing
outside a training fold, that the baselines export exactly, and that no output or error
shows a value.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * None beyond those in the modules under test.

Open choices (settings with no default, in config.py):
  * None. Tests set the values they need with config.temporary() or explicit arguments.

Run from the repo root:
    ~/.venvs/hdn-mirror/bin/python -m unittest discover -s stage1/tests -t .
"""
from __future__ import annotations

import ast
import contextlib
import importlib.util
import re
import tempfile
import tokenize
import unittest
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import stage1
from stage1 import config, fake_data as fd
from stage1 import safe_output as so

HAVE_DEPS = importlib.util.find_spec("sklearn") is not None and importlib.util.find_spec("statsmodels") is not None
if HAVE_DEPS:   # the HDN mirror has them. The repo's app environment doesn't.
    from sklearn.exceptions import NotFittedError
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LinearRegression, LogisticRegression
    from sklearn.model_selection import GroupKFold, RepeatedStratifiedKFold, StratifiedKFold
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import FunctionTransformer, StandardScaler
    from sklearn.utils.validation import check_is_fitted

    from stage1 import evaluate as ev, export_linear_model as elm, models
needs_deps = unittest.skipUnless(HAVE_DEPS, "models.py needs scikit-learn and statsmodels")

K = 10  # a made-up minimum cell size for tests, not a recommendation
DOMINANCE = {"values": 1, "share": 0.5}   # a made-up EXPORT_DOMINANCE for tests, not a recommendation
SENTINELS = ("SENTINEL_ID_4821", "SENTINEL_NOTE_7310", "SENTINEL_RARE_2290", "SENTINEL_TEST_5517",
             "987654.321", "987654")
STYLE_BREAKERS = ("\u2014", "\u2013", ";")  # em dash, en dash, semicolon


def heart(n=400, seed=3, leaks=()):
    return fd.make_model_data("heart", seed=seed, n=n, leaks=leaks)


def lognormal(n, purpose):
    """Invented skewed values, seeded from SEED."""
    return np.random.default_rng(config.derive_seed(purpose)).lognormal(3.0, 0.9, size=n)


def collinear(seed, n=300, k=4, broken_row=None):
    """Invented columns: k normal ones, an exact copy of each, and a 0/1 level beside its complement.

    broken_row: that row's copies are off by 1, so it breaks the duplicates every other row keeps.
    """
    rng = np.random.default_rng(seed)
    base = rng.normal(size=(n, k))
    level = (rng.random(n) < 0.4).astype(float)
    columns = {f"x{j}": base[:, j] for j in range(k)}
    for j in range(k):
        copied = base[:, j].copy()
        if broken_row is not None:
            copied[broken_row] += 1.0
        columns[f"x{j}_copy"] = copied
    columns.update({"level_a": level, "level_b": 1.0 - level})
    y = (rng.random(n) < 1.0 / (1.0 + np.exp(-(base[:, 0] - 0.5 + level)))).astype(float)
    return pd.DataFrame(columns), y


def stratified(X, y, k=5, repeats=1, purpose="test_models_folds"):
    splitter = RepeatedStratifiedKFold(n_splits=k, n_repeats=repeats, random_state=config.derive_seed(purpose))
    return list(splitter.split(X, y))


def fitted_numbers(pipeline):
    """Every fitted number in a three-step linear pipeline, as one array."""
    imputer, scaler, model = (step for _, step in pipeline.steps)
    return np.concatenate([imputer.statistics_, scaler.mean_, scaler.scale_, np.ravel(model.coef_),
                           np.ravel(model.intercept_)])


class _Plan:
    """A stand-in with the shape of splits.FoldPlan: (train, test) pairs grouped by repeat."""

    def __init__(self, repeats, n_rows):
        self.repeats, self.n_rows = repeats, n_rows

    def splits(self, repeat=None):
        for r in (range(len(self.repeats)) if repeat is None else [repeat]):
            yield from self.repeats[r]


@contextlib.contextmanager
def resampling_method(method):
    """Set config.RESAMPLING_METHOD by direct assignment, so a bad value fails at fit time, then restore it."""
    saved = config.RESAMPLING_METHOD
    config.RESAMPLING_METHOD = method
    try:
        yield
    finally:
        config.RESAMPLING_METHOD = saved


@needs_deps
class FactoryTests(unittest.TestCase):
    def test_baselines_are_unfitted_three_step_pipelines_the_exporter_accepts(self):
        data = heart()
        units = models.export_units(data.schema, list(data.X.columns))
        expected = {"logistic": LogisticRegression, "linear_probability": LinearRegression}
        for name, factory in models.BASELINES.items():
            with self.subTest(name):
                pipeline = factory()
                models.check_unfitted_pipeline(pipeline)
                steps = [step for _, step in pipeline.steps]
                self.assertEqual([n for n, _ in pipeline.steps], list(models.STEP_NAMES))
                self.assertIsInstance(steps[0], SimpleImputer)
                self.assertEqual(steps[0].strategy, "median")
                self.assertIsInstance(steps[1], StandardScaler)
                self.assertIsInstance(steps[2], expected[name])
                fitted = models.fit_pipeline(factory, data.X, data.y)
                spec = elm.export_linear_model(fitted, list(data.X.columns), units, 0.5)
                self.assertEqual(spec["model_type"], elm.LOGISTIC if name == "logistic" else elm.LPM)

    def test_factories_read_their_settings_when_called(self):
        params = dict(config.LOGISTIC_PARAMS, C=0.25)
        with config.temporary(LOGISTIC_PARAMS=params):
            self.assertEqual(models.logistic_pipeline()[-1].C, 0.25)
        self.assertEqual(models.logistic_pipeline()[-1].C, config.info("LOGISTIC_PARAMS").default["C"])
        self.assertEqual(models.logistic_pipeline(C=0.5)[-1].C, 0.5)
        hgb = models.hgb_pipeline()[-1]
        self.assertFalse(hgb.early_stopping)
        self.assertEqual(hgb.random_state, config.derive_seed("hgb_random_state"))
        with config.temporary(SEED=1):
            self.assertNotEqual(models.hgb_pipeline()[-1].random_state, hgb.random_state)

    def test_logistic_random_state_follows_the_seed_so_saga_fits_repeat(self):
        self.assertEqual(models.logistic_pipeline()[-1].random_state, config.derive_seed("logistic_random_state"))
        data = heart(seed=9)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            first, second = (models.logistic_pipeline(penalty="l1", solver="saga", C=0.5).fit(data.X, data.y)[-1].coef_
                             for _ in range(2))
        self.assertEqual(float(np.abs(first - second).max()), 0.0)   # saga shuffles rows with random_state
        with self.assertRaises(models.ModelError) as ctx:
            models.logistic_pipeline(random_state=1)
        self.assertIn("SEED", str(ctx.exception))

    def test_settings_that_would_bypass_the_switches_are_refused(self):
        with config.temporary(LOGISTIC_PARAMS=dict(config.LOGISTIC_PARAMS, class_weight="balanced")):
            with self.assertRaises(models.ModelError) as ctx:
                models.logistic_pipeline()
            self.assertIn("USE_CLASS_WEIGHTS", str(ctx.exception))
        with config.temporary(HGB_PARAMS=dict(config.HGB_PARAMS, random_state=7)):
            with self.assertRaises(models.ModelError) as ctx:
                models.hgb_pipeline()
            self.assertIn("SEED", str(ctx.exception))
        with self.assertRaises(models.ModelError) as ctx:
            models.logistic_pipeline(not_a_parameter=1)
        self.assertIn("not_a_parameter", str(ctx.exception))


@needs_deps
class LinearProbabilityFitTests(unittest.TestCase):
    """Exactly collinear features, on invented columns. Failures show one number, never a column of risks."""

    def test_collinear_columns_give_the_same_risks_in_any_column_order(self):
        for seed in range(3):
            with self.subTest(seed=seed):
                X, y = collinear(seed)
                reverse = list(X.columns[::-1])
                first = models.fit_pipeline(models.linear_probability_pipeline, X, y)
                second = models.fit_pipeline(models.linear_probability_pipeline, X[reverse], y)
                self.assertLess(float(np.abs(first[-1].coef_).max()), 1e3)
                moved = np.abs(models.predict_risk(first, X) - models.predict_risk(second, X[reverse])).max()
                self.assertLess(float(moved), 1e-9)

    def test_a_row_that_breaks_a_training_duplicate_gets_an_ordinary_score(self):
        n, row = 300, 7
        X, y = collinear(11, n=n, broken_row=row)
        folds = np.arange(n) % 5
        folds[row] = 0   # the row is tested in fold 0, whose training rows all keep the duplicates
        result = models.cross_validate(models.linear_probability_pipeline, X, y, folds)
        self.assertTrue(abs(float(result.oof_score(0)[row])) < 10.0, "the row's raw output is extreme")

    def test_full_rank_features_fit_as_plain_least_squares(self):
        rng = np.random.default_rng(config.derive_seed("test_full_rank"))
        X = pd.DataFrame(rng.normal(size=(200, 6)), columns=[f"f{j}" for j in range(6)])
        y = (rng.random(200) < 0.3).astype(float)
        for weighted in (False, True):
            with self.subTest(weighted=weighted), config.temporary(USE_CLASS_WEIGHTS=weighted):
                ours = models.fit_pipeline(models.linear_probability_pipeline, X, y)
                plain = Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler()),
                                  ("model", LinearRegression())])
                plain.fit(X, y, **({"model__sample_weight": models.balanced_weights(y)} if weighted else {}))
                moved = np.abs(models.predict_score(ours, X) - models.predict_score(plain, X)).max()
                self.assertLess(float(moved), 1e-10)

    def test_the_cutoff_is_a_tested_default_and_the_old_fit_stays_available(self):
        meta = config.info("LINEAR_PROBABILITY_CUTOFF")
        self.assertEqual((meta.default, meta.label, meta.status), ("scikit-learn 1.6", "[Tested]", "default"))
        model = models.linear_probability_pipeline()[-1]
        self.assertIsInstance(model, models.MinimumNormLinearRegression)
        self.assertIsInstance(model, LinearRegression)   # so the exporter and Platt folding take it as they are
        with config.temporary(LINEAR_PROBABILITY_CUTOFF="scikit-learn 1.4"):
            self.assertIs(type(models.linear_probability_pipeline()[-1]), LinearRegression)
            self.assertEqual(models.run_settings()["LINEAR_PROBABILITY_CUTOFF"], "scikit-learn 1.4")
        with self.assertRaises(config.SettingError):
            config.configure(LINEAR_PROBABILITY_CUTOFF="scikit-learn 1.5")
        X, y = collinear(0)
        with self.assertRaises(models.ModelError):
            models.MinimumNormLinearRegression(positive=True).fit(X, y)


@needs_deps
class HarnessRefusalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = heart(leaks=("prefit_preprocessing",))
        cls.X, cls.y = cls.data.X, cls.data.y.to_numpy()
        cls.folds = stratified(cls.X, cls.y)

    def test_fitted_and_partly_fitted_pipelines_are_refused(self):
        with self.assertRaises(models.ModelError) as ctx:
            models.cross_validate(self.data.prefitted_pipeline, self.X, self.y, self.folds)
        self.assertIn("already fitted", str(ctx.exception))
        partly = Pipeline([("impute", SimpleImputer(strategy="median")),
                           ("scale", StandardScaler().fit(self.X.fillna(0.0))),
                           ("model", LogisticRegression())])
        with self.assertRaises(models.ModelError) as ctx:
            models.cross_validate(partly, self.X, self.y, self.folds)
        self.assertIn("scale", str(ctx.exception))
        nested = Pipeline([("inner", partly), ("last", LogisticRegression())])
        with self.assertRaises(models.ModelError) as ctx:
            models.check_unfitted_pipeline(nested)
        self.assertIn("inner.scale", str(ctx.exception))
        stateless = Pipeline([("log", FunctionTransformer(np.log1p)), ("model", LogisticRegression())])
        with self.assertRaises(NotFittedError):
            check_is_fitted(stateless)   # the last step is unfitted, so the Pipeline isn't fitted
        check_is_fitted(stateless.steps[0][1])   # [Tested] yet an unfitted FunctionTransformer counts as fitted
        models.check_unfitted_pipeline(stateless)   # the harness's own rule accepts it
        with self.assertRaises(models.ModelError):
            models.make_fit_predict(self.data.prefitted_pipeline)
        with self.assertRaises(models.ModelError):
            models.cross_validate(LogisticRegression(), self.X, self.y, self.folds)   # not a Pipeline
        with self.assertRaises(models.ModelError):
            models.cross_validate(lambda: self.data.prefitted_pipeline, self.X, self.y, self.folds)

    def test_fold_inputs_are_checked(self):
        splitter = StratifiedKFold(5, shuffle=True, random_state=1)
        with self.assertRaises(models.ModelError) as ctx:
            models.cross_validate(models.logistic_pipeline, self.X, self.y, splitter)
        self.assertIn("split(X, y, groups)", str(ctx.exception))
        train, test = self.folds[0]
        overlapping = [(np.concatenate([train, test[:2]]), test)]
        with self.assertRaises(models.ModelError) as ctx:
            models.prepare_folds(overlapping, len(self.X))
        self.assertIn("both training and testing", str(ctx.exception))
        for bad in ([(train, np.array([987654]))], [(train, np.array([0.5]))], np.zeros(len(self.X), dtype=int),
                    np.full(len(self.X) - 1, 1)):
            with self.subTest(type(bad).__name__):
                with self.assertRaises(models.ModelError) as ctx:
                    models.prepare_folds(bad, len(self.X))
                self.assertNotIn("987654", str(ctx.exception))

    def test_a_training_fold_with_one_class_is_refused(self):
        events = np.flatnonzero(self.y == 1)
        others = np.flatnonzero(self.y == 0)
        with self.assertRaises(models.ModelError) as ctx:
            models.cross_validate(models.logistic_pipeline, self.X, self.y, [(others, events)])
        self.assertIn("one outcome class", str(ctx.exception))

    def test_bad_features_and_labels_are_named_without_their_values(self):
        messages = []
        text = self.X.assign(notes=[SENTINELS[1]] * len(self.X))
        ids = self.X.assign(encounter_num=self.data.groups.to_numpy())
        infinite = self.X.copy()
        infinite.iloc[0, 0] = np.inf
        labels = self.y.astype(object)
        labels[0] = SENTINELS[3]
        for X, y, expected in ((text, self.y, "notes"), (ids, self.y, "encounter_num"), (infinite, self.y, "age"),
                               (self.X, labels, "0 and 1")):
            with self.subTest(expected):
                with self.assertRaises(models.ModelError) as ctx:
                    models.cross_validate(models.logistic_pipeline, X, y, self.folds)
                self.assertIn(expected, str(ctx.exception))
                messages.append(str(ctx.exception))
        everything = "\n".join(messages)
        for sentinel in SENTINELS:
            self.assertNotIn(sentinel, everything)


@needs_deps
class HarnessBehaviourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = heart()
        cls.X, cls.y = cls.data.X, cls.data.y.to_numpy()
        cls.folds = stratified(cls.X, cls.y)

    def test_each_row_is_scored_once_per_repeat(self):
        pairs = stratified(self.X, self.y, k=3, repeats=2, purpose="test_repeats")
        result = models.cross_validate(models.logistic_pipeline, self.X, self.y, pairs)
        self.assertEqual(result.risk.shape, (2, len(self.X)))
        self.assertFalse(np.isnan(result.risk).any())
        self.assertEqual(set(np.unique(result.fold)), {0, 1, 2})
        self.assertEqual(len(result.records), 6)
        numbers = np.full((2, len(self.X)), -1)
        for index, (_, test) in enumerate(pairs):
            numbers[index // 3, test] = index % 3
        from_numbers = models.cross_validate(models.logistic_pipeline, self.X, self.y, numbers)
        np.testing.assert_allclose(from_numbers.risk, result.risk, rtol=0, atol=1e-12)
        one_repeat = models.cross_validate(models.logistic_pipeline, self.X, self.y, numbers[0])
        np.testing.assert_allclose(one_repeat.risk[0], result.risk[0], rtol=0, atol=1e-12)

    def test_the_template_stays_unfitted_and_each_fold_gets_a_clone(self):
        template = models.logistic_pipeline()
        result = models.cross_validate(template, self.X, self.y, self.folds, keep_models=True)
        models.check_unfitted_pipeline(template)
        self.assertEqual(len({id(m) for m in result.models}), len(self.folds))
        self.assertTrue(all(m is not template for m in result.models))

    def test_changing_held_out_rows_leaves_that_folds_fit_unchanged(self):
        """The by-construction leakage check: a fold's fitted numbers can't depend on its test rows."""
        train, test = self.folds[0]
        X2, y2 = self.X.copy(), self.y.copy()
        X2.iloc[test, :] = X2.iloc[test, :] * 7.0 + 3.0
        y2[test] = 1 - y2[test]
        for label, settings in (("plain", {}), ("class weights", {"USE_CLASS_WEIGHTS": True}),
                                ("oversampling", {"USE_RESAMPLING": True})):
            with self.subTest(label), config.temporary(**settings), resampling_method("oversample"):
                before = models.cross_validate(models.logistic_pipeline, self.X, self.y, self.folds, keep_models=True)
                after = models.cross_validate(models.logistic_pipeline, X2, y2, self.folds, keep_models=True)
                np.testing.assert_array_equal(fitted_numbers(before.models[0]), fitted_numbers(after.models[0]))
                self.assertFalse(np.allclose(fitted_numbers(before.models[1]), fitted_numbers(after.models[1])))

    def test_predictions_repeat_with_the_same_seed(self):
        for factory in (models.logistic_pipeline, models.linear_probability_pipeline, models.hgb_pipeline):
            with self.subTest(factory.__name__):
                first = models.cross_validate(factory, self.X, self.y, self.folds)
                second = models.cross_validate(factory, self.X, self.y, self.folds)
                np.testing.assert_array_equal(first.risk, second.risk)

    def test_risk_is_a_probability_and_score_keeps_the_models_own_scale(self):
        lpm = models.cross_validate(models.linear_probability_pipeline, self.X, self.y, self.folds)
        self.assertTrue(((lpm.risk >= 0) & (lpm.risk <= 1)).all())
        self.assertTrue((lpm.score < 0).any() and (lpm.score > 1).any())   # the raw output leaves [0, 1]
        np.testing.assert_allclose(lpm.risk, np.clip(lpm.score, 0, 1))
        logistic = models.cross_validate(models.logistic_pipeline, self.X, self.y, self.folds)
        np.testing.assert_allclose(logistic.risk, 1.0 / (1.0 + np.exp(-logistic.score)), rtol=0, atol=1e-12)
        self.assertEqual((lpm.score_scale, logistic.score_scale), (models.RAW_PROBABILITY, models.LOG_ODDS))
        with config.temporary(MIN_CELL=K):
            counts = lpm.clipped_counts()
            with self.assertRaises(models.ModelError):
                logistic.clipped_counts()   # log-odds below 0 only mean a risk under 0.5
        self.assertEqual(set(counts), {"below 0", "inside [0, 1]", "above 1"})

    def test_class_weights_match_balanced_and_stay_off_by_default(self):
        self.assertFalse(config.USE_CLASS_WEIGHTS)
        plain = models.fit_pipeline(models.logistic_pipeline, self.X, self.y)
        with config.temporary(USE_CLASS_WEIGHTS=True):
            weighted = models.fit_pipeline(models.logistic_pipeline, self.X, self.y)
            for factory in (models.linear_probability_pipeline, models.hgb_pipeline):
                models.fit_pipeline(factory, self.X, self.y)   # every model takes the same weights
        reference = Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler()),
                              ("model", LogisticRegression(class_weight="balanced", **config.LOGISTIC_PARAMS))])
        reference.fit(self.X, self.y)
        np.testing.assert_allclose(weighted[-1].coef_, reference[-1].coef_, rtol=1e-10, atol=1e-12)
        self.assertGreater(models.predict_risk(weighted, self.X).mean(), models.predict_risk(plain, self.X).mean())

    def test_resampling_needs_a_method_and_balances_training_rows_only(self):
        self.assertFalse(config.USE_RESAMPLING)
        with config.temporary(USE_RESAMPLING=True):
            with resampling_method(None), self.assertRaises(config.MissingSettingError) as ctx:
                models.fit_pipeline(models.logistic_pipeline, self.X, self.y)
            self.assertIn("RESAMPLING_METHOD", str(ctx.exception))
            for method in models.RESAMPLING_METHODS:
                with self.subTest(method), resampling_method(method):
                    X_r, y_r = models.resample_rows(self.X, self.y, method, config.rng("test_resample"))
                    counts = np.bincount(y_r)
                    self.assertEqual(counts[0], counts[1])
                    result = models.cross_validate(models.logistic_pipeline, self.X, self.y, self.folds)
                    self.assertEqual(result.n_rows, len(self.X))
                    self.assertFalse(np.isnan(result.oof_risk()).any())
            with resampling_method("smote"), self.assertRaises(config.SettingError):
                models.fit_pipeline(models.logistic_pipeline, self.X, self.y)

    def test_group_overlap_is_recorded_per_fold(self):
        data = fd.make_model_data("diabetes", seed=4, n=600, leaks=("patient_overlap",))
        leaky = models.cross_validate(models.logistic_pipeline, data.X, data.y, data.leaky_folds, groups=data.groups)
        self.assertIn("yes", {r["shares_groups"] for r in leaky.records})
        grouped = list(GroupKFold(5).split(data.X, data.y, data.groups))
        clean = models.cross_validate(models.logistic_pipeline, data.X, data.y, grouped, groups=data.groups)
        self.assertEqual({r["shares_groups"] for r in clean.records}, {"no"})
        with config.temporary(MIN_CELL=K):
            table = clean.fold_table()
        self.assertTrue(so.is_aggregate(table))
        self.assertEqual(set(table["shares_groups_with_training"]) - {so.SUPPRESSED}, {"no"})

    def test_fold_table_suppresses_small_folds(self):
        rows = np.arange(len(self.X))
        numbers = np.where(rows < 300, 0, 1 + (rows - 300) % 10)   # one large fold, then 10 folds of 10 rows
        result = models.cross_validate(models.logistic_pipeline, self.X, self.y, numbers)
        with config.temporary(MIN_CELL=K):
            table = result.fold_table()
        visible = table[table["fold"] != ""]
        self.assertEqual(list(visible["fold"]), [1])
        self.assertTrue(visible["events"].iloc[0] >= K and visible["non_events"].iloc[0] >= K)
        self.assertEqual(table["repeat"].iloc[-1], "10 groups suppressed")
        self.assertEqual(int(table["n"].sum()), len(self.X))

    def test_a_fold_plan_keeps_its_own_repeat_structure(self):
        pairs = stratified(self.X, self.y, k=3, repeats=2, purpose="test_plan")
        plan = _Plan((tuple(pairs[:3]), tuple(pairs[3:])), len(self.X))
        from_plan = models.cross_validate(models.logistic_pipeline, self.X, self.y, plan)
        from_pairs = models.cross_validate(models.logistic_pipeline, self.X, self.y, pairs)
        np.testing.assert_array_equal(from_plan.risk, from_pairs.risk)
        partition = self.data.partition.to_numpy()
        fit_on_train = (np.flatnonzero(partition == "train"), np.flatnonzero(partition == "validation"))
        official = _Plan(((fit_on_train,),), len(self.X))   # one repeat holding one pair
        result = models.cross_validate(models.logistic_pipeline, self.X, self.y, official)
        np.testing.assert_array_equal(np.isfinite(result.oof_risk()), partition == "validation")
        tables = ev.cv_metric_tables(result, self.y, bootstrap=False, min_cell=K)   # untested rows are left out
        per_repeat = tables["per_repeat"]
        self.assertEqual(per_repeat.loc[per_repeat["metric"] == "rows", "estimate"].iloc[0],
                         int((partition == "validation").sum()))
        with self.assertRaises(models.ModelError):
            models.cross_validate(models.logistic_pipeline, self.X, self.y, _Plan(plan.repeats, len(self.X) + 1))

    def test_the_fold_plans_from_splits_work_when_available(self):
        try:
            from stage1 import splits
            data = fd.make_model_data("diabetes", seed=5, n=400)
            plan = splits.grouped_kfold(data.y, data.groups, n_folds=4, repeats=2, stratify=True, track="diabetes")
        except Exception:   # splits.py is another module's work in progress
            self.skipTest("splits.grouped_kfold isn't available with this interface")
        result = models.cross_validate(models.logistic_pipeline, data.X, data.y, plan, groups=data.groups)
        self.assertEqual(result.n_repeats, plan.n_repeats)
        self.assertEqual({r["shares_groups"] for r in result.records}, {"no"})

    def test_compare_models_fits_the_baselines_on_the_same_folds(self):
        results = models.compare_models(self.X, self.y, iter(self.folds))   # a one-pass iterator is enough
        self.assertEqual(set(results), set(models.BASELINES))
        np.testing.assert_array_equal(results["logistic"].fold, results["linear_probability"].fold)


@needs_deps
class InnerTuningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = heart(n=300, seed=8)
        cls.X, cls.y = cls.data.X, cls.data.y.to_numpy()
        cls.folds = stratified(cls.X, cls.y, k=3, purpose="test_tuning_folds")
        cls.tuned = models.InnerTuned(lambda p: models.logistic_pipeline(C=p["C"]), {"C": [0.001, 1.0]},
                                      inner_folds=3)

    def test_choices_are_recorded_and_ignore_the_held_out_rows(self):
        before = models.cross_validate(self.tuned, self.X, self.y, self.folds, keep_models=True)
        self.assertTrue(all(params["C"] in (0.001, 1.0) for params in before.chosen_params))
        table = before.tuning_table()
        self.assertTrue(so.is_aggregate(table))
        self.assertEqual(list(table.columns), ["repeat", "fold", "C"])
        train, test = self.folds[0]
        X2, y2 = self.X.copy(), self.y.copy()
        X2.iloc[test, :] = X2.iloc[test, :] * -5.0
        y2[test] = 1 - y2[test]
        after = models.cross_validate(self.tuned, X2, y2, self.folds, keep_models=True)
        self.assertEqual(before.chosen_params[0], after.chosen_params[0])
        np.testing.assert_array_equal(fitted_numbers(before.models[0]), fitted_numbers(after.models[0]))

    def test_inner_folds_keep_groups_whole_and_repeat_with_the_seed(self):
        groups = np.repeat(np.arange(60), 5)
        y = np.tile([0, 0, 0, 1, 0], 60)
        first = models._inner_folds(y, groups, 3, config.rng("test_inner"))
        second = models._inner_folds(y, groups, 3, config.rng("test_inner"))
        for (train, test), (train2, test2) in zip(first, second):
            np.testing.assert_array_equal(test, test2)
            self.assertFalse(set(groups[train]) & set(groups[test]))
            self.assertGreater(y[test].sum(), 0)
        self.assertEqual(sorted(np.concatenate([test for _, test in first])), list(range(len(y))))


@needs_deps
class FitPredictAdapterTests(unittest.TestCase):
    def test_the_adapter_fits_as_the_harness_does(self):
        data = heart()
        X, y = data.X, data.y.to_numpy()
        folds = stratified(X, y)
        result = models.cross_validate(models.logistic_pipeline, X, y, folds)
        fit_predict = models.make_fit_predict(models.logistic_pipeline)
        train, test = folds[0]
        np.testing.assert_allclose(fit_predict(X.iloc[train], y[train], X.iloc[test]), result.oof_risk()[test],
                                   rtol=0, atol=1e-12)
        arrays = fit_predict(X.to_numpy()[train], y[train], X.to_numpy()[test])
        self.assertEqual(arrays.shape, (len(test),))
        with self.assertRaises(models.ModelError):
            fit_predict(X.iloc[train], y[train], X.iloc[test][list(reversed(X.columns))])

    def test_the_adapter_groups_inner_folds_by_index(self):
        data = fd.make_model_data("diabetes", seed=6, n=240)
        X, y = data.X, data.y.to_numpy()
        tuned = models.InnerTuned(lambda p: models.logistic_pipeline(C=p["C"]), {"C": [0.01, 1.0]}, inner_folds=3)
        fit_predict = models.make_fit_predict(tuned, groups=data.groups)
        train, test = list(GroupKFold(4).split(X, y, data.groups))[0]
        self.assertEqual(fit_predict(X.iloc[train], y[train], X.iloc[test]).shape, (len(test),))
        with self.assertRaises(models.ModelError):
            models.make_fit_predict(tuned, groups=data.groups.to_numpy())
        with self.assertRaises(models.ModelError):
            fit_predict(X.to_numpy()[train], y[train], X.to_numpy()[test])


@needs_deps
class RecalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = heart(n=500, seed=12)
        cls.X, cls.y = cls.data.X, cls.data.y.to_numpy()
        cls.folds = stratified(cls.X, cls.y, purpose="test_recal_folds")
        cls.results = models.compare_models(cls.X, cls.y, cls.folds)
        cls.units = models.export_units(cls.data.schema, list(cls.X.columns))

    def test_platt_folds_exactly_into_both_linear_exports(self):
        for name, factory in models.BASELINES.items():
            with self.subTest(name):
                recalibration = models.fit_recalibration(self.results[name], self.y, method="platt")
                self.assertTrue(recalibration.exportable)
                final = models.fit_pipeline(factory, self.X, self.y)
                folded = models.fold_platt_into_pipeline(final, recalibration)
                expected = recalibration.transform(score=models.predict_score(final, self.X))
                np.testing.assert_allclose(folded.predict_proba(self.X)[:, 1], expected, rtol=0, atol=1e-12)
                spec = elm.export_linear_model(folded, list(self.X.columns), self.units, 0.5)
                self.assertEqual(spec["model_type"], elm.LOGISTIC)
                probability, _ = elm.score_with_spec(spec, self.X.to_numpy(dtype=float))
                np.testing.assert_allclose(probability, expected, rtol=0, atol=1e-12)
                self.assertIsInstance(final[-1], LogisticRegression if name == "logistic" else LinearRegression)

    def test_platt_on_logistic_scores_is_the_out_of_fold_calibration_slope(self):
        """The same logistic fit, once the risks are inside the [1e-6, 1 - 1e-6] clip (|log-odds| < 13.8)."""
        result = self.results["logistic"]
        inside = np.abs(result.score[0]) < 13.8
        self.assertLess(inside.sum(), len(inside))   # fake troponin tails push a few scores past the clip
        subset = models.CVResult("inside", result.risk[:, inside], result.score[:, inside], result.fold[:, inside],
                                 [], [], None, {})
        recalibration = models.fit_recalibration(subset, self.y[inside], method="platt")
        self.assertAlmostEqual(recalibration.slope, ev.calibration_slope(self.y[inside], subset.oof_risk()), places=6)

    def test_isotonic_stays_in_hdn(self):
        recalibration = models.fit_recalibration(self.results["logistic"], self.y, method="isotonic")
        self.assertFalse(recalibration.exportable)
        self.assertTrue(hasattr(recalibration.isotonic, "X_thresholds_"))   # it stores training scores
        self.assertEqual(repr(recalibration), "Recalibration(isotonic: HDN only)")
        final = models.fit_pipeline(models.logistic_pipeline, self.X, self.y)
        with self.assertRaises(models.ModelError):
            models.fold_platt_into_pipeline(final, recalibration)
        risk = models.score_partition(final, self.X, recalibration)
        self.assertTrue(((risk >= 0) & (risk <= 1)).all())

    def test_the_method_is_an_open_setting(self):
        with self.assertRaises(config.MissingSettingError) as ctx:
            models.fit_recalibration(self.results["logistic"], self.y)
        self.assertIn("RECALIBRATION", str(ctx.exception))
        with config.temporary(RECALIBRATION="none"):
            same = models.fit_recalibration(self.results["logistic"], self.y)
        risk = self.results["logistic"].oof_risk()
        np.testing.assert_array_equal(same.transform(risk=risk), risk)

    def test_cross_fitting_ignores_each_folds_own_labels(self):
        result = self.results["logistic"]
        for method in ("platt", "isotonic"):
            with self.subTest(method):
                before = models.cross_fitted_recalibration(result, self.y, method=method)
                changed = self.y.copy()
                fold0 = result.fold[0] == 0
                changed[fold0] = 1 - changed[fold0]
                after = models.cross_fitted_recalibration(result, changed, method=method)
                np.testing.assert_array_equal(before[fold0], after[fold0])
                self.assertFalse(np.allclose(before[~fold0], after[~fold0]))

    def test_platt_refuses_separated_or_reversed_scores(self):
        n = 200
        y = np.r_[np.zeros(n // 2, dtype=int), np.ones(n // 2, dtype=int)]
        fold = (np.arange(n) % 2)[None, :]
        for score, message in ((np.where(y == 1, 2.0, -2.0), "don't overlap"),
                               (np.linspace(1, -1, n) + np.where(np.arange(n) % 3 == 0, 3.0, 0.0), "slope")):
            with self.subTest(message):
                fake = models.CVResult("fake", _sigmoid(score)[None, :], score[None, :], fold, [], [], None, {})
                with self.assertRaises(models.ModelError) as ctx:
                    models.fit_recalibration(fake, y, method="platt")
                self.assertIn(message, str(ctx.exception))


@needs_deps
class ExportTests(unittest.TestCase):
    def test_disclosure_check_names_features_without_counts(self):
        rng = np.random.default_rng(config.derive_seed("test_disclosure"))
        n = 200
        X = pd.DataFrame({"common": rng.normal(size=n),
                          "sparse_lab": np.where(np.arange(n) < 15, rng.normal(size=n), np.nan),
                          "rare_flag": (np.arange(n) < 4).astype(float),
                          "rare_zero": (np.arange(n) >= 3).astype(float),
                          "even_flag": (np.arange(n) % 2).astype(float),
                          "constant": np.ones(n)})
        with self.assertRaises(models.ExportDisclosureError) as ctx:
            models.check_export_disclosure(X, min_cell=K, dominance=DOMINANCE)
        message = str(ctx.exception)
        for name in ("sparse_lab", "rare_flag", "rare_zero"):
            self.assertIn(name, message)
        for name in ("common", "even_flag", "constant"):
            self.assertNotIn(name, message)
        self.assertIsNone(re.search(r"\d", message))   # no counts or values
        models.check_export_disclosure(X[["common", "even_flag", "constant"]], min_cell=K, dominance=DOMINANCE)

    def test_the_dominance_rule_is_an_open_setting_pending_the_organizers(self):
        X = pd.DataFrame({"common": lognormal(200, "test_dominance_open")})
        self.assertIsNone(config.info("EXPORT_DOMINANCE").default)
        with config.temporary(MIN_CELL=K):
            with self.assertRaises(config.MissingSettingError) as ctx:
                models.check_export_disclosure(X)
        self.assertIn("EXPORT_DOMINANCE", str(ctx.exception))
        self.assertIn("pending organizers", str(ctx.exception))
        for bad in ({"values": 0, "share": 0.5}, {"values": 1, "share": 1.0}, {"values": True, "share": 0.5},
                    {"values": 1}, {"values": len(X), "share": 0.5}):
            with self.subTest(bad=bad), self.assertRaises(models.ModelError):
                models.check_export_disclosure(X, min_cell=K, dominance=bad)

    def test_one_or_a_few_dominant_values_are_refused_by_name_only(self):
        base = lognormal(2000, "test_dominance")
        one, few = base.copy(), base.copy()
        one[17] = 4.0e5                    # one invented extreme value
        few[[3, 50, 900]] = 3.0e5          # three tied invented values, fewer than K
        X = pd.DataFrame({"one_extreme": one, "few_extreme": few, "common": base})
        with self.assertRaises(models.ExportDisclosureError) as ctx:
            models.check_export_disclosure(X, min_cell=K, dominance={"values": K - 1, "share": 0.5})
        message = str(ctx.exception)
        for name in ("one_extreme", "few_extreme", "EXPORT_DOMINANCE"):
            self.assertIn(name, message)
        self.assertNotIn("common", message)
        self.assertIsNone(re.search(r"\d", message))   # no counts, shares, or values

    def test_a_one_value_rule_refuses_tied_extremes_held_by_fewer_than_min_cell(self):
        base = lognormal(2000, "test_dominance")
        for m in range(2, K):
            tied = base.copy()
            tied[:m] = 3.0e5               # m tied invented values, so mean + scale would give the value back
            with self.subTest(m=m):
                with self.assertRaises(models.ExportDisclosureError) as ctx:
                    models.check_export_disclosure(pd.DataFrame({"tied_extremes": tied}), min_cell=K,
                                                   dominance=DOMINANCE)
                self.assertIn("tied_extremes", str(ctx.exception))
                self.assertIn("EXPORT_DOMINANCE", str(ctx.exception))
        tied = base.copy()
        tied[:K] = 3.0e5                   # K tied values describe a group of K
        models.check_export_disclosure(pd.DataFrame({"tied_extremes": tied}), min_cell=K, dominance=DOMINANCE)

    def test_a_tied_run_across_the_cut_counts_whole_when_fewer_than_min_cell_tie(self):
        base = lognormal(1000, "test_dominance_cut")
        small, large = base.copy(), base.copy()
        small[0] = large[0] = 4.0e4        # one invented extreme value
        small[1:4] = 2.6e4                 # three tied invented values below it, about 0.56 of the spread
        large[1:1 + K] = 2.6e4             # K of them
        two = {"values": 2, "share": 0.9}
        with self.assertRaises(models.ExportDisclosureError):   # the cut after two values splits the three
            models.check_export_disclosure(pd.DataFrame({"x": small}), min_cell=K, dominance=two)
        models.check_export_disclosure(pd.DataFrame({"x": small}), min_cell=K, dominance={"values": 1, "share": 0.9})
        models.check_export_disclosure(pd.DataFrame({"x": large}), min_cell=K, dominance=two)

    def test_group_totals_equal_but_for_rounding_count_as_tied(self):
        same = [1.0002e4, 2.0006e4, 3.0014e4]   # three invented values, in two groups in different orders
        values = np.r_[lognormal(1000, "test_dominance_sums"), same, same[2:] + same[:2]]
        groups = np.r_[np.arange(1000), [1000] * 3, [1001] * 3]
        totals = np.bincount(groups, weights=(values - values.mean()) ** 2)[1000:]
        # The two groups' totals are equal but for rounding. In the mirror, their last digits differ.
        self.assertLess(abs(totals[0] - totals[1]), 1e-12 * totals[0])
        with self.assertRaises(models.ExportDisclosureError):   # together they hold nearly all of the spread
            models.check_export_disclosure(pd.DataFrame({"x": values}), min_cell=K,
                                           dominance={"values": 1, "share": 0.9}, groups=groups)

    def test_with_groups_every_rule_counts_groups_not_rows(self):
        n = 400
        rng = np.random.default_rng(config.derive_seed("test_disclosure_groups"))
        first = np.arange(n) < 5           # 5 invented encounters
        one_row = pd.DataFrame({"rare_level": first.astype(float),
                                "three_values": np.where(first, 2.0, (np.arange(n) % 2).astype(float)),
                                "tied_extremes": np.where(first, 5.0e4, rng.lognormal(3.0, 0.5, n)),
                                "common": rng.lognormal(3.0, 0.5, n)})
        two_points = pd.concat([one_row, one_row], ignore_index=True)   # each encounter's row twice, as 2 points
        encounters = np.r_[np.arange(n), np.arange(n)]
        rule = {"values": K - 1, "share": 0.5}
        models.check_export_disclosure(two_points, min_cell=K, dominance=rule)   # 10 rows each, so rows pass
        checks = {"check_export_disclosure": models.check_export_disclosure,
                  "linear_export_arguments": lambda X, **kw: models.linear_export_arguments(None, X, [], **kw)}
        for label, check in checks.items():
            with self.subTest(label):
                with self.assertRaises(models.ExportDisclosureError) as ctx:
                    check(two_points, min_cell=K, dominance=rule, groups=encounters)
                message = str(ctx.exception)
                for name in ("rare_level", "three_values", "tied_extremes"):
                    self.assertIn(name, message)
                self.assertNotIn("common", message)
                self.assertIsNone(re.search(r"\d", message))   # no counts or values
        with self.assertRaises(models.ModelError):
            models.check_export_disclosure(two_points, min_cell=K, dominance=rule, groups=encounters[1:])

    def test_one_value_that_few_groups_hold_is_refused_however_many_rows_hold_it(self):
        sizes = np.random.default_rng(config.derive_seed("test_dominance_shared")).integers(1, 6, size=300)
        sizes[:3] = (6, 3, 3)              # three invented groups, unequal in rows, so their totals don't tie
        groups = np.repeat(np.arange(sizes.size), sizes)
        base = lognormal(groups.size, "test_dominance_shared")
        few, enough = base.copy(), base.copy()
        few[groups < 3] = 3.0e5            # one invented value in 12 rows of 3 groups
        enough[groups < K] = 3.0e5         # the same value in K groups
        X = pd.DataFrame({"few_groups": few, "enough_groups": enough})
        models.check_export_disclosure(X, min_cell=K, dominance=DOMINANCE)   # rows can't tell, so both pass
        with self.assertRaises(models.ExportDisclosureError) as ctx:
            models.check_export_disclosure(X, min_cell=K, dominance=DOMINANCE, groups=groups)
        self.assertIn("few_groups", str(ctx.exception))
        self.assertNotIn("enough_groups", str(ctx.exception))

    def test_levels_and_tied_groups_of_min_cell_rows_still_pass(self):
        n = 2000
        tied = lognormal(n, "test_dominance_ties")
        tied[:K] = 3.0e5                   # K identical invented values describe a group of K
        X = pd.DataFrame({"tied_group": tied, "level_with_k_rows": (np.arange(n) < K).astype(float),
                          "common_flag": (np.arange(n) % 3 == 0).astype(float),
                          "common": lognormal(n, "test_dominance"), "constant": np.ones(n)})
        models.check_export_disclosure(X, min_cell=K, dominance={"values": K - 1, "share": 0.5})   # no error

    def test_three_value_features_need_min_cell_rows_per_value(self):
        n = 2000
        rare_top = np.where(np.arange(n) % 3 == 0, 2.0, 1.0)
        rare_top[5] = 3.0                  # one row at the third value
        enough = rare_top.copy()
        enough[:3 * K:3] = 3.0             # K more rows at the third value
        X = pd.DataFrame({"rare_top": rare_top, "enough": enough})
        with self.assertRaises(models.ExportDisclosureError) as ctx:
            models.check_export_disclosure(X, min_cell=K, dominance=DOMINANCE)
        self.assertIn("rare_top", str(ctx.exception))
        self.assertNotIn("enough", str(ctx.exception))

    def test_a_planted_value_is_not_recoverable_from_the_export(self):
        data = heart()
        X = data.X.copy()
        planted = 765432.25   # an invented value, far above every other troponin_max
        X.iloc[5, X.columns.get_loc("troponin_max")] = planted
        final = models.fit_pipeline(models.logistic_pipeline, X, data.y)
        units = models.export_units(data.schema, list(X.columns))
        spec = elm.export_linear_model(final, list(X.columns), units, 0.3)   # the disclosure check bypassed
        j = spec["feature_names"].index("troponin_max")
        back = spec["scaler_means"][j] + spec["scaler_scales"][j] * np.sqrt(len(X) - 1)
        self.assertLess(abs(back - planted) / planted, 1e-3)   # why the check matters: the bound gives it back
        for rule in (DOMINANCE, {"values": K - 1, "share": 0.5}):
            with self.subTest(rule=rule), config.temporary(MIN_CELL=K, EXPORT_DOMINANCE=rule, DECISION_THRESHOLD=0.3):
                with self.assertRaises(models.ExportDisclosureError) as ctx:
                    models.linear_export_arguments(final, X, data.schema)
                self.assertIn("troponin_max", str(ctx.exception))
                self.assertNotIn("765432", str(ctx.exception))

    def test_export_arguments_stop_when_resampling_changed_the_fitted_rows(self):
        data = heart()
        with config.temporary(MIN_CELL=K, DECISION_THRESHOLD=0.3, USE_RESAMPLING=True), \
                resampling_method("undersample"):
            final = models.fit_pipeline(models.logistic_pipeline, data.X, data.y)
            with self.assertRaises(models.ModelError) as ctx:
                models.linear_export_arguments(final, data.X, data.schema)
        self.assertIn("USE_RESAMPLING", str(ctx.exception))

    def test_export_arguments_need_a_threshold_and_a_unit_per_feature(self):
        data = heart()
        final = models.fit_pipeline(models.logistic_pipeline, data.X, data.y)
        with config.temporary(MIN_CELL=K, EXPORT_DOMINANCE=DOMINANCE):
            with self.assertRaises(config.MissingSettingError) as ctx:
                models.linear_export_arguments(final, data.X, data.schema)
            self.assertIn("DECISION_THRESHOLD", str(ctx.exception))
            with config.temporary(DECISION_THRESHOLD=0.3):
                arguments = models.linear_export_arguments(final, data.X, data.schema)
        spec = elm.export_linear_model(**arguments)
        self.assertEqual(spec["threshold"], 0.3)
        self.assertEqual(spec["units"], [entry["unit"] for entry in data.schema])
        broken = [dict(entry, unit=None) if entry["name"] == "age" else entry for entry in data.schema]
        with self.assertRaises(models.ModelError) as ctx:
            models.export_units(broken, list(data.X.columns))
        self.assertIn("age", str(ctx.exception))
        with self.assertRaises(models.ModelError) as ctx:
            models.export_units(data.schema, list(reversed(data.X.columns)))
        self.assertIn("position", str(ctx.exception))


@needs_deps
class TestScoringTests(unittest.TestCase):
    def test_predictions_are_written_inside_row_level_dir_with_only_a_count_and_checksum(self):
        ids = pd.Series(["000123", "004567", "000089", "120000"])
        risks = np.array([0.1, 0.25, 0.5, 0.9])
        with tempfile.TemporaryDirectory() as folder, config.temporary(
                OUTPUT_DIR=str(Path(folder, "outputs")), ROW_LEVEL_DIR=str(Path(folder, "rows"))):
            with self.assertRaises(config.MissingSettingError):
                models.write_test_predictions(ids, risks, "encounter_num", "risk")
            with config.temporary(TEST_PREDICTIONS_FILE="test_predictions.csv"):
                summary = models.write_test_predictions(ids, risks, "encounter_num", "risk")
            self.assertEqual(set(summary), {"rows", "checksum", "file"})
            self.assertEqual(summary["rows"], 4)
            self.assertFalse(Path(folder, "outputs", "test_predictions.csv").exists())
            text = Path(folder, "rows", "test_predictions.csv").read_text(encoding="utf-8")
            self.assertEqual(summary["checksum"], models.predictions_digest(text)["checksum"])
            self.assertIn("000123", text)   # IDs stay text with their leading zeros
            for outside in (Path(folder).parent / "outside.csv", Path(folder, "outputs", "inside.csv")):
                with self.subTest(outside.name), self.assertRaises(config.OutputPathError):
                    models.write_test_predictions(ids, risks, "encounter_num", "risk", path=str(outside))

    def test_bad_ids_and_risks_are_refused_without_echoing_them(self):
        messages = []
        for ids, risks in ((pd.Series([SENTINELS[0], SENTINELS[0]]), [0.1, 0.2]),
                           (pd.Series([SENTINELS[0], None]), [0.1, 0.2]),
                           (pd.Series(["a", "b"]), [0.1, 987654.321]),
                           (pd.Series(["a", "b"]), [SENTINELS[3], "0.1"])):
            with self.assertRaises(models.ModelError) as ctx:
                models.predictions_text(ids, risks, "id", "risk")
            messages.append(str(ctx.exception))
        everything = "\n".join(messages)
        for sentinel in SENTINELS:
            self.assertNotIn(sentinel, everything)


@needs_deps
class PrivacyTests(unittest.TestCase):
    def test_printed_objects_show_counts_not_predictions(self):
        data = heart()
        folds = stratified(data.X, data.y.to_numpy())
        result = models.cross_validate(models.logistic_pipeline, data.X, data.y, folds, keep_models=True)
        text = repr(result) + str(result) + repr(models.prepare_folds(folds, len(data.X))[0])
        for value in result.oof_risk()[:20]:
            self.assertNotIn(f"{value:.4f}", text)
        self.assertIn("400 rows", text)
        platt = models.fit_recalibration(result, data.y, method="platt")
        self.assertRegex(repr(platt), r"^Recalibration\(platt: intercept -?\d+\.\d{4}, slope \d+\.\d{4}, exportable\)$")

    def test_unexpected_errors_lose_their_text(self):
        data = heart()
        folds = stratified(data.X, data.y.to_numpy())

        def broken_factory():
            raise KeyError(SENTINELS[0])

        with self.assertRaises(so.SafeError) as ctx:
            models.cross_validate(broken_factory, data.X, data.y, folds)
        self.assertNotIn(SENTINELS[0], str(ctx.exception))
        self.assertIn("KeyError", str(ctx.exception))


@needs_deps
class HygieneTests(unittest.TestCase):
    FILES = ("models.py", "evaluate.py", "tests/test_models.py", "tests/test_evaluate.py")
    LOCAL_SETTINGS = {}   # settings a module keeps outside config.py. RESAMPLING_METHOD moved into config.

    def test_headers_follow_the_brief(self):
        root = Path(stage1.__file__).parent
        for name in self.FILES:
            text = Path(root, name).read_text(encoding="utf-8")
            with self.subTest(name):
                self.assertIn("Status: prep code written before kickoff, as inspiration. It isn't a design decision,\n"
                              "and nothing here is chosen for the team.", text)
                self.assertIn("Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,\n"
                              "numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).",
                              text)
                self.assertIn("Assumptions, unchecked until confirmed after kickoff:", text)
                self.assertIn("Open choices (settings with no default, in config.py):", text)

    def test_open_choices_in_each_header_match_the_settings_it_reads(self):
        root = Path(stage1.__file__).parent
        for name in ("models.py", "evaluate.py"):
            with self.subTest(name):
                module = {"models.py": models, "evaluate.py": ev}[name]
                listed = _header_names(module.__doc__)
                local = self.LOCAL_SETTINGS.get(name, set())
                for setting in listed - local:
                    self.assertIsNone(config.info(setting).default, setting)
                source = Path(root, name).read_text(encoding="utf-8")
                read = set(re.findall(r"config\.(?:require|get)\(\"([A-Z][A-Z0-9_]+)\"", source))
                for base in re.findall(r"track_setting\(\"([A-Z][A-Z0-9_]+)\"", source):
                    read.update({f"HEART_{base}", f"DIABETES_{base}"})
                open_read = {s for s in read if config.info(s).default is None}
                self.assertEqual(open_read | (listed & local), listed)

    def test_no_dashes_or_semicolons_in_comments_and_docstrings(self):
        root = Path(stage1.__file__).parent
        for name in self.FILES:
            path = Path(root, name)
            tree = ast.parse(path.read_text(encoding="utf-8"))
            prose = [ast.get_docstring(node, clean=False) or "" for node in ast.walk(tree)
                     if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))]
            with path.open("rb") as handle:
                prose += [t.string for t in tokenize.tokenize(handle.readline) if t.type == tokenize.COMMENT]
            for chunk in prose:
                for breaker in STYLE_BREAKERS:
                    self.assertNotIn(breaker, chunk, name)

    def test_modules_import_only_allowed_packages(self):
        allowed = {"numpy", "pandas", "sklearn", "scipy", "statsmodels", "stage1"}
        root = Path(stage1.__file__).parent
        for name in ("models.py", "evaluate.py"):
            tree = ast.parse(Path(root, name).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                         else [node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
                for module in names:
                    top = module.split(".")[0]
                    self.assertTrue(top in allowed or top in _stdlib(), f"{name} imports {module}")


def _header_names(doc):
    block = doc.split("Open choices (settings with no default, in config.py):", 1)[1]
    block = re.split(r"\n\S", block, maxsplit=1)[0]
    return set(re.findall(r"^\s+\* ([A-Z][A-Z0-9_]+):", block, flags=re.M))


def _stdlib():
    import sys
    return set(sys.stdlib_module_names) | {"__future__"}


def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


if __name__ == "__main__":
    unittest.main()
