"""Tests for explore.py and hdn_questions.md, on fake data only.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. These tests check that every HDN data question
has a check, that each check reports what the fake data holds, and that no planted
value, ID, or note text reaches any output, error, or saved file.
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
import io
import json
import re
import tempfile
import tokenize
import unittest
import warnings
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

import stage1
from stage1 import config, explore, fake_data as fd, safe_output as so

K = 10   # a made-up minimum cell size for tests, not a recommendation
P = config.PARTITION_COLUMN
SIZES = {"train": 900, "validation": 300, "test": 300}
HEART_PATTERN, HEART_TOKENS = "{partition}/{table}.csv", {"train": "train", "validation": "validation", "test": "test"}
DIABETES_PATTERN, DIABETES_TOKENS = "{partition}_{table}.csv", {"train": "train", "validation": "valid", "test": "test"}
SENTINELS = {
    "id": "SENTINEL_ID_4821", "lab_id": "SENTINEL_LABID_3305", "patient": "SENTINEL_PID_6172",
    "note": "SENTINEL_NOTE_7310", "repeated_note": "SENTINEL_NOTE_REPEAT_5150", "rare": "SENTINEL_RARE_2290",
    "test": "SENTINEL_TEST_5517", "unit": "SENTINEL_UNIT_9034", "time": "SENTINEL_TIME_6020",
    "label": "SENTINEL_LABEL_4477", "value": "987654.321", "header": "SENTINEL_HEADER_8840",
}
STYLE_BREAKERS = ("—", "–", ";")   # em dash, en dash, semicolon
MD_PATH = Path(explore.__file__).parent / "hdn_questions.md"
# The framing lint. The product, the model family, and the units policy are open in
# DECISIONS.md, so text that names Stage 2, a model family, or SI units needs a hedge word.
# It's narrow on purpose: other wording, and conditional text, pass.
FRAMING_TERMS = re.compile(r"Stage 2|gradient-boosted|\btrees?\b|logistic|linear probability|\bSI\b", re.I)
HEDGES = re.compile(r"\b(if|whether|might|could|for example|such as|otherwise)\b", re.I)


# ---- helpers ------------------------------------------------------------------------------

def capture(function, *args, **kwargs):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        result = function(*args, **kwargs)
    return result, out.getvalue() + err.getvalue()


def cell(table, where, column):
    """The value in column for the one row whose where-columns match, compared as text."""
    mask = np.ones(len(table), dtype=bool)
    for name, value in where.items():
        mask &= (table[name].astype(str) == str(value)).to_numpy()
    if mask.sum() != 1:
        raise AssertionError(f"{mask.sum()} rows match {where}")
    return table[mask].iloc[0][column]


def visible(table, label, value="n"):
    """{group label: value} for groups shown, leaving out merged suppressed rows and the total."""
    labels = table[label].astype(str)
    keep = ~(labels.str.contains(r"groups? suppressed") | labels.eq("Total"))
    return dict(zip(table.loc[keep, label], table.loc[keep, value]))


def shown_pairs(table, first, second):
    """(first, second) labels of the groups a two-label table shows, leaving out merged suppressed rows and the total."""
    labels = table[first].astype(str)
    keep = ~(labels.str.contains(r"groups? suppressed") | labels.eq("Total"))
    return set(zip(table.loc[keep, first], table.loc[keep, second]))


def shown(count):
    return count if count == 0 or count >= K else so.SUPPRESSED


def unhedged(text):
    """Sentences, or their since or because clauses, that name a FRAMING_TERMS word with no hedge."""
    found = []
    for sentence in re.split(r"(?<=[.?!])\s+", " ".join(text.split())):
        for clause in re.split(r",\s+(?:since|because)\s+", sentence):
            if FRAMING_TERMS.search(clause) and not HEDGES.search(clause):
                found.append(clause)
    return found


def files_from_tables(tables):
    """CSV text per (partition, table), the way the files would hold the loaded tables."""
    out = {}
    for table, frame in tables.items():
        for partition in config.PARTITIONS:
            part = frame[frame[P] == partition].drop(columns=P)
            if len(part):
                out[(partition, table)] = part.to_csv(index=False)
    return out


def write_files(files, root, pattern, tokens):
    for (partition, table), text in files.items():
        path = Path(root) / pattern.format(partition=tokens[partition], table=table)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def partition_sets(frame, column):
    """Each ID's partitions joined with +, computed independently of explore."""
    pairs = frame[[P, column]].dropna().drop_duplicates()
    return pairs.groupby(column)[P].agg(lambda s: "+".join(p for p in config.PARTITIONS if p in set(s)))


def pinned_cells(cells, known_sums):
    """The cells whose count follows from known sums alone, by linear algebra.

    known_sums: sets of cells whose total a reader knows from some printed table, with
    the cells shown elsewhere already subtracted. A cell is pinned when its own count is
    a combination of those totals.
    """
    cells = list(cells)
    rows = [[1.0 if c in group else 0.0 for c in cells] for group in known_sums if set(group) & set(cells)]
    if not cells or not rows:
        return []
    matrix = np.array(rows)
    rank = np.linalg.matrix_rank(matrix)
    return [c for j, c in enumerate(cells) if np.linalg.matrix_rank(np.vstack([matrix, np.eye(len(cells))[j]])) == rank]


def coverage_cells(tables):
    """Encounters per partition by (ECG rows, note), computed apart from explore."""
    key = [P, "encounter_num"]
    enc = tables["encounters"][key].drop_duplicates()
    ecg = tables["ecg"].groupby(key).size().rename("ecg").reset_index()
    notes = tables["presenting_complaint"]
    filled = notes["complaint_text"].notna() & notes["complaint_text"].astype(str).str.strip().ne("")
    text = notes.assign(text=filled.to_numpy()).groupby(key)["text"].any().reset_index()
    frame = enc.merge(ecg, on=key, how="left").merge(text, on=key, how="left")
    frame["ecg_label"] = np.select([frame["ecg"].isna(), frame["ecg"].eq(1)], ["none", "one"], default="two or more")
    frame["note_label"] = np.select([frame["text"].isna(), frame["text"].eq(True)], ["none", "has text"], default="empty")
    out = {}
    for (partition, ecg_label, note_label), n in frame.groupby([P, "ecg_label", "note_label"]).size().items():
        out.setdefault(partition, {})[(ecg_label, note_label)] = int(n)
    return out


def sign_parts(series):
    """A time column's cells as negative or zero-or-positive numbers, missing, or other text, apart from explore."""
    numbers = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float)
    finite, missing = np.isfinite(numbers), series.isna().to_numpy()
    with np.errstate(invalid="ignore"):
        return {"negative": int((finite & (numbers < 0)).sum()), "zero or positive": int((finite & (numbers >= 0)).sum()),
                "missing": int(missing.sum()), "text": int((~finite & ~missing).sum())}


def order_cells(orders):
    """clinical_orders split by which times hold a number, and by order when both do, apart from explore.

    "no start_time" and "no end_time" count orders missing that time only, and "no time"
    orders missing both.
    """
    start = pd.to_numeric(orders["start_time"], errors="coerce").to_numpy(dtype=float)
    end = pd.to_numeric(orders["end_time"], errors="coerce").to_numpy(dtype=float)
    s, e = np.isfinite(start), np.isfinite(end)
    with np.errstate(invalid="ignore"):
        return {"end after or at start": int((s & e & (end >= start)).sum()),
                "end before start": int((s & e & (end < start)).sum()),
                "no start_time": int((~s & e).sum()), "no end_time": int((s & ~e).sum()), "no time": int((~s & ~e).sum())}


def window_status(times, index_times, hours=6.0):
    """An independent window classifier for tests, with the start included."""
    rel = (times - index_times).dt.total_seconds() / 3600
    return np.select([times.isna().to_numpy(), (rel < 0).to_numpy(), (rel < hours).to_numpy(),
                      (rel == hours).to_numpy()], ["unknown", "before", "inside", "end"], default="after")


def fake_demographics(encounters):
    """An invented demographics table, coded the way the public GIM docs name the columns."""
    rng = config.rng("test_explore_demographics")
    n = len(encounters)
    return pd.DataFrame({
        P: encounters[P].to_numpy(), "ENCOUNTER_NUM": encounters["ENCOUNTER_NUM"].to_numpy(),
        "marital": rng.choice(["status_a", "status_b", "status_c"], size=n),
        "province": rng.choice(["region_a", "region_b"], size=n),
        "language": rng.choice(["lang_a", "lang_b", "lang_c"], size=n),
        "religion": rng.choice(["r01", "r02", "r03"], size=n),
        "no_housing": rng.integers(0, 2, size=n),
        "age": encounters["age"].to_numpy(),
        "sex": np.where(encounters["gender"].to_numpy() == 1, "F", "M"),
    })


def heart_with_sentinels():
    ds = fd.make_heart(seed=41, sizes=SIZES, leaks=fd.HEART_LEAKS, unparseable_times=12)
    tables = {name: frame.copy() for name, frame in ds.tables.items()}
    enc = tables["encounters"]
    first = enc.iloc[0]
    for frame in tables.values():   # one encounter's number becomes a sentinel in every table
        same = (frame[P] == first[P]) & (frame["encounter_num"] == first["encounter_num"])
        frame.loc[same, "encounter_num"] = SENTINELS["id"]
    labs = tables["labs"]
    labs.loc[labs.index[:3], ["test_name", "unit"]] = [SENTINELS["test"], SENTINELS["unit"]]
    labs.loc[labs.index[3], "value"] = float(SENTINELS["value"])
    labs.loc[labs.index[4], "lab_id"] = SENTINELS["lab_id"]
    labs.loc[labs.index[5], "result_available_time"] = SENTINELS["time"]
    enc.loc[enc.index[1], "presentation_time"] = SENTINELS["time"]
    enc["patient_id"] = [f"{SENTINELS['patient']}_{i % 700}" for i in range(len(enc))]
    notes = tables["presenting_complaint"]
    notes.loc[notes.index[0], "complaint_text"] = f"{SENTINELS['note']} History of MI."
    notes.loc[notes.index[1:13], "complaint_text"] = f"{SENTINELS['repeated_note']} denies chest pain."
    reasons = tables["admission_reasons"]
    reasons.loc[reasons.index[:2], "admission_reason"] = SENTINELS["rare"]
    labels = tables["labels"]
    labels["label"] = labels["label"].astype(object)
    labels.loc[labels.index[0], "label"] = SENTINELS["label"]
    return tables


