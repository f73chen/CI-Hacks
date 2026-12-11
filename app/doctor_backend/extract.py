"""extract_note(note_text): admission note -> model inputs, home diabetes medicines and facts.

Issue C1 in the issue pack. Returns {"inputs", "home_meds", "facts"} as in the pack's AGENTS.md.
`facts.to_confirm` holds the one question the doctor must answer, with the note's own lines.

A saved result is returned at once, so the demo never waits. Other notes go to Cohere
(extract_llm.py), and everything it returns is checked here before it is used:
  * every value comes with a quote, and the quote must be in the note
  * the number must appear in its quote, and sit inside a plausible range
  * units are converted in code (inputs.py); the drug class, its rule key and the daily
    total come from lookups and arithmetic (drugs.py)
A failed check is retried once, then reported. Nothing is guessed: not in the note means None.

    python doctor_backend/extract.py                      # the Gupta note, from its saved result
    python doctor_backend/extract.py note.txt --refresh   # ask Cohere again (needs CO_API_KEY)
    python doctor_backend/extract.py --refresh --save     # and keep the answer in fixtures/

This file needs only the standard library, so a saved result loads on any Python 3.10+.
"""
import hashlib
import json
import math
import os
import re
import sys
import tempfile
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from config import COHERE_TIMEOUT_SECONDS, COHERE_UNCACHED_TIMEOUT_SECONDS
from confirm import stop_rule_question
from drugs import CLASSES, drug_class, drug_key, home_dose
from inputs import AGE_RANGE, EGFR_RANGE, INPUT_NAMES, LABELS, MEASURES, SEXES, to_model_unit, unit_key
from model import Unavailable

HERE = Path(__file__).resolve().parent
GUPTA_NOTE = HERE / "fixtures" / "gupta_note.txt"
SAVED = HERE / "fixtures" / "extractions"   # committed
CACHE = HERE / ".cache" / "extractions"     # written at run time, ignored by git
MAX_NOTE_CHARS = 20000


class Invalid(ValueError):
    """The model's answer failed a check. `.problems` says which."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


def note_key(note):
    return hashlib.sha256(" ".join(note.split()).encode()).hexdigest()[:16]


def _squash(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(text)).lower())


def _numbers(text):
    plain = re.sub(r"(?<=\d),(?=\d{3})", "", unicodedata.normalize("NFKC", str(text)))
    return [float(n) for n in re.findall(r"\d+(?:\.\d+)?", plain)]


def _is_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def normalise(raw, note):
    """Checks the model's raw answer against the note. Returns (result, details) or raises Invalid."""
    try:
        return _normalise(raw, note)
    except (KeyError, TypeError, AttributeError):
        raise Invalid(["the answer does not match the schema"]) from None


