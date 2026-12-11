"""JSON-lines entry point for the Doctor workflow, plus a local index command."""
import json
import os
import sys
import time

from guidelines import build_index, retrieve
from model import Unavailable, live_prediction, number
from review import live_proposal, offline_proposal, review


def bounded_text(value, limit=4000):
    return isinstance(value, str) and len(value) <= limit


def optional_number(value, low, high):
    return value is None or (number(value) and low <= value <= high)


def require(condition):
    if not condition:
        raise ValueError("Invalid intake field.")


def validate(intake):
    try:
        patient = intake["patient"]
        require(isinstance(intake["medicationWindowComplete"], bool))
        require(bounded_text(intake["note"], 8000) and optional_number(intake["glucose"], 0.01, 1000))
        require(all(bounded_text(patient[field], 180) for field in ("name", "sex", "diagnosis")))
        require(optional_number(patient["age"], 0, 130))
        require(isinstance(patient["history"], list) and len(patient["history"]) <= 30)
        require(all(bounded_text(value, 240) for value in patient["history"]))
        names = []
        for group in ("labs", "vitals"):
            require(isinstance(patient[group], list) and len(patient[group]) <= 40)
            for measurement in patient[group]:
                require(all(bounded_text(measurement[field], 120) for field in ("name", "value", "unit", "source")))
                names.append(measurement["name"])
        require(len(names) == len(set(names)))
        hospital = intake["hospitalMedications"]
        require(hospital is not None or not intake["medicationWindowComplete"])
        require(isinstance(patient["homeMedications"], list))
        for medicines, expected in ((patient["homeMedications"], "reported"), (hospital, "administered")):
            if medicines is None:
                continue
            require(isinstance(medicines, list) and len(medicines) <= 40)
            for med in medicines:
                require(bounded_text(med["name"], 120) and med["name"].strip())
                require(med["status"] == expected)
                require(all(med[field] is None or bounded_text(med[field], 120) for field in ("dose", "schedule")))
                if expected == "administered":
                    require(med.get("hour") is not None and optional_number(med["hour"], 0, 8))
        require(intake["note"].strip() or intake["glucose"] is not None or patient["diagnosis"].strip())
    except (ValueError, KeyError, TypeError, OverflowError):
        raise Unavailable("Check intake fields, medication names, and administration hours (0–8).") from None


def cohere_client():
    import cohere

    key = os.environ.get("CO_API_KEY")
    if not key:
        raise Unavailable("CO_API_KEY is missing from the local server environment.")
    return cohere.ClientV2(api_key=key, timeout=18, max_retries=0)


def retry(method, **kwargs):
    from cohere.core.api_error import ApiError

    for attempt in range(2):
        try:
            return method(**kwargs)
        except ApiError as error:
            if not attempt and error.status_code in (429, 422, 500, 502, 503, 504):
                time.sleep(1)
                continue
            if error.status_code == 429:
                raise Unavailable("Cohere rate limit reached. Try again shortly.") from None
            raise


def demo_prediction(intake):
    missing = []
    if not intake["medicationWindowComplete"]:
        missing.append("Confirmed medication administrations, hours 0–8")
    if intake["glucose"] is None:
        missing.append("Admission glucose (mmol/L)")
    if intake["patient"]["age"] is None:
        missing.append("Age")
    if not intake["patient"]["sex"]:
        missing.append("Sex")
    return {"probability": 0.24, "mode": "demo", "source": "Offline demo · fixed illustrative probability",
            "missingInputs": missing, "assumptions": ["This value is independent of the intake."], "citations": []}


def emit(**event):
    print(json.dumps(event, allow_nan=False, ensure_ascii=True), flush=True)


def run(intake, mode):
    offline = mode == "demo"
    stage = "intake"
    try:
        emit(stage=stage)
        validate(intake)
        stage = "model"
        emit(stage=stage)
        prediction = demo_prediction(intake) if offline else live_prediction(intake)
        emit(prediction=prediction)
        stage = "retrieval"
        emit(stage=stage)
        client = None if offline else cohere_client()
        evidence = retrieve(intake, client, retry)
        emit(evidence=evidence)
        stage = "reasoning"
        emit(stage=stage)
        candidates = offline_proposal(intake, evidence) if offline else live_proposal(client, retry, intake, prediction, evidence)
        emit(report=review(intake, evidence, candidates))
        emit(stage="review")
    except Unavailable as error:
        emit(error=str(error))
    except Exception:
        # Avoid exception strings, which can contain API request data or file paths.
        errors = {
            "intake": "Intake validation was unavailable.",
            "model": "Live model unavailable. Check the approved JSON, handoff, parity vectors, and NumPy setup.",
            "retrieval": "Guideline retrieval unavailable. Check the index, Cohere credentials, and configured model IDs.",
            "reasoning": "Cohere did not return a valid proposal. The assessment and retrieved evidence remain available.",
        }
        emit(error=errors[stage])


def main():
    if sys.argv[1:] == ["index"]:
        try:
            build_index(cohere_client(), retry)
        except Exception:
            print("Index build failed. Check Cohere credentials, SDK setup, model configuration, and index path.", file=sys.stderr)
            return 1
        print("Guideline index ready.")
        return 0
    if sys.argv[1:] not in (["demo"], ["live"]):
        return 2
    try:
        intake = json.load(sys.stdin)
    except (ValueError, RecursionError):
        emit(error="Invalid intake JSON.")
        return 1
    run(intake, sys.argv[1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
