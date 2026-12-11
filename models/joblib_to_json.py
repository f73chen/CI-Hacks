"""Turns bedside_model.joblib into models/bedside_model.json. Standard library only.

    python models/joblib_to_json.py                      # bedside_model.joblib -> models/bedside_model.json
    python models/joblib_to_json.py in.joblib out.json

bedside_model.py saves a plain dict of numbers, so the .joblib is an ordinary pickle. This
reads it without joblib, numpy or scikit-learn, and refuses to load any class or function,
so opening the file cannot run code. It then checks that the file holds parameters only:
one number per input for the weights, scaler and medians, and 19 percentile points per lab.

Assumptions (unchecked until someone confirms them in HDN):
  * the .joblib is the one bedside_model.py wrote, with no compression
  * the per-input medians, means and SDs may leave HDN (DECISIONS.md still lists this as open)
Tested on the repo's bedside_model.joblib only.
"""
import json
import math
import pickle
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PER_FEATURE = ("impute_median", "scale_mean", "scale_sd", "coef")
NUMBERS = ("intercept", "glur_low_scaled", "base_rate", "cv_auroc", "C", "n_train", "n_events")
MAX_POINTS = 19  # percentile points per lab: coarse enough to describe no single patient


class NumbersOnly(pickle.Unpickler):
    def find_class(self, module, name):
        raise pickle.UnpicklingError(f"refused {module}.{name}: only plain numbers, text and lists may load")


def is_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def numbers(values, size=None):
    return isinstance(values, list) and all(is_number(v) for v in values) and size in (None, len(values))


def check_parameters_only(bundle):
    """Raises ValueError unless the bundle is the expected set of model parameters and nothing else."""
    expected = {"features", *PER_FEATURE, *NUMBERS, "platt", "qmap", "risk_percentiles"}
    if not isinstance(bundle, dict) or set(bundle) != expected:
        raise ValueError("the file's keys differ from what bedside_model.py writes")
    features = bundle["features"]
    if not isinstance(features, list) or not all(isinstance(f, str) for f in features) or len(set(features)) != len(features):
        raise ValueError("features must be a list of distinct names")
    for key in PER_FEATURE:
        if not numbers(bundle[key], len(features)):
            raise ValueError(f"{key} must hold one number per input")
    if not all(is_number(bundle[key]) for key in NUMBERS) or not numbers(bundle["platt"], 2):
        raise ValueError("a single-number field is missing or not a number")
    if not numbers(bundle["risk_percentiles"]) or len(bundle["risk_percentiles"]) > MAX_POINTS:
        raise ValueError("risk_percentiles has too many points")
    if not isinstance(bundle["qmap"], dict) or not set(bundle["qmap"]) <= set(features):
        raise ValueError("qmap names an input the model does not have")
    for name, table in bundle["qmap"].items():
        if not isinstance(table, dict) or set(table) != {"raw", "scaled"}:
            raise ValueError(f"qmap for {name} has unexpected keys")
        size = len(table["raw"]) if isinstance(table["raw"], list) else -1
        if not 2 <= size <= MAX_POINTS or not numbers(table["raw"], size) or not numbers(table["scaled"], size):
            raise ValueError(f"qmap for {name} must be two equal lists of at most {MAX_POINTS} numbers")


def convert(source, target):
    with open(source, "rb") as stream:
        bundle = NumbersOnly(stream).load()
    check_parameters_only(bundle)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(bundle, allow_nan=False, indent=1) + "\n", encoding="utf-8")
    return bundle


if __name__ == "__main__":
    paths = [Path(p) for p in sys.argv[1:3]]
    source = paths[0] if paths else ROOT / "bedside_model.joblib"
    target = paths[1] if len(paths) > 1 else ROOT / "models" / "bedside_model.json"
    try:
        saved = convert(source, target)
    except (OSError, ValueError, pickle.UnpicklingError, EOFError) as error:
        sys.exit(f"Not converted: {error}")
    print(f"{target}: {len(saved['features'])} inputs, {len(saved['qmap'])} unit tables, "
          f"trained on {saved['n_train']} stays with {saved['n_events']} lows")