def diabetes_with_sentinels():
    ds = fd.make_diabetes(seed=42, sizes=SIZES, leaks=fd.DIABETES_LEAKS)
    tables = {name: frame.copy() for name, frame in ds.tables.items()}
    enc = tables["encounters"]
    first = enc.iloc[0]
    for frame in tables.values():
        same = (frame[P] == first[P]) & (frame["ENCOUNTER_NUM"] == first["ENCOUNTER_NUM"])
        frame.loc[same, "ENCOUNTER_NUM"] = SENTINELS["id"]
    patient = enc.loc[enc.index[2], "PATIENT_DK"]
    enc.loc[enc["PATIENT_DK"] == patient, "PATIENT_DK"] = SENTINELS["patient"]
    enc.loc[enc.index[:2], "FROM_SERVICE"] = SENTINELS["rare"]
    enc["discharge_summary"] = [f"{SENTINELS['repeated_note']} with several invented words in one sentence"
                                if i % 3 == 0 else None for i in range(len(enc))]
    numeric = tables["numeric_variables"]
    numeric.loc[numeric.index[:3], "variable"] = SENTINELS["test"]
    numeric.loc[numeric.index[3], "numeric_value"] = float(SENTINELS["value"])
    demographics = fake_demographics(enc)
    demographics.loc[demographics.index[:2], "religion"] = SENTINELS["rare"]
    tables["demographics"] = demographics
    return tables


def headerless_file(path):
    """A CSV with no header row, so its first data row lands where the names belong.

    Every cell looks like a plain name, so only the shape check can catch it.
    """
    rows = [f"{SENTINELS['header']},code_{i:03d},x{i}" for i in range(30)]
    Path(path).write_text("\n".join(rows) + "\n", encoding="utf-8")


# ---- the question list ---------------------------------------------------------------------

class RegistryTests(unittest.TestCase):
    def test_35_questions_in_the_review_order_with_who_answers(self):
        self.assertEqual(list(explore.QUESTIONS), [f"Q{i:02d}" for i in range(1, 36)])
        counts = {who: sum(q.answered_by == who for q in explore.QUESTIONS.values()) for who in explore.ANSWERED_BY}
        self.assertEqual(counts, {"hdn_data": 26, "kickoff_docs": 5, "organizers": 4})
        self.assertEqual(explore.QUESTIONS["Q13"].function, "q13_heart_categories")   # the NA-literal question

    def test_every_data_question_has_a_check_that_names_it(self):
        for question in explore.QUESTIONS.values():
            if question.answered_by != "hdn_data":
                self.assertIsNone(question.function, question.qid)
                continue
            function = getattr(explore, question.function)
            doc = function.__doc__ or ""
            self.assertTrue(doc.startswith(f"{question.qid}: "), question.qid)
            self.assertIn("Reading the output:", doc, question.qid)
            self.assertIn("show", function.__code__.co_varnames, question.qid)

    def test_question_ids_are_forgiving_but_checked(self):
        for value in ("Q7", "q07", "7", 7, " Q007 "):
            self.assertEqual(explore._normalize_id(value), "Q07")
        for bad in ("Q36", "Q0", "seven", "Q7a"):
            with self.assertRaises(explore.ExploreError):
                explore._normalize_id(bad)
        ids = explore._question_ids("all", "diabetes")
        self.assertIn("Q21", ids)
        self.assertNotIn("Q04", ids)
        self.assertNotIn("Q20", ids)   # kickoff questions have no check

    def test_list_questions_filters(self):
        table = explore.list_questions(answered_by="hdn_data", show=False)
        self.assertEqual(len(table), 26)
        heart = explore.list_questions(track="heart", show=False)
        self.assertNotIn("diabetes", set(heart["track"]))
        self.assertTrue(so.is_aggregate(table))

    def test_reading_notes_hedge_open_choices(self):
        for question in explore.QUESTIONS.values():
            if question.function:
                with self.subTest(question.qid):
                    self.assertEqual(unhedged(getattr(explore, question.function).__doc__ or ""), [])


class QuestionsDocTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = MD_PATH.read_text(encoding="utf-8")
        cls.rows, section = {}, None
        for line in cls.text.splitlines():
            if line.startswith("## "):
                section = line
            elif line.startswith("| ["):
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                cls.rows[cells[1]] = (section, cells)

    def test_every_question_once_in_its_section_with_a_checkbox(self):
        headings = {"hdn_data": "## Answered from the HDN data (26)", "kickoff_docs": "## Answered by the kickoff documents (5)",
                    "organizers": "## Answered by the organizers (4)"}
        self.assertEqual(set(self.rows), set(explore.QUESTIONS))
        for qid, question in explore.QUESTIONS.items():
            section, cells = self.rows[qid]
            self.assertEqual(section, headings[question.answered_by], qid)
            self.assertEqual(cells[0], "[ ]", qid)
            self.assertEqual(cells[2], question.text, qid)
            self.assertTrue(cells[3] and cells[4], qid)   # why it matters, and what uses it
            if question.answered_by == "hdn_data":
                self.assertEqual(cells[5], f"`{question.function}`", qid)
            self.assertEqual(self.text.count(f"| {qid} |"), 1, qid)

    def test_named_settings_exist(self):
        names = set(re.findall(r"`([A-Z][A-Z0-9_]{2,})`", self.text))
        self.assertTrue(names)
        unknown = names - set(config.setting_names()) - set(config.CONSTANTS)
        self.assertEqual(unknown, set())

    def test_no_dashes_or_semicolons(self):
        for breaker in STYLE_BREAKERS:
            self.assertNotIn(breaker, self.text)

    def test_why_it_matters_hedges_open_choices(self):
        for qid, (_, cells) in self.rows.items():
            with self.subTest(qid):
                self.assertEqual(unhedged(cells[3]), [])

    def test_the_suppression_note_and_q33_state_the_per_table_limit(self):
        note = next(part for part in self.text.split("\n\n") if part.startswith("What the checks never show"))
        self.assertIn("each table on its own", note)
        _, cells = self.rows["Q33"]
        self.assertIn("combining tables", cells[3])
        self.assertIn("`EXPORT_DOMINANCE`", cells[3] + cells[4])


# ---- heart checks --------------------------------------------------------------------------

class HeartChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.data_dir, cls.out_dir = root / "data", root / "out"
        cls.ds = fd.make_heart(seed=31, sizes=SIZES, leaks=fd.HEART_LEAKS, unparseable_times=12)
        write_files(cls.ds.files, cls.data_dir, HEART_PATTERN, HEART_TOKENS)
        cls.settings = dict(fd.fake_settings("heart"), MIN_CELL=K, TRACK="heart", DATA_DIR=str(cls.data_dir),
                            OUTPUT_DIR=str(cls.out_dir))
        cls.labs = cls.ds.tables["labs"]
        cls.enc = cls.ds.tables["encounters"]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def check(self, function, tables=None, settings=None, **kwargs):
        with config.temporary(**(settings or self.settings)):
            return function(self.ds.tables if tables is None else tables, show=False, **kwargs)

    def test_q04_rows_columns_and_keys(self):
        report = self.check(explore.q04_heart_tables)
        rows = report.tables["Rows per table and partition"]
        for table, frame in self.ds.tables.items():
            for partition in config.PARTITIONS:
                self.assertEqual(cell(rows, {"table": table, "partition": partition}, "rows"),
                                 shown(int((frame[P] == partition).sum())), (table, partition))
        self.assertEqual(cell(rows, {"table": "labels", "partition": "test"}, "rows"), 0)
        compare = report.tables["Columns compared with HEART_SCHEMA"]
        self.assertEqual(cell(compare, {"table": "encounters"}, "status"), "differs")
        self.assertEqual(cell(compare, {"table": "encounters"}, "extra columns"), "label")   # the planted outcome column
        self.assertEqual(cell(compare, {"table": "labs"}, "status"), "matches")
        overview = report.tables["Column dtypes and missing cells"]
        self.assertIn(cell(overview, {"table": "labs", "column": "lab_id"}, "dtype"), ("object", "str"))   # text
        self.assertEqual(cell(overview, {"table": "labs", "column": "result_available_time"}, "missing"),
                         int(self.labs["result_available_time"].isna().sum()))
        keys = report.tables["Rows sharing a key within a partition"]
        self.assertTrue((keys["rows sharing a key"] == 0).all())

    def test_q04_hides_a_header_that_holds_data(self):
        tables = dict(self.ds.tables)
        frame = tables["comorbidities"]
        renamed = frame.rename(columns={"encounter_num": SENTINELS["id"], "comorbidity": SENTINELS["rare"]})
        tables["comorbidities"] = renamed
        report, printed = capture(self.check, explore.q04_heart_tables, tables=tables)
        compare = report.tables["Columns compared with HEART_SCHEMA"]
        self.assertEqual(cell(compare, {"table": "comorbidities"}, "status"), "header not recognized")
        self.assertNotIn(SENTINELS["id"], report.as_text())
        self.assertNotIn(SENTINELS["rare"], report.as_text())

    def test_q04_hides_one_name_that_isnt_a_plain_name(self):
        enc = self.enc.copy()
        enc[f"{SENTINELS['id']} 2031-01-01"] = 1
        report = self.check(explore.q04_heart_tables, tables=dict(self.ds.tables, encounters=enc))
        compare = report.tables["Columns compared with HEART_SCHEMA"]
        self.assertEqual(cell(compare, {"table": "encounters"}, "extra columns"), "label, (hidden name 8)")
        self.assertNotIn(SENTINELS["id"], report.as_text())

    def test_q05_counts_numbers_found_in_several_partitions(self):
        report = self.check(explore.q05_heart_encounter_ids)
        sets = report.tables["Encounter numbers by the partitions they appear in"]
        expected = partition_sets(self.enc, "encounter_num").value_counts()
        shown_sets = visible(sets, "partitions")
        self.assertTrue(any("+" in label for label in shown_sets))   # fake numbers repeat across partitions
        for label, n in shown_sets.items():
            self.assertEqual(n, expected[label], label)
        self.assertEqual(cell(sets, {"partitions": "Total"}, "n"), self.enc["encounter_num"].nunique())
        joins = report.tables["Rows whose encounter_num finds an encounter"]
        self.assertTrue((joins["only another partition"] == 0).all())
        self.assertTrue((joins["same partition"] == joins["total"]).all())
        coverage = report.tables["Encounters with a label row"]
        self.assertEqual(cell(coverage, {"partition": "train"}, "no label row"), 0)

    def test_q05_sees_rows_that_match_only_in_another_partition(self):
        tables = dict(self.ds.tables)
        labs = self.labs.copy()
        moved = labs.index[(labs[P] == "train").to_numpy()][:15]
        labs.loc[moved, P] = "test"   # same numbers, wrong partition
        tables["labs"] = labs
        expected = int((~labs[[P, "encounter_num"]].apply(tuple, axis=1).isin(
            set(self.enc[[P, "encounter_num"]].apply(tuple, axis=1))) & labs["encounter_num"].isin(
            self.enc["encounter_num"])).sum())
        report = self.check(explore.q05_heart_encounter_ids, tables=tables)
        joins = report.tables["Rows whose encounter_num finds an encounter"]
        self.assertEqual(cell(joins, {"table": "labs"}, "only another partition"), shown(expected))

    def test_q06_finds_no_patient_id_then_a_planted_one(self):
        report = self.check(explore.q06_heart_patient_id)
        self.assertEqual(report.tables, {})
        self.assertTrue(any("No column name suggests" in note for note in report.notes))
        tables = dict(self.ds.tables)
        enc = self.enc.copy()
        enc["patient_id"] = [f"p{i % 500:04d}" for i in range(len(enc))]   # each spans partitions
        tables["encounters"] = enc
        report = self.check(explore.q06_heart_patient_id, tables=tables)
        found = next(iter(report.tables.values()))
        self.assertEqual(cell(found, {"column": "encounters.patient_id"}, "several partitions"), 500)
        self.assertEqual(cell(found, {"column": "encounters.patient_id"}, "one encounter"), 0)

    def test_q07_parse_rates_and_shapes(self):
        report = self.check(explore.q07_heart_time_formats)
        table = report.tables["Cells parsed as UTC times, by method"]
        self.assertEqual(cell(table, {"column": "labs.collection_time", "method": "ISO8601"}, "not parsed"), 12)
        self.assertEqual(cell(table, {"column": "labs.result_available_time", "method": "ISO8601"}, "missing"),
                         int(self.labs["result_available_time"].isna().sum()))
        self.assertEqual(cell(table, {"column": "vitals.measurement_time", "method": "pandas inference"},
                              "pct parsed of non-missing"), 100.0)
        shapes = set(report.tables["Cell shapes (digits as 9, letters as a, T and Z kept)"]["shape"])
        self.assertIn("9999-99-99T99:99:99Z", shapes)
        self.assertIn("99/99/9999 99:99", shapes)   # fake_data.BAD_TIME's layout

    def test_q07_shapes_never_show_the_text_itself(self):
        enc = self.enc.copy()
        enc.loc[enc.index[:12], "presentation_time"] = SENTINELS["time"]
        report = self.check(explore.q07_heart_time_formats, tables={"encounters": enc})
        shapes = report.tables["Cell shapes (digits as 9, letters as a, T and Z kept)"]
        self.assertEqual(cell(shapes, {"shape": "aaaTaaaa_Taaa_9999"}, "n"), 12)
        self.assertNotIn(SENTINELS["time"], report.as_text())

    def test_q07_shows_inference_failing_on_mixed_layouts(self):
        enc = self.enc.copy()
        times = pd.to_datetime(enc["presentation_time"], format="ISO8601", utc=True)
        half = len(enc) // 2
        enc.loc[enc.index[half:], "presentation_time"] = times[half:].dt.strftime("%Y-%m-%d %H:%M:%S+00:00").to_numpy()
        report = self.check(explore.q07_heart_time_formats, tables={"encounters": enc})
        table = report.tables["Cells parsed as UTC times, by method"]
        where = {"column": "encounters.presentation_time"}
        self.assertEqual(cell(table, {**where, "method": "ISO8601"}, "parsed"), len(enc))
        self.assertEqual(cell(table, {**where, "method": "pandas inference"}, "parsed"), half)

    def test_q08_lab_times_and_window_changes(self):
        report = self.check(explore.q08_lab_result_times)
        labs = self.labs
        collected = pd.to_datetime(labs["collection_time"], format="ISO8601", utc=True, errors="coerce")
        result = pd.to_datetime(labs["result_available_time"], format="ISO8601", utc=True, errors="coerce")
        missing = labs["result_available_time"].isna()
        expected = {"result time missing": int(missing.sum()),
                    "collection time missing or unparsed": int((~missing & collected.isna()).sum()),
                    "result after collection": int(((result - collected).dt.total_seconds() > 0).sum())}
        for label, n in visible(report.tables["Result time against collection time"], "relation").items():
            self.assertEqual(n, expected[label], label)
        lag = report.tables["Lag from collection to result, minutes"]
        self.assertTrue(15 <= cell(lag, {"group": "all rows"}, "p50") <= 120)   # fake lags run 15 to 120 minutes
        # The 12 unparseable collection times hide in the cross-count, so its regrouping stays out.
        self.assertNotIn("Rows whose window status depends on the time column", report.tables)
        ds = fd.make_heart(seed=31, sizes=SIZES, leaks=fd.HEART_LEAKS)   # the same fake data without them
        report = self.check(explore.q08_lab_result_times, tables=ds.tables)
        labs = ds.tables["labs"]
        collected = pd.to_datetime(labs["collection_time"], format="ISO8601", utc=True, errors="coerce")
        result = pd.to_datetime(labs["result_available_time"], format="ISO8601", utc=True, errors="coerce")
        index = ds.tables["encounters"].set_index([P, "encounter_num"])["presentation_time"]
        start = pd.to_datetime(pd.Series(index.reindex(pd.MultiIndex.from_frame(labs[[P, "encounter_num"]])).to_numpy()),
                               format="ISO8601", utc=True)
        by_collection = window_status(collected.reset_index(drop=True), start)
        by_result = window_status(result.reset_index(drop=True), start)
        usable = (by_collection != "unknown") & (by_result != "unknown")
        changes = report.tables["Rows whose window status depends on the time column"]
        self.assertEqual(cell(changes, {"lab rows": "status differs, both times usable"}, "n"),
                         shown(int((usable & (by_collection != by_result)).sum())))

    def test_q08_regrouping_never_rebuilds_a_hidden_status_pair(self):
        ds = fd.make_heart()   # the default fake data, with no planted leak
        tables = {name: frame.copy() for name, frame in ds.tables.items()}
        labs, enc = tables["labs"], tables["encounters"]
        start = pd.to_datetime(enc.set_index([P, "encounter_num"])["presentation_time"], utc=True)
        both = np.flatnonzero((labs["result_available_time"].notna() & labs["collection_time"].notna()).to_numpy())
        for i in labs.index[both[:5]]:   # five invented rows, collected 7 hours and resulted 8 hours after presentation
            t0 = start[(labs.at[i, P], labs.at[i, "encounter_num"])]
            labs.at[i, "collection_time"] = (t0 + pd.Timedelta(hours=7)).strftime(fd.TIME_FORMAT)
            labs.at[i, "result_available_time"] = (t0 + pd.Timedelta(hours=8)).strftime(fd.TIME_FORMAT)
        report = self.check(explore.q08_lab_result_times, tables=tables)
        cross = report.tables["Window status by each time"]
        self.assertTrue(cross["by collection_time"].astype(str).str.contains("suppressed").any())   # the 5 hide
        regrouped = report.tables.get("Rows whose window status depends on the time column")
        if regrouped is None:
            self.assertTrue(any("isn't shown" in note for note in report.notes))
            return
        unusable = {"time missing", "time unparsed"}
        diagonal = sum(int(row["n"]) for _, row in cross.iterrows()
                       if row["by collection_time"] == row["by result_available_time"] and row["by collection_time"]
                       not in unusable)
        rest = int(cell(regrouped, {"lab rows": "same status"}, "n")) - diagonal
        self.assertTrue(rest == 0 or rest >= K, "same status minus the shown diagonal rebuilds a hidden pair")

    def test_q09_counts_planted_rows_outside_the_window(self):
        ds = fd.make_heart(seed=32, sizes=SIZES, leaks=("outside_window",))
        report = self.check(explore.q09_heart_window_counts, tables=ds.tables)
        table = report.tables["Rows by window status"]
        planted = ds.planted["outside_window"]
        labs = {"table and time": "labs by collection_time"}
        self.assertEqual(cell(table, {**labs, "status": "after the end"}, "n"), planted["labs_after"])
        self.assertEqual(cell(table, {**labs, "status": "before the window"}, "n"), planted["labs_before"])
        self.assertEqual(cell(table, {**labs, "status": "inside"}, "n"),
                         len(ds.tables["labs"]) - planted["labs_after"] - planted["labs_before"])
        vitals = {"table and time": "vitals by measurement_time"}
        self.assertEqual(cell(table, {**vitals, "status": "before the window"}, "n"), planted["vitals_before"])

    def test_window_edges_lookback_and_partition_scoped_joins(self):
        enc = pd.DataFrame({P: ["train", "train"], "encounter_num": ["000001", "000002"],
                            "presentation_time": ["2031-01-01T00:00:00Z", "not a time"]})
        hours = (-3, -1, 0, 3, 6, 7)
        labs = pd.DataFrame({
            P: ["train"] * 9 + ["validation"],
            "encounter_num": ["000001"] * 8 + ["000002", "000001"],
            "collection_time": [f"2031-01-01T{h:02d}:00:00Z" if h >= 0 else f"2030-12-31T{24 + h:02d}:00:00Z"
                                for h in hours] + [None, "garbage", "2031-01-01T01:00:00Z", "2031-01-01T01:00:00Z"]})
        tables = {"encounters": enc, "labs": labs}
        expected = ["before the window", "before the window", "inside", "inside", "at the end", "after the end",
                    "time missing", "time unparsed", "index time missing or unparsed", "no matching encounter"]
        with config.temporary(HEART_TIMESTAMP_FORMAT="ISO8601"):
            status = explore._window_status(labs, "collection_time", explore._index_frame(tables))
            self.assertEqual(status.tolist(), expected)
            with config.temporary(HEART_WINDOW_LOOKBACK_HOURS=2.0):
                status = explore._window_status(labs, "collection_time", explore._index_frame(tables))
            self.assertEqual(status.tolist()[:2], ["before the window", "in the lookback"])

    def test_window_status_places_edge_rows_as_the_window_filter_does(self):
        from stage1 import windows
        enc = pd.DataFrame({P: ["train"], "encounter_num": ["000001"], "presentation_time": ["2031-01-01T00:00:00Z"]})
        # exactly 65 minutes before presentation, and exactly 2.01 hours (2 h 0 min 36 s) after it
        vitals = pd.DataFrame({P: ["train"] * 2, "encounter_num": ["000001"] * 2,
                               "measurement_time": ["2030-12-31T22:55:00Z", "2031-01-01T02:00:36Z"]})
        tables = {"encounters": enc, "vitals": vitals}
        made_up = dict(HEART_TIMESTAMP_FORMAT="ISO8601", HEART_WINDOW_LOOKBACK_HOURS=65 / 60, HEART_WINDOW_HOURS=2.01,
                       WINDOW_END_INCLUSIVE=True, HEART_INCLUDE_TABLES={
                           t: t in ("encounters", "vitals") for t in config.info("HEART_INCLUDE_TABLES").default})
        with config.temporary(**made_up):
            index = explore._index_frame(tables)
            status = explore._window_status(vitals, "measurement_time", index)
            inside = explore._in_window(vitals, "measurement_time", index)
            kept = windows.window_tables(tables, track="heart").tables["vitals"]
        self.assertEqual(status.tolist(), ["in the lookback", "at the end"])
        self.assertEqual(inside.tolist(), [True, True])
        self.assertEqual(len(kept), 2)   # the window filter keeps both rows too

    def test_q11_units_quantiles_and_conversions(self):
        settings = dict(self.settings, TARGET_UNITS={"creatinine": "umol/L", "glucose": "mmol/L", "temperature": "C"})
        report = self.check(explore.q11_heart_units, settings=settings)
        multi = report.tables["Variables shown with more than one unit"]
        self.assertEqual(set(zip(multi["table"], multi["variable"])),
                         {("labs", "creatinine"), ("labs", "glucose"), ("vitals", "temperature")})
        quantiles = report.tables["labs: rows and value quantiles per (test_name, unit)"]
        self.assertFalse({"min", "max", "p0", "p100"} & set(quantiles.columns))
        rows = int(((self.labs["test_name"] == "creatinine") & (self.labs["unit"] == "mg/dL")).sum())
        self.assertEqual(cell(quantiles, {"test_name": "creatinine", "unit": "mg/dL"}, "rows"), rows)
        conversions = report.tables["Conversions available for shown pairs"]
        self.assertEqual(cell(conversions, {"variable": "creatinine", "unit": "mg/dL"}, "conversion"),
                         "UNIT_MAP converts it")
        self.assertEqual(cell(conversions, {"variable": "creatinine", "unit": "umol/L"}, "conversion"),
                         "already the target unit")
        self.assertEqual(cell(conversions, {"variable": "hemoglobin", "unit": "g/L"}, "conversion"), "no target unit")

    def test_q11_counts_text_values_by_shape(self):
        labs = self.labs.copy()
        labs["value"] = labs["value"].astype(object)
        labs.loc[labs.index[labs["test_name"].eq("potassium").to_numpy()][:15], "value"] = "<0.5"
        report = self.check(explore.q11_heart_units, tables={"labs": labs})
        shapes = report.tables["labs: value cells holding text, by shape"]
        self.assertEqual(cell(shapes, {"shape": "<9.9"}, "n"), 15)
        self.assertTrue(any("vitals table isn't loaded" in note for note in report.notes))

    def test_q12_troponin_assay_by_hospital(self):
        report = self.check(explore.q12_troponin_by_hospital)
        table = report.tables["Troponin rows by test, unit, and hospital"]
        labels = table["test_name"].astype(str)
        rows = table[~(labels.str.contains("suppressed") | labels.eq("Total"))]
        self.assertEqual(set(rows.loc[rows["test_name"] == "troponin I hs", "hospital_num"]), {1, 2, 3})
        self.assertEqual(set(rows.loc[rows["test_name"] == "troponin T hs", "hospital_num"]), {4, 5})
        self.assertNotIn("proxy_marker", set(labels))

    def test_q13_categories_label_terms_and_na_literals(self):
        report = self.check(explore.q13_heart_categories)
        planted = self.ds.planted["label_term"]["rows"]
        named = report.tables["Rows naming a label term (HEART_LABEL_TERMS and broader terms)"]
        self.assertEqual(cell(named, {"column": "admission_reasons.admission_reason"}, "names a label term"), planted)
        self.assertEqual(cell(named, {"column": "ecg.st_segment"}, "names a label term"), 0)
        listed = report.tables["Rows by listed level (HEART_CATEGORY_LEVELS)"]
        self.assertEqual(cell(listed, {"column": "admission_reasons.admission_reason"}, "another value"), planted)
        self.assertTrue(any("label terms in at least MIN_CELL rows: NSTEMI" in note for note in report.notes))
        raw = report.tables["Raw cells equal to a missing-value word"]
        texts = [pd.read_csv(io.StringIO(self.ds.files[(p, "encounters")]), dtype=str, keep_default_na=False)
                 for p in config.PARTITIONS]
        expected_na = sum(int(t["income_quintile"].eq("NA").sum()) for t in texts)
        self.assertEqual(cell(raw, {"column": "encounters.income_quintile", "cell": "'NA'"}, "n"), expected_na)
        self.assertEqual(cell(raw, {"column": "labs.result_available_time", "cell": "(empty)"}, "n"),
                         int(self.labs["result_available_time"].isna().sum()))

    def test_q13_reads_fake_files_in_a_dry_run_without_a_data_folder(self):
        from_disk = self.check(explore.q13_heart_categories).tables["Raw cells equal to a missing-value word"]
        settings = dict(self.settings, HEART_FILE_PATTERN=None, DATA_DIR="auto")
        dry = self.check(explore.q13_heart_categories, settings=settings, files=self.ds.files)
        pd.testing.assert_frame_equal(dry.tables["Raw cells equal to a missing-value word"], from_disk)
        with self.assertRaises(config.MissingSettingError) as ctx:
            self.check(explore.q13_heart_categories, settings=settings)
        self.assertIn("HEART_FILE_PATTERN", str(ctx.exception))

    def test_na_literals_match_pandas_defaults(self):
        if not pd.__version__.startswith("2.2"):
            self.skipTest("The list follows pandas 2.2, HDN's version.")
        from pandas._libs.parsers import STR_NA_VALUES
        self.assertEqual(set(explore.NA_LIKE_LITERALS), set(STR_NA_VALUES))

    def test_q14_prevalence_reads_train_only_by_default(self):
        report = self.check(explore.q14_label_prevalence)
        labels = self.ds.tables["labels"]
        train = labels[labels[P] == "train"]
        events = report.tables["Events by partition"]
        self.assertEqual(cell(events, {P: "train"}, "n"), len(train))
        self.assertEqual(cell(events, {P: "train"}, "events"), int(train["label"].sum()))
        self.assertNotIn("validation", set(events[P].astype(str)))
        by_hospital = report.tables["Events by partition and hospital"]
        self.assertGreater(cell(by_hospital, {P: "train", "hospital_num": 1}, "event_rate"), 0.6)   # the site shortcut
        report = self.check(explore.q14_label_prevalence, partitions=("train", "validation"))
        self.assertIn("validation", set(report.tables["Events by partition"][P].astype(str)))

    def test_q14_counts_odd_label_values_but_keeps_them_out_of_rates(self):
        labels = self.ds.tables["labels"].copy()
        odd = labels.index[(labels[P] == "train").to_numpy()][:12]
        labels.loc[odd, "label"] = 2
        report = self.check(explore.q14_label_prevalence, tables=dict(self.ds.tables, labels=labels))
        self.assertEqual(cell(report.tables["Label values"], {"label value": 2}, "n"), 12)
        events = report.tables["Events by partition"]
        self.assertEqual(cell(events, {P: "train"}, "n"), int((labels[P] == "train").sum()) - 12)

    def test_q15_split_counts_and_months(self):
        report = self.check(explore.q15_heart_split)
        counts = report.tables["Encounters by hospital and partition"]
        expected = self.enc.groupby(["hospital_num", P]).size()
        labels = counts["hospital_num"].astype(str)
        for _, row in counts[~(labels.str.contains("suppressed") | labels.eq("Total"))].iterrows():
            self.assertEqual(row["n"], expected[(row["hospital_num"], row[P])])
        months = report.tables["presentation_time month by partition"]
        self.assertTrue(all(str(v).startswith("2031-") for v in months["p50"]))

    def test_q15_leaves_no_cell_that_hospital_totals_pin_down(self):
        # Q12 prints encounters per hospital, and Q04 encounters per partition.
        enc = self.enc.copy()
        moved = np.flatnonzero(((enc[P] == "validation") & (enc["hospital_num"] == 5)).to_numpy())[4:]
        enc.loc[enc.index[moved], "hospital_num"] = 4   # 4 invented validation encounters stay at hospital 5
        report = self.check(explore.q15_heart_split, tables=dict(self.ds.tables, encounters=enc))
        truth = enc.groupby(["hospital_num", P]).size()
        self.assertEqual(int(truth[(5, "validation")]), 4)
        joint = report.tables.get("Encounters by hospital and partition")
        shown_cells = set() if joint is None else shown_pairs(joint, "hospital_num", P)
        hidden = [c for c in truth.index if c not in shown_cells]
        known = [{c for c in hidden if c[0] == h} for h in sorted(set(enc["hospital_num"]))]
        known += [{c for c in hidden if c[1] == p} for p in config.PARTITIONS]
        known.append(set(hidden))
        self.assertEqual([c for c in pinned_cells(hidden, known) if 0 < truth[c] < K], [])
        if joint is None:
            self.assertEqual(cell(report.tables["Encounters by hospital"], {"hospital_num": 5}, "n"),
                             int((enc["hospital_num"] == 5).sum()))
            self.assertIn("Encounters by partition", report.tables)

    def test_q16_ecg_and_note_coverage(self):
        report = self.check(explore.q16_heart_ecg_note_coverage)
        joint = report.tables.get("Encounters by ECG rows and note, per partition")
        for partition in config.PARTITIONS:
            encounters = int((self.enc[P] == partition).sum())
            if joint is not None and partition in set(joint["partition"]):
                part = joint[joint["partition"] == partition]
                self.assertFalse(part["ECG rows"].astype(str).str.contains("suppressed").any())   # shown only whole
                self.assertEqual(cell(joint, {"partition": partition, "ECG rows": "Total"}, "n"), encounters)
                continue
            for title, label in (("Encounters by ECG rows, per partition", "ECG rows"),
                                 ("Encounters by note, per partition", "note")):
                self.assertEqual(cell(report.tables[title], {"partition": partition, label: "Total"}, "n"), encounters)
        status = report.tables["ECG rows by window status"]
        self.assertEqual(cell(status, {"status": "inside"}, "n"), len(self.ds.tables["ecg"]))
        whole = self.check(explore.q16_heart_ecg_note_coverage, settings=dict(self.settings, MIN_CELL=1))
        joint = whole.tables["Encounters by ECG rows and note, per partition"]   # nothing hides at a made-up 1
        self.assertEqual(set(joint["partition"]), set(config.PARTITIONS))
        self.assertNotIn("Encounters by ECG rows, per partition", whole.tables)

    def test_q16_leaves_no_joint_cell_that_q04_rows_pin_down(self):
        tables = self.ds.tables
        for name in ("ecg", "presenting_complaint"):   # one row per encounter at most, as the overview's keys say
            self.assertFalse(tables[name].duplicated([P, "encounter_num"]).any(), name)
        report = self.check(explore.q16_heart_ecg_note_coverage)
        joint = report.tables.get("Encounters by ECG rows and note, per partition")
        margins = [(report.tables.get(f"Encounters by {label}, per partition"), label, position)
                   for label, position in (("ECG rows", 0), ("note", 1))]
        for partition, counts in coverage_cells(tables).items():
            cells = sorted(counts)
            hidden = set(cells)
            if joint is not None and partition in set(joint["partition"]):
                hidden -= shown_pairs(joint[joint["partition"] == partition], "ECG rows", "note")
            known = [set(cells), {c for c in cells if c[0] == "one"}, {c for c in cells if c[1] != "none"}]   # Q04
            for table, label, position in margins:
                if table is not None and partition in set(table["partition"]):
                    shown_values = visible(table[table["partition"] == partition], label)
                    known += [{c for c in cells if c[position] == value} for value in shown_values]
            known = [group & hidden for group in known]
            pinned = pinned_cells(sorted(hidden), known)
            self.assertEqual([c for c in pinned if 0 < counts[c] < K], [], partition)

    def test_q17_label_terms_history_cues_and_negation(self):
        report = self.check(explore.q17_heart_note_terms)
        mentions = report.tables["Notes mentioning each label term (HEART_LABEL_TERMS and broader terms)"]
        text = self.ds.tables["presenting_complaint"]["complaint_text"].dropna()
        self.assertEqual(cell(mentions, {"term": "MI"}, "after a history cue"),
                         shown(int(text.str.contains("History of MI").sum())))
        self.assertEqual(cell(mentions, {"term": "NSTEMI"}, "other mention"),
                         shown(int(text.str.contains("Concern for NSTEMI").sum())))
        self.assertEqual(cell(mentions, {"term": "STEMI"}, "other mention"), 0)   # whole words only
        by_label = report.tables["Events among labelled encounters, by mentions of each term"]
        nstemi = by_label[by_label["term"] == "NSTEMI"]
        self.assertNotIn("yes", set(nstemi["mentions"]))   # all events, so the zero non-event rule hides it
        notes = self.ds.tables["presenting_complaint"].copy()
        notes.loc[notes.index[:12], "complaint_text"] = "Denies heart attack today."
        tables = dict(self.ds.tables, presenting_complaint=notes)
        settings = dict(self.settings, NEGATION_CUES=config.EXAMPLE_NEGATION_CUES, ALLOWED_HISTORY_TERMS=("history of MI",))
        report = self.check(explore.q17_heart_note_terms, tables=tables, settings=settings)
        mentions = report.tables["Notes mentioning each label term (HEART_LABEL_TERMS and broader terms)"]
        self.assertEqual(cell(mentions, {"term": "heart attack"}, "after a negation cue"), 12)
        self.assertIn("Notes with each ALLOWED_HISTORY_TERMS phrase", report.tables)

    def test_q17_and_q14_leave_no_small_group_without_a_note(self):
        ds = fd.make_heart()   # the default fake data, where few train encounters lack a note
        labels = ds.tables["labels"][ds.tables["labels"][P] == "train"]
        notes = ds.tables["presenting_complaint"]
        noted = notes.loc[notes["complaint_text"].notna(), [P, "encounter_num"]].drop_duplicates()
        without = labels.merge(noted, on=[P, "encounter_num"], how="left", indicator=True)["_merge"].eq("left_only")
        self.assertTrue(0 < int(labels.loc[without.to_numpy(), "label"].sum()) < K)   # a small group, by its events
        q14 = self.check(explore.q14_label_prevalence, tables=ds.tables).tables["Events by partition"]
        n_all, events_all = int(cell(q14, {P: "train"}, "n")), int(cell(q14, {P: "train"}, "events"))
        by_label = self.check(explore.q17_heart_note_terms, tables=ds.tables).tables[
            "Events among labelled encounters, by mentions of each term"]
        for term, rows in by_label.groupby("term", sort=False):
            counted = [(int(r["n"]), int(r["events"])) for _, r in rows.iterrows()
                       if r["n"] != so.SUPPRESSED and r["events"] != so.SUPPRESSED]
            n_rest = n_all - sum(n for n, _ in counted)
            events_rest = events_all - sum(e for _, e in counted)
            self.assertTrue(n_rest == 0 or min(n_rest, events_rest, n_rest - events_rest) >= K,
                            f"{term}: Q14's totals minus the rows shown leave a group under MIN_CELL")

    def test_q13_and_q17_count_broader_terms_while_that_choice_is_open(self):
        tables = {name: frame.copy() for name, frame in self.ds.tables.items()}
        reasons = tables["admission_reasons"]
        others = reasons.index[~reasons["admission_reason"].astype(str).str.contains("NSTEMI")][:12]
        reasons.loc[others, "admission_reason"] = "ACS"   # invented
        notes = tables["presenting_complaint"]
        notes.loc[notes.index[notes["complaint_text"].notna()][:12], "complaint_text"] = "Possible ACS."   # invented
        planted = self.ds.planted["label_term"]["rows"]
        for broader, extra in ((None, 12), ((), 0)):
            settings = dict(self.settings, HEART_BROADER_LABEL_TERMS=broader)
            q13 = self.check(explore.q13_heart_categories, tables=tables, settings=settings)
            named = next(table for title, table in q13.tables.items() if title.startswith("Rows naming a label term"))
            self.assertEqual(cell(named, {"column": "admission_reasons.admission_reason"}, "names a label term"),
                             planted + extra, broader)
            q17 = self.check(explore.q17_heart_note_terms, tables=tables, settings=settings)
            mentions = next(table for title, table in q17.tables.items()
                            if title.startswith("Notes mentioning each label term"))
            self.assertEqual("ACS" in set(mentions["term"]), bool(extra), broader)
            for report in (q13, q17):
                self.assertEqual(any("HEART_BROADER_LABEL_TERMS has no value yet" in note for note in report.notes),
                                 broader is None, (report.qid, broader))

    def test_q18_missingness_overall_by_hospital_and_by_label(self):
        report = self.check(explore.q18_missingness)
        overall = report.tables["Encounters missing each variable"]
        train = self.enc[self.enc[P] == "train"]
        glucose = self.labs[(self.labs[P] == "train") & (self.labs["test_name"] == "glucose")]
        expected = len(train) - glucose["encounter_num"].nunique()
        self.assertEqual(cell(overall, {"variable": "labs: glucose"}, "missing"), expected)
        self.assertEqual(cell(overall, {"variable": "encounters.age"}, "missing"), 0)
        by_hospital = report.tables["Missing by hospital_num"]
        troponin = {"variable": "labs: troponin I hs"}
        self.assertEqual(cell(by_hospital, {**troponin, "hospital_num": 4}, "missing rate"), 1.0)
        self.assertEqual(cell(by_hospital, {**troponin, "hospital_num": 1}, "missing rate"), 0.0)
        self.assertIn("Missing by label", report.tables)
        self.assertTrue(any("never or always missing" in note for note in report.notes))

    def test_q18_in_window_needs_the_end_rule(self):
        with self.assertRaises(config.MissingSettingError) as ctx:
            self.check(explore.q18_missingness, in_window=True)
        self.assertIn("WINDOW_END_INCLUSIVE", str(ctx.exception))
        report = self.check(explore.q18_missingness, settings=dict(self.settings, WINDOW_END_INCLUSIVE=False),
                            in_window=True)
        self.assertIn("Encounters missing each variable", report.tables)


