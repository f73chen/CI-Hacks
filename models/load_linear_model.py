"""Stage 1 -> Stage 2 handoff, app side: score one patient with a model exported from HDN.

Purpose: loads the JSON made by stage1/export_linear_model.py and repeats the model's
arithmetic with numpy only, so the app needs neither scikit-learn nor HDN's versions.
predict() is what the app can offer the LLM as a tool. It returns the probability, the
prediction, which inputs were filled in with training medians, and which inputs pushed
the risk up or down most.

Status: prep code written before kickoff, as inspiration. It isn't a team decision: the
Stage 1 model family is still open (DECISIONS.md). Tested on Dec 9 with fake data against
scikit-learn 1.4.0 in an HDN mirror: probabilities matched to about 1e-16 and every
prediction agreed.

Assumptions, to check after kickoff before relying on it:
  * The JSON came from stage1/export_linear_model.py, so the model is logistic regression
    or a linear probability model, with median imputation and standard scaling.
  * The app can give every feature as a plain number in the model's units, or None.
  * Filling a missing feature with its training median is acceptable for how the app
    uses the result. predict() reports which fields it filled.

Units: values must already be in the model's units (model.units). A value in the wrong
unit, such as creatinine in mg/dL for a model trained in umol/L, gives a confident wrong
answer with no error. Convert units in the app before calling predict().

Run from the repo root:

    from models.load_linear_model import LinearRiskModel
    model = LinearRiskModel.from_file("models/<exported model>.json")
    result = model.predict({"age": 71, "heart_rate": 95, "systolic_bp": 118,  # made-up example
                            "creatinine": None, "hemoglobin": 119})
    result["probability"], result["prediction"], result["imputed_fields"], result["top_drivers"]

Input rules (validate_features() lists every problem, and predict() raises FeatureError):
  * every feature in the model must be a key. Use None when the note doesn't give the value
  * no other keys (a misspelled name would otherwise be dropped without anyone noticing)
  * values are plain numbers in the model's units (see model.units), or None

What predict() does, the same steps as the scikit-learn pipeline:
  1. None (or NaN) -> the training median, and those names go in imputed_fields
  2. scaled = (value - scaler mean) / scaler scale
  3. linear_score = intercept + sum(coefficient * scaled)
  4. probability = sigmoid(linear_score) for logistic regression, or
                   linear_score clipped to [0, 1] for the linear probability model
  5. prediction = 1 if probability >= threshold, else 0
top_drivers gives coefficient * scaled for each feature, largest absolute value first:
how far that value moves the score away from an average training patient, in log-odds
(logistic regression) or in probability (linear probability model). Imputed features
are flagged, since their "value" is the training median, not the patient's. A patient
with most values missing still gets a probability near the average patient's, so check
imputed_fields before trusting it.

Command line:
    python models/load_linear_model.py models/<exported model>.json '{"age": 71, "heart_rate": 95, ...}'
    python models/load_linear_model.py models/<exported model>.json features.json
"""
from __future__ import annotations

import difflib
import hashlib
import json
import math
import numbers
import sys
from collections.abc import Mapping
from pathlib import Path

import numpy as np

FORMAT_VERSION = "1"
LOGISTIC = "logistic_regression"
LPM = "linear_probability_model"
FIELDS = (
    "format_version", "model_type", "feature_names", "units", "imputation_medians",
    "scaler_means", "scaler_scales", "coefficients", "intercept", "threshold",
    "positive_class", "versions", "checksum",
)
PER_FEATURE_NUMBERS = ("imputation_medians", "scaler_means", "scaler_scales", "coefficients")
VERSION_KEYS = ("python", "numpy", "scikit_learn")


