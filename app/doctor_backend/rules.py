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

Only the eGFR 15 to 29 cells for the four demo drugs are typed in, the same as logic.js.
TODO(D1): every other drug and band of Chapter 13, Table 2, each read from the table itself.
"""
CH13 = "https://www.diabetes.ca/for-professionals/full-guidelines/chapter-13-2024-update"
TABLE_2 = {"source": "Ch 13, Table 2", "section": "Table 2, kidney function and dose", "url": CH13}

# Chapter 13, Table 2 is a picture in the guideline, so search cannot find its cells. Each cell
# keeps its own place (section and link) instead. Keyed by band, then by drug key or class.
KIDNEY = {
    "15 to 29": {
        "insulin_basal": {"effect": "reduce", **TABLE_2,
                          "text": 'At this kidney level: "dose reduction may be needed".'},
        "metformin": {"effect": "limit", "limit_mg_per_day": 500, **TABLE_2,
                      "text": "At eGFR 15 to 29 the most allowed is 500 mg a day."},
        "empagliflozin": {"effect": "continue", **TABLE_2, "source": "Ch 13", "benefit_for": "heart_failure",
                          "text": 'At this kidney level: "do not initiate but can continue". '
                                  "Recommended for heart failure (Grade A)."},
        "linagliptin": {"effect": "none", **TABLE_2, "text": "No dose change is needed at any kidney level."},
    },
}
# Chapter 16 is text, so these two are looked up again by guideline search (`search`).
CH16_CHECK = {"source": "Ch 16",
              "text": "Non-insulin drugs are stopped while eating is irregular or the kidneys are failing. "
                      "Whether that applies to her is your call.",
              "search": "noninsulin antihyperglycemic agents in hospital contraindications irregular eating "
                        "renal failure discontinue"}
CH16_BASAL = {"source": "Ch 16", "text": "Long-acting insulin is never stopped, so Hold is not offered.",
              "search": "basal insulin should not be withheld in hospital"}


def band(egfr):
    if egfr is None:
        return None
    for floor, name in ((60, "60 or above"), (45, "45 to 59"), (30, "30 to 44"), (15, "15 to 29")):
        if egfr >= floor:
            return name
    return "under 15"


def _passage(rule, text=None):
    return {name: rule[name] for name in ("source", "text", "section", "url", "search") if name in rule} | (
        {"text": text} if text else {})


def decide_meds(home_meds, facts, answers=None):
    """home_meds: [{key, drug, cls, home_dose, daily_mg}]. facts: {egfr, heart_failure, admission_glucose,
    to_confirm}. Returns one decision per medicine. `answers` is no longer used: no question is asked first."""
    cells = KIDNEY.get(band(facts.get("egfr")), {})
    questions = facts.get("to_confirm") or [{}]
    note_lines = [line.split(" · ")[0] for line in questions[0].get("note_quotes", [])]
    return [_decide(med, cells.get(med["key"]) or cells.get(med["cls"]), facts, note_lines) for med in home_meds]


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
    if note_lines:                           # Chapter 16 may apply: a judgement call, so it is shown, not applied
        out["passages"].append(_passage(CH16_CHECK))
        out["evidence"] += note_lines
        out["caution"] = "Chapter 16 may also apply. See why."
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
    return suggest(action, f"The rule suggests {action}.")