# ---- diabetes checks -----------------------------------------------------------------------

class DiabetesChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.data_dir, cls.out_dir = root / "data", root / "out"
        cls.ds = fd.make_diabetes(seed=33, sizes=SIZES, leaks=fd.DIABETES_LEAKS)
        cls.tables = dict(cls.ds.tables, demographics=fake_demographics(cls.ds.tables["encounters"]))
        write_files(files_from_tables(cls.tables), cls.data_dir, DIABETES_PATTERN, DIABETES_TOKENS)
        cls.settings = dict(fd.fake_settings("diabetes"), MIN_CELL=K, TRACK="diabetes", DATA_DIR=str(cls.data_dir),
                            OUTPUT_DIR=str(cls.out_dir))
        cls.enc = cls.tables["encounters"]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def check(self, function, tables=None, settings=None, **kwargs):
        with config.temporary(**(settings or self.settings)):
            return function(self.tables if tables is None else tables, show=False, **kwargs)

    def test_q19_files_rows_and_columns(self):
        extra = self.data_dir / "train_extra_codes.csv"
        headerless_file(extra)
        try:
            with config.temporary(**self.settings):
                report = explore.q19_gim_files(show=False)
        finally:
            extra.unlink()
        files = report.tables["CSV files"]
        for (partition, table), text in files_from_tables(self.tables).items():
            name = DIABETES_PATTERN.format(partition=DIABETES_TOKENS[partition], table=table)
            rows = len(pd.read_csv(io.StringIO(text), dtype=str))
            self.assertEqual(cell(files, {"file": name}, "rows"), shown(rows), name)
            self.assertEqual(cell(files, {"file": name}, "partition"), partition)
        self.assertEqual(cell(files, {"file": "train_fake_labels.csv"}, "in schema"), "no")
        self.assertEqual(cell(files, {"file": "train_extra_codes.csv"}, "note"), "header not recognized, names hidden")
        columns = report.tables["Columns per table"]
        self.assertIn(cell(columns, {"table": "encounters", "column": "PATIENT_DK"}, "dtype"), ("object", "str"))
        self.assertEqual(cell(columns, {"table": "numeric_variables", "column": "numeric_value"}, "dtype"), "float64")
        self.assertNotIn(SENTINELS["header"], report.as_text())
        self.assertTrue(any("Schema tables with no file found" in note and "baseline" in note for note in report.notes))

    def test_q21_patients_across_partitions(self):
        report = self.check(explore.q21_gim_patient_overlap)
        sets = report.tables["Patients by the partitions they appear in"]
        expected = partition_sets(self.enc, "PATIENT_DK").value_counts()
        shown_sets = visible(sets, "partitions")
        self.assertTrue(any("+" in label for label in shown_sets))
        for label, n in shown_sets.items():
            self.assertEqual(n, expected[label], label)
        present = report.tables["Encounters with PATIENT_DK, by partition"]
        self.assertEqual(cell(present, {"partition": "train"}, "missing PATIENT_DK"), 0)
        per_patient = report.tables["Patients by encounters per patient, all partitions"]
        self.assertEqual(cell(per_patient, {"encounters per patient": "Total"}, "n"), self.enc["PATIENT_DK"].nunique())

    def test_q22_flags_time_names_and_finds_no_dates(self):
        report = self.check(explore.q22_gim_date_columns)
        flagged = report.tables["Columns whose name or dtype suggests time"]
        pairs = set(zip(flagged["table"], flagged["column"]))
        self.assertTrue({("numeric_variables", "time"), ("clinical_orders", "start_time"),
                         ("medication_admin", "admin_time")} <= pairs)
        self.assertIn("Columns with a datetime dtype: 0.", report.notes)

    def test_q23_negative_hours_and_quantiles(self):
        report = self.check(explore.q23_gim_time_ranges)
        signs = report.tables["Hours since admission by sign"]
        for table, column in (("numeric_variables", "time"), ("clinical_orders", "start_time"),
                              ("medication_admin", "admin_time")):
            negative = int((self.tables[table][column] < 0).sum())
            self.assertEqual(cell(signs, {"column": f"{table}.{column}"}, "negative"), shown(negative))
        quantiles = report.tables["Hours since admission, p1 p50 p99"]
        self.assertEqual([c for c in quantiles.columns if re.fullmatch(r"p\d+", c)], ["p1", "p50", "p99"])
        self.assertLess(cell(quantiles, {"column": "numeric_variables.time"}, "p1"), 0)

    def test_q23_sign_counts_stay_hidden_beside_the_other_tables(self):
        # The quantile table prints how many cells hold a number and how many don't, and the last table how many
        # orders miss a time. Invented text cells make a small count's complement one of those printed counts.
        orders = self.tables["clinical_orders"].copy()
        self.assertFalse(orders["start_time"].isna().any())   # so "a time missing" counts end_time cells alone
        end = orders["end_time"].astype(object)
        end.iloc[np.flatnonzero((orders["end_time"] > 0).to_numpy())[:15]] = "pending"
        parts = ("negative", "zero or positive", "missing", "text")
        for tables in (self.tables, dict(self.tables, clinical_orders=orders.assign(end_time=end))):
            truth = sign_parts(tables["clinical_orders"]["end_time"])
            self.assertTrue(0 < truth["negative"] < K)
            report = self.check(explore.q23_gim_time_ranges, tables=tables)
            signs = report.tables["Hours since admission by sign"]
            row = signs[signs["column"] == "clinical_orders.end_time"].iloc[0]
            where = {"column": "clinical_orders.end_time"}
            numbers = cell(report.tables["Hours since admission, p1 p50 p99"], where, "n")
            no_number = cell(report.tables["Hours since admission, p1 p50 p99"], where, "n_missing")
            missing_time = cell(report.tables["clinical_orders end_time against start_time"],
                                {"rows": "a time missing"}, "n")
            hidden = [p for p in parts if row[p] == so.SUPPRESSED]
            known = [set(hidden)]   # the rows in all, printed as the total
            if numbers != so.SUPPRESSED:
                known.append({"negative", "zero or positive"} & set(hidden))
            if no_number != so.SUPPRESSED or missing_time != so.SUPPRESSED:
                known.append({"missing", "text"} & set(hidden))
            self.assertEqual([p for p in pinned_cells(hidden, known) if 0 < truth[p] < K], [])

    def test_q23_order_counts_stay_hidden_beside_the_other_tables(self):
        # The quantile table prints how many start_time and end_time cells hold a number. With those and the total,
        # "a time missing" fills in the orders missing each time or both, and the two orderings add up to the total
        # minus "a time missing".
        orders = self.tables["clinical_orders"]
        start, end = (pd.to_numeric(orders[c], errors="coerce") for c in ("start_time", "end_time"))
        default = self.check(explore.q23_gim_time_ranges).tables["clinical_orders end_time against start_time"]
        self.assertEqual(cell(default, {"rows": "end before start"}, "n"), 0)   # no small part, so every part shows
        self.assertEqual(cell(default, {"rows": "a time missing"}, "n"), int(end.isna().sum()))
        timed = np.flatnonzero((start.notna() & end.notna()).to_numpy())
        no_end = np.flatnonzero(end.isna().to_numpy())
        early = orders.copy()   # three invented orders that end before they start
        early.loc[early.index[timed[:3]], "end_time"] = (start.iloc[timed[:3]] - 1.0).to_numpy()
        gaps = orders.copy()   # invented: no start_time on 3 orders without an end_time, and on 20 with one
        gaps.loc[gaps.index[np.concatenate([no_end[:3], timed[:20]])], "start_time"] = np.nan
        with_number = {"start_time": {"end after or at start", "end before start", "no end_time"},
                       "end_time": {"end after or at start", "end before start", "no start_time"}}
        for name, frame in (("end before start", early), ("no time", gaps)):
            with self.subTest(name):
                truth = order_cells(frame)
                self.assertTrue(0 < truth[name] < K)
                report = self.check(explore.q23_gim_time_ranges, tables=dict(self.tables, clinical_orders=frame))
                table = report.tables["clinical_orders end_time against start_time"]
                quantiles = report.tables["Hours since admission, p1 p50 p99"]
                hidden = {c for c in truth if c.startswith("no ")
                          or cell(table, {"rows": c}, "n") == so.SUPPRESSED}
                known = [set(truth)]   # the total
                if cell(table, {"rows": "a time missing"}, "n") != so.SUPPRESSED:
                    known.append({c for c in truth if c.startswith("no ")})
                for column, cells in with_number.items():
                    if cell(quantiles, {"column": f"clinical_orders.{column}"}, "n") != so.SUPPRESSED:
                        known += [cells, set(truth) - cells]   # n and n_missing show together
                known = [group & hidden for group in known]
                for group in list(known):   # counts are never negative, so a sum of 0 pins each of its cells
                    if sum(truth[c] for c in group) == 0:
                        known += [{c} for c in group]
                self.assertEqual([c for c in pinned_cells(sorted(hidden), known) if 0 < truth[c] < K], [])

    def test_q25_variables_without_a_unit(self):
        report = self.check(explore.q25_gim_numeric_variables, expected_ranges={"lab_glucose": (2.0, 30.0)})
        table = report.tables["numeric_value per variable"]
        numeric = self.tables["numeric_variables"]
        self.assertEqual(cell(table, {"variable": "lab_glucose"}, "rows"), int((numeric["variable"] == "lab_glucose").sum()))
        self.assertEqual(cell(table, {"variable": "lab_glucose"}, "unit (DIABETES_SOURCE_UNITS)"), "mmol/L")
        self.assertEqual(cell(table, {"variable": "lab_glucose"}, "expected range"), "p50 inside the range")
        note = next(n for n in report.notes if "no DIABETES_SOURCE_UNITS entry" in n)
        self.assertIn("lab_proxy_marker", note)
        self.assertIn("lab_late_marker", note)

    def test_q28_age_and_sex_coding(self):
        report = self.check(explore.q28_gim_age_sex)
        gender = report.tables["encounters.gender values"]
        for code, n in self.enc["gender"].value_counts().items():
            self.assertEqual(cell(gender, {"gender": code}, "n"), n)
        top = report.tables["encounters.age near the top"]
        self.assertEqual(cell(top, {"rows": "100 or more"}, "n"), 0)
        steps = report.tables["encounters.age multiples of 5"]
        self.assertEqual(cell(steps, {"rows": "not a multiple of 5"}, "n"), 0)
        cross = report.tables["encounters.gender against demographics.sex"]
        pairs = set(zip(*(cross[c].astype(str) for c in ("gender", "sex")))) - {("Total", "")}
        self.assertEqual(pairs, {("0", "M"), ("1", "F")})

    def test_q29_category_counts_and_age_bands(self):
        report = self.check(explore.q29_gim_demographics)
        values = report.tables["Rows per value"]
        for service, n in self.enc["FROM_SERVICE"].value_counts().items():
            self.assertEqual(cell(values, {"column": "encounters.FROM_SERVICE", "value": service}, "n"), n)
        self.assertTrue(any("AGE_BAND_EDGES isn't set" in note for note in report.notes))
        report = self.check(explore.q29_gim_demographics, settings=dict(self.settings, AGE_BAND_EDGES=(30, 60, 90)))
        bands = report.tables["encounters.age by AGE_BAND_EDGES"]
        self.assertEqual(cell(bands, {"age band": "Total"}, "n"), len(self.enc))
        outside = int(((self.enc["age"] < 30) | (self.enc["age"] >= 90)).sum())
        self.assertEqual(cell(bands, {"age band": "outside AGE_BAND_EDGES"}, "n"), outside)
        self.assertEqual(cell(bands, {"age band": "30 to under 60"}, "n"), int(self.enc["age"].between(30, 59).sum()))
        self.assertTrue(any("demographics columns not in DIABETES_CATEGORY_LEVELS" in note for note in report.notes))

    def test_q30_free_text(self):
        report = self.check(explore.q30_gim_free_text)
        self.assertIn("Columns that look like free text: none.", report.notes)
        enc = self.enc.copy()
        enc["discharge_summary"] = "several invented words make up this fake sentence today"
        report = self.check(explore.q30_gim_free_text, tables=dict(self.tables, encounters=enc))
        table = report.tables["Text columns"]
        self.assertEqual(cell(table, {"table": "encounters", "column": "discharge_summary"}, "looks like free text"),
                         "yes")
        self.assertEqual(cell(table, {"table": "encounters", "column": "discharge_summary"}, "name suggests text"),
                         "yes")
        self.assertNotIn("PATIENT_DK", set(table["column"]))   # IDs aren't measured

    def test_q14_and_q18_follow_the_diabetes_label_settings(self):
        with self.assertRaises(config.MissingSettingError) as ctx:
            self.check(explore.q14_label_prevalence, settings=dict(self.settings, DIABETES_LABEL_TABLE=None))
        self.assertIn("DIABETES_LABEL_TABLE", str(ctx.exception))
        report = self.check(explore.q14_label_prevalence)
        labels = self.tables["fake_labels"]
        train = labels[labels[P] == "train"]
        self.assertEqual(cell(report.tables["Events by partition"], {P: "train"}, "events"), int(train["fake_label"].sum()))
        report = self.check(explore.q18_missingness)
        overall = report.tables["Encounters missing each variable"]
        self.assertIn("numeric_variables: lab_glucose", set(overall["variable"]))
        self.assertIn("Missing by label", report.tables)
        self.assertNotIn("encounters.death", set(overall["variable"]))   # outcome columns aren't variables

    def test_q18_leaves_out_a_label_that_sits_in_encounters(self):
        labels = self.tables["fake_labels"]
        tables = {name: frame for name, frame in self.tables.items() if name != "fake_labels"}
        tables["encounters"] = self.enc.merge(labels, on=[P, "ENCOUNTER_NUM"], how="left")
        settings = dict(self.settings, DIABETES_LABEL_TABLE="encounters")
        report = self.check(explore.q18_missingness, tables=tables, settings=settings, partitions=config.PARTITIONS)
        overall = set(report.tables["Encounters missing each variable"]["variable"])
        self.assertIn("encounters.age", overall)
        self.assertNotIn("encounters.fake_label", overall)   # the label isn't a variable
        self.assertNotIn("encounters.fake_label", set(report.tables["Missing by label"]["variable"]))

    def test_labels_with_several_rows_per_encounter(self):
        labels = self.tables["fake_labels"]
        repeated = pd.concat([labels, labels.iloc[:50]], ignore_index=True)   # as if one label per prediction time
        tables = dict(self.tables, fake_labels=repeated)
        report = self.check(explore.q14_label_prevalence, tables=tables)
        per_encounter = report.tables["Label rows per encounter"]
        self.assertEqual(cell(per_encounter, {"label rows": "one of several for the encounter"}, "n"), 100)
        train = repeated[repeated[P] == "train"]
        self.assertEqual(cell(report.tables["Events by partition"], {P: "train"}, "n"), len(train))
        report = self.check(explore.q18_missingness, tables=tables)
        self.assertNotIn("Missing by label", report.tables)
        self.assertTrue(any("by-label table is skipped" in note for note in report.notes))


