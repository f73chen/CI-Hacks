"""The Stage 1 notebook for HDN, as cells: settings, a dry run, loading, checks, models, evaluation, and export.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. It strings the Stage 1 modules together in one
order, so the whole path runs on fake data before anyone touches the real data.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * The notebook runs from the folder that holds stage1/, and that folder is writable
    (pending HDN check).
  * Each table comes as one CSV file per partition, where the track's FILE_PATTERN says
    (pending HDN check).
  * The label table has one row per encounter, so labels join on the partition and the
    encounter (pending kickoff docs).
  * The final model trains on the cross-validation rows: train, plus validation when
    FOLD_VALIDATION_INTO_CV is True (pending kickoff docs).
  * Test predictions are row-level, so they stay in a file inside ROW_LEVEL_DIR, apart
    from OUTPUT_DIR, until the organizers' instructions say otherwise (pending kickoff
    docs).

Open choices (settings with no default, in config.py):
  * TRACK: which dataset this HDN environment holds
  * MIN_CELL: the smallest count any output may show (pending organizers)
  * EXPORT_DOMINANCE: how much of a feature's spread its few most extreme training values
    may hold in the export cell (pending organizers)
  * FINAL_MODEL: which compared model the test-scoring and export cells use
  * RECALIBRATION: platt, isotonic (evaluation in HDN only), or none
  * TEST_PREDICTIONS_FILE: where test predictions go (pending kickoff docs)
  Every module adds its own. config.list_open_settings() in cell 2 lists them all at once.

How to use: stage1/make_bundle.py turns this file into one notebook, with a cell for each
"# %%" line below. Run the cells in order. Cell 3 runs cells 1 and 4 to 17 once on
invented files, with made-up settings and SEED's default, which last only for that
cell. Each cell's first line says what it does and what must be true before moving on.
Lists of names in the cells, such as which subgroups or questions, come from settings
or are marked as one option among several.
"""

# %% 1. Versions
# Prints the Python and package versions beside Grace's Dec 9 HDN versions, and installs the error guard. Before moving on: each package says "same", or the difference is understood.
import json
import platform
from importlib import metadata

import numpy as np
import pandas as pd

from stage1 import config, evaluate, explore, export_linear_model, features
from stage1 import leakage_checks as lc
from stage1 import models, splits, windows
from stage1 import safe_output as so

so.install_notebook_guard()   # errors show their type, place, and column names, never values
found = {"python": platform.python_version()}
for package in ("numpy", "pandas", "scikit-learn", "scipy", "statsmodels"):
    try:
        found[package] = metadata.version(package)
    except metadata.PackageNotFoundError:
        found[package] = "not installed"
expected = config.get("EXPECTED_VERSIONS") or {}
versions = so.mark_aggregate(pd.DataFrame(
    [{"package": name, "here": version, "Dec 9": expected.get(name, ""),
      "same": "yes" if version == expected.get(name) else "no"} for name, version in found.items()]))
so.print_table(versions, title="Versions")

# %% 2. Paths and settings
# Applies the team's choices, shows the data and output folders, and lists every empty setting at once. Before moving on: TRACK and MIN_CELL have values, and each setting still listed can wait for the cell that needs it.
choices = {}   # the team's choices by name, such as {"TRACK": "heart"}. DECISIONS.md records decisions.
config.configure(**choices)
try:
    print("Data folder:", config.data_dir())
except config.SettingError as error:
    print("Data folder not found.", error)
print("Output folder:", config.output_dir())
print("Row-level folder, which stays in HDN:", config.row_level_dir())
print()
config.list_open_settings()
print()
config.list_pending_settings()

# %% 3. Dry run on fake data
# Runs cells 1 and 4 to 17 on invented files with made-up settings, for TRACK or for both tracks while TRACK is empty. Before moving on: every cell in its summary says "ran".
# The made-up settings come from make_bundle.dry_run_settings(). The fake data and SEED come from SEED's default in
# config.py, not from cell 2, so setting SEED or a made-up setting in cell 2 won't change where the dry run stops.
# Cell 2's other settings still apply. make_bundle.dry_run(..., seed=...) picks another seed for both.
from stage1 import make_bundle

