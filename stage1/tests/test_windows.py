"""Tests for windows.py, on fake data only.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. These tests check that windows keep only rows
inside each window, count what they drop, join within a partition, and print no values.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * None beyond those in the modules under test.

Open choices (settings with no default, in config.py):
  * None. Tests fill open settings with made-up values through config.temporary(). The
    values in heart_choices() and diabetes_choices() are test inputs, not suggestions.

Run from the repo root:
    ~/.venvs/hdn-mirror/bin/python -m unittest discover -s stage1/tests -t .
"""
from __future__ import annotations

import ast
import contextlib
import io
import tokenize
import unittest
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import stage1
from stage1 import config, fake_data as fd, safe_output as so, windows as w

K = 10  # a made-up minimum cell size for tests, not a recommendation
SENTINELS = ("SENTINEL_ID_4821", "SENTINEL_NOTE_7310", "SENTINEL_TIME_9182", "987654.321")
STYLE_BREAKERS = ("—", "–", ";")  # em dash, en dash, semicolon
T0 = pd.Timestamp("2031-03-01T08:00:00Z")
PART = config.PARTITION_COLUMN


def capture(function, *args, **kwargs):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        result = function(*args, **kwargs)
    return result, out.getvalue()


def include(track, *tables):
    """An include dict with True for the named tables and False for the rest."""
    return {t: t in tables for t in config.info(f"{track.upper()}_INCLUDE_TABLES").default}


def heart_choices(**overrides):
    """Made-up settings for windowing fake heart data. Test inputs only."""
    values = dict(fd.fake_settings("heart"), MIN_CELL=K, HEART_INCLUDE_TABLES=include("heart", *config.info(
        "HEART_INCLUDE_TABLES").default), WINDOW_END_INCLUSIVE=False, MISSING_RESULT_TIME_RULE="drop")
    values.update(overrides)
    return values


def diabetes_choices(**overrides):
    """Made-up settings for windowing fake diabetes data. Test inputs only."""
    values = dict(fd.fake_settings("diabetes"), MIN_CELL=K,
                  DIABETES_INCLUDE_TABLES=include("diabetes", "encounters", "numeric_variables", "clinical_orders",
                                                  "medication_admin"),
                  WINDOW_END_INCLUSIVE=True, DIABETES_INDEX_HOURS=[24.0, 48.0], DIABETES_LOOKBACK_HOURS=24.0,
                  DIABETES_ALLOW_NEGATIVE_TIMES=False, DIABETES_LAB_LAG_HOURS=1.0)
    values.update(overrides)
    return values


def iso(hours, base=T0):
    return (base + pd.Timedelta(seconds=round(hours * 3600))).strftime(fd.TIME_FORMAT)


def tiny_heart(encounters=None, labs=(), vitals=()):
    """Hand-made heart tables shaped like loaded ones. encounters: (partition, id, hours from T0)."""
    encounters = encounters or [("train", "000101", 0.0), ("validation", "000101", 2400.0), ("train", "000202", 5.0)]
    enc = pd.DataFrame([{PART: p, "encounter_num": e, "hospital_num": 1,
                         "presentation_time": iso(h) if h is not None else np.nan, "age": 60, "sex": "F",
                         "income_quintile": 3.0} for p, e, h in encounters])
    lab_rows = [{PART: p, "encounter_num": e, "lab_id": f"{i:08d}", "test_name": "troponin I hs", "value": 5.0,
                 "unit": "ng/L", "collection_time": c, "result_available_time": r}
                for i, (p, e, c, r) in enumerate(labs)]
    vital_rows = [{PART: p, "encounter_num": e, "measurement_time": m, "vital_type": "heart_rate", "value": 80.0,
                   "unit": "beats/min"} for p, e, m in vitals]
    lab_columns = [PART, "encounter_num", "lab_id", "test_name", "value", "unit", "collection_time",
                   "result_available_time"]
    vital_columns = [PART, "encounter_num", "measurement_time", "vital_type", "value", "unit"]
    return {"encounters": enc, "labs": pd.DataFrame(lab_rows, columns=lab_columns),
            "vitals": pd.DataFrame(vital_rows, columns=vital_columns)}


def tiny_settings(**overrides):
    values = dict(HEART_TIMESTAMP_FORMAT="ISO8601", MIN_CELL=K, WINDOW_END_INCLUSIVE=False,
                  MISSING_RESULT_TIME_RULE="drop", HEART_INCLUDE_TABLES=include("heart", "encounters", "labs", "vitals"))
    values.update(overrides)
    return values


class HeartWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.leaky = fd.make_heart(seed=11, leaks=("outside_window",))

    def test_every_missing_setting_is_named_in_one_error(self):
        with self.assertRaises(config.MissingSettingError) as ctx:
            w.window_tables(self.leaky.tables, track="heart")
        text = str(ctx.exception)
        for name in ("HEART_INCLUDE_TABLES", "'labs'", "HEART_TIMESTAMP_FORMAT", "WINDOW_END_INCLUSIVE",
                     "MISSING_RESULT_TIME_RULE"):
            self.assertIn(name, text)

    def test_planted_rows_outside_the_window_are_dropped_and_counted(self):
        planted = self.leaky.planted["outside_window"]
        with config.temporary(**heart_choices(LAB_TIME_COLUMN="collection_time")):
            windowed = w.window_tables(self.leaky.tables, track="heart")
        labs, vitals = windowed.report["windows"]["labs"], windowed.report["windows"]["vitals"]
        self.assertEqual(labs["after_end"], planted["labs_after"])
        self.assertEqual(labs["before_start"], planted["labs_before"])
        self.assertEqual(vitals["before_start"], planted["vitals_before"])
        self.assertEqual(vitals["after_end"], 0)
        self.assertEqual(sum(labs.values()), len(self.leaky.tables["labs"]))
        self.assertEqual(w.rows_outside_window(windowed), {t: 0 for t in ("labs", "vitals", "imaging", "ecg")})
        for table in ("labs", "vitals", "imaging", "ecg"):
            hours = windowed.tables[table][w.HOURS_FROM_INDEX]
            self.assertTrue(((hours >= 0) & (hours < 6)).all(), table)

    def test_the_recheck_catches_a_row_moved_outside(self):
        data = fd.make_heart(seed=4, sizes={"train": 40, "validation": 10, "test": 10})
        with config.temporary(**heart_choices()):
            windowed = w.window_tables(data.tables, track="heart")
        vitals = windowed.tables["vitals"]
        vitals.loc[vitals.index[:2], w.HOURS_FROM_INDEX] = [6.0, -0.01]   # the end is exclusive here
        self.assertEqual(w.rows_outside_window(windowed)["vitals"], 2)

    def test_window_edges_follow_the_settings(self):
        hours = (-0.5, 0.0, 3.0, 6.0, 6.0 + 1 / 3600)
        tables = tiny_heart(vitals=[("train", "000101", iso(h)) for h in hours])

        def kept(**settings):
            with config.temporary(**tiny_settings(**settings)):
                frame = w.window_tables(tables, track="heart").tables["vitals"]
            return sorted(round(h, 4) for h in frame[w.HOURS_FROM_INDEX])

        self.assertEqual(kept(), [0.0, 3.0])
        self.assertEqual(kept(WINDOW_END_INCLUSIVE=True), [0.0, 3.0, 6.0])
        self.assertEqual(kept(HEART_WINDOW_LOOKBACK_HOURS=1.0), [-0.5, 0.0, 3.0])
        self.assertEqual(kept(HEART_WINDOW_HOURS=3.0, WINDOW_END_INCLUSIVE=True), [0.0, 3.0])

    def test_lab_time_choice_is_counted_and_switchable(self):
        labs = [("train", "000101", iso(-1.0), iso(0.5)),    # collected before, known inside
                ("train", "000101", iso(5.5), iso(6.5)),     # collected inside, known after
                ("train", "000101", iso(1.0), iso(2.0)),     # inside by both
                ("train", "000101", iso(-3.0), iso(-2.0))]   # outside by both
        tables = tiny_heart(labs=labs)
        with config.temporary(**tiny_settings()):
            by_result = w.window_tables(tables, track="heart")
        with config.temporary(**tiny_settings(LAB_TIME_COLUMN="collection_time")):
            by_collection = w.window_tables(tables, track="heart")
        choice = by_result.report["lab_times"]
        self.assertEqual((choice["inside_by_both"], choice["inside_by_result_only"],
                          choice["inside_by_collection_only"], choice["outside_by_both"]), (1, 1, 1, 1))
        self.assertEqual(by_collection.report["lab_times"], choice)
        self.assertEqual(sorted(by_result.tables["labs"]["lab_id"]), ["00000000", "00000002"])
        self.assertEqual(sorted(by_collection.tables["labs"]["lab_id"]), ["00000001", "00000002"])
        self.assertEqual(set(by_collection.tables["labs"][w.TIME_SOURCE]), {"collection_time"})
        with config.temporary(MIN_CELL=1):
            table = w.report_tables(by_result)["lab_times"]
        self.assertEqual(int(table.loc[0, "changed_by_lab_time_column"]), 2)

    def test_missing_result_times_follow_the_rule(self):
        labs = [("train", "000101", iso(1.0), np.nan),        # result missing, collection inside
                ("train", "000101", iso(2.0), "not a time"),  # result unparseable
                ("train", "000101", iso(3.0), iso(3.5))]
        tables = tiny_heart(labs=labs)
        with config.temporary(**tiny_settings(MISSING_RESULT_TIME_RULE="drop")):
            dropped = w.window_tables(tables, track="heart")
        with config.temporary(**tiny_settings(MISSING_RESULT_TIME_RULE="collection_time")):
            fallback = w.window_tables(tables, track="heart")
        self.assertEqual(dropped.report["windows"]["labs"]["dropped_no_result_time"], 2)
        self.assertEqual(list(dropped.tables["labs"]["lab_id"]), ["00000002"])
        self.assertEqual(dropped.report["parse"][("labs", "result_available_time")],
                         {"parsed_with_zone": 1, "parsed_without_zone": 0, "missing": 1, "unparseable": 1})
        kept = fallback.tables["labs"].sort_values("lab_id")
        self.assertEqual(list(kept["lab_id"]), ["00000000", "00000001", "00000002"])
        self.assertEqual(list(kept[w.TIME_SOURCE]), ["collection_time", "collection_time", "result_available_time"])
        self.assertEqual(list(kept[w.HOURS_FROM_INDEX]), [1.0, 2.0, 3.5])
        with config.temporary(**tiny_settings(MISSING_RESULT_TIME_RULE=None)):
            with self.assertRaises(config.MissingSettingError) as ctx:
                w.window_tables(tables, track="heart")
        self.assertIn("MISSING_RESULT_TIME_RULE", str(ctx.exception))
        with config.temporary(**tiny_settings(MISSING_RESULT_TIME_RULE=None, LAB_TIME_COLUMN="collection_time")):
            w.window_tables(tables, track="heart")   # the rule isn't needed when labs use collection_time

    def test_parse_failures_are_counted_without_echoing_the_text(self):
        data = fd.make_heart(seed=11, sizes={"train": 60, "validation": 20, "test": 20}, unparseable_times=3)
        with config.temporary(**heart_choices(LAB_TIME_COLUMN="collection_time")):
            windowed = w.window_tables(data.tables, track="heart")
            printed = capture(w.print_report, windowed)[1]
        self.assertEqual(windowed.report["parse"][("labs", "collection_time")]["unparseable"], 3)
        self.assertEqual(windowed.report["windows"]["labs"]["no_usable_time"], 3)
        self.assertNotIn(fd.BAD_TIME, printed)

    def test_parse_times_uses_one_explicit_utc_format(self):
        values = pd.Series(["2031-01-01T00:00:00Z", "2031-01-01T02:00:00+02:00", "2031-01-01T00:00:00", " ",
                            np.nan, "01/02/2031"], dtype=object)
        times, counts = w.parse_times(values, "ISO8601")
        self.assertEqual(counts, {"parsed_with_zone": 2, "parsed_without_zone": 1, "missing": 2, "unparseable": 1})
        self.assertEqual(str(times.dtype), "datetime64[ns, UTC]")   # the same in pandas 2.2 and 3
        self.assertEqual(len(set(times.dropna())), 1)   # all three name the same UTC instant
        strict, counts = w.parse_times(values, "%Y-%m-%dT%H:%M:%SZ")
        self.assertEqual(counts["parsed_with_zone"] + counts["parsed_without_zone"], 1)   # no guessing
        with self.assertRaises(config.MissingSettingError):
            w.parse_times(values)                        # HEART_TIMESTAMP_FORMAT is open

    def test_a_time_without_a_zone_after_an_offset_stays_utc(self):
        # In pandas 2.2.0, one to_datetime(format="ISO8601", utc=True) call reads these naive
        # times in the -05:00 offset of the first value, 5 hours off. Parsing apart avoids it.
        values = pd.Series(["2030-12-31T19:00:00-05:00", "2031-01-01T00:00:00", "2031-01-01T06:00:00"])
        times, _ = w.parse_times(values, "ISO8601")
        hours = (times - pd.Timestamp("2031-01-01T00:00:00Z")).dt.total_seconds() / 3600
        self.assertEqual(list(hours), [0.0, 0.0, 6.0])

    def test_keys_join_within_a_partition(self):
        tables = tiny_heart(labs=[("validation", "000101", iso(2401.0), iso(2401.5)),
                                  ("train", "000101", iso(1.0), iso(1.5))])
        with config.temporary(**tiny_settings()):
            windowed = w.window_tables(tables, track="heart")
        labs = windowed.tables["labs"].sort_values(PART).reset_index(drop=True)
        self.assertEqual(list(labs[w.HOURS_FROM_INDEX]), [1.5, 1.5])
        points = windowed.points
        for _, row in labs.iterrows():
            point = points.iloc[int(row[w.POINT_ROW])]
            self.assertEqual((point[PART], point["encounter_num"]), (row[PART], row["encounter_num"]))

    def test_ids_must_be_text_and_errors_hold_no_values(self):
        tables = tiny_heart(labs=[("train", "000101", iso(1.0), iso(1.5))])
        tables["labs"]["encounter_num"] = [987654321]
        with config.temporary(**tiny_settings()):
            with self.assertRaises(w.WindowError) as ctx:
                w.window_tables(tables, track="heart")
        self.assertIn("encounter_num in labs isn't text", str(ctx.exception))
        self.assertNotIn("987654321", str(ctx.exception))

    def test_repeated_keys_stop_and_unmatched_rows_are_counted(self):
        tables = tiny_heart(encounters=[("train", SENTINELS[0], 0.0), ("train", SENTINELS[0], 1.0)])
        with config.temporary(**tiny_settings()):
            with self.assertRaises(w.WindowError) as ctx:
                w.window_tables(tables, track="heart")
        self.assertIn("repeat a key", str(ctx.exception))
        self.assertNotIn(SENTINELS[0], str(ctx.exception))
        tables = tiny_heart(labs=[("train", "999999", iso(1.0), iso(1.5)), ("test", "000101", iso(1.0), iso(1.5))])
        with config.temporary(**tiny_settings()):
            windowed = w.window_tables(tables, track="heart")
        self.assertEqual(windowed.report["windows"]["labs"]["no_encounter"], 2)
        self.assertEqual(len(windowed.tables["labs"]), 0)

    def test_include_switches_decide_the_tables(self):
        data = fd.make_heart(seed=4, sizes={"train": 40, "validation": 10, "test": 10})
        chosen = include("heart", "encounters", "labs", "comorbidities", "presenting_complaint")
        with config.temporary(**heart_choices(HEART_INCLUDE_TABLES=chosen)):
            windowed = w.window_tables(data.tables, track="heart")
        self.assertEqual(set(windowed.tables), {"encounters", "labs", "comorbidities", "presenting_complaint"})
        self.assertEqual(len(windowed.tables["comorbidities"]), len(data.tables["comorbidities"]))   # untimed, unfiltered
        self.assertIn(w.ENCOUNTER_ROW, windowed.tables["presenting_complaint"].columns)
        self.assertTrue(any("labels" in note for note in windowed.notes))
        no_vitals = {k: v for k, v in data.tables.items() if k != "vitals"}
        with config.temporary(**heart_choices()):
            with self.assertRaises(w.WindowError) as ctx:
                w.window_tables(no_vitals, track="heart")
        self.assertIn("vitals", str(ctx.exception))

    def test_encounters_without_an_index_time_keep_their_point(self):
        tables = tiny_heart(encounters=[("train", "000101", None), ("train", "000202", 0.0)],
                            labs=[("train", "000101", iso(1.0), iso(1.5)), ("train", "000202", iso(1.0), iso(1.5))])
        with config.temporary(**tiny_settings()):
            windowed = w.window_tables(tables, track="heart")
        self.assertEqual(len(windowed.points), 2)
        self.assertEqual(windowed.report["points"], {"with_index_time": 1, "without_index_time": 1})
        self.assertEqual(windowed.report["windows"]["labs"]["no_index"], 1)
        self.assertEqual(list(windowed.tables["labs"]["encounter_num"]), ["000202"])

    def test_several_ecgs_for_one_encounter_are_kept_and_noted(self):
        data = fd.make_heart(seed=4, sizes={"train": 40, "validation": 10, "test": 10})
        tables = dict(data.tables)
        ecg = tables["ecg"]
        tables["ecg"] = pd.concat([ecg, ecg.iloc[:12]], ignore_index=True)
        with config.temporary(**heart_choices()):
            windowed = w.window_tables(tables, track="heart")
        self.assertEqual(len(windowed.tables["ecg"]), len(tables["ecg"]))
        self.assertTrue(any(note.startswith("ecg: 12 points") for note in windowed.notes))


