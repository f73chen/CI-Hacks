"""Checks for extract_note() (issue C1). The organizers' Gupta note and made-up text only. No network."""
import copy
import io
import json
import os
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import extract
import plan_cli
from drugs import CLASSES, drug_class
from extract import Invalid, extract_note, extract_note_with_meta, normalise
from inputs import INPUT_NAMES, MEASURES
from model import FEATURES, INTERACTIONS, Unavailable

GUPTA = extract.GUPTA_NOTE.read_text(encoding="utf-8")
GUPTA_RAW = json.loads((extract.HERE / "fixtures" / "gupta_raw_extraction.json").read_text(encoding="utf-8"))

NOTE = ("Made-up note. Mr. Example is a 60-year-old man with type 2 diabetes. "
        "Glucose 180 mg/dL. Creatinine 90 µmol/L. Home: Gliclazide 80 mg BID. He is eating normally.")
NOTHING = {"value": None, "unit": None, "as_written": None, "corrected_later": False, "quote": None}
RAW = {
    "age": {"value": 60, "quote": "60-year-old man"},
    "sex": {"value": "male", "quote": "60-year-old man"},
    "diabetes_type": {"value": 2, "quote": "type 2 diabetes"},
    "egfr": {"value": None, "quote": None},
    "measurements": {**{name: NOTHING for name in MEASURES},
                     "lab_glur": {"value": 180, "unit": "mg/dL", "as_written": "180", "corrected_later": False,
                                  "quote": "Glucose 180 mg/dL"},
                     "lab_cr": {"value": 90, "unit": "µmol/L", "as_written": "90", "corrected_later": False,
                                "quote": "Creatinine 90 µmol/L"}},
    "aki": {"value": None, "quote": None},
    "eating_less": {"value": False, "quote": "He is eating normally"},
    "acutely_ill": {"value": None, "quote": None},
    "home_medications": [{"drug": "Gliclazide", "dose": "80 mg", "frequency": "BID", "diabetes_drug": True,
                          "cls": "sulfonylurea", "quote": "Gliclazide 80 mg BID"}],
}


def broken(**changes):
    raw = copy.deepcopy(RAW)
    for path, value in changes.items():
        target = raw
        *parents, last = path.split("__")
        for key in parents:
            target = target[int(key) if key.isdigit() else key]
        target[last] = value
    return raw


class TempFolders(unittest.TestCase):
    """Sends run-time saves to a temp folder, and hides the committed results unless asked."""

    def setUp(self):
        folder = Path(tempfile.mkdtemp())
        for name in ("CACHE", "SAVED"):
            patcher = patch.object(extract, name, folder / name.lower())
            patcher.start()
            self.addCleanup(patcher.stop)


class GuptaNote(unittest.TestCase):
    def test_saved_result_has_her_medicines_and_facts(self):
        with patch.dict(os.environ, {}, clear=True):  # no key: nothing here may reach Cohere
            started = time.monotonic()
            result, meta = extract_note_with_meta(GUPTA)
            self.assertLess(time.monotonic() - started, 1)
        self.assertEqual([m["cls"] for m in result["home_meds"]], ["metformin", "insulin_basal", "sglt2", "dpp4"])
        facts = result["facts"]
        self.assertEqual((facts["egfr"], facts["aki"], facts["eating_less"], facts["acutely_ill"]),
                         (19, True, True, True))
        self.assertEqual((facts["admission_glucose"], facts["diabetes_type"]), (4.3, 2))
        self.assertIn("urea", facts["missing"])
        self.assertIsNone(result["inputs"]["lab_urea"])
        self.assertEqual(set(result), {"inputs", "home_meds", "facts"})
        self.assertEqual(tuple(result["inputs"]), INPUT_NAMES)
        self.assertEqual(meta["source"], "fixture")
        self.assertEqual(extract_note(GUPTA), result)

    def test_pasting_changes_only_spacing(self):
        pasted = GUPTA.replace("\n", "\r\n") + "   \n"
        self.assertEqual(extract_note(pasted), extract_note(GUPTA))

    def test_saved_result_is_what_the_checks_give(self):
        result, details = normalise(GUPTA_RAW, GUPTA)
        saved = extract._saved(extract.note_key(GUPTA))
        self.assertEqual((saved["result"], saved["details"]), (result, details))
        self.assertEqual(details["flags"], [])


