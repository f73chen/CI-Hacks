"""Checks for decide_meds() (issue D1). The pack's sample data and made-up medicines only."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

import endpoints
from model import Unavailable
from rules import TABLE2, band, cell_for, decide_meds

PACK = Path(__file__).resolve().parent.parent.parent / "glycoguard-issue-pack"
SAMPLE = json.loads((PACK / "fixtures" / "extract.json").read_text(encoding="utf-8"))
MEDS, FACTS = SAMPLE["home_meds"], SAMPLE["facts"]
CASES = {"gupta": FACTS, "no note lines": {**FACTS, "to_confirm": []}, "no heart failure": {**FACTS, "heart_failure": False},
         "better kidneys": {**FACTS, "egfr": 50}, "eGFR unknown": {**FACTS, "egfr": None, "admission_glucose": None}}
OTHERS = [{"key": "gliclazide", "drug": "Gliclazide", "cls": "sulfonylurea", "home_dose": "80 mg twice daily", "daily_mg": 160},
          {"key": "sitagliptin", "drug": "Sitagliptin", "cls": "dpp4", "home_dose": "100 mg once daily", "daily_mg": 100},
          {"key": "saxagliptin", "drug": "Saxagliptin", "cls": "dpp4", "home_dose": "2.5 mg once daily", "daily_mg": 2.5},
          {"key": "acarbose", "drug": "Acarbose", "cls": "acarbose", "home_dose": "50 mg three times daily", "daily_mg": 150},
          {"key": "semaglutide", "drug": "Semaglutide", "cls": "glp1", "home_dose": "1 mg weekly"},
          {"key": "insulin_other", "drug": "Insulin aspart", "cls": "insulin_other", "home_dose": "4 units with meals"}]
CASES.update({f"eGFR {e}": {**FACTS, "egfr": e} for e in (75, 60, 50, 44.5, 35, 27, 22, 15, 10)})
SCRIPT = """const L = require(process.argv[1]); const x = JSON.parse(process.argv[2]); const out = {};
for (const [name, facts] of Object.entries(x.cases)) out[name] = L.decideMeds(x.meds, facts);
out.table = L.TABLE2;
console.log(JSON.stringify(out));"""


def shown(decisions):
    """What logic.js returns: each passage's source and text. The Python list also says where to find it."""
    return [{**d, "passages": [{"source": p["source"], "text": p["text"]} for p in d["passages"]]} for d in decisions]


def by_drug(facts=FACTS, meds=MEDS):
    return {d["key"]: d for d in decide_meds(meds, facts)}


