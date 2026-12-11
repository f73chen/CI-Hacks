"""The bedside model's raw inputs: names, plain labels, units and plausible ranges.

Names match bedside_model.py and model.py. The four engineered inputs (glur_low and the
three interactions) are built inside predict(), so callers pass only these 22.

Each range is a plausibility bound that catches typing and unit mistakes. It is not a
clinical threshold. Units are compared after unit_key(), so "µmol/L" and "umol/l" match.
"""
import re
import unicodedata

# name: (plain label, unit shown, low, high, {accepted unit key: factor to the model's unit})
MEASURES = {
    "lab_glur": ("glucose", "mmol/L", 0.5, 60, {"mmol/l": 1, "mg/dl": 1 / 18.016}),
    "lab_cr": ("creatinine", "µmol/L", 10, 2500, {"umol/l": 1, "mg/dl": 88.42}),
    "lab_urea": ("urea", "mmol/L", 0.5, 100, {"mmol/l": 1}),
    "lab_alb": ("albumin", "g/L", 5, 70, {"g/l": 1, "g/dl": 10}),
    "lab_hgb": ("hemoglobin", "g/L", 20, 250, {"g/l": 1, "g/dl": 10}),
    "lab_iwbcr": ("white cells", "× 10⁹/L", 0.1, 500, {"x10^9/l": 1, "10^9/l": 1}),
    "lab_plt": ("platelets", "× 10⁹/L", 1, 2000, {"x10^9/l": 1, "10^9/l": 1}),
    "lab_na": ("sodium", "mmol/L", 90, 190, {"mmol/l": 1, "meq/l": 1}),
    "lab_k": ("potassium", "mmol/L", 1, 10, {"mmol/l": 1, "meq/l": 1}),
    "lab_cl": ("chloride", "mmol/L", 50, 150, {"mmol/l": 1, "meq/l": 1}),
    "lab_co2": ("bicarbonate", "mmol/L", 3, 60, {"mmol/l": 1, "meq/l": 1}),
    "lab_mg": ("magnesium", "mmol/L", 0.1, 5, {"mmol/l": 1, "mg/dl": 0.4114}),
    "lab_ca": ("calcium", "mmol/L", 0.5, 5, {"mmol/l": 1, "mg/dl": 0.2495}),
    "vital_spulse": ("heart rate", "/min", 20, 250, {"beats/min": 1, "bpm": 1, "/min": 1}),
    "vital_sbpsystolic": ("systolic pressure", "mmHg", 40, 300, {"mmhg": 1}),
    "vital_srespirations": ("respiratory rate", "/min", 4, 70, {"breaths/min": 1, "/min": 1}),
    "vital_stemperature": ("temperature", "°C", 25, 45, {"c": 1, "degc": 1}),
    "vital_so2saturation": ("oxygen saturation", "%", 40, 100, {"%": 1}),
}
AGE_RANGE = (18, 120)
EGFR_RANGE = (1, 200)
SEXES = ("female", "male")
MED_FLAGS = ("med_insulin", "med_sulfonylurea")
INPUT_NAMES = ("age", "sex", *MEASURES, *MED_FLAGS)
LABELS = {"age": "age", "sex": "sex", "med_insulin": "insulin", "med_sulfonylurea": "sulfonylurea",
          **{name: spec[0] for name, spec in MEASURES.items()}}
UNITS = {"age": "years", **{name: spec[1] for name, spec in MEASURES.items()}}


def unit_key(unit):
    """'× 10⁹/L' -> 'x10^9/l', 'µmol/L' -> 'umol/l', '°C' -> 'c'."""
    text = (unit or "").replace("⁹", "^9").replace("×", "x")
    text = unicodedata.normalize("NFKC", text).lower().replace("μ", "u")
    return re.sub(r"[\s°]", "", text)


def to_model_unit(name, value, unit):
    """Returns the value in the model's unit, or None when the unit is not one we convert."""
    if name == "vital_stemperature" and unit_key(unit) in ("f", "degf"):
        return (value - 32) / 1.8
    factor = MEASURES[name][4].get(unit_key(unit))
    return None if factor is None else value * factor