def tiny_diabetes(numeric=(), orders=()):
    """Hand-made diabetes tables. numeric: (partition, encounter, hours). orders: the same."""
    enc = pd.DataFrame({PART: ["train", "validation", "train"], "ENCOUNTER_NUM": ["000301", "000301", "000302"],
                        "PATIENT_DK": ["0000777", "0000777", "0000888"], "age": [60, 65, 70], "gender": [0, 1, 0]})
    num = pd.DataFrame([{PART: p, "ENCOUNTER_NUM": e, "variable": "lab_glucose", "time": t, "numeric_value": 6.0}
                        for p, e, t in numeric], columns=[PART, "ENCOUNTER_NUM", "variable", "time", "numeric_value"])
    order_rows = pd.DataFrame([{PART: p, "ENCOUNTER_NUM": e, "order_name": "order_fake", "type": "fake",
                                "start_time": t, "end_time": np.nan} for p, e, t in orders],
                              columns=[PART, "ENCOUNTER_NUM", "order_name", "type", "start_time", "end_time"])
    return {"encounters": enc, "numeric_variables": num, "clinical_orders": order_rows}


def tiny_diabetes_settings(**overrides):
    values = dict(MIN_CELL=K, DIABETES_INCLUDE_TABLES=include("diabetes", "encounters", "numeric_variables",
                                                               "clinical_orders"),
                  WINDOW_END_INCLUSIVE=True, DIABETES_INDEX_HOURS=12.0, DIABETES_LOOKBACK_HOURS=13.0,
                  DIABETES_ALLOW_NEGATIVE_TIMES=True, DIABETES_LAB_LAG_HOURS=0.0)
    values.update(overrides)
    return values


class DiabetesWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.leaky = fd.make_diabetes(seed=21, leaks=("outside_window",))

    def test_points_one_or_more_per_encounter(self):
        encounters = self.leaky.tables["encounters"]
        with config.temporary(DIABETES_INDEX_HOURS=[12.0, 24.0, 36.0]):
            points = w.diabetes_points(encounters)
        self.assertEqual(len(points), 3 * len(encounters))
        self.assertEqual(list(points[w.POINT_COLUMN][:3]), [0, 1, 2])
        self.assertEqual(list(points[w.INDEX_HOURS][:3]), [12.0, 24.0, 36.0])
        self.assertEqual(points["PATIENT_DK"].iloc[0], encounters["PATIENT_DK"].iloc[0])
        self.assertEqual(len(w.diabetes_points(encounters, 6.0)), len(encounters))
        for bad in ([12.0, 12.0], [float("nan")], []):
            with self.assertRaises(w.WindowError):
                w.diabetes_points(encounters, bad)

    def test_custom_points_are_checked(self):
        tables = tiny_diabetes(numeric=[("train", "000301", 5.0)])
        good = pd.DataFrame({PART: ["train", "train"], "ENCOUNTER_NUM": ["000301", "000301"], "point": [0, 1],
                             "index_hours": [6.0, 30.0]})
        with config.temporary(**tiny_diabetes_settings(DIABETES_INDEX_HOURS=None)):
            windowed = w.window_tables(tables, track="diabetes", points=good)
            self.assertEqual(len(windowed.points), 2)
            self.assertEqual(list(windowed.points["PATIENT_DK"]), ["0000777", "0000777"])
            for bad in (good.assign(index_hours=[6.0, np.nan]), good.assign(point=[0, 0]),
                        good.assign(ENCOUNTER_NUM=["000301", "999999"])):
                with self.assertRaises(w.WindowError):
                    w.window_tables(tables, track="diabetes", points=bad)

    def test_lookback_negative_times_lag_and_end(self):
        hours = (-3.0, -1.0, 0.5, 11.5, 12.0, 12.5)
        tables = tiny_diabetes(numeric=[("train", "000301", h) for h in hours],
                               orders=[("train", "000301", h) for h in hours])

        def kept(table="numeric_variables", **settings):
            with config.temporary(**tiny_diabetes_settings(**settings)):
                windowed = w.window_tables(tables, track="diabetes")
            frame = windowed.tables[table]
            column = "time" if table == "numeric_variables" else "start_time"
            return sorted(frame[column]), windowed.report["windows"][table]

        self.assertEqual(kept()[0], [-1.0, 0.5, 11.5, 12.0])
        times, parts = kept(DIABETES_ALLOW_NEGATIVE_TIMES=False)
        self.assertEqual(times, [0.5, 11.5, 12.0])
        self.assertEqual(parts["negative_time"], 1)
        self.assertEqual(kept(WINDOW_END_INCLUSIVE=False)[0], [-1.0, 0.5, 11.5])
        times, parts = kept(DIABETES_LAB_LAG_HOURS=1.0)
        self.assertEqual(times, [-1.0, 0.5])
        self.assertEqual(parts["not_yet_known"], 2)
        self.assertEqual(kept("clinical_orders", DIABETES_LAB_LAG_HOURS=1.0)[0], [-1.0, 0.5, 11.5, 12.0])
        self.assertEqual(sum(parts.values()), len(hours))

    def test_planted_late_rows_are_dropped(self):
        with config.temporary(**diabetes_choices()):
            windowed = w.window_tables(self.leaky.tables, track="diabetes")
            later = w.window_tables(self.leaky.tables, track="diabetes", points=w.diabetes_points(
                self.leaky.tables["encounters"], 110.0))
        self.assertNotIn("lab_late_marker", set(windowed.tables["numeric_variables"]["variable"]))
        self.assertIn("lab_late_marker", set(later.tables["numeric_variables"]["variable"]))
        self.assertEqual(w.rows_outside_window(windowed), {t: 0 for t in windowed.time_columns})
        hours = windowed.tables["numeric_variables"][w.HOURS_FROM_INDEX]
        self.assertTrue(((hours >= -24.0) & (hours + 1.0 <= 0.0)).all())

    def test_patients_repeat_across_partitions_but_keys_hold(self):
        with config.temporary(**diabetes_choices()):
            windowed = w.window_tables(self.leaky.tables, track="diabetes")
        points = windowed.points
        spread = points.groupby("PATIENT_DK")[PART].nunique()
        self.assertGreater(int((spread > 1).sum()), 0)
        rows = windowed.tables["numeric_variables"]
        matched = points.iloc[rows[w.POINT_ROW].to_numpy()]
        self.assertTrue((matched[PART].to_numpy() == rows[PART].to_numpy()).all())
        self.assertTrue((matched["ENCOUNTER_NUM"].to_numpy() == rows["ENCOUNTER_NUM"].to_numpy()).all())
        self.assertTrue((matched[w.POINT_COLUMN].to_numpy() == rows[w.POINT_COLUMN].to_numpy()).all())

    def test_preprocessed_tables_are_refused(self):
        chosen = include("diabetes", "encounters", "numeric_timeseries_8hr")
        with config.temporary(**diabetes_choices(DIABETES_INCLUDE_TABLES=chosen)):
            with self.assertRaises(w.WindowError) as ctx:
                w.window_tables(self.leaky.tables, track="diabetes")
        self.assertIn("numeric_timeseries_8hr", str(ctx.exception))

    def test_baseline_with_negative_times_off_is_noted(self):
        tables = tiny_diabetes()
        tables["baseline"] = pd.DataFrame({PART: ["train"], "ENCOUNTER_NUM": ["000301"], "base_value": [1.0]})
        chosen = include("diabetes", "encounters", "baseline", "numeric_variables")
        with config.temporary(**tiny_diabetes_settings(DIABETES_INCLUDE_TABLES=chosen,
                                                       DIABETES_ALLOW_NEGATIVE_TIMES=False)):
            windowed = w.window_tables(tables, track="diabetes")
        self.assertTrue(any("baseline" in note for note in windowed.notes))