dry_run = make_bundle.dry_run(config.get("TRACK"))   # make_bundle.dry_run(..., show=True) prints every cell's output

# %% 4. Data loading
# Reads each table of TRACK for every partition, with IDs as text and a partition column, and prints shapes only. Before moving on: every table the track needs has a file per partition, apart from test labels.
track = config.track_name()
schema = config.track_setting("SCHEMA")
label_table = config.get(f"{track.upper()}_LABEL_TABLE")   # the diabetes label is pending kickoff docs
# The pre-processed and outcome-only GIM tables can't be inputs here, and religion_codes has no partitions.
skipped = set(windows.PREPROCESSED_TABLES) | set(config.get("DIABETES_OUTCOME_TABLES") or ()) | {"religion_codes"}
names = [table for table in schema if table not in skipped and table != label_table]
if label_table:
    names.append(label_table)
tables, shapes = {}, []
with so.safe_errors("loading tables"):
    for table in names:
        frames = []
        for partition in config.PARTITIONS:
            path = config.table_path(track, partition, table)
            if not path.is_file():
                shapes.append({"table": table, "partition": partition, "file": "none", "rows": 0, "columns": 0})
                continue
            header = pd.read_csv(path, nrows=0).columns
            frame = pd.read_csv(path, **config.read_csv_options(track, table, header))
            frame.insert(0, config.PARTITION_COLUMN, partition)
            frames.append(frame)
            shapes.append({"table": table, "partition": partition, "file": "read", "rows": len(frame),
                           "columns": frame.shape[1] - 1})
        if frames:
            tables[table] = pd.concat([f for f in frames if len(f)] or frames[:1], ignore_index=True)
so.print_table(so.suppress_table(pd.DataFrame(shapes), ["table", "partition"], n="rows"),
               title="Files read, rows and columns per table and partition")
compared = []
for table, frame in tables.items():
    known = list(schema.get(table, {}).get("columns", {}))
    present = {str(c) for c in frame.columns} - {config.PARTITION_COLUMN}
    compared.append({"table": table, "schema columns missing": ", ".join(c for c in known if c not in present) or "none",
                     "other columns": len(present - set(known))})
so.print_table(so.mark_aggregate(pd.DataFrame(compared)),
               title="Columns against the schema. Explore's Q04 (heart) or Q19 (diabetes) names the others safely")

# %% 5. Explore checks
# Runs the HDN data questions from stage1/hdn_questions.md for TRACK and saves what they printed inside OUTPUT_DIR. Before moving on: the settings the answers inform are set in cell 2, and checks that stopped for a setting are rerun.
# One option: every data question but Q35, whose copy-out test prints a 256 KB fake JSON. A ticked list
# from hdn_questions.md, such as ["Q04", "Q07"], narrows it. explore.run_selected(["Q35"]) runs the copy-out test.
questions = [q.qid for q in explore.QUESTIONS.values() if q.answered_by == "hdn_data" and q.qid != "Q35"]
reports = explore.run_selected(questions, tables=tables)
print("Saved:", explore.write_reports(reports).name)

# %% 6. Windows
# Keeps the rows each prediction point may use, and prints suppressed counts of what was kept and dropped. Before moving on: the counts and notes match what the window settings intend.
windowed = windows.window_tables(tables)
windows.print_report(windowed)

# %% 7. Features
# Builds the feature matrix and its schema, then drops features with no observed value in the cross-validation rows. Before moving on: the counts by kind look right, and the rare features listed are reviewed before any export.
label_table = config.track_setting("LABEL_TABLE")
if label_table not in tables:
    raise config.SettingError(f"The label table {label_table} isn't loaded. Rerun cell 4 once it's set and its files exist.")