# ---- paths and the environment ---------------------------------------------------------------

class EnvironmentChecks(unittest.TestCase):
    def test_q01_lists_masks_and_suggests_patterns(self):
        ds = fd.make_heart(seed=34, sizes={"train": 60, "validation": 20, "test": 20})
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "heart"
            write_files(ds.files, data, HEART_PATTERN, HEART_TOKENS)
            (data / "extra").mkdir()
            (data / "extra" / "notes_000123.txt").write_text("no data", encoding="utf-8")
            (data / "many").mkdir()
            for i in range(60):
                (data / "many" / f"part_{i}.txt").write_text("x", encoding="utf-8")
            with config.temporary(DATA_DIR=str(data), TRACK="heart"):
                report = explore.q01_data_layout(show=False)
        files = report.tables["Files"]
        self.assertIn("notes_######.txt", set(files["file"]))
        self.assertIn("60 files ending .txt", set(files["file"]))
        patterns = report.tables["Candidate file patterns (heart)"]
        top = patterns.iloc[0]
        self.assertEqual((top["pattern"], top["tokens (train, validation, test)"]),
                         ("{partition}/{table}.csv", "train, validation, test"))
        self.assertEqual((top["files found"], top["files expected"]), (26, 27))   # no test labels
        self.assertEqual(set(report.tables["Data folder candidates"]["candidate"]), set(config.DATA_DIR_CANDIDATES))

    def test_q02_writes_inside_output_dir_and_refuses_the_data_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = str(Path(tmp) / "rows")
            with config.temporary(OUTPUT_DIR=str(Path(tmp) / "out"), ROW_LEVEL_DIR=rows):
                report = explore.q02_output_folder(show=False)
                checks = report.tables["Output folder checks"]
                self.assertEqual(cell(checks, {"check": "OUTPUT_DIR write and read back"}, "result"), "ok")
                self.assertEqual(list((Path(tmp) / "out").iterdir()), [])   # the probe file is removed
            with config.temporary(OUTPUT_DIR=str(Path(tmp) / "gcs" / "out"), ROW_LEVEL_DIR=rows):
                report = explore.q02_output_folder(show=False)
        checks = report.tables["Output folder checks"]
        self.assertTrue(cell(checks, {"check": "OUTPUT_DIR write and read back"}, "result").startswith("refused"))

    def test_q02_checks_row_level_dir_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cases = {root / "rows": "ok", root / "out" / "rows": "refused: ROW_LEVEL_DIR must sit outside OUTPUT_DIR",
                     root / "gcs" / "rows": "refused: ROW_LEVEL_DIR is inside the data folder"}
            for folder, expected in cases.items():
                with self.subTest(expected), config.temporary(OUTPUT_DIR=str(root / "out"), ROW_LEVEL_DIR=str(folder)):
                    checks = explore.q02_output_folder(show=False).tables["Output folder checks"]
                    self.assertEqual(cell(checks, {"check": "ROW_LEVEL_DIR write and read back"}, "result"), expected)
                    self.assertEqual(cell(checks, {"check": "OUTPUT_DIR write and read back"}, "result"), "ok")
            self.assertEqual(list((root / "rows").iterdir()), [])   # the probe file is removed

    def test_q34_versions_and_resources_without_pip(self):
        report = explore.q34_environment(show=False)
        versions = report.tables["Package versions"]
        self.assertEqual(list(versions["package"]), ["python", "numpy", "pandas", "scikit-learn", "scipy", "statsmodels"])
        self.assertEqual(cell(versions, {"package": "pandas"}, "found"), pd.__version__)
        self.assertIn("CPUs the system reports", set(report.tables["Resources"]["resource"]))
        self.assertTrue(any("pip check skipped" in note for note in report.notes))
        with self.assertRaises(explore.ExploreError):
            explore.q34_environment(pip_package="numpy; rm -rf x", show=False)

    def test_q35_fake_json_and_checksums(self):
        report = explore.q35_copy_out_check(size_kb=8, show=False)
        text = report.notes[1]
        payload = json.loads(text)
        self.assertEqual(payload["holds"], "seeded random numbers, no data")
        self.assertTrue(7 * 1024 <= len(text) <= 8 * 1024)
        self.assertIn(explore.checksum(text), report.notes[2])
        self.assertEqual(explore.checksum("  " + text + "\n"), explore.checksum(text))
        self.assertEqual(explore.fake_model_json(8), text)   # seeded, so it repeats
        files = set(report.tables["Stage 1 files here"]["file"])
        self.assertTrue({"explore.py", "config.py", "tests/test_explore.py"} <= files)


