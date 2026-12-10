"""Tests for features.py, on fake data only.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. These tests check the summaries, unit
conversion, fixed-level categories, the concept flagger, the schema, and that no output
prints values.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * None beyond those in the modules under test.

Open choices (settings with no default, in config.py):
  * None. Tests fill open settings with made-up values through config.temporary(). The
    variables, units, concepts, and columns in heart_team() and diabetes_team() are test
    inputs, not suggestions.

Run from the repo root:
    ~/.venvs/hdn-mirror/bin/python -m unittest discover -s stage1/tests -t .
The flagger and unit converter tests also run in the repo's app environment, since the
Stage 2 app could reuse that code.
"""
from __future__ import annotations

import contextlib
import importlib.util
import inspect
import io
import json
import math
import types
import unittest
import warnings

import numpy as np
import pandas as pd

from stage1 import config, fake_data as fd, features as f, safe_output as so, windows as w
from stage1.tests.test_windows import diabetes_choices, heart_choices, include

HAVE_SKLEARN = importlib.util.find_spec("sklearn") is not None
needs_sklearn = unittest.skipUnless(HAVE_SKLEARN, "scikit-learn isn't installed in this environment")
K = 10  # a made-up minimum cell size for tests, not a recommendation
PART = config.PARTITION_COLUMN
SENTINELS = ("SENTINEL_ID_4821", "SENTINEL_NOTE_7310", "SENTINEL_UNIT_5517", "987654.321")
HEART_VARIABLES = ["troponin I hs", "troponin T hs", "creatinine", "glucose", "heart_rate", "temperature"]
HEART_TARGETS = {"troponin I hs": "ng/L", "troponin T hs": "ng/L", "creatinine": "umol/L", "glucose": "mmol/L",
                 "heart_rate": "beats/min", "temperature": "C"}
CONCEPTS = {"chest pain": ("chest discomfort",), "sweating": ("diaphoresis",), "nausea": ()}
HEART_STATIC = {"encounters": ("age", "sex", "income_quintile")}
DIABETES_STATIC = {"encounters": ("age", "gender")}


def capture(function, *args, **kwargs):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        result = function(*args, **kwargs)
    return result, out.getvalue()


def heart_team(**overrides):
    """Made-up feature choices for fake heart data, on top of heart_choices(). Test inputs only."""
    values = heart_choices(HEART_FEATURE_VARIABLES=HEART_VARIABLES, ADD_MISSING_INDICATORS=True,
                           ADD_TIME_SINCE_LAST=True, CONVERT_UNITS=True, TARGET_UNITS=HEART_TARGETS,
                           CONCEPTS=CONCEPTS, NEGATION_CUES=config.EXAMPLE_NEGATION_CUES)
    values.update(overrides)
    return values


def diabetes_team(**overrides):
    """Made-up feature choices for fake diabetes data, on top of diabetes_choices(). Test inputs only."""
    values = diabetes_choices(DIABETES_FEATURE_VARIABLES=["lab_glucose", "lab_creatinine", "vital_pulse"],
                              ADD_MISSING_INDICATORS=False, ADD_TIME_SINCE_LAST=False, CONVERT_UNITS=False)
    values.update(overrides)
    return values


def build_heart(data, static=HEART_STATIC, **settings):
    with config.temporary(**heart_team(**settings)):
        windowed = w.window_tables(data.tables, track="heart")
        return windowed, f.build_features(windowed, labels=data.tables["labels"], static_columns=static)


