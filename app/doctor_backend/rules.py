"""decide_meds(): hold, reduce or continue for each home diabetes drug. Fixed rules, no model.

A port of decideMeds in the pack's mockup/logic.js (issue D1). For the same inputs it must
return the same list; test_rules.py runs both and compares. Each decision carries its passages
(the guideline words, where they come from, how to find them again) and `evidence`: the
patient's own numbers and note lines the rule rests on.

Rules that are never broken here:
  * no insulin amount is ever returned. Reduce on insulin leaves an empty dose box
  * Hold is never offered for an insulin (Chapter 16)
  * a judgement call is never applied by code. Where Chapter 16's stop rule may apply, its
    passage and the note's lines are shown and `caution` says so; the suggestion stays the
    kidney rule's, and the doctor can change it

Every drug and band of Chapter 13, Table 2 is typed in (TABLE2 below), the same as logic.js.
"""
import json

CH13 = "https://www.diabetes.ca/for-professionals/full-guidelines/chapter-13-2024-update"
TABLE_2 = {"source": "Ch 13, Table 2", "section": "Table 2, kidney function and dose", "url": CH13 + "#tbl2"}  # the page's own anchors

# Chapter 13 (2024 update), Table 2: the most each drug allows at each kidney level. Typed in on
# Dec 11 from the table's picture, every drug and every band; the same data as mockup/logic.js
# (test_rules.py checks the two are equal). One list per drug, in the order of "bands". A number is
# the most allowed in mg a day. "continue" is the table's "do not initiate but can continue",
# "reduce" its "dose reduction may be needed", "limited" its "limited data available", "nomax" its
# "no maximum daily dose", and "max:..." a limit that is not a daily mg amount. null: the table is
# silent. The table is a picture, so search cannot find its cells: each keeps its own section and link.
TABLE2 = json.loads(r"""
{
 "bands": [
  [
   60,
   "60 or above"
  ],
  [
   45,
   "45 to 59"
  ],
  [
   30,
   "30 to 44"
  ],
  [
   25,
   "25 to 29"
  ],
  [
   20,
   "20 to 24"
  ],
  [
   15,
   "15 to 19"
  ],
  [
   null,
   "under 15 or dialysis"
  ]
 ],
 "drugs": {
  "metformin": [
   2550,
   2550,
   1000,
   500,
   500,
   500,
   "avoid"
  ],
  "linagliptin": [
   5,
   5,
   5,
   5,
   5,
   5,
   5
  ],
  "saxagliptin": [
   5,
   5,
   2.5,
   2.5,
   2.5,
   2.5,
   "avoid"
  ],
  "sitagliptin": [
   100,
   100,
   50,
   25,
   25,
   25,
   25
  ],
  "tirzepatide": [
   "max:15 mg a week",
   "max:15 mg a week",
   "max:15 mg a week",
   "max:15 mg a week",
   "max:15 mg a week",
   "max:15 mg a week",
   "limited"
  ],
  "dulaglutide": [
   "max:4.5 mg a week",
   "max:4.5 mg a week",
   "max:4.5 mg a week",
   "max:4.5 mg a week",
   "max:4.5 mg a week",
   "max:4.5 mg a week",
   "limited"
  ],
  "liraglutide": [
   1.8,
   1.8,
   1.8,
   1.8,
   1.8,
   1.8,
   "limited"
  ],
  "semaglutide": [
   "max:2 mg a week by injection, or 14 mg a day by mouth",
   "max:2 mg a week by injection, or 14 mg a day by mouth",
   "max:2 mg a week by injection, or 14 mg a day by mouth",
   "max:2 mg a week by injection, or 14 mg a day by mouth",
   "max:2 mg a week by injection, or 14 mg a day by mouth",
   "max:2 mg a week by injection, or 14 mg a day by mouth",
   "limited"
  ],
  "canagliflozin": [
   300,
   100,
   100,
   "continue",
   "continue",
   "continue",
   "continue"
  ],
  "dapagliflozin": [
   10,
   10,
   10,
   10,
   "continue",
   "continue",
   "continue"
  ],
  "empagliflozin": [
   25,
   25,
   25,
   10,
   10,
   "continue",
   "continue"
  ],
  "gliclazide": [
   320,
   320,
   320,
   "reduce",
   "reduce",
   "reduce",
   "avoid"
  ],
  "glimepiride": [
   8,
   8,
   8,
   "reduce",
   "reduce",
   "reduce",
   "avoid"
  ],
  "glyburide": [
   20,
   "avoid",
   "avoid",
   "avoid",
   "avoid",
   "avoid",
   "avoid"
  ],
  "repaglinide": [
   12,
   12,
   12,
   "reduce",
   "reduce",
   "reduce",
   null
  ],
  "acarbose": [
   300,
   300,
   300,
   300,
   "limited",
   "limited",
   "limited"
  ],
  "pioglitazone": [
   45,
   45,
   45,
   45,
   45,
   45,
   45
  ],
  "insulin": [
   "nomax",
   "nomax",
   "reduce",
   "reduce",
   "reduce",
   "reduce",
   "reduce"
  ]
 },
 "notes": {
  "metformin:2550": " (2,000 mg for extended release)",
  "gliclazide:320": " (120 mg for modified release)",
  "linagliptin:5": " The same at every kidney level."
 },
 "sglt2": [
  "canagliflozin",
  "dapagliflozin",
  "empagliflozin"
 ]
}
""")