class WindowSourceTests(unittest.TestCase):
    """window_sources() feeds leakage_checks.check_outside_window(), which places rows by its own rules."""

    def check(self, windowed, **settings):
        from stage1 import leakage_checks as lc
        with config.temporary(**settings):
            return lc.check_outside_window(w.window_sources(windowed), track=windowed.track, show=False)

    def test_heart_sources_pass_the_window_check_and_catch_a_moved_time(self):
        data = fd.make_heart(seed=11, leaks=("outside_window",))
        for rule in ("drop", "collection_time"):
            with self.subTest(rule), config.temporary(**heart_choices(MISSING_RESULT_TIME_RULE=rule)):
                windowed = w.window_tables(data.tables, track="heart")
                sources = w.window_sources(windowed)
                self.assertEqual(set(sources), {"labs", "vitals", "imaging", "ecg"})
                for table, (event, index) in sources.items():
                    self.assertEqual(len(event), len(windowed.tables[table]))
                    self.assertEqual(len(index), len(windowed.tables[table]))
                    self.assertEqual(int(event.isna().sum()), 0)
                self.assertEqual(self.check(windowed, **heart_choices()).status, "passed")
        vitals = windowed.tables["vitals"]
        start = windowed.points[w.INDEX_TIME].iloc[int(vitals[w.POINT_ROW].iloc[0])]
        vitals.loc[vitals.index[0], "measurement_time"] = (start + pd.Timedelta(hours=7)).strftime(fd.TIME_FORMAT)
        from stage1 import leakage_checks as lc
        with self.assertRaises(lc.LeakageStop):
            self.check(windowed, **heart_choices())

    def test_diabetes_sources_and_the_check_share_the_lagged_tables(self):
        data = fd.make_diabetes(seed=21, leaks=("outside_window",))
        both = ("numeric_variables", "clinical_orders")
        for lagged in (("numeric_variables",), both):
            settings = diabetes_choices(DIABETES_LAGGED_TABLES=lagged)
            with self.subTest(lagged), config.temporary(**settings):
                windowed = w.window_tables(data.tables, track="diabetes")
                self.assertEqual(windowed.lags["clinical_orders"], 1.0 if "clinical_orders" in lagged else 0.0)
                self.assertEqual(self.check(windowed, **settings).status, "passed")
        orders = windowed.tables["clinical_orders"]
        self.assertTrue((orders[w.HOURS_FROM_INDEX] + 1.0 <= 0.0).all())