def _normalise(raw, note):
    squashed = _squash(note)
    problems, flags, quotes = [], [], {}

    def quoted(label, quote):
        if isinstance(quote, str) and quote.strip() and _squash(quote) in squashed:
            return True
        problems.append(f"{label}: the quote is not in the note")
        return False

    def number(name, item, low, high, unit=False):
        """One quoted number, in range. Returns None when the note does not give it."""
        label, value = LABELS.get(name, name), item["value"]
        if value is None:
            return None
        if not _is_number(value):
            problems.append(f"{label}: not a number")
            return None
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        if not quoted(label, item["quote"]):
            return None
        if not any(math.isclose(value, n, abs_tol=1e-9) for n in _numbers(item["quote"])):
            problems.append(f"{label}: {value} is not in its quote")
            return None
        if unit:
            written = item["as_written"]
            if isinstance(written, str) and re.search(r"[<>~≤≥]", written):
                flags.append(f"{label}: \"{written}\" is not an exact value, so it is not used")
                return None
            converted = to_model_unit(name, value, item["unit"])
            if converted is None:
                problems.append(f"{label}: unit \"{item['unit']}\" is not recognised")
                return None
            if not math.isclose(converted, value):
                flags.append(f"{label}: converted from {value} {item['unit']}")
                value = round(converted, 3)
            if item["corrected_later"] is True:
                flags.append(f"{label}: the note corrects this value; the corrected one is used")
        if not low <= value <= high:
            problems.append(f"{label}: {value} is outside the plausible range {low} to {high}")
            return None
        quotes[name] = item["quote"].strip()
        return value

    def choice(name, allowed):
        item = raw[name]
        if item["value"] is None:
            return None
        if type(item["value"]) is bool or item["value"] not in allowed:
            problems.append(f"{name}: {item['value']!r} is not one of {list(allowed)}")
            return None
        if not quoted(name, item["quote"]):
            return None
        quotes[name] = item["quote"].strip()
        return allowed[allowed.index(item["value"])]

    def flag(name):
        item = raw[name]
        if item["value"] is not None and type(item["value"]) is not bool:
            problems.append(f"{name}: not true, false or null")
            return None
        if item["value"] and not quoted(name, item["quote"]):
            return None
        if item["value"]:
            quotes[name] = item["quote"].strip()
        return item["value"]

    def phrase(name, longest):
        """A short piece of the note, copied exactly: the patient's name, the admission diagnosis."""
        value = raw[name]["value"]
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip() or len(value) > longest or _squash(value) not in squashed:
            flags.append(f"{name}: not copied from the note, so it is not used")
            return None
        return " ".join(value.split())

    inputs = {"age": number("age", raw["age"], *AGE_RANGE), "sex": choice("sex", SEXES)}
    for name, spec in MEASURES.items():
        inputs[name] = number(name, raw["measurements"][name], spec[2], spec[3], unit=True)

    home_meds = []
    if not isinstance(raw["home_medications"], list) or len(raw["home_medications"]) > 40:
        raise TypeError
    for med in raw["home_medications"]:
        drug = med["drug"]
        if not isinstance(drug, str) or not drug.strip():
            problems.append("a home medicine has no name")
            continue
        cls = drug_class(drug)
        if cls is None:
            if med["diabetes_drug"] is not True:
                continue  # not a diabetes drug
            cls = med["cls"]
            if cls not in CLASSES:
                problems.append(f"{drug}: class {cls!r} is not in the allowed list")
                continue
            flags.append(f"{drug}: class came from the model, not the lookup table")
        if not quoted(drug, med["quote"]):
            continue
        if _squash(drug) not in _squash(med["quote"]):
            problems.append(f"{drug}: the name is not in its quote")
            continue
        dose, frequency = med["dose"], med["frequency"]
        if not all(value is None or isinstance(value, str) for value in (dose, frequency)):
            raise TypeError
        if dose and not set(_numbers(dose)) <= set(_numbers(med["quote"])):
            problems.append(f"{drug}: dose \"{dose}\" is not in its quote")
            continue
        quotes[f"med:{drug}"] = med["quote"].strip()
        key = drug_key(drug, cls)
        same = sum(1 for other in home_meds if other["key"].split("#")[0] == key)
        worded, daily_mg = home_dose(dose, frequency)
        home_meds.append({"key": f"{key}#{same + 1}" if same else key, "drug": drug.strip(), "cls": cls,
                          "home_dose": worded, **({} if daily_mg is None else {"daily_mg": daily_mg}),
                          "dose": dose, "frequency": frequency})
    home_meds.sort(key=lambda med: not med["cls"].startswith("insulin"))  # insulin first, then note order

    classes = {med["cls"] for med in home_meds}
    inputs["med_insulin"] = int(bool(classes & {"insulin_basal", "insulin_other"}))
    inputs["med_sulfonylurea"] = int("sulfonylurea" in classes)
    facts = {
        "egfr": number("egfr", raw["egfr"], *EGFR_RANGE),
        "aki": flag("aki"), "eating_less": flag("eating_less"), "acutely_ill": flag("acutely_ill"),
        "heart_failure": flag("heart_failure"),
        "admission_glucose": inputs["lab_glur"],
        "diabetes_type": choice("diabetes_type", (1, 2)),
        "missing": [LABELS[name] for name in INPUT_NAMES if inputs[name] is None],
    }
    # Not part of the contract's three blocks: what the patient line and the headline are built from.
    about = {"name": phrase("name", 60), "admission_diagnosis": phrase("admission_diagnosis", 80),
             "usual_meds_continued": flag("usual_meds_continued")}
    if problems:
        raise Invalid(problems)
    facts["to_confirm"] = [stop_rule_question(facts, quotes, inputs["sex"])]
    return ({"inputs": inputs, "home_meds": home_meds, "facts": facts},
            {"quotes": quotes, "flags": flags, "about": about})


