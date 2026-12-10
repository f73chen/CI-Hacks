"""Build the one-notebook bundle that carries Stage 1 into HDN, and dry-run the notebook on fake data.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. It packs every Stage 1 file into one notebook,
so getting the code into HDN is one upload, and it runs the notebook's cells on fake files.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * A notebook file can be uploaded into HDN's JupyterLab (pending HDN check, Q35).
  * JupyterLab in HDN runs %%writefile cells, and it runs the notebook from a writable
    folder that Python searches for the stage1 package (pending HDN check).
  * Python's tempfile module can write in HDN, for the dry run's fake files (pending HDN
    check).

Open choices (settings with no default, in config.py):
  * None. The dry run fills every setting it needs with made-up values that last only
    for the run. They're test inputs, not suggestions.

How to use, on a laptop, from the repo root:
    ~/.venvs/hdn-mirror/bin/python -m stage1.make_bundle <folder>
writes <folder>/stage1_bundle.ipynb. Add --no-tests to leave the unit tests out. The
repo's .gitignore ignores *.ipynb, so the bundle is generated, never committed.

The bundle's cells, in order:
    a note on how to use it
    a cell that makes the stage1/ and stage1/tests/ folders
    one %%writefile cell per file in BUNDLE_FILES, then the tests unless --no-tests
    an optional cell that runs the unit tests in a separate Python process
    the cells of stage1_notebook.py, each after a heading with its number and title
Python keeps modules it has imported, so after rewriting them, restart the kernel.

dry_run(track) is cell 3 of the notebook. It writes fake files from fake_data into a
temporary folder, sets made-up values for every open choice with config.temporary(),
and runs cells 1 and 4 to 17 of stage1_notebook.py in order. The fake data and SEED
inside the run come from SEED's default in config.py, not the session's SEED, so cell
2's SEED can't change the fake data or folds. The settings and the leakage check log
come back afterwards, even after an error, so a rerun of cell 3 can't put fake checks
in the run summary. It prints one row per cell: ran or stopped, and the seconds taken.
A cell that stops raises DryRunError, which names the cell and shows the error's type
and place only. dry_run(track, show=True) also prints every cell's output, all of it
about fake data.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import tempfile
import time
import warnings
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from stage1 import config, fake_data
from stage1 import safe_output as so

HERE = Path(__file__).resolve().parent
NOTEBOOK_FILE = "stage1_notebook.py"
BUNDLE_NAME = "stage1_bundle.ipynb"
# Every file the bundle writes into stage1/, in this order. A test checks that each module is listed.
BUNDLE_FILES = ("__init__.py", "config.py", "safe_output.py", "fake_data.py", "windows.py", "features.py",
                "splits.py", "leakage_checks.py", "evaluate.py", "models.py", "explore.py", "export_linear_model.py",
                "make_bundle.py", NOTEBOOK_FILE, "hdn_questions.md")
DRY_RUN_CELLS = (1,) + tuple(range(4, 18))   # cell 2 holds the team's choices, and cell 3 is the dry run itself
DRY_RUN_MIN_CELL = 10   # a made-up minimum cell size for the dry run, not a recommendation
_MARKER = re.compile(r"^# %%[ \t]*(.*)$")


class DryRunError(config.Stage1Error):
    """A notebook cell stopped during the dry run. The message names the cell and the error's type and place."""


@dataclass(frozen=True)
class NotebookCell:
    number: int
    title: str
    source: str


# ---- reading the notebook's cells ---------------------------------------------------------

def notebook_cells(path=None):
    """The cells of stage1_notebook.py, split at each "# %%" line, numbered from its title.

    Each cell's source is the text after its marker line, up to the next marker, with
    trailing blank lines removed. Text before the first marker, the module docstring,
    isn't a cell.
    """
    text = Path(path or HERE / NOTEBOOK_FILE).read_text(encoding="utf-8")
    cells, title, lines = [], None, []
    for line in text.splitlines(keepends=True):
        found = _MARKER.match(line.rstrip("\n"))
        if found:
            if title is not None:
                cells.append(_cell(title, lines))
            title, lines = found.group(1).strip(), []
        elif title is not None:
            lines.append(line)
    if title is not None:
        cells.append(_cell(title, lines))
    numbers = [cell.number for cell in cells]
    if numbers != list(range(1, len(cells) + 1)):
        raise ValueError("The notebook's cells must be numbered 1, 2, 3, and so on, in order.")
    return cells


