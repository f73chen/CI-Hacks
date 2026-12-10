"""Stage 1 -> Stage 2 handoff, HDN side: export a fitted linear model as a small JSON file.

Purpose: the trained model has to get from HDN to the app on the laptops. HDN and the
laptops run different Python, numpy and scikit-learn versions, so a pickle or joblib file
won't load reliably on the laptops, and HDN may not allow file downloads at all. This
script turns the model into about 1 KB of JSON numbers that can be copied out of HDN as
text, the route the handbook and Mario from Cohere recommended. The JSON goes in models/,
and the app loads it with models/load_linear_model.py.

Status: prep code written before kickoff, as inspiration. It isn't a team decision: the
Stage 1 model family and export format are still open (DECISIONS.md). It covers the two
models the organizers suggested, logistic regression and a linear probability model.
Tested on Dec 9 with fake data, in an HDN mirror (Python 3.10.17, numpy 1.25.2,
scikit-learn 1.4.0) and the laptop app environment. The laptop's probabilities matched
scikit-learn's to about 1e-16. It hasn't run in the real HDN yet.

Assumptions, to check after kickoff before relying on it:
  * The model is one of those two, fitted as the three-step Pipeline described below on
    numeric features only. Categories have to be coded as numbers first.
  * The outcome is binary. For logistic regression, the probability reported is that of
    the second class in classes_, which is 1 for a 0/1 outcome. The linear probability
    model must be fitted on a 0/1 outcome with 1 as the event, which the exporter can't
    check.
  * HDN still has scikit-learn 1.4.0 and numpy 1.25.2, as it did on Dec 9.
  * Text can be copied out of HDN, and HDN's output rules allow per-feature training
    medians, means, and standard deviations to leave. For the linear probability model,
    the intercept also equals the training outcome rate. Each feature also needs enough
    observed training values that its median and mean describe a group, not one patient
    or a few. The exporter doesn't count them, so check the counts in HDN before copying
    the JSON out.
  * The app can supply each feature in the unit recorded in the JSON.

How to use: copy this file into HDN. Fit a Pipeline of exactly these three steps (step
names don't matter) on a pandas DataFrame whose columns are in the order you list:

    SimpleImputer(strategy="median") -> StandardScaler() -> LogisticRegression()
                                                          or LinearRegression()

LinearRegression is the linear probability model: fit it on a 0/1 outcome. The loader
clips its output to [0, 1]. In scikit-learn 1.4, unpenalized logistic regression is
LogisticRegression(penalty=None). penalty="none" raises an error.

    from export_linear_model import export_linear_model, to_json_text
    spec = export_linear_model(
        pipe,
        feature_names=["age", "heart_rate", "systolic_bp", "creatinine", "hemoglobin"],  # made-up example
        units={"age": "years", "heart_rate": "beats/min", "systolic_bp": "mmHg",
               "creatinine": "umol/L", "hemoglobin": "g/L"},
        threshold=0.30,
    )
    print(to_json_text(spec))   # this text is what leaves HDN (print(spec) isn't valid JSON)

What's in the JSON: parameters only. For each feature its unit, imputation median, scaler
mean and scale, and coefficient, then the intercept, the decision threshold, the positive
class, the versions it was fitted with, and a checksum that catches a damaged copy-paste.
check_parameters_only() makes sure nothing else, such as training rows, is in it.

export_linear_model() refuses pipelines it can't export exactly. Before it returns, it
scores made-up probe inputs with both the pipeline and the exported numbers, and raises
an error if they disagree by more than 1e-9.

Needs Python 3.10+, numpy and scikit-learn only. compute_checksum() and the field list
must stay the same as in models/load_linear_model.py.
"""
from __future__ import annotations

import hashlib
import json
import math
import platform
import warnings
from collections.abc import Mapping

import numpy as np
import sklearn
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

FORMAT_VERSION = "1"
LOGISTIC = "logistic_regression"
LPM = "linear_probability_model"

# Every field the JSON may hold, in the order it is written. Nothing else is allowed.
FIELDS = (
    "format_version",      # "1"
    "model_type",          # "logistic_regression" or "linear_probability_model"
    "feature_names",       # in the column order the pipeline was fitted on
    "units",               # one unit string per feature, same order
    "imputation_medians",  # SimpleImputer.statistics_
    "scaler_means",        # StandardScaler.mean_
    "scaler_scales",       # StandardScaler.scale_
    "coefficients",        # coef_, one per standardized feature
    "intercept",           # intercept_
    "threshold",           # prediction is 1 when probability >= threshold
    "positive_class",      # the class whose probability is reported (logistic); null for the LPM
    "versions",            # {"python", "numpy", "scikit_learn"} the model was fitted with
    "checksum",            # "sha256:" + 16 hex characters over all the other fields
)
PER_FEATURE_NUMBERS = ("imputation_medians", "scaler_means", "scaler_scales", "coefficients")
VERSION_KEYS = ("python", "numpy", "scikit_learn")
MAX_TEXT = 80  # longest allowed feature name, unit, class label or version string


