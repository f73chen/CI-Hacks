"""predict(inputs): the bedside inputs -> the plan's `risk` block (issue M2).

    python doctor_backend/predict.py        # Mrs. Gupta, from the saved reading of her note

`inputs` holds the 22 raw values named in inputs.INPUT_NAMES. A value the note does not give
is None. Units expected:
    age                                        years
    sex                                        "female" or "male"
    med_insulin, med_sulfonylurea              0 or 1
    lab_glur, lab_urea, lab_na, lab_k, lab_cl,
    lab_co2, lab_mg, lab_ca                    mmol/L
    lab_cr                                     µmol/L
    lab_alb, lab_hgb                           g/L
    lab_iwbcr, lab_plt                         x 10^9/L
    vital_spulse, vital_srespirations          per minute
    vital_sbpsystolic                          mmHg
    vital_stemperature                         °C
    vital_so2saturation                        %
The four engineered inputs (glur_low and the three interactions) are built here.

The arithmetic is bedside_model.py's: percentile table, the model's median for an unknown
value, standardise, weights, Platt calibration. Standard library only and no network.
test_predict.py checks it against model.score().
"""
import json
import math
import os
from bisect import bisect_right
from functools import lru_cache
from pathlib import Path

from config import EXTRA_CHECK_CUTOFF, REASONS_SHOWN, SEX_CODES, WARD_AVERAGE_RISK
from inputs import INPUT_NAMES, LABELS, MED_FLAGS, SEXES, UNITS
from model import Unavailable, validate_bundle

MODEL_PATH = Path(__file__).resolve().parent.parent.parent / "models" / "bedside_model.json"

# Model inputs that describe one thing are reported as one reason.
GROUPS = {"lab_glur": "glucose", "glur_low": "glucose",
          "med_insulin": "insulin", "insulin_x_cr": "insulin", "insulin_x_lowalb": "insulin",
          "med_sulfonylurea": "sulfonylurea", "sulfonylurea_x_cr": "sulfonylurea"}


@lru_cache(maxsize=2)
def _bundle(path):
    try:
        bundle = json.loads(Path(path).read_text(encoding="utf-8"))
        validate_bundle(bundle)
    except OSError:
        raise Unavailable("The bedside model file is missing. Run: python models/joblib_to_json.py") from None
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        if isinstance(error, Unavailable):
            raise
        raise Unavailable("The model file is not a bedside model export.") from None
    return bundle


def _interp(x, xs, ys):
    """numpy.interp for an increasing table: flat outside it, straight lines inside."""
    if x < xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    j = bisect_right(xs, x) - 1
    return (ys[j + 1] - ys[j]) / (xs[j + 1] - xs[j]) * (x - xs[j]) + ys[j]


def _row(bundle, inputs, insulin):
    """One value per model input, on the model's scale. None means not known."""
    row = dict.fromkeys(bundle["features"])
    row["age"] = inputs.get("age")
    row["sex"] = None if SEX_CODES is None else SEX_CODES.get(inputs.get("sex"))
    for name, table in bundle["qmap"].items():
        if inputs.get(name) is not None:
            row[name] = _interp(inputs[name], table["raw"], table["scaled"])
    row["med_insulin"], row["med_sulfonylurea"] = insulin, inputs.get("med_sulfonylurea")
    glucose, cr, alb, sulfonylurea = (row[name] for name in ("lab_glur", "lab_cr", "lab_alb", "med_sulfonylurea"))
    row["glur_low"] = None if glucose is None else int(glucose <= bundle["glur_low_scaled"])
    row["insulin_x_cr"] = None if None in (insulin, cr) else insulin * cr
    row["insulin_x_lowalb"] = None if None in (insulin, alb) else insulin * (1 - alb)
    row["sulfonylurea_x_cr"] = None if None in (sulfonylurea, cr) else sulfonylurea * cr
    return row


def _terms(bundle, row):
    """Weight times standardised value for each model input."""
    return {name: ((fill if row[name] is None else row[name]) - mean) / sd * coef
            for name, fill, mean, sd, coef in zip(bundle["features"], bundle["impute_median"],
                                                  bundle["scale_mean"], bundle["scale_sd"], bundle["coef"])}


def _probability(bundle, terms):
    slope, intercept = bundle["platt"]
    calibrated = slope * (bundle["intercept"] + sum(terms.values())) + intercept
    if not math.isfinite(calibrated):
        raise Unavailable("The model did not return a finite score.")
    exp = math.exp(-abs(calibrated))
    return 1 / (1 + exp) if calibrated >= 0 else exp / (1 + exp)


def _label(group, inputs):
    if group == "glucose":
        return f"Admission glucose {inputs['lab_glur']:g}"
    if group in ("insulin", "sulfonylurea"):
        name = "insulin" if group == "insulin" else "a sulfonylurea"
        return f"On {name}" if inputs[f"med_{group}"] else f"Not on {name}"
    if group == "sex":
        return inputs["sex"].capitalize()
    return f"{LABELS[group].capitalize()} {inputs[group]:g}{'%' if UNITS.get(group) == '%' else ''}"


def _reasons(bundle, row, terms, inputs):
    totals = {}
    for name in bundle["features"]:
        if row[name] is not None:  # an unknown value says nothing about this patient
            group = GROUPS.get(name, name)
            totals[group] = totals.get(group, 0.0) + terms[name]
    largest = sorted((group for group in totals if totals[group]), key=lambda group: -abs(totals[group]))
    return [{"label": _label(group, inputs), "direction": "raises" if totals[group] > 0 else "lowers"}
            for group in largest[:REASONS_SHOWN]]


def _checked(inputs):
    if not isinstance(inputs, dict):
        raise Unavailable("The risk model needs a table of inputs.")
    checked = {name: inputs.get(name) for name in INPUT_NAMES}
    for name, value in checked.items():
        if value is None:
            continue
        if name == "sex":
            good = value in SEXES
        elif name in MED_FLAGS:
            good = type(value) is int and value in (0, 1)
        else:
            good = type(value) in (int, float) and math.isfinite(value)
        if not good:
            raise Unavailable(f"The risk model cannot use this value for {LABELS[name]}.")
    return checked


def predict(inputs):
    """The 22 raw bedside inputs, unknown ones as None -> the plan's `risk` block."""
    bundle = _bundle(os.environ.get("EXPORTED_MODEL_PATH") or str(MODEL_PATH))
    inputs = _checked(inputs)
    row = _row(bundle, inputs, inputs["med_insulin"])
    terms = _terms(bundle, row)
    probability = _probability(bundle, terms)
    continued, held = (_probability(bundle, _terms(bundle, _row(bundle, inputs, flag))) for flag in (1, 0))
    imputed = [LABELS[name] for name in INPUT_NAMES if row[name] is None]
    if SEX_CODES is None and inputs["sex"] is not None:
        imputed[imputed.index("sex")] = "sex (coding unconfirmed)"
    return {
        "probability": round(probability, 4),
        "times_ward_average": round(probability / WARD_AVERAGE_RISK, 2),
        "tier": "high" if probability >= EXTRA_CHECK_CUTOFF else "routine",
        "reasons": _reasons(bundle, row, terms, inputs),
        "imputed": imputed,
        "insulin_what_if": {"continued": round(continued, 4), "held": round(held, 4)},
    }


if __name__ == "__main__":
    from extract import GUPTA_NOTE, extract_note
    try:
        print(json.dumps(predict(extract_note(GUPTA_NOTE.read_text(encoding="utf-8"))["inputs"]), indent=1))
    except Unavailable as error:
        raise SystemExit(str(error)) from None