def _cell(title, lines):
    found = re.match(r"(\d+)\.\s+(.+)", title)
    if not found:
        raise ValueError("Each cell marker needs a number and a title, as in '# %% 6. Windows'.")
    source = "".join(lines).rstrip() + "\n"
    return NotebookCell(int(found.group(1)), found.group(2), source)


# ---- building the bundle -------------------------------------------------------------------

def bundle_files(include_tests=True):
    """The stage1/ paths the bundle writes, relative to stage1/, in order."""
    files = list(BUNDLE_FILES)
    if include_tests:
        files.append("tests/__init__.py")
        files += sorted(f"tests/{p.name}" for p in (HERE / "tests").glob("test_*.py"))
    return files


def build_notebook(include_tests=True):
    """The bundle as a dict in Jupyter's notebook format (nbformat 4.4)."""
    cells = [_markdown(
        "# Stage 1 bundle\n\n"
        "Generated by stage1/make_bundle.py. Prep code written before kickoff, as inspiration, and tested on "
        "fake data only. It isn't a design decision.\n\n"
        "1. Run the next cell, then every `%%writefile` cell. They write the stage1/ files next to this notebook.\n"
        "2. If stage1 was imported in this kernel before, restart the kernel.\n"
        "3. Optionally, run the unit tests. They use fake data only.\n"
        "4. Run the notebook cells in order. Cell 3 is a dry run on fake data.\n")]
    cells.append(_code("# Makes the stage1/ and stage1/tests/ folders the next cells write into. Before moving on: "
                       "no error.\nimport os\n\nos.makedirs(\"stage1/tests\", exist_ok=True)\n"))
    for name in bundle_files(include_tests):
        text = (HERE / name).read_text(encoding="utf-8")
        cells.append(_code(f"%%writefile stage1/{name}\n{text}"))
    if include_tests:
        cells.append(_markdown("### Optional: unit tests\n\nThey run in a separate Python process, so they can't "
                               "change this notebook's kernel. They use fake data only."))
        cells.append(_code(
            "# Runs the unit tests on fake data in a separate process and prints the end of their report. "
            "Before moving on: the last line says OK.\n"
            "import subprocess\nimport sys\n\n"
            "finished = subprocess.run([sys.executable, \"-m\", \"unittest\", \"discover\", \"-s\", \"stage1/tests\", "
            "\"-t\", \".\"],\n                          capture_output=True, text=True)\n"
            "print(finished.stderr[-3000:])\n"))
    for cell in notebook_cells():
        cells.append(_markdown(f"### {cell.number}. {cell.title}"))
        cells.append(_code(cell.source))
    return {"cells": cells,
            "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                         "language_info": {"name": "python"}},
            "nbformat": 4, "nbformat_minor": 4}


def write_bundle(folder, name=BUNDLE_NAME, include_tests=True):
    """Write the bundle notebook into folder, made if needed, and return its path."""
    target = Path(folder).expanduser().resolve() / name
    if target.suffix != ".ipynb":
        raise ValueError("The bundle's name must end in .ipynb.")
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(build_notebook(include_tests), indent=1, ensure_ascii=False) + "\n"
    target.write_text(text, encoding="utf-8")
    return target


def _lines(text):
    return text.splitlines(keepends=True)


def _code(text):
    return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": _lines(text)}


def _markdown(text):
    return {"cell_type": "markdown", "metadata": {}, "source": _lines(text)}


# ---- the dry run ------------------------------------------------------------------------------