def export_linear_model(pipeline, feature_names, units, threshold):
    """Return a JSON-serializable dict with the pipeline's parameters (no data).

    pipeline:      fitted Pipeline of SimpleImputer(strategy="median"), StandardScaler(),
                   and LogisticRegression (binary) or LinearRegression (0/1 outcome).
    feature_names: list of column names, in the order the pipeline was fitted on.
    units:         dict {feature name: unit}, or a list in feature_names order.
    threshold:     probability cut-off, 0 < threshold < 1; prediction = probability >= threshold.
    """
    imputer, scaler, model = _unpack_pipeline(pipeline)
    n = int(imputer.n_features_in_)
    names = _check_names(feature_names, n)

    fitted_names = getattr(imputer, "feature_names_in_", None)
    if fitted_names is None:
        warnings.warn(
            "The pipeline was fitted on an array without column names, so the feature "
            "order can't be checked. Fit on a pandas DataFrame to get this check.",
            stacklevel=2,
        )
    elif [str(name) for name in fitted_names] != names:
        raise ValueError(
            "feature_names must list the training columns in the same order. "
            f"Training columns: {list(fitted_names)}; feature_names: {names}"
        )

    unit_list = _check_units(units, names)
    threshold = _check_threshold(threshold)

    medians = np.asarray(imputer.statistics_, dtype=float)
    if medians.shape != (n,) or not np.all(np.isfinite(medians)):
        empty = [names[j] for j in np.flatnonzero(~np.isfinite(medians))] if medians.shape == (n,) else "?"
        raise ValueError(
            f"No median for {empty}: these features had no observed values in training, "
            "and SimpleImputer drops such columns."
        )
    means = np.asarray(scaler.mean_, dtype=float)
    scales = np.asarray(scaler.scale_, dtype=float)
    if means.shape != (n,) or scales.shape != (n,):
        raise ValueError(f"StandardScaler has {means.size} features, expected {n}")

    if isinstance(model, LogisticRegression):
        classes = [_plain(label) for label in model.classes_]
        if len(classes) != 2:
            raise ValueError(f"Only binary outcomes are supported; got classes {classes}")
        if getattr(model, "multi_class", "auto") == "multinomial":
            raise ValueError(
                "LogisticRegression(multi_class='multinomial') on a binary outcome reports "
                "probability = sigmoid(2 x decision), so the exported log-odds would be off "
                "by a factor of 2. Refit with the default multi_class."
            )
        model_type = LOGISTIC
        positive_class = classes[1]  # predict_proba[:, 1] is the probability of classes_[1]
    else:
        model_type = LPM
        positive_class = None  # the LPM predicts the 0/1 outcome itself
    coefs = np.asarray(model.coef_, dtype=float).ravel()
    if coefs.shape != (n,):
        raise ValueError(f"Expected {n} coefficients (one outcome), got {coefs.size}")
    intercept = float(np.ravel(model.intercept_)[0])

    spec = {
        "format_version": FORMAT_VERSION,
        "model_type": model_type,
        "feature_names": names,
        "units": unit_list,
        "imputation_medians": [float(v) for v in medians],
        "scaler_means": [float(v) for v in means],
        "scaler_scales": [float(v) for v in scales],
        "coefficients": [float(v) for v in coefs],
        "intercept": intercept,
        "threshold": threshold,
        "positive_class": positive_class,
        "versions": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scikit_learn": sklearn.__version__,
        },
    }
    spec["checksum"] = compute_checksum(spec)
    check_parameters_only(spec)
    check_matches_pipeline(spec, pipeline)
    return spec


