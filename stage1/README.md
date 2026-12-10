# Stage 1 code

> Prep code written before the challenge statement arrived. Its diabetes settings were guesses, such as several prediction times per encounter. The challenge ([diabetes-challenge.md](../docs/official/diabetes-challenge.md)) uses one static prediction per encounter, a label from the organizers' pre-processing script, and medications from the first 8 hours only. Check each assumption against it before using the code.

Code in this folder gets copied into HDN. No data comes back from HDN. Only the exported model and its feature schema (which go in [models/](../models/README.md)), summary results such as metrics, and package version numbers may leave it.

- Write generic code here, and test it on made-up examples. Never paste rows, notes, or anything about individual patients into this repo or into an AI assistant.
- Don't call any LLM API from code meant for HDN.
- Keep it in Python. The organizers expect the validation scripts to be Python.
- In HDN, the data is in a read-only folder that the handbook calls /gcs/ and the HDN guide calls /GCS/. Check the exact case in HDN before hardcoding the path, and save your work outside it (the organizers said the root directory). Packages can be installed with pip from the JupyterLab terminal. Each research environment gets one dataset, chosen when it's created.
- Grace's HDN research environment had these versions on Dec 9: Python 3.10.13 (conda-forge), numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, and statsmodels 0.14.1. xgboost isn't installed. Write code that runs on them, for example Python 3.10 syntax and no scikit-learn 1.5 features such as TunedThresholdClassifierCV. Print the versions again in your first HDN cell, since another environment may differ.
- Use HDN only during the scheduled hacking hours, and never push to this repo from HDN.
- [export_linear_model.py](export_linear_model.py) is the HDN side of the model handoff. It turns a fitted logistic regression or linear probability model into about 1 KB of JSON that can be copied out of HDN as text. Its header explains why and how. It's prep code written as inspiration, tested on fake data on Dec 9, not a model decision. Its header lists the assumptions it rests on, and the model family is still open in [DECISIONS.md](../DECISIONS.md).

## How to use on Thursday

1. On a laptop, from the repo root, run `~/.venvs/hdn-mirror/bin/python -m stage1.make_bundle <folder>`. It writes `stage1_bundle.ipynb`, which git ignores. Whether HDN takes an upload is Q35 in [hdn_questions.md](hdn_questions.md).
2. In HDN, open the bundle and run its first cells, which write the stage1/ files next to it. If stage1 was imported before, restart the kernel.
3. Cell 1 prints versions, cell 2 lists every empty setting at once, and cell 3 runs the whole notebook on fake data. Cell 3 uses its own made-up settings and `SEED`'s default from config.py, so a `SEED` set in cell 2 doesn't change what it tests. Cell 2's other settings still apply.
4. Tick the questions the kickoff makes relevant in [hdn_questions.md](hdn_questions.md). Cells 4 and 5 load the data and run the aggregate checks.
5. Add each choice to cell 2 once the team makes it, then run cells 6 to 17 in order. A stop check that fires names the leak, and a false alarm needs a written reason in `STOP_CHECK_OVERRIDES`.
6. Only the model artifact, the feature schema, and aggregate outputs leave HDN. Each output is suppressed on its own, so outputs that share rows may need checking together before they leave (Q33). Row-level files, such as test predictions, go in `ROW_LEVEL_DIR`, apart from `OUTPUT_DIR`, and stay in HDN unless the organizers' instructions say otherwise (Q31). For diabetes, the challenge has teams save test predictions as "a two-column .csv named 'encounter_num, predicted_probability'" and run the evaluation script the organizers provide at 8:45 AM Friday. Teams submit the script's PNG to a Google Drive folder, and how it leaves HDN is pending organizers. Never paste a traceback or output that shows values into an AI tool.
7. Tests, from the repo root: `~/.venvs/hdn-mirror/bin/python -m unittest discover -s stage1/tests -t .`

Modules: config, safe_output, fake_data, explore, windows, features, splits, leakage_checks, models, evaluate, export_linear_model, make_bundle, and the notebook cells in stage1_notebook.py.

[hdn_questions.md](hdn_questions.md) lists the 35 questions to check after kickoff. [docs/research/stage1-prep-findings.md](../docs/research/stage1-prep-findings.md) collects the bugs, pitfalls, and surprises found while testing on fake data.

## First hour in HDN for the diabetes challenge (suggested)

A suggested order for the first hour in HDN. Nothing here is a team decision. Print only aggregates and suppress small counts. Steps 4 to 6 need new code since the prep code doesn't check medication codes, Baseline Values units, or when lows happen. That code can print through safe_output.py, whose `count_table()` and `quantile_table()` hide small groups.

1. In the prep code's cell 2, set `TRACK` to "diabetes" and a provisional `MIN_CELL` until the organizers set one. Then run cells 1 and 2, which print the package versions and the open settings.
2. Read the organizers' pre-processing script for its glucose variable, hour 0, and window edges. Also note its ID column and whether it writes test labels.
3. Run the script and print only the cohort's counts per partition and the train label rate. If it writes test labels, leave them alone until the final model is ready.
4. Check the train partition's medication codes for hours 0 to 8, how "68:20." is spelled, and whether drug names exist. Count rescue drugs such as dextrose or glucagon and find what share of the cohort "68:20." alone brings in.
5. Check the Baseline Values columns and their units, such as whether A1c is a fraction or a percent. Where the table's window ends is pending organizers, so look for any sign of it.
6. Find the share of positive train encounters whose first low falls in hours 0 to 8. Those lows fall inside the medication window too, so rescue drugs given for them could leak the label.
7. Run `explore.run_selected(["Q35"])` from the prep code, copy its fake JSON out of HDN, and compare the checksum on a laptop. Then try downloading the JSON as a file (Q03 in [hdn_questions.md](hdn_questions.md)).
8. Set the windows, the label settings, and the challenge's four recommended tables in cell 2. The prep code has no cohort setting, so it needs a way to keep only the script's cohort. Then load the data with cell 4 and run the baselines through the stop checks (cells 6 to 10), which don't look for rescue drugs.