fs = features.build_features(windowed, labels=tables[label_table])
features.print_report(fs)
cv_mask = splits.cv_rows(fs.partition)
empty = features.empty_features(fs, mask=cv_mask)
if empty:
    # SimpleImputer would drop these with a warning, and the exporter would then refuse the pipeline.
    print(f"No observed value in the cross-validation rows, so dropped: {', '.join(empty)}.")
    fs = features.drop_features(fs, empty)
rare = features.rare_features(fs, mask=cv_mask)
print(f"Fewer than MIN_CELL values, ones, or zeros in the cross-validation rows: {', '.join(rare) or 'none'}. "
      "Their exported statistics could describe a few patients, and cell 16's disclosure check refuses those "
      "that would. This list counts rows. Cell 16 counts patients for diabetes and encounters for heart, so it "
      "can refuse others too. Merging levels or dropping features are options.")

# %% 8. Splits
# Builds the cross-validation folds, and the organizers' split when validation is kept apart, and prints fold sizes and events only. Before moving on: every fold has events and non-events.
cv = fs.subset(cv_mask)
cv_groups = splits.group_keys(cv.groups, cv.partition)   # (partition, encounter) for heart, patient for diabetes
plan = splits.cv_folds(cv.y, cv.groups, cv.partition)
so.print_table(plan.summary(cv.y), title=f"Cross-validation folds ({plan.name})")
labelled = fs.subset(fs.y.notna().to_numpy())
labelled_groups = splits.group_keys(labelled.groups, labelled.partition)
official = None
if not config.require("FOLD_VALIDATION_INTO_CV") and (labelled.partition == "validation").any():
    official = splits.official_split(labelled.partition)
    so.print_table(official.summary(labelled.y), title="The organizers' split: fit on train, score validation")
if track == "heart":
    by_hospital = splits.leave_one_hospital_out(cv.hospital, partition=cv.partition)
    so.print_table(by_hospital.summary(cv.y), title="Leave one hospital out")

# %% 9. Leakage checks
# Runs the stop checks, which raise LeakageStop on a leak, then the review flags. Before moving on: every stop check passed, or a false alarm has a written reason in STOP_CHECK_OVERRIDES.
lc.clear_check_log()
candidates = dict(models.BASELINES)   # the two comparison baselines, plus FINAL_MODEL if it's optional
final_choice = config.get("FINAL_MODEL")
if final_choice in models.OPTIONAL_MODELS:
    candidates[final_choice] = models.OPTIONAL_MODELS[final_choice]
lc.check_outside_window(windows.window_sources(windowed))
lc.check_group_overlap(plan, cv.groups)
if track == "heart":
    lc.check_group_overlap(by_hospital, cv.groups)
lc.report_partition_overlap(labelled.groups, labelled.partition)   # never stops
lc.check_outcome_columns(fs.schema, fs.X)
used = sorted({(x["source_table"], x["source_column"]) for x in fs.schema
               if x["level"] is not None and x["kind"] != "note_concept"})
lc.check_label_terms(fs.schema, category_values={f"{t}.{c}": windowed.tables[t][c] for t, c in used
                                                 if t in windowed.tables})
for name, model in candidates.items():
    lc.check_unfitted_pipeline(model())
    fit_predict = models.make_fit_predict(model)
    lc.check_held_out_isolation(fit_predict, cv.X, cv.y, plan)
    lc.check_shuffled_labels(cv.X, cv.y, plan, fit_predict)
lc.review_single_features(cv.X, cv.y, schema=cv.schema)
if track == "heart":
    lc.review_hospital_only(cv.hospital, cv.y, plan, models.make_fit_predict(models.logistic_pipeline))

