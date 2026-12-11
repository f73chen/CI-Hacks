# Exported Stage 1 model

The exported model and its feature schema go here, with the code that loads them. Nothing else from HDN goes in this folder.

[load_linear_model.py](load_linear_model.py) is the app side of the model handoff. It loads the JSON made by [stage1/export_linear_model.py](../stage1/export_linear_model.py) and scores one patient with numpy only, so the app needs neither scikit-learn nor HDN's versions. Its header explains why and how. It's prep code written as inspiration, tested on fake data on Dec 9, not a model decision. Its header lists the assumptions it rests on. Values must already be in the model's units, because a wrong unit gives a confident wrong answer with no error.

- [bedside_model.json](bedside_model.json) is the 26-input bedside model the app's doctor view scores with (`app/doctor_backend/predict.py`). [joblib_to_json.py](joblib_to_json.py) made it from the repo's `bedside_model.joblib`. The script loads no classes or functions, so opening the file cannot run code, and it checks the file holds parameters only. Whether per-input medians, means and SDs may leave HDN is still open in [DECISIONS.md](../DECISIONS.md).
- The handbook prefers a compact JSON artifact, XGBoost JSON, or ONNX over pickle or joblib. Mario from Cohere recommended copy-pasting a JSON payload out of HDN. The team hasn't picked the format yet (see [DECISIONS.md](../DECISIONS.md)).
- A JSON artifact should hold the feature names and order, units, imputation medians, scaler means and standard deviations, the coefficients or trees, the decision threshold, and the Python and library versions used. The handbook lists the weights, scaler, medians, and threshold, and the rest lets Stage 2 rebuild the inputs exactly. The example format takes numbers only, so code any category as a number before training and record that coding in the feature schema.
- Before copying anything out, check that it holds no rows, notes, or identifiers. Models that store training data can't leave, for example k-nearest neighbours, SVM support vectors, or a vocabulary learned from the notes.
- To check the round trip, score three to five made-up feature vectors in HDN and on a laptop, and compare only the predicted numbers.
- Git ignores *.pkl, *.pickle, and *.joblib. Change .gitignore on purpose if the team picks joblib.
