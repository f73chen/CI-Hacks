"""Aggregate-only checks to run in HDN, one per design review question the data can answer.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. It answers the design review's HDN data
questions with counts, names, dtypes, rates, and suppressed quantiles, so settings that
are pending an HDN check can be filled from aggregates on Thursday.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * Tables are loaded as the foundation describes: one DataFrame per table with every
    partition stacked, a "partition" column, and IDs and codes read as text through
    config.read_csv_options() (pending HDN check).
  * The heart files use the GEMINI overview's table and column names, and the GIM files
    use the public docs' names (pending HDN check). Q04 and Q19 report the differences.
  * A file's first row holds its column names. In case a header row is missing and a
    data row took its place, names that don't look like plain names are hidden, and so
    is a whole header shaped like the values below it (pending HDN check).
  * MIN_CELL suppression is enough for these outputs to leave HDN, including the labels
    of category groups with at least MIN_CELL rows (pending organizers).
  * Suppression protects each table on its own. Q15 and Q16 print a joint table only
    when it hides no group, since other checks print its margins. Q08 prints its
    regrouped lab table only when its cross-count hides no group. Q17 and Q23 hide some
    groups together for the same reason. Other tables read together can still show a
    hidden count, as hdn_questions.md notes (pending organizers).
  * Times are recorded no finer than a few microseconds, so window status counts an
    offset within windows.EDGE_HOURS of a window edge as on the edge, as the window
    filter does (pending HDN check).
  * Missing-value counts of 0 may be shown, as the foundation assumes for "no missing
    values", so Q18 hides only missing or present counts above 0 and below MIN_CELL
    (pending organizers).
  * Checks that use labels read the training partition only unless a call passes other
    partitions, so the organizers' validation set stays untouched whichever way
    FOLD_VALIDATION_INTO_CV goes (pending kickoff docs).
  * The exploration filters below (TROPONIN_PATTERN, HISTORY_CUES, and the name hints)
    find candidates for a person to review. They aren't validated on HDN data
    (pending HDN check).

Open choices (settings with no default, in config.py):
  * MIN_CELL: the smallest count any check may show (pending organizers)
  * TRACK: which track run_selected() checks, unless a track is passed
  * HEART_FILE_PATTERN: where heart files sit, for Q13's raw text scan (pending HDN check)
  * HEART_PARTITION_TOKENS: how partitions are spelled in heart paths, for Q13 (pending HDN check)
  * HEART_TIMESTAMP_FORMAT: how heart times parse, for Q08, Q09, Q15, Q16, and Q18 (pending HDN check)
  * WINDOW_END_INCLUSIVE: whether the window's end counts, only for Q18 with in_window=True
    (pending kickoff docs)
  * DIABETES_LABEL_TABLE: the diabetes label's table, for Q14 and Q18 (pending kickoff docs)
  * DIABETES_LABEL_COLUMN: the diabetes label's column, for Q14 and Q18 (pending kickoff docs)
  * HEART_BROADER_LABEL_TERMS: broader terms, such as ACS, for Q13 and Q17, which count
    EXAMPLE_BROADER_LABEL_TERMS while it has no value
  Read only when they're set, to compare against: HEART_CATEGORY_LEVELS and
  DIABETES_CATEGORY_LEVELS entries, UNIT_MAP, TARGET_UNITS, DIABETES_SOURCE_UNITS,
  NEGATION_CUES, ALLOWED_HISTORY_TERMS, and AGE_BAND_EDGES.

How to use in the notebook, after loading the tables:
    from stage1 import explore
    explore.list_questions()                                   # every question and its check
    reports = explore.run_selected(["Q04", "Q07"], tables=tables)
    explore.write_reports(reports, "explore_results.txt")      # text, inside OUTPUT_DIR

Question IDs follow the order of the design review's hdn_checks list, Q01 to Q35.
stage1/hdn_questions.md lists all 35, who answers each, why it matters, and which
setting or module uses the answer. Each check prints only tables made by safe_output,
and notes that hold names and counts. Warning text is hidden, and errors show only their
type, place, and column names.
"""
from __future__ import annotations

import hashlib
import inspect
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import warnings
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

import numpy as np
import pandas as pd

from stage1 import config
from stage1 import safe_output as so
from stage1 import windows

_P = config.PARTITION_COLUMN

# [Option] Exploration filters, not settings. Each check that uses one also takes it as an
# argument, so a call can pass another value. None of them is validated on HDN data.
TROPONIN_PATTERN = r"tropon|(?<![a-z])(?:hs-?)?c?tn[it](?![a-z])"
HISTORY_CUES = ("history of", "hx of", "h/o", "prior", "previous", "past", "old", "known")
PATIENT_ID_HINTS = ("patient", "person", "subject", "mrn", "pid", "health", "hcn", "client", "member", "dk")
DATE_NAME_HINTS = ("date", "time", "year", "month", "day", "week", "dt", "timestamp", "admit", "admission",
                   "discharge", "dob", "birth")
TEXT_NAME_HINTS = ("note", "notes", "text", "comment", "comments", "narrative", "report", "summary", "description")
# The strings pandas 2.2 reads as missing by default, from its read_csv docs. Q13 counts
# each one in raw text, so the loader's na_values can follow what the files hold.
NA_LIKE_LITERALS = ("", "#N/A", "#N/A N/A", "#NA", "-1.#IND", "-1.#QNAN", "-NaN", "-nan", "1.#IND",
                    "1.#QNAN", "<NA>", "N/A", "NA", "NULL", "NaN", "None", "n/a", "nan", "null")
LISTING_LIMIT = 50       # Q01 names files only in folders with at most this many files
WALK_LIMIT = 5000        # Q01 and Q19 stop listing after this many files
CHUNK_ROWS = 500_000     # Q19 reads files in chunks of this many rows
DTYPE_ROWS = 100_000     # Q19 reports dtypes from this many leading rows
SAMPLE_ROWS = 200_000    # Q30 measures text on at most this many values per column
_TOKEN_SPELLINGS = {"train": ("train", "training"), "validation": ("validation", "valid", "val", "dev"),
                    "test": ("test", "testing")}
_PLAIN_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}|Unnamed: \d+")
_PROBE_NAME = "stage1_write_check.txt"


class ExploreError(config.Stage1Error, ValueError):
    """A check can't run on what it was given. Messages name tables, columns, and settings only."""


# ---- the questions ----------------------------------------------------------------------

@dataclass(frozen=True)
class Question:
    """One design review question: who answers it, its track, and the check that answers it."""
    qid: str
    answered_by: str
    track: str | None
    function: str | None
    uses_min_cell: bool
    text: str


_HDN, _KICKOFF, _ORGANIZERS = "hdn_data", "kickoff_docs", "organizers"
ANSWERED_BY = (_HDN, _KICKOFF, _ORGANIZERS)
_ROWS = (
    ("Q01", _HDN, None, "q01_data_layout", False,
     "Where is the data and how is it laid out: /gcs or /GCS, subfolders, file names per partition, and raw "
     "versus pre-processed copies for GIM?"),
    ("Q02", _HDN, None, "q02_output_folder", False,
     "Is there a writable folder outside the GCS mount for outputs?"),
    ("Q03", _ORGANIZERS, None, None, False,
     "Can files be downloaded from HDN, or only copy-pasted?"),
    ("Q04", _HDN, "heart", "q04_heart_tables", True,
     "Do the heart tables, columns and dtypes match the GEMINI overview, with 9,000, 3,000 and 3,000 encounters "
     "and no test labels?"),
    ("Q05", _HDN, "heart", "q05_heart_encounter_ids", True,
     "Is encounter_num unique across the heart partitions?"),
    ("Q06", _HDN, "heart", "q06_heart_patient_id", True,
     "Does the heart data have any patient-level ID?"),
    ("Q07", _HDN, "heart", "q07_heart_time_formats", True,
     "How are the heart time columns formatted, and do they all parse as UTC, especially result_available_time, "
     "whose type the overview doesn't give?"),
    ("Q08", _HDN, "heart", "q08_lab_result_times", True,
     "How do result_available_time and collection_time relate?"),
    ("Q09", _HDN, "heart", "q09_heart_window_counts", True,
     "Per table, how many timed rows fall before presentation_time or after 6 hours?"),
    ("Q10", _KICKOFF, "heart", None, False,
     "How exactly is the window defined: is the 6-hour end inclusive, and do results available before "
     "presentation count?"),
    ("Q11", _HDN, "heart", "q11_heart_units", True,
     "Which (test_name, unit) and (vital_type, unit) pairs exist, and are their values plausible?"),
    ("Q12", _HDN, "heart", "q12_troponin_by_hospital", True,
     "Which troponin test or tests appear, in which units, and does this differ by hospital?"),
    ("Q13", _HDN, "heart", "q13_heart_categories", True,
     "Which values do the ECG fields, imaging modality, comorbidity and admission_reason take, and where does "
     "the literal 'NA' appear?"),
    ("Q14", _HDN, None, "q14_label_prevalence", True,
     "What is the label prevalence in train and validation, and by hospital?"),
    ("Q15", _HDN, "heart", "q15_heart_split", True,
     "How did the organizers split the heart data: at random, by hospital, or by time?"),
    ("Q16", _HDN, "heart", "q16_heart_ecg_note_coverage", True,
     "How many heart encounters have an ECG and a note, and how many ECGs fall inside the window?"),
    ("Q17", _HDN, "heart", "q17_heart_note_terms", True,
     "How often do heart notes contain label terms or 'history of MI' wording?"),
    ("Q18", _HDN, None, "q18_missingness", True,
     "How does missingness vary by feature, hospital and label in the training partition?"),
    ("Q19", _HDN, "diabetes", "q19_gim_files", True,
     "Which GIM files exist in the hackathon version (raw and pre-processed, names, row counts against 16,976, "
     "2,405 and 985), and are there new tables for the challenge?"),
    ("Q20", _KICKOFF, "diabetes", None, False,
     "What are the diabetes label, the unit of analysis, the prediction time (one per encounter, or per 8-hour "
     "window) and the allowed inputs?"),
    ("Q21", _HDN, "diabetes", "q21_gim_patient_overlap", True,
     "Is PATIENT_DK present in every GIM partition, and how many patients overlap across partitions?"),
    ("Q22", _HDN, "diabetes", "q22_gim_date_columns", False,
     "Is there really no date, year or ordering column in the GIM data?"),
    ("Q23", _HDN, "diabetes", "q23_gim_time_ranges", True,
     "What units and ranges do the GIM time columns (time, start_time and end_time, admin_time) have, and how "
     "much data has negative times, from before the ward?"),
    ("Q24", _ORGANIZERS, "diabetes", None, False,
     "Is the raw GIM numeric 'time' the specimen collection time or the result time?"),
    ("Q25", _HDN, "diabetes", "q25_gim_numeric_variables", True,
     "What units are the raw GIM numeric variables in, and are the values raw or normalized?"),
    ("Q26", _ORGANIZERS, "diabetes", None, False,
     "Were the GIM pre-processed tables normalized and imputed with statistics computed across all partitions?"),
    ("Q27", _KICKOFF, "diabetes", None, False,
     "Which outcome or post-admission columns exist, and which relate to the new diabetes label, including "
     "medications, orders and glucose values after the prediction time?"),
    ("Q28", _HDN, "diabetes", "q28_gim_age_sex", True,
     "How are GIM age and sex coded? The docs say age is rounded to 5 years but disagree on the top cap "
     "(95 or 100)."),
    ("Q29", _HDN, "diabetes", "q29_gim_demographics", True,
     "Which demographic columns exist for diabetes subgroups, and how large are the groups?"),
    ("Q30", _HDN, "diabetes", "q30_gim_free_text", True,
     "Does the hackathon GIM version include any free-text notes?"),
    ("Q31", _KICKOFF, None, None, False,
     "What are the benchmark metric and value, which partition is it measured on, and what format do test "
     "predictions take?"),
    ("Q32", _KICKOFF, None, None, False,
     "Are test labels held for both tracks, and may the validation set be used for training?"),
    ("Q33", _ORGANIZERS, None, None, False,
     "What is HDN's small-count rule, and may aggregate plots or images leave HDN?"),
    ("Q34", _HDN, None, "q34_environment", False,
     "What package versions and resources does each teammate's environment have, and can pip reach the package "
     "index?"),
    ("Q35", _HDN, None, "q35_copy_out_check", False,
     "Can code be uploaded or cloned into HDN, and can a large JSON be copied out of a notebook cell intact?"),
)
QUESTIONS = {row[0]: Question(*row) for row in _ROWS}


# ---- reports --------------------------------------------------------------------------

class Report:
    """What one check showed: aggregate tables and plain notes, in the order shown."""

    def __init__(self, qid, show=True):
        self.qid = qid
        self.question = QUESTIONS[qid].text
        self.show = show
        self.items = []

    def table(self, title, table):
        """Show a table that safe_output made or marked. Anything else is refused."""
        if not so.is_aggregate(table):
            raise so.OutputRuleError(f"{self.qid} tried to show a table that isn't marked aggregate.")
        if title in self.tables:
            raise ExploreError(f"{self.qid} has two tables titled {title}.")
        self.items.append((title, table))
        if self.show:
            print()
            so.print_table(table, title=title)
        return table

    def note(self, text):
        """Show a line written by the check, holding names and counts only."""
        self.items.append((None, str(text)))
        if self.show:
            print(text)

    @property
    def tables(self):
        return {title: item for title, item in self.items if title is not None}

    @property
    def notes(self):
        return [item for title, item in self.items if title is None]

    def as_text(self):
        """Everything the check showed, as text, for write_reports()."""
        lines = [f"{self.qid}: {self.question}"]
        for title, item in self.items:
            if title is None:
                lines.append(item)
            else:
                lines += ["", title, item.to_string(index=False) if len(item) else "(no rows)"]
        return "\n".join(lines) + "\n"


class _check:
    """Run one check: print its heading, hide warning text, and turn errors into SafeError."""

    def __init__(self, qid, show=True):
        self.report = Report(qid, show)
        self._guard = so.safe_errors(step=qid)
        self._catcher = None
        self._caught = []

    def __enter__(self):
        if self.report.show:
            print(f"\n{self.report.qid}: {self.report.question}")
        self._catcher = warnings.catch_warnings(record=True)
        self._caught = self._catcher.__enter__()
        warnings.simplefilter("always")
        return self.report

    def __exit__(self, exc_type, exc, tb):
        self._catcher.__exit__(None, None, None)
        if self._caught:
            kinds = sorted({w.category.__name__ for w in self._caught})
            count = len(self._caught)
            self.report.note(f"{count} {'warning was' if count == 1 else 'warnings were'} hidden, since warning "
                             f"text can hold values. Types: {', '.join(kinds)}.")
        return self._guard.__exit__(exc_type, exc, tb)


# ---- running and saving -----------------------------------------------------------------

def list_questions(answered_by=None, track=None, show=True):
    """Every question with who answers it, its track, and its check, as a table.

    answered_by: "hdn_data", "kickoff_docs", or "organizers". track: "heart" or
    "diabetes", which keeps questions for that track and for both.
    """
    if answered_by is not None and answered_by not in ANSWERED_BY:
        raise ExploreError(f"answered_by must be one of: {', '.join(ANSWERED_BY)}.")
    if track is not None and track not in config.TRACKS:
        raise ExploreError(f"The track must be one of: {', '.join(config.TRACKS)}.")
    rows = [{"id": q.qid, "answered by": q.answered_by.replace("_", " "), "track": q.track or "both",
             "check": q.function or "", "question": q.text}
            for q in QUESTIONS.values()
            if (answered_by is None or q.answered_by == answered_by)
            and (track is None or q.track in (None, track))]
    table = so.mark_aggregate(pd.DataFrame(rows, columns=["id", "answered by", "track", "check", "question"]))
    if show:
        so.print_table(table)
    return table