def auroc(y, score):
    """Rank-based AUROC with numpy and pandas only, so these tests run without scikit-learn."""
    y, s = np.asarray(y, dtype=int), np.asarray(score, dtype=float)
    keep = np.isfinite(s)
    y, s = y[keep], s[keep]
    ranks = pd.Series(s).rank().to_numpy()
    n1, n0 = y.sum(), len(y) - y.sum()
    return (ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def names_used(obj):
    """Every global name a function or class uses, nested code included."""
    names, stack = set(), []
    if inspect.isclass(obj):
        stack += [m.__code__ for m in vars(obj).values() if isinstance(m, types.FunctionType)]
    else:
        stack.append(obj.__code__)
    while stack:
        code = stack.pop()
        names.update(code.co_names)
        stack += [c for c in code.co_consts if isinstance(c, types.CodeType)]
    return names


class SummaryTests(unittest.TestCase):
    def test_summaries_match_hand_computed_values(self):
        rows = [(0, 0.0, 1.0), (0, 1.0, 3.0), (0, 3.0, 2.0),   # point 0: three values
                (1, 2.0, 7.0),                                 # point 1: one value
                (2, 4.0, 1.0), (2, 4.0, 5.0)]                  # point 2: two values at one time
        p, t, v = (np.array(c) for c in zip(*rows))
        out = f.summarize(p, ["a"] * len(rows), v, t, 4, ["a"], stats=config.get("SUMMARY_STATS"),
                          end_hours=np.full(4, 6.0), missing_indicators=True, hours_since_last=True)

        def row(stat):
            return [None if math.isnan(x) else round(x, 12) for x in out[("a", stat)]]

        self.assertEqual(row("first"), [1.0, 7.0, 1.0, None])
        self.assertEqual(row("last"), [2.0, 7.0, 5.0, None])
        self.assertEqual(row("min"), [1.0, 7.0, 1.0, None])
        self.assertEqual(row("max"), [3.0, 7.0, 5.0, None])
        self.assertEqual(row("mean"), [2.0, 7.0, 3.0, None])
        self.assertEqual(row("count"), [3.0, 1.0, 2.0, 0.0])
        self.assertEqual(row("change"), [1.0, None, None, None])
        self.assertEqual(row("slope"), [round(3 / 14, 12), None, None, None])
        self.assertEqual(row("missing"), [0.0, 0.0, 0.0, 1.0])
        self.assertEqual(row("hours_since_last"), [3.0, 4.0, 2.0, None])

    def test_summaries_match_a_slow_reference_on_random_data(self):
        rng = np.random.default_rng(7)
        n, n_points, names = 3000, 200, ["a", "b", "c"]
        p = rng.integers(0, n_points, n)
        var = rng.choice(names, n)
        t = np.round(rng.uniform(0, 6, n), 2)
        v = rng.normal(10, 3, n)
        v[rng.random(n) < 0.05] = np.nan
        out = f.summarize(p, var, v, t, n_points, names, stats=config.get("SUMMARY_STATS"))
        frame = pd.DataFrame({"p": p, "var": var, "t": t, "v": v}).dropna()
        for (point, name), group in frame.groupby(["p", "var"]):
            group = group.sort_values("t", kind="mergesort")
            values, times = group["v"].to_numpy(), group["t"].to_numpy()
            spread = len(values) >= 2 and times.max() > times.min()
            expected = {"first": values[0], "last": values[-1], "min": values.min(), "max": values.max(),
                        "mean": values.mean(), "count": len(values),
                        "change": values[-1] - values[0] if spread else np.nan,
                        "slope": np.polyfit(times, values, 1)[0] if spread else np.nan}
            for stat, value in expected.items():
                got = out[(name, stat)][point]
                if np.isnan(value):
                    self.assertTrue(np.isnan(got), (stat, point, name))
                else:
                    self.assertAlmostEqual(got, value, places=9, msg=(stat, point, name))

    def test_ties_keep_file_order_and_unknown_variables_are_skipped(self):
        out = f.summarize([0, 0, 0, 0], ["a", "a", "a", "z"], [5.0, 9.0, 1.0, 100.0], [1.0, 1.0, 2.0, 1.5], 1,
                          ["a"], stats=("first", "last", "count"))
        self.assertEqual((out[("a", "first")][0], out[("a", "last")][0], out[("a", "count")][0]), (5.0, 1.0, 3.0))
        self.assertNotIn(("z", "first"), out)

    def test_bad_input_errors_hide_the_values(self):
        with self.assertRaises(so.SafeError) as ctx:
            f.summarize([0], ["a"], [SENTINELS[0]], [1.0], 1, ["a"], stats=("first",))
        self.assertNotIn(SENTINELS[0], str(ctx.exception))
        self.assertIn("summarize windows", str(ctx.exception))

    def test_no_groupby_apply_anywhere(self):
        source = inspect.getsource(f)
        self.assertNotIn(".apply(", source)
        self.assertNotIn(".transform(", source)


class UnitTests(unittest.TestCase):
    UNIT_MAP = {("creatinine", "mg/dL", "umol/L"): (88.4, 0.0), ("temperature", "F", "C"): (5 / 9, -160 / 9)}

    def test_conversion_factors_in_plain_python(self):
        self.assertEqual(f.conversion_factors("creatinine", "umol/L", "umol/L", {}), (1.0, 0.0))
        self.assertEqual(f.conversion_factors("creatinine", "mg/dL", "umol/L", self.UNIT_MAP), (88.4, 0.0))
        self.assertAlmostEqual(f.convert_value(98.6, "temperature", "F", "C", self.UNIT_MAP), 37.0)
        self.assertIsNone(f.convert_value(None, "temperature", "F", "C", self.UNIT_MAP))
        self.assertTrue(math.isnan(f.convert_value(float("nan"), "temperature", "F", "C", self.UNIT_MAP)))
        with self.assertRaises(f.UnitError) as ctx:
            f.conversion_factors("glucose", SENTINELS[2], "mmol/L", self.UNIT_MAP)
        self.assertIn("glucose", str(ctx.exception))
        self.assertNotIn(SENTINELS[2], str(ctx.exception))
        with self.assertRaises(f.UnitError):
            f.conversion_factors("x", "a", "b", {("x", "a", "b"): (0.0, 1.0)})
        with config.temporary(UNIT_MAP=self.UNIT_MAP):
            self.assertEqual(f.conversion_factors("creatinine", "mg/dL", "umol/L"), (88.4, 0.0))
        with self.assertRaises(f.UnitError) as ctx:
            f.convert_value(SENTINELS[3] + " text", "creatinine", "mg/dL", "umol/L", self.UNIT_MAP)
        self.assertNotIn(SENTINELS[3], str(ctx.exception))

    def test_plain_python_parts_use_no_numpy_or_pandas(self):
        for obj in (f.conversion_factors, f.convert_value, f.ConceptMatcher, f.flag_concepts, f.flag_notes,
                    f.concept_rules, f._phrase):
            self.assertFalse(names_used(obj) & {"np", "pd", "numpy", "pandas"}, obj.__name__)

    def test_convert_values_stops_or_drops_without_echoing_units(self):
        variables = ["creatinine", "creatinine", "creatinine", "glucose"]
        units = ["mg/dL", "umol/L", SENTINELS[2], "mmol/L"]
        targets = {"creatinine": "umol/L", "glucose": "mmol/L"}
        with self.assertRaises(f.UnitError) as ctx:
            f.convert_values(variables, units, [1.0, 90.0, 5.0, 6.0], targets, self.UNIT_MAP)
        self.assertIn("creatinine", str(ctx.exception))
        self.assertNotIn(SENTINELS[2], str(ctx.exception))
        values, kept, counts = f.convert_values(variables, units, [1.0, 90.0, 5.0, 6.0], targets, self.UNIT_MAP,
                                                on_unmapped="drop")
        self.assertEqual(list(kept), [True, True, False, True])
        self.assertAlmostEqual(values[0], 88.4)
        self.assertEqual(counts["creatinine"], {"as_is": 1, "converted": 1, "unmapped": 1})

    def test_build_converts_mixed_units_into_the_targets(self):
        data = fd.make_heart(seed=11)
        windowed, fs = build_heart(data)
        report = fs.report["variables"]
        labs = windowed.tables["labs"]
        self.assertEqual(report["creatinine"]["converted"], int(((labs["test_name"] == "creatinine")
                                                                 & (labs["unit"] == "mg/dL")).sum()))
        self.assertGreater(report["temperature"]["converted"], 0)
        by_hospital = pd.DataFrame({"h": fs.hospital, "c": fs.X["creatinine_first"]}).groupby("h")["c"].median()
        self.assertLess(by_hospital.max() / by_hospital.min(), 1.3)   # mg/dL would be about 88 times smaller
        units = {feat["name"]: feat["unit"] for feat in fs.schema}
        self.assertEqual(units["creatinine_mean"], "umol/L")
        self.assertEqual(units["creatinine_slope"], "umol/L/hour")
        self.assertEqual(units["creatinine_count"], "count")

    def test_missing_target_or_unit_entry_stops_and_drop_counts(self):
        data = fd.make_heart(seed=11, sizes={"train": 80, "validation": 20, "test": 20})
        targets = {k: v for k, v in HEART_TARGETS.items() if k != "glucose"}
        with self.assertRaises(f.UnitError) as ctx:
            build_heart(data, TARGET_UNITS=targets)
        self.assertIn("TARGET_UNITS has no unit entry for glucose", str(ctx.exception))
        unit_map = {k: v for k, v in fd.fake_settings("heart")["UNIT_MAP"].items() if k[0] != "glucose"}
        with self.assertRaises(f.UnitError) as ctx:
            build_heart(data, UNIT_MAP=unit_map)
        self.assertIn("glucose", str(ctx.exception))
        self.assertNotIn("mg/dL", str(ctx.exception))
        with config.temporary(**heart_team(UNIT_MAP=unit_map)):
            windowed = w.window_tables(data.tables, track="heart")
            fs = f.build_features(windowed, static_columns=HEART_STATIC, on_unmapped_unit="drop")
        self.assertGreater(fs.report["variables"]["glucose"]["unmapped_unit"], 0)
        self.assertIsNone(fs.y)

    def test_without_conversion_each_variable_needs_one_unit(self):
        data = fd.make_heart(seed=11, sizes={"train": 80, "validation": 20, "test": 20})
        with self.assertRaises(f.UnitError) as ctx:
            build_heart(data, CONVERT_UNITS=False)
        self.assertIn("creatinine", str(ctx.exception))
        _, fs = build_heart(data, CONVERT_UNITS=False, HEART_FEATURE_VARIABLES=["heart_rate"])
        units = {feat["name"]: feat["unit"] for feat in fs.schema}
        self.assertEqual(units["heart_rate_max"], "beats/min")


class CategoryTests(unittest.TestCase):
    def test_encode_levels_rules(self):
        values = pd.Series(["a", "b", "zzz", np.nan, "a", " "])
        owners = np.array([0, 0, 1, 2, 3, 4])
        matrix, counts = f.encode_levels(values, ("a", "b"), owners, 6, one_row=True)
        expected = [[1, 1], [0, 0], [np.nan, np.nan], [1, 0], [np.nan, np.nan], [np.nan, np.nan]]
        np.testing.assert_array_equal(matrix, np.array(expected, dtype=float))
        self.assertEqual(counts, {"in_levels": 3, "outside_levels": 1, "missing": 2})
        many, _ = f.encode_levels(values, ("a", "b"), owners, 6, one_row=False)
        self.assertEqual(many[5].tolist(), [0.0, 0.0])
        numbers, _ = f.encode_levels(pd.Series([1.0, 2.0, np.nan]), (1, 2, 3), np.arange(3), 3)
        self.assertEqual(numbers[0].tolist(), [1.0, 0.0, 0.0])
        with self.assertRaises(f.FeatureError):
            f.encode_levels(values, ("a", "a"), owners, 6)

    def test_levels_come_from_config_not_from_the_data(self):
        data = fd.make_heart(seed=11, sizes={"train": 80, "validation": 20, "test": 20})
        _, everything = build_heart(data)
        test_only = fd.FakeDataset("heart", {name: frame[frame[PART] == "test"].reset_index(drop=True)
                                             for name, frame in data.tables.items() if name != "labels"},
                                   {}, {})
        test_only.tables["labels"] = data.tables["labels"]
        _, tested = build_heart(test_only)
        self.assertEqual(list(everything.X.columns), list(tested.X.columns))
        self.assertEqual([x["name"] for x in everything.schema], [x["name"] for x in tested.schema])
        self.assertTrue(tested.y.isna().all())

    def test_label_term_levels_reach_the_schema(self):
        data = fd.make_heart(seed=11, sizes={"train": 80, "validation": 20, "test": 20}, leaks=("label_term",))
        _, plain = build_heart(data)
        self.assertGreater(plain.report["categories"]["admission_reasons.admission_reason"]["outside_levels"], 0)
        self.assertFalse(any(x["level"] == "NSTEMI" for x in plain.schema))
        levels = dict(fd.fake_settings("heart")["HEART_CATEGORY_LEVELS"])
        levels["admission_reason"] = tuple(levels["admission_reason"]) + ("NSTEMI",)
        _, leaky = build_heart(data, HEART_CATEGORY_LEVELS=levels)
        entry = next(x for x in leaky.schema if x["level"] == "NSTEMI")
        self.assertEqual((entry["source_table"], entry["source_column"]), ("admission_reasons", "admission_reason"))

    def test_outcome_columns_keep_their_source_in_the_schema(self):
        heart = fd.make_heart(seed=11, sizes={"train": 80, "validation": 20, "test": 20}, leaks=("outcome_column",))
        _, fs = build_heart(heart, static={"encounters": ("age", "label")})
        sources = {x["source_column"] for x in fs.schema}
        self.assertTrue(sources & set(config.get("HEART_OUTCOME_COLUMNS")))
        diabetes = fd.make_diabetes(seed=3, sizes={"train": 60, "validation": 20, "test": 20})
        with config.temporary(**diabetes_team()):
            windowed = w.window_tables(diabetes.tables, track="diabetes")
            fs = f.build_features(windowed, static_columns={"encounters": ("age", "death")})
        self.assertIn("death", {x["source_column"] for x in fs.schema})


class ConceptTests(unittest.TestCase):
    CUES = ("no", "not", "denies", "negative for")

    def flag(self, text, concepts=None):
        return f.flag_concepts(text, concepts or {"chest pain": ("chest discomfort",), "nausea": (), "mi": ()},
                               self.CUES)

    def test_present_absent_and_not_mentioned(self):
        self.assertEqual(self.flag("Presents with chest pain."),
                         {"chest pain": f.PRESENT, "nausea": f.NOT_MENTIONED, "mi": f.NOT_MENTIONED})
        self.assertEqual(self.flag("Denies chest pain or nausea.")["nausea"], f.ABSENT)
        self.assertEqual(self.flag("No chest discomfort.")["chest pain"], f.ABSENT)
        self.assertEqual(self.flag("Negative for nausea.")["nausea"], f.ABSENT)

    def test_cues_reach_only_later_words_in_the_same_sentence(self):
        states = self.flag("Chest pain, no nausea.")
        self.assertEqual((states["chest pain"], states["nausea"]), (f.PRESENT, f.ABSENT))
        self.assertEqual(self.flag("No fever. Chest pain since morning.")["chest pain"], f.PRESENT)
        self.assertEqual(self.flag("No fever; chest pain since morning.")["chest pain"], f.PRESENT)
        self.assertEqual(self.flag("No fever\nchest pain since morning")["chest pain"], f.PRESENT)
        self.assertEqual(self.flag("No chest pain at rest. Chest pain on exertion.")["chest pain"], f.PRESENT)
        self.assertEqual(self.flag("No fever but chest pain.")["chest pain"], f.ABSENT)   # a known limit

    def test_whole_words_case_and_spacing(self):
        self.assertEqual(self.flag("Mild symptoms, I know nothing more.")["mi"], f.NOT_MENTIONED)
        self.assertEqual(self.flag("Nothing suggests nausea.")["nausea"], f.PRESENT)   # "nothing" isn't "no"
        self.assertEqual(self.flag("CHEST   PAIN reported.")["chest pain"], f.PRESENT)
        self.assertEqual(self.flag("chest-pain reported.")["chest pain"], f.PRESENT)
        self.assertEqual(self.flag("Old MI.")["mi"], f.PRESENT)

    def test_settings_validation_and_rules_export(self):
        with self.assertRaises(config.MissingSettingError):
            f.flag_concepts("text")                                   # CONCEPTS is empty
        with config.temporary(CONCEPTS={"nausea": ()}):
            with self.assertRaises(config.MissingSettingError):
                f.flag_concepts("text")                               # NEGATION_CUES has no value
        with self.assertRaises(f.FeatureError):
            f.flag_concepts("text", {"x": (" - ",)}, self.CUES)       # a term with no words
        with self.assertRaises(f.FeatureError) as ctx:
            f.flag_concepts(12345, {"x": ()}, self.CUES)
        self.assertNotIn("12345", str(ctx.exception))
        rules = f.concept_rules({"chest pain": ("chest discomfort",)}, self.CUES)
        self.assertEqual(json.loads(json.dumps(rules))["concepts"], {"chest pain": ["chest discomfort"]})
        self.assertEqual(f.flag_notes(["No nausea.", None, "  "], {"nausea": ()}, self.CUES),
                         [{"nausea": f.ABSENT}, None, None])

    def test_concepts_become_features(self):
        data = fd.make_heart(seed=11, sizes={"train": 80, "validation": 20, "test": 20})
        _, fs = build_heart(data)
        present, absent = fs.X["note_nausea_present"], fs.X["note_nausea_absent"]
        has_note = present.notna()
        self.assertTrue((has_note == absent.notna()).all())
        self.assertFalse(((present == 1) & (absent == 1)).any())
        self.assertEqual(int((~has_note).sum()), fs.report["concepts"]["nausea"]["no_note"])
        entry = next(x for x in fs.schema if x["name"] == "note_nausea_absent")
        self.assertEqual((entry["kind"], entry["level"], entry["source_column"]),
                         ("note_concept", "nausea", "complaint_text"))
        self.assertEqual(fs.concept_rules["negation_cues"], list(config.EXAMPLE_NEGATION_CUES))


class BuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.heart = fd.make_heart(seed=11, leaks=("outside_window",))
        cls.windowed, cls.fs = build_heart(cls.heart)

    def test_every_missing_setting_is_named_in_one_error(self):
        with config.temporary(**heart_choices()):
            windowed = w.window_tables(self.heart.tables, track="heart")
        with self.assertRaises(config.MissingSettingError) as ctx:
            f.build_features(windowed)
        text = str(ctx.exception)
        for name in ("HEART_FEATURE_VARIABLES", "ADD_MISSING_INDICATORS", "ADD_TIME_SINCE_LAST", "CONVERT_UNITS",
                     "CONCEPTS", "NEGATION_CUES", "HEART_STATIC_COLUMNS['encounters']"):
            self.assertIn(name, text)

    def test_schema_matches_the_matrix(self):
        fs = self.fs
        self.assertEqual([x["name"] for x in fs.schema], list(fs.X.columns))
        for position, entry in enumerate(fs.schema):
            self.assertEqual(tuple(entry), config.FEATURE_SCHEMA_FIELDS)
            self.assertEqual(entry["position"], position)
            self.assertIn(entry["kind"], config.FEATURE_KINDS)
            self.assertIsInstance(entry["note_fillable"], bool)
            self.assertLessEqual(len(entry["name"]), f.MAX_NAME)
        self.assertEqual(len(set(fs.X.columns)), fs.X.shape[1])
        self.assertTrue(all(pd.api.types.is_float_dtype(t) for t in fs.X.dtypes))
        by_name = {x["name"]: x for x in fs.schema}
        for name in ("troponin_i_hs_count", "troponin_i_hs_missing", "troponin_i_hs_hours_since_last",
                     "modality_ct", "imaging_count", "ecg_count"):
            self.assertEqual(by_name[name]["kind"], "care_process", name)
            self.assertFalse(by_name[name]["note_fillable"], name)
        for name in ("troponin_i_hs_max", "troponin_i_hs_last", "age", "sex_f", "st_segment_elevation"):
            self.assertEqual(by_name[name]["kind"], "measured", name)
            self.assertTrue(by_name[name]["note_fillable"], name)
        self.assertFalse(by_name["troponin_i_hs_slope"]["note_fillable"])
        self.assertEqual(by_name["troponin_i_hs_max"]["source_column"], "value")
        self.assertEqual(by_name["troponin_i_hs_hours_since_last"]["source_column"], "result_available_time")
        self.assertEqual(json.loads(json.dumps(fs.schema)), fs.schema)

    def test_static_columns_come_from_config_unless_passed(self):
        with config.temporary(**heart_team(HEART_STATIC_COLUMNS={"encounters": ("age",)})):
            windowed = w.window_tables(self.heart.tables, track="heart")
            from_config = f.build_features(windowed)
            passed = f.build_features(windowed, static_columns={"encounters": ("sex",)})
        self.assertIn("age", from_config.X.columns)
        self.assertNotIn("sex_f", from_config.X.columns)
        self.assertIn("sex_f", passed.X.columns)
        self.assertNotIn("age", passed.X.columns)

    def test_empty_features_are_listed_and_dropped_with_their_schema_entries(self):
        fs = f.drop_features(self.fs, [])
        training = (fs.partition == "train").to_numpy()
        fs.X.loc[training, "age"] = np.nan
        self.assertIn("age", f.empty_features(fs, mask=training))
        self.assertNotIn("age", f.empty_features(fs))
        dropped = f.drop_features(fs, ["age", "sex_f"])
        self.assertEqual([x["name"] for x in dropped.schema], list(dropped.X.columns))
        self.assertEqual([x["position"] for x in dropped.schema], list(range(dropped.X.shape[1])))
        self.assertEqual(dropped.X.shape[1], fs.X.shape[1] - 2)
        self.assertEqual(len(fs.schema), fs.X.shape[1])   # the original is unchanged
        with self.assertRaises(f.FeatureError):
            f.drop_features(fs, ["no_such_feature"])

    def test_fields_match_fake_model_data(self):
        for name in ("X", "y", "groups", "partition", "hospital", "schema"):
            self.assertTrue(hasattr(self.fs, name), name)
        rows = len(self.heart.tables["encounters"])
        for series in (self.fs.y, self.fs.groups, self.fs.partition, self.fs.hospital):
            self.assertEqual(len(series), rows)
        self.assertEqual(self.fs.groups.name, "encounter_num")

    def test_rows_cover_every_partition_and_labels_align(self):
        fs = self.fs
        self.assertEqual(set(fs.partition), set(config.PARTITIONS))
        self.assertTrue(fs.y[fs.partition == "test"].isna().all())
        self.assertFalse(fs.y[fs.partition != "test"].isna().any())
        labels = self.heart.tables["labels"]
        merged = fs.rows.assign(y=fs.y).merge(labels, on=[PART, "encounter_num"])
        self.assertEqual(len(merged), len(labels))
        self.assertTrue((merged["y"] == merged["label"]).all())
        hospitals = self.heart.tables["encounters"]["hospital_num"].to_numpy()
        self.assertTrue((fs.hospital.to_numpy() == hospitals).all())

    def test_outside_window_rows_never_reach_features(self):
        fs, labs = self.fs, self.heart.tables["labs"]
        self.assertGreater(labs["value"].max(), 4000)   # the planted rows exist in the raw table
        self.assertLess(np.nanmax(fs.X["troponin_i_hs_max"]), 4000)
        self.assertLess(np.nanmax(fs.X["troponin_t_hs_max"]), 4000)
        self.assertLessEqual(np.nanmax(fs.X["troponin_i_hs_hours_since_last"]), 6.0)
        self.assertGreaterEqual(np.nanmin(fs.X["troponin_i_hs_hours_since_last"]), 0.0)

    def test_signal_survives_the_pipeline(self):
        fs = self.fs
        labelled = fs.y.notna().to_numpy()
        y = fs.y[labelled].astype(int)
        self.assertGreater(auroc(y, fs.X.loc[labelled, "troponin_i_hs_max"]), 0.8)
        self.assertGreater(auroc(y, fs.X.loc[labelled, "st_segment_elevation"]), 0.6)

    def test_static_columns_are_checked(self):
        for columns in (("encounter_num",), ("presentation_time",), ("no_such_column",), ("sex_text",)):
            data = self.heart
            tables = dict(data.tables, encounters=data.tables["encounters"].assign(sex_text="F"))
            with config.temporary(**heart_team()):
                windowed = w.window_tables(tables, track="heart")
                with self.assertRaises(f.FeatureError, msg=str(columns)):
                    f.build_features(windowed, static_columns={"encounters": columns})
        with config.temporary(**heart_team()):
            with self.assertRaises(f.FeatureError) as ctx:
                f.build_features(self.windowed, static_columns={"encounter": ("age",)})   # a typo
        self.assertIn("encounter", str(ctx.exception))

    def test_repr_subset_and_rare_features(self):
        fs = self.fs
        self.assertNotIn(fs.groups.iloc[0], repr(fs))
        train = fs.subset(fs.partition == "train")
        self.assertEqual(len(train.X), int((fs.partition == "train").sum()))
        self.assertEqual(list(train.X.columns), list(fs.X.columns))
        with self.assertRaises(f.FeatureError):
            fs.subset([True, False])
        with config.temporary(MIN_CELL=K):
            rare = f.rare_features(fs, fs.partition == "train")
        self.assertIn("rhythm_other", set(fs.X.columns))
        counts = fs.X.loc[(fs.partition == "train").to_numpy()].notna().sum()
        for name in rare:
            values = fs.X.loc[(fs.partition == "train").to_numpy(), name].dropna()
            small = len(values) < K or (values.isin([0, 1]).all() and min((values == 1).sum(), (values == 0).sum()) < K)
            self.assertTrue(small, name)
        self.assertGreater(counts["age"], K)
        self.assertNotIn("age", rare)

    def test_features_repeat_exactly(self):
        _, again = build_heart(self.heart)
        pd.testing.assert_frame_equal(self.fs.X, again.X)
        self.assertEqual(self.fs.schema, again.schema)


class ReferenceLevelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.fs = build_heart(fd.make_heart(seed=11))

    def test_one_level_per_one_row_category_is_dropped(self):
        fs = self.fs
        dropped = f.drop_reference_levels(fs)
        self.assertEqual(set(fs.X.columns) - set(dropped.X.columns),
                         {"sex_f", "income_quintile_1", "rhythm_sinus", "st_segment_normal", "t_wave_normal",
                          "q_wave_absent", "affected_region_none", "conduction_abnormality_none"})
        self.assertEqual([x["name"] for x in dropped.schema], list(dropped.X.columns))
        self.assertEqual([x["position"] for x in dropped.schema], list(range(dropped.X.shape[1])))
        known = fs.X["sex_f"].notna()
        self.assertTrue((fs.X.loc[known, "sex_f"] + fs.X.loc[known, "sex_m"] == 1).all())   # collinear as built
        self.assertIn("comorbidity_hypertension", dropped.X.columns)   # many-row categories keep every level
        self.assertIn("sex_f", fs.X.columns)                           # the original is unchanged

    @needs_sklearn
    def test_an_unpenalized_linear_model_is_stable_without_the_reference_columns(self):
        from sklearn.impute import SimpleImputer
        from sklearn.linear_model import LinearRegression
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import StandardScaler

        dropped = f.drop_reference_levels(self.fs)
        names = [x["name"] for x in dropped.schema if x["variable"] is None and x["kind"] != "note_concept"]
        labelled = dropped.y.notna().to_numpy()
        pipeline = Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler()),
                             ("model", LinearRegression())])
        pipeline.fit(dropped.X.loc[labelled, names], dropped.y[labelled])
        self.assertLess(np.abs(pipeline.named_steps["model"].coef_).max(), 10.0)


class DiabetesBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = fd.make_diabetes(seed=21, leaks=("outside_window", "label_proxy"))
        with config.temporary(**diabetes_team()):
            cls.windowed = w.window_tables(cls.data.tables, track="diabetes")
            cls.fs = f.build_features(cls.windowed, labels=cls.data.tables["fake_labels"],
                                      static_columns=DIABETES_STATIC)

    def test_one_row_per_point_with_patient_groups(self):
        fs, encounters = self.fs, self.data.tables["encounters"]
        self.assertEqual(len(fs.X), 2 * len(encounters))
        self.assertEqual(fs.groups.name, "PATIENT_DK")
        self.assertIsNone(fs.hospital)
        first, second = fs.X.iloc[0::2].reset_index(drop=True), fs.X.iloc[1::2].reset_index(drop=True)
        pd.testing.assert_series_equal(first["age"], second["age"])   # static values repeat per point
        self.assertFalse(first["lab_glucose_count"].equals(second["lab_glucose_count"]))
        self.assertEqual(list(fs.rows.columns), [PART, "ENCOUNTER_NUM", "point", "index_hours"])
        self.assertTrue(fs.y[fs.partition == "test"].isna().all())

    def test_units_come_from_the_source_units_setting(self):
        units = {x["name"]: x["unit"] for x in self.fs.schema}
        self.assertEqual(units["lab_glucose_mean"], "mmol/L")
        self.assertEqual(units["age"], "years")
        no_units = dict(diabetes_team(), DIABETES_SOURCE_UNITS={})
        with config.temporary(**no_units):
            fs = f.build_features(self.windowed, static_columns=DIABETES_STATIC)
        self.assertIsNone({x["name"]: x["unit"] for x in fs.schema}["lab_glucose_mean"])
        with config.temporary(**dict(no_units, CONVERT_UNITS=True, TARGET_UNITS={
                "lab_glucose": "mmol/L", "lab_creatinine": "umol/L", "vital_pulse": "beats/min"})):
            with self.assertRaises(f.UnitError) as ctx:
                f.build_features(self.windowed, static_columns=DIABETES_STATIC)
        self.assertIn("DIABETES_SOURCE_UNITS", str(ctx.exception))

    def test_late_rows_stay_out_and_proxies_stay_visible(self):
        with config.temporary(**diabetes_team(DIABETES_FEATURE_VARIABLES=["lab_late_marker"])):
            with self.assertRaises(f.FeatureError) as ctx:
                f.build_features(self.windowed, static_columns=DIABETES_STATIC)
        self.assertIn("lab_late_marker", str(ctx.exception))
        with config.temporary(**diabetes_team(DIABETES_FEATURE_VARIABLES=["lab_proxy_marker"])):
            fs = f.build_features(self.windowed, labels=self.data.tables["fake_labels"],
                                  static_columns=DIABETES_STATIC)
        labelled = fs.y.notna().to_numpy()
        self.assertGreater(auroc(fs.y[labelled], fs.X.loc[labelled, "lab_proxy_marker_last"]), 0.9)

    def test_label_rules(self):
        labels = self.data.tables["fake_labels"]
        bad = labels.assign(fake_label=np.where(labels["fake_label"] == 1, 987654, 0))
        with config.temporary(**diabetes_team()):
            with self.assertRaises(f.FeatureError) as ctx:
                f.attach_labels(self.fs.rows, bad, "diabetes")
            self.assertNotIn("987654", str(ctx.exception))
            with self.assertRaises(w.WindowError):
                f.attach_labels(self.fs.rows, pd.concat([labels, labels.iloc[:3]], ignore_index=True), "diabetes")
            with self.assertRaises(config.MissingSettingError):
                with config.temporary(DIABETES_LABEL_COLUMN=None):
                    f.attach_labels(self.fs.rows, labels, "diabetes")
            with self.assertRaises(config.MissingSettingError):
                f.attach_labels(self.fs.rows, labels)   # the track comes from TRACK, which is open


