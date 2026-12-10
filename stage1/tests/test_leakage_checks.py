"""Tests for leakage_checks.py: each stop check against a planted leak, on fake data only.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. These tests plant each leak and check that its
check stops the run, that clean data passes, and that no message shows a value or an ID.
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
import io
import re
import tokenize
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

import stage1
from stage1 import config, fake_data as fd, leakage_checks as lc, safe_output as so, splits

HAVE_SKLEARN = importlib.util.find_spec("sklearn") is not None
if HAVE_SKLEARN:   # the HDN mirror has it. The repo's app environment doesn't.
    from sklearn.base import clone
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LinearRegression, LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import FunctionTransformer, StandardScaler
    from sklearn.tree import DecisionTreeClassifier
needs_sklearn = unittest.skipUnless(HAVE_SKLEARN, "scikit-learn isn't installed in this environment")

K = 10  # a made-up minimum cell size for tests, not a recommendation
SENTINELS = ("SENTINEL_ID_4821", "SENTINEL_NOTE_7310", "987654.321")
STYLE_BREAKERS = ("—", "–", ";")  # em dash, en dash, semicolon
KEYS = [config.PARTITION_COLUMN, "encounter_num"]


def logistic_pipeline():
    return Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler()),
                     ("model", LogisticRegression(max_iter=1000))])


def capture(function, *args, **kwargs):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        result = function(*args, **kwargs)
    return result, out.getvalue()


def stop_message(test, function, *args, **kwargs):
    """Run a check that should stop, and return everything it showed."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        with test.assertRaises(lc.LeakageStop) as ctx:
            function(*args, **kwargs)
    return ctx.exception, str(ctx.exception) + "\n" + out.getvalue()


def heart_sources(dataset, lab_time="collection_time"):
    encounters = dataset.tables["encounters"][KEYS + ["presentation_time"]]
    labs = dataset.tables["labs"].merge(encounters, on=KEYS)
    vitals = dataset.tables["vitals"].merge(encounters, on=KEYS)
    return {"labs": (labs[lab_time], labs["presentation_time"]),
            "vitals": (vitals["measurement_time"], vitals["presentation_time"])}


def inside_only(sources, end_hours=6.0):
    kept = {}
    for table, (event, index) in sources.items():
        hours = (pd.to_datetime(event, format="ISO8601", utc=True)
                 - pd.to_datetime(index, format="ISO8601", utc=True)).dt.total_seconds() / 3600
        mask = ((hours >= 0) & (hours <= end_hours)).to_numpy()
        kept[table] = (event[mask], index[mask])
    return kept


class CheckTestCase(unittest.TestCase):
    def setUp(self):
        lc.clear_check_log()

    def tearDown(self):
        lc.clear_check_log()


class OverrideAndLogTests(CheckTestCase):
    def test_a_named_override_needs_a_reason_and_is_logged(self):
        schema = [{"name": "label_copy", "source_table": "labels", "source_column": "label"}]
        with config.temporary(TRACK="heart"):
            stop_message(self, lc.check_outcome_columns, schema)
            with config.temporary(STOP_CHECK_OVERRIDES={"outcome_columns": "a written reason for the test"}):
                result, printed = capture(lc.check_outcome_columns, schema)
        self.assertEqual(result.status, "overridden")
        self.assertEqual(result.override_reason, "a written reason for the test")
        self.assertIn("Overridden (outcome_columns)", printed)
        self.assertIn("a written reason for the test", printed)
        statuses = [(r.name, r.status) for r in lc.check_log()]
        self.assertEqual(statuses, [("outcome_columns", "stopped"), ("outcome_columns", "overridden")])
        table = lc.checks_table()
        self.assertTrue(so.is_aggregate(table))
        self.assertEqual(table["override_reason"].tolist(), ["", "a written reason for the test"])

    def test_overrides_must_name_real_checks_and_give_reasons(self):
        with self.assertRaises(config.SettingError):
            config.configure(STOP_CHECK_OVERRIDES={"outcome_columns": "  "})
        with config.temporary(TRACK="heart", STOP_CHECK_OVERRIDES={"outcome_colums": "typo"}):
            with self.assertRaises(lc.LeakageCheckError) as ctx:
                lc.check_outcome_columns([{"name": "age", "source_table": "encounters", "source_column": "age"}])
        self.assertIn("outcome_colums", str(ctx.exception))


