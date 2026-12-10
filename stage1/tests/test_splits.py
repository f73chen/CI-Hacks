"""Tests for splits.py, on fake data only.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. These tests check that folds keep groups
together, repeat from SEED, keep partition labels, and never show IDs or membership.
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

import contextlib
import importlib.util
import io
import unittest

import numpy as np
import pandas as pd

from stage1 import config, fake_data as fd, safe_output as so, splits

HAVE_SKLEARN = importlib.util.find_spec("sklearn") is not None
needs_sklearn = unittest.skipUnless(HAVE_SKLEARN, "scikit-learn isn't installed in this environment")
K = 10  # a made-up minimum cell size for tests, not a recommendation
SENTINEL_ID = "SENTINEL_ID_4821"


def capture(function, *args, **kwargs):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        result = function(*args, **kwargs)
    return result, out.getvalue()


def fold_sets(plan, repeat):
    return {frozenset(test.tolist()) for _, test in plan.splits(repeat)}


def pinned_cells(cells, known_sums):
    """The cells whose count follows from known sums alone, by linear algebra.

    known_sums: sets of cells whose total a reader knows, such as every fold's test rows,
    which models.CVResult.fold_table() prints. A cell is pinned when its own count is a
    combination of those totals.
    """
    cells = list(cells)
    rows = [[1.0 if cell in group else 0.0 for cell in cells] for group in known_sums if group & set(cells)]
    if not cells or not rows:
        return []
    matrix = np.array(rows)
    rank = np.linalg.matrix_rank(matrix)
    return [cell for j, cell in enumerate(cells)
            if np.linalg.matrix_rank(np.vstack([matrix, np.eye(len(cells))[j]])) == rank]


def invented_fold_plan(seed, n_train=300, n_validation=100, validation_rate=0.12, n_folds=5):
    """A fold plan over invented rows with few validation events, so some (fold, partition) cells are small."""
    rng = np.random.default_rng(seed)
    n = n_train + n_validation
    partition = np.array(["train"] * n_train + ["validation"] * n_validation, dtype=object)
    y = np.concatenate([rng.random(n_train) < 0.25, rng.random(n_validation) < validation_rate]).astype(int)
    fold_of = np.empty(n, dtype=int)
    fold_of[rng.permutation(n)] = np.arange(n) % n_folds
    pairs = tuple((np.flatnonzero(fold_of != f), np.flatnonzero(fold_of == f)) for f in range(n_folds))
    plan = splits.FoldPlan("invented", n, (pairs,), tuple(f"fold {f + 1}" for f in range(n_folds)), True,
                           partition=partition)
    return plan, y, fold_of, partition


class FoldInvariantMixin:
    def assert_groups_stay_together(self, plan, keys, rows=None):
        expected = np.arange(plan.n_rows) if rows is None else np.flatnonzero(rows)
        for r in range(plan.n_repeats):
            tested = []
            for train, test in plan.splits(r):
                self.assertEqual(len(np.intersect1d(train, test)), 0)
                self.assertEqual(len(np.intersect1d(keys[train], keys[test])), 0)   # no group on both sides
                self.assertEqual(sorted(np.r_[train, test].tolist()), expected.tolist())
                tested.extend(test.tolist())
            self.assertEqual(sorted(tested), expected.tolist())   # each row tested once per repeat


class GroupedKFoldTests(FoldInvariantMixin, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = fd.make_model_data("diabetes", seed=3, n=600)
        cls.keys = splits.group_keys(cls.data.groups, track="diabetes")

    def plan(self, **kwargs):
        options = {"n_folds": 5, "repeats": 3, "stratify": True, "track": "diabetes"}
        options.update(kwargs)
        return splits.grouped_kfold(self.data.y, self.data.groups, **options)

    def test_no_patient_spans_folds_and_every_row_is_tested_once(self):
        self.assertGreater(int(self.data.groups.duplicated().sum()), 0)   # the fake data has repeat patients
        plan = self.plan()
        self.assertEqual((plan.n_repeats, plan.n_folds), (3, 5))
        self.assertTrue(plan.team_built)
        self.assert_groups_stay_together(plan, self.keys)

    def test_repeats_differ_and_the_seed_makes_them_repeat(self):
        plan = self.plan()
        self.assertNotEqual(fold_sets(plan, 0), fold_sets(plan, 1))
        self.assertNotEqual(fold_sets(plan, 1), fold_sets(plan, 2))
        again = self.plan()
        for r in range(3):
            self.assertEqual(fold_sets(plan, r), fold_sets(again, r))
        with config.temporary(SEED=config.SEED + 1):
            other = self.plan()
        self.assertNotEqual(fold_sets(plan, 0), fold_sets(other, 0))

    def test_stratified_folds_balance_rows_within_each_outcome_group(self):
        plan = self.plan()
        y = self.data.y.to_numpy()
        codes, _ = pd.factorize(self.keys)
        sizes = np.bincount(codes)
        has_event = np.bincount(codes, weights=y) > 0
        for r in range(plan.n_repeats):
            folds = plan.test_folds(r)
            for stratum in (True, False):
                rows = has_event[codes] == stratum
                loads = np.bincount(folds[rows], minlength=plan.n_folds)
                self.assertLessEqual(loads.max() - loads.min(), sizes[has_event == stratum].max())
            events = np.bincount(folds, weights=y, minlength=plan.n_folds)
            self.assertLess(events.max() - events.min(), 0.5 * events.mean())

    def test_random_group_shapes_keep_the_invariants(self):
        rng = np.random.default_rng(config.derive_seed("test_splits_random_shapes"))
        for case in range(40):
            n_groups = int(rng.integers(6, 60))
            groups = np.repeat([f"p{g}" for g in range(n_groups)], rng.integers(1, 6, size=n_groups))
            y = (rng.random(len(groups)) < 0.3).astype(int)
            k = int(rng.integers(2, 6))
            plan = splits.grouped_kfold(y, groups, n_folds=k, repeats=2, stratify=bool(case % 2),
                                        span_partitions=True)
            self.assert_groups_stay_together(plan, splits.group_keys(groups, span_partitions=True))
            sizes = pd.Series(groups).value_counts()
            for r in range(2):
                loads = np.bincount(plan.test_folds(r), minlength=k)
                self.assertLessEqual(loads.max() - loads.min(), 2 * sizes.max())

    def test_rows_limit_the_plan_and_others_never_take_part(self):
        rows = (self.data.partition == "train").to_numpy()
        plan = self.plan(rows=rows, partition=self.data.partition)
        self.assert_groups_stay_together(plan, self.keys, rows)
        self.assertFalse(plan.rows()[~rows].any())

    def test_unstratified_folds_need_no_labels(self):
        plan = splits.grouped_kfold(None, self.data.groups, n_folds=4, repeats=1, stratify=False, track="diabetes")
        self.assert_groups_stay_together(plan, self.keys)
        with self.assertRaises(splits.SplitError):
            splits.grouped_kfold(None, self.data.groups, n_folds=4, repeats=1, stratify=True, track="diabetes")

    def test_settings_fill_what_isnt_given(self):
        with self.assertRaises(config.MissingSettingError) as ctx:
            splits.grouped_kfold(self.data.y, self.data.groups, track="diabetes")
        self.assertIn("CV_STRATIFY", str(ctx.exception))
        with config.temporary(CV_FOLDS=4, CV_REPEATS=2, CV_STRATIFY=False):
            plan = splits.grouped_kfold(self.data.y, self.data.groups, track="diabetes")
        self.assertEqual((plan.n_repeats, plan.n_folds), (2, 4))

    def test_bad_inputs_raise_without_values(self):
        y = self.data.y.to_numpy().astype(object)
        y[5] = SENTINEL_ID
        groups = self.data.groups.copy()
        attempts = [
            lambda: splits.grouped_kfold(y, self.data.groups, n_folds=5, repeats=1, stratify=True, track="diabetes"),
            lambda: splits.grouped_kfold(self.data.y.astype(float).where(self.data.y.index != 3), groups, n_folds=5,
                                         repeats=1, stratify=True, track="diabetes"),
            lambda: splits.grouped_kfold([0, 1, 0], ["a", "b", SENTINEL_ID], n_folds=5, repeats=1, stratify=False,
                                         span_partitions=True),
            lambda: splits.grouped_kfold([0, 1], ["a", None], n_folds=2, repeats=1, stratify=False,
                                         span_partitions=True),
            lambda: splits.grouped_kfold(self.data.y, groups, n_folds=1, repeats=1, stratify=False, track="diabetes"),
        ]
        for attempt in attempts:
            with self.assertRaises(splits.SplitError) as ctx:
                attempt()
            self.assertNotIn(SENTINEL_ID, str(ctx.exception))

    def test_folds_are_read_only(self):
        plan = self.plan(repeats=1)
        train, test = next(plan.splits())
        with self.assertRaises(ValueError):
            test[0] = 0


@needs_sklearn
class EncounterKFoldTests(FoldInvariantMixin, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = fd.make_model_data("heart", seed=3, n=400)

    def test_repeated_stratified_folds_by_encounter(self):
        data = self.data
        plan = splits.encounter_kfold(data.y, data.groups, data.partition, n_folds=5, repeats=2, stratify=True)
        keys = splits.group_keys(data.groups, data.partition, track="heart")
        self.assert_groups_stay_together(plan, keys)
        self.assertNotEqual(fold_sets(plan, 0), fold_sets(plan, 1))
        y = data.y.to_numpy()
        for r in range(2):
            events = np.bincount(plan.test_folds(r), weights=y, minlength=5)
            self.assertLessEqual(events.max() - events.min(), 1)   # stratified on the label

    def test_the_same_number_in_two_partitions_is_two_encounters(self):
        data = self.data
        spread = pd.DataFrame({"g": data.groups, "p": data.partition}).groupby("g")["p"].nunique()
        self.assertGreater(int((spread > 1).sum()), 0)   # the fake data reuses some numbers
        keys = splits.group_keys(data.groups, data.partition, track="heart")
        self.assertEqual(len(np.unique(keys)), len(keys))   # every row its own encounter
        plan = splits.encounter_kfold(data.y, data.groups, data.partition, n_folds=5, repeats=1, stratify=False)
        self.assertEqual(plan.n_folds, 5)
        with self.assertRaises(splits.SplitError) as ctx:
            splits.encounter_kfold(data.y, data.groups, None, n_folds=5, repeats=1, stratify=False)
        self.assertIn("pass partition", str(ctx.exception))

    def test_a_plan_works_as_scikit_learns_cv(self):
        from sklearn.linear_model import LogisticRegression
        from sklearn.model_selection import cross_val_predict, cross_val_score

        data = self.data
        X = data.X[["age", "heart_rate_mean", "lab_count"]]
        plan = splits.encounter_kfold(data.y, data.groups, data.partition, n_folds=4, repeats=2, stratify=True)
        self.assertEqual(len(list(plan)), 8)
        self.assertEqual(len(cross_val_score(LogisticRegression(max_iter=1000), X, data.y, cv=plan)), 8)
        one = list(plan.splits(1))
        risks = cross_val_predict(LogisticRegression(max_iter=1000), X, data.y, cv=one, method="predict_proba")
        self.assertEqual(risks.shape, (len(X), 2))

    def test_several_rows_for_one_encounter_are_refused(self):
        data = self.data
        groups = data.groups.copy()
        groups.iloc[1] = groups.iloc[0]
        partition = data.partition.copy()
        partition.iloc[1] = partition.iloc[0]
        with self.assertRaises(splits.SplitError) as ctx:
            splits.encounter_kfold(data.y, groups, partition, n_folds=5, repeats=1, stratify=True)
        self.assertIn("grouped_kfold", str(ctx.exception))

    def test_stratified_folds_need_enough_of_each_class(self):
        y = np.r_[np.ones(3), np.zeros(40)].astype(int)
        with self.assertRaises(splits.SplitError):
            splits.encounter_kfold(y, [f"{i:04d}" for i in range(43)], None, n_folds=5, repeats=1, stratify=True)


@needs_sklearn
class LeaveOneHospitalOutTests(unittest.TestCase):
    def test_each_fold_holds_out_one_hospital(self):
        data = fd.make_model_data("heart", seed=4, n=300)
        hospital = data.hospital.to_numpy()
        plan = splits.leave_one_hospital_out(hospital, partition=data.partition)
        self.assertEqual(plan.fold_labels, tuple(f"hospital {h}" for h in range(1, 6)))
        for (train, test), label in zip(plan.splits(), plan.fold_labels):
            held = set(hospital[test])
            self.assertEqual(held, {int(label.split()[1])})
            self.assertFalse(held & set(hospital[train]))
            self.assertEqual(len(train) + len(test), len(hospital))

    def test_float_hospital_codes_and_rows(self):
        hospital = np.array([1.0, 2.0, 2.0, 3.0, 1.0, 3.0])
        plan = splits.leave_one_hospital_out(hospital, rows=np.array([0, 1, 2, 4]))
        self.assertEqual(plan.fold_labels, ("hospital 1", "hospital 2"))
        self.assertFalse(plan.rows()[[3, 5]].any())

    def test_needs_two_hospitals_and_no_missing_values(self):
        with self.assertRaises(splits.SplitError):
            splits.leave_one_hospital_out([1, 1, 1])
        with self.assertRaises(splits.SplitError):
            splits.leave_one_hospital_out([1, 2, None])


class OfficialSplitTests(unittest.TestCase):
    def test_partitions_as_given(self):
        partition = np.array(["train", "validation", "test", "train", "validation"])
        plan = splits.official_split(partition)
        (train, test), = list(plan.splits())
        self.assertEqual(train.tolist(), [0, 3])
        self.assertEqual(test.tolist(), [1, 4])
        self.assertFalse(plan.team_built)
        self.assertEqual(plan.fold_labels, ("validation",))
        self.assertIn("the organizers' split", repr(plan))
        plan = splits.official_split(partition, fit_on=("train", "validation"), evaluate_on="test")
        self.assertEqual(next(plan.splits())[1].tolist(), [2])

    def test_bad_requests_raise(self):
        partition = np.array(["train", "validation"])
        for attempt in (lambda: splits.official_split(partition, evaluate_on="train"),
                        lambda: splits.official_split(partition, evaluate_on="valid"),
                        lambda: splits.official_split(np.array(["train", "train"])),
                        lambda: splits.official_split(np.array(["train", SENTINEL_ID]))):
            with self.assertRaises(splits.SplitError) as ctx:
                attempt()
            self.assertNotIn(SENTINEL_ID, str(ctx.exception))


class CvFoldsTests(FoldInvariantMixin, unittest.TestCase):
    def test_cv_rows_follow_the_validation_setting(self):
        partition = np.array(["train", "validation", "test", "train"])
        with self.assertRaises(config.MissingSettingError) as ctx:
            splits.cv_rows(partition)
        self.assertIn("FOLD_VALIDATION_INTO_CV", str(ctx.exception))
        self.assertEqual(splits.cv_rows(partition, False).tolist(), [True, False, False, True])
        with config.temporary(FOLD_VALIDATION_INTO_CV=True):
            self.assertEqual(splits.cv_rows(partition).tolist(), [True, True, False, True])

    def test_diabetes_folds_group_patients_and_keep_partition_labels(self):
        data = fd.make_model_data("diabetes", seed=5, n=500)
        groups = data.groups.to_numpy()
        partition = data.partition.to_numpy().copy()
        y = data.y.to_numpy().astype(float)
        partition[:20] = "test"   # test rows have no labels and must stay out
        y[:20] = np.nan
        with config.temporary(TRACK="diabetes", CV_FOLDS=5, CV_REPEATS=2, CV_STRATIFY=True,
                              FOLD_VALIDATION_INTO_CV=True):
            plan = splits.cv_folds(y, groups, partition)
        self.assertEqual(plan.name, "grouped_kfold")
        rows = partition != "test"
        self.assert_groups_stay_together(plan, splits.group_keys(groups, track="diabetes"), rows)
        self.assertEqual(plan.partition.tolist(), partition.tolist())
        with config.temporary(MIN_CELL=K):
            table = plan.summary(y)
        self.assertTrue(so.is_aggregate(table))
        self.assertIn("partition", table.columns)
        with config.temporary(TRACK="diabetes", CV_STRATIFY=True, FOLD_VALIDATION_INTO_CV=False):
            plan = splits.cv_folds(y, groups, partition)
        self.assertFalse(plan.rows()[partition == "validation"].any())

    @needs_sklearn
    def test_heart_folds_are_by_encounter_and_pool_partitions_safely(self):
        data = fd.make_model_data("heart", seed=6, n=400)
        with config.temporary(TRACK="heart", CV_STRATIFY=True, FOLD_VALIDATION_INTO_CV=True):
            plan = splits.cv_folds(data.y, data.groups, data.partition)
        self.assertEqual(plan.name, "encounter_kfold")
        self.assertEqual(plan.track, "heart")
        self.assert_groups_stay_together(plan, splits.group_keys(data.groups, data.partition, track="heart"))


class SummaryAndPrivacyTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(config.derive_seed("test_splits_summary"))
        self.groups = np.array([f"{SENTINEL_ID}_{g:03d}" for g in rng.integers(0, 150, size=400)])
        self.y = (rng.random(400) < 0.25).astype(int)
        self.partition = np.where(rng.random(400) < 0.8, "train", "validation")

    def test_summary_shows_sizes_and_events_with_suppression(self):
        plan = splits.grouped_kfold(self.y, self.groups, partition=self.partition, n_folds=5, repeats=2,
                                    stratify=True, span_partitions=True)
        table = plan.summary(self.y, min_cell=K)
        self.assertTrue(so.is_aggregate(table))
        self.assertEqual(list(table.columns), ["repeat", "fold", "partition", "n", "events", "non_events"])
        for r in (1, 2):
            part = table[table["repeat"] == r]
            visible = part[~part["fold"].astype(str).str.contains("suppressed")]
            self.assertTrue((visible["events"] >= K).all() and (visible["non_events"] >= K).all())
            shown = [v for v in part["n"] if v != so.SUPPRESSED]
            self.assertLessEqual(sum(shown), 400)
        plain = plan.summary(min_cell=K)
        self.assertNotIn("events", plain.columns)
        with self.assertRaises(config.MissingSettingError):
            plan.summary(self.y)   # MIN_CELL is still open

    def test_summary_by_partition_leaves_no_cell_that_fold_totals_pin_down(self):
        # Cell 10 prints every fold's test rows and events, and other checks print each partition's totals.
        plan, y, fold_of, partition = invented_fold_plan(seed=3)
        events = pd.crosstab(fold_of, partition, values=y, aggfunc="sum")
        self.assertTrue((events["validation"] < K).any())   # some (fold, partition) cell is small, so it hides
        table = plan.summary(y, min_cell=K)
        cells = {(f"fold {f + 1}", p) for f in range(plan.n_folds) for p in ("train", "validation")}
        shown = {(row["fold"], row["partition"]) for _, row in table.iterrows()} & cells
        hidden = cells - shown
        known = [{c for c in hidden if c[0] == fold} for fold in plan.fold_labels]
        known += [{c for c in hidden if c[1] == name} for name in ("train", "validation")]
        known.append(set(hidden))   # the merged row, or the total minus what shows
        self.assertEqual(pinned_cells(sorted(hidden), known), [])

    def test_summary_keeps_the_split_by_partition_when_nothing_hides(self):
        plan, y, _, _ = invented_fold_plan(seed=4, n_train=600, n_validation=600, validation_rate=0.3, n_folds=3)
        table = plan.summary(y, min_cell=K)
        self.assertEqual(set(table["partition"]), {"train", "validation"})
        self.assertEqual(len(table), 6)
        hidden = plan.summary(y, min_cell=60)   # a made-up larger cell size hides some cells
        self.assertEqual(list(hidden["partition"]), [splits.SPLIT_HIDDEN] * 3)   # each fold whole, none hidden
        self.assertEqual(int(hidden["n"].sum()), plan.n_rows)

    def test_nothing_shown_holds_ids_or_membership(self):
        plan = splits.grouped_kfold(self.y, self.groups, partition=self.partition, n_folds=5, repeats=1,
                                    stratify=False, span_partitions=True)
        _, printed = capture(so.print_table, plan.summary(self.y, min_cell=K))
        shown = printed + repr(plan) + str(plan)
        self.assertNotIn(SENTINEL_ID, shown)
        self.assertNotIn("array", repr(plan))


if __name__ == "__main__":
    unittest.main()