# Chapter 13, Figure 1 and Table 1 are pictures too, read on Dec 11. Shown for an SGLT2 inhibitor, never applied by code.
SGLT2_HF = {"source": "Ch 13, Figure 1", "section": "Figure 1, choosing glucose-lowering therapy", "url": CH13 + "#fig1",
            "text": "With heart failure, the figure gives an SGLT2 inhibitor as the agent to use."}
SGLT2_HOLD = {"source": "Ch 13, Table 1", "section": "Table 1, antihyperglycemic agents", "url": CH13 + "#tbl1",
              "text": "To prevent euglycemic DKA, SGLT2 inhibitors are held or not used if fasting, on a low-carbohydrate diet, at risk of volume depletion (diarrhea, sepsis), or before major surgery. Whether that applies to her is your call."}
# Chapter 16 is text, so these two are looked up again by guideline search (`search`).
CH16_CHECK = {"source": "Ch 16",
              "text": "Non-insulin drugs are stopped while eating is irregular or the kidneys are failing. "
                      "Whether that applies to her is your call.",
              "search": "noninsulin antihyperglycemic agents in hospital contraindications irregular eating "
                        "renal failure discontinue"}
CH16_BASAL = {"source": "Ch 16", "text": "Long-acting insulin is never stopped, so Hold is not offered.",
              "search": "basal insulin should not be withheld in hospital"}
CH16 = "https://www.diabetes.ca/for-professionals/full-guidelines/chapter-16"
# Why no insulin amount is suggested. Its link opens the chapter at the sentence it restates.
CH16_ADJUST = {"source": "Ch 16", "section": "Role of subcutaneous insulin",
               "url": CH16 + "#st0065:~:text=Stable%20people%20can%20usually%20be%20maintained%20on%20their%20home%20insulin%20regimen",
               "text": "No amount is given for insulin: the home regimen is kept, with adjustments for meals, activity, illness and other medicines. So you set the dose."}


def band(egfr):
    if egfr is None:
        return None
    for floor, name in TABLE2["bands"]:
        if floor is None or egfr >= floor:
            return name


def cell_for(med, egfr):
    """The table's cell for one medicine at one eGFR, or None when the table is silent."""
    name = band(egfr)
    if name is None:
        return None
    key = "insulin" if str(med["cls"]).startswith("insulin") else med["key"]
    index = [label for _, label in TABLE2["bands"]].index(name)
    code = (TABLE2["drugs"].get(key) or [None] * 7)[index]
    if code is None:
        return None
    at = f"At eGFR {name}: "
    if isinstance(code, (int, float)):
        cell = {"effect": "limit", "limit_mg_per_day": code,
                "text": f"{at}at most {_number(code)} mg a day." + TABLE2["notes"].get(f"{key}:{_number(code).replace(',', '')}", "")}
    elif code.startswith("max:"):
        cell = {"effect": "none", "text": f"{at}at most {code[4:]}."}
    else:
        effect, words = {"continue": ("continue", '"do not initiate but can continue".'),
                         "reduce": ("reduce", '"dose reduction may be needed".'),
                         "avoid": ("avoid", "avoid."), "limited": ("limited", "limited data available."),
                         "nomax": ("none", "no maximum daily dose.")}[code]
        cell = {"effect": effect, "text": at + words}
    if key in TABLE2["sglt2"]:
        cell["benefit_for"] = "heart_failure"
        if index > 0:
            cell["text"] += " Cardiorenal benefits preserved, but less glucose lowering expected."
    return {**TABLE_2, **cell}