def run_selected(question_ids, tables=None, track=None, files=None, data_dir=None, options=None, show=True):
    """Run the checks for the chosen questions, then print which ran, were skipped, or stopped.

    question_ids: IDs such as ["Q04", "Q07"] (7 and "q7" work too), or "all" for every
    data question of the track. tables: the loaded tables, {name: DataFrame}. track:
    "heart" or "diabetes", or None to use TRACK. files: optional {(partition, table):
    CSV text}, for Q13's raw scan in a dry run. data_dir: a folder for Q01 and Q19 in
    place of the detected data folder. options: extra arguments per question, such as
    {"Q14": {"partitions": ("train", "validation")}}.

    A check that stops prints its error type and a message holding names only, and the
    rest still run. Questions for the other track, and questions the kickoff docs or the
    organizers answer, are listed as skipped. Returns {question id: Report}.
    """
    with so.safe_errors("run_selected"):
        ids = _question_ids(question_ids, track)
        chosen = _track_for(ids, track)
        extra = {}
        for key, value in (options or {}).items():
            qid = _normalize_id(key)
            if qid not in ids:
                raise ExploreError(f"options names {qid}, which isn't among the selected questions.")
            extra[qid] = dict(value)
        if any(_runs(QUESTIONS[q], chosen) and QUESTIONS[q].uses_min_cell for q in ids):
            config.require("MIN_CELL")
        given = {"tables": tables, "track": chosen, "files": files, "data_dir": data_dir}
        reports, statuses = {}, []
        for qid in ids:
            question = QUESTIONS[qid]
            if question.answered_by != _HDN:
                statuses.append((qid, f"not a data check: answered by the {question.answered_by.replace('_', ' ')}"))
                continue
            if not _runs(question, chosen):
                statuses.append((qid, f"skipped: {question.track} only"))
                continue
            function = globals()[question.function]
            accepted = inspect.signature(function).parameters
            if "tables" in accepted and tables is None:
                statuses.append((qid, "stopped: needs tables"))
                continue
            kwargs = {name: value for name, value in given.items()
                      if name in accepted and value is not None and name not in extra.get(qid, {})}
            kwargs.update(extra.get(qid, {}))
            try:
                reports[qid] = function(**kwargs, show=show)
                statuses.append((qid, "ran"))
            except config.Stage1Error as exc:
                if show:
                    print(f"{qid} stopped. {type(exc).__name__}: {exc}")
                statuses.append((qid, f"stopped: {type(exc).__name__}"))
        summary = so.mark_aggregate(pd.DataFrame(statuses, columns=["question", "status"]))
        if show:
            print()
            so.print_table(summary, title="Summary")
        return reports


def write_reports(reports, name="explore_results.txt"):
    """Save what the checks showed, as text inside OUTPUT_DIR. Returns the file's path."""
    if isinstance(reports, Report):
        reports = {reports.qid: reports}
    text = "\n".join(report.as_text() for report in reports.values())
    return so.write_output(name, text)


def checksum(text):
    """SHA-256 of text with its outer whitespace removed, to compare a copy with its source."""
    return hashlib.sha256(str(text).strip().encode("utf-8")).hexdigest()


def read_raw_tables(track=None, tables=None, partitions=None, files=None):
    """Each table's cells as exact text, for counting literals such as NA. Nothing is printed.

    Reads every file with dtype=str, keep_default_na=False, and na_filter=False, so an
    empty cell is "" and NA stays "NA". From disk, only the track's schema tables are
    read, through config.table_path(). files: optional {(partition, table): CSV text},
    used in place of the files on disk, as in a dry run on fake data.
    """
    chosen = config.track_name(track)
    schema = config.track_setting("SCHEMA", chosen)
    names = list(tables) if tables is not None else list(schema)
    if files is None:
        names = [table for table in names if table in schema]   # table_path() knows only schema tables
    out = {}
    for table in names:
        frames = []
        for partition in _partitions(partitions):
            if files is not None:
                text = files.get((partition, table))
                if text is None:
                    continue
                source = io.StringIO(text)
            else:
                source = config.table_path(chosen, partition, table)
                if not source.is_file():
                    continue
            frame = pd.read_csv(source, dtype=str, keep_default_na=False, na_filter=False)
            frame.insert(0, _P, partition)
            frames.append(frame)
        if frames:
            kept = [f for f in frames if len(f)] or frames[:1]
            out[table] = pd.concat(kept, ignore_index=True)
    return out


# ---- paths and the environment --------------------------------------------------------

def q01_data_layout(track=None, data_dir=None, max_depth=4, listing_limit=LISTING_LIMIT, show=True):
    """Q01: which data folder exists, what files it holds, and which file patterns fit them.

    It lists folder and file names with sizes, using os.walk without reading any file.
    Hidden entries are skipped and links aren't followed. Runs of four or more digits in
    names are shown as #, in case a name holds an ID. A folder with more than
    listing_limit files is summarized by extension. Candidate values for
    <TRACK>_FILE_PATTERN and <TRACK>_PARTITION_TOKENS are then built from the file names
    and tested against the schema's tables.

    Reading the output: "Data folder candidates" says which of DATA_DIR_CANDIDATES exist.
    More than one, or none, means DATA_DIR needs setting by hand. "Files" shows the
    layout. In "Candidate file patterns", a pattern that finds every expected file except
    ones known to be absent (such as heart test labels) is a candidate for the setting.
    Nothing is set.
    """
    with _check("Q01", show) as report:
        candidates = config.require("DATA_DIR_CANDIDATES")
        rows = [{"candidate": c, "exists": "yes" if Path(c).expanduser().is_dir() else "no"} for c in candidates]
        report.table("Data folder candidates", so.mark_aggregate(pd.DataFrame(rows, columns=["candidate", "exists"])))
        root = Path(data_dir).expanduser() if data_dir is not None else config.data_dir()
        report.note(f"Folder listed: {_masked(root)}")
        listing, stopped = _walk(root, max_depth)
        report.table("Files", _listing_table(listing, listing_limit))
        if stopped:
            report.note(f"The listing stopped after {WALK_LIMIT} files.")
        tracks = [config.track_name(track)] if (track or config.get("TRACK")) else list(config.TRACKS)
        relpaths = [(folder / name).as_posix() for folder, entries in listing for name, _ in entries]
        for chosen in tracks:
            report.table(f"Candidate file patterns ({chosen})", _pattern_table(chosen, root, relpaths))
    return report


def q02_output_folder(show=True):
    """Q02: whether OUTPUT_DIR and ROW_LEVEL_DIR can be written, outside the data folder.

    It writes one line of fixed text, with no data in it, to OUTPUT_DIR through
    safe_output.write_output(), and to ROW_LEVEL_DIR through
    safe_output.write_row_level(). It reads each back and deletes it. It also reports
    whether the current and home folders allow writing, and the free space at each
    folder. Those writes create a folder that doesn't exist yet, so the check can leave
    an empty folder behind.

    Reading the output: "ok" for a write and read back means files can go to that folder.
    "refused" means the folder is inside the data folder, or ROW_LEVEL_DIR isn't outside
    OUTPUT_DIR, so it needs another path. A failed write shows only the error type.
    """
    with _check("Q02", show) as report:
        rows = []
        for label, folder in (("current folder", Path.cwd()), ("home folder", Path.home())):
            rows.append({"check": f"{label} allows writing", "path": str(folder),
                         "result": "yes" if os.access(folder, os.W_OK) else "no"})
        rows += _write_check("OUTPUT_DIR", config.output_dir(), config.check_output_path, so.write_output)
        rows += _write_check("ROW_LEVEL_DIR", config.row_level_dir(), config.check_row_level_path,
                             so.write_row_level)
        report.table("Output folder checks", so.mark_aggregate(pd.DataFrame(rows, columns=["check", "path", "result"])))
    return report


def q34_environment(pip_package=None, show=True):
    """Q34: package versions against EXPECTED_VERSIONS, CPUs, memory, disk, and optionally pip.

    No data is involved. Versions come from installed package metadata, so nothing heavy
    is imported. CPU and memory limits come from the container's cgroup files where they
    exist. With pip_package, it runs "pip install --dry-run --no-deps" for that one
    package and reports only whether it succeeded, not pip's output.

    Reading the output: "differs" in the versions table means code tested against the
    Dec 9 versions may behave differently here. The CPU quota and memory limit, when
    known, bound how long repeated cross-validation takes and whether the largest GIM
    table fits in memory.
    """
    with _check("Q34", show) as report:
        expected = config.get("EXPECTED_VERSIONS") or {}
        found = {"python": platform.python_version()}
        for package in ("numpy", "pandas", "scikit-learn", "scipy", "statsmodels"):
            try:
                found[package] = metadata.version(package)
            except metadata.PackageNotFoundError:
                found[package] = "not installed"
        rows = [{"package": name, "expected": expected.get(name, ""), "found": version,
                 "matches": ("yes" if version == expected.get(name) else "differs") if name in expected else ""}
                for name, version in found.items()]
        report.table("Package versions", so.mark_aggregate(pd.DataFrame(rows)))
        disk = shutil.disk_usage(Path.cwd())
        resources = [
            {"resource": "CPUs the system reports", "value": str(os.cpu_count())},
            {"resource": "CPU quota (cgroup)", "value": _cpu_quota()},
            {"resource": "memory total", "value": _memory("MemTotal")},
            {"resource": "memory available", "value": _memory("MemAvailable")},
            {"resource": "memory limit (cgroup)", "value": _memory_limit()},
            {"resource": "free disk at the current folder", "value": f"{disk.free / 1e9:.1f} GB"},
        ]
        report.table("Resources", so.mark_aggregate(pd.DataFrame(resources, columns=["resource", "value"])))
        if pip_package is None:
            report.note("pip check skipped. Pass pip_package='<name>' to try a dry-run install of one package.")
        else:
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._\-]*(==[A-Za-z0-9._\-]+)?", str(pip_package)):
                raise ExploreError("pip_package must be a package name, optionally with ==version.")
            try:
                done = subprocess.run([sys.executable, "-m", "pip", "install", "--dry-run", "--no-deps", "--quiet",
                                       str(pip_package)], capture_output=True, text=True, timeout=180)
                result = "succeeded" if done.returncode == 0 else f"failed with exit code {done.returncode}"
            except (OSError, subprocess.TimeoutExpired) as exc:
                result = f"failed: {type(exc).__name__}"
            report.note(f"pip dry-run install of {pip_package}: {result}.")
    return report


def q35_copy_out_check(size_kb=256, show=True):
    """Q35: checksums of the Stage 1 files here, and a fake JSON to copy out of a cell.

    The first table lists each Stage 1 Python file next to this one, with its size and
    the start of its SHA-256. Running the same check on a laptop prints the repo's values,
    so the two show whether the upload or bundle arrived intact. The JSON is made of
    seeded random numbers. It holds
    no data and has about size_kb kilobytes, roughly what a tree model export might
    need. Its full SHA-256 is printed after it.

    Reading the output: copy the JSON out of the cell, then on a laptop run
    explore.checksum(copied_text). The same value means a JSON of that size survives
    copying out of HDN. A different value, or a cut-off JSON, means large exports need
    another route, such as smaller pieces.
    """
    with _check("Q35", show) as report:
        here = Path(__file__).resolve().parent
        rows = [{"file": path.relative_to(here).as_posix(), "bytes": path.stat().st_size,
                 "sha256 starts": checksum(path.read_text(encoding="utf-8"))[:16]}
                for path in sorted(here.rglob("*.py")) if "__pycache__" not in path.parts]
        files = pd.DataFrame(rows, columns=["file", "bytes", "sha256 starts"])
        report.table("Stage 1 files here", so.mark_aggregate(files))
        text = fake_model_json(size_kb)
        report.note("Fake JSON for the copy-out test (seeded random numbers, no data):")
        report.note(text)
        report.note(f"Fake JSON: {len(text.encode('utf-8'))} bytes, SHA-256 {checksum(text)}")
    return report


