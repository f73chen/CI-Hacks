"""Tests for config.py, safe_output.py, and fake_data.py, on fake data only.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. These tests check that the foundation keeps its
promises: open choices stay open, outputs stay aggregate, and fake leaks are planted.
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
import hashlib
import importlib.util
import io
import os
import re
import tempfile
import tokenize
import traceback
import unittest
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

HAVE_SKLEARN = importlib.util.find_spec("sklearn") is not None
if HAVE_SKLEARN:   # the HDN mirror has it. The repo's app environment doesn't.
    from sklearn.metrics import roc_auc_score
    from sklearn.utils.validation import check_is_fitted
needs_sklearn = unittest.skipUnless(HAVE_SKLEARN, "scikit-learn isn't installed in this environment")

import stage1
from stage1 import config, fake_data as fd, safe_output as so
from stage1.tests import __doc__ as tests_doc

K = 10  # a made-up minimum cell size for tests, not a recommendation
SENTINELS = ("SENTINEL_ID_4821", "SENTINEL_NOTE_7310", "SENTINEL_RARE_2290", "SENTINEL_TEST_5517",
             "987654.321", "-987654.321", "555555.5")
STYLE_BREAKERS = ("—", "–", ";")  # em dash, en dash, semicolon


def capture(function, *args, **kwargs):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        result = function(*args, **kwargs)
    return result, out.getvalue() + err.getvalue()


def header_names(doc, heading):
    """Setting names listed as "  * NAME:" under a heading in a module docstring."""
    block = doc.split(heading, 1)[1]
    block = re.split(r"\n\S", block, maxsplit=1)[0]
    return set(re.findall(r"^\s+\* ([A-Z][A-Z0-9_]+):", block, flags=re.M))


class ConfigRegistryTests(unittest.TestCase):
    def tearDown(self):
        config.reset()

    def test_every_setting_has_a_label_status_and_one_line_reason(self):
        for name in config.setting_names():
            meta = config.info(name)
            tags = [t.strip() for t in meta.label.split(",")]
            self.assertTrue(tags and all(t in config.LABELS for t in tags), name)
            self.assertIn(meta.status, config.STATUSES, name)
            self.assertTrue(meta.reason and "\n" not in meta.reason, name)
            for breaker in STYLE_BREAKERS:
                self.assertNotIn(breaker, meta.reason, name)

    def test_open_settings_have_no_value_and_confirmed_ones_do(self):
        open_now = set(config.open_entries(track=None))
        for name in config.setting_names():
            meta = config.info(name)
            is_open = name in open_now or any(e.startswith(name + "[") for e in open_now)
            if meta.status == "open":
                self.assertTrue(is_open, f"{name} is marked open but has a value")
                self.assertIn("[Option]", meta.label, name)
            if meta.status in ("confirmed", "default"):
                self.assertFalse(is_open, f"{name} is {meta.status} but has no value")

    def test_uppercase_names_are_settings_or_constants(self):
        names = {n for n in dir(config) if n.isupper() and not n.startswith("_")}
        unexplained = names - set(config.setting_names()) - set(config.CONSTANTS)
        self.assertEqual(unexplained, set())

    def test_header_lists_exactly_the_settings_with_no_default(self):
        listed = header_names(config.__doc__, "Open choices (settings with no default, in config.py):")
        empty = {e.split("[")[0] for e in config.open_entries(track=None)}
        self.assertEqual(listed, empty)

    def test_require_names_the_setting_and_its_status(self):
        with self.assertRaises(config.MissingSettingError) as ctx:
            config.require("MIN_CELL")
        self.assertIn("MIN_CELL", str(ctx.exception))
        self.assertIn("pending organizers", str(ctx.exception))
        with self.assertRaises(config.MissingSettingError) as ctx:
            config.require("HEART_INCLUDE_TABLES", "labs")
        self.assertIn("HEART_INCLUDE_TABLES['labs']", str(ctx.exception))
        with self.assertRaises(config.MissingSettingError) as ctx:
            config.require("UNIT_MAP")
        self.assertIn("UNIT_MAP is empty", str(ctx.exception))

    def test_dict_entries_can_be_required_one_at_a_time(self):
        self.assertEqual(config.require("HEART_CATEGORY_LEVELS", "sex"), ("F", "M"))
        with self.assertRaises(config.MissingSettingError):
            config.require("HEART_CATEGORY_LEVELS")   # other entries are still empty
        with self.assertRaises(config.SettingError):
            config.require("HEART_CATEGORY_LEVELS", "no_such_column")

    def test_configure_rejects_unknown_names_and_bad_values(self):
        with self.assertRaises(config.SettingError) as ctx:
            config.configure(MIN_CEL=5)
        self.assertIn("MIN_CELL", str(ctx.exception))
        for bad in ({"MIN_CELL": 0}, {"MIN_CELL": True}, {"TRACK": "lungs"}, {"DECISION_THRESHOLD": 1.5},
                    {"HEART_INCLUDE_TABLES": {"labs": "yes"}}, {"RECALIBRATION": "spline"},
                    {"UNIT_MAP": {("a", "b"): (1.0, 0.0)}}, {"DECISION_CURVE_THRESHOLDS": (0.5, 0.1, 0.01)}):
            with self.assertRaises(config.SettingError, msg=str(bad)):
                config.configure(**bad)
        self.assertIsNone(config.MIN_CELL)   # nothing changed

    def test_require_checks_values_set_by_direct_assignment(self):
        config.MIN_CELL = 0
        with self.assertRaises(config.SettingError):
            config.require("MIN_CELL")

    def test_every_option_setting_starts_open(self):
        def starts_open(meta):
            value = meta.default
            if value is None or (isinstance(value, dict) and any(v is None for v in value.values())):
                return True
            return meta.empty_is_open and len(value) == 0

        held = [name for name in config.setting_names()
                if "[Option]" in config.info(name).label and not starts_open(config.info(name))]
        self.assertEqual(held, [])

    def test_label_terms_add_the_broader_terms_for_heart_only(self):
        official = tuple(config.info("HEART_LABEL_TERMS").default)
        self.assertEqual(config.label_terms("heart"), official + config.EXAMPLE_BROADER_LABEL_TERMS)
        with config.temporary(HEART_BROADER_LABEL_TERMS=()):
            self.assertEqual(config.label_terms("heart"), official)
        with config.temporary(HEART_BROADER_LABEL_TERMS=("ACS", "acs", "MI")):   # a term listed twice counts once
            self.assertEqual(config.label_terms("heart"), official + ("ACS",))
        with config.temporary(**fd.fake_settings("diabetes")):
            self.assertEqual(config.label_terms("diabetes"), tuple(config.require("DIABETES_LABEL_TERMS")))
        config.HEART_BROADER_LABEL_TERMS = "ACS"   # set directly, so configure() never checked it
        with self.assertRaises(config.SettingError):
            config.label_terms("heart")

    def test_the_export_dominance_rule_is_open_and_checks_its_two_numbers(self):
        meta = config.info("EXPORT_DOMINANCE")
        self.assertIsNone(meta.default)
        self.assertEqual((meta.label, meta.status), ("[Option]", "pending organizers"))
        made_up = {"values": 1, "share": 0.5}   # not a recommendation
        config.configure(EXPORT_DOMINANCE=made_up)
        self.assertEqual(config.require("EXPORT_DOMINANCE"), made_up)
        for bad in ({"values": 0, "share": 0.5}, {"values": 1, "share": 1}, {"values": 1.5, "share": 0.5},
                    {"values": True, "share": 0.5}, {"share": 0.5}, {"values": 1, "share": 0.5, "other": 1}, 0.5):
            with self.subTest(bad=bad), self.assertRaises(config.SettingError):
                config.configure(EXPORT_DOMINANCE=bad)

    def test_temporary_restores_values_even_after_an_error(self):
        with self.assertRaises(RuntimeError):
            with config.temporary(MIN_CELL=7, TRACK="heart"):
                self.assertEqual(config.require("MIN_CELL"), 7)
                raise RuntimeError("stop")
        self.assertIsNone(config.MIN_CELL)
        self.assertIsNone(config.TRACK)

    def test_reset_restores_mutated_dicts(self):
        config.HEART_INCLUDE_TABLES["labs"] = True
        config.reset()
        self.assertIsNone(config.HEART_INCLUDE_TABLES["labs"])

    def test_list_open_settings_prints_every_empty_one_at_once(self):
        entries, text = capture(config.list_open_settings, track="heart")
        self.assertEqual(entries, config.open_entries(track="heart"))
        for entry in entries:
            self.assertIn(entry.split("[")[0], text)
        self.assertNotIn("DIABETES_", text)
        with config.temporary(TRACK="diabetes"):
            entries, text = capture(config.list_open_settings)
        self.assertNotIn("HEART_", text)
        self.assertNotIn("TRACK", entries)

    def test_list_pending_settings_shows_provisional_values(self):
        names, text = capture(config.list_pending_settings, track="heart")
        for name in ("HEART_SCHEMA", "LAB_TIME_COLUMN", "HEART_LABEL_TERMS", "HEART_CATEGORY_LEVELS"):
            self.assertIn(name, names)
            self.assertIn(name, text)
        for name in ("MIN_CELL", "UNIT_MAP", "DIABETES_SCHEMA", "TRACK"):
            self.assertNotIn(name, names)
        for name in names:
            self.assertTrue(config.info(name).status.startswith("pending"), name)

    def test_track_setting_reads_the_track_prefix(self):
        with config.temporary(TRACK="diabetes"):
            self.assertEqual(config.track_setting("GROUP_COLUMN"), "PATIENT_DK")
        self.assertEqual(config.track_setting("GROUP_COLUMN", "heart"), "encounter_num")
        with self.assertRaises(config.MissingSettingError):
            config.track_setting("GROUP_COLUMN")   # TRACK is open

    def test_never_print_columns_cover_ids_and_free_text(self):
        blocked = config.never_print_columns()
        for column in ("encounter_num", "lab_id", "order_id", "complaint_text", "ENCOUNTER_NUM", "PATIENT_DK"):
            self.assertIn(column, blocked)


class SeedTests(unittest.TestCase):
    def test_derived_seeds_repeat_and_differ_by_purpose(self):
        a = config.derive_seed("cv_repeat_0")
        self.assertEqual(a, config.derive_seed("cv_repeat_0"))
        self.assertNotEqual(a, config.derive_seed("cv_repeat_1"))
        self.assertNotEqual(a, config.derive_seed("cv_repeat_0", seed=config.SEED + 1))
        self.assertTrue(0 <= a < 2**32)
        expected = int.from_bytes(hashlib.sha256(f"{config.SEED}:cv_repeat_0".encode()).digest()[:4], "big")
        self.assertEqual(a, expected)   # the same on every machine

    def test_rng_streams_repeat(self):
        self.assertTrue(np.array_equal(config.rng("x").random(5), config.rng("x").random(5)))
        self.assertFalse(np.array_equal(config.rng("x").random(5), config.rng("y").random(5)))


class PathTests(unittest.TestCase):
    def tearDown(self):
        config.reset()

    def test_detect_data_dir_finds_exactly_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "gcs"
            first.mkdir()
            missing = root / "missing"
            self.assertEqual(config.detect_data_dir([str(first), str(missing)]), first)
            self.assertEqual(config.detect_data_dir([str(first), str(root / "GCS")]), first)
            with self.assertRaises(config.SettingError):
                config.detect_data_dir([str(missing)])
            (root / "other").mkdir()
            with self.assertRaises(config.SettingError):
                config.detect_data_dir([str(first), str(root / "other")])

    def test_table_path_uses_the_pattern_and_tokens(self):
        with tempfile.TemporaryDirectory() as tmp:
            with config.temporary(DATA_DIR=tmp, **fd.fake_settings("heart")):
                self.assertEqual(config.table_path("heart", "validation", "labs"),
                                 Path(tmp) / "validation" / "labs.csv")
            with config.temporary(DATA_DIR=tmp):
                self.assertEqual(config.table_path("diabetes", "validation", "numeric_variables"),
                                 Path(tmp) / "valid_numeric_variables.csv")
                with self.assertRaises(config.MissingSettingError):
                    config.table_path("heart", "train", "labs")   # the heart layout is pending

    def test_table_path_takes_the_label_table_even_outside_the_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            with config.temporary(DATA_DIR=tmp, **fd.fake_settings("diabetes")):
                self.assertEqual(config.table_path("diabetes", "train", "fake_labels"),
                                 Path(tmp) / "train_fake_labels.csv")
                with self.assertRaises(config.SettingError) as ctx:
                    config.table_path("diabetes", "train", "not_a_table")
        self.assertIn("DIABETES_LABEL_TABLE", str(ctx.exception))

    def test_output_guard_keeps_writes_inside_output_dir_and_out_of_the_data_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            data, out = root / "data", root / "outputs"
            data.mkdir()
            out.mkdir()
            with config.temporary(OUTPUT_DIR=str(out), DATA_DIR=str(data)):
                self.assertEqual(config.check_output_path("a/b.txt"), out / "a" / "b.txt")
                for bad in ("../escape.txt", str(data / "x.txt"), str(root / "elsewhere.txt"),
                            "/gcs/x.txt", "/GCS/x.txt", str(out / "GCS" / "x.txt"), str(out)):
                    with self.assertRaises(config.OutputPathError, msg=bad):
                        config.check_output_path(bad)
                os.symlink(data, out / "link")
                with self.assertRaises(config.OutputPathError):
                    config.check_output_path("link/x.txt")   # a link into the data folder
            with config.temporary(OUTPUT_DIR=str(data / "out"), DATA_DIR=str(data)):
                with self.assertRaises(config.OutputPathError):
                    config.check_output_path("x.txt")

    def test_row_level_guard_keeps_row_level_files_out_of_output_dir(self):
        meta = config.info("ROW_LEVEL_DIR")
        self.assertEqual((meta.label, meta.status), ("[Handbook], [Call]", "default"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            out = root / "outputs"
            for rows in (out, out / "rows"):   # a row-level folder equal to or inside OUTPUT_DIR is refused
                with config.temporary(OUTPUT_DIR=str(out), ROW_LEVEL_DIR=str(rows)):
                    with self.assertRaises(config.OutputPathError, msg=rows.name):
                        config.check_row_level_path("test_predictions.csv")
                    self.assertEqual(config.check_output_path("run_summary.txt"), out / "run_summary.txt")
            with config.temporary(OUTPUT_DIR=str(out), ROW_LEVEL_DIR=str(root), DATA_DIR=str(root / "data")):
                self.assertEqual(config.check_row_level_path("p.csv"), root / "p.csv")   # OUTPUT_DIR may sit inside
                for bad in ("outputs/p.csv", "../p.csv", str(root / "data" / "p.csv"), "/gcs/p.csv", str(root)):
                    with self.assertRaises(config.OutputPathError, msg=bad):
                        config.check_row_level_path(bad)
                target = so.write_row_level("p.csv", "id,risk\n")
                self.assertEqual(target.read_text(encoding="utf-8"), "id,risk\n")
                with self.assertRaises(so.OutputRuleError):
                    so.write_row_level("p.csv", pd.DataFrame({"a": [1]}))
        with config.temporary(OUTPUT_DIR=config.info("OUTPUT_DIR").default,
                              ROW_LEVEL_DIR=config.info("ROW_LEVEL_DIR").default):
            self.assertFalse(config.row_level_dir().is_relative_to(config.output_dir()))   # the defaults don't nest
            self.assertFalse(config.output_dir().is_relative_to(config.row_level_dir()))

    def test_write_output_writes_text_only_inside_output_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            with config.temporary(OUTPUT_DIR=str(Path(tmp) / "outputs")):
                target = so.write_output("summary/run.txt", "aggregate text\n")
                self.assertEqual(target.read_text(encoding="utf-8"), "aggregate text\n")
                with self.assertRaises(so.OutputRuleError):
                    so.write_output("table.txt", pd.DataFrame({"a": [1]}))
                with self.assertRaises(config.OutputPathError):
                    so.write_output("../outside.txt", "text")

    def test_read_csv_options_keep_ids_as_text_and_only_listed_literals_missing(self):
        text = ("encounter_num,hospital_num,presentation_time,age,sex,income_quintile\n"
                "000123,2,2031-03-04T05:06:07Z,70,F,NA\n004567,5,,61,M,3\n")
        header = pd.read_csv(io.StringIO(text), nrows=0).columns
        frame = pd.read_csv(io.StringIO(text), **config.read_csv_options("heart", "encounters", header))
        self.assertEqual(frame["encounter_num"].tolist(), ["000123", "004567"])
        self.assertTrue(np.isnan(frame["income_quintile"].iloc[0]))
        self.assertEqual(frame["income_quintile"].dtype, float)
        self.assertTrue(pd.isna(frame["presentation_time"].iloc[1]))
        ecg = "encounter_num,affected_region\n000123,NA\n"
        header = pd.read_csv(io.StringIO(ecg), nrows=0).columns
        frame = pd.read_csv(io.StringIO(ecg), **config.read_csv_options("heart", "ecg", header))
        self.assertEqual(frame["affected_region"].iloc[0], "NA")   # NA means missing only where documented


@needs_sklearn
class ShuffledLabelDefaultTests(unittest.TestCase):
    def test_the_default_tolerance_rarely_stops_a_clean_run(self):
        """Supports the [Tested] label on SHUFFLED_LABEL_CHECK: with no signal, |AUROC - 0.5| rarely
        passes sd_multiplier null SDs. Averaging several permutations only narrows the noise."""
        rng = np.random.default_rng(config.derive_seed("test_null_auroc"))
        multiplier = config.SHUFFLED_LABEL_CHECK["sd_multiplier"]
        for n1, n0 in ((60, 240), (12, 400)):
            sd = np.sqrt((n1 + n0 + 1) / (12.0 * n1 * n0))
            y = np.r_[np.ones(n1), np.zeros(n0)]
            aucs = np.array([roc_auc_score(y, rng.random(n1 + n0)) for _ in range(400)])
            self.assertLessEqual(np.mean(np.abs(aucs - 0.5) > multiplier * sd), 0.005)
            self.assertAlmostEqual(aucs.std() / sd, 1.0, delta=0.15)   # the formula matches

    def test_the_default_holds_for_cross_validated_runs_on_clean_fake_data(self):
        """Pooled out-of-fold scores spread wider than the null SD. The mean of the configured
        number of permutations should still stay inside the tolerance on clean data."""
        from sklearn.base import clone
        from sklearn.model_selection import StratifiedKFold
        data = fd.make_model_data("heart", seed=9, n=400)
        X, y = data.X.to_numpy(dtype=float), data.y.to_numpy()
        n1, n0 = int(y.sum()), int(len(y) - y.sum())
        sd = np.sqrt((n1 + n0 + 1) / (12.0 * n1 * n0))
        check = config.SHUFFLED_LABEL_CHECK
        pipeline = fd.prefitted_pipeline(X[:50], y[:50])   # only its steps are used, cloned unfitted
        rng = np.random.default_rng(config.derive_seed("test_cv_null"))
        splitter = StratifiedKFold(5, shuffle=True, random_state=config.derive_seed("test_cv_folds"))
        z_scores = []
        for _ in range(15 * check["permutations"]):
            shuffled = rng.permutation(y)
            scores = np.empty(len(y))
            for train, test in splitter.split(X, shuffled):
                scores[test] = clone(pipeline).fit(X[train], shuffled[train]).predict_proba(X[test])[:, 1]
            z_scores.append((roc_auc_score(shuffled, scores) - 0.5) / sd)
        means = np.array(z_scores).reshape(-1, check["permutations"]).mean(axis=1)
        self.assertTrue(np.all(np.abs(means) <= check["sd_multiplier"]))
        self.assertGreater(np.std(z_scores), 1.0)   # wider than the Mann-Whitney null, as found on Dec 10


class SuppressionTests(unittest.TestCase):
    def test_primary_and_complementary_suppression(self):
        cases = [
            (([50, 3, 40, 60], None), [False, True, True, False]),
            (([100, 80, 60], [30, 2, 20]), [False, True, True]),
            (([100, 100], [0, 40]), [True, True]),
            (([20, 30], [10, 15]), [False, False]),
            (([0, 50, 3, 40], None), [False, False, True, True]),
        ]
        for (n, events), expected in cases:
            self.assertEqual(so.suppress_rows(n, events, K).tolist(), expected, (n, events))

    def test_hidden_cells_cannot_be_recovered_by_subtraction(self):
        rng = np.random.default_rng(config.derive_seed("test_suppression_property"))
        for _ in range(500):
            rows = int(rng.integers(1, 9))
            n = rng.integers(0, 70, size=rows)
            with_events = bool(rng.integers(0, 2))
            events = rng.integers(0, n + 1) if with_events else None
            hide = so.suppress_rows(n, events, K)
            cells = [n] if events is None else [n, events, n - events]
            for i in np.flatnonzero(~hide):
                if n[i] > 0:
                    self.assertTrue(all(c[i] >= K for c in cells))
            if hide.any() and not hide.all():
                self.assertGreaterEqual(hide.sum(), 2)
                for c in cells:
                    self.assertGreaterEqual(c[hide].sum(), K)   # total minus visible is a safe group

    def test_count_table_hides_small_groups_and_their_labels(self):
        cats = ["alpha"] * 30 + ["beta"] * 25 + [SENTINELS[2]] * 3 + [None] * 12
        events = [1] * 12 + [0] * 18 + [1] * 12 + [0] * 13 + [1, 0, 0] + [0] * 12
        data = pd.DataFrame({"category": cats, "event": events})
        table = so.count_table(data, "category", event="event", min_cell=K)
        _, text = capture(so.print_table, table)
        self.assertNotIn(SENTINELS[2], text)
        self.assertEqual(table["category"].tolist(), ["alpha", "3 groups suppressed", "Total"])
        self.assertEqual(table.iloc[0][["n", "events", "non_events", "event_rate"]].tolist(), [30, 12, 18, 0.4])
        self.assertEqual(table.iloc[1][["n", "events", "non_events"]].tolist(), [40, 13, 27])
        self.assertEqual(table.iloc[2][["n", "events", "non_events"]].tolist(), [70, 25, 45])
        plain = so.count_table(data, "category", min_cell=K)
        self.assertEqual(plain["category"].tolist(), ["alpha", "beta", "2 groups suppressed", "Total"])
        self.assertEqual(plain["n"].tolist(), [30, 25, 15, 70])

    def test_missing_values_form_their_own_group(self):
        data = pd.DataFrame({"quintile": [1.0] * 20 + [np.nan] * 15})
        table = so.count_table(data, "quintile", min_cell=K)
        self.assertIn(so.MISSING_LABEL, table["quintile"].tolist())

    def test_count_table_refuses_identifier_and_text_columns(self):
        data = pd.DataFrame({"encounter_num": ["000001"] * 20, "Complaint_Text": ["x"] * 20,
                             "PATIENT_DK": ["1"] * 20})
        for column in data.columns:
            with self.assertRaises(so.OutputRuleError, msg=column):
                so.count_table(data, column, min_cell=K)

    def test_event_columns_must_be_binary_without_echoing_values(self):
        data = pd.DataFrame({"group": ["a"] * 20, "event": [0] * 19 + [987654.321]})
        with self.assertRaises(so.OutputRuleError) as ctx:
            so.count_table(data, "group", event="event", min_cell=K)
        self.assertNotIn("987654", str(ctx.exception))
        data["event"] = [0] * 19 + [np.nan]
        with self.assertRaises(so.OutputRuleError):
            so.count_table(data, "group", event="event", min_cell=K)

    def test_safe_counts_suppress_parts_of_one_total_together(self):
        self.assertEqual(so.safe_counts({"inside": 9995, "outside": 5}, K),
                         {"inside": so.SUPPRESSED, "outside": so.SUPPRESSED})
        self.assertEqual(so.safe_counts({"inside": 10000, "outside": 0}, K), {"inside": 10000, "outside": 0})

    def test_min_cell_comes_from_config_when_not_given(self):
        with self.assertRaises(config.MissingSettingError):
            so.safe_counts({"a": 50})
        with config.temporary(MIN_CELL=K):
            self.assertEqual(so.safe_counts({"a": 50, "b": 3}), {"a": so.SUPPRESSED, "b": so.SUPPRESSED})


class QuantileTests(unittest.TestCase):
    def test_quantiles_never_show_min_or_max(self):
        rng = np.random.default_rng(config.derive_seed("test_quantiles"))
        values = np.r_[rng.normal(50, 10, 1000), -987654.321, 987654.321]
        summary = so.quantile_summary(values, K)
        self.assertEqual(set(summary), {"n", "n_missing", "p5", "p50", "p95"})
        self.assertNotIn("987654", repr(summary))
        self.assertAlmostEqual(summary["p50"], float(np.quantile(values, 0.5)), places=3)
        for bad in ((0, 0.5), (0.5, 1.0), (1.5,)):
            with self.assertRaises(so.OutputRuleError):
                so.quantile_summary(values, K, bad)

    def test_each_quantile_needs_min_cell_values_on_both_sides(self):
        for n, shown in ((15, set()), (40, {"p50"}), (200, {"p5", "p50", "p95"})):
            summary = so.quantile_summary(np.arange(float(n)), K)
            visible = {q for q in ("p5", "p50", "p95") if summary[q] != so.SUPPRESSED}
            self.assertEqual(visible, shown, n)

    def test_present_and_missing_counts_are_suppressed_as_a_pair(self):
        summary = so.quantile_summary(np.r_[np.arange(100.0), [np.nan] * 3], K)
        self.assertEqual((summary["n"], summary["n_missing"]), (so.SUPPRESSED, so.SUPPRESSED))
        self.assertNotEqual(summary["p50"], so.SUPPRESSED)
        summary = so.quantile_summary(np.arange(100.0), K)
        self.assertEqual((summary["n"], summary["n_missing"]), (100, 0))

    def test_quantiles_refuse_text_without_echoing_it(self):
        with self.assertRaises(so.OutputRuleError) as ctx:
            so.quantile_summary(pd.Series([SENTINELS[1]] * 30), K)
        self.assertNotIn(SENTINELS[1], str(ctx.exception))

    def test_quantile_table_merges_small_groups(self):
        groups = ["a"] * 300 + ["c"] * 400 + ["b"] * 250 + [SENTINELS[3]] * 4
        values = np.r_[np.arange(300.0), np.arange(400.0), np.arange(250.0), [555555.5] * 4]
        table = so.quantile_table(pd.DataFrame({"test": groups, "value": values}), "value", by="test", min_cell=K)
        _, text = capture(so.print_table, table)
        self.assertNotIn(SENTINELS[3], text)
        self.assertNotIn("555555", text)
        self.assertEqual(table["test"].tolist(), ["a", "c", "2 groups suppressed"])
        self.assertEqual(table.iloc[2]["rows"], 254)

    def test_column_overview_suppresses_small_missing_counts(self):
        data = pd.DataFrame({"full": np.arange(100.0), "few_missing": [np.nan] * 3 + [1.0] * 97,
                             "half": [np.nan] * 50 + [1.0] * 50})
        table = so.column_overview(data, K)
        self.assertEqual(table["missing"].tolist(), [0, so.SUPPRESSED, 50])
        self.assertEqual(table["pct_missing"].tolist(), [0.0, so.SUPPRESSED, 50.0])

    def test_print_table_refuses_raw_tables(self):
        with self.assertRaises(so.OutputRuleError):
            so.print_table(pd.DataFrame({"encounter_num": [SENTINELS[0]]}))


class SafeErrorTests(unittest.TestCase):
    def assert_no_sentinel(self, text):
        for sentinel in SENTINELS:
            self.assertNotIn(sentinel, text)

    def test_errors_that_echo_values_are_replaced(self):
        frame = pd.DataFrame({"value": [1.0]}, index=[SENTINELS[0]])
        attempts = [
            lambda: frame.loc["SENTINEL_ID_4821x"],
            lambda: pd.Series(["12", SENTINELS[1]]).astype(float),
            lambda: pd.to_datetime(pd.Series([SENTINELS[2]]), format="ISO8601", utc=True),
            lambda: int(SENTINELS[3]),
        ]
        for attempt in attempts:
            with self.assertRaises(so.SafeError) as ctx:
                with so.safe_errors("look something up", columns=frame.columns):
                    attempt()
            error = ctx.exception
            formatted = "".join(traceback.format_exception(type(error), error, error.__traceback__))
            self.assert_no_sentinel(formatted)
            self.assertIn("look something up", str(error))
            self.assertIn("Columns involved: value", str(error))
            self.assertIn("test_foundation.py line", str(error))
            self.assertIsNone(error.__cause__)
            self.assertTrue(error.__suppress_context__)

    def test_known_column_names_in_an_error_are_named(self):
        with self.assertRaises(so.SafeError) as ctx:
            with so.safe_errors("build features", columns=["troponin_max", "age"]):
                pd.DataFrame({"age": [70]})["troponin_max"]
        self.assertIn("Column names in the error: troponin_max", str(ctx.exception))
        with self.assertRaises(so.SafeError) as ctx:
            with so.safe_errors():
                raise KeyError("lab_id")
        self.assertIn("lab_id", str(ctx.exception))

    def test_decorator_nesting_and_pass_through(self):
        @so.safe_errors("decorated step")
        def failing():
            raise ValueError(SENTINELS[1])

        with self.assertRaises(so.SafeError) as ctx:
            failing()
        self.assertIn("decorated step", str(ctx.exception))
        self.assert_no_sentinel(str(ctx.exception))
        with self.assertRaises(so.SafeError) as ctx:
            with so.safe_errors("outer"):
                with so.safe_errors("inner"):
                    raise ValueError(SENTINELS[1])
        self.assertIn("inner", str(ctx.exception))
        with self.assertRaises(config.MissingSettingError):
            with so.safe_errors("needs a setting"):
                config.require("MIN_CELL")
        with self.assertRaises(KeyboardInterrupt):
            with so.safe_errors("interrupted"):
                raise KeyboardInterrupt


class _StubFormatter:
    def __init__(self):
        self.printers = {}

    def for_type(self, kind, printer):
        self.printers[kind] = printer

    def pop(self, kind, default=None):
        return self.printers.pop(kind, default)


class _StubPretty:
    def __init__(self):
        self.parts = []

    def text(self, value):
        self.parts.append(value)


class _StubShell:
    def __init__(self):
        self.exceptions, self.handler, self.shown = None, None, []
        self.display_formatter = type("Display", (), {})()
        self.display_formatter.formatters = {"text/plain": _StubFormatter(), "text/html": _StubFormatter()}

    def set_custom_exc(self, exceptions, handler):
        self.exceptions, self.handler = exceptions, handler

    def _showtraceback(self, etype, evalue, stb):
        self.shown.append((etype, str(evalue), list(stb)))


class NotebookGuardTests(unittest.TestCase):
    def test_guard_shows_only_safe_text(self):
        shell = _StubShell()
        self.assertTrue(so.install_notebook_guard(shell))
        self.assertEqual(shell.exceptions, (Exception,))
        try:
            raise ValueError(SENTINELS[1])
        except ValueError as exc:
            stb = shell.handler(shell, ValueError, exc, exc.__traceback__)
        etype, evalue, shown = shell.shown[0]
        self.assertIs(etype, so.SafeError)
        for text in [evalue] + shown + stb:
            self.assertNotIn(SENTINELS[1], text)
            self.assertIn("ValueError", text)
        try:
            config.require("MIN_CELL")
        except config.MissingSettingError as exc:
            stb = shell.handler(shell, type(exc), exc, exc.__traceback__)
        self.assertIn("MIN_CELL", stb[0])   # Stage1Error messages show as they are

    def test_guard_hides_raw_tables_left_as_cell_results(self):
        shell = _StubShell()
        so.install_notebook_guard(shell)
        raw = pd.DataFrame({"encounter_num": [SENTINELS[0]] * 12})
        aggregate = so.count_table(pd.DataFrame({"unit": ["mmol/L"] * 12}), "unit", min_cell=K)
        plain, page = shell.display_formatter.formatters["text/plain"], shell.display_formatter.formatters["text/html"]
        for obj in (raw, raw["encounter_num"]):
            pretty = _StubPretty()
            plain.printers[type(obj)](obj, pretty, False)
            for text in pretty.parts + [page.printers[type(obj)](obj)]:
                self.assertNotIn(SENTINELS[0], text)
                self.assertIn("isn't shown", text)
        pretty = _StubPretty()
        plain.printers[pd.DataFrame](aggregate, pretty, False)
        self.assertIn("mmol/L", pretty.parts[0])
        so.remove_notebook_guard(shell)
        self.assertEqual(plain.printers, {})

    @unittest.skipUnless(importlib.util.find_spec("IPython"), "IPython isn't installed in this environment")
    def test_guard_in_a_real_ipython_shell(self):
        previous = os.environ.get("IPYTHONDIR")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["IPYTHONDIR"] = tmp   # keeps IPython's profile files out of the home folder
            from traitlets.config import Config
            from IPython.core.interactiveshell import InteractiveShell
            settings = Config()
            settings.HistoryManager.enabled = False
            shell = InteractiveShell.instance(config=settings)
            so.install_notebook_guard(shell)
            try:
                result, text = capture(shell.run_cell, f"raise ValueError('{SENTINELS[1]}')")
                shown, echoed = capture(shell.run_cell, f"import pandas as pd\npd.DataFrame({{'id': ['{SENTINELS[0]}']}})")
            finally:
                so.remove_notebook_guard(shell)
                InteractiveShell.clear_instance()
                if previous is None:
                    os.environ.pop("IPYTHONDIR", None)
                else:
                    os.environ["IPYTHONDIR"] = previous
        self.assertFalse(result.success)
        self.assertNotIn(SENTINELS[1], text)
        self.assertIn("SafeError", text)
        self.assertTrue(shown.success)
        self.assertNotIn(SENTINELS[0], echoed)
        self.assertIn("isn't shown", echoed)


class SentinelOutputTests(unittest.TestCase):
    def test_no_value_id_or_note_text_reaches_any_output(self):
        ds = fd.make_heart(seed=5)
        labs = ds.tables["labs"].copy()
        labs.loc[labs.index[:2], "test_name"] = SENTINELS[3]       # a rare category
        labs.loc[labs.index[2], "value"] = 987654.321               # an extreme value
        labs.loc[labs.index[3], "encounter_num"] = SENTINELS[0]    # an identifier
        notes = ds.tables["presenting_complaint"].copy()
        notes.loc[notes.index[0], "complaint_text"] = SENTINELS[1]  # note text
        printed = []
        with config.temporary(MIN_CELL=K):
            for table in (so.count_table(labs, ["test_name", "unit"]), so.quantile_table(labs, "value", by="test_name"),
                          so.column_overview(labs), so.column_overview(notes)):
                printed.append(capture(so.print_table, table)[1])
            printed.append(repr(so.quantile_summary(labs["value"])))
            printed.append(repr(so.safe_counts(labs.groupby("unit").size().to_dict())))
            for call in (lambda: so.count_table(notes, "complaint_text"), lambda: so.count_table(labs, "encounter_num"),
                         lambda: so.quantile_table(labs, "test_name")):
                with self.assertRaises(so.OutputRuleError) as ctx:
                    call()
                printed.append(str(ctx.exception))
            with self.assertRaises(so.SafeError) as ctx:
                with so.safe_errors("parse lab times", columns=labs.columns):
                    labs.set_index("encounter_num").loc["SENTINEL_ID_4821_missing"]
            printed.append(str(ctx.exception))
        everything = "\n".join(printed)
        for sentinel in SENTINELS:
            self.assertNotIn(sentinel, everything)


class FakeHeartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = fd.make_heart(seed=11)
        cls.leaky = fd.make_heart(seed=11, leaks=fd.HEART_LEAKS)

    def test_tables_match_the_schema(self):
        schema = config.get("HEART_SCHEMA")
        self.assertEqual(set(self.base.tables), set(schema))
        for table, frame in self.base.tables.items():
            self.assertEqual(list(frame.columns), [config.PARTITION_COLUMN] + list(schema[table]["columns"]), table)
            key = [config.PARTITION_COLUMN] + list(schema[table]["key"])
            self.assertFalse(frame.duplicated(key).any(), table)
        sizes = self.base.tables["encounters"].groupby(config.PARTITION_COLUMN).size().to_dict()
        self.assertEqual(sizes, fd.DEFAULT_SIZES)
        self.assertEqual(set(self.base.tables["labels"][config.PARTITION_COLUMN]), {"train", "validation"})
        self.assertNotIn("labels", self.base.partition("test"))

    def test_ids_are_text_with_leading_zeros_and_repeat_across_partitions(self):
        encounters = self.base.tables["encounters"]
        for table, column in (("encounters", "encounter_num"), ("labs", "lab_id"), ("imaging", "order_id")):
            values = self.base.tables[table][column]
            self.assertTrue(all(isinstance(v, str) for v in values), column)
            self.assertTrue(values.str.startswith("0").any(), column)
        spread = encounters.groupby("encounter_num")[config.PARTITION_COLUMN].nunique()
        self.assertGreater(int((spread > 1).sum()), 0)

    def test_times_are_utc_text_and_some_result_times_are_missing(self):
        encounters, labs = self.base.tables["encounters"], self.base.tables["labs"]
        start = pd.to_datetime(encounters["presentation_time"], format="ISO8601", utc=True)
        self.assertFalse(start.isna().any())
        self.assertEqual(str(start.dt.tz), "UTC")   # pandas 2.2 gives ns resolution, pandas 3 gives us
        result = labs["result_available_time"]
        self.assertTrue(result.isna().any())
        self.assertFalse(pd.to_datetime(result.dropna(), format="ISO8601", utc=True).isna().any())

    def test_income_quintile_uses_the_na_literal(self):
        raw = pd.read_csv(io.StringIO(self.base.files[("train", "encounters")]), dtype=str, keep_default_na=False)
        self.assertIn("NA", set(raw["income_quintile"]))
        loaded = self.base.tables["encounters"]["income_quintile"]
        self.assertEqual(loaded.dtype, float)
        self.assertTrue(loaded.isna().any())

    def test_base_data_is_clean_and_inside_the_window(self):
        tables = self.base.tables
        self.assertEqual(self.base.planted, {})
        self.assertNotIn("label", tables["encounters"].columns)
        self.assertNotIn("proxy_marker", set(tables["labs"]["test_name"]))
        self.assertNotIn("NSTEMI", set(tables["admission_reasons"]["admission_reason"]))
        terms = config.label_terms("heart")   # the official terms and, while that choice is open, the broader ones
        for column in ("comorbidity", "admission_reason"):
            table = "comorbidities" if column == "comorbidity" else "admission_reasons"
            for value in set(tables[table][column]):
                self.assertFalse(any(re.search(rf"\b{re.escape(t)}\b", value, re.I) for t in terms), value)
        hours = self._hours_after_presentation(self.base, "labs", "collection_time")
        self.assertTrue(((hours >= 0) & (hours < 6)).all())
        for table, column in (("vitals", "measurement_time"), ("imaging", "order_time"), ("ecg", "performed_date_time")):
            hours = self._hours_after_presentation(self.base, table, column)
            self.assertTrue(((hours >= 0) & (hours < 6)).all(), table)

    def test_signal_and_mixed_units_exist(self):
        labels = self.base.tables["labels"]["label"]
        self.assertTrue(0.1 < labels.mean() < 0.4)
        pairs = set(map(tuple, self.base.tables["labs"][["test_name", "unit"]].drop_duplicates().to_numpy()))
        self.assertIn(("creatinine", "mg/dL"), pairs)
        self.assertIn(("creatinine", "umol/L"), pairs)
        with config.temporary(**fd.fake_settings("heart")):
            unit_map = config.require("UNIT_MAP")
        self.assertIn(("creatinine", "mg/dL", "umol/L"), unit_map)

    def test_seed_makes_tables_repeat(self):
        again = fd.make_heart(seed=11)
        for table in self.base.tables:
            pd.testing.assert_frame_equal(self.base.tables[table], again.tables[table])
        other = fd.make_heart(seed=12)
        self.assertFalse(self.base.tables["encounters"].equals(other.tables["encounters"]))

    def test_each_heart_leak_is_planted(self):
        tables, planted = self.leaky.tables, self.leaky.planted
        self.assertEqual(set(planted), set(fd.HEART_LEAKS))
        hours = self._hours_after_presentation(self.leaky, "labs", "collection_time")
        self.assertEqual(int((hours > 6).sum()), planted["outside_window"]["labs_after"])
        self.assertEqual(int((hours < 0).sum()), planted["outside_window"]["labs_before"])
        merged = tables["labels"].merge(tables["encounters"], on=[config.PARTITION_COLUMN, "encounter_num"])
        self.assertTrue((merged["label_x"] == merged["label_y"]).all())
        self.assertEqual(int((tables["admission_reasons"]["admission_reason"] == "NSTEMI").sum()),
                         planted["label_term"]["rows"])
        self.assertTrue(tables["presenting_complaint"]["complaint_text"].str.contains("NSTEMI").any())
        proxy = tables["labs"][tables["labs"]["test_name"] == "proxy_marker"]
        self.assertEqual(len(proxy), planted["label_proxy"]["rows"])
        rates = merged.groupby("hospital_num")["label_x"].mean()
        self.assertGreater(rates.loc[1], rates.drop(1).max() + 0.3)

    def test_unparseable_times_are_planted_and_counted(self):
        sizes = {"train": 30, "validation": 10, "test": 10}
        labs = fd.make_heart(seed=11, sizes=sizes, unparseable_times=3).tables["labs"]
        self.assertEqual(int((labs["collection_time"] == fd.BAD_TIME).sum()), 3)
        parsed = pd.to_datetime(labs["collection_time"], format="ISO8601", utc=True, errors="coerce")
        self.assertEqual(int(parsed.isna().sum()), 3)

    def test_unsupported_and_unknown_leaks_raise(self):
        for call in (lambda: fd.make_heart(leaks={"patient_overlap"}), lambda: fd.make_heart(leaks={"typo"}),
                     lambda: fd.make_diabetes(leaks={"site_shortcut"}),
                     lambda: fd.make_model_data("heart", leaks={"patient_overlap"}),
                     lambda: fd.make_model_data("diabetes", leaks={"site_shortcut"}),
                     lambda: fd.make_model_data("heart", leaks={"outside_window"})):
            with self.assertRaises(ValueError):
                call()

    @staticmethod
    def _hours_after_presentation(dataset, table, column):
        keys = [config.PARTITION_COLUMN, "encounter_num"]
        frame = dataset.tables[table].merge(dataset.tables["encounters"][keys + ["presentation_time"]], on=keys)
        frame = frame[frame[column] != fd.BAD_TIME]
        when = pd.to_datetime(frame[column], format="ISO8601", utc=True)
        start = pd.to_datetime(frame["presentation_time"], format="ISO8601", utc=True)
        return (when - start).dt.total_seconds() / 3600.0


class FakeDiabetesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = fd.make_diabetes(seed=21)
        cls.leaky = fd.make_diabetes(seed=21, leaks=fd.DIABETES_LEAKS)

    def test_tables_follow_the_public_gim_names(self):
        schema = config.get("DIABETES_SCHEMA")
        tables = self.base.tables
        self.assertEqual(set(tables), {"encounters", "numeric_variables", "clinical_orders", "medication_admin",
                                       "fake_labels"})
        for table in ("encounters", "numeric_variables", "clinical_orders", "medication_admin"):
            self.assertEqual(list(tables[table].columns), [config.PARTITION_COLUMN] + list(schema[table]["columns"]))
        self.assertNotIn("unit", tables["numeric_variables"].columns)
        outcome = set(config.get("DIABETES_OUTCOME_COLUMNS"))
        self.assertTrue(outcome & set(tables["encounters"].columns))
        self.assertEqual(set(tables["fake_labels"][config.PARTITION_COLUMN]), {"train", "validation"})

    def test_patients_repeat_within_and_across_partitions(self):
        encounters = self.base.tables["encounters"]
        spread = encounters.groupby("PATIENT_DK")[config.PARTITION_COLUMN].nunique()
        self.assertGreater(int((spread > 1).sum()), 0)
        train = encounters[encounters[config.PARTITION_COLUMN] == "train"]
        self.assertTrue(train["PATIENT_DK"].duplicated().any())
        for column in ("ENCOUNTER_NUM", "PATIENT_DK", "SERVICE_FROM_DK", "ICD_10"):
            self.assertTrue(all(isinstance(v, str) for v in encounters[column]), column)
        self.assertTrue(encounters["SERVICE_FROM_DK"].str.startswith("0").all())   # codes keep leading zeros
        self.assertTrue(encounters["PATIENT_DK"].str.startswith("0").any())
        self.assertFalse(encounters["ENCOUNTER_NUM"].duplicated().any())

    def test_times_are_hours_with_negative_values(self):
        numeric = self.base.tables["numeric_variables"]
        for partition, part in numeric.groupby(config.PARTITION_COLUMN):
            self.assertTrue((part["time"] < 0).any(), partition)
        self.assertTrue(self.base.tables["clinical_orders"]["end_time"].isna().any())

    def test_each_diabetes_leak_is_planted(self):
        tables, planted = self.leaky.tables, self.leaky.planted
        self.assertEqual(set(planted), set(fd.DIABETES_LEAKS))
        late = tables["numeric_variables"][tables["numeric_variables"]["variable"] == "lab_late_marker"]
        self.assertEqual(len(late), planted["outside_window"]["rows"])
        self.assertTrue((late["time"] >= 72).all())
        proxy = tables["numeric_variables"][tables["numeric_variables"]["variable"] == "lab_proxy_marker"]
        self.assertEqual(len(proxy), planted["label_proxy"]["rows"])
        merged = tables["fake_labels"].merge(tables["encounters"], on=[config.PARTITION_COLUMN, "ENCOUNTER_NUM"])
        self.assertTrue((merged["OUTCOME_ALL"] == merged["fake_label"]).all())
        self.assertEqual(self.base.planted, {})


@needs_sklearn
class FakeModelDataTests(unittest.TestCase):
    def test_shapes_schema_and_signal(self):
        for track in config.TRACKS:
            data = fd.make_model_data(track, seed=3)
            self.assertEqual(data.planted, {})
            self.assertIsNone(data.leaky_folds)
            self.assertEqual([f["name"] for f in data.schema], list(data.X.columns))
            for position, feature in enumerate(data.schema):
                self.assertEqual(tuple(feature), config.FEATURE_SCHEMA_FIELDS)
                self.assertEqual(feature["position"], position)
                self.assertIn(feature["kind"], config.FEATURE_KINDS)
            self.assertTrue(all(pd.api.types.is_numeric_dtype(t) for t in data.X.dtypes))
            self.assertEqual(set(data.y.unique()), {0, 1})
            self.assertTrue(set(data.partition) <= {"train", "validation"})
            self.assertTrue(all(isinstance(g, str) for g in data.groups))
            self.assertEqual(len(data.X), len(data.y))
            strongest = max(roc_auc_score(data.y, data.X[c].fillna(data.X[c].median())) for c in data.X.columns)
            self.assertTrue(0.6 < strongest < 0.99, track)   # real signal, but no copy of the label
        heart = fd.make_model_data("heart", seed=3)
        spread = pd.DataFrame({"g": heart.groups, "p": heart.partition}).groupby("g")["p"].nunique()
        self.assertGreater(int((spread > 1).sum()), 0)
        self.assertIsNone(fd.make_model_data("diabetes", seed=3).hospital)

    def test_each_model_leak_is_planted(self):
        heart = fd.make_model_data("heart", seed=3, leaks=set(fd.MODEL_LEAKS) - {"patient_overlap"})
        by_name = {f["name"]: f for f in heart.schema}
        proxy = heart.planted["label_proxy"]["feature"]
        self.assertGreater(roc_auc_score(heart.y, heart.X[proxy]), 0.95)
        self.assertIn(by_name[heart.planted["outcome_column"]["feature"]]["source_column"],
                      config.get("HEART_OUTCOME_COLUMNS"))
        self.assertIn(by_name[heart.planted["label_term"]["feature"]]["level"], config.get("HEART_LABEL_TERMS"))
        rates = pd.DataFrame({"y": heart.y, "h": heart.hospital}).groupby("h")["y"].mean()
        self.assertGreater(rates.loc[1], rates.drop(1).max() + 0.3)
        pipeline = heart.prefitted_pipeline
        check_is_fitted(pipeline)
        medians = np.nanmedian(heart.X.to_numpy(dtype=float), axis=0)
        self.assertTrue(np.allclose(pipeline.named_steps["impute"].statistics_, medians))   # fitted on every row

        diabetes = fd.make_model_data("diabetes", seed=3, leaks={"patient_overlap", "label_term"})
        folds = diabetes.leaky_folds
        self.assertEqual(len(folds), len(diabetes.X))
        spread = pd.DataFrame({"g": diabetes.groups, "f": folds}).groupby("g")["f"].nunique()
        sizes = diabetes.groups.value_counts()
        self.assertTrue((spread[sizes[sizes > 1].index] > 1).all())
        level = {f["name"]: f for f in diabetes.schema}[diabetes.planted["label_term"]["feature"]]["level"]
        with config.temporary(**fd.fake_settings("diabetes")):
            self.assertIn(level, config.require("DIABETES_LABEL_TERMS"))

    def test_leaky_folds_needs_a_repeated_group(self):
        folds = fd.leaky_folds(["a", "a", "b", "c", "c", "c"], n_folds=3, seed=1)
        self.assertGreater(len(set(folds[[0, 1]])), 1)
        self.assertGreater(len(set(folds[[3, 4, 5]])), 1)
        with self.assertRaises(ValueError):
            fd.leaky_folds(["a", "b", "c"])

    def test_fake_settings_fill_only_format_facts(self):
        for track in config.TRACKS:
            settings = fd.fake_settings(track)
            with config.temporary(**settings):
                for name in settings:
                    if name.endswith("CATEGORY_LEVELS"):
                        continue   # levels outside the fake data stay empty on purpose
                    config.require(name)
            for team_choice in ("MIN_CELL", "TRACK", "TARGET_UNITS", "DECISION_THRESHOLD"):
                self.assertNotIn(team_choice, settings)


class HygieneTests(unittest.TestCase):
    FILES = ("__init__.py", "config.py", "safe_output.py", "fake_data.py")

    def test_headers_follow_the_brief(self):
        root = Path(stage1.__file__).parent
        docs = {name: Path(root, name).read_text(encoding="utf-8") for name in self.FILES}
        docs["tests/__init__.py"] = tests_doc
        docs["tests/test_foundation.py"] = __doc__
        for name, text in docs.items():
            self.assertIn("Status: prep code written before kickoff, as inspiration. It isn't a design decision,\n"
                          "and nothing here is chosen for the team.", text, name)
            self.assertIn("Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,",
                          text, name)
            self.assertIn("Assumptions, unchecked until confirmed after kickoff:", text, name)
            self.assertIn("Open choices (settings with no default, in config.py):", text, name)

    def test_no_dashes_or_semicolons_in_comments_and_docstrings(self):
        root = Path(stage1.__file__).parent
        for name in self.FILES + ("tests/__init__.py", "tests/test_foundation.py"):
            path = Path(root, name)
            tree = ast.parse(path.read_text(encoding="utf-8"))
            prose = [ast.get_docstring(node, clean=False) or "" for node in ast.walk(tree)
                     if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))]
            with path.open("rb") as handle:
                prose += [t.string for t in tokenize.tokenize(handle.readline) if t.type == tokenize.COMMENT]
            for chunk in prose:
                for breaker in STYLE_BREAKERS:
                    self.assertNotIn(breaker, chunk, name)

    def test_generators_raise_no_future_warnings(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error", FutureWarning)
            fd.make_heart(seed=2, sizes={"train": 40, "validation": 10, "test": 10}, leaks=fd.HEART_LEAKS)
            fd.make_diabetes(seed=2, sizes={"train": 40, "validation": 10, "test": 10}, leaks=fd.DIABETES_LEAKS)
            leaks = set(fd.MODEL_LEAKS) - {"site_shortcut"} - (set() if HAVE_SKLEARN else {"prefit_preprocessing"})
            fd.make_model_data("diabetes", seed=2, n=80, leaks=leaks)
            with config.temporary(MIN_CELL=K):
                data = fd.make_heart(seed=2, sizes={"train": 40, "validation": 10, "test": 10}).tables["labs"]
                so.count_table(data, "unit")
                so.quantile_table(data, "value", by="test_name")


if __name__ == "__main__":
    unittest.main()
