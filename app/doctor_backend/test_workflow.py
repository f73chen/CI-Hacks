"""Fictional-only checks for prediction, evidence filtering, and review."""
import io
import json
import math
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

from guidelines import build_index, contextual_passages, retrieve
from model import live_prediction, score, validate_bundle
from review import ADJUST, INSUFFICIENT, live_proposal, offline_proposal, review, valid_proposal
from workflow import run, validate

INTAKE = {"note": "Fictional case with reduced oral intake.", "glucose": 5.2,
          "hospitalMedications": None, "medicationWindowComplete": False,
          "patient": {"name": "Fictional patient", "age": 70, "sex": "Woman",
                      "diagnosis": "Synthetic admission", "history": ["Type 2 diabetes", "Kidney impairment"],
                      "homeMedications": [{"name": "Insulin glargine", "status": "reported", "dose": None, "schedule": None}],
                      "labs": [], "vitals": []}}


class WorkflowTests(unittest.TestCase):
    def test_known_topics_and_scope(self):
        evidence = {item["id"] for item in retrieve(INTAKE)}
        self.assertTrue({"dc14-risk", "dc16-monitor", "dc13-insulin"} <= evidence)
        self.assertNotIn("dc12-basal", evidence)
        self.assertNotIn("dc13-cardiorenal", evidence)
        self.assertEqual(contextual_passages({"unrelated"}), [])
        self.assertIn("dc12-basal", {p["id"] for p in contextual_passages({"type1", "insulin"})})

    def test_index_and_rerank_with_fake_cohere(self):
        import tempfile
        from pathlib import Path

        calls = []

        def call(method, **kwargs):
            calls.append((method, kwargs))
            if method == "rerank":
                return SimpleNamespace(results=[SimpleNamespace(index=0)])
            return SimpleNamespace(embeddings=SimpleNamespace(float_=[[1.0, 2.0]] * len(kwargs["inputs"])))

        client = SimpleNamespace(embed="embed", rerank="rerank")
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            "os.environ", {"DOCTOR_GUIDELINE_INDEX": str(Path(tmp) / "index.json")}
        ):
            build_index(client, call)
            self.assertEqual(len(retrieve(INTAKE, client, call)), 1)
            self.assertEqual(len(retrieve(INTAKE, client, call)), 1)
            self.assertEqual([k["input_type"] for m, k in calls if m == "embed"],
                             ["search_document", "search_query", "search_query"])
            with patch.dict("os.environ", {"COHERE_EMBED_MODEL": "different"}):
                with self.assertRaisesRegex(ValueError, "stale"):
                    retrieve(INTAKE, client, call)

    def test_unsupported_and_conflicting_proposals_are_withheld(self):
        evidence = retrieve(INTAKE)
        draft = offline_proposal(INTAKE, evidence)
        self.assertTrue(valid_proposal({"items": draft}))
        self.assertEqual(review(INTAKE, evidence, draft)["items"][0]["action"], ADJUST)
        for supplied_evidence, supplied_draft in [
            ([], draft),
            (evidence, draft * 2),
            (evidence, [{**draft[0], "sources": ["invented"]}]),
            (evidence, [{**draft[0], "excerpt": "Different meaning"}]),
            (evidence, [{**draft[0], "medication": "Undocumented drug"}]),
            (evidence, [{**draft[0], "action": "continue"}]),
        ]:
            with self.subTest(supplied_draft=supplied_draft):
                self.assertEqual(review(INTAKE, supplied_evidence, supplied_draft)["items"][0]["action"], INSUFFICIENT)
        conflicting = {**INTAKE, "patient": {**INTAKE["patient"], "history": ["Type 1 diabetes", "Type 2 diabetes"]}}
        self.assertEqual(review(conflicting, retrieve(conflicting), draft)["items"][0]["action"], INSUFFICIENT)

    def test_unknown_and_invalid_hospital_medications(self):
        validate(INTAKE)
        with self.assertRaisesRegex(ValueError, "Check intake"):
            validate({**INTAKE, "medicationWindowComplete": True})
        home = INTAKE["patient"]["homeMedications"][0]
        with self.assertRaisesRegex(ValueError, "administration hours"):
            validate({**INTAKE, "hospitalMedications": [{**home, "status": "administered", "hour": 9}]})

    def test_reference_math_with_fictional_bundle(self):
        from model import FEATURES, MEASUREMENTS

        features = sorted(FEATURES - (set(MEASUREMENTS) - {"lab_cr", "lab_alb"}))
        size = len(features)
        bundle = {"features": features, "impute_median": [0] * size, "scale_mean": [0] * size,
                  "scale_sd": [1] * size, "coef": [0.5 if k == "lab_glur" else 0 for k in features],
                  "intercept": -1, "platt": [2, 0.75], "glur_low_scaled": 1,
                  "qmap": {"lab_glur": {"raw": [4, 6], "scaled": [1, 3]}}}
        validate_bundle(bundle)
        p, missing = score(bundle, {"lab_glur": 5}, 70, 0, {"insulin": 0, "sulfonylurea": 0})
        self.assertAlmostEqual(p, 1 / (1 + math.exp(-0.75)))
        self.assertIn("lab_cr", missing)
        self.assertNotIn("med_insulin", missing)

    def test_partial_failures_preserve_probability(self):
        expected = {"probability": 0.12345678, "mode": "live"}
        for failing_step in ("retrieve", "live_proposal"):
            with self.subTest(step=failing_step), patch("workflow.live_prediction", return_value=expected), patch(
                "workflow.cohere_client", return_value=object()
            ), patch("workflow.retrieve", return_value=retrieve(INTAKE)), patch(
                "workflow." + failing_step, side_effect=ValueError("private failure detail")
            ):
                output = io.StringIO()
                with redirect_stdout(output):
                    run(INTAKE, "live")
                events = [json.loads(line) for line in output.getvalue().splitlines()]
                self.assertIn({"prediction": expected}, events)
                self.assertIn("error", events[-1])
                self.assertNotIn("private failure detail", output.getvalue())

    def test_live_gate_refuses_joblib(self):
        with patch.dict("os.environ", {"EXPORTED_MODEL_PATH": "bedside_model.joblib", "DOCTOR_MODEL_HANDOFF": "handoff.json"}):
            with self.assertRaisesRegex(ValueError, "owner-approved bedside JSON"):
                live_prediction(INTAKE)

    def test_live_proposal_keeps_score_and_validates_structured_output(self):
        fetched = retrieve(INTAKE)
        draft = offline_proposal(INTAKE, fetched)
        client = SimpleNamespace(chat=object())
        prediction = {"probability": 0.12345678}

        def reply(method, **kwargs):
            self.assertIs(method, client.chat)
            self.assertEqual(kwargs["response_format"]["type"], "json_object")
            payload = json.loads(kwargs["messages"][1]["content"])
            self.assertEqual(payload["prediction"], prediction)
            self.assertNotIn("name", payload["intake"]["patient"])
            return SimpleNamespace(finish_reason="COMPLETE", message=SimpleNamespace(content=[
                SimpleNamespace(type="thinking"),
                SimpleNamespace(type="text", text=json.dumps({"items": draft}))
            ]))

        items = live_proposal(client, reply, INTAKE, prediction, fetched)
        self.assertEqual(review(INTAKE, fetched, items)["items"][0]["action"], ADJUST)
        self.assertFalse(valid_proposal({"items": draft, "probability": 0.9}))

    def test_offline_runs_without_live_calls(self):
        output = io.StringIO()
        with patch("workflow.cohere_client", side_effect=AssertionError), redirect_stdout(output):
            run(INTAKE, "demo")
        events = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(events[-1], {"stage": "review"})
        self.assertIn("Offline demo", events[2]["prediction"]["source"])


if __name__ == "__main__":
    unittest.main()