def fake_model_json(size_kb=256, seed=None):
    """A JSON text of about size_kb kilobytes, made of seeded random numbers and no data."""
    if not (isinstance(size_kb, (int, float)) and not isinstance(size_kb, bool) and 0 < size_kb <= 10_000):
        raise ExploreError("size_kb must be a number of kilobytes between 0 and 10,000.")
    target = int(size_kb * 1024)
    values = config.rng("explore_copy_out", seed).normal(0.0, 1.0, size=max(1, target // 10))
    payload = {"purpose": "copy-out test", "holds": "seeded random numbers, no data",
               "values": [round(float(v), 6) for v in values]}
    text = json.dumps(payload, separators=(",", ":"))
    while len(text) > target and len(payload["values"]) > 1:
        payload["values"] = payload["values"][: max(1, int(len(payload["values"]) * target / len(text)) - 1)]
        text = json.dumps(payload, separators=(",", ":"))
    return text


# ---- heart: tables, IDs, and times ------------------------------------------------------

def q04_heart_tables(tables, show=True):
    """Q04: whether the loaded heart tables match HEART_SCHEMA, taken from the GEMINI overview.

    Reading the output: "Rows per table and partition" should show 9,000, 3,000, and
    3,000 encounters, and 0 label rows in test, if the overview holds. "Columns compared
    with HEART_SCHEMA" lists missing and extra columns by name. "header not recognized"
    means none of the expected names appear, so the names are hidden in case a data row
    took the header's place. "Column dtypes and missing cells" shows each column's pandas
    dtype beside the overview's type. Text times are expected before parsing. "Rows
    sharing a key" counts rows whose key repeats within one partition, which the
    overview's primary keys rule out.
    """
    with _check("Q04", show) as report:
        _require_tables(tables)
        report.table("Rows per table and partition", _rows_per_partition(tables))
        report.table("Columns compared with HEART_SCHEMA", _schema_comparison("heart", tables))
        report.table("Column dtypes and missing cells", _overviews("heart", tables))
        report.table("Rows sharing a key within a partition", _key_duplicates("heart", tables))
    return report


def q05_heart_encounter_ids(tables, show=True):
    """Q05: how many encounter_num values appear in more than one partition, and how joins fare.

    Reading the output: in "Encounter numbers by the partitions they appear in", a row
    such as "train+validation" counts numbers found in both partitions. Any such row
    means tables have to be joined on (partition, encounter_num), since pooling
    partitions would merge different encounters. Each partition's encounters, which Q04
    prints, add up the sets that include that partition. So a hidden set can be solved
    from Q04's counts and the sets shown (pending organizers, Q33). "Rows whose
    encounter_num finds an encounter" shows, for each table, how many rows find their
    encounter in the same partition, only in another partition, or nowhere. "Encounters
    with a label row" checks labels.csv coverage in train and validation.
    """
    with _check("Q05", show) as report:
        enc_col = config.require("HEART_ENCOUNTER_COLUMN")
        enc = _table(tables, "encounters", [enc_col])
        report.table("Encounter numbers by the partitions they appear in", _partition_sets(enc, enc_col))
        report.table("Rows whose encounter_num finds an encounter", _join_check(tables, "encounters", enc_col))
        label_table = config.require("HEART_LABEL_TABLE")
        if label_table in tables:
            labels = _table(tables, label_table, [enc_col])
            parts = {}
            for partition in ("train", "validation"):
                base = enc[enc[_P] == partition][[_P, enc_col]].drop_duplicates()
                has = _has_key(base, labels, [_P, enc_col])
                parts[partition] = {"has a label row": int(has.sum()), "no label row": int((~has).sum())}
            report.table("Encounters with a label row", _parts_wide(parts, "partition"))
        else:
            report.note(f"The {label_table} table isn't loaded, so label coverage is skipped.")
    return report


def q06_heart_patient_id(tables, show=True):
    """Q06: whether any heart column looks like a patient-level ID, and if so how IDs repeat.

    Column names are matched against PATIENT_ID_HINTS. For each candidate, the check
    counts how many of its values link to one encounter or to several, and to one
    partition or to several. Values are never shown.

    Reading the output: finding no candidate fits the overview, which names only
    encounter_num, and supports HEART_GROUP_COLUMN = encounter_num. A candidate whose
    values link to two or more encounters could group cross-validation by patient, as a
    team choice.
    """
    with _check("Q06", show) as report:
        _require_tables(tables)
        enc_col = config.require("HEART_ENCOUNTER_COLUMN")
        known = set(config.require("HEART_ID_COLUMNS")) | {_P}
        schema = config.require("HEART_SCHEMA")
        found, unlinked = {}, []
        for name, frame in tables.items():
            names, _ = _frame_names(name, frame, schema)
            for column, shown in zip(frame.columns, names):
                if column in known or not _name_hints(str(column), PATIENT_ID_HINTS, suffixes=("id",)):
                    continue
                if enc_col not in frame.columns:
                    unlinked.append(f"{name}.{shown}")
                    continue
                pairs = frame[[_P, enc_col, column]].dropna().drop_duplicates()
                per_value = pairs.groupby(column, sort=False)[enc_col].size()
                partitions = pairs.groupby(column, sort=False)[_P].nunique()
                found[f"{name}.{shown}"] = {
                    "one encounter": int((per_value == 1).sum()),
                    "several encounters, one partition": int(((per_value >= 2) & (partitions == 1)).sum()),
                    "several partitions": int((partitions >= 2).sum())}
        if found:
            report.table("Values of columns whose names suggest a patient ID, by the encounters they link",
                         _parts_wide(found, "column"))
        if unlinked:
            report.note(f"Columns whose names suggest an ID, in tables without {enc_col}: {', '.join(unlinked)}.")
        if not found and not unlinked:
            report.note("No column name suggests a patient-level ID. That matches the assumption behind "
                        "HEART_GROUP_COLUMN (encounter_num).")
    return report


def q07_heart_time_formats(tables, show=True):
    """Q07: how the heart time columns are written, and how many cells parse as UTC times.

    Each time column is parsed three ways, all with utc=True and errors="coerce": pandas'
    own inference (format=None), format="ISO8601", and HEART_TIMESTAMP_FORMAT when it's
    set. Shapes show each cell's layout with digits as 9 and other letters as a, keeping
    T and Z, so "9999-99-99T99:99:99Z" is ISO 8601 in UTC. Values are never shown.

    Reading the output: "parsed" near 100% of non-missing cells under one method makes
    that method a candidate for HEART_TIMESTAMP_FORMAT. Inference falling short of
    ISO8601 means the cells mix layouts, since pandas 2.2 guesses one format from the
    first value. Several shapes in one column mean the same. A shape with no Z or offset
    is a time without a zone, which utc=True treats as UTC.
    """
    with _check("Q07", show) as report:
        setting = config.get("HEART_TIMESTAMP_FORMAT")
        methods = {"pandas inference": None, "ISO8601": "ISO8601"}
        if setting:
            methods[f"HEART_TIMESTAMP_FORMAT ({setting})"] = setting
        rows, shapes = [], {}
        for table, column in _heart_time_columns(tables):
            raw = tables[table][column]
            missing = int(raw.isna().sum())
            for method, fmt in methods.items():
                parsed = int(_parse_times(raw, fmt).notna().sum())
                parts = so.safe_counts({"missing": missing, "parsed": parsed,
                                        "not parsed": len(raw) - missing - parsed})
                filled = len(raw) - missing
                rows.append({"column": f"{table}.{column}", "method": method, "rows": _shown(len(raw)), **parts,
                             "pct parsed of non-missing": _pct(parts["parsed"], _shown(filled))})
            text = raw[raw.notna()]
            shapes[f"{table}.{column}"] = so.count_table(pd.DataFrame({"shape": _shapes(text, keep="TZ").to_numpy()}),
                                                          "shape")
        columns = ["column", "method", "rows", "missing", "parsed", "not parsed", "pct parsed of non-missing"]
        report.table("Cells parsed as UTC times, by method", so.mark_aggregate(pd.DataFrame(rows, columns=columns)))
        report.table("Cell shapes (digits as 9, letters as a, T and Z kept)", _stack(shapes, "column"))
        if not setting:
            report.note("HEART_TIMESTAMP_FORMAT isn't set, so only inference and ISO8601 were tried.")
    return report


def q08_lab_result_times(tables, by_test=False, show=True):
    """Q08: how result_available_time relates to collection_time, and what the choice changes.

    Times parse with HEART_TIMESTAMP_FORMAT. The window runs from presentation_time minus
    HEART_WINDOW_LOOKBACK_HOURS to HEART_WINDOW_HOURS after it, with its start included.
    Rows exactly at the end get their own status, "at the end", since
    WINDOW_END_INCLUSIVE is still open. With by_test, lag quantiles are also shown per
    test_name.

    Reading the output: "Result time against collection time" counts missing and
    unparsed result times, and results before, at, or after collection. Results before
    collection point to a data problem. The lag quantiles are in minutes. "Window status
    by each time" cross-counts each row's status under collection_time and under
    result_available_time. Rows off the diagonal are the ones LAB_TIME_COLUMN decides,
    and rows with a missing result time are the ones MISSING_RESULT_TIME_RULE decides.
    "Rows whose window status depends on the time column" regroups the same rows, so it
    shows only when the cross-count hides no group. Otherwise subtracting one from the
    other could show a hidden count. The first table, Q09, and cell 6's lab report count
    these rows too, so reading them together can still show a hidden count (pending
    organizers, Q33).
    """
    with _check("Q08", show) as report:
        enc_col = config.require("HEART_ENCOUNTER_COLUMN")
        labs = _table(tables, "labs", [enc_col, "collection_time", "result_available_time"])
        fmt = _heart_format()
        collected = _parse_times(labs["collection_time"], fmt)
        result = _parse_times(labs["result_available_time"], fmt)
        lag = (result - collected) / pd.Timedelta(minutes=1)
        relation = np.select(
            [labs["result_available_time"].isna().to_numpy(), result.isna().to_numpy(), collected.isna().to_numpy(),
             (lag < 0).to_numpy(), (lag == 0).to_numpy()],
            ["result time missing", "result time unparsed", "collection time missing or unparsed",
             "result before collection", "result at collection"],
            default="result after collection")
        report.table("Result time against collection time",
                     so.count_table(pd.DataFrame({"relation": relation}), "relation"))
        both = collected.notna() & result.notna()
        lags = pd.DataFrame({"test_name": labs["test_name"].to_numpy() if "test_name" in labs.columns else "",
                             "lag_minutes": lag.to_numpy()})[both.to_numpy()]
        report.table("Lag from collection to result, minutes", so.quantile_table(lags, "lag_minutes"))
        if by_test and "test_name" in labs.columns:
            report.table("Lag by test_name, minutes", so.quantile_table(lags, "lag_minutes", by="test_name"))
        index = _index_frame(tables)
        status = pd.DataFrame({f"by {column}": _window_status(labs, column, index).to_numpy()
                               for column in ("collection_time", "result_available_time")})
        cross = report.table("Window status by each time", so.count_table(status, list(status.columns)))
        if _hides_a_group(cross, "by collection_time"):
            report.note("'Rows whose window status depends on the time column' isn't shown, since 'Window status "
                        "by each time' hides a group, and the regrouped counts could show it.")
            return report
        differs = (status["by collection_time"] != status["by result_available_time"]).to_numpy()
        no_result = result.isna().to_numpy()
        no_collection = collected.isna().to_numpy() & ~no_result
        usable = ~no_result & ~no_collection
        report.table("Rows whose window status depends on the time column", _parts_table({
            "same status": int((~differs & usable).sum()),
            "status differs, both times usable": int((differs & usable).sum()),
            "result time missing or unparsed": int(no_result.sum()),
            "collection time missing or unparsed": int(no_collection.sum())}, "lab rows"))
    return report


def q09_heart_window_counts(tables, show=True):
    """Q09: for each timed heart table, how many rows fall before, inside, or after the window.

    Times parse with HEART_TIMESTAMP_FORMAT and are compared with their own encounter's
    presentation_time, within the same partition. Labs are counted under both
    collection_time and result_available_time. Untimed tables aren't counted.

    Reading the output: "before the window" and "after the end" rows are what the window
    filter removes. "at the end" rows are the ones WINDOW_END_INCLUSIVE decides, and "in
    the lookback" appears only when HEART_WINDOW_LOOKBACK_HOURS is above 0. "time
    missing", "time unparsed", "no matching encounter", and "index time missing or
    unparsed" are rows the window can't place.
    """
    with _check("Q09", show) as report:
        index = _index_frame(tables)
        parts = {}
        for table, column in _timed_sources(tables):
            status = _window_status(tables[table], column, index)
            parts[f"{table} by {column}"] = so.count_table(pd.DataFrame({"status": status.to_numpy()}), "status")
        report.table("Rows by window status", _stack(parts, "table and time"))
        untimed = [t for t in config.require("HEART_UNTIMED_TABLES") if t in tables]
        if untimed:
            report.note(f"Untimed tables, not counted: {', '.join(untimed)}.")
    return report


# ---- heart: values and categories --------------------------------------------------------

def q11_heart_units(tables, expected_ranges=None, show=True):
    """Q11: each (test_name, unit) and (vital_type, unit) pair, with row counts and value quantiles.

    Quantiles are p5, p50, and p95, never the minimum or maximum, and pairs with fewer
    than MIN_CELL rows are merged and hidden. Value cells that hold text instead of a
    number are counted by shape. expected_ranges, optional, maps a variable, or a
    (variable, unit) pair, to a (low, high) range for flagging a p50 outside it. No range
    is built in. When UNIT_MAP and TARGET_UNITS are both set, each shown pair is checked
    for a conversion.

    Reading the output: a variable shown with more than one unit needs a UNIT_MAP entry
    for each unit that differs from its target, if CONVERT_UNITS is on. Quantiles far
    apart for one variable under two units are what a unit difference looks like.
    Separate test names, such as troponin I and T, stay separate variables.
    """
    with _check("Q11", show) as report:
        shown_pairs = []
        for table, var_col in (("labs", "test_name"), ("vitals", "vital_type")):
            if table not in tables:
                report.note(f"The {table} table isn't loaded.")
                continue
            frame = _table(tables, table, [var_col, "unit", "value"])
            values, text = _as_numbers(frame["value"])
            work = pd.DataFrame({var_col: frame[var_col].to_numpy(), "unit": frame["unit"].to_numpy(),
                                 "value": values.to_numpy()})
            quantiles = so.quantile_table(work, "value", by=[var_col, "unit"])
            if expected_ranges:
                quantiles = _flag_ranges(quantiles, var_col, expected_ranges)
            report.table(f"{table}: rows and value quantiles per ({var_col}, unit)", quantiles)
            if text.any():
                shapes = pd.DataFrame({"shape": _shapes(frame.loc[text, "value"]).to_numpy()})
                report.table(f"{table}: value cells holding text, by shape", so.count_table(shapes, "shape"))
            visible = _visible_rows(quantiles, var_col)
            shown_pairs += [(table, str(v), str(u)) for v, u in zip(visible[var_col], visible["unit"])]
        units = {}
        for table, variable, unit in shown_pairs:
            units.setdefault((table, variable), []).append(unit)
        multi = [{"table": t, "variable": v, "units": ", ".join(sorted(u))}
                 for (t, v), u in units.items() if len(u) > 1]
        report.table("Variables shown with more than one unit",
                     so.mark_aggregate(pd.DataFrame(multi, columns=["table", "variable", "units"])))
        unit_map, targets = config.get("UNIT_MAP") or {}, config.get("TARGET_UNITS")
        if unit_map and targets:
            rows = [{"variable": v, "unit": u, "target": targets.get(v, ""),
                     "conversion": _conversion(v, u, targets, unit_map)} for _, v, u in shown_pairs]
            report.table("Conversions available for shown pairs",
                         so.mark_aggregate(pd.DataFrame(rows, columns=["variable", "unit", "target", "conversion"])))
        else:
            report.note("UNIT_MAP or TARGET_UNITS isn't set, so conversions weren't checked.")
    return report


def q12_troponin_by_hospital(tables, pattern=TROPONIN_PATTERN, show=True):
    """Q12: troponin rows by test_name, unit, and hospital_num, and encounters with any troponin.

    Troponin tests are the test names matching pattern, case-insensitive. The default,
    TROPONIN_PATTERN, is an exploration filter, so Q11's list of test names is the place
    to check what it catches.

    Reading the output: a test name found only at some hospitals means hospitals use
    different assays, which matters for features and for leave-one-hospital-out results,
    since troponin I and T values aren't interchangeable. Units per test show what
    UNIT_MAP needs. "Encounters with any troponin row" shows coverage per hospital.
    """
    with _check("Q12", show) as report:
        enc_col = config.require("HEART_ENCOUNTER_COLUMN")
        hospital = config.require("HEART_HOSPITAL_COLUMN")
        labs = _table(tables, "labs", [enc_col, "test_name", "unit"])
        enc = _table(tables, "encounters", [enc_col, hospital])
        names = labs["test_name"].where(labs["test_name"].notna(), "").astype(str)
        match = names.str.contains(pattern, case=False, regex=True, na=False).to_numpy()
        hospitals = enc[[_P, enc_col, hospital]].drop_duplicates([_P, enc_col])
        troponin = labs.loc[match, [_P, enc_col, "test_name", "unit"]].merge(hospitals, on=[_P, enc_col], how="left")
        report.table("Troponin rows by test, unit, and hospital",
                     so.count_table(troponin, ["test_name", "unit", hospital]))
        has = _has_key(hospitals, troponin, [_P, enc_col])
        coverage = pd.DataFrame({hospital: hospitals[hospital].to_numpy(),
                                 "any troponin row": np.where(has, "yes", "no")})
        report.table("Encounters with any troponin row, by hospital",
                     so.count_table(coverage, [hospital, "any troponin row"]))
    return report


def q13_heart_categories(tables, raw_tables=None, files=None, show=True):
    """Q13: the values each heart category column takes, label terms among them, and NA literals.

    The columns are the keys of HEART_CATEGORY_LEVELS. Values with fewer than MIN_CELL
    rows are merged and their labels hidden. When a column's levels are set, rows are
    split into listed levels, other values, and missing. Values naming a label term are
    counted with whole-word, case-insensitive matching. The terms are the ones the
    label-term stop denies: HEART_LABEL_TERMS, then the broader terms in
    HEART_BROADER_LABEL_TERMS, or EXAMPLE_BROADER_LABEL_TERMS while it has no value.
    Last, the raw files are read as exact text, through read_raw_tables(), and every cell
    equal to one of pandas' default missing-value strings is counted per column. That
    step needs HEART_FILE_PATTERN and HEART_PARTITION_TOKENS, or raw_tables or files.

    Reading the output: the value counts give candidate level lists for
    HEART_CATEGORY_LEVELS. Rows naming a label term show which categories the label-term
    deny-list would catch. A broader term among them, such as ACS, informs
    HEART_BROADER_LABEL_TERMS. In the raw-text table, 'NA' outside income_quintile, or
    blank cells, are what the loader's na_values (HEART_NA_LITERALS) decide.
    """
    with _check("Q13", show) as report:
        _require_tables(tables)
        schema = config.require("HEART_SCHEMA")
        levels = config.get("HEART_CATEGORY_LEVELS") or {}
        terms = config.label_terms("heart") if config.get("HEART_LABEL_TERMS") else ()
        values, listed, named = {}, {}, {}
        for column in levels:
            for table in _tables_with_column(schema, column):
                if table not in tables or column not in tables[table].columns:
                    continue
                series = tables[table][column]
                label = f"{table}.{column}"
                values[label] = so.count_table(pd.DataFrame({"value": series.to_numpy()}), "value")
                chosen = levels.get(column)
                if chosen is not None:
                    inside = series.isin(list(chosen))
                    listed[label] = {"a listed level": int(inside.sum()),
                                     "another value": int((series.notna() & ~inside).sum()),
                                     "missing": int(series.isna().sum())}
                    unused = [str(level) for level in chosen if not series.isin([level]).any()]
                    if unused:
                        report.note(f"{label}: listed levels with no rows: {', '.join(unused)}.")
                if terms:
                    hits = _term_hits(series, terms)
                    any_hit = hits.any(axis=1).to_numpy()
                    named[label] = {"names a label term": int(any_hit.sum()), "other or missing": int((~any_hit).sum())}
                    counts = {t: int(hits[t].sum()) for t in terms}
                    common = [t for t, c in counts.items() if c >= _k()]
                    rare = sum(1 for c in counts.values() if 0 < c < _k())
                    if common or rare:
                        report.note(f"{label}: label terms in at least MIN_CELL rows: {', '.join(common) or 'none'}. "
                                    f"Terms in fewer rows, not named: {rare}.")
        report.table("Rows per category value", _stack(values, "column"))
        unset = [c for c, v in levels.items() if v is None]
        if listed:
            report.table("Rows by listed level (HEART_CATEGORY_LEVELS)", _parts_wide(listed, "column"))
        if unset:
            report.note(f"HEART_CATEGORY_LEVELS has no levels yet for: {', '.join(unset)}.")
        if named:
            report.table("Rows naming a label term (HEART_LABEL_TERMS and broader terms)",
                         _parts_wide(named, "column"))
            if config.get("HEART_BROADER_LABEL_TERMS") is None:
                report.note("HEART_BROADER_LABEL_TERMS has no value yet, so EXAMPLE_BROADER_LABEL_TERMS count as "
                            "broader terms.")
        raw = raw_tables if raw_tables is not None else read_raw_tables("heart", tables=list(tables), files=files)
        report.table("Raw cells equal to a missing-value word", _na_literal_table(raw, schema))
    return report


def q14_label_prevalence(tables, track=None, partitions=("train",), show=True):
    """Q14: label values, then events and event rates per partition, and per hospital for heart.

    It reads the label table and column for the track (HEART_ or DIABETES_LABEL_TABLE and
    LABEL_COLUMN). Only the partitions given are read, the training partition by default,
    so the organizers' validation set stays untouched unless a call asks for it.

    Reading the output: "Label values" should hold only 0 and 1. Other values are left out
    of the event counts. "Label rows per encounter" shows whether the label has one row
    per encounter, or several, as one per prediction time would. Event counts use every
    0 or 1 row. The event rate sets the shuffled-label tolerance and which subgroups have
    enough events to report. It informs the decision-curve range, which also depends on
    the clinical use. A hospital with a far higher rate than the others is the pattern a
    site shortcut would exploit.
    """
    with _check("Q14", show) as report:
        chosen = config.track_name(track)
        label_table = config.track_setting("LABEL_TABLE", chosen)
        label_col = config.track_setting("LABEL_COLUMN", chosen)
        enc_col = config.track_setting("ENCOUNTER_COLUMN", chosen)
        labels = _table(tables, label_table, [enc_col, label_col], partitions=partitions)
        report.note(f"Partitions read: {', '.join(_partitions(partitions))}.")
        report.table("Label values", so.count_table(pd.DataFrame({"label value": labels[label_col].to_numpy()}),
                                                    "label value"))
        repeated = labels.duplicated([_P, enc_col], keep=False).to_numpy()
        report.table("Label rows per encounter", _parts_table({"the encounter's only label row": int((~repeated).sum()),
                                                               "one of several for the encounter": int(repeated.sum())},
                                                              "label rows"))
        work = _binary_labels(labels, enc_col, label_col)
        report.table("Events by partition", so.count_table(work, _P, event="event"))
        if chosen == "heart":
            hospital = config.require("HEART_HOSPITAL_COLUMN")
            enc = _table(tables, "encounters", [enc_col, hospital])
            hospitals = enc[[_P, enc_col, hospital]].drop_duplicates([_P, enc_col])
            merged = work.merge(hospitals, on=[_P, enc_col], how="left")
            report.table("Events by partition and hospital", so.count_table(merged, [_P, hospital], event="event"))
    return report


def q15_heart_split(tables, show=True):
    """Q15: encounters by hospital and partition, and presentation months by partition.

    Months are p5, p50, and p95 of presentation_time per partition, never the earliest or
    latest month. Times parse with HEART_TIMESTAMP_FORMAT.

    Reading the output: a hospital found in only one partition suggests a split by
    hospital. Train months all before validation months, and validation before test,
    suggest a split by time, which would make a forward-in-time fold mirror the test set.
    Similar shares and months across partitions suggest a random split. Q12 prints
    encounters per hospital and Q04 per partition, so a hidden cell of the hospital by
    partition table would be a total minus the cells shown. When that table would hide
    a group, hospital totals and partition totals show instead.
    """
    with _check("Q15", show) as report:
        enc_col = config.require("HEART_ENCOUNTER_COLUMN")
        hospital = config.require("HEART_HOSPITAL_COLUMN")
        index_col = config.require("HEART_INDEX_TIME_COLUMN")
        enc = _table(tables, "encounters", [enc_col, hospital, index_col])
        joint = so.count_table(enc, [hospital, _P])
        if _hides_a_group(joint, hospital):
            report.note("The hospital by partition table would hide a group, so hospital totals and partition "
                        "totals show instead.")
            report.table("Encounters by hospital", so.count_table(enc, hospital))
            report.table("Encounters by partition", so.count_table(enc, _P))
        else:
            report.table("Encounters by hospital and partition", joint)
        times = _parse_times(enc[index_col], _heart_format())
        months = (times.dt.year * 12 + times.dt.month - 1).astype(float)
        work = pd.DataFrame({_P: enc[_P].to_numpy(), "month": months.to_numpy()})
        quantiles = so.quantile_table(work, "month", by=_P)
        for column in [c for c in quantiles.columns if re.fullmatch(r"p\d+(\.\d+)?", c)]:
            quantiles[column] = [_month_text(v) for v in quantiles[column]]
        report.table("presentation_time month by partition", so.mark_aggregate(quantiles))
    return report


def q16_heart_ecg_note_coverage(tables, show=True):
    """Q16: encounters with an ECG and with a note, per partition, and ECG rows by window status.

    A note counts when its text isn't empty. ECG rows per encounter are counted too,
    since the overview makes encounter_num the ECG table's key. The window part parses
    times with HEART_TIMESTAMP_FORMAT.

    Reading the output: low ECG or note coverage makes those features often missing,
    which matters if missing values at Stage 2 mean something different. "two or more"
    ECGs per encounter would contradict the overview's key. ECG rows after the window's
    end are ECGs the window filter removes. With at most one ECG and one note row per
    encounter, Q04's rows per table give the margins of the ECG by note table, so a
    hidden cell could be rebuilt from them. So a partition whose ECG by note table would hide a group
    shows ECG rows and note status as two separate tables instead. That closes the joint
    cells only. Q04's rows still give each separate table's "none" row, as the
    partition's encounters minus its ECG or presenting_complaint rows. So a "none" row
    hidden here can be rebuilt from Q04 alone (pending organizers, Q33).
    """
    with _check("Q16", show) as report:
        enc_col = config.require("HEART_ENCOUNTER_COLUMN")
        key = [_P, enc_col]
        enc = _table(tables, "encounters", [enc_col])
        ecg = _table(tables, "ecg", [enc_col])
        text_col = _heart_text_column(tables)
        notes = _table(tables, "presenting_complaint", [enc_col, text_col])
        base = enc[key].drop_duplicates().reset_index(drop=True)
        ecg_rows = ecg.groupby(key, sort=False).size().rename("ecg_rows").reset_index()
        merged = base.merge(ecg_rows, on=key, how="left")
        filled = _filled_text(notes[text_col])
        note_rows = notes.assign(_has_text=filled.to_numpy()).groupby(key, sort=False)["_has_text"].any().reset_index()
        merged = merged.merge(note_rows, on=key, how="left")
        ecg_label = np.select([merged["ecg_rows"].isna().to_numpy(), merged["ecg_rows"].eq(1).to_numpy()],
                              ["none", "one"], default="two or more")
        note_label = np.select([merged["_has_text"].isna().to_numpy(), merged["_has_text"].eq(True).to_numpy()],
                               ["none", "has text"], default="empty")
        work = pd.DataFrame({_P: merged[_P].to_numpy(), "ECG rows": ecg_label, "note": note_label})
        joint, ecg_only, note_only = {}, {}, {}
        for partition in [p for p in config.PARTITIONS if (work[_P] == p).any()]:
            rows = work[work[_P] == partition]
            table = so.count_table(rows, ["ECG rows", "note"])
            if _hides_a_group(table, "ECG rows"):
                ecg_only[partition] = so.count_table(rows, "ECG rows")
                note_only[partition] = so.count_table(rows, "note")
            else:
                joint[partition] = table
        if joint:
            report.table("Encounters by ECG rows and note, per partition", _stack(joint, "partition"))
        if ecg_only:
            report.note("Partitions whose ECG by note table would hide a group, shown as two tables instead: "
                        f"{', '.join(ecg_only)}.")
            report.table("Encounters by ECG rows, per partition", _stack(ecg_only, "partition"))
            report.table("Encounters by note, per partition", _stack(note_only, "partition"))
        time_col = config.require("HEART_TIME_COLUMNS").get("ecg")
        if time_col and time_col in ecg.columns:
            status = _window_status(ecg, time_col, _index_frame(tables))
            report.table("ECG rows by window status",
                         so.count_table(pd.DataFrame({"status": status.to_numpy()}), "status"))
    return report


def q17_heart_note_terms(tables, history_cues=HISTORY_CUES, label_partitions=("train",), show=True):
    """Q17: how many notes mention each label term, how often after a history cue, and by label.

    The terms are the ones the label-term stop denies: HEART_LABEL_TERMS, then the
    broader terms in HEART_BROADER_LABEL_TERMS, or EXAMPLE_BROADER_LABEL_TERMS while it
    has no value. Matching is whole-word and case-insensitive, with any spacing inside a
    term. A mention counts as "after a history cue" when one of history_cues comes before
    it in the same sentence, as in "history of MI". When NEGATION_CUES is set, mentions
    after a negation cue are counted the same way. ALLOWED_HISTORY_TERMS phrases are
    counted when that setting is filled. The by-label table reads label_partitions only,
    the training partition by default. It counts every labelled encounter, and those
    without a note with text form their own group, "no note". Q14 prints the label
    totals, so that group is suppressed with the others, not left as a total minus the
    rows shown. Note text is never shown.

    Reading the output: mentions of a term show how much the label-term deny-list would
    touch. Mentions of a broader term, such as ACS, inform HEART_BROADER_LABEL_TERMS.
    Mentions after a history cue are the "prior MI" cases that ALLOWED_HISTORY_TERMS
    decides. In the by-label table, a term whose mentions are nearly all events behaves
    like a copy of the label. Its row may be suppressed, because a group with fewer than
    MIN_CELL non-events is hidden. A small "no note" group hides another group with it.
    """
    with _check("Q17", show) as report:
        enc_col = config.require("HEART_ENCOUNTER_COLUMN")
        text_col = _heart_text_column(tables)
        notes = _table(tables, "presenting_complaint", [enc_col, text_col])
        filled = _filled_text(notes[text_col]).to_numpy()
        notes = notes[filled]
        text = notes[text_col].astype(str)
        terms = config.label_terms("heart")
        negations = config.get("NEGATION_CUES")
        mentions, flags = {}, {}
        for term in terms:
            mention = _contains(text, _word(term))
            history = _contains(text, _after_cue(history_cues, term)) & mention
            parts = {"after a history cue": int(history.sum())}
            other = mention & ~history
            if negations:
                negated = _contains(text, _after_cue(negations, term)) & other
                parts["after a negation cue"] = int(negated.sum())
                other = other & ~negated
            parts["other mention"] = int(other.sum())
            parts["no mention"] = int((~mention).sum())
            mentions[term] = parts
            flags[term] = mention.to_numpy()
        report.table("Notes mentioning each label term (HEART_LABEL_TERMS and broader terms)",
                     _parts_wide(mentions, "term"))
        if config.get("HEART_BROADER_LABEL_TERMS") is None:
            report.note("HEART_BROADER_LABEL_TERMS has no value yet, so EXAMPLE_BROADER_LABEL_TERMS count as "
                        "broader terms.")
        if not negations:
            report.note("NEGATION_CUES isn't set, so negated mentions count as other mentions.")
        allowed = config.get("ALLOWED_HISTORY_TERMS")
        if allowed:
            phrases = {}
            for phrase in allowed:
                hit = _contains(text, _word(phrase))
                phrases[phrase] = {"mentions": int(hit.sum()), "no mention": int((~hit).sum())}
            report.table("Notes with each ALLOWED_HISTORY_TERMS phrase", _parts_wide(phrases, "phrase"))
        label_table = config.require("HEART_LABEL_TABLE")
        label_col = config.require("HEART_LABEL_COLUMN")
        if label_table not in tables:
            report.note(f"The {label_table} table isn't loaded, so the by-label table is skipped.")
            return report
        labels = _binary_labels(_table(tables, label_table, [enc_col, label_col], partitions=label_partitions),
                                enc_col, label_col)
        if labels.duplicated([_P, enc_col]).any():
            report.note("Some encounters have several label rows, so the by-label table is skipped.")
            return report
        mentioned = notes[[_P, enc_col]].reset_index(drop=True)
        mentioned = mentioned.assign(**{f"term {i}": flags[t] for i, t in enumerate(terms)})
        per_encounter = mentioned.groupby([_P, enc_col], sort=False).any().reset_index()
        keyed = labels.merge(per_encounter, on=[_P, enc_col], how="left")   # every labelled encounter
        by_label = {}
        for i, term in enumerate(terms):
            flag = keyed[f"term {i}"]
            mentions = np.select([flag.isna().to_numpy(), flag.eq(True).to_numpy()], ["no note", "yes"], default="no")
            work = pd.DataFrame({"mentions": mentions, "event": keyed["event"].to_numpy()})
            by_label[term] = so.count_table(work, "mentions", event="event", total=False)
        report.note(f"By-label partitions: {', '.join(_partitions(label_partitions))}.")
        report.table("Events among labelled encounters, by mentions of each term", _stack(by_label, "term"))
    return report


def q18_missingness(tables, track=None, partitions=("train",), in_window=False, show=True):
    """Q18: how often each variable is missing per encounter, overall, by hospital, and by label.

    A variable is a lab test or vital type (heart), a raw numeric variable (diabetes), an
    encounters column, or a whole table such as the ECG. An encounter "has" it when at
    least one row holds a value. With in_window (heart only), only rows inside the window
    count, which needs HEART_TIMESTAMP_FORMAT and WINDOW_END_INCLUSIVE. Labs are then
    timed by LAB_TIME_COLUMN, and rows without a usable time don't count, whatever
    MISSING_RESULT_TIME_RULE says. Variables found in fewer than MIN_CELL encounters are
    counted but not named. Only the partitions given are read, the training partition by
    default.

    Reading the output: missingness that differs by hospital or by label means missing
    values carry information. If a feature can be missing when the model is used, the
    model can learn what a missing value means only from training rows where it's
    missing. A gradient-boosted tree, for example, sends a missing value it never saw in
    training down its larger branch. In the by-group tables, a group whose missing or
    present count is above 0 and below MIN_CELL is hidden with at least one other group.
    Zero counts show, following the foundation's assumption that "no missing values" may
    be shown (pending organizers).
    """
    with _check("Q18", show) as report:
        chosen = config.track_name(track)
        if chosen == "heart":
            keys, present, hidden, groups = _heart_presence(tables, partitions, in_window)
        else:
            if in_window:
                raise ExploreError("in_window applies to heart only. Diabetes windows depend on DIABETES_INDEX_HOURS.")
            keys, present, hidden, groups = _diabetes_presence(tables, partitions)
        report.note(f"Partitions read: {', '.join(_partitions(partitions))}. Encounters: {_shown(len(keys))}.")
        if hidden:
            report.note(f"{hidden} variables found in fewer than MIN_CELL encounters aren't named.")
        overall = {name: {"present": int(has.sum()), "missing": int((~has).sum())} for name, has in present.items()}
        report.table("Encounters missing each variable", _parts_wide(overall, "variable", share="missing"))
        if "label" not in groups:
            report.note("No label with one row per encounter was found, so the by-label table is skipped.")
        varying = {name: has for name, has in present.items() if 0 < has.sum() < len(has)}
        if len(varying) < len(present):
            report.note(f"{len(present) - len(varying)} variables never or always missing are left out of the "
                        "by-group tables, since every group matches the overall table.")
        for group, values in groups.items():
            parts = {name: _missing_table(group, values, ~has) for name, has in varying.items()}
            report.table(f"Missing by {group}", _stack(parts, "variable"))
    return report


# ---- diabetes (GIM) ---------------------------------------------------------------------------

def q19_gim_files(data_dir=None, track="diabetes", max_depth=4, max_columns_listed=60, show=True):
    """Q19: every CSV file under the data folder, with rows, columns, and dtypes, against the schema.

    Files are found with os.walk, without following links. Each file's partition and
    table come from its name and <TRACK>_PARTITION_TOKENS. Rows are counted by reading
    one column in chunks. Dtypes come from the first DTYPE_ROWS rows, read with
    config.read_csv_options() so IDs and codes stay text. In case a file has no header
    row, names that don't look like plain names are hidden, and so is a whole header
    shaped like the values below it.

    Reading the output: row counts can be compared with the public docs' 16,976, 2,405,
    and 985 encounters. A table with "no" under "in schema" is a new file for the
    challenge, and a schema table with no file is missing here. In the column list, "in
    every file" says whether every partition's file has that column.
    """
    with _check("Q19", show) as report:
        chosen = config.track_name(track)
        schema = config.track_setting("SCHEMA", chosen)
        tokens = config.get(f"{chosen.upper()}_PARTITION_TOKENS") or {}
        root = Path(data_dir).expanduser() if data_dir is not None else config.data_dir()
        listing, stopped = _walk(root, max_depth)
        paths = [root / folder / name for folder, entries in listing for name, _ in entries
                 if name.lower().endswith((".csv", ".csv.gz"))]
        files, columns, seen = [], {}, set()
        for path in paths:
            partition, table = _file_table(path, root, tokens)
            row = {"file": _masked(path.relative_to(root).as_posix()), "partition": partition, "table": _masked(table),
                   "in schema": "yes" if table in schema else "no", "rows": "", "columns": "", "note": ""}
            seen.add(table)
            try:
                sample = pd.read_csv(path, nrows=200, dtype=str, keep_default_na=False, na_filter=False)
                header = [str(c) for c in sample.columns]
                names, suspect = _shown_names(table, header, schema, sample=sample)
                dtypes = _first_dtypes(path, chosen, table, header)
                row["rows"] = _shown(_count_rows(path))
                row["columns"] = len(header)
                if suspect:
                    row["note"] = "header not recognized, names hidden"
                for column, shown in zip(header, names):
                    entry = columns.setdefault((_masked(table), shown), {"dtypes": set(), "files": 0, "known": column})
                    entry["dtypes"].add(dtypes.get(column, ""))
                    entry["files"] += 1
            except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError, OSError) as exc:
                row["note"] = f"couldn't be read: {type(exc).__name__}"
            files.append(row)
        report.table("CSV files", so.mark_aggregate(pd.DataFrame(
            files, columns=["file", "partition", "table", "in schema", "rows", "columns", "note"])))
        if stopped:
            report.note(f"The listing stopped after {WALK_LIMIT} files.")
        per_table = {}
        for (table, _), entry in columns.items():
            per_table[table] = max(per_table.get(table, 0), entry["files"])
        rows, listed = [], {}
        for (table, shown), entry in columns.items():
            listed[table] = listed.get(table, 0) + 1
            if listed[table] > max_columns_listed:
                continue
            spec = schema.get(table, {}).get("columns", {})
            rows.append({"table": table, "column": shown, "dtype": "/".join(sorted(d for d in entry["dtypes"] if d)),
                         "in schema": "yes" if entry["known"] in spec else "no",
                         "in every file": "yes" if entry["files"] == per_table[table] else "no"})
        report.table("Columns per table", so.mark_aggregate(pd.DataFrame(
            rows, columns=["table", "column", "dtype", "in schema", "in every file"])))
        for table, count in listed.items():
            if count > max_columns_listed:
                report.note(f"{table}: {count - max_columns_listed} more columns not listed.")
        absent = [t for t in schema if t not in seen]
        if absent:
            report.note(f"Schema tables with no file found: {', '.join(absent)}.")
    return report


def q21_gim_patient_overlap(tables, show=True):
    """Q21: whether every encounter has a patient ID, how patients spread across partitions, and repeats.

    The patient column is DIABETES_GROUP_COLUMN (PATIENT_DK in the public docs). IDs are
    never shown.

    Reading the output: encounters missing the patient ID can't be grouped by patient.
    In "Patients by the partitions they appear in", rows such as "train+validation"
    count patients in both. They're expected, since the public docs split by encounter,
    so the organizers' validation and test scores include returning patients. The
    overlap stop applies only to folds the team builds. Encounters per patient show how
    much grouping by patient matters.
    """
    with _check("Q21", show) as report:
        group_col = config.require("DIABETES_GROUP_COLUMN")
        enc_col = config.require("DIABETES_ENCOUNTER_COLUMN")
        enc = _table(tables, "encounters", [enc_col, group_col])
        parts = {}
        for partition in config.PARTITIONS:
            sub = enc[enc[_P] == partition]
            if len(sub):
                parts[partition] = {f"has {group_col}": int(sub[group_col].notna().sum()),
                                    f"missing {group_col}": int(sub[group_col].isna().sum())}
        report.table(f"Encounters with {group_col}, by partition", _parts_wide(parts, "partition"))
        report.table("Patients by the partitions they appear in", _partition_sets(enc, group_col))
        known = enc.dropna(subset=[group_col]).drop_duplicates([_P, enc_col])
        for scope, frame in (("all partitions", known), ("train only", known[known[_P] == "train"])):
            per_patient = frame.groupby(group_col, sort=False).size()
            work = pd.DataFrame({"encounters per patient": _count_bins(per_patient.to_numpy())})
            report.table(f"Patients by encounters per patient, {scope}", so.count_table(work, "encounters per patient"))
    return report


def q22_gim_date_columns(tables, show=True):
    """Q22: columns whose names or dtypes suggest a date, time, or ordering, from names and dtypes only.

    Names are split into words and matched against DATE_NAME_HINTS. No values are read.

    Reading the output: if no column has a datetime dtype and every flagged name is an
    hours-since-admission column, the public docs' statement that years and months were
    removed holds here, so no forward-in-time fold or year subgroup is possible within
    training. Q19 lists every file's columns, including tables not loaded.
    """
    with _check("Q22", show) as report:
        _require_tables(tables)
        schema = config.require("DIABETES_SCHEMA")
        rows, datetimes = [], 0
        for name, frame in tables.items():
            names, _ = _frame_names(name, frame, schema)
            spec = schema.get(name, {}).get("columns", {})
            for column, shown in zip(frame.columns, names):
                if column == _P:
                    continue
                hints = _name_hints(str(column), DATE_NAME_HINTS)
                is_datetime = pd.api.types.is_datetime64_any_dtype(frame[column])
                datetimes += int(is_datetime)
                if hints or is_datetime:
                    rows.append({"table": name, "column": shown, "dtype": str(frame[column].dtype),
                                 "schema type": spec.get(column, ""), "name hints": ", ".join(hints),
                                 "datetime dtype": "yes" if is_datetime else "no"})
        report.table("Columns whose name or dtype suggests time", so.mark_aggregate(pd.DataFrame(
            rows, columns=["table", "column", "dtype", "schema type", "name hints", "datetime dtype"])))
        report.note(f"Columns with a datetime dtype: {datetimes}.")
    return report


def q23_gim_time_ranges(tables, show=True):
    """Q23: p1, p50, and p99 of each hours-since-admission column, and how many values are negative.

    The columns are those DIABETES_SCHEMA types as "hours since admission". For
    clinical_orders, end_time before start_time is counted too. Minimum and maximum are
    never shown. In the sign table, "text" counts cells that hold anything other than a
    number. The quantile table prints how many cells hold a number and how many don't,
    so the sign table suppresses each of those two groups on its own: negative against
    zero or positive, and missing against text. The same counts fill in the
    clinical_orders table. With them, "a time missing" gives how many orders miss
    start_time only, end_time only, or both. So that table hides every part when one of
    those, or the orders with both times, is above 0 and below MIN_CELL. Otherwise "end
    after or at start" and "end before start" hide as a pair when either is, since they
    add up to the total minus "a time missing".

    Reading the output: values mostly between 0 and a few hundred suggest hours. Negative
    values are rows from before the GIM ward, such as the emergency department, which
    DIABETES_ALLOW_NEGATIVE_TIMES decides. The share of negative values per table shows
    how much that choice removes.
    """
    with _check("Q23", show) as report:
        _require_tables(tables)
        schema = config.require("DIABETES_SCHEMA")
        quantiles, signs = {}, []
        for name, frame in tables.items():
            for column, kind in schema.get(name, {}).get("columns", {}).items():
                if kind != "hours since admission" or column not in frame.columns:
                    continue
                values, _ = _as_numbers(frame[column])
                label = f"{name}.{column}"
                table = so.quantile_table(pd.DataFrame({"hours": values.to_numpy()}), "hours",
                                          quantiles=(0.01, 0.5, 0.99))
                quantiles[label] = so.mark_aggregate(table.drop(columns="group"))
                numbers = values.to_numpy(dtype=float)
                finite, missing = np.isfinite(numbers), frame[column].isna().to_numpy()
                negative = int((finite & (numbers < 0)).sum())
                parts = _sign_parts(negative, int(finite.sum()) - negative, int(missing.sum()),
                                    int((~finite & ~missing).sum()))
                total = _shown(len(frame))
                signs.append({"column": label, **parts, "total": total, "% negative": _pct(parts["negative"], total)})
        report.table("Hours since admission, p1 p50 p99", _stack(quantiles, "column"))
        report.table("Hours since admission by sign", so.mark_aggregate(pd.DataFrame(
            signs, columns=["column", "negative", "zero or positive", "missing", "text", "total", "% negative"])))
        if "clinical_orders" in tables and {"start_time", "end_time"} <= set(tables["clinical_orders"].columns):
            orders = tables["clinical_orders"]
            start, _ = _as_numbers(orders["start_time"])
            end, _ = _as_numbers(orders["end_time"])
            parts, shown = _order_parts(start, end)
            report.table("clinical_orders end_time against start_time", _parts_table(parts, "rows", shown=shown))
    return report


def q25_gim_numeric_variables(tables, expected_ranges=None, show=True):
    """Q25: rows and p5, p50, p95 of numeric_value per variable, with DIABETES_SOURCE_UNITS beside them.

    expected_ranges, optional, maps a variable to a (low, high) range for flagging a p50
    outside it. No range is built in. Variables with fewer than MIN_CELL rows are merged
    and hidden. Text in numeric_value is counted by shape.

    Reading the output: quantiles in clinical ranges suggest raw values. Values centred
    near 0 with p5 and p95 near -1.6 and 1.6, or all inside 0 to 1, suggest normalized
    values. A shown variable with no unit entry needs one in DIABETES_SOURCE_UNITS before
    it can be a feature with conversion on.
    """
    with _check("Q25", show) as report:
        frame = _table(tables, "numeric_variables", ["variable", "numeric_value"])
        values, text = _as_numbers(frame["numeric_value"])
        work = pd.DataFrame({"variable": frame["variable"].to_numpy(), "value": values.to_numpy()})
        quantiles = so.quantile_table(work, "value", by="variable")
        units = config.get("DIABETES_SOURCE_UNITS") or {}
        visible = _visible_mask(quantiles, "variable")
        quantiles["unit (DIABETES_SOURCE_UNITS)"] = [units.get(str(v), "none") if shown else ""
                                                     for v, shown in zip(quantiles["variable"], visible)]
        if expected_ranges:
            quantiles = _flag_ranges(quantiles, "variable", expected_ranges)
        report.table("numeric_value per variable", so.mark_aggregate(quantiles))
        missing_unit = [str(v) for v, shown in zip(quantiles["variable"], visible) if shown and str(v) not in units]
        if missing_unit:
            report.note(f"Shown variables with no DIABETES_SOURCE_UNITS entry: {', '.join(missing_unit)}.")
        if text.any():
            shapes = pd.DataFrame({"shape": _shapes(frame.loc[text, "numeric_value"]).to_numpy()})
            report.table("numeric_value cells holding text, by shape", so.count_table(shapes, "shape"))
    return report


def q28_gim_age_sex(tables, show=True):
    """Q28: age values and sex codes with counts, and how the encounters and demographics tables agree.

    Ages are counted as they're stored. Groups with fewer than MIN_CELL rows are hidden,
    so the oldest ages may not show. The top-age table counts rows at 95 and above, and
    at 100 and above, to inform the cap.

    Reading the output: ages in steps of 5 match the docs' rounding. The gender and sex
    cross-count shows how the two tables code sex, for example 1 in encounters against
    a letter in demographics. If the model uses age or sex, Stage 2 has to apply the same
    coding.
    """
    with _check("Q28", show) as report:
        enc_col = config.require("DIABETES_ENCOUNTER_COLUMN")
        for table, columns in (("encounters", ("age", "gender")), ("demographics", ("age", "sex"))):
            if table not in tables:
                report.note(f"The {table} table isn't loaded.")
                continue
            frame = _table(tables, table, [enc_col])
            for column in columns:
                if column not in frame.columns:
                    report.note(f"{table} has no {column} column.")
                    continue
                series = frame[column]
                report.table(f"{table}.{column} values",
                             so.count_table(pd.DataFrame({column: series.to_numpy()}), column))
                if column == "age":
                    ages, _ = _as_numbers(series)
                    report.table(f"{table}.age near the top", _parts_table({
                        "under 95": int((ages < 95).sum()), "95 to 99": int(((ages >= 95) & (ages < 100)).sum()),
                        "100 or more": int((ages >= 100).sum()), "missing or text": int(ages.isna().sum())}, "rows"))
                    report.table(f"{table}.age multiples of 5", _parts_table({
                        "a multiple of 5": int((ages % 5 == 0).sum()),
                        "not a multiple of 5": int((ages.notna() & (ages % 5 != 0)).sum()),
                        "missing or text": int(ages.isna().sum())}, "rows"))
        if "encounters" in tables and "demographics" in tables:
            enc = _table(tables, "encounters", [enc_col])
            demo = _table(tables, "demographics", [enc_col])
            if "gender" in enc.columns and "sex" in demo.columns:
                merged = enc[[_P, enc_col, "gender"]].merge(demo[[_P, enc_col, "sex"]].drop_duplicates([_P, enc_col]),
                                                            on=[_P, enc_col], how="inner")
                report.table("encounters.gender against demographics.sex", so.count_table(merged, ["gender", "sex"]))
    return report


def q29_gim_demographics(tables, show=True):
    """Q29: counts per value of each column listed in DIABETES_CATEGORY_LEVELS, wherever it's loaded.

    Groups with fewer than MIN_CELL rows are merged and hidden. When AGE_BAND_EDGES is
    set, age bands are counted too. Other demographics columns not in the levels list
    are named.

    Reading the output: a column whose groups are mostly hidden is too fine to report as
    a subgroup without merging levels. Columns and bands with large groups are candidates
    for DIABETES_SUBGROUP_COLUMNS and give level lists for DIABETES_CATEGORY_LEVELS.
    """
    with _check("Q29", show) as report:
        _require_tables(tables)
        schema = config.require("DIABETES_SCHEMA")
        levels = config.get("DIABETES_CATEGORY_LEVELS") or {}
        parts = {}
        for column in levels:
            for table in _tables_with_column(schema, column):
                if table in tables and column in tables[table].columns:
                    parts[f"{table}.{column}"] = so.count_table(
                        pd.DataFrame({"value": tables[table][column].to_numpy()}), "value")
        report.table("Rows per value", _stack(parts, "column"))
        edges = config.get("AGE_BAND_EDGES")
        ages = [t for t in ("encounters", "demographics") if t in tables and "age" in tables[t].columns]
        if edges and ages:
            numbers, _ = _as_numbers(tables[ages[0]]["age"])
            cut = pd.cut(numbers, bins=list(edges), right=False,
                         labels=[f"{low:g} to under {high:g}" for low, high in zip(edges, edges[1:])])
            bands = np.select([numbers.isna().to_numpy(), cut.isna().to_numpy()], [None, "outside AGE_BAND_EDGES"],
                              default=cut.astype(str).to_numpy())
            report.table(f"{ages[0]}.age by AGE_BAND_EDGES",
                         so.count_table(pd.DataFrame({"age band": bands}, dtype=object), "age band"))
        else:
            report.note("AGE_BAND_EDGES isn't set, or no age column is loaded, so age bands are skipped.")
        if "demographics" in tables:
            names, _ = _frame_names("demographics", tables["demographics"], schema)
            ids = set(config.require("DIABETES_ID_COLUMNS")) | {_P}
            others = [s for c, s in zip(tables["demographics"].columns, names) if c not in levels and c not in ids]
            if others:
                report.note(f"demographics columns not in DIABETES_CATEGORY_LEVELS: {', '.join(others)}.")
    return report


def q30_gim_free_text(tables, show=True):
    """Q30: which text columns hold long multi-word values, from counts and lengths only.

    For every text column that isn't an ID, it counts non-missing and distinct values,
    and the p50 and p95 of words per value, on a seeded sample of at most SAMPLE_ROWS
    values. Table and column names are also matched against TEXT_NAME_HINTS. No value is
    shown.

    Reading the output: "looks like free text" is a rough flag for a p50 of 5 words or
    more, or a p95 of 10 or more. If no column is flagged, the text flagger has nothing to
    run on for diabetes. A flagged column would need the same never-print handling as
    heart notes (DIABETES_TEXT_COLUMNS).
    """
    with _check("Q30", show) as report:
        _require_tables(tables)
        schema = config.require("DIABETES_SCHEMA")
        ids = set(config.never_print_columns()) - set(config.get("DIABETES_TEXT_COLUMNS") or ())
        rows = []
        for name, frame in tables.items():
            names, _ = _frame_names(name, frame, schema)
            for column, shown in zip(frame.columns, names):
                series = frame[column]
                if column == _P or column in ids or not _is_text(series):
                    continue
                filled = _filled_text(series)
                text = series[filled].astype(str)
                if len(text) > SAMPLE_ROWS:
                    picks = config.rng(f"explore_text_{name}_{column}").choice(len(text), SAMPLE_ROWS, replace=False)
                    text = text.iloc[np.sort(picks)]
                words = text.str.count(r"\S+").astype(float)
                summary = so.quantile_summary(words.to_numpy(), quantiles=(0.5, 0.95), name="words")
                p50, p95 = summary["p50"], summary["p95"]
                flag = (isinstance(p50, float) and p50 >= 5) or (isinstance(p95, float) and p95 >= 10)
                hint = bool(_name_hints(str(column), TEXT_NAME_HINTS) or _name_hints(name, TEXT_NAME_HINTS))
                rows.append({"table": name, "column": shown, "non-missing": _shown(int(filled.sum())),
                             "distinct values": int(series.nunique()), "words p50": p50, "words p95": p95,
                             "name suggests text": "yes" if hint else "no",
                             "looks like free text": "yes" if flag else "no"})
        report.table("Text columns", so.mark_aggregate(pd.DataFrame(rows, columns=[
            "table", "column", "non-missing", "distinct values", "words p50", "words p95", "name suggests text",
            "looks like free text"])))
        flagged = [f"{r['table']}.{r['column']}" for r in rows if r["looks like free text"] == "yes"]
        report.note(f"Columns that look like free text: {', '.join(flagged) if flagged else 'none'}.")
    return report


# ---- helpers: inputs ------------------------------------------------------------------------

def _require_tables(tables):
    if tables is None:
        raise ExploreError("This check needs the loaded tables, as tables={table name: DataFrame}.")
    for name, frame in tables.items():
        if _P not in frame.columns:
            raise ExploreError(f"Table {name} has no {_P} column. Add it when loading, since keys hold within "
                               "one partition.")


def _table(tables, name, columns=(), partitions=None):
    """One loaded table, checked for the partition column and the columns a check needs."""
    _require_tables(tables)
    if name not in tables:
        raise ExploreError(f"This check needs the {name} table, which isn't loaded.")
    frame = tables[name]
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise ExploreError(f"Table {name} has no column {', '.join(missing)}. Q04 or Q19 lists what it has.")
    if partitions is not None:
        frame = frame[frame[_P].isin(_partitions(partitions))]
    return frame


def _partitions(partitions):
    chosen = list(config.PARTITIONS) if partitions is None else (
        [partitions] if isinstance(partitions, str) else list(partitions))
    unknown = [p for p in chosen if p not in config.PARTITIONS]
    if unknown or not chosen:
        raise ExploreError(f"Partitions must be among: {', '.join(config.PARTITIONS)}.")
    return chosen


def _question_ids(question_ids, track):
    if isinstance(question_ids, str) and question_ids.strip().lower() == "all":
        chosen = config.track_name(track)
        return [q.qid for q in QUESTIONS.values() if q.answered_by == _HDN and q.track in (None, chosen)]
    if isinstance(question_ids, (str, int)):
        question_ids = [question_ids]
    ids = []
    for value in question_ids:
        qid = _normalize_id(value)
        if qid not in ids:
            ids.append(qid)
    if not ids:
        raise ExploreError("Pass at least one question ID, such as ['Q04'], or 'all'.")
    return ids


def _normalize_id(value):
    match = re.fullmatch(r"[Qq]?0*(\d{1,2})", str(value).strip())
    qid = f"Q{int(match.group(1)):02d}" if match else None
    if qid not in QUESTIONS:
        raise ExploreError("Question IDs run from Q01 to Q35. list_questions() shows them all.")
    return qid


def _track_for(ids, track):
    if track is not None:
        return config.track_name(track)
    if any(QUESTIONS[q].answered_by == _HDN and QUESTIONS[q].track for q in ids):
        return config.track_name()
    return config.get("TRACK")


def _runs(question, track):
    return question.answered_by == _HDN and (question.track is None or question.track == track)


def _heart_format():
    return config.require("HEART_TIMESTAMP_FORMAT")


def _heart_text_column(tables):
    frame = _table(tables, "presenting_complaint")
    for column in config.require("HEART_TEXT_COLUMNS"):
        if column in frame.columns:
            return column
    raise ExploreError("presenting_complaint has none of the HEART_TEXT_COLUMNS.")


def _tables_with_column(schema, column):
    return [table for table, spec in schema.items() if column in spec.get("columns", {})]


def _heart_time_columns(tables):
    """(table, column) for each heart time column that is loaded, in schema order."""
    schema = config.require("HEART_SCHEMA")
    _require_tables(tables)
    out = []
    for table, spec in schema.items():
        for column, kind in spec.get("columns", {}).items():
            if kind in ("UTC timestamp", "not given") and table in tables and column in tables[table].columns:
                out.append((table, column))
    return out


def _timed_sources(tables):
    """(table, time column) pairs to place in the window: both lab times, then each timed table."""
    sources = [("labs", c) for c in ("collection_time", "result_available_time")
               if "labs" in tables and c in tables["labs"].columns]
    for table, column in config.require("HEART_TIME_COLUMNS").items():
        if table in tables and column in tables[table].columns:
            sources.append((table, column))
    return sources


def _binary_labels(labels, enc_col, label_col):
    """Label rows coded 0 or 1, as (partition, encounter, event), every row kept. Other values are dropped."""
    numbers = pd.to_numeric(labels[label_col], errors="coerce")
    keep = numbers.isin([0, 1]).to_numpy()
    out = labels.loc[keep, [_P, enc_col]].reset_index(drop=True)
    out["event"] = numbers[keep].astype(int).to_numpy()
    return out


# ---- helpers: times and windows ---------------------------------------------------------------

def _parse_times(values, fmt):
    """UTC times from text. Text that doesn't parse becomes NaT, and nothing is echoed."""
    if pd.api.types.is_datetime64_any_dtype(values):
        return pd.to_datetime(values, utc=True)
    return pd.to_datetime(values, format=fmt, utc=True, errors="coerce")


def _index_frame(tables):
    """(partition, encounter, index time) per encounter. Repeated keys keep their first row."""
    enc_col = config.require("HEART_ENCOUNTER_COLUMN")
    index_col = config.require("HEART_INDEX_TIME_COLUMN")
    enc = _table(tables, "encounters", [enc_col, index_col])
    out = enc[[_P, enc_col, index_col]].drop_duplicates([_P, enc_col]).reset_index(drop=True)
    out["_index_time"] = _parse_times(out[index_col], _heart_format())
    return out[[_P, enc_col, "_index_time"]]


def _window_status(frame, time_col, index):
    """Each row's place relative to its own encounter's window, as text, in the frame's row order.

    Edges follow windows.before_start() and windows.after_end(), the window filter's own
    rule, so an offset within windows.EDGE_HOURS of an edge counts as on it.
    """
    enc_col = config.require("HEART_ENCOUNTER_COLUMN")
    hours = config.require("HEART_WINDOW_HOURS")
    lookback = config.require("HEART_WINDOW_LOOKBACK_HOURS")
    keyed = frame[[_P, enc_col, time_col]].reset_index(drop=True).merge(index, on=[_P, enc_col], how="left",
                                                                        indicator=True)
    raw = keyed[time_col]
    times = _parse_times(raw, _heart_format())
    offset = ((times - keyed["_index_time"]) / pd.Timedelta(hours=1)).to_numpy(dtype=float, na_value=np.nan)
    end, start = float(hours), -float(lookback)
    status = np.select(
        [keyed["_merge"].eq("left_only").to_numpy(), keyed["_index_time"].isna().to_numpy(), raw.isna().to_numpy(),
         times.isna().to_numpy(), windows.before_start(offset, start), windows.before_start(offset, 0.0),
         ~windows.after_end(offset, end, False), ~windows.after_end(offset, end, True)],
        ["no matching encounter", "index time missing or unparsed", "time missing", "time unparsed",
         "before the window", "in the lookback", "inside", "at the end"],
        default="after the end")
    return pd.Series(status, index=frame.index, name="status")


def _in_window(frame, time_col, index):
    status = _window_status(frame, time_col, index)
    inside = status.isin(["inside", "in the lookback"])
    if config.require("WINDOW_END_INCLUSIVE"):
        inside = inside | status.eq("at the end")
    return inside.to_numpy()


def _month_text(value):
    if isinstance(value, (int, float, np.number)) and not isinstance(value, bool) and np.isfinite(value):
        month = int(np.floor(value))
        return f"{month // 12:04d}-{month % 12 + 1:02d}"
    return value


# ---- helpers: presence per encounter (Q18) ------------------------------------------------------

def _label_by_key(keys, labels, enc_col, label_col):
    """Each key's 0 or 1 label, or NaN, when the label table has one row per encounter. Else None."""
    key = [_P, enc_col]
    if labels.duplicated(key).any():
        return None
    coded = _binary_labels(labels, enc_col, label_col)
    merged = keys[key].reset_index(drop=True).merge(coded, on=key, how="left")
    return merged["event"].to_numpy()


def _heart_presence(tables, partitions, in_window):
    """(encounter keys, {variable: present per encounter}, hidden variables, {group: values})."""
    enc_col = config.require("HEART_ENCOUNTER_COLUMN")
    hospital = config.require("HEART_HOSPITAL_COLUMN")
    key = [_P, enc_col]
    enc = _table(tables, "encounters", [enc_col, hospital], partitions=partitions)
    base = enc.drop_duplicates(key).reset_index(drop=True)
    index = _index_frame(tables) if in_window else None
    present, hidden = {}, 0
    skip = set(key) | {hospital, config.require("HEART_INDEX_TIME_COLUMN")}
    names, _ = _frame_names("encounters", base, config.require("HEART_SCHEMA"))
    for column, shown in zip(base.columns, names):
        if column not in skip:
            present[f"encounters.{shown}"] = base[column].notna().to_numpy()
    time_columns = dict(config.require("HEART_TIME_COLUMNS"))
    if in_window:
        time_columns["labs"] = config.require("LAB_TIME_COLUMN")
    for table, var_col in (("labs", "test_name"), ("vitals", "vital_type")):
        if table not in tables:
            continue
        frame = _table(tables, table, [enc_col, var_col, "value"], partitions=partitions)
        ok = frame["value"].notna().to_numpy()
        if in_window:
            ok = ok & _in_window(frame, time_columns[table], index)
        hits = frame.loc[ok, key + [var_col]].drop_duplicates()
        for variable, group in hits.groupby(var_col, sort=True):
            has = _has_key(base, group, key)
            if has.sum() >= config.require("MIN_CELL"):
                present[f"{table}: {variable}"] = has
            else:
                hidden += 1
    text_columns = set(config.require("HEART_TEXT_COLUMNS"))
    for table in ("ecg", "imaging", "comorbidities", "admission_reasons", "presenting_complaint"):
        if table not in tables:
            continue
        frame = _table(tables, table, [enc_col], partitions=partitions)
        ok = np.ones(len(frame), dtype=bool)
        for column in text_columns & set(frame.columns):
            ok = ok & _filled_text(frame[column]).to_numpy()
        if in_window and table in time_columns and time_columns[table] in frame.columns:
            ok = ok & _in_window(frame, time_columns[table], index)
        present[f"{table} (any row)"] = _has_key(base, frame[ok], key)
    groups = {hospital: base[hospital].to_numpy()}
    label_table, label_col = config.require("HEART_LABEL_TABLE"), config.require("HEART_LABEL_COLUMN")
    if label_table in tables:
        labels = _table(tables, label_table, [enc_col, label_col], partitions=partitions)
        values = _label_by_key(base, labels, enc_col, label_col)
        if values is not None:
            groups["label"] = values
    return base[key], present, hidden, groups


def _diabetes_presence(tables, partitions):
    """(encounter keys, {variable: present per encounter}, hidden variables, {group: values})."""
    enc_col = config.require("DIABETES_ENCOUNTER_COLUMN")
    key = [_P, enc_col]
    enc = _table(tables, "encounters", [enc_col], partitions=partitions)
    base = enc[key].drop_duplicates().reset_index(drop=True)
    present, hidden = {}, 0
    ids = set(config.require("DIABETES_ID_COLUMNS"))
    label_col = config.get("DIABETES_LABEL_COLUMN")   # the label may sit in encounters (pending kickoff docs)
    outcomes = set(config.require("DIABETES_OUTCOME_COLUMNS")) | {label_col}
    names, _ = _frame_names("encounters", enc, config.require("DIABETES_SCHEMA"))
    for column, shown in zip(enc.columns, names):
        if column not in set(key) | ids | outcomes:
            present[f"encounters.{shown}"] = _has_key(base, enc[enc[column].notna()], key)
    if "numeric_variables" in tables:
        frame = _table(tables, "numeric_variables", [enc_col, "variable", "numeric_value"], partitions=partitions)
        hits = frame.loc[frame["numeric_value"].notna().to_numpy(), key + ["variable"]].drop_duplicates()
        for variable, group in hits.groupby("variable", sort=True):
            has = _has_key(base, group, key)
            if has.sum() >= config.require("MIN_CELL"):
                present[f"numeric_variables: {variable}"] = has
            else:
                hidden += 1
    groups = {}
    label_table = config.get("DIABETES_LABEL_TABLE")
    if label_table and label_col and label_table in tables:
        labels = _table(tables, label_table, [enc_col, label_col], partitions=partitions)
        values = _label_by_key(base, labels, enc_col, label_col)
        if values is not None:
            groups["label"] = values
    return base, present, hidden, groups


# ---- helpers: tables and counts -----------------------------------------------------------------

def _k():
    return config.require("MIN_CELL")


def _shown(count):
    """A count on its own, or SUPPRESSED when it's above 0 and below MIN_CELL."""
    count = int(count)
    return count if count == 0 or count >= _k() else so.SUPPRESSED


def _pct(value, total):
    if isinstance(value, (int, np.integer)) and isinstance(total, (int, np.integer)) and total:
        return round(100.0 * int(value) / int(total), 1)
    return so.SUPPRESSED if value == so.SUPPRESSED else ""


def _parts_table(parts, label, shown=None):
    """Named parts of one total, suppressed together, then the total and each part's share.

    safe_output.safe_counts() suppresses the parts, unless shown already gives each
    part's count or SUPPRESSED.
    """
    if shown is None:
        shown = so.safe_counts({name: int(value) for name, value in parts.items()})
    total = _shown(sum(int(v) for v in parts.values()))
    rows = [{label: name, "n": value, "pct": _pct(value, total)} for name, value in shown.items()]
    rows.append({label: "Total", "n": total, "pct": 100.0 if isinstance(total, int) and total else ""})
    return so.mark_aggregate(pd.DataFrame(rows, columns=[label, "n", "pct"]))


def _parts_wide(groups, label, share=None):
    """One row per name, each splitting its own total into the same named parts.

    Parts are suppressed together within each row by safe_output.safe_counts(), then the
    row's total is shown when it's 0 or at least MIN_CELL. share names a part whose
    percentage of the total gets a column.
    """
    rows, names = [], None
    for name, parts in groups.items():
        names = names or list(parts)
        if list(parts) != names:
            raise ExploreError("Every row of a parts table needs the same parts.")
        shown = so.safe_counts({part: int(parts[part]) for part in names})
        total = _shown(sum(int(v) for v in parts.values()))
        row = {label: name, **shown, "total": total}
        if share is not None:
            row[f"% {share}"] = _pct(shown[share], total)
        rows.append(row)
    columns = [label] + (names or []) + ["total"] + ([f"% {share}"] if share is not None else [])
    return so.mark_aggregate(pd.DataFrame(rows, columns=columns))


def _sign_parts(negative, positive, missing, text):
    """Q23's counts for one column, suppressed as two pairs: its numbers by sign, and its other cells.

    The quantile table prints how many cells hold a number (negative plus zero or
    positive) and how many don't (missing plus text), and hides both counts when either
    is above 0 and below MIN_CELL. So a pair hides whole when one of its parts is above 0
    and below MIN_CELL, since the other part would be its public total minus the part
    shown. Every part hides when the quantile table hides its two counts.
    """
    k = _k()

    def small(count):
        return 0 < count < k

    parts = {"negative": negative, "zero or positive": positive, "missing": missing, "text": text}
    if small(negative + positive) or small(missing + text):
        return {name: so.SUPPRESSED for name in parts}
    for pair in (("negative", "zero or positive"), ("missing", "text")):
        if any(small(parts[name]) for name in pair):
            parts.update({name: so.SUPPRESSED for name in pair})
    return parts


def _order_parts(start, end):
    """Q23's clinical_orders counts, and what shows of them beside the quantile table's counts.

    The quantile table prints how many start_time and end_time cells hold no number.
    With those, "a time missing" gives how many orders miss start_time only, end_time
    only, or both. So every part hides when one of those, or the orders with both times,
    is above 0 and below MIN_CELL. Otherwise the two orderings hide as a pair when
    either is, since their sum is the total minus "a time missing".
    """
    k = _k()

    def small(count):
        return 0 < count < k

    no_start, no_end = start.isna().to_numpy(), end.isna().to_numpy()
    timed = ~no_start & ~no_end
    parts = {"end after or at start": int((timed & (end >= start).to_numpy()).sum()),
             "end before start": int((timed & (end < start).to_numpy()).sum()),
             "a time missing": int((no_start | no_end).sum())}
    shown = dict(parts)
    if any(small(int(cell.sum())) for cell in (timed, no_start & ~no_end, ~no_start & no_end, no_start & no_end)):
        shown = {name: so.SUPPRESSED for name in parts}
    elif small(parts["end after or at start"]) or small(parts["end before start"]):
        shown.update({"end after or at start": so.SUPPRESSED, "end before start": so.SUPPRESSED})
    return parts, shown


def _suppress_split(n, part, k):
    """Rows to hide when each row splits n into part and n - part, and zero parts may show.

    It follows safe_output.suppress_rows(n, events), except that a part of 0 doesn't hide
    a row: a row is hidden when n, the part, or the rest is above 0 and below k. More rows
    are then hidden, smallest first, until at least 2 are hidden, their n adds up to at
    least k, and their parts each add up to 0 or at least k. So no column total minus the
    shown rows reveals a small count. It's local to explore, for missing-value counts,
    which the foundation's assumptions treat like "no missing values" (pending organizers).
    """
    n = np.asarray(n, dtype=np.int64)
    a = np.asarray(part, dtype=np.int64)
    if n.shape != a.shape or (a < 0).any() or (a > n).any():
        raise so.OutputRuleError("Each part must be between 0 and its row's count.")
    b = n - a

    def small(x):
        return (x > 0) & (x < k)

    hide = (n > 0) & ((n < k) | small(a) | small(b))
    while hide.any() and not hide.all():
        sums = (int(n[hide].sum()), int(a[hide].sum()), int(b[hide].sum()))
        if hide.sum() >= 2 and sums[0] >= k and all(s == 0 or s >= k for s in sums[1:]):
            break
        visible = np.flatnonzero(~hide)
        positive = visible[n[visible] > 0]
        pool = positive if positive.size else visible
        hide[pool[np.argmin(n[pool])]] = True
    return hide


def _missing_table(group_name, groups, missing):
    """Encounters, missing, and present per group, with _suppress_split() deciding what shows."""
    k = _k()
    frame = pd.DataFrame({"group": pd.Series(groups, dtype=object), "missing": np.asarray(missing, dtype=int)})
    frame["group"] = [so.MISSING_LABEL if pd.isna(g) else g for g in frame["group"]]
    grouped = frame.groupby("group", sort=False)["missing"].agg(["size", "sum"])
    order = sorted(range(len(grouped)), key=lambda i: _sort_key(grouped.index[i]))
    grouped = grouped.iloc[order]
    n, m = grouped["size"].to_numpy(), grouped["sum"].to_numpy()
    hide = _suppress_split(n, m, k)
    rows = [{group_name: label, "n": int(ni), "missing": int(mi), "present": int(ni - mi),
             "missing rate": round(mi / ni, 4) if ni else ""}
            for label, ni, mi, hidden in zip(grouped.index, n, m, hide) if not hidden]
    if hide.any():
        ns, ms = int(n[hide].sum()), int(m[hide].sum())
        ok = ns >= k and all(s == 0 or s >= k for s in (ms, ns - ms))
        count = int(hide.sum())
        rows.append({group_name: f"{count} group{'s' if count > 1 else ''} suppressed",
                     "n": ns if ns >= k else so.SUPPRESSED, "missing": ms if ok else so.SUPPRESSED,
                     "present": ns - ms if ok else so.SUPPRESSED,
                     "missing rate": round(ms / ns, 4) if ok and ns else so.SUPPRESSED})
    return so.mark_aggregate(pd.DataFrame(rows, columns=[group_name, "n", "missing", "present", "missing rate"]))


def _stack(parts, label):
    """Aggregate tables with the same columns, stacked under a leading label column."""
    frames = []
    for name, table in parts.items():
        if not so.is_aggregate(table):
            raise so.OutputRuleError("Only aggregate tables can be stacked.")
        frame = table.copy()
        frame.insert(0, label, name)
        frames.append(frame)
    if not frames:
        return so.mark_aggregate(pd.DataFrame(columns=[label]))
    columns = list(frames[0].columns)
    if any(list(f.columns) != columns for f in frames):
        raise ExploreError("Tables stacked together need the same columns.")
    kept = [f for f in frames if len(f)] or frames[:1]
    return so.mark_aggregate(pd.concat(kept, ignore_index=True))


def _sort_key(value):
    """Numbers in numeric order, then text, so group labels 9 and 10 sort as numbers."""
    if isinstance(value, (int, float, np.number)) and not isinstance(value, (bool, np.bool_)):
        return (0, float(value), "")
    return (1, 0.0, str(value))


def _has_key(base, rows, key):
    """For each row of base, whether rows holds the same key."""
    hits = rows[key].drop_duplicates().assign(_hit=True)
    return base[key].reset_index(drop=True).merge(hits, on=key, how="left")["_hit"].notna().to_numpy()


def _partition_sets(frame, id_col):
    """Count IDs by the set of partitions each appears in, such as "train+validation"."""
    pairs = frame[[_P, id_col]].dropna().drop_duplicates()
    order = [p for p in config.PARTITIONS if (pairs[_P] == p).any()]
    present = pd.crosstab(pairs[id_col], pairs[_P]).reindex(columns=order, fill_value=0).to_numpy() > 0
    labels = ["+".join(p for p, flag in zip(order, row) if flag) for row in present]
    return so.count_table(pd.DataFrame({"partitions": labels}, dtype=object), "partitions")


def _join_check(tables, base_table, enc_col):
    base = _table(tables, base_table, [enc_col])
    keys = base[[_P, enc_col]].drop_duplicates()
    parts = {}
    for name, frame in tables.items():
        if name == base_table or enc_col not in frame.columns:
            continue
        same = _has_key(frame, keys, [_P, enc_col])
        elsewhere = frame[enc_col].isin(keys[enc_col]).to_numpy() & ~same
        parts[name] = {"same partition": int(same.sum()), "only another partition": int(elsewhere.sum()),
                       "no encounter": int((~same & ~elsewhere).sum())}
    return _parts_wide(parts, "table")


def _rows_per_partition(tables):
    records = []
    for name, frame in tables.items():
        counts = frame[_P].value_counts()
        for partition in config.PARTITIONS:
            records.append({"table": name, "partition": partition, "rows": int(counts.get(partition, 0))})
        other = len(frame) - sum(int(counts.get(p, 0)) for p in config.PARTITIONS)
        if other:
            records.append({"table": name, "partition": "(another value)", "rows": int(other)})
    return so.suppress_table(pd.DataFrame(records, columns=["table", "partition", "rows"]), ["table", "partition"],
                             n="rows")


def _schema_comparison(track, tables):
    schema = config.track_setting("SCHEMA", track)
    rows = []
    for name in list(schema) + [t for t in tables if t not in schema]:
        expected = list(schema.get(name, {}).get("columns", {}))
        if name not in tables:
            rows.append({"table": name, "status": "not loaded", "missing columns": "", "extra columns": "",
                         "order": ""})
            continue
        loaded = [c for c in tables[name].columns if c != _P]
        present = [str(c) for c in loaded]
        shown, suspect = _shown_names(name, present, schema, sample=tables[name][loaded].head(200))
        missing = [c for c in expected if c not in present]
        extra = [s for c, s in zip(present, shown) if c not in expected]
        if name not in schema:
            status = "not in schema"
        elif suspect:
            status = "header not recognized"
        else:
            status = "differs" if missing or extra else "matches"
        same_order = [c for c in present if c in expected] == [c for c in expected if c in present]
        rows.append({"table": name, "status": status, "missing columns": _join_names(missing),
                     "extra columns": _join_names(extra), "order": "same" if same_order else "different"})
    columns = ["table", "status", "missing columns", "extra columns", "order"]
    return so.mark_aggregate(pd.DataFrame(rows, columns=columns))


def _overviews(track, tables):
    schema = config.track_setting("SCHEMA", track)
    parts = {}
    for name, frame in tables.items():
        names, _ = _frame_names(name, frame, schema)
        view = frame.copy(deep=False)
        view.columns = names
        overview = so.column_overview(view)
        spec = schema.get(name, {}).get("columns", {})
        overview["schema type"] = [spec.get(str(c), "") for c in frame.columns]
        parts[name] = so.mark_aggregate(overview)
    return _stack(parts, "table")


def _key_duplicates(track, tables):
    schema = config.track_setting("SCHEMA", track)
    parts = {}
    for name, frame in tables.items():
        key = list(schema.get(name, {}).get("key", ()))
        if not key or any(c not in frame.columns for c in key):
            continue
        repeated = frame.duplicated([_P] + key, keep=False).to_numpy()
        parts[f"{name} ({', '.join(key)})"] = {"rows with a unique key": int((~repeated).sum()),
                                               "rows sharing a key": int(repeated.sum())}
    return _parts_wide(parts, "table and key")


def _na_literal_table(raw, schema):
    parts = {}
    for table, frame in raw.items():
        names, _ = _frame_names(table, frame, schema)
        for column, shown in zip(frame.columns, names):
            if column == _P:
                continue
            values = frame[column].astype(str)
            literal = values[values.isin(NA_LIKE_LITERALS)].value_counts()
            found = {("(empty)" if text == "" else f"'{text}'"): int(count) for text, count in literal.items()}
            spaces = int((values.str.strip().eq("") & values.ne("")).sum())
            if spaces:
                found["(spaces only)"] = spaces
            if found:
                found["any other text"] = len(values) - sum(found.values())
                parts[f"{table}.{shown}"] = _parts_table(found, "cell")
    return _stack(parts, "column")


def _visible_mask(table, label_col):
    """True for rows that show a real group, not the merged suppressed row or the total."""
    labels = table[label_col].astype(str)
    return ~(labels.str.fullmatch(r"\d+ groups? suppressed") | labels.eq("Total") | labels.eq(so.SUPPRESSED)).to_numpy()


def _visible_rows(table, label_col):
    return table[_visible_mask(table, label_col)]


def _hides_a_group(table, label_col):
    """True when a count table merged any group into its "N groups suppressed" row."""
    return bool(table[label_col].astype(str).str.fullmatch(r"\d+ groups? suppressed").any())


def _flag_ranges(table, var_col, ranges):
    flags = []
    for _, row in table.iterrows():
        bounds = ranges.get((str(row[var_col]), str(row.get("unit", ""))), ranges.get(str(row[var_col])))
        p50 = row.get("p50")
        if bounds is None or not isinstance(p50, (int, float)):
            flags.append("")
        else:
            flags.append("p50 outside the range" if not bounds[0] <= p50 <= bounds[1] else "p50 inside the range")
    table = table.copy()
    table["expected range"] = flags
    return so.mark_aggregate(table)


def _conversion(variable, unit, targets, unit_map):
    target = targets.get(variable)
    if target is None:
        return "no target unit"
    if unit == target:
        return "already the target unit"
    return "UNIT_MAP converts it" if (variable, unit, target) in unit_map else "no UNIT_MAP entry"


def _count_bins(counts):
    bins = np.select([counts == 1, counts == 2, counts <= 4, counts <= 9], ["01", "02", "03 to 04", "05 to 09"],
                     default="10 or more")
    return pd.Series(bins, dtype=object).to_numpy()


# ---- helpers: names, text, and numbers ------------------------------------------------------

def _shown_names(table, names, schema, sample=None):
    """Column names safe to print, and whether the header looks like data instead of names.

    For a known table whose header holds none of the expected names, every name is
    hidden. For an unknown table, every name is hidden if any of them isn't a plain name,
    or if sample (the first rows, as text) shows the header cells shaped like the values
    below them, as a data row would be. Otherwise a name that isn't plain is hidden alone.
    """
    names = [str(n) for n in names]
    known_all = config.schema_column_names() | {_P}
    expected = set(schema.get(table, {}).get("columns", {}))
    plain = [n in known_all or bool(_PLAIN_NAME.fullmatch(n)) for n in names]
    if table in schema and expected:
        suspect = not (set(names) & expected)
    else:
        suspect = not all(plain) or (sample is not None and _header_like_values(names, sample))
    if suspect:
        return [f"(hidden name {i + 1})" for i in range(len(names))], True
    return [n if ok else f"(hidden name {i + 1})" for i, (n, ok) in enumerate(zip(names, plain))], False


def _frame_names(table, frame, schema):
    """_shown_names() for a loaded table, using its first rows as the sample."""
    return _shown_names(table, frame.columns, schema, sample=frame.head(200))


def _header_like_values(names, sample):
    """True when at least half the header cells share a shape with values in their own column."""
    checked = matched = 0
    for position, name in enumerate(names[: sample.shape[1]]):
        values = sample.iloc[:, position]
        values = values[values.notna()].astype(str)
        values = values[values.str.strip() != ""]
        if values.empty:
            continue
        checked += 1
        matched += int(_shapes(pd.Series([name])).iloc[0] in set(_shapes(values)))
    return checked > 0 and 2 * matched >= checked


def _masked(text):
    """Text with runs of four or more digits shown as #, in case a name holds an ID."""
    return re.sub(r"\d{4,}", lambda m: "#" * len(m.group()), str(text))


def _join_names(names, limit=20):
    names = list(names)
    shown = ", ".join(names[:limit])
    return shown + (f", and {len(names) - limit} more" if len(names) > limit else "")


def _name_hints(name, hints, suffixes=()):
    """The hints found among a name's words, split on case changes and non-letters."""
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", name)
    words = [w for w in re.split(r"[^A-Za-z0-9]+", spaced.lower()) if w]
    found = [h for h in hints if h in words]
    found += [f"ends with {s}" for s in suffixes if words and words[-1] == s and len(words) > 1]
    return found


def _is_text(series):
    return not (pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series)
                or pd.api.types.is_datetime64_any_dtype(series))


