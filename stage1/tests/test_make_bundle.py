"""Tests for make_bundle.py and stage1_notebook.py: the bundle's JSON, its files, and the dry run.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. These tests check that the bundle is a valid
notebook whose cells reproduce every file exactly, and that the notebook's cells run end
to end on fake data for both tracks without printing planted IDs or note text. Each
track also runs with the other values of its made-up choices, and diabetes runs with its
fake label inside encounters. The dry run keeps its own seed whatever SEED the session
holds, and one invented reading repeated across prediction points stops the export.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * IPython's %%writefile in HDN writes a cell's text as IPython 9.19.1 does here
    (pending HDN check).

Open choices (settings with no default, in config.py):
  * None. The dry run fills open settings with made-up values that last only for the run.

Run from the repo root:
    ~/.venvs/hdn-mirror/bin/python -m unittest discover -s stage1/tests -t .
"""
from __future__ import annotations

import ast
import contextlib
import importlib.util
import io
import json
import os
import re
import tempfile
import tokenize
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

import stage1
from stage1 import config, fake_data as fd, make_bundle as mb

HAVE_MODEL_DEPS = all(importlib.util.find_spec(name) for name in ("sklearn", "statsmodels", "scipy"))
needs_model_deps = unittest.skipUnless(HAVE_MODEL_DEPS, "the notebook's cells need scikit-learn and statsmodels")
HAVE_IPYTHON = importlib.util.find_spec("IPython") is not None
ROOT = Path(stage1.__file__).resolve().parent
SENTINEL_ID = "SENTINEL_ID_4821"
SENTINEL_NOTE = "SENTINEL_NOTE_7310"
SENTINEL_VALUE = "987654.321"
STYLE_BREAKERS = ("—", "–", ";")  # em dash, en dash, semicolon
CELL_TITLES = ("Versions", "Paths and settings", "Dry run on fake data", "Data loading", "Explore checks", "Windows",
               "Features", "Splits", "Leakage checks", "Models with the baselines", "Ablation",
               "Evaluation against the benchmark", "Calibration", "Subgroups", "Test-set scoring",
               "Export through the linear JSON route", "Run summary")


def capture(function, *args, **kwargs):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        result = function(*args, **kwargs)
    return result, out.getvalue()


def source_of(cell):
    return "".join(cell["source"])


def writefile_cells(notebook):
    cells = {}
    for cell in notebook["cells"]:
        text = source_of(cell)
        if cell["cell_type"] == "code" and text.startswith("%%writefile "):
            first, _, body = text.partition("\n")
            cells[first[len("%%writefile "):]] = body
    return cells


