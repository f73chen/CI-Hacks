"""build_plan(note_text): the unsigned plan that every view reads (issue D2).

    python doctor_backend/plan.py            # Mrs. Gupta's plan
    python doctor_backend/plan.py --save     # and rewrite fixtures/gupta_plan.json

Built so far: patient, risk, facts and testing. `medicines` stays empty until decide_meds()
(step 3) and explain() (step 4) land. The fields are the plan contract in the issue pack's
AGENTS.md. Do not rename them here.
"""
import json
import sys

from config import EXTRA_CHECK_TIMES, MAX_EXTRA_CHECKS_PER_NIGHT
from extract import GUPTA_NOTE, HERE, extract_note, note_key
from model import Unavailable
from predict import predict

GUPTA_PLAN = HERE / "fixtures" / "gupta_plan.json"
# The note does not carry a name or a bed, and the contract's extract_note() does not return
# them. Until the app has a patient list, the organizers' demo note is the one known patient.
GUPTA = {"id": "gupta", "name": "Mrs. Gupta", "bed": "4"}


def patient_for(note_text, extraction):
    key = note_key(note_text)
    known = GUPTA if key == note_key(GUPTA_NOTE.read_text(encoding="utf-8")) else {"id": key, "name": "Patient", "bed": None}
    return {**known, "age": extraction["inputs"]["age"]}


def plan_from(extraction, patient):
    """What extract_note() returned, plus who the patient is -> an unsigned plan."""
    risk = predict(extraction["inputs"])
    extra = EXTRA_CHECK_TIMES[:MAX_EXTRA_CHECKS_PER_NIGHT] if risk["tier"] == "high" else []
    return {
        "patient": patient,
        "risk": risk,
        "facts": extraction["facts"],
        "medicines": [],
        "testing": {"extra_checks": list(extra), "protocol_on": True},
        "signed": {"by": None, "at": None},
        "events": [],
    }


def build_plan(note_text):
    """Admission note text -> unsigned plan."""
    extraction = extract_note(note_text)
    return plan_from(extraction, patient_for(note_text, extraction))


if __name__ == "__main__":
    try:
        plan = build_plan(GUPTA_NOTE.read_text(encoding="utf-8"))
    except Unavailable as error:
        sys.exit(str(error))
    text = json.dumps(plan, ensure_ascii=False, indent=1)
    if "--save" in sys.argv:
        GUPTA_PLAN.write_text(text + "\n", encoding="utf-8")
    print(text)