def _filled_text(series):
    """True where a cell holds text that isn't empty or only spaces."""
    return series.notna() & series.astype(str).str.strip().ne("")


def _as_numbers(series):
    """(numbers, mask of cells holding text that isn't a number). Numeric columns pass through."""
    if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        return series.astype(float), pd.Series(False, index=series.index)
    numbers = pd.to_numeric(series, errors="coerce").astype(float)
    return numbers, series.notna() & numbers.isna()


def _shapes(values, keep="", limit=32):
    """Each value's layout: digits as 9, letters as a (except those in keep), spaces squeezed."""
    text = values.astype(str).str.replace(r"\s+", " ", regex=True)
    text = text.str.replace(r"\d", "9", regex=True)
    text = text.str.replace(r"[^\W\d_" + re.escape(keep) + r"]" if keep else r"[^\W\d_]", "a", regex=True)
    long = text.str.len() > limit
    return text.where(~long, text.str.slice(0, limit) + "+")


def _word(term):
    """A whole-word, any-spacing pattern for a term or phrase."""
    return r"(?<!\w)" + r"\s+".join(re.escape(p) for p in str(term).split()) + r"(?!\w)"


def _after_cue(cues, term):
    """A pattern for term coming after one of cues within the same sentence."""
    options = "|".join(r"\s+".join(re.escape(p) for p in str(c).split()) for c in cues)
    return r"(?<!\w)(?:" + options + r")(?!\w)[^.!?;\n]*?" + _word(term)