class SafetyTests(unittest.TestCase):
    def test_no_value_id_unit_or_note_text_reaches_any_output(self):
        data = fd.make_heart(seed=5, sizes={"train": 80, "validation": 20, "test": 20})
        tables = {name: frame.copy() for name, frame in data.tables.items()}
        tables["encounters"].loc[0, "encounter_num"] = SENTINELS[0]
        tables["presenting_complaint"].loc[0, "complaint_text"] = SENTINELS[1] + " with chest pain."
        tables["labs"].loc[tables["labs"]["test_name"] == "glucose", "unit"] = SENTINELS[2]
        tables["labs"].loc[0, "value"] = float(SENTINELS[3])
        printed = []
        with config.temporary(**heart_team()):
            windowed = w.window_tables(tables, track="heart")
            with self.assertRaises(f.UnitError) as ctx:
                f.build_features(windowed, static_columns=HEART_STATIC)
            printed.append(str(ctx.exception))
            fs = f.build_features(windowed, labels=tables["labels"], static_columns=HEART_STATIC,
                                  on_unmapped_unit="drop")
            printed.append(capture(f.print_report, fs)[1])
            printed.append(repr(fs))
            printed.append(json.dumps(fs.schema))
            for table in f.report_tables(fs).values():
                self.assertTrue(so.is_aggregate(table))
        everything = "\n".join(printed)
        for sentinel in SENTINELS:
            self.assertNotIn(sentinel, everything)

    def test_no_future_or_chained_assignment_warnings(self):
        heart = fd.make_heart(seed=2, sizes={"train": 40, "validation": 10, "test": 10}, leaks=fd.HEART_LEAKS)
        diabetes = fd.make_diabetes(seed=2, sizes={"train": 40, "validation": 10, "test": 10},
                                    leaks=fd.DIABETES_LEAKS)
        with warnings.catch_warnings():
            warnings.simplefilter("error", FutureWarning)
            if hasattr(pd.errors, "SettingWithCopyWarning"):
                warnings.simplefilter("error", pd.errors.SettingWithCopyWarning)
            _, fs = build_heart(heart)
            capture(f.print_report, fs, min_cell=K)
            with config.temporary(**diabetes_team(ADD_MISSING_INDICATORS=True, ADD_TIME_SINCE_LAST=True)):
                windowed = w.window_tables(diabetes.tables, track="diabetes")
                capture(f.print_report, f.build_features(windowed, labels=diabetes.tables["fake_labels"],
                                                         static_columns=DIABETES_STATIC))


if __name__ == "__main__":
    unittest.main()