# ---- running selected questions -----------------------------------------------------------

class RunSelectedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = fd.make_heart(seed=35, sizes={"train": 300, "validation": 100, "test": 100}, leaks=fd.HEART_LEAKS)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.data_dir = Path(cls.tmp.name) / "data"
        write_files(cls.ds.files, cls.data_dir, HEART_PATTERN, HEART_TOKENS)
        cls.settings = dict(fd.fake_settings("heart"), MIN_CELL=K, TRACK="heart", DATA_DIR=str(cls.data_dir),
                            OUTPUT_DIR=str(Path(cls.tmp.name) / "out"), ROW_LEVEL_DIR=str(Path(cls.tmp.name) / "rows"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_ids(self, ids, settings=None, **kwargs):
        with config.temporary(**(settings or self.settings)):
            return capture(explore.run_selected, ids, **kwargs)

    def test_all_runs_every_heart_check(self):
        reports, printed = self.run_ids("all", tables=self.ds.tables, options={"Q35": {"size_kb": 1}})
        expected = {q.qid for q in explore.QUESTIONS.values() if q.answered_by == "hdn_data" and q.track in (None, "heart")}
        self.assertEqual(set(reports), expected)
        self.assertIn("Summary", printed)
        self.assertNotIn("stopped", printed)

    def test_a_missing_setting_stops_one_check_and_names_it(self):
        settings = dict(self.settings, HEART_TIMESTAMP_FORMAT=None)
        reports, printed = self.run_ids(["Q07", "Q08", "Q09"], settings=settings, tables=self.ds.tables)
        self.assertEqual(set(reports), {"Q07"})
        self.assertIn("Q08 stopped. MissingSettingError: HEART_TIMESTAMP_FORMAT", printed)
        self.assertIn("Q09 stopped", printed)

    def test_min_cell_is_required_before_anything_prints(self):
        settings = dict(self.settings, MIN_CELL=None)
        with config.temporary(**settings):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(config.MissingSettingError) as ctx:
                explore.run_selected(["Q04"], tables=self.ds.tables)
        self.assertIn("MIN_CELL", str(ctx.exception))
        self.assertEqual(out.getvalue(), "")
        reports, _ = self.run_ids(["Q34"], settings=dict(self.settings, MIN_CELL=None, TRACK=None))
        self.assertEqual(set(reports), {"Q34"})

    def test_other_tracks_and_non_data_questions_are_listed_not_run(self):
        reports, printed = self.run_ids([21, "q10", "Q03", "Q04"])
        self.assertEqual(reports, {})
        self.assertIn("skipped: diabetes only", printed)
        self.assertIn("not a data check: answered by the kickoff docs", printed)
        self.assertIn("not a data check: answered by the organizers", printed)
        self.assertIn("stopped: needs tables", printed)

    def test_unknown_ids_and_options_are_refused(self):
        with self.assertRaises(explore.ExploreError):
            self.run_ids(["Q99"], tables=self.ds.tables)
        with self.assertRaises(explore.ExploreError):
            self.run_ids(["Q04"], tables=self.ds.tables, options={"Q05": {}})

    def test_errors_inside_a_check_hide_their_text_and_the_rest_run(self):
        def broken(*args, **kwargs):
            raise ValueError(f"bad value {SENTINELS['id']}")
        with mock.patch.object(explore, "_parse_times", broken):
            reports, printed = self.run_ids(["Q07", "Q12"], tables=self.ds.tables)
        self.assertIn("Q07 stopped. SafeError: ValueError during Q07", printed)
        self.assertNotIn(SENTINELS["id"], printed)
        self.assertEqual(set(reports), {"Q12"})

    def test_warning_text_is_hidden(self):
        real = explore._parse_times

        def noisy(values, fmt):
            warnings.warn(f"odd value {SENTINELS['time']}", UserWarning)
            return real(values, fmt)
        with mock.patch.object(explore, "_parse_times", noisy):
            reports, printed = self.run_ids(["Q07"], tables=self.ds.tables)
        self.assertNotIn(SENTINELS["time"], printed)
        self.assertTrue(any("hidden, since warning text can hold values. Types: UserWarning." in note
                            for note in reports["Q07"].notes))

    def test_write_reports_saves_text_inside_output_dir(self):
        reports, _ = self.run_ids(["Q04", "Q05"], tables=self.ds.tables)
        with config.temporary(**self.settings):
            path = explore.write_reports(reports, "explore_test.txt")
            self.assertTrue(path.is_relative_to(config.output_dir()))
            text = path.read_text(encoding="utf-8")
            with self.assertRaises(config.OutputPathError):
                explore.write_reports(reports, str(self.data_dir.parent / "elsewhere.txt"))
        self.assertIn("Q04: Do the heart tables", text)
        self.assertIn("Q05: Is encounter_num unique", text)

    def test_report_refuses_unmarked_tables(self):
        report = explore.Report("Q04", show=False)
        with self.assertRaises(so.OutputRuleError):
            report.table("raw", pd.DataFrame({"encounter_num": [SENTINELS["id"]]}))


# ---- suppression with zero parts ------------------------------------------------------------

class SplitSuppressionTests(unittest.TestCase):
    def test_examples(self):
        cases = [
            (([100, 100], [0, 100]), [False, False]),            # zero parts may show
            (([100, 100, 100], [3, 50, 60]), [True, True, False]),
            (([100, 100], [3, 50]), [True, True]),
            (([5, 100, 100], [0, 0, 50]), [True, True, False]),  # a small group hides with another
            (([0, 100, 100], [0, 20, 30]), [False, False, False]),
        ]
        for (n, part), expected in cases:
            self.assertEqual(explore._suppress_split(np.array(n), np.array(part), K).tolist(), expected, (n, part))

    def test_hidden_cells_cannot_be_recovered_by_subtraction(self):
        rng = config.rng("test_explore_split_suppression")
        for _ in range(500):
            rows = int(rng.integers(1, 9))
            n = rng.integers(0, 70, size=rows)
            part = rng.integers(0, n + 1)
            if rng.random() < 0.3:
                part = np.where(rng.random(rows) < 0.5, 0, n)   # many zero parts
            hide = explore._suppress_split(n, part, K)
            for i in np.flatnonzero(~hide):
                if n[i] > 0:
                    self.assertGreaterEqual(n[i], K)
                    for c in (part[i], n[i] - part[i]):
                        self.assertTrue(c == 0 or c >= K)
            if hide.any() and not hide.all():
                self.assertGreaterEqual(hide.sum(), 2)
                self.assertGreaterEqual(n[hide].sum(), K)
                for c in (part[hide].sum(), (n - part)[hide].sum()):
                    self.assertTrue(c == 0 or c >= K)

    def test_missing_table_merges_hidden_groups(self):
        with config.temporary(MIN_CELL=K):
            groups = ["a"] * 120 + ["b"] * 100 + ["c"] * 100
            missing = np.array([0] * 120 + [1] * 3 + [0] * 97 + [1] * 50 + [0] * 50)
            table = explore._missing_table("group", groups, missing.astype(bool))
        self.assertEqual(cell(table, {"group": "2 groups suppressed"}, "missing"), 53)
        self.assertEqual(cell(table, {"group": "a"}, "missing"), 0)
        self.assertTrue(so.is_aggregate(table))


# ---- no value, ID, or note text in any output ---------------------------------------------

class SentinelTests(unittest.TestCase):
    def run_all(self, track, tables, data_dir, out_dir):
        settings = dict(fd.fake_settings(track), MIN_CELL=K, TRACK=track, DATA_DIR=str(data_dir),
                        OUTPUT_DIR=str(out_dir), ROW_LEVEL_DIR=str(Path(out_dir).parent / "rows"))
        with config.temporary(**settings):
            reports, printed = capture(explore.run_selected, "all", tables=tables, options={"Q35": {"size_kb": 2}})
            saved = explore.write_reports(reports).read_text(encoding="utf-8")
        return reports, printed, saved

    def assert_clean(self, *texts):
        everything = "\n".join(texts)
        for name, sentinel in SENTINELS.items():
            self.assertNotIn(sentinel, everything, name)

    def test_heart_outputs_hold_no_planted_values(self):
        tables = heart_with_sentinels()
        with tempfile.TemporaryDirectory() as tmp:
            data, out = Path(tmp) / "data", Path(tmp) / "out"
            write_files(files_from_tables(tables), data, HEART_PATTERN, HEART_TOKENS)
            (data / "extra").mkdir()
            (data / "extra" / f"{SENTINELS['id']}.txt").write_text("no data", encoding="utf-8")
            reports, printed, saved = self.run_all("heart", tables, data, out)
        self.assert_clean(printed, saved)
        self.assertIn("SENTINEL_ID_####.txt", printed)   # the file name shows, with its digits masked
        expected = {q.qid for q in explore.QUESTIONS.values() if q.answered_by == "hdn_data" and q.track in (None, "heart")}
        self.assertEqual(set(reports), expected)
        self.assertNotIn("FutureWarning", printed)

    def test_diabetes_outputs_hold_no_planted_values(self):
        tables = diabetes_with_sentinels()
        with tempfile.TemporaryDirectory() as tmp:
            data, out = Path(tmp) / "data", Path(tmp) / "out"
            write_files(files_from_tables(tables), data, DIABETES_PATTERN, DIABETES_TOKENS)
            headerless_file(data / "train_extra_codes.csv")
            reports, printed, saved = self.run_all("diabetes", tables, data, out)
        self.assert_clean(printed, saved)
        expected = {q.qid for q in explore.QUESTIONS.values()
                    if q.answered_by == "hdn_data" and q.track in (None, "diabetes")}
        self.assertEqual(set(reports), expected)
        self.assertIn("discharge_summary", printed)   # the column is named, its text never shown
        self.assertNotIn("FutureWarning", printed)


# ---- headers, style, and imports -------------------------------------------------------------

def header_names(doc, heading):
    block = doc.split(heading, 1)[1]
    block = re.split(r"\n\S", block, maxsplit=1)[0]
    return set(re.findall(r"^\s+\* ([A-Z][A-Z0-9_]+):", block, flags=re.M))


class HygieneTests(unittest.TestCase):
    FILES = ("explore.py", "tests/test_explore.py")

    def test_headers_follow_the_brief(self):
        for name in self.FILES:
            text = Path(stage1.__file__).parent.joinpath(name).read_text(encoding="utf-8")
            self.assertIn("Status: prep code written before kickoff, as inspiration. It isn't a design decision,\n"
                          "and nothing here is chosen for the team.", text, name)
            self.assertIn("Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,",
                          text, name)
            self.assertIn("Assumptions, unchecked until confirmed after kickoff:", text, name)
            self.assertIn("Open choices (settings with no default, in config.py):", text, name)

    def test_header_lists_the_open_settings_explore_requires(self):
        listed = header_names(explore.__doc__, "Open choices (settings with no default, in config.py):")
        for name in listed:
            self.assertIn(name, config.setting_names())
            self.assertIsNone(config.info(name).default, name)
        source = Path(explore.__file__).read_text(encoding="utf-8")
        required = set(re.findall(r'config\.require\("([A-Z_]+)"', source))
        open_required = {name for name in required if config.info(name).default is None}
        self.assertEqual(open_required - listed, set())

    def test_header_names_every_open_setting_explore_reads(self):
        source = Path(explore.__file__).read_text(encoding="utf-8")
        read = set(re.findall(r'config\.(?:get|require)\("([A-Z_]+)"', source))
        unnamed = {name for name in read
                   if config.info(name).default is None and not re.search(rf"\b{name}\b", explore.__doc__)}
        self.assertEqual(unnamed, set())   # settings read only when set count too, such as HEART_BROADER_LABEL_TERMS

    def test_no_dashes_or_semicolons_in_comments_and_docstrings(self):
        for name in self.FILES:
            path = Path(stage1.__file__).parent / name
            tree = ast.parse(path.read_text(encoding="utf-8"))
            prose = [ast.get_docstring(node, clean=False) or "" for node in ast.walk(tree)
                     if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))]
            with path.open("rb") as handle:
                prose += [t.string for t in tokenize.tokenize(handle.readline) if t.type == tokenize.COMMENT]
            for chunk in prose:
                for breaker in STYLE_BREAKERS:
                    self.assertNotIn(breaker, chunk, name)

    def test_explore_imports_only_allowed_packages(self):
        tree = ast.parse(Path(explore.__file__).read_text(encoding="utf-8"))
        roots = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                roots.add(node.module.split(".")[0])
        allowed = {"__future__", "hashlib", "inspect", "io", "json", "os", "platform", "re", "shutil", "subprocess",
                   "sys", "warnings", "dataclasses", "importlib", "pathlib", "numpy", "pandas", "stage1"}
        self.assertEqual(roots - allowed, set())


if __name__ == "__main__":
    unittest.main()