def _contains(text, pattern):
    return text.str.contains(pattern, case=False, regex=True, na=False)


def _term_hits(series, terms):
    text = series.where(series.notna(), "").astype(str)
    return pd.DataFrame({term: _contains(text, _word(term)).to_numpy() for term in terms})


# ---- helpers: files ---------------------------------------------------------------------------

def _walk(root, max_depth, limit=WALK_LIMIT):
    """[(folder relative to root, [(file name, bytes)])], skipping hidden entries, not following links."""
    root = Path(root)
    if not root.is_dir():
        raise ExploreError("The data folder given doesn't exist or isn't a folder.")
    out, seen, stopped = [], 0, False
    for folder, dirs, names in os.walk(root):
        relative = Path(folder).relative_to(root)
        dirs[:] = sorted(d for d in dirs if not d.startswith(".")) if len(relative.parts) < max_depth else []
        entries = []
        for name in sorted(n for n in names if not n.startswith(".")):
            if seen >= limit:
                stopped = True
                break
            try:
                size = (Path(folder) / name).stat().st_size
            except OSError:
                size = None
            entries.append((name, size))
            seen += 1
        out.append((relative, entries))
        if stopped:
            break
    return out, stopped


def _listing_table(listing, listing_limit):
    rows = []
    for folder, entries in listing:
        where = _masked(folder.as_posix()) if folder.parts else "."
        if len(entries) > listing_limit:
            by_kind = {}
            for name, size in entries:
                kind = "".join(Path(name).suffixes[-2:]).lower() or "(no extension)"
                count, total = by_kind.get(kind, (0, 0))
                by_kind[kind] = (count + 1, total + (size or 0))
            for kind, (count, total) in sorted(by_kind.items()):
                rows.append({"folder": where, "file": f"{count} files ending {_masked(kind)}",
                             "size_kb": round(total / 1024, 1)})
        else:
            for name, size in entries:
                rows.append({"folder": where, "file": _masked(name),
                             "size_kb": round(size / 1024, 1) if size is not None else ""})
    return so.mark_aggregate(pd.DataFrame(rows, columns=["folder", "file", "size_kb"]))