class WindowCheckTests(CheckTestCase):
    @classmethod
    def setUpClass(cls):
        cls.heart = fd.make_heart(seed=11, leaks={"outside_window"})

    def heart_settings(self, **extra):
        settings = dict(TRACK="heart", WINDOW_END_INCLUSIVE=True, **fd.fake_settings("heart"))
        settings.update(extra)
        return config.temporary(**settings)

    def test_planted_heart_rows_outside_the_window_stop_the_run(self):
        planted = self.heart.planted["outside_window"]
        with self.heart_settings():
            error, shown = stop_message(self, lc.check_outside_window, heart_sources(self.heart), min_cell=1)
        table = error.result.table.set_index("table")
        self.assertEqual(table.loc["labs", "after the window"], planted["labs_after"])
        self.assertEqual(table.loc["labs", "before the window"], planted["labs_before"])
        self.assertEqual(table.loc["vitals", "before the window"], planted["vitals_before"])
        self.assertEqual(table.loc["vitals", "after the window"], 0)
        self.assertIn("labs (before the window, after the window)", shown)
        self.assertIn("after the prediction time", shown)
        self.assertIn("outside the lookback", shown)
        self.assertIn("comorbidities", shown)   # untimed tables are named as not covered

    def test_rows_inside_the_window_pass(self):
        with self.heart_settings(MIN_CELL=K):
            result, printed = capture(lc.check_outside_window, inside_only(heart_sources(self.heart)))
        self.assertEqual(result.status, "passed")
        self.assertIn("from 0 h to 6 h", printed)

    def test_the_window_end_follows_the_setting(self):
        start = pd.Series(["2031-01-01T00:00:00Z"] * 2)
        sources = {"vitals": (pd.Series(["2031-01-01T06:00:00Z", "2031-01-01T00:00:00Z"]), start)}
        with self.heart_settings():
            self.assertEqual(lc.check_outside_window(sources, show=False).status, "passed")
        with self.heart_settings(WINDOW_END_INCLUSIVE=False):
            stop_message(self, lc.check_outside_window, sources)
        with config.temporary(TRACK="heart", **fd.fake_settings("heart")):
            with self.assertRaises(config.MissingSettingError) as ctx:
                lc.check_outside_window(sources)
        self.assertIn("WINDOW_END_INCLUSIVE", str(ctx.exception))

    def test_missing_or_unparseable_times_stop_the_run(self):
        with self.heart_settings():
            _, shown = stop_message(self, lc.check_outside_window, inside_only(heart_sources(self.heart)) | {
                "labs": heart_sources(self.heart, "result_available_time")["labs"]})
        self.assertIn("no usable time", shown)
        self.assertIn("MISSING_RESULT_TIME_RULE", shown)
        with config.temporary(TRACK="heart", WINDOW_END_INCLUSIVE=True):
            with self.assertRaises(config.MissingSettingError) as ctx:
                lc.check_outside_window(heart_sources(self.heart))
        self.assertIn("HEART_TIMESTAMP_FORMAT", str(ctx.exception))

    def test_diabetes_rows_after_the_prediction_time_stop_the_run(self):
        dataset = fd.make_diabetes(seed=21, leaks={"outside_window"})
        rows = dataset.tables["numeric_variables"]
        index = pd.Series(24.0, index=rows.index)
        settings = dict(TRACK="diabetes", WINDOW_END_INCLUSIVE=True, DIABETES_LOOKBACK_HOURS=24.0,
                        DIABETES_ALLOW_NEGATIVE_TIMES=True, DIABETES_LAB_LAG_HOURS=0.0)
        with config.temporary(**settings):
            error, shown = stop_message(self, lc.check_outside_window, {"numeric_variables": (rows["time"], index)},
                                        min_cell=1)
            self.assertIn("after the window", shown)
            late = int((rows["variable"] == "lab_late_marker").sum())
            self.assertGreaterEqual(error.result.table.loc[0, "after the window"], late)
            inside = rows[(rows["time"] >= 0) & (rows["time"] <= 24)]
            result = lc.check_outside_window({"numeric_variables": (inside["time"], index[inside.index])}, show=False)
        self.assertEqual(result.status, "passed")

    def test_diabetes_negative_times_and_lab_lag(self):
        settings = dict(TRACK="diabetes", WINDOW_END_INCLUSIVE=True, DIABETES_LOOKBACK_HOURS=24.0,
                        DIABETES_LAB_LAG_HOURS=0.0)
        early = {"numeric_variables": (pd.Series([-2.0, 5.0]), pd.Series([6.0, 6.0]))}
        with config.temporary(DIABETES_ALLOW_NEGATIVE_TIMES=True, **settings):
            self.assertEqual(lc.check_outside_window(early, show=False).status, "passed")
        with config.temporary(DIABETES_ALLOW_NEGATIVE_TIMES=False, **settings):
            _, shown = stop_message(self, lc.check_outside_window, early)
        self.assertIn("before admission", shown)
        self.assertIn("DIABETES_ALLOW_NEGATIVE_TIMES", shown)
        self.assertNotIn("after the prediction time", shown)
        late = {"numeric_variables": (pd.Series([23.5, 10.0]), pd.Series([24.0, 24.0])),
                "medication_admin": (pd.Series([23.5]), pd.Series([24.0]))}
        settings["DIABETES_ALLOW_NEGATIVE_TIMES"] = True
        with config.temporary(**settings):
            self.assertEqual(lc.check_outside_window(late, show=False).status, "passed")
        settings["DIABETES_LAB_LAG_HOURS"] = 1.0
        with config.temporary(**settings):
            error, shown = stop_message(self, lc.check_outside_window, late, min_cell=1)
        self.assertIn("numeric_variables (after the window)", shown)
        self.assertNotIn("medication_admin (", shown)   # the lag applies to raw numeric values only
        settings["DIABETES_LAB_LAG_HOURS"] = None
        with config.temporary(**settings):
            with self.assertRaises(config.MissingSettingError):
                lc.check_outside_window(late)
            self.assertEqual(lc.check_outside_window({"medication_admin": late["medication_admin"]},
                                                     show=False).status, "passed")

    def test_the_lookback_applies_to_when_a_value_was_measured(self):
        early = {"numeric_variables": (pd.Series([-0.5, 10.0]), pd.Series([24.0, 24.0]))}   # measured 24.5 h before
        settings = dict(TRACK="diabetes", WINDOW_END_INCLUSIVE=True, DIABETES_LOOKBACK_HOURS=24.0,
                        DIABETES_ALLOW_NEGATIVE_TIMES=True, DIABETES_LAB_LAG_HOURS=1.0)
        with config.temporary(**settings):
            _, shown = stop_message(self, lc.check_outside_window, early, min_cell=1)
        self.assertIn("numeric_variables (before the window)", shown)   # known 23.5 h before, but measured earlier


