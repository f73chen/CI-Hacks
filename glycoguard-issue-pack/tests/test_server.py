"""server.py, one check per wired step. No network: the Gupta note has a saved reading.

    python -m unittest tests.test_server          (from this folder)
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import server  # noqa: E402

NOTE = (ROOT / "fixtures" / "gupta_note.txt").read_text(encoding="utf-8")
SAMPLE = json.loads((ROOT / "fixtures" / "extract.json").read_text(encoding="utf-8"))


def layout(value):
    """Keys and types all the way down, without the values."""
    if isinstance(value, dict):
        return {key: layout(item) for key, item in value.items()}
    if isinstance(value, list):
        return [layout(item) for item in value]
    return type(value).__name__


class Step1Extract(unittest.TestCase):
    def setUp(self):
        patcher = patch.dict(os.environ, {}, clear=True)  # no key: nothing here may reach Cohere
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_gupta_note_gives_the_sample_shape(self):
        out = server.extract({"note": NOTE})
        self.assertEqual(layout(out), layout(SAMPLE))
        self.assertEqual([list(part) for part in out.values() if isinstance(part, dict)],
                         [list(part) for part in SAMPLE.values() if isinstance(part, dict)])

    def test_gupta_note_gives_the_sample_values(self):
        out = server.extract({"note": NOTE})
        # The one line that differs on purpose: the summary uses the note's own admission diagnosis.
        self.assertEqual(out["patient"].pop("summary"),
                         "Acute decompensated heart failure. Acute kidney injury. Type 2 diabetes.")
        want = json.loads(json.dumps(SAMPLE))
        del want["patient"]["summary"]
        self.assertEqual(out, want)

    def test_the_two_quoted_lines_are_in_the_note(self):
        question, = server.extract({"note": NOTE})["facts"]["to_confirm"]
        self.assertEqual(question["id"], "ch16_stop_non_insulin")
        self.assertEqual(len(question["note_quotes"]), 2)
        for line in question["note_quotes"]:
            self.assertIn(line.split('"')[1], NOTE)

    def test_over_http_the_way_the_page_calls_it(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        request = urllib.request.Request(f"http://127.0.0.1:{httpd.server_port}/api/extract",
                                         data=json.dumps({"note": NOTE}).encode(),
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=5) as response:
            self.assertEqual(json.load(response)["patient"]["name"], "Mrs. Gupta")

    def test_the_page_sends_the_same_note(self):
        page = (ROOT / "mockup" / "fixtures.js").read_text(encoding="utf-8").replace("\\n", "\n")
        self.assertIn(" ".join(NOTE.split()), " ".join(page.split()))
        self.assertIn("LIVE: { extract: true, predict: true, decide: true, explain: true }",
                      (ROOT / "mockup" / "api.js").read_text(encoding="utf-8"))


class Step2Predict(unittest.TestCase):
    def test_real_numbers_in_the_sample_shape(self):
        risk = server.predict({"inputs": server.extract({"note": NOTE})["inputs"]})
        sample = json.loads((ROOT / "fixtures" / "risk.json").read_text(encoding="utf-8"))
        self.assertEqual(list(risk), list(sample))
        self.assertTrue(0 < risk["insulin_what_if"]["held"] < risk["insulin_what_if"]["continued"] < 1)
        self.assertEqual(risk["probability"], risk["insulin_what_if"]["continued"])  # she is on insulin
        self.assertEqual(risk["tier"], "high")
        self.assertEqual(len(risk["reasons"]), 3)
        self.assertTrue(all(reason["label"] for reason in risk["reasons"]))
        self.assertIn("urea", risk["imputed"])


class Step3Decide(unittest.TestCase):
    def test_without_an_index_the_dose_table_answers(self):
        x = server.extract({"note": NOTE})
        with patch.object(server, "INDEX_DIR", "/no/such/folder"):
            meds = server.decide({"home_meds": x["home_meds"], "facts": x["facts"]})
        self.assertEqual([m["action"] for m in meds], ["reduce", "reduce", "continue", "continue"])
        self.assertTrue(all(m["evidence"] and m["passages"] for m in meds))


class Step3Recommend(unittest.TestCase):
    """The AI suggestion: made-up passages, a made-up model answer, and the checks code runs on it."""
    MEDS = [{"key": "insulin_basal", "drug": "Insulin glargine", "cls": "insulin_basal", "home_dose": "16 units once daily"},
            {"key": "metformin", "drug": "Metformin", "cls": "metformin", "home_dose": "500 mg twice daily", "daily_mg": 1000},
            {"key": "linagliptin", "drug": "Linagliptin", "cls": "dpp4", "home_dose": "5 mg once daily", "daily_mg": 5}]
    FACTS = {"egfr": 19, "eating_less": True, "to_confirm": []}

    @staticmethod
    def search(query, k, where=None):
        table = where is not None and where({"drug": "metformin"})
        drug = next((d for d in ("insulin", "metformin", "linagliptin") if where and where({"drug": d})), None)
        if drug:
            words = {"insulin": '"dose reduction may be needed".', "metformin": "at most 500 mg a day.", "linagliptin": "at most 5 mg a day."}[drug]
            return [{"id": f"t-{drug}", "title": "Made up (Diabetes Canada, Chapter 13)", "section": "Table 2, kidney function and dose",
                     "url": "https://example.org/13", "text": f"Table 2. {drug}. At eGFR 15 to 19: {words}", "passage": f"{drug}: {words}", "score": 1}]
        return [{"id": "c-16", "title": "Made up (Diabetes Canada, Chapter 16)", "section": "Role of noninsulin agents",
                 "url": "https://example.org/16", "text": "Contraindications in hospital include irregular eating and renal failure.",
                 "passage": "Contraindications in hospital include irregular eating.", "score": 0.8}][:k]

    def run_with(self, answer):
        from rag.recommend import recommend
        base = server.endpoints.decide({"home_meds": self.MEDS, "facts": self.FACTS})
        asked = []
        out = recommend(base, self.MEDS, self.FACTS, self.search, "15 to 19",
                        ask=lambda system, user: (asked.append(user) or answer, "made-up-model"), cache_path=None)
        return {m["key"]: m for m in out}, asked[0]

    def test_a_cited_suggestion_is_shown_with_its_passages(self):
        meds, prompt = self.run_with({"medicines": [
            {"key": "metformin", "action": "reduce", "new_dose_mg_per_day": 500, "reason": "Her dose is above the most allowed at this kidney level.", "cites": ["t-metformin"]},
            {"key": "linagliptin", "action": "hold", "new_dose_mg_per_day": None, "reason": "She is eating irregularly.", "cites": ["c-16"]},
            {"key": "insulin_basal", "action": "reduce", "new_dose_mg_per_day": 10, "reason": "Kidney function is low.", "cites": ["t-insulin"]}]})
        self.assertIn("[t-metformin]", prompt)
        self.assertIn('"egfr": 19', prompt)
        metformin = meds["metformin"]
        self.assertEqual((metformin["action"], metformin["status"], metformin["dose_default"], metformin["by"]), ("reduce", "suggested", "500", "ai"))
        self.assertEqual(metformin["status_text"], "AI suggests: change dose.")
        self.assertEqual(metformin["passages"], [{"source": "Ch 13, Table 2", "text": "metformin: at most 500 mg a day.",
                                                  "section": "Table 2, kidney function and dose", "url": "https://example.org/13"}])
        self.assertEqual((meds["linagliptin"]["action"], meds["linagliptin"]["passages"][0]["source"]), ("hold", "Ch 16"))
        self.assertEqual(meds["linagliptin"]["caution"], "Check this one: the kidney-dose table (Ch 13, Table 2) says continue.")   # the AI and the table differ
        insulin = meds["insulin_basal"]
        self.assertEqual((insulin["action"], insulin["dose_default"], insulin["status_text"]), ("reduce", None, "AI suggests: change dose. You set the dose."))
        self.assertFalse(insulin["options"]["hold"])

    def test_what_the_checks_refuse(self):
        meds, _ = self.run_with({"medicines": [
            {"key": "metformin", "action": "reduce", "new_dose_mg_per_day": 250, "reason": "x", "cites": ["t-metformin"]},   # 250 is in no passage
            {"key": "linagliptin", "action": "hold", "reason": "x", "cites": ["t-metformin", "made-up-id"]},                 # cites nothing of its own
            {"key": "insulin_basal", "action": "hold", "reason": "x", "cites": ["t-insulin"]}]})                             # never Hold for an insulin
        self.assertEqual((meds["metformin"]["action"], meds["metformin"]["dose_default"]), ("reduce", None))
        self.assertEqual(meds["metformin"]["status_text"], "AI suggests: change dose. You set the dose.")
        for key in ("linagliptin", "insulin_basal"):
            self.assertEqual((meds[key]["action"], meds[key]["status"], meds[key]["passages"]), (None, "doctor_choice", []))
            self.assertIn("No guideline support found", meds[key]["status_text"])
        meds, _ = self.run_with({"medicines": [{"key": "metformin", "action": "start sitagliptin", "cites": ["t-metformin"]}]})
        self.assertTrue(all(m["action"] is None for m in meds.values()))        # an unknown action, or no answer for a medicine

    def test_a_failed_model_call_falls_back_to_the_dose_table(self):
        x = server.extract({"note": NOTE})
        with tempfile.TemporaryDirectory() as folder:
            open(os.path.join(folder, "chunks.json"), "w").write("[]")
            with patch.object(server, "INDEX_DIR", folder), patch("rag.recommend.recommend", side_effect=RuntimeError("no key")):
                meds = server.decide({"home_meds": x["home_meds"], "facts": x["facts"]})
        self.assertEqual([m["action"] for m in meds], ["reduce", "reduce", "continue", "continue"])
        self.assertTrue(all("by" not in m for m in meds))


class Step4Explain(unittest.TestCase):
    """Made-up guideline text and the offline stand-in for Cohere (RAG_FAKE)."""
    TABLE_CELL = {"source": "Ch 13, Table 2", "text": "a cell", "section": "Table 2", "url": "https://example.org/t2"}
    RULE = {"source": "Ch 16", "text": "the rule's own words", "search": "basal insulin should not be withheld in hospital"}

    def setUp(self):
        for patcher in (patch.dict(os.environ, {"RAG_FAKE": "1"}), patch.object(server, "_places", {})):
            patcher.start()
            self.addCleanup(patcher.stop)
        os.environ.pop("GROQ_API_KEY", None)  # inside the patch above, so it comes back afterwards

    def groq_says(self, answer):
        """Stands in for Groq's HTTPS answer. No request leaves the machine."""
        reply = MagicMock()
        reply.__enter__.return_value.read.return_value = json.dumps(
            {"choices": [{"message": {"content": json.dumps(answer)}}]}).encode()
        return patch("urllib.request.urlopen", return_value=reply)

    def test_with_a_groq_key_groq_picks_among_the_word_matched_passages(self):
        self.index(("Part A", "Basal insulin should not be withheld in hospital, said loosely."),
                   ("Part B", "In hospital basal insulin is continued and should not be withheld."))
        os.environ["GROQ_API_KEY"] = "made-up"
        with self.groq_says({"scores": [{"index": 1, "score": 0.9}, {"index": 0, "score": 0.4}, {"index": 7, "score": 1}]}) as sent:
            sections = {self.explain(self.RULE)[0]["section"] for _ in range(2)}
        self.assertEqual(sections, {"Part A", "Part B"} - {self.word_match_choice()})  # Groq's pick, not word matching's
        self.assertEqual(sent.call_count, 1)                                            # looked up once, then remembered
        body = json.loads(sent.call_args[0][0].data)
        self.assertIn(self.RULE["search"], body["messages"][1]["content"])

    def word_match_choice(self):
        with patch.object(server, "_places", {}), patch.dict(os.environ):
            os.environ.pop("GROQ_API_KEY", None)
            return self.explain(self.RULE)[0]["section"]

    def test_groq_finding_nothing_means_no_support(self):
        self.index(("Part A", "Basal insulin should not be withheld in hospital."))
        os.environ["GROQ_API_KEY"] = "made-up"
        with self.groq_says({"scores": []}):
            self.assertEqual(self.explain(self.RULE)[0]["section"], server.NO_SUPPORT)

    def test_groq_failing_falls_back_to_word_matching(self):
        self.index(("Part A", "Basal insulin should not be withheld in hospital."))
        os.environ["GROQ_API_KEY"] = "made-up"
        with patch("urllib.request.urlopen", side_effect=OSError("no network")):
            self.assertEqual(self.explain(self.RULE)[0]["section"], "Part A")

    def index(self, *texts):
        try:
            from rag.backends import FakeBackend
            from rag.build_index import build
        except ImportError:
            self.skipTest("needs numpy: run with the repo's .venv")
        folder = tempfile.mkdtemp()
        build(chunks=[{"id": f"made-up-{i}", "doc": "made-up", "title": "Made-up chapter", "url": "https://example.org/ch",
                       "section": section, "text": text} for i, (section, text) in enumerate(texts)],
              backend=FakeBackend(), index_dir=folder)
        patcher = patch.object(server, "INDEX_DIR", folder)
        patcher.start()
        self.addCleanup(patcher.stop)

    def explain(self, *passages):
        return server.explain({"medicine": {"passages": list(passages)}, "facts": {}})

    def test_before_the_index_is_built_nothing_changes(self):
        with patch.object(server, "INDEX_DIR", "/no/such/folder"):
            self.assertEqual(self.explain(self.TABLE_CELL, self.RULE), [self.TABLE_CELL, self.RULE])

    def test_a_rule_gets_its_part_of_the_chapter_and_a_link(self):
        self.index(("Insulin in hospital", "This made-up line says basal insulin should not be withheld in hospital."),
                   ("Something else", "This made-up line is about discharge planning and follow-up visits."))
        cell, rule = self.explain(self.TABLE_CELL, self.RULE)
        self.assertEqual(cell, self.TABLE_CELL)  # a table cell keeps its own place
        self.assertEqual(rule["section"], "Insulin in hospital")
        self.assertTrue(rule["url"].startswith("https://example.org/ch#:~:text=This%20made%2Dup%20line"), rule["url"])  # opens at the passage
        self.assertEqual((rule["source"], rule["text"]), (self.RULE["source"], self.RULE["text"]))

    def test_nothing_found_says_no_support(self):
        self.index(("Something else", "This made-up line is about discharge planning and follow-up visits."))
        rule, = self.explain(self.RULE)
        self.assertEqual((rule["section"], rule["url"]), (server.NO_SUPPORT, None))

    def test_a_failed_search_leaves_the_passage_alone(self):
        self.index(("Insulin in hospital", "This made-up line says basal insulin should not be withheld in hospital."))
        with patch("rag.cite.cite", side_effect=RuntimeError("no key")), patch("sys.stderr"):
            self.assertEqual(self.explain(self.RULE), [self.RULE])