class NotebookCellTests(unittest.TestCase):
    def test_seventeen_cells_in_the_briefs_order(self):
        cells = mb.notebook_cells()
        self.assertEqual([c.number for c in cells], list(range(1, 18)))
        for cell, title in zip(cells, CELL_TITLES):
            self.assertTrue(cell.title.startswith(title), cell.title)

    def test_each_cell_starts_with_one_plain_line(self):
        for cell in mb.notebook_cells():
            first = cell.source.splitlines()[0]
            with self.subTest(cell.number):
                self.assertTrue(first.startswith("# "), first)
                self.assertIn("Before moving on:", first)
                compile(cell.source, f"cell {cell.number}", "exec")

    def test_cells_are_the_files_text(self):
        text = (ROOT / mb.NOTEBOOK_FILE).read_text(encoding="utf-8")
        for cell in mb.notebook_cells():
            self.assertIn(f"# %% {cell.number}. {cell.title}\n{cell.source}", text + "\n")

    def test_markers_need_numbers_in_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "cells.py")
            path.write_text("# %% 1. One\nx = 1\n# %% 3. Three\ny = 2\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                mb.notebook_cells(path)
            path.write_text("# %% untitled\nx = 1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                mb.notebook_cells(path)


class BundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.notebook = mb.build_notebook()

    def test_the_bundle_is_valid_notebook_json(self):
        text = json.dumps(self.notebook, indent=1, ensure_ascii=False)
        loaded = json.loads(text)
        self.assertEqual((loaded["nbformat"], loaded["nbformat_minor"]), (4, 4))
        self.assertEqual(loaded["metadata"]["kernelspec"]["name"], "python3")
        for cell in loaded["cells"]:
            self.assertIn(cell["cell_type"], ("code", "markdown"))
            self.assertIsInstance(cell["source"], list)
            self.assertTrue(all(isinstance(line, str) for line in cell["source"]))
            if cell["cell_type"] == "code":
                self.assertEqual((cell["outputs"], cell["execution_count"]), ([], None))

    def test_writefile_cells_reproduce_every_file_exactly(self):
        written = writefile_cells(self.notebook)
        self.assertEqual(list(written), [f"stage1/{name}" for name in mb.bundle_files()])
        for name in mb.bundle_files():
            with self.subTest(name):
                self.assertEqual(written[f"stage1/{name}"], (ROOT / name).read_text(encoding="utf-8"))

    def test_every_module_and_test_file_is_bundled(self):
        modules = {p.name for p in ROOT.glob("*.py")}
        self.assertEqual(modules - set(mb.BUNDLE_FILES), set())
        tests = {f"tests/{p.name}" for p in (ROOT / "tests").glob("*.py")}
        self.assertEqual(tests - set(mb.bundle_files()), set())
        self.assertFalse([n for n in mb.bundle_files(include_tests=False) if n.startswith("tests/")])

    def test_folders_come_first_and_notebook_cells_last(self):
        sources = [source_of(c) for c in self.notebook["cells"]]
        first_write = next(i for i, s in enumerate(sources) if s.startswith("%%writefile"))
        self.assertTrue(any("os.makedirs(\"stage1/tests\"" in s for s in sources[:first_write]))
        cells = mb.notebook_cells()
        tail = self.notebook["cells"][-2 * len(cells):]
        for (heading, code), cell in zip(zip(tail[::2], tail[1::2]), cells):
            self.assertEqual(source_of(heading), f"### {cell.number}. {cell.title}")
            self.assertEqual(source_of(code), cell.source)

    def test_write_bundle_and_the_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, printed = capture(mb.main, [tmp, "--no-tests", "--name", "check.ipynb"])
            self.assertEqual(path.name, "check.ipynb")
            loaded = json.loads(path.read_text(encoding="utf-8"))
            self.assertNotIn("stage1/tests/__init__.py", writefile_cells(loaded))
            self.assertIn("notebook cells", printed)
            with self.assertRaises(ValueError):
                mb.write_bundle(tmp, name="bundle.json")

    @unittest.skipUnless(HAVE_IPYTHON, "IPython isn't installed in this environment")
    def test_ipython_writefile_writes_each_file_byte_for_byte(self):
        previous_dir, previous_ipython = os.getcwd(), os.environ.get("IPYTHONDIR")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["IPYTHONDIR"] = str(Path(tmp, "ipython"))
            from traitlets.config import Config
            from IPython.core.interactiveshell import InteractiveShell
            settings = Config()
            settings.HistoryManager.enabled = False
            shell = InteractiveShell.instance(config=settings)
            work = Path(tmp, "work")
            work.mkdir()
            os.chdir(work)
            try:
                for cell in self.notebook["cells"]:
                    text = source_of(cell)
                    if cell["cell_type"] == "code" and (text.startswith("%%writefile") or "os.makedirs" in text):
                        result, _ = capture(shell.run_cell, text)
                        self.assertTrue(result.success)
                for name in mb.bundle_files():
                    self.assertEqual(Path(work, "stage1", name).read_bytes(), (ROOT / name).read_bytes(), name)
            finally:
                os.chdir(previous_dir)
                InteractiveShell.clear_instance()
                if previous_ipython is None:
                    os.environ.pop("IPYTHONDIR", None)
                else:
                    os.environ["IPYTHONDIR"] = previous_ipython


def planted_heart():
    """Fake heart files with a sentinel encounter ID, a sentinel note, and a sentinel lab value."""
    data = fd.make_heart(seed=5)
    files = dict(data.files)
    target = data.tables["encounters"].query("partition == 'train'")["encounter_num"].iloc[0]
    for (partition, table), text in data.files.items():
        frame = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
        if partition != "train" or "encounter_num" not in frame.columns:
            continue
        frame.loc[frame["encounter_num"] == target, "encounter_num"] = SENTINEL_ID
        if table == "presenting_complaint":
            frame.loc[frame["encounter_num"] == SENTINEL_ID, "complaint_text"] = f"{SENTINEL_NOTE} chest pain"
        if table == "labs":
            frame.loc[frame.index[0], "value"] = SENTINEL_VALUE
        files[(partition, table)] = frame.to_csv(index=False)
    return fd.FakeDataset("heart", data.tables, files, {})


def label_in_encounters():
    """The default fake diabetes files with fake_label moved into encounters. Test encounters get no label column."""
    data = fd.make_diabetes()
    files = {}
    for (partition, table), text in data.files.items():
        if table == "fake_labels":
            continue
        if table == "encounters" and (partition, "fake_labels") in data.files:
            frame = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
            labels = pd.read_csv(io.StringIO(data.files[(partition, "fake_labels")]), dtype=str,
                                 keep_default_na=False)
            text = frame.merge(labels, on="ENCOUNTER_NUM", how="left", validate="one_to_one").to_csv(index=False)
        files[(partition, table)] = text
    return fd.FakeDataset("diabetes", data.tables, files)


def repeated_reading(encounters=1):
    """The default fake diabetes files, where some train encounters' only glucose reading is a sentinel at hour 20.

    encounters: how many of the first train encounters with glucose readings get it. With prediction times 8 hours
    apart and a 24-hour lookback, each one's reading is the glucose summary of three prediction points.
    """
    data = fd.make_diabetes(seed=config.info("SEED").default)
    files = dict(data.files)
    numeric = pd.read_csv(io.StringIO(data.files[("train", "numeric_variables")]), dtype=str, keep_default_na=False)
    glucose = numeric["variable"] == "lab_glucose"
    readings = numeric[glucose].drop_duplicates("ENCOUNTER_NUM").iloc[:encounters]
    kept = numeric[~(glucose & numeric["ENCOUNTER_NUM"].isin(readings["ENCOUNTER_NUM"]))]
    readings = readings.assign(time="20.0", numeric_value=SENTINEL_VALUE)
    files[("train", "numeric_variables")] = pd.concat([kept, readings]).to_csv(index=False)
    return fd.FakeDataset("diabetes", data.tables, files)


# The other value of each two-valued choice that dry_run_settings() gives each track, so each branch runs on every
# track that reads it. Two exceptions: the include switches stay as dry_run_settings() sets them, and heart keeps
# CONVERT_UNITS True, since its fake labs mix units and cell 7 stops on mixed units without conversion. Diabetes
# converts into its fake source units, so the converter runs without changing a value. FINAL_MODEL and
# RECALIBRATION take pairs the default runs leave out: HGB with no recalibration for heart, and Platt folded into
# the logistic model for diabetes. A 0.3 h lag isn't a power-of-two fraction of an hour, so sums with it round, and
# the window filter and cell 9's outside_window check must still agree at the window's end. CV_REPEATS 1 and
# max_iter 10 only keep the test quick. All are made-up test inputs, not suggestions.
OTHER_BRANCHES = {
    "heart": {"FOLD_VALIDATION_INTO_CV": True, "CV_STRATIFY": False, "WINDOW_END_INCLUSIVE": True,
              "MISSING_RESULT_TIME_RULE": "drop", "ADD_MISSING_INDICATORS": False, "ADD_TIME_SINCE_LAST": False,
              "RECALIBRATION": "none", "FINAL_MODEL": "hgb",
              "HGB_PARAMS": {**config.info("HGB_PARAMS").default, "max_iter": 10}},
    "diabetes": {"FOLD_VALIDATION_INTO_CV": False, "CV_STRATIFY": True, "WINDOW_END_INCLUSIVE": False,
                 "DIABETES_LAB_LAG_HOURS": 0.3, "DIABETES_ALLOW_NEGATIVE_TIMES": True,
                 "ADD_MISSING_INDICATORS": True, "ADD_TIME_SINCE_LAST": True, "CONVERT_UNITS": True,
                 "TARGET_UNITS": dict(fd.fake_settings("diabetes")["DIABETES_SOURCE_UNITS"]),
                 "RECALIBRATION": "platt", "FINAL_MODEL": "logistic", "CV_REPEATS": 1},
}


@needs_model_deps
class DryRunTests(unittest.TestCase):
    def assert_every_cell_ran(self, table):
        self.assertEqual(list(table["cell"]), list(mb.DRY_RUN_CELLS))
        self.assertEqual(set(table["status"]), {"ran"})

    def test_both_tracks_run_end_to_end_and_settings_come_back(self):
        # SEED 5, as if cell 2 set it. When the dry run followed the session's SEED, it stopped both tracks at cell
        # 16: their fake slope features held more than the made-up EXPORT_DOMINANCE share. The dry run keeps SEED's
        # default from config.py now, so cell 2's SEED can't change what it tests.
        repo_files = set(os.listdir(Path.cwd()))
        with config.temporary(SEED=5):
            before = config.current_values()
            try:
                results, printed = capture(mb.dry_run)
            except mb.DryRunError as exc:   # it names the cell and shows no values
                self.fail(str(exc))
            self.assertEqual(config.current_values(), before)   # SEED is still 5
        self.assertEqual(set(results), set(config.TRACKS))
        for table in results.values():
            self.assert_every_cell_ran(table)
        self.assertEqual(set(os.listdir(Path.cwd())), repo_files)
        self.assertIn("Dry run on fake heart data", printed)
        self.assertIn("Dry run on fake diabetes data", printed)

    def test_the_other_branch_of_each_choice_runs_end_to_end(self):
        from stage1 import leakage_checks as lc
        made_up = mb.dry_run_settings

        def other(track, data_dir, output_dir, min_cell=mb.DRY_RUN_MIN_CELL):
            return {**made_up(track, data_dir, output_dir, min_cell), **OTHER_BRANCHES[track]}

        before, log = config.current_values(), lc.check_log()
        for track in config.TRACKS:
            with self.subTest(track), mock.patch.object(mb, "dry_run_settings", other):
                try:
                    results, _ = capture(mb.dry_run, track)
                except mb.DryRunError as exc:   # it names the cell and shows no values
                    self.fail(str(exc))
                self.assert_every_cell_ran(results[track])
        self.assertEqual(config.current_values(), before)
        self.assertEqual(lc.check_log(), log)

    def test_no_planted_id_note_or_value_reaches_the_output(self):
        made_up = mb.dry_run_settings

        def loose(track, data_dir, output_dir, min_cell=mb.DRY_RUN_MIN_CELL):
            # A made-up EXPORT_DOMINANCE, loose enough that cell 16 exports, so every cell's output is searched.
            # The planted lab value holds nearly all of its features' spread, so the dry run's own made-up rule
            # stops cell 16. test_models checks that refusal and the arithmetic that would give the value back.
            # Each heart group is one encounter in one row. One row, or a tied run of rows, then holds at most
            # (n - 1) / n of a feature's spread, about 0.9967 at this run's 300 rows, so 0.999 can't refuse.
            return {**made_up(track, data_dir, output_dir, min_cell), "EXPORT_DOMINANCE": {"values": 1, "share": 0.999}}

        with mock.patch.object(mb, "dry_run_settings", loose):
            results, printed = capture(mb.dry_run, "heart", show=True, dataset=planted_heart())
        self.assert_every_cell_ran(results["heart"])
        self.assertIn("Passed (outside_window)", printed)   # the cells' own output was captured too
        for sentinel in (SENTINEL_ID, SENTINEL_NOTE, SENTINEL_VALUE):
            self.assertNotIn(sentinel, printed)

    def test_the_dry_runs_output_dir_holds_no_row_level_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "run"

            def kept_folder(*args, **kwargs):   # the dry run's folder, kept until this test ends
                root.mkdir()
                return contextlib.nullcontext(str(root))

            with mock.patch.object(mb.tempfile, "TemporaryDirectory", kept_folder):
                capture(mb.dry_run, "heart")
            test_ids = set(pd.read_csv(root / "data" / "test" / "encounters.csv", dtype=str)["encounter_num"])
            outputs = [p for p in (root / "outputs").rglob("*") if p.is_file()]
            self.assertIn("run_summary.txt", {p.name for p in outputs})
            hits = {}
            for path in outputs:   # whole tokens only, so digits inside a decimal number can't match an ID
                text = path.read_text(encoding="utf-8")
                tokens = set(re.findall(r"(?<![0-9A-Za-z_.])[0-9A-Za-z_]+(?![0-9A-Za-z_.])", text))
                hits[path.name] = len(tokens & test_ids)
            self.assertEqual({name: count for name, count in hits.items() if count}, {})   # names and counts only
            self.assertTrue((root / "row_level" / "test_predictions.csv").is_file())

    def test_a_stopped_cell_is_named_and_settings_still_come_back(self):
        made_up = mb.dry_run_settings

        def broken(track, data_dir, output_dir, min_cell=mb.DRY_RUN_MIN_CELL):
            return {**made_up(track, data_dir, output_dir, min_cell), "FINAL_MODEL": "no_such_model"}

        before = config.current_values()
        with mock.patch.object(mb, "dry_run_settings", broken):
            with self.assertRaises(mb.DryRunError) as ctx:
                capture(mb.dry_run, "diabetes")
        self.assertIn("cell 14 (Subgroups)", str(ctx.exception))
        self.assertIn("FINAL_MODEL", str(ctx.exception))
        self.assertIn("make_bundle.dry_run_settings()", str(ctx.exception))   # so cell 2 isn't where to change it
        self.assertEqual(config.current_values(), before)

    def test_the_check_log_comes_back_after_a_dry_run_even_a_stopped_one(self):
        from stage1 import leakage_checks as lc
        made_up = mb.dry_run_settings

        def broken(track, data_dir, output_dir, min_cell=mb.DRY_RUN_MIN_CELL):
            return {**made_up(track, data_dir, output_dir, min_cell), "FINAL_MODEL": "no_such_model"}

        planted = [{"name": "label_copy", "source_table": "labels", "source_column": "label"}]
        lc.clear_check_log()
        try:
            reason = {"outcome_columns": "a made-up reason for the test"}
            with config.temporary(TRACK="heart", STOP_CHECK_OVERRIDES=reason):
                lc.check_outcome_columns(planted, show=False)   # a session's own check, overridden
            session = lc.check_log()
            capture(mb.dry_run, "diabetes")
            self.assertEqual(lc.check_log(), session)   # CheckResult compares by identity
            with mock.patch.object(mb, "dry_run_settings", broken):
                with self.assertRaises(mb.DryRunError):
                    capture(mb.dry_run, "diabetes")
            self.assertEqual(lc.check_log(), session)
            self.assertEqual(lc.checks_table()["status"].tolist(), ["overridden"])   # what the run summary lists
        finally:
            lc.clear_check_log()

    def test_loading_and_explore_run_before_the_diabetes_label_is_known(self):
        made_up = mb.dry_run_settings

        def no_label(track, data_dir, output_dir, min_cell=mb.DRY_RUN_MIN_CELL):
            return {**made_up(track, data_dir, output_dir, min_cell), "DIABETES_LABEL_TABLE": None,
                    "DIABETES_LABEL_COLUMN": None}

        data = fd.make_diabetes(seed=5)
        files = {key: text for key, text in data.files.items() if key[1] != "fake_labels"}
        with mock.patch.object(mb, "dry_run_settings", no_label):
            with self.assertRaises(mb.DryRunError) as ctx:
                _, printed = capture(mb.dry_run, "diabetes", dataset=fd.FakeDataset("diabetes", data.tables, files))
        self.assertIn("cell 7 (Features)", str(ctx.exception))
        self.assertIn("DIABETES_LABEL_TABLE", str(ctx.exception))

    def test_the_diabetes_dry_run_runs_with_the_label_inside_encounters(self):
        made_up = mb.dry_run_settings

        def in_encounters(track, data_dir, output_dir, min_cell=mb.DRY_RUN_MIN_CELL):
            # Where the diabetes label sits is pending kickoff docs. This puts the fake label in encounters, beside
            # the covariates, as one possible layout. A made-up test input, not a suggestion.
            return {**made_up(track, data_dir, output_dir, min_cell), "DIABETES_LABEL_TABLE": "encounters"}

        with mock.patch.object(mb, "dry_run_settings", in_encounters):
            try:
                results, _ = capture(mb.dry_run, "diabetes", dataset=label_in_encounters())
            except mb.DryRunError as exc:   # it names the cell and shows no values
                self.fail(str(exc))
        self.assert_every_cell_ran(results["diabetes"])

    def test_one_reading_repeated_across_prediction_points_is_refused(self):
        made_up = mb.dry_run_settings

        def close_points(track, data_dir, output_dir, min_cell=mb.DRY_RUN_MIN_CELL):
            # Made-up prediction times 8 hours apart, with the dry run's 24-hour lookback, so one reading falls in
            # several points' windows. Test inputs only, not suggestions.
            return {**made_up(track, data_dir, output_dir, min_cell), "DIABETES_INDEX_HOURS": [24.0, 32.0, 40.0, 48.0]}

        # One encounter's reading fills 3 tied rows. Four encounters' readings fill 12 rows, at least MIN_CELL, from at
        # most 4 patients, so only a check that counts cell 8's cv_groups refuses them.
        for encounters in (1, 4):
            with self.subTest(encounters=encounters), mock.patch.object(mb, "dry_run_settings", close_points):
                with self.assertRaises(mb.DryRunError) as ctx:
                    capture(mb.dry_run, "diabetes", dataset=repeated_reading(encounters))
                message = str(ctx.exception)
                self.assertIn("cell 16", message)
                refused = message.split("give those values back: ", 1)[-1].split(".")[0].split(", ")
                self.assertEqual(set(refused), {f"lab_glucose_{s}" for s in ("first", "last", "min", "max", "mean")})
                self.assertNotIn(SENTINEL_VALUE, message)

    def test_a_dataset_must_match_its_track(self):
        with self.assertRaises(mb.DryRunError):
            mb.dry_run(None, dataset=planted_heart())
        with self.assertRaises(mb.DryRunError):
            mb.dry_run("diabetes", dataset=planted_heart())


class DryRunSeedTests(unittest.TestCase):
    def test_the_fake_data_and_seed_follow_the_dry_runs_seed_not_the_sessions(self):
        made, seen = [], []
        real = fd.make_heart

        def make_heart(seed=None, **kwargs):
            made.append(seed)
            return real(seed=seed, **kwargs)

        def record(cell, namespace, show):   # notes SEED while each cell would run, and runs nothing
            seen.append(config.SEED)

        with config.temporary(SEED=5), mock.patch.object(mb.fake_data, "make_heart", make_heart), \
                mock.patch.object(mb, "_run_cell", record):
            capture(mb.dry_run, "heart")
            capture(mb.dry_run, "heart", seed=7)
            self.assertEqual(config.SEED, 5)
        default, cells = config.info("SEED").default, len(mb.DRY_RUN_CELLS)
        self.assertEqual(made, [default, 7])
        self.assertEqual(seen, [default] * cells + [7] * cells)


class HygieneTests(unittest.TestCase):
    FILES = ("make_bundle.py", mb.NOTEBOOK_FILE, "tests/test_make_bundle.py")

    def test_headers_follow_the_brief(self):
        for name in self.FILES:
            text = (ROOT / name).read_text(encoding="utf-8")
            with self.subTest(name):
                self.assertIn("Status: prep code written before kickoff, as inspiration. It isn't a design decision,\n"
                              "and nothing here is chosen for the team.", text)
                self.assertIn("Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,\n"
                              "numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).",
                              text)
                self.assertIn("Assumptions, unchecked until confirmed after kickoff:", text)
                self.assertIn("Open choices (settings with no default, in config.py):", text)

    def test_open_choices_named_in_the_notebook_header_are_open_settings(self):
        doc = ast.get_docstring(ast.parse((ROOT / mb.NOTEBOOK_FILE).read_text(encoding="utf-8")))
        block = doc.split("Open choices (settings with no default, in config.py):", 1)[1]
        names = re.findall(r"^\s+\* ([A-Z][A-Z0-9_]+):", block, flags=re.M)
        self.assertTrue(names)
        for name in names:
            self.assertIsNone(config.info(name).default, name)

    def test_no_dashes_or_semicolons_in_comments_and_docstrings(self):
        for name in self.FILES:
            path = ROOT / name
            tree = ast.parse(path.read_text(encoding="utf-8"))
            prose = [ast.get_docstring(node, clean=False) or "" for node in ast.walk(tree)
                     if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef))]
            with path.open("rb") as handle:
                prose += [t.string for t in tokenize.tokenize(handle.readline) if t.type == tokenize.COMMENT]
            for chunk in prose:
                for breaker in STYLE_BREAKERS:
                    self.assertNotIn(breaker, chunk, name)


if __name__ == "__main__":
    unittest.main()