class EdgeRuleTests(unittest.TestCase):
    """Rows exactly at a window edge, with hour values in 2 decimals or whole minutes.

    Such values aren't exact in binary, so an offset at an edge lands a rounding error
    either side of it. This module and leakage_checks.check_outside_window() should still
    agree on every such row.
    """

    def check_status(self, windowed, **settings):
        """The window check's status on this module's kept rows: passed, or stopped."""
        from stage1 import leakage_checks as lc
        with config.temporary(**settings):
            try:
                return lc.check_outside_window(w.window_sources(windowed), track=windowed.track, show=False).status
            except lc.LeakageStop:
                return "stopped"

    def placed(self, times, **settings):
        """Window made-up numeric rows of one encounter at index hour 24. Returns (kept times, check status)."""
        chosen = tiny_diabetes_settings(**{"DIABETES_INDEX_HOURS": 24.0, "DIABETES_LOOKBACK_HOURS": 24.0, **settings})
        with config.temporary(**chosen):
            windowed = w.window_tables(tiny_diabetes(numeric=[("train", "000301", t) for t in times]),
                                       track="diabetes")
        self.assertEqual(w.rows_outside_window(windowed), {t: 0 for t in windowed.time_columns})
        return set(windowed.tables["numeric_variables"]["time"]), self.check_status(windowed, **chosen)

    def test_the_edge_functions_count_rounding_as_on_the_edge(self):
        self.assertTrue(w.after_end(23.7 - 24.0 + 0.3, 0.0, False))   # on an excluded end
        self.assertFalse(w.after_end(23.3 - 24.0 + 0.7, 0.0, True))   # on an included end
        self.assertFalse(w.before_start(22.7 - 24.0, -1.3))           # on the start, which is inside
        self.assertTrue(w.after_end(0.01, 0.0, True))
        self.assertFalse(w.after_end(-0.01, 0.0, False))
        self.assertTrue(w.before_start(-24.01, -24.0))
        self.assertFalse(w.after_end(np.nan, 0.0, False) or w.before_start(np.nan, 0.0))   # missing is neither

    def test_a_row_at_the_end_follows_the_end_rule_after_rounding(self):
        cases = [(0.1, 23.9), (0.3, 23.7), (0.7, 23.3), (1.3, 22.7),                      # (lag, time) in 2 decimals
                 (20 / 60, (24 * 60 - 20) / 60), (40 / 60, (24 * 60 - 40) / 60)]         # whole minutes
        for lag, edge in cases:
            for inclusive in (False, True):
                with self.subTest(lag=lag, inclusive=inclusive):
                    kept, status = self.placed([edge, 10.0], WINDOW_END_INCLUSIVE=inclusive,
                                               DIABETES_LAB_LAG_HOURS=lag)
                    self.assertEqual(edge in kept, inclusive)
                    self.assertIn(10.0, kept)
                    self.assertEqual(status, "passed")

    def test_a_row_at_the_lookback_start_is_inside_after_rounding(self):
        for lookback, edge in ((1.3, 22.7), (0.3, 23.7), (0.1, 23.9), (20 / 60, (24 * 60 - 20) / 60)):
            with self.subTest(lookback=lookback):
                kept, status = self.placed([edge, 23.99], DIABETES_LOOKBACK_HOURS=lookback)
                self.assertIn(edge, kept)
                self.assertEqual(status, "passed")

    def test_heart_times_microseconds_from_the_end_agree_with_the_check(self):
        end = (T0 + pd.Timedelta(hours=6) - pd.Timedelta(microseconds=1)).isoformat()
        tables = tiny_heart(vitals=[("train", "000101", end), ("train", "000101", iso(3.0))])
        with config.temporary(**tiny_settings()):
            windowed = w.window_tables(tables, track="heart")
        self.assertEqual(len(windowed.tables["vitals"]), 1)   # within EDGE_HOURS of an excluded end
        self.assertEqual(w.rows_outside_window(windowed)["vitals"], 0)
        self.assertEqual(self.check_status(windowed, **tiny_settings()), "passed")

    def test_the_lookback_applies_to_when_a_value_was_measured_in_both_modules(self):
        chosen = tiny_diabetes_settings(DIABETES_INDEX_HOURS=24.0, DIABETES_LOOKBACK_HOURS=24.0,
                                        DIABETES_LAB_LAG_HOURS=1.0)
        with config.temporary(**chosen):
            windowed = w.window_tables(tiny_diabetes(numeric=[("train", "000301", 5.0), ("train", "000301", 10.0)]),
                                       track="diabetes")
        kept = windowed.tables["numeric_variables"]
        kept.loc[0, ["time", w.HOURS_FROM_INDEX]] = [-0.5, -24.5]   # measured 24.5 h before, known 23.5 h before
        self.assertEqual(w.rows_outside_window(windowed)["numeric_variables"], 1)
        self.assertEqual(self.check_status(windowed, **chosen), "stopped")