def dry_run_settings(track, data_dir, output_dir, min_cell=DRY_RUN_MIN_CELL):
    """Made-up settings that let every notebook cell run on fake files. Test inputs only.

    They start from fake_data.fake_settings(), which describes the fake files, and fill
    every open choice the cells need. Where a choice has two values, such as
    FOLD_VALIDATION_INTO_CV or CV_STRATIFY, the two tracks take opposite ones, so a dry
    run of both covers both branches. Each branch then meets one track's data only, so
    tests/test_make_bundle.py also runs each track with the other values, as far as the
    fake data allows, plus HGB and a 0.3 h lag. None of them is a suggestion for the real
    data. ROW_LEVEL_DIR sits beside output_dir, so the fake test predictions stay in the
    dry run's folder too. dry_run() sets SEED beside these, from its own seed.
    """
    chosen = config.track_name(track)
    common = {"TRACK": chosen, "MIN_CELL": min_cell, "DATA_DIR": str(data_dir), "OUTPUT_DIR": str(output_dir),
              "ROW_LEVEL_DIR": str(Path(output_dir).parent / "row_level"),
              "BOOTSTRAP_RESAMPLES": 20, "ALLOWED_HISTORY_TERMS": (), "SINGLE_FEATURE_AUROC_FLAG": 0.9,
              "DECISION_CURVE_THRESHOLDS": (0.05, 0.5, 0.05), "AGE_BAND_EDGES": (18, 50, 70, 100),
              "BENCHMARK_METRIC": "AUROC", "BENCHMARK_VALUE": 0.75, "BENCHMARK_PARTITION": "validation",
              "TEST_PREDICTIONS_FILE": "test_predictions.csv",
              # Made up. The fake data and SEED follow dry_run()'s seed, which is SEED's default in config.py
              # unless one is passed, so the session's SEED doesn't change them. On that data, the largest share
              # one group held in an exported feature was 0.87 (heart_rate_slope) for heart and 0.78
              # (lab_glucose_slope) for diabetes. Fake seeds 1 to 6 reached 0.996, each time in a slope feature,
              # so dry_run() with another seed can stop at cell 16. With values 1, the rule refuses one dominant
              # group, a tied run of fewer than MIN_CELL groups, and one value that fewer than MIN_CELL groups hold.
              # Values of MIN_CELL - 1 would also refuse a few close but untied extremes. Here the 9 largest groups
              # held up to 0.98 of a fake slope feature's spread, so with share 0.95 that rule would stop cell 16.
              "EXPORT_DOMINANCE": {"values": 1, "share": 0.95}}
    include = config.info(f"{chosen.upper()}_INCLUDE_TABLES").default
    if chosen == "heart":
        variables = ("troponin I hs", "troponin T hs", "creatinine", "glucose", "heart_rate", "temperature")
        targets = {"troponin I hs": "ng/L", "troponin T hs": "ng/L", "creatinine": "umol/L", "glucose": "mmol/L",
                   "heart_rate": "beats/min", "temperature": "C"}
        return {**fake_data.fake_settings("heart"), **common,
                "HEART_INCLUDE_TABLES": {table: True for table in include},
                "WINDOW_END_INCLUSIVE": False, "MISSING_RESULT_TIME_RULE": "collection_time",
                "HEART_FEATURE_VARIABLES": variables, "ADD_MISSING_INDICATORS": True, "ADD_TIME_SINCE_LAST": True,
                "CONVERT_UNITS": True, "TARGET_UNITS": targets,
                "HEART_STATIC_COLUMNS": {"encounters": ("age", "sex", "income_quintile")},
                "CONCEPTS": {"chest pain": ("chest discomfort",), "sweating": ("diaphoresis",), "nausea": ()},
                "NEGATION_CUES": config.EXAMPLE_NEGATION_CUES,
                "CV_STRATIFY": True, "FOLD_VALIDATION_INTO_CV": False, "HOSPITAL_ONLY_AUROC_FLAG": 0.7,
                "DECISION_THRESHOLD": 0.2, "RECALIBRATION": "isotonic", "FINAL_MODEL": "logistic",
                "HEART_SUBGROUP_COLUMNS": ("sex", "age_band", "hospital_num")}
    inputs = ("encounters", "numeric_variables", "clinical_orders", "medication_admin")
    return {**fake_data.fake_settings("diabetes"), **common,
            "DIABETES_INCLUDE_TABLES": {table: table in inputs for table in include},
            "WINDOW_END_INCLUSIVE": True, "DIABETES_INDEX_HOURS": [24.0, 48.0], "DIABETES_LOOKBACK_HOURS": 24.0,
            "DIABETES_ALLOW_NEGATIVE_TIMES": False, "DIABETES_LAB_LAG_HOURS": 1.0,
            "DIABETES_FEATURE_VARIABLES": ("lab_glucose", "lab_creatinine", "vital_pulse"),
            "ADD_MISSING_INDICATORS": False, "ADD_TIME_SINCE_LAST": False, "CONVERT_UNITS": False,
            "DIABETES_STATIC_COLUMNS": {"encounters": ("age", "gender"), "demographics": None, "baseline": None},
            "CV_STRATIFY": False, "FOLD_VALIDATION_INTO_CV": True, "CV_REPEATS": 2,
            "DECISION_THRESHOLD": 0.3, "RECALIBRATION": "platt", "FINAL_MODEL": "linear_probability",
            "DIABETES_SUBGROUP_COLUMNS": ("gender", "age_band", "partition")}