def check_parameters_only(spec):
    """Raise ValueError unless `spec` holds exactly the expected parameters and nothing else.

    This is the "no data" check. Every field must be a short string, a single number,
    or a flat list with exactly one entry per feature, so a table of training rows
    (or any other extra content) has nowhere to go.
    """
    if not isinstance(spec, dict):
        raise ValueError("spec must be a dict")
    problems = []
    missing = [key for key in FIELDS if key not in spec]
    extra = [key for key in spec if key not in FIELDS]
    if missing:
        problems.append(f"missing fields {missing}")
    if extra:
        problems.append(f"fields that aren't model parameters: {extra}")
    if problems:
        raise ValueError("; ".join(problems))

    names = spec["feature_names"]
    if not (isinstance(names, list) and names and all(_is_text(s) for s in names)):
        problems.append("feature_names must be a non-empty list of short strings")
        names = []
    elif len(set(names)) != len(names):
        problems.append("feature_names has duplicates")
    n = len(names)
    units = spec["units"]
    if not (isinstance(units, list) and len(units) == n and all(_is_text(u) for u in units)):
        problems.append(f"units must be a list of {n} short strings")
    for key in PER_FEATURE_NUMBERS:
        values = spec[key]
        if not (isinstance(values, list) and len(values) == n and all(_is_number(v) for v in values)):
            problems.append(f"{key} must be a flat list of {n} finite numbers")
    if _is_number_list(spec["scaler_scales"]) and min(spec["scaler_scales"], default=1.0) <= 0:
        problems.append("scaler_scales must be positive")
    if not _is_number(spec["intercept"]):
        problems.append("intercept must be one finite number")
    if not (_is_number(spec["threshold"]) and 0 < spec["threshold"] < 1):
        problems.append("threshold must be a number between 0 and 1")
    if spec["model_type"] not in (LOGISTIC, LPM):
        problems.append(f"model_type must be {LOGISTIC!r} or {LPM!r}")
    label = spec["positive_class"]
    if not (label is None or isinstance(label, bool) or _is_number(label) or _is_text(label)):
        problems.append("positive_class must be null, a number, or a short string")
    versions = spec["versions"]
    if not (isinstance(versions, dict) and sorted(versions) == sorted(VERSION_KEYS)
            and all(_is_text(v) for v in versions.values())):
        problems.append(f"versions must be a dict with exactly {list(VERSION_KEYS)} as short strings")
    if spec["format_version"] != FORMAT_VERSION:
        problems.append(f"format_version must be {FORMAT_VERSION!r}")
    if not (isinstance(spec["checksum"], str) and spec["checksum"].startswith("sha256:")):
        problems.append("checksum must be a 'sha256:...' string")
    if problems:
        raise ValueError("; ".join(problems))


def check_matches_pipeline(spec, pipeline, tolerance=1e-9):
    """Score made-up probe inputs with the pipeline and with the exported numbers.

    The probes are built from the exported means, scales and medians (no data): the
    mean patient, the median patient, an all-missing patient, each feature moved
    2 scales up and down, and a half-missing patient. Returns the largest
    differences; raises ValueError if either is above `tolerance`.
    """
    X = _probe_inputs(spec)
    with warnings.catch_warnings():
        # A pipeline fitted on a DataFrame warns when given a plain array; the columns are in order.
        warnings.filterwarnings("ignore", message="X does not have valid feature names")
        if spec["model_type"] == LOGISTIC:
            expected_score = pipeline.decision_function(X)
            expected_prob = pipeline.predict_proba(X)[:, 1]
        else:
            expected_score = pipeline.predict(X)
            expected_prob = np.clip(expected_score, 0.0, 1.0)
    prob, score = score_with_spec(spec, X)
    diffs = {
        "probes": int(X.shape[0]),
        "max_probability_diff": float(np.max(np.abs(prob - expected_prob))),
        "max_linear_score_diff": float(np.max(np.abs(score - expected_score))),
    }
    if not (diffs["max_probability_diff"] <= tolerance and diffs["max_linear_score_diff"] <= tolerance):
        raise ValueError(f"The exported numbers don't reproduce the pipeline: {diffs}. Don't use this export.")
    return diffs


def score_with_spec(spec, X):
    """Probability and linear score for rows of X (NaN = missing), numpy only.

    Same maths as load_linear_model.py: impute medians, standardize, linear score,
    then sigmoid (logistic) or clip to [0, 1] (LPM).
    """
    X = np.array(X, dtype=float)
    medians = np.array(spec["imputation_medians"], dtype=float)
    X = np.where(np.isnan(X), medians, X)
    scaled = (X - np.array(spec["scaler_means"])) / np.array(spec["scaler_scales"])
    score = scaled @ np.array(spec["coefficients"]) + spec["intercept"]
    if spec["model_type"] == LOGISTIC:
        e = np.exp(-np.abs(score))  # never overflows
        prob = np.where(score >= 0, 1.0 / (1.0 + e), e / (1.0 + e))
    else:
        prob = np.clip(score, 0.0, 1.0)
    return prob, score


