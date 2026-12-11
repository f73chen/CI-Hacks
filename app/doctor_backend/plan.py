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
from extract import GUPTA_NOTE, HERE, extract_note_with_meta
from model import Unavailable
from predict import predict
from summary import patient as patient_from

GUPTA_PLAN = HERE / "fixtures" / "gupta_plan.json"


def plan_patient(extraction, about):
    """The contract's four patient fields. The doctor's page adds a summary line; the plan does not carry it."""
    patient = patient_from(extraction, about)
    return {name: patient[name] for name in ("id", "name", "bed", "age")}


def plan_from(extraction, patient):
    """What extract_note() returned, plus who the patient is -> an unsigned plan."""
    risk = predict(extraction["inputs"])
    extra = EXTRA_CHECK_TIMES[:MAX_EXTRA_CHECKS_PER_NIGHT] if risk["tier"] == "high" else []
    facts = extraction["facts"]
    return {
        "patient": patient,
        "risk": risk,
        # In the plan each question carries the doctor's answer; nobody has answered yet.
        "facts": {**facts, "to_confirm": [{**question, "answer": None} for question in facts["to_confirm"]]},
        "medicines": [],
        "testing": {"extra_checks": list(extra), "protocol_on": True},
        "signed": {"by": None, "at": None},
        "events": [],
    }


def build_plan(note_text):
    """Admission note text -> unsigned plan."""
    extraction, meta = extract_note_with_meta(note_text)
    return plan_from(extraction, plan_patient(extraction, meta["about"]))


if __name__ == "__main__":
    try:
        plan = build_plan(GUPTA_NOTE.read_text(encoding="utf-8"))
    except Unavailable as error:
        sys.exit(str(error))
    text = json.dumps(plan, ensure_ascii=False, indent=1)
    if "--save" in sys.argv:
        GUPTA_PLAN.write_text(text + "\n", encoding="utf-8")
    print(text)
