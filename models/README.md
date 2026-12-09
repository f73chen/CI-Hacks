# Exported Stage 1 model

The exported model and its feature schema go here. Nothing else from HDN goes in this folder.

- The handbook prefers a compact JSON artifact, XGBoost JSON, or ONNX over pickle or joblib. Mario from Cohere recommended copy-pasting a JSON payload out of HDN. The team hasn't picked the format yet (see [DECISIONS.md](../DECISIONS.md)).
- A JSON artifact should hold the feature names and order, units, category levels, how missing values are encoded, imputation medians, scaler means and standard deviations, the coefficients or trees, the decision threshold, and the Python and library versions used. The handbook lists the weights, scaler, medians, and threshold, and the rest lets Stage 2 rebuild the inputs exactly.
- Before copying anything out, check that it holds no rows, notes, or identifiers. Models that store training data can't leave, for example k-nearest neighbours, SVM support vectors, or a vocabulary learned from the notes.
- To check the round trip, score three to five made-up feature vectors in HDN and on a laptop, and compare only the predicted numbers.
- Git ignores *.pkl, *.pickle, and *.joblib. Change .gitignore on purpose if the team picks joblib.