# %% 10. Models with the baselines
# Fits each candidate on the same folds, and for heart on leave-one-hospital-out folds, and prints test rows per fold and out-of-fold metrics with group-bootstrap intervals. Before moving on: cell 9's stop checks passed for these models.
results = models.compare_models(cv.X, cv.y, plan, groups=cv_groups, models=candidates)
for name, result in results.items():
    so.print_table(result.fold_table(), title=f"{name}: test rows per fold")
    by_repeat = evaluate.cv_metric_tables(result, cv.y, groups=cv_groups)
    so.print_table(by_repeat["per_repeat"], title=f"{name}: out-of-fold metrics per repeat")
    so.print_table(by_repeat["across_repeats"], title=f"{name}: spread across repeats")
    if result.score_scale == models.RAW_PROBABILITY:
        so.print_table(so.mark_aggregate(pd.DataFrame([result.clipped_counts()])),
                       title=f"{name}: raw outputs against [0, 1], before clipping")
if track == "heart":   # each hospital scored by a model that never saw it
    for name, result in models.compare_models(cv.X, cv.y, by_hospital, groups=cv_groups, models=candidates).items():
        so.print_table(result.fold_table(), title=f"{name}: test rows per held-out hospital")
        so.print_table(evaluate.cv_metric_tables(result, cv.y, groups=cv_groups)["per_repeat"],
                       title=f"{name}: leave-one-hospital-out metrics, pooled over hospitals")

# %% 11. Ablation
# Compares care-process features only, patient-state features only, and all features, for each candidate on the same folds [Research]. Before moving on: a small gap between care-process-only and all features is a question for the team.
for name, model in candidates.items():
    print(f"\n{name}")
    lc.review_process_ablation(cv.X, cv.y, cv.schema, plan, models.make_fit_predict(model))

# %% 12. Evaluation against the benchmark (pending kickoff docs)
# Scores the evaluation rows, the untouched validation set when it's kept apart and the out-of-fold predictions otherwise, and compares them with the benchmark. Before moving on: the BENCHMARK settings match the kickoff docs.
evaluation, evaluation_scores, headline = {}, {}, {}
if official is not None:
    held = (labelled.partition == "validation").to_numpy()
    eval_set, eval_groups, evaluated = labelled.subset(held), labelled_groups[held], "validation"
    for name, model in candidates.items():
        fitted = models.cross_validate(model, labelled.X, labelled.y, official, groups=labelled_groups, name=name)
        evaluation[name], evaluation_scores[name] = fitted.oof_risk(0)[held], fitted.oof_score(0)[held]
else:
    eval_set, eval_groups = cv, cv_groups
    evaluated = "cross-validation (" + " and ".join(p for p in config.PARTITIONS if (cv.partition == p).any()) + ")"
    for name, result in results.items():
        evaluation[name], evaluation_scores[name] = result.oof_risk(0), result.oof_score(0)
for name, risk in evaluation.items():
    headline[name] = evaluate.metric_table(eval_set.y, risk, groups=eval_groups)
    so.print_table(headline[name], title=f"{name}: metrics on {evaluated}")
for name, risk in evaluation.items():
    so.print_table(evaluate.benchmark_comparison(eval_set.y, risk, evaluated, groups=eval_groups),
                   title=f"{name} beside the benchmark")

# %% 13. Calibration
# Prints calibration bins, predicted risk by outcome, the decision curve, and candidate thresholds, then fits RECALIBRATION on the out-of-fold predictions. Before moving on: RECALIBRATION and DECISION_THRESHOLD are chosen with these tables in view.
# The calibration bins (before and after RECALIBRATION), risk bins, and decision curve split the same rows by predicted
# risk, and so does the threshold table when FOLD_VALIDATION_INTO_CV is True. Each is suppressed on its own, so read
# together, their cuts can mark out risk segments smaller than MIN_CELL, with the events in them. Options, side by side:
# one cut rule shared by the tables, printing fewer of them, or asking the organizers whether their small-count rule
# covers tables combined like this (Q33).
for name, risk in evaluation.items():
    so.print_table(evaluate.calibration_table(eval_set.y, risk), title=f"{name}: calibration on {evaluated}")
    so.print_table(evaluate.risk_histogram(eval_set.y, risk), title=f"{name}: predicted risk by outcome on {evaluated}")
    curve = evaluate.decision_curve(eval_set.y, risk)
    so.print_table(curve, title=f"{name}: decision curve on {evaluated}")
    # Thresholds are compared on training out-of-fold predictions, so choosing one doesn't touch the evaluation rows.
    so.print_table(evaluate.threshold_table(cv.y, results[name].oof_risk(0), thresholds=list(curve["threshold"])),
                   title=f"{name}: candidate thresholds on out-of-fold predictions")