def _pattern_table(track, root, relpaths):
    """Candidate FILE_PATTERN and PARTITION_TOKENS values, tested against the schema's tables."""
    tables = list(config.track_setting("SCHEMA", track))
    by_length = sorted(tables, key=len, reverse=True)
    words = sorted({w for spellings in _TOKEN_SPELLINGS.values() for w in spellings}, key=len, reverse=True)
    patterns = set()
    for relpath in relpaths:
        folder, _, name = relpath.rpartition("/")
        stem, ext = _split_extension(name)
        table = next((t for t in by_length if _segment(stem, t)), None)
        if table is None:
            continue
        candidate = (folder + "/" if folder else "") + _replace_segment(stem, table, "{table}") + ext
        token = next((w for w in words if _segment(candidate, w)), None)
        if token is not None:
            patterns.add(_replace_segment(candidate, token, "{partition}"))
    token_sets = _token_sets(track)
    expected = len(tables) * len(config.PARTITIONS)
    found = []
    for pattern in sorted(patterns):
        for tokens in token_sets:
            hits = 0
            try:
                for partition in config.PARTITIONS:
                    for table in tables:
                        hits += (root / pattern.format(partition=tokens[partition], table=table)).is_file()
            except (KeyError, IndexError, ValueError):
                break
            if hits:
                found.append({"pattern": _masked(pattern),
                              "tokens (train, validation, test)": ", ".join(tokens[p] for p in config.PARTITIONS),
                              "files found": hits, "files expected": expected})
    found.sort(key=lambda r: -r["files found"])
    columns = ["pattern", "tokens (train, validation, test)", "files found", "files expected"]
    return so.mark_aggregate(pd.DataFrame(found[:5], columns=columns))