class ReportAndSafetyTests(unittest.TestCase):
    def test_report_tables_are_aggregate_and_suppress_small_counts(self):
        tables = tiny_heart(labs=[("train", "000101", iso(1.0), iso(1.5))] * 3)
        with config.temporary(**tiny_settings()):
            windowed = w.window_tables(tables, track="heart")
            reports = w.report_tables(windowed)
            printed = capture(w.print_report, windowed)[1]
        for table in reports.values():
            self.assertTrue(so.is_aggregate(table))
        labs = reports["windows"].set_index("table").loc["labs"]
        self.assertEqual(labs["inside"], so.SUPPRESSED)
        self.assertEqual(labs["total"], so.SUPPRESSED)
        self.assertIn("Rows inside and outside the windows", printed)

    def test_no_value_id_time_or_text_reaches_any_output(self):
        data = fd.make_heart(seed=5, sizes={"train": 60, "validation": 20, "test": 20})
        tables = {name: frame.copy() for name, frame in data.tables.items()}
        tables["encounters"].loc[0, "encounter_num"] = SENTINELS[0]
        tables["labs"].loc[0, "collection_time"] = SENTINELS[2]
        tables["labs"].loc[1, "value"] = float(SENTINELS[3])
        tables["presenting_complaint"].loc[0, "complaint_text"] = SENTINELS[1]
        printed = []
        with config.temporary(**heart_choices(LAB_TIME_COLUMN="collection_time")):
            windowed = w.window_tables(tables, track="heart")
            printed.append(capture(w.print_report, windowed)[1])
            printed.append(repr(windowed))
            broken = dict(tables, encounters=pd.concat([tables["encounters"], tables["encounters"].iloc[:1]]))
            with self.assertRaises(w.WindowError) as ctx:
                w.window_tables(broken, track="heart")
            printed.append(str(ctx.exception))
            bad_ids = dict(tables, labs=tables["labs"].assign(encounter_num=np.arange(len(tables["labs"]))))
            with self.assertRaises(w.WindowError) as ctx:
                w.window_tables(bad_ids, track="heart")
            printed.append(str(ctx.exception))
        everything = "\n".join(printed)
        for sentinel in SENTINELS:
            self.assertNotIn(sentinel, everything)

    def test_count_text_hides_small_counts(self):
        with config.temporary(MIN_CELL=K):
            self.assertEqual(w.count_text(3), "fewer than 10")
            self.assertEqual(w.count_text(0), "0")
            self.assertEqual(w.count_text(25), "25")
        self.assertEqual(w.count_text(3), "some")   # MIN_CELL has no value yet

    def test_windows_repeat_exactly(self):
        data = fd.make_heart(seed=8, sizes={"train": 40, "validation": 10, "test": 10})
        with config.temporary(**heart_choices()):
            first = w.window_tables(data.tables, track="heart")
            second = w.window_tables(data.tables, track="heart")
        pd.testing.assert_frame_equal(first.points, second.points)
        for table in first.tables:
            pd.testing.assert_frame_equal(first.tables[table], second.tables[table])
        self.assertEqual(first.report, second.report)

    def test_no_future_or_chained_assignment_warnings(self):
        heart = fd.make_heart(seed=2, sizes={"train": 40, "validation": 10, "test": 10}, leaks=fd.HEART_LEAKS)
        diabetes = fd.make_diabetes(seed=2, sizes={"train": 40, "validation": 10, "test": 10},
                                    leaks=fd.DIABETES_LEAKS)
        with warnings.catch_warnings():
            warnings.simplefilter("error", FutureWarning)
            if hasattr(pd.errors, "SettingWithCopyWarning"):
                warnings.simplefilter("error", pd.errors.SettingWithCopyWarning)
            with config.temporary(**heart_choices(MISSING_RESULT_TIME_RULE="collection_time")):
                capture(w.print_report, w.window_tables(heart.tables, track="heart"))
            with config.temporary(**diabetes_choices()):
                capture(w.print_report, w.window_tables(diabetes.tables, track="diabetes"))


