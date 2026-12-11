"""Fictional-only checks for the patient report, with a fake Cohere client. No network calls."""
import io
import json
import re
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import demo
import workflow
from checks import clean_matches, content_words, pick_translation, quote_in_text, same_meaning
from symptoms import IDS
from workflow import match_words, process, transcribe

WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 32


def reply(text, finish="COMPLETE"):
    return SimpleNamespace(finish_reason=finish, message=SimpleNamespace(content=[
        SimpleNamespace(type="thinking", text=None, thinking="..."), SimpleNamespace(type="text", text=text)]))


class FakeCohere:
    """Answers translate calls from a list of readings and match calls from a list of JSON replies."""

    def __init__(self, readings=(), matches=(), transcript="I feel shaky"):
        self.readings, self.matches, self.transcript = list(readings), list(matches), transcript
        self.calls = []
        self.audio = SimpleNamespace(transcriptions=SimpleNamespace(create=self.create))

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        if "response_format" in kwargs:
            item = self.matches.pop(0)
            return item if isinstance(item, SimpleNamespace) else reply(json.dumps(item))
        return reply(self.readings.pop(0))

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(text=f" {self.transcript} ")


class CatalogueTests(unittest.TestCase):
    def test_ids_match_the_typescript_list(self):
        source = (Path(__file__).resolve().parent.parent / "lib" / "symptoms.ts").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'id: "([a-z-]+)"', source), IDS)
        contract = (Path(__file__).resolve().parent.parent / "lib" / "contracts.ts").read_text(encoding="utf-8")
        union = contract.split("export type SymptomId =", 1)[1].split(";", 1)[0]
        self.assertEqual(re.findall(r'"([a-z-]+)"', union), IDS)


class CheckTests(unittest.TestCase):
    def test_quotes_must_be_in_the_text(self):
        text = "I’m not sweaty,  just a bit DIZZY."
        self.assertTrue(quote_in_text("just a bit dizzy", text))
        self.assertTrue(quote_in_text("I'm not sweaty", text))
        self.assertTrue(quote_in_text('"a bit dizzy."', text))
        self.assertFalse(quote_in_text("I am sweaty", text))
        self.assertFalse(quote_in_text("", text))
        self.assertFalse(quote_in_text(None, text))

    def test_clean_matches_drops_bad_items_and_sets_tapped(self):
        result = {"matched": [{"symptom": "trembling", "quote": "shaky"},
                              {"symptom": "trembling", "quote": "shaky"},
                              {"symptom": "fever", "quote": "shaky"},
                              {"symptom": "sweating", "quote": "drenched"},
                              {"symptom": "palpitations", "quote": "heart is racing"},
                              "junk"],
                  "other": [{"quote": "chest pain"}, {"quote": "CHEST PAIN"}, {"quote": "invented"}]}
        matched, other = clean_matches(result, "I'm shaky, my heart is racing, and I have chest pain", {"trembling"})
        self.assertEqual(matched, [{"symptom": "trembling", "quote": "shaky", "alsoTapped": True},
                                   {"symptom": "palpitations", "quote": "heart is racing", "alsoTapped": False}])
        self.assertEqual(other, [{"quote": "chest pain"}])
        with self.assertRaises(ValueError):
            clean_matches([], "text", set())

    def test_translations_agree_across_wording_but_not_negation(self):
        self.assertTrue(same_meaning("My hands are trembling and I feel anxious.",
                                     "My hands are trembling and I am feeling anxious."))
        self.assertTrue(same_meaning("I'm not sweating; I just feel a little weak.",
                                     "I am not sweating; I just feel a bit weak."))
        self.assertFalse(same_meaning("I am sweating.", "I am not sweating."))
        self.assertFalse(same_meaning("I am sweating.", "I am feeling nauseous."))
        self.assertIn("not", content_words("I haven't eaten"))

    def test_pick_translation_takes_the_agreed_reading(self):
        self.assertEqual(pick_translation(["I am feeling nauseous.", "I am sweating.", "I am sweating!"]),
                         ("I am sweating.", []))
        self.assertEqual(pick_translation(["मुझे पसीना", None, "I am sweating."]), ("I am sweating.", []))
        reading, alternatives = pick_translation(["I am sweating.", "I can't handle it.", "I feel sick."])
        self.assertEqual(reading, "I am sweating.")
        self.assertEqual(alternatives, ["I can't handle it.", "I feel sick."])
        self.assertEqual(pick_translation([None, "", "मुझे"]), (None, []))