def _passage(rule, text=None):
    return {name: rule[name] for name in ("source", "text", "section", "url", "search") if name in rule} | (
        {"text": text} if text else {})


def decide_meds(home_meds, facts, answers=None):
    """home_meds: [{key, drug, cls, home_dose, daily_mg}]. facts: {egfr, heart_failure, admission_glucose,
    to_confirm}. Returns one decision per medicine. `answers` is no longer used: no question is asked first."""
    questions = facts.get("to_confirm") or [{}]
    note_lines = [line.split(" · ")[0] for line in questions[0].get("note_quotes", [])]
    return [_decide(med, cell_for(med, facts.get("egfr")), facts, note_lines) for med in home_meds]


def _number(value):
    return f"{value:,}" if isinstance(value, int) else f"{value:,g}"


def _decide(med, cell, facts, note_lines):
    out = {"key": med["key"], "drug": med["drug"], "cls": med["cls"], "home_dose": med["home_dose"],
           "action": None, "status": "doctor_choice",
           "status_text": "No stored rule for this drug at this kidney level. Your choice.", "caution": None,
           "passages": [_passage(cell)] if cell else [], "evidence": [],
           "options": {"hold": True, "reduce": True, "continue": True},
           "reduce_label": "Change dose", "needs_dose": False, "dose_limit": None,
           "dose_unit": "units once daily" if str(med["cls"]).startswith("insulin") else "mg a day",
           "dose_default": None}  # only ever the table's own limit, and never for an insulin
    if facts.get("egfr") is not None:
        out["evidence"].append(f"eGFR {_number(facts['egfr'])}")

    def suggest(action, text):
        out.update(action=action, status="suggested", status_text=text)
        return out

    if str(med["cls"]).startswith("insulin"):
        out["options"]["hold"] = False       # never suggest stopping long-acting insulin
        out["passages"].append(_passage(CH16_BASAL))
        out["passages"].append(_passage(CH16_ADJUST))
        out["needs_dose"] = True             # the guidelines give no amount, so the doctor types it
        if facts.get("admission_glucose") is not None:
            out["evidence"].append(f"Admission glucose {_number(facts['admission_glucose'])}")
        if cell and cell["effect"] == "reduce":
            return suggest("reduce", "The rule suggests reduce. You set the dose.")
        return suggest("continue", "The rule suggests continue.")

    daily = med.get("daily_mg")
    if daily is not None:
        out["evidence"].append(f"Takes {_number(daily)} mg a day")
    if cell and facts.get(cell.get("benefit_for")):
        out["evidence"].append("Has heart failure")
        out["passages"].append(_passage(SGLT2_HF))
    if med["cls"] == "sglt2":
        out["passages"].append(_passage(SGLT2_HOLD))
    if note_lines:                           # Chapter 16 may apply: a judgement call, so it is shown, not applied
        out["passages"].append(_passage(CH16_CHECK))
        out["evidence"] += note_lines
        out["caution"] = "Another guideline rule may conflict with this. See why."
    if not cell:
        return out
    action = "continue"
    if cell["effect"] == "limit":
        limit = cell["limit_mg_per_day"]
        out["dose_limit"] = f"at most {limit} mg a day"
        if daily is None:
            out["status_text"] = "Her daily dose could not be worked out from the note. Your choice."
            return out
        if daily > limit:
            action = "reduce"
            out["dose_default"] = str(limit)
    elif cell["effect"] == "avoid":
        action = "hold"
    elif cell["effect"] == "limited":
        out["status_text"] = "Limited data at this kidney level. Your choice."
        return out
    elif cell["effect"] == "reduce":         # the table gives no amount, so the box stays empty
        return suggest("reduce", "The rule suggests reduce. You set the dose.")
    return suggest(action, f"The rule suggests {action}.")
