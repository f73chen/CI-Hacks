"""The judgement call a rule needs before it can fire.

Issue pack AGENTS.md: "The doctor confirms judgement calls." Code finds the note's own lines,
the doctor says whether the rule applies, and only then does the rule table use it. There is
one call so far: the Chapter 16 stop rule for non-insulin drugs. The mock-up shows exactly one
question card, so one entry is always returned, with no quotes when the note has none.
"""
STOP_RULE = "ch16_stop_non_insulin"  # CONFIRM_ID in the pack's mockup/logic.js

# For the sentences code writes: (her, she is, her as the object)
PRONOUNS = {"female": ("her", "she is", "her"), "male": ("his", "he is", "him"),
            None: ("their", "they are", "them")}


def stop_rule_question(facts, quotes, sex):
    """The question card: what Chapter 16 names, and what the note says about eating and kidneys."""
    their, _, them = PRONOUNS[sex]
    lines = []
    if facts["eating_less"]:
        lines.append(f'"{quotes["eating_less"]}"')
    if facts["aki"]:
        lines.append(f'"{quotes["aki"]}"' + ("" if facts["egfr"] is None else f" · eGFR {facts['egfr']}"))
    elif facts["egfr"] is not None:
        lines.append(f'"{quotes["egfr"]}"')
    rule = "Chapter 16 says to stop them with irregular eating or renal failure. I can't judge that."
    found = f"From {their} note:" if lines else f"{their.capitalize()} note has no line on either."
    return {"id": STOP_RULE, "question": f"Does the stop rule for non-insulin drugs apply to {them}?",
            "intro": f"{rule} {found}", "note_quotes": lines}