recalibration = {}
method = config.require("RECALIBRATION")
if method != "none":
    for name, result in results.items():
        recalibration[name] = models.fit_recalibration(result, cv.y)
        print(recalibration[name])   # Platt prints its two numbers. Isotonic stays in HDN.
        if official is not None:
            recalibrated = recalibration[name].transform(score=evaluation_scores[name], risk=evaluation[name])
            where = evaluated
        else:
            recalibrated, where = models.cross_fitted_recalibration(result, cv.y), "cross-fitted out-of-fold predictions"
        so.print_table(evaluate.calibration_table(eval_set.y, recalibrated), title=f"{name}: calibration after {method} on {where}")

# %% 14. Subgroups
# Prints FINAL_MODEL's metrics for each column in the track's SUBGROUP_COLUMNS on the evaluation rows, with small subgroups hidden. Before moving on: a hidden subgroup is read as too small to report, not as good or bad.
final_name = config.require("FINAL_MODEL")
if final_name not in evaluation:
    raise config.SettingError(f"FINAL_MODEL must name a compared model: {', '.join(evaluation)}. "
                              "An optional model needs FINAL_MODEL set before cell 9.")
enc_col = config.track_setting("ENCOUNTER_COLUMN")
blocked = set(config.never_print_columns()) | {config.PARTITION_COLUMN, enc_col}
subgroup_data = eval_set.rows[[config.PARTITION_COLUMN]].copy()
for table in ("encounters", "demographics"):
    if table in tables:
        source = tables[table].reset_index(drop=True)
        rows = windows.KeyIndex(source, enc_col, table).codes(eval_set.rows)
        for column in source.columns:
            if column not in blocked and column not in subgroup_data.columns:
                picked = source[column].iloc[np.maximum(rows, 0)].reset_index(drop=True)
                subgroup_data[column] = picked.where(pd.Series(rows >= 0))
for column, table in evaluate.subgroup_tables(eval_set.y, evaluation[final_name], subgroup_data,
                                              groups=eval_groups).items():
    so.print_table(table, title=f"{final_name} by {column} on {evaluated}")

# %% 15. Test-set scoring (placeholder, pending kickoff docs)
# Fits FINAL_MODEL on the cross-validation rows, scores the test partition, and writes the predictions inside ROW_LEVEL_DIR, apart from OUTPUT_DIR, printing only a count and a checksum. Before moving on: TEST_PREDICTIONS_FILE and the file's format follow the organizers' instructions.
final_pipeline = models.fit_pipeline(candidates[final_name], cv.X, cv.y, groups=cv_groups)
final_recalibration = recalibration.get(final_name)
test = fs.subset((fs.partition == "test").to_numpy())
if len(test.X):
    test_risk = models.score_partition(final_pipeline, test.X, final_recalibration)
    ids = test.rows[enc_col].astype(str)
    if ids.duplicated().any():   # several prediction points per encounter
        ids = ids + ":" + test.rows[windows.POINT_COLUMN].astype(str)
    digest = models.write_test_predictions(ids, test_risk, id_column=enc_col, risk_column="risk")
    print(f"Test predictions: {digest['rows']} rows, {digest['checksum']}, saved as {digest['file']} in ROW_LEVEL_DIR, "
          "which stays in HDN.")