class FeatureError(ValueError):
    """The feature dict doesn't fit the model. `.problems` lists every issue in plain words."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


class LinearRiskModel:
    """A model loaded from the exported JSON. Use from_file() or from_json()."""

    def __init__(self, spec, verify_checksum=True):
        validate_spec(spec, verify_checksum=verify_checksum)
        self.spec = spec
        self.model_type = spec["model_type"]
        self.feature_names = list(spec["feature_names"])
        self.units = dict(zip(self.feature_names, spec["units"]))
        self.threshold = float(spec["threshold"])
        self.positive_class = spec["positive_class"]
        self._medians = np.array(spec["imputation_medians"], dtype=float)
        self._means = np.array(spec["scaler_means"], dtype=float)
        self._scales = np.array(spec["scaler_scales"], dtype=float)
        self._coefs = np.array(spec["coefficients"], dtype=float)
        self._intercept = float(spec["intercept"])

    @classmethod
    def from_json(cls, text, verify_checksum=True):
        try:
            spec = json.loads(text)
        except json.JSONDecodeError as err:
            raise ValueError(
                f"The model JSON doesn't parse ({err}). Was the copy-paste cut short, were "
                "straight quotes turned into curly quotes, or was the dict shown with print(spec) "
                "(single quotes, None) instead of print(to_json_text(spec))?"
            ) from err
        return cls(spec, verify_checksum=verify_checksum)

    @classmethod
    def from_file(cls, path, verify_checksum=True):
        return cls.from_json(Path(path).read_text(encoding="utf-8"), verify_checksum=verify_checksum)

    def validate_features(self, features):
        """Return a list of problems with `features` (empty if it can be scored)."""
        if not isinstance(features, Mapping):
            return ["features must be a dict of {feature name: number or None}"]
        problems = []
        for key in features:
            if key not in self.units:
                close = difflib.get_close_matches(str(key), self.feature_names, n=1)
                hint = f" (did you mean {close[0]!r}?)" if close else ""
                problems.append(f"unknown feature {key!r}{hint}")
        for name in self.feature_names:
            if name not in features:
                problems.append(f"missing feature {name!r} (pass None if the note doesn't give it)")
                continue
            value = features[name]
            if value is None:
                continue
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, numbers.Real):
                problems.append(f"{name}: expected a number in {self.units[name]} or None, got {value!r}")
                continue
            try:
                number = float(value)
            except OverflowError:
                number = math.inf
            if math.isinf(number):
                problems.append(f"{name}: expected a finite number in {self.units[name]}")
        return problems

    def predict(self, features, top_k=None):
        """Score one patient. Returns a JSON-serializable dict (see the module docstring)."""
        problems = self.validate_features(features)
        if problems:
            raise FeatureError(problems)
        values = np.empty(len(self.feature_names))
        imputed = []
        for j, name in enumerate(self.feature_names):
            value = features[name]
            if value is None or math.isnan(float(value)):
                values[j] = self._medians[j]
                imputed.append(name)
            else:
                values[j] = float(value)
        scaled = (values - self._means) / self._scales
        linear_score = float(np.dot(scaled, self._coefs) + self._intercept)
        if self.model_type == LOGISTIC:
            probability = _sigmoid(linear_score)
        else:
            probability = min(max(linear_score, 0.0), 1.0)
        contributions = scaled * self._coefs
        order = sorted(range(len(self.feature_names)), key=lambda j: -abs(contributions[j]))
        drivers = [
            {
                "feature": self.feature_names[j],
                "value": float(values[j]),
                "unit": self.units[self.feature_names[j]],
                "imputed": self.feature_names[j] in imputed,
                "scaled_value": float(scaled[j]),
                "contribution": float(contributions[j]),
            }
            for j in order
        ]
        if top_k is not None:
            drivers = drivers[:top_k]
        return {
            "model_type": self.model_type,
            "probability": probability,
            "prediction": int(probability >= self.threshold),
            "threshold": self.threshold,
            "linear_score": linear_score,
            "clipped": probability != linear_score if self.model_type == LPM else False,
            "imputed_fields": imputed,
            "top_drivers": drivers,
            "contribution_units": "log-odds" if self.model_type == LOGISTIC else "probability",
        }


def validate_spec(spec, verify_checksum=True):
    """Raise ValueError (listing every problem) unless `spec` is a usable exported model."""
    if not isinstance(spec, dict):
        raise ValueError("The model JSON must be an object ({...})")
    missing = [key for key in FIELDS if key not in spec]
    extra = [key for key in spec if key not in FIELDS]
    if missing or extra:
        raise ValueError(f"The model JSON has missing fields {missing} or unexpected fields {extra}")
    problems = []
    if spec["format_version"] != FORMAT_VERSION:
        problems.append(f"format_version is {spec['format_version']!r}; this loader reads {FORMAT_VERSION!r}")
    if spec["model_type"] not in (LOGISTIC, LPM):
        problems.append(f"model_type must be {LOGISTIC!r} or {LPM!r}")
    names = spec["feature_names"]
    if not (isinstance(names, list) and names and all(isinstance(s, str) and s for s in names)):
        problems.append("feature_names must be a non-empty list of strings")
        names = []
    elif len(set(names)) != len(names):
        problems.append("feature_names has duplicates")
    n = len(names)
    units = spec["units"]
    if not (isinstance(units, list) and len(units) == n and all(isinstance(u, str) and u for u in units)):
        problems.append(f"units must be a list of {n} strings")
    for key in PER_FEATURE_NUMBERS:
        values = spec[key]
        if not (isinstance(values, list) and len(values) == n and all(_is_number(v) for v in values)):
            problems.append(f"{key} must be a list of {n} finite numbers")
        elif key == "scaler_scales" and min(values) <= 0:
            problems.append("scaler_scales must all be positive")
    if not _is_number(spec["intercept"]):
        problems.append("intercept must be a finite number")
    if not (_is_number(spec["threshold"]) and 0 < spec["threshold"] < 1):
        problems.append("threshold must be a number between 0 and 1")
    versions = spec["versions"]
    if not (isinstance(versions, dict) and sorted(versions) == sorted(VERSION_KEYS)):
        problems.append(f"versions must have exactly the keys {list(VERSION_KEYS)}")
    if verify_checksum and not problems and spec["checksum"] != compute_checksum(spec):
        problems.append(
            "checksum doesn't match: the JSON changed after export (a damaged copy-paste or "
            "a hand edit). Copy it again from HDN, or pass verify_checksum=False if the edit "
            "was deliberate."
        )
    if problems:
        raise ValueError("The model JSON can't be used: " + "; ".join(problems))


def compute_checksum(spec):
    """Same as in export_linear_model.py: 'sha256:' + 16 hex characters over every other field."""
    body = {key: value for key, value in spec.items() if key != "checksum"}
    text = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _sigmoid(x):
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)  # x < 0, so this can't overflow
    return e / (1.0 + e)


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print("usage: python load_linear_model.py MODEL.json FEATURES_JSON_TEXT_OR_FILE", file=sys.stderr)
        return 2
    model = LinearRiskModel.from_file(args[0])
    source = args[1]
    text = source if source.lstrip().startswith("{") else Path(source).read_text(encoding="utf-8")
    try:
        result = model.predict(json.loads(text))
    except FeatureError as err:
        print("Input problems:", *err.problems, sep="\n  - ", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
