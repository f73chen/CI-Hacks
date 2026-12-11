"""Score approved bedside JSON using the inference arithmetic in bedside_model.py."""
import hashlib
import json
import math
import os
import re
from pathlib import Path


class Unavailable(ValueError):
    """A safe workflow error that can be displayed in the prototype."""


MEASUREMENTS = {
    "lab_urea": ("Urea", "mmol/L"), "lab_cr": ("Creatinine", "µmol/L"), "lab_alb": ("Albumin", "g/L"),
    "lab_hgb": ("Hemoglobin", "g/L"), "lab_iwbcr": ("White blood cell count", "× 10⁹/L"),
    "lab_plt": ("Platelet count", "× 10⁹/L"), "lab_na": ("Sodium", "mmol/L"),
    "lab_k": ("Potassium", "mmol/L"), "lab_cl": ("Chloride", "mmol/L"),
    "lab_co2": ("Bicarbonate", "mmol/L"), "lab_mg": ("Magnesium", "mmol/L"),
    "lab_ca": ("Calcium", "mmol/L"), "vital_spulse": ("Heart rate", "beats/min"),
    "vital_sbpsystolic": ("Blood pressure", "mmHg"),
    "vital_srespirations": ("Respiratory rate", "breaths/min"),
    "vital_stemperature": ("Temperature", "°C"), "vital_so2saturation": ("SpO₂ on room air", "%"),
}
INTERACTIONS = {"glur_low", "insulin_x_cr", "insulin_x_lowalb", "sulfonylurea_x_cr"}
FEATURES = set(MEASUREMENTS) | INTERACTIONS | {"age", "sex", "lab_glur", "med_insulin", "med_sulfonylurea"}
CLASSES = {"insulin", "sulfonylurea", "other"}


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def field_numbers(values, size):
    return isinstance(values, list) and len(values) == size and all(number(v) for v in values)


def validate_bundle(bundle):
    features = bundle["features"]
    required = FEATURES - set(MEASUREMENTS) | {"lab_cr", "lab_alb"}
    if len(set(features)) != len(features) or not required <= set(features) <= FEATURES:
        raise Unavailable("The bedside JSON feature list differs from the supported contract.")
    if not all(field_numbers(bundle[k], len(features)) for k in ("impute_median", "scale_mean", "scale_sd", "coef")):
        raise Unavailable("The bedside JSON has invalid model parameters.")
    if min(bundle["scale_sd"]) <= 0 or not field_numbers(bundle["platt"], 2):
        raise Unavailable("The bedside JSON has invalid scaling or calibration.")
    if not all(number(bundle[k]) for k in ("intercept", "glur_low_scaled")):
        raise Unavailable("The bedside JSON has invalid intercept or glucose threshold.")
    for k, q in bundle["qmap"].items():
        if k not in set(MEASUREMENTS) | {"lab_glur"} or not q["raw"]:
            raise Unavailable("The bedside JSON has an unsupported lab mapping.")
        size = len(q["raw"])
        if not field_numbers(q["raw"], size) or not field_numbers(q["scaled"], size) or sorted(q["raw"]) != q["raw"]:
            raise Unavailable("The bedside JSON has an invalid quantile mapping.")


def score(bundle, values, age, sex, meds):
    import numpy as np
    row = dict.fromkeys(bundle["features"])
    row.update(age=age, sex=sex)
    for key, value in values.items():
        if value is not None and key in bundle["qmap"]:
            q = bundle["qmap"][key]
            row[key] = float(np.interp(value, q["raw"], q["scaled"]))
    row["med_insulin"], row["med_sulfonylurea"] = meds["insulin"], meds["sulfonylurea"]
    glucose, cr, alb = (row[key] for key in ("lab_glur", "lab_cr", "lab_alb"))
    row["glur_low"] = None if glucose is None else int(glucose <= bundle["glur_low_scaled"])
    row["insulin_x_cr"] = None if cr is None else meds["insulin"] * cr
    row["insulin_x_lowalb"] = None if alb is None else meds["insulin"] * (1 - alb)
    row["sulfonylurea_x_cr"] = None if cr is None else meds["sulfonylurea"] * cr
    missing = [k for k in bundle["features"] if row[k] is None]
    linear = bundle["intercept"] + sum(
        ((fill if row[k] is None else row[k]) - mean) / sd * coef
        for k, fill, mean, sd, coef in zip(bundle["features"], bundle["impute_median"],
                                          bundle["scale_mean"], bundle["scale_sd"], bundle["coef"])
    )
    slope, intercept = bundle["platt"]
    calibrated = slope * linear + intercept
    if not math.isfinite(calibrated):
        raise Unavailable("The model did not return a finite score.")
    exp = math.exp(-abs(calibrated))
    return ((1 / (1 + exp)) if calibrated >= 0 else (exp / (1 + exp))), missing