class GroupOverlapTests(CheckTestCase):
    def test_a_patient_in_both_training_and_test_folds_stops_the_run(self):
        data = fd.make_model_data("diabetes", seed=3, leaks={"patient_overlap"})
        with config.temporary(MIN_CELL=K):
            _, shown = stop_message(self, lc.check_group_overlap, data.leaky_folds, data.groups, track="diabetes")
        self.assertIn("same patient appears in the training and test rows", shown)
        plan = splits.grouped_kfold(data.y, data.groups, n_folds=5, repeats=2, stratify=True, track="diabetes")
        result = lc.check_group_overlap(plan, data.groups, track="diabetes", show=False)
        self.assertEqual(result.status, "passed")
        pairs = list(plan.splits(0))
        self.assertEqual(lc.check_group_overlap(pairs, data.groups, track="diabetes", show=False).status, "passed")

    def test_the_stop_names_an_encounter_or_a_patient(self):
        groups = pd.Series([f"invented_{i % 4}" for i in range(20)])
        folds = [(np.arange(10), np.arange(10, 20))]   # every invented ID on both sides
        for track, expected in (("heart", "A model scored on an encounter it trained on"),
                                ("diabetes", "A model scored on a patient it trained on")):
            with self.subTest(track):
                partition = pd.Series(["train"] * 20) if track == "heart" else None
                _, shown = stop_message(self, lc.check_group_overlap, folds, groups, partition=partition, track=track)
                self.assertIn(expected, shown)

    def test_the_organizers_split_is_reported_never_stopped(self):
        """No false alarm: patients repeat across the fake train, validation, and test partitions."""
        encounters = fd.make_diabetes(seed=21).tables["encounters"]
        groups, partition = encounters["PATIENT_DK"], encounters[config.PARTITION_COLUMN]
        spread = encounters.groupby("PATIENT_DK")[config.PARTITION_COLUMN].nunique()
        self.assertGreater(int((spread > 1).sum()), 0)
        official = splits.official_split(partition)
        with config.temporary(MIN_CELL=1):
            result, printed = capture(lc.check_group_overlap, official, groups, track="diabetes")
            self.assertEqual((result.kind, result.status), ("report", "reported"))
            self.assertIn("returning patients", printed)
            self.assertEqual(result.table["partition"].tolist(), ["validation", "validation"])
            report = lc.report_partition_overlap(groups, partition, track="diabetes", show=False)
        shared = report.table.set_index(["partition", "compared_with", "unit"])["also_in_compared"]
        self.assertEqual(len(shared), 6)   # validation and test against earlier partitions, by patient and row
        self.assertGreater(shared.loc[("validation", "train", "patients")], 0)
        rows_in_cv = (partition != "test").to_numpy()
        folds = np.full(len(groups), -1)
        folds[rows_in_cv] = fd.leaky_folds(groups[rows_in_cv], n_folds=5, seed=1)
        stop_message(self, lc.check_group_overlap, folds, groups, track="diabetes")   # a team-built leak still stops

    def test_report_counts_are_suppressed_and_wait_for_min_cell(self):
        encounters = fd.make_diabetes(seed=21).tables["encounters"]
        groups, partition = encounters["PATIENT_DK"], encounters[config.PARTITION_COLUMN]
        result = lc.report_partition_overlap(groups, partition, track="diabetes", show=False)
        self.assertIsNone(result.table)
        self.assertIn("once MIN_CELL is set", result.message)
        result = lc.report_partition_overlap(groups, partition, track="diabetes", min_cell=1000, show=False)
        self.assertTrue((result.table[["also_in_compared", "not_in_compared"]] == so.SUPPRESSED).all().all())

    @needs_sklearn
    def test_heart_keys_hold_within_a_partition(self):
        data = fd.make_model_data("heart", seed=3)
        plan = splits.encounter_kfold(data.y, data.groups, data.partition, n_folds=5, repeats=1, stratify=True)
        result = lc.check_group_overlap(plan, data.groups, track="heart", show=False)
        self.assertEqual(result.status, "passed")   # reused numbers in two partitions are two encounters
        _, shown = stop_message(self, lc.check_group_overlap, list(plan.splits()), data.groups, track="heart")
        self.assertIn("pass partition", shown)   # without partition, reused numbers look like one encounter
        report = lc.report_partition_overlap(data.groups, data.partition, track="heart", show=False)
        self.assertEqual(report.status, "not applicable")


class OutcomeColumnTests(CheckTestCase):
    def test_planted_outcome_features_stop_the_run(self):
        heart = fd.make_model_data("heart", seed=3, leaks={"outcome_column"})
        with config.temporary(TRACK="heart"):
            _, shown = stop_message(self, lc.check_outcome_columns, heart.schema, heart.X)
        self.assertIn("label_copy", shown)
        diabetes = fd.make_model_data("diabetes", seed=3, leaks={"outcome_column"})
        with config.temporary(TRACK="diabetes", **fd.fake_settings("diabetes")):
            _, shown = stop_message(self, lc.check_outcome_columns, diabetes.schema, diabetes.X)
        self.assertIn("death", shown)

    def test_outcome_columns_beside_covariates_are_caught_by_column(self):
        base = fd.make_model_data("diabetes", seed=3)
        planted = [{"name": "mrp_diagnosis_a", "kind": "measured", "source_table": "encounters",
                    "source_column": "MRP_DIAGNOSIS", "level": "diagnosis_a"},
                   {"name": "window_flag", "kind": "measured", "source_table": "outcome_timeseries_8hr",
                    "source_column": "window"},
                   {"name": "discharge", "kind": "measured", "source_table": "encounters",
                    "source_column": "adt_discharge"}]
        with config.temporary(TRACK="diabetes", **fd.fake_settings("diabetes")):
            self.assertEqual(lc.check_outcome_columns(base.schema, base.X, show=False).status, "passed")
            error, shown = stop_message(self, lc.check_outcome_columns, base.schema + planted)
        self.assertEqual(error.result.table["feature"].tolist(), ["mrp_diagnosis_a", "window_flag", "discharge"])
        self.assertIn("outcome or label table", shown)

    def test_any_column_of_the_label_table_stops_the_run(self):
        schema = [{"name": "label_lag", "source_table": "Labels", "source_column": "label_time"},
                  {"name": "age", "source_table": "encounters", "source_column": "AGE"}]
        with config.temporary(TRACK="heart"):
            error, _ = stop_message(self, lc.check_outcome_columns, schema)
        self.assertEqual(error.result.table["feature"].tolist(), ["label_lag"])
        self.assertEqual(error.result.table["problem"].tolist(), ["outcome or label table"])

    def test_a_label_inside_an_input_table_is_denied_by_column(self):
        base = fd.make_model_data("diabetes", seed=3)   # age and gender come from encounters
        planted = [{"name": "label_copy", "kind": "measured", "source_table": "encounters",
                    "source_column": "Fake_Label"},
                   {"name": "died", "kind": "measured", "source_table": "encounters", "source_column": "death"}]
        settings = dict(fd.fake_settings("diabetes"), DIABETES_LABEL_TABLE="encounters")
        with config.temporary(TRACK="diabetes", **settings):
            result = lc.check_outcome_columns(base.schema, base.X, show=False)
            error, _ = stop_message(self, lc.check_outcome_columns, base.schema + planted)
        self.assertEqual(result.status, "passed")
        self.assertIn("also an input table", result.message)
        problems = dict(zip(error.result.table["feature"], error.result.table["problem"]))
        self.assertEqual(problems, {"label_copy": "outcome or label column", "died": "outcome or label column"})

    def test_label_files_and_outcome_tables_are_still_denied_whole(self):
        common = [{"name": "age", "source_table": "encounters", "source_column": "age"},
                  {"name": "window_flag", "source_table": "outcome_timeseries_8hr", "source_column": "window"},
                  {"name": "y_again", "source_table": "encounters", "source_column": "fake_label"}]
        label_file = [{"name": "label_lag", "source_table": "Fake_Labels", "source_column": "label_time"}]
        stops = {"window_flag": "outcome or label table", "y_again": "outcome or label column"}
        for table, schema, expected in (("fake_labels", label_file + common, {"label_lag": "outcome or label table",
                                                                              **stops}),
                                        ("encounters", common, stops)):
            with self.subTest(label_table=table):
                settings = dict(fd.fake_settings("diabetes"), DIABETES_LABEL_TABLE=table)
                with config.temporary(TRACK="diabetes", **settings):
                    error, _ = stop_message(self, lc.check_outcome_columns, schema)
                self.assertEqual(dict(zip(error.result.table["feature"], error.result.table["problem"])), expected)

    def test_untraceable_features_stop_the_run(self):
        base = fd.make_model_data("heart", seed=3)
        X = base.X.assign(mystery=0.0)
        schema = [dict(f) for f in base.schema]
        schema[0]["source_column"] = None
        with config.temporary(TRACK="heart"):
            error, _ = stop_message(self, lc.check_outcome_columns, schema, X)
        problems = dict(zip(error.result.table["feature"], error.result.table["problem"]))
        self.assertEqual(problems, {"mystery": "no schema entry", "age": "no source column in the schema"})

    def test_the_diabetes_label_column_must_be_known(self):
        with config.temporary(TRACK="diabetes"):
            with self.assertRaises(config.MissingSettingError) as ctx:
                lc.check_outcome_columns([{"name": "age", "source_table": "encounters", "source_column": "age"}])
        self.assertIn("DIABETES_LABEL_COLUMN", str(ctx.exception))


