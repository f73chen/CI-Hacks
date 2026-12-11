"""JSON-lines entry point for the plan flow (issue pack D2). The app's /api/plan route runs it.

    echo '{"note": "..."}' | python doctor_backend/plan_cli.py plan

`extract` stops after reading the note. `plan` goes on to the risk and the unsigned plan.
Later steps add medicines and guideline sources to the same plan.
"""
import json
import sys

from extract import extract_note_with_meta
from inputs import LABELS, UNITS
from model import Unavailable
from plan import plan_from, plan_patient


def emit(**event):
    print(json.dumps(event, allow_nan=False, ensure_ascii=True), flush=True)


def main():
    if sys.argv[1:] not in (["extract"], ["plan"]):
        return 2
    try:
        request = json.load(sys.stdin)
        note, refresh = request["note"], request.get("refresh") is True
    except (ValueError, KeyError, TypeError, RecursionError):
        emit(error="Invalid request.")
        return 1
    emit(stage="extract")
    try:
        extraction, meta = extract_note_with_meta(note, refresh=refresh)
    except Unavailable as error:
        emit(error=str(error))
        return 0
    except Exception:
        # No exception text: it can hold file paths or request data.
        emit(error="The note could not be read.")
        return 0
    emit(extraction=extraction, meta=meta, labels=LABELS, units=UNITS)
    if sys.argv[1] == "plan":
        emit(stage="risk")
        try:
            emit(plan=plan_from(extraction, plan_patient(extraction, meta["about"])))
        except Unavailable as error:
            emit(error=str(error))
            return 0
        except Exception:
            emit(error="The risk could not be worked out.")
            return 0
    emit(stage="done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