class ProcessTests(unittest.TestCase):
    def payload(self, text, language="en", reporter=None, tapped=()):
        return {"text": text, "language": language, "reporter": reporter, "tapped": list(tapped)}

    def test_validation(self):
        for bad in ({"text": "", "language": "en", "reporter": None, "tapped": []},
                    {"text": "x" * 1001, "language": "en", "reporter": None, "tapped": []},
                    {"text": "hi", "language": "fr", "reporter": None, "tapped": []},
                    {"text": "hi", "language": "en", "reporter": "nurse", "tapped": []},
                    {"text": "hi", "language": "en", "reporter": None, "tapped": ["fever"]},
                    {"text": "hi", "language": "en", "reporter": None}, []):
            with self.assertRaises(ValueError):
                process(bad, "demo")

    def test_english_skips_translation_and_marks_taps(self):
        fake = FakeCohere(matches=[{"matched": [{"symptom": "sweating", "quote": "sweaty"}], "other": []}])
        result = process(self.payload("I feel sweaty", tapped=["sweating"]), "live", fake)
        self.assertEqual(result, {"english": "I feel sweaty", "notes": [], "other": [],
                                  "matched": [{"symptom": "sweating", "quote": "sweaty", "alsoTapped": True}]})
        self.assertEqual(len(fake.calls), 1)
        payload = json.loads(fake.calls[0]["messages"][1]["content"])
        self.assertEqual(payload["writer"], "the patient")
        self.assertNotIn("tapped", payload)

    def test_hindi_is_translated_three_times_and_flags_disagreement(self):
        fake = FakeCohere(readings=["I am sweating.", "I can't handle it.", "I feel sick."],
                          matches=[{"matched": [{"symptom": "sweating", "quote": "I am sweating"}], "other": []}])
        result = process(self.payload("mujhe pasina aa raha hai", "hi", "family"), "live", fake)
        # The three calls run in parallel, so any reading can come back first.
        readings = {"I am sweating.", "I can't handle it.", "I feel sick."}
        self.assertIn(result["english"], readings)
        self.assertEqual(len(result["notes"]), 1)
        self.assertIn("didn't agree", result["notes"][0])
        for other in readings - {result["english"]}:
            self.assertIn(other, result["notes"][0])
        self.assertEqual(sum("response_format" not in c for c in fake.calls), 3)
        match_call = next(c for c in fake.calls if "response_format" in c)
        self.assertIn("family member", json.loads(match_call["messages"][1]["content"])["writer"])

    def test_hindi_script_is_translated_even_when_sent_as_english(self):
        fake = FakeCohere(readings=["I am sweating."] * 3, matches=[{"matched": [], "other": []}])
        result = process(self.payload("मुझे पसीना आ रहा है"), "live", fake)
        self.assertEqual(result["english"], "I am sweating.")
        self.assertEqual(result["notes"], [])

    def test_matching_retries_once_then_reports_failure(self):
        from steps import Unavailable

        incomplete = reply("{", finish="MAX_TOKENS")
        fake = FakeCohere(matches=[incomplete, {"matched": "nope", "other": []}])
        with self.assertRaises(Unavailable):
            process(self.payload("I feel shaky"), "live", fake)
        self.assertEqual(len(fake.calls), 2)
        fake = FakeCohere(matches=[incomplete, {"matched": [{"symptom": "trembling", "quote": "shaky"}], "other": []}])
        self.assertEqual(process(self.payload("I feel shaky"), "live", fake)["matched"][0]["symptom"], "trembling")

    def test_offline_demo_uses_fixed_results_and_makes_no_calls(self):
        for text in (demo.TRANSCRIPT, "mujhe chakkar aa raha hai aur pasina aa raha hai.", "मुझे चक्कर आ रहा है और पसीना आ रहा है।"):
            result = process(self.payload(text, tapped=["sweating"]), "demo")
            self.assertTrue(result["matched"])
            self.assertTrue(any(m["alsoTapped"] for m in result["matched"]))
            self.assertIn("Offline demo", result["notes"][0])
        self.assertIn("error", process(self.payload("Something else"), "demo"))
        for result in demo.MESSAGES.values():
            matched, other = clean_matches(result, result["english"], set())
            self.assertEqual(len(matched), len(result["matched"]))
            self.assertEqual(len(other), len(result["other"]))