class LabelTermTests(CheckTestCase):
    def feature(self, level, name="feature_x"):
        return [{"name": name, "kind": "measured", "source_table": "admission_reasons",
                 "source_column": "admission_reason", "variable": None, "level": level}]

    def test_planted_label_terms_stop_the_run(self):
        heart = fd.make_model_data("heart", seed=3, leaks={"label_term"})
        with config.temporary(TRACK="heart"):
            _, shown = stop_message(self, lc.check_label_terms, heart.schema)
            self.assertIn("admission_reason_nstemi (NSTEMI)", shown)
            self.assertEqual(lc.check_label_terms(fd.make_model_data("heart", seed=3).schema, show=False).status,
                             "passed")
        diabetes = fd.make_model_data("diabetes", seed=3, leaks={"label_term"})
        with config.temporary(TRACK="diabetes", **fd.fake_settings("diabetes")):
            _, shown = stop_message(self, lc.check_label_terms, diabetes.schema)
        self.assertIn("order_fakelabel", shown)
        with config.temporary(TRACK="diabetes"):
            with self.assertRaises(config.MissingSettingError) as ctx:
                lc.check_label_terms(diabetes.schema)
        self.assertIn("DIABETES_LABEL_TERMS", str(ctx.exception))

    def test_whole_word_matching(self):
        with config.temporary(TRACK="heart"):
            for level in ("MIN", "mild", "amino acids", "stemix", "acsend", "Mimic", "heartattack"):
                self.assertEqual(lc.check_label_terms(self.feature(level), show=False).status, "passed", level)
            for level in ("non-STEMI", "MI_flag", "heart-attack", "Heart  Attack", "r/o ACS", "nstemi"):
                stop_message(self, lc.check_label_terms, self.feature(level))

    def test_concepts_and_synonyms_are_checked(self):
        with config.temporary(TRACK="heart", CONCEPTS={"chest_pain": ("chest pain", "chest pressure")}):
            self.assertEqual(lc.check_label_terms(show=False).status, "passed")
        with config.temporary(TRACK="heart", CONCEPTS={"cardiac_event": ("chest pain", "heart attack")}):
            _, shown = stop_message(self, lc.check_label_terms)
        self.assertIn("concept cardiac_event (heart attack)", shown)

    def test_history_phrases_stay_only_when_the_team_lists_them(self):
        with config.temporary(TRACK="heart"):
            _, shown = stop_message(self, lc.check_label_terms, self.feature("prior MI"))
        self.assertIn("ALLOWED_HISTORY_TERMS has no value yet", shown)
        with config.temporary(TRACK="heart", ALLOWED_HISTORY_TERMS=("prior MI", "history of MI")):
            result, printed = capture(lc.check_label_terms, self.feature("Prior  MI", name="concept_prior_mi"))
            self.assertEqual(result.status, "passed")
            self.assertIn("review_single_features", printed)
            stop_message(self, lc.check_label_terms, self.feature("prior MI, now NSTEMI"))

    def test_official_terms_hold_only_the_overviews_label(self):
        official = config.info("HEART_LABEL_TERMS").default
        for broader in ("ACS", "acute coronary syndrome"):   # these also cover unstable angina
            self.assertNotIn(broader, official)
            self.assertIn(broader, config.EXAMPLE_BROADER_LABEL_TERMS)

    def test_broader_terms_are_an_open_choice_that_a_stop_names(self):
        values = {"admission_reason": ["chest pain"] * 30 + ["ACS"] * 12 + ["syncope"] * 20}   # invented
        meta = config.info("HEART_BROADER_LABEL_TERMS")
        self.assertEqual((meta.label, meta.status, meta.default), ("[Option]", "open", None))
        note = "HEART_BROADER_LABEL_TERMS has no value yet"
        with config.temporary(TRACK="heart"):
            _, shown = stop_message(self, lc.check_label_terms, category_values=values)
            self.assertIn("category values in the data admission_reason (ACS)", shown)
            self.assertIn(note, shown)
            _, shown = stop_message(self, lc.check_label_terms, self.feature("NSTEMI"))
            self.assertNotIn(note, shown)   # only a broader term's match names the open choice
        with config.temporary(TRACK="heart", HEART_BROADER_LABEL_TERMS=()):
            self.assertEqual(lc.check_label_terms(category_values=values, show=False).status, "passed")
        with config.temporary(TRACK="heart", MIN_CELL=1, HEART_BROADER_LABEL_TERMS=("ACS", "acs")):
            error, shown = stop_message(self, lc.check_label_terms, category_values=values)
        self.assertIn("(ACS)", shown)
        self.assertNotIn(note, shown)
        self.assertEqual(error.result.table["rows"].tolist(), [12])   # a term listed twice counts once

    def test_category_values_are_counted_never_shown(self):
        reasons = fd.make_heart(seed=11, leaks={"label_term"}).tables["admission_reasons"]
        values = reasons["admission_reason"].copy()
        values.iloc[0] = f"{SENTINELS[1]} NSTEMI"
        with config.temporary(TRACK="heart", MIN_CELL=1):
            error, shown = stop_message(self, lc.check_label_terms, category_values={"admission_reason": values})
        self.assertIn("category values in the data admission_reason (NSTEMI)", shown)
        self.assertNotIn(SENTINELS[1], shown + repr(error.result.details))
        rows = error.result.table["rows"].tolist()
        self.assertEqual(rows, [int(values.str.contains("NSTEMI").sum())])
        clean = fd.make_heart(seed=11).tables
        with config.temporary(TRACK="heart"):
            result = lc.check_label_terms(category_values=clean["admission_reasons"][["admission_reason"]], show=False)
        self.assertEqual(result.status, "passed")


