"""Checks for predict() (issue M2) and build_plan() (issue D2). Made-up inputs and the organizers' note."""
import io
import json
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import plan_cli
import predict as module
from config import EXTRA_CHECK_CUTOFF, EXTRA_CHECK_TIMES, WARD_AVERAGE_RISK
from extract import GUPTA_NOTE, extract_note
from inputs import INPUT_NAMES
from model import Unavailable
from plan import GUPTA_PLAN, build_plan
from predict import MODEL_PATH, predict

GUPTA = GUPTA_NOTE.read_text(encoding="utf-8")
RISK_KEYS = {"probability", "times_ward_average", "tier", "reasons", "imputed", "insulin_what_if"}
# Made up. Every input present.
FULL = {"age": 60, "sex": "male", "lab_glur": 9.5, "lab_cr": 90, "lab_urea": 6.0, "lab_alb": 38, "lab_hgb": 130,
        "lab_iwbcr": 7.5, "lab_plt": 220, "lab_na": 139, "lab_k": 4.1, "lab_cl": 103, "lab_co2": 25,
        "lab_mg": 0.85, "lab_ca": 2.3, "vital_spulse": 80, "vital_sbpsystolic": 128, "vital_srespirations": 16,
        "vital_stemperature": 36.8, "vital_so2saturation": 97, "med_insulin": 1, "med_sulfonylurea": 0}


@unittest.skipUnless(MODEL_PATH.is_file(), "models/bedside_model.json is missing: run models/joblib_to_json.py")
class WithModel(unittest.TestCase):
    def setUp(self):
        patcher = patch.dict(os.environ, {}, clear=True)  # no key, and the repo's own model file
        patcher.start()
        self.addCleanup(patcher.stop)


class Predict(WithModel):
    def test_all_inputs_present(self):
        self.assertEqual(tuple(FULL), INPUT_NAMES)
        with patch.object(module, "SEX_CODES", {"female": 0, "male": 1}):
            risk = predict(FULL)
        self.assertEqual(set(risk), RISK_KEYS)
        self.assertEqual(risk["imputed"], [])
        self.assertTrue(0 < risk["probability"] < 1)
        self.assertAlmostEqual(risk["times_ward_average"], risk["probability"] / WARD_AVERAGE_RISK, delta=0.01)
        self.assertEqual(risk["tier"], "high" if risk["probability"] >= EXTRA_CHECK_CUTOFF else "routine")
        self.assertEqual(len(risk["reasons"]), 3)
        self.assertTrue(all(r["direction"] in ("raises", "lowers") and r["label"] for r in risk["reasons"]))
        self.assertEqual(predict(FULL), predict(dict(FULL)))

    def test_one_input_missing_is_filled_and_listed(self):
        risk = predict({**FULL, "lab_urea": None})
        self.assertEqual(risk["imputed"], ["sex (coding unconfirmed)", "urea"])
        self.assertFalse(any(r["label"].startswith("Urea") for r in risk["reasons"]))
        self.assertEqual(predict({k: v for k, v in FULL.items() if k != "lab_urea"}), risk)
        self.assertEqual(predict({**FULL, "sex": None})["imputed"], ["sex"])

    def test_insulin_what_if_differs_and_matches_the_flag(self):
        on, off = predict(FULL), predict({**FULL, "med_insulin": 0})
        self.assertNotEqual(on["insulin_what_if"]["continued"], on["insulin_what_if"]["held"])
        self.assertEqual(on["insulin_what_if"], off["insulin_what_if"])
        self.assertEqual(on["probability"], on["insulin_what_if"]["continued"])
        self.assertEqual(off["probability"], off["insulin_what_if"]["held"])

    def test_same_arithmetic_as_the_existing_scorer(self):
        try:
            import numpy  # noqa: F401  model.score() needs it; predict() does not
        except ImportError:
            self.skipTest("numpy is not installed")
        from model import score
        bundle = module._bundle(str(MODEL_PATH))
        cases = [FULL, {**FULL, "lab_urea": None, "lab_alb": None}, {**FULL, "lab_glur": 3.1, "med_sulfonylurea": 1},
                 {**FULL, "lab_cr": 2400, "vital_so2saturation": 60, "med_insulin": 0}, extract_note(GUPTA)["inputs"]]
        for sex_code in (0, 1):
            with patch.object(module, "SEX_CODES", {"female": sex_code, "male": 1 - sex_code}):
                for inputs in cases:
                    values = {k: v for k, v in inputs.items() if k.startswith(("lab_", "vital_"))}
                    meds = {"insulin": inputs["med_insulin"], "sulfonylurea": inputs["med_sulfonylurea"]}
                    expected, _ = score(bundle, values, inputs["age"], module.SEX_CODES[inputs["sex"]], meds)
                    self.assertAlmostEqual(predict(inputs)["probability"], expected, places=4)
                    row = module._row(bundle, module._checked(inputs), inputs["med_insulin"])
                    exact = module._probability(bundle, module._terms(bundle, row))
                    self.assertAlmostEqual(exact, expected, delta=1e-12)

    def test_bad_inputs_and_a_missing_model_say_so(self):
        for bad in ({**FULL, "lab_cr": "234"}, {**FULL, "sex": "f"}, {**FULL, "med_insulin": True},
                    {**FULL, "age": float("nan")}, None):
            with self.assertRaises(Unavailable):
                predict(bad)
        with patch.dict(os.environ, {"EXPORTED_MODEL_PATH": "/no/such/model.json"}), self.assertRaises(Unavailable) as caught:
            predict(FULL)
        self.assertIn("missing", str(caught.exception))