class SharedStore(unittest.TestCase):
    """Issue D3: one state for every screen, read and changed over HTTP."""

    def setUp(self):
        patcher = patch.object(server, "_store", {"version": 0, "state": {}})
        patcher.start()
        self.addCleanup(patcher.stop)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        self.base = f"http://127.0.0.1:{httpd.server_port}"

    def call(self, path, body=None):
        request = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            return {"status": error.code, **json.load(error)}

    DOCTOR_STATE = {
        "extract": {"patient": {"id": "gupta", "name": "Mrs. Gupta", "bed": "4", "age": 72, "summary": "made up"},
                    "inputs": {"lab_glur": 4.3},
                    "facts": {"egfr": 19, "eating_less": True, "admission_glucose": 4.3, "aki": True}},
        "risk": {"probability": 0.0588, "tier": "high", "reasons": [{"label": "Admission glucose 4.3"}]},
        "meds": [{"key": "insulin_basal", "drug": "Insulin glargine", "cls": "insulin_basal", "home_dose": "16 units once daily",
                  "action": "reduce", "dose_unit": "units once daily", "dose_default": None},
                 {"key": "metformin", "drug": "Metformin", "cls": "metformin", "home_dose": "500 mg twice daily",
                  "action": "reduce", "dose_unit": "mg a day", "dose_default": "500"},
                 {"key": "linagliptin", "drug": "Linagliptin", "cls": "dpp4", "home_dose": "5 mg once daily",
                  "action": "continue", "dose_unit": "mg a day", "dose_default": None}],
        "picked": {"linagliptin": "hold"}, "doses": {"insulin_basal": "12"},
        "extraChecks": True, "protocolOn": True, "signedAt": None, "draft": False, "events": [], "clock": "19:40"}

    def test_no_plan_reaches_the_nurse_before_the_doctor_signs(self):
        self.call("/api/state", {"patch": self.DOCTOR_STATE})
        self.assertEqual(self.call("/api/plans")["plans"], [])

    def test_the_signed_plan_for_the_nurse_has_the_score_the_facts_and_her_events(self):
        self.call("/api/state", {"patch": self.DOCTOR_STATE})
        self.call("/api/state", {"patch": {"signedAt": "19:42", "clock": "19:45"}})
        self.call("/api/event", {"patient": "gupta", "type": "call"})
        self.call("/api/event", {"patient": "okafor", "type": "symptom", "detail": "shaky"})
        seen = self.call("/api/plans")
        (plan,) = seen["plans"]
        self.assertEqual(plan["patient"], {"id": "gupta", "name": "Mrs. Gupta", "bed": "4", "age": 72})
        self.assertEqual((plan["tier"], plan["signed"], plan["changes_pending"], plan["symptom_card"]),
                         ("high", {"at": "19:42"}, False, True))
        self.assertEqual(plan["testing"], {"extra_checks": ["23:30", "02:30"], "protocol_on": True})
        self.assertEqual([(m["drug"], m["action"], m["new_dose"]) for m in plan["medicines"]],
                         [("Insulin glargine", "reduce", "12 units once daily"), ("Metformin", "reduce", "500 mg a day"),
                          ("Linagliptin", "hold", None)])
        self.assertEqual([e["type"] for e in plan["events"]], ["call"])       # her events only
        self.assertEqual([e["patient"] for e in seen["events"]], ["gupta", "okafor"])  # everyone's, for sample patients
        self.assertEqual(plan["risk"], {"probability": 0.0588, "tier": "high"})
        self.assertEqual(plan["facts"], {"egfr": 19, "eating_less": True, "admission_glucose": 4.3})
        text = json.dumps(seen)
        for hidden in ("reasons", "inputs", "lab_glur", "aki"):
            self.assertNotIn(hidden, text)

    def test_a_routine_patient_or_an_unticked_box_gets_no_extra_checks(self):
        self.call("/api/state", {"patch": {**self.DOCTOR_STATE, "signedAt": "19:42", "extraChecks": False}})
        self.assertEqual(self.call("/api/plans")["plans"][0]["testing"]["extra_checks"], [])
        self.call("/api/state", {"patch": {"extraChecks": True, "risk": {"probability": 0.01, "tier": "routine"}}})
        self.assertEqual(self.call("/api/plans")["plans"][0]["testing"]["extra_checks"], [])

    def test_an_event_from_one_screen_is_seen_by_another(self):
        self.assertEqual(self.call("/api/state"), {"version": 0, "state": {}})
        self.call("/api/state", {"patch": {"signedAt": "19:42", "clock": "19:45", "night": False, "events": []}})
        self.call("/api/event", {"patient": "gupta", "type": "symptom", "detail": "shaky"})     # the bedside tablet
        seen = self.call("/api/state")                                                          # the nurse tablet
        self.assertEqual(seen["version"], 2)
        self.assertEqual(seen["state"]["signedAt"], "19:42")
        (event,) = seen["state"]["events"]
        self.assertEqual(len(event.pop("id")), 8)
        self.assertEqual(event, {"patient": "gupta", "type": "symptom", "detail": "shaky", "at": "03:10"})

    def test_the_server_keeps_the_demo_clock(self):
        for kind, detail in (("call", None), ("ack", None), ("reading", 3.6), ("nurse_flag", None)):
            state = self.call("/api/event", {"patient": "gupta", "type": kind, "detail": detail})["state"]
        self.assertEqual([e["at"] for e in state["events"]], ["03:10", "03:11", "03:16", "03:17"])
        self.assertEqual((state["night"], state["clock"], state["events"][2]["detail"]), (True, "03:17", "3.6"))
        self.assertEqual(server._later("23:58", 5), "00:03")

    def test_events_are_append_only(self):
        self.call("/api/event", {"patient": "gupta", "type": "call"})
        refused = self.call("/api/state", {"patch": {"events": [{"patient": "gupta", "type": "reading", "detail": "9.9"}]}})
        self.assertEqual(refused["status"], 500)
        self.assertEqual(len(self.call("/api/state")["state"]["events"]), 1)
        self.assertEqual(self.call("/api/event", {"patient": "gupta", "type": "made_up"})["status"], 500)
        self.assertEqual(self.call("/api/state", {"patch": {"events": [], "night": False}})["state"]["events"], [])  # Reset demo

    def test_nurse_actions_are_events_with_ids(self):
        for kind, detail in (("given", "insulin_given:12"), ("doctor_alert", "glucose_below_4"), ("frequency", "every:1.5")):
            state = self.call("/api/event", {"patient": "gupta", "type": kind, "detail": detail})["state"]
        self.assertEqual([(e["type"], e["detail"]) for e in state["events"]],
                         [("given", "insulin_given:12"), ("doctor_alert", "glucose_below_4"), ("frequency", "every:1.5")])
        self.assertEqual(len({e["id"] for e in state["events"]}), 3)
        self.assertEqual([e["at"] for e in state["events"]], ["19:41", "19:42", "19:42"])  # a frequency change takes no time

    def test_a_symptom_report_carries_the_patients_report_as_an_object(self):
        report = {"id": "r1", "time": "2026-12-11T03:02:00Z", "reporter": "family", "tapped": ["trembling", "sweating"],
                  "text": None, "matched": [], "other": [], "ateLastMeal": "some", "ai": "done"}
        state = self.call("/api/event", {"patient": "gupta", "type": "symptom_report", "detail": report})["state"]
        self.assertEqual(state["events"][0]["detail"], report)
        self.assertEqual((state["night"], state["clock"]), (True, "03:10"))              # a report starts the night
        self.assertEqual(self.call("/api/event", {"patient": "gupta", "type": "symptom_report", "detail": "shaky"})["status"], 500)
        self.assertEqual(self.call("/api/plans")["events"][0]["detail"]["tapped"], ["trembling", "sweating"])

    def test_the_demo_tool_places_an_event_in_time_without_moving_the_clock(self):
        self.call("/api/state", {"patch": {"clock": "22:00"}})
        placed = self.call("/api/event", {"patient": "adeyemi", "type": "reading", "detail": "3.6", "at": "02:15"})["state"]
        self.assertEqual((placed["events"][0]["at"], placed["clock"]), ("02:15", "22:00"))
        stamped = self.call("/api/event", {"patient": "adeyemi", "type": "reading", "detail": "5.1", "at": "25:99"})["state"]
        self.assertEqual((stamped["events"][1]["at"], stamped["clock"]), ("22:05", "22:05"))  # a bad time is ignored

    def test_an_amend_corrects_an_event_without_rewriting_it(self):
        original = self.call("/api/event", {"patient": "gupta", "type": "reading", "detail": "3.6"})["state"]["events"][0]
        self.assertEqual(self.call("/api/event", {"patient": "gupta", "type": "amend", "detail": {"id": "nope", "at": "03:00"}})["status"], 500)
        self.assertEqual(self.call("/api/event", {"patient": "gupta", "type": "amend", "detail": {"at": "03:00"}})["status"], 500)
        state = self.call("/api/event", {"patient": "gupta", "type": "amend",
                                         "detail": {"id": original["id"], "at": "03:00", "detail": "3.9"}})["state"]
        self.assertEqual(state["events"][0], original)                                     # append-only
        self.assertEqual(state["events"][1]["detail"], {"id": original["id"], "at": "03:00", "detail": "3.9"})
        self.assertEqual(state["clock"], original["at"])                                   # a correction takes no time

    def test_a_patch_changes_only_what_it_names(self):
        self.call("/api/state", {"patch": {"dose": "12", "nurses": 2}})
        state = self.call("/api/state", {"patch": {"nurses": 3}})["state"]
        self.assertEqual((state["dose"], state["nurses"]), ("12", 3))