@needs_sklearn
class ShuffledLabelTests(CheckTestCase):
    @classmethod
    def setUpClass(cls):
        data = fd.make_model_data("heart", seed=9, n=400)
        cls.X, cls.y = data.X, data.y.to_numpy()
        cls.plan = splits.encounter_kfold(data.y, data.groups, data.partition, n_folds=5, repeats=1, stratify=True)
        cls.noise = pd.DataFrame(np.random.default_rng(config.derive_seed("test_noise")).normal(size=(400, 500)))
        cls.noise.columns = [f"noise_{i}" for i in range(500)]

    def test_a_clean_pipeline_passes_with_the_configured_tolerance(self):
        fit_predict = lc.fit_predict_from_pipeline(logistic_pipeline())
        result, printed = capture(lc.check_shuffled_labels, self.X, self.y, self.plan, fit_predict)
        self.assertEqual(result.status, "passed")
        n1 = int(self.y.sum())
        expected = config.SHUFFLED_LABEL_CHECK["sd_multiplier"] * np.sqrt((len(self.y) + 1) / (12.0 * n1 * (len(self.y) - n1)))
        self.assertAlmostEqual(result.details["tolerance"], expected, places=12)
        self.assertEqual(result.details["permutations"], config.SHUFFLED_LABEL_CHECK["permutations"])
        self.assertIn("doesn't cover timing leaks", printed)
        again = lc.check_shuffled_labels(self.X, self.y, self.plan, fit_predict, show=False)
        self.assertEqual(result.details["aurocs"], again.details["aurocs"])   # seeded from SEED

    def test_state_kept_between_folds_stops_the_run(self):
        tree = Pipeline([("impute", SimpleImputer(strategy="median")), ("model", DecisionTreeClassifier(random_state=0))])
        cache = {}

        def reuses_its_first_model(X_train, y_train, X_test):
            if "model" not in cache:
                cache["model"] = clone(tree).fit(X_train, y_train)
            return cache["model"].predict_proba(X_test)[:, 1]

        _, shown = stop_message(self, lc.check_shuffled_labels, self.X, self.y, self.plan, reuses_its_first_model,
                                permutations=1)
        self.assertIn("state kept between folds", shown)
        self.assertIn("doesn't cover timing leaks", shown)

    def test_feature_selection_on_all_rows_stops_the_run(self):
        fit_predict = lc.fit_predict_from_pipeline(logistic_pipeline())

        def top_features(X, labels):
            centred = X - X.mean()
            score = np.abs(centred.T.dot(labels - labels.mean()))
            return list(score.sort_values().index[-10:])

        def selects_on_every_row(labels):
            chosen = top_features(self.noise, labels)
            return lc.out_of_fold_scores(self.noise[chosen], labels, self.plan, fit_predict)[0]

        _, shown = stop_message(self, lc.check_shuffled_labels_procedure, selects_on_every_row, self.y)
        self.assertIn("covers every label-using step inside the procedure", shown)

        def selects_inside_each_fold(X_train, y_train, X_test):
            chosen = top_features(X_train, y_train)
            return fit_predict(X_train[chosen], y_train, X_test[chosen])

        result = lc.check_shuffled_labels(self.noise, self.y, self.plan, selects_inside_each_fold, show=False)
        self.assertEqual(result.status, "passed")

    def test_resampling_before_the_split_stops_the_run(self):
        tree = Pipeline([("impute", SimpleImputer(strategy="median")), ("model", DecisionTreeClassifier(random_state=0))])
        fit_predict = lc.fit_predict_from_pipeline(tree)

        def oversamples_then_splits(labels):
            extra = np.repeat(np.flatnonzero(labels == 1), 2)
            rows = np.r_[np.arange(len(labels)), extra]
            X, y = self.X.iloc[rows].reset_index(drop=True), labels[rows]
            plan = splits.encounter_kfold(y, [f"r{i}" for i in range(len(y))], None, n_folds=5, repeats=1,
                                          stratify=True)
            return lc.out_of_fold_scores(X, y, plan, fit_predict)[0][:len(labels)]

        stop_message(self, lc.check_shuffled_labels_procedure, oversamples_then_splits, self.y)

    def test_labels_must_be_complete_on_the_rows_used(self):
        y = self.y.astype(float)
        y[0] = np.nan
        with self.assertRaises(lc.LeakageCheckError):
            lc.check_shuffled_labels(self.X, y, self.plan, lc.fit_predict_from_pipeline(logistic_pipeline()))

    @staticmethod
    def training_rate(X_train, y_train, X_test):
        """A clean model whose scores are only its training event rate, like a model led by its intercept."""
        return np.full(len(X_test), float(np.mean(y_train)))

    def test_a_low_auroc_doesnt_stop_the_run(self):
        data = fd.make_model_data("heart", seed=9, n=400)
        y = data.y.to_numpy()
        plan = splits.encounter_kfold(data.y, data.groups, data.partition, n_folds=40, repeats=1, stratify=True)

        def folds_set_before_a_plain_shuffle(labels):
            return lc.out_of_fold_scores(data.X, labels, plan, self.training_rate)[0]

        result = capture(lc.check_shuffled_labels_procedure, folds_set_before_a_plain_shuffle, y)[0]
        self.assertEqual(result.status, "passed")
        self.assertLess(result.details["mean_null_sds"], -config.SHUFFLED_LABEL_CHECK["sd_multiplier"])
        self.assertIn("isn't a sign of a leak", result.message)
        for stratify in (True, False):
            with self.subTest(stratify=stratify):
                plan = splits.encounter_kfold(data.y, data.groups, data.partition, n_folds=40, repeats=1,
                                              stratify=stratify)
                result = capture(lc.check_shuffled_labels, data.X, y, plan, self.training_rate)[0]
                self.assertEqual(result.status, "passed")
                # Shares are whole events, so 95 events over 40 folds of 10 still lean, as the module header says.
                self.assertAlmostEqual(result.details["mean_null_sds"], -1.9, delta=0.05)

    def test_each_test_fold_gets_its_share_of_the_shuffled_events(self):
        data = fd.make_model_data("heart", seed=9, n=2000)
        for stratify in (True, False):
            with self.subTest(stratify=stratify):
                plan = splits.encounter_kfold(data.y, data.groups, data.partition, n_folds=20, repeats=1,
                                              stratify=stratify)
                result = lc.check_shuffled_labels(data.X, data.y.to_numpy(), plan, self.training_rate,
                                                  sd_multiplier=100, show=False)
                self.assertGreater(result.details["mean_null_sds"], -1)   # training event rates match across folds