def compute_checksum(spec):
    """'sha256:' + first 16 hex characters of SHA-256 over every field except checksum."""
    body = {key: value for key, value in spec.items() if key != "checksum"}
    text = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def to_json_text(spec, compact=False):
    """JSON text with one field per line (easy to read and copy), or one compact line."""
    if compact:
        return json.dumps(spec, separators=(",", ":"))
    lines = [f"  {json.dumps(key)}: {json.dumps(value)}" for key, value in spec.items()]
    return "{\n" + ",\n".join(lines) + "\n}\n"


# ---- helpers ---------------------------------------------------------------------------

def _unpack_pipeline(pipeline):
    if not isinstance(pipeline, Pipeline):
        raise TypeError(f"Expected a fitted sklearn Pipeline, got {type(pipeline).__name__}")
    steps = [step for _, step in pipeline.steps]
    if len(steps) != 3:
        raise ValueError(f"Expected 3 steps (SimpleImputer, StandardScaler, model); got {len(steps)}")
    imputer, scaler, model = steps
    if not (isinstance(imputer, SimpleImputer) and imputer.strategy == "median"):
        raise ValueError("Step 1 must be SimpleImputer(strategy='median')")
    if imputer.add_indicator:
        raise ValueError("SimpleImputer(add_indicator=True) adds columns; not supported")
    if not (isinstance(imputer.missing_values, float) and math.isnan(imputer.missing_values)):
        raise ValueError("SimpleImputer must use the default missing_values=np.nan")
    if not (isinstance(scaler, StandardScaler) and scaler.with_mean and scaler.with_std):
        raise ValueError("Step 2 must be StandardScaler() with with_mean=True and with_std=True")
    if not isinstance(model, (LogisticRegression, LinearRegression)):
        raise ValueError(f"Step 3 must be LogisticRegression or LinearRegression, got {type(model).__name__}")
    for step, attribute in ((imputer, "statistics_"), (scaler, "scale_"), (model, "coef_")):
        if not hasattr(step, attribute):
            raise ValueError(f"{type(step).__name__} isn't fitted yet; fit the pipeline first")
    return imputer, scaler, model


def _check_names(feature_names, n):
    names = list(feature_names)
    if len(names) != n:
        raise ValueError(f"The pipeline has {n} features but {len(names)} feature_names were given")
    if not all(_is_text(name) for name in names):
        raise ValueError(f"feature_names must be non-empty strings of at most {MAX_TEXT} characters")
    if len(set(names)) != n:
        raise ValueError("feature_names has duplicates")
    return names


def _check_units(units, names):
    if isinstance(units, Mapping):
        missing = [name for name in names if name not in units]
        extra = [key for key in units if key not in names]
        if missing or extra:
            raise ValueError(f"units must cover exactly the features. Missing: {missing}; extra: {extra}")
        unit_list = [units[name] for name in names]
    else:
        unit_list = list(units)
        if len(unit_list) != len(names):
            raise ValueError(f"Expected {len(names)} units, got {len(unit_list)}")
    if not all(_is_text(unit) for unit in unit_list):
        raise ValueError(f"Each unit must be a non-empty string of at most {MAX_TEXT} characters")
    return unit_list


def _check_threshold(threshold):
    value = float(threshold)
    if not (math.isfinite(value) and 0 < value < 1):
        raise ValueError(f"threshold must be between 0 and 1 (a probability), got {threshold!r}")
    return value


def _probe_inputs(spec):
    means = np.array(spec["scaler_means"], dtype=float)
    scales = np.array(spec["scaler_scales"], dtype=float)
    medians = np.array(spec["imputation_medians"], dtype=float)
    n = means.size
    rows = [means, medians, np.full(n, np.nan)]
    for j in range(n):
        for step in (-2.0, 2.0):
            row = means.copy()
            row[j] += step * scales[j]
            rows.append(row)
    half_missing = means + scales
    half_missing[::2] = np.nan
    rows.append(half_missing)
    return np.vstack(rows)


def _plain(value):
    """numpy scalar -> plain Python value, so json can write it."""
    return value.item() if hasattr(value, "item") else value


def _is_text(value):
    return isinstance(value, str) and 0 < len(value) <= MAX_TEXT


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_number_list(values):
    return isinstance(values, list) and all(_is_number(v) for v in values)