class Checks(unittest.TestCase):
    def problems(self, raw, note=NOTE):
        with self.assertRaises(Invalid) as caught:
            normalise(raw, note)
        return " | ".join(caught.exception.problems)

    def test_good_answer_converts_units_and_looks_up_the_class(self):
        result, details = normalise(RAW, NOTE)
        self.assertAlmostEqual(result["inputs"]["lab_glur"], 9.991, places=3)
        self.assertEqual(result["facts"]["admission_glucose"], result["inputs"]["lab_glur"])
        self.assertIn("glucose: converted from 180 mg/dL", details["flags"])
        self.assertEqual(result["home_meds"], [{"drug": "Gliclazide", "cls": "sulfonylurea", "dose": "80 mg",
                                                "frequency": "BID"}])
        self.assertEqual((result["inputs"]["med_insulin"], result["inputs"]["med_sulfonylurea"]), (0, 1))
        self.assertEqual(result["facts"]["eating_less"], False)
        self.assertIsNone(result["facts"]["aki"])
        self.assertIn("urea", result["facts"]["missing"])

    def test_deliberately_broken_answers_are_refused(self):
        self.assertIn("quote is not in the note", self.problems(broken(age__quote="61-year-old man")))
        self.assertIn("is not in its quote", self.problems(broken(age__value=61)))
        self.assertIn("outside the plausible range", self.problems(
            broken(measurements__lab_cr__value=9, measurements__lab_cr__quote="Creatinine 9 µmol/L"),
            NOTE.replace("Creatinine 90", "Creatinine 9")))
        self.assertIn("is not in its quote", self.problems(broken(measurements__lab_cr__value=91)))
        self.assertIn("is not recognised", self.problems(broken(measurements__lab_cr__unit="furlongs")))
        self.assertIn("is not one of", self.problems(broken(diabetes_type__value=3)))
        self.assertIn("not true, false or null", self.problems(broken(aki__value="yes")))
        self.assertIn("quote is not in the note", self.problems(broken(aki__value=True, aki__quote="kidney injury")))
        self.assertIn("dose", self.problems(broken(home_medications__0__dose="160 mg")))
        self.assertIn("does not match the schema", self.problems({"age": 60}))

    def test_a_drug_the_lookup_does_not_know(self):
        note = NOTE + " Also Newglutide 5 mg daily and Ramipril 5 mg daily."
        extra = [{"drug": "Newglutide", "dose": "5 mg", "frequency": "daily", "diabetes_drug": True,
                  "cls": "glp1", "quote": "Newglutide 5 mg daily"},
                 {"drug": "Ramipril", "dose": "5 mg", "frequency": "daily", "diabetes_drug": False,
                  "cls": None, "quote": "Ramipril 5 mg daily"}]
        result, details = normalise(broken(home_medications=RAW["home_medications"] + extra), note)
        self.assertEqual([m["drug"] for m in result["home_meds"]], ["Gliclazide", "Newglutide"])
        self.assertIn("Newglutide: class came from the model, not the lookup table", details["flags"])
        extra[0]["cls"] = "statin"
        with self.assertRaises(Invalid):
            normalise(broken(home_medications=extra), note)

    def test_inexact_value_is_left_out(self):
        note = NOTE.replace("Creatinine 90", "Creatinine <90")
        raw = broken(measurements__lab_cr={"value": 90, "unit": "µmol/L", "as_written": "<90",
                                           "corrected_later": False, "quote": "Creatinine <90 µmol/L"})
        result, details = normalise(raw, note)
        self.assertIsNone(result["inputs"]["lab_cr"])
        self.assertIn("creatinine", result["facts"]["missing"])
        self.assertTrue(any("not an exact value" in flag for flag in details["flags"]))

    def test_names_match_the_bedside_model_and_the_class_list(self):
        self.assertEqual(set(INPUT_NAMES), FEATURES - INTERACTIONS)
        self.assertEqual(drug_class("INSULIN- LANTUS (GLARGINE)"), "insulin_basal")
        self.assertEqual(drug_class("Insulin aspart"), "insulin_other")
        self.assertIsNone(drug_class("Ramipril"))
        self.assertTrue(all(drug_class(name) in CLASSES for name in ("gliclazide", "Repaglinide", "semaglutide")))