@needs_sklearn
class PipelineConstructionTests(CheckTestCase):
    @classmethod
    def setUpClass(cls):
        data = fd.make_model_data("heart", seed=3, leaks={"prefit_preprocessing"})
        cls.data = data
        cls.plan = splits.encounter_kfold(data.y, data.groups, data.partition, n_folds=5, repeats=1, stratify=True)

    def test_unfitted_pipelines_pass_and_prefitted_ones_stop(self):
        self.assertEqual(lc.check_unfitted_pipeline(logistic_pipeline(), show=False).status, "passed")
        _, shown = stop_message(self, lc.check_unfitted_pipeline, self.data.prefitted_pipeline)
        self.assertIn("impute, scale, model", shown)
        _, shown = stop_message(self, lc.check_unfitted_pipeline, LogisticRegression())
        self.assertIn("not a scikit-learn Pipeline", shown)

    def test_one_prefitted_step_is_enough_to_stop(self):
        X = self.data.X.to_numpy(dtype=float)
        pipe = logistic_pipeline()
        pipe.steps[1] = ("scale", StandardScaler().fit(np.nan_to_num(X)))   # the pipeline itself looks unfitted
        _, shown = stop_message(self, lc.check_unfitted_pipeline, pipe)
        self.assertIn("already fitted: scale", shown)
        nested = Pipeline([("prepare", Pipeline([("impute", SimpleImputer().fit(X)), ("scale", StandardScaler())])),
                           ("model", LogisticRegression())])
        _, shown = stop_message(self, lc.check_unfitted_pipeline, nested)
        self.assertIn("prepare__impute", shown)
        calibrated = Pipeline([("model", CalibratedClassifierCV(
            LogisticRegression(max_iter=1000).fit(np.nan_to_num(X), self.data.y), cv="prefit"))])
        stop_message(self, lc.check_unfitted_pipeline, calibrated)

    def test_stateless_steps_are_not_mistaken_for_fitted_ones(self):
        pipe = Pipeline([("log", FunctionTransformer(np.log1p)), ("impute", SimpleImputer()), ("model", LogisticRegression())])
        self.assertEqual(lc.check_unfitted_pipeline(pipe, show=False).status, "passed")

    def test_each_fold_fits_its_own_clone(self):
        pipe = logistic_pipeline()
        models = []
        fit_predict = lc.fit_predict_from_pipeline(pipe)

        def recording(X_train, y_train, X_test):
            scores = fit_predict(X_train, y_train, X_test)
            models.append(scores)
            return scores

        lc.out_of_fold_scores(self.data.X, self.data.y, self.plan, recording)
        self.assertEqual(len(models), 5)
        self.assertEqual(lc.check_unfitted_pipeline(pipe, show=False).status, "passed")   # still unfitted

    def test_changing_held_out_rows_leaves_the_folds_fit_unchanged(self):
        pipe = logistic_pipeline()
        fitted = []

        def recording(X_train, y_train, X_test):
            model = clone(pipe).fit(X_train, y_train)
            fitted.append(model)
            return model.predict_proba(X_test)[:, 1]

        lc.out_of_fold_scores(self.data.X, self.data.y, self.plan, recording)
        before, fitted[:] = list(fitted), []
        _, held_out = next(self.plan.splits())
        changed = self.data.X.copy()
        changed.iloc[held_out] = changed.iloc[held_out] * 3.0 + 100.0
        lc.out_of_fold_scores(changed, self.data.y, self.plan, recording)

        def parameters(model):
            steps = model.named_steps
            return [steps["impute"].statistics_, steps["scale"].mean_, steps["scale"].scale_,
                    steps["model"].coef_, steps["model"].intercept_]

        for a, b in zip(parameters(before[0]), parameters(fitted[0])):
            np.testing.assert_array_equal(a, b)   # fold 1 never saw its held-out rows
        self.assertFalse(all(np.array_equal(a, b) for a, b in zip(parameters(before[1]), parameters(fitted[1]))))

    def test_held_out_rows_used_in_fitting_stop_the_run(self):
        fit_predict = lc.fit_predict_from_pipeline(logistic_pipeline())
        result = lc.check_held_out_isolation(fit_predict, self.data.X, self.data.y, self.plan, show=False)
        self.assertEqual(result.status, "passed")

        def fits_on_train_and_test(X_train, y_train, X_test):
            both = pd.concat([X_train, X_test])
            impute = SimpleImputer(strategy="median").fit(both)
            scale = StandardScaler().fit(impute.transform(both))
            model = LogisticRegression(max_iter=1000).fit(scale.transform(impute.transform(X_train)), y_train)
            return model.predict_proba(scale.transform(impute.transform(X_test)))[:, 1]

        _, shown = stop_message(self, lc.check_held_out_isolation, fits_on_train_and_test, self.data.X,
                                self.data.y, self.plan)
        self.assertIn("uses held-out rows when it fits", shown)
        rng = np.random.default_rng(0)
        with self.assertRaises(lc.LeakageCheckError):
            lc.check_held_out_isolation(lambda a, b, c: rng.random(len(c)), self.data.X, self.data.y, self.plan)

    def test_linear_probability_models_score_with_predict(self):
        pipe = Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler()),
                         ("model", LinearRegression())])
        scores = lc.out_of_fold_scores(self.data.X, self.data.y, self.plan, lc.fit_predict_from_pipeline(pipe))
        self.assertTrue(np.isfinite(scores).all())