class SameAsTheMockUp(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node to run mockup/logic.js")
    def test_same_list_as_logic_js(self):
        run = subprocess.run(["node", "-e", SCRIPT, str(PACK / "mockup" / "logic.js"),
                              json.dumps({"meds": MEDS + OTHERS, "cases": CASES})],
                             capture_output=True, text=True, check=True, timeout=30)
        expected = json.loads(run.stdout)
        for name, facts in CASES.items():
            self.assertEqual(shown(decide_meds(MEDS + OTHERS, facts)), expected[name], name)
        self.assertEqual(shown(endpoints.decide({"home_meds": MEDS + OTHERS, "facts": FACTS})), expected["gupta"])
        self.assertEqual(TABLE2, expected["table"])              # one table, typed in twice


class Rules(unittest.TestCase):
    def test_gupta_gets_one_suggestion_per_medicine(self):
        meds = by_drug()
        self.assertEqual({key: d["action"] for key, d in meds.items()},
                         {"insulin_basal": "reduce", "metformin": "reduce", "empagliflozin": "continue",
                          "linagliptin": "continue"})
        self.assertEqual((meds["metformin"]["dose_default"], meds["metformin"]["dose_unit"], meds["metformin"]["dose_limit"]),
                         ("500", "mg a day", "at most 500 mg a day"))
        self.assertEqual([meds[k]["dose_default"] for k in ("insulin_basal", "empagliflozin", "linagliptin")], [None] * 3)
        self.assertEqual(by_drug(meds=[{**MEDS[1], "daily_mg": 500}])["metformin"]["action"], "continue")

    def test_chapter_16_is_shown_not_applied(self):
        for key in ("metformin", "empagliflozin", "linagliptin"):
            decision = by_drug()[key]
            self.assertEqual([p["source"] for p in decision["passages"]][-1], "Ch 16")
            self.assertTrue(decision["caution"])
            self.assertNotEqual(decision["action"], "hold")
        self.assertIsNone(by_drug(CASES["no note lines"])["metformin"]["caution"])

    def test_evidence_is_her_own_numbers_and_note_lines(self):
        meds = by_drug()
        self.assertEqual(meds["insulin_basal"]["evidence"], ["eGFR 19", "Admission glucose 4.3"])
        self.assertEqual(meds["metformin"]["evidence"], [
            "eGFR 19", "Takes 1,000 mg a day", '"Her oral intake has been reduced over the past 3 days"',
            '"acute kidney injury on chronic kidney disease"'])
        self.assertIn("Has heart failure", meds["empagliflozin"]["evidence"])
        self.assertNotIn("Has heart failure", by_drug(CASES["no heart failure"])["empagliflozin"]["evidence"])
        self.assertEqual(by_drug(CASES["eGFR unknown"])["insulin_basal"]["evidence"], [])

    def test_no_insulin_amount_is_ever_returned(self):
        for facts in (*CASES.values(), {**FACTS, "diabetes_type": 1}):
            insulin = by_drug(facts)["insulin_basal"]
            self.assertFalse(insulin["options"]["hold"])        # never Hold, type 1 included
            self.assertIn(insulin["action"], ("reduce", "continue"))
            self.assertTrue(insulin["needs_dose"])
            told = json.dumps({k: v for k, v in insulin.items() if k != "home_dose"})
            self.assertNotRegex(told, r"\\d+\\s*(units?|%)")

    def test_what_the_table_does_not_cover_is_left_to_the_doctor(self):
        unknown = [{"key": "made_up_drug", "drug": "Made-up drug", "cls": "tzd", "home_dose": "80 mg twice daily"}]
        decision = by_drug(CASES["no note lines"], unknown)["made_up_drug"]
        self.assertEqual((decision["action"], decision["status"], decision["passages"]), (None, "doctor_choice", []))
        self.assertIsNone(by_drug(CASES["eGFR unknown"])["metformin"]["action"])
        self.assertEqual(by_drug(CASES["better kidneys"])["metformin"]["action"], "continue")   # 1,000 a day, limit 2,550
        no_total = [{k: v for k, v in MEDS[1].items() if k != "daily_mg"}]
        self.assertEqual(by_drug(meds=no_total)["metformin"]["action"], None)
        self.assertEqual([band(e) for e in (None, 75, 60, 59, 45, 30, 29, 25, 24, 20, 19, 15, 14)],
                         [None, "60 or above", "60 or above", "45 to 59", "45 to 59", "30 to 44", "25 to 29", "25 to 29",
                          "20 to 24", "20 to 24", "15 to 19", "15 to 19", "under 15 or dialysis"])

    def test_table_2_as_read_from_its_picture(self):
        def cells(key, cls, *egfrs):
            return [(c or {}).get("limit_mg_per_day") or (c or {}).get("effect") for c in (cell_for({"key": key, "cls": cls}, e) for e in egfrs)]
        self.assertEqual(cells("metformin", "metformin", 60, 45, 30, 25, 20, 15, 10), [2550, 2550, 1000, 500, 500, 500, "avoid"])
        self.assertEqual(cells("empagliflozin", "sglt2", 60, 45, 30, 25, 20, 15, 10), [25, 25, 25, 10, 10, "continue", "continue"])
        self.assertEqual(cells("dapagliflozin", "sglt2", 60, 25, 20, 10), [10, 10, "continue", "continue"])
        self.assertEqual(cells("canagliflozin", "sglt2", 60, 45, 30, 25, 10), [300, 100, 100, "continue", "continue"])
        self.assertEqual(cells("sitagliptin", "dpp4", 45, 30, 25, 10), [100, 50, 25, 25])
        self.assertEqual(cells("glyburide", "sulfonylurea", 60, 45, 10), [20, "avoid", "avoid"])
        self.assertEqual(cells("insulin_basal", "insulin_basal", 60, 45, 30, 10), ["none", "none", "reduce", "reduce"])
        self.assertEqual(cells("repaglinide", "meglitinide", 15, 10), ["reduce", None])
        self.assertEqual({len(row) for row in TABLE2["drugs"].values()}, {len(TABLE2["bands"])})
        self.assertEqual(cell_for({"key": "metformin", "cls": "metformin"}, 19)["text"], "At eGFR 15 to 19: at most 500 mg a day.")
        self.assertEqual(cell_for({"key": "metformin", "cls": "metformin"}, 60)["text"],
                         "At eGFR 60 or above: at most 2,550 mg a day. (2,000 mg for extended release)")

    def test_every_passage_says_where_it_comes_from(self):
        for decision in decide_meds(MEDS, FACTS):
            self.assertTrue(decision["passages"])
            for passage in decision["passages"]:
                self.assertTrue(passage["source"] and passage["text"])
                self.assertTrue(passage.get("url") or passage.get("search"))  # a place, or a way to find it

    def test_bad_requests_say_so(self):
        for body in (None, {}, {"home_meds": MEDS}, {"home_meds": [{}], "facts": FACTS}):
            with self.assertRaises(Unavailable):
                endpoints.decide(body)
        for body in (None, {}, {"inputs": {"sex": "female"}}):
            with self.assertRaises(Unavailable):
                endpoints.predict(body)


if __name__ == "__main__":
    unittest.main()