def dry_run(track=None, show=False, min_cell=DRY_RUN_MIN_CELL, seed=None, dataset=None):
    """Run cells 1 and 4 to 17 of the notebook on fake files, for one track or both.

    track: "heart", "diabetes", or None for both. show: print every cell's output too.
    seed: the seed for the fake data, and SEED while the cells run. None takes SEED's
    default in config.py, not the session's SEED, so the fake data and folds stay the
    same whatever SEED cell 2 sets. Another seed makes other fake data, which can stop a
    cell that the default passes, such as cell 16 on a fake slope feature.
    dataset: a fake_data.FakeDataset to use instead of a fresh one, for one track.
    Returns {track: a marked table of cell, title, status, and seconds}.
    """
    tracks = config.TRACKS if track is None else (config.track_name(track),)
    if dataset is not None and (len(tracks) != 1 or dataset.track != tracks[0]):
        raise DryRunError("A dataset can be passed for one track only, the track it was made for.")
    chosen_seed = config.info("SEED").default if seed is None else seed
    cells = {cell.number: cell for cell in notebook_cells()}
    return {chosen: _dry_run_track(chosen, cells, show, min_cell, chosen_seed, dataset) for chosen in tracks}


def _dry_run_track(track, cells, show, min_cell, seed, dataset):
    from stage1 import leakage_checks as lc   # imported here, so writing the bundle doesn't load the checks
    if dataset is None:
        dataset = fake_data.make_heart(seed=seed) if track == "heart" else fake_data.make_diabetes(seed=seed)
    records, namespace = [], {"__name__": "__stage1_dry_run__"}
    with tempfile.TemporaryDirectory(prefix="stage1_dry_run_") as folder:
        root = Path(folder).resolve()
        settings = {**dry_run_settings(track, root / "data", root / "outputs", min_cell), "SEED": seed}
        # Every setting comes back afterwards, SEED too, and so does the check log that cell 17's run summary reads.
        with config.temporary(**config.current_values()), lc.kept_check_log():
            config.configure(**settings)
            _write_fake_files(dataset, track, root)
            for number in DRY_RUN_CELLS:
                cell = cells[number]
                start = time.perf_counter()
                try:
                    _run_cell(cell, namespace, show)
                except Exception as exc:   # every error stops the run, and its text stays hidden
                    records.append(_record(cell, "stopped", start))
                    _print_status(track, records)
                    reason = (f"{type(exc).__name__}: {exc}" if isinstance(exc, config.Stage1Error)
                              else so.safe_error_message(exc, step=f"cell {cell.number}"))
                    raise DryRunError(f"The {track} dry run stopped at cell {cell.number} ({cell.title}). "
                                      f"{reason} The dry run uses its own values for SEED and for the settings in "
                                      "make_bundle.dry_run_settings(), so setting those in cell 2 won't change "
                                      "this stop.") from None
                records.append(_record(cell, "ran", start))
    return _print_status(track, records)


def _write_fake_files(dataset, track, root):
    """Write the fake CSV text where config.table_path() will look for it, inside root only."""
    for (partition, table), text in dataset.files.items():
        path = config.table_path(track, partition, table).resolve()
        if root not in path.parents:
            raise DryRunError("A fake file would land outside the dry run's temporary folder.")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def _run_cell(cell, namespace, show):
    code = compile(cell.source, f"{NOTEBOOK_FILE} cell {cell.number}", "exec")
    if show:
        exec(code, namespace)
        return
    sink = io.StringIO()
    with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        exec(code, namespace)


def _record(cell, status, start):
    return {"cell": cell.number, "title": cell.title, "status": status,
            "seconds": round(time.perf_counter() - start, 1)}


def _print_status(track, records):
    table = so.mark_aggregate(pd.DataFrame(records, columns=["cell", "title", "status", "seconds"]))
    so.print_table(table, title=f"Dry run on fake {track} data")
    return table


# ---- command line -------------------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(description="Write the Stage 1 bundle notebook into a folder.")
    parser.add_argument("folder", help="the folder to write the bundle into")
    parser.add_argument("--name", default=BUNDLE_NAME, help=f"the file name, {BUNDLE_NAME} by default")
    parser.add_argument("--no-tests", action="store_true", help="leave the unit tests out of the bundle")
    args = parser.parse_args(argv)
    path = write_bundle(args.folder, args.name, include_tests=not args.no_tests)
    files = bundle_files(include_tests=not args.no_tests)
    print(f"Wrote {path} with {len(files)} files and {len(notebook_cells())} notebook cells.")
    return path


if __name__ == "__main__":
    main()