@needs_sklearn
class ReviewFlagTests(CheckTestCase):
    @classmethod
    def setUpClass(cls):
        cls.clean = fd.make_model_data("heart", seed=3, n=400)
        cls.leaky = fd.make_model_data("heart", seed=3, n=400, leaks={"label_proxy", "outcome_column", "site_shortcut"})

    def setUp(self):
        super().setUp()
        self.fit_predict = lc.fit_predict_from_pipeline(logistic_pipeline())

    def plan(self, data):
        return splits.encounter_kfold(data.y, data.groups, data.partition, n_folds=5, repeats=1, stratify=True)

    def test_single_feature_screen_flags_planted_proxies(self):
        with config.temporary(MIN_CELL=K, SINGLE_FEATURE_AUROC_FLAG=0.9):
            clean = lc.review_single_features(self.clean.X, self.clean.y, schema=self.clean.schema, show=False)
            result, printed = capture(lc.review_single_features, self.leaky.X, self.leaky.y, schema=self.leaky.schema)
        added = set(result.details["flagged"]) - set(clean.details["flagged"])
        self.assertEqual(added, {"label_copy", "proxy_marker_last"})
        self.assertTrue(set(clean.details["flagged"]) <= {"troponin_max", "troponin_change"})   # expected strong
        self.assertIn("Troponin, for example", printed)
        table = result.table.set_index("feature")
        self.assertEqual(table.loc["proxy_marker_last", "flagged"], "yes")
        expected = roc_auc_score(self.leaky.y, self.leaky.X["proxy_marker_last"])
        self.assertAlmostEqual(table.loc["proxy_marker_last", "max_auroc"], round(max(expected, 1 - expected), 3))

    def test_missingness_is_screened_on_its_own(self):
        y = self.clean.y.to_numpy()
        X = pd.DataFrame({"tested_when_sick": np.where(y == 1, 1.0, np.where(np.arange(len(y)) % 5 == 0, 1.0, np.nan))})
        result = lc.review_single_features(X, y, threshold=0.75, min_cell=K, show=False)
        row = result.table.iloc[0]
        self.assertEqual(row["flagged"], "yes")   # no event is missing a value, so the number stays hidden
        self.assertEqual(row["missing_indicator_max_auroc"], so.SUPPRESSED)
        self.assertEqual(row["max_auroc"], 0.5)   # every value is the same, so only missingness separates
        noisy = np.where(np.arange(len(y)) % 7 == 0, np.nan, X["tested_when_sick"].fillna(1.0))
        shown = lc.review_single_features(X.assign(tested_when_sick=noisy), y, threshold=0.75, min_cell=K,
                                          show=False).table.iloc[0]
        self.assertEqual(shown["flagged"], "no")
        self.assertIsInstance(shown["missing_indicator_max_auroc"], float)

    def test_small_groups_are_not_screened_and_the_threshold_is_open(self):
        y = self.clean.y.to_numpy()
        X = pd.DataFrame({"rare": np.where(np.arange(len(y)) < 8, 1.0, np.nan), "text": ["a"] * len(y),
                          "flag": y == 1})
        result = lc.review_single_features(X, y, threshold=0.9, min_cell=K, show=False)
        self.assertEqual(result.table["flagged"].tolist(), ["not screened (small group)", "not screened (not numeric)",
                                                            "yes"])
        self.assertEqual(result.table.loc[0, "rows_with_value"], so.SUPPRESSED)
        with config.temporary(MIN_CELL=K):
            with self.assertRaises(config.MissingSettingError) as ctx:
                lc.review_single_features(X, y)
        self.assertIn("SINGLE_FEATURE_AUROC_FLAG", str(ctx.exception))

    def test_hospital_only_screen_flags_a_site_shortcut_for_heart_only(self):
        with config.temporary(TRACK="heart", HOSPITAL_ONLY_AUROC_FLAG=0.65, **fd.fake_settings("heart")):
            flagged = lc.review_hospital_only(self.leaky.hospital, self.leaky.y, self.plan(self.leaky),
                                              self.fit_predict, show=False)
            clean = lc.review_hospital_only(self.clean.hospital, self.clean.y, self.plan(self.clean),
                                            self.fit_predict, show=False)
            with self.assertRaises(lc.LeakageCheckError):
                lc.review_hospital_only(self.clean.hospital, self.clean.y,
                                        splits.leave_one_hospital_out(self.clean.hospital), self.fit_predict)
        self.assertEqual(flagged.status, "flagged")
        self.assertEqual(clean.status, "not flagged")
        with config.temporary(TRACK="heart"):
            with self.assertRaises(config.MissingSettingError):
                lc.review_hospital_only(self.clean.hospital, self.clean.y, self.plan(self.clean), self.fit_predict)
        with config.temporary(TRACK="diabetes"):
            result = lc.review_hospital_only(None, self.clean.y, self.plan(self.clean), self.fit_predict, show=False)
        self.assertEqual(result.status, "not applicable")

    def test_process_ablation_compares_three_feature_sets(self):
        schema = [dict(f) for f in self.clean.schema]
        X = self.clean.X.assign(modality_ct=(self.clean.y.to_numpy() == 1) * 1.0)
        schema.append({"name": "modality_ct", "kind": "measured", "source_table": "imaging",
                       "source_column": "modality", "variable": None, "level": "ct", "note_fillable": False})
        with config.temporary(TRACK="heart"):
            result, printed = capture(lc.review_process_ablation, X, self.clean.y, schema, self.plan(self.clean),
                                      self.fit_predict)
        self.assertEqual(result.table["feature_set"].tolist(), ["care process only", "patient state only",
                                                                "all features"])
        self.assertEqual(sorted(result.details["care_process"]), ["imaging_count", "lab_count", "modality_ct"])
        self.assertEqual(result.table["features"].tolist(), [3, 9, 12])
        self.assertIn("team decision", printed)