def live_prediction(intake):
    artifact = os.environ.get("EXPORTED_MODEL_PATH")
    handoff = os.environ.get("DOCTOR_MODEL_HANDOFF")
    if not artifact or not handoff or Path(artifact).suffix != ".json":
        raise Unavailable("Live scoring requires the owner-approved bedside JSON and handoff. Use Offline demo for preview.")
    raw = Path(artifact).read_bytes()
    approval = json.loads(Path(handoff).read_text())
    if (approval["sha256"] != hashlib.sha256(raw).hexdigest() or not approval["approvedBy"].strip()
            or not approval["modelVersion"].strip()
            or approval["medicationPolicy"] != "complete-classified-hours-0-8"
            or approval["missingPolicy"] != "exported-medians"
            or approval["window"] != "serum-glucose-below-4.0-mmol/L-hours-0-72"
            or approval["measurementUnits"] != {k: v[1] for k, v in MEASUREMENTS.items()} | {"lab_glur": "mmol/L"}):
        raise Unavailable("The handoff does not confirm artifact identity, endpoint, units, or preprocessing policies.")
    bundle = json.loads(raw)
    validate_bundle(bundle)
    sex_codes = approval["sexCodes"]
    vectors = approval["syntheticVectors"]
    if (not isinstance(sex_codes, dict) or len(sex_codes) != 2
            or any(type(code) is not int for code in sex_codes.values())
            or set(sex_codes.values()) != {0, 1} or len(vectors) < 2):
        raise Unavailable("The handoff needs confirmed binary sex encoding and synthetic parity vectors.")
    for vector in vectors:
        actual, _ = score(bundle, **vector["inputs"])
        if not number(vector["probability"]) or not math.isclose(actual, vector["probability"], abs_tol=1e-8, rel_tol=0):
            raise Unavailable("Approved synthetic parity check failed. Live scoring is unavailable.")
    patient = intake["patient"]
    meds = intake["hospitalMedications"]
    if not intake["medicationWindowComplete"] or meds is None or any(m.get("drugClass") not in CLASSES for m in meds):
        raise Unavailable("Confirm the complete 0–8 hour administration record and classify every entry before live scoring.")
    if patient["sex"] not in sex_codes and patient["sex"]:
        raise Unavailable("The entered sex is not in the approved model encoding.")
    measurements = {m["name"]: m for m in patient["labs"] + patient["vitals"]}
    values = {"lab_glur": intake["glucose"]}
    for key, (name, unit) in MEASUREMENTS.items():
        measurement = measurements.get(name)
        if not measurement or not measurement["value"].strip():
            continue
        if measurement["unit"] != unit:
            raise Unavailable("A measurement has units outside the approved model mapping.")
        try:
            entered = measurement["value"].strip()
            if key == "vital_sbpsystolic":
                if not re.fullmatch(r"[0-9]+/[0-9]+", entered):
                    raise ValueError
                entered = entered.split("/")[0]
            if not re.fullmatch(r"[+-]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?", entered):
                raise ValueError
            value = float(entered.replace(",", ""))
        except ValueError:
            raise Unavailable("A mapped measurement is not numeric.") from None
        if not number(value):
            raise Unavailable("A mapped measurement is not finite.")
        if key not in bundle["features"]:
            continue
        if key not in bundle["qmap"]:
            raise Unavailable("The export is missing a required quantile mapping.")
        values[key] = value
    if values["lab_glur"] is not None and "lab_glur" not in bundle["qmap"]:
        raise Unavailable("The export is missing the glucose quantile mapping.")
    flags = {key: int(any(m["drugClass"] == key for m in meds)) for key in ("insulin", "sulfonylurea")}
    probability, missing = score(bundle, values, patient["age"], sex_codes.get(patient["sex"]), flags)
    return {"probability": probability, "mode": "live", "source": approval["modelVersion"],
            "missingInputs": missing, "citations": [],
            "assumptions": ["Approved quantile mapping and median imputation. Listed missing features were imputed.",
                            "Medication flags use the complete, clinician-classified hospital record for hours 0–8."]}
