"""Checks for endpoints.py: what the pack's server.py sends the mock-up. Made-up text only. No network."""
import os
import unittest
from unittest.mock import patch

import endpoints
import extract
from model import Unavailable
from summary import headline, patient
from test_extract import NOTE, RAW, TempFolders, broken

FACTS = {"aki": None, "eating_less": None, "diabetes_type": None}


class Extract(TempFolders):
    def read(self, raw, note=NOTE):
        with patch.object(extract, "_ask", return_value=extract.normalise(raw, note)):
            return endpoints.extract({"note": note})

    def test_a_made_up_note_comes_back_in_the_screen_shape(self):
        out = self.read(RAW)
        self.assertEqual(list(out), ["patient", "headline", "inputs", "home_meds", "facts"])
        self.assertEqual(out["patient"], {"id": "example", "name": "Mr. Example", "age": 60, "bed": "4",
                                          "summary": "Type 2 diabetes."})
        self.assertEqual(out["headline"], "The note does not say his kidneys are worse or that he is eating less.")
        self.assertEqual(out["inputs"]["sex"], "M")
        self.assertEqual(out["home_meds"], [{"key": "gliclazide", "drug": "Gliclazide", "cls": "sulfonylurea",
                                             "home_dose": "80 mg twice daily (160 mg a day)", "daily_mg": 160}])
        self.assertEqual(len(out["facts"]["to_confirm"]), 1)

    def test_nothing_about_the_patient_is_invented(self):
        out = self.read(broken(name__value=None, sex__value=None, sex__quote=None, diabetes_type__value=None))
        self.assertEqual((out["patient"]["name"], out["patient"]["id"], out["patient"]["summary"]),
                         ("Patient", "patient", ""))
        self.assertIsNone(out["inputs"]["sex"])

    def test_no_note_and_no_key_say_so(self):
        for body in ({}, {"note": " "}, None, []):
            with self.assertRaises(Unavailable):
                endpoints.extract(body)
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(Unavailable) as caught:
            endpoints.extract({"note": NOTE})
        self.assertIn("CO_API_KEY", str(caught.exception))


class Sentences(unittest.TestCase):
    def test_headline_says_only_what_the_facts_support(self):
        both = {**FACTS, "aki": True, "eating_less": True}
        self.assertEqual(headline(both, "female", True),
                         "Her kidneys are worse and she is eating less, but her diabetes doses have not changed.")
        self.assertEqual(headline(both, "male", False), "His kidneys are worse and he is eating less.")
        self.assertEqual(headline({**FACTS, "eating_less": True}, None, True),
                         "They are eating less, but their diabetes doses have not changed.")
        self.assertEqual(headline({**FACTS, "aki": True, "eating_less": False}, "female", False),
                         "Her kidneys are worse.")

    def test_summary_is_the_notes_diagnosis_then_fixed_words(self):
        result = {"inputs": {"age": 81}, "facts": {**FACTS, "aki": True, "diabetes_type": 1}}
        about = {"name": "Mr. A. Sample", "admission_diagnosis": "community-acquired pneumonia."}
        self.assertEqual(patient(result, about), {
            "id": "sample", "name": "Mr. A. Sample", "age": 81, "bed": "4",
            "summary": "Community-acquired pneumonia. Acute kidney injury. Type 1 diabetes."})
        about["admission_diagnosis"] = "Acute kidney injury"
        self.assertEqual(patient(result, about)["summary"], "Acute kidney injury. Type 1 diabetes.")


if __name__ == "__main__":
    unittest.main()