class Plan(WithModel):
    def test_gupta_plan_matches_the_fixture_and_the_contract(self):
        plan = build_plan(GUPTA)
        self.assertEqual(plan, json.loads(GUPTA_PLAN.read_text(encoding="utf-8")))
        self.assertEqual(list(plan), ["patient", "risk", "facts", "medicines", "testing", "signed", "events"])
        self.assertEqual(plan["patient"], {"id": "gupta", "name": "Mrs. Gupta", "bed": "4", "age": 72})
        self.assertEqual(set(plan["risk"]), RISK_KEYS)
        self.assertGreaterEqual(len(plan["risk"]["reasons"]), 2)
        self.assertIn("urea", plan["risk"]["imputed"])
        question, = plan["facts"]["to_confirm"]
        self.assertIsNone(question.pop("answer"))  # the plan carries the doctor's answer; nobody has answered
        self.assertEqual(plan["facts"], extract_note(GUPTA)["facts"])
        self.assertEqual(plan["signed"], {"by": None, "at": None})

    def test_extra_checks_follow_the_tier(self):
        plan = build_plan(GUPTA)
        self.assertEqual(plan["testing"]["protocol_on"], True)
        expected = EXTRA_CHECK_TIMES if plan["risk"]["tier"] == "high" else []
        self.assertEqual(plan["testing"]["extra_checks"], expected)
        with patch("plan.predict", return_value={**plan["risk"], "tier": "routine"}):
            self.assertEqual(build_plan(GUPTA)["testing"]["extra_checks"], [])

    def test_cli_sends_the_reading_then_the_plan(self):
        def run(command, text):
            output = io.StringIO()
            with patch("sys.argv", ["plan_cli.py", command]), patch("sys.stdin", io.StringIO(text)), \
                    redirect_stdout(output):
                plan_cli.main()
            return [json.loads(line) for line in output.getvalue().splitlines()]

        events = run("plan", json.dumps({"note": GUPTA}))
        self.assertEqual([next(iter(e)) for e in events], ["stage", "extraction", "stage", "plan", "stage"])
        self.assertEqual(events[3]["plan"], build_plan(GUPTA))
        with patch.dict(os.environ, {"EXPORTED_MODEL_PATH": "/no/such/model.json"}):
            events = run("plan", json.dumps({"note": GUPTA}))
        self.assertIn("extraction", events[1])
        self.assertIn("missing", events[-1]["error"])


if __name__ == "__main__":
    unittest.main()
