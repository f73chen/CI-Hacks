# Stage 1 code

Code in this folder gets copied into HDN. No data comes back from HDN. Only the exported model and its feature schema (which go in [models/](../models/README.md)), summary results such as metrics, and package version numbers may leave it.

- Write generic code here, and test it on made-up examples. Never paste rows, notes, or anything about individual patients into this repo or into an AI assistant.
- Don't call any LLM API from code meant for HDN.
- Keep it in Python. The organizers expect the validation scripts to be Python.
- In HDN, the data is in a read-only folder that the handbook calls /gcs/ and the HDN guide calls /GCS/. Check the exact case in HDN before hardcoding the path, and save your work outside it (the organizers said the root directory). Packages can be installed with pip from the JupyterLab terminal. Each research environment gets one dataset, chosen when it's created.
- HDN's Python and library versions aren't documented. Print them in the first HDN cell and write code that runs on them.
- Use HDN only during the scheduled hacking hours, and never push to this repo from HDN.
