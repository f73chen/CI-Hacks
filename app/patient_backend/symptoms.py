"""The fixed symptom list from Diabetes Canada chapter 14 (2023), Table 1.

The IDs and their order must match lib/symptoms.ts, which a unit test checks.
Each meaning tells the matching model what counts as that symptom.
"""

SYMPTOMS = [
    ("trembling", "shaky or trembling"),
    ("sweating", "sweating or sweaty"),
    ("palpitations", "heart pounding or racing"),
    ("hunger", "very hungry"),
    ("confusion", "confused, or not acting like themselves"),
    ("drowsiness", "very sleepy, drowsy, or hard to wake"),
    ("anxiety", "anxious or nervous"),
    ("nausea", "nauseous or sick to the stomach"),
    ("tingling", "tingling or pins and needles"),
    ("difficulty-concentrating", "hard to focus or concentrate"),
    ("weakness", "weak"),
    ("vision-changes", "vision changes, such as blurry vision"),
    ("slurred-speech", "slurred speech or trouble speaking"),
    ("headache", "headache"),
    ("dizziness", "dizzy or light-headed"),
]

IDS = [symptom_id for symptom_id, _ in SYMPTOMS]
