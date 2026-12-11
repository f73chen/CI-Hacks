"""The patient line and the one-sentence headline at the top of the doctor's page.

Fixed sentences filled in from what the reader has already checked against the note
(extract.py). No model writes them. Shapes: `patient` and `headline` in the pack's
fixtures/extract.json.
"""
import re

from config import ADMISSION_BED
from confirm import PRONOUNS


def patient(result, about):
    """Who the plan is for. `about` is the name and admission diagnosis, in the note's own words."""
    facts, name = result["facts"], about["name"] or "Patient"
    parts = []
    diagnosis = (about["admission_diagnosis"] or "").rstrip(". ")
    if diagnosis:
        parts.append(diagnosis[0].upper() + diagnosis[1:])
    if facts["aki"] and "kidney" not in diagnosis.lower():
        parts.append("Acute kidney injury")
    if facts["diabetes_type"]:
        parts.append(f"Type {facts['diabetes_type']} diabetes")
    return {"id": re.sub(r"[^a-z0-9]", "", name.lower().split()[-1]) or "patient", "name": name,
            "age": result["inputs"]["age"], "bed": ADMISSION_BED,
            "summary": "".join(part + ". " for part in parts).strip()}


def headline(facts, sex, doses_unchanged):
    """What changed, against what did not. `doses_unchanged`: the note says the usual medicines continued."""
    their, they_are, _ = PRONOUNS[sex]
    changed = [text for known, text in ((facts["aki"], f"{their} kidneys are worse"),
                                        (facts["eating_less"], f"{they_are} eating less")) if known]
    if not changed:
        return f"The note does not say {their} kidneys are worse or that {they_are} eating less."
    sentence = " and ".join(changed)
    return sentence[0].upper() + sentence[1:] + (
        f", but {their} diabetes doses have not changed." if doses_unchanged else ".")