class MatchWordsTests(unittest.TestCase):
    """The quick match that ticks cards from English speech before the patient sends."""

    def payload(self, text, language="en", tapped=()):
        return {"text": text, "language": language, "reporter": "patient", "tapped": list(tapped)}

    def test_fast_match_caps_thinking_and_tries_once(self):
        from steps import FAST_THINKING, Unavailable

        fake = FakeCohere(matches=[{"matched": [{"symptom": "trembling", "quote": "shaky"},
                                                {"symptom": "sweating", "quote": "drenched"}], "other": []}])
        result = match_words(self.payload("I feel shaky and sweaty", tapped=["sweating"]), "live", fake)
        self.assertEqual(result, {"matched": [{"symptom": "trembling", "quote": "shaky", "alsoTapped": False}],
                                  "other": [], "notes": []})
        call = fake.calls[0]
        self.assertEqual(call["thinking"], {"type": "enabled", "token_budget": FAST_THINKING})
        self.assertEqual(call["request_options"], {"timeout": 8})
        fake = FakeCohere(matches=[reply("{", finish="MAX_TOKENS"), {"matched": [], "other": []}])
        with self.assertRaises(Unavailable):
            match_words(self.payload("I feel shaky"), "live", fake)
        self.assertEqual(len(fake.calls), 1)

    def test_hindi_is_refused(self):
        for payload in (self.payload("mujhe chakkar aa raha hai", "hi"), self.payload("मुझे चक्कर आ रहा है")):
            with self.assertRaises(ValueError):
                match_words(payload, "demo")

    def test_offline_demo(self):
        result = match_words(self.payload(demo.TRANSCRIPT, tapped=["sweating"]), "demo")
        self.assertEqual([(m["symptom"], m["alsoTapped"]) for m in result["matched"]],
                         [("trembling", False), ("sweating", True), ("palpitations", False)])
        self.assertIn("Offline demo", result["notes"][0])
        self.assertIn("error", match_words(self.payload("Something else"), "demo"))


class TranscribeTests(unittest.TestCase):
    def test_only_small_wav_files_are_accepted(self):
        for bad in (b"", b"OggS" + b"\x00" * 40, WAV[:8] + b"WEBM" + WAV[12:], b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 2_000_000):
            with self.assertRaises(ValueError):
                transcribe(bad, "demo")

    def test_live_and_demo(self):
        fake = FakeCohere(transcript="I feel shaky")
        self.assertEqual(transcribe(WAV, "live", fake), {"text": "I feel shaky", "notes": []})
        self.assertEqual(fake.calls[0]["language"], "en")
        self.assertEqual(fake.calls[0]["file"][0], "speech.wav")
        self.assertEqual(transcribe(WAV, "demo")["text"], demo.TRANSCRIPT)
        self.assertIn("error", transcribe(WAV, "live", FakeCohere(transcript="")))


class CommandLineTests(unittest.TestCase):
    def run_main(self, args, data):
        stdout = io.StringIO()
        stdin = SimpleNamespace(buffer=io.BytesIO(data))
        with patch("sys.argv", ["workflow.py", *args]), patch("sys.stdin", stdin), redirect_stdout(stdout):
            code = workflow.main()
        return code, json.loads(stdout.getvalue()) if stdout.getvalue() else None

    def test_main_prints_one_json_object(self):
        body = json.dumps({"text": demo.TRANSCRIPT, "language": "en", "reporter": "patient", "tapped": []})
        code, result = self.run_main(["process", "demo"], body.encode())
        self.assertEqual(code, 0)
        self.assertEqual({m["symptom"] for m in result["matched"]}, {"trembling", "sweating", "palpitations"})
        self.assertEqual(self.run_main(["process", "demo"], b"{bad json")[1],
                         {"error": "The report or recording wasn't valid."})
        self.assertEqual(self.run_main(["transcribe", "demo"], WAV)[1]["text"], demo.TRANSCRIPT)
        body = json.dumps({"text": demo.TRANSCRIPT, "language": "en", "reporter": None, "tapped": []})
        self.assertEqual(len(self.run_main(["match", "demo"], body.encode())[1]["matched"]), 3)
        self.assertEqual(self.run_main(["nope", "demo"], b""), (2, None))

    def test_live_without_a_key_explains_itself(self):
        body = json.dumps({"text": "I feel shaky", "language": "en", "reporter": None, "tapped": []}).encode()
        with patch.dict("os.environ", {"CO_API_KEY": ""}):
            self.assertEqual(self.run_main(["process", "live"], body)[1],
                             {"error": "CO_API_KEY is missing from the local server environment."})


if __name__ == "__main__":
    unittest.main()