def _token_sets(track):
    sets = []
    current = config.get(f"{track.upper()}_PARTITION_TOKENS")
    if current:
        sets.append(dict(current))
    for train in _TOKEN_SPELLINGS["train"]:
        for validation in _TOKEN_SPELLINGS["validation"]:
            for test in _TOKEN_SPELLINGS["test"]:
                tokens = {"train": train, "validation": validation, "test": test}
                if tokens not in sets:
                    sets.append(tokens)
    return sets


def _split_extension(name):
    lowered = name.lower()
    for ext in (".csv.gz", ".csv", ".tsv", ".txt", ".parquet", ".json"):
        if lowered.endswith(ext):
            return name[: -len(ext)], name[-len(ext):]
    stem, dot, ext = name.rpartition(".")
    return (stem, dot + ext) if dot else (name, "")


def _segment(text, word):
    return re.search(r"(?<![A-Za-z0-9])" + re.escape(word) + r"(?![A-Za-z0-9])", text) is not None


def _replace_segment(text, word, replacement):
    return re.sub(r"(?<![A-Za-z0-9])" + re.escape(word) + r"(?![A-Za-z0-9])", lambda m: replacement, text)


def _file_table(path, root, tokens):
    """(partition, table) guessed from a file's name and folders, using the partition tokens."""
    stem, _ = _split_extension(path.name)
    folders = path.relative_to(root).parts[:-1]
    for partition, token in tokens.items():
        if stem.startswith(token + "_"):
            return partition, stem[len(token) + 1:]
        if stem.endswith("_" + token):
            return partition, stem[: -len(token) - 1]
        if token in folders:
            return partition, stem
    return "", stem