def _saved(key):
    for folder in (CACHE, SAVED):  # a newer run wins over the committed copy
        path = folder / f"{key}.json"
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    return None


def _save(folder, key, source, model, result, details):
    folder.mkdir(parents=True, exist_ok=True)
    record = {"note_key": key, "source": source, "model": model,
              "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "result": result, "details": details}
    with tempfile.NamedTemporaryFile("w", dir=folder, delete=False, encoding="utf-8") as output:
        json.dump(record, output, ensure_ascii=False, indent=1)
    os.replace(output.name, folder / f"{key}.json")
    return record


def _ask(note, limit, call):
    """Up to two tries inside `limit` seconds. Returns (result, details) or raises Unavailable."""
    deadline = time.monotonic() + limit
    reason = "Cohere did not answer in time."
    for _ in range(2):
        left = deadline - time.monotonic()
        if left < 2:
            break
        try:
            return normalise(call(note, left), note)
        except Unavailable:
            raise
        except Invalid as error:
            reason = "The note could not be read reliably: " + "; ".join(error.problems[:3]) + "."
        except TimeoutError:
            reason = f"Cohere did not answer within {round(limit)} s."
            break
        except Exception:  # never show an SDK message: it can hold request data
            reason = "Cohere did not return a usable answer."
    raise Unavailable(reason)


def extract_note_with_meta(note_text, refresh=False, call=None, save_to=None, limit=None):
    """extract_note() plus where the result came from, the quotes behind it, and any flags."""
    if not isinstance(note_text, str) or not note_text.strip():
        raise Unavailable("Paste an admission note first.")
    if len(note_text) > MAX_NOTE_CHARS:
        raise Unavailable("The note is too long for this demo.")
    started = time.monotonic()
    key = note_key(note_text)
    saved = _saved(key)
    fallback = None
    if saved is None or refresh:
        if call is None and os.environ.get("GROQ_API_KEY"):  # temporary stand-in, see extract_groq.py
            from extract_groq import MODEL, ask_groq
            call, model = ask_groq, MODEL
        elif call is None:
            from extract_llm import MODEL, ask_cohere
            call, model = ask_cohere, MODEL
        else:
            model = "test"
        limit = limit or (COHERE_TIMEOUT_SECONDS if saved else COHERE_UNCACHED_TIMEOUT_SECONDS)
        try:
            result, details = _ask(note_text, limit, call)
            try:
                _save(save_to or CACHE, key, "groq" if call.__name__ == "ask_groq" else "cohere", model, result, details)
            except OSError:
                pass  # a read-only disk, as on a hosted server: the reading is still good, just not kept
            return result, {"source": "live", "seconds": round(time.monotonic() - started, 2), **details}
        except Unavailable as error:
            if saved is None:
                raise
            fallback = str(error)
    meta = {"source": "fixture" if saved["source"] == "fixture" else "saved",
            "seconds": round(time.monotonic() - started, 2), **saved["details"]}
    if fallback:
        meta["fallback"] = fallback
    return saved["result"], meta


def extract_note(note_text):
    """Admission note text -> {"inputs": {...}, "home_meds": [...], "facts": {...}}."""
    return extract_note_with_meta(note_text)[0]


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    text = Path(args[0] if args else GUPTA_NOTE).read_text(encoding="utf-8")
    try:
        keep = "--save" in sys.argv  # a run to keep waits the full time instead of falling back at 20 s
        answer, about = extract_note_with_meta(text, refresh="--refresh" in sys.argv, save_to=SAVED if keep else None,
                                               limit=COHERE_UNCACHED_TIMEOUT_SECONDS if keep else None)
    except Unavailable as error:
        sys.exit(str(error))
    print(json.dumps({"extraction": answer, "meta": about}, ensure_ascii=False, indent=1))
