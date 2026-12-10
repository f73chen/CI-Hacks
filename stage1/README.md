# Stage 1 code

Code in this folder gets copied into HDN. No data comes back from HDN. Only the exported model and its feature schema (which go in [models/](../models/README.md)), summary results such as metrics, and package version numbers may leave it.

- Write generic code here, and test it on made-up examples. Never paste rows, notes, or anything about individual patients into this repo or into an AI assistant.
- Don't call any LLM API from code meant for HDN.
- Keep it in Python. The organizers expect the validation scripts to be Python.
- In HDN, the data is in a read-only folder that the handbook calls /gcs/ and the HDN guide calls /GCS/. Check the exact case in HDN before hardcoding the path, and save your work outside it (the organizers said the root directory). Packages can be installed with pip from the JupyterLab terminal. Each research environment gets one dataset, chosen when it's created.
- Grace's HDN research environment had these versions on Dec 9: Python 3.10.13 (conda-forge), numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, and statsmodels 0.14.1. xgboost isn't installed. Write code that runs on them, for example Python 3.10 syntax and no scikit-learn 1.5 features such as TunedThresholdClassifierCV. Print the versions again in your first HDN cell, since another environment may differ.
- Use HDN only during the scheduled hacking hours, and never push to this repo from HDN.
- [export_linear_model.py](export_linear_model.py) is the HDN side of the model handoff. It turns a fitted logistic regression or linear probability model into about 1 KB of JSON that can be copied out of HDN as text. Its header explains why and how. It's prep code written as inspiration, tested on fake data on Dec 9, not a model decision. Its header lists the assumptions it rests on, and the model family is still open in [DECISIONS.md](../DECISIONS.md).
