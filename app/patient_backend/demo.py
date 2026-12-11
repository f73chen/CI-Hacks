"""Fixed results for offline demo mode, which makes no Cohere calls.

Only the messages below have results. The same quote checks run on them as on live output.
"""
from checks import normalize

TRANSCRIPT = "I feel shaky and sweaty, and my heart is pounding."

DIZZY_SWEATING = {"english": "I feel dizzy and I'm sweating.",
                  "matched": [{"symptom": "dizziness", "quote": "I feel dizzy"},
                              {"symptom": "sweating", "quote": "I'm sweating"}],
                  "other": []}

MESSAGES = {
    TRANSCRIPT: {"english": TRANSCRIPT,
                 "matched": [{"symptom": "trembling", "quote": "shaky"},
                             {"symptom": "sweating", "quote": "sweaty"},
                             {"symptom": "palpitations", "quote": "my heart is pounding"}],
                 "other": []},
    "I feel shaky and I couldn't eat my dinner.": {
        "english": "I feel shaky and I couldn't eat my dinner.",
        "matched": [{"symptom": "trembling", "quote": "shaky"}],
        "other": [{"quote": "I couldn't eat my dinner"}]},
    "मुझे चक्कर आ रहा है और पसीना आ रहा है।": DIZZY_SWEATING,
    "mujhe chakkar aa raha hai aur pasina aa raha hai": DIZZY_SWEATING,
}


def key(text):
    return normalize(text).rstrip(" .।!")


KNOWN = {key(text): result for text, result in MESSAGES.items()}


def lookup(text):
    return KNOWN.get(key(text))