class AurocTests(unittest.TestCase):
    def test_rank_auroc_and_null_sd(self):
        self.assertEqual(lc.auroc([0, 0, 1, 1], [0.1, 0.4, 0.35, 0.8]), 0.75)
        self.assertEqual(lc.auroc([0, 1, 0, 1], [1, 1, 1, 1]), 0.5)
        self.assertAlmostEqual(lc.null_auroc_sd(95, 305), np.sqrt(401 / (12.0 * 95 * 305)))
        with self.assertRaises(lc.LeakageCheckError):
            lc.auroc([1, 1], [0.2, 0.3])

    @needs_sklearn
    def test_matches_scikit_learn_with_ties(self):
        rng = np.random.default_rng(config.derive_seed("test_auroc"))
        for _ in range(20):
            y = (rng.random(200) < 0.3).astype(int)
            scores = rng.integers(0, 6, size=200).astype(float)
            self.assertAlmostEqual(lc.auroc(y, scores), roc_auc_score(y, scores), places=12)


class SentinelTests(CheckTestCase):
    """No check prints a value, an ID, or category text, whether it passes, stops, or fails."""

    def test_no_sentinel_reaches_any_output(self):
        rng = np.random.default_rng(config.derive_seed("test_leakage_sentinels"))
        n = 300
        groups = pd.Series([f"{SENTINELS[0]}_{g:03d}" for g in rng.integers(0, 120, size=n)])
        partition = pd.Series(np.where(np.arange(n) < 240, "train", "validation"))
        y = (rng.random(n) < 0.3).astype(int)
        values = pd.Series(np.where(rng.random(n) < 0.2, f"{SENTINELS[1]} NSTEMI", "chest pain"))
        shown = []
        with config.temporary(MIN_CELL=K, TRACK="diabetes", **fd.fake_settings("diabetes")):
            plan = splits.grouped_kfold(y, groups, partition=partition, n_folds=5, repeats=1, stratify=True)
            shown.append(capture(lc.check_group_overlap, plan, groups)[1])
            shown.append(capture(lc.report_partition_overlap, groups, partition)[1])
            shown.append(stop_message(self, lc.check_group_overlap, fd.leaky_folds(groups, seed=2), groups)[1])
        with config.temporary(MIN_CELL=K, TRACK="heart"):
            error, text = stop_message(self, lc.check_label_terms, category_values={"admission_reason": values})
            shown += [text, repr(error.result.details), error.result.table.to_string()]
            features = pd.DataFrame({"extreme": np.where(np.arange(n) < 2, 987654.321, rng.normal(size=n))})
            shown.append(capture(lc.review_single_features, features, y, threshold=0.9)[1])
            for bad in ([f"{SENTINELS[0]}"] * n, np.full(n, 5)):
                with self.assertRaises(config.Stage1Error) as ctx:
                    lc.review_single_features(features, bad, threshold=0.9)
                shown.append(str(ctx.exception))
        with config.temporary(TRACK="heart", WINDOW_END_INCLUSIVE=True, MIN_CELL=K, **fd.fake_settings("heart")):
            times = pd.Series([SENTINELS[0]] + ["2031-01-01T01:00:00Z"] * 20)
            error, text = stop_message(self, lc.check_outside_window,
                                       {"labs": (times, pd.Series(["2031-01-01T00:00:00Z"] * 21))})
            shown += [text, error.result.table.to_string()]
        if HAVE_SKLEARN:
            def failing(X_train, y_train, X_test):
                raise ValueError(f"could not convert {SENTINELS[0]} near {SENTINELS[2]}")

            with self.assertRaises(so.SafeError) as ctx:
                lc.out_of_fold_scores(features, y, plan, failing)
            shown.append(str(ctx.exception))
        shown.append(lc.checks_table().to_string())
        everything = "\n".join(shown)
        for sentinel in SENTINELS:
            self.assertNotIn(sentinel, everything)


class HygieneTests(unittest.TestCase):
    FILES = ("splits.py", "leakage_checks.py", "tests/test_splits.py", "tests/test_leakage_checks.py")

    def test_headers_follow_the_brief(self):
        root = Path(stage1.__file__).parent
        for name in self.FILES:
            text = ast.get_docstring(ast.parse(Path(root, name).read_text(encoding="utf-8")), clean=False)
            self.assertIn("Status: prep code written before kickoff, as inspiration. It isn't a design decision,\n"
                          "and nothing here is chosen for the team.", text, name)
            self.assertIn("Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,\n"
                          "numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).",
                          text, name)
            self.assertIn("Assumptions, unchecked until confirmed after kickoff:", text, name)
            self.assertIn("Open choices (settings with no default, in config.py):", text, name)

    def test_listed_open_choices_are_settings_that_start_empty(self):
        open_now = {entry.split("[")[0] for entry in config.open_entries(track=None)}
        for module in (splits, lc):
            block = module.__doc__.split("Open choices (settings with no default, in config.py):", 1)[1]
            block = re.split(r"\n\S", block, maxsplit=1)[0]
            listed = set(re.findall(r"^\s+\* ([A-Z][A-Z0-9_]+):", block, flags=re.M))
            self.assertTrue(listed, module.__name__)
            self.assertEqual(listed - open_now, set(), module.__name__)

    def test_no_dashes_or_semicolons_in_comments_docstrings_or_messages(self):
        root = Path(stage1.__file__).parent
        for name in self.FILES:
            path = Path(root, name)
            tree = ast.parse(path.read_text(encoding="utf-8"))
            prose = [ast.get_docstring(node, clean=False) or "" for node in ast.walk(tree)
                     if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))]
            if not name.startswith("tests/"):
                prose += [node.value for node in ast.walk(tree)
                          if isinstance(node, ast.Constant) and isinstance(node.value, str)]
            with path.open("rb") as handle:
                prose += [t.string for t in tokenize.tokenize(handle.readline) if t.type == tokenize.COMMENT]
            for chunk in prose:
                for breaker in STYLE_BREAKERS:
                    self.assertNotIn(breaker, chunk, f"{name}: {chunk[:60]}")


if __name__ == "__main__":
    unittest.main()