class AskingCohere(TempFolders):
    def calls(self, *answers):
        log = []

        def call(note, timeout):
            log.append(timeout)
            answer = answers[min(len(log), len(answers)) - 1]
            if isinstance(answer, Exception):
                raise answer
            return answer
        return call, log

    def test_first_good_answer_is_saved_and_reused(self):
        call, log = self.calls(RAW)
        result, meta = extract_note_with_meta(NOTE, call=call)
        self.assertEqual(meta["source"], "live")
        again, meta = extract_note_with_meta(NOTE, call=call)
        self.assertEqual((again, meta["source"], len(log)), (result, "saved", 1))

    def test_broken_answer_is_retried_once_then_reported(self):
        call, log = self.calls(broken(age__value=61))
        with self.assertRaises(Unavailable) as caught:
            extract_note_with_meta(NOTE, call=call)
        self.assertEqual(len(log), 2)
        self.assertIn("could not be read reliably", str(caught.exception))
        self.assertIsNone(extract._saved(extract.note_key(NOTE)))
        call, log = self.calls(ValueError("HTTP 500"), RAW)
        self.assertEqual(extract_note_with_meta(NOTE, call=call)[1]["source"], "live")
        self.assertEqual(len(log), 2)

    def test_slow_or_failing_cohere_falls_back_to_the_saved_result(self):
        first, _ = extract_note_with_meta(NOTE, call=self.calls(RAW)[0])
        for failure in (TimeoutError(), Unavailable("Cohere rate limit reached. Try again shortly.")):
            call, log = self.calls(failure)
            result, meta = extract_note_with_meta(NOTE, refresh=True, call=call)
            self.assertEqual((result, meta["source"], len(log)), (first, "saved", 1))
            self.assertTrue(meta["fallback"])
            self.assertLessEqual(log[0], extract.COHERE_TIMEOUT_SECONDS)

    def test_no_saved_result_and_no_key_says_so(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(Unavailable) as caught:
            extract_note_with_meta(NOTE)
        self.assertIn("CO_API_KEY", str(caught.exception))
        for bad in ("", "   ", None, "x" * (extract.MAX_NOTE_CHARS + 1)):
            with self.assertRaises(Unavailable):
                extract_note_with_meta(bad)


class CommandLine(unittest.TestCase):
    def run_cli(self, text):
        output = io.StringIO()
        with patch("sys.argv", ["plan_cli.py", "extract"]), patch("sys.stdin", io.StringIO(text)), \
                redirect_stdout(output):
            plan_cli.main()
        return [json.loads(line) for line in output.getvalue().splitlines()]

    def test_events(self):
        events = self.run_cli(json.dumps({"note": GUPTA}))
        self.assertEqual(events[0], {"stage": "extract"})
        self.assertEqual(events[1]["extraction"], extract_note(GUPTA))
        self.assertIn("lab_cr", events[1]["meta"]["quotes"])
        self.assertEqual(events[2], {"stage": "done"})
        self.assertEqual(self.run_cli("not json"), [{"error": "Invalid request."}])
        self.assertEqual(self.run_cli(json.dumps({"note": " "}))[-1], {"error": "Paste an admission note first."})


if __name__ == "__main__":
    unittest.main()