def _count_rows(path):
    total = 0
    for chunk in pd.read_csv(path, usecols=[0], dtype=str, keep_default_na=False, na_filter=False,
                             chunksize=CHUNK_ROWS):
        total += len(chunk)
    return total


def _first_dtypes(path, track, table, header):
    options = config.read_csv_options(track, table, columns=header)
    first = pd.read_csv(path, nrows=DTYPE_ROWS, low_memory=False, **options)
    return {str(c): str(t) for c, t in first.dtypes.items()}


# ---- helpers: the environment ----------------------------------------------------------------

def _write_check(name, folder, check_path, write):
    """Q02's rows for one folder setting: a write and read back of fixed text, then the free space there."""
    check = f"{name} write and read back"
    try:
        check_path(_PROBE_NAME)
    except config.OutputPathError:
        inside_output = name != "OUTPUT_DIR" and folder.is_relative_to(config.output_dir())
        why = f"{name} must sit outside OUTPUT_DIR" if inside_output else f"{name} is inside the data folder"
        return [{"check": check, "path": str(folder), "result": f"refused: {why}"}]
    text = "Stage 1 write check. This file holds no data.\n"
    try:
        written = write(_PROBE_NAME, text)
        same = written.read_text(encoding="utf-8") == text
        written.unlink()
        result = "ok" if same else "read back differs"
    except OSError as exc:
        result = f"failed: {type(exc).__name__}"
    rows = [{"check": check, "path": str(folder), "result": result}]
    if folder.is_dir():
        rows.append({"check": f"free space at {name}", "path": str(folder),
                     "result": f"{shutil.disk_usage(folder).free / 1e9:.1f} GB"})
    return rows


def _first_line(path):
    try:
        return Path(path).read_text(encoding="utf-8").split("\n", 1)[0].strip()
    except OSError:
        return ""


def _cpu_quota():
    try:
        line = _first_line("/sys/fs/cgroup/cpu.max")
        if line:
            quota, _, period = line.partition(" ")
            return "no limit" if quota == "max" else f"{int(quota) / int(period):.2f} CPUs"
        quota = _first_line("/sys/fs/cgroup/cpu/cpu.cfs_quota_us")
        period = _first_line("/sys/fs/cgroup/cpu/cpu.cfs_period_us")
        if quota and period:
            return "no limit" if int(quota) < 0 else f"{int(quota) / int(period):.2f} CPUs"
    except (ValueError, ZeroDivisionError):
        pass
    return "unknown"


def _memory(field):
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith(field + ":"):
                return f"{int(line.split()[1]) / 1024 ** 2:.1f} GB"
    except (OSError, ValueError, IndexError):
        pass
    if field == "MemTotal":
        try:
            return f"{os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 1024 ** 3:.1f} GB"
        except (ValueError, OSError, AttributeError):
            pass
    return "unknown"


def _memory_limit():
    for path in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        line = _first_line(path)
        if line:
            if line == "max" or (line.isdigit() and int(line) >= 2 ** 60):
                return "no limit"
            if line.isdigit():
                return f"{int(line) / 1024 ** 3:.1f} GB"
    return "unknown"
