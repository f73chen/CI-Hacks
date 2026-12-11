"""The bodies of the four endpoints in the hand-off pack's server.py, one per build step.

    extract(body)   step 1: Cohere reads the note, code checks it (extract.py)
    predict(body)   step 2: the bedside model (predict.py)
    decide(body)    step 3: the rule table (rules.py)
    explain         step 4: guideline search. It lives in the pack's server.py, next to rag/

Each returns the shape the mock-up already reads, as in the pack's fixtures/. Nothing here
decides anything: it calls the backend function and lays the result out for the screen.
"""
from extract import extract_note_with_meta
from model import Unavailable
from predict import predict as predict_risk
from rules import decide_meds
from summary import headline, patient

SEX_LETTER = {"female": "F", "male": "M", None: None}  # the mock-up's inputs use one letter
SEX_WORD = {letter: word for word, letter in SEX_LETTER.items()}
MEDICINE_FIELDS = ("key", "drug", "cls", "home_dose", "daily_mg")


def extract(body):
    """{"note": str} -> {patient, headline, inputs, home_meds, facts}, as in fixtures/extract.json."""
    result, meta = extract_note_with_meta(body.get("note") if isinstance(body, dict) else None)
    sex, about = result["inputs"]["sex"], meta["about"]
    return {
        "patient": patient(result, about),
        "headline": headline(result["facts"], sex, about["usual_meds_continued"] is True),
        "inputs": {**result["inputs"], "sex": SEX_LETTER[sex]},
        "home_meds": [{name: med[name] for name in MEDICINE_FIELDS if name in med} for med in result["home_meds"]],
        "facts": result["facts"],
    }


def predict(body):
    """{"inputs": {...}} -> the risk block, as in fixtures/risk.json, with her real numbers."""
    inputs = body.get("inputs") if isinstance(body, dict) else None
    if not isinstance(inputs, dict) or inputs.get("sex") not in SEX_WORD:
        raise Unavailable("The risk model needs the inputs read from the note.")
    return predict_risk({**inputs, "sex": SEX_WORD[inputs["sex"]]})


def decide(body):
    """{"home_meds": [...], "facts": {...}, "answers": {...}} -> the list mockup/logic.js decideMeds returns."""
    try:
        return decide_meds(body["home_meds"], body["facts"], body.get("answers"))
    except (KeyError, TypeError, AttributeError):
        raise Unavailable("The rules need the medicines and facts read from the note.") from None