else:
    print("No test rows were loaded, so nothing was scored.")

# %% 16. Export through the linear JSON route
# Checks disclosure, then exports FINAL_MODEL as parameters-only JSON, with Platt folded in when RECALIBRATION is platt, and saves it with the feature schema. Before moving on: the printed JSON is what leaves HDN, with the schema.
if final_name not in models.BASELINES:
    print("The linear JSON route carries the two baselines only. A tree export is deferred, as the findings note says.")
else:
    exported = final_pipeline
    if final_recalibration is not None and final_recalibration.method == "platt":
        exported = models.fold_platt_into_pipeline(final_pipeline, final_recalibration)
    elif final_recalibration is not None and final_recalibration.method == "isotonic":
        print("Isotonic recalibration stores training scores, so the export carries the model without it.")
    # The disclosure check counts cv_groups, patients for diabetes and encounters for heart, not rows. Which unit the
    # organizers' small-count rule counts is pending organizers (Q33).
    spec = export_linear_model.export_linear_model(**models.linear_export_arguments(exported, cv.X, cv.schema,
                                                                                    groups=cv_groups))
    largest = max(abs(c) for c in spec["coefficients"])
    print(f"Largest coefficient size in the export: {largest:.3g}.")
    # [Tested] on fake data with LINEAR_PROBABILITY_CUTOFF "scikit-learn 1.4", scikit-learn 1.4's own LinearRegression.
    # One 0/1 column per diabetes gender level gave exported coefficients near 5e13, and laptop risks differed from
    # the HDN mirror's by up to 0.004, though the exporter's probe check passed. On the heart features, coefficients
    # were about 1.8e13 after drop_reference_levels(), and risks moved by about 0.045 with the BLAS thread count. The
    # default cut-off gave coefficients under 40, laptop risks within 1e-15, and thread effects near 1e-13.
    if largest > 1e6:
        print("Coefficients this large come from nearly collinear features, and can make the laptop's risks drift "
              "from HDN's. Level columns that sum to 1 are one source, which features.drop_reference_levels() "
              "removes. Summaries or counts that repeat each other are others. Dropping features and a penalized "
              "model are options.")
    model_json = export_linear_model.to_json_text(spec)
    schema_json = json.dumps({"features": cv.schema, "concept_rules": fs.concept_rules}, indent=1)
    print("Saved:", so.write_output("model_export.json", model_json).name, "and",
          so.write_output("feature_schema.json", schema_json).name, "in OUTPUT_DIR.")
    print(model_json)
    print(schema_json)

# %% 17. Run summary
# Prints and saves an aggregate summary: versions, the seed and run sizes, settings changed from their defaults, every check with any override reason, and the headline metrics. Before moving on: only aggregate files leave HDN, and ROW_LEVEL_DIR's row-level files stay.
changed = {name: value for name, value in config.current_values().items() if value != config.info(name).default}
sizes = config.current_values(["SEED", "CV_FOLDS", "CV_REPEATS", "BOOTSTRAP_RESAMPLES", "MIN_CELL"])
lines = ["Stage 1 run summary (aggregates only)", f"Track: {track}", "", "Versions", versions.to_string(index=False),
         "", "Seed and run sizes: " + ", ".join(f"{name} = {value}" for name, value in sizes.items()),
         "", "Settings changed from their defaults"]
lines += [f"  {name} = {value!r}" for name, value in changed.items()]
lines += ["", "Checks", lc.checks_table().to_string(index=False)]
lines += [result.message for result in lc.check_log() if result.kind == "report"]   # such as overlap on the organizers' split
lines += ["", f"Headline metrics on {evaluated}"]
for name, table in headline.items():
    lines += ["", name, table.to_string(index=False)]
summary_text = "\n".join(lines) + "\n"
print(summary_text)
print("Saved:", so.write_output("run_summary.txt", summary_text).name, "in OUTPUT_DIR.")