class HygieneTests(unittest.TestCase):
    FILES = ("windows.py", "features.py", "tests/test_windows.py", "tests/test_features.py")

    def test_headers_follow_the_brief(self):
        root = Path(stage1.__file__).parent
        for name in self.FILES:
            text = Path(root, name).read_text(encoding="utf-8")
            self.assertIn("Status: prep code written before kickoff, as inspiration. It isn't a design decision,\n"
                          "and nothing here is chosen for the team.", text, name)
            self.assertIn("Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,",
                          text, name)
            self.assertIn("Assumptions, unchecked until confirmed after kickoff:", text, name)
            self.assertIn("Open choices (settings with no default, in config.py):", text, name)

    def test_no_dashes_or_semicolons_in_prose(self):
        root = Path(stage1.__file__).parent
        for name in self.FILES:
            path = Path(root, name)
            tree = ast.parse(path.read_text(encoding="utf-8"))
            prose = [ast.get_docstring(node, clean=False) or "" for node in ast.walk(tree)
                     if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))]
            with path.open("rb") as handle:
                prose += [t.string for t in tokenize.tokenize(handle.readline) if t.type == tokenize.COMMENT]
            if not name.startswith("tests/"):   # error messages are prose too
                prose += [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)
                          and isinstance(node.value, str) and " " in node.value]
            for chunk in prose:
                for breaker in STYLE_BREAKERS:
                    self.assertNotIn(breaker, chunk, name)


if __name__ == "__main__":
    unittest.main()