class ParsePdf(unittest.TestCase):
    """A PDF note: Cohere Parse reads the page pictures; the PDF's own text is the fallback."""

    def test_cohere_parse_reads_each_page(self):
        with patch.dict(os.environ, {"CO_API_KEY": "made-up"}):
            out = server.parse_pdf({"pages": ["a", "b"], "text": "own"}, parse_page=lambda co, image: "page " + image)
        self.assertEqual(out, {"text": "page a\n\npage b", "by": "Cohere Parse"})

    def test_without_cohere_the_pdfs_own_text_is_used(self):
        def fails(co, image):
            raise RuntimeError("no answer")
        with patch.dict(os.environ, {"CO_API_KEY": "made-up"}), patch("sys.stderr"):
            out = server.parse_pdf({"pages": ["a"], "text": " own text "}, parse_page=fails)
        self.assertEqual(out["text"], "own text")
        self.assertIn("own text", out["by"])

    def test_a_scan_with_no_answer_is_an_error_not_an_empty_note(self):
        with patch.dict(os.environ, {"CO_API_KEY": "made-up"}), patch("sys.stderr"):
            with self.assertRaises(ValueError):
                server.parse_pdf({"pages": ["a"], "text": ""}, parse_page=lambda co, image: "")


if __name__ == "__main__":
    unittest.main()
